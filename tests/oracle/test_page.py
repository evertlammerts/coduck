"""Rule 10: the page shows what git holds, driven through the page's data-cd test hooks."""

import time

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import statefixtures as sf

TROUBLESHOOTING = (21, 22)

expect.set_options(timeout=10_000)

SCROLL_TO_ROW = """(pane, line) => {
  const row = pane.querySelector(`[data-new="${line}"]`);
  pane.scrollTop += row.getBoundingClientRect().top - pane.getBoundingClientRect().top;
}"""

SCROLL_TO_BLOCK = """(pane, line) => {
  const block = [...pane.querySelectorAll("[data-ls]")].find(
    (b) => !b.querySelector("[data-ls]") && Number(b.dataset.ls) === line
  );
  pane.scrollTop += block.getBoundingClientRect().top - pane.getBoundingClientRect().top;
}"""

# Both panes have scrolled, and the row of the line sits as far below the top of its pane
# as the rendered block holding that line sits below the top of the other.
ALIGNED = """([source, rendered, line]) => {
  const row = source.querySelector(`[data-new="${line}"]`);
  const blocks = [...rendered.querySelectorAll("[data-ls]")].filter(
    (b) => !b.querySelector("[data-ls]") && Number(b.dataset.ls) <= line && line <= Number(b.dataset.le)
  );
  if (!row || blocks.length !== 1) return false;
  const rowTop = row.getBoundingClientRect().top - source.getBoundingClientRect().top;
  const blockTop = blocks[0].getBoundingClientRect().top - rendered.getBoundingClientRect().top;
  return source.scrollTop > 0 && rendered.scrollTop > 0 && Math.abs(rowTop - blockTop) <= 2;
}"""


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser.new_page(viewport={"width": 1400, "height": 900})
        finally:
            browser.close()


def open_files(page, server, name: str) -> None:
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()


def file_section(page, path: str):
    return page.locator(f'[data-cd=file][data-path="{path}"]')


def write_comment(section, line: int, body: str) -> None:
    section.locator(f'[data-cd=line][data-side=new][data-line="{line}"]').click()
    composer = section.locator("[data-cd=composer]").last
    composer.locator("textarea").fill(body)
    composer.locator("[data-cd=composer-submit]").click()


def until(check, timeout: float = 10):
    deadline = time.monotonic() + timeout
    while not (value := check()):
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        time.sleep(0.1)
    return value


def in_git(store, name: str, body: str) -> bool:
    review = g.read_review(store, name)
    return any(body in review.messages(tid) for tid in review.threads)


def long_guide(sections: int = 40) -> str:
    parts = ["# A long guide\n"]
    for n in range(1, sections + 1):
        parts.append(
            f"\n## Section {n}\n\n"
            f"Paragraph {n} begins here and runs on for a while, so that the\n"
            "rendered text wraps and the two panes scroll at different rates.\n"
            "It ends on this third line.\n\n"
            f"- first point of section {n}\n"
            f"- second point of section {n}\n"
        )
    return "".join(parts)


