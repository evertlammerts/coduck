"""The state repository, rules 90, 92, 93, 97 and 114: one bare git repository, state.git in the state folder, whose
branch main holds every product, project and issue as a Markdown file, and whose refs under refs/coduck/reviews/ are
the reviews. Where it is, making it at the first write, the repositories and formats it refuses, reading the commit
main points at with the record at the tip of each review ref, writing one commit on main by compare and swap, of one
change or of many, the names writes go under, and the history of each file. The subjects of the commits CoDuck writes
name their action; a commit made by hand may say anything. What the files and the records say is no business of
this module."""

from __future__ import annotations

import base64
import os
import re
import shutil
import tempfile
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from coduck import actions, common, git
from coduck.names import PREFIX as BRANCHES
from coduck.names import name_of, parts, ref_of

FORMAT = 1
MAIN = "refs/heads/main"
# A review named before 1.5.0 is a ref under this prefix, named by the rest of the ref, rule 114, and one named by
# its branch a ref under BRANCHES, rule 343.
REVIEWS = "refs/coduck/reviews/"
REVIEW_PREFIXES = (REVIEWS, BRANCHES)
KINDS = ("products", "projects", "issues")
# The commit that makes the repository writes for neither side, under a name of its own, as a migration does.
MAKER = common.Writer("coduck", None)
# The first word of the subject of every commit CoDuck writes on main names its action, as on review refs, so that a
# reader of the history can tell the actions apart by it; a commit made by hand may say anything.
ACTIONS = ("make", "create", "set", "add", "remove", "move", "attach")
# A commit of many changes names this many of them in its subject and counts the rest, so that its subject stays a
# line that a log can show; its diff names every file.
NAMED = 10
MADE = "make the state repository"
# No push may move main back or delete it, so that none drops a write, and a reflog keeps what main held.
SETTINGS = {"receive.denyNonFastForwards": "true", "receive.denyDeletes": "true", "core.logAllRefUpdates": "true"}
NUMBER = re.compile(r"[1-9][0-9]*\n?")
README = (
    "# CoDuck's state repository\n\nThis repository holds the products, projects and issues that CoDuck keeps, one Markdown file each in "
    "`products/`, `projects/` and `issues/`. The file `format` holds the version of their format, which CoDuck's README describes in its "
    'section "The state repository". CoDuck changes these files by commits on `main`, and so can you: change a field and leave the '
    "others as they are, and never rename, move or delete a file.\n"
)


class Unreadable(common.Refused):
    """A state repository that CoDuck neither reads nor writes as a whole, rule 90: no git repository at its path,
    one with a worktree, one without main, or one in another format than this version's."""


@dataclass(frozen=True)
class Entry:
    """An entry of main's tree: its mode, the type of its object (blob, tree or commit) and the object's id."""

    mode: str
    kind: str
    sha: str


@dataclass(frozen=True)
class Snapshot:
    """What main holds at one commit: every entry of its tree at every depth but its folders, by path, the bytes of
    every plain file at the top and directly in the three folders, and the path of every folder at every depth, an
    empty one too; and, read with it, the version that commit names (rule 352) and the tip of every review ref, by
    the rest of its name after REVIEWS, with the bytes of the record at each tip that holds one. Before the first
    write there is no commit and nothing is held.
    What a reader derives from a snapshot is kept with it, in derived. A snapshot that a change of many things made of
    an earlier one holds the same entries and reviews with other bytes in the files written, and names what was
    derived from the earlier one and those files, so that a reader derives again only what they change."""

    commit: str | None
    entries: dict[str, Entry]
    files: dict[str, bytes]
    folders: frozenset[str] = frozenset()
    derived: dict[str, object] = field(default_factory=dict, compare=False, repr=False)
    earlier: dict[str, object] | None = field(default=None, compare=False, repr=False)
    written: frozenset[str] = field(default=frozenset(), compare=False)
    reviews: dict[str, str] = field(default_factory=dict)
    records: dict[str, bytes] = field(default_factory=dict)
    version: str | None = field(default=None, compare=False)


