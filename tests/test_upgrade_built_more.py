"""coduck upgrade as built, rules 561 to 574 with the outside round, against stand-ins for uv, uvx, systemctl and
launchctl, so that no test reaches the uv, the service manager or the server of the machine: the tool and the
driver's own record, the service as its manager tells it, the stop, the port and the start, one upgrade at a time,
the backup, the install and the migration's folder, the marks, the skill files and the line for the other machines;
and the suite's own isolation from the tool folders of the machine it runs on."""

import contextlib
import errno
import fcntl
import json
import os
import plistlib
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import gitfixtures as g
import statefixtures as sf
import system
from coduck import common, migrations, upgrade
from conftest import NAMES, VERSION, Result, environment

ROOT = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent
DOUBLE = "-" * 2
USER = f"{DOUBLE}user"
OLD = "1.6.0"
UID = os.getuid()
SKILL = (ROOT / "src" / "coduck" / "SKILL.md").read_bytes()
# The installed command of an older version: its version, and a server whose answer holds no release.
OLD_COMMAND = """#!{python}
import http.server, json, sys
if sys.argv[1:] == ["version"]:
    print("coduck {old}")
    sys.exit(0)
class Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({{"version": None, "name": "default"}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("-p") + 1])), Answer).serve_forever()
"""
# The installed command once the stand-in uv installed: this checkout.
NEW_COMMAND = '#!/bin/sh\nexec {python} -m coduck "$@"\n'
# An installed command of another version than the one asked for, and one whose interpreter is gone.
OTHER_COMMAND = '#!/bin/sh\necho "coduck 9.9.9"\n'
BROKEN_COMMAND = "#!/nowhere/python\n"
# What every stand-in shares: a log of its calls, and the server of the installed command, started in a session of
# its own and stopped with it.
COMMON = """#!{python}
import json, os, pathlib, plistlib, shlex, signal, subprocess, sys, time
sys.path.insert(0, {tests!r})
import system
folder = pathlib.Path({folder!r})
with open(folder / (pathlib.Path(sys.argv[0]).name + ".txt"), "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
pid = folder / "server.pid"

def running():
    return pid.exists() and system.alive(int(pid.read_text()))

def stop():
    if not pid.exists():
        return False
    number = int(pid.read_text())
    try:
        os.killpg(number, signal.SIGTERM)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + 60
    while system.alive(number) and time.monotonic() < deadline:
        time.sleep(0.05)
    pid.unlink()
    return True

def start(argv):
    if running():
        return
    with open(folder / "server.log", "ab") as out:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
    pid.write_text(str(proc.pid))
"""
SYSTEMCTL = """
words = [word for word in sys.argv[1:] if word != {user!r}]
action, unit = words
if action == "is-active" and (folder / "quiet-state").exists():
    sys.exit(1)
if action == "is-active":
    up = unit == "coduck.service" and running()
    print("active" if up else "inactive")
    sys.exit(0 if up else 3)
if action == "stop" and (folder / "refuse-stop").exists():
    sys.stderr.write("Failed to stop " + unit + ": the stand-in refuses\\n")
    sys.exit(1)
if action == "start" and (folder / "refuse-start").exists():
    sys.stderr.write("Job for " + unit + " failed because the control process exited with error code.\\n")
    sys.exit(1)
if action == "try-restart" and (folder / "refuse-marks").exists():
    sys.stderr.write("Failed to try-restart " + unit + ": the stand-in refuses\\n")
    sys.exit(1)
if unit == "coduck.service" and action == "stop" and (folder / "late-stop").exists() and pid.exists():
    number = int(pid.read_text())
    pid.unlink()
    subprocess.Popen([sys.executable, "-c", f"import os, signal, time; time.sleep(1.5); os.killpg({{number}}, signal.SIGTERM)"], start_new_session=True)
elif unit == "coduck.service" and action == "stop":
    stop()
elif unit == "coduck.service" and action == "start":
    config = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config")
    text = (config / "systemd" / "user" / unit).read_text()
    line = [line for line in text.splitlines() if line.startswith("ExecStart=")][-1]
    start(shlex.split(line.removeprefix("ExecStart=").replace("%h", os.environ["HOME"])))
"""
LAUNCHCTL = """
if sys.argv[1] == "print":
    if running():
        print("state = running")
        sys.exit(0)
    sys.stderr.write("Could not find service in domain for user gui\\n")
    sys.exit(113)
if sys.argv[1] == "bootout" and not stop():
    sys.stderr.write("Boot-out failed: 3: No such process\\n")
    sys.exit(3)
if sys.argv[1] == "bootstrap":
    with open(sys.argv[3], "rb") as handle:
        start(plistlib.load(handle)["ProgramArguments"])
"""
UV = """
words = sys.argv[1:]
command = pathlib.Path(os.environ["UV_TOOL_BIN_DIR"]) / "coduck"
if words == ["tool", "dir"]:
    print(os.environ["UV_TOOL_DIR"])
elif words == ["tool", "dir", {bin!r}]:
    print(os.environ["UV_TOOL_BIN_DIR"])
elif words[:2] == ["tool", "install"]:
    refused = [name for name in ("refuse-install", "refuse-install-gone", "refuse-install-broken") if (folder / name).exists()]
    if "refuse-install-gone" in refused:
        command.unlink()
    if "refuse-install-broken" in refused:
        command.write_text({broken!r})
    if refused:
        print("error: the stand-in installs nothing")
        sys.exit(2)
    command.write_text({other!r} if (folder / "install-other").exists() else {installed!r})
    command.chmod(0o755)
else:
    sys.exit(64)
"""
UVX = """
sys.exit(0)
"""
# The calls of the service managers that read their state and change nothing.
READS = ("is-active", "print")


def configured(pairs: list[tuple[str, str]]) -> dict[str, str]:
    """The environment through which git takes these settings, a key that repeats among them, above every file."""
    env = {"GIT_CONFIG_COUNT": str(len(pairs))}
    for n, (key, value) in enumerate(pairs):
        env |= {f"GIT_CONFIG_KEY_{n}": key, f"GIT_CONFIG_VALUE_{n}": value}
    return env


def free_port() -> int:
    with socket.socket() as held:
        held.bind(("127.0.0.1", 0))
        return held.getsockname()[1]


