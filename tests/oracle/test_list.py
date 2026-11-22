"""Rules 16 to 18, the listing version of rule 19 and the API side of rule 20: whose turn a review is, its project,
when things happened, what changed, and what is new since Evert last looked."""

import json
import os
import shutil
import time
from datetime import UTC, datetime

import gitfixtures as g
from conftest import AGENT, REVIEWER, WEBUSER, git_config

TROUBLESHOOTING = (21, 22)
HOUR = 3600
MALFORMED = ["Redline", "redline" + "-" * 2 + "list", "-redline", "redline-", "a" * 65, "", "redline_list", "redline list", "rédline", "redline.list"]
WELL_FORMED = ["a", "2026", "a1-b2-c3", "a" * 64]


def open_early(repo, redline, note, *options: str) -> None:
    """Opens the review of the fixture's branch after making its one commit an hour old, so that no branch commit is
    at or after an action of Evert's unless the test makes one."""
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    redline.ok(repo.worktree, "open", *options, note(g.DESCRIPTION))


def listed(server, repo: str, number: int = 1) -> dict:
    found = [r for r in server.reviews()["reviews"] if (r["repo"], r["number"]) == (repo, number)]
    assert len(found) == 1, f"the listing has {len(found)} entries for {repo}/{number}"
    return found[0]


def turn(entry: dict) -> tuple[str | None, list[str] | None]:
    """The entry's turn and its reasons; an entry carries reasons and waitingSince exactly when the turn is Evert's."""
    assert ("reasons" in entry, "waitingSince" in entry) == (entry["turn"] == "you",) * 2, entry
    return entry["turn"], entry.get("reasons")


def moment(text: str) -> datetime:
    return datetime.fromisoformat(text)


def second(when: int) -> datetime:
    return datetime.fromtimestamp(when, UTC)


def since(entry: dict) -> datetime:
    return moment(entry["waitingSince"])


def said_at(repo, thread: str, body: str, number: int = 1) -> datetime:
    """When the one message with this body was written in the thread."""
    found = [e["at"] for e in g.read_review(repo.root, number).threads[thread] if e["type"] == "message" and e["body"] == body]
    assert len(found) == 1, f"{body!r} is {len(found)} messages of thread {thread}"
    return moment(found[0])


def acted(repo, number: int = 1) -> int:
    """The committer time of the review ref's newest commit."""
    return g.committer_time(repo.root, f"refs/redline/{number}")


def version(repo, number: int = 1) -> str:
    return g.commit_of(repo.root, f"refs/redline/{number}")


def project_events(repo, number: int = 1) -> list[dict]:
    """The project events of the review's conversation, without their times."""
    conversation = g.read_review(repo.root, number).threads.get("conversation", [])
    return [{k: e[k] for k in ("type", "author", "from", "to") if k in e} for e in conversation if e["type"] == "project"]


def change_project(server, repo, number: int, body: object):
    return server.post(f"/api/reviews/{repo.name}/{number}/project", body)


def news(server, repo, number: int = 1, **seen: str):
    query = "&".join(f"{name}={value}" for name, value in seen.items())
    return server.get(f"/api/reviews/{repo.name}/{number}/news" + (f"?{query}" if query else ""))


def test_new_review_is_your_turn(repo, redline, server, note):
    open_early(repo, redline, note)
    opened = moment(g.read_review(repo.root, 1).review["opened"])
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    redline.ok(repo.worktree, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))

    entry = listed(server, repo.name)

    assert turn(entry) == ("you", ["unreviewed"])
    assert since(entry) == opened


def test_agent_reply_makes_it_your_turn(repo, redline, server, note):
    open_early(repo, redline, note)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")

    assert turn(listed(server, repo.name)) == ("agent", None)

    redline.ok(repo.worktree, "reply", tid, note("It exits with 1."))
    answered = listed(server, repo.name)
    redline.ok(repo.worktree, "reply", tid, note("And with 2 on a usage error."))
    answered_twice = listed(server, repo.name)

    assert turn(answered) == turn(answered_twice) == ("you", ["reply"])
    assert since(answered) == since(answered_twice) == said_at(repo, tid, "It exits with 1.")

    server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body="Say so in the guide.")
    asked_again = turn(listed(server, repo.name))
    redline.ok(repo.worktree, "reply", tid, note("The guide says so now."))
    answered_again = listed(server, repo.name)

    assert asked_again == ("agent", None)
    assert turn(answered_again) == ("you", ["reply"])
    assert since(answered_again) == said_at(repo, tid, "The guide says so now.")

    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    resolved = turn(listed(server, repo.name))
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    question = g.read_review(repo.root, 1).thread_with("Should mean refuse an empty list?")
    asked_by_the_agent = listed(server, repo.name)

    assert resolved == ("agent", None)
    assert turn(asked_by_the_agent) == ("you", ["reply"])
    assert since(asked_by_the_agent) == moment(g.read_review(repo.root, 1).threads[question][0]["at"])

    server.act_ok(repo.name, 1, "direct", "reply", thread=question, body="Yes, with a ValueError.")
    redline.ok(repo.worktree, "reply", "conversation", note("Ready for another look."))
    in_the_conversation = listed(server, repo.name)
    change_project(server, repo, 1, {"project": "redline-list"}).expect_ok()
    after_a_project_event = listed(server, repo.name)

    assert turn(in_the_conversation) == turn(after_a_project_event) == ("you", ["reply"])
    assert since(in_the_conversation) == since(after_a_project_event) == said_at(repo, "conversation", "Ready for another look.")


