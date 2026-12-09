"""A stand-in for git, first on the path of the command or the server under test, that notes each start of git in a
log of the test's own and then becomes the real git, with the arguments, the environment, the standard input and the
exit code as they came, but for the one git command a test makes it refuse; and the readers of that log, which count the starts of one process in one operation, rule
429. Only the process under test has the stand-in on its path, so the test's own fixtures start no git it notes, and a
process kept open, as one cat-file that serves many reads, is one start."""

from __future__ import annotations

import fcntl
import json
import os
import shutil
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from conftest import CoDuck, Result, Server

# The stand-in runs Python without its site but with the PYTHON variables of the environment, so that it decides the
# locale as the CoDuck that started it did and leaves LC_CTYPE as it came (PEP 538).
STANDIN = """#!{python} -sS
import fcntl
import json
import os
import signal
import sys
import time

try:
    cwd = os.getcwd()
except OSError:
    cwd = None
line = json.dumps({{"pid": os.getpid(), "parent": os.getppid(), "args": sys.argv[1:], "cwd": cwd, "at": time.time()}}) + "\\n"
log = os.open({log!r}, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
try:
    fcntl.flock(log, fcntl.LOCK_EX)
    data = memoryview(line.encode())
    while data:
        data = data[os.write(log, data):]
finally:
    os.close(log)
try:
    with open({refusing!r}) as named:
        refused = named.read()
except OSError:
    refused = ""
at = 1
while at < len(sys.argv) and sys.argv[at].startswith("-"):
    at += 2 if sys.argv[at] in {valued!r} else 1
if refused and sys.argv[at : at + 1] == [refused]:
    sys.stderr.write("fatal: git " + refused + " is refused here\\n")
    sys.exit(128)
# Python ignores both at its start and an ignored signal stays ignored through exec, while subprocess gives git their
# defaults.
signal.signal(signal.SIGPIPE, signal.SIG_DFL)
signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
os.execv({git!r}, ["git", *sys.argv[1:]])
"""

# The options git itself takes before its command, of which these two take the next argument as their value.
VALUED = ("-c", "-C")
# The commands with which a write makes its commit, rule 427: the blobs, the trees, the commit and the ref; and those
# that would make one another way, which no write is meant to start.
COMMIT = ("hash-object", "mktree", "commit-tree", "update-ref")
OTHER_WRITES = ("write-tree", "read-tree", "update-index", "commit", "fast-import", "unpack-objects")


@dataclass(frozen=True)
class Start:
    """One start of git that the stand-in noted: its process and that process's parent, the arguments git was given,
    the folder it ran in, None where it had none, and when, in seconds since the epoch."""

    pid: int
    parent: int
    args: tuple[str, ...]
    cwd: str | None
    at: float

    @property
    def at_command(self) -> int:
        """Where the git command stands among the arguments, after the options of git itself."""
        at = 0
        while at < len(self.args) and self.args[at].startswith("-"):
            at += 2 if self.args[at] in VALUED else 1
        return at

    @property
    def command(self) -> str:
        """The git command started, as cat-file or for-each-ref; empty where there is none."""
        at = self.at_command
        return self.args[at] if at < len(self.args) else ""

    @property
    def given(self) -> tuple[str, ...]:
        """The arguments that follow the command."""
        return self.args[self.at_command + 1 :]

    @property
    def repository(self) -> str | None:
        """The git directory named on the command line, else the folder git ran in."""
        named = [arg.split("=", 1)[1] for arg in self.args[: self.at_command] if arg.startswith("-" * 2 + "git-dir=")]
        return named[-1] if named else self.cwd

    def fact(self) -> tuple[str | None, tuple[str, ...]]:
        """What the start asks: the command with its arguments, and where."""
        return self.repository, (self.command, *self.given)

    def shown(self, folder: Path) -> str:
        """One line for a failure: the command and its arguments, and where it ran, each path of the test's folder
        written from that folder."""
        here = str(folder.resolve())

        def short(text: str | None) -> str:
            return "" if text is None else text.replace(here + os.sep, "").replace(here, ".")

        return f"git {' '.join(short(arg) for arg in (self.command, *self.given))}  [in {short(self.repository)}]"


