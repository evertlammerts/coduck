"""The page's edits of files and the description, applied suggestions, the base, marking a review done, and finished
reviews."""

import re
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import reviewpage as rp
import statefixtures as sf
from conftest import AGENT, REVIEWER

expect.set_options(timeout=10_000)

LAST_PARAGRAPH = "The last paragraph ends the guide."


@pytest.fixture
def name(repo, coduck, note) -> str:
    """The name of the review of the demo repo's branch, opened before the page."""
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


@pytest.fixture
def store(isolated) -> Path:
    return sf.state_path(isolated)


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


def wait_for(page, check, timeout: float = 10) -> None:
    for _ in range(int(timeout * 10)):
        if check():
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"not true within {timeout} seconds")


def open_files(page, server, name: str, mode: str) -> None:
    page.goto(server.url(f"/reviews/{name}"))
    page.locator(f"[data-cd=mode] [data-mode={mode}]").click()
    page.locator("[data-cd=tab][data-tab=files]").click()


def doc(page):
    return page.locator('[data-cd=file][data-path="doc.md"]')


def edit_doc(page, text: str) -> None:
    doc(page).locator("[data-cd=edit-file]").click()
    editor = page.locator("[data-cd=editor]")
    editor.locator("textarea").fill(text)
    expect(editor.locator(".de-preview")).to_contain_text(text.split("\n")[0].lstrip("# "))


def test_an_edit_of_a_markdown_file_is_a_pending_edit_on_its_card_and_in_the_tree_and_can_be_withdrawn(repo, server, name, store, page):
    head = g.head(repo.worktree)
    open_files(page, server, name, "direct")
    expect(page.locator('[data-cd=file][data-path="calc.py"] [data-cd=edit-file]')).to_have_count(0)
    edited = g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Eva's last words.")

    edit_doc(page, edited)
    expect(page.locator("[data-cd=editor] .de-preview")).to_contain_text("Eva's last words.")
    page.locator("[data-cd=editor-save]").click()

    expect(page.locator("[data-cd=editor]")).to_have_count(0)
    (eid,) = g.read_review(store, name).edits
    review = g.read_review(store, name)
    assert (review.edits[eid]["state"], review.edits[eid]["commit"]) == ("pending", head)
    assert g.apply_patch(repo.root, head, review.patches[eid], "doc.md") == edited
    pending = doc(page).locator(f'[data-cd=pending-edit][data-edit="{eid}"]')
    expect(pending).to_contain_text("+Eva's last words.")
    expect(page.locator('.tfile[data-path="doc.md"] [data-cd=tree-edit]')).to_have_count(1)
    assert g.rev_parse(repo.root, "feature") == head

    pending.locator("[data-cd=withdraw]").click()

    expect(doc(page).locator("[data-cd=pending-edit]")).to_have_count(0)
    expect(page.locator('.tfile[data-path="doc.md"] [data-cd=tree-edit]')).to_have_count(0)
    assert g.read_review(store, name).edits[eid]["state"] == "withdrawn"


