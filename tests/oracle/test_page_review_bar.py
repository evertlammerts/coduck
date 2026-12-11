"""Rules 310 to 318: the review's bar of two lines, its first line and under it the tab row, both staying while the body
scrolls, with the facts below them; the tabs and the steps at one place on both tabs; the tab row in a narrow window;
the position words, kept through every redraw until the next step or a switch of tab; both step groups on both tabs;
the keys o and f, ] and [; and where the keys of a review act. Driven through the data-cd hooks."""

import re
from itertools import pairwise

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

ON = re.compile(rp.ON)
CLOSED = re.compile(r"\bclosed\b")
FIRST_LINE = ("review-state", "top-title", "star", "mode", "post-all")
LONG = "long.txt"
LONG_DESCRIPTION = g.DESCRIPTION + "".join(f"\nParagraph {n} of a description long enough to scroll the page.\n" for n in range(1, 81))
SIDEWAYS = "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"
# The right edge of whatever of an element and its descendants is drawn.
RIGHTMOST = """(el) => Math.max(...[el, ...el.querySelectorAll("*")]
  .map((x) => x.getBoundingClientRect()).filter((r) => r.width > 0 && r.height > 0).map((r) => r.right))"""
# The parts of the tab row in the order they stand in it, each with its left and right edge.
PARTS = """(row) => [...row.querySelectorAll("[data-cd=tab], [data-cd=tree-show], [data-cd=nav-group], #navpos")].map((el) => [
  el.id === "navpos" ? "navpos" : el.dataset.cd === "tab" ? `tab ${el.dataset.tab}` : el.dataset.cd === "nav-group" ? `nav-group ${el.dataset.kind}` : el.dataset.cd,
  el.getBoundingClientRect().left,
  el.getBoundingClientRect().right,
])"""
# Each step group: its kind, its label, and each of its controls as its direction, title and the key after it.
GROUPS = """(found) => found.map((el) => [el.dataset.kind, el.firstElementChild.textContent,
  Array.from(el.querySelectorAll("[data-act=nav]"), (b) => [Number(b.dataset.dir), b.title, b.nextElementSibling.textContent])])"""
# How far the top of the card of a path stands below the line 12 px under the top of the files column.
TO_LINE = """(path) => {
  const card = [...document.querySelectorAll("[data-cd=file]")].find((el) => el.dataset.path === path);
  return card.getBoundingClientRect().top - document.getElementById("col").getBoundingClientRect().top - 12;
}"""
SCROLLED = "() => document.querySelector('#ov, #col').scrollTop"
# What a key of the review can change: the tab shown, the position words, the scroll of the tab, the folded cards and
# the marks of files viewed, on the page and in the browser's storage.
STILL = """() => ({
  tabs: [...document.querySelectorAll("[data-cd=tab]")].filter((el) => el.classList.contains("on")).map((el) => el.dataset.tab),
  words: document.getElementById("navpos").textContent,
  top: document.querySelector("#ov, #col").scrollTop,
  folded: [...document.querySelectorAll("[data-cd=file]")].filter((el) => el.classList.contains("closed")).map((el) => el.dataset.path),
  viewed: document.querySelectorAll('[data-viewed="true"]').length,
  marks: Object.keys(localStorage).filter((key) => key.startsWith("coduck.viewed.")),
})"""


def tab_row(page):
    return page.locator(cd("review-tabs"))


def words(page):
    return page.locator("#navpos")


def long_review(repo, coduck, note) -> str:
    """The review of the demo branch with a long file added, so that its cards are calc.py, doc.md, long.txt and
    notes.txt in that order, and a description long enough to scroll Overview; answers its name."""
    g.commit_files(repo.worktree, {LONG: rp.numbered(400)}, "Add a long file")
    return rp.opened(coduck, repo.worktree, note, LONG_DESCRIPTION)


