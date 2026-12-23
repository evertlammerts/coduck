"""Table D4, selection and the actions on many rows: on Issues, the inbox and a project's board, the select box of
each row and the one of every row the filters show, a run checked with Shift, x, the bar that shows the action menus
while a row is checked and the filters again when none is, each pick as one commit of one change per row made over
what the page shows, its Undo, and what a refusal, a failed write, a double click, a redraw and more than 500 rows
do; through the page's data-cd hooks."""

import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

import boardcases as bc
import listcases as lc
import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

FILE = {issue.name: issue.file for issue in pf.ISSUES}
CASE, TOAST, GONE, README, COG, SEARCH, PIN, FEED = pf.INBOX_NEWEST
FOLD = "12-fold-the-feed-sections"
PINS = "2-pins-on-the-box"
WATCH = "/api/state/watch"
ISSUES = "/issues"
INBOX = "/inbox?group=off"
BOARD = f"/projects/{bc.P}"
# The open rows of Issues in the table of listcases, in the order the page shows them, and the three of them with
# labels, in that order.
SHOWN = [lc.H, lc.G, lc.F_, lc.B, lc.A]
LABELLED = [lc.H, lc.B, lc.A]
LIST_FIELDS: dict[str, dict] = {
    lc.A: {"state": "todo", "labels": ["core"], "children": [lc.H]},
    lc.B: {"state": "in progress", "labels": ["core", "p1"]},
    lc.H: {"state": "paused", "labels": ["p1"]},
}


def listed(name: str, **changed) -> dict[str, str]:
    """The path and the text of an issue of the table of Issues whose fields given by keyword were changed in place,
    an empty list taking a field away."""
    return {f"issues/{name}.md": sf.issue(lc.TITLES[name], **(LIST_FIELDS[name] | changed))}


def triaged(name: str, state: str) -> dict[str, str]:
    """The path and the text of an issue of the inbox of the example state given another state."""
    return {f"issues/{name}.md": FILE[name].replace("state: inbox\n", f"state: {state}\n")}


def seeded(isolated, which: str) -> Path:
    """Seeds the state of the table of Issues (list), the board of boardcases (board) or the example state
    (example); answers where it is."""
    if which == "list":
        lc.seed(isolated)
    elif which == "board":
        bc.seed(isolated)
    else:
        pf.seed_history(isolated, pf.example_commits())
    return sf.state_path(isolated)


def by_hand(path: Path, files: dict[str, str]) -> str:
    """A commit on main by another writer, made now."""
    return sf.hand_commit(path, files, when=None)


def state_of(name: str, value: str, over: str) -> dict:
    return sf.set_change("issue", name, "state", value, over=over)


def label_in(name: str, label: str) -> dict:
    return sf.add_change("issue", name, "labels", [label])


def label_out(name: str, label: str) -> dict:
    return sf.remove_change("issue", name, "labels", [label])


def over(change: dict, items: list[str]) -> dict:
    """A change of a list made over the list as given, in order: an Undo is made over what the change it undoes
    left."""
    return change | {"over": items}


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


def changes_posted(method: str, url: str) -> bool:
    return method == "POST" and urlsplit(url).path == "/api/changes"


TOLD = "(el) => { window.toldSince = []; new MutationObserver(() => window.toldSince.push(el.textContent.trim())).observe(el, {childList: true, subtree: true, characterData: true}); }"


def toasts_from_now(page) -> None:
    """Keeps in the page the words of every toast shown from now on, which told answers."""
    pf.toast(page).evaluate(TOLD)


def told(page) -> list[str]:
    return page.evaluate("window.toldSince")


# ==== table D4


@dataclass(frozen=True)
class Pick:
    """One pick of an action menu: the page (the state it is seeded with, its address and its bar), the rows checked,
    in the order their boxes are clicked, the action menu and the value of the choice picked, or the label typed when
    shows is None; what the choice shows before the pick, true when every checked row has it, mixed when some do,
    false when none does; the changes the page sends, in the order the rows stand on the page; and every file the one
    commit changes, as it reads after it."""

    id: str
    seed: str
    address: str
    bar: str
    checked: list[str]
    action: str
    value: str
    shows: str | None
    changes: list[dict]
    files: dict[str, str]


