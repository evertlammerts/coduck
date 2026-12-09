"""Rule 58: the address of a thread and of a comment, /reviews/NAME/thread/ID with /K for one comment, which the server
answers with the page, the page opens at what it names, the page copies, and rendered Markdown shows short with the
review's id, or with what follows the product of a review named by its branch (rule 478), driven through the page's
data-cd test hooks."""

import re
import time
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import reviewpage as rp
from pagefixtures import cd

expect.set_options(timeout=10_000)

ADDRESSED = re.compile(r"\baddressed\b")
ON = re.compile(r"\bon\b")
REFUSING = "navigator.clipboard.writeText = () => Promise.reject(new DOMException('Write permission denied.', 'NotAllowedError'));"
HREFS = "(links) => links.map((a) => a.getAttribute('href'))"
SELECTED = "(el) => [el.selectionStart, el.selectionEnd]"
# No test opens a review of this name, so its addresses always name another review than the one shown.
ANOTHER = "3-another-review"


@pytest.fixture
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def context(browser):
    context = browser.new_context(viewport={"width": 1400, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
    yield context
    context.close()


@pytest.fixture
def page(context):
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    assert errors == []


@pytest.fixture
def name(repo, coduck, note) -> str:
    """The name of the review that threads fills, opened after a commit that adds a stray file."""
    g.commit_files(repo.worktree, {"stray.txt": "stray\n"}, "Add a stray file")
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


@pytest.fixture
def threads(repo, coduck, server, note, name, isolated) -> dict[str, str]:
    """A review with a thread on a file of three messages, a resolved one, one on the description, one outdated
    without a place, one on a file the review no longer changes, and a conversation of four messages, the third of
    them the summary of a Post all."""
    head = g.head(repo.worktree)
    found = {
        "file": server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body="Refuse an empty list?"),
        "resolved": server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?"),
        "description": server.new_thread(name, path=None, side="new", lines=(1, 1), blob=server.review(name)["descriptionBlob"], body="A shorter title?"),
        "unplaced": server.new_thread(name, path="doc.md", side="old", lines=(16, 16), commit=g.merge_base(repo.root, "main", "feature"), body="Why drop this?"),
        "stray": server.new_thread(name, path="stray.txt", side="new", lines=(1, 1), commit=head, body="Is this file needed?"),
        "conversation": "conversation",
    }
    coduck.ok(repo.worktree, "review", "reply", found["file"], note("It raises now."))
    server.act_ok(name, "direct", "reply", thread=found["file"], body="Then say so in the docstring.")
    server.act_ok(name, "direct", "resolve", thread=found["resolved"])
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Thanks."))
    server.post_all(name, "comment", "The summary of a round.").expect_ok()
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("The fourth message."))
    g.commit_files(repo.worktree, {"stray.txt": None}, "Drop the stray file")
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    g.merge_into_branch(repo.worktree, "main")
    assert server.thread(name, found["unplaced"])["place"] is None
    return found


def path_of(review: str, thread: str, number: int | None = None) -> str:
    return f"/reviews/{review}/thread/{thread}" + ("" if number is None else f"/{number}")


def short_of(review: str, thread: str, number: int | None = None) -> str:
    """How a message shows the address of a thread of the review named, by the review's id, or by what follows the
    product of a review named by its branch, rule 478."""
    short = review.partition(":")[2] or review.split("-", 1)[0]
    return f"review {short} thread {thread}" + ("" if number is None else f", comment {number}")


def thread_box(page, tid: str):
    return page.locator(f'[data-cd=thread][data-thread="{tid}"]')


def message(page, tid: str, number: int):
    return thread_box(page, tid).locator(f'[data-cd=message][data-number="{number}"]')


def tab(page, name: str):
    return page.locator(f"[data-cd=tab][data-tab={name}]")


def copied(page, address: str) -> None:
    """Waits until the copy has finished and the clipboard holds the address."""
    deadline = time.monotonic() + 10
    while (found := page.evaluate("() => navigator.clipboard.readText()")) != address:
        if time.monotonic() > deadline:
            raise AssertionError(f"the clipboard holds {found!r}, not {address!r}")
        page.wait_for_timeout(100)


def scrolled(page) -> float:
    return page.locator("#body .ov, #body .col").first.evaluate("(el) => el.scrollTop")