def test_your_reply_makes_it_the_agents_turn(repo, redline, server, note):
    open_early(repo, redline, note)
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    question = g.read_review(repo.root, 1).thread_with("Should mean refuse an empty list?")

    assert turn(listed(server, repo.name)) == ("you", ["reply", "unreviewed"])

    server.act_ok(repo.name, 1, "direct", "reply", thread=question, body="Yes, with a ValueError.")

    assert turn(listed(server, repo.name)) == ("agent", None)

    redline.ok(repo.worktree, "reply", "conversation", note("Ready for another look."))

    assert turn(listed(server, repo.name)) == ("you", ["reply"])

    server.post_all(repo.name, 1, "comment", "Better, one question left.").expect_ok()

    assert turn(listed(server, repo.name)) == ("agent", None)


def test_commit_after_your_last_action_makes_it_your_turn(repo, redline, server, note):
    open_early(repo, redline, note)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Please add a fifth note.")
    last = acted(repo)

    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file", when=last + 5)
    after_a_base_commit = turn(listed(server, repo.name))
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=last - 1)
    after_an_earlier_commit = turn(listed(server, repo.name))
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note", when=last)
    in_the_same_second = listed(server, repo.name)

    assert after_a_base_commit == ("agent", None)
    assert after_an_earlier_commit == ("agent", None)
    assert turn(in_the_same_second) == ("you", ["commits"])
    assert since(in_the_same_second) == second(last)

    rebased = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add a second file")
    g.restamp(rebased, int(time.time()) - HOUR)
    redline.ok(rebased, "open", note("# Add a second file\n"))
    server.act_ok(repo.name, 2, "direct", "reply", thread="conversation", body="Rebase it on main, please.")
    g.commit_on_main(repo, {"later.txt": "later\n"}, "Add a later unrelated file")
    head = g.rebase(rebased)

    after_the_rebase = listed(server, repo.name, 2)

    assert turn(after_the_rebase) == ("you", ["commits"])
    assert since(after_the_rebase) == second(g.committer_time(repo.root, head))


def test_drafts_make_it_your_turn(repo, redline, server, note):
    open_early(repo, redline, note)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="A first look.")

    assert turn(listed(server, repo.name)) == ("agent", None)

    first = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    one_draft = listed(server, repo.name)

    assert turn(one_draft) == ("you", ["drafts"])
    assert since(one_draft) == moment(first["at"])

    anchor = server.anchor("doc.md", "new", TROUBLESHOOTING, g.head(repo.worktree))
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=anchor, body="A drafted thread.")
    changed = server.put(f"/api/reviews/{repo.name}/1/drafts/{first['id']}", {"kind": "reply", "thread": "conversation", "body": "A reworded reply."})
    drafts = server.drafts(repo.name, 1)
    two_drafts = listed(server, repo.name)

    assert changed.status == 200, changed.body
    assert moment(changed.json["at"]) >= moment(first["at"])
    assert [d["at"] for d in drafts if d["id"] == first["id"]] == [changed.json["at"]]
    assert (turn(two_drafts), two_drafts["drafts"]) == (("you", ["drafts"]), 2)
    assert since(two_drafts) == min(moment(d["at"]) for d in drafts)

    for draft in drafts:
        server.delete(f"/api/reviews/{repo.name}/1/drafts/{draft['id']}").expect_ok()

    assert turn(listed(server, repo.name)) == ("agent", None)


def test_agent_update_makes_it_your_turn(repo, redline, server, note):
    never_reviewed = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    g.restamp(never_reviewed, int(time.time()) - HOUR)
    open_early(repo, redline, note)
    redline.ok(never_reviewed, "open", note("# Rewrite the notes\n"))
    g.create_branch(repo.root, "stable", "main")
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Shorten the description.")

    redline.ok(repo.worktree, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))
    described = listed(server, repo.name)

    assert turn(described) == ("you", ["updated"])
    assert since(described) == second(acted(repo))

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Review it against stable.")
    redline.ok(repo.worktree, "base", "stable")
    rebased = listed(server, repo.name)

    assert turn(rebased) == ("you", ["updated"])
    assert since(rebased) == second(acted(repo))

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Thanks.")
    redline.ok(repo.worktree, "project", "redline-list")
    labelled = turn(listed(server, repo.name))
    redline.ok(never_reviewed, "describe", note("# Rewrite the notes\n\nAll of them.\n"))
    never = listed(server, repo.name, 2)

    assert labelled == ("agent", None)
    assert turn(never) == ("you", ["unreviewed"])
    assert since(never) == moment(g.read_review(repo.root, 2).review["opened"])


