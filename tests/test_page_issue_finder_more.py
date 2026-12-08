"""The finder of issues of rules 491 to 500 where the oracle leaves its code uncovered: a # that Escape closed stays
closed to typing on there, text the page puts into a box moves the finder with its # or, in another box, leaves it
alone, a redraw that draws the box anew keeps it open on the new box where that one has the focus, and a box that can
no longer be written closes it. Also a long query that a full stop ends, answered at once; a query that wraps, with the
finder under the caret's line; and an Escape that an input method composes, which is the input method's."""

import re
import time

import pytest
from playwright.sync_api import expect

import pagefixtures as pf
from pagefixtures import cd

ISSUE = "14-keep-the-pins-in-a-file"
LOCK = "16-a-lock-for-the-pins-file"
PINS = [LOCK, ISSUE, "36-drag-the-pins"]
LOCK_LINK = f"[A lock for the pins file](/issues/{LOCK})"


def finder(page):
    return pf.menu(page, "issue-finder")


def comment_field(page):
    return page.locator(cd("comments")).locator(cd("composer", thread="")).locator(cd("cmp-text"))


def opened(page, server):
    """The field of a new comment on the issue, holding "See #pins" with the finder open on it."""
    page.goto(server.url(f"/issues/{ISSUE}"))
    field = comment_field(page)
    expect(field).to_be_visible()
    field.fill("See ")
    page.keyboard.type("#pins")
    pf.expect_names(finder(page).locator(cd("finder-row")), PINS)
    return field


# The page puts words into a field as an upload's link goes in: at a place of its text, telling the box by an input
# event that no key sent.
PUT = """(el, [at, words]) => {
  el.setRangeText(words, at, at);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}"""

# A redraw that draws the field anew, as keepPlace does: a copy in its place with its text, and, when focused, the
# focus and the caret where they were.
REDRAWN = """(el, focused) => {
  const at = el.selectionStart;
  const again = el.cloneNode(true);
  again.value = el.value;
  el.replaceWith(again);
  if (!focused) return;
  again.focus();
  again.setSelectionRange(at, at);
}"""


def test_escape_keeps_its_hash_closed_to_typing_on_there(server, example_state, tab):
    field = opened(tab, server)

    tab.keyboard.press("Escape")
    tab.keyboard.type(" file")
    tab.keyboard.press("Backspace")
    tab.wait_for_timeout(300)

    expect(finder(tab)).to_have_count(0)
    expect(field).to_have_value("See #pins fil")

    tab.keyboard.type("e #lock")

    pf.expect_names(finder(tab).locator(cd("finder-row")), [LOCK])


def test_text_put_into_a_box_moves_the_finder_with_its_hash_and_another_box_leaves_it(server, example_state, tab):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    tab.locator(cd("text-edit")).first.click()
    other = tab.locator(cd("text-input"))
    expect(other).to_be_visible()
    field = comment_field(tab)
    field.fill("See ")
    tab.keyboard.type("#pins")
    pf.expect_names(finder(tab).locator(cd("finder-row")), PINS)

    other.evaluate(PUT, [0, "An upload's link. "])
    field.evaluate(PUT, [0, "First. "])
    tab.wait_for_timeout(300)

    pf.expect_names(finder(tab).locator(cd("finder-row")), PINS)
    expect(field).to_be_focused()

    tab.keyboard.press("Enter")

    expect(field).to_have_value(f"First. See {LOCK_LINK}")
    expect(other).to_have_value(re.compile(r"^An upload's link\. One file"))


def test_a_redraw_keeps_the_finder_on_the_new_box_only_where_it_has_the_focus(server, example_state, tab):
    field = opened(tab, server)

    field.evaluate(REDRAWN, True)
    tab.wait_for_timeout(300)

    pf.expect_names(finder(tab).locator(cd("finder-row")), PINS)
    tab.keyboard.press("Enter")
    expect(comment_field(tab)).to_have_value(f"See {LOCK_LINK}")

    tab.keyboard.type(" and #pins")
    pf.expect_names(finder(tab).locator(cd("finder-row")), PINS)
    comment_field(tab).evaluate(REDRAWN, False)

    expect(finder(tab)).to_have_count(0)
    expect(comment_field(tab)).to_have_value(f"See {LOCK_LINK} and #pins")


def test_a_box_that_can_no_longer_be_written_closes_the_finder(server, example_state, tab):
    field = opened(tab, server)

    field.evaluate("(el) => { el.readOnly = true; }")

    expect(finder(tab)).to_have_count(0)
    expect(field).to_have_value("See #pins")


# ==== rule 492: a query that a character ends is answered at once, however long


