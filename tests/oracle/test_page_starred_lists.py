"""Rules 173 to 185: Issues and the Reviews list in their shape of 1.2.0. Above the rows stand the search field and the
bar with the states, the sort on Issues and Pin this view; at the left the facets Product, Project and Labels, in a
panel that folds; below, Starred and Everything else in one order by latest activity, ten and twenty five rows to a
page; an issue's row in one line; the keys; Select all over every page; the address; and the page's counts and the
words of an empty section; through the page's data-cd hooks."""

import json
import time
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import listcases as cases
import pagefixtures as pf
import pinsfixtures as pinsf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import REST, STARRED, cd

H, G, F_, B, A, C, D = cases.H, cases.G, cases.F_, cases.B, cases.A, cases.C, cases.D
DAY = 24 * 3600
Q = "2-q"
REVIEW_NO_STAR = "No starred review is kept by the filters. A star on a row, or s on the row under the cursor, puts it here."
REVIEW_NO_MATCH = "No other review is kept by the filters."
LIST_PROJECT = "10-list-of-reviews"
LONG = "9-a-title-that-runs-past-the-end-of-the-line"
LONG_TITLE = "A title that runs past the end of the line" + " and goes on" * 30
# The parts of an issue's line, rule 180.
PARTS = ", ".join(f"[data-cd={hook}]" for hook in ("row-check", "star", "issue-state", "row-title", "num", "product-pill", "project-ref", "label", "waiting-mark", "when"))
LINE = """(row, parts) => {
  const box = (el) => el.getBoundingClientRect();
  const found = [...row.querySelectorAll(parts)].filter((el) => el.getClientRects().length);
  const mids = found.map((el) => box(el).top + box(el).height / 2);
  return {
    order: found.map((el) => el.dataset.cd),
    spread: Math.max(...mids) - Math.min(...mids),
    line: box(row.querySelector("[data-cd=row-title]")).height,
    past: found.filter((el) => box(el).right > box(row).right + 1).map((el) => el.dataset.cd),
  };
}"""
SECTIONS = "(found) => found.map((el) => el.dataset.section)"
VALUES = "(found) => found.map((el) => el.dataset.value)"


def seeded(isolated, files: dict[str, str] | None = None) -> pf.State:
    """The state of the table of listcases, and the files given in one commit by hand an hour after the last issue's."""
    state = pf.State(sf.state_path(isolated), [cases.seed(isolated)])
    if files:
        state.commit(files, when=sf.T0 + (len(cases.ISSUE_FILES) + 1) * pf.HOUR)
    return state


def many(server, isolated) -> tuple[pf.State, list[str], list[str]]:
    """The state of many_issues with every third issue starred; answers it, the starred and the others, each newest
    first: 13 starred and 27 others."""
    state = pf.many_issues(isolated)
    names = [pf.many_name(n) for n in range(pf.MANY, 0, -1)]
    starred = [name for name in names if int(name.split("-", 1)[0]) % 3 == 0]
    for name in reversed(starred):
        pf.star(server, "issues", name)
    return state, starred, [name for name in names if name not in starred]


def state_button(page, which: str, value: str):
    return pf.bar(page, which).locator(cd("bar-state", value=value))


def issue_row(page, name: str):
    return page.locator(cd("issue-row", name=name))


def current(page, hook: str = "issue-row"):
    return page.locator(f'{cd(hook)}[aria-current="true"]')


def search(page):
    return page.locator(cd("list-search"))


def sort_by(page, value: str) -> None:
    pf.bar(page, "issues").locator(cd("bar-menu", menu="sort")).click()
    pf.choice(pf.menu(page, "sort"), value).click()


def expect_facets(page, product: list[tuple[str, int]], project: list[tuple[str, int]], label: list[tuple[str, int]]) -> None:
    pf.expect_facet(page, "product", product)
    pf.expect_facet(page, "project", project)
    pf.expect_facet(page, "label", label)


def label_query(url: str) -> list[str] | None:
    return parse_qs(urlsplit(url).query).get("label")


def four_reviews(repo, coduck, note, server, isolated) -> list[str]:
    """Four reviews of the demo repo: an open one with the label page and one said ready, of CoDuck's server, both named
    by the project List of reviews; one done now, and one done thirty days ago. Answers their names in that order."""
    state = rp.seeded(isolated, {f"projects/{LIST_PROJECT}.md": sf.project("List of reviews")})
    first = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page")
    ready, ready_tree = rp.branch_review(repo, coduck, note, "server-rows", "Answer the rows from the server", "-p", rp.SERVER_PRODUCT)
    done, _ = rp.branch_review(repo, coduck, note, "fold-done", "Fold the done reviews")
    old, _ = rp.branch_review(repo, coduck, note, "old-effort", "Keep the old effort")
    state.commit({f"projects/{LIST_PROJECT}.md": sf.project("List of reviews", reviews=[first, ready])})
    server.post_all(ready, "approve").expect_ok()
    g.pushed(ready_tree)
    coduck.ok(ready_tree, "review", "ready")
    for name in (done, old):
        server.done(name).expect_ok()
    g.rewrite_review(rp.store(isolated), old, rp.kept(isolated, old).review | {"finished": sf.iso(int(time.time()) - 30 * DAY)})
    return [first, ready, done, old]


