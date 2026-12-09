"""Rules 473 to 476 and 481 in the page, from 1.5.0: a description changed on both sides. A save of the description
that the server merges cleanly lands and is drawn at once; one that meets a change of the same lines is refused, and
the editor stays open as the mending editor: the text with git's markers, the caret at the first marker, a strip that
says what happened with Put back my text, Save off while a marker line remains, and a save made over the description
now. Post all refused for a drafted description says so and opens the draft as the mending editor. A describe held
back by a replay shows on the description's card, mends in the editor, and is dropped once the mended text landed.
The preview shows each conflict as its two sides. A drafted describe keeps the text it started from through an update,
and the editor says Sending until the saved text is drawn (rule 488). Driven through the data-cd hooks."""

from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

import relationpage as rel
import reviewpage as rp
import syncfixtures as sync
from conftest import CoDuck
from pagefixtures import cd
from syncfixtures import Instance

# A third change of the first line, made after the reader mended the conflict of NEW and RIVAL.
THIRD = rel.HEADING + "Read the record of a review from its ref, twice.\nKeep the head it recorded.\nSay when the base is gone.\n"


def describes(bodies: list[dict]) -> list[tuple]:
    """The text and the text it was made over of each describe among the bodies sent to the actions of a review."""
    return [(body["text"], body.get("over")) for body in bodies if body.get("kind") == "describe"]


def opened(coduck, repo, note, description: str = rel.DESCRIPTION) -> str:
    return rp.opened(coduck, repo.worktree, note, description)


def conflicted(page: Page, server, coduck, repo, note, name: str, mine: str = rel.NEW) -> None:
    """Opens the review in Direct mode with the editor on its description, types mine, has the author change the
    same lines meanwhile, to RIVAL, and saves; waits until the strip of the mending editor shows."""
    page.goto(rp.address(server, name))
    rp.direct(page)
    rel.edit_description(page)
    rel.editor_text(page).fill(mine)
    coduck.ok(repo.worktree, "review", "text", note(rel.RIVAL))
    rel.save_button(page).click()
    expect(rel.strip(page)).to_be_visible()


# ==== rule 473: a save over a changed description


def test_a_direct_save_over_a_changed_description_shows_the_conflict_in_the_editor(repo, coduck, note, server, isolated, tab):
    name = opened(coduck, repo, note)
    posted = rel.sent(tab, "POST", "/actions")

    conflicted(tab, server, coduck, repo, note, name)

    expect(rel.editor_text(tab)).to_have_value(rel.CONFLICT)
    expect(rel.editor_text(tab)).to_be_focused()
    assert rel.caret(rel.editor_text(tab)) == [rel.FIRST_MARKER, rel.FIRST_MARKER]
    expect(rel.strip(tab)).to_contain_text(rel.STRIP)
    expect(rel.strip(tab).locator(cd("conflict-mine"))).to_have_text("Put back my text")
    assert rp.box(rel.strip(tab))["y"] < rp.box(rel.editor_text(tab))["y"], "the strip stands below the panes"
    expect(rel.save_button(tab)).to_be_disabled()
    expect(tab.locator(".desc-card")).to_contain_text(rel.SAVE_WAITS)
    assert describes(posted) == [(rel.NEW, rel.DESCRIPTION)]
    assert [body["mode"] for body in posted] == ["direct"]
    assert rp.kept(isolated, name).description == rel.RIVAL


def test_a_clean_merge_saves_and_draws_the_merged_text(repo, coduck, note, server, isolated, tab):
    name = opened(coduck, repo, note)
    posted = rel.sent(tab, "POST", "/actions")
    tab.goto(rp.address(server, name))
    rp.direct(tab)
    rel.edit_description(tab)
    rel.editor_text(tab).fill(rel.NEW)
    coduck.ok(repo.worktree, "review", "text", note(rel.OTHER))

    rel.save_button(tab).click()

    expect(rel.editor(tab)).to_have_count(0)
    expect(rel.drawn_description(tab)).to_contain_text("Read the record of a review from its ref, once.")
    expect(rel.drawn_description(tab)).to_contain_text("Say when the base or the head is gone.")
    expect(rel.strip(tab)).to_have_count(0)
    assert rp.kept(isolated, name).description == rel.MERGED
    assert describes(posted) == [(rel.NEW, rel.DESCRIPTION)]


def test_put_back_my_text_restores_what_was_saved(repo, coduck, note, server, tab):
    name = opened(coduck, repo, note)
    conflicted(tab, server, coduck, repo, note, name)
    rel.editor_text(tab).fill(rel.HEADING + "Half mended.\n")

    rel.strip(tab).locator(cd("conflict-mine")).click()

    expect(rel.editor_text(tab)).to_have_value(rel.NEW)
    expect(rel.strip(tab)).to_be_visible()
    expect(rel.editor(tab)).to_have_count(1)


