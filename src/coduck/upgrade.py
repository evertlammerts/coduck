"""coduck upgrade, rules 560 to 574 and 920 with the outside round of 1.7.1: brings this machine to T, the version of
the command that runs the upgrade. Run as the installed command, the uv tool's own, it hands over to the upgrade of
the version asked for, through uvx, or for its own version takes the steps itself; run anywhere else it is the driver,
which reads what it needs first and then stops the service, backs up the state repository, installs itself as the uv
tool, runs its own migration, starts the service until the server answers as T and writes the skill, each step
decided from what is there, one upgrade at a time. Only the command imports it, never the server, and it uses the
standard library and CoDuck's own modules alone. The arguments it passes to uv, uvx, git, systemctl and launchctl,
long options among them, are theirs."""

from __future__ import annotations

import fcntl
import json
import os
import plistlib
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.parse
import urllib.request
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from xml.parsers.expat import ExpatError

from coduck import actions, common, git, migrations, remote, state

VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
TAG = re.compile(rf"refs/tags/v({VERSION.pattern})")
FIRST = "1.6.0"
PORT = 8090
UNIT = "coduck.service"
MARKS = "coduck-herdr-marks.service"
SKILLPATH = "coduck.skillpath"
SKILL = Path(__file__).resolve().parent / "SKILL.md"
QUICKSTART = "uv tool install -p 3.12 coduck"
# Rule 566: the file of the state folder an upgrade holds locked for the driver's whole run.
LOCK = "upgrade.lock"
# Rules 564 and 569: how long the driver waits for the service and its server to end after the stop and for the server
# to answer as T after the start, each read at each use.
STOPPED_SECONDS = 10
CONFIRM_SECONDS = 30
LOOK_SECONDS = 0.25
# Rule 920: the seconds one question to the port may take, from its connect to the end of the answer, and the most
# bytes of an answer that are read, its status line and headers among them: the answer of CoDuck's server holds a few
# hundred and the path of the state repository, which the system keeps far shorter than this. Each read at each use.
ASK_SECONDS = 2
ASK_BYTES = 64 * 1024
# Rule 920: the first line of an answer that a server of CoDuck's may give: HTTP 1.0, as every release answers, or 1.1,
# and the status 200, with any reason or none.
ANSWERED = re.compile(rb"HTTP/1\.[01] 200(?: .*)?")
LS_REMOTE_SECONDS = 60
SHOWN_LINES = 10


class Misused(Exception):
    """Rule 561: a VERSION the driver's command line cannot take, refused with exit 2."""


def number(version: str) -> tuple[int, ...]:
    return tuple(map(int, version.split(".")))


def actions_are(count: int) -> str:
    return "1 action is" if count == 1 else f"{count} actions are"