def pin_dialog(page, name: str) -> None:
    """Pins the view of the address on Issues under the name, through the dialog of Pin this view."""
    pf.view_pin(page).click()
    dialog = pf.dialog(page, "view-pin")
    expect(dialog).to_be_visible()
    dialog.locator(cd("field", field="name")).fill(name)
    dialog.locator(cd("dialog-ok")).click()
    expect(dialog).to_have_count(0)


def test_issues_lists_the_issues_in_projects_too(server, isolated, tab):
    # G stands on the board of Q itself and on that of P through F_, so its projects are both, P first by name.
    seeded(isolated, {f"projects/{Q}.md": sf.project("Q", issues=[G])})
    tab.goto(server.url("/issues"))

    pf.expect_sections(tab, [], [H, G, F_, B, A])
    expect(state_button(tab, "issues", "open")).to_have_attribute("data-n", "5")
    expect(state_button(tab, "issues", "closed")).to_have_attribute("data-n", "2")
    expect(state_button(tab, "issues", "all")).to_have_attribute("data-n", "7")
    expect(issue_row(tab, cases.E)).to_have_count(0)
    for name in (G, F_):
        pf.expect_names(issue_row(tab, name).locator(cd("project-ref")), [cases.PROJECT])
        expect(issue_row(tab, name).locator(cd("project-ref"))).to_have_text("P")
    for name in (H, B, A):
        expect(issue_row(tab, name).locator(cd("project-ref"))).to_have_count(0)
    pf.expect_facet(tab, "project", [(cases.PROJECT, 2), (Q, 1), ("none", 3)])
    expect(pf.facet_value(tab, "project", "none")).to_contain_text("In no project")
    expect(pf.facet_value(tab, "project", Q)).to_contain_text("Q")

    pf.facet_value(tab, "project", Q).click()

    pf.expect_sections(tab, [], [G])
    expect(tab).to_have_url(server.url(f"/issues?project={Q}"))

    pf.facet_value(tab, "project", "none").click()

    pf.expect_sections(tab, [], [H, B, A])
    expect(tab).to_have_url(server.url("/issues?project=none"))


def test_starred_and_everything_else_in_one_order(server, isolated, tab):
    seeded(isolated)
    for name in (B, H, D):
        pf.star(server, "issues", name)
    starred, rest = pf.section(tab, STARRED), pf.section(tab, REST)
    tab.goto(server.url("/issues"))

    pf.expect_sections(tab, [H, B], [G, F_, A])
    assert tab.locator(cd("section")).evaluate_all(SECTIONS) == [STARRED, REST]
    expect(starred).to_have_attribute("data-n", "2")
    expect(starred).to_contain_text("Starred")
    expect(starred).to_contain_text("2 issues")
    expect(rest).to_have_attribute("data-n", "3")
    expect(rest).to_contain_text("Everything else")
    expect(rest).to_contain_text("3 issues")
    expect(issue_row(tab, A).locator(cd("when"))).not_to_contain_text("just now")

    server.new_comment("issues", A, "Does the fold hold across a reload?")

    pf.expect_sections(tab, [H, B], [A, G, F_])
    expect(issue_row(tab, A).locator(cd("when"))).to_contain_text("just now")

    server.new_comment("issues", B, "Which labels does the menu count?")

    pf.expect_sections(tab, [B, H], [A, G, F_])

    state_button(tab, "issues", "all").click()

    pf.expect_sections(tab, [B, H, D], [A, G, F_, C])

    sort_by(tab, "created")

    pf.expect_sections(tab, [H, D, B], [G, F_, C, A])


def test_the_sections_page_ten_and_twenty_five(server, isolated, tab):
    _, starred, rest = many(server, isolated)
    tab.goto(server.url("/issues"))

    pf.expect_sections(tab, starred[:10], rest[:25])
    pf.expect_pager(tab, STARRED, 1, 2, "1 to 10 of 13")
    pf.expect_pager(tab, REST, 1, 2, "1 to 25 of 27")
    expect(pf.section(tab, STARRED)).to_contain_text("13 issues")
    expect(pf.section(tab, REST)).to_contain_text("27 issues")

    pf.turn(tab, STARRED, "page-next")

    pf.expect_sections(tab, starred[10:], rest[:25])
    pf.expect_pager(tab, STARRED, 2, 2, "11 to 13 of 13")
    pf.expect_pager(tab, REST, 1, 2, "1 to 25 of 27")
    expect(tab).to_have_url(server.url("/issues?spage=2"))

    pf.turn(tab, REST, "page-next")

    pf.expect_sections(tab, starred[10:], rest[25:])
    pf.expect_pager(tab, REST, 2, 2, "26 to 27 of 27")
    expect(tab).to_have_url(server.url("/issues?spage=2&page=2"))

    pf.turn(tab, REST, "page-prev")

    pf.expect_sections(tab, starred[10:], rest[:25])
    expect(tab).to_have_url(server.url("/issues?spage=2"))

    # Rule 182: j stops on the last row shown and turns no page.
    pf.turn(tab, STARRED, "page-prev")
    pf.expect_sections(tab, starred[:10], rest[:25])
    for _ in range(36):
        tab.keyboard.press("j")

    expect(issue_row(tab, rest[24])).to_have_attribute("aria-current", "true")
    pf.expect_pager(tab, REST, 1, 2, "1 to 25 of 27")
    pf.expect_pager(tab, STARRED, 1, 2, "1 to 10 of 13")


