"""Rules 322 to 330: files marked viewed on Files changed. Every bar of a file the review changes has Viewed, a
button; a mark is kept in the browser by the review's opening commit, as the file's two sides when it was marked,
and holds while both sides are those; a browser that refuses the mark says so and the page goes on; marking folds
the card and a load starts a viewed file folded; the tree checks the viewed files and counts them under its head;
the file in view, which the tree marks and v marks or unmarks; stepping passes over a folded file and the brackets
stop at its bar; All files, a finished review, a removed or renamed file and a file opened from the tree. Driven
through the data-cd hooks, the marks read from the browser's local storage and the sides from git."""

import json
import re
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

LOGO = "docs/logo.bin"
MODULE = "src/coduck/page/files.js"
# Beside the demo branch's three files: a binary file and a module long enough that its bar sticks while it is read.
MODULE_TEXT = "".join(f"export const line{n} = {n};\n" for n in range(1, 301))
ADDED = {LOGO: b"\x00\x01\x02 a logo, no text\n", MODULE: MODULE_TEXT}
CHANGED = ["calc.py", "doc.md", "notes.txt", LOGO, MODULE]
README = "# Demo\n\nA small repository of the tests.\n\nBoth sides keep it.\n"
UNMARKED = "Mark the file viewed: it folds and counts in the tree (v)"
MARKED = "Viewed: unmark it to read the file again (v)"
GREY = "rgb(246, 248, 250)"
CLOSED = re.compile(r"\bclosed\b")
ON = re.compile(rp.ON)
CALC_AGAIN = g.CALC_ON_BRANCH + "\n\nTOTAL = 0\n"

PRESSED = "(found) => found.filter((el) => el.getAttribute('aria-pressed') === 'true').map((el) => el.dataset.path)"
PATHS = "(found) => found.map((el) => el.dataset.path)"
TOPS = "([col, ...els]) => [col.scrollTop, ...els.map((el) => el.getBoundingClientRect().top - col.getBoundingClientRect().top)]"
PUT = "([col, el, at]) => { col.scrollTop += el.getBoundingClientRect().top - col.getBoundingClientRect().top - at; }"
# Whether Viewed ends its bar: no other part of the bar ends right of it.
AT_THE_RIGHT_END = """(bar) => {
  const viewed = bar.querySelector("[data-cd=file-viewed]").getBoundingClientRect();
  return [...bar.querySelectorAll("*")].every((el) => {
    const box = el.getBoundingClientRect();
    return el.closest("[data-cd=file-viewed]") || box.width === 0 || box.right <= viewed.right + 1;
  });
}"""
UNDER_THE_HEAD = """(tree) => [
  tree.querySelector("[data-cd=viewed-count]").getBoundingClientRect().top,
  tree.querySelector(".tree-head").getBoundingClientRect().bottom,
]"""
# Makes the browser refuse each method of its local storage named, as a full or a turned off storage does; the
# session storage of the tab works on.
REFUSE = """(names) => {
  for (const name of names) {
    const own = Storage.prototype[name];
    Storage.prototype[name] = function (...args) {
      if (this === window.localStorage) throw new DOMException("The browser keeps nothing here.", "QuotaExceededError");
      return own.apply(this, args);
    };
  }
}"""


@pytest.fixture
def name(repo, coduck, note) -> str:
    """The review of the demo branch, which also adds the binary file and the long module."""
    g.commit_files(repo.worktree, ADDED, "Add the logo and the module of the files")
    return rp.opened(coduck, repo.worktree, note)


# ==== the marks in the browser and the sides in git


def key_of(isolated, name: str) -> str:
    """The key of the review's marks: the version of the commit that opened it, the action id of its open (rule 352),
    as the marks of what is new are kept by."""
    store = rp.store(isolated)
    return f"coduck.viewed.{g.version_of(store, g.history(store, g.review_ref(name))[-1])}"


def stored(page: Page, key: str) -> Any:
    """The value the browser keeps under the key, read as JSON, None while there is none."""
    text = page.evaluate("(key) => localStorage.getItem(key)", key)
    return None if text is None else json.loads(text)


def viewed_keys(page: Page) -> list[str]:
    return page.evaluate("() => Object.keys(localStorage).filter((key) => key.startsWith('coduck.viewed.')).sort()")


def span(repo) -> tuple[str, str]:
    """The merge base of the branch with main and the branch's head, as they are now."""
    head = g.head(repo.worktree)
    return g.merge_base(repo.root, "main", head), head


def side(repo, commit: str, path: str) -> str | None:
    """The id git gives the object at the path in the commit, None where the commit holds nothing there."""
    found = g.git_run(repo.root, "rev-parse", f"{commit}:{path}")
    return found.stdout.strip() if found.returncode == 0 else None