def test_thread_addresses_serve_the_page(threads, name, server):
    the_page = server.get(f"/reviews/{name}")
    assert the_page.status == 200

    served = (path_of(name, threads["file"]), path_of(name, "conversation"), path_of(name, threads["file"], 2), path_of(name, threads["file"]) + "/%32", path_of(name, "0000aaaa", 123456), path_of(ANOTHER, "conversation"))
    for path in served:
        answer = server.get(path)
        assert (answer.status, answer.body) == (200, the_page.body), path

    for path in (f"/reviews/{name}/thread", f"/reviews/{name}/thread/", path_of(name, threads["file"]) + "/", path_of(name, threads["file"]) + "/two", path_of(name, threads["file"], 2) + "/3", path_of(name, threads["file"], 1234567), "/reviews//thread/conversation"):
        assert server.get(path).status == 404, path


def test_a_thread_link_opens_the_review_at_the_thread(threads, name, repo, coduck, server, note, page):
    shown_in = {"file": "files", "resolved": "files", "description": "overview", "conversation": "overview", "unplaced": "files", "stray": "files"}
    for which, where in shown_in.items():
        page.goto(server.url(path_of(name, threads[which])))

        box = thread_box(page, threads[which])
        expect(tab(page, where)).to_have_class(ON)
        expect(box).to_have_class(ADDRESSED)
        expect(box).to_be_in_viewport()
        expect(page.locator(".addressed")).to_have_count(1)
        expect(page.locator("[data-cd=address-missing]")).to_have_count(0)
        if which == "resolved":
            expect(box).not_to_have_class(re.compile(r"\bcollapsed\b"))
            expect(box.locator("[data-cd=message]")).to_contain_text(["Why delta?"])
        if which == "unplaced":
            expect(page.locator('[data-cd=file][data-path="doc.md"] [data-cd=changed-since]').locator(f'[data-cd=thread][data-thread="{threads[which]}"]')).to_have_count(1)
        if which == "stray":
            expect(page.locator(".card.stray").locator(f'[data-cd=thread][data-thread="{threads[which]}"]')).to_have_count(1)

    page.goto(server.url(path_of(name, threads["file"])))
    expect(thread_box(page, threads["file"])).to_have_class(ADDRESSED)

    coduck.ok(repo.worktree, "review", "reply", threads["file"], note("A reply that redraws the thread."))

    expect(thread_box(page, threads["file"])).to_contain_text("A reply that redraws the thread.")
    expect(thread_box(page, threads["file"])).to_have_class(ADDRESSED)

    page.keyboard.press("Shift")

    expect(page.locator(".addressed")).to_have_count(0)

    page.goto(server.url(path_of(name, threads["description"])))
    expect(thread_box(page, threads["description"])).to_have_class(ADDRESSED)

    rp.head(page).locator(cd("top-title")).click()

    expect(page.locator(".addressed")).to_have_count(0)


def test_a_comment_link_marks_that_comment(threads, name, server, page):
    cases = ((path_of(name, threads["file"], 2), threads["file"], 2, "It raises now."), (path_of(name, threads["file"]) + "/%32", threads["file"], 2, "It raises now."), (path_of(name, threads["resolved"], 1), threads["resolved"], 1, "Why delta?"), (path_of(name, "conversation", 3), "conversation", 3, "The summary of a round."), (path_of(name, "conversation", 4), "conversation", 4, "The fourth message."))
    for path, tid, number, text in cases:
        page.goto(server.url(path))

        marked = message(page, tid, number)
        expect(marked).to_contain_text(text)
        expect(marked).to_have_class(ADDRESSED)
        expect(marked).to_be_in_viewport()
        expect(page.locator(".addressed")).to_have_count(1)

    expect(thread_box(page, "conversation").locator("[data-cd=message][data-number]")).to_have_count(4)


