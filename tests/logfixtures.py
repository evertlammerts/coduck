"""What the tests of the log of actions share, rules 380 to 385 and 390: the log's file read record by record as rule
384 frames it, and written whole or damaged on purpose; the copy and the incoming ref of a ref, which a test moves by
hand as a fetch of a later increment would, with the commits another instance made; the replay run in a process of its
own; the check that every local ref is its copy with the pending parts applied, rule 383; and a git first on the path
of a process under test that notes every ref it moves and can stop that process, by a kill, just before or just after
a ref move, or hold it there, so that a test reaches every place between a record and its mark."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import gitfixtures as g
import remotefixtures as rf
import statefixtures as sf
from conftest import VERSION, CoDuck, Result, environment

LOG = "actions.log"
NEW = "actions.log.new"
LOCK = "write.lock"
MAIN = sf.MAIN
FORMAT = 1
# The two hyphens of git's long options, which no file of the tests but the fixtures of git and gh may hold.
LONG = "-" * 2
STDIN = LONG + "stdin"
# The refs of the state repository that are its record, as the remote gets them; the copies and the incoming refs
# stand beside them under refs/fetched/ and refs/incoming/.
RECORD = (MAIN, "refs/coduck/")
FETCHED = "refs/fetched/"
INCOMING = "refs/incoming/"


def actions() -> ModuleType:
    """The module of the log, imported when the test that needs it runs."""
    return importlib.import_module("coduck.actions")


def state_folder() -> Path:
    """The folder of the state repository of the test: the state folder its environment names."""
    return Path(os.environ["XDG_STATE_HOME"]) / "coduck"


def log_file(folder: Path | None = None) -> Path:
    return (folder or state_folder()) / LOG


@dataclass(frozen=True)
class Record:
    """One whole record of the log: its number, from 1 for the header, where its line starts and ends in the file,
    and its payload."""

    number: int
    start: int
    end: int
    payload: dict

    @property
    def kind(self) -> str:
        return self.payload["kind"]


def framed(payload: Mapping[str, object] | bytes) -> bytes:
    """One record as rule 384 frames it: the payload's length in hex, a space, the SHA-256 of the payload in hex, a
    space, the payload and a newline."""
    data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
    return f"{len(data):x} {hashlib.sha256(data).hexdigest()} ".encode() + data + b"\n"


def records(path: Path | None = None) -> list[Record]:
    """Every record of the log, each checked whole: its frame, its digest and its payload, a JSON object that names
    its kind and the format 1; fails the test on anything else."""
    data = (path or log_file()).read_bytes()
    found: list[Record] = []
    at = 0
    while at < len(data):
        number = len(found) + 1
        space = data.find(b" ", at)
        assert space > at, f"record {number} of the log has no length: {data[at : at + 80]!r}"
        length = int(data[at:space], 16)
        digest = data[space + 1 : space + 65]
        assert data[space + 65 : space + 66] == b" ", f"record {number} of the log has no digest"
        begin = space + 66
        payload = data[begin : begin + length]
        assert data[begin + length : begin + length + 1] == b"\n", f"record {number} of the log ends in no newline"
        assert hashlib.sha256(payload).hexdigest().encode() == digest, f"record {number} of the log does not match its digest"
        value = json.loads(payload)
        assert isinstance(value, dict) and value.get("format") == FORMAT and isinstance(value.get("kind"), str), f"record {number} of the log is {value!r}"
        found.append(Record(number, at, begin + length + 1, value))
        at = begin + length + 1
    return found


def entries(path: Path | None = None) -> list[dict]:
    """The entries the records of the log hold, in their order."""
    return [record.payload["entry"] for record in records(path) if record.kind == "entry"]


def entry_ids(path: Path | None = None) -> list[str]:
    return [entry["id"] for entry in entries(path)]


def written(path: Path, payloads: Sequence[Mapping[str, object] | bytes]) -> None:
    """Writes the log whole, as the records of the payloads given."""
    path.write_bytes(b"".join(framed(payload) for payload in payloads))


def with_record(path: Path, number: int, frame: bytes) -> None:
    """Puts the bytes given in the place of record number of the log, every other byte staying as it is."""
    found = {record.number: record for record in records(path)}[number]
    data = path.read_bytes()
    path.write_bytes(data[: found.start] + frame + data[found.end :])


# The ways a whole record is damaged on purpose, rule 384 item 2: a digest that does not match, a payload that is no
# JSON, a record of a kind this version does not know, and a record of a format it does not know, each but the first
# in a frame of its own that holds.
DAMAGES = ("digest", "no json", "unknown kind", "unknown format")


def damaged(path: Path, number: int, damage: str) -> None:
    """Damages record number of the log in the way given."""
    found = {record.number: record for record in records(path)}[number]
    data = path.read_bytes()[found.start : found.end]
    if damage == "digest":
        length, digest, rest = data.split(b" ", 2)
        flipped = (b"0" if digest[:1] != b"0" else b"1") + digest[1:]
        frame = b" ".join((length, flipped, rest))
    elif damage == "no json":
        frame = framed(b"{" + json.dumps(found.payload).encode())
    elif damage == "unknown kind":
        frame = framed(found.payload | {"kind": "rewound"})
    elif damage == "unknown format":
        frame = framed(found.payload | {"format": FORMAT + 1})
    else:
        raise ValueError(damage)
    with_record(path, number, frame)


def copy_of(ref: str) -> str:
    """Rule 383: the name of the remote's copy of a ref of the state repository."""
    return FETCHED + ref.removeprefix("refs/")


