"""The inbox: every issue in the state inbox, the newest reported first, by product or in one list; the facets that
narrow it, each counted without its own choice; the preview of the issue chosen; Accept and Cancel, which select the
next issue, and the undo of the last of them; a label, a project and a parent added from the preview; reporting an
issue; the keys; and the address that keeps the facets and the issue; through the page's data-cd hooks."""

from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

FILE = {issue.name: issue.file for issue in pf.ISSUES}
FEED = "1-the-feed-forgets-its-scroll"
PIN = "2-a-pin-of-a-closed-project"
SEARCH = "3-search-misses-capitals"
COG = "4-the-cog-counts-twice"
README = "5-duckling-needs-a-readme"
GONE = "6-an-issue-of-a-product-that-is-gone"
TOAST = "7-the-toast-hides-the-undo"
CASE = "8-names-in-addresses-ignore-case"
# The inbox by product, in the order of the products and then those of no product, each the newest first.
BY_PRODUCT = [("1-coduck", [TOAST, COG, PIN, FEED]), ("2-coduck", [CASE, SEARCH]), ("3-duckling", [README]), ("", [GONE])]
GROUPED = [name for _, names in BY_PRODUCT for name in names]


def rows(page):
    return page.locator(cd("inbox-row"))


def row(page, name: str):
    return page.locator(cd("inbox-row", name=name))


def preview(page):
    return page.locator(cd("preview"))


def facet(page, which: str):
    return page.locator(cd("facet", facet=which))


def value(page, which: str, chosen: str):
    return facet(page, which).locator(cd("facet-value", value=chosen))


def counts(page, which: str) -> dict[str, str]:
    """The values of a facet with their counts."""
    found = facet(page, which).locator(cd("facet-value")).evaluate_all("(found) => found.map((el) => [el.dataset.value, el.dataset.n])")
    return dict(found)


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


def selected(page, name: str) -> None:
    expect(row(page, name)).to_have_attribute("aria-current", "true")
    expect(page.locator(cd("inbox-row") + '[aria-current="true"]')).to_have_count(1)
    expect(preview(page)).to_have_attribute("data-name", name)


def with_state(name: str, state: str) -> str:
    return FILE[name].replace("state: inbox\n", f"state: {state}\n")


def test_lists_every_inbox_issue_newest_first(server, example_state, tab):
    tab.goto(server.url("/inbox?group=off"))

    expect(tab.locator(cd("page-title"))).to_have_text("Inbox")
    expect(tab.locator(cd("page-count"))).to_have_text("8 issues that nobody has triaged yet, across all products")
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    expect(tab.locator(cd("list-count"))).to_have_attribute("data-n", "8")
    expect(tab.locator(cd("list-count"))).to_contain_text("8 issues")
    expect(tab.locator(cd("list-count"))).to_contain_text("1 in a project")
    expect(row(tab, PIN)).to_contain_text("A pin of a closed project stays bold")
    expect(row(tab, PIN).locator(cd("project-ref", name="2-pins-on-the-box"))).to_have_count(1)
    expect(row(tab, "i1-no-state")).to_have_count(0)
    expect(tab.locator(cd("active-filters"))).to_have_text("No filter: every issue in the inbox, of every product. The facets on the left narrow it, and the address keeps what you choose.")

    tab.locator(cd("sort-by", value="oldest")).click()

    pf.expect_names(rows(tab), pf.INBOX)
    expect(tab.locator(cd("sort-by", value="oldest"))).to_have_attribute("aria-pressed", "true")
    assert query(tab)["sort"] == ["oldest"]

    example_state.commit({f"issues/{name}.md": with_state(name, "todo") for name in pf.INBOX})
    tab.goto(server.url("/inbox"))

    expect(tab.locator(cd("empty"))).to_contain_text("The inbox is empty.")
    expect(tab.locator(cd("empty"))).to_contain_text("Every issue that was reported has been triaged: nothing waits for you here.")
    expect(tab.locator(cd("page-count"))).to_have_text("nothing waits for triage, across all products")
    expect(rows(tab)).to_have_count(0)


