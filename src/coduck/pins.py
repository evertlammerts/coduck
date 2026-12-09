"""The reviewer's pins, kept in the state repository, rules 415 to 419: the ref refs/coduck/pins/home, whose tree holds
pins.json alone, with the projects pinned, the views pinned of Issues and of the Reviews list, rules 151 and 151b,
and the stars on issues and reviews, rules 186 to 191, each in the order it was set. Every pin, unpin, pin of a
view, its rename and its unpin, star and removal of a star is an entry of the log of actions and one commit on the
ref, judged by the landing rules of model.Pins when it is made and on a replay, so that pins made on two instances
all land in the order they landed. pins.json is in format 3 while a star is set, else in format 2 while a view is
pinned, else in format 1, and this version reads all three. A name that is no project, issue or review stays until
it is unpinned or its star taken away. A pins ref this version cannot read is refused as a whole, never repaired."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from coduck import actions, common, git, model
from coduck import state as store

REF = actions.PINS + "home"
FILE = "pins.json"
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
# The kind of thing each list of stars marks, by the folder pins.json and the routes name it by.
STARRED = {"issues": "issue", "reviews": "review"}
UNREADABLE_WORDS = f"the pins ref {REF} holds what this version cannot read: upgrade CoDuck if a newer version wrote it, else mend it by hand"


def unreadable() -> common.Refused:
    return common.Refused(UNREADABLE_WORDS)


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
    """What pins.json holds: the projects pinned, the views pinned, and the names starred of each kind by its folder,
    each in the order it was set."""

    projects: list[str] = field(default_factory=list)
    views: list[dict[str, str]] = field(default_factory=list)
    stars: dict[str, list[str]] = field(default_factory=no_stars)

    def copy(self) -> Pins:
        return Pins(list(self.projects), [dict(view) for view in self.views], {folder: list(names) for folder, names in self.stars.items()})


def is_names(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(name, str) and name for name in value) and len(set(value)) == len(value)


def pins_in(data: bytes) -> Pins:
    """What pins.json holds: an object of format 1 and the projects, with no view and no star, of format 2, the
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


def content(where: Path, commit: str | None) -> Pins:
    """Rule 415: what a commit of the pins ref holds, none for no commit: a tree of pins.json alone, a plain file that
    pins_in reads; anything else is refused as a whole. Read through the batch of the state repository, rule 426."""
    if commit is None:
        return Pins()
    (entries,) = git.tree_modes(where, [f"{commit}:"])
    if entries is None or set(entries) != {FILE} or entries[FILE][0] not in git.PLAIN_MODES:
        raise unreadable()
    (data,) = git.read_blobs(where, [entries[FILE][1]])
    if data is None:
        raise unreadable()
    return pins_in(data)


def both() -> Pins:
    """The projects, the views and the stars at the tip of the pins ref; none before the first pin or star."""
    where = store.repository()
    return Pins() if where is None else content(where, git.ref_commit(where, REF))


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
    """The names pinned and None, or no names and the words of the refusal where the pins cannot be read, for an
    answer that holds the pins beside other things and must not fail for them."""
    try:
        return read(), None
    except common.Refused as refused:
        return [], str(refused)


def digest(where: Path | None, commit: str | None) -> str | None:
    """Rule 418: what the watch tells of the pins ref, given its tip among the refs the watch listed: its version,
    None where there is none, and UNREADABLE where its content cannot be read, so that a poll never fails for it."""
    if where is None or commit is None:
        return None
    try:
        content(where, commit)
    except common.Refused:
        return UNREADABLE
    return store.version_at(where, commit)


def stored(pins: Pins) -> dict:
    """Rule 191: the object pins.json holds, in format 3 while a star is set, else in format 2 while a view is
    pinned, else in format 1, so that content no star touched stays what 1.1.0 reads and content no view touched what
    1.0.0 reads."""
    if any(pins.stars.values()):
        return {"format": STARS_FORMAT, "projects": pins.projects, "views": pins.views, "stars": pins.stars}
    if pins.views:
        return {"format": VIEWS_FORMAT, "projects": pins.projects, "views": pins.views}
    return {"format": FORMAT, "projects": pins.projects}


