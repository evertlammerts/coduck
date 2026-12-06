"""Rule 321: a file's bar gives way as its room runs out, in three steps that add up, each taken only when the one
before is not enough: its folder is cut, then Edit and Comment on the file show their icon alone, then the controls go
to a line of their own; the bar says the step in data-give. The file's own name is never cut and nothing of a bar runs
past its card, at any width from 700 to 1500, with the tree shown or hidden. Sizes are pinned only where the room is
wide; elsewhere widths are compared with each other, so that other fonts move the widths and not the result. Driven
through the data-cd hooks."""

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import reviewpage as rp
from pagefixtures import cd

GUIDE = "docs/guide.md"
LONG = "src/coduck/page/a-module-whose-name-is-long.js"
CALC = "calc.py"
PATHS = (GUIDE, LONG, CALC)
HEIGHT = 900
CONTROLS = "[data-cd=view], [data-cd=layout], [data-cd=extent], [data-cd=edit-file], [data-cd=file-comment], [data-cd=file-viewed]"
SIDEWAYS = "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"
# Waits until what the bars say and how tall they are holds over two frames running, so that a bar fitted again after
# a change of width is read once it settled.
SETTLED = """async () => {
  const frames = () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  const read = () => JSON.stringify([...document.querySelectorAll("[data-cd=file-bar]")].map((bar) => [bar.dataset.give, bar.getBoundingClientRect().height]));
  let last = null;
  for (let i = 0; i < 40; i += 1) {
    await frames();
    const now = read();
    if (now === last) return;
    last = now;
  }
}"""
# What a card's bar shows: the step it says it took, whether its folder is cut and the title over the folder, whether
# its name is whole, everything of it that ends right of the card, where its controls stand against its name, and the
# widths of Comment on the file and of Viewed.
BAR = """(card) => {
  const bar = card.querySelector("[data-cd=file-bar]");
  const edge = card.getBoundingClientRect().right;
  const name = bar.querySelector("[data-cd=file-name]");
  const folder = bar.querySelector("[data-cd=file-folder]");
  const at = name.getBoundingClientRect();
  let whole = name.scrollWidth <= name.clientWidth && at.left >= card.getBoundingClientRect().left - 0.5 && at.right <= edge + 0.5;
  for (let up = name.parentElement; up && up !== card; up = up.parentElement) {
    const box = up.getBoundingClientRect();
    const style = getComputedStyle(up);
    if (style.display !== "contents" && style.overflowX !== "visible" && (at.left < box.left - 0.5 || at.right > box.right + 0.5)) whole = false;
  }
  const past = [bar, ...bar.querySelectorAll("*")]
    .filter((el) => { const box = el.getBoundingClientRect(); return (box.width > 0 || box.height > 0) && box.right > edge + 0.5; })
    .map((el) => `${el.tagName.toLowerCase()}.${el.getAttribute("class") || ""}[${el.dataset.cd || ""}] ${(el.textContent || "").trim().slice(0, 30)}`);
  const tops = [...bar.querySelectorAll("CONTROLS")].filter((el) => el.getClientRects().length > 0).map((el) => el.getBoundingClientRect().top);
  const width = (hook) => { const el = bar.querySelector(`[data-cd=${hook}]`); return el ? el.getBoundingClientRect().width : null; };
  const viewed = bar.querySelector("[data-cd=file-viewed]");
  return {
    give: bar.dataset.give || null,
    cut: folder && folder.textContent ? folder.scrollWidth > folder.clientWidth : null,
    folderTitle: folder && folder.closest("[title]") ? folder.closest("[title]").getAttribute("title") : null,
    shownPath: (folder ? folder.textContent : "") + name.textContent,
    whole,
    past,
    below: tops.length > 0 && tops.every((top) => top >= at.bottom - 1),
    beside: tops.length > 0 && tops.every((top) => top < at.bottom - 1),
    comment: width("file-comment"),
    viewed: width("file-viewed"),
    viewedWords: viewed ? viewed.innerText : null,
  };
}""".replace("CONTROLS", CONTROLS)


def bars_review(repo, coduck, note) -> str:
    """Opens a review of a branch that adds a Markdown file and a module with a long name in a deep folder and changes
    calc.py, and answers its name."""
    files = {GUIDE: rp.GUIDE, LONG: "export const long = 1;\n", CALC: g.CALC_ON_BRANCH}
    name, _ = rp.branch_review(repo, coduck, note, "bars-give-way", "Give the bars of the files room", files=files)
    return name