def test_a_file_edit_in_scratch_mode_is_a_draft_that_can_be_edited_until_post_all(repo, server, name, store, page):
    ref_before = g.rev_parse(store, g.review_ref(name))
    open_files(page, server, name, "scratch")

    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A first try."))
    page.locator("[data-cd=editor-save]").click()

    drafted = doc(page).locator("[data-cd=edit-draft]")
    expect(drafted).to_have_count(1)
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    drafted.locator("[data-act=edit-file]").click()
    expect(page.locator("[data-cd=editor] textarea")).to_have_value(g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A first try."))
    page.locator("[data-cd=editor] textarea").fill(g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A second try."))
    expect(page.locator("[data-cd=editor-save]")).to_have_text("Update draft")
    page.locator("[data-cd=editor-save]").click()
    wait_for(page, lambda: [d["text"] for d in server.drafts(name)] == [g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A second try.")])

    page.locator("[data-cd=post-all]").click()
    page.locator("[data-cd=post-confirm]").click()

    wait_for(page, lambda: g.rev_parse(store, g.review_ref(name)) != ref_before)
    (edit,) = g.read_review(store, name).patches.values()
    assert "+A second try." in edit
    expect(doc(page).locator("[data-cd=pending-edit]")).to_contain_text("+A second try.")


def test_the_description_is_edited_with_a_preview_as_a_draft_or_at_once(repo, server, name, store, page):
    page.goto(server.url(f"/reviews/{name}"))
    drafted = g.DESCRIPTION + "\nA drafted paragraph.\n"

    page.locator("[data-cd=edit-description]").click()
    page.locator("[data-cd=editor] textarea").fill(drafted)
    expect(page.locator("[data-cd=editor] .de-preview")).to_contain_text("A drafted paragraph.")
    page.locator("[data-cd=editor-save]").click()

    expect(page.locator("[data-cd=describe-draft]")).to_have_count(1)
    assert g.read_review(store, name).description == g.DESCRIPTION
    assert [d["text"] for d in server.drafts(name)] == [drafted]

    page.locator("[data-cd=describe-draft] [data-act=draft-delete]").click()
    expect(page.locator("[data-cd=describe-draft]")).to_have_count(0)
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    page.locator("[data-cd=edit-description]").click()
    page.locator("[data-cd=editor] textarea").fill("# A new title\n\nWritten at once.\n")
    page.locator("[data-cd=editor-save]").click()

    expect(page.locator(".desc-inner")).to_contain_text("Written at once.")
    expect(rp.head(page).locator("[data-cd=top-title]")).to_contain_text("A new title")
    assert g.read_review(store, name).description == "# A new title\n\nWritten at once.\n"


def test_apply_shows_on_a_suggestion_that_fits_and_makes_a_pending_edit(repo, server, name, store, page):
    head = g.head(repo.worktree)
    block = "```suggestion\nIt fails loudly.\n```"
    fits = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=head, body=f"Shorter:\n\n{block}")
    two = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body=f"{block}\n\n{block}")
    on_description = server.new_thread(name, path=None, side="new", lines=(1, 1), blob=server.review(name)["descriptionBlob"], body=f"Retitle:\n\n{block}")
    open_files(page, server, name, "direct")

    thread = page.locator(f'[data-cd=thread][data-thread="{fits}"]')
    expect(thread.locator("[data-cd=apply]")).to_have_count(1)
    expect(page.locator(f'[data-cd=thread][data-thread="{two}"] .cd-suggestion')).to_have_count(2)
    expect(page.locator(f'[data-cd=thread][data-thread="{two}"] [data-cd=apply]')).to_have_count(0)
    thread.locator("[data-cd=apply]").click()

    expect(thread.locator(".cd-sg-applied")).to_have_count(1)
    expect(thread.locator("[data-cd=apply]")).to_have_count(0)
    review = g.read_review(store, name)
    # The apply names the message by its id, rule 358.
    assert review.threads[fits][-1] == review.threads[fits][-1] | {"type": "apply", "message": next(e["id"] for e in review.threads[fits] if e["type"] == "message")}
    (eid,) = review.edits
    expect(doc(page).locator(f'[data-cd=pending-edit][data-edit="{eid}"]')).to_contain_text("+It fails loudly.")
    page.locator("[data-cd=tab][data-tab=overview]").click()
    expect(page.locator(f'[data-cd=thread][data-thread="{on_description}"] .cd-suggestion')).to_have_count(1)
    expect(page.locator(f'[data-cd=thread][data-thread="{on_description}"] [data-cd=apply]')).to_have_count(0)


def test_a_drafted_apply_is_shown_on_its_thread_and_can_be_dropped(repo, server, name, store, page):
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=head, body="```suggestion\nIt fails loudly.\n```")
    ref_before = g.rev_parse(store, g.review_ref(name))
    open_files(page, server, name, "scratch")
    thread = page.locator(f'[data-cd=thread][data-thread="{tid}"]')

    thread.locator("[data-cd=apply]").click()

    expect(thread.locator("[data-cd=draft-state]")).to_contain_text("Applies the suggestion")
    expect(thread.locator("[data-cd=apply]")).to_have_count(0)
    expect(page.locator('.tfile[data-path="doc.md"] [data-cd=tree-edit]')).to_have_count(1)
    assert [d["kind"] for d in server.drafts(name)] == ["apply"]
    thread.locator("[data-cd=draft-state] [data-act=draft-delete]").click()
    expect(thread.locator("[data-cd=apply]")).to_have_count(1)
    assert server.drafts(name) == []
    assert g.rev_parse(store, g.review_ref(name)) == ref_before


def test_done_in_the_page_waits_for_drafts_and_typed_text_and_finishes_the_review(repo, server, name, store, page):
    draft = server.act_ok(name, "scratch", "reply", thread="conversation", body="Not posted yet.").json["id"]
    page.goto(server.url(f"/reviews/{name}"))
    finish = page.locator("[data-cd=finish]")
    done = finish.locator("[data-cd=done]")

    expect(finish.locator("[data-cd=finish-held]")).to_contain_text("draft")
    expect(done).to_be_disabled()
    page.locator(f'[data-act=draft-delete][data-id="{draft}"]').click()
    expect(finish.locator("[data-cd=finish-held]")).to_have_count(0)
    page.locator('textarea[data-key="conv"]').fill("Typed, not sent.")
    expect(done).to_be_disabled()
    page.locator('.composer[data-key="conv"] [data-act=cmp-cancel]').click()

    done.click()
    expect(page.locator("[data-cd=done-pending]")).to_have_count(0)
    expect(page.locator("[data-cd=done-note]")).to_have_count(0)
    assert g.read_review(store, name).review["state"] == "open"
    page.locator("[data-cd=done-confirm]").click()

    expect(rp.state_pill(page)).to_have_text("Done")
    expect(page.locator("[data-cd=finished]")).to_contain_text("messages post at once")
    expect(page.locator("[data-cd=post-all], [data-act=open-post]")).to_have_count(0)
    expect(page.locator("[data-cd=mode]")).to_have_count(0)
    expect(page.locator("#toast")).to_contain_text("done")


def test_a_done_review_takes_only_messages_and_they_post_at_once(repo, server, name, store, page):
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=head, body="```suggestion\nIt fails loudly.\n```")
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=mode] [data-mode=scratch]").click()

    page.locator("[data-cd=finish] [data-cd=done]").click()
    expect(page.locator("[data-cd=done-pending]")).to_contain_text("1 pending edit")
    page.locator("[data-cd=done-confirm]").click()

    expect(rp.state_pill(page)).to_have_text("Done")
    expect(page.locator("[data-cd=edit-description]")).to_have_count(0)
    page.locator('textarea[data-key="conv"]').fill("Thanks all the same.")
    page.locator('.composer[data-key="conv"] [data-cd=composer-submit]').click()
    expect(page.locator(".timeline")).to_contain_text("Thanks all the same.")
    wait_for(page, lambda: g.read_review(store, name).messages("conversation") == ["Thanks all the same."])
    assert server.drafts(name) == []
    page.locator("[data-cd=tab][data-tab=files]").click()
    thread = page.locator(f'[data-cd=thread][data-thread="{tid}"]')
    expect(thread).to_have_count(1)
    for hidden in ("[data-cd=apply]", "[data-act=resolve]"):
        expect(thread.locator(hidden)).to_have_count(0)
    thread.locator("[data-act=open-reply]").click()
    expect(thread.locator("[data-cd=composer]")).to_contain_text("messages post at once")
    expect(thread.locator("[data-act=cmp-suggest]")).to_have_count(0)
    expect(page.locator("[data-cd=edit-file], [data-cd=withdraw], [data-cd=tree-edit]")).to_have_count(0)
    expect(page.locator("[data-cd=pending-edit]")).to_contain_text("Never taken in")
    expect(page.locator("[data-act=line]")).to_have_count(0)
    expect(page.locator("[data-cd=line]").first).to_be_visible()