@dataclass(frozen=True)
class Made:
    """What a change makes of a snapshot: the subject of its commit, one line whose first word is one of ACTIONS,
    the new bytes of each file it writes, and what the write answers beside the version; and for its entry in the
    log of actions, rule 391, what it was made over, by the field it read, a text by value, and the change as data,
    the name of its maker and the arguments that make it again over what it read, as change_of takes it. A change of
    no maker gives no data, and its entry holds the files it wrote."""

    subject: str
    files: dict[str, bytes]
    result: dict = field(default_factory=dict)
    over: Mapping[str, Any] = field(default_factory=dict)
    data: Mapping[str, Any] | None = None


type Change = Callable[[Snapshot], Made | None]

# Rule 391: the makers of the changes of main by the names their data give, which the modules that hold them fill as
# they load, so that change_of makes a change of an entry back without this module importing them.
MAKERS: dict[str, Callable[..., Change]] = {}
# The one key of a text in what a change was made over, which the line of its commit names by its blob, rule 351.
TEXT = "text"


@dataclass(frozen=True)
class Stamp:
    """When and by whom a file was created or changed: the author time of the commit in ISO form, its author, and the
    side its Role trailer names, None for a commit that names none, as one made by hand."""

    at: str
    by: str
    role: str | None = None


def stamped(author: str, when: int, message: str) -> Stamp:
    """The stamp of a commit by its author, its author time in seconds since the epoch and its whole message."""
    return Stamp(common.iso(when), author, common.trailers(message).get("Role"))


def path() -> Path:
    return common.state_repository()


def repository() -> Path | None:
    """The state repository, or None when nothing is at its path; refused, rule 90, when what is there is no git
    repository or one with a worktree, and in git's own words when git cannot read it."""
    where = path()
    if not os.path.lexists(where):
        return None
    try:
        bare = git.is_bare(where)
    except git.GitError as error:
        raise Unreadable(f"git cannot read the state repository {where}: {error}") from None
    if bare:
        return where
    if bare is False or git.is_repository(where / ".git"):
        raise Unreadable(f"{where} is a git repository with a worktree; the state repository is bare, so that no checkout lags behind what CoDuck writes")
    raise Unreadable(f"{where} is no git repository, so CoDuck keeps no state there: move it away, and the next change makes the state repository")


def version() -> str | None:
    """Rule 93: the commit main points at, or None before the first write; refused as a read is, for a repository
    without main or in another format. It reads the file format alone, so a page can ask for it again and again."""
    where = repository()
    if where is None:
        return None
    commit = main_of(where)
    found = git.tree_listing(where, commit).get("format")
    readable(where, None if found is None else Entry(*found))
    return commit


def main_version() -> str | None:
    """Rule 352: the version of main a page names, that of the commit version gives, None before the first write."""
    commit = version()
    return None if commit is None else version_at(path(), commit)


def version_at(where: Path, commit: str) -> str:
    """Rule 352: the version that a commit of a ref of the repository names: the action id of its Action trailer, or
    its own id where it carries none, as a commit of before 1.5.0, read from the commit alone."""
    (found,) = git.read_objects(where, [commit])
    return version_in(commit, found)


def version_in(commit: str, found: tuple[str, bytes] | None) -> str:
    """Rule 352: the version a commit names, from the commit object as git.read_objects gives it."""
    message = b"" if found is None else found[1].partition(b"\n\n")[2]
    return common.trailers(message.decode(errors="replace")).get("Action") or commit


def main_of(where: Path) -> str:
    """Rule 90: the commit main points at, refused for a repository without main."""
    return main_in(where, {MAIN: commit} if (commit := git.ref_commit(where, MAIN)) is not None else {})


def main_in(where: Path, refs: Mapping[str, str]) -> str:
    """Rule 90: the commit main points at among the refs of the repository given, refused where they hold no main."""
    if MAIN not in refs:
        raise Unreadable(f"the state repository {where} has no branch main")
    return refs[MAIN]


