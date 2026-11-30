"""The move of a review from the ref it was kept under through format 5, under a rival writer, and the version
trailer of the commits written then."""

import gitfixtures as g
from coduck import git as coduck_git
from coduck import migrations, review


def test_the_version_trailer_of_a_commit_written_before_format_6_is_read():
    message = f"reply by fixer\n\nRole: agent\n{g.FORMER_VERSION_TRAILER}0.15.0\n"

    assert review.trailers(message) == {"Role": "agent", g.FORMER_VERSION_TRAILER.removesuffix(": "): "0.15.0"}


def test_a_move_is_made_again_when_a_writer_moves_the_former_ref_first(repo, coduck, note, monkeypatch):
    coduck.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tip = g.as_kept_before(repo.root, 1, 4)
    former, current = f"{g.FORMER_REFS}1", "refs/coduck/1"
    move_ref, rivals = coduck_git.move_ref, []

    def after_a_rival(git_dir, ref, old, to, new):
        if not rivals:
            rivals.append(g.git(repo.root, "commit-tree", f"{tip}^{{tree}}", "-p", tip, input="describe by late-writer\n").strip())
            g.git(repo.root, "update-ref", former, rivals[0], tip)
        move_ref(git_dir, ref, old, to, new)

    monkeypatch.setattr(coduck_git, "move_ref", after_a_rival)

    migrated = migrations.migrate(repo.git_dir)

    chain = g.history(repo.root, current)
    assert migrated == 1
    assert former not in g.refs(repo.root)
    assert chain[2:] == [rivals[0], *g.history(repo.root, tip)]
    assert [g.read_review(repo.root, 1, sha).review["format"] for sha in chain[:2]] == [6, 5]
    assert [g.commit_info(repo.root, sha).parents for sha in chain[:2]] == [[chain[1]], [rivals[0]]]
