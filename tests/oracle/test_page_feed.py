"""The counts of the app bar that GET /api/feed gives, those of the inbox and of the settings, and the count of what is
new for you on the Reviews tab, which took the place of the feed's button."""

from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import pinsfixtures as pinsf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd


def test_the_reviews_tab_counts_what_is_new(repo, coduck, note, server, example_state, tab):
    badge = pf.app_bar(tab).locator(cd("new-count"))
    tab.goto(server.url("/issues"))

    expect(pf.app_bar(tab).locator(cd("menu"))).to_have_count(0)
    expect(badge).to_have_count(0)

    first = rp.opened(coduck, repo.worktree, note)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    other = rp.opened(coduck, second, note, "# Add second\n")
    tab.reload()

    expect(badge).to_have_attribute("data-n", "2")
    expect(badge).to_be_visible()
    expect(badge).to_have_text("2")
    assert badge.evaluate("(el) => !el.querySelector('.nb-words')")

    server.act_ok(first, "direct", "reply", thread="conversation", body="Looking now.")
    for address in ("/inbox", "/projects/1-the-feed", f"/reviews/{other}", "/"):
        tab.goto(server.url(address))

        expect(pf.app_bar(tab).locator(cd("new-count"))).to_have_attribute("data-n", "1")
        expect(tab.locator(cd("new-count"))).to_have_count(1)


TYPO = '{"format": 1, "projects": ["1-the-feed",]}'


def test_an_unreadable_pins_file_leaves_the_counts(server, isolated, example_state, tab):
    pinsf.written_in(isolated, TYPO)
    bar = pf.app_bar(tab)
    tab.goto(server.url("/issues"))

    expect(bar.locator(cd("inbox-count"))).to_have_attribute("data-n", "8")
    expect(bar.locator(cd("settings-count"))).to_have_attribute("data-n", "1")
    assert pinsf.text(sf.state_path(isolated)) == TYPO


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
