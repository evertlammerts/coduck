"""The reviewer's pins, kept on this machine and outside git: pins.json in the state folder, the projects pinned,
the views pinned of Issues and of the Reviews list, rules 151 and 151b, and the stars on issues and reviews, rules
186 to 191, each in the order it was set, readable by its user alone and replaced at once under a lock, so that a
reader finds the old pins or the new ones and no pin is lost when two writes meet. The file is in format 3 while a
star is set, else in format 2 while a view is pinned, else in format 1, and this version reads all three. A name
that is no project, issue or review stays until it is unpinned or its star taken away. A file this version cannot
read is refused as a whole, never repaired."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from coduck import common, git

FORMAT = 1
# The format of a file that holds a pinned view, rule 151, and of one that holds a star, rule 191.
VIEWS_FORMAT = 2
STARS_FORMAT = 3
UNREADABLE = "0" * 16
NAME_LENGTH = 80
QUERY_LENGTH = 2000
NAME_RULE = f"a view's name is one line of 1 to {NAME_LENGTH} characters, neither . nor .."
QUERY_RULE = f"a view's query is what follows the ? of the address of its page, one line of at most {QUERY_LENGTH} characters without #"
# The pages a view is of, rule 151b: Issues and the Reviews list.
PAGES = ("issues", "reviews")
PAGE_RULE = "a view's page is issues or reviews"
# The kind of thing each list of stars marks, by the folder the file and the routes name it by.
STARRED = {"issues": "issue", "reviews": "review"}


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


def no_stars() -> dict[str, list[str]]:
    return {folder: [] for folder in STARRED}


@dataclass
class Pins:
    """What the pins file holds: the projects pinned, the views pinned, and the names starred of each kind by its
    folder, each in the order it was set."""

    projects: list[str] = field(default_factory=list)
    views: list[dict[str, str]] = field(default_factory=list)
    stars: dict[str, list[str]] = field(default_factory=no_stars)

    def copy(self) -> Pins:
        return Pins(list(self.projects), [dict(view) for view in self.views], {folder: list(names) for folder, names in self.stars.items()})


def is_names(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(name, str) and name for name in value) and len(set(value)) == len(value)


def pins_in(data: bytes) -> Pins:
    """What a pins file holds: an object of format 1 and the projects, with no view and no star, of format 2, the
    projects and the views, with no star, or of format 3, the projects, the views and the stars; the projects a list
    of names, the views a list of objects of a name, a page and a query, no two of one name and no two of one page of
    one query, the stars an object of the issues and the reviews, each a list of names, and nothing else, as the
    schemas of the three formats say, rules 151b, 151c and 191."""
    try:
        found = json.loads(data)
    except (ValueError, RecursionError):
        raise unreadable() from None
    if not isinstance(found, dict) or "format" not in found:
        raise unreadable()
    views: object = []
    stars: object = no_stars()
    if set(found) == {"format", "projects"} and is_format(found["format"], FORMAT):
        pass
    elif set(found) == {"format", "projects", "views"} and is_format(found["format"], VIEWS_FORMAT):
        views = found["views"]
    elif set(found) == {"format", "projects", "views", "stars"} and is_format(found["format"], STARS_FORMAT):
        views, stars = found["views"], found["stars"]
    else:
        raise unreadable()
    names = found["projects"]
    if not is_names(names):
        raise unreadable()
    if not isinstance(views, list) or not all(isinstance(view, dict) and set(view) == {"name", "page", "query"} and is_name(view["name"]) and view["page"] in PAGES and is_query(view["query"]) for view in views):
        raise unreadable()
    if len({view["name"] for view in views}) != len(views) or len({(view["page"], view["query"]) for view in views}) != len(views):
        raise unreadable()
    if not isinstance(stars, dict) or set(stars) != set(STARRED) or not all(is_names(starred) for starred in stars.values()):
        raise unreadable()
    return Pins(names, [{"name": view["name"], "page": view["page"], "query": view["query"]} for view in views], {folder: stars[folder] for folder in STARRED})


def both() -> Pins:
    """The projects, the views and the stars of the pins file; none before the first pin or star."""
    data = raw()
    return Pins() if data is None else pins_in(data)


def read() -> list[str]:
    """The names of the projects pinned, in the order they were pinned; none before the first pin."""
    return both().projects


def views() -> list[dict[str, str]]:
    """The views pinned, each its name, its page and its query, in the order they were pinned; none before the
    first."""
    return both().views


def stars() -> dict[str, list[str]]:
    """Rule 186: the names starred, of the issues and of the reviews, each in the order starred; two empty lists before
    the first star."""
    return both().stars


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


def stored(pins: Pins) -> dict:
    """Rule 191: the object a pins file holds, in format 3 while a star is set, else in format 2 while a view is
    pinned, else in format 1, so that a file no star touched stays one that 1.1.0 reads and one no view touched one
    that 1.0.0 reads."""
    if any(pins.stars.values()):
        return {"format": STARS_FORMAT, "projects": pins.projects, "views": pins.views, "stars": pins.stars}
    if pins.views:
        return {"format": VIEWS_FORMAT, "projects": pins.projects, "views": pins.views}
    return {"format": FORMAT, "projects": pins.projects}


def save(pins: Pins) -> None:
    """Replaces the pins file at once with what it holds, as a file readable by its user alone, in the format of
    stored."""
    where = path()
    held = stored(pins)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=where.parent, prefix=f".{where.name}.", delete=False) as out:
        try:
            out.write(json.dumps(held, indent=2) + "\n")
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            os.unlink(out.name)
            raise
    os.replace(out.name, where)
    common.signal()
    folder = os.open(where.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


@contextmanager
def held() -> Generator[Pins]:
    """The projects, the views and the stars of the pins file under a lock, written back when the block changed any of
    them."""
    folder = common.state_dir()
    folder.mkdir(parents=True, exist_ok=True)
    lock = os.open(folder / "pins.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        git.forget_refs()
        pins = both()
        before = pins.copy()
        yield pins
        if pins != before:
            save(pins)
    finally:
        os.close(lock)


def pin(name: str) -> list[str]:
    """The project of the name pinned last, unless it is pinned already; the views and the stars stay. Answers the
    projects."""
    with held() as pins:
        if name not in pins.projects:
            pins.projects.append(name)
        return list(pins.projects)


def unpin(name: str) -> list[str]:
    """The project of the name taken out of the pins, where it must be; the views and the stars stay. Answers the
    projects."""
    with held() as pins:
        if name not in pins.projects:
            raise common.NotFound(f"{name} is not pinned")
        pins.projects.remove(name)
        return list(pins.projects)


def star(folder: str, name: str) -> dict[str, list[str]]:
    """Rules 186 and 187: the thing of the kind the folder names, issues or reviews, starred last, unless it is starred
    already; whether the name is one of the kind is the caller's to ask. The projects and the views stay. Answers the
    stars."""
    with held() as pins:
        if name not in pins.stars[folder]:
            pins.stars[folder].append(name)
        return pins.copy().stars


def unstar(folder: str, name: str) -> dict[str, list[str]]:
    """Rules 186 and 189: the star of the thing of the kind the folder names taken away, where it must be set, whether
    the thing is still there or not. Answers the stars."""
    with held() as pins:
        if name not in pins.stars[folder]:
            raise common.NotFound(f"{STARRED[folder]} {name} is not starred")
        pins.stars[folder].remove(name)
        return pins.copy().stars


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
    holds the name, or a view of that page the query, already; the projects and the stars stay. Answers the views."""
    given, of, asked = view_name(name), view_page(page), view_query(query)
    with held() as pins:
        taken(pins.views, given, (of, asked))
        pins.views.append({"name": given, "page": of, "query": asked})
        return pins.copy().views


def rename_view(name: str, new: object) -> list[dict[str, str]]:
    """Rules 145 and 146: the view of the name given another name, in its place among the views, refused where another
    view holds that name. Answers the views."""
    given = view_name(new)
    with held() as pins:
        at = index_of(pins.views, name)
        taken(pins.views, given, mover=name)
        pins.views[at] = pins.views[at] | {"name": given}
        return pins.copy().views


def unpin_view(name: str) -> list[dict[str, str]]:
    """Rule 145: the view of the name taken out of the pins, where it must be; the projects and the stars stay. Answers
    the views."""
    with held() as pins:
        del pins.views[index_of(pins.views, name)]
        return pins.copy().views