PICKS = [
    Pick(
        "issues-a-label-some-carry-goes-to-the-others",
        "list",
        ISSUES,
        "issues",
        LABELLED,
        "labels",
        "core",
        "mixed",
        [label_in(lc.H, "core")],
        listed(lc.H, labels=["p1", "core"]),
    ),
    Pick(
        "issues-a-label-all-carry-goes-from-all",
        "list",
        ISSUES,
        "issues",
        [lc.H, lc.B],
        "labels",
        "p1",
        "true",
        [label_out(lc.H, "p1"), label_out(lc.B, "p1")],
        listed(lc.B, labels=["core"]) | listed(lc.H, labels=[]),
    ),
    Pick(
        "issues-a-label-none-carries-goes-to-all",
        "list",
        ISSUES,
        "issues",
        [lc.A, lc.H],
        "labels",
        "page",
        "false",
        [label_in(lc.H, "page"), label_in(lc.A, "page")],
        listed(lc.A, labels=["core", "page"]) | listed(lc.H, labels=["p1", "page"]),
    ),
    Pick(
        "issues-a-new-label-goes-to-all",
        "list",
        ISSUES,
        "issues",
        [lc.B, lc.A],
        "labels",
        "flaky",
        None,
        [label_in(lc.B, "flaky"), label_in(lc.A, "flaky")],
        listed(lc.B, labels=["core", "p1", "flaky"]) | listed(lc.A, labels=["core", "flaky"]),
    ),
    Pick(
        "issues-a-state-goes-over-the-state-shown",
        "list",
        ISSUES,
        "issues",
        [lc.A, lc.H],
        "state",
        "in progress",
        "false",
        [state_of(lc.H, "in progress", "paused"), state_of(lc.A, "in progress", "todo")],
        listed(lc.A, state="in progress") | listed(lc.H, state="in progress"),
    ),
    Pick(
        "issues-a-state-some-have-goes-to-the-others",
        "list",
        ISSUES,
        "issues",
        [lc.B, lc.A],
        "state",
        "todo",
        "mixed",
        [state_of(lc.B, "todo", "in progress")],
        listed(lc.B, state="todo"),
    ),
    Pick(
        "issues-a-project-gains-them-in-the-order-shown",
        "list",
        ISSUES,
        "issues",
        [lc.A, lc.B],
        "projects",
        lc.PROJECT,
        "false",
        [sf.add_change("project", lc.PROJECT, "issues", [lc.B]), sf.add_change("project", lc.PROJECT, "issues", [lc.A])],
        {f"projects/{lc.PROJECT}.md": sf.project("P", issues=[lc.F_, lc.B, lc.A])},
    ),
    Pick(
        "inbox-a-project-that-names-some-gains-the-others",
        "example",
        INBOX,
        "inbox",
        [FEED, PIN],
        "projects",
        PINS,
        "mixed",
        [sf.add_change("project", PINS, "issues", [FEED])],
        {f"projects/{PINS}.md": pf.PROJECTS[PINS].replace("  - 36-drag-the-pins\n", f"  - 36-drag-the-pins\n  - {FEED}\n")},
    ),
    Pick(
        "inbox-a-project-that-names-all-loses-them",
        "example",
        INBOX,
        "inbox",
        [PIN],
        "projects",
        PINS,
        "true",
        [sf.remove_change("project", PINS, "issues", [PIN])],
        {f"projects/{PINS}.md": pf.PROJECTS[PINS].replace(f"  - {PIN}\n", "")},
    ),
    Pick(
        "inbox-an-issue-gains-them-as-children",
        "example",
        INBOX,
        "inbox",
        [FEED, COG],
        "issue",
        FOLD,
        "false",
        [sf.add_change("issue", FOLD, "children", [COG]), sf.add_change("issue", FOLD, "children", [FEED])],
        {f"issues/{FOLD}.md": FILE[FOLD].replace("  - 99-never-written\n", f"  - 99-never-written\n  - {COG}\n  - {FEED}\n")},
    ),
    Pick(
        "inbox-accept-sets-todo-over-inbox",
        "example",
        INBOX,
        "inbox",
        [TOAST, CASE],
        "state",
        "todo",
        "false",
        [state_of(CASE, "todo", "inbox"), state_of(TOAST, "todo", "inbox")],
        triaged(CASE, "todo") | triaged(TOAST, "todo"),
    ),
    Pick(
        "inbox-a-label-some-carry-goes-to-the-others",
        "example",
        INBOX,
        "inbox",
        [TOAST, PIN],
        "labels",
        "p1",
        "mixed",
        [label_in(TOAST, "p1")],
        {f"issues/{TOAST}.md": FILE[TOAST].replace("  - urgent\n", "  - urgent\n  - p1\n")},
    ),
    Pick(
        "board-a-label-some-carry-goes-to-the-others",
        "board",
        BOARD,
        "board",
        [bc.B, bc.A],
        "labels",
        "l1",
        "mixed",
        [label_in(bc.B, "l1")],
        bc.issue_file(bc.B, labels=["l1"]),
    ),
    Pick(
        "board-a-label-all-carry-goes-from-all",
        "board",
        BOARD,
        "board",
        [bc.C2, bc.A],
        "labels",
        "l1",
        "true",
        [label_out(bc.A, "l1"), label_out(bc.C2, "l1")],
        bc.issue_file(bc.A, labels=[]) | bc.issue_file(bc.C2, labels=[]),
    ),
    Pick(
        "board-a-state-goes-to-rows-and-children",
        "board",
        BOARD,
        "board",
        [bc.C2, bc.A],
        "state",
        "paused",
        "false",
        [state_of(bc.A, "paused", "todo"), state_of(bc.C2, "paused", "todo")],
        bc.issue_file(bc.A, state="paused") | bc.issue_file(bc.C2, state="paused"),
    ),
    Pick(
        "board-by-state-the-cards-in-the-order-of-their-columns",
        "board",
        f"{BOARD}?layout=state",
        "board",
        [bc.A, bc.B],
        "state",
        "paused",
        "false",
        [state_of(bc.B, "paused", "proposed"), state_of(bc.A, "paused", "todo")],
        bc.issue_file(bc.B, state="paused") | bc.issue_file(bc.A, state="paused"),
    ),
]


@pytest.mark.parametrize("case", PICKS, ids=lambda case: case.id)
def test_each_action_by_the_table(case, server, isolated, tab):
    path = seeded(isolated, case.seed)
    before = sf.main(path)
    files_before = sf.files_at(path)
    tab.goto(server.url(case.address))
    for name in case.checked:
        pf.click_box(tab, name)
    expect(pf.selected(tab, case.bar)).to_have_attribute("data-n", str(len(case.checked)))
    sent = pf.sent_changes(tab)
    panel = pf.open_action(tab, case.bar, case.action)

    if case.shows is None:
        panel.locator(cd("ck-find")).fill(case.value)
        expect(panel.locator(cd("ck-new"))).to_contain_text(f"Add the label {case.value}")
        panel.locator(cd("ck-new")).click()
    else:
        expect(pf.choice(panel, case.value)).to_have_attribute("aria-checked", case.shows)
        pf.choice(panel, case.value).click()

    made = pf.landed(tab, path, before)
    pf.expect_committed(tab, case.files)
    assert sent == [case.changes]
    assert sf.subjects(path, f"{before}..{sf.MAIN}") == [pf.subject(case.changes)]
    assert sf.changes(path, made) == dict.fromkeys(case.files, "M")
    assert sf.files_at(path) == files_before | case.files


# ==== checking rows


@dataclass(frozen=True)
class Run:
    """A run checked with Shift: the page, the rows from the box clicked first to the one clicked with Shift in the
    order the page shows them, and rows outside the run."""

    id: str
    seed: str
    address: str
    bar: str
    run: list[str]
    outside: list[str]


RUNS = [
    Run("issues", "list", ISSUES, "issues", SHOWN, []),
    Run("inbox", "example", INBOX, "inbox", [TOAST, GONE, README, COG], [CASE, SEARCH, PIN, FEED]),
    Run("board", "board", BOARD, "board", [bc.A, bc.B, bc.C, bc.C2], [bc.L]),
]


@pytest.mark.parametrize("case", RUNS, ids=lambda case: case.id)
def test_shift_click_range(case, server, isolated, tab):
    seeded(isolated, case.seed)
    first, second, *_ = case.run
    tab.goto(server.url(case.address))

    pf.click_box(tab, first)
    pf.click_box(tab, case.run[-1], shift=True)

    pf.expect_checked(tab, case.run, case.outside)
    expect(pf.selected(tab, case.bar)).to_have_attribute("data-n", str(len(case.run)))

    pf.click_box(tab, second)
    pf.click_box(tab, first, shift=True)

    pf.expect_checked(tab, case.run[2:], [first, second, *case.outside])
    assert urlsplit(tab.url).path == urlsplit(case.address).path
    if case.bar == "inbox":
        expect(tab.locator(cd("preview"))).to_have_attribute("data-name", CASE)


def test_select_all_takes_what_the_filters_show(server, isolated, tab):
    path = seeded(isolated, "list")
    original = sf.files_at(path)
    every = pf.select_all(tab, "issues")
    shown = pf.selected(tab, "issues")
    tab.goto(server.url(ISSUES))
    expect(every).to_be_visible()
    expect(every).not_to_be_checked()

    every.click()

    expect(shown).to_have_text("5 of 5 selected")
    expect(shown).to_have_attribute("data-total", "5")
    expect(every).to_be_checked()
    pf.expect_checked(tab, SHOWN)

    tab.locator(cd("list-search")).fill("fold")

    expect(shown).to_have_text("1 of 1 selected")
    expect(every).to_be_checked()
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    pf.choice(pf.open_action(tab, "issues", "labels"), "page").click()
    labelled = pf.landed(tab, path, before)

    tab.goto(server.url(f"{ISSUES}?label=core"))
    expect(pf.row_check(tab, lc.A)).to_be_visible()
    expect(pf.row_check(tab, lc.H)).to_have_count(0)
    every.click()

    expect(shown).to_have_text("2 of 2 selected")
    pf.choice(pf.open_action(tab, "issues", "state"), "paused").click()
    pf.landed(tab, path, labelled)

    assert sent == [[label_in(lc.A, "page")], [state_of(lc.A, "paused", "todo"), state_of(lc.B, "paused", "in progress")]]
    assert sf.files_at(path) == original | listed(lc.B, state="paused") | listed(lc.A, state="paused", labels=["core", "page"])


