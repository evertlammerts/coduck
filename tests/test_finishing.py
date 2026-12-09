"""Marking a review done, and writes that race it."""

import threading
import time

import pytest

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from coduck import actions, common, review
from coduck import git as coduck_git
from conftest import REVIEWER, rival_git


def test_done_is_made_again_when_a_rival_moves_the_review_first(repo, coduck, start_server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head, start = g.head(repo.worktree), g.commit_of(repo.root, "main")
    env, marker = rival_git(tmp_path, repo.worktree, "review", "reply", "-r", name, "conversation", note("The rival's last word."))
    server = start_server(env)

    marked = server.done(name)

    assert marked.ok, marked.body
    assert marker.exists()
    review_tree = g.read_review(store, name)
    assert (review_tree.review["state"], "note" in review_tree.review) == ("done", False)
    assert (review_tree.review["doneBase"], review_tree.review["doneHead"]) == (start, head)
    assert review_tree.messages("conversation") == ["The rival's last word."]
    assert "rival-agent" in g.commit_info(store, f"{g.review_ref(name)}~1").message


def test_a_write_racing_done_lands_nowhere(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    env, marker = rival_git(tmp_path, repo.worktree, "review", "done", "-r", name)

    described = coduck(repo.worktree, "review", "text", note("# Too late\n"), env=env)

    assert marker.exists()
    assert described.status == 1 and "done" in described.err
    ended = g.read_review(store, name)
    assert (ended.review["state"], ended.description) == ("done", g.DESCRIPTION)
    assert "rival-agent" in g.commit_info(store, g.review_ref(name)).message


def ending(current: review.Snapshot) -> dict[str, bytes]:
    return {"review.json": review.dump(current.review | {"state": "done", "finished": common.now(), "doneBase": None, "doneHead": None})}


def test_post_all_checks_the_state_again_when_a_rival_moved_the_review(repo, coduck, isolated, note, monkeypatch):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    real = coduck_git.update_ref
    rivals: list[str] = []

    def rival_first(*args, **kwargs) -> None:
        if not rivals:
            rivals.append("running")
            rivals[0] = review.update(review.place_of(name), common.Writer("rival-agent", common.AGENT), "done", ending)
        real(*args, **kwargs)

    monkeypatch.setattr(coduck_git, "update_ref", rival_first)

    with pytest.raises(common.Refused, match="done"):
        review.post_all(review.place_of(name), common.Writer(REVIEWER, common.REVIEWER), "approve", None, showed=st.approval_over(name))

    assert rivals == [g.version_of(store, g.review_ref(name))]
    assert "conversation" not in g.read_review(store, name).threads


def test_a_draft_waiting_for_the_lock_is_refused_once_the_review_is_finished(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    answers = []
    # The one lock of rule 382, taken as every writer takes it, so that the done this test writes under it nests.
    with actions.locked():
        sender = threading.Thread(target=lambda: answers.append(server.act(name, "scratch", "reply", thread="conversation", body="Waited for the lock.")))
        sender.start()
        time.sleep(1)
        review.done(review.place_of(name), common.Writer("rival-agent", common.AGENT))
    sender.join(timeout=30)

    assert [a.status for a in answers] == [409]
    assert server.drafts(name) == []