def with_a_thread(repo, coduck, note, server) -> tuple[str, str]:
    """The review of the demo branch with one thread on doc.md; answers its name and the thread's id."""
    name = rp.opened(coduck, repo.worktree, note)
    tid = server.new_thread(name, path="doc.md", side="new", lines=(21, 21), commit=g.head(repo.worktree), body="Say which status.")
    return name, tid


def shown_tab(page, which: str) -> None:
    rp.tab_button(page, which).click()
    expect(rp.tab_button(page, which)).to_have_class(ON)


def tree_shown(page, shown: bool) -> None:
    """Shows or hides the file tree of Files changed, by the button of its head or the File tree button of the row."""
    hidden = page.locator(cd("tree-show"))
    if shown and hidden.count():
        hidden.click()
    elif not shown and not hidden.count():
        rp.tree(page).locator(".tree-head [data-act=toggle-tree]").click()
    expect(hidden).to_have_count(0 if shown else 1)
    if shown:
        expect(rp.tree(page)).to_be_visible()
    else:
        expect(rp.tree(page)).to_be_hidden()


def at_line(page, path: str) -> float:
    return page.evaluate(TO_LINE, path)


def wheel_over(page, selector: str, dy: int) -> None:
    """Turns the mouse wheel over the middle of the element and waits until the scroll of the tab shown has moved and
    come to rest."""
    area = rp.box(page.locator(selector))
    start = page.evaluate(SCROLLED)
    page.mouse.move(area["x"] + area["width"] / 2, area["y"] + area["height"] / 2)
    page.mouse.wheel(0, dy)

    def rests() -> bool:
        now = page.evaluate(SCROLLED)
        page.wait_for_timeout(150)
        return now != start and page.evaluate(SCROLLED) == now

    pf.until(rests, what="the scroll of the wheel coming to rest")


def overlap(one, other) -> bool:
    """Whether the two boxes share some height, as two parts of one line do."""
    return one["y"] < other["y"] + other["height"] and other["y"] < one["y"] + one["height"]


# ==== the bar, rules 310 to 313