@dataclass(frozen=True)
class Every:
    """A page whose filters hide rows: what Select all takes, and the rows it shows that Select all leaves out."""

    id: str
    seed: str
    address: str
    bar: str
    taken: list[str]
    left: list[str]


EVERY = [
    Every("inbox-facets", "example", f"{INBOX}&label=page", "inbox", [TOAST, PIN, FEED], []),
    Every("board-a-dimmed-row-matches-no-filter", "board", f"{BOARD}?label=l1", "board", [bc.A, bc.C2], [bc.C]),
]


@pytest.mark.parametrize("case", EVERY, ids=lambda case: case.id)
def test_select_all_leaves_out_what_the_filters_hide(case, server, isolated, tab):
    seeded(isolated, case.seed)
    every = pf.select_all(tab, case.bar)
    tab.goto(server.url(case.address))
    expect(pf.row_check(tab, case.taken[0])).to_be_visible()

    every.click()

    # M counts every row that shows a box, a dimmed one too, which Select all leaves out.
    taken, boxes = len(case.taken), len(case.taken) + len(case.left)
    expect(pf.selected(tab, case.bar)).to_have_text(f"{taken} of {boxes} selected")
    expect(pf.selected(tab, case.bar)).to_have_attribute("data-total", str(boxes))
    expect(every).to_be_checked()
    pf.expect_checked(tab, case.taken, case.left)

    for name in case.left:
        pf.click_box(tab, name)

    expect(pf.selected(tab, case.bar)).to_have_text(f"{boxes} of {boxes} selected")
    pf.expect_checked(tab, [*case.taken, *case.left])


MANY = 501


def test_more_than_500_rows_are_not_acted_on_at_once(server, isolated, tab):
    names = [f"{n}-a-row-of-many" for n in range(1, MANY + 1)]
    sf.seed(isolated, {"products/1-coduck.md": sf.product("CoDuck")} | {f"issues/{name}.md": sf.issue(f"A row of many, number {n}", state="todo") for n, name in enumerate(names, start=1)})
    path = sf.state_path(isolated)
    before = sf.main(path)
    every = pf.select_all(tab, "issues")
    shown = pf.selected(tab, "issues")
    tab.goto(server.url(ISSUES))
    expect(pf.bar(tab, "issues").locator(cd("bar-state", value="open"))).to_have_attribute("data-n", str(MANY))
    # The row left out is one the first page shows, since a page shows 25 of the 501.
    first = pf.section(tab, pf.REST).locator(cd("issue-row")).first
    expect(first).to_be_visible()
    left = first.get_attribute("data-name") or ""
    sent = pf.sent_changes(tab)
    expect(every).to_be_visible()

    every.click()
    expect(shown).to_have_text(f"{MANY} of {MANY} selected")
    pf.choice(pf.open_action(tab, "issues", "state"), "paused").click()

    expect(pf.toast(tab)).to_contain_text("500")
    expect(shown).to_have_attribute("data-n", str(MANY))
    assert sf.main(path) == before

    pf.click_box(tab, left)

    expect(shown).to_have_text(f"500 of {MANY} selected")
    expect(every).to_be_checked(indeterminate=True)
    pf.choice(pf.open_action(tab, "issues", "state"), "paused").click()
    made = pf.landed(tab, path, before)

    # One batch sent in all: the pick of 501 rows sent nothing.
    assert len(sent) == 1
    assert sorted(change["name"] for change in sent[0]) == sorted(name for name in names if name != left)
    assert [change for change in sent[0] if change != state_of(change["name"], "paused", "todo")] == []
    assert len(sf.changes(path, made)) == 500
    assert sf.subjects(path, f"{before}..{sf.MAIN}")[0].endswith("; and 490 more")
    assert sf.file_at(path, f"issues/{left}.md") == sf.issue(f"A row of many, number {left.split('-', 1)[0]}", state="todo")


def test_unchecking_all_brings_the_filters_back(server, isolated, tab):
    seeded(isolated, "list")
    bar = pf.bar(tab, "issues")
    every = pf.select_all(tab, "issues")
    labels = pf.facet_value(tab, "label", "core")
    tab.goto(server.url(f"{ISSUES}?label=core&sort=created"))
    expect(labels).to_have_attribute("aria-pressed", "true")
    expect(bar.locator(cd("bar-selected"))).to_have_count(0)
    expect(bar.locator(cd("bar-action"))).to_have_count(0)

    pf.click_box(tab, lc.B)

    expect(pf.selected(tab, "issues")).to_have_text("1 of 2 selected")
    expect(every).to_be_checked(indeterminate=True)
    pf.expect_attrs(bar.locator(cd("bar-action")), "data-action", ["state", "labels", "projects"])
    for which, words in (("state", "State"), ("labels", "Labels"), ("projects", "Projects")):
        expect(pf.action(tab, "issues", which)).to_contain_text(words)
    for hook in ("bar-state", "bar-menu", "bar-toggle"):
        expect(bar.locator(cd(hook))).to_have_count(0)

    pf.click_box(tab, lc.B)

    expect(bar.locator(cd("bar-selected"))).to_have_count(0)
    expect(bar.locator(cd("bar-action"))).to_have_count(0)
    expect(every).not_to_be_checked()
    expect(bar.locator(cd("bar-state", value="open"))).to_have_attribute("aria-pressed", "true")
    expect(labels).to_have_attribute("aria-pressed", "true")
    expect(bar.locator(cd("bar-menu", menu="sort"))).to_have_text("Sort: Created")
    assert query(tab) == {"label": ["core"], "sort": ["created"]}

    pf.click_box(tab, lc.B)
    every.click()

    expect(pf.selected(tab, "issues")).to_have_text("2 of 2 selected")
    pf.expect_checked(tab, [lc.B, lc.A])

    every.click()

    pf.expect_checked(tab, [], [lc.B, lc.A])
    expect(bar.locator(cd("bar-selected"))).to_have_count(0)
    expect(labels).to_have_attribute("aria-pressed", "true")
    assert query(tab) == {"label": ["core"], "sort": ["created"]}


