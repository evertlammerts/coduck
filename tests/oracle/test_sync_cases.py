"""Rules 376, 377, 354, 356, 382, 422, 367 and 373 with two instances of one user on one state repository, each with a state
folder, a clone and a server of its own, on one remote that is a bare repository in the test's folder: one case for
each landing rule, the second instance cut off from the remote while the first writes (rule 376); the other cases of
two instances that meet, an open of one review on both, a rebase of commits never pushed, a thread on a commit one
machine lacks and issues made on both (rule 377); a head recorded on two machines and a change of base over a head
recorded meanwhile (rules 354 and 356); a Post all and a replay at once (rule 382); and the signal that taking in and
a replay write (rule 422); and the branch relation of a machine without the branch or whose remote lacks it, with the
approval, the done and the ready signal it then allows (rules 367 and 373). Each case ends on the promise of the sync: every write landed once or is held back with
words its writer can act on, and the two instances read alike once they exchanged everything."""

from __future__ import annotations

import itertools
import json
import re
import threading
import time
from pathlib import Path

import pytest

import gitfixtures as g
import landingcases as lc
import latencyfixtures as lat
import logfixtures as lf
import readycases as rc
import statefixtures as sf
import synccasefixtures as sc
import syncfixtures as sync
from conftest import CoDuck, Response
from syncfixtures import Instance

QUESTION = "Is the guide's title right?"
FIFTH = {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}
OTHER_FIFTH = {"notes.txt": g.NOTES_ON_BRANCH + "zeta\n"}
EDITED = g.NOTES_ON_BRANCH + "epsilon\nzeta\n"
CONVERSATION = "conversation"


@pytest.fixture
def pair(isolated, repo, coduck, start_server, tmp_path) -> tuple[Instance, Instance, Path]:
    return sync.pair(isolated, repo, coduck, start_server, tmp_path)


def opened(instance: Instance, note, description: str = g.DESCRIPTION) -> str:
    """Opens a review of the branch of the instance's clone by its command, and answers its name."""
    return CoDuck.opened(instance.run("review", "new", note(description)))


def named(words: str, name: str) -> str:
    """The words of a reason of tests/landingcases.py, said of the review given."""
    return words.replace(lc.NAME, name)


def served(pair: tuple[Instance, Instance, Path], note, description: str = g.DESCRIPTION) -> str:
    """Both servers started, the review opened on the first instance and taken in by the second; answers its name."""
    first, second, remote = pair
    first.serve()
    second.serve()
    name = opened(first, note, description)
    sync.both_at_rest(first, second, remote)
    return name


def questioned(first: Instance, name: str) -> str:
    """A thread of the reviewer on the first instance, on doc.md as a whole; answers its id."""
    return first.served().new_thread(name, path="doc.md", side="new", lines=None, commit=g.head(first.repo.worktree), body=QUESTION)


def thread_of(read: dict, thread: str) -> dict:
    return next(found for found in read["threads"] if found["id"] == thread)


def messages(read: dict, thread: str) -> list[str]:
    return [event["body"] for event in thread_of(read, thread)["events"] if event["type"] == "message"]


def reads(instances: tuple[Instance, ...], name: str) -> list[dict]:
    return [sync.review_read(instance, name) for instance in instances]


def edit_states(read: dict) -> dict[str, str]:
    """The pending edits of what show -j reads, each with its state."""
    return {edit["id"]: edit["state"] for edit in read["edits"]}


def stored_edits(instance: Instance, name: str) -> dict[str, str]:
    """Every edit the review's ref holds on the instance, pending or not, each with its state."""
    return {eid: record["state"] for eid, record in g.read_review(instance.store, name).edits.items()}


# ==== one case for each landing rule, rule 376


def test_a_resolve_that_missed_a_message_at_the_remote_is_held_back_and_says_a_message_came_in(pair, note):
    """Rules 370 and 376: a resolve made offline is made over the messages its thread held; a reply that came in
    meanwhile at the remote holds it back with words that say to read it and resolve again, and a resolve made then
    lands."""
    first, second, remote = pair
    name = served(pair, note)
    thread = questioned(first, name)
    sync.both_at_rest(first, second, remote)
    second.offline()
    before = sc.known(second)
    second.served().act_ok(name, "direct", "resolve", thread=thread)
    made = sc.made_since(second, before)
    first.ok("review", "reply", thread, note("The title changes once more."))
    sync.at_rest(first, remote)

    second.online()
    sync.both_at_rest(first, second, remote)
    held = sc.held_of(second)
    after_the_replay = reads((first, second), name)
    second.served().act_ok(name, "direct", "resolve", thread=thread)

    assert [entry["kind"] for entry in made] == ["resolve"]
    assert held == {made[0]["id"]: ("resolve", [lc.came_in(thread)])}
    assert [(thread_of(read, thread)["state"], messages(read, thread)) for read in after_the_replay] == [("open", [QUESTION, "The title changes once more."])] * 2
    sc.promised(first, second, remote, made, {made[0]["id"]: [lc.came_in(thread)]}, reviews=[name])
    assert [thread_of(read, thread)["state"] for read in reads((first, second), name)] == ["resolved", "resolved"]


