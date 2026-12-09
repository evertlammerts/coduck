"""Edits taken in by pull, suggestions applied, and pending edits withdrawn."""

import time

import pytest

import gitfixtures as g
import statefixtures as sf
from coduck import common, review
from coduck import git as coduck_git
from conftest import AGENT, NAMES, REVIEWER, WEBUSER, Server, git_config

TROUBLESHOOTING = (21, 22)
LAST_PARAGRAPH = "The last paragraph ends the guide."


def pending_edit(server, repo, name: str, path: str, text: str, commit: str | None = None) -> str:
    server.act_ok(name, "direct", "edit", path=path, commit=commit or g.head(repo.worktree), text=text)
    return [e["id"] for e in server.review(name)["edits"] if e["path"] == path][-1]


def states(store, name: str) -> dict[str, str]:
    return {eid: edit["state"] for eid, edit in g.read_review(store, name).edits.items()}


def in_worktree(repo, path: str) -> str:
    return (repo.worktree / path).read_text()


def patched_lines(repo, commit: str, patch: str, path: str) -> list[str]:
    text = g.apply_patch(repo.root, commit, patch, path)
    assert text is not None, f"the patch does not apply to {path} at {commit}"
    return text.split("\n")


def test_pull_from_a_subfolder_applies_the_edit_and_names_its_author(repo, coduck, start_server, isolated, note):
    g.commit_files(repo.worktree, {"sub/inner.txt": "inside\n"}, "Add a subfolder")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    server = start_server(git_config(NAMES | {WEBUSER: "Ada Reviewer"}))
    edit = pending_edit(server, repo, name, "doc.md", g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "The last paragraph ends it."))
    head = g.head(repo.worktree)

    pulled = coduck(repo.worktree / "sub", "review", "pull")

    assert pulled.status == 0, pulled.err
    assert f"edit {edit} of doc.md by Ada Reviewer" in pulled.out
    assert g.head(repo.worktree) == head
    assert "The last paragraph ends it." in in_worktree(repo, "doc.md")
    assert states(store, name) == {edit: "taken"}
    assert g.status(repo.worktree) == "M  doc.md\n"


