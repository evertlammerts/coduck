"""Rules 966 to 969: the issues that a filter keeps. The table of the attributes of an issue, each with its type,
and what reads each of them from what CoDuck holds for a commit of main (rule 966); the names of the issues that a
checked tree keeps, in the order of names, an issue that cannot be read among none of them, with what a filter
needs read once (rule 967); `coduck issue list -q FILTER`, which lists exactly those, of every state, in the form
and the order of the list, and refuses a filter beside another option that narrows and a filter that is refused,
each as a usage error before anything is read (rule 968); and the file of cases with its world of issues, the
issues that each case keeps and the refusals of the check (rule 969), which `filtercases.seed` makes a state
repository of."""

import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest

import filtercases as fc
import gitfixtures as g
import statefixtures as sf
from coduck import assets, filters, issues, state
from coduck.filters import CHOICE, DAY, ONE, PROPERTIES, SET, THING

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "docs" / "filters.md"
P1, P2 = "1-lantern", "2-beacon"
PROJECT = "3-the-list-bar"
EVERY = fc.NAMES
FOLD, PLAN, FIX, MEASURE, SORT, DRAW, UNFOLD, KEEP, PAUSE, COUNT, REPORT, SAY, DROP, CARRY = EVERY
# The issues of the world in the order of the list: by the seven states, each newest created first, and the one
# that a merge alone brought in, which has no time created, last in its state.
LISTED = fc.named(420, 422, 414, 417, 415, 412, 418, 423, 413, 411, 410, 416, 419, 421)
# The child and the blocker of an issue of the world that lead nowhere, and the problems that they are.
GONE_PART, GONE_BLOCKER = "408-a-part-that-is-gone", "409-a-blocker-that-is-gone"
NOWHERE = [(DROP, f"children names {GONE_PART}, which is no issue"), (DROP, f"blocked-by names {GONE_BLOCKER}, which is no issue")]
NAMES = "a filter names assignee, author, blocked-by, blocks, child, created, is, label, milestone, parent, product, project, pull-request, review, state, twin and updated"
ALONE = "-q takes no -p, -s, -l or -a beside it, since the filter says all of it: write product:, state: and label: in the filter, a product in full or by its id, as product:1, and is:open to leave the closed issues out, which a filter lists too"
ONCE = '-q stands once, since one filter says all of it: write two as one, as -q "label:core label:p1" for the issues that carry both labels'
ERROR = "coduck issue list: error: "
# The words of each refusal of the check, rule 962: N stands for the place and X for what the filter holds there.
CHECK_REFUSALS = [
    '"X" at N is no attribute of X: a filter names X',
    '"X" at N is never empty, so has: and no: do not take it',
    '"X" at N is no day: only a day takes >, >=, <, <= and a..b',
    '"X" at N is no value of X: it takes X',
    '"X" at N is no day: a day is written as 2026-12-01',
]
# An issue whose header has no state, and one whose file is no text: CoDuck can read neither.
NO_STATE = "430-no-state"
NO_TEXT = "431-no-text"
UNREADABLE = {
    f"issues/{NO_STATE}.md": sf.issue("An issue without its state", product=P1, state=None, labels=["core"]),
    f"issues/{NO_TEXT}.md": b"\xff\xfe no text",
}
# What the page calls each type of an attribute.
TYPE_WORDS = {CHOICE: "one of a list", ONE: "one value", SET: "several values", THING: "things", DAY: "a day", PROPERTIES: "properties"}


def form(words: str) -> re.Pattern[str]:
    """The words of a refusal as a pattern: N is a place and X whatever the filter holds there."""
    return re.compile(re.sub(r"\bX\b", ".+", re.sub(r"\bN\b", "[0-9]+", re.escape(words))), re.DOTALL)


def moment(text: str) -> int:
    """A time written as 2026-12-01 23:59:59, in UTC, in seconds since the epoch."""
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).timestamp())


def kept(text: str, cat: issues.Catalog | None = None) -> list[str]:
    """The issues that a filter keeps of what main holds now."""
    return issues.matching(issues.catalog(state.read()) if cat is None else cat, issues.issue_filter(text))


def listed(result) -> list[str]:
    """The names of the rows that the command printed as JSON, in their order."""
    assert (result.status, result.err) == (0, "")
    return [row["name"] for row in json.loads(result.out)["issues"]]


def sections(text: str) -> dict[str, str]:
    """Each section of level two of a page, by its title."""
    parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


# Rule 969: the file of cases.


def test_the_file_holds_a_small_world_of_issues():
    """Rule 969: the world stands beside the cases, an object of its products, its projects and its issues: two
    products, one project and fourteen issues, each issue with its name, its title, its product and its state
    first, then the fields of its header that it holds, and last its author and its times created and updated, in
    UTC, all three or, for the one issue that a merge alone brought in, none of them. It holds a twin on two
    issues, assignees, a milestone, a child of a child on the board of the project, a blocker that is open and one
    that is closed, a child and a blocker that lead nowhere, labels that differ only in case, and every one of the
    seven states."""
    world = fc.WORLD
    held = fc.ISSUES
    labels = [label for one in world["issues"] for label in one.get("labels", [])]
    (project,) = world["projects"]
    blockers = {name: [held[blocker]["state"] in issues.OPEN for blocker in one.get("blocked-by", []) if blocker in held] for name, one in held.items()}
    nowhere = {name: [item for key in ("children", "blocked-by") for item in one.get(key, []) if item not in held] for name, one in held.items()}
    stamped = {name: [key for key in one if key in fc.STAMPED] for name, one in held.items()}

    assert list(fc.STORED) == ["format", "world", "cases"]
    assert list(world) == ["products", "projects", "issues"]
    assert [list(one) for one in world["products"]] == [["name", "title"]] * 2
    assert list(project) == ["name", "title", "product", "state", "issues"]
    assert len(held) == len(world["issues"]) == 14
    assert [name for name, one in held.items() if list(one)[:4] != ["name", "title", "product", "state"] or list(one)[len(one) - len(stamped[name]) :] != stamped[name]] == []
    assert {name: found for name, found in stamped.items() if found != list(fc.STAMPED)} == {CARRY: []}
    assert [name for name, one in held.items() if [key for key in list(one)[4:] if key not in fc.FIELDS + fc.STAMPED]] == []
    assert [name for name in [*held, project["name"], *(one["name"] for one in world["products"])] if issues.id_of(name) is None] == []
    assert {one["product"] for one in world["issues"]} == {one["name"] for one in world["products"]} == {P1, P2}
    assert {one["state"] for one in world["issues"]} == set(issues.ISSUE_STATES)
    assert [name for name, one in held.items() if stamped[name] and not (one["created"].endswith("+00:00") and one["updated"].endswith("+00:00") and fc.seconds(one["created"]) <= fc.seconds(one["updated"]))] == []
    assert {name: found for name, found in nowhere.items() if found} == {DROP: [GONE_PART, GONE_BLOCKER]}
    assert list(held[CARRY]) == ["name", "title", "product", "state"]
    assert [name for name, one in held.items() if "twin" in one] == [PLAN, COUNT]
    assert {assignee for one in world["issues"] for assignee in one.get("assignees", [])} == {"ada", "grace"}
    assert {one["milestone"] for one in world["issues"] if "milestone" in one} == {"1.12.0", "1.13.0"}
    assert {"core", "Core"} <= set(labels)
    assert (project["issues"], held[FOLD]["children"], held[FIX]["children"], held[UNFOLD]["children"]) == ([FOLD], [FIX], [SORT, UNFOLD], [KEEP])
    assert {name: found for name, found in blockers.items() if found} == {FIX: [True], DRAW: [True, False], PAUSE: [False], SAY: [True]}
    assert EVERY == list(held) == fc.named(*range(410, 424))


