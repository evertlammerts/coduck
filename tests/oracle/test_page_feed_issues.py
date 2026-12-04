"""Rules 169 to 172 in the page: the feed's last part is Latest issues, in the place of the newest of the inbox, whose
count stays on its icon in the bar. It holds the ten open issues outside the inbox with the newest latest activity,
newest first, grouped as the feed groups reviews: two or more of one first project under the project's name, two or
more in no project and of one product under the product's title, each group where its first issue stands. A row is a
link to its issue that says how many of its threads wait on the reviewer, its state, title, id and the age of its
latest activity, and the issue a page shows is marked as the page's; a comment lifts its issue in the open feed.
Driven through the data-cd hooks."""

import time
from collections.abc import Mapping, Sequence
from urllib.parse import urlsplit

from playwright.sync_api import Locator, expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

P1 = "1-coduck"
P2 = "2-coduck"
DUCKLING = "3-duckling"
PRODUCTS = {
    f"products/{P1}.md": sf.product("CoDuck", labels=["core", "page"]),
    f"products/{P2}.md": sf.product("CoDuck's server", labels=["server"]),
    f"products/{DUCKLING}.md": sf.product("Duckling"),
}
FEED_TITLE = "New for you: your pinned projects, the reviews that need you, and the latest issues"
OPEN_STATES = ("proposed", "todo", "in progress", "paused")
GROUPS = "[data-cd=feed-issue-group]"
ROWS = "[data-cd=feed-issue]"
# The groups and the loose rows of Latest issues in their order: a group as what it is of, a project by its name or a
# product as "product NAME", with the issues of its rows; a loose row as its issue.
LAYOUT = """(found, [groups, rows]) => found
  .filter((el) => el.matches(groups) || !el.closest(groups))
  .map((el) => (el.matches(groups)
    ? [el.dataset.project != null ? el.dataset.project : `product ${el.dataset.product}`, [...el.querySelectorAll(rows)].map((row) => row.dataset.name)]
    : el.dataset.name))"""
# The words of a group outside its rows: its heading.
HEADING = "(group) => { const copy = group.cloneNode(true); copy.querySelectorAll('[data-cd=feed-issue]').forEach((row) => row.remove()); return copy.textContent.trim(); }"


def seeded(isolated, issues: Sequence[tuple[str, str]], files: Mapping[str, str] | None = None, start: int = pf.START) -> pf.State:
    """The products and the files given in one commit, then each issue, a name and its file, in a commit of its own an
    hour after the one before, in their order."""
    commits = [pf.Commit(PRODUCTS | dict(files or {}), message="Bring in the products\n")]
    commits += [pf.Commit({f"issues/{name}.md": text}, message=f"Write issue {name}\n") for name, text in issues]
    return pf.State(sf.state_path(isolated), pf.seed_history(isolated, commits, start))


def latest(panel: Locator) -> Locator:
    return panel.locator(cd("feed-issues"))


def feed_rows(panel: Locator) -> Locator:
    return latest(panel).locator(cd("feed-issue"))


def expect_layout(scope: Locator, expected: list) -> None:
    """Waits until Latest issues shows exactly these groups and loose rows, in this order."""
    found: list = []
    deadline = time.monotonic() + 10
    while (found := scope.locator(f"{ROWS}, {GROUPS}").evaluate_all(LAYOUT, [GROUPS, ROWS])) != expected:
        if time.monotonic() > deadline:
            raise AssertionError(f"the layout is {found}, not {expected}")
        time.sleep(0.1)


