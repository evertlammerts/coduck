"""Rules 214 to 233 in the page: Home, at /. It holds three sections that fold, Pinned projects, Reviews and Issues.
An item is an issue or a review, and every list of Home shows starFirst of its set, its starred items and then the
others, each the latest activity first, cut at five, with a line after the starred part. A pinned project's card lists
its open issues and its open reviews; Reviews and Issues hold a segment for each pinned view of their page, the rows
its own filters keep, then the last segment, the open items that no card and no view of the page holds. An item
stands in every list whose set holds it. Show more shows five more; a star moves an item in every list; j, k, Enter
and s act on the rows shown; a row records the way back with every item of its set, and the way back unfolds its
section and shows as far as the row; Home follows every change in place. The Reviews list is at /reviews, and / with a
query goes on there. Driven through the data-cd hooks.

The example state, with the set each item is in: P{p} for a pinned project p, V{v} for a pinned view v, and O for the
last segment of its page, I - P - V.
- Release work (pinned, open) holds on its board, directly or through a parent, the open issues A_STAR (starred, the
  oldest), A2, A3, A4, A5, A6 and A7 (a part of A6), so its list is cut at five past a starred one; a complete and an
  inbox issue on its board are in no list. It names the reviews R_PAGE and R_SCRIPT (starred), and reaches R_SIGN
  through A3.
- Docs work (pinned, closed) holds B1 and B2 and names R_PROOF.
- Search work (not pinned) holds C1 and C2 and names R_SEARCH.
- The view Core issues (label=core) keeps A2, which Release work holds too, N1 and C1; the closed core issue is not
  open. The view Page reviews (label=page) keeps R_PAGE, which Release work holds too, and R_FOOTER; the finished
  R_RETIRED carries page and is not kept. The view Done reviews (state=done) keeps R_RETIRED.
- O of issues: N3 (starred), C2 and N2. O of reviews: R_SPEED (starred) and R_SEARCH.
"""

import re
import time
from collections.abc import Mapping, Sequence
from urllib.parse import urlsplit

from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

RELEASE, DOCS, SEARCH = "1-release-work", "2-docs-work", "3-search-work"
EMPTY_PLAN, OTHER_PLAN = "4-an-empty-plan", "5-another-empty-plan"
A_STAR, N2, C2, A2, B1, A3, N1 = "1-check-the-release-notes", "2-tidy-the-feed-button", "3-time-the-search-route", "4-count-the-core-rows", "5-write-the-docs-index", "6-tag-the-release", "7-keep-the-core-cursor"
A4, C1, A5, N3, B2, A6, A7 = "8-upload-the-package", "9-index-the-core-search", "10-announce-the-release", "11-say-why-a-write-failed", "12-link-the-docs-guide", "13-plan-the-next-release", "14-draft-the-plan"
A_DONE, A_INBOX, INBOXED, CORE_DONE = "15-the-old-release", "16-a-report-on-the-release", "17-a-report-in-the-inbox", "18-a-closed-core-issue"
R_PAGE, R_SCRIPT, R_SIGN, R_PROOF = "1-coduck:draw-the-release-page", "1-coduck:tidy-the-release-script", "1-coduck:sign-the-tarball", "1-coduck:proofread-the-docs"
R_FOOTER, R_RETIRED, R_SPEED, R_SEARCH = "1-coduck:fix-the-page-footer", "1-coduck:retire-the-old-page", "1-coduck:speed-up-the-listing", "1-coduck:search-the-reviews"
LONG_TITLE = "Announce the release on the mailing list, the forum, the blog and every other channel the project has used before"
TITLES = {
    A_STAR: "Check the release notes",
    N2: "Tidy the feed button",
    C2: "Time the search route",
    A2: "Count the core rows",
    B1: "Write the docs index",
    A3: "Tag the release",
    N1: "Keep the core cursor",
    A4: "Upload the package",
    C1: "Index the core search",
    A5: LONG_TITLE,
    N3: "Say why a write failed",
    B2: "Link the docs guide",
    A6: "Plan the next release",
    A7: "Draft the plan",
}
# Each issue in a commit of its own, an hour after the one before, in this order: the latest activity is the last.
ISSUES = [
    (A_STAR, sf.issue(TITLES[A_STAR], state="todo")),
    (N2, sf.issue(TITLES[N2], state="todo")),
    (C2, sf.issue(TITLES[C2], state="todo")),
    (A2, sf.issue(TITLES[A2], state="todo", labels=["core"])),
    (B1, sf.issue(TITLES[B1], state="todo")),
    (A3, sf.issue(TITLES[A3], state="in progress", reviews=[R_SIGN])),
    (N1, sf.issue(TITLES[N1], state="todo", labels=["core"])),
    (A4, sf.issue(TITLES[A4], state="paused")),
    (C1, sf.issue(TITLES[C1], state="todo", labels=["core"])),
    (A5, sf.issue(TITLES[A5], state="proposed", labels=["page"])),
    (N3, sf.issue(TITLES[N3], state="todo")),
    (B2, sf.issue(TITLES[B2], state="todo")),
    (A6, sf.issue(TITLES[A6], state="todo", children=[A7])),
    (A7, sf.issue(TITLES[A7], state="todo")),
    (A_DONE, sf.issue("The old release", state="complete")),
    (A_INBOX, sf.issue("A report on the release")),
    (INBOXED, sf.issue("A report in the inbox")),
    (CORE_DONE, sf.issue("A closed core issue", state="complete", labels=["core"])),
]
PROJECTS = {
    f"projects/{RELEASE}.md": sf.project("Release work", issues=[A_STAR, A2, A3, A4, A5, A6, A_DONE, A_INBOX], reviews=[R_PAGE, R_SCRIPT]),
    f"projects/{DOCS}.md": sf.project("Docs work", state="closed", issues=[B1, B2], reviews=[R_PROOF]),
    f"projects/{SEARCH}.md": sf.project("Search work", issues=[C1, C2], reviews=[R_SEARCH]),
}
EMPTY_PLANS = {f"projects/{EMPTY_PLAN}.md": sf.project("An empty plan"), f"projects/{OTHER_PLAN}.md": sf.project("Another empty plan")}
# The reviews, opened in this order an hour apart, two days before the first issue, each with its labels.
REVIEWS = [
    (R_PAGE, "Draw the release page", ["page"]),
    (R_SCRIPT, "Tidy the release script", []),
    (R_SIGN, "Sign the tarball", []),
    (R_PROOF, "Proofread the docs", []),
    (R_FOOTER, "Fix the page footer", ["page"]),
    (R_RETIRED, "Retire the old page", ["page"]),
    (R_SPEED, "Speed up the listing", []),
    (R_SEARCH, "Search the reviews", []),
]
REVIEWED = sf.T0 - 48 * pf.HOUR
OPEN_ISSUES = [A7, A6, B2, N3, A5, C1, A4, N1, A3, B1, A2, C2, N2, A_STAR]
OPEN_REVIEWS = [R_SEARCH, R_SPEED, R_FOOTER, R_PROOF, R_SIGN, R_SCRIPT, R_PAGE]
CORE, PAGE, DONE = "Core issues", "Page reviews", "Done reviews"
VIEWS = [("reviews", PAGE, "label=page"), ("issues", CORE, "label=core"), ("reviews", DONE, "state=done")]
STARRED = [("issues", A_STAR), ("issues", N3), ("reviews", R_SCRIPT), ("reviews", R_SPEED)]
# What each list shows in the example, a line where the starred part ends.
LINE = "|"
CARD_ISSUES = [A_STAR, LINE, A7, A6, A5, A4]
CARD_REVIEWS = [R_SCRIPT, LINE, R_SIGN, R_PAGE]
OTHER_ISSUES = [N3, LINE, C2, N2]
OTHER_REVIEWS = [R_SPEED, LINE, R_SEARCH]
NOTHING_PINNED = "No project is pinned. Pin one on Projects or on its page."
NOT_A_ROW = "Not one of its rows."

