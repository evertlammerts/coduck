"""The registry of clones, rule 360: clones.json in the state folder names, for each product, the clones of it on this
machine by their shared git directories, in the order they were added. Which folder holds a product's code is a
fact of one machine, so it lives here and in no record of the state repository. The file is replaced at once, by a
temporary file, fsync and a rename, under the lock an open holds, so that a reader finds the old registry or the new
one and two adds at once lose no clone. A file this version cannot read is refused as a whole, never repaired."""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from coduck import common, git

FORMAT = 1
# Held while an open names its review and creates its ref, and while the registry changes.
LOCK = "reviews.lock"


def path() -> Path:
    return common.state_dir() / "clones.json"


def unreadable() -> common.Refused:
    return common.Refused(f"the registry of clones {path()} holds what this version cannot read; mend it or move it away")


def read() -> dict[str, list[str]]:
    """Every product's clones as the file holds them, none where there is no file; refused for a file this version
    cannot read, whatever keeps it from being read."""
    try:
        data = path().read_bytes()
    except FileNotFoundError:
        return {}
    except OSError:
        raise unreadable() from None
    try:
        held = json.loads(data)
    except ValueError:
        raise unreadable() from None
    found = held.get("clones") if isinstance(held, dict) and set(held) == {"format", "clones"} and held["format"] == FORMAT and not isinstance(held["format"], bool) else None
    if not isinstance(found, dict) or not all(isinstance(paths, list) and all(isinstance(item, str) and item.startswith("/") for item in paths) for paths in found.values()):
        raise unreadable()
    return found


def of(product: str) -> list[Path]:
    """The clones of the product on this machine, in the order they were added."""
    return [Path(item) for item in read().get(product, [])]


@contextmanager
def held() -> Generator[None]:
    lock = common.state_dir() / LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        git.forget_refs()
        yield


def add(product: str, git_dir: Path) -> None:
    """Rule 360: names the clone, a shared git directory, among the product's clones, at their end, under the lock."""
    with held():
        added(product, git_dir)


def added(product: str, git_dir: Path) -> None:
    """add, for a caller that holds the lock already; a clone named already stays where it is."""
    registry = read()
    paths = registry.setdefault(product, [])
    if str(git_dir) in paths:
        return
    paths.append(str(git_dir))
    save(registry)


def save(registry: dict[str, list[str]]) -> None:
    where = path()
    where.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=where.parent, prefix=f".{where.name}.", delete=False) as out:
        try:
            out.write(json.dumps({"format": FORMAT, "clones": registry}, indent=2, ensure_ascii=False) + "\n")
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