def test_every_case_with_a_tree_holds_its_issues_or_the_refusal_of_the_check():
    """Rule 969: a case whose text parses holds the names of the issues of the world that it keeps, in the order of
    names and each once, or the place and the words with which the check of an issue refuses it; the cases hold
    every refusal of the check, each in the words of exactly one of them that name its place."""
    trees = [case for case in fc.CASES if "tree" in case]
    fits = {case["name"]: [words for words in CHECK_REFUSALS if form(words).fullmatch(case["refused"]["words"])] for case in fc.REFUSED}
    used = {words for found in fits.values() for words in found}

    assert [case["name"] for case in trees if ("issues" in case) == ("refused" in case)] == []
    assert [case["name"] for case in fc.KEPT if case["issues"] != [name for name in EVERY if name in case["issues"]]] == []
    assert {name: found for name, found in fits.items() if len(found) != 1} == {}
    assert [words for words in CHECK_REFUSALS if words not in used] == []
    assert [case["name"] for case in fc.REFUSED if f" at {case['refused']['place']}" not in case["refused"]["words"]] == []
    assert (len(fc.KEPT), len(fc.REFUSED)) == (210, 15)
    assert len({case["text"] for case in fc.CASES}) == len({case["name"] for case in fc.CASES}) == len(fc.CASES)


def test_the_world_is_made_a_state_repository_with_its_fixed_days(isolated):
    """Rule 969: the state repository of the world gives each issue its fields, its maker, its time created and
    its latest activity as the world says them, and none of the three to the issue that the world gives none; its
    problems are the child and the blocker that lead nowhere, and nothing else."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    rows = {row["name"]: row for row in issues.listing("issue", cat)["issues"]}
    stamps = {name: (row["created"] and (row["created"]["by"], row["created"]["at"]), row["changed"] and row["changed"]["at"], row["activity"] and row["activity"]["at"]) for name, row in rows.items()}

    assert [(problem.name, problem.words) for problem in cat.problems] == NOWHERE
    assert list(rows) == LISTED
    assert stamps == {name: ((one["author"], one["created"]), one["updated"], one["updated"]) if "created" in one else (None, None, None) for name, one in fc.ISSUES.items()}
    assert stamps[CARRY] == (None, None, None)
    assert {name: (row["title"], row["product"]["name"], row["state"], row["labels"]) for name, row in rows.items()} == {name: (one["title"], one["product"], one["state"], one.get("labels", [])) for name, one in fc.ISSUES.items()}
    assert {name for name, row in rows.items() if row["projects"]} == set(fc.named(410, 412, 414, 416, 417))


def test_the_evaluator_keeps_the_issues_of_every_case(isolated):
    """Rules 967 and 969: over the state repository of the world, the text of every case, its tree read from the
    JSON form and its text written back each keep the issues that the case names."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    wrong = {}
    for case in fc.KEPT:
        found = [
            issues.matching(cat, issues.issue_filter(case["text"])),
            issues.matching(cat, filters.checked(filters.tree_of(case["tree"]), issues.ISSUE_ATTRIBUTES)),
            issues.matching(cat, issues.issue_filter(case["canonical"])),
        ]
        if found != [case["issues"]] * 3:
            wrong[case["name"]] = found

    assert wrong == {}


@pytest.mark.parametrize("case", fc.KEPT, ids=[case["name"] for case in fc.KEPT])
def test_issue_list_q_lists_the_issues_of_a_case(case, coduck, isolated, tmp_path):
    """Rules 968 and 969: coduck issue list -q TEXT -j prints the issues that the case names, in the order of the
    list."""
    fc.seed(isolated)

    found = listed(coduck(tmp_path, "issue", "list", "-q", case["text"], "-j"))

    assert found == [name for name in LISTED if name in case["issues"]]
    assert sorted(found, key=issues.order) == case["issues"]


@pytest.mark.parametrize("case", fc.REFUSED, ids=[case["name"] for case in fc.REFUSED])
def test_a_filter_that_the_check_refuses_is_a_usage_error(case, coduck, tmp_path):
    """Rules 966, 968 and 969: the check of an issue refuses the text of the case with its place and its words, and
    the command ends with exit 2 and those words after -q, with nothing on its standard output."""
    with pytest.raises(filters.Invalid) as invalid:
        issues.issue_filter(case["text"])

    refused = coduck(tmp_path, "issue", "list", "-q", case["text"])

    assert (invalid.value.place, invalid.value.words) == (case["refused"]["place"], case["refused"]["words"])
    assert (refused.status, refused.out) == (2, "")
    assert refused.err.endswith(f"{ERROR}-q: {case['refused']['words']}\n")


# Rule 966: the table of an issue and what reads each attribute.


def test_the_table_of_an_issue_names_each_attribute_with_its_type():
    """Rule 966: the attributes of an issue, each with its type, the values of its fixed list where it has one, and
    whether an issue can be without it; the table names its kind as an issue."""
    table = issues.ISSUE_ATTRIBUTES

    assert table.kind == "an issue"
    assert [(one.name, one.type, one.values, one.empty) for one in table.attributes] == [
        ("state", CHOICE, ("inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled"), False),
        ("product", THING, (), False),
        ("project", THING, (), True),
        ("label", SET, (), True),
        ("assignee", SET, (), True),
        ("milestone", ONE, (), True),
        ("twin", ONE, (), True),
        ("author", ONE, (), True),
        ("parent", THING, (), True),
        ("child", THING, (), True),
        ("blocked-by", THING, (), True),
        ("blocks", THING, (), True),
        ("review", SET, (), True),
        ("pull-request", SET, (), True),
        ("created", DAY, (), True),
        ("updated", DAY, (), True),
        ("is", PROPERTIES, ("open", "closed", "blocked"), False),
    ]
    assert [case["refused"]["words"] for case in fc.REFUSED if case["text"] == "lable:bug"] == [f'"lable" at 1 is no attribute of an issue: {NAMES}']