def test_the_inbox_shows_its_actions_in_the_head_of_the_list_while_an_issue_is_checked(server, example_state, tab):
    inbox = pf.bar(tab, "inbox")
    tab.goto(server.url(INBOX))
    pf.expect_names(tab.locator(cd("inbox-row")), pf.INBOX_NEWEST)
    expect(tab.locator(cd("list-count"))).to_contain_text("8 issues")
    expect(pf.select_all(tab, "inbox")).to_be_visible()
    expect(inbox).to_have_count(0)

    pf.click_box(tab, PIN)

    expect(pf.selected(tab, "inbox")).to_have_text("1 of 8 selected")
    pf.expect_attrs(inbox.locator(cd("bar-action")), "data-action", ["state", "labels", "projects", "issue"])
    expect(pf.action(tab, "inbox", "issue")).to_contain_text("Add to an issue")
    for hook in ("list-count", "group-by", "sort-by"):
        expect(tab.locator(cd(hook))).to_have_count(0)
    expect(tab.locator(cd("preview"))).to_have_attribute("data-name", CASE)
    states = pf.open_action(tab, "inbox", "state")
    pf.expect_attrs(states.locator(cd("ck-choice")), "data-value", ["todo", "cancelled"])
    expect(pf.choice(states, "todo")).to_contain_text("Accept")
    expect(pf.choice(states, "cancelled")).to_contain_text("Cancel")
    tab.keyboard.press("Escape")
    expect(states).to_have_count(0)

    pf.click_box(tab, PIN)

    expect(inbox).to_have_count(0)
    expect(tab.locator(cd("list-count"))).to_contain_text("8 issues")
    expect(tab.locator(cd("group-by"))).to_have_count(2)
    expect(tab.locator(cd("sort-by"))).to_have_count(2)


def test_x_selects(server, isolated, tab):
    seeded(isolated, "list")
    tab.goto(server.url(ISSUES))
    expect(pf.row_check(tab, lc.H)).to_be_visible()

    tab.keyboard.press("j")
    tab.keyboard.press("x")

    expect(tab.locator(cd("issue-row", name=lc.H))).to_have_attribute("aria-current", "true")
    pf.expect_checked(tab, [lc.H], SHOWN[1:])
    expect(pf.selected(tab, "issues")).to_have_text("1 of 5 selected")

    tab.keyboard.press("j")
    tab.keyboard.press("x")

    pf.expect_checked(tab, [lc.H, lc.G], SHOWN[2:])

    tab.keyboard.press("x")

    pf.expect_checked(tab, [lc.H], SHOWN[1:])

    tab.keyboard.press("k")
    for _ in range(4):
        tab.keyboard.down("x")
    tab.keyboard.up("x")

    pf.expect_checked(tab, [], SHOWN)
    expect(pf.bar(tab, "issues").locator(cd("bar-state", value="open"))).to_be_visible()

    tab.keyboard.press("?")

    page_keys = pf.dialog(tab, "shortcuts").locator(cd("shortcut-section", page="issues"))
    expect(page_keys.locator(cd("shortcut", keys="x"))).to_contain_text("select the row")


# ==== Undo


def test_undo_reverts_the_commit(server, isolated, tab):
    path = seeded(isolated, "list")
    original = sf.files_at(path)
    undo = pf.toast(tab).locator(cd("toast-undo"))
    tab.goto(server.url(ISSUES))
    for name in LABELLED:
        pf.click_box(tab, name)
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    pf.choice(pf.open_action(tab, "issues", "labels"), "page").click()
    given = pf.landed(tab, path, before)
    pf.expect_committed(tab, [f"issues/{name}.md" for name in LABELLED])
    undo.click()
    undone = pf.landed(tab, path, given)

    forward = [label_in(name, "page") for name in LABELLED]
    inverse = [over(label_out(lc.A, "page"), ["core", "page"]), over(label_out(lc.B, "page"), ["core", "p1", "page"]), over(label_out(lc.H, "page"), ["p1", "page"])]
    assert sent == [forward, inverse]
    assert sf.subjects(path, f"{before}..{sf.MAIN}") == [pf.subject(inverse), pf.subject(forward)]
    assert sf.files_at(path) == original
    expect(pf.toast(tab)).to_contain_text("3 files")

    tab.reload()
    pf.click_box(tab, lc.A)
    pf.click_box(tab, lc.H)
    pf.choice(pf.open_action(tab, "issues", "state"), "in progress").click()
    moved = pf.landed(tab, path, undone)
    pf.expect_committed(tab, [f"issues/{lc.A}.md", f"issues/{lc.H}.md"])
    undo.click()
    pf.landed(tab, path, moved)

    assert sent[2:] == [
        [state_of(lc.A, "in progress", "todo"), state_of(lc.H, "in progress", "paused")],
        [state_of(lc.H, "paused", "in progress"), state_of(lc.A, "todo", "in progress")],
    ]
    assert sf.files_at(path) == original
    expect(tab.locator(cd("issue-row", name=lc.A))).to_have_attribute("data-state", "todo")


def test_undo_after_another_change_writes_nothing_and_says_who(server, isolated, tab):
    path = seeded(isolated, "list")
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.A)
    pf.click_box(tab, lc.H)
    before = sf.main(path)
    pf.choice(pf.open_action(tab, "issues", "state"), "in progress").click()
    pf.landed(tab, path, before)
    pf.expect_committed(tab, [f"issues/{lc.A}.md", f"issues/{lc.H}.md"])
    undo = pf.toast(tab).locator(cd("toast-undo"))
    # The toast stays while the pointer is on it, through the wait for a poll that follows.
    undo.hover()
    polls = pf.hold(tab, lambda method, url: method == "GET" and WATCH in url, count=1_000)
    pf.until(lambda: tab.evaluate("true") and polls.seen >= 1, what="a poll held, so that the page hears of no later commit")
    theirs = by_hand(path, listed(lc.H, state="todo"))
    sent = pf.sent_changes(tab)

    undo.click()

    pf.until(lambda: tab.evaluate("true") and len(sent) == 1, what="the undo sent")
    assert sent == [[state_of(lc.A, "todo", "in progress"), state_of(lc.H, "paused", "in progress")]]
    expect(pf.toast(tab)).to_contain_text(f"issues/{lc.H}.md")
    expect(pf.toast(tab)).to_contain_text(sf.HAND)
    assert sf.main(path) == theirs
    assert sf.file_at(path, f"issues/{lc.A}.md") == listed(lc.A, state="in progress")[f"issues/{lc.A}.md"]


def test_a_toast_that_offers_undo_stays_while_the_pointer_is_on_it(server, isolated, tab):
    path = seeded(isolated, "list")
    original = sf.files_at(path)
    undo = pf.toast(tab).locator(cd("toast-undo"))
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.B)
    pf.click_box(tab, lc.A)
    labels = pf.open_action(tab, "issues", "labels")
    before = sf.main(path)
    # Installed before the pick, so that the toast's own timer is one the fake clock lets pass at once.
    tab.clock.install()
    pf.choice(labels, "page").click()
    given = pf.landed(tab, path, before)
    # The page's own timers, as the turn in which it redraws, run only as the fake clock moves.
    for _ in range(50):
        if undo.is_visible():
            break
        tab.clock.run_for(100)
    pf.expect_committed(tab, [f"issues/{lc.B}.md", f"issues/{lc.A}.md"])

    undo.hover()
    tab.clock.fast_forward(30_000)

    expect(undo).to_be_visible()
    undo.click()
    pf.landed(tab, path, given)
    assert sf.files_at(path) == original


