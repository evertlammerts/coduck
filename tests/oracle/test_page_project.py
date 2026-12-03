"""One project: its head, closing and opening it, its pin, its tabs and their keys; its board In order and By
state through the table of tests/boardcases.py, where Open, All and the State menu are one filter, Only blocked a
toggle, the layout in the address, folds, Accept and Add issue; its brief shown and edited; its reviews as names
that are not here; and a project CoDuck cannot read; through the page's data-cd hooks."""

import time
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

import boardcases as bc
import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

BOARD_ROWS = f'{cd("board-row")}, {cd("board-stand")}'
ROWS = "(found) => found.map((el) => [el.dataset.cd, el.dataset.name, el.dataset.depth, el.dataset.dim === '1', el.dataset.why || null])"
WHY = {"loop": "The loop closes here", "missing": "is the name of no issue. It stays in the file as written.", "repeat": "is shown above; a board shows each issue once."}
ALL_STATES = ["inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled"]
OPEN_STATES = ALL_STATES[:5]
PINS = "2-pins-on-the-box"


def board_address(query: str = "", layout: str | None = None) -> str:
    parts = [query.lstrip("?")] if query else []
    if layout:
        parts.append(f"layout={layout}")
    return f"/projects/{bc.P}" + (f"?{'&'.join(parts)}" if parts else "")


def wanted(rows: list[bc.Row]) -> list[list]:
    return [["board-row" if row.kind in ("match", "dim") else "board-stand", row.name, str(row.depth), row.kind == "dim", None if row.kind in ("match", "dim") else row.kind] for row in rows]


def expect_rows(page, rows: list[bc.Row]) -> None:
    """Waits until In order shows exactly these rows, in their order, each with its depth and what it is."""
    want = wanted(rows)
    deadline = time.monotonic() + 10
    while (last := page.locator(BOARD_ROWS).evaluate_all(ROWS)) != want:
        if time.monotonic() > deadline:
            raise AssertionError(f"the rows are {last}, not {want}")
        time.sleep(0.05)


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


def board_bar(page):
    return pf.bar(page, "board")


def expect_counts(page, case: bc.Case) -> None:
    open_n, all_n, blocked_n = case.counts
    bar = board_bar(page)
    expect(bar.locator(cd("bar-state", value="open"))).to_have_attribute("data-n", str(open_n))
    expect(bar.locator(cd("bar-state", value="all"))).to_have_attribute("data-n", str(all_n))
    expect(bar.locator(cd("bar-toggle", toggle="blocked"))).to_have_attribute("data-n", str(blocked_n))
    for value in ("open", "all"):
        expect(bar.locator(cd("bar-state", value=value))).to_have_attribute("aria-pressed", "true" if value == case.chosen else "false")


def column_names(page) -> list[str]:
    return page.locator(cd("board-col")).evaluate_all("(found) => found.map((el) => el.dataset.col)")


def cards(scope) -> list[str]:
    return scope.locator(cd("board-card")).evaluate_all(pf.NAMES)


# ==== the head, the state, the pin, the tabs


def test_the_head_of_a_project(server, example_state, tab):
    head = tab.locator(cd("head", kind="project", name=PINS))
    tab.goto(server.url(f"/projects/{PINS}"))

    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "open")
    expect(head.locator(cd("project-state"))).to_have_text("Open")
    expect(head.locator(cd("title"))).to_have_text("Pins on the box")
    expect(head.locator(cd("num"))).to_have_text("2")
    expect(head.locator(cd("title-edit"))).to_have_count(1)
    expect(head.locator(cd("pin"))).to_have_text("Pin")
    expect(head.locator(cd("pin"))).to_have_attribute("aria-pressed", "false")
    expect(head.locator(cd("project-close"))).to_have_text("Close the project")
    expect(tab.locator(cd("fact-product")).locator(cd("product-pill", name="1-coduck"))).to_have_attribute("href", "/products/1-coduck")
    expect(tab.locator(cd("fact-product"))).to_contain_text("CoDuck")
    expect(tab.locator(cd("fact-labels"))).to_contain_text("No labels.")
    expect(tab.locator(cd("fact-labels")).locator(cd("label-add"))).to_have_text("Add label")
    expect(tab.locator(cd("fact-name")).locator(cd("name-copy"))).to_have_attribute("data-name", PINS)
    history = tab.locator(cd("fact-history"))
    expect(history).to_contain_text("created by")
    expect(history).to_contain_text("last changed by")
    expect(history.locator(cd("person", name=sf.HAND))).to_have_count(2)
    expect(history.locator(cd("time")).first).to_have_attribute("datetime", pf.at(0))
    expect(tab.locator(cd("progress"))).to_have_attribute("data-total", "5")
    expect(tab.locator("#app")).to_contain_text("5 issues on the board:")
    expect(tab.locator(cd("progress-counts"))).to_contain_text("4 open (1 in progress)")
    expect(tab.locator(cd("progress-counts"))).to_contain_text("1 cancelled")
    expect(tab.locator(cd("reviews-named"))).to_have_count(0)
    blocked = tab.locator(cd("blocked-link"))
    expect(blocked).to_have_text("1 blocked")
    expect(blocked).to_have_attribute("data-n", "1")

    blocked.click()

    pf.expect_names(tab.locator(cd("board-row")), ["14-keep-the-pins-in-a-file"])
    assert query(tab)["blocked"] == ["1"]
    expect(board_bar(tab).locator(cd("bar-toggle", toggle="blocked"))).to_have_attribute("aria-pressed", "true")

    tab.goto(server.url("/projects/3-the-search"))

    expect(tab.locator(cd("reviews-named"))).to_have_text("2 reviews named, none in this copy")
    expect(tab.locator(cd("none-blocked"))).to_have_text("none blocked")


