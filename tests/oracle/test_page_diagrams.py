"""Rule 61: a drawn Mermaid diagram opens large in a dialog, where it zooms, moves and fits, driven through the
page's data-rl test hooks."""

import time

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g

expect.set_options(timeout=10_000)

WIDTH, HEIGHT = 1400, 900
F = "-" * 3
DIAGRAM = "```mermaid\ngraph LR\n  A[Read the change] ==> B[Write a comment]\n  B -.-> C[Approve the branch]\n```\n"
BROKEN = "```mermaid\ngraph LR\n  A ==>\n```\n"
PLAN = "plan.md"
PLAN_TEXT = f"# Plan\n\nIntro.\n\n{DIAGRAM}\nAfter the diagram.\n"
EPIC_PATH = "plan/demo.epic.md"
ONE = "plan/tasks/one.task.md"
EPIC = f"{F}\nproject: demo\n{F}\n\n# Demo epic\n\n{DIAGRAM}\n- [One](tasks/one.task.md)\n"
ONE_TEXT = f"{F}\nstate: todo\n{F}\n\n# One\n\n{DIAGRAM}"
# The identifiers inside a drawing, and the identifiers its references name.
IDS = """(svg) => ({
  ids: [svg, ...svg.querySelectorAll("[id]")].map((el) => el.id).filter(Boolean),
  refs: [svg, ...svg.querySelectorAll("*")].flatMap((el) => Array.from(el.attributes, (a) => a.value)).flatMap((v) => Array.from(v.matchAll(/url\\(#([^)]+)\\)/g), (m) => m[1])),
})"""


@pytest.fixture
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def new_page(browser):
    """Opens pages whose errors fail the test."""
    errors: list[str] = []

    def open_page(**options):
        made = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, **options)
        made.on("pageerror", lambda error: errors.append(str(error)))
        return made

    yield open_page
    assert errors == []


@pytest.fixture
def page(new_page):
    return new_page()


@pytest.fixture
def drawn(repo, redline, note):
    """A review with a diagram in its description, in a Markdown file it adds, in an epic and a task it adds, and in a
    file it does not change."""
    g.commit_on_main(repo, {"other.md": f"# Other\n\n{DIAGRAM}"}, "Add a file the review does not change")
    g.merge_into_branch(repo.worktree, "main")
    g.commit_files(repo.worktree, {PLAN: PLAN_TEXT, EPIC_PATH: EPIC, ONE: ONE_TEXT}, "Add the plan")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + DIAGRAM))
    return repo


def control(scope):
    return scope.locator("[data-rl=enlarge-diagram]")


def drawing(scope):
    return scope.locator(".rl-mermaid pre.mermaid > svg")


def dialog(page):
    return page.locator("[data-rl=diagram-dialog]")


def large(page):
    return dialog(page).locator("[data-rl=diagram-stage] > svg")


def box(locator) -> dict:
    found = locator.bounding_box()
    assert found is not None
    return found


def changed(locator, before: dict, timeout: float = 5) -> dict:
    """Waits until the locator's box differs from before and returns the new box."""
    deadline = time.monotonic() + timeout
    while (now := box(locator)) == before:
        if time.monotonic() > deadline:
            raise AssertionError(f"the box stayed {before}")
        time.sleep(0.05)
    return now


def wide(locator, width: float, timeout: float = 5) -> None:
    """Waits until the locator's box is width wide, to a pixel."""
    deadline = time.monotonic() + timeout
    while abs((now := box(locator)["width"]) - width) > 1:
        if time.monotonic() > deadline:
            raise AssertionError(f"the box is {now} wide, not {width}")
        time.sleep(0.05)


def same(one: dict, other: dict) -> bool:
    return all(abs(one[k] - other[k]) <= 0.5 for k in ("x", "y", "width", "height"))


def review(page, server, repo, tab: str | None = None) -> None:
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(page.locator(".prhead")).to_be_visible()
    if tab:
        page.locator(f"[data-rl=tab][data-tab={tab}]").click()


