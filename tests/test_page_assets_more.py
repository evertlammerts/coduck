"""Files attached to things, in the page, where the oracle's tests leave off: core.js reads the address of a file
attached and the suffix of a picture as the server does, on every row of the tables of assetcases and on encoded
segments, a query and a fragment beyond them; a refusal takes out the line breaks that came with its placeholder, in a
group of files too; the caret stays after the link that takes a placeholder's place; two files of one name stand
apart while they upload; a file without a name is named pasted; Attach puts its files into the box a redraw drew while
the chooser was open; a dragover of files is taken and one of text is left to the browser; every text of a review shows
a picture attached and the editor of a branch file does not; and inside a link a file attached is its alt text, while a
link to a picture attached downloads it."""

import base64
import re
import struct
import zlib
from collections.abc import Sequence
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Locator, Page, expect

import assetcases as ac
import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from coduck import assets
from pagefixtures import cd

expect.set_options(timeout=10_000)

ISSUE = ac.ISSUE
FILES = {f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text="The board forgets its filter after a reload.")}
ROUTE = f"/api/issues/{ISSUE}/assets"


def png(width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + b"\x20\x40\x80" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


CRASH = png(4, 3)
SHOT = png(5, 2)

CARRY = """(files) => {
  const data = new DataTransfer();
  for (const [name, type, b64] of files) data.items.add(new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], name, { type }));
  return data;
}"""
PASTE = f"""(field, [files, at]) => {{
  field.focus();
  field.setSelectionRange(at, at);
  return field.dispatchEvent(new ClipboardEvent("paste", {{ clipboardData: ({CARRY})(files), bubbles: true, cancelable: true }}));
}}"""
DRAG = f"""(field, [kind, files, text]) => {{
  const data = ({CARRY})(files);
  if (text !== null) data.setData("text/plain", text);
  return field.dispatchEvent(new DragEvent(kind, {{ dataTransfer: data, bubbles: true, cancelable: true }}));
}}"""


def file_of(name: str, kind: str, data: bytes) -> list:
    return [name, kind, base64.b64encode(data).decode()]


DROP = f"""(field, [files, at]) => {{
  const data = ({CARRY})(files);
  field.focus();
  field.setSelectionRange(at, at);
  field.dispatchEvent(new DragEvent("dragover", {{ dataTransfer: data, bubbles: true, cancelable: true }}));
  return field.dispatchEvent(new DragEvent("drop", {{ dataTransfer: data, bubbles: true, cancelable: true }}));
}}"""


def paste(field: Locator, files: Sequence[list], at: int) -> None:
    field.evaluate(PASTE, [list(files), at])


def paste_taken(field: Locator, files: Sequence[list], at: int) -> None:
    """Pastes until the page takes the paste: a field that its view draws anew as its reads come in can be replaced
    between the moment a test finds it and the paste."""
    pf.until(lambda: field.evaluate(PASTE, [list(files), at]) is False, what="the paste taken")


def drop(field: Locator, files: Sequence[list], at: int) -> None:
    field.evaluate(DROP, [list(files), at])


def hold_file(page: Page, route: str, name: str) -> pf.Held:
    """Holds the upload of the file of that name to the route until release, whatever goes before it."""
    return pf.hold(page, lambda method, url: method == "POST" and urlsplit(url).path == route and parse_qs(urlsplit(url).query).get("name") == [name])


def placeholder(name: str) -> str:
    return f"![Uploading {name}…]()"


def link(file: str) -> str:
    return ac.markdown("issues", ISSUE, file)


def stored(isolated, path: str) -> bytes | None:
    try:
        return sf.git_bytes(sf.state_path(isolated), "cat-file", "blob", f"{sf.MAIN}:{path}")
    except g.GitError:
        return None


def text_editor(page: Page, server) -> Locator:
    page.goto(server.url(f"/issues/{ISSUE}"))
    page.locator(cd("text")).locator(cd("text-edit")).click()
    field = page.locator(cd("text-input"))
    expect(field).to_be_visible()
    return field


def lines_in(field: Locator) -> list[str]:
    return [line for line in field.input_value().split("\n") if line.strip()]


# ==== how an address is read

# Beyond the table: segments the server decodes, one that decodes to a slash, a control character or two dots, a
# name of another script, a query and a fragment, which the server never reads.
MORE_ADDRESSES = [
    f"/%61ssets/issues/{ISSUE}/crash.png",
    f"/assets/issues/{ISSUE}/crash%2Fshot.png",
    f"/assets/issues/{ISSUE}/crash%00.png",
    "/assets/issues/%2e%2e/crash.png",
    f"/assets/issues/{ISSUE}/caf%C3%A9.png",
    f"/assets/issues/{ISSUE}/crash%20shot.png",
    f"/assets/issues/{ISSUE}/crash.png?v=2",
    f"/assets/issues/{ISSUE}/crash.png#top",
]
MORE_NAMES = [".png", "x.Png", "a.b.GIF", "gif.", "crash.webP", "crash.jpg.png", "crash.png.svg"]
MORE_RELATIVE = [
    (f"issues/{ISSUE}.md", "../assets/issues//crash.png", None),
    (f"issues/{ISSUE}.md", f"../../assets/issues/{ISSUE}/crash.png", None),
    (f"issues/{ISSUE}.md", "../assets/issues/%2e%2e/crash.png", None),
    (f"issues/{ISSUE}.md", f"../assets/issues/{ISSUE}/crash.png?v=2#top", f"/assets/issues/{ISSUE}/crash.png"),
    (f"issues/{ISSUE}.md", f"../assets/issues/{ISSUE}/caf%C3%A9.png", f"/assets/issues/{ISSUE}/caf%C3%A9.png"),
    (f"issues/{ISSUE}.md", f"https://example.test/assets/issues/{ISSUE}/crash.png", None),
]
READ = "([all, from]) => all.map((a) => { const x = window.CoDuck.assetOf(a, from); return x && [x.folder, x.name, x.file, x.address, x.image]; })"


def test_core_reads_every_address_and_suffix_as_the_server_does(server, isolated, tab):
    state = rp.seeded(isolated, FILES)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(tab.locator(cd("text-body")).first).to_be_visible()
    addresses = [address for address, _ in ac.ADDRESSES] + MORE_ADDRESSES

    read = tab.evaluate(READ, [addresses, None])

    assert [None if r is None else tuple(r[:3]) for r in read[: len(ac.ADDRESSES)]] == [named for _, named in ac.ADDRESSES]
    # Every address the page reads as a file attached is one the server serves as that file, at the address as written
    # and at the one the page links; every other address from the root is one it serves nothing at.
    found = {ac.path_of(*r[:3]): f"bytes of {r[2]}\n".encode() for r in read if r is not None}
    sf.hand_commit(state.path, found)
    for address, r in zip(addresses, read, strict=True):
        if not address.startswith("/") or address.startswith("//"):
            assert r is None, address
            continue
        answer = server.get(address)
        if r is None:
            assert answer.status == 404, (address, answer.status)
            continue
        assert (answer.status, answer.body) == (200, found[ac.path_of(*r[:3])]), address
        assert server.get(r[3]).body == answer.body, r[3]

    names = [file for file, _ in ac.SUFFIXES] + MORE_NAMES
    shown = [r[4] for r in tab.evaluate(READ, [[f"/assets/issues/{ISSUE}/{name}" for name in names], None])]
    assert shown == [assets.image_type(name) is not None for name in names]
    assert shown[: len(ac.SUFFIXES)] == [kind is not None for _, kind in ac.SUFFIXES]

    relative = ac.RELATIVE + MORE_RELATIVE
    resolved = [tab.evaluate(READ, [[href], thing])[0] for thing, href, _ in relative]
    assert [None if r is None else r[3] for r in resolved] == [to for _, _, to in relative]
    # In a review's texts a relative path names a file of the branch.
    assert tab.evaluate(READ, [[href for _, href, _ in relative], None]) == [None] * len(relative)


# ==== the placeholder and the caret


def test_a_refusal_takes_out_the_line_breaks_its_placeholder_came_with(server, isolated, tab):
    rp.seeded(isolated, FILES)
    field = text_editor(tab, server)

    field.fill("abcd")
    paste(field, [file_of("empty.txt", "text/plain", b"")], 2)

    expect(pf.toast(tab)).to_contain_text("Not attached: the file is empty")
    expect(field).to_have_value("abcd")

    field.fill("abcd")
    paste(field, [file_of("crash.png", "image/png", CRASH), file_of("empty.txt", "text/plain", b"")], 2)

    expect(field).to_have_value(f"ab\n{link('crash.png')}\ncd")

    # The refusal of the last file comes while the one before it still uploads: the break after the group stays.
    field.fill("abcd")
    # The two uploads go at once, so the one held is known by its name, not by its order.
    held = pf.hold(tab, lambda method, url: method == "POST" and urlsplit(url).path == ROUTE and parse_qs(urlsplit(url).query).get("name") == ["shot.png"])
    paste(field, [file_of("shot.png", "image/png", SHOT), file_of("empty.txt", "text/plain", b"")], 2)
    rp.pumped(tab, lambda: held.seen >= 1 and field.input_value() == f"ab\n{placeholder('shot.png')}\ncd", what="the refused placeholder taken out")
    held.release()

    expect(field).to_have_value(f"ab\n{link('shot.png')}\ncd")


def test_the_caret_stays_after_the_link_that_takes_the_placeholders_place(server, isolated, tab):
    rp.seeded(isolated, FILES)
    field = text_editor(tab, server)
    field.fill("Kept.")
    held = rp.held(tab, "POST", ROUTE)

    paste(field, [file_of("crash.png", "image/png", CRASH)], len("Kept."))
    expect(field).to_have_value(f"Kept.\n{placeholder('crash.png')}")
    rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")
    held.release()
    expect(field).to_have_value(f"Kept.\n{link('crash.png')}")
    tab.keyboard.type(" Typed.")

    expect(field).to_have_value(f"Kept.\n{link('crash.png')} Typed.")


def test_two_files_of_one_name_stand_apart_while_they_upload(server, isolated, tab):
    rp.seeded(isolated, FILES)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    field = tab.locator(cd("comments")).locator(cd("composer", thread="")).locator(cd("cmp-text"))
    field.fill("")
    held = rp.held(tab, "POST", ROUTE, count=2)

    paste(field, [file_of("crash.png", "image/png", CRASH), file_of("crash.png", "image/png", SHOT)], 0)

    pf.until(lambda: lines_in(field) == [placeholder("crash.png"), "![Uploading crash.png (2)…]()"], what="two placeholders apart")
    rp.pumped(tab, lambda: held.seen >= 2, what="both uploads sent")
    held.release()
    pf.until(lambda: sorted(lines_in(field)) == sorted([link("crash.png"), link("crash-2.png")]), what="a link for each file")


def test_a_file_without_a_name_is_named_pasted(server, isolated, tab):
    rp.seeded(isolated, FILES)
    field = text_editor(tab, server)
    field.fill("")
    held = rp.held(tab, "POST", ROUTE)

    paste(field, [file_of("", "image/png", CRASH)], 0)

    expect(field).to_have_value(placeholder("pasted"))
    rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")
    held.release()
    expect(field).to_have_value(link("pasted.png"))
    assert stored(isolated, f"assets/issues/{ISSUE}/pasted.png") == CRASH


def test_attach_puts_its_files_into_the_box_a_redraw_drew_while_the_chooser_was_open(server, isolated, tab):
    state = rp.seeded(isolated, FILES)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    composer = tab.locator(cd("comments")).locator(cd("composer", thread=""))
    field = composer.locator(cd("cmp-text"))
    field.fill("Before.\n\nAfter.")
    field.evaluate("(el) => { el.setSelectionRange(8, 8); window.coduckOldField = el; }")

    with tab.expect_file_chooser() as chooser:
        composer.locator(cd("attach")).click()
    state.commit({f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text="Changed while the chooser was open.")})
    expect(tab.locator(cd("text-body"))).to_contain_text("Changed while the chooser was open.")
    pf.until(lambda: tab.evaluate("() => !window.coduckOldField.isConnected"), what="the composer drawn again")
    chooser.value.set_files([{"name": "crash.png", "mimeType": "image/png", "buffer": CRASH}])

    expect(field).to_have_value(f"Before.\n{link('crash.png')}\nAfter.")