def test_project_change_is_no_review_action(repo, redline, server, note):
    labelled = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    g.restamp(labelled, int(time.time()) - HOUR)
    open_early(repo, redline, note)
    redline.ok(labelled, "open", note("# Rewrite the notes\n"))

    change_project(server, repo, 2, {"project": "redline-list"}).expect_ok()
    never_reviewed = listed(server, repo.name, 2)

    assert turn(never_reviewed) == ("you", ["unreviewed"])
    assert since(never_reviewed) == moment(g.read_review(repo.root, 2).review["opened"])

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Please add a fifth note.")
    last = acted(repo)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=last)
    g.wait_past(last)
    change_project(server, repo, 1, {"project": "redline-list"}).expect_ok()
    committed = listed(server, repo.name)

    assert turn(committed) == ("you", ["commits"])
    assert since(committed) == second(last)

    server.post_all(repo.name, 1, "approve").expect_ok()
    verdict = [e for e in g.read_review(repo.root, 1).threads["conversation"] if e["type"] == "verdict"][-1]
    g.wait_past(acted(repo))
    redline.ok(repo.worktree, "project", "other-effort")
    approved = listed(server, repo.name)

    assert turn(approved) == ("you", ["approved"])
    assert since(approved) == moment(verdict["at"])


def test_approval_makes_it_your_turn(repo, redline, server, note):
    open_early(repo, redline, note)

    server.post_all(repo.name, 1, "approve").expect_ok()
    approved = listed(server, repo.name)

    verdict = [e for e in g.read_review(repo.root, 1).threads["conversation"] if e["type"] == "verdict"][-1]
    assert turn(approved) == ("you", ["approved"])
    assert since(approved) == moment(verdict["at"])

    server.post_all(repo.name, 1, "comment", "One more thing.").expect_ok()

    assert turn(listed(server, repo.name)) == ("agent", None)

    server.post_all(repo.name, 1, "approve").expect_ok()
    g.wait_past(acted(repo))
    redline.ok(repo.worktree, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))
    described = listed(server, repo.name)

    assert turn(described) == ("you", ["updated"])
    assert since(described) == second(acted(repo))

    server.post_all(repo.name, 1, "approve").expect_ok()
    last = acted(repo)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=last - 5)
    after_an_earlier_commit = turn(listed(server, repo.name))
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note", when=last + 5)
    after_a_later_commit = listed(server, repo.name)

    assert after_an_earlier_commit == ("you", ["approved"])
    assert turn(after_a_later_commit) == ("you", ["commits"])
    assert since(after_a_later_commit) == second(last + 5)

    left_for_the_agent = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    g.restamp(left_for_the_agent, int(time.time()) - HOUR)
    redline.ok(left_for_the_agent, "open", note("# Rewrite the notes\n"))
    server.post_all(repo.name, 2, "approve").expect_ok()
    server.act_ok(repo.name, 2, "direct", "reply", thread="conversation", body="One more thing after all.")
    after_a_direct_reply = turn(listed(server, repo.name, 2))
    server.act_ok(repo.name, 2, "scratch", "edit", path="notes.txt", commit=g.head(left_for_the_agent), text="one\ntwo\n")
    server.post_all(repo.name, 2, "approve").expect_ok()
    with_a_pending_edit = turn(listed(server, repo.name, 2))
    g.wait_past(acted(repo, 2))
    redline.ok(left_for_the_agent, "pull")
    g.commit_staged(left_for_the_agent, "[Evert] Add a second note")
    after_the_pull = turn(listed(server, repo.name, 2))

    assert after_a_direct_reply == ("agent", None)
    assert with_a_pending_edit == ("agent", None)
    assert after_the_pull == ("you", ["commits"])


def test_outdated_thread_counts_for_the_turn(repo, redline, server, note):
    open_early(repo, redline, note)
    tid = server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=g.head(repo.worktree), body="Why not use sum?")
    last = acted(repo)
    redline.ok(repo.worktree, "reply", tid, note("Two numbers need no sum."))
    g.commit_files(repo.worktree, {"calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return b + a")}, "Swap the operands", when=last - 10)
    assert server.thread(repo.name, 1, tid)["outdated"] is True

    outdated = listed(server, repo.name)

    assert turn(outdated) == ("you", ["reply"])
    assert since(outdated) == said_at(repo, tid, "Two numbers need no sum.")
    assert outdated["openThreads"] == 1

    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)

    assert turn(listed(server, repo.name)) == ("agent", None)


