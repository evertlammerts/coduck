"""A row of a list keeps its title, in every list of the page and at every width of the list: Issues, Home (the lists
of the other open items and the two lists of a project's card), the Reviews list, the list of projects, a board In
order and the inbox, each with its worst row and a plain one at 1400, 1100, 900, 700 and 480 px of the list's own box.
The title is one line, at least 200 px wide or whole; nothing of a row stands past the right edge of its list; a row
of one line takes at most a second line; what a narrow list cuts or leaves out stays in a tooltip; and each list says
what its rows say under 860 px. A width is set on the box of the list by a style rule, which a redraw keeps, in a
window that stays wide. Driven through the page's data-cd hooks."""

import re
from collections.abc import Mapping, Sequence

import pytest
from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import relationpage as rel
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

expect.set_options(timeout=10_000)

WIDTHS = (1400, 1100, 900, 700, 480)
# Under this width of its card a list says its rows in their short forms.
STEP = 860
WIDE = [width for width in WIDTHS if width >= STEP]
NARROW = [width for width in WIDTHS if width < STEP]
WINDOW = {"width": 1800, "height": 1000}
LEAST = 200

PRODUCT = rp.PRODUCT
PRODUCT_TITLE = "The calculator's guide"
LABELS = ["test", "ready-for-fixing", "ci", "agent", "p1"]
PRODUCTS = {f"products/{PRODUCT}.md": sf.product(PRODUCT_TITLE, origin=g.ORIGIN, labels=LABELS)}
# A project whose title is 40 letters, and a second one for a review that two projects name.
PROJECT = "1-nightly-builds-publish-from-every-branch"
PROJECT_TITLE = "Nightly builds publish from every branch"
OTHER = "2-the-guide"
# The worst row of Issues: a title of 87 letters, a product, a project, five labels and four threads that wait.
WORST = "283-nightly-builds-of-a-release-branch"
WORST_TITLE = "Nightly builds of a release branch are published from main and replace the stable build"
# A plain row: a title of 91 letters and a product.
PLAIN = "13-the-guide-names-a-function"
PLAIN_TITLE = "The guide to the relational calculator names a function that was removed three releases ago"
SHORT = "12-update-the-guide"
# A row with every part at once: a product, a project, ten labels, the first two of forty letters, two threads that
# wait and a problem, a child that no file holds.
FULL = "284-every-part-a-row-can-hold-at-once"
FULL_TITLE = "Every part a row can hold at once stands behind two labels of forty letters"
LONG_LABELS = ["a-label-of-forty-letters-for-the-builds", "another-label-of-forty-letters-for-tests", *LABELS, "docs", "page", "core"]
MISSING = "999-never-written"
# The worst row of the Reviews list: a title of 84 letters, a branch of 63 letters as its id, two projects and five
# labels.
BRANCH = "fix/nightly-builds-publish-from-the-release-branch-and-not-main"
REVIEW_TITLE = "Publish the nightly builds of a release branch from that branch, and never from main"
# The worst row of the list of projects: a title of 70 letters, five labels, three issues and one of them blocked.
BOARD = "1-nightly-builds-publish-from-main-and-a-release-branch"
BOARD_TITLE = "Nightly builds publish from main and a release branch of each platform"
QUIET = "2-the-guide"
BLOCKED, BLOCKER, THIRD = "5-sign-the-build", "6-make-the-key", "7-upload-the-build"

# What a row is measured by: its title's box, whether the title shows whole and on one line, its height, whether
# the row or its card holds more than its width, and the parts that stand past the row's right edge.
MEASURE = """(row, o) => {
  if (!row.isConnected) return null;
  const box = (el) => el.getBoundingClientRect();
  const shown = (el) => el.getClientRects().length > 0;
  const title = row.querySelector(o.title);
  const card = row.closest(o.card);
  const parts = [...row.querySelectorAll(o.parts)].filter(shown);
  const between = (from, to) => (from === to ? [to] : [from, ...between(from.parentElement, to)]);
  return {
    list: box(card).width,
    width: box(title).width,
    whole: title.scrollWidth <= title.clientWidth,
    lines: box(title).height / parseFloat(getComputedStyle(title).fontSize),
    text: title.textContent,
    tip: title.getAttribute("title"),
    height: box(row).height,
    wider: between(row, card).filter((el) => el.scrollWidth > el.clientWidth).map((el) => el.className),
    past: parts.filter((el) => box(el).right > box(row).right + 1).map((el) => el.dataset.cd || el.className),
    parts: parts.map((el) => el.dataset.cd || el.className),
  };
}"""
# Where two parts of a row stand to each other, and what a part reads as a reader sees it.
BOXES = """(row, selectors) => row.isConnected ? selectors.map((selector) => [...row.querySelectorAll(selector)].filter((el) => el.getClientRects().length > 0).map((el) => {
  const box = el.getBoundingClientRect();
  return { left: box.left, right: box.right, top: box.top, bottom: box.bottom, width: box.width, height: box.height, text: el.innerText.trim(), tip: el.getAttribute("title") || "", cut: el.scrollWidth > el.clientWidth };
})) : null"""
# How many px of each part that the selector finds do not show: cut off by a box of the row that clips, the row
# itself among them, or under the last 28 px of a line that fades at its end.
HIDDEN = """(row, selector) => row.isConnected ? [...row.querySelectorAll(selector)].filter((el) => el.getClientRects().length > 0).map((el) => {
  const box = el.getBoundingClientRect();
  let hidden = 0;
  for (let up = el.parentElement; up; up = up === row ? null : up.parentElement) {
    const style = getComputedStyle(up);
    const fades = (style.maskImage || style.webkitMaskImage || "none") !== "none";
    if (up !== row && style.overflowX === "visible" && !fades) continue;
    const around = up.getBoundingClientRect();
    hidden = Math.max(hidden, box.right - (around.right - (fades ? 28 : 0)), around.left - box.left);
  }
  return Math.max(0, Math.round(hidden));
}) : null"""
# The boxes between a part and its row that clip what they hold: none around a part that no short line may cut.
CLIPPED_BY = """(row, selector) => row.isConnected ? [...row.querySelectorAll(selector)].flatMap((el) => {
  const found = [];
  for (let up = el.parentElement; up && up !== row; up = up.parentElement) if (getComputedStyle(up).overflowX !== "visible") found.push(up.className);
  return found;
}) : null"""
# The room of a text that is cut, beside the width of its first letters with the ellipsis that follows them.
LETTERS = """(row, [selector, count]) => {
  const el = row.isConnected && row.querySelector(selector);
  if (!el) return null;
  const range = document.createRange();
  range.setStart(el.firstChild, 0);
  range.setEnd(el.firstChild, count);
  const dots = document.createElement("span");
  dots.textContent = "\u2026";
  dots.style.cssText = "position: absolute; visibility: hidden";
  el.parentElement.append(dots);
  const found = { room: el.clientWidth, letters: range.getBoundingClientRect().width + dots.getBoundingClientRect().width, cut: el.scrollWidth > el.clientWidth };
  dots.remove();
  return found;
}"""
INNER_RIGHT = "(row) => (row.isConnected ? row.getBoundingClientRect().right - parseFloat(getComputedStyle(row).paddingRight) : null)"
SIZE = """([selector, width]) => {
  let rule = document.getElementById("list-width");
  if (!rule) {
    rule = document.createElement("style");
    rule.id = "list-width";
    document.head.append(rule);
  }
  rule.textContent = `${selector} { box-sizing: border-box !important; width: ${width}px !important; min-width: 0 !important; max-width: none !important; flex: none !important; }`;
}"""


def sized(page: Page, selector: str, width: int) -> None:
    """Gives the box of a list its width, by a rule that holds through a redraw of the list."""
    page.evaluate(SIZE, [selector, width])


def read(row: Locator, script: str, arg: object = None):
    """What the script answers of the row as the page holds it: a redraw takes a row away for a moment, and the
    script answers null of a row that is no longer in the page, which is no answer yet."""
    found = None

    def holds() -> bool:
        nonlocal found
        found = row.evaluate(script, arg)
        return found is not None

    pf.until(holds, what="the row in the page")
    return found


def measured(row: Locator, card: str, title: str, parts: Sequence[str]) -> dict:
    return read(row, MEASURE, {"card": card, "title": title, "parts": ", ".join(parts)})


def boxes(row: Locator, *selectors: str) -> list[list[dict]]:
    """The boxes of the parts of a row that show, for each selector those it finds, in the order of the row."""
    return read(row, BOXES, list(selectors))


def inner_right(row: Locator) -> float:
    """Where the row's own room ends at the right, inside its padding."""
    return read(row, INNER_RIGHT)


def hidden(row: Locator, selector: str) -> list[int]:
    """How many px of each part the selector finds are cut off or fade: none of a part that shows whole."""
    return read(row, HIDDEN, selector)


def first_letters(row: Locator, selector: str, count: int) -> dict:
    """The room of a text that is cut, the width of its first count letters with an ellipsis after them, and
    whether it is cut."""
    return read(row, LETTERS, [selector, count])


def one(row: Locator, selector: str) -> dict:
    found = boxes(row, selector)[0]
    assert len(found) == 1, f"{selector} shows {len(found)} times in the row"
    return found[0]


