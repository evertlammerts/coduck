"""Rule 62: a comment being written follows its lines as a posted thread does, driven through the data-cd hooks."""

from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import statefixtures as sf

expect.set_options(timeout=10_000)

TROUBLESHOOTING = (21, 22)
LAST = "and exits with a status other than zero."
INSTALL = "Install the tool and run it once."
FOURTH = "The notes gain a fourth item."
ABOVE = ("# Field guide\n", "# Field guide\n\nVersion two of the guide.\n")
SPLIT = ("in its own worktree. Read", "in its own worktree.\nRead")
TYPED = "Say which status it exits with."
CARET = (4, 9)

# The new side line of the diff row an item follows, past the other items after that row, or None.
ROW_ABOVE = """(el) => {
  let row = el.closest("tr.item");
  while (row && row.matches("tr.item")) row = row.previousElementSibling;
  const cell = row && row.querySelector("[data-cd=line][data-side=new]");
  return cell ? Number(cell.dataset.line) : null;
}"""

# The source lines of the rendered block an item follows, or None when it follows none.
BLOCK_ABOVE = """(el) => {
  const items = el.closest(".flow-items");
  const block = items && items.previousElementSibling;
  return block && block.dataset.ls ? [Number(block.dataset.ls), Number(block.dataset.le)] : null;
}"""

# Records, at every change of the page, each place the composer of the key is drawn where it does not follow a row
# or a block that holds the text: so a composer that left its lines for a moment, even to come back, is seen.
WATCH = """([key, text]) => {
  window.cdLeft = [];
  const check = () => {
    const boxes = document.querySelectorAll(`.composer[data-key="${key}"]`);
    if (!boxes.length) window.cdLeft.push("not drawn");
    for (const box of boxes) {
      if (box.closest("[data-cd=changed-since]")) {
        window.cdLeft.push("under the heading");
        continue;
      }
      let at = box.closest("tr.item, .flow-items");
      if (at && at.matches("tr.item")) while (at && at.matches("tr.item")) at = at.previousElementSibling;
      else at = at && at.previousElementSibling;
      const shown = at ? at.textContent : "";
      if (!shown.includes(text)) window.cdLeft.push(`beside ${JSON.stringify(shown.trim().slice(0, 60))}`);
    }
  };
  new MutationObserver(check).observe(document.body, { childList: true, subtree: true, characterData: true });
}"""

SELECTION = "(ta) => [ta.selectionStart, ta.selectionEnd]"


@pytest.fixture
def name(repo, coduck, note) -> str:
    """The name of the review of the demo repo's branch, opened before the page."""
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


def rewritten(text: str, *changes: tuple[str, str]) -> str:
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def open_files(page, server, name: str) -> None:
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()


def card(page, path: str):
    return page.locator(f'[data-cd=file][data-path="{path}"]')


def type_with_caret(textarea) -> None:
    textarea.fill(TYPED)
    textarea.evaluate("(ta, [start, end]) => { ta.focus(); ta.setSelectionRange(start, end); }", list(CARET))


def expect_kept(textarea) -> None:
    expect(textarea).to_have_value(TYPED)
    expect(textarea).to_be_focused()
    assert textarea.evaluate(SELECTION) == list(CARET)


def wait_for(page, check, timeout: float = 10) -> None:
    for _ in range(int(timeout * 10)):
        if check():
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"not true within {timeout} seconds")


def places_asked(page) -> list[dict]:
    asked: list[dict] = []
    page.on("request", lambda request: asked.append(parse_qs(urlsplit(request.url).query)) if urlsplit(request.url).path.endswith("/place") else None)
    return asked