ROWS = "[data-cd=issue-row], [data-cd=review-line]"
LIST = "(list) => [...list.querySelectorAll('[data-cd=issue-row], [data-cd=review-line], [data-cd=star-line]')].map((el) => (el.dataset.cd === 'star-line' ? '|' : el.dataset.name))"
LISTS = "(found) => found.map((el) => [el.dataset.list, el.dataset.name == null ? null : el.dataset.name])"
SECTIONS = "(found) => found.map((el) => el.dataset.section)"
# The words of a section outside its lists and cards: its heading with its counts.
HEAD_WORDS = "(sec) => { const copy = sec.cloneNode(true); copy.querySelectorAll('[data-cd=home-list], [data-cd=home-project], [data-cd=ck-help]').forEach((el) => el.remove()); return copy.textContent.replace(/\\s+/g, ' ').trim(); }"
HOOKS = "(row) => [...row.querySelectorAll('[data-cd]')].map((el) => el.dataset.cd)"


# ==== the state


def open_reviews(repo: g.Repo, coduck, note) -> None:
    """Opens the reviews of REVIEWS in their order, each on a branch of its own whose head is a minute older than the
    review, an hour after the one before, so that their latest activity stands in that order."""
    for k, (name, title, labels) in enumerate(REVIEWS, start=1):
        branch = name.partition(":")[2]
        when = REVIEWED + k * pf.HOUR
        worktree = g.add_worktree(repo.root, repo.root.parent / f"{repo.name}-{branch}", branch)
        g.commit_files(worktree, {f"{branch}.txt": f"{title}\n"}, title, when=when - 60)
        stamp = f"@{when} +0000"
        env: dict[str, str | None] = {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
        options = [arg for label in labels for arg in ("-l", label)]
        made = coduck.opened(coduck(worktree, "open", *options, note(f"# {title}\n\nWhat the branch does, in a sentence.\n"), env=env))
        assert made == name


def built(
    isolated,
    server,
    repo: g.Repo | None = None,
    coduck=None,
    note=None,
    *,
    pins: Sequence[str] = (DOCS, RELEASE),
    views: Sequence[tuple[str, str, str]] = VIEWS,
    starred: Sequence[tuple[str, str]] = STARRED,
    files: Mapping[str, str] | None = None,
) -> pf.State:
    """The example state: the products and the projects in one commit, then each issue of ISSUES in a commit of its
    own; with a repo, the reviews of REVIEWS, R_RETIRED done; then the pins, the views and the stars given, through
    the routes, the stars of reviews only with a repo."""
    commits = [pf.Commit(rp.PRODUCTS | PROJECTS | dict(files or {}), message="Bring in the products and the projects\n")]
    commits += [pf.Commit({f"issues/{name}.md": text}, message=f"Write issue {name}\n") for name, text in ISSUES]
    state = pf.State(sf.state_path(isolated), pf.seed_history(isolated, commits))
    if repo is not None:
        open_reviews(repo, coduck, note)
        server.done(R_RETIRED).expect_ok()
    for name in pins:
        server.put(f"/api/pins/{name}", {}).expect_ok()
    for page, name, query in views:
        pf.pin_view(server, page, name, query)
    for kind, name in starred:
        if kind == "issues" or repo is not None:
            pf.star(server, kind, name)
    return state


# ==== the hooks of Home


def section(page: Page, which: str) -> Locator:
    return page.locator(cd("home-section", section=which))


def fold(page: Page, which: str, heading: bool = False) -> Locator:
    """The arrow of a section, or with heading its heading, both of which fold it."""
    found = section(page, which).locator(cd("home-fold"))
    return found.last if heading else found.first


def card(page: Page, name: str) -> Locator:
    return page.locator(cd("home-project", name=name))


def card_list(page: Page, project: str, kind: str) -> Locator:
    return card(page, project).locator(cd("home-list", list="project", kind=kind))


def view_list(page: Page, kind: str, name: str) -> Locator:
    return page.locator(cd("home-list", list="view", kind=kind, name=name))


def others(page: Page, kind: str) -> Locator:
    return page.locator(cd("home-list", list="others", kind=kind))


def row_of(scope: Locator, name: str) -> Locator:
    return scope.locator(f'[data-cd=issue-row][data-name="{name}"], [data-cd=review-line][data-name="{name}"]')


def expect_list(scope: Locator, expected: Sequence[str], timeout: float = 10) -> None:
    """Waits until the list shows exactly these rows in this order, LINE where its line after the starred ones
    stands."""
    last: list[str] = []
    deadline = time.monotonic() + timeout
    while True:
        last = scope.evaluate(LIST) if scope.count() == 1 else [f"{scope.count()} lists"]
        if last == list(expected):
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"the list shows {last}, not {list(expected)}")
        time.sleep(0.05)


def expect_counts(scope: Locator, n: int, starred: int, shown: int) -> None:
    expect(scope).to_have_attribute("data-n", str(n))
    expect(scope).to_have_attribute("data-starred", str(starred))
    expect(scope).to_have_attribute("data-shown", str(shown))


def head_link(scope: Locator, href: str) -> Locator:
    """The link of a list's heading to the address: the heading itself, a link in it, or its link at the right."""
    return scope.locator(f'a[data-cd=list-head][href="{href}"], [data-cd=list-head] a[href="{href}"], [data-cd=list-open][href="{href}"]').first


