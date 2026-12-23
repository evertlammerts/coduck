"""Rules 940 to 949: a project sync that creates its parent issue. Its side of GitHub names no issue that is there:
`create_parent_under` names the issue under which a new one is created, `create_parent_in` the repository for one
that is created under no issue, or both. The parent issue of such a sync config is the issue that the twin field of
its project names. While that field is empty, the plan holds the create of the parent issue, from the title and the
brief of the project, its link under the issue that the sync config names, and the creates of the board, and one
round of a sync run makes them: the create goes as every create does, the twin field of the project is written by
the maker of project set, and from then on the sync config is a project sync with a parent issue, by the rules 873
to 895. The link is a step of its own, made once: a parent issue that a person unlinked later is left where it is,
and a link that GitHub refused is a failure of the sync attribute parent of the pair of the project, which stays
until coduck gh sync retry.

Each test runs the commands in the child Python of tests/ghsyncfixtures.py with no pause after a write, against the
stand-in for GitHub of tests/ghapi.py. No test reaches GitHub. The format of the keys is held by the tables of
tests/syncconfigcases.py, and a project sync with a parent issue that is there by tests/oracle/test_gh_sync_parent.py
and tests/oracle/test_gh_sync_parent_pair.py, whose helpers these tests share."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import test_gh_sync_parent as tp
import test_gh_sync_watch as tw
from test_gh_sync_parent import (
    ASK,
    BOARD_FILE,
    BRIEF,
    KEY,
    LINK,
    LINKS,
    LIST,
    NAME,
    NOTES,
    ONE,
    PROJECT,
    TITLE,
    WORK,
    board,
    came,
    edited,
    issue,
    kept_failures,
    node,
    planned,
    report,
    run,
    seeded,
    sent,
)

import ghapi
import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
from coduck import syncdb
from coduck.syncvalues import Base
from conftest import environment

# The issue under which the parent issue of the tests is created, the first issue of the repository WORK, and the
# parent issue that the first create of a test makes there.
ABOVE, MADE = f"{WORK}#1", f"{WORK}#2"
# What the pairs cache keeps the link of the parent issue under, for the sync config of the tests.
SLOT = f"parent {NAME}"
# The Issues list of CoDuck's page with the filter of the sync config of the tests, which keeps the issues of the
# board that get a twin, and which a plan that creates twins of them gives to look at.
BOARD_PAGE = f"http://localhost:8090/issues?q=no%3Atwin+project%3A{PROJECT}+-state%3Ainbox%2Cproposed&state=all"
KILLED = -9
# What GitHub refuses a link with once an issue holds a hundred sub-issues, as the stand-in is told to answer.
LIMIT = {"data": {"addSubIssue": None}, "errors": [{"type": "VALIDATION", "message": "Parent issue may not have more than 100 sub-issues"}]}
REFUSED = "GitHub refused: Parent issue may not have more than 100 sub-issues"
# The child Python of a sync run that is killed where its local issue store writes the twin field of the project:
# before the store wrote it, or once it wrote it and before the sync run went on.
FIELD_CUT = """import os, signal, sys
from coduck import cli, syncrun, syncstores
syncrun.WRITE_PAUSE = 0
syncrun.DOUBT_SECONDS = 0
def cut(self, *given, made=syncstores.CoduckStore.pair_project):
    if {before}:
        os.kill(os.getpid(), signal.SIGKILL)
    made(self, *given)
    os.kill(os.getpid(), signal.SIGKILL)
syncstores.CoduckStore.pair_project = cut
sys.exit(cli.main(sys.argv[1:]))
"""
# The child Python of a command during which a person types another command of coduck: once the command read its
# sync config with the twin field of the project as it was, and before it reaches both sides for its look.
MEANWHILE = """import subprocess, sys
from coduck import cli, syncrun
syncrun.WRITE_PAUSE = 0
syncrun.DOUBT_SECONDS = 0
def after(*given, reached=syncrun.sides_of, **named):
    subprocess.run([sys.executable, "-c", "import sys; from coduck import cli; sys.exit(cli.main(sys.argv[1:]))", *{typed}], check=True, stdout=subprocess.DEVNULL)
    return reached(*given, **named)
