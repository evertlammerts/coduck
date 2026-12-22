"""Rules 527 to 529, 911, 912 and 919: coduck gh pr link prints the address that opens GitHub's form for a new pull
request, filled in, and needs no gh; coduck gh pr watch says how the pull request of a branch stands, and with a state
it knew first waits for news on it, reading it with plain gh twice a look, in the user's own environment; JSON of gh
nested deeper than Python's reader goes, a review that names no state and a check that names no status, no conclusion
and no state fail a look as an answer that is no JSON does; and a check whose run GitHub marked stale counts as
failed, since GitHub changes that run no more. The cases of rules 527 to 529 come one by one from
the tests of the tools that the two commands take over. The gh of every test is the stand-in of tests/ghfixtures.py,
whose pr list and pr view of a number answer from files that a test changes while a watch waits, and a test of the
wait runs the command in the child Python that ghfixtures.watching gives, which looks every second."""

from __future__ import annotations

import os
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

import pytest

import ghfixtures as gh
import statefixtures as sf
from conftest import Result

DOUBLE = "-" * 2
REPO = "pond/ducks"
OWNER = "drake"
BRANCH = "keep-split-height"
HEAD = f"{OWNER}:{BRANCH}"
ARGS = ("-R", REPO, "-b", "main", "-H", f"{OWNER}:b", "-t", "T")
NO_GH = "coduck gh pr watch runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login"
UNREAD = "coduck: the pull request cannot be read: "
# The fields a look asks gh pr list and gh pr view for, rule 528.
LISTED = ("number", "state", "headRepositoryOwner")
VIEWED = ("number", "state", "url", "headRefOid", "statusCheckRollup", "reviews", "comments")
# The letters of gh pr list and gh pr view that a look may spell an option with, by the option's long name.
LETTERS = {"-R": "repo", "-H": "head", "-s": "state", "-L": "limit"}


@pytest.fixture
def anywhere(tmp_path: Path) -> Path:
    made = tmp_path / "anywhere"
    made.mkdir()
    return made


@pytest.fixture
def stand_in(tmp_path: Path) -> gh.Gh:
    return gh.stand_in(tmp_path / "gh")


@pytest.fixture
def link(coduck, stand_in, anywhere):
    """coduck gh pr link in a folder of no repository, with the stand-in first on the PATH so that no other gh could
    start, the description given on standard input unless FILE names another."""

    def linked(*args: str, body: str = "Body.", file: str = "-", env: dict[str, str] | None = None) -> Result:
        return coduck(anywhere, "gh", "pr", "link", *args, file, input=body, env=stand_in.env() | (env or {}))

    return linked


def parts(done: Result) -> tuple[str, dict[str, list[str]]]:
    assert done.status == 0, done.err
    address, _, query = done.out.strip().partition("?")
    return address, urllib.parse.parse_qs(query, strict_parsing=True)


# Rule 527: gh pr link


def test_link_carries_the_base_the_head_the_title_and_the_body(link):
    body = "The split lost its height on every row.\n\n```python\nheight = 3 & 4  # 50% + more?\n```\n"
    done = link("-R", REPO, "-b", "main", "-H", HEAD, "-t", "Keep the split's height: once & for all", body=body)
    assert done.out.count("\n") == 1 and " " not in done.out.strip()
    address, fields = parts(done)
    assert address == f"https://github.com/{REPO}/compare/main...{HEAD}"
    assert fields == {"quick_pull": ["1"], "title": ["Keep the split's height: once & for all"], "body": [body]}


def test_link_joins_labels_and_takes_branches_with_a_slash(link):
    address, fields = parts(link("-R", REPO, "-b", "release/v2.1", "-H", f"{OWNER}:fix/split", "-t", "T", "-l", "after v2.1-stable", "-l", "c+d & e"))
    assert address == f"https://github.com/{REPO}/compare/release/v2.1...{OWNER}:fix/split"
    assert fields["labels"] == ["after v2.1-stable,c+d & e"]


