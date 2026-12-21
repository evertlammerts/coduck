"""What the build of coduck gh and coduck docs decides that the tests of rules 521 to 529 leave open. CoDuck's options
of gh pr checkout joined to their letters are CoDuck's, -h among them is CoDuck's while no argument of gh came yet, and
one without its value is a usage error before gh runs; a usage error of CoDuck's own comes before the refusal without
gh, and the helps say so and what a watch sees. A watch whose look worked once ends with exit 1 when its time runs out
among looks that fail, since the time ran out after a look worked, and starts no look once its time is out; a field gh
answers as a value of another kind fails a look as a missing one does, down to each check and each review, and so do
a review whose state and a check whose status, conclusion and state are missing or null, and JSON nested deeper than
Python's reader goes, while a check that holds one of the three is read, one that is null beside it counting as
missing; a look that cannot be read ends with 2 also where nobody reads why; a gh that does not end is stopped after
GH_SECONDS and fails the look; an interrupt or SIGTERM stops the gh of the look under way with its group; a watch
splits its head at the first colon; and a pull request whose head has no owner is nobody's. gh pr link reads its FILE
in the folder -C names, refuses . and .. as names, and a description that is not UTF-8 is one that cannot be read. A
page is named by its name or its file's name alone, and coduck docs runs no recovery of the log. The gh of every test
is the stand-in of tests/ghfixtures.py."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import pytest

import ghfixtures as gh
import gitfixtures as g
import logfixtures as lf
import statefixtures as sf
from conftest import PRODUCT

BRANCH = "split-height"
NAME = f"{PRODUCT}:{BRANCH}"
NUMBER = 12
REPO = "pond/ducks"
OWNER = "drake"
HEAD = f"{OWNER}:keep-split-height"
UNREAD = "coduck: the pull request cannot be read: "
# JSON nested deeper than Python's reader goes.
NESTED = "[" * 100_000 + "]" * 100_000


@pytest.fixture
def stand_in(tmp_path: Path) -> gh.Gh:
    return gh.stand_in(tmp_path / "gh")


def pulled(repo: g.Repo) -> str:
    """The head of a pull request of origin, a commit after main that the clone holds under origin's tracking branch
    of the pull request's branch and on no local branch, with origin's main as the clone has it."""
    g.create_branch(repo.root, "incoming", "main")
    head = g.commit_on_main(repo, {"split.txt": "The split keeps its height.\n"}, "Keep the split as tall as its column", branch="incoming")
    g.fetched(repo.root, f"origin/{BRANCH}", head)
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    g.delete_branch(repo.root, "incoming")
    return head


def played(stand_in: gh.Gh, head: str) -> None:
    stand_in.play(gh.Checkout(BRANCH, head, "origin", f"refs/heads/{BRANCH}"), gh.View(gh.pull_request(NUMBER, "Keep the split", "", "main", head, BRANCH, g.ORIGIN)))


def test_coducks_options_joined_to_their_letters_after_checkout_are_coducks(repo, coduck, isolated, stand_in):
    played(stand_in, pulled(repo))

    made = coduck(repo.root, "gh", "pr", "checkout", "-lpage", f"-p{PRODUCT}", str(NUMBER), env=stand_in.env())

    assert made.status == 0, made.err
    assert [start.args for start in stand_in.starts()][:1] == [["pr", "checkout", str(NUMBER)]]
    assert g.read_review(sf.state_path(isolated), NAME).review.get("labels") == ["page"]


def test_h_among_coducks_options_before_ghs_first_argument_is_coducks(repo, coduck, isolated, stand_in):
    played(stand_in, pulled(repo))

    helped = coduck(repo.root, "gh", "pr", "checkout", "-l", "page", "-h", env=stand_in.env())

    assert (helped.status, helped.err, stand_in.starts()) == (0, "", [])
    assert helped.out.startswith("usage: coduck gh pr checkout ")


def test_coducks_option_without_its_value_is_a_usage_error_before_gh_runs(repo, coduck, isolated, stand_in):
    played(stand_in, pulled(repo))

    refused = coduck(repo.root, "gh", "pr", "checkout", "-l", env=stand_in.env())

    assert (refused.status, refused.out, stand_in.starts()) == (2, "", [])
    assert "-l" in refused.err and "Traceback" not in refused.err


@pytest.mark.parametrize(
    "args",
    [("pr", "watch", "-R", REPO, "-H", "drake"), ("pr", "watch", "-R", REPO, "-H", HEAD, "-t", "-1"), ("pr", "checkout", "-l")],
    ids=["a head that is not owner:branch", "a time that is no number of seconds", "an option of coduck without its value"],
)
def test_a_usage_error_comes_before_the_refusal_without_gh(coduck, isolated, tmp_path, args):
    """Rule 519 for every command: where CoDuck finds a usage error of its own and gh is not on the PATH either, the
    usage error is the one it says, exit 2."""
    alone = gh.only_git(tmp_path / "git-alone")

    refused = coduck(tmp_path, "gh", *args, env={"PATH": str(alone)})

    assert (refused.status, refused.out, refused.err.startswith("usage: coduck gh pr "), "not on the PATH" in refused.err) == (2, "", True, False), refused.err


def viewed(number: int, **changed: object) -> dict:
    return {"number": number, "state": "OPEN", "url": f"https://github.com/{REPO}/pull/{number}", "headRefOid": "a" * 40, "statusCheckRollup": [], "reviews": [], "comments": []} | changed


def listed(number: int, owner: object) -> gh.Reply:
    return gh.Reply([{"number": number, "state": "OPEN", "headRepositoryOwner": owner}])


def watched(coduck, stand_in: gh.Gh, cwd: Path, *args: str):
    return coduck(cwd, "gh", "pr", "watch", "-R", REPO, "-H", HEAD, *args, env=stand_in.env())


def test_a_watch_whose_look_worked_ends_with_exit_1_when_its_time_runs_out_among_looks_that_fail(coduck, isolated, stand_in, tmp_path):
    """Rule 528: exit 2 at the end of the time is for a watch none of whose looks worked."""
    stand_in.lists(listed(412, {"login": OWNER}))
    stand_in.views(412, gh.Reply(viewed(412)))
    seen = watched(coduck, stand_in, tmp_path).out.rstrip("\n").rsplit("\n", 1)[-1].removeprefix("state: ")
    before = len(stand_in.starts())

    watching = subprocess.Popen(gh.watching("gh", "pr", "watch", "-R", REPO, "-H", HEAD, "-s", seen, "-t", "4"), cwd=tmp_path, env=os.environ | stand_in.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        for _ in range(300):
            if any(start.args[:2] == ["pr", "view"] for start in stand_in.starts()[before:]):
                break
            time.sleep(0.05)
        stand_in.lists(gh.Reply("not json"))
        out, err = watching.communicate(timeout=60)
    finally:
        if watching.poll() is None:
            watching.kill()
            watching.communicate(timeout=10)

    lists = [start for start in stand_in.starts()[before:] if start.args[:2] == ["pr", "list"]]
    assert (watching.returncode, out, err) == (1, "", f"coduck: no news on the pull request of {HEAD} since {seen}\n")
    assert 2 <= len(lists) <= 5


@pytest.mark.parametrize(
    ("listing", "view"),
    [
        (gh.Reply([{"number": "412", "state": "OPEN", "headRepositoryOwner": {"login": OWNER}}]), viewed(412)),
        (listed(412, {"login": OWNER}), viewed(412, state=7)),
        (listed(412, {"login": OWNER}), viewed(412, reviews="none")),
        (gh.Reply({"number": 412}), None),
    ],
    ids=["a number as a text", "a state as a number", "reviews as a text", "an object for the list"],
)
def test_a_value_of_another_kind_fails_a_look_as_a_missing_field_does(coduck, isolated, stand_in, tmp_path, listing, view):
    stand_in.lists(listing)
    if view is not None:
        stand_in.views(412, gh.Reply(view))

    done = watched(coduck, stand_in, tmp_path)

    assert (done.status, done.out, done.err.startswith(UNREAD), "Traceback" in done.err) == (2, "", True, False), done.err


def test_a_watch_splits_its_head_at_the_first_colon(coduck, isolated, stand_in, tmp_path):
    """Rule 528, as the tool the command took over splits it: the branch is all after the first colon, which gh then
    looks for, where gh pr link refuses such a head."""
    stand_in.lists(gh.Reply([]))

    done = coduck(tmp_path, "gh", "pr", "watch", "-R", REPO, "-H", f"{OWNER}:a:b", env=stand_in.env())

    assert sf.outcome(done) == (0, f"no pull request for {OWNER}:a:b in {REPO}\nstate: none\n", "")
    (start,) = stand_in.starts()
    assert start.args[start.args.index("-" * 2 + "head") + 1] == "a:b"


def test_a_pull_request_whose_head_has_no_owner_is_nobodys(coduck, isolated, stand_in, tmp_path):
    stand_in.lists(listed(9, None))

    done = watched(coduck, stand_in, tmp_path)

    assert sf.outcome(done) == (0, f"no pull request for {HEAD} in {REPO}\nstate: none\n", "")
    assert [start.args[:2] for start in stand_in.starts()] == [["pr", "list"]]


# The command in a child Python whose looks stop each gh after one second.
BOUNDED = "import sys\nfrom coduck import cli, gh\ngh.GH_SECONDS = 1\nsys.exit(cli.main(sys.argv[1:]))\n"


def test_a_gh_that_does_not_end_is_stopped_after_gh_seconds_and_the_look_fails(coduck, isolated, stand_in, tmp_path):
    """Rule 528: gh is never waited on without a bound. The stand-in's pr list reads its answer from a pipe that
    nothing writes, so it waits for ever; the look stops it with its group and fails, and once the command has ended no
    process holds the pipe open to read it."""
    stand_in.listed.unlink(missing_ok=True)
    os.mkfifo(stand_in.listed)
    started = time.monotonic()

    done = subprocess.run([sys.executable, "-c", BOUNDED, "gh", "pr", "watch", "-R", REPO, "-H", HEAD], cwd=tmp_path, env=os.environ | stand_in.env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)

    assert (done.returncode, done.stdout, done.stderr) == (2, "", f"{UNREAD}gh pr list could not run: it did not end within 1 seconds, so it was stopped\n")
    assert time.monotonic() - started < 30
    assert [start.args[:2] for start in stand_in.starts()] == [["pr", "list"]]
    with pytest.raises(OSError):
        os.open(stand_in.listed, os.O_WRONLY | os.O_NONBLOCK)


def test_link_refuses_a_description_that_is_not_utf_8_as_one_it_cannot_read(coduck, stand_in, tmp_path):
    description = tmp_path / "description.md"
    description.write_bytes(b"Caf\xe9 au lait.\n")

    done = coduck(tmp_path, "gh", "pr", "link", "-R", REPO, "-b", "main", "-H", HEAD, "-t", "Coffee", str(description), env=stand_in.env())

    assert (done.status, done.out, "cannot be read" in done.err, "Traceback" in done.err) == (2, "", True, False), done.err
    assert stand_in.starts() == []


@pytest.mark.parametrize("page", ["concepts.md.md", "Concepts", ".md", "index/", "./index"])
def test_a_page_is_named_by_its_name_or_its_files_name_alone(coduck, tmp_path, page):
    refused = coduck(tmp_path, "docs", page)

    assert sf.outcome(refused) == (1, "", f"coduck: there is no page {page}; coduck docs lists them\n")


def test_docs_runs_no_recovery_of_the_log(coduck, isolated, note, tmp_path):
    """Rule 522: coduck docs reads no state repository, so a log that ends in a record cut short, which any other
    command cuts back, stays as it is after it."""
    sf.seed(isolated, lf.FILES)
    coduck.ok(tmp_path, "issue", "comment", lf.ISSUE, note("Pending in the log."))
    log = lf.log_file()
    frame = lf.framed({"kind": "entry", "format": lf.FORMAT, "entry": lf.entries(log)[-1] | {"id": "f" * 32}})
    log.write_bytes(log.read_bytes() + frame[: len(frame) - 1])
    torn = log.read_bytes()

    printed = [coduck(tmp_path, "docs", *page) for page in ((), ("index",))]
    kept = log.read_bytes() == torn
    recovered = coduck(tmp_path, "issue", "list")

    assert [ran.status for ran in printed] == [0, 0]
    assert kept
    assert recovered.status == 0, recovered.err
    assert log.read_bytes() != torn, "the log was one that recovery cuts back"


def help_of(coduck, cwd: Path, *words: str) -> str:
    return " ".join(coduck.ok(cwd, *words, "-h").out.split())


def test_the_helps_of_checkout_and_watch_say_what_holds(coduck, tmp_path):
    """The refusal without gh comes after a usage error of CoDuck's own, and a watch compares each look with the state
    it was given alone, so a change undone between two looks is no news."""
    checkout, watch = help_of(coduck, tmp_path, "gh", "pr", "checkout"), help_of(coduck, tmp_path, "gh", "pr", "watch")

    assert ("refuses before anything else" in checkout, "after a usage error of its own" in checkout) == (False, True)
    assert ("nothing between two runs is missed" in watch, "undone between two looks" in watch) == (False, True)


def test_link_reads_its_file_in_the_folder_that_c_names(coduck, stand_in, tmp_path):
    started, named = tmp_path / "started", tmp_path / "named"
    for folder, said in ((started, "From where it started.\n"), (named, "From the folder -C names.\n")):
        folder.mkdir()
        (folder / "description.md").write_text(said)

    done = coduck(started, "-C", str(named), "gh", "pr", "link", "-R", REPO, "-b", "main", "-H", HEAD, "-t", "Split", "description.md", env=stand_in.env())

    assert done.status == 0, done.err
    assert urllib.parse.parse_qs(done.out.strip().partition("?")[2])["body"] == ["From the folder -C names.\n"]


@pytest.mark.parametrize(
    ("given", "word"),
    [(("-R", "../x"), "owner/name"), (("-R", "./x"), "owner/name"), (("-R", "x/.."), "owner/name"), (("-R", "x/."), "owner/name"), (("-H", "..:split"), "owner:branch"), (("-H", ".:split"), "owner:branch")],
)
def test_link_refuses_a_dot_or_two_as_a_name(coduck, stand_in, tmp_path, given, word):
    values = dict(zip(("-R", "-b", "-H", "-t"), (REPO, "main", HEAD, "Split"), strict=True)) | dict([given])

    done = coduck(tmp_path, "gh", "pr", "link", *(part for pair in values.items() for part in pair), "-", input="Splits.\n", env=stand_in.env())

    assert (done.status, done.out, word in done.err) == (2, "", True), done.err


def run_of(name: object, **changed: object) -> dict:
    return {"__typename": "CheckRun", "name": name, "status": "COMPLETED", "conclusion": "SUCCESS"} | changed


@pytest.mark.parametrize(
    ("owner", "view"),
    [
        ({"login": OWNER}, viewed(412, statusCheckRollup=[run_of("Unit", conclusion=["FAILURE"])])),
        ({"login": OWNER}, viewed(412, statusCheckRollup=[run_of("Unit"), None])),
        ({"login": OWNER}, viewed(412, statusCheckRollup=[run_of(7)])),
        ({"login": OWNER}, viewed(412, statusCheckRollup=[run_of("Unit", startedAt=5)])),
        ({"login": OWNER}, viewed(412, reviews=[None])),
        ({"login": OWNER}, viewed(412, reviews=[{"author": {"login": 7}, "state": "APPROVED"}])),
        ({"login": OWNER}, viewed(412, reviews=[{"author": {"login": "mallard"}, "state": ["APPROVED"]}])),
        ({"login": 7}, viewed(412)),
        ({"login": OWNER}, viewed(412, reviews=[{}])),
        ({"login": OWNER}, viewed(412, reviews=[{"author": {"login": "mallard"}, "state": None}])),
        ({"login": OWNER}, viewed(412, statusCheckRollup=[{}])),
        ({"login": OWNER}, viewed(412, statusCheckRollup=[run_of("Unit"), {"__typename": "CheckRun", "name": "Layout", "status": None, "conclusion": None}])),
        ({"login": OWNER}, '{"reviews": ' + NESTED + "}"),
    ],
    ids=[
        "a conclusion as a list",
        "a check that is null",
        "a name as a number",
        "a start as a number",
        "a review that is null",
        "an author as a number",
        "a review's state as a list",
        "an owner as a number",
        "an empty review",
        "a review whose state is null",
        "an empty check",
        "a check whose status and conclusion are null",
        "a view nested too deep",
    ],
)
def test_malformed_data_inside_an_answer_fails_the_look(coduck, isolated, stand_in, tmp_path, owner, view):
    """Rules 528, 911 and 912: what gh answers is read down to each check and each review, and anything of another
    kind fails the look, which is said and never a traceback, and drops no entry silently; so do a review that names
    no state, a check that names no status, no conclusion and no state, and JSON nested deeper than Python's reader
    goes."""
    stand_in.lists(listed(412, owner))
    stand_in.views(412, gh.Reply(view))

    done = watched(coduck, stand_in, tmp_path)

    assert (done.status, done.out, done.err.startswith(UNREAD), "Traceback" in done.err) == (2, "", True, False), done.err


def test_a_check_that_holds_one_of_its_three_fields_is_read(coduck, isolated, stand_in, tmp_path):
    """Rule 912: a check says how it stands by its status, its conclusion or its state, and one of them is enough."""
    stand_in.lists(listed(412, {"login": OWNER}))
    stand_in.views(412, gh.Reply(viewed(412, statusCheckRollup=[{"name": "Unit", "conclusion": "SUCCESS"}, {"name": "Layout", "status": "IN_PROGRESS"}, {"context": "ci/style", "state": "FAILURE"}])))

    done = watched(coduck, stand_in, tmp_path)

    assert (done.status, done.err) == (0, "")
    assert done.out.split("\n")[2] == "checks: 1 failed (ci/style), 1 running, 1 passed"


def test_a_field_of_a_check_that_is_null_counts_as_missing(coduck, isolated, stand_in, tmp_path):
    """Rule 912: a check whose status and conclusion are null is read by its state, and one whose status is null by
    its conclusion, as where gh left those fields out, so that neither counts as running at every look; and of two
    runs of a check, the one whose status and start are null is none that still waits to start, so the run that
    started is the last."""
    rollup = [
        {"context": "ci/lint", "state": "SUCCESS", "status": None, "conclusion": None},
        {"name": "Docs", "status": None, "conclusion": "SUCCESS"},
        {"name": "Unit", "status": None, "conclusion": "FAILURE", "startedAt": None},
        {"name": "Unit", "status": "COMPLETED", "conclusion": "SUCCESS", "startedAt": "2026-12-01T10:00:00Z"},
    ]
    stand_in.lists(listed(412, {"login": OWNER}))
    stand_in.views(412, gh.Reply(viewed(412, statusCheckRollup=rollup)))

    done = watched(coduck, stand_in, tmp_path)

    assert (done.status, done.err) == (0, "")
    assert done.out.split("\n")[2] == "checks: 0 failed, 0 running, 3 passed"


def test_a_look_that_cannot_be_read_ends_with_2_where_nobody_reads_why(coduck, isolated, stand_in, tmp_path):
    """Rules 528 and 910: the exit status of a look that failed is 2 whoever reads standard error."""
    stand_in.lists(listed(412, {"login": OWNER}))
    stand_in.views(412, gh.Reply(viewed(412, reviews=[{}])))
    reader, writer = os.pipe()
    os.close(reader)
    try:
        done = subprocess.run(coduck.command("gh", "pr", "watch", "-R", REPO, "-H", HEAD), cwd=tmp_path, env=os.environ | stand_in.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=writer, text=True, timeout=60, check=False)
    finally:
        os.close(writer)

    assert (done.returncode, done.stdout) == (2, "")


def test_a_list_nested_too_deep_fails_the_look(coduck, isolated, stand_in, tmp_path):
    """Rule 911: the list of the pull requests is read as the pull request is."""
    stand_in.lists(gh.Reply(NESTED))

    done = watched(coduck, stand_in, tmp_path)

    assert sf.outcome(done) == (2, "", f"{UNREAD}gh pr list gave no JSON: it is nested deeper than CoDuck reads\n")


def test_a_watch_starts_no_look_once_its_time_is_out(coduck, isolated, stand_in, tmp_path):
    """Rule 528: a look under way is finished, but none starts at or after the limit: with a look a second and two
    seconds, the looks are at the start and a second later."""
    stand_in.lists(gh.Reply([]))

    done = subprocess.run(gh.watching("gh", "pr", "watch", "-R", REPO, "-H", HEAD, "-s", "none", "-t", "2"), cwd=tmp_path, env=os.environ | stand_in.env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)

    assert (done.returncode, done.stdout) == (1, ""), done.stderr
    assert 1 <= len(stand_in.starts()) <= 2


@pytest.mark.parametrize(("sent", "code"), [(signal.SIGINT, 130), (signal.SIGTERM, -signal.SIGTERM)], ids=["an interrupt", "SIGTERM"])
def test_a_signal_stops_the_gh_of_the_look_under_way_with_its_group(coduck, isolated, stand_in, tmp_path, sent, code):
    """Rule 528: gh runs in a group of its own, which a signal to the command does not reach; the command stops it
    before it ends, with 130 on an interrupt and by the signal itself on SIGTERM, and says no traceback."""
    stand_in.listed.unlink(missing_ok=True)
    os.mkfifo(stand_in.listed)
    watching = subprocess.Popen(gh.watching("gh", "pr", "watch", "-R", REPO, "-H", HEAD), cwd=tmp_path, env=os.environ | stand_in.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        for _ in range(300):
            if stand_in.starts():
                break
            time.sleep(0.05)
        time.sleep(0.3)
        watching.send_signal(sent)
        _, err = watching.communicate(timeout=30)
        try:
            held = os.open(stand_in.listed, os.O_WRONLY | os.O_NONBLOCK)
        except OSError:
            left = False
        else:
            os.close(held)
            left = True
    finally:
        if watching.poll() is None:
            watching.kill()
            watching.communicate(timeout=10)

    assert stand_in.starts(), "the watch started gh"
    assert (watching.returncode, "Traceback" in err, left) == (code, False, False), err
