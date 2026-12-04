"""Rules 143 to 151 in the page: pinned views of the Issues list. While no row is checked, the bar ends with Pin this
view, which pins the view as the address holds it under a name; a pinned view shows in the feed under Pinned views and
opens Issues at its address, where the bar reads Pinned and unpins it; a view is renamed and unpinned from the feed; a
second view of one name is refused and the dialog keeps what was typed; a view opens as its address does, whatever of
it is gone; a pin in one tab shows in another without a reload; an unreadable pins file leaves Issues and the feed
drawn. Rules 151a to 151d: the Reviews list pins its views as Issues does, a view names its page, one name serves one
view of either page, and the feed lists the views of both pages in the order pinned, each opening on its page. Rule
234: a pinned project and a pinned view each have a pin of their own, drawn alike at every place. Driven through the
data-cd hooks, on the table of the list bar for Issues."""

from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import listcases as cases
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

CORE = "Core issues"
CORE_QUERY = "label=core&sort=created"
PAUSED = "Paused work"
PAUSED_QUERY = "q=pause"
EVERY = [cases.H, cases.G, cases.F_, cases.B, cases.A]
REVIEWS_VIEW = "Page reviews"
REVIEWS_QUERY = f"product={rp.PRODUCT}&label=page"
ICON = "(el) => { const icon = el.querySelector('svg'); return icon ? icon.innerHTML : null; }"
# A pins file in format 2 that this version cannot read: a view of the inbox, a page no view names.
BROKEN = '{"format": 2, "projects": [], "views": [{"name": "Core issues", "page": "inbox", "query": "label=core"}]}'


def path_and_query(url: str) -> str:
    parts = urlsplit(url)
    return parts.path + (f"?{parts.query}" if parts.query else "")


def rows(page):
    return page.locator(cd("issue-row"))


def bar_menu(page, which: str):
    return pf.bar(page, "issues").locator(cd("bar-menu", menu=which))


def label_value(page, label: str):
    return pf.facet_value(page, "label", label)


def pin_dialog(page, name: str, which: str = "issues"):
    """Opens the dialog of Pin this view on the bar of Issues, or of the Reviews list for reviews, types the name and
    presses Pin the view; answers the dialog."""
    pf.view_pin(page, which).click()
    dialog = pf.dialog(page, "view-pin")
    expect(dialog).to_be_visible()
    dialog.locator(cd("field", field="name")).fill(name)
    dialog.locator(cd("dialog-ok")).click()
    return dialog


def test_the_bar_pins_the_view_as_the_address_holds_it(server, isolated, tab):
    main = cases.seed(isolated)
    pin = pf.view_pin(tab)
    dialog = pf.dialog(tab, "view-pin")
    field = dialog.locator(cd("field", field="name"))
    tab.goto(server.url(f"/issues?{CORE_QUERY}"))
    pf.expect_names(rows(tab), [cases.B, cases.A])
    expect(pin).to_have_text("Pin this view")
    expect(pin).to_have_attribute("aria-pressed", "false")
    assert pf.bar(tab, "issues").evaluate("(bar) => [...bar.querySelectorAll('[data-cd]')].filter((el) => el.offsetParent).map((el) => el.dataset.cd).pop()") == "view-pin"

    pf.click_box(tab, cases.B)

    expect(pin).to_be_hidden()

    pf.click_box(tab, cases.B)
    expect(pin).to_be_visible()
    pin.click()

    expect(dialog).to_be_visible()
    expect(field).to_have_value("")
    expect(field).to_have_attribute("placeholder", "A name for this view")
    expect(dialog.locator(cd("dialog-ok"))).to_have_text("Pin the view")

    field.fill(CORE)
    dialog.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_have_text(f"Pinned the view {CORE}: it shows in the feed.")
    expect(dialog).to_have_count(0)
    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("aria-pressed", "true")
    expect(pin).to_have_attribute("data-name", CORE)
    assert pf.pins_held(isolated) == {"format": 2, "projects": [], "views": [{"name": CORE, "page": "issues", "query": CORE_QUERY}]}
    assert pf.views_of(server) == [{"name": CORE, "page": "issues", "query": CORE_QUERY}]
    assert sf.main(sf.state_path(isolated)) == main
    assert path_and_query(tab.url) == f"/issues?{CORE_QUERY}"
    pf.expect_names(rows(tab), [cases.B, cases.A])