def test_change_product_of_a_project(server, example_state, tab):
    name = "1-the-feed"
    product = tab.locator(cd("head", kind="project", name=name)).locator(cd("fact-product"))
    menu = pf.menu(tab, "product")
    board = ["9-pin-from-the-keyboard", "12-fold-the-feed-sections", "13-count-the-folded-rows", "22-draw-the-board", "26-keys-for-the-board", "33-the-feed-button"]
    files = {issue: pf.file_at(example_state, f"issues/{issue}.md") for issue in board}
    tab.goto(server.url(f"/projects/{name}"))
    expect(product.locator(cd("product-pill"))).to_have_text("CoDuck")
    before = example_state.version

    product.locator(cd("product-change")).click()

    expect(menu.locator(cd("ck-find"))).to_have_attribute("placeholder", "Find a product")
    pf.expect_attrs(menu.locator(cd("ck-choice")), "data-value", list(pf.PRODUCTS))

    pf.choice(menu, "2-coduck").click()

    expect(pf.toast(tab)).to_have_text(f"projects/{name}.md: product 1-coduck becomes 2-coduck; its issues and reviews keep their own products and no file moves")
    expect(product.locator(cd("product-pill"))).to_have_text("CoDuck's server")
    assert pf.file_at(example_state, f"projects/{name}.md") == pf.PROJECTS[name].replace("product: 1-coduck\n", "product: 2-coduck\n")
    assert {issue: pf.file_at(example_state, f"issues/{issue}.md") for issue in board} == files
    assert pf.subjects_since(example_state, before) == [f"set product of project {name} to 2-coduck"]
    assert tab.url == server.url(f"/projects/{name}")


def test_close_and_open_again(server, example_state, tab):
    head = tab.locator(cd("head", kind="project", name=PINS))
    path = f"projects/{PINS}.md"
    opened = pf.PROJECTS[PINS]
    tab.goto(server.url(f"/projects/{PINS}"))
    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "open")
    expect(tab.locator(cd("closed-notice"))).to_have_count(0)

    head.locator(cd("project-close")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: state open becomes closed")
    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "closed")
    expect(head.locator(cd("project-state"))).to_have_text("Closed")
    expect(head.locator(cd("project-reopen"))).to_have_text("Open again")
    expect(head.locator(cd("project-close"))).to_have_count(0)
    notice = tab.locator(cd("closed-notice"))
    expect(notice).to_contain_text("This project is closed. It can still be read and changed, and opened again.")
    expect(notice).to_contain_text("4 issues on its board are still open, as written in their files.")
    assert pf.file_at(example_state, path) == opened.replace("state: open\n", "state: closed\n")

    head.locator(cd("project-state")).click()
    states = pf.menu(tab, "project-state")
    expect(states.locator(cd("ck-choice", value="closed"))).to_have_attribute("aria-checked", "true")
    expect(states).to_contain_text("The state of the project is its own: nothing reads it from its issues.")
    pf.choice(states, "open").click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: state closed becomes open")
    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "open")
    expect(tab.locator(cd("closed-notice"))).to_have_count(0)
    expect(head.locator(cd("project-close"))).to_have_count(1)
    assert pf.file_at(example_state, path) == opened
    assert [subject.split(" ")[0] for subject in pf.subjects_since(example_state, example_state.version)] == ["set", "set"]


def test_pin_on_the_page(server, example_state, tab, isolated):
    pin = tab.locator(cd("head", kind="project", name="1-the-feed")).locator(cd("pin"))
    tab.goto(server.url("/projects/1-the-feed"))
    expect(pin).to_have_text("Pin")

    pin.click()

    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("aria-pressed", "true")
    assert server.get("/api/pins").expect_ok().json == {"pins": ["1-the-feed"]}

    tab.reload()

    expect(pin).to_have_text("Pinned")
    pf.app_bar(tab).locator(cd("menu")).click()
    expect(tab.locator(cd("feed-pin", name="1-the-feed"))).to_be_visible()
    tab.keyboard.press("Escape")

    pin.click()

    expect(pin).to_have_text("Pin")
    expect(pin).to_have_attribute("aria-pressed", "false")
    assert server.get("/api/pins").expect_ok().json == {"pins": []}
    assert sf.main(example_state.path) == example_state.version


def test_tabs_and_keys_1_2_3(server, isolated, tab):
    bc.seed(isolated)
    tabs = tab.locator(cd("project-tab"))
    tab.goto(server.url(board_address()))

    expect(tabs).to_have_count(3)
    assert tabs.evaluate_all("(found) => found.map((el) => el.dataset.tab)") == ["board", "brief", "reviews"]
    for which, words in (("board", "Board"), ("brief", "Brief"), ("reviews", "Reviews")):
        expect(tab.locator(cd("project-tab", tab=which))).to_contain_text(words)
    expect(tab.locator(cd("project-tab", tab="board"))).to_have_attribute("data-n", "7")
    expect(tab.locator(cd("project-tab", tab="reviews"))).to_have_attribute("data-n", "0")
    expect(tab.locator(cd("project-tab", tab="board"))).to_have_attribute("aria-selected", "true")
    expect(board_bar(tab)).to_be_visible()

    tab.keyboard.press("2")

    expect(tab.locator(cd("project-tab", tab="brief"))).to_have_attribute("aria-selected", "true")
    expect(tab.locator(cd("project-tab", tab="board"))).to_have_attribute("aria-selected", "false")
    expect(tab.locator(cd("brief")).locator(cd("text-body"))).to_contain_text("The brief of the board.")
    expect(board_bar(tab)).to_have_count(0)
    assert query(tab)["tab"] == ["brief"]

    tab.keyboard.press("3")

    expect(tab.locator(cd("project-tab", tab="reviews"))).to_have_attribute("aria-selected", "true")
    expect(tab.locator(cd("reviews-section", section="named"))).to_contain_text("The project names no review itself.")
    expect(tab.locator(cd("reviews-section", section="through"))).to_contain_text("No issue on the board names a review.")
    assert query(tab)["tab"] == ["reviews"]

    tab.reload()

    expect(tab.locator(cd("project-tab", tab="reviews"))).to_have_attribute("aria-selected", "true")

    tab.keyboard.press("1")

    expect(tab.locator(cd("project-tab", tab="board"))).to_have_attribute("aria-selected", "true")
    expect(board_bar(tab)).to_be_visible()
    assert "tab" not in query(tab)

    tab.locator(cd("project-tab", tab="brief")).click()

    expect(tab.locator(cd("brief"))).to_be_visible()
    assert query(tab)["tab"] == ["brief"]