def contents(where: Path, blobs: Mapping[str, str]) -> dict[str, bytes]:
    """The bytes of each blob, by the name it is given, in one batch."""
    found = {name: data for name, data in zip(blobs, git.read_blobs(where, list(blobs.values())), strict=True) if data is not None}
    if len(found) < len(blobs):
        raise git.GitError(f"the state repository {where} lacks the content of {', '.join(name for name in blobs if name not in found)}")
    return found


def readable(where: Path, entry: Entry | None) -> None:
    """Rule 90: refuses a repository whose file format, at the top of main, does not hold this version's format."""
    if entry is None or entry.mode not in git.PLAIN_MODES:
        raise Unreadable(f"the state repository {where} holds no file format, so CoDuck cannot tell its format and reads and writes nothing there")
    held = contents(where, {"format": entry.sha})["format"].decode(errors="replace")
    if not NUMBER.fullmatch(held):
        raise Unreadable(f"the file format of the state repository {where} holds {held!r}, which is no format: a format is a whole number from 1 up")
    number = int(held)
    if number > FORMAT:
        raise Unreadable(f"the state repository {where} is in format {number}, written by a newer CoDuck; this version reads and writes format {FORMAT} alone")
    if number < FORMAT:
        raise Unreadable(f"the state repository {where} is in format {number}; run coduck state migrate")


def read() -> Snapshot:
    """Rules 93 and 114: what main holds, read from the commit it points at and never from a worktree, and the review
    refs with the record at each tip, review.json, in one batch. A repository that does not exist reads as an empty
    one and is not made; one CoDuck cannot read as a whole is refused before any file of it is read."""
    where = repository()
    if where is None:
        return Snapshot(None, {}, {})
    return snapshot_at(where, main_of(where))


def snapshot_at(where: Path, commit: str) -> Snapshot:
    """What read gives for a commit of main, the one main points at or one a replay built, with the review refs as
    they are now."""
    listing = git.tree_with_folders(where, commit)
    entries = {name: Entry(*item) for name, item in listing.items() if item[1] != "tree"}
    readable(where, entries.get("format"))
    held = {name: entry.sha for name, entry in entries.items() if entry.mode in git.PLAIN_MODES and at_top_or_in_a_kind(name)}
    reviews = reviews_of(where)
    main, *found = git.read_objects(where, [commit, *(f"{tip}:review.json" for tip in reviews.values())])
    records = {name: item[1] for name, item in zip(reviews, found, strict=True) if item is not None and item[0] == "blob"}
    folders = frozenset(name for name, item in listing.items() if item[1] == "tree")
    return Snapshot(commit, entries, contents(where, held), folders, reviews=reviews, records=records, version=version_in(commit, main))


def reviews_of(where: Path) -> dict[str, str]:
    """Rules 114 and 343: the tip of every review ref of both families, by name, as named_reviews names them."""
    return named_reviews(git.refs(where, *REVIEW_PREFIXES))


def named_reviews(refs: Mapping[str, str]) -> dict[str, str]:
    """Rule 343: the review refs among the refs given with their tips, by the names review_name gives them."""
    return {name: tip for ref, tip in refs.items() if (name := review_name(ref)) is not None}


def review_name(ref: str) -> str | None:
    """Rule 343: the name of a review ref of either family: a ref under REVIEWS by the rest of its name, whether or
    not that rest is a name, and one under BRANCHES by the name it is the ref of, or by the full ref where it is no
    name's, which follows no rule of a name, so that it reads as no review; None for a ref of neither family."""
    if ref.startswith(REVIEWS):
        return ref.removeprefix(REVIEWS)
    if ref.startswith(BRANCHES):
        return name_of(ref) or ref
    return None


def review_ref(name: str) -> str:
    """Rules 114, 342 and 343: the ref of a review by the name named_reviews gives it."""
    if name.startswith(BRANCHES):
        return name
    return ref_of(name) if parts(name) is not None else REVIEWS + name