def test_the_bar_holds_the_first_line_and_the_tab_row_on_both_tabs(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    chrome, row, top = tab.locator("#chrome"), tab_row(tab), tab.locator("#rv-top")
    tab.goto(rp.address(server, name))

    for which, scroller in (("overview", "ov"), ("files", "col")):
        shown_tab(tab, which)

        expect(chrome.locator(cd("review-head"))).to_have_count(1)
        expect(chrome.locator(cd("review-tabs"))).to_have_count(1)
        assert row.evaluate("(el) => [el.tagName, el.classList.contains('tabs'), el.classList.contains('topbar')]") == ["NAV", True, False]
        assert tab.evaluate("() => document.querySelectorAll('.topbar').length") == 1
        first, under = rp.box(rp.head(tab)), rp.box(row)
        assert under["y"] >= first["y"] + first["height"] - 0.5
        assert rp.head(tab).evaluate("(el) => getComputedStyle(el).borderBottomWidth") == "0px"
        assert row.evaluate("(el) => getComputedStyle(el).borderBottomWidth") != "0px"
        expect(top.locator(cd("review-facts"))).to_have_count(1)
        for hook in ("tab", "tree-show", "nav-group"):
            expect(top.locator(cd(hook))).to_have_count(0)
        expect(top.locator("#navpos")).to_have_count(0)
        assert top.evaluate("(el, id) => el.parentElement.id === id && el.parentElement.firstElementChild === el", scroller)
        parts = row.evaluate(PARTS)
        assert [part for part, _, _ in parts] == ["tab overview", "tab files", "nav-group change", "nav-group thread", "navpos"]
        assert all(left[2] <= right[1] + 0.5 for left, right in pairwise(parts)), parts

    assert rp.box(top)["x"] >= rp.box(rp.tree(tab))["x"] + rp.box(rp.tree(tab))["width"] - 0.5

    tree_shown(tab, False)

    expect(row.locator(cd("tree-show"))).to_have_attribute("data-act", "toggle-tree")
    parts = row.evaluate(PARTS)
    assert [part for part, _, _ in parts] == ["tab overview", "tab files", "tree-show", "nav-group change", "nav-group thread", "navpos"]
    assert all(left[2] <= right[1] + 0.5 for left, right in pairwise(parts)), parts

    shown_tab(tab, "overview")

    expect(row.locator(cd("tree-show"))).to_have_count(0)


def test_the_tab_row_stays_while_the_facts_scroll_away(repo, coduck, note, server, tab):
    name = long_review(repo, coduck, note)
    row = tab_row(tab)
    tab.goto(rp.address(server, name))
    expect(rp.facts(tab)).to_be_in_viewport()

    for which, scroller, dy in (("overview", "#ov", 2000), ("files", "#col", 3000)):
        shown_tab(tab, which)
        expect(rp.card(tab, LONG) if which == "files" else rp.facts(tab)).to_be_visible()
        held = [row, *(rp.head(tab).locator(cd(hook)) for hook in FIRST_LINE), *(row.locator(cd(hook)).nth(n) for hook, n in (("tab", 0), ("tab", 1), ("nav-group", 0), ("nav-group", 1)))]
        before, facts_at = [rp.box(part)["y"] for part in held], rp.box(rp.facts(tab))["y"]

        wheel_over(tab, scroller, dy)

        pf.until(lambda at=facts_at: rp.box(rp.facts(tab))["y"] < at - 300, what=f"the facts scrolling up on {which}")
        assert [rp.box(part)["y"] for part in held] == pytest.approx(before, abs=1)
        for part in held:
            expect(part).to_be_in_viewport()


# Where the Overview tab and the first line's state pill stand, by the width of the window.
TABS_AT = {1500: 158, 1280: 48, 1100: 20}
PLACES = """(row) => Object.fromEntries([...row.querySelectorAll("[data-cd=tab], [data-cd=nav-group]")]
  .map((el) => [`${el.dataset.cd} ${el.dataset.tab || el.dataset.kind}`, el.getBoundingClientRect().left]))"""


def test_the_tabs_and_the_steps_stand_where_they_stood_on_the_other_tab(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    row = tab_row(tab)
    tab.goto(rp.address(server, name))
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)

    for width, x in TABS_AT.items():
        tab.set_viewport_size({"width": width, "height": 900})
        shown_tab(tab, "overview")
        on_overview = row.evaluate(PLACES)
        shown_tab(tab, "files")
        expect(tab.locator(cd("tree-show"))).to_have_count(0)
        on_files = row.evaluate(PLACES)

        assert sorted(on_overview) == sorted(on_files) == ["nav-group change", "nav-group thread", "tab files", "tab overview"], width
        assert on_files == pytest.approx(on_overview, abs=1), width
        assert on_overview["tab overview"] == pytest.approx(x, abs=1), width
        assert on_overview["tab overview"] == pytest.approx(rp.box(rp.state_pill(tab))["x"], abs=1), width


def test_the_tab_row_sits_between_the_first_line_and_the_body(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    tab.set_viewport_size({"width": 1500, "height": 900})
    tab.goto(rp.address(server, name))

    for which in ("overview", "files"):
        shown_tab(tab, which)
        first, row, body = rp.box(rp.head(tab)), rp.box(tab_row(tab)), rp.box(tab.locator("#body"))

        assert row["y"] == pytest.approx(first["y"] + first["height"], abs=1), which
        assert row["y"] + row["height"] == pytest.approx(body["y"], abs=1), which
        assert row["height"] < 50, which


def test_the_tab_row_is_one_line_in_a_wide_window_and_puts_its_steps_under_the_tabs_in_a_narrow_one(repo, coduck, note, server, tab):
    name, _ = with_a_thread(repo, coduck, note, server)
    row = tab_row(tab)
    tab.set_viewport_size({"width": 1500, "height": 900})
    rp.files_tab(tab, server, name)

    def steps_said(shown: bool) -> None:
        tree_shown(tab, shown)
        tab.keyboard.press("k")
        expect(words(tab)).to_have_text("No more threads above")

    for width in (1500, 1100, 900, 700):
        tab.set_viewport_size({"width": width, "height": 900})
        for shown in (True, False):
            steps_said(shown)
            tabs = [rp.box(row.locator(cd("tab")).nth(n)) for n in (0, 1)]
            steps = [rp.box(part) for part in (*(row.locator(cd("nav-group")).nth(n) for n in (0, 1)), words(tab), *([] if shown else [row.locator(cd("tree-show"))]))]
            where = f"at {width} with the tree {'shown' if shown else 'hidden'}"

            assert not tab.evaluate(SIDEWAYS), f"the page scrolls sideways {where}"
            assert row.evaluate(RIGHTMOST) <= width + 0.5, f"the tab row runs past the window {where}"
            if width in (1500, 1100):
                assert all(overlap(step, one) for step in steps for one in tabs), f"the tab row takes two lines {where}"
                assert rp.box(row)["height"] < 50, where
            if width == 700:
                assert tabs[0]["x"] == pytest.approx(20, abs=1), where
                assert all(step["y"] >= one["y"] + one["height"] - 1 for step in steps for one in tabs), f"the steps are not under the tabs {where}"
                assert all(step["x"] >= 0 and step["x"] + step["width"] <= width + 0.5 for step in steps), f"a step stands outside the window {where}"

    shown_tab(tab, "overview")
    tabs = [rp.box(row.locator(cd("tab")).nth(n)) for n in (0, 1)]
    groups = [rp.box(row.locator(cd("nav-group")).nth(n)) for n in (0, 1)]

    assert tabs[0]["x"] == pytest.approx(20, abs=1)
    assert all(group["y"] >= one["y"] + one["height"] - 1 and group["x"] + group["width"] <= 700.5 for group in groups for one in tabs)
    assert not tab.evaluate(SIDEWAYS)


# ==== the position words and the step groups, rules 314 and 315


def test_the_position_words_stay_through_a_redraw_until_the_next_step_or_a_tab_switch(repo, coduck, note, server, tab):
    name, tid = with_a_thread(repo, coduck, note, server)
    star, commits = rp.head(tab).locator(cd("star")), tab.locator("[data-act=toggle-commits]")
    tab.goto(rp.address(server, name))
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)

    tab.keyboard.press("n")

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(words(tab)).to_have_text(re.compile(r"^Change 1 of \d+$"))
    said = words(tab).text_content()

    coduck.ok(repo.worktree, "review", "reply", tid, note("A reply that the poll draws."))

    expect(rp.thread(rp.card(tab, "doc.md"), tid)).to_contain_text("A reply that the poll draws.")
    expect(words(tab)).to_have_text(said)

    star.click()

    expect(star).to_have_attribute("aria-pressed", "true")
    expect(words(tab)).to_have_text(said)

    commits.click()
    expect(commits).to_have_attribute("aria-expanded", "true")
    expect(words(tab)).to_have_text(said)
    tab.keyboard.press("Escape")
    expect(commits).to_have_attribute("aria-expanded", "false")
    expect(words(tab)).to_have_text(said)

    tab.keyboard.press("o")

    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    expect(words(tab)).to_have_text("")

    tab.keyboard.press("n")
    expect(words(tab)).to_have_text(said)
    rp.tab_button(tab, "overview").click()

    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    expect(words(tab)).to_have_text("")


def test_overview_shows_both_step_groups_and_its_change_buttons_open_files_changed(repo, coduck, note, server, tab):
    name, _ = with_a_thread(repo, coduck, note, server)
    groups = tab_row(tab).locator(cd("nav-group"))
    change = tab_row(tab).locator(cd("nav-group", kind="change"))
    tab.goto(rp.address(server, name))
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    expect(groups).to_have_count(2)
    on_overview = groups.evaluate_all(GROUPS)
    shown_tab(tab, "files")
    expect(groups).to_have_count(2)

    assert [group[0] for group in on_overview] == ["change", "thread"]
    assert groups.evaluate_all(GROUPS) == on_overview

    shown_tab(tab, "overview")
    change.locator('[data-act=nav][data-dir="1"]').click()

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(words(tab)).to_have_text(re.compile(r"^Change 1 of \d+$"))

    shown_tab(tab, "overview")
    expect(words(tab)).to_have_text("")
    change.locator('[data-act=nav][data-dir="-1"]').click()

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(words(tab)).to_have_text("No more changes above")


# ==== the keys, rules 316 to 318


def test_o_opens_overview_and_f_opens_files_changed(repo, coduck, note, server, tab):
    name = long_review(repo, coduck, note)
    overview, files = rp.tab_button(tab, "overview"), rp.tab_button(tab, "files")
    tab.goto(rp.address(server, name))
    expect(overview).to_have_class(ON)
    expect(overview).to_have_attribute("title", "Overview (o)")
    expect(files).to_have_attribute("title", "Files changed (f)")
    wheel_over(tab, "#ov", 600)
    tab.keyboard.press("k")
    expect(words(tab)).not_to_have_text("")
    before = tab.evaluate(STILL)

    tab.keyboard.press("o")
    tab.wait_for_timeout(300)

    assert tab.evaluate(STILL) == before

    tab.keyboard.press("f")

    expect(files).to_have_class(ON)
    expect(overview).not_to_have_class(ON)
    expect(words(tab)).to_have_text("")
    assert tab.evaluate(SCROLLED) == 0

    tab.keyboard.press("n")
    expect(words(tab)).to_have_text(re.compile(r"^Change 1 of \d+$"))
    wheel_over(tab, "#col", 600)
    before = tab.evaluate(STILL)

    tab.keyboard.press("f")
    tab.wait_for_timeout(300)

    assert tab.evaluate(STILL) == before

    tab.keyboard.press("o")

    expect(overview).to_have_class(ON)
    expect(files).not_to_have_class(ON)
    expect(words(tab)).to_have_text("")
    assert tab.evaluate(SCROLLED) == 0

    tab.keyboard.press("f")

    expect(files).to_have_class(ON)
    assert tab.evaluate(SCROLLED) == 0


def test_brackets_go_to_the_next_and_the_previous_file(repo, coduck, note, server, tab, tmp_path):
    name = long_review(repo, coduck, note)
    doc = rp.card(tab, "doc.md")
    tab.goto(rp.address(server, name))
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)

    tab.keyboard.press("]")

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(words(tab)).to_have_text("File 1 of 4")
    assert at_line(tab, "calc.py") == pytest.approx(0, abs=1)

    doc.locator("[data-act=toggle-file]").click()
    expect(doc).to_have_class(CLOSED)

    for n, path in ((2, "doc.md"), (3, LONG)):
        tab.keyboard.press("]")

        expect(words(tab)).to_have_text(f"File {n} of 4")
        assert at_line(tab, path) == pytest.approx(0, abs=1), path
    expect(doc).to_have_class(CLOSED)

    wheel_over(tab, "#col", 3000)
    pf.until(lambda: at_line(tab, LONG) < -1000, what="the reader inside the long file")

    for n, path in ((3, LONG), (2, "doc.md"), (1, "calc.py")):
        tab.keyboard.press("[")

        expect(words(tab)).to_have_text(f"File {n} of 4")
        assert at_line(tab, path) == pytest.approx(0, abs=1), path
    expect(doc).to_have_class(CLOSED)

    tab.keyboard.press("[")

    expect(words(tab)).to_have_text("No more files above")
    assert at_line(tab, "calc.py") == pytest.approx(0, abs=1)

    for n, path in ((2, "doc.md"), (3, LONG), (4, "notes.txt")):
        tab.keyboard.press("]")
        expect(words(tab)).to_have_text(f"File {n} of 4")
    assert at_line(tab, "notes.txt") == pytest.approx(0, abs=1)

    tab.keyboard.press("]")

    expect(words(tab)).to_have_text("No more files below")
    assert at_line(tab, "notes.txt") == pytest.approx(0, abs=1)

    rp.move_away(repo, tmp_path)
    tab.goto(rp.address(server, name))
    expect(rp.facts(tab).locator(cd("clone-missing"))).to_be_visible()

    tab.keyboard.press("]")

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(words(tab)).to_have_text("No files shown")

    tab.keyboard.press("[")

    expect(words(tab)).to_have_text("No files shown")


