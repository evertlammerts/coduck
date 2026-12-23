"""Rule 970: a filter of issues translates to one query on a database. `filterqueries` holds the tables of an
issue, the loader that fills them from a world in the form of the file of cases, and the translation of a checked
tree to the text of one SELECT with its parameters; SQLite stands for the database. Every case of the file that
keeps issues is answered three times, by the case, by the query and by `issues.matching` over the state repository
of the world, and the three agree; so do the negation of every case, every attribute of the table of an issue with
every operator that its type takes, a filter at the limits of the language, and what the world of the cases lacks,
over a world of the test's own. A condition is 1 or 0 of every issue and never NULL, no value stands in the text
of a query, and the database folds no letter. No backend that keeps issues in a database exists: the test proves
that the language lets one be built, and whoever adds an attribute of an issue or an operator adds its SQL here,
and with a type that no attribute of an issue had, the conditions that the test tries of it."""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

import filtercases as fc
import filterqueries as fq
import statefixtures as sf
from coduck import filters, issues, state
from coduck.filters import DAY, PROPERTIES, THING, And, Condition, Not, Or

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "docs" / "filters.md"
PART = "A filter as a query"
KNOWN = {one.name: one for one in issues.ISSUE_ATTRIBUTES.attributes}
# The types whose operators and values `conditions_on` knows, which are those of the attributes of an issue. A type
# of the language that no attribute of an issue has, as one of another kind of thing, needs no SQL here.
TRIED = {filters.CHOICE, filters.ONE, filters.SET, THING, DAY, PROPERTIES}
FOLD, PLAN, FIX, MEASURE, SORT, DRAW, UNFOLD, KEEP, PAUSE, COUNT, REPORT, SAY, DROP, CARRY = fc.NAMES
# The tables of the schema, each with its columns in their order.
TABLES = {
    "issues": ["name", "name_f", "id", "title", "title_f", "state", "product", "product_f", "product_id", "milestone", "milestone_f", "twin", "twin_f", "author", "author_f", "created_at", "updated_at"],
    "labels": ["issue", "label", "label_f"],
    "assignees": ["issue", "assignee", "assignee_f"],
    "relations": ["kind", "issue", "target", "target_f", "target_id"],
    "boards": ["project", "project_f", "project_id", "issue"],
}
# The columns that hold no text, each with the type that the schema gives it.
NUMBERS = {("issues", "created_at"): "BIGINT", ("issues", "updated_at"): "BIGINT"}
# A query that ends, after as many rows as it is given, each of which takes SQLite more than one step.
COUNTED = "WITH RECURSIVE counted(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM counted WHERE n < ?) SELECT COUNT(*) FROM counted"
# What the text of a query is made of: the words of SQL, the names of the schema, the marks of its parameters, and
# of digits the 1 that a subquery selects and the 0 that the place of a word is compared with.
TEXT_OF_A_QUERY = re.compile(r"[A-Za-z_.,()?<>= 01]+")
# What would fold a letter or read a pattern in the database, which no query does.
BY_THE_DATABASE = re.compile(r"\b(LIKE|GLOB|REGEXP|COLLATE|LOWER|UPPER)\b", re.IGNORECASE)
SELECT = "SELECT i.name FROM issues i"
ABOVE = "WITH RECURSIVE above(issue, ancestor) AS (SELECT name, name FROM issues UNION SELECT a.issue, k.issue FROM above a JOIN relations k ON k.kind = ? AND k.target = a.ancestor) "
RELATED = "EXISTS (SELECT 1 FROM relations k WHERE k.kind = ? AND k.issue = i.name"
NAMING = "EXISTS (SELECT 1 FROM relations k JOIN issues n ON n.name = k.issue WHERE k.kind = ? AND k.target = i.name"
OPEN = list(issues.OPEN)
DEC_1, DEC_2, DEC_22 = (fc.seconds(f"2026-12-{day}T00:00:00+00:00") for day in ("01", "02", "22"))
# One filter of each kind of condition, with what stands after WHERE in its query, or the whole query where it
# does not start as SELECT does, and its parameters.
SHAPES = [
    ("", None, []),
    ("Fold", "(instr(i.name_f, ?) > 0 OR instr(i.title_f, ?) > 0)", ["fold", "fold"]),
    ('state:todo,"In Progress"', "i.state IN (?, ?)", ["todo", "in progress"]),
    ("product:1-Lantern", "(i.product_f IN (?) OR (i.product_id IS NOT NULL AND i.product_id IN (?)))", ["1-lantern", "1-lantern"]),
    ("milestone:1.12.0", "(i.milestone_f IS NOT NULL AND i.milestone_f IN (?))", ["1.12.0"]),
    ("twin:ACME/work#12,acme/work#15", "(i.twin_f IS NOT NULL AND i.twin_f IN (?, ?))", ["acme/work#12", "acme/work#15"]),
    ("author:Scout", "(i.author_f IS NOT NULL AND i.author_f IN (?))", ["scout"]),
    ("has:twin", "i.twin_f IS NOT NULL", []),
    ("no:author", "NOT (i.author_f IS NOT NULL)", []),
    ("label:Core,p1", "EXISTS (SELECT 1 FROM labels l WHERE l.issue = i.name AND l.label_f IN (?, ?))", ["core", "p1"]),
    ("has:label", "EXISTS (SELECT 1 FROM labels l WHERE l.issue = i.name)", []),
    ("assignee:ada", "EXISTS (SELECT 1 FROM assignees s WHERE s.issue = i.name AND s.assignee_f IN (?))", ["ada"]),
    ("review:1-lantern:fold-the-list", f"{RELATED} AND k.target_f IN (?))", ["review", "1-lantern:fold-the-list"]),
    ("has:pull-request", f"{RELATED})", ["pull-request"]),
    ("child:414", f"{RELATED} AND (k.target_f IN (?) OR k.target_id IN (?)))", ["child", "414", "414"]),
    ("blocked-by:412-fix-the-bar,419", f"{RELATED} AND (k.target_f IN (?, ?) OR k.target_id IN (?, ?)))", ["blocked-by", "412-fix-the-bar", "419", "412-fix-the-bar", "419"]),
    ("parent:412", f"{NAMING} AND (n.name_f IN (?) OR n.id IN (?)))", ["child", "412", "412"]),
    ("blocks:412", f"{NAMING} AND (n.name_f IN (?) OR n.id IN (?)))", ["blocked-by", "412", "412"]),
    ("has:parent", f"{NAMING})", ["child"]),
    (
        "project:3",
        f"{ABOVE}{SELECT} WHERE EXISTS (SELECT 1 FROM above a JOIN boards b ON b.issue = a.ancestor WHERE a.issue = i.name AND (b.project_f IN (?) OR b.project_id IN (?)))",
        ["child", "3", "3"],
    ),
    ("no:project", f"{ABOVE}{SELECT} WHERE NOT (EXISTS (SELECT 1 FROM above a JOIN boards b ON b.issue = a.ancestor WHERE a.issue = i.name))", ["child"]),
    ("created:2026-12-01", "(i.created_at IS NOT NULL AND (i.created_at >= ? AND i.created_at < ?))", [DEC_1, DEC_2]),
    ("created:2026-12-01,2026-12-22", "(i.created_at IS NOT NULL AND ((i.created_at >= ? AND i.created_at < ?) OR (i.created_at >= ? AND i.created_at < ?)))", [DEC_1, DEC_2, DEC_22, DEC_22 + 86400]),
    ("created:>=2026-12-01", "(i.created_at IS NOT NULL AND i.created_at >= ?)", [DEC_1]),
    ("created:>2026-12-01", "(i.created_at IS NOT NULL AND i.created_at >= ?)", [DEC_2]),
    ("updated:<2026-12-01", "(i.updated_at IS NOT NULL AND i.updated_at < ?)", [DEC_1]),
    ("updated:<=2026-12-01", "(i.updated_at IS NOT NULL AND i.updated_at < ?)", [DEC_2]),
    ("updated:2026-12-01..2026-12-21", "((i.updated_at IS NOT NULL AND i.updated_at >= ?) AND (i.updated_at IS NOT NULL AND i.updated_at < ?))", [DEC_1, DEC_22]),
    ("has:updated", "i.updated_at IS NOT NULL", []),
    ("is:Open", "i.state IN (?, ?, ?, ?, ?)", OPEN),
    ("is:closed", "i.state NOT IN (?, ?, ?, ?, ?)", OPEN),
    ("is:blocked", "EXISTS (SELECT 1 FROM relations k JOIN issues b ON b.name = k.target WHERE k.kind = ? AND k.issue = i.name AND b.state IN (?, ?, ?, ?, ?))", ["blocked-by", *OPEN]),
    ("is:closed,blocked", "(i.state NOT IN (?, ?, ?, ?, ?) OR EXISTS (SELECT 1 FROM relations k JOIN issues b ON b.name = k.target WHERE k.kind = ? AND k.issue = i.name AND b.state IN (?, ?, ?, ?, ?)))", [*OPEN, "blocked-by", *OPEN]),
    ("-milestone:1.12.0", "NOT ((i.milestone_f IS NOT NULL AND i.milestone_f IN (?)))", ["1.12.0"]),
    ("has:twin no:milestone", "(i.twin_f IS NOT NULL AND NOT (i.milestone_f IS NOT NULL))", []),
    ("has:twin OR state:inbox", "(i.twin_f IS NOT NULL OR i.state IN (?))", ["inbox"]),
    ("-(has:twin OR state:inbox)", "NOT ((i.twin_f IS NOT NULL OR i.state IN (?)))", ["inbox"]),
]
# Filters at the limits of the language, 1000 characters each, with the issues of the world that they keep and
# the parameters of their queries: the most terms that a filter holds, 500, each a word searched in the name and
# in the title, and one condition on a thing with 496 values, each compared with a name and with an id.
MOST_WORDS = " ".join(["e"] * 499 + ["th"])
MOST_VALUES = "child:" + ",".join(["4"] * 494 + ["41", "414"])
AT_THE_LIMITS = [(MOST_WORDS, fc.others(422), 1000), (MOST_VALUES, [FIX], 993)]
# A value that would end the text of a query, were it put there and not given as a parameter.
QUOTED = "label:\"core' OR '1' = '1\""
# A world of the test's own, in the form of the world of the cases, with what that one lacks: an issue with two
# parents, on two boards through them, with two reviews and two pull requests; one on a board itself and under a
# parent on another; two issues that name each other among their children; a label, a milestone, a twin and a pull
# request that start as the name of a thing does, with an id and a hyphen; a milestone with letters; an issue of a
# product that is none, whose name starts with no id; a title with a letter that folds to two and with the
# characters that a pattern of SQL reads as any text and any character; and an issue whose child and whose blocker
# are names that start with no id, so that the id beside each is NULL.
MADE = "2026-12-01T00:00:00+00:00"
P1 = "1-lantern"
FIRST, SECOND = "2-first", "3-second"
TOP, OTHER_TOP, SHARED, BOTH, ROUND, AND_ROUND, LOST = "10-top", "11-other-top", "12-shared", "13-on-a-board-and-under-a-parent", "14-round", "15-and-round", "16-of-no-product"
BARE, GONE, MISSING = "17-of-names-with-no-id", "gone", "missing"
STAMPS = {"author": "scout", "created": MADE, "updated": MADE}
OTHER_WORLD: dict[str, list[dict]] = {
    "products": [{"name": P1, "title": "Lantern"}],
    "projects": [
        {"name": FIRST, "title": "First", "product": P1, "state": "open", "issues": [TOP]},
        {"name": SECOND, "title": "Second", "product": P1, "state": "closed", "issues": [OTHER_TOP, BOTH, ROUND]},
    ],
    "issues": [
        {"name": TOP, "title": "Top", "product": P1, "state": "todo", "children": [SHARED, BOTH]} | STAMPS,
        {"name": OTHER_TOP, "title": "Other top", "product": P1, "state": "todo", "children": [SHARED]} | STAMPS,
        {
            "name": SHARED,
            "title": "Shared",
            "product": P1,
            "state": "todo",
            "labels": ["12-core"],
            "milestone": "12-Next",
            "twin": "12-acme/work#3",
            "pull-requests": ["12-acme/work#4", "acme/work#5"],
            "reviews": ["1-lantern:one", "1-lantern:two"],
        }
        | STAMPS,
        {"name": BOTH, "title": "On a board and under a parent", "product": P1, "state": "todo"} | STAMPS,
        {"name": ROUND, "title": "Round", "product": P1, "state": "todo", "children": [AND_ROUND]} | STAMPS,
        {"name": AND_ROUND, "title": "And round", "product": P1, "state": "todo", "children": [ROUND]} | STAMPS,
        {"name": LOST, "title": "Die Straße ist 100% _neu_", "product": "nowhere", "state": "todo"} | STAMPS,
        {"name": BARE, "title": "Of names with no id", "product": P1, "state": "todo", "children": [GONE], "blocked-by": [MISSING]} | STAMPS,
    ],
}
EVERY_OTHER = [TOP, OTHER_TOP, SHARED, BOTH, ROUND, AND_ROUND, LOST, BARE]
# Filters over that world and the issues of it that each keeps.
BEYOND = [
    ("project:2", [TOP, SHARED, BOTH]),
    ("project:3-second", [OTHER_TOP, SHARED, BOTH, ROUND, AND_ROUND]),
    ("project:2 project:3", [SHARED, BOTH]),
    ("-project:2", [OTHER_TOP, ROUND, AND_ROUND, LOST, BARE]),
    ("has:project", [TOP, OTHER_TOP, SHARED, BOTH, ROUND, AND_ROUND]),
    ("no:project", [LOST, BARE]),
    ("parent:10", [SHARED, BOTH]),
    ("parent:11-other-top", [SHARED]),
    ("parent:10 parent:11", [SHARED]),
    ("parent:14 OR parent:15", [ROUND, AND_ROUND]),
    ("child:14 child:15", []),
    ("review:1-lantern:one review:1-lantern:two", [SHARED]),
    ("pull-request:12-acme/work#4 pull-request:acme/work#5", [SHARED]),
    ("milestone:12-NEXT", [SHARED]),
    ("label:12-core twin:12-ACME/work#3", [SHARED]),
    ("label:12 OR milestone:12 OR twin:12 OR pull-request:12 OR review:1", []),
    ("product:nowhere", [LOST]),
    ("product:1", [TOP, OTHER_TOP, SHARED, BOTH, ROUND, AND_ROUND, BARE]),
    ("-product:1", [LOST]),
    ("-product:1-lantern,2", [LOST]),
    ("STRASSE", [LOST]),
    ("straße", [LOST]),
    ('"100% _neu_"', [LOST]),
    ("%", [LOST]),
    ("_", [LOST]),
    ("0_", []),
    ("%top", []),
    ("-%", [TOP, OTHER_TOP, SHARED, BOTH, ROUND, AND_ROUND, BARE]),
    ("author:SCOUT created:2026-12-01 updated:2026-12-01", EVERY_OTHER),
    ("child:gone", [BARE]),
    ("child:GONE blocked-by:missing", [BARE]),
    ("-child:gone", [TOP, OTHER_TOP, SHARED, BOTH, ROUND, AND_ROUND, LOST]),
    ("child:12", [TOP, OTHER_TOP]),
    ("-child:12", [SHARED, BOTH, ROUND, AND_ROUND, LOST, BARE]),
    ("-blocked-by:12", EVERY_OTHER),
    ("is:blocked", []),
]