def test_pull_goes_oldest_first_past_an_edit_it_cannot_apply_and_stops_at_a_clash(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    cannot = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    time.sleep(1.1)
    clashes = pending_edit(server, repo, name, "doc.md", g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Eva's last words."), head)
    time.sleep(1.1)
    later = pending_edit(server, repo, name, "calc.py", g.CALC_ON_BRANCH.replace("return a + b", "return sum((a, b))"), head)
    g.commit_files(repo.worktree, {"notes.txt": None, "doc.md": g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "The agent's last words.")}, "Drop the notes")
    before = g.head(repo.worktree)

    first = coduck(repo.worktree, "review", "pull")

    assert first.status == 1
    assert "notes.txt" in first.err and "doc.md" in first.err
    assert states(store, name) == {cannot: "pending", clashes: "taken", later: "pending"}
    assert g.head(repo.worktree) == before
    assert "<<<<<<<" in (repo.worktree / "doc.md").read_text()
    assert (repo.worktree / "calc.py").read_text() == g.CALC_ON_BRANCH

    g.write_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Both last words.")})
    g.git(repo.worktree, "add", "doc.md")
    g.commit_staged(repo.worktree, "Resolve the clash")
    second = coduck(repo.worktree, "review", "pull")

    assert second.status == 1
    assert states(store, name) == {cannot: "pending", clashes: "taken", later: "taken"}
    assert "sum((a, b))" in in_worktree(repo, "calc.py")
    assert g.status(repo.worktree) == "M  calc.py\n"


def test_pull_marks_taken_an_edit_the_branch_holds_already(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edited = g.NOTES_ON_BRANCH + "epsilon\n"
    edit = pending_edit(server, repo, name, "notes.txt", edited)
    agent = g.commit_files(repo.worktree, {"notes.txt": edited}, "Add a fifth note myself")

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert g.head(repo.worktree) == agent
    assert states(store, name) == {edit: "taken"}


def test_pull_merges_through_the_base_file_the_review_keeps_after_the_commit_is_pruned(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edited = pending_edit(server, repo, name, "doc.md", g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "The last paragraph ends it."))
    lost = g.head(repo.worktree)
    g.replace_last_commit(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace("## Troubleshooting", "## When things go wrong")}, "Edit again, differently")
    g.prune_unreachable(repo.root)
    assert (g.has_object(repo.root, lost), g.has_object(store, lost)) == (False, False)

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    doc = in_worktree(repo, "doc.md")
    assert "The last paragraph ends it." in doc and "## When things go wrong" in doc
    assert states(store, name) == {edited: "taken"}


def test_pull_runs_no_hooks_and_takes_whitespace_as_it_was_written(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    hook = repo.git_dir / "hooks" / "post-index-change"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch {tmp_path / 'hook-ran'}\n")
    hook.chmod(0o755)
    g.git(repo.root, "config", "apply.whitespace", "error")
    edit = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "trailing   \n")

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert in_worktree(repo, "notes.txt") == g.NOTES_ON_BRANCH + "trailing   \n"
    assert not (tmp_path / "hook-ran").exists()
    assert states(store, name) == {edit: "taken"}


def test_pull_runs_only_in_a_clean_worktree_of_the_review_branch(repo, coduck, server, isolated, note):
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edit = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    (repo.worktree / "calc.py").write_text(g.CALC_ON_BRANCH + "# staged\n")
    g.git(repo.worktree, "add", "calc.py")
    heads = {path: g.head(path) for path in (repo.root, second, repo.worktree)}

    refused = {path: coduck(path, "review", "pull", "-r", name) for path in (repo.root, second, repo.worktree)}

    assert {path: (r.status, bool(r.err.strip())) for path, r in refused.items()} == {path: (1, True) for path in refused}
    assert {path: g.head(path) for path in heads} == heads
    assert g.status(repo.worktree) == "M  calc.py\n"
    assert states(store, name) == {edit: "pending"}


def test_pull_with_nothing_pending_writes_nothing(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    ref_before = g.rev_parse(store, g.review_ref(name))
    head = g.head(repo.worktree)

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert "no pending edits" in pulled.out
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert g.head(repo.worktree) == head


def test_a_withdrawn_edit_is_news_and_is_not_taken(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edit = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    version = coduck.version(repo.worktree)
    head = g.head(repo.worktree)

    withdrawn = server.act(name, "direct", "withdraw", edit=edit)
    news = coduck(repo.worktree, "review", "wait", "-s", version, "-t", "5")
    pulled = coduck(repo.worktree, "review", "pull")

    assert withdrawn.ok, withdrawn.body
    assert news.status == 0 and "withdrawn" in news.out
    assert pulled.status == 0, pulled.err
    assert g.head(repo.worktree) == head
    assert states(store, name) == {edit: "withdrawn"}
    assert [e["state"] for e in server.review(name)["edits"]] == ["withdrawn"]


def test_only_a_pending_edit_is_withdrawn(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    taken = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    coduck.ok(repo.worktree, "review", "pull")
    ref_before = g.rev_parse(store, g.review_ref(name))

    statuses = [
        server.act(name, mode, "withdraw", edit=eid).status
        for mode in ("direct", "scratch")
        for eid in (taken, "0123abcd", "../edits")
    ]

    assert statuses == [409, 404, 400, 409, 404, 400]
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert server.drafts(name) == []


def test_a_drafted_withdraw_of_an_edit_taken_meanwhile_refuses_the_post_all_with_its_words(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    taken = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    server.act_ok(name, "scratch", "withdraw", edit=taken)
    coduck.ok(repo.worktree, "review", "pull")
    pending = pending_edit(server, repo, name, "calc.py", g.CALC_ON_BRANCH.replace("return a + b", "return sum((a, b))"))
    server.act_ok(name, "scratch", "withdraw", edit=pending)
    ref_before = g.rev_parse(store, g.review_ref(name))
    drafts = server.drafts(name)

    assert states(store, name) == {taken: "taken", pending: "pending"}
    posted = server.post_all(name, "comment")

    # Rule 370: a Post all lands as a whole or not at all, and a withdraw of an edit taken in is held by its row.
    assert (posted.status, posted.json["error"]) == (409, f"edit {taken} was taken in meanwhile")
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert states(store, name) == {taken: "taken", pending: "pending"}
    assert server.drafts(name) == drafts


def test_apply_on_a_thread_that_moved_edits_the_head_where_the_thread_sits_now(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    written_on = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=written_on, body="```suggestion\nIt fails loudly.\n```")
    head = g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")
    assert server.thread(name, tid)["position"] == {"startLine": 22, "endLine": 23}

    applied = server.act(name, "direct", "apply", thread=tid, message=0)

    assert applied.ok, applied.body
    review = g.read_review(store, name)
    (edit,) = review.edits
    assert applied.json["edit"] == edit
    assert review.edits[edit]["commit"] == head
    assert patched_lines(repo, head, review.patches[edit], "doc.md")[21:23] == ["It fails loudly.", ""]
    coduck.ok(repo.worktree, "review", "pull")
    lines = in_worktree(repo, "doc.md").split("\n")
    assert lines[0] == "A new first line."
    assert lines[21:23] == ["It fails loudly.", ""]


def test_apply_replaces_a_last_line_without_a_newline_and_removes_lines_for_an_empty_suggestion(repo, coduck, server, isolated, note):
    g.commit_files(repo.worktree, {"bare.txt": "one\ntwo\nthree"}, "Add a file without a final newline")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    last = server.new_thread(name, path="bare.txt", side="new", lines=(3, 3), commit=head, body="```suggestion\nTHREE\n```")
    middle = server.new_thread(name, path="bare.txt", side="new", lines=(2, 2), commit=head, body="Drop it.\n\n```suggestion\n```")

    for tid in (last, middle):
        server.act_ok(name, "direct", "apply", thread=tid, message=0)

    review = g.read_review(store, name)
    patched = sorted((g.apply_patch(repo.root, head, patch, "bare.txt") for patch in review.patches.values()), key=str)
    assert patched == ["one\nthree", "one\ntwo\nTHREE"]


def test_apply_is_refused_where_no_one_suggestion_fits(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    base = g.merge_base(repo.root, "main", "feature")
    block = "```suggestion\nNew words.\n```"
    threads = {
        "outdated": server.new_thread(name, path="doc.md", side="new", lines=(17, 17), commit=head, body=f"Outdated.\n\n{block}"),
        "old side": server.new_thread(name, path="doc.md", side="old", lines=(16, 16), commit=base, body=f"Removed.\n\n{block}"),
        "description": server.new_thread(name, path=None, side="new", lines=(1, 1), blob=server.review(name)["descriptionBlob"], body=f"Retitle.\n\n{block}"),
        "plain": server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body="No suggestion."),
        "two": server.new_thread(name, path="calc.py", side="new", lines=(12, 12), commit=head, body=f"{block}\n\n{block}"),
        "same": server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="```suggestion\ndelta\n```"),
    }
    # The branch rewritten, which no turn of the server records (rule 354), so that nothing but the applies could move
    # the review's ref.
    g.replace_last_commit(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "Reworded by the agent.")}, "Reword")
    ref_before = g.rev_parse(store, g.review_ref(name))

    statuses = {kind: server.act(name, "direct", "apply", thread=tid, message=0).status for kind, tid in threads.items()}
    statuses |= {
        "the conversation": server.act(name, "direct", "apply", thread="conversation", message=0).status,
        "an unknown thread": server.act(name, "direct", "apply", thread="0123abcd", message=0).status,
        "a message past the last": server.act(name, "scratch", "apply", thread=threads["plain"], message=1).status,
    }
    statuses |= {f"message {value!r}": server.act(name, "scratch", "apply", thread=threads["plain"], message=value).status for value in (True, -1, "0", 0.0)}

    assert statuses == {
        "outdated": 400,
        "old side": 400,
        "description": 400,
        "plain": 400,
        "two": 400,
        "same": 400,
        "the conversation": 400,
        "an unknown thread": 404,
        "a message past the last": 404,
        "message True": 400,
        "message -1": 400,
        "message '0'": 400,
        "message 0.0": 400,
    }
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert server.drafts(name) == []


def test_a_drafted_apply_reaches_git_at_post_all_with_its_edit(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body="```suggestion\n    return sum(values) / max(len(values), 1)\n```")
    ref_before = g.rev_parse(store, g.review_ref(name))

    drafted = server.act(name, "scratch", "apply", thread=tid, message=0)

    assert drafted.ok, drafted.body
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert [(d["kind"], d["thread"], d["message"]) for d in server.drafts(name)] == [("apply", tid, 0)]
    server.post_all(name, "comment").expect_ok()
    review = g.read_review(store, name)
    assert g.commit_info(store, g.review_ref(name)).parents == [ref_before]
    assert [e["type"] for e in review.threads[tid]] == ["open", "message", "apply"]
    (edit,) = review.edits.values()
    assert (edit["path"], edit["state"], edit["commit"]) == ("calc.py", "pending", head)


def test_apply_and_withdraw_are_refused_on_a_finished_review(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="```suggestion\nDELTA\n```")
    edit = pending_edit(server, repo, name, "calc.py", g.CALC_ON_BRANCH.replace("return a + b", "return sum((a, b))"))
    server.done(name).expect_ok()
    ref_before = g.rev_parse(store, g.review_ref(name))

    statuses = [
        server.act(name, "direct", "apply", thread=tid, message=0).status,
        server.act(name, "direct", "withdraw", edit=edit).status,
        server.act(name, "direct", "thread", anchor=Server.anchor("notes.txt", "new", (1, 1), head), body="Late.").status,
    ]
    pulled = coduck(repo.worktree, "review", "pull")

    assert statuses == [409, 409, 409]
    assert pulled.status == 1 and pulled.err.strip()
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert g.head(repo.worktree) == head


def test_taking_an_edit_no_longer_pending_adds_no_commit(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edit = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    server.act_ok(name, "direct", "withdraw", edit=edit)
    ref_before = g.rev_parse(store, g.review_ref(name))

    ends = review.take(review.place_of(name), common.Writer(AGENT, common.AGENT), edit)

    assert ends == "withdrawn"
    assert g.rev_parse(store, g.review_ref(name)) == ref_before
    assert states(store, name) == {edit: "withdrawn"}


def test_a_suggestion_is_applied_once(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="```suggestion\nDELTA\n```")
    other = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body="```suggestion\n    return 0\n```")

    first = server.act(name, "direct", "apply", thread=tid, message=0)
    again = server.act(name, "direct", "apply", thread=tid, message=0)
    drafted = [server.act(name, "scratch", "apply", thread=other, message=0) for _ in range(2)]

    # Rule 369: the second apply is nothing, which is no refusal and makes no second edit.
    assert (first.status, again.status) == (200, 200)
    assert again.json["version"] == first.json["version"]
    assert len(g.read_review(store, name).edits) == 1
    assert [d.status for d in drafted] == [200, 200]
    assert drafted[1].json["replaced"] == drafted[0].json["id"]
    assert [d["id"] for d in server.drafts(name)] == [drafted[1].json["id"]]


def test_pull_takes_edits_in_whatever_signing_the_repo_asks_for(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    first = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    head = g.head(repo.worktree)
    for git_dir in (repo.root, store):
        g.git(git_dir, "config", "commit.gpgSign", "true")
        g.git(git_dir, "config", "gpg.program", "false")

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert g.head(repo.worktree) == head
    assert in_worktree(repo, "notes.txt") == g.NOTES_ON_BRANCH + "epsilon\n"
    assert states(store, name) == {first: "taken"}


def test_pull_says_so_when_an_edit_is_withdrawn_while_it_is_taken_in(repo, coduck, server, isolated, note, monkeypatch):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edit = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    real = coduck_git.apply_three_way

    def withdrawn_meanwhile(*args, **kwargs):
        applied = real(*args, **kwargs)
        review.act(review.place_of(name), common.Writer(REVIEWER, common.REVIEWER), "withdraw", {"kind": "withdraw", "edit": edit})
        return applied

    monkeypatch.setattr(coduck_git, "apply_three_way", withdrawn_meanwhile)

    (outcome,) = review.pull(review.place_of(name), repo.worktree, common.Writer(AGENT, common.AGENT))

    assert (outcome["outcome"], outcome["state"]) == ("taken", "withdrawn")
    assert in_worktree(repo, "notes.txt") == g.NOTES_ON_BRANCH + "epsilon\n"
    assert states(store, name) == {edit: "withdrawn"}


def test_post_all_applies_no_suggestion_applied_since_it_was_drafted(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="```suggestion\nDELTA\n```")
    server.act_ok(name, "scratch", "apply", thread=tid, message=0)
    server.act_ok(name, "direct", "apply", thread=tid, message=0)

    server.post_all(name, "comment").expect_ok()

    review_tree = g.read_review(store, name)
    assert len(review_tree.edits) == 1
    assert [e["type"] for e in review_tree.threads[tid]].count("apply") == 1


@pytest.mark.parametrize(("data", "kept"), [("one\ntwo", "one\n"), ("one\r\ntwo", "one\r\n"), ("one\ntwo\n", "one\n")])
def test_removing_the_last_line_keeps_the_line_before_it_as_it_was(repo, coduck, server, note, data, kept):
    g.commit_files(repo.worktree, {"bare.txt": "placeholder\n"}, "Add a file")
    (repo.worktree / "bare.txt").write_bytes(data.encode())
    g.git(repo.worktree, "add", "bare.txt")
    g.commit_staged(repo.worktree, "Give the file its bytes")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="bare.txt", side="new", lines=(2, 2), commit=g.head(repo.worktree), body="Drop it.\n\n```suggestion\n```")

    current = review.load(review.place_of(name))
    edit = review.suggested_edit(review.place_of(name), current, current.files, {"thread": tid, "message": 0})

    assert edit["text"] == kept


def test_pull_takes_edits_in_the_order_they_were_made_whatever_their_ids(repo, coduck, isolated, note, monkeypatch):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    ids = iter(["ffffffff", "00000000"])
    monkeypatch.setattr(review, "fresh_id", lambda taken: next(ids))
    monkeypatch.setattr(common, "now", lambda: "2026-11-19T12:00:00+00:00")
    edits = {
        "doc.md": g.DOC_ON_BRANCH.replace("The last paragraph ends the guide.", "Eva's last words."),
        "calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return sum((a, b))"),
    }
    for path, text in edits.items():
        review.act(review.place_of(name), common.Writer(REVIEWER, common.REVIEWER), "edit", {"kind": "edit", "path": path, "commit": head, "text": text})
    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace("The last paragraph ends the guide.", "The agent's last words.")}, "Reword")

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 1
    assert states(store, name) == {"ffffffff": "taken", "00000000": "pending"}
    assert [e["seq"] for e in sorted(g.read_review(store, name).edits.values(), key=lambda e: e["path"])] == [2, 1]


