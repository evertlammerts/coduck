"""Rules 70, 74, 75, 76 and 79: a script of one or more parts is run on what was asked for, watched and stopped; it
runs in a folder of its own under the state folder that is gone afterwards, with a small environment and within
limits; SQL goes through DuckDB's command line program as one input with a line between parts, Python through a
driver that ships with CoDuck; the configuration is measured in the run; and every request about runs carries the
key."""

import fcntl
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

import gitfixtures as g
import statefixtures as sf
from runfixtures import (
    DOUBLE,
    REAL_UV,
    REAL_VERSIONS,
    SMALL_CONFIG,
    SMALL_SQL,
    alive,
    finished,
    gone,
    headers,
    keyed,
    make_venv,
    ran,
    real_duckdb,
    run_environment,
    runs_root,
    standin_duckdb,
    standin_uv,
    start_run,
    started,
    starts,
    state,
    stop,
    texts,
    until,
    user_scopes,
    uv_calls,
    view,
)

INSTALLED = {"source": "installed", "version": "1.5.6"}
VENV = {"source": "venv"}
PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
STANDIN = "9.9.9 (standin)"
KEPT = 64 * 1024
GIB = 1024**3


@pytest.fixture
def review(repo, coduck, note, isolated) -> str:
    """Puts a stand-in DuckDB 1.5.6 in the home folder and a virtual environment in the branch's worktree, and opens
    the review of the branch: its name."""
    standin_duckdb(isolated.home / ".duckdb" / "cli" / "1.5.6" / "duckdb")
    make_venv(repo.worktree / ".venv")
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


@pytest.fixture
def running(review, start_server, tmp_path):
    """Starts servers that can run code with the environment overrides given, once the review of the branch is open."""

    def start(**overrides):
        return start_server(run_environment(tmp_path, **overrides))

    return start


def program(isolated, version: str = "1.5.6") -> Path:
    return isolated.home / ".duckdb" / "cli" / version / "duckdb"


def installed_real(isolated, version: str) -> dict:
    """Links the machine's DuckDB of the version into the test's home folder and names it to run on."""
    target = program(isolated, version)
    if target.exists() or target.is_symlink():
        target.unlink()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.symlink_to(real_duckdb(version))
    return {"source": "installed", "version": version}


def pid_in(path: Path, timeout: float = 20) -> int:
    deadline = time.monotonic() + timeout
    while not (path.exists() and path.read_text()):
        assert time.monotonic() < deadline, f"{path} was not written"
        time.sleep(0.02)
    return int(path.read_text())


def runtimes(server, review: str) -> dict:
    found = server.get(f"/api/reviews/{review}/runtimes")
    assert found.status == 200, found.body
    return found.json


def box_holds(text: str, *cells: str) -> bool:
    """Whether a box that DuckDB's command line program drew holds each of the cells, read past the colours that it
    draws some boxes in, as after .once."""
    plain = re.sub(r"\x1b\[[0-9;]*m", "", text)
    return all(re.search(rf"│\s+{re.escape(cell)}\s+│", plain) for cell in cells)


@pytest.mark.parametrize("kind", ["python", "1.5.6", "2.0.1"])
def test_parts_of_one_file_share_state_and_blocks_alone_do_not(running, review, isolated, kind):
    if kind == "python":
        on, together, alone = VENV, ["x = 41", "x += 1\nprint(x)"], ["print(x)"]
    else:
        on, together, alone = installed_real(isolated, kind), [f"{SMALL_SQL}\ncreate table t as select 42 as v;", "select v from t;"], [f"{SMALL_SQL}\nselect v from t;"]
    server = running()
    kind_name = "python" if kind == "python" else "sql"

    file = ran(server, review, kind_name, together, on, file="state.py" if kind == "python" else "state.sql")
    block = ran(server, review, kind_name, alone, on)

    assert file["outcome"] == "finished"
    if kind == "python":
        assert texts(file) == ["", "42\n"]
        assert "NameError: name 'x' is not defined" in texts(block)[0]
        assert headers(block)[0]["exit"] == "1"
    else:
        assert texts(file)[0] == ""
        assert box_holds(texts(file)[1], "42"), texts(file)[1]
        assert "Catalog Error" in texts(block)[0]


def test_a_python_file_stops_at_an_exception(running, review):
    server = running()

    raised = ran(server, review, "python", ["print('one')", "print('two')\nraise ValueError('bad')\nprint('not here')", "print('three')"], VENV, file="stops.py")
    exited = ran(server, review, "python", ["import sys\nprint('leaving')\nsys.exit(4)", "print('after')"], VENV, file="exits.py")
    broken = ran(server, review, "python", ["print('one')", "def broken(:\n    pass"], VENV, file="broken.py")

    assert texts(raised) == ["one\n", "two\nTraceback (most recent call last):\n  File \"stops.py\", line 3, in <module>\n    raise ValueError('bad')\nValueError: bad\n", ""]
    assert headers(raised) == [{"python": PYTHON}, {"python": PYTHON, "exit": "1"}, {"python": PYTHON, "stopped": "not run, part 2 raised ValueError"}]
    assert [p["ran"] for p in raised["parts"]] == [True, True, False]
    assert texts(exited) == ["leaving\n", ""]
    assert headers(exited) == [{"python": PYTHON, "exit": "4"}, {"python": PYTHON, "stopped": "not run, the program ended in part 1"}]
    assert texts(broken)[0] == ""
    assert texts(broken)[1].startswith('  File "broken.py", line 2\n') and "SyntaxError" in texts(broken)[1]
    assert headers(broken) == [{"python": PYTHON, "stopped": "not run, part 2 does not compile"}, {"python": PYTHON, "exit": "1"}]
    assert [r["outcome"] for r in (raised, exited, broken)] == ["finished"] * 3


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_a_sql_file_goes_on_after_an_error(running, review, isolated, version):
    on = installed_real(isolated, version)
    server = running()

    found = ran(server, review, "sql", [f"{SMALL_SQL}\nselect nope;", "select 2 as b;"], on, file="goes-on.sql")

    first, second = texts(found)
    assert first.startswith('Binder Error: Referenced column "nope" was not found'), first
    assert box_holds(second, "b", "2"), second
    measured = f"{version} ({REAL_VERSIONS[version]})"
    assert headers(found) == [{"duckdb": measured}, {"duckdb": measured, "exit": "1"}]


def test_a_run_reports_its_output_as_it_comes(running, review, tmp_path):
    server = running()
    flags = [tmp_path / "go-sql", tmp_path / "go-python"]
    runs = [
        started(server, review, "sql", [f"echo first\nwait for {flags[0]}\necho second", "echo third"], INSTALLED),
        started(server, review, "python", [f"import os, time\nprint('first')\nwhile not os.path.exists({str(flags[1])!r}):\n    time.sleep(0.02)\nprint('second')", "print('third')"], VENV),
    ]

    early = [until(server, run, lambda found: found["parts"][0]["text"] == "first\n") for run in runs]
    for flag in flags:
        flag.touch()
    late = [finished(server, run) for run in runs]

    for found in early:
        assert (found["phase"], found["preparing"]) == ("running", None)
        assert [(p["text"], p["done"]) for p in found["parts"]] == [("first\n", False), ("", False)]
        assert [p["header"] for p in found["parts"]] == [None, None]
        assert found["seconds"] >= 0
    for found in late:
        assert (found["phase"], found["outcome"], found["error"]) == ("done", "finished", None)
        assert texts(found) == ["first\nsecond\n", "third\n"]
        assert [p["done"] for p in found["parts"]] == [True, True]


