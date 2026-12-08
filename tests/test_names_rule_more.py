"""The names of reviews by their branch where the oracle leaves them open, rules 341, 346 and 356: names.py loads no
other module of CoDuck, so none that runs git, and so holds the rule of a name of before 1.5.0 itself, which must be
the one that issues.py names products and those reviews by; the branch @, which git takes; the branch name of a base
given as a full ref; and what a short form of a name stands for, a name in full with its first round's number
written, a branch alone and a branch with its round."""

import subprocess
import sys

import gitfixtures as g
import namecases as cases
from coduck import issues, names

FIRST_NUMBERED = ["1-coduck:a:1", *(f"{name}:1" for name, _, _, round in cases.NAMES if round == 1)]
NO_ROUNDS = ["", "0", "01", "02", "x", "-2", "+2", " 2", "2 ", "1_0", "٢", "2.0", "2:3"]


def test_names_loads_no_other_module_of_coduck():
    loaded = "import sys, coduck.names; print(' '.join(sorted(m for m in sys.modules if m.split('.')[0] == 'coduck')))"

    found = subprocess.run([sys.executable, "-c", loaded], capture_output=True, text=True, timeout=60, check=True)

    assert found.stdout.split() == ["coduck", "coduck.names"]


def test_names_holds_the_rule_of_a_name_that_issues_holds():
    assert (names.NAME.pattern, names.NAME.flags) == (issues.NAME.pattern, issues.NAME.flags)


def test_the_branch_at_alone_is_a_branch_as_git_takes_it_with_its_at_doubled_in_its_ref(tmp_path):
    by_git = g.git_run(tmp_path, "check-ref-format", "-" * 2 + "branch", "@", env={"GIT_CEILING_DIRECTORIES": str(tmp_path.parent)})
    refs = {name: names.ref_of(name) for name in ("1-coduck:@", "1-coduck:@:2")}

    assert (by_git.returncode, names.is_branch("@")) == (0, True)
    assert {name: names.parts(name) for name in refs} == {"1-coduck:@": ("1-coduck", "@", 1), "1-coduck:@:2": ("1-coduck", "@", 2)}
    assert refs == {"1-coduck:@": "refs/coduck/branches/1-coduck/@@/@1", "1-coduck:@:2": "refs/coduck/branches/1-coduck/@@/@2"}
    assert {ref: names.name_of(ref) for ref in refs.values()} == {ref: name for name, ref in refs.items()}
    assert [names.by_branch(text) for text in ("@", "@:2")] == [("@", None), ("@", 2)]


def test_a_base_as_a_full_ref_is_shortened_by_its_given_remote_else_by_its_first_component():
    given = {
        ("refs/heads/main", None): "main",
        ("refs/heads/release/1.5", "origin"): "release/1.5",
        ("refs/remotes/origin/main", "origin"): "main",
        ("refs/remotes/origin/release/1.5", "origin"): "release/1.5",
        ("refs/remotes/my/fork/main", "my/fork"): "main",
        ("refs/remotes/my/fork/main", None): "fork/main",
        ("refs/remotes/my/fork/main", "origin"): "fork/main",
        ("refs/remotes/originx/a/b", "origin"): "a/b",
        ("main", "origin"): "main",
        ("release/1.5", None): "release/1.5",
        ("refs/remotes/origin", "origin"): "refs/remotes/origin",
        ("refs/remotes/origin", None): "refs/remotes/origin",
        ("refs/remotes/origin/", "origin"): "refs/remotes/origin/",
        ("refs/remotes/", None): "refs/remotes/",
    }

    assert {(full, remote): names.base_name(full, remote) for full, remote in given} == given


def test_a_name_in_full_is_itself_and_its_first_round_written_with_1_is_the_name_without_it():
    given = [name for name, *_ in cases.NAMES]
    others = [text for text in cases.OLD_NAMES + cases.NO_NAMES if text not in FIRST_NUMBERED]

    assert {name: names.in_full(name) for name in given} == {name: name for name in given}
    assert {text: names.in_full(text) for text in FIRST_NUMBERED} == {text: text.removesuffix(":1") for text in FIRST_NUMBERED}
    assert {text: names.in_full(text) for text in others} == dict.fromkeys(others)
    assert [names.in_full(f"{name}:1") for name, _, _, round in cases.NAMES if round > 1] == [None] * sum(round > 1 for *_, round in cases.NAMES)


def test_a_branch_alone_names_its_newest_round_and_a_branch_with_a_number_that_round():
    alone = {branch: names.by_branch(branch) for branch in cases.TAKEN}
    numbered = {f"{branch}:{round}": names.by_branch(f"{branch}:{round}") for branch in cases.TAKEN for round in (1, 2, 10)}
    refused = [*cases.REFUSED, *(f"{branch}:2" for branch in cases.REFUSED), *(f"main:{number}" for number in NO_ROUNDS)]

    assert alone == {branch: (branch, None) for branch in cases.TAKEN}
    assert numbered == {f"{branch}:{round}": (branch, round) for branch in cases.TAKEN for round in (1, 2, 10)}
    assert {text: names.by_branch(text) for text in refused} == dict.fromkeys(refused)