def test_a_pinned_view_shows_in_the_feed_and_opens_its_address(server, isolated, tab):
    cases.seed(isolated)
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab), EVERY)
    panel = pf.open_feed(tab)
    expect(panel.locator(cd("feed-views"))).to_have_count(0)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    server.put(f"/api/pins/{cases.PROJECT}", {}).expect_ok()
    tab.goto(server.url("/issues"))

    panel = pf.open_feed(tab)

    views = panel.locator(cd("feed-views"))
    expect(views).to_have_attribute("data-n", "1")
    expect(views).to_contain_text("Pinned views")
    sections = panel.locator(f"{cd('feed-pins')}, {cd('feed-views')}, {cd('feed-reviews')}, {cd('feed-issues')}")
    assert sections.evaluate_all("(found) => found.map((el) => el.dataset.cd)") == ["feed-pins", "feed-views", "feed-reviews", "feed-issues"]
    row = pf.feed_view(panel, CORE)
    link = row.locator(f'a[href="/issues?{CORE_QUERY}"]')
    expect(link).to_contain_text(CORE)
    expect(row.locator(cd("view-rename"))).to_have_count(1)
    expect(row.locator(cd("view-unpin"))).to_have_count(1)

    link.click()

    tab.wait_for_url(server.url(f"/issues?{CORE_QUERY}"))
    pf.expect_names(rows(tab), [cases.B, cases.A])
    expect(label_value(tab, "core")).to_have_attribute("aria-pressed", "true")
    expect(bar_menu(tab, "sort")).to_have_text("Sort: Created")
    expect(pf.view_pin(tab)).to_have_text("Pinned")


