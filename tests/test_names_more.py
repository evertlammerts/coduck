"""Rule 341 held against git itself: `names.is_branch` answers for every branch of the tables of `tests/namecases.py`
what `git check-ref-format` answers in its branch mode, and the tables say what git says. git runs outside any
repository, where it reads no earlier checkout into a branch as `@{-1}`. Rule 356: the base a full ref of a clone is
recorded as, by `names.base_name`, which the migration shortens a record's base with."""

import string

import gitfixtures as g
import namecases as cases
import statefixtures as sf

BRANCH_MODE = "-" * 2 + "branch"


def test_is_branch_agrees_with_git_check_ref_format_on_every_case(tmp_path):
    module = sf.coduck_module("names")
    outside = tmp_path / "outside"
    outside.mkdir()
    every = [*cases.TAKEN, *cases.REFUSED, *(branch for _, _, branch, _ in cases.NAMES), *(branch for branch, _ in cases.SIDE_BY_SIDE), *(branch for _, _, branch, _ in cases.ROUNDS)]
    branches = list(dict.fromkeys(every))

    by_git = {branch: g.git_run(outside, "check-ref-format", BRANCH_MODE, branch, env={"GIT_CEILING_DIRECTORIES": str(tmp_path)}).returncode == 0 for branch in branches}

    assert sorted(cases.TAKEN_BETWEEN + cases.REFUSED_BETWEEN) == sorted(string.punctuation + " ")
    assert by_git == {branch: branch not in cases.REFUSED for branch in branches}
    assert {branch: module.is_branch(branch) for branch in branches} == by_git


def test_base_name_shortens_a_full_ref_as_the_migration_does():
    module = sf.coduck_module("names")

    assert [module.base_name(full, remote) for full, remote, _ in cases.BASES] == [base for *_, base in cases.BASES]
