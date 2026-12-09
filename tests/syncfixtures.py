"""What the tests of the sync share, rules 386 to 398 and 430: two instances of one user on one state repository, each
with a state folder, a clone of the reviewed repository and, where a test needs one, a server of its own, on one
remote that is a bare repository in the test's folder; a git first on the path of each instance that notes every
fetch, push and ref update it is given and can cut the instance off from the remote and bring it back; the server's
limits, its pace of fetches among them, set on the module before it reads them; a wait until an instance has nothing
left to do with the remote; what two instances read of a review, of main and of a comments ref, side by side; and the
head of a review recorded before a test approves it or marks it done after a commit of its own, rule 354."""

from __future__ import annotations

import fcntl
import json
import os
import shutil
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import gitfixtures as g
import logfixtures as lf
import remotefixtures as rf
import statefixtures as sf
import storedfixtures as st
from conftest import NAMES, VERSION, CoDuck, Result, Server, git_config

MAIN = sf.MAIN
LONG = "-" * 2
FETCHED, INCOMING = lf.FETCHED, lf.INCOMING
# The refs the fetch takes, rule 386, as prefixes: main, the reviews of both families, the comments and the pins.
FAMILIES = (MAIN, g.NAMED, g.BRANCHES, sf.COMMENTS, "refs/coduck/pins/")
# The refspecs of rule 386, in the order the rule gives them.
REFSPECS = (
    "+refs/heads/*:refs/incoming/heads/*",
    "+refs/coduck/reviews/*:refs/incoming/coduck/reviews/*",
    "+refs/coduck/branches/*:refs/incoming/coduck/branches/*",
    "+refs/coduck/comments/*:refs/incoming/coduck/comments/*",
    "+refs/coduck/pins/*:refs/incoming/coduck/pins/*",
)
# The state repository both instances share: two products, the reviewed one among them, an issue and a project.
FILES = lf.FILES
ISSUE, PROJECT = rf.ISSUE, rf.PROJECT
ISSUE_REF = rf.ISSUE_REF
# How long an instance may take to have nothing left to do with the remote, on a machine that runs a suite at once.
SETTLE = 15
SLACK = rf.SLACK
# The letter of the second instance, rule 403.
LETTER = "b"


# ==== the server's limits


# The server of coduck serve -p 0 with the limits given set on the modules before any of them is read, as the tests of
# the remote set SOON: those of remote, the pace of the fetch among them, and of common where a test bounds the rounds
# of the sync.
PACED = (
    "import json\n"
    "import sys\n"
    "from coduck import common, remote\n"
    "for module, values in ((remote, json.loads(sys.argv[1])), (common, json.loads(sys.argv[2]))):\n"
    "    for key, value in values.items():\n"
    "        setattr(module, key, value)\n"
    "from coduck import cli\n"
    "sys.exit(cli.main(sys.argv[3:]))\n"
)


@dataclass(frozen=True)
class Pace:
    """The limits of a test's server, in seconds, rules 398 and 430: how soon it looks again, when a push or a fetch
    is stopped, when the test of a new setting is stopped, how long a request of a page counts as a page shown, and
    the pace of its fetches while a page is shown and otherwise; and, where given, the rounds of a turn of the sync,
    common.ATTEMPTS. The design's are 5, 300, 15, 60, 10 and 120; a test's are short, so that no test waits that
    long."""

    soon: float = 1
    timeout: float = 30
    test: float = 15
    shown: float = 60
    fetch_shown: float = 1
    fetch_idle: float = 1
    attempts: int | None = None

    def argv(self) -> list[str]:
        limits = {"SOON": self.soon, "TIMEOUT": self.timeout, "TEST": self.test, "SHOWN": self.shown, "FETCH_SHOWN": self.fetch_shown, "FETCH_IDLE": self.fetch_idle}
        bounds = {} if self.attempts is None else {"ATTEMPTS": self.attempts}
        return [sys.executable, "-c", PACED, json.dumps(limits), json.dumps(bounds), "server", "run", "-p", "0"]


