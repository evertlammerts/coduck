"""The way back of 1.7.0, rules 6.1 to 6.5, 6.7 and 6.8 of the page's round 2, with one origin per tab as the rulings
keep it: a thing that is not among the stored origin's rows shows its own place, and the origin stays for the next
thing that is; without an origin the line is the own place alone, with no words beside it and no N of M; a review's
own place follows the first entry of its line 1, a project's tab Reviews or an issue's page with the review's row
marked; an origin of a shape this version does not read, the feed's among them, counts as none, while one of a board
that 1.6.1 wrote still reads; the page of an issue records an origin when a row of its sections opens a thing, which
holds through a review's tabs, a reload, the walk and Back, and the way back lands on the issue, which then shows its
own place; and the chips of a review's line 1 and the links of its About record nothing. Driven through the data-cd
hooks named in part C's hook file, and line 1 and About by the accessible names their rules give them."""

import json

from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

NOT_A_ROW = "Not one of its rows."
NO_LIST = "No list was opened in this tab."
ORIGIN = "coduck.origin"


def way(page: Page) -> Locator:
    return page.locator(cd("way-back"))


def back(page: Page) -> Locator:
    return way(page).locator(cd("back"))


def expect_own(page: Page, kind: str, name: str, label: str, href: str) -> None:
    """The line of the thing's own place: the way back alone, under the label and to the address, with no N of M and
    neither of the sentences of before."""
    expect(way(page)).to_have_attribute("data-kind", kind)
    expect(way(page)).to_have_attribute("data-name", name)
    expect(back(page)).to_have_text(label)
    expect(back(page)).to_have_attribute("href", href)
    expect(way(page).locator(cd("way-note"))).to_have_count(0)
    expect(way(page).locator(cd("walk"))).to_have_count(0)
    expect(way(page)).not_to_contain_text(NOT_A_ROW)
    expect(way(page)).not_to_contain_text(NO_LIST)


def expect_walk(page: Page, kind: str, name: str, label: str, at: int, of: int, href: str | None = None) -> None:
    """The line of an origin among whose rows the thing is: its label, and at of of."""
    expect(way(page)).to_have_attribute("data-kind", kind)
    expect(way(page)).to_have_attribute("data-name", name)
    expect(back(page)).to_have_text(label)
    if href is not None:
        expect(back(page)).to_have_attribute("href", href)
    expect(way(page).locator(cd("walk"))).to_have_attribute("data-at", str(at))
    expect(way(page).locator(cd("walk"))).to_have_attribute("data-of", str(of))
    expect(way(page).locator(cd("way-note"))).to_have_count(0)


def expect_landed(row: Locator) -> None:
    expect(row).to_have_attribute("aria-current", "true")
    expect(row).to_be_in_viewport()


def history(isolated, files: dict[str, str], issues: list[tuple[str, str]]) -> pf.State:
    """The products of the review page and the files given in one commit, then each issue in a commit of its own an
    hour after the one before, so that the last is the newest."""
    commits = [pf.Commit(rp.PRODUCTS | files, message="Bring in the products\n")]
    commits += [pf.Commit({f"issues/{name}.md": text}, message=f"Write issue {name}\n") for name, text in issues]
    return pf.State(sf.state_path(isolated), pf.seed_history(isolated, commits))


def side(page: Page, which: str) -> Locator:
    """A section of the column of an issue's page: part, children, reviews, blocked-by or blocks."""
    return page.locator(cd("side", side=which))


def side_link(page: Page, which: str, name: str, kind: str = "issues") -> Locator:
    """The link of a row of a section of an issue's page to its thing."""
    return side(page, which).locator(cd("side-row", name=name)).locator(f'a[href="/{kind}/{name}"]').first


# ==== rule 6.1: a thing not among the rows shows its own place, and the origin stays


KEEP, FOLD, COUNT, REPORT = "1-keep-the-cursor", "2-fold-the-threads", "3-count-the-rows", "4-a-report-of-a-lost-reply"
LINKED = [
    (KEEP, sf.issue("Keep the cursor", state="todo")),
    (FOLD, sf.issue("Fold the threads", state="todo", text=f"See [the report]({REPORT}.md).")),
    (COUNT, sf.issue("Count the rows", state="todo")),
    (REPORT, sf.issue("A report of a lost reply", text=f"It follows [the cursor]({KEEP}.md).")),
]


