"""The log of actions, rules 380 to 385: actions.log in the state repository's folder, a write ahead log that holds
every write of this machine which the remote has not accepted yet, in the order they were made. A write enters it,
whole and durable, before it is applied to any ref, under the one write lock, write.lock beside it, which every
write of the server and of the commands, every write of the reviewer's drafts, of the registry and of the pins, the
pusher's acceptance and recovery take. Recovery runs first for every holder of the lock: it cuts a torn tail and
finishes a step that stopped between its record and its mark. This module alone reads or writes the file.

Each record is one line: the length of its payload in hex, a space, the SHA-256 of the payload in hex, a space, the
payload, JSON that names its kind and the log's format, and a newline. The first record is the header, which names
the state repository by the first commit of its main and the commit of every copy of the remote's refs. The records
are entry, taken, replayed, accepted, retried, held, dropped and the mark applied. The local ref of anything is its
copy under refs/fetched/ with the pending parts of the log applied, rule 383. The log imports neither state.py,
review.py nor comments.py: each registers, in APPLY, how a part of its family makes its commit."""

from __future__ import annotations

import email.utils
import fcntl
import hashlib
import json
import os
import re
import threading
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from coduck import common, git, names

FORMAT = 1
FILE = "actions.log"
NEW = "actions.log.new"
LOCK = "write.lock"
FETCHED = "refs/fetched/"
INCOMING = "refs/incoming/"
MAIN = "refs/heads/main"
REVIEWS = "refs/coduck/reviews/"
COMMENTS = "refs/coduck/comments/"
PINS = "refs/coduck/pins/"
KINDS = ("header", "entry", "taken", "replayed", "accepted", "retried", "held", "back", "dropped", "applied", "step")
# Rule 384, item 11: past this many records the log is written anew with its live entries alone.
REWRITE = 1000
# Rule 354: the key of an entry nobody asked for, as the head the server records, which a replay or recovery drops
# where it does not land, rather than holding it back for the user.
UNASKED = "unasked"
FRAME = re.compile(rb"([0-9a-f]{1,16}) ([0-9a-f]{64}) ")
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# How a part of each family of refs makes its commit on a parent, None for a ref that does not exist yet:
# (git_dir, entry, part, parent) -> commit, raising common.Refused, its words the reason, where the part does not
# land there. review.py, state.py, comments.py and pins.py register theirs as they load.
APPLY: dict[str, Callable[[Path, dict, dict, str | None], str]] = {}
# What a module does, by family, for an entry whose step recovery finishes, after its refs moved and before its
# mark, also where a ref held its commit already, as taking a Post all's drafts out: (entry) -> None, idempotent.
FINISHED: dict[str, Callable[[dict], None]] = {}
# What a module does, by family, for a held entry whose way back to drafts stopped before its drop: (entry) -> None,
# idempotent, as putting a held Post all's drafts back.
RESTORE: dict[str, Callable[[dict], None]] = {}
# What a module does, by family, for an entry a replay held back, after the refs moved and before the mark, also
# where recovery finishes that replay: (entry) -> None, idempotent, as joining a held open's drafts to the review
# that exists, rule 395.
HELD: dict[str, Callable[[dict], None]] = {}


class Broken(common.Refused):
    """Rule 384, item 2: a log that cannot be read stops every write of its state repository; reads go on."""


class HeldAgain(common.Refused):
    """Rule 390: a held entry tried again whose parts do not land now either; it is held again with these reasons."""

    def __init__(self, eid: str, reasons: Sequence[str]) -> None:
        super().__init__("; ".join(reasons))
        self.id = eid
        self.reasons = list(reasons)


def folder() -> Path:
    return common.repository_dir()


def path() -> Path:
    return folder() / FILE


def store() -> Path:
    return common.state_repository()


def stamp() -> object:
    """Rule 382: what moves with every write of any CoDuck process, read with no git: the log's file, which every
    write appends to and a rewrite replaces, by its inode, size and times, or None while there is none."""
    try:
        found = os.stat(path())
    except OSError:
        return None
    return found.st_ino, found.st_size, found.st_mtime_ns, found.st_ctime_ns


git.STAMP[0] = stamp


def family(ref: str) -> str | None:
    """The family of a ref of the state repository, by which APPLY knows how its parts make commits."""
    if ref == MAIN:
        return "main"
    if ref.startswith((REVIEWS, names.PREFIX)):
        return "review"
    if ref.startswith(COMMENTS):
        return "comments"
    if ref.startswith(PINS):
        return "pins"
    return None


def copy_of(ref: str) -> str:
    """Rule 383: the name of the remote's copy of a ref, refs/fetched/ and the ref after refs/."""
    return FETCHED + ref.removeprefix("refs/")


def incoming_of(ref: str) -> str:
    """Rule 386: the name of what the remote held of a ref when it was last seen, refs/incoming/ and the ref after
    refs/."""
    return INCOMING + ref.removeprefix("refs/")


def thing_of(ref: str) -> dict | None:
    """The thing a ref of the state repository holds, as kind and name, None for main and the pins."""
    if ref.startswith(REVIEWS):
        return {"kind": "review", "name": ref.removeprefix(REVIEWS)}
    if ref.startswith(names.PREFIX):
        found = names.name_of(ref)
        return None if found is None else {"kind": "review", "name": found}
    for kind, folder_name in (("issue", "issues/"), ("project", "projects/")):
        if ref.startswith(COMMENTS + folder_name):
            return {"kind": kind, "name": ref.removeprefix(COMMENTS + folder_name)}
    return None


# Reading the log.


@dataclass
class Record:
    number: int
    start: int
    end: int
    payload: dict


@dataclass
class Live:
    """An entry of the log as the records after it leave it: where it stands in the log's order, the refs of its
    parts the remote accepted, and, while it is held back, its reasons and when."""

    entry: dict
    order: int
    accepted: set[str] = field(default_factory=set)
    reasons: list[str] | None = None
    held_at: str | None = None
    gone: bool = False
    # What the refusal that held it back carried beyond its words, as a describe's merged text, and whether its way
    # back to drafts began.
    shows: dict | None = None
    back: bool = False

    @property
    def id(self) -> str:
        return self.entry["id"]

    def open_parts(self) -> list[dict]:
        """The parts the remote has not accepted."""
        return [part for part in self.entry["parts"] if part["ref"] not in self.accepted]

    @property
    def pending(self) -> bool:
        return not self.gone and self.reasons is None


@dataclass
class Log:
    """The log as the file holds it: its whole records, where a torn tail starts, None where there is none, and why
    it cannot be read, None where it can."""

    records: list[Record]
    size: int
    torn: int | None
    broken: str | None

    def live(self) -> dict[str, Live]:
        """Every entry the records leave in the log, by id, in the log's order."""
        found: dict[str, Live] = {}
        for record in self.records:
            payload = record.payload
            kind = payload["kind"]
            held = found.get(payload.get("id") or "")
            if kind == "entry":
                found[payload["entry"]["id"]] = Live(payload["entry"], record.number)
            elif kind == "accepted":
                for eid, ref, _ in accepted_parts(payload):
                    if eid in found:
                        found[eid].accepted.add(ref)
                        found[eid].gone = found[eid].gone or all(part["ref"] in found[eid].accepted for part in found[eid].entry["parts"])
            elif kind == "held" and held is not None:
                held.reasons, held.held_at, held.shows = list(payload["reasons"]), payload["at"], payload.get("shows")
            elif kind == "back" and held is not None:
                held.back = True
            elif kind == "retried" and held is not None:
                held.order, held.reasons, held.held_at, held.shows = record.number, None, None, None
            elif kind == "dropped" and held is not None:
                held.gone = True
            elif kind in ("replayed", "taken"):
                for eid, refs in payload.get("accepted", {}).items():
                    if eid in found:
                        found[eid].accepted.update(refs)
                        found[eid].gone = found[eid].gone or all(part["ref"] in found[eid].accepted for part in found[eid].entry["parts"])
                for eid, reasons in payload.get("held", {}).items():
                    if eid in found:
                        found[eid].reasons, found[eid].held_at, found[eid].shows = list(reasons), payload["at"], payload.get("shows", {}).get(eid)
                for eid in payload.get("dropped", []):
                    if eid in found:
                        found[eid].gone = True
            elif kind == "applied" and payload.get("alone"):
                for item in found.values():
                    if item.pending:
                        item.gone = True
        kept = [item for item in found.values() if not item.gone]
        return {item.id: item for item in sorted(kept, key=lambda item: item.order)}

    def copies(self) -> dict[str, str]:
        """The commit the records last put each copy at, by the name of the ref it copies."""
        found: dict[str, str] = {}
        for record in self.records:
            payload = record.payload
            if payload["kind"] in ("header", "replayed", "taken"):
                found.update(payload.get("copies", {}))
            elif payload["kind"] == "accepted":
                found.update({ref: commit for _, ref, commit in accepted_parts(payload)})
        return found

    def unfinished(self) -> list[dict]:
        """The records after the last mark, or after the header: a step that stopped before its mark."""
        found: list[dict] = []
        for record in self.records[1:]:
            found = [] if record.payload["kind"] == "applied" else [*found, record.payload]
        return found

    def header(self) -> dict | None:
        return self.records[0].payload if self.records else None