def test_link_reads_the_description_from_a_file(link, tmp_path):
    path = tmp_path / "pull request text.md"
    path.write_text("From the file.\n")
    assert parts(link(*ARGS, body="from standard input", file=str(path)))[1]["body"] == ["From the file.\n"]


def test_link_encodes_each_part_as_the_tool_does(link):
    """Rule 527: the base keeps its slashes and the head its slashes and its colon, and every other character but a
    letter, a digit and _.-~ is written as %XX of its bytes in UTF-8, a space as %20, there and in each value of the
    query."""
    done = link("-R", REPO, "-b", "release/2.1+", "-H", f"{OWNER}:fix/a#b", "-t", "Half: 50% & more", "-l", "a b", "-l", "c&d", body="Line one.\nLine two + é?\n")
    assert done.status == 0, done.err
    address, _, query = done.out.removesuffix("\n").partition("?")
    assert address == f"https://github.com/{REPO}/compare/release/2.1%2B...{OWNER}:fix/a%23b"
    assert sorted(query.split("&")) == sorted(["quick_pull=1", "title=Half%3A%2050%25%20%26%20more", "body=Line%20one.%0ALine%20two%20%2B%20%C3%A9%3F%0A", "labels=a%20b%2Cc%26d"])


@pytest.mark.parametrize(
    ("args", "word"),
    [
        (("-R", "ducks", "-b", "main", "-H", f"{OWNER}:b", "-t", "T"), "owner/name"),
        (("-R", "pönd/ducks", "-b", "main", "-H", f"{OWNER}:b", "-t", "T"), "owner/name"),
        (("-R", REPO, "-b", "main", "-H", "split-only", "-t", "T"), "owner:branch"),
        (("-R", REPO, "-b", "main", "-H", f"{OWNER}:a:b", "-t", "T"), "owner:branch"),
        (("-R", REPO, "-b", "", "-H", f"{OWNER}:b", "-t", "T"), "base"),
        (("-R", REPO, "-b", "main", "-H", f"{OWNER}:b", "-t", " "), "title"),
        ((*ARGS, "-l", "a,b"), "label"),
        ((*ARGS, "-l", " "), "label"),
    ],
)
def test_link_refuses_what_cannot_make_an_address(link, args: tuple[str, ...], word: str):
    done = link(*args)
    assert done.status == 2 and word in done.err and done.out == "" and "Traceback" not in done.err


def test_link_names_only_the_first_problem(link):
    """Rule 527: of a repository, a base, a head, a title, a label and a file that are all wrong, the refusal names
    the repository alone."""
    done = link("-R", "pönd/ducks", "-b", "", "-H", "split-only", "-t", " ", "-l", "a,b", file="missing.md")
    assert (done.status, done.out, "owner/name" in done.err) == (2, "", True), done.err
    assert [word for word in ("base", "owner:branch", "title", "label", "cannot be read") if word in done.err] == []


def test_link_refuses_a_description_it_cannot_read_or_that_is_empty(link, tmp_path):
    for file in (str(tmp_path / "missing.md"), str(tmp_path)):
        done = link(*ARGS, file=file)
        assert done.status == 2 and "cannot be read" in done.err and "Traceback" not in done.err
    assert link(*ARGS, body=" \n").status == 2


def test_link_refuses_an_address_that_is_too_long_as_it_is_written(link):
    done = link(*ARGS, body="word " * 2000)
    assert done.status == 1 and "8,000" in done.err and done.out == ""
    assert done.err.startswith("coduck: the address is ") and done.err.endswith(" characters, over the 8,000 that GitHub is known to take; shorten the description\n")
    assert link(*ARGS, body="word " * 1000).status == 0
    # An é takes six characters in an address, %C3%A9, and an e one.
    assert link(*ARGS, body="é" * 1400).status == 1
    assert link(*ARGS, body="e" * 1400).status == 0


def test_link_runs_no_gh_and_needs_none(link, stand_in, tmp_path):
    with_gh = link(*ARGS)
    alone = link(*ARGS, env={"PATH": str(gh.only_git(tmp_path / "git-alone"))})

    assert (with_gh.status, with_gh.err, stand_in.starts()) == (0, "", [])
    assert with_gh.out.startswith(f"https://github.com/{REPO}/compare/main...{OWNER}:b?")
    assert sf.outcome(alone) == (0, with_gh.out, "")


