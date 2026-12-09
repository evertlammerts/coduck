"""Rule 460 of the commands: coduck review head records the head of the review's branch, as the clone it runs in has it,
with its merge base, as the review's recorded span, whatever the branch holds; on the span recorded already it writes
nothing, and on a finished review it is refused in the words of the landing rule of head."""

import gitfixtures as g
import statefixtures as sf
from conftest import AGENT

FIFTH = {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}


def recorded(store, name: str) -> tuple[str | None, str | None]:
    """The head and the merge base the review's record holds."""
    record = g.read_review(store, name).review
    return record["head"], record["mergeBase"]


def subjects(store, name: str, count: int) -> list[str]:
    """The first line of the review ref's newest commits, newest first."""
    return [g.commit_info(store, sha).message.split("\n")[0] for sha in g.history(store, g.review_ref(name))[:count]]


def test_head_records_a_rebased_branch_that_no_write_recorded_yet(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)
    moved_main = g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    rebased = g.rebase(repo.worktree)
    before = recorded(store, name)

    said = coduck(repo.worktree, "review", "head")

    assert before == (first, start)
    assert (said.status, said.out, said.err) == (0, f"review {name} records head {rebased}\n", "")
    assert recorded(store, name) == (rebased, moved_main)
    assert subjects(store, name, 2) == [f"head by {AGENT}", f"open review {name} by {AGENT}"]
    assert g.changed_paths(store, g.review_ref(name)) == {"review.json"}


def test_head_records_a_branch_reset_behind_the_recorded_head(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)
    later = g.commit_files(repo.worktree, FIFTH, "Add a fifth note")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A fifth note is in."))
    g.drop_last_commit(repo.worktree)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Dropped it again."))
    by_a_write = recorded(store, name)

    said = coduck(repo.worktree, "review", "head")

    assert by_a_write == (later, start)
    assert (said.status, said.out, said.err) == (0, f"review {name} records head {first}\n", "")
    assert recorded(store, name) == (first, start)
    assert subjects(store, name, 2) == [f"head by {AGENT}", f"reply by {AGENT}"]


def test_head_on_the_recorded_head_writes_nothing(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    refs = g.refs(store, g.STORED)

    said = coduck(repo.worktree, "review", "head")

    assert (said.status, said.out, said.err) == (0, f"review {name} has head {head} recorded already\n", "")
    assert g.refs(store, g.STORED) == refs


def test_head_is_refused_on_a_done_review(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "review", "done")
    kept = recorded(store, name)
    g.commit_files(repo.worktree, FIFTH, "Add a fifth note")
    refs = g.refs(store, g.STORED)

    said = coduck(repo.worktree, "review", "head", "-r", name)

    assert (said.status, said.out, said.err) == (1, "", f"coduck: review {name} is done: commits after a done belong to the branch's next round\n")
    assert g.refs(store, g.STORED) == refs
    assert recorded(store, name) == kept