# A pace whose fetches come only at the server's start, on Try again and after a push refused because the remote moved.
NO_FETCH_BY_PACE = Pace(fetch_shown=600, fetch_idle=600)
# A pace whose turns come only when something asks for one: a write, Try again or the server's start.
ASKED = Pace(soon=600, fetch_shown=600, fetch_idle=600)


# ==== the git on the path of an instance


# The git first on the path of an instance: a shell that hands every call of fetch, push, ls-remote and update-ref to
# the noter and runs every other one as the real git at once, so that the many reads of a server cost no interpreter.
DISPATCH = """#!/bin/sh
skip=
for arg do
    if [ -n "$skip" ]; then skip=; continue; fi
    case $arg in
        -c|-C) skip=1 ;;
        -*) ;;
        *) case $arg in fetch|push|ls-remote|update-ref) exec {python} -sS {noter} "$@" ;; esac; break ;;
    esac
done
exec {git} "$@"
"""

# The noter: it notes the start and the end of each call it is given, with its arguments and, for a transaction of
# update-ref, what it reads; it holds a call of a network command while hold-SUB is in the control folder, runs the
# command line of before-SUB.json first where there is one, and while offline is there points the remote's URL at a
# folder that is not, so that git fails as it fails for a remote it cannot reach. It writes no two hyphens.
NOTER = """
import fcntl
import json
import os
import subprocess
import sys
import time

REAL = {git!r}
CONTROL = {control!r}
REMOTE = {remote!r}
NOWHERE = {nowhere!r}
STDIN = "-" * 2 + "stdin"
NETWORK = ("fetch", "push", "ls-remote")
args = sys.argv[1:]
at = 0
while at < len(args) and args[at].startswith("-"):
    at += 2 if args[at] in ("-c", "-C") else 1
sub = args[at]


def there(name):
    return os.path.exists(os.path.join(CONTROL, name))


def note(**entry):
    entry.update(pid=os.getpid(), at=time.time())
    with open(os.path.join(CONTROL, "calls.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with open(os.path.join(CONTROL, "calls.jsonl"), "a") as log:
            log.write(json.dumps(entry) + "\\n")


data = sys.stdin.buffer.read() if sub == "update-ref" and STDIN in args[at:] else None
offline = sub in NETWORK and there("offline")
note(sub=sub, event="start", args=args, input=None if data is None else data.decode(errors="surrogateescape"), offline=offline)
if sub in NETWORK:
    deadline = time.monotonic() + 60
    while there("hold-" + sub) and time.monotonic() < deadline:
        time.sleep(0.05)
    before = os.path.join(CONTROL, "before-" + sub + ".json")
    if os.path.exists(before):
        with open(before) as found:
            subprocess.run(json.load(found), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, check=False, timeout=60)
rewrite = ["-c", "url." + NOWHERE + ".insteadOf=" + REMOTE] if offline else []
code = subprocess.run([REAL, *rewrite, *args], input=data).returncode
note(sub=sub, event="end", code=code)
sys.exit(code)
"""


@dataclass(frozen=True)
class Call:
    """One call the git on an instance's path was given: its command, its process, when it started and ended in
    seconds since the epoch, None for one that has not ended, how git ended, its arguments, what it read for a
    transaction of update-ref, and whether the instance was cut off from the remote when it started."""

    sub: str
    pid: int
    start: float
    end: float | None
    code: int | None
    args: list[str]
    input: str | None
    offline: bool

    def given(self) -> list[str]:
        """What follows the command's options: the repository, then the refspecs of a fetch or a push."""
        rest = self.args[self.args.index(self.sub) + 1 :]
        return rest[rest.index(LONG) + 1 :] if LONG in rest else [arg for arg in rest if not arg.startswith("-")]

    def repository(self) -> str:
        found = self.given()
        return found[0] if found else ""

    def refspecs(self) -> list[str]:
        return self.given()[1:]

    def options(self) -> list[str]:
        """The options the command was given, before the repository."""
        rest = self.args[self.args.index(self.sub) + 1 :]
        return [arg for arg in (rest[: rest.index(LONG)] if LONG in rest else rest) if arg.startswith("-")]

    def refs(self) -> list[str]:
        """The refs a push sends, each refspec's destination."""
        return [spec.rpartition(":")[2] for spec in self.refspecs()]

    def moves(self) -> dict[str, str | None]:
        """The refs an update-ref sets, each with the commit it sets it to, None for a ref it deletes."""
        given = self.args[self.args.index("update-ref") + 1 :]
        found: dict[str, str | None] = {}
        if LONG + "stdin" in given:
            for line in (self.input or "").replace("\0", "\n").splitlines():
                verb, *rest = line.split(" ")
                if verb in ("update", "create"):
                    found[rest[0]] = rest[1]
                elif verb == "delete":
                    found[rest[0]] = None
            return found
        plain = [arg for arg in given if not arg.startswith("-")]
        return {plain[0]: None} if "-d" in given else {plain[0]: plain[1]}

    @property
    def ok(self) -> bool:
        return self.code == 0