# Rule 528: gh pr watch, against the stand-in of rule 529


def viewed(number: int, state: str = "OPEN", checks: tuple[tuple[str, str, str], ...] = (), contexts: tuple[tuple[str, str], ...] = (), reviews: tuple[tuple[str, str], ...] = (), comments: int = 0, head: str = "a" * 40, runs: tuple[dict, ...] = ()) -> dict:
    """A pull request as gh pr view gives it: its check runs, by name, status and conclusion or given whole, and its
    status contexts, by name and state; its reviews, by author and state; and so many comments."""
    rollup = [{"__typename": "CheckRun", "name": name, "status": status, "conclusion": conclusion} for name, status, conclusion in checks]
    rollup += [{"__typename": "CheckRun", **run} for run in runs]
    rollup += [{"__typename": "StatusContext", "context": name, "state": what} for name, what in contexts]
    return {
        "number": number,
        "state": state,
        "url": f"https://github.com/{REPO}/pull/{number}",
        "headRefOid": head,
        "statusCheckRollup": rollup,
        "reviews": [{"author": {"login": who}, "state": what} for who, what in reviews],
        "comments": [{"body": "A comment."}] * comments,
    }


class Forge:
    """The pull requests of the branch as the stand-in answers for them, and the watches of a test."""

    def __init__(self, coduck, stand_in: gh.Gh, cwd: Path):
        self.coduck = coduck
        self.stand_in = stand_in
        self.cwd = cwd
        self.running: list[subprocess.Popen[str]] = []
        self.lists([])

    def lists(self, found: list[tuple[int, str, str]]) -> None:
        """The pull requests of the branch as (number, state, owner of the head), listed as given."""
        self.stand_in.lists(gh.Reply([{"number": number, "state": state, "headRepositoryOwner": {"login": owner}} for number, state, owner in found]))

    def view(self, number: int, state: str = "OPEN", **shown) -> None:
        self.stand_in.views(number, gh.Reply(viewed(number, state, **shown)))

    def pull(self, number: int, state: str = "OPEN", owner: str = OWNER, **shown) -> None:
        self.view(number, state, **shown)
        self.lists([(number, state, owner)])

    def watch(self, *args: str, env: dict[str, str] | None = None, input: str | None = None) -> Result:
        """The command as it runs for the user, with its own time between two looks."""
        return self.coduck(self.cwd, "gh", "pr", "watch", "-R", REPO, "-H", HEAD, *args, env=self.stand_in.env() | (env or {}), input=input)

    def looks(self) -> int:
        return sum(start.args[:2] == ["pr", "list"] for start in self.stand_in.starts())

    def waited(self, *args: str) -> Result:
        """A watch that looks every second, run to its end."""
        done = subprocess.run(gh.watching("gh", "pr", "watch", "-R", REPO, "-H", HEAD, *args), cwd=self.cwd, env=os.environ | self.stand_in.env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90, check=False)
        return Result(done.returncode, done.stdout, done.stderr)

    def start(self, *args: str) -> subprocess.Popen[str]:
        """A watch that looks every second and is past its first look, so that it has read what the stand-in held
        until now."""
        before = self.looks()
        watching = subprocess.Popen(gh.watching("gh", "pr", "watch", "-R", REPO, "-H", HEAD, "-t", "90", *args), cwd=self.cwd, env=os.environ | self.stand_in.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.running.append(watching)
        for _ in range(600):
            if self.looks() >= before + 2:
                return watching
            assert watching.poll() is None, watching.communicate()
            time.sleep(0.1)
        raise AssertionError("the watch never looked twice")


@pytest.fixture
def forge(coduck, stand_in, anywhere):
    made = Forge(coduck, stand_in, anywhere)
    yield made
    for watching in made.running:
        if watching.poll() is None:
            watching.kill()
        watching.communicate(timeout=10)


def state_of(out: str) -> str:
    last = out.rstrip("\n").split("\n")[-1]
    assert last.startswith("state: "), out
    return last.removeprefix("state: ")


def asked(args: list[str]) -> tuple[list[str], dict[str, object]]:
    """The words of a start of gh and its options by their long names, each value given after its option or joined
    to it by =, the fields of the option json sorted."""
    words: list[str] = []
    options: dict[str, object] = {}
    rest = list(args)
    while rest:
        arg = rest.pop(0)
        if arg.startswith(DOUBLE) and "=" in arg:
            name, _, value = arg.removeprefix(DOUBLE).partition("=")
        elif arg.startswith(DOUBLE) or arg in LETTERS:
            name, value = LETTERS.get(arg, arg.removeprefix(DOUBLE)), rest.pop(0) if rest else ""
        else:
            words.append(arg)
            continue
        options[name] = sorted(value.split(",")) if name == "json" else value
    return words, options


def test_watch_now_says_there_is_no_pull_request(forge):
    done = forge.watch()
    assert done.status == 0, done.err
    assert done.out.split("\n")[0] == f"no pull request for {HEAD} in {REPO}"
    assert f"pr list -R {REPO} {DOUBLE}head {BRANCH} {DOUBLE}state all" in "\n".join(" ".join(start.args) for start in forge.stand_in.starts())


def test_watch_now_describes_the_pull_request(forge):
    forge.pull(
        412,
        head="0123456789abcdef" * 2 + "01234567",
        checks=(("Unit 3.12", "COMPLETED", "FAILURE"), ("Windows", "COMPLETED", "TIMED_OUT"), ("macOS", "IN_PROGRESS", ""), ("Format", "COMPLETED", "SUCCESS"), ("Pages", "COMPLETED", "SKIPPED"), ("Former", "COMPLETED", "STALE")),
        contexts=(("ci/extra", "ERROR"), ("ci/style", "SUCCESS"), ("ci/queue", "PENDING"), ("ci/needed", "EXPECTED")),
        reviews=(("mallard", "APPROVED"), ("teal", "CHANGES_REQUESTED"), ("eider", "PENDING")),
        comments=3,
    )
    out = forge.watch().out
    assert out.split("\n")[:5] == [
        f"pull request {REPO}#412 is open: https://github.com/{REPO}/pull/412",
        "head: 0123456789ab",
        "checks: 4 failed (Former, Unit 3.12, Windows, ci/extra), 3 running, 3 passed",
        "reviews: mallard approved, teal asked for changes",
        "comments: 3",
    ]


def test_watch_counts_a_stale_check_as_failed_and_no_longer_as_running(forge):
    """Rule 919: STALE is a conclusion, so GitHub changes that check run no more and a new result comes only with a
    new run: the check counts as failed, by name, and the checks are all finished once nothing else runs, which is
    news to a watch that waits for it."""
    forge.pull(412, checks=(("Former", "COMPLETED", "STALE"), ("Unit", "IN_PROGRESS", "")))
    while_one_runs = forge.watch().out
    forge.pull(412, checks=(("Former", "COMPLETED", "STALE"), ("Unit", "COMPLETED", "SUCCESS")))
    finished = forge.watch("-s", state_of(while_one_runs), "-t", "0")
    same = forge.watch("-s", state_of(finished.out), "-t", "0")

    assert while_one_runs.split("\n")[2] == "checks: 1 failed (Former), 1 running, 0 passed"
    assert (finished.status, finished.out.split("\n")[2]) == (0, "checks: 1 failed (Former), 0 running, 1 passed"), finished.err
    assert (same.status, same.out) == (1, "")


def run(workflow: str, name: str, conclusion: str, started: str, status: str = "COMPLETED") -> dict:
    return {"workflowName": workflow, "name": name, "status": status, "conclusion": conclusion, "startedAt": f"2026-11-02T08:15:{started}Z"}


CANCELLED_THEN_PASSED = (run("Layout", "Layout", "CANCELLED", "36"), run("Layout", "Layout", "SUCCESS", "41"))


@pytest.mark.parametrize(
    ("runs", "line"),
    [
        (CANCELLED_THEN_PASSED, "checks: 0 failed, 0 running, 1 passed"),
        (CANCELLED_THEN_PASSED[::-1], "checks: 0 failed, 0 running, 1 passed"),
        ((run("Checks", "Unit", "SUCCESS", "36"), run("Checks", "Unit", "FAILURE", "41")), "checks: 1 failed (Unit), 0 running, 0 passed"),
        ((run("Checks", "Unit", "FAILURE", "36"), run("Checks", "Unit", "", "41", status="IN_PROGRESS")), "checks: 0 failed, 1 running, 0 passed"),
        ((run("Checks", "Unit", "CANCELLED", "36"), run("Daily", "Unit", "SUCCESS", "41")), "checks: 1 failed (Unit), 0 running, 1 passed"),
        (({"workflowName": "Checks", "name": "Unit", "status": "QUEUED", "conclusion": ""}, run("Checks", "Unit", "FAILURE", "36")), "checks: 0 failed, 1 running, 0 passed"),
        (({"name": "Unit", "status": "COMPLETED", "conclusion": "FAILURE"}, {"name": "Unit", "status": "COMPLETED", "conclusion": "SUCCESS"}), "checks: 0 failed, 0 running, 1 passed"),
    ],
    ids=[
        "cancelled and then passed",
        "the newest listed first",
        "passed and then failed",
        "failed and then running again",
        "one name in two workflows",
        "queued again with no start time",
        "no start times, so the one listed last",
    ],
)
def test_watch_counts_a_check_by_its_run_that_started_last(forge, runs: tuple[dict, ...], line: str):
    forge.pull(810, runs=runs)
    assert forge.watch().out.split("\n")[2] == line


def test_watch_counts_a_status_context_and_a_check_run_of_one_name_as_two_checks(forge):
    forge.pull(810, checks=(("ci/style", "COMPLETED", "FAILURE"),), contexts=(("ci/style", "SUCCESS"),))
    assert forge.watch().out.split("\n")[2] == "checks: 1 failed (ci/style), 0 running, 1 passed"


def test_watch_takes_the_open_pull_request_of_the_forks_owner_else_the_newest(forge):
    forge.pull(7, owner="heron")
    assert forge.watch().out.startswith("no pull request")
    for number, state in ((8, "CLOSED"), (9, "MERGED"), (10, "OPEN"), (11, "CLOSED")):
        forge.view(number, state)
    forge.lists([(9, "MERGED", "Drake"), (8, "CLOSED", OWNER)])
    assert forge.watch().out.startswith(f"pull request {REPO}#9 is merged")
    forge.lists([(11, "CLOSED", OWNER), (10, "OPEN", OWNER), (9, "MERGED", OWNER)])
    assert forge.watch().out.startswith(f"pull request {REPO}#10 is open")


def test_watch_returns_at_once_when_the_state_it_was_given_is_no_longer_true(forge):
    before = state_of(forge.watch().out)
    forge.pull(412)
    done = forge.watch("-s", before, "-t", "0")
    assert done.status == 0 and done.out.startswith(f"pull request {REPO}#412 is open")
    for given in (state_of(done.out), f"state: {state_of(done.out)}"):
        same = forge.watch("-s", given, "-t", "0")
        assert same.status == 1 and same.out == "" and "no news" in same.err


RUNNING = (("Unit", "IN_PROGRESS", ""), ("Format", "IN_PROGRESS", ""))


@pytest.mark.parametrize(
    ("change", "after"),
    [
        ("opened", {}),
        ("one check failed while another runs", {"checks": (("Unit", "COMPLETED", "FAILURE"), ("Format", "IN_PROGRESS", ""))}),
        ("all checks finished", {"checks": (("Unit", "COMPLETED", "SUCCESS"), ("Format", "COMPLETED", "SUCCESS"))}),
        ("a review", {"checks": RUNNING, "reviews": (("mallard", "COMMENTED"),)}),
        ("a comment", {"checks": RUNNING, "comments": 1}),
        ("another head", {"checks": RUNNING, "head": "b" * 40}),
        ("merged", {"checks": RUNNING, "state": "MERGED"}),
    ],
)
def test_watch_wakes_on_what_matters(forge, change: str, after: dict):
    if change != "opened":
        forge.pull(412, checks=RUNNING)
    watching = forge.start("-s", state_of(forge.watch().out))
    forge.pull(412, **after)
    out, _ = watching.communicate(timeout=30)
    assert watching.returncode == 0 and out.startswith(f"pull request {REPO}#412 is") and state_of(out)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ({"checks": RUNNING}, {"checks": (("Unit", "IN_PROGRESS", ""), ("Format", "COMPLETED", "SUCCESS"))}),
        ({}, {"checks": (("Unit", "QUEUED", ""), ("Format", "QUEUED", ""))}),
        ({"checks": RUNNING}, {"checks": RUNNING, "reviews": (("eider", "PENDING"),)}),
    ],
)
def test_watch_sleeps_through_what_is_no_news(forge, before: dict, after: dict):
    forge.pull(412, **before)
    seen = state_of(forge.watch().out)
    forge.pull(412, **after)
    done = forge.watch("-s", seen, "-t", "0")
    assert done.status == 1 and "no news" in done.err


