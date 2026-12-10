"""Products and a product: each product with its origin and the counts that link to the lists it narrows, adding a
product, setting and dropping an origin, the labels a product offers, withdraws and does not offer, the product's
pill that opens its page, and a product whose file cannot be read, shown by its file name; through the page's
data-cd hooks."""

import pytest
from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd
from statecases import F

ORIGIN = "https://example.test/coduck"
CODUCK = sf.product("CoDuck", origin=ORIGIN, labels=["core", "page", "docs"], text="Code reviews kept in git, and the page that shows them.")
# Each product: its title, its origin, what it offers, and its counts in the inbox, of open projects and of open
# issues in no project and not in the inbox.
CARDS = {
    "1-coduck": ("CoDuck", ORIGIN, "offers 3 labels", 4, 2, 9),
    "2-coduck": ("CoDuck's server", "https://example.test/coduck-server", "offers 1 label", 2, 1, 1),
    "3-duckling": ("Duckling", None, "offers no labels", 1, 1, 1),
}
STAT_WORDS = {"inbox": "in the inbox", "projects": "open project", "issues": "in no project"}
BROKEN = f"{F}\norigin: https://example.test/broken\nlabels:\n  - core\n# Broken\n\nIts header never ends.\n"


def card(page, name: str):
    return page.locator(cd("product-card", name=name))


def chips(scope) -> list[tuple[str, str]]:
    return [tuple(found) for found in scope.locator(cd("label")).evaluate_all("(found) => found.map((el) => [el.dataset.label, el.dataset.n])")]


def test_products_with_origin_and_counts(server, example_state, tab):
    tab.goto(server.url("/products"))

    expect(tab.locator(cd("page-title"))).to_have_text("Products")
    expect(tab.locator(cd("page-count"))).to_have_text("3 products")
    pf.expect_names(tab.locator(cd("product-card")), list(CARDS))
    for name, (title, origin, offers, inbox, projects, issues) in CARDS.items():
        shown = card(tab, name)
        expect(shown.locator(cd("row-title"))).to_have_text(title)
        expect(shown.locator(cd("row-title"))).to_have_attribute("href", f"/products/{name}")
        expect(shown.locator(cd("num"))).to_have_text(name.split("-")[0])
        if origin is None:
            expect(shown.locator(cd("origin"))).to_have_count(0)
            expect(shown.locator(cd("no-origin"))).to_have_text("No repository yet")
        else:
            expect(shown.locator(cd("origin"))).to_have_attribute("href", origin)
            expect(shown.locator(cd("origin"))).to_contain_text(origin.removeprefix("https://"))
            expect(shown.locator(cd("no-origin"))).to_have_count(0)
        expect(shown.locator(cd("offers"))).to_have_text(offers)
        assert shown.locator(cd("stat")).evaluate_all("(found) => found.map((el) => el.dataset.stat)") == ["inbox", "projects", "issues", "reviews"]
        for stat, n in (("inbox", inbox), ("projects", projects), ("issues", issues)):
            expect(shown.locator(cd("stat", stat=stat))).to_have_attribute("data-n", str(n))
            expect(shown.locator(cd("stat", stat=stat))).to_contain_text(STAT_WORDS[stat])
    expect(card(tab, "1-coduck").locator(cd("stat", stat="projects"))).to_contain_text("open projects")
    expect(tab.locator(cd("stat", stat="reviews"))).to_have_count(len(CARDS))
    expect(card(tab, "1-coduck").locator(cd("stat", stat="reviews"))).to_have_attribute("data-n", "0")
    expect(card(tab, "1-coduck").locator(cd("stat", stat="reviews"))).to_contain_text("open reviews")

    tab.goto(server.url("/products/1-coduck"))

    expect(tab.locator(cd("head", kind="product", name="1-coduck")).locator(cd("title"))).to_have_text("CoDuck")
    expect(tab.locator(cd("origin"))).to_have_attribute("href", ORIGIN)
    expect(tab.locator(cd("origin"))).to_have_text(ORIGIN)
    expect(tab.locator(cd("text")).locator(cd("text-body"))).to_contain_text("Code reviews kept in git, and the page that shows them.")
    expect(tab.locator(cd("fact-name")).locator(cd("name-copy", name="1-coduck"))).to_have_count(1)
    assert tab.locator(cd("view-tile")).evaluate_all("(found) => found.map((el) => el.dataset.view)") == ["inbox", "projects", "issues", "reviews"]
    expect(tab.locator(cd("view-tile", view="reviews"))).to_have_attribute("data-n", "0")
    expect(tab.locator(cd("view-tile", view="reviews"))).to_contain_text("open, of 0")
    for view, n, words in (("inbox", 4, "issues that nobody has triaged yet"), ("projects", 2, "open, and 1 closed"), ("issues", 9, "open, in no project and not in the inbox")):
        tile = tab.locator(cd("view-tile", view=view))
        expect(tile).to_have_attribute("data-n", str(n))
        expect(tile).to_contain_text(words)

    tab.goto(server.url("/products/3-duckling"))

    expect(tab.locator(cd("no-origin"))).to_have_text("No repository yet")
    expect(tab.locator(cd("view-tile", view="inbox"))).to_contain_text("issue that nobody has triaged yet")
    expect(tab.locator(cd("view-tile", view="projects"))).to_contain_text("open, and 0 closed")


