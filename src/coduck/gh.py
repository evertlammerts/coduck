"""The integration with gh, GitHub's command line program, rules 525 to 529 and 547 to 550: coduck gh pr checkout
runs gh pr checkout as the user typed it and opens the review of the pull request it checked out, rules 450 to 455;
coduck gh pr link prints the address of GitHub's form for a new pull request, filled in, and runs no gh; coduck gh pr
watch reads how the pull request of a branch stands through gh pr list and gh pr view and waits for news on it. It is
the one module that runs gh, always as the user's own gh with the user's environment, and only the command reaches
it, rule 468: nothing of the server imports it. Of what gh prints, only the JSON of gh pr view and gh pr list is read."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from collections.abc import Mapping, Sequence
from pathlib import Path

from coduck import common, git, issues, names, review, wrappers

# Seconds gh pr view may run before it is stopped with its group, read from the module each time it runs.
VIEW_SECONDS = 60
VIEW_FIELDS = ("url", "title", "body", "baseRefName", "headRefOid")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# The end of a pull request's address after its repository's.
PULL = re.compile(r"/pull/[0-9]+\Z")
# An owner or a repository's name on github.com, as GitHub allows them.
OWNER = re.compile(r"[A-Za-z0-9_.-]+")
# The longest address GitHub is known to take.
LIMIT = 8000
# Seconds each gh of a look may run before it is stopped with its group, and between two looks of a wait, each read
# from the module at each turn.
GH_SECONDS = 120
LOOK_SECONDS = 120
# Looks in a row that may fail before a wait gives up.
FAILURES = 5
LISTED = 200
# The fields a look asks of gh pr list and gh pr view, each with the kinds of value it may hold.
NOTHING = type(None)
LIST_FIELDS = {"number": int, "state": str, "headRepositoryOwner": (dict, NOTHING)}
PULL_FIELDS = {"number": int, "state": str, "url": str, "headRefOid": (str, NOTHING), "statusCheckRollup": (list, NOTHING), "reviews": (list, NOTHING), "comments": (list, NOTHING)}
FAILED = frozenset({"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR"})
PASSED = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})
REVIEWED = {"APPROVED": "approved", "CHANGES_REQUESTED": "asked for changes", "COMMENTED": "commented", "DISMISSED": "was dismissed"}


class Misused(Exception):
    """A value given to a command of gh that CoDuck refuses as a usage error, rule 519."""


class Unread(Exception):
    """A look at a pull request that failed: gh ended with another code than 0, printed no JSON or lacked a field."""


def gh_on_path(words: tuple[str, ...]) -> None:
    """Rule 549: refuses a command that runs gh before anything else where gh is not on the PATH."""
    if shutil.which("gh") is None:
        raise common.Refused(f"coduck {' '.join(words)} runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login")


def pr_checkout(passed: list[str], by: common.Writer, product: str | None, labels: Sequence[str], projects: Sequence[str], parents: Sequence[str]) -> int:
    """Rules 450 to 454 and 525: gh pr checkout with the arguments passed, after the product and the holders are
    found, then gh pr view of the branch it checked out, and an open of that branch against the pull request's base,
    with its title and text as the description and its address as a note; that gh is on the PATH is the caller's to
    check before anything else, gh_on_path. Answers the exit code."""
    cwd = Path.cwd()
    made = wrappers.opening(cwd, product, labels, projects, parents)
    before = git.worktrees(made.clone)
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        code = git.waited(subprocess.Popen(["gh", "pr", "checkout", *passed], cwd=cwd))
    finally:
        git.forget_all()
    if code != 0:
        print(f"coduck: gh pr checkout exited with {code}, so no review was opened", file=sys.stderr)
        return code
    worktree = wrappers.new_worktree(made.clone, before)
    folder, branch = (git.toplevel(cwd), git.current_branch(cwd)) if worktree is None else (worktree.path, worktree.branch)
    if branch is None:
        raise common.Refused("the pull request is checked out with a detached HEAD, so no review was opened")
    taken = wrappers.open_review_of(made.product, branch)
    if taken is not None:
        print(f"branch {branch} has an open review already: review {taken}; the pull request is checked out and nothing was opened")
        return 0
    pull = viewed(folder, branch)
    head = git.ref_commit(made.clone, review.LOCAL + branch)
    oid = pull["headRefOid"]
    if head is None or COMMIT.fullmatch(oid) is None or not (oid == head or git.is_ancestor(made.clone, oid, head)):
        raise common.Refused(f"gh pr view names pull request {pull['url']}, whose head {oid} branch {branch} does not hold, so no review was opened; open it with coduck review new")
    body = pull["body"].replace("\r\n", "\n")
    name = wrappers.opened(made, branch, pull_base(made.clone, pull["url"], pull["baseRefName"]), f"# {pull['title']}\n\n{body}" if body else f"# {pull['title']}\n", by)
    try:
        note = review.add_note(review.place_of(name, folder), by, review.note_text(pull["url"]))["note"]
    except (common.Refused, git.GitError, OSError) as error:
        raise common.Refused(f"review {name} was opened and its note of the pull request was refused: {error}") from None
    print(f"added note {note} to review {name}")
    return 0


def pull_base(clone: Path, url: str, base: str) -> tuple[str, str]:
    """Rules 356 and 452: the pull request's base, as a record keeps it: the branch of that name of the pull
    request's own repository, its address without the closing /pull/N, as the clone knows it under the first of its
    remotes whose URL is that repository that has it, with that URL without credentials; never a local branch.
    Refused where no remote of the clone is that repository, and where none of those has the branch."""
    repository = PULL.sub("", url)
    fitting = [(name, held) for name, held in review.remotes_of(clone) if issues.one_repository(held, repository)]
    if not fitting:
        raise common.Refused(f"the pull request is of {repository}, and no remote of this clone is that repository; add a remote for it and fetch it, then run coduck review new -b REMOTE/{base}")
    found = next(((name, held) for name, held in fitting if git.ref_commit(clone, f"refs/remotes/{name}/{base}") is not None), None)
    if found is None:
        raise common.Refused(f"the pull request's base {base} is no branch of {fitting[0][0]} that this clone knows; fetch it, then run coduck review new -b {fitting[0][0]}/{base}")
    return base, issues.without_secrets(found[1])


def viewed(folder: Path, branch: str) -> dict[str, str]:
    """Rules 451 and 454: gh pr view of the pull request the branch checked out in the folder belongs to, by gh's own
    answer, with standard input empty and stopped with its group after VIEW_SECONDS: the fields asked, each a text.
    Refused where gh fails, runs past its time, prints no JSON object or lacks a field."""

    def failed(words: str) -> common.Refused:
        return common.Refused(f"gh checked out branch {branch}, and gh pr view could not say its pull request: {words}; open the review with coduck review new")

    try:
        proc = git.bounded(["gh", "pr", "view", "--json", ",".join(VIEW_FIELDS)], "pr view", folder, None, dict(os.environ), VIEW_SECONDS, None)
    except git.Stopped:
        raise failed(f"it did not end within {VIEW_SECONDS:g} seconds, so it was stopped") from None
    if proc.returncode != 0:
        raise failed(proc.stderr.decode(errors="replace").strip() or f"it exited with {proc.returncode}")
    try:
        answer = json.loads(proc.stdout)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise failed("it printed no JSON object")
    missing = [key for key in VIEW_FIELDS if not isinstance(answer.get(key), str)]
    if missing:
        raise failed(f"its answer lacks {issues.joined(missing)}")
    return {key: answer[key] for key in VIEW_FIELDS}


def head_of(given: str) -> tuple[str, str]:
    """Rule 528: the owner and the branch of a head given as owner:branch, the owner of the repository the branch was
    pushed to, split at the first colon as the tool the command took over splits it; refused as a usage error where
    either is empty."""
    owner, colon, branch = given.partition(":")
    if not colon or not owner or not branch:
        raise Misused(misshapen(given))
    return owner, branch


def misshapen(head: str) -> str:
    return f"the head is not owner:branch, the owner of the repository the branch is on and the branch: {head}"


def description(repository: str, base: str, head: str, title: str, labels: Sequence[str], file: str) -> str:
    """Rule 527: the description of a new pull request, read from FILE or standard input for -, after the other
    values are checked; refused as a usage error by the first problem, in the order the rule gives them."""
    owner, slash, name = repository.partition("/")
    if not slash or OWNER.fullmatch(owner) is None or OWNER.fullmatch(name) is None:
        raise Misused(f"the repository is not owner/name: {repository}")
    if not names.is_branch(base):
        raise Misused(f"the base is no branch name: {base}")
    owner, colon, branch = head.partition(":")
    if not colon or OWNER.fullmatch(owner) is None or not names.is_branch(branch):
        raise Misused(misshapen(head))
    if not title.strip():
        raise Misused("the title is empty")
    if any(not label.strip() or "," in label for label in labels):
        raise Misused("a label is empty or holds a comma, which GitHub reads as the end of a label")
    source = "standard input" if file == "-" else file
    try:
        text = sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Misused(f"the description cannot be read from {source}: {error}") from None
    if not text.strip():
        raise Misused(f"the description in {source} holds only blanks")
    return text


def pr_link(repository: str, base: str, head: str, title: str, labels: Sequence[str], body: str) -> str:
    """Rule 527: the address of GitHub's form for a new pull request of head into base of the repository, filled in
    with the title, the body and the labels joined by commas; refused where it is longer than GitHub is known to
    take."""
    query = {"quick_pull": "1", "title": title, "body": body} | ({"labels": ",".join(labels)} if labels else {})
    compared = f"{urllib.parse.quote(base, safe='/')}...{urllib.parse.quote(head, safe='/:')}"
    address = f"https://github.com/{repository}/compare/{compared}?{urllib.parse.urlencode(query, quote_via=urllib.parse.quote)}"
    if len(address) > LIMIT:
        raise common.Refused(f"the address is {len(address):,} characters, over the {LIMIT:,} that GitHub is known to take; shorten the description")
    return address


def answer_of(args: list[str], named: str) -> object:
    """The JSON that gh prints for the arguments, run with standard input empty and the user's environment, stopped
    with its group after GH_SECONDS; a gh that cannot run, ends with another code than 0 or prints no JSON fails the
    look, in the words of the tool the command took over."""
    try:
        proc = git.bounded(["gh", *args], named, None, None, dict(os.environ), GH_SECONDS, None)
    except git.Stopped:
        raise Unread(f"gh {named} could not run: it did not end within {GH_SECONDS:g} seconds, so it was stopped") from None
    except OSError as error:
        raise Unread(f"gh {named} could not run: {error}") from None
    if proc.returncode != 0:
        raise Unread(f"gh {named} failed: {proc.stderr.decode(errors='replace').strip() or proc.stdout.decode(errors='replace').strip()}")
    try:
        return json.loads(proc.stdout)
    except ValueError as error:
        raise Unread(f"gh {named} gave no JSON: {error}") from None


def fields_of(found: object, kinds: Mapping[str, type | tuple[type, ...]], named: str) -> dict:
    """The object gh answered, refused as a failed look where it is none, or lacks one of the fields or holds it as
    a value of another kind."""
    if not isinstance(found, dict):
        raise Unread(f"gh {named} printed no JSON object")
    missing = [key for key, kind in kinds.items() if key not in found or not isinstance(found[key], kind)]
    if missing:
        raise Unread(f"the answer of gh {named} lacks {issues.joined(missing)}")
    return found


def login_of(owner: object) -> str:
    return str(owner.get("login") or "") if isinstance(owner, dict) else ""


def latest(rollup: list) -> list[dict]:
    """Rule 528: each check once, by its run that started last: a run not started yet, with no start time, after any
    that started, and of two alike the one listed last; a status context and a check run of one name are two checks,
    and runs of one name in two workflows two checks too."""
    kept: dict[tuple, dict] = {}
    for check in rollup:
        if not isinstance(check, dict):
            continue
        key = ("context" in check, check.get("workflowName"), check.get("name") or check.get("context"))
        if key not in kept or started(check) >= started(kept[key]):
            kept[key] = check
    return list(kept.values())


def started(check: dict) -> tuple[bool, str]:
    at = check.get("startedAt") or ""
    return (not at and check.get("status", "COMPLETED") != "COMPLETED", at)


def outcome(check: dict) -> object:
    """What a check came to: a check run's conclusion once its status says it completed, nothing while it runs, and a
    status context's state, since it has nothing else."""
    if "status" in check or "conclusion" in check:
        return check.get("conclusion") if check.get("status", "COMPLETED") == "COMPLETED" else None
    return check.get("state")


