"""Rule 121 in the page: an issue's Reviews section and a project's Reviews tab list the reviews their reviews field
names, in its order, a review that is here as a row of its state, title, id and product, and a name that is no review
here as not here; Add review picks a review of any product and adds it at the end, and Remove takes a name out, here
or not, each one commit of that file alone. A project's tab also lists the reviews its issues name, which are removed
on the issue. Remove writes once per activation. Driven through the data-cd hooks."""

from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

ISSUE = "3-show-the-reviews"
EMPTY_ISSUE = "4-name-a-review"
PROJECT = "2-the-review-page"
ELSEWHERE = "9-a-review-in-another-copy"
FILES = {
    f"issues/{ISSUE}.md": sf.issue("Show the reviews of an issue", state="todo", reviews=[ELSEWHERE]),
    f"issues/{EMPTY_ISSUE}.md": sf.issue("Name a review from its issue", state="todo"),
    f"projects/{PROJECT}.md": sf.project("The review page", issues=[ISSUE], reviews=[ELSEWHERE]),
}
SERVER_TITLE = "Answer the rows from the server"


def two_reviews(repo, coduck, note, server, isolated) -> tuple[pf.State, str, str]:
    """The state of FILES and two reviews: the first open, of CoDuck; the second done, of CoDuck's server."""
    state = rp.seeded(isolated, FILES)
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "server-rows", SERVER_TITLE, "-p", rp.SERVER_PRODUCT)
    server.done(second).expect_ok()
    return state, first, second


def side(page, which: str):
    return page.locator(cd("side", side=which))


def remove(page, row) -> None:
    """Takes the row's name out through the row's own menu, More, whose one item Remove carries review-remove; no
    such control stands in the row of an issue's side."""
    expect(row.locator(cd("review-remove"))).to_have_count(0)
    row.locator(cd("row-menu")).click()
    item = page.locator(cd("ck-menu")).locator(cd("review-remove"))
    expect(item).to_have_text("Remove")
    item.click()


def test_an_issues_reviews_show_rows_of_reviews_here_and_names_not_here(repo, coduck, note, server, isolated, tab):
    state, first, second = two_reviews(repo, coduck, note, server, isolated)
    state.commit({f"issues/{ISSUE}.md": sf.issue("Show the reviews of an issue", state="todo", reviews=[first, ELSEWHERE, second])})
    reviews = side(tab, "reviews")

    tab.goto(server.url(f"/issues/{ISSUE}"))

    expect(reviews).to_have_attribute("data-n", "3")
    pf.expect_names(reviews.locator(cd("side-row")), [first, ELSEWHERE, second])
    here = reviews.locator(cd("side-row", name=first))
    expect(here.locator(cd("review-state"))).to_have_attribute("data-state", "needs-input")
    expect(here.locator(cd("review-state"))).to_have_text("Needs input")
    expect(here.locator(f'a[href="/reviews/{first}"]').first).to_contain_text(g.TITLE)
    expect(here.locator(cd("num"))).to_have_text("1")
    expect(here.locator(cd("product-pill"))).to_have_text("CoDuck")
    away = reviews.locator(cd("side-row", name=ELSEWHERE))
    expect(away.locator(cd("review-ref", name=ELSEWHERE))).to_contain_text("not here")
    expect(away.locator('a[href^="/reviews/"]')).to_have_count(0)
    done = reviews.locator(cd("side-row", name=second))
    expect(done.locator(cd("review-state"))).to_have_attribute("data-state", "done")
    expect(done.locator(cd("review-state"))).to_have_text("Done")
    expect(done.locator(cd("product-pill"))).to_have_text("CoDuck's server")
    expect(reviews.locator(cd("add-review"))).to_have_count(1)

    here.locator(f'a[href="/reviews/{first}"]').first.click()

    tab.wait_for_url(rp.address(server, first))
    expect(rp.head(tab)).to_have_attribute("data-name", first)


