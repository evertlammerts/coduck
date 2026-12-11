"""The top bar of 1.7.0, rules 1.1 to 1.3 and 1.9 to 1.12, what the feed did, rules 2.1 to 2.10, Products as a tab,
rules 5.1 to 5.5, and the bar's order of focus, rules 8.2 and 8.3: the mark, the four tabs Reviews, Projects, Issues
and Products, the search, the inbox and the cog, and no feed; the mark marked on Home and the tab of each page marked
elsewhere; the cog without Products; the bar on one line at the widths the rules name; the words that named the feed
in Pin this view; an origin of the feed kept from before; and the count of a product's open reviews on its card and
on its page; through the page's data-cd hooks."""

import json
import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Route, expect

import newpage as npg
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

expect.set_options(timeout=10_000)

TABS = [("reviews", "Reviews", "/reviews"), ("projects", "Projects", "/projects"), ("issues", "Issues", "/issues"), ("products", "Products", "/products")]
ORDER = """(bar) => [...bar.querySelectorAll("[data-cd=brand], [data-cd=app-tab], [data-cd=new-count], [data-cd=watch-lost], [data-cd=search], [data-cd=inbox], [data-cd=settings]")]
  .map((el) => [el.dataset.tab ? `${el.dataset.cd} ${el.dataset.tab}` : el.dataset.cd, el.getBoundingClientRect().left])"""
# What a page marks as the page shown, by its hook in the bar: the mark, a tab, the inbox or the cog.
MARKED = {
    "/": "brand",
    "/reviews": "app-tab reviews",
    "/projects": "app-tab projects",
    "/projects/1-the-feed": "app-tab projects",
    "/issues": "app-tab issues",
    "/issues/14-keep-the-pins-in-a-file": "app-tab issues",
    "/inbox": "inbox",
    "/products": "app-tab products",
    "/products/1-coduck": "app-tab products",
    "/problems": "settings",
    "/held": "settings",
}
CURRENT = """(bar) => [...bar.querySelectorAll("[data-cd=brand], [data-cd=app-tab], [data-cd=inbox], [data-cd=settings]")]
  .filter((el) => el.getAttribute("aria-current") === "page").map((el) => el.dataset.tab ? `${el.dataset.cd} ${el.dataset.tab}` : el.dataset.cd)"""
LOOKS = """(el) => { const s = getComputedStyle(el); return [s.color, s.backgroundColor, s.fontWeight, s.textDecorationLine, s.borderBottomStyle, s.borderBottomColor, s.opacity]; }"""
COG = "Settings: the remote, held back actions, problems and keyboard shortcuts"
# Rule 1.11: what the bar holds and how it lies, at the width of the window shown.
MEASURE = """(bar) => {
  const items = [...bar.querySelectorAll("[data-cd=brand], [data-cd=app-tab], [data-cd=new-count], [data-cd=inbox], [data-cd=settings]")];
  const field = bar.querySelector("[data-cd=search]").closest("label");
  const boxes = [...items, field].map((el) => el.getBoundingClientRect());
  const mids = boxes.map((b) => b.top + b.height / 2);
  const lines = (el) => {
    const tops = new Set();
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
      if (!node.textContent.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const r of range.getClientRects()) if (r.width > 0) tops.add(Math.round(r.top));
    }
    return tops.size;
  };
  return {
    spread: Math.max(...mids) - Math.min(...mids),
    right: Math.max(...boxes.map((b) => b.right)),
    width: document.documentElement.clientWidth,
    sideways: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    search: field.getBoundingClientRect().width,
    tabs: [...bar.querySelectorAll("[data-cd=app-tab]")].map((el) => [el.textContent.trim(), lines(el), el.scrollWidth <= el.clientWidth]),
    icons: [...bar.querySelectorAll("[data-cd=app-tab]")].map((el) => [...el.querySelectorAll("svg")].some((svg) => svg.getBoundingClientRect().width > 0 && getComputedStyle(svg).visibility !== "hidden")),
  };
}"""
WORDS = ["Reviews", "Projects", "Issues", "Products"]
ACTIVE = "() => { const el = document.activeElement; return el && el.dataset && el.dataset.cd ? (el.dataset.tab ? `${el.dataset.cd} ${el.dataset.tab}` : el.dataset.cd) : (el ? el.tagName : null); }"
PIN_TITLE = "Pin the view as the address holds it: it gets a list of its own on Home"
# An issue of no project outside the inbox, whose own place is Issues.
ALONE = "18-a-label-nobody-offers"
FEED_ORIGINS = {
    "of the feed": {"label": "The feed: latest issues", "href": "/issues", "kind": "issue", "rows": ["22-draw-the-board", ALONE, "12-fold-the-feed-sections"], "section": None, "feed": "issues"},
    "named like the feed": {"label": "The feed: latest issues", "href": "/issues", "kind": "issue", "rows": ["22-draw-the-board", ALONE, "12-fold-the-feed-sections"], "section": None, "feed": None},
}
TILES = """(found) => found.map((el) => Math.round(el.getBoundingClientRect().top))"""