@dataclass
class Machine:
    """A machine of the test's own: its tool folders, the stand-ins first on its PATH, and the environment the
    upgrade runs in."""

    root: Path
    home: Path
    tools: Path
    bindir: Path
    stand: Path
    port: int
    settings: list[tuple[str, str]] = field(default_factory=list)
    path: str | None = None
    records: Path | None = None
    user_config: Path | None = None
    by_hand: list[int] = field(default_factory=list)

    @property
    def env(self) -> dict[str, str | None]:
        return {
            "XDG_DATA_HOME": str(self.root / "data"),
            "UV_TOOL_DIR": str(self.tools),
            "UV_TOOL_BIN_DIR": str(self.bindir),
            "UV_OFFLINE": "1",
            "PATH": self.path or f"{self.stand}{os.pathsep}{os.environ['PATH']}",
            "PYTHONPATH": None if self.records is None else str(self.records),
            **({} if self.user_config is None else {"GIT_CONFIG_GLOBAL": str(self.user_config)}),
            **configured([*NAMES.items(), *self.settings]),
        }

    def isolated(self) -> dict[str, str | None]:
        """The environment, once every folder the upgrade may write is the test's own and the first uv, systemctl
        and launchctl on its PATH are the stand-ins, and uvx the stand-in or none."""
        full = environment(self.env)
        for name in ("HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "UV_TOOL_DIR", "UV_TOOL_BIN_DIR"):
            assert Path(full[name]).resolve().is_relative_to(self.root.resolve()), name
        assert full["UV_OFFLINE"] == "1"
        for program in ("uv", "systemctl", "launchctl"):
            assert Path(shutil.which(program, path=full["PATH"]) or "") == self.stand / program, program
        assert shutil.which("uvx", path=full["PATH"]) in (None, str(self.stand / "uvx"))
        return self.env

    def came_from(self, direct_url: dict | None, version: str = VERSION) -> None:
        """Makes the command's own distribution, as importlib reads it first on the path, one of the version given
        that came from where direct_url says, or from an index where it is None, in place of the checkout's editable
        install."""
        self.came_from_text(None if direct_url is None else json.dumps(direct_url), version)

    def came_from_text(self, text: str | None, version: str = VERSION) -> None:
        record = self.root / "records" / "coduck.dist-info"
        record.mkdir(parents=True, exist_ok=True)
        (record / "METADATA").write_text(f"Metadata-Version: 2.1\nName: coduck\nVersion: {version}\n")
        (record / "direct_url.json").unlink(missing_ok=True)
        if text is not None:
            (record / "direct_url.json").write_text(text)
        self.records = record.parent

    def from_a_wheel(self) -> Path:
        wheel = self.root / f"coduck-{VERSION}-py3-none-any.whl"
        self.came_from({"url": wheel.as_uri(), "archive_info": {}})
        return wheel

    def tool(self, python: str = "3.12") -> None:
        """The tool's environment in uv's tool folder as far as the upgrade reads it: its receipt."""
        (self.tools / "coduck").mkdir(parents=True, exist_ok=True)
        (self.tools / "coduck" / "uv-receipt.toml").write_text(f'[tool]\npython = "{python}"\n')

    def as_tool(self) -> None:
        """The checkout as the installed command: a Python environment of its own at TOOLDIR/coduck, with a receipt,
        that imports the checkout's code, and the command in uv's folder of commands that runs it."""
        environment_folder = self.tools / "coduck"
        subprocess.run([sys.executable, "-m", "venv", f"{DOUBLE}without-pip", str(environment_folder)], check=True, capture_output=True)
        (site,) = environment_folder.glob("lib/python*/site-packages")
        (site / "checkout.pth").write_text(f"{ROOT / 'src'}\n")
        self.tool()
        self.installed(f'#!/bin/sh\nexec {environment_folder / "bin" / "python"} -m coduck "$@"\n')

    def run_installed(self, *args: object) -> Result:
        proc = subprocess.run([str(self.bindir / "coduck"), *map(str, args)], cwd=self.root, env=environment(self.isolated()), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
        return Result(proc.returncode, proc.stdout, proc.stderr)

    def installed(self, text: str) -> None:
        self.bindir.mkdir(parents=True, exist_ok=True)
        (self.bindir / "coduck").write_text(text)
        (self.bindir / "coduck").chmod(0o755)

    def unit(self, exec_start: str | None = None) -> Path:
        unit = self.home / ".config" / "systemd" / "user" / "coduck.service"
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(f"[Service]\nExecStart={exec_start or f'{self.bindir}/coduck server run -p {self.port}'}\n")
        return unit

    def start_unit(self) -> None:
        subprocess.run([str(self.stand / "systemctl"), USER, "start", "coduck.service"], env=environment(self.isolated()), check=True)
        self.wait(lambda: self.release() is not None)

    def serve_by_hand(self, port: int) -> None:
        """A server of the older version that no service runs, on the port."""
        script = self.root / "by-hand"
        script.write_text(OLD_COMMAND.format(python=sys.executable, old=OLD))
        script.chmod(0o755)
        proc = subprocess.Popen([str(script), "server", "run", "-p", str(port)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.by_hand.append(proc.pid)
        self.wait(lambda: upgrade.served(port) is not None)

    def wait(self, done) -> None:
        deadline = time.monotonic() + 20
        while not done():
            assert time.monotonic() < deadline, "the server did not come up"
            time.sleep(0.05)

    def calls(self, program: str) -> list[list[str]]:
        log = self.stand / f"{program}.txt"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def changes(self, program: str) -> list[list[str]]:
        """The calls of a service manager that change anything, its reads of the service's state left out."""
        return [call for call in self.calls(program) if not set(call) & set(READS)]

    def release(self) -> str | None:
        return upgrade.served(self.port)


def stand_in(folder: Path, name: str, body: str) -> None:
    program = folder / name
    program.write_text(COMMON.format(python=sys.executable, tests=str(TESTS), folder=str(folder)) + body)
    program.chmod(0o755)


def ended(group: int) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(group, signal.SIGTERM)
    deadline = time.monotonic() + 60
    while system.group_members(group) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert system.group_members(group) == []


@pytest.fixture
def machine(tmp_path: Path, isolated) -> Iterator[Machine]:
    stand = tmp_path / "stand"
    stand.mkdir()
    found = Machine(tmp_path, isolated.home, tmp_path / "tools", tmp_path / "bin", stand, free_port())
    stand_in(stand, "systemctl", SYSTEMCTL.format(user=USER))
    stand_in(stand, "launchctl", LAUNCHCTL)
    stand_in(stand, "uv", UV.format(bin=f"{DOUBLE}bin", installed=NEW_COMMAND.format(python=sys.executable), other=OTHER_COMMAND, broken=BROKEN_COMMAND))
    stand_in(stand, "uvx", UVX)
    found.tools.mkdir()
    yield found
    pid = stand / "server.pid"
    for group in [*([int(pid.read_text())] if pid.exists() else []), *found.by_hand]:
        ended(group)


@pytest.fixture
def dead_port() -> Iterator[int]:
    held = socket.socket()
    try:
        held.bind(("127.0.0.1", 0))
        port = held.getsockname()[1]
        # Linux refuses a connection to a port that is bound and not listened on, so the port is held against other
        # tests. macOS drops it unanswered, so there the port is given up, and only chance keeps another from it.
        if sys.platform == "darwin":
            held.close()
        yield port
    finally:
        held.close()


def lines(text: str) -> list[str]:
    return text.splitlines()


def older_running(machine: Machine, coduck, tmp_path: Path, state: bool = True) -> None:
    """The scene of most tests: the older version installed as a tool of this uv, its unit running, a state
    repository with one product where asked, and the driver of this version from a wheel."""
    if state:
        coduck.ok(tmp_path, "product", "new", "-t", "Lantern")
    machine.from_a_wheel()
    machine.installed(OLD_COMMAND.format(python=sys.executable, old=OLD))
    machine.tool()
    machine.unit()
    machine.start_unit()


def backup_of() -> Path:
    return common.state_dir() / "backups" / f"before-{VERSION}"


# The steps, rules 564 and 566 to 572.


def test_the_driver_stops_installs_migrates_starts_and_writes_on_the_units_port(machine, coduck, tmp_path):
    """Rules 564 and 566 to 572: the unit its manager says runs is stopped and asked until it runs no more, the port of
    its ExecStart; an install from the driver's wheel without forcing, with the Python of the tool's receipt, checked
    for T; a backup; the migration's lines; a server confirmed as this version and the skill of a path under the home
    folder; then a second run that finds nothing to do, which leaves the server running this version as it is."""
    older_running(machine, coduck, tmp_path)
    wheel = machine.root / f"coduck-{VERSION}-py3-none-any.whl"
    machine.settings = [("coduck.skillpath", "~/skills/coduck/SKILL.md")]
    skill = machine.home / "skills" / "coduck" / "SKILL.md"

    first = coduck(tmp_path, "upgrade", env=machine.isolated())
    after_first = machine.release()
    uv_first = machine.calls("uv")
    second = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (first.status, first.err) == (0, "")
    assert lines(first.out) == [
        "stopped the server",
        f"backed up the state repository into {backup_of()}",
        f"installed coduck {VERSION}",
        migrations.NOTHING_LEFT,
        migrations.IN_FORMAT,
        f"started the server, which answers as {VERSION}",
        f"wrote the skill to {skill}",
        f"coduck is now {VERSION}, from {OLD}; coduck changes -s {OLD} prints what changed",
    ]
    assert after_first == VERSION
    assert (backup_of() / "state.bundle").is_file()
    assert skill.read_bytes() == SKILL
    assert uv_first == [["tool", "dir"], ["tool", "dir", f"{DOUBLE}bin"], ["tool", "install", "-p", "3.12", str(wheel)]]
    assert (second.status, second.out, second.err) == (0, f"coduck {VERSION} is installed, the state repository is in its format, the server runs {VERSION} and the skill is current\n", "")
    assert [call[1] for call in machine.changes("systemctl")] == ["start", "stop", "start"]
    assert machine.release() == VERSION


def agent(folder: Path, name: str, arguments: list[str]) -> Path:
    """A launch agent's plist in the folder, labelled by its name, running the arguments."""
    plist = folder / f"{name}.plist"
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps({"Label": f"test.{name}", "ProgramArguments": arguments}))
    return plist


def test_a_launch_agent_found_by_what_it_runs_that_does_not_run_is_bootstrapped_alone(machine, coduck, tmp_path):
    """Rules 564 to 566: where no unit is, the launch agent whose arguments run coduck server run, an agent of
    another program beside it passed over, its label and its port its plist's own; launchctl print says it does not
    run, so nothing is booted out. With no state repository here the upgrade installs and starts alone, and last
    names the other state repository of the machine; a second run, which finds nothing to do, says in its one line
    that no skill file is set."""
    machine.from_a_wheel()
    machine.installed(OLD_COMMAND.format(python=sys.executable, old=OLD))
    machine.tool()
    agents = machine.home / "Library" / "LaunchAgents"
    agent(agents, "another-program", [str(machine.bindir / "other"), "server", "run", "-p", "1"])
    plist = agent(agents, "lantern-server", [str(machine.bindir / "coduck"), "server", "run", "-p", str(machine.port)])
    (common.state_dir() / "repositories" / "team" / "state.git").mkdir(parents=True)
    other = "the upgrade took the current state repository alone; bring each other one along, team, with coduck state switch NAME and coduck state migrate"

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())
    again = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, ran.err) == (0, "")
    assert lines(ran.out) == [
        f"installed coduck {VERSION}",
        f"started the server, which answers as {VERSION}",
        f"no skill file is set; git config {DOUBLE}global {DOUBLE}add coduck.skillpath FILE sets one, which every upgrade keeps current",
        f"coduck is now {VERSION}, from {OLD}; coduck changes -s {OLD} prints what changed",
        other,
    ]
    assert (again.status, lines(again.out), again.err) == (0, [f"coduck {VERSION} is installed, the state repository is in its format, the server runs {VERSION} and no skill file is set", other], "")
    assert machine.changes("launchctl") == [["bootstrap", f"gui/{UID}", str(plist)]]
    assert ["print", f"gui/{UID}/test.lantern-server"] in machine.calls("launchctl")
    assert machine.release() == VERSION
    assert not common.state_repository().exists()


def test_two_launch_agents_of_the_server_are_refused_by_name(machine, coduck, tmp_path):
    """Rule 564: two plists that run coduck server run are a refusal that names both, before anything changes."""
    machine.from_a_wheel()
    machine.installed(OLD_COMMAND.format(python=sys.executable, old=OLD))
    machine.tool()
    agents = machine.home / "Library" / "LaunchAgents"
    first = agent(agents, "lantern-a", [str(machine.bindir / "coduck"), "server", "run", "-p", str(machine.port)])
    second = agent(agents, "lantern-b", ["/opt/pond/coduck", "server", "run"])

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == f"coduck: more than one launch agent runs coduck server run: {first}, {second}; take away all but one and run the upgrade again\n"
    assert machine.calls("launchctl") == []
    assert [call[:2] for call in machine.calls("uv")] == [["tool", "dir"], ["tool", "dir"]]


# Rule 563: what the driver reads first.


def test_a_coduck_that_no_tool_of_this_uv_owns_is_refused_before_anything_changes(machine, coduck, tmp_path):
    """Rule 563 with the outside round: a coduck in uv's folder of commands whose tool folder holds no receipt, as
    one pipx or another tool folder put there, is not installed as a uv tool here: refused before the stop and the
    backup."""
    coduck.ok(tmp_path, "product", "new", "-t", "Lantern")
    machine.from_a_wheel()
    machine.installed(OLD_COMMAND.format(python=sys.executable, old=OLD))
    machine.unit()
    machine.start_unit()

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == f"coduck: CoDuck is not installed as a uv tool here, since no tool of this uv owns {machine.bindir / 'coduck'}: {machine.tools / 'coduck' / 'uv-receipt.toml'} is not there; install it as the Quickstart does, uv tool install -p 3.12 coduck, or upgrade by the steps by hand of the page upgrading\n"
    assert machine.changes("systemctl") == [[USER, "start", "coduck.service"]]
    assert not backup_of().exists()
    assert machine.release() == ""


@pytest.mark.parametrize(
    ("text", "version"),
    [("", VERSION), ("[]", VERSION), ("{}", VERSION), ('{"url": "file:///nowhere", "vcs_info": {}}', VERSION), ('{"url": "", "archive_info": {}}', VERSION), ('{"url": "http://[", "archive_info": {}}', VERSION), (None, "1.7.1.dev1")],
)
def test_a_driver_whose_own_record_cannot_be_read_is_refused_in_words_before_anything_else(machine, coduck, tmp_path, dead_port, text, version):
    """Rule 563 with the outside round: a direct_url.json of the driver's distribution that names no source as uv
    writes one, and a version of the driver that is not three numbers, are each a refusal in one line, before uv is
    asked anything."""
    machine.came_from_text(text, version)

    ran = coduck(tmp_path, "upgrade", "-p", dead_port, env=machine.isolated())

    assert (ran.status, ran.out) == (1, "")
    if text is None:
        assert ran.err == f"coduck: this coduck's version, {version}, is not three numbers joined by dots as a release's is; run the upgrade of a release, as the page upgrading shows\n"
    else:
        assert ran.err == f"coduck: cannot read where this coduck came from: the direct_url.json of its distribution holds {text!r}, which names no source as uv writes one\n"
    assert machine.calls("uv") == []


def test_an_installed_command_that_prints_bytes_that_are_no_text_is_refused_with_what_it_printed(machine, coduck, tmp_path, dead_port):
    """Rule 563 with the last pass: what a program prints is read with its bytes that are no text replaced, so an
    installed command whose version holds such a byte is refused with what it printed, never with a traceback."""
    machine.from_a_wheel()
    machine.installed("#!/bin/sh\nprintf 'coduck 1.6.0\\377\\n'\n")
    machine.tool()

    ran = coduck(tmp_path, "upgrade", "-p", dead_port, env=machine.isolated())

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == f"coduck: cannot read the version of the installed command: {machine.bindir / 'coduck'} version printed 'coduck 1.6.0�'\n"


def test_a_driver_that_is_an_editable_install_is_refused_before_it_reads_more(machine, coduck, tmp_path, dead_port):
    """Rule 563: the driver runs from a checkout under development, whose distribution is an editable install, which
    is no release to install: refused before it reads the installed command or the service."""
    machine.installed(OLD_COMMAND.format(python=sys.executable, old=OLD))
    machine.tool()
    machine.unit()

    ran = coduck(tmp_path, "upgrade", "-p", dead_port, env=machine.isolated())

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == f"coduck: this coduck {VERSION} runs from a checkout under development, an editable install, which is no release to install; run the upgrade of a release, as the page upgrading shows\n"
    assert (machine.calls("uv"), machine.calls("systemctl")) == ([["tool", "dir"]], [])


# Rule 564: the service as its manager tells it.


@pytest.mark.parametrize(("manager", "answered"), [("says inactive", "inactive"), ("says nothing", "exit 1")])
def test_a_unit_that_does_not_run_with_a_server_on_its_port_is_refused_with_no_stop_and_no_start(machine, coduck, tmp_path, manager, answered):
    """Rule 564 with the outside round and the last pass: the unit is there but its manager says it does not run, and
    a server started by hand answers on the port: refused in the words for a server no service runs, with what the
    manager answered, its words or its exit status where it said nothing, nothing stopped and nothing started."""
    coduck.ok(tmp_path, "product", "new", "-t", "Lantern")
    machine.from_a_wheel()
    machine.installed(OLD_COMMAND.format(python=sys.executable, old=OLD))
    machine.tool()
    machine.unit()
    machine.serve_by_hand(machine.port)
    if manager == "says nothing":
        (machine.stand / "quiet-state").write_text("")

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == f"coduck: a server answers on port {machine.port} that no service of CoDuck's runs; stop it, run the upgrade again, and start it yourself after; systemctl {USER} is-active coduck.service answered: {answered}\n"
    assert machine.calls("systemctl") == [[USER, "is-active", "coduck.service"]]


def test_a_service_that_still_runs_after_its_stop_is_refused_in_the_managers_words(machine, coduck, tmp_path):
    """Rule 564 with the outside round: the stop's exit status decides nothing by itself; where the manager still says
    the service runs 10 seconds after the stop, the upgrade is refused with the manager's words, nothing changed."""
    older_running(machine, coduck, tmp_path)
    (machine.stand / "refuse-stop").write_text("")

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == f"coduck: the service still runs 10 seconds after systemctl {USER} stop coduck.service, so nothing changed: Failed to stop coduck.service: the stand-in refuses\n"
    assert [call[1] for call in machine.changes("systemctl")] == ["start", "stop"]
    assert not backup_of().exists()
    assert subprocess.run([str(machine.bindir / "coduck"), "version"], capture_output=True, text=True, check=True).stdout == f"coduck {OLD}\n"


def test_a_port_still_answered_after_the_stop_starts_the_service_again_and_says_so(machine, coduck, tmp_path):
    """Rule 564 with the outside round: the service ran and its manager says it stopped, but a server no service runs
    still answers on the port 10 seconds later: the service is started again, since it ran, and the upgrade is
    refused, saying that start went through."""
    coduck.ok(tmp_path, "product", "new", "-t", "Lantern")
    machine.from_a_wheel()
    machine.installed(OLD_COMMAND.format(python=sys.executable, old=OLD))
    machine.tool()
    elsewhere = free_port()
    machine.unit(f"{machine.bindir}/coduck server run -p {elsewhere}")
    subprocess.run([str(machine.stand / "systemctl"), USER, "start", "coduck.service"], env=environment(machine.isolated()), check=True)
    machine.wait(lambda: upgrade.served(elsewhere) is not None)
    machine.serve_by_hand(machine.port)
    (machine.stand / "systemctl.txt").unlink()

    ran = coduck(tmp_path, "upgrade", "-p", machine.port, env=machine.isolated())

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == f"coduck: a server answers on port {machine.port} that no service of CoDuck's runs; stop it, run the upgrade again, and start it yourself after; the service is started again\n"
    assert [call[1] for call in machine.changes("systemctl")] == ["stop", "start"]
    assert not backup_of().exists()


def test_a_server_that_ends_after_its_stop_returned_is_waited_for(machine, coduck, tmp_path):
    """Rule 564: a service manager that returns before the server has ended, as launchd's bootout may, is no server
    that no service runs: the driver asks the manager and the port again until neither says it runs, and goes on."""
    older_running(machine, coduck, tmp_path, state=False)
    (machine.stand / "late-stop").write_text("")

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, ran.err) == (0, "")
    assert lines(ran.out)[:3] == ["stopped the server", f"installed coduck {VERSION}", f"started the server, which answers as {VERSION}"]
    assert machine.release() == VERSION


