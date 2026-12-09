"""Rules 483 to 486: the remote and the state repository as the sync of 1.5.0 sees them. The name of the state
repository the server serves stands in the row Remote of the settings, in the remote's dialog and in the notice of no
remote. The dialog says how the last push and the last fetch went, what waits to be pushed, what is held back and how
large the log of actions is, offers Fetch and push now while either failed, and follows the sync while it is open,
drawing its lines and nothing else, so that an address typed in its field stays. The notice and the row of a remote
that cannot be reached say how many changes wait, and a failed fetch has a notice of its own. Drafts on a review that
another instance marked done stay, each can be dropped, and a drafted reply can be posted as a message. A held entry,
a fetch and a review done elsewhere are made with two instances on one remote, as tests/syncfixtures.py makes them;
an instance cut off from the remote is one whose git cannot reach it."""

import re

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import heldpage as hp
import pagefixtures as pf
import remotefixtures as rf
import repositoryfixtures as repositories
import reviewpage as rp
import statefixtures as sf
import syncfixtures as sync
from conftest import CoDuck, Server
from heldpage import CONVERSATION, FOLLOWS
from pagefixtures import cd

expect.set_options(timeout=10_000)

PRODUCT = sf.REVIEWED_PRODUCT
NO_REPOSITORY = "does not appear to be a git repository"
LINES = ("remote-push", "remote-fetch", "remote-waiting", "remote-held")
SECONDS = r"[0-9]+(\.[0-9]+)? seconds?"
PUSHED = re.compile(rf"Pushed .+, in {SECONDS}\.?")
FETCHED = re.compile(rf"Fetched .+, in {SECONDS}; the next fetch comes within 10 seconds while a page is open, and within 2 minutes otherwise\.?")
PUSH_FAILED = re.compile(r"The push at .+ failed: .+")
FETCH_FAILED = re.compile(r"The fetch at .+ could not reach the remote: .+")
SYNCS = "The server pushes within a second of every change and fetches what other instances wrote, every 10 seconds while a page is open. It never forces a push and never deletes anything there."
FETCHES_NOTHING = "fetches nothing from the remote"
TYPED = "git@example.test:you/another-state.git"
DONE_ELSEWHERE = "This review was marked done on another instance while you had {n} drafts here. They stay until you drop them, and a drafted reply can still be posted as a message."
IN_CONVERSATION = "Drafted for the conversation."
ON_THREAD = "Drafted on the thread."
A_THREAD = "A drafted thread on the guide."


@pytest.fixture
def pair(isolated, repo, coduck, start_server, tmp_path) -> hp.Pair:
    return sync.pair(isolated, repo, coduck, start_server, tmp_path)


def lines_of(box) -> dict:
    return {hook: box.locator(cd(hook)) for hook in LINES}


def expect_said(scope, pattern: re.Pattern[str], timeout: float = 10) -> None:
    """Waits until the text of the locator, its white space made single spaces, matches the pattern whole."""
    last = ""

    def holds() -> bool:
        nonlocal last
        last = hp.said(scope)
        return pattern.fullmatch(last) is not None

    try:
        pf.until(holds, timeout=timeout)
    except AssertionError:
        raise AssertionError(f"the line says {last!r}, which {pattern.pattern!r} does not match") from None


def kept(box, field) -> None:
    """Fails unless the remote's dialog is the one opened, and its field the one typed in, with what was typed, the
    focus and the caret where they were left."""
    expect(box).to_have_attribute("data-kept-open", "yes")
    expect(field).to_have_value(TYPED)
    assert field.evaluate("(el) => [el.dataset.typedHere || null, document.activeElement === el, el.selectionStart, el.selectionEnd]") == ["yes", True, 4, 4]


def failed_fetch(found: dict) -> bool:
    return found["fetched"] is not None and not found["fetched"]["ok"] and not found["pending"]


def drafted_message(page, draft: str):
    """The drafted message whose Delete names the draft, in a thread, in the conversation or as a drafted thread."""
    return page.locator(cd("message")).filter(has=page.locator(f'[data-act=draft-delete][data-id="{draft}"]'))


# ==== the name of the state repository, rule 483