def accepted_parts(payload: Mapping) -> list[tuple[str | None, str, str]]:
    """The parts a record accepted names, each its entry's id, None for a ref no pending part of which the commit
    holds, its ref and the commit its copy is put at: the parts of one acceptance, which is one record, rule 384 (a),
    or the one part of a record of the form of one part."""
    if "parts" in payload:
        return [(part.get("id"), part["ref"], part["commit"]) for part in payload["parts"]]
    return [(payload.get("id"), payload["ref"], payload["commit"])]


def frame(payload: Mapping[str, object]) -> bytes:
    """Rule 384, item 1: one record as one line: the length of its payload in hex, its SHA-256 and the payload."""
    data = json.dumps({"format": FORMAT, **payload}, ensure_ascii=False, separators=(",", ":")).encode()
    return f"{len(data):x} {hashlib.sha256(data).hexdigest()} ".encode() + data + b"\n"


def broken_words(number: int, why: str) -> str:
    return f"the log of actions of {path()} is broken at record {number}: {why}; nothing is written or pushed until it is mended by hand"


def parsed(data: bytes, before: Log | None = None) -> Log:
    """Rule 384, items 1, 2 and 7: the records of the file, checked whole, or with before, the log as it was read
    up to its size, the records of data, which follows that size in the file. Only a last record cut short, with no
    newline after its frame starts, is a torn tail; a whole record whose digest does not match, or that is no record
    of a kind and format this version knows, breaks the log there, and nothing after it is dropped."""
    records: list[Record] = [] if before is None else list(before.records)
    base = 0 if before is None else before.size
    at = 0
    while at < len(data):
        number = len(records) + 1
        if data.find(b"\n", at) < 0:
            return Log(records, base + at, base + at, None)
        found = FRAME.match(data, at)
        if found is None:
            return Log(records, base + at, None, broken_words(number, "it is not a length, a digest and a payload"))
        start = found.end()
        end = start + int(found[1], 16)
        if end >= len(data) or data[end : end + 1] != b"\n":
            return Log(records, base + at, None, broken_words(number, "its payload is not as long as its length says"))
        payload = data[start:end]
        if hashlib.sha256(payload).hexdigest() != found[2].decode():
            return Log(records, base + at, None, broken_words(number, "its digest does not match its payload"))
        why, value = checked(payload, number)
        if why is not None:
            return Log(records, base + at, None, broken_words(number, why))
        records.extend(Record(number, base + at, base + end + 1, inner) for inner in unfolded(value))
        at = end + 1
    return Log(records, base + at, None, None)


def unfolded(value: dict) -> list[dict]:
    """Rule 384 (a): the records one frame holds: those of a step written as one record, each with the log's format,
    or the record itself. A log of an older form holds the records of a step each in a frame of its own, which are read
    as they stand, every whole one a record of the step, as recovery finishes a step from any part of it."""
    if value["kind"] != "step":
        return [value]
    return [{"format": value["format"], **inner} for inner in value["records"]]


def checked(payload: bytes, number: int) -> tuple[str | None, dict]:
    """Why a payload is no record this version reads, None where it is one, with the record."""
    try:
        value = json.loads(payload)
    except (ValueError, RecursionError):
        return "its payload is no JSON", {}
    if not isinstance(value, dict) or "format" not in value or "kind" not in value:
        return "its payload is no record of a kind and a format", {}
    if value["format"] != FORMAT or isinstance(value["format"], bool):
        return f"it is in format {json.dumps(value['format'])}, and this version of CoDuck reads format {FORMAT}", {}
    kind = value["kind"]
    if kind not in KINDS:
        return f"its kind {json.dumps(kind)} is none this version of CoDuck knows", {}
    if (kind == "header") != (number == 1):
        return "the log starts with its header, and only there" if number == 1 else "a header stands only at the start of the log", {}
    if not shaped(value):
        return f"it is no {kind} record as this version of CoDuck writes one", {}
    if kind == "step" and not all(isinstance(inner, dict) and inner.get("kind") in KINDS and inner["kind"] not in ("header", "step") and shaped(inner) for inner in value["records"]):
        return "it is no step of records as this version of CoDuck writes one", {}
    return None, value


def shaped(value: dict) -> bool:
    """Whether a record holds the fields of its kind, in the types this version writes."""
    kind = value["kind"]
    if kind == "header":
        return isinstance(value.get("state"), str) and isinstance(value.get("copies"), dict)
    if kind == "entry":
        entry = value.get("entry")
        return (
            isinstance(entry, dict)
            and isinstance(entry.get("id"), str)
            and common.ACTION_ID.fullmatch(entry["id"]) is not None
            and isinstance(entry.get("kind"), str)
            and isinstance(entry.get("by"), dict)
            and isinstance(entry.get("parts"), list)
            and bool(entry["parts"])
            and all(isinstance(part, dict) and isinstance(part.get("ref"), str) for part in entry["parts"])
        )
    if kind == "accepted":
        given = value.get("parts") if "parts" in value else [value]
        return isinstance(given, list) and bool(given) and all(isinstance(part, dict) and isinstance(part.get("ref"), str) and isinstance(part.get("commit"), str) and (part.get("id") is None or isinstance(part["id"], str)) for part in given)
    if kind == "held":
        return isinstance(value.get("id"), str) and isinstance(value.get("reasons"), list) and isinstance(value.get("at"), str) and isinstance(value.get("shows", {}), dict)
    if kind in ("retried", "dropped", "back"):
        return isinstance(value.get("id"), str)
    if kind in ("replayed", "taken"):
        return isinstance(value.get("copies"), dict) and isinstance(value.get("dropped", []), list) and isinstance(value.get("others", []), list)
    if kind == "step":
        return isinstance(value.get("records"), list) and len(value["records"]) > 1
    return True


# Rule 384, item 12: what this process read of each log last, its file by device and inode, the log up to its whole
# records and the frame of its last record, so that a process that lives, as the server, reads only what was appended
# since where the file is the one it read, only grew and still holds that last record where it read it.
SEEN: dict[str, tuple[tuple[int, int], Log, bytes]] = {}
SEEN_LOCK = threading.Lock()
# The bytes of a frame up to its payload, at most: the length in hex, the digest and two spaces.
FRAME_HEAD = 16 + 64 + 2


def read() -> Log:
    """Rule 384, item 12: the log as the disk holds it now, empty where there is no file: what was appended since
    this process last read it, where the file is the one it read and only grew, and else the whole file."""
    where = path()
    with SEEN_LOCK:
        seen = SEEN.get(str(where))
    before = None
    try:
        with open(where, "rb") as handle:
            info = os.fstat(handle.fileno())
            if seen is not None and seen[0] == (info.st_dev, info.st_ino) and info.st_size >= seen[1].size and seen[1].records:
                handle.seek(seen[1].records[-1].start)
                if handle.read(len(seen[2])) == seen[2]:
                    before = seen[1]
            offset = 0 if before is None else before.size
            handle.seek(offset)
            data = handle.read()
    except FileNotFoundError:
        forget_seen()
        return Log([], 0, None, None)
    except OSError as error:
        forget_seen()
        return Log([], 0, None, f"the log of actions of {where} cannot be read: {error.strerror or error}; nothing is written or pushed until it is mended by hand")
    log = parsed(data, before)
    with SEEN_LOCK:
        if log.broken is not None or not log.records:
            SEEN.pop(str(where), None)
        else:
            last = log.records[-1]
            head = data[last.start - offset : min(last.end, last.start + FRAME_HEAD) - offset] if last.start >= offset else seen[2] if seen is not None else b""
            SEEN[str(where)] = ((info.st_dev, info.st_ino), Log(log.records, last.end, None, None), head)
    return log


def forget_seen() -> None:
    """Rule 384, item 6: forgets what this process read of the log, so that the next read reads it whole."""
    with SEEN_LOCK:
        SEEN.pop(str(path()), None)


# The lock.


@dataclass
class Hold:
    """What the thread that holds the write lock knows: the log as it read it, why nothing may be written, the size
    before the entry it appended last and has not marked, and whether it wrote."""

    log: Log
    broken: str | None = None
    open: tuple[dict, int] | None = None
    wrote: bool = False
    # The tips a replay, a recovery or a try again has built so far, which built reads, None outside them.
    building: dict[str, str | None] | None = None
    # Whether the header was found to name this state repository, which a holder asks once.
    checked: bool = False
    # Whether the holder wrote a record, which moves the stamp of the writes for every other process.
    recorded: bool = False


