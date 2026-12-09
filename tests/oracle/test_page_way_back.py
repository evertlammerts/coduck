"""Rules 192 to 199 in the page: the way back. On the page of an issue and of a review, a line under the app bar leads
back to the view one of whose rows opened the thing in this tab, under the view's label, and says N of M with links
to the previous and the next row of that view, off at the ends. The views record the label, the address and the
rows of the row's section, all its pages, when a row opens a thing by a plain click or by Enter: both sections of
Issues and of the Reviews list, the feed's Latest issues, Open and Ready, a project's board in either layout and its
tab Reviews, and the inbox. A click with a modifier or the middle button records nothing and opens the thing in
another tab, which shows its own place. The origin is the tab's and changes only when a row opens a thing in it; a
thing that is not among its rows says so, and with no origin the line leads to the thing's own place. The way back loads the view's address and brings its row back under the cursor and in sight, from
the feed by opening the feed over the page; the browser's Back stays the browser's. Driven through the data-cd
hooks."""

import re
from collections.abc import Mapping, Sequence
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

PRODUCTS = {
    "products/1-coduck.md": sf.product("CoDuck", labels=["core", "page"]),
    "products/2-coduck.md": sf.product("CoDuck's server", labels=["server"]),
}
NOT_A_ROW = "Not one of its rows."
NO_LIST = "No list was opened in this tab."
# Whether the line stands as nav#ck-way between the app bar and #app, in neither of them.
PLACED = """() => {
  const way = document.querySelector("[data-cd=way-back]");
  const bar = document.getElementById("appbar");
  const app = document.getElementById("app");
  const after = (a, b) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
  return !!way && way.tagName === "NAV" && way.id === "ck-way" && !bar.contains(way) && !app.contains(way) && after(bar, way) && after(way, app);
}"""


def step_name(k: int) -> str:
    return f"{k}-step-{k}-of-the-list"


def step_title(name: str) -> str:
    return f"Step {name.split('-', 1)[0]} of the list"


def listed(isolated, count: int, files: Mapping[str, str] | None = None) -> tuple[pf.State, list[str]]:
    """The two products and the files given in one commit, then count open issues outside the inbox, each in a commit
    of its own an hour after the one before; answers the state and the issues' names, the latest activity first."""
    names = [step_name(k) for k in range(1, count + 1)]
    commits = [pf.Commit(PRODUCTS | dict(files or {}), message="Bring in the products\n")]
    commits += [pf.Commit({f"issues/{name}.md": sf.issue(step_title(name), state="todo")}, message=f"Write issue {name}\n") for name in names]
    return pf.State(sf.state_path(isolated), pf.seed_history(isolated, commits)), list(reversed(names))


def written(state: pf.State, issues: Sequence[tuple[str, str]]) -> list[str]:
    """Writes each issue, a name and its title, as todo, in a commit of its own an hour after the one before; answers
    their names, the latest activity first."""
    for name, title in issues:
        state.commit({f"issues/{name}.md": sf.issue(title, state="todo")}, message=f"Write issue {name}\n")
    return [name for name, _ in reversed(issues)]


# ==== the line and the lists


def way(page: Page) -> Locator:
    return page.locator(cd("way-back"))


def back(page: Page) -> Locator:
    return way(page).locator(cd("back"))


def walk(page: Page) -> Locator:
    return way(page).locator(cd("walk"))


def walk_prev(page: Page) -> Locator:
    return way(page).locator(cd("walk-prev"))


def walk_next(page: Page) -> Locator:
    return way(page).locator(cd("walk-next"))


def way_note(page: Page) -> Locator:
    return way(page).locator(cd("way-note"))


def expect_way(page: Page, kind: str, name: str, label: str, at: int | None = None, of: int | None = None, note: str | None = None) -> None:
    """Waits until the page shows the way back of the thing under the label: with N of M when at is given, with the
    note and no N of M when note is given."""
    expect(way(page)).to_have_attribute("data-kind", kind)
    expect(way(page)).to_have_attribute("data-name", name)
    expect(back(page)).to_have_text(label)
    if at is not None:
        expect(walk(page)).to_have_attribute("data-at", str(at))
        expect(walk(page)).to_have_attribute("data-of", str(of))
        expect(walk(page)).to_contain_text(f"{at} of {of}")
        expect(way_note(page)).to_have_count(0)
    if note is not None:
        expect(way_note(page)).to_have_text(note)
        expect(walk(page)).to_have_count(0)


