"""The page's Markdown split: the source with its threads beside the rendered file, badges, comments on rendered
blocks, thread keys inside the panes, and the panes kept aligned and in place."""

import re

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import statefixtures as sf

expect.set_options(timeout=10_000)


def guide(changed: bool) -> str:
    parts = ["# A long guide\n\nThe opening paragraph.\n"]
    for n in range(1, 31):
        words = f"Paragraph {n} says what section {n} is about,\nover two lines of source."
        if changed and n == 20:
            words = f"Paragraph {n} now says it better,\nover two lines of source."
        parts.append(f"\n## Section {n}\n\n{words}\n\n- a point of section {n}\n- another point of section {n}\n")
    return "".join(parts)


GUIDE = guide(False)
GUIDE_ON_BRANCH = guide(True)

# The first source row in view and the rendered block of its line start equally far below the tops of their panes.
ALIGNED = """([source, rendered]) => {
  const top = source.getBoundingClientRect().top;
  const row = [...source.querySelectorAll("[data-new]")].find((r) => r.getBoundingClientRect().bottom > top + 1);
  const block = row && window.CoDuck.blockForLine(rendered.querySelector(".cd-md"), Number(row.dataset.new));
  if (!block) return false;
  const rowTop = row.getBoundingClientRect().top - top;
  const blockTop = block.getBoundingClientRect().top - rendered.getBoundingClientRect().top;
  return Math.abs(rowTop - blockTop) <= 2;
}"""

# The same seen from the rendered side: the first block whose own text, before any block inside it, is in view, and
# the source row of that block's first line.
ALIGNED_FROM_RENDERED = """([source, rendered]) => {
  const top = rendered.getBoundingClientRect().top;
  const ownBottom = (b) => (b.querySelector("[data-ls]") || b).getBoundingClientRect()[b.querySelector("[data-ls]") ? "top" : "bottom"];
  const block = [...rendered.querySelectorAll(".cd-md [data-ls]")].find((b) => ownBottom(b) > top + 1);
  const row = block && [...source.querySelectorAll("[data-new]")].find((r) => Number(r.dataset.new) >= Number(block.dataset.ls));
  if (!row) return false;
  return Math.abs(row.getBoundingClientRect().top - source.getBoundingClientRect().top - (block.getBoundingClientRect().top - top)) <= 2;
}"""

# A source row's text, without the mark of an added or removed line.
CODE = """const code = (row) => [...row.querySelector("td.code").childNodes].filter((n) => !(n.classList && n.classList.contains("mk"))).map((n) => n.textContent).join("").trim();"""

SCROLL_SOURCE_TO = "(pane, text) => {\n  " + CODE + """
  const row = [...pane.querySelectorAll("tr[data-new]")].find((r) => code(r) === text);
  pane.scrollTop += row.getBoundingClientRect().top - pane.getBoundingClientRect().top;
}"""

FIRST_ROW = "(pane) => {\n  " + CODE + """
  const top = pane.getBoundingClientRect().top;
  const row = [...pane.querySelectorAll("tr[data-new]")].find((r) => r.getBoundingClientRect().bottom > top + 1);
  return [code(row), Math.round(row.getBoundingClientRect().top - top)];
}"""

ROW_TOP = "(pane, text) => {\n  " + CODE + """
  const row = [...pane.querySelectorAll("tr[data-new]")].find((r) => code(r) === text);
  return Math.round(row.getBoundingClientRect().top - pane.getBoundingClientRect().top);
}"""

SCROLL_RENDERED_TO = """(block) => {
  const pane = block.closest(".split-pane");
  pane.scrollTop += block.getBoundingClientRect().top - pane.getBoundingClientRect().top;
}"""

INSIDE = """([el, pane]) => {
  const a = el.getBoundingClientRect(), b = pane.getBoundingClientRect();
  return a.top >= b.top && a.top < b.bottom - 40;
}"""


