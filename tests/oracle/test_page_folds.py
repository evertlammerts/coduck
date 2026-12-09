"""Rules 65 and 66: in the Changes view a thread, a draft and a comment being written have their lines and three
around them shown wherever they sit, the rest stays folded in parts that open on their own and stay the same lines,
and a fold opens twenty lines at a time from either side or whole. Rule 68: folding a file leaves the reader at that
file. Driven through the data-cd hooks."""

import re

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g

expect.set_options(timeout=10_000)

# The diff's rows from top to bottom: each run of shown new side lines as its first and last line, each fold as the
# words of its control that shows all of it, and each change's heading as "@@".
LAYOUT = """(card) => {
  const out = [];
  let run = null;
  for (const tr of card.querySelectorAll("table.diff > tbody > tr")) {
    if (tr.matches(".item")) continue;
    if (tr.matches(".ln")) {
      const cell = tr.querySelector("[data-cd=line][data-side=new]");
      if (!cell) continue;
      const n = Number(cell.dataset.line);
      if (run && run[1] === n - 1) run[1] = n;
      else out.push((run = [n, n]));
      continue;
    }
    run = null;
    const all = tr.querySelector("[data-cd=fold] [data-cd=fold-all]");
    if (all) out.push(all.textContent.trim());
    if (tr.querySelector(".hrange")) out.push("@@");
  }
  return out;
}"""

# Each fold from top to bottom: the number of lines it hides, then each of its controls by hook and words.
CONTROLS = """(card) => [...card.querySelectorAll("[data-cd=fold]")].map((fold) => [
  Number(fold.dataset.hidden),
  ...[...fold.querySelectorAll("button")].map((b) => `${b.dataset.cd}: ${b.textContent.trim()}`),
])"""

# The new side line of the diff row an item follows, past the other items after that row, or None.
ROW_ABOVE = """(el) => {
  let row = el.closest("tr.item");
  while (row && row.matches("tr.item")) row = row.previousElementSibling;
  const cell = row && row.querySelector("[data-cd=line][data-side=new]");
  return cell ? Number(cell.dataset.line) : null;
}"""


@pytest.fixture
def name(repo, coduck, note):
    """The name of the review of the demo branch, opened before the browser starts."""
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


@pytest.fixture
def page(name):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield page
            assert errors == []
        finally:
            browser.close()


def numbered(count: int) -> str:
    return "".join(f"Line {n}.\n" for n in range(1, count + 1))


def changed(text: str, *lines: int) -> str:
    for n in lines:
        assert text.count(f"Line {n}.\n") == 1
        text = text.replace(f"Line {n}.\n", f"Line {n}, changed.\n")
    return text


def long_file(repo, count: int, *changes: int) -> str:
    """Adds long.txt of the count's numbered lines on main and the branch, changes the lines on the branch, and
    returns the branch head."""
    g.commit_on_main(repo, {"long.txt": numbered(count)}, "Add a long file")
    g.merge_into_branch(repo.worktree, "main")
    return g.commit_files(repo.worktree, {"long.txt": changed(numbered(count), *changes)}, "Change lines of the long file")


def picture(repo, server, name) -> str:
    """The case of the report: a file of 620 lines whose one change is on line 617, and an outdated thread placed on
    lines 534 to 547, so that every line above the change is one folded stretch."""
    head = long_file(repo, 620, 540, 617)
    tid = server.new_thread(name, path="long.txt", side="new", lines=(534, 547), commit=head, body="Is this block still needed?")
    g.commit_files(repo.worktree, {"long.txt": changed(numbered(620), 617)}, "Take back line 540")
    thread = server.thread(name, tid)
    assert (thread["outdated"], thread["place"]) == (True, {"startLine": 534, "endLine": 547})
    return tid


def open_files(page, server, name):
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()
    return page.locator('[data-cd=file][data-path="long.txt"]')


def show_all(card):
    return card.locator("[data-cd=fold] [data-cd=fold-all]")


def fold(card, hidden: int):
    return card.locator(f'[data-cd=fold][data-hidden="{hidden}"]')


def layout(card) -> list:
    return card.evaluate(LAYOUT)


def controls(card) -> list:
    return card.evaluate(CONTROLS)


