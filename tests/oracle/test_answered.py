"""Rules 152 to 154: show -u lists, beside the open threads that wait on the caller, a resolved thread whose last
message is another name's and came after the caller's last write to the review, any commit under the caller's name, a
message posted for the reviewer through the caller counting as the caller's own. Its heading says so and its JSON
carries "answered": true; once the caller writes anything it is no longer listed. The comments -u of issues and
projects do the same on the thing's comments ref."""

import json
import re

import pytest

import gitfixtures as g
import statefixtures as sf
from conftest import AGENT, PRODUCT, REVIEWER

ANSWERED = "shown for the answer after your last write"
QUESTION = "Should mean refuse an empty list?"
ANSWER = "Yes, refuse it with a clear message."


def commented(result) -> str:
    assert result.status == 0, result.err
    found = re.search(r", thread ([0-9a-f]{8})\n$", result.out)
    assert found is not None, result.out
    return found[1]


def unanswered(coduck, cwd, *args: object) -> dict:
    """What show -u -j answers for the caller, by the thread's id."""
    shown = coduck.ok(cwd, *args, "review", "show", "-u", "-j")
    return {t["id"]: t for t in json.loads(shown.out)["threads"]}


def asked_and_answered(repo, coduck, server, note) -> tuple[str, str]:
    """A review whose agent asked in a thread on a line, which the reviewer answered and resolved while no wait ran;
    answers the review's name and the thread's id."""
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = commented(coduck(repo.worktree, "review", "comment", "calc.py:13", note(QUESTION)))
    server.act_ok(name, "direct", "reply", thread=tid, body=ANSWER)
    server.act_ok(name, "direct", "resolve", thread=tid)
    return name, tid


def heading(tid: str, answered: bool = True) -> str:
    return f"thread {tid} on calc.py, line 13, resolved, now line 13" + (f", {ANSWERED}" if answered else "")


def test_show_u_lists_a_thread_answered_and_resolved_while_no_wait_ran(repo, coduck, server, note):
    name, tid = asked_and_answered(repo, coduck, server, note)
    resolved = [e for e in server.thread(name, tid)["events"] if e["type"] == "resolve"]

    shown = coduck(repo.worktree, "review", "show", "-u")

    assert (shown.status, shown.err) == (0, "")
    lines = shown.out.split("\n")
    assert lines[0] == heading(tid)
    assert f"    {QUESTION}" in lines and f"    {ANSWER}" in lines
    assert f"  {REVIEWER} resolved it at {resolved[0]['at']}" in lines
    assert lines[-2:] == [f"version: {coduck.version(repo.worktree)}", ""]


def test_the_answer_is_marked_in_text_and_in_json(repo, coduck, server, note):
    name, tid = asked_and_answered(repo, coduck, server, note)
    waiting = server.new_thread(name, path="doc.md", side="new", lines=(1, 1), commit=g.head(repo.worktree), body="Is the title right?")

    text = coduck.ok(repo.worktree, "review", "show", "-u").out.split("\n")
    marked = unanswered(coduck, repo.worktree)
    everything = coduck.ok(repo.worktree, "review", "show").out.split("\n")
    all_json = {t["id"]: t for t in json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)["threads"]}

    assert heading(tid) in text
    assert f"thread {waiting} on doc.md, line 1, open, now line 1" in text
    assert (marked[tid]["answered"], "answered" in marked[waiting]) == (True, False)
    assert set(marked) == {tid, waiting}
    assert heading(tid, answered=False) in everything and heading(tid) not in everything
    assert not any("answered" in thread for thread in all_json.values())


WRITES = {
    "a reply elsewhere": ("review", "reply", "conversation", "FILE"),
    "a note": ("review", "note", "add", "FILE"),
    "a label": ("review", "add", "labels", "page"),
}


@pytest.mark.parametrize("write", list(WRITES.values()), ids=list(WRITES))
def test_any_write_of_the_caller_ends_the_listing(repo, coduck, server, note, write):
    _, tid = asked_and_answered(repo, coduck, server, note)
    before = unanswered(coduck, repo.worktree)

    coduck.ok(repo.worktree, *(note("A word of the caller's.") if part == "FILE" else part for part in write))

    assert list(before) == [tid]
    assert unanswered(coduck, repo.worktree) == {}


