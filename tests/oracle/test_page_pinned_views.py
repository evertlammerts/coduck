"""Rules 143 to 151 in the page: pinned views of the Issues list. While no row is checked, the bar ends with Pin this
view, which pins the view as the address holds it under a name; a pinned view has a list of its own on Home, whose
Open the view opens Issues at its address, where the bar reads Pinned and unpins it; a view is renamed and unpinned on
Home; a second view of one name is refused and the dialog keeps what was typed; a view opens as its address does,
whatever of it is gone; a pin in one tab shows in another without a reload; pins that cannot be read leave Issues and
Home drawn. Rules 151a to 151d: the Reviews list pins its views as Issues does, a view names its page, one name serves
one view of either page, and Home lists the views of each page in the order pinned, each opening on its page. Rule
234: a pinned project and a pinned view each have a pin of their own, drawn alike at every place. Rules 2.3, 2.10 and
7.1 to 7.5 of 1.7.0: the views have their lists on Home, and an unpin's toast offers Undo. Driven through the data-cd
hooks, on the table of the list bar for Issues."""

import re
from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import listcases as cases
import pagefixtures as pf
import pinsfixtures as pins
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
# Pins in format 2 that this version cannot read: a view of the inbox, a page no view names.
BROKEN = '{"format": 2, "projects": [], "views": [{"name": "Core issues", "page": "inbox", "query": "label=core"}]}'


def home_view(page, name: str):
    """The list of a pinned view on Home."""
    return page.locator(cd("home-list", list="view", name=name))


def home_views(page):
    return page.locator(cd("home-list", list="view"))


def unpinned(name: str):
    """The words of an unpin's toast, which offers Undo."""
    return re.compile(rf"^Unpinned the view {re.escape(name)}\.\s*Undo$")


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

    expect(pf.toast(tab)).to_have_text(f"Pinned the view {CORE}: it shows on Home.")
    expect(dialog).to_have_count(0)
    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("aria-pressed", "true")
    expect(pin).to_have_attribute("data-name", CORE)
    assert pf.pins_held(isolated) == {"format": 2, "projects": [], "views": [{"name": CORE, "page": "issues", "query": CORE_QUERY}]}
    assert pf.views_of(server) == [{"name": CORE, "page": "issues", "query": CORE_QUERY}]
    assert sf.main(sf.state_path(isolated)) == main
    assert path_and_query(tab.url) == f"/issues?{CORE_QUERY}"
    pf.expect_names(rows(tab), [cases.B, cases.A])


def test_a_pinned_view_has_a_list_on_home_and_opens_its_address(server, isolated, tab):
    cases.seed(isolated)
    tab.goto(server.url("/"))
    expect(tab.locator(cd("home-section"))).to_have_count(3)
    expect(home_views(tab)).to_have_count(0)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    server.put(f"/api/pins/{cases.PROJECT}", {}).expect_ok()
    tab.goto(server.url("/"))

    head = home_view(tab, CORE).locator(cd("list-head"))

    expect(home_views(tab)).to_have_count(1)
    expect(head).to_contain_text(CORE)
    link = head.locator(cd("list-open"))
    expect(link).to_have_attribute("href", f"/issues?{CORE_QUERY}")
    expect(head.locator(cd("view-rename"))).to_have_count(1)
    expect(head.locator(cd("view-unpin"))).to_have_count(1)

    link.click()

    tab.wait_for_url(server.url(f"/issues?{CORE_QUERY}"))
    pf.expect_names(rows(tab), [cases.B, cases.A])
    expect(label_value(tab, "core")).to_have_attribute("aria-pressed", "true")
    expect(bar_menu(tab, "sort")).to_have_text("Sort: Created")
    expect(pf.view_pin(tab)).to_have_text("Pinned")


def test_a_view_is_renamed_and_unpinned_on_home(server, isolated, tab):
    cases.seed(isolated)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    pf.pin_view(server, "issues", PAUSED, PAUSED_QUERY)
    dialog = pf.dialog(tab, "view-rename")
    field = dialog.locator(cd("field", field="name"))
    tab.goto(server.url("/"))
    pf.expect_names(home_views(tab), [CORE, PAUSED])

    home_view(tab, CORE).locator(cd("view-rename")).click()

    expect(dialog).to_be_visible()
    expect(field).to_have_value(CORE)
    expect(dialog.locator(cd("dialog-ok"))).to_have_text("Rename the view")

    field.fill("Core work")
    dialog.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_have_text(f"Renamed the view {CORE} to Core work.")
    expect(dialog).to_have_count(0)
    assert pf.views_of(server) == [{"name": "Core work", "page": "issues", "query": CORE_QUERY}, {"name": PAUSED, "page": "issues", "query": PAUSED_QUERY}]

    pf.expect_names(home_views(tab), ["Core work", PAUSED])
    home_view(tab, "Core work").locator(cd("view-unpin")).click()

    expect(pf.toast(tab)).to_have_text(unpinned("Core work"))
    pf.until(lambda: tab.evaluate("true") and pf.views_of(server) == [{"name": PAUSED, "page": "issues", "query": PAUSED_QUERY}], what="the view unpinned")

    tab.goto(server.url("/"))
    pf.expect_names(home_views(tab), [PAUSED])
    home_view(tab, PAUSED).locator(cd("view-unpin")).click()

    expect(pf.toast(tab)).to_have_text(unpinned(PAUSED))
    pf.until(lambda: tab.evaluate("true") and pf.pins_held(isolated) == {"format": 1, "projects": []}, what="the pins file back in format 1")
    tab.goto(server.url("/"))
    expect(tab.locator(cd("home-section"))).to_have_count(3)
    expect(home_views(tab)).to_have_count(0)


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

    expect(pf.toast(tab)).to_have_text(unpinned(CORE))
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

    tab.goto(server.url("/"))
    home_view(tab, PAUSED).locator(cd("view-rename")).click()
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
        tab.goto(server.url("/"))
        home_view(tab, name).locator(cd("list-open")).click()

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
        assert server.get("/api/state/version").expect_ok().json == version
        assert sf.main(sf.state_path(isolated)) == main
    finally:
        other.context.close()
    assert errors == []


