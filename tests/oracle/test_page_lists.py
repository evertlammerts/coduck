"""The list pattern, on the Issues page of the table in listcases: the bar's states and their counts through the other
filters, the facets with their counts, their find and their clear, the sort menu, the search field, the filters in the
address, and the keys of a list; through the page's data-cd hooks."""

import time
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

import listcases as cases
import pagefixtures as pf
from pagefixtures import cd

CHOICES = "(found) => found.map((el) => [el.dataset.value, el.dataset.n == null ? null : Number(el.dataset.n)])"
DEFAULT = [cases.H, cases.G, cases.F_, cases.B, cases.A]


def expect_rows(page, expected: list[str]) -> None:
    """Waits until Everything else shows exactly these rows, in their order, and Starred none."""
    pf.expect_sections(page, [], expected)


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


def clear(page, facet: str):
    return pf.facets(page).locator(cd("facet-clear", facet=facet))


@pytest.mark.parametrize("case", cases.ISSUES, ids=lambda case: case.query or "default")
def test_the_bar_counts_through_the_other_filters(case, server, isolated, tab):
    cases.seed(isolated)
    chosen = "closed" if "state=closed" in case.query else "all" if "state=all" in case.query else "open"

    tab.goto(server.url(f"/issues{case.query}"))

    expect(state_button(tab, "open")).to_have_attribute("data-n", str(case.open))
    expect(state_button(tab, "closed")).to_have_attribute("data-n", str(case.closed))
    expect(state_button(tab, "all")).to_have_attribute("data-n", str(case.open + case.closed))
    expect(state_button(tab, "open")).to_contain_text("Open")
    expect(state_button(tab, "closed")).to_contain_text("Closed")
    expect(state_button(tab, "all")).to_contain_text("All")
    for value in ("open", "closed", "all"):
        expect(state_button(tab, value)).to_have_attribute("aria-pressed", "true" if value == chosen else "false")
    expect_rows(tab, case.rows)
    expect(pf.section(tab, pf.REST)).to_have_attribute("data-n", str(len(case.rows)))
    if case.empty is not None:
        expect(pf.section(tab, pf.REST)).to_contain_text(case.empty)
    expect(pf.section(tab, pf.STARRED)).to_contain_text(cases.NO_STAR)
    expect(pf.facets(tab).locator(cd("facets-fold"))).to_have_attribute("data-n", str(case.chosen))
    if case.labels is not None:
        pf.expect_facet(tab, "label", list(case.labels.items()))


def test_a_menu_searches_and_counts_its_choices(server, isolated, tab):
    cases.seed(isolated)
    find = pf.facets(tab).locator(cd("facet-find"))
    sort = pf.menu(tab, "sort")
    tab.goto(server.url("/issues"))
    expect_rows(tab, DEFAULT)

    expect(find).to_be_visible()
    expect(find).to_have_attribute("placeholder", "Find a label")
    pf.expect_facet(tab, "label", [("core", 2), ("p1", 2)])

    find.fill("p")

    pf.expect_facet(tab, "label", [("p1", 2)])

    find.fill("zz")

    pf.expect_facet(tab, "label", [])

    find.fill("")
    pf.expect_facet(tab, "product", [(cases.P1, 5)])
    expect(pf.facet_value(tab, "product", cases.P1)).to_contain_text("CoDuck")
    expect(pf.facets(tab).locator(cd("facet", facet="product"))).to_contain_text("Product")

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
    fold = pf.facets(tab).locator(cd("facets-fold"))
    tab.goto(server.url("/issues"))
    expect_rows(tab, DEFAULT)
    expect(fold).to_have_attribute("data-n", "0")
    assert pf.chosen(tab, "label") == []

    pf.facet_value(tab, "label", "core").click()

    expect(pf.facet_value(tab, "label", "core")).to_have_attribute("aria-pressed", "true")
    expect(fold).to_have_attribute("data-n", "1")
    expect_rows(tab, [cases.B, cases.A])

    pf.facet_value(tab, "label", "p1").click()

    expect(pf.facet_value(tab, "label", "p1")).to_have_attribute("aria-pressed", "true")
    expect(fold).to_have_attribute("data-n", "2")
    expect_rows(tab, [cases.B])
    assert pf.chosen(tab, "label") == ["core", "p1"]

    pf.facet_value(tab, "product", cases.P1).click()

    expect(pf.facet_value(tab, "product", cases.P1)).to_have_attribute("aria-pressed", "true")
    expect(fold).to_have_attribute("data-n", "3")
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
    tab.goto(server.url(f"/issues?label=core&product={cases.P1}&sort=created"))
    expect_rows(tab, [cases.B, cases.A])

    expect(clear(tab, "label")).to_have_text("clear")

    clear(tab, "label").click()

    assert pf.chosen(tab, "label") == []
    expect(clear(tab, "label")).to_have_count(0)
    expect_rows(tab, DEFAULT)

    clear(tab, "product").click()

    expect(clear(tab, "product")).to_have_count(0)
    assert pf.chosen(tab, "product") == []
    expect(pf.facets(tab).locator(cd("facet-clear"))).to_have_count(0)

    menu_button(tab, "sort").click()

    expect(pf.menu(tab, "sort")).to_be_visible()
    expect(pf.menu(tab, "sort").locator(cd("ck-clear"))).to_be_hidden()
    assert query(tab) == {"sort": ["created"]}


