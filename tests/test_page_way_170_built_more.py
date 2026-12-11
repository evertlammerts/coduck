"""The way back and the views of 1.7.0 where the tests of their rules leave a case open: an origin whose label starts
"The feed: " but whose shape is this version's is read, since a project or a view may be so named; a row of an issue's
section that leads nowhere is no row of its origin; the way back to an issue marks the row of the section its label
names; a click with a modifier on an issue's row records nothing; after an unpin on Home the focus goes to the next
view's pin in the page's order, past its section; and while a read of the views fails, the pin and the pencil of each
view drawn from an earlier read are off, saying why, on Home and at a list's pinned view, rule 7.7 as the coordinator
ruled it."""

import json
import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Locator, Page, expect

import listcases as cases
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

ORIGIN = "coduck.origin"
FOCUSED = "(selector) => !!document.activeElement && document.activeElement.matches(selector)"
VIEWS_DOWN = "the pins are down for a moment"
OFF = f"CoDuck could not read the pinned views: {VIEWS_DOWN}"


def way(page: Page) -> Locator:
    return page.locator(cd("way-back"))


def back(page: Page) -> Locator:
    return way(page).locator(cd("back"))


def expect_walk(page: Page, label: str, at: int, of: int) -> None:
    expect(back(page)).to_have_text(label)
    expect(way(page).locator(cd("walk"))).to_have_attribute("data-at", str(at))
    expect(way(page).locator(cd("walk"))).to_have_attribute("data-of", str(of))


def side_row(page: Page, which: str, name: str) -> Locator:
    return page.locator(cd("side", side=which)).locator(cd("side-row", name=name))


def side_link(page: Page, which: str, name: str) -> Locator:
    return side_row(page, which, name).locator(f'a[href="/issues/{name}"]').first


# ==== rule 2.8 as built: the shape decides, not the label


BOARD_NAME, FIRST, SECOND = "1-the-feed", "1-draw-the-rows", "2-count-the-rows"
FEED_BOARD = {
    f"projects/{BOARD_NAME}.md": sf.project("The feed", issues=[FIRST, SECOND]),
    f"issues/{FIRST}.md": sf.issue("Draw the rows", state="todo"),
    f"issues/{SECOND}.md": sf.issue("Count the rows", state="todo"),
}


def test_an_origin_whose_label_starts_the_feed_and_has_no_feed_is_read(server, isolated, tab):
    sf.seed(isolated, rp.PRODUCTS | FEED_BOARD)
    tab.goto(server.url(f"/projects/{BOARD_NAME}"))
    pf.expect_names(tab.locator(cd("board-row")), [FIRST, SECOND])

    tab.locator(cd("board-row", name=SECOND)).locator(cd("row-title")).click()

    tab.wait_for_url(server.url(f"/issues/{SECOND}"))
    expect_walk(tab, "The feed: board", 2, 2)

    for planted in (
        {"label": "The feed: board", "href": f"/projects/{BOARD_NAME}", "kind": "issue", "rows": [FIRST, SECOND], "section": None, "feed": None},
        {"label": "The feed: board", "href": f"/projects/{BOARD_NAME}", "kind": "issue", "rows": [FIRST, SECOND], "section": None},
    ):
        tab.evaluate("([key, value]) => sessionStorage.setItem(key, value)", [ORIGIN, json.dumps(planted)])
        tab.reload()

        expect_walk(tab, "The feed: board", 2, 2)


# ==== rule 6.5 as ruled: a row that leads nowhere is no row of the origin


HUB, KID_A, KID_B, GONE_KID, BLOCKER = "1-split-the-page", "2-draw-the-head", "3-draw-the-column", "9-no-such-issue", "4-read-the-pins"
HUBBED = {
    f"issues/{HUB}.md": sf.issue("Split the page", state="todo", children=[KID_A, GONE_KID, KID_B], blocked_by=[BLOCKER]),
    f"issues/{KID_A}.md": sf.issue("Draw the head", state="todo"),
    f"issues/{KID_B}.md": sf.issue("Draw the column", state="todo"),
    f"issues/{BLOCKER}.md": sf.issue("Read the pins", state="todo"),
}


