"""The list pattern, on the Issues page of the table in listcases: the bar's states and their counts through the other
filters, its menus with their search, their counts and their Clear, the search field, the filters in the address,
and the keys of a list; through the page's data-cd hooks."""

import time
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

import listcases as cases
import pagefixtures as pf
from pagefixtures import cd

GROUPS = "(found) => found.map((g) => [g.dataset.group, Array.from(g.querySelectorAll('[data-cd=issue-row]'), (r) => r.dataset.name)])"
CHOICES = "(found) => found.map((el) => [el.dataset.value, el.dataset.n == null ? null : Number(el.dataset.n)])"
DEFAULT = [("in progress", [cases.B]), ("todo", [cases.A]), ("paused", [cases.H])]


def expect_groups(page, expected: list[tuple[str, list[str]]], timeout: float = 10) -> None:
    """Waits until the page shows exactly these groups, each with exactly these rows, in their order."""
    want = [(group, list(names)) for group, names in expected]
    last: list = []
    deadline = time.monotonic() + timeout
    while True:
        last = [(group, names) for group, names in page.locator(cd("list-group")).evaluate_all(GROUPS)]
        if last == want:
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"the groups are {last}, not {want}")
        time.sleep(0.05)


def expect_choices(menu, expected: list[tuple[str, int | None]], timeout: float = 10) -> None:
    """Waits until the open menu offers exactly these choices, each with its count, in their order."""
    last: list = []
    deadline = time.monotonic() + timeout
    while True:
        last = [(value, n) for value, n in menu.locator(cd("ck-choice")).evaluate_all(CHOICES)]
        if last == list(expected):
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"the choices are {last}, not {list(expected)}")
        time.sleep(0.05)


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


def menu_button(page, which: str):
    return pf.bar(page, "issues").locator(cd("bar-menu", menu=which))


def state_button(page, which: str):
    return pf.bar(page, "issues").locator(cd("bar-state", value=which))


@pytest.mark.parametrize("case", cases.ISSUES, ids=lambda case: case.query or "default")
def test_the_bar_counts_through_the_other_filters(case, server, isolated, tab):
    cases.seed(isolated)
    chosen = "closed" if "state=closed" in case.query else "open"
    other = "open" if chosen == "closed" else "closed"

    tab.goto(server.url(f"/issues{case.query}"))

    expect(state_button(tab, "open")).to_have_attribute("data-n", str(case.open))
    expect(state_button(tab, "closed")).to_have_attribute("data-n", str(case.closed))
    expect(state_button(tab, "open")).to_contain_text("Open")
    expect(state_button(tab, "closed")).to_contain_text("Closed")
    expect(state_button(tab, chosen)).to_have_attribute("aria-pressed", "true")
    expect(state_button(tab, other)).to_have_attribute("aria-pressed", "false")
    expect_groups(tab, case.groups)
    for group, names in case.groups:
        expect(tab.locator(cd("list-group", group=group))).to_have_attribute("data-n", str(len(names)))
    if case.empty is not None:
        expect(tab.locator(cd("empty"))).to_have_text(case.empty)
    expect(menu_button(tab, "labels")).to_have_text(case.labels_button)
    if case.labels is not None:
        menu_button(tab, "labels").click()
        expect_choices(pf.menu(tab, "labels"), list(case.labels.items()))


def test_a_menu_searches_and_counts_its_choices(server, isolated, tab):
    cases.seed(isolated)
    labels = pf.menu(tab, "labels")
    product = pf.menu(tab, "product")
    sort = pf.menu(tab, "sort")
    tab.goto(server.url("/issues"))
    expect_groups(tab, DEFAULT)

    menu_button(tab, "labels").click()

    expect(labels).to_be_visible()
    expect(labels).to_contain_text("Filter by label")
    expect(labels.locator(cd("ck-find"))).to_be_focused()
    expect(labels.locator(cd("ck-find"))).to_have_attribute("placeholder", "Filter labels")
    expect_choices(labels, [("core", 2), ("p1", 2)])

    labels.locator(cd("ck-find")).fill("p")

    expect_choices(labels, [("p1", 2)])

    labels.locator(cd("ck-find")).fill("zz")

    expect(labels.locator(cd("ck-choice"))).to_have_count(0)
    expect(labels.locator(cd("ck-none"))).to_have_text("Nothing matches.")

    tab.keyboard.press("Escape")
    expect(labels).to_have_count(0)
    menu_button(tab, "product").click()

    expect(product).to_contain_text("Filter by product")
    expect_choices(product, [(cases.P1, 3), (cases.P2, 0)])
    expect(pf.choice(product, cases.P1)).to_contain_text("CoDuck")
    expect(pf.choice(product, cases.P2)).to_contain_text("CoDuck's server")

    product.locator(cd("ck-find")).fill("server")

    expect_choices(product, [(cases.P2, 0)])

    tab.keyboard.press("Escape")
    menu_button(tab, "sort").click()

    expect(sort).to_contain_text("Sort by")
    expect(sort.locator(cd("ck-find"))).to_have_count(0)
    expect_choices(sort, [("activity", None), ("created", None)])
    expect(pf.choice(sort, "activity")).to_contain_text("Latest activity")
    expect(pf.choice(sort, "activity")).to_have_attribute("aria-checked", "true")
    expect(pf.choice(sort, "created")).to_contain_text("Created")
    expect(pf.choice(sort, "created")).to_have_attribute("aria-checked", "false")


