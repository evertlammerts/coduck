"""Rule 970: a filter of issues as one query on a database, for `tests/oracle/test_filter_queries.py`. CoDuck keeps
issues in files and answers a filter by a walk; this module is what a backend that keeps them in tables would need
of the language, and no code of the package: the tables of an issue (`SCHEMA`), `load`, which fills them from a
world in the form of the world of the file of cases, and `query`, which makes of a checked tree the text of one
SELECT and its parameters. `kept` runs it and `truth` says what its condition is of each issue. SQLite, through
`sqlite3` of the standard library, stands for the database.

The translation keeps three rules of the walk that SQL does not keep by itself. A condition is 1 or 0 of an issue
and never NULL, so that NOT of it is the other: a comparison of a column of the row of the issue that can be NULL
is guarded by IS NOT NULL, and several values are an EXISTS over their rows, which is never NULL, so that a
comparison inside it needs no guard: a row of which it is NULL is not taken. No value stands in the text of a
query: each is a parameter, the kind of a relation and the open states among them. And the database folds nothing
and reads no id out of a name: beside each value that is compared stands the value folded by `filters.folded`, and
beside each name of a thing the id that it starts with, both written by the loader."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import filtercases as fc
from coduck import filters, issues

# The tables of an issue. A column named _f holds the value of the column before it as filters.folded gives it, and
# a column named id or _id the id that the folded name beside it starts with, NULL where it starts with none.
# created_at and updated_at are seconds since the epoch, NULL for an issue without them, and BIGINT, since an
# INTEGER, 64 bits in SQLite, is 32 in PostgreSQL and in DuckDB, too few for a day after 2038. A relation names its
# target as the header of its issue does, whether an issue of that name is there or not; its kind is child,
# blocked-by, review or pull-request, and only a child and a blocker, which name issues, have an id.
SCHEMA = """
CREATE TABLE issues (
    name TEXT PRIMARY KEY, name_f TEXT NOT NULL, id TEXT NOT NULL,
    title TEXT NOT NULL, title_f TEXT NOT NULL,
    state TEXT NOT NULL,
    product TEXT NOT NULL, product_f TEXT NOT NULL, product_id TEXT,
    milestone TEXT, milestone_f TEXT,
    twin TEXT, twin_f TEXT,
    author TEXT, author_f TEXT,
    created_at BIGINT, updated_at BIGINT
);
CREATE TABLE labels (issue TEXT NOT NULL, label TEXT NOT NULL, label_f TEXT NOT NULL);
CREATE TABLE assignees (issue TEXT NOT NULL, assignee TEXT NOT NULL, assignee_f TEXT NOT NULL);
CREATE TABLE relations (kind TEXT NOT NULL, issue TEXT NOT NULL, target TEXT NOT NULL, target_f TEXT NOT NULL, target_id TEXT);
CREATE TABLE boards (project TEXT NOT NULL, project_f TEXT NOT NULL, project_id TEXT NOT NULL, issue TEXT NOT NULL);
"""
CHILD, BLOCKER, REVIEW, PULL_REQUEST = "child", "blocked-by", "review", "pull-request"
# The lists of the header of an issue that are relations, each with its kind, and the kinds that name issues.
RELATIONS = {"children": CHILD, "blocked-by": BLOCKER, "reviews": REVIEW, "pull-requests": PULL_REQUEST}
THINGS = (CHILD, BLOCKER)
# A query that runs longer than this many steps of SQLite is stopped, so that a closure that never ends fails.
# SQLite counts the steps of a statement over all its runs, so the loader keeps no statement to run again.
STEPS = 5_000_000


def marks(values: Iterable[object]) -> str:
    """One mark of a parameter for each value, with commas between."""
    return ", ".join("?" for _ in values)


def folded(value: str | None) -> str | None:
    return None if value is None else filters.folded(value)


def id_in(name: str) -> str | None:
    """The id that the folded name of a thing starts with, as the walk reads it; None where it starts with none."""
    return filters.id_of(filters.folded(name))


def load(world: dict) -> sqlite3.Connection:
    """A database in memory with the tables of SCHEMA, filled from a world in the form of the world of the file
    of cases and from nothing else: its issues, each with the lists of its header as rows, and the board of each
    project as the project names it. Nothing is derived: who is a parent, what an issue blocks, which boards hold
    an issue through its parents and whether it is open or blocked are for a query to say."""
    db = sqlite3.connect(":memory:", cached_statements=0)
    db.set_progress_handler(lambda: 1, STEPS)
    db.executescript(SCHEMA)
    for one in world["issues"]:
        name, product = one["name"], one["product"]
        values = [pair for key in ("milestone", "twin", "author") for pair in (one.get(key), folded(one.get(key)))]
        times = [fc.seconds(one[key]) if key in one else None for key in ("created", "updated")]
        db.execute(f"INSERT INTO issues VALUES ({marks(range(17))})", (name, folded(name), id_in(name), one["title"], folded(one["title"]), one["state"], product, folded(product), id_in(product), *values, *times))
        db.executemany("INSERT INTO labels VALUES (?, ?, ?)", [(name, label, folded(label)) for label in one.get("labels", [])])
        db.executemany("INSERT INTO assignees VALUES (?, ?, ?)", [(name, assignee, folded(assignee)) for assignee in one.get("assignees", [])])
        for key, kind in RELATIONS.items():
            db.executemany("INSERT INTO relations VALUES (?, ?, ?, ?, ?)", [(kind, name, target, folded(target), id_in(target) if kind in THINGS else None) for target in one.get(key, [])])
    for project in world["projects"]:
        name = project["name"]
        db.executemany("INSERT INTO boards VALUES (?, ?, ?, ?)", [(name, folded(name), id_in(name), issue) for issue in project["issues"]])
    return db


# A condition of a query, as SQL that is 1 or 0 of the issue i and never NULL, with its parameters in their order.
type Sql = tuple[str, Sequence[str | int]]


@dataclass(frozen=True)
class Place:
    """Where the schema holds the values of one attribute of the issue i: the column of the folded value; for a
    thing, the column of the id beside it; and, for values that are rows of a table, those rows as what stands
    after FROM, with the parameters they take. A place without rows is a column of the row of the issue."""

    value: str
    id: str | None = None
    rows: str | None = None
    given: tuple[str, ...] = ()


# The relations of the issue i, the relations that name i with the issue that holds each, and the boards that hold
# i or an issue that i is a part of.
NAMED = "relations k WHERE k.kind = ? AND k.issue = i.name"
NAMING = "relations k JOIN issues n ON n.name = k.issue WHERE k.kind = ? AND k.target = i.name"
ON_A_BOARD = "above a JOIN boards b ON b.issue = a.ancestor WHERE a.issue = i.name"
# Each issue with itself and with every issue that it is a part of, a part of a part among them: the one recursive
# query, which stands at the head of a query that names a project. UNION keeps a row once, which ends the closure
# where issues name each other among their children.
PROJECT = "project"
ABOVE = "WITH RECURSIVE above(issue, ancestor) AS (SELECT name, name FROM issues UNION SELECT a.issue, k.issue FROM above a JOIN relations k ON k.kind = ? AND k.target = a.ancestor) "
PLACES = {
    "state": Place("i.state"),
    "product": Place("i.product_f", "i.product_id"),
    PROJECT: Place("b.project_f", "b.project_id", ON_A_BOARD),
    "label": Place("l.label_f", rows="labels l WHERE l.issue = i.name"),
    "assignee": Place("s.assignee_f", rows="assignees s WHERE s.issue = i.name"),
    "milestone": Place("i.milestone_f"),
    "twin": Place("i.twin_f"),
    "author": Place("i.author_f"),
    "parent": Place("n.name_f", "n.id", NAMING, (CHILD,)),
    "child": Place("k.target_f", "k.target_id", NAMED, (CHILD,)),
    "blocked-by": Place("k.target_f", "k.target_id", NAMED, (BLOCKER,)),
    "blocks": Place("n.name_f", "n.id", NAMING, (BLOCKER,)),
    "review": Place("k.target_f", rows=NAMED, given=(REVIEW,)),
    "pull-request": Place("k.target_f", rows=NAMED, given=(PULL_REQUEST,)),
}
# The columns of the times that a day is compared with.
TIMES = {"created": "i.created_at", "updated": "i.updated_at"}
# The words of is:, each a condition of its own: open and closed by the state, and blocked while a relation of the
# issue names a blocker that is an issue in an open state.
IS = "is"
OPEN = marks(issues.OPEN)
PROPERTIES: dict[str, Sql] = {
    "open": (f"i.state IN ({OPEN})", issues.OPEN),
    "closed": (f"i.state NOT IN ({OPEN})", issues.OPEN),
    "blocked": (f"EXISTS (SELECT 1 FROM relations k JOIN issues b ON b.name = k.target WHERE k.kind = ? AND k.issue = i.name AND b.state IN ({OPEN}))", (BLOCKER, *issues.OPEN)),
}


def joined(parts: Sequence[Sql], word: str) -> Sql:
    """Conditions joined by AND or OR, in parentheses; one alone is itself."""
    text = parts[0][0] if len(parts) == 1 else "(" + f" {word} ".join(sql for sql, _ in parts) + ")"
    return text, [one for _, given in parts for one in given]


def among(column: str, wanted: list[str], nullable: bool) -> Sql:
    """Whether the column holds one of the values; where the column can be NULL, guarded, so that it is 0 there
    and not NULL."""
    test = f"{column} IN ({marks(wanted)})"
    return (f"({column} IS NOT NULL AND {test})" if nullable else test), wanted


def on_a_day(column: str, op: str, start: int) -> Sql:
    """A time compared with the day that starts at `start`, as the walk compares them: a day alone runs from its
    start to before the start of the next, and before and after are before its start and from its end on."""
    end = start + filters.SECONDS_OF_A_DAY
    if op == filters.EQUALS:
        return f"({column} >= ? AND {column} < ?)", [start, end]
    sign, edge = {">=": (">=", start), ">": (">=", end), "<": ("<", start), "<=": ("<", end)}[op]
    return f"{column} {sign} ?", [edge]


def condition(one: filters.Condition) -> Sql:
    """One condition of a checked tree of a filter of issues as SQL."""
    wanted = [filters.folded(value) for value in one.values]
    if one.op == filters.HOLDS:
        return "(instr(i.name_f, ?) > 0 OR instr(i.title_f, ?) > 0)", wanted * 2
    if one.attribute == IS:
        return joined([PROPERTIES[word] for word in wanted], "OR")
    if one.attribute in TIMES:
        column = TIMES[one.attribute]
        if one.op == filters.HAS:
            return f"{column} IS NOT NULL", []
        starts = [start for value in one.values if (start := filters.day_start(value)) is not None]
        text, given = joined([on_a_day(column, one.op, start) for start in starts], "OR")
        return f"({column} IS NOT NULL AND {text})", given
    place = PLACES[one.attribute]
    known = issues.ISSUE_ATTRIBUTES.of(one.attribute)
    if place.rows is None:
        if one.op == filters.HAS:
            return f"{place.value} IS NOT NULL", []
        return joined([among(place.value, wanted, known is not None and known.empty), *([among(place.id, wanted, True)] if place.id else [])], "OR")
    if one.op == filters.HAS:
        return f"EXISTS (SELECT 1 FROM {place.rows})", place.given
    text, given = joined([among(column, wanted, False) for column in (place.value, place.id) if column], "OR")
    return f"EXISTS (SELECT 1 FROM {place.rows} AND {text})", (*place.given, *given)


def where(tree: filters.Node) -> Sql:
    """A tree that is not the empty filter as the condition of a query: AND, OR and NOT as they are, which is
    right since each condition under them is 1 or 0."""
    if isinstance(tree, filters.Condition):
        return condition(tree)
    if isinstance(tree, filters.Not):
        text, given = where(tree.node)
        return f"NOT ({text})", given
    return joined([where(node) for node in tree.nodes], "AND" if isinstance(tree, filters.And) else "OR")


def head(tree: filters.Node) -> Sql:
    """What stands before SELECT: the recursive query over the parents, for a tree that names a project."""
    return (ABOVE, [CHILD]) if any(one.attribute == PROJECT for one in filters.conditions(tree)) else ("", [])


def query(tree: filters.Node) -> tuple[str, list[str | int]]:
    """Rule 970: the one query that answers a checked tree of a filter of issues, and its parameters: the names of
    the issues that the filter keeps, in no order. The empty filter has no WHERE."""
    start, first = head(tree)
    if tree == filters.And(()):
        return f"{start}SELECT i.name FROM issues i", [*first]
    text, given = where(tree)
    return f"{start}SELECT i.name FROM issues i WHERE {text}", [*first, *given]


def truth(tree: filters.Node) -> tuple[str, list[str | int]]:
    """The query that says of each issue what the condition of a tree is of it: 1, 0, or NULL where the
    translation left it unknown, which it never may."""
    start, first = head(tree)
    text, given = where(tree)
    return f"{start}SELECT i.name, {text} FROM issues i", [*first, *given]


def kept(db: sqlite3.Connection, tree: filters.Node) -> list[str]:
    """The names of the issues of the database that a checked tree keeps, by its query, in the order of names."""
    return sorted((name for (name,) in db.execute(*query(tree))), key=issues.order)