def test_a_filter_shows_the_first_pages_and_a_star_keeps_them(server, isolated, tab):
    state, starred, rest = many(server, isolated)

    def on_the_second_pages() -> None:
        tab.goto(server.url("/issues?spage=2&page=2"))
        pf.expect_pager(tab, STARRED, 2, 2, "11 to 13 of 13")
        pf.expect_pager(tab, REST, 2, 2, "26 to 27 of 27")

    on_the_second_pages()
    search(tab).fill("number")

    pf.expect_pager(tab, STARRED, 1, 2, "1 to 10 of 13")
    pf.expect_pager(tab, REST, 1, 2, "1 to 25 of 27")
    expect(tab).to_have_url(server.url("/issues?q=number"))

    on_the_second_pages()
    state_button(tab, "issues", "all").click()

    pf.expect_pager(tab, STARRED, 1, 2, "1 to 10 of 13")
    pf.expect_pager(tab, REST, 1, 2, "1 to 25 of 27")

    on_the_second_pages()
    pf.facet_value(tab, "label", "yew").click()

    pf.expect_pager(tab, STARRED, 1, 2, "1 to 10 of 13")
    pf.expect_pager(tab, REST, 1, 2, "1 to 25 of 26")

    on_the_second_pages()
    sort_by(tab, "created")

    pf.expect_pager(tab, STARRED, 1, 2, "1 to 10 of 13")
    pf.expect_pager(tab, REST, 1, 2, "1 to 25 of 27")

    on_the_second_pages()
    pf.expect_sections(tab, starred[10:], rest[25:])
    pf.section(tab, REST).locator(cd("issue-row", name=rest[25])).locator(cd("star")).click()

    pf.expect_sections(tab, [*starred[10:], rest[25]], rest[26:])
    pf.expect_pager(tab, STARRED, 2, 2, "11 to 14 of 14")
    pf.expect_pager(tab, REST, 2, 2, "26 to 26 of 26")

    state.commit({f"issues/{pf.many_name(41)}.md": sf.issue("Issue number 41", state="todo")})

    pf.expect_pager(tab, REST, 2, 2, "26 to 27 of 27")
    pf.expect_sections(tab, [*starred[10:], rest[25]], [rest[24], rest[26]])

    # Another tab stars the two rows of the page shown, so that page is past the last and the last shows.
    for name in (rest[24], rest[26]):
        pf.star(server, "issues", name)

    pf.expect_pager(tab, REST, 1, 1, "1 to 25 of 25")
    pf.expect_pager(tab, STARRED, 2, 2, "11 to 16 of 16")
    pf.expect_sections(tab, [*starred[10:12], rest[24], starred[12], rest[25], rest[26]], [pf.many_name(41), *rest[:24]])

    tab.goto(server.url("/issues?spage=9&page=9"))

    pf.expect_pager(tab, STARRED, 2, 2, "11 to 16 of 16")
    pf.expect_pager(tab, REST, 1, 1, "1 to 25 of 25")


def test_the_facets_count_through_the_other_filters_and_the_state(server, isolated, tab):
    seeded(isolated)
    clear = pf.facets(tab).locator(cd("facet-clear"))
    tab.goto(server.url("/issues"))
    pf.expect_sections(tab, [], [H, G, F_, B, A])

    expect_facets(tab, [(cases.P1, 5)], [(cases.PROJECT, 2), ("none", 3)], [("core", 2), ("p1", 2)])
    expect(clear).to_have_count(0)

    state_button(tab, "issues", "closed").click()

    pf.expect_sections(tab, [], [D, C])
    expect_facets(tab, [(cases.P2, 2)], [("none", 2)], [("page", 1)])

    state_button(tab, "issues", "all").click()

    expect_facets(tab, [(cases.P1, 5), (cases.P2, 2)], [(cases.PROJECT, 2), ("none", 5)], [("core", 2), ("p1", 2), ("page", 1)])

    state_button(tab, "issues", "open").click()
    search(tab).fill("label")

    pf.expect_sections(tab, [], [H, B])
    expect_facets(tab, [(cases.P1, 2)], [("none", 2)], [("p1", 2), ("core", 1)])

    state_button(tab, "issues", "all").click()

    pf.expect_sections(tab, [], [H, D, B])
    expect_facets(tab, [(cases.P1, 2), (cases.P2, 1)], [("none", 3)], [("p1", 2), ("core", 1)])

    search(tab).fill("")
    state_button(tab, "issues", "open").click()
    pf.facet_value(tab, "label", "core").click()

    pf.expect_sections(tab, [], [B, A])
    expect_facets(tab, [(cases.P1, 2)], [("none", 2)], [("core", 2), ("p1", 2)])
    assert pf.chosen(tab, "label") == ["core"]
    pf.expect_attrs(clear, "data-facet", ["label"])

    pf.facet_value(tab, "label", "p1").click()

    pf.expect_sections(tab, [], [B])
    expect_facets(tab, [(cases.P1, 1)], [("none", 1)], [("core", 2), ("p1", 2)])
    assert pf.chosen(tab, "label") == ["core", "p1"]

    pf.facet_value(tab, "label", "core").click()

    pf.expect_sections(tab, [], [H, B])
    pf.expect_facet(tab, "label", [("p1", 2), ("core", 2)])
    assert pf.chosen(tab, "label") == ["p1"]

    clear.click()

    pf.expect_sections(tab, [], [H, G, F_, B, A])
    assert pf.chosen(tab, "label") == []
    expect(clear).to_have_count(0)

    pf.facet_value(tab, "project", cases.PROJECT).click()

    pf.expect_sections(tab, [], [G, F_])
    expect_facets(tab, [(cases.P1, 2)], [(cases.PROJECT, 2), ("none", 3)], [])
    assert pf.chosen(tab, "project") == [cases.PROJECT]

    pf.facet_value(tab, "project", cases.PROJECT).click()

    pf.expect_sections(tab, [], [H, G, F_, B, A])
    assert pf.chosen(tab, "project") == []

    pf.facet_value(tab, "product", cases.P1).click()
    state_button(tab, "issues", "closed").click()

    pf.expect_sections(tab, [], [])
    pf.expect_facet(tab, "product", [(cases.P1, 0), (cases.P2, 2)])
    assert pf.chosen(tab, "product") == [cases.P1]


