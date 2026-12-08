"""Home of 1.3.0 where the page tests of rules 214 to 233 leave off: a read that fails once Home has drawn leaves it as
it was drawn, with one toast, and Home draws again from the next read that comes back (rule 229); a row in a project's
card leaves out what the card says, its projects, its product and its labels, so that its title has the room; a row's
chip of the name gives way before its title, keeping the full name in its tooltip, and shows whole where the row has
room; and the way back lands on its row whichever read draws Home first (rule 228)."""

import re
from urllib.parse import urlsplit

from playwright.sync_api import expect

import listcases as cases
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

expect.set_options(timeout=10_000)


def test_a_failed_read_after_home_drew_leaves_it_drawn_with_one_toast(server, isolated, tab):
    cases.seed(isolated)
    tab.goto(server.url("/"))
    others = tab.locator(cd("home-list", list="others", kind="issue"))
    expect(others.locator(cd("issue-row", name=cases.H))).to_be_visible()
    failed = pf.fail(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/issues", count=1, error="the state repository is out of reach for a moment")

    sf.hand_commit(sf.state_path(isolated), {f"issues/{cases.B}.md": sf.issue(cases.TITLES[cases.B], state="paused", labels=["core", "p1"])})

    expect(pf.toast(tab)).to_contain_text("the state repository is out of reach for a moment")
    expect(others.locator(cd("issue-row", name=cases.H))).to_be_visible()
    expect(tab.locator(cd("read-failed"))).to_have_count(0)
    assert len(failed) == 1
    expect(others.locator(cd("issue-row", name=cases.B))).to_have_attribute("data-state", "paused")


SEARCH, RELEASE, BOTH = "1-search-work", "2-release-work", "1-tune-the-release-search"
LONG = "Explain each step of the guide in detail"
WHOLE = "(t) => t.scrollWidth <= t.clientWidth"


def test_a_cards_rows_say_neither_its_project_nor_its_product_and_its_review_title_shows_whole(repo, coduck, note, server, isolated, tab):
    assert len(LONG) == 40
    rp.seeded(
        isolated,
        {
            f"projects/{SEARCH}.md": sf.project("Search work", issues=[BOTH]),
            f"projects/{RELEASE}.md": sf.project("Release work", issues=[BOTH]),
            f"issues/{BOTH}.md": sf.issue("Tune the release search", state="todo", labels=["core"]),
        },
    )
    review, _ = rp.branch_review(repo, coduck, note, "steps", LONG, "-i", SEARCH, "-i", RELEASE, "-l", "page")
    server.put(f"/api/pins/{RELEASE}", {}).expect_ok()
    tab.set_viewport_size({"width": 1400, "height": 900})
    tab.goto(server.url("/"))

    card = tab.locator(cd("home-project", name=RELEASE))
    issue = card.locator(cd("home-list", list="project", kind="issue")).locator(cd("issue-row", name=BOTH))
    line = card.locator(cd("home-list", list="project", kind="review")).locator(cd("review-line", name=review))
    for row, state in ((issue, "issue-state"), (line, "review-state")):
        for hook in ("star", state, "row-title", "num", "when"):
            expect(row.locator(cd(hook))).to_be_visible()
        for hook in ("project-ref", "product-pill", "label"):
            expect(row.locator(cd(hook))).to_have_count(0)
    expect(line.locator(cd("new-mark"))).to_be_visible()
    expect(card.locator(cd("product-pill"))).to_have_count(1)
    expect(line.locator(cd("row-title"))).to_have_text(LONG)
    assert line.locator(cd("row-title")).evaluate(WHOLE), "the title of a card's review row is cut"

    others = tab.locator(cd("home-list", list="others", kind="review")).locator(cd("review-line", name=review))
    expect(others).to_have_count(0)


# A branch whose short form, the chip after a review's title, is longer than a card's row has room for beside LONG.
LONG_BRANCH = "topic/keep-null-arrays-apart-from-empty-ones"
CUT = "(t) => t.scrollWidth > t.clientWidth"


def long_branch_review(repo, coduck, note, isolated) -> str:
    rp.seeded(isolated, {f"projects/{RELEASE}.md": sf.project("Release work")})
    review, _ = rp.branch_review(repo, coduck, note, LONG_BRANCH, LONG, "-i", RELEASE)
    return review


def test_a_rows_chip_gives_way_before_its_title_and_keeps_the_full_name_in_its_tooltip(repo, coduck, note, server, isolated, tab):
    review = long_branch_review(repo, coduck, note, isolated)
    server.put(f"/api/pins/{RELEASE}", {}).expect_ok()
    tab.set_viewport_size({"width": 1400, "height": 900})
    tab.goto(server.url("/"))

    line = tab.locator(cd("home-project", name=RELEASE)).locator(cd("home-list", list="project", kind="review")).locator(cd("review-line", name=review))
    chip = line.locator(cd("num"))
    expect(line.locator(cd("row-title"))).to_have_text(LONG)
    expect(chip).to_have_text(LONG_BRANCH)
    expect(chip).to_have_attribute("title", f"Its name: {review}")
    pf.until(lambda: chip.evaluate(CUT), what="the chip cut")
    assert line.locator(cd("row-title")).evaluate(WHOLE), "the title is cut while the chip could give way"
    for hook in ("star", "review-state", "when"):
        expect(line.locator(cd(hook))).to_be_visible()


def test_a_rows_chip_shows_whole_where_the_row_has_room(repo, coduck, note, server, isolated, tab):
    review = long_branch_review(repo, coduck, note, isolated)
    tab.set_viewport_size({"width": 1500, "height": 900})
    tab.goto(server.url("/reviews"))

    row = rp.row(tab, review)
    chip = row.locator(cd("num"))
    expect(chip).to_have_text(LONG_BRANCH)
    expect(row.locator("a.r-t")).to_have_text(LONG)
    assert chip.evaluate(WHOLE), "the chip is cut in a row that has room for it"
    assert row.locator("a.r-t").evaluate(WHOLE), "the title is cut in a row that has room for it"


# Seven open issues an hour apart, the latest activity last: Home's last list shows the first five of them, the
# newest first, so the oldest stands past Show more.
SEVEN = [f"{n}-sort-the-rows-of-part-{n}" for n in range(1, 8)]


def test_the_way_back_lands_when_a_later_read_draws_home_first(server, isolated, tab):
    commits = [pf.Commit(dict(rp.PRODUCTS), message="Bring in the products\n")]
    commits += [pf.Commit({f"issues/{name}.md": sf.issue(f"Sort the rows of part {n}", state="todo")}) for n, name in enumerate(SEVEN, start=1)]
    pf.seed_history(isolated, commits)
    tab.goto(server.url("/"))
    others = tab.locator(cd("home-list", list="others", kind="issue"))
    others.locator(cd("show-more")).click()
    oldest = others.locator(cd("issue-row", name=SEVEN[0]))
    oldest.locator(cd("row-title")).click()
    tab.wait_for_url(re.compile(rf"/issues/{SEVEN[0]}$"))
    expect(tab.locator(cd("way-back")).locator(cd("back"))).to_have_text("Home: other open issues")

    home = server.url("/")
    held: list = []
    reviews: list[str] = []

    def hold(route):
        asked = route.request
        if asked.method == "GET" and urlsplit(asked.url).path == "/api/issues" and asked.headers.get("referer") == home and not held:
            held.append(route)
        else:
            route.fallback()

    tab.route("**/api/**", hold)
    tab.on("requestfinished", lambda r: reviews.append(r.url) if urlsplit(r.url).path == "/api/reviews" else None)
    tab.locator(cd("way-back")).locator(cd("back")).click()
    tab.wait_for_url(home)
    rp.pumped(tab, lambda: len(held) == 1, what="Home's first read of the issues held")
    rp.pumped(tab, lambda: len(reviews) >= 2, what="Home's read of the reviews and the listing's")
    tab.wait_for_timeout(300)
    held[0].fallback()

    expect(others.locator(cd("issue-row", name=SEVEN[0]))).to_have_attribute("aria-current", "true")
    expect(others).to_have_attribute("data-shown", "7")
    expect(tab.locator('[data-cd=issue-row][aria-current="true"]')).to_have_count(1)
