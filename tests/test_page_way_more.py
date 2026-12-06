"""The way back of rules 192 to 199 in cases the oracle leaves open: Enter on a board, a row the board no longer shows
on the way back, a link inside a row to another kind of thing, the review the page shows among the rows of the feed's
part, a tab whose session storage refuses every write, a review's page that reads the listing once, and a line whose
room stands from the first draw, so that its words arriving move nothing; through the data-cd hooks of part 4 of the
1.2.0 design."""

from urllib.parse import urlsplit

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

FEED = "1-the-feed"
BOARD = ["9-pin-from-the-keyboard", "12-fold-the-feed-sections", "13-count-the-folded-rows", "22-draw-the-board", "26-keys-for-the-board"]
DRAW = "22-draw-the-board"
NO_LIST = "No list was opened in this tab."
# Every top the first line of a review or the head of an issue has had since it first stood in this load of the page,
# frame by frame.
TOPS = """(() => {
  window.tops = [];
  const look = () => {
    const el = document.querySelector("[data-cd=review-head], [data-cd=head][data-kind=issue]");
    if (el) {
      const top = Math.round(el.getBoundingClientRect().top);
      if (window.tops[window.tops.length - 1] !== top) window.tops.push(top);
    }
    requestAnimationFrame(look);
  };
  requestAnimationFrame(look);
})();"""
REFUSING = "Storage.prototype.setItem = function () { throw new DOMException('the quota is spent', 'QuotaExceededError'); };"


def way(page):
    return page.locator(cd("way-back"))


def expect_line(page, label: str, at: int | None = None, of: int | None = None, note: str | None = None) -> None:
    expect(way(page).locator(cd("back"))).to_have_text(label)
    if at is None:
        expect(way(page).locator(cd("walk"))).to_have_count(0)
    else:
        expect(way(page).locator(cd("walk"))).to_have_attribute("data-at", str(at))
        expect(way(page).locator(cd("walk"))).to_have_attribute("data-of", str(of))
    if note is None:
        expect(way(page).locator(cd("way-note"))).to_have_count(0)
    else:
        expect(way(page).locator(cd("way-note"))).to_have_text(note)


def open_board(page, server) -> None:
    page.goto(server.url(f"/projects/{FEED}"))
    pf.expect_names(page.locator(cd("board-row")), BOARD)


def test_enter_on_the_cursor_of_a_board_records(server, example_state, tab):
    open_board(tab, server)
    tab.keyboard.press("j")
    tab.keyboard.press("j")
    expect(tab.locator(cd("board-row", name="12-fold-the-feed-sections"))).to_have_attribute("aria-current", "true")

    tab.keyboard.press("Enter")

    expect(tab).to_have_url(server.url("/issues/12-fold-the-feed-sections"))
    expect_line(tab, "The feed: board", 2, 5)
    expect(way(tab).locator(cd("back"))).to_have_attribute("href", f"/projects/{FEED}")


def test_a_row_the_board_no_longer_shows_gets_no_cursor_when_it_shows_again(server, example_state, tab):
    open_board(tab, server)
    tab.locator(cd("board-row", name=DRAW)).locator(".ck-row-meta").click()
    expect_line(tab, "The feed: board", 4, 5)
    example_state.commit({f"issues/{DRAW}.md": sf.issue("Draw the board", state="complete", labels=["page"])})

    way(tab).locator(cd("back")).click()

    pf.expect_names(tab.locator(cd("board-row")), [n for n in BOARD if n != DRAW])
    tab.locator(cd("bar-state", value="all")).click()
    expect(tab.locator(cd("board-row", name=DRAW))).to_be_visible()
    expect(tab.locator(cd("board-row") + '[aria-current="true"]')).to_have_count(0)


def test_a_link_inside_a_row_to_another_kind_of_thing_records_nothing(server, example_state, tab):
    tab.goto(server.url(f"/projects/{FEED}?tab=reviews"))
    named_by = tab.locator(cd("review-row", name="12-render-the-profile")).locator(cd("issue-ref", name="13-count-the-folded-rows"))

    named_by.click()

    expect(tab).to_have_url(server.url("/issues/13-count-the-folded-rows"))
    expect_line(tab, "The feed: board", note=NO_LIST)