def at_top_or_in_a_kind(name: str) -> bool:
    folder, _, rest = name.partition("/")
    return not rest or (folder in KINDS and "/" not in rest)


def message(subject: str, by: common.Writer, action: str | None = None, over: Mapping[str, object] | None = None, made: Mapping[str, Any] | None = None) -> str:
    """Rules 92, 351 and 380: the subject, the one line of what the action was made over, then as git trailers the
    action id that names the write, a new one where none is given, the side that wrote, the name a message for the
    reviewer was posted through, and the version of CoDuck; a write for neither side records no side. The commit of
    an entry, made, takes the entry's action id and the version of CoDuck that made it, so that it is the same commit
    whichever version builds it again."""
    action, version = (made["id"], made.get("coduck")) if made is not None else (action or common.action_id(), common.package_version())
    named = (("Action", action), ("Role", by.role), ("Through", by.through), ("Coduck", version))
    return common.commit_message(subject, over or {}, named)


def make() -> Path:
    """Rule 90: the state repository, made when nothing is at its path yet. It is built whole in a folder of its own
    beside that path, a bare repository readable by its user alone with the settings and a first commit of the
    README and the format on main, and renamed into place, so that no process ever sees one half made; when another
    process renames its own into place first, that one is used."""
    where = repository()
    if where is not None:
        return where
    where = path()
    where.parent.mkdir(parents=True, exist_ok=True)
    building = Path(tempfile.mkdtemp(dir=where.parent, prefix=".state-"))
    try:
        git.init_bare(building)
        for key, value in SETTINGS.items():
            git.set_config(building, key, value)
        blobs = dict(zip(("README.md", "format"), git.hash_blobs(building, [README.encode(), f"{FORMAT}\n".encode()]), strict=True))
        first = git.commit_tree(building, git.tree_with(building, None, blobs), [], message(MADE, MAKER), MAKER.name)
        git.update_ref(building, MAIN, first, None)
        os.rename(building, where)
        git.forget(where)
        return where
    except OSError:
        if not os.path.lexists(where):
            raise
    finally:
        shutil.rmtree(building, ignore_errors=True)
    return make()


def names() -> common.Names:
    """Rule 92: the screen names of the settings, which common.settings reads in the state repository alone; refused,
    as a read is, while what is at its path is no state repository CoDuck can read."""
    repository()
    return common.screen_names()


def writer(given: str | None) -> common.Writer:
    """Rule 92: a command, writing under the name -n gives or else coduck.cliuser, on the agent's side; a name equal
    to the web user's is refused before anything is made."""
    return common.Writer(common.caller_name(names(), given), common.AGENT)


def reviewer() -> common.Writer:
    """Rule 92: the server, writing under coduck.webuser or else user.name, on the reviewer's side; refused, making
    nothing, when neither is set."""
    repository()
    return common.reviewer()


def subject_of(made: Made) -> str:
    """Rule 92: the subject of what a change made, which must be one line whose first word names its action."""
    if made.subject.partition(" ")[0] not in ACTIONS or common.CONTROL.search(made.subject):
        raise ValueError(f"a subject on main is one line whose first word is one of {', '.join(ACTIONS)}: {made.subject!r}")
    return made.subject


def written_tree(where: Path, commit: str, files: Mapping[str, bytes]) -> str:
    """The tree of the commit with the files written in it, every other entry kept; refused where a file cannot go."""
    blobs = dict(zip(files, git.hash_blobs(where, list(files.values())), strict=True))
    try:
        return git.tree_with(where, commit, blobs)
    except ValueError as error:
        raise common.Refused(str(error)) from error


def write(by: common.Writer, change: Change) -> dict:
    """Rules 92 and 97: one commit on main of what one change makes of the snapshot of main, by the writer, as
    write_many makes it. A change of nothing, None or files that hold what main holds already, writes nothing.
    Answers the version main holds after the write, with the change's result."""
    found = write_many(by, [change])
    return {"version": found["version"]} | {key: value for key, value in found["results"][0].items() if key != "wrote"}


