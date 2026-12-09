"""Rule 63: a drag over line numbers takes the lines for a comment, driven by real mouse moves and the data-cd hooks."""

import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import storedfixtures as st

expect.set_options(timeout=10_000)

# The new side lines of the rows a range marks, in the unified layout by row and side by side by cell.
MARKED = """(card) => [...new Set([...card.querySelectorAll("tr.ln.sel [data-cd=line][data-side=new], td.num.sel[data-cd=line][data-side=new]")].map((el) => Number(el.dataset.line)))]"""
SELECTED = "() => String(window.getSelection())"
LONG = "".join(f"Line {n} of a long list.\n" for n in range(1, 201))


@pytest.fixture
def review(repo, coduck, note) -> str:
    """The name of the review of the demo repo's branch, which the page of every test shows."""
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


@pytest.fixture
def page(review):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            # The way back takes a line above a review, rule 192: forty pixels more keep the rows where the drags of 1.1.0
            # found them, clear of the lower edge where a drag scrolls on.
            page = browser.new_page(viewport={"width": 1400, "height": 940})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield page
            assert errors == []
        finally:
            browser.close()


def open_files(page, server, review: str) -> None:
    page.goto(server.url(f"/reviews/{review}"))
    page.locator("[data-cd=tab][data-tab=files]").click()


def card(page, path: str):
    return page.locator(f'[data-cd=file][data-path="{path}"]')


def number(scope, side: str, line: int):
    return scope.locator(f'[data-cd=line][data-side={side}][data-line="{line}"]')


def middle(locator) -> tuple[float, float]:
    box = locator.bounding_box()
    assert box is not None
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


# Whether the element itself is what the pointer meets at its middle, and not a file's sticky head over it.
MET = """(el) => {
  const r = el.getBoundingClientRect();
  const at = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
  return !!at && el.contains(at);
}"""


def into_view(locator) -> None:
    locator.scroll_into_view_if_needed()
    if not locator.evaluate(MET):
        locator.evaluate("(el) => el.scrollIntoView({ block: 'center' })")


def press(page, locator, dx: float | None = None) -> None:
    into_view(locator)
    x, y = middle(locator)
    if dx is not None:
        box = locator.bounding_box()
        assert box is not None
        x = box["x"] + dx
    page.mouse.move(x, y)
    page.mouse.down()


def move(page, locator) -> None:
    into_view(locator)
    page.mouse.move(*middle(locator), steps=6)


def row(page, scope, line: int):
    return scope.locator("tr.ln", has=number(page, "new", line))


def marked(scope) -> list[int]:
    return sorted(scope.evaluate(MARKED))


def expect_marked(page, scope, lines: list[int]) -> None:
    for _ in range(100):
        if marked(scope) == lines:
            return
        page.wait_for_timeout(50)
    assert marked(scope) == lines


def wait_for(page, check, timeout: float = 10) -> None:
    for _ in range(int(timeout * 10)):
        if check():
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"not true within {timeout} seconds")


LAYOUTS = {"unified": (19, 22), "side by side": (19, 22), "full file": (3, 6), "split": (19, 22)}
KEEP = "(el) => { el.cdKept = true; }"
KEPT = "(el) => el.cdKept === true"