def expect_step(link: Locator, href: str, title: str) -> None:
    """A neighbour of the walk: a link to its page, with its title in the link's title."""
    expect(link).to_have_attribute("href", href)
    expect(link).to_have_attribute("title", re.compile(re.escape(title)))


def expect_end(link: Locator) -> None:
    """An end of the walk, off."""
    expect(link).to_have_attribute("aria-disabled", "true")
    assert link.evaluate("(el) => el.tagName") == "SPAN"


def follow(page: Page, link: Locator, address: str) -> None:
    link.click()
    page.wait_for_url(address)


def rows(page: Page, which: str) -> Locator:
    """The issue rows of a section of Issues, starred or rest."""
    return rp.section(page, which).locator(cd("issue-row"))


def issue_row(page: Page, which: str, name: str) -> Locator:
    return rp.section(page, which).locator(cd("issue-row", name=name))


def open_issue(page: Page, server, which: str, name: str) -> None:
    """Opens the issue by a click on the title of its row in a section of Issues, and waits for its page."""
    follow(page, issue_row(page, which, name).locator(cd("row-title")), server.url(f"/issues/{name}"))


def expect_landed(row: Locator) -> None:
    """The row is under the cursor and in sight."""
    expect(row).to_have_attribute("aria-current", "true")
    expect(row).to_be_in_viewport()


def expect_no_cursor(page: Page, hook: str = "issue-row") -> None:
    expect(page.locator(f'[data-cd={hook}][aria-current="true"]')).to_have_count(0)


def address(page: Page) -> str:
    """The page's address as it stands now, a replaceState included, which page.url learns only later."""
    return page.evaluate("() => location.pathname + location.search")


def at_path(page: Page, path: str) -> None:
    pf.until(lambda: urlsplit(address(page)).path == path, what=f"the address {path}")


def query(page: Page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(address(page)).query)


def title_link(scope: Locator, name: str) -> Locator:
    """The link of a review's row to the review's page."""
    return scope.locator(f'a[href="/reviews/{name}"]').first


# ==== Issues


def test_a_starred_row_opens_with_its_label_and_n_of_m(server, isolated, tab):
    _, names = listed(isolated, 6)
    starred, rest = [names[1], names[3], names[4]], [names[0], names[2], names[5]]
    for name in starred:
        pf.star(server, "issues", name)
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "starred"), starred)
    pf.expect_names(rows(tab, "rest"), rest)

    open_issue(tab, server, "starred", starred[1])

    expect_way(tab, "issue", starred[1], "Issues: starred", 2, 3)
    expect(back(tab)).to_have_attribute("href", "/issues")
    expect_step(walk_prev(tab), f"/issues/{starred[0]}", step_title(starred[0]))
    expect_step(walk_next(tab), f"/issues/{starred[2]}", step_title(starred[2]))
    assert tab.evaluate(PLACED)

    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), rest)
    open_issue(tab, server, "rest", rest[0])

    expect_way(tab, "issue", rest[0], "Issues", 1, 3)
    expect_end(walk_prev(tab))
    expect_step(walk_next(tab), f"/issues/{rest[1]}", step_title(rest[1]))


def test_the_walk_passes_the_page_shown_and_is_off_at_the_ends(server, isolated, tab):
    _, names = listed(isolated, 14)
    starred = names[:12]
    for name in starred:
        pf.star(server, "issues", name)
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "starred"), starred[:10])
    expect(pf.pager(tab, "starred")).to_have_attribute("data-pages", "2")

    open_issue(tab, server, "starred", starred[9])

    expect_way(tab, "issue", starred[9], "Issues: starred", 10, 12)
    expect_step(walk_next(tab), f"/issues/{starred[10]}", step_title(starred[10]))

    follow(tab, walk_next(tab), server.url(f"/issues/{starred[10]}"))

    expect_way(tab, "issue", starred[10], "Issues: starred", 11, 12)
    expect_step(walk_prev(tab), f"/issues/{starred[9]}", step_title(starred[9]))

    follow(tab, walk_next(tab), server.url(f"/issues/{starred[11]}"))

    expect_way(tab, "issue", starred[11], "Issues: starred", 12, 12)
    expect_step(walk_prev(tab), f"/issues/{starred[10]}", step_title(starred[10]))
    expect_end(walk_next(tab))

    tab.goto(server.url("/issues"))
    open_issue(tab, server, "starred", starred[0])

    expect_way(tab, "issue", starred[0], "Issues: starred", 1, 12)
    expect_end(walk_prev(tab))