syncrun.sides_of = after
sys.exit(cli.main(sys.argv[1:]))
"""


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


@pytest.fixture
def watch(sync, tmp_path) -> Iterator:
    """Starts a watch of the sync config that the tests of the watch name, with no poll while a test goes; after
    the test it has ended."""
    going: list[tw.Watching] = []

    def start() -> tw.Watching:
        going.append(tw.Watching(sync, tmp_path, tmp_path / f"watch-{len(going)}.err", (tw.NAME,), tw.NEVER))
        return going[-1]

    yield start
    for running in going:
        running.stop()


def creating(under: str | None = ABOVE, into: str | None = None, create_in: str | None = None, more: str = "") -> str:
    """The smallest project sync that creates its parent issue: the project of the tests, with the issue under
    which the parent issue is created, the repository in which it is created and the one for a new twin, each
    where one is given; and after it the tables given."""
    keys = {"create_parent_under": under, "create_parent_in": into, "create_in": create_in}
    github = "".join(f'{key} = "{value}"\n' for key, value in keys.items() if value is not None)
    return f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\n{github}' + (f"\n{more}" if more else "")


def hub(sync: gs.Sync) -> str:
    """The two repositories of the tests, and in the first of them the issue under which the parent issue is
    created; answers its address."""
    sync.github.repo(WORK)
    sync.github.repo(NOTES)
    return sync.github.issue(WORK, "Roadmap")


def started(sync: gs.Sync, isolated, issues: dict[str, str], on_board: tuple[str, ...], config: str | None = None, name: str = NAME, project: str | None = None) -> Path:
    """A state repository with the issues given and the project of the tests, which names no twin, with the issues
    named on its board, or the file of it given; GitHub with the two repositories and the issue to create under
    where they are not there yet; and the smallest project sync that creates its parent issue, or the one given,
    registered; answers the state repository."""
    store = seeded(isolated, issues, on_board, project=board(*on_board, twin=None) if project is None else project)
    if WORK not in sync.github.holds()["repos"]:
        hub(sync)
    sync.registered(name, creating() if config is None else config)
    return store


def twin_field(store: Path) -> str | None:
    """What the twin field of the project of the tests names, None where the project has none."""
    found = re.search(r"^twin: (.+)$", sf.file_at(store, BOARD_FILE), re.MULTILINE)
    return None if found is None else found[1]


def of_project(found: dict) -> list[tuple]:
    """What a report says was written to GitHub for the pair of the project: each sync attribute with its value
    before and after."""
    return [(one["attribute"], one["from"], one["to"]) for one in found["pushed"] if one["local"] == KEY]


def steps_of(plan: dict, *words: str) -> list[tuple]:
    """The steps of the document of a plan, all of them or those of the words given: the word, the local issue, the
    twin and where."""
    return [(one["step"], one["local"], one["github"], one["where"]) for one in plan["steps"] if not words or one["step"] in words]


def logged(word: str, name: str = NAME) -> list[tuple]:
    """What the sync log of a sync config says of the steps of the word: of each entry, what became of the step,
    its local issue and its twin."""
    return [(entry["result"], entry["local"], entry["github"]) for entry in syncdb.Db().log(name) if entry["step"] == word]


def new(sync: gs.Sync, cwd: Path, text: str, *options: object, name: str = NAME) -> tuple[int, str, str]:
    """What coduck gh sync new answers for the sync config of the text, with the options given before the name."""
    return sf.outcome(sync.run(cwd, "gh", "sync", "new", *options, name, sync.written(name, text)))


def child(sync: gs.Sync, cwd: Path, code: str, *args: object, **constants: float) -> subprocess.CompletedProcess:
    """Runs coduck with the arguments in a child Python: that of the code given, or that of the tests with the
    constants of coduck.syncrun given set first."""
    command = [sys.executable, "-c", code, *map(str, args)] if code else gh.syncing(*args, **constants)
    return subprocess.run(command, cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)


def base_of(attribute: str) -> Base | None:
    held = tp.pair_of(KEY)
    return None if held is None else held.base.get(attribute)


def listed_side(sync: gs.Sync, cwd: Path, name: str = NAME) -> str | None:
    """What coduck gh sync list -j gives as the side of GitHub of a sync config."""
    return next(one["github"] for one in json.loads(sync.run(cwd, "gh", "sync", "list", "-j").out)["configs"] if one["name"] == name)


TWO = {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")}


# ==== the first plan and the first sync run


def test_the_first_plan_shows_the_create_of_the_parent_issue_its_link_and_the_creates_of_the_board(sync, isolated, tmp_path):
    """Rule 941: while the twin field of the project is empty, the plan of a project sync that creates its parent
    issue holds, as the first of its creates, the create of that issue for the pair of the project, in the
    repository of the issue that the sync config names, then its link under that issue, with the sync attribute
    parent, and then the creates of the board, in the repository for a new twin. The lines print them in the words
    of every create and of every link, and the last lines count the parent issue among the issues created on
    GitHub and the link as one relation changed there, and give the page of the board to look at the issues first.
    The plan holds no step that pairs the project, and writes nothing. A sync config that names a repository alone
    plans no link, and one that names both creates the parent issue in that repository and links it under the
    issue of the other."""
    store = started(sync, isolated, TWO, tuple(TWO))
    sync.registered("bare", creating(under=None, into=NOTES))
    sync.registered("both", creating(into=NOTES, create_in=WORK))
    before = (sf.main(store), sync.github.holds())

    plan = planned(sync, tmp_path)
    lines = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    bare, both = planned(sync, tmp_path, name="bare"), planned(sync, tmp_path, name="both")

    assert plan["steps"] == [
        {"step": "create-github", "local": KEY, "github": None, "attribute": None, "from": None, "to": None, "where": WORK},
        {"step": "link", "local": KEY, "github": None, "attribute": "parent", "from": None, "to": ABOVE, "where": ABOVE},
        {"step": "create-github", "local": "1-fold-accents", "github": None, "attribute": None, "from": None, "to": None, "where": WORK},
        {"step": "create-github", "local": "2-sort-by-date", "github": None, "attribute": None, "from": None, "to": None, "where": WORK},
    ]
    assert plan["sets"] == {"gh": [], "local": [{"local": "1-fold-accents"}, {"local": "2-sort-by-date"}], "paired": [], "missing_remote": [{"local": "1-fold-accents"}, {"local": "2-sort-by-date"}], "missing_local": []}
    assert lines[:7] == [
        f"sync config {NAME}: 0 issues on GitHub and 2 local issues in its sync sets, 0 pairs",
        f"  create on GitHub  {KEY}  in {WORK}",
        f"  link under {ABOVE}  {KEY}",
        f"  create on GitHub  1-fold-accents  in {WORK}",
        f"  create on GitHub  2-sort-by-date  in {WORK}",
        "A sync run would create 3 issues on GitHub and 0 issues locally.",
        "It would change 1 relation on GitHub and 0 relations locally.",
    ]
    assert (plan["links"], lines[7:]) == ({"local": BOARD_PAGE, "github": None, "shown_too_many": 0, "cannot_leave_out": ["an issue that is only a part of an issue on a board"]}, ["To look at them first:", f"  on this machine  {BOARD_PAGE}"])
    assert steps_of(bare) == [("create-github", KEY, None, NOTES), ("create-github", "1-fold-accents", None, NOTES), ("create-github", "2-sort-by-date", None, NOTES)]
    assert steps_of(both) == [("create-github", KEY, None, NOTES), ("link", KEY, None, ABOVE), ("create-github", "1-fold-accents", None, WORK), ("create-github", "2-sort-by-date", None, WORK)]
    assert (plan["creates_left"], plan["open_items"], (sf.main(store), sync.github.holds())) == (0, [], before)


def test_the_first_sync_run_creates_the_parent_issue_from_the_project_and_writes_its_twin(sync, isolated, tmp_path):
    """Rule 942: the first sync run creates the parent issue as every twin is created: with the title of the
    project, its brief as the text, no label, no assignee and no state, in one request; the first entry of the step
    is committed with the title before the request and the second with the address once GitHub answered; then the
    twin field of the project is written, by the maker of project set; and then the step is done and the pair of
    the project is committed with its sync base. A sync run whose standard input is no terminal prints the plan
    and writes nothing. Rule 941: the parent issue is no issue of the board, so a plan that creates it alone gives
    no page to look at first. The next plan holds the pair and no step."""
    store = started(sync, isolated, {}, ())

    alone = planned(sync, tmp_path)
    unasked = run(sync, tmp_path)
    untouched = (sf.file_at(store, BOARD_FILE), sorted(sync.github.holds()["issues"]))
    found = report(sync, tmp_path)
    again = planned(sync, tmp_path)

    made = sync.github.state_of(MADE)
    assert (unasked.status, f"  create on GitHub  {KEY}  in {WORK}" in unasked.out.splitlines(), untouched) == (3, True, (board(twin=None), [ABOVE]))
    assert (alone["links"], "To look at them first:" in unasked.out) == ({"local": None, "github": None}, False)
    assert found["created"] == {"local": [], "github": [{"local": KEY, "github": MADE, "where": WORK}]}
    assert [one.body for one in sent(sync, 0, "create")] == [{"title": TITLE, "body": BRIEF, "labels": [], "assignees": []}]
    assert (made["title"], made["body"], made["state"], made["labels"], made["assignees"]) == (TITLE, BRIEF, "open", [], [])
    assert (sf.file_at(store, BOARD_FILE), sf.subjects(store)[0]) == (sf.project(TITLE, product=ONE, text=BRIEF, twin=MADE), f"set twin of project {PROJECT} to {MADE}")
    assert logged("create-github") == [("begun", KEY, None), ("answered", KEY, MADE), ("done", KEY, MADE)]
    assert [entry["after"]["title"] for entry in syncdb.Db().log(NAME) if entry["step"] == "create-github"] == [TITLE] * 3
    assert logged("pair-project") == []
    held = tp.pair_of(KEY)
    assert held is not None and (held.twin, dict(held.base)) == (MADE, {"title": Base(TITLE, TITLE), "text": Base(BRIEF, BRIEF), "state": Base("open", "open"), SLOT: Base(ABOVE, ABOVE)})
    assert (again["steps"], again["sets"]["paired"], found["status"], found["failures"]) == ([], [{"local": KEY, "github": MADE}], 0, [])


def test_the_first_sync_run_creates_the_board_as_sub_issues_of_the_new_parent_issue(sync, isolated, tmp_path):
    """Rule 943: from its create on, in the same round, the sync run takes the new issue as its parent issue: each
    twin of the board that it creates next is linked under it as the twin of a project sync with a parent issue
    is, and its pair holds that both are in the project. The requests come in the order of the plan: the create of
    the parent issue, its link, and then each twin with its link."""
    store = started(sync, isolated, TWO, tuple(TWO))

    found = report(sync, tmp_path)
    again = planned(sync, tmp_path)

    first, second = f"{WORK}#3", f"{WORK}#4"
    assert found["created"]["github"] == [{"local": KEY, "github": MADE, "where": WORK}, {"local": "1-fold-accents", "github": first, "where": WORK}, {"local": "2-sort-by-date", "github": second, "where": WORK}]
    assert (sync.github.sub_issues(ABOVE), sync.github.sub_issues(MADE)) == ([MADE], [first, second])
    assert [one.op for one in sent(sync, 0, "create", LINK)] == ["create", LINK, "create", LINK, "create", LINK]
    assert [tp.variables(one) for one in sent(sync, 0, LINK)] == [{"parent": node(sync, ABOVE), "child": node(sync, MADE)}, {"parent": node(sync, MADE), "child": node(sync, first)}, {"parent": node(sync, MADE), "child": node(sync, second)}]
    assert (twin_field(store), sf.file_at(store, "issues/1-fold-accents.md")) == (MADE, issue("Fold accents", twin=first))
    held = tp.pair_of("1-fold-accents")
    assert held is not None and held.base[f"projects {PROJECT} {MADE}"] == Base(True, True)
    assert (found["status"], found["failures"], again["steps"], [one["github"] for one in again["sets"]["gh"]]) == (0, [], [], [first, second])


def test_a_twin_that_was_there_is_linked_by_the_next_round(sync, isolated, tmp_path):
    """Rule 941: in the plan that creates the parent issue, an issue of the board that has a twin already gets no
    step of the project, since there is no parent issue to link it under yet. The next round of that sync run,
    which reads the new parent issue and its sub-issues, links the twin under it, as a pair whose sync base says
    nothing of the project is put in on the side that is out (rule 770). The edits of the pairs cache stand before
    the creates, as in every plan."""
    hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, ("1-fold-accents",))

    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path)

    made = f"{WORK}#3"
    assert steps_of(plan) == [("found", "1-fold-accents", twin, None), ("create-github", KEY, None, WORK), ("link", KEY, None, ABOVE)]
    assert tp.membership(found) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert (twin_field(store), sync.github.sub_issues(made), sync.github.sub_issues(ABOVE), found["status"]) == (made, [twin], [made], 0)
    assert [entry["step"] for entry in syncdb.Db().log(NAME) if entry["step"] in ("create-github", "link", "put-in") and entry["result"] == "begun"] == ["create-github", "link", "put-in"]


@pytest.mark.parametrize("cut", [False, True], ids=["in one sync run", "cut off before it was closed"])
def test_the_issue_of_a_closed_project_is_created_closed(sync, isolated, tmp_path, cut):
    """Rule 942: GitHub makes every issue open, so the issue of a closed project is created open and closed as
    completed by a write of its own in that sync run, which the report lists among what was written to GitHub. A
    sync run that was cut off between the two left the pair with a sync base of an open issue, so the next plan
    shows that write, and the sync run that follows makes it."""
    store = started(sync, isolated, {}, (), project=board(twin=None, state="closed"))
    if cut:
        sync.github.cut("update", "before")
        killed = run(sync, tmp_path, "-y")
        between = (killed.status, sync.github.state_of(MADE)["state"], base_of("state"), [(one["step"], one["local"], one["attribute"], one["from"], one["to"]) for one in planned(sync, tmp_path)["steps"]])

    found = report(sync, tmp_path)

    made = sync.github.state_of(MADE)
    if cut:
        assert between == (KILLED, "open", Base("open", "open"), [("link", KEY, "parent", None, ABOVE), ("write-github", KEY, "state", "open", "closed")])
    assert [one.body for one in sent(sync, 0, "create", "update")] == [{"title": TITLE, "body": BRIEF, "labels": [], "assignees": []}, {"state": "closed", "state_reason": "completed"}]
    assert (made["state"], made["state_reason"], base_of("state"), sent(sync, 0, "set-status")) == ("closed", "completed", Base("closed", "closed"), [])
    assert sorted(of_project(found), key=str) == sorted([("state", "open", "closed"), ("parent", None, ABOVE)], key=str)
    assert (sf.file_at(store, BOARD_FILE), found["status"], sync.github.sub_issues(ABOVE)) == (sf.project(TITLE, product=ONE, state="closed", text=BRIEF, twin=MADE), 0, [MADE])


def test_a_plan_shows_the_create_of_an_issue_that_is_not_open_and_no_write_of_its_state(sync, isolated, tmp_path):
    """Rule 942: GitHub creates every issue open, so the state of a new issue is written after its create, by the
    sync run that creates it. A plan holds the create and no step for that write, for the twin of a local issue
    that is complete as for the parent issue of a closed project: its steps and its lines show the creates and
    the link alone. The sync run makes each write, and its report lists it among what was written to GitHub."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", state="complete")}, ("1-fold-accents",), project=board("1-fold-accents", twin=None, state="closed"))

    plan = planned(sync, tmp_path)
    lines = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    found = report(sync, tmp_path)

    twin = f"{WORK}#3"
    assert [(one["step"], one["local"], one["attribute"]) for one in plan["steps"]] == [("create-github", KEY, None), ("link", KEY, "parent"), ("create-github", "1-fold-accents", None)]
    assert lines[1:6] == [
        f"  create on GitHub  {KEY}  in {WORK}",
        f"  link under {ABOVE}  {KEY}",
        f"  create on GitHub  1-fold-accents  in {WORK}",
        "A sync run would create 2 issues on GitHub and 0 issues locally.",
        "It would change 1 relation on GitHub and 0 relations locally.",
    ]
    assert [(one["local"], one["attribute"], one["from"], one["to"]) for one in found["pushed"] if one["attribute"] == "state"] == [(KEY, "state", "open", "closed"), ("1-fold-accents", "state", "Backlog", "Done")]
    assert (sync.github.state_of(MADE)["state"], sync.github.state_of(twin)["state"], found["status"]) == ("closed", "closed", 0)


def test_the_documents_and_the_help_of_plan_say_which_write_of_a_sync_run_a_plan_does_not_show(sync, tmp_path):
    """Rule 942: where the guide and the reference say that the steps of a plan are the exact ones, they say the
    one write of a sync run that is no step of a plan, the state of a twin that the sync run creates, with the
    reason: GitHub creates every issue open, and in a repository with issue statuses in Backlog. They name the
    close of the parent issue that the sync creates for a closed project as such a write. The help of coduck gh
    sync plan says the same in the sentence that calls its steps the exact ones."""
    root = Path(__file__).resolve().parents[2]
    pages = {name: " ".join((root / "docs" / name).read_text().split()) for name in ("sync.md", "reference.md")}
    helped = " ".join(sync.run(tmp_path, "gh", "sync", "plan", "-h").out.split())

    reason = "GitHub creates every issue open, and in a repository with issue statuses in Backlog"
    wanted = (f"One write of a sync run is no step of a plan: {reason}, so", "closes the parent issue that it creates for a closed project, and the plan shows the create alone")
    assert [(name, words) for name, page in pages.items() for words in wanted if words not in page] == []
    assert "The steps that `plan` prints are the exact ones, and the links are for looking. One write of a sync run is no step of a plan" in pages["sync.md"]
    assert f"The steps it prints are the exact ones, but for the state of a twin that a sync run creates, which it writes right after the create, since {reason}; the links are for looking." in helped