@dataclass(frozen=True)
class Net:
    """The git first on the path of an instance's commands and server, with the folder it notes its calls in."""

    folder: Path
    control: Path

    @property
    def path(self) -> str:
        return f"{self.folder}{os.pathsep}{os.environ['PATH']}"

    def offline(self) -> None:
        """From now on every fetch, push and ls-remote fails as one to a remote that cannot be reached."""
        (self.control / "offline").touch()

    def online(self) -> None:
        (self.control / "offline").unlink(missing_ok=True)

    def hold(self, sub: str = "push") -> None:
        """Every call of the network command sub from now on waits, before git runs, until release."""
        (self.control / f"hold-{sub}").touch()

    def release(self, sub: str = "push") -> None:
        (self.control / f"hold-{sub}").unlink(missing_ok=True)

    def before(self, sub: str, argv: Sequence[str] | None) -> None:
        """Every call of the network command sub from now on runs the command line given first, or none with None."""
        path = self.control / f"before-{sub}.json"
        if argv is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(json.dumps([str(arg) for arg in argv]))

    def calls(self, sub: str | None = None) -> list[Call]:
        """Every call noted so far of the command sub, or of every command, in the order they started."""
        log = self.control / "calls.jsonl"
        notes = [json.loads(line) for line in log.read_text().splitlines() if line] if log.exists() else []
        ends = {note["pid"]: note for note in notes if note["event"] == "end"}
        return [
            Call(note["sub"], note["pid"], note["at"], ends[note["pid"]]["at"] if note["pid"] in ends else None, ends[note["pid"]]["code"] if note["pid"] in ends else None, note["args"], note["input"], note["offline"])
            for note in notes
            if note["event"] == "start" and (sub is None or note["sub"] == sub)
        ]

    def fetches(self) -> list[Call]:
        return self.calls("fetch")

    def pushes(self) -> list[Call]:
        return self.calls("push")

    def network(self) -> list[Call]:
        """Every fetch, push and ls-remote, in the order they started."""
        return [call for call in self.calls() if call.sub in ("fetch", "push", "ls-remote")]


def net(folder: Path, remote: Path) -> Net:
    """A git for the path of an instance, in the folder given, which runs the real git found on the path now and cuts
    the instance off from the remote at the path given when asked."""
    real = shutil.which("git")
    assert real is not None, "git is on the path"
    bin_folder, control = folder / "bin", folder / "control"
    bin_folder.mkdir(parents=True)
    control.mkdir()
    noter = folder / "noter.py"
    noter.write_text(NOTER.format(git=real, control=str(control), remote=str(remote), nowhere=str(folder / "nowhere" / remote.name)))
    script = bin_folder / "git"
    script.write_text(DISPATCH.format(python=sys.executable, noter=str(noter), git=real))
    script.chmod(0o755)
    return Net(bin_folder, control)


# ==== an instance