def lists_of(page: Page, which: str) -> list[list]:
    return section(page, which).locator(cd("home-list")).evaluate_all(LISTS)


def listed_at(page: Page, server, address: str, hook: str, count: int) -> list[str]:
    """Loads a list at the address and answers the rows it shows, Starred and then Everything else, once it shows
    count of them."""
    page.goto(server.url(address))
    expect(pf.section(page, pf.REST)).to_be_visible()
    expect(page.locator(f"[data-cd=section] [data-cd={hook}]")).to_have_count(count)
    return [name for which in (pf.STARRED, pf.REST) for name in pf.section(page, which).locator(cd(hook)).evaluate_all(pf.NAMES)]


def shown_names(scope: Locator) -> list[str]:
    return [name for name in scope.evaluate(LIST) if name != LINE]


def address(page: Page) -> str:
    """The page's address as it stands now, a replaceState included, which page.url learns only later."""
    return page.evaluate("() => location.pathname + location.search + location.hash")


def home(page: Page, server) -> None:
    """Loads Home and waits until its three sections show."""
    page.goto(server.url("/"))
    expect(page.locator(cd("home-section"))).to_have_count(3)


# ==== the way back, as test_page_way_back reads it


def way(page: Page) -> Locator:
    return page.locator(cd("way-back"))


def expect_way(page: Page, name: str, label: str, at: int, of: int) -> None:
    expect(way(page)).to_have_attribute("data-name", name)
    expect(way(page).locator(cd("back"))).to_have_text(label)
    expect(way(page).locator(cd("walk"))).to_have_attribute("data-at", str(at))
    expect(way(page).locator(cd("walk"))).to_have_attribute("data-of", str(of))


def opened_from(page: Page, scope: Locator, name: str, kind: str = "issues") -> None:
    """Opens the item by a click on the title of its row in the list, and waits for its page."""
    row_of(scope, name).locator(cd("row-title")).click()
    page.wait_for_url(re.compile(rf"/{kind}/{re.escape(name)}$"))


# ==== the tests


def test_home_is_at_the_root_with_no_tab_and_the_mark_leads_there(server, isolated, tab):
    built(isolated, server)
    bar = pf.app_bar(tab)
    for start in ("/projects", f"/issues/{A2}"):
        tab.goto(server.url(start))
        expect(bar.locator(cd("brand"))).to_have_attribute("href", "/")
        expect(bar.locator(cd("brand"))).to_have_attribute("title", "Home")

    bar.locator(cd("brand")).click()

    tab.wait_for_url(server.url("/"))
    expect(tab.locator(cd("page-title"))).to_have_text("Home")
    expect(tab.locator(cd("home-section"))).to_have_count(3)
    expect(tab).to_have_title("Home: CoDuck")
    expect(pf.bar(tab, "reviews")).to_have_count(0)
    tabs = bar.locator(cd("app-tab"))
    expect(tabs).to_have_count(3)
    assert tabs.evaluate_all("(found) => found.map((el) => el.dataset.tab)") == ["reviews", "projects", "issues"]
    expect(bar.locator("[data-cd=app-tab][aria-current]")).to_have_count(0)
    for hook in ("menu", "search", "inbox", "settings"):
        expect(bar.locator(cd(hook))).to_be_visible()
    expect(bar.locator(cd("inbox-count"))).to_have_attribute("data-n", "2")

    panel = pf.open_feed(tab)

    expect(panel.locator(cd("feed-issues"))).to_be_visible()
    expect(tab.locator(cd("page-title"))).to_have_text("Home")


def test_the_head_says_home_and_counts_the_inbox(server, isolated, tab):
    state = built(isolated, server)
    home(tab, server)

    expect(tab.locator(cd("page-title"))).to_have_text("Home")
    expect(tab.locator(cd("page-title")).locator("xpath=..").locator(cd("help")).first).to_be_visible()
    button = tab.locator(cd("inbox-button"))
    expect(button).to_have_attribute("href", "/inbox")
    expect(button).to_have_attribute("data-n", "2")
    expect(button).to_contain_text("The inbox")

    state.commit({f"issues/{N2}.md": sf.issue(TITLES[N2])})

    expect(button).to_have_attribute("data-n", "3")
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "3")


def test_the_three_sections_fold_and_each_fold_holds_in_the_tab(server, isolated, tab):
    built(isolated, server)
    home(tab, server)
    assert tab.locator(cd("home-section")).evaluate_all(SECTIONS) == ["projects", "reviews", "issues"]
    for which in ("projects", "reviews", "issues"):
        expect(section(tab, which)).to_have_attribute("aria-expanded", "true")
        expect(fold(tab, which)).to_have_attribute("aria-expanded", "true")
    expect(card(tab, RELEASE)).to_be_visible()
    heads = {which: section(tab, which).evaluate(HEAD_WORDS) for which in ("reviews", "issues")}

    fold(tab, "reviews").click()
    fold(tab, "issues", heading=True).click()
    fold(tab, "projects").click()

    for which in ("projects", "reviews", "issues"):
        expect(section(tab, which)).to_have_attribute("aria-expanded", "false")
        expect(fold(tab, which)).to_have_attribute("aria-expanded", "false")
        expect(section(tab, which).locator(cd("home-list"))).to_have_count(0)
    expect(card(tab, RELEASE)).to_have_count(0)
    expect(section(tab, "projects")).to_contain_text("Pinned projects")
    for which, words in heads.items():
        assert section(tab, which).evaluate(HEAD_WORDS) == words

    fold(tab, "projects", heading=True).click()
    tab.reload()

    expect(card(tab, RELEASE)).to_be_visible()
    expect(section(tab, "projects")).to_have_attribute("aria-expanded", "true")
    for which in ("reviews", "issues"):
        expect(section(tab, which)).to_have_attribute("aria-expanded", "false")
    assert tab.evaluate("() => sessionStorage.getItem('coduck.home')") is not None
    other = tab.context.new_page()
    try:
        home(other, server)
        for which in ("projects", "reviews", "issues"):
            expect(section(other, which)).to_have_attribute("aria-expanded", "true")
    finally:
        other.close()


