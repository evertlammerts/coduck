"""The page's edits of files and the description, applied suggestions, the base, merging and closing, and finished
reviews."""

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
from conftest import AGENT, REVIEWER

expect.set_options(timeout=10_000)

LAST_PARAGRAPH = "The last paragraph ends the guide."


@pytest.fixture
def page(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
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


def wait_for(page, check, timeout: float = 10) -> None:
    for _ in range(int(timeout * 10)):
        if check():
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"not true within {timeout} seconds")


def open_files(page, server, repo, mode: str) -> None:
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator(f"[data-rl=mode] [data-mode={mode}]").click()
    page.locator("[data-rl=tab][data-tab=files]").click()


def doc(page):
    return page.locator('[data-rl=file][data-path="doc.md"]')


def edit_doc(page, text: str) -> None:
    doc(page).locator("[data-rl=edit-file]").click()
    editor = page.locator("[data-rl=editor]")
    editor.locator("textarea").fill(text)
    expect(editor.locator(".de-preview")).to_contain_text(text.split("\n")[0].lstrip("# "))


def test_an_edit_of_a_markdown_file_is_a_pending_edit_on_its_card_and_in_the_tree_and_can_be_withdrawn(repo, server, page):
    head = g.head(repo.worktree)
    open_files(page, server, repo, "direct")
    expect(page.locator('[data-rl=file][data-path="calc.py"] [data-rl=edit-file]')).to_have_count(0)
    edited = g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Evert's last words.")

    edit_doc(page, edited)
    expect(page.locator("[data-rl=editor] .de-preview")).to_contain_text("Evert's last words.")
    page.locator("[data-rl=editor-save]").click()

    expect(page.locator("[data-rl=editor]")).to_have_count(0)
    (eid,) = g.read_review(repo.root, 1).edits
    review = g.read_review(repo.root, 1)
    assert (review.edits[eid]["state"], review.edits[eid]["commit"]) == ("pending", head)
    assert g.apply_patch(repo.root, head, review.patches[eid], "doc.md") == edited
    pending = doc(page).locator(f'[data-rl=pending-edit][data-edit="{eid}"]')
    expect(pending).to_contain_text("+Evert's last words.")
    expect(page.locator('.tfile[data-path="doc.md"] [data-rl=tree-edit]')).to_have_count(1)
    assert g.rev_parse(repo.root, "feature") == head

    pending.locator("[data-rl=withdraw]").click()

    expect(doc(page).locator("[data-rl=pending-edit]")).to_have_count(0)
    expect(page.locator('.tfile[data-path="doc.md"] [data-rl=tree-edit]')).to_have_count(0)
    assert g.read_review(repo.root, 1).edits[eid]["state"] == "withdrawn"