def show_tree(page, shown: bool) -> None:
    """Shows or hides the file tree by its button, wherever the page draws the button for the state the tree is in."""
    tree = rp.tree(page)
    if tree.is_visible() != shown:
        page.locator("[data-act=toggle-tree]:visible").click()
    if shown:
        expect(tree).to_be_visible()
    else:
        expect(tree).to_be_hidden()


def at_width(page, width: int) -> dict[str, dict]:
    """Makes the window width wide, waits until the bars settle, and answers what each bar shows, by path."""
    page.set_viewport_size({"width": width, "height": HEIGHT})
    page.evaluate(SETTLED)
    return {path: rp.card(page, path).evaluate(BAR) for path in PATHS}


def files_changed(page, server, name: str) -> None:
    rp.files_tab(page, server, name)
    for path in PATHS:
        expect(rp.card(page, path).locator(cd("file-bar"))).to_be_visible()


def widest(walked: dict[int, dict], holds) -> int | None:
    """The widest width at which the bar's state holds, None where it holds at none."""
    return max((width for width, bar in walked.items() if holds(bar)), default=None)


def test_a_files_name_stays_whole_and_nothing_runs_past_its_card_at_any_width(repo, coduck, note, server, tab):
    name = bars_review(repo, coduck, note)
    files_changed(tab, server, name)

    for shown in (True, False):
        show_tree(tab, shown)
        for width in (1500, 1280, 1100, 900, 700):
            where = f"at {width} with the tree {'shown' if shown else 'hidden'}"
            for path, bar in at_width(tab, width).items():
                assert bar["whole"], f"the name of {path} is cut {where}"
                assert bar["past"] == [], f"the bar of {path} runs past its card {where}"
            assert not tab.evaluate(SIDEWAYS), f"the page scrolls sideways {where}"


def test_a_wide_bar_shows_the_whole_path_and_every_word(repo, coduck, note, server, tab):
    name = bars_review(repo, coduck, note)
    files_changed(tab, server, name)
    show_tree(tab, False)

    shown = at_width(tab, 1500)

    for path, bar in shown.items():
        assert (bar["give"], bar["cut"] is not True, bar["shownPath"]) == ("none", True, path), path
        card = rp.card(tab, path)
        expect(card.locator(cd("file-comment"))).to_contain_text("Comment on the file", use_inner_text=True)
        if path == GUIDE:
            expect(card.locator(cd("edit-file"))).to_contain_text("Edit", use_inner_text=True)


@pytest.mark.timeout(120)
def test_a_bar_gives_way_folder_first_then_words_then_a_second_line(repo, coduck, note, server, tab):
    name = bars_review(repo, coduck, note)
    files_changed(tab, server, name)
    show_tree(tab, False)
    wide = at_width(tab, 1500)
    show_tree(tab, True)

    walked: dict[str, dict[int, dict]] = {path: {} for path in PATHS}
    for width in range(1500, 699, -20):
        for path, bar in at_width(tab, width).items():
            walked[path][width] = bar
            where = f"{path} at {width}"
            assert bar["give"] in ("none", "icons", "lines"), where
            assert (bar["below"] if bar["give"] == "lines" else bar["beside"]), f"the controls of {where} stand where data-give {bar['give']} does not put them"
            if bar["give"] != "none":
                assert bar["comment"] < 0.5 * wide[path]["comment"], f"Comment on the file of {where} keeps its words"
            if bar["cut"]:
                assert bar["folderTitle"] == path, where
            if bar["viewed"] is not None:
                assert (bar["viewedWords"], bar["viewed"]) == ("Viewed", pytest.approx(wide[path]["viewed"], abs=1)), f"Viewed of {where} gives way"
        if width == 1100:
            guide = rp.card(tab, GUIDE)
            assert walked[GUIDE][1100]["give"] == "lines"
            expect(guide.locator(cd("edit-file"))).to_have_accessible_name("Edit")
            expect(guide.locator(cd("file-comment"))).to_have_accessible_name("Comment on the file")

    for path, bars in walked.items():
        icons = widest(bars, lambda bar: bar["give"] in ("icons", "lines"))
        lines = widest(bars, lambda bar: bar["give"] == "lines")
        cut = widest(bars, lambda bar: bar["cut"] is True)
        if any(bar["cut"] is not None for bar in bars.values()) and icons is not None:
            assert cut is not None and icons <= cut, f"{path} shows icons alone at {icons} while its folder is cut only from {cut}"
        if lines is not None:
            assert icons is not None and lines <= icons, f"{path} takes two lines at {lines} while it shows icons only from {icons}"