@pytest.mark.parametrize("when", ["before", "after"])
def test_the_issue_of_a_closed_project_is_closed_by_the_sync_run_that_finishes_its_create(sync, isolated, tmp_path, when):
    """Rules 942 and 946: the pair of a project is merged by no attribute value mapping, also where a later sync
    run finishes the create: a sync run that stopped once GitHub answered, before or after it wrote the twin
    field, left the issue of a closed project open. The sync run that commits the pair gives it the sync base of
    an open issue, so that its plan holds the write that closes the issue as completed, and makes it."""
    store = started(sync, isolated, {}, (), project=board(twin=None, state="closed"))

    killed = child(sync, tmp_path, FIELD_CUT.format(before=when == "before"), "gh", "sync", "run", "-y", NAME)
    left = (sync.github.state_of(MADE)["state"], tp.pair_of(KEY))
    found = report(sync, tmp_path)

    made = sync.github.state_of(MADE)
    assert (killed.returncode, left) == (KILLED, ("open", None))
    assert [one.body for one in sent(sync, 0, "create", "update")] == [{"title": TITLE, "body": BRIEF, "labels": [], "assignees": []}, {"state": "closed", "state_reason": "completed"}]
    assert (made["state"], made["state_reason"], base_of("state"), sent(sync, 0, "set-status")) == ("closed", "completed", Base("closed", "closed"), [])
    assert sorted(of_project(found), key=str) == sorted([("state", "open", "closed"), ("parent", None, ABOVE)], key=str)
    assert (twin_field(store), found["open_items"], found["status"]) == (MADE, [], 0)


def test_a_sync_config_that_does_not_sync_text_creates_the_parent_issue_without_one(sync, isolated, tmp_path):
    """Rule 942: the text and the state of the new issue follow what the sync config syncs. One that syncs neither
    creates the issue of a closed project with the title alone, and leaves it open: no write follows the create,
    and the pair holds no sync base of a text or a state. Rule 944: the link is no relation between two pairs, so
    a sync config that syncs the children of an issue makes it as any other does, once."""
    store = started(sync, isolated, {}, (), config=creating(more='[sync]\nfields = ["title", "projects"]\nrelations = ["children"]\n'), project=board(twin=None, state="closed"))

    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    made = sync.github.state_of(MADE)
    assert [one.body for one in sent(sync, 0, "create", "update")] == [{"title": TITLE, "body": "", "labels": [], "assignees": []}]
    assert (made["body"], made["state"], twin_field(store)) == ("", "open", MADE)
    held = tp.pair_of(KEY)
    assert held is not None and dict(held.base) == {"title": Base(TITLE, TITLE), SLOT: Base(ABOVE, ABOVE)}
    assert (of_project(found), of_project(again), [one.op for one in sent(sync, 0, LINK)], found["status"], again["status"]) == ([("parent", None, ABOVE)], [], [LINK], 0, 0)


@pytest.mark.parametrize("text", [None, ""], ids=["no brief", "a brief of no text"])
def test_a_project_with_an_empty_brief_gets_a_parent_issue_with_an_empty_text(sync, isolated, tmp_path, text):
    """Rule 942: a project whose brief is empty gets its parent issue all the same, with an empty text where the
    sync config syncs the text: the pair holds that both sides have none, and the next plan has nothing to write."""
    store = started(sync, isolated, {}, (), project=board(twin=None, text=text))

    found = report(sync, tmp_path)
    again = planned(sync, tmp_path)

    assert [one.body for one in sent(sync, 0, "create")] == [{"title": TITLE, "body": "", "labels": [], "assignees": []}]
    assert (sync.github.state_of(MADE)["body"], base_of("text"), twin_field(store)) == ("", Base("", ""), MADE)
    assert (found["created"]["github"], found["status"], again["steps"], again["open_items"]) == ([{"local": KEY, "github": MADE, "where": WORK}], 0, [], [])


@pytest.mark.parametrize("more", ['[sync]\nsince = "2099-01-01"\n', '[project.coduck.filters]\nlabels = { any = ["nothing-has-this"] }\n'], ids=["since", "a local filter"])
def test_neither_since_nor_a_filter_holds_for_the_create_of_the_parent_issue(sync, isolated, tmp_path, more):
    """Rules 878 and 941: the pair of a project is in no sync set, so neither `since` nor a filter says anything of
    it or of its create. A sync config whose `since` lies after the last change of the project, or whose local
    filter passes no issue, plans the create of the parent issue and its link all the same, and a sync run makes
    them; the issue of the board, which `since` or the filter leaves out, gets no twin."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), config=creating(more=more))

    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path)

    assert steps_of(plan) == [("create-github", KEY, None, WORK), ("link", KEY, None, ABOVE)]
    assert (found["created"]["github"], of_project(found), found["status"]) == ([{"local": KEY, "github": MADE, "where": WORK}], [("parent", None, ABOVE)], 0)
    assert (twin_field(store), sync.github.sub_issues(ABOVE), sorted(sync.github.holds()["issues"]), sf.file_at(store, "issues/1-fold-accents.md")) == (MADE, [MADE], [ABOVE, MADE], issue("Fold accents"))


def test_the_parent_issue_counts_against_the_creates_of_an_hour(sync, isolated, tmp_path):
    """Rules 750 and 942: the create of the parent issue is one of the creates of the hour, the first of them. With
    none allowed, the plan creates nothing and leaves the parent issue and the twins of the board for a later sync
    run; with one allowed, the sync run creates the parent issue and links it, and leaves the twins of the board,
    which a sync run within a higher limit creates under it."""
    started(sync, isolated, TWO, tuple(TWO))

    none = json.loads(child(sync, tmp_path, "", "gh", "sync", "plan", "-j", NAME, CREATES_PER_HOUR=0).stdout)
    capped = json.loads(child(sync, tmp_path, "", "gh", "sync", "run", "-j", "-y", NAME, CREATES_PER_HOUR=1).stdout)
    later = report(sync, tmp_path)

    assert (none["steps"], none["creates_left"]) == ([], 3)
    assert (capped["created"]["github"], of_project(capped), capped["creates_left"], capped["status"]) == ([{"local": KEY, "github": MADE, "where": WORK}], [("parent", None, ABOVE)], 2, 3)
    assert ([one["local"] for one in later["created"]["github"]], sync.github.sub_issues(MADE), later["status"]) == (["1-fold-accents", "2-sort-by-date"], [f"{WORK}#3", f"{WORK}#4"], 0)


def test_a_watch_makes_neither_the_parent_issue_nor_its_link_before_a_sync_run_was_agreed_to(sync, isolated, watch, tmp_path):
    """Rules 785 and 942: a watch never makes the first creates of a sync config. While no sync run was agreed to,
    its sync run makes neither the parent issue nor the link of it, nor a twin of the board, and ends with 3; the
    sync run that the user agrees to makes them."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), name=tw.NAME)

    running = watch()
    first = tw.ended(1)
    stopped = running.interrupt()
    held_back = (sorted(sync.github.holds()["issues"]), twin_field(store), sent(sync, 0, "create", LINK), [entry["step"] for entry in syncdb.Db().log(tw.NAME) if entry["step"] in ("create-github", "link")])
    found = report(sync, tmp_path, name=tw.NAME)

    assert (first, stopped.status, held_back) == ([3], tw.INTERRUPTED, ([ABOVE], None, [], []))
    assert ([one["local"] for one in found["created"]["github"]], twin_field(store), sync.github.sub_issues(ABOVE), found["status"]) == ([KEY, "1-fold-accents"], MADE, [MADE], 0)