def test_one_attribute_of_one_issue_is_read_from_the_catalog_the_stamps_and_the_activity(isolated):
    """Rule 966: each attribute of one issue as the reader gives it: the name and the title for a search of the
    text, a value, a list of values or of names, a time in seconds since the epoch, the words of is: that are true
    of it, and nothing for what the issue has none of."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    said = issues.said_of(["issue"], cat)

    def read(name: str) -> dict:
        thing = cat.things["issue"][name]
        return {one: issues.attribute(cat, thing, one, said) for one in ("text", *(each.name for each in issues.ISSUE_ATTRIBUTES.attributes))}

    assert read(FIX) == {
        "text": [FIX, "A quick fix, the bar jumps"],
        "state": "todo",
        "product": P1,
        "project": [PROJECT],
        "label": ["Core"],
        "assignee": [],
        "milestone": None,
        "twin": None,
        "author": "ada",
        "parent": [FOLD],
        "child": [SORT, UNFOLD],
        "blocked-by": [MEASURE],
        "blocks": [DRAW],
        "review": [],
        "pull-request": [],
        "created": moment("2026-12-01 00:00:00"),
        "updated": moment("2026-12-01 00:00:00"),
        "is": ["open", "blocked"],
    }
    assert read(PLAN) == {
        "text": [PLAN, "Plan the list bar"],
        "state": "in progress",
        "product": P1,
        "project": [],
        "label": ["core", "p1"],
        "assignee": ["ada"],
        "milestone": "1.12.0",
        "twin": "acme/work#12",
        "author": "scout",
        "parent": [],
        "child": [],
        "blocked-by": [],
        "blocks": [],
        "review": [],
        "pull-request": ["acme/work#9"],
        "created": moment("2026-11-30 23:59:59"),
        "updated": moment("2026-12-21 23:59:59"),
        "is": ["open"],
    }
    assert (read(FOLD)["review"], read(COUNT)["is"], read(SAY)["is"], read(COUNT)["blocks"]) == (["1-lantern:fold-the-list"], ["closed"], ["closed", "blocked"], [DRAW, PAUSE])
    assert {name: found for name, found in read(DROP).items() if found} == {
        "text": [DROP, "Drop what is gone"],
        "state": "proposed",
        "product": P1,
        "author": "scout",
        "child": [GONE_PART],
        "blocked-by": [GONE_BLOCKER],
        "created": moment("2026-12-15 14:00:00"),
        "updated": moment("2026-12-15 14:00:00"),
        "is": ["open"],
    }
    assert {name: found for name, found in read(CARRY).items() if found} == {"text": [CARRY, "Carry the old notes over"], "state": "todo", "product": P2, "is": ["open"]}
    assert (read(CARRY)["author"], read(CARRY)["created"], read(CARRY)["updated"]) == (None, None, None)
    with pytest.raises(KeyError):
        issues.attribute(cat, cat.things["issue"][FIX], "lable", said)


# Each attribute once with a value, with has: and with no:, and the issues of the world that each keeps; None where
# the attribute is never empty, so that has: and no: are refused.
EACH = [
    ("state", "state:paused", fc.named(416), None),
    ("product", "product:2-beacon", fc.named(418, 419, 420, 421, 423), None),
    ("project", "project:3-the-list-bar", fc.named(410, 412, 414, 416, 417), fc.named(410, 412, 414, 416, 417)),
    ("label", "label:page", fc.named(413, 421), fc.others(420, 422, 423)),
    ("assignee", "assignee:grace", fc.named(413, 416), fc.named(411, 413, 416)),
    ("milestone", "milestone:1.13.0", fc.named(413), fc.named(411, 413, 414)),
    ("twin", "twin:acme/work#15", fc.named(419), fc.named(411, 419)),
    ("author", "author:ada", fc.named(412, 413, 415), fc.others(423)),
    ("parent", "parent:416-unfold-the-menu-on-a-click", fc.named(417), fc.named(412, 414, 416, 417)),
    ("child", "child:417-keep-the-mark-on-a-reload", fc.named(416), fc.named(410, 412, 416, 422)),
    ("blocked-by", "blocked-by:419-count-the-rows-twice", fc.named(415, 418), fc.named(412, 415, 418, 421, 422)),
    ("blocks", "blocks:415-draw-the-page-bar", fc.named(412, 419), fc.named(410, 412, 413, 419)),
    ("review", "review:1-lantern:fold-the-list", fc.named(410), fc.named(410)),
    ("pull-request", "pull-request:acme/work#9", fc.named(411), fc.named(411, 419)),
    ("created", "created:2026-12-10", fc.named(416), fc.others(423)),
    ("updated", "updated:2026-12-05", fc.named(413, 415), fc.others(423)),
    ("is", "is:closed", fc.named(419, 421), None),
]


def test_every_attribute_is_answered_with_a_value_with_has_and_with_no(isolated):
    """Rule 966: each attribute of the table keeps the issues that hold its value; has: keeps those that hold any
    and no: the others, for each attribute that an issue can be without; and has: and no: of one that is never
    empty are refused."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    found = {}
    for name, text, with_value, with_any in EACH:
        found[name] = [kept(text, cat)]
        if with_any is not None:
            found[name] += [kept(f"has:{name}", cat), kept(f"no:{name}", cat)]
        else:
            for presence in ("has", "no"):
                with pytest.raises(filters.Invalid, match=f'"{name}" at {len(presence) + 2} is never empty'):
                    issues.issue_filter(f"{presence}:{name}")

    assert [name for name, *_ in EACH] == [one.name for one in issues.ISSUE_ATTRIBUTES.attributes]
    assert found == {name: [with_value] if with_any is None else [with_value, with_any, [issue for issue in EVERY if issue not in with_any]] for name, _, with_value, with_any in EACH}


# A condition on each attribute that an issue can be without, which the issue that reports from the page, in no
# project and with nothing in its header but its product and its state, holds no value of.
MISSING = [
    "project:3",
    "label:core",
    "assignee:ada",
    "milestone:1.12.0",
    "twin:acme/work#12",
    "parent:412",
    "child:414",
    "blocked-by:412",
    "blocks:412",
    "review:1-lantern:fold-the-list",
    "pull-request:acme/work#7",
]


def test_a_condition_on_a_value_that_is_not_there_is_false_and_its_negation_true(isolated):
    """Rules 963 and 966: on an issue without a value of an attribute, a condition on it is false, so its negation
    is true, for every attribute that can be empty; and on an issue with another milestone alike."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())

    assert [text for text in MISSING if REPORT in kept(text, cat) or REPORT not in kept(f"-{text}", cat)] == []
    assert [text for text in MISSING if sorted(kept(text, cat) + kept(f"-{text}", cat), key=issues.order) != EVERY] == []
    assert kept("milestone:1.12.0", cat) == fc.named(411, 414)
    assert kept("-milestone:1.12.0", cat) == fc.others(411, 414)
    assert kept("no:milestone -milestone:1.12.0", cat) == fc.others(411, 413, 414)


# A condition on the author, the time created and the activity, and whether it is true of an issue that has none
# of the three.
UNSTAMPED = {
    "no:author": True,
    "no:created": True,
    "no:updated": True,
    "author:grace": False,
    "-author:grace": True,
    "created:>=1970-01-01": False,
    "-created:>=1970-01-01": True,
    "updated:<=2100-01-01": False,
    "-updated:<=2100-01-01": True,
}


def test_an_issue_that_no_commit_added_has_no_maker_no_day_of_creation_and_no_activity(coduck, isolated, note, tmp_path):
    """Rules 963 and 966: an issue that a merge alone brought in, the one of the world and a second, has no stamp,
    so no author, no time created and no activity: a condition on each is false and its negation true, and no:
    keeps the issue. A change of its file gives it none of the three. A comment gives it an activity, and so does a
    file attached to it, and neither gives it an author or a time created; the filter and the row of the list
    agree."""
    fc.seed(isolated)
    store = sf.state_path(isolated)
    other = "440-brought-in-by-a-merge"
    fc.merged_in(store, {f"issues/{other}.md": sf.issue("Brought in by a merge", product=P1, state="todo")}, moment("2026-12-23 09:00:00"))
    both = [CARRY, other]
    before = {text: [name for name in kept(text) if name in both] for text in UNSTAMPED}
    notes = tmp_path / "notes.txt"
    notes.write_text("The old notes.\n")

    coduck.ok(tmp_path, "issue", "set", CARRY, "state", "in progress", env=g.dated(moment("2026-12-23 10:00:00")))
    changed = (kept("no:author"), kept("no:created"), kept("no:updated"), kept("state:todo no:created"))
    coduck.ok(tmp_path, "issue", "comment", CARRY, note("Where did this issue come from?"), env=g.dated(moment("2026-12-24 10:00:00")))
    coduck.ok(tmp_path, "issue", "attach", other, notes, env=g.dated(moment("2026-12-25 00:00:00")))
    rows = {row["name"]: row for row in issues.listing("issue")["issues"]}

    assert before == {text: both if true else [] for text, true in UNSTAMPED.items()}
    assert changed == (both, both, both, [other])
    assert (kept("no:created"), kept("no:author"), kept("no:updated")) == (both, both, [])
    assert (kept("updated:2026-12-24"), kept("updated:2026-12-25"), kept("has:updated no:created")) == ([CARRY], [other], both)
    assert [(rows[name]["created"], rows[name]["changed"], rows[name]["activity"]["at"]) for name in both] == [(None, None, "2026-12-24T10:00:00+00:00"), (None, None, "2026-12-25T00:00:00+00:00")]
    assert kept("has:author has:created") == fc.others(423)


def test_a_project_keeps_what_its_board_holds_through_a_parent_and_not_through_a_blocker(isolated):
    """Rule 966: project: names a project whose board holds the issue, itself or through the issues it is a part
    of, a part of a part among them; what an issue of the board blocks or is blocked by is not on the board."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    on_board = fc.named(410, 412, 414, 416, 417)

    assert fc.WORLD["projects"][0]["issues"] == [FOLD]
    assert kept("project:3-the-list-bar", cat) == kept("project:3", cat) == kept("has:project", cat) == on_board
    assert kept("no:project", cat) == fc.others(410, 412, 414, 416, 417)
    assert (kept("blocks:412", cat), kept("blocked-by:412", cat)) == ([MEASURE], [DRAW])
    assert kept("project:3 (blocks:412 OR blocked-by:412)", cat) == []
    assert kept("project:1", cat) == kept("project:the-list-bar", cat) == []