def test_a_file_edit_in_scratch_mode_is_a_draft_that_can_be_edited_until_post_all(repo, server, page):
    ref_before = g.rev_parse(repo.root, "refs/redline/1")
    open_files(page, server, repo, "scratch")

    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A first try."))
    page.locator("[data-rl=editor-save]").click()

    drafted = doc(page).locator("[data-rl=edit-draft]")
    expect(drafted).to_have_count(1)
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    drafted.locator("[data-act=edit-file]").click()
    expect(page.locator("[data-rl=editor] textarea")).to_have_value(g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A first try."))
    page.locator("[data-rl=editor] textarea").fill(g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A second try."))
    expect(page.locator("[data-rl=editor-save]")).to_have_text("Update draft")
    page.locator("[data-rl=editor-save]").click()
    wait_for(page, lambda: [d["text"] for d in server.drafts(repo.name, 1)] == [g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A second try.")])

    page.locator("[data-rl=post-all]").click()
    page.locator("[data-rl=post-confirm]").click()

    wait_for(page, lambda: g.rev_parse(repo.root, "refs/redline/1") != ref_before)
    (edit,) = g.read_review(repo.root, 1).patches.values()
    assert "+A second try." in edit
    expect(doc(page).locator("[data-rl=pending-edit]")).to_contain_text("+A second try.")


def test_the_description_is_edited_with_a_preview_as_a_draft_or_at_once(repo, server, page):
    page.goto(server.url(f"/r/{repo.name}/1"))
    drafted = g.DESCRIPTION + "\nA drafted paragraph.\n"

    page.locator("[data-rl=edit-description]").click()
    page.locator("[data-rl=editor] textarea").fill(drafted)
    expect(page.locator("[data-rl=editor] .de-preview")).to_contain_text("A drafted paragraph.")
    page.locator("[data-rl=editor-save]").click()

    expect(page.locator("[data-rl=describe-draft]")).to_have_count(1)
    assert g.read_review(repo.root, 1).description == g.DESCRIPTION
    assert [d["text"] for d in server.drafts(repo.name, 1)] == [drafted]

    page.locator("[data-rl=describe-draft] [data-act=draft-delete]").click()
    expect(page.locator("[data-rl=describe-draft]")).to_have_count(0)
    page.locator("[data-rl=mode] [data-mode=direct]").click()
    page.locator("[data-rl=edit-description]").click()
    page.locator("[data-rl=editor] textarea").fill("# A new title\n\nWritten at once.\n")
    page.locator("[data-rl=editor-save]").click()

    expect(page.locator(".desc-inner")).to_contain_text("Written at once.")
    expect(page.locator(".prhead h1")).to_contain_text("A new title")
    assert g.read_review(repo.root, 1).description == "# A new title\n\nWritten at once.\n"


def test_apply_shows_on_a_suggestion_that_fits_and_makes_a_pending_edit(repo, server, page):
    head = g.head(repo.worktree)
    version = g.rev_parse(repo.root, "refs/redline/1")
    block = "```suggestion\nIt fails loudly.\n```"
    fits = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(21, 22), commit=head, body=f"Shorter:\n\n{block}")
    two = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(13, 13), commit=head, body=f"{block}\n\n{block}")
    on_description = server.new_thread(repo.name, 1, path=None, side="new", lines=(1, 1), commit=version, body=f"Retitle:\n\n{block}")
    open_files(page, server, repo, "direct")

    thread = page.locator(f'[data-rl=thread][data-thread="{fits}"]')
    expect(thread.locator("[data-rl=apply]")).to_have_count(1)
    expect(page.locator(f'[data-rl=thread][data-thread="{two}"] .rl-suggestion')).to_have_count(2)
    expect(page.locator(f'[data-rl=thread][data-thread="{two}"] [data-rl=apply]')).to_have_count(0)
    thread.locator("[data-rl=apply]").click()

    expect(thread.locator(".rl-sg-applied")).to_have_count(1)
    expect(thread.locator("[data-rl=apply]")).to_have_count(0)
    review = g.read_review(repo.root, 1)
    assert review.threads[fits][-1] == review.threads[fits][-1] | {"type": "apply", "message": 0}
    (eid,) = review.edits
    expect(doc(page).locator(f'[data-rl=pending-edit][data-edit="{eid}"]')).to_contain_text("+It fails loudly.")
    page.locator("[data-rl=tab][data-tab=overview]").click()
    expect(page.locator(f'[data-rl=thread][data-thread="{on_description}"] .rl-suggestion')).to_have_count(1)
    expect(page.locator(f'[data-rl=thread][data-thread="{on_description}"] [data-rl=apply]')).to_have_count(0)


def test_a_drafted_apply_is_shown_on_its_thread_and_can_be_dropped(repo, server, page):
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(21, 22), commit=head, body="```suggestion\nIt fails loudly.\n```")
    ref_before = g.rev_parse(repo.root, "refs/redline/1")
    open_files(page, server, repo, "scratch")
    thread = page.locator(f'[data-rl=thread][data-thread="{tid}"]')

    thread.locator("[data-rl=apply]").click()

    expect(thread.locator("[data-rl=draft-state]")).to_contain_text("Applies the suggestion")
    expect(thread.locator("[data-rl=apply]")).to_have_count(0)
    expect(page.locator('.tfile[data-path="doc.md"] [data-rl=tree-edit]')).to_have_count(1)
    assert [d["kind"] for d in server.drafts(repo.name, 1)] == ["apply"]
    thread.locator("[data-rl=draft-state] [data-act=draft-delete]").click()
    expect(thread.locator("[data-rl=apply]")).to_have_count(1)
    assert server.drafts(repo.name, 1) == []
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before


def test_merge_in_the_page_waits_for_drafts_shows_a_refusal_and_finishes_the_review(repo, server, page):
    draft = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Not posted yet.").json["id"]
    main_before = g.rev_parse(repo.root, "main")
    page.goto(server.url(f"/r/{repo.name}/1"))
    finish = page.locator("[data-rl=finish]")

    expect(finish.locator("[data-rl=finish-held]")).to_contain_text("draft")
    expect(finish.locator("[data-rl=merge]")).to_be_disabled()
    page.locator(f'[data-act=draft-delete][data-id="{draft}"]').click()
    expect(finish.locator("[data-rl=finish-held]")).to_have_count(0)
    page.locator('textarea[data-key="conv"]').fill("Typed, not sent.")
    expect(finish.locator("[data-rl=merge]")).to_be_disabled()
    page.locator('.composer[data-key="conv"] [data-act=cmp-cancel]').click()

    g.switch(repo.root, "main")
    finish.locator("[data-rl=merge]").click()
    finish.locator("[data-rl=finish-confirm]").click()

    expect(finish.locator("[data-rl=finish-error]")).to_contain_text("checked out")
    assert g.rev_parse(repo.root, "main") == main_before
    g.detach(repo.root)
    finish.locator("[data-rl=merge]").click()
    finish.locator("[data-rl=finish-confirm]").click()

    expect(page.locator(".prhead .state")).to_have_text("Merged")
    expect(finish).to_contain_text("Merged")
    assert g.commit_info(repo.root, "main").parents == [main_before, g.head(repo.worktree)]
    expect(page.locator("[data-rl=finished]")).to_contain_text("messages post at once")
    expect(page.locator("[data-rl=post-all], [data-act=open-post]")).to_have_count(0)
    expect(page.locator("[data-rl=mode]")).to_have_count(0)


def test_merge_waits_in_the_page_for_pending_edits_and_close_does_not(repo, server, page):
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    page.goto(server.url(f"/r/{repo.name}/1"))
    finish = page.locator("[data-rl=finish]")

    expect(finish.locator("[data-rl=finish-pending]")).to_contain_text("withdraw it, or have the agent take it in with redline pull")
    expect(finish.locator("[data-rl=merge]")).to_be_disabled()
    expect(finish.locator("[data-rl=close]")).to_be_enabled()
    page.locator("[data-rl=mode] [data-mode=direct]").click()
    page.locator("[data-rl=tab][data-tab=files]").click()
    page.locator("[data-rl=withdraw]").click()
    expect(page.locator("[data-rl=pending-edit]")).to_have_count(0)
    page.locator("[data-rl=tab][data-tab=overview]").click()

    expect(finish.locator("[data-rl=finish-pending]")).to_have_count(0)
    expect(finish.locator("[data-rl=merge]")).to_be_enabled()


def test_a_closed_review_takes_only_messages_and_they_post_at_once(repo, server, page):
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(21, 22), commit=head, body="```suggestion\nIt fails loudly.\n```")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=mode] [data-mode=scratch]").click()
    expect(page.locator("[data-rl=finish-pending]")).to_contain_text("Merge waits for 1 edit of yours")

    page.locator("[data-rl=finish] [data-rl=close]").click()
    page.locator("[data-rl=finish] [data-rl=finish-confirm]").click()

    expect(page.locator(".prhead .state")).to_have_text("Closed")
    expect(page.locator("[data-rl=edit-description]")).to_have_count(0)
    page.locator('textarea[data-key="conv"]').fill("Thanks all the same.")
    page.locator('.composer[data-key="conv"] [data-rl=composer-submit]').click()
    expect(page.locator(".timeline")).to_contain_text("Thanks all the same.")
    assert g.read_review(repo.root, 1).messages("conversation") == ["Thanks all the same."]
    assert server.drafts(repo.name, 1) == []
    page.locator("[data-rl=tab][data-tab=files]").click()
    thread = page.locator(f'[data-rl=thread][data-thread="{tid}"]')
    expect(thread).to_have_count(1)
    for hidden in ("[data-rl=apply]", "[data-act=resolve]"):
        expect(thread.locator(hidden)).to_have_count(0)
    thread.locator("[data-act=open-reply]").click()
    expect(thread.locator("[data-rl=composer]")).to_contain_text("messages post at once")
    expect(thread.locator("[data-act=cmp-suggest]")).to_have_count(0)
    expect(page.locator("[data-rl=edit-file], [data-rl=withdraw], [data-rl=tree-edit]")).to_have_count(0)
    expect(page.locator("[data-rl=pending-edit]")).to_contain_text("Never taken in")
    expect(page.locator("[data-act=line]")).to_have_count(0)
    expect(page.locator("[data-rl=line]").first).to_be_visible()