def test_the_way_back_shows_the_page_of_the_row_under_the_cursor(server, isolated, tab):
    _, names = listed(isolated, 30)
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), names[:25])
    open_issue(tab, server, "rest", names[24])
    expect_way(tab, "issue", names[24], "Issues", 25, 30)
    expect(back(tab)).to_have_attribute("href", "/issues")
    follow(tab, walk_next(tab), server.url(f"/issues/{names[25]}"))
    expect_way(tab, "issue", names[25], "Issues", 26, 30)

    back(tab).click()

    at_path(tab, "/issues")
    pf.expect_names(rows(tab, "rest"), names[25:])
    expect(pf.pager(tab, "rest")).to_have_attribute("data-page", "2")
    expect_landed(issue_row(tab, "rest", names[25]))
    pf.until(lambda: query(tab).get("page") == ["2"], what="the address holding the second page")

    tab.keyboard.press("j")

    expect(issue_row(tab, "rest", names[26])).to_have_attribute("aria-current", "true")
    expect(issue_row(tab, "rest", names[25])).not_to_have_attribute("aria-current", "true")

    tab.keyboard.press("Enter")

    tab.wait_for_url(server.url(f"/issues/{names[26]}"))
    expect_way(tab, "issue", names[26], "Issues", 27, 30)


def test_a_star_taken_away_meanwhile_finds_the_row_in_the_other_section(server, isolated, tab):
    _, names = listed(isolated, 6)
    starred = [names[0], names[2], names[4]]
    for name in starred:
        pf.star(server, "issues", name)
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "starred"), starred)
    open_issue(tab, server, "starred", starred[1])
    expect_way(tab, "issue", starred[1], "Issues: starred", 2, 3)
    star = tab.locator(cd("head", kind="issue")).locator(cd("star"))
    expect(star).to_have_attribute("aria-pressed", "true")

    star.click()

    expect(star).to_have_attribute("aria-pressed", "false")
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server)["issues"] == [starred[0], starred[2]], what="the star taken away")
    expect_way(tab, "issue", starred[1], "Issues: starred", 2, 3)

    back(tab).click()

    at_path(tab, "/issues")
    pf.expect_names(rows(tab, "starred"), [starred[0], starred[2]])
    pf.expect_names(rows(tab, "rest"), [names[1], names[2], names[3], names[5]])
    expect_landed(issue_row(tab, "rest", starred[1]))


# ==== a review


def test_the_tabs_files_and_threads_of_a_review_keep_the_line(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    tid = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=g.head(repo.worktree), body="Refuse an empty list?")
    for branch, title in (("notes-tidy", "Tidy the notes"), ("guide-links", "Link the guide")):
        rp.branch_review(repo, coduck, note, branch, title)
    tab.goto(server.url("/reviews"))
    listed_rows = rp.section(tab, "rest").locator(cd("row"))
    expect(listed_rows).to_have_count(3)
    order = listed_rows.evaluate_all(pf.NAMES)
    at = order.index(name) + 1

    rp.row(tab, name).locator(cd("num")).first.click()

    tab.wait_for_url(rp.address(server, name))
    expect_way(tab, "review", name, "Reviews", at, 3)
    expect(back(tab)).to_have_attribute("href", "/reviews")
    assert tab.evaluate(PLACED)
    expect(tab.locator("#chrome").locator(cd("way-back"))).to_have_count(0)

    rp.tab_button(tab, "files").click()

    expect(rp.tab_button(tab, "files")).to_have_class(re.compile(rp.ON))
    expect_way(tab, "review", name, "Reviews", at, 3)

    for tail in (f"/thread/{tid}", "/blob/calc.py"):
        tab.goto(rp.address(server, name, tail))

        expect(rp.head(tab)).to_have_attribute("data-name", name)
        expect_way(tab, "review", name, "Reviews", at, 3)

    neighbour = order[at] if at < 3 else order[at - 2]
    follow(tab, walk_next(tab) if at < 3 else walk_prev(tab), rp.address(server, neighbour))
    expect_way(tab, "review", neighbour, "Reviews", order.index(neighbour) + 1, 3)

    back(tab).click()

    tab.wait_for_url(server.url("/reviews"))
    expect_landed(rp.row(tab, neighbour))


# ==== the labels