@pytest.mark.parametrize("direction", ["down", "up"])
@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_drag_over_line_numbers_takes_the_lines(repo, server, page, review, layout, direction):
    head = g.head(repo.worktree)
    first, last = LAYOUTS[layout]
    open_files(page, server, review)
    doc = card(page, "doc.md")
    if layout == "side by side":
        doc.locator("[data-cd=layout][data-layout=sbs]").click()
    if layout == "full file":
        doc.locator("[data-cd=extent][data-extent=full]").click()
    if layout == "split":
        doc.locator("[data-cd=view][data-view=split]").click()
    scope = doc.locator("[data-cd=split-source]") if layout == "split" else doc
    lines = list(range(first, last + 1)) if direction == "down" else list(range(last, first - 1, -1))
    expect(number(scope, "new", lines[0])).to_be_visible()
    start = row(page, scope, lines[0])
    start.evaluate(KEEP)

    press(page, number(scope, "new", lines[0]))
    for passed in range(2, len(lines) + 1):
        move(page, number(scope, "new", lines[passed - 1]))
        expect_marked(page, scope, sorted(lines[:passed]))
        assert start.evaluate(KEPT), f"the row of line {lines[0]} was drawn anew after {passed} lines"
    expect(doc.locator("[data-cd=composer]")).to_have_count(0)
    assert page.evaluate(SELECTED) == ""
    page.mouse.up()

    composer = scope.locator("[data-cd=composer]")
    expect(composer).to_contain_text(f"Lines {first} to {last} at {head[:7]}")
    expect(composer.locator("textarea")).to_be_focused()
    assert marked(scope) == list(range(first, last + 1))
    if layout == "split":
        composer.locator("[data-act=cmp-cancel]").click()
        expect(composer).to_have_count(0)
        press(page, doc.locator("[data-cd=split-rendered] p", has_text="When the command fails"))
        move(page, number(scope, "new", 19))
        page.mouse.up()
        expect(doc.locator("[data-cd=composer]")).to_have_count(0)
        assert marked(scope) == []


def test_a_click_and_a_shift_click_take_lines_as_before(repo, server, page, review):
    open_files(page, server, review)
    doc = card(page, "doc.md")

    number(doc, "new", 19).click()
    composer = doc.locator("[data-cd=composer]")
    expect(composer).to_contain_text("Line 19 at")
    composer.locator("textarea").fill("Kept through the clicks.")
    number(doc, "new", 22).click(modifiers=["Shift"])
    expect(composer).to_contain_text("Lines 19 to 22 at")
    press(page, number(doc, "new", 17))
    page.mouse.up()
    expect(composer).to_contain_text("Line 17 at")
    on = row(page, doc, 21)
    on.locator("td.code").hover()
    on.locator("[data-cd=line-plus]").click()

    expect(composer).to_contain_text("Line 21 at")
    expect(composer).to_have_count(1)
    expect(composer.locator("textarea")).to_have_value("Kept through the clicks.")
    assert marked(doc) == [21]


def test_a_drag_stays_on_its_side_and_starts_only_on_a_number(repo, server, page, review):
    merge_base = g.merge_base(repo.root, "main", "feature")
    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace("- one item\n- another item\n", "")}, "Drop the list")
    # Until the head is recorded the branch line says so, which moves the rows the drag is aimed at.
    st.record_head(server, review).expect_ok()
    open_files(page, server, review)
    doc = card(page, "doc.md")
    doc.locator("[data-cd=layout][data-layout=sbs]").click()
    at = {line: g.line_number(g.DOC_ON_BRANCH.replace("- one item\n- another item\n", ""), text) for line, text in (("last", "The last paragraph ends the guide."), ("heading", "## Troubleshooting"))}
    expect(number(doc, "new", at["last"])).to_be_visible()

    removed = number(doc, "old", g.line_number(g.DOC, "Run the command in a worktree."))
    paired = int(doc.locator("tr.ln", has=number(page, "old", g.line_number(g.DOC, "Run the command in a worktree."))).locator("[data-cd=line][data-side=new]").get_attribute("data-line") or 0)
    assert paired < at["last"]

    press(page, number(doc, "new", at["last"]))
    move(page, number(doc, "new", at["last"] + 1))
    expect_marked(page, doc, [at["last"], at["last"] + 1])
    move(page, row(page, doc, at["last"] + 1).locator("td.code").first)
    expect_marked(page, doc, [at["last"], at["last"] + 1])
    assert page.evaluate(SELECTED) == ""
    move(page, removed)
    expect_marked(page, doc, list(range(paired, at["last"] + 1)))
    card_box = doc.bounding_box()
    assert card_box is not None
    page.mouse.move(card_box["x"] - 8, middle(number(doc, "new", at["heading"]))[1], steps=6)
    expect_marked(page, doc, list(range(at["last"], at["heading"] + 1)))
    page.mouse.up()

    composer = doc.locator("[data-cd=composer]")
    expect(composer).to_contain_text(f"Lines {at['last']} to {at['heading']} at")
    composer.locator("[data-act=cmp-cancel]").click()
    expect(composer).to_have_count(0)
    doc.locator("[data-cd=layout][data-layout=unified]").click()
    press(page, row(page, doc, at["heading"] + 2).locator("td.code"), dx=30)
    move(page, row(page, doc, at["heading"] + 3).locator("td.code"))
    page.mouse.up()

    assert "command fails" in page.evaluate(SELECTED)
    expect(doc.locator("[data-cd=composer]")).to_have_count(0)
    assert marked(doc) == []
    press(page, row(page, doc, 13).locator("td.num").first)
    move(page, number(doc, "old", 11))
    page.mouse.up()
    expect(doc.locator("[data-cd=composer]")).to_have_count(0)
    press(page, number(doc, "old", 11))
    move(page, number(doc, "old", 12))
    page.mouse.up()
    expect(doc.locator("[data-cd=composer]")).to_contain_text(f"Old lines 11 to 12 at {merge_base[:7]}")