def test_a_comment_being_written_follows_its_lines(repo, server, name, page, isolated):
    first = g.head(repo.worktree)
    open_files(page, server, name)
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    doc = card(page, "doc.md")
    doc.locator(f'[data-cd=line][data-side=new][data-line="{TROUBLESHOOTING[0]}"]').click()
    doc.locator(f'[data-cd=line][data-side=new][data-line="{TROUBLESHOOTING[1]}"]').click(modifiers=["Shift"])
    composer = doc.locator("[data-cd=composer]")
    expect(composer).to_contain_text(f"Lines 21 to 22 at {first[:7]}")
    type_with_caret(composer.locator("textarea"))
    page.evaluate(WATCH, ['new:doc.md', LAST])
    held = []
    page.route(lambda url: urlsplit(url).path.endswith("/place"), lambda route: route.continue_() if held else held.append(route))

    second = g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
    # The answer is held for a moment, so that a page that drew the composer before it had the answer would show it.
    wait_for(page, lambda: held or "A new first line." in doc.inner_text())
    page.wait_for_timeout(300)
    for route in held:
        route.continue_()

    expect(doc).to_contain_text("A new first line.")
    expect(composer).to_contain_text(f"Lines 22 to 23 at {second[:7]}")
    assert (page.evaluate("() => window.cdLeft"), composer.evaluate(ROW_ABOVE)) == ([], 23)
    expect_kept(composer.locator("textarea"))
    composer.locator("[data-cd=composer-submit]").click()

    thread = doc.locator("[data-cd=thread]")
    expect(thread).to_contain_text(TYPED)
    expect(thread).to_have_attribute("data-line", "23")
    expect(thread).not_to_have_attribute("data-outdated", "true")
    assert thread.evaluate(ROW_ABOVE) == 23
    review = g.read_review(sf.state_path(isolated), name)
    tid = review.thread_with(TYPED)
    assert review.threads[tid][0]["anchor"] == {"path": "doc.md", "side": "new", "startLine": 22, "endLine": 23, "commit": second}
    posted = server.thread(name, tid)
    assert (posted["outdated"], posted["position"]) == (False, {"startLine": 22, "endLine": 23})


def test_a_comment_being_written_on_changed_lines_sits_where_a_thread_would(repo, server, name, page):
    first = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=(16, 16), commit=first, body="Which worktree?")
    open_files(page, server, name)
    doc, notes = card(page, "doc.md"), card(page, "notes.txt")
    doc.locator('[data-cd=line][data-side=new][data-line="16"]').click()
    doc.locator("[data-cd=composer] textarea").fill("On the use.")
    notes.locator('[data-cd=line][data-side=new][data-line="4"]').click()
    notes.locator("[data-cd=composer] textarea").fill("On delta.")

    g.commit_files(repo.worktree, {"doc.md": rewritten(g.DOC_ON_BRANCH, ABOVE, SPLIT), "notes.txt": None}, "Split a sentence and drop the notes")

    expect(doc).to_contain_text("Version two of the guide.")
    thread = doc.locator(f'[data-cd=thread][data-thread="{tid}"]')
    expect(thread.locator("[data-cd=thread-lines]")).to_have_text("Lines 18 to 19")
    on_use = doc.locator("[data-cd=composer]")
    expect(on_use.locator("textarea")).to_have_value("On the use.")
    expect(doc.locator("[data-cd=changed-since]")).to_have_count(0)
    assert (on_use.evaluate(ROW_ABOVE), thread.evaluate(ROW_ABOVE)) == (19, 19)
    on_delta = notes.locator("[data-cd=changed-since] [data-cd=composer]")
    expect(on_delta.locator("textarea")).to_have_value("On delta.")


VIEWS = ["full file", "rendered", "split", "description"]


