"""Rule 122: a thread on a file as a whole. Its anchor is a path and a side with no lines: on the side new a file of
the branch head, changed or not, on the side old a file the branch deletes, on the merge base. It follows its path,
not lines: current while the path is there, outdated with no place otherwise; no suggestion applies to it."""

import re
from pathlib import Path

import pytest

import filecases as fc
import gitfixtures as g
import statefixtures as sf
from conftest import AGENT, REVIEWER, Server

DESCRIPTION = "# Follow the notes as a whole\n\nThe notes gain a fifth item, and the old file goes.\n"
BODY = "Is this file still needed?"


def open_review(coduck, worktree, note) -> str:
    return coduck.opened(coduck.ok(worktree, "review", "new", note(DESCRIPTION)))


def follow_branch(repo: g.Repo) -> tuple[Path, str]:
    """A branch from main that changes fc.NEW_PATH, deletes fc.OLD_PATH, which main holds, and leaves fc.UNCHANGED as it
    is; answers its worktree and its merge base with main."""
    g.commit_on_main(repo, {fc.OLD_PATH: fc.OLD_TEXT}, "Add a file the branch deletes")
    worktree = g.branch_worktree(repo, "follow", {fc.NEW_PATH: g.NOTES_ON_BRANCH, fc.OLD_PATH: None}, "Change the notes and drop the old file")
    return worktree, g.commit_of(repo.root, "main")


def commented(result, name: str) -> str:
    """The id of the thread that `comment` started, from its output, rule 122's form of D3."""
    assert result.status == 0, result.err
    found = re.fullmatch(rf"comment: review {re.escape(name)}, thread ([0-9a-f]{{8}})\n", result.out)
    assert found is not None, result.out
    return found[1]


def whole(path: str, side: str, commit: str) -> dict:
    return {"path": path, "side": side, "commit": commit}


def heading(tid: str, path: str, *, old: bool = False, outdated: bool = False) -> str:
    return f"thread {tid} on {path} as a whole, open" + (", deleted by the branch" if old else "") + (", outdated" if outdated else "")


def block(out: str, first: str) -> list[str]:
    """The lines show printed from the line first to the empty line after it."""
    lines = out.split("\n")
    start = lines.index(first)
    end = lines.index("", start)
    return lines[start:end]


def test_a_thread_on_a_file_as_a_whole_is_kept_without_lines(repo, coduck, server, note, isolated):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    store = sf.state_path(isolated)

    tid = commented(coduck(repo.worktree, "review", "comment", "notes.txt", note(BODY)), name)
    kept = g.read_review(store, name)
    opening, message = kept.threads[tid]
    thread = server.thread(name, tid)

    assert (opening["type"], opening["author"], opening["role"], opening["anchor"]) == ("open", AGENT, "agent", whole("notes.txt", "new", head))
    assert "lines" not in opening
    assert (message["type"], message["body"]) == ("message", BODY)
    assert (thread["anchor"], thread["position"], thread["place"], thread["outdated"], thread["state"]) == (whole("notes.txt", "new", head), {}, None, False, "open")
    assert g.changed_paths(store, g.review_ref(name)) == {f"threads/{tid}.jsonl"}


def test_a_path_with_a_colon_is_a_file_unless_lines_follow(repo, coduck, server, note, isolated):
    g.commit_files(repo.worktree, {"notes:old.txt": "an old list\n"}, "Keep the old list beside the notes")
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)

    on_the_file = commented(coduck(repo.worktree, "review", "comment", "notes:old.txt", note("A colon in a name.")), name)
    on_a_line = commented(coduck(repo.worktree, "review", "comment", "notes.txt:2", note("One line.")), name)
    on_lines = commented(coduck(repo.worktree, "review", "comment", "notes.txt:2-3", note("Two lines.")), name)

    assert server.thread(name, on_the_file)["anchor"] == whole("notes:old.txt", "new", head)
    assert server.thread(name, on_a_line)["anchor"] == Server.anchor("notes.txt", "new", (2, 2), head)
    assert server.thread(name, on_lines)["anchor"] == Server.anchor("notes.txt", "new", (2, 3), head)


