"""Rule 121 in the page: an issue's Reviews section and a project's Reviews tab list the reviews their reviews field
names, in its order, a review that is here as a row of its state, title, id and product, and a name that is no review
here as not here; Add review picks a review of any product and adds it at the end, and Remove takes a name out, here
or not, each one commit of that file alone. A project's tab also lists the reviews its issues name, which are removed
on the issue. Remove writes once per activation. Rules 240 and 241, from 1.3.0: on a project's board each issue's line
shows its open reviews, a card By state counts them, and a row of the tab Reviews shows the issues on the board that
name it. Driven through the data-cd hooks."""

import re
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
    expect(here.locator(cd("num"))).to_have_text("feature")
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


# ==== 1.3.0: rules 240 and 241

BOARD = "7-the-board-of-reviews"
FIRST, SECOND, THIRD = "11-list-the-rows", "12-keep-the-old-rows", "13-count-the-cards"
TITLES = {FIRST: "List the rows", SECOND: "Keep the old rows", THIRD: "Count the cards"}
BOARD_FILES = {f"issues/{name}.md": sf.issue(title, state="todo") for name, title in TITLES.items()} | {
    f"projects/{BOARD}.md": sf.project("The board of reviews", issues=[FIRST, SECOND, THIRD]),
}
APPROVE_TITLE = "Approve the rows of the board"
READY_TITLE = "Say the rows are ready"
DONE_TITLE = "Finish the old rows"
NAMED_TITLE = "Name a review on the project"


def board_reviews(repo, coduck, note, server, isolated) -> dict[str, str]:
    """The board of three issues and five reviews, each named through the issues and the project as the comment says,
    one after another a second apart so that their latest activity has one order: newest the ready one, then the
    approved one, the one the project names, and the first, which needs input. Answers the reviews by their state."""
    state = rp.seeded(isolated, BOARD_FILES)
    store = rp.store(isolated)
    # FIRST names the three open ones, SECOND the ready one, the done one and a name that is no review here, THIRD
    # the ready one and the one the project names, which names a name that is no review here too.
    needs = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-c", FIRST)
    approved, _ = rp.branch_review(repo, coduck, note, "approve-rows", APPROVE_TITLE, "-c", FIRST)
    ready, ready_tree = rp.branch_review(repo, coduck, note, "ready-rows", READY_TITLE, "-c", FIRST, "-c", SECOND, "-c", THIRD)
    done, _ = rp.branch_review(repo, coduck, note, "old-rows", DONE_TITLE, "-c", SECOND)
    named, _ = rp.branch_review(repo, coduck, note, "named-rows", NAMED_TITLE, "-i", BOARD, "-c", THIRD)
    server.done(done).expect_ok()
    second = sf.file_at(state.path, f"issues/{SECOND}.md")
    board = sf.file_at(state.path, f"projects/{BOARD}.md")
    state.commit(
        {
            f"issues/{SECOND}.md": second.replace(f"  - {done}\n", f"  - {done}\n  - {ELSEWHERE}\n"),
            f"projects/{BOARD}.md": board.replace(f"  - {named}\n", f"  - {named}\n  - {ELSEWHERE}\n"),
        }
    )
    g.wait_past(g.committer_time(store, g.review_ref(named)))
    server.post_all(approved, "approve").expect_ok()
    g.wait_past(g.committer_time(store, g.review_ref(approved)))
    server.post_all(ready, "approve").expect_ok()
    g.pushed(ready_tree)
    coduck.ok(ready_tree, "review", "ready")
    return {"needs-input": needs, "approved": approved, "ready": ready, "done": done, "named": named}


def id_of(name: str) -> str:
    """The short form the page shows of a review: what follows the product of one named by its branch, rule 478,
    else its id."""
    return name.partition(":")[2] or name.split("-", 1)[0]