def test_a_card_lists_its_open_issues_and_reviews_starred_first_and_cut_at_five(repo, coduck, note, server, isolated, tab):
    built(isolated, server, repo, coduck, note)
    home(tab, server)

    issues, reviews = card_list(tab, RELEASE, "issue"), card_list(tab, RELEASE, "review")
    expect_list(issues, CARD_ISSUES)
    expect_counts(issues, 7, 1, 5)
    expect(issues.locator(cd("shown-count"))).to_have_text("5 of 7 shown")
    expect(issues.locator(cd("show-more"))).to_be_visible()
    expect_list(reviews, CARD_REVIEWS)
    expect_counts(reviews, 3, 1, 3)
    expect(reviews.locator(cd("show-more"))).to_have_count(0)
    expect_list(card_list(tab, DOCS, "issue"), [B2, B1])
    expect_list(card_list(tab, DOCS, "review"), [R_PROOF])
    expect(card(tab, RELEASE).locator(f'a[href="/projects/{RELEASE}?tab=reviews"]', has_text="3 open reviews")).to_be_visible()
    expect(card(tab, DOCS).locator(f'a[href="/projects/{DOCS}?tab=reviews"]', has_text="1 open review")).to_be_visible()
    expect(card(tab, RELEASE).locator(f'a[href="/projects/{RELEASE}"]').first).to_contain_text("Release work")
    expect(card(tab, RELEASE)).to_contain_text("active")
    expect(card(tab, RELEASE).locator(cd("product-pill")).first).to_be_visible()
    expect(card(tab, RELEASE).locator(cd("label"))).to_have_count(0)

    issues.locator(cd("show-more")).click()

    expect_list(issues, [*CARD_ISSUES, A3, A2])
    expect_counts(issues, 7, 1, 7)


def test_the_cards_stand_by_activity_and_a_closed_one_says_so(server, isolated, tab):
    state = built(isolated, server, pins=(DOCS, OTHER_PLAN, RELEASE, EMPTY_PLAN), files=EMPTY_PLANS)
    cards = tab.locator(cd("home-project"))
    home(tab, server)

    # Release work's newest board change is newer than Docs work's; the two empty plans tie, in the order pinned.
    pf.expect_names(cards, [RELEASE, DOCS, OTHER_PLAN, EMPTY_PLAN])
    expect(card(tab, DOCS)).to_have_attribute("data-state", "closed")
    expect(card(tab, DOCS)).to_contain_text("Closed")
    expect(card(tab, RELEASE)).to_have_attribute("data-state", "open")
    expect(card(tab, RELEASE)).not_to_contain_text("Closed")

    state.commit({f"issues/{B1}.md": sf.issue(TITLES[B1], state="todo", text="Changed while Home was open.")})

    pf.expect_names(cards, [DOCS, RELEASE, OTHER_PLAN, EMPTY_PLAN])
    expect_list(card_list(tab, DOCS, "issue"), [B1, B2])


def test_a_pin_of_no_project_and_of_an_unreadable_one_has_no_card(server, isolated, tab):
    built(isolated, server, pins=(), views=(), files={"projects/6-no-state.md": pf.NO_STATE_PROJECT})
    path = pf.pins_path(isolated)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"format": 1, "projects": ["77-gone", "6-no-state"]}')
    home(tab, server)

    expect(section(tab, "projects").locator(cd("empty"))).to_have_text(NOTHING_PINNED)
    expect(tab.locator(cd("home-project"))).to_have_count(0)

    tab.goto(server.url("/projects"))

    expect(tab.locator(cd("project-tile", name="77-gone"))).to_have_attribute("data-missing", "1")
    expect(tab.locator(cd("project-tile", name="6-no-state"))).to_be_visible()

    home(tab, server)
    expect(section(tab, "projects").locator(cd("empty"))).to_be_visible()
    server.put(f"/api/pins/{RELEASE}", {}).expect_ok()

    pf.expect_names(tab.locator(cd("home-project")), [RELEASE])
    expect(section(tab, "projects")).not_to_contain_text(NOTHING_PINNED)


def test_a_views_segment_holds_what_its_address_shows_its_state_among_its_filters(repo, coduck, note, server, isolated, tab):
    views = [*VIEWS, ("issues", "Closed core", "state=closed&label=core"), ("issues", "All core", "state=all&label=core"), ("issues", "Core by creation", "label=core&sort=created")]
    state = built(isolated, server, repo, coduck, note, views=views, starred=[("issues", A2)])
    # N1 changes last, so that its latest activity and its creation order differ.
    state.commit({f"issues/{N1}.md": sf.issue(TITLES[N1], state="todo", labels=["core"], text="Changed after the others.")})
    home(tab, server)

    segments = [
        ("issue", CORE, "/issues?label=core", [A2, LINE, N1, C1], "3 open issues, 1 starred"),
        ("issue", "Closed core", "/issues?state=closed&label=core", [CORE_DONE], "1 closed issue"),
        ("issue", "All core", "/issues?state=all&label=core", [A2, LINE, N1, CORE_DONE, C1], "4 issues, 1 starred"),
        ("issue", "Core by creation", "/issues?label=core&sort=created", [A2, LINE, N1, C1], "3 open issues, 1 starred"),
        ("review", PAGE, "/reviews?label=page", [R_FOOTER, R_PAGE], "2 open reviews"),
        ("review", DONE, "/reviews?state=done", [R_RETIRED], "1 done review"),
    ]
    for kind, name, to, expected, words in segments:
        found = view_list(tab, kind, name)
        expect_list(found, expected)
        expect(found.locator(cd("list-head"))).to_contain_text(name)
        expect(found.locator(cd("list-head"))).to_contain_text(words)
        expect(found.locator(cd("list-open"))).to_have_attribute("href", to)
        expect(found.locator(cd("list-open"))).to_have_text("Open the view")

    for kind, name, to, expected, _ in segments:
        rows = [row for row in expected if row != LINE]
        listed = listed_at(tab, server, to, "issue-row" if kind == "issue" else "row", len(rows))
        # The sort of a view of Issues does not apply on Home: the same rows, by their latest activity.
        assert (sorted(listed) if "sort=" in to else listed) == (sorted(rows) if "sort=" in to else rows), f"{name}: Home shows {rows}, {to} shows {listed}"

    home(tab, server)
    view_list(tab, "issue", CORE).locator(cd("list-open")).click()

    tab.wait_for_url(server.url("/issues?label=core"))


def test_each_view_shows_in_its_own_pages_section(server, isolated, tab):
    built(isolated, server, views=[("reviews", PAGE, "label=page"), ("reviews", DONE, "state=done")])
    home(tab, server)

    pf.until(lambda: lists_of(tab, "reviews") == [["view", PAGE], ["view", DONE], ["others", None]], what="the views of reviews and the last segment")
    assert lists_of(tab, "issues") == [["others", None]]
    expect(view_list(tab, "review", PAGE).locator(cd("empty"))).to_have_text("The view keeps no review now.")

    pf.pin_view(server, "issues", CORE, "label=core")

    pf.until(lambda: tab.evaluate("true") and lists_of(tab, "issues") == [["view", CORE], ["others", None]], what="the view of Issues in its section")
    assert lists_of(tab, "reviews") == [["view", PAGE], ["view", DONE], ["others", None]]
    expect(tab.locator(cd("home-list", list="view", kind="review", name=CORE))).to_have_count(0)


