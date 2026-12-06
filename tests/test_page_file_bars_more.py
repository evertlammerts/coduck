"""Rule 321 in the page's code: a bar is fitted again when the tree alone changes the width of the files column, and
the counts that a narrow bar sent to its next line come back beside the name once the bar is wide again."""

from playwright.sync_api import expect

import reviewpage as rp
from pagefixtures import cd

GUIDE = "docs/guide.md"
LONG = "src/coduck/page/a-module-whose-name-is-long.js"
# Waits two frames, so that a bar fitted again after a change of width is read once it settled.
FRAMES = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"
# Whether the counts of the bar stand beside the file's name, on its first line.
BESIDE = """(bar) => {
  const name = bar.querySelector("[data-cd=file-name]").getBoundingClientRect();
  const counts = bar.querySelector(".dstat").getBoundingClientRect();
  return counts.top < name.bottom - 1 && counts.left > name.right;
}"""


def opened(repo, coduck, note, server, tab, width: int) -> None:
    files = {GUIDE: rp.GUIDE, LONG: "export const long = 1;\n"}
    name, _ = rp.branch_review(repo, coduck, note, "bars-fit-again", "Fit the bars of the files again", files=files)
    tab.set_viewport_size({"width": width, "height": 900})
    rp.files_tab(tab, server, name)
    for path in files:
        expect(rp.card(tab, path).locator(cd("file-bar"))).to_be_visible()


def test_the_tree_shown_or_hidden_fits_the_bars_again(repo, coduck, note, server, tab):
    opened(repo, coduck, note, server, tab, 1280)
    guide = rp.card(tab, GUIDE).locator(cd("file-bar"))
    expect(guide).to_have_attribute("data-give", "icons")

    rp.tree(tab).locator("[data-act=toggle-tree]").click()

    expect(rp.tree(tab)).to_be_hidden()
    expect(guide).to_have_attribute("data-give", "none")

    tab.locator("[data-act=toggle-tree]:visible").click()

    expect(rp.tree(tab)).to_be_visible()
    expect(guide).to_have_attribute("data-give", "icons")


def test_counts_sent_to_the_next_line_come_back_beside_the_name(repo, coduck, note, server, tab):
    opened(repo, coduck, note, server, tab, 700)
    bar = rp.card(tab, LONG).locator(cd("file-bar"))
    expect(bar).to_have_attribute("data-give", "lines")
    tab.evaluate(FRAMES)
    assert not bar.evaluate(BESIDE)

    tab.set_viewport_size({"width": 1500, "height": 900})

    expect(bar).to_have_attribute("data-give", "none")
    tab.evaluate(FRAMES)
    assert bar.evaluate(BESIDE)