def test_the_labels_facet_shows_ten_finds_and_shows_all(server, isolated, tab):
    pf.many_issues(isolated)
    counts = {tree: 3 * (k + 1) for k, tree in enumerate(pf.TREES)}
    most = sorted(pf.TREES, key=lambda tree: -counts[tree])
    more = pf.facets(tab).locator(cd("facet-more"))
    find = pf.facets(tab).locator(cd("facet-find"))
    tab.goto(server.url("/issues"))

    pf.expect_facet(tab, "label", [(tree, counts[tree]) for tree in most[:10]])
    expect(more).to_have_text("Show all 13 labels")
    expect(find).to_have_attribute("placeholder", "Find a label")

    more.click()

    pf.expect_facet(tab, "label", [(tree, counts[tree]) for tree in most])

    tab.reload()
    pf.expect_facet(tab, "label", [(tree, counts[tree]) for tree in most[:10]])
    find.fill("ch")

    pf.expect_facet(tab, "label", [("larch", 21), ("birch", 6)])
    expect(find).to_be_focused()

    find.fill("birch")
    pf.facet_value(tab, "label", "birch").click()

    expect(tab).to_have_url(server.url("/issues?label=birch"))
    pf.expect_sections(tab, [], [pf.many_name(n) for n in range(6, 0, -1)])

    find.fill("")

    pf.expect_facet(tab, "label", [("birch", 6)] + [(tree, counts[tree]) for tree in most[:10]])
    assert pf.chosen(tab, "label") == ["birch"]


def test_the_panel_folds_and_stays_folded_in_the_tab(repo, coduck, note, server, isolated, tab):
    seeded(isolated)
    rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", cases.P1)
    panel = pf.facets(tab)
    fold = panel.locator(cd("facets-fold"))
    tab.goto(server.url("/issues?label=core&project=none"))
    pf.expect_sections(tab, [], [B, A])
    expect(panel).to_have_attribute("data-bar", "issues")
    expect(panel).to_have_attribute("aria-expanded", "true")
    expect(panel).to_contain_text("Filters")
    expect(panel.locator(cd("facet"))).to_have_count(3)
    expect(fold).to_have_attribute("data-n", "2")

    fold.click()

    expect(panel).to_have_attribute("aria-expanded", "false")
    expect(panel.locator(cd("facet"))).to_have_count(0)
    expect(fold).to_contain_text("Filters")
    expect(fold).to_contain_text("2")
    expect(fold).to_have_attribute("data-n", "2")
    pf.expect_sections(tab, [], [B, A])

    tab.reload()

    expect(panel).to_have_attribute("aria-expanded", "false")
    pf.expect_sections(tab, [], [B, A])

    tab.goto(server.url("/reviews"))

    expect(panel).to_have_attribute("data-bar", "reviews")
    expect(panel).to_have_attribute("aria-expanded", "false")
    expect(fold).to_have_attribute("data-n", "0")

    other = tab.context.new_page()
    other.goto(server.url("/issues"))
    expect(other.locator(cd("facets"))).to_have_attribute("aria-expanded", "true")
    other.close()

    fold.click()

    expect(panel).to_have_attribute("aria-expanded", "true")
    expect(panel.locator(cd("facet"))).to_have_count(3)

    tab.goto(server.url("/issues?label=core&project=none"))

    expect(panel).to_have_attribute("data-bar", "issues")
    expect(panel).to_have_attribute("aria-expanded", "true")