@pytest.mark.parametrize("where", ["diff", "split"])
def test_a_drag_near_the_edge_scrolls_and_escape_gives_it_up(repo, server, page, review, where):
    path = "long.txt" if where == "diff" else "long.md"
    g.commit_files(repo.worktree, {path: LONG}, "Add a long list")
    open_files(page, server, review)
    long = card(page, path)
    page.locator("#col").evaluate("(col, el) => { col.scrollTop += el.getBoundingClientRect().top - col.getBoundingClientRect().top - 20; }", long.element_handle())
    if where == "split":
        long.locator("[data-cd=view][data-view=split]").click()
        page.locator("#col").evaluate("(col, el) => { col.scrollTop += el.getBoundingClientRect().top - col.getBoundingClientRect().top; }", long.element_handle())
    # The rows scroll in the files column, or in the split view's source pane.
    col = long.locator("[data-cd=split-source]") if where == "split" else page.locator("#col")
    if where == "diff":
        col.evaluate("(col, top) => { col.scrollTop += top - col.getBoundingClientRect().top - 120; }", number(long, "new", 1).bounding_box()["y"])
    expect(number(long, "new", 1)).to_be_visible()
    view = col.bounding_box()
    assert view is not None
    top = col.evaluate("(col) => col.scrollTop")
    shown = [n for n in range(1, 201) if (box := number(long, "new", n).bounding_box()) and box["y"] + box["height"] <= view["y"] + view["height"]]

    press(page, number(long, "new", 2))
    # The hand drifts off the column of numbers, over the code, while the rows scroll.
    x = middle(number(long, "new", 2))[0] + 50
    page.mouse.move(x, view["y"] + view["height"] - 6, steps=8)
    wait_for(page, lambda: col.evaluate("(col) => col.scrollTop") > top + 600 and max(marked(long), default=0) > max(shown) + 20)
    page.mouse.move(x, view["y"] + view["height"] - 100, steps=4)
    scrolled = col.evaluate("(col) => col.scrollTop")
    page.wait_for_timeout(300)
    assert col.evaluate("(col) => col.scrollTop") == scrolled
    taken = marked(long)
    page.mouse.up()

    composer = long.locator("[data-cd=composer]")
    expect(composer).to_contain_text(f"Lines 2 to {taken[-1]} at")
    assert (taken[0], taken[-1] > max(shown) + 10) == (2, True)
    composer.locator("textarea").fill("On the long list.")
    press(page, number(long, "new", taken[-1] - 3))
    move(page, number(long, "new", taken[-1] - 1))
    expect_marked(page, long, [taken[-1] - 3, taken[-1] - 2, taken[-1] - 1])
    page.keyboard.press("Escape")
    expect_marked(page, long, list(range(2, taken[-1] + 1)))
    page.mouse.up()

    expect(composer).to_contain_text(f"Lines 2 to {taken[-1]} at")
    expect(composer.locator("textarea")).to_have_value("On the long list.")
    press(page, number(long, "new", 5))
    page.keyboard.press("Escape")
    page.mouse.up()
    expect(composer).to_contain_text(f"Lines 2 to {taken[-1]} at")