def test_a_multi_menu_stays_open_and_its_button_says_the_choice(server, isolated, tab):
    cases.seed(isolated)
    labels = pf.menu(tab, "labels")
    button = menu_button(tab, "labels")
    tab.goto(server.url("/issues"))
    expect_groups(tab, DEFAULT)
    expect(button).to_have_text("Labels")
    expect(button).to_have_attribute("aria-pressed", "false")

    button.click()
    pf.choice(labels, "core").click()

    expect(labels).to_be_visible()
    expect(button).to_have_text("core")
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(pf.choice(labels, "core")).to_have_attribute("aria-checked", "true")
    expect_groups(tab, [("in progress", [cases.B]), ("todo", [cases.A])])

    pf.choice(labels, "p1").click()

    expect(labels).to_be_visible()
    expect(button).to_have_text("Labels 2")
    expect(pf.choice(labels, "p1")).to_have_attribute("aria-checked", "true")
    expect_groups(tab, [("in progress", [cases.B])])

    tab.keyboard.press("Escape")

    expect(labels).to_have_count(0)
    expect(button).to_have_text("Labels 2")

    menu_button(tab, "product").click()
    pf.choice(pf.menu(tab, "product"), cases.P1).click()

    expect(pf.menu(tab, "product")).to_have_count(0)
    expect(menu_button(tab, "product")).to_have_text("CoDuck")
    expect(menu_button(tab, "product")).to_have_attribute("aria-pressed", "true")
    expect(menu_button(tab, "sort")).to_have_text("Sort: Latest activity")
    expect(menu_button(tab, "sort")).to_have_attribute("aria-pressed", "false")

    menu_button(tab, "sort").click()
    pf.choice(pf.menu(tab, "sort"), "created").click()

    expect(pf.menu(tab, "sort")).to_have_count(0)
    expect(menu_button(tab, "sort")).to_have_text("Sort: Created")
    expect(menu_button(tab, "sort")).to_have_attribute("aria-pressed", "true")
    assert query(tab) == {"product": [cases.P1], "label": ["core", "p1"], "sort": ["created"]}


def test_clear_goes_back_to_the_default(server, isolated, tab):
    cases.seed(isolated)
    labels = pf.menu(tab, "labels")
    product = pf.menu(tab, "product")
    tab.goto(server.url(f"/issues?label=core&product={cases.P1}&sort=created"))
    expect_groups(tab, [("in progress", [cases.B]), ("todo", [cases.A])])

    menu_button(tab, "labels").click()

    expect(labels.locator(cd("ck-clear"))).to_have_text("Clear")

    labels.locator(cd("ck-clear")).click()

    expect(labels).to_have_count(0)
    expect(menu_button(tab, "labels")).to_have_text("Labels")
    expect(menu_button(tab, "labels")).to_have_attribute("aria-pressed", "false")
    expect_groups(tab, DEFAULT)

    menu_button(tab, "product").click()
    product.locator(cd("ck-clear")).click()

    expect(product).to_have_count(0)
    expect(menu_button(tab, "product")).to_have_text("Product")
    expect(menu_button(tab, "product")).to_have_attribute("aria-pressed", "false")

    menu_button(tab, "labels").click()

    expect(labels).to_be_visible()
    expect(labels.locator(cd("ck-clear"))).to_be_hidden()

    tab.keyboard.press("Escape")
    menu_button(tab, "sort").click()

    expect(pf.menu(tab, "sort")).to_be_visible()
    expect(pf.menu(tab, "sort").locator(cd("ck-clear"))).to_be_hidden()
    assert query(tab) == {"sort": ["created"]}