def test_a_thing_not_among_the_rows_shows_its_own_place_and_the_origin_stays(repo, coduck, note, server, isolated, tab):
    history(isolated, {}, LINKED)
    review = rp.opened(coduck, repo.worktree, note)
    body = tab.locator(cd("text-body"))
    tab.goto(server.url("/issues"))
    pf.expect_names(rp.section(tab, "rest").locator(cd("issue-row")), [COUNT, FOLD, KEEP])
    rp.section(tab, "rest").locator(cd("issue-row", name=FOLD)).locator(cd("row-title")).click()
    tab.wait_for_url(server.url(f"/issues/{FOLD}"))
    expect_walk(tab, "issue", FOLD, "Issues", 2, 3, "/issues")

    body.locator("a", has_text="the report").click()

    tab.wait_for_url(server.url(f"/issues/{REPORT}"))
    expect_own(tab, "issue", REPORT, "The inbox", f"/inbox?issue={REPORT}")

    tab.goto(rp.address(server, review))

    expect_own(tab, "review", review, "Reviews", "/reviews")

    tab.goto(server.url(f"/issues/{REPORT}"))
    expect_own(tab, "issue", REPORT, "The inbox", f"/inbox?issue={REPORT}")
    body.locator("a", has_text="the cursor").click()

    tab.wait_for_url(server.url(f"/issues/{KEEP}"))
    expect_walk(tab, "issue", KEEP, "Issues", 3, 3, "/issues")


# ==== rule 6.2: without an origin the line is the own place alone


RELEASE = "1-release-work"
ON_BOARD, INBOXED, LOOSE = "1-sign-the-tag", "2-a-report-of-no-project", "3-tidy-the-guide"
OWN = {
    f"projects/{RELEASE}.md": sf.project("Release work", issues=[ON_BOARD]),
    f"issues/{ON_BOARD}.md": sf.issue("Sign the tag", state="todo"),
    f"issues/{INBOXED}.md": sf.issue("A report of no project"),
    f"issues/{LOOSE}.md": sf.issue("Tidy the guide", state="todo"),
}


def test_without_an_origin_the_line_is_the_own_place_with_no_words_beside_it(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, OWN)
    alone = rp.opened(coduck, repo.worktree, note)

    for address, kind, name, label, to in (
        (f"/issues/{ON_BOARD}", "issue", ON_BOARD, "Release work: board", f"/projects/{RELEASE}"),
        (f"/issues/{INBOXED}", "issue", INBOXED, "The inbox", f"/inbox?issue={INBOXED}"),
        (f"/issues/{LOOSE}", "issue", LOOSE, "Issues", "/issues"),
        (f"/reviews/{alone}", "review", alone, "Reviews", "/reviews"),
    ):
        tab.goto(server.url(address))

        expect_own(tab, kind, name, label, to)


# ==== rule 6.3: a review's own place follows the first entry of its line 1


DOCS = "2-docs-work"
A_LOOSE, A_DOCS, A_BOTH, A_DONE = "1-a-loose-task", "2-write-the-guide", "3-sign-the-tarball", "4-an-old-task"
ENTRIES = {
    f"projects/{RELEASE}.md": sf.project("Release work", issues=[A_BOTH]),
    f"projects/{DOCS}.md": sf.project("Docs work", issues=[A_DOCS, A_BOTH]),
    f"issues/{A_LOOSE}.md": sf.issue("A loose task", state="todo"),
    f"issues/{A_DOCS}.md": sf.issue("Write the guide", state="todo"),
    f"issues/{A_BOTH}.md": sf.issue("Sign the tarball", state="todo"),
    f"issues/{A_DONE}.md": sf.issue("An old task", state="complete"),
}