def test_a_held_bracket_moves_on_through_the_files(repo, coduck, note, server, tab):
    name = long_review(repo, coduck, note)
    tab.goto(rp.address(server, name))
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)

    for _ in range(3):
        tab.keyboard.down("]")
    tab.keyboard.up("]")

    expect(words(tab)).to_have_text("File 3 of 4")
    assert at_line(tab, LONG) == pytest.approx(0, abs=1)

    for _ in range(2):
        tab.keyboard.down("[")
    tab.keyboard.up("[")

    expect(words(tab)).to_have_text("File 1 of 4")
    assert at_line(tab, "calc.py") == pytest.approx(0, abs=1)


def shortcuts_open(page) -> None:
    page.keyboard.press("?")


def settings_open(page) -> None:
    pf.app_bar(page).locator(cd("settings")).click()


OVERLAYS = ((shortcuts_open, cd("ck-dialog", dialog="shortcuts")), (settings_open, cd("settings-menu")))
# Each new key of a review, with the tab it would act on and the tab it opens there, None for v, whose mark the tests
# of the marks pin.
NEW_KEYS = {"o": ("o", "files", "overview"), "f": ("f", "overview", "files"), "next-file": ("]", "overview", "files"), "previous-file": ("[", "overview", "files"), "v": ("v", "files", None)}


