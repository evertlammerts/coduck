"""The names of reviews named by their branch, rules 340 to 342, 344 and 346: a name made of a product, a branch and
a round and read back, what a review's name is, the ref of such a name under PREFIX and the name of such a ref, the
round a new review of a branch takes, and what a short form of a name stands for; and the branch name of a base
given as a full ref, rule 356. It runs no git and imports no module that does: git's rules for a branch name are
held here."""

from __future__ import annotations

import re
from collections.abc import Iterable

PREFIX = "refs/coduck/branches/"
# The rule of issues.NAME, which a product's name and a review's name of before 1.5.0 follow, held here since issues
# imports git; a test keeps the two alike.
NAME = re.compile(r"([a-z]*(?:0|[1-9][0-9]*))(?:-[a-z0-9]+)*")
ROUND = re.compile(r"[1-9][0-9]*")
# What git refuses anywhere in a branch name besides the control characters.
REFUSED = frozenset(" ~^:?*[\\")


def is_branch(text: str) -> bool:
    """Rule 341: whether git takes a text as the name of a branch, by the rules of git check-ref-format in its branch
    mode, with no git run: no space, control character or one of ~ ^ : ? * [ \\, no .. and no @{, no component that
    is empty, starts with a dot or ends in .lock, not HEAD, not starting with a hyphen and not ending in a slash or a
    dot. git refuses a ref that is @ alone, but a branch's ref is never that, so @ is a branch."""
    if text in ("", "HEAD") or text.startswith("-") or text.endswith(("/", ".")):
        return False
    if ".." in text or "@{" in text or any(char < " " or char == "\x7f" or char in REFUSED for char in text):
        return False
    return all(part and not part.startswith(".") and not part.endswith(".lock") for part in text.split("/"))


def name_for(product: str, branch: str, round: int) -> str:
    """Rule 340: the name of a round of a branch of a product, the first round written without its number."""
    return f"{product}:{branch}" if round == 1 else f"{product}:{branch}:{round}"


def parts(name: str) -> tuple[str, str, int] | None:
    """Rule 340: the product, the branch and the round of a name by its branch, or None for any other text, a name of
    before 1.5.0 among them. git refuses a colon in a branch, so the first colon ends the product and a second one
    stands before a round from 2."""
    product, colon, rest = name.partition(":")
    branch, numbered, number = rest.partition(":")
    if not colon or NAME.fullmatch(product) is None or not is_branch(branch):
        return None
    if not numbered:
        return product, branch, 1
    if ROUND.fullmatch(number) is None or number == "1":
        return None
    return product, branch, int(number)


def is_review_name(text: str) -> bool:
    """Rule 341: whether a text is a review's name, one of before 1.5.0 or one by its branch."""
    return NAME.fullmatch(text) is not None or parts(text) is not None


def ref_of(name: str) -> str:
    """Rule 342: the ref of a review named by its branch, PREFIX, its product, each component of its branch with each
    @ written @@, and @ with its round. A component so written is never @ and digits, so no review's ref is a folder
    of another's."""
    found = parts(name)
    if found is None:
        raise ValueError(f"{name} is no name of a review by its branch")
    product, branch, round = found
    return f"{PREFIX}{product}/{'/'.join(part.replace('@', '@@') for part in branch.split('/'))}/@{round}"


def name_of(ref: str) -> str | None:
    """Rule 342: the name whose ref a ref is, or None where no name has it as its ref."""
    if not ref.startswith(PREFIX):
        return None
    product, _, path = ref.removeprefix(PREFIX).partition("/")
    *components, last = path.split("/")
    if not components or not last.startswith("@") or ROUND.fullmatch(last[1:]) is None:
        return None
    name = name_for(product, "/".join(part.replace("@@", "@") for part in components), int(last[1:]))
    return name if parts(name) is not None and ref_of(name) == ref else None


def next_round(names: Iterable[str], product: str, branch: str) -> int:
    """Rule 344: the round a new review of a branch of a product takes: 1 while no review of the two is named by its
    round, else one more than the highest such round; a name of before 1.5.0 counts for none."""
    return 1 + max((found[2] for name in names if (found := parts(name)) is not None and found[:2] == (product, branch)), default=0)


def in_full(text: str) -> str | None:
    """Rule 346: the name by its branch that a text names in full: a name as it is, and PRODUCT:BRANCH:1 as
    PRODUCT:BRANCH, the one written form of a first round; None for any other text."""
    if parts(text) is not None:
        return text
    first = text.removesuffix(":1")
    found = parts(first) if first != text else None
    return first if found is not None and found[2] == 1 else None


def by_branch(text: str) -> tuple[str, int | None] | None:
    """Rule 346: the branch and the round that a text names a review by, without its product: a branch alone names
    its newest round, given as None, and a branch, a colon and a number from 1 that round; None for any other text."""
    branch, colon, number = text.partition(":")
    if not is_branch(branch):
        return None
    if not colon:
        return branch, None
    return (branch, int(number)) if ROUND.fullmatch(number) is not None else None


def base_name(full: str, remote: str | None) -> str:
    """Rule 356: the branch name a base given as a full ref names: refs/heads/B is B, and refs/remotes/X what follows
    the remote and a slash where the remote is given and X starts with them, else what follows the first component
    of X; any other text is itself, and so is a ref under refs/remotes/ that leaves nothing so."""
    if full.startswith("refs/heads/"):
        return full.removeprefix("refs/heads/")
    if not full.startswith("refs/remotes/"):
        return full
    tracked = full.removeprefix("refs/remotes/")
    if remote and tracked.startswith(f"{remote}/"):
        short = tracked.removeprefix(f"{remote}/")
    else:
        short = tracked.partition("/")[2]
    return short or full
