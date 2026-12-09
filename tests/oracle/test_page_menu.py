"""Rule 57: the menu of the open and the ready reviews behind the button at the left of every top bar, and the title
of a review in its head, driven through the page's data-cd test hooks."""

import re
import time
from itertools import pairwise
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import reviewpage as rp
import statefixtures as sf

expect.set_options(timeout=10_000)

REVIEWS = "(rows) => rows.map((row) => row.dataset.review)"
GROUPS = "(groups) => groups.map((group) => group.dataset.group)"
FOLLOWS = "([first, then]) => Boolean(first.compareDocumentPosition(then) & Node.DOCUMENT_POSITION_FOLLOWING)"
# The width of n characters of the element's own font, which is what nch means.
CH = """(el, n) => {
  const probe = document.createElement("span");
  probe.style.cssText = `display: inline-block; width: ${n}ch`;
  el.append(probe);
  const width = probe.getBoundingClientRect().width;
  probe.remove();
  return width;
}"""
WHOLE = "(el) => el.scrollWidth <= el.clientWidth && getComputedStyle(el).display !== 'none'"
SIDEWAYS = "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"
WIDTHS = (1600, 1280, 1000, 900)
TOP_BAR = ["review-state", "top-title", "num", "mode", "post-all"]
NAMES = {"short": ("demo", "feature", "main"), "long": ("coduck-review-page", "cut-long-titles-in-the-top-bar", "upstream/v2.0-cyanoptera")}
DOCS = "3-duck-docs"
FORTY = "a-repository-whose-name-takes-forty-char"
LONG_TITLE = "Cut a long review title in the top bar so that it never runs into the branch name after it"


@pytest.fixture
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def page(browser):
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    assert errors == []


