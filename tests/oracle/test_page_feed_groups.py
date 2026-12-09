"""Rule 151e: in the feed of the top bar, reviews that belong to no project stand together in a group of their product,
headed by the product's title, as reviews of one project do in the group of their first project, by the same rule:
two or more of a section, the group where its first review would stand. The Reviews list has no groups, rule 181. A
review put in a project moves from its product's group into the project's, in place. Driven through the data-cd
hooks."""

import time

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

DOCS = "3-duck-docs"
GROUPS = "[data-cd=menu-project-group]"
ROWS = "[data-cd=menu-row]"
# The groups and the loose rows of a section of the feed in their order: a group as what it is of, a project by its
# name or a product as "product NAME", with the reviews of its rows; a loose row as its review.
LAYOUT = """(found, [groups, rows]) => found
  .filter((el) => el.matches(groups) || !el.closest(groups))
  .map((el) => (el.matches(groups)
    ? [el.dataset.product != null ? `product ${el.dataset.product}` : el.dataset.project, [...el.querySelectorAll(rows)].map((row) => row.dataset.name)]
    : el.dataset.name))"""


def feed_section(panel, which: str):
    return panel.locator(cd("menu-group", group=which))


def layout(scope) -> list:
    return scope.locator(f"{ROWS}, {GROUPS}").evaluate_all(LAYOUT, [GROUPS, ROWS])


def unordered(items: list) -> list:
    return sorted(((item[0], sorted(item[1])) if isinstance(item, list | tuple) else (item, []) for item in items), key=str)


def expect_layout(scope, expected: list) -> None:
    """Waits until the section shows exactly these groups, each with these reviews, and these loose rows, in any
    order."""
    deadline = time.monotonic() + 10
    while (found := unordered(layout(scope))) != unordered(expected):
        if time.monotonic() > deadline:
            raise AssertionError(f"the layout is {found}, not {unordered(expected)}")
        time.sleep(0.1)


def opened(repo, coduck, note, branch: str, *options: str) -> str:
    name, _ = rp.branch_review(repo, coduck, note, branch, f"Add {branch}", *options)
    return name


def test_the_feed_groups_reviews_without_a_project_by_product(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, {f"projects/{DOCS}.md": sf.project("Duck docs")})
    coduck_one, coduck_two = opened(repo, coduck, note, "first"), opened(repo, coduck, note, "second")
    lone = opened(repo, coduck, note, "server-alone", "-p", rp.SERVER_PRODUCT)
    docs_one, docs_two = opened(repo, coduck, note, "docs-one", "-i", DOCS), opened(repo, coduck, note, "docs-two", "-i", DOCS)
    ready = {}
    for branch in ("ready-one", "ready-two"):
        name, worktree = rp.branch_review(repo, coduck, note, branch, f"Add {branch}")
        server.post_all(name, "approve").expect_ok()
        g.pushed(worktree)
        coduck.ok(worktree, "review", "ready")
        ready[branch] = name
    tab.goto(server.url("/reviews"))
    rp.expect_shown(pf.section(tab, pf.REST), [coduck_one, coduck_two, lone, docs_one, docs_two, *ready.values()])

    panel = pf.open_feed(tab)

    expect_layout(feed_section(panel, "open"), [(f"product {rp.PRODUCT}", [coduck_one, coduck_two]), lone, (DOCS, [docs_one, docs_two])])
    expect_layout(feed_section(panel, "ready"), [(f"product {rp.PRODUCT}", list(ready.values()))])
    by_product = feed_section(panel, "open").locator(f'{GROUPS}[data-product="{rp.PRODUCT}"]')
    expect(by_product.locator(cd("menu-project-heading"))).to_have_text("CoDuck")
    assert by_product.evaluate("(el) => !el.hasAttribute('data-project')")
    expect(feed_section(panel, "open").locator(f'{GROUPS}[data-project="{DOCS}"] {cd("menu-project-heading")}')).to_have_text(DOCS)
    expect(feed_section(panel, "open").locator(cd("menu-count"))).to_have_text("5")
    expect(tab.locator(cd("project-group"))).to_have_count(0)


def test_a_review_put_in_a_project_moves_from_its_products_group_in_place(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, {f"projects/{DOCS}.md": sf.project("Duck docs")})
    first, second, third = (opened(repo, coduck, note, branch) for branch in ("first", "second", "third"))
    docs_one, docs_two = opened(repo, coduck, note, "docs-one", "-i", DOCS), opened(repo, coduck, note, "docs-two", "-i", DOCS)
    tab.goto(server.url("/reviews"))
    rp.expect_shown(pf.section(tab, pf.REST), [first, second, third, docs_one, docs_two])
    panel = pf.open_feed(tab)
    expect_layout(feed_section(panel, "open"), [(f"product {rp.PRODUCT}", [first, second, third]), (DOCS, [docs_one, docs_two])])
    tab.evaluate("() => { window.feedBefore = document.querySelector('[data-cd=menu-panel]'); }")

    coduck.ok(repo.worktree, "project", "add", DOCS, "reviews", first)

    expect_layout(feed_section(panel, "open"), [(f"product {rp.PRODUCT}", [second, third]), (DOCS, [docs_one, docs_two, first])])
    assert tab.evaluate("() => document.querySelector('[data-cd=menu-panel]') === window.feedBefore")

    coduck.ok(repo.worktree, "project", "add", DOCS, "reviews", second)

    expect_layout(feed_section(panel, "open"), [third, (DOCS, [docs_one, docs_two, first, second])])
    expect(panel).to_be_visible()
    assert tab.evaluate("() => document.querySelector('[data-cd=menu-panel]') === window.feedBefore")