def test_facets_narrow_and_count_without_their_own(server, example_state, tab):
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)

    assert counts(tab, "product") == {"1-coduck": "4", "2-coduck": "2", "3-duckling": "1", "none": "1"}
    expect(value(tab, "product", "none")).to_contain_text("Under no product")
    assert counts(tab, "label") == {"page": "3", "server": "2", "docs": "1", "p1": "1", "urgent": "1"}
    assert counts(tab, "by") == {pf.AGENT: "4", pf.REVIEWER: "2", pf.SESSION: "2"}
    assert counts(tab, "inproject") == {"yes": "1", "no": "7"}
    expect(value(tab, "inproject", "yes")).to_contain_text("In a project")
    expect(value(tab, "inproject", "no")).to_contain_text("In no project")

    value(tab, "product", "1-coduck").click()

    pf.expect_names(rows(tab), [TOAST, COG, PIN, FEED])
    expect(value(tab, "product", "1-coduck")).to_have_attribute("aria-pressed", "true")
    assert counts(tab, "product") == {"1-coduck": "4", "2-coduck": "2", "3-duckling": "1", "none": "1"}
    assert counts(tab, "by") == {pf.AGENT: "1", pf.REVIEWER: "1", pf.SESSION: "2"}
    assert counts(tab, "inproject") == {"yes": "1", "no": "3"}
    expect(tab.locator(cd("page-count"))).to_have_text("4 issues that nobody has triaged yet, in CoDuck")

    value(tab, "by", pf.SESSION).click()

    pf.expect_names(rows(tab), [TOAST, COG])
    assert counts(tab, "by") == {pf.AGENT: "1", pf.REVIEWER: "1", pf.SESSION: "2"}
    assert counts(tab, "product") == {"1-coduck": "2"}
    expect(tab.locator(cd("active-filter", facet="by"))).to_contain_text(f"reported by {pf.SESSION}")

    value(tab, "label", "urgent").click()

    pf.expect_names(rows(tab), [TOAST])
    expect(tab.locator(cd("list-count"))).to_contain_text("1 issue of 4")

    value(tab, "by", pf.SESSION).click()

    pf.expect_names(rows(tab), [TOAST])
    assert counts(tab, "by") == {pf.SESSION: "1"}

    tab.locator(cd("clear-all")).click()

    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    for key in ("product", "label", "by", "inproject", "q"):
        assert key not in query(tab)

    value(tab, "label", "page").click()

    pf.expect_names(rows(tab), [TOAST, PIN, FEED])

    value(tab, "label", "p1").click()

    pf.expect_names(rows(tab), [PIN])
    assert query(tab)["label"] == ["page", "p1"]
    expect(facet(tab, "label")).to_contain_text("An issue shows when it carries every one of them.")


def test_by_product_and_one_list(server, example_state, tab):
    groups = tab.locator(cd("list-group"))
    tab.goto(server.url("/inbox"))

    pf.expect_names(rows(tab), GROUPED)
    assert groups.evaluate_all("(found) => found.map((el) => [el.dataset.group, el.dataset.n])") == [[key, str(len(names))] for key, names in BY_PRODUCT]
    for key, title in (("1-coduck", "CoDuck"), ("2-coduck", "CoDuck's server"), ("3-duckling", "Duckling"), ("", "Under no product")):
        expect(tab.locator(cd("list-group", group=key)).locator(cd("group-head"))).to_contain_text(title)
    expect(tab.locator(cd("group-by", value="on"))).to_have_attribute("aria-pressed", "true")
    expect(tab.locator(cd("group-by", value="on"))).to_have_text("By product")
    expect(tab.locator(cd("group-by", value="off"))).to_have_text("One list")

    tab.locator(cd("list-group", group="2-coduck")).locator(cd("group-head")).click()

    pf.expect_names(rows(tab), [TOAST, COG, PIN, FEED, README, GONE])
    expect(tab.locator(cd("list-group", group="2-coduck"))).to_have_count(1)

    tab.locator(cd("group-by", value="off")).click()

    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    expect(groups).to_have_count(0)
    assert query(tab)["group"] == ["off"]
    expect(row(tab, CASE).locator(cd("product-pill", name="2-coduck"))).to_contain_text("CoDuck's server")

    tab.goto(server.url("/inbox?product=1-coduck"))

    pf.expect_names(rows(tab), [TOAST, COG, PIN, FEED])
    expect(tab.locator(cd("group-by"))).to_have_count(0)


