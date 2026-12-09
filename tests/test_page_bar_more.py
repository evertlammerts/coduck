"""The review's bar of 1.4.0 where the page tests of rules 310 to 318 leave off: a review whose read failed draws no
bar and takes no key, and draws its bar with empty position words once a read goes through; a redraw between two
steps of `]`, `n` or `j` leaves the next step to go on from the target shown last (rule 317); the step part stays
inside a window down to 500 px wide (rule 313); and a step or an address puts its target below a file's bar of two or
three lines stuck at the top of the files column (rule 328a)."""

import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

expect.set_options(timeout=10_000)

ON = re.compile(rp.ON)
CLOSED = re.compile(r"\bclosed\b")
SCROLLED = "() => document.getElementById('col').scrollTop"
# The right edge of whatever of an element and its descendants is drawn.
RIGHTMOST = """(el) => Math.max(...[el, ...el.querySelectorAll("*")]
  .map((x) => x.getBoundingClientRect()).filter((r) => r.width > 0 && r.height > 0).map((r) => r.right))"""
# The top of the Nth target of a kind shown in the files column, and the bottom of the bar of the card that holds it.
UNDER_BAR = """([selector, n]) => {
  const shown = [...document.getElementById("col").querySelectorAll(selector)].filter((el) => el.getClientRects().length > 0);
  const bar = shown[n - 1].closest("[data-cd=file]").querySelector(":scope > .card-head");
  return [shown[n - 1].getBoundingClientRect().top, bar.getBoundingClientRect().bottom];
}"""
TARGETS = {"Change": "[data-nav-change]", "Thread": "[data-nav-thread]"}
# Lines of the head of the demo branch, one in each file the review changes.
THREAD_LINES = (("calc.py", 2), ("doc.md", 21), ("notes.txt", 4))


def words(page):
    return page.locator("#navpos")


def with_threads(repo, coduck, note, server) -> tuple[str, list[str]]:
    """The review of the demo branch with a thread on a line of each of its three files; answers its name and the
    threads' ids."""
    name = rp.opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    return name, [server.new_thread(name, path=path, side="new", lines=(line, line), commit=head, body=f"About line {line} of {path}.") for path, line in THREAD_LINES]


def redrawn_by_a_message(page, repo, coduck, note) -> None:
    """Posts a message on the conversation by the command and waits until the poll has drawn the files column again,
    scrolled as it was."""
    top = page.evaluate(SCROLLED)
    page.evaluate("() => { window.drawnBefore = document.getElementById('col'); }")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A message that the poll draws."))
    page.wait_for_function("() => document.getElementById('col') && document.getElementById('col') !== window.drawnBefore", timeout=15_000)
    assert page.evaluate(SCROLLED) == top


def stepped(page, key: str, kind: str) -> int:
    """Presses the key and answers the number of the target the words say it went to."""
    page.keyboard.press(key)
    expect(words(page)).to_have_text(re.compile(rf"^{kind} \d+ of \d+$"))
    return int(words(page).text_content().split()[1])


def below_its_bar(page, kind: str, n: int) -> None:
    top, bar = page.evaluate(UNDER_BAR, [TARGETS[kind], n])
    assert top >= bar - 0.5, f"{kind} {n} stands at {top}, under its file's bar, which ends at {bar}"


