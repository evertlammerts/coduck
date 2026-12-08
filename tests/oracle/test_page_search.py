"""The search field of the app bar: issues, projects and products found by the words of their title and name through
the server, the reviews the page holds by theirs, open issues first, the arrows, Enter and Escape, and the words when
nothing matches."""

import time
from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

KINDS = "(found) => found.map((el) => el.dataset.kind)"


def searched(tab, server, words: str):
    tab.goto(server.url("/projects"))
    field = pf.app_bar(tab).locator(cd("search"))
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "8")
    field.fill(words)
    pop = pf.app_bar(tab).locator(cd("search-pop"))
    expect(pop).to_be_visible()
    return field, pop


def test_search_finds_every_kind(repo, coduck, note, server, example_state, tab):
    first = rp.opened(coduck, repo.worktree, note)
    guide = g.branch_worktree(repo, "guide", {"guide.txt": "guide\n"}, "Add guide")
    pins = rp.opened(coduck, guide, note, "# Keep the pins guide\n")

    _, pop = searched(tab, server, "pins")
    results = pop.locator(cd("search-result"))

    pf.expect_names(results, ["16-a-lock-for-the-pins-file", "14-keep-the-pins-in-a-file", "36-drag-the-pins", "2-pins-on-the-box", pins])
    assert results.evaluate_all(KINDS) == ["issue", "issue", "issue", "project", "review"]
    issue = results.first
    expect(issue).to_have_attribute("href", "/issues/16-a-lock-for-the-pins-file")
    expect(issue).to_contain_text("Issue")
    expect(issue).to_contain_text("A lock for the pins file")
    expect(issue).to_contain_text("16")
    expect(issue.locator(cd("issue-state"))).to_have_attribute("data-state", "in progress")
    project = pop.locator(cd("search-result", kind="project"))
    expect(project).to_have_attribute("href", "/projects/2-pins-on-the-box")
    expect(project).to_contain_text("Project")
    expect(project).to_contain_text("Pins on the box")
    review = pop.locator(cd("search-result", kind="review"))
    expect(review).to_have_attribute("href", f"/reviews/{pins}")
    expect(review.locator(cd("num"))).to_have_text("guide")
    expect(review).to_contain_text("Review")
    expect(review).to_contain_text("Keep the pins guide")

    pf.app_bar(tab).locator(cd("search")).fill("coduck's")

    pf.expect_names(pop.locator(cd("search-result")), ["2-coduck"])
    product = pop.locator(cd("search-result", kind="product"))
    expect(product).to_have_attribute("href", "/products/2-coduck")
    expect(product).to_contain_text("Product")
    expect(product).to_contain_text("CoDuck's server")

    pf.app_bar(tab).locator(cd("search")).fill("calculator GUIDE")

    pf.expect_names(pop.locator(cd("search-result")), [first])


def test_open_issues_come_first(server, example_state, tab):
    field, pop = searched(tab, server, "keep")

    pf.expect_names(pop.locator(cd("search-result", kind="issue")), ["14-keep-the-pins-in-a-file", "35-keep-a-database"])

    field.fill("the pins")

    pf.expect_names(pop.locator(cd("search-result", kind="issue")), ["16-a-lock-for-the-pins-file", "14-keep-the-pins-in-a-file", "36-drag-the-pins"])
    expect(pop.locator(cd("search-result", kind="issue")).last.locator(cd("issue-state"))).to_have_attribute("data-state", "cancelled")


def test_arrows_enter_and_escape(server, example_state, tab):
    field, pop = searched(tab, server, "pins")
    results = pop.locator(cd("search-result"))
    pf.expect_names(results, ["16-a-lock-for-the-pins-file", "14-keep-the-pins-in-a-file", "36-drag-the-pins", "2-pins-on-the-box"])

    pf.expect_attrs(results, "aria-selected", ["true", "false", "false", "false"])

    field.press("ArrowDown")
    field.press("ArrowDown")

    pf.expect_attrs(results, "aria-selected", ["false", "false", "true", "false"])

    field.press("ArrowUp")
    field.press("ArrowUp")
    field.press("ArrowUp")

    pf.expect_attrs(results, "aria-selected", ["true", "false", "false", "false"])

    field.press("ArrowDown")
    field.press("Escape")

    expect(pop).to_have_count(0)
    expect(field).to_have_value("pins")

    field.fill("pins page")
    expect(pf.app_bar(tab).locator(cd("search-result"))).to_have_count(0)
    field.fill("pins")
    expect(results).to_have_count(4)
    field.press("ArrowDown")
    field.press("Enter")

    tab.wait_for_url(server.url("/issues/14-keep-the-pins-in-a-file"))
    assert urlsplit(tab.url).path == "/issues/14-keep-the-pins-in-a-file"