@pytest.mark.parametrize("view", VIEWS)
def test_a_comment_being_written_follows_in_every_view(repo, coduck, server, note, name, page, isolated, view):
    first = g.head(repo.worktree)
    page.goto(server.url(f"/reviews/{name}"))
    if view == "description":
        scope = page.locator(".desc-inner")
        line = g.line_number(g.DESCRIPTION, FOURTH)
        scope.locator("p", has_text=FOURTH).hover()
        scope.locator(".hovertool [data-act=block-comment]").click()
        quoted = f"Line {line} at {server.review(name)['descriptionBlob'][:7]}"
    else:
        page.locator("[data-cd=tab][data-tab=files]").click()
        doc = card(page, "doc.md")
        line = g.line_number(g.DOC_ON_BRANCH, INSTALL)
        if view == "full file":
            doc.locator("[data-cd=extent][data-extent=full]").click()
        else:
            doc.locator(f"[data-cd=view][data-view={view}]").click()
        scope = doc.locator("[data-cd=split-source]") if view == "split" else doc
        if view == "rendered":
            scope.locator(".ren-inner p", has_text=INSTALL).hover()
            scope.locator(".hovertool [data-act=block-comment]").click()
        else:
            scope.locator(f'[data-cd=line][data-side=new][data-line="{line}"]').click()
            scope.locator(f'[data-cd=line][data-side=new][data-line="{line + 1}"]').click(modifiers=["Shift"])
        quoted = f"Lines {line} to {line + 1} at {first[:7]}"
    composer = scope.locator("[data-cd=composer]")
    expect(composer).to_contain_text(quoted)
    type_with_caret(composer.locator("textarea"))

    if view == "description":
        coduck.ok(repo.worktree, "review", "text", note(rewritten(g.DESCRIPTION, (f"# {g.TITLE}\n", f"# {g.TITLE}\n\nA first paragraph.\n"))))
        expect(scope).to_contain_text("A first paragraph.")
        quoted = f"Line {line + 2} at {server.review(name)['descriptionBlob'][:7]}"
    else:
        g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
        expect(card(page, "doc.md")).to_contain_text("A new first line.")
        quoted = f"Lines {line + 1} to {line + 2} at {g.head(repo.worktree)[:7]}"

    expect(composer).to_contain_text(quoted)
    if view == "description":
        assert composer.evaluate(BLOCK_ABOVE) == [line + 2, line + 2]
    elif view == "rendered":
        assert composer.evaluate(BLOCK_ABOVE) == [line + 1, line + 2]
    else:
        assert composer.evaluate(ROW_ABOVE) == line + 2
    expect_kept(composer.locator("textarea"))


@pytest.mark.parametrize("view", ["diff", "rendered"])
def test_a_draft_on_changed_lines_sits_at_its_place(repo, server, name, page, view):
    first = g.head(repo.worktree)
    did = server.act_ok(name, "scratch", "thread", anchor=server.anchor("doc.md", "new", (16, 16), first), body="Which worktree?").json["id"]
    g.commit_files(repo.worktree, {"doc.md": rewritten(g.DOC_ON_BRANCH, ABOVE, SPLIT)}, "Split a sentence")
    assert [(d["position"], d["place"]) for d in server.drafts(name)] == [(None, {"startLine": 18, "endLine": 19})]
    open_files(page, server, name)
    doc = card(page, "doc.md")
    if view == "rendered":
        doc.locator("[data-cd=view][data-view=rendered]").click()

    draft = doc.locator(f'[data-cd=draft][data-draft="{did}"]')
    expect(draft).to_contain_text("Which worktree?")
    expect(draft.locator(".th-loc")).to_have_text("Lines 18 to 19")
    expect(draft).to_contain_text(f"New thread on line 16 at {first[:7]}, which have changed since")
    expect(doc.locator("[data-cd=changed-since]")).to_have_count(0)
    if view == "rendered":
        assert draft.evaluate(BLOCK_ABOVE) == [18, 20]
    else:
        assert draft.evaluate(ROW_ABOVE) == 19


