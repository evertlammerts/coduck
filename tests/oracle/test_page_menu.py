"""Rule 57: the menu of the open and the ready reviews behind the button at the left of every top bar, and the title
of a review in its top bar, driven through the page's data-rl test hooks."""

import re
import time
from itertools import pairwise
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g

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
# The width a name's text has, the width its whole text needs, and 8 characters of its font.
ROOM = """(el) => {
  const style = getComputedStyle(el);
  const pad = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
  const probe = document.createElement("span");
  probe.style.cssText = "display: inline-block; width: 8ch";
  el.append(probe);
  const floor = probe.getBoundingClientRect().width;
  probe.remove();
  return [el.clientWidth - pad, el.scrollWidth - pad, floor];
}"""
WHOLE = "(el) => el.scrollWidth <= el.clientWidth && getComputedStyle(el).display !== 'none'"
WIDTHS = (1600, 1280, 1000, 900)
TOP_BAR = ["menu", "new-badge", "top-repo", "top-title", "base", "branch", "change-base", "mode", "post-all"]
NAMES = {"short": ("demo", "feature", "main"), "long": ("duckdb-python", "cut-long-titles-in-the-top-bar", "upstream/v2.0-cyanoptera")}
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
    while (found := scope.locator("[data-rl=row], [data-rl=menu-row]").evaluate_all(REVIEWS)) != expected:
        if time.monotonic() > deadline:
            raise AssertionError(f"the rows are {found}, not {expected}")
        time.sleep(0.1)


def section(page, name: str):
    return page.locator(f"[data-rl=section][data-section={name}]")


def panel(page):
    return page.locator("[data-rl=menu-panel]")


def group(page, name: str):
    return panel(page).locator(f"[data-rl=menu-group][data-group={name}]")


def menu_row(page, review: str):
    return panel(page).locator(f'[data-rl=menu-row][data-review="{review}"]')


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
    expect(panel(page).locator("[data-rl=menu-group]")).to_have_count(2)
    assert panel(page).locator("[data-rl=menu-group]").evaluate_all(GROUPS) == ["open", "ready"]
    for name, title, reviews in (("open", "Open", open_reviews), ("ready", "Ready", ready_reviews)):
        expect(group(page, name).locator("[data-rl=menu-heading]")).to_contain_text(title)
        expect(group(page, name).locator("[data-rl=menu-count]")).to_have_text(str(len(reviews)))
        expect_rows(group(page, name), reviews)


def follows(page, first, then) -> bool:
    return page.evaluate(FOLLOWS, [first.element_handle(), then.element_handle()])


def box(locator) -> dict:
    found = locator.bounding_box()
    assert found is not None
    return found


def right(locator) -> float:
    b = box(locator)
    return b["x"] + b["width"]