def test_an_editor_outlives_no_draft_it_was_opened_on(repo, server, page):
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=edit-description]").click()
    page.locator("[data-rl=editor] textarea").fill(g.DESCRIPTION + "\nFirst words.\n")
    page.locator("[data-rl=editor-save]").click()
    page.locator("[data-rl=describe-draft] [data-act=edit-description]").click()
    expect(page.locator("[data-rl=editor-save]")).to_have_text("Update draft")

    page.locator("[data-rl=post-all]").click()
    page.locator("[data-rl=post-confirm]").click()

    expect(page.locator("[data-rl=editor]")).to_have_count(0)
    wait_for(page, lambda: g.read_review(repo.root, 1).description == g.DESCRIPTION + "\nFirst words.\n")
    page.locator("[data-rl=tab][data-tab=files]").click()
    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A drafted edit."))
    page.locator("[data-rl=editor-save]").click()
    expect(doc(page).locator("[data-rl=edit-draft]")).to_have_count(1)
    doc(page).locator("[data-rl=edit-draft] [data-act=edit-file]").click()
    page.locator(".modal-head [data-act=modal-close]").click()
    server.post_all(repo.name, 1, "comment").expect_ok()
    expect(doc(page).locator("[data-rl=pending-edit]")).to_contain_text("+A drafted edit.")

    doc(page).locator("[data-rl=edit-file]").first.click()
    expect(page.locator("[data-rl=editor-save]")).not_to_have_text("Update draft")
    page.locator("[data-rl=editor] textarea").fill(g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A second edit."))
    page.locator("[data-rl=editor-save]").click()

    wait_for(page, lambda: [d["kind"] for d in server.drafts(repo.name, 1)] == ["edit"])
    assert "A second edit." in server.drafts(repo.name, 1)[0]["text"]
    expect(page.locator("#toast")).not_to_contain_text("no draft")


def test_a_file_editor_holds_still_while_its_edit_is_saved_at_once(repo, server, page):
    open_files(page, server, repo, "direct")
    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Saved at once."))
    held = []
    page.route("**/actions", lambda route: held.append(route))
    page.locator("[data-rl=editor-save]").click()
    wait_for(page, lambda: held)

    textarea = page.locator("[data-rl=editor] textarea")
    assert textarea.evaluate("(ta) => ta.readOnly")
    expect(page.locator("[data-rl=editor-save]")).to_be_disabled()
    held[0].continue_()

    expect(page.locator("[data-rl=editor]")).to_have_count(0)
    (patch,) = g.read_review(repo.root, 1).patches.values()
    assert "+Saved at once." in patch


class Held:
    """Holds the first matching request after it is armed, until released."""

    def __init__(self, page, pattern: str, matches=lambda url: True) -> None:
        self.armed = False
        self.routes: list = []
        self.matches = matches
        page.route(pattern, self.handle)

    def handle(self, route) -> None:
        if self.armed and not self.routes and self.matches(route.request.url):
            self.routes.append(route)
        else:
            route.continue_()

    def release(self) -> None:
        self.routes[0].continue_()


def test_text_typed_after_a_save_answers_and_before_the_refresh_stays(repo, server, page):
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=edit-description]").click()
    page.locator("[data-rl=editor] textarea").fill(g.DESCRIPTION + "\nSaved words.\n")
    held = Held(page, "**/version")
    held.armed = True
    page.locator("[data-rl=editor-save]").click()
    wait_for(page, lambda: held.routes)

    page.locator("[data-rl=editor] textarea").fill(g.DESCRIPTION + "\nSaved words.\n\nWords typed during the refresh.\n")
    held.release()

    wait_for(page, lambda: [d["text"] for d in server.drafts(repo.name, 1)] == [g.DESCRIPTION + "\nSaved words.\n"])
    expect(page.locator("[data-rl=editor-save]")).to_have_text("Update draft")
    expect(page.locator("[data-rl=editor] textarea")).to_have_value(g.DESCRIPTION + "\nSaved words.\n\nWords typed during the refresh.\n")
    expect(page.locator("[data-rl=editor-save]")).to_be_enabled()