@pytest.mark.parametrize("select", ["both", "github", "local"])
def test_a_create_of_the_parent_issue_that_github_refuses_holds_the_board_back_until_it_is_tried_again(sync, isolated, tmp_path, select):
    """Rules 941 and 943: a create of the parent issue that GitHub refuses is a failure of the pair of the
    project, which stays until coduck gh sync retry, as that of every create that GitHub refused. While it stays
    the sync config has no parent issue to link a twin under: the sync run that met the refusal creates no twin of
    the board, the plan after it holds no step, and the next sync run sends GitHub the request for its login and
    nothing else. Once the user asked to try the create again, one sync run creates the parent issue, links it,
    and creates the board under it. Rule 939: the pair of a project is in no local sync set, so the failure and
    the try again are of the sync config that pairs the project under every value of `select`, which leaves
    neither to another sync config: with `github` and with `local` they stay and end as with `both`, and only
    the issue of the board, which has no twin, gets none with `github`."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), config=creating(more=f'[sync]\nselect = "{select}"\n'))
    sync.github.refuse("create", 422, {"message": "Validation Failed"})

    first = report(sync, tmp_path, status=(3,))
    left = (sorted(sync.github.holds()["issues"]), twin_field(store), len(sent(sync, 0, "create")), [(local, kept_under) for local, kept_under, _, _ in kept_failures()])
    waiting = planned(sync, tmp_path)
    before = len(sync.github.requests())
    stays = report(sync, tmp_path, status=(3,))
    quiet = came(sync, before)
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    retried = sf.outcome(sync.run(tmp_path, "gh", "sync", "retry", KEY))
    found = report(sync, tmp_path)

    item = {"kind": "failure", "local": KEY, "github": None, "attribute": None}
    assert (first["created"]["github"], [(one["step"], one["local"], one["answer"]) for one in first["failures"]]) == ([], [("create-github", KEY, "GitHub answered 422: Validation Failed")])
    assert left == ([ABOVE], None, 1, [(KEY, None)])
    assert (waiting["steps"], [{key: one[key] for key in item} for one in waiting["open_items"]], waiting["links"]["local"]) == ([], [item], None)
    assert (stays["created"]["github"], stays["failures"], [{key: one[key] for key in item} for one in stays["open_items"]], quiet) == ([], [], [item], [("user", None, 200)])
    assert (status.status, [line.split()[:4] for line in status.out.splitlines()[1:2]]) == (3, [["F", KEY, "-", "-"]])
    assert retried == (0, f"the next sync run tries again what failed for {KEY}\n", "")
    of_the_board = [] if select == "github" else ["1-fold-accents"]
    assert ([one["local"] for one in found["created"]["github"]], of_project(found), twin_field(store)) == ([KEY, *of_the_board], [("parent", None, ABOVE)], MADE)
    assert (sync.github.sub_issues(ABOVE), sync.github.sub_issues(MADE), kept_failures(), found["open_items"], found["status"]) == ([MADE], [f"{WORK}#3" for _ in of_the_board], [], [], 0)


# ==== the link


def test_the_new_parent_issue_is_linked_under_the_named_issue_once(sync, isolated, tmp_path):
    """Rule 944: the link is a step of its own, taken once the pair of the project is committed: it asks GitHub
    for the parent that the new issue has, and sends the link where it has none. The report lists it among what
    was written to GitHub, with the sync attribute parent, and the folder of open items marks it as a write. The
    pairs cache then holds, under the name of the sync config, that the link is made, and no later sync run asks
    for the parent or links again."""
    started(sync, isolated, {}, ())

    found = report(sync, tmp_path)
    marks = [line for line in (Path(found["folder"]) / "STATUS").read_text().splitlines() if KEY in line]
    before = len(sync.github.requests())
    again = report(sync, tmp_path)

    assert of_project(found) == [("parent", None, ABOVE)]
    assert [one for one in found["pushed"] if one["local"] == KEY] == [{"local": KEY, "github": MADE, "attribute": "parent", "from": None, "to": ABOVE}]
    assert [(one.op, tp.variables(one)) for one in sent(sync, 0, *LINKS)] == [(ASK, {"issue": node(sync, MADE)}), (LINK, {"parent": node(sync, ABOVE), "child": node(sync, MADE)})]
    assert (logged("link"), [entry["login"] for entry in syncdb.Db().log(NAME) if entry["step"] == "link"]) == ([("begun", KEY, MADE), ("done", KEY, MADE)], [gh.LOGIN] * 2)
    assert (sync.github.sub_issues(ABOVE), base_of(SLOT)) == ([MADE], Base(ABOVE, ABOVE))
    assert marks == [f"+ {KEY} {MADE} -", f"> {KEY} {MADE} parent"]
    assert (sent(sync, before, *LINKS), again["pushed"], again["status"]) == ([], [], 0)


def test_a_parent_issue_that_was_unlinked_later_is_not_linked_again(sync, isolated, tmp_path):
    """Rule 944: only a parent issue whose link the sync did not make yet is linked. One that a person unlinked
    after the sync linked it stays unlinked, and one that a person moved under another issue stays there: no plan
    holds a link, and no sync run asks for its parent."""
    started(sync, isolated, {}, ())
    report(sync, tmp_path)
    other = sync.github.issue(NOTES, "Another roadmap")

    sync.github.unlink(MADE)
    before = len(sync.github.requests())
    unlinked = report(sync, tmp_path)
    sync.github.sub_issue(other, MADE)
    moved = report(sync, tmp_path)
    plan = planned(sync, tmp_path)

    assert (sent(sync, before, *LINKS), unlinked["pushed"], moved["pushed"], unlinked["status"], moved["status"]) == ([], [], [], 0, 0)
    assert (plan["steps"], plan["open_items"], sync.github.parent_of(MADE), base_of(SLOT)) == ([], [], other, Base(ABOVE, ABOVE))


@pytest.mark.parametrize("by_hand", [False, True], ids=["the sync links it", "a person linked it meanwhile"])
def test_a_link_that_github_refuses_leaves_the_parent_issue_and_a_failure_that_stays_until_retry(sync, isolated, tmp_path, by_hand):
    """Rule 945: a link that GitHub refuses leaves the created issue as the parent issue: the twin field stays
    written and the board is synced under it. The step failed in the words of GitHub, and it is a failure of the
    sync attribute parent of the pair of the project, an open item with which a sync run ends with 3, and which
    stays, with no request sent for it, until coduck gh sync retry: the next sync run then takes the link again,
    and finds it made where a person made it meanwhile, which it says in the sync log and lists nowhere."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    sync.github.refuse(LINK, 200, LIMIT)
    twin = f"{WORK}#3"

    first = report(sync, tmp_path, status=(3,))
    kept = (kept_failures(), base_of(SLOT), twin_field(store), sync.github.sub_issues(MADE), sync.github.parent_of(MADE))
    before = len(sync.github.requests())
    stays = report(sync, tmp_path, status=(3,))
    quiet = sent(sync, before, *LINKS)
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    waiting = planned(sync, tmp_path)
    retried = sf.outcome(sync.run(tmp_path, "gh", "sync", "retry", KEY, "parent"))
    if by_hand:
        sync.github.sub_issue(ABOVE, MADE)
    before = len(sync.github.requests())
    plan = planned(sync, tmp_path)
    mended = report(sync, tmp_path)

    item = {"kind": "failure", "local": KEY, "github": MADE, "attribute": "parent"}
    assert first["created"]["github"] == [{"local": KEY, "github": MADE, "where": WORK}, {"local": "1-fold-accents", "github": twin, "where": WORK}]
    assert first["failures"] == [{"local": KEY, "github": MADE, "attribute": "parent", "step": "link", "answer": REFUSED, "other": {"local": None, "github": ABOVE}}]
    assert kept == ([(KEY, SLOT, ABOVE, {"parent": None})], Base(None, None), MADE, [twin], None)
    assert [{key: one[key] for key in item} for one in first["open_items"]] == [item] and [{key: one[key] for key in item} for one in stays["open_items"]] == [item]
    assert (stays["failures"], quiet, steps_of(waiting, "link"), [one["kind"] for one in waiting["open_items"]]) == ([], [], [], ["failure"])
    assert (status.status, [line.split()[:4] for line in status.out.splitlines()[1:2]]) == (3, [["F", KEY, MADE, "parent"]])
    assert retried == (0, f"the next sync run tries again what failed for {KEY}: parent\n", "")
    assert steps_of(plan, "link") == [("link", KEY, MADE, ABOVE)]
    assert [one.op for one in sent(sync, before, *LINKS)] == ([ASK] if by_hand else [ASK, LINK])
    assert (of_project(mended), mended["failures"], mended["open_items"], mended["status"]) == ([] if by_hand else [("parent", None, ABOVE)], [], [], 0)
    assert (kept_failures(), base_of(SLOT), sync.github.sub_issues(ABOVE)) == ([], Base(ABOVE, ABOVE), [MADE])
    if by_hand:
        assert [entry["answer"] for entry in syncdb.Db().log(NAME) if entry["step"] == "link"][-1] == f"the twin was a sub-issue of {ABOVE} already, so nothing was sent"


def test_the_open_item_of_the_link_of_a_new_parent_issue_names_the_issue_above(sync, isolated, tmp_path):
    """Rule 950: the open item of a failure of `parent` names the parent that the pair was to get. For the link of
    a parent issue that the sync created, that is the issue which the sync config names to create it under, the
    twin of no local issue: the lines name it by its address after the sync attribute, in the report of a sync
    run, in a plan, in coduck gh sync status and in the file STATUS, and with -j `other` holds it as `github`,
    with `local` null."""
    started(sync, isolated, {}, ())
    sync.github.refuse(LINK, 200, LIMIT)

    first = report(sync, tmp_path, status=(3,))
    printed = run(sync, tmp_path, "-y").out.splitlines()
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    document = json.loads(sync.run(tmp_path, "gh", "sync", "status", "-j", NAME).out)
    lines = (Path(first["folder"]) / "STATUS").read_text().splitlines()
    plan = planned(sync, tmp_path)
    plan_lines = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()

    item = {"kind": "failure", "local": KEY, "github": MADE, "attribute": "parent"}
    named = {"local": None, "github": ABOVE}
    since = first["open_items"][0]["since"]
    assert first["open_items"] == [item | {"since": since, "other": named}]
    assert printed[2:4] == ["1 open item:", f"  F {KEY} {MADE} parent {ABOVE}"]
    assert (status.status, status.out.splitlines()[1]) == (3, f"F  {KEY}  {MADE}  parent  {ABOVE}  since {since}")
    assert document["open_items"] == [item | {"since": since, "other": named}]
    assert lines == [f"F {KEY} {MADE} parent {ABOVE}"]
    assert (plan["open_items"], plan_lines[-2:]) == ([item | {"since": None, "other": named}], ["A sync run would leave 1 open item:", f"  F {KEY} {MADE} parent {ABOVE}"])


def test_a_new_parent_issue_that_has_another_parent_by_the_time_of_its_link_is_not_taken_from_it(sync, isolated, tmp_path):
    """Rules 875 and 945: the sync never takes an issue from another parent. Where a person linked the new parent
    issue under another issue before the sync made its link, as after a link that GitHub refused, the link that
    is tried again fails in words that name that issue, the two ways out and the command that ends the failure
    after either, and nothing is sent for it. The words hold: once the issue is unlinked there, the failure stays,
    with no request sent, until coduck gh sync retry, and the sync run after it makes the link."""
    started(sync, isolated, {}, ())
    other = sync.github.issue(NOTES, "Another roadmap")
    sync.github.refuse(LINK, 200, LIMIT)
    report(sync, tmp_path, status=(3,))
    sync.github.sub_issue(other, MADE)
    sync.run(tmp_path, "gh", "sync", "retry", KEY, "parent")
    before = len(sync.github.requests())

    found = report(sync, tmp_path, status=(3,))
    refused = ([one.op for one in sent(sync, before, *LINKS)], sync.github.parent_of(MADE), kept_failures())
    sync.github.unlink(MADE)
    before = len(sync.github.requests())
    stays = report(sync, tmp_path, status=(3,))
    quiet = sent(sync, before, *LINKS)
    sync.run(tmp_path, "gh", "sync", "retry", KEY, "parent")
    mended = report(sync, tmp_path)

    words = f"its twin is a sub-issue of {other} on GitHub, which gives an issue one parent, and the GitHub sync never takes an issue from another parent: unlink it from {other} there, "
    words += "or register a sync config in the place of this one that names that issue as the one to create the parent issue under, "
    words += f"and after either have the link tried again with coduck gh sync retry {KEY} parent; a sync config in its place that names no issue to create the parent issue under ends this failure by itself"
    assert [(one["step"], one["local"], one["answer"]) for one in found["failures"]] == [("link", KEY, words)]
    assert refused == ([ASK], other, [(KEY, SLOT, ABOVE, {"parent": other})])
    assert (stays["failures"], [(one["kind"], one["attribute"]) for one in stays["open_items"]], quiet) == ([], [("failure", "parent")], [])
    assert (of_project(mended), sync.github.parent_of(MADE), kept_failures(), mended["status"]) == ([("parent", None, ABOVE)], ABOVE, [], 0)