@pytest.fixture
def database() -> Iterator[sqlite3.Connection]:
    """The database of the world of the cases."""
    with closing(fq.load(fc.WORLD)) as db:
        yield db


def sections(text: str) -> dict[str, str]:
    """Each section of level two of a page, by its title."""
    parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def rows(db: sqlite3.Connection, text: str, *given: str | int) -> list[tuple]:
    return db.execute(text, given).fetchall()


def day(when: float) -> str:
    """The day in UTC of a time in seconds since the epoch, as a filter writes it."""
    return datetime.fromtimestamp(when, UTC).date().isoformat()


def differing(cat: issues.Catalog, db: sqlite3.Connection, tree: filters.Node, **more: list[str]) -> dict[str, list[str]]:
    """What the query and the walk answer a tree with, and what else is given to hold them to; empty where all of
    them are one list."""
    answers = more | {"the query": fq.kept(db, tree), "the walk": issues.matching(cat, tree)}
    first = next(iter(answers.values()))
    return {} if all(answer == first for answer in answers.values()) else answers


def unknown(db: sqlite3.Connection, one: Condition) -> list[tuple]:
    """The issues of which the SQL of a condition is neither 1 nor 0, each with what it is."""
    return [(name, said) for name, said in db.execute(*fq.truth(one)) if said not in (0, 1)]