# ==== the board


# The board of P with C1 named again at its end, where it stands as a repeat.
REPEATED = {f"projects/{bc.P}.md": sf.project("The board", issues=[bc.A, bc.B, bc.C, bc.D, bc.X, bc.C1], text="The brief of the board.")}
EVERY = next(case for case in bc.BOARD if case.query == "?state=all")
IN_ORDER = [(case, None) for case in bc.BOARD] + [(bc.Case("?state=all", rows=[*EVERY.rows, bc.Row(bc.C1, 0, "repeat")], chosen="all"), REPEATED)]


@pytest.mark.parametrize(("case", "files"), IN_ORDER, ids=[(case.query or "default") + (" repeated" if files else "") for case, files in IN_ORDER])
def test_in_order_nests_and_marks_loops_repeats_missing(case, files, server, isolated, tab):
    bc.seed(isolated)
    if files:
        sf.hand_commit(sf.state_path(isolated), files)

    tab.goto(server.url(board_address(case.query)))

    expect_counts(tab, case)
    if case.words:
        expect(tab.locator(cd("empty"))).to_have_text(case.words)
        expect(tab.locator(cd("board-row"))).to_have_count(0)
        return
    expect_rows(tab, case.rows)
    for row in case.rows:
        if row.kind in WHY:
            expect(tab.locator(cd("board-stand", name=row.name, why=row.kind))).to_contain_text(WHY[row.kind])
    if any(row.name == bc.B for row in case.rows):
        expect(tab.locator(cd("board-row", name=bc.B)).locator(cd("blocked-mark"))).to_have_text("Blocked by 1")
    if any(row.name == bc.A and row.kind == "match" for row in case.rows):
        a = tab.locator(cd("board-row", name=bc.A))
        expect(a.locator(cd("row-title"))).to_have_attribute("href", f"/issues/{bc.A}")
        expect(a.locator(cd("issue-state"))).to_have_attribute("data-state", "todo")
    if any(row.name == bc.C2 and row.kind == "match" for row in case.rows):
        expect(tab.locator(cd("board-row", name=bc.C2))).to_have_attribute("data-parent", bc.C)
    if any(row.name == bc.L for row in case.rows):
        expect(tab.locator(cd("board-row", name=bc.L))).to_have_attribute("data-parent", bc.C2)


def test_open_all_and_state_are_one_filter(server, isolated, tab):
    bc.seed(isolated)
    default, every = bc.BOARD[0], bc.BOARD[1]
    bar = board_bar(tab)
    state_button = bar.locator(cd("bar-menu", menu="state"))
    states = pf.menu(tab, "state")
    tab.goto(server.url(board_address()))

    expect_rows(tab, default.rows)
    expect_counts(tab, default)
    expect(state_button).to_have_text("State")
    expect(state_button).not_to_have_attribute("aria-pressed", "true")
    expect(tab.locator(cd("filtered"))).to_have_count(0)

    bar.locator(cd("bar-state", value="all")).click()

    expect_rows(tab, every.rows)
    expect_counts(tab, every)
    expect(state_button).to_have_text("State")
    assert query(tab)["state"] == ["all"]

    state_button.click()

    for value in ALL_STATES:
        expect(states.locator(cd("ck-choice", value=value))).to_have_attribute("aria-checked", "true")
    expect(states.locator(cd("ck-choice", value="todo"))).to_have_attribute("data-n", "3")
    pf.choice(states, "cancelled").click()

    expect(states).to_be_visible()
    expect(states.locator(cd("ck-choice", value="cancelled"))).to_have_attribute("aria-checked", "false")
    expect(state_button).to_have_text("State 6")
    expect(state_button).to_have_attribute("aria-pressed", "true")
    for value in ("open", "all"):
        expect(bar.locator(cd("bar-state", value=value))).to_have_attribute("aria-pressed", "false")
    pf.until(lambda: sorted(value.replace("-", " ") for value in query(tab).get("state", [])) == sorted(ALL_STATES[:6]), what="the six states in the address")
    expect(tab.locator(cd("filtered"))).to_contain_text("The board is filtered.")
    expect_rows(tab, [row for row in every.rows if row.name != bc.D])

    states.locator(cd("ck-clear")).click()

    expect(states).to_have_count(0)
    expect_rows(tab, default.rows)
    expect_counts(tab, default)
    assert "state" not in query(tab)

    state_button.click()
    for value in ALL_STATES:
        expect(states.locator(cd("ck-choice", value=value))).to_have_attribute("aria-checked", "true" if value in OPEN_STATES else "false")
    expect(states.locator(cd("ck-clear"))).to_have_count(0)
    for value in OPEN_STATES:
        pf.choice(states, value).click()
    pf.choice(states, "complete").click()
    tab.keyboard.press("Escape")

    complete = next(case for case in bc.BOARD if case.query == "?state=complete")
    expect_rows(tab, complete.rows)
    expect_counts(tab, complete)
    expect(state_button).to_have_text("complete")
    assert query(tab)["state"] == ["complete"]

    tab.locator(cd("filtered")).locator(cd("clear-filters")).click()

    expect_rows(tab, default.rows)
    expect_counts(tab, default)