def keeps_its_title(m: dict, width: int, most: float, what: str) -> None:
    """The rule of every row: the list has the width asked, the title is one line, at least 200 px wide or whole, a
    cut title says itself whole in its tooltip, nothing is wider than the row or its card or stands past the row's
    right edge, and the row is no higher than most."""
    assert abs(m["list"] - width) <= 1, f"the list of {what} is {m['list']} px wide, not {width}"
    assert m["lines"] < 2, f"the title of {what} takes more than one line at {width}: {m}"
    assert m["width"] >= LEAST or m["whole"], f"the title of {what} is {m['width']} px wide and cut at {width}: {m}"
    assert m["whole"] or m["tip"] == m["text"], f"the cut title of {what} does not say itself whole at {width}: {m}"
    assert m["wider"] == [], f"{what} holds more than its width at {width}: {m}"
    assert m["past"] == [], f"parts of {what} stand past its right edge at {width}: {m}"
    assert m["height"] <= most, f"{what} is {m['height']} px high at {width}, more than {most}: {m}"


def on_one_line(row: Locator, *selectors: str) -> bool:
    """The parts stand on one line: the middle of each within the height of the first."""
    found = [box for group in boxes(row, *selectors) for box in group]
    mids = [(box["top"] + box["bottom"]) / 2 for box in found]
    return max(mids) - min(mids) < found[0]["height"]


def under(row: Locator, lower: str, upper: str) -> bool:
    return one(row, lower)["top"] >= one(row, upper)["bottom"] - 1


def beside(row: Locator, right: str, left: str) -> bool:
    """The first part starts where the second ends, or further right."""
    return one(row, right)["left"] >= one(row, left)["right"] - 1


# ==== Issues


ISSUE_PARTS = [cd(hook) for hook in ("row-check", "star", "issue-state", "row-title", "num", "waiting-mark", "problems-mark", "when")]
ISSUE_HOOKS = ["row-check", "star", "issue-state", "row-title", "num", "product-pill", "project-ref", "label", "label", "waiting-mark", "when"]
ORDER = "(row, hooks) => (row.isConnected ? [...row.querySelectorAll(hooks)].filter((el) => el.getClientRects().length > 0).map((el) => [el.dataset.cd, el.getBoundingClientRect().left]) : null)"
ISSUE_FILES = PRODUCTS | {
    f"projects/{PROJECT}.md": sf.project(PROJECT_TITLE, issues=[WORST, FULL]),
    f"issues/{WORST}.md": sf.issue(WORST_TITLE, state="paused", labels=LABELS),
    f"issues/{PLAIN}.md": sf.issue(PLAIN_TITLE, state="todo"),
    f"issues/{SHORT}.md": sf.issue("Update the guide", state="todo"),
    f"issues/{FULL}.md": sf.issue(FULL_TITLE, state="in progress", labels=LONG_LABELS, children=[MISSING]),
}
MARKS = [cd("waiting-mark"), cd("problems-mark")]
# The words of the chip of a project, which a short line cuts.
PROJECT_WORDS = f"{cd('project-ref')} {cd('chip-title')}"


def waiting(coduck, note, tmp_path, name: str, count: int) -> None:
    """Starts count threads on the issue by the agent, each of which waits on the reviewer."""
    for n in range(1, count + 1):
        coduck.ok(tmp_path, "issue", "comment", name, note(f"Question {n} about the build."))