def test_an_editor_outlives_no_draft_it_was_opened_on(repo, server, name, store, page):
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=edit-description]").click()
    page.locator("[data-cd=editor] textarea").fill(g.DESCRIPTION + "\nFirst words.\n")
    page.locator("[data-cd=editor-save]").click()
    page.locator("[data-cd=describe-draft] [data-act=edit-description]").click()
    expect(page.locator("[data-cd=editor-save]")).to_have_text("Update draft")

    page.locator("[data-cd=post-all]").click()
    page.locator("[data-cd=post-confirm]").click()

    expect(page.locator("[data-cd=editor]")).to_have_count(0)
    wait_for(page, lambda: g.read_review(store, name).description == g.DESCRIPTION + "\nFirst words.\n")
    page.locator("[data-cd=tab][data-tab=files]").click()
    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A drafted edit."))
    page.locator("[data-cd=editor-save]").click()
    expect(doc(page).locator("[data-cd=edit-draft]")).to_have_count(1)
    doc(page).locator("[data-cd=edit-draft] [data-act=edit-file]").click()
    page.locator(".modal-head [data-act=modal-close]").click()
    server.post_all(name, "comment").expect_ok()
    expect(doc(page).locator("[data-cd=pending-edit]")).to_contain_text("+A drafted edit.")

    doc(page).locator("[data-cd=edit-file]").first.click()
    expect(page.locator("[data-cd=editor-save]")).not_to_have_text("Update draft")
    page.locator("[data-cd=editor] textarea").fill(g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "A second edit."))
    page.locator("[data-cd=editor-save]").click()

    wait_for(page, lambda: [d["kind"] for d in server.drafts(name)] == ["edit"])
    assert "A second edit." in server.drafts(name)[0]["text"]
    expect(page.locator("#toast")).not_to_contain_text("no draft")