def test_an_issue_is_blocked_while_an_issue_that_it_names_in_blocked_by_is_open(isolated):
    """Rule 966: is:blocked is true of an issue while one that it names in blocked-by is open, whatever its own
    state, and of none whose blockers are all closed; it follows the state of the blocker."""
    fc.seed(isolated)
    store = sf.state_path(isolated)
    before = (kept("is:blocked"), kept("-is:blocked"), kept("is:blocked is:closed"), kept("has:blocked-by -is:blocked"))

    sf.hand_commit(store, {f"issues/{MEASURE}.md": fc.issue_file(fc.ISSUES[MEASURE] | {"state": "complete"}, fc.LATER)}, when=moment("2026-12-23 09:00:00"))
    closed = kept("is:blocked")
    sf.hand_commit(store, {f"issues/{COUNT}.md": fc.issue_file(fc.ISSUES[COUNT] | {"state": "paused"})}, when=moment("2026-12-23 10:00:00"))

    assert before == (fc.named(412, 415, 421), fc.others(412, 415, 421), [SAY], [PAUSE, DROP])
    assert closed == fc.named(415, 421)
    assert kept("is:blocked") == fc.named(415, 418, 421)


# A filter on a day and the issues of the world that it keeps, by the second of their creation and their activity.
DAYS = [
    ("created:2026-12-01", fc.named(412, 413)),
    ("created:>=2026-12-01", fc.named(412, 413, 414, 415, 416, 417, 420, 422)),
    ("created:>2026-12-01", fc.named(414, 415, 416, 417, 420, 422)),
    ("created:<2026-12-01", fc.named(410, 411, 418, 419, 421)),
    ("created:<=2026-12-01", fc.named(410, 411, 412, 413, 418, 419, 421)),
    ("created:2026-11-30", fc.named(411)),
    ("created:2026-12-02", fc.named(414)),
    ("created:2026-12-21..2026-12-22", fc.named(417, 420)),
    ("created:2026-12-02..2026-12-21", fc.named(414, 415, 416, 417, 422)),
    ("created:2026-12-22", fc.named(420)),
    ("updated:2026-12-21", fc.named(411, 417)),
    ("updated:>2026-12-21", fc.named(414, 420)),
    ("updated:>=2026-12-22", fc.named(414, 420)),
    ("updated:<2026-12-01", fc.named(418, 419, 421)),
    ("updated:2026-11-30..2026-12-01", fc.named(410, 412, 418)),
    ("updated:2026-12-01", fc.named(410, 412)),
    ("updated:2026-12-01..2026-12-21", fc.named(410, 411, 412, 413, 415, 416, 417, 422)),
    ("created:2026-11-20 updated:2026-12-01", fc.named(410)),
]


def test_a_day_runs_from_its_first_second_to_its_last_in_utc(isolated):
    """Rules 963 and 966: created: is the time the file of the issue was added and updated: its latest activity,
    each compared with a day in UTC: an issue made in the first or the last second of a day is of that day, and one
    made a second before or after is not."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    seconds = {name: (one["created"][11:19], one["updated"][11:19]) for name, one in fc.ISSUES.items() if "created" in one}

    assert {text: kept(text, cat) for text, _ in DAYS} == dict(DAYS)
    assert (seconds[PLAN], seconds[FIX], seconds[MEASURE], seconds[SORT]) == (("23:59:59", "23:59:59"), ("00:00:00", "00:00:00"), ("23:59:59", "12:00:00"), ("00:00:00", "00:00:00"))


def test_updated_is_the_latest_activity_and_not_the_last_change_of_the_file(coduck, isolated, note, tmp_path):
    """Rule 966: updated: reads the latest activity of the issue, `activity` of its row, which the Issues list shows
    under the sort Latest activity: the newest of the last change of the file, the newest comment, reply, resolve or
    reopen and the newest attach, so a comment and an attached file each move it, and neither moves created: or the
    author."""
    fc.seed(isolated)
    store = sf.state_path(isolated)
    before = (kept("updated:2026-11-10"), kept("updated:2026-11-28"))
    picture = tmp_path / "bar.txt"
    picture.write_text("The bar, drawn.\n")

    coduck.ok(tmp_path, "issue", "comment", COUNT, note("Are the rows counted twice?"), env=g.dated(moment("2026-12-24 10:00:00")))
    coduck.ok(tmp_path, "issue", "attach", SAY, picture, env=g.dated(moment("2026-12-25 00:00:00")))
    rows = {row["name"]: row for row in issues.listing("issue")["issues"]}

    assert before == ([COUNT], [SAY])
    assert g.author_time(store, sf.comments_ref("issues", COUNT)) == moment("2026-12-24 10:00:00")
    assert (rows[COUNT]["changed"]["at"], rows[COUNT]["activity"]["at"]) == ("2026-11-10T08:00:00+00:00", "2026-12-24T10:00:00+00:00")
    assert (rows[SAY]["changed"]["at"], rows[SAY]["activity"]["at"]) == ("2026-11-28T12:00:00+00:00", "2026-12-25T00:00:00+00:00")
    assert (kept("updated:2026-11-10"), kept("updated:2026-11-28")) == ([], [])
    assert (kept("updated:2026-12-24"), kept("updated:2026-12-25"), kept("updated:>=2026-12-24")) == ([COUNT], [SAY], [COUNT, SAY])
    assert (kept("created:2026-11-10"), kept("created:2026-11-28"), kept("author:grace created:<2026-12-01")) == ([COUNT], [SAY], [COUNT, SAY])
    assert listed(coduck(tmp_path, "issue", "list", "-q", "updated:>=2026-12-24", "-j")) == [COUNT, SAY]


def test_a_reply_a_resolve_and_a_reopen_are_an_activity_as_a_comment_is(coduck, isolated, note, tmp_path):
    """Rule 966: updated: follows the newest commit of the comments ref of the issue, which a reply to a thread, a
    resolve and a reopen of it each make, as a comment does: each moves the day of the issue to its own."""
    fc.seed(isolated)
    store = sf.state_path(isolated)
    coduck.ok(tmp_path, "issue", "comment", COUNT, note("Are the rows counted twice?"), env=g.dated(moment("2026-12-24 10:00:00")))
    (thread,) = sf.comment_threads(store, "issues", COUNT)
    steps = {"2026-12-25": ("reply", thread, note("They are, by the bar and by the list.")), "2026-12-26": ("resolve", thread), "2026-12-27": ("reopen", thread)}
    found = {"2026-12-24": (kept("updated:2026-12-24"), kept("updated:>2026-12-24"))}

    for day, step in steps.items():
        coduck.ok(tmp_path, "issue", step[0], COUNT, *step[1:], env=g.dated(moment(f"{day} 10:00:00")))
        found[day] = (kept(f"updated:{day}"), kept(f"updated:>{day}"))

    assert found == dict.fromkeys(["2026-12-24", *steps], ([COUNT], []))
    assert kept("updated:2026-12-24..2026-12-26") == []
    assert kept("created:2026-11-10 author:grace updated:2026-12-27") == [COUNT]


def test_the_author_is_who_made_the_issue(isolated):
    """Rule 966: author: is the author of the commit that added the file of the issue, whoever changed it later,
    compared with no regard to case; a name with a blank stands in quotes."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())

    assert fc.ISSUES[FOLD]["updated"] != fc.ISSUES[FOLD]["created"]
    assert kept("author:scout", cat) == kept("author:SCOUT", cat) == fc.named(410, 411, 414, 418, 422)
    assert kept("author:ada,grace", cat) == fc.others(410, 411, 414, 418, 422, 423)
    assert kept(f'author:"{sf.HAND}"', cat) == []


# A thing named in full and by its id, which keep the same issues.
IN_FULL_AND_BY_ID = [
    ("product:1-lantern", "product:1", fc.named(410, 411, 412, 413, 414, 415, 416, 417, 422)),
    ("product:2-BEACON", "product:2", fc.named(418, 419, 420, 421, 423)),
    ("project:3-the-list-bar", "project:3", fc.named(410, 412, 414, 416, 417)),
    ("parent:412-fix-the-bar", "parent:412", fc.named(414, 416)),
    ("child:417-keep-the-mark-on-a-reload", "child:417", fc.named(416)),
    ("blocked-by:419-count-the-rows-twice", "blocked-by:419", fc.named(415, 418)),
    ("blocks:415-draw-the-page-bar", "blocks:415", fc.named(412, 419)),
    ("parent:410-fold-a-group-of-the-list,416", "parent:410,416-unfold-the-menu-on-a-click", fc.named(412, 417)),
]
# What names nothing: a part of a name, the words of a name alone, an id that is a part of another, and the id that
# a value which is no thing starts with.
NAMED_BY_NEITHER = ["product:1-lan", "product:lantern", "parent:41", "child:4", "blocks:415-draw", "milestone:1", "label:needs", "review:1", "review:1-lantern", "twin:acme", "pull-request:acme"]