@pytest.mark.parametrize("what", ["gone", "moved", "gone, and the database holds it"])
def test_a_link_under_an_issue_that_is_gone_or_moved_by_then_fails_in_words_that_say_so(sync, isolated, tmp_path, what):
    """Rule 945: the link reads the issue to link under by its number first, whatever the database holds of it,
    as where a product sync of its repository read it. One that was deleted or moved to another repository since
    the sync config was registered fails the link in the words of the check that new makes of it, with no link
    sent for the parent issue. The new issue stays the parent issue: the twin field is written and the board is
    created under it. The failure is one of the sync attribute parent of the pair of the project, with which the
    sync run ends with 3, and it stays, with no request sent, as every failure of that link does."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", product="2-notes")}, ("1-fold-accents",))
    if what == "gone, and the database holds it":
        sync.registered("work", gs.coduck_config(product=ONE, repo=WORK))
        report(sync, tmp_path, name="work")
    held = syncdb.Db().remote(ABOVE) is not None
    if what == "moved":
        there = sync.github.transfer(ABOVE, NOTES)
        words = f"the issue {ABOVE}, under which the parent issue is created, moved to {there} on GitHub, and a sync config names it where it is: register one that names {there}"
    else:
        sync.github.delete(ABOVE)
        words = f"the issue {ABOVE}, under which the parent issue is created, is gone: GitHub answered 410, the issue was deleted"

    first = report(sync, tmp_path, status=(3,))
    before = len(sync.github.requests())
    stays = report(sync, tmp_path, status=(3,))

    twin = f"{WORK}#3"
    assert held == (what == "gone, and the database holds it")
    assert first["created"]["github"] == [{"local": KEY, "github": MADE, "where": WORK}, {"local": "1-fold-accents", "github": twin, "where": WORK}]
    assert first["failures"] == [{"local": KEY, "github": MADE, "attribute": "parent", "step": "link", "answer": words, "other": {"local": "2-roadmap" if held else None, "github": ABOVE}}]
    assert [tp.variables(one) for one in sent(sync, 0, LINK)] == [{"parent": node(sync, MADE), "child": node(sync, twin)}]
    assert (twin_field(store), sync.github.sub_issues(MADE), sync.github.parent_of(MADE), kept_failures(), base_of(SLOT)) == (MADE, [twin], None, [(KEY, SLOT, ABOVE, {"parent": None})], Base(None, None))
    assert (stays["failures"], [(one["kind"], one["attribute"]) for one in stays["open_items"]], sent(sync, before, *LINKS)) == ([], [("failure", "parent")], [])


# ==== a create that was cut off


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_create_of_the_parent_issue_that_was_cut_off_is_never_made_twice(sync, isolated, tmp_path, when):
    """Rules 743 and 946: a sync run that is killed at the request that creates the parent issue leaves an open
    step with one entry and a project without a twin. The next sync run looks the issue up among those its login
    created in that repository, by the title of the project: where GitHub took the request it finds the issue,
    writes the twin field and commits the pair, and where the request never reached GitHub it finds none and
    creates the issue. Either way one issue is created, and it is linked once."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    sync.github.cut("create", when)

    killed = run(sync, tmp_path, "-y")
    left = (logged("create-github"), twin_field(store), tp.pair_of(KEY), sorted(sync.github.holds()["issues"]))
    found = report(sync, tmp_path)

    assert (killed.status, left) == (KILLED, ([("begun", KEY, None)], None, None, [ABOVE, MADE] if when == "after" else [ABOVE]))
    assert (len(sent(sync, 0, "create")), [one["local"] for one in found["created"]["github"]], sorted(sync.github.holds()["issues"])) == (2, [KEY, "1-fold-accents"], [ABOVE, MADE, f"{WORK}#3"])
    assert logged("create-github")[:3] == ([("begun", KEY, None), ("answered", KEY, MADE), ("done", KEY, MADE)] if when == "after" else [("begun", KEY, None), ("failed", KEY, None), ("begun", KEY, None)])
    assert (twin_field(store), sync.github.sub_issues(ABOVE), sync.github.sub_issues(MADE), of_project(found)) == (MADE, [MADE], [f"{WORK}#3"], [("parent", None, ABOVE)])
    assert (syncdb.Db().open_steps(NAME), found["status"], found["failures"]) == ([], 0, [])


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_create_of_the_parent_issue_that_was_answered_is_finished_from_its_step(sync, isolated, tmp_path, when):
    """Rules 742 and 946: a sync run that stopped once GitHub answered the create, before it wrote the twin field
    of the project or once it wrote it and before it committed the pair, left the new issue in the second entry
    of its step. The next sync run finishes the step before its plan: it writes the field where it is empty and
    commits the pair, and its plan then holds the link, which it makes. Nothing is created a second time."""
    store = started(sync, isolated, {}, ())

    killed = child(sync, tmp_path, FIELD_CUT.format(before=when == "before"), "gh", "sync", "run", "-y", NAME)
    left = (logged("create-github"), twin_field(store), tp.pair_of(KEY))
    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path)

    assert (killed.returncode, left) == (KILLED, ([("begun", KEY, None), ("answered", KEY, MADE)], None if when == "before" else MADE, None))
    assert steps_of(plan, "create-github") == []
    assert (logged("create-github"), len(sent(sync, 0, "create")), sorted(sync.github.holds()["issues"])) == ([("begun", KEY, None), ("answered", KEY, MADE), ("done", KEY, MADE)], 1, [ABOVE, MADE])
    assert (found["created"]["github"], of_project(found), twin_field(store), sync.github.sub_issues(ABOVE)) == ([{"local": KEY, "github": MADE, "where": WORK}], [("parent", None, ABOVE)], MADE, [MADE])
    assert [subject for subject in sf.subjects(store) if subject.startswith("set twin")] == [f"set twin of project {PROJECT} to {MADE}"]
    assert (syncdb.Db().open_steps(NAME), found["status"], base_of(SLOT)) == ([], 0, Base(ABOVE, ABOVE))


def test_a_create_of_the_parent_issue_in_doubt_ends_the_creates_and_the_rounds_of_its_sync_run(sync, isolated, tmp_path):
    """Rules 743 and 946: a create of the parent issue that got no answer, and whose issue cannot be looked up
    either, is in doubt. Its step stays open, and the sync run makes no link, creates no twin of the board and
    makes no further round. The next sync run looks the issue up: here the request never reached GitHub, so it
    creates the parent issue and the board."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    sync.github.refuse("create", 0, "error connecting to api.github.com")
    sync.github.refuse("created", 500, "Server Error", times=3)

    found = report(sync, tmp_path, status=(3,))
    left = (logged("create-github"), sent(sync, 0, LINK), sorted(sync.github.holds()["issues"]))
    later = report(sync, tmp_path)

    assert (found["created"]["github"], [(one["step"], one["local"]) for one in found["failures"]], left) == ([], [("create-github", KEY)], ([("begun", KEY, None), ("begun", KEY, None)], [], [ABOVE]))
    assert ([one["local"] for one in later["created"]["github"]], sync.github.sub_issues(ABOVE), later["status"]) == ([KEY, "1-fold-accents"], [MADE], 0)


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_link_of_the_parent_issue_that_got_no_answer_is_ended_by_asking_for_the_parent(sync, isolated, tmp_path, when):
    """Rule 946: a sync run that is killed at the request that links the new parent issue leaves the link open.
    The next sync run ends it by asking GitHub for the parent that the issue has: where GitHub took the request
    the link is made, which the report of that sync run lists, and no link is sent; where it never reached GitHub
    the step never happened, and the plan links again. Either way the issue is linked once."""
    started(sync, isolated, {}, ())
    sync.github.cut(LINK, when)

    killed = run(sync, tmp_path, "-y")
    left = (logged("link"), sync.github.sub_issues(ABOVE), base_of(SLOT))
    before = len(sync.github.requests())
    found = report(sync, tmp_path)

    assert (killed.status, left) == (KILLED, ([("begun", KEY, MADE)], [MADE] if when == "after" else [], Base(None, None)))
    assert [one.op for one in sent(sync, before, *LINKS)] == ([ASK] if when == "after" else [ASK, ASK, LINK])
    assert [result for result, _, _ in logged("link")] == (["begun", "done"] if when == "after" else ["begun", "failed", "begun", "done"])
    assert (of_project(found), sync.github.sub_issues(ABOVE), base_of(SLOT), syncdb.Db().open_steps(NAME), found["status"]) == ([("parent", None, ABOVE)], [MADE], Base(ABOVE, ABOVE), [], 0)


# ==== once the twin field names the issue


def test_once_the_twin_names_the_issue_it_is_a_project_sync_with_a_parent_issue_as_today(sync, isolated, tmp_path):
    """Rule 940: the parent issue of a sync config that creates one is the issue that the twin field of its
    project names, and from there the sync config is a project sync with that parent issue. A look with nothing
    changed sends the request for the login and its two conditional reads; a sub-issue that a colleague adds
    arrives on the board; an issue put onto the board gets a twin under the parent issue; a title changed in
    CoDuck reaches the parent issue; and the commands that are given an issue or the pair of the project read the
    sync config so too."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ())
    report(sync, tmp_path)
    before = len(sync.github.requests())
    quiet = report(sync, tmp_path)
    asked = came(sync, before)

    arriving = tp.child(sync, "From work", parent=MADE, status="Todo")
    edited(store, {BOARD_FILE: board("1-fold-accents", twin=MADE, title="The split view, wider")})
    found = report(sync, tmp_path)
    twin = f"{WORK}#4"
    holding = json.loads(sync.run(tmp_path, "gh", "sync", "list", "-j", arriving).out)["configs"]
    differs = sync.run(tmp_path, "gh", "sync", "diff", KEY)

    assert (asked, quiet["status"]) == ([("user", None, 200), ("issue", MADE, 304), (LIST, MADE, 304)], 0)
    assert (found["created"], of_project(found)) == ({"local": [{"local": "2-from-work", "github": arriving, "where": ONE}], "github": [{"local": "1-fold-accents", "github": twin, "where": WORK}]}, [("title", TITLE, "The split view, wider")])
    assert (sync.github.sub_issues(MADE), sync.github.state_of(MADE)["title"], found["status"]) == ([arriving, twin], "The split view, wider", 0)
    assert [(one["name"], one["github"], one["sets"]) for one in holding] == [(NAME, MADE, ["gh"])]
    assert sf.outcome(differs) == (0, f"{KEY} and {MADE}: no sync attribute differs\n", "")