def with_other_values(tree: filters.Node) -> filters.Node:
    """The tree with another value in the place of each of its values, one that its attribute takes: another day,
    another state, another text. A word of is: stays, since it names a property and is no value of the issue."""
    if isinstance(tree, Condition):
        known = KNOWN.get(tree.attribute)
        if known is not None and known.type == PROPERTIES:
            return tree
        other = None if known is None else "1999-12-31" if known.type == DAY else known.values[-1] if known.values else None
        return Condition(tree.attribute, tree.op, tuple(other or f"{value} and more" for value in tree.values))
    if isinstance(tree, Not):
        return Not(with_other_values(tree.node))
    nodes = tuple(with_other_values(node) for node in tree.nodes)
    return And(nodes) if isinstance(tree, And) else Or(nodes)


def held_by(cat: issues.Catalog) -> dict[str, list]:
    """Every value that an issue of the catalog holds of each attribute of the table, as the walk reads it, each
    once."""
    said = issues.said_of(["issue"], cat)
    found: dict[str, list] = {}
    for name in KNOWN:
        read = [issues.attribute(cat, thing, name, said) for thing in issues.by_name(cat.things["issue"]) if thing.usable]
        values = [value for one in read if one is not None for value in ([one] if isinstance(one, str | int | float) else one)]
        found[name] = list(dict.fromkeys(values))
    return found