def test_a_thing_is_named_in_full_or_by_its_id(isolated):
    """Rules 963 and 966: a product, a project and an issue are named in full or by the id, and both keep the same
    issues; a part of a name, its words alone or a part of its id name nothing; and a label, a milestone, a twin, a
    pull request and a review, which is named by its product and its branch and so starts with an id that is not
    its own, are named whole."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())

    assert {full: (kept(full, cat), kept(by_id, cat)) for full, by_id, _ in IN_FULL_AND_BY_ID} == {full: (names, names) for full, _, names in IN_FULL_AND_BY_ID}
    assert [text for text in NAMED_BY_NEITHER if kept(text, cat)] == []
    assert kept('label:"a,b"', cat) == [PAUSE]
    assert kept("review:1-LANTERN:fold-the-list", cat) == [FOLD]


def test_a_name_that_leads_nowhere_counts_and_an_issue_that_cannot_be_read_names_nothing(isolated):
    """Rule 966: child: and blocked-by: compare the names that the header of the issue holds, so a name that leads
    nowhere is a child and a blocker of it, in full and by its id, and has: keeps the issue, which such a blocker
    does not make blocked. parent: and blocks: are read from the issues that CoDuck can read, so an issue that one
    which cannot be read names among its children and as what blocks it has no parent and blocks nothing."""
    fc.seed(isolated)
    unread = "432-names-two-and-has-no-state"
    sf.hand_commit(sf.state_path(isolated), {f"issues/{unread}.md": sf.issue("Names two and has no state", product=P1, state=None, children=[PLAN], blocked_by=[PLAN])}, when=moment("2026-12-23 09:00:00"))
    cat = issues.catalog(state.read())

    assert (fc.ISSUES[DROP]["children"], fc.ISSUES[DROP]["blocked-by"]) == ([GONE_PART], [GONE_BLOCKER])
    assert [name for name in cat.things["issue"] if issues.id_of(name) in ("408", "409")] == []
    assert kept("child:408", cat) == kept(f"child:{GONE_PART}", cat) == kept(f"child:{GONE_PART.upper()},414 state:proposed", cat) == [DROP]
    assert kept("blocked-by:409", cat) == kept(f"blocked-by:{GONE_BLOCKER}", cat) == [DROP]
    assert (kept("has:child", cat), kept("has:blocked-by", cat)) == (fc.named(410, 412, 416, 422), fc.named(412, 415, 418, 421, 422))
    assert (kept("is:blocked", cat), kept("has:blocked-by -is:blocked", cat)) == (fc.named(412, 415, 421), [PAUSE, DROP])
    assert kept("parent:408 OR parent:422 OR blocks:409 OR blocks:422", cat) == []
    assert (cat.things["issue"][unread].usable, cat.things["issue"][unread].header.get("children") is not None) == (False, True)
    assert (issues.attribute(cat, cat.things["issue"][PLAN], "parent"), issues.attribute(cat, cat.things["issue"][PLAN], "blocks")) == ([], [])
    assert PLAN in kept("no:parent", cat) and PLAN in kept("no:blocks", cat)
    assert kept(f"parent:{unread} OR parent:432 OR blocks:{unread} OR blocks:432", cat) == []
    assert (kept("has:parent", cat), kept("has:blocks", cat)) == (fc.named(412, 414, 416, 417), fc.named(410, 412, 413, 419))


def test_an_attribute_of_several_values_holds_each_of_them(isolated):
    """Rule 966: an attribute that an issue has several values of holds them all and not the first alone. An issue
    is of each project whose board holds it, itself or through a parent, and of both where two parents stand on two
    boards; it has each issue that names it among its children as a parent; and each of its reviews and each of
    its pull requests names it."""
    top, other, shared, both = "10-top", "11-other-top", "12-shared", "13-on-a-board-and-under-a-parent"
    first, second = "2-first", "3-second"
    files = {
        f"products/{P1}.md": sf.product("Lantern"),
        f"projects/{first}.md": sf.project("First", product=P1, issues=[top]),
        f"projects/{second}.md": sf.project("Second", product=P1, issues=[other, both]),
        f"issues/{top}.md": sf.issue("Top", product=P1, state="todo", children=[shared, both]),
        f"issues/{other}.md": sf.issue("Other top", product=P1, state="todo", children=[shared]),
        f"issues/{shared}.md": sf.issue("Shared", product=P1, state="todo", pull_requests=["acme/work#1", "acme/work#2"], reviews=["1-lantern:one", "1-lantern:two"]),
        f"issues/{both}.md": sf.issue("On a board and under a parent", product=P1, state="todo"),
    }
    sf.seed(isolated, files)
    cat = issues.catalog(state.read())
    read = {name: issues.attribute(cat, cat.things["issue"][shared], name) for name in ("project", "parent", "review", "pull-request")}

    assert cat.problems == []
    assert read == {"project": [first, second], "parent": [top, other], "review": ["1-lantern:one", "1-lantern:two"], "pull-request": ["acme/work#1", "acme/work#2"]}
    assert issues.attribute(cat, cat.things["issue"][both], "project") == [first, second]
    assert (kept("project:2", cat), kept("project:3-second", cat), kept("project:2 project:3", cat)) == ([top, shared, both], [other, shared, both], [shared, both])
    assert (kept("parent:10", cat), kept("parent:11-other-top", cat), kept("parent:10 parent:11", cat)) == ([shared, both], [shared], [shared])
    assert kept("review:1-lantern:one", cat) == kept("review:1-lantern:two", cat) == kept("review:1-lantern:one review:1-lantern:two", cat) == [shared]
    assert kept("pull-request:acme/work#1", cat) == kept("pull-request:acme/work#2", cat) == kept("pull-request:acme/work#1 pull-request:acme/work#2", cat) == [shared]


def test_the_file_of_cases_holds_what_the_tables_of_this_module_hold():
    """Rule 969: what the tables of this module say of the world, the file of cases says too, with the same issues,
    so that another reader of the language is held to it: each attribute with a value, with has: and with no:; a
    condition on a value that is not there and its negation; the days at their edges; a thing in full and by its
    id; what names nothing; and the conditions on an issue without an author, a time created and an activity."""
    in_file = {case["text"]: case["issues"] for case in fc.KEPT}
    wanted = dict(DAYS) | {text: [] for text in NAMED_BY_NEITHER}
    for name, text, with_value, with_any in EACH:
        wanted[text] = with_value
        if with_any is not None:
            wanted |= {f"has:{name}": with_any, f"no:{name}": [issue for issue in EVERY if issue not in with_any]}
    for full, by_id, names in IN_FULL_AND_BY_ID:
        wanted |= {full: names, by_id: names}
    negated = {text: (in_file.get(text), in_file.get(f"-{text}")) for text in MISSING}

    assert {text: in_file.get(text) for text in wanted} == wanted
    assert [text for text, (held, without) in negated.items() if held is None or without is None or REPORT in held or sorted(held + without, key=issues.order) != EVERY] == []
    assert [text for text in ("no:author", "-author:grace", "no:created", "-created:>=2026-12-01", "no:updated", "-updated:2026-12-01..2026-12-21") if CARRY not in in_file.get(text, [])] == []
    assert (in_file["child:408"], in_file[f"blocked-by:{GONE_BLOCKER}"], in_file["has:blocked-by -is:blocked"]) == ([DROP], [DROP], [PAUSE, DROP])


def test_a_word_is_searched_in_the_name_and_the_title_of_an_issue(isolated):
    """Rule 966: a word alone, and words in quotes, are held by the name or by the title of an issue, with no
    regard to case, and by nothing else of it: no label, no product and no text below the title."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())

    assert kept("fold", cat) == fc.named(410, 416, 421)
    assert kept("FOLD list", cat) == [FOLD]
    assert kept('"list bar"', cat) == [PLAN]
    assert kept("411-plan", cat) == [PLAN]
    assert kept('"411-plan-the-list-bar plan"', cat) == []
    assert kept("core", cat) == kept("lantern", cat) == kept("seen", cat) == kept("scout", cat) == []
    assert fc.LATER.casefold().startswith("seen")