def test_stopping_a_run_ends_every_process_of_it(repo, running, review, isolated, tmp_path):
    hanging = make_venv(tmp_path / "hanging", duckdb="9.9.8", before="import sys, time\nprint('building the client', flush=True)\ntime.sleep(300)\n")
    (repo.worktree / ".venv").rename(tmp_path / "kept-venv")
    hanging.rename(repo.worktree / ".venv")
    server = running()
    pids = [tmp_path / "sql.pid", tmp_path / "python.pid"]
    runs = [
        started(server, review, "sql", [f"echo going\nspawn {pids[0]}\nsleep 300", "echo never"], INSTALLED),
        started(server, review, "python", ["print('never')"], VENV),
    ]
    children = [pid_in(pids[0])]
    until(server, runs[0], lambda found: found["parts"][0]["text"] == "going\n")
    preparing = until(server, runs[1], lambda found: "building the client" in found["prepareText"])
    begun = time.monotonic()

    stopping = [stop(server, run) for run in runs]
    ended = [finished(server, run) for run in runs]

    assert time.monotonic() - begun < 15
    assert [s.status for s in stopping] == [200, 200]
    assert all(s.json["stopping"] or s.json["phase"] == "done" for s in stopping)
    assert (preparing["phase"], preparing["preparing"]) == ("preparing", "building")
    assert [r["outcome"] for r in ended] == ["stopped", "stopped"]
    assert re.fullmatch(r"cancelled at \d+ s", headers(ended[0])[0]["stopped"])
    assert headers(ended[0])[1]["stopped"] == "not run, cancelled in part 1"
    assert headers(ended[1]) == [{"stopped": "not run, cancelled while preparing"}]
    assert [p["ran"] for p in ended[1]["parts"]] == [False]
    assert all(gone(pid) for pid in children + [start["pid"] for start in starts(program(isolated))])
    assert stop(server, runs[0]).json == ended[0]
    assert server.get("/api/runs/0123456789abcdef", headers=keyed()).status == 404


def test_a_third_run_is_refused(running, review, tmp_path):
    server = running()
    flag = tmp_path / "go"
    going = [started(server, review, "sql", [f"wait for {flag}\necho {n}"], INSTALLED) for n in (1, 2)]

    third = start_run(server, review, "sql", ["echo 3"], INSTALLED)
    python = start_run(server, review, "python", ["print(3)"], VENV)

    assert (third.status, python.status) == (409, 409)
    assert third.json["error"] == "two runs go at once at most: wait for one to end, or stop one"
    stop(server, going[0]).expect_ok()
    finished(server, going[0])
    taken = started(server, review, "sql", ["echo 3"], INSTALLED)
    flag.touch()
    assert texts(finished(server, taken)) == ["3\n"]
    assert texts(finished(server, going[1])) == ["2\n"]


def test_the_runs_that_go_for_a_review_are_listed(repo, coduck, running, review, note, tmp_path):
    other = g.branch_worktree(repo, "other", {"other.txt": "other\n"}, "Add other")
    other_review = coduck.opened(coduck(other, "review", "new", note("# Add other\n")))
    server = running(settings={"coduck.runseconds": "30", "coduck.runmemory": "2G"})
    flag = tmp_path / "go"
    listing = f"/api/reviews/{review}/runs"
    sql = started(server, review, "sql", [f"wait for {flag}"], INSTALLED, file="waits.sql")
    elsewhere = started(server, other_review, "sql", [f"wait for {flag}"], INSTALLED)
    until(server, sql, lambda found: found["phase"] == "running")

    listed = server.get(listing, headers=keyed())
    beside = server.get(f"/api/reviews/{other_review}/runs", headers=keyed())
    refused = [server.get(listing), server.get(listing, headers={"X-Coduck-Key": "0" * 64}), server.get("/api/reviews/9-no-such-review/runs", headers=keyed())]
    flag.touch()
    finished(server, sql)
    finished(server, elsewhere)
    after = server.get(listing, headers=keyed())

    assert listed.status == 200, listed.body
    assert listed.json == {"runs": [{"id": sql, "kind": "sql", "file": "waits.sql", "on": INSTALLED, "phase": "running"}], "going": 2, "most": 2, "limits": {"seconds": 30, "memory": "2G", "scope": listed.json["limits"]["scope"]}}
    assert [run["id"] for run in beside.json["runs"]] == [elsewhere] and beside.json["going"] == 2
    assert [r.status for r in refused] == [403, 403, 404]
    assert (after.json["runs"], after.json["going"]) == ([], 0)


def test_a_cancelled_run_says_what_it_ran_on(running, review):
    server = running()
    runs = [started(server, review, "sql", ["echo start\nsleep 300"], INSTALLED), started(server, review, "python", ["import time\nprint('start', flush=True)\ntime.sleep(300)"], VENV)]
    for run in runs:
        until(server, run, lambda found: found["parts"][0]["text"] == "start\n")

    for run in runs:
        stop(server, run).expect_ok()
    sql, python = (headers(finished(server, run))[0] for run in runs)

    assert re.fullmatch(r"cancelled at \d+ s", sql.pop("stopped")) and re.fullmatch(r"cancelled at \d+ s", python.pop("stopped"))
    assert (sql, python) == ({"duckdb": STANDIN}, {"python": PYTHON})


def test_measuring_after_a_cancel_is_short_and_keeps_the_cancel(running, review, isolated):
    standin_duckdb(program(isolated), "9.9.9", slow_version=True)
    server = running()
    run = started(server, review, "sql", ["echo start\nsleep 300"], INSTALLED)
    until(server, run, lambda found: found["parts"][0]["text"] == "start\n")

    asked = time.monotonic()
    stop(server, run).expect_ok()
    found = finished(server, run, timeout=40)
    took = time.monotonic() - asked

    assert took < 9, took
    assert headers(found) == [{"stopped": "cancelled at 0 s"}]
    assert found["outcome"] == "stopped"


def test_a_cancel_while_measuring_leaves_it_five_seconds(running, review, isolated):
    duckdb = standin_duckdb(program(isolated), "9.9.9", slow_version=True)
    server = running()
    run = started(server, review, "sql", ["swallow"], INSTALLED)
    deadline = time.monotonic() + 30
    while not any("-version" in start["argv"] for start in starts(duckdb)):
        assert time.monotonic() < deadline, "the run never asked the program for its version"
        time.sleep(0.05)

    asked = time.monotonic()
    stop(server, run).expect_ok()
    found = finished(server, run, timeout=40)
    took = time.monotonic() - asked

    assert took < 9, took
    assert (found["outcome"], headers(found)) == ("finished", [{}])


@pytest.mark.parametrize("name", ["...", "a..b", ".hidden"])
def test_a_file_of_dots_and_letters_is_a_name_and_a_dot_is_none(running, review, name):
    server = running()

    found = ran(server, review, "python", ["print(__file__.rsplit('/', 1)[-1])"], VENV, file=name)
    refused = [start_run(server, review, "python", ["print(1)"], VENV, file=dots) for dots in (".", "..")]

    assert texts(found) == [f"{name}\n"]
    assert [r.status for r in refused] == [400, 400]