def test_the_preview_follows_the_selection(server, example_state, tab):
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)

    selected(tab, CASE)
    expect(tab.locator(cd("preview-title"))).to_contain_text("Names in addresses ignore case")

    row(tab, FEED).click()

    selected(tab, FEED)
    expect(tab.locator(cd("preview-title"))).to_contain_text("The feed forgets where it was scrolled")
    expect(preview(tab).locator(cd("text-body"))).to_contain_text("Open the feed, scroll, close it: it opens at the top.")
    expect(preview(tab).locator(cd("open-issue"))).to_have_attribute("href", f"/issues/{FEED}")
    expect(preview(tab).locator(cd("open-issue"))).to_contain_text("Open the issue")
    expect(preview(tab).locator(cd("product-pill", name="1-coduck"))).to_have_count(1)
    expect(preview(tab).locator(cd("label", label="page"))).to_have_count(1)
    expect(preview(tab).locator(cd("name-copy", name=FEED))).to_have_count(1)
    expect(preview(tab)).to_contain_text("No project includes it, and no issue names it as a child.")
    assert query(tab)["issue"] == [FEED]

    row(tab, PIN).click()

    selected(tab, PIN)
    expect(preview(tab).locator(cd("project-ref", name="2-pins-on-the-box"))).to_have_count(1)
    expect(preview(tab).locator(cd("person", name=pf.REVIEWER))).to_have_count(1)
    assert query(tab)["issue"] == [PIN]


def test_accept_and_cancel_select_the_next(server, example_state, tab):
    path = f"issues/{COG}.md"
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    row(tab, COG).click()
    selected(tab, COG)
    before = example_state.version

    preview(tab).locator(cd("triage-accept")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: state inbox becomes todo, so it leaves the inbox.")
    pf.expect_names(rows(tab), [CASE, TOAST, GONE, README, SEARCH, PIN, FEED])
    selected(tab, SEARCH)
    assert pf.file_at(example_state, path) == with_state(COG, "todo")
    assert pf.subjects_since(example_state, before) == [f"set state of issue {COG} to todo"]
    expect(tab.locator(cd("page-count"))).to_have_text("7 issues that nobody has triaged yet, across all products")
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "7")

    preview(tab).locator(cd("triage-cancel")).click()
    cancel = pf.dialog(tab, "cancel")

    expect(cancel).to_be_visible()
    expect(cancel).to_contain_text("Cancel this issue")
    expect(cancel).to_contain_text("Search misses words in capitals")
    expect(cancel.locator(cd("dialog-ok"))).to_have_text("Cancel the issue")
    expect(cancel.locator(cd("dialog-cancel"))).to_have_text("Keep it")

    cancel.locator(cd("dialog-cancel")).click()

    expect(cancel).to_have_count(0)
    selected(tab, SEARCH)
    assert pf.file_at(example_state, f"issues/{SEARCH}.md") == FILE[SEARCH]

    preview(tab).locator(cd("triage-cancel")).click()
    cancel.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_contain_text(f"issues/{SEARCH}.md: state inbox becomes cancelled, so it leaves the inbox.")
    pf.expect_names(rows(tab), [CASE, TOAST, GONE, README, PIN, FEED])
    selected(tab, PIN)
    assert pf.file_at(example_state, f"issues/{SEARCH}.md") == with_state(SEARCH, "cancelled")

    row(tab, FEED).click()
    preview(tab).locator(cd("triage-accept")).click()

    pf.expect_names(rows(tab), [CASE, TOAST, GONE, README, PIN])
    selected(tab, PIN)
    assert pf.file_at(example_state, f"issues/{FEED}.md") == with_state(FEED, "todo")
    assert len(pf.subjects_since(example_state, before)) == 3


def test_undo_puts_the_last_back(server, example_state, tab):
    triaged = tab.locator(cd("triaged"))
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    row(tab, COG).click()
    preview(tab).locator(cd("triage-accept")).click()
    selected(tab, SEARCH)
    preview(tab).locator(cd("triage-accept")).click()
    pf.expect_names(rows(tab), [CASE, TOAST, GONE, README, PIN, FEED])
    pf.until(lambda: len(pf.subjects_since(example_state, example_state.version)) == 2, what="the two accepts on main")
    before = sf.head(example_state.path)

    expect(triaged).to_contain_text("2 issues triaged since you opened the inbox")
    expect(triaged.locator(cd("undo"))).to_contain_text("Undo the last")

    tab.keyboard.press("u")

    expect(pf.toast(tab)).to_contain_text(f"issues/{SEARCH}.md: state todo becomes inbox, so it is back in the inbox.")
    pf.expect_names(rows(tab), [CASE, TOAST, GONE, README, SEARCH, PIN, FEED])
    selected(tab, SEARCH)
    assert pf.file_at(example_state, f"issues/{SEARCH}.md") == FILE[SEARCH]
    assert pf.subjects_since(example_state, before) == [f"set state of issue {SEARCH} to inbox"]
    expect(triaged).to_contain_text("1 issue triaged since you opened the inbox")

    triaged.locator(cd("undo")).click()

    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, COG)
    assert pf.file_at(example_state, f"issues/{COG}.md") == FILE[COG]
    expect(triaged).to_have_text("")

    tab.keyboard.press("u")

    expect(pf.toast(tab)).to_contain_text("Nothing to undo: you accepted or cancelled nothing in this visit to the inbox.")
    assert len(pf.subjects_since(example_state, before)) == 2

    preview(tab).locator(cd("triage-accept")).click()
    expect(pf.toast(tab)).to_contain_text(f"issues/{COG}.md: state inbox becomes todo, so it leaves the inbox.")
    pf.toast(tab).locator(cd("toast-undo")).click()

    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, COG)
    assert pf.file_at(example_state, f"issues/{COG}.md") == FILE[COG]