def test_post_all_keeps_an_editor_whose_draft_went_in_another_tab(repo, server, page):
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=edit-description]").click()
    page.locator("[data-rl=editor] textarea").fill(g.DESCRIPTION + "\nDrafted.\n")
    page.locator("[data-rl=editor-save]").click()
    page.locator("[data-rl=describe-draft] [data-act=edit-description]").click()
    page.locator("[data-rl=editor] textarea").fill(g.DESCRIPTION + "\nDrafted, then more.\n")
    (draft,) = server.drafts(repo.name, 1)

    server.delete(f"/api/reviews/{repo.name}/1/drafts/{draft['id']}").expect_ok()
    expect(page.locator("[data-rl=editor-save]")).to_have_text("Save draft")
    page.locator("[data-rl=post-all]").click()
    page.locator("[data-rl=verdict][data-verdict=approve]").click()
    page.locator("[data-rl=post-confirm]").click()

    wait_for(page, lambda: [e["type"] for e in g.read_review(repo.root, 1).threads.get("conversation", [])] == ["verdict"])
    expect(page.locator("[data-rl=editor] textarea")).to_have_value(g.DESCRIPTION + "\nDrafted, then more.\n")


def test_a_file_editor_stays_in_reach_when_its_file_leaves_the_diff(repo, server, page):
    open_files(page, server, repo, "direct")
    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Kept while the file goes."))
    page.locator(".modal-head [data-act=modal-close]").click()

    g.commit_files(repo.worktree, {"doc.md": g.DOC}, "Restore the guide")

    kept = page.locator(".card.stray [data-rl=kept-editor]")
    expect(kept).to_have_count(1)
    kept.locator("[data-act=edit-file]").click()
    expect(page.locator("[data-rl=editor] textarea")).to_have_value(g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Kept while the file goes."))
    page.locator(".modal-head [data-act=modal-close]").click()
    page.locator(".card.stray [data-rl=kept-editor] [data-act=editor-cancel]").click()
    expect(page.locator("[data-rl=kept-editor]")).to_have_count(0)


def test_a_drafted_withdraw_of_an_edit_taken_meanwhile_can_be_dropped(repo, redline, server, page):
    head = g.head(repo.worktree)
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    (edit,) = g.read_review(repo.root, 1).edits
    server.act_ok(repo.name, 1, "scratch", "withdraw", edit=edit)
    redline.ok(repo.worktree, "pull")
    open_files(page, server, repo, "scratch")

    drafted = page.locator("[data-rl=withdraw-draft]")
    expect(drafted).to_contain_text("taken")
    drafted.locator("[data-act=draft-delete]").click()

    expect(page.locator("[data-rl=withdraw-draft]")).to_have_count(0)
    assert server.drafts(repo.name, 1) == []


def test_an_unsent_summary_holds_merge_and_close_until_it_is_discarded(repo, server, page):
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=post-all]").click()
    page.locator('textarea[data-key="summary"]').fill("A summary not posted yet.")
    page.locator(".modal-head [data-act=modal-close]").click()
    finish = page.locator("[data-rl=finish]")

    expect(finish.locator("[data-rl=finish-held]")).to_contain_text("summary")
    expect(finish.locator("[data-rl=merge]")).to_be_disabled()
    expect(finish.locator("[data-rl=close]")).to_be_disabled()
    finish.locator("[data-rl=summary-discard]").click()

    expect(finish.locator("[data-rl=finish-held]")).to_have_count(0)
    expect(finish.locator("[data-rl=close]")).to_be_enabled()