@dataclass
class Instance:
    """One instance of the user's state repository, on a machine of its own: its state folder, which its commands and
    its server take as XDG_STATE_HOME, its clone of the reviewed repository, the git on its path, the git settings it
    has beyond the screen names, and its server once started."""

    name: str
    state: Path
    repo: g.Repo
    net: Net
    coduck: CoDuck
    starter: Callable[..., Server]
    settings: dict[str, str] = field(default_factory=dict)
    server: Server | None = None

    @property
    def folder(self) -> Path:
        """The folder of its state repository, rule 405: the state folder, for the state repository named default."""
        return self.state / "coduck"

    @property
    def store(self) -> Path:
        return self.folder / sf.FOLDER

    @property
    def log(self) -> Path:
        return self.folder / lf.LOG

    @property
    def env(self) -> dict[str, str | None]:
        return {"XDG_STATE_HOME": str(self.state), "PATH": self.net.path, **git_config(NAMES | self.settings)}

    def run(self, *args: object, cwd: Path | None = None, input: str | None = None) -> Result:
        """Runs coduck with the arguments in its clone's worktree, or in cwd, as a command of this instance."""
        return self.coduck(cwd or self.repo.worktree, *args, env=self.env, input=input)

    def ok(self, *args: object, cwd: Path | None = None, input: str | None = None) -> Result:
        result = self.run(*args, cwd=cwd, input=input)
        assert result.status == 0, f"coduck {' '.join(map(str, args))} on the {self.name} instance exited with {result.status}: {result.err.strip()}"
        return result

    def serve(self, pace: Pace = Pace()) -> Server:
        """Starts its server with the limits given; the test's fixture stops it."""
        self.server = self.starter(self.env, argv=pace.argv())
        return self.server

    def served(self) -> Server:
        assert self.server is not None, f"the {self.name} instance has no server"
        return self.server

    def offline(self) -> None:
        """Cuts it off from the remote: every fetch and push of its server fails, while the URL stays set."""
        self.net.offline()

    def online(self) -> None:
        self.net.online()

    def view(self) -> dict:
        """The remote's view of its server, GET /api/remote."""
        return rf.view(self.served())

    def held(self) -> list[dict]:
        """The entries held back, as GET /api/held of its server gives them."""
        return self.served().get("/api/held").expect_ok().json["held"]

    def tip(self, ref: str) -> str | None:
        return g.rev_parse(self.store, ref)

    def records(self) -> list[lf.Record]:
        """The records of its log of actions, none before it has one, each record of a step that needs several, which
        rule 384 (a) frames as one record step, in its place with the step's number."""
        found = lf.records(self.log) if self.log.exists() else []
        return [lf.Record(record.number, record.start, record.end, inner) for record in found for inner in (record.payload["records"] if record.kind == "step" else [record.payload])]

    def entries(self) -> list[dict]:
        """The entries its log holds, in their order."""
        return [record.payload["entry"] for record in self.records() if record.kind == "entry"]


def joined(remote: Path, state: Path) -> Path:
    """The state repository of an instance that joined the remote, in the state folder given, as rule 408 leaves it
    once its join ended, built by plumbing as no CoDuck command of the test does: bare, with HEAD on main, the settings
    of the state repository and the remote's URL, each ref the fetch takes (rule 386) at what the remote holds as its
    local ref, its copy and its incoming ref, so that nothing is pending, and its letter. Answers its path."""
    store = g.init_bare(state / "coduck" / sf.FOLDER)
    g.point_head(store, "main")
    for key, value in sf.coduck_module("state").SETTINGS.items():
        g.git(store, "config", key, value)
    g.git(store, "config", rf.KEY, str(remote))
    families = ("heads/main", "coduck/reviews/*", "coduck/branches/*", "coduck/comments/*", "coduck/pins/*")
    g.git(remote, "push", "-q", str(store), *(f"refs/{family}:{place}{family}" for family in families for place in ("refs/", FETCHED, INCOMING)))
    (store.parent / "letter").write_text(f"{LETTER}\n")
    return store


