"""What is new for you in 1.7.0: the count on the Reviews tab, rules 1.4 to 1.8 and 8.3, and New for you, a state of the
Reviews list, rules 3.1 to 3.12 and 8.4, with the Ready pill of rule 2.4; through the page's data-cd hooks."""

import time
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import newpage as npg
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import REST, STARRED, cd

expect.set_options(timeout=10_000)

LISTING = npg.LISTING
NOTHING_NEW = "Nothing is new for you: every open review waits on its author or has nothing since your last word."
NO_MATCH = "No other review is kept by the filters."
STATES = "(found) => found.map((el) => el.dataset.value)"
# The hooks of a row, but the mark of what is new since the reader last looked, which a read of its own adds later.
HOOKS = "(row) => [...row.querySelectorAll('[data-cd]')].map((el) => el.dataset.cd).filter((hook) => hook !== 'unread')"
QUIET = "(el) => !el.closest('[aria-live], [role=status], [role=alert], [role=log]')"
# Rule 1.7: within a second of the listing, given room for the command's own write and the watch.
FOLLOWS_MS = 5_000


def state_button(page, value: str):
    return pf.bar(page, "reviews").locator(cd("bar-state", value=value))


def query(page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.evaluate("() => location.search")).query)


def look(server, name: str) -> None:
    """The reviewer writes in the review, so that nothing in it is new for them."""
    server.act_ok(name, "direct", "reply", thread="conversation", body="Looking now.")


def open_row(page, name: str) -> None:
    """Opens the review by a click on the title of its row, and waits for its page."""
    row = rp.row(page, name)
    expect(row).to_be_visible()
    address = row.get_attribute("data-href")
    row.locator(f'a[href="{address}"]').first.click()
    page.wait_for_url(lambda url: urlsplit(url).path == address)


def back(page):
    return page.locator(cd("way-back")).locator(cd("back"))


def six_reviews(repo, coduck, note, server, isolated) -> dict[str, str]:
    """The reviews of the tests of New for you, by what each stands for, each opened after the one before:
    first, new for you since it is not reviewed yet, of CoDuck; seen, which the reviewer answered, so nothing in it is
    new; starred, new and starred, of CoDuck's server; done, finished; newest, new, with the label page; ready, which
    the reviewer approved and the author then said ready, new for that alone. The titles of seen and newest hold the
    word fold, no other does."""
    rp.seeded(isolated)
    made = {"first": rp.opened(coduck, repo.worktree, note)}
    made["seen"], _ = rp.branch_review(repo, coduck, note, "seen-one", "Fold the answered threads")
    made["starred"], _ = rp.branch_review(repo, coduck, note, "starred-one", "Count the starred rows", "-p", rp.SERVER_PRODUCT)
    made["done"], _ = rp.branch_review(repo, coduck, note, "done-one", "Finish the old review")
    look(server, made["seen"])
    server.done(made["done"]).expect_ok()
    pf.star(server, "reviews", made["starred"])
    # Activity counts in seconds: the newest and the ready review must be later than the first, and in that order.
    time.sleep(1.1)
    made["newest"], _ = rp.branch_review(repo, coduck, note, "newest-one", "Fold the newest threads", "-l", "page")
    made["ready"], tree = rp.branch_review(repo, coduck, note, "ready-one", "Say the review is ready")
    server.post_all(made["ready"], "approve").expect_ok()
    g.pushed(tree)
    time.sleep(1.1)
    coduck.ok(tree, "review", "ready")
    return made


# ==== the count on the Reviews tab


