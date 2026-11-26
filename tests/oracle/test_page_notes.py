"""Rule 56 in the page: the notes beside the description, the dialog that adds and changes one, removing one, the fold
of a long note, the newest note on the list's row with the links of its Markdown, and a note written at once in
scratch mode, driven through the page's data-rl test hooks."""

import json
import re
import struct
import time
import zlib

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
from conftest import REVIEWER

SESSION = "notes-worker"
PULL_REQUEST = "Pull request owner/demo#7, its run at https://example.invalid/runs/42."
WAITS = "Waits for review demo/2, which this branch is stacked on."
LINKS = "(found) => found.map((a) => [a.textContent, a.getAttribute('href'), a.target])"
EXPECTED_LINKS = [["owner/demo#7", "https://github.com/owner/demo/issues/7", "_blank"], ["https://example.invalid/runs/42", "https://example.invalid/runs/42", "_blank"]]
FOLLOWS = "([first, then]) => Boolean(first.compareDocumentPosition(then) & Node.DOCUMENT_POSITION_FOLLOWING)"

expect.set_options(timeout=10_000)


@pytest.fixture
def page():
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


def until(check, timeout: float = 10):
    deadline = time.monotonic() + timeout
    while not (value := check()):
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        time.sleep(0.1)
    return value


def pumped(page, check, timeout: float = 10) -> None:
    """Waits until check holds while letting the page run, so that its routed requests reach their handlers."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        page.wait_for_timeout(100)


def row(page, review: str):
    return page.locator(f'[data-rl=row][data-review="{review}"]')


def card(page, nid: str):
    return page.locator(f'[data-rl=note][data-note="{nid}"]')


def stored(repo, number: int = 1) -> dict[str, dict]:
    files = g.read_review(repo.root, number).files
    return {path.removeprefix("notes/").removesuffix(".json"): json.loads(text) for path, text in files.items() if path.startswith("notes/")}


def add_note(server, repo, text: str, number: int = 1) -> str:
    return server.post(f"/api/reviews/{repo.name}/{number}/notes", {"text": text}).expect_ok().json["note"]


def agent_note(redline, repo, note, text: str) -> str:
    return redline.ok(repo.worktree, "-n", SESSION, "note", note(text)).out.split()[2]


def nowhere_else(page, server) -> None:
    """Answers every request for another site in the page's browser with a page of its own, so a link opens without
    the network."""
    page.context.route(lambda url: not url.startswith(server.url("/")), lambda route: route.fulfill(status=200, content_type="text/plain", body="another site"))


def opened_by(page, link) -> str:
    """The address of the tab that a click on the link opens."""
    with page.context.expect_page() as opened:
        link.click()
    opened.value.wait_for_load_state()
    return opened.value.url


def test_page_shows_notes_beside_the_description(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    notes = page.locator("[data-rl=notes]")
    page.goto(server.url(f"/r/{repo.name}/1"))

    expect(notes).to_contain_text("None yet")
    expect(notes.locator("[data-rl=note]")).to_have_count(0)

    first = agent_note(redline, repo, note, PULL_REQUEST)
    g.wait_past(g.committer_time(repo.root, "refs/redline/1"))
    marked = """<b>"Tom & Jerry's"</b> **landed** in owner/demo#8"""
    second = add_note(server, repo, marked)
    server.put(f"/api/reviews/{repo.name}/1/notes/{first}", {"text": PULL_REQUEST + "\n\nIt is merged."}).expect_ok()

    expect(notes.locator("[data-rl=note]")).to_have_count(2)
    assert notes.locator("[data-rl=note]").evaluate_all("(found) => found.map((c) => c.dataset.note)") == [first, second]
    expect(notes).to_contain_text("Nobody answers a note")
    assert page.evaluate(FOLLOWS, [notes.element_handle(), page.locator(".ov-side [data-act=open-post]").element_handle()])
    assert card(page, first).locator(".nt-body a").evaluate_all(LINKS) == EXPECTED_LINKS
    expect(card(page, first)).to_contain_text("It is merged.")
    expect(card(page, first).locator("[data-rl=note-by]")).to_contain_text(f"{REVIEWER}, changed")
    expect(card(page, second).locator("[data-rl=note-by]")).to_contain_text(REVIEWER)
    expect(card(page, second).locator("[data-rl=note-by]")).not_to_contain_text("changed")
    expect(card(page, second).locator(".nt-body")).to_contain_text("""<b>"Tom & Jerry's"</b> landed in owner/demo#8""")
    expect(card(page, second).locator(".nt-body b")).to_have_count(0)
    expect(card(page, second).locator(".nt-body strong")).to_have_text("landed")
    expect(page.locator("[data-rl=note] [data-act=reply], [data-rl=note] [data-act=resolve], [data-rl=note] .av")).to_have_count(0)

    page.locator("[data-rl=tab][data-tab=files]").click()

    expect(page.locator("[data-rl=file]").first).to_be_visible()
    expect(page.locator("[data-rl=notes], [data-rl=note]")).to_have_count(0)


