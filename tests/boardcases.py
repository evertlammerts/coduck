"""The table of a project's board: the project P and what each filter of its board shows, in the layout In order
and in the layout By state.

P names A (todo), B (proposed, blocked by A), C (in progress) with the children C1 (complete) and C2 (todo), D
(cancelled) and X, which leads nowhere; L (todo) is a child of C2, and the children of L name C2, a loop. A and C2
carry the label l1.

In order, a row that does not match the filters shows dimmed when a row under it matches. What stands in the place
of an issue, a name that leads nowhere or the mark where a loop closes, shows under a row that shows and through
every choice of states, never by itself making its parent show, and drops out when only blocked or a label is
asked. By state, each issue that P names itself is a card in the column of its state, the closed states share one
column with a part for each, and a name that leads nowhere stands in a strip above the columns."""

from __future__ import annotations

from dataclasses import dataclass, field

import statefixtures as sf

PRODUCT = "1-coduck"
P = "1-the-board"
A = "1-a"
B = "2-b"
C = "3-c"
C1 = "4-c1"
C2 = "5-c2"
D = "6-d"
L = "7-l"
X = "99-x"
TITLES = {A: "Issue A", B: "Issue B", C: "Issue C", C1: "Issue C1", C2: "Issue C2", D: "Issue D", L: "Issue L"}
# The fields of each issue's header, in the order its file holds them.
FIELDS: dict[str, dict] = {
    A: {"state": "todo", "labels": ["l1"]},
    B: {"state": "proposed", "blocked_by": [A]},
    C: {"state": "in progress", "children": [C1, C2]},
    C1: {"state": "complete"},
    C2: {"state": "todo", "labels": ["l1"], "children": [L]},
    D: {"state": "cancelled"},
    L: {"state": "todo", "children": [C2]},
}
BRIEF = "The brief of the board."
FILES = {
    f"products/{PRODUCT}.md": sf.product("CoDuck", labels=["l1"]),
    f"projects/{P}.md": sf.project("The board", issues=[A, B, C, D, X], text=BRIEF),
} | {f"issues/{name}.md": sf.issue(title, **FIELDS[name]) for name, title in TITLES.items()}


def issue_file(name: str, **changed) -> dict[str, str]:
    """The path and the text of an issue of P whose fields given by keyword were changed in place, an empty list taking
    a field away; every other field as FILES holds it."""
    return {f"issues/{name}.md": sf.issue(TITLES[name], **(FIELDS[name] | changed))}


def project_file(issues: list[str]) -> dict[str, str]:
    """The path and the text of P naming these issues, in this order."""
    return {f"projects/{P}.md": sf.project("The board", issues=issues, text=BRIEF)}


OPEN_COLUMNS = ["inbox", "proposed", "todo", "in progress", "paused"]
NO_STATE = "No state is chosen, so the board has no column. Choose Open, All or a state under State."
NO_MATCH = "No issue on the board matches the filters."


@dataclass(frozen=True)
class Row:
    """A row of In order: the name it shows, its depth, and what it is: an issue that matches, a dimmed one, the mark
    where a loop closes, or a name that leads nowhere."""

    name: str
    depth: int = 0
    kind: str = "match"


@dataclass(frozen=True)
class Case:
    """A filter of the board, as its address gives it, and what it shows: the rows of In order, or the words in
    their place; the columns of By state, each with its top-level cards in order, the closed column as the parts it
    holds; whether X stands in the strip, None where the case leaves it open; the counts of Open, All and Only
    blocked, each through the other filters; and the state the bar has chosen, open, all, or None for neither."""

    query: str
    rows: list[Row] = field(default_factory=list)
    words: str | None = None
    columns: list[tuple[str, list[str]]] = field(default_factory=list)
    closed: list[tuple[str, list[str]]] = field(default_factory=list)
    strip: bool | None = True
    state_words: str | None = None
    counts: tuple[int, int, int] = (5, 7, 1)
    chosen: str | None = "open"


DEFAULT_COLUMNS = [("inbox", []), ("proposed", [B]), ("todo", [A]), ("in progress", [C]), ("paused", [])]

BOARD = [
    Case(
        "",
        rows=[Row(A), Row(B), Row(C), Row(C2, 1), Row(L, 2), Row(C2, 3, "loop"), Row(X, 0, "missing")],
        columns=DEFAULT_COLUMNS,
    ),
    Case(
        "?state=all",
        rows=[Row(A), Row(B), Row(C), Row(C1, 1), Row(C2, 1), Row(L, 2), Row(C2, 3, "loop"), Row(D), Row(X, 0, "missing")],
        columns=DEFAULT_COLUMNS,
        closed=[("complete", []), ("cancelled", [D])],
        chosen="all",
    ),
    Case(
        "?state=complete",
        rows=[Row(C, 0, "dim"), Row(C1, 1), Row(X, 0, "missing")],
        closed=[("complete", [])],
        counts=(5, 7, 0),
        chosen=None,
    ),
    Case("?state=none", words=NO_STATE, state_words=NO_STATE, strip=None, counts=(5, 7, 0), chosen=None),
    Case("?blocked=1", rows=[Row(B)], columns=[("inbox", []), ("proposed", [B]), ("todo", []), ("in progress", []), ("paused", [])], strip=False, counts=(1, 1, 1)),
    Case("?label=l1", rows=[Row(A), Row(C, 0, "dim"), Row(C2, 1)], columns=[("inbox", []), ("proposed", []), ("todo", [A]), ("in progress", []), ("paused", [])], strip=False, counts=(2, 2, 0)),
]


def seed(isolated) -> str:
    """Seeds P and its issues in one commit; answers it."""
    return sf.seed(isolated, FILES)