def test_waiting_since_is_the_earliest_reason(repo, redline, server, note):
    open_early(repo, redline, note)
    opened = moment(g.read_review(repo.root, 1).review["opened"])
    redline.ok(repo.worktree, "reply", "conversation", note("Ready for review."))
    redline.ok(repo.worktree, "reply", "conversation", note("The guide changed most."))
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted answer.")
    ready = said_at(repo, "conversation", "Ready for review.")

    unreviewed = listed(server, repo.name)

    assert turn(unreviewed) == ("you", ["reply", "drafts", "unreviewed"])
    assert since(unreviewed) == opened

    server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    reviewed = listed(server, repo.name)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=acted(repo) + 60)
    committed = listed(server, repo.name)

    assert turn(reviewed) == ("you", ["reply", "drafts"])
    assert since(reviewed) == ready
    assert turn(committed) == ("you", ["reply", "commits", "drafts"])
    assert since(committed) == ready


def test_finished_review_has_no_turn(repo, redline, server, note):
    second_branch = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second_branch, "open", note("# Rewrite the notes\n"))
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    server.merge(repo.name, 1).expect_ok()
    server.close(repo.name, 2).expect_ok()
    redline.ok(repo.worktree, "reply", "-r", "1", "conversation", note("Merged, thanks."))
    redline.ok(second_branch, "reply", "-r", "2", "conversation", note("Closed, as asked."))

    entries = [listed(server, repo.name, n) for n in (1, 2)]

    assert [turn(e) for e in entries] == [(None, None), (None, None)]


def test_open_records_the_project(repo, redline, server, note):
    second_branch = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")

    with_project = redline(repo.worktree, "open", "-p", "redline-list", note(g.DESCRIPTION))
    without = redline(second_branch, "open", note("# Rewrite the notes\n"))

    assert (with_project.status, without.status) == (0, 0), [with_project.err, without.err]
    first = g.read_review(repo.root, 1)
    assert first.review["project"] == "redline-list"
    assert set(first.files) == {"review.json", "PR.md"}
    assert g.commit_info(repo.root, "refs/redline/1").parents == []
    assert "project" not in g.read_review(repo.root, 2).review

    shown = redline.ok(repo.worktree, "show")
    as_json = redline.ok(repo.worktree, "show", "-j")
    in_the_list = redline.ok(repo.worktree, "list").out.splitlines()

    assert "redline-list" in shown.out
    assert json.loads(as_json.out)["review"]["project"] == "redline-list"
    assert [("redline-list" in line) for line in in_the_list if g.TITLE in line] == [True]
    assert [("redline-list" in line) for line in in_the_list if "Rewrite the notes" in line] == [False]
    assert [(r["number"], r["project"]) for r in server.reviews()["reviews"]] == [(1, "redline-list"), (2, None)]


def test_project_command_sets_and_drops_the_project(repo, redline, note):
    second_branch = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second_branch, "open", note("# Rewrite the notes\n"))
    opened = version(repo)

    set_it = redline(repo.worktree, "project", "redline-list")

    assert set_it.status == 0, set_it.err
    assert g.commit_info(repo.root, "refs/redline/1").parents == [opened]
    assert g.commit_info(repo.root, "refs/redline/1").author_name == AGENT
    assert g.changed_paths(repo.root, "refs/redline/1") == {"review.json", "threads/conversation.jsonl"}
    assert g.read_review(repo.root, 1).review["project"] == "redline-list"

    changed = redline(repo.worktree, "project", "other-effort")
    dropped = redline(repo.worktree, "project", "-d")
    named = redline(repo.worktree, "project", "-r", "2", "notes-cleanup")

    assert [r.status for r in (changed, dropped, named)] == [0, 0, 0], [r.err for r in (changed, dropped, named)]
    assert "project" not in g.read_review(repo.root, 1).review
    assert len(g.history(repo.root, "refs/redline/1")) == 4
    assert project_events(repo, 1) == [
        {"type": "project", "author": AGENT, "to": "redline-list"},
        {"type": "project", "author": AGENT, "from": "redline-list", "to": "other-effort"},
        {"type": "project", "author": AGENT, "from": "other-effort"},
    ]
    assert g.read_review(repo.root, 2).review["project"] == "notes-cleanup"
    assert project_events(repo, 2) == [{"type": "project", "author": AGENT, "to": "notes-cleanup"}]

    before = g.refs(repo.root, "refs/redline/")
    both = redline(repo.worktree, "project", "-d", "redline-list")
    neither = redline(repo.worktree, "project")

    assert (both.status, neither.status) == (2, 2)
    assert g.refs(repo.root, "refs/redline/") == before


