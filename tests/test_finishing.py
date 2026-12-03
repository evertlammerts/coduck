"""Marking a review done, and writes that race it."""

import fcntl
import threading
import time

import pytest

import gitfixtures as g
from coduck import common, review
from coduck import git as coduck_git
from conftest import REVIEWER, rival_git


def test_done_is_made_again_when_a_rival_moves_the_review_first(repo, coduck, start_server, note, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head, start = g.head(repo.worktree), g.commit_of(repo.root, "main")
    env, marker = rival_git(tmp_path, repo.worktree, "reply", "-r", "1", "conversation", note("The rival's last word."))
    server = start_server(env)

    marked = server.done(repo.name, 1)

    assert marked.ok, marked.body
    assert marker.exists()
    review_tree = g.read_review(repo.root, 1)
    assert (review_tree.review["state"], "note" in review_tree.review) == ("done", False)
    assert (review_tree.review["doneBase"], review_tree.review["doneHead"]) == (start, head)
    assert review_tree.messages("conversation") == ["The rival's last word."]
    assert "rival-agent" in g.commit_info(repo.root, "refs/coduck/1~1").message


def test_a_write_racing_done_lands_nowhere(repo, coduck, note, tmp_path):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    env, marker = rival_git(tmp_path, repo.worktree, "done", "-r", "1")

    described = coduck(repo.worktree, "describe", note("# Too late\n"), env=env)

    assert marker.exists()
    assert described.status == 1 and "done" in described.err
    ended = g.read_review(repo.root, 1)
    assert (ended.review["state"], ended.description) == ("done", g.DESCRIPTION)
    assert "rival-agent" in g.commit_info(repo.root, "refs/coduck/1").message


def ending(current: review.Snapshot) -> dict[str, bytes]:
    return {"review.json": review.dump(current.review | {"state": "done", "finished": common.now(), "doneBase": None, "doneHead": None})}


def test_post_all_checks_the_state_again_when_a_rival_moved_the_review(repo, coduck, note, monkeypatch):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    git_dir = repo.git_dir.resolve()
    real = coduck_git.update_ref
    rivals: list[str] = []

    def rival_first(*args, **kwargs) -> None:
        if not rivals:
            rivals.append("running")
            rivals[0] = review.update(review.place_of(git_dir, 1), common.Writer("rival-agent", common.AGENT), "done", ending)
        real(*args, **kwargs)

    monkeypatch.setattr(coduck_git, "update_ref", rival_first)

    with pytest.raises(common.Refused, match="done"):
        review.post_all(review.place_of(git_dir, 1), common.Writer(REVIEWER, common.REVIEWER), "approve", None)

    assert rivals == [g.rev_parse(repo.root, "refs/coduck/1")]
    assert "conversation" not in g.read_review(repo.root, 1).threads


def test_a_draft_waiting_for_the_drafts_lock_is_refused_once_the_review_is_finished(repo, coduck, server, note, isolated):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    lock = isolated.state / "coduck" / "drafts.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    answers = []
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        sender = threading.Thread(target=lambda: answers.append(server.act(repo.name, 1, "scratch", "reply", thread="conversation", body="Waited for the lock.")))
        sender.start()
        time.sleep(1)
        review.update(review.place_of(repo.git_dir.resolve(), 1), common.Writer("rival-agent", common.AGENT), "done", ending)
    sender.join(timeout=30)

    assert [a.status for a in answers] == [409]
    assert server.drafts(repo.name, 1) == []
