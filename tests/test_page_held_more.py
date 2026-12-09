"""The paths of the held page, the remote's dialog and drafts on a review done elsewhere that the oracle leaves
uncovered, rules 466 to 469, 472, 483, 484 and 486 with rule 488: a held entry's control says Sending while its write
goes, through a redraw that another card's question brings, and the card leaves once the page drew the answer; a
drop the server refuses keeps the card and its question; a read of the held entries or of the state repository
that fails once is read again at the next answer of the watch; a held description's card shows its conflict once;
the remote's dialog follows another remote set, or the remote taken away, and keeps what is typed in its field. On a
review done elsewhere a drafted reply posted as a message posts once however often it is pressed, keeps its draft
with words that say so where the delete of the draft fails, and keeps it where the post is refused; a drafted
withdrawal of an edit keeps Delete, and a drafted edit of a file offers no Edit."""

from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import heldpage as hp
import landingcases as lc
import pagefixtures as pf
import repositoryfixtures as repositories
import reviewpage as rp
import statefixtures as sf
import syncfixtures as sync
from heldpage import CONVERSATION, FOLLOWS
from pagefixtures import cd

REFUSED = "the review refused the message for this test"
DRAFTED_REPLY = "Drafted for the conversation."
KEPT = "the drafts of the review could not be written for this test"
UNREAD = "the log of actions could not be read for this test"
TYPED = "git@example.test:you/another-state.git"
MEAN = "def mean(values):\n    return sum(values) / len(values)\n"


@pytest.fixture
def pair(isolated, repo, coduck, start_server, tmp_path) -> hp.Pair:
    return sync.pair(isolated, repo, coduck, start_server, tmp_path)