def test_a_reviews_own_place_follows_the_first_entry_of_its_line_1(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, ENTRIES)
    loose = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-c", A_LOOSE)
    # The issue's entry comes before the project that names the review directly, and shows its one board.
    docs, _ = rp.branch_review(repo, coduck, note, "guide-steps", "Write the guide's steps", "-c", A_DOCS, "-i", RELEASE)
    # An issue on two boards stands alone.
    both, _ = rp.branch_review(repo, coduck, note, "tarball-sign", "Sign the tarball", "-c", A_BOTH)
    # A closed issue is an entry too.
    done, _ = rp.branch_review(repo, coduck, note, "old-task", "Finish the old task", "-c", A_DONE)
    project, _ = rp.branch_review(repo, coduck, note, "docs-index", "Index the docs", "-i", DOCS)
    nothing, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")

    for name, label, to in (
        (loose, "Issue 1: reviews", f"/issues/{A_LOOSE}"),
        (docs, "Docs work: reviews", f"/projects/{DOCS}?tab=reviews"),
        (both, "Issue 3: reviews", f"/issues/{A_BOTH}"),
        (done, "Issue 4: reviews", f"/issues/{A_DONE}"),
        (project, "Docs work: reviews", f"/projects/{DOCS}?tab=reviews"),
        (nothing, "Reviews", "/reviews"),
    ):
        tab.goto(rp.address(server, name))

        expect_own(tab, "review", name, label, to)

    for name, issue in ((loose, A_LOOSE), (both, A_BOTH)):
        tab.goto(rp.address(server, name))
        expect_own(tab, "review", name, f"Issue {issue.split('-', 1)[0]}: reviews", f"/issues/{issue}")

        back(tab).click()

        tab.wait_for_url(server.url(f"/issues/{issue}"))
        expect_landed(side(tab, "reviews").locator(cd("side-row", name=name)))


# ==== rule 6.4: an origin of a shape this version does not read counts as none


B_FIRST, B_SHOWN, B_LAST = "1-write-the-notes", "2-tag-the-release", "3-upload-the-package"
BOARDED = {
    f"projects/{RELEASE}.md": sf.project("Release work", issues=[B_FIRST, B_SHOWN, B_LAST]),
    f"issues/{B_FIRST}.md": sf.issue("Write the notes", state="todo"),
    f"issues/{B_SHOWN}.md": sf.issue("Tag the release", state="todo"),
    f"issues/{B_LAST}.md": sf.issue("Upload the package", state="todo"),
}
ROWS = [B_FIRST, B_SHOWN, B_LAST]
# What session storage may hold under the origin's key, as a version before this one or a hand left it.
UNREAD = [
    json.dumps({"label": "The feed: latest issues", "href": f"/issues/{B_SHOWN}", "kind": "issue", "rows": ROWS, "section": None, "feed": "issues"}),
    json.dumps({"label": "The feed: open reviews", "href": f"/issues/{B_SHOWN}", "kind": "issue", "rows": ROWS, "section": None, "feed": "open"}),
    json.dumps({"label": "Issues", "href": "/issues", "kind": "project", "rows": ROWS, "section": None, "feed": None}),
    json.dumps({"label": "Issues", "href": "/issues", "kind": "issue", "rows": B_SHOWN, "section": None, "feed": None}),
    json.dumps({"label": "Issues", "href": "https://example.test/issues", "kind": "issue", "rows": ROWS, "section": None, "feed": None}),
    json.dumps({"label": "Issues", "href": "/issues", "kind": "issue", "rows": ROWS, "section": "middle", "feed": None}),
    json.dumps({"label": 7, "href": "/issues", "kind": "issue", "rows": ROWS, "section": None, "feed": None}),
    json.dumps(ROWS),
    "7",
    "{the origin, cut short",
]
# The origin of a board as 1.6.1 records it.
OF_BEFORE = json.dumps({"label": "Release work: board", "href": f"/projects/{RELEASE}", "kind": "issue", "rows": ROWS, "section": None, "feed": None})


def planted(page: Page, raw: str) -> None:
    """Puts the text under the origin's key of the tab's session storage, then loads the page again."""
    page.evaluate("([key, value]) => sessionStorage.setItem(key, value)", [ORIGIN, raw])
    page.reload()