SERVER = rp.SERVER_PRODUCT
SEARCH = "1-the-search"
BADGE, ANSWER, TIMING, ORPHAN = "1-count-the-badge-clicks", "2-answer-the-search-route", "3-time-the-search-route", "4-keep-an-issue-of-no-product"
LABELLED = {
    f"projects/{SEARCH}.md": sf.project("The search", product=SERVER, issues=[BADGE]),
    f"issues/{BADGE}.md": sf.issue("Count the badge clicks", product=SERVER, state="complete", labels=["server", "urgent"]),
    f"issues/{ANSWER}.md": sf.issue("Answer the search route", product=SERVER, state="todo", labels=["server"]),
    f"issues/{TIMING}.md": sf.issue("Time the search route", product=SERVER, state="todo", labels=["server"]),
    f"issues/{ORPHAN}.md": sf.issue("Keep an issue of no product", product="9-gone", state="paused"),
}
VIEW = "Server work"
VIEW_QUERY = f"product={SERVER}&label=server"


def test_a_pinned_views_name_and_the_filters_words_are_the_label(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, LABELLED)
    done = rp.opened(coduck, repo.worktree, note)
    server.done(done).expect_ok()
    pf.pin_view(server, "issues", VIEW, VIEW_QUERY)
    pf.star(server, "issues", TIMING)

    for address, which, name, label in (
        (f"/issues?{VIEW_QUERY}", "rest", ANSWER, VIEW),
        (f"/issues?{VIEW_QUERY}", "starred", TIMING, f"{VIEW}: starred"),
        ("/issues?label=server", "starred", TIMING, "Issues: starred (labelled server)"),
        (
            f"/issues?state=closed&product={SERVER}&project={SEARCH}&label=server&label=urgent&q=badge",
            "rest",
            BADGE,
            "Issues (closed, CoDuck's server, The search, labelled server, labelled urgent, matching badge)",
        ),
        ("/issues?state=all&product=none&project=none", "rest", ORPHAN, "Issues (of any state, under no product, in no project)"),
    ):
        tab.goto(server.url(address))
        expect(issue_row(tab, which, name)).to_be_visible()

        open_issue(tab, server, which, name)

        expect_way(tab, "issue", name, label)

    tab.goto(server.url("/reviews?state=done&project=none"))
    rp.expect_shown(rp.section(tab, "rest"), [done])

    follow(tab, title_link(rp.row(tab, done), done), rp.address(server, done))

    expect_way(tab, "review", done, "Reviews (done, named by no issue or project)")


# ==== the feed, a board, the inbox


FEED_ISSUES = [
    ("1-fold-the-long-threads", "Fold the long threads"),
    ("2-keep-the-cursor-after-a-reload", "Keep the cursor after a reload"),
    ("3-say-why-a-write-failed", "Say why a write failed"),
    ("4-tidy-the-feed-button", "Tidy the feed button"),
]