def test_label_project_and_parent_from_the_preview(server, example_state, tab):
    path = f"issues/{FEED}.md"
    tab.goto(server.url(f"/inbox?group=off&issue={FEED}"))
    selected(tab, FEED)
    labels = pf.menu(tab, "label")

    preview(tab).locator(cd("preview-label")).click()

    expect(labels).to_be_visible()
    expect(pf.choice(labels, "page")).to_have_count(0)
    expect(pf.choice(labels, "core")).to_contain_text("offered")
    expect(pf.choice(labels, "p1")).to_contain_text("in use, not offered")

    pf.choice(labels, "core").click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: labels gains core")
    assert pf.file_at(example_state, path) == sf.issue("The feed forgets where it was scrolled", labels=["page", "core"], text="Open the feed, scroll, close it: it opens at the top.")
    expect(preview(tab).locator(cd("label", label="core"))).to_have_count(1)
    selected(tab, FEED)

    preview(tab).locator(cd("preview-label")).click()
    labels.locator(cd("ck-find")).fill("flaky")
    expect(labels.locator(cd("ck-new"))).to_contain_text("A new label flaky")
    labels.locator(cd("ck-new")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: labels gains flaky")
    assert pf.file_at(example_state, path) == sf.issue("The feed forgets where it was scrolled", labels=["page", "core", "flaky"], text="Open the feed, scroll, close it: it opens at the top.")

    preview(tab).locator(cd("preview-project")).click()
    projects = pf.menu(tab, "project")

    expect(projects).to_be_visible()
    for name in ("1-the-feed", "2-pins-on-the-box", "3-the-search", "5-an-empty-plan"):
        expect(pf.choice(projects, name)).to_have_count(1)
    for name in ("4-old-work", "6-no-state"):
        expect(pf.choice(projects, name)).to_have_count(0)

    pf.choice(projects, "1-the-feed").click()

    expect(pf.toast(tab)).to_contain_text(f"projects/1-the-feed.md: issues gains {FEED}; the issue's own file does not change")
    assert pf.file_at(example_state, "projects/1-the-feed.md") == pf.PROJECTS["1-the-feed"].replace("  - 33-the-feed-button\n", f"  - 33-the-feed-button\n  - {FEED}\n")
    expect(preview(tab).locator(cd("project-ref", name="1-the-feed"))).to_have_count(1)
    expect(row(tab, FEED).locator(cd("project-ref", name="1-the-feed"))).to_have_count(1)

    preview(tab).locator(cd("preview-child")).click()
    parents = pf.menu(tab, "issue")

    expect(parents).to_be_visible()
    expect(pf.choice(parents, FEED)).to_have_count(0)
    expect(pf.choice(parents, "29-the-first-page")).to_have_count(0)
    parents.locator(cd("ck-find")).fill("fold the sections")
    pf.choice(parents, "12-fold-the-feed-sections").click()

    expect(pf.toast(tab)).to_contain_text(f"issues/12-fold-the-feed-sections.md: children gains {FEED}")
    assert pf.file_at(example_state, "issues/12-fold-the-feed-sections.md") == FILE["12-fold-the-feed-sections"].replace("  - 99-never-written\n", f"  - 99-never-written\n  - {FEED}\n")
    expect(preview(tab).locator(cd("issue-ref", name="12-fold-the-feed-sections"))).to_have_count(1)

    assert pf.file_at(example_state, path).count("state: inbox\n") == 1
    selected(tab, FEED)
    expect(row(tab, FEED)).to_have_count(1)


def test_report_an_issue(server, example_state, tab):
    made = "40-the-search-forgets-the-words"
    report = pf.dialog(tab, "report")
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    before = example_state.version

    tab.locator(cd("report")).click()

    expect(report).to_be_visible()
    expect(report).to_contain_text("Report an issue")
    expect(report.locator(cd("dialog-ok"))).to_have_text("Report it")
    expect(report.locator(cd("name-hint"))).to_have_text("Its name is made from the title, and never changes after.")
    expect(report.locator(cd("field", field="product"))).to_have_value("")

    report.locator(cd("field", field="title")).fill("The search forgets the words")
    report.locator(cd("dialog-ok")).click()

    expect(report.locator(cd("ck-error"))).to_have_text("An issue needs a product: choose the one it is about.")
    assert example_state.version == sf.main(example_state.path)

    report.locator(cd("field", field="product")).select_option("2-coduck")
    report.locator(cd("field", field="title")).fill("")
    report.locator(cd("dialog-ok")).click()

    expect(report.locator(cd("ck-error"))).to_have_text("An issue needs a title.")

    report.locator(cd("field", field="title")).fill("The search forgets the words")
    report.locator(cd("field", field="text")).fill("Type two words; the second is lost.")
    labels = report.locator(cd("field", field="labels"))
    labels.fill("server")
    labels.press("Enter")
    report.locator(cd("dialog-ok")).click()

    expect(report).to_have_count(0)
    expect(pf.toast(tab)).to_contain_text(f"issues/{made}.md: a new issue in the state inbox")
    pf.expect_names(rows(tab), [made, *pf.INBOX_NEWEST])
    selected(tab, made)
    assert pf.file_at(example_state, f"issues/{made}.md") == sf.issue("The search forgets the words", product="2-coduck", labels=["server"], text="Type two words; the second is lost.")
    assert pf.subjects_since(example_state, before) == [f"create issue {made}"]
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "9")