def test_the_name_of_the_state_repository_stands_in_the_settings_the_dialog_and_the_notice(coduck, start_server, isolated, tab, tmp_path):
    sf.seed(isolated, sf.PRODUCTS, remote=False)
    repositories.made(isolated, "shared", sf.PRODUCTS)
    coduck.ok(tmp_path, "state", "switch", "shared")
    server = start_server()
    state = server.get("/api/state").expect_ok().json
    shown = hp.remote_notice(tab)
    tab.goto(server.url("/issues"))

    assert state["name"] == "shared"
    expect(shown).to_have_attribute("data-why", "none")
    expect(shown).to_contain_text(f"The state repository shared at {state['path']} has no remote")
    expect(shown.locator(cd("state-name")).first).to_have_text("shared")

    remote = rf.bare(tmp_path)
    coduck.ok(tmp_path, "state", "remote", "set", remote)

    expect(shown).to_have_count(0, timeout=FOLLOWS)
    hp.open_settings(tab)
    row = hp.settings_row(tab, "remote")
    expect(row).to_have_attribute("data-state", "set", timeout=FOLLOWS)
    expect(row).to_contain_text(f"The state repository shared pushes to {remote}")
    expect(row.locator(cd("state-name")).first).to_have_text("shared")
    row.click()
    box = hp.remote_dialog(tab)
    expect(box).to_contain_text(f"The state repository shared, at {state['path']}")
    expect(box.locator(cd("state-name")).first).to_have_text("shared")


# ==== the remote's dialog, rule 484


def test_the_dialog_says_the_last_push_the_last_fetch_and_what_waits_and_is_held(pair, note, tab):
    second = pair[1]
    name = hp.served(pair, note, pace=sync.ASKED)
    hp.notes_held(pair, name, 2)
    view = second.view()
    server = second.served()
    assert (view["last"]["ok"], view["fetched"]["ok"], view["waiting"], view["held"]) == (True, True, 0, 2)
    tab.goto(server.url("/issues"))

    box = hp.open_remote(tab)

    lines = lines_of(box)
    expect_said(lines["remote-push"], PUSHED)
    assert hp.times_in(lines["remote-push"]) == [view["last"]["at"]]
    expect_said(lines["remote-fetch"], FETCHED)
    assert hp.times_in(lines["remote-fetch"]) == [view["fetched"]["at"]]
    expect(lines["remote-waiting"]).to_have_text("Everything written here is at the remote.")
    expect(lines["remote-held"]).to_contain_text("2 actions did not land: Show them")
    expect(lines["remote-held"].locator("a")).to_have_attribute("href", "/held")
    expect(box).to_contain_text(f"The log of actions holds {view['log']['entries']} entries, ")
    expect(box).to_contain_text(SYNCS)
    expect(box).not_to_contain_text(FETCHES_NOTHING)
    expect(box.locator(cd("remote-retry"))).to_have_count(0)
    box.locator(cd("dialog-cancel")).click()
    expect(box).to_have_count(0)

    second.offline()
    for body in ("Written while cut off.", "Written while still cut off."):
        server.act_ok(name, "direct", "reply", thread=CONVERSATION, body=body)
    hp.until_view(second, lambda found: rf.failed(found) and found["waiting"] == 2 and not found["pending"], "two writes that cannot reach the remote")
    server.post("/api/remote/push", {}).expect_ok()
    failing = hp.until_view(second, lambda found: rf.failed(found) and failed_fetch(found), "the fetch and the push of Try again")
    box = hp.open_remote(tab)

    expect_said(lines["remote-push"], PUSH_FAILED)
    expect(lines["remote-push"]).to_contain_text(NO_REPOSITORY)
    pf.until(lambda: hp.times_in(lines["remote-push"]) == [second.view()["last"]["at"]], what="the push line at the time of the last push")
    expect_said(lines["remote-fetch"], FETCH_FAILED)
    expect(lines["remote-fetch"]).to_contain_text(NO_REPOSITORY)
    assert hp.times_in(lines["remote-fetch"]) == [failing["fetched"]["at"]]
    expect(lines["remote-waiting"]).to_have_text("2 changes written here wait to be pushed.")
    expect(lines["remote-held"]).to_contain_text("2 actions did not land: Show them")
    expect(box.locator(cd("remote-retry"))).to_have_text("Fetch and push now")


def test_fetch_and_push_now_fetches_and_pushes(repo, coduck, start_server, isolated, tab, tmp_path):
    instance, remote = hp.alone(isolated, repo, coduck, start_server, tmp_path)
    server = instance.serve(sync.ASKED)
    sync.at_rest(instance, remote)
    view = hp.fetch_failed_alone(instance)
    tab.goto(server.url("/issues"))
    box = hp.open_remote(tab)
    retry = box.locator(cd("remote-retry"))

    assert (view["last"]["ok"], view["fetched"]["ok"]) == (True, False)
    expect(retry).to_have_text("Fetch and push now")

    box.locator(cd("dialog-cancel")).click()
    instance.offline()
    instance.ok("issue", "new", "-p", PRODUCT, "-t", "Written while cut off", cwd=tmp_path)
    hp.until_view(instance, lambda found: rf.failed(found) and found["waiting"] == 1 and not found["pending"], "the push that cannot reach the remote")
    instance.online()
    fetches, pushes = len(instance.net.fetches()), len(instance.net.pushes())
    box = hp.open_remote(tab)
    expect(retry).to_have_text("Fetch and push now")

    retry.click()

    expect(pf.toast(tab)).to_contain_text(f"Fetching from {remote} and pushing to it now.")
    sync.at_rest(instance, remote)
    after = instance.view()
    assert (after["last"]["ok"], after["fetched"]["ok"], after["waiting"]) == (True, True, 0)
    assert [call.ok for call in instance.net.fetches()[fetches:]] == [True]
    assert [call.ok for call in instance.net.pushes()[pushes:]] == [True]
    expect(hp.remote_notice(tab)).to_have_count(0, timeout=FOLLOWS)
    expect(hp.cog_count(tab)).to_have_attribute("data-n", "0")