def test_a_drag_moves_an_open_comment_and_keeps_its_text(repo, server, page, review):
    open_files(page, server, review)
    doc = card(page, "doc.md")
    number(doc, "new", 13).click()
    doc.locator("[data-cd=composer] textarea").fill("Moved, not lost.")

    press(page, number(doc, "new", 19))
    move(page, number(doc, "new", 22))
    page.mouse.up()

    composer = doc.locator("[data-cd=composer]")
    expect(composer).to_contain_text("Lines 19 to 22 at")
    expect(composer).to_have_count(1)
    expect(composer.locator("textarea")).to_have_value("Moved, not lost.")
    assert marked(doc) == [19, 20, 21, 22]


def test_a_finished_review_starts_no_drag(repo, server, page, review):
    server.done(review).expect_ok()
    open_files(page, server, review)
    doc = card(page, "doc.md")
    expect(number(doc, "new", 19)).to_be_visible()

    press(page, number(doc, "new", 19))
    move(page, number(doc, "new", 22))
    page.mouse.up()

    expect(doc.locator("[data-cd=composer]")).to_have_count(0)
    assert marked(doc) == []


def watch_reads(page, review: str) -> list[str]:
    """The parts of a read of the review whose answers arrived, in order: the review and each file."""
    seen: list[str] = []
    base = f"/api/reviews/{review}"
    parts = {base: "review", f"{base}/file": "file"}
    page.on("response", lambda response: seen.append(parts[urlsplit(response.url).path]) if urlsplit(response.url).path in parts else None)
    return seen


def wait_for_a_read(page, seen: list[str], since: int, files: int = 3) -> None:
    wait_for(page, lambda: "review" in seen[since:] and seen[since:].count("file") >= files)
    page.wait_for_timeout(300)


def test_a_poll_during_a_drag_waits_for_its_release(repo, server, page, review):
    open_files(page, server, review)
    doc = card(page, "doc.md")
    seen = watch_reads(page, review)
    slow: list = []
    released: list = []
    page.route(lambda url: urlsplit(url).path.endswith(f"/{review}/file"), lambda route: route.continue_() if released else slow.append(route))

    press(page, number(doc, "new", 19))
    move(page, number(doc, "new", 20))
    expect_marked(page, doc, [19, 20])
    since = len(seen)
    g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
    wait_for(page, lambda: len(slow) == 3)
    page.wait_for_timeout(800)
    released.append(True)
    for route in slow:
        route.continue_()
    wait_for_a_read(page, seen, since)
    assert ("A new first line." in doc.inner_text(), marked(doc)) == (False, [19, 20])
    move(page, number(doc, "new", 22))
    expect_marked(page, doc, [19, 20, 21, 22])
    page.mouse.up()

    composer = doc.locator("[data-cd=composer]")
    expect(doc).to_contain_text("A new first line.")
    expect(composer).to_contain_text(f"Lines 20 to 23 at {g.head(repo.worktree)[:7]}")
    assert composer.evaluate("(el) => Number(el.closest('tr.item').previousElementSibling.querySelector('[data-cd=line][data-side=new]').dataset.line)") == 23
    assert marked(doc) == [20, 21, 22, 23]