def test_add_a_product(server, example_state, tab):
    add = pf.dialog(tab, "add-product")
    tab.goto(server.url("/products"))
    pf.expect_names(tab.locator(cd("product-card")), list(CARDS))
    before = example_state.version

    tab.locator(cd("add-product")).click()

    expect(add).to_be_visible()
    expect(add).to_contain_text("Add a product")
    expect(add.locator(cd("dialog-ok"))).to_have_text("Add the product")
    expect(add.locator(cd("name-hint"))).to_have_text("Its name is made from the title when it is added, and never changes after.")

    add.locator(cd("dialog-ok")).click()

    expect(add.locator(cd("ck-error"))).to_have_text("A product needs a title.")

    add.locator(cd("field", field="title")).fill("Quack")
    add.locator(cd("field", field="origin")).fill("not an address")
    add.locator(cd("dialog-ok")).click()

    expect(add.locator(cd("ck-error"))).to_be_visible()
    expect(add).to_be_visible()
    assert sf.main(example_state.path) == before

    add.locator(cd("field", field="origin")).fill("https://example.test/quack")
    add.locator(cd("dialog-ok")).click()

    expect(add).to_have_count(0)
    expect(pf.toast(tab)).to_contain_text("products/4-quack.md: a new product")
    pf.expect_names(tab.locator(cd("product-card")), [*CARDS, "4-quack"])
    expect(tab.locator(cd("page-count"))).to_have_text("4 products")
    expect(card(tab, "4-quack").locator(cd("origin"))).to_have_attribute("href", "https://example.test/quack")
    expect(card(tab, "4-quack").locator(cd("offers"))).to_have_text("offers no labels")
    assert pf.file_at(example_state, "products/4-quack.md") == sf.product("Quack", origin="https://example.test/quack")
    assert pf.subjects_since(example_state, before) == ["create product 4-quack"]

    tab.locator(cd("add-product")).click()
    add.locator(cd("field", field="title")).fill("Duck pond")
    add.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_contain_text("products/5-duck-pond.md: a new product with no repository yet")
    expect(card(tab, "5-duck-pond").locator(cd("no-origin"))).to_have_text("No repository yet")
    assert pf.file_at(example_state, "products/5-duck-pond.md") == "# Duck pond\n"


def test_counts_link_to_narrowed_lists(server, example_state, tab):
    tab.goto(server.url("/products"))
    stats = {stat: card(tab, "1-coduck").locator(cd("stat", stat=stat)) for stat in ("inbox", "projects", "issues")}

    expect(stats["inbox"]).to_have_attribute("href", "/inbox?product=1-coduck")
    expect(stats["projects"]).to_have_attribute("href", "/projects?product=1-coduck")
    expect(stats["issues"]).to_have_attribute("href", "/issues?product=1-coduck&project=none")

    stats["inbox"].click()

    tab.wait_for_url(server.url("/inbox?product=1-coduck"))
    pf.expect_names(tab.locator(cd("inbox-row")), ["7-the-toast-hides-the-undo", "4-the-cog-counts-twice", "2-a-pin-of-a-closed-project", "1-the-feed-forgets-its-scroll"])

    tab.go_back()
    stats["issues"].click()

    tab.wait_for_url(server.url("/issues?product=1-coduck&project=none"))
    expect(tab.locator(cd("issue-row"))).to_have_count(9)
    expect(pf.facet_value(tab, "product", "1-coduck")).to_have_attribute("aria-pressed", "true")
    expect(pf.facet_value(tab, "product", "1-coduck")).to_contain_text("CoDuck")
    expect(pf.facet_value(tab, "project", "none")).to_have_attribute("aria-pressed", "true")

    tab.go_back()
    stats["projects"].click()

    tab.wait_for_url(server.url("/projects?product=1-coduck"))
    pf.expect_names(tab.locator(cd("project-row")), ["1-the-feed", "2-pins-on-the-box"])

    tab.goto(server.url("/products/2-coduck"))
    tiles = {view: tab.locator(cd("view-tile", view=view)) for view in ("inbox", "projects", "issues")}

    expect(tiles["inbox"]).to_have_attribute("href", "/inbox?product=2-coduck")
    expect(tiles["projects"]).to_have_attribute("href", "/projects?product=2-coduck")
    expect(tiles["issues"]).to_have_attribute("href", "/issues?product=2-coduck&project=none")

    tiles["issues"].click()

    tab.wait_for_url(server.url("/issues?product=2-coduck&project=none"))
    pf.expect_names(tab.locator(cd("issue-row")), ["23-the-server-answers-the-feed"])