def test_the_dialogs_lines_follow_the_sync_and_keep_what_is_typed(pair, note, tab):
    first, second, remote = pair
    first.serve()
    name = CoDuck.opened(first.run("review", "new", note(g.DESCRIPTION)))
    notes = [hp.noted(first.served(), name, f"{hp.ONCE} Note {n}.") for n in (1, 2)]
    sync.at_rest(first, remote)
    second.net.hold("fetch")
    server = second.serve(sync.ASKED)
    tab.goto(server.url("/issues"))
    box = hp.open_remote(tab)
    lines = lines_of(box)
    expect(lines["remote-fetch"]).to_have_text("Not fetched yet")
    field = box.locator(cd("field", field="remote"))
    field.fill(TYPED)
    field.evaluate("(el) => { el.setSelectionRange(4, 4); el.dataset.typedHere = 'yes'; }")
    box.evaluate("(el) => { el.dataset.keptOpen = 'yes'; }")

    second.net.release("fetch")

    expect_said(lines["remote-fetch"], FETCHED, timeout=FOLLOWS / 1000)
    kept(box, field)

    sync.at_rest(second, remote)
    second.offline()
    for nid in notes:
        hp.renoted(server, name, nid, hp.TWICE)

    expect(lines["remote-waiting"]).to_have_text("2 changes written here wait to be pushed.", timeout=FOLLOWS)
    expect_said(lines["remote-push"], PUSH_FAILED)
    kept(box, field)

    for nid in notes:
        hp.renoted(first.served(), name, nid, hp.THRICE)
    sync.at_rest(first, remote)
    second.online()
    sync.turned(second, remote)

    expect(lines["remote-held"]).to_contain_text("2 actions did not land: Show them", timeout=FOLLOWS)
    expect(lines["remote-waiting"]).to_have_text("Everything written here is at the remote.")
    expect_said(lines["remote-push"], PUSHED)
    kept(box, field)


# ==== a remote that cannot be reached, rule 485


def test_a_remote_that_cannot_be_reached_says_how_many_changes_wait(repo, coduck, start_server, isolated, tab, tmp_path):
    instance, remote = hp.alone(isolated, repo, coduck, start_server, tmp_path)
    server = instance.serve(sync.ASKED)
    sync.at_rest(instance, remote)
    instance.offline()
    for title in ("Written while cut off", "Written while still cut off"):
        instance.ok("issue", "new", "-p", PRODUCT, "-t", title, cwd=tmp_path)
    view = hp.until_view(instance, lambda found: rf.failed(found) and found["waiting"] == 2 and not found["pending"], "two changes that cannot reach the remote")
    shown = hp.remote_notice(tab)
    tab.goto(server.url("/issues"))

    expect(shown).to_have_attribute("data-why", "failed")
    expect(shown).to_contain_text(f"The last push to {remote} failed at")
    expect(shown).to_contain_text(NO_REPOSITORY)
    expect(shown).to_contain_text("2 changes wait here and go with the next push that reaches it.")
    expect(shown).not_to_contain_text("tries again")
    assert hp.times_in(shown) == [view["last"]["at"]]
    expect(hp.cog_count(tab)).to_have_attribute("data-n", "1")
    hp.open_settings(tab)
    row = hp.settings_row(tab, "remote")
    expect(row).to_have_attribute("data-state", "failed")
    expect(row).to_contain_text("the last push failed; 2 changes wait")
    hp.close_settings(tab)

    instance.online()
    server.post("/api/remote/push", {}).expect_ok()

    expect(shown).to_have_count(0, timeout=FOLLOWS)
    expect(hp.cog_count(tab)).to_have_attribute("data-n", "0")
    sync.at_rest(instance, remote)


