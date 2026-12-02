"""Names in addresses: an id or words alone open the one thing they fit under its full name, an id or words that fit
several list each, and a name of nothing says so in the server's words with a hint at the name it may mean."""

import json
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

BY_ID = [
    ("/issues/14", "/issues/14-keep-the-pins-in-a-file", "issue"),
    ("/projects/1", "/projects/1-the-feed", "project"),
    ("/products/3", "/products/3-duckling", "product"),
    ("/issues/i1", "/issues/i1-no-state", "issue"),
]
BY_WORDS = [
    ("/issues/keep-the-pins-in-a-file", "/issues/14-keep-the-pins-in-a-file", "issue"),
    ("/projects/the-feed", "/projects/1-the-feed", "project"),
    ("/products/duckling", "/products/3-duckling", "product"),
]


def path_and_query(url: str) -> str:
    parts = urlsplit(url)
    return parts.path + (f"?{parts.query}" if parts.query else "")


@pytest.mark.parametrize(("given", "full", "kind"), BY_ID)
def test_an_id_alone_opens_under_the_full_name(given, full, kind, server, example_state, tab):
    tab.goto(server.url(given))

    expect(tab.locator(cd("head", kind=kind, name=full.rsplit("/", 1)[1]))).to_be_visible()
    pf.until(lambda: path_and_query(tab.url) == full, what=f"the address becoming {full}")
    tab.go_back()
    assert path_and_query(tab.url) != given


def test_an_id_alone_keeps_the_rest_of_the_address(server, example_state, tab):
    tab.goto(server.url("/projects/1?tab=brief"))

    expect(tab.locator(cd("project-tab", tab="brief"))).to_have_attribute("aria-selected", "true")
    pf.until(lambda: path_and_query(tab.url) == "/projects/1-the-feed?tab=brief", what="the address keeping its tab")


@pytest.mark.parametrize(("given", "full", "kind"), BY_WORDS)
def test_words_alone_open_the_thing(given, full, kind, server, example_state, tab):
    tab.goto(server.url(given))

    expect(tab.locator(cd("head", kind=kind, name=full.rsplit("/", 1)[1]))).to_be_visible()
    pf.until(lambda: path_and_query(tab.url) == full, what=f"the address becoming {full}")


def test_an_id_of_two_lists_both(server, example_state, tab):
    example_state.commit({"issues/14-another-fourteen.md": sf.issue("Another fourteen")})
    notice = tab.locator(cd("name-notice"))
    choices = notice.locator(cd("name-choice"))

    tab.goto(server.url("/issues/14"))

    expect(notice).to_contain_text("issue 14 is the id of 14-another-fourteen and 14-keep-the-pins-in-a-file; name the issue in full")
    pf.expect_names(choices, ["14-another-fourteen", "14-keep-the-pins-in-a-file"])
    expect(choices.first).to_have_attribute("href", "/issues/14-another-fourteen")
    expect(choices.last).to_have_attribute("href", "/issues/14-keep-the-pins-in-a-file")
    expect(notice).to_contain_text("Keep the pins in a file of the state folder")
    expect(notice).to_contain_text("Another fourteen")
    assert path_and_query(tab.url) == "/issues/14"
    expect(tab.locator(cd("head"))).to_have_count(0)

    tab.goto(server.url("/products/coduck"))

    expect(notice).to_contain_text("coduck is the words of 1-coduck and 2-coduck; name the product in full")
    pf.expect_names(choices, ["1-coduck", "2-coduck"])
    expect(choices.first).to_have_attribute("href", "/products/1-coduck")

    choices.last.click()

    tab.wait_for_url(server.url("/products/2-coduck"))
    expect(tab.locator(cd("head", kind="product", name="2-coduck"))).to_be_visible()