def test_the_reviews_tab_counts_what_is_new_for_you_on_every_page(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note)
    other, _ = rp.branch_review(repo, coduck, note, "server-rows", "Answer the rows from the server", "-p", rp.SERVER_PRODUCT)
    count = npg.new_count(tab)
    word = npg.app_tab(tab, "reviews")

    for address in ("/", "/projects", "/issues", "/products", "/inbox", f"/reviews/{first}", "/reviews"):
        tab.goto(server.url(address))

        expect(count).to_have_attribute("data-n", "2")
        expect(count).to_have_text("2")
        expect(count).to_have_attribute("href", "/reviews?state=new")
        expect(count).to_have_attribute("title", npg.tooltip(2))
        expect(pf.app_bar(tab).get_by_role("link", name="2 reviews new for you", exact=True)).to_have_count(1)
        expect(word).to_have_text("Reviews")
        expect(word).to_have_attribute("href", "/reviews")
        assert count.evaluate("(el) => el.tagName") == "A"
        assert count.evaluate("(el) => !!el.closest('nav[aria-label=\"Pages\"]')")
        assert count.evaluate("(el, word) => !!(word.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)", word.element_handle())
        mine, words, projects = count.bounding_box(), word.bounding_box(), npg.app_tab(tab, "projects").bounding_box()
        assert mine and words and projects
        assert words["x"] < mine["x"] and mine["x"] + mine["width"] <= projects["x"]
        assert mine["y"] < words["y"] + words["height"] and words["y"] < mine["y"] + mine["height"]

    expect(word).to_have_attribute("aria-current", "page")
    expect(state_button(tab, "new")).to_have_attribute("data-n", "2")
    expect(tab).to_have_title("(2) Reviews: CoDuck")

    tab.goto(rp.address(server, first))
    expect(count).to_have_attribute("data-n", "2")
    expect(word).to_have_attribute("aria-current", "page")

    look(server, first)
    tab.goto(server.url("/projects"))

    expect(count).to_have_attribute("data-n", "1")
    expect(count).to_have_attribute("title", npg.tooltip(1))
    expect(tab).to_have_title("Projects: CoDuck")

    look(server, other)

    expect(count).to_have_count(0)


def test_the_count_waits_for_the_first_listing_and_a_failed_read_keeps_its_number(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    rp.branch_review(repo, coduck, note, "second-one", "Draw the second row")
    count = npg.new_count(tab)
    first = rp.held(tab, "GET", LISTING)
    tab.goto(server.url("/projects"))
    rp.pumped(tab, lambda: first.seen >= 1, what="the first read of the listing held")
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "0")
    tab.wait_for_timeout(500)

    expect(count).to_have_count(0)

    first.release()

    expect(count).to_have_attribute("data-n", "2")

    failing = pf.failing(tab, lambda method, url: method == "GET" and urlsplit(url).path == LISTING)
    rp.branch_review(repo, coduck, note, "third-one", "Draw the third row")
    rp.pumped(tab, lambda: len(failing.failed) >= 1, timeout=15, what="a read of the listing failed")
    tab.wait_for_timeout(500)

    expect(count).to_have_attribute("data-n", "2")
    expect(count).to_have_text("2")

    failing.on = False

    expect(count).to_have_attribute("data-n", "3")