def test_watch_ends_at_its_limit_whatever_the_time_between_looks(forge):
    seen = state_of(forge.watch().out)
    started = time.monotonic()
    done = forge.watch("-s", seen, "-t", "2")
    assert done.status == 1 and "no news" in done.err and time.monotonic() - started < 30


def test_watch_refuses_times_that_make_no_wait(forge):
    done = forge.watch("-t", "-1")
    assert done.status == 2 and "seconds" in done.err and "Traceback" not in done.err


def test_watch_says_when_it_cannot_read_and_does_not_wait_for_ever(forge, tmp_path):
    forge.stand_in.lists(gh.Reply("not json"))
    now = forge.watch()
    assert now.status == 2 and now.err.startswith(UNREAD) and re.search(r"\bgh\b", now.err.removeprefix(UNREAD)), now.err
    limited = forge.waited("-s", "none", "-t", "2")
    assert limited.status == 2 and "cannot be read" in limited.err and "no news" not in limited.err
    started = time.monotonic()
    unlimited = forge.waited("-s", "none")
    assert unlimited.status == 2 and "cannot be read" in unlimited.err and time.monotonic() - started < 60
    # No gh at all: the PATH holds git alone.
    missing = forge.watch(env={"PATH": str(gh.only_git(tmp_path / "git-alone"))})
    assert sf.outcome(missing) == (1, "", f"coduck: {NO_GH}\n")


