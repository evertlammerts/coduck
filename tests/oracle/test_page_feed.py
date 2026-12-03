"""The feed behind the three lines at the left of the app bar: the pinned projects as tiles, then the open and the
ready reviews as today's menu shows them, then the newest of the inbox, and the count of what is new on its button."""

import json
from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

PINNED = ["2-pins-on-the-box", "1-the-feed"]


def open_feed(tab, server, address: str = "/issues"):
    tab.goto(server.url(address))
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "8")
    pf.app_bar(tab).locator(cd("menu")).click()
    panel = tab.locator(cd("menu-panel"))
    expect(panel).to_be_visible()
    return panel


def test_the_feed_holds_pins_then_open_and_ready_then_the_inbox(repo, coduck, note, server, isolated, example_state, tab):
    unreviewed = rp.opened(coduck, repo.worktree, note)
    ready = g.branch_worktree(repo, "ready", {"ready.txt": "ready\n"}, "Add ready")
    readied = rp.opened(coduck, ready, note, "# Add ready\n")
    server.post_all(readied, "approve").expect_ok()
    coduck.ok(ready, "ready")
    for name in PINNED:
        server.put(f"/api/pins/{name}", {}).expect_ok()
    (isolated.state / "coduck" / "pins.json").write_text(json.dumps({"format": 1, "projects": [*PINNED, "77-gone", "6-no-state"]}))

    panel = open_feed(tab, server)

    expect(panel.locator(cd("feed-inbox"))).to_have_attribute("data-n", "8")
    expect(panel.locator(cd("menu-group"))).to_have_count(2)
    sections = panel.locator(f"{cd('feed-pins')}, {cd('feed-reviews')}, {cd('feed-inbox')}")
    assert sections.evaluate_all("(found) => found.map((el) => el.dataset.cd)") == ["feed-pins", "feed-reviews", "feed-inbox"]
    pins = panel.locator(cd("feed-pins"))
    expect(pins).to_contain_text("Pinned projects")
    expect(pins).to_have_attribute("data-n", "2")
    pf.expect_names(pins.locator(cd("feed-pin")), PINNED)
    first = pins.locator(cd("feed-pin", name="2-pins-on-the-box"))
    expect(first).to_have_attribute("href", "/projects/2-pins-on-the-box")
    expect(first).to_contain_text("Pins on the box")
    expect(first).to_contain_text("CoDuck")
    reviews = panel.locator(cd("feed-reviews"))
    assert reviews.locator(cd("menu-group")).evaluate_all("(found) => found.map((el) => el.dataset.group)") == ["open", "ready"]
    expect(reviews.locator(cd("menu-group", group="open")).locator(cd("menu-row"))).to_have_count(1)
    expect(reviews.locator(cd("menu-group", group="open")).locator(cd("menu-row", review=unreviewed))).to_have_count(1)
    expect(reviews.locator(cd("menu-group", group="ready")).locator(cd("menu-row", review=readied))).to_have_count(1)
    expect(reviews.locator(cd("menu-all"))).to_be_visible()
    inbox = panel.locator(cd("feed-inbox"))
    expect(inbox).to_contain_text("Newest in the inbox")
    expect(inbox).to_have_attribute("data-n", "8")
    expect(inbox.locator(cd("feed-issue"))).to_have_count(5)
    expect(inbox.locator(cd("feed-inbox-all"))).to_have_text("Open the inbox, 8 issues")
    expect(inbox.locator(cd("feed-inbox-all"))).to_have_attribute("href", "/inbox")


def test_the_feed_says_when_nothing_is_pinned_open_ready_or_in_the_inbox(server, example_state, tab):
    example_state.commit({f"issues/{issue.name}.md": issue.file.replace("state: inbox\n", "state: todo\n") for issue in pf.ISSUES if issue.name in pf.INBOX})
    tab.goto(server.url("/projects"))
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "0")

    pf.app_bar(tab).locator(cd("menu")).click()
    panel = tab.locator(cd("menu-panel"))

    expect(panel.locator(cd("feed-pins")).locator(cd("empty"))).to_have_text("No project is pinned. Pin one in Projects or on its page.")
    expect(panel.locator(cd("feed-pins"))).to_have_attribute("data-n", "0")
    expect(panel.locator(cd("menu-group", group="open")).locator(cd("menu-empty"))).to_have_text("No review is open.")
    expect(panel.locator(cd("menu-group", group="ready")).locator(cd("menu-empty"))).to_have_text("No review is ready.")
    expect(panel.locator(cd("feed-inbox")).locator(cd("empty"))).to_have_text("Nothing waits for triage.")
    expect(panel.locator(cd("feed-inbox-all"))).to_have_text("Open the inbox, 0 issues")