def without_the_feeds_parts(route: Route) -> None:
    """Answers GET /api/feed as the server does, with latest, open and pins taken out of the answer."""
    answer = route.fetch()
    told = {key: value for key, value in answer.json().items() if key not in ("latest", "open", "pins")}
    route.fulfill(response=answer, body=json.dumps(told), content_type="application/json")


def three_reviews(repo, coduck, note, server, isolated) -> list[str]:
    """Two open reviews of CoDuck and one of CoDuck that is done, none of CoDuck's server; answers their names."""
    rp.seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "second-one", "Draw the second row")
    done, _ = rp.branch_review(repo, coduck, note, "done-one", "Finish the review")
    server.done(done).expect_ok()
    return [first, second, done]


def test_the_bar_holds_the_mark_four_tabs_the_search_the_inbox_and_the_cog_and_no_feed(server, example_state, tab):
    tab.route(lambda url: urlsplit(url).path == "/api/feed", without_the_feeds_parts)
    bar = pf.app_bar(tab)

    tab.goto(server.url("/issues"))

    expect(bar.locator(cd("inbox-count"))).to_have_attribute("data-n", str(len(pf.INBOX)))
    expect(bar.locator(cd("settings-count"))).to_have_attribute("data-n", "1")
    found = bar.evaluate(ORDER)
    assert [hook for hook, _ in found] == ["brand", "app-tab reviews", "app-tab projects", "app-tab issues", "app-tab products", "search", "inbox", "settings"]
    lefts = [left for _, left in found]
    assert lefts == sorted(lefts)
    nav = bar.locator('nav[aria-label="Pages"]')
    expect(nav.locator(cd("app-tab"))).to_have_count(4)
    for which, words, address in TABS:
        expect(npg.app_tab(tab, which)).to_have_text(words)
        expect(npg.app_tab(tab, which)).to_have_attribute("href", address)
    for gone in ("menu", "menu-panel", "new-badge", "feed-views", "feed-view"):
        expect(tab.locator(cd(gone))).to_have_count(0)


def test_the_mark_is_marked_on_home_alone_and_looks_there_as_elsewhere(server, example_state, tab):
    brand = pf.app_bar(tab).locator(cd("brand"))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("page-title"))).to_have_text("Issues")
    elsewhere = brand.evaluate(LOOKS)
    expect(brand).not_to_have_attribute("aria-current", "page")

    tab.goto(server.url("/"))

    expect(tab.locator(cd("page-title"))).to_have_text("Home")
    expect(brand).to_have_attribute("aria-current", "page")
    expect(brand).to_have_attribute("title", "Home")
    expect(brand).to_have_attribute("href", "/")
    assert pf.app_bar(tab).evaluate(CURRENT) == ["brand"]
    assert brand.evaluate(LOOKS) == elsewhere