def test_a_run_writes_nothing_to_git_or_the_state_folder(repo, running, review, isolated):
    server = running()
    store = sf.state_path(isolated)
    server.settled()
    refs, status = (g.refs(repo.root), g.refs(store)), g.status(repo.worktree)

    def kept() -> dict:
        """Every path of the state folder with what its file holds; a run's folder outlasts no run."""
        return {str(p.relative_to(isolated.state)): p.read_bytes() if p.is_file() else None for p in sorted(isolated.state.rglob("*"))}

    before = kept()

    found = [
        ran(server, review, "sql", ["echo hello", "complain oops"], INSTALLED),
        ran(server, review, "python", ["open('made.txt', 'w').write('x')\nprint('hello')", "raise SystemExit(2)"], VENV),
    ]

    assert [texts(f) for f in found] == [["hello\n", "oops\n"], ["hello\n", ""]]
    assert (g.refs(repo.root), g.refs(store)) == refs
    assert g.status(repo.worktree) == status
    assert kept() == before


def test_a_script_runs_in_a_folder_that_is_gone_afterwards(repo, running, review):
    server = running()

    found = [
        ran(server, review, "sql", ["where\ntouch made.txt"], INSTALLED),
        ran(server, review, "python", ["import os\nprint(os.getcwd())\nopen('made.txt', 'w').write('x')\nprint(sorted(os.listdir('.')))"], VENV),
    ]

    folders = [Path(texts(f)[0].split("\n")[0]) for f in found]
    assert texts(found[1])[0].split("\n")[1] == "['block.py', 'made.txt']"
    assert folders[0] != folders[1]
    for folder in folders:
        assert folder.is_absolute() and folder.is_relative_to(runs_root())
        assert not folder.exists()
        assert not folder.is_relative_to(repo.worktree)
    (own,) = [p for p in runs_root().iterdir() if p.is_dir()]
    assert sorted(p.name for p in runs_root().iterdir()) == [".lock", own.name, f"{own.name}.lock"]
    assert list(own.iterdir()) == []
    assert stat.S_IMODE(runs_root().lstat().st_mode) == 0o700


def test_the_time_limit_stops_a_script(running, review, tmp_path):
    server = running(settings={"coduck.runseconds": "2"})
    pid = tmp_path / "child.pid"
    begun = time.monotonic()

    found = [
        ran(server, review, "python", ["import time\nprint('start')\ntime.sleep(300)", "print('later')"], VENV),
        ran(server, review, "sql", [f"echo start\nspawn {pid}\nsleep 300", "echo later"], INSTALLED),
    ]

    assert time.monotonic() - begun < 20
    for run in found:
        assert texts(run) == ["start\n", ""]
        assert [h["stopped"] for h in headers(run)] == ["time limit 2 s", "not run, the time limit stopped part 1"]
        assert run["outcome"] == "stopped"
        assert run["limits"]["seconds"] == 2
    assert gone(pid_in(pid))

    wrong = [running(settings={"coduck.runseconds": "soon"}), running(settings={"coduck.runmemory": "lots"}), running(settings={"coduck.rundisk": "lots"})]
    refused = [start_run(s, review, "sql", ["echo x"], INSTALLED) for s in wrong]

    assert [r.status for r in refused] == [409, 409, 409]
    assert "coduck.runseconds" in refused[0].json["error"] and "coduck.runmemory" in refused[1].json["error"] and "coduck.rundisk" in refused[2].json["error"]


def test_the_memory_setting_takes_bytes_and_units_in_either_case(running, review, isolated):
    server = running()
    store = sf.state_path(isolated)
    taken = ["4G", "512m", "2048KB", "3tb", "1073741824", "1024B"]
    refused = ["0", "0G", "4GiB", "1 G", "G", "1234567890123"]

    def limits(value: str):
        g.git(store, "config", "coduck.runmemory", value)
        return server.get(f"/api/reviews/{review}/runs", headers=keyed()).json["limits"]

    assert [limits(value)["memory"] for value in taken] == taken
    assert [limits(value) for value in refused] == [None] * len(refused)


def test_output_beyond_the_limit_is_dropped_and_counted(running, review):
    server = running()

    found = [
        ran(server, review, "python", ["import sys\nsys.stdout.write('x' * 200000)", "print('small')"], VENV),
        ran(server, review, "sql", ["bytes 100000", "echo small"], INSTALLED),
    ]

    for run, total in zip(found, (200000, 100000), strict=True):
        first, second = run["parts"]
        assert first["dropped"] == total - KEPT
        assert first["text"] == "x" * KEPT + f"\n[{total - KEPT} more bytes were dropped: a part keeps 64 KiB of output]\n"
        assert (second["text"], second["dropped"]) == ("small\n", 0)


