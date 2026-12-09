"""What the tests of bringing the pins file into the pins ref share, rule 417: a pins file as 1.4.0 left it beside the
state repository, with every kind of pin and star in it, and what each entry the migration writes of it leaves on the
pins ref, in the file's order; a pins file this version cannot read; the file as it stands, so that a test tells that
nothing wrote it; the commits of the pins ref, oldest first, with what each holds; what a server answers of the pins;
and the lines of coduck state migrate, of which the design leaves the words of the pins to the build."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import gitfixtures as g
import remotefixtures as rf
from conftest import CoDuck, Result, Server

# Rule 415: the one ref of the pins, under the prefix the fetch takes by its pattern.
PREFIX = "refs/coduck/pins/"
REF = f"{PREFIX}home"
FILE = "pins.json"
ACTION = "Action: "

# What the pins file holds: a project of the state repository and a name that is no project any more, a view of each
# page, a star on an issue of the state repository and one on a review named before 1.5.0 that no ref holds.
PROJECT, GONE = rf.PROJECT, "6-keep-the-pins-in-git"
ISSUE, REVIEW = rf.ISSUE, "3-move-the-pins-into-a-ref"
OPEN_WORK = {"name": "Open work", "page": "issues", "query": "state=todo"}
PAGE_REVIEWS = {"name": "Page reviews", "page": "reviews", "query": "label=page"}
PINNED = {"format": 3, "projects": [PROJECT, GONE], "views": [OPEN_WORK, PAGE_REVIEWS], "stars": {"issues": [ISSUE], "reviews": [REVIEW]}}
# The pins file as 1.4.0 wrote it, two spaces of indent and a closing newline.
TEXT = json.dumps(PINNED, indent=2) + "\n"
# Other pins that a hand writes over the pins file once it was brought in, which no reader of this version may take.
BY_HAND = json.dumps({"format": 1, "projects": [GONE]}, indent=2) + "\n"
# A slip of a hand edit, a comma after the last item, which no reader of JSON takes.
UNREADABLE = '{\n  "format": 1,\n  "projects": [\n    "1-a-remote-for-the-state",\n  ]\n}\n'

# Rules 415, 416 and 417: one commit on the pins ref for each entry the migration writes of PINNED, in the file's order,
# each with its subject and the pins it leaves, in the format pins.stored writes: 1 with projects alone, 2 once a view
# is pinned, 3 once a star is set.
STEPS = [
    (f"pin project {PROJECT}", {"format": 1, "projects": [PROJECT]}),
    (f"pin project {GONE}", {"format": 1, "projects": [PROJECT, GONE]}),
    (f"pin view {OPEN_WORK['name']}", {"format": 2, "projects": [PROJECT, GONE], "views": [OPEN_WORK]}),
    (f"pin view {PAGE_REVIEWS['name']}", {"format": 2, "projects": [PROJECT, GONE], "views": [OPEN_WORK, PAGE_REVIEWS]}),
    (f"star issue {ISSUE}", {"format": 3, "projects": [PROJECT, GONE], "views": [OPEN_WORK, PAGE_REVIEWS], "stars": {"issues": [ISSUE], "reviews": []}}),
    (f"star review {REVIEW}", PINNED),
]

NOTHING_LEFT = "every review of the clones is in the state repository"
IN_FORMAT = "every review and every ref of comments of the state repository is in the format this version reads"


def counted(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


# The lines of the pins in the output of coduck migrate, words the design leaves to the build, each kept here alone so
# that a decision changes one line.


def brought(path: Path, projects: int, views: int, stars: int) -> str:
    """The line of a run on a pins file it read, with the entries it wrote of each kind."""
    return f"brought {counted(projects, 'pinned project')}, {counted(views, 'pinned view')} and {counted(stars, 'star')} of {path} into the state repository; the file is left as it was"


def in_already(path: Path) -> str:
    """The line of a run after a whole one, with nothing but the migration's own pins in the ref: it reads the file
    again and each of its pins and stars is set already, so it writes nothing."""
    return brought(path, 0, 0, 0)


def unreadable(path: Path) -> str:
    """The line of a run on a pins file this version cannot read, which it names and leaves."""
    return f"the pins file {path} holds what this version cannot read, so no pin or star of it is brought into the state repository; it is left as it was"


def outcome(*lines: str) -> tuple[int, str, str]:
    """What coduck state migrate ends with when it writes the lines given and refuses nothing."""
    return 0, "".join(f"{line}\n" for line in lines), ""


def migrate(coduck: CoDuck, cwd: Path, env: dict[str, str | None] | None = None) -> Result:
    return coduck(cwd, "state", "migrate", env=env, timeout=120)


def left_by_1_4_0(folder: Path, text: str) -> Path:
    """The pins file with the text given in the folder of a state repository, readable by its user alone, as 1.4.0
    kept it; answers its path."""
    path = folder / FILE
    path.write_text(text)
    path.chmod(0o600)
    return path


def kept(path: Path) -> tuple[bytes, int, int] | None:
    """The file at path as it stands, its bytes, its mode and the time it was last written, None where there is none."""
    if not path.exists():
        return None
    found = path.stat()
    return path.read_bytes(), found.st_mode, found.st_mtime_ns


@dataclass(frozen=True)
class Step:
    """One commit of the pins ref: its id, its parents, its subject, the paths its tree holds, the pins its pins.json
    holds, None where it holds none, and the action id its Action trailer names, None where it names none."""

    sha: str
    parents: list[str]
    subject: str
    files: set[str]
    content: dict | None
    action: str | None


def chain(store: Path) -> list[Step]:
    """The commits of the first parent chain of the pins ref, oldest first; none where there is no such ref."""
    if g.rev_parse(store, REF) is None:
        return []
    found = []
    for sha in reversed(g.history(store, REF)):
        info = g.commit_info(store, sha)
        text = g.read_blob(store, sha, FILE)
        named = [line.removeprefix(ACTION) for line in g.trailers(store, sha) if line.startswith(ACTION)]
        found.append(Step(sha, info.parents, info.message.split("\n", 1)[0], set(g.tree_files(store, sha)), None if text is None else json.loads(text), named[-1] if named else None))
    return found


def read_pins(server: Server) -> dict:
    """The projects pinned, the views pinned and the stars, as the routes of the pins answer them."""
    return {
        "pins": server.get("/api/pins").expect_ok().json["pins"],
        "views": server.get("/api/pins/views").expect_ok().json["views"],
        "stars": server.get("/api/pins/stars").expect_ok().json["stars"],
    }


def as_read(pins: dict) -> dict:
    """What the routes of the pins answer of the pins given, in any of the three formats."""
    return {"pins": pins["projects"], "views": pins.get("views", []), "stars": pins.get("stars", {"issues": [], "reviews": []})}