def test_a_double_click_on_undo_undoes_once(server, isolated, tab):
    path = seeded(isolated, "list")
    original = sf.files_at(path)
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.B)
    pf.click_box(tab, lc.A)
    before = sf.main(path)
    pf.choice(pf.open_action(tab, "issues", "labels"), "page").click()
    given = pf.landed(tab, path, before)
    pf.expect_committed(tab, [f"issues/{lc.B}.md", f"issues/{lc.A}.md"])
    held = pf.hold(tab, changes_posted)
    sent = pf.sent_changes(tab)

    pf.toast(tab).locator(cd("toast-undo")).dblclick()
    pf.until(lambda: tab.evaluate("true") and held.seen >= 1, what="the undo on its way")
    held.release()
    pf.landed(tab, path, given)

    assert sent == [[over(label_out(lc.A, "page"), ["core", "page"]), over(label_out(lc.B, "page"), ["core", "p1", "page"])]]
    assert len(sf.subjects(path, f"{given}..{sf.MAIN}")) == 1
    assert sf.files_at(path) == original


# ==== refusals, failures, double clicks and redraws


def test_a_state_given_over_a_row_changed_since_writes_nothing_and_says_which(server, isolated, tab):
    path = seeded(isolated, "list")
    tab.goto(server.url(ISSUES))
    expect(pf.row_check(tab, lc.A)).to_be_visible()
    polls = pf.hold(tab, lambda method, url: method == "GET" and WATCH in url, count=1_000)
    pf.until(lambda: tab.evaluate("true") and polls.seen >= 1, what="a poll held, so that the page hears of no later commit")
    theirs = by_hand(path, listed(lc.A, state="paused"))
    pf.click_box(tab, lc.A)
    pf.click_box(tab, lc.H)
    sent = pf.sent_changes(tab)

    pf.choice(pf.open_action(tab, "issues", "state"), "in progress").click()

    pf.until(lambda: tab.evaluate("true") and len(sent) == 1, what="the change sent")
    assert sent == [[state_of(lc.H, "in progress", "paused"), state_of(lc.A, "in progress", "todo")]]
    expect(pf.toast(tab)).to_contain_text(f"issues/{lc.A}.md")
    expect(tab.locator(cd("issue-row", name=lc.A))).to_have_attribute("data-state", "paused")
    pf.expect_checked(tab, [lc.A, lc.H], [lc.B])
    expect(pf.selected(tab, "issues")).to_have_text("2 of 5 selected")
    assert sf.main(path) == theirs


def test_a_pick_of_the_state_every_checked_row_has_sends_nothing_and_shows_no_toast(server, isolated, tab):
    path = seeded(isolated, "board")
    tab.goto(server.url(BOARD))
    pf.click_box(tab, bc.A)
    pf.click_box(tab, bc.C2)
    toasts_from_now(tab)
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    states = pf.open_action(tab, "board", "state")
    expect(pf.choice(states, "todo")).to_have_attribute("aria-checked", "true")

    pf.choice(states, "todo").click()
    # A pick that writes, after which whatever the first pick sent or showed stands before its own.
    pf.choice(pf.open_action(tab, "board", "state"), "paused").click()

    pf.landed(tab, path, before)
    pf.expect_committed(tab, [f"issues/{bc.A}.md", f"issues/{bc.C2}.md"])
    assert sent == [[state_of(bc.A, "paused", "todo"), state_of(bc.C2, "paused", "todo")]]
    assert [words for words in told(tab) if "2 files" not in words] == []


def test_escape_unchecks_every_issue_of_the_inbox_once_no_menu_is_open(server, example_state, tab):
    tab.goto(server.url(INBOX))
    pf.expect_names(tab.locator(cd("inbox-row")), pf.INBOX_NEWEST)
    pf.click_box(tab, CASE)
    pf.click_box(tab, TOAST)
    labels = pf.open_action(tab, "inbox", "labels")

    tab.keyboard.press("Escape")

    expect(labels).to_have_count(0)
    pf.expect_checked(tab, [CASE, TOAST])
    expect(pf.selected(tab, "inbox")).to_have_text("2 of 8 selected")

    tab.keyboard.press("Escape")

    pf.expect_checked(tab, [], [CASE, TOAST])
    expect(pf.bar(tab, "inbox")).to_have_count(0)
    expect(tab.locator(cd("list-count"))).to_contain_text("8 issues")


def test_a_failed_action_keeps_the_selection(server, isolated, tab):
    path = seeded(isolated, "list")
    original = sf.files_at(path)
    before = sf.main(path)
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.B)
    pf.click_box(tab, lc.A)
    failed = pf.fail(tab, changes_posted)
    sent = pf.sent_changes(tab)

    pf.choice(pf.open_action(tab, "issues", "labels"), "page").click()

    expect(pf.toast(tab)).to_contain_text("the state repository could not be read")
    pf.expect_checked(tab, [lc.B, lc.A], [lc.H])
    expect(pf.selected(tab, "issues")).to_have_text("2 of 5 selected")
    assert len(failed) == 1
    assert sf.main(path) == before

    pf.choice(pf.open_action(tab, "issues", "labels"), "page").click()
    pf.landed(tab, path, before)

    assert sent == [[label_in(lc.B, "page"), label_in(lc.A, "page")]] * 2
    assert sf.files_at(path) == original | listed(lc.B, labels=["core", "p1", "page"]) | listed(lc.A, labels=["core", "page"])


def test_a_double_click_on_an_action_acts_once(server, isolated, tab):
    path = seeded(isolated, "list")
    before = sf.main(path)
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.B)
    pf.click_box(tab, lc.A)
    labels = pf.open_action(tab, "issues", "labels")
    core = pf.choice(labels, "core")
    expect(core).to_have_attribute("aria-checked", "true")
    held = pf.hold(tab, changes_posted)
    sent = pf.sent_changes(tab)

    core.dblclick()
    pf.until(lambda: tab.evaluate("true") and held.seen >= 1, what="the pick on its way")
    held.release()
    pf.landed(tab, path, before)

    expect(labels).to_be_visible()
    expect(core).to_have_attribute("aria-checked", "false")
    assert sent == [[label_out(lc.B, "core"), label_out(lc.A, "core")]]
    assert len(sf.subjects(path, f"{before}..{sf.MAIN}")) == 1


@dataclass(frozen=True)
class Redrawn:
    """A list on which another writer commits twice while two rows are checked: the page, the rows checked, each
    commit, which adds a row the page shows, and how many rows the page shows first and after each commit."""

    id: str
    seed: str
    address: str
    bar: str
    checked: list[str]
    commits: list[dict[str, str]]
    totals: list[int]


