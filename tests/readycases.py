"""The table of the remote branch a ready signal checks, rules 456 to 458 of the commands, which
`tests/oracle/test_model_ready.py` holds `model.ready_remote` to with no repository: what the caller read in the clone,
the remote -o names, the remote the record names, the branch's upstream where rule 459 counts it and the remotes whose
branch of the review's own name holds the approved commit, with what the function answers, the remote branch checked
and whether the record follows it, or the words of rule 457. Data alone."""

from typing import NamedTuple

NAME = "3-coduck:split-height"
BRANCH = "split-height"
# The full id of the approved commit, which every refusal names.
APPROVED = "a1b2c3d4" * 5
URL = "https://example.test/ada/coduck.git"
# The URL a branch's upstream names, as gh sets one for a fork, where no remote of the clone is that repository.
UPSTREAM_URL = "https://example.test/fork/coduck.git"
OTHER_BRANCH = "review/split-height"


class Case(NamedTuple):
    """One case of the table. A remote branch is its remote's name in the clone, its branch on that remote and whether
    it holds APPROVED, which a remote branch of BRANCH does exactly when its remote is among the remotes holding it;
    -o's remote is its name alone where the clone has no remote of that name, and the record's and the upstream's
    their URL alone where no remote of the clone is that repository; None where there is none. The answer is the
    remote, the branch and whether the record follows them, or the words of the refusal."""

    name: str
    given: tuple[str, str, bool] | str | None
    recorded: tuple[str, str, bool] | str | None
    upstream: tuple[str, str, bool] | str | None
    holding: tuple[str, ...]
    answer: tuple[str, str, bool] | str


def not_pushed(remote: str, there: str = BRANCH) -> str:
    """Rule 457: the chosen remote's branch lacks the approved commit; the push names the branch there where it has
    another name."""
    push = BRANCH if there == BRANCH else f"{BRANCH}:{there}"
    return f"push the branch first: {remote}/{there} does not hold the approved commit {APPROVED}; push it, as with git push {remote} {push}, and give the ready signal again"


def no_such_remote(remote: str) -> str:
    return f"this clone has no remote {remote}; git remote lists its remotes"


RECORDED_URL = f"review {NAME} names {URL} for the ready signal, and no remote of this clone is that repository; add a remote for it, or name another one with -o REMOTE"
PUSHED_NOWHERE = f"push the branch first: no remote branch {BRANCH} that this clone knows holds the approved commit {APPROVED}; push it, as with git push REMOTE {BRANCH}, and give the ready signal again; a push from another clone shows here after git fetch"
UPSTREAM_IS_A_URL = f"branch {BRANCH} has {UPSTREAM_URL} as its upstream, and no remote of this clone is that repository; add a remote for it, or name another one with -o REMOTE"
ON_TWO = f"the approved commit {APPROVED} of branch {BRANCH} is on fork/{BRANCH} and origin/{BRANCH}; name the remote for the ready signal with -o REMOTE"

ORIGIN = ("origin", BRANCH, True)
FORK = ("fork", BRANCH, True)
MIRROR = ("mirror", BRANCH, True)

CASES = [
    # Rule 456, 1: -o names the remote, and its branch of the review's own name.
    Case("-o names a remote whose branch holds the commit and the record names none: checked and recorded", FORK, None, None, ("fork",), ("fork", BRANCH, True)),
    Case("-o names the remote the record names: checked, nothing to record", FORK, FORK, None, ("fork",), ("fork", BRANCH, False)),
    Case("-o names another remote than the record's: the record follows it", ORIGIN, FORK, None, ("fork", "origin"), ("origin", BRANCH, True)),
    Case("-o comes before the upstream and two remotes that hold the commit", MIRROR, None, ORIGIN, ("mirror", "origin"), ("mirror", BRANCH, True)),
    Case("-o comes before the record and the upstream", ORIGIN, FORK, FORK, ("fork", "origin"), ("origin", BRANCH, True)),
    Case("-o comes before a recorded URL that no remote of the clone is", FORK, URL, None, ("fork",), ("fork", BRANCH, True)),
    Case("-o comes before an upstream URL that no remote of the clone is", ORIGIN, None, UPSTREAM_URL, ("origin",), ("origin", BRANCH, True)),
    Case("-o names no remote of the clone", "mirror", None, None, ("fork",), no_such_remote("mirror")),
    Case("-o names no remote of the clone, though the record names one that holds the commit", "mirror", ORIGIN, None, ("origin",), no_such_remote("mirror")),
    Case("-o names a remote whose branch lacks the commit, though another remote holds it", ("fork", BRANCH, False), None, None, ("origin",), not_pushed("fork")),
    # Rule 456, 2: the remote the record names, and the branch it names.
    Case("the record's remote holds the commit: checked, nothing to record", None, ORIGIN, None, ("origin",), ("origin", BRANCH, False)),
    Case("the record's remote comes before the upstream and the remotes that hold the commit", None, FORK, ORIGIN, ("fork", "origin"), ("fork", BRANCH, False)),
    Case("the record's remote lacks the commit, though another remote holds it", None, ("fork", BRANCH, False), None, ("origin",), not_pushed("fork")),
    Case("the record names a branch of another name that lacks the commit, which the push names", None, ("fork", OTHER_BRANCH, False), None, (), not_pushed("fork", OTHER_BRANCH)),
    Case("the record names a branch of another name that holds the commit: that branch is checked", None, ("fork", OTHER_BRANCH, True), None, (), ("fork", OTHER_BRANCH, False)),
    Case("the record's URL is no remote of the clone, though the upstream holds the commit", None, URL, ORIGIN, ("origin",), RECORDED_URL),
    Case("the record's remote comes before an upstream URL that no remote of the clone is", None, ORIGIN, UPSTREAM_URL, ("origin",), ("origin", BRANCH, False)),
    Case("the record's URL that no remote of the clone is comes before an upstream URL alike", None, URL, UPSTREAM_URL, ("origin",), RECORDED_URL),
    # Rule 456, 3: the branch's upstream, where rule 459 counts it.
    Case("the upstream decides where the record names none, and is recorded", None, None, ORIGIN, ("fork", "origin"), ("origin", BRANCH, True)),
    Case("the upstream lacks the commit, though another remote holds it", None, None, ("origin", BRANCH, False), ("fork",), not_pushed("origin")),
    Case("the upstream is a URL that no remote of the clone is, though another remote holds the commit", None, None, UPSTREAM_URL, ("origin",), UPSTREAM_IS_A_URL),
    Case("the upstream is a URL that no remote of the clone is, and no remote holds the commit", None, None, UPSTREAM_URL, (), UPSTREAM_IS_A_URL),
    # Rule 456, 4: the remotes whose branch of the review's own name holds the commit.
    Case("one remote holds the commit: that one, recorded", None, None, None, ("fork",), ("fork", BRANCH, True)),
    Case("no remote holds the commit", None, None, None, (), PUSHED_NOWHERE),
    Case("two remotes hold the commit: refused with their names", None, None, None, ("fork", "origin"), ON_TWO),
]
