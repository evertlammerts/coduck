"""Reviews kept in the state repository, rules 114 to 122: each review is the ref refs/coduck/reviews/NAME there, and
its branch is read in its clone. The place of a review and how a name finds one, opening one with its name, product
and labels, review ref commits, threads and their anchors on lines or on a file as a whole, edits, notes, the
reviewer's drafts, the listing, the state of a review and what is new for the reviewer, and reading a review for the
API and the command."""

from __future__ import annotations

import difflib
import fcntl
import hashlib
import json
import os
import re
import secrets
import tempfile
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path, PurePosixPath

from coduck import assets, common, git, issues
from coduck import state as store

PREFIX = store.REVIEWS
BRANCHES = ("refs/heads/", "refs/remotes/")
LOCAL = "refs/heads/"
CONVERSATION = "conversation"
DESCRIPTION = "PR.md"
KEPT = "kept"
ID = re.compile(r"[0-9a-f]{8}")
FORMAT = issues.REVIEW_FORMAT
# Held in the state folder while open takes an id and creates the review's ref, so that two opens take two ids.
LOCK = "reviews.lock"
MIGRATE = "migrate"
# The states of an open review, rule 50; the ready signal's event and commit are named as its state is, and the mark
# needs input that a message can carry, rule 85, is an event named as its state is.
NEEDS_INPUT = "needs-input"
APPROVED = "approved"
READY = "ready"
VERDICTS = ("approve", "comment")
FIELDS = {
    "thread": {"anchor", "body"},
    "reply": {"thread", "body"},
    "resolve": {"thread"},
    "reopen": {"thread"},
    "apply": {"thread", "message"},
    "edit": {"path", "commit", "text"},
    "withdraw": {"edit"},
    "describe": {"text"},
}
OPTIONAL = {"edit": {"replaces"}}
JS_SPACE = " \t\n\v\f\r\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
FENCE = re.compile(r"(`{3,}|~{3,})(.*)")
RULE = re.compile(r"([*_-])(?:[ \t]*\1){2,}[ \t]*")
MARKER = re.compile(r"(?:[-+*]|(\d{1,9})[.)])(?=[ \t]|$)")
HEADING = re.compile(r"#{1,6}(?=[ \t]|$)")
# A folder name that git reads as .git and keeps no file in: .git or its short name on Windows, in any case, with
# dots and spaces after it, or a colon and anything.
GIT_FOLDER = re.compile(r"(?:\.git|git~1)[. ]*(?::.*)?", re.IGNORECASE | re.ASCII | re.DOTALL)
ORIGIN = "remote.origin.url"
FINISHED_SPAN = {"done": ("doneBase", "doneHead"), "merged": ("mergedBase", "mergedHead"), "closed": ("closedBase", "closedHead")}
NOTE = "note"
NOTE_LENGTH = 10_000
SPEC = "spec"
SPEC_NAME = 64
SPEC_REQUIREMENTS = 50
REQUIREMENT_LENGTH = 200
PYTHON_VERSION = re.compile(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?")
# The actions, and the events in the conversation, of a change of the product and of the labels, rules 118 and 119,
# and the action of a clone recorded anew, rule 120.
PRODUCT = "product"
LABELS = "labels"
REGISTER = "register"
# Commits that change what a review is for, its labels or where its clone is, and nothing of where it stands: no
# write of the reviewer's, no news for anyone, and no write that ends the mark of the ready signal, rules 118 to 120.
FACTS = (PRODUCT, LABELS, REGISTER)
# Commits that are no write of the reviewer's for what is new, rules 46, 51, 56, 73 and 118 to 120. A commit named
# project was written by formats 1 to 7, and no write makes one now.
NO_WRITE = ("project", MIGRATE, NOTE, SPEC, *FACTS)
# Commits that are no news for a waiting caller and nothing new in the page, rules 46, 56, 73 and 118 to 120.
NO_NEWS = (MIGRATE, NOTE, SPEC, *FACTS)
# Commits that do not move the time of a review's last activity, rules 46, 73 and 120.
NO_ACTIVITY = (MIGRATE, SPEC, REGISTER)
# The actions whose message can carry the mark needs input, rule 85.
MARKABLE = ("thread", "reply")
MESSAGES = ("thread", "reply", "comment", "reopen", "post")
UPDATES = ("describe", "base")

LANGUAGES = {
    ".md": "markdown",
    ".markdown": "markdown",
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".ts": "typescript",
    ".json": "json",
    ".css": "css",
    ".html": "xml",
    ".xml": "xml",
    ".svg": "xml",
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".kt": "kotlin",
    ".rb": "ruby",
    ".lua": "lua",
    ".r": "r",
    ".sql": "sql",
    ".toml": "ini",
    ".ini": "ini",
    ".cfg": "ini",
    ".yml": "yaml",
    ".yaml": "yaml",
}


def drafts_file(opening: str) -> Path:
    """The reviewer's drafts on the review whose ref starts with the commit opening, which no later write changes."""
    return common.state_dir() / "drafts" / f"{opening}.json"


def ref(name: str) -> str:
    """Rule 114: the ref of the review of the name in the state repository."""
    return f"{PREFIX}{name}"


@dataclass(frozen=True)
class Place:
    """Where one review is kept and where its code is, rules 111 and 120: the git directory that holds its ref, the
    store, the ref, the words a message names it by, and the git directory of its clone, which holds its branch and
    base, None when git reads no repository at the path its record names. Every read and write of the ref, its
    commits, trees and blobs goes to the store, and every read of the branch, the base and the code to the clone."""

    store: Path
    ref: str
    shown: str
    clone: Path | None


def catalog_of(cat: issues.Catalog | None) -> issues.Catalog:
    """The catalog given, or else the one of what the state repository holds now, without stamps."""
    return issues.catalog(store.read(), stamps=False) if cat is None else cat


def tips() -> dict[str, str]:
    """Rule 114: the tip of every review ref of the state repository, by the rest of its name, whether or not that is
    a name; none before the state repository exists."""
    where = store.repository()
    return {} if where is None else store.reviews_of(where)


def records_of(where: Path, held: Mapping[str, str]) -> dict[str, dict | str]:
    """Rules 115 and 117: the record of each review ref given by the rest of its name with its tip, read in one batch,
    or why the ref is no review this version reads."""
    found = git.read_blobs(where, [f"{tip}:review.json" for tip in held.values()])
    return {name: issues.review_record(name, data) for name, data in zip(held, found, strict=True)}


def clone_at(record: dict) -> Path | None:
    """Rule 120: the clone a review's record names, or None when git reads no repository at its path."""
    path = Path(record["clone"])
    return path if git.is_repository(path) else None


def place_of(name: str) -> Place:
    """Rules 114 and 120: the place of the review named in full, in the state repository, with the clone its record
    names, None where that is missing. Refused when there is no such review, and, as load refuses it, when this
    version does not read it."""
    where = store.repository()
    tip = None if where is None or issues.NAME.fullmatch(name) is None else git.ref_commit(where, ref(name))
    if where is None or tip is None:
        raise common.NotFound(f"there is no review {name}")
    found = records_of(where, {name: tip})[name]
    if isinstance(found, str):
        raise common.Refused(f"review {name} {found}")
    return Place(where, ref(name), f"review {name}", clone_at(found))


def found(given: str, cat: issues.Catalog | None = None) -> Place:
    """Rule 116: the place of the review a name given on the command line names: in full, else the one review whose
    id it is, else the one whose words it is, among the review refs whose names follow the rule, as issues.lookup
    finds them. Several at one step are refused with their names, and nothing named is refused in words that say how
    a review is named, so that an address of a version before 1.0.0, as REPO/N, names nothing and says so."""
    return place_of(issues.lookup(catalog_of(cat), "review", given))


def remotes_of(clone: Path) -> list[tuple[str, str]]:
    """The remotes of the clone, its shared git directory, as their names and URLs, in the order its configuration
    gives them, every URL of a remote that has several."""
    keys = {f"remote.{name}.url": name for name in git.remotes(clone)}
    return [(keys[key], url) for key, url in git.configured(list(keys), git_dir=clone)] if keys else []


def product_found(clone: Path, cat: issues.Catalog | None = None) -> tuple[str, dict]:
    """Rule 118: the product whose origin fits a remote of the clone, with that remote and its URL, as the record keeps
    them in found, the first in the order of the clone's remotes where it fits several; refused when no product fits
    and when several do, so that the opener names the product."""
    fits = issues.products_for(catalog_of(cat), remotes_of(clone))
    products = issues.unique(product for product, _, _ in fits)
    if not products:
        raise common.Refused("no product has an origin that is a remote of this clone; name the product with -p")
    if len(products) > 1:
        raise common.Refused(f"{issues.joined(products)} {'both' if len(products) == 2 else 'all'} have an origin that is a remote of this clone; name the product with -p")
    product, remote, url = fits[0]
    return product, {"remote": remote, "url": url}


def open_in(records: Mapping[str, dict | str], branch: str, clone: Path) -> list[str]:
    """Rule 116: the names of the open reviews of the branch in the clone, its shared git directory, among the
    records."""
    return [name for name, record in records.items() if isinstance(record, dict) and record["state"] == "open" and record["branch"] == branch and record["clone"] == str(clone)]


def checked_out(cwd: Path) -> str:
    """The branch checked out in cwd, refused when HEAD is detached."""
    branch = git.current_branch(cwd)
    if branch is None:
        raise common.Refused("HEAD is detached; name a review with -r REVIEW")
    return branch


def here(cwd: Path, before: Sequence[str]) -> Place:
    """Rule 116: the open review of the branch checked out in cwd in the clone cwd is in, refused when HEAD is detached
    or there is none; so two clones of one repository each have their own. Where the clone still keeps a review of the
    branch as versions before 1.0.0 kept one, numbered under one of the prefixes before, which the migration names, the
    refusal names its ref and says to migrate it."""
    branch = checked_out(cwd)
    clone = git.common_dir(cwd)
    fits = open_in(records_of(store.path(), tips()), branch, clone)
    if not fits:
        kept = kept_before(clone, branch, before)
        raise common.Refused(f"branch {branch} has no open review in this clone" + ("" if kept is None else f", which still keeps {kept} from before 1.0.0; run coduck migrate"))
    return place_of(fits[0])


def kept_before(clone: Path, branch: str, before: Sequence[str]) -> str | None:
    """The first ref PREFIX N of the clone, by the order of the prefixes given and then by number, whose review.json,
    in whatever format, names the branch; None when there is none."""
    found = git.refs(clone, *before) if before else {}
    numbered = sorted((at, int(number), ref, tip) for ref, tip in found.items() for at, prefix in enumerate(before) if (number := ref.removeprefix(prefix)) != ref and number.isascii() and number.isdigit())
    records = git.read_blobs(clone, [f"{tip}:review.json" for *_, tip in numbered])
    return next((ref for (_, _, ref, _), data in zip(numbered, records, strict=True) if (record := issues.record_object(data)) is not None and record.get("branch") == branch), None)


def moved(cwd: Path) -> Place:
    """Rule 120: the open review of the branch checked out in cwd whose clone is missing from the path its record
    names, as after its folder moved, refused when HEAD is detached, when there is none, and when there are several,
    which a name must tell apart."""
    branch = checked_out(cwd)
    records = records_of(store.path(), tips())
    fits = [name for name, record in records.items() if isinstance(record, dict) and record["state"] == "open" and record["branch"] == branch and clone_at(record) is None]
    if not fits:
        raise common.Refused(f"branch {branch} has no open review whose clone is missing")
    if len(fits) > 1:
        raise common.Refused(f"branch {branch} has open reviews whose clones are missing: {issues.joined(fits)}; name the review with -r")
    return place_of(fits[0])


def record_of(place: Place, data: bytes) -> dict:
    """The review's review.json, refused with a reason that names the review when it is no JSON object."""
    record = issues.record_object(data)
    if record is None:
        raise common.Refused(f"{place.shown} {issues.NO_OBJECT}")
    return record


def format_in(place: Place, record: dict) -> int:
    """The format the review's record states, format 1 when it states none, as everything written before reviews
    recorded their format; refused when what it states is no format."""
    found = issues.stated_format(record)
    if found is None:
        raise common.Refused(f"{place.shown} {issues.format_problem(record)}")
    return found


def readable(place: Place, record: dict) -> dict:
    """The record, refused when it is in another format than this version reads, rules 46 and 117."""
    why = issues.format_problem(record)
    if why is not None:
        raise common.Refused(f"{place.shown} {why}")
    return record


def thread_file(tid: str) -> str:
    return f"threads/{tid}.jsonl"


def parse_events(data: bytes | None) -> list[dict]:
    return [json.loads(line) for line in (data or b"").decode().split("\n") if line.strip()]


def ids_under(files: Mapping[str, object], folder: str, suffix: str) -> set[str]:
    return {path.removeprefix(folder).removesuffix(suffix) for path in files if path.startswith(folder) and path.endswith(suffix)}


@dataclass(frozen=True)
class Snapshot:
    """One commit of a review ref and the files of its tree."""

    commit: str
    blobs: dict[str, str]
    files: dict[str, bytes]

    @property
    def review(self) -> dict:
        return json.loads(self.files["review.json"])

    @property
    def description(self) -> str:
        return self.files[DESCRIPTION].decode()

    def threads(self) -> dict[str, list[dict]]:
        return {tid: parse_events(self.files[thread_file(tid)]) for tid in sorted(ids_under(self.files, "threads/", ".jsonl"))}

    def edits(self) -> list[dict]:
        """Every edit, its record and its patch, in the order they were made. An edit recorded before edits could
        add or remove a file changes one, and one recorded before edits were numbered comes first."""
        found = [
            {"id": eid, "change": "edit", "seq": 0, **json.loads(self.files[f"edits/{eid}.json"]), "patch": self.files.get(f"edits/{eid}.patch", b"").decode(errors="replace")}
            for eid in sorted(ids_under(self.files, "edits/", ".json"))
        ]
        return sorted(found, key=lambda edit: edit["seq"])


def note_file(nid: str) -> str:
    return f"notes/{nid}.json"


def record_in(place: Place, data: bytes | None, what: str) -> dict:
    """A record of the review kept in a file of its own, named by what, refused with a reason that names both when
    the review has no such file or holds one that is no JSON object."""
    if data is None:
        raise common.NotFound(f"the review has no {what}")
    try:
        record = json.loads(data)
    except ValueError:
        record = None
    if not isinstance(record, dict):
        raise common.Refused(f"{place.shown} holds a {what} that is no JSON object")
    return record


def note_record(place: Place, files: Mapping[str, bytes], nid: str) -> dict:
    """Note nid of the review, rule 56."""
    return record_in(place, files.get(note_file(nid)), f"note {nid}")


def notes_of(place: Place, files: Mapping[str, bytes]) -> list[dict]:
    """The notes among the review's files, each with its id, in the order they were added, so that a changed note
    keeps its place: rule 56."""
    found = [{"id": nid} | note_record(place, files, nid) for nid in sorted(ids_under(files, "notes/", ".json"))]
    return sorted(found, key=lambda note: note["seq"])


def spec_file(sid: str) -> str:
    return f"specs/{sid}.json"


def spec_record(place: Place, files: Mapping[str, bytes], sid: str) -> dict:
    """Run specification sid of the review, rule 73."""
    return record_in(place, files.get(spec_file(sid)), f"run specification {sid}")


def specs_of(place: Place, files: Mapping[str, bytes]) -> list[dict]:
    """The run specifications among the review's files, each with its id, in the order they were made, rule 73."""
    found = [{"id": sid} | spec_record(place, files, sid) for sid in sorted(ids_under(files, "specs/", ".json"))]
    return sorted(found, key=lambda spec: spec["seq"])


def newest_note(notes: list[dict]) -> dict | None:
    """The note added or changed last, the one added later of two in one second."""
    return max(notes, key=lambda note: (note.get("changedAt", note["at"]), note["seq"]), default=None)


def snapshot(git_dir: Path, commit: str) -> Snapshot:
    blobs = git.list_tree(git_dir, commit)
    contents = git.read_blobs(git_dir, list(blobs.values()))
    return Snapshot(commit, blobs, {path: data for path, data in zip(blobs, contents, strict=True) if data is not None})


def head_of(place: Place) -> str:
    """The newest commit of the review's ref, its version."""
    commit = git.ref_commit(place.store, place.ref)
    if commit is None:
        raise common.NotFound(f"there is no {place.shown}")
    return commit


def tip_of(place: Place) -> Snapshot:
    """The review's newest commit in whatever format it is in, for a migration."""
    return snapshot(place.store, head_of(place))


def load(place: Place) -> Snapshot:
    """The review's newest commit, refused when the review is in another format than this version reads."""
    current = tip_of(place)
    readable(place, record_of(place, current.files.get("review.json", b"")))
    return current


def dump(record: dict) -> bytes:
    return (json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode()


def commit_change(place: Place, parent: Snapshot | None, changes: Mapping[str, bytes | None], action: str, by: common.Writer) -> str:
    """A review ref commit of the changes on top of parent, a file's new content or None for a file that goes,
    authored by the writer's screen name, whose message names the action on its first line, the only line a reader
    takes, and as git trailers the branch head and merge base that the review it records compares now, each left out
    when there is no such commit, so that every action says which code it covered; then the side that wrote it, the
    name it was posted through when a command wrote it for the reviewer, and the version of CoDuck that wrote it, for
    a reader of the history. Its objects are written in the store and its span is read in the clone, rule 111, which
    gives none while the clone is missing, rule 120."""
    blobs = dict(parent.blobs) if parent else {}
    files = dict(parent.files) if parent else {}
    for path, data in changes.items():
        if data is None:
            blobs.pop(path, None)
            files.pop(path, None)
        else:
            blobs[path] = git.hash_blob(place.store, data)
            files[path] = data
    between = span(place.clone, json.loads(files["review.json"]))
    named = (("Head", between.head), ("Merge-Base", between.start), ("Role", by.role), ("Through", by.through), ("Coduck", common.package_version()))
    trailers = "".join(f"{name}: {value}\n" for name, value in named if value)
    message = f"{action} by {by.name}\n" + (f"\n{trailers}" if trailers else "")
    return git.commit_tree(place.store, git.write_tree(place.store, blobs), [parent.commit] if parent else [], message, by.name)


def update(place: Place, by: common.Writer, action: str, change: Callable[[Snapshot], Mapping[str, bytes | None]], read: Callable[[Place], Snapshot] = load) -> str:
    """Adds one commit to the review's ref, made by change from the ref's newest commit as read gives it, and makes
    it again from the new newest commit whenever another writer moved the ref first; a change of nothing adds no
    commit."""

    def make() -> tuple[str | None, str]:
        current = read(place)
        changes = change(current)
        return current.commit, commit_change(place, current, changes, action, by) if changes else current.commit

    return swapped(place.store, place.ref, make)


def swapped(git_dir: Path, name: str, make: Callable[[], tuple[str | None, str]]) -> str:
    """Sets the ref of the full name to the commit that make builds, on the condition that the ref still holds what
    make built it on, and has make build it again whenever another writer moved the ref first. make answers what the
    ref held when it read it, None for no ref, and the commit to set, or what the ref held for a change of nothing,
    which writes nothing. Answers what the ref holds after."""
    failure = None
    for _ in range(common.ATTEMPTS):
        old, new = make()
        if new == old:
            return new
        try:
            git.update_ref(git_dir, name, new, old)
            return new
        except git.GitError as error:
            failure = error
        common.pause()
    raise common.Refused(f"could not update {name}: {failure}")


def title_of(description: str) -> str:
    lines = [line for line in description.split("\n") if line.strip()]
    title = re.sub(r"^#+", "", lines[0].strip()).strip() if lines else ""
    if not title:
        raise common.Malformed("the description has no first line to take the title from")
    return title


def short_ref(ref: str) -> str:
    """A base as the page and the command show it: its full name without refs/heads/ or refs/remotes/."""
    return next((ref.removeprefix(prefix) for prefix in BRANCHES if ref.startswith(prefix)), ref)


def branch_ref(git_dir: Path, name: str) -> str | None:
    """The full name of the local or remote tracking branch that a short or full name names, or None.

    A short name is looked up as git looks one up, as a local branch before a remote tracking branch; a symbolic ref
    names the branch it points at, so that origin's HEAD names the branch it is, as a base must.
    """
    for ref in [name] if name.startswith(BRANCHES) else [prefix + name for prefix in BRANCHES]:
        found = git.symbolic_target(git_dir, ref) or ref
        if found.startswith(BRANCHES) and git.ref_commit(git_dir, found) is not None:
            return found
    return None


def base_of(git_dir: Path, name: str | None) -> str:
    """The base a review is opened against: the branch named, or else origin's HEAD, main or master, rule 15."""
    if name is not None:
        found = branch_ref(git_dir, name)
        if found is None:
            raise common.Refused(f"there is no local or remote tracking branch {name} to review against")
        return found
    for default in ("refs/remotes/origin/HEAD", "main", "master"):
        found = branch_ref(git_dir, default)
        if found is not None:
            return found
    raise common.Refused("origin has no HEAD and there is no main or master branch; name the base with -b")


def open_review(
    clone: Path,
    branch: str,
    base: str,
    description: str,
    by: common.Writer,
    product: str,
    labels: Sequence[str] = (),
    found: Mapping[str, str] | None = None,
    holders: Sequence[tuple[str, str]] = (),
) -> str:
    """Rules 114, 115, 118, 119 and 121: opens a review of the local branch of the clone, its shared git directory,
    against the base, a full ref name, for the product of the state repository named in full, with the labels given,
    and, where the product was found from a remote of the clone, that remote and its URL, which the record keeps
    without credentials, as it keeps the URL of the clone's remote origin when it has one. The review is the ref of its
    name in the state repository, which is made when it does not exist yet. The name is the next id among the review
    refs and the words of the title, taken under the lock in the state folder, and the ref is created on the condition
    that it does not exist, so that two opens at once take two ids; a second open review of the branch in the same
    clone is refused. Each holder, a project or an issue named in full, names the review at the end of its reviews, in
    one commit on main that the same transaction sets as it creates the ref, made again from the new main when another
    writer moved it first. Answers the name."""
    if base == LOCAL + branch:
        raise common.Refused(f"branch {branch} cannot be reviewed against itself")
    if git.ref_commit(clone, LOCAL + branch) is None:
        raise common.Refused(f"branch {branch} has no commits")
    title = title_of(description)
    urls = [value for _, value in git.configured([ORIGIN], git_dir=clone)]
    kept = issues.unique(map(issues.label_value, labels))
    fields: dict[str, object] = {"product": issues.name_value(product)} | ({"labels": kept} if kept else {}) | {"clone": str(clone)}
    fields |= ({"origin": issues.without_secrets(urls[0])} if urls else {}) | ({} if found is None else {"found": {"remote": found["remote"], "url": issues.without_secrets(found["url"])}})
    where = store.make()
    failure = None
    with held_lock():
        for _ in range(common.ATTEMPTS):
            current = store.read()
            issues.found_thing(issues.change_catalog(current), "product", product)
            records = {name: issues.review_record(name, current.records.get(name)) for name in current.reviews}
            taken = open_in(records, branch, clone)
            if taken:
                raise common.Refused(f"branch {branch} has an open review in this clone already: review {taken[0]}")
            name = issues.name_for(issues.next_id(current.reviews), title)
            record = {"format": FORMAT, "reviewers": [], **fields, "branch": branch, "base": base, "title": title, "author": by.name, "opened": common.now(), "state": "open"}
            place = Place(where, ref(name), f"review {name}", clone)
            # The name is used once in the store, so the opening commit is unique there, as the drafts and the page's
            # marks are keyed by it.
            commit = commit_change(place, None, {"review.json": dump(record), DESCRIPTION: description.encode()}, f"open review {name}", by)
            lines = [f"create {place.ref} {commit}"]
            if holders:
                # The holders' change reads the review as the transaction leaves it, so that it names a review here.
                after = replace(current, reviews=current.reviews | {name: commit}, records=current.records | {name: dump(record)}, derived={})
                done = store.applied(after, [issues.add_items_change(kind, holder, "reviews", [name]) for kind, holder in holders])
                if done.changed:
                    lines.append(f"update {store.MAIN} {store.committed(after, done, by)} {current.commit}")
            try:
                git.transaction(where, lines)
                return name
            except git.GitError as error:
                failure = error
            common.pause()
    raise common.Refused(f"could not create a review ref: {failure}")


@contextmanager
def held_lock() -> Generator[None]:
    """The lock that open holds while it takes an id and creates the review's ref, rule 114."""
    lock = common.state_dir() / LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        yield


@dataclass(frozen=True)
class Span:
    """What a review compares: the merge base of its branch and its base, and the branch head.

    Either is None when its branch is gone, and so is the merge base when the two share no history.
    """

    start: str | None
    head: str | None


def recorded(record: dict) -> tuple[str | None, str | None] | None:
    """The merge base and head a finished review recorded when it finished, each None when there was no such commit,
    or None for an open review, which reads them from its branches."""
    fields = FINISHED_SPAN.get(record["state"])
    return None if fields is None else (record[fields[0]], record[fields[1]])


def live_span(git_dir: Path, record: dict) -> Span:
    """The span the review's branch and base give now."""
    head = git.ref_commit(git_dir, LOCAL + record["branch"])
    base = git.ref_commit(git_dir, record["base"])
    return Span(git.merge_base(git_dir, base, head) if head and base else None, head)


def span(git_dir: Path | None, record: dict) -> Span:
    """The span of an open review read from its branches now, and of a finished one as it was when it finished, so
    that a done, merged or closed review keeps showing its changes when its branch moves on or is deleted. While the
    clone is missing, git_dir None, an open review reads as one whose branch is gone, and a finished one keeps the
    span it recorded, unchecked, rule 120."""
    kept = recorded(record)
    if kept is None:
        return Span(None, None) if git_dir is None else live_span(git_dir, record)
    start, head = (sha if sha is not None and (git_dir is None or git.object_type(git_dir, sha) == "commit") else None for sha in kept)
    return Span(start if head else None, head)


def event(kind: str, by: common.Writer, **fields: object) -> dict:
    through = {} if by.through is None else {"through": by.through}
    return {"type": kind, "author": by.name, "role": by.role, **through, "at": common.now(), **fields}


def side_of(author: str, role: str | None, reviewers: list[str]) -> str:
    """The side of a write: the one it recorded, or, for one written before writes recorded their side, the
    reviewer's when its author is among the names the review keeps for the reviewer, rule 46."""
    if role is not None:
        return role
    return common.REVIEWER if author in reviewers else common.AGENT


def event_side(item: dict, reviewers: list[str]) -> str:
    return side_of(item["author"], item.get("role"), reviewers)


def appended(files: Mapping[str, bytes], tid: str, *events: dict) -> dict[str, bytes]:
    """The thread's file with the events added at its end; a thread file only grows."""
    path = thread_file(tid)
    return {path: files.get(path, b"") + b"".join(json.dumps(e, ensure_ascii=False).encode() + b"\n" for e in events)}


def thread_state(events: list[dict]) -> str:
    state = "open"
    for item in events:
        if item["type"] in ("resolve", "reopen"):
            state = "resolved" if item["type"] == "resolve" else "open"
    return state


def anchor_of_thread(events: list[dict]) -> dict | None:
    """The anchor a thread was opened on, or None for the conversation and for a comment on a whole issue or project."""
    return events[0].get("anchor") if events and events[0]["type"] == "open" else None


def fresh_id(taken: set[str]) -> str:
    while (found := secrets.token_hex(4)) in taken:
        pass
    return found


def text_lines(data: bytes) -> list[str]:
    """The lines of a text, as the page numbers them: a final newline ends the last line and starts none."""
    lines = data.decode(errors="replace").split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def range_end(start: int, count: int) -> int:
    """The line after a hunk's range on one side; an empty range names the line it follows."""
    return start + count if count else start + 1


def kept(hunks: list[dict], line: int) -> int | None:
    """Where an old side line of a diff sits on its new side, or None when the diff removes it.

    A line inside a hunk is kept only when its row is a context row, however much context the hunk carries; a line
    outside every hunk is kept, and moves as far as the end of the last hunk before it moved.
    """
    shift = 0
    for hunk in hunks:
        rows = [row for row in hunk["lines"] if row.get("oldNo") == line]
        if rows:
            return rows[0].get("newNo")
        old_end = range_end(hunk["oldStart"], hunk["oldLines"])
        if old_end > line:
            break
        shift = range_end(hunk["newStart"], hunk["newLines"]) - old_end
    return line + shift


def follow(hunks: list[dict], start: int, end: int) -> dict | None:
    """Where the old side lines start to end of a diff sit on its new side, or None when the diff removes any of
    them or inserts a line between two of them."""
    found = [kept(hunks, line) for line in range(start, end + 1)]
    places = [place for place in found if place is not None]
    if len(places) < len(found) or any(after != before + 1 for before, after in pairwise(places)):
        return None
    return {"startLine": places[0], "endLine": places[-1]}


def placed(hunks: list[dict], start: int, end: int) -> dict:
    """Where a diff puts the old side lines start to end on its new side, from where it puts the first to where it
    puts the last, rule 49.

    A line sits between the new places of the nearest kept lines before and after it: a kept line at its own place,
    a replaced line on the new lines between them, the first of them for the first line and the last for the last,
    and a deleted line, with no new line between them, at the line before, or at line 1 when none is before.
    """
    # kept reads the rows of every hunk up to the line, so a long run of removed lines is stepped over with this set.
    gone = {row["oldNo"] for hunk in hunks for row in hunk["lines"] if row["type"] == "-"}

    def kept_near(line: int, step: int) -> int:
        while line in gone or (found := kept(hunks, line)) is None:
            line += step
        return found

    def put(line: int, last: bool) -> int:
        before, after = kept_near(line, -1), kept_near(line, 1)
        if after - before > 1:
            return after - 1 if last else before + 1
        return max(before, 1)

    return {"startLine": put(start, False), "endLine": put(end, True)}


def removed(hunks: list[dict], start: int, end: int) -> bool:
    """Whether a diff removes every one of the old side lines start to end."""
    return all(kept(hunks, line) is None for line in range(start, end + 1))


def is_whole(anchor: dict) -> bool:
    """Whether an anchor is on a file as a whole, rule 122: a path and a side with no lines."""
    return "path" in anchor and "startLine" not in anchor


class Positions:
    """The current positions of anchors in one review read at one span, with each diff they need run once. A thread
    on a file follows its lines, or its path when it is on the file as a whole, in the review's clone, and a thread on
    the description its lines in its store, rule 111; with the clone missing, every thread on a file is outdated, rule
    120."""

    def __init__(self, place: Place, review_commit: str, between: Span) -> None:
        self.store = place.store
        self.clone = place.clone
        self.review_commit = review_commit
        self.between = between
        self.diffs: dict[tuple[Path, str, str, str], list[dict]] = {}
        self.known: dict[tuple[Path, str], bool] = {}
        self.filled: dict[tuple[Path, str, str], bool] = {}
        self.kinds: dict[tuple[str, str], str | None] = {}

    def hunks(self, repo: Path, old: str, new: str, path: str) -> list[dict]:
        key = (repo, old, new, path)
        if key not in self.diffs:
            self.diffs[key] = parse_hunks(git.patch(repo, old, new, path, context=0))
        return self.diffs[key]

    def exists(self, repo: Path, commit: str) -> bool:
        if (repo, commit) not in self.known:
            self.known[repo, commit] = git.object_type(repo, commit) == "commit"
        return self.known[repo, commit]

    def has_lines(self, repo: Path, commit: str, path: str) -> bool:
        """Whether the commit holds a plain file at the path with at least one line."""
        key = (repo, commit, path)
        if key not in self.filled:
            found = git.files_at(repo, commit, [path])[path]
            self.filled[key] = isinstance(found, bytes) and found != b""
        return self.filled[key]

    def kind_at(self, commit: str, path: str) -> str | None:
        """The type of the object at the path of a commit of the clone, tree for a folder, or None where it holds
        nothing there, the clone is missing or the commit is not in it."""
        if (commit, path) not in self.kinds:
            entry = None if self.clone is None or not self.exists(self.clone, commit) else git.tree_entry(self.clone, commit, path)
            self.kinds[commit, path] = None if entry is None else entry[1]
        return self.kinds[commit, path]

    def target(self, anchor: dict) -> tuple[Path, str, str] | None:
        """What a thread on the new side follows its lines into, and the repository that holds it: its file at the
        branch head, in the clone, or the description at the review ref's newest commit, in the store; None for a file
        while there is no head, as when the branch or the clone is gone."""
        if "path" not in anchor:
            return self.store, DESCRIPTION, self.review_commit
        if self.clone is None or self.between.head is None:
            return None
        return self.clone, anchor["path"], self.between.head

    def of(self, anchor: dict) -> dict | None:
        """The anchor's lines at the head, {} for a thread on a file as a whole that is current, or None when the
        thread is outdated.

        A thread on the new side follows its lines by the diff from the commit it was written on to the head (the
        review ref's newest commit for the description), whether or not that commit is an ancestor of the head, as
        after a rebase, and goes outdated once that commit is gone from its repository. A thread on removed lines stays
        put while the merge base is the commit it was written against and the diff still removes its lines. A thread
        on a file as a whole follows its path, rule 122: on the new side it is current while the head holds an entry
        at its path that is no folder, whatever the file became; on the old side while the merge base is its commit
        and the head holds nothing at its path. So a rebase outdates none of them, and a rename does.
        """
        if is_whole(anchor):
            if self.between.head is None:
                return None
            held = self.kind_at(self.between.head, anchor["path"])
            current = held not in (None, "tree") if anchor["side"] == "new" else held is None and self.between.start == anchor["commit"]
            return {} if current else None
        start, end, commit = anchor["startLine"], anchor["endLine"], anchor["commit"]
        if anchor["side"] == "old":
            if self.clone is None or self.between.start != commit or self.between.head is None:
                return None
            hunks = self.hunks(self.clone, commit, self.between.head, anchor["path"])
            return {"startLine": start, "endLine": end} if removed(hunks, start, end) else None
        found = self.target(anchor)
        if found is None or not self.exists(found[0], commit):
            return None
        repo, path, head = found
        return follow(self.hunks(repo, commit, head, path), start, end)

    def place(self, anchor: dict, position: dict | None) -> dict | None:
        """Where the anchor's lines sit at the head, given their position there, rule 49: the position while the
        thread is current, and for an outdated thread on the new side where the same diff puts them, while the commit
        it was written on is in its repository and its file is a plain file with a line both there and at the head. An
        outdated thread on removed lines has no place, and a thread on a file as a whole never has one, rule 122.
        """
        if is_whole(anchor):
            return None
        if position is not None or anchor["side"] == "old":
            return position
        found = self.target(anchor)
        commit = anchor["commit"]
        if found is None:
            return None
        repo, path, head = found
        if not self.exists(repo, commit) or not self.has_lines(repo, commit, path) or not self.has_lines(repo, head, path):
            return None
        return placed(self.hunks(repo, commit, head, path), anchor["startLine"], anchor["endLine"])

    def where(self, anchor: dict) -> dict:
        """The anchor's position and its place at the head, as a thread, a drafted thread and a comment still being
        written all have them: rules 3, 49, 62 and 122."""
        position = self.of(anchor)
        return {"position": position, "place": self.place(anchor, position)}


def anchored_lines(place: Place, review_commit: str, anchor: dict, outside: Callable[[int], str] | None = None) -> list[str]:
    """A copy of the lines an anchor names, which must be lines of the text it was written on: a file of the clone, or
    the description of a commit of the review's ref in the store, rule 111. A thread on a file as a whole names no
    lines, rule 122, and a file of a clone that is missing has none, rule 120. Lines past its end are refused in the
    words that outside gives from the number of lines the text has, or else in a review's words."""
    if is_whole(anchor):
        return []
    if "path" in anchor:
        repo = place.clone
        known = repo is not None and git.object_type(repo, anchor["commit"]) == "commit"
        name, where = f"{anchor['commit']}:{anchor['path']}", f"{anchor['path']} at {anchor['commit']}"
    else:
        repo = place.store
        known = git.is_ancestor(repo, anchor["commit"], review_commit)
        name, where = f"{anchor['commit']}:{DESCRIPTION}", f"the description at {anchor['commit']}"
    (data,) = git.read_blobs(repo, [name]) if known and repo is not None else [None]
    lines = text_lines(data) if data is not None else []
    if anchor["endLine"] > len(lines):
        raise common.Malformed(f"the anchor names lines {anchor['startLine']} to {anchor['endLine']}, which {where} does not have" if outside is None else outside(len(lines)))
    return lines[anchor["startLine"] - 1 : anchor["endLine"]]


def code_of(place: Place, record: dict) -> Path:
    """Rule 120: the clone of the review, for what needs its code, refused while it is missing from the path its
    record names, in words that say how to record where it is now."""
    if place.clone is None:
        raise common.Refused(f"the clone of {place.shown} is missing from {record['clone']}; run coduck register in the clone where it is now")
    return place.clone


def agent_anchor(place: Place, record: dict, where: str, old: bool) -> dict:
    """Rules 120 and 122: the anchor of an agent's PATH:N or PATH:N-M, on those lines of a file, or of PATH alone, on
    the file as a whole, on the branch head or, when old, on the merge base. A PATH whose part after its last colon is
    digits, or digits, a hyphen and digits, is a path with lines. Refused while the clone is missing."""
    path, colon, numbers_text = where.rpartition(":")
    first, dash, last = numbers_text.partition("-")
    lined = bool(colon and path) and all(n.isascii() and n.isdigit() for n in ([first, last] if dash else [first]))
    between = span(code_of(place, record), record)
    commit = between.start if old else between.head
    if commit is None:
        raise common.Refused(f"the review has no {'merge base' if old else 'branch head'} to comment on")
    side = "old" if old else "new"
    if not lined:
        return {"path": where, "side": side, "commit": commit}
    return {"path": path, "side": side, "startLine": int(first), "endLine": int(last or first), "commit": commit}


def is_unicode(value: str) -> bool:
    """Whether the text can be written as UTF-8, which a lone surrogate cannot."""
    try:
        value.encode()
    except UnicodeEncodeError:
        return False
    return True


def text_of(value: object, name: str) -> str:
    if not isinstance(value, str):
        raise common.Malformed(f"{name} must be a string")
    if not is_unicode(value):
        raise common.Malformed(f"{name} is not valid Unicode")
    return value


def body_of(value: object, empty: str = "the message is empty") -> str:
    """The text of a message, refused in the words of empty when it holds nothing but space."""
    body = text_of(value, "body")
    if not body.strip():
        raise common.Malformed(empty)
    return body


def path_of(value: object) -> str:
    path = text_of(value, "path")
    if "\0" in path or any(part in ("", ".", "..") for part in path.split("/")):
        raise common.Malformed(f"not a path of a file in the repo: {path!r}")
    return path


def commit_of(value: object) -> str:
    if not isinstance(value, str) or not common.COMMIT.fullmatch(value):
        raise common.Malformed("commit must name a commit by its full id")
    return value


def thread_of(value: object) -> str:
    if not isinstance(value, str) or not (ID.fullmatch(value) or value == CONVERSATION):
        raise common.Malformed(f"not a thread id: {value!r}")
    return value


def index_of(value: object) -> int:
    if type(value) is not int or value < 0:
        raise common.Malformed("message is the index of a message among the thread's messages, counted from 0")
    return value


def edit_of(value: object) -> str:
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise common.Malformed(f"not an edit id: {value!r}")
    return value


def anchor_of(value: object) -> dict:
    """The anchor a request or a draft names, in one of its three forms, rule 122: lines of a file, with path, side,
    startLine, endLine and commit; lines of the description, the same without path; or a file as a whole, with path,
    side and commit alone."""
    keys = {"side", "startLine", "endLine", "commit"}
    whole = {"path", "side", "commit"}
    if not isinstance(value, dict) or not (set(value) == whole or keys <= set(value) <= keys | {"path"}):
        raise common.Malformed("an anchor takes side, startLine, endLine and commit, and path on a file, or path, side and commit alone on a file as a whole")
    if set(value) == whole:
        if value["side"] not in ("new", "old"):
            raise common.Malformed("an anchor's side is new or old")
        return {"path": path_of(value["path"]), "side": value["side"], "commit": commit_of(value["commit"])}
    start, end, side = value["startLine"], value["endLine"], value["side"]
    if side not in ("new", "old") or not all(type(n) is int and n >= 1 for n in (start, end)) or start > end:
        raise common.Malformed("an anchor's side is new or old, and its lines run from startLine to endLine, counted from 1")
    if "path" not in value and side != "new":
        raise common.Malformed("a thread on the description sits on its new text")
    on = {"path": path_of(value["path"])} if "path" in value else {}
    return on | {"side": side, "startLine": start, "endLine": end, "commit": commit_of(value["commit"])}


def pulled_under(files: Mapping[str, bytes], eid: str) -> str | None:
    """The edit that pull took in among an edit and the edits that replaced it in turn, None when there is none: a
    text built on the edit holds a change that is in the worktree by then."""
    seen: set[str] = set()
    at: str | None = eid
    while at and at not in seen and f"edits/{at}.json" in files:
        seen.add(at)
        record = edit_record(files, at)
        if record["state"] == "taken":
            return at
        at = record.get("replacedBy")
    return None


def commit_over_pulled(git_dir: Path, current: Snapshot, files: Mapping[str, bytes], action: dict, pulled: Mapping[str, str]) -> str:
    """The commit an edit is made on when its text was built on an edit that pull took in meanwhile: the branch
    head, once the head holds the file as that edit left it, so that the new edit is the change from there, as
    the reviewer saw it. Made on its own commit it would say something else at the next pull. Until the head holds
    it, and when the file is something else by now, the edit is refused: rule 23. pulled maps each edit the action
    replaces to the pulled edit under it."""
    path = action["path"]
    head = span(git_dir, current.review).head
    if head is None:
        raise common.Refused(f"the branch of this review is gone, so {path} takes no edit")
    at_head = git.files_at(git_dir, head, [path])[path]
    for replaced, taken in pulled.items():
        left = None if edit_record(files, taken).get("change") == "remove" else files.get(f"edits/{taken}.text", False)
        if taken == replaced and at_head is not False and left is not False and at_head == left:
            continue
        if taken == replaced and awaits_commit(edit_record(files, taken), at_head, files.get(f"edits/{taken}.base"), head):
            raise common.Refused(f"this change of {path} was built on edit {taken}, which coduck pull took in and the branch does not hold yet; it can be posted once that edit is committed")
        which = f"edit {replaced}" if taken == replaced else f"edit {replaced}, replaced since by edit {taken}"
        raise common.Refused(f"this change of {path} was built on {which}, which coduck pull took in, and the branch does not hold the file as that edit left it; drop it and make the change again")
    return head


def replaces_of(value: object) -> list[str]:
    if not isinstance(value, list):
        raise common.Malformed("replaces is a list of edit ids")
    found = [edit_of(item) for item in value]
    if len(set(found)) != len(found):
        raise common.Malformed("replaces names an edit twice")
    return found


def action_of(data: object) -> dict:
    """The action a request or a draft names, checked for its shape: a kind, that kind's fields, and of the fields
    it may also take those that are given. An edit's text is None for a file that goes."""
    if not isinstance(data, dict) or not isinstance(data.get("kind"), str) or data["kind"] not in FIELDS:
        raise common.Malformed(f"an action's kind is one of {', '.join(FIELDS)}")
    kind = data["kind"]
    given = set(data) - {"kind"}
    if not FIELDS[kind] <= given <= FIELDS[kind] | OPTIONAL.get(kind, set()):
        may = f", and may take {', '.join(sorted(OPTIONAL[kind]))}" if kind in OPTIONAL else ""
        raise common.Malformed(f"a {kind} action takes {', '.join(sorted(FIELDS[kind]))}{may}")
    parse: dict[str, Callable[[object], object]] = {
        "anchor": anchor_of,
        "body": body_of,
        "thread": thread_of,
        "path": path_of,
        "commit": commit_of,
        "text": lambda value: None if value is None and kind == "edit" else text_of(value, "text"),
        "message": index_of,
        "edit": edit_of,
        "replaces": replaces_of,
    }
    action = {"kind": kind} | {name: parse[name](data[name]) for name in sorted(given)}
    # An edit that replaces none is the edit without the field, so that the two are one action to every check.
    return {name: value for name, value in action.items() if name != "replaces" or value}


def known_thread(files: Mapping[str, bytes], tid: str) -> None:
    if tid != CONVERSATION and thread_file(tid) not in files:
        raise common.NotFound(f"the review has no thread {tid}")


def is_binary(data: bytes) -> bool:
    """Git's own test of a file's bytes, without the repo's attributes: a NUL among the first 8000 bytes."""
    return b"\0" in data[:8000]


def is_text(data: bytes) -> bool:
    try:
        data.decode()
    except UnicodeDecodeError:
        return False
    return b"\0" not in data


@dataclass(frozen=True)
class Edited:
    """The text file an edit replaces: its mode, and its blob and its bytes at the edit's commit, both None for a
    file the edit adds."""

    mode: str
    blob: str | None
    data: bytes | None


def edited_file(git_dir: Path, path: str, commit: str, text: str | None) -> Edited:
    """The text file at path in commit that an edit replaces with text, which must change it: rule 22. A path the
    commit does not hold is a file the edit adds, and a text of None removes the file."""
    if git.object_type(git_dir, commit) != "commit":
        raise common.Malformed(f"{path} is no file of {commit}")
    entry = git.tree_entry(git_dir, commit, path)
    if entry is None:
        if text is None:
            raise common.Malformed(f"{commit} has no file {path} to remove")
        if any(GIT_FOLDER.fullmatch(part) for part in re.split(r"[/\\]", path)):
            raise common.Malformed(f"{path} cannot be added: git keeps no file in a folder named .git, or one it reads as that name")
        folders = path.split("/")[:-1]
        for depth in range(1, len(folders) + 1):
            above = git.tree_entry(git_dir, commit, "/".join(folders[:depth]))
            if above is not None and above[1] != "tree":
                raise common.Malformed(f"{path} cannot be added: {'/'.join(folders[:depth])} is a file of {commit}")
        return Edited("100644", None, None)
    if entry[:2] not in (("100644", "blob"), ("100755", "blob")):
        raise common.Malformed(f"{path} is no file of {commit}")
    (old,) = git.read_blobs(git_dir, [entry[2]])
    if old is None or not is_text(old):
        raise common.Malformed(f"{path} is no text file")
    if text is not None and text.encode() == old:
        raise common.Malformed(f"the edit leaves {path} as it is")
    return Edited(entry[0], entry[2], old)


def lead(rest: str, col: int) -> tuple[str, int]:
    """rest with its leading tabs turned into the spaces to the next tab stop from column col, and how many leading
    spaces it then has."""
    spaces = 0
    for i, ch in enumerate(rest):
        if ch == " ":
            spaces += 1
        elif ch == "\t":
            spaces += 4 - (col + spaces) % 4
        else:
            return " " * spaces + rest[i:], spaces
    return " " * spaces, spaces


def strip_columns(line: str, columns: int) -> str:
    """line without up to columns of its leading whitespace; a tab across the limit leaves the spaces past it."""
    col = 0
    for i, ch in enumerate(line):
        if col >= columns or ch not in " \t":
            return line[i:]
        width = 1 if ch == " " else 4 - col % 4
        if col + width > columns:
            return " " * (col + width - columns) + line[i + 1 :]
        col += width
    return ""


def opening_fence(body: str) -> re.Match | None:
    found = FENCE.fullmatch(body)
    return None if found is None or (found[1][0] == "`" and "`" in found[2]) else found


def starts_block(body: str) -> bool:
    """Whether a line, without its indentation, starts a block that ends a paragraph it would lazily continue."""
    return body[:1] == ">" or any(found is not None for found in (opening_fence(body), RULE.fullmatch(body), MARKER.match(body), HEADING.match(body)))


def suggestions(text: str) -> list[list[str]]:
    """The lines of each suggestion in a message: its fenced blocks whose info string is suggestion, outside every
    list and quote, found by CommonMark's block structure as the page's Markdown finds them, so that the server
    applies the suggestion the page shows."""
    stack: list[dict] = []
    leaf: dict | None = None
    found: list[dict] = []
    for line in text_lines(re.sub(r"\r\n?", "\n", text).replace("\0", "\ufffd").encode()):
        rest, col, matched = line, 0, 0
        for box in stack:
            rest, spaces = lead(rest, col)
            if box["indent"] is None:
                if spaces > 3 or rest[spaces : spaces + 1] != ">":
                    break
                rest, col = lead(rest[spaces + 1 :], col + spaces + 1)[0], col + spaces + 1
                if rest[:1] == " ":
                    rest, col = rest[1:], col + 1
            elif not rest.strip(" "):
                if box["fresh"]:
                    break
            elif spaces >= box["indent"]:
                rest, col = rest[box["indent"] :], col + box["indent"]
            else:
                break
            box["fresh"] = False
            matched += 1
        complete = matched == len(stack)
        if complete and leaf is not None and leaf["kind"] == "fence":
            rest, spaces = lead(rest, col)
            body = rest[spaces:]
            run = len(body) - len(body.lstrip(leaf["char"]))
            if spaces <= 3 and run >= leaf["length"] and not body[run:].strip(" \t"):
                leaf = None
            elif leaf["top"]:
                leaf["lines"].append(strip_columns(line, leaf["indent"]))
            continue
        if complete and leaf is not None and leaf["kind"] == "code":
            rest, spaces = lead(rest, col)
            if not rest.strip(" ") or spaces >= 4:
                continue
            leaf = None
        if not complete and leaf is not None and leaf["kind"] == "paragraph":
            body = lead(rest, col)[0].lstrip(" ")
            if body and not starts_block(body):
                continue
        if not complete:
            del stack[matched:]
            leaf = None
        while True:
            rest, spaces = lead(rest, col)
            body = rest[spaces:]
            paragraph = leaf is not None and leaf["kind"] == "paragraph"
            if not body:
                leaf = None if paragraph else leaf
                break
            if spaces >= 4:
                leaf = leaf if paragraph else {"kind": "code"}
                break
            if body[0] == ">":
                stack.append({"indent": None, "fresh": False})
                leaf = None
                rest, col = lead(body[1:], col + spaces + 1)[0], col + spaces + 1
                if rest[:1] == " ":
                    rest, col = rest[1:], col + 1
                continue
            fence = opening_fence(body)
            if fence is not None:
                leaf = {"kind": "fence", "char": fence[1][0], "length": len(fence[1]), "indent": spaces, "top": not stack, "info": fence[2], "lines": []}
                found += [leaf] if not stack else []
                break
            if RULE.fullmatch(body):
                leaf = None
                break
            marker = MARKER.match(body)
            if marker is not None:
                width = marker.end()
                after, gap = lead(body[width:], col + spaces + width)
                empty = not after.strip(" ")
                # A list item ends a paragraph only when it holds text, and when ordered, only when it counts from 1.
                if not (paragraph and (empty or (marker[1] is not None and int(marker[1]) != 1))):
                    pad = 1 if empty or gap > 4 else gap
                    stack.append({"indent": spaces + width + pad, "fresh": empty})
                    leaf = None
                    rest, col = after[pad:], col + spaces + width + pad
                    continue
            if HEADING.match(body):
                leaf = None
                break
            leaf = leaf if paragraph else {"kind": "paragraph"}
            break
    return [fence["lines"] for fence in found if fence["info"].strip(JS_SPACE) == "suggestion"]


def suggestion_of(files: Mapping[str, bytes], action: dict) -> tuple[dict, list[str]]:
    """The anchor of the thread an apply names, and the lines of the one suggestion of the message it names. A thread
    on a file as a whole takes none, since a suggestion replaces lines, rule 122."""
    tid, index = action["thread"], action["message"]
    known_thread(files, tid)
    events = parse_events(files.get(thread_file(tid)))
    anchor = anchor_of_thread(events)
    if anchor is not None and is_whole(anchor):
        raise common.Malformed(f"thread {tid} is on {anchor['path']} as a whole, and a suggestion replaces lines")
    if anchor is None or "path" not in anchor or anchor["side"] != "new":
        raise common.Malformed("a suggestion is applied to the lines of a file of the branch that its thread is on")
    messages = [e for e in events if e["type"] == "message"]
    if index >= len(messages):
        raise common.NotFound(f"thread {tid} has no message {index}")
    found = suggestions(messages[index]["body"])
    if len(found) != 1:
        raise common.Malformed(f"message {index} of thread {tid} holds {len(found)} suggestions; one is applied at a time")
    return anchor, found[0]


def suggested_edit(place: Place, current: Snapshot, files: Mapping[str, bytes], action: dict) -> dict:
    """The edit an apply makes: the file at the branch head, the lines where the thread sits now replaced by the
    suggestion, so that a thread that followed its lines through a rebase can be applied. A drafted apply keeps the
    edit it made when it was accepted, so Post all does not make it again. Refused while the clone is missing."""
    anchor, suggestion = suggestion_of(files, action)
    clone = code_of(place, current.review)
    between = span(clone, current.review)
    at = Positions(place, current.commit, between).of(anchor)
    if at is None or between.head is None:
        raise common.Malformed(f"thread {action['thread']} is outdated: its lines changed after the suggestion was written")
    commit = between.head
    (data,) = git.read_blobs(clone, [f"{commit}:{anchor['path']}"])
    if data is None:
        raise common.Malformed(f"{anchor['path']} at {commit} can no longer be read")
    # Each line with the newline that ends it, so that what lies outside the anchored lines is kept byte for byte.
    lines = re.findall(r"[^\n]*\n|[^\n]+$", data.decode(errors="replace"))
    start, end = at["startLine"] - 1, at["endLine"]
    replaced = "".join(f"{line}\n" for line in suggestion)
    if replaced and not lines[end - 1].endswith("\n"):
        replaced = replaced[:-1]
    text = "".join(lines[:start]) + replaced + "".join(lines[end:])
    return {"kind": "edit", "path": anchor["path"], "commit": commit, "text": text}


def check_open(record: dict, kind: str) -> None:
    """A finished review takes messages in its threads and its conversation, and refuses every other write."""
    if record["state"] != "open" and kind != "reply":
        raise common.Refused(f"the review is {record['state']} and takes only messages, notes, and a change of its product, labels or clone now")


def edit_record(files: Mapping[str, bytes], eid: str) -> dict:
    data = files.get(f"edits/{eid}.json")
    if data is None:
        raise common.NotFound(f"the review has no edit {eid}")
    return json.loads(data)


def admit(place: Place, current: Snapshot, action: dict, known: dict | None = None) -> None:
    """The checks an action passes when it is accepted and not again at Post all: the review takes it, a new thread
    is current at the head and, on the branch's text, written on the head or one of its ancestors, an edit is made
    on the branch head or one of its ancestors, a suggestion is applied from a thread on lines that is current, and a
    withdrawn edit is pending. A thread on a file, an edit and an apply need the clone, and are refused while it is
    missing, rule 120; a thread on a file as a whole is checked as check_whole says, rule 122. A draft changed later is
    checked again only when what these checks read changed."""
    kind = action["kind"]
    check_open(current.review, kind)
    if unchanged(known, action):
        return
    if kind == "apply":
        clone = code_of(place, current.review)
        anchor, _ = suggestion_of(current.files, action)
        if any(e["type"] == "apply" and e["message"] == action["message"] for e in current.threads()[action["thread"]]):
            raise common.Refused(f"the suggestion of message {action['message']} of thread {action['thread']} is applied already")
        if Positions(place, current.commit, span(clone, current.review)).of(anchor) is None:
            raise common.Malformed(f"thread {action['thread']} is outdated: its lines changed after the suggestion was written")
        edit = suggested_edit(place, current, current.files, action)
        admit(place, current, edit)
        edited_file(clone, edit["path"], edit["commit"], edit["text"])
    if kind == "withdraw":
        state = edit_record(current.files, action["edit"])["state"]
        if state != "pending":
            raise common.Refused(f"edit {action['edit']} is {state}; only a pending edit can be withdrawn")
    if kind == "thread":
        anchor = action["anchor"]
        clone = code_of(place, current.review) if "path" in anchor else None
        anchored_lines(place, current.commit, anchor)
        between = span(place.clone, current.review)
        positions = Positions(place, current.commit, between)
        if clone is not None and anchor["side"] == "new" and (between.head is None or not git.is_ancestor(clone, anchor["commit"], between.head)):
            raise common.Malformed(f"a thread on the branch is written on its head or one of its ancestors, and {anchor['commit']} is neither")
        if is_whole(anchor):
            check_whole(positions, anchor)
        else:
            check_current(positions, anchor, CURRENT[anchor["side"] if "path" in anchor else "description"])
    if kind == "edit":
        clone = code_of(place, current.review)
        head = span(clone, current.review).head
        if head is None or not git.is_ancestor(clone, action["commit"], head):
            raise common.Malformed(f"an edit is made on the branch head or one of its ancestors, and {action['commit']} is neither")
        for replaced in action.get("replaces", ()):
            data = current.files.get(f"edits/{replaced}.json")
            if data is None or json.loads(data)["path"] != action["path"]:
                raise common.Malformed(f"{replaced} is no edit of {action['path']} in this review, so an edit of that file cannot replace it")


def check_whole(positions: Positions, anchor: dict) -> None:
    """Rule 122: refuses a new thread on a file as a whole that would be outdated at once or that its commit does not
    hold. On the new side the head holds an entry at its path that is no folder, as does its commit, the head or one
    of its ancestors; on the side old its commit is the merge base, which holds the file, and the head holds nothing
    there, as for a file the branch deletes."""
    path, commit = anchor["path"], anchor["commit"]
    if anchor["side"] == "new":
        if positions.of(anchor) is None:
            raise common.Malformed(f"the head has no file {path}; for a file the branch deletes, put old before FILE")
        if positions.kind_at(commit, path) in (None, "tree"):
            raise common.Malformed(f"{commit} has no file {path}")
        return
    if commit != positions.between.start:
        raise common.Malformed(f"a thread on a file the branch deletes is written on the merge base, and {commit} is not the merge base")
    if positions.kind_at(commit, path) in (None, "tree") or positions.of(anchor) is None:
        raise common.Malformed(f"the merge base has no file {path}, or the head still holds it: old takes a file the branch deletes")


# What the checks of an action read when it is accepted: a draft changed without changing these is not checked again.
CHECKED = {"apply": ("thread", "message"), "withdraw": ("edit",), "thread": ("anchor",), "edit": ("commit", "path", "replaces")}


def unchanged(known: dict | None, action: dict) -> bool:
    """Whether a draft changed to action keeps everything its checks read when it was accepted."""
    fields = CHECKED.get(action["kind"])
    return known is not None and fields is not None and known.get("kind") == action["kind"] and all(known.get(f) == action.get(f) for f in fields)


CURRENT = {
    "new": "its commit must be the branch head or one of its ancestors, and its lines unchanged from there to the head",
    "old": "its commit must be the merge base, and the branch must remove its lines",
    "description": "its commit must be a version of the review, and its lines unchanged in the description since",
}


def check_current(positions: Positions, anchor: dict, needs: str) -> None:
    """Refuses a new thread whose lines the positions find outdated at once, saying what its anchor needs in the
    words of needs."""
    if positions.of(anchor) is None:
        raise common.Malformed(f"a thread on {where_written(anchor)} would be outdated at once; {needs}")


def where_written(anchor: dict) -> str:
    lines = f"lines {anchor['startLine']} to {anchor['endLine']}"
    return f"{lines} of {anchor['path']} at {anchor['commit']}" if "path" in anchor else f"{lines} of the description at {anchor['commit']}"


def write(place: Place, current: Snapshot, files: Mapping[str, bytes], by: common.Writer, action: dict, kept: dict | None = None) -> tuple[dict[str, bytes], dict]:
    """The files one action changes, on top of files: the tree of the review ref's newest commit, current, with the
    actions taken before it in the same commit. Also what it made, a thread or an edit, by its new id. What a draft
    kept when it was accepted is written as it was kept, not read from git again. An edit is made in the store, from
    the file of the clone that it replaces, rule 111. The opening of a thread on a file as a whole holds no lines,
    rule 122."""
    kind = action["kind"]
    if kind == "thread":
        anchor = action["anchor"]
        lines = kept["lines"] if kept else anchored_lines(place, current.commit, anchor)
        tid = fresh_id(ids_under(files, "threads/", ".jsonl"))
        opening = event("open", by, anchor=anchor, **({} if is_whole(anchor) else {"lines": lines}))
        return appended(files, tid, opening, event("message", by, body=action["body"])), {"thread": tid}
    if kind == "reply":
        known_thread(files, action["thread"])
        return appended(files, action["thread"], event("message", by, body=action["body"])), {}
    if kind in ("resolve", "reopen"):
        if action["thread"] == CONVERSATION:
            raise common.Malformed(f"the conversation is not a thread to {kind}")
        known_thread(files, action["thread"])
        return appended(files, action["thread"], event(kind, by)), {}
    if kind == "apply":
        # A suggestion is applied once, so a drafted apply of one applied meanwhile changes nothing at Post all.
        if any(e["type"] == "apply" and e["message"] == action["message"] for e in parse_events(files.get(thread_file(action["thread"])))):
            return {}, {}
        edit = kept["edit"] if kept else suggested_edit(place, current, files, action)
        changes, made = write(place, current, files, by, edit, kept)
        return changes | appended(files, action["thread"], event("apply", by, message=action["message"])), made
    if kind == "withdraw":
        # An edit's state moves once, from pending, so a drafted withdraw of an edit taken since changes nothing.
        record = edit_record(files, action["edit"])
        return ({f"edits/{action['edit']}.json": dump(record | {"state": "withdrawn"})} if record["state"] == "pending" else {}), {}
    if kind == "edit":
        text = action["text"]
        commit = action["commit"]
        pulled = {replaced: taken for replaced in action.get("replaces", ()) if (taken := pulled_under(files, replaced))}
        if pulled:
            commit, kept = commit_over_pulled(code_of(place, current.review), current, files, action, pulled), None
        if not kept:
            found = edited_file(code_of(place, current.review), action["path"], commit, text)
            # The patch is made in the store, so its old side is the file's blob as the store holds it.
            old = found if found.data is None else replace(found, blob=git.hash_blob(place.store, found.data))
        elif kept["base"] is None:
            old = Edited(kept["mode"], None, None)
        else:
            old = Edited(kept["mode"], git.hash_blob(place.store, kept["base"].encode()), kept["base"].encode())
        patch = git.edit_patch(place.store, action["path"], old.mode, old.blob, None if text is None else git.hash_blob(place.store, text.encode()))
        eids = ids_under(files, "edits/", ".json")
        eid = fresh_id(eids)
        seq = 1 + max((json.loads(files[f"edits/{e}.json"]).get("seq", 0) for e in eids), default=0)
        change = "add" if old.data is None else "remove" if text is None else "edit"
        record = {"author": by.name, "at": common.now(), "commit": commit, "path": action["path"], "state": "pending", "seq": seq, "change": change}
        made = {f"edits/{eid}.json": dump(record), f"edits/{eid}.patch": patch}
        if old.data is not None:
            made[f"edits/{eid}.base"] = old.data
        if text is not None:
            made[f"edits/{eid}.text"] = text.encode()
        # The new text holds what the edits it replaces changed, so they go when it lands: rule 23.
        for replaced in action.get("replaces", ()):
            earlier = edit_record(files, replaced)
            if earlier["state"] == "pending":
                made[f"edits/{replaced}.json"] = dump(earlier | {"state": "withdrawn", "replacedBy": eid})
        return made, {"edit": eid}
    title = title_of(action["text"])
    return {DESCRIPTION: action["text"].encode(), "review.json": dump(json.loads(files["review.json"]) | {"title": title})}, {}


def act(place: Place, by: common.Writer, name: str, action: dict, marked: bool = False) -> dict:
    """Writes one action as one commit named name, and says the review's new version and what it made. When marked,
    the commit also adds the mark needs input to the end of the conversation, rule 85, which only a message takes and
    only on an open review."""
    if marked and action["kind"] not in MARKABLE:
        raise common.Malformed(f"only a message, a reply or a new thread, carries the mark {NEEDS_INPUT}")
    made: dict = {}

    def change(current: Snapshot) -> dict[str, bytes]:
        admit(place, current, action)
        if marked and current.review["state"] != "open":
            raise common.Refused(f"the review is {current.review['state']}, so a message to it cannot mark it as needing input; a message without the mark is taken")
        changes, created = write(place, current, current.files, by, action)
        made.clear()
        made.update(created)
        if marked:
            changes |= appended(current.files | changes, CONVERSATION, event(NEEDS_INPUT, by))
        return changes

    return {"version": update(place, by, name, change), **made}


def read_drafts(opening: str) -> list[dict]:
    try:
        return json.loads(drafts_file(opening).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def save_drafts(opening: str, drafts: list[dict]) -> None:
    """Replaces the drafts file at once, so that a reader finds the old drafts or the new ones and nothing between."""
    path = drafts_file(opening)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False) as out:
        try:
            json.dump(drafts, out, ensure_ascii=False)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            os.unlink(out.name)
            raise
    os.replace(out.name, path)
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


@contextmanager
def held_drafts(opening: str) -> Generator[list[dict]]:
    """A review's drafts under a lock, written back when the block changed them, so that no change is lost."""
    lock = common.state_dir() / "drafts.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        drafts = read_drafts(opening)
        before = json.dumps(drafts)
        yield drafts
        if json.dumps(drafts) != before:
            save_drafts(opening, drafts)


def opening_of(git_dir: Path, current: Snapshot) -> str:
    return git.root_commit(git_dir, current.commit)


def check_draft(place: Place, current: Snapshot, by: common.Writer, action: dict, known: dict | None = None) -> dict:
    """Checks an action as it is accepted and as Post all will write it, without writing a drafted edit's text, or
    an applied suggestion's, into git's objects, and says what the draft keeps for Post all."""
    admit(place, current, action, known)
    kept = known[KEPT] if unchanged(known, action) and known is not None and KEPT in known else kept_of(place, current, action)
    # An edit built on a pulled edit is made on the branch head, rule 23, so its own commit's file says nothing of it.
    on_pulled = action["kind"] == "edit" and any(pulled_under(current.files, replaced) for replaced in action.get("replaces", ()))
    if action["kind"] == "edit" and action["text"] == kept["base"] and not on_pulled:
        raise common.Malformed(f"the edit leaves {action['path']} as it is")
    if action["kind"] not in ("edit", "apply"):
        write(place, current, current.files, by, action, kept)
    return kept


def kept_of(place: Place, current: Snapshot, action: dict) -> dict:
    """What Post all needs of a draft and does not read from git again, since a commit can be pruned meanwhile: a
    thread's anchored lines, none for a thread on a file as a whole, an edit's file mode and base file, and for an
    applied suggestion the edit it makes."""
    if action["kind"] == "thread":
        return {} if is_whole(action["anchor"]) else {"lines": anchored_lines(place, current.commit, action["anchor"])}
    if action["kind"] == "edit":
        old = edited_file(code_of(place, current.review), action["path"], action["commit"], action["text"])
        return {"mode": old.mode, "base": None if old.data is None else old.data.decode()}
    if action["kind"] == "apply":
        edit = suggested_edit(place, current, current.files, action)
        return {"edit": edit} | kept_of(place, current, edit)
    return {}


def public(draft: dict) -> dict:
    """A draft as the page and the API see it, without what it keeps for Post all."""
    return {k: v for k, v in draft.items() if k != KEPT}


def unified(old: str, new: str) -> str:
    """The change from old to new as hunks of a unified diff with three lines of context, as a pending edit's patch
    shows them, made without git so that a draft's text stays out of git's objects: lines end at LF alone, as git's
    do, and a last line without one is marked as git marks it."""
    before, after = (re.findall(r"[^\n]*\n|[^\n]+$", text) for text in (old, new))
    marked = "\n\\ No newline at end of file\n"
    return "".join(line if line.endswith("\n") else line + marked for line in difflib.unified_diff(before, after, "a", "b", n=3))


def is_current(at_head: bytes | bool | None, base: bytes | None) -> bool:
    """Whether a path at the branch head, as git.files_at tells it, is still what an edit with that base was made
    on: the same plain file, or nothing where the edit adds a file."""
    return at_head is not False and at_head == base


def awaits_commit(record: dict, at_head: bytes | bool | None, base: bytes | None, head: str | None) -> bool:
    """Whether an edit that pull took in is in the worktree and waits for its commit: the file at the branch head
    is still what the edit was made on, and the head is still the commit pull ran on."""
    return is_current(at_head, base) and record.get("takenHead") == head


def draft_view(draft: dict, description: str, positions: Positions, at_head: Mapping[str, bytes | bool | None]) -> dict:
    """A draft as the page shows it: a drafted thread with its position and its place now, as a thread has them
    (rule 62), and a drafted edit or description with the change it makes, so that what Post all would write is in
    view. A drafted edit also says what it does to its file and whether the file at the branch head is still what the
    edit was made on: rule 22."""
    shown = public(draft)
    if draft.get("kind") == "thread" and isinstance(draft.get("anchor"), dict):
        return shown | positions.where(draft["anchor"]) | ({"lines": draft[KEPT]["lines"]} if "lines" in draft.get(KEPT, {}) else {})
    if draft.get("kind") == "describe" and isinstance(draft.get("text"), str):
        return shown | {"patch": unified(description, draft["text"])}
    if draft.get("kind") == "edit" and "text" in draft and "base" in draft.get(KEPT, {}):
        base, text = draft[KEPT]["base"], draft["text"]
        change = "add" if base is None else "remove" if text is None else "edit"
        current = is_current(at_head.get(str(draft.get("path")), False), None if base is None else base.encode())
        return shown | {"patch": unified(base or "", text or ""), "change": change, "current": current}
    return shown


def draft_slot(draft: dict) -> tuple[str, ...] | None:
    """What a draft replaces when it lands: a description draft the other one, an edit draft the other of its file,
    and a drafted apply the other of its message."""
    if draft.get("kind") == "describe":
        return ("describe",)
    if draft.get("kind") == "edit":
        return ("edit", str(draft.get("path")))
    if draft.get("kind") == "apply":
        return ("apply", str(draft.get("thread")), str(draft.get("message")))
    return None


def place_draft(drafts: list[dict], draft: dict) -> dict:
    """Puts the draft in the list in place of a draft it replaces, and answers it with the id of the one replaced."""
    slot = draft_slot(draft)
    gone = [d["id"] for d in drafts if d["id"] != draft["id"] and slot is not None and draft_slot(d) == slot]
    at = [i for i, d in enumerate(drafts) if d["id"] == draft["id"]]
    if at:
        drafts[at[0]] = draft
    else:
        drafts.append(draft)
    drafts[:] = [d for d in drafts if d["id"] not in gone]
    return draft | ({"replaced": gone[0]} if gone else {})


def check_draftable(place: Place) -> None:
    """A finished review takes no drafts. Read under the drafts lock, which done holds while it ends a review, so
    that no draft lands on a finished review."""
    state = load(place).review["state"]
    if state != "open":
        raise common.Refused(f"the review is {state}; a message to it posts at once, in direct mode")


def add_draft(place: Place, by: common.Writer, action: dict) -> dict:
    """Keeps an action of the reviewer's as a draft, once it is checked."""
    current = load(place)
    kept = check_draft(place, current, by, action)
    with held_drafts(opening_of(place.store, current)) as drafts:
        check_draftable(place)
        return public(place_draft(drafts, {"id": fresh_id({d["id"] for d in drafts})} | action | {"at": common.now(), KEPT: kept}))


def change_draft(place: Place, by: common.Writer, draft_id: str, action: dict) -> dict:
    current = load(place)
    known = next((d for d in read_drafts(opening_of(place.store, current)) if d["id"] == draft_id), None)
    kept = check_draft(place, current, by, action, known)
    with held_drafts(opening_of(place.store, current)) as drafts:
        check_draftable(place)
        if not any(d["id"] == draft_id for d in drafts):
            raise common.NotFound(f"there is no draft {draft_id}")
        return public(place_draft(drafts, {"id": draft_id} | action | {"at": common.now(), KEPT: kept}))


def drop_draft(place: Place, draft_id: str) -> None:
    with held_drafts(opening_of(place.store, load(place))) as drafts:
        if not any(d["id"] == draft_id for d in drafts):
            raise common.NotFound(f"there is no draft {draft_id}")
        drafts[:] = [d for d in drafts if d["id"] != draft_id]


def post_all(place: Place, by: common.Writer, verdict: str, summary: str | None, marked: bool = False) -> dict:
    """Writes every draft, and the verdict with its summary in the conversation, as one commit, and empties the drafts.
    With the verdict comment, and a summary or drafts that make it a message, it can carry the mark needs input, rule
    85, written last."""
    if marked and verdict != "comment":
        raise common.Malformed(f"the mark {NEEDS_INPUT} goes with the verdict comment, never with an approval")
    verdict_fields = {"verdict": verdict} | ({"summary": summary} if summary and summary.strip() else {})
    with held_drafts(opening_of(place.store, load(place))) as drafts:
        actions = [(action_of({k: v for k, v in public(draft).items() if k not in ("id", "at")}), draft.get(KEPT)) for draft in drafts]
        if marked and not actions and "summary" not in verdict_fields:
            raise common.Malformed(f"the mark {NEEDS_INPUT} goes with a message: a Post all that carries it posts a summary or drafts")

        def change(current: Snapshot) -> dict[str, bytes]:
            check_open(current.review, "post")
            files = dict(current.files)
            for action, kept in actions:
                files.update(write(place, current, files, by, action, kept)[0])
            files.update(appended(files, CONVERSATION, event("verdict", by, **verdict_fields)))
            if marked:
                files.update(appended(files, CONVERSATION, event(NEEDS_INPUT, by)))
            return {path: data for path, data in files.items() if current.files.get(path) != data}

        version = update(place, by, "post", change)
        drafts.clear()
    return {"version": version}


@contextmanager
def without_drafts(place: Place) -> Generator[None]:
    """Holds the drafts lock while the review has no drafts, so that none lands while the block ends the review: done
    is refused while the reviewer has drafts, so that nothing they wrote is lost."""
    with held_drafts(opening_of(place.store, load(place))) as drafts:
        if drafts:
            raise common.Refused(f"{place.shown} has {len(drafts)} drafts; post or drop them first")
        yield


def note_text(value: object) -> str:
    """The Markdown of a note as it is given, refused when it holds only white space or more than 10,000 characters,
    rule 56."""
    text = text_of(value, "text")
    if not text.strip():
        raise common.Malformed("a note holds text")
    if len(text) > NOTE_LENGTH:
        raise common.Malformed(f"a note holds at most {NOTE_LENGTH} characters")
    return text


def add_note(place: Place, by: common.Writer, text: str) -> dict:
    """Adds a note to a review of any state, numbered one more than the review's notes so far, rule 56, and says the
    review's new version and the note's id."""
    made: list[str] = []

    def change(current: Snapshot) -> dict[str, bytes]:
        seq = 1 + max((note["seq"] for note in notes_of(place, current.files)), default=0)
        made[:] = [fresh_id(ids_under(current.files, "notes/", ".json"))]
        return {note_file(made[0]): dump({"author": by.name, "role": by.role, "at": common.now(), "text": text, "seq": seq})}

    return {"version": update(place, by, NOTE, change), "note": made[0]}


def change_note(place: Place, by: common.Writer, nid: str, text: str) -> dict:
    """Gives a note new text, whoever added it, keeping who added it and when and recording who changed it and when,
    rule 56. The text it has already changes nothing."""

    def change(current: Snapshot) -> dict[str, bytes]:
        record = note_record(place, current.files, nid)
        if record["text"] == text:
            return {}
        return {note_file(nid): dump(record | {"text": text, "changedBy": by.name, "changedRole": by.role, "changedAt": common.now()})}

    return {"version": update(place, by, NOTE, change)}


def remove_note(place: Place, by: common.Writer, nid: str) -> dict:
    """Removes a note, whoever added it and whatever its file holds, rule 56."""

    def change(current: Snapshot) -> dict[str, bytes | None]:
        if note_file(nid) not in current.files:
            raise common.NotFound(f"the review has no note {nid}")
        return {note_file(nid): None}

    return {"version": update(place, by, NOTE, change)}


def is_requirement(value: object) -> bool:
    """Whether the value is one requirement as pip reads one: a line of at most 200 characters, without white space
    at either end, that is no option and no comment."""
    return isinstance(value, str) and 0 < len(value) <= REQUIREMENT_LENGTH and value == value.strip() and not common.CONTROL.search(value) and not value.startswith(("-", "#")) and is_unicode(value)


def spec_of(value: object) -> dict:
    """The fields of a run specification as a request gives them, rule 73: a name of one line of at most 64
    characters that is not all white space, the Python version as MAJOR.MINOR or MAJOR.MINOR.PATCH, and at most 50
    requirements."""
    if not isinstance(value, dict) or set(value) != {"name", "python", "requirements"}:
        raise common.Malformed("a run specification takes its name, its Python version and its requirements")
    name, python, requirements = value["name"], value["python"], value["requirements"]
    if not isinstance(name, str) or not name.strip() or len(name) > SPEC_NAME or common.CONTROL.search(name) or not is_unicode(name):
        raise common.Malformed(f"a run specification's name is one line of at most {SPEC_NAME} characters")
    if not isinstance(python, str) or not PYTHON_VERSION.fullmatch(python):
        raise common.Malformed("a run specification names its Python version as MAJOR.MINOR or MAJOR.MINOR.PATCH, such as 3.12")
    if not isinstance(requirements, list) or len(requirements) > SPEC_REQUIREMENTS or not all(map(is_requirement, requirements)):
        raise common.Malformed(f"a run specification's requirements are a list of at most {SPEC_REQUIREMENTS}, each a requirement as pip reads it on a line of at most {REQUIREMENT_LENGTH} characters, and no option or comment")
    return {"name": name, "python": python, "requirements": requirements}


def add_spec(place: Place, by: common.Writer, fields: dict) -> dict:
    """Adds a run specification to a review of any state, numbered one more than the review's specifications so far,
    rule 73, and says the review's new version and the specification's id."""
    made: list[str] = []

    def change(current: Snapshot) -> dict[str, bytes]:
        seq = 1 + max((spec["seq"] for spec in specs_of(place, current.files)), default=0)
        made[:] = [fresh_id(ids_under(current.files, "specs/", ".json"))]
        return {spec_file(made[0]): dump(fields | {"author": by.name, "role": by.role, "at": common.now(), "seq": seq})}

    return {"version": update(place, by, SPEC, change), "spec": made[0]}


def change_spec(place: Place, by: common.Writer, sid: str, fields: dict) -> dict:
    """Gives a run specification a new name, Python version or requirements, keeping who made it and when and
    recording who changed it and when, rule 73. The fields it has already change nothing."""

    def change(current: Snapshot) -> dict[str, bytes]:
        record = spec_record(place, current.files, sid)
        if all(record.get(name) == value for name, value in fields.items()):
            return {}
        return {spec_file(sid): dump(record | fields | {"changedBy": by.name, "changedRole": by.role, "changedAt": common.now()})}

    return {"version": update(place, by, SPEC, change)}


def remove_spec(place: Place, by: common.Writer, sid: str) -> dict:
    """Removes a run specification, whatever its file holds, rule 73."""

    def change(current: Snapshot) -> dict[str, bytes | None]:
        if spec_file(sid) not in current.files:
            raise common.NotFound(f"the review has no run specification {sid}")
        return {spec_file(sid): None}

    return {"version": update(place, by, SPEC, change)}


def done_span(place: Place, current: Snapshot) -> Span:
    """The span a review covered when it is marked done: the one it compares now, or, when that holds no change or a
    part of it is gone, as after its branch landed in its base or was deleted, the one that the Head and Merge-Base
    lines of its newest commit name that differ and both still exist, so that it shows what was reviewed. The lines
    are read in the store and the commits they name looked for in the clone, rule 111; while the clone is missing, the
    newest that name two commits are taken unchecked, rule 120."""
    between = span(place.clone, current.review)
    if between.start is not None and between.head is not None and between.start != between.head:
        return between
    for message in git.messages(place.store, current.commit):
        named = common.trailers(message)
        head, start = named.get("Head"), named.get("Merge-Base")
        if head and start and head != start and (place.clone is None or all(git.object_type(place.clone, sha) == "commit" for sha in (head, start))):
            return Span(start, head)
    return between


def done(place: Place, by: common.Writer) -> dict:
    """Ends the review, recording when and the span it covered, which it shows from then on; where the work landed is
    a note's business, rule 56. Refused while the reviewer has drafts; an edit of theirs still pending is never taken
    in."""
    with without_drafts(place):

        def change(current: Snapshot) -> dict[str, bytes]:
            check_open(current.review, "done")
            between = done_span(place, current)
            ended = {"state": "done", "finished": common.now(), "doneBase": between.start, "doneHead": between.head}
            return {"review.json": dump(current.review | ended)}

        return {"version": update(place, by, "done", change)}


def take(place: Place, by: common.Writer, eid: str) -> str:
    """Marks a pending edit taken, and says the state the edit ends in: an edit withdrawn meanwhile stays withdrawn."""
    ends: list[str] = []

    def change(current: Snapshot) -> dict[str, bytes]:
        check_open(current.review, "pull")
        record = edit_record(current.files, eid)
        ends[:] = ["taken" if record["state"] == "pending" else record["state"]]
        return {f"edits/{eid}.json": dump(record | {"state": "taken", "takenHead": span(place.clone, current.review).head})} if record["state"] == "pending" else {}

    update(place, by, "pull", change)
    return ends[0]


def replaced_by(edits: list[dict], eid: str) -> list[str]:
    """The edits that edit eid replaced, and those that they had replaced in turn, oldest first, of edits in the order
    they were made."""
    chain = {eid}
    # An edit only replaces edits made before it, so one pass from the newest gathers the whole chain.
    for edit in reversed(edits):
        if edit.get("replacedBy") in chain:
            chain.add(edit["id"])
    return [edit["id"] for edit in edits if edit["id"] in chain - {eid}]


def pull(place: Place, worktree: Path, by: common.Writer) -> list[dict]:
    """Applies the review's pending edits to the worktree, which must be one of the review's clone, and its index,
    oldest first, and marks each taken, making no commit: rule 5. An edit that clashes leaves git's conflict markers,
    counts as taken and ends the pull; one git cannot apply at all, or whose base file git cannot write into the
    clone, stays pending. Says what became of each edit, and which edits each one replaced, oldest first. The base
    file of each edit it applies is written into the clone's objects, the one write of a review into them, rule 111.
    Refused while the clone is missing, rule 120."""
    start = load(place)
    check_open(start.review, "pull")
    clone = code_of(place, start.review)
    if git.worktree_repo(worktree) != clone or git.current_branch(worktree) != start.review["branch"]:
        raise common.Refused(f"{place.shown} is of {start.review['branch']}; pull runs in the worktree that has it checked out")
    top = git.toplevel(worktree)
    operation = git.operation_in_progress(top)
    if operation is not None:
        raise common.Refused(f"git has an operation in progress in the worktree ({operation}); finish or abort it first")
    if git.has_tracked_changes(top):
        raise common.Refused("the worktree has changes that are not committed; commit them first")
    pending = sorted((e for e in start.edits() if e["state"] == "pending"), key=lambda e: e["seq"])
    outcomes = []
    for eid in [e["id"] for e in pending]:
        current = load(place)
        check_open(current.review, "pull")
        edit: dict = edit_record(current.files, eid) | {"id": eid, "replaced": replaced_by(current.edits(), eid)}
        if edit["state"] != "pending":
            continue
        if edit.get("change") == "remove" and not git.tracked(top, edit["path"]):
            outcomes.append(edit | {"outcome": "taken", "state": take(place, by, eid)})
            continue
        base = current.files.get(f"edits/{eid}.base")
        # The patch names its old side by the blob of edits/<id>.base, which git's three way fallback reads from the
        # clone, and the review keeps it in the store.
        if base is not None:
            try:
                git.hash_blob(clone, base)
            except git.GitError as error:
                outcomes.append(edit | {"outcome": "failed", "reason": str(error)})
                continue
        applied = git.apply_three_way(top, current.files[f"edits/{eid}.patch"])
        if git.has_unmerged(top):
            outcomes.append(edit | {"outcome": "clash", "state": take(place, by, eid)})
            break
        if applied.returncode != 0:
            outcomes.append(edit | {"outcome": "failed", "reason": applied.stderr.decode(errors="replace").strip()})
            continue
        outcomes.append(edit | {"outcome": "taken", "state": take(place, by, eid)})
    return outcomes


def change_base(place: Place, by: common.Writer, name: str) -> dict:
    """Points the review at another base, the local or remote tracking branch the name names, in one commit with a
    base event in the conversation: rule 15. The base it has already changes nothing. Refused while the clone is
    missing, rule 120."""
    to = branch_ref(code_of(place, load(place).review), name)
    if to is None:
        raise common.Malformed(f"there is no local or remote tracking branch {name}")

    def change(current: Snapshot) -> dict[str, bytes]:
        record = current.review
        check_open(record, "base")
        if to == LOCAL + record["branch"]:
            raise common.Malformed(f"branch {record['branch']} cannot be reviewed against itself")
        if to == record["base"]:
            return {}
        moved = event("base", by, **{"from": record["base"], "to": to})
        return {"review.json": dump(record | {"base": to})} | appended(current.files, CONVERSATION, moved)

    return {"version": update(place, by, "base", change), "base": to}


def change_product(place: Place, by: common.Writer, product: str, cat: issues.Catalog | None = None) -> dict:
    """Rule 118: gives the review another product, a product of the state repository named in full, in one commit with
    a product event in the conversation, on an open or a finished review alike, one of FACTS: it ends no approval and
    no ready signal, is news for no one, and moves the time of the review's last activity. The product it has already
    changes nothing. Answers the new version and the product."""
    issues.found_thing(catalog_of(cat), "product", issues.name_value(product))

    def change(current: Snapshot) -> dict[str, bytes]:
        record = current.review
        if record["product"] == product:
            return {}
        moved = event(PRODUCT, by, **{"from": record["product"], "to": product})
        return {"review.json": dump(record | {"product": product})} | appended(current.files, CONVERSATION, moved)

    return {"version": update(place, by, PRODUCT, change), "product": product}


def change_labels(place: Place, by: common.Writer, add: Sequence[str] = (), remove: Sequence[str] = ()) -> dict:
    """Rule 119: adds labels to the review at the end of its labels and takes labels out of them, in one commit with a
    labels event in the conversation that names those added and those taken out, on an open or a finished review
    alike, one of FACTS, as a change of product is. A label is any one line, whether or not the product offers it; the
    labels stand after the product in the record, which leaves them out when there are none. A label it holds already
    is not added again, and one it does not hold is refused when it is to be taken out; a change that adds and takes
    out nothing writes nothing. Answers the new version and the labels."""
    added, taken = issues.unique(map(issues.label_value, add)), issues.unique(map(issues.label_value, remove))
    if not added and not taken:
        raise common.Malformed("name a label to add or to take out")
    if set(added) & set(taken):
        raise common.Malformed(f"{issues.joined(sorted(set(added) & set(taken)))} cannot be added and taken out at once")
    after: list[str] = []

    def change(current: Snapshot) -> dict[str, bytes]:
        record = current.review
        held = list(record.get("labels", []))
        missing = [label for label in taken if label not in held]
        if missing:
            raise common.Refused(f"{issues.joined(missing)} is not among the labels of {place.shown}")
        new = [label for label in added if label not in held]
        after[:] = [label for label in held if label not in taken] + new
        if not new and not taken:
            return {}
        changed = ({"added": new} if new else {}) | ({"removed": taken} if taken else {})
        rest = [(key, value) for key, value in record.items() if key != "labels"]
        at = 1 + next(n for n, (key, _) in enumerate(rest) if key == "product")
        fields = dict(rest[:at] + ([("labels", after)] if after else []) + rest[at:])
        return {"review.json": dump(fields)} | appended(current.files, CONVERSATION, event(LABELS, by, **changed))

    return {"version": update(place, by, LABELS, change), "labels": after}


def register(place: Place, clone: Path, by: common.Writer) -> dict:
    """Rule 120: records the clone, the shared git directory of the folder the command runs in, as the clone of the
    review, as after its folder moved, in one commit register, on an open or a finished review alike, which changes
    no state, is news for no one and no activity. Which clone that is, is the user's: a clone that does not hold the
    review's branch is taken as any other, and the review then reads as one whose branch is gone. The clone it has
    already changes nothing. Answers the new version and the clone."""

    def change(current: Snapshot) -> dict[str, bytes]:
        record = current.review
        if record["clone"] == str(clone):
            return {}
        return {"review.json": dump(record | {"clone": str(clone)})}

    # The commit names the head and merge base that the clone recorded now gives.
    return {"version": update(replace(place, clone=clone), by, REGISTER, change), "clone": str(clone)}


def through_of(named: Mapping[str, str]) -> str | None:
    """The name a command posted a review ref commit through for the reviewer, rule 59, read from the commit's
    trailers: its Through trailer, which counts only beside the Role trailer reviewer, as an event's through is
    allowed only beside the role reviewer."""
    return named.get("Through") if named.get("Role") == common.REVIEWER else None


def poster(author: str, message: str) -> str:
    """The name a review ref commit counts as written by for wait: the name a command posted it through for the
    reviewer, or else its author."""
    return through_of(common.trailers(message)) or author


def own_last(place: Place, caller: str) -> str:
    """The caller's newest commit on the review, or the review's first commit when the caller made none."""
    chain = git.authored(place.store, head_of(place))
    return last_own(chain, caller) or chain[0][0]


def last_own(chain: list[tuple[str, str, str]], caller: str) -> str | None:
    """The newest commit that caller wrote, as poster reads it, of a chain as git.authored gives it, oldest first; a
    migration is no one's. None when caller wrote none."""
    own = [sha for sha, author, message in chain if poster(author, message) == caller and message.partition(" ")[0] != MIGRATE]
    return own[-1] if own else None


def answered(git_dir: Path, version: str, threads: Sequence[Mapping], caller: str) -> set[str]:
    """Rules 152 and 154: the resolved threads among those given, of the review ref or comments ref in git_dir at the
    commit version, whose last message is another name's than caller's, as show -u reads a name, and came after the
    caller's last write there: past the length of the thread's log at that commit, which one batch reads, every event
    counting where the thread is newer than that commit. None for a caller who never wrote there, to whom nothing can
    have been answered. Commits are compared by the order of the ref's history, never by their times."""
    resolved = [thread for thread in threads if thread["state"] == "resolved"]
    last = None if not resolved else last_own(git.authored(git_dir, version), caller)
    if last is None:
        return set()
    logs = git.read_blobs(git_dir, [f"{last}:{thread_file(thread['id'])}" for thread in resolved])
    found = set()
    for thread, before in zip(resolved, logs, strict=True):
        events = thread["events"]
        said = [at for at, item in enumerate(events) if item["type"] == "message"]
        if said and said[-1] >= len(parse_events(before)) and events[said[-1]].get("through", events[said[-1]]["author"]) != caller:
            found.add(thread["id"])
    return found


def check_version(place: Place, version: str) -> None:
    if not in_chain(place.store, version, head_of(place)):
        raise common.Refused(f"{version} is no version of {place.shown}; show prints the current one")


def in_chain(git_dir: Path, version: str, head: str | None) -> bool:
    """Whether version names a commit of the chain that ends at head by its full id; no commit is when there is no
    head."""
    return head is not None and bool(common.COMMIT.fullmatch(version)) and git.is_ancestor(git_dir, version, head)


def arrived(git_dir: Path, before: str | None, after: str) -> dict:
    """What a commit on a review ref added to the one before it, or a first commit, before None, to nothing: thread
    events, edits, a description and a state."""
    paths = [path for _, path in git.changed_paths(git_dir, before, after)]
    old = dict.fromkeys(paths) if before is None else dict(zip(paths, git.read_blobs(git_dir, [f"{before}:{p}" for p in paths]), strict=True))
    new = dict(zip(paths, git.read_blobs(git_dir, [f"{after}:{p}" for p in paths]), strict=True))
    threads = []
    for tid in sorted(ids_under(new, "threads/", ".jsonl")):
        events = parse_events(new[thread_file(tid)])
        threads.append({"id": tid, "anchor": anchor_of_thread(events), "events": events[len(parse_events(old[thread_file(tid)])) :]})
    edits = []
    for eid in sorted(ids_under(new, "edits/", ".json")):
        patch = new.get(f"edits/{eid}.patch")
        edits.append({"id": eid, **json.loads(new[f"edits/{eid}.json"] or b"{}"), "patch": None if patch is None else patch.decode(errors="replace")})
    description = new.get(DESCRIPTION)
    records = [json.loads(data) for data in (old.get("review.json"), new.get("review.json")) if data is not None]
    ended = len(records) == 2 and records[0]["state"] != records[1]["state"]
    return {
        "threads": threads,
        "edits": edits,
        "description": None if description is None else description.decode(errors="replace"),
        "state": records[1]["state"] if ended else None,
    }


def news(place: Place, since: str | None, caller: str, head: str | None = None) -> list[dict]:
    """Each commit of the chain of the place's ref that ends at head, its newest commit when head is None, after
    since, or from its first without since, that another name than caller wrote, as poster reads it, with what it
    added, and a Done by anyone: two sessions can share a name, so the one that waits cannot always be told from the
    one that ended the review. A migration and a note are no news."""
    found = []
    before = since
    for sha, author, message in git.authored(place.store, head_of(place) if head is None else head, since):
        subject = message.partition("\n")[0]
        action = subject.partition(" ")[0]
        if action not in NO_NEWS and (poster(author, message) != caller or action == "done"):
            found.append({"commit": sha, "subject": subject} | arrived(place.store, before, sha))
        before = sha
    return found


@dataclass(frozen=True)
class Change:
    """One commit of a review ref: its id, its author, its committer time in seconds since the epoch, the action its
    message names, the side its Role trailer records, None for a commit written before writes recorded their side and
    for a migration, the branch head its Head trailer records, None when the branch was gone or the commit was
    written before commits recorded it, and the name a command posted it through for the reviewer, as through_of
    reads it, None for every other commit."""

    sha: str
    author: str
    at: int
    action: str
    role: str | None
    head: str | None
    through: str | None

    def side(self, reviewers: list[str]) -> str:
        return side_of(self.author, self.role, reviewers)


def changes[K](git_dir: Path, tips: Mapping[K, str]) -> dict[K, list[Change]]:
    """Every commit of each review's ref, oldest first, by the key its tip is given under."""
    found = git.chains(git_dir, list(tips.values()))
    chains = {}
    for key, tip in tips.items():
        chain: list[Change] = []
        sha: str | None = tip
        while sha is not None:
            parent, author, at, message = found[sha]
            named = common.trailers(message)
            chain.append(Change(sha, author, at, message.partition(" ")[0], named.get("Role"), named.get("Head"), through_of(named)))
            sha = parent
        chains[key] = chain[::-1]
    return chains


def words(events: list[dict]) -> list[dict]:
    """A thread's events without its project, product, labels and base events and the marks needs input, which are no
    one's word in it: a mark belongs to its message, which may stand in another thread. The last of them is the
    thread's last word, which show -u reads."""
    return [e for e in events if e["type"] not in ("project", PRODUCT, LABELS, "base", NEEDS_INPUT)]


@dataclass(frozen=True)
class Approval:
    """The reviewer's latest Post all with the verdict approve in an open review: where its commit stands in the
    chain of the review's ref, and where its verdict stands in the conversation."""

    post: int
    verdict: int


def approval_of(record: dict, chain: list[Change], conversation: list[dict]) -> Approval | None:
    """The approval of an open review that its state is read from, rules 50 and 85, or None when it has none. Each
    Post all of the reviewer's is one commit named post that adds one verdict of theirs to the conversation, so their
    verdicts and those commits pair up in order; a history that other hands made so that they do not holds no
    approval."""
    if record["state"] != "open":
        return None
    reviewers = record["reviewers"]
    verdicts = [i for i, e in enumerate(conversation) if e["type"] == "verdict" and event_side(e, reviewers) == common.REVIEWER]
    posts = [i for i, c in enumerate(chain) if c.action == "post" and c.side(reviewers) == common.REVIEWER]
    approvals = [n for n, i in enumerate(verdicts) if conversation[i]["verdict"] == "approve"]
    if len(verdicts) != len(posts) or not approvals:
        return None
    return Approval(posts[approvals[-1]], verdicts[approvals[-1]])


def held_at(git_dir: Path, commits: list[str]) -> dict[str, tuple[bytes | None, str | None]]:
    """The description and the base that each commit of a review ref holds, read in one git call, each None where the
    commit holds no such thing."""
    found = iter(git.read_blobs(git_dir, [f"{sha}:{path}" for sha in commits for path in (DESCRIPTION, "review.json")]))
    held = {}
    for sha in commits:
        description, record = next(found), next(found)
        try:
            base = json.loads(record or b"")["base"]
        except (ValueError, TypeError, KeyError):
            base = None
        held[sha] = (description, base)
    return held


def status_of(record: dict, description: bytes | None, chain: list[Change], conversation: list[dict], head: str | None, held: Mapping[str, tuple[bytes | None, str | None]]) -> str | None:
    """The state of an open review, rules 50 and 85: approved while the review holds an approval, as approval_of finds
    it, the branch's head is the head that its Post all recorded, the description and the base are those its commit
    holds, and no message with the mark needs input came after its verdict, by either side; ready while approved and
    the author's side gave the ready signal after that Post all; needs input otherwise. So what the approving Post all
    wrote itself is part of the approval, a message without the mark ends nothing, a later Post all with the verdict
    comment among them, and neither does a description or a base that is changed and then changed back.
    description is the description now, conversation holds the conversation's events, head is the branch's head now,
    None when the branch is gone, and held what commits hold as held_at reads it, the approving Post all's among them.
    An approval holds only for a head, so a Post all that recorded none approves nothing. A finished review has no
    state."""
    if record["state"] != "open":
        return None
    approval = approval_of(record, chain, conversation)
    if approval is None:
        return NEEDS_INPUT
    approving, after = chain[approval.post], chain[approval.post + 1 :]
    marked = any(e["type"] == NEEDS_INPUT for e in conversation[approval.verdict + 1 :])
    if approving.head is None or approving.head != head or marked or held.get(approving.sha) != (description, record["base"]):
        return NEEDS_INPUT
    reviewers = record["reviewers"]
    return READY if any(c.action == READY and c.side(reviewers) == common.AGENT for c in after) else APPROVED


def recorded_status(where: Path, tip: str, record: dict) -> str | None:
    """The state of an open review as its ref records it, read in the store alone, rule 111: status_of with the branch
    head that the ref's newest commit names in the place of the head of the branch in the clone, so that it says where
    the review stood after that commit. None for a finished review. It trusts the record and the conversation to hold
    what format 8 holds, as every reader of a review does."""
    if record["state"] != "open":
        return None
    chain = changes(where, {tip: tip})[tip]
    description, conversation = git.read_blobs(where, [f"{tip}:{DESCRIPTION}", f"{tip}:{thread_file(CONVERSATION)}"])
    events = parse_events(conversation)
    approval = approval_of(record, chain, events)
    held = {} if approval is None else held_at(where, [chain[approval.post].sha])
    return status_of(record, description, chain, events, chain[-1].head, held)


def new_of(record: dict, chain: list[Change], drafted: list[int], branch: list[int], head: str | None) -> dict[str, int]:
    """What is new for the reviewer in an open review since their last write on it, any commit of the reviewer's side
    that is no project change, no note, no migration and none of FACTS, rule 51: each reason with the time it is new
    since, in the order unreviewed, messages, commits, updated, ready, drafts. A message a command posted for the
    reviewer is their word and no look, rule 59: messages count from the reviewer's last write of either kind, and the
    other reasons from their last write of their own. Before the reviewer's first write of their own the review is
    unreviewed, which stands for everything the author's side did, and only drafts can be new beside it. The branch is
    new when its head is another than the one that write recorded, since the first branch commit at or after the
    write, or since the write when the head moved without one; a branch gone then and now is nothing new. The ready
    signal is new while it is the author's side's newest write, none of FACTS counted, rules 118 to 120. drafted holds
    the times of the reviewer's drafts, branch the committer times of the commits from the merge base to the head, in
    seconds since the epoch, and head the branch's head now. A finished review has nothing new."""
    if record["state"] != "open":
        return {}
    reviewers = record["reviewers"]
    found: dict[str, int] = {}
    written = [i for i, c in enumerate(chain) if c.side(reviewers) == common.REVIEWER and c.action not in NO_WRITE]
    looked = [i for i in written if chain[i].through is None]
    if not looked:
        found["unreviewed"] = common.seconds(record["opened"])
    else:
        last = chain[looked[-1]]
        theirs = [c for c in chain[looked[-1] + 1 :] if c.side(reviewers) == common.AGENT and c.action not in (MIGRATE, *FACTS)]
        unanswered = [c for c in chain[written[-1] + 1 :] if c.side(reviewers) == common.AGENT]
        times = {
            "messages": [c.at for c in unanswered if c.action in MESSAGES],
            "commits": [min([at for at in branch if at >= last.at], default=last.at)] if head != last.head else [],
            "updated": [c.at for c in theirs if c.action in UPDATES],
            "ready": [theirs[-1].at] if theirs and theirs[-1].action == READY else [],
        }
        found |= {reason: min(when) for reason, when in times.items() if when}
    if drafted:
        found["drafts"] = min(drafted)
    return found


def branch_times(git_dir: Path, between: Span) -> list[int]:
    """The committer time of each commit of the branch in the span, from the merge base to the head."""
    return git.committer_times(git_dir, between.start, between.head) if between.start and between.head else []


def state_of(git_dir: Path, current: Snapshot, chain: list[Change], between: Span) -> str | None:
    """The state of the review at the commit current, whose ref's commits up to it are chain and whose span is
    between, rules 50 and 85."""
    conversation = current.threads().get(CONVERSATION, [])
    approval = approval_of(current.review, chain, conversation)
    held = held_at(git_dir, [] if approval is None else [chain[approval.post].sha])
    return status_of(current.review, current.files.get(DESCRIPTION), chain, conversation, between.head, held)


def ready(place: Place, by: common.Writer) -> dict:
    """The ready signal of the author's side, rule 52: one ready event in the conversation of an approved review. A
    review that is ready already changes nothing, and any other is refused, and so is every review while its clone is
    missing, rule 120."""

    def change(current: Snapshot) -> dict[str, bytes]:
        check_open(current.review, READY)
        clone = code_of(place, current.review)
        found = state_of(place.store, current, changes(place.store, {place.ref: current.commit})[place.ref], span(clone, current.review))
        if found == READY:
            return {}
        if found != APPROVED:
            raise common.Refused(f"{place.shown} needs input; the ready signal is given on a review that is approved, and refused on any other")
        return appended(current.files, CONVERSATION, event(READY, by))

    return {"version": update(place, by, READY, change)}


def acted_at(chain: list[Change]) -> int:
    """When the newest commit of the review ref that is no migration and no run specification was made, the review's
    own last write, rules 46 and 73."""
    return next(c.at for c in reversed(chain) if c.action not in NO_ACTIVITY)


def drafted_times(opening: str) -> list[int]:
    """When each of the reviewer's drafts on the review was made or last changed, in seconds since the epoch."""
    path = drafts_file(opening)
    try:
        drafts = json.loads(path.read_text(encoding="utf-8"))
        written = int(path.stat().st_mtime)
    except FileNotFoundError:
        return []
    # Drafts kept before they carried a time count from the last write of their file.
    return [common.seconds(d["at"]) if "at" in d else written for d in drafts]


def listed(where: Path, cat: issues.Catalog, tips: Mapping[str, str], records: Mapping[str, dict]) -> dict[str, dict]:
    """The listing's entry of each review given by name with its tip and its record, rules 111, 120 and 121: its ref,
    commits and files read in the store, its branch and the commits of the code in the clone its record names, and
    what names it in the catalog. Read with a few git calls for all of them, one of them for what the approving Post
    all of every open review holds, a few for each clone and two for each open review whose branch is there. A
    review whose clone is missing reads as one whose branch is gone. A review one of whose files cannot be read, as
    listed_parts reads them, is the entry of its name and of that refusal, and the others are listed all the same.
    Its activity is the newest of its newest commit that moves it, its branch head, its drafts and, rule 271, the
    newest attach of a file to it."""
    if not tips:
        return {}
    attached = assets.attached(where)
    chains = changes(where, tips)
    folders = ("threads", "edits", "notes")
    trees = git.tree_entries(where, [f"{tip}:{folder}" for tip in tips.values() for folder in folders])
    contents: list[dict[str, str]] = []
    for i, tip in enumerate(tips.values()):
        thread_tree, edit_tree, note_tree = (trees[len(folders) * i + n] or {} for n in range(len(folders)))
        contents.append({DESCRIPTION: f"{tip}:{DESCRIPTION}"} | {f"threads/{k}": v for k, v in thread_tree.items()} | {f"edits/{k}": v for k, v in edit_tree.items() if k.endswith(".json")} | {f"notes/{k}": v for k, v in note_tree.items()})
    blobs = iter(git.read_blobs(where, [blob for files in contents for blob in files.values()]))
    files = {name: {path: next(blobs) or b"" for path in found} for name, found in zip(tips, contents, strict=True)}
    clones = {name: Path(record["clone"]) for name, record in records.items()}
    present = {clone: git.is_repository(clone) for clone in set(clones.values())}
    branches = {clone: git.refs(clone, *BRANCHES) if there else {} for clone, there in present.items()}
    heads: dict[str, str | None] = {}
    for name, record in records.items():
        kept = recorded(record)
        heads[name] = kept[1] if kept is not None else branches[clones[name]].get(LOCAL + record["branch"])
    times = {clone: git.commit_times(clone, sorted({head for name in tips if clones[name] == clone and (head := heads[name])})) if there else {} for clone, there in present.items()}
    parts: dict[str, tuple[dict[str, list[dict]], list[dict], list[dict]]] = {}
    entries: dict[str, dict] = {}
    for name, found in files.items():
        try:
            parts[name] = listed_parts(Place(where, ref(name), f"review {name}", clones[name] if present[clones[name]] else None), found)
        except common.Refused as refused:
            entries[name] = {"name": name, "refused": str(refused)}
    approvals = {name: approval_of(records[name], chains[name], parts[name][0].get(CONVERSATION, [])) for name in parts}
    held = held_at(where, [chains[name][approval.post].sha for name, approval in approvals.items() if approval is not None])
    for name, (threads, edits, notes) in parts.items():
        tip, record, chain, found, clone = tips[name], records[name], chains[name], files[name], clones[name]
        head = heads[name] if heads[name] in times[clone] else None
        drafted = drafted_times(chain[0].sha)
        branch: list[int] = []
        if record["state"] == "open" and head is not None and record["base"] in branches[clone]:
            branch = branch_times(clone, Span(git.merge_base(clone, branches[clone][record["base"]], head), head))
        new = new_of(record, chain, drafted, branch, head)
        added = attached.get(f"reviews/{name}")
        entries[name] = {
            "name": name,
            "opening": chain[0].sha,
            "version": tip,
            "head": head,
            "title": record["title"],
            "branch": record["branch"],
            "base": record["base"],
            "state": record["state"],
            "author": record["author"],
            "product": issues.product_ref(cat, record["product"]),
            "labels": record.get("labels", []),
            "projects": issues.all_projects_of(cat, name),
            "partOf": issues.review_part_of(cat, name),
            "clone": {"path": record["clone"], "missing": not present[clone]},
            **({"formerly": record["formerly"]} if "formerly" in record else {}),
            "opened": record["opened"],
            "finished": None if record["state"] == "open" else record["finished"],
            "activity": common.iso(max([acted_at(chain), *([times[clone][head]] if head else []), *drafted, *([common.seconds(added.at)] if added else [])])),
            "openThreads": sum(1 for tid, events in threads.items() if tid != CONVERSATION and thread_state(events) == "open"),
            "drafts": len(drafted),
            "pendingEdits": sum(1 for edit in edits if edit["state"] == "pending"),
            "status": status_of(record, found[DESCRIPTION], chain, threads.get(CONVERSATION, []), head, held),
            "new": list(new),
            "newSince": common.iso(min(new.values())) if new else None,
            "noteCount": len(notes),
            "newestNote": newest_note(notes),
        }
    return entries


def listed_parts(place: Place, files: Mapping[str, bytes]) -> tuple[dict[str, list[dict]], list[dict], list[dict]]:
    """What the listing reads of the files of a review's tip: the threads, by id, the records of its edits and its
    notes, each a JSON object, and refused in words that name the review and the file where one is none."""
    logs = {path.removeprefix("threads/").removesuffix(".jsonl"): data for path, data in sorted(files.items()) if path.startswith("threads/") and path.endswith(".jsonl")}
    threads = {tid: thread_log(place, tid, data) for tid, data in logs.items()}
    edits = [record_in(place, data, f"record of edit {path.removeprefix('edits/').removesuffix('.json')}") for path, data in sorted(files.items()) if path.startswith("edits/")]
    return threads, edits, notes_of(place, files)


def thread_log(place: Place, tid: str, data: bytes | None) -> list[dict]:
    """The events of thread tid's log, each line a JSON object, refused in words that name the review and the thread
    where a line is none."""
    events = []
    for n, line in enumerate((data or b"").split(b"\n"), start=1):
        if line.strip():
            found = issues.record_object(line)
            if found is None:
                raise common.Refused(f"{place.shown} holds a thread {tid} whose line {n} is no JSON object")
            events.append(found)
    return events


def listing(cat: issues.Catalog | None = None) -> dict:
    """Rules 114 and 115: the entry of every review of the state repository, as listed gives it, of the review refs the
    catalog read, in the order git lists them. A ref that is no review this version reads is an entry of its name and
    of the refusal that reading it gives, and the others are listed all the same."""
    cat = catalog_of(cat)
    where = store.repository()
    if where is None:
        return {"reviews": []}
    names = list(cat.tips)
    records = records_of(where, cat.tips)
    read = {name: record for name, record in records.items() if isinstance(record, dict)}
    entries = listed(where, cat, {name: cat.tips[name] for name in read}, read)
    return {"reviews": [entries[name] if name in entries else {"name": name, "refused": f"review {name} {records[name]}"} for name in names]}


def listing_version() -> dict:
    """What a page compares to learn that the listing changed, rule 19: a digest of what the listing is made of, main
    and the review refs of the state repository and its screen names, each clone a review's record names with whether
    git reads a repository there and, for one that an open review names, its branch refs, and the reviewer's drafts
    files with their times of last write, which drafts without a time of their own count from."""
    digest = hashlib.sha256()
    where = store.repository()
    if where is not None:
        heads = git.refs(where, store.MAIN, PREFIX)
        names = common.settings([common.WEBUSER, common.CLIUSER, "user.name"])
        digest.update(json.dumps([sorted(heads.items()), sorted(names.items())]).encode() + b"\n")
        records = records_of(where, {name.removeprefix(PREFIX): tip for name, tip in heads.items() if name.startswith(PREFIX)})
        wanted: dict[str, bool] = {}
        for record in records.values():
            if isinstance(record, dict):
                wanted[record["clone"]] = wanted.get(record["clone"], False) or record["state"] == "open"
        for clone, live in sorted(wanted.items()):
            present = git.is_repository(Path(clone))
            refs = git.refs(Path(clone), *BRANCHES) if present and live else {}
            digest.update(json.dumps([clone, present, sorted(refs.items())]).encode() + b"\n")
    folder = common.state_dir() / "drafts"
    for file in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        digest.update(json.dumps([file.name, file.stat().st_mtime_ns]).encode() + file.read_bytes() + b"\n")
    return {"version": digest.hexdigest()[:16]}


def seen_commits(git_dir: Path | None, between: Span, seen_head: str | None) -> set[str]:
    """The commits of the review that the head the reviewer last saw does not reach, every one when that head is
    unknown or gone, rule 20; none while the clone, git_dir, is missing."""
    if git_dir is None or between.start is None or between.head is None:
        return set()
    known = seen_head is not None and git.object_type(git_dir, seen_head) == "commit"
    return git.unseen(git_dir, between.start, between.head, seen_head if known else None)


def after_seen(chain: list[Change], seen_version: str | None) -> list[Change]:
    """The commits of the review ref after the version the reviewer last saw, every one when it is none of the
    review's."""
    shas = [c.sha for c in chain]
    return chain[shas.index(seen_version) + 1 :] if seen_version in shas else chain


def news_view(place: Place, seen_version: str | None, seen_head: str | None) -> dict:
    """How many branch commits, and actions of the agent's side, are new since the reviewer last saw the review,
    rule 20; a migration and a note are none."""
    chain = changes(place.store, {place.ref: head_of(place)})[place.ref]
    (data,) = git.read_blobs(place.store, [f"{chain[-1].sha}:review.json"])
    record = readable(place, record_of(place, data or b""))
    actions = [c for c in after_seen(chain, seen_version) if c.action not in NO_NEWS and c.side(record["reviewers"]) == common.AGENT]
    return {"commits": len(seen_commits(place.clone, span(place.clone, record), seen_head)), "actions": len(actions)}


def language_of(path: str) -> str:
    return LANGUAGES.get(PurePosixPath(path).suffix.lower(), "plaintext")


def changed_files(git_dir: Path | None, between: Span, path: str | None = None) -> list[dict]:
    """The files that differ between the merge base and the head, or only the one path when it is named, each with
    the objects of its two sides, rule 331; none while the clone, git_dir, is missing."""
    if git_dir is None or between.start is None or between.head is None:
        return []
    paths = git.changed_paths(git_dir, between.start, between.head, path)
    asked = [(commit, changed) for _, changed in paths for commit in (between.start, between.head)]
    sides = git.read_blobs(git_dir, [f"{commit}:{changed}" for commit, changed in asked])
    held = [side for status, _ in paths for side in (status != "A", status != "D")]
    ids = blobs_of(git_dir, asked, held)
    sections = iter(git.patch_sections(git_dir, between.start, between.head, path))
    files = []
    for i, (status, changed) in enumerate(paths):
        rows = [row["type"] for section in [next(sections, "") for _ in range(2 if status == "T" else 1)] for hunk in parse_hunks(section) for row in hunk["lines"]]
        binary = any(is_binary(data) for data in sides[2 * i : 2 * i + 2] if data is not None)
        added, removed_lines = (0, 0) if binary else (rows.count("+"), rows.count("-"))
        files.append(
            {
                "path": changed,
                "status": status,
                "additions": added,
                "deletions": removed_lines,
                "binary": binary,
                "language": language_of(changed),
                "blobs": {"base": ids[2 * i], "head": ids[2 * i + 1]},
            }
        )
    return files


def blobs_of(git_dir: Path, asked: list[tuple[str, str]], held: list[bool]) -> list[str | None]:
    """The id of the object at each (commit, path) asked, read in one batch, None where the commit holds nothing there.
    A submodule names a commit that the clone does not hold, which the batch cannot name, so a path that held says is
    there and the batch did not name is read from the tree of its folder."""
    ids = [None if found is None else found[0] for found in git.object_ids(git_dir, [f"{commit}:{path}" for commit, path in asked])]
    lacking = [n for n, sha in enumerate(ids) if sha is None and held[n]]
    folders = [f"{asked[n][0]}:{asked[n][1].rpartition('/')[0]}" for n in lacking]
    for n, entries in zip(lacking, git.tree_modes(git_dir, folders), strict=True):
        entry = None if entries is None else entries.get(asked[n][1].rpartition("/")[2])
        ids[n] = None if entry is None else entry[1]
    return ids


def held_paths(threads: list[dict], drafts: list[dict], edits: list[dict]) -> set[str]:
    """The files that hold something of the review on them, rule 88: a thread, resolved or outdated alike, a drafted
    thread, a pending edit, a drafted edit and a drafted withdraw of an edit."""
    paths = {t["anchor"]["path"] for t in threads if t["anchor"] is not None and "path" in t["anchor"]}
    paths |= {e["path"] for e in edits if e["state"] == "pending"}
    of_edit = {e["id"]: e["path"] for e in edits}
    return paths | {path for draft in drafts if isinstance(path := drafted_path(draft, of_edit), str)}


def drafted_path(draft: dict, of_edit: Mapping[str, str]) -> object:
    """The file a draft is on, or a value that is no text when the draft names no file: the drafts file can hold a
    draft that no check of the server lets in today."""
    kind, anchor, edit = draft.get("kind"), draft.get("anchor"), draft.get("edit")
    if kind == "thread" and isinstance(anchor, dict):
        return anchor.get("path")
    if kind == "edit":
        return draft.get("path")
    return of_edit.get(edit) if kind == "withdraw" and isinstance(edit, str) else None


def unchanged_files(git_dir: Path | None, between: Span, changed: list[dict], paths: set[str]) -> list[dict]:
    """The files among paths that the head holds and that do not differ between the merge base and the head, by
    path, rule 88; none when either end of the span or the clone, git_dir, is missing, as for the changed files."""
    if git_dir is None or between.start is None or between.head is None:
        return []
    asked = sorted(paths - {f["path"] for f in changed})
    found = git.read_blobs(git_dir, [f"{between.head}:{path}" for path in asked])
    return [unchanged_entry(path, data) for path, data in zip(asked, found, strict=True) if data is not None]


def unchanged_entry(path: str, data: bytes) -> dict:
    return {"path": path, "status": None, "additions": 0, "deletions": 0, "binary": is_binary(data), "language": language_of(path)}


def opened_threads(place: Place, current: Snapshot) -> dict[str, list[dict]]:
    """The threads of a commit of the review's ref in the order they were opened: by the commit of the ref's history
    that added each one's log, the oldest first, and those one commit added, as a Post all adds its drafts, in the
    order of their ids. Ids are random and an event's time counts whole seconds, so neither orders the threads by
    itself."""
    threads = current.threads()
    added = [path.removeprefix("threads/").removesuffix(".jsonl") for *_, paths in reversed(git.file_log(place.store, current.commit, ["threads"])) for status, path in paths if status == "A"]
    rank = {tid: n for n, tid in enumerate(dict.fromkeys(added))}
    return dict(sorted(threads.items(), key=lambda item: rank[item[0]]))


def threads_view(positions: Positions, threads: Mapping[str, list[dict]], reviewers: list[str]) -> list[dict]:
    """The threads, each with where its lines are at the head and where it sits there, and each event with the side
    that wrote it, read by the names reviewers holds for an event that recorded none."""
    found = []
    for tid, events in threads.items():
        anchor = anchor_of_thread(events)
        sits = {"position": None, "place": None} if anchor is None else positions.where(anchor)
        found.append(
            {
                "id": tid,
                "anchor": anchor,
                **sits,
                "outdated": anchor is not None and sits["position"] is None,
                "state": thread_state(events),
                "events": [e | {"role": event_side(e, reviewers)} for e in events],
            }
        )
    return found


def facts_of(place: Place, record: dict, cat: issues.Catalog) -> dict:
    """Rules 118 to 121: what the listing, the page and the command show of a review beside its record: its name, its
    product with its title, None for a title where the product is gone, its labels, its clone with whether it is
    missing, the projects and the issues that name it, all its projects, those through its issues among them, in the
    order of names, and, for a review a migration made, its name of before."""
    name = place.ref.removeprefix(PREFIX)
    return {
        "name": name,
        "product": issues.product_ref(cat, record["product"]),
        "labels": record.get("labels", []),
        "projects": issues.all_projects_of(cat, name),
        "partOf": issues.review_part_of(cat, name),
        "clone": {"path": record["clone"], "missing": place.clone is None},
        **({"formerly": record["formerly"]} if "formerly" in record else {}),
    }


def state_view(place: Place, current: Snapshot, cat: issues.Catalog | None = None) -> dict:
    """What the command shows of a review: its record and state, the facts that facts_of gives with the projects
    through its issues, description, notes, run specifications, threads, edits and version."""
    between = span(place.clone, current.review)
    cat = catalog_of(cat)
    return {
        "review": current.review,
        **facts_of(place, current.review, cat),
        "through": issues.projects_of(cat, place.ref.removeprefix(PREFIX))["through"],
        "status": state_of(place.store, current, changes(place.store, {place.ref: current.commit})[place.ref], between),
        "description": current.description,
        "version": current.commit,
        "head": between.head,
        "mergeBase": between.start,
        "notes": notes_of(place, current.files),
        "specs": specs_of(place, current.files),
        "threads": threads_view(Positions(place, current.commit, between), opened_threads(place, current), current.review["reviewers"]),
        "edits": current.edits(),
    }


def review_view(name: str, seen_version: str | None = None, seen_head: str | None = None, cat: issues.Catalog | None = None) -> dict:
    """One review named in full for the page, with what is new since the version and head the reviewer last saw, rule
    20, the facts that facts_of gives with the projects through its issues, and the labels its product offers, rule
    119. A review whose clone is missing shows no commits and no files, rule 120."""
    place = place_of(name)
    cat = catalog_of(cat)
    current = load(place)
    between = span(place.clone, current.review)
    positions = Positions(place, current.commit, between)
    commits = git.commits(place.clone, between.start, between.head) if place.clone is not None and between.start and between.head else []
    unseen = seen_commits(place.clone, between, seen_head)
    chain = changes(place.store, {place.ref: current.commit})[place.ref]
    drafts = read_drafts(chain[0].sha)
    threads = threads_view(positions, opened_threads(place, current), current.review["reviewers"])
    known = seen_version if seen_version in {c.sha for c in chain} else None
    before = git.read_blobs(place.store, [f"{known}:{thread_file(t['id'])}" for t in threads]) if known else [None] * len(threads)
    for thread, data in zip(threads, before, strict=True):
        thread["newEvents"] = len(thread["events"]) - len(parse_events(data))
    edited = sorted({e["path"] for e in current.edits() if e["state"] in ("pending", "taken")} | {str(d["path"]) for d in drafts if d.get("kind") == "edit"})
    at_head: dict[str, bytes | bool | None] = dict.fromkeys(edited, False) if place.clone is None else git.files_at(place.clone, between.head, edited)
    changed = changed_files(place.clone, between)
    return {
        "opening": chain[0].sha,
        "review": current.review,
        **facts_of(place, current.review, cat),
        "through": issues.projects_of(cat, name)["through"],
        "offered": issues.offered(cat, current.review["product"]),
        "status": state_of(place.store, current, chain, between),
        "description": current.description,
        "version": current.commit,
        "head": between.head,
        "mergeBase": between.start,
        "reviewer": common.webuser(),
        "draftsDigest": drafts_digest(drafts),
        "commits": [{"sha": sha, "subject": subject, "author": author, "at": at, "new": sha in unseen} for sha, subject, author, at in commits],
        "files": changed,
        "unchangedFiles": unchanged_files(place.clone, between, changed, held_paths(threads, drafts, current.edits())),
        "notes": notes_of(place, current.files),
        "specs": specs_of(place, current.files),
        "threads": threads,
        "edits": edits_view(current, at_head, between.head),
        "drafts": [draft_view(d, current.description, positions, at_head) for d in drafts],
    }


def edits_view(current: Snapshot, at_head: Mapping[str, bytes | bool | None], head: str | None) -> list[dict]:
    """The review's edits for the page: each with the file as it leaves it, when the review holds that, and each
    pending one and each one that pull took in with whether it is current. A pending edit is current while the file
    at the branch head is still what it was made on. One that pull took in is current while that holds and the head
    is still the commit pull ran on: it is in the worktree and waits for its commit. Rules 22 and 23."""
    edits = current.edits()
    for edit in edits:
        after = current.files.get(f"edits/{edit['id']}.text")
        if edit["change"] == "remove":
            edit["after"] = None
        elif after is not None:
            edit["after"] = after.decode()
        if edit["state"] in ("pending", "taken"):
            file, base = at_head.get(edit["path"], False), current.files.get(f"edits/{edit['id']}.base")
            edit["current"] = is_current(file, base) if edit["state"] == "pending" else awaits_commit(edit, file, base, head)
    return edits


def drafts_digest(drafts: list[dict]) -> str:
    return hashlib.sha256(json.dumps(drafts, sort_keys=True).encode()).hexdigest()[:16]


def version_view(name: str) -> dict:
    """What a page compares to learn that it shows an old state of the review named in full: the review's version,
    the span and the drafts, with the review's opening commit, under which the page keeps what it last showed of the
    review."""
    place = place_of(name)
    current = load(place)
    between = span(place.clone, current.review)
    opening = opening_of(place.store, current)
    return {"opening": opening, "version": current.commit, "head": between.head, "mergeBase": between.start, "drafts": drafts_digest(read_drafts(opening))}


def check_had(place: Place, current: Snapshot, version: str, between: Span) -> None:
    """Refuses a version, head or merge base that the review neither has nor had, rule 62. A version is the review
    ref's newest commit or one before it. A head is the branch head now, one of its ancestors, or one that a write on
    the review recorded; a head that was read and rebased away before any write recorded it is refused. A merge base is
    the one now, the one of the head named and the base now, or one that a write recorded. The review's whole history
    is read only for a state that the cheaper checks did not find, since nearly every request names the current one.
    Versions and what writes recorded are read in the store, heads and merge bases in the clone, rule 111; while the
    clone is missing, only what writes recorded, rule 120."""
    clone = place.clone
    now = span(clone, current.review)
    head, start = between.head, between.start
    if version == current.commit and head == now.head and start == now.start:
        return
    if version != current.commit and not git.is_ancestor(place.store, version, current.commit):
        raise common.Malformed(f"{version} is no version of the review")
    written: list[dict[str, str]] | None = None

    def recorded(name: str) -> set[str | None]:
        nonlocal written
        if written is None:
            written = [common.trailers(message) for *_, message in git.chains(place.store, [current.commit]).values()]
        return {t.get(name) for t in written}

    if head is not None and head != now.head and not (clone is not None and now.head and git.is_ancestor(clone, head, now.head)) and head not in recorded("Head"):
        raise common.Malformed(f"{head} is no head the review's branch has or had")
    if start is None or start == now.start:
        return
    base = None if clone is None else git.ref_commit(clone, current.review["base"])
    if not (clone is not None and head is not None and base is not None and git.merge_base(clone, base, head) == start) and start not in recorded("Merge-Base"):
        raise common.Malformed(f"{start} is no merge base the review has or had")


def place_view(place: Place, anchor: dict, version: str, between: Span) -> dict:
    """Where the lines of an anchor sit in the review as the page read it, its version, head and merge base, as a
    thread with that anchor would sit there, so that the page can draw a comment still being written beside them:
    rule 62. It writes nothing. An anchor on an object that is no commit, or on lines that its commit's text does not
    have, is malformed, as for a new thread, and so is one on the description whose commit is a commit of the clone,
    which is no version of the review; one on a commit that is gone from its repository, the clone for a file and the
    store for the description, rule 111, sits nowhere, and so does one on a file of a clone that is missing, rule
    120."""
    current = load(place)
    check_had(place, current, version, between)
    repos = [place.clone] if "path" in anchor else [place.store, place.clone]
    kind = next((found for repo in repos if repo is not None and (found := git.object_type(repo, anchor["commit"])) is not None), None)
    if kind not in (None, "commit"):
        raise common.Malformed(f"{anchor['commit']} names a {kind}, not a commit")
    if kind == "commit":
        anchored_lines(place, version, anchor)
    return Positions(place, version, between).where(anchor) | {"version": version, "head": between.head, "mergeBase": between.start}


def parse_hunks(patch: str) -> list[dict]:
    """The hunks of a one file patch, each line numbered on the sides it belongs to.

    A hunk takes exactly the lines its header counts, so an empty line inside it is context whose leading space
    git left out, and the patch's final newline is no line.
    """
    hunks: list[dict] = []
    old_no = new_no = old_left = new_left = 0
    for line in patch.split("\n"):
        if line.startswith("@@ "):
            ranges, _, header = line[3:].partition(" @@")
            old, new = ranges.split(" ")
            old_start, _, old_count = old[1:].partition(",")
            new_start, _, new_count = new[1:].partition(",")
            old_no, new_no = int(old_start), int(new_start)
            old_left, new_left = int(old_count or 1), int(new_count or 1)
            hunks.append(
                {
                    "oldStart": old_no,
                    "oldLines": old_left,
                    "newStart": new_no,
                    "newLines": new_left,
                    "header": header.strip(),
                    "lines": [],
                }
            )
        elif (old_left or new_left) and line[:1] in ("", " ", "+", "-"):
            kind = line[:1] or " "
            entry: dict = {"type": kind, "text": line[1:]}
            if kind != "+":
                entry["oldNo"] = old_no
                old_no += 1
                old_left -= 1
            if kind != "-":
                entry["newNo"] = new_no
                new_no += 1
                new_left -= 1
            hunks[-1]["lines"].append(entry)
    return hunks


def file_view(place: Place, path: str, at: Span | None = None) -> dict:
    """One file of the review between the merge base and head of at, or of the review now: a file it changes, or a
    file of the head it does not change, which reads the same on both sides and has no hunks, rule 88. Refused while
    the clone is missing, rule 120."""
    path = path_of(path)
    current = load(place)
    clone = code_of(place, current.review)
    between = at or span(clone, current.review)
    if between.start is None or between.head is None:
        raise common.NotFound(f"{place.shown} has no changes to show: its branch is gone, or its base is gone or shares no history with it")
    entry = next((f for f in changed_files(clone, between, path) if f["path"] == path), None)
    if entry is None:
        (data,) = git.read_blobs(clone, [f"{between.head}:{path}"])
        if data is None:
            raise common.NotFound(f"no such file at the head: {path}")
        text = None if is_binary(data) else data.decode(errors="replace")
        return unchanged_entry(path, data) | {"oldText": text, "newText": text, "hunks": []}
    if entry["binary"]:
        return entry | {"oldText": None, "newText": None, "hunks": []}
    old, new = git.read_blobs(clone, [f"{between.start}:{path}", f"{between.head}:{path}"])
    return entry | {
        "oldText": None if old is None else old.decode(errors="replace"),
        "newText": None if new is None else new.decode(errors="replace"),
        "hunks": parse_hunks(git.patch(clone, between.start, between.head, path, headings=True)),
    }


def blob_view(place: Place, path: str) -> dict:
    """Any file of the review's branch head, read whole; refused while the clone is missing, rule 120."""
    path = path_of(path)
    current = load(place)
    clone = code_of(place, current.review)
    head = span(clone, current.review).head
    data = git.read_blobs(clone, [f"{head}:{path}"])[0] if head else None
    if data is None:
        raise common.NotFound(f"no such file at the head: {path}")
    return {"path": path, "head": head, "language": language_of(path), "text": None if is_binary(data) else data.decode(errors="replace")}


# The kind of an entry of a tree by its mode; every other mode git writes is a file's.
TREE_KINDS = {"040000": "folder", "120000": "link", "160000": "submodule"}


def tree_view(place: Place, folder: str | None, head: str | None) -> dict:
    """Rules 129 to 131: one level of the tree of the head named, or of the review's head now, which for a finished
    review is the one it recorded, at the folder named, or at the top: its folders first, then its files, links and
    submodules, each group by the code points of the names. The head named is read as it is, without asking whether
    the review had it, and the clone alone is read, from one tree object; nothing is written. Refused while the clone
    is missing, rule 120, with no head named while the branch is gone, and where the head holds no folder there."""
    path = None if folder is None else path_of(folder)
    current = load(place)
    clone = code_of(place, current.review)
    if head is None:
        head = span(clone, current.review).head
        if head is None:
            raise common.NotFound(f"{place.shown} has no branch head to show the files of: its branch is gone")
    (found,) = git.tree_modes(clone, [f"{head}:{path or ''}"])
    if found is None:
        raise common.NotFound(f"no such folder at the head: {path or ''}")
    kinds = {name: TREE_KINDS.get(mode, "file") for name, (mode, _) in found.items()}
    names = sorted(name for name, kind in kinds.items() if kind == "folder") + sorted(name for name, kind in kinds.items() if kind != "folder")
    return {"head": head, "path": path or "", "entries": [{"name": name, "path": name if path is None else f"{path}/{name}", "kind": kinds[name]} for name in names]}