def test_a_twin_field_set_by_hand_names_the_parent_issue_and_nothing_is_created_or_linked(sync, isolated, tmp_path):
    """Rule 940: a twin field that a person set to an issue names the parent issue of a sync config that creates
    one. new takes the sync config and names that issue as its side of GitHub, the plan takes the pair, and a
    sync run creates no issue for the project and links nothing: who names the issue by hand hangs it by hand.
    Rule 948: list, which reads no state repository, promises no new issue meanwhile: until a sync run paired the
    project, its words name the issue that the project names before the new issue that a sync run would create."""
    hub(sync)
    by_hand = sync.github.issue(WORK, TITLE, BRIEF)
    store = seeded(isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), project=board("1-fold-accents", twin=by_hand))

    registered = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, creating()))
    listed = [listed_side(sync, tmp_path)]
    found = report(sync, tmp_path)
    listed.append(listed_side(sync, tmp_path))

    twin = f"{WORK}#3"
    assert (registered.status, registered.out.splitlines()[:3]) == (0, [f"registered sync config {NAME}: project {PROJECT} in default with {by_hand}", f"sync config {NAME}: 0 issues on GitHub and 1 local issue in its sync sets, 1 pair", f"  take the pair  {KEY}  {by_hand}"])
    assert listed == [f"the issue that its project names, or else a new issue in {WORK} under {ABOVE}", by_hand]
    assert (found["edits"], found["created"]["github"], of_project(found)) == ([{"local": KEY, "github": by_hand}], [{"local": "1-fold-accents", "github": twin, "where": WORK}], [])
    assert (len(sent(sync, 0, "create")), sync.github.parent_of(by_hand), sync.github.sub_issues(by_hand), twin_field(store), base_of(SLOT), found["status"]) == (1, None, [twin], by_hand, None, 0)


@pytest.mark.parametrize("what", ["gone", "moved"])
def test_a_parent_issue_that_is_gone_or_moved_refuses_the_look_with_the_way_out(sync, isolated, tmp_path, what):
    """Rule 948: a parent issue that the sync created and that was deleted or moved to another repository since
    refuses a plan and a sync run, as that of every project sync with a parent issue does, in words that give the
    way out: for one that is gone, the command that empties the twin field of the project, after which the next
    sync run creates a new parent issue, and for one that moved, the command that names it where it is. No
    parent issue is created by itself. The sync run after the field was emptied drops the pair, creates the new
    parent issue and links it, and its next round asks GitHub to link the twin of the board under it, as it puts
    in every twin that is no sub-issue of the parent issue (rule 770). What GitHub answers that for a twin which
    was a sub-issue of a deleted issue was not seen there, so the test holds the request and not its answer."""
    on_board = {"1-fold-accents": issue("Fold accents")} if what == "gone" else {}
    store = started(sync, isolated, on_board, tuple(on_board))
    report(sync, tmp_path)
    if what == "gone":
        sync.github.delete(MADE)
        words = f"the parent issue {MADE} is gone: GitHub answered 410, the issue was deleted; coduck project unset {PROJECT} twin empties the twin field of the project, after which the next sync run creates a new parent issue"
        way_out = ("project", "unset", PROJECT, "twin")
    else:
        there = sync.github.transfer(MADE, NOTES)
        words = f"the parent issue {MADE} moved to {there} on GitHub, and the twin field of the project names it where it was: coduck project set {PROJECT} twin {there} names it where it is"
        way_out = ("project", "set", PROJECT, "twin", there)
    before = len(sync.github.requests())

    refused = [sync.run(tmp_path, "gh", "sync", "plan", NAME), run(sync, tmp_path, "-y")]
    untouched = (sent(sync, before, "create", LINK), twin_field(store))
    mended = sync.run(tmp_path, *way_out)
    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path, status=(0, 3) if what == "gone" else (0,))

    assert [sf.outcome(one) for one in refused] == [(1, "", f"coduck: {words}\n")] * 2
    assert (untouched, mended.status) == (([], MADE), 0)
    if what == "gone":
        twin, again = f"{WORK}#3", f"{WORK}#4"
        assert steps_of(plan) == [("drop", KEY, MADE, None), ("create-github", KEY, None, WORK), ("link", KEY, None, ABOVE)]
        assert (found["created"]["github"], of_project(found), twin_field(store), sync.github.sub_issues(ABOVE)) == ([{"local": KEY, "github": again, "where": WORK}], [("parent", None, ABOVE)], again, [again])
        assert [tp.variables(one) for one in sent(sync, before, LINK)] == [{"parent": node(sync, ABOVE), "child": node(sync, again)}, {"parent": node(sync, again), "child": node(sync, twin)}]
    else:
        assert (found["created"]["github"], found["edits"], twin_field(store), sent(sync, before, "create", LINK), found["status"]) == ([], [{"local": KEY, "github": there}], there, [], 0)


def test_a_twin_field_that_names_a_github_project_once_the_project_was_paired_is_refused_with_the_issue_to_name_again(sync, isolated, tmp_path):
    """Rule 940: a twin field that names a GitHub Project names no issue, and refuses every command of a sync
    config that creates its parent issue, before GitHub is asked anything. Once a sync run paired the project
    with an issue, the words name that issue as the parent issue of the sync config and give the command that
    writes it into the field again, and not the one that empties the field, after which a sync run would create a
    second parent issue. The sync run after that command creates nothing and links nothing."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    report(sync, tmp_path)
    spec = "orgs/acme/projects/7"
    sync.run(tmp_path, "project", "set", PROJECT, "twin", spec)
    before = len(sync.github.requests())

    refused = [sf.outcome(sync.run(tmp_path, "gh", "sync", "plan", NAME)), sf.outcome(run(sync, tmp_path, "-y")), new(sync, tmp_path, creating(under=None, into=NOTES), name="second")]
    left = (sent(sync, before), twin_field(store))
    mended = sync.run(tmp_path, "project", "set", PROJECT, "twin", MADE)
    found = report(sync, tmp_path)

    words = "coduck: the project {project} names {spec} as its twin, and the parent issue of the sync config {name} is {made}, which the GitHub sync last paired the project with, while a project has one counterpart on GitHub: "
    words += "name that issue again with coduck project set {project} twin {made}, or retire the sync config that is not to sync the project, with coduck gh sync retire\n"
    assert refused == [(1, "", words.format(project=PROJECT, spec=spec, name=name, made=MADE)) for name in (NAME, NAME, "second")]
    assert (left, mended.status) == (([], spec), 0)
    assert (found["created"]["github"], found["pushed"], found["edits"], found["status"]) == ([], [], [], 0)
    assert (len(sent(sync, 0, "create")), [one.op for one in sent(sync, before, *LINKS)], twin_field(store), sync.github.sub_issues(ABOVE), sync.github.sub_issues(MADE)) == (2, [], MADE, [MADE], [f"{WORK}#3"])


@pytest.mark.parametrize("change", ["emptied", "set to another issue", "written"])
def test_a_twin_field_that_changed_since_the_command_started_holds_for_its_look(sync, isolated, tmp_path, change):
    """Rule 940: a look reads the sync config with the issue that the twin field of the project names when the
    look reads it, whatever issue the command took the sync config with when it started. A person who empties the
    field, writes another issue into it, or writes one into an empty field, once a plan has started and before
    it looks at both sides, gets the plan of a command that started after the change: the pair of the issue that
    the field names no more is dropped, an emptied field has the parent issue created and linked, and an issue
    that was written is taken as the parent issue."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    other = sync.github.issue(NOTES, TITLE, BRIEF)
    if change != "written":
        report(sync, tmp_path)
    typed = ["project", "unset", PROJECT, "twin"] if change == "emptied" else ["project", "set", PROJECT, "twin", other]

    ran = child(sync, tmp_path, MEANWHILE.format(typed=typed), "gh", "sync", "plan", "-j", NAME)
    after = planned(sync, tmp_path)

    assert (ran.returncode, ran.stderr, twin_field(store)) == (0, "", None if change == "emptied" else other)
    assert json.loads(ran.stdout) == after
    assert steps_of(after) == {
        "emptied": [("drop", KEY, MADE, None), ("create-github", KEY, None, WORK), ("link", KEY, None, ABOVE)],
        "set to another issue": [("drop", KEY, MADE, None), ("found", KEY, other, None), ("put-in", "1-fold-accents", f"{WORK}#3", other)],
        "written": [("found", KEY, other, None), ("create-github", "1-fold-accents", None, WORK)],
    }[change]


def test_a_look_that_github_refuses_names_the_repository_of_new_twins_while_the_project_names_no_issue(sync, isolated, tmp_path):
    """Rule 941: while the project names no issue, the side of GitHub of the sync config is an issue that is not
    there yet, and a look reads no parent issue and no list of sub-issues: it asks about the repository in which
    the sync config creates twins, and reads by its number the twin that an issue of the board has already, with
    its comments where the sync config syncs them. So a plan and a sync run that GitHub refuses name that
    repository as what gh cannot reach, and nothing is written."""
    store = started(sync, isolated, {}, (), config=creating(into=NOTES, create_in=WORK))
    before = (sf.main(store), sync.github.holds())

    sync.github.refuse("user", 403, "Resource not accessible by integration", times=2)
    refused = [sync.run(tmp_path, "gh", "sync", "plan", NAME), run(sync, tmp_path, "-y")]

    assert [sf.outcome(one) for one in refused] == [(1, "", f"coduck: gh cannot reach {WORK} on GitHub, which answered 403: Resource not accessible by integration\n")] * 2
    assert (sf.main(store), sync.github.holds()) == before


# ==== new


def test_new_checks_where_the_parent_issue_is_created_and_what_it_hangs_under_and_writes_nothing(sync, isolated, tmp_path):
    """Rule 947: new registers a sync config that creates its parent issue and creates nothing: it reads the issue
    to create under by its number and the repository of the new issue, each request once, also for the plan of a
    first sync run that it prints, whose look reads nothing more, since the project names no issue and no issue of
    its board has a twin. The line of the
    registration names the side of GitHub as the new issue that a sync run creates, and the plan follows."""
    hub(sync)
    store = seeded(isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), project=board("1-fold-accents", twin=None))
    before = (sf.main(store), sync.github.holds())

    ran = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, creating()))
    bare = sync.run(tmp_path, "gh", "sync", "new", "bare", sync.written("bare", creating(under=None, into=NOTES)))

    assert (ran.status, ran.err, bare.status, bare.err) == (0, "", 0, "")
    assert ran.out.splitlines()[:6] == [
        f"registered sync config {NAME}: project {PROJECT} in default with a new issue in {WORK} under {ABOVE}",
        f"sync config {NAME}: 0 issues on GitHub and 1 local issue in its sync sets, 0 pairs",
        f"  create on GitHub  {KEY}  in {WORK}",
        f"  link under {ABOVE}  {KEY}",
        f"  create on GitHub  1-fold-accents  in {WORK}",
        "A sync run would create 2 issues on GitHub and 0 issues locally.",
    ]
    assert bare.out.splitlines()[0] == f"registered sync config bare: project {PROJECT} in default with a new issue in {NOTES}"
    assert came(sync, 0)[:4] == [("user", None, 200), ("issue", ABOVE, 200), ("statuses", None, 200), ("repository", None, 200)]
    assert [one for one in came(sync, 0) if one[0] == "issue"] == [("issue", ABOVE, 200)]
    assert ((sf.main(store), sync.github.holds()), sorted(row["name"] for row in syncdb.Db().configs())) == (before, ["bare", NAME])