@pytest.fixture
def name(repo, coduck, note):
    """The name of the review of the demo branch with the long guide changed on it, opened before the browser
    starts."""
    g.commit_on_main(repo, {"guide.md": GUIDE}, "Add a long guide")
    g.merge_into_branch(repo.worktree, "main")
    g.commit_files(repo.worktree, {"guide.md": GUIDE_ON_BRANCH}, "Say paragraph 20 better")
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


@pytest.fixture
def page(name):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield page
            assert errors == []
        finally:
            browser.close()


def open_split(page, server, name, mode: str = "scratch", path: str = "guide.md"):
    page.goto(server.url(f"/reviews/{name}"))
    page.locator(f"[data-cd=mode] [data-mode={mode}]").click()
    page.locator("[data-cd=tab][data-tab=files]").click()
    section = page.locator(f'[data-cd=file][data-path="{path}"]')
    section.locator("[data-cd=view][data-view=split]").click()
    source = section.locator("[data-cd=split-source]")
    rendered = section.locator("[data-cd=split-rendered]")
    expect(rendered.locator(".cd-md")).to_have_count(1)
    return section, source, rendered


def wait_aligned(page, source, rendered, check: str = ALIGNED) -> None:
    page.wait_for_function(check, arg=[source.element_handle(), rendered.element_handle()], timeout=10_000)


def wait_for(page, check, timeout: float = 10) -> None:
    for _ in range(int(timeout * 10)):
        if check():
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"not true within {timeout} seconds")


def test_the_split_shows_the_whole_source_with_threads_and_edits_beside_the_marked_rendering(repo, server, name, page):
    head = g.head(repo.worktree)
    line = g.line_number(GUIDE_ON_BRANCH, "Paragraph 20 now")
    tid = server.new_thread(name, path="guide.md", side="new", lines=(line, line + 1), commit=head, body="Better indeed?")
    server.act_ok(name, "direct", "edit", path="guide.md", commit=head, text=GUIDE_ON_BRANCH + "\nA closing line.\n")

    section, source, rendered = open_split(page, server, name)

    expect(source.locator("tr[data-new]")).to_have_count(len(GUIDE_ON_BRANCH.splitlines()))
    expect(source.locator(f'[data-cd=thread][data-thread="{tid}"]')).to_contain_text("Better indeed?")
    expect(source.locator("[data-cd=pending-edit]")).to_have_count(1)
    expect(rendered.locator("[data-cd=thread]")).to_have_count(0)
    changed = rendered.locator(".cd-block-changed, .cd-block-added")
    expect(changed).to_have_count(1)
    expect(changed).to_contain_text("now says it better")
    badge = rendered.locator("[data-cd=split-badge]")
    expect(badge).to_have_count(1)
    assert abs(badge.bounding_box()["y"] - changed.bounding_box()["y"]) <= 2
    split_bottom = section.locator(".split").evaluate("(el) => el.getBoundingClientRect().bottom")
    col_bottom = page.locator("#col").evaluate("(el) => el.getBoundingClientRect().bottom")
    assert abs(split_bottom - col_bottom) <= 2


def test_a_badge_opens_its_thread_in_the_source_beside_its_block(repo, server, name, page):
    head = g.head(repo.worktree)
    line = g.line_number(GUIDE_ON_BRANCH, "Paragraph 25 says")
    tid = server.new_thread(name, path="guide.md", side="new", lines=(line, line + 1), commit=head, body="Settled already.")
    server.act_ok(name, "direct", "resolve", thread=tid)
    _, source, rendered = open_split(page, server, name)
    thread = source.locator(f'[data-cd=thread][data-thread="{tid}"]')
    expect(thread).to_contain_class("collapsed")
    # syncScroll ignores scroll events on a pane for a moment after it scrolled that pane itself, as it does on mounting.
    page.wait_for_timeout(500)
    rendered.locator("p", has_text="Paragraph 25 says").evaluate("(block) => { const pane = block.closest('.split-pane'); pane.scrollTop += block.getBoundingClientRect().top - pane.getBoundingClientRect().top - 100; }")
    wait_aligned(page, source, rendered, ALIGNED_FROM_RENDERED)
    page.wait_for_timeout(300)

    rendered.locator("[data-cd=split-badge]").click()

    expect(thread).not_to_contain_class("collapsed")
    expect(thread).to_contain_text("Settled already.")
    assert page.evaluate(INSIDE, [thread.element_handle(), source.element_handle()])
    assert abs(source.evaluate(ROW_TOP, "Paragraph 25 says what section 25 is about,") - 40) <= 2
    wait_aligned(page, source, rendered)