def change(repo: g.Repo, worktree, step: tuple) -> None:
    kind, *rest = step
    if kind == "branch":
        g.commit_files(worktree, rest[0], "Change the branch")
    elif kind == "rename":
        g.rename_file(worktree, rest[0], rest[1], "Rename the file")
    elif kind == "main":
        g.commit_on_main(repo, rest[0], "Move main on")
    else:
        g.rebase(worktree)


@pytest.mark.parametrize(("side", "path", "steps", "current"), [pytest.param(*case[1:], id=case[0]) for case in fc.FOLLOWS])
def test_it_follows_its_path_by_the_table(repo, coduck, server, note, side, path, steps, current):
    worktree, base = follow_branch(repo)
    name = open_review(coduck, worktree, note)
    written_on = base if side == "old" else g.head(worktree)
    tid = server.new_thread(name, path=path, side=side, lines=None, commit=written_on, body=BODY)
    assert (server.thread(name, tid)["position"], server.thread(name, tid)["outdated"]) == ({}, False)

    for step in steps:
        change(repo, worktree, step)
    thread = server.thread(name, tid)
    shown = coduck.ok(worktree, "review", "show").out

    assert (thread["position"], thread["place"], thread["outdated"]) == ({} if current else None, None, not current)
    assert thread["anchor"] == whole(path, side, written_on)
    assert heading(tid, path, old=side == "old", outdated=not current) in shown.split("\n")


def test_a_thread_on_a_deleted_file_sits_on_the_old_side(repo, coduck, server, note, isolated):
    worktree, base = follow_branch(repo)
    name = open_review(coduck, worktree, note)

    tid = commented(coduck(worktree, "review", "comment", fc.OLD_PATH, "old", note(BODY)), name)
    kept = g.read_review(sf.state_path(isolated), name).threads[tid][0]
    thread = server.thread(name, tid)
    shown = coduck.ok(worktree, "review", "show").out

    assert kept["anchor"] == whole(fc.OLD_PATH, "old", base)
    assert "lines" not in kept
    assert (thread["position"], thread["place"], thread["outdated"]) == ({}, None, False)
    assert block(shown, heading(tid, fc.OLD_PATH, old=True))[:2] == [heading(tid, fc.OLD_PATH, old=True), f"  on {fc.OLD_PATH} as a whole at {base}:"]
    assert fc.OLD_PATH in [f["path"] for f in server.review(name)["files"] if f["status"] == "D"]


def test_old_takes_only_a_file_the_branch_deletes(repo, coduck, server, note, isolated):
    worktree, base = follow_branch(repo)
    name = open_review(coduck, worktree, note)
    head = g.head(worktree)
    store = sf.state_path(isolated)
    before = g.commit_of(store, g.review_ref(name))
    no_head_file = "the head has no file {path}; for a file the branch deletes, put old before FILE"
    not_deleted = "the merge base has no file {path}, or the head still holds it: old takes a file the branch deletes"

    refused = {
        "a file the head still holds, with old": coduck(worktree, "review", "comment", fc.NEW_PATH, "old", note(BODY)),
        "a file the merge base never had, with old": coduck(worktree, "review", "comment", "never.txt", "old", note(BODY)),
        "a file the branch deletes, without old": coduck(worktree, "review", "comment", fc.OLD_PATH, note(BODY)),
        "a file that is nowhere": coduck(worktree, "review", "comment", "never.txt", note(BODY)),
    }
    answers = [
        server.act(name, "direct", "thread", anchor=whole(fc.NEW_PATH, "old", base), body=BODY),
        server.act(name, "direct", "thread", anchor=whole(fc.OLD_PATH, "new", head), body=BODY),
        server.act(name, "scratch", "thread", anchor=whole(fc.OLD_PATH, "new", head), body=BODY),
        server.act(name, "direct", "thread", anchor=whole(fc.OLD_PATH, "old", head), body=BODY),
    ]

    assert {what: (r.status, r.out, r.err) for what, r in refused.items()} == {
        "a file the head still holds, with old": (1, "", f"coduck: {not_deleted.format(path=fc.NEW_PATH)}\n"),
        "a file the merge base never had, with old": (1, "", f"coduck: {not_deleted.format(path='never.txt')}\n"),
        "a file the branch deletes, without old": (1, "", f"coduck: {no_head_file.format(path=fc.OLD_PATH)}\n"),
        "a file that is nowhere": (1, "", f"coduck: {no_head_file.format(path='never.txt')}\n"),
    }
    assert [a.refused for a in answers] == [True] * len(answers), [a.body for a in answers]
    assert g.commit_of(store, g.review_ref(name)) == before
    assert server.drafts(name) == []