class Starts:
    """The stand-in in a folder of the test's own and its log: env puts it first on the path of a command or a
    server. A failure writes each path of the test's folder from there."""

    def __init__(self, folder: Path) -> None:
        real = shutil.which("git")
        assert real is not None, "git is on the path"
        self.folder = folder
        place = folder / "gitstarts"
        place.mkdir(parents=True)
        self.log = place / "starts.jsonl"
        self.refusing = place / "refusing"
        script = place / "git"
        script.write_text(STANDIN.format(python=sys.executable, log=str(self.log), refusing=str(self.refusing), valued=VALUED, git=real))
        script.chmod(0o755)
        self.env: dict[str, str | None] = {"PATH": f"{place}{os.pathsep}{os.environ['PATH']}"}

    def refuse(self, command: str | None) -> None:
        """Makes every start of the git command given from now on fail at once, as a git that cannot read the
        repository, noted all the same; None lets every command run again."""
        if command is None:
            self.refusing.unlink(missing_ok=True)
        else:
            self.refusing.write_text(command)

    def all(self) -> list[Start]:
        """Every start noted so far, in the order they were noted."""
        if not self.log.exists():
            return []
        with self.log.open("rb") as found:
            fcntl.flock(found.fileno(), fcntl.LOCK_SH)
            text = found.read().decode()
        entries = [json.loads(line) for line in text.splitlines() if line]
        return [Start(e["pid"], e["parent"], tuple(e["args"]), e["cwd"], e["at"]) for e in entries]

    def mark(self) -> int:
        """Where the log stands now, for since."""
        return len(self.all())

    def since(self, mark: int, parent: int) -> list[Start]:
        """The starts noted after the mark whose parent is the process given, the command or the server under test,
        and so none of git's own children."""
        return [start for start in self.all()[mark:] if start.parent == parent]

    def command(self, coduck: CoDuck, cwd: Path, *args: object, env: dict[str, str | None] | None = None, timeout: float = 60) -> tuple[Result, list[Start]]:
        """Runs a command with the stand-in on its path, and answers how it ended with every start of its own."""
        mark = self.mark()
        proc = coduck.spawn(cwd, *args, env=(env or {}) | self.env)
        result = coduck.finish(proc, timeout)
        return result, self.since(mark, proc.pid)

    def ok(self, coduck: CoDuck, cwd: Path, *args: object, **kwargs) -> list[Start]:
        """Runs a command that must succeed, and answers its starts."""
        result, starts = self.command(coduck, cwd, *args, **kwargs)
        assert result.status == 0, f"coduck {' '.join(map(str, args))} exited with {result.status}: {result.err.strip()}"
        return starts

    def during(self, server: Server, request: Callable[[], object]) -> list[Start]:
        """The starts of the server, which must have the stand-in on its path, while the request is asked and
        answered. Every git a route runs has ended before it answers, so each of them is noted by then."""
        assert server.proc is not None
        mark = self.mark()
        request()
        return self.since(mark, server.proc.pid)

    def report(self, what: str, starts: Iterable[Start], bound: int | None = None) -> str:
        """The words of a failure: what was counted, how many starts it took against its bound, and each start."""
        found = list(starts)
        against = "" if bound is None else f", where the bound is {bound}"
        return f"{what} started git {len(found)} times{against}:\n" + "\n".join(f"  {start.shown(self.folder)}" for start in found)


# A command line of coduck serve whose pusher thread never starts, so that the starts counted while a route is asked
# and answered are the route's alone: a write pokes the pusher, and its look would start git beside the route.
QUIET = (
    "import sys\n"
    "from coduck import remote\n"
    "remote.PUSHER.begin = lambda: None\n"
    "from coduck import cli\n"
    "sys.exit(cli.main(sys.argv[1:]))\n"
)


def quiet_server() -> list[str]:
    """The command line of a server as coduck server run -p 0 starts it, without its pusher's thread (QUIET)."""
    return [sys.executable, "-c", QUIET, "server", "run", "-p", "0"]


def counted(starts: Iterable[Start]) -> Counter[str]:
    """How many times each git command was started."""
    return Counter(start.command for start in starts)


def commit_starts(starts: Iterable[Start]) -> list[Start]:
    """The starts that make a commit or another object, or move a ref: a hash-object that writes, and every start
    of the commands of COMMIT and OTHER_WRITES but hash-object."""
    return [start for start in starts if (start.command == "hash-object" and "-w" in start.given) or (start.command in COMMIT + OTHER_WRITES and start.command != "hash-object")]


def beyond(starts: Iterable[Start], before: Iterable[Start]) -> list[Start]:
    """The starts that ask more than the starts before did: each start of before takes away one start that asks the
    same, and what is left stays in its order."""
    left = Counter(start.fact() for start in before)
    found = []
    for start in starts:
        if left[start.fact()]:
            left[start.fact()] -= 1
        else:
            found.append(start)
    return found


def repeated(starts: Iterable[Start]) -> dict[tuple[str | None, tuple[str, ...]], int]:
    """Each fact asked of git more than once, the same command with the same arguments where it ran, with how often."""
    found = Counter(start.fact() for start in starts)
    return {fact: times for fact, times in found.items() if times > 1}