def test_a_dragover_of_files_is_taken_and_one_of_text_is_left_to_the_browser(server, isolated, tab):
    rp.seeded(isolated, FILES)
    sent = rp.requests(tab)
    field = text_editor(tab, server)
    crash = [file_of("crash.png", "image/png", CRASH)]

    assert field.evaluate(DRAG, ["dragover", crash, None]) is False
    assert field.evaluate(DRAG, ["dragover", [], "words"]) is True
    assert field.evaluate(DRAG, ["drop", [], "words"]) is True

    tab.goto(server.url("/issues"))
    tab.locator(cd("new-issue")).click()
    other = pf.dialog(tab, "new-issue").locator("textarea").first
    expect(other).to_be_visible()
    assert other.evaluate(DRAG, ["dragover", crash, None]) is True
    assert other.evaluate(DRAG, ["drop", crash, None]) is True
    assert ROUTE not in sent


# ==== how a file attached shows


def test_every_text_of_a_review_shows_a_picture_attached_and_a_branch_files_editor_does_not(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note)
    shot = ac.address_of("reviews", name, "crash.png")
    sf.hand_commit(state.path, {ac.path_of("reviews", name, "crash.png"): CRASH})
    line = f"![shot]({shot})"
    tid = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=g.head(repo.worktree), body=f"On the line.\n\n{line}")
    coduck.ok(repo.worktree, "review", "note", "add", note(line))
    pictured = lambda scope: scope.locator(f'{cd("asset-image")}[href="{shot}"] img.cd-asset')

    tab.goto(rp.address(server, name))
    rp.tab_button(tab, "files").click()
    thread = rp.thread(rp.card(tab, "calc.py"), tid)
    expect(pictured(thread.locator(cd("message")))).to_have_count(1)
    tab.locator(f'[data-act=open-reply][data-id="{tid}"]').click()
    thread.locator("textarea").fill(line)
    thread.locator("[data-act=cmp-tab][data-tab=preview]").click()
    expect(pictured(thread.locator(".cmp-preview"))).to_have_count(1)

    rp.card(tab, "doc.md").locator(cd("edit-file")).click()
    editor = tab.locator(cd("editor"))
    editor.locator("textarea").fill(line)
    expect(editor.locator(f'.de-preview img[src="{shot}"]')).to_have_count(1)
    expect(editor.locator(".de-preview img.cd-asset, .de-preview [data-cd=asset-image]")).to_have_count(0)
    tab.locator("[data-act=editor-cancel]").click()

    tab.goto(rp.address(server, name))
    tab.locator(cd("edit-description")).click()
    description = tab.locator('textarea[data-key="desc"]')
    description.fill(f"# A new description\n\n{line}\n")
    expect(pictured(tab.locator(".desc-card .de-preview"))).to_have_count(1)
    tab.locator(".desc-card [data-act=editor-save]").click()
    expect(pictured(tab.locator(cd("describe-draft-text")))).to_have_count(1)

    tab.locator(cd("note")).locator(cd("note-edit")).click()
    preview = tab.locator(cd("note-preview"))
    expect(pictured(preview)).to_have_count(1)
    tab.locator(cd("note-text")).fill(f"{line}\n\nAgain.")
    expect(preview).to_contain_text("Again.")
    expect(pictured(preview)).to_have_count(1)