# Rule 967: the evaluator.


def test_the_issues_that_a_filter_keeps_stand_in_the_order_of_names(isolated):
    """Rule 967: the names of the issues that a tree keeps stand in the order of names, by the number of the id
    and not by its letters, and an empty filter keeps every issue that CoDuck can read."""
    files = {f"issues/{name}.md": sf.issue(title, product=P1, state="todo") for name, title in (("9-a", "Nine"), ("10-b", "Ten"), ("100-c", "A hundred"), ("b2-d", "Of another instance"), ("2-e", "Two"))}
    sf.seed(isolated, {f"products/{P1}.md": sf.product("Lantern")} | files)

    assert kept("") == kept("   ") == ["2-e", "9-a", "10-b", "100-c", "b2-d"]
    assert kept("state:todo -two") == ["9-a", "10-b", "100-c", "b2-d"]
    assert kept("state:inbox") == []


def test_an_issue_that_cannot_be_read_is_kept_by_no_filter(coduck, isolated, tmp_path):
    """Rules 967 and 968: an issue whose header cannot be used and one whose file is no text are kept by no
    filter: not by the empty one, not by a negation, not by no: and not by a word of their name; the list without
    -q lists them last, as it did."""
    fc.seed(isolated)
    sf.hand_commit(sf.state_path(isolated), UNREADABLE, when=moment("2026-12-23 09:00:00"))
    cat = issues.catalog(state.read())
    texts = ["", "-label:nothing", "no:twin", "no:author", "430", "no-state", "label:core", "product:1", "NOT (is:open OR is:closed)", "-is:open -is:closed"]

    every = listed(coduck(tmp_path, "issue", "list", "-a", "-j"))
    filtered = listed(coduck(tmp_path, "issue", "list", "-q", "", "-j"))

    assert [name for name, thing in cat.things["issue"].items() if not thing.usable] == [NO_STATE, NO_TEXT]
    assert [text for text in texts if {NO_STATE, NO_TEXT} & set(kept(text, cat))] == []
    assert (kept("", cat), kept("NOT (is:open OR is:closed)", cat), kept("no-state", cat)) == (EVERY, [], [])
    assert every == [*LISTED, NO_STATE, NO_TEXT]
    assert filtered == LISTED


def test_what_a_filter_needs_is_read_once_and_only_where_it_names_it(isolated, monkeypatch):
    """Rule 967: the stamps of the comments are read once for a filter, however many issues it is answered for and
    however often it names updated:, and not at all for a filter that does not name it; the attaches are read once
    for the catalog, and so is what it derives of the boards, the parents and what each issue blocks, by one read
    of the issues each."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    read = {"comments": 0, "attaches": 0, "boards": 0}
    commented, attached_at, named_by = issues.commented, assets.attached_at, issues.named_by

    def counted(what: str, reads):
        def counting(*args):
            read[what] += 1
            return reads(*args)

        return counting

    monkeypatch.setattr(issues, "commented", counted("comments", commented))
    monkeypatch.setattr(assets, "attached_at", counted("attaches", attached_at))
    monkeypatch.setattr(issues, "named_by", counted("boards", named_by))

    without = (kept("label:core -state:inbox created:>=2026-12-01", cat), dict(read))
    with_it = (kept("updated:>=2026-12-01 -updated:2026-12-05 OR updated:2026-11-10", cat), dict(read))
    derived = (kept("project:3 OR parent:412 OR blocks:415 OR updated:2026-12-05", cat), dict(read))
    again = (kept("project:3 OR parent:412 OR blocks:415 OR updated:2026-12-05", cat), dict(read))

    assert without == (fc.named(412), {"comments": 0, "attaches": 0, "boards": 0})
    assert with_it == (fc.named(410, 411, 412, 414, 416, 417, 419, 420, 422), {"comments": 1, "attaches": 1, "boards": 0})
    assert derived == (fc.named(410, 412, 413, 414, 415, 416, 417, 419), {"comments": 2, "attaches": 1, "boards": 3})
    assert again == (derived[0], {"comments": 3, "attaches": 1, "boards": 3})


def test_a_filter_folds_the_name_the_title_and_each_value_of_an_issue_once(isolated, monkeypatch):
    """Rules 963 and 967: a filter of many words folds the name and the title of each issue once, and not again
    for each word, and a filter that names one attribute many times folds each value that an issue holds of it
    once; a condition folds its own value at most once for each issue, and the walk folds nothing else. So what
    a filter folds grows with its conditions and the issues, and not with its conditions times what each issue
    holds. No issue of the world holds the word or carries the label, so the walk reaches every condition for
    every issue, and the issues carry more labels than there are issues, so a walk that folds the value of a
    condition again for each label folds it more often than once for each issue."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    words = issues.issue_filter(" ".join(["-ZEBRA"] * 100))
    labels = issues.issue_filter(" ".join(["-label:NOTHING"] * 60))
    carried = Counter(label for one in fc.WORLD["issues"] for label in one.get("labels", []))
    folds: Counter[str] = Counter()
    fold = filters.folded

    def folded(value: str) -> str:
        folds[value] += 1
        return fold(value)

    def walked(tree: filters.Node, value: str) -> tuple[list[str], Counter[str], bool]:
        """The issues kept, how often each text of an issue was folded, and whether the value of the conditions
        was folded at most once for each condition and each issue."""
        folds.clear()
        kept = issues.matching(cat, tree)
        own = folds.pop(value, 0)
        return kept, Counter(folds), own <= len(list(filters.conditions(tree))) * len(EVERY)

    monkeypatch.setattr(filters, "folded", folded)

    of_words = walked(words, "ZEBRA")
    of_labels = walked(labels, "NOTHING")

    assert (len(list(filters.conditions(words))), len(list(filters.conditions(labels)))) == (100, 60)
    assert carried.total() > len(EVERY)
    assert of_words == (EVERY, Counter([*EVERY, *(one["title"] for one in fc.WORLD["issues"])]), True)
    assert of_labels == (EVERY, carried, True)