def encoded(pins: Pins) -> bytes:
    """The bytes of pins.json that hold the pins, in the form of stored."""
    return (json.dumps(stored(pins), indent=2) + "\n").encode()


# ==== the entries of the pins, rule 416

VERBS = ("pin", "unpin", "rename", "star", "unstar")


def entry_of(by: common.Writer, verb: str, inputs: Mapping[str, Any], over: Mapping[str, Any] | None = None) -> dict:
    """Rules 380 and 416: the entry of the log of one change of the pins, by the writer, made now by the one maker of
    entries, its kind the verb: pin or unpin with inputs {"project": NAME}; pin with {"view": NAME, "page": PAGE,
    "query": QUERY}; unpin with {"view": NAME}; rename with {"name": NEW} over {"view": OLD}; star or unstar with
    {"issue": NAME} or {"review": NAME}. The values are taken as given: a caller checks them first. Rule 390: what
    the list of held actions shows of it is its words, as of a change of main."""
    if verb not in VERBS:
        raise ValueError(f"a change of the pins is one of {', '.join(VERBS)}, not {verb}")
    part = part_of(inputs, over)
    return store.entry(by, subject_of(verb, part), [part], {"words": words_of(verb, part)})


def words_of(verb: str, part: Mapping[str, Any]) -> str:
    """Rule 390: what a change of the pins asks for, in words: the subject of its commit, and for a pin of a view the
    page and the query of the view beside its name, which the subject does not name."""
    inputs, subject = part["inputs"], subject_of(verb, part)
    if verb != "pin" or "view" not in inputs:
        return subject
    return f"{subject}, of {inputs['page']}" + (f" at ?{inputs['query']}" if inputs["query"] else "")


def part_of(inputs: Mapping[str, Any], over: Mapping[str, Any] | None) -> dict:
    """Rule 380: the one part of an entry of the pins, on the pins ref."""
    return {"ref": REF, "inputs": dict(inputs), "over": dict(over or {}), "made": {}}


def subject_of(verb: str, part: Mapping[str, Any]) -> str:
    """Rule 416: the subject of the commit of a change of the pins, its first word the verb: pin project NAME, pin view
    NAME, rename view OLD to NEW, unpin view NAME, star review NAME, unstar issue NAME and the like."""
    inputs = part["inputs"]
    if verb == "rename":
        return f"rename view {part['over']['view']} to {inputs['name']}"
    if verb in ("star", "unstar"):
        kind, name = model.starred_of(model_part(verb, part))
        return f"{verb} {kind} {name}"
    what = "view" if "view" in inputs else "project"
    return f"{verb} {what} {inputs[what]}"


def model_part(verb: str, part: Mapping[str, Any]) -> model.Part:
    return model.Part(verb, part["inputs"], part["over"], part["made"])


def now_of(pins: Pins, exists: bool) -> model.Pins:
    """Rule 416: the pins as the landing rules read them, the stars by the kind of thing they mark."""
    return model.Pins(exists, pins.projects, pins.views, {STARRED[folder]: names for folder, names in pins.stars.items()})


def changed(verb: str, part: Mapping[str, Any], pins: Pins) -> Pins:
    """Rule 416: the pins after a part that lands: a pin or a star last, a rename in its place, an unpin or the removal
    of a star taken out; the rest stays."""
    inputs, after = part["inputs"], pins.copy()
    if verb == "rename":
        after.views = [view | {"name": inputs["name"]} if view["name"] == part["over"]["view"] else view for view in after.views]
    elif verb in ("star", "unstar"):
        kind, name = model.starred_of(model_part(verb, part))
        folder = next(folder for folder, starred in STARRED.items() if starred == kind)
        after.stars[folder] = [*after.stars[folder], name] if verb == "star" else [each for each in after.stars[folder] if each != name]
    elif "view" in inputs:
        after.views = [*after.views, {"name": inputs["view"], "page": inputs["page"], "query": inputs["query"]}] if verb == "pin" else [view for view in after.views if view["name"] != inputs["view"]]
    else:
        after.projects = [*after.projects, inputs["project"]] if verb == "pin" else [name for name in after.projects if name != inputs["project"]]
    return after