def test_the_keys_of_the_inbox(server, example_state, tab):
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, CASE)

    tab.keyboard.press("j")
    selected(tab, TOAST)
    tab.keyboard.press("ArrowDown")
    selected(tab, GONE)
    tab.keyboard.press("k")
    selected(tab, TOAST)
    tab.keyboard.press("ArrowUp")
    selected(tab, CASE)

    tab.keyboard.press("l")
    expect(pf.menu(tab, "label")).to_be_visible()
    tab.keyboard.press("Escape")
    expect(pf.menu(tab, "label")).to_have_count(0)

    tab.keyboard.press("L")
    expect(pf.menu(tab, "label-remove")).to_be_visible()
    expect(pf.choice(pf.menu(tab, "label-remove"), "server")).to_have_count(1)
    tab.keyboard.press("Escape")

    tab.keyboard.press("p")
    expect(pf.menu(tab, "project")).to_be_visible()
    tab.keyboard.press("Escape")

    tab.keyboard.press("m")
    expect(pf.menu(tab, "issue")).to_be_visible()
    tab.keyboard.press("Escape")
    expect(pf.menu(tab, "issue")).to_have_count(0)

    tab.keyboard.press("c")
    expect(pf.dialog(tab, "cancel")).to_be_visible()
    tab.keyboard.press("Escape")
    expect(pf.dialog(tab, "cancel")).to_have_count(0)

    tab.keyboard.press("a")
    expect(pf.toast(tab)).to_contain_text(f"issues/{CASE}.md: state inbox becomes todo, so it leaves the inbox.")
    selected(tab, TOAST)
    assert pf.file_at(example_state, f"issues/{CASE}.md") == with_state(CASE, "todo")

    tab.keyboard.press("u")
    selected(tab, CASE)
    pf.until(lambda: pf.file_at(example_state, f"issues/{CASE}.md") == FILE[CASE], what="the undo")

    tab.keyboard.press("/")
    expect(tab.locator(cd("list-search"))).to_be_focused()
    tab.keyboard.type("names")
    pf.expect_names(rows(tab), [CASE])
    assert query(tab)["q"] == ["names"]
    tab.keyboard.press("Escape")
    tab.locator(cd("page-title")).click()

    tab.keyboard.press("n")
    expect(pf.dialog(tab, "report")).to_be_visible()
    tab.keyboard.press("Escape")
    expect(pf.dialog(tab, "report")).to_have_count(0)

    tab.keyboard.press("o")
    tab.wait_for_url(server.url(f"/issues/{CASE}"))


