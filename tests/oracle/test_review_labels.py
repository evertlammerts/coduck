"""Rule 119: a review's labels are in its record; review new -l gives them, coduck review add, coduck review remove and
the page add and take them out with an event labels; the product's labels are offered and any other is taken; a change
of labels is news for no one, ends no approval and moves the time of the review's last activity."""

import pytest

import gitfixtures as g
import statefixtures as sf
from conftest import AGENT, PRODUCT, REVIEWER

NAME = "1-coduck:feature"


def untimed(events: list[dict]) -> list[dict]:
    return [{k: v for k, v in e.items() if k != "at"} for e in events]


def test_open_l_gives_labels(repo, coduck, server, isolated, note):
    made = coduck(repo.worktree, "review", "new", "-l", "page", "-l", " backport ", "-l", "page", note(g.DESCRIPTION))
    store = sf.state_path(isolated)
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    without = coduck.opened(coduck(second, "review", "new", note("# Add an unrelated file\n")))

    assert sf.outcome(made) == (0, f"opened review {NAME} of {g.BRANCH} for product {PRODUCT}\n", "")
    assert g.read_review(store, NAME).review["labels"] == ["page", "backport"]
    assert "labels" not in g.read_review(store, without).review
    assert (server.review(NAME)["labels"], server.entry(NAME)["labels"], server.review(without)["labels"]) == (["page", "backport"], ["page", "backport"], [])
    assert "labels: page, backport" in coduck.ok(repo.worktree, "review", "show").out.split("\n")[:6]
    assert not any(line.startswith("labels:") for line in coduck.ok(second, "review", "show").out.split("\n")[:6])
    assert [e["type"] for events in g.read_review(store, NAME).threads.values() for e in events] == []


def test_label_adds_and_d_takes_out(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-l", "page", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)

    added = coduck(repo.worktree, "review", "add", "labels", "bug", "page", "slow page")
    unchanged_tip = g.commit_of(store, g.review_ref(name))
    again = coduck(tmp_path, "review", "add", "-r", name, "labels", "bug")
    tip_after_again = g.commit_of(store, g.review_ref(name))
    taken = coduck(repo.worktree, "review", "remove", "labels", "page")
    by_the_reviewer = server.labels(name, add=["idea"])
    out_by_the_reviewer = server.labels(name, remove=["bug", "slow page", "idea"])
    not_there = coduck(repo.worktree, "review", "remove", "labels", "idea")
    blank = server.labels(name, add=[" "])
    record = g.read_review(store, name)

    assert sf.outcome(added) == (0, f"labels of review {name}: page, bug, slow page\n", "")
    assert sf.outcome(again) == (0, f"labels of review {name}: page, bug, slow page\n", "")
    assert tip_after_again == unchanged_tip
    assert sf.outcome(taken) == (0, f"labels of review {name}: bug, slow page\n", "")
    assert (by_the_reviewer.status, by_the_reviewer.json["labels"]) == (200, ["bug", "slow page", "idea"])
    assert (out_by_the_reviewer.status, out_by_the_reviewer.json) == (200, {"version": g.version_of(store, record.commit), "labels": []})
    assert sf.outcome(not_there) == (0, f"labels of review {name}: none\n", "")
    assert (blank.status, blank.json["error"]) == (400, "a label is one line without control characters that holds more than space: ' '")
    assert "labels" not in record.review
    assert untimed(record.threads["conversation"]) == [
        {"type": "labels", "author": AGENT, "role": "agent", "added": ["bug", "slow page"]},
        {"type": "labels", "author": AGENT, "role": "agent", "removed": ["page"]},
        {"type": "labels", "author": REVIEWER, "role": "reviewer", "added": ["idea"]},
        {"type": "labels", "author": REVIEWER, "role": "reviewer", "removed": ["bug", "slow page", "idea"]},
    ]
    assert [g.commit_info(store, sha).message.split("\n")[0] for sha in g.history(store, g.review_ref(name))[:4]] == [f"labels by {REVIEWER}", f"labels by {REVIEWER}", f"labels by {AGENT}", f"labels by {AGENT}"]


@pytest.mark.parametrize("ready", [False, True], ids=["approved", "ready"])
def test_labels_wake_no_wait_and_end_no_approval(repo, coduck, server, isolated, note, ready):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.post_all(name, "approve", "Fine.").expect_ok()
    if ready:
        g.pushed(repo.worktree)
        coduck.ok(repo.worktree, "review", "ready")
    version = coduck.version(repo.worktree)
    before = server.entry(name)
    g.wait_past(g.committer_time(store, g.review_ref(name)))

    coduck.ok(repo.worktree, "review", "add", "labels", "backport")
    server.labels(name, add=["page"]).expect_ok()
    waited = coduck(repo.worktree, "review", "wait", "-s", version, "-t", "2")
    reviewer_waited = coduck(repo.worktree, "-n", "fork-session", "review", "wait", "-s", version, "-t", "2")
    after = server.entry(name)

    assert waited.status == 1, waited.out
    assert reviewer_waited.status == 1, reviewer_waited.out
    assert (after["status"], after["new"]) == (before["status"], before["new"])
    assert after["status"] == ("ready" if ready else "approved")
    assert after["activity"] > before["activity"]
    assert after["labels"] == ["backport", "page"]


def test_a_label_the_product_does_not_offer_is_kept(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {f"products/{PRODUCT}.md": sf.product("CoDuck", origin=g.ORIGIN, labels=["page", "bug"])})
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-l", "bug", note(g.DESCRIPTION)))

    coduck.ok(repo.worktree, "review", "add", "labels", "backport")
    view = server.review(name)
    problems = coduck(tmp_path, "state", "problems")

    assert (view["offered"], view["labels"]) == (["page", "bug"], ["bug", "backport"])
    assert problems.status == 0, problems.out
    assert g.read_review(store, name).review["labels"] == ["bug", "backport"]