def test_from_the_feed_the_way_back_opens_the_feed_at_the_row(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    newest = written(state, FEED_ISSUES)
    titles = dict(FEED_ISSUES)
    rp.opened(coduck, repo.worktree, note)
    rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")
    ready, worktree = rp.branch_review(repo, coduck, note, "guide-links", "Link the guide")
    server.post_all(ready, "approve").expect_ok()
    g.pushed(worktree)
    coduck.ok(worktree, "review", "ready")
    tab.goto(server.url("/projects"))
    panel = pf.open_feed(tab)
    pf.expect_names(panel.locator(cd("feed-issues")).locator(cd("feed-issue")), newest)

    follow(tab, panel.locator(cd("feed-issue", name=newest[1])), server.url(f"/issues/{newest[1]}"))

    expect_way(tab, "issue", newest[1], "The feed: latest issues", 2, 4)
    expect(back(tab)).to_have_attribute("data-feed", "issues")
    assert back(tab).evaluate("(el) => el.tagName") == "BUTTON"
    expect_step(walk_next(tab), f"/issues/{newest[2]}", titles[newest[2]])
    follow(tab, walk_next(tab), server.url(f"/issues/{newest[2]}"))
    expect_way(tab, "issue", newest[2], "The feed: latest issues", 3, 4)

    back(tab).click()

    row = panel.locator(cd("feed-issues")).locator(cd("feed-issue", name=newest[2]))
    expect(row).to_have_attribute("aria-current", "page")
    expect(row).to_be_in_viewport()
    # The click on the way back must not count as a click outside the feed it opened.
    tab.wait_for_timeout(500)
    expect(panel).to_be_visible()
    assert address(tab) == f"/issues/{newest[2]}"

    opened = panel.locator(cd("menu-group", group="open")).locator(cd("menu-row"))
    expect(opened).to_have_count(2)
    order = opened.evaluate_all(pf.NAMES)

    follow(tab, panel.locator(cd("menu-row", name=order[1])), rp.address(server, order[1]))

    expect_way(tab, "review", order[1], "The feed: open reviews", 2, 2)
    expect(back(tab)).to_have_attribute("data-feed", "open")

    back(tab).click()

    row = panel.locator(cd("menu-group", group="open")).locator(cd("menu-row", name=order[1]))
    expect(row).to_have_attribute("aria-current", "page")
    expect(row).to_be_in_viewport()
    tab.wait_for_timeout(500)
    expect(panel).to_be_visible()

    follow(tab, panel.locator(cd("menu-group", group="ready")).locator(cd("menu-row", name=ready)), rp.address(server, ready))

    expect_way(tab, "review", ready, "The feed: ready reviews")
    expect(back(tab)).to_have_attribute("data-feed", "ready")


RELEASE = "1-release-work"
NOTES, TAG, SIGN, UPLOAD = "1-write-the-release-notes", "2-tag-the-release", "3-sign-the-tag", "4-upload-the-package"
BOARD_TITLES = {NOTES: "Write the release notes", TAG: "Tag the release", SIGN: "Sign the tag", UPLOAD: "Upload the package"}
# In order the board reads NOTES, TAG with its child SIGN, UPLOAD; by state its cards read todo TAG, in progress UPLOAD,
# paused NOTES, a child having no card.
BOARD = {
    f"projects/{RELEASE}.md": sf.project("Release work", issues=[NOTES, TAG, UPLOAD]),
    f"issues/{NOTES}.md": sf.issue(BOARD_TITLES[NOTES], state="paused"),
    f"issues/{TAG}.md": sf.issue(BOARD_TITLES[TAG], state="todo", children=[SIGN]),
    f"issues/{SIGN}.md": sf.issue(BOARD_TITLES[SIGN], state="in progress"),
    f"issues/{UPLOAD}.md": sf.issue(BOARD_TITLES[UPLOAD], state="in progress"),
}


def test_from_a_board_in_both_layouts_and_from_its_reviews_tab(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, BOARD)
    named = [rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-i", RELEASE), rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes", "-i", RELEASE)[0]]
    through, _ = rp.branch_review(repo, coduck, note, "guide-links", "Link the guide", "-c", UPLOAD)
    board = f"/projects/{RELEASE}"
    order = tab.locator(cd("board-row"))
    tab.goto(server.url(board))
    pf.expect_names(order, [NOTES, TAG, SIGN, UPLOAD])

    follow(tab, tab.locator(cd("board-row", name=SIGN)).locator(cd("row-title")), server.url(f"/issues/{SIGN}"))

    expect_way(tab, "issue", SIGN, "Release work: board", 3, 4)
    expect(back(tab)).to_have_attribute("href", board)
    expect_step(walk_prev(tab), f"/issues/{TAG}", BOARD_TITLES[TAG])
    expect_step(walk_next(tab), f"/issues/{UPLOAD}", BOARD_TITLES[UPLOAD])

    back(tab).click()

    tab.wait_for_url(server.url(board))
    expect_landed(tab.locator(cd("board-row", name=SIGN)))

    tab.locator(cd("board-row", name=TAG)).locator(cd("board-fold")).click()
    pf.expect_names(order, [NOTES, TAG, UPLOAD])

    follow(tab, tab.locator(cd("board-row", name=UPLOAD)).locator(cd("row-title")), server.url(f"/issues/{UPLOAD}"))

    expect_way(tab, "issue", UPLOAD, "Release work: board", 3, 3)
    expect_step(walk_prev(tab), f"/issues/{TAG}", BOARD_TITLES[TAG])
    expect_end(walk_next(tab))

    tab.goto(server.url(f"{board}?layout=state"))
    pf.expect_names(tab.locator(cd("board-card")), [TAG, UPLOAD, NOTES])

    follow(tab, tab.locator(cd("board-card", name=UPLOAD)).locator(cd("row-title")), server.url(f"/issues/{UPLOAD}"))

    expect_way(tab, "issue", UPLOAD, "Release work: board", 2, 3)
    expect(back(tab)).to_have_attribute("href", f"{board}?layout=state")
    expect_step(walk_prev(tab), f"/issues/{TAG}", BOARD_TITLES[TAG])
    expect_step(walk_next(tab), f"/issues/{NOTES}", BOARD_TITLES[NOTES])

    back(tab).click()

    tab.wait_for_url(server.url(f"{board}?layout=state"))
    expect_landed(tab.locator(cd("board-card", name=UPLOAD)))

    tab.goto(server.url(f"{board}?tab=reviews"))
    pf.expect_names(tab.locator(cd("review-row")), [*named, through])

    follow(tab, title_link(tab.locator(cd("review-row", name=named[1])), named[1]), rp.address(server, named[1]))

    expect_way(tab, "review", named[1], "Release work: reviews", 2, 3)
    expect(back(tab)).to_have_attribute("href", f"{board}?tab=reviews")
    expect_step(walk_prev(tab), f"/reviews/{named[0]}", g.TITLE)
    expect_step(walk_next(tab), f"/reviews/{through}", "Link the guide")
    follow(tab, walk_next(tab), rp.address(server, through))
    expect_way(tab, "review", through, "Release work: reviews", 3, 3)

    back(tab).click()

    tab.wait_for_url(server.url(f"{board}?tab=reviews"))
    expect_landed(tab.locator(cd("review-row", name=through)))