def incoming_of(ref: str) -> str:
    """Rule 386: the name under which a fetch records what the remote holds of a ref."""
    return INCOMING + ref.removeprefix("refs/")


def fetched(store: Path, ref: str, commit: str) -> None:
    """Sets the incoming ref of the ref to the commit, as a fetch that found it at the remote does: no local ref and no
    copy moves, and no signal."""
    g.git(store, "update-ref", incoming_of(ref), commit)


def main_commit(store: Path, parent: str, files: Mapping[str, sf.File | None], message: str = "Change the files at the remote by hand\n") -> str:
    """A commit of main that the remote holds and this instance has not seen: the files given on the tree of parent,
    None taking a file away; no ref moves."""
    tree = sf.tree_of(store, sf.with_files(store, sf.entries_at(store, parent), files))
    return sf.make_commit(store, tree, [parent], message, sf.HAND, None)


def instance_commit(store: Path, parent: str, files: Mapping[str, str | None], subject: str, author: str, role: str) -> str:
    """A commit of a review that another instance made on parent and pushed, in the form CoDuck writes one: the files
    given on the tree of parent, None taking a file away, its subject, the line of what it was made over, and the
    recorded span of parent, an action id of its own, the side and the version as trailers; no ref moves."""
    tree = g.tree_files(store, parent)
    for path, text in files.items():
        if text is None:
            tree.pop(path, None)
        else:
            tree[path] = g.hash_text(store, text)
    span = [line for line in g.trailers(store, parent) if line.startswith(("Head: ", "Merge-Base: "))]
    trailers = [*span, f"Action: {secrets.token_hex(16)}", f"Role: {role}", f"Coduck: {VERSION}"]
    message = f"{subject}\n\n{json.dumps({'over': {}})}\n\n" + "".join(f"{line}\n" for line in trailers)
    identity = {"GIT_AUTHOR_NAME": author, "GIT_AUTHOR_EMAIL": "", "GIT_COMMITTER_NAME": author, "GIT_COMMITTER_EMAIL": ""}
    return g.git(store, "commit-tree", g.nested_tree(store, tree), "-p", parent, input=message, env=identity).strip()


# The command loads every module a real caller of a replay has loaded, and with them the appliers of every family of
# refs, which those modules register as they load.
REPLAY = "import sys\nfrom coduck import actions, cli\nwith actions.locked():\n    actions.replay(sys.argv[1:])\n"


def replay(cwd: Path, refs: Sequence[str], env: Mapping[str, str | None] | None = None, timeout: float = 60) -> Result:
    """Runs actions.replay of the refs under the lock, in a process of its own as the sync of a later increment runs
    it, from cwd and with the environment given, with every module of the command loaded."""
    proc = subprocess.run([sys.executable, "-c", REPLAY, *refs], cwd=cwd, env=environment(dict(env or {})), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, check=False)
    return Result(proc.returncode, proc.stdout, proc.stderr)


def entry_id(entry: Mapping[str, object]) -> str:
    """The action id of an entry as the readers of actions give it, the entry as it was appended."""
    found = entry["id"]
    assert isinstance(found, str), entry
    return found


def pending_ids(ref: str) -> list[str]:
    """The ids of the entries actions.pending gives for the ref, in the log's order."""
    return [entry_id(entry) for entry in actions().pending(ref)]


def held_ids() -> list[str]:
    """The ids of the entries actions.held gives, newest first."""
    return [entry_id(entry) for entry in actions().held()]


SEPARATOR = "\x1e"