def test_a_link_to_a_thread_that_is_not_there_says_so(threads, name, coduck, repo, server, note, page):
    for path, says in (
        (path_of(name, "0000aaaa"), "This review holds no thread 0000aaaa."),
        (path_of(name, threads["file"], 9), f"Thread {threads['file']} of this review holds no comment 9."),
        (path_of(name, threads["file"], 0), f"Thread {threads['file']} of this review holds no comment 0."),
        (path_of(name, "conversation", 5), "Thread conversation of this review holds no comment 5."),
    ):
        page.goto(server.url(path))

        expect(rp.head(page).locator(cd("top-title"))).to_contain_text(g.TITLE)
        expect(page.locator("[data-cd=address-missing]")).to_have_text(says)
        expect(page.locator(".addressed")).to_have_count(0)

    rp.head(page).locator(cd("top-title")).click()

    expect(page.locator("[data-cd=address-missing]")).to_have_count(0)

    seven = server.url(path_of(name, threads["file"], 1234567))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note(f"See {server.url(path_of(name, '0000bbbb'))}, {server.url(path_of(name, threads['file'], 9))}, {server.url(path_of(name, threads['description']))}, {server.url(path_of(name, threads['description'], 1))} and {seven}."))
    coduck.ok(repo.worktree, "review", "reply", threads["file"], note(f"Compare {server.url(path_of(name, '0000cccc'))}."))
    page.goto(rp.address(server, name))
    page.evaluate("() => { window.stayed = true; }")
    said = thread_box(page, "conversation").locator("[data-cd=message]").last
    missing = page.locator("[data-cd=address-missing]")

    said.get_by_role("link", name=short_of(name, "0000bbbb")).click()

    expect(missing).to_have_text("This review holds no thread 0000bbbb.")
    expect(tab(page, "overview")).to_have_class(ON)

    said.get_by_role("link", name=short_of(name, threads["file"], 9)).click()

    expect(missing).to_have_text(f"Thread {threads['file']} of this review holds no comment 9.")
    expect(tab(page, "files")).to_have_class(ON)
    expect(thread_box(page, threads["file"])).to_be_in_viewport()
    expect(page.locator(".addressed")).to_have_count(0)

    thread_box(page, threads["file"]).get_by_role("link", name=short_of(name, "0000cccc")).click()

    expect(missing).to_have_text("This review holds no thread 0000cccc.")
    expect(tab(page, "files")).to_have_class(ON)
    assert page.evaluate("() => window.stayed") is True

    tab(page, "overview").click()
    expect(said.get_by_role("link", name=seven)).to_have_attribute("target", "_blank")
    page.locator("[data-cd=edit-description]").click()
    editor = page.locator("textarea[data-key=desc]")
    editor.fill("# A title being written\n")

    for under_the_editor in (short_of(name, threads["description"]), short_of(name, threads["description"], 1)):
        said.get_by_role("link", name=under_the_editor, exact=True).click()

        expect(missing).to_have_count(0)
        expect(editor).to_have_value("# A title being written\n")
    assert page.evaluate("() => window.stayed") is True


def test_copy_link_copies_the_threads_address(threads, name, repo, coduck, server, note, browser, page):
    page.goto(rp.address(server, name))
    tab(page, "files").click()

    thread_box(page, threads["file"]).locator("[data-cd=copy-thread-link]").click()

    expect(page.locator("#toast")).to_have_text("Link copied")
    copied(page, server.url(path_of(name, threads["file"])))

    thread_box(page, threads["resolved"]).locator("[data-cd=copy-thread-link]").click()

    copied(page, server.url(path_of(name, threads["resolved"])))
    expect(thread_box(page, threads["resolved"])).to_have_class(re.compile(r"\bcollapsed\b"))

    tab(page, "overview").click()
    page.locator("[data-cd=copy-thread-link][data-thread=conversation]").click()

    copied(page, server.url(path_of(name, "conversation")))
    assert urlsplit(page.url).path == f"/reviews/{name}"

    refusing = browser.new_context(viewport={"width": 1400, "height": 900})
    refusing.add_init_script(REFUSING)
    other = refusing.new_page()
    other.goto(rp.address(server, name))
    whole = [0, len(server.url(path_of(name, "conversation")))]

    other.locator("[data-cd=copy-thread-link][data-thread=conversation]").click()

    field = other.locator("[role=dialog] [data-cd=link-field]")
    expect(field).to_have_value(server.url(path_of(name, "conversation")))
    expect(field).to_be_focused()
    assert field.evaluate(SELECTED) == whole
    expect(other.locator("#toast")).not_to_have_text("Link copied")

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A reply that redraws the review."))

    expect(thread_box(other, "conversation")).to_contain_text("A reply that redraws the review.")
    expect(field).to_be_focused()
    assert field.evaluate(SELECTED) == whole

    other.keyboard.press("Escape")

    expect(other.locator("[role=dialog]")).to_have_count(0)
    refusing.close()