def test_the_environment_of_a_script_is_small(running, review, isolated, tmp_path):
    older = standin_duckdb(program(isolated, "1.4.4"), "1.4.4", no_agent=False)
    noisy = {"CLAUDECODE": "1", "DUCKDB_AGENT_MODE": "1", "PYTHONPATH": str(tmp_path), "PYTHONSTARTUP": str(tmp_path / "startup.py"), "LC_ALL": "C", "LANG": "C", "SOMETHING": "else"}
    server = running(**noisy)
    path = os.environ["PATH"]

    found = [
        ran(server, review, "python", ["import json, os\nprint(json.dumps(dict(os.environ), sort_keys=True))"], VENV),
        ran(server, review, "sql", ["environment"], INSTALLED),
        ran(server, review, "sql", ["environment"], {"source": "installed", "version": "1.4.4"}),
    ]

    small = {"HOME": str(isolated.home), "PATH": path, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    environments = [json.loads(texts(f)[0]) for f in found]
    if sys.platform == "darwin":
        for environment in environments:
            environment.pop("__CF_USER_TEXT_ENCODING", None)
    assert environments == [small] * 3
    newer, old = starts(program(isolated)), starts(older)
    assert all(start["argv"] == ["-help"] or start["argv"][:1] == ["-no-agent"] for start in newer)
    assert any(start["argv"][:1] == ["-no-agent"] for start in newer)
    assert all("-no-agent" not in start["argv"] for start in old)


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_a_real_duckdb_prints_for_people_whatever_the_server_sees(running, review, isolated, version):
    on = installed_real(isolated, version)
    server = running(CLAUDECODE="1", CODEX_SANDBOX="seatbelt")

    found = ran(server, review, "sql", [f"{SMALL_SQL}\nselect 42 as answer;", "select nope;"], on)

    first, second = texts(found)
    assert first.startswith("┌") and box_holds(first, "answer"), first
    assert second.startswith("Binder Error"), second
    assert "agent" not in first + second


def test_leftover_folders_are_swept_at_start(repo, coduck, start_server, note, tmp_path):
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    root = runs_root()
    root.mkdir(parents=True, mode=0o700)
    dead, live, unlocked = root / "server-1-dead", root / "server-2-live", root / "server-3-unlocked"
    for folder in (dead, live, unlocked):
        (folder / "run-0123" / "work").mkdir(parents=True)
        (folder / "run-0123" / "work" / "made.txt").write_text("x")
    for folder in (dead, live):
        Path(f"{folder}.lock").write_text("")
    outside = tmp_path / "outside"
    (outside / "kept.txt").parent.mkdir()
    (outside / "kept.txt").write_text("x")
    (root / "server-4-link").symlink_to(outside)
    Path(f"{root / 'server-5-link'}.lock").symlink_to(outside / "kept.txt")
    holder = subprocess.Popen([sys.executable, "-c", "import fcntl, sys, time\nf = open(sys.argv[1], 'a')\nfcntl.flock(f, fcntl.LOCK_EX)\nprint('held', flush=True)\ntime.sleep(300)", f"{live}.lock"], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        start_server(run_environment(tmp_path))

        assert not dead.exists() and not Path(f"{dead}.lock").exists() and not unlocked.exists()
        assert not (root / "server-4-link").is_symlink() and not Path(f"{root / 'server-5-link'}.lock").is_symlink()
        assert (outside / "kept.txt").read_text() == "x"
        assert (live / "run-0123" / "work" / "made.txt").exists() and Path(f"{live}.lock").exists()
    finally:
        holder.kill()
        holder.wait()
    with Path(f"{live}.lock").open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_runs_are_off_when_their_folder_is_not_the_users_alone(running, review, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "server-1-dead" / "run-0123").mkdir(parents=True)
    Path(f"{elsewhere / 'server-1-dead'}.lock").write_text("")
    state().mkdir(parents=True, exist_ok=True)
    runs_root().symlink_to(elsewhere)
    cases = {"a link": lambda: None, "open to others": lambda: (runs_root().unlink(), runs_root().mkdir(mode=0o755), runs_root().chmod(0o755)), "no folder": lambda: (runs_root().rmdir(), runs_root().write_text("x"))}
    found = {}

    for name, arrange in cases.items():
        arrange()
        server = running()
        listed = runtimes(server, review)
        refused = start_run(server, review, "sql", ["echo never"], INSTALLED)
        found[name] = (server.reviews()["reviews"] != [], listed["off"], refused.status, refused.json["error"])

    for name, (served, off, status, error) in found.items():
        assert served, name
        assert off is not None and str(runs_root()) in off, name
        assert off.endswith("The server looks again only when it starts again."), name
        assert (status, error) == (409, off), name
    assert "link" in found["a link"][1] and "other" in found["open to others"][1] and "folder" in found["no folder"][1]
    assert (elsewhere / "server-1-dead" / "run-0123").is_dir() and Path(f"{elsewhere / 'server-1-dead'}.lock").exists()


def test_a_run_needs_the_key(running, review, isolated):
    server = running()
    url = f"/api/reviews/{review}/runs"
    body = {"kind": "sql", "file": None, "parts": ["echo keyed"], "on": INSTALLED}
    wrongs = [None, {"X-Coduck-Key": "0" * 64}, {"X-Coduck-Key": keyed()["X-Coduck-Key"][:-1]}, {"X-Coduck-Key": ""}]

    starting = [server.post(url, body, headers=wrong) for wrong in wrongs]
    run = started(server, review, "sql", ["echo keyed"], INSTALLED)
    reading = [server.get(f"/api/runs/{run}", headers=wrong) for wrong in wrongs]
    stopping = [server.delete(f"/api/runs/{run}", headers=wrong) for wrong in wrongs]
    found = finished(server, run)
    listed = server.get(f"/api/reviews/{review}/runtimes")

    for answer in starting + reading + stopping:
        assert answer.status == 403, answer.body
        assert "X-Coduck-Key" in answer.json["error"] and "coduck server key" in answer.json["error"]
    assert (texts(found), found["outcome"]) == (["keyed\n"], "finished")
    assert [s["argv"] for s in starts(program(isolated)) if s["argv"] != ["-help"]] == [["-no-agent"]]
    assert listed.status == 200


def test_the_key_is_the_users_alone(repo, coduck, start_server, note, tmp_path):
    standin_duckdb(Path(os.environ["HOME"]) / ".duckdb" / "cli" / "1.5.6" / "duckdb")
    review = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    before = coduck(tmp_path, "server", "key")
    server = start_server(run_environment(tmp_path))
    path = state() / "key"
    made = path.lstat()
    key = path.read_text()
    printed = coduck(tmp_path, "server", "key")
    server.restart()

    assert (before.status, before.out) == (1, "")
    assert "coduck server run" in before.err
    assert stat.S_ISREG(made.st_mode) and stat.S_IMODE(made.st_mode) == 0o600 and made.st_uid == os.getuid()
    assert re.fullmatch(r"[0-9a-f]{64}\n", key)
    assert (printed.status, printed.out) == (0, key)
    assert path.read_text() == key

    path.chmod(0o640)
    server.restart()
    readable = (runtimes(server, review)["off"], start_run(server, review, "sql", ["echo x"], INSTALLED), coduck(tmp_path, "server", "key"))
    elsewhere = tmp_path / "elsewhere-key"
    elsewhere.write_text(key)
    elsewhere.chmod(0o600)
    path.unlink()
    path.symlink_to(elsewhere)
    server.restart()
    linked = (runtimes(server, review)["off"], start_run(server, review, "sql", ["echo x"], INSTALLED), coduck(tmp_path, "server", "key"))

    for off, refused, command in (readable, linked):
        assert off is not None and str(path) in off
        assert (refused.status, refused.json["error"]) == (409, off)
        assert (command.status, command.out) == (1, "")
        assert str(path) in command.err
    assert "other" in readable[0] and "link" in linked[0]
    assert elsewhere.read_text() == key


def test_a_server_without_its_key_refuses_every_request_about_runs_as_off(running, review):
    server = running()
    (state() / "key").chmod(0o640)
    server.restart()
    listing = f"/api/reviews/{review}/runs"
    some_key = {"X-Coduck-Key": "0" * 64}

    asked = [server.get(listing, headers=some_key), server.get("/api/runs/0123456789abcdef", headers=some_key), server.delete("/api/runs/0123456789abcdef", headers=some_key)]
    unkeyed = [server.get(listing), server.get(listing, headers={"X-Coduck-Key": "not a key"})]

    assert [r.status for r in asked] == [409, 409, 409]
    assert all(r.json["error"].startswith("runs are off: ") for r in asked)
    assert [r.status for r in unkeyed] == [403, 403]


@pytest.mark.parametrize("kind", ["standin", *REAL_VERSIONS])
def test_sql_parts_are_told_apart_and_a_swallowed_line_is_said(running, review, isolated, kind):
    if kind == "standin":
        on = INSTALLED
        middle = ["echo one", "echo two\nswallow until resume", "resume\necho three", "echo four"]
        to_the_end = ["echo one", "echo two\nswallow", "echo three", "echo four"]
    else:
        on = installed_real(isolated, kind)
        middle = [f"{SMALL_SQL}\nselect 1 as a;", "select 'abc", "x' as s;", "select 4 as d;"]
        to_the_end = [f"{SMALL_SQL}\nselect 1 as a;", "select 'abc", "select 3 as c;", "select 4 as d;"]
    server = running()

    closed = ran(server, review, "sql", middle, on, file="apart.sql")
    open_to_the_end = ran(server, review, "sql", to_the_end, on, file="apart.sql")

    measured = STANDIN if kind == "standin" else f"{kind} ({REAL_VERSIONS[kind]})"
    assert [p["joined"] for p in closed["parts"]] == [None, None, 2, None]
    assert texts(closed)[2] == "[its output could not be told apart from that of part 2, where it is shown]\n"
    assert [p["joined"] for p in open_to_the_end["parts"]] == [None, None, None, None]
    assert [h.get("stopped") for h in headers(open_to_the_end)] == [None, None] + ["not run, the program ended in part 2"] * 2
    assert texts(open_to_the_end)[2:] == ["", ""]
    if kind == "standin":
        assert texts(closed) == ["one\n", "two\nthree\n", texts(closed)[2], "four\n"]
        assert texts(open_to_the_end)[:2] == ["one\n", "two\n"]
    else:
        assert box_holds(texts(closed)[0], "a", "1") and box_holds(texts(closed)[3], "d", "4"), texts(closed)
        assert box_holds(texts(closed)[1], "s") and not box_holds(texts(closed)[1], "d"), texts(closed)[1]
        assert box_holds(texts(open_to_the_end)[0], "a", "1")
        assert "Error" in texts(open_to_the_end)[1], texts(open_to_the_end)[1]
        assert headers(open_to_the_end)[1]["exit"] == "1"
    assert all(h["duckdb"] == measured for run in (closed, open_to_the_end) for h in headers(run))


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_only_a_whole_line_coduck_printed_tells_parts_apart(running, review, isolated, version):
    on = installed_real(isolated, version)
    server = running()

    echoed = ran(server, review, "sql", [f"{SMALL_SQL}\n.echo on\nselect 1 as a;", "select 2 as b;", "select 3 as c;"], on)
    quoted = ran(server, review, "sql", [SMALL_SQL, "select 1 as a; /* never closed", "select 2 as b;", "select 3 as c;"], on)

    assert [p["joined"] for p in echoed["parts"]] == [None, None, None]
    for text, mine, others in zip(texts(echoed), ("1", "2", "3"), (("2", "3"), ("1", "3"), ("1", "2")), strict=True):
        assert box_holds(text, mine) and not any(box_holds(text, other) for other in others), text
    assert [p["joined"] for p in quoted["parts"]] == [None, None, None, None]
    assert [h.get("stopped") for h in headers(quoted)] == [None, None] + ["not run, the program ended in part 2"] * 2
    assert "unterminated" in texts(quoted)[1]
    assert not any(box_holds(text, cell) for text in texts(quoted) for cell in ("a", "b", "c"))


@pytest.mark.parametrize("kind", ["standin", *REAL_VERSIONS])
def test_a_sql_file_that_ends_early_says_so(running, review, isolated, kind):
    on = INSTALLED if kind == "standin" else installed_real(isolated, kind)
    first = "echo one" if kind == "standin" else f"{SMALL_SQL}\nselect 1 as a;"
    endings = {"quit": "quit 0", "exit": "quit 3", "bail": "quit 1"} if kind == "standin" else {"quit": ".quit", "exit": ".exit 3", "bail": ".bail on\nselect nope;"}
    server = running()

    found = {name: ran(server, review, "sql", [first, ending, "select 3 as c;" if kind != "standin" else "echo three"], on) for name, ending in endings.items()}

    for name, run in found.items():
        assert [p["joined"] for p in run["parts"]] == [None, None, None], name
        assert headers(run)[2]["stopped"] == "not run, the program ended in part 2", name
        assert texts(run)[2] == "", name
        assert run["outcome"] == "finished", name
    assert [headers(found[name])[1].get("exit") for name in ("quit", "exit", "bail")] == [None, "3", "1"]
    if kind != "standin":
        assert texts(found["bail"])[1].startswith("Binder Error"), texts(found["bail"])[1]


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_measuring_never_shows_as_a_parts_output(running, review, isolated, tmp_path, version):
    on = installed_real(isolated, version)
    target, calls = program(isolated, version), tmp_path / "calls.log"
    real = target.resolve()
    target.unlink()
    target.write_text(f"#!/bin/sh\necho \"$@\" >> {calls}\nexec {real} \"$@\"\n")
    target.chmod(0o755)
    server = running()

    redirected = ran(server, review, "sql", [f"{SMALL_SQL}\nselect 1 as a;", ".output elsewhere.txt\nselect 2 as b;", "select 3 as c;"], on)
    once = ran(server, review, "sql", [f"{SMALL_SQL}\n.once elsewhere.txt\nselect 1 as a;", "select 2 as b;"], on)

    for run in (redirected, once):
        assert not any("coduck" in text for text in texts(run)), texts(run)
        assert all(h["duckdb"] == f"{version} ({REAL_VERSIONS[version]})" for h in headers(run))
    assert "-version" not in calls.read_text().split(), "the run measured in its own process, not by asking the program afterwards"
    assert box_holds(texts(redirected)[0], "a", "1")
    assert texts(redirected)[1] == ""
    assert box_holds(texts(once)[1], "b", "2")


def test_python_parts_are_captured_apart_with_file_line_numbers(running, review):
    server = running()

    found = ran(server, review, "python", ["import sys\ndef f():\n    raise ValueError('deep')\nprint('one')\nprint('one err', file=sys.stderr)", "print('two')\nf()"], VENV, file="invoice.py")
    alone = ran(server, review, "python", ["import sys\nprint('out')\nprint('err', file=sys.stderr)\nraise KeyError('k')"], VENV)

    assert texts(found) == [
        "one\none err\n",
        "two\nTraceback (most recent call last):\n  File \"invoice.py\", line 7, in <module>\n    f()\n  File \"invoice.py\", line 3, in f\n    raise ValueError('deep')\nValueError: deep\n",
    ]
    assert texts(alone) == ["out\nerr\nTraceback (most recent call last):\n  File \"block.py\", line 4, in <module>\n    raise KeyError('k')\nKeyError: 'k'\n"]


def test_a_python_file_is_parsed_once_as_a_whole(running, review):
    server = running()

    future = ran(server, review, "python", ["from __future__ import annotations\ndef f(x: Undefined) -> None:\n    pass", "def g(y: Missing):\n    pass\nprint(g.__annotations__)"], VENV, file="future.py")
    spanning = ran(server, review, "python", ["x = [1,", "2]\nprint(x)"], VENV, file="span.py")
    late = ran(server, review, "python", ["print('never')", "print('nor this')", "def broken(:\n    pass"], VENV, file="late.py")

    assert texts(future) == ["", "{'y': 'Missing'}\n"]
    assert texts(spanning) == ["", "[1, 2]\n"]
    assert texts(late)[:2] == ["", ""]
    assert texts(late)[2].startswith('  File "late.py", line 3\n') and "SyntaxError" in texts(late)[2]
    assert [h.get("stopped") for h in headers(late)] == ["not run, part 3 does not compile"] * 2 + [None]


def test_a_python_file_runs_as_its_main_module(running, review):
    server = running()

    found = ran(server, review, "python", [
        "import os, pickle, sys\ndef double(x):\n    return 2 * x",
        "if __name__ == '__main__':\n    print(os.path.basename(__file__), sorted(os.listdir('.')))\n    print(pickle.loads(pickle.dumps(double))(21))\n    import __main__\n    print(__main__.double is double, os.path.dirname(__file__) == os.getcwd())\n    import multiprocessing\n    with multiprocessing.get_context('spawn').Pool(1) as pool:\n        print(pool.map(double, [1, 2]))",
    ], VENV, file="main.py", timeout=60)
    shown = ran(server, review, "python", ["x = 1", "raise ValueError('shown')"], VENV, file="shown.py")

    assert texts(found) == ["", "main.py ['main.py']\n42\nTrue True\n[2, 4]\n"]
    assert texts(shown)[1] == "Traceback (most recent call last):\n  File \"shown.py\", line 2, in <module>\n    raise ValueError('shown')\nValueError: shown\n"


def test_what_a_python_file_prints_as_it_exits_is_kept(running, review):
    server = running()

    found = ran(server, review, "python", ["import atexit, threading, time\natexit.register(print, 'at exit')\nprint('one')", "def later():\n    time.sleep(0.3)\n    print('from a thread')\nthreading.Thread(target=later).start()\nprint('two')"], VENV)

    assert texts(found) == ["one\n", "two\nfrom a thread\nat exit\n"]
    assert headers(found) == [{"python": PYTHON}, {"python": PYTHON}]


def test_a_failure_while_measuring_is_the_runs_error(running, review):
    server = running()

    found = ran(server, review, "python", ["import sys\nclass Broken:\n    def __getattr__(self, name):\n        raise RuntimeError('no ' + name)\nsys.modules['duckdb'] = Broken()\nprint('ran')"], VENV)

    assert texts(found) == ["ran\n"]
    assert headers(found) == [{"python": PYTHON}]
    assert found["outcome"] == "finished"
    assert found["error"] is not None and "measur" in found["error"] and "RuntimeError" in found["error"]


def test_a_run_stopped_after_its_last_part_says_why(running, review):
    server = running(settings={"coduck.runseconds": "2"})

    found = ran(server, review, "python", ["import threading, time\nthreading.Thread(target=time.sleep, args=(300,)).start()\nprint('done')"], VENV)

    assert texts(found) == ["done\n"]
    assert headers(found)[0]["stopped"] == "time limit 2 s"
    assert found["outcome"] == "stopped"


def test_the_configuration_is_measured_not_declared(repo, running, review, isolated, tmp_path):
    standin_duckdb(program(isolated), "9.9.9", extensions=(("httpfs", "v9.9.9"), ("spatial", "")))
    (repo.worktree / ".venv").rename(tmp_path / "plain-venv")
    make_venv(repo.worktree / ".venv", duckdb="9.9.8", packages={"tinypkg": "1.2.3", "unused": "4.5.6"})
    server = running()

    found = [
        ran(server, review, "sql", ["echo one", "echo two"], INSTALLED),
        ran(server, review, "python", ["import duckdb, tinypkg\nprint(duckdb.__version__)", "print(tinypkg.__version__)"], VENV),
        ran(server, review, "python", ["print('nothing loaded')"], VENV),
    ]

    sql = {"duckdb": STANDIN, "extensions": "httpfs v9.9.9, spatial"}
    assert headers(found[0]) == [sql, sql]
    assert found[0]["configuration"] == sql
    python = {"python": PYTHON, "duckdb": "9.9.8 (standin)", "packages": "tinypkg 1.2.3"}
    assert headers(found[1]) == [python, python]
    assert texts(found[1]) == ["9.9.8\n", "1.2.3\n"]
    assert headers(found[2]) == [{"python": PYTHON}]


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_the_configuration_of_a_real_duckdb_is_measured(running, review, isolated, version):
    on = installed_real(isolated, version)
    server = running()

    found = ran(server, review, "sql", [f"{SMALL_SQL}\nselect 42;"], on)

    assert headers(found) == [{"duckdb": f"{version} ({REAL_VERSIONS[version]})"}]


def test_a_run_is_asked_for_with_what_it_runs_on(repo, running, review, isolated):
    server = running()
    store = sf.state_path(isolated)
    refs = g.refs(repo.root), g.refs(store)
    good = {"kind": "sql", "file": None, "parts": ["echo x"], "on": INSTALLED}
    malformed = [
        good | {"kind": "ruby"},
        good | {"parts": []},
        good | {"parts": "echo x"},
        good | {"parts": ["echo x", 5]},
        good | {"parts": ["echo\0x"]},
        good | {"file": "../x.sql"},
        good | {"file": "a b.sql"},
        good | {"file": ".."},
        good | {"file": "x" * 61 + ".sql"},
        good | {"on": {"source": "installed", "version": "1.5"}},
        good | {"on": {"source": "installed"}},
        good | {"on": {"source": "installed", "version": "1.5.6", "path": "/usr/bin/true"}},
        good | {"on": {"source": "release", "version": "latest"}},
        good | {"on": {"source": "build", "build": "../build"}},
        good | {"on": {"source": "venv"}},
        good | {"on": {"source": "elsewhere"}},
        good | {"kind": "python", "on": INSTALLED},
        good | {"kind": "python", "on": {"source": "spec", "spec": "not an id"}},
        good | {"more": 1},
        {k: v for k, v in good.items() if k != "file"},
    ]
    missing = [
        good | {"on": {"source": "installed", "version": "1.5.5"}},
        good | {"on": {"source": "build", "build": "release"}},
        good | {"kind": "python", "on": {"source": "spec", "spec": "0123abcd"}},
    ]
    url = f"/api/reviews/{review}/runs"

    assert [server.post(url, body, headers=keyed()).status for body in malformed] == [400] * len(malformed)
    assert [server.post(url, body, headers=keyed()).status for body in missing] == [404] * len(missing)
    assert server.post("/api/reviews/9-no-such-review/runs", good, headers=keyed()).status == 404
    assert server.post(url, good, write_header=False, headers=keyed()).status == 403
    assert server.request("DELETE", "/api/runs/0123456789abcdef", write_header=False, headers=keyed()).status == 403
    assert (g.refs(repo.root), g.refs(store)) == refs
    assert starts(program(isolated)) == []


def test_a_release_is_fetched_through_uv_while_preparing(running, review, isolated, tmp_path):
    release = standin_duckdb(tmp_path / "uv-cache" / "duckdb_cli" / "duckdb", "1.5.3")
    hold = tmp_path / "fetched"
    uv = standin_uv(tmp_path / "uv-bin", release=release, hold=hold)
    server = running(path=(uv,))

    run = started(server, review, "sql", ["echo fetched"], {"source": "release", "version": "1.5.3"})
    fetching = until(server, run, lambda found: "Downloading duckdb-cli" in found["prepareText"])
    hold.touch()
    found = finished(server, run)

    assert (fetching["phase"], fetching["preparing"]) == ("preparing", "fetching")
    assert texts(found) == ["fetched\n"]
    assert headers(found) == [{"duckdb": "1.5.3 (standin)"}]
    (call,) = [c for c in uv_calls(uv) if c["argv"][:1] == ["run"]]
    assert call["argv"][:4] == ["run", DOUBLE + "no-project", DOUBLE + "with", "duckdb-cli==1.5.3.*"]
    assert any(start["argv"][:1] == ["-no-agent"] for start in starts(release))


def test_a_specification_runs_through_uv(running, review, tmp_path):
    hold = tmp_path / "fetched"
    interpreter = make_venv(tmp_path / "spec-venv", duckdb="9.9.7") / "bin" / "python"
    uv = standin_uv(tmp_path / "uv-bin", interpreter=interpreter, hold=hold)
    server = running(path=(uv,))
    sid = server.post(f"/api/reviews/{review}/specs", {"name": "two", "python": "3.12", "requirements": ["duckdb==2.0.1", "pandas>=2"]}).expect_ok().json["spec"]

    run = started(server, review, "python", ["import duckdb\nprint('specified')"], {"source": "spec", "spec": sid})
    fetching = until(server, run, lambda found: "Downloading" in found["prepareText"])
    hold.touch()
    found = finished(server, run)

    assert (fetching["phase"], fetching["preparing"]) == ("preparing", "fetching")
    assert texts(found) == ["specified\n"]
    assert headers(found) == [{"python": PYTHON, "duckdb": "9.9.7 (standin)"}]
    (call,) = [c for c in uv_calls(uv) if c["argv"][:1] == ["run"]]
    assert call["argv"][:2] == ["run", DOUBLE + "script"]
    header = call["script"].split("# ///\n")[0] + "# ///\n"
    assert header == '# /// script\n# requires-python = "==3.12.*"\n# dependencies = [\n#     "duckdb==2.0.1",\n#     "pandas>=2",\n# ]\n# ///\n'
    assert "specified" not in call["script"]


@pytest.mark.parametrize("version", REAL_VERSIONS)
def test_a_specification_runs_on_what_uv_has_offline(running, review, version):
    if REAL_UV is None:
        pytest.skip("uv is not on the path")
    probe = subprocess.run(["uv", "run", "-q", DOUBLE + "no-project", DOUBLE + "python", "3.12", DOUBLE + "with", f"duckdb=={version}", "python", "-c", "import duckdb"], env=dict(os.environ, UV_OFFLINE="1", **REAL_UV), capture_output=True, text=True, timeout=60, check=False)
    if probe.returncode != 0:
        pytest.skip(f"uv's cache holds no duckdb {version} for Python 3.12: {probe.stderr.strip()}")
    server = running(UV_OFFLINE="1", **REAL_UV)
    sid = server.post(f"/api/reviews/{review}/specs", {"name": version, "python": "3.12", "requirements": [f"duckdb=={version}"]}).expect_ok().json["spec"]

    found = ran(server, review, "python", [f"import duckdb\ncon = duckdb.connect({SMALL_CONFIG})\nprint(con.sql('select 42 as answer').fetchall())"], {"source": "spec", "spec": sid}, timeout=60)

    assert texts(found) == ["[(42,)]\n"]
    assert headers(found)[0]["duckdb"] == f"{version} ({REAL_VERSIONS[version]})"
    assert headers(found)[0]["python"].startswith("3.12.")
    assert "packages" not in headers(found)[0]


def test_a_branch_venv_is_prepared_before_the_script(repo, running, review, tmp_path):
    built = tmp_path / "built"
    (repo.worktree / ".venv").rename(tmp_path / "plain-venv")
    make_venv(repo.worktree / ".venv", duckdb="9.9.6", before=f"import os\nif not os.path.exists({str(built)!r}):\n    print('building the client')\n    open({str(built)!r}, 'w').close()\n")
    server = running()

    found = ran(server, review, "python", ["import duckdb\nprint('imported')"], VENV)

    assert found["prepareText"] == "building the client\n"
    assert texts(found) == ["imported\n"]
    assert headers(found) == [{"python": PYTHON, "duckdb": "9.9.6 (standin)"}]


def test_the_server_stops_its_runs_when_it_stops(running, review, isolated, tmp_path):
    server = running()
    pid = tmp_path / "child.pid"
    started(server, review, "sql", [f"spawn {pid}\nsleep 300"], INSTALLED)
    child = pid_in(pid)
    (standin,) = starts(program(isolated))[1:]
    assert alive(child) and alive(standin["pid"])

    server.stop()

    assert gone(child) and gone(standin["pid"])
    assert [p.name for p in runs_root().iterdir()] == [".lock"]


def test_a_stop_gives_the_whole_group_its_grace(repo, running, review, tmp_path):
    cleaned, ready = tmp_path / "cleaned", tmp_path / "child.ready"
    child = f"import signal, sys, time\ndef end(*args):\n    time.sleep(1)\n    open({str(cleaned)!r}, 'w').close()\n    sys.exit(0)\nsignal.signal(signal.SIGTERM, end)\nopen({str(ready)!r}, 'w').close()\ntime.sleep(300)\n"
    before = f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {child!r}])\nprint('building the client', flush=True)\ntime.sleep(300)\n"
    (repo.worktree / ".venv").rename(tmp_path / "plain-venv")
    make_venv(repo.worktree / ".venv", duckdb="9.9.6", before=before)
    server = running()

    run = started(server, review, "python", ["print('never')"], VENV)
    until(server, run, lambda found: "building the client" in found["prepareText"] and ready.exists())
    stop(server, run).expect_ok()
    found = finished(server, run, timeout=40)

    assert found["outcome"] == "stopped"
    assert cleaned.exists()


