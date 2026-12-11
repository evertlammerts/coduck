"""The top bar where the page tests leave off: a settings menu open when GET /api/feed answers gets its count of
problems then."""

from urllib.parse import urlsplit

from playwright.sync_api import expect

import pagefixtures as pf
from pagefixtures import cd

expect.set_options(timeout=10_000)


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