@pytest.mark.parametrize("layout", ["unified", "side by side", "full file", "split"])
def test_a_drag_near_the_top_scrolls_up_in_every_layout(repo, server, page, review, layout):
    path = "long.md" if layout == "split" else "long.txt"
    g.commit_files(repo.worktree, {path: LONG}, "Add a long list")
    open_files(page, server, review)
    long = card(page, path)
    if layout == "side by side":
        long.locator("[data-cd=layout][data-layout=sbs]").click()
    if layout == "full file":
        long.locator("[data-cd=extent][data-extent=full]").click()
    if layout == "split":
        long.locator("[data-cd=view][data-view=split]").click()
        page.locator("#col").evaluate("(col, el) => { col.scrollTop += el.getBoundingClientRect().top - col.getBoundingClientRect().top; }", long.element_handle())
    col = long.locator("[data-cd=split-source]") if layout == "split" else page.locator("#col")
    view = col.bounding_box()
    assert view is not None
    col.evaluate("(col, at) => { col.scrollTop += at - col.getBoundingClientRect().top - col.clientHeight / 2; }", number(long, "new", 120).bounding_box()["y"])
    expect(number(long, "new", 120)).to_be_visible()
    top = col.evaluate("(col) => col.scrollTop")
    shown = min(n for n in range(1, 201) if (box := number(long, "new", n).bounding_box()) and box["y"] >= view["y"])

    press(page, number(long, "new", 120))
    x = middle(number(long, "new", 120))[0]
    page.mouse.move(x, view["y"] + 4, steps=8)
    wait_for(page, lambda: col.evaluate("(col) => col.scrollTop") < top - 400 and min(marked(long), default=999) < shown - 15)
    page.mouse.up()

    composer = long.locator("[data-cd=composer]")
    expect(composer).to_contain_text(" to 120 at")
    found = re.search(r"Lines (\d+) to 120 at", composer.inner_text())
    assert found is not None and int(found.group(1)) < shown - 15


def test_a_second_press_during_a_drag_ends_it_and_leaves_nothing_waiting(repo, server, page, review):
    open_files(page, server, review)
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    doc = card(page, "doc.md")
    seen = watch_reads(page, review)
    press(page, number(doc, "new", 19))
    move(page, number(doc, "new", 20))
    expect_marked(page, doc, [19, 20])
    since = len(seen)
    g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
    wait_for_a_read(page, seen, since)
    x, y = middle(number(doc, "new", 21))

    number(doc, "new", 21).dispatch_event("mousedown", {"button": 0, "buttons": 1, "clientX": x, "clientY": y})
    page.mouse.up()

    expect(doc).to_contain_text("A new first line.")
    expect(doc.locator("[data-cd=composer]")).to_have_count(0)
    number(doc, "new", 23).click()
    doc.locator("[data-cd=composer] textarea").fill("Posted after the second press.")
    doc.locator("[data-cd=composer-submit]").click()
    expect(doc.locator("[data-cd=thread]")).to_contain_text("Posted after the second press.")


def test_a_click_released_while_a_read_waits_on_it_opens_its_comment(repo, server, page, review):
    open_files(page, server, review)
    doc = card(page, "doc.md")
    seen = watch_reads(page, review)
    press(page, number(doc, "new", 19))
    since = len(seen)
    g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
    wait_for_a_read(page, seen, since)
    assert "A new first line." not in doc.inner_text()

    page.mouse.up()

    composer = doc.locator("[data-cd=composer]")
    expect(doc).to_contain_text("A new first line.")
    expect(composer).to_contain_text(f"Line 20 at {g.head(repo.worktree)[:7]}")
    expect(composer.locator("textarea")).to_be_focused()


def test_a_drag_given_up_by_a_blur_opens_nothing(repo, server, page, review):
    open_files(page, server, review)
    doc = card(page, "doc.md")
    press(page, number(doc, "new", 19))
    move(page, number(doc, "new", 21))
    move(page, number(doc, "new", 19))
    expect_marked(page, doc, [19])

    page.evaluate("() => window.dispatchEvent(new Event('blur'))")
    expect_marked(page, doc, [])
    page.mouse.up()

    page.wait_for_timeout(300)
    expect(doc.locator("[data-cd=composer]")).to_have_count(0)
    number(doc, "new", 22).click()
    expect(doc.locator("[data-cd=composer]")).to_contain_text("Line 22 at")