def test_an_unreadable_pins_file_leaves_issues_and_home_drawn(server, isolated, tab):
    cases.seed(isolated)
    pins.written_in(isolated, BROKEN)
    words = pins.UNREADABLE_WORDS
    pin = pf.view_pin(tab)

    tab.goto(server.url("/issues"))

    pf.expect_names(rows(tab), EVERY)
    expect(pin).to_be_disabled()
    expect(pin).to_have_attribute("title", words)

    tab.goto(server.url("/"))

    expect(tab.locator(cd("home-section", section="projects")).locator(cd("pins-problem"))).to_have_text(words)
    expect(tab.locator(cd("pins-problem"))).to_have_count(1)
    expect(home_views(tab)).to_have_count(0)
    pf.expect_names(tab.locator(cd("home-list", list="others", kind="issue")).locator(cd("issue-row")), EVERY)
    assert pins.text(sf.state_path(isolated)) == BROKEN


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

    expect(pf.toast(tab)).to_have_text(f"Pinned the view {REVIEWS_VIEW}: it shows on Home.")
    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("aria-pressed", "true")
    expect(pin).to_have_attribute("data-name", REVIEWS_VIEW)
    views = [{"name": CORE, "page": "issues", "query": CORE_QUERY}, {"name": REVIEWS_VIEW, "page": "reviews", "query": REVIEWS_QUERY}]
    assert pf.views_of(server) == views
    assert pf.pins_held(isolated) == {"format": 2, "projects": [], "views": views}
    assert path_and_query(tab.url) == f"/reviews?{REVIEWS_QUERY}"
    rp.expect_shown(pf.section(tab, pf.REST), [first])


def test_home_lists_views_of_both_pages_and_opens_each_on_its_page(repo, coduck, note, server, isolated, tab):
    first, _ = two_reviews(repo, coduck, note, isolated)
    pf.pin_view(server, "issues", CORE, CORE_QUERY)
    pf.pin_view(server, "reviews", REVIEWS_VIEW, REVIEWS_QUERY)
    pf.pin_view(server, "issues", PAUSED, PAUSED_QUERY)
    tab.goto(server.url("/"))

    for section, kind, names in (("reviews", "review", [REVIEWS_VIEW]), ("issues", "issue", [CORE, PAUSED])):
        shown = tab.locator(cd("home-section", section=section)).locator(cd("home-list", list="view"))
        pf.expect_names(shown, names)
        pf.expect_attrs(shown, "data-kind", [kind] * len(names))
    for name, address in ((CORE, f"/issues?{CORE_QUERY}"), (REVIEWS_VIEW, f"/reviews?{REVIEWS_QUERY}"), (PAUSED, f"/issues?{PAUSED_QUERY}")):
        expect(home_view(tab, name).locator(cd("list-open"))).to_have_attribute("href", address)

    home_view(tab, REVIEWS_VIEW).locator(cd("list-open")).click()

    tab.wait_for_url(server.url(f"/reviews?{REVIEWS_QUERY}"))
    rp.expect_shown(pf.section(tab, pf.REST), [first])
    expect(pf.view_pin(tab, "reviews")).to_have_text("Pinned")

    tab.goto(server.url("/"))
    home_view(tab, CORE).locator(cd("list-open")).click()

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

    expect(pf.toast(tab)).to_have_text(unpinned(REVIEWS_VIEW))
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

    tab.goto(server.url("/"))
    projects = tab.locator(cd("home-section", section="projects"))

    expect(projects.locator(cd("home-project", name=cases.PROJECT))).to_be_visible()
    assert PIN in drawings(projects)
    assert VIEW_PIN not in drawings(projects)
    for name in (CORE, REVIEWS_VIEW):
        found = drawings(tab.locator(cd("home-list", list="view", name=name)).locator(cd("list-head")))
        assert VIEW_PIN in found, f"the head of the segment of {name} draws {found}"
        assert PIN not in found