def sides(repo, at: tuple[str, str], path: str) -> list[str | None]:
    return [side(repo, at[0], path), side(repo, at[1], path)]


# ==== the page


def viewed(page: Page, path: str) -> Locator:
    return rp.card(page, path).locator(cd("file-viewed"))


def bar(page: Page, path: str) -> Locator:
    return rp.card(page, path).locator(cd("file-bar"))


def pressed(page: Page) -> list[str]:
    """The paths whose Viewed is pressed, in the order of the cards."""
    return page.locator(cd("file-viewed")).evaluate_all(PRESSED)


def mark(page: Page, path: str) -> None:
    """Clicks the file's Viewed, unpressed, and waits until it is pressed."""
    expect(viewed(page, path)).to_have_attribute("aria-pressed", "false")
    viewed(page, path).click()
    expect(viewed(page, path)).to_have_attribute("aria-pressed", "true")


def unmark(page: Page, path: str) -> None:
    expect(viewed(page, path)).to_have_attribute("aria-pressed", "true")
    viewed(page, path).click()
    expect(viewed(page, path)).to_have_attribute("aria-pressed", "false")


def expect_marked(page: Page, path: str, on: bool) -> None:
    """Waits until the file's Viewed and its card say whether its mark holds."""
    expect(viewed(page, path)).to_have_attribute("aria-pressed", "true" if on else "false")
    if on:
        expect(rp.card(page, path)).to_have_attribute("data-viewed", "true")
    else:
        expect(rp.card(page, path)).not_to_have_attribute("data-viewed", "true")


def cards(page: Page, count: int) -> list[str]:
    """Waits until the column holds count cards and answers their paths in the order they stand."""
    found = page.locator(f"#col {cd('file')}")
    expect(found).to_have_count(count)
    return found.evaluate_all(PATHS)


def expect_in_view(page: Page, path: str) -> None:
    """Waits until the one row the tree marks as the file in view is the file's."""
    pf.expect_attrs(rp.tree(page).locator(f"{cd('tree-file')}.on"), "data-path", [path])


def count_line(page: Page) -> Locator:
    return rp.tree(page).locator(cd("viewed-count"))


def expect_count(page: Page, viewed_files: int, files: int) -> None:
    line = count_line(page)
    expect(line).to_have_attribute("data-n", str(viewed_files))
    expect(line).to_have_attribute("data-files", str(files))
    expect(line).to_contain_text(f"{viewed_files} of {files} viewed")


def navpos(page: Page) -> Locator:
    return page.locator("#navpos")


def tops(page: Page, *found: Locator) -> list[float]:
    """How far the files column is scrolled, then where the top of each element stands below the column's top."""
    return page.evaluate(TOPS, [page.locator("#col").element_handle(), *[el.element_handle() for el in found]])


def height(found: Locator) -> float:
    return found.evaluate("(el) => el.getBoundingClientRect().height")


def put(page: Page, found: Locator, at: float) -> None:
    """Scrolls the files column so that the element's top stands at px below the column's top."""
    page.evaluate(PUT, [page.locator("#col").element_handle(), found.element_handle(), at])


def scroll_col(page: Page, top: float | None) -> None:
    """Scrolls the files column to top, to its end for None."""
    page.locator("#col").evaluate("(col, top) => { col.scrollTop = top === null ? col.scrollHeight : top; }", top)


def open_from_tree(page: Page, path: str) -> Locator:
    """Clicks the row of a file without a card and answers the card it gives."""
    row = rp.tree_file(page, path)
    expect(row).to_have_attribute("data-act", "open-file")
    row.click()
    card = rp.card(page, path)
    expect(card.locator(".card-head")).to_be_visible()
    return card


def is_file_read(name: str, path: str):
    """A matcher of pf.failing for the page's read of one file of the review."""

    def matches(method: str, url: str) -> bool:
        parts = urlsplit(url)
        return method == "GET" and parts.path == f"/api/reviews/{name}/file" and parse_qs(parts.query).get("path") == [path]

    return matches


def threads_with(isolated, name: str, body: str) -> list[str]:
    review = rp.kept(isolated, name)
    return [tid for tid in review.threads if body in review.messages(tid)]


# ==== Rule 322: Viewed on a file's bar