def show_plan(page, view: str):
    card = page.locator(f'[data-rl=file][data-path="{PLAN}"]')
    card.locator(f"[data-rl=view][data-view={view}]").click()
    return card


def test_a_click_on_a_diagram_opens_it_large(drawn, server, page):
    def opens_large(scope) -> None:
        expect(control(scope)).to_have_count(1)
        small = box(drawing(scope))

        drawing(scope).click()

        expect(dialog(page)).to_be_visible()
        expect(large(page)).to_contain_text("Read the change")
        frame = box(dialog(page))
        assert frame["width"] >= 0.85 * WIDTH
        assert frame["height"] >= 0.8 * HEIGHT
        shown = box(large(page))
        assert shown["width"] > small["width"]
        assert shown["height"] > small["height"]
        assert frame["x"] <= shown["x"] and shown["x"] + shown["width"] <= frame["x"] + frame["width"]
        assert frame["y"] <= shown["y"] and shown["y"] + shown["height"] <= frame["y"] + frame["height"]
        assert dialog(page).evaluate("(el) => el.contains(document.activeElement)")

        page.keyboard.press("Escape")

        expect(dialog(page)).to_have_count(0)

    review(page, server, drawn)
    opens_large(page.locator(".desc-inner"))

    page.locator("[data-rl=tab][data-tab=files]").click()
    opens_large(show_plan(page, "rendered").locator(".ren-inner"))
    opens_large(show_plan(page, "split").locator("[data-rl=split-rendered]"))

    page.goto(server.url(f"/r/{drawn.name}/1/blob/other.md"))
    opens_large(page.locator('[data-rl=blob][data-path="other.md"]'))
    expect(page.locator('[data-rl=blob][data-path="other.md"]')).to_be_visible()

    review(page, server, drawn, "tasks")
    opens_large(page.locator("[data-rl=epic]"))
    page.locator(f'[data-rl=task-item][data-task="{ONE}"] > .tk-text a.tk-title').click()
    opens_large(page.locator(f'[data-rl=task-panel][data-path="{ONE}"]'))