def test_a_filter_of_issues_is_parsed_and_checked_before_it_is_answered(isolated):
    """Rules 966 and 967: the filter of a text is its tree, held to the table of an issue; a text that does not
    parse and one that the table does not take are refused with their place, and a tree that was not checked fails
    where the walk reaches what has no answer."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())

    assert issues.issue_filter("label:core no:twin") == filters.parsed("label:core no:twin")
    for text, place, words in (("label:", 7, 'a value is missing at 7, after "label:"'), ("(label:core", 1, "the parenthesis at 1 is never closed"), ("starred:yes", 1, f'"starred" at 1 is no attribute of an issue: {NAMES}')):
        with pytest.raises(filters.Invalid) as invalid:
            issues.issue_filter(text)
        assert (invalid.value.place, invalid.value.words) == (place, words)
    with pytest.raises(ValueError, match="no checked tree of an issue: lable:bug"):
        issues.matching(cat, filters.parsed("lable:bug"))


# Rule 968: the command.


def test_issue_list_q_prints_the_rows_of_the_list_in_its_form_and_its_order(coduck, isolated, tmp_path):
    """Rule 968: with -q the command prints the rows that the list prints, of every state, the closed ones among
    them: as columns the name, the state with blocked, the product and the title, and with -j the version and the
    rows as the list without -q gives them."""
    fc.seed(isolated)

    every = json.loads(coduck.ok(tmp_path, "issue", "list", "-a", "-j").out)
    filtered = json.loads(coduck.ok(tmp_path, "issue", "list", "-q", "product:2 OR is:blocked", "-j").out)
    as_columns = coduck(tmp_path, "issue", "list", "-q", "product:2 OR is:blocked")
    nothing = coduck(tmp_path, "issue", "list", "-q", "label:nothing")
    nothing_as_json = coduck(tmp_path, "issue", "list", "-j", "-q", "label:nothing")
    wanted = fc.named(420, 415, 412, 418, 423, 419, 421)

    assert list(filtered) == ["version", "issues"]
    assert filtered == {"version": every["version"], "issues": [row for row in every["issues"] if row["name"] in wanted]}
    assert [row["name"] for row in filtered["issues"]] == wanted
    assert sf.outcome(as_columns) == (
        0,
        sf.aligned(
            [
                (REPORT, "inbox", P2, "Report from the page"),
                (DRAW, "todo, blocked", P1, "Draw the page bar"),
                (FIX, "todo, blocked", P1, "A quick fix, the bar jumps"),
                (PAUSE, "todo", P2, "Pause the label work"),
                (CARRY, "todo", P2, "Carry the old notes over"),
                (COUNT, "complete", P2, "Count the rows twice"),
                (SAY, "cancelled, blocked", P2, 'Say "fold" in the help'),
            ]
        ),
        "",
    )
    assert sf.outcome(nothing) == (0, "", "")
    assert (nothing_as_json.status, json.loads(nothing_as_json.out), nothing_as_json.err) == (0, {"version": every["version"], "issues": []}, "")


def test_issue_list_without_q_is_as_it_was(coduck, isolated, tmp_path):
    """Rule 968: without -q the command lists the open issues and those it cannot read, and -p, -s, -l and -a
    narrow and widen the list as they did."""
    fc.seed(isolated)
    sf.hand_commit(sf.state_path(isolated), UNREADABLE, when=moment("2026-12-23 09:00:00"))
    unreadable = [(NO_STATE, "unreadable", "no product", "An issue without its state"), (NO_TEXT, "unreadable", "no product", NO_TEXT)]
    rows = {
        REPORT: (REPORT, "inbox", P2, "Report from the page"),
        DROP: (DROP, "proposed", P1, "Drop what is gone"),
        SORT: (SORT, "proposed", P1, "Sort the labels in the menu"),
        KEEP: (KEEP, "todo", P1, "Keep the mark on a reload"),
        DRAW: (DRAW, "todo, blocked", P1, "Draw the page bar"),
        FIX: (FIX, "todo, blocked", P1, "A quick fix, the bar jumps"),
        PAUSE: (PAUSE, "todo", P2, "Pause the label work"),
        CARRY: (CARRY, "todo", P2, "Carry the old notes over"),
        MEASURE: (MEASURE, "in progress", P1, "Measure the width of the bar"),
        PLAN: (PLAN, "in progress", P1, "Plan the list bar"),
        FOLD: (FOLD, "in progress", P1, "Fold a group of the list"),
        UNFOLD: (UNFOLD, "paused", P1, "Unfold the menu on a click"),
        COUNT: (COUNT, "complete", P2, "Count the rows twice"),
        SAY: (SAY, "cancelled, blocked", P2, 'Say "fold" in the help'),
    }

    plain = coduck(tmp_path, "issue", "list")
    with_closed = coduck(tmp_path, "issue", "list", "-a")
    of_a_product = coduck(tmp_path, "issue", "list", "-p", "beacon")
    of_two_states = coduck(tmp_path, "issue", "list", "-s", "complete", "-s", "paused")
    with_two_labels = coduck(tmp_path, "issue", "list", "-l", "core", "-l", "p1")
    of_all = coduck(tmp_path, "issue", "list", "-a", "-p", "1", "-l", "page")

    assert list(rows) == LISTED
    assert sf.outcome(plain) == (0, sf.aligned([*(rows[name] for name in LISTED if name not in (COUNT, SAY)), *unreadable]), "")
    assert sf.outcome(with_closed) == (0, sf.aligned([*rows.values(), *unreadable]), "")
    assert sf.outcome(of_a_product) == (0, sf.aligned([rows[REPORT], rows[PAUSE], rows[CARRY]]), "")
    assert sf.outcome(of_two_states) == (0, sf.aligned([rows[UNFOLD], rows[COUNT]]), "")
    assert sf.outcome(with_two_labels) == (0, sf.aligned([rows[PLAN]]), "")
    assert sf.outcome(of_all) == (0, sf.aligned([rows[MEASURE]]), "")


@pytest.mark.parametrize("beside", [("-p", "1"), ("-s", "todo"), ("-l", "core"), ("-a",), ("-a", "-p", "1", "-s", "todo", "-l", "core")], ids=["a product", "a state", "a label", "closed ones too", "all four"])
def test_q_beside_another_option_that_narrows_is_a_usage_error(beside, coduck, isolated, tmp_path):
    """Rule 968: -q beside -p, -s, -l or -a is a usage error that says the filter says all of it, whichever
    stands first and whatever the filter is, with exit 2 and nothing listed; -j stands beside it."""
    fc.seed(isolated)

    after = coduck(tmp_path, "issue", "list", "-q", "label:core", *beside)
    before = coduck(tmp_path, "issue", "list", *beside, "-q", "")
    as_json = coduck(tmp_path, "issue", "list", "-j", "-q", "label:core", *beside)

    for refused in (after, before, as_json):
        assert (refused.status, refused.out) == (2, "")
        assert refused.err.endswith(f"{ERROR}{ALONE}\n")
        assert refused.err.startswith("usage: coduck issue list ")


def test_a_filter_is_refused_before_anything_is_read(coduck, isolated, tmp_path):
    """Rule 968: a filter that does not parse, one that the table of an issue does not take, -q beside another
    option and a second -q are refused with exit 2 where the state repository cannot be read at all, which a filter
    that is taken then says with exit 1; the words of a refusal of the parse stand after -q as those of the check
    do, those of a word, a colon and a blank and of a quote meant as a character among them."""
    store = sf.state_path(isolated)
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text("no repository\n")

    taken = coduck(tmp_path, "issue", "list", "-q", "label:core")
    refusals = {
        "label:": 'a value is missing at 7, after "label:"',
        "label:core OR": "OR at 12 has no term after it",
        "()": "the parentheses at 1 hold nothing",
        '"fold': 'the quote at 1 is never closed; a quote meant as a character stands inside quotes as \\"',
        'Say "hello': 'the quote at 5 is never closed; a quote meant as a character stands inside quotes as \\"',
        "Fix: the bar": "the colon at 4 is followed by a blank: a condition goes on right after its colon, and a word with a colon stands in quotes",
        "label: core": "the colon at 6 is followed by a blank: a condition goes on right after its colon, and a word with a colon stands in quotes",
        "Label:core": '"Label" at 1 is no name of an attribute, which holds lowercase letters, digits, hyphens and dots alone; a word with a colon stands in quotes',
        "label:a\nlabel:b": "a filter is one line, and this one breaks at 8",
        "x" * 1001: "the character at 1001 is one too many: a filter has at most 1000",
        "lable:bug": f'"lable" at 1 is no attribute of an issue: {NAMES}',
        "state:done": '"done" at 7 is no value of state: it takes inbox, proposed, todo, "in progress", paused, complete and cancelled',
    }
    found = {text: coduck(tmp_path, "issue", "list", "-j", "-q", text) for text in refusals}
    beside = coduck(tmp_path, "issue", "list", "-q", "label:core", "-a")
    twice = coduck(tmp_path, "issue", "list", "-q", "label:core", "-q", "label:p1")

    assert (taken.status, taken.out) == (1, "")
    assert taken.err.startswith("coduck: ")
    assert {text: (refused.status, refused.out) for text, refused in found.items()} == dict.fromkeys(refusals, (2, ""))
    assert [text for text, refused in found.items() if not refused.err.endswith(f"{ERROR}-q: {refusals[text]}\n")] == []
    assert (beside.status, beside.out, beside.err.endswith(f"{ERROR}{ALONE}\n")) == (2, "", True)
    assert (twice.status, twice.out, twice.err.endswith(f"{ERROR}{ONCE}\n")) == (2, "", True)


def test_every_text_that_the_parse_refuses_is_no_filter_of_issues():
    """Rules 962 and 966: the filter of issues refuses every case that the parse refuses, with the place and the
    words of the case."""
    wrong = {}
    for case in fc.CASES:
        if "error" in case:
            with pytest.raises(filters.Invalid) as invalid:
                issues.issue_filter(case["text"])
            if (invalid.value.place, invalid.value.words) != (case["error"]["place"], case["error"]["words"]):
                wrong[case["name"]] = (invalid.value.place, invalid.value.words)

    assert wrong == {}


# Filters that start with a minus, each of which the parser would read as an option of the command, or as one
# with its value joined to its letter, if it read the argument after -q itself.
AS_OPTIONS = ["-label:core", "-has:twin is:open", "-state:inbox -label:core", "-has:twin -(label:core OR label:page)", "-a", "-p", "-j", "-h", "-q"]


def test_the_filter_is_the_argument_after_q_whatever_it_starts_with(coduck, isolated, tmp_path):
    """Rule 968: the argument after -q is the filter, also where it starts with a minus, of one term or of
    several, and where it is the letter of an option of the command, which is then no option: -q -h asks for no
    help and -q -a for no closed issues. -q and an equals sign before the filter give the same list, as the filter
    joined to the letter does, and so does NOT. -q as the last argument is the usage error of an option without its
    value, and what follows the filter is no part of it."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())

    as_typed = {text: listed(coduck(tmp_path, "issue", "list", "-j", "-q", text)) for text in AS_OPTIONS}
    with_equals = {text: listed(coduck(tmp_path, "issue", "list", f"-q={text}", "-j")) for text in AS_OPTIONS}
    without_minus = [listed(coduck(tmp_path, "issue", "list", *given, "-j")) for given in (("-q", "label:core"), ("-q=label:core",), ("-qlabel:core",))]
    with_not = listed(coduck(tmp_path, "issue", "list", "-q", "NOT label:core", "-j"))
    as_columns = coduck(tmp_path, "issue", "list", "-q", "-j")
    last = [coduck(tmp_path, "issue", "list", *given) for given in (("-q",), ("-j", "-q"))]
    too_many = coduck(tmp_path, "issue", "list", "-q", "-q", "label:core")

    assert as_typed == with_equals == {text: [name for name in LISTED if name in kept(text, cat)] for text in AS_OPTIONS}
    assert as_typed["-label:core"] == with_not == [name for name in LISTED if name not in fc.named(410, 411, 412)]
    assert as_typed["-has:twin -(label:core OR label:page)"] == [name for name in LISTED if name not in fc.named(410, 411, 412, 413, 419, 421)]
    assert (as_typed["-a"], as_typed["-h"]) == ([COUNT], [])
    assert without_minus == [fc.named(412, 411, 410)] * 3
    assert (as_columns.status, as_columns.err, as_columns.out.startswith(REPORT)) == (0, "", True)
    assert [(refused.status, refused.out) for refused in last] == [(2, "")] * 2
    assert [refused.err.endswith(f"{ERROR}argument -q: expected one argument\n") for refused in last] == [True] * 2
    assert (too_many.status, too_many.out, too_many.err.endswith("error: unrecognized arguments: label:core\n")) == (2, "", True)


