"""Rule 56 in the page: the notes beside the description, the dialog that adds and changes one, removing one, the fold
of a long note, the newest note on the list's row with the links of its Markdown, and a note written at once in
scratch mode, driven through the page's data-cd test hooks."""

import json
import re
import struct
import time
import zlib

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import reviewpage as rp
import statefixtures as sf
from conftest import REVIEWER

SESSION = "notes-worker"
PULL_REQUEST = "Pull request owner/demo#7, its run at https://example.invalid/runs/42."
WAITS = "Waits for review 2, which this branch is stacked on."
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
    return page.locator(f'[data-cd=row][data-review="{review}"]')


def card(page, nid: str):
    return page.locator(f'[data-cd=note][data-note="{nid}"]')


def stored(isolated, name: str) -> dict[str, dict]:
    files = g.read_review(sf.state_path(isolated), name).files
    return {path.removeprefix("notes/").removesuffix(".json"): json.loads(text) for path, text in files.items() if path.startswith("notes/")}


def add_note(server, name: str, text: str) -> str:
    return server.post(f"/api/reviews/{name}/notes", {"text": text}).expect_ok().json["note"]


def agent_note(coduck, repo, note, text: str) -> str:
    return coduck.ok(repo.worktree, "-n", SESSION, "review", "note", "add", note(text)).out.split()[2]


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