def test_a_file_editor_holds_still_while_its_edit_is_saved_at_once(repo, server, name, store, page):
    open_files(page, server, name, "direct")
    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Saved at once."))
    held = []
    page.route("**/actions", lambda route: held.append(route))
    page.locator("[data-cd=editor-save]").click()
    wait_for(page, lambda: held)

    textarea = page.locator("[data-cd=editor] textarea")
    assert textarea.evaluate("(ta) => ta.readOnly")
    expect(page.locator("[data-cd=editor-save]")).to_be_disabled()
    held[0].continue_()

    expect(page.locator("[data-cd=editor]")).to_have_count(0)
    (patch,) = g.read_review(store, name).patches.values()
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


def test_text_typed_after_a_save_answers_and_before_the_refresh_stays(repo, server, name, page):
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=edit-description]").click()
    page.locator("[data-cd=editor] textarea").fill(g.DESCRIPTION + "\nSaved words.\n")
    held = Held(page, "**/version")
    held.armed = True
    page.locator("[data-cd=editor-save]").click()
    wait_for(page, lambda: held.routes)

    page.locator("[data-cd=editor] textarea").fill(g.DESCRIPTION + "\nSaved words.\n\nWords typed during the refresh.\n")
    held.release()

    wait_for(page, lambda: [d["text"] for d in server.drafts(name)] == [g.DESCRIPTION + "\nSaved words.\n"])
    expect(page.locator("[data-cd=editor-save]")).to_have_text("Update draft")
    expect(page.locator("[data-cd=editor] textarea")).to_have_value(g.DESCRIPTION + "\nSaved words.\n\nWords typed during the refresh.\n")
    expect(page.locator("[data-cd=editor-save]")).to_be_enabled()


def test_post_all_keeps_an_editor_whose_draft_went_in_another_tab(repo, server, name, store, page):
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=edit-description]").click()
    page.locator("[data-cd=editor] textarea").fill(g.DESCRIPTION + "\nDrafted.\n")
    page.locator("[data-cd=editor-save]").click()
    page.locator("[data-cd=describe-draft] [data-act=edit-description]").click()
    page.locator("[data-cd=editor] textarea").fill(g.DESCRIPTION + "\nDrafted, then more.\n")
    (draft,) = server.drafts(name)

    server.delete(f"/api/reviews/{name}/drafts/{draft['id']}").expect_ok()
    expect(page.locator("[data-cd=editor-save]")).to_have_text("Save draft")
    page.locator("[data-cd=post-all]").click()
    page.locator("[data-cd=verdict][data-verdict=approve]").click()
    page.locator("[data-cd=post-confirm]").click()

    wait_for(page, lambda: [e["type"] for e in g.read_review(store, name).threads.get("conversation", [])] == ["verdict"])
    expect(page.locator("[data-cd=editor] textarea")).to_have_value(g.DESCRIPTION + "\nDrafted, then more.\n")