def test_above_99_the_count_reads_99_plus_and_leaves_out_what_cannot_be_read(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    npg.many_new(tab, 120, refused=["1-coduck:cannot-be-read"])
    count = npg.new_count(tab)

    tab.goto(server.url("/issues"))

    expect(count).to_have_attribute("data-n", "120")
    expect(count).to_have_text("99+")
    expect(count).to_have_attribute("title", npg.tooltip(120))


def test_the_count_follows_the_listing_with_no_reload_and_says_nothing(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    count = npg.new_count(tab)
    tab.goto(server.url("/projects"))
    expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "0")
    tab.evaluate(npg.MARK)
    tab.wait_for_timeout(500)
    expect(count).to_have_count(0)

    rp.opened(coduck, repo.worktree, note)

    expect(count).to_have_attribute("data-n", "1", timeout=FOLLOWS_MS)
    assert npg.stayed(tab)
    assert count.evaluate(QUIET)


def test_the_count_opens_the_list_at_new_for_you_and_the_word_at_open(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note)
    seen, _ = rp.branch_review(repo, coduck, note, "seen-one", "Fold the answered threads")
    look(server, seen)
    tab.goto(server.url("/projects"))
    expect(npg.new_count(tab)).to_have_attribute("data-n", "1")

    npg.new_count(tab).click()

    tab.wait_for_url(server.url("/reviews?state=new"))
    expect(state_button(tab, "new")).to_have_attribute("aria-pressed", "true")
    pf.expect_sections(tab, [], [first], hook="row")
    expect(tab.locator(cd("menu-panel"))).to_have_count(0)
    expect(tab).to_have_title("(1) Reviews: CoDuck")

    npg.app_tab(tab, "reviews").click()

    tab.wait_for_url(server.url("/reviews"))
    expect(state_button(tab, "open")).to_have_attribute("aria-pressed", "true")
    rp.expect_shown(pf.section(tab, REST), [first, seen])


def test_on_the_list_the_count_shows_new_for_you_in_place_at_the_first_pages(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    rp.opened(coduck, repo.worktree, note)
    npg.many_new(tab, 30)
    count = npg.new_count(tab)
    tab.goto(server.url("/reviews?q=made&state=all&page=2"))
    pf.expect_pager(tab, REST, 2, 2, "26 to 30 of 30")
    expect(count).to_have_attribute("data-n", "30")
    tab.evaluate(npg.MARK)

    with tab.context.expect_page() as opening:
        count.click(modifiers=["ControlOrMeta"])
    elsewhere = opening.value
    try:
        elsewhere.wait_for_url(server.url("/reviews?state=new"))
    finally:
        elsewhere.close()
    assert query(tab) == {"q": ["made"], "state": ["all"], "page": ["2"]}

    count.click()

    pf.until(lambda: query(tab) == {"q": ["made"], "state": ["new"]}, what="the list at New for you with the words kept")
    expect(state_button(tab, "new")).to_have_attribute("aria-pressed", "true")
    pf.expect_pager(tab, REST, 1, 2, "1 to 25 of 30")
    pf.expect_pager(tab, STARRED, 1, 1, "none")
    assert npg.stayed(tab)


# ==== New for you on the Reviews list


def test_new_for_you_is_the_first_state_of_the_list_and_has_an_address_of_its_own(repo, coduck, note, server, isolated, tab):
    made = six_reviews(repo, coduck, note, server, isolated)
    new, opened = state_button(tab, "new"), state_button(tab, "open")
    tab.goto(server.url("/reviews"))

    rp.expect_shown(pf.section(tab, REST), [made[which] for which in ("first", "seen", "newest", "ready")])
    assert pf.bar(tab, "reviews").locator(cd("bar-state")).evaluate_all(STATES) == ["new", "open", "done", "all"]
    expect(opened).to_have_attribute("aria-pressed", "true")
    expect(new).to_have_attribute("aria-pressed", "false")
    expect(new).to_contain_text("New for you")
    expect(new).to_have_attribute("data-n", "4")
    clock = rp.row(tab, made["first"]).locator(cd("new-mark")).locator("svg").evaluate("(el) => el.innerHTML")
    assert new.locator("svg").evaluate("(el) => el.innerHTML") == clock

    new.click()

    expect(tab).to_have_url(server.url("/reviews?state=new"))
    expect(new).to_have_attribute("aria-pressed", "true")
    expect(opened).to_have_attribute("aria-pressed", "false")

    opened.click()

    expect(tab).to_have_url(server.url("/reviews"))

    new.focus()
    tab.keyboard.press("Enter")

    expect(tab).to_have_url(server.url("/reviews?state=new"))
    expect(new).to_have_attribute("aria-pressed", "true")

    address = f"/reviews?q=fold&state=new&product={rp.PRODUCT}&project=none&label=page"
    tab.goto(server.url(address))

    pf.expect_sections(tab, [], [made["newest"]], hook="row")
    expect(new).to_have_attribute("aria-pressed", "true")
    expect(tab.locator(cd("list-search"))).to_have_value("fold")
    assert (pf.chosen(tab, "product"), pf.chosen(tab, "project"), pf.chosen(tab, "label")) == ([rp.PRODUCT], ["none"], ["page"])
    expect(tab).to_have_url(server.url(address))

    tab.reload()

    pf.expect_sections(tab, [], [made["newest"]], hook="row")
    expect(tab).to_have_url(server.url(address))


def test_new_for_you_keeps_what_is_new_through_the_other_filters_in_sections_by_activity(repo, coduck, note, server, isolated, tab):
    made = six_reviews(repo, coduck, note, server, isolated)
    tab.goto(server.url("/reviews"))
    rp.expect_shown(pf.section(tab, REST), [made[which] for which in ("first", "seen", "newest", "ready")])
    open_hooks = rp.row(tab, made["first"]).evaluate(HOOKS)

    tab.goto(server.url("/reviews?state=new"))

    pf.expect_sections(tab, [made["starred"]], [made["ready"], made["newest"], made["first"]], hook="row")
    for value, n in (("new", 4), ("open", 5), ("done", 1), ("all", 6)):
        expect(state_button(tab, value)).to_have_attribute("data-n", str(n))
    expect(npg.new_count(tab)).to_have_attribute("data-n", "4")
    ready = rp.row(tab, made["ready"])
    expect(ready.locator(cd("new-mark"))).to_have_attribute("data-reason", "ready")
    expect(ready.locator(cd("status"))).to_have_attribute("data-status", "ready")
    expect(pf.facet_value(tab, "product", rp.PRODUCT)).to_have_attribute("data-n", "3")
    expect(pf.facet_value(tab, "product", rp.SERVER_PRODUCT)).to_have_attribute("data-n", "1")
    assert rp.row(tab, made["first"]).evaluate(HOOKS) == open_hooks

    tab.locator(cd("list-search")).fill("fold")

    pf.expect_sections(tab, [], [made["newest"]], hook="row")
    for value, n in (("new", 1), ("open", 2), ("done", 0), ("all", 2)):
        expect(state_button(tab, value)).to_have_attribute("data-n", str(n))
    expect(npg.new_count(tab)).to_have_attribute("data-n", "4")

    pf.facet_value(tab, "product", rp.PRODUCT).click()

    pf.expect_sections(tab, [], [made["newest"]], hook="row")
    expect(state_button(tab, "new")).to_have_attribute("data-n", "1")


def test_an_empty_new_for_you_says_that_nothing_is_new_and_with_a_filter_what_it_says_today(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    review = rp.opened(coduck, repo.worktree, note)
    look(server, review)
    empty = pf.section(tab, REST).locator(cd("empty"))

    tab.goto(server.url("/reviews?state=new"))

    pf.expect_sections(tab, [], [], hook="row")
    expect(state_button(tab, "new")).to_have_attribute("aria-pressed", "true")
    expect(empty).to_have_text(NOTHING_NEW)
    pf.expect_pager(tab, REST, 1, 1, "none")

    tab.locator(cd("list-search")).fill("fold")

    expect(empty).to_have_text(NO_MATCH)

    tab.goto(server.url(f"/reviews?state=new&product={rp.PRODUCT}"))

    pf.expect_sections(tab, [], [], hook="row")
    expect(empty).to_have_text(NO_MATCH)

    tab.goto(server.url("/reviews"))

    rp.expect_shown(pf.section(tab, REST), [review])


def test_a_starred_review_new_for_you_keeps_the_words_of_an_empty_everything_else_as_today(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    seen = rp.opened(coduck, repo.worktree, note)
    starred, _ = rp.branch_review(repo, coduck, note, "starred-one", "Count the starred rows")
    look(server, seen)
    pf.star(server, "reviews", starred)
    empty = pf.section(tab, REST).locator(cd("empty"))

    tab.goto(server.url("/reviews?state=new"))

    pf.expect_sections(tab, [starred], [], hook="row")
    expect(state_button(tab, "new")).to_have_attribute("aria-pressed", "true")
    expect(empty).to_have_text(NO_MATCH)

    look(server, starred)

    pf.expect_sections(tab, [], [], hook="row")
    expect(empty).to_have_text(NOTHING_NEW)


def test_pin_this_view_at_new_for_you_pins_state_new(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    review = rp.opened(coduck, repo.worktree, note)
    pin = pf.view_pin(tab, "reviews")
    dialog = pf.dialog(tab, "view-pin")
    tab.goto(server.url("/reviews?state=new"))
    pf.expect_sections(tab, [], [review], hook="row")

    pin.click()

    expect(dialog).to_be_visible()
    expect(dialog.locator(cd("field", field="name"))).to_have_value("")

    dialog.locator(cd("field", field="name")).fill("New for me")
    dialog.locator(cd("dialog-ok")).click()

    expect(dialog).to_have_count(0)
    expect(pin).to_have_text("Pinned")
    expect(pin).to_have_attribute("data-name", "New for me")
    assert pf.views_of(server)[-1] == {"name": "New for me", "page": "reviews", "query": "state=new"}
    expect(tab.locator(cd("page-count"))).to_have_text("the pinned view New for me")


def test_a_row_opened_from_new_for_you_names_it_on_the_way_back(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    first = rp.opened(coduck, repo.worktree, note)
    starred, _ = rp.branch_review(repo, coduck, note, "starred-one", "Count the starred rows")
    pf.star(server, "reviews", starred)
    tab.goto(server.url("/reviews?state=new"))
    pf.expect_sections(tab, [starred], [first], hook="row")

    open_row(tab, first)

    expect(back(tab)).to_have_text("Reviews (new for you)")
    expect(back(tab)).to_have_attribute("href", "/reviews?state=new")

    tab.goto(server.url("/reviews?state=new"))
    pf.expect_sections(tab, [starred], [first], hook="row")
    open_row(tab, starred)

    expect(back(tab)).to_have_text("Reviews: starred (new for you)")

    pf.pin_view(server, "reviews", "New for me", "state=new")
    tab.goto(server.url("/reviews?state=new"))
    expect(pf.view_pin(tab, "reviews")).to_have_text("Pinned")
    pf.expect_sections(tab, [starred], [first], hook="row")
    open_row(tab, first)

    expect(back(tab)).to_have_text("New for me")