def carried(store: Path, tip: str, base: str | None = None) -> list[tuple[str, str | None]]:
    """Each commit of the first parent chain from base, which it leaves out, or from the root, to tip, oldest first,
    with the action id its Action trailer names, None for a commit that carries none."""
    span = tip if base is None else f"{base}..{tip}"
    out = g.git(store, "log", LONG + "first-parent", LONG + "reverse", LONG + "format=%H %(trailers:key=Action,valueonly=true,separator=%x20)%x1e", span)
    found = []
    for item in out.split(SEPARATOR):
        sha, _, named = item.strip().partition(" ")
        if sha:
            found.append((sha, named.split()[-1] if named.split() else None))
    return found


def ref_problems(store: Path) -> list[str]:
    """Rule 383: where a local ref of the state repository is not its copy with the pending parts on it applied in
    the log's order, each as one commit: for every ref that is a local ref, has a copy or has pending parts, the
    commits between its copy and its tip, or, where it has no copy yet, its newest commits, carry exactly the action
    ids of its pending entries in their order; no action id is on two commits of one ref, so that nothing was
    applied twice; and a ref with no local commit holds nothing pending."""
    local = g.refs(store, RECORD)
    copies = {ref.removeprefix(FETCHED): sha for ref, sha in g.refs(store, FETCHED).items()}
    names = set(local) | {f"refs/{name}" for name in copies}
    problems = []
    for ref in sorted(names):
        ids = pending_ids(ref)
        tip, copy = local.get(ref), copies.get(ref.removeprefix("refs/"))
        if tip is None:
            if ids:
                problems.append(f"{ref} is no ref, but entries {ids} are pending on it")
            continue
        chain = carried(store, tip)
        named = [action for _, action in chain if action is not None]
        if len(named) != len(set(named)):
            problems.append(f"{ref} carries an action id on two commits: {named}")
        if copy is not None:
            if not g.is_ancestor(store, copy, tip):
                problems.append(f"{ref} at {tip} does not descend from its copy {copy}")
                continue
            over = [action for _, action in carried(store, tip, copy)]
        else:
            over = [action for _, action in chain[len(chain) - len(ids) :]] if len(ids) <= len(chain) else [None] * len(ids)
            below = chain[len(chain) - len(ids) - 1][1] if len(chain) > len(ids) else None
            if below is not None and below in ids:
                problems.append(f"{ref} has no copy and its commit below the pending ones carries pending id {below}")
        if over != ids:
            problems.append(f"{ref}: the commits over its copy {copy} carry {over}, and the pending entries are {ids}")
    return problems


def remote_set(coduck: CoDuck, cwd: Path, tmp_path: Path, name: str = "state.git") -> Path:
    """A bare repository in the test's folder, set as the remote of the state repository by coduck state remote set,
    whose test push the remote takes, so that every ref it pushed has its copy; answers its path."""
    bare = g.init_bare(tmp_path / "remotes" / name)
    coduck.ok(cwd, "state", "remote", "set", str(bare))
    return bare


# The products, an issue and a project that holds it, of the state repository of the tests of the log, with the
# product of the repos of the tests.
FILES = rf.FILES | sf.REVIEWED
ISSUE = rf.ISSUE


@dataclass
class Bench:
    """The repos of the tests and a state repository of FILES, its remote a bare repository of the test's own, set by
    coduck state remote set, so that what the command writes stays pending, or None for one with no remote."""

    repo: g.Repo
    store: Path
    remote: Path | None
    coduck: CoDuck
    note: Callable[[str], Path]
    tmp_path: Path

    def run(self, *args: object, env: dict[str, str | None] | None = None, cwd: Path | None = None) -> Result:
        return self.coduck(cwd or self.repo.worktree, *args, env=env)

    def ok(self, *args: object, env: dict[str, str | None] | None = None, cwd: Path | None = None) -> Result:
        return self.coduck.ok(cwd or self.repo.worktree, *args, env=env)

    def open(self, *args: object) -> str:
        return self.coduck.opened(self.run("review", "new", *args, self.note(g.DESCRIPTION)))

    def tip(self, ref: str) -> str:
        return g.commit_of(self.store, ref)


def bench_maker(repo: g.Repo, coduck: CoDuck, isolated: sf.Isolated, note: Callable[[str], Path], tmp_path: Path) -> Callable[..., Bench]:
    """What makes the bench of a test: with remote, its remote set; with extra, more files on main."""

    def make(remote: bool = True, extra: Mapping[str, str] | None = None) -> Bench:
        sf.seed(isolated, FILES | dict(extra or {}), remote=False)
        bare = remote_set(coduck, tmp_path, tmp_path) if remote else None
        return Bench(repo, sf.state_path(isolated), bare, coduck, note, tmp_path)

    return make