def test_every_changed_files_bar_has_viewed_and_no_other_card_has_it(repo, server, name, tab):
    rp.kept_on_both(repo, {"README.md": README, "src/coduck/page/app.js": "export const app = 1;\n"})
    head = g.commit_files(repo.worktree, {"notes.txt": None}, "Take the notes away")
    server.new_thread(name, path="README.md", side="new", lines=(1, 1), commit=head, body="Is the title right?")
    unread = pf.failing(tab, is_file_read(name, "calc.py"), status=500, error="the file could not be read")
    rp.files_tab(tab, server, name)
    expect(rp.card(tab, "calc.py")).to_contain_text("This file did not load")
    expect(rp.card(tab, "notes.txt").locator(".card-head .st")).to_have_text("D")
    expect(rp.card(tab, LOGO)).to_contain_text("Binary file, not shown.")
    expect(rp.card(tab, "README.md").locator(".card-head")).to_contain_text("Not changed")
    rp.card(tab, "doc.md").locator("[data-act=toggle-file]").click()
    expect(rp.card(tab, "doc.md")).to_have_class(CLOSED)

    for path in CHANGED:
        button = viewed(tab, path)
        expect(button).to_have_text("Viewed")
        expect(button).to_have_attribute("data-path", path)
        expect(button).to_have_attribute("data-act", "file-viewed")
        expect(button).to_have_attribute("aria-pressed", "false")
        expect(button).to_have_attribute("title", UNMARKED)
        expect(button.locator("input")).to_have_count(0)
        assert button.evaluate("(el) => el.tagName") == "BUTTON"
        assert bar(tab, path).evaluate(AT_THE_RIGHT_END), f"Viewed does not end the bar of {path}"
        expect(rp.card(tab, path)).not_to_have_attribute("data-viewed", "true")
        expect(bar(tab, path)).not_to_have_css("background-color", GREY)
    expect(rp.card(tab, "README.md").locator(cd("file-viewed"))).to_have_count(0)
    expect(tab.locator(cd("file-viewed"))).to_have_count(len(CHANGED))

    mark(tab, "calc.py")

    expect(viewed(tab, "calc.py")).to_have_attribute("title", MARKED)
    expect(rp.card(tab, "calc.py")).to_have_attribute("data-viewed", "true")
    expect(bar(tab, "calc.py")).to_have_css("background-color", GREY)
    expect(bar(tab, MODULE)).not_to_have_css("background-color", GREY)
    unread.on = False
    expect(rp.card(tab, "calc.py")).not_to_contain_text("This file did not load")
    expect_marked(tab, "calc.py", True)

    shown = cards(tab, len(CHANGED) + 1)
    assert shown[0] in CHANGED
    viewed(tab, "calc.py").evaluate("(el) => el.focus({ preventScroll: true })")
    scroll_col(tab, 0)
    tab.keyboard.press("]")

    expect(navpos(tab)).to_have_text(f"File 1 of {len(shown)}")

    tab.keyboard.press("v")

    expect_marked(tab, shown[0], True)

    tab.keyboard.press("n")

    expect(navpos(tab)).to_have_text(re.compile(r"^Change \d+ of \d+$"))

    rp.all_files_on(tab)
    app = open_from_tree(tab, "src/coduck/page/app.js")

    expect(app.locator(cd("file-viewed"))).to_have_count(0)
    expect(tab.locator(cd("file-viewed"))).to_have_count(len(CHANGED))
    expect_count(tab, 2, len(CHANGED))


# ==== Rule 323: the mark, and when it holds


def test_a_mark_is_kept_in_the_browser_by_the_opening_and_the_two_sides(repo, server, name, isolated, chromium, tab):
    key = key_of(isolated, name)
    at = span(repo)
    rp.files_tab(tab, server, name)
    expect(viewed(tab, "calc.py")).to_be_visible()
    other = tab.context.new_page()
    errors: list[str] = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    rp.files_tab(other, server, name)

    mark(other, "notes.txt")
    mark(tab, "calc.py")
    mark(tab, LOGO)

    assert viewed_keys(tab) == [key]
    assert sides(repo, at, LOGO)[0] is None
    assert stored(tab, key) == {"notes.txt": sides(repo, at, "notes.txt"), "calc.py": sides(repo, at, "calc.py"), LOGO: [None, side(repo, at[1], LOGO)]}

    rp.files_tab(tab, server, name)

    for path in ("calc.py", LOGO, "notes.txt"):
        expect_marked(tab, path, True)
    assert pressed(tab) == [path for path in cards(tab, len(CHANGED)) if path in ("calc.py", LOGO, "notes.txt")]

    elsewhere, its_errors = pf.other_tab(chromium)
    try:
        rp.files_tab(elsewhere, server, name)
        expect(elsewhere.locator(cd("file-viewed"))).to_have_count(len(CHANGED))
        assert pressed(elsewhere) == []
        assert viewed_keys(elsewhere) == []
    finally:
        elsewhere.context.close()
    assert its_errors == []

    unmark(tab, "calc.py")

    assert stored(tab, key) == {"notes.txt": sides(repo, at, "notes.txt"), LOGO: [None, side(repo, at[1], LOGO)]}

    unmark(tab, LOGO)
    unmark(tab, "notes.txt")

    assert viewed_keys(tab) == []
    assert errors == []