def test_page_shows_notes_beside_the_description(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    notes = page.locator("[data-cd=notes]")
    page.goto(server.url(f"/reviews/{name}"))

    expect(notes).to_contain_text("None yet")
    expect(notes.locator("[data-cd=note]")).to_have_count(0)

    first = agent_note(coduck, repo, note, PULL_REQUEST)
    g.wait_past(g.committer_time(sf.state_path(isolated), g.review_ref(name)))
    marked = """<b>"Tom & Jerry's"</b> **landed** in owner/demo#8"""
    second = add_note(server, name, marked)
    server.put(f"/api/reviews/{name}/notes/{first}", {"text": PULL_REQUEST + "\n\nIt is merged."}).expect_ok()

    expect(notes.locator("[data-cd=note]")).to_have_count(2)
    assert notes.locator("[data-cd=note]").evaluate_all("(found) => found.map((c) => c.dataset.note)") == [first, second]
    expect(notes).to_contain_text("Nobody answers a note")
    assert page.evaluate(FOLLOWS, [notes.element_handle(), page.locator(".ov-side [data-act=open-post]").element_handle()])
    assert card(page, first).locator(".nt-body a").evaluate_all(LINKS) == EXPECTED_LINKS
    expect(card(page, first)).to_contain_text("It is merged.")
    expect(card(page, first).locator("[data-cd=note-by]")).to_contain_text(f"{REVIEWER}, changed")
    expect(card(page, second).locator("[data-cd=note-by]")).to_contain_text(REVIEWER)
    expect(card(page, second).locator("[data-cd=note-by]")).not_to_contain_text("changed")
    expect(card(page, second).locator(".nt-body")).to_contain_text("""<b>"Tom & Jerry's"</b> landed in owner/demo#8""")
    expect(card(page, second).locator(".nt-body b")).to_have_count(0)
    expect(card(page, second).locator(".nt-body strong")).to_have_text("landed")
    expect(page.locator("[data-cd=note] [data-act=reply], [data-cd=note] [data-act=resolve], [data-cd=note] .av")).to_have_count(0)

    page.locator("[data-cd=tab][data-tab=files]").click()

    expect(page.locator("[data-cd=file]").first).to_be_visible()
    expect(page.locator("[data-cd=notes], [data-cd=note]")).to_have_count(0)


def test_reviewer_adds_changes_and_removes_a_note(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    theirs = agent_note(coduck, repo, note, WAITS)
    editor = page.locator("[data-cd=note-editor]")
    text = editor.locator("[data-cd=note-text]")
    save = editor.locator("[data-cd=note-save]")
    page.goto(server.url(f"/reviews/{name}"))

    page.locator("[data-cd=note-add]").click()

    expect(editor).to_be_visible()
    expect(text).to_be_focused()
    expect(save).to_be_disabled()

    text.fill("x" * 10_001)
    save.click()

    expect(editor.locator("[data-cd=note-error]")).to_contain_text("10000")
    expect(text).to_have_value("x" * 10_001)

    text.fill(PULL_REQUEST)

    assert editor.locator("[data-cd=note-preview] a").evaluate_all(LINKS) == EXPECTED_LINKS
    expect(save).to_have_text("Save note")

    save.click()

    expect(editor).to_have_count(0)
    mine = until(lambda: [nid for nid, n in stored(isolated, name).items() if n["text"] == PULL_REQUEST])[0]
    assert {k: v for k, v in stored(isolated, name)[mine].items() if k != "at"} == {"author": REVIEWER, "role": "reviewer", "text": PULL_REQUEST, "seq": 2}
    expect(card(page, mine)).to_contain_text("owner/demo#7")

    card(page, theirs).locator("[data-cd=note-edit]").click()

    expect(text).to_have_value(WAITS)

    text.fill(WAITS + " It landed.")
    save.click()

    expect(card(page, theirs)).to_contain_text("It landed.")
    changed = stored(isolated, name)[theirs]
    assert (changed["author"], changed["changedBy"], changed["changedRole"], changed["text"]) == (SESSION, REVIEWER, "reviewer", WAITS + " It landed.")

    card(page, mine).locator("[data-cd=note-remove]").click()

    expect(card(page, mine)).to_contain_text("Remove the note for both sides?")

    card(page, mine).locator("[data-cd=note-remove-keep]").click()

    expect(card(page, mine).locator("[data-cd=note-remove-confirm]")).to_have_count(0)
    assert mine in stored(isolated, name)

    card(page, mine).locator("[data-cd=note-remove]").click()
    card(page, mine).locator("[data-cd=note-remove-confirm]").click()

    expect(card(page, mine)).to_have_count(0)
    assert list(stored(isolated, name)) == [theirs]

    page.locator("[data-cd=note-add]").click()
    text.fill("Typed and dropped.")
    page.keyboard.press("Escape")

    expect(editor).to_have_count(0)
    assert list(stored(isolated, name)) == [theirs]


def test_a_long_note_folds(repo, coduck, server, note, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    long = add_note(server, name, "\n\n".join(f"Paragraph {n} of a long note." for n in range(1, 21)))
    short = add_note(server, name, WAITS)
    page.goto(server.url(f"/reviews/{name}"))
    body = card(page, long).locator(".nt-body")
    more = card(page, long).locator("[data-cd=note-more]")

    expect(more).to_be_visible()
    expect(more).to_have_text("Show all")
    expect(card(page, short).locator("[data-cd=note-more]")).to_be_hidden()
    folded = body.bounding_box()["height"]
    assert folded < 200, folded

    more.click()

    expect(more).to_have_text("Show less")
    expect(body).to_contain_text("Paragraph 20 of a long note.")
    assert body.bounding_box()["height"] > 2 * folded


def test_a_row_shows_the_newest_notes_first_line(repo, coduck, server, note, page, isolated):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))
    older = agent_note(coduck, repo, note, f"# {WAITS}\n\nA second paragraph.")
    g.wait_past(g.committer_time(store, g.review_ref(name)))
    add_note(server, name, f"{PULL_REQUEST}\nAnd a second line.")
    nowhere_else(page, server)
    line = row(page, name).locator("[data-cd=row-note]")

    page.goto(server.url("/reviews"))

    expect(line).to_contain_text(PULL_REQUEST)
    expect(line).not_to_contain_text("And a second line.")
    expect(line).to_contain_text("1 more note")
    assert line.locator("a").evaluate_all(LINKS) == EXPECTED_LINKS
    expect(row(page, second_name).locator("[data-cd=row-note]")).to_have_count(0)
    assert opened_by(page, line.locator("a").first) == "https://github.com/owner/demo/issues/7"
    page.wait_for_timeout(500)
    assert page.url == server.url("/reviews")

    g.wait_past(g.committer_time(store, g.review_ref(name)))
    server.put(f"/api/reviews/{name}/notes/{older}", {"text": f"# {WAITS} It landed.\n\nA second paragraph."}).expect_ok()
    page.reload()

    expect(line).to_contain_text(f"{WAITS} It landed.")
    expect(line).not_to_contain_text("#")
    expect(line).not_to_contain_text("A second paragraph.")


def test_a_note_is_written_at_once_in_scratch_mode(repo, coduck, server, note, page, isolated):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    editor = page.locator("[data-cd=note-editor]")
    page.goto(server.url(f"/reviews/{name}"))
    expect(page.locator("[data-cd=mode] [data-mode=scratch]")).to_have_class(re.compile(r"\bon\b"))
    before = g.commit_of(store, g.review_ref(name))

    page.locator("[data-cd=note-add]").click()
    editor.locator("[data-cd=note-text]").fill(WAITS)
    editor.locator("[data-cd=note-save]").click()

    nid = until(lambda: list(stored(isolated, name)))[0]
    assert g.commit_info(store, g.review_ref(name)).parents == [before]
    assert server.drafts(name) == []
    expect(page.locator("[data-cd=post-all] .post-n")).to_have_text("0")

    card(page, nid).locator("[data-cd=note-remove]").click()
    card(page, nid).locator("[data-cd=note-remove-confirm]").click()

    until(lambda: stored(isolated, name) == {})
    assert server.drafts(name) == []

    server.done(name).expect_ok()
    expect(rp.state_pill(page)).to_have_text("Done")
    page.locator("[data-cd=note-add]").click()
    editor.locator("[data-cd=note-text]").fill(PULL_REQUEST)
    editor.locator("[data-cd=note-save]").click()

    until(lambda: [n["text"] for n in stored(isolated, name).values()] == [PULL_REQUEST])
    assert g.read_review(store, name).review["state"] == "done"


def test_a_rows_note_links_files_of_its_review_and_keeps_its_references(repo, coduck, server, note, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    add_note(server, name, "The [guide](doc.md) and the [PR][pr].\n\n[pr]: https://example.invalid/7\n")
    line = row(page, name).locator("[data-cd=row-note]")

    page.goto(server.url("/reviews"))

    expect(line.locator("a")).to_have_count(2)
    assert line.locator("a").evaluate_all(LINKS) == [["guide", f"/reviews/{name}/blob/doc.md", ""], ["PR", "https://example.invalid/7", "_blank"]]

    line.locator("a", has_text="guide").click()

    expect(page).to_have_url(server.url(f"/reviews/{name}/blob/doc.md"))
    expect(page.locator("[data-cd=tab][data-tab=files]")).to_have_class(re.compile(r"\bon\b"))
    expect(page.locator('[data-cd=file][data-path="doc.md"]')).to_have_count(1)


def test_the_editor_keeps_its_controls_in_view_for_a_long_note(repo, coduck, server, note, page, isolated):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    long = "\n\n".join(f"Paragraph {n}." for n in range(1, 101))
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=note-add]").click()
    editor = page.locator("[data-cd=note-editor]")

    editor.locator("[data-cd=note-text]").fill(long)

    expect(editor.locator("[data-cd=note-preview]")).to_contain_text("Paragraph 100.")
    expect(editor.locator("[data-cd=note-save]")).to_be_in_viewport()

    editor.locator("[data-cd=note-save]").click()

    until(lambda: [n["text"] for n in stored(isolated, name).values()] == [long])


def tall_png(width: int = 4, height: int = 600) -> bytes:
    """A grey PNG image of the size given."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + b"\x80\x80\x80" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def test_a_note_folds_once_its_image_has_loaded(repo, coduck, server, note, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    nid = add_note(server, name, "A tall picture:\n\n![tall](https://example.invalid/tall.png)\n")
    held: list = []
    page.route("https://example.invalid/tall.png", lambda route: held.append(route))
    more = card(page, nid).locator("[data-cd=note-more]")
    page.goto(server.url(f"/reviews/{name}"))
    expect(card(page, nid)).to_contain_text("A tall picture:")
    pumped(page, lambda: held)
    page.wait_for_timeout(300)

    expect(more).to_be_hidden()

    held[0].fulfill(status=200, content_type="image/png", body=tall_png())

    expect(more).to_be_visible()
    expect(more).to_have_text("Show all")