def test_a_view_is_renamed_and_unpinned_from_the_feed(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    pf.pin_view(server, "issues", PAUSED, PAUSED_QUERY)
    dialog = pf.dialog(tab, "view-rename")
    field = dialog.locator(cd("field", field="name"))
    tab.goto(server.url("/issues"))
    panel = pf.open_feed(tab)
    pf.expect_names(panel.locator(cd("feed-view")), [CORE, PAUSED])

    pf.feed_view(panel, CORE).locator(cd("view-rename")).click()

    expect(panel).to_have_count(0)
    expect(dialog).to_be_visible()
    expect(field).to_have_value(CORE)
    expect(dialog.locator(cd("dialog-ok"))).to_have_text("Rename the view")

    field.fill("Core work")
    dialog.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_have_text(f"Renamed the view {CORE} to Core work.")
    expect(dialog).to_have_count(0)
    assert pf.views_of(server) == [{"name": "Core work", "page": "issues", "query": CORE_QUERY}, {"name": PAUSED, "page": "issues", "query": PAUSED_QUERY}]

    panel = pf.open_feed(tab)
    pf.expect_names(panel.locator(cd("feed-view")), ["Core work", PAUSED])
    pf.feed_view(panel, "Core work").locator(cd("view-unpin")).click()

    expect(pf.toast(tab)).to_have_text("Unpinned the view Core work.")
    pf.until(lambda: tab.evaluate("true") and pf.views_of(server) == [{"name": PAUSED, "page": "issues", "query": PAUSED_QUERY}], what="the view unpinned")

    tab.goto(server.url("/issues"))
    panel = pf.open_feed(tab)
    pf.expect_names(panel.locator(cd("feed-view")), [PAUSED])
    pf.feed_view(panel, PAUSED).locator(cd("view-unpin")).click()

    expect(pf.toast(tab)).to_have_text(f"Unpinned the view {PAUSED}.")
    pf.until(lambda: tab.evaluate("true") and pf.pins_held(isolated) == {"format": 1, "projects": []}, what="the pins file back in format 1")
    tab.goto(server.url("/issues"))
    expect(pf.open_feed(tab).locator(cd("feed-views"))).to_have_count(0)


def test_the_bar_reads_pinned_at_a_views_address_and_unpins(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    pin = pf.view_pin(tab)
    tab.goto(server.url(f"/issues?{CORE_QUERY}"))
    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("data-name", CORE)
    expect(pin).to_have_attribute("aria-pressed", "true")

    label_value(tab, "p1").click()

    pf.expect_names(rows(tab), [cases.B])
    expect(pin).to_have_text("Pin this view")
    expect(pin).to_have_attribute("aria-pressed", "false")

    label_value(tab, "p1").click()

    pf.expect_names(rows(tab), [cases.B, cases.A])
    expect(pin).to_have_text("Pinned")

    pin.click()

    expect(pf.toast(tab)).to_have_text(f"Unpinned the view {CORE}.")
    expect(pin).to_have_text("Pin this view")
    expect(pin).to_have_attribute("aria-pressed", "false")
    assert pf.views_of(server) == []
    assert pf.pins_held(isolated) == {"format": 1, "projects": []}
    assert path_and_query(tab.url) == f"/issues?{CORE_QUERY}"


def test_a_second_name_is_refused_and_the_name_typed_kept(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    pf.pin_view(server, "issues", PAUSED, PAUSED_QUERY)
    tab.goto(server.url("/issues?label=p1"))
    pf.expect_names(rows(tab), [cases.H, cases.B])

    dialog = pin_dialog(tab, f" {CORE} ")

    field, error = dialog.locator(cd("field", field="name")), dialog.locator(cd("ck-error"))
    expect(error).to_have_text(f"a view named {CORE} is pinned already")
    expect(dialog).to_be_visible()
    expect(field).to_have_value(f" {CORE} ")

    field.fill("Issues marked p1")
    dialog.locator(cd("dialog-ok")).click()

    expect(dialog).to_have_count(0)
    expect(pf.view_pin(tab)).to_have_text("Pinned")
    assert [view["name"] for view in pf.views_of(server)] == [CORE, PAUSED, "Issues marked p1"]

    pf.feed_view(pf.open_feed(tab), PAUSED).locator(cd("view-rename")).click()
    renaming = pf.dialog(tab, "view-rename")
    renaming.locator(cd("field", field="name")).fill(CORE)
    renaming.locator(cd("dialog-ok")).click()

    expect(renaming.locator(cd("ck-error"))).to_have_text(f"a view named {CORE} is pinned already")
    expect(renaming.locator(cd("field", field="name"))).to_have_value(CORE)
    assert [view["name"] for view in pf.views_of(server)] == [CORE, PAUSED, "Issues marked p1"]


def test_a_view_whose_product_is_gone_opens_as_its_address_does(server, isolated, tab):
    cases.seed(isolated)
    pinned = [
        {"name": "Server issues", "page": "issues", "query": f"state=closed&product={cases.P2}"},
        {"name": "A label nobody holds", "page": "issues", "query": "label=nothing-holds-it"},
        {"name": "An odd state", "page": "issues", "query": "state=sideways&sort=random"},
    ]
    for view in pinned:
        pf.pin_view(server, view["page"], view["name"], view["query"])
    sf.hand_commit(sf.state_path(isolated), {f"products/{cases.P2}.md": None})

    # Rule 184: the odd state and sort of the third view read as the page reads them in an address, open and the
    # latest activity, which are the filters of /issues.
    for name, address, shown, pin in (
        ("Server issues", "/issues?state=closed", [cases.D, cases.C], "Pin this view"),
        ("A label nobody holds", "/issues?label=nothing-holds-it", [], "Pinned"),
        ("An odd state", "/issues", EVERY, "Pinned"),
    ):
        tab.goto(server.url("/issues"))
        pf.feed_view(pf.open_feed(tab), name).locator("a").click()

        expect(tab).to_have_url(server.url(address))
        pf.expect_names(rows(tab), shown)
        expect(pf.view_pin(tab)).to_have_text(pin)
    expect(bar_menu(tab, "sort")).to_have_text("Sort: Latest activity")
    assert pf.views_of(server) == pinned


def test_a_pin_in_one_tab_shows_in_another_without_a_reload(server, isolated, chromium, tab):
    main = cases.seed(isolated)
    other, errors = pf.other_tab(chromium)
    try:
        for page in (tab, other):
            page.goto(server.url(f"/issues?{CORE_QUERY}"))
            expect(pf.view_pin(page)).to_have_text("Pin this view")
        version = server.get("/api/state/version").expect_ok().json

        pin_dialog(tab, CORE)

        expect(pf.view_pin(tab)).to_have_text("Pinned")
        expect(pf.view_pin(other)).to_have_text("Pinned")
        expect(pf.view_pin(other)).to_have_attribute("data-name", CORE)
        expect(pf.feed_view(pf.open_feed(other), CORE)).to_be_visible()
        assert server.get("/api/state/version").expect_ok().json == version
        assert sf.main(sf.state_path(isolated)) == main
    finally:
        other.context.close()
    assert errors == []


def test_an_unreadable_pins_file_leaves_issues_and_the_feed_drawn(server, isolated, tab):
    cases.seed(isolated)
    path = pf.pins_path(isolated)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(BROKEN)
    words = f"the pins file {path} holds what this version cannot read; move it away"
    pin = pf.view_pin(tab)

    tab.goto(server.url("/issues"))

    pf.expect_names(rows(tab), EVERY)
    expect(pin).to_be_disabled()
    expect(pin).to_have_attribute("title", words)

    panel = pf.open_feed(tab)

    expect(panel.locator(cd("feed-pins")).locator(cd("pins-problem"))).to_have_text(words)
    expect(panel.locator(cd("pins-problem"))).to_have_count(1)
    expect(panel.locator(cd("feed-views"))).to_have_count(0)
    expect(panel.locator(cd("feed-issues")).locator(cd("feed-issue"))).to_have_count(len(EVERY))
    assert path.read_text() == BROKEN


# ==== views of the Reviews list (rules 151a to 151d)


def two_reviews(repo, coduck, note, isolated) -> tuple[str, str]:
    """Two open reviews with the label page, the first of CoDuck, the second of CoDuck's server."""
    rp.seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page")
    second, _ = rp.branch_review(repo, coduck, note, "server-rows", "Answer the rows from the server", "-p", rp.SERVER_PRODUCT, "-l", "page")
    return first, second


def test_the_reviews_bar_pins_the_view_as_the_address_holds_it(repo, coduck, note, server, isolated, tab):
    first, _ = two_reviews(repo, coduck, note, isolated)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    pin = pf.view_pin(tab, "reviews")
    tab.goto(server.url(f"/reviews?{REVIEWS_QUERY}"))
    rp.expect_shown(pf.section(tab, pf.REST), [first])
    expect(pin).to_have_text("Pin this view")
    expect(pin).to_have_attribute("aria-pressed", "false")

    dialog = pin_dialog(tab, CORE, "reviews")

    field = dialog.locator(cd("field", field="name"))
    expect(dialog.locator(cd("ck-error"))).to_have_text(f"a view named {CORE} is pinned already")
    expect(field).to_have_value(CORE)

    field.fill(REVIEWS_VIEW)
    dialog.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_have_text(f"Pinned the view {REVIEWS_VIEW}: it shows in the feed.")
    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("aria-pressed", "true")
    expect(pin).to_have_attribute("data-name", REVIEWS_VIEW)
    views = [{"name": CORE, "page": "issues", "query": CORE_QUERY}, {"name": REVIEWS_VIEW, "page": "reviews", "query": REVIEWS_QUERY}]
    assert pf.views_of(server) == views
    assert pf.pins_held(isolated) == {"format": 2, "projects": [], "views": views}
    assert path_and_query(tab.url) == f"/reviews?{REVIEWS_QUERY}"
    rp.expect_shown(pf.section(tab, pf.REST), [first])


def test_the_feed_lists_views_of_both_pages_and_opens_each_on_its_page(repo, coduck, note, server, isolated, tab):
    first, _ = two_reviews(repo, coduck, note, isolated)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    pf.pin_view(server, "reviews", REVIEWS_VIEW, REVIEWS_QUERY)
    pf.pin_view(server, "issues", PAUSED, PAUSED_QUERY)
    tab.goto(server.url("/reviews"))

    panel = pf.open_feed(tab)

    shown = panel.locator(cd("feed-view"))
    pf.expect_names(shown, [CORE, REVIEWS_VIEW, PAUSED])
    pf.expect_attrs(shown, "data-page", ["issues", "reviews", "issues"])
    expect(panel.locator(cd("feed-views"))).to_have_attribute("data-n", "3")
    for name, page, address in ((CORE, "issues", f"/issues?{CORE_QUERY}"), (REVIEWS_VIEW, "reviews", f"/reviews?{REVIEWS_QUERY}"), (PAUSED, "issues", f"/issues?{PAUSED_QUERY}")):
        row = pf.feed_view(panel, name)
        expect(row.locator(f'a[href="{address}"]')).to_contain_text(name)
        icon = pf.app_bar(tab).locator(cd("app-tab", tab=page)).evaluate(ICON)
        assert icon is not None and row.evaluate(ICON) == icon

    pf.feed_view(panel, REVIEWS_VIEW).locator("a").click()

    tab.wait_for_url(server.url(f"/reviews?{REVIEWS_QUERY}"))
    rp.expect_shown(pf.section(tab, pf.REST), [first])
    expect(pf.view_pin(tab, "reviews")).to_have_text("Pinned")

    pf.feed_view(pf.open_feed(tab), CORE).locator("a").click()

    tab.wait_for_url(server.url(f"/issues?{CORE_QUERY}"))
    expect(label_value(tab, "core")).to_have_attribute("aria-pressed", "true")
    expect(pf.view_pin(tab)).to_have_text("Pinned")


def test_the_reviews_bar_reads_pinned_at_a_views_address_and_unpins(repo, coduck, note, server, isolated, tab):
    first, second = two_reviews(repo, coduck, note, isolated)
    pf.pin_view(server, "reviews", REVIEWS_VIEW, REVIEWS_QUERY)
    pf.pin_view(server, "issues", "Page issues", "label=page")
    pin = pf.view_pin(tab, "reviews")
    tab.goto(server.url("/reviews?label=page"))
    rp.expect_shown(pf.section(tab, pf.REST), [first, second])

    expect(pin).to_have_text("Pin this view")

    tab.goto(server.url(f"/reviews?{REVIEWS_QUERY}"))

    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("data-name", REVIEWS_VIEW)

    pf.facet_value(tab, "product", rp.SERVER_PRODUCT).click()

    rp.expect_shown(pf.section(tab, pf.REST), [second])
    expect(pin).to_have_text("Pin this view")

    pf.facet_value(tab, "product", rp.PRODUCT).click()

    rp.expect_shown(pf.section(tab, pf.REST), [first])
    expect(pin).to_have_text("Pinned")

    pin.click()

    expect(pf.toast(tab)).to_have_text(f"Unpinned the view {REVIEWS_VIEW}.")
    expect(pin).to_have_text("Pin this view")
    assert pf.views_of(server) == [{"name": "Page issues", "page": "issues", "query": "label=page"}]


# ==== 1.3.0


# Each drawing as its size and the parts it holds, in their order: the tag, then a rotation, a path and a fill.
DRAWINGS = """(scope) => [...scope.querySelectorAll("svg")].map((svg) => [
  `${svg.getAttribute("width")}x${svg.getAttribute("height")}`,
  ...[...svg.querySelectorAll("*")].map((el) => [el.tagName.toLowerCase(), el.getAttribute("transform"), el.getAttribute("d"), el.getAttribute("fill")].filter(Boolean).join(" ")),
])"""
PIN = ["13x13", "g rotate(45 8 8)", "path M6.25 2h3.5l-.5.75v3.75L11.5 9h-7l2.25-2.5V2.75z currentColor", "path M8 9v5"]
VIEW_PIN = [*PIN, "path M11.5 10.5h3M11.5 12.75h3M11.5 15h3"]
PIN_QUERY = "label=page"


def drawings(scope) -> list[list[str]]:
    """The drawing of each icon inside the scope, in their order, once the scope shows."""
    expect(scope).to_be_visible()
    return scope.evaluate(DRAWINGS)


def test_a_pinned_project_and_a_pinned_view_each_have_their_own_pin(repo, coduck, note, server, isolated, tab):
    cases.seed(isolated)
    rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", cases.P1, "-l", "page")
    row_pin = tab.locator(cd("project-row", name=cases.PROJECT)).locator(cd("pin"))
    tab.goto(server.url("/projects"))

    expect(tab.locator(cd("pins"))).to_contain_text("No project is pinned")
    assert drawings(tab.locator(cd("pins"))) == [PIN]
    assert drawings(row_pin) == [PIN]
    for address, which in (("/issues", "issues"), ("/reviews", "reviews")):
        tab.goto(server.url(address))

        expect(pf.view_pin(tab, which)).to_have_text("Pin this view")
        assert drawings(pf.view_pin(tab, which)) == [VIEW_PIN]

    server.put(f"/api/pins/{cases.PROJECT}", {}).expect_ok()
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    pf.pin_view(server, "reviews", REVIEWS_VIEW, PIN_QUERY)
    tab.goto(server.url("/projects"))
    tile_pin = tab.locator(cd("project-tile", name=cases.PROJECT)).locator(cd("pin"))

    expect(tile_pin).to_have_attribute("aria-pressed", "true")
    assert drawings(tile_pin) == [PIN]
    assert drawings(row_pin) == [PIN]

    tab.goto(server.url(f"/projects/{cases.PROJECT}"))
    head_pin = tab.locator(cd("head", kind="project")).locator(cd("pin"))

    expect(head_pin).to_contain_text("Pinned")
    assert drawings(head_pin) == [PIN]

    for address, which in ((f"/issues?{CORE_QUERY}", "issues"), (f"/reviews?{PIN_QUERY}", "reviews")):
        tab.goto(server.url(address))

        expect(pf.view_pin(tab, which)).to_have_text("Pinned")
        assert drawings(pf.view_pin(tab, which)) == [VIEW_PIN]

    panel = pf.open_feed(tab)

    assert drawings(panel.locator(cd("feed-pins")).locator("h2")) == [PIN]
    assert drawings(panel.locator(cd("feed-views")).locator("h2")) == [VIEW_PIN]
    # A view's row keeps the icon of its page, which tells Issues from the Reviews list.
    of_issues, of_reviews = (drawings(pf.feed_view(panel, name)) for name in (CORE, REVIEWS_VIEW))
    assert of_issues != of_reviews
    assert [found for found in of_issues + of_reviews if found in (PIN, VIEW_PIN)] == []

    tab.keyboard.press("Escape")
    tab.goto(server.url("/"))
    projects = tab.locator(cd("home-section", section="projects"))

    expect(projects.locator(cd("home-project", name=cases.PROJECT))).to_be_visible()
    assert PIN in drawings(projects)
    assert VIEW_PIN not in drawings(projects)
    for name in (CORE, REVIEWS_VIEW):
        found = drawings(tab.locator(cd("home-list", list="view", name=name)).locator(cd("list-head")))
        assert VIEW_PIN in found, f"the head of the segment of {name} draws {found}"
        assert PIN not in found