def test_a_held_entrys_control_says_sending_until_its_answer_is_drawn(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    _, entries = hp.notes_held(pair, name, 2)
    server = second.served()
    tab.goto(server.url("/held"))
    older, newer = entries
    shown = hp.card(tab, older["id"])
    expect(shown).to_be_visible()
    going = rp.held(tab, "DELETE", f"/api/held/{older['id']}")
    shown.locator(cd("held-drop")).click()

    shown.locator(cd("held-drop-confirm")).click()

    confirm = shown.locator(cd("held-drop-confirm"))
    rp.pumped(tab, lambda: going.seen == 1, what="the drop sent")
    expect(confirm).to_have_attribute("data-state", "sending")
    expect(confirm).to_have_text("Sending")
    expect(confirm).to_be_disabled()
    expect(shown.locator(cd("held-retry"))).to_be_disabled()
    other = hp.card(tab, newer["id"])
    other.locator(cd("held-drop")).click()
    expect(other.locator(cd("held-drop-confirm"))).to_be_visible()
    expect(confirm).to_have_attribute("data-state", "sending")
    expect(confirm).to_have_text("Sending")

    going.release()

    expect(shown).to_have_count(0)
    expect(pf.toast(tab)).to_contain_text("Dropped.")
    expect(other.locator(cd("held-drop-confirm"))).to_have_text("Drop")
    pf.expect_attrs(hp.cards(tab), "data-id", [newer["id"]])


def test_a_refused_drop_keeps_the_card_and_its_question(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    _, (entry,) = hp.notes_held(pair, name)
    server = second.served()
    tab.goto(server.url("/held"))
    shown = hp.card(tab, entry["id"])
    shown.locator(cd("held-drop")).click()
    rp.failed(tab, "DELETE", f"/api/held/{entry['id']}", error="the log of actions cannot be read")

    shown.locator(cd("held-drop-confirm")).click()

    expect(pf.toast(tab)).to_contain_text("the log of actions cannot be read")
    expect(shown.locator(cd("held-drop-confirm"))).to_have_text("Drop")
    expect(shown.locator(cd("held-drop-confirm"))).to_be_enabled()
    assert [item["id"] for item in second.held()] == [entry["id"]]


def done_with_a_drafted_reply(pair: hp.Pair, note) -> tuple[str, str]:
    """A review the first instance marked done while the second held a drafted reply in the conversation, taken in by
    the second; answers the review's name and the draft."""
    first, second, remote = pair
    name = hp.served(pair, note)
    draft = second.served().act_ok(name, "scratch", "reply", thread=CONVERSATION, body=DRAFTED_REPLY).json["id"]
    first.ok("review", "done")
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    return name, draft


def drafted(page, draft: str):
    return page.locator(cd("message")).filter(has=page.locator(f'[data-act=draft-delete][data-id="{draft}"]'))


def test_a_refused_post_as_a_message_keeps_its_draft(pair, note, tab):
    name, draft = done_with_a_drafted_reply(pair, note)
    server = pair[1].served()
    tab.goto(rp.address(server, name))
    message = drafted(tab, draft)
    expect(message.locator(cd("draft-post-now"))).to_be_visible()
    rp.failed(tab, "POST", f"{server.at(name)}/actions", error=REFUSED)
    sent = hp.sent(tab)

    message.locator(cd("draft-post-now")).click()

    expect(tab.locator("#toast")).to_contain_text(REFUSED)
    expect(message).to_be_visible()
    assert [(method, path) for method, path, _ in sent] == [("POST", f"{server.at(name)}/actions")]
    assert [found["id"] for found in server.drafts(name)] == [draft]


def test_post_as_a_message_pressed_twice_posts_the_draft_once(pair, note, tab):
    name, draft = done_with_a_drafted_reply(pair, note)
    server = pair[1].served()
    tab.goto(rp.address(server, name))
    message = drafted(tab, draft)
    button = message.locator(cd("draft-post-now"))
    expect(button).to_be_visible()
    going = rp.held(tab, "POST", f"{server.at(name)}/actions")
    sent = hp.sent(tab)

    button.dblclick()

    rp.pumped(tab, lambda: going.seen >= 1, what="the post sent")
    tab.wait_for_timeout(300)
    going.release()
    expect(message).to_have_count(0)
    tab.wait_for_timeout(1_000)
    assert [(method, path) for method, path, _ in sent] == [("POST", f"{server.at(name)}/actions"), ("DELETE", f"{server.at(name)}/drafts/{draft}")]
    assert g.read_review(pair[1].store, name).messages(CONVERSATION).count(DRAFTED_REPLY) == 1


def test_a_post_that_landed_and_a_delete_that_failed_keep_the_draft_and_post_it_no_more(pair, note, tab):
    name, draft = done_with_a_drafted_reply(pair, note)
    server = pair[1].served()
    tab.goto(rp.address(server, name))
    message = drafted(tab, draft)
    expect(message.locator(cd("draft-post-now"))).to_be_visible()
    rp.failed(tab, "DELETE", f"{server.at(name)}/drafts/{draft}", error=KEPT)
    sent = hp.sent(tab)

    message.locator(cd("draft-post-now")).click()

    expect(tab.locator("#toast")).to_contain_text(KEPT)
    expect(message.locator(cd("draft-posted"))).to_have_text("Posted as a message; the draft stays until you delete it.")
    expect(message.locator(cd("draft-post-now"))).to_have_count(0)
    tab.wait_for_timeout(1_500)
    assert [(method, path) for method, path, _ in sent] == [("POST", f"{server.at(name)}/actions"), ("DELETE", f"{server.at(name)}/drafts/{draft}")]
    assert g.read_review(pair[1].store, name).messages(CONVERSATION).count(DRAFTED_REPLY) == 1
    assert [found["id"] for found in server.drafts(name)] == [draft]

    message.locator("[data-act=draft-delete]").click()

    expect(message).to_have_count(0)
    pf.until(lambda: server.drafts(name) == [], what="the draft deleted")
    assert g.read_review(pair[1].store, name).messages(CONVERSATION).count(DRAFTED_REPLY) == 1


def held_reads(method: str, url: str) -> bool:
    return method == "GET" and urlsplit(url).path == "/api/held"


def test_a_failed_read_of_the_held_entries_is_read_again_at_the_next_answer_of_the_watch(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note)
    _, (older, newer) = hp.notes_held(pair, name, 2)
    server = second.served()
    line = rp.facts(tab).locator(cd("review-held"))
    tab.goto(rp.address(server, name))
    expect(line).to_have_attribute("data-n", "2")
    failed = pf.fail(tab, held_reads, count=2, error=UNREAD)

    server.delete(f"/api/held/{older['id']}").expect_ok()

    rp.pumped(tab, lambda: len(failed) == 2, timeout=FOLLOWS / 1000, what="the reads of the held entries failed")
    expect(line).to_have_attribute("data-n", "1", timeout=FOLLOWS)

    tab.goto(server.url("/held"))
    pf.expect_attrs(hp.cards(tab), "data-id", [newer["id"]])
    failed = pf.fail(tab, held_reads, count=2, error=UNREAD)

    server.delete(f"/api/held/{newer['id']}").expect_ok()

    rp.pumped(tab, lambda: len(failed) == 2, timeout=FOLLOWS / 1000, what="the reads of the held entries failed")
    expect(tab.locator(cd("held-none"))).to_be_visible(timeout=FOLLOWS)
    expect(hp.cards(tab)).to_have_count(0)


def test_on_a_review_done_elsewhere_a_drafted_withdrawal_keeps_delete_and_a_drafted_edit_offers_no_edit(pair, note, tab):
    first, second, remote = pair
    name = hp.served(pair, note)
    head = g.head(first.repo.worktree)
    first.served().act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    server = second.served()
    (edit,) = g.read_review(second.store, name).edits
    withdrawal = server.act_ok(name, "scratch", "withdraw", edit=edit).json["id"]
    changed = server.act_ok(name, "scratch", "edit", path="calc.py", commit=head, text=MEAN).json["id"]
    first.ok("review", "done")
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    tab.goto(rp.address(server, name))
    expect(rp.state_pill(tab)).to_have_text("Done")
    rp.tab_button(tab, "files").click()

    pending = tab.locator(cd("pending-edit"))
    expect(pending.locator(f'[data-act=draft-delete][data-id="{withdrawal}"]')).to_be_visible()
    card = tab.locator(cd("edit-draft"))
    expect(card.locator(f'[data-act=draft-delete][data-id="{changed}"]')).to_be_visible()
    expect(tab.locator("[data-act=edit-file], [data-act=draft-edit]")).to_have_count(0)

    pending.locator(f'[data-act=draft-delete][data-id="{withdrawal}"]').click()

    pf.until(lambda: [found["id"] for found in server.drafts(name)] == [changed], what="the drafted withdrawal deleted")
    expect(pending.locator("[data-act=draft-delete]")).to_have_count(0)


def test_a_held_descriptions_card_shows_its_conflict_once(pair, note, tab):
    first, second, _ = pair
    name = hp.served(pair, note, lc.DESCRIPTION)
    (described,) = hp.held_back(
        pair,
        lambda server: server.act_ok(name, "direct", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION),
        lambda: first.ok("review", "text", note(lc.RIVAL_DESCRIPTION)),
    )
    tab.goto(second.served().url("/held"))
    shown = hp.card(tab, described["id"])

    expect(shown.locator(cd("held-reason"))).to_have_text(lc.BOTH_SIDES)
    assert hp.said(shown).count("<<<<<<< this instance") == 1
    assert shown.locator(cd("held-shows")).locator("pre").evaluate("(el) => el.textContent").rstrip("\n") == lc.CONFLICT.rstrip("\n")


def test_the_remote_dialog_follows_another_remote_and_one_taken_away_and_keeps_what_is_typed(repo, coduck, start_server, isolated, tab, tmp_path):
    instance, remote = hp.alone(isolated, repo, coduck, start_server, tmp_path)
    server = instance.serve(sync.ASKED)
    sync.at_rest(instance, remote)
    tab.goto(server.url("/issues"))
    box = hp.open_remote(tab)
    expect(box.locator(cd("remote-url"))).to_have_text(str(remote))
    field = box.locator(cd("field", field="remote"))
    field.fill(TYPED)
    other = g.init_bare(tmp_path / "remotes" / "other.git")

    instance.ok("state", "remote", "set", other, cwd=tmp_path)

    expect(box.locator(cd("remote-url"))).to_have_text(str(other), timeout=FOLLOWS)
    expect(box.locator(cd("remote-push"))).to_be_visible()
    expect(field).to_have_value(TYPED)

    instance.ok("state", "remote", "remove", cwd=tmp_path)

    expect(box.locator(cd("remote-url"))).to_have_count(0, timeout=FOLLOWS)
    expect(box.locator(cd("remote-push"))).to_have_count(0)
    expect(field).to_have_value(TYPED)


def test_a_failed_first_read_of_the_state_repository_is_read_again_at_the_next_answer_of_the_watch(coduck, start_server, isolated, tab, tmp_path):
    sf.seed(isolated, sf.PRODUCTS, remote=False)
    repositories.made(isolated, "shared", sf.PRODUCTS)
    coduck.ok(tmp_path, "state", "switch", "shared")
    server = start_server()
    failed = pf.fail(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/state", error=UNREAD)

    tab.goto(server.url("/issues"))

    rp.pumped(tab, lambda: len(failed) == 1, what="the first read of the state repository failed")
    shown = hp.remote_notice(tab)
    expect(shown).to_contain_text("The state repository shared at", timeout=FOLLOWS)
    expect(shown.locator(cd("state-name"))).to_have_text("shared")


def test_a_held_rename_of_a_view_is_named_in_words_with_what_it_asked_for(pair, note, tab):
    first, second, _ = pair
    hp.served(pair, note)
    first.served().post("/api/pins/views", {"name": "Open", "page": "issues", "query": "state=todo"}).expect_ok()
    sync.at_rest(first, pair[2])
    sync.turned(second, pair[2])

    (renamed,) = hp.held_back(
        pair,
        lambda server: server.put("/api/pins/views/Open", {"name": "Mine"}).expect_ok(),
        lambda: first.served().put("/api/pins/views/Open", {"name": "Theirs"}).expect_ok(),
    )
    tab.goto(second.served().url("/held"))
    shown = hp.card(tab, renamed["id"])

    expect(shown.locator(".held-kind")).to_have_text("Rename")
    expect(shown.locator(cd("held-shows"))).to_have_text(second.held()[0]["shows"]["words"])


def test_closing_the_notice_of_a_failed_fetch_says_that_the_fetches_fail(repo, coduck, start_server, isolated, tab, tmp_path):
    instance, remote = hp.alone(isolated, repo, coduck, start_server, tmp_path)
    server = instance.serve(sync.ASKED)
    sync.at_rest(instance, remote)
    hp.fetch_failed_alone(instance)
    tab.goto(server.url("/issues"))
    shown = hp.remote_notice(tab)
    expect(shown).to_contain_text("The last fetch from")

    shown.locator(cd("notice-close")).click()

    expect(shown).to_have_count(0)
    expect(pf.toast(tab)).to_have_text("The notice stays closed in this browser tab while the fetches fail. The settings still count it until a fetch goes through.")


def test_a_draft_posted_and_deleted_whose_read_after_failed_is_posted_no_more(pair, note, tab):
    name, draft = done_with_a_drafted_reply(pair, note)
    server = pair[1].served()
    tab.goto(rp.address(server, name))
    message = drafted(tab, draft)
    expect(message.locator(cd("draft-post-now"))).to_be_visible()
    at = server.at(name)
    seen = {"deleted": False, "failed": 0, "failing": True}

    def handle(route) -> None:
        request = route.request
        path = urlsplit(request.url).path
        if request.method == "DELETE" and path == f"{at}/drafts/{draft}":
            seen["deleted"] = True
        elif request.method == "GET" and seen["deleted"] and seen["failing"] and path in (at, f"{at}/version"):
            seen["failed"] += 1
            route.fulfill(status=503, content_type="application/json", body='{"error": "' + UNREAD + '"}')
            return
        route.fallback()

    tab.route("**/*", handle)
    sent = hp.sent(tab)

    message.locator(cd("draft-post-now")).click()

    rp.pumped(tab, lambda: seen["failed"] >= 1, what="the read after the write failed")
    expect(message.locator(cd("draft-posted"))).to_be_visible()
    expect(message.locator(cd("draft-post-now"))).to_have_count(0)
    tab.wait_for_timeout(1_000)
    expect(message.locator(cd("draft-post-now"))).to_have_count(0)
    seen["failing"] = False
    expect(message).to_have_count(0, timeout=FOLLOWS)
    assert [(method, path) for method, path, _ in sent] == [("POST", f"{at}/actions"), ("DELETE", f"{at}/drafts/{draft}")]
    assert server.drafts(name) == []
    assert g.read_review(pair[1].store, name).messages(CONVERSATION).count(DRAFTED_REPLY) == 1