def cloned(repo: g.Repo, parent: Path) -> g.Repo:
    """A clone of the reviewed repository on another machine, in the folder given: its main and its branch as the repo
    holds them now, tracking nothing, its main worktree detached at main and the branch in a worktree of its own, as
    the repos of the tests are made, and its origin the product's, so that a review finds its product there. It holds
    no record of a remote branch until a test brings one."""
    root = parent / repo.name
    parent.mkdir(parents=True, exist_ok=True)
    # Begun on a branch of no other name, so that the fetch may write main, which it refuses into the branch checked out.
    g.git(parent, "init", "-q", "-b", "cloning", str(root))
    g.git(root, "config", "user.name", g.OWNER_NAME)
    g.git(root, "config", "user.email", g.OWNER_EMAIL)
    g.git(root, "config", "remote.origin.url", g.ORIGIN)
    g.git(root, "fetch", "-q", str(repo.root), "refs/heads/main:refs/heads/main", f"refs/heads/{repo.branch}:refs/heads/{repo.branch}")
    g.git(root, "switch", "-q", LONG + "detach", "main")
    worktree = parent / f"{repo.name}-{repo.branch}"
    g.git(root, "worktree", "add", "-q", str(worktree), repo.branch)
    return g.Repo(root=root, worktree=worktree, branch=repo.branch)


def pair(isolated, repo: g.Repo, coduck: CoDuck, start_server: Callable[..., Server], tmp_path: Path, files: Mapping[str, str] | None = None, settings: Mapping[str, str] | None = None) -> tuple[Instance, Instance, Path]:
    """Two instances of one state repository on one remote, a bare repository in the test's folder: the first in the
    test's own state folder with the repo of the test as its clone, its state of FILES, or of the files given, set to
    the remote by coduck state remote set, whose test push the remote takes; the second in a state folder of its own,
    joined to that remote, with a clone of the repo of its own in the registry of its state repository. Each runs git
    through a git of its own on its path, with the git settings given beyond the screen names. Neither has a server yet.
    Answers the two and the remote."""
    sf.seed(isolated, dict(files or FILES), remote=False)
    remote = g.init_bare(tmp_path / "remotes" / "state.git")
    first = Instance("first", isolated.state, repo, net(tmp_path / "first-git", remote), coduck, start_server, dict(settings or {}))
    first.ok("state", "remote", "set", remote, cwd=tmp_path)
    second_state = tmp_path / "second" / "state"
    joined(remote, second_state)
    second = Instance("second", second_state, cloned(repo, tmp_path / "second" / "repos"), net(tmp_path / "second-git", remote), coduck, start_server, dict(settings or {}))
    second.ok("product", "register", cwd=second.repo.root)
    return first, second, remote


# ==== the code of the reviewed repository on the two machines


def tracking(repo: g.Repo) -> None:
    """Gives the repo's branch the branch of the same name on origin as its upstream, as a first push with git push
    -u sets it, so that a review opened there names that remote for the ready signal and its branch relation reads
    the clone's record of the remote branch, rules 357 and 367."""
    g.git(repo.root, "config", f"branch.{repo.branch}.remote", "origin")
    g.git(repo.root, "config", f"branch.{repo.branch}.merge", f"refs/heads/{repo.branch}")


