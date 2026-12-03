"""Rules 125 and 60: the Reviews list from the state repository. A row shows the state, the title and the id, the
product's pill, the author, the chips of the review's first two projects and a count of the rest, branch into base,
the labels, a line Part of with the issues that name it, and says so when its clone is missing. The search field and
the bar's menus Product, Project and Labels filter the rows, each with its own search and counts, and live in the
address across a reload. In a section, two or more reviews whose first project is one, by the order of names, stand
together under it. The bar keeps an open menu, its words and the focus through a redraw. Driven through the data-cd
hooks."""

from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

HEAD_PROJECT = "2-head-of-a-review"
LIST_PROJECT = "10-list-of-reviews"
TREE_PROJECT = "11-tree-of-files"
SERVER_PROJECT = "12-server-rows"
COUNTS_PROJECT = "13-thread-counts"
GROUP_ISSUE = "3-group-the-rows"
COUNT_ISSUE = "4-count-the-threads"
PROJECTS = {
    f"projects/{HEAD_PROJECT}.md": sf.project("Head of a review"),
    f"projects/{LIST_PROJECT}.md": sf.project("List of reviews"),
    f"projects/{TREE_PROJECT}.md": sf.project("Tree of files"),
    f"projects/{SERVER_PROJECT}.md": sf.project("Server rows"),
    f"projects/{COUNTS_PROJECT}.md": sf.project("Thread counts", issues=[COUNT_ISSUE]),
    f"issues/{GROUP_ISSUE}.md": sf.issue("Group the rows by project", state="todo"),
    f"issues/{COUNT_ISSUE}.md": sf.issue("Count the threads of a row", state="todo"),
}
SESSION = "list-session"


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


def four_reviews(repo, coduck, note, isolated) -> tuple[pf.State, list[str]]:
    """Four open reviews of the demo repo. The first, of CoDuck with the labels page and bug, is named by three projects
    and an issue; the second, of CoDuck's server with the label server, by one project; the third, of CoDuck with the
    label page, by an issue that a project holds; the fourth, opened by another session, by nothing."""
    state = rp.seeded(isolated, PROJECTS)
    first = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page", "-l", "bug")
    second, _ = rp.branch_review(repo, coduck, note, "server-rows", "Answer the rows from the server", "-p", rp.SERVER_PRODUCT, "-l", "server")
    third, _ = rp.branch_review(repo, coduck, note, "count-threads", "Count the open threads", "-l", "page")
    worktree = g.branch_worktree(repo, "fold-done", {"fold-done.txt": "fold\n"}, "Fold the done reviews")
    fourth = coduck.opened(coduck(worktree, "-n", SESSION, "open", note("# Fold the done reviews\n\nThe done section folds.\n")))
    state.commit(
        {
            f"projects/{HEAD_PROJECT}.md": sf.project("Head of a review", reviews=[first]),
            f"projects/{LIST_PROJECT}.md": sf.project("List of reviews", reviews=[first]),
            f"projects/{TREE_PROJECT}.md": sf.project("Tree of files", reviews=[first]),
            f"projects/{SERVER_PROJECT}.md": sf.project("Server rows", reviews=[second]),
            f"issues/{GROUP_ISSUE}.md": sf.issue("Group the rows by project", state="todo", reviews=[first]),
            f"issues/{COUNT_ISSUE}.md": sf.issue("Count the threads of a row", state="todo", reviews=[third]),
        }
    )
    return state, [first, second, third, fourth]


def test_rows_show_product_projects_and_labels(repo, coduck, note, server, isolated, tab):
    _, (first, second, third, fourth) = four_reviews(repo, coduck, note, isolated)
    one, two, three, four = (rp.row(tab, name) for name in (first, second, third, fourth))

    tab.goto(server.url("/"))

    rp.expect_shown(rp.section(tab, "open"), [first, second, third, fourth])
    expect(one.locator(cd("status"))).to_have_attribute("data-status", "needs-input")
    expect(one).to_contain_text(g.TITLE)
    expect(one.locator(cd("num"))).to_have_text("1")
    expect(one.locator(f'a[href="/reviews/{first}"]').first).to_be_visible()
    expect(one.locator(cd("product-pill"))).to_have_text("CoDuck")
    expect(one.locator(cd("product-pill"))).to_have_attribute("href", f"/products/{rp.PRODUCT}")
    expect(one.locator(cd("author"))).to_contain_text(rp.AGENT)
    expect(one.locator(cd("author")).locator('[title="Agent"]')).to_have_count(1)
    pf.expect_names(one.locator(cd("project-ref")), [HEAD_PROJECT, LIST_PROJECT])
    expect(one.locator(cd("project-more"))).to_have_text("+1")
    expect(one).to_contain_text("feature")
    pf.expect_attrs(one.locator(cd("label")), "data-label", ["page", "bug"])
    expect(one.locator(cd("label", label="bug"))).to_have_attribute("data-stray", "1")
    expect(one.locator(cd("label", label="page"))).not_to_have_attribute("data-stray", "1")
    part = one.locator(cd("row-part"))
    expect(part).to_contain_text("Part of")
    pf.expect_names(part.locator(cd("issue-ref")), [GROUP_ISSUE])

    expect(two.locator(cd("product-pill"))).to_have_text("CoDuck's server")
    expect(two.locator(cd("label", label="server"))).not_to_have_attribute("data-stray", "1")
    pf.expect_names(two.locator(cd("project-ref")), [SERVER_PROJECT])
    expect(two.locator(cd("project-more"))).to_have_count(0)
    expect(two.locator(cd("row-part"))).to_have_count(0)

    pf.expect_names(three.locator(cd("project-ref")), [COUNTS_PROJECT])
    pf.expect_names(three.locator(cd("row-part")).locator(cd("issue-ref")), [COUNT_ISSUE])

    expect(four.locator(cd("author"))).to_contain_text(SESSION)
    expect(four.locator(cd("project-ref"))).to_have_count(0)
    expect(four.locator(cd("label"))).to_have_count(0)
    expect(four.locator(cd("row-part"))).to_have_text("No issue or project names it")
    expect(tab.locator(cd("project-group"))).to_have_count(0)