def test_a_queued_close_checks_the_hold_again_when_its_turn_comes(repo, redline, server, note, page):
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(page.locator("[data-rl=finish] [data-rl=close]")).to_be_enabled()
    held = Held(page, "**/api/reviews/**", lambda url: url.endswith(f"/api/reviews/{repo.name}/1"))
    held.armed = True
    redline.ok(repo.worktree, "reply", "conversation", note("A reply that starts a refresh."))
    wait_for(page, lambda: held.routes)

    page.locator("[data-rl=finish] [data-rl=close]").click()
    page.locator("[data-rl=finish] [data-rl=finish-confirm]").click()
    page.locator('textarea[data-key="conv"]').fill("Typed while the close waited.")
    held.release()

    expect(page.locator("[data-rl=finish-error]")).to_contain_text("Send, save or cancel")
    assert g.read_review(repo.root, 1).review["state"] == "open"
    expect(page.locator('textarea[data-key="conv"]')).to_have_value("Typed while the close waited.")


def test_apply_is_not_offered_for_a_suggestion_that_changes_nothing(repo, server, page):
    head = g.head(repo.worktree)
    same = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="As it is:\n\n```suggestion\ndelta\n```")
    other = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(3, 3), commit=head, body="Louder:\n\n```suggestion\nGAMMA\n```")
    open_files(page, server, repo, "direct")

    expect(page.locator(f'[data-rl=thread][data-thread="{other}"] [data-rl=apply]')).to_have_count(1)
    expect(page.locator(f'[data-rl=thread][data-thread="{same}"] .rl-suggestion')).to_have_count(1)
    expect(page.locator(f'[data-rl=thread][data-thread="{same}"] [data-rl=apply]')).to_have_count(0)