def test_a_reply_after_a_resolve_lands_the_thread_stays_resolved_and_shows_answered(pair, note):
    """Rules 370 and 376: a reply made offline on a thread that the other instance resolved meanwhile lands after the
    resolve; the thread stays resolved, and show -u of the one who resolved it lists it as answered on both
    instances."""
    first, second, remote = pair
    name = served(pair, note)
    thread = questioned(first, name)
    sync.both_at_rest(first, second, remote)
    second.offline()
    before = sc.known(second)
    second.served().act_ok(name, "direct", "reply", thread=thread, body="It reads well here.")
    made = sc.made_since(second, before)
    first.ok("review", "resolve", thread)
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {}, reviews=[name])

    found = reads((first, second), name)
    assert [(thread_of(read, thread)["state"], messages(read, thread)) for read in found] == [("resolved", [QUESTION, "It reads well here."])] * 2
    for instance in (first, second):
        waiting = json.loads(instance.ok("review", "show", "-r", name, "-u", "-j", cwd=instance.repo.root).out)["threads"]
        assert [(found_thread["id"], found_thread.get("answered")) for found_thread in waiting] == [(thread, True)], instance.name


def test_a_description_changed_on_both_sides_in_other_lines_lands_merged(pair, note):
    """Rules 371 and 376: a describe made offline over the text it started from meets a description the other
    instance changed in other lines; the replay merges the two by lines and the merged text lands."""
    first, second, remote = pair
    name = served(pair, note, lc.DESCRIPTION)
    second.offline()
    before = sc.known(second)
    second.served().act_ok(name, "direct", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION)
    made = sc.made_since(second, before)
    first.ok("review", "text", note(lc.OTHER_DESCRIPTION))
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {}, reviews=[name])

    assert [read["description"] for read in reads((first, second), name)] == [lc.MERGED_DESCRIPTION] * 2


def test_a_description_changed_on_two_instances_in_the_same_lines_is_held_with_gits_markers(pair, note):
    """Rules 371, 376 and 390: a describe made offline meets a description the other instance changed in the same
    lines; it is held back with git's merged text between its markers, this instance's side and the remote's, and the
    description stays the one the remote holds."""
    first, second, remote = pair
    name = served(pair, note, lc.DESCRIPTION)
    second.offline()
    before = sc.known(second)
    second.served().act_ok(name, "direct", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION)
    made = sc.made_since(second, before)
    first.ok("review", "text", note(lc.RIVAL_DESCRIPTION))
    sync.at_rest(first, remote)
    reason = f"{lc.BOTH_SIDES}\n{lc.CONFLICT}"

    second.online()
    sc.promised(first, second, remote, made, {made[0]["id"]: [reason]}, reviews=[name])

    (held,) = second.held()
    assert (held["kind"], held["shows"].get("text"), held["shows"].get("conflict")) == ("describe", lc.NEW_DESCRIPTION, lc.CONFLICT)
    assert [read["description"] for read in reads((first, second), name)] == [lc.RIVAL_DESCRIPTION] * 2


def test_after_a_done_at_the_remote_local_messages_land(pair, note):
    """Rules 370 and 376: the messages made offline on a review that the other instance marked done meanwhile land,
    replies of either side, one with the mark needs input among them, and the review reads done, which no mark
    changes."""
    first, second, remote = pair
    name = served(pair, note)
    thread = questioned(first, name)
    sync.both_at_rest(first, second, remote)
    second.offline()
    before = sc.known(second)
    server = second.served()
    server.act_ok(name, "direct", "reply", thread=CONVERSATION, body="Read it all.")
    server.act_ok(name, "direct", "reply", thread=thread, body="It reads well here.")
    server.act_ok(name, "direct", "reply", thread=CONVERSATION, body="Which way should the guide go?", needsInput=True)
    second.ok("review", "reply", "-r", name, CONVERSATION, note("Answered from the second machine."))
    made = sc.made_since(second, before)
    first.ok("review", "done")
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {}, reviews=[name])

    assert [entry["kind"] for entry in made] == ["reply"] * 4
    for read in reads((first, second), name):
        assert read["review"]["state"] == "done"
        assert messages(read, CONVERSATION) == ["Read it all.", "Which way should the guide go?", "Answered from the second machine."]
        assert messages(read, thread) == [QUESTION, "It reads well here."]