def test_a_comment_being_written_asks_once_per_composer_and_head(repo, coduck, server, note, name, page):
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(1, 1), commit=head, body="Why alpha?")
    asked = places_asked(page)
    page.goto(server.url(f"/reviews/{name}"))
    desc = page.locator(".desc-inner")
    desc.locator("p", has_text=FOURTH).hover()
    desc.locator(".hovertool [data-act=block-comment]").click()
    desc.locator("[data-cd=composer] textarea").fill("On the notes.")
    page.locator("[data-cd=tab][data-tab=files]").click()
    doc = card(page, "doc.md")
    doc.locator(f'[data-cd=line][data-side=new][data-line="{TROUBLESHOOTING[1]}"]').click()
    doc.locator("[data-cd=composer] textarea").fill("On the status.")
    thread = page.locator(f'[data-cd=thread][data-thread="{tid}"]')

    coduck.ok(repo.worktree, "review", "reply", tid, note("Alpha comes first."))
    expect(thread).to_contain_text("Alpha comes first.")
    after_reply = len(asked)
    g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
    expect(doc).to_contain_text("A new first line.")
    expect(doc.locator("[data-cd=composer] textarea")).to_have_value("On the status.")
    after_commit = [("path" in query, query["startLine"]) for query in asked]
    coduck.ok(repo.worktree, "review", "reply", tid, note("And beta second."))
    expect(thread).to_contain_text("And beta second.")
    after_second_reply = len(asked)
    coduck.ok(repo.worktree, "review", "text", note(rewritten(g.DESCRIPTION, (f"# {g.TITLE}\n", f"# {g.TITLE}\n\nA first paragraph.\n"))))
    page.locator("[data-cd=tab][data-tab=overview]").click()
    expect(desc).to_contain_text("A first paragraph.")
    expect(desc.locator("[data-cd=composer] textarea")).to_have_value("On the notes.")

    assert (after_reply, after_commit, after_second_reply) == (0, [(True, ["22"])], 1)
    assert [("path" in query, query["startLine"]) for query in asked] == [(True, ["22"]), (False, [str(g.line_number(g.DESCRIPTION, FOURTH))])]
    assert desc.locator("[data-cd=composer]").evaluate(BLOCK_ABOVE) == [g.line_number(g.DESCRIPTION, FOURTH) + 2] * 2


MARKED = """(card) => [...card.querySelectorAll("tr.ln.sel [data-cd=line][data-side=new]")].map((el) => Number(el.dataset.line))"""


def test_a_shift_click_widens_a_comment_being_written_from_where_it_sits(repo, server, name, page):
    open_files(page, server, name)
    doc = card(page, "doc.md")
    doc.locator('[data-cd=line][data-side=new][data-line="21"]').click()
    composer = doc.locator("[data-cd=composer]")
    composer.locator("textarea").fill(TYPED)
    g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
    moved = g.head(repo.worktree)
    expect(doc).to_contain_text("A new first line.")
    assert (composer.evaluate(ROW_ABOVE), doc.evaluate(MARKED)) == (22, [22])

    doc.locator('[data-cd=line][data-side=new][data-line="23"]').click(modifiers=["Shift"])

    expect(composer).to_contain_text(f"Lines 22 to 23 at {moved[:7]}")
    expect(composer.locator("textarea")).to_have_value(TYPED)
    assert (composer.evaluate(ROW_ABOVE), doc.evaluate(MARKED)) == (23, [22, 23])
    g.commit_files(repo.worktree, {"doc.md": ("A new first line.\n" + g.DOC_ON_BRANCH).replace(LAST, "and exits, with a status other than zero.")}, "Reword a line")
    changed = g.head(repo.worktree)
    expect(doc).to_contain_text("and exits, with a status")
    expect(doc.locator("[data-cd=changed-since]")).to_have_count(0)
    assert (composer.evaluate(ROW_ABOVE), doc.evaluate(MARKED)) == (23, [])
    doc.locator('[data-cd=line][data-side=new][data-line="20"]').click(modifiers=["Shift"])
    expect(composer).to_contain_text(f"Line 20 at {changed[:7]}")
    expect(composer.locator("textarea")).to_have_value(TYPED)


