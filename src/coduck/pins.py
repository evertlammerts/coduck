"""The reviewer's pins, kept on this machine and outside git: pins.json in the state folder, the projects pinned and,
rules 151 and 151b, the views pinned of Issues and of the Reviews list, each in the order it was pinned, readable by its user alone and replaced at once
under a lock, so that a reader finds the old pins or the new ones and no pin is lost when two writes meet. The file
is in format 1 while no view is pinned and in format 2 while one is, and this version reads both. A name that is no
project stays until it is unpinned. A file this version cannot read is refused as a whole, never repaired."""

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
# The format of a file that holds a pinned view, rule 151.
VIEWS_FORMAT = 2
UNREADABLE = "0" * 16
NAME_LENGTH = 80
QUERY_LENGTH = 2000
NAME_RULE = f"a view's name is one line of 1 to {NAME_LENGTH} characters, neither . nor .."
QUERY_RULE = f"a view's query is what follows the ? of the address of its page, one line of at most {QUERY_LENGTH} characters without #"
# The pages a view is of, rule 151b: Issues and the Reviews list.
PAGES = ("issues", "reviews")
PAGE_RULE = "a view's page is issues or reviews"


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


def is_name(value: object) -> bool:
    """Rule 147: a view's name as the file keeps it, one line of 1 to 80 characters."""
    return isinstance(value, str) and 0 < len(value) <= NAME_LENGTH and not common.CONTROL.search(value)


def is_query(value: object) -> bool:
    """Rule 147: a view's query as the file keeps it, one line of at most 2000 characters without #, text that CoDuck
    keeps without reading it."""
    return isinstance(value, str) and len(value) <= QUERY_LENGTH and "#" not in value and not common.CONTROL.search(value)


def is_format(value: object, form: int) -> bool:
    # A JSON true reads as a Python value equal to 1, which the schema tells apart from the number.
    return not isinstance(value, bool) and value == form


def pins_in(data: bytes) -> tuple[list[str], list[dict[str, str]]]:
    """The projects and the views a pins file holds: an object of format 1 and the projects, with no view, or of format
    2, the projects and the views; the projects a list of names, the views a list of objects of a name, a page and a
    query, no two of one name and no two of one page of one query, and nothing else, as the schemas of the two formats
    say, rules 151b and 151c."""
    try:
        found = json.loads(data)
    except (ValueError, RecursionError):
        raise unreadable() from None
    if not isinstance(found, dict) or "format" not in found:
        raise unreadable()
    if set(found) == {"format", "projects"} and is_format(found["format"], FORMAT):
        views: object = []
    elif set(found) == {"format", "projects", "views"} and is_format(found["format"], VIEWS_FORMAT):
        views = found["views"]
    else:
        raise unreadable()
    names = found["projects"]
    if not isinstance(names, list) or not all(isinstance(name, str) and name for name in names) or len(set(names)) != len(names):
        raise unreadable()
    if not isinstance(views, list) or not all(isinstance(view, dict) and set(view) == {"name", "page", "query"} and is_name(view["name"]) and view["page"] in PAGES and is_query(view["query"]) for view in views):
        raise unreadable()
    if len({view["name"] for view in views}) != len(views) or len({(view["page"], view["query"]) for view in views}) != len(views):
        raise unreadable()
    return names, [{"name": view["name"], "page": view["page"], "query": view["query"]} for view in views]


def both() -> tuple[list[str], list[dict[str, str]]]:
    """The projects and the views pinned; none before the first pin."""
    data = raw()
    return ([], []) if data is None else pins_in(data)


def read() -> list[str]:
    """The names of the projects pinned, in the order they were pinned; none before the first pin."""
    return both()[0]


def views() -> list[dict[str, str]]:
    """The views pinned, each its name, its page and its query, in the order they were pinned; none before the
    first."""
    return both()[1]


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