def test_watch_outlives_a_few_reads_that_fail(forge):
    watching = forge.start("-s", state_of(forge.watch().out))
    forge.stand_in.lists(gh.Reply("not json"))
    time.sleep(2.5)
    assert watching.poll() is None
    forge.pull(412)
    out, _ = watching.communicate(timeout=30)
    assert watching.returncode == 0 and out.startswith("pull request")


def test_watch_runs_plain_gh_with_the_users_environment(forge):
    """Rule 528: each look runs the gh of the PATH twice, pr list of the repository for the branch and then pr view of
    the pull request it takes, with the user's variables of gh as they are and standard input empty, whatever the
    command itself was given there."""
    forge.pull(412)

    done = forge.watch(env={"GH_TOKEN": "example-token"}, input="typed while it looks\n")

    starts = forge.stand_in.starts()
    assert done.status == 0, done.err
    assert [asked(start.args) for start in starts] == [
        (["pr", "list"], {"repo": REPO, "head": BRANCH, "state": "all", "limit": "200", "json": sorted(LISTED)}),
        (["pr", "view", "412"], {"repo": REPO, "json": sorted(VIEWED)}),
    ]
    assert [(start.env.get("GH_TOKEN"), start.env.get("GH_CONFIG_DIR"), start.stdin) for start in starts] == [("example-token", os.environ["GH_CONFIG_DIR"], "")] * 2


