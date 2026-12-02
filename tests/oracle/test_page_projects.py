"""The list of projects: one flat list by latest activity, open or closed, each row with the bar of its issues by
state and its blocked count and no review column; the pinned projects as tiles above it, kept by the server on the
box so that every browser shows them; a new project, open; and the sort by creation; through the page's data-cd
hooks."""

import json
import stat
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

OPEN_BY_ACTIVITY = ["1-the-feed", "2-pins-on-the-box", "3-the-search", "5-an-empty-plan"]
NO_PIN = "No project is pinned. The pin on a row puts the project here and in the feed."


def row(page, name: str):
    return page.locator(cd("project-row", name=name))


def tile(page, name: str):
    return page.locator(cd("project-tile", name=name))


def list_rows(page):
    return page.locator(cd("project-row"))


def open_rows(page):
    return page.locator(cd("project-row", state="open"))


def segments(scope) -> list[tuple[str, str]]:
    return [tuple(pair) for pair in scope.locator(cd("progress-seg")).evaluate_all("(found) => found.map((el) => [el.dataset.state, el.dataset.n])")]


def pins_file(isolated) -> dict:
    return json.loads((isolated.state / "coduck" / "pins.json").read_text())


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


def test_a_flat_list_by_latest_activity_open_and_closed(server, example_state, tab):
    state_bar = pf.bar(tab, "projects")
    unreadable = tab.locator(cd("list-group", group="unreadable"))

    tab.goto(server.url("/projects"))

    expect(tab.locator(cd("page-title"))).to_have_text("Projects")
    expect(tab.locator(cd("page-count"))).to_have_text("4 open projects, 1 closed")
    expect(tab.locator(cd("new-project"))).to_have_text("New project")
    expect(tab.locator(cd("list-search"))).to_have_attribute("placeholder", "Search the projects by title or name")
    expect(state_bar.locator(cd("bar-state", value="open"))).to_have_attribute("data-n", "4")
    expect(state_bar.locator(cd("bar-state", value="closed"))).to_have_attribute("data-n", "1")
    expect(state_bar.locator(cd("bar-state", value="open"))).to_have_attribute("aria-pressed", "true")
    expect(state_bar.locator(cd("bar-menu", menu="sort"))).to_have_text("Sort: Latest activity")
    pf.expect_names(open_rows(tab), OPEN_BY_ACTIVITY)
    expect(tab.locator(cd("list-group"))).to_have_count(1)
    expect(unreadable).to_contain_text("Files CoDuck cannot read")
    expect(unreadable.locator(cd("project-row", name="6-no-state"))).to_contain_text("CoDuck cannot read this file, so it uses none of its fields and shows none of its parts. Its issues are still issues.")
    for name in OPEN_BY_ACTIVITY:
        expect(row(tab, name)).to_have_attribute("data-state", "open")
        expect(row(tab, name).locator(cd("row-title"))).to_have_attribute("href", f"/projects/{name}")
        expect(row(tab, name).locator(cd("when"))).to_contain_text("active")
        expect(row(tab, name)).not_to_contain_text("review")

    tab.keyboard.press("j")
    expect(row(tab, "1-the-feed")).to_have_attribute("aria-current", "true")
    tab.keyboard.press("j")
    expect(row(tab, "2-pins-on-the-box")).to_have_attribute("aria-current", "true")
    expect(row(tab, "1-the-feed")).not_to_have_attribute("aria-current", "true")
    tab.keyboard.press("/")
    expect(tab.locator(cd("list-search"))).to_be_focused()
    tab.keyboard.type("nothing at all")

    pf.expect_names(open_rows(tab), [])
    expect(tab.locator(cd("empty"))).to_have_text("No open project matches the filters.")
    assert query(tab)["q"] == ["nothing at all"]

    tab.locator(cd("list-search")).fill("")
    state_bar.locator(cd("bar-state", value="closed")).click()

    pf.expect_names(list_rows(tab), ["4-old-work"])
    expect(row(tab, "4-old-work")).to_have_attribute("data-state", "closed")
    expect(row(tab, "4-old-work").locator(cd("project-state"))).to_have_text("Closed")
    expect(unreadable).to_have_count(0)
    assert query(tab)["state"] == ["closed"]

    tab.reload()

    pf.expect_names(list_rows(tab), ["4-old-work"])
    expect(state_bar.locator(cd("bar-state", value="closed"))).to_have_attribute("aria-pressed", "true")

    tab.goto(server.url("/projects"))
    pf.expect_names(open_rows(tab), OPEN_BY_ACTIVITY)
    tab.keyboard.press("j")
    tab.keyboard.press("Enter")

    tab.wait_for_url(server.url("/projects/1-the-feed"))