# Twelve open issues outside the inbox, the third on a board, written oldest first; then two in the inbox, one in the
# inbox and on a board, one CoDuck cannot read and two closed, all newer than the open ones.
TASKS = [(f"{k}-task-{k}-of-the-feed", sf.issue(f"Task {k} of the feed", state=OPEN_STATES[k % 4])) for k in range(1, 13)]
BOARDED_INBOX = "15-planned-and-in-the-inbox"
NOT_OPEN = [
    ("13-a-report-in-the-inbox", sf.issue("A report in the inbox")),
    ("14-another-report-in-the-inbox", sf.issue("Another report in the inbox", product=P2)),
    (BOARDED_INBOX, sf.issue("Planned and in the inbox")),
    ("16-an-issue-without-a-state", sf.issue("An issue without a state", state=None)),
    ("17-done-already", sf.issue("Done already", state="complete")),
    ("18-not-wanted", sf.issue("Not wanted", state="cancelled")),
]
TASK_BOARD = {"projects/1-the-feed.md": sf.project("The feed", issues=[BOARDED_INBOX, TASKS[2][0]])}


def test_latest_issues_stand_in_the_place_of_the_inbox(server, isolated, tab):
    state = seeded(isolated, [*TASKS, *NOT_OPEN], TASK_BOARD)
    newest = [name for name, _ in reversed(TASKS)]
    tab.goto(server.url("/projects"))
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "3")
    expect(pf.app_bar(tab).locator(cd("menu"))).to_have_attribute("title", FEED_TITLE)

    panel = pf.open_feed(tab)

    parts = panel.locator(f"{cd('feed-pins')}, {cd('feed-views')}, {cd('feed-reviews')}, {cd('feed-issues')}, {cd('feed-inbox')}")
    assert parts.evaluate_all("(found) => found.map((el) => el.dataset.cd)") == ["feed-pins", "feed-reviews", "feed-issues"]
    expect(panel.locator(cd("feed-inbox-all"))).to_have_count(0)
    part = latest(panel)
    expect(part).to_have_attribute("data-n", "12")
    expect(part).to_contain_text("Latest issues")
    expect(part).to_contain_text("open, not in the inbox")
    pf.expect_names(feed_rows(panel), newest[:10])
    expect(part.locator(cd("feed-issue", name=newest[0]))).to_have_attribute("href", f"/issues/{newest[0]}")
    expect(part.locator(cd("feed-issue", name=newest[0]))).to_contain_text("Task 12 of the feed")
    expect(part.locator(cd("feed-issue", name=TASKS[2][0]))).to_have_attribute("data-state", OPEN_STATES[3])
    every = part.locator(cd("feed-issues-all"))
    expect(every).to_have_text("All issues, 12 open")
    expect(every).to_have_attribute("href", "/issues")

    state.commit({f"issues/{name}.md": text.replace(f"state: {OPEN_STATES[k % 4]}\n", "state: complete\n") for k, (name, text) in enumerate(TASKS, start=1)})
    tab.reload()
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "3")
    panel = pf.open_feed(tab)

    part = latest(panel)
    expect(part).to_have_attribute("data-n", "0")
    expect(part.locator(cd("empty"))).to_have_text("No open issue outside the inbox.")
    expect(feed_rows(panel)).to_have_count(0)
    expect(part.locator(cd("feed-issues-all"))).to_have_text("All issues, 0 open")
    expect(part.locator(cd("feed-issues-all"))).to_have_attribute("href", "/issues")


RELEASE = "1-release-work"
DOCS = "2-docs-work"
A1, A2, C1 = "22-draw-the-board-rows", "19-fold-the-board-rows", "16-count-the-board-rows"
N1, N2 = "21-keep-the-cursor-after-a-reload", "17-say-why-a-write-failed"
S1 = "20-answer-the-feed-in-one-read"
B1, B2 = "18-write-the-guide-of-the-board", "12-write-the-guide-of-the-inbox"
G1, G2 = "15-an-issue-of-a-product-gone", "14-another-issue-of-a-product-gone"
D1 = "13-a-readme-for-duckling"
# Written oldest first: the eleventh newest, B2, of DOCS, falls outside the ten, so B1 stands alone; C1 is on both
# boards and stands under the first by the order of names; A2 is on RELEASE through A1, its parent.
GROUPED = [
    (B2, sf.issue("Write the guide of the inbox", state="todo")),
    (D1, sf.issue("A readme for Duckling", product=DUCKLING, state="todo")),
    (G2, sf.issue("Another issue of a product that is gone", product="9-gone", state="todo")),
    (G1, sf.issue("An issue of a product that is gone", product="9-gone", state="paused")),
    (C1, sf.issue("Count the board rows", state="in progress")),
    (N2, sf.issue("Say why a write failed", state="todo")),
    (B1, sf.issue("Write the guide of the board", state="proposed")),
    (A2, sf.issue("Fold the board rows", state="todo")),
    (S1, sf.issue("Answer the feed in one read", product=P2, state="todo")),
    (N1, sf.issue("Keep the cursor after a reload", state="in progress")),
    (A1, sf.issue("Draw the board rows", state="todo", children=[A2])),
]
BOARDS = {
    f"projects/{RELEASE}.md": sf.project("Release work", issues=[A1, C1]),
    f"projects/{DOCS}.md": sf.project("Docs work", issues=[B1, B2, C1]),
}


