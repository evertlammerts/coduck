"""Threads, their anchors, the actions that write them, Evert's drafts and Post all, and the agent's show, comment and wait."""

import difflib
import hashlib
import http.client
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pytest

import gitfixtures as g
from conftest import AGENT, CLIUSER, NAMES, REVIEWER, WEBUSER, Server, git_config
from redline import review

TROUBLESHOOTING = (21, 22)


TEN = [f"line {n}" for n in range(1, 11)]


def diff_of(new: list[str], context: int) -> list[dict]:
    """The hunks of a diff of TEN to new, with as many lines of context as git gives when a setting adds them."""
    return review.parse_hunks("\n".join(difflib.unified_diff(TEN, new, lineterm="", n=context)) + "\n")


def edited(*changes: tuple[int, int, list[str]]) -> list[str]:
    """TEN with each (first, last, lines) replacing its lines first to last, counted from 1; last = first - 1 inserts."""
    out = list(TEN)
    for first, last, lines in sorted(changes, reverse=True):
        out[first - 1 : last] = lines
    return out


@pytest.mark.parametrize("context", [0, 3, 20])
@pytest.mark.parametrize(
    ("new", "position"),
    [
        (edited((3, 2, ["a", "b"])), (7, 8)),
        (edited((1, 0, ["a"])), (6, 7)),
        (edited((1, 2, [])), (3, 4)),
        (edited((4, 4, ["a", "b"])), (6, 7)),
        (edited((7, 7, ["a", "b"])), (5, 6)),
        (edited((4, 4, ["a"]), (7, 7, ["b"])), (5, 6)),
        (edited((6, 5, ["between"])), None),
        (edited((6, 6, ["changed"])), None),
        (edited((3, 5, [])), None),
    ],
)
def test_follow_reads_kept_lines_from_the_rows_whatever_the_context(new, position, context):
    found = review.follow(diff_of(new, context), 5, 6)

    assert found == (None if position is None else {"startLine": position[0], "endLine": position[1]})


@pytest.mark.parametrize("context", [0, 3, 20])
@pytest.mark.parametrize(
    ("new", "lines", "place"),
    [
        (edited((1, 0, ["a"])), (5, 6), (6, 7)),
        (edited((5, 5, ["a"])), (5, 6), (5, 6)),
        (edited((5, 5, ["a", "b"])), (5, 5), (5, 6)),
        (edited((5, 6, ["a"])), (5, 6), (5, 5)),
        (edited((4, 4, ["a", "b"]), (6, 6, ["c"])), (4, 6), (4, 7)),
        (edited((4, 4, ["a"]), (5, 6, [])), (5, 6), (4, 4)),
        (edited((6, 5, ["between"])), (5, 6), (5, 7)),
        (edited((5, 6, [])), (5, 6), (4, 4)),
        (edited((5, 5, [])), (5, 6), (4, 5)),
        (edited((1, 3, [])), (1, 2), (1, 1)),
        (edited((9, 10, [])), (9, 10), (8, 8)),
    ],
)
def test_placed_reads_the_lines_around_a_change_whatever_the_context(new, lines, place, context):
    found = review.placed(diff_of(new, context), *lines)

    assert found == {"startLine": place[0], "endLine": place[1]}


def test_the_review_view_follows_each_thread_once(repo, redline, server, note, monkeypatch):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not use sum?")
    g.commit_files(repo.worktree, {"calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return b + a")}, "Swap the operands")
    followed: list[dict] = []
    of = review.Positions.of
    monkeypatch.setattr(review.Positions, "of", lambda self, anchor: followed.append(anchor) or of(self, anchor))

    view = review.review_view(repo.name, 1)

    assert sorted(t["outdated"] for t in view["threads"]) == [False, True]
    assert len(followed) == 2


@pytest.mark.parametrize("context", [0, 3])
def test_removed_needs_every_line_removed_whatever_the_context(context):
    diff = diff_of(edited((3, 4, []), (6, 6, ["changed"])), context)

    assert [review.removed(diff, *lines) for lines in [(3, 4), (6, 6), (3, 6), (5, 5)]] == [True, True, False, False]


def test_a_thread_on_removed_lines_of_a_deleted_file_stays_current(repo, redline, server, note):
    g.commit_files(repo.worktree, {"notes.txt": None}, "Drop the notes")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    written_against = g.merge_base(repo.root, "main", "feature")

    tid = server.new_thread(repo.name, 1, path="notes.txt", side="old", lines=(2, 3), commit=written_against, body="Keep these?")

    thread = server.thread(repo.name, 1, tid)
    assert (thread["outdated"], thread["position"]) == (False, {"startLine": 2, "endLine": 3})
    assert thread["events"][0]["lines"] == ["beta", "gamma"]


