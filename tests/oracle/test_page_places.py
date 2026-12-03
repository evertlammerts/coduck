"""Rule 49: the page shows an outdated thread inline where the diff put its lines, driven through the data-cd hooks."""

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import statefixtures as sf

expect.set_options(timeout=10_000)

TROUBLESHOOTING = (21, 22)
REMOVED = "Run the command in a worktree."
WRITTEN_ON = "Run the command in its own worktree. Read what it prints."
SUGGESTED = "Run the command in a fresh worktree. Read what it prints."

# The new side line of the diff row an item follows, or None when it follows none.
ROW_ABOVE = """(el) => {
  const item = el.closest("tr.item");
  const cell = item && item.previousElementSibling.querySelector("[data-cd=line][data-side=new]");
  return cell ? Number(cell.dataset.line) : null;
}"""

# The source lines of the rendered block an item follows, or None when it follows none.
BLOCK_ABOVE = """(el) => {
  const items = el.closest(".flow-items");
  const block = items && items.previousElementSibling;
  return block && block.dataset.ls ? [Number(block.dataset.ls), Number(block.dataset.le)] : null;
}"""


@pytest.fixture
def name(repo, coduck, note) -> str:
    """The name of the review of the demo repo's branch, opened before the page."""
    return coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))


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


def three_threads(repo, server, name: str) -> dict[str, str]:
    """Threads on doc.md: one current, one outdated with a place on lines 18 to 19 and one outdated without a place."""
    head = g.head(repo.worktree)
    removed = g.line_number(g.DOC, REMOVED)
    threads = {
        "current": server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status."),
        "placed": server.new_thread(name, path="doc.md", side="new", lines=(16, 16), commit=head, body=f"Which worktree?\n\n```suggestion\n{SUGGESTED}\n```"),
        "unplaced": server.new_thread(name, path="doc.md", side="old", lines=(removed, removed), commit=g.merge_base(repo.root, "main", "feature"), body="Why drop this?"),
    }
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    g.merge_into_branch(repo.worktree, "main")
    changed = g.DOC_ON_BRANCH.replace("# Field guide\n", "# Field guide\n\nVersion two of the guide.\n").replace("in its own worktree. Read", "in a worktree of its own.\nRead")
    g.commit_files(repo.worktree, {"doc.md": changed}, "Add a version line and reword the use")
    places = {which: t["place"] for which, t in ((which, server.thread(name, tid)) for which, tid in threads.items())}
    assert places == {"current": {"startLine": 24, "endLine": 25}, "placed": {"startLine": 18, "endLine": 19}, "unplaced": None}
    return threads


def show(page, server, name: str, view: str):
    """The card of doc.md in the view, and the element that holds its diff rows or its rendered text."""
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()
    section = page.locator('[data-cd=file][data-path="doc.md"]')
    if view == "side by side":
        section.locator("[data-cd=layout][data-layout=sbs]").click()
    if view == "full file":
        section.locator("[data-cd=extent][data-extent=full]").click()
    if view in ("rendered", "split"):
        section.locator(f"[data-cd=view][data-view={view}]").click()
    return section, section.locator("[data-cd=split-source]") if view == "split" else section


@pytest.mark.parametrize("view", ["unified", "side by side", "full file", "rendered", "split"])
def test_page_shows_an_outdated_thread_at_its_place(repo, server, name, page, view):
    threads = three_threads(repo, server, name)

    section, threads_in = show(page, server, name, view)

    thread = {which: threads_in.locator(f'[data-cd=thread][data-thread="{tid}"]') for which, tid in threads.items()}
    expect(thread["placed"]).to_have_attribute("data-outdated", "true")
    expect(thread["placed"]).to_contain_text("Outdated")
    expect(thread["placed"].locator("[data-cd=thread-lines]")).to_have_text("Lines 18 to 19")
    expect(thread["unplaced"].locator("[data-cd=thread-lines]")).to_have_text("Old line 16")
    expect(thread["placed"]).to_contain_text("Which worktree?")
    expect(thread["placed"].locator("[data-cd=written-on]")).to_contain_text(WRITTEN_ON)
    expect(thread["placed"]).to_contain_text(SUGGESTED)
    expect(thread["placed"].locator("[data-cd=apply]")).to_have_count(0)
    expect(thread["current"]).not_to_have_attribute("data-outdated", "true")
    on_top = threads_in.locator("[data-cd=changed-since]")
    expect(on_top.locator("[data-cd=thread]")).to_have_count(1)
    expect(on_top.locator(f'[data-cd=thread][data-thread="{threads["unplaced"]}"]')).to_have_count(1)
    expect(thread["unplaced"].locator("[data-cd=written-on]")).to_contain_text(REMOVED)
    if view == "rendered":
        assert (thread["placed"].evaluate(BLOCK_ABOVE), thread["current"].evaluate(BLOCK_ABOVE)) == ([18, 20], [24, 25])
    else:
        assert (thread["placed"].evaluate(ROW_ABOVE), thread["current"].evaluate(ROW_ABOVE)) == (19, 25)
    if view == "split":
        expect(section.locator(f'[data-cd=split-badge][data-items*="{threads["placed"]}"]')).to_have_count(1)