def test_the_reviews_list_has_states_and_no_sections_window_or_groups(repo, coduck, note, server, isolated, tab):
    first, ready, done, old = four_reviews(repo, coduck, note, server, isolated)
    starred, rest = pf.section(tab, STARRED), pf.section(tab, REST)
    tab.goto(server.url("/reviews"))

    rp.expect_shown(rest, [first, ready])
    assert tab.locator(cd("section")).evaluate_all(SECTIONS) == [STARRED, REST]
    assert pf.bar(tab, "reviews").locator(cd("bar-state")).evaluate_all(VALUES) == ["new", "open", "done", "all"]
    for value, n in (("open", 2), ("done", 2), ("all", 4)):
        expect(state_button(tab, "reviews", value)).to_have_attribute("data-n", str(n))
    expect(state_button(tab, "reviews", "open")).to_have_attribute("aria-pressed", "true")
    expect(tab.locator(cd("page-count"))).to_have_text("4 reviews")
    expect(rest).to_have_attribute("data-n", "2")
    expect(rest).to_contain_text("2 reviews")
    expect(starred).to_contain_text(REVIEW_NO_STAR)
    pf.expect_pager(tab, REST, 1, 1, "1 to 2 of 2")
    pf.expect_pager(tab, STARRED, 1, 1, "none")
    for hook in ("done-window", "project-group", "group-heading", "group-count", "group-new", "bar-count"):
        expect(tab.locator(cd(hook))).to_have_count(0)
    for which in ("product", "project", "labels"):
        expect(pf.bar(tab, "reviews").locator(cd("bar-menu", menu=which))).to_have_count(0)
    expect(pf.facets(tab)).to_have_attribute("data-bar", "reviews")
    expect(pf.facet_value(tab, "project", "none")).to_contain_text("Named by no issue or project")
    for name in (first, ready):
        pf.expect_names(rp.row(tab, name).locator(cd("project-ref")), [LIST_PROJECT])
        mark = rp.row(tab, name).locator(cd("star"))
        expect(mark).to_have_attribute("data-kind", "review")
        expect(mark).to_have_attribute("data-name", name)
        expect(mark).to_have_attribute("aria-pressed", "false")
        expect(rp.row(tab, name).locator(".udot")).to_have_count(0)

    search(tab).fill("fold")

    pf.expect_sections(tab, [], [], hook="row")
    expect(rest).to_contain_text(REVIEW_NO_MATCH)
    for value, n in (("open", 0), ("done", 1), ("all", 1)):
        expect(state_button(tab, "reviews", value)).to_have_attribute("data-n", str(n))

    state_button(tab, "reviews", "done").click()

    rp.expect_shown(rest, [done])

    search(tab).fill("")

    rp.expect_shown(rest, [done, old])

    state_button(tab, "reviews", "all").click()

    rp.expect_shown(rest, [first, ready, done, old])


def test_an_issue_row_is_one_line_with_its_box_and_state_menu(coduck, server, isolated, tab, note, tmp_path):
    seeded(
        isolated,
        {
            f"projects/{Q}.md": sf.project("Q", issues=[G]),
            f"issues/{H}.md": sf.issue(cases.TITLES[H], state="paused", labels=["p1", "core", "page"]),
            f"issues/{A}.md": sf.issue(cases.TITLES[A], state="todo", labels=["core"], children=[H], blocked_by=[B]),
            f"issues/{LONG}.md": sf.issue(LONG_TITLE, state="todo"),
        },
    )
    coduck.ok(tmp_path, "issue", "comment", B, note("Which labels does the menu count?"))
    menu = pf.menu(tab, "issue-state")
    tab.goto(server.url("/issues"))

    expect(issue_row(tab, H)).to_be_visible()
    assert issue_row(tab, H).evaluate(LINE, PARTS)["order"] == ["row-check", "star", "issue-state", "row-title", "num", "product-pill", "label", "label", "when"]
    expect(issue_row(tab, H).locator(cd("row-title"))).to_have_text(cases.TITLES[H])
    expect(issue_row(tab, H).locator(cd("num"))).to_have_text("8")
    expect(issue_row(tab, H).locator(cd("product-pill"))).to_have_text("CoDuck")
    pf.expect_attrs(issue_row(tab, H).locator(cd("label")), "data-label", ["p1", "core"])
    expect(issue_row(tab, H)).to_contain_text("+1")
    assert issue_row(tab, G).evaluate(LINE, PARTS)["order"] == ["row-check", "star", "issue-state", "row-title", "num", "product-pill", "project-ref", "when"]
    pf.expect_names(issue_row(tab, G).locator(cd("project-ref")), [cases.PROJECT])
    waiting = issue_row(tab, B).locator(cd("waiting-mark"))
    expect(waiting).to_have_attribute("data-n", "1")
    expect(waiting).to_have_text("1 thread waiting")
    assert issue_row(tab, B).evaluate(LINE, PARTS)["order"][-2:] == ["waiting-mark", "when"]
    for name in (H, G, F_, B, A, LONG):
        for gone in ("blocked-mark", "children-mark", "threads-mark"):
            expect(issue_row(tab, name).locator(cd(gone))).to_have_count(0)
    short = issue_row(tab, H).evaluate(LINE, PARTS)
    for name in (H, G, B, A, LONG):
        line = issue_row(tab, name).evaluate(LINE, PARTS)
        assert line["spread"] < line["line"], f"the parts of {name} stand on more than one line: {line}"
        assert line["past"] == [], f"parts of {name} stand past the end of its row: {line}"
        assert abs(line["line"] - short["line"]) <= 1, f"the title of {name} takes more than one line: {line}"

    coduck.ok(tmp_path, "issue", "comment", B, note("And which does it leave out?"))

    expect(waiting).to_have_attribute("data-n", "2")
    expect(waiting).to_have_text("2 threads waiting")

    pf.click_box(tab, A)

    expect(pf.row_check(tab, A)).to_be_checked()
    expect(pf.selected(tab, "issues")).to_have_text("1 of 6 selected")

    pf.click_box(tab, A)
    expect(pf.row_check(tab, A)).not_to_be_checked()
    issue_row(tab, A).locator(cd("issue-state")).click()

    expect(menu).to_be_visible()

    pf.choice(menu, "paused").click()

    expect(pf.toast(tab)).to_have_text(f"issues/{A}.md: state todo becomes paused")
    expect(issue_row(tab, A)).to_have_attribute("data-state", "paused")


