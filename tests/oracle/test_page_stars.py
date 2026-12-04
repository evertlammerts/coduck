"""Rules 186 to 190 in the page: a star is the reviewer's own mark on an issue or a review, a control first in each
row of the two lists, after the box on Issues, and after the title on the page of an issue and of a review. A click
sets it or takes it away, and so does s on the row under the cursor; the row moves between Starred and Everything
else. A star writes the pins file alone, commits nothing and makes no toast, and every tab follows it without a
reload. A finished review and a closed issue keep their star and stand under Starred while the state shows them; a
pins file this version cannot read disables every star; a double click writes once. Driven through the data-cd
hooks."""

from collections.abc import Sequence

from playwright.sync_api import Locator, Page, expect

import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

PRODUCTS = {"products/1-coduck.md": sf.product("CoDuck", labels=["core", "page"])}
ISSUES = [
    ("1-fold-the-long-threads", "Fold the long threads"),
    ("2-keep-the-cursor-after-a-reload", "Keep the cursor after a reload"),
    ("3-say-why-a-write-failed", "Say why a write failed"),
]
NO_STARRED = "No starred issue is kept by the filters. A star on a row, or s on the row under the cursor, puts it here."
# The hooks a row holds, in their order.
HOOKS = "(row) => [...row.querySelectorAll('[data-cd]')].map((el) => el.dataset.cd)"
TOLD = "(el) => { window.toldSince = []; new MutationObserver(() => window.toldSince.push(el.textContent.trim())).observe(el, {childList: true, subtree: true, characterData: true}); }"
# Whether the star of the head stands after the title.
AFTER = "([head, title]) => { const t = document.querySelector(`${head} ${title}`); const s = document.querySelector(`${head} [data-cd=star]`); return !!(t && s && t.compareDocumentPosition(s) & Node.DOCUMENT_POSITION_FOLLOWING); }"


def issues_of(state: pf.State, issues: Sequence[tuple[str, str]]) -> list[str]:
    """Writes each issue, a name and its title, as todo, in a commit of its own an hour after the one before; answers
    their names, the latest activity first."""
    for name, title in issues:
        state.commit({f"issues/{name}.md": sf.issue(title, state="todo")}, message=f"Write issue {name}\n")
    return [name for name, _ in reversed(issues)]


def listed(isolated, issues: Sequence[tuple[str, str]] = ISSUES) -> tuple[pf.State, list[str]]:
    """The product in one commit, then the issues as issues_of writes them."""
    state = pf.State(sf.state_path(isolated), [sf.seed(isolated, PRODUCTS)])
    return state, issues_of(state, issues)


def rows(page: Page, which: str) -> Locator:
    """The issue rows of a section of Issues, starred or rest."""
    return rp.section(page, which).locator(cd("issue-row"))


def star_of(scope: Locator, kind: str, name: str) -> Locator:
    return scope.locator(cd("star", kind=kind, name=name))


def issue_head(page: Page) -> Locator:
    return page.locator(cd("head", kind="issue"))


def toasts_from_now(page: Page) -> None:
    """Keeps in the page the words of every toast shown from now on, which told answers."""
    pf.toast(page).evaluate(TOLD)


def told(page: Page) -> list[str]:
    return page.evaluate("window.toldSince")