def test_the_address_keeps_facets_and_the_issue(server, example_state, tab):
    tab.goto(server.url(f"/inbox?label=page&by={pf.REVIEWER}&issue={PIN}&group=off"))

    pf.expect_names(rows(tab), [PIN])
    selected(tab, PIN)
    expect(value(tab, "label", "page")).to_have_attribute("aria-pressed", "true")
    expect(value(tab, "by", pf.REVIEWER)).to_have_attribute("aria-pressed", "true")
    expect(tab.locator(cd("active-filter", facet="label"))).to_contain_text("page")
    expect(tab.locator(cd("active-filter", facet="by"))).to_contain_text(f"reported by {pf.REVIEWER}")

    value(tab, "inproject", "yes").click()

    pf.expect_names(rows(tab), [PIN])
    assert query(tab) == {"label": ["page"], "by": [pf.REVIEWER], "inproject": ["yes"], "group": ["off"], "issue": [PIN]}
    expect(tab.locator(cd("active-filter", facet="inproject"))).to_contain_text("in a project")

    tab.locator(cd("sort-by", value="oldest")).click()
    tab.reload()

    pf.expect_names(rows(tab), [PIN])
    selected(tab, PIN)
    expect(value(tab, "inproject", "yes")).to_have_attribute("aria-pressed", "true")
    expect(tab.locator(cd("sort-by", value="oldest"))).to_have_attribute("aria-pressed", "true")
    assert query(tab)["sort"] == ["oldest"]

    tab.locator(cd("active-filter", facet="by")).click()

    pf.expect_names(rows(tab), [PIN])
    assert "by" not in query(tab)

    tab.goto(server.url(f"/inbox?product=1-coduck&issue={FEED}&group=off"))

    pf.expect_names(rows(tab), [TOAST, COG, PIN, FEED])
    selected(tab, FEED)
    expect(tab.locator(cd("active-filter", facet="product"))).to_contain_text("CoDuck")

    tab.goto(server.url("/inbox?issue=29-the-first-page&group=off"))

    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, CASE)


# ==== the fixes after the outside reviews


def writes(page) -> list[str]:
    """Every write the page sends from now on, as its method and path."""
    sent: list[str] = []
    page.on("request", lambda request: sent.append(f"{request.method} {urlsplit(request.url).path}") if request.method != "GET" else None)
    return sent


def state_put(name: str) -> str:
    return f"PUT /api/issues/{name}/state"


def test_a_held_key_accepts_one_issue(server, example_state, tab):
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, CASE)
    before = example_state.version
    sent = writes(tab)

    for _ in range(6):
        tab.keyboard.down("a")
    tab.keyboard.up("a")

    expect(pf.toast(tab)).to_contain_text(f"issues/{CASE}.md: state inbox becomes todo, so it leaves the inbox.")
    tab.wait_for_timeout(1500)
    assert sent == [state_put(CASE)]
    assert pf.subjects_since(example_state, before) == [f"set state of issue {CASE} to todo"]
    selected(tab, TOAST)
    expect(tab.locator(cd("triaged"))).to_contain_text("1 issue triaged since you opened the inbox")
    assert pf.file_at(example_state, f"issues/{TOAST}.md") == FILE[TOAST]


def test_a_double_click_on_undo_puts_the_last_alone_back(server, example_state, tab):
    triaged = tab.locator(cd("triaged"))
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, CASE)
    tab.keyboard.press("a")
    selected(tab, TOAST)
    tab.keyboard.press("a")
    selected(tab, GONE)
    expect(triaged).to_contain_text("2 issues triaged since you opened the inbox")
    sent = writes(tab)

    triaged.locator(cd("undo")).dblclick()

    expect(pf.toast(tab)).to_contain_text(f"issues/{TOAST}.md: state todo becomes inbox, so it is back in the inbox.")
    selected(tab, TOAST)
    tab.wait_for_timeout(1000)
    assert sent == [state_put(TOAST)]
    assert pf.file_at(example_state, f"issues/{CASE}.md") == with_state(CASE, "todo")
    expect(triaged).to_contain_text("1 issue triaged since you opened the inbox")