def test_new_refuses_an_issue_to_create_under_that_is_no_issue_gh_can_read_or_that_is_full(sync, isolated, tmp_path):
    """Rule 947: new reads the issue under which the parent issue is created, and refuses a sync config whose issue
    is not there, was deleted, moved to another repository or is a pull request, in the words of a parent issue
    that is none, for the issue under which the parent issue is created; and one that holds a hundred sub-issues,
    the most GitHub takes, by the count in the answer for that issue. It registers nothing."""
    hub(sync)
    seeded(isolated, {}, (), project=board(twin=None))
    pull = sync.github.pull_request(WORK)
    moved = sync.github.issue(WORK, "Moved since")
    there = sync.github.transfer(moved, NOTES)
    deleted = sync.github.issue(WORK, "Deleted since")
    sync.github.delete(deleted)
    full = sync.github.issue(WORK, "A full roadmap")
    with sync.github.changing() as held:
        for number in range(100):
            ghapi.link(held, full, ghapi.make_issue(held, NOTES, f"Part {number}"))

    refused = [new(sync, tmp_path, creating(under=address)) for address in (f"{WORK}#99", deleted, moved, pull, full)]

    what = "under which the parent issue is created"
    assert refused == [
        (1, "", f"coduck: gh cannot read the issue {WORK}#99, {what}: GitHub answered 404, Not Found\n"),
        (1, "", f"coduck: the issue {deleted}, {what}, is gone: GitHub answered 410, the issue was deleted\n"),
        (1, "", f"coduck: the issue {moved}, {what}, moved to {there} on GitHub, and a sync config names it where it is: register one that names {there}\n"),
        (1, "", f"coduck: {pull} is a pull request, not an issue, and a parent issue is created under an issue\n"),
        (1, "", f"coduck: {full} holds 100 sub-issues, the most GitHub takes, so no issue can be linked under it\n"),
    ]
    assert [row["name"] for row in syncdb.Db().configs()] == []


def test_new_refuses_a_repository_of_the_parent_issue_where_the_login_may_not_write_and_a_public_one_without_y(sync, isolated, tmp_path):
    """Rule 947: the login of gh may write issues in the repository in which the parent issue is created, in the
    one for a new twin and in that of the issue to create under, and a public one among the three is refused
    without -y, in words that name it and what the sync config does there, and taken with it."""
    hub(sync)
    sync.github.repo("acme/closed", permission="read")
    sync.github.repo("acme/open", private=False)
    reading = sync.github.issue("acme/closed", "A roadmap to read")
    shown = sync.github.issue("acme/open", "A public roadmap")
    seeded(isolated, {}, (), project=board(twin=None))

    may_not = "{login}, the login of gh, may not write issues in the repository {repo}: the GitHub sync needs the right to push there or to triage its issues"
    public = "the repository acme/open, {what}, is public, so anyone can read {held}; agree to that with -y"
    refused = [
        new(sync, tmp_path, creating(under=None, into="acme/closed", create_in=WORK)),
        new(sync, tmp_path, creating(under=reading, into=WORK)),
        new(sync, tmp_path, creating(under=None, into="acme/open")),
        new(sync, tmp_path, creating(under=None, into="acme/open", create_in=WORK)),
        new(sync, tmp_path, creating(under=shown, into=WORK)),
    ]
    taken = new(sync, tmp_path, creating(under=shown, into=WORK), "-y")

    assert refused == [
        (1, "", f"coduck: {may_not.format(login=gh.LOGIN, repo='acme/closed')}\n"),
        (1, "", f"coduck: {may_not.format(login=gh.LOGIN, repo='acme/closed')}\n"),
        (1, "", f"coduck: {public.format(what='in which the sync config creates twins', held='everything that is synced there')}\n"),
        (1, "", f"coduck: {public.format(what='in which the sync config creates its parent issue', held='everything that is synced there')}\n"),
        (1, "", f"coduck: {public.format(what='which holds the issue under which the sync config creates its parent issue', held='that the parent issue is linked there')}\n"),
    ]
    assert (taken[0], taken[2], [row["name"] for row in syncdb.Db().configs()]) == (0, "", [NAME])


def test_new_checks_an_issue_that_the_twin_field_names_as_a_parent_issue_and_refuses_a_github_project_there(sync, isolated, tmp_path):
    """Rules 947 and 948: where the twin field of the project names an issue, that issue is the parent issue, and
    new checks it as the parent issue of a sync config that names one: one that is gone is refused, in the words
    that give the way out. A field that names a GitHub Project names no issue, and is refused as a project that
    names another thing than its sync config, in words that say what the sync config creates."""
    hub(sync)
    deleted = sync.github.issue(WORK, "Deleted since")
    sync.github.delete(deleted)
    spec = "orgs/acme/projects/7"
    store = seeded(isolated, {}, (), project=board(twin=deleted))

    gone = new(sync, tmp_path, creating())
    edited(store, {BOARD_FILE: board(twin=spec)})
    before = len(sync.github.requests())
    other = new(sync, tmp_path, creating())

    root = f"a new issue in {WORK} under {ABOVE}"
    assert gone == (1, "", f"coduck: the parent issue {deleted} is gone: GitHub answered 410, the issue was deleted; coduck project unset {PROJECT} twin empties the twin field of the project, after which the next sync run creates a new parent issue\n")
    words = f"the project {PROJECT} names {spec} as its twin, and the sync config {NAME} names {root}, while a project has one counterpart on GitHub: "
    words += f"empty the field with coduck project unset {PROJECT} twin, so that a sync run writes {root} into it, or retire the sync config that is not to sync the project, with coduck gh sync retire"
    assert other == (1, "", f"coduck: {words}\n")
    assert (sent(sync, before), [row["name"] for row in syncdb.Db().configs()]) == ([], [])


# ==== what the commands show


def test_list_names_the_parent_issue_once_the_sync_created_it(sync, isolated, tmp_path):
    """Rule 948: list and list -j read no state repository, so they name the side of GitHub of a sync config
    that creates its parent issue from the pairs cache: as the issue that a sync run paired its project with, and
    while none did, in words that hold whatever the twin field of the project says: the issue that the project
    names, or else the new issue that a sync run creates, with its repository and the issue it is created under.
    The report prints the create in the line of every create, with the pair of the project, and the link among
    what was pushed."""
    started(sync, isolated, {}, ())
    sync.registered("bare", creating(under=None, into=NOTES))

    def sides() -> tuple[list, list]:
        listed = json.loads(sync.run(tmp_path, "gh", "sync", "list", "-j").out)["configs"]
        lines = sync.run(tmp_path, "gh", "sync", "list").out.splitlines()
        return [(one["name"], one["kind"], one["local"], one["github"]) for one in listed], [" ".join(line.split()) for line in lines]

    before = sides()
    ran = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME)
    after = sides()

    to_come = f"the issue that its project names, or else a new issue in {WORK} under {ABOVE}"
    assert before[0] == [("bare", "project", PROJECT, f"the issue that its project names, or else a new issue in {NOTES}"), (NAME, "project", PROJECT, to_come)]
    assert before[1] == [f"bare project sync project {PROJECT} in default the issue that its project names, or else a new issue in {NOTES} never run no open items", f"{NAME} project sync project {PROJECT} in default {to_come} never run no open items"]
    assert (ran.status, ran.out.splitlines()[:3]) == (0, [f"sync run 1 of {NAME}", f"  created on GitHub  {KEY}  {MADE}  in {WORK}", f"  pushed             {KEY}  {MADE}  parent: none to {ABOVE}"])
    assert after[0] == [("bare", "project", PROJECT, MADE), (NAME, "project", PROJECT, MADE)]
    assert after[1][1].startswith(f"{NAME} project sync project {PROJECT} in default {MADE} last run ")


# ==== beside other sync configs


