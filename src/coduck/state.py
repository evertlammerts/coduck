"""The state repository, rules 90, 92, 93, 97 and 114: one bare git repository, state.git in the state folder, whose
branch main holds every product, project and issue as a Markdown file, and whose refs under refs/coduck/reviews/ are
the reviews. Where it is, making it at the first write, the repositories and formats it refuses, reading the commit
main points at with the record at the tip of each review ref, writing one commit on main by compare and swap, of one
change or of many, the names writes go under, and the history of each file. The subjects of the commits CoDuck writes
name their action; a commit made by hand may say anything. What the files and the records say is no business of
this module."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from coduck import common, git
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
    the new bytes of each file it writes, and what the write answers beside the version."""

    subject: str
    files: dict[str, bytes]
    result: dict = field(default_factory=dict)


type Change = Callable[[Snapshot], Made | None]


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
        raise Unreadable(f"the state repository {where} is in format {number}; run coduck migrate")


def read() -> Snapshot:
    """Rules 93 and 114: what main holds, read from the commit it points at and never from a worktree, and the review
    refs with the record at each tip, review.json, in one batch. A repository that does not exist reads as an empty
    one and is not made; one CoDuck cannot read as a whole is refused before any file of it is read."""
    where = repository()
    if where is None:
        return Snapshot(None, {}, {})
    commit = main_of(where)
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


def message(subject: str, by: common.Writer, action: str | None = None, over: Mapping[str, object] | None = None) -> str:
    """Rules 92 and 351: the subject, the one line of what the action was made over, then as git trailers the action
    id that names the write, a new one where none is given, the side that wrote, the name a message for the reviewer
    was posted through, and the version of CoDuck; a write for neither side records no side."""
    named = (("Action", action or common.action_id()), ("Role", by.role), ("Through", by.through), ("Coduck", common.package_version()))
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


def write_many(by: common.Writer, changes: Sequence[Change]) -> dict:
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
    each change, with whether it wrote."""
    failure = None
    action = common.action_id()
    for _ in range(common.ATTEMPTS):
        current = read()
        done = applied(current, changes)
        if not done.changed:
            return {"version": None if current.commit is None else version_at(path(), current.commit), "results": done.results}
        if current.commit is None:
            make()
            continue
        commit = committed(current, done, by, action)
        try:
            git.update_ref(path(), MAIN, commit, current.commit)
            common.signal()
            return {"version": action, "results": done.results}
        except git.GitError as error:
            failure = error
        common.pause()
    raise common.Refused(f"could not add a commit to main of the state repository {path()}: {failure}")


@dataclass(frozen=True)
class Applied:
    """What changes made of one snapshot of main, as write_many makes them: the files they write, the subject of their
    commit, the result of each change with whether it wrote, and whether the files hold anything main does not."""

    files: dict[str, bytes]
    subject: str
    results: list[dict]
    changed: bool


def applied(current: Snapshot, changes: Sequence[Change]) -> Applied:
    """Rules 92 and 97: what the changes make of the snapshot, each in its order of the snapshot with the files the
    changes before it wrote, as write_many describes; a change of many things that writes a file main does not hold
    is refused as a fault of its caller."""
    seen = current
    files: dict[str, bytes] = {}
    said: list[str] = []
    results: list[dict] = []
    for change in changes:
        made = change(seen)
        new = [] if made is None or len(changes) == 1 else [name for name in made.files if name not in current.entries]
        if new:
            raise ValueError(f"a change of many things changes files that main holds, and {', '.join(new)} is none of them: a new thing is made by a write of its own")
        written = frozenset() if made is None else frozenset(name for name, data in made.files.items() if seen.files.get(name) != data)
        if made is not None and written:
            said.append(subject_of(made))
            files |= made.files
            seen = Snapshot(current.commit, current.entries, current.files | files, current.folders, earlier=seen.derived, written=written, reviews=current.reviews, records=current.records, version=current.version)
        results.append(({} if made is None else made.result) | {"wrote": bool(written)})
    rest = len(said) - NAMED
    subject = "; ".join(said[:NAMED]) + (f"; and {rest} more" if rest > 0 else "")
    return Applied(files, subject, results, any(current.files.get(name) != data for name, data in files.items()))


def committed(current: Snapshot, done: Applied, by: common.Writer, action: str | None = None) -> str:
    """Rules 92 and 351: the commit of what the changes made of the snapshot, by the writer, named by the action id
    given or a new one, whose parent is the commit the snapshot was read from, which must be one; it sets no ref."""
    if current.commit is None:
        raise ValueError("a commit on main is made on the commit main points at, and there is none yet")
    where = path()
    return git.commit_tree(where, written_tree(where, current.commit, done.files), [current.commit], message(done.subject, by, action), by.name)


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