def action_of(store: Path, commit: str) -> str:
    """The action id of a commit, which must carry one."""
    found = g.version_of(store, commit)
    assert found != commit, f"{commit} carries no action id"
    return found


def note_record(text: str, author: str = "Ada", seq: int = 1) -> str:
    """A note of a review in format 9 as another instance's reviewer added it."""
    return json.dumps({"author": author, "role": "reviewer", "at": "2026-12-08T09:00:00+00:00", "text": text, "seq": seq}, indent=2) + "\n"


# The stand-in for git: it runs as the real git, but notes every start of the git command a test watches,
# update-ref by default, with its arguments, its standard input and a copy of the log as it stands when the
# command starts; and, for the command armed, it holds the process while the hold is there, or kills its parent, the
# process under test, just before git runs or just after it ended, once, at the start of that command the arming
# names. It writes no two hyphens, which no file of the tests may hold.
STOPPER = """#!{python} -sS
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time

CONTROL = {control!r}
REAL = {git!r}
LOG = {log!r}
WATCHED = {watched!r}
STDIN = "-" * 2 + "stdin"
args = sys.argv[1:]
at = 0
while at < len(args) and args[at].startswith("-"):
    at += 2 if args[at] in ("-c", "-C") else 1
sub = args[at] if at < len(args) else ""


def path(name):
    return os.path.join(CONTROL, name)


def read_json(name):
    try:
        with open(path(name)) as found:
            return json.load(found)
    except (OSError, ValueError):
        return None


armed = read_json("armed")
if sub not in WATCHED and (armed is None or armed.get("sub") != sub):
    os.execv(REAL, ["git", *args])
data = sys.stdin.buffer.read() if STDIN in args[at:] else None
with open(path("calls.lock"), "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    calls = []
    if os.path.exists(path("calls.jsonl")):
        with open(path("calls.jsonl")) as found:
            calls = [json.loads(line) for line in found if line.strip()]
    seq = len(calls) + 1
    n = 1 + sum(1 for call in calls if call["sub"] == sub)
    snapshot = None
    if os.path.exists(LOG):
        snapshot = path("log-" + str(seq))
        shutil.copyfile(LOG, snapshot)
    armed = read_json("armed")
    trigger = None
    if armed is not None and armed.get("sub") == sub:
        if armed["mode"] == "hold":
            trigger = "hold"
        elif n - armed["since"] == armed["nth"]:
            trigger = armed["mode"]
            os.unlink(path("armed"))
    note = {{"seq": seq, "pid": os.getpid(), "parent": os.getppid(), "sub": sub, "n": n, "args": args, "input": None if data is None else data.decode(errors="surrogateescape"), "log": snapshot, "trigger": trigger, "at": time.time()}}
    with open(path("calls.jsonl"), "a") as log:
        log.write(json.dumps(note) + "\\n")
if trigger == "hold":
    deadline = time.monotonic() + 60
    parent = os.getppid()
    while os.path.exists(path("hold")) and time.monotonic() < deadline:
        if os.getppid() != parent:
            sys.exit(1)
        time.sleep(0.05)
if trigger == "before":
    os.kill(os.getppid(), signal.SIGKILL)
    sys.exit(1)
signal.signal(signal.SIGPIPE, signal.SIG_DFL)
code = subprocess.run([REAL, *args], input=data, stdin=None if data is not None else subprocess.DEVNULL).returncode
if trigger == "after":
    os.kill(os.getppid(), signal.SIGKILL)
sys.exit(code)
"""


@dataclass(frozen=True)
class Call:
    """One start of a watched git command that the stopper noted: its order among all of them, its process and the
    process under test that started it, the command, how many of that command the stopper saw so far, its arguments
    and standard input, the copy of the log made as it started, what the stopper did to it, and when."""

    seq: int
    pid: int
    parent: int
    sub: str
    n: int
    args: list[str]
    input: str | None
    log: Path | None
    trigger: str | None

    def moves(self) -> dict[str, str | None]:
        """The refs an update-ref sets, each with the commit it sets it to, None for a ref it deletes, as its
        arguments or the transaction on its standard input give them."""
        assert self.sub == "update-ref", self.sub
        given = self.args[self.args.index("update-ref") + 1 :]
        found: dict[str, str | None] = {}
        if STDIN in given:
            for line in (self.input or "").replace("\0", "\n").splitlines():
                verb, *rest = line.split(" ")
                if verb in ("update", "create"):
                    found[rest[0]] = rest[1]
                elif verb == "delete":
                    found[rest[0]] = None
            return found
        plain = [arg for arg in given if not arg.startswith("-")]
        if "-d" in given:
            return {plain[0]: None}
        return {plain[0]: plain[1]}