def number(card, line: int):
    return card.locator(f'[data-cd=line][data-side=new][data-line="{line}"]')


def test_a_thread_in_folded_lines_opens_only_its_lines_and_three_around(repo, server, name, page):
    tid = picture(repo, server, name)

    long = open_files(page, server, name)

    thread = long.locator(f'[data-cd=thread][data-thread="{tid}"]')
    expect(thread).to_have_attribute("data-outdated", "true")
    expect(show_all(long)).to_have_text(["Show all 530 lines", "Show all 63 lines"])
    assert layout(long) == ["Show all 530 lines", [531, 550], "Show all 63 lines", "@@", [614, 620]]
    assert controls(long) == [
        [530, "fold-all: Show all 530 lines", "fold-up: Show lines 511 to 530"],
        [63, "fold-down: Show lines 551 to 570", "fold-all: Show all 63 lines", "fold-up: Show lines 594 to 613"],
    ]
    assert thread.evaluate(ROW_ABOVE) == 547

    page.goto(server.url(f"/reviews/{name}/thread/{tid}"))

    expect(thread).to_be_in_viewport()
    expect(show_all(long)).to_have_text(["Show all 530 lines", "Show all 63 lines"])
    assert layout(long) == ["Show all 530 lines", [531, 550], "Show all 63 lines", "@@", [614, 620]]


def test_each_folded_part_opens_on_its_own(repo, coduck, server, note, name, page):
    tid = picture(repo, server, name)
    long = open_files(page, server, name)
    expect(show_all(long)).to_have_count(2)

    fold(long, 530).locator("[data-cd=fold-all]").click()

    expect(show_all(long)).to_have_text(["Show all 63 lines"])
    assert layout(long) == [[1, 550], "Show all 63 lines", "@@", [614, 620]]

    coduck.ok(repo.worktree, "review", "reply", tid, note("A reply that redraws the file."))

    expect(long.locator(f'[data-cd=thread][data-thread="{tid}"]')).to_contain_text("A reply that redraws the file.")
    expect(show_all(long)).to_have_text(["Show all 63 lines"])
    assert layout(long) == [[1, 550], "Show all 63 lines", "@@", [614, 620]]

    fold(long, 63).locator("[data-cd=fold-all]").click()

    expect(show_all(long)).to_have_count(0)
    assert layout(long) == [[1, 620]]


# The changes on the branch before and after the agent's commit, what the reader opens before it, and the rows shown
# after it: the opened lines are the same lines, at their new numbers.
CHANGES_COME = {
    "a change above": ((150, 280), (60, 150, 280), None),
    "lines inserted above": ((150, 280), (150, 280), 60),
}


@pytest.mark.parametrize("case", CHANGES_COME)
def test_opened_lines_stay_the_same_lines_when_a_change_comes(repo, server, name, page, case):
    before, after, inserted_after = CHANGES_COME[case]
    long_file(repo, 300, *before)
    long = open_files(page, server, name)
    fold(long, 146).locator("[data-cd=fold-up]").click()
    expect(show_all(long)).to_have_text(["Show all 126 lines", "Show all 123 lines", "Show all 17 lines"])
    fold(long, 123).locator("[data-cd=fold-down]").click()
    expect(show_all(long)).to_have_text(["Show all 126 lines", "Show all 103 lines", "Show all 17 lines"])
    assert layout(long) == ["Show all 126 lines", "@@", [127, 173], "Show all 103 lines", "@@", [277, 283], "Show all 17 lines"]

    text = changed(numbered(300), *after)
    if inserted_after:
        text = text.replace(f"Line {inserted_after}.\n", f"Line {inserted_after}.\nA new line.\nAnother new line.\n")
    g.commit_files(repo.worktree, {"long.txt": text}, "Change the file above what was opened")

    if inserted_after:
        expect(show_all(long)).to_have_text(["Show all 57 lines", "Show all 63 lines", "Show all 103 lines", "Show all 17 lines"])
        assert layout(long) == ["Show all 57 lines", "@@", [58, 65], "Show all 63 lines", "@@", [129, 175], "Show all 103 lines", "@@", [279, 285], "Show all 17 lines"]
    else:
        expect(show_all(long)).to_have_text(["Show all 56 lines", "Show all 63 lines", "Show all 103 lines", "Show all 17 lines"])
        assert layout(long) == ["Show all 56 lines", "@@", [57, 63], "Show all 63 lines", "@@", [127, 173], "Show all 103 lines", "@@", [277, 283], "Show all 17 lines"]