@pytest.mark.parametrize("which", sorted(NEW_KEYS))
def test_the_new_keys_type_in_a_field_and_do_nothing_with_a_modifier_or_under_a_dialog_or_a_panel(which, repo, coduck, note, server, tab):
    key, start, opens = NEW_KEYS[which]
    name = rp.opened(coduck, repo.worktree, note)
    tab.goto(rp.address(server, name))
    shown_tab(tab, start)
    if start == "files":
        rp.card(tab, "calc.py").locator(cd("file-comment")).click()
        field = rp.card(tab, "calc.py").locator(cd("composer")).first.locator("textarea")
    else:
        field = rp.conversation(tab).locator(cd("composer")).last.locator("textarea")
    field.focus()
    expect(field).to_be_focused()
    before = tab.evaluate(STILL)

    tab.keyboard.press(key)

    expect(field).to_have_value(key)
    tab.wait_for_timeout(300)
    assert tab.evaluate(STILL) == before

    field.evaluate("(el) => el.blur()")
    for modifier in ("Alt", "Control"):
        tab.keyboard.press(f"{modifier}+{key}")
        tab.wait_for_timeout(300)

        assert tab.evaluate(STILL) == before, modifier

    for opened, overlay in OVERLAYS:
        opened(tab)
        expect(tab.locator(overlay)).to_be_visible()

        tab.keyboard.press(key)
        tab.wait_for_timeout(300)

        assert tab.evaluate(STILL) == before, overlay
        tab.keyboard.press("Escape")
        expect(tab.locator(overlay)).to_have_count(0)

    if opens:
        tab.keyboard.press(key)

        expect(rp.tab_button(tab, opens)).to_have_class(ON)