def test_an_odd_query_of_a_view_reads_as_its_list_reads_it(repo, coduck, note, server, isolated, tab):
    views = [
        ("issues", "Odd state", "state=sideways&label=core&colour=blue"),
        ("issues", "Gone product", "product=9-gone&label=core"),
        ("reviews", "Gone product reviews", "product=9-gone"),
        ("reviews", "Old done", "done=all&label=page"),
        ("reviews", "Odd review state", "state=sideways&label=page"),
    ]
    built(isolated, server, repo, coduck, note, views=views, starred=())
    home(tab, server)

    shown: dict[str, list[str]] = {}
    for kind, name, expected in (
        ("issue", "Odd state", [C1, N1, A2]),
        ("issue", "Gone product", [C1, N1, A2]),
        ("review", "Gone product reviews", []),
        ("review", "Old done", [R_FOOTER, R_PAGE]),
        ("review", "Odd review state", [R_FOOTER, R_PAGE]),
    ):
        found = view_list(tab, kind, name)
        expect_list(found, expected)
        if not expected:
            expect(found.locator(cd("empty"))).to_have_text("The view keeps no review now.")
        shown[name] = expected
    to = {name: view_list(tab, "issue" if page == "issues" else "review", name).locator(cd("list-open")).get_attribute("href") for page, name, _ in views}

    for page, name, query in views:
        assert to[name] == f"/{page}?{query}"
        assert listed_at(tab, server, f"/{page}?{query}", "issue-row" if page == "issues" else "row", len(shown[name])) == shown[name], name


def test_the_last_segment_holds_the_open_items_no_other_list_holds(repo, coduck, note, server, isolated, tab):
    built(isolated, server, repo, coduck, note)
    home(tab, server)

    issues, reviews = others(tab, "issue"), others(tab, "review")
    expect_list(issues, OTHER_ISSUES)
    expect_counts(issues, 3, 1, 3)
    expect_list(reviews, OTHER_REVIEWS)
    expect_counts(reviews, 2, 1, 2)
    for scope, words, to, link in ((issues, "Other open issues", "/issues", "Open Issues"), (reviews, "Other open reviews", "/reviews", "Open the Reviews list")):
        expect(scope.locator(cd("list-head"))).to_contain_text(words)
        expect(scope.locator(cd("list-head")).locator(cd("help"))).to_be_visible()
        expect(scope.locator(cd("list-open"))).to_have_attribute("href", to)
        expect(scope.locator(cd("list-open"))).to_have_text(link)
        expect(scope.locator(cd("list-open"))).to_have_attribute("title", re.compile("pinned"))
    # An item stands in every list whose set holds it: R_PAGE on Release work's card and in Page reviews, A2 in Core
    # issues while Release work's card shows it only past its cut, and neither in a last segment.
    expect(row_of(card_list(tab, RELEASE, "review"), R_PAGE)).to_be_visible()
    expect(row_of(view_list(tab, "review", PAGE), R_PAGE)).to_be_visible()
    expect(row_of(view_list(tab, "issue", CORE), A2)).to_be_visible()
    expect(card_list(tab, RELEASE, "issue")).to_have_attribute("data-n", "7")

    server.delete(f"/api/pins/views/{CORE.replace(' ', '%20')}").expect_ok()

    expect_list(issues, [N3, LINE, C1, N1, C2, N2])
    expect(view_list(tab, "issue", CORE)).to_have_count(0)
    expect(row_of(issues, A2)).to_have_count(0)


def test_with_nothing_pinned_home_is_the_two_last_segments(repo, coduck, note, server, isolated, tab):
    state = built(isolated, server, repo, coduck, note, pins=(), views=(), starred=(), files=EMPTY_PLANS)
    home(tab, server)

    expect(section(tab, "projects").locator(cd("empty"))).to_have_text(NOTHING_PINNED)
    assert lists_of(tab, "reviews") == [["others", None]]
    assert lists_of(tab, "issues") == [["others", None]]
    expect_list(others(tab, "review"), OPEN_REVIEWS[:5])
    expect_counts(others(tab, "review"), 7, 0, 5)
    expect_list(others(tab, "issue"), OPEN_ISSUES[:5])
    expect_counts(others(tab, "issue"), 14, 0, 5)

    server.put(f"/api/pins/{EMPTY_PLAN}", {}).expect_ok()
    for page, name, query in (("issues", "Nothing kept", "q=no-such-words"), ("reviews", "Nothing reviewed", "q=no-such-words"), ("issues", "Every open issue", "state=open")):
        pf.pin_view(server, page, name, query)

    expect(card_list(tab, EMPTY_PLAN, "issue").locator(cd("empty"))).to_have_text("No open issue is on its board.")
    expect(card_list(tab, EMPTY_PLAN, "review").locator(cd("empty"))).to_have_text("No open review is of it.")
    expect(view_list(tab, "issue", "Nothing kept").locator(cd("empty"))).to_have_text("The view keeps no issue now.")
    expect(view_list(tab, "review", "Nothing reviewed").locator(cd("empty"))).to_have_text("The view keeps no review now.")
    expect(others(tab, "issue").locator(cd("empty"))).to_have_text("Every open issue is in a pinned project or a pinned view above.")
    expect_list(others(tab, "review"), OPEN_REVIEWS[:5])

    for name in OPEN_REVIEWS:
        server.done(name).expect_ok()
    state.commit({f"issues/{name}.md": sf.issue(TITLES[name], state="complete") for name in OPEN_ISSUES})

    expect(others(tab, "issue").locator(cd("empty"))).to_have_text("No issue is open outside the inbox.")
    expect(others(tab, "review").locator(cd("empty"))).to_contain_text("No review is open yet.")
    expect(others(tab, "review").locator(cd("empty"))).to_contain_text("in a clone, on the branch to review, opens one.")
    expect(view_list(tab, "issue", "Every open issue").locator(cd("empty"))).to_have_text("The view keeps no issue now.")