def test_save_waits_while_a_marker_line_remains(repo, coduck, note, server, tab):
    name = opened(coduck, repo, note)
    conflicted(tab, server, coduck, repo, note, name)
    card, save = tab.locator(".desc-card"), rel.save_button(tab)
    without = {line: rel.CONFLICT.replace(f"{line}\n", "") for line in ("<<<<<<< this instance", ">>>>>>> the remote")}
    expect(save).to_be_disabled()
    expect(card).to_contain_text(rel.SAVE_WAITS)

    for text in without.values():
        rel.editor_text(tab).fill(text)

        expect(save).to_be_disabled()
        expect(card).to_contain_text(rel.SAVE_WAITS)

    rel.editor_text(tab).fill(without["<<<<<<< this instance"].replace(">>>>>>> the remote\n", ""))

    expect(save).to_be_enabled()
    expect(card).not_to_contain_text(rel.SAVE_WAITS)
    assert "\n=======\n" in rel.editor_text(tab).input_value()


def test_the_mended_text_saves_as_a_new_describe_over_the_description_now(repo, coduck, note, server, isolated, tab):
    name = opened(coduck, repo, note)
    posted = rel.sent(tab, "POST", "/actions")
    conflicted(tab, server, coduck, repo, note, name)

    rel.editor_text(tab).fill(rel.MENDED)
    rel.save_button(tab).click()

    expect(rel.editor(tab)).to_have_count(0)
    expect(rel.drawn_description(tab)).to_contain_text("Read the record of a review from its ref, once, at each turn.")
    assert describes(posted) == [(rel.NEW, rel.DESCRIPTION), (rel.MENDED, rel.RIVAL)]
    assert rp.kept(isolated, name).description == rel.MENDED


# ==== rule 474: Post all refused for a drafted description


def test_post_all_refused_for_a_drafted_description_opens_the_draft_with_the_conflict(repo, coduck, note, server, isolated, tab):
    name = opened(coduck, repo, note)
    tab.goto(rp.address(server, name))
    rel.edit_description(tab)
    rel.editor_text(tab).fill(rel.NEW)
    rel.save_button(tab).click()
    expect(rel.editor(tab)).to_have_count(0)
    (draft,) = server.drafts(name)
    assert (draft["kind"], draft["text"], draft["over"]) == ("describe", rel.NEW, rel.DESCRIPTION)
    updated = rel.sent(tab, "PUT", f"/drafts/{draft['id']}")
    coduck.ok(repo.worktree, "review", "text", note(rel.RIVAL))
    dialog = rel.open_post(tab)

    dialog.locator(cd("post-confirm")).click()

    expect(dialog.locator(cd("post-conflict"))).to_contain_text(rel.POST_CONFLICT)
    expect(dialog).to_be_visible()
    assert rp.kept(isolated, name).description == rel.RIVAL

    dialog.locator(cd("post-mend")).click()

    expect(dialog).to_have_count(0)
    expect(rel.editor_text(tab)).to_have_value(rel.CONFLICT)
    expect(rel.strip(tab)).to_be_visible()
    expect(rel.save_button(tab)).to_have_text("Update draft")
    expect(rel.save_button(tab)).to_be_disabled()

    rel.editor_text(tab).fill(rel.MENDED)
    rel.save_button(tab).click()

    expect(rel.editor(tab)).to_have_count(0)
    rp.pumped(tab, lambda: [(d["text"], d["over"]) for d in server.drafts(name)] == [(rel.MENDED, rel.RIVAL)], what="the draft mended over the description now")
    assert [(body["text"], body.get("over")) for body in updated] == [(rel.MENDED, rel.RIVAL)]

    rel.open_post(tab).locator(cd("post-confirm")).click()

    expect(rel.post_dialog(tab)).to_have_count(0)
    rp.pumped(tab, lambda: rp.kept(isolated, name).description == rel.MENDED, what="the mended description posted")
    expect(rel.drawn_description(tab)).to_contain_text("once, at each turn.")


# ==== rule 475: a held description