def test_a_failed_read_after_a_triage_holds_the_next_one(server, example_state, tab):
    triaged = tab.locator(cd("triaged"))
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, CASE)
    armed = {"on": False}

    def read_after_a_write(method: str, url: str) -> bool:
        if method == "PUT":
            armed["on"] = True
            return False
        return armed["on"] and method == "GET" and urlsplit(url).path == "/api/issues"

    failed = pf.fail(tab, read_after_a_write)
    before = example_state.version

    tab.keyboard.press("a")
    tab.keyboard.press("a")

    pf.until(lambda: tab.evaluate("true") and pf.file_at(example_state, f"issues/{TOAST}.md") == with_state(TOAST, "todo"), what="the second a accepting the issue after the first")
    assert len(failed) == 1
    assert sorted(pf.subjects_since(example_state, before)) == sorted([f"set state of issue {CASE} to todo", f"set state of issue {TOAST} to todo"])
    expect(triaged).to_contain_text("2 issues triaged since you opened the inbox")

    tab.keyboard.press("u")
    pf.until(lambda: tab.evaluate("true") and pf.file_at(example_state, f"issues/{TOAST}.md") == FILE[TOAST], what="the first undo")
    tab.keyboard.press("u")
    pf.until(lambda: tab.evaluate("true") and pf.file_at(example_state, f"issues/{CASE}.md") == FILE[CASE], what="the second undo")
    expect(triaged).to_have_text("")


def test_undo_after_another_change_writes_nothing_and_says_who(server, example_state, tab):
    path = f"issues/{CASE}.md"
    changed = FILE[CASE].replace("state: inbox\n", "state: in progress\n")
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, CASE)
    tab.keyboard.press("a")
    expect(pf.toast(tab)).to_contain_text(f"{path}: state inbox becomes todo")
    selected(tab, TOAST)

    def seen(response) -> bool:
        if response.request.method != "GET" or urlsplit(response.url).path != "/api/issues":
            return False
        return any(r["name"] == CASE and r["state"] == "in progress" for r in response.json()["issues"])

    with tab.expect_response(seen, timeout=15_000):
        example_state.commit({path: changed})
    before = sf.head(example_state.path)
    sent = writes(tab)

    tab.keyboard.press("u")

    expect(pf.toast(tab)).to_contain_text(path)
    expect(pf.toast(tab)).to_contain_text(sf.HAND)
    tab.wait_for_timeout(500)
    # The server's compare of the state the triage wrote is the one check, so the page may send the undo it refuses.
    assert sent in ([], [state_put(CASE)])
    assert sf.head(example_state.path) == before
    assert pf.file_at(example_state, path) == changed
    expect(row(tab, CASE)).to_have_count(0)


WATCH = "/api/state/watch"


def test_undo_over_a_change_the_page_has_not_seen_writes_nothing_and_says_who(server, example_state, tab):
    path = f"issues/{CASE}.md"
    changed = FILE[CASE].replace("state: inbox\n", "state: in progress\n")
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, CASE)
    tab.keyboard.press("a")
    expect(pf.toast(tab)).to_contain_text(f"{path}: state inbox becomes todo")
    selected(tab, TOAST)
    polls = pf.hold(tab, lambda method, url: method == "GET" and WATCH in url, count=1_000)
    pf.until(lambda: tab.evaluate("true") and polls.seen >= 1, what="a poll held, so that the page hears of no later commit")
    example_state.commit({path: changed})
    before = sf.head(example_state.path)
    undos: list[object] = []
    tab.on("request", lambda request: undos.append(request.post_data_json) if request.method == "PUT" else None)

    tab.keyboard.press("u")

    pf.until(lambda: tab.evaluate("true") and len(undos) > 0, what="the undo sent")
    assert undos == [{"value": "inbox", "over": "todo"}]
    expect(pf.toast(tab)).to_contain_text(path)
    expect(pf.toast(tab)).to_contain_text("in progress")
    expect(pf.toast(tab)).to_contain_text(sf.HAND)
    assert sf.head(example_state.path) == before
    assert pf.file_at(example_state, path) == changed