def conditions_on(known: filters.Attribute, held: list) -> list[Condition]:
    """Conditions on one attribute with every operator that its type takes. A day: each day that an issue holds,
    the day before the first and the day after the last, alone and with each comparison, and two days as one of
    them. A fixed list: each of its values, and two of them. Anything else: each value that an issue holds, as
    written and in capitals, a part of it, for a thing its id, and a value that no issue holds, and two as one of
    them. And has: where an issue can be without the attribute."""
    if known.type == DAY:
        values = sorted({day(when) for when in held} | {day(min(held) - 86400), day(max(held) + 86400)})
        ops = (filters.EQUALS, *filters.COMPARISONS)
    else:
        ids = [named for one in held if (named := filters.id_of(filters.folded(one))) is not None] if known.type == THING else []
        values = list(known.values) or list(dict.fromkeys([*held, *(one.upper() for one in held), *(one[:-1] for one in held if one[:-1].strip()), *ids, "held by none"]))
        ops = (filters.EQUALS,)
    each = [Condition(known.name, op, (one,)) for one in values for op in ops]
    several = [Condition(known.name, filters.EQUALS, (values[0], values[-1])), Condition(known.name, filters.EQUALS, tuple(values[:3]))]
    return [*each, *several, *([Condition(known.name, filters.HAS)] if known.empty else [])]


def words_of(world: dict) -> list[Condition]:
    """A search of each word that a name or a title of the world holds, as written and in capitals, of each name
    and each title whole, and of a word that none holds."""
    texts = [text for one in world["issues"] for text in (one["name"], one["title"])]
    words = [word for text in texts for word in re.split(r"[ -]+", text) if word]
    return [Condition(filters.TEXT, filters.HOLDS, (word,)) for word in dict.fromkeys([*words, *(word.upper() for word in words), *texts, "held by none"])]


