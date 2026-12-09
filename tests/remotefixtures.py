"""What the tests of the remote of the state repository share: remotes that are bare repositories or folders in the
test's own folder, so that no push leaves it; the git configuration of a test, with git allowed no protocol but
local paths; a git first on the path that notes every call it is given and can hold a call, hang a push, leave a
or leave a process behind; the command lines of a server and of a command whose limits are short; the
refs that go to a remote; and the pusher's view as the server answers it."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import gitfixtures as g
import statefixtures as sf
from conftest import NAMES, Result, environment, git_config
from pagefixtures import until

MAIN = sf.MAIN
COMMENTS = sf.COMMENTS
KEY = "remote.origin.url"
# The limits of the design, in seconds: how soon a change is pushed, when a push that hangs is stopped, and when the
# test that setting a remote runs is stopped.
SOON = 5
TIMEOUT = 300
TEST = 15
# What a wait allows beyond the time the design gives, on a machine that runs a whole suite at once.
SLACK = 5
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+00:00")
HEX16 = re.compile(r"[0-9a-f]{16}")
# The pusher's view without a remote, but for what it says of the log of actions, which it says with or without one,
# rule 398 (LOGGED).
NOTHING = {"url": None, "last": None, "pending": False, "fetched": None, "problems": []}
LOGGED = ("waiting", "held", "log")
NOT_SET = "the remote was not set: "

ISSUE = "19-push-the-state"
PROJECT = "1-a-remote-for-the-state"
FILES = sf.PRODUCTS | {
    f"issues/{ISSUE}.md": sf.issue("Push the state", state="todo", text="The state repository goes to its remote soon after a change."),
    f"projects/{PROJECT}.md": sf.project("A remote for the state", issues=[ISSUE], text="Nothing of the state is on this machine alone."),
}
ISSUE_REF = sf.comments_ref("issues", ISSUE)
PROJECT_REF = sf.comments_ref("projects", PROJECT)

# A URL with a user name and a password, which only a rewrite of the test's own git configuration lets git reach.
PASSWORD = "hunter2word"
PASSWORD_URL = f"https://ada:{PASSWORD}@example.test/ada/coduck-state.git"

# The server of coduck serve, and the command, with the limits of remote set before any other module of CoDuck reads
# them.
QUICK = (
    "import sys\n"
    "from coduck import remote\n"
    "remote.SOON, remote.TIMEOUT, remote.TEST = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])\n"
    "from coduck import cli\n"
    "sys.exit(cli.main(sys.argv[4:]))\n"
)


def quick(soon: int = 1, timeout: int = 3, test: int = TEST) -> list[str]:
    """The command line of a server as coduck server run -p 0 starts it, whose pusher looks every soon seconds, stops a
    push after timeout seconds, and stops the test of a new remote after test seconds."""
    return [sys.executable, "-c", QUICK, str(soon), str(timeout), str(test), "server", "run", "-p", "0"]


def command(cwd: Path, *args: object, test: int = TEST, env: Mapping[str, str | None] | None = None) -> Result:
    """Runs coduck with the arguments, its test of a new remote stopped after test seconds."""
    proc = subprocess.run(
        [sys.executable, "-c", QUICK, str(SOON), str(TIMEOUT), str(test), *map(str, args)],
        cwd=cwd,
        env=environment(dict(env or {})),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    return Result(proc.returncode, proc.stdout, proc.stderr)


def configured(settings: Mapping[str, str] | None = None) -> dict[str, str | None]:
    """The environment of a command or a server whose git takes the test's names and the settings given as its own
    configuration, and reaches no repository but by a path of this machine."""
    return git_config(NAMES | dict(settings or {})) | {"GIT_ALLOW_PROTOCOL": "file"}


def seeded(isolated, extra: dict | None = None, format: str | None = "1\n") -> Path:
    """The state repository with two products, an issue and a project that holds it, and the files given besides,
    made by plumbing, with no remote; answers its path."""
    sf.seed(isolated, FILES | (extra or {}), format=format, remote=False)
    return sf.state_path(isolated)


def bare(tmp_path: Path, name: str = "state.git") -> Path:
    """An empty bare repository in the test's folder, a remote that takes every push."""
    return g.init_bare(tmp_path / "remotes" / name)


