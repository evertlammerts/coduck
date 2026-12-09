"""The move of a clone's reviews from the refs they were kept under through format 5, under a rival writer: the first
phase of a migration, which brings every review a clone keeps to format 7 in place before any goes to the state
repository."""

import pytest

import gitfixtures as g
import statefixtures as sf
from coduck import common, migrations
from coduck import git as coduck_git


def kept_before(repo, coduck, note, isolated, worktree, number: int, form: int, text: str = g.DESCRIPTION) -> str:
    """Opens a review of the branch checked out in the worktree and makes it review number of the clone as a version
    before format 6 kept it, in the format given; answers its tip."""
    name = coduck.opened(coduck(worktree, "review", "new", note(text)))
    g.as_format_7(sf.state_path(isolated), name, repo.root, number)
    return g.as_kept_before(repo.root, number, form)


def test_a_move_is_made_again_when_a_writer_moves_a_former_ref_first(repo, coduck, note, isolated, monkeypatch):
    tip = kept_before(repo, coduck, note, isolated, repo.worktree, 1, 4)
    former, current = f"{g.FORMER_REFS}1", "refs/coduck/1"
    move_refs, rivals = coduck_git.move_refs, []

    def after_a_rival(git_dir, moves):
        if not rivals:
            rivals.append(g.git(repo.root, "commit-tree", f"{tip}^{{tree}}", "-p", tip, input="describe by late-writer\n").strip())
            g.git(repo.root, "update-ref", former, rivals[0], tip)
        move_refs(git_dir, moves)

    monkeypatch.setattr(coduck_git, "move_refs", after_a_rival)

    migrated = migrations.in_place(repo.git_dir)

    chain = g.history(repo.root, current)
    assert migrated == 1
    assert former not in g.refs(repo.root)
    assert chain[3:] == [rivals[0], *g.history(repo.root, tip)]
    assert [g.read_review(repo.root, 1, sha).review["format"] for sha in chain[:3]] == [7, 6, 5]
    assert [g.commit_info(repo.root, sha).parents for sha in chain[:3]] == [[chain[1]], [chain[2]], [rivals[0]]]


def test_a_move_that_meets_a_ref_made_meanwhile_under_the_new_name_moves_nothing(repo, coduck, note, isolated, monkeypatch):
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    tips = {number: kept_before(repo, coduck, note, isolated, path, number, 5, text) for number, path, text in ((1, repo.worktree, g.DESCRIPTION), (2, second, "# Add second\n"))}
    move_refs, calls = coduck_git.move_refs, []

    def after_a_rival(git_dir, moves):
        if not calls:
            g.git(repo.root, "update-ref", "refs/coduck/2", tips[2], "")
        calls.append(moves)
        move_refs(git_dir, moves)

    monkeypatch.setattr(coduck_git, "move_refs", after_a_rival)

    with pytest.raises(common.Refused, match="could not move the reviews under"):
        migrations.in_place(repo.git_dir)

    refs = g.refs(repo.root)
    assert len(calls) == 1
    assert {name: sha for name, sha in refs.items() if name.startswith(g.FORMER_REFS)} == {f"{g.FORMER_REFS}{number}": tip for number, tip in tips.items()}
    assert "refs/coduck/1" not in refs


def test_a_move_counts_nothing_when_another_run_moved_the_reviews_first(repo, coduck, note, isolated):
    kept_before(repo, coduck, note, isolated, repo.worktree, 1, 5)

    assert migrations.move(repo.git_dir, {1}) == 1
    assert migrations.move(repo.git_dir, {1}) == 0
