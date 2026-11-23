"""Merging and closing a review, writes that race them, and what a finished review shows."""

import fcntl
import subprocess
import threading
import time

import pytest

import gitfixtures as g
from conftest import NAMES, REVIEWER, WEBUSER, git_config, rival_git
from redline import git as redline_git
from redline import review


def test_a_merged_review_shows_its_changes_after_its_branch_moves_on_and_is_deleted(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="A fourth note.")
    before = server.review(repo.name, 1)
    server.merge(repo.name, 1).expect_ok()
    g.commit_files(repo.worktree, {"notes.txt": "rewritten\n"}, "Go on after the merge")

    moved_on = server.review(repo.name, 1)
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    deleted = server.review(repo.name, 1)

    record = g.read_review(repo.root, 1).review
    assert (record["mergedHead"], record["mergedBase"]) == (head, before["mergeBase"])
    for view in (moved_on, deleted):
        assert (view["head"], view["mergeBase"]) == (head, before["mergeBase"])
        assert view["files"] == before["files"]
        assert [t["position"] for t in view["threads"] if t["id"] == tid] == [{"startLine": 4, "endLine": 4}]
    shown = server.get(f"/api/reviews/{repo.name}/1/file?path=notes.txt")
    assert shown.status == 200, shown.body
    assert shown.json["newText"] == g.NOTES_ON_BRANCH
    assert redline(repo.root, "show", "-r", "1").status == 0