@pytest.mark.parametrize("change", ["two commits", "a describe and a reply"])
def test_a_comment_being_written_stays_through_two_quick_changes(repo, coduck, server, note, name, page, change):
    page.goto(server.url(f"/reviews/{name}"))
    if change == "two commits":
        page.locator("[data-cd=tab][data-tab=files]").click()
        scope = card(page, "doc.md")
        scope.locator(f'[data-cd=line][data-side=new][data-line="{TROUBLESHOOTING[0]}"]').click()
        scope.locator(f'[data-cd=line][data-side=new][data-line="{TROUBLESHOOTING[1]}"]').click(modifiers=["Shift"])
        key, last = "new:doc.md", LAST
    else:
        scope = page.locator(".desc-inner")
        scope.locator("p", has_text=FOURTH).hover()
        scope.locator(".hovertool [data-act=block-comment]").click()
        key, last = "new:", FOURTH
    composer = scope.locator("[data-cd=composer]")
    type_with_caret(composer.locator("textarea"))
    page.evaluate(WATCH, [key, last])
    held = []
    page.route(lambda url: urlsplit(url).path.endswith("/place"), lambda route: route.continue_() if held else held.append(route))

    # The second change lands while the answer for the first is on its way.
    if change == "two commits":
        g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
        wait_for(page, lambda: held)
        g.commit_files(repo.worktree, {"doc.md": "A second new line.\nA new first line.\n" + g.DOC_ON_BRANCH}, "Add a second line")
    else:
        coduck.ok(repo.worktree, "review", "text", note(rewritten(g.DESCRIPTION, (f"# {g.TITLE}\n", f"# {g.TITLE}\n\nA first paragraph.\n"))))
        wait_for(page, lambda: held)
        coduck.ok(repo.worktree, "review", "reply", "conversation", note("Described it better."))
    held[0].continue_()

    if change == "two commits":
        expect(scope).to_contain_text("A second new line.")
        expect(composer).to_contain_text(f"Lines 23 to 24 at {g.head(repo.worktree)[:7]}")
        assert composer.evaluate(ROW_ABOVE) == 24
    else:
        expect(page.locator(".timeline")).to_contain_text("Described it better.")
        line = g.line_number(g.DESCRIPTION, FOURTH) + 2
        expect(composer).to_contain_text(f"Line {line} at")
        assert composer.evaluate(BLOCK_ABOVE) == [line, line]
    assert page.evaluate("() => window.cdLeft") == []
    expect_kept(composer.locator("textarea"))


def test_a_late_answer_for_an_older_read_changes_nothing(repo, server, name, page):
    head = g.head(repo.worktree)
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("notes.txt", "new", (2, 2), head), body="Saved on beta.")
    open_files(page, server, name)
    notes = card(page, "notes.txt")
    notes.locator("[data-cd=draft] [data-act=draft-edit]").click()
    notes.locator("[data-cd=draft] textarea").fill("Changed on beta.")
    versions: list = []
    released: list = []
    page.route(f"**/api/reviews/{name}/version", lambda route: route.continue_() if released else versions.append(route))
    wait_for(page, lambda: versions)
    late: list = []
    # The first answer is read from the server at once and handed to the page only after a later read is shown.
    page.route(lambda url: urlsplit(url).path.endswith("/place"), lambda route: route.continue_() if late else late.append((route, route.fetch())))

    g.commit_files(repo.worktree, {"notes.txt": "zero\n" + g.NOTES_ON_BRANCH}, "Put a line above the notes")
    for draft in server.drafts(name):
        server.delete(f"/api/reviews/{name}/drafts/{draft['id']}").expect_ok()
    released.append(True)
    for route in versions:
        route.continue_()
    kept = notes.locator('.composer[data-key^="kept:"]')
    expect(kept.locator("textarea")).to_have_value("Changed on beta.")
    wait_for(page, lambda: late)
    g.commit_files(repo.worktree, {"notes.txt": "minus one\nzero\n" + g.NOTES_ON_BRANCH}, "Put another line above the notes")
    expect(notes).to_contain_text("minus one")
    expect(kept).to_contain_text(f"Line 4 at {g.head(repo.worktree)[:7]}")
    route, answer = late[0]
    route.fulfill(response=answer)
    page.wait_for_timeout(300)
    page.locator("[data-cd=mode] [data-mode=direct]").click()

    expect(page.locator("#toast")).to_contain_text("Direct mode")
    expect(notes.locator('[data-cd=changed-since] .composer[data-key^="kept:"]')).to_have_count(0)
    assert kept.evaluate(ROW_ABOVE) == 4
    expect(kept.locator("textarea")).to_have_value("Changed on beta.")