def test_a_tab_whose_storage_refuses_writes_shows_the_own_place(server, example_state, tab):
    tab.add_init_script(REFUSING)
    open_board(tab, server)

    tab.locator(cd("board-row", name=DRAW)).locator(".ck-row-meta").click()

    expect(tab).to_have_url(server.url(f"/issues/{DRAW}"))
    expect_line(tab, "The feed: board", note=NO_LIST)
    expect(way(tab).locator(cd("back"))).to_have_attribute("href", f"/projects/{FEED}")


def test_the_review_the_page_shows_counts_among_the_rows_of_the_feeds_part(repo, coduck, note, server, isolated, tab):
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")
    tab.goto(rp.address(server, first))
    expect_line(tab, "Reviews", note=NO_LIST)
    panel = pf.open_feed(tab)
    opened = panel.locator(cd("menu-group", group="open")).locator(cd("menu-row"))
    expect(opened).to_have_count(2)
    order = opened.evaluate_all(pf.NAMES)
    expect(opened.locator(f'xpath=self::*[@data-name="{first}"]')).to_have_attribute("aria-current", "page")

    panel.locator(cd("menu-row", name=second)).click()

    tab.wait_for_url(rp.address(server, second))
    expect_line(tab, "The feed: open reviews", order.index(second) + 1, 2)
    neighbour = way(tab).locator(cd("walk-next" if order.index(second) == 0 else "walk-prev"))
    expect(neighbour).to_have_attribute("href", f"/reviews/{first}")


def test_a_reviews_page_reads_the_listing_once_with_and_without_an_origin(repo, coduck, note, server, isolated, tab):
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")
    asked: list[str] = []
    tab.on("request", lambda r: asked.append(r.url) if r.method == "GET" and urlsplit(r.url).path == "/api/reviews" else None)
    tab.goto(rp.address(server, first))

    expect_line(tab, "Reviews", note=NO_LIST)
    tab.wait_for_timeout(1_000)
    assert len(asked) == 1

    panel = pf.open_feed(tab)
    order = panel.locator(cd("menu-group", group="open")).locator(cd("menu-row")).evaluate_all(pf.NAMES)
    asked.clear()
    panel.locator(cd("menu-row", name=second)).click()

    tab.wait_for_url(rp.address(server, second))
    expect_line(tab, "The feed: open reviews", order.index(second) + 1, 2)
    neighbour = way(tab).locator(cd("walk-next" if order.index(second) == 0 else "walk-prev"))
    expect(neighbour).to_have_attribute("title", g.TITLE)
    tab.wait_for_timeout(1_000)
    assert len(asked) == 1

    # A first read that fails is the page's to read again, at its next poll, three seconds on.
    late = tab.context.new_page()
    tried: list[str] = []

    def first_fails(route) -> None:
        tried.append(route.request.url)
        if len(tried) == 1:
            route.fulfill(status=503, content_type="application/json", body='{"error": "the listing is down for a moment"}')
        else:
            route.continue_()

    late.route(lambda url: urlsplit(url).path == "/api/reviews", first_fails)
    try:
        late.goto(rp.address(server, first))
        expect(rp.head(late)).to_be_visible()
        late.wait_for_timeout(1_000)
        assert len(tried) == 1
        expect(way(late).locator(cd("back"))).to_have_count(0)

        expect_line(late, "Reviews", note=NO_LIST)
        late.wait_for_timeout(1_000)
        assert len(tried) == 2
    finally:
        late.close()



def watched(context):
    page = context.new_page()
    page.add_init_script(TOPS)
    return page


def tops(page) -> list[int]:
    page.wait_for_timeout(500)
    return page.evaluate("window.tops")


def first_listing_fails(page) -> list[str]:
    tried: list[str] = []

    def handle(route) -> None:
        tried.append(route.request.url)
        if len(tried) == 1:
            route.fulfill(status=503, content_type="application/json", body='{"error": "the listing is down for a moment"}')
        else:
            route.continue_()

    page.route(lambda url: urlsplit(url).path == "/api/reviews", handle)
    return tried