def test_origin_set_and_dropped(server, example_state, tab):
    path = "products/3-duckling.md"
    edit = tab.locator(cd("origin-edit"))
    tab.goto(server.url("/products/3-duckling"))
    expect(tab.locator(cd("no-origin"))).to_have_text("No repository yet")
    before = example_state.version

    expect(edit).to_have_text("Set the origin")
    edit.click()
    tab.locator(cd("origin-input")).fill("https://example.test/duckling")
    tab.locator(cd("origin-save")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: origin becomes https://example.test/duckling")
    expect(tab.locator(cd("origin"))).to_have_attribute("href", "https://example.test/duckling")
    expect(tab.locator(cd("no-origin"))).to_have_count(0)
    assert server.get("/api/products/3-duckling").expect_ok().json["product"]["origin"] == "https://example.test/duckling"
    assert "origin: https://example.test/duckling\n" in pf.file_at(example_state, path)
    assert pf.file_at(example_state, path).endswith("# Duckling\n\nA small example product whose code has no repository yet.\n")
    assert pf.subjects_since(example_state, before) == ["set origin of product 3-duckling to https://example.test/duckling"]

    expect(edit).to_have_text("Change")
    edit.click()
    tab.locator(cd("origin-remove")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: origin removed: the product has no repository")
    expect(tab.locator(cd("no-origin"))).to_have_text("No repository yet")
    assert server.get("/api/products/3-duckling").expect_ok().json["product"]["origin"] is None
    assert "origin" not in pf.file_at(example_state, path)
    assert pf.subjects_since(example_state, before)[0] == "remove origin of product 3-duckling"

    tab.goto(server.url("/products"))

    expect(card(tab, "3-duckling").locator(cd("no-origin"))).to_have_text("No repository yet")


def test_labels_offered_withdrawn_and_in_use_not_offered(server, example_state, tab):
    path = "products/1-coduck.md"
    offered = tab.locator(cd("offered"))
    stray = tab.locator(cd("stray-labels"))
    tab.goto(server.url("/products/1-coduck"))
    before = example_state.version

    pf.until(lambda: chips(offered) == [("core", "2"), ("page", "13"), ("docs", "1")], what="the labels it offers")
    assert chips(stray) == [("p1", "2"), ("urgent", "1")]
    expect(offered).to_contain_text("Labels it offers")
    expect(stray).to_contain_text("In use, not offered")
    for label in ("p1", "urgent"):
        expect(stray.locator(cd("label", label=label))).to_have_attribute("data-stray", "1")

    offered.locator(cd("label", label="docs")).locator(cd("label-remove")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: labels loses docs, which the product no longer offers; things that carry it keep it")
    pf.until(lambda: chips(offered) == [("core", "2"), ("page", "13")], what="docs withdrawn")
    pf.until(lambda: chips(stray) == [("docs", "1"), ("p1", "2"), ("urgent", "1")], what="docs in use, not offered")
    assert pf.file_at(example_state, path) == sf.product("CoDuck", origin=ORIGIN, labels=["core", "page"], text="Code reviews kept in git, and the page that shows them.")
    assert pf.subjects_since(example_state, before) == ["remove docs from labels of product 1-coduck"]
    assert "  - docs\n" in pf.file_at(example_state, "issues/32-a-readme-for-coduck.md")

    stray.locator(cd("offer-one", label="p1")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: labels gains p1, which the product now offers")
    pf.until(lambda: chips(offered) == [("core", "2"), ("page", "13"), ("p1", "2")], what="p1 offered")
    pf.until(lambda: chips(stray) == [("docs", "1"), ("urgent", "1")], what="p1 no longer stray")

    tab.locator(cd("offer-label")).click()
    picker = pf.menu(tab, "label")
    expect(picker).to_be_visible()
    for label in ("core", "page", "p1"):
        expect(pf.choice(picker, label)).to_have_count(0)
    picker.locator(cd("ck-find")).fill("fresh")
    expect(picker.locator(cd("ck-new"))).to_contain_text("A new label fresh")
    picker.locator(cd("ck-new")).click()

    expect(pf.toast(tab)).to_contain_text(f"{path}: labels gains fresh, which the product now offers")
    pf.until(lambda: chips(offered) == [("core", "2"), ("page", "13"), ("p1", "2"), ("fresh", "0")], what="fresh offered")
    assert pf.file_at(example_state, path) == sf.product("CoDuck", origin=ORIGIN, labels=["core", "page", "p1", "fresh"], text="Code reviews kept in git, and the page that shows them.")

    tab.goto(server.url("/products/3-duckling"))

    expect(offered).to_contain_text("It offers no labels yet.")
    pf.until(lambda: chips(stray) == [("docs", "2")], what="the labels of Duckling")

    tab.goto(server.url("/products/2-coduck"))

    pf.until(lambda: chips(offered) == [("server", "5")], what="the labels of the server")
    pf.until(lambda: chips(stray) == [("urgent", "1")], what="urgent on the server")


def test_a_product_pill_opens_its_page(server, example_state, tab):
    tab.goto(server.url("/issues/14-keep-the-pins-in-a-file"))
    pill = tab.locator(cd("fact-product")).locator(cd("product-pill", name="1-coduck"))

    expect(pill).to_have_attribute("href", "/products/1-coduck")
    expect(pill).to_have_text("CoDuck")

    pill.click()

    tab.wait_for_url(server.url("/products/1-coduck"))
    expect(tab.locator(cd("head", kind="product")).locator(cd("title"))).to_have_text("CoDuck")

    tab.goto(server.url("/inbox?group=off"))
    tab.locator(cd("inbox-row", name="8-names-in-addresses-ignore-case")).locator(cd("product-pill", name="2-coduck")).click()

    tab.wait_for_url(server.url("/products/2-coduck"))
    expect(tab.locator(cd("head", kind="product")).locator(cd("title"))).to_have_text("CoDuck's server")

    tab.goto(server.url("/issues/6-an-issue-of-a-product-that-is-gone"))

    expect(tab.locator(cd("fact-product"))).to_contain_text("9-gone: no such product")
    expect(tab.locator(cd("fact-product")).locator(cd("product-pill"))).to_have_count(0)


def test_an_unreadable_product_by_its_file_name(server, example_state, tab):
    example_state.commit({"products/4-broken.md": BROKEN})
    words = next(problem["words"] for problem in server.get("/api/problems").expect_ok().json["problems"] if problem["path"] == "products/4-broken.md")

    tab.goto(server.url("/products"))

    pf.expect_names(tab.locator(cd("product-card")), [*CARDS, "4-broken"])
    expect(card(tab, "4-broken").locator(cd("row-title"))).to_have_text("4-broken")
    expect(card(tab, "4-broken")).to_contain_text(words)
    expect(card(tab, "4-broken").locator(cd("origin"))).to_have_count(0)

    card(tab, "4-broken").locator(cd("row-title")).click()

    tab.wait_for_url(server.url("/products/4-broken"))
    head = tab.locator(cd("head", kind="product", name="4-broken"))
    expect(head.locator(cd("title"))).to_have_text("4-broken")
    expect(tab.locator(cd("problem-box"))).to_contain_text("CoDuck cannot read products/4-broken.md.")
    expect(tab.locator(cd("problem-box"))).to_contain_text(words)
    assert tab.locator(cd("raw")).evaluate("(el) => el.textContent") == BROKEN
    for control in ("title-edit", "origin-edit", "offer-label", "label-remove", "offer-one"):
        expect(tab.locator(cd(control))).to_have_count(0)
    expect(tab.locator(cd("origin"))).to_have_count(0)


# ==== the fixes after the outside reviews

def requests_to(page, method: str, part: str) -> list[str]:
    """The addresses of every request of the method whose address holds the part, as they are sent from now on."""
    sent: list[str] = []
    page.on("request", lambda request: sent.append(request.url) if request.method == method and part in request.url else None)
    return sent


def test_a_double_click_on_offer_one_offers_once(server, example_state, tab):
    stray = tab.locator(cd("stray-labels"))
    offers = requests_to(tab, "POST", "/api/products/1-coduck/labels")
    tab.goto(server.url("/products/1-coduck"))
    expect(stray.locator(cd("offer-one", label="p1"))).to_be_visible()
    before = example_state.version

    stray.locator(cd("offer-one", label="p1")).dblclick()

    expect(pf.toast(tab)).to_have_text("products/1-coduck.md: labels gains p1, which the product now offers")
    expect(tab.locator(cd("offered")).locator(cd("label", label="p1"))).to_have_count(1)
    tab.wait_for_timeout(600)
    assert len(offers) == 1
    assert pf.subjects_since(example_state, before) == ["add p1 to labels of product 1-coduck"]
    expect(pf.toast(tab)).to_have_text("products/1-coduck.md: labels gains p1, which the product now offers")


def test_a_finished_add_closes_only_its_own_dialog(server, example_state, tab):
    add = pf.dialog(tab, "add-product")
    tab.goto(server.url("/products"))
    pf.expect_names(tab.locator(cd("product-card")), list(CARDS))
    first = pf.hold(tab, lambda method, url: method == "POST" and url.endswith("/api/products"))

    tab.locator(cd("add-product")).click()
    add.locator(cd("field", field="title")).fill("Quack")
    add.locator(cd("dialog-ok")).click()
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the first add on its way")
    add.locator(cd("dialog-cancel")).click()
    expect(add).to_have_count(0)
    tab.locator(cd("add-product")).click()
    add.locator(cd("field", field="title")).fill("Duck pond")
    first.release()

    pf.until(lambda: tab.evaluate("true") and "products/4-quack.md" in sf.files_at(example_state.path), what="the first add landing")
    expect(tab.locator(cd("product-card", name="4-quack"))).to_have_count(1)
    expect(add).to_be_visible()
    expect(add.locator(cd("field", field="title"))).to_have_value("Duck pond")


def test_the_text_of_a_product_is_edited_as_markdown(server, example_state, tab):
    card = tab.locator(cd("text"))
    body = card.locator(cd("text-body"))
    field = tab.locator(cd("text-input"))
    tab.goto(server.url("/products/1-coduck"))
    expect(body).to_contain_text("Code reviews kept in git, and the page that shows them.")
    expect(card).to_contain_text("products/1-coduck.md")
    before = example_state.version

    card.locator(cd("text-edit")).click()

    expect(field).to_have_value("Code reviews kept in git, and the page that shows them.")

    field.fill("Code reviews kept in **git**.")
    expect(tab.locator(cd("text-preview")).locator("strong")).to_have_text("git")
    tab.locator(cd("text-save")).click()

    expect(pf.toast(tab)).to_have_text("products/1-coduck.md: the text below the title changes")
    expect(body.locator("strong")).to_have_text("git")
    assert pf.file_at(example_state, "products/1-coduck.md") == sf.product("CoDuck", origin=ORIGIN, labels=["core", "page", "docs"], text="Code reviews kept in **git**.")
    assert pf.subjects_since(example_state, before) == ["set text of product 1-coduck"]

    tab.goto(server.url("/products/3-duckling"))
    card.locator(cd("text-edit")).click()
    field.fill("")
    tab.locator(cd("text-save")).click()

    expect(body).to_contain_text("The file has no text below its title.")
    expect(card.locator(cd("text-edit"))).to_have_text("Write a text")
    assert pf.file_at(example_state, "products/3-duckling.md") == "# Duckling\n"


ODD = 'javascript:alert(1)"><b>x</b>'


def test_an_origin_of_another_scheme_is_no_link(server, example_state, tab):
    example_state.commit({"products/4-odd.md": sf.product("Odd", origin=ODD)})

    for address in ("/products", "/products/4-odd"):
        tab.goto(server.url(address))
        origin = tab.locator(cd("origin")) if address.endswith("4-odd") else card(tab, "4-odd").locator(cd("origin"))

        expect(origin).to_contain_text(ODD)
        assert origin.evaluate("(el) => el.tagName !== 'A' && !el.closest('a') && !el.hasAttribute('href')")
        expect(origin.locator("b")).to_have_count(0)
        expect(tab.locator('a[href^="javascript"]')).to_have_count(0)


# ==== the second round of fixes


@pytest.mark.parametrize("address", ["/products", "/products/1-coduck"])
def test_a_first_read_overtaken_by_a_refresh_that_fails_shows_the_failure(address, server, example_state, tab):
    notice = tab.locator(cd("read-failed"))

    pf.overtaken(tab, example_state, "/api/products", server.url(address))

    expect(notice).to_be_visible()
    expect(notice).to_contain_text("the state repository could not be read")
    expect(tab.locator(cd("product-card"))).to_have_count(0)