def test_only_blocked(server, isolated, tab):
    bc.seed(isolated)
    default = bc.BOARD[0]
    blocked = next(case for case in bc.BOARD if case.query == "?blocked=1")
    toggle = board_bar(tab).locator(cd("bar-toggle", toggle="blocked"))
    tab.goto(server.url(board_address()))
    expect_rows(tab, default.rows)

    expect(toggle).to_contain_text("Only blocked")
    expect(toggle).to_have_attribute("aria-pressed", "false")
    toggle.click()

    expect(toggle).to_have_attribute("aria-pressed", "true")
    expect_rows(tab, blocked.rows)
    expect_counts(tab, blocked)
    expect(tab.locator(cd("filtered"))).to_contain_text("The board is filtered.")
    assert query(tab)["blocked"] == ["1"]

    tab.reload()

    expect_rows(tab, blocked.rows)
    toggle.click()

    expect_rows(tab, default.rows)
    assert "blocked" not in query(tab)
    head_link = tab.locator(cd("blocked-link"))
    expect(head_link).to_have_text("1 blocked")

    head_link.click()

    expect_rows(tab, blocked.rows)
    expect(toggle).to_have_attribute("aria-pressed", "true")


@pytest.mark.parametrize("case", bc.BOARD, ids=lambda case: case.query or "default")
def test_by_state_columns_follow_the_chosen_states(case, server, isolated, tab):
    bc.seed(isolated)
    expected = [column for column, _ in case.columns] + (["closed"] if case.closed else [])

    tab.goto(server.url(board_address(case.query, "state")))

    expect(tab.locator(cd("board-layout", layout="state"))).to_have_attribute("aria-pressed", "true")
    expect_counts(tab, case)
    pf.until(lambda: column_names(tab) == expected, what=f"the columns {expected}")
    for column, names in case.columns:
        found = tab.locator(cd("board-col", col=column))
        pf.until(lambda found=found, names=names: cards(found) == names, what=f"the cards {names} in {column}")
        expect(found).to_have_attribute("data-n", str(len(names)))
    if case.closed:
        closed = tab.locator(cd("board-col", col="closed"))
        expect(closed).to_contain_text("Closed")
        assert closed.locator(cd("board-zone")).evaluate_all("(found) => found.map((el) => el.dataset.state)") == [part for part, _ in case.closed]
        for part, names in case.closed:
            zone = closed.locator(cd("board-zone", state=part))
            assert cards(zone) == names
            expect(zone).to_have_attribute("data-n", str(len(names)))
        expect(closed).to_have_attribute("data-n", str(sum(len(names) for _, names in case.closed)))
    if case.strip is True:
        expect(tab.locator(cd("board-strays")).locator(cd("board-stand", name=bc.X, why="missing"))).to_contain_text(WHY["missing"])
    elif case.strip is False:
        expect(tab.locator(cd("board-stand"))).to_have_count(0)
    if case.state_words:
        expect(tab.locator(cd("empty"))).to_have_text(case.state_words)
    if any(bc.C in names for _, names in case.columns):
        expect(tab.locator(cd("board-card", name=bc.C)).locator(cd("children-mark"))).to_have_text("2 children, 1 open")
    expect(tab.locator(cd("board-row"))).to_have_count(0)


def test_the_layout_in_the_address_and_v(server, isolated, tab):
    bc.seed(isolated)
    order = tab.locator(cd("board-layout", layout="order"))
    by_state = tab.locator(cd("board-layout", layout="state"))
    tab.goto(server.url(board_address()))

    expect(order).to_have_text("In order")
    expect(by_state).to_have_text("By state")
    expect(order).to_have_attribute("aria-pressed", "true")
    expect_rows(tab, bc.BOARD[0].rows)

    tab.keyboard.press("v")

    expect(by_state).to_have_attribute("aria-pressed", "true")
    pf.until(lambda: column_names(tab) == bc.OPEN_COLUMNS, what="the columns of the open states")
    assert query(tab)["layout"] == ["state"]

    tab.reload()

    expect(by_state).to_have_attribute("aria-pressed", "true")
    expect(tab.locator(cd("board-col"))).to_have_count(5)

    tab.keyboard.press("v")

    expect(order).to_have_attribute("aria-pressed", "true")
    expect_rows(tab, bc.BOARD[0].rows)
    assert "layout" not in query(tab)

    by_state.click()

    expect(tab.locator(cd("board-col"))).to_have_count(5)
    assert query(tab)["layout"] == ["state"]


def test_fold_and_fold_all(server, isolated, tab):
    bc.seed(isolated)
    rows = bc.BOARD[0].rows
    folded = [bc.Row(bc.A), bc.Row(bc.B), bc.Row(bc.C), bc.Row(bc.X, 0, "missing")]
    c = tab.locator(cd("board-row", name=bc.C))
    fold_all = tab.locator(cd("board-fold-all"))
    tab.goto(server.url(board_address()))
    expect_rows(tab, rows)
    expect(c.locator(cd("board-fold"))).to_have_attribute("aria-expanded", "true")
    expect(tab.locator(cd("board-row", name=bc.A)).locator(cd("board-fold"))).to_have_count(0)

    c.locator(cd("board-fold")).click()

    expect_rows(tab, folded)
    expect(c.locator(cd("board-fold"))).to_have_attribute("aria-expanded", "false")
    expect(c.locator(cd("board-folded"))).to_have_text("2 children folded")

    c.locator(cd("board-fold")).click()

    expect_rows(tab, rows)
    expect(c.locator(cd("board-folded"))).to_have_count(0)
    expect(fold_all).to_have_text("Fold all")

    fold_all.click()

    expect_rows(tab, folded)
    expect(fold_all).to_have_text("Unfold all")

    fold_all.click()

    expect_rows(tab, rows)
    expect(fold_all).to_have_text("Fold all")

    for _ in range(3):
        tab.keyboard.press("j")
    expect(c).to_have_attribute("aria-current", "true")
    tab.keyboard.press("ArrowLeft")

    expect_rows(tab, folded)

    tab.keyboard.press("ArrowRight")

    expect_rows(tab, rows)