def test_nothing_matches_says_so(server, example_state, tab):
    field, pop = searched(tab, server, "nothing by these words")

    expect(pop.locator(cd("search-none"))).to_have_text("Nothing matches.")
    expect(pop.locator(cd("search-result"))).to_have_count(0)

    field.fill("")

    expect(pf.app_bar(tab).locator(cd("search-pop"))).to_have_count(0)


def asked_for(words: str):
    return lambda method, url: method == "GET" and "/api/search" in url and f"q={words}" in url


def test_a_late_answer_never_reopens_a_closed_popup_nor_replaces_a_newer_one(server, example_state, tab):
    field = pf.app_bar(tab).locator(cd("search"))
    pop = pf.app_bar(tab).locator(cd("search-pop"))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()

    # Left for the list's own search field: the popup closes, and its answer comes after.
    held = pf.hold(tab, asked_for("pins"))
    field.fill("pins")
    pf.until(lambda: tab.evaluate("1") == 1 and held.seen == 1, what="the search for pins asked")
    tab.locator(cd("list-search")).click()
    tab.wait_for_timeout(300)
    held.release()
    tab.wait_for_timeout(300)

    expect(pop).to_have_count(0)
    expect(tab.locator(cd("list-search"))).to_be_focused()

    # Closed with Escape while its answer was on the way.
    held = pf.hold(tab, asked_for("keep"))
    field.fill("keep")
    pf.until(lambda: tab.evaluate("1") == 1 and held.seen == 1, what="the search for keep asked")
    field.press("Escape")
    held.release()
    tab.wait_for_timeout(300)

    expect(pop).to_have_count(0)

    # The older of two answers comes last and changes nothing.
    held = pf.hold(tab, asked_for("pin"))
    field.fill("pin")
    pf.until(lambda: tab.evaluate("1") == 1 and held.seen == 1, what="the search for pin asked")
    field.fill("keep")
    pf.expect_names(pop.locator(cd("search-result")), ["14-keep-the-pins-in-a-file", "35-keep-a-database"])
    held.release()
    tab.wait_for_timeout(300)

    pf.expect_names(pop.locator(cd("search-result")), ["14-keep-the-pins-in-a-file", "35-keep-a-database"])


# ==== the second round of fixes


def test_the_search_shows_its_results_again_when_it_gets_the_focus_back(server, example_state, tab):
    field, pop = searched(tab, server, "pins")
    results = pop.locator(cd("search-result"))
    pf.expect_names(results, ["16-a-lock-for-the-pins-file", "14-keep-the-pins-in-a-file", "36-drag-the-pins", "2-pins-on-the-box"])

    field.evaluate("(el) => { el.blur(); el.focus(); }")
    tab.wait_for_timeout(600)

    expect(field).to_be_focused()
    expect(pop).to_be_visible()
    pf.expect_names(results, ["16-a-lock-for-the-pins-file", "14-keep-the-pins-in-a-file", "36-drag-the-pins", "2-pins-on-the-box"])


# ==== the third round of fixes


def test_the_search_back_in_focus_shows_the_results_of_the_words_in_the_field(server, example_state, tab):
    tab.clock.install()
    field, pop = searched(tab, server, "pins")
    results = pop.locator(cd("search-result"))
    pf.expect_names(results, ["16-a-lock-for-the-pins-file", "14-keep-the-pins-in-a-file", "36-drag-the-pins", "2-pins-on-the-box"])
    held = pf.hold(tab, asked_for("keep"))
    field.fill("keep")
    pf.until(lambda: tab.evaluate("1") == 1 and held.seen == 1, what="the search for keep asked")

    # The page's time stands still, so the delay after the blur cannot end before the focus is back.
    tab.clock.pause_at(time.time() + 1)
    field.evaluate("(el) => el.blur()")
    with tab.expect_response(lambda answer: "/api/search" in answer.url and "q=keep" in answer.url):
        held.release()
    tab.wait_for_timeout(300)
    field.evaluate("(el) => el.focus()")
    tab.clock.resume()

    expect(field).to_have_value("keep")
    pf.expect_names(results, ["14-keep-the-pins-in-a-file", "35-keep-a-database"])
