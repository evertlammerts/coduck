"""The table of the list pattern on Issues: the issues a to h of two products, and what each address of the Issues page
shows of them: the counts of its states, the rows of Everything else in their one order, or the words of an empty
section, and the counts of its Labels facet."""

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

# The words of an empty section, rule 185.
NO_MATCH = "No other issue is kept by the filters."
NO_STAR = "No starred issue is kept by the filters. A star on a row, or s on the row under the cursor, puts it here."


@dataclass(frozen=True)
class Case:
    """An address of the Issues page and what it shows with no star set: the counts of Open and Closed, the rows of
    Everything else in their order, latest activity first, or the words in place of rows; the values of the Labels
    facet with the count of the rows each would keep through every other filter; and how many values are chosen, the
    number on Filters when the panel is folded."""

    query: str
    open: int
    closed: int
    rows: list[str] = field(default_factory=list)
    empty: str | None = None
    labels: dict[str, int] | None = None
    chosen: int = 0


# Issues lists every readable issue outside the inbox, those of projects too: F_ on the board of P, G through F_, and
# H, whose parent A stands on no board, in no project. The issues were written an hour apart, so their latest activity
# is the order of ISSUE_FILES, newest last.
ISSUES = [
    Case("", 5, 2, [H, G, F_, B, A], labels={"core": 2, "p1": 2}),
    Case("?state=closed", 5, 2, [D, C], labels={"page": 1}),
    Case("?state=all", 5, 2, [H, G, F_, D, C, B, A], labels={"core": 2, "p1": 2, "page": 1}),
    Case("?label=core", 2, 0, [B, A], chosen=1),
    Case("?label=core&label=p1", 1, 0, [B], chosen=2),
    Case(f"?product={P2}", 0, 2, empty=NO_MATCH, chosen=1),
    Case(f"?project={PROJECT}", 2, 0, [G, F_], chosen=1),
    Case("?project=none", 3, 2, [H, B, A], labels={"core": 2, "p1": 2}, chosen=1),
    Case("?q=label", 2, 1, [H, B]),
    Case("?q=label+menu", 1, 0, [B]),
    Case("?q=8+pause", 1, 0, [H]),
    Case("?state=closed&q=label", 2, 1, [D]),
]


def seed(isolated) -> str:
    """Seeds the table's state: the products and the project, then each issue in its own commit. Answers main."""
    commit = sf.seed(isolated, FILES)
    path = sf.state_path(isolated)
    for n, (name, text) in enumerate(ISSUE_FILES.items(), start=1):
        commit = sf.hand_commit(path, {f"issues/{name}.md": text}, message=f"Write issue {name}\n", when=sf.T0 + n * 3600)
    return commit
