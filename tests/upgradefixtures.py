"""The machine, the stand-ins and the versions of the tests of coduck upgrade, rules 560 to 578.

A test's machine is the home and the state folder that tests/conftest.py gives every test, with uv's tool folder and
the folder of its commands, a configuration folder and a data folder inside that home, and a PATH of its own: first
a folder of stand-ins, then the folder of the installed command, then a folder that holds links to the real git, uv
and uvx, then the system's folders. The stand-ins are one Python script under four names. systemctl and launchctl
start and stop the server of the unit or the launch agent the test wrote into the machine's folders, as the user's
service manager would, in the environment the machine's manager has, and say whether it runs, systemctl is-active and
launchctl print each with exit 0 where it does; uv runs the real uv, failing an install or
stopping the command that runs it once the test asks; uvx, there only for the tests of the hand-over, ends with a
status of the test's. Each notes every call with its words. The real uv runs offline, its cache and its Pythons those
of the machine the tests run on, which it only reads and adds to.

Every command a test runs that could reach a service, a tool folder or a state, coduck upgrade, uv tool install,
systemctl and launchctl, goes through Machine.run, which fails the test before it starts anything where the command
would not run in the machine alone.

The candidate is the tree the tests run in, built once per session as a wheel from a copy of it. An older version is
installed from its tag of the repository the tests run in, as deploy/install.md installs one from a clone; uv builds
each tag once and keeps it in its cache.
"""

from __future__ import annotations

import contextlib
import fcntl
import http.client
import json
import os
import plistlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import tomllib
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

import gitfixtures as g
import system
from conftest import Result
from runfixtures import REAL_UV

