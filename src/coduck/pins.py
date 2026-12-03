"""The projects the reviewer pinned, kept on this machine and outside git: pins.json in the state folder, in format 1,
the names in the order they were pinned, readable by its user alone and replaced at once under a lock, so that a
reader finds the old pins or the new ones and no pin is lost when two writes meet. A name that is no project stays
until it is unpinned. A file this version cannot read is refused as a whole, never repaired."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from coduck import common

FORMAT = 1
UNREADABLE = "0" * 16


def path() -> Path:
    return common.state_dir() / "pins.json"


def unreadable() -> common.Refused:
    return common.Refused(f"the pins file {path()} holds what this version cannot read; move it away")


def raw() -> bytes | None:
    """The bytes of the pins file, None when there is none; refused as a file this version cannot read whatever else
    keeps it from being read, as a folder in its place or no permission."""
    try:
        return path().read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        raise unreadable() from None


def names_in(data: bytes) -> list[str]:
    """The names a pins file holds: an object of the format and the projects, a list of names each once, and nothing
    else, as its schema says."""
    try:
        found = json.loads(data)
    except (ValueError, RecursionError):
        raise unreadable() from None
    if not isinstance(found, dict) or set(found) != {"format", "projects"}:
        raise unreadable()
    form, names = found["format"], found["projects"]
    # A JSON true reads as a Python value equal to 1, which the schema tells apart from the number.
    if isinstance(form, bool) or form != FORMAT or not isinstance(names, list) or not all(isinstance(name, str) and name for name in names) or len(set(names)) != len(names):
        raise unreadable()
    return names


def read() -> list[str]:
    """The names pinned, in the order they were pinned; none before the first pin."""
    data = raw()
    return [] if data is None else names_in(data)


def told() -> tuple[list[str], str | None]:
    """The names pinned and None, or no names and the words of the refusal where the file cannot be read, for an
    answer that holds the pins beside other things and must not fail for them."""
    try:
        return read(), None
    except common.Refused as refused:
        return [], str(refused)


def digest() -> str | None:
    """Sixteen hex digits that change with the bytes of the pins file, None when there is none, and UNREADABLE when
    the file cannot be read at all, so that a poll never fails for it."""
    try:
        data = raw()
    except common.Refused:
        return UNREADABLE
    return None if data is None else hashlib.sha256(data).hexdigest()[:16]


def save(names: list[str]) -> None:
    """Replaces the pins file at once with the names, as a file readable by its user alone."""
    where = path()
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=where.parent, prefix=f".{where.name}.", delete=False) as out:
        try:
            out.write(json.dumps({"format": FORMAT, "projects": names}, indent=2) + "\n")
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            os.unlink(out.name)
            raise
    os.replace(out.name, where)
    folder = os.open(where.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


@contextmanager
def held() -> Generator[list[str]]:
    """The pins under a lock, written back when the block changed them."""
    folder = common.state_dir()
    folder.mkdir(parents=True, exist_ok=True)
    lock = os.open(folder / "pins.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        names = read()
        before = list(names)
        yield names
        if names != before:
            save(names)
    finally:
        os.close(lock)


def pin(name: str) -> list[str]:
    """The name pinned last, unless it is pinned already. Answers the pins."""
    with held() as names:
        if name not in names:
            names.append(name)
        return list(names)


def unpin(name: str) -> list[str]:
    """The name taken out of the pins, where it must be. Answers the pins."""
    with held() as names:
        if name not in names:
            raise common.NotFound(f"{name} is not pinned")
        names.remove(name)
        return list(names)
