"""The cases of the filter language as the package ships them, `src/coduck/stored/filter/1/cases.json`, and the
world of issues that they are answered for, rule 969: the world read from the file, its issues by name and by the
number of their id, the cases that keep issues and those that the check refuses, and `seed`, which makes a state
repository of the world with its fixed days, an issue that the world gives no day brought in by a merge alone."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import gitfixtures as g
import statefixtures as sf

FILE = Path(__file__).resolve().parents[1] / "src" / "coduck" / "stored" / "filter" / "1" / "cases.json"
STORED = json.loads(FILE.read_text(encoding="utf-8"))
WORLD = STORED["world"]
CASES = STORED["cases"]
KEPT = [case for case in CASES if "issues" in case]
REFUSED = [case for case in CASES if "refused" in case]
ISSUES = {one["name"]: one for one in WORLD["issues"]}
# The names of the issues of the world in the order of names, and each by the number of its id.
NAMES = sorted(ISSUES, key=lambda name: int(name.split("-")[0]))
BY_NUMBER = {int(name.split("-")[0]): name for name in NAMES}
# The fields of the header of an issue that the world may give, after its product and its state.
FIELDS = ("labels", "assignees", "milestone", "twin", "children", "blocked-by", "pull-requests", "reviews")
# What the history gives an issue, which the world says last of it: all three, or none for an issue that a merge
# alone brought in.
STAMPED = ("author", "created", "updated")
# The text that the file of an issue gains with its latest activity, where that is later than its creation.
LATER = "Seen again."
SEEDED = "Bring in the products and the projects\n"
MERGED = "Merge a side line\n"


def seconds(when: str) -> int:
    """A time of the world in seconds since the epoch."""
    return int(datetime.fromisoformat(when).timestamp())


def named(*numbers: int) -> list[str]:
    """The names of the issues of the world with these numbers as their ids."""
    return [BY_NUMBER[number] for number in numbers]


def others(*numbers: int) -> list[str]:
    """The names of the issues of the world but those with these numbers, in the order of names."""
    return [name for number, name in BY_NUMBER.items() if number not in numbers]


def issue_file(one: dict, text: str | None = None) -> str:
    """The file of an issue of the world: its product and its state, then the fields the world gives it."""
    return sf.issue(one["title"], product=one["product"], state=one["state"], text=text, **{key.replace("-", "_"): one[key] for key in FIELDS if key in one})


def files() -> dict[str, str]:
    """The files of the products and the projects of the world."""
    products = {f"products/{one['name']}.md": sf.product(one["title"]) for one in WORLD["products"]}
    projects = {f"projects/{one['name']}.md": sf.project(one["title"], product=one["product"], state=one["state"], issues=one["issues"]) for one in WORLD["projects"]}
    return products | projects


def merged_in(store: Path, added: dict[str, str], when: int) -> str:
    """Adds the files to main by a merge alone, of main and a commit that changes nothing, so that no commit but a
    merge ever added them and the history gives them no stamp. Answers the merge."""
    old = g.commit_of(store, sf.MAIN)
    entries = sf.entries_at(store, old)
    side = sf.make_commit(store, sf.tree_of(store, entries), [old], "Keep the files as they are\n", sf.HAND, when)
    merge = sf.make_commit(store, sf.tree_of(store, sf.with_files(store, entries, added)), [old, side], MERGED, sf.HAND, when)
    g.update_ref(store, sf.MAIN, merge, old)
    return merge


def seed(isolated: sf.Isolated) -> str:
    """Rule 969: makes the state repository of the world. The first commit holds the products and the projects.
    Then the file of each issue is added by a commit of its author at its time created, and an issue whose latest
    activity is later gains a text in a commit at that time, the commits in the order of their times, so that the
    history of main gives each issue its maker, its day of creation and its day of activity. Last, a merge at the
    latest of those times brings in the issues that the world gives no author and no time, so that the history
    gives them none. Answers main."""
    commit = sf.seed(isolated, files(), message=SEEDED)
    path = sf.state_path(isolated)
    dated = [one for one in WORLD["issues"] if "created" in one]
    made = [(seconds(one["created"]), 0, at, one, None) for at, one in enumerate(dated)]
    changed = [(seconds(one["updated"]), 1, at, one, LATER) for at, one in enumerate(dated) if one["updated"] != one["created"]]
    events = sorted(made + changed, key=lambda event: event[:3])
    for when, later, _, one, text in events:
        commit = sf.hand_commit(path, {f"issues/{one['name']}.md": issue_file(one, text)}, message=f"{'Change' if later else 'Write'} issue {one['name']}\n", author=sf.HAND if later else one["author"], when=when)
    undated = {f"issues/{one['name']}.md": issue_file(one) for one in WORLD["issues"] if "created" not in one}
    return merged_in(path, undated, events[-1][0]) if undated else commit