def test_page_shows_an_outdated_description_thread_at_its_place(repo, coduck, server, note, name, page, isolated):
    written_on = g.commit_of(sf.state_path(isolated), g.review_ref(name))
    line = g.line_number(g.DESCRIPTION, "The notes gain a fourth item.")
    tid = server.new_thread(name, path=None, side="new", lines=(line, line), commit=written_on, body="Say which item.")
    changed = g.DESCRIPTION.replace(f"# {g.TITLE}\n", f"# {g.TITLE}\n\nA first paragraph.\n").replace("a fourth item.", "a fifth item.")
    coduck.ok(repo.worktree, "describe", note(changed))

    page.goto(server.url(f"/reviews/{name}"))

    thread = page.locator(f'[data-cd=thread][data-thread="{tid}"]')
    expect(thread).to_have_attribute("data-outdated", "true")
    expect(thread.locator("[data-cd=written-on]")).to_contain_text("The notes gain a fourth item.")
    expect(thread.locator("[data-cd=thread-lines]")).to_have_text(f"Line {line + 2}")
    expect(page.locator("[data-cd=changed-since]")).to_have_count(0)
    assert thread.evaluate(BLOCK_ABOVE) == [line + 2, line + 2]


LONG = "".join(f"Line {n}.\n" for n in range(1, 41))


def test_page_opens_the_fold_that_holds_a_place_as_it_opens_one_that_holds_a_current_thread(repo, server, name, page):
    g.commit_on_main(repo, {"long.txt": LONG}, "Add a long file")
    g.merge_into_branch(repo.worktree, "main")
    g.commit_files(repo.worktree, {"long.txt": LONG.replace("Line 10.", "Line ten.").replace("Line 35.", "Line thirty five.")}, "Spell two numbers")
    head = g.head(repo.worktree)
    placed = server.new_thread(name, path="long.txt", side="new", lines=(10, 10), commit=head, body="Why spell it?")
    current = server.new_thread(name, path="long.txt", side="new", lines=(40, 40), commit=head, body="The last line.")
    g.commit_files(repo.worktree, {"long.txt": LONG.replace("Line 35.", "Line thirty five.")}, "Take back line ten")
    assert server.thread(name, placed)["place"] == {"startLine": 10, "endLine": 10}

    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()

    section = page.locator('[data-cd=file][data-path="long.txt"]')
    thread = {which: section.locator(f'[data-cd=thread][data-thread="{tid}"]') for which, tid in (("placed", placed), ("current", current))}
    expect(thread["placed"]).to_have_attribute("data-outdated", "true")
    expect(section.locator("[data-cd=changed-since]")).to_have_count(0)
    expect(section.locator("[data-cd=not-shown]")).to_have_count(0)
    assert (thread["placed"].evaluate(ROW_ABOVE), thread["current"].evaluate(ROW_ABOVE)) == (10, 40)


def test_page_lists_a_placed_thread_in_the_card_of_a_file_without_changed_lines(repo, server, name, page):
    head = g.head(repo.worktree)
    on_mean = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body="Is mean needed?")
    on_delta = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?")
    (repo.worktree / "calc.py").chmod(0o755)
    g.commit_files(repo.worktree, {"calc.py": g.CALC, "notes.txt": g.NOTES}, "Drop the mean and delta, and make the calculator executable")
    assert [server.thread(name, tid)["place"] for tid in (on_mean, on_delta)] == [{"startLine": 9, "endLine": 9}, {"startLine": 3, "endLine": 3}]

    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()

    calc = page.locator('[data-cd=file][data-path="calc.py"]')
    expect(calc).to_contain_text("No lines changed.")
    thread = {which: page.locator(f'[data-cd=file][data-path="{path}"] [data-cd=thread][data-thread="{tid}"]') for which, path, tid in (("mean", "calc.py", on_mean), ("delta", "notes.txt", on_delta))}
    expect(thread["delta"]).to_be_visible()
    assert (thread["mean"].evaluate(ROW_ABOVE), thread["delta"].evaluate(ROW_ABOVE)) == (9, 3)