def test_questions_before_a_run_are_stopped_by_cancel(running, review, isolated, tmp_path):
    hang = tmp_path / "help.pid"
    standin_duckdb(program(isolated), hang=hang)
    server = running()

    run = started(server, review, "sql", ["echo never"], INSTALLED)
    child = pid_in(hang)
    begun = time.monotonic()
    stop(server, run).expect_ok()
    found = finished(server, run, timeout=40)

    assert time.monotonic() - begun < 10
    assert (found["outcome"], headers(found)) == ("stopped", [{"stopped": "not run, cancelled while preparing"}])
    assert gone(child) and all(gone(start["pid"]) for start in starts(program(isolated)))


def test_a_script_that_closes_its_outputs_is_still_stopped(running, review):
    server = running(settings={"coduck.runseconds": "2"})

    timed = [
        ran(server, review, "sql", ["echo start\nclose outputs", "echo later"], INSTALLED, timeout=40),
        ran(server, review, "python", ["import os, time\nprint('start')\nos.close(1)\nos.close(2)\ntime.sleep(300)", "print('later')"], VENV, timeout=40),
    ]
    patient = running()
    cancelled = started(patient, review, "sql", ["echo start\nclose outputs"], INSTALLED)
    until(patient, cancelled, lambda found: found["parts"][0]["text"] == "start\n")
    stop(patient, cancelled).expect_ok()
    ended = finished(patient, cancelled, timeout=40)

    for run in timed:
        assert texts(run)[0] == "start\n"
        assert [h["stopped"] for h in headers(run)] == ["time limit 2 s", "not run, the time limit stopped part 1"]
    assert re.fullmatch(r"cancelled at \d+ s", headers(ended)[0]["stopped"])