FIRST = "while-two-were-checked"
SECOND = "while-the-labels-were-open"
REDRAWS = [
    Redrawn(
        "issues",
        "list",
        ISSUES,
        "issues",
        [lc.B, lc.A],
        [{f"issues/9-{FIRST}.md": sf.issue("Written while two were checked", state="todo")}, {f"issues/10-{SECOND}.md": sf.issue("Written while the labels were open", state="todo")}],
        [5, 6, 7],
    ),
    Redrawn(
        "inbox",
        "example",
        INBOX,
        "inbox",
        [TOAST, PIN],
        [{f"issues/40-{FIRST}.md": sf.issue("Written while two were checked")}, {f"issues/41-{SECOND}.md": sf.issue("Written while the labels were open")}],
        [8, 9, 10],
    ),
    Redrawn(
        "board",
        "board",
        BOARD,
        "board",
        [bc.A, bc.C2],
        [
            {f"issues/8-{FIRST}.md": sf.issue("Written while two were checked", state="todo")} | bc.project_file([bc.A, bc.B, bc.C, bc.D, bc.X, f"8-{FIRST}"]),
            {f"issues/9-{SECOND}.md": sf.issue("Written while the labels were open", state="todo")} | bc.project_file([bc.A, bc.B, bc.C, bc.D, bc.X, f"8-{FIRST}", f"9-{SECOND}"]),
        ],
        [5, 6, 7],
    ),
]


@pytest.mark.parametrize("case", REDRAWS, ids=lambda case: case.id)
def test_a_redraw_keeps_the_checks_the_open_menu_its_search_and_the_focus(case, server, isolated, tab):
    path = seeded(isolated, case.seed)
    shown = pf.selected(tab, case.bar)
    last = pf.row_check(tab, case.checked[-1])
    tab.goto(server.url(case.address))
    for name in case.checked:
        pf.click_box(tab, name)
    expect(last).to_be_focused()
    expect(shown).to_have_attribute("data-total", str(case.totals[0]))

    by_hand(path, case.commits[0])

    expect(shown).to_have_attribute("data-total", str(case.totals[1]))
    expect(shown).to_have_attribute("data-n", "2")
    pf.expect_checked(tab, case.checked)
    expect(last).to_be_focused()

    labels = pf.open_action(tab, case.bar, "labels")
    find = labels.locator(cd("ck-find"))
    find.fill("p")
    by_hand(path, case.commits[1])

    expect(shown).to_have_attribute("data-total", str(case.totals[2]))
    expect(labels).to_be_visible()
    expect(find).to_have_value("p")
    expect(find).to_be_focused()
    pf.expect_checked(tab, case.checked)


# ==== the keys of the inbox on the issues checked


def test_the_inbox_keys_act_on_the_checked_issues(server, example_state, tab):
    path = example_state.path
    original = sf.files_at(path)
    rows = tab.locator(cd("inbox-row"))
    count = tab.locator(cd("triaged"))
    tab.goto(server.url(INBOX))
    pf.expect_names(rows, pf.INBOX_NEWEST)
    expect(tab.locator(cd("preview"))).to_have_attribute("data-name", CASE)

    tab.keyboard.press("x")
    tab.keyboard.press("j")
    tab.keyboard.press("x")

    pf.expect_checked(tab, [CASE, TOAST], [GONE])
    expect(pf.selected(tab, "inbox")).to_have_text("2 of 8 selected")

    for key, which in (("l", "labels"), ("p", "projects"), ("m", "issue")):
        tab.keyboard.press(key)
        expect(pf.menu(tab, f"action-{which}")).to_be_visible()
        tab.keyboard.press("Escape")
        expect(pf.menu(tab, f"action-{which}")).to_have_count(0)

    tab.keyboard.press("c")

    cancel = pf.dialog(tab, "cancel")
    expect(cancel).to_contain_text("Cancel 2 issues")
    expect(cancel.locator(cd("dialog-ok"))).to_have_text("Cancel 2 issues")
    expect(cancel.locator(cd("dialog-cancel"))).to_have_text("Keep them")
    cancel.locator(cd("dialog-cancel")).click()
    expect(cancel).to_have_count(0)
    before = sf.main(path)
    assert before == example_state.version
    sent = pf.sent_changes(tab)

    for _ in range(6):
        tab.keyboard.down("a")
    tab.keyboard.up("a")

    accepted = pf.landed(tab, path, before)
    pf.expect_committed(tab, [f"issues/{CASE}.md", f"issues/{TOAST}.md"])
    expect(count).to_contain_text("2 issues triaged since you opened the inbox")
    pf.expect_names(rows, [GONE, README, COG, SEARCH, PIN, FEED])

    tab.keyboard.press("u")

    pf.landed(tab, path, accepted)
    pf.expect_names(rows, pf.INBOX_NEWEST)
    expect(count).to_have_text("")
    assert sent == [[state_of(CASE, "todo", "inbox"), state_of(TOAST, "todo", "inbox")], [state_of(TOAST, "inbox", "todo"), state_of(CASE, "inbox", "todo")]]
    assert sf.files_at(path) == original


# ==== the fixes after the reviews of the page


def watch_held_once(page):
    """Holds the next poll of the watch, so that the page hears of no commit until its own next write asks."""
    polls = pf.hold(page, lambda method, url: method == "GET" and WATCH in url, count=1)
    pf.until(lambda: page.evaluate("true") and polls.seen >= 1, what="a poll held, so that the page hears of no later commit")


def navigations(page) -> list[str]:
    """Every address the page sets out to load from now on."""
    found: list[str] = []
    page.on("request", lambda request: found.append(request.url) if request.is_navigation_request() else None)
    return found


def why_on(path: Path, name: str, why: str) -> bool:
    return any(event["type"] == "message" and event["body"] == why for events in sf.comment_threads(path, "issues", name).values() for event in events)


def open_cancel(page) -> tuple:
    """Checks CASE and TOAST on the inbox, opens the cancel dialog with c and types a why; answers the dialog and
    its field why."""
    pf.expect_names(page.locator(cd("inbox-row")), pf.INBOX_NEWEST)
    pf.click_box(page, CASE)
    pf.click_box(page, TOAST)
    page.keyboard.press("c")
    cancel = pf.dialog(page, "cancel")
    expect(cancel).to_contain_text("Cancel 2 issues")
    why = cancel.locator(cd("field", field="why"))
    why.fill("A duplicate of 3")
    return cancel, why


def test_an_open_panel_of_actions_closes_when_its_issues_leave_the_inbox(server, example_state, tab):
    rows = tab.locator(cd("inbox-row"))
    tab.goto(server.url(INBOX))
    pf.expect_names(rows, pf.INBOX_NEWEST)
    pf.click_box(tab, TOAST)
    pf.click_box(tab, PIN)
    labels = pf.open_action(tab, "inbox", "labels")

    by_hand(example_state.path, triaged(TOAST, "todo") | triaged(PIN, "todo"))

    pf.expect_names(rows, [CASE, GONE, README, COG, SEARCH, FEED])
    expect(pf.bar(tab, "inbox")).to_have_count(0)
    expect(labels).to_have_count(0)


