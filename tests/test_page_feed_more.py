"""The top bar of 1.2.0 where the page tests leave off: the counts of the inbox and of the problems show once the feed
answered, whatever the summary of the comments and the pinned views read beside it do, and a settings menu open
when the feed answers gets its count of problems then."""

from urllib.parse import urlsplit

from playwright.sync_api import expect

import pagefixtures as pf
from pagefixtures import cd

expect.set_options(timeout=10_000)


def test_the_counts_of_the_bar_wait_for_the_feed_alone(server, example_state, tab):
    summary = pf.hold(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/comments", count=20)
    bar = pf.app_bar(tab)

    tab.goto(server.url("/projects"))

    expect(bar.locator(cd("inbox-count"))).to_have_attribute("data-n", str(len(pf.INBOX)))
    bar.locator(cd("settings")).click()
    expect(tab.locator(cd("settings-item", item="problems"))).to_contain_text("4")
    assert summary.seen >= 1
    summary.release()


def test_a_settings_menu_open_when_the_feed_answers_gets_its_count(server, example_state, tab):
    first = pf.hold(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/feed")
    problems = tab.locator(cd("settings-item", item="problems"))
    tab.goto(server.url("/projects"))
    pf.until(lambda: tab.evaluate("true") and first.seen >= 1, what="the first read of the feed held")

    pf.app_bar(tab).locator(cd("settings")).click()

    expect(problems).to_be_visible()
    expect(problems).not_to_contain_text("4")
    first.release()
    expect(problems).to_contain_text("4")


def test_the_counts_of_the_bar_wait_for_no_read_of_the_pinned_views(server, example_state, tab):
    pf.pin_view(server, "issues", "Core issues", "label=core")
    held = pf.hold(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/pins/views", count=20)
    bar = pf.app_bar(tab)

    tab.goto(server.url("/projects"))

    expect(bar.locator(cd("inbox-count"))).to_have_attribute("data-n", str(len(pf.INBOX)))
    bar.locator(cd("settings")).click()
    expect(tab.locator(cd("settings-item", item="problems"))).to_contain_text("4")
    assert held.seen >= 1
    held.release()
    pf.feed_view(pf.open_feed(tab), "Core issues").wait_for()