def test_j_and_k_cross_the_sections_and_s_stars(repo, coduck, note, server, isolated, tab):
    seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", cases.P1)
    g.wait_past(g.committer_time(rp.store(isolated), g.review_ref(first)))
    second, _ = rp.branch_review(repo, coduck, note, "second", "Add a second review", "-p", cases.P1)
    for name in (H, B):
        pf.star(server, "issues", name)
    pf.star(server, "reviews", first)
    tab.goto(server.url("/issues"))
    pf.expect_sections(tab, [H, B], [G, F_, A])

    for name in (H, B, G):
        tab.keyboard.press("j")
        expect(issue_row(tab, name)).to_have_attribute("aria-current", "true")
    tab.keyboard.press("k")

    expect(issue_row(tab, B)).to_have_attribute("aria-current", "true")
    expect(current(tab)).to_have_count(1)

    tab.keyboard.press("s")

    pf.expect_sections(tab, [H], [G, F_, B, A])
    expect(issue_row(tab, B)).to_have_attribute("aria-current", "true")
    rp.pumped(tab, lambda: pf.stars_of(server)["issues"] == [H], what="the star of B taken away")

    tab.keyboard.press("s")

    pf.expect_sections(tab, [H, B], [G, F_, A])
    expect(issue_row(tab, B)).to_have_attribute("aria-current", "true")
    rp.pumped(tab, lambda: pf.stars_of(server)["issues"] == [H, B], what="the star of B set again")

    tab.keyboard.press("k")
    tab.keyboard.press("x")

    expect(pf.row_check(tab, H)).to_be_checked()

    tab.keyboard.press("x")
    expect(pf.row_check(tab, H)).not_to_be_checked()
    tab.keyboard.press("Enter")

    tab.wait_for_url(server.url(f"/issues/{H}"))

    tab.goto(server.url("/issues"))
    pf.expect_sections(tab, [H, B], [G, F_, A])
    tab.keyboard.press("/")

    expect(search(tab)).to_be_focused()

    tab.goto(server.url("/reviews"))
    pf.expect_sections(tab, [first], [second], hook="row")
    for name in (first, second):
        tab.keyboard.press("j")
        expect(rp.row(tab, name)).to_have_attribute("aria-current", "true")

    tab.keyboard.press("s")

    pf.expect_sections(tab, [second, first], [], hook="row")
    expect(rp.row(tab, second)).to_have_attribute("aria-current", "true")
    rp.pumped(tab, lambda: pf.stars_of(server)["reviews"] == [first, second], what="the star of the second review")


def test_select_all_takes_every_row_the_filters_keep_on_every_page(server, isolated, tab):
    state, starred, rest = many(server, isolated)
    every = pf.select_all(tab, "issues")
    shown = pf.selected(tab, "issues")
    tab.goto(server.url("/issues"))
    pf.expect_sections(tab, starred[:10], rest[:25])

    pf.click_box(tab, rest[0])
    pf.turn(tab, REST, "page-next")
    pf.expect_sections(tab, starred[:10], rest[25:])
    pf.turn(tab, REST, "page-prev")

    pf.expect_checked(tab, [rest[0]], rest[1:25])
    expect(shown).to_have_text("1 of 40 selected")

    pf.click_box(tab, rest[0])
    expect(every).not_to_be_checked()
    tab.goto(server.url("/issues?label=yew"))
    kept = [name for name in rest if name != pf.many_name(40)]
    pf.expect_sections(tab, starred[:10], kept[:25])

    every.click()

    expect(shown).to_have_text("39 of 39 selected")
    expect(shown).to_have_attribute("data-total", "39")
    pf.expect_checked(tab, starred[:10] + kept[:25])

    pf.turn(tab, STARRED, "page-next")
    pf.turn(tab, REST, "page-next")

    pf.expect_sections(tab, starred[10:], kept[25:])
    pf.expect_checked(tab, starred[10:] + kept[25:])
    sent = pf.sent_changes(tab)
    before = sf.main(state.path)

    pf.choice(pf.open_action(tab, "issues", "state"), "paused").click()

    pf.landed(tab, state.path, before)
    assert len(sent) == 1
    assert sorted(sent[0], key=lambda change: change["name"]) == sorted((sf.set_change("issue", name, "state", "paused", over="todo") for name in starred + kept), key=lambda change: change["name"])