@pytest.mark.parametrize("binary", ["attributes", "a NUL byte"])
def test_a_file_git_calls_binary_follows_the_same_rule(repo, redline, server, note, binary):
    if binary == "attributes":
        (repo.git_dir / "info").mkdir(exist_ok=True)
        (repo.git_dir / "info" / "attributes").write_text("doc.md -diff\n")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    changed = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    kept = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(1, 1), commit=head, body="A good title.")
    gone = server.new_thread(repo.name, 1, path="doc.md", side="old", lines=(removed, removed), commit=g.merge_base(repo.root, "main", "feature"), body="Why drop it?")
    nul = "\0" if binary == "a NUL byte" else ""
    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace("a status other than zero.", f"status 1.{nul}")}, "Say status 1")

    positions = {tid: server.thread(repo.name, 1, tid)["position"] for tid in (changed, kept, gone)}

    assert positions == {changed: None, kept: {"startLine": 1, "endLine": 1}, gone: {"startLine": removed, "endLine": removed}}


def test_the_repo_log_encoding_leaves_the_agent_its_own_commits(repo, redline, note):
    g.git(repo.root, "config", "i18n.logOutputEncoding", "ISO-8859-1")
    agent = git_config(NAMES | {CLIUSER: "agënt"})
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=agent)
    redline.ok(repo.worktree, "reply", "conversation", note("My own words."), env=agent)

    waited = redline(repo.worktree, "wait", "-t", "0", env=agent)

    assert waited.status == 1, waited.out


def malformed_actions(repo) -> dict[str, dict]:
    head = g.head(repo.worktree)
    version = g.commit_of(repo.root, "refs/redline/1")
    on_doc = Server.anchor("doc.md", "new", TROUBLESHOOTING, head)
    return {
        "applying in the conversation": {"mode": "direct", "kind": "apply", "thread": "conversation", "message": 0},
        "no kind": {"mode": "direct", "thread": "conversation", "body": "x"},
        "a kind that is a list": {"mode": "direct", "kind": [], "thread": "conversation", "body": "x"},
        "a kind that is an object": {"mode": "scratch", "kind": {}, "thread": "conversation", "body": "x"},
        "no mode": {"kind": "reply", "thread": "conversation", "body": "x"},
        "an unknown mode": {"mode": "later", "kind": "reply", "thread": "conversation", "body": "x"},
        "an extra field": {"mode": "direct", "kind": "reply", "thread": "conversation", "body": "x", "at": "now"},
        "a blank body": {"mode": "direct", "kind": "reply", "thread": "conversation", "body": " \n"},
        "a thread id that is no id": {"mode": "direct", "kind": "reply", "thread": "../review", "body": "x"},
        "lines past the end": {"mode": "direct", "kind": "thread", "anchor": on_doc | {"startLine": 99, "endLine": 99}, "body": "x"},
        "lines in reverse": {"mode": "direct", "kind": "thread", "anchor": on_doc | {"startLine": 22, "endLine": 21}, "body": "x"},
        "a line that is no number": {"mode": "direct", "kind": "thread", "anchor": on_doc | {"startLine": True}, "body": "x"},
        "an unknown commit": {"mode": "direct", "kind": "thread", "anchor": on_doc | {"commit": "0" * 40}, "body": "x"},
        "a path that is not normal": {"mode": "direct", "kind": "thread", "anchor": on_doc | {"path": "./doc.md"}, "body": "x"},
        "a directory": {"mode": "scratch", "kind": "thread", "anchor": Server.anchor("src", "new", (1, 1), head), "body": "x"},
        "old side on the description": {"mode": "direct", "kind": "thread", "anchor": Server.anchor(None, "old", (1, 1), version), "body": "x"},
        "the description at a branch commit": {"mode": "scratch", "kind": "thread", "anchor": Server.anchor(None, "new", (1, 1), head), "body": "x"},
        "resolving the conversation": {"mode": "direct", "kind": "resolve", "thread": "conversation"},
        "an edit that changes nothing": {"mode": "scratch", "kind": "edit", "path": "notes.txt", "commit": head, "text": g.NOTES_ON_BRANCH},
        "a removal of a missing file": {"mode": "direct", "kind": "edit", "path": "missing.txt", "commit": head, "text": None},
        "a file added under a file": {"mode": "direct", "kind": "edit", "path": "notes.txt/missing.txt", "commit": head, "text": "x\n"},
        "an edit that replaces no list": {"mode": "direct", "kind": "edit", "path": "notes.txt", "commit": head, "text": "x\n", "replaces": "none"},
        "a description without a title": {"mode": "scratch", "kind": "describe", "text": "#\n\n"},
    }


