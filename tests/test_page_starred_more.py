"""Issues and the Reviews list of 1.2.0 where the page tests of rules 173 to 190 leave off: a page past the last shows
the last, also once stars move rows away, and the address says so; a box checked stays checked across a page turn;
the field that finds a label keeps its words and the focus through a redraw; a new issue shows on the first page of
its section, under the cursor; the bar reads Pinned for a view that holds the labels shown in another order; an older
read of the stars never undoes a newer one, on the list and on a review's head; no page of the address is clamped
before the stars were read; a held s stars once on both lists; a reload that lands late keeps the newest star of a
review's head; and the Reviews list finds a review by its full name."""

from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import REST, STARRED, cd

expect.set_options(timeout=10_000)


def many(server, isolated) -> tuple[list[str], list[str]]:
    """The 40 open issues of many_issues with every third starred; answers the starred and the others, newest first:
    13 and 27."""
    pf.many_issues(isolated)
    names = [pf.many_name(n) for n in range(pf.MANY, 0, -1)]
    starred = [name for name in names if int(name.split("-", 1)[0]) % 3 == 0]
    for name in reversed(starred):
        pf.star(server, "issues", name)
    return starred, [name for name in names if name not in starred]


def section(page, which: str):
    return page.locator(cd("section", section=which))


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


def settled(tab) -> None:
    """Gives the page a few turns to act on what it was last answered."""
    tab.evaluate("() => new Promise((done) => setTimeout(done, 400))")


def test_a_page_past_the_last_shows_the_last_and_stars_that_empty_it_go_back_one(server, isolated, tab):
    _, rest = many(server, isolated)
    tab.goto(server.url("/issues?page=9&spage=7"))

    expect(section(tab, REST).locator(cd("pager"))).to_have_attribute("data-page", "2")
    expect(section(tab, STARRED).locator(cd("pager"))).to_have_attribute("data-page", "2")
    pf.expect_names(section(tab, REST).locator(cd("issue-row")), rest[25:])
    pf.until(lambda: query(tab) == {"page": ["2"], "spage": ["2"]}, what="the address naming the last pages")

    for name in rest[25:]:
        section(tab, REST).locator(cd("issue-row", name=name)).locator(cd("star")).click()

    expect(section(tab, REST).locator(cd("pager"))).to_have_attribute("data-page", "1")
    expect(section(tab, REST).locator(cd("issue-row"))).to_have_count(25)
    pf.until(lambda: "page" not in query(tab), what="the address back on the first page of Everything else")


def test_a_box_checked_stays_checked_across_a_page_turn(server, isolated, tab):
    _, rest = many(server, isolated)
    tab.goto(server.url("/issues"))
    selected = pf.bar(tab, "issues").locator(cd("bar-selected"))
    first = section(tab, REST).locator(cd("issue-row", name=rest[0])).locator(cd("row-check"))

    first.click()
    section(tab, REST).locator(cd("page-next")).click()
    expect(section(tab, REST).locator(cd("pager"))).to_have_attribute("data-page", "2")
    section(tab, REST).locator(cd("issue-row", name=rest[25])).locator(cd("row-check")).click()

    expect(selected).to_have_attribute("data-n", "2")
    expect(selected).to_have_attribute("data-total", str(pf.MANY))
    section(tab, REST).locator(cd("page-prev")).click()
    expect(first).to_be_checked()


def test_the_field_that_finds_a_label_keeps_its_words_and_the_focus_through_a_redraw(server, isolated, tab):
    starred, _ = many(server, isolated)
    tab.goto(server.url("/issues"))
    find = tab.locator(cd("facet-find"))
    find.click()
    find.press_sequentially("ma")
    expect(tab.locator(cd("facet", facet="label")).locator(cd("facet-value"))).to_have_count(1)

    pf.unstar(server, "issues", starred[0])

    expect(section(tab, STARRED)).to_have_attribute("data-n", str(len(starred) - 1))
    expect(find).to_have_value("ma")
    expect(find).to_be_focused()
    pf.expect_attrs(tab.locator(cd("facet", facet="label")).locator(cd("facet-value")), "data-value", ["maple"])