@pytest.mark.parametrize(
    "twice",
    [("-q", "label:core", "-q", "label:p1"), ("-q=label:core", "-q", "label:p1"), ("-q", "label:core", "-j", "-q=label:core"), ("-q", "lable:bug", "-a", "-q", "state:done")],
    ids=["two filters", "one of them after an equals sign", "the same filter twice", "two that are refused, beside another option"],
)
def test_q_stands_once(twice, coduck, isolated, tmp_path):
    """Rule 968: a second -q is a usage error that says to write the two filters as one, with exit 2 and nothing
    listed, in either form of the option, whatever the filters are and whatever stands beside them: the second
    takes the place of the first for no one."""
    fc.seed(isolated)

    refused = coduck(tmp_path, "issue", "list", *twice)

    assert (refused.status, refused.out) == (2, "")
    assert refused.err.endswith(f"{ERROR}{ONCE}\n")
    assert refused.err.startswith("usage: coduck issue list ")
    assert listed(coduck(tmp_path, "issue", "list", "-q", "label:core label:p1", "-j")) == [PLAN]


def test_only_the_list_of_issues_takes_a_filter(coduck, isolated, tmp_path):
    """Rule 968: -q is an option of coduck issue list alone: the inbox, the list of projects and the list of
    products refuse it as an option they do not have; the help of the list names it with what it takes."""
    fc.seed(isolated)

    others = [coduck(tmp_path, *words, "-q", "label:core") for words in (("issue", "inbox"), ("project", "list"), ("product", "list"))]
    shown = coduck(tmp_path, "issue", "list", "-h")
    usage = " ".join(shown.out.split("\n\n", 1)[0].split())

    assert [(refused.status, refused.out) for refused in others] == [(2, "")] * 3
    assert all("unrecognized arguments: -q label:core" in refused.err for refused in others)
    assert (shown.status, shown.err) == (0, "")
    assert usage == "usage: coduck issue list [-h] [-j] [-q FILTER] [-p PRODUCT] [-s STATE] [-l LABEL] [-a]"
    assert "-q FILTER" in shown.out and "coduck docs filters" in " ".join(shown.out.split())
    assert "FILTER is the argument after -q whatever it starts with, as -q -label:core" in " ".join(shown.out.split())
    assert "equals sign" not in shown.out


# The documents.


def test_the_page_names_every_attribute_of_an_issue_with_its_type_and_an_example():
    """Rules 965 and 966: the part of the page on the attributes of an issue holds one item for each attribute of
    the table, in its order: the name, its type in the words of the page, that it is never empty where it is, and
    an example, a filter that the table takes and that names the attribute; the part names the command that takes a
    filter, and so does the first paragraph of the page."""
    page = PAGE.read_text(encoding="utf-8")
    part = sections(page)["The attributes of an issue"]
    items = re.findall(r"^- `([a-z-]+)` \(([a-z ]+)\): (.*?)(?=\n- |\n\n|\Z)", part, re.MULTILINE | re.DOTALL)
    table = issues.ISSUE_ATTRIBUTES
    examples = {name: [filters.checked(filters.parsed(text), table) for text in re.findall(r"`([^`]+)`", said) if ":" in text] for name, _, said in items}
    first = page.split("\n\n")[1]

    never_empty = [one.name for one in table.attributes if not one.empty]

    assert [(name, words) for name, words, _ in items] == [(one.name, TYPE_WORDS[one.type]) for one in table.attributes]
    assert [name for name, _, said in items if "never empty" in " ".join(said.split())] == never_empty == ["state", "product", "is"]
    assert [name for name, found in examples.items() if not any(name in {one.attribute for one in filters.conditions(tree)} for tree in found)] == []
    assert [words for words in TYPE_WORDS.values() if f"**{words}**" not in part] == []
    assert "`coduck issue list -q FILTER`" in " ".join(part.split())
    assert "`coduck issue list -q FILTER`" in " ".join(first.split()) and "yet" not in first


def test_the_documents_say_how_issues_are_listed_by_a_filter():
    """Rule 968: the reference gives the usage of the list with -q and says what it lists and what it refuses, the
    page on the command shows a filter, and the skill tells an agent to list issues by one and where the language
    is written; each says that the filter is the argument after -q whatever it starts with, and none asks for an
    equals sign; the page says how product: reads its value, and not that it reads it as -p does."""
    reference = " ".join((ROOT / "docs" / "reference.md").read_text(encoding="utf-8").split())
    cli = " ".join((ROOT / "docs" / "cli.md").read_text(encoding="utf-8").split())
    skill = " ".join((ROOT / "src" / "coduck" / "SKILL.md").read_text(encoding="utf-8").split())
    page = " ".join(sections(PAGE.read_text(encoding="utf-8"))["The attributes of an issue"].split())

    assert "`coduck issue list [-j] [-q FILTER] [-p PRODUCT] [-s STATE] [-l LABEL] [-a]`" in reference
    assert "`-q FILTER` lists exactly the issues that the filter keeps" in reference
    assert "no command and no list takes yet" not in reference
    assert 'coduck issue list -q "' in cli and "filters.md" in cli
    assert 'coduck issue list -q "' in skill and "coduck docs filters" in skill
    assert "`coduck issue list -q -label:core`" in page and "the argument after `-q`, whatever it starts with" in page
    assert [name for name, said in (("the page", page), ("cli.md", cli), ("the skill", skill), ("the reference", reference)) if "equals sign" in said or "the argument after" not in said] == []
    assert "product in full or by its id" in page and "name what those options name" not in page