def test_filters_by_product_project_and_labels(repo, coduck, note, server, isolated, tab):
    _, (first, second, third, fourth) = four_reviews(repo, coduck, note, isolated)
    every = [first, second, third, fourth]
    rows = rp.section(tab, "open")
    count = pf.bar(tab, "reviews").locator(cd("bar-count"))
    product, project, labels = pf.menu(tab, "product"), pf.menu(tab, "project"), pf.menu(tab, "labels")
    tab.goto(server.url("/"))
    rp.expect_shown(rows, every)
    expect(count).to_have_text("4 reviews")

    rp.bar_menu(tab, "product").click()

    rp.expect_choices(product, [(rp.PRODUCT, 3), (rp.SERVER_PRODUCT, 1)])

    pf.choice(product, rp.SERVER_PRODUCT).click()

    expect(product).to_have_count(0)
    rp.expect_shown(rows, [second])
    expect(count).to_have_text("1 review")
    expect(rp.bar_menu(tab, "product")).to_have_text("CoDuck's server")
    pf.until(lambda: query(tab) == {"product": [rp.SERVER_PRODUCT]}, what="the address holding the product")

    rp.bar_menu(tab, "project").click()

    rp.expect_choices(project, [("none", 0), (HEAD_PROJECT, 0), (LIST_PROJECT, 0), (SERVER_PROJECT, 1), (COUNTS_PROJECT, 0), (TREE_PROJECT, 0)])
    expect(pf.choice(project, "none")).to_contain_text("Named by no issue or project")

    tab.keyboard.press("Escape")
    rp.bar_menu(tab, "product").click()
    product.locator(cd("ck-clear")).click()

    rp.expect_shown(rows, every)

    rp.bar_menu(tab, "project").click()
    rp.expect_choices(project, [("none", 1), (HEAD_PROJECT, 1), (LIST_PROJECT, 1), (SERVER_PROJECT, 1), (COUNTS_PROJECT, 1), (TREE_PROJECT, 1)])
    pf.choice(project, COUNTS_PROJECT).click()

    rp.expect_shown(rows, [third])
    expect(rp.bar_menu(tab, "project")).to_have_text("Thread counts")
    pf.until(lambda: query(tab) == {"project": [COUNTS_PROJECT]}, what="the address holding the project")

    rp.bar_menu(tab, "project").click()
    project.locator(cd("ck-clear")).click()
    rp.bar_menu(tab, "labels").click()

    rp.expect_choices(labels, [("page", 2), ("bug", 1), ("server", 1)])

    pf.choice(labels, "page").click()

    expect(labels).to_be_visible()
    rp.expect_shown(rows, [first, third])

    pf.choice(labels, "bug").click()

    rp.expect_shown(rows, [first])
    expect(rp.bar_menu(tab, "labels")).to_have_text("Labels 2")
    pf.until(lambda: query(tab) == {"label": ["page", "bug"]}, what="the address holding both labels")

    labels.locator(cd("ck-clear")).click()
    rp.bar_menu(tab, "project").click()
    pf.choice(project, "none").click()

    rp.expect_shown(rows, [fourth])
    pf.until(lambda: query(tab) == {"project": ["none"]}, what="the address holding the reviews nothing names")


