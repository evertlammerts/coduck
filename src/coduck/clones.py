"""The registry of clones, rules 360 and 430: clones.json in the state folder names, for each product, the clones of
it on this machine by their shared git directories, in the order they were added. Which folder holds a product's
code is a fact of one machine, so it lives here and in no record of the state repository. The file is replaced at
once, by a temporary file, fsync and a rename, under the lock an open holds, so that a reader finds the old registry
or the new one and two adds at once lose no clone. A file this version cannot read holds no clone for every reader,
and every write refuses it, writing nothing; nothing repairs it."""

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


def loaded() -> tuple[dict[str, list[str]], str | None]:
    """Every product's clones as the file holds them, none where there is no file, with why this version cannot read
    the file, whatever keeps it from being read, None where it can; a file it cannot read holds no clone."""
    try:
        data = path().read_bytes()
    except FileNotFoundError:
        return {}, None
    except OSError as error:
        return {}, error.strerror or str(error)
    try:
        held = json.loads(data)
    except (ValueError, RecursionError):
        return {}, "it holds no JSON"
    if not isinstance(held, dict) or set(held) != {"format", "clones"}:
        return {}, "it is no object of a format and the clones"
    if held["format"] != FORMAT or isinstance(held["format"], bool):
        return {}, f"it is in format {json.dumps(held['format'])}, and this version reads format {FORMAT}"
    found = held["clones"]
    if not isinstance(found, dict) or not all(isinstance(paths, list) and all(isinstance(item, str) and item.startswith("/") for item in paths) for paths in found.values()):
        return {}, "its clones are not each product's list of absolute paths"
    return found, None


def read() -> dict[str, list[str]]:
    """Rule 430: every product's clones as the file holds them, for every reader: none where there is no file, and
    none where this version cannot read it."""
    return loaded()[0]


def writable() -> dict[str, list[str]]:
    """Rule 430: the registry as a write starts from it, refused where this version cannot read the file, so that
    the write writes nothing."""
    found, why = loaded()
    if why is not None:
        raise common.Refused(f"the registry of clones {path()} cannot be read: {why}; mend it or take it away")
    return found


def present(git_dir: str | Path) -> bool:
    """Rule 430: whether the folder of a clone still holds a git directory, a file HEAD in it, asked of the file
    system and of no git."""
    return (Path(git_dir) / "HEAD").is_file()


def of(product: str) -> list[Path]:
    """Rule 430: the clones of the product on this machine whose folder still holds a git directory, in the order
    they were added."""
    return [Path(item) for item in read().get(product, []) if present(item)]


def products_of(git_dir: Path) -> list[str]:
    """Rule 430: the products whose lists hold the clone, a shared git directory, in the order of the file."""
    return [product for product, paths in read().items() if str(git_dir) in paths]


@contextmanager
def held() -> Generator[None]:
    lock = common.state_dir() / LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        git.forget_refs()
        yield


def add(product: str, git_dir: Path) -> bool:
    """Rules 360 and 430: names the clone, a shared git directory, among the product's clones, at their end, under
    the lock, and answers whether it was added; a clone the list holds already stays where it is, found with no lock,
    since a lock taken forgets the refs an operation read."""
    if str(git_dir) in read().get(product, []):
        return False
    with held():
        return added(product, git_dir)


def added(product: str, git_dir: Path) -> bool:
    """add, for a caller that holds the lock already."""
    registry = writable()
    if str(git_dir) in registry.get(product, []):
        return False
    registry.setdefault(product, []).append(str(git_dir))
    save(registry)
    return True


def drop(git_dir: Path, product: str | None = None) -> list[str]:
    """Rule 430: takes the clone, a shared git directory, out of the list of the product given, or out of every list,
    under the lock, and answers the products whose lists held it, in the order of the file; with none, it writes
    nothing."""
    with held():
        registry = writable()
        dropped = [name for name, paths in registry.items() if (product is None or name == product) and str(git_dir) in paths]
        if dropped:
            save({name: [item for item in paths if name not in dropped or item != str(git_dir)] for name, paths in registry.items()})
        return dropped


def save(registry: dict[str, list[str]]) -> None:
    """Rules 360, 422 and 430: replaces the file with the registry, each clone once, but for those whose folder holds
    no git directory and the products whose list is then empty, and moves the signal of a change, since the list of
    reviews reads the registry."""
    kept = {product: listed for product, paths in registry.items() if (listed := [item for item in dict.fromkeys(paths) if present(item)])}
    where = path()
    where.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=where.parent, prefix=f".{where.name}.", delete=False) as out:
        try:
            out.write(json.dumps({"format": FORMAT, "clones": kept}, indent=2, ensure_ascii=False) + "\n")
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
    common.signal()