def test_malformed_project_is_refused(repo, redline, server, note):
    second_branch = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    redline.ok(repo.worktree, "open", "-p", "redline-list", note(g.DESCRIPTION))
    before = g.refs(repo.root, "refs/redline/")
    not_names = [{"project": 5}, {"project": ["redline"]}, {"project": True}, {}, {"name": "redline"}, {"project": "redline", "mode": "direct"}]

    by_the_page = {name: change_project(server, repo, 1, {"project": name}).status for name in MALFORMED}
    not_a_name = [change_project(server, repo, 1, body).status for body in not_names]
    by_the_command = {name: redline(repo.worktree, "project", name).status for name in MALFORMED}
    at_the_opening = {name: redline(second_branch, "open", "-p", name, note("# Rewrite the notes\n")).status for name in MALFORMED}

    assert by_the_page == dict.fromkeys(MALFORMED, 400)
    assert not_a_name == [400] * len(not_names)
    assert by_the_command == dict.fromkeys(MALFORMED, 2)
    assert at_the_opening == dict.fromkeys(MALFORMED, 2)
    assert g.refs(repo.root, "refs/redline/") == before

    accepted = [change_project(server, repo, 1, {"project": name}).status for name in WELL_FORMED]

    assert accepted == [200] * len(WELL_FORMED)
    assert [e["to"] for e in project_events(repo)] == WELL_FORMED