def test_a_badge_opens_an_outdated_thread_beside_the_first_row_of_its_place(repo, server, name, page):
    head = g.head(repo.worktree)
    line = g.line_number(GUIDE_ON_BRANCH, "Paragraph 25 says")
    tid = server.new_thread(name, path="guide.md", side="new", lines=(line, line + 1), commit=head, body="Say it better.")
    g.commit_files(repo.worktree, {"guide.md": GUIDE_ON_BRANCH.replace("Paragraph 25 says what section 25 is about,", "Paragraph 25 now says it better,")}, "Say paragraph 25 better")
    assert server.thread(name, tid)["place"] == {"startLine": line, "endLine": line + 1}
    _, source, rendered = open_split(page, server, name)
    thread = source.locator(f'[data-cd=thread][data-thread="{tid}"]')
    page.wait_for_timeout(500)
    rendered.locator("p", has_text="Paragraph 25 now says").evaluate("(block) => { const pane = block.closest('.split-pane'); pane.scrollTop += block.getBoundingClientRect().top - pane.getBoundingClientRect().top - 100; }")
    wait_aligned(page, source, rendered, ALIGNED_FROM_RENDERED)
    page.wait_for_timeout(300)

    rendered.locator(f'[data-cd=split-badge][data-items*="{tid}"]').click()

    expect(thread).to_contain_text("Say it better.")
    assert page.evaluate(INSIDE, [thread.element_handle(), source.element_handle()])
    assert abs(source.evaluate(ROW_TOP, "Paragraph 25 now says it better,") - 40) <= 2


def test_the_plus_on_a_rendered_block_comments_on_its_source_lines(repo, server, name, page, isolated):
    head = g.head(repo.worktree)
    line = g.line_number(GUIDE_ON_BRANCH, "Paragraph 3 says")
    _, source, rendered = open_split(page, server, name, "direct")

    rendered.locator("p", has_text="Paragraph 3 says").hover()
    rendered.locator(".hovertool [data-act=block-comment]").click()

    composer = source.locator("[data-cd=composer]")
    expect(composer).to_contain_text(f"Lines {line} to {line + 1}")
    composer.locator("textarea").fill("Two lines for one thought.")
    composer.locator("[data-cd=composer-submit]").click()
    store = sf.state_path(isolated)
    wait_for(page, lambda: "threads/" in "".join(g.read_review(store, name).files))
    review = g.read_review(store, name)
    tid = review.thread_with("Two lines for one thought.")
    anchor = review.threads[tid][0]["anchor"]
    assert (anchor["path"], anchor["side"], anchor["startLine"], anchor["endLine"], anchor["commit"]) == ("guide.md", "new", line, line + 1, head)
    expect(source.locator(f'[data-cd=thread][data-thread="{tid}"]')).to_have_count(1)


def test_a_refresh_keeps_the_source_text_at_the_top_of_the_split_and_the_rendering_beside_it(repo, server, name, page):
    _, source, rendered = open_split(page, server, name)
    source.evaluate(SCROLL_SOURCE_TO, "## Section 15")
    wait_aligned(page, source, rendered)

    g.commit_files(repo.worktree, {"guide.md": "A line put above.\n\nAnd a second one.\n\n" + GUIDE_ON_BRANCH}, "Put lines above")

    expect(source.locator("tr[data-new]")).to_have_count(len(GUIDE_ON_BRANCH.splitlines()) + 4)
    assert source.evaluate(FIRST_ROW) == ["## Section 15", 0]
    wait_aligned(page, source, rendered)