def test_malformed_actions_are_refused_and_write_nothing(repo, redline, server, note):
    g.commit_files(repo.worktree, {"src/a.py": "a = 1\n"}, "Add a module")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    actions = malformed_actions(repo)
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    statuses = {name: server.post(f"/api/reviews/{repo.name}/1/actions", body).status for name, body in actions.items()}

    assert {name: status for name, status in statuses.items() if status != 400} == {}
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    assert server.drafts(repo.name, 1) == []


def test_a_body_that_is_no_json_object_is_malformed(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    path = f"/api/reviews/{repo.name}/1/actions"

    def send(data: bytes) -> int:
        conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=30)
        try:
            conn.request("POST", path, data, {"Host": f"127.0.0.1:{server.port}", "X-Redline": "1"})
            return conn.getresponse().status
        finally:
            conn.close()

    assert [send(data) for data in (b"[" * 100_000, b"not json", b"[]", b"\xff")] == [400, 400, 400, 400]


def test_an_unknown_thread_or_draft_is_not_found(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    base = f"/api/reviews/{repo.name}/1"

    replied = server.act(repo.name, 1, "direct", "reply", thread="deadbeef", body="To nobody.")
    drafted = server.act(repo.name, 1, "scratch", "resolve", thread="deadbeef")
    changed = server.put(f"{base}/drafts/deadbeef", {"kind": "reply", "thread": "conversation", "body": "x"})
    dropped = server.delete(f"{base}/drafts/deadbeef")

    assert [replied.status, drafted.status, changed.status, dropped.status] == [404, 404, 404, 404]
    assert server.drafts(repo.name, 1) == []


def test_an_edit_needs_a_text_file_and_keeps_its_mode(repo, redline, server, note):
    (repo.worktree / "image.bin").write_bytes(b"\x00\x01binary")
    (repo.worktree / "run.sh").write_text("echo one\n")
    (repo.worktree / "run.sh").chmod(0o755)
    g.git(repo.worktree, "add", "image.bin", "run.sh")
    g.git(repo.worktree, "commit", "-q", "-m", "Add a binary file and a script")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)

    binary = server.act(repo.name, 1, "direct", "edit", path="image.bin", commit=head, text="text now\n")
    script = server.act(repo.name, 1, "direct", "edit", path="run.sh", commit=head, text="echo two\n")

    assert binary.status == 400
    assert script.ok, script.body
    (edit,) = server.review(repo.name, 1)["edits"]
    assert " 100755\n" in edit["patch"]
    assert g.apply_patch(repo.root, head, edit["patch"], "run.sh") == "echo two\n"