class Stopper:
    """The stand-in in a folder of the test's own: env puts it first on the path of a command or a server."""

    def __init__(self, folder: Path, log: Path, watched: Sequence[str] = ("update-ref",)) -> None:
        real = shutil.which("git")
        assert real is not None, "git is on the path"
        self.control = folder / "stopper"
        self.control.mkdir(parents=True)
        script = self.control / "git"
        script.write_text(STOPPER.format(python=sys.executable, control=str(self.control), git=real, log=str(log), watched=tuple(watched)))
        script.chmod(0o755)
        self.env: dict[str, str | None] = {"PATH": f"{self.control}{os.pathsep}{os.environ['PATH']}"}

    def calls(self) -> list[Call]:
        found = self.control / "calls.jsonl"
        if not found.exists():
            return []
        notes = [json.loads(line) for line in found.read_text().splitlines() if line.strip()]
        return [Call(n["seq"], n["pid"], n["parent"], n["sub"], n["n"], n["args"], n["input"], None if n["log"] is None else Path(n["log"]), n["trigger"]) for n in notes]

    def arm(self, mode: str, nth: int = 1, sub: str = "update-ref") -> None:
        """From now on, the nth start of sub kills its parent just before git runs (before) or just after it ended
        (after), once; or every start of sub waits while the hold lasts (hold), until release."""
        if mode == "hold":
            (self.control / "hold").touch()
        since = sum(1 for call in self.calls() if call.sub == sub)
        (self.control / "armed").write_text(json.dumps({"sub": sub, "mode": mode, "nth": nth, "since": since}))

    def disarm(self) -> None:
        (self.control / "armed").unlink(missing_ok=True)
        self.release()

    def release(self) -> None:
        (self.control / "hold").unlink(missing_ok=True)

    def stopped(self) -> Call | None:
        """The call at which the stopper killed the process under test, None while it killed none."""
        found = [call for call in self.calls() if call.trigger in ("before", "after")]
        return found[-1] if found else None

    def holding(self, sub: str = "update-ref") -> list[Call]:
        """The calls of sub that the hold met."""
        return [call for call in self.calls() if call.sub == sub and call.trigger == "hold"]

    def wait_held(self, sub: str = "update-ref", timeout: float = 30) -> Call:
        """Waits until a start of sub is held, and answers it."""
        deadline = time.monotonic() + timeout
        while not self.holding(sub):
            assert time.monotonic() < deadline, f"no git {sub} was held within {timeout} seconds"
            time.sleep(0.05)
        return self.holding(sub)[0]


# The stand-in for git that asks, for every start, what core.fsync and core.fsyncMethod the real git takes for it, with
# the options, the environment and the folder that start has, and then runs as that git.
ASKING = """#!{python} -sS
import fcntl
import json
import os
import subprocess
import sys

REAL = {git!r}
NOTES = {notes!r}
args = sys.argv[1:]
at = 0
while at < len(args) and args[at].startswith("-"):
    at += 2 if args[at] in ("-c", "-C") else 1
options = args[:at]


def asked(key):
    found = subprocess.run([REAL, *options, "config", key], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return found.stdout.strip() if found.returncode == 0 else None


note = {{"args": args, "parent": os.getppid(), "fsync": asked("core.fsync"), "method": asked("core.fsyncMethod")}}
with open(NOTES, "a") as log:
    fcntl.flock(log, fcntl.LOCK_EX)
    log.write(json.dumps(note) + "\\n")
os.execv(REAL, ["git", *args])
"""


class Asking:
    """The stand-in that asks git's settings of durability for every start, in a folder of the test's own."""

    def __init__(self, folder: Path) -> None:
        real = shutil.which("git")
        assert real is not None, "git is on the path"
        place = folder / "asking"
        place.mkdir(parents=True)
        self.notes = place / "starts.jsonl"
        script = place / "git"
        script.write_text(ASKING.format(python=sys.executable, git=real, notes=str(self.notes)))
        script.chmod(0o755)
        self.env: dict[str, str | None] = {"PATH": f"{place}{os.pathsep}{os.environ['PATH']}"}

    def starts(self) -> list[dict]:
        return [json.loads(line) for line in self.notes.read_text().splitlines() if line.strip()] if self.notes.exists() else []