def issues_page(coduck, note, server, isolated, tab, tmp_path) -> tuple[Locator, Locator, Locator]:
    """Issues with its worst row, a plain row and a row with a short title, in a wide window; the row with every
    part at once is there too."""
    sf.seed(isolated, ISSUE_FILES)
    waiting(coduck, note, tmp_path, WORST, 4)
    waiting(coduck, note, tmp_path, FULL, 2)
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url("/issues"))
    worst, plain, short = (tab.locator(cd("issue-row", name=name)) for name in (WORST, PLAIN, SHORT))
    expect(worst.locator(cd("waiting-mark"))).to_have_attribute("data-n", "4")
    expect(tab.locator(cd("issue-row", name=FULL)).locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
    expect(plain).to_be_visible()
    return worst, plain, short


def says_every_mark(full: Locator, width: int, what: str) -> None:
    """The row with every part at once shows each of its marks whole, in words in a wide list, however long its
    labels are: a label gives way, cut with an ellipsis and whole in its tooltip, and a mark never does."""
    for mark in MARKS:
        assert hidden(full, mark) == [0], f"{mark} of {what} does not show whole at {width}"
        assert read(full, CLIPPED_BY, mark) == [], f"{mark} of {what} stands in a box that clips what a short line cannot hold"
    waits, problem = (one(full, mark) for mark in MARKS)
    assert not waits["cut"] and not problem["cut"], f"a mark of {what} is cut at {width}"
    assert waits["tip"].startswith("2 threads waiting") and problem["tip"].startswith("1 problem")
    if width < STEP:
        assert (waits["text"], problem["text"]) == ("2", "1")
        count, pill = one(full, cd("label-count")), one(full, cd("product-pill"))
        assert count["text"] == "10" and hidden(full, cd("label-count")) == [0], f"the number of the labels of {what} is clipped at {width}"
        assert 20 <= pill["width"] <= 24 and hidden(full, cd("product-pill")) == [0], f"the icon of the product of {what} is squeezed at {width}: {pill}"
        words = first_letters(full, PROJECT_WORDS, 1)
        assert hidden(full, cd("project-ref")) == [0] and words["room"] >= words["letters"], f"the project of {what} is clipped at {width}, or keeps no letter: {words}"
        return
    assert (waits["text"], problem["text"]) == ("2 threads waiting", "1 problem")
    labels = boxes(full, cd("label"))[0]
    assert len(labels) == 2 and hidden(full, cd("label")) == [0, 0], f"a label of {what} is clipped at {width}, not cut with its ellipsis"
    for label in labels:
        assert label["cut"] and label["tip"].startswith(label["text"]), f"a label of forty letters of {what} is not cut, or does not say itself whole: {label}"
        assert label["width"] <= 125, f"a label of {what} is {label['width']} px wide at {width}, more than sixteen letters"
    more = one(full, ".ck-labels > .ck-more:not(.all)")
    assert more["text"] == "+8" and hidden(full, ".ck-labels > .ck-more:not(.all)") == [0], f"how many more labels {what} has does not show at {width}"


def issue_line(row: Locator) -> dict:
    return measured(row, ".ck-lcard", cd("row-title"), ISSUE_PARTS)


@pytest.mark.parametrize("width", WIDTHS)
def test_a_row_of_issues_keeps_its_title_and_stays_inside_its_list(coduck, note, server, isolated, tab, tmp_path, width):
    worst, plain, short = issues_page(coduck, note, server, isolated, tab, tmp_path)

    sized(tab, ".ck-sec-card", width)

    full = tab.locator(cd("issue-row", name=FULL))
    for row, what in ((worst, "the worst row"), (plain, "the plain row"), (short, "the row with a short title"), (full, "the row with every part")):
        keeps_its_title(issue_line(row), width, 64, what)
    for row in (worst, plain, short, full):
        for hook in ("row-check", "star", "issue-state", "row-title", "num", "when"):
            expect(row.locator(cd(hook))).to_be_visible()
    expect(worst.locator(cd("waiting-mark"))).to_be_visible()
    says_every_mark(full, width, "the row with every part")


def test_at_1400_the_worst_row_of_issues_is_one_line_and_an_id_follows_its_title(coduck, note, server, isolated, tab, tmp_path):
    worst, plain, short = issues_page(coduck, note, server, isolated, tab, tmp_path)

    sized(tab, ".ck-sec-card", 1400)

    found = read(worst, ORDER, ", ".join(cd(hook) for hook in dict.fromkeys(ISSUE_HOOKS)))
    assert [hook for hook, _ in found] == ISSUE_HOOKS
    assert [left for _, left in found] == sorted(left for _, left in found), f"the parts of the worst row do not stand in their order: {found}"
    assert on_one_line(worst, *(cd(hook) for hook in dict.fromkeys(ISSUE_HOOKS)))
    assert issue_line(worst)["height"] <= 40
    expect(worst.locator(cd("waiting-mark"))).to_have_text("4 threads waiting")
    for row in (plain, short):
        title, number = one(row, cd("row-title")), one(row, cd("num"))
        assert not title["cut"], "the title of a row with room is cut"
        assert 0 <= number["left"] - title["right"] <= 12, f"the id stands {number['left'] - title['right']} px after its title"
        assert on_one_line(row, cd("row-title"), cd("num"), cd("product-pill"), cd("when"))


@pytest.mark.parametrize("width", [width for width in WIDE if width < 1400])
def test_in_a_wide_list_the_worst_row_of_issues_takes_a_second_line_and_says_every_part_whole(coduck, note, server, isolated, tab, tmp_path, width):
    worst, plain, _ = issues_page(coduck, note, server, isolated, tab, tmp_path)

    sized(tab, ".ck-sec-card", width)

    assert under(worst, cd("product-pill"), cd("row-title")), "the parts of the worst row do not stand under its title"
    assert on_one_line(worst, cd("row-title"), cd("row-check"), cd("star"), cd("issue-state"), cd("num"))
    assert on_one_line(worst, cd("product-pill"), cd("project-ref"), cd("label"), cd("waiting-mark"), cd("when"))
    assert one(worst, cd("product-pill"))["left"] >= one(worst, cd("row-title"))["left"] - 1, "the second line does not start under the title"
    pf.expect_attrs(worst.locator(cd("label")), "data-label", LABELS[:2])
    assert len(boxes(worst, cd("label"))[0]) == 2
    assert boxes(worst, cd("label-count"))[0] == []
    assert one(worst, cd("waiting-mark"))["text"] == "4 threads waiting"
    assert one(worst, cd("product-pill"))["text"] == PRODUCT_TITLE
    project = one(worst, f"{cd('project-ref')} {cd('chip-title')}")
    assert project["text"] == PROJECT_TITLE and PROJECT_TITLE in one(worst, cd("project-ref"))["tip"]
    assert project["cut"] == (width < 1100), f"the title of the project is {'cut' if project['cut'] else 'whole'} at {width}"
    assert abs(one(worst, cd("when"))["right"] - inner_right(worst)) <= 1, "the time does not end the second line"
    assert on_one_line(plain, cd("row-title"), cd("num"), cd("product-pill"), cd("when")), "the plain row takes a second line"
    assert issue_line(plain)["height"] <= 40


def test_on_a_line_that_is_too_short_the_project_gives_way_before_the_product(coduck, note, server, isolated, tab, tmp_path):
    worst, _, _ = issues_page(coduck, note, server, isolated, tab, tmp_path)

    # Between 1100 and 900: the line is too short for the project and still holds the product whole.
    sized(tab, ".ck-sec-card", 960)

    assert under(worst, cd("product-pill"), cd("row-title"))
    assert one(worst, f"{cd('project-ref')} {cd('chip-title')}")["cut"], "the project is whole at 960, so the row does not test the order"
    assert not one(worst, ".ck-product-t")["cut"], "the product is cut while the project can still give way"
    assert hidden(worst, cd("label")) == [0, 0] and not any(label["cut"] for label in boxes(worst, cd("label"))[0])


@pytest.mark.parametrize("width", NARROW)
def test_a_narrow_list_of_issues_says_labels_as_their_number_and_a_mark_as_a_number(coduck, note, server, isolated, tab, tmp_path, width):
    worst, plain, _ = issues_page(coduck, note, server, isolated, tab, tmp_path)

    sized(tab, ".ck-sec-card", width)

    assert under(worst, cd("product-pill"), cd("row-title"))
    assert boxes(worst, cd("label"))[0] == [], "a narrow list shows the chips of the labels"
    count = worst.locator(cd("label-count"))
    expect(count).to_be_visible()
    expect(count).to_have_attribute("data-n", "5")
    assert one(worst, cd("label-count"))["text"] == "5"
    assert all(label in (count.get_attribute("title") or "") for label in LABELS)
    mark = one(worst, cd("waiting-mark"))
    assert mark["text"] == "4"
    assert mark["tip"].startswith("4 threads waiting")
    pill = one(worst, cd("product-pill"))
    assert pill["width"] <= 24 and pill["text"] == "", f"the product beside a project is more than its icon: {pill}"
    assert PRODUCT_TITLE in pill["tip"]
    assert worst.locator(cd("product-pill")).evaluate("(el) => el.tagName === 'A' && el.getAttribute('href')"), "the icon of the product is no link"
    chip = one(worst, cd("project-ref"))
    assert PROJECT_TITLE in chip["tip"]
    assert one(plain, cd("product-pill"))["text"] == PRODUCT_TITLE, "a product with no project beside it loses its title"
    assert abs(one(worst, cd("when"))["right"] - inner_right(worst)) <= 1


def test_a_list_of_issues_says_its_rows_short_under_860_px_of_its_card_and_whole_from_there(coduck, note, server, isolated, tab, tmp_path):
    worst, _, _ = issues_page(coduck, note, server, isolated, tab, tmp_path)
    full = tab.locator(cd("issue-row", name=FULL))

    sized(tab, ".ck-sec-card", STEP)

    assert len(boxes(worst, cd("label"))[0]) == 2 and boxes(worst, cd("label-count"))[0] == []
    assert one(worst, cd("waiting-mark"))["text"] == "4 threads waiting"
    # The narrowest wide list: the project of the worst row is at its least, and the product gives way before a label.
    assert one(worst, ".ck-product-t")["cut"], "the product of the worst row is whole at 860, so the row does not test the order"
    assert not any(label["cut"] for label in boxes(worst, cd("label"))[0]), "a label of the worst row gives way before its product has"
    keeps_its_title(issue_line(full), STEP, 64, "the row with every part")
    says_every_mark(full, STEP, "the row with every part")

    sized(tab, ".ck-sec-card", STEP - 1)

    assert boxes(worst, cd("label"))[0] == [] and one(worst, cd("label-count"))["text"] == "5"
    assert one(worst, cd("waiting-mark"))["text"] == "4"
    says_every_mark(full, STEP - 1, "the row with every part")


def test_a_chip_that_gives_way_keeps_eight_letters_of_a_product_and_twelve_of_a_project(coduck, note, server, isolated, tab, tmp_path):
    issues_page(coduck, note, server, isolated, tab, tmp_path)
    full = tab.locator(cd("issue-row", name=FULL))

    sized(tab, ".ck-sec-card", STEP)

    for what, selector, count in (("product", ".ck-product-t", 8), ("project", f"{cd('project-ref')} {cd('chip-title')}", 12)):
        found = first_letters(full, selector, count)
        assert found["cut"], f"the {what} of the row with every part is whole at {STEP}, so the row does not test its least"
        assert found["room"] >= found["letters"], f"the {what} has room for {found['room']} px of its title, less than its first {count} letters take: {found}"
    assert PRODUCT_TITLE in one(full, cd("product-pill"))["tip"] and PROJECT_TITLE in one(full, cd("project-ref"))["tip"]


# The rows that leave the parts of a narrow line the least room, beside the widest words of a time: the row with every
# part; one like it in a project whose title is twelve letters, which the builder does not mark as cut; and one with
# a product alone and twelve problems, twelve children that no file holds.
TWELVE = "3-release-work"
TWELVE_TITLE = "Release work"
IN_TWELVE = "285-every-part-in-a-project-of-twelve-letters"
ALONE = "286-a-product-alone-and-twelve-problems"
NEVER = [f"{900 + n}-never-written" for n in range(12)]
TIGHT_FILES = ISSUE_FILES | {
    f"projects/{TWELVE}.md": sf.project(TWELVE_TITLE, issues=[IN_TWELVE]),
    f"issues/{IN_TWELVE}.md": sf.issue("Every part a row can hold at once stands in a project of twelve letters", state="in progress", labels=LONG_LABELS, children=[MISSING]),
    f"issues/{ALONE}.md": sf.issue("A product alone stands before ten labels, two threads that wait and twelve problems", state="in progress", labels=LONG_LABELS, children=NEVER),
}
TIGHT = ((FULL, "the row with every part"), (IN_TWELVE, "the row in a project of twelve letters"), (ALONE, "the row with a product alone"))
# The page's clock is 23 minutes ahead, so that what was written a moment ago reads "23 minutes ago": no words of a
# time are wider than two digits and "minutes ago".
LATER = "(() => { const real = Date.now; Date.now = () => real() + 23 * 60000; })();"


def tight_page(coduck, note, server, isolated, tab, tmp_path, files: Mapping[str, str] = TIGHT_FILES, named: Sequence[tuple[str, str]] = TIGHT) -> list[Locator]:
    """Issues on a page whose clock is 23 minutes ahead, with the three rows that leave their parts the least room,
    or with the files and the rows given, each row with two threads that wait."""
    tab.add_init_script(LATER)
    sf.seed(isolated, files)
    for name, _ in named:
        waiting(coduck, note, tmp_path, name, 2)
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url("/issues"))
    rows = [tab.locator(cd("issue-row", name=name)) for name, _ in named]
    for row in rows:
        expect(row.locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
        expect(row.locator(cd("when"))).to_have_text(re.compile(r"^\d\d minutes ago$"))
    return rows


@pytest.mark.parametrize("width", NARROW)
def test_beside_the_widest_time_a_narrow_row_of_issues_cuts_the_words_of_a_chip_and_nothing_else(coduck, note, server, isolated, tab, tmp_path, width):
    full, in_twelve, alone = tight_page(coduck, note, server, isolated, tab, tmp_path)

    sized(tab, ".ck-sec-card", width)

    for row, (_, what) in zip((full, in_twelve, alone), TIGHT, strict=True):
        keeps_its_title(issue_line(row), width, 64, what)
    says_every_mark(full, width, TIGHT[0][1])
    says_every_mark(in_twelve, width, TIGHT[1][1])
    assert TWELVE_TITLE in one(in_twelve, cd("project-ref"))["tip"]
    pill, count = one(alone, cd("product-pill")), one(alone, cd("label-count"))
    assert hidden(alone, cd("product-pill")) == [0] and PRODUCT_TITLE in pill["tip"], f"the product of {TIGHT[2][1]} is clipped at {width}: {pill}"
    assert count["text"] == "10" and hidden(alone, cd("label-count")) == [0], f"the number of the labels of {TIGHT[2][1]} is clipped at {width}"
    assert [one(alone, mark)["text"] for mark in MARKS] == ["2", "12"] and [hidden(alone, mark) for mark in MARKS] == [[0], [0]]
    if width == 480:
        assert one(in_twelve, PROJECT_WORDS)["cut"], "a project of twelve letters is whole at 480, so the row does not test that it gives way"
        eight = first_letters(alone, ".ck-product-t", 8)
        assert eight["room"] < eight["letters"], f"the product alone keeps eight letters at 480, so the row does not test that it gives way further: {eight}"
        one_letter = first_letters(alone, ".ck-product-t", 1)
        assert one_letter["room"] >= one_letter["letters"], f"the product alone keeps no letter at 480: {one_letter}"


def test_at_its_least_a_chip_of_a_narrow_row_keeps_its_icon_a_letter_and_the_ellipsis(coduck, note, server, isolated, tab, tmp_path):
    full, _, alone = tight_page(coduck, note, server, isolated, tab, tmp_path)

    # Narrower than the 480 px from which a row keeps its rule: the line has no room for the chips, so each stands at
    # its least, and what does not fit is clipped at the end of the box of the parts.
    sized(tab, ".ck-sec-card", 430)

    for row, selector, what in ((full, PROJECT_WORDS, "project"), (alone, ".ck-product-t", "product")):
        least, more = first_letters(row, selector, 1), first_letters(row, selector, 3)
        assert more["room"] < more["letters"], f"the {what} keeps three letters at 430, so it does not stand at its least: {more}"
        assert least["room"] >= least["letters"], f"at its least the {what} has room for {least['room']} px of its title, less than its first letter and the ellipsis take: {least}"
    pill = one(full, cd("product-pill"))
    assert 20 <= pill["width"] <= 24, f"the icon of the product is squeezed where the line is too short for the parts: {pill}"
    for row in (full, alone):
        assert [hidden(row, mark) for mark in MARKS] == [[0], [0]], "a mark is cut where the line is too short for the parts"


# Three rows whose product a narrow line has no room for, beside the widest words of a time. One has a product alone
# whose title is eight wide letters, which the builder does not mark as cut, before ten labels, two threads that wait
# and twelve problems. The second names a product that no file holds, in a project and with ten labels: a wide list
# says "no product" there, which nothing cuts. The third names that product too, in no project and with no label:
# those words are its one part.
EIGHT = "2-momentum"
EIGHT_TITLE = "Momentum"
EIGHT_ALONE = "287-a-product-of-eight-letters-alone"
NO_FILE = "9-never-made"
UNHELD = "288-a-product-that-no-file-holds"
BARE = "289-a-product-that-no-file-holds-and-no-other-part"
PRODUCT_FILES = TIGHT_FILES | {
    f"products/{EIGHT}.md": sf.product(EIGHT_TITLE),
    f"projects/{PROJECT}.md": sf.project(PROJECT_TITLE, issues=[WORST, FULL, UNHELD]),
    f"issues/{EIGHT_ALONE}.md": sf.issue("A product of eight letters stands alone before ten labels, two threads that wait and twelve problems", product=EIGHT, state="in progress", labels=LONG_LABELS, children=NEVER),
    f"issues/{UNHELD}.md": sf.issue("An issue whose product no file holds stands in a project and has ten labels", product=NO_FILE, state="in progress", labels=LONG_LABELS),
    f"issues/{BARE}.md": sf.issue("An issue whose product no file holds stands in no project and has no label", product=NO_FILE, state="in progress"),
}
# The words of a row that its product is none, and the icon of the chip of a product.
NO_PRODUCT = ".ck-line-where > .nochip"
PRODUCT_ICON = f"{cd('product-pill')} .ic"
ICON_WIDTH = "(row) => (row.isConnected ? row.querySelector('[data-cd=product-pill] .ic').getBoundingClientRect().width : null)"
# Whether the builder marked the chip of the product as cut, which it does past eight letters.
MARKED = "(row) => (row.isConnected ? row.querySelector('[data-cd=product-pill]').classList.contains('cut') : null)"
# What follows the title of a row of one line: the box of its parts, where one shows, its marks and its time.
REST = ".ck-line-rest"


@pytest.mark.parametrize("width", NARROW)
def test_beside_the_widest_time_a_short_product_that_stands_alone_gives_way_in_a_narrow_row(coduck, note, server, isolated, tab, tmp_path, width):
    what = "the row with a product of eight letters alone"
    (row,) = tight_page(coduck, note, server, isolated, tab, tmp_path, PRODUCT_FILES, [(EIGHT_ALONE, what)])

    sized(tab, ".ck-sec-card", width)

    keeps_its_title(issue_line(row), width, 64, what)
    pill, count = one(row, cd("product-pill")), one(row, cd("label-count"))
    assert count["text"] == "10" and hidden(row, cd("label-count")) == [0], f"the number of the labels of {what} is clipped at {width}"
    assert read(row, ICON_WIDTH) == 12 and hidden(row, PRODUCT_ICON) == [0], f"the icon of the product of {what} is squeezed or clipped at {width}"
    assert hidden(row, cd("product-pill")) == [0] and EIGHT_TITLE in pill["tip"], f"the product of {what} is clipped at {width}, or its name is not in its tooltip: {pill}"
    assert [one(row, mark)["text"] for mark in MARKS] == ["2", "12"] and [hidden(row, mark) for mark in MARKS] == [[0], [0]]
    if width == 480:
        assert read(row, MARKED) is False, "the builder marks a product of eight letters as cut, so the row does not test a chip that is not marked"
        assert one(row, ".ck-product-t")["cut"], "a product of eight letters alone is whole at 480, so the row does not test that it gives way"
        letter = first_letters(row, ".ck-product-t", 1)
        assert letter["room"] >= letter["letters"], f"the product of {what} keeps no letter at 480: {letter}"


def test_at_its_least_a_product_alone_that_is_not_marked_cut_is_as_wide_as_one_that_is(coduck, note, server, isolated, tab, tmp_path):
    what = "the row with a product of eight letters alone"
    marked, plain = tight_page(coduck, note, server, isolated, tab, tmp_path, PRODUCT_FILES, [TIGHT[2], (EIGHT_ALONE, what)])

    # Narrower than the 480 px from which a row keeps its rule, so that the line has no room for either chip.
    sized(tab, ".ck-sec-card", 430)

    assert read(marked, MARKED) is True and read(plain, MARKED) is False, "the two rows do not hold a chip that the builder marked as cut and one that it did not"
    for row in (marked, plain):
        more = first_letters(row, ".ck-product-t", 3)
        assert more["room"] < more["letters"], f"a product alone keeps three letters at 430, so it does not stand at its least: {more}"
    least = first_letters(marked, ".ck-product-t", 1)
    assert least["room"] >= least["letters"], f"at its least the marked product has no room for its first letter and the ellipsis: {least}"
    # The first letter of the other, M, takes half a px more with its ellipsis than this room, and is drawn whole in it.
    widths = [one(row, cd("product-pill"))["width"] for row in (marked, plain)]
    assert abs(widths[0] - widths[1]) < 0.5, f"at its least a product alone that is marked cut is {widths[0]} px wide, and one that is not {widths[1]}"
    assert read(plain, ICON_WIDTH) == 12 and hidden(plain, PRODUCT_ICON) == [0], f"the icon of the product of {what} is squeezed or clipped at its least"
    assert EIGHT_TITLE in one(plain, cd("product-pill"))["tip"]
    assert [hidden(plain, mark) for mark in MARKS] == [[0], [0]], "a mark is cut where the line is too short for the parts"


def leaves_out_no_product(row: Locator, width: int, what: str) -> None:
    """A narrow row whose product no file holds says nothing of a product, and its project shows whole in its box,
    with room for its first letter and the ellipsis and its title in its tooltip."""
    assert boxes(row, NO_PRODUCT, cd("product-pill")) == [[], []], f"{what} says something of a product at {width}"
    assert "product" not in one(row, ".ck-line-where")["text"], f"{what} says something of a product at {width}"
    words = first_letters(row, PROJECT_WORDS, 1)
    assert hidden(row, cd("project-ref")) == [0] and words["room"] >= words["letters"], f"the project of {what} is clipped at {width}, or keeps no letter: {words}"
    assert PROJECT_TITLE in one(row, cd("project-ref"))["tip"]


@pytest.mark.parametrize("width", NARROW)
def test_a_narrow_row_of_issues_says_nothing_of_a_product_that_no_file_holds(coduck, note, server, isolated, tab, tmp_path, width):
    what = "the row whose product no file holds"
    (row,) = tight_page(coduck, note, server, isolated, tab, tmp_path, PRODUCT_FILES, [(UNHELD, what)])

    sized(tab, ".ck-sec-card", STEP)

    words = one(row, NO_PRODUCT)
    assert words["text"] == "no product" and NO_FILE in words["tip"] and hidden(row, NO_PRODUCT) == [0], f"a wide list does not say that {what} has no product: {words}"

    sized(tab, ".ck-sec-card", width)

    keeps_its_title(issue_line(row), width, 64, what)
    leaves_out_no_product(row, width, what)
    assert one(row, cd("label-count"))["text"] == "10" and hidden(row, cd("label-count")) == [0], f"the number of the labels of {what} is clipped at {width}"
    assert [one(row, mark)["text"] for mark in MARKS] == ["2", "1"] and [hidden(row, mark) for mark in MARKS] == [[0], [0]]


def starts_with(row: Locator, first: str, width: int, what: str) -> None:
    """A narrow row whose parts all leave it keeps no room for them: what follows its title starts with the part
    given, a mark or the time, with no gap before it."""
    gap = one(row, first)["left"] - one(row, REST)["left"]
    assert abs(gap) <= 1, f"{first} of {what} stands {gap} px after the start of what follows its title at {width}"


@pytest.mark.parametrize("width", NARROW)
def test_a_narrow_row_of_issues_whose_one_part_is_no_product_starts_its_marks_where_parts_start(coduck, note, server, isolated, tab, tmp_path, width):
    what = "the row whose one part is a product that no file holds"
    row, other = tight_page(coduck, note, server, isolated, tab, tmp_path, PRODUCT_FILES, [(BARE, what), (UNHELD, "the row whose product no file holds")])

    sized(tab, ".ck-sec-card", STEP)

    words = one(row, NO_PRODUCT)
    assert words["text"] == "no product" and hidden(row, NO_PRODUCT) == [0], f"a wide list does not say that {what} has no product: {words}"
    assert beside(row, cd("waiting-mark"), NO_PRODUCT)

    sized(tab, ".ck-sec-card", width)

    keeps_its_title(issue_line(row), width, 64, what)
    assert boxes(row, NO_PRODUCT, cd("product-pill")) == [[], []], f"{what} says something of a product at {width}"
    starts_with(row, cd("waiting-mark"), width, what)
    assert [one(row, mark)["text"] for mark in MARKS] == ["2", "1"] and [hidden(row, mark) for mark in MARKS] == [[0], [0]]
    if width == 480:
        assert under(row, cd("waiting-mark"), cd("row-title")) and under(other, cd("project-ref"), cd("row-title")), "a row does not take its second line at 480, so the two do not start it alike"
        apart = one(row, cd("waiting-mark"))["left"] - one(other, ".ck-line-where")["left"]
        assert abs(apart) <= 1, f"the first mark of {what} stands {apart} px from where the parts of another row start"


# ==== Home


CARD = "3-the-release"
CARDED = "148-wheels-of-the-free-threaded-build"
CARDED_TITLE = "Wheels of the free threaded build fail their import test on every platform but one"
CARD_PLAIN = "149-tag-the-release"
HOME_FILES = ISSUE_FILES | {
    f"projects/{OTHER}.md": sf.project("The guide"),
    f"projects/{CARD}.md": sf.project("The release", issues=[CARDED, CARD_PLAIN]),
    f"issues/{CARDED}.md": sf.issue(CARDED_TITLE, state="in progress", labels=LABELS[:2]),
    f"issues/{CARD_PLAIN}.md": sf.issue("Tag the release", state="todo"),
}
HOME_PARTS = [cd(hook) for hook in ("star", "issue-state", "review-state", "row-title", "num", "waiting-mark", "problems-mark", "new-mark", "when")]


def home_page(repo, coduck, note, server, isolated, tab, tmp_path) -> str:
    """Home with the rows of Issues among its other open issues, the worst row of the Reviews list among its other
    open reviews, and a pinned project whose card lists an issue with two threads that wait and a plain one; answers
    the review."""
    rp.seeded(isolated, HOME_FILES)
    review, _ = rp.branch_review(repo, coduck, note, BRANCH, REVIEW_TITLE, "-i", PROJECT, "-i", OTHER, *(part for label in LABELS for part in ("-l", label)))
    waiting(coduck, note, tmp_path, WORST, 4)
    waiting(coduck, note, tmp_path, FULL, 2)
    waiting(coduck, note, tmp_path, CARDED, 2)
    server.put(f"/api/pins/{CARD}", {}).expect_ok()
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url("/"))
    return review


