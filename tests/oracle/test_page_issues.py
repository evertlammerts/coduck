"""The Issues page on the example state: every readable issue outside the inbox, in a project or in none, in one order
by latest activity with the closed ones behind Closed, a row's state menu, New issue and its states, the inbox
button, and an issue CoDuck cannot read in no list; through the page's data-cd hooks."""

import re
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import statefixtures as sf
import storedfixtures as st
from conftest import REVIEWER
from pagefixtures import cd

STATES = ["inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled"]
# The open issues outside the inbox, the latest activity first: the three changed later, then the others newest first.
OPEN = [
    "22-draw-the-board",
    "17-write-the-readme-of-duckling",
    "39-links-in-the-text",
    "28-children-loop-b",
    "27-children-loop-a",
    "26-keys-for-the-board",
    "25-a-dark-theme",
    "24-show-the-names-of-reviews",
    "23-the-server-answers-the-feed",
    "21-loop-b",
    "20-loop-a",
    "19-move-the-cog",
    "18-a-label-nobody-offers",
    "16-a-lock-for-the-pins-file",
    "15-search-titles-and-names",
    "14-keep-the-pins-in-a-file",
    "13-count-the-folded-rows",
    "12-fold-the-feed-sections",
    "11-split-the-search-route",
    "10-a-tile-for-a-pin-of-no-project",
    "9-pin-from-the-keyboard",
]
# Each issue was written an hour after the one before it, in the order of its id.
OPEN_BY_CREATED = sorted(OPEN, key=lambda name: int(name.split("-", 1)[0]), reverse=True)
CLOSED = [
    "38-the-old-badge",
    "37-a-second-cog",
    "36-drag-the-pins",
    "35-keep-a-database",
    "34-a-search-index",
    "33-the-feed-button",
    "32-a-readme-for-coduck",
    "31-the-command",
    "30-the-review-list",
    "29-the-first-page",
]
COUNT = "31 issues"
LABEL_ISSUE = "18-a-label-nobody-offers"
# The commit of the example state that changed 17-write-the-readme-of-duckling last: the second of LATER.
CHANGED_17 = pf.FIRST_ISSUE + len(pf.ISSUES) + 1


def expect_rows(page, expected: list[str]) -> None:
    """Waits until Everything else shows exactly these rows, in their order, and Starred none."""
    pf.expect_sections(page, [], expected)


def first_row(page):
    return pf.section(page, pf.REST).locator(cd("issue-row")).first


def state_button(page, which: str):
    return pf.bar(page, "issues").locator(cd("bar-state", value=which))


def row(page, name: str):
    return page.locator(cd("issue-row", name=name))


def test_issues_lists_every_readable_issue_outside_the_inbox(server, example_state, tab):
    tab.goto(server.url("/issues"))

    expect(tab.locator(cd("page-title"))).to_have_text("Issues")
    expect(tab.locator(cd("page-count"))).to_have_text(COUNT)
    expect_rows(tab, OPEN)
    for name in pf.INBOX:
        expect(row(tab, name)).to_have_count(0)
    pf.expect_names(row(tab, "13-count-the-folded-rows").locator(cd("project-ref")), ["1-the-feed"])
    expect(row(tab, "13-count-the-folded-rows").locator(cd("project-ref"))).to_have_text("The feed")
    cog = row(tab, "19-move-the-cog")
    expect(cog.locator(cd("row-title"))).to_have_text("Move the cog to the right")
    expect(cog.locator(cd("row-title"))).to_have_attribute("href", "/issues/19-move-the-cog")
    expect(cog.locator(cd("num"))).to_have_text("19")
    expect(cog.locator(cd("product-pill"))).to_have_text("CoDuck")
    expect(cog.locator(cd("product-pill"))).to_have_attribute("href", "/products/1-coduck")
    expect(cog.locator(cd("issue-state"))).to_have_attribute("data-state", "todo")
    expect(row(tab, LABEL_ISSUE).locator(cd("label", label="p1"))).to_have_attribute("data-stray", "1")
    expect(row(tab, "20-loop-a").locator(cd("blocked-mark"))).to_have_count(0)
    expect(row(tab, "27-children-loop-a").locator(cd("children-mark"))).to_have_count(0)
    expect(row(tab, "17-write-the-readme-of-duckling").locator(cd("when")).locator(cd("time"))).to_have_attribute("datetime", pf.at(CHANGED_17))

    state_button(tab, "closed").click()

    expect_rows(tab, CLOSED)