def test_show_more_shows_five_more_and_holds_through_a_redraw(server, isolated, tab):
    starred = [A_STAR, N2, C2, A2, B1, A3, N1]
    state = built(isolated, server, pins=(), views=(), starred=[("issues", name) for name in starred])
    by_activity = [N1, A3, B1, A2, C2, N2, A_STAR]
    rest = [A7, A6, B2, N3, A5, C1, A4]
    issues = others(tab, "issue")
    home(tab, server)

    # Seven starred: the cut falls inside the starred part, and the line shows once the rest is reached.
    expect_list(issues, by_activity[:5])
    expect_counts(issues, 14, 7, 5)
    expect(issues.locator(cd("shown-count"))).to_have_text("5 of 14 shown")
    expect(issues.locator(cd("show-more"))).to_have_text("Show 5 more")

    issues.locator(cd("show-more")).click()

    expect_list(issues, [*by_activity, LINE, *rest[:3]])
    expect(issues.locator(cd("shown-count"))).to_have_text("10 of 14 shown")
    tab.evaluate("() => { window.homeBefore = document.querySelector('[data-cd=home-section]'); }")

    state.commit({"issues/19-write-the-changelog.md": sf.issue("Write the changelog", state="todo")})

    expect_list(issues, [*by_activity, LINE, "19-write-the-changelog", *rest[:2]])
    expect(issues.locator(cd("shown-count"))).to_have_text("10 of 15 shown")
    assert tab.evaluate("() => window.homeBefore !== undefined")

    issues.locator(cd("show-more")).click()

    expect_list(issues, [*by_activity, LINE, "19-write-the-changelog", *rest])
    expect(issues.locator(cd("show-more"))).to_have_count(0)
    expect(issues.locator(cd("show-first"))).to_have_text("Show the first 5")

    issues.locator(cd("show-first")).click()

    expect_list(issues, by_activity[:5])
    issues.locator(cd("show-more")).click()
    expect_counts(issues, 15, 7, 10)

    tab.reload()

    expect_list(issues, by_activity[:5])
    expect_counts(issues, 15, 7, 5)


def test_the_heads_link_to_the_board_the_tab_the_view_and_the_lists(server, isolated, tab):
    built(isolated, server)
    home(tab, server)

    for scope, to in (
        (card_list(tab, RELEASE, "issue"), f"/projects/{RELEASE}"),
        (card_list(tab, RELEASE, "review"), f"/projects/{RELEASE}?tab=reviews"),
        (view_list(tab, "issue", CORE), "/issues?label=core"),
        (view_list(tab, "review", PAGE), "/reviews?label=page"),
        (others(tab, "issue"), "/issues"),
        (others(tab, "review"), "/reviews"),
    ):
        expect(head_link(scope, to)).to_be_visible()

    head_link(card_list(tab, RELEASE, "issue"), f"/projects/{RELEASE}").click()

    tab.wait_for_url(server.url(f"/projects/{RELEASE}"))
    home(tab, server)
    head_link(others(tab, "review"), "/reviews").click()
    tab.wait_for_url(server.url("/reviews"))
    expect(pf.bar(tab, "reviews")).to_be_visible()


def test_the_rows_of_home_and_their_clicks(repo, coduck, note, server, isolated, tab, tmp_path):
    built(isolated, server, repo, coduck, note)
    coduck.ok(tmp_path, "issues", "comment", N1, note("The cursor jumps after a write."))
    server.post_all(R_FOOTER, "comment", "Looks fine so far.").expect_ok()
    sent = rp.writes(tab)
    home(tab, server)

    issue = row_of(view_list(tab, "issue", CORE), N1)
    expect(issue.locator(cd("waiting-mark"))).to_have_text("1 thread waiting")
    hooks = issue.evaluate(HOOKS)
    assert hooks[0] == "star" and "row-check" not in hooks, hooks
    for hook in ("issue-state", "row-title", "num", "product-pill", "when"):
        expect(issue.locator(cd(hook)).first).to_be_visible()
    expect(issue.locator(cd("issue-state"))).not_to_have_attribute("data-do", re.compile(".*"))
    expect(issue.locator(cd("label", label="core"))).to_be_visible()
    expect(issue.locator(cd("label", label="core")).locator("a")).to_have_count(0)
    expect(issue.locator(cd("label-link"))).to_have_count(0)
    expect(row_of(card_list(tab, RELEASE, "issue"), A5)).to_be_visible()
    expect(card_list(tab, RELEASE, "issue").locator(cd("label"))).to_have_count(0)

    review = row_of(others(tab, "review"), R_SEARCH)
    expect(review).to_have_attribute("data-state", "open")
    expect(review).to_have_attribute("data-href", f"/reviews/{R_SEARCH}")
    assert review.evaluate(HOOKS)[0] == "star"
    for hook in ("review-state", "row-title", "num", "product-pill", "when"):
        expect(review.locator(cd(hook)).first).to_be_visible()
    expect(review.locator(cd("project-ref"))).to_have_attribute("data-name", SEARCH)
    expect(review.locator(cd("new-mark"))).to_contain_text(re.compile(r"Not reviewed yet, \d+[mhd]"))
    footer = row_of(view_list(tab, "review", PAGE), R_FOOTER)
    expect(footer.locator(cd("waits"))).to_have_text("waits on the author")
    expect(footer.locator(cd("new-mark"))).to_have_count(0)
    retired = row_of(view_list(tab, "review", DONE), R_RETIRED)
    expect(retired).to_have_attribute("data-state", "done")
    expect(retired.locator(cd("review-state"))).to_have_attribute("data-state", "done")
    expect(retired.locator(cd("new-mark"))).to_have_count(0)
    assert sent == []

    for scope, name, hook, to in (
        (others(tab, "review"), R_SEARCH, "when", f"/reviews/{R_SEARCH}"),
        (view_list(tab, "issue", CORE), N1, "num", f"/issues/{N1}"),
        (others(tab, "issue"), C2, "row-title", f"/issues/{C2}"),
    ):
        home(tab, server)
        row_of(scope, name).locator(cd(hook)).first.click()
        tab.wait_for_url(server.url(to))


def test_a_star_on_home_moves_its_row_in_every_list_that_holds_it(server, isolated, tab):
    built(isolated, server)
    home(tab, server)
    on_card, in_view = card_list(tab, RELEASE, "issue"), view_list(tab, "issue", CORE)
    expect_list(on_card, CARD_ISSUES)
    expect_list(in_view, [C1, N1, A2])

    row_of(in_view, A2).locator(cd("star")).click()

    # A2, newer than A_STAR, leads the starred part of Release work's card, which now shows it; Core issues too.
    expect_list(on_card, [A2, A_STAR, LINE, A7, A6, A5])
    expect_list(in_view, [A2, LINE, C1, N1])
    expect(in_view.locator(cd("list-head"))).to_contain_text("3 open issues, 1 starred")
    for scope in (on_card, in_view):
        expect(row_of(scope, A2)).to_have_class(re.compile(r"\bflash\b"))
        expect(row_of(scope, A2).locator(cd("star"))).to_have_attribute("aria-pressed", "true")
    assert pf.stars_of(server)["issues"] == [A_STAR, N3, A2]

    row_of(on_card, A2).locator(cd("star")).click()

    expect_list(on_card, CARD_ISSUES)
    expect_list(in_view, [C1, N1, A2])
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server)["issues"] == [A_STAR, N3], what="the star taken away")