def test_a_second_pick_before_the_rows_are_drawn_again_does_nothing(server, isolated, tab):
    path = seeded(isolated, "list")
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.B)
    pf.click_box(tab, lc.A)
    labels = pf.open_action(tab, "issues", "labels")
    page = pf.choice(labels, "page")
    expect(page).to_have_attribute("aria-checked", "false")
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    reads = pf.hold(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/issues", count=1_000)

    page.click()
    given = pf.landed(tab, path, before)
    pf.until(lambda: tab.evaluate("true") and reads.seen >= 1, what="the rows asked for again, and held")
    page.click()
    reads.release()

    expect(page).to_have_attribute("aria-checked", "true")
    pf.expect_committed(tab, [f"issues/{lc.B}.md", f"issues/{lc.A}.md"])
    # A pick that writes, after which whatever the second click sent stands before its own.
    pf.choice(labels, "core").click()
    pf.landed(tab, path, given)
    assert sent == [[label_in(lc.B, "page"), label_in(lc.A, "page")], [label_out(lc.A, "core"), label_out(lc.B, "core")]]


def test_a_held_enter_on_a_choice_picks_it_once(server, isolated, tab):
    path = seeded(isolated, "list")
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.B)
    pf.click_box(tab, lc.A)
    labels = pf.open_action(tab, "issues", "labels")
    find = labels.locator(cd("ck-find"))
    find.fill("page")
    expect(labels.locator(cd("ck-choice"))).to_have_count(1)
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    tab.keyboard.down("Enter")
    given = pf.landed(tab, path, before)
    expect(pf.choice(labels, "page")).to_have_attribute("aria-checked", "true")
    pf.expect_committed(tab, [f"issues/{lc.B}.md", f"issues/{lc.A}.md"])
    # The key is still down, so this one comes as a repeat.
    tab.keyboard.down("Enter")
    tab.keyboard.up("Enter")
    find.fill("core")
    pf.choice(labels, "core").click()
    pf.landed(tab, path, given)

    assert sent == [[label_in(lc.B, "page"), label_in(lc.A, "page")], [label_out(lc.A, "core"), label_out(lc.B, "core")]]


def test_the_second_click_of_a_double_click_on_a_choice_does_nothing(server, isolated, tab):
    path = seeded(isolated, "list")
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.B)
    pf.click_box(tab, lc.A)
    labels = pf.open_action(tab, "issues", "labels")
    page = pf.choice(labels, "page")
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    page.click()
    given = pf.landed(tab, path, before)
    expect(page).to_have_attribute("aria-checked", "true")
    pf.expect_committed(tab, [f"issues/{lc.B}.md", f"issues/{lc.A}.md"])
    # The second click of a slow double click, which comes after the first pick has landed.
    page.dispatch_event("click", {"detail": 2})
    pf.choice(labels, "core").click()
    pf.landed(tab, path, given)

    assert sent == [[label_in(lc.B, "page"), label_in(lc.A, "page")], [label_out(lc.A, "core"), label_out(lc.B, "core")]]


def test_the_undo_of_a_toast_undoes_the_batch_the_toast_is_about(server, example_state, tab):
    path = example_state.path
    tab.goto(server.url(INBOX))
    pf.expect_names(tab.locator(cd("inbox-row")), pf.INBOX_NEWEST)
    pf.click_box(tab, CASE)
    pf.click_box(tab, TOAST)
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    tab.keyboard.press("a")
    pf.landed(tab, path, before)
    pf.expect_committed(tab, [f"issues/{CASE}.md", f"issues/{TOAST}.md"])
    undo = pf.toast(tab).locator(cd("toast-undo"))
    tab.locator(cd("inbox-row", name=GONE)).click()
    expect(tab.locator(cd("preview"))).to_have_attribute("data-name", GONE)
    undo.hover()
    third = pf.hold(tab, lambda method, url: method != "GET" and urlsplit(url).path.startswith(("/api/changes", "/api/issues/")))

    tab.keyboard.press("a")
    pf.until(lambda: tab.evaluate("true") and third.seen >= 1, what="the third accept on its way, and held")
    undo.click()
    third.release()

    pf.until(lambda: tab.evaluate("true") and sf.file_at(path, f"issues/{GONE}.md") == triaged(GONE, "todo")[f"issues/{GONE}.md"] and len(sent) == 3, what="the third accept and the undo")
    pf.until(lambda: tab.evaluate("true") and sf.file_at(path, f"issues/{CASE}.md") == FILE[CASE], what="the first batch undone")
    assert sent[0] == [state_of(CASE, "todo", "inbox"), state_of(TOAST, "todo", "inbox")]
    assert sent[2] == [state_of(TOAST, "inbox", "todo"), state_of(CASE, "inbox", "todo")]
    assert sf.file_at(path, f"issues/{TOAST}.md") == FILE[TOAST]


@pytest.mark.parametrize("how", ["failed", "refused"])
def test_cancel_n_issues_that_does_not_write_keeps_its_dialog_and_its_why(how, server, example_state, tab):
    path = example_state.path
    tab.goto(server.url(INBOX))
    cancel, why = open_cancel(tab)
    before = sf.main(path)
    if how == "failed":
        pf.fail(tab, changes_posted)
        words = "the state repository could not be read"
    else:
        watch_held_once(tab)
        before = by_hand(path, triaged(CASE, "todo"))
        words = f"issues/{CASE}.md"

    cancel.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_contain_text(words)
    expect(cancel).to_be_visible()
    expect(why).to_have_value("A duplicate of 3")
    assert sf.main(path) == before


def test_a_why_refused_is_said_when_the_states_wrote_nothing(server, example_state, tab):
    path = example_state.path
    tab.goto(server.url(INBOX))
    cancel, _ = open_cancel(tab)
    watch_held_once(tab)
    by_hand(path, triaged(CASE, "cancelled") | triaged(TOAST, "cancelled"))
    pf.fail(tab, lambda method, url: method == "POST" and urlsplit(url).path == f"/api/issues/{TOAST}/comments", status=409, error="the comments of this issue hold what this version cannot read")

    cancel.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_contain_text("the comment why is not written")
    expect(pf.toast(tab)).to_contain_text("the comments of this issue hold what this version cannot read")


def test_the_count_and_the_undo_of_a_triage_hold_only_the_issues_it_wrote(server, example_state, tab):
    path = example_state.path
    count = tab.locator(cd("triaged"))
    tab.goto(server.url(INBOX))
    pf.expect_names(tab.locator(cd("inbox-row")), pf.INBOX_NEWEST)
    pf.click_box(tab, CASE)
    pf.click_box(tab, TOAST)
    watch_held_once(tab)
    theirs = by_hand(path, triaged(CASE, "todo"))
    sent = pf.sent_changes(tab)

    tab.keyboard.press("a")

    accepted = pf.landed(tab, path, theirs)
    expect(count).to_contain_text("1 issue triaged since you opened the inbox")

    tab.keyboard.press("u")

    pf.landed(tab, path, accepted)
    expect(count).to_have_text("")
    expect(tab.locator(cd("preview"))).to_have_attribute("data-name", TOAST)
    assert sent == [[state_of(CASE, "todo", "inbox"), state_of(TOAST, "todo", "inbox")], [state_of(TOAST, "inbox", "todo")]]
    assert sf.file_at(path, f"issues/{CASE}.md") == triaged(CASE, "todo")[f"issues/{CASE}.md"]
    assert sf.file_at(path, f"issues/{TOAST}.md") == FILE[TOAST]


