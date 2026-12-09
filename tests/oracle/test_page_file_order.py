"""Rules 319 and 320: one order for a review's files, the tree's: two paths compare segment by segment, a folder before
a file where they part and names by code point. The cards of Files changed, the tree in both modes and Overview's list
of changed files follow it, and so do the steps through changes and threads, the tree's mark of the file in view, a
card a file gains later and the place a redraw keeps. Driven through the data-cd hooks."""

import re

import pytest
from playwright.sync_api import expect
from test_page_tree import open_from_tree

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

APP = "src/coduck/page/app.js"
# The files of rule 319 in the tree's order; by path they stand AGENTS.md, README.md, src-old/notes.txt and then the
# rest. README.md is long enough to be read inside, below its first line.
ORDER = ["src/coduck/page/files.js", "src/coduck/page/ui.js", "src/coduck/review.py", "src-old/notes.txt", "tests/oracle/test_page_tree.py", "AGENTS.md", "README.md"]
ON_MAIN = {"src/coduck/review.py": rp.numbered(8), APP: "const app = 1;\n"}
ON_BRANCH = {path: rp.numbered(20 if path == "README.md" else 3) for path in ORDER} | {"src/coduck/review.py": rp.numbered(9)}
# The rows of the tree of that review, a folder that holds one folder alone joined with it while All files is off.
ROWS_OFF = [
    "src/coduck/",
    "src/coduck/page/",
    "src/coduck/page/files.js",
    "src/coduck/page/ui.js",
    "src/coduck/review.py",
    "src-old/",
    "src-old/notes.txt",
    "tests/oracle/",
    "tests/oracle/test_page_tree.py",
    "AGENTS.md",
    "README.md",
]
ROWS_ON = [
    "src/",
    "src/coduck/",
    "src/coduck/page/",
    APP,
    "src/coduck/page/files.js",
    "src/coduck/page/ui.js",
    "src/coduck/review.py",
    "src-old/",
    "src-old/notes.txt",
    "tests/",
    "tests/oracle/",
    "tests/oracle/test_page_tree.py",
    "AGENTS.md",
    "README.md",
    "calc.py",
    "doc.md",
    "notes.txt",
]
STEP = re.compile(r"\w+ (\d+) of \d+")
# The file that holds the k-th step mark of the selector that the column shows.
AT_STEP = """([selector, k]) => [...document.querySelectorAll(`#col ${selector}`)].filter((el) => el.getClientRects().length > 0)[k - 1].closest("[data-cd=file]").dataset.path"""
# Scrolls the column down by step at a time to its end, and answers the tree's marked rows after each scroll.
SCROLLED_DOWN = """async (col, step) => {
  const frames = () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done))));
  const marks = [];
  for (;;) {
    await frames();
    marks.push([...document.querySelectorAll("#tree [data-cd=tree-file].on")].map((el) => el.dataset.path));
    if (col.scrollTop + col.clientHeight >= col.scrollHeight - 1) return marks;
    col.scrollTop += step;
  }
}"""
TOP_IN_COL = "(card) => card.getBoundingClientRect().top - document.getElementById('col').getBoundingClientRect().top"
FRAMES = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"


def order_review(repo, coduck, note):
    """Opens a review of a branch that changes src/coduck/review.py and adds the other files of ORDER, with
    src/coduck/page/app.js on main beside it; answers its name and the branch's worktree."""
    g.commit_on_main(repo, ON_MAIN, "Lay out the modules")
    return rp.branch_review(repo, coduck, note, "one-order", "Show the files in the order of the tree", files=ON_BRANCH)


def stepped(page, key: str, times: int, marks: str) -> list[tuple[str, str | None]]:
    """Presses the key times, and answers after each press the words of the step and the file its mark is in."""
    found = []
    for _ in range(times):
        page.keyboard.press(key)
        words = page.locator("#navpos").inner_text()
        at = STEP.fullmatch(words)
        found.append((words, page.evaluate(AT_STEP, [marks, int(at.group(1))]) if at else None))
    return found


def test_the_cards_the_tree_and_the_overview_list_follow_one_order_folders_first(repo, coduck, note, server, tab):
    name, _ = order_review(repo, coduck, note)

    tab.goto(rp.address(server, name))

    pf.expect_attrs(tab.locator("[data-sec=files] .s-file"), "data-path", ORDER)

    rp.tab_button(tab, "files").click()

    pf.expect_attrs(tab.locator(cd("file")), "data-path", ORDER)
    pf.expect_attrs(rp.tree(tab).locator(cd("tree-file", card="true")), "data-path", ORDER)