def declining(path: Path) -> Path:
    """The bare repository at path, made when there is none, with a hook that refuses every push."""
    if not (path / "HEAD").is_file():
        g.init_bare(path)
    hook = path / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'this remote takes no pushes' >&2\nexit 1\n")
    hook.chmod(0o755)
    return path


def accepting(path: Path) -> None:
    (path / "hooks" / "pre-receive").unlink()


def refs_of(path: Path) -> dict[str, str]:
    """Every ref of the repository at path, none where no repository is."""
    return g.refs(path) if (path / "HEAD").is_file() else {}


def pushable(store: Path) -> dict[str, str]:
    """The refs of the state repository that its remote gets: main, every review ref and every comments ref."""
    return g.refs(store, MAIN) | g.refs(store, g.STORED) | g.refs(store, COMMENTS)


def landed(remote: Path, store: Path, timeout: float, what: str) -> None:
    """Waits until the remote holds exactly the refs of the state repository that a push sends."""
    until(lambda: refs_of(remote) == pushable(store), timeout=timeout, what=what)


def holds(remote: Path, refs: dict[str, str]) -> bool:
    """Whether the remote holds these refs at these commits, whatever else it holds."""
    return refs_of(remote).items() >= refs.items()


def config_of(path: Path) -> dict[str, str]:
    """The repository's own configuration file, key by key, the last value of a key that has several."""
    out = g.git(path, "config", "-f", str(path / "config"), "-l")
    return dict(line.split("=", 1) for line in out.splitlines() if line)


def state_files(isolated) -> list[str]:
    """What the state folder holds at its top."""
    return sorted(path.name for path in (isolated.state / "coduck").iterdir())


def commit_on(path: Path, parent: str, message: str) -> str:
    """A commit made in the repository at path alone, with the tree of the parent, which main then points at."""
    tree = g.git(path, "rev-parse", f"{parent}^{{tree}}").strip()
    made = sf.make_commit(path, tree, [parent], message, sf.HAND, sf.T2)
    g.update_ref(path, MAIN, made, g.commit_of(path, MAIN))
    return made


def seconds(at: str) -> float:
    return datetime.fromisoformat(at).timestamp()


def view(server) -> dict:
    """The pusher's view, as GET /api/remote answers it."""
    return server.get("/api/remote").expect_ok().json


def of_the_remote(found: dict) -> dict:
    """The pusher's view but what it says of the log of actions, LOGGED, which a view without a remote gives too."""
    return {key: value for key, value in found.items() if key not in LOGGED}


def watched(server) -> str | None:
    """The digest of the remote that the watch the page polls answers."""
    return server.get("/api/state/watch").expect_ok().json["remote"]


def until_view(server, check: Callable[[dict], object], timeout: float, what: str) -> dict:
    """Asks for the pusher's view until check holds of it, and answers that view."""
    deadline = time.monotonic() + timeout
    found = view(server)
    while not check(found):
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} did not hold within {timeout} seconds; the view was {found}")
        time.sleep(0.1)
        found = view(server)
    return found


def failed(found: dict) -> bool:
    return found["last"] is not None and not found["last"]["ok"]


def went(found: dict) -> bool:
    return found["last"] is not None and found["last"]["ok"]


@dataclass(frozen=True)
class Push:
    """One push the git on the path was given: its process, when it started and ended in seconds since the epoch,
    None for one that never ended, how git ended, the repository and the refspecs it was given, and its arguments."""

    pid: int
    start: float
    end: float | None
    code: int | None
    repository: str
    refspecs: list[str]
    args: list[str]