def test_a_row_shows_its_bar_by_state_and_blocked_count(server, example_state, tab):
    feed, pins, search, empty = (row(tab, name) for name in OPEN_BY_ACTIVITY)

    tab.goto(server.url("/projects"))

    expect(feed.locator(cd("progress"))).to_have_attribute("data-total", "6")
    assert segments(feed) == [("complete", "1"), ("in progress", "1"), ("paused", "1"), ("todo", "2"), ("proposed", "1")]
    expect(feed).to_contain_text("6 issues:")
    expect(feed.locator(cd("progress-counts"))).to_contain_text("5 open (1 in progress)")
    expect(feed.locator(cd("progress-counts"))).to_contain_text("1 complete")
    expect(feed.locator(cd("none-blocked"))).to_have_text("none blocked")
    expect(feed.locator(cd("blocked-link"))).to_have_count(0)
    expect(feed.locator(cd("product-pill", name="1-coduck"))).to_have_text("CoDuck")
    expect(feed.locator(cd("label", label="page"))).to_have_count(1)
    expect(feed.locator(cd("num"))).to_have_text("1")

    expect(pins.locator(cd("progress"))).to_have_attribute("data-total", "5")
    assert segments(pins) == [("in progress", "1"), ("todo", "1"), ("proposed", "1"), ("inbox", "1"), ("cancelled", "1")]
    expect(pins.locator(cd("progress-counts"))).to_contain_text("4 open (1 in progress)")
    expect(pins.locator(cd("progress-counts"))).to_contain_text("0 complete")
    expect(pins.locator(cd("progress-counts"))).to_contain_text("1 cancelled")
    blocked = pins.locator(cd("blocked-link"))
    expect(blocked).to_have_text("1 blocked")
    expect(blocked).to_have_attribute("data-n", "1")
    expect(blocked).to_have_attribute("href", "/projects/2-pins-on-the-box?blocked=1")

    assert segments(search) == [("complete", "1"), ("todo", "1"), ("proposed", "1")]
    expect(search.locator(cd("progress-counts"))).to_contain_text("2 open")
    expect(search.locator(cd("progress-counts"))).not_to_contain_text("in progress")
    expect(search.locator(cd("product-pill", name="2-coduck"))).to_have_text("CoDuck's server")

    expect(empty.locator(cd("progress"))).to_have_attribute("data-total", "0")
    expect(empty.locator(cd("progress-seg"))).to_have_count(0)
    expect(empty.locator(cd("progress-counts"))).to_have_text("Names no issues yet")
    expect(empty.locator(cd("product-pill", name="3-duckling"))).to_have_text("Duckling")

    blocked.click()

    tab.wait_for_url(server.url("/projects/2-pins-on-the-box?blocked=1"))
    pf.expect_names(tab.locator(cd("board-row")), ["14-keep-the-pins-in-a-file"])

    tab.goto(server.url("/projects?state=closed"))

    old = row(tab, "4-old-work")
    expect(old.locator(cd("progress"))).to_have_attribute("data-total", "4")
    assert segments(old) == [("complete", "3"), ("cancelled", "1")]
    expect(old.locator(cd("progress-counts"))).to_contain_text("0 open")
    expect(old.locator(cd("progress-counts"))).to_contain_text("3 complete")
    expect(old.locator(cd("progress-counts"))).to_contain_text("1 cancelled")