def test_add_review_and_remove_on_an_issue(repo, coduck, note, server, isolated, tab):
    state, first, second = two_reviews(repo, coduck, note, server, isolated)
    reviews = side(tab, "reviews")
    picker = pf.menu(tab, "review")
    before = rp.main_of(state)
    tips = {name: rp.tip(isolated, name) for name in (first, second)}
    tab.goto(server.url(f"/issues/{EMPTY_ISSUE}"))
    expect(reviews).to_have_attribute("data-n", "0")
    expect(reviews).to_contain_text("No review is added to it.")

    reviews.locator(cd("add-review")).click()

    expect(picker).to_be_visible()
    expect(picker.locator(cd("ck-find"))).to_have_attribute("placeholder", "Find a review")
    rp.pumped(tab, lambda: {first, second} <= set(rp.values(picker)), what="both reviews to choose from")

    rp.pick(tab, "review", second, words="answer the rows")

    expect(pf.toast(tab)).to_contain_text(f"issues/{EMPTY_ISSUE}.md: reviews gains {second}")
    expect(reviews.locator(cd("side-row", name=second))).to_be_visible()
    assert pf.file_at(state, f"issues/{EMPTY_ISSUE}.md") == sf.issue("Name a review from its issue", state="todo", reviews=[second])

    reviews.locator(cd("add-review")).click()

    rp.pumped(tab, lambda: first in rp.values(picker), what="the review left to choose")
    assert second not in rp.values(picker)

    rp.pick(tab, "review", first)

    pf.expect_names(reviews.locator(cd("side-row")), [second, first])
    assert pf.file_at(state, f"issues/{EMPTY_ISSUE}.md") == sf.issue("Name a review from its issue", state="todo", reviews=[second, first])

    remove(tab, reviews.locator(cd("side-row", name=second)))

    expect(pf.toast(tab)).to_contain_text(f"issues/{EMPTY_ISSUE}.md: reviews loses {second}")
    pf.expect_names(reviews.locator(cd("side-row")), [first])
    assert pf.file_at(state, f"issues/{EMPTY_ISSUE}.md") == sf.issue("Name a review from its issue", state="todo", reviews=[first])

    tab.goto(server.url(f"/issues/{ISSUE}"))
    remove(tab, reviews.locator(cd("side-row", name=ELSEWHERE)))

    expect(pf.toast(tab)).to_contain_text(f"issues/{ISSUE}.md: reviews loses {ELSEWHERE}")
    expect(reviews).to_have_attribute("data-n", "0")
    assert ELSEWHERE not in pf.file_at(state, f"issues/{ISSUE}.md")
    assert pf.subjects_since(state, before) == [
        f"remove {ELSEWHERE} from reviews of issue {ISSUE}",
        f"remove {second} from reviews of issue {EMPTY_ISSUE}",
        f"add {first} to reviews of issue {EMPTY_ISSUE}",
        f"add {second} to reviews of issue {EMPTY_ISSUE}",
    ]
    assert {name: rp.tip(isolated, name) for name in (first, second)} == tips


def test_a_projects_reviews_tab_shows_the_named_and_those_through_its_issues(repo, coduck, note, server, isolated, tab):
    state, first, second = two_reviews(repo, coduck, note, server, isolated)
    state.commit(
        {
            f"projects/{PROJECT}.md": sf.project("The review page", issues=[ISSUE], reviews=[first, ELSEWHERE]),
            f"issues/{ISSUE}.md": sf.issue("Show the reviews of an issue", state="todo", reviews=[second]),
        }
    )
    named = tab.locator(cd("reviews-section", section="named"))
    through = tab.locator(cd("reviews-section", section="through"))

    tab.goto(server.url(f"/projects/{PROJECT}?tab=reviews"))

    expect(tab.locator(cd("project-tab", tab="reviews"))).to_have_attribute("data-n", "3")
    expect(named).to_have_attribute("data-n", "2")
    pf.expect_names(named.locator(cd("review-row")), [first, ELSEWHERE])
    here = named.locator(cd("review-row", name=first))
    expect(here.locator(cd("review-state"))).to_have_attribute("data-state", "needs-input")
    expect(here.locator(f'a[href="/reviews/{first}"]').first).to_contain_text(g.TITLE)
    expect(here.locator(cd("product-pill"))).to_have_text("CoDuck")
    expect(here.locator(cd("review-remove", name=first))).to_have_count(1)
    away = named.locator(cd("review-row", name=ELSEWHERE))
    expect(away.locator(cd("review-ref", name=ELSEWHERE))).to_contain_text("not here")
    expect(away.locator(cd("review-remove", name=ELSEWHERE))).to_have_count(1)
    expect(named.locator(cd("add-review"))).to_have_count(1)
    expect(through).to_have_attribute("data-n", "1")
    pf.expect_names(through.locator(cd("review-row")), [second])
    by_issue = through.locator(cd("review-row", name=second))
    expect(by_issue.locator(cd("review-state"))).to_have_attribute("data-state", "done")
    expect(by_issue.locator(cd("product-pill"))).to_have_text("CoDuck's server")
    pf.expect_names(by_issue.locator(cd("issue-ref")), [ISSUE])
    expect(by_issue.locator(cd("review-remove"))).to_have_count(0)
    expect(through.locator(cd("add-review"))).to_have_count(0)