def test_after_a_done_at_the_remote_a_local_edit_thread_description_and_approval_are_held_back(pair, note):
    """Rules 370, 375 and 376: an approval, an edit, a new thread and a describe made offline on a review that the
    other instance marked done meanwhile are each held back with the words that a done review takes none of them, and
    the review stays as the done left it."""
    first, second, remote = pair
    name = served(pair, note)
    second.offline()
    before = sc.known(second)
    server = second.served()
    head = g.head(second.repo.worktree)
    server.post_all(name, "approve").expect_ok()
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=EDITED)
    server.new_thread(name, path="doc.md", side="new", lines=None, commit=head, body=QUESTION)
    server.act_ok(name, "direct", "describe", text=g.DESCRIPTION + "\nOne more line.\n", over=g.DESCRIPTION)
    made = sc.made_since(second, before)
    first.ok("review", "done")
    sync.at_rest(first, remote)
    reasons = {"post": lc.NO_POST, "edit": lc.NO_EDIT, "thread": lc.NO_NEW_THREAD, "describe": lc.KEEPS_DESCRIPTION}

    second.online()
    sc.promised(first, second, remote, made, {entry["id"]: [named(reasons[entry["kind"]], name)] for entry in made}, reviews=[name])

    assert [entry["kind"] for entry in made] == ["post", "edit", "thread", "describe"]
    for read in reads((first, second), name):
        assert (read["review"]["state"], read["description"]) == ("done", g.DESCRIPTION)
        assert (read["edits"], [thread["id"] for thread in read["threads"] if thread["id"] != CONVERSATION]) == ([], [])


def test_a_done_on_both_sides_is_one_done(pair, note):
    """Rules 370, 375, 376 and 389: a done made offline meets the done the other instance made meanwhile; it changes
    nothing on the replay, so it is held by nobody and still makes its commit, with the tree of the one before, and
    the review holds one done, the first's."""
    first, second, remote = pair
    name = served(pair, note)
    ref = g.review_ref(name)
    second.offline()
    before = sc.known(second)
    second.served().done(name).expect_ok()
    made = sc.made_since(second, before)
    first.ok("review", "done")
    sync.at_rest(first, remote)
    finished = g.read_review(first.store, name).review["finished"]

    second.online()
    sc.promised(first, second, remote, made, {}, reviews=[name])

    history = g.history(remote, ref)
    dones = [sha for sha, parent in itertools.pairwise(history) if g.commit_info(remote, sha).message.startswith("done ") and g.tree_files(remote, sha) != g.tree_files(remote, parent)]
    (second_done,) = [sha for sha, action in lf.carried(remote, sync.remote_refs(remote)[ref]) if action == made[0]["id"]]
    assert len(dones) == 1 and second_done not in dones
    assert g.tree_files(remote, second_done) == g.tree_files(remote, f"{second_done}~1")
    assert [g.read_review(instance.store, name).review["finished"] for instance in (first, second)] == [finished, finished]
    assert [read["review"]["state"] for read in reads((first, second), name)] == ["done", "done"]


def test_an_edit_that_replaces_an_edit_taken_in_meanwhile_is_held_back(pair, note):
    """Rules 370 and 376: an edit made offline that replaces a pending edit meets that edit taken in by coduck review
    pull on the other instance meanwhile; it is held back with words that say the edit was taken in, and the review
    keeps the edit taken and no other."""
    first, second, remote = pair
    name = served(pair, note)
    replaced = first.served().act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(first.repo.worktree), text=EDITED).json["edit"]
    sync.both_at_rest(first, second, remote)
    second.offline()
    before = sc.known(second)
    second.served().act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(second.repo.worktree), text=EDITED + "eta\n", replaces=[replaced])
    made = sc.made_since(second, before)
    first.ok("review", "pull")
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {made[0]["id"]: [lc.replaced(replaced)]}, reviews=[name])

    assert [stored_edits(instance, name) for instance in (first, second)] == [{replaced: "taken"}] * 2


def test_a_change_of_base_over_a_base_changed_meanwhile_is_held_back(pair, note):
    """Rules 356, 370 and 376: a change of base made offline is made over the recorded span and the base; another base
    set meanwhile on the other instance holds it back with words that say to change the base again."""
    first, second, remote = pair
    name = served(pair, note)
    g.create_branch(first.repo.root, "release", "main")
    g.create_branch(second.repo.root, "stable", "main")
    second.offline()
    before = sc.known(second)
    second.served().post(f"{second.served().at(name)}/base", {"base": "stable"}).expect_ok()
    made = sc.made_since(second, before)
    first.ok("review", "set", "base", "release")
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {made[0]["id"]: [named(lc.BASE_CHANGED, name)]}, reviews=[name])

    assert [read["review"]["base"] for read in reads((first, second), name)] == ["release", "release"]


