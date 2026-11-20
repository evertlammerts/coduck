"""Rule 7, merging; and the rule on writes to a finished review."""

from pathlib import Path

import gitfixtures as g
from conftest import REVIEWER, Server

TROUBLESHOOTING = (21, 22)


def test_merge_writes_a_merge_commit_titled_by_the_review(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    main_before = g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    branch = g.rev_parse(repo.root, "feature")
    expected_tree = g.merge_tree(repo.root, "main", "feature")
    worktrees_before = g.worktrees(repo.root)

    merged = server.merge(repo.name, 1)

    assert merged.ok, merged.body
    commit = g.commit_info(repo.root, "main")
    assert commit.parents == [main_before, branch]
    assert commit.message.strip() == g.TITLE
    assert commit.tree == expected_tree
    assert g.worktrees(repo.root) == worktrees_before
    assert g.status(repo.root) == ""


def test_merge_needs_no_approval(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Not approving yet.")
    server.post_all(repo.name, 1, "comment").expect_ok()
    main_before = g.rev_parse(repo.root, "main")
    branch = g.rev_parse(repo.root, "feature")

    merged = server.merge(repo.name, 1)

    assert merged.ok, merged.body
    assert g.commit_info(repo.root, "main").parents == [main_before, branch]
    assert g.read_review(repo.root, 1).review["state"] == "merged"


def test_merge_refused_on_clash(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    main_before = g.commit_on_main(repo, {"doc.md": g.DOC.replace("in a worktree.", "in a fresh worktree.")}, "Say fresh")
    branch = g.rev_parse(repo.root, "feature")
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    merged = server.merge(repo.name, 1)

    assert merged.status == 409, merged.status
    assert g.rev_parse(repo.root, "main") == main_before
    assert g.rev_parse(repo.root, "feature") == branch
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    assert g.read_review(repo.root, 1).review["state"] == "open"


def test_merge_refused_when_base_is_checked_out(repo, redline, server, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    main_before = g.rev_parse(repo.root, "main")
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    g.switch(repo.root, "main")
    in_main_worktree = server.merge(repo.name, 1)
    g.detach(repo.root)
    linked = g.checkout_worktree(repo, tmp_path / "main-checkout", "main")
    in_linked_worktree = server.merge(repo.name, 1)

    assert in_main_worktree.status == 409, in_main_worktree.status
    assert in_linked_worktree.status == 409, in_linked_worktree.status
    assert g.rev_parse(repo.root, "main") == main_before
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before
    assert (linked / "doc.md").read_text() == g.DOC

    g.remove_worktree(repo, linked)
    merged = server.merge(repo.name, 1)

    assert merged.ok, merged.body
    assert g.rev_parse(repo.root, "main") != main_before


def test_merge_refused_while_edits_are_pending(repo, redline, server, note):
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second, "open", note("# Add an unrelated file\n"))
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.act_ok(repo.name, 2, "direct", "edit", path="extra.txt", commit=g.head(second), text="more\n")
    (withdrawn,) = [e["id"] for e in server.review(repo.name, 2)["edits"]]
    main_before = g.rev_parse(repo.root, "main")
    refs_before = {n: g.rev_parse(repo.root, f"refs/redline/{n}") for n in (1, 2)}

    refused = [server.merge(repo.name, n) for n in (1, 2)]

    assert [r.status for r in refused] == [409, 409]
    assert g.rev_parse(repo.root, "main") == main_before
    assert {n: g.rev_parse(repo.root, f"refs/redline/{n}") for n in (1, 2)} == refs_before
    assert [g.read_review(repo.root, n).review["state"] for n in (1, 2)] == ["open", "open"]

    redline.ok(repo.worktree, "pull")
    g.commit_staged(repo.worktree, f"[{REVIEWER}] Add a fifth note")
    server.act_ok(repo.name, 2, "direct", "withdraw", edit=withdrawn)
    after_pull = server.merge(repo.name, 1)
    after_withdraw = server.merge(repo.name, 2)

    assert after_pull.ok, after_pull.body
    assert after_withdraw.ok, after_withdraw.body
    assert g.commit_info(repo.root, "main").parents[1] == g.rev_parse(repo.root, "second")
    assert g.commit_info(repo.root, "main~1").parents[1] == g.rev_parse(repo.root, "feature")
    assert [g.read_review(repo.root, n).review["state"] for n in (1, 2)] == ["merged", "merged"]


def test_merge_refused_when_the_base_is_a_remote_tracking_branch(repo, redline, server, note):
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    redline.ok(repo.worktree, "open", "-b", "origin/main", note(g.DESCRIPTION))
    refs_before = g.refs(repo.root)

    refused = server.merge(repo.name, 1)

    assert refused.status == 409, refused.status
    assert g.refs(repo.root) == refs_before
    assert g.read_review(repo.root, 1).review["state"] == "open"

    redline.ok(repo.worktree, "base", "main")
    merged = server.merge(repo.name, 1)

    assert merged.ok, merged.body
    assert g.commit_info(repo.root, "main").parents == [refs_before["refs/heads/main"], g.rev_parse(repo.root, "feature")]
    assert g.rev_parse(repo.root, "refs/remotes/origin/main") == refs_before["refs/remotes/origin/main"]
    assert g.read_review(repo.root, 1).review["state"] == "merged"


def test_merge_leaves_the_branch_and_marks_the_review_merged(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    branch = g.rev_parse(repo.root, "feature")
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    merged = server.merge(repo.name, 1)

    assert merged.ok, merged.body
    assert g.rev_parse(repo.root, "feature") == branch
    assert g.worktrees(repo.root)[repo.worktree.resolve()] == "refs/heads/feature"
    assert g.status(repo.worktree) == ""
    assert g.commit_info(repo.root, "refs/redline/1").parents == [ref_before]
    review = g.read_review(repo.root, 1)
    assert review.review["state"] == "merged"
    assert review.review["mergeCommit"] == g.rev_parse(repo.root, "main")
    assert server.review(repo.name, 1)["review"]["state"] == "merged"


def finished_reviews(repo, redline, server, note) -> dict[int, tuple[str, str, Path]]:
    """Review 1 merged and review 2 closed, each with an open thread made before it finished.

    Returns, per review, that thread, the head of the review's branch and the branch's worktree.
    """
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second, "open", note("# Add an unrelated file\n"))
    worktrees = {1: repo.worktree, 2: second}
    heads = {number: g.head(path) for number, path in worktrees.items()}
    threads = {
        1: server.new_thread(
            repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=heads[1],
            body="Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```",
        ),
        2: server.new_thread(
            repo.name, 2, path="extra.txt", side="new", lines=(1, 1), commit=heads[2],
            body="Better:\n\n```suggestion\nmore\n```",
        ),
    }
    server.merge(repo.name, 1).expect_ok()
    server.close(repo.name, 2).expect_ok()
    return {number: (threads[number], heads[number], worktrees[number]) for number in (1, 2)}


def test_finished_review_takes_messages(repo, redline, server, note):
    finished = finished_reviews(repo, redline, server, note)

    for number, (tid, _, worktree) in finished.items():
        in_thread = server.act(repo.name, number, "direct", "reply", thread=tid, body=f"A late thought on review {number}.")
        in_conversation = server.act(repo.name, number, "direct", "reply", thread="conversation", body=f"Thanks for review {number}.")
        agent_in_thread = redline(worktree, "reply", "-r", number, tid, note(f"The agent's late answer on review {number}."))
        agent_in_conversation = redline(worktree, "reply", "-r", number, "conversation", note(f"The agent's thanks on review {number}."))

        assert in_thread.ok, in_thread.body
        assert in_conversation.ok, in_conversation.body
        assert agent_in_thread.status == 0, agent_in_thread.err
        assert agent_in_conversation.status == 0, agent_in_conversation.err
        review = g.read_review(repo.root, number)
        assert review.messages(tid)[-2:] == [f"A late thought on review {number}.", f"The agent's late answer on review {number}."]
        assert review.messages("conversation")[-2:] == [f"Thanks for review {number}.", f"The agent's thanks on review {number}."]
        assert review.review["state"] in {"merged", "closed"}


def test_finished_review_refuses_other_writes(repo, redline, server, note):
    finished = finished_reviews(repo, redline, server, note)

    for number, (tid, head, worktree) in finished.items():
        ref_before = g.rev_parse(repo.root, f"refs/redline/{number}")
        refused = {
            "thread": server.act(repo.name, number, "direct", "thread", anchor=Server.anchor("calc.py", "new", (2, 2), head), body="Too late."),
            "resolve": server.act(repo.name, number, "direct", "resolve", thread=tid),
            "apply": server.act(repo.name, number, "direct", "apply", thread=tid, message=0),
            "edit": server.act(repo.name, number, "direct", "edit", path="notes.txt", commit=head, text="late\n"),
            "describe": server.act(repo.name, number, "direct", "describe", text="# Too late\n"),
            "draft": server.act(repo.name, number, "scratch", "reply", thread="conversation", body="A draft, too late."),
            "post": server.post_all(repo.name, number, "approve", summary="Too late."),
            "merge": server.merge(repo.name, number),
            "close": server.close(repo.name, number),
        }
        by_command = {
            "describe": redline(worktree, "describe", "-r", number, note("# Too late\n")),
            "resolve": redline(worktree, "resolve", "-r", number, tid),
            "comment": redline(worktree, "comment", "-r", number, "calc.py:2", note("Too late.")),
            "close": redline(worktree, "close", "-r", number),
        }

        assert {kind: resp.status for kind, resp in refused.items() if resp.status != 409} == {}, number
        assert {kind: r.status for kind, r in by_command.items() if r.status != 1 or not r.err.strip()} == {}, number
        assert g.rev_parse(repo.root, f"refs/redline/{number}") == ref_before
        assert server.drafts(repo.name, number) == []