def test_a_star_on_a_row_moves_it_into_starred_and_back(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    newest = issues_of(state, ISSUES)
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")
    main, tips = sf.main(state.path), {name: rp.tip(isolated, name) for name in (first, second)}
    version = server.get("/api/state/version").expect_ok().json
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), newest)
    expect(rp.section(tab, "starred")).to_contain_text(NO_STARRED)
    row = rp.section(tab, "rest").locator(cd("issue-row", name=newest[1]))
    assert row.evaluate(HOOKS)[:2] == ["row-check", "star"]
    button = star_of(row, "issue", newest[1])
    expect(button).to_have_attribute("aria-pressed", "false")
    expect(button).to_have_attribute("data-do", "star")
    toasts_from_now(tab)

    button.click()

    pf.expect_names(rows(tab, "starred"), [newest[1]])
    pf.expect_names(rows(tab, "rest"), [newest[0], newest[2]])
    expect(rp.section(tab, "starred")).to_have_attribute("data-n", "1")
    expect(star_of(rp.section(tab, "starred"), "issue", newest[1])).to_have_attribute("aria-pressed", "true")
    assert pf.stars_of(server) == {"issues": [newest[1]], "reviews": []}
    assert pf.pins_held(isolated) == {"format": 3, "projects": [], "views": [], "stars": {"issues": [newest[1]], "reviews": []}}

    star_of(rp.section(tab, "starred"), "issue", newest[1]).click()

    pf.expect_names(rows(tab, "rest"), newest)
    expect(rows(tab, "starred")).to_have_count(0)
    expect(rp.section(tab, "starred")).to_contain_text(NO_STARRED)
    pf.until(lambda: tab.evaluate("true") and pf.pins_held(isolated) == {"format": 1, "projects": []}, what="the pins file back in format 1")
    assert told(tab) == []

    tab.goto(server.url("/reviews"))
    rp.expect_shown(rp.section(tab, "rest"), [first, second])
    row = rp.section(tab, "rest").locator(cd("row", name=first))
    assert row.evaluate(HOOKS)[0] == "star"
    toasts_from_now(tab)

    star_of(row, "review", first).click()

    rp.expect_shown(rp.section(tab, "starred"), [first])
    rp.expect_shown(rp.section(tab, "rest"), [second])
    expect(star_of(rp.section(tab, "starred"), "review", first)).to_have_attribute("aria-pressed", "true")
    assert pf.stars_of(server) == {"issues": [], "reviews": [first]}

    star_of(rp.section(tab, "starred"), "review", first).click()

    rp.expect_shown(rp.section(tab, "rest"), [first, second])
    rp.expect_shown(rp.section(tab, "starred"), [])
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server) == {"issues": [], "reviews": []}, what="the star taken away")
    assert told(tab) == []
    assert sf.main(state.path) == main
    assert {name: rp.tip(isolated, name) for name in (first, second)} == tips
    assert server.get("/api/state/version").expect_ok().json == version


def test_s_stars_the_row_under_the_cursor(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    newest = issues_of(state, ISSUES)
    first = rp.opened(coduck, repo.worktree, note)
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), newest)

    tab.keyboard.press("j")
    expect(rp.section(tab, "rest").locator(cd("issue-row", name=newest[0]))).to_have_attribute("aria-current", "true")
    tab.keyboard.press("s")

    pf.expect_names(rows(tab, "starred"), [newest[0]])
    expect(rp.section(tab, "starred").locator(cd("issue-row", name=newest[0]))).to_have_attribute("aria-current", "true")
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server)["issues"] == [newest[0]], what="the star of the row under the cursor")

    tab.keyboard.press("s")

    pf.expect_names(rows(tab, "rest"), newest)
    expect(rows(tab, "starred")).to_have_count(0)
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server)["issues"] == [], what="the star taken away")

    tab.goto(server.url("/reviews"))
    rp.expect_shown(rp.section(tab, "rest"), [first])
    tab.keyboard.press("j")
    expect(rp.row(tab, first)).to_have_attribute("aria-current", "true")
    tab.keyboard.press("s")

    rp.expect_shown(rp.section(tab, "starred"), [first])
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server) == {"issues": [], "reviews": [first]}, what="the star of the review under the cursor")