def test_a_comment_written_across_a_rebase_is_posted_on_the_head(repo, server, name, page, isolated):
    first = g.head(repo.worktree)
    open_files(page, server, name)
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    doc = card(page, "doc.md")
    doc.locator(f'[data-cd=line][data-side=new][data-line="{TROUBLESHOOTING[0]}"]').click()
    doc.locator(f'[data-cd=line][data-side=new][data-line="{TROUBLESHOOTING[1]}"]').click(modifiers=["Shift"])
    composer = doc.locator("[data-cd=composer]")
    composer.locator("textarea").fill("Written across a rebase.")

    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add a file on main")
    rebased = g.rebase(repo.worktree)
    assert not g.is_ancestor(repo.root, first, rebased)

    expect(composer).to_contain_text(f"Lines 21 to 22 at {rebased[:7]}")
    composer.locator("[data-cd=composer-submit]").click()
    thread = doc.locator("[data-cd=thread]")
    expect(thread).to_contain_text("Written across a rebase.")
    expect(thread).not_to_have_attribute("data-outdated", "true")
    review = g.read_review(sf.state_path(isolated), name)
    anchor = review.threads[review.thread_with("Written across a rebase.")][0]["anchor"]
    assert anchor == {"path": "doc.md", "side": "new", "startLine": 21, "endLine": 22, "commit": rebased}


def test_a_failed_place_request_holds_no_read_back(repo, server, name, page):
    open_files(page, server, name)
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    doc, notes = card(page, "doc.md"), card(page, "notes.txt")
    doc.locator('[data-cd=line][data-side=new][data-line="21"]').click()
    composer = doc.locator("[data-cd=composer]")
    composer.locator("textarea").fill(TYPED)
    failing = [True]
    page.route(
        lambda url: urlsplit(url).path.endswith("/place"),
        lambda route: route.fulfill(status=500, content_type="application/json", body='{"error": "down for a moment"}') if failing else route.continue_(),
    )

    g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
    expect(doc).to_contain_text("A new first line.")
    expect(doc.locator("[data-cd=changed-since] [data-cd=composer] textarea")).to_have_value(TYPED)
    notes.locator('[data-cd=line][data-side=new][data-line="4"]').click()
    notes.locator("[data-cd=composer] textarea").fill("Why delta?")
    notes.locator("[data-cd=composer-submit]").click()
    expect(notes.locator("[data-cd=thread]")).to_contain_text("Why delta?")

    failing.clear()
    expect(doc.locator("[data-cd=changed-since]")).to_have_count(0)
    assert composer.evaluate(ROW_ABOVE) == 22
    expect(composer).to_contain_text(f"Line 22 at {g.head(repo.worktree)[:7]}")
    expect(composer.locator("textarea")).to_have_value(TYPED)


def test_a_shift_click_widens_only_a_comment_that_has_a_position(repo, server, name, page, isolated):
    g.commit_on_main(repo, {"five.txt": "one\ntwo\nthree\nfour\nfive\n"}, "Add five lines")
    g.merge_into_branch(repo.worktree, "main")
    g.commit_files(repo.worktree, {"five.txt": "one\nthree\nfive\n"}, "Drop two and four")
    base = g.merge_base(repo.root, "main", "feature")
    open_files(page, server, name)
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    five = card(page, "five.txt")
    five.locator('[data-cd=line][data-side=old][data-line="2"]').click()
    composer = five.locator("[data-cd=composer]")
    expect(composer).to_contain_text(f"Old line 2 at {base[:7]}")
    composer.locator("textarea").fill("On the old lines.")

    g.commit_files(repo.worktree, {"five.txt": "one\ntwo\nthree\nfive\n"}, "Bring two back")
    expect(five.locator('[data-cd=line][data-side=old][data-line="2"]')).to_have_count(0)
    expect(five.locator("[data-cd=changed-since] [data-cd=composer]")).to_have_count(1)
    assert g.merge_base(repo.root, "main", "feature") == base
    five.locator('[data-cd=line][data-side=old][data-line="4"]').click(modifiers=["Shift"])

    expect(composer).to_contain_text(f"Old line 4 at {base[:7]}")
    expect(composer.locator("textarea")).to_have_value("On the old lines.")
    composer.locator("[data-cd=composer-submit]").click()
    expect(five.locator("[data-cd=thread]")).to_contain_text("On the old lines.")
    review = g.read_review(sf.state_path(isolated), name)
    assert review.threads[review.thread_with("On the old lines.")][0]["anchor"] == {"path": "five.txt", "side": "old", "startLine": 4, "endLine": 4, "commit": base}