def test_the_port_of_a_unit_is_the_last_p_of_its_last_execstart():
    """Rule 564: the -p of the unit's ExecStart, as a word of its own, joined to its value or joined to it by =, the
    last of several as the command reads them, and of the last ExecStart; none where it passes none, and none where
    what follows the = is no number."""
    assert upgrade.unit_port("[Service]\nExecStart=%h/.local/bin/coduck server run -p 8091\n") == 8091
    assert upgrade.unit_port("[Service]\nExecStart = /opt/coduck server run -p8092\n") == 8092
    assert upgrade.unit_port("[Service]\nExecStart=/opt/coduck server run -p=8095\n") == 8095
    assert upgrade.unit_port("[Service]\nExecStart=/opt/coduck server run -p 8091 -p 8092\n") == 8092
    assert upgrade.unit_port("[Service]\nExecStart=/opt/coduck server run -p8091 -p 8094\n") == 8094
    assert upgrade.unit_port("[Service]\nExecStart=/opt/coduck server run -p 8091 -p=8096\n") == 8096
    assert upgrade.unit_port("[Service]\nExecStart=/opt/coduck server run -p=8091 -p8097\n") == 8097
    assert upgrade.unit_port("ExecStart=/x/coduck server run -p 1\nExecStart=/x/coduck server run -p 8093\n") == 8093
    assert upgrade.unit_port("[Service]\nExecStart=%h/.local/bin/coduck server run\n") is None
    assert upgrade.unit_port("[Service]\nExecStart=/x/coduck 'server run -p 1\n") is None
    assert [upgrade.unit_port(f"[Service]\nExecStart=/opt/coduck server run {word}\n") for word in ("-p=", "-p=x", "-p=8091x", "-p==8091")] == [None] * 4