def test_inside_a_link_a_file_attached_is_its_alt_text_and_a_link_to_a_picture_attached_downloads_it(server, isolated, tab):
    flame, crash = f"/assets/issues/{ISSUE}/flame.svg", f"/assets/issues/{ISSUE}/crash.png"
    text = f"[![flame]({flame})](https://example.test/page)\n\n[the shot]({crash})\n"
    state = rp.seeded(isolated, {f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text=text)})
    sf.hand_commit(state.path, {flame[1:]: b"<svg/>\n", crash[1:]: CRASH})
    tab.context.route(re.compile(r"^https://example\.test/"), lambda route: route.abort())

    tab.goto(server.url(f"/issues/{ISSUE}"))
    body = tab.locator(cd("text-body")).first

    outer = body.locator('a[href="https://example.test/page"]')
    expect(outer).to_have_text("flame")
    expect(outer.locator("a, img")).to_have_count(0)
    shot = body.locator(f'{cd("asset-file")}[href="{crash}"]')
    expect(shot).to_have_text("the shot")
    expect(shot).to_have_attribute("download", "")
    with tab.expect_download() as downloading:
        shot.click()
    assert downloading.value.suggested_filename == "crash.png"


def test_a_composer_in_its_preview_takes_the_answer_into_its_text(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note)
    route = f"/api/reviews/{name}/assets"
    tab.goto(rp.address(server, name))
    composer = tab.locator('[data-cd=composer][data-key="conv"]')
    field = composer.locator("textarea")
    field.fill("Before.")
    held = rp.held(tab, "POST", route)
    paste(field, [file_of("crash.png", "image/png", CRASH)], len("Before."))
    expect(field).to_have_value(f"Before.\n{placeholder('crash.png')}")
    rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")
    composer.locator("[data-act=cmp-tab][data-tab=preview]").click()
    expect(composer.locator(".cmp-preview")).to_contain_text("Before.")

    held.release()

    shown = composer.locator(f'.cmp-preview {cd("asset-image")}[href="{ac.address_of("reviews", name, "crash.png")}"] img.cd-asset')
    expect(shown).to_be_visible()
    expect(pf.toast(tab)).not_to_contain_text("its place is gone")
    composer.locator("[data-act=cmp-tab][data-tab=write]").click()
    expect(field).to_have_value(f"Before.\n{ac.markdown('reviews', name, 'crash.png')}")

    # A refusal that answers while the preview shows takes the placeholder and its line break out of the text.
    held = rp.held(tab, "POST", route)
    paste(field, [file_of("empty.txt", "text/plain", b"")], len(field.input_value()))
    expect(field).to_have_value(re.compile(re.escape(placeholder("empty.txt"))))
    rp.pumped(tab, lambda: held.seen >= 1, what="the second upload sent")
    composer.locator("[data-act=cmp-tab][data-tab=preview]").click()
    held.release()

    expect(pf.toast(tab)).to_contain_text("Not attached: the file is empty")
    expect(composer.locator(".cmp-preview")).not_to_contain_text("Uploading")
    composer.locator("[data-act=cmp-tab][data-tab=write]").click()
    expect(field).to_have_value(f"Before.\n{ac.markdown('reviews', name, 'crash.png')}")