def test_a_ready_whose_approval_ended_at_the_remote_is_held_back(pair, note):
    """Rules 370, 373 and 376: the ready signal given offline is made over the approval the review read; a mark needs
    input that came in meanwhile ended that approval, so the ready is held back with words that say it needs input
    again, and the review reads needs input on both instances."""
    first, second, remote = pair
    sync.tracking(first.repo)
    name = served(pair, note)
    first.served().post_all(name, "approve").expect_ok()
    sync.both_at_rest(first, second, remote)
    second.offline()
    before = sc.known(second)
    g.pushed(second.repo.worktree)
    second.ok("review", "ready", "-r", name)
    made = sc.made_since(second, before)
    first.served().act_ok(name, "direct", "reply", thread=CONVERSATION, body="Which way should the guide go?", needsInput=True)
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {entry["id"]: [named(lc.APPROVAL_ENDED, name)] for entry in made if entry["kind"] == "ready"}, reviews=[name])

    assert [entry["kind"] for entry in made] == ["ready"]
    assert [read["status"] for read in reads((first, second), name)] == ["needs-input", "needs-input"]


def test_a_note_changed_on_both_sides_holds_the_second_back(pair, note):
    """Rules 370 and 376: a change of a note made offline over the text it held meets a change of that note the other
    instance made meanwhile; it is held back with words that say the note changed, and the note keeps the first
    change."""
    first, second, remote = pair
    name = served(pair, note)
    at = first.served().at(name)
    noted = first.served().post(f"{at}/notes", {"text": "Measured once."}).expect_ok().json["note"]
    sync.both_at_rest(first, second, remote)
    second.offline()
    before = sc.known(second)
    second.served().put(f"{at}/notes/{noted}", {"text": "Measured twice."}).expect_ok()
    made = sc.made_since(second, before)
    first.served().put(f"{at}/notes/{noted}", {"text": "Measured three times."}).expect_ok()
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {made[0]["id"]: [lc.note_changed(noted)]}, reviews=[name])

    assert [[found["text"] for found in read["notes"]] for read in reads((first, second), name)] == [["Measured three times."]] * 2


def test_labels_added_on_both_sides_are_all_there(pair, note):
    """Rules 370 and 376: labels added on both instances all land, a label both added once."""
    first, second, remote = pair
    name = served(pair, note)
    second.offline()
    before = sc.known(second)
    second.served().labels(name, add=["slow", "docs"]).expect_ok()
    made = sc.made_since(second, before)
    first.ok("review", "add", "labels", "slow", "page")
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {}, reviews=[name])

    assert [sorted(read["labels"]) for read in reads((first, second), name)] == [["docs", "page", "slow"]] * 2


# ==== the other cases, rule 377


def test_the_same_review_opened_offline_on_two_instances_meets_in_one_ref(pair, note):
    """Rules 377, 389 and 395: the review of one branch opened on two instances while both are cut off makes one ref
    on each with no commit in common; at the second's replay its open is held back, since the review exists, and the
    messages, the thread and the note it made after the open land on the review that exists."""
    first, second, remote = pair
    first.serve()
    second.serve()
    sync.both_at_rest(first, second, remote)
    first.offline()
    second.offline()
    name = opened(first, note)
    ref = g.review_ref(name)
    first.ok("review", "reply", CONVERSATION, note("Said on the first machine."))
    before = sc.known(second)
    theirs = opened(second, note)
    second.ok("review", "reply", CONVERSATION, note("Said on the second machine."))
    thread = second.served().new_thread(name, path="doc.md", side="new", lines=None, commit=g.head(second.repo.worktree), body=QUESTION)
    second.ok("review", "note", "add", note("Noted on the second machine."))
    made = sc.made_since(second, before)
    apart = set(g.history(first.store, ref)) & set(g.history(second.store, ref))

    first.online()
    sync.at_rest(first, remote)
    second.online()
    opening = [entry["id"] for entry in made if entry["kind"] == "open"]
    sc.promised(first, second, remote, made, {eid: [named(lc.OPENED, name)] for eid in opening}, reviews=[name])

    assert (theirs, apart, [entry["kind"] for entry in made]) == (name, set(), ["open", "reply", "thread", "note"])
    assert second.tip(ref) == first.tip(ref)
    for read in reads((first, second), name):
        assert messages(read, CONVERSATION) == ["Said on the first machine.", "Said on the second machine."]
        assert messages(read, thread) == [QUESTION]
        assert [found["text"] for found in read["notes"]] == ["Noted on the second machine."]
    assert second.served().review(name)["opening"] == g.version_of(first.store, g.history(first.store, ref)[-1])