def others(tab: Page, kind: str) -> Locator:
    return tab.locator(cd("home-list", list="others", kind=kind))


@pytest.mark.parametrize("width", WIDTHS)
def test_a_row_of_homes_lists_keeps_its_title_and_stays_inside_its_list(repo, coduck, note, server, isolated, tab, tmp_path, width):
    review = home_page(repo, coduck, note, server, isolated, tab, tmp_path)
    worst, plain, full = (others(tab, "issue").locator(cd("issue-row", name=name)) for name in (WORST, PLAIN, FULL))
    line = others(tab, "review").locator(cd("review-line", name=review))
    expect(worst.locator(cd("waiting-mark"))).to_have_attribute("data-n", "4")
    expect(full.locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
    expect(line.locator(cd("new-mark"))).to_be_visible()

    sized(tab, ".home-segs", width)

    for row, what in ((worst, "the worst issue"), (plain, "the plain issue"), (full, "the issue with every part"), (line, "the review")):
        keeps_its_title(measured(row, ".ck-lcard", cd("row-title"), HOME_PARTS), width, 64, what)
    says_every_mark(full, width, "the issue with every part")
    assert hidden(line, cd("new-mark")) == [0], f"what is new for you in the review does not show whole at {width}"
    expect(line.locator(cd("num"))).to_have_text(BRANCH)
    expect(line.locator(cd("num"))).to_have_attribute("title", f"Its name: {review}")
    mark, words = one(worst, cd("waiting-mark")), one(line, cd("new-mark"))
    if width >= STEP:
        assert mark["text"] == "4 threads waiting"
        assert words["text"].startswith("Not reviewed yet, ")
        assert len(boxes(worst, cd("label"))[0]) == 2
    else:
        assert mark["text"] == "4" and mark["tip"].startswith("4 threads waiting")
        assert not words["text"].startswith("Not reviewed yet") and words["tip"].startswith("Not reviewed yet")
        assert boxes(worst, cd("label"))[0] == []
        expect(worst.locator(cd("label-count"))).to_have_attribute("data-n", "5")
        assert one(worst, cd("product-pill"))["width"] <= 24
        assert one(line, cd("product-pill"))["width"] <= 24


@pytest.mark.parametrize("width", NARROW)
def test_a_narrow_row_of_home_says_nothing_of_a_product_that_no_file_holds(repo, coduck, note, server, isolated, tab, tmp_path, width):
    review = home_page(repo, coduck, note, server, isolated, tab, tmp_path)
    full = others(tab, "issue").locator(cd("issue-row", name=FULL))
    line = others(tab, "review").locator(cd("review-line", name=review))
    expect(full.locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
    expect(line.locator(cd("new-mark"))).to_be_visible()
    # The file of the product goes, so that every row here names a product that no file holds.
    sf.hand_commit(sf.state_path(isolated), {f"products/{PRODUCT}.md": None})
    g.move_signal(sf.state_path(isolated))
    rows = ((full, "the issue with every part"), (line, "the review"))
    for row, _ in rows:
        expect(row.locator(NO_PRODUCT)).to_have_text("no product")

    sized(tab, ".home-segs", STEP)

    for row, what in rows:
        assert hidden(row, NO_PRODUCT) == [0], f"a wide list does not say that {what} has no product"

    sized(tab, ".home-segs", width)

    for row, what in rows:
        keeps_its_title(measured(row, ".ck-lcard", cd("row-title"), HOME_PARTS), width, 64, what)
        leaves_out_no_product(row, width, what)
    assert one(full, cd("label-count"))["text"] == "10" and hidden(full, cd("label-count")) == [0], f"the number of the labels of the issue with every part is clipped at {width}"
    assert hidden(full, cd("waiting-mark")) == [0] and hidden(line, cd("new-mark")) == [0]


@pytest.mark.parametrize("width", NARROW)
def test_a_narrow_row_of_home_whose_parts_all_leave_it_starts_with_its_mark_or_its_time(repo, coduck, note, server, isolated, tab, width):
    # Two reviews in no project, whose product no file holds: one is new for the reader, and the other waits on its
    # author, which a wide list says in words that a narrow one leaves out.
    rp.seeded(isolated, PRODUCTS)
    fresh, _ = rp.branch_review(repo, coduck, note, "guide", "Update the guide")
    quiet, _ = rp.branch_review(repo, coduck, note, "notes", "Update the notes")
    server.post_all(quiet, "comment", "Looks fine so far.").expect_ok()
    sf.hand_commit(sf.state_path(isolated), {f"products/{PRODUCT}.md": None})
    g.move_signal(sf.state_path(isolated))
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url("/"))
    new, waits = (others(tab, "review").locator(cd("review-line", name=name)) for name in (fresh, quiet))
    rows = ((new, "the review that is new for you"), (waits, "the review that waits on its author"))
    expect(new.locator(cd("new-mark"))).to_be_visible()
    expect(waits.locator(cd("waits"))).to_have_text("waits on the author")
    for row, _ in rows:
        expect(row.locator(NO_PRODUCT)).to_have_text("no product")

    sized(tab, ".home-segs", STEP)

    for row, what in rows:
        assert hidden(row, NO_PRODUCT) == [0], f"a wide list does not say that {what} has no product"
    assert hidden(waits, cd("waits")) == [0], "a wide list does not say that the review waits on its author"

    sized(tab, ".home-segs", width)

    for row, what in rows:
        keeps_its_title(measured(row, ".ck-lcard", cd("row-title"), HOME_PARTS), width, 64, what)
        assert boxes(row, NO_PRODUCT, cd("product-pill"), cd("waits")) == [[], [], []], f"{what} shows a part that a narrow list leaves out at {width}"
    starts_with(new, cd("new-mark"), width, rows[0][1])
    starts_with(waits, cd("when"), width, rows[1][1])
    assert hidden(new, cd("new-mark")) == [0]


HOME_ISSUE_HOOKS = ISSUE_HOOKS[1:]
HOME_REVIEW_HOOKS = ["star", "review-state", "row-title", "num", "product-pill", "project-ref", "new-mark", "when"]
# Whether the parts of a row stand under its title, by the width of the list: they fit beside a title of 200 px at
# 1400 and do not at 900. A review has no labels, so at 1100 its parts are a few px from fitting, and the row is
# held to whichever of the two it draws.
SECOND_LINE = {"the worst issue": {1400: False, 1100: True, 900: True}, "the review": {1400: False, 900: True}}


@pytest.mark.parametrize("width", WIDE)
def test_in_a_wide_list_of_home_a_row_is_one_line_while_its_parts_fit_and_takes_a_second_line_when_not(repo, coduck, note, server, isolated, tab, tmp_path, width):
    review = home_page(repo, coduck, note, server, isolated, tab, tmp_path)
    worst, plain = (others(tab, "issue").locator(cd("issue-row", name=name)) for name in (WORST, PLAIN))
    line = others(tab, "review").locator(cd("review-line", name=review))
    expect(worst.locator(cd("waiting-mark"))).to_have_attribute("data-n", "4")
    expect(line.locator(cd("new-mark"))).to_be_visible()

    sized(tab, ".home-segs", width)

    for row, hooks, what in ((worst, HOME_ISSUE_HOOKS, "the worst issue"), (line, HOME_REVIEW_HOOKS, "the review")):
        found = read(row, ORDER, ", ".join(cd(hook) for hook in dict.fromkeys(hooks)))
        assert [hook for hook, _ in found] == hooks, f"the parts of {what} are not those of its row at {width}"
        first, second = [cd(hook) for hook in hooks[:4]], [cd(hook) for hook in dict.fromkeys(hooks[4:])]
        assert on_one_line(row, *first) and on_one_line(row, *second)
        second_line = under(row, cd("product-pill"), cd("row-title"))
        assert second_line == SECOND_LINE[what].get(width, second_line), f"{what} is {'two lines' if second_line else 'one line'} at {width}"
        if not second_line:
            assert one(row, cd("row-title"))["width"] >= LEAST
            assert [left for _, left in found] == sorted(left for _, left in found), f"the parts of {what} do not stand in their order: {found}"
            assert on_one_line(row, *first, *second), f"{what} takes a second line at {width}"
            assert measured(row, ".ck-lcard", cd("row-title"), HOME_PARTS)["height"] <= 40
        else:
            assert one(row, cd("product-pill"))["left"] >= one(row, cd("row-title"))["left"] - 1, "the second line does not start under the title"
            assert not one(row, ".ck-product-t")["cut"], f"the product of {what} is cut at {width}"
        assert abs(one(row, cd("when"))["right"] - inner_right(row)) <= 1, f"the time does not end {what} at {width}"
    assert one(worst, cd("waiting-mark"))["text"] == "4 threads waiting"
    assert one(line, cd("new-mark"))["text"].startswith("Not reviewed yet, ")
    assert on_one_line(plain, cd("row-title"), cd("num"), cd("product-pill"), cd("when")), "the plain issue takes a second line"
    assert measured(plain, ".ck-lcard", cd("row-title"), HOME_PARTS)["height"] <= 40


@pytest.mark.parametrize("width", WIDTHS)
def test_a_row_of_a_cards_list_on_home_keeps_its_title_and_its_words(repo, coduck, note, server, isolated, tab, tmp_path, width):
    home_page(repo, coduck, note, server, isolated, tab, tmp_path)
    issues = tab.locator(cd("home-project", name=CARD)).locator(cd("home-list", list="project", kind="issue"))
    worst, plain = issues.locator(cd("issue-row", name=CARDED)), issues.locator(cd("issue-row", name=CARD_PLAIN))
    expect(worst.locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")

    sized(tab, ".home-sub", width)

    for row, what in ((worst, "the worst row of a card"), (plain, "the plain row of a card")):
        keeps_its_title(measured(row, ".home-sub", cd("row-title"), HOME_PARTS), width, 64, what)
    assert one(worst, cd("waiting-mark"))["text"] == "2 threads waiting"
    assert on_one_line(plain, cd("row-title"), cd("star"), cd("issue-state"), cd("num"), cd("when")), "a plain row of a card takes a second line"
    if width >= 700:
        assert on_one_line(worst, cd("row-title"), cd("star"), cd("issue-state"), cd("num"), cd("waiting-mark"), cd("when"))
    else:
        assert under(worst, cd("waiting-mark"), cd("row-title"))
        assert on_one_line(worst, cd("waiting-mark"), cd("when"))
        assert abs(one(worst, cd("when"))["right"] - inner_right(worst)) <= 1


# ==== the Reviews list


REVIEW_PARTS = [cd("star"), cd("review-state"), "a.r-t", cd("num"), cd("new-mark"), ".when"]
REVIEW_FILES = PRODUCTS | {f"projects/{PROJECT}.md": sf.project(PROJECT_TITLE), f"projects/{OTHER}.md": sf.project("The guide"), f"issues/{SHORT}.md": sf.issue("Update the guide", state="todo")}
LINES = (".r-top", ".r-side", ".r-meta", ".rl-part")


def reviews_page(repo, coduck, note, server, isolated, tab) -> tuple[Locator, Locator]:
    """The Reviews list with its worst row, which an issue names too and which has an open thread, and a plain
    one."""
    rp.seeded(isolated, REVIEW_FILES)
    review, worktree = rp.branch_review(repo, coduck, note, BRANCH, REVIEW_TITLE, "-i", PROJECT, "-i", OTHER, "-c", SHORT, *(part for label in LABELS for part in ("-l", label)))
    coduck.ok(worktree, "review", "comment", f"{BRANCH}.txt:1", note("A question about the build."))
    plain, _ = rp.branch_review(repo, coduck, note, "guide", "Update the guide")
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url("/reviews"))
    rows = rp.row(tab, review), rp.row(tab, plain)
    for row in rows:
        expect(row.locator(cd("new-mark"))).to_be_visible()
    return rows


@pytest.mark.parametrize("width", WIDTHS)
def test_a_row_of_the_reviews_list_keeps_its_title_and_no_line_of_a_narrow_one_breaks(repo, coduck, note, server, isolated, tab, width):
    worst, plain = reviews_page(repo, coduck, note, server, isolated, tab)

    sized(tab, ".ck-sec-card", width)

    for row, what in ((worst, "the worst row"), (plain, "the plain row")):
        keeps_its_title(measured(row, ".ck-lcard", "a.r-t", REVIEW_PARTS), width, 400, what)
        on_title_line = beside(row, cd("new-mark"), "a.r-t")
        assert on_title_line == (width >= STEP), f"what is new for you stands {'beside' if on_title_line else 'under'} the title of {what} at {width}"
    expect(worst.locator(cd("branch"))).to_have_attribute("title", BRANCH)
    expect(worst.locator(".chip-th")).to_have_text("1 open thread")
    if width >= STEP:
        assert not one(worst, cd("branch"))["cut"], "the branch is cut in a wide list"
        return
    count, branch = one(worst, ".chip-th"), one(worst, cd("branch"))
    assert count["left"] <= min(one(worst, f".r-meta {selector}")["left"] for selector in (cd("product-pill"), cd("author"), cd("branch"))), "the open threads do not stand first on their line"
    assert hidden(worst, ".chip-th") == [0]
    assert branch["cut"] and branch["text"] == BRANCH, f"the branch is not cut at {width}: {branch}"
    for row, what in ((worst, "the worst row"), (plain, "the plain row")):
        assert under(row, cd("new-mark"), "a.r-t")
        assert on_one_line(row, cd("new-mark"), ".when")
        for line, found in zip(LINES, boxes(row, *LINES), strict=True):
            assert all(box["height"] <= 26 for box in found), f"the line {line} of {what} is more than one line at {width}: {found}"
    assert not one(plain, "a.r-t")["cut"], "the title of the plain row is cut"
    assert measured(worst, ".ck-lcard", "a.r-t", REVIEW_PARTS)["height"] <= 125, "the four lines of the worst row take more than four lines"


def test_the_reviews_list_takes_its_narrow_form_under_860_px_of_its_card(repo, coduck, note, server, isolated, tab):
    worst, _ = reviews_page(repo, coduck, note, server, isolated, tab)

    sized(tab, ".ck-sec-card", STEP)

    assert beside(worst, cd("new-mark"), "a.r-t") and not one(worst, cd("branch"))["cut"]

    sized(tab, ".ck-sec-card", STEP - 1)

    assert under(worst, cd("new-mark"), "a.r-t") and one(worst, cd("branch"))["cut"]


@pytest.mark.parametrize(("address", "card", "hook", "title"), [("/reviews", ".ck-sec-card", "row", "a.r-t"), ("/", ".home-segs", "review-line", cd("row-title")), ("/", ".home-sub", "review-line", cd("row-title"))])
def test_a_review_behind_its_recorded_head_keeps_its_title_in_a_narrow_list(repo, coduck, note, server, isolated, tab, address, card, hook, title):
    in_card = card == ".home-sub"
    review = rel.arranged("behind", repo, coduck, note, server, isolated).name
    if in_card:
        sf.hand_commit(sf.state_path(isolated), {f"projects/{CARD}.md": sf.project("The release", reviews=[review])})
        g.move_signal(sf.state_path(isolated))
        server.put(f"/api/pins/{CARD}", {}).expect_ok()
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url(address))
    row = (tab.locator(cd("home-project", name=CARD)) if in_card else tab).locator(cd(hook, name=review))
    expect(row.locator(cd("relation-mark"))).to_have_text("behind the recorded head")
    # A card's lists have no step: their rows cut the words at every width.
    assert one(row, cd("relation-mark"))["cut"] == in_card, "the words of the relation are cut in a wide list"

    sized(tab, card, 480)

    keeps_its_title(measured(row, card if in_card else ".ck-lcard", title, [cd("star"), cd("review-state"), title, cd("num")]), 480, 400, "the row of a review behind its recorded head")
    words = one(row, cd("relation-mark"))
    assert words["cut"] and words["tip"] == "Behind the recorded head", f"the words of the relation do not give way to the title: {words}"
    assert one(row, title)["cut"], "the title of the review is too short to be cut"


