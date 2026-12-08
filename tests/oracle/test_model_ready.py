"""Rules 456 to 458 of the commands: `model.ready_remote` chooses the remote branch a ready signal checks from what the
caller read in the clone, and says whether the record follows it, or refuses in the words of rule 457. The cases are
the table of `tests/readycases.py`; no test here needs a repository."""

import copy
import inspect

import pytest

import readycases as rc
from coduck import model


def remote_branch(value):
    return model.RemoteBranch(*value) if isinstance(value, tuple) else value


@pytest.mark.parametrize("case", rc.CASES, ids=[case.name for case in rc.CASES])
def test_ready_remote_answers_each_case_of_the_table(case):
    """Rule 456: the remote -o names, else the one the record names, else the branch's upstream, else the one remote
    whose branch holds the approved commit, the remote chosen holding it on its branch; rule 458: the record follows
    a remote it did not name; rule 457: the words of each refusal."""
    of_its_name = [value for value in (case.given, case.recorded, case.upstream) if isinstance(value, tuple) and value[1] == rc.BRANCH]
    # A case one clone could not give is no case of the function.
    assert [held for _, _, held in of_its_name] == [remote in case.holding for remote, _, _ in of_its_name]
    holding = list(case.holding)
    kept = copy.deepcopy(holding)

    answer = model.ready_remote(remote_branch(case.given), remote_branch(case.recorded), remote_branch(case.upstream), holding, name=rc.NAME, branch=rc.BRANCH, approved=rc.APPROVED)

    assert list(inspect.signature(model.ready_remote).parameters)[:4] == ["given", "recorded", "upstream", "holding"]
    assert (answer if isinstance(answer, str) else (answer.remote, answer.branch, answer.record)) == case.answer
    assert holding == kept