def seed_other(isolated: sf.Isolated) -> None:
    """Makes the state repository of the world of the test's own, by one commit of the author and at the time
    that each of its issues names."""
    world = OTHER_WORLD
    products = {f"products/{one['name']}.md": sf.product(one["title"]) for one in world["products"]}
    projects = {f"projects/{one['name']}.md": sf.project(one["title"], product=one["product"], state=one["state"], issues=one["issues"]) for one in world["projects"]}
    files = {f"issues/{one['name']}.md": fc.issue_file(one) for one in world["issues"]}
    sf.seed(isolated, products | projects | files, author=STAMPS["author"], when=fc.seconds(MADE))


# The schema and the loader.


def test_the_schema_holds_an_issue_in_five_tables_with_each_folded_value_beside_the_written_one(database):
    """Rule 970: the schema is five tables, of the issues, of their labels, of their assignees, of their
    relations, a child, a blocker, a review and a pull request each a row with its kind, and of the issues of each
    board. Each value that a condition compares with no regard to case stands twice, as written and folded, in a
    column named _f, by `filters.folded` and by nothing of the database; a state stands once, since each of the
    seven is its own fold. The id that the folded name of a thing starts with stands beside it, of an issue, of
    the product of an issue, of a project and of the target of a child and of a blocker, and of no review and no
    pull request, which are no things. Every column is a text but the two times, which are BIGINT, since an
    INTEGER, 64 bits in SQLite, is 32 in PostgreSQL and in DuckDB and holds no day after 2038."""
    described = {table: database.execute(f"PRAGMA table_info({table})").fetchall() for table in TABLES}
    columns = {table: [row[1] for row in held] for table, held in described.items()}
    numbers = {(table, row[1]): row[2] for table, held in described.items() for row in held if row[2] != "TEXT"}
    folded = [(table, column[:-2], column) for table, held in TABLES.items() for column in held if column.endswith("_f")]
    pairs = {(table, column): rows(database, f"SELECT {written}, {column} FROM {table}") for table, written, column in folded}
    ids = {
        ("issues", "name_f", "id"): rows(database, "SELECT name_f, id FROM issues"),
        ("issues", "product_f", "product_id"): rows(database, "SELECT product_f, product_id FROM issues"),
        ("boards", "project_f", "project_id"): rows(database, "SELECT project_f, project_id FROM boards"),
        ("relations", "target_f", "target_id"): rows(database, "SELECT target_f, target_id FROM relations WHERE kind IN ('child', 'blocked-by')"),
    }

    assert [name for (name,) in database.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY rowid")] == list(TABLES)
    assert columns == TABLES
    assert numbers == NUMBERS
    assert [(table, written) for table, written, _ in folded if written not in TABLES[table]] == []
    assert {place: [pair for pair in held if pair[1] != (None if pair[0] is None else filters.folded(pair[0]))] for place, held in pairs.items()} == {place: [] for place in pairs}
    assert ("Core", "core") in pairs["labels", "label_f"] and ("Fold a group of the list", "fold a group of the list") in pairs["issues", "title_f"]
    assert [state for state in issues.ISSUE_STATES if filters.folded(state) != state] == []
    assert {place: [pair for pair in held if pair[1] != filters.id_of(pair[0])] for place, held in ids.items()} == {place: [] for place in ids}
    assert rows(database, "SELECT DISTINCT kind, target_id FROM relations WHERE kind NOT IN ('child', 'blocked-by') ORDER BY kind") == [("pull-request", None), ("review", None)]
    assert BY_THE_DATABASE.search(fq.SCHEMA) is None


def test_the_loader_fills_the_tables_from_the_world_alone(database, isolated):
    """Rule 970: `load` reads a world in the form of the file of cases and no state repository: an issue is a row
    with its fields, its author and its times in seconds since the epoch, each NULL where the world gives it none;
    each label, each assignee and each relation is a row, a name that leads nowhere among the relations as any
    other; and the board of a project holds what the project names, with nothing derived: no parent, no blocked
    issue and no issue under a parent on a board."""
    counts = {table: rows(database, f"SELECT COUNT(*) FROM {table}")[0][0] for table in TABLES}
    of_an_issue = "SELECT name, id, state, product_f, product_id, milestone_f, twin_f, author_f, created_at, updated_at FROM issues WHERE name = ?"
    related = "SELECT kind, target, target_id FROM relations WHERE issue = ? ORDER BY kind, target"

    assert not sf.state_path(isolated).exists()
    assert counts == {"issues": 14, "labels": 18, "assignees": 4, "relations": 14, "boards": 1}
    assert rows(database, of_an_issue, PLAN) == [(PLAN, "411", "in progress", "1-lantern", "1", "1.12.0", "acme/work#12", "scout", fc.seconds("2026-11-30T23:59:59+00:00"), fc.seconds("2026-12-21T23:59:59+00:00"))]
    assert rows(database, of_an_issue, CARRY) == [(CARRY, "423", "todo", "2-beacon", "2", None, None, None, None, None)]
    assert rows(database, "SELECT label, label_f FROM labels WHERE issue = ? ORDER BY label", PAUSE) == [("a,b", "a,b"), ("needs review", "needs review")]
    assert rows(database, "SELECT issue, assignee_f FROM assignees ORDER BY issue, assignee") == [(PLAN, "ada"), (MEASURE, "grace"), (UNFOLD, "ada"), (UNFOLD, "grace")]
    assert rows(database, related, FOLD) == [("child", FIX, "412"), ("review", "1-lantern:fold-the-list", None)]
    assert rows(database, related, DROP) == [("blocked-by", "409-a-blocker-that-is-gone", "409"), ("child", "408-a-part-that-is-gone", "408")]
    assert rows(database, related, COUNT) == [("pull-request", "acme/work#7", None)]
    assert rows(database, "SELECT project, project_f, project_id, issue FROM boards") == [("3-the-list-bar", "3-the-list-bar", "3", FOLD)]


def test_the_loader_stops_a_query_that_runs_too_long():
    """Rule 970: a database of `load` answers a query that is short and stops one after `STEPS` steps of SQLite,
    which fails as interrupted: a count of as many rows as that, each of which takes more than a step, though it
    would end. So the closure over the parents with UNION ALL in the place of UNION, which never ends where two
    issues name each other among their children, fails too and does not run on; it is tried only after the count,
    so that a loader that stops nothing fails this test and does not hang it. The closure as a query writes it,
    with UNION, ends on the same database, which answers after it stopped a query."""
    never_ending = fq.ABOVE.replace("UNION", "UNION ALL") + "SELECT COUNT(*) FROM above"
    with closing(fq.load(OTHER_WORLD)) as db:
        short = rows(db, COUNTED, 1000)
        with pytest.raises(sqlite3.OperationalError, match="interrupted"):
            rows(db, COUNTED, fq.STEPS)
        with pytest.raises(sqlite3.OperationalError, match="interrupted"):
            rows(db, never_ending, fq.CHILD)
        after = rows(db, fq.ABOVE + "SELECT ancestor FROM above WHERE issue = ? ORDER BY ancestor", fq.CHILD, ROUND)

    assert short == [(1000,)]
    assert never_ending.count("UNION ALL") == 1
    assert after == [(ROUND,), (AND_ROUND,)]


# The translation.


def test_every_attribute_of_an_issue_has_its_place_in_the_schema():
    """Rule 970: the translation places every attribute of the table of an issue and no other: a day in a column
    of seconds, the words of is: each with a condition of its own, and every other attribute in a column of the row
    of the issue or in the rows of a table, a thing with the column of its id and no other type with one."""
    placed = [*fq.PLACES, *fq.TIMES, fq.IS]

    assert sorted(placed) == sorted(KNOWN)
    assert set(fq.TIMES) == {name for name, known in KNOWN.items() if known.type == DAY}
    assert {name for name, place in fq.PLACES.items() if place.id is not None} == {name for name, known in KNOWN.items() if known.type == THING}
    assert (KNOWN[fq.IS].type, tuple(fq.PROPERTIES)) == (PROPERTIES, KNOWN[fq.IS].values)


@pytest.mark.parametrize(("text", "where", "given"), SHAPES, ids=[text or "the empty filter" for text, _, _ in SHAPES])
def test_each_kind_of_condition_has_one_form_of_sql(text, where, given):
    """Rule 970: the query of a filter is one SELECT of the names of the issues, with no WHERE for the empty
    filter. A value of a fixed list is a comparison of a column; one value that can be missing is one guarded by
    IS NOT NULL; several values are an EXISTS over their rows; a thing is compared by its folded name and by its
    id; a parent and what an issue blocks are the relations that name the issue, joined to the issue that holds
    each; a project is an EXISTS over the boards of the issue and of all that it is a part of, by one recursive
    query at the head; a day is a comparison of the seconds with the start of a day or of the day after; open and
    closed are the state, and blocked a join to the blockers and their state; a word is searched in the folded
    name and the folded title; and, or and not are AND, OR and NOT."""
    whole = SELECT if where is None else where if where.startswith("WITH ") else f"{SELECT} WHERE {where}"

    assert fq.query(issues.issue_filter(text)) == (whole, given)


def test_no_value_stands_in_the_text_of_a_query_and_the_database_folds_nothing():
    """Rule 970: the text of a query follows from the shape of the tree alone: with another value in the place of
    each value of a case, the text is the same. It holds no quote and nothing but the words of SQL, the names of
    the schema and a mark for each parameter; every parameter is a text or a whole number; and it names nothing
    that folds a letter or reads a pattern in the database, so a value is a parameter, folded by `filters.folded`
    before it is given."""
    made = {case["name"]: (issues.issue_filter(case["text"]), *fq.query(issues.issue_filter(case["text"]))) for case in fc.KEPT}
    with_a_quote = fq.query(issues.issue_filter(QUOTED))

    assert [name for name, (tree, text, _) in made.items() if fq.query(with_other_values(tree))[0] != text] == []
    assert [name for name, (_, text, given) in made.items() if not TEXT_OF_A_QUERY.fullmatch(text) or text.count("?") != len(given)] == []
    assert [name for name, (_, _, given) in made.items() if any(type(one) not in (str, int) for one in given)] == []
    assert [name for name, (_, text, _) in made.items() if BY_THE_DATABASE.search(text)] == []
    assert with_a_quote == (f"{SELECT} WHERE EXISTS (SELECT 1 FROM labels l WHERE l.issue = i.name AND l.label_f IN (?))", ["core' or '1' = '1"])
    assert fq.query(issues.issue_filter("label:x"))[0] == with_a_quote[0]


# The answers.


def test_the_query_keeps_the_issues_of_every_case(database, isolated):
    """Rule 970: every case of the file that keeps issues is answered three times, by the issues that the case
    names, by the query over the tables of the world, and by `issues.matching` over the state repository of the
    world, and the three are one list; where they are not, the case stands with each of its answers."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    differ = {}
    for case in fc.KEPT:
        found = differing(cat, database, issues.issue_filter(case["text"]), **{"the case": case["issues"]})
        if found:
            differ[case["name"]] = {"the filter": case["text"]} | found

    assert differ == {}
    assert len(fc.KEPT) == 209


def test_the_negation_of_every_case_keeps_the_other_issues(database, isolated):
    """Rules 963 and 970: NOT of the query of a case keeps exactly the issues of the world that the case does not
    name, as the walk of the negated tree does, since no condition of a query is unknown of an issue: for every
    case but the two of the empty filter, which is a part of no other tree."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    differ = {}
    for case in fc.KEPT:
        tree = issues.issue_filter(case["text"])
        if tree != And(()):
            found = differing(cat, database, Not(tree), **{"the others": [name for name in fc.NAMES if name not in case["issues"]]})
            if found:
                differ[case["name"]] = {"the filter": case["text"]} | found

    assert differ == {}
    assert [case["name"] for case in fc.KEPT if issues.issue_filter(case["text"]) == And(())] == ["an empty filter keeps all", "blanks alone are an empty filter"]


def test_every_attribute_is_answered_by_a_query_with_every_operator_that_its_type_takes(database, isolated):
    """Rules 963 and 970: a condition on each attribute of the table of an issue, with each operator that its type
    takes and with each value that an issue of the world holds of it, in other case, in part, by its id and held by
    none, and a search of each word of the world, keeps by the query what it keeps by the walk, and so does its
    negation; its SQL is 1 or 0 of every issue and NULL of none. The conditions name every attribute of the table
    and the text, and every operator of the language, so that one that is added without its SQL fails here; and
    every attribute has a type whose operators and values the test knows (`TRIED`), so that an attribute of an
    issue with another type fails here until its conditions are tried, and a type that no issue has does not."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    held = held_by(cat)
    tried = [one for known in KNOWN.values() for one in conditions_on(known, held[known.name])] + words_of(fc.WORLD)
    differ = {}
    for one in tried:
        filters.checked(one, issues.ISSUE_ATTRIBUTES)
        found = {"as it is": differing(cat, database, one), "negated": differing(cat, database, Not(one)), "unknown of": unknown(database, one)}
        if any(found.values()):
            differ[filters.written(one)] = found

    assert differ == {}
    assert {one.attribute for one in tried} == {*KNOWN, filters.TEXT}
    assert {one.op for one in tried} == set(filters.OPERATORS)
    assert [name for name, known in KNOWN.items() if known.type not in TRIED] == []
    assert [name for name, values in held.items() if not values] == []


def test_a_condition_on_a_value_that_is_not_there_is_false_and_never_unknown(database):
    """Rules 963 and 970: of the issue that a merge alone brought in, which has no label, no milestone, no twin,
    no author and no time, the SQL of a condition on each of them is 0 and not NULL, with each operator, so NOT
    of it is 1 and the negated filter keeps the issue; a comparison of a column alone, as SQL writes it, is NULL
    of that issue, and its negation keeps the issue no more than the comparison does."""
    texts = ["milestone:1.12.0", "twin:acme/work#12", "author:grace", "label:core", "parent:412", "project:3", "created:2026-12-01", "created:>=1970-01-01", "created:<2100-01-01", "updated:<=2100-01-01", "updated:>1970-01-01"]
    said = {text: dict(database.execute(*fq.truth(issues.issue_filter(text))))[CARRY] for text in texts}
    negated = {text: dict(database.execute(*fq.truth(issues.issue_filter(f"-{text}"))))[CARRY] for text in texts}
    bare = "SELECT i.author_f IN (?), NOT (i.author_f IN (?)), i.created_at >= ?, NOT (i.created_at >= ?) FROM issues i WHERE i.name = ?"

    assert said == dict.fromkeys(texts, 0)
    assert negated == dict.fromkeys(texts, 1)
    assert [text for text in texts if CARRY not in fq.kept(database, issues.issue_filter(f"-{text}"))] == []
    assert database.execute(bare, ("grace", "grace", 0, 0, CARRY)).fetchall() == [(None, None, None, None)]


@pytest.mark.parametrize(("text", "kept", "parameters"), AT_THE_LIMITS, ids=["the most words", "the most values of a thing"])
def test_a_filter_at_the_limits_of_the_language_is_a_query_that_the_database_takes(text, kept, parameters, database, isolated):
    """Rules 958 and 970: a filter of 1000 characters with the most terms that one can hold, and one of a single
    condition with hundreds of values, is a query that the database takes, of up to a thousand parameters, and
    keeps what the walk keeps."""
    fc.seed(isolated)
    cat = issues.catalog(state.read())
    tree = issues.issue_filter(text)

    assert len(text) == filters.LENGTH
    assert len(fq.query(tree)[1]) == parameters
    assert differing(cat, database, tree, wanted=kept) == {}


def test_the_query_keeps_what_the_walk_keeps_of_a_world_that_the_cases_lack(isolated):
    """Rules 966 and 970: over a world of the test's own, the query keeps what the walk keeps of what the world of
    the cases lacks. An issue with two parents is on the board of each, and one on a board itself and under a
    parent on both; two issues that name each other among their children end the recursive query and are each on
    the board that holds one of them; each of two reviews and of two pull requests names its issue; a milestone is
    compared with no regard to case; a label, a milestone, a twin, a pull request and a review that start with an
    id and a hyphen are compared whole and never by that id; an issue of a product that is none, whose name starts
    with no id, is kept by the negation of another product; a letter that folds to two is found by both; a
    percent sign and an underscore in a word are those characters and stand for no other; and a child and a blocker
    whose names start with no id are compared whole, while the comparison with their id, which is NULL and stands
    in an EXISTS with no guard, takes no row and loses no issue under a negation. No condition of them is unknown
    of an issue."""
    seed_other(isolated)
    cat = issues.catalog(state.read())
    with closing(fq.load(OTHER_WORLD)) as db:
        trees = {text: issues.issue_filter(text) for text, _ in BEYOND}
        differ = {text: found for text, kept in BEYOND if (found := differing(cat, db, trees[text], wanted=kept))}
        unsure = {filters.written(one): found for tree in trees.values() for one in filters.conditions(tree) if (found := unknown(db, one))}
        no_id = rows(db, "SELECT product_f, product_id FROM issues WHERE name = ?", LOST)
        bare = rows(db, "SELECT kind, target_f, target_id FROM relations WHERE issue = ? ORDER BY kind", BARE)

    assert differ == {}
    assert unsure == {}
    assert no_id == [("nowhere", None)]
    assert bare == [("blocked-by", MISSING, None), ("child", GONE, None)]
    assert [(problem.name, problem.words) for problem in cat.problems] == [
        (LOST, "product names nowhere, which is no product"),
        (BARE, "children names gone, which is no issue"),
        (BARE, "blocked-by names missing, which is no issue"),
    ]
    assert issues.matching(cat, And(())) == EVERY_OTHER


# The documents.


def test_the_page_says_what_the_translation_proves_and_what_it_does_not():
    """Rule 970: the page has a part on a filter as a query, after the part on the cases: it names this test and
    the module of its translation, says that SQLite stands for a database and that CoDuck has no backend that keeps
    issues in one, names the five tables, and says what the query must keep of the walk, that a condition is never
    unknown and that the database folds nothing; and it says what the test does not prove, with what another
    database must do to answer alike: compare texts by their characters, hold a time in 64 bits, and have the
    function that searches a word, which it names."""
    page = PAGE.read_text(encoding="utf-8")
    found = sections(page)
    part = " ".join(found.get(PART, "").split())

    assert list(found)[-2:] == ["The cases", PART]
    assert "`tests/oracle/test_filter_queries.py`" in part and "`tests/filterqueries.py`" in part
    assert "SQLite stands for a database" in part and "no backend" in part
    assert [table for table in TABLES if f"`{table}`" not in part] == []
    assert "never unknown" in part and "`IS NOT NULL`" in part and "folds nothing" in part
    assert "What the test does not prove" in part
    assert "by their characters" in part and "64 bits" in part and "`BIGINT`" in part and "`instr`" in part and "`strpos`" in part


def test_the_shapes_of_the_test_name_every_attribute_and_operator():
    """Rule 970: the forms of SQL that this test pins hold a condition on every attribute of the table of an
    issue and on the text, with every operator of the language, and an and, an or and a not."""
    trees = [issues.issue_filter(text) for text, _, _ in SHAPES]
    conditions = [one for tree in trees for one in filters.conditions(tree)]

    assert {one.attribute for one in conditions} == {*KNOWN, filters.TEXT}
    assert {one.op for one in conditions} == set(filters.OPERATORS)
    assert {type(tree) for tree in trees} == {And, Or, Not, Condition}