# The script of the git on the path: the real git for every call, but for a call of a command NAME while hold-NAME
# is in the control folder, which waits until that goes, and for a push, which waits while hold is there, then hangs
# with a child of its own while hang is, and leaves a child running and goes on while linger is. It writes no
# option of two hyphens, which no file of the tests may hold.
WRAPPER = """
import json
import os
import subprocess
import sys
import time

SEP = "-" * 2
args = sys.argv[1:]
at = 0
while at < len(args) and args[at].startswith("-"):
    at += 2 if args[at] in ("-c", "-C") else 1
sub = args[at] if at < len(args) else ""


def note(**entry):
    entry.update(pid=os.getpid(), at=time.time())
    with open(os.path.join(CONTROL, "calls.jsonl"), "a") as log:
        log.write(json.dumps(entry) + "\\n")


def there(name):
    return os.path.exists(os.path.join(CONTROL, name))


def waiting(name):
    deadline = time.monotonic() + 60
    while there(name) and time.monotonic() < deadline:
        time.sleep(0.05)


if sub != "push":
    note(sub=sub, args=args, held=there("hold-" + sub))
    waiting("hold-" + sub)
    os.execv(REAL, [REAL] + args)
rest = args[at + 1:]
given = rest[rest.index(SEP) + 1:] if SEP in rest else [arg for arg in rest if not arg.startswith("-")]
repository = given[0] if given else ""
note(sub="push", event="start", args=args, repository=repository, refspecs=given[1:])
waiting("hold")
if there("hang"):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    with open(os.path.join(CONTROL, "hung"), "a") as hung:
        hung.write(f"{os.getpid()} {child.pid}\\n")
    time.sleep(300)
    sys.exit(1)
if there("linger"):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(os.path.join(CONTROL, "lingered"), "a") as lingered:
        lingered.write(f"{child.pid}\\n")
code = subprocess.run([REAL] + args).returncode
note(sub="push", event="end", code=code)
sys.exit(code)
"""


@dataclass(frozen=True)
class Git:
    """A git first on the path of every command and server that takes env, which notes every call in the control
    folder and runs the real git for it, but for a call held, hung, left behind or failed on purpose."""

    control: Path
    env: dict[str, str | None]

    def hold(self, sub: str = "push") -> None:
        """Every call of the git command sub from now on waits, before git runs, until release."""
        (self.control / ("hold" if sub == "push" else f"hold-{sub}")).touch()

    def release(self, sub: str = "push") -> None:
        (self.control / ("hold" if sub == "push" else f"hold-{sub}")).unlink(missing_ok=True)

    def hang(self) -> None:
        """Every push from now on hangs, with a child of its own, until it is stopped."""
        (self.control / "hang").touch()

    def unhang(self) -> None:
        (self.control / "hang").unlink(missing_ok=True)

    def linger(self) -> None:
        """Every push from now on leaves a child of its own running, and goes on as git."""
        (self.control / "linger").touch()

    def calls(self) -> list[dict]:
        """Every entry noted so far: a call of another command, the start of a push and the end of a push."""
        log = self.control / "calls.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines() if line] if log.exists() else []

    def held(self, sub: str) -> int:
        """How many calls of the git command sub were held so far."""
        return sum(1 for entry in self.calls() if entry["sub"] == sub and entry.get("held"))

    def pushes(self) -> list[Push]:
        """Every push so far, in the order they started."""
        calls = self.calls()
        ends = {entry["pid"]: entry for entry in calls if entry["sub"] == "push" and entry["event"] == "end"}
        return [
            Push(entry["pid"], entry["at"], ends[entry["pid"]]["at"] if entry["pid"] in ends else None, ends[entry["pid"]]["code"] if entry["pid"] in ends else None, entry["repository"], entry["refspecs"], entry["args"])
            for entry in calls
            if entry["sub"] == "push" and entry["event"] == "start"
        ]

    def ended(self) -> list[Push]:
        return [push for push in self.pushes() if push.end is not None]

    def hung(self) -> list[int]:
        """The processes of every push that hung and of their children."""
        path = self.control / "hung"
        return [int(pid) for pid in path.read_text().split()] if path.exists() else []

    def lingered(self) -> list[int]:
        """The children that pushes left running."""
        path = self.control / "lingered"
        return [int(pid) for pid in path.read_text().split()] if path.exists() else []


def logging_git(tmp_path: Path, settings: Mapping[str, str] | None = None) -> Git:
    """A git for the path of the commands and servers of the test, which notes every call in a folder of the test's
    own and runs the real git found on the path now, with the test's configuration and the settings given."""
    real = shutil.which("git")
    assert real is not None, "git is on the path"
    folder, control = tmp_path / "git-bin", tmp_path / "git-control"
    folder.mkdir()
    control.mkdir()
    script = folder / "git"
    script.write_text(f"#!{sys.executable}\nREAL = {real!r}\nCONTROL = {str(control)!r}\n{WRAPPER}")
    script.chmod(0o755)
    return Git(control, configured(settings) | {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"})
