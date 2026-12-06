"""Rules 323 and 327 in the page's code: the marks are kept by path in a map and written from it, so that a file named
after a key that every object of the browser has keeps a mark of its own; after v marks a file the card after it is
the file in view until the column scrolls, kept by its path through a redraw, so that v pressed once per file marks
every file where a folded bar takes two lines or the column cannot scroll it to the top; and the marks another tab
wrote show on every card once the page reads them, as they show in the tree."""

import json
import re

import pytest
from playwright.sync_api import Page, expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

ODD = "__proto__"
STORED = "() => localStorage.getItem(Object.keys(localStorage).find((key) => key.startsWith('coduck.viewed.')))"
PATHS = "(found) => found.map((el) => el.dataset.path)"
PRESSED = "(found) => found.filter((el) => el.getAttribute('aria-pressed') === 'true').map((el) => el.dataset.path)"
CLOSED = re.compile(r"\bclosed\b")
# Beside the demo branch's three files: a binary file, whose folded bar takes two lines at 700 wide with the tree
# shown, and a module long enough that its bar sticks while it is read.
ADDED = {"docs/logo.bin": b"\x00\x01\x02 a logo, no text\n", "src/coduck/page/files.js": "".join(f"export const line{n} = {n};\n" for n in range(1, 301))}
# Three files of one line, which leave the column too short to scroll a folded bar to its top.
SHORT = {"a.txt": "a\n", "b.txt": "b\n", "c.txt": "c\n"}


def stored(page: Page) -> dict:
    text = page.evaluate(STORED)
    return {} if text is None else json.loads(text)


def viewed(page: Page, path: str):
    return rp.card(page, path).locator(cd("file-viewed"))


def cards(page: Page, count: int) -> list[str]:
    found = page.locator(f"#col {cd('file')}")
    expect(found).to_have_count(count)
    return found.evaluate_all(PATHS)


def pressed(page: Page) -> list[str]:
    return page.locator(cd("file-viewed")).evaluate_all(PRESSED)


def mark(page: Page, path: str) -> None:
    expect(viewed(page, path)).to_have_attribute("aria-pressed", "false")
    viewed(page, path).click()
    expect(viewed(page, path)).to_have_attribute("aria-pressed", "true")


def expect_in_view(page: Page, path: str) -> None:
    pf.expect_attrs(rp.tree(page).locator(f"{cd('tree-file')}.on"), "data-path", [path])


def opened(repo, coduck, note, kind: str) -> tuple[str, list[str]]:
    """Opens the review of the kind, and answers its name and the paths of the files it changes."""
    if kind == "short":
        name, _ = rp.branch_review(repo, coduck, note, "three-short-files", "Add three short files", files=SHORT)
        return name, list(SHORT)
    g.commit_files(repo.worktree, ADDED, "Add the logo and the module of the files")
    return rp.opened(coduck, repo.worktree, note), ["calc.py", "doc.md", "notes.txt", *ADDED]


def test_a_file_named_after_a_key_of_every_object_keeps_its_mark(repo, coduck, note, server, tab):
    name, _ = rp.branch_review(repo, coduck, note, "odd-names", "Add a file with an odd name", files={ODD: "a file named after a key of every object\n"})
    rp.files_tab(tab, server, name)
    expect(viewed(tab, ODD)).to_have_attribute("aria-pressed", "false")

    viewed(tab, ODD).click()

    expect(viewed(tab, ODD)).to_have_attribute("aria-pressed", "true")
    assert list(stored(tab)) == [ODD]

    rp.files_tab(tab, server, name)

    expect(viewed(tab, ODD)).to_have_attribute("aria-pressed", "true")
    expect(rp.card(tab, ODD)).to_have_attribute("data-viewed", "true")


@pytest.mark.parametrize(("width", "height", "kind"), [(700, 900, "demo"), (1500, 1200, "short"), (1400, 1600, "demo")])
def test_v_pressed_once_per_file_marks_every_file_in_order(width, height, kind, repo, coduck, note, server, tab):
    name, changed = opened(repo, coduck, note, kind)
    tab.set_viewport_size({"width": width, "height": height})
    rp.files_tab(tab, server, name)
    shown = cards(tab, len(changed))

    for n, path in enumerate(shown):
        expect_in_view(tab, path)
        tab.keyboard.press("v")

        expect(viewed(tab, path)).to_have_attribute("aria-pressed", "true")
        assert pressed(tab) == shown[: n + 1], f"press {n + 1} at {width} by {height}"
    expect_in_view(tab, shown[-1])
    assert sorted(stored(tab)) == sorted(shown)