def test_a_review_whose_read_failed_draws_no_bar_until_a_read_goes_through(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    told = pf.failing(tab, lambda method, url: method == "GET" and urlsplit(url).path == f"/api/reviews/{name}")
    tab.goto(rp.address(server, name))
    expect(tab.locator("#body .notice.fail")).to_contain_text("the state repository could not be read")

    for key in ("]", "o", "f", "n", "v"):
        tab.keyboard.press(key)
    tab.wait_for_timeout(300)

    assert tab.locator("#chrome").evaluate("(el) => el.childElementCount") == 0
    expect(tab.locator(cd("review-tabs"))).to_have_count(0)
    expect(tab.locator("#navpos")).to_have_count(0)

    told.on = False

    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    expect(tab.locator(cd("review-tabs"))).to_have_count(1)
    expect(tab.locator("#navpos")).to_have_text("")


# ==== rule 317: a redraw between two steps


def test_a_redraw_between_two_file_steps_goes_on_from_the_file_shown_last(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    tab.set_viewport_size({"width": 1500, "height": 1200})
    rp.files_tab(tab, server, name)
    for path in ("calc.py", "doc.md", "notes.txt"):
        rp.card(tab, path).locator("[data-act=toggle-file]").click()
        expect(rp.card(tab, path)).to_have_class(CLOSED)
    for n in (1, 2, 3):
        tab.keyboard.press("]")
        expect(words(tab)).to_have_text(f"File {n} of 3")
    tab.keyboard.press("]")
    expect(words(tab)).to_have_text("No more files below")

    redrawn_by_a_message(tab, repo, coduck, note)
    tab.keyboard.press("]")

    expect(words(tab)).to_have_text("No more files below")
    tab.keyboard.press("[")
    expect(words(tab)).to_have_text("File 2 of 3")


@pytest.mark.parametrize("key, kind", [("n", "Change"), ("j", "Thread")])
def test_a_redraw_between_two_steps_goes_on_from_the_change_or_thread_shown_last(key, kind, repo, coduck, note, server, tab):
    name, _ = with_threads(repo, coduck, note, server)
    rp.files_tab(tab, server, name)
    expect(rp.card(tab, "notes.txt").locator(cd("thread"))).to_have_count(1)
    assert [stepped(tab, key, kind) for _ in range(2)] == [1, 2]

    redrawn_by_a_message(tab, repo, coduck, note)

    assert stepped(tab, key, kind) == 3


# ==== rule 313: the step part in a window narrower than 700 px


@pytest.mark.parametrize("width", [550, 500])
def test_the_step_part_stays_inside_a_narrow_window(width, repo, coduck, note, server, tab):
    name, _ = with_threads(repo, coduck, note, server)
    row = tab.locator(cd("review-tabs"))
    tab.set_viewport_size({"width": width, "height": 900})
    rp.files_tab(tab, server, name)
    rp.tree(tab).locator(".tree-head [data-act=toggle-tree]").click()
    expect(row.locator(cd("tree-show"))).to_be_visible()
    tab.keyboard.press("k")
    expect(words(tab)).to_have_text("No more threads above")

    assert row.evaluate(RIGHTMOST) <= width + 0.5
    assert tab.locator("#chrome").evaluate(RIGHTMOST) <= width + 0.5
    tabs = [rp.box(row.locator(cd("tab")).nth(n)) for n in (0, 1)]
    assert tabs[0]["x"] == pytest.approx(20, abs=1)
    assert tabs[1]["y"] == pytest.approx(tabs[0]["y"], abs=1)
    steps = [rp.box(part) for part in (row.locator(cd("tree-show")), *(row.locator(cd("nav-group")).nth(n) for n in (0, 1)), words(tab))]
    assert all(step["y"] >= tabs[0]["y"] + tabs[0]["height"] - 1 for step in steps)


# ==== rule 328a: a step lands below the bar stuck at the top of the column


@pytest.mark.parametrize("width", [900, 700])
def test_a_step_puts_its_target_below_the_bar_of_its_file(width, repo, coduck, note, server, tab):
    name, _ = with_threads(repo, coduck, note, server)
    tab.set_viewport_size({"width": width, "height": 900})
    rp.files_tab(tab, server, name)
    expect(rp.card(tab, "notes.txt").locator(cd("thread"))).to_have_count(1)

    for key, kind in (("n", "Change"), ("j", "Thread")):
        tab.keyboard.press(key)
        expect(words(tab)).to_have_text(re.compile(rf"^{kind} 1 of \d+$"))
        count = int(words(tab).text_content().split()[-1])
        below_its_bar(tab, kind, 1)
        for n in range(2, count + 1):
            assert stepped(tab, key, kind) == n
            below_its_bar(tab, kind, n)
        back = "p" if key == "n" else "k"
        for n in range(count - 1, 0, -1):
            assert stepped(tab, back, kind) == n
            below_its_bar(tab, kind, n)
        tab.locator("#col").evaluate("(col) => { col.scrollTop = 0; }")


def test_the_address_of_a_thread_puts_it_below_the_bar_of_its_file(repo, coduck, note, server, tab):
    name, tids = with_threads(repo, coduck, note, server)
    tab.set_viewport_size({"width": 900, "height": 900})

    tab.goto(rp.address(server, name, f"/thread/{tids[1]}"))

    thread = rp.thread(rp.card(tab, "doc.md"), tids[1])
    expect(thread).to_be_in_viewport()
    pf.until(lambda: tab.evaluate("() => document.getElementById('col').scrollTop") > 0, what="the column scrolled to the thread")
    top = rp.box(thread)["y"]
    bar = rp.box(rp.card(tab, "doc.md").locator(".card-head").first)
    assert top >= bar["y"] + bar["height"] - 0.5


# ==== the keys under the list of commits


def test_a_key_acts_under_the_list_of_commits_and_one_that_shows_the_other_tab_closes_it(repo, coduck, note, server, tab):
    name, _ = with_threads(repo, coduck, note, server)
    commits = tab.locator("[data-act=toggle-commits]")
    listed = tab.locator(".commits-menu")
    tab.goto(rp.address(server, name))
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    commits.click()
    expect(listed).to_be_visible()

    tab.keyboard.press("j")

    expect(words(tab)).to_have_text("No threads shown")
    expect(listed).to_be_visible()

    tab.keyboard.press("f")

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(listed).to_have_count(0)