def test_thread_keys_step_into_the_threads_of_a_split(repo, server, name, page):
    head = g.head(repo.worktree)
    first = server.new_thread(name, path="guide.md", side="new", lines=(g.line_number(GUIDE_ON_BRANCH, "## Section 10"),) * 2, commit=head, body="First.")
    second = server.new_thread(name, path="guide.md", side="new", lines=(g.line_number(GUIDE_ON_BRANCH, "## Section 26"),) * 2, commit=head, body="Second.")
    _, source, rendered = open_split(page, server, name)

    def inside(tid: str) -> bool:
        return page.evaluate(INSIDE, [source.locator(f'[data-cd=thread][data-thread="{tid}"]').element_handle(), source.element_handle()])

    page.keyboard.press("j")
    expect(page.locator("#navpos")).to_have_text("Thread 1 of 2")
    assert inside(first)
    page.keyboard.press("j")
    expect(page.locator("#navpos")).to_have_text("Thread 2 of 2")
    assert inside(second)
    page.keyboard.press("k")

    expect(page.locator("#navpos")).to_have_text("Thread 1 of 2")
    assert inside(first)
    wait_aligned(page, source, rendered)


def test_a_split_realigns_when_its_width_changes(repo, server, name, page):
    _, source, rendered = open_split(page, server, name)
    source.evaluate(SCROLL_SOURCE_TO, "## Section 15")
    wait_aligned(page, source, rendered)

    page.set_viewport_size({"width": 900, "height": 900})

    wait_aligned(page, source, rendered)


def filler(name: str, count: int) -> str:
    return "".join(f"\n## {name} {n}\n\nA paragraph of {name.lower()} {n}, which fills the file.\n" for n in range(1, count + 1))


def test_a_refresh_keeps_an_added_source_line_at_the_top_when_it_turns_into_context(repo, server, name, page):
    lines = ["# A story", "", *[f"An opening line {n}." for n in range(1, 9)], filler("Part", 12), "The middle in its old words.", filler("Rest", 12), "The end in its old words.", ""]
    g.commit_on_main(repo, {"story.md": "\n".join(lines)}, "Add a story")
    g.merge_into_branch(repo.worktree, "main")
    shorter = [line for line in lines if not line.startswith("An opening line")]
    g.commit_files(repo.worktree, {"story.md": "\n".join(shorter).replace("The middle in its old words.", "The middle in its new words.")}, "Drop the opening and reword the middle")
    reworded = g.head(repo.worktree)
    g.commit_files(repo.worktree, {"story.md": "\n".join(shorter).replace("The middle in its old words.", "The middle in its new words.").replace("old words.", "last words.")}, "Reword the end")
    _, source, rendered = open_split(page, server, name, path="story.md")
    source.evaluate(SCROLL_SOURCE_TO, "The middle in its new words.")
    wait_aligned(page, source, rendered)

    g.git(repo.root, "update-ref", "refs/heads/main", reworded)

    expect(source.locator("tr.del")).to_have_count(1)
    assert source.evaluate(FIRST_ROW) == ["The middle in its new words.", 0]
    wait_aligned(page, source, rendered)


def test_scrolling_the_rendering_aligns_a_list_item_by_its_own_words_above_its_nested_list(repo, server, name, page):
    words = "\n".join(f"  word{n}" for n in range(12))
    g.commit_files(repo.worktree, {"lists.md": f"# Lists\n{filler('Before', 15)}\n- A parent item\n{words}\n  - a nested item\n  - another nested item\n{filler('After', 15)}"}, "Add lists")
    _, source, rendered = open_split(page, server, name, path="lists.md")
    parent = rendered.locator("li").first
    # syncScroll ignores scroll events on a pane for a moment after it scrolled that pane itself, as it does on mounting.
    page.wait_for_timeout(500)

    parent.evaluate(SCROLL_RENDERED_TO)

    page.wait_for_function("([pane]) => Math.abs(pane.scrollTop) > 0", arg=[source.element_handle()])
    page.wait_for_timeout(300)
    assert abs(source.evaluate(ROW_TOP, "- A parent item") - round(parent.evaluate("(li) => li.getBoundingClientRect().top - li.closest('.split-pane').getBoundingClientRect().top"))) <= 2