def test_accept_a_proposed_issue(server, isolated, tab):
    bc.seed(isolated)
    path = sf.state_path(isolated)
    before = sf.main(path)
    a = tab.locator(cd("board-row", name=bc.A))
    b = tab.locator(cd("board-row", name=bc.B))
    tab.goto(server.url(board_address()))
    expect_rows(tab, bc.BOARD[0].rows)

    expect(a.locator(cd("accept"))).to_have_count(0)
    expect(b.locator(cd("accept"))).to_contain_text("Accept")
    tab.keyboard.press("j")
    expect(a).to_have_attribute("aria-current", "true")
    tab.keyboard.press("a")

    expect(pf.toast(tab)).to_contain_text("Only a proposed issue is accepted; this one is todo.")
    assert sf.main(path) == before

    b.locator(cd("accept")).click()

    expect(pf.toast(tab)).to_contain_text(f"issues/{bc.B}.md: state proposed becomes todo")
    expect(b.locator(cd("issue-state"))).to_have_attribute("data-state", "todo")
    expect(b.locator(cd("accept"))).to_have_count(0)
    assert sf.file_at(path, f"issues/{bc.B}.md") == sf.issue(bc.TITLES[bc.B], state="todo", blocked_by=[bc.A])

    tab.goto(server.url(board_address(layout="state")))

    expect(tab.locator(cd("board-col", col="todo")).locator(cd("board-card", name=bc.B))).to_be_visible()
    expect(tab.locator(cd("board-col", col="proposed"))).to_have_attribute("data-n", "0")


def test_add_issue_existing_or_new_proposed(server, isolated, tab):
    bc.seed(isolated)
    path = sf.state_path(isolated)
    project = f"projects/{bc.P}.md"
    adding = pf.menu(tab, "add-issue")
    new = pf.dialog(tab, "project-issue")
    tab.goto(server.url(board_address()))
    expect_rows(tab, bc.BOARD[0].rows)

    tab.locator(cd("add-issue")).first.click()

    expect(adding).to_contain_text("Find an issue of any product, or type the title of a new one. The project's issues gain it at the end.")
    expect(adding.locator(cd("ck-find"))).to_be_focused()
    for name in (bc.C1, bc.C2, bc.L):
        expect(pf.choice(adding, name)).to_have_count(1)
    for name in (bc.A, bc.B, bc.C, bc.D):
        expect(pf.choice(adding, name)).to_have_count(0)
    adding.locator(cd("ck-find")).fill("c1")
    expect(adding.locator(cd("ck-choice"))).to_have_count(1)
    pf.choice(adding, bc.C1).click()

    expect(adding).to_have_count(0)
    expect(pf.toast(tab)).to_contain_text(f"{project}: issues gains {bc.C1}; the issue's own file does not change")
    assert sf.file_at(path, project) == sf.project("The board", issues=[bc.A, bc.B, bc.C, bc.D, bc.X, bc.C1], text="The brief of the board.")

    tab.keyboard.press("n")
    expect(adding).to_be_visible()
    adding.locator(cd("ck-find")).fill("A new part of the board")
    expect(adding.locator(cd("ck-new"))).to_contain_text("New issue: A new part of the board")
    expect(adding.locator(cd("ck-new"))).to_contain_text("created as proposed")
    adding.locator(cd("ck-new")).click()

    expect(new).to_contain_text("A new issue in this project")
    expect(new.locator(cd("field", field="title"))).to_have_value("A new part of the board")
    expect(new.locator(cd("field", field="product"))).to_have_value("1-coduck")
    expect(new.locator(cd("name-hint"))).to_have_text("Its name will be 8-a-new-part-of-the-board.")
    expect(new).to_contain_text("It is created as proposed: it shows on this board marked as proposed and never in the inbox, and it is accepted by giving it todo.")
    expect(new.locator(cd("dialog-ok"))).to_have_text("Create the issue")
    new.locator(cd("dialog-ok")).click()

    made = "8-a-new-part-of-the-board"
    expect(new).to_have_count(0)
    expect(pf.toast(tab)).to_contain_text(f"issues/{made}.md: a new issue in the state proposed, and {project} names it")
    assert sf.file_at(path, f"issues/{made}.md") == sf.issue("A new part of the board", state="proposed")
    assert sf.file_at(path, project) == sf.project("The board", issues=[bc.A, bc.B, bc.C, bc.D, bc.X, bc.C1, made], text="The brief of the board.")
    row = tab.locator(cd("board-row", name=made))
    expect(row.locator(cd("issue-state"))).to_have_attribute("data-state", "proposed")
    expect(row.locator(cd("accept"))).to_have_count(1)


# ==== the brief, the reviews, a project that cannot be read