def test_the_address_keeps_the_filters_and_the_pages(repo, coduck, note, server, isolated, tab):
    many(server, isolated)
    rp.branch_review(repo, coduck, note, "fold-the-list", "Fold the list", "-p", "1-coduck", "-l", "ash")
    sort = pf.bar(tab, "issues").locator(cd("bar-menu", menu="sort"))
    every = "q=number&state=all&product=1-coduck&project=none&label=yew&sort=created"
    tab.goto(server.url("/issues?page=2"))
    pf.expect_pager(tab, REST, 2, 2, "26 to 27 of 27")

    search(tab).fill("number")
    expect(tab).to_have_url(server.url("/issues?q=number"))
    state_button(tab, "issues", "all").click()
    expect(tab).to_have_url(server.url("/issues?q=number&state=all"))
    pf.facet_value(tab, "product", "1-coduck").click()
    pf.facet_value(tab, "project", "none").click()
    pf.facet_value(tab, "label", "yew").click()
    sort_by(tab, "created")
    expect(tab).to_have_url(server.url(f"/issues?{every}"))
    pf.turn(tab, STARRED, "page-next")
    pf.turn(tab, REST, "page-next")

    expect(tab).to_have_url(server.url(f"/issues?{every}&spage=2&page=2"))

    tab.reload()

    pf.expect_pager(tab, STARRED, 2, 2, "11 to 13 of 13")
    pf.expect_pager(tab, REST, 2, 2, "26 to 26 of 26")
    expect(search(tab)).to_have_value("number")
    expect(state_button(tab, "issues", "all")).to_have_attribute("aria-pressed", "true")
    assert (pf.chosen(tab, "product"), pf.chosen(tab, "project"), pf.chosen(tab, "label")) == (["1-coduck"], ["none"], ["yew"])
    expect(sort).to_contain_text("Created")
    expect(tab).to_have_url(server.url(f"/issues?{every}&spage=2&page=2"))

    pf.facet_value(tab, "label", "elm").click()

    expect(tab).to_have_url(server.url("/issues?q=number&state=all&product=1-coduck&project=none&label=yew&label=elm&sort=created"))

    tab.goto(server.url("/issues?page=2&sort=created&q=number&spage=2"))
    pf.turn(tab, REST, "page-prev")

    expect(tab).to_have_url(server.url("/issues?q=number&sort=created&spage=2"))

    tab.goto(server.url("/reviews?label=ash&project=none&state=all&q=fold&product=1-coduck"))
    search(tab).fill("folds")
    search(tab).fill("fold")

    expect(tab).to_have_url(server.url("/reviews?q=fold&state=all&product=1-coduck&project=none&label=ash"))

    state_button(tab, "reviews", "open").click()

    expect(tab).to_have_url(server.url("/reviews?q=fold&product=1-coduck&project=none&label=ash"))

    tab.reload()

    expect(search(tab)).to_have_value("fold")
    expect(state_button(tab, "reviews", "open")).to_have_attribute("aria-pressed", "true")
    assert (pf.chosen(tab, "product"), pf.chosen(tab, "project"), pf.chosen(tab, "label")) == (["1-coduck"], ["none"], ["ash"])
    expect(pf.section(tab, REST).locator(cd("row"))).to_have_count(1)


def test_an_unknown_state_and_done_read_as_open(repo, coduck, note, server, isolated, tab):
    seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", cases.P1)
    ready, ready_tree = rp.branch_review(repo, coduck, note, "ready-one", "Say the review is ready", "-p", cases.P1)
    done, _ = rp.branch_review(repo, coduck, note, "done-one", "Finish the review", "-p", cases.P1)
    server.post_all(ready, "approve").expect_ok()
    g.pushed(ready_tree)
    coduck.ok(ready_tree, "review", "ready")
    server.done(done).expect_ok()

    for address in ("/issues?state=bogus", "/issues?state=ready", "/issues?state=done"):
        tab.goto(server.url(address))

        pf.expect_sections(tab, [], [H, G, F_, B, A])
        expect(state_button(tab, "issues", "open")).to_have_attribute("aria-pressed", "true")

    for address in ("/reviews?state=bogus", "/reviews?state=ready", "/reviews?done=all", "/reviews?done=7"):
        tab.goto(server.url(address))

        rp.expect_shown(pf.section(tab, REST), [first, ready])
        expect(state_button(tab, "reviews", "open")).to_have_attribute("aria-pressed", "true")

    tab.goto(server.url("/reviews?done=all&state=all"))

    rp.expect_shown(pf.section(tab, REST), [first, ready, done])
    expect(state_button(tab, "reviews", "all")).to_have_attribute("aria-pressed", "true")