def test_the_line_has_its_room_from_the_first_draw_and_filling_it_moves_nothing(repo, coduck, note, server, example_state, tab):
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")

    page = watched(tab.context)
    tried = first_listing_fails(page)
    page.goto(rp.address(server, first))
    expect(rp.head(page)).to_be_visible()
    expect(way(page).locator(cd("back"))).to_have_count(0)
    expect_line(page, "Reviews", note=NO_LIST)
    assert len(tried) == 2
    assert len(tops(page)) == 1, page.evaluate("window.tops")
    page.close()

    for address in (rp.address(server, first), server.url(f"/issues/{DRAW}")):
        page = watched(tab.context)
        page.goto(address)
        expect(way(page).locator(cd("way-note"))).to_have_text(NO_LIST)
        assert len(tops(page)) == 1, (address, page.evaluate("window.tops"))
        page.close()

    page = watched(tab.context)
    page.goto(rp.address(server, second))
    pf.open_feed(page).locator(cd("menu-row", name=first)).click()
    page.wait_for_url(rp.address(server, first))
    expect(way(page).locator(cd("walk"))).to_have_attribute("data-of", "2")
    expect(way(page).locator("a[data-cd^=walk-]")).to_have_attribute("title", "Tidy the notes")
    assert len(tops(page)) == 1, page.evaluate("window.tops")

    open_board(page, server)
    page.locator(cd("board-row", name=DRAW)).locator(".ck-row-meta").click()
    expect_line(page, "The feed: board", 4, 5)
    expect(way(page).locator(cd("walk-next"))).to_have_attribute("title", "Keys for the board")
    assert len(tops(page)) == 1, page.evaluate("window.tops")
    page.close()


def test_the_own_place_follows_the_issue_while_its_page_is_open(server, example_state, tab):
    name = "4-the-cog-counts-twice"
    page = watched(tab.context)
    page.goto(server.url(f"/issues/{name}"))
    expect_line(page, "The inbox", note=NO_LIST)
    expect(way(page).locator(cd("back"))).to_have_attribute("href", f"/inbox?issue={name}")

    page.locator(cd("head", kind="issue")).locator(cd("issue-state")).click()
    pf.choice(pf.menu(page, "issue-state"), "todo").click()

    expect_line(page, "Issues", note=NO_LIST)
    expect(way(page).locator(cd("back"))).to_have_attribute("href", "/issues")

    page.locator(cd("side", side="part")).locator(cd("add-project")).click()
    pf.choice(pf.menu(page, "project"), "5-an-empty-plan").click()

    expect_line(page, "An empty plan: board", note=NO_LIST)
    expect(way(page).locator(cd("back"))).to_have_attribute("href", "/projects/5-an-empty-plan")
    assert len(tops(page)) == 1, page.evaluate("window.tops")
    page.close()


def test_the_own_place_follows_the_review_while_its_page_is_open(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, {"projects/2-the-review-page.md": sf.project("The review page")})
    name = rp.opened(coduck, repo.worktree, note)
    tab.goto(rp.address(server, name))
    expect_line(tab, "Reviews", note=NO_LIST)

    server.post("/api/projects/2-the-review-page/reviews", {"add": [name]}).expect_ok()

    expect_line(tab, "The review page: reviews", note=NO_LIST)
    expect(way(tab).locator(cd("back"))).to_have_attribute("href", "/projects/2-the-review-page?tab=reviews")


def test_a_click_with_a_modifier_or_the_middle_button_keeps_this_tabs_origin(server, example_state, tab):
    open_board(tab, server)
    tab.locator(cd("board-row", name=DRAW)).locator(".ck-row-meta").click()
    expect_line(tab, "The feed: board", 4, 5)
    panel = pf.open_feed(tab)
    others = panel.locator(cd("feed-issues")).locator(cd("feed-issue") + f":not([data-name='{DRAW}'])")

    clicks = (lambda row: row.click(modifiers=["ControlOrMeta"]), lambda row: row.click(button="middle"), lambda row: row.click(modifiers=["Shift"]))
    for i, click in enumerate(clicks):
        with tab.context.expect_page() as opening:
            click(others.nth(i))
        opening.value.close()

    tab.reload()
    expect_line(tab, "The feed: board", 4, 5)