# ==== the list of projects


PROJECT_PARTS = [cd(hook) for hook in ("row-title", "num", "project-state", "pin", "blocked-link", "when")]
# A closed project, whose row holds Closed too, with an id of three digits, and a file with no header, which
# CoDuck cannot read: its row shows its name as its title, 66 letters.
CLOSED = "148-nightly-builds-published-from-a-release-branch"
UNREAD = "9-nightly-builds-publish-from-main-and-a-release-branch-of-each-one"
PROJECT_FILES = PRODUCTS | {
    f"projects/{BOARD}.md": sf.project(BOARD_TITLE, labels=LABELS, issues=[BLOCKED, BLOCKER, THIRD]),
    f"projects/{QUIET}.md": sf.project("The guide", issues=[SHORT]),
    f"projects/{CLOSED}.md": sf.project(BOARD_TITLE, state="closed", labels=LABELS),
    f"projects/{UNREAD}.md": "Nightly builds, in a file that opens with no header.\n",
    f"issues/{BLOCKED}.md": sf.issue("Sign the build", state="todo", blocked_by=[BLOCKER]),
    f"issues/{BLOCKER}.md": sf.issue("Make the key", state="in progress"),
    f"issues/{THIRD}.md": sf.issue("Upload the build", state="paused"),
    f"issues/{SHORT}.md": sf.issue("Update the guide", state="in progress"),
}