def test_a_new_head_that_changes_a_file_ends_its_mark_and_one_that_leaves_it_keeps_it(repo, server, name, isolated, tab):
    key = key_of(isolated, name)
    marked = sides(repo, span(repo), "calc.py")
    rp.files_tab(tab, server, name)
    notes = rp.card(tab, "notes.txt")
    mark(tab, "calc.py")
    assert stored(tab, key) == {"calc.py": marked}

    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")

    expect(notes).to_contain_text("epsilon")
    expect_marked(tab, "calc.py", True)

    g.commit_on_main(repo, {"main.txt": "Main moves on.\n"}, "Move main on")
    g.rebase(repo.worktree)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note")
    assert sides(repo, span(repo), "calc.py") == marked

    expect(notes).to_contain_text("zeta")
    expect_marked(tab, "calc.py", True)

    again = g.commit_files(repo.worktree, {"calc.py": CALC_AGAIN}, "Change the calculator again")

    expect(rp.card(tab, "calc.py")).to_contain_text("TOTAL = 0")
    expect_marked(tab, "calc.py", False)
    assert stored(tab, key) == {"calc.py": marked}

    g.commit_files(repo.worktree, {"calc.py": g.CALC_ON_BRANCH}, "Take the change of the calculator back")

    expect_marked(tab, "calc.py", True)

    g.create_branch(repo.root, "from-the-change", again)
    server.post(f"/api/reviews/{name}/base", {"base": "from-the-change"}).expect_ok()
    moved = sides(repo, (again, g.head(repo.worktree)), "calc.py")
    assert moved[0] != marked[0] and moved[1] == marked[1]

    expect(rp.card(tab, "notes.txt")).to_have_count(0)
    expect_marked(tab, "calc.py", False)
    assert stored(tab, key) == {"calc.py": marked}


def unreadable(case: str, calc: list, notes: list) -> tuple[str, list[str]]:
    """The text stored for the case, and the files it marks: an entry that can be read marks its file still."""
    return {
        "no JSON": ('{"calc.py": [', []),
        "null": ("null", []),
        "a list": (json.dumps([{"calc.py": calc, "notes.txt": notes}]), []),
        "a pair of three": (json.dumps({"calc.py": [*calc, calc[1]], "notes.txt": notes}), ["notes.txt"]),
        "short ids": (json.dumps({"calc.py": [calc[0][:7], calc[1][:7]], "notes.txt": notes}), ["notes.txt"]),
    }[case]


@pytest.mark.parametrize("case", ["no JSON", "null", "a list", "a pair of three", "short ids"])
def test_a_stored_value_the_page_cannot_read_marks_nothing(case, repo, server, name, isolated, tab):
    key = key_of(isolated, name)
    at = span(repo)
    text, marks = unreadable(case, sides(repo, at, "calc.py"), sides(repo, at, "notes.txt"))
    tab.goto(rp.address(server, name))
    expect(rp.head(tab)).to_be_visible()
    tab.evaluate("([key, text]) => localStorage.setItem(key, text)", [key, text])

    rp.files_tab(tab, server, name)

    expect(tab.locator(cd("file-viewed"))).to_have_count(len(CHANGED))
    for path in marks:
        expect_marked(tab, path, True)
    assert pressed(tab) == marks
    expect(tab.locator(f'{cd("file")}[data-viewed="true"]')).to_have_count(len(marks))
    expect(rp.card(tab, "calc.py")).not_to_have_class(CLOSED)
    expect_count(tab, len(marks), len(CHANGED))
    assert tab.evaluate("(key) => localStorage.getItem(key)", key) == text


# ==== Rule 324: storage that refuses