def pumped(page, check, timeout: float = 10) -> None:
    """Waits until check holds while letting the page run, so that its routed requests reach their handlers."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        page.wait_for_timeout(100)


def expect_rows(scope, expected: list[str]) -> None:
    """Waits until the scope shows a row for exactly the reviews expected, in their order."""
    deadline = time.monotonic() + 10
    while (found := scope.locator("[data-cd=row], [data-cd=menu-row]").evaluate_all(REVIEWS)) != expected:
        if time.monotonic() > deadline:
            raise AssertionError(f"the rows are {found}, not {expected}")
        time.sleep(0.1)


def section(page, name: str):
    return page.locator(f"[data-cd=section][data-section={name}]")


def panel(page):
    return page.locator("[data-cd=menu-panel]")


def group(page, name: str):
    return panel(page).locator(f"[data-cd=menu-group][data-group={name}]")


def menu_row(page, review: str):
    return panel(page).locator(f'[data-cd=menu-row][data-review="{review}"]')


def is_listing(url: str) -> bool:
    return urlsplit(url).path == "/api/reviews"


def holding(held: list, hold: dict):
    """A route handler that keeps each request while hold["now"] is true and lets every other one through."""

    def handle(route) -> None:
        if hold["now"]:
            held.append(route)
        else:
            route.continue_()

    return handle


def expect_groups(page, open_reviews: list[str], ready_reviews: list[str]) -> None:
    expect(panel(page).locator("[data-cd=menu-group]")).to_have_count(2)
    assert panel(page).locator("[data-cd=menu-group]").evaluate_all(GROUPS) == ["open", "ready"]
    for name, title, reviews in (("open", "Open", open_reviews), ("ready", "Ready", ready_reviews)):
        expect(group(page, name).locator("[data-cd=menu-heading]")).to_contain_text(title)
        expect(group(page, name).locator("[data-cd=menu-count]")).to_have_text(str(len(reviews)))
        expect_rows(group(page, name), reviews)


def follows(page, first, then) -> bool:
    return page.evaluate(FOLLOWS, [first.element_handle(), then.element_handle()])


def overlaps(one: dict, other: dict) -> bool:
    """Whether two boxes share more than half a pixel each way."""
    return all(one[at] + one[size] > other[at] + 0.5 and other[at] + other[size] > one[at] + 0.5 for at, size in (("x", "width"), ("y", "height")))


def box(locator) -> dict:
    found = locator.bounding_box()
    assert found is not None
    return found


def right(locator) -> float:
    b = box(locator)
    return b["x"] + b["width"]


def test_the_menu_lists_open_and_ready_reviews(repo, coduck, server, note, page, tmp_path, isolated):
    rp.seeded(isolated, {f"projects/{DOCS}.md": sf.project("Duck docs")})
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    unreviewed = rp.opened(coduck, repo.worktree, note)
    approved = g.branch_worktree(repo, "approved", {"approved.txt": "approved\n"}, "Add approved")
    approved_review = rp.opened(coduck, approved, note, "# Add approved\n", "-i", DOCS)
    coduck.ok(approved, "review", "comment", "approved.txt:1", note("Is one line enough?"))
    coduck.ok(approved, "review", "note", "add", note("Waits for owner/demo#7."))
    ready = g.branch_worktree(repo, "ready", {"ready.txt": "ready\n"}, "Add ready")
    ready_review = rp.opened(coduck, ready, note, "# Add ready\n")
    finished = g.branch_worktree(repo, "finished", {"finished.txt": "finished\n"}, "Add finished")
    finished_review = rp.opened(coduck, finished, note, "# Add finished\n")
    other_review = rp.opened(coduck, other.worktree, note, "# Change the other repo\n")
    server.post_all(approved_review, "approve").expect_ok()
    server.post_all(ready_review, "approve").expect_ok()
    g.pushed(ready)
    coduck.ok(ready, "review", "ready")
    server.done(finished_review).expect_ok()

    page.goto(server.url("/reviews"))
    expect(section(page, "rest").locator("[data-cd=row]")).to_have_count(4)
    in_the_list = [name for name in section(page, "rest").locator("[data-cd=row]").evaluate_all(REVIEWS) if name != ready_review]
    assert sorted(in_the_list) == sorted([unreviewed, approved_review, other_review])

    page.locator("[data-cd=menu]").click()

    expect_groups(page, in_the_list, [ready_review])
    first = menu_row(page, unreviewed)
    expect(first.locator("[data-cd=new-mark]")).to_have_attribute("data-reason", "unreviewed")
    expect(first.locator("[data-cd=new-mark]")).to_have_text(re.compile(r"^Not reviewed yet, \d+m$"))
    expect(first.locator("[data-cd=new-mark]")).to_have_attribute("title", re.compile("you have not written in it yet$"))
    expect(first.locator("[data-cd=status]")).to_have_count(0)
    expect(first.locator("[data-cd=menu-title]")).to_have_text(g.TITLE)
    expect(first.locator("[data-cd=menu-where]")).to_have_text("feature")
    second = menu_row(page, approved_review)
    expect(second.locator("[data-cd=new-mark]")).to_have_count(0)
    expect(second.locator("[data-cd=status]")).to_have_attribute("data-status", "approved")
    assert second.text_content() == "Approved" + "Add approved" + "approved"
    third = menu_row(page, ready_review)
    expect(third.locator("[data-cd=new-mark]")).to_have_attribute("data-reason", "ready")
    expect(third.locator("[data-cd=status]")).to_have_count(0)
    for each in (first, second, third):
        assert box(each)["height"] < 2 * box(each.locator("[data-cd=menu-title]"))["height"]
    assert follows(page, panel(page).locator("[data-cd=menu-group]").last, panel(page).locator("[data-cd=menu-all]"))

    for address in (f"/reviews/{approved_review}", "/reviews/99"):
        page.goto(server.url(address))
        expect(page.locator("[data-cd=review-head], [data-cd=not-found]")).to_have_count(1)
        page.locator("[data-cd=menu]").click()
        expect_groups(page, in_the_list, [ready_review])

    for name in (unreviewed, approved_review, ready_review, other_review):
        server.done(name).expect_ok()
    page.goto(server.url("/reviews?state=done"))
    expect(section(page, "rest").locator("[data-cd=row]")).to_have_count(5)
    page.locator("[data-cd=menu]").click()

    expect_groups(page, [], [])
    expect(group(page, "open").locator("[data-cd=menu-empty]")).to_have_text("No review is open.")
    expect(group(page, "ready").locator("[data-cd=menu-empty]")).to_have_text("No review is ready.")


def test_a_menu_row_opens_its_review_and_marks_the_one_shown(repo, coduck, server, note, page):
    first = rp.opened(coduck, repo.worktree, note)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    other = rp.opened(coduck, second, note, "# Add second\n")
    heading = page.locator("[data-cd=review-head] [data-cd=top-title]")
    page.goto(server.url(f"/reviews/{first}"))
    expect(heading).to_contain_text(g.TITLE)
    page.evaluate("() => { window.stayed = true; }")
    page.locator("[data-cd=menu]").click()

    shown = menu_row(page, first)
    expect(shown).to_have_attribute("aria-current", "page")
    expect(menu_row(page, other)).not_to_have_attribute("aria-current", "page")

    shown.click()
    page.wait_for_timeout(500)

    expect(panel(page)).to_be_visible()
    assert page.evaluate("() => window.stayed") is True
    assert urlsplit(page.url).path == f"/reviews/{first}"

    for gesture in ({"button": "middle"}, {"modifiers": ["ControlOrMeta"]}):
        with page.context.expect_page() as opened:
            menu_row(page, other).click(**gesture)
        opened.value.close()

        expect(panel(page)).to_be_visible()
        assert urlsplit(page.url).path == f"/reviews/{first}"

    page.evaluate("() => window.addEventListener('click', (e) => e.preventDefault(), { once: true })")
    menu_row(page, other).click()

    expect(panel(page)).to_have_count(0)
    assert page.evaluate("() => window.stayed") is True

    page.locator("[data-cd=menu]").click()
    menu_row(page, other).click()

    expect(heading).to_contain_text("Add second")
    assert urlsplit(page.url).path == f"/reviews/{other}"
    expect(panel(page)).to_have_count(0)

    page.locator("[data-cd=menu]").click()
    expect(menu_row(page, other)).to_have_attribute("aria-current", "page")
    page.locator("[data-cd=menu-all]").click()

    expect(section(page, "rest").locator("[data-cd=row]")).to_have_count(2)
    assert urlsplit(page.url).path == "/reviews"

    page.locator("[data-cd=menu]").click()
    expect(panel(page).locator("[aria-current]")).to_have_count(0)
    menu_row(page, first).click()

    expect(heading).to_contain_text(g.TITLE)
    assert urlsplit(page.url).path == f"/reviews/{first}"


def test_the_menu_closes(repo, coduck, server, note, page):
    name = rp.opened(coduck, repo.worktree, note)
    button = page.locator("[data-cd=menu]")
    for address, outside in ((f"/reviews/{name}", "[data-cd=review-facts]"), ("/reviews", "[data-cd=section][data-section=starred] [data-cd=empty]")):
        page.goto(server.url(address))
        expect(page.locator(outside)).to_be_visible()
        expect(button).to_have_attribute("aria-label", "New for you")
        expect(button).to_have_attribute("title", "New for you: your pinned projects, the reviews that need you, and the latest issues")
        assert follows(page, button, page.locator("#appbar [data-cd=brand]"))
        expect(panel(page)).to_have_count(0)

        button.click()

        expect(panel(page)).to_be_visible()
        expect(button).to_have_attribute("aria-expanded", "true")

        panel(page).locator("[data-cd=menu-heading]").first.click()

        expect(panel(page)).to_be_visible()

        page.keyboard.press("Escape")

        expect(panel(page)).to_have_count(0)
        expect(button).to_have_attribute("aria-expanded", "false")

        button.click()
        expect(panel(page)).to_be_visible()
        outer = box(page.locator(outside))
        assert outer["x"] + outer["width"] - 20 > right(panel(page))
        page.locator(outside).click(position={"x": outer["width"] - 20, "y": 8})

        expect(panel(page)).to_have_count(0)

        button.click()
        expect(panel(page)).to_be_visible()
        button.click()

        expect(panel(page)).to_have_count(0)
        expect(button).to_have_attribute("aria-expanded", "false")


def test_the_menu_follows_a_changed_listing_while_open(repo, coduck, server, note, page, isolated):
    first = rp.opened(coduck, repo.worktree, note)
    held: list = []
    hold = {"now": True}
    reads: list = []
    page.on("request", lambda request: reads.append(request.url) if is_listing(request.url) else None)
    page.route(is_listing, holding(held, hold))
    loading = panel(page).locator("[data-cd=menu-loading]")

    page.goto(server.url(f"/reviews/{first}"))
    expect(page.locator("[data-cd=commit-list] [data-cd=commit]")).to_have_count(1)
    page.locator("[data-cd=menu]").click()

    expect(loading).to_have_text("Loading the reviews")
    expect(panel(page).locator("[data-cd=menu-group]")).to_have_count(0)
    page.evaluate("() => { window.panelBefore = document.querySelector('[data-cd=menu-panel]'); window.bodyBefore = document.querySelector('#body').firstElementChild; }")

    hold["now"] = False
    for route in held:
        route.continue_()

    expect_groups(page, [first], [])
    expect(loading).to_have_count(0)
    count = len(reads)
    page.keyboard.press("Escape")
    page.locator("[data-cd=menu]").click()
    expect_groups(page, [first], [])
    page.wait_for_timeout(500)
    assert len(reads) == count
    page.evaluate("() => { window.panelBefore = document.querySelector('[data-cd=menu-panel]'); }")

    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    other = rp.opened(coduck, second, note, "# Add second\n")

    expect(menu_row(page, other)).to_have_count(1)
    expect(group(page, "open").locator("[data-cd=menu-count]")).to_have_text("2")

    server.post_all(other, "approve").expect_ok()

    expect(menu_row(page, other).locator("[data-cd=status]")).to_have_attribute("data-status", "approved")

    g.pushed(second)
    coduck.ok(second, "review", "ready")

    expect_groups(page, [first], [other])
    assert page.evaluate("() => document.querySelector('[data-cd=menu-panel]') === window.panelBefore")
    assert page.evaluate("() => document.querySelector('#body').firstElementChild === window.bodyBefore")

    hold["now"] = True
    page.goto(server.url("/reviews"))
    page.locator("[data-cd=menu]").click()

    expect(loading).to_have_text("Loading the reviews")

    hold["now"] = False
    for route in held[1:]:
        route.continue_()

    expect_groups(page, [first], [other])
    expect_rows(section(page, "rest"), [other, first])
    page.evaluate("() => { window.panelBefore = document.querySelector('[data-cd=menu-panel]'); }")

    g.wait_past(g.committer_time(rp.store(isolated), g.review_ref(other)))
    third = g.branch_worktree(repo, "third", {"third.txt": "third\n"}, "Add third")
    last = rp.opened(coduck, third, note, "# Add third\n")

    expect(menu_row(page, last)).to_have_count(1)
    expect_rows(section(page, "rest"), [last, other, first])
    assert page.evaluate("() => document.querySelector('[data-cd=menu-panel]') === window.panelBefore")

    page.set_viewport_size({"width": 760, "height": 900})
    changed = box(section(page, "rest").locator(f'[data-cd=row][data-name="{last}"]'))
    edge = min(right(panel(page)), changed["x"] + changed["width"])
    assert changed["x"] < edge
    point = [(changed["x"] + edge) / 2, changed["y"] + changed["height"] / 2]
    assert page.evaluate("([x, y]) => Boolean(document.elementFromPoint(x, y).closest('[data-cd=menu-panel]'))", point)


def test_the_menu_keeps_the_keyboards_focus(repo, coduck, server, note, page):
    first = rp.opened(coduck, repo.worktree, note)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    row = menu_row(page, rp.opened(coduck, second, note, "# Add second\n"))
    button = page.locator("[data-cd=menu]")
    page.goto(server.url(f"/reviews/{first}"))
    expect(page.locator("[data-cd=new-badge]")).to_be_visible()

    page.keyboard.press("Tab")
    expect(button).to_be_focused()
    page.keyboard.press("Enter")

    expect(panel(page)).to_be_visible()
    expect(button).to_be_focused()

    for _ in range(3):
        page.keyboard.press("Tab")
        if row.evaluate("(el) => el === document.activeElement"):
            break
    expect(row).to_be_focused()

    third = g.branch_worktree(repo, "third", {"third.txt": "third\n"}, "Add third")
    last = rp.opened(coduck, third, note, "# Add third\n")

    expect(menu_row(page, last)).to_have_count(1)
    expect(row).to_be_focused()

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A reply that redraws the review."))

    expect(page.locator("[data-cd=thread][data-thread=conversation]")).to_contain_text("A reply that redraws the review.")
    expect(row).to_be_focused()

    page.keyboard.press("Escape")

    expect(panel(page)).to_have_count(0)
    expect(button).to_be_focused()

    page.keyboard.press("Enter")
    expect(panel(page)).to_be_visible()
    page.keyboard.press("Enter")

    expect(panel(page)).to_have_count(0)
    expect(button).to_be_focused()


def test_the_ages_in_the_menu_move_with_the_minute(repo, coduck, server, note, page):
    name = rp.opened(coduck, repo.worktree, note)
    page.clock.install()
    page.goto(server.url("/"))
    expect(page.locator("[data-cd=new-badge]")).to_have_attribute("data-count", "1")
    page.locator("[data-cd=menu]").click()
    mark = menu_row(page, name).locator("[data-cd=new-mark]")
    expect(mark).to_have_text("Not reviewed yet, 1m")

    page.clock.fast_forward("02:00")

    expect(mark).to_have_text("Not reviewed yet, 2m")


def test_the_review_title_in_the_top_bar_is_no_menu(repo, coduck, server, note, page):
    name = rp.opened(coduck, repo.worktree, note)
    bar = page.locator(".topbar")
    title = bar.locator("[data-cd=top-title]")
    page.goto(server.url(f"/reviews/{name}"))

    expect(title).to_have_text(g.TITLE)
    expect(bar).not_to_contain_text("#1")
    expect(bar).not_to_contain_text(f"{repo.name}/1")
    assert title.evaluate("(el) => !el.closest('button, a, [data-act]')")

    title.click()
    page.wait_for_timeout(300)

    expect(page.locator(".menu")).to_have_count(0)
    assert urlsplit(page.url).path == f"/reviews/{name}"


@pytest.mark.parametrize("names", sorted(NAMES))
def test_a_long_title_stays_inside_the_head_overlaps_nothing_and_never_scrolls_the_page_sideways(names, coduck, server, note, page, tmp_path, isolated):
    assert len(LONG_TITLE) == 90
    rp.seeded(isolated)
    repo_name, branch, base = NAMES[names]
    made = g.make_repo(tmp_path / "repos", name=repo_name)
    worktree = made.worktree if branch == g.BRANCH else g.branch_worktree(made, branch, {"more.txt": "more\n"}, "Add more")
    if "/" in base:
        g.add_setting(made.root, f"remote.{base.partition('/')[0]}.url", "https://example.test/coduck-upstream")
        g.fetched(made.root, base, g.commit_of(made.root, "main"))
    name = rp.opened(coduck, worktree, note, f"# {LONG_TITLE}\n\nA review with a long title.\n", "-b", base)
    forty = g.make_repo(tmp_path / "forty", name=FORTY)
    g.git(forty.worktree, "branch", "-m", "work")
    elsewhere = rp.opened(coduck, forty.worktree, note, "# Change the repo with the long name\n")
    bar = page.locator(".topbar")
    title = bar.locator("[data-cd=top-title]")
    page.goto(server.url(f"/reviews/{name}"))
    expect(page.locator("[data-cd=menu] [data-cd=new-badge]")).to_be_visible()
    title_floor = title.evaluate(CH, 12)

    titles = {}
    wide: dict[str, float] = {}
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 800})
        page.wait_for_timeout(200)

        expect(title).to_have_attribute("title", LONG_TITLE)
        assert title.evaluate("(el) => el.scrollWidth > el.clientWidth")
        boxes = {hook: box(bar.locator(f"[data-cd={hook}]")) for hook in TOP_BAR if hook != "top-title" or title.evaluate("(el) => el.clientWidth > 0")}
        shown = [hook for hook in TOP_BAR if hook in boxes]
        for one, then in pairwise(shown):
            assert boxes[one]["x"] + boxes[one]["width"] <= boxes[then]["x"] + 0.5, f"{one} runs into {then} at a window {width} wide"
        assert boxes["post-all"]["x"] + boxes["post-all"]["width"] <= width, f"Post all ends outside a window {width} wide"
        head, cut = box(bar), box(title)
        assert cut["x"] + cut["width"] <= head["x"] + head["width"] + 0.5, f"the title runs out of the head at a window {width} wide"
        for hook in shown:
            if hook != "top-title":
                assert not overlaps(cut, boxes[hook]), f"the title overlaps {hook} at a window {width} wide"
        assert not page.evaluate(SIDEWAYS), f"the page scrolls sideways at a window {width} wide"
        for whole in ("mode", "post-all"):
            assert bar.locator(f"[data-cd={whole}]").evaluate(WHOLE), f"{whole} is cut at a window {width} wide"
        titles[width] = title.evaluate("(el) => el.getBoundingClientRect().width")
        widths = {hook: box(bar.locator(f"[data-cd={hook}]"))["width"] for hook in ("mode",)}
        if width == WIDTHS[0]:
            wide = widths
        words_gone = not bar.locator(".mode-l").is_visible()
        # The room the bar has to spare beyond what the title gives at its least.
        spare = box(bar.locator(".grow"))["width"] + max(0, titles[width] - title_floor)
        if words_gone:
            assert spare < wide["mode"] - widths["mode"] + 0.5, f"Comments went before the title was down to 12 characters at {width}"
        if titles[width] < title_floor - 0.5:
            assert words_gone, f"the title went below 12 characters before Comments went at {width}"
            assert spare < 0.5, f"the title went below 12 characters while the bar had room to spare at {width}"

    assert titles[1600] >= titles[1280] >= titles[1000] >= titles[900]
    if names == "short":
        assert titles[1000] >= title_floor - 0.5

    page.locator("[data-cd=menu]").click()
    row = menu_row(page, elsewhere)
    where = row.locator("[data-cd=menu-where]")
    expect(where).to_have_attribute("title", elsewhere)
    expect(where).to_have_text("work")
    assert box(where)["width"] <= 0.35 * box(row)["width"]
    assert box(row.locator("[data-cd=menu-title]"))["width"] > 0
    assert panel(page).evaluate("(el) => el.scrollWidth <= el.clientWidth")