def test_an_unreadable_pins_file_leaves_home_drawn_with_its_refusal(server, isolated, tab):
    built(isolated, server, pins=(), views=(), starred=())
    path = pf.pins_path(isolated)
    path.parent.mkdir(parents=True, exist_ok=True)
    broken = '{"format": 3, "projects": [], "views": [], "stars": {"issues": ["1-check-the-release-notes"]}}'
    path.write_text(broken)
    words = f"the pins file {path} holds what this version cannot read; move it away"
    home(tab, server)

    expect(section(tab, "projects").locator(cd("pins-problem"))).to_have_text(words)
    expect(tab.locator(cd("home-project"))).to_have_count(0)
    assert lists_of(tab, "reviews") == [["others", None]]
    assert lists_of(tab, "issues") == [["others", None]]
    expect_list(others(tab, "issue"), OPEN_ISSUES[:5])
    expect_counts(others(tab, "issue"), 14, 0, 5)
    expect(tab.locator(cd("star-line"))).to_have_count(0)
    for name in OPEN_ISSUES[:5]:
        star = row_of(others(tab, "issue"), name).locator(cd("star"))
        expect(star).to_be_disabled()
        expect(star).to_have_attribute("title", words)
    assert path.read_text() == broken


def test_j_k_enter_and_s_on_home(server, isolated, tab):
    built(isolated, server)
    current = '[data-cd=issue-row][aria-current="true"], [data-cd=review-line][aria-current="true"]'
    home(tab, server)
    expect_list(card_list(tab, RELEASE, "issue"), CARD_ISSUES)

    tab.keyboard.press("j")

    expect(row_of(card_list(tab, RELEASE, "issue"), A_STAR)).to_have_attribute("aria-current", "true")
    for _ in range(5):
        tab.keyboard.press("j")
    # The rows past the cut of Release work's card are left out: after A4 comes Docs work's first row.
    expect(row_of(card_list(tab, DOCS, "issue"), B2)).to_have_attribute("aria-current", "true")
    expect(tab.locator(current)).to_have_count(1)
    tab.keyboard.press("k")
    expect(row_of(card_list(tab, RELEASE, "issue"), A4)).to_have_attribute("aria-current", "true")

    fold(tab, "projects").click()
    tab.reload()
    expect(section(tab, "projects")).to_have_attribute("aria-expanded", "false")
    expect_list(view_list(tab, "issue", CORE), [C1, N1, A2])
    tab.keyboard.press("j")
    tab.keyboard.press("j")

    in_view = view_list(tab, "issue", CORE)
    expect(row_of(in_view, N1)).to_have_attribute("aria-current", "true")

    tab.keyboard.press("s")

    expect_list(in_view, [N1, LINE, C1, A2])
    expect(row_of(in_view, N1)).to_have_attribute("aria-current", "true")
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server)["issues"] == [A_STAR, N3, N1], what="one star for one press")

    tab.keyboard.press("s")

    expect_list(in_view, [C1, N1, A2])
    expect(row_of(in_view, N1)).to_have_attribute("aria-current", "true")
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server)["issues"] == [A_STAR, N3], what="the star taken away by the second press")

    tab.keyboard.press("?")

    shortcuts = pf.dialog(tab, "shortcuts")
    expect(shortcuts).to_be_visible()
    expect(shortcuts.locator(cd("shortcut-section")).first).to_have_attribute("data-page", "home")
    tab.keyboard.press("Escape")
    expect(shortcuts).to_have_count(0)

    tab.keyboard.press("Enter")

    tab.wait_for_url(server.url(f"/issues/{N1}"))


def test_a_row_records_its_lists_label_and_every_item_of_its_set(repo, coduck, note, server, isolated, tab):
    built(isolated, server, repo, coduck, note)

    for scope, name, kind, label, at, of in (
        (lambda: card_list(tab, RELEASE, "issue"), A4, "issues", "Home: Release work, issues", 5, 7),
        (lambda: view_list(tab, "issue", CORE), N1, "issues", "Home: Core issues", 2, 3),
        (lambda: others(tab, "issue"), C2, "issues", "Home: other open issues", 2, 3),
        (lambda: card_list(tab, RELEASE, "review"), R_SIGN, "reviews", "Home: Release work, reviews", 2, 3),
        (lambda: view_list(tab, "review", PAGE), R_PAGE, "reviews", "Home: Page reviews", 2, 2),
        (lambda: others(tab, "review"), R_SEARCH, "reviews", "Home: other open reviews", 2, 2),
    ):
        home(tab, server)
        opened_from(tab, scope(), name, kind)

        expect_way(tab, name, label, at, of)
        expect(way(tab).locator(cd("back"))).to_have_attribute("href", "/")

    home(tab, server)
    opened_from(tab, card_list(tab, RELEASE, "issue"), A4)
    way(tab).locator(cd("walk-next")).click()

    tab.wait_for_url(server.url(f"/issues/{A3}"))
    expect_way(tab, A3, "Home: Release work, issues", 6, 7)


def test_the_way_back_unfolds_its_section_and_shows_more_as_far_as_the_row(server, isolated, tab):
    state = built(isolated, server)
    home(tab, server)
    opened_from(tab, card_list(tab, RELEASE, "issue"), A4)
    tab.go_back()
    tab.wait_for_url(server.url("/"))
    fold(tab, "projects").click()
    expect(section(tab, "projects")).to_have_attribute("aria-expanded", "false")
    tab.go_forward()
    tab.wait_for_url(server.url(f"/issues/{A4}"))
    for name in (A3, A2):
        way(tab).locator(cd("walk-next")).click()
        tab.wait_for_url(server.url(f"/issues/{name}"))
    expect_way(tab, A2, "Home: Release work, issues", 7, 7)

    way(tab).locator(cd("back")).click()

    tab.wait_for_url(server.url("/"))
    expect(section(tab, "projects")).to_have_attribute("aria-expanded", "true")
    on_card = card_list(tab, RELEASE, "issue")
    expect_list(on_card, [*CARD_ISSUES, A3, A2])
    expect(row_of(on_card, A2)).to_have_attribute("aria-current", "true")
    expect(row_of(on_card, A2)).to_be_in_viewport()

    # The label the return carries names a view unpinned meanwhile: the row lands in the first list that holds it.
    home(tab, server)
    opened_from(tab, view_list(tab, "issue", CORE), A2)
    expect_way(tab, A2, "Home: Core issues", 3, 3)
    server.delete(f"/api/pins/views/{CORE.replace(' ', '%20')}").expect_ok()

    way(tab).locator(cd("back")).click()

    tab.wait_for_url(server.url("/"))
    on_card = card_list(tab, RELEASE, "issue")
    expect(row_of(on_card, A2)).to_have_attribute("aria-current", "true")
    expect(row_of(on_card, A2)).to_be_in_viewport()
    expect(on_card).to_have_attribute("data-shown", "7")

    home(tab, server)
    opened_from(tab, others(tab, "issue"), C2)
    state.commit({f"issues/{C2}.md": sf.issue(TITLES[C2], state="complete")})

    way(tab).locator(cd("back")).click()

    tab.wait_for_url(server.url("/"))
    # Core issues is unpinned since, so C1 and N1 stand here too.
    expect_list(others(tab, "issue"), [N3, LINE, C1, N1, N2])
    expect(tab.locator('[data-cd=issue-row][aria-current="true"], [data-cd=review-line][aria-current="true"]')).to_have_count(0)


