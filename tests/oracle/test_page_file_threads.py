"""Rule 122 in the page: a thread on a file as a whole. Every card of Files changed offers Comment on the file on its
head, which opens a composer at the top of the card and, on the card of a file the branch deletes, writes the side
old; the read only view of a file the review does not change offers it too, and the file then gets a card. A file's
threads as a whole sit at the top of its card in the order they were opened, an outdated one at the top of the card
of its path or in the section at the end; Scratch keeps one a draft until Post all; the tree's balloon counts it; its
address opens it in its card; a suggestion in it shows as code with no Apply. The composer writes once per
activation, keeps its text through a redraw and when its write fails. Driven through the data-cd hooks."""

import re
from urllib.parse import urlsplit

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

BODY = "Is this file still needed?"
ON = re.compile(rp.ON)
ADDRESSED = re.compile(r"\baddressed\b")
GONE = "gone.txt"
GONE_TEXT = "a file the branch deletes\n"


def threads_with(isolated, name: str, body: str) -> list[str]:
    review = rp.kept(isolated, name)
    return [tid for tid in review.threads if body in review.messages(tid)]


def opened_on_files(tab, server, name: str, direct: bool = False) -> None:
    tab.goto(rp.address(server, name))
    if direct:
        rp.direct(tab)
    rp.tab_button(tab, "files").click()
    expect(rp.tab_button(tab, "files")).to_have_class(ON)


def comment_on_the_file(scope, body: str):
    """Opens the composer of a thread on the file as a whole from the control in scope, writes the body and sends it;
    answers the composer."""
    scope.locator(cd("file-comment")).click()
    composer = scope.locator(cd("composer")).first
    expect(composer).to_be_visible()
    composer.locator("textarea").fill(body)
    composer.locator(cd("composer-submit")).click()
    return composer