def test_a_file_editor_stays_in_reach_when_its_file_leaves_the_diff(repo, server, name, page):
    open_files(page, server, name, "direct")
    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Kept while the file goes."))
    page.locator(".modal-head [data-act=modal-close]").click()

    g.commit_files(repo.worktree, {"doc.md": g.DOC}, "Restore the guide")

    kept = page.locator(".card.stray [data-cd=kept-editor]")
    expect(kept).to_have_count(1)
    kept.locator("[data-act=edit-file]").click()
    expect(page.locator("[data-cd=editor] textarea")).to_have_value(g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Kept while the file goes."))
    page.locator(".modal-head [data-act=modal-close]").click()
    page.locator(".card.stray [data-cd=kept-editor] [data-act=editor-cancel]").click()
    expect(page.locator("[data-cd=kept-editor]")).to_have_count(0)


def test_a_drafted_withdraw_of_an_edit_taken_meanwhile_can_be_dropped(repo, coduck, server, name, store, page):
    head = g.head(repo.worktree)
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    (edit,) = g.read_review(store, name).edits
    server.act_ok(name, "scratch", "withdraw", edit=edit)
    coduck.ok(repo.worktree, "review", "pull")
    open_files(page, server, name, "scratch")

    drafted = page.locator("[data-cd=withdraw-draft]")
    expect(drafted).to_contain_text("taken")
    drafted.locator("[data-act=draft-delete]").click()

    expect(page.locator("[data-cd=withdraw-draft]")).to_have_count(0)
    assert server.drafts(name) == []


def test_an_unsent_summary_holds_done_until_it_is_discarded(repo, server, name, page):
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=post-all]").click()
    page.locator('textarea[data-key="summary"]').fill("A summary not posted yet.")
    page.locator(".modal-head [data-act=modal-close]").click()
    finish = page.locator("[data-cd=finish]")

    expect(finish.locator("[data-cd=finish-held]")).to_contain_text("summary")
    expect(finish.locator("[data-cd=done]")).to_be_disabled()
    finish.locator("[data-cd=summary-discard]").click()

    expect(finish.locator("[data-cd=finish-held]")).to_have_count(0)
    expect(finish.locator("[data-cd=done]")).to_be_enabled()


def test_a_queued_done_checks_the_hold_again_when_its_turn_comes(repo, coduck, server, note, name, store, page):
    page.goto(server.url(f"/reviews/{name}"))
    expect(page.locator("[data-cd=finish] [data-cd=done]")).to_be_enabled()
    held = Held(page, "**/api/reviews/**", lambda url: url.endswith(f"/api/reviews/{name}"))
    held.armed = True
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A reply that starts a refresh."))
    wait_for(page, lambda: held.routes)

    page.locator("[data-cd=finish] [data-cd=done]").click()
    page.locator("[data-cd=done-confirm]").click()
    page.locator('textarea[data-key="conv"]').fill("Typed while Done waited.")
    held.release()

    expect(page.locator("[data-cd=done-error]")).to_contain_text("Send, save or cancel")
    assert g.read_review(store, name).review["state"] == "open"
    expect(page.locator('textarea[data-key="conv"]')).to_have_value("Typed while Done waited.")