@pytest.mark.parametrize(
    ("given", "heading", "words", "hint"),
    [
        ("/issues/nothing-here", "No such issue", "there is no issue nothing-here", None),
        ("/issues/14-wrong-words", "No such issue", "there is no issue 14-wrong-words", "14-keep-the-pins-in-a-file"),
        ("/projects/99", "No such project", "there is no project 99", None),
        ("/products/9-gone", "No such product", "there is no product 9-gone", None),
    ],
)
def test_a_name_of_nothing_says_so_with_the_hint(given, heading, words, hint, server, example_state, tab):
    shown = tab.locator(cd("not-found"))

    tab.goto(server.url(given))

    expect(shown).to_contain_text(heading)
    expect(shown).to_contain_text(words)
    if hint is None:
        expect(shown.locator(cd("name-choice"))).to_have_count(0)
    else:
        expect(shown).to_contain_text(f"It may mean {hint}")
        expect(shown.locator(cd("name-choice", name=hint))).to_have_attribute("href", f"/issues/{hint}")
    assert path_and_query(tab.url) == given
    expect(tab.locator(cd("head"))).to_have_count(0)


@pytest.mark.parametrize("given", ["/issues/14", "/issues/14-keep-the-pins-in-a-file"])
def test_a_lookup_that_fails_says_the_read_failed_and_tries_again(given, server, example_state, tab):
    failed = pf.fail(tab, lambda method, url: "/api/names/issues/" in url, status=503, error="a git call failed")
    notice = tab.locator(cd("read-failed"))

    tab.goto(server.url(given))

    expect(notice).to_be_visible()
    expect(notice).to_contain_text("a git call failed")
    expect(tab.locator(cd("not-found"))).to_have_count(0)
    expect(tab.locator("#app")).not_to_contain_text("No such issue")
    assert len(failed) == 1

    notice.locator(cd("read-retry")).click()

    expect(tab.locator(cd("head", kind="issue", name="14-keep-the-pins-in-a-file"))).to_be_visible()
    expect(notice).to_have_count(0)
    pf.until(lambda: path_and_query(tab.url) == "/issues/14-keep-the-pins-in-a-file", what="the address naming the issue in full")


def test_a_lookup_in_a_state_repository_of_another_format_says_the_read_failed(server, example_state, tab):
    notice = tab.locator(cd("read-failed"))
    example_state.commit({"format": "2\n"})

    tab.goto(server.url("/issues/14"))

    expect(notice).to_be_visible()
    expect(notice.locator(cd("read-retry"))).to_be_visible()
    expect(tab.locator(cd("not-found"))).to_have_count(0)
    expect(tab.locator("#app")).not_to_contain_text("No such issue")

    example_state.commit({"format": "1\n"})

    expect(tab.locator(cd("head", kind="issue", name="14-keep-the-pins-in-a-file"))).to_be_visible()
    expect(notice).to_have_count(0)


@pytest.mark.parametrize(("hint", "shown"), [("16-a-lock-for-the-pins-file", "16-a-lock-for-the-pins-file"), (None, None)])
def test_a_name_of_nothing_shows_the_hint_the_server_sends(hint, shown, server, example_state, tab):
    given = "14-wrong-words"
    body = {"error": f"there is no issue {given}"} | ({} if hint is None else {"hint": hint})
    tab.route(f"**/api/names/issues/{given}", lambda route: route.fulfill(status=404, content_type="application/json", body=json.dumps(body)))
    found = tab.locator(cd("not-found"))

    tab.goto(server.url(f"/issues/{given}"))

    expect(found).to_contain_text(f"there is no issue {given}")
    if shown is None:
        expect(found.locator(cd("name-choice"))).to_have_count(0)
        expect(found).not_to_contain_text("It may mean")
    else:
        expect(found).to_contain_text(f"It may mean {shown}")
        expect(found.locator(cd("name-choice"))).to_have_count(1)
        expect(found.locator(cd("name-choice", name=shown))).to_have_attribute("href", f"/issues/{shown}")