def test_latest_issues_group_as_the_reviews_do(server, isolated, tab):
    state = seeded(isolated, GROUPED, BOARDS)
    tab.goto(server.url("/projects"))

    panel = pf.open_feed(tab)

    part = latest(panel)
    expect_layout(part, [[RELEASE, [A1, A2, C1]], [f"product {P1}", [N1, N2]], S1, B1, G1, G2, D1])
    release = part.locator(f'{GROUPS}[data-project="{RELEASE}"]')
    assert release.evaluate(HEADING) == RELEASE
    by_product = part.locator(f'{GROUPS}[data-product="{P1}"]')
    assert by_product.evaluate(HEADING) == "CoDuck"
    assert by_product.evaluate("(el) => !el.hasAttribute('data-project')")
    expect(part).to_have_attribute("data-n", "11")
    tab.evaluate("() => { window.feedBefore = document.querySelector('[data-cd=menu-panel]'); }")

    state.commit({f"projects/{DOCS}.md": sf.project("Docs work", issues=[B1, B2, C1, S1])})

    expect_layout(part, [[RELEASE, [A1, A2, C1]], [f"product {P1}", [N1, N2]], [DOCS, [S1, B1]], G1, G2, D1])
    assert part.locator(f'{GROUPS}[data-project="{DOCS}"]').evaluate(HEADING) == DOCS
    assert tab.evaluate("() => document.querySelector('[data-cd=menu-panel]') === window.feedBefore")


WAITS, QUIET, TALKED = "31-the-toast-hides-the-undo", "32-names-in-addresses-ignore-case", "33-a-dark-theme"