def look(repository: str, owner: str, branch: str) -> tuple[list[str], str]:
    """Rule 528: how the pull request of owner's branch in the repository stands, as the lines that say it and the
    digest of what in them is news: the open pull request with the highest number whose head's owner is owner, in any
    case, else the one with the highest number."""
    listed = answer_of(["pr", "list", "-R", repository, "--head", branch, "--state", "all", "--limit", str(LISTED), "--json", ",".join(LIST_FIELDS)], "pr list")
    if not isinstance(listed, list):
        raise Unread("gh pr list printed no JSON list")
    pulls = [fields_of(found, LIST_FIELDS, "pr list") for found in listed]
    ours = [pull for pull in pulls if login_of(pull["headRepositoryOwner"]).casefold() == owner.casefold()]
    if not ours:
        return [f"no pull request for {owner}:{branch} in {repository}"], "none"
    number = max(ours, key=lambda pull: (pull["state"] == "OPEN", pull["number"]))["number"]
    pull = fields_of(answer_of(["pr", "view", str(number), "-R", repository, "--json", ",".join(PULL_FIELDS)], "pr view"), PULL_FIELDS, "pr view")
    failed, running, passed = [], 0, 0
    for check in latest(pull["statusCheckRollup"] or []):
        came = outcome(check)
        if came in FAILED:
            failed.append(str(check.get("name") or check.get("context") or "a check"))
        elif came in PASSED:
            passed += 1
        else:
            running += 1
    failed.sort()
    reviews = [f"{login_of(one.get('author')) or 'someone'} {REVIEWED[one['state']]}" for one in pull["reviews"] or [] if isinstance(one, dict) and one.get("state") in REVIEWED]
    comments = len(pull["comments"] or [])
    head = pull["headRefOid"] or ""
    lines = [
        f"pull request {repository}#{pull['number']} is {pull['state'].lower()}: {pull['url']}",
        f"head: {head[:12] or 'unknown'}",
        f"checks: {len(failed)} failed" + (f" ({', '.join(failed)})" if failed else "") + f", {running} running, {passed} passed",
        "reviews: " + (", ".join(reviews) or "none"),
        f"comments: {comments}",
    ]
    finished = running == 0 and bool(failed or passed)
    news = [pull["number"], pull["state"], head, failed, finished, reviews, comments]
    return lines, hashlib.sha256(json.dumps(news).encode()).hexdigest()[:12]