def test_a_caller_who_never_wrote_is_shown_no_resolved_thread(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, sf.REVIEWED | THINGS)
    name, answered = asked_and_answered(repo, coduck, server, note)
    head = g.head(repo.worktree)
    by_the_reviewer = server.new_thread(name, path="notes.txt", side="new", lines=(1, 1), commit=head, body="A note to self, done.")
    server.act_ok(name, "direct", "resolve", thread=by_the_reviewer)
    waiting = server.new_thread(name, path="doc.md", side="new", lines=(1, 1), commit=head, body="Is the title right?")
    asked = opened_comment(coduck(tmp_path, "issue", "comment", ISSUE, note(QUESTION)), "issue", ISSUE)
    server.comment("issues", ISSUE, "reply", thread=asked, body=ANSWER).expect_ok()
    server.comment("issues", ISSUE, "resolve", thread=asked).expect_ok()
    open_comment = server.new_comment("issues", ISSUE, "Is the title right?")

    newcomer = unanswered(coduck, repo.worktree, "-n", "newcomer-session")
    agent = unanswered(coduck, repo.worktree)
    newcomer_comments = json.loads(coduck.ok(tmp_path, "-n", "newcomer-session", "issue", "show", "-u", "-j", ISSUE).out)["threads"]
    agent_comments = json.loads(coduck.ok(tmp_path, "issue", "show", "-u", "-j", ISSUE).out)["threads"]

    # Nothing was answered to a name that asked nothing: it is shown the open threads that wait on it alone.
    assert {tid: t.get("answered") for tid, t in newcomer.items()} == {waiting: None}
    assert {tid: t.get("answered") for tid, t in agent.items()} == {answered: True, by_the_reviewer: True, waiting: None}
    assert [(t["id"], t.get("answered")) for t in newcomer_comments] == [(open_comment, None)]
    assert sorted((t["id"], t.get("answered")) for t in agent_comments) == sorted([(asked, True), (open_comment, None)])