LOCAL = threading.local()


def holding() -> Hold:
    hold = getattr(LOCAL, "hold", None)
    if hold is None:
        raise RuntimeError("the log of actions is written only under actions.locked()")
    return hold


@contextmanager
def locked() -> Generator[None]:
    """Rule 382: the one write lock, an fcntl lock on write.lock in the state repository's folder, taken once by the
    thread however often it nests. Taking it forgets the refs the operation listed unless no CoDuck process wrote
    since (git.forget_written, by the stamp of the log), then runs recovery, rule 383; on a broken log it lets the
    holder read and refuses every record it would write. A holder whose entry was appended and never marked, as one
    whose write was refused or failed, has the entry cut back where none of its refs moved to it. Releasing the lock
    writes the signal of a change, after the mark, where the holder wrote."""
    if getattr(LOCAL, "hold", None) is not None:
        yield
        return
    where = folder()
    where.mkdir(parents=True, exist_ok=True)
    handle = os.open(where / LOCK, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        git.forget_written(stamp())
        hold = Hold(read())
        LOCAL.hold = hold
        try:
            recovered(hold)
            yield
        except BaseException as error:
            if hold.open is not None:
                undone_or_said(hold, error)
            raise
        finally:
            LOCAL.hold = None
            if hold.wrote:
                if not hold.recorded:
                    touched()
                git.restamp(stamp())
                common.signal()
    finally:
        os.close(handle)


def built(ref: str) -> str | None:
    """Rule 389: the commit of the ref as the replay, recovery or try again that the thread runs has built it so far,
    where it builds that ref, else the local ref read anew, None for one that does not exist: what an applier reads
    of another ref than its own, so that a part on main that names a review sees the review's part before it."""
    hold = getattr(LOCAL, "hold", None)
    if hold is not None and hold.building is not None and ref in hold.building:
        return hold.building[ref]
    return git.read_anew(store(), [ref]).get(ref)


def touched() -> None:
    """Rule 382: moves the stamp of the writes for every process, with no record, by the log's times set to now to
    the nanosecond, for a holder that moved a ref without one; nothing where there is no log, which no process's
    listing was stamped by."""
    now = time.time_ns()
    try:
        os.utime(path(), ns=(now, now))
    except OSError:
        pass


def wrote() -> None:
    """Tells the lock that its holder moved a ref or a file of the reviewer's, so that releasing it writes the
    signal of a change and, where the holder wrote no record, moves the stamp of the writes for every process."""
    holding().wrote = True


# Writing the log.


def written(hold: Hold, payloads: Sequence[Mapping[str, object]], durable: bool = True) -> None:
    """Rule 384, items 4 to 6 and 11: appends the records of one step and, where durable, makes them so: an fsync of
    the file, and of the folder where the file is new. Between two steps, never inside one, a log that holds no live
    entry is written anew at the next entry, and one past REWRITE records where that shrinks it, with its header and
    its live entries, by a new file, fsync, rename and fsync of the folder. Once the records may be in the file, a
    failure cuts them back out, durable, and refuses the write with the error's words; where the cut fails too, the
    process says that the log may hold a write it refused and writes no more to it."""
    if POISONED:
        raise Broken(POISONED[0])
    if hold.broken is None and not hold.checked and hold.log.records:
        hold.checked = True
        if foreign(hold.log):
            if kept_here(hold.log):
                hold.broken = foreign_words(hold.log)
            else:
                hold.log = Log([], 0, None, None)
    if hold.broken is not None:
        raise Broken(hold.broken)
    log = hold.log
    between = not log.unfinished()
    live = log.live() if between else {}
    if not log.records or (between and payloads[0]["kind"] == "entry" and len(log.records) > 1 and not live) or (between and len(log.records) > REWRITE and shrinks(log, live)):
        rewritten(hold, kept(log, live), payloads)
        return
    data = framed_step(payloads)
    try:
        handle = os.open(path(), os.O_WRONLY | os.O_APPEND)
    except OSError as error:
        raise common.Refused(f"the log of actions {path()} could not be written: {error.strerror or error}; nothing was written") from None
    try:
        try:
            done = 0
            while done < len(data):
                done += os.write(handle, data[done:])
            if durable:
                os.fsync(handle)
        except OSError as error:
            cut(handle, log.size, error)
            forget_seen()
            hold.log = read()
            raise common.Refused(f"the log of actions {path()} could not be written: {error.strerror or error}; nothing was written") from None
    finally:
        os.close(handle)
    hold.log = parsed_after(log, data)
    hold.wrote = hold.recorded = True


# Rule 384, item 6: why this process writes no more to the log, once a write it refused could not be cut back out.
POISONED: list[str] = []


def poisoned(error: OSError) -> None:
    POISONED[:] = [f"the log of actions of {path()} may hold a write that was refused, since it could not be cut back out: {error.strerror or error}; this process writes nothing more to it, and the next command finishes or drops it"]
    forget_seen()


def framed_step(payloads: Sequence[Mapping[str, object]]) -> bytes:
    """Rule 384 (a): the records one call writes, one step's, as one frame: a record step that holds them where
    they are several, so that a stop inside their append leaves a torn tail and never a part of the step."""
    if len(payloads) == 1:
        return frame(payloads[0])
    return frame({"kind": "step", "records": [dict(payload) for payload in payloads]})


def parsed_after(log: Log, data: bytes) -> Log:
    """The log with the records just appended, numbered on from it, without reading the file again."""
    records = list(log.records)
    number = records[-1].number if records else 0
    at = log.size
    for line in data.split(b"\n")[:-1]:
        _, _, payload = line.split(b" ", 2)
        number += 1
        records.extend(Record(number, at, at + len(line) + 1, inner) for inner in unfolded(json.loads(payload)))
        at += len(line) + 1
    return Log(records, at, None, None)


def cut(handle: int, size: int, cause: OSError) -> None:
    """Rule 384, items 5 and 6: cuts the file back to the size before records that failed, durable; where the cut
    fails too, the records may stand whole, so the process is poisoned and the error raised."""
    try:
        os.ftruncate(handle, size)
        os.fsync(handle)
    except OSError as error:
        poisoned(error)
        raise Broken(POISONED[0]) from cause


def shrinks(log: Log, live: Mapping[str, Live]) -> bool:
    """Rule 384, item 11: whether writing the log anew with its live entries alone leaves fewer records than it holds
    dead, so that a log of many live entries is not written anew at every append."""
    return 2 * len(kept(log, live)) < len(log.records)


def kept(log: Log, live: Mapping[str, Live]) -> list[dict]:
    """Rule 384, item 11: what a log written anew holds: its header, which names the commit of every copy, and each
    live entry, in the log's order, with the records that give its state, marked."""
    header = log.header()
    copies = log.copies() if header else copies_now()
    found: list[dict] = [{"kind": "header", "state": header["state"] if header else first_commit(), "copies": copies}]
    for item in live.values():
        found.append({"kind": "entry", "entry": item.entry})
        if item.accepted:
            found.append({"kind": "accepted", "parts": [{"id": item.id, "ref": ref, "commit": copies.get(ref, "")} for ref in sorted(item.accepted)]})
        if item.back:
            found.append({"kind": "back", "id": item.id})
        if item.reasons is not None:
            found.append({"kind": "held", "id": item.id, "reasons": item.reasons, "at": item.held_at} | ({"shows": item.shows} if item.shows else {}))
    if len(found) > 1:
        found.append({"kind": "applied", "alone": False})
    return found


def copies_now() -> dict[str, str]:
    """Rule 383: the commit of every copy of the remote's refs as git holds them, by the name of the ref it copies."""
    return {"refs/" + name.removeprefix(FETCHED): sha for name, sha in git.refs(store(), FETCHED).items()}


def first_commit() -> str:
    """The first commit of main, which names the state repository in the log's header; of the main the remote holds
    where there is no main here yet, as in a join before its first taking in, rule 387."""
    tip = git.ref_commit(store(), MAIN) or git.ref_commit(store(), incoming_of(MAIN))
    if tip is None:
        raise common.Refused(f"the state repository {store()} has no main, so its log of actions cannot be started")
    return git.root_commit(store(), tip)


def rewritten(hold: Hold, kept_records: Sequence[Mapping[str, object]], payloads: Sequence[Mapping[str, object]]) -> None:
    """Rule 384, item 11: the log written anew as the records kept and those of the step given after them:
    actions.log.new written whole, over a stale one a stop left, made durable, renamed over actions.log, and the folder
    made durable. A failure before the rename leaves the old log as it was; one after it, once the step's records
    stand in the log, cuts them back out of it, durable, as an append that failed is cut back."""
    head = b"".join(frame(payload) for payload in kept_records)
    data = head + framed_step(payloads)
    new = folder() / NEW
    renamed = False
    try:
        handle = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            done = 0
            while done < len(data):
                done += os.write(handle, data[done:])
            os.fsync(handle)
        finally:
            os.close(handle)
        os.replace(new, path())
        renamed = True
        synced(folder())
    except OSError as error:
        if renamed:
            try:
                handle = os.open(path(), os.O_WRONLY)
            except OSError as failure:
                poisoned(failure)
                raise Broken(POISONED[0]) from error
            try:
                cut(handle, len(head), error)
            finally:
                os.close(handle)
        forget_seen()
        hold.log = read()
        raise common.Refused(f"the log of actions {path()} could not be written: {error.strerror or error}; nothing was written") from None
    hold.log = parsed(data)
    hold.wrote = hold.recorded = True


def synced(where: Path) -> None:
    handle = os.open(where, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def append(entry: dict) -> None:
    """Rules 380, 381 and 384, item 4: appends the entry to the log, durable before anything applies it, under the
    lock. Each part gets the commit of the remote's copy of its ref as it is now, null where it has none, for a
    reader of the log. The caller then applies it and writes the mark with applied; until then the entry is open,
    and the lock cuts it back where the holder ends without its mark and none of its refs moved to it."""
    hold = holding()
    if hold.broken is not None:
        raise Broken(hold.broken)
    copies = git.refs(store(), FETCHED)
    for part in entry["parts"]:
        part["copy"] = copies.get(copy_of(part["ref"]))
    written(hold, [{"kind": "entry", "entry": entry}])
    hold.open = (entry, hold.log.records[-1].start)


def applied() -> None:
    """Rule 384: the mark that the refs the records before it name have moved and are durable. It is written with no
    fsync of its own, since recovery builds the refs again where it is lost and finds it again, and a mark that
    cannot be appended refuses nothing: the write stands, and the next holder's recovery writes the mark (rule 384,
    (b)). Where no remote is set, the entries it marks leave the log with it, rule 381."""
    hold = holding()
    try:
        written(hold, [{"kind": "applied", "alone": not remote_set()}], durable=False)
    except common.Refused:
        forget_seen()
    hold.open = None


def entry(by: common.Writer, kind: str, parts: list[dict], **more: object) -> dict:
    """Rule 380: a new entry of the log, made once: its action id, its time, who made it with its side and the name
    it went through, the version of CoDuck, its kind and its parts, and whatever else its maker gives it. Its time is
    the one git gives the commit it becomes, rule 358: the committer date of git's environment where it is set, else
    the clock, so that the commits of an entry built again bear the dates its first commit bore."""
    return {"id": common.action_id(), "at": committed_at(), "by": {"name": by.name, "role": by.role, "through": by.through}, "coduck": common.package_version(), "kind": kind, "parts": parts} | more


def committed_at() -> str:
    """The time a commit made now would bear, as git reads GIT_COMMITTER_DATE, else the clock's, as an ISO time in
    UTC: seconds since the epoch with or without an @ and an offset, or an ISO or RFC 2822 date with its offset, read
    here; any other form asked of git itself, one start, so that the time is always the one git gives the commit, and
    refused in git's words where git takes it for no date, as git refuses the commit."""
    given = os.environ.get("GIT_COMMITTER_DATE", "").strip()
    if not given:
        return common.now()
    first = given.split()[0].removeprefix("@")
    if first.isdigit():
        return common.iso(int(first))
    for parse in (datetime.fromisoformat, email.utils.parsedate_to_datetime):
        try:
            found = parse(given)
        except (TypeError, ValueError, IndexError):
            continue
        if found.tzinfo is not None:
            return common.iso(int(found.timestamp()))
    try:
        return common.iso(git.committer_seconds(given))
    except git.GitError as error:
        raise common.Refused(f"GIT_COMMITTER_DATE is {given!r}, which git takes for no date: {error}") from None


def remote_set() -> bool:
    """Whether the state repository has a remote, from the configuration the operation reads once."""
    return bool(git.settings(["remote.origin.url"], git_dir=store()).get("remote.origin.url"))


# Recovery and building refs again.


def action_in(message: str) -> str | None:
    return common.trailers(message).get("Action")


def foreign(log: Log) -> bool:
    """Rule 384, item 7: whether the header names another state repository than the one here, by the first commit of
    its main, asked of the batch of the state repository, so that a write starts no git for it."""
    header = log.header()
    if header is None:
        return False
    (found,) = git.object_ids(store(), [header["state"]]) if SHA.fullmatch(header["state"]) else [None]
    return found is None or found[1] != "commit"


def kept_here(log: Log) -> bool:
    """Rule 384, item 7: whether a log holds what must never be applied to another state repository than its own, a
    live entry or a step without its mark; one that holds neither is written anew with this one's header."""
    return bool(log.live()) or bool(log.unfinished())


def foreign_words(log: Log) -> str:
    header = log.header() or {}
    return f"the log of actions of {path()} belongs to another state repository, whose main starts at {header.get('state')}, and nothing of it is applied here; nothing is written or pushed until it is mended by hand"


def recovered(hold: Hold) -> None:
    """Rules 383 and 384, items 2, 3 and 7: what every holder of the lock does first. A broken log, or one of another
    state repository, stops every write of the holder; a torn tail is cut back to the last whole record and the cut
    made durable; where the last record is not the mark, the step after the mark is finished: every copy its
    records name is put at the commit they name, with what the remote is seen to hold, every ref they name, and after
    a replay or a take in every ref with parts of the log, is built again from its copy and the log, all of them moved
    in one transaction and made durable, each entry of the step finished by its family (FINISHED), each entry a replay
    or the rebuild held back still held seen to by its family (HELD), a way back to drafts finished and dropped, and
    the mark written."""
    log = hold.log
    if POISONED:
        hold.broken = POISONED[0]
        return
    if log.broken is not None:
        hold.broken = log.broken
        return
    if log.torn is not None:
        handle = os.open(path(), os.O_WRONLY)
        try:
            os.ftruncate(handle, log.torn)
            os.fsync(handle)
        finally:
            os.close(handle)
        forget_seen()
        hold.log = log = Log(log.records, log.torn, None, None)
        hold.wrote = True
    unfinished = log.unfinished()
    if not unfinished:
        return
    if foreign(log) and kept_here(log):
        hold.broken = foreign_words(log)
        return
    hold.checked = True
    live = log.live()
    named: dict[str, str] = {}
    taken: dict[str, str] = {}
    seen_remote: dict[str, str] = {}
    refs: set[str] = set()
    entered: list[str] = []
    backs: list[str] = []
    held_by_replay: list[str] = []
    # The refs a stopped replay built on what the remote held, and those it built again on their copies with it.
    judged: set[str] | None = None
    others: set[str] = set()
    every = False
    for payload in unfinished:
        kind = payload["kind"]
        if kind == "entry":
            refs.update(part["ref"] for part in payload["entry"]["parts"])
            entered.append(payload["entry"]["id"])
        elif kind in ("retried", "held", "dropped") and payload["id"] in live:
            refs.update(part["ref"] for part in live[payload["id"]].open_parts())
            if kind == "retried":
                entered.append(payload["id"])
        elif kind == "back":
            backs.append(payload["id"])
        elif kind == "accepted":
            for _, ref, commit in accepted_parts(payload):
                named[ref] = seen_remote[ref] = commit
        elif kind in ("replayed", "taken"):
            named.update(payload["copies"])
            every = True
            held_by_replay.extend(payload.get("held", {}))
            if kind == "taken":
                taken.update(payload["copies"])
            else:
                judged = (judged or set()) | set(payload["copies"])
                others.update(payload.get("others", []))
    if every:
        refs.update(part["ref"] for item in live.values() for part in item.open_parts())
    held_here = commits_here([*named.values(), *taken.values()])
    named = {ref: commit for ref, commit in named.items() if commit in held_here}
    taken = {ref: commit for ref, commit in taken.items() if commit in held_here}
    if judged is not None:
        # Rule 384, item 8: a stopped replay is finished as it would have ended, every ref it judged built on the copy
        # its record names and every other it built built again on its copy with every part pending on it, also a
        # ref no live part is on any more and one whose commits carry their ids already, since a part may read
        # another ref as the replay built it.
        judged &= set(named)
        refs |= judged | others
    known = git.read_anew(store(), sorted({*refs, *taken, *(copy_of(ref) for ref in {*refs, *named})}))
    holds = {ref: carried_by(commit, known.get(copy_of(ref))) for ref, commit in seen_remote.items() if ref in named}
    missed = [{"id": item.id, "ref": ref, "commit": named[ref]} for ref, ids in holds.items() for item in live.values() if item.pending and item.id in ids and ref in {part["ref"] for part in item.open_parts()}]
    for part in missed:
        live[part["id"]].accepted.add(part["ref"])
    lines = [moved(copy_of(ref), known.get(copy_of(ref)), commit) for ref, commit in named.items() if known.get(copy_of(ref)) != commit]
    copies ={ref: known[copy_of(ref)] for ref in refs if copy_of(ref) in known} | {ref: commit for ref, commit in named.items()}
    tips = {ref: known.get(ref) for ref in refs} | {ref: commit for ref, commit in taken.items()}
    moves, held, shows = rebuilt(log, live, refs, tips, copies, judged)
    lines += [f"update {ref} {commit} {known.get(ref, '')}".rstrip() for ref, commit in taken.items() if known.get(ref) != commit and ref not in moves]
    verdicts = ([{"kind": "accepted", "parts": missed}] if missed else []) + [{"kind": "dropped", "id": eid} if live[eid].entry.get(UNASKED) else held_record(eid, reasons, shows.get(eid)) for eid, reasons in held.items()]
    if verdicts:
        written(hold, verdicts)
    lines += [moved(ref, known.get(ref), new) for ref, new in moves.items()]
    forwarded(lines, {ref: commit for ref, commit in seen_remote.items() if ref in named})
    git.settled(store(), sorted({*refs, *taken, *(copy_of(ref) for ref in named), *(incoming_of(ref) for ref in seen_remote if ref in named)}), upward=True)
    now = hold.log.live()
    for eid in entered:
        if eid in now and now[eid].pending:
            finished(now[eid].entry)
    for eid in dict.fromkeys([*held_by_replay, *held]):
        if eid in now and not now[eid].pending:
            held_back(now[eid].entry)
    gone = []
    for eid in backs:
        if eid in now and now[eid].back:
            for family_name in families(now[eid].entry):
                if family_name in RESTORE:
                    RESTORE[family_name](now[eid].entry)
            gone.append({"kind": "dropped", "id": eid})
    if gone:
        written(hold, gone)
    applied()


def carried_by(commit: str, copy: str | None) -> set[str | None]:
    """Rule 384 (e): the action ids of the whole chain between a copy and a commit the remote took, which the copy
    put at the commit holds."""
    return {action_in(message) for _, _, message in git.line_of(store(), commit, stop=copy)} if commit != copy else set()


def held_record(eid: str, reasons: Sequence[str], shows: Mapping | None) -> dict:
    """The record that holds an entry back with its reasons and what its refusal carried beyond them."""
    return {"kind": "held", "id": eid, "reasons": list(reasons), "at": common.now()} | ({"shows": dict(shows)} if shows else {})


def families(entry: Mapping) -> list[str]:
    """The families of the refs of an entry's parts, each once, in the order of its parts."""
    return list(dict.fromkeys(found for part in entry["parts"] if (found := family(part["ref"])) is not None))


def finished(entry: dict) -> None:
    """What each family of an entry's parts does once the entry's refs moved, before its mark (FINISHED)."""
    for family_name in families(entry):
        if family_name in FINISHED:
            FINISHED[family_name](entry)


def held_back(entry: dict) -> None:
    """What each family of an entry's parts does once a replay held the entry back and the refs moved, before the
    mark (HELD)."""
    for family_name in families(entry):
        if family_name in HELD:
            HELD[family_name](entry)


def commits_here(commits: Sequence[str]) -> set[str]:
    """Which of the commits the state repository holds, asked of its batch: a copy is put only at one of them, so
    that a record that names a commit of a state repository made anew in the same folder moves nothing."""
    wanted = sorted({commit for commit in commits if SHA.fullmatch(commit)})
    return {commit for commit, found in zip(wanted, git.object_ids(store(), wanted), strict=True) if found is not None and found[1] == "commit"}


def moved(ref: str, old: str | None, new: str | None) -> str:
    """The line of a transaction that moves the ref from what it held, None for none, to new, None to delete it."""
    if new is None:
        return f"delete {ref} {old}"
    return f"create {ref} {new}" if old is None else f"update {ref} {new} {old}"


def planned(ref: str, tip: str | None, copy: str | None, ids: Sequence[str], onto: set[str], logged: set[str]) -> tuple[str | None, str | None, int] | None:
    """Rule 383: what the parts pending on a ref, by their ids in the log's order, are built on: the base, what the
    ref holds below every part of the log on it, its copy, or where it has no copy yet the commit below the run of
    commits on top that carry the ids of onto, the live entries of the log on it; and the commit a recovery starts
    on with how many of the pending parts, from the first, it holds already: the tip where it holds a first run of
    them in order and nothing else of the log, else the base. A ref whose commits between its copy and its tip are each
    of an entry of the log, in another order, is built again from its copy. None for a ref with a commit no entry made
    between its copy and its tip, or with a part of the log below one, which is never built again."""
    if tip is None or copy == tip:
        return copy, copy, 0
    if copy is not None:
        chain = git.line_of(store(), tip, stop=copy)
        found = [action_in(message) for _, _, message in chain]
        linear = all(chain[n][1] == [chain[n + 1][0]] for n in range(len(chain) - 1)) and bool(chain) and chain[-1][1] == [copy]
        if linear and len(chain) <= len(ids) and all(found[n] == ids[len(chain) - 1 - n] for n in range(len(chain))):
            return copy, tip, len(chain)
        if all(found[n] in logged for n in range(len(found))):
            return copy, copy, 0
        return None
    chain = git.line_of(store(), tip, count=len(onto) + 1)
    found = [action_in(message) for _, _, message in chain]
    top = next((n for n in range(len(found)) if found[n] not in onto), len(found))
    if any(found[n] in onto for n in range(top, len(found))):
        return None
    base = chain[top][0] if top < len(chain) else (chain[-1][1][0] if chain and chain[-1][1] else None)
    if top <= len(ids) and all(found[n] == ids[top - 1 - n] for n in range(top)):
        return base, tip, top
    return base, base, 0


def rebuilt(log: Log, live: Mapping[str, Live], refs: set[str], tips: Mapping[str, str | None], starts: Mapping[str, str | None], judged: set[str] | None = None, landed: dict[str, list[str]] | None = None) -> tuple[dict[str, str | None], dict[str, list[str]], dict[str, dict]]:
    """Rules 383 and 389: the refs given built again, every pending part of the log on them applied in the log's
    order, an entry's parts on all of them together; an entry whose part does not land is held back as a whole, with
    its reasons. starts gives each ref's copy, or, for a replay, the incoming tip that the refs of judged are built on
    again; a replay builds every other ref again from its base, so that the parts of an entry it holds back leave
    every ref, while recovery starts on what planned says. Answers the new tip of each ref that moves, None for one
    that goes, the reasons of each entry held back and what its refusals carried beyond them; landed, where given,
    gets the ids of the entries applied on each ref, in their order."""
    logged = {record.payload["entry"]["id"] for record in log.records if record.payload["kind"] == "entry"}
    pending = [item for item in live.values() if item.pending]
    current: dict[str, str | None] = {}
    todo: dict[str, set[str]] = {}
    for ref in sorted(refs):
        ids = [item.id for item in pending for part in item.open_parts() if part["ref"] == ref]
        if judged is not None and ref in judged:
            current[ref], todo[ref] = starts.get(ref), set(ids)
            continue
        onto = {item.id for item in live.values() for part in item.open_parts() if part["ref"] == ref}
        plan = planned(ref, tips.get(ref), starts.get(ref), ids, onto, logged)
        if plan is None:
            continue
        if judged is not None:
            current[ref], todo[ref] = plan[0], set(ids)
        else:
            current[ref], todo[ref] = plan[1], set(ids[plan[2] :])
    held: dict[str, list[str]] = {}
    shows: dict[str, dict] = {}
    for item in pending:
        parts = [part for part in item.open_parts() if part["ref"] in todo and item.id in todo[part["ref"]]]
        if not parts:
            continue
        trial = dict(current)
        reasons = []
        carried: dict = {}
        hold = getattr(LOCAL, "hold", None)
        if hold is not None:
            hold.building = trial
        try:
            for part in parts:
                try:
                    trial[part["ref"]] = applier(part["ref"])(store(), item.entry, part, trial[part["ref"]])
                except common.Refused as refusal:
                    reasons.append(str(refusal))
                    carried |= shows_of(refusal)
        finally:
            if hold is not None:
                hold.building = None
        if reasons:
            held[item.id] = reasons
            if carried:
                shows[item.id] = carried
        else:
            current = trial
            if landed is not None:
                for part in parts:
                    landed.setdefault(part["ref"], []).append(item.id)
    return {ref: new for ref, new in current.items() if new != tips.get(ref)}, held, shows


def shows_of(refusal: common.Refused) -> dict:
    """Rule 390: what a refusal that holds a part back carries beyond its words, which the held record keeps and GET
    /api/held gives: its shows where it has some, else the merged text with git's markers of a text changed on both
    sides in the same lines, as its conflict."""
    given = getattr(refusal, "shows", None)
    if isinstance(given, dict):
        return dict(given)
    conflict = getattr(refusal, "conflict", None)
    return {"conflict": conflict} if isinstance(conflict, str) else {}


class NoApplier(Exception):
    """A part of a family whose module never registered how its parts make their commits: a fault of the program,
    never a reason to hold an entry back, so it stops the step before it writes a record or moves a ref."""


def applier(ref: str) -> Callable[[Path, dict, dict, str | None], str]:
    named = family(ref)
    found = APPLY.get(named or "")
    if found is None:
        raise NoApplier(f"no applier of the family {named} is registered, so the parts of {ref} cannot be built; the module of that family was never loaded")
    return found


def undone(hold: Hold) -> None:
    """Rule 384, items 5 and 6 and (c): an entry whose holder ended without its mark is cut back out of the log where
    none of its refs moved to it, so that a write that was refused or failed before it showed leaves nothing; where
    one did, it stays for the next holder's recovery to finish. Where the withdrawal fails, as a cut back or a read of
    the refs that fails, the log may hold a write that was refused, so the process is poisoned, which raises."""
    try:
        cut_open(hold)
    except (OSError, git.GitError, common.Refused) as error:
        hold.open = None
        if not POISONED:
            poisoned(error if isinstance(error, OSError) else OSError(str(error)))
        raise Broken(POISONED[0]) from error


def undone_or_said(hold: Hold, error: BaseException) -> None:
    """undone for a holder that ends with an error: where the withdrawal fails too, the uncertainty is said in the
    place of the first error."""
    try:
        undone(hold)
    except Broken as said:
        raise said from error


def cut_open(hold: Hold) -> bool:
    """Cuts the entry the holder appended last and has not marked back out of the log, and answers True, where no
    ref of its parts holds a commit of it at its tip; answers False, leaving it, where one does."""
    assert hold.open is not None
    entry, start = hold.open
    refs = sorted({part["ref"] for part in entry["parts"]})
    tips = git.read_anew(store(), refs)
    found = git.read_objects(store(), sorted(set(tips.values())))
    if any(item is not None and action_in(item[1].partition(b"\n\n")[2].decode(errors="replace")) == entry["id"] for item in found):
        hold.open = None
        return False
    handle = os.open(path(), os.O_WRONLY)
    try:
        os.ftruncate(handle, start)
        os.fsync(handle)
    finally:
        os.close(handle)
    hold.open = None
    hold.log = read()
    return True


def withdrawn() -> None:
    """Rule 384: cuts the entry the holder appended and has not marked back out of the log, as a write does whose
    compare and swap met a move by hand before it makes the write again, judged anew, as a new entry, under the same
    hold of the lock; refused where one of its refs moved to a commit of it, which is recovery's to finish."""
    hold = holding()
    if hold.open is None:
        return
    eid = hold.open[0]["id"]
    try:
        cut = cut_open(hold)
    except (OSError, git.GitError, common.Refused) as error:
        hold.open = None
        if not POISONED:
            poisoned(error if isinstance(error, OSError) else OSError(str(error)))
        raise Broken(POISONED[0]) from error
    if not cut:
        raise common.Refused(f"the entry {eid} of the log of actions moved a ref already, so it is not withdrawn; the next holder of the lock finishes it")


# What the log holds.


def pending(ref: str) -> list[dict]:
    """Rule 380: the entries with a part pending on the ref, in the log's order, each as it was appended; a reader,
    which takes no lock."""
    return [item.entry for item in read_live().values() if item.pending and any(part["ref"] == ref for part in item.open_parts())]


def held() -> list[dict]:
    """Rule 390: the entries held back, newest first, each as it was appended; a reader, which takes no lock."""
    return [item.entry for item in reversed(read_live().values()) if not item.pending]


def read_live() -> dict[str, Live]:
    log = read()
    if log.broken is not None:
        raise Broken(log.broken)
    return log.live()


def counts() -> dict[str, int]:
    """Rule 384, item 15: how many entries are pending and held back, and how many bytes the log holds."""
    log = read()
    live = log.live() if log.broken is None else {}
    return {"pending": sum(1 for item in live.values() if item.pending), "held": sum(1 for item in live.values() if not item.pending), "bytes": log.size}


def held_items() -> list[dict]:
    """Rule 390: the held entries as GET /api/held gives them, newest first: id, kind, when made and when held, the
    thing of its first held part, or null with the ref, every held part's ref and thing, the reasons, and what the
    entry shows."""
    found = []
    for item in reversed(read_live().values()):
        if item.pending:
            continue
        parts = [{"ref": part["ref"], "thing": part.get("thing") or thing_of(part["ref"])} for part in item.open_parts()]
        first = parts[0] if parts else {"ref": None, "thing": None}
        found.append(
            {
                "id": item.id,
                "kind": item.entry["kind"],
                "at": item.entry.get("at"),
                "heldAt": item.held_at,
                "thing": first["thing"],
                "ref": None if first["thing"] else first["ref"],
                "parts": parts,
                "reasons": item.reasons,
                "by": item.entry.get("by"),
                "shows": (item.entry.get("shows") or {}) | (item.shows or {}),
            }
        )
    return found


def problems() -> list[tuple[str, str]]:
    """Rules 383 and 384, item 2: what coduck state problems and the server name of the log, each as a path and words: a
    log that cannot be read or is of another state repository, and each ref with parts pending on it that holds a
    commit no entry made between its copy and its tip, which is never built again and a person mends by hand."""
    log = read()
    if log.broken is not None:
        return [(str(path()), log.broken)]
    if log.records and foreign(log) and kept_here(log):
        return [(str(path()), foreign_words(log))]
    live = log.live()
    logged = {record.payload["entry"]["id"] for record in log.records if record.payload["kind"] == "entry"}
    refs = sorted({part["ref"] for item in live.values() if item.pending for part in item.open_parts()})
    known = git.refs(store(), *refs, *(copy_of(ref) for ref in refs)) if refs else {}
    found = []
    for ref in refs:
        ids = [item.id for item in live.values() if item.pending for part in item.open_parts() if part["ref"] == ref]
        onto = {item.id for item in live.values() for part in item.open_parts() if part["ref"] == ref}
        if planned(ref, known.get(ref), known.get(copy_of(ref)), ids, onto, logged) is None:
            found.append((ref, f"{said_of(ref)} holds a commit that no entry of the log of actions made among the {len(ids)} pending on it, so CoDuck never builds it again; mend it by hand"))
    if not os.path.isdir(store()):
        return found
    named = {ref for ref, _ in found}
    tips = git.listing(store(), [MAIN, REVIEWS, names.PREFIX, COMMENTS, PINS, FETCHED, INCOMING])
    return found + [(ref, words) for ref, words in remote_problems(tips, live, logged) if ref not in named]


# The families of refs the sync fetches and takes in, rule 386.
SYNCED = ("main", "review", "comments", "pins")


def said_of(ref: str) -> str:
    """A ref of the state repository as words name it: the thing it holds, or the ref itself."""
    thing = thing_of(ref)
    return ref if thing is None else f"{thing['kind']} {thing['name']}"


def rewritten_words(ref: str) -> str:
    """Rules 368 and 387: the words of a ref a hand rewrote at the remote."""
    return f"{said_of(ref)} was rewritten by hand at the remote: what the remote holds of it no longer comes after what this instance last took from it, so CoDuck takes nothing of it in; mend it by hand"


def unlogged_words(ref: str) -> str:
    """Rule 368: the words of a ref that holds a commit no entry made while the remote moved on past it."""
    return f"{said_of(ref)} holds a commit that no entry of the log of actions made, and the remote moved on past it, so CoDuck neither pushes it nor takes in what the remote holds; mend it by hand"


def gone_words(ref: str) -> str:
    """Rules 368 and 383: the words of a ref a hand took away here while the remote holds it."""
    return f"{said_of(ref)} was taken away here by hand while the remote holds it, so CoDuck takes nothing of it in; mend it by hand"


def remote_problems(tips: Mapping[str, str], live: Mapping[str, Live], logged: set[str]) -> list[tuple[str, str]]:
    """Rule 368, the two rows PROBLEM of state D, of the refs the remote was last seen to hold, by the tips given of
    the local refs, their copies and their incoming refs: a ref a hand rewrote at the remote, whose incoming tip is no
    descendant of its copy, and one with no part pending that holds a commit no entry made while neither it nor the
    incoming tip descends from the other; and a ref a hand took away here, which has a copy, rule 383."""
    found = []
    for name, incoming in sorted(tips.items()):
        ref = "refs/" + name.removeprefix(INCOMING)
        if not name.startswith(INCOMING) or family(ref) not in SYNCED:
            continue
        copy, tip = tips.get(copy_of(ref)), tips.get(ref)
        if tip is None and copy is not None:
            found.append((ref, gone_words(ref)))
            continue
        if copy is not None and copy != incoming and not git.is_ancestor(store(), copy, incoming):
            found.append((ref, rewritten_words(ref)))
            continue
        if tip is None or tip in (incoming, copy) or git.is_ancestor(store(), tip, incoming) or git.is_ancestor(store(), incoming, tip):
            continue
        onto = {item.id for item in live.values() for part in item.open_parts() if part["ref"] == ref}
        if not any(item.pending and item.id in onto for item in live.values()) and planned(ref, tip, copy, [], onto, logged) is None:
            found.append((ref, unlogged_words(ref)))
    return found


def ref_states(tips: Mapping[str, tuple[str | None, str | None]]) -> dict[str, tuple[bool, bool]]:
    """Rule 368: of each ref given with its local tip and its copy, whether parts of the log are pending on it, and
    whether a commit between its copy and its tip carries no action id of the log, made by hand or by the migration,
    as planned reads it; from the log as the holder of the lock holds it, else as the file holds it."""
    hold = getattr(LOCAL, "hold", None)
    log = read() if hold is None else hold.log
    live = log.live()
    logged = {record.payload["entry"]["id"] for record in log.records if record.payload["kind"] == "entry"}
    found = {}
    for ref, (tip, copy) in tips.items():
        ids = [item.id for item in live.values() if item.pending for part in item.open_parts() if part["ref"] == ref]
        onto = {item.id for item in live.values() for part in item.open_parts() if part["ref"] == ref}
        found[ref] = (bool(ids), tip is not None and tip != copy and planned(ref, tip, copy, ids, onto, logged) is None)
    return found


def held_digest() -> str | None:
    """Rule 390: sixteen hex digits that move with the held entries, their ids and when each was held, read from the
    log with no git, so that the watch can read it at every poll, None while none is held; a log that cannot be read
    has a digest of its words."""
    log = read()
    told = log.broken if log.broken is not None else [[item.id, item.held_at] for item in log.live().values() if not item.pending]
    return hashlib.sha256(json.dumps(told).encode()).hexdigest()[:16] if told else None


def held_view() -> dict:
    """Rule 390: the answer of GET /api/held, which coduck held list -j prints too: the held entries, newest first."""
    return {"held": held_items()}


def held_entry(eid: str) -> Live:
    found = read_live().get(eid)
    if found is None or found.pending:
        raise common.NotFound(f"there is no held action {eid}; coduck held list lists them")
    return found


# The records that later steps write.


def retry(eid: str) -> dict:
    """Rule 390: tries a held entry again now: the record retried moves it to the log's end, and its held parts are
    judged together on the local refs: they land, pending, and the refs move, which answers the entry, or are held
    again with their reasons, refused with them once that is written."""
    with locked():
        hold = holding()
        if hold.broken is not None:
            raise Broken(hold.broken)
        item = hold.log.live().get(eid)
        if item is None or item.pending or item.back:
            raise common.NotFound(f"there is no held action {eid}; coduck held list lists them")
        for part in item.open_parts():
            applier(part["ref"])
        refs = sorted({part["ref"] for part in item.open_parts()})
        tips = git.read_anew(store(), refs)
        trial: dict[str, str | None] = {ref: tips.get(ref) for ref in refs}
        reasons = []
        carried: dict = {}
        hold.building = trial
        try:
            for part in item.open_parts():
                try:
                    trial[part["ref"]] = applier(part["ref"])(store(), item.entry, part, trial[part["ref"]])
                except common.Refused as refusal:
                    reasons.append(str(refusal))
                    carried |= shows_of(refusal)
        finally:
            hold.building = None
        written(hold, [{"kind": "retried", "id": eid, "at": common.now()}, *([held_record(eid, reasons, carried)] if reasons else [])])
        if not reasons:
            lines = [moved(ref, tips.get(ref), new) for ref, new in trial.items() if new is not None and new != tips.get(ref)]
            if lines:
                git.transaction(store(), lines)
            finished(item.entry)
        applied()
        if reasons:
            raise HeldAgain(eid, reasons)
        return item.entry


def back(eid: str) -> dict:
    """Rules 390 and 395: the first record of a held Post all's way back to drafts, durable, under the lock its
    caller holds: the caller then puts the drafts back by their ids and drops the entry, and recovery that meets this
    record with no drop after it puts them back (RESTORE) and drops it. A held entry on its way back is tried again
    no more. Answers the entry."""
    hold = holding()
    item = hold.log.live().get(eid)
    if item is None or item.pending:
        raise common.NotFound(f"there is no held action {eid}; coduck held list lists them")
    if not item.back:
        written(hold, [{"kind": "back", "id": eid}])
    return item.entry


def drop(eid: str) -> dict:
    """Rule 390: drops a held entry, a record dropped, which writes nothing else, since none of its held parts is
    applied; answers the entry."""
    with locked():
        hold = holding()
        if hold.broken is not None:
            raise Broken(hold.broken)
        item = hold.log.live().get(eid)
        if item is None or item.pending:
            raise common.NotFound(f"there is no held action {eid}; coduck held list lists them")
        written(hold, [{"kind": "dropped", "id": eid}])
        applied()
        return item.entry


def accepted(taken: Mapping[str, str]) -> None:
    """Rules 384, items 10 and (a) and (e), and 388: the remote took each commit given for its ref, by a push it
    reported as sent or up to date: under the lock, one record accepted, durable, that names every pending part on
    each ref whose commit the pushed one holds, read from the whole chain between the copy and that commit, or the ref
    alone where it holds none; then one transaction that puts what the remote is seen to hold of each ref at the commit
    where that comes after it, and then each copy there (forwarded); then the mark. An entry none of whose parts
    is pending or held leaves. A copy moves only forward: a commit that is no descendant of the copy, as a slower
    push's, is passed over, and so is one the state repository does not hold, as one of a state repository made anew
    meanwhile."""
    with locked():
        hold = holding()
        if hold.broken is not None:
            raise Broken(hold.broken)
        live = hold.log.live()
        copies = git.refs(store(), FETCHED)
        here = commits_here(list(taken.values()))
        parts: list[dict] = []
        lines: list[str] = []
        for ref, commit in taken.items():
            old = copies.get(copy_of(ref))
            if old == commit or commit not in here or (old is not None and not git.is_ancestor(store(), old, commit)):
                continue
            ids = [item.id for item in live.values() if item.pending and any(part["ref"] == ref for part in item.open_parts())]
            carried = {action_in(message) for _, _, message in git.line_of(store(), commit, stop=old)} if ids else set()
            parts += [{"id": eid, "ref": ref, "commit": commit} for eid in ids if eid in carried] or [{"id": None, "ref": ref, "commit": commit}]
            lines.append(moved(copy_of(ref), old, commit))
        if parts:
            written(hold, [{"kind": "accepted", "parts": parts}])
        forwarded(lines, {ref: commit for ref, commit in taken.items() if commit in here})
        if parts:
            applied()


def forwarded(lines: Sequence[str], commits: Mapping[str, str]) -> None:
    """Rules 386 and 388: one transaction of the lines given and of what the remote is seen to hold of each ref of
    commits put at the commit given, one the remote took, where it holds none or an ancestor of it, never back past
    what a fetch brought meanwhile. A fetch moves those refs outside the lock, so each of their moves names the tip it
    read, and where a fetch moved one first, or held its lock, they are read again and the transaction is made again,
    at most common.ATTEMPTS times; the lines given name refs no fetch moves. Git moves the refs of a transaction one
    by one in the order given, and a reader with no lock lists the copies before what the remote is seen to hold, so
    what the remote is seen to hold moves first: no reader finds a copy ahead of it, which reads as a ref a hand
    rewrote at the remote (rule 368)."""
    wanted = {incoming_of(ref): commit for ref, commit in commits.items()}
    for attempt in range(common.ATTEMPTS):
        now = git.read_anew(store(), sorted(wanted))
        ahead = [moved(name, now.get(name), commit) for name, commit in wanted.items() if now.get(name) != commit and (now.get(name) is None or git.is_ancestor(store(), now[name], commit))]
        if not lines and not ahead:
            return
        try:
            git.transaction(store(), [*ahead, *lines])
            return
        except git.GitError:
            if attempt + 1 == common.ATTEMPTS:
                raise
            common.pause()


def take_in(refs: Sequence[str]) -> list[str]:
    """Rule 387: sets each ref given and its copy to its incoming tip, what the last fetch saw the remote hold, where
    that tip differs from the copy, descends from it, since a copy moves only forward, and is the local tip or a
    descendant of it, or the ref is new here, with no copy, since one a hand took away here stays away (rule 383), and
    where the incoming chain carries the action id of every part pending
    on the ref, which it records accepted; any other ref given is left alone. Under the lock, as one step: one record
    taken, durable, with the commit it puts each copy at and the parts it accepts, then one transaction of the refs
    and the copies, then the mark. The first taking in of a state repository with no log, as a join's, writes the
    log, whose header names the first commit of the incoming main. Answers the refs it took in."""
    with locked():
        hold = holding()
        if hold.broken is not None:
            raise Broken(hold.broken)
        if hold.log.records and foreign(hold.log) and kept_here(hold.log):
            raise Broken(foreign_words(hold.log))
        live = hold.log.live()
        known = git.read_anew(store(), sorted({name for ref in refs for name in (ref, copy_of(ref), incoming_of(ref))}))
        copies: dict[str, str] = {}
        carried: dict[str, list[str]] = {}
        lines: list[str] = []
        for ref in refs:
            incoming, copy, tip = known.get(incoming_of(ref)), known.get(copy_of(ref)), known.get(ref)
            if incoming is None or incoming == copy or (copy is not None and not git.is_ancestor(store(), copy, incoming)):
                continue
            if (tip is None and copy is not None) or (tip is not None and tip != incoming and not git.is_ancestor(store(), tip, incoming)):
                continue
            ids = [item.id for item in live.values() if item.pending and any(part["ref"] == ref for part in item.open_parts())]
            held = {action_in(message) for _, _, message in git.line_of(store(), incoming, stop=copy)} if ids else set()
            if not set(ids) <= held:
                continue
            for eid in ids:
                carried.setdefault(eid, []).append(ref)
            copies[ref] = incoming
            lines.append(moved(copy_of(ref), copy, incoming))
            if tip != incoming:
                lines.append(moved(ref, tip, incoming))
        if not copies:
            return []
        written(hold, [{"kind": "taken", "copies": copies, "accepted": carried, "at": common.now()}])
        git.transaction(store(), lines)
        applied()
        return sorted(copies)


def replay(refs: Sequence[str]) -> dict[str, list[str]]:
    """Rule 389: builds the refs given again on what the remote holds, their incoming refs, together, under the lock:
    every pending entry whose action id a commit of an incoming chain carries is recorded accepted; a ref with a
    commit no entry made between its copy and its tip is left alone; every other ref starts from its incoming tip,
    and every pending entry is taken in the log's order and judged as a whole on the refs as the replay built them so
    far, landing or held back with its reasons, or dropped where nobody asked for it (UNASKED), rule 354. Every ref
    with parts pending that is not given, or has no incoming ref, is built again with them on its copy in the same
    step, so that a part that reads another ref, as a comment's anchor reads the text main holds, reads it as the
    replay built it, rule 389. A ref whose incoming tip is no descendant of its copy is left
    alone,
    since a copy moves only forward, and a ref whose rebuilt tip is the tip it has does not move. Before its record it
    checks that every ref it judged is its incoming tip with the parts that landed on it applied, in the log's order.
    Its outcome is written once: one record replayed, durable, with the commit it puts each copy at and every
    verdict, then one transaction of the refs and the copies, then the mark. Answers the reasons of each entry held
    back."""
    with locked():
        hold = holding()
        if hold.broken is not None:
            raise Broken(hold.broken)
        if foreign(hold.log) and kept_here(hold.log):
            raise Broken(foreign_words(hold.log))
        log = hold.log
        live = log.live()
        incoming = git.listing(store(), [INCOMING])
        chosen = [ref for ref in refs if incoming_of(ref) in incoming]
        known = git.read_anew(store(), sorted({*chosen, *(copy_of(ref) for ref in chosen)}))
        logged = {record.payload["entry"]["id"] for record in log.records if record.payload["kind"] == "entry"}
        passed: dict[str, list[str]] = {}
        judged: set[str] = set()
        for ref in chosen:
            copy = known.get(copy_of(ref))
            tip = known.get(ref)
            if copy is not None and not git.is_ancestor(store(), copy, incoming[incoming_of(ref)]):
                continue
            carried = {action_in(message) for _, _, message in git.line_of(store(), incoming[incoming_of(ref)], stop=copy)}
            for item in live.values():
                if item.pending and item.id in carried and any(part["ref"] == ref for part in item.open_parts()):
                    passed.setdefault(item.id, []).append(ref)
                    item.accepted.add(ref)
            if tip is not None and tip != copy:
                local = {action_in(message) for _, _, message in git.line_of(store(), tip, stop=incoming[incoming_of(ref)])}
                if not local <= logged:
                    continue
            judged.add(ref)
        linked = {part["ref"] for item in live.values() if item.pending for part in item.open_parts() if any(other["ref"] in judged for other in item.open_parts())}
        pending_on = {part["ref"] for item in live.values() if item.pending for part in item.open_parts()}
        others = (linked | (pending_on - set(chosen))) - judged
        more = git.read_anew(store(), sorted({*others, *(copy_of(ref) for ref in others)}))
        tips = {ref: known.get(ref) for ref in judged} | {ref: more.get(ref) for ref in others}
        starts = {ref: incoming[incoming_of(ref)] for ref in judged} | {ref: more.get(copy_of(ref)) for ref in others}
        landed: dict[str, list[str]] = {}
        moves, verdicts, shows = rebuilt(log, live, judged | others, tips, starts, judged, landed)
        copies = {ref: incoming[incoming_of(ref)] for ref in judged}
        if not copies and not passed:
            return {}
        for ref in sorted(judged):
            built_on(ref, moves.get(ref, tips.get(ref)), copies[ref], landed.get(ref, []))
        dropped = [eid for eid in verdicts if live[eid].entry.get(UNASKED)]
        verdicts = {eid: reasons for eid, reasons in verdicts.items() if eid not in dropped}
        shows = {eid: shown for eid, shown in shows.items() if eid not in dropped}
        written(hold, [{"kind": "replayed", "copies": copies, "others": sorted(others), "accepted": passed, "held": verdicts, "at": common.now()} | ({"shows": shows} if shows else {}) | ({"dropped": dropped} if dropped else {})])
        current = {**known, **more}
        lines = [moved(copy_of(ref), current.get(copy_of(ref)), commit) for ref, commit in copies.items() if current.get(copy_of(ref)) != commit]
        lines += [moved(ref, current.get(ref), new) for ref, new in moves.items()]
        if lines:
            git.transaction(store(), lines)
        for eid in verdicts:
            held_back(live[eid].entry)
        applied()
        return verdicts


class Unbuilt(Exception):
    """Rule 384, (g): a replay whose rebuilt ref is not its incoming tip with the parts that landed on it applied, a
    fault of the program, which stops it before it writes its record or moves a ref."""


def built_on(ref: str, tip: str | None, base: str, ids: Sequence[str]) -> None:
    """Rule 384, (g): checks that the ref's rebuilt tip is the base with the entries of ids applied on it in their
    order, each as one commit on the one before; raises Unbuilt where it is not."""
    chain = [] if tip is None or tip == base else git.line_of(store(), tip, stop=base)
    found = [action_in(message) for _, _, message in reversed(chain)]
    linear = all(chain[n][1] == [chain[n + 1][0]] for n in range(len(chain) - 1)) and (not chain or chain[-1][1] == [base])
    if tip is None or not linear or found != list(ids):
        raise Unbuilt(f"the replay built {ref} as {tip}, which is not {base} with the entries {list(ids)} applied on it, carrying {found}")


def copied_to(target: Path) -> None:
    """Rule 412: the log copied whole to the file given, by a new file and a rename, for a backup that holds the lock;
    nothing where there is no log."""
    holding()
    if not path().is_file():
        return
    new = target.with_name(f".{target.name}.new")
    new.write_bytes(path().read_bytes())
    os.replace(new, target)


def started() -> None:
    """Rule 383: what every command and the server do as they start: where the log, read with no lock, ends in a
    torn tail or a step with no mark, recovery under the lock, so that a stop between a record and its mark is
    finished by the next process; a log that ends in its mark costs a read of the file alone and waits for no holder
    of the lock. One that cannot be finished leaves a read to go on, and the next write meets it; so does a current
    that names no state repository, rule 407, which what needs one refuses."""
    try:
        log = read()
    except common.Refused:
        return
    if log.broken is not None or (log.torn is None and not log.unfinished()):
        return
    try:
        recover()
    except (common.Refused, git.GitError, OSError):
        return


def stopped() -> str | None:
    """Rule 384, items 2 and 7: why nothing of the state repository may be written or pushed, None where its log
    holds nothing that stops them; read with no lock, as the pusher does before every push."""
    log = read()
    if log.broken is not None:
        return log.broken
    if log.records and foreign(log) and kept_here(log):
        return foreign_words(log)
    return None


def recover() -> None:
    """Rule 383: recovery alone, which every holder of the lock runs first."""
    with locked():
        pass