@pytest.fixture
def held_describe(isolated, repo, coduck, start_server, tmp_path, note) -> tuple[Instance, Instance, Path, str, dict]:
    """Two instances on one remote, both served, and a review opened on the first with DESCRIPTION; the second, cut
    off from the remote, changes its description to NEW while the first changes the same lines to RIVAL, and the
    replay on the second holds its describe back. Answers the two, the remote, the review's name and the held entry."""
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    first.serve()
    second.serve()
    name = CoDuck.opened(first.run("review", "new", note(rel.DESCRIPTION)))
    sync.both_at_rest(first, second, remote)
    second.offline()
    second.served().act_ok(name, "direct", "describe", text=rel.NEW, over=rel.DESCRIPTION)
    first.ok("review", "text", note(rel.RIVAL))
    sync.at_rest(first, remote)
    second.online()
    sync.both_at_rest(first, second, remote)
    (held,) = second.held()
    assert (held["kind"], held["shows"]["conflict"]) == ("describe", rel.CONFLICT)
    return first, second, remote, name, held


def held_line(page: Page):
    return page.locator(".desc-card").locator(cd("describe-held"))


def test_a_held_description_shows_on_its_card_and_mends_in_the_editor(held_describe, tab):
    _, second, _, name, held = held_describe
    line = held_line(tab)
    tab.goto(rp.address(second.served(), name))

    expect(line).to_have_attribute("data-id", held["id"])
    expect(line).to_contain_text(rel.HELD_LINE)
    expect(line.locator(cd("describe-mend"))).to_have_attribute("data-id", held["id"])
    expect(line.locator(cd("describe-drop"))).to_have_attribute("data-id", held["id"])
    expect(rel.drawn_description(tab)).to_contain_text("from its ref at each turn.")
    assert rp.box(line)["y"] < rp.box(rel.drawn_description(tab))["y"], "the held line stands below the text"

    line.locator(cd("describe-mend")).click()

    expect(rel.editor_text(tab)).to_have_value(rel.CONFLICT)
    expect(rel.strip(tab)).to_be_visible()
    expect(rel.save_button(tab)).to_be_disabled()
    assert [entry["id"] for entry in second.held()] == [held["id"]]


def test_saving_the_mended_text_drops_the_held_entry_after_it_landed(held_describe, tab):
    _, second, _, name, held = held_describe
    posted, seen = rel.sent(tab, "POST", "/actions"), rel.exchanges(tab)
    tab.goto(rp.address(second.served(), name))
    held_line(tab).locator(cd("describe-mend")).click()
    expect(rel.editor_text(tab)).to_have_value(rel.CONFLICT)

    rel.editor_text(tab).fill(rel.MENDED)
    rel.save_button(tab).click()

    expect(rel.editor(tab)).to_have_count(0)
    expect(rel.drawn_description(tab)).to_contain_text("once, at each turn.")
    expect(held_line(tab)).to_have_count(0)
    rp.pumped(tab, lambda: second.held() == [], what="the held entry dropped")
    assert [(body["mode"], body["kind"], body["text"], body.get("over")) for body in posted] == [("direct", "describe", rel.MENDED, rel.RIVAL)]
    landed = seen.index(("answered", "POST", f"/api/reviews/{name}/actions"))
    dropped = seen.index(("asked", "DELETE", f"/api/held/{held['id']}"))
    assert landed < dropped
    assert sync.review_read(second, name)["description"] == rel.MENDED


def test_a_mended_save_that_is_refused_keeps_the_entry_held(held_describe, note, tab):
    first, second, remote, name, held = held_describe
    seen = rel.exchanges(tab)
    tab.goto(rp.address(second.served(), name))
    held_line(tab).locator(cd("describe-mend")).click()
    rel.editor_text(tab).fill(rel.MENDED)
    first.ok("review", "text", note(THIRD))
    sync.both_at_rest(first, second, remote)
    expect(rel.editor_text(tab)).to_have_value(rel.MENDED)

    rel.save_button(tab).click()

    expect(rel.editor_text(tab)).to_have_value(rel.HEADING + "<<<<<<< this instance\nRead the record of a review from its ref, once, at each turn.\n=======\nRead the record of a review from its ref, twice.\n>>>>>>> the remote\nKeep the head it recorded.\nSay when the base is gone.\n")
    expect(rel.strip(tab)).to_be_visible()
    assert [entry["id"] for entry in second.held()] == [held["id"]]
    assert [step for step in seen if step[1] == "DELETE"] == []
    assert sync.review_read(second, name)["description"] == THIRD


# ==== rule 476: the preview of a conflict