def test_the_port_of_a_launch_agent_is_the_last_p_of_its_arguments():
    """Rule 564: the -p of the launch agent's ProgramArguments is read as the unit's: as a word of its own, joined
    to its value or joined to it by =, the last of several; none where it passes none, and none where what follows
    the = is no number."""
    run = ["/opt/coduck", "server", "run"]

    assert [upgrade.port_in([*run, *words]) for words in (["-p", "8091"], ["-p8092"], ["-p=8093"])] == [8091, 8092, 8093]
    assert [upgrade.port_in([*run, *words]) for words in (["-p", "8091", "-p=8094"], ["-p=8091", "-p", "8095"])] == [8094, 8095]
    assert [upgrade.port_in([*run, *words]) for words in ([], ["-p="], ["-p=x"], ["-p", "=8091"])] == [None] * 4


# Rule 566: one upgrade at a time, and the backup.


def test_a_second_upgrade_while_one_runs_is_refused_before_anything_changes(machine, coduck, tmp_path):
    """Rule 566 with the outside round: the driver holds upgrade.lock in the state folder for its whole run; another
    upgrade meanwhile is refused before it reads the installed command or stops anything."""
    older_running(machine, coduck, tmp_path)
    lock = common.state_dir() / "upgrade.lock"
    handle = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        ran = coduck(tmp_path, "upgrade", env=machine.isolated())
    finally:
        os.close(handle)
    after = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == "coduck: another coduck upgrade runs on this machine; wait until it ends, and run the upgrade again if it did not finish\n"
    assert after.status == 0, after.err
    assert [call[1] for call in machine.changes("systemctl")] == ["start", "stop", "start"]