def test_the_brief_shown_and_edited(server, example_state, tab):
    brief = tab.locator(cd("brief"))
    path = "projects/1-the-feed.md"
    before = pf.PROJECTS["1-the-feed"]
    tab.goto(server.url("/projects/1-the-feed?tab=brief"))

    expect(brief).to_contain_text(path)
    expect(brief.locator(cd("text-body"))).to_contain_text("Pins, reviews and the inbox in one panel.")
    expect(brief.locator(cd("text-body")).get_by_role("link", name="the search")).to_have_attribute("href", "/projects/3-the-search")
    expect(brief.locator(cd("text-edit"))).to_have_text("Edit")

    brief.locator(cd("text-edit")).click()
    expect(brief.locator(cd("text-input"))).to_have_value("Pins, reviews and the inbox in one panel.\n\nIt follows [the search](3-the-search.md).")
    brief.locator(cd("text-input")).fill("Not kept.")
    brief.locator(cd("text-cancel")).click()

    expect(brief.locator(cd("text-input"))).to_have_count(0)
    expect(brief.locator(cd("text-body"))).to_contain_text("Pins, reviews and the inbox in one panel.")
    assert sf.main(example_state.path) == example_state.version

    brief.locator(cd("text-edit")).click()
    brief.locator(cd("text-input")).fill("A new brief.\n\nIt names [the feed](1-the-feed.md).")
    brief.locator(cd("text-save")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: the text below the title changes")
    expect(brief.locator(cd("text-input"))).to_have_count(0)
    expect(brief.locator(cd("text-body"))).to_contain_text("A new brief.")
    expect(brief.locator(cd("text-body")).get_by_role("link", name="the feed")).to_have_attribute("href", "/projects/1-the-feed")
    header = before.split("# The feed\n")[0]
    assert pf.file_at(example_state, path) == f"{header}# The feed\n\nA new brief.\n\nIt names [the feed](1-the-feed.md).\n"

    example_state.commit({"projects/7-no-brief.md": sf.project("No brief")})
    tab.goto(server.url("/projects/7-no-brief?tab=brief"))

    expect(brief.locator(cd("text-body"))).to_have_text("The project has no brief yet. Edit writes one below its title.")


def test_the_reviews_tab_lists_names_as_not_here_and_can_be_removed(server, example_state, tab):
    named = tab.locator(cd("reviews-section", section="named"))
    through = tab.locator(cd("reviews-section", section="through"))
    tab.goto(server.url("/projects/3-the-search?tab=reviews"))

    expect(tab.locator(cd("project-tab", tab="reviews"))).to_have_attribute("data-n", "2")
    expect(named).to_contain_text("Named by the project")
    expect(named).to_have_attribute("data-n", "2")
    expect(tab.locator(cd("reviews-named"))).to_have_text("2 reviews named, none in this copy")
    pf.expect_names(named.locator(cd("review-ref")), ["5-a-review-in-another-copy", "6-the-search-route"])
    for name in ("5-a-review-in-another-copy", "6-the-search-route"):
        row = named.locator(cd("review-row", name=name))
        expect(row.locator(cd("review-ref"))).to_contain_text("not here")
        expect(row.locator(cd("review-remove"))).to_have_count(1)
    expect(named.locator(cd("add-review"))).to_have_count(1)
    expect(through).to_contain_text("Through its issues")
    expect(through).to_have_attribute("data-n", "0")
    expect(through.locator(cd("empty"))).to_have_text("No issue on the board names a review.")

    tab.goto(server.url("/projects/1-the-feed?tab=reviews"))

    expect(named.locator(cd("empty"))).to_have_text("The project names no review itself.")
    expect(through).to_have_attribute("data-n", "1")
    expect(through.locator(cd("review-ref", name="12-render-the-profile"))).to_contain_text("not here")
    expect(through.locator(cd("issue-ref", name="13-count-the-folded-rows"))).to_have_count(1)


def test_an_unreadable_project_shows_no_board(server, example_state, tab):
    head = tab.locator(cd("head", kind="project", name="6-no-state"))
    tab.goto(server.url("/projects/6-no-state"))

    box = tab.locator(cd("problem-box"))
    expect(box).to_contain_text("CoDuck cannot read projects/6-no-state.md. It uses none of its fields and offers no control that would rewrite its header.")
    expect(box).to_contain_text("Line 1: the header has no state")
    expect(box.locator(cd("raw"))).to_have_text(pf.NO_STATE_PROJECT.rstrip("\n"))
    expect(head.locator(cd("title"))).to_have_text("A project without a state")
    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "")
    expect(head.locator(cd("project-state"))).to_have_text("cannot be read")
    expect(tab.locator(cd("no-board"))).to_have_text("CoDuck shows none of the parts of a project whose file it cannot read, and offers no control that would rewrite it. The issues it names are still issues: they are found in the inbox, on their products and through the search.")
    for hook in ("project-tab", "list-bar", "board-row", "board-card", "add-issue", "title-edit", "pin", "project-close", "label-add", "text-edit"):
        expect(tab.locator(cd(hook))).to_have_count(0)

    head.locator(cd("project-state")).click()
    tab.wait_for_timeout(300)

    expect(pf.menu(tab, "project-state")).to_have_count(0)


# ==== the fixes after the outside reviews


def writes(page) -> list[str]:
    """Every write the page sends from now on, as its method and path."""
    sent: list[str] = []
    page.on("request", lambda request: sent.append(f"{request.method} {urlsplit(request.url).path}") if request.method != "GET" else None)
    return sent


