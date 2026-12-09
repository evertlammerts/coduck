"""Rules 386 to 389, 396 to 398 and 430, the second bullet of rule 354 and rules 373 to 375 end to end: two instances
of one user on one state repository, each with a state folder, a clone and a server of its own, on one remote that is
a bare repository in the test's folder. The server's sync fetches main, the reviews of both families, the comments and
the pins into refs/incoming/ at its pace, by refspecs on its command line, writing no setting and no FETCH_HEAD and
pruning nothing; takes in what another instance pushed; replays what is pending here on what the remote holds, each
entry judged by its landing rule, in the log's order; pushes, and ends each ref by how the remote answered; records a
head that moved ahead; and says what is pending and held. An instance is cut off from the remote by a git on its path
that points the remote's URL at a folder that is not there, so that no test reaches the network, and the paces of
rule 430 are set on the module, as the tests of the remote set SOON."""

from __future__ import annotations

import itertools
import json
import time
from pathlib import Path
from typing import NamedTuple

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import landingcases as lc
import logfixtures as lf
import remotefixtures as rf
import reviewpage as rp
import statefixtures as sf
import syncfixtures as sync
from conftest import CoDuck
from syncfixtures import ISSUE, ISSUE_REF, MAIN, PROJECT, SETTLE, SLACK, Instance, Pace

PINS = "refs/coduck/pins/home"
# A review of the family named before 1.5.0, as the migration keeps one.
NAMED_BEFORE = "refs/coduck/reviews/7-keep-the-older-name"
# Where versions before 1.0.0 archived a review on the remote with coduck push, and where they numbered one, under
# prefixes of refs/coduck/ that the fetch never names.
ARCHIVED = "refs/coduck/demo/20261201T101500Z-1-words"
NUMBERED = "refs/coduck/2"
ELSEWHERE = "refs/heads/elsewhere"
FIFTH = {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}
# Each git setting of the fetch and of the remote that would prune what the remote lacks, were the fetch to read them.
PRUNING = {"fetch.prune": "true", "fetch.pruneTags": "true", "remote.origin.prune": "true", "remote.origin.pruneTags": "true"}
NO_REPOSITORY = "does not appear to be a git repository"


@pytest.fixture
def pair(isolated, repo, coduck, start_server, tmp_path) -> tuple[Instance, Instance, Path]:
    return sync.pair(isolated, repo, coduck, start_server, tmp_path)


def opened(instance: Instance, note, description: str = g.DESCRIPTION) -> str:
    """Opens a review of the branch of the instance's clone by its command, and answers its name."""
    return CoDuck.opened(instance.run("review", "new", note(description)))


def ids(instance: Instance, kind: str) -> list[str]:
    """The action ids of the entries of the kind given in the instance's log, in the order they were appended."""
    return [entry["id"] for entry in instance.entries() if entry["kind"] == kind]


def actions_at(remote: Path, ref: str) -> list[str | None]:
    """The action id of each commit of the remote's ref, oldest first, None for a commit that carries none."""
    return [action for _, action in lf.carried(remote, rf.refs_of(remote)[ref])]


def commit_of_action(remote: Path, ref: str, action: str) -> str:
    found = [sha for sha, named in lf.carried(remote, rf.refs_of(remote)[ref]) if named == action]
    assert len(found) == 1, f"{len(found)} commits of {ref} at the remote carry action {action}"
    return found[0]


def messages(read: dict, thread: str) -> list[str]:
    return [event["body"] for found in read["threads"] if found["id"] == thread for event in found["events"] if event["type"] == "message"]


def thread_of(read: dict, thread: str) -> dict:
    return next(found for found in read["threads"] if found["id"] == thread)


def log_size(instance: Instance) -> int:
    return instance.log.stat().st_size if instance.log.exists() else 0


def archive_at(remote: Path) -> str:
    """A review that a version before 1.0.0 archived on the remote, kept under ARCHIVED; answers its commit."""
    record = {"format": 7, "reviewers": [], "repo": "demo", "branch": g.BRANCH, "base": "refs/heads/main", "title": "Words", "author": "old-session", "opened": "2026-12-01T10:15:00+00:00", "state": "open"}
    archived = g.review_7(remote, 1, record, "# Words\n")[-1]
    g.git(remote, "update-ref", ARCHIVED, archived, "")
    g.git(remote, "update-ref", "-d", "refs/coduck/1", archived)
    return archived


def pins_at(remote: Path) -> str:
    """The pins ref at the remote, rule 415, as another instance that pinned a project pushed it; answers its
    commit."""
    pinned = g.lone_commit(remote, "pin project 1-a-remote-for-the-state\n", {"pins.json": json.dumps({"format": 1, "projects": [PROJECT]}, indent=2) + "\n"})
    g.git(remote, "update-ref", PINS, pinned, "")
    return pinned


def problems_of(instance: Instance) -> list[str]:
    """The refs the remote's view of the instance's server names as problems."""
    return [item["ref"] for item in instance.view()["problems"]]


def resolve_held(first: Instance, second: Instance, remote: Path, note) -> tuple[str, str, str, list[str]]:
    """The second instance, cut off from the remote, replies on a thread, resolves it and replies in the conversation,
    while the first replies on the thread too; back online, its replay lands both replies and holds the resolve
    back, since a message came in. Both servers run. Answers the review's name, the thread, the resolve's action id
    and those of the two replies."""
    name = opened(first, note)
    thread = first.served().new_thread(name, path="doc.md", side="new", lines=None, commit=g.head(first.repo.worktree), body="Is the guide's title right?")
    sync.both_at_rest(first, second, remote)
    second.offline()
    server = second.served()
    server.act_ok(name, "direct", "reply", thread=thread, body="It reads well here.")
    server.act_ok(name, "direct", "resolve", thread=thread)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Read it all.")
    resolve, replies = ids(second, "resolve")[-1], ids(second, "reply")[-2:]
    first.ok("review", "reply", thread, note("The title changes once more."))
    sync.at_rest(first, remote)
    second.online()
    sync.both_at_rest(first, second, remote)
    return name, thread, resolve, replies