def test_pins_as_tiles_on_top_and_in_the_list(server, example_state, tab, isolated):
    pins = tab.locator(cd("pins"))
    tab.goto(server.url("/projects"))

    expect(pins).to_contain_text("Pinned")
    expect(pins).to_have_attribute("data-n", "0")
    expect(pins).to_contain_text(NO_PIN)
    expect(tab.locator(cd("project-tile"))).to_have_count(0)
    assert pins.evaluate("(el, list) => Boolean(el.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING)", open_rows(tab).first.element_handle())

    for name in ("2-pins-on-the-box", "1-the-feed"):
        server.put(f"/api/pins/{name}", {}).expect_ok()
    tab.reload()

    pf.expect_names(tab.locator(cd("project-tile")), ["2-pins-on-the-box", "1-the-feed"])
    expect(pins).to_have_attribute("data-n", "2")
    expect(tile(tab, "1-the-feed")).to_contain_text("The feed")
    expect(tile(tab, "1-the-feed")).to_contain_text("CoDuck")
    expect(tile(tab, "1-the-feed").locator("a")).to_have_attribute("href", "/projects/1-the-feed")
    pf.expect_names(open_rows(tab), OPEN_BY_ACTIVITY)
    for name, pressed in (("1-the-feed", "true"), ("2-pins-on-the-box", "true"), ("3-the-search", "false")):
        expect(row(tab, name).locator(cd("pin"))).to_have_attribute("aria-pressed", pressed)

    tab.keyboard.press("j")
    expect(row(tab, "1-the-feed")).to_have_attribute("aria-current", "true")
    tab.keyboard.press("p")

    pf.expect_names(tab.locator(cd("project-tile")), ["2-pins-on-the-box"])
    expect(row(tab, "1-the-feed").locator(cd("pin"))).to_have_attribute("aria-pressed", "false")
    expect(row(tab, "1-the-feed")).to_be_visible()

    row(tab, "3-the-search").locator(cd("pin")).click()

    pf.expect_names(tab.locator(cd("project-tile")), ["2-pins-on-the-box", "3-the-search"])
    assert pins_file(isolated) == {"format": 1, "projects": ["2-pins-on-the-box", "3-the-search"]}
    assert server.get("/api/pins").expect_ok().json == {"pins": ["2-pins-on-the-box", "3-the-search"]}

    server.put("/api/pins/5-an-empty-plan", {}).expect_ok()
    example_state.commit({"projects/5-an-empty-plan.md": None})
    tab.reload()

    gone = tile(tab, "5-an-empty-plan")
    expect(gone).to_have_attribute("data-missing", "1")
    expect(gone).to_contain_text("not found")
    pf.expect_names(tab.locator(cd("project-tile")), ["2-pins-on-the-box", "3-the-search", "5-an-empty-plan"])

    gone.locator(cd("pin")).click()

    pf.expect_names(tab.locator(cd("project-tile")), ["2-pins-on-the-box", "3-the-search"])
    assert pins_file(isolated) == {"format": 1, "projects": ["2-pins-on-the-box", "3-the-search"]}
    assert sf.main(example_state.path) == example_state.version


def test_a_pin_is_kept_on_the_box_across_browsers(server, example_state, tab, chromium, isolated):
    pin = row(tab, "3-the-search").locator(cd("pin"))
    tab.goto(server.url("/projects"))
    expect(pin).to_have_attribute("aria-pressed", "false")

    pin.click()

    expect(pin).to_have_attribute("aria-pressed", "true")
    expect(pf.toast(tab)).to_contain_text("Pinned The search: it shows at the top of Projects and in the feed.")
    path = isolated.state / "coduck" / "pins.json"
    assert pins_file(isolated) == {"format": 1, "projects": ["3-the-search"]}
    assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0
    assert sf.main(example_state.path) == example_state.version
    tab.evaluate("() => { window.keptAcrossPolls = true; }")

    other, errors = pf.other_tab(chromium)
    try:
        other.goto(server.url("/projects"))

        pf.expect_names(other.locator(cd("project-tile")), ["3-the-search"])
        expect(other.locator(cd("project-row", name="3-the-search")).locator(cd("pin"))).to_have_attribute("aria-pressed", "true")

        pf.app_bar(other).locator(cd("menu")).click()

        feed_pin = other.locator(cd("feed-pin", name="3-the-search"))
        expect(feed_pin).to_have_attribute("href", "/projects/3-the-search")
        other.keyboard.press("Escape")

        other.locator(cd("project-tile", name="3-the-search")).locator(cd("pin")).click()

        expect(other.locator(cd("project-tile"))).to_have_count(0)
        expect(pf.toast(other)).to_contain_text("Unpinned The search. It stays in the list of projects.")
        assert pins_file(isolated) == {"format": 1, "projects": []}
    finally:
        other.context.close()
    assert errors == []

    expect(tab.locator(cd("project-tile"))).to_have_count(0)
    expect(pin).to_have_attribute("aria-pressed", "false")
    assert tab.evaluate("() => window.keptAcrossPolls === true")