def test_a_failed_fetch_shows_its_notice(repo, coduck, start_server, isolated, tab, tmp_path):
    instance, remote = hp.alone(isolated, repo, coduck, start_server, tmp_path)
    server = instance.serve(sync.ASKED)
    sync.at_rest(instance, remote)
    view = hp.fetch_failed_alone(instance)
    shown = hp.remote_notice(tab)
    tab.goto(server.url("/issues"))

    assert (view["last"]["ok"], view["fetched"]["ok"], view["waiting"]) == (True, False, 0)
    expect(shown).to_contain_text(f"The last fetch from {remote} failed at")
    expect(shown).to_contain_text(NO_REPOSITORY)
    expect(shown).to_contain_text("Changes made on other instances show here once a fetch reaches it.")
    expect(shown).not_to_contain_text("The last push")
    assert hp.times_in(shown) == [view["fetched"]["at"]]
    expect(shown.locator(cd("notice-close"))).to_have_count(1)
    expect(hp.cog_count(tab)).to_have_attribute("data-n", "1")
    hp.open_settings(tab)
    expect(hp.settings_row(tab, "remote")).to_have_attribute("data-state", "failed")
    hp.close_settings(tab)

    server.post("/api/remote/push", {}).expect_ok()

    expect(shown).to_have_count(0, timeout=FOLLOWS)
    expect(hp.cog_count(tab)).to_have_attribute("data-n", "0")


# ==== drafts on a review done elsewhere, rule 486


def test_drafts_on_a_review_done_elsewhere_stay_and_can_be_dropped_or_posted_as_messages(pair, note, tab):
    first, second, remote = pair
    name = hp.served(pair, note)
    thread = hp.questioned(pair, name)
    server = second.served()
    at = Server.at(name)
    whole = server.anchor("doc.md", "new", None, commit=g.head(second.repo.worktree))
    reply = server.act_ok(name, "scratch", "reply", thread=CONVERSATION, body=IN_CONVERSATION).json["id"]
    answer = server.act_ok(name, "scratch", "reply", thread=thread, body=ON_THREAD).json["id"]
    drafted = server.act_ok(name, "scratch", "thread", anchor=whole, body=A_THREAD).json["id"]
    first.ok("review", "done")
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    notice = rp.facts(tab).locator(cd("drafts-on-done"))
    assert server.review(name)["review"]["state"] == "done"
    assert [draft["id"] for draft in server.drafts(name)] == [reply, answer, drafted]
    tab.goto(rp.address(server, name))

    expect(rp.state_pill(tab)).to_have_text("Done")
    expect(notice).to_have_text(DONE_ELSEWHERE.format(n=3))
    expect(tab.locator(cd("post-all"))).to_have_count(0)
    expect(tab.locator("[data-act=draft-edit]")).to_have_count(0)
    expect(drafted_message(tab, reply).locator(cd("draft-post-now"))).to_have_count(1)
    sent = hp.sent(tab)

    drafted_message(tab, reply).locator(cd("draft-post-now")).click()

    expect(drafted_message(tab, reply)).to_have_count(0)
    expect(rp.conversation(tab).locator(cd("message"), has_text=IN_CONVERSATION)).to_have_count(1)
    expect(notice).to_have_text(DONE_ELSEWHERE.format(n=2))
    pf.until(lambda: [draft["id"] for draft in server.drafts(name)] == [answer, drafted], what="the posted draft deleted")
    assert [(method, path) for method, path, _ in sent] == [("POST", f"{at}/actions"), ("DELETE", f"{at}/drafts/{reply}")]
    posted = sent[0][2]
    assert isinstance(posted, dict)
    assert {key: posted.get(key) for key in ("mode", "kind", "thread", "body")} == {"mode": "direct", "kind": "reply", "thread": CONVERSATION, "body": IN_CONVERSATION}

    rp.tab_button(tab, "files").click()
    shown = rp.thread(tab.locator("#app"), thread)
    expect(drafted_message(tab, answer).locator(cd("draft-post-now"))).to_have_count(1)
    expect(drafted_message(tab, drafted)).to_have_count(1)
    expect(drafted_message(tab, drafted).locator(cd("draft-post-now"))).to_have_count(0)
    expect(tab.locator("[data-act=draft-edit]")).to_have_count(0)
    drafted_message(tab, drafted).locator("[data-act=draft-delete]").click()

    expect(drafted_message(tab, drafted)).to_have_count(0)
    pf.until(lambda: [draft["id"] for draft in server.drafts(name)] == [answer], what="the drafted thread dropped")

    drafted_message(tab, answer).locator(cd("draft-post-now")).click()

    expect(drafted_message(tab, answer)).to_have_count(0)
    expect(shown.locator(cd("message"), has_text=ON_THREAD)).to_have_count(1)
    pf.until(lambda: server.drafts(name) == [], what="every draft gone")
    rp.tab_button(tab, "overview").click()
    expect(notice).to_have_count(0)
    assert second.held() == []
    sync.both_at_rest(first, second, remote)
    for instance in (first, second):
        read = g.read_review(instance.store, name)
        assert (read.messages(CONVERSATION)[-1], read.messages(thread)) == (IN_CONVERSATION, [hp.QUESTION, ON_THREAD]), instance.name