def test_page_changes_the_project_with_one_commit_and_event(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opened = version(repo)
    waiting = redline.spawn(repo.worktree, "wait", "-s", redline.version(repo.worktree), "-t", "30")

    set_it = change_project(server, repo, 1, {"project": "redline-list"})

    assert set_it.status == 200, set_it.body
    assert set_it.json == {"version": version(repo), "project": "redline-list"}
    assert g.commit_info(repo.root, "refs/redline/1").parents == [opened]
    assert g.commit_info(repo.root, "refs/redline/1").author_name == REVIEWER
    assert g.changed_paths(repo.root, "refs/redline/1") == {"review.json", "threads/conversation.jsonl"}
    assert g.read_review(repo.root, 1).review["project"] == "redline-list"
    assert project_events(repo) == [{"type": "project", "author": REVIEWER, "to": "redline-list"}]
    assert server.review(repo.name, 1)["review"]["project"] == "redline-list"
    woke = redline.finish(waiting, timeout=20)
    assert woke.status == 0, woke.err

    dropped = change_project(server, repo, 1, {"project": None})

    assert dropped.status == 200, dropped.body
    assert dropped.json == {"version": version(repo), "project": None}
    assert "project" not in g.read_review(repo.root, 1).review
    assert project_events(repo)[-1] == {"type": "project", "author": REVIEWER, "from": "redline-list"}
    assert len(g.history(repo.root, "refs/redline/1")) == 3

    no_review = server.post(f"/api/reviews/{repo.name}/9/project", {"project": "redline-list"})
    no_repo = server.post("/api/reviews/nowhere/1/project", {"project": "redline-list"})

    assert (no_review.status, no_repo.status) == (404, 404)


def test_same_project_again_makes_no_commit(repo, redline, server, note):
    second_branch = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    redline.ok(repo.worktree, "open", "-p", "redline-list", note(g.DESCRIPTION))
    redline.ok(second_branch, "open", note("# Rewrite the notes\n"))
    before = g.refs(repo.root, "refs/redline/")

    by_the_page = change_project(server, repo, 1, {"project": "redline-list"})
    by_the_command = redline(repo.worktree, "project", "redline-list")
    none_by_the_page = change_project(server, repo, 2, {"project": None})
    none_by_the_command = redline(second_branch, "project", "-d")

    assert by_the_page.status == 200, by_the_page.body
    assert by_the_page.json == {"version": before["refs/redline/1"], "project": "redline-list"}
    assert by_the_command.status == 0, by_the_command.err
    assert none_by_the_page.status == 200, none_by_the_page.body
    assert none_by_the_page.json == {"version": before["refs/redline/2"], "project": None}
    assert none_by_the_command.status == 0, none_by_the_command.err
    assert g.refs(repo.root, "refs/redline/") == before


def test_project_of_a_finished_review_can_change(repo, redline, server, note):
    second_branch = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    redline.ok(repo.worktree, "open", "-p", "redline-list", note(g.DESCRIPTION))
    redline.ok(second_branch, "open", note("# Rewrite the notes\n"))
    server.merge(repo.name, 1).expect_ok()
    server.close(repo.name, 2).expect_ok()
    merged = g.read_review(repo.root, 1).review
    closed = g.read_review(repo.root, 2).review

    by_the_page = change_project(server, repo, 1, {"project": "duck-docs"})
    by_the_command = redline(second_branch, "project", "-r", "2", "notes-cleanup")

    assert by_the_page.status == 200, by_the_page.body
    assert by_the_command.status == 0, by_the_command.err
    assert g.read_review(repo.root, 1).review == merged | {"project": "duck-docs"}
    assert g.read_review(repo.root, 2).review == closed | {"project": "notes-cleanup"}
    assert project_events(repo, 1) == [{"type": "project", "author": REVIEWER, "from": "redline-list", "to": "duck-docs"}]
    assert project_events(repo, 2) == [{"type": "project", "author": AGENT, "to": "notes-cleanup"}]


def test_a_branch_reviewed_again_at_once_gets_a_review_of_its_own(repo, redline, server, note):
    # The defect needs both opens in one second, which a loaded machine can miss, so the pair is tried again.
    for first in range(1, 10, 2):
        g.wait_past(int(time.time()))
        redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
        server.close(repo.name, first).expect_ok()
        redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
        pair = (first, first + 1)
        openings = [g.history(repo.root, f"refs/redline/{n}")[-1] for n in pair]
        landed = [(g.read_review(repo.root, n).review["opened"], g.committer_time(repo.root, sha)) for n, sha in zip(pair, openings, strict=True)]
        if landed[0] == landed[1]:
            break
        server.close(repo.name, first + 1).expect_ok()
    assert landed[0] == landed[1], f"no two opens fell in one second in five tries: {landed}"
    server.act_ok(repo.name, pair[1], "scratch", "reply", thread="conversation", body="A drafted reply.")

    entries = [listed(server, repo.name, n) for n in pair]

    assert entries[0]["id"] != entries[1]["id"]
    assert [e["drafts"] for e in entries] == [0, 1]
    assert server.review(repo.name, pair[0])["drafts"] == []


def test_merge_and_close_record_when_they_finished(repo, redline, server, note):
    branches = [g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for name in ("second", "third")]
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    for path in branches:
        redline.ok(path, "open", note(f"# Add {path.name}\n"))
    start = int(time.time())

    server.merge(repo.name, 1).expect_ok()
    server.close(repo.name, 2).expect_ok()

    end = time.time()
    records = [g.read_review(repo.root, n).review for n in (1, 2, 3)]
    assert [start <= moment(r["finished"]).timestamp() <= end for r in records[:2]] == [True, True]
    assert "finished" not in records[2]
    entries = [listed(server, repo.name, n) for n in (1, 2, 3)]
    assert [moment(e["finished"]) for e in entries[:2]] == [moment(r["finished"]) for r in records[:2]]
    assert entries[2]["finished"] is None

    g.rewrite_review(repo.root, 2, {name: value for name, value in records[1].items() if name != "finished"})
    finished_before_the_field = listed(server, repo.name, 2)

    assert moment(finished_before_the_field["finished"]) == moment(records[1]["opened"])


def test_listing_carries_the_turn_times_and_counts(repo, redline, server, note):
    open_early(repo, redline, note, "-p", "redline-list")
    record = g.read_review(repo.root, 1).review
    head = g.head(repo.worktree)

    fresh = listed(server, repo.name)

    assert {k: fresh[k] for k in ("project", "finished", "pendingEdits", "author", "turn", "reasons")} == {
        "project": "redline-list",
        "finished": None,
        "pendingEdits": 0,
        "author": AGENT,
        "turn": "you",
        "reasons": ["unreviewed"],
    }
    assert moment(fresh["opened"]) == since(fresh) == moment(record["opened"])
    assert moment(fresh["activity"]) == second(acted(repo))

    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.act_ok(repo.name, 1, "direct", "edit", path="calc.py", commit=head, text=g.CALC_ON_BRANCH.replace("return a + b", "return b + a"))
    edited = listed(server, repo.name)

    assert (edited["pendingEdits"], turn(edited)) == (2, ("agent", None))
    assert moment(edited["activity"]) == second(acted(repo))

    drafted = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    with_a_draft = listed(server, repo.name)

    assert moment(with_a_draft["activity"]) == max(second(acted(repo)), moment(drafted["at"]))

    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH + "\nA closing line.\n"}, "Close the guide", when=acted(repo) + 100)
    committed = listed(server, repo.name)

    assert moment(committed["activity"]) == second(acted(repo) + 100)

    withdrawn = [e["id"] for e in server.review(repo.name, 1)["edits"] if e["path"] == "calc.py"]
    server.act_ok(repo.name, 1, "direct", "withdraw", edit=withdrawn[0])
    after_the_withdraw = listed(server, repo.name)
    redline.ok(repo.worktree, "pull")
    after_the_pull = listed(server, repo.name)

    assert (after_the_withdraw["pendingEdits"], after_the_pull["pendingEdits"]) == (1, 0)