def pinch(page, x: float, y: float, start: float, end: float) -> None:
    """Two fingers on a touch screen, start pixels apart around x and y, spread to end pixels apart."""
    cdp = page.context.new_cdp_session(page)

    def fingers(apart: float) -> list[dict]:
        return [{"x": x - apart / 2, "y": y, "id": 0}, {"x": x + apart / 2, "y": y, "id": 1}]

    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": fingers(start)})
    for step in range(1, 6):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": fingers(start + (end - start) * step / 5)})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def test_the_large_diagram_zooms_moves_and_fits(drawn, server, page, new_page):
    review(page, server, drawn)
    expect(control(page.locator(".desc-inner"))).to_have_count(1)
    drawing(page.locator(".desc-inner")).click()
    expect(large(page)).to_be_visible()
    fit = box(large(page))
    frame = box(dialog(page))
    x, y = fit["x"] + 0.3 * fit["width"], fit["y"] + 0.5 * fit["height"]
    page.mouse.move(x, y)

    page.mouse.wheel(0, -200)

    zoomed = changed(large(page), fit)
    assert zoomed["width"] > fit["width"]
    assert (x - zoomed["x"]) / zoomed["width"] == pytest.approx((x - fit["x"]) / fit["width"], abs=0.005)
    assert (y - zoomed["y"]) / zoomed["height"] == pytest.approx((y - fit["y"]) / fit["height"], abs=0.005)

    for _ in range(12):
        page.mouse.wheel(0, -500)

    wide(large(page), 8 * fit["width"])

    for _ in range(12):
        page.mouse.wheel(0, 500)

    wide(large(page), fit["width"])

    before = box(large(page))
    page.mouse.move(frame["x"] + frame["width"] / 2, frame["y"] + frame["height"] / 2)
    page.mouse.down()
    page.mouse.move(frame["x"] + frame["width"] / 2 - 150, frame["y"] + frame["height"] / 2 + 80, steps=6)
    page.mouse.up()

    moved = box(large(page))
    assert moved["x"] == pytest.approx(before["x"] - 150, abs=0.5)
    assert moved["y"] == pytest.approx(before["y"] + 80, abs=0.5)
    assert moved["width"] == pytest.approx(before["width"], abs=0.5)

    page.mouse.move(frame["x"] + frame["width"] / 2, frame["y"] + frame["height"] / 2)
    page.mouse.down()
    page.mouse.move(4, 4, steps=6)
    page.mouse.up()

    expect(dialog(page)).to_be_visible()

    page.locator("[data-rl=diagram-fit]").click()

    assert same(box(large(page)), fit)

    label = box(large(page).get_by_text("Write a comment"))
    page.mouse.move(label["x"] + 2, label["y"] + label["height"] / 2)
    page.mouse.down()
    page.mouse.move(label["x"] + label["width"] - 2, label["y"] + label["height"] / 2, steps=5)
    page.mouse.up()

    assert page.evaluate("() => String(getSelection())") == ""

    page.locator("[data-rl=diagram-fit]").click()
    page.evaluate("() => document.addEventListener('pointerdown', (e) => { window.pressed = e.pointerId; }, true)")
    page.mouse.move(frame["x"] + frame["width"] / 2, frame["y"] + frame["height"] / 2)
    page.mouse.down()
    page.mouse.move(frame["x"] + frame["width"] / 2 - 10, frame["y"] + frame["height"] / 2, steps=2)
    held = changed(large(page), fit)
    dialog(page).evaluate("(el) => el.releasePointerCapture(window.pressed)")
    page.mouse.move(frame["x"] + frame["width"] / 2 - 120, frame["y"] + frame["height"] / 2 + 40, steps=4)

    assert same(box(large(page)), held)

    page.mouse.up()
    page.locator("[data-rl=diagram-fit]").click()
    page.mouse.move(x, y)
    page.keyboard.down("Control")
    page.mouse.wheel(0, -40)
    page.keyboard.up("Control")

    assert changed(large(page), fit)["width"] > fit["width"]

    touch = new_page(has_touch=True)
    review(touch, server, drawn)
    expect(control(touch.locator(".desc-inner"))).to_have_count(1)
    drawing(touch.locator(".desc-inner")).click()
    expect(large(touch)).to_be_visible()
    before = box(large(touch))
    x, y = before["x"] + 0.4 * before["width"], before["y"] + 0.5 * before["height"]

    pinch(touch, x, y, 60, 180)

    after = changed(large(touch), before)
    assert after["width"] == pytest.approx(3 * before["width"], rel=0.02)
    assert (x - after["x"]) / after["width"] == pytest.approx((x - before["x"]) / before["width"], abs=0.005)


def test_the_large_diagram_closes_and_leaves_the_page_as_it_was(drawn, server, page):
    review(page, server, drawn)
    scope = page.locator(".desc-inner")
    expect(control(scope)).to_have_count(1)
    shown = scope.locator(".rl-mermaid")
    markup, where = shown.evaluate("(el) => el.outerHTML"), box(shown)

    drawing(scope).click()
    expect(large(page)).to_be_visible()

    inside, outside = large(page).evaluate(IDS), drawing(scope).evaluate(IDS)
    assert inside["ids"] and set(inside["ids"]).isdisjoint(outside["ids"])
    assert inside["refs"] and set(inside["refs"]) <= set(inside["ids"])
    assert set(outside["refs"]) <= set(outside["ids"])
    assert page.evaluate("(ids) => ids.every((id) => document.querySelectorAll(`[id='${id}']`).length === 1)", inside["ids"])

    large(page).click()
    page.wait_for_timeout(300)

    expect(dialog(page)).to_be_visible()

    page.keyboard.press("Escape")

    expect(dialog(page)).to_have_count(0)
    expect(control(scope)).to_be_focused()

    drawing(scope).click()
    expect(dialog(page)).to_be_visible()
    frame = box(dialog(page))
    middle = (frame["x"] + frame["width"] / 2, frame["y"] + frame["height"] / 2)
    page.mouse.move(*middle)
    page.mouse.down()
    page.locator("[data-rl=diagram-backdrop]").dispatch_event("click")
    page.mouse.up()
    page.wait_for_timeout(300)

    expect(dialog(page)).to_be_visible()

    page.mouse.move(6, 6)
    page.mouse.down()
    page.mouse.move(*middle, steps=5)
    page.mouse.up()
    page.wait_for_timeout(300)

    expect(dialog(page)).to_be_visible()

    page.mouse.click(6, 6)

    expect(dialog(page)).to_have_count(0)
    expect(control(scope)).to_be_focused()

    drawing(scope).click()
    expect(dialog(page)).to_be_visible()
    page.locator("[data-rl=diagram-close]").click()

    expect(dialog(page)).to_have_count(0)
    expect(control(scope)).to_be_focused()
    assert shown.evaluate("(el) => el.outerHTML") == markup
    assert same(box(shown), where)