def test_the_page_shown_marks_its_tab_the_inbox_or_the_cog_and_nothing_else(server, example_state, tab):
    bar = pf.app_bar(tab)

    for address, marked in MARKED.items():
        tab.goto(server.url(address))

        pf.until(lambda want=marked: bar.evaluate(CURRENT) == [want], what=f"{marked} alone marked on {address}")


def test_a_product_found_by_the_search_opens_its_page_under_the_products_tab(server, example_state, tab):
    search = pf.app_bar(tab).locator(cd("search"))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("page-title"))).to_have_text("Issues")

    search.click()
    search.fill("Duckling")
    found = tab.locator(cd("search-result", kind="product", name="3-duckling"))
    expect(found).to_be_visible()
    found.click()

    tab.wait_for_url(server.url("/products/3-duckling"))
    expect(npg.app_tab(tab, "products")).to_have_attribute("aria-current", "page")
    pf.until(lambda: pf.app_bar(tab).evaluate(CURRENT) == ["app-tab products"], what="the Products tab alone marked")


def test_the_cog_holds_the_remote_held_back_problems_and_shortcuts_and_says_so(server, example_state, tab):
    cog = pf.app_bar(tab).locator(cd("settings"))
    count = cog.locator(cd("settings-count"))
    items = tab.locator(cd("settings-menu")).locator(cd("settings-item"))
    tab.goto(server.url("/issues"))

    expect(count).to_have_attribute("data-n", "1")
    expect(cog).to_have_attribute("title", f"{COG}. Needs attention: 4 problems")

    cog.click()

    expect(tab.locator(cd("settings-menu"))).to_be_visible()
    assert items.evaluate_all("(found) => found.map((el) => el.dataset.item)") == ["remote", "held", "problems", "keys"]
    expect(tab.locator(cd("settings-item", item="products"))).to_have_count(0)

    tab.keyboard.press("Escape")
    expect(tab.locator(cd("settings-menu"))).to_have_count(0)
    example_state.commit(
        {
            "issues/i1-no-state.md": None,
            "projects/6-no-state.md": None,
            "issues/6-an-issue-of-a-product-that-is-gone.md": None,
            "issues/12-fold-the-feed-sections.md": sf.issue("Fold the sections of the feed", state="todo", labels=["page"], children=["13-count-the-folded-rows"]),
        }
    )

    expect(count).to_have_attribute("data-n", "0")
    expect(cog).to_have_attribute("title", COG)