def test_opened_lines_stay_the_same_lines_when_a_change_goes(repo, server, name, page):
    long_file(repo, 300, 60, 150, 280)
    long = open_files(page, server, name)
    fold(long, 83).locator("[data-cd=fold-all]").click()
    expect(show_all(long)).to_have_text(["Show all 56 lines", "Show all 123 lines", "Show all 17 lines"])
    assert layout(long) == ["Show all 56 lines", "@@", [57, 153], "Show all 123 lines", "@@", [277, 283], "Show all 17 lines"]

    g.commit_files(repo.worktree, {"long.txt": changed(numbered(300), 150, 280)}, "Take back line 60")

    expect(show_all(long)).to_have_text(["Show all 63 lines", "Show all 123 lines", "Show all 17 lines"])
    assert layout(long) == ["Show all 63 lines", "@@", [64, 153], "Show all 123 lines", "@@", [277, 283], "Show all 17 lines"]


def test_windows_that_meet_are_one_and_stop_at_the_files_ends(repo, server, name, page):
    head = long_file(repo, 100, 50)
    # Lines 20 and 24 are four apart, 31 opens what meets the window of 24, 43 is three lines above the context of
    # the change on 50, 53 is the last line of that context, and 2 and 100 are next to the file's ends.
    tids = {line: server.new_thread(name, path="long.txt", side="new", lines=(line, line), commit=head, body=f"On line {line}.") for line in (2, 20, 24, 31, 43, 53, 100)}

    long = open_files(page, server, name)

    expect(show_all(long)).to_have_text(["Show all 11 lines", "Show all 5 lines", "Show all 40 lines"])
    assert layout(long) == [[1, 5], "Show all 11 lines", [17, 34], "Show all 5 lines", "@@", [40, 56], "Show all 40 lines", [97, 100]]
    for line, tid in tids.items():
        assert long.locator(f'[data-cd=thread][data-thread="{tid}"]').evaluate(ROW_ABOVE) == line


def test_a_thread_running_into_a_change_has_three_lines_around_it(repo, server, name, page):
    head = long_file(repo, 100, 47)
    server.new_thread(name, path="long.txt", side="new", lines=(41, 49), commit=head, body="From the fold into the change.")

    long = open_files(page, server, name)

    expect(show_all(long)).to_have_text(["Show all 37 lines", "Show all 48 lines"])
    assert layout(long) == ["Show all 37 lines", "@@", [38, 52], "Show all 48 lines"]