def test_a_drafted_edit_reaches_git_only_at_post_all(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    text = g.NOTES_ON_BRANCH + "a line only Evert wrote\n"
    data = text.encode()
    blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    server.act_ok(repo.name, 1, "scratch", "edit", path="notes.txt", commit=g.head(repo.worktree), text=text)

    assert not g.has_object(repo.root, blob)
    server.post_all(repo.name, 1, "comment").expect_ok()
    assert g.has_object(repo.root, blob)


def test_post_all_takes_a_verdict_and_writes_only_it_without_drafts(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    base = f"/api/reviews/{repo.name}/1/post"
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    refused = [server.post(base, body).status for body in ({"verdict": "maybe"}, {}, {"verdict": "comment", "at": "now"}, {"verdict": "comment", "summary": 1})]
    assert refused == [400, 400, 400, 400]
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before

    server.post_all(repo.name, 1, "comment", summary=" ").expect_ok()

    assert g.changed_paths(repo.root, "refs/redline/1") == {"threads/conversation.jsonl"}
    (verdict,) = g.read_review(repo.root, 1).threads["conversation"]
    assert {key: verdict[key] for key in ("type", "author", "verdict")} == {"type": "verdict", "author": REVIEWER, "verdict": "comment"}
    assert "summary" not in verdict
    assert "post by Evert" in g.commit_info(repo.root, "refs/redline/1").message


def test_drafts_made_at_once_all_land_and_leave_only_the_drafts_file(repo, redline, server, note, isolated):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    bodies = [f"Draft {n}." for n in range(8)]

    with ThreadPoolExecutor(len(bodies)) as pool:
        responses = list(pool.map(lambda body: server.act(repo.name, 1, "scratch", "reply", thread="conversation", body=body), bodies))

    assert all(r.ok for r in responses), [r.status for r in responses]
    assert sorted(d["body"] for d in server.drafts(repo.name, 1)) == sorted(bodies)
    assert [p.name for p in isolated.drafts_dir.iterdir()] == [f"{g.history(repo.root, 'refs/redline/1')[-1]}.json"]


def test_a_drafted_thread_says_where_its_lines_sit_now(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, head), body="Held back.")
    g.commit_files(repo.worktree, {"doc.md": "A first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")

    (draft,) = server.drafts(repo.name, 1)

    assert draft["position"] == {"startLine": 22, "endLine": 23}
    assert draft["anchor"]["startLine"] == 21


def three_threads(repo, redline, server, note) -> dict[str, str]:
    """Review 1 with a thread Evert waits on, one the agent answered, one resolved, and a pending edit."""
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    threads = {
        "asked": server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status."),
        "answered": server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(2, 2), commit=head, body="Why not use sum?"),
        "resolved": server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Why delta?"),
    }
    redline.ok(repo.worktree, "reply", threads["answered"], note("Because two numbers need no sum."))
    server.act_ok(repo.name, 1, "direct", "resolve", thread=threads["resolved"])
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Nearly there.")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    g.commit_files(repo.worktree, {"calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return b + a")}, "Swap the operands")
    return threads


def test_show_prints_the_description_threads_and_edits_and_ends_with_the_version(repo, redline, server, note):
    threads = three_threads(repo, redline, server, note)

    shown = redline.ok(repo.worktree, "show").out

    assert "The notes gain a fourth item." in shown
    assert f"thread {threads['asked']} on doc.md, lines 21 to 22, open, now lines 21 to 22" in shown
    assert f"thread {threads['answered']} on calc.py, line 2, open, outdated" in shown
    assert f"thread {threads['resolved']} on notes.txt, line 4, resolved, now line 4" in shown
    assert "  | When the command fails, it says why on its error output" in shown
    assert f"  {AGENT} at " in shown and "    Because two numbers need no sum." in shown
    assert "+epsilon" in shown and "of notes.txt by Evert" in shown
    assert shown.rstrip("\n").rsplit("\n", 1)[-1] == f"version: {g.rev_parse(repo.root, 'refs/redline/1')}"


def test_show_waiting_lists_what_waits_on_the_caller_alone(repo, redline, server, note):
    threads = three_threads(repo, redline, server, note)

    waiting = json.loads(redline.ok(repo.worktree, "show", "-u", "-j").out)
    text = redline.ok(repo.worktree, "show", "-u").out

    assert [t["id"] for t in waiting["threads"]] == sorted([threads["asked"], "conversation"])
    assert [e["path"] for e in waiting["edits"]] == ["notes.txt"]
    assert "description" not in waiting
    assert waiting["version"] == g.rev_parse(repo.root, "refs/redline/1")
    assert "Why not use sum?" not in text and "Why delta?" not in text and "The notes gain" not in text
    assert "Say which status." in text and "Nearly there." in text


def test_comment_takes_a_range_or_the_old_side(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    removed = g.line_number(g.DOC, "Run the command in a worktree.")

    redline.ok(repo.worktree, "comment", "doc.md:21-22", note("On two lines."))
    redline.ok(repo.worktree, "comment", f"doc.md:{removed}", "old", note("On a removed line."))

    review_tree = g.read_review(repo.root, 1)
    anchors = {body: review_tree.threads[review_tree.thread_with(body)][0]["anchor"] for body in ("On two lines.", "On a removed line.")}
    assert anchors["On two lines."] == Server.anchor("doc.md", "new", (21, 22), head)
    assert anchors["On a removed line."] == Server.anchor("doc.md", "old", (removed, removed), g.merge_base(repo.root, "main", "feature"))
    assert "comment by oracle-agent" in g.commit_info(repo.root, "refs/redline/1").message


def test_comment_refuses_lines_it_cannot_place(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    ref_before = g.rev_parse(repo.root, "refs/redline/1")
    body = note("Where?")

    refused = {where: redline(repo.worktree, "comment", where, body).status for where in ("doc.md", "doc.md:0", "doc.md:5-3", "doc.md:3-", "doc.md:99", "missing.md:1", "doc.md:x")}
    usage = redline(repo.worktree, "comment", "doc.md:1", "new", body)

    assert refused == dict.fromkeys(refused, 1)
    assert usage.status == 2
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before


def test_reply_reads_standard_input_and_refuses_an_empty_message_or_the_conversation_resolved(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))

    redline.ok(repo.worktree, "reply", "conversation", "-", input="From standard input.\n")
    empty = redline(repo.worktree, "reply", "conversation", "-", input="\n")
    resolved = redline(repo.worktree, "resolve", "conversation")
    unknown = redline(repo.worktree, "reopen", "deadbeef")

    assert g.read_review(repo.root, 1).messages("conversation") == ["From standard input.\n"]
    assert [empty.status, resolved.status, unknown.status] == [1, 1, 1]
    assert all(r.err.startswith("redline: ") for r in (empty, resolved, unknown))


def test_wait_refuses_a_version_of_something_else_at_once(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))

    results = [redline(repo.worktree, "wait", "-s", version, "-t", "30", timeout=10) for version in (g.head(repo.worktree), "HEAD", "0" * 40)]

    assert [r.status for r in results] == [1, 1, 1]
    assert all("no version of review 1" in r.err for r in results)


def test_wait_prints_what_others_added_and_the_version_it_read(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    since = redline.version(repo.worktree)
    redline.ok(repo.worktree, "reply", "conversation", note("The agent's own words."))
    server.act_ok(repo.name, 1, "direct", "describe", text="# A new title\n\nEvert's description.\n")

    woke = redline(repo.worktree, "wait", "-s", since, "-t", "1")

    assert woke.status == 0, woke.err
    assert "describe by Evert" in woke.out and "    Evert's description." in woke.out
    assert "The agent's own words." not in woke.out
    assert woke.out.rstrip("\n").rsplit("\n", 1)[-1] == f"version: {g.rev_parse(repo.root, 'refs/redline/1')}"


FIVE = "one\ntwo\nthree\nfour\nfive\n"


@pytest.mark.parametrize("context", ["the repo's inter hunk context", "GIT_DIFF_OPTS"])
def test_settings_that_add_context_move_or_outdate_no_thread(repo, redline, start_server, note, context):
    g.commit_files(repo.worktree, {"five.txt": FIVE}, "Add five lines")
    env = {"GIT_DIFF_OPTS": "-u3"} if context == "GIT_DIFF_OPTS" else None
    if env is None:
        g.git(repo.root, "config", "diff.interHunkContext", "5")
    server = start_server(env)
    description = "# Title\n\nFirst.\nKept.\nThird.\n"
    redline.ok(repo.worktree, "open", note(description))
    head = g.head(repo.worktree)
    removed_line = g.line_number(g.DOC, "Run the command in a worktree.")
    kept = server.new_thread(repo.name, 1, path="five.txt", side="new", lines=(3, 3), commit=head, body="On three.")
    gone = server.new_thread(repo.name, 1, path="doc.md", side="old", lines=(removed_line, removed_line), commit=g.merge_base(repo.root, "main", "feature"), body="On the old sentence.")
    on_description = server.new_thread(repo.name, 1, path=None, side="new", lines=(4, 4), commit=g.commit_of(repo.root, "refs/redline/1"), body="On kept.")
    g.commit_files(
        repo.worktree,
        {"five.txt": FIVE.replace("two", "TWO").replace("four", "FOUR"), "doc.md": g.DOC_ON_BRANCH.replace("## Use", "## Using it")},
        "Change the lines around the threads",
    )
    redline.ok(repo.worktree, "describe", note(description.replace("First.", "FIRST.").replace("Third.", "THIRD.")), env=env)

    positions = {tid: server.thread(repo.name, 1, tid)["position"] for tid in (kept, gone, on_description)}
    shown = {t["id"]: t["position"] for t in json.loads(redline.ok(repo.worktree, "show", "-j", env=env).out)["threads"]}

    expected = {kept: {"startLine": 3, "endLine": 3}, gone: {"startLine": removed_line, "endLine": removed_line}, on_description: {"startLine": 4, "endLine": 4}}
    assert positions == expected
    assert {tid: shown[tid] for tid in expected} == expected


def test_an_old_side_thread_whose_line_comes_back_beside_a_change_is_outdated_whatever_the_context(repo, redline, server, note):
    g.git(repo.root, "config", "diff.interHunkContext", "5")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    removed_line = g.line_number(g.DOC, "Run the command in a worktree.")
    tid = server.new_thread(repo.name, 1, path="doc.md", side="old", lines=(removed_line, removed_line), commit=g.merge_base(repo.root, "main", "feature"), body="Why drop it?")
    back = g.DOC_ON_BRANCH.replace("in its own worktree.", "in a worktree.").replace("## Use", "## Using it")
    g.commit_files(repo.worktree, {"doc.md": back}, "Bring the sentence back and rename the heading above it")

    assert server.thread(repo.name, 1, tid)["position"] is None


def test_an_edit_patch_names_its_file_whatever_the_prefix_settings(repo, redline, server, note):
    g.git(repo.root, "config", "diff.noprefix", "true")
    g.commit_files(repo.worktree, {"src/item.txt": "old\n", "item.txt": "old\n"}, "Add two items")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)

    for path in ("src/item.txt", "item.txt"):
        server.act_ok(repo.name, 1, "direct", "edit", path=path, commit=head, text=f"new for {path}\n")

    edits = {e["path"]: e["patch"] for e in server.review(repo.name, 1)["edits"]}
    for path, patch in edits.items():
        assert patch.split("\n", 1)[0].endswith(f" a/{path} b/{path}")
        assert g.apply_patch(repo.root, head, patch, path) == f"new for {path}\n"
    assert g.apply_patch(repo.root, head, edits["src/item.txt"], "item.txt") == "old\n"


def test_a_pending_edit_keeps_the_file_it_was_made_on(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)

    eid = server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n").json["edit"]

    assert g.read_review(repo.root, 1).files[f"edits/{eid}.base"] == g.NOTES_ON_BRANCH


def test_a_newer_description_or_file_edit_draft_replaces_the_older(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)

    first = server.act_ok(repo.name, 1, "scratch", "describe", text="# First wording\n").json
    second = server.act_ok(repo.name, 1, "scratch", "describe", text="# Second wording\n").json
    notes = server.act_ok(repo.name, 1, "scratch", "edit", path="notes.txt", commit=head, text="one\n").json
    calc = server.act_ok(repo.name, 1, "scratch", "edit", path="calc.py", commit=head, text="print(1)\n").json
    notes_again = server.act_ok(repo.name, 1, "scratch", "edit", path="notes.txt", commit=head, text="two\n").json

    assert ("replaced" not in first, second["replaced"], "replaced" not in notes, "replaced" not in calc) == (True, first["id"], True, True)
    assert notes_again["replaced"] == notes["id"]
    assert sorted((d["kind"], d.get("text")) for d in server.drafts(repo.name, 1)) == [("describe", "# Second wording\n"), ("edit", "print(1)\n"), ("edit", "two\n")]
    server.post_all(repo.name, 1, "comment").expect_ok()
    assert g.read_review(repo.root, 1).description == "# Second wording\n"


def test_a_thread_or_edit_must_be_current_on_the_branch_when_it_is_accepted(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    first = g.head(repo.worktree)
    version = g.commit_of(repo.root, "refs/redline/1")
    merge_base = g.merge_base(repo.root, "main", "feature")
    g.branch_worktree(repo, "other", {"doc.md": g.DOC_ON_BRANCH}, "The same guide elsewhere")
    other = g.commit_of(repo.root, "other")
    g.commit_files(repo.worktree, {"calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return b + a")}, "Swap the operands")
    redline.ok(repo.worktree, "describe", note(g.DESCRIPTION.replace("a fourth item.", "a fifth item.")))
    ref_before = g.rev_parse(repo.root, "refs/redline/1")
    refused = {
        "on an unrelated commit": Server.anchor("doc.md", "new", TROUBLESHOOTING, other),
        "on lines that changed since": Server.anchor("calc.py", "new", (2, 2), first),
        "old side on kept lines": Server.anchor("doc.md", "old", (1, 1), merge_base),
        "old side off the merge base": Server.anchor("doc.md", "old", (16, 16), first),
        "on description lines that changed since": Server.anchor(None, "new", (6, 6), version),
    }

    statuses = {(name, mode): server.act(repo.name, 1, mode, "thread", anchor=anchor, body="x").status for name, anchor in refused.items() for mode in ("direct", "scratch")}
    edits = [server.act(repo.name, 1, mode, "edit", path="PR.md", commit=version, text="# Replaced\n").status for mode in ("direct", "scratch")]

    assert {key: status for key, status in statuses.items() if status != 400} == {}
    assert edits == [400, 400]
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    assert server.drafts(repo.name, 1) == []

    older = server.act(repo.name, 1, "direct", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, first), body="On an older head.")
    older_edit = server.act(repo.name, 1, "direct", "edit", path="notes.txt", commit=first, text="one\n")

    assert older.ok and older_edit.ok, (older.body, older_edit.body)
    assert server.thread(repo.name, 1, older.json["thread"])["position"] == {"startLine": 21, "endLine": 22}