@pytest.mark.parametrize("operation", ["MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer"])
def test_pull_refuses_while_another_git_operation_is_in_progress(repo, coduck, server, isolated, note, operation):
    g.create_branch(repo.root, "other", "main")
    g.commit_on_main(repo, {"other.txt": "other\n"}, "Add a file on another branch", branch="other")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edit = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    head = g.head(repo.worktree)
    marker = g.own_git_dir(repo.worktree) / operation
    if operation == "MERGE_HEAD":
        g.start_merge(repo.worktree, "other")
    elif operation in ("CHERRY_PICK_HEAD", "REVERT_HEAD"):
        marker.write_text(head + "\n")
    else:
        marker.mkdir()
    assert g.status(repo.worktree) == ""

    refused = coduck(repo.worktree, "review", "pull")

    assert refused.status == 1 and operation in refused.err
    assert marker.exists()
    assert g.head(repo.worktree) == head
    assert states(store, name) == {edit: "pending"}


@pytest.mark.parametrize("then", ["commit", "discard"])
def test_a_pull_interrupted_before_it_marks_the_edit_taken_is_finished_by_the_next_pull(repo, coduck, server, isolated, note, monkeypatch, then):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edit = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    head = g.head(repo.worktree)
    real = review.take

    def interrupted(*args, **kwargs) -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr(review, "take", interrupted)
    with pytest.raises(KeyboardInterrupt):
        review.pull(review.place_of(name), repo.worktree, common.Writer(AGENT, common.AGENT))
    monkeypatch.setattr(review, "take", real)
    assert g.status(repo.worktree) == "M  notes.txt\n"
    assert states(store, name) == {edit: "pending"}

    if then == "commit":
        own = g.commit_staged(repo.worktree, "Commit what the pull staged")
    else:
        g.discard_changes(repo.worktree, "notes.txt")
    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert states(store, name) == {edit: "taken"}
    assert in_worktree(repo, "notes.txt") == g.NOTES_ON_BRANCH + "epsilon\n"
    assert g.head(repo.worktree) == (own if then == "commit" else head)
    assert g.status(repo.worktree) == ("" if then == "commit" else "M  notes.txt\n")


