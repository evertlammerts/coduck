"""What the tests ask the system, answered the same on Linux and on macOS: each answer is checked against a process, a
zombie, a group and a socket that the test makes itself."""

import os
import select
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

import system

SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]
LIVE = {"R", "S", "D", "U", "I"}


@pytest.fixture
def children():
    """The processes a test starts, killed with their groups afterwards."""
    started: list[subprocess.Popen] = []
    yield started
    for child in started:
        try:
            os.killpg(child.pid, 9)
        except OSError:
            pass
        child.wait()


def start(children, folder: Path | None = None, argv: list[str] = SLEEP) -> subprocess.Popen:
    child = subprocess.Popen(argv, cwd=folder, start_new_session=True)
    children.append(child)
    return child


def until(found, timeout: float = 10):
    deadline = time.monotonic() + timeout
    while not (answer := found()) and time.monotonic() < deadline:
        time.sleep(0.05)
    return answer


def test_an_open_handle_names_its_file_or_folder_with_its_links_followed(tmp_path):
    folder = tmp_path / "kept"
    folder.mkdir()
    (folder / "file").write_text("x")
    (tmp_path / "link").symlink_to(folder)
    of_file, of_folder = os.open(tmp_path / "link" / "file", os.O_RDONLY), os.open(tmp_path / "link", os.O_RDONLY)
    try:
        assert (system.path_of(of_file), system.path_of(of_folder)) == (os.path.realpath(folder / "file"), os.path.realpath(folder))
    finally:
        os.close(of_file)
        os.close(of_folder)


def test_a_process_has_the_folder_it_works_in(children, tmp_path):
    child = start(children, tmp_path)

    assert until(lambda: system.working_folder(child.pid)) == tmp_path.resolve()


def test_a_process_is_found_by_its_command_line_until_it_ends(children, tmp_path):
    script = tmp_path / "sleeps.py"
    script.write_text("import time\ntime.sleep(60)\n")
    argv = [sys.executable, str(script), "fetch", "an-argument"]
    child = start(children, argv=argv)

    assert until(lambda: system.arguments().get(child.pid) == argv)
    os.killpg(child.pid, 9)
    child.wait()
    assert child.pid not in system.arguments()


def test_a_process_that_does_not_exist_has_no_folder_and_no_state():
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()

    assert (system.working_folder(child.pid), system.state(child.pid), system.alive(child.pid)) == (None, None, False)


def test_the_state_of_one_process_is_asked_of_that_process_alone(monkeypatch):
    def listing_every_process():
        raise AssertionError("the state of one pid asked for every process")

    monkeypatch.setattr(system, "ps", listing_every_process)

    assert system.state(os.getpid()) in LIVE
    assert system.alive(os.getpid()) is True


def test_a_process_a_test_starts_has_interrupts_at_their_default():
    started = subprocess.run(
        [sys.executable, "-c", "import signal; print(signal.getsignal(signal.SIGINT) is signal.default_int_handler)"],
        capture_output=True,
        text=True,
        check=True,
    )

    assert started.stdout.strip() == "True"


def test_a_running_process_is_alive_and_a_zombie_is_not(children):
    child = start(children, argv=[sys.executable, "-c", "pass"])
    gone = until(lambda: system.state(child.pid) == "Z")

    assert gone and system.state(child.pid) == "Z" and system.alive(child.pid) is False
    child.wait()
    assert system.state(child.pid) is None

    running = start(children)
    assert until(lambda: system.state(running.pid) in LIVE) and system.alive(running.pid) is True


def test_a_group_lists_its_processes_and_leaves_out_zombies_and_other_groups(children):
    leader = start(children, argv=["/bin/sh", "-c", "sleep 60 & sleep 60 & wait"])
    other = start(children)
    members = until(lambda: len(system.group_members(leader.pid)) == 3 and system.group_members(leader.pid))

    assert members and leader.pid in members and other.pid not in members
    assert system.group_members(other.pid) == [other.pid]

    dead = start(children, argv=[sys.executable, "-c", "pass"])
    until(lambda: system.state(dead.pid) == "Z")
    assert system.group_members(dead.pid) == []


def test_the_processes_working_in_a_folder_are_found_and_no_others(children, tmp_path):
    here, there = tmp_path / "here", tmp_path / "there"
    (here / "deep").mkdir(parents=True)
    there.mkdir()
    inside, deeper, outside = start(children, here), start(children, here / "deep"), start(children, there)

    found = until(lambda: {inside.pid, deeper.pid} <= set(system.working_in(here)) and system.working_in(here))

    assert found and set(found) == {inside.pid, deeper.pid}
    assert outside.pid not in system.working_in(here)
    assert system.working_in(tmp_path / "nowhere") == []


def test_a_process_that_moved_into_a_folder_long_after_it_started_is_found(children, tmp_path):
    folder = tmp_path / "later"
    waits = f"import os, time\nwhile not os.path.isdir({str(folder)!r}):\n    time.sleep(0.05)\nos.chdir({str(folder)!r})\ntime.sleep(60)"
    child = start(children, tmp_path, [sys.executable, "-c", waits])
    time.sleep(4.5)

    folder.mkdir()

    assert until(lambda: child.pid in system.working_in(folder))


