"""Comments on issues and projects: the threads on each issue and on each project, kept in a ref of its own in the
state repository, refs/coduck/comments/issues/NAME or refs/coduck/comments/projects/NAME, and never on main. The
ref's tree holds comments.json, which names the format and the thing, and the log of each thread, threads/ID.jsonl,
in the form of a review's threads. A thread is on the whole thing, or on lines of its file counted over the whole
file, header included, which it follows through main as a review's thread follows the lines of its branch. Every
write is one commit on the ref, the first a root commit, set by compare and swap, so that the ref only grows and no
comment is lost. A comment needs the thing's file on main, whether it can be read or not; the ref of a thing whose
file is gone is kept and shown nowhere. A comment moves no version of main, but it is the latest activity of the
thing it is on, rule 200, which issues.commented reads from the ref's newest commit. A ref this version cannot read,
by what its tree holds, is refused as a whole and repaired by nothing."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from coduck import common, git, issues, model, review
from coduck import state as store

# The format of comments.json, rule 353: from 2 a thread on lines names the text it was written on by its blob.
FORMAT = 2
PREFIX = issues.COMMENTS
KINDS = ("issue", "project")
# The kind of thing each folder of comments refs holds the comments of, as the routes and the refs name the folders.
FOLDERS = {issues.FOLDERS[kind]: kind for kind in KINDS}
QUOTE_LENGTH = 300
FIELDS = {"thread": {"body"}, "reply": {"thread", "body"}, "resolve": {"thread"}, "reopen": {"thread"}}
OPTIONAL = {"thread": {"anchor", "quote"}}
ANCHOR = ("startLine", "endLine", "blob")
EMPTY = "a message holds more than space"
CURRENT = "its blob must be a text the file had on main of the state repository, and its lines unchanged from there to main"
# Rule 353: a new thread on lines names the text by its blob, which a page of before sends no word of.
BY_COMMIT = "this page was loaded before this version of CoDuck and names the lines by a commit, not by the text they are on; load the page again and write the comment again"
THREAD_FILE = re.compile(r"threads/[0-9a-f]{8}\.jsonl")
# The one mode of every file CoDuck writes in a comments ref, which a write keeps since it writes every file so.
PLAIN = "100644"
NOT_PLAIN = {"100755": "an executable file"} | git.NOT_PLAIN
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[+-][0-9]{2}:[0-9]{2}|Z)")
# The fields of an event of each type besides type, author, role and at, which every event has.
EVENTS = {"open": {"through", "anchor", "lines", "quote"}, "message": {"through", "body"}, "resolve": set(), "reopen": set()}
EVERY = {"type", "author", "role", "at"}


def ref(kind: str, name: str) -> str:
    return f"{PREFIX}{issues.FOLDERS[kind]}/{name}"


def thing_of(refname: str) -> tuple[str, str]:
    """The kind and the name of the thing whose comments ref is named."""
    folder, _, name = refname.removeprefix(PREFIX).partition("/")
    return FOLDERS[folder], name


def place(kind: str, name: str) -> review.Place:
    """The thing's comments as the code of reviews reads them, rule 111: the state repository keeps their ref and is
    the clone too, since it holds the file their threads are on."""
    where = store.path()
    return review.Place(where, ref(kind, name), f"the comments on {kind} {name}", where)


def record(kind: str, name: str) -> dict:
    """What comments.json holds for the thing."""
    return {"format": FORMAT, "kind": kind, "name": name}


def is_record(data: bytes | None, kind: str, name: str) -> bool:
    """Whether comments.json holds the record of the thing in this version's format, and nothing else."""
    try:
        found = json.loads(data) if data is not None else None
    except (ValueError, RecursionError):
        return False
    # A JSON true reads as a Python value equal to 1, and so does 1.0, which the schema tells apart from the number.
    return isinstance(found, dict) and type(found.get("format")) is int and found == record(kind, name)


def is_name(value: object) -> bool:
    return isinstance(value, str) and common.SCREEN_NAME.fullmatch(value) is not None