def test_a_drafted_thread_is_checked_when_drafted_and_not_again(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    anchor = Server.anchor("calc.py", "new", (2, 2), head)
    draft = server.act_ok(repo.name, 1, "scratch", "thread", anchor=anchor, body="Why not use sum?").json["id"]
    g.commit_files(repo.worktree, {"calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return b + a")}, "Swap the operands")

    changed = server.put(f"/api/reviews/{repo.name}/1/drafts/{draft}", {"kind": "thread", "anchor": anchor, "body": "Why not sum?"})
    posted = server.post_all(repo.name, 1, "comment")

    assert changed.ok and posted.ok, (changed.body, posted.body)
    tid = g.read_review(repo.root, 1).thread_with("Why not sum?")
    assert server.thread(repo.name, 1, tid)["outdated"] is True


def test_the_version_answers_with_the_merge_base_and_a_digest_of_the_drafts(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    path = f"/api/reviews/{repo.name}/1/version"
    before = server.get(path).json

    draft = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft.").json["id"]
    drafted = server.get(path).json
    server.delete(f"/api/reviews/{repo.name}/1/drafts/{draft}").expect_ok()
    dropped = server.get(path).json

    assert before["mergeBase"] == g.merge_base(repo.root, "main", "feature")
    assert {key: drafted[key] for key in ("version", "head", "mergeBase")} == {key: before[key] for key in ("version", "head", "mergeBase")}
    assert drafted["drafts"] != before["drafts"]
    assert dropped["drafts"] != drafted["drafts"]


def test_line_counts_and_binary_files_ignore_the_repo_attributes(repo, redline, server, note):
    (repo.git_dir / "info").mkdir(exist_ok=True)
    (repo.git_dir / "info" / "attributes").write_text("doc.md -diff\nnotes.txt binary\n")
    (repo.worktree / "data.bin").write_bytes(b"a\nb\x00c\n")
    g.git(repo.worktree, "add", "data.bin")
    g.git(repo.worktree, "commit", "-q", "-m", "Add a binary file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))

    files = {f["path"]: (f["additions"], f["deletions"], f["binary"]) for f in server.review(repo.name, 1)["files"]}
    doc = server.get(f"/api/reviews/{repo.name}/1/file?path=doc.md").json

    assert files == {"doc.md": (6, 1, False), "notes.txt": (1, 0, False), "calc.py": (4, 0, False), "data.bin": (0, 0, True)}
    assert doc["hunks"] and doc["newText"] == g.DOC_ON_BRANCH


def test_the_repo_commit_encoding_leaves_the_agent_its_own_commits(repo, redline, note):
    g.git(repo.root, "config", "i18n.commitEncoding", "ISO-8859-1")
    agent = git_config(NAMES | {CLIUSER: "agënt"})
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=agent)
    redline.ok(repo.worktree, "reply", "conversation", note("My own words."), env=agent)

    waited = redline(repo.worktree, "wait", "-t", "0", env=agent)

    assert waited.status == 1, waited.out


def test_a_malformed_comment_is_a_usage_error_before_any_lookup(repo, redline, note):
    body = note("Where?")

    results = [redline(repo.worktree, "comment", *args, "doc.md:1", "new", body, env=env) for args in ([], ["-r", "9"]) for env in (None, git_config({WEBUSER: REVIEWER}))]

    assert [r.status for r in results] == [2, 2, 2, 2]


def test_every_command_refuses_a_cliuser_that_is_the_webuser_in_any_case(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    commands = [("show",), ("show", "-u"), ("wait", "-t", "0"), ("register",), ("bundle", tmp_path / "reviews.bundle"), ("serve", "-p", "0")]

    as_webuser = {" ".join(map(str, args)): redline(repo.worktree, *args, env=git_config(NAMES | {CLIUSER: REVIEWER.lower()}), timeout=20) for args in commands}
    as_another_webuser = redline(repo.worktree, "show", env=git_config({CLIUSER: "Ada", WEBUSER: "ada"}))
    beside_another_webuser = redline(repo.worktree, "show", env=git_config({CLIUSER: REVIEWER, WEBUSER: "Ada"}))

    assert {name: r.status for name, r in as_webuser.items() if r.status != 1 or WEBUSER not in r.err} == {}
    assert not (tmp_path / "reviews.bundle").exists()
    assert as_another_webuser.status == 1 and WEBUSER in as_another_webuser.err
    assert beside_another_webuser.status == 0, beside_another_webuser.err


NOT_SCREEN_NAMES = ["an\nagent", "an <agent>", "agent>", "", "agent ", "'agent'", "\\agent"]


def stored_as(repo, name: str) -> str | None:
    """The name git stores as the author of a commit made under it, read from the commit's raw bytes, or None when
    git refuses it."""
    tree = g.git(repo.root, "mktree", input="").strip()
    identity = {"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": "", "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": ""}
    made = g.git_run(repo.root, "commit-tree", "-m", "probe", tree, env=identity)
    if made.returncode:
        return None
    raw = subprocess.run(["git", "cat-file", "commit", made.stdout.strip()], cwd=repo.root, capture_output=True, check=True).stdout
    author = next(line for line in raw.split(b"\n") if line.startswith(b"author "))
    return author[len(b"author ") : author.rindex(b" <")].decode()


def test_a_screen_name_is_refused_exactly_when_git_would_not_store_it_as_given_or_it_breaks_a_line(repo):
    names = [name for c in [*map(chr, range(1, 128)), "\u00a0", "\u00e9", "\u2028"] for name in (c + "agent", "agent" + c, "an" + c + "agent")]

    refused = {name for name in names if not accepted(name)}

    assert refused == {name for name in names if stored_as(repo, name) != name or "\r" in name}


def accepted(name: str) -> bool:
    try:
        review.screen_name(CLIUSER, name)
    except review.Refused:
        return False
    return True


def test_a_name_git_keeps_as_it_is_is_a_screen_name_of_either_setting(repo, redline, start_server, note, tmp_path):
    cliuser, webuser = "St. Agent.", "Mr. Evert."
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=git_config({CLIUSER: cliuser, WEBUSER: webuser}))
    server = start_server(git_config({CLIUSER: cliuser, WEBUSER: webuser}))

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="As the web user.")

    authors = [g.commit_info(repo.root, sha).author_name for sha in g.history(repo.root, "refs/redline/1")]
    assert authors == [webuser, cliuser]
    assert [e["author"] for e in g.read_review(repo.root, 1).threads["conversation"]] == [webuser]