def test_the_state_of_a_process_is_none_where_its_file_is_missing_and_an_error_where_it_cannot_be_read(monkeypatch, tmp_path):
    (tmp_path / "self").mkdir()
    (tmp_path / "7" / "stat").mkdir(parents=True)
    monkeypatch.setattr(system, "PROC", tmp_path)

    assert system.state(8) is None
    with pytest.raises(OSError):
        system.state(7)


def listening_on(host: str, family: socket.AddressFamily = socket.AF_INET) -> socket.socket:
    found = socket.socket(family)
    found.bind((host, 0))
    found.listen()
    return found


def test_a_listening_socket_is_found_by_its_port_with_its_readable_address():
    with listening_on("127.0.0.1") as found:
        assert system.listening(found.getsockname()[1]) == [("tcp", "127.0.0.1")]


def test_a_socket_on_every_address_is_told_from_one_on_loopback():
    with listening_on("0.0.0.0") as found:
        assert system.listening(found.getsockname()[1]) == [("tcp", "0.0.0.0")]


def test_a_socket_of_the_second_protocol_family_is_found():
    try:
        found = listening_on("::1", socket.AF_INET6)
    except OSError:
        pytest.skip("no IPv6 loopback here")
    with found:
        assert system.listening(found.getsockname()[1]) == [("tcp6", "::1")]


def test_one_process_listening_on_both_loopbacks_of_one_port_gives_both_sockets():
    with listening_on("127.0.0.1") as first:
        port = first.getsockname()[1]
        try:
            second = socket.socket(socket.AF_INET6)
            second.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            second.bind(("::1", port))
            second.listen()
        except OSError:
            pytest.skip("no IPv6 loopback here")
        with second:
            assert sorted(system.listening(port)) == [("tcp", "127.0.0.1"), ("tcp6", "::1")]


@pytest.mark.parametrize(
    ("protocol", "address", "text"),
    [("tcp", "0100007F", "127.0.0.1"), ("tcp6", "00000000000000000000000001000000", "::1")],
)
@pytest.mark.skipif(sys.byteorder != "little", reason="the hex words of /proc/net are in this machine's byte order")
def test_an_address_of_proc_net_is_read_in_the_byte_order_of_the_machine(protocol, address, text):
    assert system.readable(protocol, address) == text


def test_the_words_of_a_big_endian_address_are_taken_as_they_stand(monkeypatch):
    monkeypatch.setattr(sys, "byteorder", "big")

    assert system.readable("tcp", "7F000001") == "127.0.0.1"
    assert system.readable("tcp6", "00000000000000000000000000000001") == "::1"


def test_a_socket_that_does_not_listen_and_a_port_nobody_holds_are_not_found():
    with socket.socket() as bound:
        bound.bind(("127.0.0.1", 0))
        port = bound.getsockname()[1]
        assert system.listening(port) == []
    assert system.listening(port) == []


def test_a_connected_socket_is_not_a_listening_one():
    with listening_on("127.0.0.1") as found:
        port = found.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port)):
            assert system.listening(port) == [("tcp", "127.0.0.1")]


def test_a_pseudo_terminal_has_the_size_it_was_asked_for():
    screen, own = system.terminal(60, 20)
    try:
        assert (os.isatty(own), tuple(os.get_terminal_size(own))) == (True, (60, 20))
    finally:
        os.close(screen)
        os.close(own)


def test_a_locale_of_utf8_is_one_that_a_child_reads_as_utf8():
    name = system.utf8_locale()
    if name is None:
        pytest.skip("this machine has no locale of UTF-8")

    ran = subprocess.run([sys.executable, "-c", "import locale; print(locale.getencoding())"], env={**os.environ, "LC_ALL": name}, capture_output=True, text=True, timeout=30, check=False)

    assert ran.stdout.strip().lower().replace("-", "") == "utf8"


def test_the_key_of_an_interrupt_reaches_a_child_that_took_its_terminal(children):
    """A child that leads its session and took the pseudo terminal as its own gets the signal of an interrupt when
    the key is typed at that terminal, as a command that a shell started does."""
    screen, own = system.terminal(80, 24)
    try:
        code = system.OWN_TERMINAL + "import sys, time\nsys.stdout.write('ready')\nsys.stdout.flush()\ntime.sleep(60)\n"
        child = subprocess.Popen([sys.executable, "-c", code], stdin=own, stdout=own, stderr=subprocess.DEVNULL, start_new_session=True)
        children.append(child)
        ready = b""
        while b"ready" not in ready and select.select([screen], [], [], 30)[0]:
            ready += os.read(screen, 1024)

        os.write(screen, b"\x03")

        assert b"ready" in ready
        assert child.wait(timeout=30) == -signal.SIGINT
    finally:
        os.close(screen)
        os.close(own)