def test_a_board_line_shows_its_issues_open_reviews_two_and_more(repo, coduck, note, server, isolated, tab):
    r = board_reviews(repo, coduck, note, server, isolated)
    line = {name: tab.locator(cd("board-row", name=name)).locator(cd("issue-reviews")) for name in TITLES}
    tab.goto(server.url(f"/projects/{BOARD}"))

    expect(line[FIRST]).to_have_attribute("data-n", "3")
    pf.expect_names(line[FIRST].locator(cd("review-link")), [r["ready"], r["approved"]])
    for status, words in (("ready", "Ready"), ("approved", "Approved")):
        shown = line[FIRST].locator(cd("review-link", name=r[status]))
        expect(shown).to_have_attribute("data-status", status)
        expect(shown).to_have_attribute("href", f"/reviews/{r[status]}")
        expect(shown).to_contain_text(words)
        expect(shown).to_contain_text(id_of(r[status]))
    more = line[FIRST].locator(cd("more"))
    expect(more).to_have_attribute("data-n", "1")
    expect(more).to_have_text("+1")
    expect(more).to_have_attribute("title", re.compile(re.escape(g.TITLE)))
    expect(line[SECOND]).to_have_attribute("data-n", "1")
    pf.expect_names(line[SECOND].locator(cd("review-link")), [r["ready"]])
    expect(line[SECOND].locator(cd("more"))).to_have_count(0)
    expect(line[THIRD]).to_have_attribute("data-n", "2")
    pf.expect_names(line[THIRD].locator(cd("review-link")), [r["ready"], r["named"]])
    expect(line[THIRD].locator(cd("more"))).to_have_count(0)
    expect(tab.locator(cd("review-link", name=r["done"]))).to_have_count(0)
    expect(tab.locator(cd("review-link", name=ELSEWHERE))).to_have_count(0)

    line[FIRST].locator(cd("review-link", name=r["approved"])).click()

    tab.wait_for_url(rp.address(server, r["approved"]))
    expect(rp.head(tab)).to_have_attribute("data-name", r["approved"])
    assert tab.evaluate("() => sessionStorage.getItem('coduck.origin')") is None


def test_a_card_by_state_counts_its_open_reviews(repo, coduck, note, server, isolated, tab):
    r = board_reviews(repo, coduck, note, server, isolated)
    mark = {name: tab.locator(cd("board-card", name=name)).locator(cd("reviews-mark")) for name in TITLES}
    tab.goto(server.url(f"/projects/{BOARD}?layout=state"))

    for name, n, words in ((FIRST, 3, "3 open reviews"), (SECOND, 1, "1 open review"), (THIRD, 2, "2 open reviews")):
        expect(mark[name]).to_have_attribute("data-n", str(n))
        expect(mark[name]).to_have_text(words)
        assert mark[name].evaluate("(el) => !el.closest('a') && !el.querySelector('a')")
    title = mark[FIRST].get_attribute("title") or ""
    for name, words in ((r["needs-input"], g.TITLE), (r["approved"], APPROVE_TITLE), (r["ready"], READY_TITLE)):
        assert words in title and id_of(name) in title, f"the title {title!r} does not name {name}"
    assert DONE_TITLE not in title
    assert NAMED_TITLE not in title


def test_a_row_of_the_reviews_tab_shows_the_issues_on_the_board_that_name_it(repo, coduck, note, server, isolated, tab):
    r = board_reviews(repo, coduck, note, server, isolated)
    named = tab.locator(cd("reviews-section", section="named"))
    through = tab.locator(cd("reviews-section", section="through"))
    tab.goto(server.url(f"/projects/{BOARD}?tab=reviews"))

    by = through.locator(cd("review-row", name=r["ready"])).locator(cd("review-issues"))
    expect(by).to_have_attribute("data-n", "3")
    expect(by).to_contain_text("named by")
    pf.expect_names(by.locator(cd("issue-ref")), [FIRST, SECOND])
    expect(by.locator(cd("more"))).to_have_text("+1")
    expect(by.locator(cd("more"))).to_have_attribute("data-n", "1")
    expect(by.locator(cd("more"))).to_have_attribute("title", re.compile(re.escape(TITLES[THIRD])))
    for status, issues in (("needs-input", [FIRST]), ("approved", [FIRST]), ("done", [SECOND])):
        shown = through.locator(cd("review-row", name=r[status])).locator(cd("review-issues"))
        expect(shown).to_have_attribute("data-n", str(len(issues)))
        pf.expect_names(shown.locator(cd("issue-ref")), issues)
        expect(shown.locator(cd("more"))).to_have_count(0)
    own = named.locator(cd("review-row", name=r["named"])).locator(cd("review-issues"))
    expect(own).to_have_attribute("data-n", "1")
    expect(own).to_contain_text("named by")
    pf.expect_names(own.locator(cd("issue-ref")), [THIRD])
    expect(named.locator(cd("review-row", name=ELSEWHERE))).to_be_visible()
    expect(named.locator(cd("review-row", name=ELSEWHERE)).locator(cd("review-issues"))).to_have_count(0)