def write_many(by: common.Writer, changes: Sequence[Change], batch: bool = False) -> dict:
    """Rules 92 and 97: one commit on main of what the changes make, by the writer, each made in its order of the
    snapshot of main with the files the changes before it wrote, so that it sees what they made: after a change that
    wrote, a snapshot made of the one before, and after one that wrote nothing, the same snapshot. Its parent is the
    commit they were made from, and it is set by compare and swap, every change made again from the new main
    whenever another writer moved main first, so that no write is lost and every entry no change names stays as it
    was. A change wrote when it gave a file other bytes than it held before that change; the subject names the
    changes that wrote, in their order, joined by "; ", the first NAMED of them and then how many more. When the
    files hold what main holds already, the changes write nothing, and the first write of something makes the
    repository and is made again on its first commit. A change of many things changes files that main holds alone,
    and is refused as a fault of its caller when one of them writes another: a new thing is made by a write of its
    own, a change of one, which may make files. Answers the version main holds after the write and the result of
    each change, with whether it wrote.
    Rules 381 and 391: under the write lock, the changes are judged on main as it is, a change that does not land
    being refused at once with nothing logged, and those that wrote become one entry of the log of actions, made
    durable before main moves, and its mark once it moved. Under the lock only a hand moves main meanwhile: the entry,
    never answered, then leaves the log, and the changes are made again as above, with a new entry. A batch, as POST
    /api/changes writes one, is held back on a replay in the words its route refuses it with, each after the kind
    and the name of its change's thing."""
    failure = None
    with locked():
        for _ in range(common.ATTEMPTS):
            current = read()
            done = applied(current, changes)
            if not done.changed:
                return {"version": None if current.commit is None else version_at(path(), current.commit), "results": done.results}
            if current.commit is None:
                make()
                continue
            made = entry(by, done.subject, [part_of(done, batch)], {"words": done.subject})
            logged(made)
            commit = entry_commit(current, done, made, made["parts"][0])
            try:
                git.update_ref(path(), MAIN, commit, current.commit)
            except git.GitError as error:
                failure = error
                unlogged()
                common.pause()
                continue
            marked()
            return {"version": made["id"], "results": done.results}
    raise common.Refused(f"could not add a commit to main of the state repository {path()}: {failure}")


@dataclass(frozen=True)
class Applied:
    """What changes made of one snapshot of main, as write_many makes them: the files they write, the subject of their
    commit, the result of each change with whether it wrote, and whether the files hold anything main does not; and
    for the entry of the log, rule 391, the data of each change that wrote, in their order, with what each was made
    over."""

    files: dict[str, bytes]
    subject: str
    results: list[dict]
    changed: bool
    changes: list[dict] = field(default_factory=list)
    overs: list[dict] = field(default_factory=list)


def applied(current: Snapshot, changes: Sequence[Change], subject: str | None = None) -> Applied:
    """Rules 92 and 97: what the changes make of the snapshot, each in its order of the snapshot with the files the
    changes before it wrote, as write_many describes; a change of many things that writes a file main does not hold
    is refused as a fault of its caller. The subject given, an entry's, stands for the one the changes name, rule
    389, so that a change that lands as nothing on a replay leaves the commit's message as it was."""
    seen = current
    files: dict[str, bytes] = {}
    said: list[str] = []
    results: list[dict] = []
    data: list[dict] = []
    overs: list[dict] = []
    for change in changes:
        made = change(seen)
        new = [] if made is None or len(changes) == 1 else [name for name in made.files if name not in current.entries]
        if new:
            raise ValueError(f"a change of many things changes files that main holds, and {', '.join(new)} is none of them: a new thing is made by a write of its own")
        written = frozenset() if made is None else frozenset(name for name, data in made.files.items() if seen.files.get(name) != data)
        if made is not None and written:
            said.append(subject_of(made))
            files |= made.files
            data.append(dict(made.data) if made.data is not None else files_data(made))
            overs.append(dict(made.over))
            seen = Snapshot(current.commit, current.entries, current.files | files, current.folders, earlier=seen.derived, written=written, reviews=current.reviews, records=current.records, version=current.version)
        results.append(({} if made is None else made.result) | {"wrote": bool(written)})
    rest = len(said) - NAMED
    named = "; ".join(said[:NAMED]) + (f"; and {rest} more" if rest > 0 else "")
    return Applied(files, named if subject is None else subject, results, any(current.files.get(name) != data for name, data in files.items()), data, overs)