def test_the_menu_lists_open_and_ready_reviews(repo, redline, server, note, page, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    approved = g.branch_worktree(repo, "approved", {"approved.txt": "approved\n"}, "Add approved")
    redline.ok(approved, "open", "-p", "duck-docs", note("# Add approved\n"))
    redline.ok(approved, "comment", "approved.txt:1", note("Is one line enough?"))
    redline.ok(approved, "note", note("Waits for owner/demo#7."))
    ready = g.branch_worktree(repo, "ready", {"ready.txt": "ready\n"}, "Add ready")
    redline.ok(ready, "open", note("# Add ready\n"))
    finished = g.branch_worktree(repo, "finished", {"finished.txt": "finished\n"}, "Add finished")
    redline.ok(finished, "open", note("# Add finished\n"))
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))
    server.post_all(repo.name, 2, "approve").expect_ok()
    server.post_all(repo.name, 3, "approve").expect_ok()
    redline.ok(ready, "ready")
    server.done(repo.name, 4).expect_ok()

    page.goto(server.url("/"))
    expect(section(page, "ready").locator("[data-rl=row]")).to_have_count(1)
    in_the_list = section(page, "open").locator("[data-rl=row]").evaluate_all(REVIEWS)
    assert sorted(in_the_list) == ["demo/1", "demo/2", "other/1"]

    page.locator("[data-rl=menu]").click()

    expect_groups(page, in_the_list, ["demo/3"])
    first = menu_row(page, "demo/1")
    expect(first.locator("[data-rl=new-mark]")).to_have_attribute("data-reason", "unreviewed")
    expect(first.locator("[data-rl=new-mark]")).to_have_text(re.compile(r"^Not reviewed yet, \d+m$"))
    expect(first.locator("[data-rl=new-mark]")).to_have_attribute("title", re.compile("you have not written in it yet$"))
    expect(first.locator("[data-rl=status]")).to_have_count(0)
    expect(first.locator("[data-rl=menu-title]")).to_have_text(g.TITLE)
    expect(first.locator("[data-rl=menu-where]")).to_have_text("demo/1")
    second = menu_row(page, "demo/2")
    expect(second.locator("[data-rl=new-mark]")).to_have_count(0)
    expect(second.locator("[data-rl=status]")).to_have_attribute("data-status", "approved")
    assert second.text_content() == "Approved" + "Add approved" + "demo/2"
    third = menu_row(page, "demo/3")
    expect(third.locator("[data-rl=new-mark]")).to_have_attribute("data-reason", "ready")
    expect(third.locator("[data-rl=status]")).to_have_count(0)
    for each in (first, second, third):
        assert box(each)["height"] < 2 * box(each.locator("[data-rl=menu-title]"))["height"]
    assert follows(page, panel(page).locator("[data-rl=menu-group]").last, panel(page).locator("[data-rl=menu-all]"))

    for address in (f"/r/{repo.name}/2", f"/r/{repo.name}/99"):
        page.goto(server.url(address))
        expect(page.locator(".prhead, .notice.fail")).to_have_count(1)
        page.locator("[data-rl=menu]").click()
        expect_groups(page, in_the_list, ["demo/3"])

    for name, number in (("demo", 1), ("demo", 2), ("demo", 3), ("other", 1)):
        server.done(name, number).expect_ok()
    page.goto(server.url("/"))
    expect(section(page, "done").locator("[data-rl=row]")).to_have_count(5)
    page.locator("[data-rl=menu]").click()

    expect_groups(page, [], [])
    expect(group(page, "open").locator("[data-rl=menu-empty]")).to_have_text("No review is open.")
    expect(group(page, "ready").locator("[data-rl=menu-empty]")).to_have_text("No review is ready.")


