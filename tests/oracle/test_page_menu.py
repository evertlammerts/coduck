"""The title of a review in its head, driven through the page's data-cd test hooks."""

from itertools import pairwise
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import reviewpage as rp

expect.set_options(timeout=10_000)

# The width of n characters of the element's own font, which is what nch means.
CH = """(el, n) => {
  const probe = document.createElement("span");
  probe.style.cssText = `display: inline-block; width: ${n}ch`;
  el.append(probe);
  const width = probe.getBoundingClientRect().width;
  probe.remove();
  return width;
}"""
WHOLE = "(el) => el.scrollWidth <= el.clientWidth && getComputedStyle(el).display !== 'none'"
SIDEWAYS = "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"
WIDTHS = (1600, 1280, 1000, 900)
# From 1.7.0 the review bar holds no id after the title.
TOP_BAR = ["review-state", "top-title", "mode", "post-all"]
NAMES = {"short": ("demo", "feature", "main"), "long": ("coduck-review-page", "cut-long-titles-in-the-top-bar", "upstream/v2.0-cyanoptera")}
LONG_TITLE = "Cut a long review title in the top bar so that it never runs into the branch name after it"


@pytest.fixture
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def page(browser):
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    assert errors == []


def overlaps(one: dict, other: dict) -> bool:
    """Whether two boxes share more than half a pixel each way."""
    return all(one[at] + one[size] > other[at] + 0.5 and other[at] + other[size] > one[at] + 0.5 for at, size in (("x", "width"), ("y", "height")))


def box(locator) -> dict:
    found = locator.bounding_box()
    assert found is not None
    return found


def test_the_review_title_in_the_top_bar_is_no_menu(repo, coduck, server, note, page):
    name = rp.opened(coduck, repo.worktree, note)
    bar = page.locator(".topbar")
    title = bar.locator("[data-cd=top-title]")
    page.goto(server.url(f"/reviews/{name}"))

    expect(title).to_have_text(g.TITLE)
    expect(bar).not_to_contain_text("#1")
    expect(bar).not_to_contain_text(f"{repo.name}/1")
    assert title.evaluate("(el) => !el.closest('button, a, [data-act]')")

    title.click()
    page.wait_for_timeout(300)

    expect(page.locator(".menu")).to_have_count(0)
    assert urlsplit(page.url).path == f"/reviews/{name}"


@pytest.mark.parametrize("names", sorted(NAMES))
def test_a_long_title_stays_inside_the_head_overlaps_nothing_and_never_scrolls_the_page_sideways(names, coduck, server, note, page, tmp_path, isolated):
    assert len(LONG_TITLE) == 90
    rp.seeded(isolated)
    repo_name, branch, base = NAMES[names]
    made = g.make_repo(tmp_path / "repos", name=repo_name)
    worktree = made.worktree if branch == g.BRANCH else g.branch_worktree(made, branch, {"more.txt": "more\n"}, "Add more")
    if "/" in base:
        g.add_setting(made.root, f"remote.{base.partition('/')[0]}.url", "https://example.test/coduck-upstream")
        g.fetched(made.root, base, g.commit_of(made.root, "main"))
    name = rp.opened(coduck, worktree, note, f"# {LONG_TITLE}\n\nA review with a long title.\n", "-b", base)
    bar = page.locator(".topbar")
    title = bar.locator("[data-cd=top-title]")
    page.goto(server.url(f"/reviews/{name}"))
    expect(page.locator("#appbar [data-cd=new-count]")).to_be_visible()
    title_floor = title.evaluate(CH, 12)

    titles = {}
    wide: dict[str, float] = {}
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 800})
        page.wait_for_timeout(200)

        expect(title).to_have_attribute("title", LONG_TITLE)
        assert title.evaluate("(el) => el.scrollWidth > el.clientWidth")
        boxes = {hook: box(bar.locator(f"[data-cd={hook}]")) for hook in TOP_BAR if hook != "top-title" or title.evaluate("(el) => el.clientWidth > 0")}
        shown = [hook for hook in TOP_BAR if hook in boxes]
        for one, then in pairwise(shown):
            assert boxes[one]["x"] + boxes[one]["width"] <= boxes[then]["x"] + 0.5, f"{one} runs into {then} at a window {width} wide"
        assert boxes["post-all"]["x"] + boxes["post-all"]["width"] <= width, f"Post all ends outside a window {width} wide"
        head, cut = box(bar), box(title)
        assert cut["x"] + cut["width"] <= head["x"] + head["width"] + 0.5, f"the title runs out of the head at a window {width} wide"
        for hook in shown:
            if hook != "top-title":
                assert not overlaps(cut, boxes[hook]), f"the title overlaps {hook} at a window {width} wide"
        assert not page.evaluate(SIDEWAYS), f"the page scrolls sideways at a window {width} wide"
        for whole in ("mode", "post-all"):
            assert bar.locator(f"[data-cd={whole}]").evaluate(WHOLE), f"{whole} is cut at a window {width} wide"
        titles[width] = title.evaluate("(el) => el.getBoundingClientRect().width")
        widths = {hook: box(bar.locator(f"[data-cd={hook}]"))["width"] for hook in ("mode",)}
        if width == WIDTHS[0]:
            wide = widths
        words_gone = not bar.locator(".mode-l").is_visible()
        # The room the bar has to spare beyond what the title gives at its least.
        spare = box(bar.locator(".grow"))["width"] + max(0, titles[width] - title_floor)
        if words_gone:
            assert spare < wide["mode"] - widths["mode"] + 0.5, f"Comments went before the title was down to 12 characters at {width}"
        if titles[width] < title_floor - 0.5:
            assert words_gone, f"the title went below 12 characters before Comments went at {width}"
            assert spare < 0.5, f"the title went below 12 characters while the bar had room to spare at {width}"

    assert titles[1600] >= titles[1280] >= titles[1000] >= titles[900]
    if names == "short":
        assert titles[1000] >= title_floor - 0.5