def judged(instance: Instance, action: str) -> int:
    """How many records of the instance's log hold a verdict that holds the entry back: its held records and the
    replays that held it."""
    return sum(1 for record in instance.records() if (record.kind == "held" and record.payload["id"] == action) or (record.kind == "replayed" and action in record.payload.get("held", {})))


# ==== the fetch, rule 386


def test_the_fetch_takes_main_reviews_comments_and_pins_and_nothing_else(pair, note):
    first, second, remote = pair
    first.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    first.served().new_comment("issues", ISSUE, "Goes with main.")
    sync.at_rest(first, remote)
    g.git(remote, "update-ref", NAMED_BEFORE, rf.refs_of(remote)[ref], "")
    pins_at(remote)
    archived = archive_at(remote)
    elsewhere = g.lone_commit(remote, "A branch of the remote's own")
    g.git(remote, "update-ref", ELSEWHERE, elsewhere, "")
    tagged = g.lone_commit(remote, "Tagged at the remote")
    g.git(remote, "update-ref", "refs/tags/v1", tagged, "")
    noted = g.lone_commit(remote, "A note of git's at the remote")
    g.git(remote, "update-ref", "refs/notes/commits", noted, "")
    theirs = rf.refs_of(remote)

    second.serve()
    sync.at_rest(second, remote)

    taken = (MAIN, ref, NAMED_BEFORE, ISSUE_REF, PINS)
    assert g.refs(second.store, lf.INCOMING) == {lf.incoming_of(found): theirs[found] for found in (*taken, ELSEWHERE)}
    assert g.refs(second.store, ("refs/heads/", "refs/coduck/")) == {found: theirs[found] for found in taken}
    assert [found for found in g.refs(second.store, "refs/") if not found.startswith((MAIN, "refs/coduck/", lf.FETCHED, lf.INCOMING))] == []
    assert [sha for sha in (archived, tagged, noted) if g.has_object(second.store, sha)] == []
    sync.reads_alike(first, second, reviews=[name], comments=[("issues", ISSUE)])


def test_the_fetch_writes_no_setting_and_no_fetch_head_and_prunes_nothing(isolated, repo, coduck, start_server, tmp_path, note):
    first, second, remote = sync.pair(isolated, repo, coduck, start_server, tmp_path, settings=PRUNING)
    first.serve()
    second.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    first.served().new_comment("issues", ISSUE, "Kept here after the remote lost it.")
    g.git(remote, "update-ref", "refs/tags/v1", g.lone_commit(remote, "Tagged at the remote"), "")
    sync.both_at_rest(first, second, remote)
    settings = [rf.config_of(instance.store) for instance in (first, second)]
    kept = {found: sha for found, sha in g.refs(second.store, "refs/").items() if found.endswith((ref.removeprefix("refs/"), ISSUE_REF.removeprefix("refs/")))}
    g.git(remote, "update-ref", "-d", ref)
    g.git(remote, "update-ref", "-d", ISSUE_REF)
    g.git(remote, "update-ref", "-d", "refs/tags/v1")
    fetches = len(second.net.fetches())

    first.ok("issue", "set", ISSUE, "state", "in progress")
    sync.at_rest(first, remote, refs=[MAIN])
    sync.until(lambda: len([call for call in second.net.fetches()[fetches:] if call.ok]) >= 2, what="two fetches after the remote lost the review")
    sync.at_rest(second, remote, refs=[MAIN])

    assert len(kept) == 6
    assert {found: g.refs(second.store, "refs/").get(found) for found in kept} == kept
    assert g.refs(second.store, "refs/tags/") == {}
    assert [rf.config_of(instance.store) for instance in (first, second)] == settings
    assert [instance.name for instance in (first, second) if (instance.store / "FETCH_HEAD").exists()] == []
    calls = first.net.fetches() + second.net.fetches()
    assert calls != []
    assert [(call.repository(), sorted(call.refspecs())) for call in calls if (call.repository(), sorted(call.refspecs())) != ("origin", sorted(sync.REFSPECS))] == []

    second.served().stop()
    fetches = len(second.net.fetches())
    second.ok("issue", "set", ISSUE, "state", "paused")
    second.ok("review", "show", "-r", name, cwd=second.repo.root)
    second.ok("issue", "list")
    assert len(second.net.fetches()) == fetches


def test_the_older_refs_at_the_remote_are_never_fetched(pair, note):
    first, second, remote = pair
    archived = archive_at(remote)
    record = {"format": 7, "reviewers": [], "repo": "demo", "branch": g.BRANCH, "base": "refs/heads/main", "title": "Numbers", "author": "old-session", "opened": "2026-11-30T10:15:00+00:00", "state": "open"}
    numbered = g.review_7(remote, 2, record, "# Numbers\n")[-1]
    first.serve()
    second.serve()

    name = opened(first, note)
    sync.both_at_rest(first, second, remote)

    for instance in (first, second):
        assert [found for found in g.refs(instance.store, "refs/") if found.endswith((ARCHIVED.removeprefix("refs/"), NUMBERED.removeprefix("refs/")))] == []
        assert [sha for sha in (archived, numbered) if g.has_object(instance.store, sha)] == []
    assert {found: sha for found, sha in rf.refs_of(remote).items() if found in (ARCHIVED, NUMBERED)} == {ARCHIVED: archived, NUMBERED: numbered}
    assert g.review_ref(name) in rf.refs_of(remote)
    assert [spec for call in first.net.fetches() + second.net.fetches() for spec in call.refspecs() if spec not in sync.REFSPECS] == []