INBOXED = [
    ("1-the-feed-forgets-its-scroll", "The feed forgets where it was scrolled"),
    ("2-search-misses-capitals", "Search misses words in capitals"),
    ("3-the-cog-counts-twice", "The cog counts a problem twice"),
]


def test_from_the_inbox_the_way_back_shows_the_issue(server, isolated, tab):
    commits = [pf.Commit(PRODUCTS, message="Bring in the products\n"), *(pf.Commit({f"issues/{name}.md": sf.issue(title)}, message=f"Write issue {name}\n") for name, title in INBOXED)]
    pf.seed_history(isolated, commits)
    newest = [name for name, _ in reversed(INBOXED)]
    titles = dict(INBOXED)
    inbox_rows = tab.locator(cd("inbox-row"))
    tab.goto(server.url(f"/inbox?issue={newest[1]}"))
    pf.expect_names(inbox_rows, newest)
    expect(tab.locator(cd("preview"))).to_have_attribute("data-name", newest[1])

    follow(tab, tab.locator(cd("open-issue")), server.url(f"/issues/{newest[1]}"))

    expect_way(tab, "issue", newest[1], "The inbox", 2, 3)
    expect_step(walk_prev(tab), f"/issues/{newest[0]}", titles[newest[0]])
    expect_step(walk_next(tab), f"/issues/{newest[2]}", titles[newest[2]])
    follow(tab, walk_next(tab), server.url(f"/issues/{newest[2]}"))
    expect_way(tab, "issue", newest[2], "The inbox", 3, 3)

    back(tab).click()

    at_path(tab, "/inbox")
    pf.until(lambda: query(tab).get("issue") == [newest[2]], what="the inbox's address naming the issue left")
    expect_landed(tab.locator(cd("inbox-row", name=newest[2])))
    expect(tab.locator(cd("preview"))).to_have_attribute("data-name", newest[2])

    tab.locator(cd("page-title")).click()
    tab.keyboard.press("o")

    tab.wait_for_url(server.url(f"/issues/{newest[2]}"))
    expect_way(tab, "issue", newest[2], "The inbox", 3, 3)

    server.put(f"/api/issues/{newest[2]}/state", {"value": "todo"}).expect_ok()
    back(tab).click()

    at_path(tab, "/inbox")
    pf.expect_names(inbox_rows, newest[:2])


# ==== a link, no origin, a row gone or moved


KEEP, REPORT, FOLD, TIDY = "1-keep-the-cursor", "2-a-report-of-a-lost-reply", "3-fold-the-threads", "4-tidy-the-feed"
LINKED = [
    (KEEP, sf.issue("Keep the cursor", state="todo")),
    (REPORT, sf.issue("A report of a lost reply", text=f"It follows [the cursor]({KEEP}.md).")),
    (FOLD, sf.issue("Fold the threads", state="todo", text=f"See [the report]({REPORT}.md).")),
    (TIDY, sf.issue("Tidy the feed", state="todo")),
]


def test_a_link_to_another_thing_keeps_the_way_back_with_its_note(server, isolated, tab):
    commits = [pf.Commit(PRODUCTS, message="Bring in the products\n"), *(pf.Commit({f"issues/{name}.md": text}, message=f"Write issue {name}\n") for name, text in LINKED)]
    pf.seed_history(isolated, commits)
    body = tab.locator(cd("text-body"))
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), [TIDY, FOLD, KEEP])
    open_issue(tab, server, "rest", FOLD)
    expect_way(tab, "issue", FOLD, "Issues", 2, 3)

    follow(tab, body.locator("a", has_text="the report"), server.url(f"/issues/{REPORT}"))

    expect_way(tab, "issue", REPORT, "Issues", note=NOT_A_ROW)
    expect(back(tab)).to_have_attribute("href", "/issues")

    follow(tab, body.locator("a", has_text="the cursor"), server.url(f"/issues/{KEEP}"))

    expect_way(tab, "issue", KEEP, "Issues", 3, 3)


