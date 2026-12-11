"""What the build of the top bar of 1.7.0, of New for you and of Products does beyond the tests of its rules: the count
on the Reviews tab changes in place, so that a focus on it stays, takes Enter as a plain click on the Reviews list and
keeps the facets there; the way back from New for you with another filter, and from its Starred; an empty Everything
else beside a starred review new for you; a product's count of one open review in the singular; the counts of a
product leave out a review CoDuck cannot read and one under no product; Products and a product read the listing once;
the bar reads nothing the feed alone read; and below 1024 px the tabs drop their icons and the bar fits the window
down to 700 px; through the page's data-cd hooks."""

import json
import re
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Route, expect

import newpage as npg
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import REST, STARRED, cd

expect.set_options(timeout=10_000)

# The reads the feed made beside GET /api/feed: the summary of the comments and the pinned views.
FEEDS_OWN = ("/api/comments", "/api/pins/views")
NO_MATCH = "No other review is kept by the filters."


def open_row(page, name: str) -> None:
    """Opens the review by a click on the title of its row, and waits for its page."""
    row = rp.row(page, name)
    expect(row).to_be_visible()
    address = row.get_attribute("data-href")
    row.locator(f'a[href="{address}"]').first.click()
    page.wait_for_url(lambda url: urlsplit(url).path == address)


def back(page):
    return page.locator(cd("way-back")).locator(cd("back"))