def test_a_star_on_the_page_of_an_issue_and_of_a_review(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    newest = issues_of(state, ISSUES)
    first = rp.opened(coduck, repo.worktree, note)
    shown = newest[2]
    tab.goto(server.url(f"/issues/{shown}"))
    button = star_of(issue_head(tab), "issue", shown)
    expect(button).to_have_text("Star")
    expect(button).to_have_attribute("aria-pressed", "false")
    assert tab.evaluate(AFTER, ["[data-cd=head][data-kind=issue]", "[data-cd=title]"])

    button.click()

    expect(button).to_have_text("Starred")
    expect(button).to_have_attribute("aria-pressed", "true")
    assert pf.stars_of(server) == {"issues": [shown], "reviews": []}
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "starred"), [shown])
    pf.expect_names(rows(tab, "rest"), newest[:2])

    tab.goto(server.url(f"/issues/{shown}"))
    expect(button).to_have_text("Starred")
    button.click()

    expect(button).to_have_text("Star")
    expect(button).to_have_attribute("aria-pressed", "false")
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server)["issues"] == [], what="the star taken away")

    tab.goto(rp.address(server, first))
    button = star_of(rp.head(tab), "review", first)
    expect(button).to_have_text("Star")
    expect(button).to_have_attribute("aria-pressed", "false")
    assert tab.evaluate(AFTER, ["[data-cd=review-head]", "[data-cd=top-title]"])

    button.click()

    expect(button).to_have_text("Starred")
    expect(button).to_have_attribute("aria-pressed", "true")
    assert pf.stars_of(server) == {"issues": [], "reviews": [first]}
    tab.goto(server.url("/reviews"))
    rp.expect_shown(rp.section(tab, "starred"), [first])


def test_a_star_in_one_tab_shows_in_another_without_a_reload(server, isolated, chromium, tab):
    state, newest = listed(isolated)
    main = sf.main(state.path)
    version = server.get("/api/state/version").expect_ok().json
    other, errors = pf.other_tab(chromium)
    try:
        for page in (tab, other):
            page.goto(server.url("/issues"))
            pf.expect_names(rows(page, "rest"), newest)

        star_of(rp.section(tab, "rest"), "issue", newest[0]).click()

        pf.expect_names(rows(other, "starred"), [newest[0]])
        pf.expect_names(rows(other, "rest"), newest[1:])
        other.goto(server.url(f"/issues/{newest[1]}"))
        expect(star_of(issue_head(other), "issue", newest[1])).to_have_text("Star")

        star_of(rp.section(tab, "rest"), "issue", newest[1]).click()

        expect(star_of(issue_head(other), "issue", newest[1])).to_have_text("Starred")
        expect(star_of(issue_head(other), "issue", newest[1])).to_have_attribute("aria-pressed", "true")
        pf.expect_names(rows(tab, "starred"), newest[:2])

        star_of(issue_head(other), "issue", newest[1]).click()

        pf.expect_names(rows(tab, "starred"), [newest[0]])
        pf.expect_names(rows(tab, "rest"), newest[1:])
        assert pf.stars_of(server) == {"issues": [newest[0]], "reviews": []}
        assert sf.main(state.path) == main
        assert server.get("/api/state/version").expect_ok().json == version
    finally:
        other.context.close()
    assert errors == []


KEPT, CLOSED, INBOXED = ISSUES[2][0], ISSUES[1][0], ISSUES[0][0]