def test_a_new_issue_shows_on_the_first_page_of_its_section_under_the_cursor(server, isolated, tab):
    many(server, isolated)
    tab.goto(server.url("/issues?page=2"))
    expect(section(tab, REST).locator(cd("pager"))).to_have_attribute("data-page", "2")

    tab.locator(cd("new-issue")).click()
    dialog = pf.dialog(tab, "new-issue")
    dialog.locator(cd("field", field="title")).fill("A new issue of the reader")
    dialog.locator(cd("dialog-ok")).click()

    made = section(tab, REST).locator(cd("issue-row", name="41-a-new-issue-of-the-reader"))
    expect(made).to_have_attribute("aria-current", "true")
    expect(made).to_be_in_viewport()
    expect(section(tab, REST).locator(cd("pager"))).to_have_attribute("data-page", "1")


def test_the_bar_reads_pinned_for_a_view_of_the_labels_shown_in_another_order(server, isolated, tab):
    many(server, isolated)
    server.post("/api/pins/views", {"name": "Two trees", "page": "issues", "query": "label=yew&label=pine"}).expect_ok()

    tab.goto(server.url("/issues?label=pine&label=yew"))

    expect(pf.view_pin(tab)).to_have_text("Pinned")
    expect(pf.view_pin(tab)).to_have_attribute("data-name", "Two trees")
    expect(tab.locator(cd("page-count"))).to_have_text("the pinned view Two trees")


def is_stars(method: str, url: str) -> bool:
    return method == "GET" and urlsplit(url).path == "/api/pins/stars"


class Late:
    """The first read of the stars from now on, answered as the server answered it when it was asked, but only on
    release: an older read that lands after a newer one."""

    def __init__(self, tab) -> None:
        self.route = None
        self.answer = None
        tab.route("**/*", self.handle)

    def handle(self, route) -> None:
        if self.route is None and is_stars(route.request.method, route.request.url):
            self.answer = route.fetch()
            self.route = route
        else:
            route.fallback()

    def release(self) -> None:
        assert self.route is not None, "no read of the stars was held"
        self.route.fulfill(response=self.answer)


def some_reviews(repo, coduck, note, isolated, n: int) -> list[str]:
    """n open reviews, each of a branch of its own; answers their names in the order opened."""
    rp.seeded(isolated)
    return [rp.branch_review(repo, coduck, note, f"branch-{k}", f"Change the part {k}")[0] for k in range(1, n + 1)]


def test_an_older_read_of_the_stars_never_undoes_a_newer_one_on_the_reviews_list(repo, coduck, note, server, isolated, tab):
    first, *_ = some_reviews(repo, coduck, note, isolated, 2)
    old = Late(tab)
    tab.goto(server.url("/reviews"))
    row = section(tab, REST).locator(cd("row", name=first))
    expect(row).to_be_visible()
    rp.pumped(tab, lambda: old.route is not None, what="the first read of the stars held")

    row.locator(cd("star")).click()

    starred = section(tab, STARRED).locator(cd("row", name=first))
    expect(starred.locator(cd("star"))).to_have_attribute("aria-pressed", "true")
    old.release()
    settled(tab)
    expect(starred.locator(cd("star"))).to_have_attribute("aria-pressed", "true")
    expect(section(tab, REST).locator(cd("row", name=first))).to_have_count(0)


def test_an_older_read_of_the_stars_never_undoes_a_newer_one_on_a_reviews_head(repo, coduck, note, server, isolated, tab):
    name = some_reviews(repo, coduck, note, isolated, 1)[0]
    tab.goto(rp.address(server, name))
    head_star = rp.head(tab).locator(cd("star"))
    expect(head_star).to_have_attribute("aria-pressed", "false")
    old = Late(tab)
    pf.star(server, "reviews", name)
    rp.pumped(tab, lambda: old.route is not None, what="the read of the stars after another tab's star held")

    pf.unstar(server, "reviews", name)
    coduck.ok(repo.root.parent / f"{repo.name}-branch-1", "review", "reply", "conversation", note("A word that moves the review."))

    expect(rp.conversation(tab)).to_contain_text("A word that moves the review.")
    old.release()
    settled(tab)
    expect(head_star).to_have_attribute("aria-pressed", "false")


def test_a_held_read_of_the_stars_does_not_hold_up_the_review(repo, coduck, note, server, isolated, tab):
    name = some_reviews(repo, coduck, note, isolated, 1)[0]
    pf.star(server, "reviews", name)
    old = Late(tab)

    tab.goto(rp.address(server, name))
    rp.pumped(tab, lambda: old.route is not None, what="the first read of the stars held")

    expect(rp.head(tab)).to_be_visible(timeout=5000)
    expect(rp.conversation(tab)).to_be_visible(timeout=5000)
    old.release()
    expect(rp.head(tab).locator(cd("star"))).to_have_attribute("aria-pressed", "true")