def test_new_project_is_open(server, example_state, tab):
    new = pf.dialog(tab, "new-project")
    tab.goto(server.url("/projects"))
    pf.expect_names(open_rows(tab), OPEN_BY_ACTIVITY)

    tab.keyboard.press("n")

    expect(new).to_be_visible()
    expect(new).to_contain_text("New project")
    expect(new.locator(cd("field", field="product"))).to_have_value("1-coduck")
    expect(new.locator(cd("name-hint"))).to_have_text("Its name is made from the title when it is created, and never changes after.")
    expect(new.locator(cd("dialog-ok"))).to_have_text("Create the project")

    new.locator(cd("dialog-ok")).click()

    expect(new.locator(cd("ck-error"))).to_have_text("A project needs a title.")
    assert sf.main(example_state.path) == example_state.version

    new.locator(cd("field", field="title")).fill("A new plan")
    expect(new.locator(cd("name-hint"))).to_have_text("Its name will be 7-a-new-plan. The name never changes; the title can.")
    new.locator(cd("field", field="product")).select_option("2-coduck")
    new.locator(cd("field", field="text")).fill("Its brief.")
    new.locator(cd("dialog-ok")).click()

    expect(new).to_have_count(0)
    expect(pf.toast(tab)).to_contain_text("projects/7-a-new-plan.md: a new open project")
    assert pf.file_at(example_state, "projects/7-a-new-plan.md") == sf.project("A new plan", product="2-coduck", text="Its brief.")
    expect(row(tab, "7-a-new-plan")).to_have_attribute("data-state", "open")
    expect(row(tab, "7-a-new-plan").locator(cd("product-pill", name="2-coduck"))).to_have_text("CoDuck's server")
    expect(row(tab, "7-a-new-plan").locator(cd("progress-counts"))).to_have_text("Names no issues yet")
    expect(pf.bar(tab, "projects").locator(cd("bar-state", value="open"))).to_have_attribute("data-n", "5")

    tab.locator(cd("new-project")).click()
    expect(new).to_be_visible()
    new.locator(cd("dialog-cancel")).click()

    expect(new).to_have_count(0)


def test_sort_created(server, example_state, tab):
    sort = pf.bar(tab, "projects").locator(cd("bar-menu", menu="sort"))
    example_state.commit({"projects/7-a-later-plan.md": sf.project("A later plan")}, message="Write project 7\n")
    example_state.commit({"projects/8-the-latest-plan.md": sf.project("The latest plan")}, message="Write project 8\n")
    example_state.commit({"issues/26-keys-for-the-board.md": sf.issue("Keys for the board", state="paused", text="Changed after both plans.")}, by=pf.REVIEWER)
    by_activity = ["1-the-feed", "8-the-latest-plan", "7-a-later-plan", "2-pins-on-the-box", "3-the-search", "5-an-empty-plan"]
    shown = open_rows(tab)

    tab.goto(server.url("/projects"))

    pf.expect_names(shown, by_activity)
    expect(sort).to_have_text("Sort: Latest activity")

    sort.click()
    sorts = pf.menu(tab, "sort")
    expect(sorts).to_contain_text("Sort by")
    expect(sorts.locator(cd("ck-find"))).to_have_count(0)
    expect(sorts.locator(cd("ck-choice", value="activity"))).to_have_attribute("aria-checked", "true")
    pf.choice(sorts, "created").click()

    expect(sorts).to_have_count(0)
    expect(sort).to_have_text("Sort: Created")
    pf.until(lambda: shown.evaluate_all(pf.NAMES)[:2] == ["8-the-latest-plan", "7-a-later-plan"], what="the newest created first")
    assert sorted(shown.evaluate_all(pf.NAMES)[2:]) == sorted(["1-the-feed", "2-pins-on-the-box", "3-the-search", "5-an-empty-plan"])
    assert query(tab)["sort"] == ["created"]

    tab.reload()

    expect(sort).to_have_text("Sort: Created")
    pf.until(lambda: shown.evaluate_all(pf.NAMES)[:2] == ["8-the-latest-plan", "7-a-later-plan"], what="the sort kept across a reload")

    sort.click()
    pf.choice(pf.menu(tab, "sort"), "activity").click()

    pf.expect_names(shown, by_activity)
    assert "sort" not in query(tab)


# ==== the fixes after the outside reviews