def test_a_failed_apply_can_be_tried_again(repo, server, page):
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="```suggestion\nDELTA\n```")
    open_files(page, server, repo, "direct")
    failed = []

    def fail_once(route) -> None:
        if failed:
            route.continue_()
        else:
            failed.append(route.request.url)
            route.fulfill(status=503, content_type="application/json", body='{"error": "down for a moment"}')

    page.route("**/actions", fail_once)
    apply = page.locator(f'[data-rl=thread][data-thread="{tid}"] [data-rl=apply]')
    apply.click()
    expect(page.locator("#toast")).to_contain_text("down for a moment")
    expect(apply).to_be_enabled()
    apply.click()

    expect(page.locator(f'[data-rl=thread][data-thread="{tid}"] .rl-sg-applied')).to_have_count(1)
    assert len(g.read_review(repo.root, 1).edits) == 1


def test_editors_open_when_the_review_finishes_elsewhere_keep_their_text_and_save_nothing(repo, server, page):
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=mode] [data-mode=direct]").click()
    page.locator("[data-rl=edit-description]").click()
    page.locator("[data-rl=editor] textarea").fill(g.DESCRIPTION + "\nNot saved before the close.\n")

    server.close(repo.name, 1).expect_ok()

    expect(page.locator(".prhead .state")).to_have_text("Closed")
    expect(page.locator("[data-rl=editor] textarea")).to_have_value(g.DESCRIPTION + "\nNot saved before the close.\n")
    expect(page.locator("[data-rl=editor-save]")).to_be_disabled()
    expect(page.locator(".desc-card")).to_contain_text("can no longer be saved")


def test_apply_is_offered_for_a_suggestion_that_removes_a_blank_line(repo, server, page):
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(2, 2), commit=head, body="No gap here:\n\n```suggestion\n```")
    open_files(page, server, repo, "direct")

    page.locator(f'[data-rl=thread][data-thread="{tid}"] [data-rl=apply]').click()

    expect(page.locator(f'[data-rl=thread][data-thread="{tid}"] .rl-sg-applied')).to_have_count(1)
    (edit,) = g.read_review(repo.root, 1).edits.values()
    assert edit["path"] == "doc.md"


def test_a_file_editor_cancelled_in_its_modal_leaves_no_control_behind_when_its_file_left_the_diff(repo, server, page):
    open_files(page, server, repo, "direct")
    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Kept while the file goes."))
    page.locator(".modal-head [data-act=modal-close]").click()
    g.commit_files(repo.worktree, {"doc.md": g.DOC}, "Restore the guide")
    kept = page.locator(".card.stray [data-rl=kept-editor]")
    kept.locator("[data-act=edit-file]").click()

    page.locator(".modal-foot [data-act=editor-cancel]").click()

    expect(page.locator("[data-rl=editor]")).to_have_count(0)
    expect(kept).to_have_count(0)