def test_storage_that_refuses_the_mark_says_so_and_the_page_goes_on(repo, server, name, isolated, tab):
    key = key_of(isolated, name)
    notes = sides(repo, span(repo), "notes.txt")
    rp.files_tab(tab, server, name)
    mark(tab, "notes.txt")
    tab.evaluate(REFUSE, ["setItem"])

    viewed(tab, "calc.py").click()

    expect(rp.say(tab, "This browser did not keep the mark, so calc.py is not marked viewed.")).to_be_visible()
    expect_marked(tab, "calc.py", False)
    expect(rp.card(tab, "calc.py")).not_to_have_class(CLOSED)
    expect_marked(tab, "notes.txt", True)
    assert stored(tab, key) == {"notes.txt": notes}
    assert tab.evaluate("() => Object.keys(sessionStorage).filter((key) => key.includes('viewed'))") == []

    g.commit_files(repo.worktree, {MODULE: MODULE_TEXT + "export const later = 301;\n"}, "Add a line to the module")

    expect(rp.card(tab, MODULE)).to_contain_text("export const later = 301;")
    expect_marked(tab, "calc.py", False)
    expect(rp.card(tab, "calc.py")).not_to_have_class(CLOSED)
    expect_marked(tab, "notes.txt", True)

    tab.add_init_script(f"({REFUSE})(['getItem', 'setItem']);")
    rp.files_tab(tab, server, name)

    expect(tab.locator(cd("file-viewed"))).to_have_count(len(CHANGED))
    assert pressed(tab) == []
    expect(rp.card(tab, "notes.txt")).not_to_have_class(CLOSED)

    viewed(tab, "doc.md").click()

    expect(rp.say(tab, "This browser did not keep the mark, so doc.md is not marked viewed.")).to_be_visible()
    expect_marked(tab, "doc.md", False)
    expect(rp.card(tab, "doc.md")).not_to_have_class(CLOSED)

    tab.keyboard.press("n")

    expect(navpos(tab)).to_have_text(re.compile(r"^Change \d+ of \d+$"))

    card = rp.card(tab, "notes.txt")
    card.locator('[data-cd=line][data-side=new][data-line="4"]').click()
    composer = card.locator(cd("composer")).last
    composer.locator("textarea").fill("Why a fourth note?")
    composer.locator(cd("composer-submit")).click()

    expect(card.locator(cd("draft"))).to_contain_text("Why a fourth note?")

    tab.locator(cd("post-all")).click()
    tab.locator(cd("post-confirm")).click()

    expect(tab.locator("[role=dialog]")).to_have_count(0)
    rp.pumped(tab, lambda: len(threads_with(isolated, name, "Why a fourth note?")) == 1, what="the thread posted")
    expect(card.locator(cd("thread"), has_text="Why a fourth note?")).to_have_count(1)


# ==== Rule 325: marks and folds


def test_marking_folds_unmarking_opens_and_a_load_starts_viewed_files_folded(repo, server, name, tab):
    rp.files_tab(tab, server, name)
    doc = rp.card(tab, "doc.md")
    expect(viewed(tab, "doc.md")).to_be_visible()
    put(tab, doc, 200)
    before = tops(tab, doc)
    assert abs(before[1] - 200) <= 1

    mark(tab, "doc.md")

    expect(doc).to_have_class(CLOSED)
    assert tops(tab, doc) == pytest.approx(before, abs=1)

    unmark(tab, "doc.md")

    expect(doc).not_to_have_class(CLOSED)
    assert tops(tab, doc) == pytest.approx(before, abs=1)

    mark(tab, "notes.txt")
    rp.files_tab(tab, server, name)

    expect_marked(tab, "notes.txt", True)
    expect(rp.card(tab, "notes.txt")).to_have_class(CLOSED)
    for path in CHANGED:
        if path != "notes.txt":
            expect(rp.card(tab, path)).not_to_have_class(CLOSED)


def test_a_card_folded_by_its_mark_opens_when_the_mark_ends(repo, server, name, tab):
    rp.files_tab(tab, server, name)
    calc, notes, doc = rp.card(tab, "calc.py"), rp.card(tab, "notes.txt"), rp.card(tab, "doc.md")
    for path in ("calc.py", "notes.txt", "doc.md"):
        mark(tab, path)
        expect(rp.card(tab, path)).to_have_class(CLOSED)

    notes.locator("[data-act=toggle-file]").click()
    rp.tree_file(tab, "doc.md").click()

    expect(notes).not_to_have_class(CLOSED)
    expect(doc).not_to_have_class(CLOSED)

    g.commit_files(repo.worktree, {MODULE: MODULE_TEXT + "export const later = 301;\n"}, "Add a line to the module")

    expect(rp.card(tab, MODULE)).to_contain_text("export const later = 301;")
    expect(notes).not_to_have_class(CLOSED)
    expect(doc).not_to_have_class(CLOSED)
    expect(calc).to_have_class(CLOSED)
    for path in ("calc.py", "notes.txt", "doc.md"):
        expect_marked(tab, path, True)

    notes.locator("[data-act=toggle-file]").click()

    expect(notes).to_have_class(CLOSED)

    g.commit_files(repo.worktree, {"calc.py": CALC_AGAIN, "notes.txt": g.NOTES_ON_BRANCH + "epsilon\n", "doc.md": g.DOC_ON_BRANCH + "\nA later line.\n"}, "Change the calculator, the notes and the guide again")

    for path in ("calc.py", "notes.txt", "doc.md"):
        expect_marked(tab, path, False)
    expect(calc).not_to_have_class(CLOSED)
    expect(calc).to_contain_text("TOTAL = 0")
    expect(notes).to_have_class(CLOSED)
    expect(doc).not_to_have_class(CLOSED)