# ==== no text goes with a placeholder in it, wherever it is kept


def file_text(isolated, path: str) -> str:
    return sf.git_bytes(sf.state_path(isolated), "cat-file", "blob", f"{sf.MAIN}:{path}").decode()


def test_no_field_of_a_things_page_saves_or_posts_while_its_upload_runs(server, isolated, tab):
    state = rp.seeded(isolated, FILES)
    sent = rp.writes(tab)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    composer = tab.locator(cd("comments")).locator(cd("composer", thread=""))
    words = composer.locator(cd("cmp-text"))
    words.fill("A comment.")
    held = rp.held(tab, "POST", ROUTE)
    paste(words, [file_of("shot.png", "image/png", SHOT)], len("A comment."))
    rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")

    expect(composer.locator(cd("cmp-submit"))).to_be_disabled()
    state.commit({f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text="Changed while the picture uploads.")})
    expect(tab.locator(cd("text-body"))).to_contain_text("Changed while the picture uploads.")
    expect(composer.locator(cd("cmp-submit"))).to_be_disabled()
    words.press("Control+Enter")
    tab.wait_for_timeout(300)
    assert [w for w in sent if not w[1].endswith("/assets")] == []
    held.release()

    expect(words).to_have_value(f"A comment.\n{link('shot.png')}")
    composer.locator(cd("cmp-submit")).click()
    bodies = lambda: [e.get("body", "") for t in server.comments("issues", ISSUE)["threads"] for e in t["events"]]
    rp.pumped(tab, lambda: any(link("shot.png") in body for body in bodies()), what="the comment posted with the link")
    assert not any("Uploading" in body for body in bodies())

    tab.locator(cd("text")).locator(cd("text-edit")).click()
    field = tab.locator(cd("text-input"))
    save = tab.locator(cd("text-save"))
    field.fill("Kept.")
    held = rp.held(tab, "POST", ROUTE)
    paste_taken(field, [file_of("crash.png", "image/png", CRASH)], len("Kept."))
    rp.pumped(tab, lambda: held.seen >= 1, what="the second upload sent")

    expect(save).to_be_disabled()
    field.press("Control+Enter")
    tab.wait_for_timeout(300)
    assert not any(path.endswith("/text") for _, path in sent)
    held.release()

    expect(field).to_have_value(f"Kept.\n{link('crash.png')}")
    save.click()
    rp.pumped(tab, lambda: link("crash.png") in file_text(isolated, f"issues/{ISSUE}.md"), what="the text saved with the link")
    assert "Uploading" not in file_text(isolated, f"issues/{ISSUE}.md")