def test_a_comments_time_is_its_link(threads, name, server, page):
    server.act_ok(name, "scratch", "reply", thread=threads["file"], body="A drafted reply.")
    page.goto(rp.address(server, name))
    tab(page, "files").click()
    file_thread = thread_box(page, threads["file"])
    expect(file_thread.locator("[data-cd=message]")).to_have_count(4)

    assert file_thread.locator("[data-cd=message-link]").evaluate_all(HREFS) == [path_of(name, threads["file"], n) for n in (1, 2, 3)]
    assert file_thread.locator("[data-cd=message-link] time").count() == 3

    file_thread.locator("[data-cd=message-link]").nth(1).click()

    expect(page.locator("#toast")).to_have_text("Link copied")
    copied(page, server.url(path_of(name, threads["file"], 2)))
    assert urlsplit(page.url).path == f"/reviews/{name}"

    tab(page, "overview").click()
    conversation = thread_box(page, "conversation")

    assert conversation.locator("[data-cd=message-link]").evaluate_all(HREFS) == [path_of(name, "conversation", n) for n in (1, 2, 3, 4)]
    expect(conversation.locator("[data-cd=message][data-number='3']")).to_contain_text("The summary of a round.")

    conversation.locator("[data-cd=message-link]").nth(2).click()

    copied(page, server.url(path_of(name, "conversation", 3)))


def test_a_thread_link_in_a_comment_shows_short_and_opens_in_place(threads, name, repo, coduck, server, note, page):
    to_comment = server.url(path_of(name, threads["file"], 2))
    to_thread = server.url(path_of(name, threads["description"]))
    elsewhere = server.url(path_of(ANOTHER, "conversation"))
    foreign = f"http://example.test/reviews/{name}/thread/{threads['file']}"
    angled = server.url(path_of(name, "conversation", 1))
    encoded = server.url(path_of(name, threads["file"])) + "/%33"
    other_name = f"http://localhost:{server.port}{path_of(name, threads['resolved'])}"
    body = f"See {to_comment}, [the title question]({to_thread}), {elsewhere}, {foreign}, <{angled}>, {encoded}, {other_name} and [the path form]({path_of(name, threads['stray'])})."
    coduck.ok(repo.worktree, "review", "reply", "conversation", note(body))
    coduck.ok(repo.worktree, "review", "note", "add", note(f"Waits on {to_comment}"))
    page.goto(rp.address(server, name))
    said = thread_box(page, "conversation").locator("[data-cd=message]").last
    noted = page.locator("[data-cd=note]")

    short = said.get_by_role("link", name=short_of(name, threads["file"], 2))
    expect(short).to_have_attribute("href", to_comment)
    expect(noted.get_by_role("link", name=short_of(name, threads["file"], 2))).to_have_count(1)
    expect(said.get_by_role("link", name="the title question")).to_have_attribute("href", to_thread)
    expect(said.get_by_role("link", name=short_of(name, "conversation", 1))).to_have_attribute("href", angled)
    expect(said.get_by_role("link", name=short_of(name, threads["file"], 3))).to_have_attribute("href", encoded)
    expect(said.get_by_role("link", name=short_of(name, threads["resolved"]))).to_have_attribute("href", other_name)
    for link in (short, said.get_by_role("link", name="the title question"), said.get_by_role("link", name="the path form")):
        expect(link).not_to_have_attribute("target", "_blank")
    for link in (said.get_by_role("link", name=short_of(ANOTHER, "conversation")), said.get_by_role("link", name=foreign)):
        expect(link).to_have_attribute("target", "_blank")
    page.evaluate("() => { window.stayed = true; }")

    for link, tid, number, where in ((short, threads["file"], 2, "files"), (said.get_by_role("link", name="the title question"), threads["description"], None, "overview"), (said.get_by_role("link", name=short_of(name, threads["file"], 3)), threads["file"], 3, "files"), (said.get_by_role("link", name=short_of(name, threads["resolved"])), threads["resolved"], None, "files"), (said.get_by_role("link", name="the path form"), threads["stray"], None, "files")):
        tab(page, "overview").click()
        link.click()

        target = thread_box(page, tid) if number is None else message(page, tid, number)
        expect(tab(page, where)).to_have_class(ON)
        expect(target).to_have_class(ADDRESSED)
        expect(target).to_be_in_viewport()
        expect(page.locator(".addressed")).to_have_count(1)
        assert page.evaluate("() => window.stayed") is True