def test_the_panes_realign_when_an_image_arrives_late(repo, server, name, page):
    g.commit_files(repo.worktree, {"pictures.md": f"# Pictures\n{filler('Before', 5)}\n![a tall picture](http://pictures.test/tall.svg)\n\n## After the picture\n{filler('After', 20)}"}, "Add a picture")
    held = []
    page.route("http://pictures.test/tall.svg", lambda route: held.append(route))
    _, source, rendered = open_split(page, server, name, path="pictures.md")
    source.evaluate(SCROLL_SOURCE_TO, "## After the picture")
    wait_aligned(page, source, rendered)
    wait_for(page, lambda: held)

    held[0].fulfill(status=200, content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="10" height="800"></svg>')

    page.wait_for_function("(pane) => [...pane.querySelectorAll('img')].every((img) => img.complete && img.naturalHeight > 0)", arg=rendered.element_handle())
    wait_aligned(page, source, rendered)
    assert source.evaluate(FIRST_ROW) == ["## After the picture", 0]


def test_threads_on_a_table_header_and_its_separator_share_one_badge(repo, server, name, page):
    g.commit_files(repo.worktree, {"table.md": "| key | value |\n| - | - |\n| a | b |\n" + filler("After", 5)}, "Add a table")
    head = g.head(repo.worktree)
    on_header = server.new_thread(name, path="table.md", side="new", lines=(1, 1), commit=head, body="On the header.")
    server.new_thread(name, path="table.md", side="new", lines=(2, 2), commit=head, body="On the separator.")
    _, source, rendered = open_split(page, server, name, path="table.md")

    badge = rendered.locator("[data-cd=split-badge]")
    expect(badge).to_have_count(1)
    expect(badge).to_have_text("2")
    badge.click()

    thread = source.locator(f'[data-cd=thread][data-thread="{on_header}"]')
    expect(thread).to_have_class(re.compile(r"\bflash\b"))


def test_a_badge_shows_the_thread_that_comes_first_in_the_source(repo, server, name, page):
    head = g.head(repo.worktree)
    for n in range(1, 21):
        line = g.line_number(GUIDE_ON_BRANCH, f"Paragraph {n} says")
        second = server.new_thread(name, path="guide.md", side="new", lines=(line + 1, line + 1), commit=head, body=f"On the second line of paragraph {n}.")
        first = server.new_thread(name, path="guide.md", side="new", lines=(line, line), commit=head, body=f"On the first line of paragraph {n}.")
        if second < first:
            break
    else:
        raise AssertionError("no paragraph got its threads with ids in the order the test needs")
    _, source, rendered = open_split(page, server, name)
    page.wait_for_timeout(500)
    rendered.locator("p", has_text=f"Paragraph {n} says").evaluate("(b) => { const pane = b.closest('.split-pane'); pane.scrollTop += b.getBoundingClientRect().top - pane.getBoundingClientRect().top - 100; }")
    wait_aligned(page, source, rendered, ALIGNED_FROM_RENDERED)
    page.wait_for_timeout(300)

    rendered.locator(f'[data-cd=split-badge][data-items*="{first}"]').click()

    expect(source.locator(f'[data-cd=thread][data-thread="{first}"]')).to_have_class(re.compile(r"\bflash\b"))
    assert abs(source.evaluate(ROW_TOP, f"Paragraph {n} says what section {n} is about,") - 40) <= 2


TOP_NEW = """(pane) => {
  const top = pane.getBoundingClientRect().top;
  const row = [...pane.querySelectorAll("tr[data-new]")].find((r) => r.getBoundingClientRect().bottom > top + 1);
  return [Number(row.dataset.new), Math.round(row.getBoundingClientRect().top - top)];
}"""

SCROLL_TO_NEW = """(pane, n) => {
  const row = pane.querySelector(`tr[data-new="${n}"]`);
  pane.scrollTop += row.getBoundingClientRect().top - pane.getBoundingClientRect().top;
}"""

FENCE = "`" * 3


def test_a_refresh_keeps_the_reading_point_when_removed_rows_of_the_same_text_go(repo, server, name, page):
    lines = ["# A story", "", "Intro line.", "", FENCE, "old example", FENCE, "", filler("Part", 6), FENCE, "kept one", FENCE, filler("Mid", 6), FENCE, "kept two", FENCE, filler("More", 6), FENCE, "kept three", FENCE, filler("Rest", 12), "The end in its old words.", ""]
    text = "\n".join(lines)
    g.commit_on_main(repo, {"story.md": text}, "Add a story")
    g.merge_into_branch(repo.worktree, "main")
    without_example = text.replace(f"{FENCE}\nold example\n{FENCE}\n\n", "")
    removed = g.commit_files(repo.worktree, {"story.md": without_example}, "Drop the old example")
    final = without_example.replace("The end in its old words.", "The end in its new words.")
    g.commit_files(repo.worktree, {"story.md": final}, "Reword the end")
    closing_of_kept_two = final.split("\n").index("kept two") + 2
    _, source, _ = open_split(page, server, name, path="story.md")
    source.evaluate(SCROLL_TO_NEW, closing_of_kept_two)
    assert source.evaluate(TOP_NEW) == [closing_of_kept_two, 0]

    g.git(repo.root, "update-ref", "refs/heads/main", removed)

    expect(source.locator("tr.del")).to_have_count(1)
    assert source.evaluate(TOP_NEW) == [closing_of_kept_two, 0]


def test_rendered_text_that_grows_below_the_view_leaves_the_reader_in_place(repo, server, name, page):
    words = "\n".join(f"A line of words that fills some of the width, number {n}." for n in range(200))
    g.commit_files(repo.worktree, {"pictures.md": f"# Pictures\n\n{words}\n\n{filler('After', 10)}\n![a tall picture](http://pictures.test/tall.svg)\n\n## After the picture\n"}, "Add a picture")
    held = []
    page.route("http://pictures.test/tall.svg", lambda route: held.append(route))
    _, _, rendered = open_split(page, server, name, path="pictures.md")
    # syncScroll ignores scroll events on a pane for a moment after it scrolled that pane itself, as it does on mounting.
    page.wait_for_timeout(500)
    rendered.locator("p").first.evaluate("(b) => { const pane = b.closest('.split-pane'); pane.scrollTop += b.getBoundingClientRect().top - pane.getBoundingClientRect().top + 600; }")
    page.wait_for_timeout(500)
    before = rendered.evaluate("(pane) => pane.scrollTop")
    assert rendered.evaluate("(pane) => pane.querySelector('img').getBoundingClientRect().top > pane.getBoundingClientRect().bottom")
    wait_for(page, lambda: held)

    held[0].fulfill(status=200, content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="10" height="800"></svg>')

    page.wait_for_function("(pane) => [...pane.querySelectorAll('img')].every((img) => img.complete && img.naturalHeight > 0)", arg=rendered.element_handle())
    page.wait_for_timeout(500)
    assert abs(rendered.evaluate("(pane) => pane.scrollTop") - before) <= 2


def test_a_refresh_keeps_the_reading_point_when_a_removed_row_reads_like_a_kept_one_without_its_mark(repo, server, name, page):
    lines = ["# A story", "", "example", "", filler("Part", 8), "-example", "", filler("Mid", 8), "-example", "", filler("Rest", 12), "The end in its old words.", ""]
    text = "\n".join(lines)
    g.commit_on_main(repo, {"story.md": text}, "Add a story")
    g.merge_into_branch(repo.worktree, "main")
    without_example = text.replace("\nexample\n", "\n", 1)
    removed = g.commit_files(repo.worktree, {"story.md": without_example}, "Drop the example")
    final = without_example.replace("The end in its old words.", "The end in its new words.")
    g.commit_files(repo.worktree, {"story.md": final}, "Reword the end")
    first_kept = final.split("\n").index("-example") + 1
    _, source, _ = open_split(page, server, name, path="story.md")
    source.evaluate(SCROLL_TO_NEW, first_kept)
    assert source.evaluate(TOP_NEW) == [first_kept, 0]

    g.git(repo.root, "update-ref", "refs/heads/main", removed)

    expect(source.locator("tr.del")).to_have_count(1)
    assert source.evaluate(TOP_NEW) == [first_kept, 0]


def test_rendered_text_that_grows_below_a_reader_inside_a_list_item_above_its_nested_list_leaves_the_reader_in_place(repo, server, name, page):
    words = "\n".join(f"  a line of the parent's own words that fills some of the width, number {n}." for n in range(120))
    listing = f"- The parent item.\n{words}\n  ![a late picture](http://pictures.test/tall.svg)\n  - the nested item\n"
    g.commit_files(repo.worktree, {"pictures.md": f"# Pictures\n\n{listing}{filler('After', 10)}"}, "Add a list with a picture")
    held = []
    page.route("http://pictures.test/tall.svg", lambda route: held.append(route))
    _, _, rendered = open_split(page, server, name, path="pictures.md")
    # syncScroll ignores scroll events on a pane for a moment after it scrolled that pane itself, as it does on mounting.
    page.wait_for_timeout(500)
    rendered.locator("li").first.evaluate("(li) => { const pane = li.closest('.split-pane'); pane.scrollTop += li.getBoundingClientRect().top - pane.getBoundingClientRect().top + 600; }")
    page.wait_for_timeout(500)
    before = rendered.evaluate("(pane) => pane.scrollTop")
    assert rendered.evaluate("(pane) => pane.querySelector('img').getBoundingClientRect().top > pane.getBoundingClientRect().bottom")
    wait_for(page, lambda: held)

    held[0].fulfill(status=200, content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="10" height="800"></svg>')

    page.wait_for_function("(pane) => [...pane.querySelectorAll('img')].every((img) => img.complete && img.naturalHeight > 0)", arg=rendered.element_handle())
    page.wait_for_timeout(500)
    assert abs(rendered.evaluate("(pane) => pane.scrollTop") - before) <= 2


FILLS_COLUMN = """(card) => {
  const split = card.querySelector(".split");
  const want = Math.max(360, document.getElementById("col").clientHeight - card.querySelector(".card-head").offsetHeight - 2);
  return Math.abs(split.getBoundingClientRect().height - want) <= 1;
}"""


def test_the_split_fills_the_column_when_the_column_or_the_cards_head_changes_size_without_the_window(repo, server, name, page):
    section, _, _ = open_split(page, server, name)
    card = section.element_handle()
    page.wait_for_function(FILLS_COLUMN, arg=card, timeout=10_000)
    before = section.locator(".split").evaluate("(el) => el.getBoundingClientRect().height")

    page.evaluate("document.querySelector('.files').style.height = '600px'")
    page.wait_for_function(FILLS_COLUMN, arg=card, timeout=10_000)
    shorter = section.locator(".split").evaluate("(el) => el.getBoundingClientRect().height")
    heights = [shorter]
    for padding in ("40px", "60px"):
        section.locator(".card-head").evaluate("(el, padding) => { el.style.paddingBottom = padding; }", padding)
        page.wait_for_function(FILLS_COLUMN, arg=card, timeout=10_000)
        heights.append(section.locator(".split").evaluate("(el) => el.getBoundingClientRect().height"))

    assert shorter < before
    assert heights[2] < heights[1] < heights[0]