def brought(source: g.Repo, target: g.Repo, local: bool = True) -> str:
    """Brings the branch of the source clone into the target clone as a fetch from the code's remote that the source
    pushed to would: the target's record of the remote branch, origin/BRANCH, set to the source's head with its
    objects, and with local the target's branch moved to it too, as a pull does. Answers that commit."""
    branch = source.branch
    g.git(target.root, "fetch", "-q", str(source.root), f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
    if local:
        g.git(target.worktree, "merge", "-q", LONG + "ff-only", f"origin/{branch}")
    return g.commit_of(target.root, f"refs/remotes/origin/{branch}")


# ==== a turn of the sync, and an instance at rest


def remote_refs(remote: Path) -> dict[str, str]:
    """The refs of the families the fetch takes that the remote holds."""
    return g.refs(remote, FAMILIES) if (remote / "HEAD").is_file() else {}


def unsettled(instance: Instance, remote: Path, refs: Sequence[str] | None = None) -> list[str]:
    """Each ref of the families the fetch takes, those given or every one the instance or the remote holds, whose
    local ref, copy, incoming ref and the remote's ref are not one commit, with the four."""
    theirs = remote_refs(remote)
    every = g.refs(instance.store, "refs/")
    local = {ref: sha for ref, sha in every.items() if ref.startswith(FAMILIES)}
    names = sorted(set(theirs) | set(local)) if refs is None else list(refs)
    found = []
    for ref in names:
        values = (local.get(ref), every.get(lf.copy_of(ref)), every.get(lf.incoming_of(ref)), theirs.get(ref))
        if len(set(values)) != 1:
            found.append(f"{ref}: here {values[0]}, its copy {values[1]}, incoming {values[2]}, at the remote {values[3]}")
    return found


def at_rest(instance: Instance, remote: Path, timeout: float = SETTLE, refs: Sequence[str] | None = None) -> None:
    """Waits until the instance has nothing left to do with the remote: each ref of the families the fetch takes, those
    given or every one the instance or the remote holds, is its local ref, its copy, its incoming ref and the remote's
    ref alike, so that nothing is pending there and the fetch saw what the remote holds; its server, where it runs,
    has no push left to record; and the holder of its one lock let it go. Writes nothing."""
    deadline = time.monotonic() + timeout
    while found := unsettled(instance, remote, refs):
        if time.monotonic() > deadline:
            told = "" if instance.server is None else f"; its remote's view is {instance.view()}"
            raise AssertionError(f"the {instance.name} instance had something left to do with the remote after {timeout} seconds: {'; '.join(found)}{told}")
        time.sleep(0.1)
    if instance.server is not None:
        instance.server.settled(timeout)
    lock = instance.folder / lf.LOCK
    if lock.exists():
        with lock.open("rb") as held:
            fcntl.flock(held, fcntl.LOCK_EX)


def turned(instance: Instance, remote: Path, timeout: float = SETTLE, refs: Sequence[str] | None = None) -> None:
    """Asks the instance's server for a turn now, by Try again, which fetches at once (rule 398), and waits until the
    instance is at rest with the remote."""
    instance.served().post("/api/remote/push", {}).expect_ok()
    at_rest(instance, remote, timeout, refs)


def both_at_rest(first: Instance, second: Instance, remote: Path, timeout: float = SETTLE) -> None:
    """Waits until each of the two instances is at rest with the remote, and then the first again, since the second's
    last push may have brought it news."""
    at_rest(first, remote, timeout)
    at_rest(second, remote, timeout)
    at_rest(first, remote, timeout)


def quiet(found: Net, seconds: float, timeout: float = SETTLE) -> None:
    """Waits until no fetch or push of the instance whose git noted found goes, and none started for the seconds
    given."""
    deadline = time.monotonic() + timeout
    while True:
        calls = found.network()
        if all(call.end is not None for call in calls) and (not calls or time.time() - max(call.start for call in calls) >= seconds):
            return
        assert time.monotonic() < deadline, f"the fetches and pushes did not stop for {seconds} seconds within {timeout} seconds"
        time.sleep(0.1)


# A command line that adds a commit on the remote's review ref, as another instance that pushed a note there would,
# in the form CoDuck writes one: a note of its own, the line of what it was made over, the recorded span of the commit
# before, an action id of its own, the side and the version as trailers. It writes no two hyphens.
MOVER = """
import json
import os
import secrets
import subprocess
import sys

git, remote, ref, version = sys.argv[1:5]
LONG = "-" * 2


def run(*args, text=None, env=None):
    return subprocess.run([git, *args], cwd=remote, input=text, env=env, capture_output=True, text=True, check=True).stdout


tip = run("rev-parse", ref).strip()
record = json.dumps({"author": "Ada", "role": "reviewer", "at": "2026-12-08T09:00:00+00:00", "text": "Seen while the remote keeps moving.", "seq": 1}, indent=2) + "\\n"
blob = run("hash-object", "-w", LONG + "stdin", text=record).strip()
index = dict(os.environ, GIT_INDEX_FILE=os.path.join(remote, "mover-index-" + secrets.token_hex(4)))
run("read-tree", tip, env=index)
run("update-index", LONG + "add", LONG + "cacheinfo", "100644," + blob + ",notes/" + secrets.token_hex(4) + ".json", env=index)
tree = run("write-tree", env=index).strip()
os.unlink(index["GIT_INDEX_FILE"])
span = [line for line in run("interpret-trailers", LONG + "parse", text=run("log", "-1", LONG + "format=%B", tip)).splitlines() if line.startswith(("Head: ", "Merge-Base: "))]
trailers = [*span, "Action: " + secrets.token_hex(16), "Role: reviewer", "Coduck: " + version]
message = "note by Ada\\n\\n" + json.dumps({"over": {}}) + "\\n\\n" + "".join(line + "\\n" for line in trailers)
identity = dict(os.environ, GIT_AUTHOR_NAME="Ada", GIT_AUTHOR_EMAIL="", GIT_COMMITTER_NAME="Ada", GIT_COMMITTER_EMAIL="")
made = run("commit-tree", tree, "-p", tip, text=message, env=identity).strip()
run("update-ref", ref, made, tip)
"""


def moving(remote: Path, ref: str) -> list[str]:
    """The command line of MOVER for the review ref of the remote, which Net.before runs before every push, so that
    the remote moves each time this instance pushes."""
    real = shutil.which("git")
    assert real is not None, "git is on the path"
    return [sys.executable, "-c", MOVER, real, str(remote), ref, VERSION]


def until(check: Callable[[], object], timeout: float = SETTLE, what: str = "the check") -> None:
    """Waits until check holds, polling; fails with what when it does not within the time."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} did not hold within {timeout} seconds")
        time.sleep(0.1)


# ==== what an instance reads


# What every instance that holds the same commits of a review reads alike, of what show -j gives: everything but the
# facts of this machine's clone (the shown span, its base's ref, the branch relation, the clone, how the shown head
# stands to the recorded one and the refusals that follow from them).
SHARED = ("name", "version", "status", "recorded", "description", "descriptionBlob", "marks", "labels", "product", "notes", "specs", "edits", "review", "projects", "partOf")
# Of each thread, what does not depend on the clone: where its lines are on the shown head does.
THREAD = ("id", "anchor", "state", "events")


def review_read(instance: Instance, name: str) -> dict:
    """What the instance's command reads of the review, show -j in its clone, but the facts of its clone."""
    shown = json.loads(instance.ok("review", "show", "-r", name, "-j", cwd=instance.repo.root).out)
    read = {key: shown[key] for key in SHARED if key in shown}
    read["threads"] = [{key: thread[key] for key in THREAD} for thread in shown["threads"]]
    return read


def main_read(instance: Instance) -> dict:
    """What the instance reads of main: its commit and the text of every file there."""
    return {"main": sf.main(instance.store), "files": sf.files_at(instance.store)}


def comments_read(instance: Instance, folder: str, name: str) -> dict:
    """What the instance's command reads of the comments on the issue or the project, folder issues or projects."""
    return json.loads(instance.ok(folder.removesuffix("s"), "comments", name, "-j", cwd=instance.repo.root).out)


def reads_alike(first: Instance, second: Instance, reviews: Sequence[str] = (), comments: Sequence[tuple[str, str]] = ()) -> None:
    """Fails unless the two instances read main, each review given and each comments ref given, as (folder, name),
    alike."""
    assert main_read(second) == main_read(first)
    for name in reviews:
        assert review_read(second, name) == review_read(first, name), f"the two instances read review {name} otherwise"
    for folder, name in comments:
        assert comments_read(second, folder, name) == comments_read(first, folder, name), f"the two instances read the comments on {folder} {name} otherwise"


# ==== the head before a request, rule 354


def head_first(server: Server, name: str) -> str:
    """Rule 354: records the head of the review's branch in the server's clone of it as the review's head, by the
    explicit action head, before a test approves the review or marks it done after a commit of its own with no write
    of the author's between, so that the request is made over the head the server's turn would record and never races
    that turn; where the turn recorded it already, the action writes nothing. Answers the recorded head."""
    st.record_head(server, name).expect_ok()
    return server.review(name)["recorded"]["head"]