def test_the_server_keeps_the_last_twenty_finished_runs(running, review):
    server = running()

    runs: list[str] = []
    for n in range(22):
        run = started(server, review, "sql", [f"echo {n}"], INSTALLED)
        finished(server, run)
        runs.append(run)

    assert [server.get(f"/api/runs/{run}", headers=keyed()).status for run in runs] == [404] * 2 + [200] * 20
    assert texts(view(server, runs[2])) == ["2\n"]


def test_what_the_driver_reports_is_bounded(running, review):
    server = running()

    found = ran(server, review, "python", ["import os\nfor fd in range(3, 30):\n    try:\n        os.write(fd, b'x' * 70000)\n    except OSError:\n        pass\nprint('after')"], VENV)

    assert found["outcome"] == "failed"
    assert "KiB" in found["error"] and "driver" in found["error"]


def test_the_disk_limit_stops_a_script(running, review):
    server = running(settings={"coduck.rundisk": "40M"})

    found = ran(server, review, "python", ["import os, time\nprint('filling')\nwith open('big', 'wb') as f:\n    for _ in range(48):\n        f.write(os.urandom(1024**2))\n        f.flush()\ntime.sleep(300)", "print('later')"], VENV, timeout=40)

    assert texts(found) == ["filling\n", ""]
    assert [h["stopped"] for h in headers(found)] == ["disk limit 40 MB", "not run, the disk limit stopped part 1"]
    assert found["outcome"] == "stopped"