def test_marking_from_a_stuck_bar_leaves_the_next_file_under_it(repo, server, name, tab):
    rp.files_tab(tab, server, name)
    module = rp.card(tab, MODULE)
    expect(viewed(tab, MODULE)).to_be_visible()
    shown = cards(tab, len(CHANGED))
    following = rp.card(tab, shown[shown.index(MODULE) + 1])
    expect(module.locator('[data-cd=line][data-side=new][data-line="300"]')).to_have_count(1)
    put(tab, module.locator('[data-cd=line][data-side=new][data-line="150"]'), 300)
    stuck = tops(tab, module)
    assert stuck[1] < 0

    viewed(tab, MODULE).click()

    expect_marked(tab, MODULE, True)
    expect(module).to_have_class(CLOSED)
    scrolled, at, next_at = tops(tab, module, following)
    assert abs(at) <= 1
    assert 0 <= next_at - height(module) - at <= 20
    assert scrolled < stuck[0]


# ==== Rule 326: the tree shows the marks and counts them


def test_the_tree_marks_viewed_files_and_counts_them_under_its_head(repo, server, name, tab):
    rp.kept_on_both(repo, {f"many/f-{n:02}.txt": f"{n}\n" for n in range(1, 61)})
    head = g.head(repo.worktree)
    server.new_thread(name, path="doc.md", side="new", lines=(1, 1), commit=head, body="Is the title right?")
    server.act_ok(name, "direct", "edit", path="doc.md", commit=head, text=g.DOC_ON_BRANCH + "\nOne more line.\n")
    rp.files_tab(tab, server, name)
    doc, notes = rp.tree_file(tab, "doc.md"), rp.tree_file(tab, "notes.txt")
    line = count_line(tab)

    expect_count(tab, 0, len(CHANGED))
    expect(line).to_contain_text("v marks the file in view")
    expect(line.locator(cd("viewed-bar"))).to_have_count(1)
    expect(rp.tree(tab).locator(cd("tree-viewed"))).to_have_count(0)

    mark(tab, "doc.md")

    expect(doc).to_have_attribute("data-viewed", "true")
    expect(doc.locator(cd("tree-viewed"))).to_have_count(1)
    expect(doc.locator(cd("tree-threads"))).to_have_text("1")
    expect(doc.locator(cd("tree-edit"))).to_have_count(1)
    expect(doc.locator(".tmeta")).to_be_visible()
    expect_count(tab, 1, len(CHANGED))
    muted = [row.locator(".tname").evaluate("(el) => getComputedStyle(el).color") for row in (doc, notes)]
    assert muted[0] != muted[1]

    mark(tab, "notes.txt")

    expect_count(tab, 2, len(CHANGED))

    unmark(tab, "notes.txt")

    expect_count(tab, 1, len(CHANGED))
    expect(notes).not_to_have_attribute("data-viewed", "true")
    expect(notes.locator(cd("tree-viewed"))).to_have_count(0)

    rp.all_files_on(tab)
    rp.tree_dir(tab, "many/").click()

    expect(rp.tree_file(tab, "many/f-60.txt")).to_be_attached()
    expect(doc).to_have_attribute("data-viewed", "true")
    expect(doc.locator(cd("tree-viewed"))).to_have_count(1)
    expect(rp.tree_file(tab, "many/f-01.txt").locator(cd("tree-viewed"))).to_have_count(0)
    expect_count(tab, 1, len(CHANGED))
    top, head_bottom = rp.tree(tab).evaluate(UNDER_THE_HEAD)
    assert abs(top - head_bottom) <= 1

    rp.tree(tab).evaluate("(tree) => { tree.scrollTop = 400; }")

    assert (rp.tree_scroll(tab) or 0) > 0
    scrolled_top, scrolled_head_bottom = rp.tree(tab).evaluate(UNDER_THE_HEAD)
    assert abs(scrolled_top - top) <= 1
    assert abs(scrolled_top - scrolled_head_bottom) <= 1

    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH + "\nA later line.\n"}, "Add a line to the guide")

    expect(doc).not_to_have_attribute("data-viewed", "true")
    expect(doc.locator(cd("tree-viewed"))).to_have_count(0)
    expect_count(tab, 0, len(CHANGED))

    g.commit_files(repo.worktree, dict(g.MAIN_FILES) | {LOGO: None, MODULE: None}, "Take every change back")

    expect(tab.locator(cd("no-changes"))).to_be_visible()
    expect(count_line(tab)).to_have_count(0)
    expect(rp.tree(tab).locator(".tree-head")).to_be_visible()


# ==== Rule 327: the file in view