def test_a_view_of_1_1_0_opens_as_pinned_and_no_page_is_part_of_a_view(repo, coduck, note, server, isolated, tab):
    rp.seeded(
        isolated,
        {
            "issues/1-keep-the-core-small.md": sf.issue("Keep the core small", state="todo", labels=["core"]),
            "issues/2-draw-the-page.md": sf.issue("Draw the page", state="todo", labels=["page"]),
        },
    )
    first = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page")
    # As 1.1.0 wrote it: format 2, and the Reviews list's view with done, the Done window of 1.1.0.
    pinsf.written_in(isolated, json.dumps(sf.pins_of([], [("Core work", "issues", "label=core"), ("Old page reviews", "reviews", "label=page&done=all")])))
    issues_pin, reviews_pin = pf.view_pin(tab), pf.view_pin(tab, "reviews")
    count = tab.locator(cd("page-count"))

    for address in ("/issues?label=core", "/issues?label=core&page=2&spage=3"):
        tab.goto(server.url(address))

        pf.expect_names(pf.section(tab, REST).locator(cd("issue-row")), ["1-keep-the-core-small"])
        expect(issues_pin).to_have_text("Pinned")
        expect(issues_pin).to_have_attribute("data-name", "Core work")
        expect(issues_pin).to_have_attribute("aria-pressed", "true")
        expect(count).to_have_text("the pinned view Core work")

    for address in ("/reviews?label=page&done=all", "/reviews?label=page", "/reviews?done=all&label=page&spage=2"):
        tab.goto(server.url(address))

        rp.expect_shown(pf.section(tab, REST), [first])
        expect(reviews_pin).to_have_text("Pinned")
        expect(reviews_pin).to_have_attribute("data-name", "Old page reviews")
        expect(count).to_have_text("the pinned view Old page reviews")

    tab.goto(server.url("/reviews?label=page&state=all"))

    expect(reviews_pin).to_have_text("Pin this view")
    expect(count).to_have_text("1 review")

    tab.goto(server.url("/"))
    tab.locator(cd("home-list", name="Old page reviews")).locator(cd("list-open")).click()

    tab.wait_for_url(lambda url: urlsplit(url).path == "/reviews" and label_query(url) == ["page"] and "state" not in url)
    expect(reviews_pin).to_have_text("Pinned")

    tab.goto(server.url("/issues?q=keep&page=2&spage=2"))
    expect(issues_pin).to_have_text("Pin this view")
    pin_dialog(tab, "Keep work")

    expect(issues_pin).to_have_text("Pinned")
    assert pf.views_of(server)[-1] == {"name": "Keep work", "page": "issues", "query": "q=keep"}
    assert (pf.pins_held(isolated) or {}).get("format") == 2


def test_the_counts_and_the_empty_words(repo, coduck, note, server, isolated, tab):
    seeded(isolated, {"issues/i1-no-state.md": pf.NO_STATE_ISSUE})
    review = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", cases.P1)
    count = tab.locator(cd("page-count"))
    starred, rest = pf.section(tab, STARRED), pf.section(tab, REST)
    tab.goto(server.url("/issues"))

    pf.expect_sections(tab, [], [H, G, F_, B, A])
    expect(count).to_have_text("7 issues")
    expect(starred).to_have_attribute("data-n", "0")
    expect(starred).to_contain_text("0 issues")
    expect(starred).to_contain_text(cases.NO_STAR)
    pf.expect_pager(tab, STARRED, 1, 1, "none")
    expect(rest).to_contain_text("5 issues")
    pf.expect_pager(tab, REST, 1, 1, "1 to 5 of 5")

    tab.goto(server.url(f"/issues?product={cases.P2}"))

    pf.expect_sections(tab, [], [])
    expect(count).to_have_text("7 issues")
    expect(rest).to_contain_text(cases.NO_MATCH)
    expect(rest).to_have_attribute("data-n", "0")
    pf.expect_pager(tab, REST, 1, 1, "none")
    expect(starred).to_contain_text(cases.NO_STAR)

    pf.star(server, "issues", C)
    state_button(tab, "issues", "closed").click()

    pf.expect_sections(tab, [C], [D])

    state_button(tab, "issues", "open").click()

    pf.expect_sections(tab, [], [])
    expect(starred).to_have_attribute("data-n", "0")
    expect(starred).to_contain_text(cases.NO_STAR)
    expect(rest).to_contain_text(cases.NO_MATCH)
    expect(count).to_have_text("7 issues")

    tab.goto(server.url("/reviews"))

    rp.expect_shown(rest, [review])
    expect(count).to_have_text("1 review")
    expect(starred).to_contain_text("0 reviews")
    expect(starred).to_contain_text(REVIEW_NO_STAR)
    expect(rest).to_contain_text("1 review")

    search(tab).fill("words that no review holds")

    pf.expect_sections(tab, [], [], hook="row")
    expect(rest).to_contain_text(REVIEW_NO_MATCH)
    expect(starred).to_contain_text(REVIEW_NO_STAR)
    expect(count).to_have_text("1 review")


def test_a_products_issues_lead_to_those_in_no_project(server, isolated, tab):
    seeded(isolated)
    stat = tab.locator(cd("product-card", name=cases.P1)).locator(cd("stat", stat="issues"))
    tab.goto(server.url("/products"))

    expect(stat).to_have_attribute("data-n", "3")
    expect(stat).to_have_attribute("href", f"/issues?product={cases.P1}&project=none")
    expect(tab.locator(cd("product-card", name=cases.P2)).locator(cd("stat", stat="issues"))).to_have_attribute("href", f"/issues?product={cases.P2}&project=none")

    stat.click()

    tab.wait_for_url(server.url(f"/issues?product={cases.P1}&project=none"))
    pf.expect_sections(tab, [], [H, B, A])
    assert (pf.chosen(tab, "product"), pf.chosen(tab, "project")) == ([cases.P1], ["none"])

    tab.goto(server.url(f"/products/{cases.P1}"))
    tile = tab.locator(cd("view-tile", view="issues"))

    expect(tile).to_have_attribute("data-n", "3")
    expect(tile).to_have_attribute("href", f"/issues?product={cases.P1}&project=none")

    tile.click()

    tab.wait_for_url(server.url(f"/issues?product={cases.P1}&project=none"))
    pf.expect_sections(tab, [], [H, B, A])