def test_the_disk_setting_takes_bytes_and_units_in_either_case(running, review, isolated):
    server = running()
    store = sf.state_path(isolated)
    taken = ["4G", "512m", "2048KB", "3tb", "1073741824", "1024B"]
    refused = ["0", "0G", "4GiB", "1 G", "G", "1234567890123"]

    def limits(value: str):
        g.git(store, "config", "coduck.rundisk", value)
        return server.get(f"/api/reviews/{review}/runs", headers=keyed()).json["limits"]

    assert [limits(value) is not None for value in taken] == [True] * len(taken)
    assert [limits(value) for value in refused] == [None] * len(refused)


def test_a_scope_holds_the_memory_limit_and_every_process(running, review, isolated, tmp_path):
    scopes = user_scopes()
    server = running(settings={"coduck.runmemory": "200M"}, **scopes)
    pid = tmp_path / "escaped.pid"

    big = ran(server, review, "python", ["print('before')\nheld = bytearray(1024 * 1024 * 1024)\nprint('after')", "print('later')"], VENV)
    many = ran(server, review, "python", ["import threading, time\nn = 0\ntry:\n    for _ in range(300):\n        threading.Thread(target=time.sleep, args=(3,), daemon=True).start()\n        n += 1\nexcept RuntimeError:\n    print('refused after', n < 256)"], VENV)
    run = started(server, review, "sql", [f"escape {pid}\nsleep 300"], INSTALLED)
    escaped = pid_in(pid)
    stop(server, run).expect_ok()
    stopped = finished(server, run)

    assert big["limits"] == {"seconds": 60, "memory": "200M", "scope": True}
    assert texts(big)[0] == "before\n"
    assert [h["stopped"] for h in headers(big)] == ["memory limit 200 MB", "not run, the memory limit stopped part 1"]
    assert "exit" not in headers(big)[0]
    assert texts(many) == ["refused after True\n"]
    assert re.fullmatch(r"cancelled at \d+ s", headers(stopped)[0]["stopped"])
    assert gone(escaped)