@pytest.mark.parametrize("start", ["goes through", "fails"])
def test_a_backup_that_fails_starts_the_service_again_and_refuses_with_the_reason(machine, coduck, tmp_path, start):
    """Rule 566 with the outside round: a backup that cannot be written starts the service again, since it ran, and
    the upgrade is refused with the reason, saying whether that start went through, with the manager's words where
    it did not."""
    older_running(machine, coduck, tmp_path)
    (common.state_dir() / "backups").write_text("Not a folder.\n")
    if start == "fails":
        (machine.stand / "refuse-start").write_text("")
    again = ", the service is started again" if start == "goes through" else f", the service could not be started again: systemctl {USER} start coduck.service failed: Job for coduck.service failed because the control process exited with error code."

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, lines(ran.out)) == (1, ["stopped the server"])
    assert ran.err == f"coduck: the backup into {backup_of()} failed: Not a directory; coduck {OLD} is still installed{again}; nothing else changed\n"
    assert [call[1] for call in machine.changes("systemctl")] == ["start", "stop", "start"]
    if start == "goes through":
        machine.wait(lambda: machine.release() == "")
    else:
        assert machine.release() is None
    assert [call for call in machine.calls("uv") if call[:2] == ["tool", "install"]] == []


def test_a_backup_that_fails_halfway_leaves_the_earlier_backup_as_it_was(machine, coduck, tmp_path):
    """Rule 566 with the last pass: the backup is written into a folder beside its place and moved there only once
    it is whole, so a backup that fails after it began writing, here at the copy of the registry of clones, leaves an
    earlier backup byte for byte as it was and no folder of its own behind, and nothing else changed is true."""
    older_running(machine, coduck, tmp_path)
    coduck.ok(tmp_path, "state", "backup", str(backup_of()))
    earlier = {str(path.relative_to(backup_of())): path.read_bytes() for path in sorted(backup_of().rglob("*")) if path.is_file()}
    coduck.ok(tmp_path, "issue", "new", "-p", "1-lantern", "-t", "Written after the earlier backup")
    registry = common.state_dir() / "clones.json"
    registry.write_text('{"format": 1, "clones": {}}\n')
    registry.chmod(0)

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())
    registry.chmod(0o600)

    assert (ran.status, lines(ran.out)) == (1, ["stopped the server"])
    assert ran.err == f"coduck: the backup into {backup_of()} failed: Permission denied; coduck {OLD} is still installed, the service is started again; nothing else changed\n"
    assert {str(path.relative_to(backup_of())): path.read_bytes() for path in sorted(backup_of().rglob("*")) if path.is_file()} == earlier
    assert sorted(path.name for path in backup_of().parent.iterdir()) == [backup_of().name]


# Rule 567: the install, checked.


def test_an_install_that_fails_with_the_older_version_kept_names_the_backup_it_took(machine, coduck, tmp_path):
    """Rule 567 with the last pass: where uv fails and the older version is still installed, the words name the
    backup the upgrade took, which did change, in place of saying that nothing else changed."""
    older_running(machine, coduck, tmp_path)
    (machine.stand / "refuse-install").write_text("")

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, lines(ran.out)) == (1, ["stopped the server", f"backed up the state repository into {backup_of()}"])
    assert ran.err == f"error: the stand-in installs nothing\ncoduck: uv could not install coduck {VERSION}, as its last lines above say; coduck {OLD} is still installed, the service is started again; the backup from before is in {backup_of()}\n"
    assert [call[1] for call in machine.changes("systemctl")] == ["start", "stop", "start"]