def test_home_follows_a_change_and_keeps_the_cursor_folds_and_show_more(server, isolated, tab):
    state = built(isolated, server)
    on_card = card_list(tab, RELEASE, "issue")
    home(tab, server)
    fold(tab, "reviews").click()
    on_card.locator(cd("show-more")).click()
    expect_counts(on_card, 7, 1, 7)
    tab.keyboard.press("j")
    expect(row_of(on_card, A_STAR)).to_have_attribute("aria-current", "true")
    tab.evaluate("() => { window.homeBefore = document.querySelector('[data-cd=page-title]'); }")

    state.commit({"issues/19-write-the-changelog.md": sf.issue("Write the changelog", state="todo")})

    expect_list(others(tab, "issue"), [N3, LINE, "19-write-the-changelog", C2, N2])
    expect_counts(on_card, 7, 1, 7)
    expect(section(tab, "reviews")).to_have_attribute("aria-expanded", "false")
    expect(row_of(on_card, A_STAR)).to_have_attribute("aria-current", "true")
    assert tab.evaluate("() => window.homeBefore !== undefined")

    failing = pf.failing(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/issues")
    state.commit({"issues/20-write-the-release-mail.md": sf.issue("Write the release mail", state="todo")})

    expect(pf.toast(tab)).to_contain_text("CoDuck could not read the state repository")
    expect_list(others(tab, "issue"), [N3, LINE, "19-write-the-changelog", C2, N2])
    expect_counts(on_card, 7, 1, 7)
    assert failing.failed


def test_a_narrow_window_stacks_a_cards_lists(server, isolated, tab):
    built(isolated, server)
    issues, reviews = card_list(tab, RELEASE, "issue"), card_list(tab, RELEASE, "review")
    home(tab, server)
    expect_list(issues, CARD_ISSUES)

    wide = rp.box(issues), rp.box(reviews)
    assert wide[1]["x"] >= wide[0]["x"] + wide[0]["width"] - 1 and abs(wide[1]["y"] - wide[0]["y"]) < 40, wide

    tab.set_viewport_size({"width": 1000, "height": 900})

    pf.until(lambda: rp.box(reviews)["y"] >= rp.box(issues)["y"] + rp.box(issues)["height"] - 1, what="the reviews of the card under its issues")
    long_row, short_row = row_of(issues, A5), row_of(issues, A4)
    assert abs(rp.box(long_row)["height"] - rp.box(short_row)["height"]) <= 2
    assert long_row.locator(cd("row-title")).evaluate("(el) => el.scrollWidth > el.clientWidth")


def test_reviews_is_the_list_beside_a_review_of_a_name(repo, coduck, note, server, tab):
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")

    tab.goto(server.url("/reviews"))

    expect(pf.bar(tab, "reviews")).to_be_visible()
    rp.expect_shown(pf.section(tab, pf.REST), [first, second])
    expect(pf.app_bar(tab).locator(cd("app-tab", tab="reviews"))).to_have_attribute("aria-current", "page")

    tab.goto(rp.address(server, first))

    expect(rp.head(tab)).to_have_attribute("data-name", first)
    assert server.get("/reviews").status == 200
    assert server.get("/reviews/").status == 404

    tab.goto(server.url("/"))

    expect(tab.locator(cd("page-title"))).to_have_text("Home")
    expect(pf.bar(tab, "reviews")).to_have_count(0)


def test_the_root_with_a_query_goes_on_to_the_reviews_list(repo, coduck, note, server, tab):
    labelled = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page")
    plain, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")
    loads: list[str] = []
    tab.on("request", lambda request: loads.append(urlsplit(request.url).path) if request.resource_type == "document" else None)

    tab.goto(server.url("/?label=page#top"))

    rp.expect_shown(pf.section(tab, pf.REST), [labelled])
    pf.until(lambda: address(tab) == "/reviews?label=page#top", what="the address of the list with the query and the hash")
    assert loads == ["/"]

    tab.goto(server.url("/?done=all"))

    rp.expect_shown(pf.section(tab, pf.REST), [labelled, plain])
    pf.until(lambda: urlsplit(address(tab)).path == "/reviews", what="the address of the list")
    expect(tab.locator(cd("home-section"))).to_have_count(0)


def test_every_link_to_the_list_names_reviews(repo, coduck, note, server, isolated, tab):
    alone = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page")
    pf.pin_view(server, "reviews", PAGE, "label=page")
    reviews_tab = pf.app_bar(tab).locator(cd("app-tab", tab="reviews"))
    for start in ("/", "/issues"):
        tab.goto(server.url(start))
        expect(reviews_tab).to_have_attribute("href", "/reviews")

    panel = pf.open_feed(tab)

    expect(panel.locator(cd("menu-all"))).to_have_attribute("href", "/reviews")
    expect(pf.feed_view(panel, PAGE).locator("a").first).to_have_attribute("href", "/reviews?label=page")
    pf.feed_view(panel, PAGE).locator("a").first.click()
    tab.wait_for_url(server.url("/reviews?label=page"))
    expect(pf.view_pin(tab, "reviews")).to_have_text("Pinned")
    assert pf.views_of(server) == [{"name": PAGE, "page": "reviews", "query": "label=page"}]

    tab.goto(rp.address(server, alone))

    expect(way(tab).locator(cd("way-note"))).to_have_text("No list was opened in this tab.")
    expect(way(tab).locator(cd("back"))).to_have_text("Reviews")
    expect(way(tab).locator(cd("back"))).to_have_attribute("href", "/reviews")

    # The server answers no page at an address the router has no view for; the page drawn there is the same page.
    tab.route(server.url("/no-such-page"), lambda route: route.fulfill(response=route.fetch(url=server.url("/issues"))))
    tab.goto(server.url("/no-such-page"))

    expect(tab.locator(cd("nothing"))).to_contain_text("Nothing is here")
    expect(tab.locator(cd("nothing")).locator('a[href="/"]')).to_have_text("Home")