def test_page_threads_at_anchors(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    on_doc = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    on_add = server.new_thread(name, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not use sum?")
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    on_mean = g.read_review(sf.state_path(isolated), name).thread_with("Should mean refuse an empty list?")
    g.commit_files(
        repo.worktree,
        {
            "doc.md": g.DOC_ON_BRANCH.replace("# Field guide\n", "# Field guide\n\nVersion two of the guide.\n"),
            "calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return b + a"),
        },
        "Add a version line and swap the operands",
    )

    open_files(page, server, name)

    for path in ("calc.py", "doc.md", "notes.txt"):
        expect(file_section(page, path)).to_have_count(1)
    doc = file_section(page, "doc.md")
    calc = file_section(page, "calc.py")
    expect(doc.locator('[data-cd=line][data-side=new][data-line="24"]')).to_have_count(1)
    expect(doc.locator('[data-cd=line][data-side=old][data-line="16"]')).to_have_count(1)
    moved = doc.locator(f'[data-cd=thread][data-thread="{on_doc}"]')
    expect(moved).to_have_attribute("data-line", "24")
    expect(moved).not_to_have_attribute("data-outdated", "true")
    expect(moved).to_contain_text("Say which status.")
    current = calc.locator(f'[data-cd=thread][data-thread="{on_mean}"]')
    expect(current).to_have_attribute("data-line", "13")
    expect(current).to_contain_text("Should mean refuse an empty list?")
    outdated = calc.locator(f'[data-cd=thread][data-thread="{on_add}"]')
    expect(outdated).to_have_attribute("data-outdated", "true")
    expect(outdated).to_contain_text("Why not use sum?")
    expect(outdated).to_contain_text("return a + b")


def test_page_direct_and_scratch_modes(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    open_files(page, server, name)
    doc = file_section(page, "doc.md")

    page.locator("[data-cd=mode] [data-mode=direct]").click()
    write_comment(doc, 21, "Posted at once from the page.")

    until(lambda: in_git(store, name, "Posted at once from the page."))
    review = g.read_review(store, name)
    direct = review.thread_with("Posted at once from the page.")
    anchor = review.threads[direct][0]["anchor"]
    assert (anchor["path"], anchor["side"], anchor["startLine"], anchor["endLine"], anchor["commit"]) == ("doc.md", "new", 21, 21, head)
    after_direct = review.commit

    page.locator("[data-cd=mode] [data-mode=scratch]").click()
    write_comment(doc, 22, "Held back until Post all.")

    until(lambda: any(d.get("body") == "Held back until Post all." for d in server.drafts(name)))
    assert g.rev_parse(store, g.review_ref(name)) == after_direct
    assert not in_git(store, name, "Held back until Post all.")

    page.locator("[data-cd=post-all]").click()
    page.locator("[data-cd=verdict][data-verdict=comment]").click()
    page.locator("[data-cd=post-confirm]").click()

    until(lambda: in_git(store, name, "Held back until Post all."))
    assert g.commit_info(store, g.review_ref(name)).parents == [after_direct]
    verdicts = [e["verdict"] for e in g.read_review(store, name).threads["conversation"] if e["type"] == "verdict"]
    assert verdicts == ["comment"]
    expect(doc.locator("[data-cd=thread]").filter(has_text="Held back until Post all.")).to_have_count(1)


def test_page_split_alignment(repo, coduck, server, note, page):
    guide = long_guide()
    g.commit_files(repo.worktree, {"guide.md": guide}, "Add a long guide")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    open_files(page, server, name)
    section = file_section(page, "guide.md")
    section.locator("[data-cd=view][data-view=split]").click()
    source = section.locator("[data-cd=split-source]")
    rendered = section.locator("[data-cd=split-rendered]")
    expect(source).to_be_visible()
    expect(rendered).to_be_visible()
    forward = g.line_number(guide, "Paragraph 20 begins")
    backward = g.line_number(guide, "Paragraph 32 begins")

    source.evaluate(SCROLL_TO_ROW, forward)

    page.wait_for_function(ALIGNED, arg=[source.element_handle(), rendered.element_handle(), forward], timeout=10_000)
    # The prototype's syncScroll ignores scroll events on a pane for a moment after it scrolled that pane itself.
    page.wait_for_timeout(500)

    rendered.evaluate(SCROLL_TO_BLOCK, backward)

    page.wait_for_function(ALIGNED, arg=[source.element_handle(), rendered.element_handle(), backward], timeout=10_000)


def test_page_shows_the_description_files_and_diffs(repo, coduck, server, note, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    page.goto(server.url(f"/reviews/{name}"))

    expect(page.locator("body")).to_contain_text("The notes gain a fourth item.")
    page.locator("[data-cd=tab][data-tab=files]").click()
    for path in ("calc.py", "doc.md", "notes.txt"):
        expect(file_section(page, path)).to_have_count(1)
    doc = file_section(page, "doc.md")
    for side, line in (("old", 16), ("new", 16), ("new", 21), ("new", 22)):
        expect(doc.locator(f'[data-cd=line][data-side={side}][data-line="{line}"]')).to_have_count(1)
    expect(doc).to_contain_text("When the command fails, it says why on its error output")
    expect(file_section(page, "calc.py")).to_contain_text("def mean(values):")
    expect(file_section(page, "notes.txt")).to_contain_text("delta")
    doc.locator("[data-cd=view][data-view=rendered]").click()
    expect(doc.locator("h2", has_text="Troubleshooting")).to_have_count(1)


def test_the_page_carries_the_mark_beside_its_name_and_as_its_icon(repo, coduck, server, note, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    page.goto(server.url(f"/reviews/{name}"))

    brand = page.locator("a.brand")
    expect(brand).to_have_text("CoDuck")
    colours = brand.locator("[data-cd=mark]").evaluate("(mark) => [...mark.children].map((shape) => (shape.getAttribute('fill') === 'none' ? shape.getAttribute('stroke') : shape.getAttribute('fill')))")
    assert colours == ["#1f2328", "#1f2328", "#e8590c"]
    icon = page.locator("link[rel=icon]")
    assert (icon.get_attribute("href"), icon.get_attribute("type")) == ("/static/favicon.svg", "image/svg+xml")
    served = server.get("/static/favicon.svg")
    assert (served.status, served.headers["Content-Type"]) == (200, "image/svg+xml")
    assert served.body.startswith(b"<svg ") and b'fill="#e8590c"' in served.body