def test_a_row_that_leads_nowhere_is_no_row_of_the_origin_and_the_way_back_marks_the_row_of_its_section(server, isolated, tab):
    sf.seed(isolated, rp.PRODUCTS | HUBBED)
    hub = server.url(f"/issues/{HUB}")
    tab.goto(hub)
    pf.expect_names(tab.locator(cd("side", side="children")).locator(cd("side-row")), [KID_A, GONE_KID, KID_B])

    side_link(tab, "children", KID_B).click()

    tab.wait_for_url(server.url(f"/issues/{KID_B}"))
    expect_walk(tab, "Issue 1: children", 2, 2)
    expect(way(tab).locator(cd("walk-prev"))).to_have_attribute("href", f"/issues/{KID_A}")

    back(tab).click()

    tab.wait_for_url(hub)
    marked = side_row(tab, "children", KID_B)
    expect(marked).to_have_attribute("aria-current", "true")
    expect(marked).to_be_in_viewport()
    expect(tab.locator('[data-cd=side-row][aria-current="true"]')).to_have_count(1)

    side_link(tab, "blocked-by", BLOCKER).click()

    tab.wait_for_url(server.url(f"/issues/{BLOCKER}"))
    expect_walk(tab, "Issue 1: blocked by", 1, 1)

    back(tab).click()

    tab.wait_for_url(hub)
    expect(side_row(tab, "blocked-by", BLOCKER)).to_have_attribute("aria-current", "true")
    expect(tab.locator('[data-cd=side-row][aria-current="true"]')).to_have_count(1)


def test_a_click_with_a_modifier_on_an_issues_row_records_nothing(server, isolated, tab):
    sf.seed(isolated, rp.PRODUCTS | HUBBED)
    tab.goto(server.url("/issues"))
    shown = rp.section(tab, "rest").locator(cd("issue-row"))
    expect(shown).to_have_count(4)
    names = shown.evaluate_all(pf.NAMES)
    shown.locator(f'xpath=self::*[@data-name="{KID_A}"]').locator(cd("row-title")).click()
    tab.wait_for_url(server.url(f"/issues/{KID_A}"))
    expect_walk(tab, "Issues", names.index(KID_A) + 1, 4)
    tab.goto(server.url(f"/issues/{HUB}"))
    expect(side_link(tab, "children", KID_B)).to_be_visible()

    for click in (lambda link: link.click(modifiers=["ControlOrMeta"]), lambda link: link.click(button="middle")):
        with tab.context.expect_page() as opening:
            click(side_link(tab, "children", KID_B))
        opening.value.close()

    tab.goto(server.url(f"/issues/{KID_A}"))

    expect_walk(tab, "Issues", names.index(KID_A) + 1, 4)


# ==== rule 8.8 as ruled: the next view in the page's order, past its section


def test_after_an_unpin_on_home_the_focus_goes_to_the_next_views_pin_in_the_next_section(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "reviews", "Page reviews", "label=page")
    pf.pin_view(server, "issues", "Core issues", "label=core")
    tab.goto(server.url("/"))
    expect(tab.locator(cd("home-list", list="view"))).to_have_count(2)

    tab.locator(cd("home-list", list="view", name="Page reviews")).locator(cd("view-unpin")).click()

    expect(tab.locator(cd("home-list", list="view"))).to_have_count(1)
    pin = '[data-cd="home-list"][data-name="Core issues"] [data-cd="list-head"] [data-cd="view-unpin"]'
    pf.until(lambda: tab.evaluate(FOCUSED, pin), what="the focus on the pin of the view in the next section")


# ==== rule 7.7 as ruled: the controls of a view drawn from an earlier read are off while the read fails


def views_failing(page: Page) -> dict:
    """Answers every read of the views with a failure while the switch it gives is on; counts them in tried."""
    switch = {"on": False, "tried": 0}

    def handle(route) -> None:
        if not switch["on"]:
            route.continue_()
            return
        switch["tried"] += 1
        route.fulfill(status=503, content_type="application/json", body=json.dumps({"error": VIEWS_DOWN}))

    page.route(lambda url: urlsplit(url).path == "/api/pins/views", handle)
    return switch