def save(names: list[str], pinned: list[dict[str, str]]) -> None:
    """Replaces the pins file at once with the projects and the views, as a file readable by its user alone, in format
    1 while no view is pinned, so that a file no view touched stays one that a version before 1.1.0 reads."""
    where = path()
    held = {"format": FORMAT, "projects": names} if not pinned else {"format": VIEWS_FORMAT, "projects": names, "views": pinned}
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=where.parent, prefix=f".{where.name}.", delete=False) as out:
        try:
            out.write(json.dumps(held, indent=2) + "\n")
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
def held() -> Generator[tuple[list[str], list[dict[str, str]]]]:
    """The projects and the views pinned under a lock, written back when the block changed either."""
    folder = common.state_dir()
    folder.mkdir(parents=True, exist_ok=True)
    lock = os.open(folder / "pins.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        names, pinned = both()
        before = (list(names), [dict(view) for view in pinned])
        yield names, pinned
        if (names, pinned) != before:
            save(names, pinned)
    finally:
        os.close(lock)


def pin(name: str) -> list[str]:
    """The project of the name pinned last, unless it is pinned already; the views stay. Answers the projects."""
    with held() as (names, _):
        if name not in names:
            names.append(name)
        return list(names)


def unpin(name: str) -> list[str]:
    """The project of the name taken out of the pins, where it must be; the views stay. Answers the projects."""
    with held() as (names, _):
        if name not in names:
            raise common.NotFound(f"{name} is not pinned")
        names.remove(name)
        return list(names)


def view_name(value: object) -> str:
    """Rule 147: a view's name as a request gives it, kept without the white space at its ends; neither . nor .., which
    a browser resolves away as a segment of the address that renames or unpins the view. The file's reader takes
    them, so that a view written so by hand is still read and shown."""
    if not isinstance(value, str) or not is_name(value.strip()) or value.strip() in (".", ".."):
        raise common.Malformed(NAME_RULE)
    return value.strip()


def view_query(value: object) -> str:
    """Rule 147: a view's query as a request gives it, kept as it is."""
    if not isinstance(value, str) or not is_query(value):
        raise common.Malformed(QUERY_RULE)
    return value


def view_page(value: object) -> str:
    """Rule 151b: the page of a view as a request gives it."""
    if not isinstance(value, str) or value not in PAGES:
        raise common.Malformed(PAGE_RULE)
    return value


def taken(pinned: list[dict[str, str]], name: str, query: tuple[str, str] | None = None, mover: str | None = None) -> None:
    """Rules 146 and 151c: refuses a name that a view pinned holds already, of either page, or a page and a query
    that a view holds already, in words that name that view; the view named mover, which a rename moves, does not
    count."""
    others = [view for view in pinned if view["name"] != mover]
    if any(view["name"] == name for view in others):
        raise common.Refused(f"a view named {name} is pinned already")
    twin = next((view for view in others if (view["page"], view["query"]) == query), None)
    if twin is not None:
        raise common.Refused(f"this view is pinned already, as {twin['name']}")


def index_of(pinned: list[dict[str, str]], name: str) -> int:
    found = next((at for at, view in enumerate(pinned) if view["name"] == name), None)
    if found is None:
        raise common.NotFound(f"no view named {name} is pinned")
    return found


def pin_view(name: object, page: object, query: object) -> list[dict[str, str]]:
    """Rules 143, 146, 151b and 151c: a view of a page pinned last under its name, refused where a view of either page
    holds the name, or a view of that page the query, already; the projects stay. Answers the views."""
    given, of, asked = view_name(name), view_page(page), view_query(query)
    with held() as (_, pinned):
        taken(pinned, given, (of, asked))
        pinned.append({"name": given, "page": of, "query": asked})
        return [dict(view) for view in pinned]


def rename_view(name: str, new: object) -> list[dict[str, str]]:
    """Rules 145 and 146: the view of the name given another name, in its place among the views, refused where another
    view holds that name. Answers the views."""
    given = view_name(new)
    with held() as (_, pinned):
        at = index_of(pinned, name)
        taken(pinned, given, mover=name)
        pinned[at] = pinned[at] | {"name": given}
        return [dict(view) for view in pinned]


def unpin_view(name: str) -> list[dict[str, str]]:
    """Rule 145: the view of the name taken out of the pins, where it must be; the projects stay. Answers the views."""
    with held() as (_, pinned):
        del pinned[index_of(pinned, name)]
        return [dict(view) for view in pinned]