def test_no_page_of_the_reviews_list_is_clamped_before_the_stars_were_read(repo, coduck, note, server, isolated, tab):
    names = some_reviews(repo, coduck, note, isolated, 12)
    for name in names[:11]:
        pf.star(server, "reviews", name)
    held = pf.hold(tab, is_stars)
    tab.goto(server.url("/reviews?spage=2"))
    expect(section(tab, REST).locator(cd("row"))).to_have_count(12)
    rp.pumped(tab, lambda: held.seen >= 1, what="the first read of the stars held")
    settled(tab)

    assert query(tab) == {"spage": ["2"]}
    held.release()

    expect(section(tab, STARRED).locator(cd("pager"))).to_have_attribute("data-page", "2")
    expect(section(tab, STARRED).locator(cd("row"))).to_have_count(1)
    assert query(tab) == {"spage": ["2"]}


def test_no_page_of_issues_is_clamped_while_the_stars_were_not_read(server, isolated, tab):
    starred, _ = many(server, isolated)
    pf.fail(tab, is_stars, status=500, error="the pins file is out of reach for a moment")

    tab.goto(server.url("/issues?spage=2"))

    expect(section(tab, STARRED).locator(cd("pager"))).to_have_attribute("data-page", "2")
    pf.expect_names(section(tab, STARRED).locator(cd("issue-row")), starred[10:])
    assert query(tab) == {"spage": ["2"]}


def test_a_held_s_stars_once_on_both_lists(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, {"issues/7-a-task-to-star.md": sf.issue("A task to star", state="todo")})
    rp.branch_review(repo, coduck, note, "branch-1", "Change the part 1")
    writes: list[str] = []
    tab.on("request", lambda request: writes.append(request.method) if request.method in ("PUT", "DELETE") and urlsplit(request.url).path.startswith("/api/pins/stars/") else None)
    for address, hook in (("/reviews", "row"), ("/issues", "issue-row")):
        tab.goto(server.url(address))
        row = section(tab, REST).locator(cd(hook)).first
        expect(row).to_be_visible()
        before = len(writes)
        tab.keyboard.press("j")
        expect(row).to_have_attribute("aria-current", "true")

        tab.keyboard.down("s")
        expect(section(tab, STARRED).locator(cd(hook))).to_have_count(1)
        settled(tab)
        for _ in range(3):
            tab.keyboard.down("s")
            settled(tab)
        tab.keyboard.up("s")

        expect(section(tab, STARRED).locator(cd(hook))).to_have_count(1)
        assert len(writes) - before == 1, (address, writes)


def test_a_reload_that_lands_late_keeps_the_newest_star_of_a_reviews_head(repo, coduck, note, server, isolated, tab):
    name = some_reviews(repo, coduck, note, isolated, 1)[0]
    tab.goto(rp.address(server, name))
    head_star = rp.head(tab).locator(cd("star"))
    expect(head_star).to_have_attribute("aria-pressed", "false")
    answered: list[int] = []
    tab.on("response", lambda response: answered.append(reads.seen) if urlsplit(response.url).path == "/api/pins/stars" else None)
    reads = pf.hold(tab, lambda method, url: method == "GET" and urlsplit(url).path == f"/api/reviews/{name}", count=20)
    coduck.ok(repo.root.parent / f"{repo.name}-branch-1", "review", "reply", "conversation", note("A word that moves the review."))
    rp.pumped(tab, lambda: any(answered), what="the reload's read of the review held, and its read of the stars answered")

    pf.star(server, "reviews", name)

    expect(head_star).to_have_attribute("aria-pressed", "true")
    oldest = reads.routes.pop(0)
    oldest.fallback()
    expect(rp.conversation(tab)).to_contain_text("A word that moves the review.")
    settled(tab)
    expect(head_star).to_have_attribute("aria-pressed", "true")
    reads.release()


def test_the_reviews_list_finds_a_review_by_its_full_name(repo, coduck, note, server, isolated, tab):
    _, second = some_reviews(repo, coduck, note, isolated, 2)
    tab.goto(server.url("/reviews"))
    expect(section(tab, REST).locator(cd("row"))).to_have_count(2)

    tab.locator(cd("list-search")).fill(second)

    pf.expect_names(section(tab, REST).locator(cd("row")), [second])