def test_filters_live_in_the_address_across_a_reload(repo, coduck, note, server, isolated, tab):
    _, (first, _second, third, _fourth) = four_reviews(repo, coduck, note, isolated)
    rows = rp.section(tab, "open")
    search = tab.locator(cd("list-search"))

    tab.goto(server.url(f"/?product={rp.PRODUCT}&label=page"))

    rp.expect_shown(rows, [first, third])
    expect(rp.bar_menu(tab, "product")).to_have_text("CoDuck")
    expect(rp.bar_menu(tab, "product")).to_have_attribute("aria-pressed", "true")
    expect(rp.bar_menu(tab, "labels")).to_have_text("page")

    search.fill("threads")

    rp.expect_shown(rows, [third])
    pf.until(lambda: query(tab) == {"product": [rp.PRODUCT], "label": ["page"], "q": ["threads"]}, what="the address holding every filter")

    tab.reload()

    expect(search).to_have_value("threads")
    rp.expect_shown(rows, [third])
    expect(rp.bar_menu(tab, "labels")).to_have_text("page")

    tab.goto(server.url(f"/?project={LIST_PROJECT}"))

    rp.expect_shown(rows, [first])
    expect(rp.bar_menu(tab, "project")).to_have_text("List of reviews")


def test_the_search_matches_title_id_author_branch_product_and_project(repo, coduck, note, server, isolated, tab):
    _, (first, second, third, fourth) = four_reviews(repo, coduck, note, isolated)
    rows = rp.section(tab, "open")
    search = tab.locator(cd("list-search"))
    tab.goto(server.url("/"))
    rp.expect_shown(rows, [first, second, third, fourth])

    for words, found in (("fold", [fourth]), ("3", [third]), (SESSION, [fourth]), ("server-rows", [second]), ("CoDuck's server", [second]), ("tree of files", [first]), ("", [first, second, third, fourth])):
        search.fill(words)

        rp.expect_shown(rows, found)
    pf.until(lambda: query(tab) == {}, what="the address without words")


def test_a_review_in_two_projects_groups_under_the_first(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated, {f"projects/{HEAD_PROJECT}.md": sf.project("Head of a review"), f"projects/{LIST_PROJECT}.md": sf.project("List of reviews")})
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "server-rows", "Answer the rows from the server")
    third, _ = rp.branch_review(repo, coduck, note, "count-threads", "Count the open threads")
    fourth, _ = rp.branch_review(repo, coduck, note, "fold-done", "Fold the done reviews")
    state.commit({f"projects/{LIST_PROJECT}.md": sf.project("List of reviews", reviews=[first, third, fourth]), f"projects/{HEAD_PROJECT}.md": sf.project("Head of a review", reviews=[first, second])})
    head, listed = rp.group(tab, "open", HEAD_PROJECT), rp.group(tab, "open", LIST_PROJECT)

    tab.goto(server.url("/"))

    rp.expect_shown(head, [first, second])
    rp.expect_shown(listed, [third, fourth])
    expect(rp.row(tab, first)).to_have_count(1)
    pf.expect_names(head.locator(cd("row", name=first)).locator(cd("project-ref")), [LIST_PROJECT])
    expect(head.locator(cd("project-ref", name=HEAD_PROJECT)).first).to_be_visible()
    expect(head.locator(cd("row")).locator(cd("project-ref", name=HEAD_PROJECT))).to_have_count(0)

    state.commit({f"projects/{HEAD_PROJECT}.md": sf.project("Head of a review", reviews=[second])})

    rp.expect_shown(listed, [first, third, fourth])
    expect(head).to_have_count(0)
    expect(rp.row(tab, second)).to_be_visible()
    rp.expect_shown(rp.section(tab, "open"), [first, second, third, fourth])


def test_a_row_of_a_review_whose_clone_is_missing_says_so(repo, coduck, note, server, tab, tmp_path):
    first = rp.opened(coduck, repo.worktree, note)
    other = g.make_repo(tmp_path / "elsewhere", "other")
    second = rp.opened(coduck, other.worktree, note, "# Keep the other checkout\n\nIt moves later.\n")
    rp.move_away(other, tmp_path)

    tab.goto(server.url("/"))

    rp.expect_shown(rp.section(tab, "open"), [first, second])
    expect(rp.row(tab, second).locator(cd("clone-missing"))).to_be_visible()
    expect(rp.row(tab, first).locator(cd("clone-missing"))).to_have_count(0)


def test_a_redraw_keeps_an_open_filter_menu_its_words_and_the_focus(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note)
    second, _ = rp.branch_review(repo, coduck, note, "server-rows", "Answer the rows from the server")
    labels = pf.menu(tab, "labels")
    find = labels.locator(cd("ck-find"))
    tab.goto(server.url("/"))
    rp.expect_shown(rp.section(tab, "open"), [first, second])
    rp.bar_menu(tab, "labels").click()
    find.fill("pa")
    expect(labels.locator(cd("ck-choice"))).to_have_count(0)

    coduck.ok(repo.worktree, "label", "page")

    expect(rp.row(tab, first).locator(cd("label", label="page"))).to_be_visible()
    rp.expect_choices(labels, [("page", 1)])
    expect(labels).to_be_visible()
    expect(find).to_be_focused()
    expect(find).to_have_value("pa")