def committed(current: Snapshot, done: Applied, by: common.Writer, action: str | None = None, at: str | None = None) -> str:
    """Rules 92 and 351: the commit of what the changes made of the snapshot, by the writer, named by the action id
    given or a new one, at the time given as its author's and its committer's, else now, whose parent is the commit
    the snapshot was read from, which must be one; it sets no ref. Its line of what it was made over is what each
    change that wrote was made over. The commit of an entry is entry_commit's."""
    return commit_of(current, done, message(done.subject, by, action, over_line(current, done.overs)), by, None if at is None else dates_of(at))


def entry_commit(current: Snapshot, done: Applied, made: Mapping[str, Any], part: Mapping[str, Any]) -> str:
    """Rules 351, 358 and 389: the commit of what the changes of the entry's part on main made of the snapshot, by
    the entry's writer, at its time, with its action id and its version of CoDuck, and the line of what the part was
    made over, whatever the changes wrote, so that the same entry on the same parent makes the same commit, also where
    a change lands as nothing on a replay."""
    by = writer_of(made)
    return commit_of(current, done, message(done.subject, by, over=over_line(current, part["over"]["changes"]), made=made), by, dates_of(made["at"]))


def commit_of(current: Snapshot, done: Applied, said: str, by: common.Writer, dates: tuple[str, str] | None) -> str:
    if current.commit is None:
        raise ValueError("a commit on main is made on the commit main points at, and there is none yet")
    where = path()
    return git.commit_tree(where, written_tree(where, current.commit, done.files), [current.commit], said, by.name, dates=dates)


def over_line(current: Snapshot, overs: Sequence[Mapping[str, Any]]) -> dict:
    """Rule 351: the line of what the changes were made over, each change's over with a text by the id git gives it
    as a blob."""
    return {"changes": [{key: git.blob_named(value, current.commit) if key == TEXT and isinstance(value, str) else value for key, value in found.items()} for found in overs]}


def dates_of(at: str) -> tuple[str, str]:
    """Rule 358: the author's and the committer's date of a commit made of an entry, both its time."""
    date = f"{common.seconds(at)} +0000"
    return date, date


# ==== the log of actions, rules 380 to 384, reached from here alone, so that a change of its interface is one place


@contextmanager
def locked() -> Generator[None]:
    """Rule 382: the one write lock of the state repository, recovery run first; releasing it after a write writes
    the signal of a change, and an entry logged and never marked leaves the log where no ref moved to it."""
    with actions.locked():
        yield


def logged(made: dict) -> None:
    """Rules 381 and 384: appends the entry to the log and makes it durable, before any ref it names moves."""
    actions.append(made)


def marked() -> None:
    """Rule 384: the mark that the refs of the entry last logged moved and are durable."""
    actions.applied()


def unlogged() -> None:
    """Rule 384: takes the entry last logged, which was never answered and to which no ref moved, back out of the
    log, so that a write made again after a clash by hand logs a new one."""
    actions.withdrawn()


def applier(family: str, apply: Callable[[Path, dict, dict, str | None], str]) -> None:
    """Rules 389 and 391: what makes the commit of a part of an entry on a ref of the family given, for the replay
    and for recovery: given the state repository, the entry, the part and the commit it is made on, None for a ref
    that does not exist yet, it answers the commit, the same from the same entry and parent, and is refused, in the
    words of the reason, where the part does not land. It moves no ref."""
    actions.APPLY[family] = apply