def broken(forge: Forge, failure: str) -> None:
    if failure == "gh fails":
        forge.stand_in.lists(gh.Reply(None, code=1, words="HTTP 502: the server is busy\n"))
    elif failure == "no JSON":
        forge.stand_in.lists(gh.Reply("<html>busy</html>\n"))
    else:
        forge.lists([(412, "OPEN", OWNER)])
        forge.stand_in.views(412, gh.Reply({key: value for key, value in viewed(412).items() if key != "state"}))


@pytest.mark.parametrize("failure", ["gh fails", "no JSON", "a field missing"])
def test_a_look_fails_where_gh_fails_prints_no_json_or_leaves_a_field_out(forge, failure: str):
    """Rule 528: without -s the first look that fails ends the command, and with -s the fifth in a row does."""
    broken(forge, failure)

    now = forge.watch()
    first = forge.looks()
    waited = forge.waited("-s", "none")

    assert (now.status, now.out, now.err.startswith(UNREAD), first) == (2, "", True, 1), now.err
    assert (waited.status, waited.out, waited.err.startswith(UNREAD), forge.looks() - first) == (2, "", True, 5), waited.err


# JSON nested deeper than Python's reader goes.
NESTED = "[" * 100_000 + "]" * 100_000
# Rules 911 and 912: what gh answers that a look cannot read, with the start of the words that say so.
UNREADABLE = {
    "a list nested too deep": "gh pr list gave no JSON: ",
    "a pull request nested too deep": "gh pr view gave no JSON: ",
    "a review that names no state": "the answer of gh pr view holds a review ",
    "a check that names no status, no conclusion and no state": "the answer of gh pr view holds a check ",
}


