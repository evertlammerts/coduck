"""The move of a repo's reviews from the refs they were kept under through format 5, under a rival writer."""

import pytest

import gitfixtures as g
from coduck import common, migrations
from coduck import git as coduck_git


def test_a_move_is_made_again_when_a_writer_moves_a_former_ref_first(repo, coduck, note, monkeypatch):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tip = g.as_kept_before(repo.root, 1, 4)
    former, current = f"{g.FORMER_REFS}1", "refs/coduck/1"
    move_refs, rivals = coduck_git.move_refs, []

    def after_a_rival(git_dir, moves):
        if not rivals:
            rivals.append(g.git(repo.root, "commit-tree", f"{tip}^{{tree}}", "-p", tip, input="describe by late-writer\n").strip())
            g.git(repo.root, "update-ref", former, rivals[0], tip)
        move_refs(git_dir, moves)

    monkeypatch.setattr(coduck_git, "move_refs", after_a_rival)

    migrated = migrations.migrate(repo.git_dir)

    chain = g.history(repo.root, current)
    assert migrated == 1
    assert former not in g.refs(repo.root)
    assert chain[3:] == [rivals[0], *g.history(repo.root, tip)]
    assert [g.read_review(repo.root, 1, sha).review["format"] for sha in chain[:3]] == [7, 6, 5]
    assert [g.commit_info(repo.root, sha).parents for sha in chain[:3]] == [[chain[1]], [chain[2]], [rivals[0]]]


def test_a_move_that_meets_a_ref_made_meanwhile_under_the_new_name_moves_nothing(repo, coduck, note, monkeypatch):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second, "open", note("# Add second\n"))
    tips = {number: g.as_kept_before(repo.root, number, 5) for number in (1, 2)}
    move_refs, calls = coduck_git.move_refs, []

    def after_a_rival(git_dir, moves):
        if not calls:
            g.git(repo.root, "update-ref", "refs/coduck/2", tips[2], "")
        calls.append(moves)
        move_refs(git_dir, moves)

    monkeypatch.setattr(coduck_git, "move_refs", after_a_rival)

    with pytest.raises(common.Refused, match="could not move the reviews under"):
        migrations.migrate(repo.git_dir)

    refs = g.refs(repo.root)
    assert len(calls) == 1
    assert {name: sha for name, sha in refs.items() if name.startswith(g.FORMER_REFS)} == {f"{g.FORMER_REFS}{number}": tip for number, tip in tips.items()}
    assert "refs/coduck/1" not in refs


def test_a_move_counts_nothing_when_another_run_moved_the_reviews_first(repo, coduck, note):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.as_kept_before(repo.root, 1, 5)

    assert migrations.move(repo.git_dir, {1}) == 1
    assert migrations.move(repo.git_dir, {1}) == 0