def test_a_merge_is_made_again_when_a_rival_moves_the_review_first(repo, redline, start_server, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    main_before = g.rev_parse(repo.root, "main")
    branch = g.head(repo.worktree)
    env, marker = rival_git(tmp_path, repo.worktree, "reply", "-r", "1", "conversation", note("The rival's last word."))
    server = start_server(env)

    merged = server.merge(repo.name, 1)

    assert merged.ok, merged.body
    assert marker.exists()
    assert g.history(repo.root, "main")[1:] == [main_before]
    assert g.commit_info(repo.root, "main").parents == [main_before, branch]
    review_tree = g.read_review(repo.root, 1)
    assert review_tree.review["state"] == "merged"
    assert review_tree.messages("conversation") == ["The rival's last word."]
    assert "rival-agent" in g.commit_info(repo.root, "refs/redline/1~1").message


def test_a_write_racing_a_close_lands_nowhere(repo, redline, server, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    env, marker = rival_git(tmp_path, repo.worktree, "close", "-r", "1")

    described = redline(repo.worktree, "describe", note("# Too late\n"), env=env)

    assert marker.exists()
    assert described.status == 1 and "closed" in described.err
    closed = g.read_review(repo.root, 1)
    assert (closed.review["state"], closed.description) == ("closed", g.DESCRIPTION)
    assert "rival-agent" in g.commit_info(repo.root, "refs/redline/1").message


def closing(current: review.Snapshot) -> dict[str, bytes]:
    return {"review.json": review.dump(current.review | {"state": "closed"})}


def test_post_all_checks_the_state_again_when_a_rival_moved_the_review(repo, redline, note, monkeypatch):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    git_dir = repo.git_dir.resolve()
    real = redline_git.update_ref
    rivals: list[str] = []

    def rival_first(*args, **kwargs) -> None:
        if not rivals:
            rivals.append("running")
            rivals[0] = review.update(git_dir, 1, "rival-agent", "close", closing)
        real(*args, **kwargs)

    monkeypatch.setattr(redline_git, "update_ref", rival_first)

    with pytest.raises(review.Refused, match="closed"):
        review.post_all(git_dir, 1, REVIEWER, "approve", None)

    assert rivals == [g.rev_parse(repo.root, "refs/redline/1")]
    assert "conversation" not in g.read_review(repo.root, 1).threads


def test_a_draft_waiting_for_the_drafts_lock_is_refused_once_the_review_is_finished(repo, redline, server, note, isolated):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    lock = isolated.state / "redline" / "drafts.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    answers = []
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        sender = threading.Thread(target=lambda: answers.append(server.act(repo.name, 1, "scratch", "reply", thread="conversation", body="Waited for the lock.")))
        sender.start()
        time.sleep(1)
        review.update(repo.git_dir.resolve(), 1, "rival-agent", "close", closing)
    sender.join(timeout=30)

    assert [a.status for a in answers] == [409]
    assert server.drafts(repo.name, 1) == []


def test_merge_is_refused_without_its_branch_its_base_or_a_shared_history(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.orphan_branch(repo.worktree, "lone", {"own.txt": "own\n"}, "Start apart")
    redline.ok(repo.worktree, "open", note("# A branch of its own\n"))
    g.create_branch(repo.root, "to-delete", "main")
    third = g.branch_worktree(repo, "third", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(third, "open", "-b", "to-delete", note("# Merge into a base about to go\n"))
    g.delete_branch(repo.root, "to-delete")
    g.delete_branch(repo.root, "feature")
    refs_before = g.refs(repo.root)

    statuses = [server.merge(repo.name, n).status for n in (1, 2, 3)]

    assert statuses == [409, 409, 409]
    assert g.refs(repo.root) == refs_before
    assert [g.read_review(repo.root, n).review["state"] for n in (1, 2, 3)] == ["open", "open", "open"]


def test_merge_and_close_take_an_empty_object(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    statuses = [server.post(f"/api/reviews/{repo.name}/1/{finish}", body).status for finish in ("merge", "close") for body in ({"force": True}, [])]

    assert statuses == [400, 400, 400, 400]
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before


def test_the_merge_commit_has_the_configured_identity_and_is_signed_as_the_repo_says(repo, redline, start_server, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    key = tmp_path / "signing"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", str(key)], check=True, stdin=subprocess.DEVNULL)
    for name, value in (("gpg.format", "ssh"), ("user.signingkey", str(key)), ("commit.gpgsign", "true")):
        g.git(repo.root, "config", name, value)
    server = start_server(git_config(NAMES | {WEBUSER: "Ada Reviewer"}) | {"GIT_AUTHOR_NAME": "Env Author", "GIT_COMMITTER_NAME": "Env Committer"})

    server.merge(repo.name, 1).expect_ok()

    info = g.commit_info(repo.root, "main")
    assert (info.author_name, info.author_email, info.committer_name) == (g.OWNER_NAME, g.OWNER_EMAIL, g.OWNER_NAME)
    assert "\ngpgsig " in g.git(repo.root, "cat-file", "commit", "main")
    review_commit = g.commit_info(repo.root, "refs/redline/1")
    trailers = f"Head: {info.parents[1]}\nMerge-Base: {info.parents[0]}\n"
    assert (review_commit.author_name, review_commit.author_email, review_commit.committer_name, review_commit.message) == ("Ada Reviewer", "", "Ada Reviewer", f"merge by Ada Reviewer\n\n{trailers}")


def test_a_merge_with_only_an_identity_in_the_environment_is_refused(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.forget_identity(repo.root)
    main_before = g.rev_parse(repo.root, "main")
    ref_before = g.rev_parse(repo.root, "refs/redline/1")

    merged = server.merge(repo.name, 1)

    assert merged.status == 409, merged.body
    assert "no identity configured" in merged.json["error"]
    assert g.rev_parse(repo.root, "main") == main_before
    assert g.rev_parse(repo.root, "refs/redline/1") == ref_before


def test_a_merge_is_refused_when_git_would_have_to_guess_the_email(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.forget_identity(repo.root, "user.email")
    main_before = g.rev_parse(repo.root, "main")

    merged = server.merge(repo.name, 1)

    assert merged.status == 409, merged.body
    assert g.rev_parse(repo.root, "main") == main_before


def test_close_by_command_waits_for_evert_s_drafts_and_refuses_a_finished_review(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    draft = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Not posted yet.").json["id"]
    ref_before = g.rev_parse(repo.root, "refs/redline/1")
    main_before = g.rev_parse(repo.root, "main")

    with_drafts = redline(repo.worktree, "close")
    server.delete(f"/api/reviews/{repo.name}/1/drafts/{draft}").expect_ok()
    closed = redline(repo.worktree, "close")
    again = redline(repo.worktree, "close", "-r", "1")
    merged = server.merge(repo.name, 1)

    assert with_drafts.status == 1 and "drafts" in with_drafts.err
    assert closed.status == 0, closed.err
    assert again.status == 1 and again.err.strip()
    assert merged.status == 409
    assert g.commit_info(repo.root, "refs/redline/1").parents == [ref_before]
    assert g.read_review(repo.root, 1).review["state"] == "closed"
    assert g.rev_parse(repo.root, "main") == main_before
    assert REVIEWER not in g.commit_info(repo.root, "refs/redline/1").message