def test_the_states_count_and_the_closed_are_hidden(server, example_state, tab):
    rest = pf.section(tab, pf.REST)
    tab.goto(server.url("/issues"))

    expect_rows(tab, OPEN)
    expect(state_button(tab, "open")).to_have_attribute("data-n", "21")
    expect(state_button(tab, "closed")).to_have_attribute("data-n", "10")
    expect(state_button(tab, "all")).to_have_attribute("data-n", "31")
    expect(rest).to_have_attribute("data-n", "21")
    expect(rest).to_contain_text("21 issues")
    expect(tab.locator(cd("list-group"))).to_have_count(0)
    for closed in ("complete", "cancelled"):
        expect(tab.locator(cd("issue-row", state=closed))).to_have_count(0)

    state_button(tab, "closed").click()

    expect_rows(tab, CLOSED)
    expect(rest).to_contain_text("10 issues")
    expect(state_button(tab, "closed")).to_have_attribute("aria-pressed", "true")

    tab.goto(server.url("/issues?sort=created"))

    expect_rows(tab, OPEN_BY_CREATED)


def test_a_rows_state_menu_sets_the_state(server, example_state, tab):
    menu = pf.menu(tab, "issue-state")
    tab.goto(server.url("/issues"))
    expect_rows(tab, OPEN)
    before = example_state.version

    row(tab, LABEL_ISSUE).locator(cd("issue-state")).click()

    expect(menu).to_be_visible()
    expect(menu).to_contain_text("The state, in the issue's header. Choosing one commits at once.")
    assert menu.locator(cd("ck-choice")).evaluate_all("(found) => found.map((el) => el.dataset.value)") == STATES
    expect(pf.choice(menu, "todo")).to_have_attribute("aria-checked", "true")
    expect(pf.choice(menu, "paused")).to_have_attribute("aria-checked", "false")
    expect(pf.choice(menu, "in progress")).to_contain_text("Someone works on it")

    pf.choice(menu, "in progress").click()

    expect(pf.toast(tab)).to_have_text(f"issues/{LABEL_ISSUE}.md: state todo becomes in progress")
    expect(menu).to_have_count(0)
    expect(row(tab, LABEL_ISSUE)).to_have_attribute("data-state", "in progress")
    expect(first_row(tab)).to_have_attribute("data-name", LABEL_ISSUE)
    assert pf.file_at(example_state, f"issues/{LABEL_ISSUE}.md") == sf.issue("A label that nobody offers", state="in progress", labels=["p1"])
    assert pf.subjects_since(example_state, before) == [f"set state of issue {LABEL_ISSUE} to in progress"]
    newest = sf.log(example_state.path)[0]
    assert (newest.author_name, st.without_action_trailer(g.trailers(example_state.path, newest.sha))[0]) == (REVIEWER, "Role: reviewer")

    row(tab, "19-move-the-cog").locator(cd("issue-state")).click()
    pf.choice(menu, "complete").click()

    expect(pf.toast(tab)).to_have_text("issues/19-move-the-cog.md: state todo becomes complete")
    expect(row(tab, "19-move-the-cog")).to_have_count(0)
    expect(state_button(tab, "closed")).to_have_attribute("data-n", "11")
    expect(state_button(tab, "open")).to_have_attribute("data-n", "20")