def test_no_field_of_a_review_saves_or_posts_while_its_upload_runs(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note)
    route = f"/api/reviews/{name}/assets"
    sent = rp.writes(tab)
    tab.goto(rp.address(server, name))

    def held_off(field: Locator, button: Locator) -> pf.Held:
        held = rp.held(tab, "POST", route)
        paste(field, [file_of("crash.png", "image/png", CRASH)], len(field.input_value()))
        rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")
        expect(button).to_be_disabled()
        return held

    conversation = tab.locator('[data-cd=composer][data-key="conv"]')
    conversation.locator("textarea").fill("A message.")
    held = held_off(conversation.locator("textarea"), conversation.locator(cd("composer-submit")))
    conversation.locator("textarea").press("Control+Enter")
    tab.wait_for_timeout(300)
    held.release()
    expect(conversation.locator(cd("composer-submit"))).to_be_enabled()

    tab.locator(cd("edit-description")).click()
    description = tab.locator('textarea[data-key="desc"]')
    description.fill("# A new description\n\nWith a picture.")
    held = held_off(description, tab.locator(".desc-card [data-act=editor-save]"))
    description.press("Control+Enter")
    tab.wait_for_timeout(300)
    held.release()
    expect(tab.locator(".desc-card [data-act=editor-save]")).to_be_enabled()

    tab.locator(cd("note-add")).click()
    tab.locator(cd("note-text")).fill("A fact.")
    held = held_off(tab.locator(cd("note-text")), tab.locator(cd("note-save")))
    tab.locator(cd("note-text")).press("Control+Enter")
    tab.wait_for_timeout(300)
    held.release()
    expect(tab.locator(cd("note-save"))).to_be_enabled()
    tab.locator("[data-cd=note-editor] [data-act=modal-close]").first.click()

    rp.head(tab).locator(cd("post-all")).click()
    summary = tab.locator('textarea[data-key="summary"]')
    summary.fill("A summary.")
    held = held_off(summary, tab.locator(cd("post-confirm")))
    held.release()
    expect(tab.locator(cd("post-confirm"))).to_be_enabled()
    assert [w for w in sent if not w[1].endswith("/assets")] == []