def test_a_process_that_ignores_the_end_does_not_keep_a_run(running, review, tmp_path):
    scopes = user_scopes()
    server = running(**scopes)
    pid = tmp_path / "stubborn.pid"

    run = started(server, review, "sql", [f"stubborn {pid}\nsleep 300", "echo never"], INSTALLED)
    stubborn = pid_in(pid)
    stop(server, run).expect_ok()
    found = finished(server, run, timeout=40)
    after = [finished(server, started(server, review, "sql", [f"echo {n}"], INSTALLED)) for n in (1, 2)]

    assert found["outcome"] == "stopped"
    assert gone(stubborn)
    assert [texts(a) for a in after] == [["1\n"], ["2\n"]]
    (own,) = [p for p in runs_root().iterdir() if p.is_dir()]
    assert list(own.iterdir()) == []


def test_a_key_that_is_a_pipe_hangs_nothing(repo, coduck, start_server, note, tmp_path):
    review = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    state().mkdir(parents=True, exist_ok=True)
    os.mkfifo(state() / "key", 0o600)

    server = start_server(run_environment(tmp_path))
    printed = coduck(tmp_path, "server", "key", timeout=10)
    off = runtimes(server, review)["off"]

    assert off is not None and f"{state() / 'key'} is no file" in off
    assert (printed.status, printed.out) == (1, "")
    assert f"{state() / 'key'} is no file" in printed.err


def test_the_key_is_checked_first(running, review, tmp_path):
    state().mkdir(parents=True, exist_ok=True)
    (tmp_path / "elsewhere").mkdir()
    runs_root().symlink_to(tmp_path / "elsewhere")
    server = running()
    url, run = f"/api/reviews/{review}/runs", "/api/runs/0123456789abcdef"
    body = {"kind": "sql", "file": None, "parts": ["echo never"], "on": INSTALLED}

    def asked(headers: dict | None) -> list:
        return [server.post(url, body, headers=headers), server.get(run, headers=headers), server.delete(run, headers=headers)]

    without, wrong, right = asked(None), asked({"X-Coduck-Key": "0" * 64}), asked(keyed())
    off = runtimes(server, review)["off"]

    assert off is not None
    assert [a.status for a in without + wrong] == [403] * 6
    assert all("coduck server key" in a.json["error"] for a in without + wrong)
    assert [(a.status, a.json["error"]) for a in right] == [(409, off)] * 3


def test_a_python_files_doc_is_what_its_first_statement_makes_it(running, review):
    server = running()

    later = ran(server, review, "python", ["x = 1", "'not the doc'\nprint(repr(__doc__))"], VENV, file="later.py")
    first = ran(server, review, "python", ["'the doc'", "print(repr(__doc__))"], VENV, file="first.py")
    empty = ran(server, review, "python", ["", "'from part 2'\nprint(repr(__doc__))"], VENV, file="empty.py")

    assert texts(later) == ["", "None\n"]
    assert texts(first) == ["", "'the doc'\n"]
    assert texts(empty) == ["", "'from part 2'\n"]


def test_a_folder_that_cannot_be_entered_is_removed_too(running, review):
    server = running()

    found = ran(server, review, "python", ["import os\nos.makedirs('locked/inner')\nopen('locked/inner/kept.txt', 'w').write('x')\nos.chmod('locked/inner', 0)\nos.chmod('locked', 0)\nprint(os.getcwd())"], VENV)
    folder = Path(texts(found)[0].strip())
    dead = runs_root() / "server-1-dead" / "run-0123" / "work" / "locked"
    dead.mkdir(parents=True)
    (dead / "kept.txt").write_text("x")
    dead.chmod(0)
    running()

    assert not folder.parent.exists()
    assert not (runs_root() / "server-1-dead").exists()


def test_the_server_keeps_the_last_twenty_runs_that_finished(running, review, tmp_path):
    server = running()
    flag = tmp_path / "go"

    slow = started(server, review, "sql", [f"wait for {flag}\necho slow"], INSTALLED)
    quick = []
    for n in range(20):
        run = started(server, review, "sql", [f"echo {n}"], INSTALLED)
        finished(server, run)
        quick.append(run)
    flag.touch()
    finished(server, slow)

    assert [server.get(f"/api/runs/{run}", headers=keyed()).status for run in [slow, *quick]] == [200, 404] + [200] * 19