def test_new_issue_is_todo_unless_chosen_and_inbox_goes_to_the_inbox(server, example_state, tab):
    form = pf.dialog(tab, "new-issue")

    def field(name: str):
        return form.locator(cd("field", field=name))

    tab.goto(server.url("/issues"))
    expect_rows(tab, OPEN)
    before = example_state.version

    tab.locator(cd("new-issue")).click()

    expect(form).to_be_visible()
    expect(form).to_contain_text("New issue")
    expect(field("product")).to_have_value("1-coduck")
    expect(field("state")).to_have_value("todo")
    expect(form.locator(cd("name-hint"))).to_have_text("Its name is made from the title, and never changes after.")
    expect(form).to_contain_text("One in the state inbox goes to the inbox instead of this list; to report something, use the inbox.")
    expect(form.locator(cd("dialog-ok"))).to_have_text("Create the issue")

    form.locator(cd("dialog-ok")).click()

    expect(form.locator(cd("ck-error"))).to_have_text("An issue needs a title.")
    expect(form).to_be_visible()
    assert sf.main(example_state.path) == before

    field("title").fill("Sort the groups by hand")

    expect(form.locator(cd("name-hint"))).to_have_text("Its name will be 40-sort-the-groups-by-hand. The name never changes; the title can.")

    field("text").fill("Drag a group to its place.")
    form.locator(cd("dialog-ok")).click()

    expect(form).to_have_count(0)
    expect(pf.toast(tab)).to_have_text("issues/40-sort-the-groups-by-hand.md: a new issue in the state todo")
    expect(first_row(tab)).to_have_attribute("data-name", "40-sort-the-groups-by-hand")
    assert pf.file_at(example_state, "issues/40-sort-the-groups-by-hand.md") == sf.issue("Sort the groups by hand", state="todo", text="Drag a group to its place.")
    assert pf.subjects_since(example_state, before) == ["create issue 40-sort-the-groups-by-hand"]

    tab.locator(cd("new-issue")).click()
    field("product").select_option("2-coduck")
    field("state").select_option("inbox")
    field("title").fill("Reported from the list")
    form.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_have_text("issues/41-reported-from-the-list.md: a new issue in the state inbox")
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "9")
    expect(row(tab, "41-reported-from-the-list")).to_have_count(0)
    assert pf.file_at(example_state, "issues/41-reported-from-the-list.md") == sf.issue("Reported from the list", product="2-coduck")


def test_the_inbox_button(server, example_state, tab):
    button = tab.locator(cd("inbox-button"))
    tab.goto(server.url("/issues"))

    expect(button).to_contain_text("The inbox")
    expect(button).to_contain_text(str(len(pf.INBOX)))
    expect(button).to_have_attribute("data-n", str(len(pf.INBOX)))
    expect(button).to_have_attribute("href", "/inbox")
    expect(button).to_have_attribute("title", "What nobody has triaged yet")

    button.click()

    tab.wait_for_url(server.url("/inbox"))


@pytest.mark.parametrize("address", ["/issues", "/issues?state=closed", "/issues?q=state", "/issues?q=without"])
def test_an_unreadable_issue_is_in_no_list(address, server, example_state, tab):
    tab.goto(server.url(address))

    expect(state_button(tab, "open")).to_have_attribute("data-n", re.compile(r"^\d+$"))
    expect(tab.locator(cd("page-count"))).to_have_text(COUNT)
    expect(row(tab, "i1-no-state")).to_have_count(0)
    expect(tab.locator(cd("issue-state", state=""))).to_have_count(0)


# ==== the fixes after the outside reviews


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


def test_under_no_product_is_a_value_of_the_product_facet(server, example_state, tab):
    example_state.commit({"issues/40-an-issue-of-no-product.md": sf.issue("An issue of no product", product="9-gone", state="todo")})
    tab.goto(server.url("/issues"))
    expect(row(tab, "40-an-issue-of-no-product")).to_be_visible()

    none = pf.facet_value(tab, "product", "none")
    expect(none).to_contain_text("Under no product")
    expect(none).to_have_attribute("data-n", "1")
    none.click()

    expect_rows(tab, ["40-an-issue-of-no-product"])
    pf.until(lambda: query(tab).get("product") == ["none"], what="product=none in the address")
    assert pf.chosen(tab, "product") == ["none"]

    tab.reload()

    expect_rows(tab, ["40-an-issue-of-no-product"])


def test_an_unknown_state_in_the_address_falls_back_to_open(server, example_state, tab):
    tab.goto(server.url("/issues?state=bogus&label=page"))

    expect(state_button(tab, "open")).to_have_attribute("aria-pressed", "true")
    expect_rows(tab, ["22-draw-the-board", "25-a-dark-theme", "13-count-the-folded-rows", "12-fold-the-feed-sections", "9-pin-from-the-keyboard"])
    pf.until(lambda: query(tab) == {"label": ["page"]}, what="the address without the unknown state")