def test_the_search_field_matches_words(server, isolated, tab):
    cases.seed(isolated)
    search = tab.locator(cd("list-search"))
    tab.goto(server.url("/issues"))
    expect_rows(tab, DEFAULT)
    expect(search).to_have_attribute("placeholder", "Search the issues by title or name, or filter them: label:core no:twin")

    search.fill("label")

    expect_rows(tab, [cases.H, cases.B])
    expect(state_button(tab, "open")).to_have_attribute("data-n", "2")
    expect(state_button(tab, "closed")).to_have_attribute("data-n", "1")
    pf.until(lambda: query(tab) == {"q": ["label"]}, what="the address holding the words")

    search.fill("LABEL menu")

    expect_rows(tab, [cases.B])

    search.fill("8 pause")

    expect_rows(tab, [cases.H])

    search.fill("")

    expect_rows(tab, DEFAULT)
    pf.until(lambda: query(tab) == {}, what="the address without words")


def test_filters_live_in_the_address_across_a_reload(server, isolated, tab):
    cases.seed(isolated)
    search = tab.locator(cd("list-search"))
    tab.goto(server.url("/issues"))
    expect_rows(tab, DEFAULT)

    state_button(tab, "closed").click()

    expect_rows(tab, [cases.D, cases.C])
    pf.until(lambda: query(tab) == {"state": ["closed"]}, what="the address holding the state")

    pf.facet_value(tab, "label", "page").click()
    search.fill("draw")

    expect_rows(tab, [cases.C])
    pf.until(lambda: tab.evaluate("true") and query(tab) == {"state": ["closed"], "label": ["page"], "q": ["draw"]}, what="the address holding every filter")

    tab.reload()

    expect(state_button(tab, "closed")).to_have_attribute("aria-pressed", "true")
    expect(pf.facet_value(tab, "label", "page")).to_have_attribute("aria-pressed", "true")
    expect(search).to_have_value("draw")
    expect_rows(tab, [cases.C])

    tab.goto(server.url("/issues?sort=created"))

    expect(menu_button(tab, "sort")).to_have_text("Sort: Created")
    expect_rows(tab, DEFAULT)


def test_a_label_menu_keeps_what_carries_every_label(server, isolated, tab):
    cases.seed(isolated)
    tab.goto(server.url("/issues?label=core&label=p1"))

    expect_rows(tab, [cases.B])
    expect(tab.locator(cd("issue-row", name=cases.A))).to_have_count(0)
    expect(tab.locator(cd("issue-row", name=cases.H))).to_have_count(0)
    expect(pf.facet_value(tab, "label", "core")).to_have_attribute("aria-pressed", "true")
    expect(pf.facet_value(tab, "label", "p1")).to_have_attribute("aria-pressed", "true")
    pf.expect_facet(tab, "label", [("core", 2), ("p1", 2)])

    pf.facet_value(tab, "label", "core").click()

    expect_rows(tab, [cases.H, cases.B])
    assert pf.chosen(tab, "label") == ["p1"]


def test_j_k_enter_slash_and_n(server, isolated, tab):
    cases.seed(isolated)
    search = tab.locator(cd("list-search"))
    first = tab.locator(cd("issue-row", name=cases.H))
    second = tab.locator(cd("issue-row", name=cases.G))
    tab.goto(server.url("/issues"))
    expect_rows(tab, DEFAULT)

    tab.keyboard.press("j")

    expect(first).to_have_attribute("aria-current", "true")

    tab.keyboard.press("j")

    expect(second).to_have_attribute("aria-current", "true")
    expect(first).not_to_have_attribute("aria-current", "true")

    tab.keyboard.press("k")

    expect(first).to_have_attribute("aria-current", "true")

    tab.keyboard.press("Enter")

    tab.wait_for_url(server.url(f"/issues/{cases.H}"))

    tab.go_back()
    expect_rows(tab, DEFAULT)
    tab.keyboard.press("/")

    expect(search).to_be_focused()

    tab.keyboard.type("nj")

    expect(search).to_have_value("nj")
    expect(pf.dialog(tab, "new-issue")).to_have_count(0)

    search.fill("")
    tab.locator(cd("page-title")).click()
    tab.keyboard.press("n")

    expect(pf.dialog(tab, "new-issue")).to_be_visible()
