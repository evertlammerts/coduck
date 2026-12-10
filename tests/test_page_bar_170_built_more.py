"""What the build of the top bar of 1.7.0, of New for you and of Products does beyond the tests of its rules: the count
on the Reviews tab changes in place, so that a focus on it stays, takes Enter as a plain click on the Reviews list and
keeps the facets there; the way back from New for you with another filter, and from its Starred; an empty Everything
else beside a starred review new for you; a product's count of one open review in the singular; the counts of a
product leave out a review CoDuck cannot read and one under no product; and the bar reads nothing the feed alone read;
through the page's data-cd hooks."""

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