def test_reads_that_keep_failing_after_a_triage_are_asked_once_per_poll(server, example_state, tab):
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    selected(tab, CASE)
    armed = {"on": False}

    def read_after_the_write(method: str, url: str) -> bool:
        if method == "PUT":
            armed["on"] = True
            return False
        return armed["on"] and method == "GET" and urlsplit(url).path == "/api/issues"

    failed = pf.fail(tab, read_after_the_write, count=100_000, status=500, error="a catalog that fails")
    # The reads failed so far at each answer of the watch.
    at_answer: list[int] = []
    tab.on("response", lambda answer: at_answer.append(len(failed)) if armed["on"] and urlsplit(answer.url).path == WATCH else None)

    tab.keyboard.press("a")

    pf.until(lambda: tab.evaluate("true") and len(at_answer) >= 6, timeout=40, what="six answers of the watch after the triage")
    asked = at_answer[5] - at_answer[1]
    assert asked <= 5, f"{asked} reads of the issues over four polls"
    assert pf.file_at(example_state, f"issues/{CASE}.md") == with_state(CASE, "todo")


def test_under_no_product_is_a_choice_of_the_product_facet(server, example_state, tab):
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    expect(value(tab, "product", "none")).to_have_attribute("data-n", "1")

    value(tab, "product", "none").click()

    pf.expect_names(rows(tab), [GONE])
    pf.until(lambda: query(tab).get("product") == ["none"], what="product=none in the address")
    expect(value(tab, "product", "none")).to_have_attribute("aria-pressed", "true")
    expect(tab.locator(cd("active-filter", facet="product"))).to_contain_text("Under no product")

    tab.goto(server.url("/inbox?product=none&group=off"))

    pf.expect_names(rows(tab), [GONE])
    expect(value(tab, "product", "none")).to_have_attribute("aria-pressed", "true")


def test_a_label_is_removed_from_the_preview(server, example_state, tab):
    path = f"issues/{TOAST}.md"
    tab.goto(server.url(f"/inbox?group=off&issue={TOAST}"))
    selected(tab, TOAST)

    tab.keyboard.press("L")
    labels = pf.menu(tab, "label-remove")
    expect(labels).to_be_visible()
    pf.expect_attrs(labels.locator(cd("ck-choice")), "data-value", ["page", "urgent"])
    pf.choice(labels, "urgent").click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: labels loses urgent")
    pf.until(lambda: tab.evaluate("true") and pf.file_at(example_state, path) == sf.issue("The toast hides the undo button", labels=["page"]), what="urgent taken out")
    expect(preview(tab).locator(cd("label", label="urgent"))).to_have_count(0)

    preview(tab).locator(cd("label", label="page")).locator(cd("label-remove")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: labels loses page")
    pf.until(lambda: tab.evaluate("true") and pf.file_at(example_state, path) == sf.issue("The toast hides the undo button"), what="page taken out")
    expect(preview(tab).locator(cd("label"))).to_have_count(0)
    selected(tab, TOAST)


def test_more_of_the_label_facet(server, example_state, tab):
    many = [f"tag-{n}" for n in range(1, 10)]
    example_state.commit({"issues/40-many-labels.md": sf.issue("Many labels", labels=many)})
    labels = facet(tab, "label")
    more = labels.locator(cd("facet-more"))
    tab.goto(server.url("/inbox?group=off"))
    pf.expect_names(rows(tab), ["40-many-labels", *pf.INBOX_NEWEST])

    expect(labels.locator(cd("facet-value"))).to_have_count(10)
    expect(more).to_have_text("Show all 14 labels")

    more.click()

    expect(labels.locator(cd("facet-value"))).to_have_count(14)
    expect(more).to_have_text("Show fewer")

    more.click()

    expect(labels.locator(cd("facet-value"))).to_have_count(10)


def test_show_all_products_from_an_empty_inbox_of_one(server, example_state, tab):
    example_state.commit({f"issues/{README}.md": with_state(README, "todo")})
    tab.goto(server.url("/inbox?product=3-duckling&group=off"))

    expect(tab.locator(cd("empty"))).to_contain_text("The inbox is empty for Duckling.")
    expect(tab.locator(cd("empty"))).to_contain_text("Other products have 7 issues in their inbox")
    tab.locator(cd("show-all-products")).click()

    pf.expect_names(rows(tab), [name for name in pf.INBOX_NEWEST if name != README])
    assert "product" not in query(tab)


def test_clear_filters_when_nothing_matches(server, example_state, tab):
    tab.goto(server.url("/inbox?group=off&q=nothing+by+these+words"))

    expect(tab.locator(cd("empty"))).to_contain_text("No issue in the inbox is kept by nothing by these words now.")
    expect(rows(tab)).to_have_count(0)
    tab.locator(cd("clear-filters")).click()

    pf.expect_names(rows(tab), pf.INBOX_NEWEST)
    assert "q" not in query(tab)
    expect(tab.locator(cd("list-search"))).to_have_value("")