@pytest.mark.parametrize("left", ["no command", "a command that cannot be run"])
def test_an_install_that_leaves_no_usable_command_keeps_the_server_stopped(machine, coduck, tmp_path, left):
    """Rule 567: where the failed install took the installed command away, or left one that cannot be run at all, uv's
    lines are shown, the service is not started again, and the words say that no usable command is installed, that
    the server is stopped, where the backup is and that the page upgrading says how to install a version again."""
    older_running(machine, coduck, tmp_path)
    (machine.stand / ("refuse-install-gone" if left == "no command" else "refuse-install-broken")).write_text("")

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, lines(ran.out)) == (1, ["stopped the server", f"backed up the state repository into {backup_of()}"])
    assert ran.err == f"error: the stand-in installs nothing\ncoduck: uv could not install coduck {VERSION}, as its last lines above say, and no usable command of CoDuck is installed now; the server is stopped; the backup from before is in {backup_of()}; the page upgrading says how to install a version again\n"
    assert [call[1] for call in machine.changes("systemctl")] == ["start", "stop"]
    assert machine.release() is None


def test_an_install_that_puts_another_version_in_place_keeps_the_server_stopped(machine, coduck, tmp_path):
    """Rule 567 with the outside round: after uv reports success the installed command must print T; where it prints
    another version, as a folder or a branch that moved on since the driver was built, the server stays stopped and
    the words name that version and its own upgrade, which finishes."""
    older_running(machine, coduck, tmp_path)
    (machine.stand / "install-other").write_text("")

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, lines(ran.out)) == (1, ["stopped the server", f"backed up the state repository into {backup_of()}"])
    assert ran.err == f"coduck: uv installed coduck 9.9.9 and not {VERSION}, since its source moved on after this upgrade started; the server is stopped; the backup from before is in {backup_of()}; coduck upgrade 9.9.9, the upgrade of the version installed, finishes it\n"
    assert [call[1] for call in machine.changes("systemctl")] == ["start", "stop"]
    assert machine.release() is None


# Rule 568: the migration's folder, and rule 574: the line for the other machines.


def test_a_temporary_folder_inside_a_repository_is_refused_before_anything_changes(machine, coduck, tmp_path):
    """Rule 568 with the outside round: the empty folder the migration runs in is made before anything changes; where
    it lies inside a git repository, as with TMPDIR inside a clone, the upgrade is refused naming that repository and
    TMPDIR, and the folder is taken away again."""
    older_running(machine, coduck, tmp_path)
    repo = g.make_repo(tmp_path / "clones")
    inside = repo.worktree / "tmp"
    inside.mkdir()
    shared = Path(g.git(repo.worktree, "rev-parse", f"{DOUBLE}path-format=absolute", f"{DOUBLE}git-common-dir").strip()).resolve()

    ran = coduck(tmp_path, "upgrade", env={**machine.isolated(), "TMPDIR": str(inside)})

    assert (ran.status, ran.out) == (1, "")
    assert ran.err.startswith(f"coduck: the empty folder the migration runs in, {inside}/coduck-migration-"), ran.err
    assert ran.err.endswith(f", lies inside the git repository {shared}; set TMPDIR to a folder outside every repository and run the upgrade again\n"), ran.err
    assert list(inside.iterdir()) == []
    assert [call[1] for call in machine.changes("systemctl")] == ["start"]
    assert not backup_of().exists()


def test_the_line_for_the_other_machines_comes_right_after_the_migration_that_rewrote(machine, coduck, tmp_path, repo, note, isolated):
    """Rule 574 with the outside round: where the migration rewrote refs of a state repository that has a remote, the
    line that says the other machines must follow comes right after the migration's lines, before the start, so a
    start that is not confirmed cannot lose it."""
    name = coduck.opened(coduck(repo.worktree, "review", "new", note("# Trim the wick\n\nShorter, so it burns slower.\n")))
    store = common.state_repository()
    g.as_format_8(store, name, repo.root)
    bare = g.init_bare(tmp_path / "remotes" / "state.git")
    g.git(store, "config", "remote.origin.url", str(bare))
    g.git(store, "push", "-q", str(bare), "refs/heads/main:refs/heads/main", "refs/coduck/*:refs/coduck/*")
    # The remote holds everything by the push by hand, which no server took in, so the log's open waits for nothing.
    (common.state_dir() / "actions.log").unlink()
    machine.from_a_wheel()
    machine.installed(OLD_COMMAND.format(python=sys.executable, old=OLD))
    machine.tool()
    machine.unit()
    machine.start_unit()
    other = f"the migration rewrote the state repository, so every other machine that shares its remote must be upgraded to {VERSION} before it can read what this one writes from now on"

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, ran.err) == (0, ""), ran.err
    printed = lines(ran.out)
    assert other in printed, printed
    assert printed[printed.index(other) + 1] == f"started the server, which answers as {VERSION}"
    assert printed[printed.index(other) - 1].startswith("brought "), printed


@pytest.mark.parametrize("repos", ["a folder", "bytes that are no text"])
def test_a_migration_that_fails_otherwise_than_by_refusing_leaves_the_server_stopped(machine, coduck, tmp_path, repos):
    """Rule 568 with the last pass: a migration that raises in place of refusing, as where the list of registered
    repos of the state folder is a folder or holds bytes that are no text, ends as a refusal does: no server is
    started, and the words give the reason, name the backup and the two ways on."""
    older_running(machine, coduck, tmp_path)
    listed = common.state_dir() / "repos"
    if repos == "a folder":
        listed.mkdir()
    else:
        listed.write_bytes(b"\xff\n")
    failure = f"Is a directory: {listed}" if repos == "a folder" else "'utf-8' codec can't decode byte 0xff in position 0: invalid start byte"

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, lines(ran.out)) == (1, ["stopped the server", f"backed up the state repository into {backup_of()}", f"installed coduck {VERSION}"])
    assert ran.err == f"coduck: the migration failed: {failure}, so no server is started; the backup from before is in {backup_of()}; mend what it names and run coduck upgrade {VERSION} again, or go back as the page upgrading says\n"
    assert [call[1] for call in machine.changes("systemctl")] == ["start", "stop"]
    assert machine.release() is None