def test_both_modes_of_the_tree_agree_on_a_folder_whose_name_starts_another(repo, coduck, note, server, tab):
    name, _ = order_review(repo, coduck, note)
    rp.files_tab(tab, server, name)

    rp.expect_rows(tab, ROWS_OFF)

    rp.all_files_on(tab)

    rp.expect_rows(tab, ROWS_ON)

    rp.all_files(tab).click()

    rp.expect_rows(tab, ROWS_OFF)


def test_changes_and_threads_are_stepped_in_the_order_of_the_tree(repo, coduck, note, server, tab):
    name, worktree = order_review(repo, coduck, note)
    head = g.head(worktree)
    for path in ("README.md", "src-old/notes.txt", "src/coduck/review.py", "src/coduck/page/ui.js"):
        line = 9 if path == "src/coduck/review.py" else 1
        server.new_thread(name, path=path, side="new", lines=(line, line), commit=head, body=f"On a line of {path}.")
    rp.files_tab(tab, server, name)
    expect(tab.locator("#col [data-nav-thread]")).to_have_count(4)

    changes = stepped(tab, "n", len(ORDER) + 1, "[data-nav-change]") + stepped(tab, "p", 1, "[data-nav-change]")

    assert changes == [*((f"Change {n} of {len(ORDER)}", path) for n, path in enumerate(ORDER, start=1)), ("No more changes below", None), (f"Change {len(ORDER) - 1} of {len(ORDER)}", ORDER[-2])]

    tab.locator("#col").evaluate("(col) => { col.scrollTop = 0; }")
    threads = stepped(tab, "j", 5, "[data-nav-thread]") + stepped(tab, "k", 1, "[data-nav-thread]")

    in_order = ["src/coduck/page/ui.js", "src/coduck/review.py", "src-old/notes.txt", "README.md"]
    assert threads == [*((f"Thread {n} of 4", path) for n, path in enumerate(in_order, start=1)), ("No more threads below", None), ("Thread 3 of 4", in_order[2])]


def test_the_trees_mark_goes_down_its_rows_as_the_column_scrolls(repo, coduck, note, server, tab):
    name, _ = order_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    pf.expect_attrs(tab.locator(cd("file")), "data-path", ORDER)

    marks = tab.locator("#col").evaluate(SCROLLED_DOWN, 25)

    assert all(len(marked) <= 1 for marked in marks), marks
    walked: list[str] = []
    for marked in marks:
        if marked and (not walked or walked[-1] != marked[0]):
            walked.append(marked[0])
    assert walked == ORDER


def test_a_file_opened_from_the_tree_takes_its_place_in_the_order(repo, coduck, note, server, tab):
    name, worktree = order_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)

    open_from_tree(tab, APP)

    pf.expect_attrs(tab.locator(cd("file")), "data-path", [APP, *ORDER])

    coduck.ok(worktree, "review", "comment", "calc.py", note("Does the calculator belong in this change?"))

    pf.expect_attrs(tab.locator(cd("file")), "data-path", [APP, *ORDER, "calc.py"])


def test_a_card_that_comes_above_the_one_read_leaves_the_reader_in_place(repo, coduck, note, server, tab):
    name, worktree = order_review(repo, coduck, note)
    rp.files_tab(tab, server, name)
    readme = rp.card(tab, "README.md")
    expect(readme).to_contain_text("Line 20.")
    tab.locator("#col").evaluate("(col, card) => { col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top + 100; }", readme.element_handle())
    tab.evaluate(FRAMES)
    before = readme.evaluate(TOP_IN_COL)
    assert before == pytest.approx(-100, abs=1)

    g.commit_files(worktree, {"src/aaa.txt": "aaa\n"}, "Add a file at the start of the source folder")

    pf.expect_attrs(tab.locator(cd("file")), "data-path", [*ORDER[:3], "src/aaa.txt", *ORDER[3:]])
    tab.evaluate(FRAMES)
    assert readme.evaluate(TOP_IN_COL) == pytest.approx(before, abs=1)
    assert rp.box(rp.card(tab, "src/aaa.txt"))["y"] < rp.box(readme)["y"]