@pytest.mark.parametrize("setting", [CLIUSER, WEBUSER, "user.name"])
@pytest.mark.parametrize("name", NOT_SCREEN_NAMES)
def test_a_command_refuses_a_screen_name_that_is_not_one_line_without_angle_brackets(repo, redline, note, setting, name):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    names = {k: v for k, v in NAMES.items() if not (setting == "user.name" and k == WEBUSER)} | {setting: name}

    shown = redline(repo.worktree, "show", env=git_config(names))

    assert shown.status == 1
    assert setting in shown.err and "one line" in shown.err


@pytest.mark.parametrize("name", [*NOT_SCREEN_NAMES, AGENT])
def test_the_server_refuses_a_write_to_a_repo_whose_webuser_it_cannot_write_as(repo, redline, start_server, note, isolated, tmp_path, name):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    user = tmp_path / "user.gitconfig"
    user.write_text("[user]\n\tname = Global Name\n")
    server = start_server({"GIT_CONFIG_GLOBAL": str(user)} | git_config({CLIUSER: AGENT}))
    g.git(repo.root, "config", WEBUSER, name)
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    replied = server.act(repo.name, 1, "direct", "reply", thread="conversation", body="Under a name the server cannot write as.")
    drafted = server.act(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft under that name.")
    read = server.get(f"/api/reviews/{repo.name}/1")

    assert (replied.status, drafted.status, read.status) == (409, 409, 409)
    assert WEBUSER in replied.json["error"]
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    assert not isolated.drafts_dir.exists()


def test_comment_refuses_old_side_lines_the_branch_keeps(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    kept = redline(repo.worktree, "comment", "doc.md:1", "old", note("On the title."))

    assert kept.status == 1 and "outdated at once" in kept.err
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before


def test_a_new_thread_is_written_on_the_head_or_one_of_its_ancestors_even_where_its_lines_would_follow(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    old_head = g.head(repo.worktree)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    new_head = g.rebase(repo.worktree, "main")
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    on_the_old_head = server.act(repo.name, 1, "direct", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, old_head), body="On a commit the rebase left.")
    drafted_on_the_old_head = server.act(repo.name, 1, "scratch", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, old_head), body="A draft there.")

    assert (on_the_old_head.status, drafted_on_the_old_head.status) == (400, 400)
    assert "ancestors" in on_the_old_head.json["error"]
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    assert server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=new_head, body="On the head.")


