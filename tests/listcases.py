"""The table of the list bar on Issues: the issues a to h of two products, and what each address of the Issues page
shows of them: the counts of its states, its rows by group, and the counts or the words of its Labels menu."""

from __future__ import annotations

from dataclasses import dataclass, field

import statefixtures as sf

P1 = "1-coduck"
P2 = "2-coduck"
PROJECT = "1-p"
A = "1-fold-a-group-of-the-list"
B = "2-count-the-labels-in-the-menu"
C = "3-draw-the-page-bar"
D = "4-keep-a-database-of-labels"
E = "5-report-from-the-page"
F_ = "6-plan-the-list-bar"
G = "7-a-part-of-the-plan"
H = "8-pause-the-label-work"
TITLES = {
    A: "Fold a group of the list",
    B: "Count the labels in the menu",
    C: "Draw the page bar",
    D: "Keep a database of labels",
    E: "Report from the page",
    F_: "Plan the list bar",
    G: "A part of the plan",
    H: "Pause the label work",
}
# The products and the project; the issues are written after them, each in its own commit an hour after the one
# before, in the order of ISSUE_FILES.
FILES = {
    f"products/{P1}.md": sf.product("CoDuck", labels=["core", "page"]),
    f"products/{P2}.md": sf.product("CoDuck's server", labels=["page"]),
    f"projects/{PROJECT}.md": sf.project("P", issues=[F_]),
}
ISSUE_FILES = {
    A: sf.issue(TITLES[A], state="todo", labels=["core"], children=[H]),
    B: sf.issue(TITLES[B], state="in progress", labels=["core", "p1"]),
    C: sf.issue(TITLES[C], product=P2, state="complete", labels=["page"]),
    D: sf.issue(TITLES[D], product=P2, state="cancelled"),
    E: sf.issue(TITLES[E], state="inbox", labels=["core"]),
    F_: sf.issue(TITLES[F_], state="todo", children=[G]),
    G: sf.issue(TITLES[G], state="todo"),
    H: sf.issue(TITLES[H], state="paused", labels=["p1"]),
}

OPEN_GROUPS = ("in progress", "todo", "paused", "proposed")
CLOSED_GROUPS = ("complete", "cancelled")
NO_MATCH = "No issue outside a project matches the filters."


@dataclass(frozen=True)
class Case:
    """An address of the Issues page and what it shows: the counts of Open and Closed, the rows by group in their
    order, or the words in place of rows; the counts of the Labels menu's choices; and the words of the Labels
    button."""

    query: str
    open: int
    closed: int
    groups: list[tuple[str, list[str]]] = field(default_factory=list)
    empty: str | None = None
    labels: dict[str, int] | None = None
    labels_button: str = "Labels"


ISSUES = [
    Case("", 3, 2, [("in progress", [B]), ("todo", [A]), ("paused", [H])], labels={"core": 2, "p1": 2}),
    Case("?state=closed", 3, 2, [("complete", [C]), ("cancelled", [D])], labels={"page": 1}),
    Case("?label=core", 2, 0, [("in progress", [B]), ("todo", [A])], labels_button="core"),
    Case("?label=core&label=p1", 1, 0, [("in progress", [B])], labels_button="Labels 2"),
    Case(f"?product={P2}", 0, 2, empty=NO_MATCH),
    Case("?q=label", 2, 1, [("in progress", [B]), ("paused", [H])]),
    Case("?q=label+menu", 1, 0, [("in progress", [B])]),
    Case("?q=8+pause", 1, 0, [("paused", [H])]),
    Case("?state=closed&q=label", 2, 1, [("cancelled", [D])]),
]


def seed(isolated) -> str:
    """Seeds the table's state: the products and the project, then each issue in its own commit. Answers main."""
    commit = sf.seed(isolated, FILES)
    path = sf.state_path(isolated)
    for n, (name, text) in enumerate(ISSUE_FILES.items(), start=1):
        commit = sf.hand_commit(path, {f"issues/{name}.md": text}, message=f"Write issue {name}\n", when=sf.T0 + n * 3600)
    return commit