def test_new_issue_after_a_failed_read_says_so_and_leaves_the_page(server, example_state, tab):
    tab.goto(server.url("/issues"))
    expect_rows(tab, OPEN)
    failed = pf.fail(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/issues", count=50)

    example_state.commit({"issues/40-a-later-one.md": sf.issue("A later one", state="todo")})
    pf.until(lambda: tab.evaluate("true") and len(failed) > 0, timeout=15, what="the page reading the rows again")
    tab.locator(cd("new-issue")).click()

    expect(pf.toast(tab)).to_contain_text("the state repository could not be read")
    expect(pf.dialog(tab, "new-issue")).to_have_count(0)
    expect_rows(tab, OPEN)


# ==== the second round of fixes


def test_a_held_j_moves_the_cursor_on(server, example_state, tab):
    current = tab.locator(f'{cd("issue-row")}[aria-current="true"]')
    tab.goto(server.url("/issues"))
    expect_rows(tab, OPEN)

    for _ in range(4):
        tab.keyboard.down("j")
    tab.keyboard.up("j")

    expect(row(tab, OPEN[3])).to_have_attribute("aria-current", "true")
    expect(current).to_have_count(1)


def no_focus_on_press(control) -> None:
    """Makes a press on the control leave the focus where it was, as a click does on a button in Safari and in
    Firefox on macOS."""
    control.evaluate("(el) => el.addEventListener('mousedown', (e) => e.preventDefault())")


def test_escape_gives_the_focus_to_the_button_whose_press_opened_the_menu(server, example_state, tab):
    tab.goto(server.url("/issues"))
    expect_rows(tab, OPEN)
    state = row(tab, LABEL_ISSUE).locator(cd("issue-state"))
    sort = pf.bar(tab, "issues").locator(cd("bar-menu", menu="sort"))

    for control, which in ((state, "issue-state"), (sort, "sort")):
        no_focus_on_press(control)
        control.click()
        expect(pf.menu(tab, which)).to_be_visible()

        tab.keyboard.press("Escape")

        expect(pf.menu(tab, which)).to_have_count(0)
        expect(control).to_be_focused()


# ==== the third round of fixes


def test_the_state_pill_of_a_row_keeps_the_focus_when_another_writer_changes_the_state(server, example_state, tab):
    state = row(tab, LABEL_ISSUE).locator(cd("issue-state"))
    tab.goto(server.url("/issues"))
    expect_rows(tab, OPEN)

    state.focus()
    server.put(f"/api/issues/{LABEL_ISSUE}/state", {"value": "in progress"}).expect_ok()

    expect(state).to_have_attribute("data-state", "in progress")
    expect(state).to_be_focused()


def test_a_press_on_the_pill_redrawn_with_another_state_closes_its_menu(server, example_state, tab):
    state = row(tab, LABEL_ISSUE).locator(cd("issue-state"))
    states = pf.menu(tab, "issue-state")
    tab.goto(server.url("/issues"))
    expect_rows(tab, OPEN)

    state.click()
    expect(states).to_be_visible()
    server.put(f"/api/issues/{LABEL_ISSUE}/state", {"value": "paused"}).expect_ok()
    expect(state).to_have_attribute("data-state", "paused")

    state.click()

    expect(states).to_have_count(0)


def test_escape_after_a_redraw_gives_the_focus_to_the_menus_button_as_drawn_now(server, example_state, tab):
    made = "40-written-while-the-sort-was-open"
    sort = pf.bar(tab, "issues").locator(cd("bar-menu", menu="sort"))
    tab.goto(server.url("/issues"))
    expect_rows(tab, OPEN)
    sort.click()
    expect(pf.menu(tab, "sort")).to_be_visible()
    drawn = sort.element_handle()

    example_state.commit({f"issues/{made}.md": sf.issue("Written while the sort was open", state="todo", labels=["page"])})
    expect(row(tab, made)).to_be_visible()
    assert drawn.evaluate("(el) => !el.isConnected")

    tab.keyboard.press("Escape")

    expect(pf.menu(tab, "sort")).to_have_count(0)
    expect(sort).to_be_focused()