def test_the_way_back_from_new_for_you_with_a_label_names_both_as_the_other_states_do(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    labelled, _ = rp.branch_review(repo, coduck, note, "labelled-one", "Fold the labelled rows", "-l", "page")
    starred, _ = rp.branch_review(repo, coduck, note, "starred-one", "Count the starred rows", "-l", "page")
    pf.star(server, "reviews", starred)
    address = "/reviews?state=new&label=page"
    tab.goto(server.url(address))
    pf.expect_sections(tab, [starred], [labelled], hook="row")

    open_row(tab, labelled)

    expect(back(tab)).to_have_text("Reviews (new for you, labelled page)")
    expect(back(tab)).to_have_attribute("href", address)

    tab.goto(server.url(address))
    pf.expect_sections(tab, [starred], [labelled], hook="row")
    open_row(tab, starred)

    expect(back(tab)).to_have_text("Reviews: starred (new for you, labelled page)")


def test_an_empty_everything_else_beside_a_starred_review_new_for_you_keeps_the_words_of_the_filters(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    review = rp.opened(coduck, repo.worktree, note)
    pf.star(server, "reviews", review)

    tab.goto(server.url("/reviews?state=new"))

    pf.expect_sections(tab, [review], [], hook="row")
    expect(pf.section(tab, REST).locator(cd("empty"))).to_have_text(NO_MATCH)
    expect(pf.section(tab, STARRED).locator(cd("empty"))).to_have_count(0)


def test_a_click_on_the_count_keeps_the_facets_of_the_list(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    review, _ = rp.branch_review(repo, coduck, note, "labelled-one", "Fold the labelled rows", "-l", "page")
    tab.goto(server.url(f"/reviews?product={rp.PRODUCT}&label=page&state=done"))
    expect(npg.new_count(tab)).to_have_attribute("data-n", "1")
    tab.evaluate(npg.MARK)

    npg.new_count(tab).click()

    pf.expect_sections(tab, [], [review], hook="row")
    pf.until(lambda: parse_qs(urlsplit(tab.url).query) == {"product": [rp.PRODUCT], "label": ["page"], "state": ["new"]}, what="the facets kept beside New for you")
    assert (pf.chosen(tab, "product"), pf.chosen(tab, "label")) == ([rp.PRODUCT], ["page"])
    assert npg.stayed(tab)


def test_the_count_changes_in_place_and_the_focus_on_it_stays(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    count = npg.new_count(tab)
    tab.goto(server.url("/projects"))
    expect(count).to_have_attribute("data-n", "1")
    expect(pf.app_bar(tab).get_by_role("link", name="1 review new for you", exact=True)).to_have_count(1)
    count.focus()
    tab.evaluate("() => { window.coduckCount = document.activeElement; }")

    rp.branch_review(repo, coduck, note, "second-one", "Draw the second row")

    expect(count).to_have_attribute("data-n", "2")
    expect(count).to_have_attribute("aria-label", "2 reviews new for you")
    assert tab.evaluate("() => document.activeElement === window.coduckCount && document.activeElement.dataset.cd === 'new-count'")


def test_enter_on_the_count_shows_new_for_you_in_place_on_the_list(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note)
    seen, _ = rp.branch_review(repo, coduck, note, "seen-one", "Fold the answered threads")
    server.act_ok(seen, "direct", "reply", thread="conversation", body="Looking now.")
    tab.goto(server.url("/reviews"))
    rp.expect_shown(pf.section(tab, REST), [seen, first])
    tab.evaluate(npg.MARK)

    npg.new_count(tab).focus()
    tab.keyboard.press("Enter")

    pf.expect_sections(tab, [], [first], hook="row")
    expect(tab).to_have_url(server.url("/reviews?state=new"))
    assert npg.stayed(tab)
    assert tab.evaluate("() => document.activeElement.dataset.cd") == "new-count"


def test_one_open_review_of_a_product_is_counted_in_the_singular(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    stat = tab.locator(cd("product-card", name=rp.PRODUCT)).locator(cd("stat", stat="reviews"))
    tab.goto(server.url("/products"))

    expect(stat).to_have_attribute("data-n", "1")
    expect(stat).to_have_text(re.compile(r"^\s*1\s*open review\s*$"))
    expect(stat).to_have_attribute("title", "1 open of 1 review of this product")

    tab.goto(server.url(f"/products/{rp.PRODUCT}"))

    expect(tab.locator(cd("view-tile", view="reviews"))).to_contain_text("open, of 1")


def no_product(route: Route) -> None:
    """Answers the listing as the server does, with each review's product named but gone, as when its file was taken
    away."""
    answer = route.fetch()
    reviews = [r | {"product": {**r["product"], "title": None}} for r in answer.json()["reviews"]]
    route.fulfill(response=answer, body=json.dumps({"reviews": reviews}), content_type="application/json")


def test_a_products_counts_leave_out_a_review_that_cannot_be_read_and_one_under_no_product(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    stat = tab.locator(cd("product-card", name=rp.PRODUCT)).locator(cd("stat", stat="reviews"))
    npg.many_new(tab, 3, refused=[f"{rp.PRODUCT}:cannot-be-read"])

    tab.goto(server.url("/products"))

    expect(stat).to_have_attribute("data-n", "3")
    expect(stat).to_have_attribute("title", "3 open of 3 reviews of this product")

    tab.unroute_all()
    tab.route(lambda url: urlsplit(url).path == npg.LISTING, no_product)
    tab.goto(server.url("/products"))

    expect(stat).to_have_attribute("data-n", "0")
    expect(stat).to_have_attribute("title", "0 open of 0 reviews of this product")


def test_the_bar_reads_nothing_that_the_feed_alone_read(server, example_state, tab):
    asked = rp.requests(tab)

    tab.goto(server.url("/problems"))

    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", str(len(pf.INBOX)))
    tab.wait_for_timeout(1000)
    assert "/api/feed" in asked
    assert [path for path in asked if path in FEEDS_OWN] == []


def test_products_and_a_product_read_the_listing_of_reviews_once(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    for address, shown in (("/products", cd("stat", stat="reviews")), (f"/products/{rp.PRODUCT}", cd("view-tile", view="reviews"))):
        asked = rp.requests(tab)

        tab.goto(server.url(address))

        expect(tab.locator(shown).first).to_have_attribute("data-n", "1")
        expect(npg.new_count(tab)).to_have_attribute("data-n", "1")
        tab.wait_for_timeout(1000)
        assert asked.count(npg.LISTING) == 1, (address, asked)


# What the bar holds at the width shown: whether it lies on one line and inside the window, the search's width, and
# whether the tabs show their icons and keep their words on one line each.
FITS = """(bar) => {
  const items = [...bar.querySelectorAll("[data-cd=brand], [data-cd=app-tab], [data-cd=new-count], [data-cd=inbox], [data-cd=settings]")];
  const field = bar.querySelector("[data-cd=search]").closest("label");
  const boxes = [...items, field].map((el) => el.getBoundingClientRect());
  const mids = boxes.map((b) => b.top + b.height / 2);
  const tabs = [...bar.querySelectorAll("[data-cd=app-tab]")];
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
    icons: tabs.map((el) => { const ic = el.querySelector(".ic"); return !!ic && ic.getBoundingClientRect().width > 0; }),
    words: tabs.map((el) => [el.textContent.trim(), lines(el), el.scrollWidth <= el.clientWidth]),
  };
}"""
WORDS = ["Reviews", "Projects", "Issues", "Products"]


def test_below_1024_the_tabs_drop_their_icons_and_the_bar_fits_the_window_at_860_760_and_700(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note)
    npg.many_new(tab, 120)
    bar = pf.app_bar(tab)
    for address in ("/issues", f"/reviews/{name}"):
        tab.set_viewport_size({"width": 1024, "height": 900})
        tab.goto(server.url(address))
        expect(npg.new_count(tab)).to_have_text("99+")
        assert all(bar.evaluate(FITS)["icons"]), address
        seen = []
        for width in (860, 760, 700):
            tab.set_viewport_size({"width": width, "height": 900})
            tab.wait_for_timeout(150)

            got = bar.evaluate(FITS)

            assert got["spread"] <= 2, (address, width, got)
            assert got["right"] <= got["width"] + 0.5, (address, width, got)
            assert not got["sideways"], (address, width, got)
            assert [words for words, _, _ in got["words"]] == WORDS, (address, width, got)
            assert all(lines == 1 and whole for _, lines, whole in got["words"]), (address, width, got)
            assert 90 - 0.5 <= got["search"] <= 220 + 0.5, (address, width, got)
            assert not any(got["icons"]), (address, width, got)
            seen.append(got)
        assert seen[0]["search"] >= 220 - 0.5, (address, seen[0])
        assert [got["search"] for got in seen] == sorted((got["search"] for got in seen), reverse=True), (address, seen)



# Every count of Home's other open reviews from now on, read after each change of the page.
SEEN = """() => {
  window.coduckSeen = [];
  const at = () => document.querySelector("[data-cd=home-list][data-list=others][data-kind=review]");
  new MutationObserver(() => { const el = at(); if (el) window.coduckSeen.push(el.dataset.n); }).observe(document.getElementById("app"), { subtree: true, childList: true, attributes: true });
}"""


def test_a_listing_read_before_a_later_one_was_kept_never_replaces_it(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    stat = tab.locator(cd("home-list", list="others", kind="review"))
    tab.goto(server.url("/"))
    expect(stat).to_have_attribute("data-n", "1")
    expect(npg.new_count(tab)).to_have_attribute("data-n", "1")
    # The listing keeps the version it read first, while Home reads the second review by itself.
    versions = pf.failing(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/version")
    rp.branch_review(repo, coduck, note, "second-one", "Draw the second row")
    expect(stat).to_have_attribute("data-n", "2")
    versions.on = False
    early = pf.late(tab, lambda method, url: method == "GET" and urlsplit(url).path == npg.LISTING, count=1)
    tab.evaluate("() => import('/static/list.js').then((list) => { list.loadListing(true); })")
    pf.until(lambda: tab.evaluate("true") and len(early.held) == 1, what="the early read of the listing held")

    rp.branch_review(repo, coduck, note, "third-one", "Draw the third row")

    expect(stat).to_have_attribute("data-n", "3")
    tab.evaluate(SEEN)

    early.deliver()

    tab.wait_for_timeout(1500)
    expect(stat).to_have_attribute("data-n", "3")
    expect(npg.new_count(tab)).to_have_attribute("data-n", "3")
    assert set(tab.evaluate("() => window.coduckSeen")) <= {"3"}


LOST = """(bar) => {
  const box = (el) => el.getBoundingClientRect();
  const lost = bar.querySelector("[data-cd=watch-lost]");
  const items = [...bar.querySelectorAll("[data-cd=brand], [data-cd=app-tab], [data-cd=new-count], [data-cd=watch-lost], [data-cd=inbox], [data-cd=settings]"), bar.querySelector("[data-cd=search]").closest("label")];
  const mids = items.map((el) => box(el).top + box(el).height / 2);
  return {
    spread: Math.max(...mids) - Math.min(...mids),
    right: Math.max(...items.map((el) => box(el).right)),
    width: document.documentElement.clientWidth,
    sideways: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    search: box(bar.querySelector("[data-cd=search]").closest("label")).width,
    wordsShown: box(lost).width > 60,
    text: lost.textContent.trim(),
    title: lost.getAttribute("title"),
  };
}"""


def test_the_notice_of_a_lost_watch_gives_way_first_and_the_bar_fits_at_1024_860_780_and_700(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    npg.many_new(tab, 120)
    bar = pf.app_bar(tab)
    tab.set_viewport_size({"width": 1024, "height": 900})
    tab.goto(server.url("/issues"))
    expect(npg.new_count(tab)).to_have_text("99+")
    tab.route(lambda url: urlsplit(url).path == "/api/state/watch", lambda route: route.abort())
    expect(bar.locator(cd("watch-lost"))).to_be_visible(timeout=15_000)
    expect(bar.get_by_text("Not following changes")).to_have_count(1)

    for width, floor in ((1024, 160), (860, 160), (780, 160), (700, 90)):
        tab.set_viewport_size({"width": width, "height": 900})
        tab.wait_for_timeout(150)

        got = bar.evaluate(LOST)

        assert got["spread"] <= 2, (width, got)
        assert got["right"] <= got["width"] + 0.5, (width, got)
        assert not got["sideways"], (width, got)
        assert got["search"] >= floor - 0.5, (width, got)
        assert got["wordsShown"] == (width >= 1024), (width, got)
        assert got["text"] == "Not following changes", (width, got)
        assert "Not following changes" in got["title"], (width, got)