def test_a_menu_row_opens_its_review_and_marks_the_one_shown(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(second, "open", note("# Add second\n"))
    heading = page.locator(".prhead h1")
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(heading).to_contain_text(g.TITLE)
    page.evaluate("() => { window.stayed = true; }")
    page.locator("[data-rl=menu]").click()

    shown = menu_row(page, "demo/1")
    expect(shown).to_have_attribute("aria-current", "page")
    expect(menu_row(page, "demo/2")).not_to_have_attribute("aria-current", "page")

    shown.click()
    page.wait_for_timeout(500)

    expect(panel(page)).to_be_visible()
    assert page.evaluate("() => window.stayed") is True
    assert urlsplit(page.url).path == f"/r/{repo.name}/1"

    for gesture in ({"button": "middle"}, {"modifiers": ["ControlOrMeta"]}):
        with page.context.expect_page() as opened:
            menu_row(page, "demo/2").click(**gesture)
        opened.value.close()

        expect(panel(page)).to_be_visible()
        assert urlsplit(page.url).path == f"/r/{repo.name}/1"

    page.evaluate("() => window.addEventListener('click', (e) => e.preventDefault(), { once: true })")
    menu_row(page, "demo/2").click()

    expect(panel(page)).to_have_count(0)
    assert page.evaluate("() => window.stayed") is True

    page.locator("[data-rl=menu]").click()
    menu_row(page, "demo/2").click()

    expect(heading).to_contain_text("Add second")
    assert urlsplit(page.url).path == f"/r/{repo.name}/2"
    expect(panel(page)).to_have_count(0)

    page.locator("[data-rl=menu]").click()
    expect(menu_row(page, "demo/2")).to_have_attribute("aria-current", "page")
    page.locator("[data-rl=menu-all]").click()

    expect(section(page, "open").locator("[data-rl=row]")).to_have_count(2)
    assert urlsplit(page.url).path == "/"

    page.locator("[data-rl=menu]").click()
    expect(panel(page).locator("[aria-current]")).to_have_count(0)
    menu_row(page, "demo/1").click()

    expect(heading).to_contain_text(g.TITLE)
    assert urlsplit(page.url).path == f"/r/{repo.name}/1"


def test_the_menu_closes(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    button = page.locator("[data-rl=menu]")
    for address, outside in ((f"/r/{repo.name}/1", ".prhead"), ("/", "[data-rl=section][data-section=open] .lsec-h")):
        page.goto(server.url(address))
        expect(page.locator(outside)).to_be_visible()
        expect(button).to_have_attribute("aria-label", "Reviews")
        expect(button).to_have_attribute("title", "Reviews")
        assert follows(page, button, page.locator(".topbar .brand"))
        expect(panel(page)).to_have_count(0)

        button.click()

        expect(panel(page)).to_be_visible()
        expect(button).to_have_attribute("aria-expanded", "true")

        panel(page).locator("[data-rl=menu-heading]").first.click()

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


def test_the_menu_follows_a_changed_listing_while_open(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    held: list = []
    hold = {"now": True}
    reads: list = []
    page.on("request", lambda request: reads.append(request.url) if is_listing(request.url) else None)
    page.route(is_listing, holding(held, hold))
    loading = panel(page).locator("[data-rl=menu-loading]")

    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(page.locator("[data-rl=commit-list] [data-rl=commit]")).to_have_count(1)
    page.locator("[data-rl=menu]").click()

    expect(loading).to_have_text("Loading the reviews")
    expect(panel(page).locator("[data-rl=menu-group]")).to_have_count(0)
    page.evaluate("() => { window.panelBefore = document.querySelector('[data-rl=menu-panel]'); window.bodyBefore = document.querySelector('#body').firstElementChild; }")

    hold["now"] = False
    for route in held:
        route.continue_()

    expect_groups(page, ["demo/1"], [])
    expect(loading).to_have_count(0)
    count = len(reads)
    page.keyboard.press("Escape")
    page.locator("[data-rl=menu]").click()
    expect_groups(page, ["demo/1"], [])
    page.wait_for_timeout(500)
    assert len(reads) == count
    page.evaluate("() => { window.panelBefore = document.querySelector('[data-rl=menu-panel]'); }")

    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(second, "open", note("# Add second\n"))

    expect(menu_row(page, "demo/2")).to_have_count(1)
    expect(group(page, "open").locator("[data-rl=menu-count]")).to_have_text("2")

    server.post_all(repo.name, 2, "approve").expect_ok()

    expect(menu_row(page, "demo/2").locator("[data-rl=status]")).to_have_attribute("data-status", "approved")

    redline.ok(second, "ready")

    expect_groups(page, ["demo/1"], ["demo/2"])
    assert page.evaluate("() => document.querySelector('[data-rl=menu-panel]') === window.panelBefore")
    assert page.evaluate("() => document.querySelector('#body').firstElementChild === window.bodyBefore")

    hold["now"] = True
    page.goto(server.url("/"))
    page.locator("[data-rl=menu]").click()

    expect(loading).to_have_text("Loading the reviews")

    hold["now"] = False
    for route in held[1:]:
        route.continue_()

    expect_groups(page, ["demo/1"], ["demo/2"])
    expect_rows(section(page, "open"), ["demo/1"])
    page.evaluate("() => { window.panelBefore = document.querySelector('[data-rl=menu-panel]'); window.rowBefore = document.querySelector('[data-rl=row]'); }")

    third = g.branch_worktree(repo, "third", {"third.txt": "third\n"}, "Add third")
    redline.ok(third, "open", note("# Add third\n"))

    expect(menu_row(page, "demo/3")).to_have_count(1)
    expect(page.locator("[data-rl=list-changed]")).to_be_visible()
    expect_rows(section(page, "open"), ["demo/1"])
    assert page.evaluate("() => document.querySelector('[data-rl=menu-panel]') === window.panelBefore")
    assert page.evaluate("() => document.querySelector('[data-rl=row]') === window.rowBefore")

    page.set_viewport_size({"width": 760, "height": 900})
    changed = box(page.locator("[data-rl=list-changed]"))
    edge = min(right(panel(page)), changed["x"] + changed["width"])
    assert changed["x"] < edge
    point = [(changed["x"] + edge) / 2, changed["y"] + changed["height"] / 2]
    assert page.evaluate("([x, y]) => Boolean(document.elementFromPoint(x, y).closest('[data-rl=menu-panel]'))", point)


def test_the_menu_keeps_the_keyboards_focus(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(second, "open", note("# Add second\n"))
    button = page.locator("[data-rl=menu]")
    row = menu_row(page, "demo/2")
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(page.locator("[data-rl=new-badge]")).to_be_visible()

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
    redline.ok(third, "open", note("# Add third\n"))

    expect(menu_row(page, "demo/3")).to_have_count(1)
    expect(row).to_be_focused()

    redline.ok(repo.worktree, "reply", "conversation", note("A reply that redraws the review."))

    expect(page.locator("[data-rl=thread][data-thread=conversation]")).to_contain_text("A reply that redraws the review.")
    expect(row).to_be_focused()

    page.keyboard.press("Escape")

    expect(panel(page)).to_have_count(0)
    expect(button).to_be_focused()

    page.keyboard.press("Enter")
    expect(panel(page)).to_be_visible()
    page.keyboard.press("Enter")

    expect(panel(page)).to_have_count(0)
    expect(button).to_be_focused()


def test_the_ages_in_the_menu_move_with_the_minute(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    page.clock.install()
    page.goto(server.url("/"))
    expect(page.locator("[data-rl=new-badge]")).to_have_attribute("data-count", "1")
    page.locator("[data-rl=menu]").click()
    mark = menu_row(page, "demo/1").locator("[data-rl=new-mark]")
    expect(mark).to_have_text("Not reviewed yet, 1m")

    page.clock.fast_forward("02:00")

    expect(mark).to_have_text("Not reviewed yet, 2m")


def test_the_review_title_in_the_top_bar_is_no_menu(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    bar = page.locator(".topbar")
    pill = bar.locator("[data-rl=top-repo]")
    title = bar.locator("[data-rl=top-title]")
    page.goto(server.url(f"/r/{repo.name}/1"))

    expect(pill).to_have_text(repo.name)
    expect(title).to_have_text(g.TITLE)
    assert follows(page, pill, title)
    assert follows(page, title, bar.locator("[data-rl=base]"))
    expect(bar).not_to_contain_text("#1")
    expect(bar).not_to_contain_text(f"{repo.name}/1")
    assert title.evaluate("(el) => !el.closest('button, a, [data-act]')")
    assert pill.evaluate("(el) => !el.closest('button, a, [data-act]')")

    title.click()
    page.wait_for_timeout(300)

    expect(page.locator(".menu")).to_have_count(0)
    assert urlsplit(page.url).path == f"/r/{repo.name}/1"


@pytest.mark.parametrize("names", sorted(NAMES))
def test_a_long_title_is_cut_in_the_top_bar_and_overlaps_nothing(names, redline, server, note, page, tmp_path):
    assert len(LONG_TITLE) == 90
    repo_name, branch, base = NAMES[names]
    made = g.make_repo(tmp_path / "repos", name=repo_name)
    worktree = made.worktree if branch == g.BRANCH else g.branch_worktree(made, branch, {"more.txt": "more\n"}, "Add more")
    if "/" in base:
        g.fetched(made.root, base, g.commit_of(made.root, "main"))
    redline.ok(worktree, "open", "-b", base, note(f"# {LONG_TITLE}\n\nA review with a long title.\n"))
    forty = g.make_repo(tmp_path / "forty", name=FORTY)
    redline.ok(forty.worktree, "open", note("# Change the repo with the long name\n"))
    bar = page.locator(".topbar")
    title = bar.locator("[data-rl=top-title]")
    page.goto(server.url(f"/r/{repo_name}/1"))
    expect(bar.locator("[data-rl=new-badge]")).to_be_visible()
    title_floor = title.evaluate(CH, 12)

    titles = {}
    wide: dict[str, float] = {}
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 800})
        page.wait_for_timeout(200)

        expect(title).to_have_attribute("title", LONG_TITLE)
        expect(bar.locator("[data-rl=top-repo]")).to_have_attribute("title", repo_name)
        expect(bar.locator("[data-rl=base]")).to_have_attribute("title", re.compile(f"^{re.escape(base)}"))
        expect(bar.locator("[data-rl=branch]")).to_have_attribute("title", branch)
        assert title.evaluate("(el) => el.scrollWidth > el.clientWidth")
        boxes = {hook: box(bar.locator(f"[data-rl={hook}]")) for hook in TOP_BAR if hook != "top-title" or title.evaluate("(el) => el.clientWidth > 0")}
        shown = [hook for hook in TOP_BAR if hook in boxes]
        for one, then in pairwise(shown):
            assert boxes[one]["x"] + boxes[one]["width"] <= boxes[then]["x"] + 0.5, f"{one} runs into {then} at a window {width} wide"
        assert boxes["post-all"]["x"] + boxes["post-all"]["width"] <= width, f"Post all ends outside a window {width} wide"
        for whole in ("mode", "post-all"):
            assert bar.locator(f"[data-rl={whole}]").evaluate(WHOLE), f"{whole} is cut at a window {width} wide"
        names_at = {hook: bar.locator(f"[data-rl={hook}]").evaluate(ROOM) for hook in ("top-repo", "base", "branch")}
        for hook, (room, natural, floor) in names_at.items():
            assert room >= min(natural, floor) - 0.5, f"{hook} is cut below 8 characters at a window {width} wide"
        titles[width] = title.evaluate("(el) => el.getBoundingClientRect().width")
        widths = {hook: box(bar.locator(f"[data-rl={hook}]"))["width"] for hook in ("mode", "new-badge")}
        if width == WIDTHS[0]:
            wide = widths
        words_gone = not bar.locator(".mode-l").is_visible()
        names_cut = any(room < natural - 0.5 for room, natural, _ in names_at.values())
        badge_alone = not bar.locator("[data-rl=new-badge] .nb-words").is_visible()
        # The room the bar has to spare beyond what the title and the names give at their least.
        spare = box(bar.locator(".grow"))["width"] + max(0, titles[width] - title_floor)
        cut_spare = spare + sum(room - min(natural, floor) for room, natural, floor in names_at.values())
        if words_gone:
            assert spare < wide["mode"] - widths["mode"] + 0.5, f"Comments went before the title was down to 12 characters at {width}"
        if names_cut:
            assert words_gone, f"a name was cut before Comments went at {width}"
        if badge_alone:
            assert words_gone, f"the badge lost its words before Comments went at {width}"
            assert cut_spare < wide["new-badge"] - widths["new-badge"] + 0.5, f"the badge lost its words before the names were down to 8 characters at {width}"
        if titles[width] < title_floor - 0.5:
            assert badge_alone, f"the title went below 12 characters before the badge lost its words at {width}"

    assert titles[1600] >= titles[1280] >= titles[1000] >= titles[900]
    if names == "short":
        assert titles[1600] == pytest.approx(title.evaluate(CH, 32), abs=0.5)
        assert titles[1000] >= title_floor - 0.5

    page.locator("[data-rl=menu]").click()
    row = menu_row(page, f"{FORTY}/1")
    where = row.locator("[data-rl=menu-where]")
    expect(where).to_have_attribute("title", f"{FORTY}/1")
    assert where.evaluate("(el) => el.scrollWidth > el.clientWidth")
    assert box(where)["width"] <= 0.35 * box(row)["width"]
    assert box(row.locator("[data-rl=menu-title]"))["width"] > 0
    assert panel(page).evaluate("(el) => el.scrollWidth <= el.clientWidth")
