"""Rules 469, 473, 475, 476 and 488 in the page, beyond the oracle: Drop it on a held description asks first inside
its line, with the words and the controls of the held page's question, keeps the question open through a redraw, and
drops the entry only on the second press; a held description mended after the description moved again on another
instance is merged with that change and never undoes it; a conflict made from a text older than the box holds is not
drawn, and the box's text is saved again over the same text; a file's editor that refuses a save before it sends
says Sending no more; a drafted description on a review finished elsewhere offers no Edit; and the reader of git's
markers that the mending editor's preview draws with, on a text without markers, with git's diff3 base section, with
a marker no other closes and with line ends of two characters."""

from pathlib import Path

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import heldpage as hp
import relationpage as rel
import reviewpage as rp
import syncfixtures as sync
from conftest import CoDuck
from pagefixtures import cd
from syncfixtures import Instance

ASK = "Drop it for good? It is written nowhere, here or at the remote."


@pytest.fixture
def held_describe(isolated, repo, coduck, start_server, tmp_path, note) -> tuple[Instance, Instance, Path, str, dict]:
    """Two instances on one remote, both served, with the second's change of a review's description held back by its
    replay, since the first changed the same lines meanwhile. Answers the two, the remote, the review's name and the
    held entry."""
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
    return first, second, remote, name, held


def held_line(page):
    return page.locator(".desc-card").locator(cd("describe-held"))


def deletes(page) -> list[str]:
    found: list[str] = []
    page.on("request", lambda request: found.append(request.url) if request.method == "DELETE" else None)
    return found


def test_drop_it_asks_first_inside_the_line_and_keep_it_leaves_the_held_description(held_describe, note, tab):
    first, second, remote, name, held = held_describe
    sent = deletes(tab)
    line = held_line(tab)
    tab.goto(rp.address(second.served(), name))
    expect(line).to_have_attribute("data-id", held["id"])

    line.locator(cd("describe-drop")).click()

    expect(line).to_contain_text(ASK)
    expect(line.locator(cd("held-drop-keep"))).to_have_text("Keep it")
    expect(line.locator(cd("held-drop-confirm"))).to_have_text("Drop")
    expect(line.locator(cd("describe-mend"))).to_have_count(0)

    first.ok("review", "reply", "conversation", note("A reply that redraws the review."))
    sync.both_at_rest(first, second, remote)

    expect(rp.conversation(tab)).to_contain_text("A reply that redraws the review.")
    expect(line).to_contain_text(ASK)
    assert sent == []

    line.locator(cd("held-drop-keep")).click()

    expect(line).not_to_contain_text(ASK)
    expect(line.locator(cd("describe-mend"))).to_have_count(1)
    expect(line.locator(cd("describe-drop"))).to_have_count(1)
    assert sent == []
    assert [entry["id"] for entry in second.held()] == [held["id"]]


def test_the_second_press_of_drop_it_drops_the_held_description(held_describe, tab):
    _, second, _, name, held = held_describe
    sent = deletes(tab)
    line = held_line(tab)
    tab.goto(rp.address(second.served(), name))
    line.locator(cd("describe-drop")).click()
    expect(line).to_contain_text(ASK)

    line.locator(cd("held-drop-confirm")).click()

    expect(line).to_have_count(0)
    expect(rp.say(tab, "Dropped.")).to_be_visible()
    assert [url.rsplit("/", 1)[-1] for url in sent] == [held["id"]]
    assert second.held() == []
    expect(rel.drawn_description(tab)).to_contain_text("from its ref at each turn.")


# The description after another instance changed its last line, which neither side of the held conflict touched.
LATER = rel.RIVAL.replace("Say when the base is gone.", "Say when the base or the head is gone.")
BOTH_STAND = rel.MENDED.replace("Say when the base is gone.", "Say when the base or the head is gone.")


def test_a_held_description_mended_after_another_change_keeps_that_change(held_describe, note, tab):
    first, second, remote, name, held = held_describe
    assert held["shows"]["value"] == rel.RIVAL
    first.ok("review", "text", note(LATER))
    sync.both_at_rest(first, second, remote)
    assert sync.review_read(second, name)["description"] == LATER
    posted = rel.sent(tab, "POST", "/actions")
    tab.goto(rp.address(second.served(), name))
    expect(rel.drawn_description(tab)).to_contain_text("Say when the base or the head is gone.")
    held_line(tab).locator(cd("describe-mend")).click()
    expect(rel.editor_text(tab)).to_have_value(rel.CONFLICT)

    rel.editor_text(tab).fill(rel.MENDED)
    rel.save_button(tab).click()

    expect(rel.editor(tab)).to_have_count(0)
    expect(rel.drawn_description(tab)).to_contain_text("once, at each turn.")
    expect(rel.drawn_description(tab)).to_contain_text("Say when the base or the head is gone.")
    assert [(body["text"], body.get("over")) for body in posted] == [(rel.MENDED, rel.RIVAL)]
    rp.pumped(tab, lambda: second.held() == [], what="the held entry dropped")
    assert sync.review_read(second, name)["description"] == BOTH_STAND