@pytest.mark.parametrize("ends", ["refusing", "failing"])
def test_the_line_for_the_other_machines_comes_before_the_words_of_a_migration_that_moved_refs_and_then_ended(isolated, coduck, tmp_path, monkeypatch, capsys, ends):
    """Rule 574 with the last pass: the line for the other machines is printed where the move of a ref is known, also
    when the migration then refuses or fails, before the words of its end, so that no run loses it."""
    coduck.ok(tmp_path, "product", "new", "-t", "Lantern")
    store = common.state_repository()
    g.git(store, "config", "remote.origin.url", str(tmp_path / "remotes" / "state.git"))
    broken = tmp_path / "pins.json"

    def moved_then_ended(map_file: Path | None, cwd: Path | None = None) -> migrations.Report:
        sf.hand_commit(store, {"products/2-pond.md": sf.product("Pond")})
        if ends == "failing":
            raise OSError(errno.EIO, "Input/output error", str(broken))
        return migrations.Report(["brought 1 review to format 9 in the state repository"], ["the pins of the pins file could not be brought in"])

    monkeypatch.setattr(migrations, "migrate", moved_then_ended)
    empty = tmp_path / "empty"
    empty.mkdir()
    run = upgrade.Run(upgrade.Said(), None, False, 0, None, store, tmp_path / "bin" / "coduck", OLD, VERSION, tmp_path, upgrade.Source("index"), empty, lambda folder: None)
    other = f"the migration rewrote the state repository, so every other machine that shares its remote must be upgraded to {VERSION} before it can read what this one writes from now on"
    ways = f"no server is started; no backup was taken; mend what {'the migration named' if ends == 'refusing' else 'it names'} and run coduck upgrade {VERSION} again, or go back as the page upgrading says"

    with pytest.raises(common.Refused) as ended:
        upgrade.migrated(run, store, empty)
    said = capsys.readouterr()

    if ends == "refusing":
        assert (lines(said.out), lines(said.err)) == (["brought 1 review to format 9 in the state repository", other], ["coduck: the pins of the pins file could not be brought in"])
        assert str(ended.value) == f"the migration refused, so {ways}"
    else:
        assert (lines(said.out), said.err) == ([other], "")
        assert str(ended.value) == f"the migration failed: Input/output error: {broken}, so {ways}"


# Rule 569: the start, the confirmation and the marks.


def test_a_marks_restart_that_fails_is_said_in_one_line_and_the_upgrade_goes_on(machine, coduck, tmp_path):
    """Rule 569 with the outside round: where the restart of the marks fails, one line says so with the manager's
    words, and the upgrade goes on to its end."""
    older_running(machine, coduck, tmp_path, state=False)
    (machine.home / ".config" / "systemd" / "user" / "coduck-herdr-marks.service").write_text("[Service]\nExecStart=/bin/true\n")
    (machine.stand / "refuse-marks").write_text("")

    ran = coduck(tmp_path, "upgrade", env=machine.isolated())

    assert (ran.status, ran.err) == (0, "")
    assert lines(ran.out)[:4] == [
        "stopped the server",
        f"installed coduck {VERSION}",
        f"started the server, which answers as {VERSION}",
        f"did not restart the marks in herdr: systemctl {USER} try-restart coduck-herdr-marks.service failed: Failed to try-restart coduck-herdr-marks.service: the stand-in refuses",
    ]


def test_a_server_that_does_not_answer_as_this_version_names_where_its_log_is(monkeypatch, dead_port):
    """Rule 569: the words that end an upgrade whose server does not answer as T in time give the command that shows
    the unit's log, or the file the launch agent names, or say that it names none."""
    monkeypatch.setattr(upgrade, "CONFIRM_SECONDS", 0.3)
    monkeypatch.setattr(upgrade, "LOOK_SECONDS", 0.05)
    nothing = [sys.executable, "-c", ""]
    logs = {"systemd": f"journalctl {USER} -u coduck.service shows its log", "launchd": "its log is the file /tmp/x/coduck.log", "none": "the launch agent /tmp/x.plist names no file for its log"}

    said = {}
    for kind, log in logs.items():
        with pytest.raises(common.Refused) as refused:
            upgrade.started(upgrade.Service(kind, nothing, nothing, nothing, None, log, False), dead_port, "9.9.9")
        said[kind] = str(refused.value)

    assert said == {kind: f"the server did not answer as 9.9.9 on port {dead_port} within 0.3 seconds; {log}" for kind, log in logs.items()}


def test_a_start_that_failed_is_named_in_the_words_of_a_server_not_confirmed(monkeypatch, dead_port):
    """Rule 569: where the start command failed, the words of a server not confirmed give what it said, then where
    the log is."""
    monkeypatch.setattr(upgrade, "CONFIRM_SECONDS", 0.3)
    monkeypatch.setattr(upgrade, "LOOK_SECONDS", 0.05)
    failing = [sys.executable, "-c", "import sys; sys.stderr.write('Unit coduck.service not found.\\n'); sys.exit(5)"]
    log = f"journalctl {USER} -u coduck.service shows its log"

    with pytest.raises(common.Refused) as refused:
        upgrade.started(upgrade.Service("systemd", failing, failing, failing, None, log, False), dead_port, "9.9.9")

    assert str(refused.value) == f"the server did not answer as 9.9.9 on port {dead_port} within 0.3 seconds; {shlex.join(failing)} failed: Unit coduck.service not found.; {log}"


# Rule 571: the skill.


def at_t(machine: Machine) -> None:
    """A machine where this version is installed as a tool of this uv already, with no service and no state
    repository, so that the skill is the one step with anything to do."""
    machine.from_a_wheel()
    machine.installed(NEW_COMMAND.format(python=sys.executable))
    machine.tool()


def test_the_skill_is_written_through_a_link_and_a_path_that_is_not_absolute_is_named(machine, coduck, tmp_path, dead_port):
    """Rule 571 with the outside round: a skill path that is a link is written through it, to the file it names, the
    link left as it was; a value that is no absolute path once ~ is expanded is named as one the upgrade cannot write,
    which ends it with exit 1 once the rest is done."""
    at_t(machine)
    target = tmp_path / "agents" / "coduck" / "SKILL.md"
    target.parent.mkdir(parents=True)
    target.write_text("The skill of a version before.\n")
    link = tmp_path / "skills" / "coduck" / "SKILL.md"
    link.parent.mkdir(parents=True)
    link.symlink_to(target)
    machine.settings = [("coduck.skillpath", str(link)), ("coduck.skillpath", "agents/SKILL.md")]

    ran = coduck(tmp_path, "upgrade", "-p", dead_port, env=machine.isolated())

    assert ran.status == 1
    assert lines(ran.out) == [f"wrote the skill to {link}", f"started no server, since no service of CoDuck's is set up here and nothing answered on port {dead_port}", f"coduck is now {VERSION}"]
    assert ran.err == "coduck: cannot write the skill to agents/SKILL.md: it is no absolute path\n"
    assert (link.is_symlink(), target.read_bytes()) == (True, SKILL)
    assert not (tmp_path / "agents" / "SKILL.md").exists()