def always_fails(page, path: str) -> None:
    page.route(lambda url: urlsplit(url).path == path, lambda route: route.fulfill(status=503, content_type="application/json", body='{"error": "it is down for a while"}'))


def star_twice(star) -> None:
    """Stars and unstars from the thing's head: the second click acts only once the first is drawn and its control is
    free again."""
    expect(star).to_have_attribute("aria-pressed", "false")
    star.click()
    expect(star).to_have_attribute("aria-pressed", "true")
    # A click while the first is not yet drawn is ignored and sends nothing, so it is made again.
    for _ in range(20):
        try:
            with star.page.expect_request(lambda r: r.method == "DELETE" and "/api/pins/stars/" in r.url, timeout=500):
                star.click()
            break
        except PlaywrightTimeout:
            continue
    expect(star).to_have_attribute("aria-pressed", "false")


def test_a_way_back_that_cannot_read_its_place_holds_up_no_control(repo, coduck, note, server, isolated, tab):
    issue = "1-a-report-with-no-place-yet"
    rp.seeded(isolated, {f"issues/{issue}.md": sf.issue("A report with no place yet", state="todo")})
    name = rp.opened(coduck, repo.worktree, note)
    review = watched(tab.context)
    always_fails(review, "/api/reviews")
    review.goto(rp.address(server, name))

    star_twice(rp.head(review).locator(cd("star", kind="review", name=name)))
    expect(way(review).locator(cd("back"))).to_have_count(0)
    review.close()

    page = watched(tab.context)
    always_fails(page, "/api/projects")
    page.goto(server.url(f"/issues/{issue}"))

    star_twice(page.locator(cd("head", kind="issue")).locator(cd("star", kind="issue", name=issue)))
    expect(way(page).locator(cd("back"))).to_have_count(0)
    page.close()


def test_an_origin_the_storage_refuses_takes_the_one_of_before_away(server, example_state, tab):
    open_board(tab, server)
    tab.locator(cd("board-row", name=DRAW)).locator(".ck-row-meta").click()
    expect_line(tab, "The feed: board", 4, 5)
    tab.add_init_script(REFUSING)
    tab.goto(server.url("/inbox?issue=4-the-cog-counts-twice"))
    expect(tab.locator(cd("inbox-row", name="4-the-cog-counts-twice"))).to_have_attribute("aria-current", "true")

    tab.locator(cd("open-issue")).click()

    expect(tab).to_have_url(server.url("/issues/4-the-cog-counts-twice"))
    expect_line(tab, "The inbox", note=NO_LIST)


# The return as the next document finds it, before any module of the page reads and takes it away.
SEEN_RETURN = "window.seenReturn = JSON.parse(sessionStorage.getItem('coduck.return'));"


def test_the_return_carries_the_label_of_the_line_it_left(server, example_state, tab):
    open_board(tab, server)
    tab.locator(cd("board-row", name=DRAW)).locator(".ck-row-meta").click()
    expect_line(tab, "The feed: board", 4, 5)
    tab.add_init_script(SEEN_RETURN)

    way(tab).locator(cd("back")).click()

    expect(tab.locator(cd("board-row", name=DRAW))).to_have_attribute("aria-current", "true")
    assert tab.evaluate("window.seenReturn") == {"path": f"/projects/{FEED}", "kind": "issue", "name": DRAW, "section": None, "label": "The feed: board"}

    page = tab.context.new_page()
    page.add_init_script(SEEN_RETURN)
    page.goto(server.url("/issues/4-the-cog-counts-twice"))
    expect_line(page, "The inbox", note=NO_LIST)
    way(page).locator(cd("back")).click()
    expect(page.locator(cd("inbox-row", name="4-the-cog-counts-twice"))).to_have_attribute("aria-current", "true")
    assert page.evaluate("window.seenReturn")["label"] == "The inbox"
    page.close()