@pytest.mark.timeout(60)
@pytest.mark.parametrize("letters", [40, 2000])
def test_a_long_query_that_a_full_stop_ends_is_answered_at_once(letters, server, example_state, tab):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    field = comment_field(tab)
    expect(field).to_be_visible()
    field.fill("See ")
    tab.keyboard.type("#")
    expect(finder(tab)).to_be_visible()

    began = time.monotonic()
    tab.keyboard.insert_text("a" * letters)
    tab.keyboard.type(".")
    took = time.monotonic() - began

    assert took < 1, f"a query of {letters} letters and a full stop took {took:.1f} seconds"
    expect(finder(tab)).to_have_count(0)
    tab.keyboard.type("x")
    expect(field).to_have_value(f"See #{'a' * letters}.x")


# ==== rule 497: under the caret's line, also where the query wrapped

# The top and the bottom of the line of the character at at in the field, measured on a copy of its text and style,
# and the left edge of the field's text, where a line that wrapped starts.
LINE_OF = """(el, at) => {
  const style = getComputedStyle(el);
  const mirror = document.createElement("div");
  for (const name of ["boxSizing", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "borderTopWidth", "borderRightWidth", "borderBottomWidth", "borderLeftWidth", "borderStyle", "fontFamily", "fontSize", "fontWeight", "fontStyle", "letterSpacing", "lineHeight", "wordSpacing", "tabSize"]) mirror.style[name] = style[name];
  Object.assign(mirror.style, { position: "absolute", visibility: "hidden", left: "0px", top: "0px", width: `${el.offsetWidth}px`, whiteSpace: "pre-wrap", overflowWrap: "break-word" });
  const mark = document.createElement("span");
  mark.textContent = el.value.slice(at, at + 1);
  mirror.append(el.value.slice(0, at), mark, el.value.slice(at + 1));
  document.body.append(mirror);
  const outer = mirror.getBoundingClientRect();
  const r = mark.getBoundingClientRect();
  mirror.remove();
  const box = el.getBoundingClientRect();
  const line = parseFloat(style.lineHeight);
  const middle = box.top + (r.top + r.bottom) / 2 - outer.top - el.scrollTop;
  return { top: middle - line / 2, bottom: middle + line / 2, start: box.left + el.clientLeft + parseFloat(style.paddingLeft) };
}"""


def test_a_query_that_wraps_puts_the_finder_under_the_caret_line_from_its_start(server, example_state, tab):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    field = comment_field(tab)
    expect(field).to_be_visible()
    # A rule, since the composer draws its field anew as it is written in.
    tab.add_style_tag(content='[data-cd="cmp-text"] { width: 240px !important; }')
    field.fill("See ")
    tab.keyboard.type("#pins")
    pf.expect_names(finder(tab).locator(cd("finder-row")), PINS)
    assert field.evaluate("(el) => el.getBoundingClientRect().width") == 240
    hash_line = field.evaluate(LINE_OF, len("See "))
    for _ in range(20):
        if field.evaluate(LINE_OF, len(field.input_value()) - 1)["top"] > hash_line["top"] + 1:
            break
        tab.keyboard.type(" pins")
    caret_line = field.evaluate(LINE_OF, len(field.input_value()) - 1)
    assert caret_line["top"] > hash_line["top"] + 1, "the query never wrapped"

    pf.expect_names(finder(tab).locator(cd("finder-row")), PINS)
    pf.until(lambda: caret_line["bottom"] - 3 <= finder(tab).bounding_box()["y"] <= caret_line["bottom"] + 16, what="the finder under the line of the caret")
    assert abs(finder(tab).bounding_box()["x"] - caret_line["start"]) <= 8


# ==== rule 495: a key an input method composes is the input method's

# An Escape that an input method sends while it composes, through the whole path of the event, from the window down
# to the field; answers whether the event was left as it is.
COMPOSING_ESCAPE = """(el) => el.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", isComposing: true, bubbles: true, cancelable: true }))"""


def test_an_escape_an_input_method_composes_is_its_own_and_a_plain_one_closes_the_finder(server, example_state, tab):
    field = opened(tab, server)

    assert field.evaluate(COMPOSING_ESCAPE) is True
    tab.wait_for_timeout(300)

    pf.expect_names(finder(tab).locator(cd("finder-row")), PINS)
    expect(field).to_be_focused()

    tab.keyboard.press("Escape")

    expect(finder(tab)).to_have_count(0)
    expect(field).to_have_value("See #pins")
    expect(field).to_be_focused()

    # Any other popover of the shell is left open by such an Escape too, a dialog among them.
    tab.goto(server.url("/issues"))
    tab.locator(cd("new-issue")).click()
    title = pf.dialog(tab, "new-issue").locator('input[data-cd="field"][data-field="title"]')
    expect(title).to_be_focused()

    assert title.evaluate(COMPOSING_ESCAPE) is True
    tab.wait_for_timeout(300)

    expect(pf.dialog(tab, "new-issue")).to_be_visible()

    tab.keyboard.press("Escape")

    expect(pf.dialog(tab, "new-issue")).to_have_count(0)