def test_a_double_click_on_accept_accepts_once(server, isolated, tab):
    bc.seed(isolated)
    path = sf.state_path(isolated)
    before = sf.main(path)
    b = tab.locator(cd("board-row", name=bc.B))
    tab.goto(server.url(board_address()))
    expect_rows(tab, bc.BOARD[0].rows)
    sent = writes(tab)

    b.locator(cd("accept")).dblclick()

    expect(pf.toast(tab)).to_contain_text(f"issues/{bc.B}.md: state proposed becomes todo")
    expect(b.locator(cd("issue-state"))).to_have_attribute("data-state", "todo")
    tab.wait_for_timeout(1000)
    assert sent == [f"PUT /api/issues/{bc.B}/state"]
    assert sf.subjects(path, f"{before}..{sf.MAIN}") == [f"set state of issue {bc.B} to todo"]


def test_a_double_click_on_close_and_open_again_writes_once(server, example_state, tab):
    head = tab.locator(cd("head", kind="project", name=PINS))
    path = f"projects/{PINS}.md"
    tab.goto(server.url(f"/projects/{PINS}"))
    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "open")
    sent = writes(tab)

    head.locator(cd("project-close")).dblclick()

    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "closed")
    expect(pf.toast(tab)).to_contain_text(f"{path}: state open becomes closed")
    tab.wait_for_timeout(1000)
    assert sent == [f"PUT /api/projects/{PINS}/state"]

    sent.clear()
    head.locator(cd("project-reopen")).dblclick()

    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "open")
    expect(pf.toast(tab)).to_contain_text(f"{path}: state closed becomes open")
    tab.wait_for_timeout(1000)
    assert sent == [f"PUT /api/projects/{PINS}/state"]
    assert pf.subjects_since(example_state, example_state.version) == [f"set state of project {PINS} to open", f"set state of project {PINS} to closed"]


def test_the_brief_keeps_its_caret_through_a_refresh(server, example_state, tab):
    name = "1-the-feed"
    brief = tab.locator(cd("brief"))
    text = brief.locator(cd("text-input"))
    written = "Pins, reviews and the inbox in one panel.\n\nIt follows [the search](3-the-search.md)."
    tab.goto(server.url(f"/projects/{name}?tab=brief"))
    brief.locator(cd("text-edit")).click()
    expect(text).to_have_value(written)
    text.evaluate("(el) => { el.focus(); el.setSelectionRange(4, 4); }")

    example_state.commit({f"projects/{name}.md": pf.PROJECTS[name].replace("labels:\n  - page\n", "labels:\n  - page\n  - flaky\n")})

    expect(tab.locator(cd("fact-labels")).locator(cd("label", label="flaky"))).to_have_count(1)
    expect(text).to_be_focused()
    assert text.evaluate("(el) => [el.selectionStart, el.selectionEnd]") == [4, 4]
    tab.keyboard.type("X")
    expect(text).to_have_value(written[:4] + "X" + written[4:])


def test_enter_on_a_focused_control_of_the_board_is_the_controls(server, isolated, tab):
    bc.seed(isolated)
    c = tab.locator(cd("board-row", name=bc.C))
    tab.goto(server.url(board_address()))
    expect_rows(tab, bc.BOARD[0].rows)
    tab.keyboard.press("j")
    expect(tab.locator(cd("board-row", name=bc.A))).to_have_attribute("aria-current", "true")

    c.locator(cd("board-fold")).focus()
    tab.keyboard.press("Enter")

    expect(c.locator(cd("board-fold"))).to_have_attribute("aria-expanded", "false")
    expect(tab.locator(cd("board-row", name=bc.C2))).to_have_count(0)
    assert urlsplit(tab.url).path == f"/projects/{bc.P}"


def test_a_card_shows_its_problems_as_its_row_does(server, example_state, tab):
    folding = "12-fold-the-feed-sections"
    tab.goto(server.url("/projects/1-the-feed"))

    mark = tab.locator(cd("board-row", name=folding)).locator(cd("problems-mark"))
    expect(mark).to_have_text("1 problem")
    expect(mark).to_have_attribute("data-n", "1")

    tab.goto(server.url("/projects/1-the-feed?layout=state"))

    mark = tab.locator(cd("board-card", name=folding)).locator(cd("problems-mark"))
    expect(mark).to_have_text("1 problem")
    expect(mark).to_have_attribute("data-n", "1")


def test_an_unknown_state_in_the_address_of_the_board_falls_back_to_open(server, isolated, tab):
    bc.seed(isolated)

    tab.goto(server.url(board_address("?state=bogus")))

    expect_rows(tab, bc.BOARD[0].rows)
    expect(board_bar(tab).locator(cd("bar-state", value="open"))).to_have_attribute("aria-pressed", "true")
    pf.until(lambda: query(tab) == {}, what="the address without the unknown state")


def test_the_keys_s_enter_and_arrow_left_on_the_board(server, isolated, tab):
    bc.seed(isolated)
    tab.goto(server.url(board_address("?state=all")))
    expect_rows(tab, EVERY.rows)

    tab.keyboard.press("j")
    expect(tab.locator(cd("board-row", name=bc.A))).to_have_attribute("aria-current", "true")
    tab.keyboard.press("s")

    expect(pf.menu(tab, "issue-state")).to_be_visible()
    expect(pf.choice(pf.menu(tab, "issue-state"), "todo")).to_have_attribute("aria-checked", "true")

    tab.keyboard.press("Escape")
    expect(pf.menu(tab, "issue-state")).to_have_count(0)
    for _ in range(3):
        tab.keyboard.press("j")
    expect(tab.locator(cd("board-row", name=bc.C1))).to_have_attribute("aria-current", "true")
    tab.keyboard.press("ArrowLeft")

    expect(tab.locator(cd("board-row", name=bc.C))).to_have_attribute("aria-current", "true")
    expect(tab.locator(cd("board-row", name=bc.C1))).to_have_count(1)

    tab.keyboard.press("Enter")

    tab.wait_for_url(server.url(f"/issues/{bc.C}"))


# ==== the second round of fixes