def test_apply_is_not_offered_for_a_suggestion_that_changes_nothing(repo, server, name, page):
    head = g.head(repo.worktree)
    same = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="As it is:\n\n```suggestion\ndelta\n```")
    other = server.new_thread(name, path="notes.txt", side="new", lines=(3, 3), commit=head, body="Louder:\n\n```suggestion\nGAMMA\n```")
    open_files(page, server, name, "direct")

    expect(page.locator(f'[data-cd=thread][data-thread="{other}"] [data-cd=apply]')).to_have_count(1)
    expect(page.locator(f'[data-cd=thread][data-thread="{same}"] .cd-suggestion')).to_have_count(1)
    expect(page.locator(f'[data-cd=thread][data-thread="{same}"] [data-cd=apply]')).to_have_count(0)


def test_a_failed_apply_can_be_tried_again(repo, server, name, store, page):
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="```suggestion\nDELTA\n```")
    open_files(page, server, name, "direct")
    failed = []

    def fail_once(route) -> None:
        if failed:
            route.continue_()
        else:
            failed.append(route.request.url)
            route.fulfill(status=503, content_type="application/json", body='{"error": "down for a moment"}')

    page.route("**/actions", fail_once)
    apply = page.locator(f'[data-cd=thread][data-thread="{tid}"] [data-cd=apply]')
    apply.click()
    expect(page.locator("#toast")).to_contain_text("down for a moment")
    expect(apply).to_be_enabled()
    apply.click()

    expect(page.locator(f'[data-cd=thread][data-thread="{tid}"] .cd-sg-applied')).to_have_count(1)
    assert len(g.read_review(store, name).edits) == 1


def test_editors_open_when_the_review_finishes_elsewhere_keep_their_text_and_save_nothing(repo, server, name, page):
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    page.locator("[data-cd=edit-description]").click()
    page.locator("[data-cd=editor] textarea").fill(g.DESCRIPTION + "\nNot saved before Done.\n")

    server.done(name).expect_ok()

    expect(rp.state_pill(page)).to_have_text("Done")
    expect(page.locator("[data-cd=editor] textarea")).to_have_value(g.DESCRIPTION + "\nNot saved before Done.\n")
    expect(page.locator("[data-cd=editor-save]")).to_be_disabled()
    expect(page.locator(".desc-card")).to_contain_text("can no longer be saved")


def test_apply_is_offered_for_a_suggestion_that_removes_a_blank_line(repo, server, name, store, page):
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=(2, 2), commit=head, body="No gap here:\n\n```suggestion\n```")
    open_files(page, server, name, "direct")

    page.locator(f'[data-cd=thread][data-thread="{tid}"] [data-cd=apply]').click()

    expect(page.locator(f'[data-cd=thread][data-thread="{tid}"] .cd-sg-applied')).to_have_count(1)
    (edit,) = g.read_review(store, name).edits.values()
    assert edit["path"] == "doc.md"