def test_the_feed_shows_at_most_five_inbox_issues_newest_first(server, example_state, tab):
    panel = open_feed(tab, server, "/projects")
    rows = panel.locator(cd("feed-inbox")).locator(cd("feed-issue"))

    pf.expect_names(rows, pf.INBOX_NEWEST[:5])
    newest = rows.first
    expect(newest).to_have_attribute("href", "/issues/8-names-in-addresses-ignore-case")
    expect(newest).to_contain_text("Names in addresses ignore case")
    expect(newest).to_contain_text("CoDuck's server")
    expect(rows.nth(2)).to_contain_text("An issue of a product that is gone")
    expect(rows.nth(2)).to_contain_text("no product")

    server.put("/api/issues/8-names-in-addresses-ignore-case/state", {"value": "todo"}).expect_ok()
    tab.reload()
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "7")
    pf.app_bar(tab).locator(cd("menu")).click()

    pf.expect_names(tab.locator(cd("menu-panel")).locator(cd("feed-issue")), pf.INBOX_NEWEST[1:6])
    expect(tab.locator(cd("feed-inbox-all"))).to_have_text("Open the inbox, 7 issues")


def test_a_pinned_tile_opens_its_project(server, example_state, tab):
    server.put("/api/pins/3-the-search", {}).expect_ok()
    panel = open_feed(tab, server)

    panel.locator(cd("feed-pin", name="3-the-search")).click()

    tab.wait_for_url(server.url("/projects/3-the-search"))
    expect(tab.locator(cd("head", kind="project", name="3-the-search"))).to_be_visible()


def test_the_feed_button_counts_what_is_new(repo, coduck, note, server, example_state, tab):
    button = pf.app_bar(tab).locator(cd("menu"))
    badge = button.locator(cd("new-badge"))
    tab.goto(server.url("/issues"))

    expect(button).to_have_attribute("aria-label", "New for you")
    expect(badge).to_have_attribute("data-count", "0")
    expect(badge).to_be_hidden()

    first = rp.opened(coduck, repo.worktree, note)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    other = rp.opened(coduck, second, note, "# Add second\n")
    tab.reload()

    expect(badge).to_have_attribute("data-count", "2")
    expect(badge).to_be_visible()
    expect(badge).to_have_text("2")
    assert badge.evaluate("(el) => !el.querySelector('.nb-words')")

    server.act_ok(first, "direct", "reply", thread="conversation", body="Looking now.")
    for address in ("/inbox", "/projects/1-the-feed", f"/reviews/{other}", "/"):
        tab.goto(server.url(address))

        expect(pf.app_bar(tab).locator(cd("menu")).locator(cd("new-badge"))).to_have_attribute("data-count", "1")
        expect(tab.locator(cd("new-badge"))).to_have_count(1)


TYPO = '{"format": 1, "projects": ["1-the-feed",]}'


def test_an_unreadable_pins_file_shows_its_refusal_and_leaves_the_counts(server, isolated, example_state, tab):
    path = isolated.state / "coduck" / "pins.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TYPO)
    bar = pf.app_bar(tab)
    tab.goto(server.url("/issues"))

    expect(bar.locator(cd("inbox-count"))).to_have_attribute("data-n", "8")
    expect(bar.locator(cd("settings-count"))).to_have_attribute("data-n", "1")

    bar.locator(cd("menu")).click()
    panel = tab.locator(cd("menu-panel"))
    pins = panel.locator(cd("feed-pins"))

    expect(pins.locator(cd("pins-problem"))).to_have_text(f"the pins file {path} holds what this version cannot read; move it away")
    expect(pins.locator(cd("feed-pin"))).to_have_count(0)
    expect(panel.locator(cd("feed-inbox")).locator(cd("feed-issue"))).to_have_count(5)
    expect(panel.locator(cd("feed-inbox"))).to_have_attribute("data-n", "8")
    expect(panel).not_to_contain_text("Loading")
    assert path.read_text() == TYPO


def test_a_failed_feed_says_what_failed_in_place_of_loading(server, example_state, tab):
    failed = pf.fail(tab, lambda method, url: method == "GET" and url.endswith("/api/feed"), count=1000, status=500, error="a git call failed")
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()

    pf.app_bar(tab).locator(cd("menu")).click()
    panel = tab.locator(cd("menu-panel"))

    expect(panel.locator(cd("read-failed"))).to_be_visible()
    expect(panel.locator(cd("read-failed"))).to_contain_text("a git call failed")
    expect(panel).not_to_contain_text("Loading")
    assert failed


def test_an_older_answer_of_the_feed_never_replaces_a_newer_one(server, example_state, tab):
    count = pf.app_bar(tab).locator(cd("inbox-count"))
    tab.goto(server.url("/projects"))
    expect(count).to_have_attribute("data-n", "8")
    first = pf.late(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/feed", count=1)

    example_state.commit({"issues/40-reported-first.md": sf.issue("Reported first")})
    pf.until(lambda: tab.evaluate("true") and len(first.held) == 1, timeout=15, what="the feed answered after the first report")
    assert first.held[0][1].json()["inbox"] == 9
    example_state.commit({"issues/41-reported-second.md": sf.issue("Reported second")})

    expect(count).to_have_attribute("data-n", "10")

    first.deliver()
    tab.wait_for_timeout(1000)

    expect(count).to_have_attribute("data-n", "10")
    expect(count).to_have_text("10")