DOCS = "2-docs-work"
BOTH, BOARDED_INBOX, INBOX_ALONE, LOOSE = "1-sign-the-tag", "2-a-report-on-the-board", "3-a-report-of-no-project", "4-tidy-the-feed"
OWN = {
    f"projects/{RELEASE}.md": sf.project("Release work", issues=[BOTH]),
    f"projects/{DOCS}.md": sf.project("Docs work", issues=[BOTH, BOARDED_INBOX]),
    f"issues/{BOTH}.md": sf.issue("Sign the tag", state="todo"),
    f"issues/{BOARDED_INBOX}.md": sf.issue("A report on the board"),
    f"issues/{INBOX_ALONE}.md": sf.issue("A report of no project"),
    f"issues/{LOOSE}.md": sf.issue("Tidy the feed", state="todo"),
}


def test_with_no_origin_the_line_leads_to_the_own_place(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, OWN)
    in_docs = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-i", DOCS)
    alone, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")

    for address, kind, name, label, to in (
        (f"/issues/{BOTH}", "issue", BOTH, "Release work: board", f"/projects/{RELEASE}"),
        (f"/issues/{BOARDED_INBOX}", "issue", BOARDED_INBOX, "Docs work: board", f"/projects/{DOCS}"),
        (f"/issues/{INBOX_ALONE}", "issue", INBOX_ALONE, "The inbox", None),
        (f"/issues/{LOOSE}", "issue", LOOSE, "Issues", "/issues"),
        (f"/reviews/{in_docs}", "review", in_docs, "Docs work: reviews", f"/projects/{DOCS}?tab=reviews"),
        (f"/reviews/{alone}", "review", alone, "Reviews", "/reviews"),
    ):
        tab.goto(server.url(address))

        expect_way(tab, kind, name, label, note=NO_LIST)
        if to is None:
            pf.until(lambda: urlsplit(back(tab).get_attribute("href") or "").path == "/inbox", what="the way back to the inbox")
        else:
            expect(back(tab)).to_have_attribute("href", to)


def test_a_row_gone_or_moved_meanwhile(server, isolated, tab):
    state, names = listed(isolated, 28)
    moved = names[25]
    tab.goto(server.url("/issues?page=2"))
    pf.expect_names(rows(tab, "rest"), names[25:])
    open_issue(tab, server, "rest", moved)
    expect_way(tab, "issue", moved, "Issues", 26, 28)
    expect(back(tab)).to_have_attribute("href", "/issues?page=2")
    state.commit({f"issues/{moved}.md": sf.issue(step_title(moved), state="todo", text="Changed while its page was open.")})
    now = [moved, *names[:25], *names[26:]]

    back(tab).click()

    at_path(tab, "/issues")
    pf.expect_names(rows(tab, "rest"), now[:25])
    expect(pf.pager(tab, "rest")).to_have_attribute("data-page", "1")
    expect_landed(issue_row(tab, "rest", moved))

    tab.goto(server.url("/issues?page=2"))
    pf.expect_names(rows(tab, "rest"), now[25:])
    open_issue(tab, server, "rest", now[27])
    expect_way(tab, "issue", now[27], "Issues", 28, 28)
    state.commit({f"issues/{name}.md": sf.issue(step_title(name), state="complete") for name in now[25:]})

    back(tab).click()

    at_path(tab, "/issues")
    pf.expect_names(rows(tab, "rest"), now[:25])
    expect(pf.pager(tab, "rest")).to_have_attribute("data-page", "1")
    expect(pf.pager(tab, "rest")).to_have_attribute("data-pages", "1")
    expect_no_cursor(tab)


# ==== tabs, reloads, Back and the clicks that open a tab


def test_two_tabs_keep_their_own_origin(server, isolated, tab):
    _, names = listed(isolated, 5)
    starred, rest = [names[1], names[3]], [names[0], names[2], names[4]]
    for name in starred:
        pf.star(server, "issues", name)
    second = tab.context.new_page()
    errors: list[str] = []
    second.on("pageerror", lambda error: errors.append(str(error)))
    try:
        for page, which, name, shown, label, at, of in ((tab, "starred", starred[1], starred, "Issues: starred", 2, 2), (second, "rest", rest[0], rest, "Issues", 1, 3)):
            page.goto(server.url("/issues"))
            pf.expect_names(rows(page, which), shown)
            open_issue(page, server, which, name)
            expect_way(page, "issue", name, label, at, of)

        tab.goto(server.url(f"/issues/{rest[0]}"))
        second.goto(server.url(f"/issues/{starred[1]}"))

        expect_way(tab, "issue", rest[0], "Issues: starred", note=NOT_A_ROW)
        expect_way(second, "issue", starred[1], "Issues", note=NOT_A_ROW)
    finally:
        second.close()
    assert errors == []