def test_a_product_sync_of_that_repository_gives_the_new_parent_issue_no_local_issue(sync, isolated, tmp_path):
    """Rules 669, 879 and 946: between the answer of GitHub and the write of the twin field, the open step of the
    create holds the new issue back from every other sync config: a product sync of its repository plans no local
    issue for it, and a second sync config that creates the parent issue of the same project plans no create,
    neither of the parent issue nor, with no parent issue to link it under, of the twin that the issue of the
    board lacks. Once the field names the new issue, it is taken for every other sync config: the product sync
    counts it in no set, and the second sync config takes it as its parent issue and creates nothing."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", product="2-notes")}, ("1-fold-accents",))
    sync.registered("work", gs.coduck_config(product=ONE, repo=WORK))
    sync.registered("second", creating(under=None, into=NOTES))

    killed = child(sync, tmp_path, FIELD_CUT.format(before=True), "gh", "sync", "run", "-y", NAME)
    held_back = (planned(sync, tmp_path, name="work"), planned(sync, tmp_path, name="second"))
    report(sync, tmp_path)
    taken = planned(sync, tmp_path, name="work")
    arrived = report(sync, tmp_path, name="work")
    second = report(sync, tmp_path, name="second")

    twin = f"{WORK}#3"
    assert (killed.returncode, steps_of(held_back[0], "create-local"), steps_of(held_back[1]), held_back[1]["sets"]["missing_remote"]) == (KILLED, [("create-local", None, ABOVE, ONE)], [], [{"local": "1-fold-accents"}])
    assert ([one["github"] for one in taken["sets"]["gh"]], [one["github"] for one in taken["sets"]["missing_local"]]) == ([ABOVE, twin], [ABOVE])
    assert ([one["github"] for one in arrived["created"]["local"]], second["created"]["github"], of_project(second)) == ([ABOVE], [], [])
    assert (len(sent(sync, 0, "create")), sync.github.parent_of(MADE), sync.github.sub_issues(MADE), arrived["status"], second["status"]) == (2, ABOVE, [twin], 0, 0)


def test_a_sync_config_with_parent_and_one_that_creates_take_each_others_place(sync, isolated, tmp_path):
    """Rules 876 and 949: a sync config that creates its parent issue takes the place of one that names a parent
    issue: the twin field names that issue, so the new one takes it, creates nothing and links nothing. Back, a
    sync config that names the issue of the field is taken, and one that names another issue is refused, in words
    that name the sync config which pairs the project with the issue of its field."""
    hub(sync)
    parent = sync.github.issue(WORK, TITLE, BRIEF)
    seeded(isolated, {}, (), project=board(twin=parent))
    sync.registered("named", tp.parent_config(parent=parent))
    report(sync, tmp_path, name="named")
    before = len(sync.github.requests())

    taken = sync.run(tmp_path, "gh", "sync", "new", "-r", "named", NAME, sync.written(NAME, creating()))
    found = report(sync, tmp_path)
    other = new(sync, tmp_path, tp.parent_config(parent=ABOVE), "-r", NAME, name="another")
    back = new(sync, tmp_path, tp.parent_config(parent=parent), "-r", NAME, name="back")

    assert (taken.status, taken.out.splitlines()[:2]) == (0, [f"registered sync config {NAME}: project {PROJECT} in default with {parent}", f"retired sync config named, from whose last read of GitHub {NAME} goes on"])
    assert (found["created"]["github"], found["pushed"], found["status"], sent(sync, before, "create", *LINKS), sync.github.parent_of(parent), base_of(SLOT)) == ([], [], 0, [], None, None)
    assert other == (1, "", tp_another_twin(parent, ABOVE, "another", NAME))
    assert (back[0], back[2], [(row["name"], row["retired"] is not None) for row in syncdb.Db().configs()]) == (0, "", [("back", False), (NAME, True), ("named", True)])


def tp_another_twin(twin: str, root: str, name: str, other: str) -> str:
    """What a command is refused with where the twin field of the project names another thing than its sync
    config, with the sync config that pairs the project with what the field names."""
    return (
        f"coduck: the project {PROJECT} names {twin} as its twin, and the sync config {name} names {root}, while a project has one counterpart on GitHub: "
        f"empty the field with coduck project unset {PROJECT} twin, so that a sync run writes {root} into it, or retire the sync config that is not to sync the project, with coduck gh sync retire {other} for the one that pairs it with {twin}\n"
    )


def test_a_sync_config_that_creates_hands_the_link_it_did_not_make_to_the_one_that_takes_its_place(sync, isolated, tmp_path):
    """Rule 949: between two sync configs that create the parent issue, the one that takes the place of the other
    is handed what that one kept of the link, with its failure: the pairs cache and the failure name it from then
    on. So a link that was not made is made, once it is tried again, under the issue that the new sync config
    names. One that names no issue to create under has nothing to link, and the failure is over."""
    started(sync, isolated, {}, ())
    other = sync.github.issue(NOTES, "Another roadmap")
    sync.github.refuse(LINK, 200, LIMIT)
    report(sync, tmp_path, status=(3,))

    def links_kept() -> dict[str, Base]:
        held = tp.pair_of(KEY)
        return {} if held is None else {name: base for name, base in held.base.items() if name.startswith("parent ")}

    registered = sync.run(tmp_path, "gh", "sync", "new", "-r", NAME, "next", sync.written("next", creating(under=other, into=WORK)))
    handed = (kept_failures(), links_kept())
    before = len(sync.github.requests())
    waits = report(sync, tmp_path, name="next", status=(3,))
    quiet = sent(sync, before, *LINKS)
    sync.run(tmp_path, "gh", "sync", "retry", KEY, "parent")
    found = report(sync, tmp_path, name="next")
    sync.registered("bare", creating(under=None, into=WORK), "-r", "next")

    assert (registered.status, registered.out.splitlines()[0]) == (0, f"registered sync config next: project {PROJECT} in default with {MADE}")
    assert handed == ([(KEY, "parent next", ABOVE, {"parent": None})], {"parent next": Base(None, None)})
    assert ([(one["kind"], one["attribute"]) for one in waits["open_items"]], quiet) == ([("failure", "parent")], [])
    assert (of_project(found), sync.github.parent_of(MADE), sync.github.sub_issues(ABOVE), found["status"]) == ([("parent", None, other)], other, [], 0)
    assert links_kept() == {"parent bare": Base(other, other)}


def test_a_failure_of_the_link_that_is_handed_to_a_sync_config_which_names_no_issue_to_create_under_is_over(sync, isolated, tmp_path):
    """Rule 949: a sync config that creates its parent issue under no issue has no link to make. Where it takes
    the place of one whose link GitHub refused, it is handed that failure with what the pairs cache keeps of the
    link, and the failure is over at its next look, by itself: its first sync run ends with 0, leaves no open
    item, keeps no failure, and sends nothing for a link."""
    started(sync, isolated, {}, ())
    sync.github.refuse(LINK, 200, LIMIT)
    report(sync, tmp_path, status=(3,))

    sync.registered("bare", creating(under=None, into=WORK), "-r", NAME)
    handed = (kept_failures(), base_of("parent bare"), base_of(SLOT))
    before = len(sync.github.requests())
    found = report(sync, tmp_path, name="bare")

    assert handed == ([(KEY, "parent bare", ABOVE, {"parent": None})], Base(None, None), None)
    assert (found["failures"], found["open_items"], found["pushed"], found["status"]) == ([], [], [], 0)
    assert (kept_failures(), sent(sync, before, *LINKS), sync.github.parent_of(MADE), sync.run(tmp_path, "gh", "sync", "status", "bare").status) == ([], [], None, 0)


def test_a_sync_config_that_takes_the_place_of_one_which_synced_the_children_is_handed_the_link_of_the_parent_issue_alone(sync, isolated, tmp_path):
    """Rules 902 and 949: a sync config that syncs the children of an issue keeps the parent of each of its pairs
    under the name by which it keeps the link of its parent issue. One that creates its parent issue and does not
    sync the children is handed, of all that the one it replaces kept under that name, what the pair of its
    project holds, the link of the parent issue: the parents of the other pairs stay under the name of the old
    one, as for every sync config that does not sync the children, so that no later one takes them for its own."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), config=creating(more='[sync]\nrelations = ["children"]\n'))
    report(sync, tmp_path)

    def parents_kept() -> dict[str, dict[str, Base]]:
        return {pair.local: {name: base for name, base in pair.base.items() if name.startswith("parent ")} for pair in syncdb.Db().pairs("coduck:default")}

    before = parents_kept()
    sync.registered("next", creating(), "-r", NAME)

    assert before == {KEY: {SLOT: Base(ABOVE, ABOVE)}, "1-fold-accents": {SLOT: Base(None, None)}}
    assert parents_kept() == {KEY: {"parent next": Base(ABOVE, ABOVE)}, "1-fold-accents": {SLOT: Base(None, None)}}


# ==== beside create_with and select


# The labels of create_with of the side of GitHub, as a line under [project.github], and what a plan says of them.
EPIC = 'create_with = { labels = ["Epic"] }\n'
GETS = "Each issue created on GitHub gets the label Epic."


def test_the_new_parent_issue_gets_the_labels_of_create_with(sync, isolated, tmp_path):
    """Rules 938 and 942: the parent issue is an issue that the sync config creates on GitHub, so it gets the
    labels of `[project.github] create_with`, in the one request of its create. A plan that creates the parent
    issue alone says so in the line after the count of the creates, and its document holds `create_with`. The
    labels are out of the merge: the pair of the project keeps no labels in its sync base, and where a person
    takes the label off the parent issue, no sync run puts it back."""
    store = started(sync, isolated, {}, (), config=creating() + EPIC)

    plan = planned(sync, tmp_path)
    lines = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    found = report(sync, tmp_path)
    made = sync.github.state_of(MADE)["labels"]
    sync.github.edit(MADE, labels=[])
    taken_off = [report(sync, tmp_path), report(sync, tmp_path)]

    assert lines[1:] == [f"  create on GitHub  {KEY}  in {WORK}", f"  link under {ABOVE}  {KEY}", "A sync run would create 1 issue on GitHub and 0 issues locally.", GETS, "It would change 1 relation on GitHub and 0 relations locally."]
    assert (plan["create_with"], [one.body for one in sent(sync, 0, "create")], made) == ({"github": ["Epic"], "local": []}, [{"title": TITLE, "body": BRIEF, "labels": ["Epic"], "assignees": []}], ["Epic"])
    assert (found["created"]["github"], twin_field(store), sync.github.sub_issues(ABOVE)) == ([{"local": KEY, "github": MADE, "where": WORK}], MADE, [MADE])
    held = tp.pair_of(KEY)
    assert held is not None and sorted(held.base) == sorted(["title", "text", "state", SLOT])
    assert ([(one["pushed"], one["status"]) for one in taken_off], sync.github.state_of(MADE)["labels"], planned(sync, tmp_path)["steps"]) == ([([], 0), ([], 0)], [], [])


@pytest.mark.parametrize("select", ["github", "local"])
def test_the_parent_issue_is_created_whatever_select_says(sync, isolated, tmp_path, select):
    """Rules 939 and 941: `select` says which issues of the board without a counterpart get one, and the pair of
    the project is in no sync set, so under every value the first sync run creates the parent issue and links it.
    With `github` the issue of the board, which has no twin, gets none: it stays on the board, unpaired, and the
    plan counts it. With `local` it gets its twin under the new issue, and a sub-issue that a person adds under the
    new issue on GitHub gets no local issue: it stays as it is, and the plan counts it."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), config=creating(more=f'[sync]\nselect = "{select}"\n'))

    first = planned(sync, tmp_path)
    found = report(sync, tmp_path)
    orphan: str | None = None
    if select == "local":
        orphan = sync.github.issue(WORK, "From work", status="Todo")
        sync.github.sub_issue(MADE, orphan)
    later = planned(sync, tmp_path)
    lines = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    again = report(sync, tmp_path)

    creates = [("create-github", KEY, None, WORK), ("link", KEY, None, ABOVE)]
    assert (of_project(found), twin_field(store), sync.github.sub_issues(ABOVE), found["status"], found["open_items"]) == ([("parent", None, ABOVE)], MADE, [MADE], 0, [])
    if select == "github":
        assert (steps_of(first), first["not_selected"], later["not_selected"]) == (creates, [{"local": "1-fold-accents"}], [{"local": "1-fold-accents"}])
        assert (found["created"]["github"], sync.github.sub_issues(MADE), sf.file_at(store, "issues/1-fold-accents.md")) == ([{"local": KEY, "github": MADE, "where": WORK}], [], issue("Fold accents"))
        assert "1 local issue stays without a twin: this sync config selects issues on GitHub alone." in lines
    else:
        twin = f"{WORK}#3"
        assert (steps_of(first), first["not_selected"], later["not_selected"]) == ([*creates, ("create-github", "1-fold-accents", None, WORK)], [], [{"github": orphan}])
        assert (found["created"]["github"], sync.github.sub_issues(MADE)) == ([{"local": KEY, "github": MADE, "where": WORK}, {"local": "1-fold-accents", "github": twin, "where": WORK}], [twin, orphan])
        assert "1 issue on GitHub stays without a local issue: this sync config selects local issues alone." in lines
    assert (later["steps"], again["created"], again["status"], again["open_items"]) == ([], {"local": [], "github": []}, 0, [])