def test_a_finished_review_and_a_closed_issue_keep_their_star(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    issues_of(state, ISSUES)
    done = rp.opened(coduck, repo.worktree, note)
    for name in (KEPT, CLOSED, INBOXED):
        pf.star(server, "issues", name)
    pf.star(server, "reviews", done)
    state.commit({f"issues/{CLOSED}.md": sf.issue(ISSUES[1][1], state="complete")})
    state.commit({f"issues/{INBOXED}.md": sf.issue(ISSUES[0][1], state="inbox")})
    server.done(done).expect_ok()

    for query, starred in (("", [KEPT]), ("?state=closed", [CLOSED]), ("?state=all", [CLOSED, KEPT])):
        tab.goto(server.url(f"/issues{query}"))

        pf.expect_names(rows(tab, "starred"), starred)
        expect(rp.section(tab, "starred")).to_have_attribute("data-n", str(len(starred)))
        expect(rows(tab, "rest")).to_have_count(0)
        expect(rp.section(tab, "rest")).to_have_attribute("data-n", "0")
        expect(tab.locator(cd("issue-row", name=INBOXED))).to_have_count(0)

    tab.goto(server.url("/reviews"))

    expect(rp.section(tab, "starred")).to_have_attribute("data-n", "0")
    expect(rp.section(tab, "rest")).to_have_attribute("data-n", "0")
    expect(rp.row(tab, done)).to_have_count(0)

    tab.goto(server.url("/reviews?state=done"))

    rp.expect_shown(rp.section(tab, "starred"), [done])
    expect(star_of(rp.section(tab, "starred"), "review", done)).to_have_attribute("aria-pressed", "true")
    assert pf.stars_of(server) == {"issues": [KEPT, CLOSED, INBOXED], "reviews": [done]}


# A pins file of format 3 this version cannot read: its stars lack the reviews.
BROKEN = '{"format": 3, "projects": [], "views": [], "stars": {"issues": ["3-say-why-a-write-failed"]}}'


def test_an_unreadable_pins_file_disables_every_star(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    newest = issues_of(state, ISSUES)
    first = rp.opened(coduck, repo.worktree, note)
    path = pf.pins_path(isolated)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(BROKEN)
    words = f"the pins file {path} holds what this version cannot read; move it away"

    tab.goto(server.url("/issues"))

    pf.expect_names(rows(tab, "rest"), newest)
    expect(rows(tab, "starred")).to_have_count(0)
    expect(rp.section(tab, "starred")).to_contain_text(words)
    for name in newest:
        expect(star_of(tab.locator(cd("issue-row", name=name)), "issue", name)).to_be_disabled()
        expect(star_of(tab.locator(cd("issue-row", name=name)), "issue", name)).to_have_attribute("title", words)

    tab.goto(server.url(f"/issues/{newest[0]}"))

    expect(star_of(issue_head(tab), "issue", newest[0])).to_be_disabled()
    expect(star_of(issue_head(tab), "issue", newest[0])).to_have_attribute("title", words)

    tab.goto(server.url("/reviews"))

    rp.expect_shown(rp.section(tab, "rest"), [first])
    rp.expect_shown(rp.section(tab, "starred"), [])
    expect(rp.section(tab, "starred")).to_contain_text(words)
    expect(star_of(rp.row(tab, first), "review", first)).to_be_disabled()
    expect(star_of(rp.row(tab, first), "review", first)).to_have_attribute("title", words)

    tab.goto(rp.address(server, first))

    expect(star_of(rp.head(tab), "review", first)).to_be_disabled()
    expect(star_of(rp.head(tab), "review", first)).to_have_attribute("title", words)
    assert path.read_text() == BROKEN


def test_a_double_click_on_a_star_writes_once(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    newest = issues_of(state, ISSUES)
    first = rp.opened(coduck, repo.worktree, note)
    name = newest[1]
    route = f"/api/pins/stars/issues/{name}"
    sent = rp.writes(tab)
    tab.goto(server.url("/issues"))
    pf.expect_names(rows(tab, "rest"), newest)
    held = rp.held(tab, "PUT", route)

    star_of(rp.section(tab, "rest"), "issue", name).dblclick()
    rp.pumped(tab, lambda: held.seen >= 1, what="the star sent")
    star_of(tab.locator(cd("issue-row", name=name)), "issue", name).click()
    held.release()

    pf.expect_names(rows(tab, "starred"), [name])
    expect(star_of(rp.section(tab, "starred"), "issue", name)).to_have_attribute("aria-pressed", "true")
    assert pf.stars_of(server)["issues"] == [name]
    taking = rp.held(tab, "DELETE", route)

    star_of(rp.section(tab, "starred"), "issue", name).dblclick()
    rp.pumped(tab, lambda: taking.seen >= 1, what="the star taken away sent")
    taking.release()

    pf.expect_names(rows(tab, "rest"), newest)
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server)["issues"] == [], what="the star taken away")
    assert (held.seen, taking.seen) == (1, 1)
    assert [write for write in sent if write[1].startswith("/api/pins/")] == [("PUT", route), ("DELETE", route)]

    tab.goto(rp.address(server, first))
    button = star_of(rp.head(tab), "review", first)
    expect(button).to_have_text("Star")
    reviewed = rp.held(tab, "PUT", f"/api/pins/stars/reviews/{first}")

    button.dblclick()
    rp.pumped(tab, lambda: reviewed.seen >= 1, what="the star of the review sent")
    reviewed.release()

    expect(button).to_have_text("Starred")
    pf.until(lambda: tab.evaluate("true") and pf.stars_of(server)["reviews"] == [first], what="the review starred")
    assert reviewed.seen == 1