def built(where: Path, entry: Mapping[str, Any], part: Mapping[str, Any], parent: str | None, pins: Pins) -> str:
    """Rules 358, 389 and 416: the commit of the entry's part on the pins ref made on the parent, None for a ref that
    does not exist yet, whose pins are given: judged by its landing rule, refused in the words of its reason where it
    does not land, and with its tree unchanged where it lands as nothing; by the entry's writer, at its time. The same
    entry on the same parent makes the same commit."""
    verb = entry["kind"]
    landing = model.lands(model_part(verb, part), now_of(pins, parent is not None))
    if landing.verdict == model.HELD:
        raise common.Refused(landing.reason or "")
    if landing.verdict == model.NOTHING and parent is not None:
        (found,) = git.object_ids(where, [f"{parent}:"])
        if found is None:
            raise unreadable()
        tree = found[0]
    else:
        after = changed(verb, part, pins) if landing.verdict == model.LANDS else pins
        tree = git.write_tree(where, {FILE: git.hash_blobs(where, [encoded(after)])[0]})
    by = store.writer_of(entry)
    message = store.message(subject_of(verb, part), by, over=part["over"], made=entry)
    return git.commit_tree(where, tree, [] if parent is None else [parent], message, by.name, dates=store.dates_of(entry["at"]))


def replayed(where: Path, entry: dict, part: dict, parent: str | None) -> str:
    """Rules 389 and 416: the commit of an entry's part on the pins ref made on the parent, as built makes it, on the
    pins the parent holds; refused, so held back, where the parent holds what this version cannot read."""
    return built(where, entry, part, parent, content(where, parent))


store.applier("pins", replayed)


def write(by: common.Writer, verb: str, inputs: Mapping[str, Any], over: Mapping[str, Any] | None = None, check: Callable[[Pins], None] | None = None) -> tuple[Pins, str | None]:
    """Rules 381 and 416: one change of the pins by the writer, under the write lock, on the pins at the tip of the
    pins ref, the state repository made where there is none: refused where check, today's refusals of the request,
    refuses, and where the landing rule holds it back, in the words of its reason; where it changes nothing, nothing
    is written; else an entry of the log, made durable before the ref moves, its commit, and its mark. The ref is set
    by compare and swap, which under the lock only a hand can make fail: the entry, never answered, then leaves the
    log and the change is made again on what the hand left. Answers the pins after it and the version of the ref."""
    failure = None
    with store.locked():
        for _ in range(common.ATTEMPTS):
            where = store.make()
            tip = git.ref_commit(where, REF)
            pins = content(where, tip)
            if check is not None:
                check(pins)
            landing = model.lands(model_part(verb, part_of(inputs, over)), now_of(pins, tip is not None))
            if landing.verdict == model.HELD:
                raise common.Refused(landing.reason or "")
            if landing.verdict == model.NOTHING:
                return pins, None if tip is None else store.version_at(where, tip)
            made = entry_of(by, verb, inputs, over)
            part = made["parts"][0]
            store.logged(made)
            commit = built(where, made, part, tip, pins)
            try:
                git.update_ref(where, REF, commit, tip)
            except git.GitError as error:
                failure = error
                store.unlogged()
                common.pause()
                continue
            store.marked()
            return changed(verb, part, pins), made["id"]
    raise common.Refused(f"could not update {REF}: {failure}")