def test_reviewer_adds_changes_and_removes_a_note(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    theirs = agent_note(redline, repo, note, WAITS)
    editor = page.locator("[data-rl=note-editor]")
    text = editor.locator("[data-rl=note-text]")
    save = editor.locator("[data-rl=note-save]")
    page.goto(server.url(f"/r/{repo.name}/1"))

    page.locator("[data-rl=note-add]").click()

    expect(editor).to_be_visible()
    expect(text).to_be_focused()
    expect(save).to_be_disabled()

    text.fill("x" * 10_001)
    save.click()

    expect(editor.locator("[data-rl=note-error]")).to_contain_text("10000")
    expect(text).to_have_value("x" * 10_001)

    text.fill(PULL_REQUEST)

    assert editor.locator("[data-rl=note-preview] a").evaluate_all(LINKS) == EXPECTED_LINKS
    expect(save).to_have_text("Save note")

    save.click()

    expect(editor).to_have_count(0)
    mine = until(lambda: [nid for nid, n in stored(repo).items() if n["text"] == PULL_REQUEST])[0]
    assert {k: v for k, v in stored(repo)[mine].items() if k != "at"} == {"author": REVIEWER, "role": "reviewer", "text": PULL_REQUEST, "seq": 2}
    expect(card(page, mine)).to_contain_text("owner/demo#7")

    card(page, theirs).locator("[data-rl=note-edit]").click()

    expect(text).to_have_value(WAITS)

    text.fill(WAITS + " It landed.")
    save.click()

    expect(card(page, theirs)).to_contain_text("It landed.")
    changed = stored(repo)[theirs]
    assert (changed["author"], changed["changedBy"], changed["changedRole"], changed["text"]) == (SESSION, REVIEWER, "reviewer", WAITS + " It landed.")

    card(page, mine).locator("[data-rl=note-remove]").click()

    expect(card(page, mine)).to_contain_text("Remove the note for both sides?")

    card(page, mine).locator("[data-rl=note-remove-keep]").click()

    expect(card(page, mine).locator("[data-rl=note-remove-confirm]")).to_have_count(0)
    assert mine in stored(repo)

    card(page, mine).locator("[data-rl=note-remove]").click()
    card(page, mine).locator("[data-rl=note-remove-confirm]").click()

    expect(card(page, mine)).to_have_count(0)
    assert list(stored(repo)) == [theirs]

    page.locator("[data-rl=note-add]").click()
    text.fill("Typed and dropped.")
    page.keyboard.press("Escape")

    expect(editor).to_have_count(0)
    assert list(stored(repo)) == [theirs]


def test_a_long_note_folds(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    long = add_note(server, repo, "\n\n".join(f"Paragraph {n} of a long note." for n in range(1, 21)))
    short = add_note(server, repo, WAITS)
    page.goto(server.url(f"/r/{repo.name}/1"))
    body = card(page, long).locator(".nt-body")
    more = card(page, long).locator("[data-rl=note-more]")

    expect(more).to_be_visible()
    expect(more).to_have_text("Show all")
    expect(card(page, short).locator("[data-rl=note-more]")).to_be_hidden()
    folded = body.bounding_box()["height"]
    assert folded < 200, folded

    more.click()

    expect(more).to_have_text("Show less")
    expect(body).to_contain_text("Paragraph 20 of a long note.")
    assert body.bounding_box()["height"] > 2 * folded


def test_a_row_shows_the_newest_notes_first_line(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(second, "open", note("# Add second\n"))
    older = agent_note(redline, repo, note, f"# {WAITS}\n\nA second paragraph.")
    g.wait_past(g.committer_time(repo.root, "refs/redline/1"))
    add_note(server, repo, f"{PULL_REQUEST}\nAnd a second line.")
    nowhere_else(page, server)
    line = row(page, "demo/1").locator("[data-rl=row-note]")

    page.goto(server.url("/"))

    expect(line).to_contain_text(PULL_REQUEST)
    expect(line).not_to_contain_text("And a second line.")
    expect(line).to_contain_text("1 more note")
    assert line.locator("a").evaluate_all(LINKS) == EXPECTED_LINKS
    expect(row(page, "demo/2").locator("[data-rl=row-note]")).to_have_count(0)
    assert opened_by(page, line.locator("a").first) == "https://github.com/owner/demo/issues/7"
    page.wait_for_timeout(500)
    assert page.url == server.url("/")

    g.wait_past(g.committer_time(repo.root, "refs/redline/1"))
    server.put(f"/api/reviews/{repo.name}/1/notes/{older}", {"text": f"# {WAITS} It landed.\n\nA second paragraph."}).expect_ok()
    page.reload()

    expect(line).to_contain_text(f"{WAITS} It landed.")
    expect(line).not_to_contain_text("#")
    expect(line).not_to_contain_text("A second paragraph.")


def test_a_note_is_written_at_once_in_scratch_mode(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    editor = page.locator("[data-rl=note-editor]")
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(page.locator("[data-rl=mode] [data-mode=scratch]")).to_have_class(re.compile(r"\bon\b"))
    before = g.commit_of(repo.root, "refs/redline/1")

    page.locator("[data-rl=note-add]").click()
    editor.locator("[data-rl=note-text]").fill(WAITS)
    editor.locator("[data-rl=note-save]").click()

    nid = until(lambda: list(stored(repo)))[0]
    assert g.commit_info(repo.root, "refs/redline/1").parents == [before]
    assert server.drafts(repo.name, 1) == []
    expect(page.locator("[data-rl=post-all] .post-n")).to_have_text("0")

    card(page, nid).locator("[data-rl=note-remove]").click()
    card(page, nid).locator("[data-rl=note-remove-confirm]").click()

    until(lambda: stored(repo) == {})
    assert server.drafts(repo.name, 1) == []

    server.done(repo.name, 1).expect_ok()
    expect(page.locator(".prhead .state")).to_have_text("Done")
    page.locator("[data-rl=note-add]").click()
    editor.locator("[data-rl=note-text]").fill(PULL_REQUEST)
    editor.locator("[data-rl=note-save]").click()

    until(lambda: [n["text"] for n in stored(repo).values()] == [PULL_REQUEST])
    assert g.read_review(repo.root, 1).review["state"] == "done"


def test_a_rows_note_links_files_of_its_review_and_keeps_its_references(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    add_note(server, repo, "The [guide](doc.md) and the [PR][pr].\n\n[pr]: https://example.invalid/7\n")
    line = row(page, "demo/1").locator("[data-rl=row-note]")

    page.goto(server.url("/"))

    expect(line.locator("a")).to_have_count(2)
    assert line.locator("a").evaluate_all(LINKS) == [["guide", "/r/demo/1/blob/doc.md", ""], ["PR", "https://example.invalid/7", "_blank"]]

    line.locator("a", has_text="guide").click()

    expect(page).to_have_url(server.url("/r/demo/1/blob/doc.md"))
    expect(page.locator("[data-rl=tab][data-tab=files]")).to_have_class(re.compile(r"\bon\b"))
    expect(page.locator('[data-rl=file][data-path="doc.md"]')).to_have_count(1)


def test_the_editor_keeps_its_controls_in_view_for_a_long_note(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    long = "\n\n".join(f"Paragraph {n}." for n in range(1, 101))
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=note-add]").click()
    editor = page.locator("[data-rl=note-editor]")

    editor.locator("[data-rl=note-text]").fill(long)

    expect(editor.locator("[data-rl=note-preview]")).to_contain_text("Paragraph 100.")
    expect(editor.locator("[data-rl=note-save]")).to_be_in_viewport()

    editor.locator("[data-rl=note-save]").click()

    until(lambda: [n["text"] for n in stored(repo).values()] == [long])


def tall_png(width: int = 4, height: int = 600) -> bytes:
    """A grey PNG image of the size given."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + b"\x80\x80\x80" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def test_a_note_folds_once_its_image_has_loaded(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    nid = add_note(server, repo, "A tall picture:\n\n![tall](https://example.invalid/tall.png)\n")
    held: list = []
    page.route("https://example.invalid/tall.png", lambda route: held.append(route))
    more = card(page, nid).locator("[data-rl=note-more]")
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(card(page, nid)).to_contain_text("A tall picture:")
    pumped(page, lambda: held)
    page.wait_for_timeout(300)

    expect(more).to_be_hidden()

    held[0].fulfill(status=200, content_type="image/png", body=tall_png())

    expect(more).to_be_visible()
    expect(more).to_have_text("Show all")