def test_a_file_editor_cancelled_in_its_modal_leaves_no_control_behind_when_its_file_left_the_diff(repo, server, name, page):
    open_files(page, server, name, "direct")
    edit_doc(page, g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Kept while the file goes."))
    page.locator(".modal-head [data-act=modal-close]").click()
    g.commit_files(repo.worktree, {"doc.md": g.DOC}, "Restore the guide")
    kept = page.locator(".card.stray [data-cd=kept-editor]")
    kept.locator("[data-act=edit-file]").click()

    page.locator(".modal-foot [data-act=editor-cancel]").click()

    expect(page.locator("[data-cd=editor]")).to_have_count(0)
    expect(kept).to_have_count(0)


def test_the_base_shows_short_and_changes_in_the_page_and_by_command(repo, coduck, server, note, store, page):
    followup = g.branch_worktree(repo, "followup", {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", start="feature")
    followup_name = coduck.opened(coduck(followup, "review", "new", note("# Add a fifth note\n")))
    page.goto(server.url(f"/reviews/{followup_name}"))
    base = page.locator("[data-cd=review-branch] [data-cd=base]")
    expect(base).to_have_text("main")
    expect(base).to_have_attribute("data-remote", "false")
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(page.locator("[data-cd=file]")).to_have_count(3)
    # Change base stands in About this review, in Overview's column.
    page.locator("[data-cd=tab][data-tab=overview]").click()

    page.locator("[data-cd=change-base]").click()
    field = page.locator("[data-cd=base-input]")
    expect(field).to_have_value("refs/heads/main")
    field.fill("nowhere")
    page.locator("[data-cd=base-confirm]").click()
    expect(page.locator("[data-cd=base-error]")).to_contain_text("nowhere")
    assert g.read_review(store, followup_name).review["base"] == "main"
    field.fill("feature")
    field.press("Enter")

    expect(page.locator("[data-cd=base-input]")).to_have_count(0)
    expect(base).to_have_text("feature")
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(page.locator("[data-cd=file]")).to_have_count(1)
    expect(page.locator('[data-cd=file][data-path="notes.txt"]')).to_have_count(1)
    review = g.read_review(store, followup_name)
    assert review.review["base"] == "feature"
    assert [(e["type"], e["author"], e["to"]) for e in review.threads["conversation"]] == [("base", REVIEWER, "feature")]
    assert g.commit_info(store, g.review_ref(followup_name)).author_name == REVIEWER

    coduck.ok(followup, "review", "set", "base", "main")

    expect(base).to_have_text("main")
    page.locator("[data-cd=tab][data-tab=overview]").click()
    events = page.locator("[data-cd=base-event]")
    expect(events).to_have_count(2)
    expect(events.nth(0)).to_contain_text(f"{REVIEWER} changed the base from main to feature")
    expect(events.nth(1)).to_contain_text(f"{AGENT} changed the base from feature to main")


def test_a_remote_tracking_base_shows_as_one(repo, coduck, server, note, name, page):
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    second_name = coduck.opened(coduck(second, "review", "new", "-b", "origin/main", note("# Add an unrelated file\n")))
    page.goto(server.url(f"/reviews/{second_name}"))

    # The head names the base by the record's branch, its tooltip how the clone reads it; the rows by that ref.
    expect(page.locator("[data-cd=review-branch] [data-cd=base]")).to_have_text("main")
    expect(page.locator("[data-cd=review-branch] [data-cd=base]")).to_have_attribute("title", re.compile("read here as origin/main$"))
    expect(page.locator("[data-cd=review-branch] [data-cd=base]")).to_have_attribute("data-remote", "true")
    expect(page.locator("[data-cd=finish] [data-cd=done]")).to_be_enabled()

    page.goto(server.url("/reviews"))
    for review, base in ((name, "main"), (second_name, "origin/main")):
        expect(page.locator(f'[data-cd=row][data-review="{review}"] [data-cd=base]')).to_have_text(base)


def test_a_review_whose_base_is_gone_says_so_until_its_base_is_changed_in_the_page(repo, coduck, server, note, store, page):
    g.create_branch(repo.root, "to-delete", "main")
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    second_name = coduck.opened(coduck(second, "review", "new", "-b", "to-delete", note("# Add an unrelated file\n")))
    g.delete_branch(repo.root, "to-delete")
    page.goto(server.url(f"/reviews/{second_name}"))

    expect(page.locator("[data-cd=no-span]")).to_contain_text("to-delete is gone; change the base")
    page.locator("[data-cd=change-base]").click()
    page.locator("[data-cd=base-input]").fill("main")
    page.locator("[data-cd=base-confirm]").click()

    expect(page.locator("[data-cd=no-span]")).to_have_count(0)
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(page.locator('[data-cd=file][data-path="extra.txt"]')).to_have_count(1)
    assert g.read_review(store, second_name).review["base"] == "main"


def test_an_unchanged_base_field_names_the_branch_the_review_is_against(repo, coduck, server, note, store, page):
    main = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", main)
    g.create_branch(repo.root, "origin/main", "main")
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    second_name = coduck.opened(coduck(second, "review", "new", "-b", "refs/remotes/origin/main", note("# Add an unrelated file\n")))
    page.goto(server.url(f"/reviews/{second_name}"))
    ref_before = g.rev_parse(store, g.review_ref(second_name))

    page.locator("[data-cd=change-base]").click()
    expect(page.locator("[data-cd=base-input]")).to_have_value("refs/remotes/origin/main")
    page.locator("[data-cd=base-confirm]").click()

    expect(page.locator("[data-cd=base-input]")).to_have_count(0)
    assert (g.read_review(store, second_name).review["base"], g.read_review(store, second_name).review.get("baseRemote")) == ("main", g.ORIGIN)
    assert g.rev_parse(store, g.review_ref(second_name)) == ref_before


def test_the_base_field_holds_still_while_it_is_sent_and_a_draft_deletion_leaves_it_open(repo, coduck, server, note, name, page):
    draft = server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft to drop.").json["id"]
    page.goto(server.url(f"/reviews/{name}"))
    held = []
    page.route(f"**/api/reviews/{name}/drafts/*", lambda route: held.append(route))
    page.locator(f'[data-act=draft-delete][data-id="{draft}"]').click()
    wait_for(page, lambda: held)
    page.locator("[data-cd=change-base]").click()
    page.locator("[data-cd=base-input]").fill("feature-x")

    held[0].continue_()

    expect(page.locator(f'[data-act=draft-delete][data-id="{draft}"]')).to_have_count(0)
    expect(page.locator("[data-cd=base-input]")).to_have_value("feature-x")
    sent = []
    page.route(f"**/api/reviews/{name}/base", lambda route: sent.append(route))
    page.locator("[data-cd=base-input]").fill("main")
    page.locator("[data-cd=base-confirm]").click()
    wait_for(page, lambda: sent)
    expect(page.locator("[data-cd=base-input]")).to_be_disabled()
    expect(page.locator("[data-cd=base-confirm]")).to_be_disabled()
    sent[0].continue_()
    expect(page.locator("[data-cd=base-input]")).to_have_count(0)


def test_a_base_change_whose_refresh_fails_says_so_with_the_base_it_made(repo, coduck, server, note, name, store, page):
    page.goto(server.url(f"/reviews/{name}"))
    g.create_branch(repo.root, "stable", "main")
    failing = []

    def fail_once(route) -> None:
        if failing:
            route.continue_()
        else:
            failing.append(route)
            route.fulfill(status=500, body='{"error": "down for a moment"}')

    page.locator("[data-cd=change-base]").click()
    page.route(f"**/api/reviews/{name}/version", fail_once)
    page.locator("[data-cd=base-input]").fill("stable")
    page.locator("[data-cd=base-confirm]").click()

    expect(page.locator("#toast")).to_contain_text("against stable now, but the page could not refresh")
    expect(page.locator("[data-cd=review-branch] [data-cd=base]")).to_have_text("stable")
    assert g.read_review(store, name).review["base"] == "stable"


def test_a_drafted_description_and_a_drafted_file_edit_show_what_they_would_post(repo, server, name, store, page):
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=mode] [data-mode=scratch]").click()
    drafted = g.DESCRIPTION.replace("The notes gain a fourth item.", "The notes gain a fourth item, delta.")
    page.locator("[data-cd=edit-description]").click()
    page.locator("[data-cd=editor] textarea").fill(drafted)
    page.locator("[data-cd=editor-save]").click()
    server.act_ok(name, "scratch", "edit", path="doc.md", commit=g.head(repo.worktree), text=g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Eva's last words."))

    for reloaded in (False, True):
        if reloaded:
            page.reload()
        change = page.locator("[data-cd=describe-draft-change]")
        expect(change.locator(".edit-diff")).to_contain_text("-The notes gain a fourth item.")
        expect(change.locator(".edit-diff")).to_contain_text("+The notes gain a fourth item, delta.")
        expect(change.locator("[data-cd=describe-draft-text]")).to_contain_text("The guide gains a section on troubleshooting")
        expect(page.locator(".desc-inner")).not_to_contain_text("delta")
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(doc(page).locator("[data-cd=edit-draft] .edit-diff")).to_contain_text("+Eva's last words.")
    expect(doc(page).locator("[data-cd=edit-draft] .edit-diff")).to_contain_text(f"-{LAST_PARAGRAPH}")
    assert g.read_review(store, name).description == g.DESCRIPTION