def test_the_enlarge_control_works_from_the_keyboard(drawn, server, page):
    review(page, server, drawn)
    scope = page.locator(".desc-inner")
    button = control(scope)
    expect(button).to_have_count(1)
    expect(button).to_have_attribute("aria-label", "Enlarge the diagram")
    expect(button).to_have_attribute("title", "Enlarge the diagram")
    page.mouse.move(2, HEIGHT - 2)

    expect(button).to_have_css("opacity", "0")

    for _ in range(80):
        page.keyboard.press("Tab")
        if button.evaluate("(el) => el === document.activeElement"):
            break

    expect(button).to_be_focused()
    expect(button).to_have_css("opacity", "1")

    page.keyboard.press("Enter")

    expect(dialog(page)).to_be_visible()
    assert dialog(page).evaluate("(el) => el.contains(document.activeElement)")

    page.keyboard.press("n")
    page.wait_for_timeout(300)
    page.keyboard.press("Escape")

    expect(dialog(page)).to_have_count(0)
    expect(button).to_be_focused()
    expect(page.locator("[data-rl=file]")).to_have_count(0)

    page.mouse.click(2, HEIGHT - 2)
    expect(button).to_have_css("opacity", "0")
    drawing(scope).hover()

    expect(button).to_have_css("opacity", "1")

    button.click()

    expect(dialog(page)).to_be_visible()


def test_a_diagram_that_could_not_be_drawn_opens_nothing(repo, redline, server, note, page, new_page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + DIAGRAM + "\n" + BROKEN))
    redline.ok(repo.worktree, "reply", "conversation", note("A diagram in a comment.\n\n" + DIAGRAM))
    review(page, server, repo)
    scope = page.locator(".desc-inner")
    good, broken = scope.locator(".rl-mermaid").nth(0), scope.locator(".rl-mermaid").nth(1)
    expect(control(good)).to_have_count(1)
    expect(broken.locator("pre.mermaid[data-processed]")).to_have_count(1)
    comment = page.locator("[data-rl=message]", has_text="A diagram in a comment.")

    expect(control(broken)).to_have_count(0)
    expect(control(comment)).to_have_count(0)
    expect(comment.locator("pre.mermaid")).to_contain_text("graph LR")
    for block in (broken, comment.locator(".rl-mermaid")):
        block.click()
        page.wait_for_timeout(300)

        expect(dialog(page)).to_have_count(0)

    blocked = new_page()
    blocked.route("**/static/vendor/mermaid.min.js", lambda route: route.abort())
    blocked.goto(server.url(f"/r/{repo.name}/1"))
    expect(blocked.locator(".prhead")).to_be_visible()
    unloaded = blocked.locator(".desc-inner .rl-mermaid").first
    expect(unloaded.locator("pre.mermaid")).to_contain_text("graph LR")
    blocked.wait_for_timeout(500)

    expect(control(blocked.locator(".desc-inner"))).to_have_count(0)
    expect(unloaded.locator("svg")).to_have_count(0)

    unloaded.click()
    blocked.wait_for_timeout(300)

    expect(dialog(blocked)).to_have_count(0)