WATCH = "/api/state/watch"
SEARCH = "3-the-search"


def test_a_redraw_keeps_the_focus_on_the_tab_that_had_it(server, example_state, tab):
    reviews = tab.locator(cd("project-tab", tab="reviews"))
    named = tab.locator(cd("reviews-section", section="named"))
    tab.goto(server.url(f"/projects/{SEARCH}?tab=reviews"))
    expect(named).to_have_attribute("data-n", "2")

    reviews.focus()
    example_state.commit({f"projects/{SEARCH}.md": pf.PROJECTS[SEARCH].replace("  - 6-the-search-route\n", "  - 6-the-search-route\n  - 8-a-third-review\n")})

    expect(named).to_have_attribute("data-n", "3")
    expect(reviews).to_be_focused()


def test_a_write_whose_watch_never_answers_ends_and_frees_its_control(server, example_state, tab):
    head = tab.locator(cd("head", kind="project", name=PINS))
    path = f"projects/{PINS}.md"
    # The page's limit is a timer of its own, which the fake clock lets pass at once.
    tab.clock.install()
    tab.goto(server.url(f"/projects/{PINS}"))
    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "open")
    armed = {"on": False}

    def the_watch_after_the_write(method: str, url: str) -> bool:
        if method == "PUT":
            armed["on"] = True
            return False
        return armed["on"] and WATCH in url

    held = pf.hold(tab, the_watch_after_the_write)

    head.locator(cd("project-close")).click()
    pf.until(lambda: tab.evaluate("true") and held.seen == 1, what="the watch after the write asked")
    tab.clock.fast_forward(20_000)

    expect(pf.toast(tab)).to_contain_text(f"{path}: state open becomes closed")
    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "closed")

    head.locator(cd("project-reopen")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: state closed becomes open")
    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "open")

    example_state.commit({path: pf.PROJECTS[PINS].replace("# Pins on the box\n", "# Pins kept on the box\n")})

    expect(head.locator(cd("title"))).to_have_text("Pins kept on the box")


def test_a_projects_page_draws_beside_pins_that_cannot_be_read_and_its_pin_says_why(server, example_state, isolated, tab):
    path = isolated.state / "coduck" / "pins.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"format": 2, "projects": ["1-the-feed"]}')
    head = tab.locator(cd("head", kind="project", name="1-the-feed"))

    tab.goto(server.url("/projects/1-the-feed"))

    expect(head.locator(cd("title"))).to_have_text("The feed")
    expect(tab.locator(cd("read-failed"))).to_have_count(0)
    expect(tab.locator(cd("board-row", name="9-pin-from-the-keyboard"))).to_be_visible()

    head.locator(cd("pin")).click()

    expect(pf.toast(tab)).to_contain_text(f"the pins file {path} holds what this version cannot read; move it away")
    assert path.read_text() == '{"format": 2, "projects": ["1-the-feed"]}'


# ==== the third round of fixes

FEED = "1-the-feed"
OLD = "4-old-work"


def test_a_brief_save_refused_after_a_change_of_tab_says_so_with_the_path(server, example_state, tab):
    path = f"projects/{FEED}.md"
    brief = tab.locator(cd("brief"))
    tab.goto(server.url(f"/projects/{FEED}?tab=brief"))
    brief.locator(cd("text-edit")).click()
    expect(brief.locator(cd("text-input"))).to_be_visible()
    pf.hold(tab, lambda method, url: WATCH in url, count=1_000)
    brief.locator(cd("text-input")).fill("Mine, written in the brief.")
    theirs = pf.PROJECTS[FEED].replace("Pins, reviews and the inbox in one panel.", "Theirs, written by another hand.")
    example_state.commit({path: theirs})
    save = pf.hold(tab, lambda method, url: method == "PUT" and f"/api/projects/{FEED}/text" in url)

    brief.locator(cd("text-save")).click()
    pf.until(lambda: tab.evaluate("true") and save.seen == 1, what="the save on its way")
    tab.locator(cd("project-tab", tab="board")).click()
    expect(brief).to_have_count(0)
    save.release()

    expect(pf.toast(tab)).to_contain_text(path)
    expect(pf.toast(tab)).to_contain_text("another text")
    assert pf.file_at(example_state, path) == theirs


def test_of_the_two_open_again_the_one_that_had_the_focus_keeps_it(server, example_state, tab):
    head = tab.locator(cd("head", kind="project", name=OLD))
    reopen = head.locator(cd("project-reopen"))
    tab.goto(server.url(f"/projects/{OLD}"))
    expect(tab.locator(cd("closed-notice")).locator(cd("project-reopen"))).to_be_visible()

    reopen.focus()
    example_state.commit({f"projects/{OLD}.md": pf.PROJECTS[OLD].replace("# Old work\n", "# Old work, kept\n")})

    expect(head.locator(cd("title"))).to_have_text("Old work, kept")
    expect(reopen).to_be_focused()


def test_a_change_that_ran_out_of_time_says_it_may_have_been_written(server, example_state, tab):
    head = tab.locator(cd("head", kind="project", name=PINS))
    # The page's limit is a timer of its own, which the fake clock lets pass at once.
    tab.clock.install()
    tab.goto(server.url(f"/projects/{PINS}"))
    expect(head.locator(cd("project-state"))).to_have_attribute("data-state", "open")
    held = pf.hold(tab, lambda method, url: method == "PUT" and f"/api/projects/{PINS}/state" in url)

    head.locator(cd("project-close")).click()
    pf.until(lambda: tab.evaluate("true") and held.seen == 1, what="the change on its way")
    tab.clock.fast_forward(20_000)

    expect(pf.toast(tab)).to_contain_text("the server did not answer within 20 seconds; if this was a change, it may have been written")