def test_an_undo_answered_with_400_keeps_its_entry(server, example_state, tab):
    path = example_state.path
    count = tab.locator(cd("triaged"))
    tab.goto(server.url(INBOX))
    pf.expect_names(tab.locator(cd("inbox-row")), pf.INBOX_NEWEST)
    pf.click_box(tab, CASE)
    pf.click_box(tab, TOAST)
    before = sf.main(path)
    tab.keyboard.press("a")
    accepted = pf.landed(tab, path, before)
    expect(count).to_contain_text("2 issues triaged since you opened the inbox")
    refused = {"left": 1}

    def answer_400(route) -> None:
        if refused["left"] and changes_posted(route.request.method, route.request.url):
            refused["left"] = 0
            route.fulfill(status=400, content_type="application/json", body=json.dumps({"error": f"issue {TOAST}: a change of the state of an issue takes its value, text", "change": 0}))
        else:
            route.fallback()

    tab.route("**/*", answer_400)
    toasts_from_now(tab)

    tab.keyboard.press("u")

    pf.until(lambda: tab.evaluate("true") and told(tab) != [], what="the toast of the undo answered with 400")
    expect(count).to_contain_text("2 issues triaged since you opened the inbox")
    assert sf.main(path) == accepted

    tab.keyboard.press("u")

    pf.landed(tab, path, accepted)
    expect(count).to_have_text("")
    assert sf.file_at(path, f"issues/{CASE}.md") == FILE[CASE]
    assert sf.file_at(path, f"issues/{TOAST}.md") == FILE[TOAST]


def test_question_mark_opens_the_shortcuts_from_a_rows_box(server, isolated, tab):
    seeded(isolated, "list")
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.B)
    expect(pf.row_check(tab, lc.B)).to_be_focused()

    tab.keyboard.press("?")

    expect(pf.dialog(tab, "shortcuts")).to_be_visible()


# ==== what the outside review found that no test pinned


def test_undo_inverts_only_the_changes_that_wrote(server, isolated, tab):
    path = seeded(isolated, "list")
    tab.goto(server.url(ISSUES))
    pf.click_box(tab, lc.A)
    pf.click_box(tab, lc.H)
    watch_held_once(tab)
    theirs = by_hand(path, listed(lc.H, state="in progress"))
    sent = pf.sent_changes(tab)

    pf.choice(pf.open_action(tab, "issues", "state"), "in progress").click()
    given = pf.landed(tab, path, theirs)
    pf.expect_committed(tab, [f"issues/{lc.A}.md"])
    pf.toast(tab).locator(cd("toast-undo")).click()
    pf.landed(tab, path, given)

    # H held in progress already when the pick came, so its change wrote nothing and its Undo is none.
    assert sent == [[state_of(lc.H, "in progress", "paused"), state_of(lc.A, "in progress", "todo")], [state_of(lc.A, "todo", "in progress")]]
    assert sf.file_at(path, f"issues/{lc.A}.md") == listed(lc.A)[f"issues/{lc.A}.md"]
    assert sf.file_at(path, f"issues/{lc.H}.md") == listed(lc.H, state="in progress")[f"issues/{lc.H}.md"]


def test_a_rows_box_is_no_field_and_enter_on_it_is_its_own(server, isolated, tab):
    seeded(isolated, "list")
    tab.goto(server.url(ISSUES))
    loads = navigations(tab)
    pf.click_box(tab, lc.A)
    expect(pf.row_check(tab, lc.A)).to_be_focused()

    tab.keyboard.press("j")
    tab.keyboard.press("x")

    expect(tab.locator(cd("issue-row", name=lc.H))).to_have_attribute("aria-current", "true")
    pf.expect_checked(tab, [lc.A, lc.H], [lc.B])

    tab.keyboard.press("Enter")
    tab.keyboard.press("x")

    pf.expect_checked(tab, [lc.A], [lc.B, lc.H])
    expect(pf.row_check(tab, lc.A)).to_be_focused()
    assert loads == []


def test_a_refused_undo_of_a_triage_of_many_writes_nothing_says_who_and_is_gone(server, example_state, tab):
    path = example_state.path
    count = tab.locator(cd("triaged"))
    tab.goto(server.url(INBOX))
    pf.expect_names(tab.locator(cd("inbox-row")), pf.INBOX_NEWEST)
    pf.click_box(tab, CASE)
    pf.click_box(tab, TOAST)
    before = sf.main(path)
    tab.keyboard.press("a")
    pf.landed(tab, path, before)
    expect(count).to_contain_text("2 issues triaged since you opened the inbox")
    theirs = by_hand(path, triaged(CASE, "paused"))

    tab.keyboard.press("u")

    expect(pf.toast(tab)).to_contain_text(f"issues/{CASE}.md")
    expect(pf.toast(tab)).to_contain_text(sf.HAND)
    expect(count).to_have_text("")
    assert sf.main(path) == theirs

    tab.keyboard.press("u")

    expect(pf.toast(tab)).to_contain_text("Nothing to undo")
    assert sf.main(path) == theirs


def test_cancel_n_issues_leaves_out_one_that_left_the_inbox_while_its_dialog_was_open(server, example_state, tab):
    path = example_state.path
    rows = tab.locator(cd("inbox-row"))
    tab.goto(server.url(INBOX))
    cancel, _ = open_cancel(tab)
    theirs = by_hand(path, triaged(CASE, "todo"))
    pf.expect_names(rows, [name for name in pf.INBOX_NEWEST if name != CASE])
    sent = pf.sent_changes(tab)

    cancel.locator(cd("dialog-ok")).click()

    pf.landed(tab, path, theirs)
    pf.until(lambda: tab.evaluate("true") and len(sent) > 0, what="the cancel sent")
    assert sent[0] == [state_of(TOAST, "cancelled", "inbox")]
    assert sf.file_at(path, f"issues/{TOAST}.md") == triaged(TOAST, "cancelled")[f"issues/{TOAST}.md"]
    assert sf.file_at(path, f"issues/{CASE}.md") == triaged(CASE, "todo")[f"issues/{CASE}.md"]


def test_cancel_n_issues_posts_the_why_on_each(server, example_state, tab):
    path = example_state.path
    tab.goto(server.url(INBOX))
    cancel, _ = open_cancel(tab)
    before = sf.main(path)

    cancel.locator(cd("dialog-ok")).click()

    pf.landed(tab, path, before)
    for name in (CASE, TOAST):
        pf.until(lambda name=name: tab.evaluate("true") and why_on(path, name, "A duplicate of 3"), what=f"the why on {name}")
        assert sf.file_at(path, f"issues/{name}.md") == triaged(name, "cancelled")[f"issues/{name}.md"]


def test_select_all_is_disabled_when_no_row_shows(server, isolated, tab):
    seeded(isolated, "list")
    tab.goto(server.url(f"{ISSUES}?q=nothing+by+these+words"))

    expect(pf.section(tab, pf.REST)).to_contain_text("No issue here is kept by nothing by these words now. If you expected some, check how it is written: a word, a label or a name that no issue holds keeps nothing, with no warning.")
    expect(pf.select_all(tab, "issues")).to_be_disabled()