def test_a_reload_keeps_the_line_and_back_returns_to_the_thing(server, isolated, tab):
    _, names = listed(isolated, 4)
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), names)
    open_issue(tab, server, "rest", names[1])
    expect_way(tab, "issue", names[1], "Issues", 2, 4)

    tab.reload()

    expect(tab.locator(cd("head", kind="issue", name=names[1]))).to_be_visible()
    expect_way(tab, "issue", names[1], "Issues", 2, 4)
    follow(tab, walk_next(tab), server.url(f"/issues/{names[2]}"))
    expect_way(tab, "issue", names[2], "Issues", 3, 4)

    tab.go_back()

    tab.wait_for_url(server.url(f"/issues/{names[1]}"))
    expect_way(tab, "issue", names[1], "Issues", 2, 4)

    tab.go_back()

    tab.wait_for_url(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), names)
    expect_no_cursor(tab)

    tab.go_forward()
    tab.wait_for_url(server.url(f"/issues/{names[1]}"))
    expect_way(tab, "issue", names[1], "Issues", 2, 4)
    back(tab).click()

    tab.wait_for_url(server.url("/issues"))
    expect_landed(issue_row(tab, "rest", names[1]))

    tab.go_back()

    tab.wait_for_url(server.url(f"/issues/{names[1]}"))
    expect_way(tab, "issue", names[1], "Issues", 2, 4)

    tab.go_forward()
    tab.wait_for_url(server.url("/issues"))
    tab.reload()

    pf.expect_names(rows(tab, "rest"), names)
    expect_no_cursor(tab)


def opened_elsewhere(page: Page, server, link: Locator, name: str, middle: bool) -> None:
    """Opens the issue from the link in another tab, with the middle button or with Control held, and checks that
    the other tab shows the issue's own place, an issue of no project outside the inbox, and that this tab stayed."""
    stayed = address(page)
    with page.context.expect_page() as opening:
        if middle:
            link.click(button="middle")
        else:
            link.click(modifiers=["ControlOrMeta"])
    other = opening.value
    try:
        other.wait_for_url(server.url(f"/issues/{name}"))
        expect_way(other, "issue", name, "Issues", note=NO_LIST)
    finally:
        other.close()
    assert address(page) == stayed


REPORTS = [("8-a-report-of-a-lost-reply", "A report of a lost reply"), ("9-a-report-of-a-slow-page", "A report of a slow page")]


def test_a_click_with_a_modifier_or_the_middle_button_records_nothing_and_this_tab_keeps_its_origin(server, isolated, tab):
    state, names = listed(isolated, 5)
    for name, title in REPORTS:
        state.commit({f"issues/{name}.md": sf.issue(title)}, message=f"Write issue {name}\n")
    reports = [name for name, _ in reversed(REPORTS)]
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), names)

    for name, middle in ((names[1], False), (names[3], True)):
        opened_elsewhere(tab, server, issue_row(tab, "rest", name).locator(cd("row-title")), name, middle)

    tab.goto(server.url(f"/issues/{names[1]}"))

    expect_way(tab, "issue", names[1], "Issues", note=NO_LIST)

    tab.goto(server.url(f"/inbox?issue={reports[1]}"))
    pf.expect_names(tab.locator(cd("inbox-row")), reports)
    follow(tab, tab.locator(cd("open-issue")), server.url(f"/issues/{reports[1]}"))

    expect_way(tab, "issue", reports[1], "The inbox", 2, 2)

    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), names)
    open_issue(tab, server, "rest", names[2])
    expect_way(tab, "issue", names[2], "Issues", 3, 5)

    for name, middle in ((names[0], False), (names[4], True)):
        panel = tab.locator(cd("menu-panel"))
        if not panel.is_visible():
            panel = pf.open_feed(tab)
        opened_elsewhere(tab, server, panel.locator(cd("feed-issues")).locator(cd("feed-issue", name=name)), name, middle)

    expect_way(tab, "issue", names[2], "Issues", 3, 5)

    tab.reload()

    expect(tab.locator(cd("head", kind="issue", name=names[2]))).to_be_visible()
    expect_way(tab, "issue", names[2], "Issues", 3, 5)