def test_an_origin_of_a_shape_this_version_does_not_read_counts_as_none(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, BOARDED)
    review = rp.opened(coduck, repo.worktree, note)
    tab.goto(server.url(f"/issues/{B_SHOWN}"))
    expect(way(tab)).to_have_attribute("data-name", B_SHOWN)

    for raw in UNREAD:
        planted(tab, raw)

        expect_own(tab, "issue", B_SHOWN, "Release work: board", f"/projects/{RELEASE}")
        expect(way(tab).locator("button")).to_have_count(0)

    planted(tab, OF_BEFORE)

    expect_walk(tab, "issue", B_SHOWN, "Release work: board", 2, 3, f"/projects/{RELEASE}")

    tab.goto(rp.address(server, review))
    planted(tab, json.dumps({"label": "The feed: open reviews", "href": f"/reviews/{review}", "kind": "review", "rows": [review], "section": None, "feed": "open"}))

    expect_own(tab, "review", review, "Reviews", "/reviews")
    expect(way(tab).locator("button")).to_have_count(0)


# ==== rule 6.5: the page of an issue records an origin when a row of its sections opens a thing


HUB = "5-split-the-page"
PART_A, PART_B, BLOCKS_A, BLOCKS_B = "1-plan-the-page", "2-plan-the-release", "3-ship-the-page", "4-announce-the-page"
CHILD_A, CHILD_B, BLOCKER_A, BLOCKER_B, ELSEWHERE = "6-draw-the-head", "7-draw-the-column", "8-read-the-pins", "9-read-the-stars", "10-a-word-on-the-docs"
SECTIONS = {
    "projects/1-page-work.md": sf.project("Page work", issues=[HUB]),
    f"issues/{PART_A}.md": sf.issue("Plan the page", state="todo", children=[HUB]),
    f"issues/{PART_B}.md": sf.issue("Plan the release", state="todo", children=[HUB]),
    f"issues/{BLOCKS_A}.md": sf.issue("Ship the page", state="todo", blocked_by=[HUB]),
    f"issues/{BLOCKS_B}.md": sf.issue("Announce the page", state="todo", blocked_by=[HUB]),
    f"issues/{HUB}.md": sf.issue("Split the page", state="todo", children=[CHILD_A, CHILD_B], blocked_by=[BLOCKER_A, BLOCKER_B], text=f"Mind [the docs]({ELSEWHERE}.md)."),
    f"issues/{CHILD_A}.md": sf.issue("Draw the head", state="todo"),
    f"issues/{CHILD_B}.md": sf.issue("Draw the column", state="todo"),
    f"issues/{BLOCKER_A}.md": sf.issue("Read the pins", state="todo"),
    f"issues/{BLOCKER_B}.md": sf.issue("Read the stars", state="todo"),
    f"issues/{ELSEWHERE}.md": sf.issue("A word on the docs", state="todo"),
}


def test_a_row_of_an_issues_sections_records_its_section_and_a_link_in_its_text_records_nothing(server, isolated, tab):
    sf.seed(isolated, rp.PRODUCTS | SECTIONS)
    hub = server.url(f"/issues/{HUB}")
    tab.goto(hub)
    expect(side_link(tab, "children", CHILD_B)).to_be_visible()

    side_link(tab, "children", CHILD_B).click()

    tab.wait_for_url(server.url(f"/issues/{CHILD_B}"))
    expect_walk(tab, "issue", CHILD_B, "Issue 5: children", 2, 2, f"/issues/{HUB}")
    expect(way(tab).locator(cd("walk-prev"))).to_have_attribute("href", f"/issues/{CHILD_A}")

    tab.goto(hub)
    side_link(tab, "part", PART_B).click()

    tab.wait_for_url(server.url(f"/issues/{PART_B}"))
    expect_walk(tab, "issue", PART_B, "Issue 5: part of", 2, 2, f"/issues/{HUB}")
    expect(way(tab).locator(cd("walk-prev"))).to_have_attribute("href", f"/issues/{PART_A}")

    tab.goto(hub)
    side_link(tab, "blocked-by", BLOCKER_A).focus()
    tab.keyboard.press("Enter")

    tab.wait_for_url(server.url(f"/issues/{BLOCKER_A}"))
    expect_walk(tab, "issue", BLOCKER_A, "Issue 5: blocked by", 1, 2, f"/issues/{HUB}")
    expect(way(tab).locator(cd("walk-next"))).to_have_attribute("href", f"/issues/{BLOCKER_B}")

    tab.goto(hub)
    side_link(tab, "blocks", BLOCKS_B).click()

    tab.wait_for_url(server.url(f"/issues/{BLOCKS_B}"))
    expect_walk(tab, "issue", BLOCKS_B, "Issue 5: blocks", 2, 2, f"/issues/{HUB}")

    tab.goto(hub)
    tab.locator(cd("text-body")).locator("a", has_text="the docs").click()

    tab.wait_for_url(server.url(f"/issues/{ELSEWHERE}"))
    expect_own(tab, "issue", ELSEWHERE, "Issues", "/issues")

    tab.goto(server.url(f"/issues/{BLOCKS_A}"))

    expect_walk(tab, "issue", BLOCKS_A, "Issue 5: blocks", 1, 2, f"/issues/{HUB}")