def test_a_folder_takes_no_thread_as_a_whole(repo, coduck, server, note, isolated):
    g.commit_files(repo.worktree, {"docs/guide.md": "# Guide\n"}, "Add a folder of docs")
    name = open_review(coduck, repo.worktree, note)
    store = sf.state_path(isolated)
    before = g.commit_of(store, g.review_ref(name))

    refused = coduck(repo.worktree, "review", "comment", "docs", note(BODY))
    answer = server.act(name, "direct", "thread", anchor=whole("docs", "new", g.head(repo.worktree)), body=BODY)

    assert (refused.status, refused.err) == (1, "coduck: the head has no file docs; for a file the branch deletes, put old before FILE\n")
    assert answer.refused, answer.body
    assert g.commit_of(store, g.review_ref(name)) == before


def test_a_file_without_changes_takes_one_and_gets_a_card(repo, coduck, server, note):
    worktree = g.branch_worktree(repo, "guide-only", {"doc.md": g.DOC_ON_BRANCH}, "Edit the guide alone")
    name = open_review(coduck, worktree, note)
    before = server.review(name)

    tid = commented(coduck(worktree, "review", "comment", fc.UNCHANGED, note(BODY)), name)
    after = server.review(name)

    assert [f["path"] for f in before["files"]] == ["doc.md"]
    assert before["unchangedFiles"] == []
    assert [f["path"] for f in after["files"]] == ["doc.md"]
    assert [(f["path"], f["status"]) for f in after["unchangedFiles"]] == [(fc.UNCHANGED, None)]
    assert server.thread(name, tid)["position"] == {}


def test_a_binary_file_takes_one(repo, coduck, server, note):
    g.commit_files(repo.worktree, {"logo.bin": fc.BINARY}, "Add the logo")
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)

    from_the_command = commented(coduck(repo.worktree, "review", "comment", "logo.bin", note(BODY)), name)
    from_the_page = server.new_thread(name, path="logo.bin", side="new", lines=None, commit=head, body="Smaller, please.")

    assert [f["binary"] for f in server.review(name)["files"] if f["path"] == "logo.bin"] == [True]
    assert [(t["position"], t["place"]) for t in (server.thread(name, from_the_command), server.thread(name, from_the_page))] == [({}, None), ({}, None)]


def test_show_prints_it_as_on_the_file(repo, coduck, server, note, isolated):
    worktree, base = follow_branch(repo)
    name = open_review(coduck, worktree, note)
    head = g.head(worktree)
    on_new = server.new_thread(name, path=fc.NEW_PATH, side="new", lines=None, commit=head, body="Why a fifth item?")
    on_old = server.new_thread(name, path=fc.OLD_PATH, side="old", lines=None, commit=base, body=BODY)
    threads = g.read_review(sf.state_path(isolated), name).threads

    shown = coduck.ok(worktree, "review", "show").out
    waiting = coduck.ok(worktree, "review", "show", "-u").out

    for tid, path, old in ((on_new, fc.NEW_PATH, False), (on_old, fc.OLD_PATH, True)):
        opening, message = threads[tid]
        expected = [heading(tid, path, old=old), f"  on {path} as a whole at {opening['anchor']['commit']}:", f"  {REVIEWER} at {message['at']}:", f"    {message['body']}"]
        assert block(shown, expected[0]) == expected
        assert block(waiting, expected[0]) == expected
    assert [line for line in shown.split("\n") if line.startswith("  | ")] == []