def unreadable(forge: Forge, failure: str) -> None:
    if failure == "a list nested too deep":
        forge.stand_in.lists(gh.Reply(NESTED))
        return
    answers = {
        "a pull request nested too deep": '{"reviews": ' + NESTED + "}",
        "a review that names no state": viewed(412) | {"reviews": [{"author": {"login": "mallard"}, "state": "APPROVED"}, {"author": {"login": "teal"}}]},
        "a check that names no status, no conclusion and no state": viewed(412) | {"statusCheckRollup": [{"__typename": "CheckRun", "name": "Layout"}]},
    }
    forge.lists([(412, "OPEN", OWNER)])
    forge.stand_in.views(412, gh.Reply(answers[failure]))


@pytest.mark.parametrize("failure", list(UNREADABLE))
def test_a_look_fails_on_json_nested_too_deep_and_on_an_entry_that_names_no_state(forge, failure: str):
    """Rule 911: JSON that gh prints nested deeper than Python's reader goes is JSON the look cannot read, for the
    list of the pull requests and for the pull request alike. Rule 912: so is a review that names no state, and a
    check that names no status, no conclusion and no state, since passing it over would drop what it says, and the
    words name the entry. Each fails the look as an answer that is no JSON does, with exit 2: at once without -s, at
    the fifth look in a row with -s, and never with a traceback."""
    unreadable(forge, failure)

    now = forge.watch()
    first = forge.looks()
    waited = forge.waited("-s", "none")

    assert (now.status, now.out, now.err.startswith(UNREAD + UNREADABLE[failure]), "Traceback" in now.err, first) == (2, "", True, False, 1), now.err
    assert (waited.status, waited.out, waited.err, forge.looks() - first) == (2, "", now.err, 5), waited.err


@pytest.mark.parametrize("head", [BRANCH, f"{OWNER}:", f":{BRANCH}"], ids=["no owner and no colon", "no branch", "no owner"])
def test_watch_refuses_a_head_that_is_not_owner_and_branch(forge, head: str):
    """Rule 528: a usage error, refused before gh runs."""
    done = forge.coduck(forge.cwd, "gh", "pr", "watch", "-R", REPO, "-H", head, env=forge.stand_in.env())
    assert (done.status, done.out, "owner:branch" in done.err, forge.stand_in.starts()) == (2, "", True, []), done.err