def test_add_review_and_remove_on_a_project(repo, coduck, note, server, isolated, tab):
    state, first, second = two_reviews(repo, coduck, note, server, isolated)
    named = tab.locator(cd("reviews-section", section="named"))
    picker = pf.menu(tab, "review")
    before = rp.main_of(state)
    tab.goto(server.url(f"/projects/{PROJECT}?tab=reviews"))
    pf.expect_names(named.locator(cd("review-row")), [ELSEWHERE])

    named.locator(cd("add-review")).click()

    rp.pumped(tab, lambda: {first, second} <= set(rp.values(picker)), what="both reviews to choose from")
    rp.pick(tab, "review", first)

    expect(pf.toast(tab)).to_contain_text(f"projects/{PROJECT}.md: reviews gains {first}")
    pf.expect_names(named.locator(cd("review-row")), [ELSEWHERE, first])
    expect(tab.locator(cd("project-tab", tab="reviews"))).to_have_attribute("data-n", "2")
    assert pf.file_at(state, f"projects/{PROJECT}.md") == sf.project("The review page", issues=[ISSUE], reviews=[ELSEWHERE, first])

    named.locator(cd("review-remove", name=ELSEWHERE)).click()

    expect(pf.toast(tab)).to_contain_text(f"projects/{PROJECT}.md: reviews loses {ELSEWHERE}")
    pf.expect_names(named.locator(cd("review-row")), [first])
    assert pf.file_at(state, f"projects/{PROJECT}.md") == sf.project("The review page", issues=[ISSUE], reviews=[first])
    assert pf.subjects_since(state, before) == [f"remove {ELSEWHERE} from reviews of project {PROJECT}", f"add {first} to reviews of project {PROJECT}"]


def test_a_double_click_on_remove_writes_once(repo, coduck, note, server, isolated, tab):
    state, first, _ = two_reviews(repo, coduck, note, server, isolated)
    state.commit({f"projects/{PROJECT}.md": sf.project("The review page", issues=[ISSUE], reviews=[first, ELSEWHERE])})
    named = tab.locator(cd("reviews-section", section="named"))
    before = rp.main_of(state)
    tab.goto(server.url(f"/projects/{PROJECT}?tab=reviews"))
    pf.expect_names(named.locator(cd("review-row")), [first, ELSEWHERE])
    held = pf.hold(tab, lambda method, url: method == "POST" and urlsplit(url).path in (f"/api/projects/{PROJECT}/reviews", "/api/changes"))

    named.locator(cd("review-remove", name=first)).dblclick()
    rp.pumped(tab, lambda: held.seen >= 1, what="the removal sent")
    held.release()

    pf.expect_names(named.locator(cd("review-row")), [ELSEWHERE])
    rp.pumped(tab, lambda: rp.main_of(state) != before, what="a commit on main")
    assert held.seen == 1
    assert pf.subjects_since(state, before) == [f"remove {first} from reviews of project {PROJECT}"]