def test_settings_given_with_git_c_reach_redline_and_its_own_stay_in_force(repo, redline, note, tmp_path):
    marker = tmp_path / "hook-ran"
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    (hooks / "reference-transaction").write_text(f"#!/bin/sh\ntouch {marker}\n")
    (hooks / "reference-transaction").chmod(0o755)
    env = git_config({WEBUSER: REVIEWER}) | {"GIT_CONFIG_PARAMETERS": f"'{CLIUSER}'='from-parameters' 'core.hookspath'='{hooks}'"}

    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=env)

    assert g.read_review(repo.root, 1).review["author"] == "from-parameters"
    assert g.commit_info(repo.root, "refs/redline/1").author_name == "from-parameters"
    assert not marker.exists()


def test_a_command_and_the_server_read_the_names_of_a_repo_without_the_layer_of_one_worktree(repo, redline, start_server, note, tmp_path):
    for worktree, cliuser, webuser in ((repo.root, "main-agent", "Main Web"), (repo.worktree, "linked-agent", "Linked Web")):
        g.set_worktree_config(worktree, CLIUSER, cliuser)
        g.set_worktree_config(worktree, WEBUSER, webuser)
    g.git(repo.root, "config", CLIUSER, "repo-agent")
    g.git(repo.root, "config", WEBUSER, "Repo Web")
    user = tmp_path / "user.gitconfig"
    user.write_text("[user]\n\tname = Global Name\n")
    env = {"GIT_CONFIG_GLOBAL": str(user)} | git_config({})
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=env)
    server = start_server(env)

    redline.ok(repo.root, "reply", "-r", "1", "conversation", note("From the main worktree."), env=env)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="From the page.")

    events = g.read_review(repo.root, 1).threads["conversation"]
    assert [e["author"] for e in events] == ["repo-agent", "Repo Web"]
    assert [g.commit_info(repo.root, sha).author_name for sha in g.history(repo.root, "refs/redline/1")] == ["Repo Web", "repo-agent", "repo-agent"]
    assert server.review(repo.name, 1)["reviewer"] == "Repo Web"