def built_tip(ref: str) -> str | None:
    """Rule 389: the commit of the ref as the replay or recovery under way has built it so far, where it builds that
    ref, else as the ref holds it, so that a part of an entry is judged on the other refs as the replay built them."""
    return actions.built(ref)


def entry(by: common.Writer, subject: str, parts: list[dict], shows: Mapping[str, Any] | None = None) -> dict:
    """Rule 380: an entry of the log of a write by the writer whose commits name the subject, made now by the one
    maker of entries, its kind the first word of the subject, with what the list of held actions shows of it, rule
    390."""
    return actions.entry(by, subject.partition(" ")[0], parts, **({} if shows is None else {"shows": dict(shows)}))


def writer_of(made: Mapping[str, Any]) -> common.Writer:
    """Who made an entry, as its by names them."""
    by = made["by"]
    return common.Writer(by["name"], by["role"], by.get("through"))


def part_of(done: Applied, batch: bool = False) -> dict:
    """Rule 391: the one part on main of an entry: its changes as data, each that wrote, with the subject of its
    commit, whether they are a batch of POST /api/changes, and what each was made over, its texts by value; with the
    thing they change, where they change one."""
    things = {(args.get("kind", data["maker"].removeprefix("create_")), args["name"]) for data in done.changes if "name" in (args := data["args"])}
    thing = {"thing": dict(zip(("kind", "name"), next(iter(things)), strict=True))} if len(things) == 1 else {}
    inputs = {"subject": done.subject, "changes": done.changes} | ({"batch": True} if batch else {})
    return {"ref": MAIN, "inputs": inputs, "over": {"changes": done.overs}, "made": {}} | thing


def changes_of(part: Mapping[str, Any]) -> list[Change]:
    """Rule 391: the changes a part on main holds, made back from their data."""
    return [change_of(data) for data in part["inputs"]["changes"]]


class Conflicted(common.Refused):
    """Rule 371: a change of a text whose merge by lines conflicts, with the merged text and git's markers, which a
    replay holds its part back with, after its words."""

    def __init__(self, words: str, conflict: str | None = None) -> None:
        super().__init__(words)
        self.conflict = conflict


def held_as(data: Mapping[str, Any], change: Change, batch: bool) -> Change:
    """Rules 96, 371 and 391: a change of an entry whose refusal on a replay holds its part back in the words the
    same write is refused with when it is made now: in a batch after the kind and the name of its thing, and with the
    merged text and git's markers after them where the merge of a text conflicts, the refusal then carrying the
    merged text too, for the list of held actions."""

    def made(snapshot: Snapshot) -> Made | None:
        try:
            return change(snapshot)
        except common.Refused as refusal:
            words = f"{data['args']['kind']} {data['args']['name']}: {refusal}" if batch else str(refusal)
            conflict = refusal.conflict if isinstance(refusal, Conflicted) else None
            if conflict is None:
                raise common.Refused(words) from refusal
            raise Conflicted(f"{words}\n{conflict}", conflict) from refusal

    return made


def change_of(data: Mapping[str, Any]) -> Change:
    """Rule 391: the change that data names, made back by its maker from its arguments, so that it is made over what
    the change read when it was made."""
    maker = MAKERS.get(data["maker"])
    if maker is None:
        raise ValueError(f"no maker of a change of main is named {data['maker']}")
    return maker(**data["args"])


def files_data(made: Made) -> dict:
    """Rule 391: the data of a change of no maker: the files it wrote, by value, which its replay writes again over
    whatever main holds."""
    return {"maker": "files", "args": {"subject": made.subject, "files": {name: base64.b64encode(data).decode() for name, data in made.files.items()}}}


def files_change(subject: str, files: Mapping[str, str]) -> Change:
    """The change of files_data: those files, each given in base64, with its subject."""
    held = {name: base64.b64decode(data) for name, data in files.items()}

    def change(snapshot: Snapshot) -> Made:
        return Made(subject, dict(held), data=files_data(Made(subject, held)))

    return change