def words_of(proc: subprocess.CompletedProcess[str]) -> str:
    return (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"


def reason_of(error: Exception) -> str:
    return (error.strerror if isinstance(error, OSError) else None) or str(error)


@dataclass(frozen=True)
class Source:
    """Rules 561 and 567: where a distribution of CoDuck came from, as its direct_url.json says: an index where it
    holds none; git, the repository's URL and the revision asked for, else the commit; or a wheel file or a folder,
    its path, and whether the folder is an editable install."""

    kind: str
    url: str = ""
    revision: str = ""
    editable: bool = False


def source_of() -> Source:
    """Rule 563 with the outside round: the record of where this coduck came from, refused in words where it names no
    source as uv writes one."""
    text = metadata.distribution("coduck").read_text("direct_url.json")
    if text is None:
        return Source("index")
    try:
        found = json.loads(text)
        url, vcs, folder = found["url"], found.get("vcs_info"), found.get("dir_info")
        if not isinstance(url, str) or not url:
            raise TypeError(url)
        if vcs is not None:
            revision = vcs.get("requested_revision") or vcs["commit_id"]
            if not isinstance(revision, str):
                raise TypeError(revision)
            return Source("git", url, revision)
        parts = urllib.parse.urlsplit(url)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise common.Refused(f"cannot read where this coduck came from: the direct_url.json of its distribution holds {text!r}, which names no source as uv writes one") from None
    return Source("file", urllib.request.url2pathname(parts.path) if parts.scheme == "file" else url, editable=isinstance(folder, dict) and folder.get("editable") is True)


def said(argv: list[str]) -> str:
    """What a program the upgrade reads prints, as uv tool dir, refused in its words where it fails."""
    proc = managed(argv)
    if proc.returncode != 0:
        raise common.Refused(f"{shlex.join(argv)} failed: {words_of(proc)}")
    return proc.stdout.strip()


def managed(argv: list[str]) -> subprocess.CompletedProcess[str]:
    """A program the upgrade runs and reads, what it prints read with its bytes that are no text replaced."""
    return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", check=False)


def receipt_of(tools: Path) -> Path:
    return tools / "coduck" / "uv-receipt.toml"


def upgrade(port: int | None, version: str | None, backed_up: Callable[[Path], object]) -> int:
    """Rules 560, 561 and 563: the role of the command, told by where it runs, after its own version and its record
    of where it came from are read. Its Python environment is the tool's, TOOLDIR/coduck with uv's receipt in it as uv
    tool dir names TOOLDIR, for the installed command; any other is the driver, which takes no VERSION but its own and
    is refused where it is an editable install, a checkout under development. backed_up backs up the current state
    repository into a folder as coduck state backup does."""
    target = common.package_version()
    if target is None:
        raise common.Refused("CoDuck runs from its source here, not from an installed package, so it has no version to upgrade to")
    if VERSION.fullmatch(target) is None:
        raise common.Refused(f"this coduck's version, {target}, is not three numbers joined by dots as a release's is; run the upgrade of a release, as the page upgrading shows")
    source = source_of()
    if shutil.which("uv") is None:
        raise common.Refused("uv is how coduck upgrade upgrades, and the PATH holds no uv; the page upgrading has the steps by hand, which coduck docs upgrading prints")
    tools = Path(said(["uv", "tool", "dir"]))
    if Path(sys.prefix).resolve() == (tools / "coduck").resolve() and receipt_of(tools).is_file():
        return handed_over(port, version, target, tools, source, backed_up)
    if source.editable:
        raise common.Refused(f"this coduck {target} runs from a checkout under development, an editable install, which is no release to install; run the upgrade of a release, as the page upgrading shows")
    if version is not None and version != target:
        raise Misused(f"this is coduck {target}, whose upgrade brings this machine to {target} alone, not to {version}; run the upgrade of {version} itself, or this one without a version")
    return driven(port, target, tools, source, backed_up)


def handed_over(port: int | None, version: str | None, own: str, tools: Path, source: Source, backed_up: Callable[[Path], object]) -> int:
    """Rule 561, the installed command: the version asked for is VERSION, else for a git source the highest tag
    vX.Y.Z of its repository where it is newer than this version and this version where it is not, as for an install
    from a commit past that tag, and for a wheel file or a folder its own, since a file names no other. An older one
    is refused; its own runs the driver's steps here, which install nothing; a newer one, or from an index none, runs
    the upgrade of that version through uvx outside every tool's environment, from where this one came from, with the
    port passed on, and its status is this command's; from an index without VERSION uv decides what the newest is. A
    newer one than a file's is refused, and so is a hand-over where the PATH holds no uvx."""
    if version is None and source.kind == "git":
        newest = newest_tag(source.url)
        version = newest if number(newest) > number(own) else own
    if version is None and source.kind == "file":
        version = own
    if version is not None and number(version) < number(own):
        raise common.Refused(f"{version} is older than coduck {own}, which is installed, and CoDuck does not go back; the page upgrading says how to go back by hand")
    if version == own:
        return driven(port, own, tools, source, backed_up)
    if source.kind == "file":
        raise common.Refused(f"coduck was installed from a file, {source.url}, which names no other version; run the newer one from its own file with uvx --from FILE coduck upgrade")
    if shutil.which("uvx") is None:
        raise common.Refused("the upgrade to a newer version runs through uvx, and the PATH holds no uvx; install uv with its uvx, or follow the steps by hand of the page upgrading")
    options = [] if port is None else ["-p", str(port)]
    if version is None:
        argv = ["uvx", "--isolated", "coduck@latest", "upgrade", *options]
    else:
        asked = f"coduck=={version}" if source.kind == "index" else f"git+{source.url}@v{version}"
        argv = ["uvx", "--isolated", "--from", asked, "coduck", "upgrade", *options, version]
    return subprocess.run(argv, check=False).returncode


def newest_tag(url: str) -> str:
    """Rule 561: the highest tag vX.Y.Z that git ls-remote lists for the repository, compared as three numbers."""
    listed = git.text(git.run(["ls-remote", "--tags", url], timeout=LS_REMOTE_SECONDS))
    found = [match[1] for line in listed.split("\n") if (match := TAG.fullmatch(line.partition("\t")[2]))]
    if not found:
        raise common.Refused(f"{url}, where coduck was installed from, holds no tag of the form vX.Y.Z")
    return max(found, key=number)


def installed_version(command: Path, tools: Path) -> str:
    """Rule 563 with the outside round: I, where the command in uv's folder of commands is there and a tool of this uv
    owns it, its tool folder holding uv's receipt, so that a coduck pipx or another tool folder put there is no uv
    tool here."""
    receipt = receipt_of(tools)
    why = f"{command} is not there" if not command.exists() else None if receipt.is_file() else f"no tool of this uv owns {command}: {receipt} is not there"
    if why is not None:
        raise common.Refused(f"CoDuck is not installed as a uv tool here, since {why}; install it as the Quickstart does, {QUICKSTART}, or upgrade by the steps by hand of the page upgrading")
    return version_printed(command)


def version_printed(command: Path) -> str:
    """Rule 563: what the installed command prints after coduck, refused with what it printed where it prints no
    version, or with why it cannot be run at all."""
    try:
        proc = managed([str(command), "version"])
    except OSError as error:
        raise common.Refused(f"cannot read the version of the installed command: {command} cannot be run: {reason_of(error)}") from None
    found = re.fullmatch(rf"coduck ({VERSION.pattern})", proc.stdout.strip())
    if proc.returncode != 0 or found is None:
        raise common.Refused(f"cannot read the version of the installed command: {command} version printed {(proc.stdout + proc.stderr).strip()!r}")
    return found[1]


def usable(command: Path) -> str | None:
    """Rule 567: the version the installed command prints, None where it is gone or cannot be run."""
    try:
        return version_printed(command) if command.exists() else None
    except common.Refused:
        return None


@dataclass(frozen=True)
class Service:
    """Rule 564: the service of the server as its file sets it up: systemd's user unit or launchd's agent, the
    commands that stop and start it and that ask its manager whether it runs, the -p its command passes, the words
    that say where its log is, and whether the unit of the marks stands beside the unit."""

    kind: str
    stop: list[str]
    start: list[str]
    state: list[str]
    port: int | None
    log: str
    marks: bool

    def runs(self) -> subprocess.CompletedProcess[str]:
        """The manager's answer on whether the service runs, exit 0 where it does."""
        return managed(self.state)


def port_in(words: Sequence[str]) -> int | None:
    """Rule 564: the last -p of a command line, as the command reads it: as a word of its own, joined to its value,
    or joined to it by =. A value that is no number is no port."""
    found = None
    for at, word in enumerate(words):
        if word == "-p" and at + 1 < len(words) and re.fullmatch("[0-9]+", words[at + 1]):
            found = int(words[at + 1])
        elif joined := re.fullmatch("-p=?([0-9]+)", word):
            found = int(joined[1])
    return found


def unit_port(text: str) -> int | None:
    lines = [found[1] for line in text.splitlines() if (found := re.fullmatch(r"\s*ExecStart\s*=(.*)", line))]
    try:
        return port_in(shlex.split(lines[-1])) if lines else None
    except ValueError:
        return None


def servers_agents(folder: Path) -> list[tuple[Path, dict]]:
    """Rule 564: the launch agents of the folder, each by its plist, whose ProgramArguments run a program whose file
    name is coduck with the words server and run next, and which have a label. A plist that cannot be read is
    another program's or one launchd cannot load, and is passed over."""
    found = []
    for plist in sorted(folder.glob("*.plist")):
        try:
            with plist.open("rb") as handle:
                agent = plistlib.load(handle)
        except (OSError, ValueError, ExpatError):
            continue
        arguments = agent.get("ProgramArguments") if isinstance(agent, dict) else None
        if not isinstance(arguments, list) or not all(isinstance(word, str) for word in arguments) or not isinstance(agent.get("Label"), str):
            continue
        if arguments[:1] and Path(arguments[0]).name == "coduck" and arguments[1:3] == ["server", "run"]:
            found.append((plist, agent))
    return found


def service_of() -> Service | None:
    """Rule 564: the service found by its file, not by the platform, the systemd unit first, else the one launch agent
    that runs CoDuck's server, two of them being refused; None where neither is there. Neither file is ever
    written."""
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    unit = config / "systemd" / "user" / UNIT
    if unit.is_file():
        return Service(
            "systemd",
            ["systemctl", "--user", "stop", UNIT],
            ["systemctl", "--user", "start", UNIT],
            ["systemctl", "--user", "is-active", UNIT],
            unit_port(unit.read_text(encoding="utf-8", errors="replace")),
            f"journalctl --user -u {UNIT} shows its log",
            (unit.parent / MARKS).is_file(),
        )
    found = servers_agents(Path.home() / "Library" / "LaunchAgents")
    if not found:
        return None
    if len(found) > 1:
        raise common.Refused(f"more than one launch agent runs coduck server run: {', '.join(str(plist) for plist, _ in found)}; take away all but one and run the upgrade again")
    ((plist, agent),) = found
    log = agent.get("StandardErrorPath") or agent.get("StandardOutPath")
    domain = f"gui/{os.getuid()}"
    return Service(
        "launchd",
        ["launchctl", "bootout", f"{domain}/{agent['Label']}"],
        ["launchctl", "bootstrap", domain, str(plist)],
        ["launchctl", "print", f"{domain}/{agent['Label']}"],
        port_in(agent["ProgramArguments"]),
        f"its log is the file {log}" if isinstance(log, str) else f"the launch agent {plist} names no file for its log",
        False,
    )


def served(port: int) -> str | None:
    """Rules 564, 569, 570 and 920: what answers GET /api/state at 127.0.0.1:PORT: None where nothing does, else the
    release the answer gives, empty where it gives none, as a server before 1.7.1 or something that is no server of
    CoDuck's. Asked straight, so that no proxy of the environment stands between, as a question of HTTP 1.0, whose
    answer ends where the connection closes, with one deadline of ASK_SECONDS from the connect to that end: the
    answer is read in pieces against it, and one that is not whole by then, or holds more than ASK_BYTES, is read no
    further and is one of no server of CoDuck's. So is a whole one whose first line is no status line of HTTP 1.0 or
    1.1 with the status 200, and one whose body, what follows its first empty line, is no JSON or JSON nested deeper
    than Python's reader goes."""
    deadline = time.monotonic() + ASK_SECONDS
    answer = b""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=ASK_SECONDS) as connection:
            connection.settimeout(left(deadline))
            connection.sendall(f"GET /api/state HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode())
            while len(answer) <= ASK_BYTES:
                connection.settimeout(left(deadline))
                piece = connection.recv(ASK_BYTES + 1 - len(answer))
                if not piece:
                    break
                answer += piece
    except ConnectionRefusedError:
        return None
    except OSError:
        return ""
    if len(answer) > ASK_BYTES or not ANSWERED.fullmatch(answer.partition(b"\r\n")[0]):
        return ""
    try:
        found = json.loads(answer.partition(b"\r\n\r\n")[2])
    except (ValueError, RecursionError):
        return ""
    release = found.get("release") if isinstance(found, dict) else None
    return release if isinstance(release, str) else ""


def left(deadline: float) -> float:
    """The seconds left until the deadline, which a socket takes as the limit of its next operation; TimeoutError
    once none is left, as that operation raises it when it runs out of them."""
    found = deadline - time.monotonic()
    if found <= 0:
        raise TimeoutError
    return found


def by_hand(port: int) -> str:
    return f"a server answers on port {port} that no service of CoDuck's runs; stop it, run the upgrade again, and start it yourself after"


def unsent() -> None:
    """Rule 565: an entry of the log of actions held back, or one not yet pushed to a remote that is set, refuses
    the upgrade before anything changes; a log that cannot be read refuses in its own words."""
    live = actions.read_live().values()
    held = sum(not item.pending for item in live)
    if held:
        raise common.Refused(f"{actions_are(held)} held back on this machine; coduck held list lists them, to try each again or drop it, and then run the upgrade again")
    pending = sum(item.pending for item in live)
    if pending and remote.configured() is not None:
        raise common.Refused(f"{actions_are(pending)} not pushed to the remote yet; wait for the server's next push, within seconds, and run the upgrade again")


@contextmanager
def alone() -> Generator[None]:
    """Rule 566 with the outside round: one upgrade at a time, by an fcntl lock on upgrade.lock in the state folder,
    held for the driver's whole run, as the write lock is taken on write.lock; another upgrade meanwhile is refused
    before anything changes."""
    folder = common.state_dir()
    folder.mkdir(parents=True, exist_ok=True)
    handle = os.open(folder / LOCK, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise common.Refused("another coduck upgrade runs on this machine; wait until it ends, and run the upgrade again if it did not finish") from None
        yield
    finally:
        os.close(handle)


def empty_folder() -> Path:
    """Rule 568 with the outside round: the new empty folder the migration runs in, made before anything changes; one
    that lies inside a git repository, as one TMPDIR puts inside a clone, is taken away again and refused."""
    folder = Path(tempfile.mkdtemp(prefix="coduck-migration-"))
    inside = git.worktree_repo(folder)
    if inside is not None:
        folder.rmdir()
        raise common.Refused(f"the empty folder the migration runs in, {folder}, lies inside the git repository {inside}; set TMPDIR to a folder outside every repository and run the upgrade again")
    return folder


class Said:
    """Rule 572: the lines of the steps, each printed as its step is done; the line of a step that found nothing to
    do waits until another step does something, and where none does, one line stands for them all."""

    def __init__(self) -> None:
        self.held: list[str] = []
        self.any = False

    def flush(self) -> None:
        for line in self.held:
            print(line, flush=True)
        self.held.clear()

    def done(self, line: str) -> None:
        self.any = True
        self.flush()
        print(line, flush=True)

    def nothing(self, line: str) -> None:
        if self.any:
            print(line, flush=True)
        else:
            self.held.append(line)

    def refused(self, words: str) -> None:
        """A refusal the upgrade goes on after, on standard error, after the lines held."""
        self.any = True
        self.flush()
        print(f"coduck: {words}", file=sys.stderr, flush=True)


@dataclass(frozen=True)
class Run:
    """What the driver read before its steps, from which each step is decided: where the lines go, the service, whether
    its manager said it ran, the port, the release that answered there, the state repository, the installed command
    and its version I, T, uv's tool folder, where the driver came from, the migration's empty folder, and how the
    state repository is backed up."""

    out: Said
    service: Service | None
    ran: bool
    port: int
    before: str | None
    where: Path | None
    command: Path
    was: str
    target: str
    tools: Path
    source: Source
    empty: Path | None
    backed_up: Callable[[Path], object]

    @property
    def backup(self) -> Path:
        return common.state_dir() / "backups" / f"before-{self.target}"

    def backup_words(self) -> str:
        return f"the backup from before is in {self.backup}" if (self.backup / "state.bundle").is_file() else "no backup was taken"

    def started_again(self) -> str:
        """Rule 564 with the outside round: the service started again where it ran before the stop, in words that say
        whether that start went through; none where it did not run."""
        if self.service is None or not self.ran:
            return ""
        proc = managed(self.service.start)
        return "the service is started again" if proc.returncode == 0 else f"the service could not be started again: {shlex.join(self.service.start)} failed: {words_of(proc)}"

    def still(self, changed: str = "nothing else changed") -> str:
        again = self.started_again()
        return f"coduck {self.was} is still installed{', ' + again if again else ''}; {changed}"


def driven(port_given: int | None, target: str, tools: Path, source: Source, backed_up: Callable[[Path], object]) -> int:
    """Rules 562 to 574, the driver, one at a time: first, each failure a refusal that changes nothing, a tool of this
    uv holds the installed command, its version I is 1.6.0 or later and not above T, a server that answers on the
    port runs as the service its manager says runs, the log of actions holds nothing held back or unpushed, and the
    migration's empty folder lies outside every repository; then the steps, each decided from what is there, so that
    a run after one that stopped does what is left."""
    with alone():
        command = Path(said(["uv", "tool", "dir", "--bin"])) / "coduck"
        was = installed_version(command, tools)
        if number(was) < number(FIRST):
            raise common.Refused(f"the installed command is coduck {was}, and coduck upgrade starts from {FIRST}; the section Upgrading of deploy/install.md in CoDuck's repository leads to {FIRST} by hand")
        if number(was) > number(target):
            raise common.Refused(f"the installed command is coduck {was}, newer than this coduck {target}, and CoDuck does not go back; the page upgrading says how to go back by hand")
        service = service_of()
        port = port_given if port_given is not None else service.port if service is not None and service.port is not None else PORT
        answer = None if service is None else service.runs()
        ran = answer is not None and answer.returncode == 0
        before = served(port)
        if before is not None and not ran:
            manager = "" if service is None or answer is None else f"; {shlex.join(service.state)} answered: {words_of(answer)}"
            raise common.Refused(f"{by_hand(port)}{manager}")
        where = state.repository()
        if where is not None:
            unsent()
        empty = None if where is None else empty_folder()
        run = Run(Said(), service, ran, port, before, where, command, was, target, tools, source, empty, backed_up)
        try:
            failed, unset = steps(run)
        except (common.Refused, git.GitError, OSError):
            run.out.flush()
            raise
        finally:
            if empty is not None:
                shutil.rmtree(empty, ignore_errors=True)
    if not run.out.any:
        print(f"coduck {target} is installed, the state repository is in its format, the server runs {target} and {'no skill file is set' if unset else 'the skill is current'}")
    elif was == target:
        print(f"coduck is now {target}")
    else:
        print(f"coduck is now {target}, from {was}; coduck changes -s {was} prints what changed")
    others = [name for name in common.repositories() if name != common.current() and os.path.lexists(common.repository_dir(name) / "state.git")]
    if others:
        print(f"the upgrade took the current state repository alone; bring each other one along, {', '.join(others)}, with coduck state switch NAME and coduck state migrate")
    return 1 if failed else 0


def steps(run: Run) -> tuple[bool, bool]:
    """Rules 566 to 574 in their order; answers whether a skill file could not be written and whether none is set,
    as the skill's step does. Where T is installed, the server answers as T and the migration's plan, read alone, finds
    no ref of the state repository in an older format, the stop, the migration and the start have nothing to do and
    the server runs on. Otherwise the stop and the start of a server that answered as T, and the lines of a migration
    that moved no ref, found nothing to do. The service is stopped only where its manager said it ran."""
    out = run.out
    settled = run.was == run.target and run.before == run.target and (run.where is None or not migrations.older_in(run.where))
    server_line = out.nothing if run.before == run.target else out.done
    if run.service is not None and run.ran and not settled:
        stopped(run, run.service)
        server_line("stopped the server")
    if run.was != run.target:
        if run.where is not None:
            backed_up_whole(run)
            out.done(f"backed up the state repository into {run.backup}")
        installed(run)
        out.done(f"installed coduck {run.target}")
    if run.where is not None and run.empty is not None and not settled:
        migrated(run, run.where, run.empty)
    if run.service is not None and not settled:
        marks = started(run.service, run.port, run.target)
        server_line(f"started the server, which answers as {run.target}")
        if marks is not None:
            out.done(marks)
    written = skill_written(out)
    if run.service is None:
        out.done(f"started no server, since no service of CoDuck's is set up here and nothing answered on port {run.port}")
    return written


def stopped(run: Run, service: Service) -> None:
    """Rules 564 and 566 with the outside round: the stop of a service that ran, whose own exit status decides
    nothing: its manager is asked until it says the service runs no more, for STOPPED_SECONDS, and where it still
    runs the upgrade is refused in the manager's words with nothing changed; then the port, for STOPPED_SECONDS too,
    and where something still answers there the service is started again and the upgrade refused."""
    proc = managed(service.stop)
    deadline = time.monotonic() + STOPPED_SECONDS
    while (now := service.runs()).returncode == 0:
        if time.monotonic() >= deadline:
            raise common.Refused(f"the service still runs {STOPPED_SECONDS} seconds after {shlex.join(service.stop)}, so nothing changed: {words_of(proc) if proc.returncode != 0 else words_of(now)}")
        time.sleep(LOOK_SECONDS)
    deadline = time.monotonic() + STOPPED_SECONDS
    while served(run.port) is not None:
        if time.monotonic() >= deadline:
            raise common.Refused(f"{by_hand(run.port)}; {run.started_again()}")
        time.sleep(LOOK_SECONDS)


def backed_up_whole(run: Run) -> None:
    """Rule 566 with the last pass: the backup written into a folder beside its place, its name with .new after it,
    and moved into place only once it is whole, the earlier backup taken away at that moment; where it fails, the
    unfinished folder is taken away, an earlier backup stays as it was, the service is started again where it ran,
    and the upgrade is refused with the reason."""
    writing = run.backup.with_name(f"{run.backup.name}.new")
    earlier = run.backup.with_name(f"{run.backup.name}.old")
    shutil.rmtree(writing, ignore_errors=True)
    try:
        run.backed_up(writing)
    except (OSError, git.GitError, common.Refused) as error:
        shutil.rmtree(writing, ignore_errors=True)
        raise common.Refused(f"the backup into {run.backup} failed: {reason_of(error)}; {run.still()}") from None
    shutil.rmtree(earlier, ignore_errors=True)
    if run.backup.exists():
        os.replace(run.backup, earlier)
    os.replace(writing, run.backup)
    shutil.rmtree(earlier, ignore_errors=True)


def receipt_python(tools: Path) -> str | None:
    """Rule 567: the Python the tool's receipt names, None where it names none."""
    try:
        found = tomllib.loads(receipt_of(tools).read_text(encoding="utf-8"))["tool"]["python"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return found if isinstance(found, str) else None


def installed(run: Run) -> None:
    """Rule 567 with the outside round: T installed as the uv tool from where the driver came from, with the tool's
    Python, by an install that replaces the installed version and, where it fails, leaves it as it was. Where uv
    succeeds, the installed command must print T: another version, as from a folder or a branch that moved on, or
    none, leaves the server stopped. Where uv fails, the upgrade is refused after uv's last lines: with the service
    started again, where it ran, while the installed command still prints I, and left stopped where it is gone, cannot
    be run or prints another version, as no usable command is there to run it."""
    source = run.source
    given = f"coduck=={run.target}" if source.kind == "index" else f"git+{source.url}@{source.revision}" if source.kind == "git" else source.url
    python = receipt_python(run.tools)
    argv = ["uv", "tool", "install", *([] if python is None else ["-p", python]), given]
    proc = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", check=False)
    none_usable = f"no usable command of CoDuck is installed now; the server is stopped; {run.backup_words()}; the page upgrading says how to install a version again"
    if proc.returncode == 0:
        now = usable(run.command)
        if now == run.target:
            return
        if now is None:
            raise common.Refused(f"uv installed coduck {run.target}, but {none_usable}")
        raise common.Refused(f"uv installed coduck {now} and not {run.target}, since its source moved on after this upgrade started; the server is stopped; {run.backup_words()}; coduck upgrade {now}, the upgrade of the version installed, finishes it")
    for line in proc.stdout.strip().splitlines()[-SHOWN_LINES:]:
        print(line, file=sys.stderr)
    if usable(run.command) != run.was:
        raise common.Refused(f"uv could not install coduck {run.target}, as its last lines above say, and {none_usable}")
    raise common.Refused(f"uv could not install coduck {run.target}, as its last lines above say; {run.still(run.backup_words() if run.where is not None else 'nothing else changed')}")


def migrated(run: Run, where: Path, empty: Path) -> None:
    """Rules 568 and 574 with the last pass: T's own migration, as coduck state migrate runs it, from the new empty
    folder, with its lines. Where it moved a ref of a state repository that has a remote, the line for the other
    machines comes next, also before the words of a migration that then refused or failed. One that refuses, or fails
    otherwise than by refusing, as on a file it cannot read, starts no server and names the backup and the ways on."""
    refs = git.listing(where, [])
    try:
        report, failure = migrations.migrate(None, empty), None
    except (OSError, ValueError) as error:
        report, failure = migrations.Report([], []), named_reason(error)
    moved = git.listing(where, []) != refs
    for line in report.lines:
        (run.out.done if moved or report.refused else run.out.nothing)(line)
    if moved and remote.configured() is not None:
        run.out.done(f"the migration rewrote the state repository, so every other machine that shares its remote must be upgraded to {run.target} before it can read what this one writes from now on")
    for words in report.refusals:
        run.out.refused(words)
    ways = f"no server is started; {run.backup_words()}; mend what {'it names' if failure is not None else 'the migration named'} and run coduck upgrade {run.target} again, or go back as the page upgrading says"
    if failure is not None:
        raise common.Refused(f"the migration failed: {failure}, so {ways}")
    if report.refused:
        raise common.Refused(f"the migration refused, so {ways}")


def named_reason(error: Exception) -> str:
    filename = getattr(error, "filename", None)
    return f"{reason_of(error)}: {filename}" if isinstance(error, OSError) and filename else reason_of(error)


def started(service: Service, port: int, target: str) -> str | None:
    """Rule 569 with the outside round: the start, confirmed once the server answers as T, within CONFIRM_SECONDS, the
    words of one that is not naming what a start command that failed said; then the marks of herdr restarted where
    their unit stands beside the server's, so that they run T where they ran at all. Answers the line that says the
    marks could not be restarted, None where they were or there are none."""
    proc = managed(service.start)
    deadline = time.monotonic() + CONFIRM_SECONDS
    while served(port) != target:
        if time.monotonic() >= deadline:
            failed = "" if proc.returncode == 0 else f"; {shlex.join(service.start)} failed: {words_of(proc)}"
            raise common.Refused(f"the server did not answer as {target} on port {port} within {CONFIRM_SECONDS} seconds{failed}; {service.log}")
        time.sleep(LOOK_SECONDS)
    if not service.marks:
        return None
    argv = ["systemctl", "--user", "try-restart", MARKS]
    marks = managed(argv)
    return None if marks.returncode == 0 else f"did not restart the marks in herdr: {shlex.join(argv)} failed: {words_of(marks)}"


def home_of(value: str) -> Path:
    if value == "~":
        return Path.home()
    return Path.home() / value[2:] if value.startswith("~/") else Path(value)


def skill_written(out: Said) -> tuple[bool, bool]:
    """Rule 571 with the outside round: the skill of T written to each file the git setting coduck.skillpath names,
    read as the settings are, where its content differs, through a link to the file the link names, the missing
    folders made; a value that is no absolute path once ~ is expanded is one it cannot write. Answers whether a file
    could not be written, which the upgrade ends with exit 1 for once the rest is done, and whether none is set."""
    values = [value for _, value in git.configured([SKILLPATH], git_dir=common.state_repository())]
    if not values:
        out.nothing(f"no skill file is set; git config --global --add {SKILLPATH} FILE sets one, which every upgrade keeps current")
        return False, True
    wanted = SKILL.read_bytes()
    failed = False
    for value in values:
        path = home_of(value)
        if not path.is_absolute():
            out.refused(f"cannot write the skill to {value}: it is no absolute path")
            failed = True
            continue
        try:
            target = path.resolve()
        except (RuntimeError, OSError):
            out.refused(f"cannot write the skill to {path}: it is a link that cannot be followed")
            failed = True
            continue
        try:
            current = target.read_bytes() == wanted
        except OSError:
            current = False
        if current:
            out.nothing(f"the skill at {path} was current")
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            common.durably_written(target, wanted.decode("utf-8"))
        except OSError as error:
            out.refused(f"cannot write the skill to {path}: {reason_of(error)}")
            failed = True
            continue
        out.done(f"wrote the skill to {path}")
    return failed, False