def projects_page(server, isolated, tab) -> tuple[Locator, Locator]:
    sf.seed(isolated, PROJECT_FILES, author=pf.AGENT)
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url("/projects"))
    worst, plain = (tab.locator(cd("project-row", name=name)) for name in (BOARD, QUIET))
    expect(worst.locator(cd("blocked-link"))).to_have_attribute("data-n", "1")
    expect(plain).to_be_visible()
    return worst, plain


@pytest.mark.parametrize("width", WIDTHS)
def test_a_row_of_the_list_of_projects_keeps_its_title_and_stays_inside_its_list(server, isolated, tab, width):
    worst, plain = projects_page(server, isolated, tab)

    sized(tab, ".projects-list", width)

    for row, what in ((worst, "the worst row"), (plain, "the plain row")):
        keeps_its_title(measured(row, ".ck-lcard", cd("row-title"), PROJECT_PARTS), width, 74, what)
        bar = one(row, cd("progress"))
        assert bar["right"] <= one(row, cd("when"))["right"] + 1
    bar = one(worst, cd("progress"))
    if width >= STEP:
        assert 120 <= bar["width"] <= 320, f"the bar is {bar['width']} px wide at {width}"
        assert one(worst, cd("progress-counts"))["text"].startswith("3 issues:")
        assert one(plain, cd("none-blocked"))["text"] == "none blocked"
        assert pf.AGENT in one(worst, cd("when"))["text"]
    if width == 900:
        assert one(worst, cd("row-title"))["width"] >= 250
    if width < STEP:
        assert 48 <= bar["width"] <= 96, f"the bar is {bar['width']} px wide at {width}"
        assert boxes(worst, cd("progress-counts"), cd("none-blocked")) == [[], []]
        assert boxes(plain, cd("progress-counts"), cd("none-blocked")) == [[], []]
        assert "3 open" in bar["tip"] and "0 complete" in bar["tip"], f"the bar does not say its counts: {bar['tip']}"
        for row in (worst, plain):
            assert on_one_line(row, cd("row-title"), cd("num"), cd("pin"), cd("when")), "the time is not on the title's line"
            assert under(row, cd("progress"), cd("row-title"))
            when = one(row, cd("when"))
            assert pf.AGENT not in when["text"] and f"by {pf.AGENT}" in when["tip"], f"who was active last is not in the tooltip of the time: {when}"
        assert under(worst, cd("blocked-link"), cd("row-title"))
        assert on_one_line(worst, cd("product-pill"), cd("progress"), cd("blocked-link"))