def test_the_bar_is_one_line_at_1440_1280_and_1024_and_narrower_the_search_gives_way_first(repo, coduck, note, isolated, server, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    npg.many_new(tab, 120)
    bar = pf.app_bar(tab)
    tab.goto(server.url("/issues"))
    expect(npg.new_count(tab)).to_have_text("99+")

    for width in (1440, 1280, 1024):
        tab.set_viewport_size({"width": width, "height": 900})
        tab.wait_for_timeout(100)
        got = bar.evaluate(MEASURE)

        assert got["spread"] <= 4, (width, got)
        assert got["right"] <= got["width"], (width, got)
        assert not got["sideways"], (width, got)
        assert abs(got["search"] - 220) <= 0.5, (width, got)
        assert got["tabs"] == [[words, 1, True] for words in WORDS], (width, got)
        assert got["icons"] == [True] * len(WORDS), (width, got)

    widths = []
    for width in [1023, *range(1000, 680, -20)]:
        tab.set_viewport_size({"width": width, "height": 900})
        tab.wait_for_timeout(100)
        got = bar.evaluate(MEASURE)
        widths.append(got["search"])

        assert got["tabs"] == [[words, 1, True] for words in WORDS], (width, got)
        assert got["icons"] == [False] * len(WORDS), (width, got)
        assert got["search"] >= (160 if width >= 780 else 90) - 0.5, (width, got)
        assert got["spread"] <= 4, (width, got)
        assert got["right"] <= got["width"], (width, got)
        assert not got["sideways"], (width, got)
    assert widths == sorted(widths, reverse=True)
    assert any(160 + 0.5 < shown < 220 - 0.5 for shown in widths), widths


def test_the_bar_is_focused_in_its_order_from_the_mark_and_the_count_only_while_it_shows(repo, coduck, note, isolated, server, tab):
    rp.seeded(isolated)
    review = rp.opened(coduck, repo.worktree, note)
    tab.goto(server.url("/issues"))
    expect(npg.new_count(tab)).to_have_attribute("data-n", "1")

    stops = []
    for _ in range(9):
        tab.keyboard.press("Tab")
        stops.append(tab.evaluate(ACTIVE))

    assert stops == ["brand", "app-tab reviews", "new-count", "app-tab projects", "app-tab issues", "app-tab products", "search", "inbox", "settings"]

    server.act_ok(review, "direct", "reply", thread="conversation", body="Looking now.")
    expect(npg.new_count(tab)).to_have_count(0)
    tab.reload()
    expect(tab.locator(cd("page-title"))).to_have_text("Issues")
    tab.wait_for_timeout(500)
    expect(npg.new_count(tab)).to_have_count(0)

    stops = []
    for _ in range(8):
        tab.keyboard.press("Tab")
        stops.append(tab.evaluate(ACTIVE))

    assert stops == ["brand", "app-tab reviews", "app-tab projects", "app-tab issues", "app-tab products", "search", "inbox", "settings"]


@pytest.mark.parametrize("which, address, page", [("issues", "/issues?label=core", "Issues"), ("reviews", "/reviews?state=all", "Reviews")])
def test_pin_this_view_says_the_view_gets_a_list_on_home(which, address, page, server, example_state, tab):
    pin = pf.view_pin(tab, which)
    dialog = pf.dialog(tab, "view-pin")
    tab.goto(server.url(address))

    expect(pin).to_have_text("Pin this view")
    expect(pin).to_have_attribute("title", PIN_TITLE)

    pin.click()

    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text(f"It shows on Home, under {page}")
    expect(dialog).not_to_contain_text("feed")

    dialog.locator(cd("field", field="name")).fill("A view of mine")
    dialog.locator(cd("dialog-ok")).click()

    expect(dialog).to_have_count(0)
    expect(pf.toast(tab)).to_contain_text("Pinned the view A view of mine: it shows on Home.")
    expect(pin).to_have_text("Pinned")


def kept_origin(page, server, origin: dict) -> None:
    """Keeps the origin in the tab's session storage, as a version before this one recorded it, and opens ALONE."""
    page.goto(server.url("/issues"))
    expect(page.locator(cd("page-title"))).to_have_text("Issues")
    page.evaluate("(origin) => sessionStorage.setItem('coduck.origin', JSON.stringify(origin))", origin)
    page.goto(server.url(f"/issues/{ALONE}"))


def test_an_origin_of_the_feed_kept_from_before_is_read_as_none(server, example_state, tab):
    kept_origin(tab, server, FEED_ORIGINS["of the feed"])

    back = tab.locator(cd("way-back")).locator(cd("back"))
    expect(back).to_have_text("Issues")
    expect(back).to_have_attribute("href", "/issues")
    expect(tab.locator(f'{cd("back")}[data-feed]')).to_have_count(0)
    expect(tab.locator(cd("way-back"))).not_to_contain_text("The feed")


def test_an_origin_is_known_as_the_feeds_by_its_shape_and_never_by_its_label(server, example_state, tab):
    kept_origin(tab, server, FEED_ORIGINS["named like the feed"])

    back = tab.locator(cd("way-back")).locator(cd("back"))
    walk = tab.locator(cd("way-back")).locator(cd("walk"))
    expect(back).to_have_text("The feed: latest issues")
    expect(back).to_have_attribute("href", "/issues")
    expect(walk).to_have_attribute("data-at", "2")
    expect(walk).to_have_attribute("data-of", "3")
    expect(tab.locator(f'{cd("back")}[data-feed]')).to_have_count(0)


def test_a_product_card_counts_its_open_reviews_as_a_link_to_them(repo, coduck, note, server, isolated, tab):
    first, second, _ = three_reviews(repo, coduck, note, server, isolated)
    card = tab.locator(cd("product-card", name=rp.PRODUCT))
    other = tab.locator(cd("product-card", name=rp.SERVER_PRODUCT))
    tab.goto(server.url("/products"))

    stat = card.locator(cd("stat", stat="reviews"))
    expect(stat).to_have_attribute("data-n", "2")
    expect(stat).to_contain_text("open reviews")
    expect(stat).to_have_text(re.compile(r"^\s*2\s*open reviews\s*$"))
    expect(stat).to_have_attribute("title", "2 open of 3 reviews of this product")
    expect(stat).to_have_attribute("href", f"/reviews?product={rp.PRODUCT}")
    assert card.locator(cd("stat")).evaluate_all("(found) => found.map((el) => el.dataset.stat)") == ["inbox", "projects", "issues", "reviews"]
    none = other.locator(cd("stat", stat="reviews"))
    expect(none).to_have_attribute("data-n", "0")
    expect(none).to_have_text(re.compile(r"^\s*0\s*open reviews\s*$"))
    expect(none).to_have_attribute("title", "0 open of 0 reviews of this product")
    expect(none).to_have_attribute("href", f"/reviews?product={rp.SERVER_PRODUCT}")

    stat.click()

    tab.wait_for_url(server.url(f"/reviews?product={rp.PRODUCT}"))
    rp.expect_shown(pf.section(tab, pf.REST), [first, second])
    expect(pf.facet_value(tab, "product", rp.PRODUCT)).to_have_attribute("aria-pressed", "true")


def test_a_products_page_has_a_fourth_tile_of_its_open_reviews(repo, coduck, note, server, isolated, tab):
    first, _, _ = three_reviews(repo, coduck, note, server, isolated)
    tiles = tab.locator(cd("view-tile"))
    tile = tab.locator(cd("view-tile", view="reviews"))
    tab.goto(server.url(f"/products/{rp.PRODUCT}"))

    expect(tile).to_have_attribute("data-n", "2")
    expect(tile).to_contain_text("Reviews")
    expect(tile).to_contain_text("open, of 3")
    expect(tile).to_have_attribute("href", f"/reviews?product={rp.PRODUCT}")
    assert tiles.evaluate_all("(found) => found.map((el) => el.dataset.view)") == ["inbox", "projects", "issues", "reviews"]

    for width in (1440, 1024):
        tab.set_viewport_size({"width": width, "height": 900})
        tab.wait_for_timeout(100)

        assert len(set(tiles.evaluate_all(TILES))) == 1, width

    tab.set_viewport_size({"width": 860, "height": 900})
    tab.wait_for_timeout(100)
    tops = tiles.evaluate_all(TILES)

    assert tops[0] == tops[1] < tops[2] == tops[3], tops

    tab.set_viewport_size(pf.VIEWPORT)
    tile.click()

    tab.wait_for_url(server.url(f"/reviews?product={rp.PRODUCT}"))
    row = rp.row(tab, first)
    expect(row).to_be_visible()
    row.locator(f'a[href="{row.get_attribute("data-href")}"]').first.click()

    tab.wait_for_url(lambda url: urlsplit(url).path.startswith("/reviews/"))
    expect(tab.locator(cd("way-back")).locator(cd("back"))).to_have_text("Reviews (CoDuck)")
    expect(tab.locator(cd("way-back")).locator(cd("back"))).to_have_attribute("href", f"/reviews?product={rp.PRODUCT}")