def test_the_file_in_view_is_the_one_the_tree_marks(repo, server, name, tab):
    rp.files_tab(tab, server, name)
    shown = cards(tab, len(CHANGED))

    expect_in_view(tab, shown[0])

    rp.card(tab, shown[2]).locator("[data-act=toggle-file]").click()
    expect(rp.card(tab, shown[2])).to_have_class(CLOSED)
    scroll_col(tab, 0)
    for n in (1, 2, 3, 4):
        tab.keyboard.press("]")

        expect(navpos(tab)).to_have_text(f"File {n} of {len(shown)}")
        expect_in_view(tab, shown[n - 1])

    tab.keyboard.press("v")

    expect_marked(tab, shown[3], True)
    expect_in_view(tab, shown[4])

    scroll_col(tab, 0)

    expect_in_view(tab, shown[0])

    scroll_col(tab, None)

    expect_in_view(tab, shown[-1])


# ==== Rule 328: v


def test_v_marks_the_file_in_view_and_the_next_file_comes_under_its_bar(repo, server, name, isolated, tab):
    key = key_of(isolated, name)
    rp.files_tab(tab, server, name)
    shown = cards(tab, len(CHANGED))
    expect(tab.locator(cd("file-viewed"))).to_have_count(len(CHANGED))

    for n in (0, 1, 2):
        expect_in_view(tab, shown[n])

        tab.keyboard.press("v")

        expect_marked(tab, shown[n], True)
        expect(rp.card(tab, shown[n])).to_have_class(CLOSED)
        expect_in_view(tab, shown[n + 1])
        _, at, next_at = tops(tab, rp.card(tab, shown[n]), rp.card(tab, shown[n + 1]))
        assert abs(at) <= 1
        assert 0 <= next_at - height(rp.card(tab, shown[n])) - at <= 20
    assert sorted(stored(tab, key)) == sorted(shown[:3])
    scroll_col(tab, 0)
    expect_in_view(tab, shown[0])
    before = tops(tab, rp.card(tab, shown[0]))

    tab.keyboard.press("v")

    expect_marked(tab, shown[0], False)
    expect(rp.card(tab, shown[0])).not_to_have_class(CLOSED)
    assert tops(tab, rp.card(tab, shown[0])) == pytest.approx(before, abs=1)
    assert sorted(stored(tab, key)) == sorted(shown[1:3])
    before = stored(tab, key)

    rp.tab_button(tab, "overview").click()
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    tab.keyboard.press("v")
    tab.wait_for_timeout(300)

    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    assert stored(tab, key) == before

    g.commit_files(repo.worktree, dict(g.MAIN_FILES) | {LOGO: None, MODULE: None}, "Take every change back")
    rp.tab_button(tab, "files").click()
    expect(tab.locator(cd("no-changes"))).to_be_visible()
    expect(tab.locator(cd("file"))).to_have_count(0)
    tab.keyboard.press("v")
    tab.wait_for_timeout(300)

    assert stored(tab, key) == before


def test_a_held_v_marks_one_file(repo, server, name, isolated, tab):
    key = key_of(isolated, name)
    rp.files_tab(tab, server, name)
    shown = cards(tab, len(CHANGED))
    expect_in_view(tab, shown[0])

    tab.keyboard.down("v")
    expect_marked(tab, shown[0], True)
    expect_in_view(tab, shown[1])
    for _ in range(3):
        tab.keyboard.down("v")
    tab.keyboard.up("v")
    tab.wait_for_timeout(300)

    assert pressed(tab) == [shown[0]]
    assert list(stored(tab, key)) == [shown[0]]

    tab.keyboard.press("v")

    expect_marked(tab, shown[1], True)


# ==== Rule 329: stepping passes over a folded file


def test_n_and_j_pass_over_a_folded_file_and_brackets_stop_at_its_bar(repo, server, name, tab):
    head = g.head(repo.worktree)
    for path, line in (("calc.py", 2), ("notes.txt", 4)):
        server.new_thread(name, path=path, side="new", lines=(line, line), commit=head, body=f"About line {line} of {path}.")
    rp.files_tab(tab, server, name)
    expect(tab.locator(f"#col {cd('thread')}")).to_have_count(2)

    def first(key: str, words: str | re.Pattern[str]) -> None:
        scroll_col(tab, 0)
        tab.keyboard.press(key)
        expect(navpos(tab)).to_have_text(words)

    first("n", re.compile(r"^Change 1 of \d+$"))
    changes = int((navpos(tab).text_content() or "").rsplit(" ", 1)[1])
    first("j", "Thread 1 of 2")

    mark(tab, "calc.py")
    expect(rp.card(tab, "calc.py")).to_have_class(CLOSED)

    first("n", f"Change 1 of {changes - 1}")
    first("j", "Thread 1 of 1")

    rp.card(tab, "notes.txt").locator("[data-act=toggle-file]").click()
    expect(rp.card(tab, "notes.txt")).to_have_class(CLOSED)

    first("n", f"Change 1 of {changes - 2}")
    first("j", "No threads shown")

    shown = cards(tab, len(CHANGED))
    at = shown.index("calc.py")
    calc = rp.card(tab, "calc.py")
    scroll_col(tab, 0)
    for n in range(1, at + 2):
        tab.keyboard.press("]")
        expect(navpos(tab)).to_have_text(f"File {n} of {len(shown)}")

    expect(calc).to_have_class(CLOSED)
    assert abs(tops(tab, calc)[1] - 12) <= 1

    tab.keyboard.press("]")
    expect(navpos(tab)).to_have_text(f"File {at + 2} of {len(shown)}")
    tab.keyboard.press("[")

    expect(navpos(tab)).to_have_text(f"File {at + 1} of {len(shown)}")
    expect(calc).to_have_class(CLOSED)
    assert abs(tops(tab, calc)[1] - 12) <= 1