def test_a_rebase_of_unpushed_commits_ends_the_approval_once_recorded_and_keeps_the_edits(pair, note):
    """Rules 354, 372 and 377: the last commit of the branch, never pushed, is squashed with another change after the
    reviewer threaded on it, edited it and approved it. Until the author's next write records the new head the review
    reads approved; then it needs input on both instances. The thread stays placed where the commit it was written on
    still exists, is outdated on the machine that never had it and, once git prunes it, here too, with the text of its
    lines; the pending edit survives, since it keeps its own base text, and coduck review pull takes it in."""
    first, second, remote = pair
    name = served(pair, note)
    later = g.commit_files(first.repo.worktree, FIFTH, "Add a fifth note")
    assert sync.head_first(first.served(), name) == later
    server, there = first.served(), second.served()
    thread = server.new_thread(name, path="notes.txt", side="new", lines=(5, 5), commit=later, body="Why epsilon?")
    edit = server.act_ok(name, "direct", "edit", path="notes.txt", commit=later, text=EDITED).json["edit"]
    server.post_all(name, "approve").expect_ok()
    sync.both_at_rest(first, second, remote)

    squashed = g.replace_last_commit(first.repo.worktree, {**FIFTH, "extra.txt": "Squashed in.\n"}, "Add a fifth note and a file")
    time.sleep(3)
    before_the_write = [read["status"] for read in reads((first, second), name)], server.review(name)["recorded"]["head"]
    placed = [(view["position"], view["outdated"]) for view in (server.thread(name, thread), there.thread(name, thread))]
    first.ok("review", "reply", CONVERSATION, note("Squashed the fifth note with a file."))
    sync.both_at_rest(first, second, remote)
    after_the_write = reads((first, second), name)
    g.prune_unreachable(first.repo.root)
    pruned = server.thread(name, thread)
    first.ok("review", "pull")
    sync.both_at_rest(first, second, remote)

    assert before_the_write == (["approved", "approved"], later)
    assert placed == [({"startLine": 5, "endLine": 5}, False), (None, True)]
    assert [(read["status"], read["recorded"]["head"], edit_states(read)) for read in after_the_write] == [("needs-input", squashed, {edit: "pending"})] * 2
    assert (pruned["position"], pruned["outdated"], pruned["events"][0]["lines"]) == (None, True, ["epsilon"])
    assert (first.repo.worktree / "notes.txt").read_text() == EDITED
    assert [stored_edits(instance, name) for instance in (first, second)] == [{edit: "taken"}] * 2
    sync.reads_alike(first, second, [name])


def test_a_thread_on_a_commit_this_machine_lacks_shows_outdated_with_its_lines(pair, note):
    """Rule 377: a thread written on a commit that was never pushed, so that the other machine's clone lacks it,
    reads there as outdated with the text of its lines, and stays placed on the machine that has the commit."""
    first, second, remote = pair
    name = served(pair, note)
    later = g.commit_files(first.repo.worktree, FIFTH, "Add a fifth note")
    sync.head_first(first.served(), name)
    thread = first.served().new_thread(name, path="notes.txt", side="new", lines=(5, 5), commit=later, body="Why epsilon?")
    sync.both_at_rest(first, second, remote)

    here, there = first.served().thread(name, thread), second.served().thread(name, thread)
    shown = thread_of(json.loads(second.ok("review", "show", "-r", name, "-j", cwd=second.repo.root).out), thread)

    assert not g.has_object(second.repo.root, later)
    assert (here["position"], here["outdated"]) == ({"startLine": 5, "endLine": 5}, False)
    assert (there["position"], there["outdated"], there["events"][0]["lines"]) == (None, True, ["epsilon"])
    assert (shown["outdated"], shown["events"][0]["lines"]) == (True, ["epsilon"])
    sync.reads_alike(first, second, [name])


def test_issues_made_offline_on_two_instances_are_two_issues(pair):
    """Rules 377, 391, 400 and 402: an issue made on each instance while both are cut off makes two issues, the first
    instance's numbered with digits and the joined one's with its letter, and both land on main on both."""
    first, second, remote = pair
    first.serve()
    second.serve()
    sync.both_at_rest(first, second, remote)
    first.offline()
    second.offline()
    made_here = first.ok("issue", "new", "-p", "1-coduck", "-t", "Made on the first machine").out
    before = sc.known(second)
    made_there = second.ok("issue", "new", "-p", "1-coduck", "-t", "Made on the second machine").out
    made = sc.made_since(second, before)

    first.online()
    sync.at_rest(first, remote)
    second.online()
    sc.promised(first, second, remote, made, {})

    names = [re.fullmatch(r"created issue (\S+), \S+\n", out) for out in (made_here, made_there)]
    assert None not in names, (made_here, made_there)
    here, there = (found[1] for found in names if found is not None)
    assert there == f"{sync.LETTER}1-made-on-the-second-machine"
    assert re.fullmatch(r"[0-9]+-made-on-the-first-machine", here) is not None
    for instance in (first, second):
        files = sync.main_read(instance)["files"]
        assert {f"issues/{here}.md", f"issues/{there}.md"} <= set(files), instance.name


# ==== a head on two machines and a base over a head recorded meanwhile, rules 354 and 356