def test_listing_version_changes_with_every_input(repo, redline, start_server, note, isolated, tmp_path):
    # The server takes the command user's name from each repo's configuration, so that a change of it can be seen.
    server = start_server(git_config({WEBUSER: REVIEWER}))
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    empty = g.init_repo(tmp_path / "empty-place" / "empty")
    redline.ok(empty, "register")
    drafted: list[dict] = []
    drafts = f"/api/reviews/{repo.name}/1/drafts"

    def draft() -> None:
        drafted.append(server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json)

    def rewrite_drafts() -> None:
        file = isolated.drafts_dir / f"{g.history(repo.root, 'refs/redline/1')[-1]}.json"
        file.write_bytes(file.read_bytes())
        os.utime(file, (1_000_000_000, 1_000_000_000))

    steps = {
        "a review ref commit": lambda: redline.ok(repo.worktree, "reply", "conversation", note("Ready for review.")),
        "a branch commit": lambda: g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note"),
        "a base commit": lambda: g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file"),
        "a remote tracking branch": lambda: g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main")),
        "a draft added": draft,
        "a draft changed": lambda: server.put(f"{drafts}/{drafted[0]['id']}", {"kind": "reply", "thread": "conversation", "body": "A reworded reply."}).expect_ok(),
        "a drafts file written again with the same bytes": rewrite_drafts,
        "a draft dropped": lambda: server.delete(f"{drafts}/{drafted[0]['id']}").expect_ok(),
        "a screen name change": lambda: g.git(repo.root, "config", "redline.cliuser", "another-agent"),
        "a repo registered": lambda: redline.ok(other.worktree, "register"),
        "a repo gone from its path": lambda: shutil.rmtree(tmp_path / "elsewhere"),
        "a missing repo removed": lambda: server.delete("/api/repos/other").expect_ok(),
        "a repo without refs gone from its path": lambda: shutil.rmtree(tmp_path / "empty-place"),
    }
    first = server.get("/api/version")
    again = server.get("/api/version")

    assert first.status == 200, first.body
    assert set(first.json) == {"version"}
    assert again.json == first.json

    moved = {}
    before = first.json["version"]
    for what, step in steps.items():
        step()
        after = server.get("/api/version").json["version"]
        moved[what] = after != before
        before = after

    assert moved == dict.fromkeys(steps, True)


def test_a_repo_whose_screen_names_are_equal_lists_its_reviews_without_a_turn(repo, redline, start_server, note, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))
    g.git(other.root, "config", "redline.cliuser", REVIEWER)
    server = start_server(git_config({WEBUSER: REVIEWER}))

    listing = server.get("/api/reviews")

    assert listing.status == 200, listing.body
    assert turn(listed(server, repo.name)) == ("you", ["unreviewed"])
    assert turn(listed(server, "other")) == (None, None)


def test_a_draft_without_a_time_counts_from_its_file(repo, redline, server, note, isolated):
    open_early(repo, redline, note)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="A first look.")
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.")
    file = isolated.drafts_dir / f"{g.history(repo.root, 'refs/redline/1')[-1]}.json"
    file.write_text(json.dumps([{k: v for k, v in d.items() if k != "at"} for d in json.loads(file.read_text())]))
    written = acted(repo) + 50
    os.utime(file, (written, written))
    before = server.get("/api/version").json

    legacy = listed(server, repo.name)

    assert turn(legacy) == ("you", ["drafts"])
    assert since(legacy) == moment(legacy["activity"]) == second(written)

    file.write_bytes(file.read_bytes())
    os.utime(file, (written + 10, written + 10))
    rewritten = listed(server, repo.name)

    assert server.get("/api/version").json != before
    assert since(rewritten) == moment(rewritten["activity"]) == second(written + 10)


def waiting_threads(redline, repo) -> list[str]:
    return [t["id"] for t in json.loads(redline.ok(repo.worktree, "show", "-u", "-j").out)["threads"]]