@pytest.mark.parametrize("mode", ["direct", "scratch"])
def test_a_thread_that_followed_its_lines_through_a_rebase_can_be_applied(repo, coduck, server, isolated, note, mode):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    written_on = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=written_on, body="```suggestion\nIt fails loudly.\n```")
    g.commit_on_main(repo, {"doc.md": g.DOC.replace("# Field guide\n", "# The field guide\n\nVersion two.\n")}, "Retitle the guide")
    rebased = g.rebase(repo.worktree, "main")
    assert server.thread(name, tid)["position"] == {"startLine": 23, "endLine": 24}

    applied = server.act(name, mode, "apply", thread=tid, message=0)
    if mode == "scratch":
        server.post_all(name, "comment").expect_ok()

    assert applied.ok, applied.body
    review = g.read_review(store, name)
    (edit,) = review.edits.values()
    assert (edit["commit"], edit["state"]) == (rebased, "pending")
    (patch,) = review.patches.values()
    assert patched_lines(repo, rebased, patch, "doc.md")[:4] == ["# The field guide", "", "Version two.", ""]
    assert patched_lines(repo, rebased, patch, "doc.md")[22:24] == ["It fails loudly.", ""]
    assert [e["type"] for e in review.threads[tid]][-1] == "apply"


def test_a_drafted_apply_posts_the_edit_it_made_when_it_was_drafted(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    written_on = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=written_on, body="```suggestion\nIt fails loudly.\n```")
    server.act_ok(name, "scratch", "apply", thread=tid, message=0)
    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace("and exits with a status", "and exits, with a status")}, "Reword a line")
    assert server.thread(name, tid)["outdated"] is True

    server.post_all(name, "comment").expect_ok()

    review = g.read_review(store, name)
    (edit,) = review.edits.values()
    (patch,) = review.patches.values()
    assert edit["commit"] == written_on
    assert patched_lines(repo, written_on, patch, "doc.md")[20:22] == ["It fails loudly.", ""]