def test_a_head_recorded_on_two_machines_holds_the_second_back(pair, note):
    """Rule 354: the branch moved apart on the two machines; each records its head by a write of the author, and the
    head the second records is held back with words that say the code diverged, while the write it came with lands
    and both read the first's head."""
    first, second, remote = pair
    name = served(pair, note)
    second.served().stop()
    there = g.commit_files(second.repo.worktree, OTHER_FIFTH, "Add zeta")
    before = sc.known(second)
    second.ok("review", "reply", "-r", name, CONVERSATION, note("Zeta is in here."))
    made = sc.made_since(second, before)
    here = g.commit_files(first.repo.worktree, FIFTH, "Add a fifth note")
    first.ok("review", "reply", CONVERSATION, note("A fifth note is in."))
    sync.at_rest(first, remote)

    second.serve()
    heads = [entry["id"] for entry in made if entry["kind"] == "head"]
    sc.promised(first, second, remote, made, {eid: [named(lc.HEAD_MOVED, name)] for eid in heads}, reviews=[name])

    assert [entry["kind"] for entry in made] == ["head", "reply"]
    assert made[0]["parts"][0]["inputs"]["head"] == there
    assert [read["recorded"]["head"] for read in reads((first, second), name)] == [here, here]
    assert messages(sync.review_read(second, name), CONVERSATION) == ["A fifth note is in.", "Zeta is in here."]


def test_a_change_of_base_over_a_head_recorded_meanwhile_is_held_back(pair, note):
    """Rule 356: a change of base made offline is made over the recorded span and the base; a head the other instance
    recorded meanwhile holds it back with words that say to change the base again, and the review keeps its base."""
    first, second, remote = pair
    name = served(pair, note)
    g.create_branch(second.repo.root, "stable", "main")
    second.offline()
    before = sc.known(second)
    second.served().post(f"{second.served().at(name)}/base", {"base": "stable"}).expect_ok()
    made = sc.made_since(second, before)
    later = g.commit_files(first.repo.worktree, FIFTH, "Add a fifth note")
    first.ok("review", "reply", CONVERSATION, note("A fifth note is in."))
    sync.at_rest(first, remote)

    second.online()
    sc.promised(first, second, remote, made, {made[0]["id"]: [named(lc.BASE_CHANGED, name)]}, reviews=[name])

    assert [(read["review"]["base"], read["recorded"]["head"]) for read in reads((first, second), name)] == [("main", later)] * 2


# ==== a Post all and a replay at once, rule 382


def replayed_onto(instance: Instance, commit: str) -> bool:
    """Whether a record replayed of the instance's log puts a copy at the commit given."""
    return any(record.kind == "replayed" and commit in record.payload["copies"].values() for record in instance.records())


def taken_at(instance: Instance, commit: str) -> bool:
    """Whether a record taken of the instance's log puts a copy at the commit given."""
    return any(record.kind == "taken" and commit in json.dumps(record.payload) for record in instance.records())


def in_order(instance: Instance, ids: dict[str, str], commit: str) -> list[str]:
    """The records of the instance's log that hold the entries of the ids given, each by the word given for it, and the
    replays that put a copy at the commit given, in the log's order."""
    found = []
    for record in instance.records():
        if record.kind == "entry" and record.payload["entry"]["id"] in ids:
            found.append(ids[record.payload["entry"]["id"]])
        elif record.kind == "replayed" and commit in record.payload["copies"].values():
            found.append("replayed")
    return found


@pytest.mark.parametrize("held", ["the replay", "the post all"])
def test_a_post_all_and_a_replay_at_once_both_finish(held, pair, note, tmp_path):
    """Rule 382: a Post all that consumes drafts and a replay of the second instance's server come at once. Whichever
    holds the one lock first, held at its ref move, the other waits and writes nothing meanwhile; once it goes on, both
    finish: the replay builds the review on what the remote holds, the Post all lands once with its drafts, and none of
    them is left to post again."""
    first, second, remote = pair
    first.serve()
    stopper = sc.stopper_of(second, tmp_path / "second-stopper")
    sc.stopped_server(second, stopper, sync.ASKED)
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.at_rest(first, remote)
    sync.turned(second, remote)
    server = second.served()
    drafts = ["A drafted reply.", "Another drafted reply."]
    for body in drafts:
        server.act_ok(name, "scratch", "reply", thread=CONVERSATION, body=body)
    second.offline()
    before = sc.known(second)
    server.post(f"{server.at(name)}/notes", {"text": "Noted while cut off."}).expect_ok()
    (noted,) = sc.made_since(second, before)
    first.ok("review", "reply", CONVERSATION, note("Answered on the first machine."))
    sync.at_rest(first, remote)
    theirs = sync.remote_refs(remote)[ref]
    sync.quiet(second.net, 0.5)
    answers: list[Response] = []
    posting = threading.Thread(target=lambda: answers.append(server.post_all(name, "comment", "Posted while the sync works.")))

    stopper.arm("hold")
    if held == "the replay":
        second.online()
        server.post("/api/remote/push", {}).expect_ok()
        holder = stopper.wait_held()
        posting.start()
    else:
        posting.start()
        holder = stopper.wait_held()
        second.online()
        server.post("/api/remote/push", {}).expect_ok()
    time.sleep(1.5)
    waiting = answers == [], replayed_onto(second, theirs)
    stopper.release()
    posting.join(60)
    assert [answer.status for answer in answers] == [200], [answer.body for answer in answers]
    sync.until(lambda: replayed_onto(second, theirs), what="the replay onto what the remote holds")
    posted = answers[0].json["version"]
    order = in_order(second, {noted["id"]: "note", posted: "post"}, theirs)
    made = [noted, {"id": posted, "kind": "post", "parts": [{"ref": ref}]}]
    sc.promised(first, second, remote, made, {}, reviews=[name])

    moved = holder.moves()
    assert ref in moved and (lf.copy_of(ref) in moved) == (held == "the replay")
    assert waiting == (True, held == "the replay")
    assert order == (["note", "replayed", "post"] if held == "the replay" else ["note", "post", "replayed"])
    read = sync.review_read(second, name)
    assert messages(read, CONVERSATION) == ["Answered on the first machine.", *drafts]
    assert [event.get("summary") for event in thread_of(read, CONVERSATION)["events"] if event["type"] == "verdict"] == ["Posted while the sync works."]
    assert server.drafts(name) == []