def writes(page) -> list[str]:
    """Every write the page sends from now on, as its method and path."""
    sent: list[str] = []
    page.on("request", lambda request: sent.append(f"{request.method} {urlsplit(request.url).path}") if request.method != "GET" else None)
    return sent


def test_a_double_click_on_a_pin_pins_once_and_unpins_once(server, example_state, tab, isolated):
    pin = row(tab, "3-the-search").locator(cd("pin"))
    tab.goto(server.url("/projects"))
    pf.expect_names(open_rows(tab), OPEN_BY_ACTIVITY)
    sent = writes(tab)

    pin.dblclick()

    expect(pin).to_have_attribute("aria-pressed", "true")
    expect(pf.toast(tab)).to_contain_text("Pinned The search")
    tab.wait_for_timeout(1000)
    assert sent == ["PUT /api/pins/3-the-search"]
    assert pins_file(isolated) == {"format": 1, "projects": ["3-the-search"]}

    sent.clear()
    pin.dblclick()

    expect(pin).to_have_attribute("aria-pressed", "false")
    expect(pf.toast(tab)).to_contain_text("Unpinned The search")
    tab.wait_for_timeout(1000)
    assert sent == ["DELETE /api/pins/3-the-search"]
    expect(pf.toast(tab)).not_to_contain_text("is not pinned")
    assert pins_file(isolated) == {"format": 1, "projects": []}


def test_enter_on_a_focused_control_is_the_controls(server, example_state, tab):
    tab.goto(server.url("/projects"))
    pf.expect_names(open_rows(tab), OPEN_BY_ACTIVITY)
    tab.keyboard.press("j")
    expect(row(tab, "1-the-feed")).to_have_attribute("aria-current", "true")

    tab.locator(cd("new-project")).focus()
    tab.keyboard.press("Enter")

    expect(pf.dialog(tab, "new-project")).to_be_visible()
    assert urlsplit(tab.url).path == "/projects"


def test_under_no_product_is_a_choice_of_the_product_menu(server, example_state, tab):
    example_state.commit({"projects/7-a-plan-of-no-product.md": sf.project("A plan of no product", product="9-gone")})
    product = pf.bar(tab, "projects").locator(cd("bar-menu", menu="product"))
    menu = pf.menu(tab, "product")
    tab.goto(server.url("/projects"))
    expect(row(tab, "7-a-plan-of-no-product")).to_be_visible()

    product.click()

    none = pf.choice(menu, "none")
    expect(none).to_contain_text("Under no product")
    expect(none).to_have_attribute("data-n", "1")
    none.click()

    pf.expect_names(open_rows(tab), ["7-a-plan-of-no-product"])
    pf.until(lambda: query(tab).get("product") == ["none"], what="product=none in the address")
    expect(product).to_have_text("Under no product")

    tab.reload()

    pf.expect_names(open_rows(tab), ["7-a-plan-of-no-product"])


def test_an_unknown_state_in_the_address_falls_back_to_open(server, example_state, tab):
    tab.goto(server.url("/projects?state=all"))

    expect(pf.bar(tab, "projects").locator(cd("bar-state", value="open"))).to_have_attribute("aria-pressed", "true")
    pf.expect_names(open_rows(tab), OPEN_BY_ACTIVITY)
    pf.until(lambda: query(tab) == {}, what="the address without the unknown state")


# ==== the second round of fixes

OTHER_FORMAT = '{"format": 2, "projects": ["1-the-feed"]}'


def test_pins_that_cannot_be_read_leave_every_project_and_say_why_in_place_of_the_tiles(server, example_state, tab, isolated):
    path = isolated.state / "coduck" / "pins.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(OTHER_FORMAT)
    refusal = f"the pins file {path} holds what this version cannot read; move it away"
    pins = tab.locator(cd("pins"))

    tab.goto(server.url("/projects"))

    pf.expect_names(open_rows(tab), OPEN_BY_ACTIVITY)
    expect(row(tab, "6-no-state")).to_have_count(1)
    expect(tab.locator(cd("read-failed"))).to_have_count(0)
    expect(pins.locator(cd("pins-problem"))).to_have_text(refusal)
    expect(tab.locator(cd("project-tile"))).to_have_count(0)

    row(tab, "3-the-search").locator(cd("pin")).click()

    expect(pf.toast(tab)).to_contain_text(refusal)
    assert path.read_text() == OTHER_FORMAT