FIRST, NEXT = "1-the-feed-forgets-its-scroll", "2-a-pin-of-a-closed-project"


def test_moving_on_in_the_inbox_while_a_comment_uploads_puts_the_answer_into_its_kept_comment(server, example_state, tab):
    tab.goto(server.url(f"/inbox?group=off&issue={FIRST}"))
    preview = tab.locator(cd("preview"))
    composer = preview.locator(cd("composer", thread="")).locator(cd("cmp-text"))
    shot = ac.markdown("issues", FIRST, "crash.png")

    def moved_on_while(files: Sequence[list], name: str) -> None:
        expect(preview).to_have_attribute("data-name", FIRST)
        expect(composer).to_have_attribute("data-attach", f"issues/{FIRST}")
        held = hold_file(tab, f"/api/issues/{FIRST}/assets", name)
        paste_taken(composer, files, len(composer.input_value()))
        expect(composer).to_have_value(re.compile(re.escape(placeholder(name))))
        rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")
        tab.locator(cd("inbox-row", name=NEXT)).click()
        expect(preview).to_have_attribute("data-name", NEXT)
        held.release()

    expect(composer).to_be_visible()
    composer.fill("Seen here.")
    moved_on_while([file_of("crash.png", "image/png", CRASH)], "crash.png")
    rp.pumped(tab, lambda: f"assets/issues/{FIRST}/crash.png" in sf.entries_at(example_state.path), what="the file on main")
    expect(pf.toast(tab)).not_to_contain_text("its place is gone")
    tab.locator(cd("inbox-row", name=FIRST)).click()
    expect(composer).to_have_value(f"Seen here.\n{shot}")
    tab.reload()
    expect(composer).to_have_value(f"Seen here.\n{shot}")

    moved_on_while([file_of("empty.txt", "text/plain", b"")], "empty.txt")
    expect(pf.toast(tab)).to_contain_text("Not attached: the file is empty")
    tab.locator(cd("inbox-row", name=FIRST)).click()
    expect(composer).to_have_value(f"Seen here.\n{shot}")


def test_a_refused_first_file_at_the_start_of_a_line_takes_its_line_break_along(server, isolated, tab):
    rp.seeded(isolated, FILES)
    field = text_editor(tab, server)
    text = "Line one.\n\nLine three."
    empty, crash, blank = (file_of("empty.txt", "text/plain", b""), file_of("crash.png", "image/png", CRASH), file_of("blank.txt", "text/plain", b""))
    # The files dropped, the one whose answer comes last, and the text after both answers, in either order.
    cases = [
        ([empty, crash], "crash.png", f"Line one.\n{link('crash.png')}\nLine three."),
        ([empty, crash], "empty.txt", f"Line one.\n{link('crash.png')}\nLine three."),
        ([empty, blank], "blank.txt", text),
        ([empty, blank], "empty.txt", text),
    ]
    for files, last, after in cases:
        field.fill(text)
        held = hold_file(tab, ROUTE, last)
        drop(field, files, len("Line one.\n"))
        rp.pumped(tab, lambda held=held: held.seen >= 1, what=f"the upload of {last} sent")
        tab.wait_for_timeout(300)
        held.release()

        expect(field).to_have_value(after)