ROOT = Path(__file__).resolve().parents[1]
DOUBLE = "-" * 2
FORCE = DOUBLE + "force"
FROM = DOUBLE + "from"
USER = DOUBLE + "user"
# The option of uvx that runs a command outside every installed tool, rule 561.
ISOLATED_RUN = DOUBLE + "isolated"
FIRST = (1, 6, 0)
# What uv's tool receipt names as the Python of the tool, as the Quickstart installs it.
PYTHON = "3.12"
QUICKSTART = f"uv tool install -p {PYTHON} coduck"
UNIT = "coduck.service"
MARKS_UNIT = "coduck-herdr-marks.service"
# The label of the test's launch agent, an invented one: rule 564 finds the agent by what it runs.
LABEL = "org.example.coduck"
LIVE_PORT = 8090
# The variables that must name folders of the test's own before anything is installed, stopped or started.
ISOLATED = ("HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "UV_TOOL_DIR", "UV_TOOL_BIN_DIR")
# The words of an install that fails, as the stand-in for uv prints them.
FAILED_INSTALL = ["Resolved 1 package in 3ms", "error: the disk of the invented machine is full"]
# What the stand-in for systemctl says of a start that fails.
START_FAILED = "Job for coduck.service failed because the control process exited with error code."
# The build backend a broken source asks for, which no cache of uv holds.
NO_BACKEND = "uv_build>=99.0"
# The words of the tags of the repository that are versions.
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
FETCH_TAGS = f"the repository the tests run in has no tag v1.6.0: fetch its tags (git fetch {DOUBLE}tags) and run the tests again"


def number(version: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in version.split("."))
    return major, minor, patch


def tree_version() -> str:
    """The version of the tree the tests run in, which its wheel carries."""
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def tags() -> list[str]:
    """Every version a tag of the repository the tests run in names, oldest first."""
    out = g.git(ROOT, "tag", "-l", "v*")
    found = [line[1:] for line in out.split() if TAG.fullmatch(line)]
    return sorted(found, key=number)


def released() -> list[str]:
    """Rule 578: the versions to upgrade from, every tag from v1.6.0 on up to the tree's own version, which a version
    above it cannot be brought down to; none where the tag v1.6.0 is missing."""
    found = tags()
    if "1.6.0" not in found:
        return []
    return [version for version in found if FIRST <= number(version) <= number(tree_version())]


@dataclass(frozen=True)
class Candidate:
    """The tree the tests run in as one wheel: its path, a copy of it in another folder, its version and the skill
    it prints."""

    wheel: Path
    again: Path
    version: str
    skill: bytes


def build_candidate(folder: Path) -> Candidate:
    """Builds the wheel of a copy of the tree into folder, or takes the one a test of another worker of this session
    built there."""
    assert REAL_UV is not None, "the tests of the upgrade run uv, which is not on the PATH"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "build.lock").open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        dist = folder / "dist"
        if not dist.is_dir():
            source = folder / "source"
            shutil.rmtree(source, ignore_errors=True)
            shutil.copytree(ROOT / "src", source / "src", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(ROOT / "docs", source / "docs")
            for named in ("pyproject.toml", "README.md", "LICENSE"):
                shutil.copy(ROOT / named, source / named)
            env = {"PATH": os.environ["PATH"], "HOME": str(folder), "UV_OFFLINE": "1", **REAL_UV}
            built = subprocess.run(["uv", "build", "-q", DOUBLE + "wheel", DOUBLE + "offline", "-o", str(folder / "building"), str(source)], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
            assert built.returncode == 0, f"the candidate's wheel was not built: {built.stderr}"
            (wheel,) = (folder / "building").glob("coduck-*.whl")
            (folder / "again").mkdir()
            shutil.copy(wheel, folder / "again" / wheel.name)
            (folder / "building").rename(dist)
    (wheel,) = dist.glob("coduck-*.whl")
    with zipfile.ZipFile(wheel) as archive:
        skill = archive.read("coduck/SKILL.md")
    return Candidate(wheel, folder / "again" / wheel.name, wheel.name.split("-")[1], skill)


def session_candidate(tmp_path_factory: pytest.TempPathFactory, worker_id: str) -> Candidate:
    """The candidate, built once for the whole run, its workers all reading the one wheel."""
    base = tmp_path_factory.getbasetemp()
    return build_candidate((base if worker_id == "master" else base.parent) / "candidate")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


# The stand-ins, one script that each name runs as its own program. It writes no two hyphens, which no file of the
# tests but the fixtures of git, gh and herdr may hold, and builds the option of the user's manager instead.
STANDIN = r'''
import json
import os
import plistlib
import re
import shlex
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "standins.json")) as kept:
    CONFIG = json.load(kept)
SERVICE = CONFIG["service"]
USER = "-" * 2 + "user"
program = os.path.basename(sys.argv[0])
args = sys.argv[1:]
with open(os.path.join(SERVICE, "calls.jsonl"), "a") as log:
    log.write(json.dumps({"program": program, "args": args}) + "\n")


def armed(name):
    """Whether the test asked for this fault, which happens once."""
    try:
        os.remove(os.path.join(SERVICE, name))
    except FileNotFoundError:
        return False
    return True


def stop_the_caller():
    os.kill(os.getppid(), signal.SIGKILL)


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:
        with open(f"/proc/{pid}/stat") as stat:
            return stat.read().rpartition(")")[2].split()[0] != "Z"
    except FileNotFoundError:
        out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout
        return bool(out.strip()) and not out.strip().startswith("Z")


def pid_file(name):
    return os.path.join(SERVICE, name + ".pid")


def running(name):
    try:
        with open(pid_file(name)) as kept:
            pid = int(kept.read())
    except (FileNotFoundError, ValueError):
        return None
    return pid if alive(pid) else None


def start(name, argv, env, out, err):
    if running(name) is not None:
        return
    with open(out, "ab") as o, open(err, "ab") as e:
        proc = subprocess.Popen(argv, cwd=CONFIG["home"], env=env, stdin=subprocess.DEVNULL, stdout=o, stderr=e, start_new_session=True)
    with open(pid_file(name), "w") as kept:
        kept.write(str(proc.pid))


def stop(name):
    pid = running(name)
    if pid is not None:
        with __import__("contextlib").suppress(OSError):
            os.killpg(pid, signal.SIGTERM)
        deadline = time.monotonic() + 30
        while alive(pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        if alive(pid):
            with __import__("contextlib").suppress(OSError):
                os.killpg(pid, signal.SIGKILL)
    with __import__("contextlib").suppress(FileNotFoundError):
        os.remove(pid_file(name))


def stop_late(name):
    """Returns at once and ends the server a second later, as a service manager that does not wait for it."""
    if os.fork() == 0:
        os.setsid()
        nothing = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(nothing, fd)
        time.sleep(1)
        stop(name)
        os._exit(0)


def ended(name):
    (stop_late if armed("late-stop") else stop)(name)


def unit(name):
    """The command and the environment of a unit of the user's manager, as its file in the machine says them."""
    argv, env = None, dict(CONFIG["manager"])
    with open(os.path.join(CONFIG["units"], name)) as kept:
        for line in kept:
            key, _, value = line.strip().partition("=")
            value = value.replace("%h", CONFIG["home"])
            if key == "ExecStart":
                argv = shlex.split(value)
            elif key == "Environment":
                setting, _, given = shlex.split(value)[0].partition("=")
                env[setting] = given
    return argv, env


def systemctl():
    if len(args) == 3 and args[0] == USER and args[1] == "is-active":
        up = running(args[2]) is not None
        print("active" if up else "inactive")
        sys.exit(0 if up else 3)
    if len(args) != 3 or args[0] != USER or args[1] not in ("start", "stop", "try-restart"):
        sys.stderr.write("the stand-in for systemctl does not know: " + " ".join(args) + "\n")
        sys.exit(64)
    verb, name = args[1], args[2]
    if not os.path.exists(os.path.join(CONFIG["units"], name)):
        sys.stderr.write(f"Failed to {verb} {name}: Unit {name} not found.\n")
        sys.exit(5)
    log = os.path.join(SERVICE, name + ".log")
    if verb == "start" and armed("fail-start"):
        sys.stderr.write(CONFIG["start_failed"] + "\n")
        sys.exit(1)
    if verb == "try-restart":
        was = running(name)
        stop(name)
        if was is not None:
            start(name, *unit(name), log, log)
    elif verb == "stop":
        ended(name)
    else:
        start(name, *unit(name), log, log)
    if armed("stop-after-" + verb):
        stop_the_caller()


def launchctl():
    domain = f"gui/{os.getuid()}"
    if len(args) == 2 and args[0] == "print" and args[1].startswith(domain + "/"):
        label = args[1][len(domain) + 1 :]
        if running(label) is None:
            sys.stderr.write(f'Could not find service "{label}" in domain for user gui: {os.getuid()}\n')
            sys.exit(113)
        print(args[1] + " = {\n\tstate = running\n}")
        return
    if len(args) == 2 and args[0] == "bootout" and args[1].startswith(domain + "/"):
        label = args[1][len(domain) + 1 :]
        if running(label) is None:
            try:
                with open(os.path.join(HERE, "unloaded.json")) as kept:
                    status, said = json.load(kept)
            except FileNotFoundError:
                status, said = 3, "Boot-out failed: 3: No such process"
            sys.stderr.write(said + "\n")
            sys.exit(status)
        ended(label)
        if armed("stop-after-bootout"):
            stop_the_caller()
        return
    if len(args) == 3 and args[0] == "bootstrap" and args[1] == domain:
        with open(args[2], "rb") as kept:
            agent = plistlib.load(kept)
        if running(agent["Label"]) is not None:
            sys.stderr.write("Bootstrap failed: 5: Input/output error\n")
            sys.exit(5)
        env = dict(CONFIG["manager"]) | agent.get("EnvironmentVariables", {})
        start(agent["Label"], agent["ProgramArguments"], env, agent.get("StandardOutPath", os.devnull), agent.get("StandardErrorPath", os.devnull))
        return
    sys.stderr.write("the stand-in for launchctl does not know: " + " ".join(args) + "\n")
    sys.exit(64)


def uv():
    real = CONFIG["uv"]
    if args[:2] == ["tool", "install"]:
        if armed("remove-and-fail-install"):
            for gone in (os.path.join(CONFIG["bin"], "coduck"), os.path.join(CONFIG["tools"], "coduck")):
                subprocess.run(["rm", "-rf", gone], check=True)
            sys.stderr.write("\n".join(CONFIG["failed"]) + "\n")
            sys.exit(2)
        if armed("break-build"):
            project = os.path.join(args[-1], "pyproject.toml")
            with open(project) as kept:
                text = kept.read()
            with open(project, "w") as kept:
                kept.write(re.sub(r"requires = \[[^\]]*\]", 'requires = ["uv_build>=99.0"]', text, count=1))
        if armed("stop-after-install"):
            ended = subprocess.run([real, *args]).returncode
            stop_the_caller()
            sys.exit(ended)
    os.execv(real, [real, *args])


if program == "systemctl":
    systemctl()
elif program == "launchctl":
    launchctl()
elif program == "uv":
    uv()
else:
    sys.exit(CONFIG["uvx"])
'''


@dataclass(frozen=True)
class Call:
    program: str
    args: list[str]


class Machine:
    """One machine of a test, inside the test's folder: its home and state folder are those tests/conftest.py gives
    the test, with uv's tool folder and the folder of its commands in that home as a Quickstart leaves them, the
    service manager's units and launch agents where CoDuck's deploy/ puts them, the stand-ins first on its PATH, and a
    port of its own for the server."""

    def __init__(self, root: Path, home: Path, state: Path) -> None:
        assert REAL_UV is not None, "the tests of the upgrade run uv, which is not on the PATH"
        self.root = root
        self.home = home
        self.state = state
        self.standins = root / "standins"
        self.programs = root / "programs"
        self.service = root / "service"
        self.port = free_port()
        for folder in (self.standins, self.programs, self.service, self.config, self.data, self.tools, self.bin):
            folder.mkdir(parents=True, exist_ok=True)
        for name in ("git", "uv", "uvx"):
            found = shutil.which(name)
            assert found is not None, f"the tests of the upgrade need {name} on the PATH"
            (self.programs / name).symlink_to(Path(found).resolve())
        script = f"#!{sys.executable} -sS\n{STANDIN}"
        for name in ("systemctl", "launchctl", "uv"):
            (self.standins / name).write_text(script)
            (self.standins / name).chmod(0o755)
        self.uvx_status: int | None = None
        self.write_config()

    @property
    def config(self) -> Path:
        return self.home / ".config"

    @property
    def data(self) -> Path:
        return self.home / ".local" / "share"

    @property
    def tools(self) -> Path:
        return self.data / "uv" / "tools"

    @property
    def bin(self) -> Path:
        return self.home / ".local" / "bin"

    @property
    def coduck(self) -> Path:
        return self.bin / "coduck"

    @property
    def units(self) -> Path:
        return self.config / "systemd" / "user"

    @property
    def unit(self) -> Path:
        return self.units / UNIT

    @property
    def marks_unit(self) -> Path:
        return self.units / MARKS_UNIT

    @property
    def agents(self) -> Path:
        return self.home / "Library" / "LaunchAgents"

    @property
    def plist(self) -> Path:
        return self.agents / f"{LABEL}.plist"

    @property
    def agent_log(self) -> Path:
        return self.home / "Library" / "Logs" / "coduck.log"

    @property
    def state_folder(self) -> Path:
        return self.state / "coduck"

    @property
    def store(self) -> Path:
        return self.state_folder / "state.git"

    def backup(self, version: str) -> Path:
        """Rule 566: where the upgrade to version backs the state repository up."""
        return self.state_folder / "backups" / f"before-{version}"

    @property
    def path(self) -> str:
        return os.pathsep.join(map(str, (self.standins, self.bin, self.programs, "/usr/bin", "/bin")))

    def env(self, overrides: dict[str, str | None] | None = None) -> dict[str, str]:
        """The environment of every command of the machine: the test's own, with the variables of uv and of a Python
        environment the tests run in left out, and the machine's folders, PATH and uv."""
        env = {name: value for name, value in os.environ.items() if not name.startswith("UV_") and name not in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME", "XDG_BIN_HOME")}
        env |= {
            "HOME": str(self.home),
            "XDG_STATE_HOME": str(self.state),
            "XDG_CONFIG_HOME": str(self.config),
            "XDG_DATA_HOME": str(self.data),
            "UV_TOOL_DIR": str(self.tools),
            "UV_TOOL_BIN_DIR": str(self.bin),
            "UV_OFFLINE": "1",
            "UV_LINK_MODE": "copy",
            "UV_NO_PROGRESS": "1",
            "PATH": self.path,
            **(REAL_UV or {}),
        }
        for name, value in (overrides or {}).items():
            if value is None:
                env.pop(name, None)
            else:
                env[name] = value
        return env

    def write_config(self) -> None:
        """What the stand-ins read: the machine's folders, the real uv, the environment of the service manager, which
        is the machine's own, and the status the stand-in for uvx ends with."""
        config = {
            "service": str(self.service),
            "home": str(self.home),
            "units": str(self.units),
            "uv": str((self.programs / "uv").resolve()),
            "manager": self.env(),
            "failed": FAILED_INSTALL,
            "start_failed": START_FAILED,
            "bin": str(self.bin),
            "tools": str(self.tools),
            "uvx": self.uvx_status if self.uvx_status is not None else 64,
        }
        (self.standins / "standins.json").write_text(json.dumps(config))

    def stand_in_uvx(self, status: int) -> None:
        """Puts the stand-in for uvx first on the PATH, which notes its words and ends with status."""
        self.uvx_status = status
        self.write_config()
        (self.standins / "uvx").write_text((self.standins / "uv").read_text())
        (self.standins / "uvx").chmod(0o755)

    def source(self, candidate: Candidate) -> Path:
        """A copy of the source the candidate's wheel was built from, in the machine's folder."""
        folder = self.root / "lantern-source"
        shutil.copytree(candidate.wheel.parent.parent / "source", folder, symlinks=True)
        return folder

    def without_uvx(self) -> str:
        """A PATH of the machine on which no uvx is found: the stand-ins, the installed command, git, and the real uv
        beside it."""
        folder = self.root / "no-uvx"
        folder.mkdir(exist_ok=True)
        for name in ("git", "uv", "realpath", "dirname"):
            found = (self.programs / name).resolve() if name in ("git", "uv") else shutil.which(name)
            assert found is not None, f"the tests of the upgrade need {name} on the PATH"
            if not (folder / name).exists():
                (folder / name).symlink_to(Path(found).resolve())
        path = os.pathsep.join(map(str, (self.standins, self.bin, folder)))
        assert shutil.which("uvx", path=path) is None
        return path

    def without_uv(self) -> str:
        """A PATH of the machine on which no uv is found: the stand-ins but the one for uv, git, and the two programs
        that the scripts of the commands of uv's environments run."""
        folder = self.root / "no-uv"
        folder.mkdir(exist_ok=True)
        for name in ("systemctl", "launchctl", "standins.json"):
            if not (folder / name).exists():
                shutil.copy(self.standins / name, folder / name)
        for name in ("git", "realpath", "dirname"):
            found = shutil.which(name)
            assert found is not None, f"the tests of the upgrade need {name} on the PATH"
            if not (folder / name).exists():
                (folder / name).symlink_to(Path(found).resolve())
        path = os.pathsep.join(map(str, (folder, self.bin)))
        assert shutil.which("uv", path=path) is None
        return path

    def isolation_problems(self, argv: Sequence[str], env: dict[str, str]) -> list[str]:
        """Whatever would let the command reach anything outside the machine: a variable of ISOLATED that names no
        folder of the test, a systemctl or a launchctl first on the PATH that is no stand-in, uv not offline, and for
        an upgrade no port of the test's own, which the port of the live server, 8090, never is."""
        own = self.root.resolve()
        problems = [f"{name} is {env.get(name)!r}, no folder of the test" for name in ISOLATED if name not in env or not Path(env[name]).resolve().is_relative_to(own)]
        for name in ("systemctl", "launchctl"):
            first = shutil.which(name, path=env.get("PATH", ""))
            if first is None or Path(first).parent.resolve() not in {self.standins.resolve(), (self.root / "no-uv").resolve()}:
                problems.append(f"the first {name} on the PATH is {first}, no stand-in")
        if env.get("UV_OFFLINE") != "1":
            problems.append("uv is not offline")
        if "UV_CACHE_DIR" not in env:
            problems.append("uv has no cache of its own named")
        if "upgrade" in argv:
            given = list(argv[list(argv).index("upgrade") + 1 :])
            port = given[given.index("-p") + 1] if "-p" in given[:-1] else None
            files = [self.unit, *sorted(self.agents.glob("*.plist"))]
            named = [found for file in files if file.is_file() for found in re.findall(r"(?:-p[\s=]+|<string>-p</string>\s*<string>)(\d+)", file.read_text())]
            if port is None and not named:
                problems.append("the upgrade is given no port and the service names none, so it would ask the live server's")
            if str(LIVE_PORT) in ([port] if port is not None else named):
                problems.append("the upgrade would ask the port of the live server")
        return problems

    def run(self, *argv: object, cwd: Path | None = None, env: dict[str, str | None] | None = None, timeout: float = 120, unread: bool = False) -> Result:
        """Runs a command of the machine, after checking that it runs in the machine alone; with unread, its standard
        output is a pipe whose reader went before it started."""
        words = [str(word) for word in argv]
        full = self.env(env)
        problems = self.isolation_problems(words, full)
        if problems:
            pytest.fail(f"{' '.join(words)} would not run in the test's machine alone: {'; '.join(problems)}", pytrace=False)
        out = subprocess.PIPE
        if unread:
            reader, out = os.pipe()
            os.close(reader)
        try:
            proc = subprocess.run(words, cwd=cwd or self.home, env=full, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.PIPE, text=True, timeout=timeout, check=False)
        finally:
            if unread:
                os.close(out)
        return Result(proc.returncode, proc.stdout or "", proc.stderr)

    def ok(self, *argv: object, cwd: Path | None = None, env: dict[str, str | None] | None = None) -> Result:
        ran = self.run(*argv, cwd=cwd, env=env)
        assert ran.status == 0, f"{' '.join(map(str, argv))} exited with {ran.status}: {ran.err.strip()}"
        return ran

    def installed(self, *args: object, cwd: Path | None = None) -> Result:
        """Runs the installed command."""
        return self.run(self.coduck, *args, cwd=cwd or self.root)

    def installed_version(self) -> str:
        return self.installed("version").out

    def install_tag(self, version: str, tools: Path | None = None, bindir: Path | None = None) -> None:
        """Installs the version from its tag of the repository the tests run in, as deploy/install.md installs one
        from a clone, into the machine's tool folder or into another of the machine's."""
        if not g.git(ROOT, "tag", "-l", f"v{version}").strip():
            pytest.fail(f"the repository the tests run in has no tag v{version}: fetch its tags (git fetch {DOUBLE}tags) and run the tests again", pytrace=False)
        moved: dict[str, str | None] = {} if tools is None else {"UV_TOOL_DIR": str(tools), "UV_TOOL_BIN_DIR": str(bindir)}
        self.ok("uv", "tool", "install", FORCE, "-p", PYTHON, f"git+file://{ROOT}@v{version}", env=moved)
        self.forget_calls()

    def install_wheel(self, wheel: Path) -> None:
        """Installs the wheel as the tool. uvx runs a command of a wheel the tool was installed from in the tool's own
        environment, so a driver run after this one is run from another copy of the wheel."""
        self.ok("uv", "tool", "install", FORCE, "-p", PYTHON, wheel)
        self.forget_calls()

    def dist_info(self) -> Path:
        """The metadata of the installed package in the tool's environment."""
        (found,) = self.tools.glob("coduck/lib/python*/site-packages/coduck-*.dist-info")
        return found

    def came_from(self, origin: dict | None) -> None:
        """Rewrites where the installed command says it came from, its direct_url.json, as an install from an index
        leaves none, and from git or a folder each writes its own."""
        path = self.dist_info() / "direct_url.json"
        if origin is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(json.dumps(origin))

    def receipt(self) -> dict:
        return tomllib.loads((self.tools / "coduck" / "uv-receipt.toml").read_text())

    def write_unit(self, exec_start: str | None = None) -> None:
        """The unit of the server as deploy/coduck.service writes it, its ExecStart with the machine's port."""
        self.units.mkdir(parents=True, exist_ok=True)
        line = exec_start or f"%h/.local/bin/coduck server run -p {self.port}"
        self.unit.write_text(f"[Unit]\nDescription=coduck review server on 127.0.0.1:{self.port}\n\n[Service]\nExecStart={line}\nRestart=on-failure\nRestartSec=5\n\n[Install]\nWantedBy=default.target\n")

    def write_marks_unit(self) -> None:
        self.units.mkdir(parents=True, exist_ok=True)
        self.marks_unit.write_text(f"[Unit]\nDescription=coduck herdr marks\nAfter={UNIT}\n\n[Service]\nExecStart=%h/.local/bin/coduck herdr marks watch -p {self.port}\nRestart=on-failure\nRestartSec=5\n\n[Install]\nWantedBy=default.target\n")

    def write_plist(self, label: str = LABEL, program: Sequence[str] | None = None) -> Path:
        """A launch agent as deploy/coduck.plist writes it, under the label given, its ProgramArguments the server of
        the installed command on the machine's port or the program given; answers its path."""
        self.agents.mkdir(parents=True, exist_ok=True)
        self.agent_log.parent.mkdir(parents=True, exist_ok=True)
        path = self.agents / f"{label}.plist"
        agent = {
            "Label": label,
            "ProgramArguments": list(program) if program is not None else [str(self.coduck), "server", "run", "-p", str(self.port)],
            "EnvironmentVariables": {"PATH": self.path},
            "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False},
            "ThrottleInterval": 5,
            "StandardOutPath": str(self.agent_log),
            "StandardErrorPath": str(self.agent_log),
        }
        path.write_bytes(plistlib.dumps(agent))
        return path

    def systemctl(self, *args: str) -> Result:
        return self.run("systemctl", USER, *args)

    def launchctl(self, *args: str) -> Result:
        return self.run("launchctl", *args)

    def start_service(self) -> None:
        """Starts the service through the stand-in, as the user's manager runs it, and waits for its server."""
        if self.unit.is_file():
            assert self.systemctl("start", UNIT).status == 0
        else:
            assert self.launchctl("bootstrap", f"gui/{os.getuid()}", str(self.plist)).status == 0
        self.wait_answer()
        self.forget_calls()

    def stop_service(self) -> None:
        """Stops the service by hand, as step 1 of the steps by hand does."""
        assert self.systemctl("stop", UNIT).status == 0
        self.forget_calls()

    def calls(self, *programs: str) -> list[Call]:
        """The calls of the stand-ins since the last time the test forgot them, of the programs given or of all."""
        log = self.service / "calls.jsonl"
        found = [Call(**json.loads(line)) for line in log.read_text().splitlines()] if log.exists() else []
        return [call for call in found if not programs or call.program in programs]

    def forget_calls(self) -> None:
        (self.service / "calls.jsonl").unlink(missing_ok=True)

    def arm(self, fault: str) -> None:
        """Asks a stand-in for one fault: break-build, which makes the source of the next install a folder whose build
        backend no cache holds; remove-and-fail-install; fail-start; late-stop, a stop that returns before its server
        ends; or stop-after-stop, stop-after-bootout or stop-after-install, which kill the command that called."""
        (self.service / fault).touch()

    def ask(self, method: str, path: str, body: object = None, port: int | None = None) -> tuple[int, object] | None:
        """One request to the server on the machine's port, or None where nothing answers there."""
        data = b"" if body is None else json.dumps(body).encode()
        at = port or self.port
        conn = http.client.HTTPConnection("127.0.0.1", at, timeout=10)
        try:
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            conn.putheader("Host", f"127.0.0.1:{at}")
            conn.putheader("X-Coduck", "1")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(len(data)))
            conn.endheaders(data)
            resp = conn.getresponse()
            out = resp.read()
        except OSError:
            return None
        finally:
            conn.close()
        return resp.status, json.loads(out) if out else None

    def answer(self) -> dict | None:
        """What GET /api/state answers on the machine's port, None where nothing answers."""
        found = self.ask("GET", "/api/state")
        return found[1] if found is not None and found[0] == 200 and isinstance(found[1], dict) else None

    def wait_answer(self, timeout: float = 30) -> dict:
        deadline = time.monotonic() + timeout
        while (found := self.answer()) is None:
            assert time.monotonic() < deadline, f"no server answered on port {self.port} within {timeout} seconds"
            time.sleep(0.1)
        return found

    def release(self) -> str | None:
        """The release the server on the machine's port says it is, rule 570, None for one that says none or for no
        server."""
        found = self.answer()
        return None if found is None else found.get("release")

    def serve_by_hand(self, command: Path | None = None) -> subprocess.Popen[bytes]:
        """Starts a server by hand on the machine's port, as no service of CoDuck's runs it, and waits for it."""
        log = (self.root / "by-hand.log").open("ab")
        proc = subprocess.Popen([str(command or self.coduck), "server", "run", "-p", str(self.port)], cwd=self.home, env=self.env(), stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        self.wait_answer()
        return proc

    def skill_setting(self, *paths: str) -> None:
        """The git setting coduck.skillpath with each path as a value, in the global configuration of the machine's
        user, as git config's add writes it."""
        config = self.home / ".gitconfig"
        config.write_text("[coduck]\n" + "".join(f"\tskillpath = {path}\n" for path in paths))
        os.environ["GIT_CONFIG_GLOBAL"] = str(config)
        self.write_config()

    def end(self) -> None:
        """Ends every process the machine started, the servers of its service and by hand, and whatever else works in
        its folder."""
        for pid_file in self.service.glob("*.pid"):
            with contextlib.suppress(ValueError, OSError):
                os.killpg(int(pid_file.read_text()), signal.SIGTERM)
        deadline = time.monotonic() + 30
        own = os.getpgid(0)
        while (left := [pid for pid in system.working_in(self.root) if pid != os.getpid()]) and time.monotonic() < deadline:
            for pid in left:
                with contextlib.suppress(OSError):
                    group = os.getpgid(pid)
                    os.killpg(group, signal.SIGTERM) if group != own else os.kill(pid, signal.SIGTERM)
            time.sleep(0.2)
        for pid in system.working_in(self.root):
            if pid != os.getpid():
                with contextlib.suppress(OSError):
                    os.kill(pid, signal.SIGKILL)


@dataclass(frozen=True)
class Fixed:
    """The things the fixed set of rule 578 wrote: the clone of the review and the names of each thing."""

    repo: g.Repo
    product: str
    project: str
    issues: tuple[str, str, str]
    review: str
    pinned: bool

    def reads(self) -> list[tuple[str, ...]]:
        """Every list and every thing of the set as a command prints it with -j: the reads of what the state holds,
        not changes and docs, which print the program's own texts and change with it on purpose."""
        wick, longer, glass = self.issues
        return [
            ("review", "list", "-j", "-a"),
            ("review", "show", "-j", "-r", self.review),
            ("review", "comments", "-j", "-r", self.review),
            ("issue", "list", "-j", "-a"),
            ("issue", "inbox", "-j"),
            *[("issue", "show", "-j", issue) for issue in (wick, longer, glass)],
            *[("issue", "comments", "-j", issue) for issue in (wick, longer, glass)],
            ("project", "list", "-j", "-a"),
            ("project", "show", "-j", self.project),
            ("project", "comments", "-j", self.project),
            ("product", "list", "-j"),
            ("product", "show", "-j", self.product),
            ("held", "list", "-j"),
            ("state", "list", "-j"),
            ("state", "problems", "-j"),
            ("state", "remote", "show", "-j"),
        ]


ORIGIN = "https://example.test/lantern"
# The texts of the fixed set, every one invented.
TEXTS = {
    "product": "A lamp that lights the way home.\n",
    "brief": "Light every room by dusk, and keep it lit until the morning.\n",
    "wick": "The wick is gone within the hour.\n",
    "longer": "A wick of twice the length, rolled tighter.\n",
    "comment": "Measured at fifty minutes in a still room.\n",
    "on a line": "This line says an hour, which is generous.\n",
    "project comment": "Dusk is at six in the winter.\n",
    "review": g.DESCRIPTION,
    "thread": "Why does the notes file grow by one line?\n",
    "note": "Measured by hand on the bench.\n",
}


def write_fixed_set(machine: Machine, pin: bool = True) -> Fixed:
    """Rule 578: the fixed set of things, each written with the installed command, the pin through the server that
    runs; the review's clone has a branch of its own and an origin the product names."""
    notes = machine.root / "notes"
    notes.mkdir(exist_ok=True)

    def text(name: str) -> Path:
        path = notes / f"{name.replace(' ', '-')}.md"
        path.write_text(TEXTS[name])
        return path

    def made(out: str, kind: str) -> str:
        found = re.match(rf"created {kind} ([^\s,]+)", out)
        assert found is not None, out
        return found[1]

    repo = g.make_repo(machine.root / "repos", "lantern", origin=ORIGIN)
    run = machine.installed
    product = made(run("product", "new", "-o", ORIGIN, "-t", "Lantern", text("product")).out, "product")
    project = made(run("project", "new", "-p", product, "-t", "Brighter nights", text("brief")).out, "project")
    wick = made(run("issue", "new", "-p", product, "-t", "Wick burns short", text("wick")).out, "issue")
    longer = made(run("issue", "new", "-p", product, "-t", "Longer wick", text("longer")).out, "issue")
    glass = made(run("issue", "new", "-p", product, "-t", "Thicker glass").out, "issue")
    for step in (
        ("issue", "add", wick, "children", longer),
        ("issue", "add", glass, "blocked-by", wick),
        ("project", "add", project, "issues", wick),
        ("issue", "comment", wick, text("comment")),
        ("issue", "comment", "-l", "1", wick, text("on a line")),
        ("project", "comment", project, text("project comment")),
    ):
        assert run(*step).status == 0, step
    opened = run("review", "new", "-p", product, "-i", project, "-c", wick, text("review"), cwd=repo.worktree)
    found = re.match(r"opened review (\S+) ", opened.out)
    assert found is not None, opened.out + opened.err
    review = found[1]
    assert run("review", "comment", "notes.txt:4", text("thread"), cwd=repo.worktree).status == 0
    assert run("review", "note", "add", text("note"), cwd=repo.worktree).status == 0
    if pin:
        pinned = machine.ask("PUT", f"/api/pins/{project}", {})
        assert pinned is not None and pinned[0] == 200, pinned
    return Fixed(repo, product, project, (wick, longer, glass), review, pin)


@dataclass(frozen=True)
class Kept:
    """What the fixed set printed with -j for each read, and the pins its server answered."""

    outputs: dict[str, object]
    pins: object


def kept(machine: Machine, fixed: Fixed) -> Kept:
    outputs = {}
    for words in fixed.reads():
        ran = machine.installed(*words)
        assert ran.status == 0, f"coduck {' '.join(words)} exited with {ran.status}: {ran.err}"
        outputs[" ".join(words)] = json.loads(ran.out)
    asked = machine.ask("GET", "/api/pins") if fixed.pinned else None
    return Kept(outputs, None if asked is None else asked[1])


def state_refs(machine: Machine) -> dict[str, str]:
    return g.refs(machine.store, "refs/") if machine.store.is_dir() else {}


def bundle_refs(bundle: Path) -> dict[str, str]:
    """The refs a backup's bundle holds, with their objects."""
    out = g.git(bundle.parent, "bundle", "list-heads", str(bundle))
    return {ref: sha for sha, ref in (line.split(" ", 1) for line in out.splitlines() if line)}


@dataclass(frozen=True)
class Snapshot:
    """What a refused upgrade must leave as it was: the installed command's version and its receipt, the refs and
    the log of actions of the state repository, the service's files, the backups, and the release the server says."""

    version: str
    receipt: bytes | None
    refs: dict[str, str]
    log: bytes | None
    unit: bytes | None
    agents: dict[str, bytes]
    backups: list[str]
    answering: bool
    release: str | None


def snapshot(machine: Machine) -> Snapshot:
    receipt = machine.tools / "coduck" / "uv-receipt.toml"
    log = machine.state_folder / "actions.log"
    backups = machine.state_folder / "backups"
    return Snapshot(
        machine.installed_version() if machine.coduck.exists() else "",
        receipt.read_bytes() if receipt.is_file() else None,
        state_refs(machine),
        log.read_bytes() if log.is_file() else None,
        machine.unit.read_bytes() if machine.unit.is_file() else None,
        {path.name: path.read_bytes() for path in sorted(machine.agents.glob("*.plist"))},
        sorted(path.name for path in backups.iterdir()) if backups.is_dir() else [],
        machine.answer() is not None,
        machine.release(),
    )


def upgrade(machine: Machine, candidate: Candidate, *args: object, before: Sequence[str] = (), again: bool = False, cwd: Path | None = None, env: dict[str, str | None] | None = None, timeout: float = 120, unread: bool = False) -> Result:
    """Rule 578: the candidate's driver, the real uvx running its wheel's command outside every tool's environment,
    or with again the copy of the wheel, for a machine whose tool was installed from the wheel; with the options given
    before the command's name; uvx quiet, so that what the driver prints is all there is; with unread, nobody reads
    its standard output."""
    wheel = candidate.again if again else candidate.wheel
    return machine.run(machine.programs / "uvx", "-q", FROM, wheel, "coduck", *before, "upgrade", *args, cwd=cwd, env=env, timeout=timeout, unread=unread)


def upgrade_installed(machine: Machine, *args: object, cwd: Path | None = None, timeout: float = 120) -> Result:
    """The installed command's own upgrade."""
    return machine.run(machine.coduck, "upgrade", *args, cwd=cwd, timeout=timeout)


def lines(text: str) -> list[str]:
    return text.splitlines()


def refusal(result: Result) -> str:
    """The one line of a refusal, which starts with coduck:, and nothing on standard output; fails the test where the
    result is no such refusal."""
    assert (result.out, len(result.err.splitlines())) == ("", 1), (result.status, result.out, result.err)
    assert result.err.startswith("coduck: "), result.err
    return result.err.removesuffix("\n")