def test_the_search_field_matches_words(server, isolated, tab):
    cases.seed(isolated)
    search = tab.locator(cd("list-search"))
    tab.goto(server.url("/issues"))
    expect_groups(tab, DEFAULT)
    expect(search).to_have_attribute("placeholder", "Search the issues in no project by title or name")

    search.fill("label")

    expect_groups(tab, [("in progress", [cases.B]), ("paused", [cases.H])])
    expect(state_button(tab, "open")).to_have_attribute("data-n", "2")
    expect(state_button(tab, "closed")).to_have_attribute("data-n", "1")
    pf.until(lambda: query(tab) == {"q": ["label"]}, what="the address holding the words")

    search.fill("LABEL menu")

    expect_groups(tab, [("in progress", [cases.B])])

    search.fill("8 pause")

    expect_groups(tab, [("paused", [cases.H])])

    search.fill("")

    expect_groups(tab, DEFAULT)
    pf.until(lambda: query(tab) == {}, what="the address without words")


def test_filters_live_in_the_address_across_a_reload(server, isolated, tab):
    cases.seed(isolated)
    labels = pf.menu(tab, "labels")
    search = tab.locator(cd("list-search"))
    tab.goto(server.url("/issues"))
    expect_groups(tab, DEFAULT)

    state_button(tab, "closed").click()

    expect_groups(tab, [("complete", [cases.C]), ("cancelled", [cases.D])])
    pf.until(lambda: query(tab) == {"state": ["closed"]}, what="the address holding the state")

    menu_button(tab, "labels").click()
    pf.choice(labels, "page").click()
    tab.keyboard.press("Escape")
    search.fill("draw")

    expect_groups(tab, [("complete", [cases.C])])
    pf.until(lambda: query(tab) == {"state": ["closed"], "label": ["page"], "q": ["draw"]}, what="the address holding every filter")

    tab.reload()

    expect(state_button(tab, "closed")).to_have_attribute("aria-pressed", "true")
    expect(menu_button(tab, "labels")).to_have_text("page")
    expect(search).to_have_value("draw")
    expect_groups(tab, [("complete", [cases.C])])

    tab.goto(server.url("/issues?sort=created"))

    expect(menu_button(tab, "sort")).to_have_text("Sort: Created")
    expect_groups(tab, DEFAULT)


def test_a_label_menu_keeps_what_carries_every_label(server, isolated, tab):
    cases.seed(isolated)
    labels = pf.menu(tab, "labels")
    tab.goto(server.url("/issues?label=core&label=p1"))

    expect_groups(tab, [("in progress", [cases.B])])
    expect(tab.locator(cd("issue-row", name=cases.A))).to_have_count(0)
    expect(tab.locator(cd("issue-row", name=cases.H))).to_have_count(0)

    menu_button(tab, "labels").click()

    expect(pf.choice(labels, "core")).to_have_attribute("aria-checked", "true")
    expect(pf.choice(labels, "p1")).to_have_attribute("aria-checked", "true")
    expect_choices(labels, [("core", 2), ("p1", 2)])

    pf.choice(labels, "core").click()

    expect_groups(tab, [("in progress", [cases.B]), ("paused", [cases.H])])
    expect(menu_button(tab, "labels")).to_have_text("p1")


def test_j_k_enter_slash_and_n(server, isolated, tab):
    cases.seed(isolated)
    search = tab.locator(cd("list-search"))
    first = tab.locator(cd("issue-row", name=cases.B))
    second = tab.locator(cd("issue-row", name=cases.A))
    tab.goto(server.url("/issues"))
    expect_groups(tab, DEFAULT)

    tab.keyboard.press("j")

    expect(first).to_have_attribute("aria-current", "true")

    tab.keyboard.press("j")

    expect(second).to_have_attribute("aria-current", "true")
    expect(first).not_to_have_attribute("aria-current", "true")

    tab.keyboard.press("k")

    expect(first).to_have_attribute("aria-current", "true")

    tab.keyboard.press("Enter")

    tab.wait_for_url(server.url(f"/issues/{cases.B}"))

    tab.go_back()
    expect_groups(tab, DEFAULT)
    tab.keyboard.press("/")

    expect(search).to_be_focused()

    tab.keyboard.type("nj")

    expect(search).to_have_value("nj")
    expect(pf.dialog(tab, "new-issue")).to_have_count(0)

    search.fill("")
    tab.locator(cd("page-title")).click()
    tab.keyboard.press("n")

    expect(pf.dialog(tab, "new-issue")).to_be_visible()