def test_the_list_of_projects_takes_its_narrow_form_under_860_px_of_its_card(server, isolated, tab):
    worst, _ = projects_page(server, isolated, tab)

    sized(tab, ".projects-list", STEP)

    assert len(boxes(worst, cd("progress-counts"))[0]) == 1 and not under(worst, cd("progress"), cd("row-title"))

    sized(tab, ".projects-list", STEP - 1)

    assert boxes(worst, cd("progress-counts"))[0] == [] and under(worst, cd("progress"), cd("row-title"))


@pytest.mark.parametrize("width", [*WIDTHS, STEP])
def test_a_closed_project_keeps_its_title_beside_its_state_and_an_id_of_three_digits(server, isolated, tab, width):
    sf.seed(isolated, PROJECT_FILES, author=pf.AGENT)
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url("/projects?state=closed"))
    row = tab.locator(cd("project-row", name=CLOSED))
    expect(row.locator(cd("project-state"))).to_have_text("Closed")

    sized(tab, ".projects-list", width)

    keeps_its_title(measured(row, ".ck-lcard", cd("row-title"), PROJECT_PARTS), width, 74, "the row of a closed project")
    assert one(row, cd("num"))["text"] == "148"
    assert on_one_line(row, cd("row-title"), cd("num"), cd("project-state"), cd("pin"))


@pytest.mark.parametrize("width", WIDTHS)
def test_the_row_of_a_project_coduck_cannot_read_keeps_its_title_and_says_its_problem(server, isolated, tab, width):
    projects_page(server, isolated, tab)
    row = tab.locator(cd("project-row", name=UNREAD))
    expect(row.locator(cd("project-state"))).to_have_text("cannot be read")

    sized(tab, ".projects-list", width)

    keeps_its_title(measured(row, ".ck-lcard", cd("row-title"), [cd("row-title"), cd("num"), cd("project-state")]), width, 74, "the row of a file CoDuck cannot read")
    assert one(row, cd("row-title"))["text"] == UNREAD
    assert on_one_line(row, cd("row-title"), cd("num"), cd("project-state"))
    assert hidden(row, cd("project-state")) == [0], "the state of the file does not show whole"
    assert one(row, ".ck-id")["tip"] == f"projects/{UNREAD}.md", "the path of the file is not whole in its tooltip"
    problem = one(row, ".ck-mark")
    assert under(row, ".ck-mark", cd("row-title")) and problem["height"] <= 26, f"the problem of the file is not one line under its title: {problem}"
    assert "header" in problem["text"] and problem["text"] in problem["tip"]
    words = boxes(row, ".projects-span")[0]
    if width >= STEP:
        assert len(words) == 1 and words[0]["text"].startswith("CoDuck cannot read this file")
    else:
        assert words == [] and "CoDuck cannot read this file" in problem["tip"], "what a narrow row leaves out is not in the tooltip of its problem"


# ==== a board In order


BOARD_PARTS = [cd(hook) for hook in ("row-check", "board-fold", "issue-state", "row-title", "num", "accept", "board-grip", "waiting-mark")]
BOARD_MARKS = [cd(hook) for hook in ("blocked-mark", "children-mark", "problems-mark", "threads-mark")]
# Three proposed issues one under another, the deepest with an id of three digits, and one at the top of the board.
CHILD, GRAND, GREAT = "50-type-hints-of-the-calculator", "51-the-return-of-a-function", "152-the-argument-of-a-function"
TOP = "160-wheels-of-the-free-threaded-build"
BOARD_FILES = PRODUCTS | {
    f"projects/{BOARD}.md": sf.project(BOARD_TITLE, issues=[WORST, SHORT, BLOCKER, FULL, TOP]),
    f"issues/{WORST}.md": sf.issue(WORST_TITLE, state="paused", labels=LABELS[:4], blocked_by=[BLOCKER]),
    f"issues/{SHORT}.md": sf.issue("Update the guide", state="todo", labels=["ci"]),
    f"issues/{BLOCKER}.md": sf.issue("Make the key", state="in progress"),
    f"issues/{FULL}.md": sf.issue(FULL_TITLE, state="todo", labels=LONG_LABELS, blocked_by=[BLOCKER], children=[CHILD, MISSING]),
    f"issues/{CHILD}.md": sf.issue("Type hints of the relational calculator disagree with what its functions return", state="proposed", children=[GRAND]),
    f"issues/{GRAND}.md": sf.issue("The return of a function of the relational calculator is typed as its argument", state="proposed", children=[GREAT]),
    f"issues/{GREAT}.md": sf.issue("The argument of a function of the relational calculator is typed as its return", state="proposed"),
    f"issues/{TOP}.md": sf.issue("Wheels of the free threaded build fail their import test on every platform but one", state="proposed"),
}
PROPOSED = ((TOP, 0), (CHILD, 1), (GRAND, 2), (GREAT, 3))