def test_project_and_base_events_do_not_wait_on_anyone(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.create_branch(repo.root, "stable", "main")

    change_project(server, repo, 1, {"project": "redline-list"}).expect_ok()

    assert waiting_threads(redline, repo) == []

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Please say which status.")
    redline.ok(repo.worktree, "project", "other-effort")

    assert waiting_threads(redline, repo) == ["conversation"]

    redline.ok(repo.worktree, "base", "stable")

    assert waiting_threads(redline, repo) == ["conversation"]

    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    question = g.read_review(repo.root, 1).thread_with("Should mean refuse an empty list?")
    server.act_ok(repo.name, 1, "direct", "resolve", thread=question)
    server.act_ok(repo.name, 1, "direct", "reopen", thread=question)

    assert sorted(waiting_threads(redline, repo)) == sorted(["conversation", question])


def written(repo, isolated) -> dict:
    """Everything a request could write: the files of the repo's git directory with their times, and the files of
    redline's state with their contents and times."""
    git_files = {str(p.relative_to(repo.git_dir)): p.stat().st_mtime_ns for p in repo.git_dir.rglob("*") if p.is_file()}
    state = {str(p.relative_to(isolated.state)): (p.read_bytes(), p.stat().st_mtime_ns) for p in isolated.state.rglob("*") if p.is_file()}
    return {"git": git_files, "state": state}


def test_news_writes_nothing(repo, redline, server, note, isolated):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    seen = listed(server, repo.name)
    redline.ok(repo.worktree, "reply", "conversation", note("Ready for review."))
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    before = written(repo, isolated)

    asked = [
        news(server, repo, seenVersion=seen["version"], seenHead=seen["head"]),
        news(server, repo),
        server.get(f"/api/reviews/{repo.name}/1?seenVersion={seen['version']}&seenHead={seen['head']}"),
    ]

    assert [r.status for r in asked] == [200, 200, 200], [r.body for r in asked]
    assert written(repo, isolated) == before


def test_unread_counts_new_commits_and_agent_actions(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    seen = listed(server, repo.name)

    assert (seen["id"], seen["version"], seen["head"]) == (g.history(repo.root, "refs/redline/1")[-1], version(repo), g.head(repo.worktree))

    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note")
    redline.ok(repo.worktree, "reply", tid, note("It exits with 1."))
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="What Evert writes is never new to him.")
    redline.ok(repo.worktree, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))

    since_seen = news(server, repo, seenVersion=seen["version"], seenHead=seen["head"])

    assert since_seen.status == 200, since_seen.body
    assert since_seen.json == {"commits": 2, "actions": 3}

    now = listed(server, repo.name)
    g.replace_last_commit(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\neta\n"}, "Add a sixth note, reworded")
    amended = news(server, repo, seenVersion=now["version"], seenHead=now["head"]).json
    g.prune_unreachable(repo.root)
    assert not g.has_object(repo.root, now["head"])
    gone = news(server, repo, seenVersion=now["version"], seenHead=now["head"]).json
    unknown = news(server, repo, seenVersion=now["version"], seenHead="ab" * 20).json

    assert amended == {"commits": 1, "actions": 0}
    assert gone == {"commits": 3, "actions": 0}
    assert unknown == {"commits": 3, "actions": 0}


def test_never_seen_review_counts_everything_the_agent_did(repo, redline, server, note):
    second_branch = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second_branch, "open", note("# Rewrite the notes\n"))
    redline.ok(repo.worktree, "reply", "conversation", note("Ready for review."))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Evert answers.")
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    redline.ok(repo.worktree, "pull")
    head = g.commit_staged(repo.worktree, "[Evert] Add a fifth note")
    current = version(repo)

    never = news(server, repo)
    not_versions = [news(server, repo, seenVersion=v, seenHead=head).json for v in (version(repo, 2), head, "ab" * 20)]
    no_seen_head = news(server, repo, seenVersion=current).json

    assert never.status == 200, never.body
    assert never.json == {"commits": 2, "actions": 4}
    assert not_versions == [{"commits": 0, "actions": 4}] * 3
    assert no_seen_head == {"commits": 2, "actions": 0}

    malformed = [news(server, repo, seenVersion="zzz").status, news(server, repo, seenHead="main").status]
    missing = [news(server, repo, 9).status, server.get("/api/reviews/nowhere/1/news").status]

    assert malformed == [400, 400]
    assert missing == [404, 404]


def test_review_view_marks_new_events_and_commits(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    first = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=first, body="Say which status.")
    redline.ok(repo.worktree, "reply", tid, note("It exits with 1."))
    seen = version(repo)
    pushed = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    redline.ok(repo.worktree, "reply", tid, note("And with 2 on a usage error."))
    redline.ok(repo.worktree, "reply", tid, note("The guide says so now."))
    server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body="Thanks.")
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    question = g.read_review(repo.root, 1).thread_with("Should mean refuse an empty list?")
    path = f"/api/reviews/{repo.name}/1"

    marked = server.get(f"{path}?seenVersion={seen}&seenHead={first}")

    assert marked.status == 200, marked.body
    assert marked.json["id"] == server.get(f"{path}/version").json["id"] == g.history(repo.root, "refs/redline/1")[-1]
    assert {t["id"]: t["newEvents"] for t in marked.json["threads"]} == {tid: 3, question: 2}
    assert [(c["sha"], c["new"]) for c in marked.json["commits"]] == [(first, False), (pushed, True)]

    never = server.get(path).json
    not_a_version = server.get(f"{path}?seenVersion={first}&seenHead={pushed}").json
    head_gone = server.get(f"{path}?seenVersion={seen}&seenHead={'ab' * 20}").json

    assert {t["id"]: t["newEvents"] for t in never["threads"]} == {tid: 6, question: 2}
    assert [c["new"] for c in never["commits"]] == [True, True]
    assert {t["id"]: t["newEvents"] for t in not_a_version["threads"]} == {tid: 6, question: 2}
    assert [c["new"] for c in not_a_version["commits"]] == [False, False]
    assert [c["new"] for c in head_gone["commits"]] == [True, True]
    assert server.get(f"{path}?seenVersion=zzz").status == 400