def test_while_a_read_of_the_views_fails_home_keeps_them_with_their_pin_and_pencil_off(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", "Core issues", "label=core")
    switch = views_failing(tab)
    tab.goto(server.url("/"))
    head = tab.locator(cd("home-list", list="view", name="Core issues")).locator(cd("list-head"))
    expect(head.locator(cd("view-unpin"))).to_be_enabled()
    switch["on"] = True

    server.put(f"/api/pins/{cases.PROJECT}", {}).expect_ok()

    expect(tab.locator(cd("home-project", name=cases.PROJECT))).to_be_visible()
    rp.pumped(tab, lambda: switch["tried"] >= 1, what="the views read again")
    for hook in ("view-unpin", "view-rename"):
        expect(head.locator(cd(hook))).to_be_disabled()
        expect(head.locator(cd(hook))).to_have_attribute("title", OFF)
    expect(head.locator(cd("list-open"))).to_have_attribute("href", "/issues?label=core")

    switch["on"] = False
    server.delete(f"/api/pins/{cases.PROJECT}").expect_ok()

    expect(head.locator(cd("view-unpin"))).to_be_enabled()
    expect(head.locator(cd("view-unpin"))).to_have_attribute("title", "Unpin the view Core issues")
    expect(head.locator(cd("view-rename"))).to_have_attribute("title", "Rename the view")


def test_while_a_read_of_the_views_fails_a_list_keeps_its_view_with_pinned_and_the_pencil_off(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", "Core issues", "label=core")
    switch = views_failing(tab)
    tab.goto(server.url("/issues?label=core"))
    pin = pf.view_pin(tab)
    pencil = tab.locator(f'{cd("page-count")} + {cd("view-rename")}')
    expect(pin).to_have_text("Pinned")
    expect(pencil).to_be_enabled()
    switch["on"] = True

    server.put(f"/api/pins/{cases.PROJECT}", {}).expect_ok()

    rp.pumped(tab, lambda: switch["tried"] >= 1, what="the views read again")
    expect(pencil).to_be_disabled()
    expect(pencil).to_have_attribute("title", OFF)
    expect(pin).to_have_text("Pinned")
    expect(pin).to_be_disabled()
    expect(pin).to_have_attribute("title", OFF)
    expect(tab.locator(cd("page-count"))).to_have_text("the pinned view Core issues")


# ==== rule 2.10 beside 7.5: the toast of an unpin offers Undo, and Undo says nothing more


def test_undo_of_an_unpin_on_home_puts_the_view_back_with_no_toast_of_its_own(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", "Core issues", "label=core")
    tab.goto(server.url("/"))
    tab.locator(cd("home-list", list="view", name="Core issues")).locator(cd("view-unpin")).click()
    expect(pf.toast(tab)).to_have_text(re.compile(r"^Unpinned the view Core issues\.\s*Undo$"))

    pf.toast(tab).locator(cd("toast-undo")).click()

    expect(tab.locator(cd("home-list", list="view", name="Core issues"))).to_have_count(1)
    expect(pf.toast(tab)).not_to_have_class(re.compile(r"\bshow\b"))
    assert pf.views_of(server) == [{"name": "Core issues", "page": "issues", "query": "label=core"}]


# ==== the outside round: the rename dialog, the mark of the way back and Pin this view while the views fail


def two_views_on_home(isolated, server, tab) -> None:
    cases.seed(isolated)
    pf.pin_view(server, "issues", "Core issues", "label=core")
    pf.pin_view(server, "issues", "Paused work", "q=pause")
    tab.goto(server.url("/"))
    expect(tab.locator(cd("home-list", list="view"))).to_have_count(2)


def pencil_on_home(tab: Page, name: str) -> Locator:
    return tab.locator(cd("home-list", list="view", name=name)).locator(cd("list-head")).locator(cd("view-rename"))


def pencil_selector(name: str) -> str:
    return f'[data-cd="home-list"][data-name="{name}"] [data-cd="list-head"] [data-cd="view-rename"][data-name="{name}"]'


def test_a_rename_that_answers_late_closes_no_other_dialog(server, isolated, tab):
    two_views_on_home(isolated, server, tab)
    renames = pf.hold(tab, lambda method, url: method == "PUT" and urlsplit(url).path.startswith("/api/pins/views/"))
    dialog = pf.dialog(tab, "view-rename")
    field = dialog.locator(cd("field", field="name"))
    pencil_on_home(tab, "Core issues").click()
    field.fill("Core work")
    dialog.locator(cd("dialog-ok")).click()
    rp.pumped(tab, lambda: renames.seen == 1, what="the rename sent")
    dialog.locator(cd("dialog-cancel")).click()
    expect(dialog).to_have_count(0)
    pencil_on_home(tab, "Paused work").click()
    field.fill("Paused things, typed")

    renames.release()

    expect(pencil_on_home(tab, "Core work")).to_have_count(1)
    tab.wait_for_timeout(500)
    expect(dialog).to_be_visible()
    expect(field).to_have_value("Paused things, typed")
    pf.until(lambda: tab.evaluate(FOCUSED, '[data-cd="ck-dialog"] [data-field="name"]'), what="the focus kept in the open dialog")


@pytest.mark.parametrize("close", ["cancel", "escape", "rename"])
def test_the_focus_goes_back_to_the_pencil_drawn_anew_after_cancel_escape_and_a_rename(server, isolated, tab, close):
    two_views_on_home(isolated, server, tab)
    dialog = pf.dialog(tab, "view-rename")
    pencil_on_home(tab, "Paused work").click()
    expect(dialog).to_be_visible()
    drawn = pencil_on_home(tab, "Paused work").element_handle()
    pf.star(server, "issues", cases.H)
    pf.until(lambda: tab.evaluate("(el) => !el.isConnected", drawn), what="Home drawn again under the dialog")

    if close == "cancel":
        dialog.locator(cd("dialog-cancel")).click()
    elif close == "escape":
        tab.keyboard.press("Escape")
    else:
        dialog.locator(cd("field", field="name")).fill("Paused things")
        dialog.locator(cd("dialog-ok")).click()

    expect(dialog).to_have_count(0)
    now = "Paused things" if close == "rename" else "Paused work"
    pf.until(lambda: tab.evaluate(FOCUSED, pencil_selector(now)), what=f"the focus on the pencil drawn anew after {close}")


def test_a_rename_to_the_same_name_writes_and_says_nothing(server, isolated, tab):
    two_views_on_home(isolated, server, tab)
    sent = rp.writes(tab)
    dialog = pf.dialog(tab, "view-rename")
    pencil_on_home(tab, "Core issues").click()

    dialog.locator(cd("field", field="name")).press("Enter")

    expect(dialog).to_have_count(0)
    tab.wait_for_timeout(500)
    assert sent == []
    expect(pf.toast(tab)).not_to_have_class(re.compile(r"\bshow\b"))
    pf.until(lambda: tab.evaluate(FOCUSED, pencil_selector("Core issues")), what="the focus back on the pencil")


SHARED = "1-work"
OWNED = "2-the-part"


def test_the_way_back_marks_the_one_row_of_the_thing_it_left(server, isolated, tab):
    sf.seed(isolated, rp.PRODUCTS | {
        f"projects/{SHARED}.md": sf.project("Work as a project", issues=[OWNED]),
        f"issues/{SHARED}.md": sf.issue("Work as an issue", state="todo", children=[OWNED]),
        f"issues/{OWNED}.md": sf.issue("The part", state="todo"),
    })
    tab.goto(server.url(f"/issues/{OWNED}"))
    part = tab.locator(cd("side", side="part"))
    expect(part.locator(cd("side-row", name=SHARED))).to_have_count(2)

    part.locator(f'a[href="/issues/{SHARED}"]').click()

    tab.wait_for_url(server.url(f"/issues/{SHARED}"))
    expect_walk(tab, "Issue 2: part of", 1, 1)

    back(tab).click()

    tab.wait_for_url(server.url(f"/issues/{OWNED}"))
    marked = part.locator('[data-cd=side-row][aria-current="true"]')
    expect(marked).to_have_count(1)
    expect(marked.locator(f'a[href="/issues/{SHARED}"]')).to_have_count(1)


def test_while_a_first_read_of_the_views_fails_pin_this_view_is_off_and_says_why(server, isolated, tab):
    cases.seed(isolated)
    switch = views_failing(tab)
    switch["on"] = True

    tab.goto(server.url("/issues?label=p1"))

    pin = pf.view_pin(tab)
    expect(pin).to_have_text("Pin this view")
    expect(pin).to_be_disabled()
    expect(pin).to_have_attribute("title", OFF)