def test_drafts_post_after_the_commit_they_were_made_on_is_pruned(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    written_on = g.head(repo.worktree)
    suggested = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=written_on, body="```suggestion\n    return 0\n```")
    server.act_ok(name, "scratch", "thread", anchor=Server.anchor("doc.md", "new", TROUBLESHOOTING, written_on), body="A drafted thread.")
    server.act_ok(name, "scratch", "edit", path="notes.txt", commit=written_on, text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.act_ok(name, "scratch", "apply", thread=suggested, message=0)
    g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Edit the guide, the calculator and the notes, and add a file")
    g.prune_unreachable(repo.root)
    assert (g.has_object(repo.root, written_on), g.has_object(store, written_on)) == (False, False)

    posted = server.post_all(name, "comment")

    assert posted.ok, posted.body
    review = g.read_review(store, name)
    tid = review.thread_with("A drafted thread.")
    assert (review.threads[tid][0]["anchor"]["commit"], review.threads[tid][0]["lines"]) == (written_on, g.DOC_ON_BRANCH.splitlines()[20:22])
    assert server.thread(name, tid)["outdated"] is True
    assert sorted((e["path"], e["commit"], e["state"]) for e in review.edits.values()) == [("calc.py", written_on, "pending"), ("notes.txt", written_on, "pending")]
    assert {review.files[f"edits/{eid}.base"] for eid in review.edits} == {g.CALC_ON_BRANCH, g.NOTES_ON_BRANCH}
    coduck.ok(repo.worktree, "review", "pull")
    assert in_worktree(repo, "notes.txt") == g.NOTES_ON_BRANCH + "epsilon\n"
    assert in_worktree(repo, "calc.py").split("\n")[12] == "    return 0"
    assert server.drafts(name) == []


@pytest.mark.parametrize(("old", "new"), [("alpha\n", "alpha"), ("alpha", "alpha\n"), ("a\rb\nc\n", "a\rB\nc\n"), ("one\ntwo\u2028three\nfour\n", "one\nTWO\u2028three\nfour\n")])
def test_a_drafted_edit_shows_its_change_as_git_would(repo, coduck, server, note, old, new):
    g.commit_files(repo.worktree, {"plain.txt": "placeholder\n"}, "Add a file")
    (repo.worktree / "plain.txt").write_bytes(old.encode())
    g.git(repo.worktree, "add", "plain.txt")
    head = g.commit_staged(repo.worktree, "Give the file its bytes")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    server.act_ok(name, "scratch", "edit", path="plain.txt", commit=head, text=new)
    (drafted,) = server.drafts(name)
    server.post_all(name, "comment").expect_ok()
    (posted,) = [e["patch"] for e in server.review(name)["edits"]]

    def hunks(patch: str) -> str:
        return patch[patch.index("@@") :]

    assert hunks(drafted["patch"]) == hunks(posted)
