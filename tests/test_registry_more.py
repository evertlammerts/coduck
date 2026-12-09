"""This machine's clone of a review where the oracle tests do not decide it, rule 360: of two registered clones of a
product that both have the review's branch, the one whose branch holds the recorded head, so that a clone registered
first that keeps an old branch of the name does not stand for the clone a later round was opened in."""

import gitfixtures as g


def test_a_later_round_opened_in_a_second_clone_reads_its_code_there(repo, coduck, server, note, tmp_path):
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.done(first).expect_ok()
    twin = g.make_repo(tmp_path / "twins", "twin")
    g.commit_files(twin.worktree, {"twin.txt": "The twin's own line.\n"}, "Add the twin's own file")
    second = coduck.opened(coduck(twin.worktree, "review", "new", note("# The twin's own change\n")))

    view = server.review(second)

    assert second == f"{first}:2"
    assert g.head(repo.worktree) != g.head(twin.worktree)
    assert (view["clone"], view["head"]) == ({"path": str((twin.root / ".git").resolve())}, g.head(twin.worktree))