# ==== the signal that taking in and a replay write, rule 422


def test_every_write_taking_in_and_replay_moves_the_signal(pair, note):
    """Rules 396 and 422: on the second instance, taking in what the first pushed moves the signal of a change, and
    so does the replay of a write made there while it was cut off, before its push ends."""
    first, second, remote = pair
    first.serve()
    second.serve(sync.ASKED)
    name = opened(first, note)
    ref = g.review_ref(name)
    sync.at_rest(first, remote)
    sync.turned(second, remote)

    before_taking = lat.signal_of(second.state)
    first.ok("review", "reply", CONVERSATION, note("Answered on the first machine."))
    sync.at_rest(first, remote)
    replied = sync.remote_refs(remote)[ref]
    sync.turned(second, remote)
    after_taking = lat.signal_of(second.state)
    took = taken_at(second, replied)

    second.offline()
    second.ok("review", "note", "add", "-r", name, note("Noted while cut off."))
    time.sleep(1)
    sync.quiet(second.net, 0.5)
    before_replay = lat.signal_of(second.state)
    first.ok("review", "reply", CONVERSATION, note("Answered once more on the first machine."))
    sync.at_rest(first, remote)
    theirs = sync.remote_refs(remote)[ref]
    pushes = len(second.net.pushes())
    second.net.hold("push")
    second.online()
    second.served().post("/api/remote/push", {}).expect_ok()
    sync.until(lambda: len(second.net.pushes()) > pushes and replayed_onto(second, theirs), what="the replay, its push held")
    after_replay = lat.signal_of(second.state)
    pushing = [push.end for push in second.net.pushes()[pushes:]]
    second.net.release("push")
    sync.both_at_rest(first, second, remote)

    assert (took, after_taking is not None, after_taking != before_taking) == (True, True, True)
    assert (pushing, after_replay is not None, after_replay != before_replay) == ([None], True, True)
    assert second.tip(ref) == first.tip(ref)
    sync.reads_alike(first, second, [name])


# ==== the branch relation of a machine and the ready signal, rules 367 and 373


RELATIONS = {1: "same", 2: "behind", 3: "ahead", 4: "diverged"}
APPROVE_REFUSED = {2: lc.BEHIND_WORDS, 4: lc.DIVERGED_WORDS}
DONE_REFUSED = {2: lc.DONE_BEHIND_WORDS, 4: lc.DONE_DIVERGED_WORDS}


def remote_branch_at(clone: Path, head: str, relation: int) -> str:
    """Sets the clone's record of the remote branch, origin/BRANCH, so that the head given stands to it in the branch
    relation given, rule 366: 1 at the head; 2 at a commit on it, as one pushed from another clone; 3 at the commit
    before it; 4 at a commit beside it on that one. Answers that commit."""
    before = g.commit_of(clone, f"{head}~1")
    target = {1: head, 3: before}.get(relation)
    if target is None:
        on = head if relation == 2 else before
        tree = g.git(clone, "rev-parse", f"{on}^{{tree}}").strip()
        target = g.git(clone, "commit-tree", tree, "-p", on, "-m", "Pushed to the branch from another clone").strip()
    g.fetched(clone, f"origin/{g.BRANCH}", target)
    return target