def test_the_base_shows_short_and_changes_in_the_page_and_by_command(repo, redline, server, note, page):
    followup = g.branch_worktree(repo, "followup", {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", start="feature")
    redline.ok(followup, "open", note("# Add a fifth note\n"))
    page.goto(server.url(f"/r/{repo.name}/2"))
    base = page.locator(".topbar [data-rl=base]")
    expect(base).to_have_text("main")
    expect(base).to_have_attribute("data-remote", "false")
    page.locator("[data-rl=tab][data-tab=files]").click()
    expect(page.locator("[data-rl=file]")).to_have_count(3)

    page.locator("[data-rl=change-base]").click()
    field = page.locator("[data-rl=base-input]")
    expect(field).to_have_value("refs/heads/main")
    field.fill("nowhere")
    page.locator("[data-rl=base-confirm]").click()
    expect(page.locator("[data-rl=base-error]")).to_contain_text("nowhere")
    assert g.read_review(repo.root, 2).review["base"] == "refs/heads/main"
    field.fill("feature")
    field.press("Enter")

    expect(page.locator("[data-rl=base-input]")).to_have_count(0)
    expect(base).to_have_text("feature")
    expect(page.locator("[data-rl=file]")).to_have_count(1)
    expect(page.locator('[data-rl=file][data-path="notes.txt"]')).to_have_count(1)
    review = g.read_review(repo.root, 2)
    assert review.review["base"] == "refs/heads/feature"
    assert [(e["type"], e["author"], e["to"]) for e in review.threads["conversation"]] == [("base", REVIEWER, "refs/heads/feature")]
    assert g.commit_info(repo.root, "refs/redline/2").author_name == REVIEWER

    redline.ok(followup, "base", "main")

    expect(base).to_have_text("main")
    page.locator("[data-rl=tab][data-tab=overview]").click()
    events = page.locator("[data-rl=base-event]")
    expect(events).to_have_count(2)
    expect(events.nth(0)).to_contain_text(f"{REVIEWER} changed the base from main to feature")
    expect(events.nth(1)).to_contain_text(f"{AGENT} changed the base from feature to main")


def test_a_remote_tracking_base_shows_as_one_and_merge_says_why_it_is_not_offered(repo, redline, server, note, page):
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(second, "open", "-b", "origin/main", note("# Add an unrelated file\n"))
    page.goto(server.url(f"/r/{repo.name}/2"))
    finish = page.locator("[data-rl=finish]")

    expect(page.locator(".topbar [data-rl=base]")).to_have_text("origin/main")
    expect(page.locator(".topbar [data-rl=base]")).to_have_attribute("data-remote", "true")
    expect(finish.locator("[data-rl=finish-base]")).to_contain_text("origin/main is a remote tracking branch")
    expect(finish.locator("[data-rl=merge]")).to_be_disabled()
    expect(finish.locator("[data-rl=close]")).to_be_enabled()

    page.goto(server.url("/"))
    rows = page.locator("[data-rl=row] [data-rl=base]")
    expect(rows).to_have_text(["main", "origin/main"])


def test_a_review_whose_base_is_gone_says_so_until_its_base_is_changed_in_the_page(repo, redline, server, note, page):
    g.create_branch(repo.root, "to-delete", "main")
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(second, "open", "-b", "to-delete", note("# Add an unrelated file\n"))
    g.delete_branch(repo.root, "to-delete")
    page.goto(server.url(f"/r/{repo.name}/2"))

    expect(page.locator("[data-rl=no-span]")).to_contain_text("to-delete is gone; change the base")
    page.locator("[data-rl=change-base]").click()
    page.locator("[data-rl=base-input]").fill("main")
    page.locator("[data-rl=base-confirm]").click()

    expect(page.locator("[data-rl=no-span]")).to_have_count(0)
    page.locator("[data-rl=tab][data-tab=files]").click()
    expect(page.locator('[data-rl=file][data-path="extra.txt"]')).to_have_count(1)
    assert g.read_review(repo.root, 2).review["base"] == "refs/heads/main"


def test_an_unchanged_base_field_names_the_branch_the_review_is_against(repo, redline, server, note, page):
    main = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", main)
    g.create_branch(repo.root, "origin/main", "main")
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(second, "open", "-b", "refs/remotes/origin/main", note("# Add an unrelated file\n"))
    page.goto(server.url(f"/r/{repo.name}/2"))
    ref_before = g.rev_parse(repo.root, "refs/redline/2")

    page.locator("[data-rl=change-base]").click()
    expect(page.locator("[data-rl=base-input]")).to_have_value("refs/remotes/origin/main")
    page.locator("[data-rl=base-confirm]").click()

    expect(page.locator("[data-rl=base-input]")).to_have_count(0)
    assert g.read_review(repo.root, 2).review["base"] == "refs/remotes/origin/main"
    assert g.rev_parse(repo.root, "refs/redline/2") == ref_before


def test_the_base_field_holds_still_while_it_is_sent_and_a_draft_deletion_leaves_it_open(repo, redline, server, note, page):
    draft = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft to drop.").json["id"]
    page.goto(server.url(f"/r/{repo.name}/1"))
    held = []
    page.route(f"**/api/reviews/{repo.name}/1/drafts/*", lambda route: held.append(route))
    page.locator(f'[data-act=draft-delete][data-id="{draft}"]').click()
    wait_for(page, lambda: held)
    page.locator("[data-rl=change-base]").click()
    page.locator("[data-rl=base-input]").fill("feature-x")

    held[0].continue_()

    expect(page.locator(f'[data-act=draft-delete][data-id="{draft}"]')).to_have_count(0)
    expect(page.locator("[data-rl=base-input]")).to_have_value("feature-x")
    sent = []
    page.route(f"**/api/reviews/{repo.name}/1/base", lambda route: sent.append(route))
    page.locator("[data-rl=base-input]").fill("main")
    page.locator("[data-rl=base-confirm]").click()
    wait_for(page, lambda: sent)
    expect(page.locator("[data-rl=base-input]")).to_be_disabled()
    expect(page.locator("[data-rl=base-confirm]")).to_be_disabled()
    sent[0].continue_()
    expect(page.locator("[data-rl=base-input]")).to_have_count(0)


def test_a_base_change_whose_refresh_fails_says_so_with_the_base_it_made(repo, redline, server, note, page):
    page.goto(server.url(f"/r/{repo.name}/1"))
    g.create_branch(repo.root, "stable", "main")
    failing = []

    def fail_once(route) -> None:
        if failing:
            route.continue_()
        else:
            failing.append(route)
            route.fulfill(status=500, body='{"error": "down for a moment"}')

    page.locator("[data-rl=change-base]").click()
    page.route(f"**/api/reviews/{repo.name}/1/version", fail_once)
    page.locator("[data-rl=base-input]").fill("stable")
    page.locator("[data-rl=base-confirm]").click()

    expect(page.locator("#toast")).to_contain_text("against stable now, but the page could not refresh")
    expect(page.locator(".topbar [data-rl=base]")).to_have_text("stable")
    assert g.read_review(repo.root, 1).review["base"] == "refs/heads/stable"


def test_a_drafted_description_and_a_drafted_file_edit_show_what_they_would_post(repo, server, page):
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=mode] [data-mode=scratch]").click()
    drafted = g.DESCRIPTION.replace("The notes gain a fourth item.", "The notes gain a fourth item, delta.")
    page.locator("[data-rl=edit-description]").click()
    page.locator("[data-rl=editor] textarea").fill(drafted)
    page.locator("[data-rl=editor-save]").click()
    server.act_ok(repo.name, 1, "scratch", "edit", path="doc.md", commit=g.head(repo.worktree), text=g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Evert's last words."))

    for reloaded in (False, True):
        if reloaded:
            page.reload()
        change = page.locator("[data-rl=describe-draft-change]")
        expect(change.locator(".edit-diff")).to_contain_text("-The notes gain a fourth item.")
        expect(change.locator(".edit-diff")).to_contain_text("+The notes gain a fourth item, delta.")
        expect(change.locator("[data-rl=describe-draft-text]")).to_contain_text("The guide gains a section on troubleshooting")
        expect(page.locator(".desc-inner")).not_to_contain_text("delta")
    page.locator("[data-rl=tab][data-tab=files]").click()
    expect(doc(page).locator("[data-rl=edit-draft] .edit-diff")).to_contain_text("+Evert's last words.")
    expect(doc(page).locator("[data-rl=edit-draft] .edit-diff")).to_contain_text(f"-{LAST_PARAGRAPH}")
    assert g.read_review(repo.root, 1).description == g.DESCRIPTION