def test_a_click_on_a_diagram_in_a_rendered_file_starts_no_comment(drawn, server, page):
    review(page, server, drawn, "files")
    page.locator("[data-rl=mode] [data-mode=direct]").click()
    card = show_plan(page, "rendered")
    scope = card.locator(".ren-inner")
    expect(control(scope)).to_have_count(1)

    drawing(scope).click()

    expect(dialog(page)).to_be_visible()
    expect(card.locator("[data-rl=composer]")).to_have_count(0)

    page.keyboard.press("Escape")
    expect(dialog(page)).to_have_count(0)
    drawing(scope).hover()
    card.locator(".hovertool [data-act=block-comment]").click()
    card.locator("[data-rl=composer] textarea").fill("On the diagram.")
    card.locator("[data-rl=composer-submit]").click()

    expect(card.locator("[data-rl=thread]")).to_contain_text("On the diagram.")
    found = g.read_review(drawn.root, 1)
    start = g.line_number(PLAN_TEXT, "```mermaid")
    anchor = {"path": PLAN, "side": "new", "startLine": start, "endLine": start + 4, "commit": g.head(drawn.worktree)}
    assert found.threads[found.thread_with("On the diagram.")][0]["anchor"] == anchor


def test_the_keyboard_stays_in_the_large_diagram(drawn, server, page):
    review(page, server, drawn)
    scope = page.locator(".desc-inner")
    expect(control(scope)).to_have_count(1)
    drawing(scope).click()
    expect(dialog(page)).to_be_visible()

    for key in ["Tab"] * 9 + ["Shift+Tab"] * 4:
        page.keyboard.press(key)

        assert dialog(page).evaluate("(el) => el.contains(document.activeElement) && el !== document.activeElement"), f"{key} left the dialog"

    page.keyboard.press("Enter")
    control(scope).dispatch_event("click")
    page.wait_for_timeout(300)

    expect(dialog(page)).to_have_count(1)

    page.keyboard.press("Escape")

    expect(dialog(page)).to_have_count(0)
    expect(control(scope)).to_be_focused()


def test_the_focus_returns_to_the_diagram_after_a_redraw(drawn, redline, server, note, page):
    review(page, server, drawn)
    scope = page.locator(".desc-inner")
    expect(control(scope)).to_have_count(1)
    control(scope).evaluate("(el) => { window.firstControl = el; }")
    drawing(scope).click()
    expect(dialog(page)).to_be_visible()

    redline.ok(drawn.worktree, "reply", "conversation", note("A reply that redraws the page."))

    expect(page.locator("[data-rl=thread][data-thread=conversation]")).to_contain_text("A reply that redraws the page.")
    expect(control(scope)).to_have_count(1)
    assert control(scope).evaluate("(el) => el !== window.firstControl")

    page.keyboard.press("Escape")

    expect(dialog(page)).to_have_count(0)
    expect(control(scope)).to_be_focused()


def test_going_back_closes_the_large_diagram(drawn, redline, server, note, page):
    tid = server.new_thread(drawn.name, 1, path=None, side="new", lines=(1, 1), commit=g.commit_of(drawn.root, "refs/redline/1"), body="A shorter title?")
    redline.ok(drawn.worktree, "reply", "conversation", note(f"See {server.url(f'/r/{drawn.name}/1/thread/{tid}')}.\n"))
    review(page, server, drawn)
    scope = page.locator(".desc-inner")
    expect(control(scope)).to_have_count(1)
    page.locator("[data-rl=thread][data-thread=conversation] a[data-thread-link]").click()
    expect(page).to_have_url(server.url(f"/r/{drawn.name}/1/thread/{tid}"))
    expect(control(scope)).to_have_count(1)
    drawing(scope).click()
    expect(dialog(page)).to_be_visible()

    page.go_back()

    expect(page).to_have_url(server.url(f"/r/{drawn.name}/1"))
    expect(dialog(page)).to_have_count(0)