# ==== Rule 330: the cases at the edges


def test_viewed_under_all_files_and_on_a_finished_review(repo, server, name, isolated, tab):
    rp.kept_on_both(repo, {"README.md": README})
    key = key_of(isolated, name)
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    readme = rp.tree_file(tab, "README.md")
    expect(readme).to_be_visible()

    expect(tab.locator(cd("file-viewed"))).to_have_count(len(CHANGED))
    expect_count(tab, 0, len(CHANGED))

    mark(tab, "calc.py")

    expect(rp.tree_file(tab, "calc.py")).to_have_attribute("data-viewed", "true")
    expect(rp.tree_file(tab, "calc.py").locator(cd("tree-viewed"))).to_have_count(1)
    expect(readme).not_to_have_attribute("data-viewed", "true")
    expect(readme.locator(cd("tree-viewed"))).to_have_count(0)
    expect_count(tab, 1, len(CHANGED))

    recorded = span(repo)
    server.done(name).expect_ok()
    g.commit_files(repo.worktree, {"calc.py": CALC_AGAIN, "later.txt": "later\n"}, "Go on after the review")
    rp.files_tab(tab, server, name)

    expect(tab.locator(cd("file-viewed"))).to_have_count(len(CHANGED))
    expect(rp.card(tab, "later.txt")).to_have_count(0)
    expect_marked(tab, "calc.py", True)
    expect_count(tab, 1, len(CHANGED))
    sent = rp.writes(tab)

    mark(tab, "notes.txt")

    expect_count(tab, 2, len(CHANGED))
    assert stored(tab, key) == {"calc.py": sides(repo, recorded, "calc.py"), "notes.txt": sides(repo, recorded, "notes.txt")}
    tab.evaluate("true")
    assert sent == []


def test_a_removed_or_renamed_file_loses_its_mark(repo, server, name, isolated, tab):
    key = key_of(isolated, name)
    rp.files_tab(tab, server, name)
    mark(tab, "notes.txt")
    mark(tab, "calc.py")
    marks = stored(tab, key)

    g.commit_files(repo.worktree, {"notes.txt": None}, "Take the notes away")

    expect(rp.card(tab, "notes.txt").locator(".card-head .st")).to_have_text("D")
    expect_marked(tab, "notes.txt", False)
    expect(rp.tree_file(tab, "notes.txt").locator(cd("tree-viewed"))).to_have_count(0)
    expect_marked(tab, "calc.py", True)

    g.rename_file(repo.worktree, "calc.py", "calculator.py", "Rename the calculator")

    expect(rp.card(tab, "calculator.py").locator(".card-head .st")).to_have_text("A")
    expect(rp.card(tab, "calc.py").locator(".card-head .st")).to_have_text("D")
    expect_marked(tab, "calc.py", False)
    expect_marked(tab, "calculator.py", False)
    expect_count(tab, 0, len(CHANGED) + 1)
    assert stored(tab, key) == marks


def test_a_file_opened_from_the_tree_has_no_viewed_and_v_does_nothing_on_it(repo, server, name, tab):
    rp.kept_on_both(repo, {"README.md": README})
    rp.files_tab(tab, server, name)
    rp.all_files_on(tab)
    readme = open_from_tree(tab, "README.md")

    expect(readme.locator(cd("file-viewed"))).to_have_count(0)
    expect(tab.locator(cd("file-viewed"))).to_have_count(len(CHANGED))
    expect_count(tab, 0, len(CHANGED))
    expect_in_view(tab, "README.md")
    before = tops(tab, readme)

    tab.keyboard.press("v")
    tab.wait_for_timeout(300)

    assert pressed(tab) == []
    assert viewed_keys(tab) == []
    expect(readme).not_to_have_class(CLOSED)
    assert tops(tab, readme) == pytest.approx(before, abs=1)
    expect_count(tab, 0, len(CHANGED))