def answer(key: str, written: tuple[Pins, str | None]) -> dict:
    """What a route of the pins answers after a write: the projects, the views or the stars, and the version of the
    pins ref, rule 421."""
    pins, version = written
    kept = pins.copy()
    return {key: {"pins": kept.projects, "views": kept.views, "stars": kept.stars}[key], "version": version}


def pin(by: common.Writer, name: str) -> dict:
    """The project of the name pinned last, unless it is pinned already; the views and the stars stay. Answers the
    projects and the version."""
    return answer("pins", write(by, "pin", {"project": name}))


def unpin(by: common.Writer, name: str) -> dict:
    """The project of the name taken out of the pins, where it must be; the views and the stars stay. Answers the
    projects and the version."""

    def check(pins: Pins) -> None:
        if name not in pins.projects:
            raise common.NotFound(f"{name} is not pinned")

    return answer("pins", write(by, "unpin", {"project": name}, check=check))


def star(by: common.Writer, folder: str, name: str) -> dict:
    """Rules 186 and 187: the thing of the kind the folder names, issues or reviews, starred last, unless it is starred
    already; whether the name is one of the kind is the caller's to ask. The projects and the views stay. Answers the
    stars and the version."""
    return answer("stars", write(by, "star", {STARRED[folder]: name}))


def unstar(by: common.Writer, folder: str, name: str) -> dict:
    """Rules 186 and 189: the star of the thing of the kind the folder names taken away, where it must be set, whether
    the thing is still there or not. Answers the stars and the version."""

    def check(pins: Pins) -> None:
        if name not in pins.stars[folder]:
            raise common.NotFound(f"{STARRED[folder]} {name} is not starred")

    return answer("stars", write(by, "unstar", {STARRED[folder]: name}, check=check))


def view_name(value: object) -> str:
    """Rule 147: a view's name as a request gives it, kept without the white space at its ends; neither . nor .., which
    a browser resolves away as a segment of the address that renames or unpins the view. The reader of pins.json
    takes them, so that a view written so by hand is still read and shown."""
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
        raise common.Refused(model.said("view taken", view=name))
    twin = next((view for view in others if (view["page"], view["query"]) == query), None)
    if twin is not None:
        raise common.Refused(f"this view is pinned already, as {twin['name']}")


def index_of(pinned: list[dict[str, str]], name: str) -> int:
    found = next((at for at, view in enumerate(pinned) if view["name"] == name), None)
    if found is None:
        raise common.NotFound(model.said("no view", view=name))
    return found


def pin_view(by: common.Writer, name: object, page: object, query: object) -> dict:
    """Rules 143, 146, 151b, 151c and 416: a view of a page pinned last under its name, refused where a view of either
    page holds the name, or a view of that page the query under another name, already; the same view pinned again
    changes nothing. The projects and the stars stay. Answers the views and the version."""
    given, of, asked = view_name(name), view_page(page), view_query(query)

    def check(pins: Pins) -> None:
        if {"name": given, "page": of, "query": asked} not in pins.views:
            taken(pins.views, given, (of, asked))

    return answer("views", write(by, "pin", {"view": given, "page": of, "query": asked}, check=check))


def rename_view(by: common.Writer, name: str, new: object) -> dict:
    """Rules 145, 146 and 416: the view of the name given another name, in its place among the views, refused where
    there is no such view or another view holds that name; made over the old name. Answers the views and the
    version."""
    given = view_name(new)
    return answer("views", write(by, "rename", {"name": given}, {"view": name}, check=pinned_view(name)))


def unpin_view(by: common.Writer, name: str) -> dict:
    """Rules 145 and 416: the view of the name taken out of the pins, where it must be; the projects and the stars
    stay. Answers the views and the version."""
    return answer("views", write(by, "unpin", {"view": name}, check=pinned_view(name)))


def pinned_view(name: str) -> Callable[[Pins], None]:
    """Rule 416: what refuses a rename or an unpin made now of a view that is not pinned, as today."""

    def check(pins: Pins) -> None:
        index_of(pins.views, name)

    return check