def test_a_draft_and_a_comment_being_written_have_a_window(repo, server, name, page):
    head = long_file(repo, 100, 50, 90)
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("long.txt", "new", (20, 20), head), body="A drafted thread.")
    long = open_files(page, server, name)
    draft = long.locator("[data-cd=draft]")

    expect(draft).to_contain_text("A drafted thread.")
    expect(show_all(long)).to_have_text(["Show all 16 lines", "Show all 23 lines", "Show all 33 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 16 lines", [17, 23], "Show all 23 lines", "@@", [47, 53], "Show all 33 lines", "@@", [87, 93], "Show all 7 lines"]
    assert draft.evaluate(ROW_ABOVE) == 20

    fold(long, 23).locator("[data-cd=fold-all]").click()
    number(long, 30).click()
    composer = long.locator("[data-cd=composer]")
    expect(composer).to_contain_text("Line 30")
    composer.locator("[data-act=cmp-cancel]").click()

    expect(composer).to_have_count(0)
    expect(show_all(long)).to_have_text(["Show all 16 lines", "Show all 33 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 16 lines", "@@", [17, 53], "Show all 33 lines", "@@", [87, 93], "Show all 7 lines"]

    draft.locator("[data-act=draft-delete]").click()

    expect(draft).to_have_count(0)
    expect(show_all(long)).to_have_text(["Show all 23 lines", "Show all 33 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 23 lines", "@@", [24, 53], "Show all 33 lines", "@@", [87, 93], "Show all 7 lines"]

    number(long, 92).click()
    composer.locator("textarea").fill("Kept while the change goes.")
    second = g.commit_files(repo.worktree, {"long.txt": changed(numbered(100), 50)}, "Take back line 90")

    expect(composer).to_contain_text(f"Line 92 at {second[:7]}")
    expect(show_all(long)).to_have_text(["Show all 23 lines", "Show all 35 lines", "Show all 5 lines"])
    assert layout(long) == ["Show all 23 lines", "@@", [24, 53], "Show all 35 lines", [89, 95], "Show all 5 lines"]
    assert composer.evaluate(ROW_ABOVE) == 92
    expect(composer.locator("textarea")).to_have_value("Kept while the change goes.")

    composer.locator("[data-act=cmp-cancel]").click()

    expect(composer).to_have_count(0)
    expect(show_all(long)).to_have_text(["Show all 23 lines", "Show all 47 lines"])
    assert layout(long) == ["Show all 23 lines", "@@", [24, 53], "Show all 47 lines"]


def test_folded_parts_in_the_side_by_side_layout(repo, server, name, page):
    tid = picture(repo, server, name)
    long = open_files(page, server, name)
    long.locator("[data-cd=layout][data-layout=sbs]").click()

    expect(long.locator("table.diff.sbs")).to_have_count(1)
    expect(show_all(long)).to_have_text(["Show all 530 lines", "Show all 63 lines"])
    assert layout(long) == ["Show all 530 lines", [531, 550], "Show all 63 lines", "@@", [614, 620]]
    assert long.locator(f'[data-cd=thread][data-thread="{tid}"]').evaluate(ROW_ABOVE) == 547

    fold(long, 63).locator("[data-cd=fold-all]").click()

    expect(show_all(long)).to_have_text(["Show all 530 lines"])
    assert layout(long) == ["Show all 530 lines", "@@", [531, 620]]

    fold(long, 530).locator("[data-cd=fold-up]").click()

    expect(show_all(long)).to_have_text(["Show all 510 lines"])
    assert layout(long) == ["Show all 510 lines", "@@", [511, 620]]


def test_a_fold_opens_twenty_lines_at_a_time_from_either_side(repo, server, name, page):
    head = long_file(repo, 100, 10, 90)
    long = open_files(page, server, name)
    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 73 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", "@@", [7, 13], "Show all 73 lines", "@@", [87, 93], "Show all 7 lines"]

    fold(long, 73).locator("[data-cd=fold-down]").click()

    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 53 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", "@@", [7, 33], "Show all 53 lines", "@@", [87, 93], "Show all 7 lines"]
    assert controls(long)[1] == [53, "fold-down: Show lines 34 to 53", "fold-all: Show all 53 lines", "fold-up: Show lines 67 to 86"]

    fold(long, 53).locator("[data-cd=fold-up]").click()

    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 33 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", "@@", [7, 33], "Show all 33 lines", "@@", [67, 93], "Show all 7 lines"]

    tid = server.new_thread(name, path="long.txt", side="new", lines=(10, 10), commit=head, body="A thread that redraws the file.")

    expect(long.locator(f'[data-cd=thread][data-thread="{tid}"]')).to_have_count(1)
    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 33 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", "@@", [7, 33], "Show all 33 lines", "@@", [67, 93], "Show all 7 lines"]

    fold(long, 33).locator("[data-cd=fold-up]").click()

    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 13 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", "@@", [7, 33], "Show all 13 lines", "@@", [47, 93], "Show all 7 lines"]
    assert controls(long)[1] == [13, "fold-all: Show all 13 lines"]

    fold(long, 13).locator("[data-cd=fold-all]").click()

    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", "@@", [7, 93], "Show all 7 lines"]


def test_a_step_leaves_its_control_under_the_pointer(repo, server, name, page):
    long_file(repo, 100, 10, 90)
    long = open_files(page, server, name)
    down = fold(long, 73).locator("[data-cd=fold-down]")
    down.scroll_into_view_if_needed()
    box = down.bounding_box()
    assert box is not None
    x, y = box["x"] + 20, box["y"] + box["height"] / 2

    page.mouse.click(x, y)

    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 53 lines", "Show all 7 lines"])
    after = fold(long, 53).locator("[data-cd=fold-down]").bounding_box()
    assert after is not None and abs(after["y"] - box["y"]) <= 1

    page.mouse.click(x, y)

    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 33 lines", "Show all 7 lines"])
    assert layout(long) == ["Show all 6 lines", "@@", [7, 53], "Show all 33 lines", "@@", [87, 93], "Show all 7 lines"]


def test_folds_offer_only_the_steps_that_apply(repo, server, name, page):
    head = long_file(repo, 150, 100)
    for line in (30, 85):
        server.new_thread(name, path="long.txt", side="new", lines=(line, line), commit=head, body=f"On line {line}.")
    long = open_files(page, server, name)

    expect(show_all(long)).to_have_count(4)
    assert controls(long) == [
        [26, "fold-all: Show all 26 lines", "fold-up: Show lines 7 to 26"],
        [48, "fold-down: Show lines 34 to 53", "fold-all: Show all 48 lines", "fold-up: Show lines 62 to 81"],
        [8, "fold-all: Show all 8 lines"],
        [47, "fold-down: Show lines 104 to 123", "fold-all: Show all 47 lines"],
    ]

    fold(long, 26).locator("[data-cd=fold-up]").click()
    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 48 lines", "Show all 8 lines", "Show all 47 lines"])
    fold(long, 47).locator("[data-cd=fold-down]").click()

    expect(show_all(long)).to_have_text(["Show all 6 lines", "Show all 48 lines", "Show all 8 lines", "Show all 27 lines"])
    assert layout(long) == ["Show all 6 lines", [7, 33], "Show all 48 lines", [82, 88], "Show all 8 lines", "@@", [97, 123], "Show all 27 lines"]
    assert controls(long) == [
        [6, "fold-all: Show all 6 lines"],
        [48, "fold-down: Show lines 34 to 53", "fold-all: Show all 48 lines", "fold-up: Show lines 62 to 81"],
        [8, "fold-all: Show all 8 lines"],
        [27, "fold-down: Show lines 124 to 143", "fold-all: Show all 27 lines"],
    ]


# Where the top of each element stands below the top of the column of files, and how far the column is scrolled.
TOPS = """([col, ...els]) => [col.scrollTop, ...els.map((el) => el.getBoundingClientRect().top - col.getBoundingClientRect().top)]"""
CLOSED = re.compile(r"\bclosed\b")
BELOW_THE_TOP = "([col, card]) => { col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top - 200; }"


def tops(page, *cards) -> list[float]:
    return page.evaluate(TOPS, [page.locator("#col").element_handle(), *[card.element_handle() for card in cards]])


def test_folding_a_file_leaves_the_reader_at_that_file(repo, server, name, page):
    g.commit_files(repo.worktree, {"aaa.txt": numbered(300)}, "Add a long file in front of the others")
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()
    first, second = (page.locator(f'[data-cd=file][data-path="{path}"]') for path in ("aaa.txt", "calc.py"))
    expect(first.locator('[data-cd=line][data-side=new][data-line="300"]')).to_have_count(1)
    page.locator("#col").evaluate("(col) => { col.scrollTop = 3000; }")
    expect(first.locator('[data-cd=line][data-side=new][data-line="150"]')).to_be_in_viewport()

    first.locator("[data-act=toggle-file]").click()

    expect(first).to_have_class(CLOSED)
    scrolled, at, next_at = tops(page, first, second)
    assert abs(at) <= 1
    assert 0 <= next_at - first.evaluate("(el) => el.getBoundingClientRect().height") - at <= 20
    assert scrolled < 3000

    first.locator("[data-act=toggle-file]").click()

    expect(first).not_to_have_class(CLOSED)
    assert tops(page, first)[0] == scrolled

    page.evaluate(BELOW_THE_TOP, [page.locator("#col").element_handle(), second.element_handle()])
    before = tops(page, second)
    assert abs(before[1] - 200) <= 1
    second.locator("[data-act=toggle-file]").click()

    expect(second).to_have_class(CLOSED)
    assert tops(page, second) == before