def short_files(repo, coduck, note, server, tab, width: int, height: int) -> tuple[str, list[str]]:
    """Opens the review of the three short files on Files changed in a window of the size, and answers its name and
    the paths of its cards."""
    name, _ = rp.branch_review(repo, coduck, note, "three-short-files", "Add three short files", files=SHORT)
    tab.set_viewport_size({"width": width, "height": height})
    rp.files_tab(tab, server, name)
    return name, cards(tab, len(SHORT))


def marked_by_v(tab, paths: list[str]) -> None:
    for path in paths:
        tab.keyboard.press("v")
        expect(viewed(tab, path)).to_have_attribute("aria-pressed", "true")


def test_a_redraw_between_two_presses_of_v_changes_nothing(repo, coduck, note, server, tab):
    name, shown = short_files(repo, coduck, note, server, tab, 1500, 1200)
    marked_by_v(tab, shown[:2])
    expect_in_view(tab, shown[2])
    tab.evaluate("() => { window.columnBefore = document.getElementById('col'); }")

    server.act_ok(name, "direct", "reply", thread="conversation", body="Read on, the rest is short.")

    rp.pumped(tab, lambda: tab.evaluate("() => document.getElementById('col') !== window.columnBefore"), what="the redraw of the poll")
    expect_in_view(tab, shown[2])

    tab.keyboard.press("v")

    expect(viewed(tab, shown[2])).to_have_attribute("aria-pressed", "true")
    assert pressed(tab) == shown


def test_a_step_after_v_gives_v_the_file_it_brought_up(repo, coduck, note, server, tab):
    _, shown = short_files(repo, coduck, note, server, tab, 1500, 1200)
    marked_by_v(tab, shown)
    expect_in_view(tab, shown[2])

    tab.keyboard.press("]")

    expect(tab.locator("#navpos")).to_have_text("File 1 of 3")
    expect_in_view(tab, shown[0])

    tab.keyboard.press("v")

    expect(viewed(tab, shown[0])).to_have_attribute("aria-pressed", "false")
    assert pressed(tab) == shown[1:]


def test_a_switch_of_tab_and_a_click_in_the_tree_give_v_the_file_clicked(repo, coduck, note, server, tab):
    _, shown = short_files(repo, coduck, note, server, tab, 1400, 1600)
    marked_by_v(tab, shown)
    tab.keyboard.press("o")
    expect(rp.tab_button(tab, "overview")).to_have_class(re.compile(rp.ON))
    tab.keyboard.press("f")
    expect(rp.tab_button(tab, "files")).to_have_class(re.compile(rp.ON))

    rp.tree_file(tab, shown[0]).click()

    expect(rp.card(tab, shown[0])).not_to_have_class(CLOSED)
    expect_in_view(tab, shown[0])

    tab.keyboard.press("v")

    expect(viewed(tab, shown[0])).to_have_attribute("aria-pressed", "false")
    assert pressed(tab) == shown[1:]


def test_marks_another_tab_wrote_show_on_every_card_once_the_page_reads_them(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    rp.files_tab(tab, server, name)
    other = tab.context.new_page()
    errors: list[str] = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    rp.files_tab(other, server, name)
    calc = rp.card(tab, "calc.py")
    expect(calc).not_to_have_class(CLOSED)

    mark(other, "calc.py")
    mark(tab, "notes.txt")

    expect(rp.tree_file(tab, "calc.py")).to_have_attribute("data-viewed", "true")
    expect(rp.tree(tab).locator(cd("viewed-count"))).to_have_attribute("data-n", "2")
    expect(viewed(tab, "calc.py")).to_have_attribute("aria-pressed", "true")
    expect(calc).to_have_attribute("data-viewed", "true")
    expect(calc).not_to_have_class(CLOSED)

    viewed(tab, "calc.py").click()

    expect(viewed(tab, "calc.py")).to_have_attribute("aria-pressed", "false")
    assert list(stored(tab)) == ["notes.txt"]
    assert errors == []