def pr_watch(repository: str, head: str, given: str | None, limit: int | None) -> int:
    """Rule 528: without a state given, how the pull request stands at the first look, exit 0; with one, a look every
    LOOK_SECONDS until the state is another, which it prints, exit 0; after limit seconds without news exit 1, a look
    under way finished first and no sleep past the limit. A look that fails ends it with exit 2 at once without a state,
    and with one after FAILURES looks in a row failed or once the limit ran out before any look worked."""
    owner, branch = head_of(head)
    since = None if given is None else given.removeprefix("state:").strip()
    begun = time.monotonic()
    failures, worked = 0, False
    error: Unread | None = None
    while True:
        try:
            lines, now = look(repository, owner, branch)
        except Unread as failure:
            error, failures = failure, failures + 1
            if since is None or failures >= FAILURES:
                return unread(error)
        else:
            error, failures, worked = None, 0, True
            if since is None or now != since:
                print("\n".join([*lines, f"state: {now}"]))
                return 0
        left = None if limit is None else limit - (time.monotonic() - begun)
        if left is not None and left <= 0:
            if not worked and error is not None:
                return unread(error)
            print(f"coduck: no news on the pull request of {head} since {since}", file=sys.stderr)
            return 1
        time.sleep(LOOK_SECONDS if left is None else min(LOOK_SECONDS, left))


def unread(error: Unread) -> int:
    print(f"coduck: the pull request cannot be read: {error}", file=sys.stderr)
    return 2