def board_page(coduck, note, server, isolated, tab, tmp_path) -> tuple[Locator, Locator]:
    """A board In order with its worst row, blocked by one issue, with four labels and two threads that wait, and a
    plain row with one label; the row with every part at once and the proposed issues are there too."""
    sf.seed(isolated, BOARD_FILES)
    waiting(coduck, note, tmp_path, WORST, 2)
    waiting(coduck, note, tmp_path, FULL, 2)
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url(f"/projects/{BOARD}"))
    worst, plain = (tab.locator(cd("board-row", name=name)) for name in (WORST, SHORT))
    expect(worst.locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
    expect(tab.locator(cd("board-row", name=FULL)).locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
    expect(worst.locator(cd("blocked-mark"))).to_be_visible()
    return worst, plain


def indent(row: Locator) -> float:
    """How far the row of an issue stands in from the left edge of its place in the list."""
    return row.evaluate("(node) => node.querySelector('.ck-row').getBoundingClientRect().left - node.getBoundingClientRect().left")


@pytest.mark.parametrize("width", WIDTHS)
def test_a_row_of_a_board_in_order_keeps_its_title_on_one_line_and_its_marks_first(coduck, note, server, isolated, tab, tmp_path, width):
    worst, plain = board_page(coduck, note, server, isolated, tab, tmp_path)
    full = tab.locator(cd("board-row", name=FULL))

    sized(tab, ".board-list", width)

    for row, what in ((worst, "the worst row"), (plain, "the plain row"), (full, "the row with every part")):
        keeps_its_title(measured(row, ".ck-lcard", cd("row-title"), BOARD_PARTS), width, 66, what)
    assert one(plain, cd("label"))["text"] == "ci"
    for row, what in ((worst, "the worst row"), (full, "the row with every part")):
        assert under(row, cd("waiting-mark"), cd("row-title"))
        assert on_one_line(row, cd("waiting-mark"), cd("blocked-mark"))
        mark, labels = one(row, cd("waiting-mark")), boxes(row, cd("label"))[0]
        marks = [box for found in boxes(row, *BOARD_MARKS) for box in found]
        assert mark["text"] == "2 waiting for you" and hidden(row, cd("waiting-mark")) == [0], f"the threads that wait on {what} do not show whole at {width}"
        assert all(mark["right"] <= other["left"] for other in marks), f"the threads that wait do not stand first on {what} at {width}"
        assert labels and all(other["right"] <= label["left"] for other in [mark, *marks] for label in labels), f"the marks of {what} do not stand before its labels at {width}"


@pytest.mark.parametrize("width", WIDTHS)
def test_a_proposed_row_of_a_board_keeps_its_title_at_every_depth_with_accept_in_its_words(coduck, note, server, isolated, tab, tmp_path, width):
    board_page(coduck, note, server, isolated, tab, tmp_path)
    rows = [(tab.locator(cd("board-row", name=name)), depth) for name, depth in PROPOSED]

    sized(tab, ".board-list", width)

    for row, depth in rows:
        what = f"a proposed row {depth} deep"
        keeps_its_title(measured(row, ".ck-lcard", cd("row-title"), BOARD_PARTS), width, 66, what)
        accept = one(row, cd("accept"))
        assert accept["text"] == "Accept" and hidden(row, cd("accept")) == [0], f"Accept of {what} does not show whole at {width}"
        assert on_one_line(row, cd("row-title"), cd("num"), cd("issue-state"), cd("board-grip"))
        if width >= STEP:
            assert on_one_line(row, cd("row-title"), cd("accept")), f"Accept of {what} left the line of its title at {width}"
            assert indent(row) == 24 * depth
        else:
            assert under(row, cd("accept"), cd("row-title")), f"Accept of {what} takes room from its title at {width}"
            assert indent(row) == min(10 * depth, 20), f"{what} stands {indent(row)} px in at {width}"
        row.locator(cd("accept")).click(trial=True)


def test_a_board_takes_its_narrow_form_under_860_px_of_its_card(coduck, note, server, isolated, tab, tmp_path):
    board_page(coduck, note, server, isolated, tab, tmp_path)
    top, child = (tab.locator(cd("board-row", name=name)) for name in (TOP, CHILD))

    sized(tab, ".board-list", STEP)

    assert on_one_line(top, cd("row-title"), cd("accept")) and indent(child) == 24

    sized(tab, ".board-list", STEP - 1)

    assert under(top, cd("accept"), cd("row-title")) and indent(child) == 10


# ==== the inbox


INBOX_PARTS = [cd("row-check"), ".inbox-t", cd("num"), cd("time"), cd("waiting-mark")]
REPORT = "301-a-report-on-the-nightly-build"
REPORT_TITLE = "A report that the nightly build of the release branch replaced the stable build of last week"
INBOX_FILES = PRODUCTS | {
    f"projects/{PROJECT}.md": sf.project(PROJECT_TITLE, issues=[REPORT, FULL]),
    f"issues/{REPORT}.md": sf.issue(REPORT_TITLE, labels=LABELS),
    f"issues/{SHORT}.md": sf.issue("Update the guide"),
}
# Who reported the row with every part at once: a name of 45 letters.
LONG_AUTHOR = "an-author-whose-name-is-long-enough-to-matter"


def inbox_page(coduck, note, server, isolated, tab, tmp_path) -> tuple[Locator, Locator]:
    """The inbox with its worst row, a report by an agent that a project names, with five labels and two threads
    that wait, and a plain row; the row with every part at once, reported under a long name, is there too."""
    sf.seed(isolated, INBOX_FILES, author=pf.AGENT)
    sf.hand_commit(sf.state_path(isolated), {f"issues/{FULL}.md": sf.issue(FULL_TITLE, labels=LONG_LABELS, children=[MISSING])}, author=LONG_AUTHOR)
    g.move_signal(sf.state_path(isolated))
    waiting(coduck, note, tmp_path, REPORT, 2)
    waiting(coduck, note, tmp_path, FULL, 2)
    tab.set_viewport_size(WINDOW)
    tab.goto(server.url("/inbox"))
    worst, plain = (tab.locator(cd("inbox-row", name=name)) for name in (REPORT, SHORT))
    expect(worst.locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
    expect(tab.locator(cd("inbox-row", name=FULL)).locator(cd("waiting-mark"))).to_have_attribute("data-n", "2")
    expect(plain).to_be_visible()
    return worst, plain


@pytest.mark.parametrize("width", WIDTHS)
def test_a_row_of_the_inbox_keeps_its_title_and_its_marks_before_its_labels(coduck, note, server, isolated, tab, tmp_path, width):
    worst, plain = inbox_page(coduck, note, server, isolated, tab, tmp_path)

    sized(tab, ".inbox-list", width)

    for row, what in ((worst, "the worst row"), (plain, "the plain row")):
        keeps_its_title(measured(row, ".inbox-list", ".inbox-t", INBOX_PARTS), width, 60, what)
    mark, labels = one(worst, cd("waiting-mark")), boxes(worst, cd("label"))[0]
    assert mark["text"] == "2 waiting for you"
    assert labels and all(mark["right"] <= label["left"] for label in labels), f"the threads that wait do not stand before the labels at {width}"
    author = one(worst, cd("person"))
    assert pf.AGENT in author["text"] and author["right"] <= mark["left"], "the author does not stand first"
    assert on_one_line(worst, cd("person"), cd("waiting-mark"), cd("threads-mark"), cd("project-ref"))
    assert PROJECT_TITLE in one(worst, cd("project-ref"))["tip"]
    assert not one(worst, f"{cd('person')} b")["cut"], "a name of twelve letters is cut"
    if width == 480:
        chip = first_letters(worst, f"{cd('project-ref')} {cd('chip-title')}", 12)
        assert chip["cut"] and chip["room"] >= chip["letters"], f"the project of the worst row does not give way down to twelve letters: {chip}"


@pytest.mark.parametrize("width", WIDTHS)
def test_a_long_name_in_the_inbox_is_cut_and_every_mark_after_it_shows_whole(coduck, note, server, isolated, tab, tmp_path, width):
    inbox_page(coduck, note, server, isolated, tab, tmp_path)
    full = tab.locator(cd("inbox-row", name=FULL))

    sized(tab, ".inbox-list", width)

    keeps_its_title(measured(full, ".inbox-list", ".inbox-t", INBOX_PARTS), width, 60, "the row with every part")
    author, name = one(full, cd("person")), one(full, f"{cd('person')} b")
    assert name["cut"] and name["text"] == LONG_AUTHOR and LONG_AUTHOR in author["tip"], f"the name is not cut, or not whole in its tooltip: {author}"
    assert name["width"] <= 130, f"the name takes {name['width']} px, more than sixteen letters"
    mark = one(full, cd("waiting-mark"))
    assert author["right"] <= mark["left"], "the author does not stand first"
    # In a list of 480 px the last of three marks, the open threads, fades at the end of the line.
    for selector in (cd("waiting-mark"), ".ck-mark.bad", *([cd("threads-mark")] if width > 480 else [])):
        assert hidden(full, selector) == [0], f"{selector} does not show whole behind a long name at {width}"
    labels = boxes(full, cd("label"))[0]
    assert all(mark["right"] <= label["left"] for label in labels)