def test_a_suggestion_is_refused_on_it(repo, coduck, server, note, isolated):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    suggested = "Guard the notes:\n\n```suggestion\nalpha\n```"
    tid = server.new_thread(name, path="notes.txt", side="new", lines=None, commit=head, body=suggested)
    store = sf.state_path(isolated)
    before = g.commit_of(store, g.review_ref(name))
    refusal = f"thread {tid} is on notes.txt as a whole, and a suggestion replaces lines"

    direct = server.act(name, "direct", "apply", thread=tid, message=0)
    drafted = server.act(name, "scratch", "apply", thread=tid, message=0)

    assert [(r.refused, r.json["error"]) for r in (direct, drafted)] == [(True, refusal)] * 2
    assert g.commit_of(store, g.review_ref(name)) == before
    assert g.read_review(store, name).edits == {}
    assert server.drafts(name) == []


def test_the_api_takes_the_anchor_without_lines_in_both_modes(repo, coduck, server, note, isolated):
    worktree, base = follow_branch(repo)
    name = open_review(coduck, worktree, note)
    head = g.head(worktree)
    store = sf.state_path(isolated)

    direct = server.act(name, "direct", "thread", anchor=whole(fc.NEW_PATH, "new", head), body="Direct.")
    drafted = server.act(name, "scratch", "thread", anchor=whole(fc.OLD_PATH, "old", base), body="Drafted.")
    written = g.commit_of(store, g.review_ref(name))
    elsewhere = g.commit_on_main(repo, {"other.txt": "other\n"}, "Move main on")
    malformed = [
        server.act(name, "direct", "thread", anchor={"path": fc.NEW_PATH, "side": "new", "startLine": 1, "commit": head}, body="Half the lines."),
        server.act(name, "direct", "thread", anchor={"path": fc.NEW_PATH, "side": "new", "endLine": 1, "commit": head}, body="The other half."),
        server.act(name, "direct", "thread", anchor={"side": "new", "commit": head}, body="The description as a whole."),
        server.act(name, "direct", "thread", anchor={"path": fc.NEW_PATH, "side": "sideways", "commit": head}, body="No side."),
        server.act(name, "direct", "thread", anchor={"path": fc.NEW_PATH, "side": "new", "commit": elsewhere}, body="Not on the branch."),
    ]
    (draft,) = server.drafts(name)

    assert direct.ok, direct.body
    assert drafted.ok, drafted.body
    (thread,) = [t for t in server.review(name)["threads"] if t["id"] != "conversation"]
    assert (thread["anchor"], thread["position"], thread["place"]) == (whole(fc.NEW_PATH, "new", head), {}, None)
    assert (draft["kind"], draft["anchor"], draft["position"], draft["place"], draft["body"]) == ("thread", whole(fc.OLD_PATH, "old", base), {}, None, "Drafted.")
    assert [r.status for r in malformed[:4]] == [400] * 4, [r.body for r in malformed]
    assert malformed[4].refused, malformed[4].body
    assert g.commit_of(store, g.review_ref(name)) == written


def test_a_draft_of_one_posts_with_post_all(repo, coduck, server, note, isolated):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    store = sf.state_path(isolated)
    server.act_ok(name, "scratch", "thread", anchor=whole("calc.py", "new", head), body="Drafted on the whole file.")
    before = g.commit_of(store, g.review_ref(name))

    posted = server.post_all(name, "comment", "One look.")
    after = g.read_review(store, name)
    (tid,) = [tid for tid in after.threads if tid != "conversation"]

    assert posted.ok, posted.body
    assert g.commit_info(store, g.review_ref(name)).parents == [before]
    assert after.threads[tid][0]["anchor"] == whole("calc.py", "new", head)
    assert "lines" not in after.threads[tid][0]
    assert after.messages(tid) == ["Drafted on the whole file."]
    assert (server.drafts(name), server.thread(name, tid)["position"]) == ([], {})