@pytest.mark.parametrize("relation", [1, 2, 3, 4])
def test_a_machine_without_the_branch_reads_the_recorded_head_against_the_remote_branch(relation, pair, note):
    """Rules 367 and 373: on a machine whose clone of the review has no local branch of it, the recorded head stands
    for the branch and is read against that clone's record of the review's remote branch; the view says the branch
    relation and what it refuses, an approval and a done made there are refused in relations 2 and 4 with those words
    and logged nothing, and made in 1 and 3, and both instances read alike."""
    first, second, remote = pair
    sync.tracking(first.repo)
    name = served(pair, note)
    head = g.head(first.repo.worktree)
    g.detach(second.repo.worktree)
    g.delete_branch(second.repo.root, g.BRANCH)
    remote_branch_at(second.repo.root, head, relation)
    server = second.served()

    view = server.review(name)
    # An entry the remote took leaves the log, so the second is cut off until its entries are read.
    second.offline()
    before = sc.known(second)
    approved = server.post_all(name, "approve")
    status = server.review(name)["status"]
    done = server.done(name)
    made = sc.made_since(second, before)
    second.online()
    sc.promised(first, second, remote, made, {}, reviews=[name])

    refused = relation in (2, 4)
    assert view["branch"] == {"relation": RELATIONS[relation], "remote": f"origin/{g.BRANCH}"}
    assert view["refusals"] == {"approve": APPROVE_REFUSED.get(relation), "done": DONE_REFUSED.get(relation)}
    assert (view["head"], view["recorded"]["head"]) == (head, head)
    if refused:
        assert [(answer.status, answer.json) for answer in (approved, done)] == [(409, {"error": APPROVE_REFUSED[relation]}), (409, {"error": DONE_REFUSED[relation]})]
        assert (made, status) == ([], "needs-input")
    else:
        assert [answer.status for answer in (approved, done)] == [200, 200], [answer.body for answer in (approved, done)]
        assert ([entry["kind"] for entry in made], status) == (["post", "done"], "approved")
    assert [read["review"]["state"] for read in reads((first, second), name)] == ["open" if refused else "done"] * 2


def test_a_branch_the_remote_lacks_counts_as_ahead(pair, note):
    """Rules 367, 373 and 375: a clone with the review's branch whose record of the review's remote branch is none, as
    before the branch was ever pushed there, reads the branch relation ahead, 3, and an approval made there lands; a
    machine with no clone of the review reads the recorded head against no remote branch, ahead too, so a done, which
    needs no code, is made there, while an approval is refused for the code it cannot show."""
    first, second, remote = pair
    sync.tracking(first.repo)
    name = served(pair, note)
    head = g.head(first.repo.worktree)
    second.ok("product", "unregister", cwd=second.repo.root)
    here, there = first.served(), second.served()
    no_code = named(lc.NO_CODE, name).replace(lc.HEAD, head)

    views = [here.review(name), there.review(name)]
    approved = here.post_all(name, "approve")
    sync.both_at_rest(first, second, remote)
    status = there.review(name)["status"]
    second.offline()
    before = sc.known(second)
    refused = there.post_all(name, "approve")
    done = there.done(name)
    made = sc.made_since(second, before)
    second.online()
    sc.promised(first, second, remote, made, {}, reviews=[name])

    assert g.read_review(first.store, name).review["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}
    assert g.rev_parse(first.repo.root, f"refs/remotes/origin/{g.BRANCH}") is None
    assert [view["branch"] for view in views] == [{"relation": "ahead", "remote": None}] * 2
    assert [view["refusals"] for view in views] == [{"approve": None, "done": None}, {"approve": no_code, "done": None}]
    assert (approved.status, status) == (200, "approved"), approved.body
    assert [(answer.status, answer.json) for answer in (refused, done)] == [(409, {"error": no_code}), (200, done.json)]
    assert [entry["kind"] for entry in made] == ["done"]
    assert [read["review"]["state"] for read in reads((first, second), name)] == ["done", "done"]


@pytest.mark.parametrize("relation", [2, 4])
def test_ready_is_refused_until_the_remote_branch_holds_the_approved_commit(relation, repo, coduck, server, isolated, note):
    """Rule 373 and rules 456 to 458 of the commands: the ready signal checks that the remote branch it chose holds
    the approved commit, whatever the branch relation: in relation 2, where the remote branch holds the approved
    commit and more, it is given; in relation 4, where the remote branch went another way, it is refused with the
    words that say to push the branch, and nothing is written."""
    store = sf.state_path(isolated)
    sync.tracking(repo)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.post_all(name, "approve").expect_ok()
    approved = g.head(repo.worktree)
    remote_branch_at(repo.root, approved, relation)
    view = server.review(name)
    before = g.refs(store, g.STORED)

    said = coduck(repo.worktree, "review", "ready")
    after = server.review(name)

    assert (view["status"], view["branch"]) == ("approved", {"relation": RELATIONS[relation], "remote": f"origin/{g.BRANCH}"})
    if relation == 2:
        assert (said.status, said.out, said.err) == (0, f"review {name} is ready\n", "")
        assert after["status"] == "ready"
    else:
        words = rc.not_pushed("origin").replace(rc.APPROVED, approved).replace(rc.BRANCH, g.BRANCH)
        assert (said.status, said.out, said.err) == (1, "", f"coduck: {words}\n")
        assert (g.refs(store, g.STORED), after["status"]) == (before, "approved")