def test_following_a_thread_link_in_place_is_a_step_in_the_history(threads, name, repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "review", "reply", "conversation", note(f"See {server.url(path_of(name, threads['file'], 2))}."))
    page.goto(rp.address(server, name))
    link = thread_box(page, "conversation").get_by_role("link", name=short_of(name, threads["file"], 2))
    link.scroll_into_view_if_needed()
    before = scrolled(page)
    assert before > 0
    page.evaluate("() => { window.stayed = true; }")

    link.click()

    expect(message(page, threads["file"], 2)).to_have_class(ADDRESSED)
    assert urlsplit(page.url).path == path_of(name, threads["file"], 2)

    page.go_back()

    expect(tab(page, "overview")).to_have_class(ON)
    assert urlsplit(page.url).path == f"/reviews/{name}"
    assert scrolled(page) == pytest.approx(before, abs=1)
    expect(page.locator(".addressed")).to_have_count(0)

    page.go_forward()

    expect(tab(page, "files")).to_have_class(ON)
    expect(message(page, threads["file"], 2)).to_have_class(ADDRESSED)
    assert urlsplit(page.url).path == path_of(name, threads["file"], 2)
    assert page.evaluate("() => window.stayed") is True

    page.reload()

    expect(message(page, threads["file"], 2)).to_have_class(ADDRESSED)
    expect(message(page, threads["file"], 2)).to_be_in_viewport()


def test_a_heading_link_on_a_page_opened_at_a_thread_goes_to_the_heading(threads, name, repo, coduck, server, note, page):
    filler = "".join(f"\nParagraph {n} of the text that comes before the heading.\n" for n in range(40))
    coduck.ok(repo.worktree, "review", "text", note(f"{g.DESCRIPTION}\nSee [the usage](#usage).\n{filler}\n## Usage\n\nUse it.\n"))
    page.goto(server.url(path_of(name, threads["file"])))
    expect(thread_box(page, threads["file"])).to_have_class(ADDRESSED)
    tab(page, "overview").click()

    page.locator(".desc-inner").get_by_role("link", name="the usage").click()

    expect(page.locator('.desc-inner [id="user-content-usage"]')).to_be_in_viewport()
    expect(tab(page, "overview")).to_have_class(ON)
    expect(page.locator(".addressed")).to_have_count(0)
    assert urlsplit(page.url).path == path_of(name, threads["file"])


def test_a_thread_link_in_a_preview_opens_in_a_new_tab(threads, name, server, page):
    page.goto(rp.address(server, name))
    page.locator("[data-cd=note-add]").click()
    field = page.locator("[data-cd=note-text]")
    text = f"See {server.url(path_of(name, threads['file']))}"
    field.fill(text)
    link = page.locator("[data-cd=note-preview]").get_by_role("link", name=short_of(name, threads["file"]))
    expect(link).to_have_attribute("target", "_blank")

    with page.context.expect_page() as opened:
        link.click()
    opened.value.close()

    expect(page.locator("[role=dialog]")).to_be_visible()
    expect(field).to_have_value(text)
    expect(page.locator(".addressed")).to_have_count(0)


def test_a_review_loaded_from_the_history_shows_the_view_its_entry_holds(threads, name, repo, coduck, server, note, page):
    coduck.ok(repo.worktree, "review", "reply", threads["file"], note(f"See {server.url(path_of(name, threads['description']))}."))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))
    heading = rp.head(page).locator(cd("top-title"))
    page.goto(rp.address(server, name))
    tab(page, "files").click()
    thread_box(page, threads["file"]).get_by_role("link", name=short_of(name, threads["description"])).click()
    expect(tab(page, "overview")).to_have_class(ON)
    page.go_back()
    expect(tab(page, "files")).to_have_class(ON)
    before = scrolled(page)

    page.locator("[data-cd=menu]").click()
    page.locator(f'[data-cd=menu-row][data-review="{second_name}"]').click()
    expect(heading).to_contain_text("Add second")
    page.go_back()

    expect(heading).to_contain_text(g.TITLE)
    expect(tab(page, "files")).to_have_class(ON)
    assert scrolled(page) == pytest.approx(before, abs=1)


def test_a_thread_link_in_the_dialog_of_a_file_the_review_does_not_change_opens_in_a_new_tab(threads, name, repo, server, page):
    g.commit_on_main(repo, {"other.md": f"# Other\n\nSee {server.url(path_of(name, threads['file']))}.\n"}, "Add a file the review does not change")
    g.merge_into_branch(repo.worktree, "main")
    page.goto(rp.address(server, name, "/blob/other.md"))
    dialog = page.locator('[data-cd=blob][data-path="other.md"]')
    link = dialog.get_by_role("link", name=short_of(name, threads["file"]))
    expect(link).to_have_attribute("target", "_blank")
    expect(link).to_have_attribute("rel", "noopener noreferrer")

    with page.context.expect_page() as opened:
        link.click()
    opened.value.close()

    expect(dialog).to_be_visible()
    expect(page.locator(".addressed")).to_have_count(0)
    assert urlsplit(page.url).path == f"/reviews/{name}/blob/other.md"