def test_a_skill_link_that_cannot_be_followed_is_named_and_the_files_after_it_are_written(machine, coduck, tmp_path, dead_port):
    """Rule 571 with the last pass: a skill path that is a link to itself cannot be followed: it is named as a file
    the upgrade cannot write, and the skill files after it are still written."""
    at_t(machine)
    loop = tmp_path / "skills" / "loop" / "SKILL.md"
    loop.parent.mkdir(parents=True)
    loop.symlink_to(loop)
    after = tmp_path / "agents" / "coduck" / "SKILL.md"
    machine.settings = [("coduck.skillpath", str(loop)), ("coduck.skillpath", str(after))]

    ran = coduck(tmp_path, "upgrade", "-p", dead_port, env=machine.isolated())

    assert ran.status == 1
    assert ran.err == f"coduck: cannot write the skill to {loop}: it is a link that cannot be followed\n"
    assert lines(ran.out) == [f"wrote the skill to {after}", f"started no server, since no service of CoDuck's is set up here and nothing answered on port {dead_port}", f"coduck is now {VERSION}"]
    assert after.read_bytes() == SKILL


def test_a_skill_path_set_for_the_user_is_written_before_any_state_repository_exists(machine, coduck, tmp_path, dead_port):
    """Rule 571: the setting is read as CoDuck reads its settings, through the state repository's path with git's own
    layers; on a machine with no state repository yet, a skill path in the user's own git configuration is read and
    the skill written there."""
    at_t(machine)
    skill = tmp_path / "agents" / "coduck" / "SKILL.md"
    machine.user_config = tmp_path / "gitconfig"
    machine.user_config.write_text(f"[coduck]\n\tskillpath = {skill}\n")

    ran = coduck(tmp_path, "upgrade", "-p", dead_port, env=machine.isolated())

    assert (ran.status, ran.err) == (0, "")
    assert f"wrote the skill to {skill}" in lines(ran.out)
    assert skill.read_bytes() == SKILL
    assert not common.state_repository().exists()


# Rule 561: the installed command.


def test_the_installed_command_of_a_folder_takes_the_steps_itself_and_refuses_another_version(machine, tmp_path, dead_port):
    """Rules 561 and 571: the installed command, its environment being the tool's, came from a folder, which names no
    other version: without VERSION, and with its own, it takes the driver's steps, which install nothing; a newer
    VERSION is refused with the line to type, and an older one too. The skill goes to every path the setting gives,
    and one it cannot write ends the upgrade with exit 1 once the rest is done."""
    machine.as_tool()
    source = tmp_path / "lantern-source"
    machine.came_from({"url": source.as_uri(), "dir_info": {}})
    blocked = tmp_path / "a-file"
    blocked.write_text("")
    skill = machine.home / "skills" / "coduck" / "SKILL.md"
    unwritable = blocked / "coduck" / "SKILL.md"
    machine.settings = [("coduck.skillpath", "~/skills/coduck/SKILL.md"), ("coduck.skillpath", str(unwritable))]
    port = ("-p", str(dead_port))
    no_server = f"started no server, since no service of CoDuck's is set up here and nothing answered on port {dead_port}"
    last = f"coduck is now {VERSION}"

    newest = machine.run_installed("upgrade", *port)
    own = machine.run_installed("upgrade", *port, VERSION)
    newer = machine.run_installed("upgrade", *port, "99.0.0")
    older = machine.run_installed("upgrade", *port, OLD)

    assert (newest.status, lines(newest.out)) == (1, [f"wrote the skill to {skill}", no_server, last]), newest.err
    assert (own.status, lines(own.out)) == (1, [f"the skill at {skill} was current", no_server, last])
    assert newest.err == own.err == f"coduck: cannot write the skill to {unwritable}: Not a directory\n"
    assert skill.read_bytes() == SKILL
    assert (newer.status, newer.out, newer.err) == (1, "", f"coduck: coduck was installed from a file, {source}, which names no other version; run the newer one from its own file with uvx {DOUBLE}from FILE coduck upgrade\n")
    assert (older.status, older.out, older.err) == (1, "", f"coduck: {OLD} is older than coduck {VERSION}, which is installed, and CoDuck does not go back; the page upgrading says how to go back by hand\n")
    assert machine.calls("uvx") == []
    assert [call for call in machine.calls("uv") if call[:2] == ["tool", "install"]] == []


def test_the_installed_command_hands_over_through_uvx_outside_every_tool_and_refuses_without_it(machine, dead_port):
    """Rule 561: the installed command from an index, asked for a newer version, runs uvx with its isolated
    environment, the source, its port and the version, and ends with uvx's status; where the PATH holds no uvx, it is
    refused in words."""
    machine.as_tool()
    machine.came_from(None)

    handed = machine.run_installed("upgrade", "-p", dead_port, "99.0.0")
    (machine.stand / "uvx").unlink()
    machine.path = os.pathsep.join([str(machine.stand), "/usr/bin", "/bin"])
    without = machine.run_installed("upgrade", "-p", dead_port, "99.0.0")

    assert (handed.status, handed.out, handed.err) == (0, "", "")
    assert machine.calls("uvx") == [[f"{DOUBLE}isolated", f"{DOUBLE}from", "coduck==99.0.0", "coduck", "upgrade", "-p", str(dead_port), "99.0.0"]]
    assert (without.status, without.out) == (1, "")
    assert without.err == "coduck: the upgrade to a newer version runs through uvx, and the PATH holds no uvx; install uv with its uvx, or follow the steps by hand of the page upgrading\n"


def test_the_installed_command_past_the_newest_tag_of_its_git_source_takes_the_steps_itself(machine, tmp_path, dead_port):
    """Rule 561: without VERSION, a git source whose newest tag is older than the installed command, as an install
    from a commit past that tag, counts as its own version: it takes the steps itself and hands over to nobody."""
    repo = g.make_repo(tmp_path / "repos")
    g.git(repo.root, "tag", "v1.6.0")
    machine.as_tool()
    machine.came_from({"url": repo.root.as_uri(), "vcs_info": {"vcs": "git", "commit_id": "0" * 40, "requested_revision": "main"}})

    ran = machine.run_installed("upgrade", "-p", dead_port)

    assert (ran.status, ran.err) == (0, "")
    assert lines(ran.out)[-2:] == [f"started no server, since no service of CoDuck's is set up here and nothing answered on port {dead_port}", f"coduck is now {VERSION}"]
    assert machine.calls("uvx") == []


# The suite's own isolation.


def test_no_tool_folder_of_the_machine_reaches_a_test():
    """The suite's isolation takes uv's tool folders out of every test's environment, so that a test which reaches
    the driver never sees the tool folder of the machine it runs on."""
    assert [name for name in ("UV_TOOL_DIR", "UV_TOOL_BIN_DIR") if name in os.environ] == []


def test_the_tool_folders_of_the_machine_are_taken_out_where_they_are_set(tmp_path):
    """The test before, run where the machine's environment names both tool folders."""
    named = {"UV_TOOL_DIR": str(tmp_path / "tools"), "UV_TOOL_BIN_DIR": str(tmp_path / "bin")}
    ran = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:xdist", f"{__file__}::test_no_tool_folder_of_the_machine_reaches_a_test"], cwd=ROOT, env={**os.environ, **named}, capture_output=True, text=True, timeout=120, check=False)

    assert ran.returncode == 0, ran.stdout + ran.stderr