MAKERS["files"] = files_change


def replayed(where: Path, made: Mapping[str, Any], part: Mapping[str, Any], parent: str | None) -> str:
    """Rules 389 and 391: the commit of an entry's part on main made on the parent, a commit of main, its changes made
    back from their data and applied with what each was made over, a batch as one commit; refused, in the words of
    the first change that does not land, where one does not, and so as a whole. A part all of whose changes land as
    nothing makes its commit all the same, its tree unchanged. A review a change names is read as the replay has
    built its ref, so that a part on main sees the review's part of the same entry, or of one before it."""
    if parent is None:
        raise common.Refused(f"the state repository {where} has no branch main")
    current = with_reviews(where, snapshot_at(where, parent), reviews_named(part["inputs"]["changes"]))
    batch = bool(part["inputs"].get("batch"))
    changes = [held_as(data, change, batch) for data, change in zip(part["inputs"]["changes"], changes_of(part), strict=True)]
    return entry_commit(current, applied(current, changes, part["inputs"]["subject"]), made, part)


def reviews_named(changes: Sequence[Mapping[str, Any]]) -> list[str]:
    """Rule 389: every review the data of the changes name: the items of a change of a list of reviews, and the
    thing of an attach to a review."""
    found: list[str] = []
    for data in changes:
        args = data["args"]
        if args.get("field") == "reviews":
            found += [*args.get("items", ()), *(value for key in ("item", "before") if isinstance(value := args.get(key), str))]
        elif data["maker"] == "attach" and args.get("kind") == "review":
            found.append(args["name"])
    return found


def with_reviews(where: Path, snapshot: Snapshot, named: Sequence[str]) -> Snapshot:
    """Rule 389: the snapshot with each review named, by its name in full, at the tip of its ref as the replay or
    recovery under way has built it, with its record there, or without it where that ref is not there."""
    tips = {name: built_tip(review_ref(name)) for name in dict.fromkeys(named)}
    if all(snapshot.reviews.get(name) == tip for name, tip in tips.items()):
        return snapshot
    held = {name: tip for name, tip in tips.items() if tip is not None}
    found = git.read_objects(where, [f"{tip}:review.json" for tip in held.values()])
    records = {name: item[1] for name, item in zip(held, found, strict=True) if item is not None and item[0] == "blob"}
    reviews = {name: tip for name, tip in snapshot.reviews.items() if name not in tips} | held
    kept = {name: data for name, data in snapshot.records.items() if name not in tips} | records
    return Snapshot(snapshot.commit, snapshot.entries, snapshot.files, snapshot.folders, reviews=reviews, records=kept, version=snapshot.version)


applier("main", replayed)


def history(snapshot: Snapshot) -> dict[str, tuple[Stamp, Stamp]]:
    """Rule 93: when, by whom and on which side each file of the three folders that the snapshot holds was created, by
    the newest commit that added it, and last changed, by the newest commit that touched it, from one log of main's
    whole history with merges left out. A file that no such commit added, as one that a merge brought in by itself,
    has no entry."""
    if snapshot.commit is None:
        return {}
    created, changed = stamps_of(git.file_log(path(), snapshot.commit, list(KINDS)))
    return {name: (created[name], changed[name]) for name in created if name in snapshot.entries}


def stamps_of(log: Sequence[tuple[str, str, int, str, Sequence[tuple[str, str]]]]) -> tuple[dict[str, Stamp], dict[str, Stamp]]:
    """Rule 93: by path in the three folders, the stamp of the newest commit of the log, given newest first as
    git.file_log gives it, that added the path, and that of the newest that touched it."""
    created: dict[str, Stamp] = {}
    changed: dict[str, Stamp] = {}
    for _, author, when, said, changes in log:
        stamp = stamped(author, when, said)
        for status, name in changes:
            if name.partition("/")[0] in KINDS:
                changed.setdefault(name, stamp)
                if status == "A":
                    created.setdefault(name, stamp)
    return created, changed