def test_a_row_shows_what_waits_its_state_id_and_age(coduck, server, isolated, tab, note, tmp_path):
    # The newest commit three hours and a half before now, so that its age reads 3h for half an hour.
    start = int(time.time()) - 6 * pf.HOUR - 1800
    seeded(
        isolated,
        [
            (TALKED, sf.issue("A dark theme", state="paused")),
            (WAITS, sf.issue("The toast hides the undo button", state="todo")),
            (QUIET, sf.issue("Names in addresses ignore case", state="in progress")),
        ],
        start=start,
    )
    coduck.ok(tmp_path, "issues", "comment", WAITS, note("The undo button sits under the toast."))
    coduck.ok(tmp_path, "issues", "comment", WAITS, note("It shows on a narrow window only."))
    server.new_comment("issues", TALKED, "Which colours does it need?")
    assert server.get("/api/comments").json["issues"][WAITS]["waiting"] == 2
    tab.goto(server.url("/projects"))

    panel = pf.open_feed(tab)

    waits = latest(panel).locator(cd("feed-issue", name=WAITS))
    expect(waits).to_have_attribute("href", f"/issues/{WAITS}")
    expect(waits).to_have_attribute("data-state", "todo")
    expect(waits.locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
    expect(waits.locator(cd("waiting-mark"))).to_have_text("2 waiting")
    expect(waits).to_contain_text("The toast hides the undo button")
    # The comments moved its latest activity from its file's commit, four hours and a half ago.
    expect(waits).to_contain_text("31, ")
    expect(waits).not_to_contain_text("31, 4h")
    quiet = latest(panel).locator(cd("feed-issue", name=QUIET))
    expect(quiet).to_have_attribute("data-state", "in progress")
    expect(quiet).to_contain_text("Names in addresses ignore case")
    expect(quiet).to_contain_text("32, 3h")
    expect(quiet.locator(cd("waiting-mark"))).to_have_count(0)
    talked = latest(panel).locator(cd("feed-issue", name=TALKED))
    expect(talked).to_have_attribute("data-state", "paused")
    expect(talked.locator(cd("waiting-mark"))).to_have_count(0)

    failed = pf.failing(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/comments")
    tab.reload()
    panel = pf.open_feed(tab)

    for name in (TALKED, WAITS, QUIET):
        expect(latest(panel).locator(cd("feed-issue", name=name))).to_be_visible()
    expect(latest(panel).locator(cd("waiting-mark"))).to_have_count(0)
    assert failed.failed


SHOWN, OTHER, INBOXED = "41-keep-the-feed-scrolled", "42-close-the-feed-on-escape", "43-a-report-of-a-lost-reply"


def test_the_feed_marks_the_issue_the_page_shows(server, isolated, tab):
    seeded(
        isolated,
        [
            (SHOWN, sf.issue("Keep the feed scrolled", state="todo")),
            (OTHER, sf.issue("Close the feed on Escape", state="todo")),
            (INBOXED, sf.issue("A report of a lost reply")),
        ],
    )
    marked = '[data-cd=feed-issue][aria-current="page"]'
    tab.goto(server.url(f"/issues/{SHOWN}"))
    expect(tab.locator(cd("head", kind="issue", name=SHOWN))).to_be_visible()

    panel = pf.open_feed(tab)

    pf.expect_names(feed_rows(panel), [OTHER, SHOWN])
    expect(latest(panel).locator(cd("feed-issue", name=SHOWN))).to_have_attribute("aria-current", "page")
    expect(latest(panel).locator(marked)).to_have_count(1)

    for address in (f"/issues/{INBOXED}", "/issues"):
        tab.goto(server.url(address))
        panel = pf.open_feed(tab)

        pf.expect_names(feed_rows(panel), [OTHER, SHOWN])
        expect(latest(panel).locator(marked)).to_have_count(0)


LIFTED, FIRST, SECOND, CLOSED = "51-the-cog-counts-twice", "54-show-the-names-of-reviews", "53-split-the-search-route", "52-the-old-badge"


def test_a_comment_lifts_an_issue_in_the_open_feed_without_a_reload(coduck, server, isolated, tab, note, tmp_path):
    seeded(
        isolated,
        [
            (LIFTED, sf.issue("The cog counts a problem twice", state="todo")),
            (CLOSED, sf.issue("The old badge", state="complete")),
            (SECOND, sf.issue("Split the search route by kind", state="proposed")),
            (FIRST, sf.issue("Show the names of reviews", state="in progress")),
        ],
    )
    tab.goto(server.url("/projects"))
    panel = pf.open_feed(tab)
    pf.expect_names(feed_rows(panel), [FIRST, SECOND, LIFTED])
    tab.evaluate("() => { window.feedBefore = document.querySelector('[data-cd=menu-panel]'); }")

    coduck.ok(tmp_path, "issues", "comment", CLOSED, note("The badge came back on the old page."))
    coduck.ok(tmp_path, "issues", "comment", LIFTED, note("The cog counts the remote twice as well."))

    pf.expect_names(feed_rows(panel), [LIFTED, FIRST, SECOND])
    expect(latest(panel).locator(cd("feed-issue", name=LIFTED)).locator(cd("waiting-mark"))).to_have_attribute("data-n", "1")
    expect(latest(panel)).to_have_attribute("data-n", "3")
    assert tab.evaluate("() => document.querySelector('[data-cd=menu-panel]') === window.feedBefore")