TYPED = "\nTyped while the save went.\n"


def test_a_conflict_made_from_an_older_text_saves_the_box_again(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note, rel.DESCRIPTION)
    posted = rel.sent(tab, "POST", "/actions")
    tab.goto(rp.address(server, name))
    rp.direct(tab)
    rel.edit_description(tab)
    rel.editor_text(tab).fill(rel.NEW)
    coduck.ok(repo.worktree, "review", "text", note(rel.RIVAL))
    held = rp.held(tab, "POST", f"/api/reviews/{name}/actions")
    rel.save_button(tab).click()
    rp.pumped(tab, lambda: held.seen >= 1, what="the describe sent")

    rel.editor_text(tab).fill(rel.NEW + TYPED)
    held.release()

    expect(rel.strip(tab)).to_be_visible()
    expect(rel.editor_text(tab)).to_have_value(rel.CONFLICT + TYPED)
    assert [(body["text"], body.get("over")) for body in posted] == [(rel.NEW, rel.DESCRIPTION), (rel.NEW + TYPED, rel.DESCRIPTION)]

    rel.strip(tab).locator(cd("conflict-mine")).click()

    expect(rel.editor_text(tab)).to_have_value(rel.NEW + TYPED)


SEEN = "Another change of doc.md was made since this editor opened"


def test_a_file_editor_that_refuses_before_it_sends_says_sending_no_more(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    tab.goto(rp.address(server, name))
    rp.direct(tab)
    rp.tab_button(tab, "files").click()
    card = tab.locator(cd("file", path="doc.md"))
    card.locator(cd("edit-file")).click()
    area = tab.locator(f"{cd('editor')} textarea")
    area.fill(g.DOC_ON_BRANCH + "\nA line from the editor.\n")
    server.act_ok(name, "direct", "edit", path="doc.md", commit=g.head(repo.worktree), text=g.DOC_ON_BRANCH + "\nAnother line.\n")
    expect(card.locator(cd("pending-edit"))).to_have_count(1)
    save = tab.locator(cd("editor-save"))

    save.click()

    expect(tab.locator("#toast")).to_contain_text(SEEN)
    expect(save).to_have_text("Save edit")
    expect(save).to_be_enabled()
    expect(tab.locator('[data-state="sending"]')).to_have_count(0)


def test_a_drafted_description_on_a_review_done_elsewhere_offers_delete_alone(isolated, repo, coduck, start_server, tmp_path, note, tab):
    pair = sync.pair(isolated, repo, coduck, start_server, tmp_path)
    first, second, remote = pair
    name = hp.served(pair, note, rel.DESCRIPTION)
    server = second.served()
    server.act_ok(name, "scratch", "describe", text=rel.NEW, over=rel.DESCRIPTION)
    first.ok("review", "done")
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    assert server.review(name)["review"]["state"] == "done"
    tab.goto(rp.address(server, name))
    drafted = tab.locator(".desc-card").locator(cd("describe-draft"))

    expect(drafted).to_have_count(1)
    expect(drafted.locator("[data-act=edit-description]")).to_have_count(0)
    expect(drafted.locator("[data-act=draft-delete]")).to_have_count(1)
    expect(tab.locator(cd("edit-description"))).to_have_count(0)


READ = "(text) => window.CoDuck.conflicts(text)"


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("# Title\n\nNo conflict here.\n", [{"text": "# Title\n\nNo conflict here.\n"}]),
        (
            "<<<<<<< this instance\nmine\n||||||| the text both sides started from\nbase\n=======\ntheirs\n>>>>>>> the remote\nafter",
            [{"sides": [{"label": "this instance", "text": "mine"}, {"label": "the remote", "text": "theirs"}]}, {"text": "after"}],
        ),
        ("before\n<<<<<<< this instance\nmine, never closed\n=======\n", [{"text": "before\n<<<<<<< this instance\nmine, never closed\n=======\n"}]),
        (
            "<<<<<<< this instance\r\nmine\r\n=======\r\ntheirs\r\n>>>>>>> the remote\r\n",
            [{"sides": [{"label": "this instance", "text": "mine\r"}, {"label": "the remote", "text": "theirs\r"}]}],
        ),
    ],
    ids=["no-markers", "diff3-base", "never-closed", "two-character-line-ends"],
)
def test_the_reader_of_the_markers_gives_each_conflict_its_two_sides(text, parts, repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    tab.goto(rp.address(server, name))
    tab.wait_for_function("() => window.CoDuck && window.CoDuck.conflicts")

    assert tab.evaluate(READ, text) == parts