def is_anchor(value: object) -> bool:
    """Whether an anchor is one a thread on lines of an issue's or a project's file has: lines that run forwards from
    1, on the new side, in the text named by its blob, rule 353, or, written before, at a commit, each by its full
    id."""
    if not isinstance(value, dict) or set(value) not in ({"path", "side", "startLine", "endLine", "blob"}, {"path", "side", "startLine", "endLine", "commit"}):
        return False
    folder, _, file = value["path"].partition("/") if isinstance(value["path"], str) else ("", "", "")
    start, end, named = value["startLine"], value["endLine"], value.get("blob", value.get("commit"))
    lines = all(type(n) is int and n >= 1 for n in (start, end)) and start <= end
    return folder in FOLDERS and file.endswith(".md") and issues.NAME.fullmatch(file.removesuffix(".md")) is not None and value["side"] == "new" and lines and isinstance(named, str) and common.COMMIT.fullmatch(named) is not None


def is_quote(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= QUOTE_LENGTH and "\n" not in value and "\r" not in value


def is_event(event: object) -> bool:
    """Whether a line of a thread's log, read as JSON, is an event in this version's format, as event.schema.json
    of the comments has it, and on lines that run forwards."""
    if not isinstance(event, dict) or not isinstance(event.get("type"), str) or event["type"] not in EVENTS:
        return False
    kind = event["type"]
    if not EVERY <= set(event) <= EVERY | EVENTS[kind]:
        return False
    if not is_name(event["author"]) or event["role"] not in (common.REVIEWER, common.AGENT) or not isinstance(event["at"], str) or not TIME.fullmatch(event["at"]):
        return False
    if "through" in event and (event["role"] != common.REVIEWER or not is_name(event["through"])):
        return False
    if kind == "message":
        return isinstance(event["body"], str) and bool(event["body"].strip())
    if kind == "open":
        lines = event.get("lines", [])
        paired = ("anchor" in event) == ("lines" in event) and ("quote" not in event or "anchor" in event)
        return paired and ("anchor" not in event or is_anchor(event["anchor"])) and isinstance(lines, list) and all(isinstance(line, str) for line in lines) and ("quote" not in event or is_quote(event["quote"]))
    return True


def is_event_line(line: bytes) -> bool:
    try:
        text = line.decode()
        return not text.strip() or is_event(json.loads(text))
    except (ValueError, RecursionError):
        return False


def problem_of(kind: str, name: str, entries: Mapping[str, tuple[str, str]], texts: Mapping[str, bytes | None]) -> str | None:
    """What makes a commit of the thing's comments ref one this version cannot read, from the entries of its tree by
    path with their modes and object ids, as files_of gives them, and the bytes of its plain files: anything but
    comments.json and the logs of threads, a file that is no plain file, a comments.json that is no record of the
    thing, or a line of a log that is no event. None when nothing does."""
    for path, (mode, _) in sorted(entries.items()):
        if path != "comments.json" and not THREAD_FILE.fullmatch(path):
            return f"it holds {path}, which is neither comments.json nor the log of a thread"
        if mode != PLAIN:
            return f"{path} is {NOT_PLAIN.get(mode, f'an entry of mode {mode}')}, not a plain file"
    if not is_record(texts.get("comments.json"), kind, name):
        return f"its comments.json is no record of {kind} {name} in format {FORMAT}"
    for path in sorted(path for path in entries if path != "comments.json"):
        for number, line in enumerate((texts.get(path) or b"").split(b"\n"), start=1):
            if not is_event_line(line):
                return f"line {number} of {path} is no event of a thread in format {FORMAT}"
    return None


class Unreadable(common.Refused):
    """A comments ref this version cannot read, refused as a whole; where the refusal answers a view, with the digest
    of the comments refs read with it, as the watch tells it."""

    def __init__(self, words: str, digest: str | None = None) -> None:
        super().__init__(words)
        self.digest = digest


def unreadable(kind: str, name: str, why: str) -> Unreadable:
    return Unreadable(f"the comments ref {ref(kind, name)} holds what this version cannot read: {why}")


def files_of(where: Path, commits: list[str]) -> list[dict[str, tuple[str, str]]]:
    """The entries of each commit's tree by path, with their modes and object ids, from one read of the trees: those
    at the top and those in the folder threads, each folder anywhere else as an entry of its own."""
    trees = git.tree_modes(where, [name for commit in commits for name in (f"{commit}:", f"{commit}:threads")])
    found = []
    for top, threads in zip(trees[0::2], trees[1::2], strict=True):
        entries = {path: entry for path, entry in (top or {}).items() if not (path == "threads" and threads is not None)}
        found.append(entries | {f"threads/{path}": entry for path, entry in (threads or {}).items()})
    return found


def tip(kind: str, name: str) -> str | None:
    """The newest commit of the thing's comments ref, or None while there is none."""
    where = store.repository()
    return None if where is None else git.ref_commit(where, ref(kind, name))


def read(kind: str, name: str) -> review.Snapshot | None:
    """The newest commit of the thing's comments ref with its files, or None while there is none; refused as a whole,
    with what is wrong, when this version cannot read it, which every read and write of the comments goes through."""
    return read_at(kind, name, tip(kind, name))


def read_at(kind: str, name: str, commit: str | None) -> review.Snapshot | None:
    """The commit of the thing's comments ref given, None for none, with its files, refused as read refuses it."""
    if commit is None:
        return None
    where = store.path()
    (entries,) = files_of(where, [commit])
    plain = {path: sha for path, (mode, sha) in entries.items() if mode == PLAIN}
    files = dict(zip(plain, git.read_blobs(where, list(plain.values())), strict=True))
    why = problem_of(kind, name, entries, files)
    if why is not None:
        raise unreadable(kind, name, why)
    return review.Snapshot(commit, plain, {path: data for path, data in files.items() if data is not None})


def catalog(cat: issues.Catalog | None) -> issues.Catalog:
    return issues.catalog(store.read(), stamps=False) if cat is None else cat


def text_line(thing: issues.Thing) -> int | None:
    """The line of the thing's file, counted from 1, where the text below its title starts, or None when it has no
    text, as Thing.text finds the text."""
    if thing.raw is None or not thing.text:
        return None
    found = issues.title_line(thing.raw, thing.header)
    after = thing.header.body if found is None else found[0] + 1
    rest = issues.split_lines(thing.raw, after)[1]
    return after + len(rest) - len(rest.lstrip("\n")) + 1


def waiting(thread: dict) -> bool:
    """Whether a thread is open and its last word is the agent side's, so that it waits on the reviewer."""
    said = review.words(thread["events"])
    return thread["state"] == "open" and bool(said) and said[-1].get("role") == common.AGENT


def view(kind: str, name: str, cat: issues.Catalog | None = None) -> dict:
    """The comments on a thing named in full, as the page and comments -j show them: the version of its ref, None
    before the first comment, the version of main, the path of the thing's file and the blob of its text at that
    main, which a new comment on its lines names, rule 353, the line its text starts on, and
    each thread by id, with where its lines are on main and where it sits there, its state, whether it waits on the
    reviewer, and its events; and the digest of every comments ref, as the watch tells it, from the same listing of
    the refs as the version, so that a page can tell a view older than what the watch told. A refusal of the ref
    carries that digest too."""
    cat = catalog(cat)
    thing = issues.found_thing(cat, kind, name)
    where = store.repository()
    heads = {} if where is None else git.refs(where, PREFIX)
    digest = issues.comments_digest(heads)
    try:
        current = read_at(kind, name, heads.get(ref(kind, name)))
    except Unreadable as refused:
        raise Unreadable(str(refused), digest) from None
    shown = []
    blob = text_blob(cat, thing)
    if current is not None:
        positions = review.Positions(place(kind, name), current.commit, review.Span(None, cat.version))
        for thread in review.threads_view(positions, current.threads(), []):
            opening = thread["events"][0] if thread["events"] else {}
            quote = {"quote": opening["quote"]} if "quote" in opening else {}
            sits = {key: thread[key] for key in ("position", "place", "outdated", "state")}
            shown.append({"id": thread["id"], "anchor": thread["anchor"], **quote, **sits, "waiting": waiting(thread), "events": thread["events"]})
    version = None if current is None else store.version_at(store.path(), current.commit)
    return {"version": version, "main": cat.main_version, "path": thing.path, "blob": blob, "textLine": text_line(thing), "digest": digest, "threads": shown}


def text_blob(cat: issues.Catalog, thing: issues.Thing) -> str | None:
    """Rule 353: the id git gives the thing's file at the commit of main the catalog read, the text a new comment on
    its lines names; None where there is no main."""
    if cat.version is None:
        return None
    (found,) = git.object_ids(store.path(), [f"{cat.version}:{thing.path}"])
    return None if found is None or found[1] != "blob" else found[0]


def thread_id(value: object) -> str:
    if not isinstance(value, str) or not review.ID.fullmatch(value):
        raise common.Malformed(f"not a thread id: {value!r}")
    return value


def anchor_of(value: object) -> dict:
    """Rule 353: the lines a thread is on, startLine to endLine of the thing's file, counted from 1, and the text of
    the file they were read in, by the full id git gives it as a blob. Lines named by a commit, as a page loaded
    before this version names them, are refused with words that say to load it again."""
    if isinstance(value, dict) and set(value) == {"startLine", "endLine", "commit"}:
        raise common.Malformed(BY_COMMIT)
    if not isinstance(value, dict) or set(value) != set(ANCHOR):
        raise common.Malformed("an anchor of a comment takes startLine, endLine and blob, and nothing else")
    start, end = value["startLine"], value["endLine"]
    if not all(type(n) is int and n >= 1 for n in (start, end)) or start > end:
        raise common.Malformed("an anchor's lines run from startLine to endLine, counted from 1")
    return {"startLine": start, "endLine": end, "blob": review.blob_of(value["blob"])}


def quote_of(value: object) -> str:
    quote = review.text_of(value, "quote")
    if not quote or len(quote) > QUOTE_LENGTH or "\n" in quote or "\r" in quote:
        raise common.Malformed(f"a quote is the words the reader selected, one line of 1 to {QUOTE_LENGTH} characters")
    return quote


def action_of(data: object) -> dict:
    """The action a request or a command names, checked for its shape: a new thread with its message, on the whole
    thing or with an anchor on lines of its file and then perhaps the words the reader selected there; a reply to a
    thread; resolve or reopen a thread."""
    if not isinstance(data, dict) or not isinstance(data.get("kind"), str) or data["kind"] not in FIELDS:
        raise common.Malformed(f"an action on comments is one of {', '.join(FIELDS)}")
    kind = data["kind"]
    given = set(data) - {"kind"}
    may = OPTIONAL.get(kind, set())
    if not FIELDS[kind] <= given <= FIELDS[kind] | may:
        also = f", and may take {', '.join(sorted(may))}" if may else ""
        raise common.Malformed(f"a {kind} action takes {', '.join(sorted(FIELDS[kind]))}{also}")
    if "quote" in given and "anchor" not in given:
        raise common.Malformed("a quote is of the lines a thread is on, so it comes with an anchor")
    parse: dict[str, Callable[[object], object]] = {"thread": thread_id, "body": lambda value: review.body_of(value, EMPTY), "anchor": anchor_of, "quote": quote_of}
    return {"kind": kind} | {field: parse[field](data[field]) for field in sorted(given)}


def outside(path: str, count: int, start: int, end: int) -> str:
    held = f"{count} line" if count == 1 else f"{count} lines"
    asked = f"line {start} is" if start == end else f"lines {start} to {end} are"
    return f"{path} has {held}; {asked} not in it"


def anchored(cat: issues.Catalog, thing: issues.Thing, given: dict) -> dict:
    """Rule 353: the anchor of a new thread on lines of the thing's file and a copy of those lines, which must be
    lines of the text the anchor's blob names, a text the file had on main."""
    if cat.version is None:
        raise common.Malformed(f"the anchor's blob {given['blob']} is no text that {thing.path} had; read it again and write on the text it has")
    anchor = {"path": thing.path, "side": "new", **given}
    lines = review.anchored_lines(place(thing.kind, thing.name), cat.version, anchor, lambda count: outside(thing.path, count, given["startLine"], given["endLine"]))
    return {"anchor": anchor, "lines": lines}


def check_current(kind: str, name: str, anchor: dict, main: str) -> None:
    """Refuses a new thread on lines of the thing's file that main, the commit it points at as the thread is written,
    changed since the anchor's commit, as a review refuses a thread that would be outdated at once; lines that only
    moved are taken, and the thread sits where they are now."""
    # Positions reads its second argument only for a thread on a review's description.
    review.check_current(review.Positions(place(kind, name), main, review.Span(None, main)), anchor, CURRENT)


def act(by: common.Writer, kind: str, name: str, action: dict, cat: issues.Catalog | None = None) -> dict:
    """Writes one action, as action_of gives it, on the comments of a thing named in full, by the writer, in one
    commit, and answers the new version of the ref and, for a new thread, its id. A thread on lines is checked
    against main as it is when the write is made, as write checks the thing's file."""
    cat = catalog(cat)
    thing = issues.found_thing(cat, kind, name)
    on = anchored(cat, thing, action["anchor"]) if "anchor" in action else {}
    inputs = {key: value for key, value in action.items() if key in ("thread", "body", "quote")} | on
    return write(by, kind, name, VERBS[action["kind"]], inputs)


# The word of each action on comments, the first of its commit's subject and the kind of its entry, rule 392.
VERBS = {"thread": "comment", "reply": "reply", "resolve": "resolve", "reopen": "reopen"}


def write(by: common.Writer, kind: str, name: str, verb: str, inputs: dict) -> dict:
    """Rules 381 and 392: one commit on the thing's comments ref, by the writer, of the action the verb names with
    its inputs, made on the ref's newest commit, or on nothing before the first, under the write lock: judged by its
    landing rule as the ref and main are then, refused at once where it does not land, needing the thing's file on
    main and, but for a new thread, the thread it names; then an entry of the log of actions, made durable before
    the ref moves, the commit made of it, and its mark. The ref is set by compare and swap, which under the lock
    only a hand can make fail: the entry, never answered, then leaves the log and the action is made again on what
    the hand left, with a new entry, refused where the ref is gone or holds a history without the commit read
    before, since then another hand replaced the comments. A resolve or a reopen of a thread in the state it sets
    already writes nothing. Answers the new version, and for a new thread its id."""
    where, refname, path = store.path(), ref(kind, name), f"{issues.FOLDERS[kind]}/{name}.md"
    seen: str | None = None
    failure = None
    with store.locked():
        for _ in range(common.ATTEMPTS):
            # Each try takes main and the comments as they are then, not as the operation read them at its start.
            heads = git.read_anew(where, [refname, store.MAIN])
            current = read_at(kind, name, heads.get(refname))
            main = store.main_in(where, heads)
            if not on_main(where, main, path):
                raise common.NotFound(f"there is no {kind} {name}")
            part = judged(kind, name, verb, inputs, current, main)
            if seen is not None and (current is None or not git.is_ancestor(where, seen, current.commit)):
                raise common.Refused(f"the comments on {kind} {name} were replaced while this was written; nothing is written")
            seen = None if current is None else current.commit
            if part is None:
                return {"version": None if current is None else store.version_at(where, current.commit)}
            shows = {"body": inputs["body"]} if "body" in inputs else None
            entry = store.entry(by, subject_of(kind, name, verb, part), [part], shows)
            store.logged(entry)
            commit = built(where, entry, part, current, True, main)
            try:
                git.update_ref(where, refname, commit, seen)
            except git.GitError as error:
                failure = error
                store.unlogged()
                common.pause()
                continue
            store.marked()
            return {"version": entry["id"]} | part["made"]
    raise common.Refused(f"could not update {refname}: {failure}")


def judged(kind: str, name: str, verb: str, inputs: dict, current: review.Snapshot | None, main: str) -> dict | None:
    """Rules 353 and 392: the part of an action on the thing's comments made now on current, the ref's commit or None
    before the first, and main: a new thread's id, made fresh, and its lines checked against main, a resolve's and a
    reopen's number of messages; refused where the thread it names is missing or its landing rule does not hold, and
    None where it lands as nothing."""
    files = {} if current is None else current.files
    made: dict = {}
    over: dict = {}
    if verb == "comment":
        if "anchor" in inputs:
            check_current(kind, name, inputs["anchor"], main)
        made["thread"] = review.fresh_id(review.ids_under(files, "threads/", ".jsonl"))
    elif review.thread_file(inputs["thread"]) not in files:
        raise common.NotFound(f"{kind} {name} has no thread {inputs['thread']}")
    if verb in ("resolve", "reopen"):
        over["messages"] = messages_in(files, inputs["thread"])
    landing = model.lands(model.Part(verb, inputs, over, made), now_of(kind, name, current, True))
    if landing.verdict == model.HELD:
        raise common.Refused(landing.reason or "")
    return None if landing.verdict == model.NOTHING else {"ref": ref(kind, name), "inputs": inputs, "over": over, "made": made}


def on_main(where: Path, main: str, path: str) -> bool:
    """Whether main holds the thing's file, read or not."""
    found = git.tree_entry(where, main, path)
    return found is not None and found[1] != "tree"


def anchor_on_main(where: Path, main: str | None, anchor: dict) -> dict:
    """Rule 353: the anchor a thread on lines of the thing's file writes where its part applies, main the commit of
    main there: as written where its text is a text of the file along main, from which every instance follows its
    lines alike; else, as after a replay that merged the file, moved to the file at main by review.moved_on_text."""
    found = None if main is None else git.tree_entry(where, main, anchor["path"])
    if main is None or found is None or found[1] != "blob" or anchor["blob"] == found[2] or anchor["blob"] in git.path_blobs(where, main, anchor["path"]):
        return anchor
    return review.moved_on_text(where, anchor, found[2])


def messages_in(files: Mapping[str, bytes], tid: str) -> int:
    """How many messages a thread holds, which a resolve and a reopen are made over, rule 392."""
    return sum(1 for event in review.parse_events(files.get(review.thread_file(tid))) if event["type"] == "message")


def subject_of(kind: str, name: str, verb: str, part: Mapping[str, Any]) -> str:
    """The subject of the commit of an action on the thing's comments, its first word the verb."""
    if verb == "comment":
        return f"comment on {kind} {name}"
    tid = part["inputs"]["thread"]
    return f"reply to thread {tid} of {kind} {name}" if verb == "reply" else f"{verb} thread {tid} of {kind} {name}"


def now_of(kind: str, name: str, current: review.Snapshot | None, file_on_main: bool) -> model.Comments:
    """Rule 392: the thing's comments as the landing rules read them: whether the ref exists, whether the thing's file
    is on main, and each thread's messages and state."""
    threads = {}
    for path, data in (current.files if current is not None else {}).items():
        if THREAD_FILE.fullmatch(path):
            events = review.parse_events(data)
            threads[path.removeprefix("threads/").removesuffix(".jsonl")] = {"messages": sum(1 for e in events if e["type"] == "message"), "resolved": review.thread_state(events) == "resolved", "ids": [], "applied": []}
    return model.Comments(f"{kind} {name}", current is not None, file_on_main, threads)


def built(where: Path, entry: Mapping[str, Any], part: Mapping[str, Any], current: review.Snapshot | None, file_on_main: bool, main: str | None = None) -> str:
    """Rules 353, 358, 389 and 392: the commit of the entry's part on the thing's comments made on current, the ref's
    commit or None before the first: judged by its landing rule, refused in the words of its reason where it does not
    land, and with its tree unchanged where it lands as nothing; its events at the entry's time by the entry's writer,
    a new thread under the id the entry made, its anchor on lines moved to the thing's file at main, the commit of
    main where it applies, where main's history lacks the text it was written on, as after a replay that merged it,
    the first comment making comments.json. The same entry on the same commit and main makes the same commit."""
    kind, name = thing_of(part["ref"])
    verb, inputs, by, at = entry["kind"], part["inputs"], store.writer_of(entry), entry["at"]
    landing = model.lands(model.Part(verb, inputs, part["over"], part["made"]), now_of(kind, name, current, file_on_main))
    if landing.verdict == model.HELD:
        raise common.Refused(landing.reason or "")
    files = {} if current is None else current.files
    changes: dict[str, bytes] = {}
    if landing.verdict == model.LANDS and verb == "comment":
        on = {key: inputs[key] for key in ("anchor", "lines", "quote") if key in inputs}
        if "blob" in on.get("anchor", {}):
            on["anchor"] = anchor_on_main(where, main, on["anchor"])
        first = {"comments.json": review.dump(record(kind, name))} if current is None else {}
        changes = first | review.appended(files, part["made"]["thread"], review.event("open", by, when=at, **on), review.event("message", by, when=at, body=inputs["body"]))
    elif landing.verdict == model.LANDS:
        event = review.event("message", by, when=at, body=inputs["body"]) if verb == "reply" else review.event(verb, by, when=at)
        changes = review.appended(files, inputs["thread"], event)
    blobs = ({} if current is None else dict(current.blobs)) | dict(zip(changes, git.hash_blobs(where, list(changes.values())), strict=True))
    message = store.message(subject_of(kind, name, verb, part), by, over=part["over"], made=entry)
    return git.commit_tree(where, git.write_tree(where, blobs), [] if current is None else [current.commit], message, by.name, dates=store.dates_of(at))


def replayed(where: Path, entry: dict, part: dict, parent: str | None) -> str:
    """Rules 353, 389 and 392: the commit of an entry's part on the comments of a thing made on the parent, as built
    makes it, the thing's file read on main as the replay has built it."""
    kind, name = thing_of(part["ref"])
    main, path = store.built_tip(store.MAIN), f"{issues.FOLDERS[kind]}/{name}.md"
    return built(where, entry, part, read_at(kind, name, parent), main is not None and on_main(where, main, path), main)


store.applier("comments", replayed)


def summary(cat: issues.Catalog | None = None) -> dict:
    """How many threads on each issue and each project are open, resolved, and open with the last word on the agent's
    side, with the digest of the comments refs that the watch gives too, from one listing of the refs, one read of
    their trees and one of their files. A thing whose file is gone from main is left out, and so is a ref that this
    version does not read."""
    where = store.repository()
    heads = {} if where is None else git.refs(where, PREFIX)
    found: dict = {"digest": issues.comments_digest(heads)} | {issues.FOLDERS[kind]: {} for kind in KINDS}
    if where is None or not heads:
        return found
    cat = catalog(cat)
    things = {}
    for refname, commit in heads.items():
        folder, _, name = refname.removeprefix(PREFIX).partition("/")
        kind = FOLDERS.get(folder)
        if kind is not None and name in cat.things[kind]:
            things[refname] = (kind, name, commit)
    listed = dict(zip(things, files_of(where, [commit for _, _, commit in things.values()]), strict=True))
    wanted = [(refname, path, sha) for refname, entries in listed.items() for path, (mode, sha) in entries.items() if mode == PLAIN and (path == "comments.json" or THREAD_FILE.fullmatch(path))]
    texts: dict[str, dict[str, bytes | None]] = {refname: {} for refname in things}
    for (refname, path, _), data in zip(wanted, git.read_blobs(where, [sha for _, _, sha in wanted]), strict=True):
        texts[refname][path] = data
    for refname, (kind, name, _) in things.items():
        if problem_of(kind, name, listed[refname], texts[refname]) is not None:
            continue
        for path, data in sorted(texts[refname].items()):
            if path != "comments.json":
                events = review.parse_events(data)
                state = review.thread_state(events)
                counts = found[issues.FOLDERS[kind]].setdefault(name, {"open": 0, "resolved": 0, "waiting": 0})
                counts[state] += 1
                counts["waiting"] += waiting({"state": state, "events": events})
    return found


def own_last(kind: str, name: str, caller: str) -> str | None:
    """The caller's newest commit on the thing's comments ref, as review.poster reads it, or None when the caller
    made none or there is no ref yet; refused as read refuses the ref."""
    current = read(kind, name)
    return None if current is None else review.last_own(git.authored(store.path(), current.commit), caller)


def check_version(kind: str, name: str, version: str) -> str:
    """Rule 352: the commit of the thing's comments ref that a version names, by an action id or a commit's id;
    refused where it names none, and for a ref read refuses."""
    current = read(kind, name)
    found = review.in_chain(store.path(), version, None if current is None else current.commit)
    if found is None:
        raise common.Refused(f"{version} is no version of the comments on {kind} {name}; comments prints the current one")
    return found


def news(kind: str, name: str, since: str | None, caller: str) -> tuple[str | None, list[dict]]:
    """The version of the thing's comments ref, None while there is none, and each commit after since, a commit, or
    every one without since, that another name than caller wrote, as review.news reads them; refused as read refuses
    the ref, at every poll of wait. A change of the thing's file on main is no news."""
    current = read(kind, name)
    if current is None:
        return None, []
    found = review.news(place(kind, name), since, caller, current.commit)
    return (store.version_at(store.path(), current.commit) if found else current.commit), found