def test_a_card_offers_a_comment_on_the_file(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    opened_on_files(tab, server, name, direct=True)
    for path in ("calc.py", "doc.md", "notes.txt"):
        expect(rp.card(tab, path).locator(f".card-head {cd('file-comment')}")).to_have_count(1)
    notes = rp.card(tab, "notes.txt")

    notes.locator(cd("file-comment")).click()

    composer = notes.locator(cd("composer"))
    expect(composer).to_be_visible()
    expect(composer.locator("textarea")).to_be_focused()
    assert rp.layout(notes)[:2] == ["composer", "line"]

    composer.locator("textarea").fill(BODY)
    composer.locator(cd("composer-submit")).click()

    expect(rp.whole_threads(notes)).to_contain_text(BODY)
    rp.pumped(tab, lambda: len(threads_with(isolated, name, BODY)) == 1, what="the thread in the review")
    (tid,) = threads_with(isolated, name, BODY)
    opening = rp.kept(isolated, name).threads[tid][0]
    assert (opening["anchor"], "lines" in opening) == (rp.whole("notes.txt", "new", head), False)
    expect(rp.thread(notes, tid)).to_have_attribute("data-whole", "true")
    assert rp.layout(notes)[0] == f"thread {tid}"


def test_the_thread_sits_at_the_top_of_its_card(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    first = server.new_thread(name, path="doc.md", side="new", lines=None, commit=head, body="First on the whole guide.")
    on_line = server.new_thread(name, path="doc.md", side="new", lines=(21, 21), commit=head, body="On the troubleshooting.")
    second = server.new_thread(name, path="doc.md", side="new", lines=None, commit=head, body="Second on the whole guide.")

    opened_on_files(tab, server, name)

    doc = rp.card(tab, "doc.md")
    expect(rp.whole_threads(doc)).to_have_count(2)
    expect(rp.thread(doc, on_line)).not_to_have_attribute("data-whole", "true")
    shown = rp.layout(doc)
    assert shown[:3] == [f"thread {first}", f"thread {second}", "line"], shown
    assert f"thread {on_line}" in shown[3:], shown
    expect(rp.whole_threads(rp.card(tab, "calc.py"))).to_have_count(0)


def test_scratch_keeps_it_a_draft_until_post_all(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    words = "Drafted on the whole calculator."
    opened_on_files(tab, server, name)
    expect(tab.locator("[data-cd=mode] [data-mode=scratch]")).to_have_class(ON)
    calc = rp.card(tab, "calc.py")
    before = rp.tip(isolated, name)

    comment_on_the_file(calc, words)

    drafted = calc.locator('[data-cd=draft][data-whole="true"]')
    expect(drafted).to_contain_text(words)
    rp.pumped(tab, lambda: [d["body"] for d in server.drafts(name)] == [words], what="the draft kept by the server")
    (draft,) = server.drafts(name)
    assert (draft["kind"], draft["anchor"]) == ("thread", rp.whole("calc.py", "new", head))
    assert rp.layout(calc)[0] == f"draft {draft['id']}"
    assert rp.tip(isolated, name) == before
    expect(rp.head(tab).locator(cd("post-all"))).to_have_text(re.compile(r"^\s*Post all\s*1\s*$"))

    rp.head(tab).locator(cd("post-all")).click()
    tab.locator("[data-cd=verdict][data-verdict=comment]").click()
    tab.locator("[data-cd=post-confirm]").click()

    rp.pumped(tab, lambda: len(threads_with(isolated, name, words)) == 1, what="the thread posted")
    (tid,) = threads_with(isolated, name, words)
    assert rp.kept(isolated, name).threads[tid][0]["anchor"] == rp.whole("calc.py", "new", head)
    assert g.commit_info(rp.store(isolated), g.review_ref(name)).parents == [before]
    expect(rp.thread(calc, tid)).to_have_attribute("data-whole", "true")
    expect(calc.locator(cd("draft"))).to_have_count(0)
    assert server.drafts(name) == []


def test_a_deleted_files_card_comments_on_the_old_side(repo, coduck, note, server, isolated, tab):
    g.commit_on_main(repo, {GONE: GONE_TEXT}, "Add a file the branch deletes")
    base = g.commit_of(repo.root, "main")
    name, _ = rp.branch_review(repo, coduck, note, "drop-the-old-file", "Drop the old file", files={GONE: None, "notes.txt": g.NOTES_ON_BRANCH})
    opened_on_files(tab, server, name, direct=True)
    gone = rp.card(tab, GONE)
    expect(gone.locator("[data-cd=line][data-side=old]").first).to_be_visible()

    comment_on_the_file(gone, BODY)

    rp.pumped(tab, lambda: len(threads_with(isolated, name, BODY)) == 1, what="the thread in the review")
    (tid,) = threads_with(isolated, name, BODY)
    opening = rp.kept(isolated, name).threads[tid][0]
    assert (opening["anchor"], "lines" in opening) == (rp.whole(GONE, "old", base), False)
    expect(rp.thread(gone, tid)).to_have_attribute("data-whole", "true")
    expect(rp.thread(gone, tid)).not_to_have_attribute("data-outdated", "true")
    assert rp.layout(gone)[0] == f"thread {tid}"


def test_the_read_only_view_of_a_file_offers_it_and_the_file_gets_a_card(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    head = rp.kept_on_both(repo, {"kept.txt": rp.numbered(12)})
    tab.goto(rp.address(server, name))
    rp.direct(tab)
    view = tab.locator(cd("blob", path="kept.txt"))

    tab.goto(rp.address(server, name, "/blob/kept.txt"))

    expect(view).to_be_visible()
    expect(view).to_contain_text("Line 12.")
    expect(rp.card(tab, "kept.txt")).to_have_count(0)

    comment_on_the_file(view, BODY)

    rp.pumped(tab, lambda: len(threads_with(isolated, name, BODY)) == 1, what="the thread in the review")
    (tid,) = threads_with(isolated, name, BODY)
    assert rp.kept(isolated, name).threads[tid][0]["anchor"] == rp.whole("kept.txt", "new", head)
    assert [(f["path"], f["status"]) for f in server.review(name)["unchangedFiles"]] == [("kept.txt", None)]

    tab.goto(rp.address(server, name))
    rp.tab_button(tab, "files").click()

    kept_card = rp.card(tab, "kept.txt")
    expect(kept_card.locator(".card-head [data-cd=unchanged]")).to_have_count(1)
    expect(rp.thread(kept_card, tid)).to_have_attribute("data-whole", "true")
    assert rp.layout(kept_card)[0] == f"thread {tid}"


def test_an_outdated_one_sits_at_the_top_of_its_card_or_at_the_end(repo, coduck, note, server, tab):
    name, worktree = rp.branch_review(repo, coduck, note, "outdate", "Change the notes and add a file", files={"notes.txt": g.NOTES_ON_BRANCH, "added.txt": "added on the branch\n"})
    head = g.head(worktree)
    on_notes = server.new_thread(name, path="notes.txt", side="new", lines=None, commit=head, body="Is the list still needed?")
    on_added = server.new_thread(name, path="added.txt", side="new", lines=None, commit=head, body="Is the new file needed?")
    g.commit_files(worktree, {"notes.txt": None, "added.txt": None}, "Drop the notes and the new file")
    assert [server.thread(name, tid)["outdated"] for tid in (on_notes, on_added)] == [True, True]

    opened_on_files(tab, server, name)

    notes = rp.card(tab, "notes.txt")
    expect(rp.thread(notes, on_notes)).to_have_attribute("data-outdated", "true")
    expect(rp.thread(notes, on_notes)).to_have_attribute("data-whole", "true")
    assert rp.layout(notes)[0] == f"thread {on_notes}"
    expect(rp.card(tab, "added.txt")).to_have_count(0)
    at_the_end = tab.locator(".card.stray")
    expect(rp.thread(at_the_end, on_added)).to_have_attribute("data-outdated", "true")
    expect(rp.thread(at_the_end, on_added)).to_have_attribute("data-whole", "true")


def test_the_balloon_counts_it(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    server.new_thread(name, path="doc.md", side="new", lines=(21, 21), commit=head, body="On the troubleshooting.")
    server.new_thread(name, path="doc.md", side="new", lines=None, commit=head, body="On the whole guide.")
    on_notes = server.new_thread(name, path="notes.txt", side="new", lines=None, commit=head, body="On the whole list.")
    settled = server.new_thread(name, path="calc.py", side="new", lines=None, commit=head, body="Settled already.")
    server.act_ok(name, "direct", "resolve", thread=settled)
    server.act_ok(name, "scratch", "thread", anchor=rp.whole("calc.py", "new", head), body="Drafted on the whole calculator.")

    opened_on_files(tab, server, name)

    for path, n in (("doc.md", "2"), ("notes.txt", "1"), ("calc.py", "1")):
        expect(rp.tree_entry(tab, path).locator(cd("tree-threads"))).to_have_text(n)

    server.act_ok(name, "direct", "resolve", thread=on_notes)

    expect(rp.tree_entry(tab, "notes.txt").locator(cd("tree-threads"))).to_have_count(0)


def test_its_address_opens_its_card(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    tid = server.new_thread(name, path="notes.txt", side="new", lines=None, commit=g.head(repo.worktree), body=BODY)
    coduck.ok(repo.worktree, "review", "reply", tid, note("It is, for the fourth item."))
    tab.context.grant_permissions(["clipboard-read", "clipboard-write"])
    shown = rp.thread(rp.card(tab, "notes.txt"), tid)

    tab.goto(rp.address(server, name, f"/thread/{tid}"))

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(shown).to_have_class(ADDRESSED)
    expect(shown).to_be_in_viewport()
    expect(shown).to_have_attribute("data-whole", "true")
    expect(tab.locator(".addressed")).to_have_count(1)

    tab.goto(rp.address(server, name, f"/thread/{tid}/2"))

    marked = shown.locator('[data-cd=message][data-number="2"]')
    expect(marked).to_have_class(ADDRESSED)
    expect(marked).to_contain_text("It is, for the fourth item.")

    shown.locator(cd("copy-thread-link")).click()

    rp.copied(tab, server.url(f"/reviews/{name}/thread/{tid}"))
    assert urlsplit(tab.url).path == f"/reviews/{name}/thread/{tid}/2"


def test_a_suggestion_in_it_shows_as_code_with_no_apply(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    on_file = server.new_thread(name, path="notes.txt", side="new", lines=None, commit=head, body="Shorter:\n\n```suggestion\nalpha\n```")
    on_line = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Shorter:\n\n```suggestion\nfour\n```")

    opened_on_files(tab, server, name)

    notes = rp.card(tab, "notes.txt")
    expect(rp.thread(notes, on_file).locator("pre").first).to_contain_text("alpha")
    expect(rp.thread(notes, on_file).locator(cd("apply"))).to_have_count(0)
    expect(rp.thread(notes, on_line).locator(cd("apply"))).to_have_count(1)


# ==== one activation at a time, redraws and failures


def test_a_double_click_on_comment_posts_once(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    opened_on_files(tab, server, name, direct=True)
    calc = rp.card(tab, "calc.py")
    held = rp.held(tab, "POST", f"/api/reviews/{name}/actions")
    calc.locator(cd("file-comment")).click()
    composer = calc.locator(cd("composer")).first
    composer.locator("textarea").fill(BODY)

    composer.locator(cd("composer-submit")).dblclick()
    rp.pumped(tab, lambda: held.seen >= 1, what="the thread sent")
    held.release()

    expect(rp.whole_threads(calc)).to_have_count(1)
    rp.pumped(tab, lambda: len(threads_with(isolated, name, BODY)) == 1, what="the thread in the review")
    assert held.seen == 1
    assert len(threads_with(isolated, name, BODY)) == 1


def test_an_agents_thread_on_a_file_shows_without_a_reload_and_keeps_a_comment_being_written(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    opened_on_files(tab, server, name)
    calc, notes = rp.card(tab, "calc.py"), rp.card(tab, "notes.txt")
    calc.locator(cd("file-comment")).click()
    field = calc.locator(cd("composer")).first.locator("textarea")
    field.fill("Half a thought on the calculator")

    coduck.ok(repo.worktree, "review", "comment", "notes.txt", note("Is the list still needed?"))

    expect(rp.whole_threads(notes)).to_contain_text("Is the list still needed?")
    expect(field).to_have_value("Half a thought on the calculator")
    expect(field).to_be_focused()


def test_a_failed_post_says_so_and_keeps_the_comment(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    opened_on_files(tab, server, name, direct=True)
    calc = rp.card(tab, "calc.py")
    refused = rp.failed(tab, "POST", f"/api/reviews/{name}/actions", error="the review could not be written")
    before = rp.tip(isolated, name)

    composer = comment_on_the_file(calc, BODY)

    expect(rp.say(tab, "the review could not be written")).to_be_visible()
    expect(composer.locator("textarea")).to_have_value(BODY)
    expect(rp.whole_threads(calc)).to_have_count(0)
    assert len(refused) == 1
    assert rp.tip(isolated, name) == before

    composer.locator(cd("composer-submit")).click()

    expect(rp.whole_threads(calc)).to_contain_text(BODY)
    rp.pumped(tab, lambda: len(threads_with(isolated, name, BODY)) == 1, what="the thread posted at the second try")
    (tid,) = threads_with(isolated, name, BODY)
    assert rp.kept(isolated, name).threads[tid][0]["author"] == pf.REVIEWER