def test_the_preview_shows_each_conflict_as_its_two_sides(repo, coduck, note, server, tab):
    name = opened(coduck, repo, note)
    conflicted(tab, server, coduck, repo, note, name, rel.BOLD)
    preview = rel.editor(tab).locator(".de-preview")
    mine, theirs = preview.locator(cd("conflict-side", side="mine")), preview.locator(cd("conflict-side", side="theirs"))

    expect(rel.editor_text(tab)).to_have_value(rel.BOLD_CONFLICT)
    expect(mine).to_have_count(1)
    expect(theirs).to_have_count(1)
    expect(mine).to_contain_text("this instance")
    expect(mine.locator("strong")).to_have_text("once")
    expect(theirs).to_contain_text("the remote")
    expect(theirs).to_contain_text("Read the record of a review from its ref at each turn.")
    assert rp.box(mine)["y"] + rp.box(mine)["height"] <= rp.box(theirs)["y"] + 0.5, "the two sides do not stand one above the other"
    expect(preview.locator("h1, h2, h3")).to_have_count(1)
    expect(preview.locator("h1")).to_have_text("Read the record")
    expect(preview).not_to_contain_text("<<<<<<<")
    expect(preview).not_to_contain_text(">>>>>>>")
    kept = preview.locator("p", has_text="Keep the head it recorded.")
    expect(kept).to_have_count(1)
    expect(preview.locator(f"{cd('conflict-side')} p", has_text="Keep the head it recorded.")).to_have_count(0)


# ==== rule 481: a drafted describe keeps the text it started from


def test_a_drafted_describe_keeps_the_text_it_started_from_through_an_update(repo, coduck, note, server, isolated, tab):
    name = opened(coduck, repo, note)
    posted = rel.sent(tab, "POST", "/actions")
    tab.goto(rp.address(server, name))
    rel.edit_description(tab)
    rel.editor_text(tab).fill(rel.NEW)
    rel.save_button(tab).click()
    expect(rel.editor(tab)).to_have_count(0)
    (draft,) = server.drafts(name)
    updated = rel.sent(tab, "PUT", f"/drafts/{draft['id']}")
    coduck.ok(repo.worktree, "review", "text", note(rel.OTHER))
    expect(rel.drawn_description(tab)).to_contain_text("Say when the base or the head is gone.")

    rel.edit_description(tab)
    expect(rel.editor_text(tab)).to_have_value(rel.NEW)
    rel.editor_text(tab).fill(rel.AGAIN)
    expect(rel.save_button(tab)).to_have_text("Update draft")
    rel.save_button(tab).click()

    expect(rel.editor(tab)).to_have_count(0)
    rp.pumped(tab, lambda: [(d["text"], d["over"]) for d in server.drafts(name)] == [(rel.AGAIN, rel.DESCRIPTION)], what="the draft updated over the text it started from")
    assert describes(posted) == [(rel.NEW, rel.DESCRIPTION)]
    assert [(body["text"], body.get("over")) for body in updated] == [(rel.AGAIN, rel.DESCRIPTION)]

    rel.open_post(tab).locator(cd("post-confirm")).click()

    expect(rel.post_dialog(tab)).to_have_count(0)
    rp.pumped(tab, lambda: rp.kept(isolated, name).description == rel.AGAIN_MERGED, what="the update merged with the change made meanwhile")


# ==== rule 488: the editor says Sending until the saved text is drawn


def test_the_description_editor_says_sending_until_the_saved_text_is_drawn(repo, coduck, note, server, isolated, tab):
    name = opened(coduck, repo, note)
    tab.goto(rp.address(server, name))
    rp.direct(tab)
    rel.edit_description(tab)
    rel.editor_text(tab).fill(rel.NEW)
    held = rp.held(tab, "POST", f"/api/reviews/{name}/actions")
    rel.watch_toast(tab, ".desc-card .desc-inner", "from its ref, once.")
    save = rel.save_button(tab)

    save.click()
    rp.pumped(tab, lambda: held.seen >= 1, what="the describe sent")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A reply while the description goes."))
    tab.wait_for_timeout(2000)

    expect(save).to_have_text("Sending")
    expect(save).to_be_disabled()
    assert rel.sending(tab.locator(".desc-card"), "editor", "editor-save"), "nothing of the editor says it is sending"
    expect(rel.editor_text(tab)).to_be_editable()
    expect(rel.editor_text(tab)).to_have_value(rel.NEW)

    held.release()

    expect(rel.editor(tab)).to_have_count(0)
    expect(rel.drawn_description(tab)).to_contain_text("Read the record of a review from its ref, once.")
    rp.pumped(tab, lambda: rp.kept(isolated, name).description == rel.NEW, what="the description saved")
    rp.pumped(tab, lambda: len(rel.toasts(tab)) > 0, what="the toast of the save")
    said = rel.toasts(tab)
    assert all(drawn for _, drawn in said), f"the toast said its words before the description was drawn: {said}"