def test_a_thread_resolved_without_an_answer_or_before_the_write_is_not_listed(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    unanswered_question = commented(coduck(repo.worktree, "review", "comment", "calc.py:13", note(QUESTION)))
    server.act_ok(name, "direct", "resolve", thread=unanswered_question)
    answered_before = commented(coduck(repo.worktree, "review", "comment", "doc.md:1", note("Is the title right?")))
    server.act_ok(name, "direct", "reply", thread=answered_before, body="It is.")
    resolved_by_the_caller = commented(coduck(repo.worktree, "review", "comment", "notes.txt:1", note("Is alpha first?")))
    server.act_ok(name, "direct", "reply", thread=resolved_by_the_caller, body="Yes.")
    coduck.ok(repo.worktree, "review", "resolve", resolved_by_the_caller)
    server.act_ok(name, "direct", "resolve", thread=answered_before)
    reopened = commented(coduck(repo.worktree, "review", "comment", "notes.txt:2", note("Is beta second?")))
    server.act_ok(name, "direct", "reply", thread=reopened, body="It is, and it stays.")
    server.act_ok(name, "direct", "resolve", thread=reopened)
    server.act_ok(name, "direct", "reopen", thread=reopened)
    after_every_write = server.new_thread(name, path="calc.py", side="new", lines=(1, 1), commit=g.head(repo.worktree), body="The first line is fine.")
    server.act_ok(name, "direct", "resolve", thread=after_every_write)

    found = unanswered(coduck, repo.worktree)

    # A reopened thread is open again, and listed by the rule of open threads, unmarked.
    assert {tid: thread.get("answered") for tid, thread in found.items()} == {reopened: None, after_every_write: True}


def test_a_message_posted_through_the_caller_is_the_callers_own(repo, coduck, server, note):
    name, earlier = asked_and_answered(repo, coduck, server, note)
    head = g.head(repo.worktree)
    posted = server.new_thread(name, path="doc.md", side="new", lines=(1, 1), commit=head, body="Is the title right?")
    coduck.ok(repo.worktree, "review", "reply", posted, note("It names the guide."))
    coduck.ok(repo.worktree, "-n", "fork-session", "review", "reply", "-w", posted, note("As we agreed, it stays."))
    server.act_ok(name, "direct", "resolve", thread=posted)
    later = server.new_thread(name, path="notes.txt", side="new", lines=(1, 1), commit=head, body="Alpha stays first.")
    server.act_ok(name, "direct", "resolve", thread=later)

    session_before = unanswered(coduck, repo.worktree, "-n", "fork-session")
    agent = unanswered(coduck, repo.worktree)
    coduck.ok(repo.worktree, "-n", "fork-session", "review", "reply", "-w", "conversation", note("Noted for the reviewer."))
    session_after = unanswered(coduck, repo.worktree, "-n", "fork-session")

    # For the session the message it posted is its own last word, and the post its write; for the agent that message
    # is another name's and came after the agent's reply.
    assert set(session_before) == {later}
    assert set(agent) == {posted, later}
    assert earlier not in agent
    assert session_after == {}


def test_an_answer_by_another_session_is_listed(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = commented(coduck(repo.worktree, "review", "comment", "calc.py:13", note(QUESTION)))
    coduck.ok(repo.worktree, "-n", "other-session", "review", "reply", tid, note("Refuse it, from the other session."))
    server.act_ok(name, "direct", "resolve", thread=tid)

    found = unanswered(coduck, repo.worktree)

    assert {t: f["answered"] for t, f in found.items()} == {tid: True}
    assert [e["author"] for e in found[tid]["events"] if e["type"] == "message"] == [AGENT, "other-session"]


def test_wait_from_the_version_show_printed_is_unchanged(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = commented(coduck(repo.worktree, "review", "comment", "calc.py:13", note(QUESTION)))
    asked = coduck.version(repo.worktree)
    server.act_ok(name, "direct", "reply", thread=tid, body=ANSWER)
    server.act_ok(name, "direct", "resolve", thread=tid)

    shown = coduck.ok(repo.worktree, "review", "show", "-u").out.split("\n")
    printed = shown[-2].removeprefix("version: ")
    after_show = coduck(repo.worktree, "review", "wait", "-s", printed, "-t", "1")
    from_the_question = coduck(repo.worktree, "review", "wait", "-s", asked, "-t", "10")

    assert shown[0] == heading(tid)
    assert (after_show.status, after_show.out) == (1, "")
    assert from_the_question.status == 0, from_the_question.err
    assert ANSWER in [line.strip() for line in from_the_question.out.split("\n")]


ISSUE, PROJECT = "1-the-empty-list", "1-the-calculator"
THINGS = {f"issues/{ISSUE}.md": sf.issue("The empty list", product=PRODUCT), f"projects/{PROJECT}.md": sf.project("The calculator", product=PRODUCT)}


@pytest.mark.parametrize(("kind", "folder", "name"), [("issue", "issues", ISSUE), ("project", "projects", PROJECT)])
def opened_comment(result, kind: str, name: str) -> str:
    assert result.status == 0, result.err
    found = re.fullmatch(rf"thread ([0-9a-f]{{8}}) on {kind} {name}\n", result.out)
    assert found is not None, result.out
    return found[1]


@pytest.mark.parametrize(("kind", "folder", "name"), [("issue", "issues", ISSUE), ("project", "projects", PROJECT)])
def test_comments_u_on_an_issue_and_a_project_list_an_answered_resolved_thread(coduck, server, isolated, note, tmp_path, kind, folder, name):
    sf.seed(isolated, sf.REVIEWED | THINGS)
    before_a_write = opened_comment(coduck(tmp_path, kind, "comment", name, note(QUESTION)), kind, name)
    server.comment(folder, name, "reply", thread=before_a_write, body=ANSWER).expect_ok()
    silent = opened_comment(coduck(tmp_path, kind, "comment", name, note("Is the title right?")), kind, name)
    server.comment(folder, name, "resolve", thread=silent).expect_ok()
    server.comment(folder, name, "resolve", thread=before_a_write).expect_ok()
    answered = opened_comment(coduck(tmp_path, kind, "comment", name, note("Keep the message short?")), kind, name)
    server.comment(folder, name, "reply", thread=answered, body="Yes, one line.").expect_ok()
    server.comment(folder, name, "resolve", thread=answered).expect_ok()

    text = coduck.ok(tmp_path, kind, "show", "-u", name).out.split("\n")
    marked = json.loads(coduck.ok(tmp_path, kind, "show", "-u", "-j", name).out)["threads"]
    everything = coduck.ok(tmp_path, kind, "comments", name).out.split("\n")

    # The answer to the first came before the caller's next comment, and the second ends with the caller's own word.
    assert f"thread {answered} on the {kind}, resolved, {ANSWERED}" in text
    assert not any(line.startswith((f"thread {before_a_write} ", f"thread {silent} ")) for line in text)
    assert [(t["id"], t["answered"]) for t in marked] == [(answered, True)]
    assert f"thread {answered} on the {kind}, resolved" in everything

    opened_comment(coduck(tmp_path, kind, "comment", name, note("A word of the caller's.")), kind, name)

    assert json.loads(coduck.ok(tmp_path, kind, "show", "-u", "-j", name).out)["threads"] == []
