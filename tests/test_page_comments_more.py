"""The lines a comment on a passage is posted on, where a block's own words and the blocks nested in it differ: an
item whose code span crosses a line and holds a list under it, a quote whose first paragraph holds such a span, an
item whose second paragraph has a link's title on the next line, and the plainer items beside them."""

import re

import pytest
from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

ISSUE = "60-blocks-inside-blocks"
LINES = [
    "- Amber `bramble",
    "  copper` dapple.",
    "  - Elder fennel",
    "",
    "> Garnet `hollow",
    "> iris` jasmine.",
    ">",
    "> Kestrel lantern.",
    "",
    "- Meadow nutmeg.",
    "",
    "  Osprey [plover](https://example.test/notes",
    '  "Notes written below") quarry.',
    "",
    "- Raisin saddle",
    "  tundra umber.",
    "- Vesper willow.",
    "",
    "* Yarrow zircon",
    "  * Acacia bluebell",
    "    crimson dahlia.",
    "",
    "Ember `flint",
    "glacier` heron.",
]
FILE = sf.issue("Blocks inside blocks", state="todo", text="\n".join(LINES))
# Words whose block's own words hold a line break for each line ending: each word is on its own line.
BY_WORD = {
    "the child of an item whose code span crosses a line": "Elder fennel",
    "the second paragraph of a quote whose first has a code span across lines": "Kestrel lantern",
    "the first paragraph of an item whose second has a link's title on the next line": "Meadow nutmeg",
    "list items and a continuation": "Raisin saddle tundra umber Vesper willow",
    "a nested item": "Yarrow zircon Acacia bluebell crimson dahlia",
}
# Words whose block's own words hold fewer line breaks than their lines hold endings: each word is on the block's own
# lines, from its first word to its last.
BY_BLOCK = {
    "an item with a code span across lines and a nested list under it": "Amber bramble copper dapple",
    "a quote's paragraph with a code span across lines": "Garnet hollow iris jasmine",
    "an item's second paragraph with a link's title on the next line": "Osprey plover quarry",
    "a paragraph with a code span across lines": "Ember flint glacier heron",
}

# Selects the first whole word of the shown text, outside what the page drew into it, and answers the button that
# comments on the block holding it.
SELECT_WORD = r"""(word) => {
  const root = document.querySelector("[data-cd=text-body]");
  const parts = [];
  let text = "";
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (n.parentElement.closest("[data-cd=thread], [data-cd=composer], [data-cd=passage], button")) continue;
    parts.push({ node: n, from: text.length });
    text += n.nodeValue;
  }
  const found = new RegExp(`(?<![A-Za-z])${word}(?![A-Za-z])`).exec(text);
  if (!found) return null;
  const at = (offset, end) => {
    const part = parts.filter((p) => (end ? p.from < offset : p.from <= offset)).pop();
    return [part.node, offset - part.from];
  };
  const range = document.createRange();
  range.setStart(...at(found.index, false));
  range.setEnd(...at(found.index + word.length, true));
  getSelection().removeAllRanges();
  getSelection().addRange(range);
  let el = range.startContainer.parentElement;
  while (el && el !== root && !el.querySelector(":scope > [data-cd=passage-comment]")) el = el.parentElement;
  return el && el !== root ? el.querySelector(":scope > [data-cd=passage-comment]") : null;
}"""


def line_of(word: str) -> int:
    found = [n for n, line in enumerate(FILE.split("\n"), start=1) if re.search(rf"(?<![A-Za-z]){word}(?![A-Za-z])", line)]
    assert len(found) == 1, f"{word} stands on lines {found}"
    return found[0]


def lines_sent(page, words: list[str]) -> dict[str, tuple[int, int, str]]:
    """Comments on each word in turn, as a reader selects it and presses its block's button; answers the lines and
    the quote each post sent."""
    sent: list[dict] = []
    page.on("request", lambda request: sent.append(request.post_data_json) if request.method == "POST" and request.url.endswith(f"/api/issues/{ISSUE}/comments") else None)
    composer = page.locator(cd("passage")).locator(cd("composer", thread=""))
    got = {}
    for word in words:
        button = page.evaluate_handle(SELECT_WORD, word).as_element()
        assert button is not None, f"{word} is in no block with a comment button"
        button.click()
        composer.locator(cd("cmp-text")).fill(f"On {word}.")
        composer.locator(cd("cmp-submit")).click()
        expect(page.locator(cd("thread"), has_text=f"On {word}.")).to_have_count(1)
        got[word] = (sent[-1]["anchor"]["startLine"], sent[-1]["anchor"]["endLine"], sent[-1]["quote"])
    return got


@pytest.fixture
def state(isolated) -> pf.State:
    return pf.State(sf.state_path(isolated), [sf.seed(isolated, sf.PRODUCTS | {f"issues/{ISSUE}.md": FILE})])


@pytest.mark.parametrize("kind", BY_WORD)
def test_each_word_is_on_its_line(kind, server, state, tab):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(tab.locator(cd("passage-comment")).first).to_be_attached()
    words = BY_WORD[kind].split()

    got = lines_sent(tab, words)

    assert got == {word: (line_of(word), line_of(word), word) for word in words}


@pytest.mark.parametrize("kind", BY_BLOCK)
def test_each_word_is_on_the_own_lines_of_its_block(kind, server, state, tab):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(tab.locator(cd("passage-comment")).first).to_be_attached()
    words = BY_BLOCK[kind].split()
    own = (line_of(words[0]), line_of(words[-1]))
    assert own[0] < own[1]

    got = lines_sent(tab, words)

    assert got == {word: (*own, word) for word in words}