def test_a_remote_without_pins_or_reviews_named_by_branch_fetches_all_the_same(pair):
    first, second, remote = pair
    first.serve()
    first.served().new_comment("issues", ISSUE, "Comments alone go to the remote.")
    sync.at_rest(first, remote)
    assert set(rf.refs_of(remote)) == {MAIN, ISSUE_REF}

    second.serve()
    sync.at_rest(second, remote)

    fetched = second.view()["fetched"]
    assert (fetched["ok"], fetched["error"]) == (True, None)
    assert [call.code for call in second.net.fetches() if call.end is not None and not call.ok] == []
    assert (second.tip(MAIN), second.tip(ISSUE_REF)) == (first.tip(MAIN), first.tip(ISSUE_REF))
    sync.reads_alike(first, second, comments=[("issues", ISSUE)])


# ==== taking in, rule 387


def test_a_ref_another_instance_moved_is_taken_in_at_the_next_turn(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.both_at_rest(first, second, remote)
    taken = sum(1 for record in second.records() if record.kind == "taken")

    first.ok("review", "reply", "conversation", note("Pushed from the first machine."))
    first.ok("issue", "new", "-p", "1-coduck", "-t", "Made on the first machine")
    sync.at_rest(first, remote)
    sync.at_rest(second, remote)

    assert (second.tip(ref), second.tip(MAIN)) == (first.tip(ref), first.tip(MAIN))
    assert messages(sync.review_read(second, name), "conversation") == ["Pushed from the first machine."]
    assert sum(1 for record in second.records() if record.kind == "taken") > taken
    sync.reads_alike(first, second, reviews=[name])


def test_a_review_opened_on_another_instance_shows_here_after_a_turn(pair, note):
    first, second, remote = pair
    first.serve()
    server = second.serve()
    sync.at_rest(second, remote)
    assert server.reviews()["reviews"] == []

    name = opened(first, note)
    sync.at_rest(first, remote)
    sync.at_rest(second, remote)

    view = server.review(name)
    assert [entry["name"] for entry in server.reviews()["reviews"]] == [name]
    assert (view["status"], view["recorded"]["head"], view["head"]) == ("needs-input", g.head(first.repo.worktree), g.head(second.repo.worktree))
    assert view["description"] == g.DESCRIPTION
    sync.reads_alike(first, second, reviews=[name])


def test_a_remote_ref_rewritten_by_hand_is_said_and_not_taken_in(pair, note):
    _first, second, remote = pair
    second.serve()
    sync.at_rest(second, remote)
    kept = (second.tip(MAIN), second.tip(lf.copy_of(MAIN)))
    rewritten = g.lone_commit(remote, "Main written over by hand", {"format": "1\n"})
    g.git(remote, "update-ref", MAIN, rewritten)

    sync.until(lambda: second.tip(lf.incoming_of(MAIN)) == rewritten, what="the fetch of the rewritten main")
    sync.until(lambda: MAIN in problems_of(second), what="the problem in the remote's view")
    time.sleep(2)

    assert (second.tip(MAIN), second.tip(lf.copy_of(MAIN))) == kept
    assert MAIN in second.run("state", "problems").out
    second.ok("issue", "comment", ISSUE, note("Comments still go."))
    sync.at_rest(second, remote, refs=[ISSUE_REF])
    assert (second.tip(MAIN), rf.refs_of(remote)[MAIN]) == (kept[0], rewritten)


# ==== the push and how it ends, rule 388


def test_a_push_refused_because_the_remote_moved_fetches_and_replays(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve(sync.NO_FETCH_BY_PACE)
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    first.ok("review", "reply", "conversation", note("Written first, on the first machine."))
    sync.at_rest(first, remote)
    moved = rf.refs_of(remote)[ref]

    written = time.time()
    second.ok("review", "note", "add", note("Written second, on the second machine."))
    noted = ids(second, "note")[-1]
    sync.at_rest(second, remote)
    sync.at_rest(first, remote)

    calls = [(call.sub, call.ok) for call in second.net.network() if call.start >= written]
    assert calls[:3] == [("push", False), ("fetch", True), ("push", True)]
    assert actions_at(remote, ref)[-1] == noted
    assert g.commit_info(remote, commit_of_action(remote, ref, noted)).parents == [moved]
    sync.reads_alike(first, second, reviews=[name])


def test_a_push_refused_by_the_remotes_rule_is_said_and_not_tried_again(pair):
    first, _second, remote = pair
    server = first.serve()
    sync.at_rest(first, remote)
    rf.declining(remote)

    first.ok("issue", "set", ISSUE, "state", "in progress")
    told = rf.until_view(server, lambda found: rf.failed(found) and found["last"]["refused"] != [], SETTLE, "the refusal")
    pushes, fetches = len(first.net.pushes()), len(first.net.fetches())
    time.sleep(4)

    assert told["last"]["refused"] == [[MAIN, "[remote rejected] (pre-receive hook declined)"]]
    assert len(first.net.pushes()) == pushes
    assert len(first.net.fetches()) > fetches
    assert first.view()["waiting"] == 1
    rf.accepting(remote)
    first.ok("issue", "set", ISSUE, "state", "paused")
    sync.at_rest(first, remote)
    assert first.view()["waiting"] == 0


def test_a_push_that_takes_main_and_refuses_the_review_makes_only_the_review_again(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve(sync.NO_FETCH_BY_PACE)
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    second.served().stop()
    second.ok("issue", "set", ISSUE, "state", "in progress")
    second.ok("review", "note", "add", note("Noted on the second machine."))
    changed, noted = second.tip(MAIN), ids(second, "note")[-1]
    pushes = len(second.net.pushes())
    second.net.hold("push")
    second.serve(sync.NO_FETCH_BY_PACE)
    sync.until(lambda: len(second.net.pushes()) > pushes, what="the push of the second server, held")

    first.ok("review", "reply", "conversation", note("Written while the second machine's push waits."))
    sync.at_rest(first, remote, refs=[ref])
    replied = rf.refs_of(remote)[ref]
    second.net.release("push")
    sync.at_rest(second, remote)

    assert [sorted(push.refs()) for push in second.net.pushes()[pushes:]] == [sorted([MAIN, ref]), [ref]]
    assert (second.tip(MAIN), rf.refs_of(remote)[MAIN]) == (changed, changed)
    assert actions_at(remote, ref)[-1] == noted
    assert g.commit_info(remote, commit_of_action(remote, ref, noted)).parents == [replied]
    sync.both_at_rest(first, second, remote)
    sync.reads_alike(first, second, reviews=[name])


def test_an_accepted_push_whose_records_were_lost_is_passed_over_on_replay(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.both_at_rest(first, second, remote)
    second.served().stop()
    second.ok("review", "note", "add", note("Pushed, but the push was never recorded."))
    pushed = second.tip(ref)
    second.ok("review", "note", "add", note("Not pushed yet."))
    taken, waiting = ids(second, "note")[-2:]
    # The push the remote took, made as the sync would make it, whose acceptance a stop kept out of the log.
    g.git(second.store, "push", "-q", str(remote), f"{pushed}:{ref}")
    sync.at_rest(first, remote)
    first.ok("review", "reply", "conversation", note("Written on the first machine over the note it took in."))
    sync.at_rest(first, remote)

    second.serve()
    sync.both_at_rest(first, second, remote)

    found = actions_at(remote, ref)
    assert (found.count(taken), found.count(waiting)) == (1, 1)
    assert found.index(taken) < len(found) - 2 and found[-1] == waiting
    assert commit_of_action(remote, ref, taken) == pushed
    sync.reads_alike(first, second, reviews=[name])


def test_pending_entries_go_in_one_push(pair, note):
    first, second, remote = pair
    first.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.at_rest(first, remote)
    second.serve()
    sync.at_rest(second, remote)
    second.offline()

    second.ok("issue", "set", ISSUE, "state", "in progress")
    second.ok("issue", "comment", ISSUE, note("Said while offline."))
    second.ok("review", "note", "add", note("Noted while offline."))
    time.sleep(1)
    sync.quiet(second.net, 0.5)
    pushes = len(second.net.pushes())
    second.online()
    sync.at_rest(second, remote)

    went = second.net.pushes()[pushes:]
    assert [(sorted(push.refs()), push.ok) for push in went] == [(sorted([MAIN, ISSUE_REF, ref]), True)]
    sync.at_rest(first, remote)
    sync.reads_alike(first, second, reviews=[name], comments=[("issues", ISSUE)])


# ==== the replay, rule 389


def test_a_replay_judges_every_pending_entry_in_the_logs_order_on_what_the_remote_holds(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve()

    name, thread, resolve, replies = resolve_held(first, second, remote, note)

    ref = g.review_ref(name)
    assert [(item["id"], item["kind"], item["reasons"]) for item in second.held()] == [(resolve, "resolve", [lc.came_in(thread)])]
    found = actions_at(remote, ref)
    assert found[-2:] == replies and resolve not in found
    read = sync.review_read(second, name)
    assert thread_of(read, thread)["state"] == "open"
    assert messages(read, thread) == ["Is the guide's title right?", "The title changes once more.", "It reads well here."]
    assert messages(read, "conversation") == ["Read it all."]
    sync.reads_alike(first, second, reviews=[name])


def test_an_entry_held_back_is_not_judged_again_until_it_is_tried_again(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve()
    name, thread, resolve, _ = resolve_held(first, second, remote, note)
    once, held_at = judged(second, resolve), second.held()[0]["heldAt"]

    second.offline()
    second.served().act_ok(name, "direct", "reply", thread="conversation", body="One more look.")
    first.ok("review", "reply", "conversation", note("Another word from the first machine."))
    sync.at_rest(first, remote)
    second.online()
    sync.both_at_rest(first, second, remote)
    replayed = sum(1 for record in second.records() if record.kind == "replayed")
    after_a_replay = judged(second, resolve), second.held()[0]["heldAt"]
    tried = second.served().post(f"/api/held/{resolve}")

    assert (tried.status, lc.came_in(thread) in tried.json["error"]) == (409, True), tried.body
    assert once == 1
    assert replayed >= 2
    assert after_a_replay == (1, held_at)
    assert [record.kind for record in second.records() if record.payload.get("id") == resolve][-2:] == ["retried", "held"]
    assert judged(second, resolve) == 2
    assert [item["id"] for item in second.held()] == [resolve]
    assert thread_of(sync.review_read(second, name), thread)["state"] == "open"


def test_a_replay_moves_every_ref_at_once(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.both_at_rest(first, second, remote)
    second.offline()
    second.ok("issue", "set", ISSUE, "state", "in progress")
    second.ok("review", "note", "add", note("Noted while offline."))
    first.ok("project", "set", PROJECT, "title", "A remote for the state, kept by every instance")
    first.ok("review", "reply", "conversation", note("Answered meanwhile."))
    sync.at_rest(first, remote)
    before, began = len(second.records()), time.time()

    second.online()
    sync.both_at_rest(first, second, remote)

    replays = [record.payload for record in second.records()[before:] if record.kind == "replayed"]
    assert len(replays) == 1
    assert {MAIN, ref} <= set(replays[0]["copies"])
    moves = [call.moves() for call in second.net.calls("update-ref") if call.start >= began]
    assert [move for move in moves if {MAIN, ref, lf.copy_of(MAIN), lf.copy_of(ref)} <= set(move)] != []
    assert [move for move in moves if (MAIN in move) != (ref in move)] == []
    sync.reads_alike(first, second, reviews=[name])


def test_a_resolve_that_turns_out_to_change_nothing_keeps_its_version(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    thread = first.served().new_thread(name, path="doc.md", side="new", lines=None, commit=g.head(first.repo.worktree), body="Is the guide's title right?")
    sync.both_at_rest(first, second, remote)
    second.offline()
    second.served().act_ok(name, "direct", "resolve", thread=thread)
    version = ids(second, "resolve")[-1]
    first.ok("review", "resolve", thread)
    sync.at_rest(first, remote)

    second.online()
    sync.both_at_rest(first, second, remote)

    kept = commit_of_action(remote, ref, version)
    assert g.git(remote, "rev-parse", f"{kept}^{{tree}}") == g.git(remote, "rev-parse", f"{kept}~1^{{tree}}")
    assert second.held() == []
    waited = second.run("review", "wait", "-r", name, "-s", version, "-t", "1", cwd=second.repo.root)
    assert (waited.status, waited.err) == (1, f"no news on review {name} since {version}\n")
    assert thread_of(sync.review_read(second, name), thread)["state"] == "resolved"
    sync.reads_alike(first, second, reviews=[name])


def test_a_replay_leaves_alone_a_ref_with_a_commit_no_entry_made(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.both_at_rest(first, second, remote)
    second.offline()
    second.ok("review", "note", "add", note("Noted before a hand changed the ref."))
    by_hand = g.rewrite_files(second.store, name, {})
    copy = second.tip(lf.copy_of(ref))
    first.ok("review", "reply", "conversation", note("Answered meanwhile."))
    sync.at_rest(first, remote)

    second.online()
    sync.until(lambda: second.tip(lf.incoming_of(ref)) == rf.refs_of(remote)[ref], what="the fetch of the reply")
    sync.until(lambda: ref in problems_of(second), what="the problem in the remote's view")
    time.sleep(2)

    assert (second.tip(ref), second.tip(lf.copy_of(ref))) == (by_hand, copy)
    assert second.view()["waiting"] == 1
    assert "holds a commit that no entry of the log of actions made" in second.run("state", "problems").out
    assert rf.refs_of(remote)[ref] == first.tip(ref)


# ==== the retry limit, rule 397


def test_a_remote_that_keeps_moving_ends_the_turn_and_the_next_one_goes_on(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve(Pace(soon=600, fetch_shown=600, fetch_idle=600, attempts=3))
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    second.net.before("push", sync.moving(remote, ref))
    pushes = len(second.net.pushes())

    second.ok("review", "note", "add", note("Pushed into a remote that keeps moving."))
    noted = ids(second, "note")[-1]
    sync.until(lambda: len(second.net.pushes()) >= pushes + 2, what="two pushes refused in one turn")
    sync.quiet(second.net, 2)
    burst = second.net.pushes()[pushes:]
    time.sleep(2)

    assert 2 <= len(burst) <= 1 + 3
    assert [push.ok for push in burst] == [False] * len(burst)
    assert len(second.net.pushes()) == pushes + len(burst)
    assert second.view()["waiting"] == 1
    second.net.before("push", None)
    sync.turned(second, remote)
    assert actions_at(remote, ref).count(noted) == 1
    assert second.view()["waiting"] == 0


# ==== the turn of the sync, rule 398


def test_a_turn_fetches_takes_in_replays_and_pushes(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve(sync.ASKED)
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    second.offline()
    second.ok("review", "note", "add", note("Noted while offline."))
    noted = ids(second, "note")[-1]
    time.sleep(1)
    sync.quiet(second.net, 0.5)
    first.ok("issue", "set", ISSUE, "state", "in progress")
    first.ok("review", "reply", "conversation", note("Answered meanwhile."))
    sync.at_rest(first, remote)
    second.online()
    before, began = len(second.records()), time.time()

    sync.turned(second, remote)

    assert [call.sub for call in second.net.network() if call.start >= began] == ["fetch", "push"]
    kinds = [record.kind for record in second.records()[before:]]
    payloads = [json.dumps(record.payload) for record in second.records()[before:]]
    took = next(n for n, kind in enumerate(kinds) if kind == "taken" and first.tip(MAIN) in payloads[n])
    replayed = next(n for n, kind in enumerate(kinds) if kind == "replayed" and ref in payloads[n])
    accepted = next(n for n, kind in enumerate(kinds) if kind == "accepted" and ref in payloads[n])
    assert took < accepted and replayed < accepted
    assert second.tip(MAIN) == first.tip(MAIN)
    assert actions_at(remote, ref)[-1] == noted


def test_the_fetch_runs_at_its_pace_and_on_try_again(pair):
    first, second, remote = pair
    first.serve()
    server = second.serve(Pace(soon=1, fetch_shown=600, fetch_idle=600))
    sync.until(lambda: len(second.net.fetches()) >= 1, what="the fetch at the start")
    time.sleep(3)
    at_the_start = len(second.net.fetches())

    server.post("/api/remote/push", {}).expect_ok()
    sync.until(lambda: len(second.net.fetches()) >= 2, timeout=SLACK, what="the fetch of Try again")
    first.ok("issue", "set", ISSUE, "state", "in progress")
    sync.at_rest(first, remote)
    second.ok("project", "set", PROJECT, "state", "closed")
    sync.until(lambda: len(second.net.fetches()) >= 3, timeout=SLACK, what="the fetch after the push the remote refused")
    sync.at_rest(second, remote)

    assert at_the_start == 1
    assert len(second.net.fetches()) == 3
    assert [push.ok for push in second.net.pushes()][-2:] == [False, True]
    sync.at_rest(first, remote)
    sync.reads_alike(first, second)


def test_the_remote_view_says_what_is_pending_and_held(pair, note):
    first, second, remote = pair
    first.serve()
    server = second.serve()
    sync.both_at_rest(first, second, remote)
    # Two instances that hold the same from the start are at rest before the first turn of a server fetched or pushed.
    view = rf.until_view(server, lambda found: found["fetched"] is not None and found["last"] is not None, SETTLE, "the first turn of the server")
    digest = rf.watched(server)

    assert {"url", "last", "pending", "fetched", "waiting", "held", "log"} <= set(view)
    assert set(view["fetched"]) == {"at", "ok", "error", "seconds"}
    assert (view["fetched"]["ok"], view["fetched"]["error"]) == (True, None)
    assert rf.TIME.fullmatch(view["fetched"]["at"])
    assert view["fetched"]["seconds"] >= 0 and view["last"]["seconds"] >= 0
    assert (view["waiting"], view["held"], view["log"]) == (0, 0, {"entries": 0, "bytes": log_size(second)})

    second.offline()
    second.ok("issue", "set", ISSUE, "state", "in progress")
    offline = rf.until_view(server, lambda found: found["waiting"] == 1 and found["fetched"] is not None and not found["fetched"]["ok"], SETTLE, "the view of an instance cut off")
    assert NO_REPOSITORY in offline["fetched"]["error"]
    assert offline["log"] == {"entries": 1, "bytes": log_size(second)}
    assert rf.watched(server) != digest
    second.online()
    sync.at_rest(second, remote)
    sync.at_rest(first, remote)

    resolve_held(first, second, remote, note)
    held = second.view()
    assert (held["waiting"], held["held"], held["log"]) == (0, 1, {"entries": 1, "bytes": log_size(second)})


# ==== the pace of the fetch, rule 430


def test_the_fetch_runs_every_ten_seconds_while_a_page_is_shown_and_every_two_minutes_else(pair):
    remote_module = sf.coduck_module("remote")
    assert (remote_module.FETCH_SHOWN, remote_module.FETCH_IDLE, remote_module.SHOWN) == (10, 120, 60)
    _first, second, _remote = pair
    server = second.serve(Pace(soon=1, fetch_shown=1, fetch_idle=4, shown=2))

    def starts(begin: float, end: float) -> list[float]:
        return [call.start for call in second.net.fetches() if begin <= call.start < end]

    sync.until(lambda: len(second.net.fetches()) >= 1, what="the fetch at the start")
    idle = time.time()
    time.sleep(9)
    shown = time.time()
    while time.time() < shown + 6:
        server.get("/api/state/watch").expect_ok()
        time.sleep(0.3)
    again = time.time() + 3
    time.sleep(12)

    for begin, end in ((idle, shown), (again, again + 9)):
        found = starts(begin, end)
        assert 1 <= len(found) <= 3, found
        assert [later - earlier for earlier, later in itertools.pairwise(found) if later - earlier < 3.5] == []
    found = starts(shown + 1, shown + 6)
    assert len(found) >= 3, found
    assert [later - earlier for earlier, later in itertools.pairwise(found) if later - earlier > 2.5] == []


def test_a_write_of_a_command_is_pushed_within_a_look_of_the_signal(pair):
    first, _second, remote = pair
    first.serve(sync.ASKED)
    sync.at_rest(first, remote)
    pushes = len(first.net.pushes())

    first.ok("issue", "set", ISSUE, "state", "in progress")
    written = time.time()
    sync.until(lambda: len(first.net.pushes()) > pushes, timeout=SLACK, what="the push of the command's write")

    assert first.net.pushes()[pushes].start - written <= sf.coduck_module("remote").LOOK + 2
    sync.at_rest(first, remote)


# ==== the heads the server records, rule 354


def test_the_server_records_a_head_that_moved_ahead_within_a_turn(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    start = g.merge_base(first.repo.root, "main", g.BRANCH)

    later = g.commit_files(first.repo.worktree, FIFTH, "Add a fifth note")
    sync.until(lambda: g.read_review(first.store, name).review["head"] == later, timeout=1 + SLACK, what="the head recorded by the server's turn")
    sync.both_at_rest(first, second, remote)

    head = g.commit_info(first.store, first.tip(ref))
    assert (g.read_review(first.store, name).review["head"], g.read_review(first.store, name).review["mergeBase"]) == (later, start)
    assert head.message.split("\n", 1)[0] == "head by coduck"
    assert [line for line in g.trailers(first.store, head.sha) if line.startswith(("Role: ", "Through: "))] == []
    assert sync.review_read(second, name)["recorded"] == {"head": later, "mergeBase": start}
    sync.reads_alike(first, second, reviews=[name])


def test_the_servers_turn_records_neither_a_rebased_branch_nor_one_behind(pair, note):
    first, _second, remote = pair
    first.serve()
    name = opened(first, note)
    ref = g.review_ref(name)
    first_head = g.head(first.repo.worktree)
    sync.at_rest(first, remote)
    kept = first.tip(ref)

    g.commit_on_main(first.repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    g.rebase(first.repo.worktree)
    time.sleep(3)
    rebased = first.tip(ref), g.read_review(first.store, name).review["head"]
    g.git(first.repo.worktree, "reset", "-q", sync.LONG + "hard", f"{first_head}~1")
    time.sleep(3)

    assert rebased == (kept, first_head)
    assert (first.tip(ref), g.read_review(first.store, name).review["head"]) == (kept, first_head)


# ==== an approval and a done on two instances, rules 373 to 375


class Combination(NamedTuple):
    """An approval or a done made on the second instance, the reviewer's, in one of the sixteen combinations of its
    branch relation and its state relation, the row of tests/landingcases.py it stands for named by its words, and
    what the first instance, the author's, wrote and pushed meanwhile for a state B or D: a reply, a note, another
    head, a description, a base, a mark needs input or a done."""

    case: str
    came: str | None = None


APPROVALS = [
    Combination("1 A: lands on the review it was made on"),
    Combination("1 B: the remote changed the description, it is held", "describe"),
    Combination("1 C: lands after a note still pending"),
    Combination("1 D: a note pending and a reply from the remote, it lands", "reply"),
    Combination("2 A: refused"),
    Combination("2 B: refused", "reply"),
    Combination("2 C: refused"),
    Combination("2 D: refused", "reply"),
    Combination("3 A: lands on the review it was made on"),
    Combination("3 B: the remote recorded a done, it is held", "done"),
    Combination("3 C: lands after a note still pending"),
    Combination("3 D: the remote brought a mark needs input, it is held", "needs input"),
    Combination("4 A: refused"),
    Combination("4 B: refused", "reply"),
    Combination("4 C: refused"),
    Combination("4 D: refused", "reply"),
]
DONES = [
    Combination("1 A: lands"),
    Combination("1 B: the remote recorded another head, it lands", "head"),
    Combination("1 C: lands after a note still pending"),
    Combination("1 D: the remote recorded a done, one done", "done"),
    Combination("2 A: refused"),
    Combination("2 B: refused", "reply"),
    Combination("2 C: refused"),
    Combination("2 D: refused", "reply"),
    Combination("3 A: lands"),
    Combination("3 B: the remote recorded a done, one done", "done"),
    Combination("3 C: lands after a note still pending"),
    Combination("3 D: the remote changed the base, it lands", "base"),
    Combination("4 A: refused"),
    Combination("4 B: refused", "reply"),
    Combination("4 C: refused"),
    Combination("4 D: refused", "reply"),
]
OTHER_DESCRIPTION = g.DESCRIPTION.replace("the notes", "the notes, once more", 1)
# Each table holds each of the sixteen combinations once.
assert [sorted(row.case[:3] for row in table) for table in (APPROVALS, DONES)] == [sorted(f"{branch} {state}" for branch in (1, 2, 3, 4) for state in "ABCD")] * 2


def case_of(table: list[lc.Combination], words: str) -> lc.Combination:
    found = [case for case in table if case.name == words]
    assert len(found) == 1, f"tests/landingcases.py holds {len(found)} rows named {words!r}"
    return found[0]


def related(repo: g.Repo, relation: int) -> None:
    """Sets the clone's record of the remote branch, origin/BRANCH, so that the clone's branch relation is the one
    given, rule 367, the branch itself staying where it is: 1 at the branch's head; 2 at a commit on that head, as one
    pushed from another clone; 3 at the commit before the head; 4 at a commit beside the head on that one."""
    head = g.head(repo.worktree)
    before = g.commit_of(repo.root, f"{head}~1")
    target = {1: head, 3: before}.get(relation)
    if target is None:
        on = head if relation == 2 else before
        tree = g.git(repo.root, "rev-parse", f"{on}^{{tree}}").strip()
        target = g.git(repo.root, "commit-tree", tree, "-p", on, "-m", "Pushed to the branch from another clone").strip()
    g.fetched(repo.root, f"origin/{repo.branch}", target)


def came(first: Instance, what: str, note) -> None:
    """What the first instance writes on the review for a state B or D, which its server pushes."""
    if what == "reply":
        first.ok("review", "reply", "conversation", note("Answered on the first machine."))
    elif what == "note":
        first.ok("review", "note", "add", note("Noted on the first machine."))
    elif what == "head":
        g.commit_files(first.repo.worktree, FIFTH, "Add a fifth note")
        first.ok("review", "reply", "conversation", note("A fifth note is in."))
    elif what == "describe":
        first.ok("review", "text", note(OTHER_DESCRIPTION))
    elif what == "base":
        g.create_branch(first.repo.root, "release", "main")
        first.ok("review", "set", "base", "release")
    elif what == "needs input":
        first.ok("review", "reply", "-i", "conversation", note("Which way should the guide go?"))
    elif what == "done":
        first.ok("review", "done")
    else:
        raise ValueError(what)


def combination(first: Instance, second: Instance, remote: Path, note, kind: str, case: lc.Combination, what: str | None) -> str:
    """Rules 373 to 375 end to end: the author opens the review on the first instance, its branch tracking the
    branch of the same name on origin; the reviewer's clone on the second instance stands in the branch relation of
    the case; for a state B or D the second is cut off from the remote while the first writes what came, and for a
    state C or D it notes something while cut off; then the reviewer approves or marks the review done there, the
    second comes back, and both instances meet. A request the case refuses is refused with its words and logs
    nothing; one it makes lands, is held back with the reason of its row or, a second done, writes nothing; and both
    instances read the review alike. Answers the review's name."""
    sync.tracking(first.repo)
    first.serve()
    server = second.serve()
    name = opened(first, note)
    sync.both_at_rest(first, second, remote)
    related(second.repo, case.branch)
    cut = case.state in "BCD"
    if cut:
        second.offline()
    if case.state in "CD":
        second.ok("review", "note", "add", note(lc.PENDING_NOTE[lc.NOTE]))
    if case.state in "BD":
        assert what is not None, case.name
        came(first, what, note)
        sync.at_rest(first, remote)
    entries = len(second.entries())

    answer = server.post_all(name, "approve") if kind == "approve" else server.done(name)
    made = second.entries()[entries:]
    if cut:
        second.online()
    sync.both_at_rest(first, second, remote)

    read = sync.review_read(second, name)
    state, status = read["review"]["state"], read["status"]
    if case.refusal is not None:
        assert (answer.status, answer.json) == (409, {"error": case.refusal})
        assert made == []
        assert second.held() == []
        assert (state, status == "approved") == ("done" if what == "done" else "open", False)
    else:
        assert answer.ok, answer.body
        assert [entry["kind"] for entry in made] == ["post" if kind == "approve" else "done"]
        if case.verdict == lc.LANDS:
            assert second.held() == []
            assert (state, status) == (("open", "approved") if kind == "approve" else ("done", status))
        elif case.verdict == lc.HELD:
            reason = case.reason.replace(lc.NAME, name) if isinstance(case.reason, str) else case.reason
            assert [(item["id"], item["kind"], item["reasons"]) for item in second.held()] == [(made[0]["id"], made[0]["kind"], [reason])]
            assert status != "approved" and state == ("done" if what == "done" else "open")
        else:
            assert second.held() == []
            # A done that changes nothing on the replay still makes its commit, with the tree of the one before.
            history = g.history(remote, g.review_ref(name))
            dones = [sha for sha, parent in itertools.pairwise(history) if g.commit_info(remote, sha).message.startswith("done ") and g.tree_files(remote, sha) != g.tree_files(remote, parent)]
            assert (state, len(dones)) == ("done", 1)
            assert commit_of_action(remote, g.review_ref(name), made[0]["id"]) not in dones
    sync.reads_alike(first, second, reviews=[name])
    return name


@pytest.mark.parametrize("row", APPROVALS, ids=[row.case for row in APPROVALS])
def test_an_approval_in_each_of_the_sixteen_combinations_on_two_instances(row, pair, note):
    first, second, remote = pair
    combination(first, second, remote, note, "approve", case_of(lc.APPROVALS, row.case), row.came)


@pytest.mark.parametrize("row", DONES, ids=[row.case for row in DONES])
def test_a_done_in_each_of_the_sixteen_combinations_on_two_instances(row, pair, note):
    first, second, remote = pair
    combination(first, second, remote, note, "done", case_of(lc.DONES, row.case), row.came)


def test_an_approval_made_offline_lands_when_nothing_came_in(pair, note):
    first, second, remote = pair
    sync.tracking(first.repo)
    first.serve()
    server = second.serve()
    name = opened(first, note)
    sync.both_at_rest(first, second, remote)
    related(second.repo, 1)
    second.offline()

    server.post_all(name, "approve").expect_ok()
    time.sleep(1)
    second.online()
    sync.both_at_rest(first, second, remote)

    assert second.held() == []
    assert [sync.review_read(instance, name)["status"] for instance in (first, second)] == ["approved", "approved"]
    sync.reads_alike(first, second, reviews=[name])


def test_an_approval_made_offline_is_held_back_when_a_new_head_came_in(pair, note):
    first, second, remote = pair
    case = case_of(lc.APPROVALS, "1 B: the remote recorded another head, it is held")
    name = combination(first, second, remote, note, "approve", case, "head")
    read = sync.review_read(second, name)
    assert (read["status"], read["recorded"]["head"]) == ("needs-input", g.head(first.repo.worktree))


def test_an_approval_is_refused_while_the_remote_branch_is_ahead_of_the_clones(pair, note):
    first, second, remote = pair
    sync.tracking(first.repo)
    first.serve()
    server = second.serve()
    name = opened(first, note)
    sync.both_at_rest(first, second, remote)
    related(second.repo, 2)
    entries = len(second.entries())

    shown = server.review(name)
    answer = server.post_all(name, "approve")

    assert (shown["branch"]["relation"], shown["refusals"]["approve"]) == ("behind", lc.BEHIND_WORDS)
    assert (answer.status, answer.json) == (409, {"error": lc.BEHIND_WORDS})
    assert second.entries()[entries:] == []
    sync.both_at_rest(first, second, remote)
    assert [sync.review_read(instance, name)["status"] for instance in (first, second)] == ["needs-input", "needs-input"]


def test_an_approval_stays_when_the_remote_brought_only_a_note(pair, note):
    first, second, remote = pair
    name = combination(first, second, remote, note, "approve", case_of(lc.APPROVALS, "1 B: the remote brought a note alone, it lands"), "note")
    assert [sync.review_read(instance, name)["status"] for instance in (first, second)] == ["approved", "approved"]
    assert [note_item["text"] for note_item in sync.review_read(second, name)["notes"]] == ["Noted on the first machine."]


# ==== what wakes wait and the page, rule 396


def test_wait_wakes_on_a_reply_another_instance_made(pair, note):
    first, second, remote = pair
    first.serve()
    second.serve()
    name = opened(first, note)
    sync.both_at_rest(first, second, remote)
    version = sync.review_read(second, name)["version"]
    waiting = second.coduck.spawn(second.repo.worktree, "review", "wait", "-s", version, "-t", "60", env=second.env)

    began = time.monotonic()
    first.served().act_ok(name, "direct", "reply", thread="conversation", body="Answered on the other machine.")
    woke = second.coduck.finish(waiting, timeout=SETTLE + 5)

    assert woke.status == 0, woke.err
    assert "Answered on the other machine." in woke.out
    assert time.monotonic() - began <= SETTLE


def test_the_page_shows_a_reply_another_instance_made_within_a_turn(pair, note, tab):
    first, second, remote = pair
    first.serve()
    server = second.serve()
    name = opened(first, note)
    sync.both_at_rest(first, second, remote)
    tab.goto(rp.address(server, name))
    expect(rp.conversation(tab)).to_be_visible()

    first.ok("review", "reply", "conversation", note("Answered on the other machine."))

    expect(rp.conversation(tab)).to_contain_text("Answered on the other machine.", timeout=SETTLE * 1000)