# A drawing made for the test: an id fff beside the colour #fff, in a rule's selector and its declaration, and in a
# label; an id with a dot named by href, xlink:href, clip-path and the style sheet; and ids in aria-controls.
PICTURE = r"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" id="pic" viewBox="0 0 10 10" aria-label="See #fff">
<style>#fff rect { fill: #fff; stroke: url(#fff) } #a\.b, .x[title="#fff"] { clip-path: url("#a.b") } .note::after { content: "#fff" }</style>
<defs><clipPath id="a.b"><rect width="5" height="5"/></clipPath></defs>
<g id="fff" fill="#fff" aria-controls="a.b fff other"><rect width="10" height="10"/><text>See #fff</text></g>
<a href="#a.b"><use xlink:href="#a.b" clip-path="url(#a.b)"/></a>
</svg>"""
RENAMED = """(markup) => {
  const holder = document.createElement("div");
  holder.innerHTML = markup;
  const copy = window.Redline.renamedCopy(holder.firstElementChild, "p-");
  const use = copy.querySelector("use");
  return {
    ids: [copy, ...copy.querySelectorAll("[id]")].map((el) => el.id),
    label: copy.getAttribute("aria-label"),
    style: copy.querySelector("style").textContent,
    fill: copy.querySelector("g").getAttribute("fill"),
    controls: copy.querySelector("g").getAttribute("aria-controls"),
    text: copy.querySelector("text").textContent,
    href: copy.querySelector("a").getAttribute("href"),
    xlink: use.getAttributeNS("http://www.w3.org/1999/xlink", "href"),
    clip: use.getAttribute("clip-path"),
  };
}"""


def test_the_copy_renames_only_what_names_an_identifier(drawn, server, page):
    review(page, server, drawn)
    expect(control(page.locator(".desc-inner"))).to_have_count(1)

    found = page.evaluate(RENAMED, PICTURE)

    assert found == {
        "ids": ["p-pic", "p-a.b", "p-fff"],
        "label": "See #fff",
        "style": r'#p-fff rect { fill: #fff; stroke: url(#p-fff) } #p-a\.b, .x[title="#fff"] { clip-path: url("#p-a.b") } .note::after { content: "#fff" }',
        "fill": "#fff",
        "controls": "p-a.b p-fff other",
        "text": "See #fff",
        "href": "#p-a.b",
        "xlink": "#p-a.b",
        "clip": "url(#p-a.b)",
    }


def test_a_click_that_ends_a_selection_in_a_diagram_opens_nothing(drawn, server, page):
    review(page, server, drawn)
    scope = page.locator(".desc-inner")
    expect(control(scope)).to_have_count(1)
    label = box(drawing(scope).get_by_text("Write a comment"))
    page.mouse.move(label["x"] + 2, label["y"] + label["height"] / 2)
    page.mouse.down()
    page.mouse.move(label["x"] + label["width"] - 2, label["y"] + label["height"] / 2, steps=5)
    page.mouse.up()
    page.wait_for_timeout(300)

    assert page.evaluate("() => String(getSelection())")
    expect(dialog(page)).to_have_count(0)

    drawing(scope).get_by_text("Read the change").click()

    expect(dialog(page)).to_be_visible()


def test_the_wheel_outside_the_large_diagram_moves_nothing(repo, redline, server, note, page):
    long = "\n\n".join(f"Paragraph {n} of a long description." for n in range(80))
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + DIAGRAM + "\n" + long + "\n"))
    review(page, server, repo)
    scope = page.locator(".desc-inner")
    expect(control(scope)).to_have_count(1)
    scrolled = "() => [document.scrollingElement.scrollTop, document.querySelector('#body .ov').scrollTop]"
    assert page.evaluate("() => { const el = document.querySelector('#body .ov'); return el.scrollHeight > el.clientHeight; }")
    drawing(scope).click()
    expect(large(page)).to_be_visible()
    page.evaluate("() => { document.querySelector('#body .ov').scrollTop = 200; }")
    shown, before = box(large(page)), page.evaluate(scrolled)
    assert before[1] == 200

    page.mouse.move(6, HEIGHT / 2)
    for delta in (-400, -400, 400, 400, 400):
        page.mouse.wheel(0, delta)
        page.wait_for_timeout(100)

        assert page.evaluate(scrolled) == before
        assert same(box(large(page)), shown)