GUIDE_ISSUE = "1-tidy-the-guide"


def test_an_origin_an_issues_reviews_recorded_holds_through_the_review_and_lands_on_the_issue(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, {f"issues/{GUIDE_ISSUE}.md": sf.issue("Tidy the guide", state="todo")})
    first = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-c", GUIDE_ISSUE)
    second, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes", "-c", GUIDE_ISSUE)
    tab.goto(server.url(f"/issues/{GUIDE_ISSUE}"))
    pf.expect_names(side(tab, "reviews").locator(cd("side-row")), [first, second])

    side_link(tab, "reviews", first, "reviews").click()

    tab.wait_for_url(rp.address(server, first))
    expect_walk(tab, "review", first, "Issue 1: reviews", 1, 2, f"/issues/{GUIDE_ISSUE}")

    way(tab).locator(cd("walk-next")).click()

    tab.wait_for_url(rp.address(server, second))
    expect_walk(tab, "review", second, "Issue 1: reviews", 2, 2)

    tab.go_back()

    tab.wait_for_url(rp.address(server, first))
    expect_walk(tab, "review", first, "Issue 1: reviews", 1, 2)

    rp.tab_button(tab, "files").click()
    expect_walk(tab, "review", first, "Issue 1: reviews", 1, 2)
    tab.reload()
    expect_walk(tab, "review", first, "Issue 1: reviews", 1, 2)

    back(tab).click()

    tab.wait_for_url(server.url(f"/issues/{GUIDE_ISSUE}"))
    expect_landed(side(tab, "reviews").locator(cd("side-row", name=first)))
    # One origin per tab: the issue is not among the rows of the one its Reviews recorded, so it shows its own place.
    expect_own(tab, "issue", GUIDE_ISSUE, "Issues", "/issues")


# ==== rule 6.7: the chips of line 1 and the links in About record nothing


HELD_BY, NAMER = "1-name-the-review", "1-naming-work"


def test_the_chips_of_line_1_and_the_links_of_about_record_nothing(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, {f"projects/{NAMER}.md": sf.project("Naming work"), f"issues/{HELD_BY}.md": sf.issue("Name the review", state="todo")})
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-c", HELD_BY, "-i", NAMER)
    tab.goto(server.url("/reviews"))
    rp.row(tab, name).locator(f'a[href="/reviews/{name}"]').first.click()
    tab.wait_for_url(rp.address(server, name))
    expect_walk(tab, "review", name, "Reviews", 1, 1, "/reviews")
    line = tab.get_by_role("list", name="Where the review belongs")
    about = tab.locator("section", has=tab.get_by_role("heading", name="About this review"))

    for link, address in (
        (line.locator(f'a[href="/issues/{HELD_BY}"]').first, f"/issues/{HELD_BY}"),
        (line.locator(f'a[href="/projects/{NAMER}"]').first, f"/projects/{NAMER}"),
        (about.locator(f'a[href="/issues/{HELD_BY}"]').first, f"/issues/{HELD_BY}"),
        (about.locator(f'a[href="/projects/{NAMER}"]').first, f"/projects/{NAMER}"),
    ):
        link.click()

        tab.wait_for_url(server.url(address))
        if address.startswith("/issues/"):
            expect_own(tab, "issue", HELD_BY, "Issues", "/issues")

        tab.go_back()

        tab.wait_for_url(rp.address(server, name))
        expect_walk(tab, "review", name, "Reviews", 1, 1, "/reviews")
