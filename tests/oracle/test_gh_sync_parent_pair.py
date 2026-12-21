"""Rules 876 to 880: the project of a project sync and what the sync config names on GitHub. The twin field of the
project is the record of the pairing, for a parent issue and for a GitHub Project alike: a sync run writes it where
it is empty, and a project whose field names another thing refuses `new`, `setup`, a plan and a sync run. With a
parent issue the project and that issue are a pair of the sync, known by the local key `project:NAME`: its title, its
brief and whether it is open are merged with the title, the text and the state of the parent issue as the sync
attributes of every pair are, with a sync base, conflicts that `take` settles and `diff` shows, and failures that
`retry` tries again. The issue that the field names is taken for every other sync config of the state repository
while the field names it, whoever wrote it and also once its sync config is retired. And `coduck gh sync setup`
takes a parent issue, into a project that exists or into one it makes with the title and the text of that issue.

Each test runs the commands in the child Python of tests/ghsyncfixtures.py with no pause after a write, against the
stand-in for GitHub of tests/ghapi.py. No test reaches GitHub. The board and the look of a project sync with a
parent issue are in tests/oracle/test_gh_sync_parent.py, whose helpers these tests share."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import test_gh_sync_parent as tp
import test_gh_sync_setup as su
import test_gh_sync_watch as tw
from test_gh_sync_parent import (
    BOARD_FILE,
    BRIEF,
    KEY,
    NAME,
    NOTES,
    ONE,
    PARENT,
    PROJECT,
    TITLE,
    WORK,
    board,
    child,
    edited,
    hub,
    issue,
    parent_config,
    planned,
    report,
    run,
    seeded,
    sent,
    started,
)

import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
import syncpaircases as pc
from coduck import syncdb
from coduck.syncvalues import Base
from conftest import environment

SPEC = "orgs/acme/projects/7"
KILLED = -9
# The child Python of a sync run that is killed where its local issue store writes the twin field of the project:
# before the store wrote it, or once it wrote it and before the sync run went on.
RECORD_CUT = """import os, signal, sys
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


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


@pytest.fixture
def setup_of(sync: gs.Sync, tmp_path: Path) -> Iterator:
    """Starts coduck gh sync setup at a pseudo terminal, in the folder of the test; after the test it has ended."""
    made: list[su.Setup] = []

    def start() -> su.Setup:
        made.append(su.Setup(sync, tmp_path))
        return made[-1]

    yield start
    for one in made:
        if one.proc.poll() is None:
            one.proc.kill()
            one.proc.wait()
        if one.master >= 0:
            os.close(one.master)


def digest(text: str) -> dict:
    """A text as a document of the sync gives it: the number of its lines and its digest."""
    return {"lines": text.count("\n") + 1 if text else 0, "digest": hashlib.sha256(text.encode()).hexdigest()}


def written(found: dict) -> tuple[list[tuple], list[tuple]]:
    """What a report says was written for the pair of the project: to GitHub, and locally, each as its sync
    attribute with its value before and after."""
    pushed, pulled = ([(one["attribute"], one["from"], one["to"]) for one in found[side] if one["local"] == KEY] for side in ("pushed", "pulled"))
    return pushed, pulled


def base_of(attribute: str) -> Base | None:
    held = tp.pair_of(KEY)
    return None if held is None else held.base.get(attribute)


def synced(sync: gs.Sync, isolated, tmp_path: Path, config: str | None = None, **given) -> Path:
    """The state repository and GitHub of the tests with the project and the parent issue equal, the sync config
    registered, and one sync run made, which found the pair of the project and gave it its sync base."""
    store = started(sync, isolated, {}, (), config=config, **given)
    report(sync, tmp_path)
    return store


def project_file(store: Path) -> str:
    return sf.file_at(store, BOARD_FILE)


# ==== the twin field is the record of the pairing


@pytest.mark.parametrize("mode", ["a parent issue", "a GitHub Project"])
def test_the_first_sync_run_writes_the_twin_of_the_project_as_a_step_of_the_plan(sync, isolated, tmp_path, mode):
    """Rule 876: for a project sync of CoDuck's store, what the sync config names on GitHub is the twin of its
    project. Where the twin field of the project is empty, the plan holds one step that writes it, before every
    other, which a sync run takes and the sync log keeps: begun before the write and done after it. A sync run
    whose standard input is no terminal prints that plan and writes nothing, since the step writes the local side.
    The next plan holds no such step."""
    hub(sync)
    sync.github.project(SPEC, "The split view")
    named = PARENT if mode == "a parent issue" else SPEC
    config = parent_config() if mode == "a parent issue" else f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n'
    store = started(sync, isolated, {}, (), config=config, project=board(twin=None))

    plan = planned(sync, tmp_path)
    shown = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    unasked = run(sync, tmp_path)
    before = project_file(store)
    found = report(sync, tmp_path)
    again = planned(sync, tmp_path)

    step = {"step": "pair-project", "local": KEY, "github": named, "attribute": "twin", "from": None, "to": named, "where": None}
    assert plan["steps"][0] == step
    assert shown[1] == f"  pair the project  {KEY}  {named}"
    assert (unasked.status, f"  pair the project  {KEY}  {named}" in unasked.out.splitlines(), before) == (3, True, board(twin=None))
    assert found["pulled"][0] == {"local": KEY, "github": named, "attribute": "twin", "from": None, "to": named}
    assert project_file(store) == sf.project(TITLE, product=ONE, text=BRIEF, twin=named)
    assert sf.subjects(store)[0] == f"set twin of project {PROJECT} to {named}"
    assert [(entry["step"], entry["result"], entry["local"], entry["github"], entry["after"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "pair-project"] == [("pair-project", "begun", KEY, named, named), ("pair-project", "done", KEY, named, named)]
    assert ([one for one in again["steps"] if one["step"] == "pair-project"], found["status"]) == ([], 0)
    assert (Path(found["folder"]) / "STATUS").read_text().splitlines()[-1] == f"< {KEY} {named} twin"


def test_an_existing_project_sync_with_a_github_project_gets_the_field_at_its_next_sync_run_and_nothing_else(sync, isolated, tmp_path):
    """Rule 876: a project sync with a GitHub Project that made its sync runs before the field was written, so that
    its project names no twin, gets the field at its next sync run, by the one step of the plan, and nothing else
    changes for it: no issue is created, written or moved, on either side, and nothing of the project itself is
    synced with the GitHub Project."""
    hub(sync)
    sync.github.project(SPEC, "Another title on GitHub")
    config = f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n'
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), config=config, project=board("1-fold-accents", twin=SPEC))
    report(sync, tmp_path)
    twin = f"{WORK}#2"
    edited(store, {BOARD_FILE: board("1-fold-accents", twin=None)})
    before = (sync.github.holds(), sf.file_at(store, "issues/1-fold-accents.md"), tp.pair_of("1-fold-accents"))

    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path)

    assert [one["step"] for one in plan["steps"]] == ["pair-project"]
    assert (found["pushed"], found["pulled"], found["created"], found["edits"], found["status"]) == ([], [{"local": KEY, "github": SPEC, "attribute": "twin", "from": None, "to": SPEC}], {"local": [], "github": []}, [], 0)
    assert project_file(store) == sf.project(TITLE, product=ONE, issues=["1-fold-accents"], text=BRIEF, twin=SPEC)
    assert (sync.github.holds(), sf.file_at(store, "issues/1-fold-accents.md"), tp.pair_of("1-fold-accents")) == before
    assert (tp.pair_of(KEY), sf.file_at(store, "issues/1-fold-accents.md")) == (None, issue("Fold accents", twin=twin))


def another_twin(twin: str, root: str, name: str = NAME, other: str | None = None) -> str:
    """What a command is refused with where the twin field of the project names another thing than its sync config;
    `other` is the sync config that is registered for what the field names, which the refusal then names."""
    return (
        f"coduck: the project {PROJECT} names {twin} as its twin, and the sync config {name} names {root}, while a project has one counterpart on GitHub: "
        f"empty the field with coduck project unset {PROJECT} twin, so that a sync run writes {root} into it, or retire the sync config that is not to sync the project, with coduck gh sync retire"
        + ("" if other is None else f" {other} for the one that pairs it with {twin}")
        + "\n"
    )


@pytest.mark.parametrize("mode", ["a parent issue", "a GitHub Project"])
def test_a_project_whose_twin_names_something_else_refuses_new_a_plan_and_a_sync_run(sync, isolated, tmp_path, mode):
    """Rule 876: a project has one counterpart on GitHub. Where its twin field names another thing than the sync
    config, an issue or a GitHub Project, `new` refuses the sync config, and a plan and a sync run of a sync config
    that is registered are refused, each before GitHub is asked for anything of the project, in words that name the
    project, what its twin names, what the sync config names, and the two ways out. Once the field is emptied, the
    sync run writes it."""
    hub(sync)
    sync.github.project(SPEC, "The split view")
    other = f"{NOTES}#9" if mode == "a parent issue" else "users/ada/projects/3"
    named = PARENT if mode == "a parent issue" else SPEC
    config = parent_config() if mode == "a parent issue" else f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n'
    store = seeded(isolated, {}, (), project=board(twin=other))

    new = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, config))
    unregistered = [row["name"] for row in syncdb.Db().configs()]
    edited(store, {BOARD_FILE: board(twin=None)})
    sync.registered(NAME, config)
    edited(store, {BOARD_FILE: board(twin=other)})
    asked_before = len(sync.github.requests())
    refused = [sync.run(tmp_path, "gh", "sync", "plan", NAME), run(sync, tmp_path, "-y")]
    asked_of_github = [one.op for one in sent(sync, asked_before) if one.op != "user"]
    unset = sync.run(tmp_path, "project", "unset", PROJECT, "twin")
    found = report(sync, tmp_path)

    assert (sf.outcome(new), unregistered) == ((1, "", another_twin(other, named)), [])
    assert [sf.outcome(one) for one in refused] == [(1, "", another_twin(other, named))] * 2
    assert asked_of_github == []
    assert (unset.status, found["pulled"][0]) == (0, {"local": KEY, "github": named, "attribute": "twin", "from": None, "to": named})
    assert project_file(store) == sf.project(TITLE, product=ONE, text=BRIEF, twin=named)


@pytest.mark.parametrize("mode", ["a parent issue", "a GitHub Project"])
def test_a_project_whose_twin_names_something_else_refuses_setup(sync, setup_of, isolated, tmp_path, mode):
    """Rule 876: setup runs the checks of `new` before its last question, so a project whose twin field names
    another thing than the sync config that the answers give is refused there, in the words of `new`, with the name
    that the user gave the sync config: setup prints the sync config, ends with 1 and asks no last question.
    Nothing is registered, no file is written, and the state repository and GitHub are as they were."""
    hub(sync)
    child(sync, "From work")
    sync.github.project(SPEC, "The split view")
    sync.github.item(SPEC, sync.github.issue(WORK, "An item"))
    other = f"{NOTES}#9" if mode == "a parent issue" else "users/ada/projects/3"
    named = PARENT if mode == "a parent issue" else SPEC
    config = parent_config() if mode == "a parent issue" else f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n'
    store = seeded(isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), project=board("1-fold-accents", twin=other))
    before = (su.everything(isolated, sync, tmp_path), sf.main(store))
    setup = setup_of()

    setup.answers(
        ("Where do you start?", "1"),
        (f"Which repository or GitHub Project? gh runs as {LOGIN}.", named),
        *([] if mode == "a parent issue" else [("Where do its issues go on this machine?", "1")]),
        ("Which project?", "1"),
        ("In which repository is a twin made for an issue that starts here?", ""),
        ("Which issues?", ""),
        ("What is synced?", ""),
        ("More settings? [no]", ""),
        ("Name of the sync config? [the-split-view]", NAME),
        (f"In which file is it kept? [{NAME}.toml]", ""),
    )
    ran = setup.refused_all()

    assert (ran.status, ran.err, su.config_in(ran.out)) == (1, another_twin(other, named), config)
    assert ("Register it?" in ran.out, sorted(su.registered()), (tmp_path / f"{NAME}.toml").exists(), su.writes(sync.github)) == (False, [], False, [])
    assert (su.everything(isolated, sync, tmp_path), sf.main(store)) == before


def test_the_second_of_two_sync_configs_of_one_project_is_refused_once_the_first_wrote_the_twin(sync, isolated, tmp_path):
    """Rule 876: a project has one counterpart on GitHub. Two project syncs of one project, each with a GitHub
    Project of its own, which a version before 1.9.0 registered, are both registered while the twin field of the
    project is empty. The first of them to make a sync run writes its GitHub Project into the field, and from then
    on a plan and a sync run of the other are refused, and so is a third sync config for that project: the refusal
    names the sync config that pairs the project with what its twin names, with the command that retires it."""
    hub(sync)
    other_spec = "orgs/acme/projects/8"
    sync.github.project(SPEC, "The split view")
    sync.github.project(other_spec, "Another view")
    config = 'format = 1\n\n[project.coduck]\nproject = "{project}"\n\n[project.github]\nproject = "{spec}"\ncreate_in = "{repo}"\n'
    store = seeded(isolated, {}, (), project=board(twin=None))
    sync.registered("one", config.format(project=PROJECT, spec=SPEC, repo=WORK))
    sync.registered("two", config.format(project=PROJECT, spec=other_spec, repo=WORK))

    first = report(sync, tmp_path, name="one")
    refused = [sync.run(tmp_path, "gh", "sync", "plan", "two"), run(sync, tmp_path, "-y", name="two"), sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, parent_config()))]

    assert first["pulled"][0] == {"local": KEY, "github": SPEC, "attribute": "twin", "from": None, "to": SPEC}
    assert [sf.outcome(one) for one in refused] == [(1, "", another_twin(SPEC, other_spec, "two", "one"))] * 2 + [(1, "", another_twin(SPEC, PARENT, NAME, "one"))]
    assert (project_file(store), sorted(row["name"] for row in syncdb.Db().configs())) == (sf.project(TITLE, product=ONE, text=BRIEF, twin=SPEC), ["one", "two"])


def test_a_twin_that_names_the_parent_issue_in_another_case_is_the_record(sync, isolated, tmp_path):
    """Rule 876: GitHub reads an owner and a repository without regard to case, so a twin field that names the
    parent issue in other capitals names what the sync config names: nothing is refused, the field is left as it
    is written, and the project is paired with the parent issue as the sync config names it, so that a change of
    its title is carried."""
    store = started(sync, isolated, {}, (), project=board(twin=PARENT.upper()))

    found = report(sync, tmp_path)
    edited(store, {BOARD_FILE: board(twin=PARENT.upper(), title="Split view")})
    changed = report(sync, tmp_path)

    assert ([one for one in found["pulled"] if one["attribute"] == "twin"], found["edits"], found["status"]) == ([], [{"local": KEY, "github": PARENT}], 0)
    assert (written(changed), sync.github.state_of(PARENT)["title"], project_file(store)) == (([("title", TITLE, "Split view")], []), "Split view", board(twin=PARENT.upper(), title="Split view"))


def test_retire_leaves_the_twin_of_the_project(sync, isolated, tmp_path):
    """Rule 876: retiring a sync config leaves the twin field of its project as it is, as it leaves the twin field
    of every issue."""
    store = synced(sync, isolated, tmp_path)

    retired = sync.run(tmp_path, "gh", "sync", "retire", NAME)

    assert (retired.status, project_file(store)) == (0, board())


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_write_of_the_twin_of_the_project_that_was_cut_off_is_finished(sync, isolated, tmp_path, when):
    """Rules 742 and 876: a sync run that stopped at the write of the twin field of the project left its step open.
    The next sync run ends it before it plans: as done where the field names what the step was to write, and as
    one that never happened otherwise, after which its plan writes the field. Either way the field is written
    once, and the sync config has no open step after."""
    store = started(sync, isolated, {}, (), project=board(twin=None))
    done = subprocess.run([sys.executable, "-c", RECORD_CUT.format(before=when == "before"), "gh", "sync", "run", "-y", NAME], cwd=tmp_path, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    left = [[entry["result"] for entry in step] for step in syncdb.Db().open_steps(NAME)]

    found = report(sync, tmp_path)

    results = [(entry["step"], entry["result"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "pair-project"]
    assert (done.returncode, left) == (KILLED, [["begun"]])
    assert results == ([("pair-project", "begun"), ("pair-project", "failed"), ("pair-project", "begun"), ("pair-project", "done")] if when == "before" else [("pair-project", "begun"), ("pair-project", "done")])
    assert (project_file(store), syncdb.Db().open_steps(NAME), found["status"], found["failures"]) == (sf.project(TITLE, product=ONE, text=BRIEF, twin=PARENT), [], 0, [])
    assert [subject for subject in sf.subjects(store) if subject.startswith("set twin")] == [f"set twin of project {PROJECT} to {PARENT}"]


# ==== the project and the parent issue are a pair


def test_the_pair_of_the_project_is_found_and_counts_as_no_issue(sync, isolated, tmp_path):
    """Rules 876 to 879: in a project sync with a parent issue, the project and the parent issue are a pair, known
    by the local key project: and the full name of the project. The first sync run takes the pair into the pairs
    cache, and where the title, the brief and the state of the project are those of the parent issue, they become
    its sync base and nothing is written. The pair is among the pairs that a plan merges and in no sync set: it
    counts as no issue. The plan, the report and the sync log name it by its key."""
    hub(sync)
    child(sync, "From work", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))

    plan = planned(sync, tmp_path)
    lines = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    found = report(sync, tmp_path)
    logged = [line.partition("  step ")[2].partition("  ")[2] for line in sync.run(tmp_path, "gh", "sync", "log", NAME).out.splitlines() if KEY in line]

    assert (plan["sets"]["gh"], plan["sets"]["local"], plan["sets"]["paired"]) == ([{"github": f"{WORK}#2"}], [{"local": "1-fold-accents"}], [{"local": KEY, "github": PARENT}])
    assert lines[:2] == [f"sync config {NAME}: 1 issue on GitHub and 1 local issue in its sync sets, 1 pair", f"  take the pair  {KEY}  {PARENT}"]
    assert (found["edits"], written(found)) == ([{"local": KEY, "github": PARENT}], ([], []))
    held = tp.pair_of(KEY)
    assert held is not None and (held.twin, dict(held.base)) == (PARENT, {"title": Base(TITLE, TITLE), "text": Base(BRIEF, BRIEF), "state": Base("open", "open")})
    assert logged == [f"found  done  {KEY}  {PARENT}", f"back  done  {KEY}  {PARENT}"]
    assert (project_file(store), sync.github.state_of(PARENT)["title"], found["status"]) == (board("1-fold-accents", "2-from-work"), TITLE, 0)


def test_the_title_and_the_brief_of_the_project_are_synced_with_the_parent_issue_each_way(sync, isolated, tmp_path):
    """Rule 877: the title of the project is the title of the parent issue, and its brief, the text below its
    title, is the text of that issue. What one side changed since the two were last equal is written to the other:
    a title and a brief changed in CoDuck reach the parent issue, by an update of the issue, and a title and a text
    changed on GitHub reach the project, by the makers of project set and project text."""
    store = synced(sync, isolated, tmp_path)

    edited(store, {BOARD_FILE: board(title="The split view, wider", text="Two panes.\n\nSide by side.")})
    pushed = report(sync, tmp_path)
    on_github = sync.github.state_of(PARENT)
    sync.github.edit(PARENT, title="Split view", body="Three panes.")
    pulled = report(sync, tmp_path)

    assert written(pushed) == ([("title", TITLE, "The split view, wider"), ("text", digest(BRIEF), digest("Two panes.\n\nSide by side."))], [])
    assert (on_github["title"], on_github["body"]) == ("The split view, wider", "Two panes.\n\nSide by side.")
    assert written(pulled) == ([], [("title", "The split view, wider", "Split view"), ("text", digest("Two panes.\n\nSide by side."), digest("Three panes."))])
    assert project_file(store) == board(title="Split view", text="Three panes.")
    assert sf.subjects(store)[:2] == [f"set text of project {PROJECT}", f"set title of project {PROJECT}"]
    assert (base_of("title"), base_of("text")) == (Base("Split view", "Split view"), Base("Three panes.", "Three panes."))
    assert [one.body for one in sent(sync, 0, "update")] == [{"title": "The split view, wider"}, {"body": "Two panes.\n\nSide by side."}]
    assert (pushed["status"], pulled["status"]) == (0, 0)


def test_a_closed_parent_closes_the_project_and_a_reopened_project_reopens_the_parent(sync, isolated, tmp_path):
    """Rule 877: the state of the pair is open or closed. A parent issue that is closed, whatever the reason and
    whatever its issue status, closes the project, and one that is open opens it. Written to GitHub, closed closes
    the issue as completed and open reopens it, by the plain state of an update: no issue status is set, and the
    attribute value mapping of states takes no part. In a repository with issue statuses GitHub itself then gives
    the issue one of the category of its state, Backlog or Done, as it was seen to, so the state read back from
    that issue status is the one sent."""
    store = synced(sync, isolated, tmp_path)

    sync.github.edit(PARENT, status="Not planned")
    closed = report(sync, tmp_path)
    after_close = project_file(store)
    edited(store, {BOARD_FILE: board(state="open")})
    reopened = report(sync, tmp_path)
    on_github = sync.github.state_of(PARENT)
    edited(store, {BOARD_FILE: board(state="closed")})
    closed_here = report(sync, tmp_path)
    at_last = sync.github.state_of(PARENT)

    assert written(closed) == ([], [("state", "open", "closed")])
    assert after_close == board(state="closed")
    assert written(reopened) == ([("state", "closed", "open")], [])
    assert (on_github["state"], on_github["state_reason"], on_github["status"]) == ("open", "reopened", "Backlog")
    assert written(closed_here) == ([("state", "open", "closed")], [])
    assert (at_last["state"], at_last["state_reason"], at_last["status"], base_of("state")) == ("closed", "completed", "Done", Base("closed", "closed"))
    assert (closed["status"], reopened["status"], closed_here["status"], closed_here["failures"]) == (0, 0, 0, [])
    assert [one.body for one in sent(sync, 0, "update")] == [{"state": "open"}, {"state": "closed", "state_reason": "completed"}]
    assert sent(sync, 0, "set-status") == []


def test_a_title_changed_on_both_sides_is_a_conflict_that_diff_shows_and_take_settles_by_the_key_of_the_project(sync, isolated, tmp_path):
    """Rules 877 and 879: a title that both sides changed to different values is a conflict, an open item of the
    pair of the project, which is written nowhere. coduck gh sync status names it by the key of the pair, coduck gh
    sync diff shows both values and the sync base, and coduck gh sync take settles it, each given project: and the
    name of the project, in full or by its id; the next sync run writes the choice."""
    store = synced(sync, isolated, tmp_path)
    edited(store, {BOARD_FILE: board(title="Split view, here")})
    sync.github.edit(PARENT, title="Split view, there")

    found = report(sync, tmp_path, status=(3,))
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    diff = sync.run(tmp_path, "gh", "sync", "diff", f"project:{PROJECT}", "title")
    as_json = json.loads(sync.run(tmp_path, "gh", "sync", "diff", "-j", "project:1").out)
    taken = sync.run(tmp_path, "gh", "sync", "take", "project:1", "title", "github")
    settled = report(sync, tmp_path)

    assert (found["conflicts"], written(found), [(one["kind"], one["local"], one["github"], one["attribute"]) for one in found["open_items"]]) == ([{"local": KEY, "github": PARENT, "attribute": "title"}], ([], []), [("conflict", KEY, PARENT, "title")])
    assert (status.status, status.out.splitlines()[1].split()[:4]) == (3, ["C", KEY, PARENT, "title"])
    assert sf.outcome(diff) == (0, f"{KEY} and {PARENT}\ntitle\n  local   Split view, here\n  github  Split view, there\n  base    {TITLE}\n", "")
    assert as_json == {"format": 1, "local": KEY, "github": PARENT, "attributes": [{"attribute": "title", "local": "Split view, here", "github": "Split view, there", "base": {"local": TITLE, "github": TITLE}}]}
    assert sf.outcome(taken) == (0, f"the next sync run writes the title of {PARENT} to {KEY}\n", "")
    assert (written(settled), project_file(store), settled["open_items"], settled["status"]) == (([], [("title", "Split view, here", "Split view, there")]), board(title="Split view, there"), [], 0)


@pytest.mark.parametrize("text_merge", ["auto", "confirm"])
def test_a_brief_changed_on_both_sides_is_merged_by_lines(sync, isolated, tmp_path, text_merge):
    """Rules 877 and 650: text_merge holds for the brief of the project. A brief that both sides changed in other
    lines is merged by lines: with auto the merge is written to both sides, and with confirm it waits as an open
    item, with its four texts in the folder of open items under the key of the pair, until coduck gh sync take
    takes the merge."""
    first = "The first line.\n\nThe middle.\n\nThe last line."
    more = "" if text_merge == "auto" else '[sync]\ntext_merge = "confirm"\n'
    store = started(sync, isolated, {}, (), config=parent_config(more), project=board(text=first))
    hub_text = sync.github.state_of(PARENT)["body"]
    sync.github.edit(PARENT, body=first)
    report(sync, tmp_path)
    edited(store, {BOARD_FILE: board(text=first.replace("first", "very first"))})
    sync.github.edit(PARENT, body=first.replace("last", "very last"))
    merged = first.replace("first", "very first").replace("last", "very last")

    found = report(sync, tmp_path, status=(0,) if text_merge == "auto" else (3,))
    waiting = [(one["kind"], one["local"], one["attribute"]) for one in found["open_items"]]
    folder = Path(found["folder"]) / KEY
    if text_merge == "confirm":
        texts = {name: (folder / f"{name}.md").read_text() for name in ("local", "github", "base", "merged")}
        took = sync.run(tmp_path, "gh", "sync", "take", f"project:{PROJECT}", "text", "merged")
        found = report(sync, tmp_path)
        assert (waiting, took.status, texts["merged"], texts["base"]) == ([("waits", KEY, "text")], 0, f"{merged}\n", f"{first}\n")

    assert hub_text == BRIEF
    assert sorted(attribute for side in written(found) for attribute, _, _ in side) == ["text", "text"]
    assert (sf.file_at(store, BOARD_FILE), sync.github.state_of(PARENT)["body"], found["status"]) == (board(text=merged), merged, 0)
    assert (folder / "merged.md").read_text() == f"{merged}\n"


def test_excluded_fields_leave_a_sync_attribute_of_the_project_alone(sync, isolated, tmp_path):
    """Rule 877: the title, the brief and the state of the project are synced each only where the sync config syncs
    that sync attribute. With the text among its excluded_fields, a brief that differs from the text of the parent
    issue is left alone on both sides and is no conflict, while the title is carried."""
    more = '[sync]\nexcluded_fields = ["text"]\n'
    store = started(sync, isolated, {}, (), config=parent_config(more), project=board(text="A brief of its own."))
    first = report(sync, tmp_path)
    edited(store, {BOARD_FILE: board(title="Split view", text="A brief of its own, changed.")})

    found = report(sync, tmp_path)

    held = tp.pair_of(KEY)
    assert (first["conflicts"], first["open_items"], written(found)) == ([], [], ([("title", TITLE, "Split view")], []))
    assert held is not None and sorted(held.base) == ["state", "title"]
    assert (sync.github.state_of(PARENT)["body"], sf.file_at(store, BOARD_FILE)) == (BRIEF, board(title="Split view", text="A brief of its own, changed."))


def test_the_filters_and_since_do_not_drop_the_pair_of_the_project(sync, isolated, tmp_path):
    """Rule 878: the filters and since of the sync config are for the issues of the board. The pair of the project
    is always in the sync: with a filter of each kind that neither the project nor the parent issue passes, and a
    since after both were last changed, a change of the title still reaches the other side."""
    more = '[project.coduck.filters]\nstate = ["complete"]\nlabels = { all = ["never"] }\n\n[project.github.filters]\nauthor = ["nobody"]\nlabels = { any = ["never"] }\n\n[sync]\nsince = "2099-01-01"\n\n[sync.filters]\nlabels = { any = ["never"] }\n'
    store = synced(sync, isolated, tmp_path, config=parent_config(more))
    edited(store, {BOARD_FILE: board(title="Split view")})

    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path)

    assert (plan["sets"]["gh"], plan["sets"]["local"], plan["sets"]["paired"]) == ([], [], [{"local": KEY, "github": PARENT}])
    assert (written(found), sync.github.state_of(PARENT)["title"], found["status"]) == (([("title", TITLE, "Split view")], []), "Split view", 0)


def test_a_first_sync_run_of_a_project_and_a_parent_that_differ_leaves_conflicts_and_writes_neither(sync, isolated, tmp_path):
    """Rules 877 and 661: the first merge of the pair has no sync base, as that of a pair found in a twin field:
    values that are equal become the sync base, and values that differ are a conflict to settle, with nothing
    overwritten. A project and a parent issue whose titles and texts differ are left as they are, each difference
    an open item, which the plan names too, while the state, which is equal, gets its sync base."""
    hub(sync)
    store = started(sync, isolated, {}, (), project=board(twin=None, title="Split view", text="Our own brief."))
    before = sync.github.holds()

    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path, status=(3,))

    items = [("conflict", KEY, PARENT, "title"), ("conflict", KEY, PARENT, "text")]
    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in plan["open_items"]] == items
    assert ([one["step"] for one in plan["steps"]], [(one["kind"], one["local"], one["github"], one["attribute"]) for one in found["open_items"]]) == (["pair-project", "found"], items)
    assert (written(found)[0], [one for one in written(found)[1] if one[0] != "twin"]) == ([], [])
    assert (sync.github.holds(), project_file(store)) == (before, sf.project("Split view", product=ONE, text="Our own brief.", twin=PARENT))
    held = tp.pair_of(KEY)
    assert held is not None and dict(held.base) == {"state": Base("open", "open")}
    assert (Path(found["folder"]) / KEY / "local.md").read_text() == "Our own brief.\n"


def test_a_write_to_the_parent_issue_that_github_refuses_is_a_failure_that_retry_tries_again(sync, isolated, tmp_path):
    """Rules 877, 879 and 747: a write of the pair of the project that GitHub refuses has failed for good, and is a
    failure that stays, which is not sent again while neither side changed. coduck gh sync retry, given the key of
    the pair, makes the next sync run send it again."""
    store = synced(sync, isolated, tmp_path)
    edited(store, {BOARD_FILE: board(title="Split view")})
    sync.github.refuse({"op": "update", "address": PARENT}, 422, "Validation Failed")

    refused = report(sync, tmp_path, status=(3,))
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    quiet = sent(sync, before, "update")
    retried = sync.run(tmp_path, "gh", "sync", "retry", f"project:{PROJECT}")
    mended = report(sync, tmp_path)

    assert [(one["local"], one["github"], one["attribute"], one["step"], one["answer"]) for one in refused["failures"]] == [(KEY, PARENT, "title", "write-github", "GitHub answered 422: Validation Failed")]
    assert ([(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], quiet) == ([("failure", KEY, "title")], [])
    assert sf.outcome(retried) == (0, f"the next sync run tries again what failed for {KEY}: title\n", "")
    assert (written(mended), sync.github.state_of(PARENT)["title"], mended["status"]) == (([("title", TITLE, "Split view")], []), "Split view", 0)


def test_a_local_issue_whose_twin_names_the_parent_issue_is_named_twice_with_the_project(sync, isolated, tmp_path):
    """Rules 879 and 656: a local issue whose twin field names the parent issue names the twin of the project: the
    two are handled as two local issues that name one twin are, each an open item, and neither is merged."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=PARENT)}, ("1-fold-accents",))
    edited(store, {BOARD_FILE: board("1-fold-accents", title="Split view")})

    found = report(sync, tmp_path, status=(3,))

    assert [(one["kind"], one["local"], one["github"]) for one in found["open_items"]] == [("named-twice", "1-fold-accents", PARENT), ("named-twice", KEY, PARENT)]
    assert (found["pushed"], found["pulled"], sync.github.state_of(PARENT)["title"], tp.pair_of(KEY)) == ([], [], TITLE, None)


def test_a_product_sync_of_the_same_state_repository_leaves_the_pair_of_the_project(sync, isolated, tmp_path):
    """Rule 879: the pairs cache of a state repository holds the pairs of every sync config of it. The pair of a
    project is of the sync config that pairs the project with a parent issue: a product sync of the same state
    repository, which holds no such local issue, does not take it for a pair whose local issue is gone, and drops
    nothing."""
    store = synced(sync, isolated, tmp_path)
    sync.registered("work", gs.coduck_config(product=ONE, repo=NOTES))
    before = tp.pair_of(KEY)

    other = report(sync, tmp_path, name="work")
    edited(store, {BOARD_FILE: board(title="Split view")})
    found = report(sync, tmp_path)

    assert (other["dropped"], tp.pair_of(KEY) is not None, before is not None) == ([], True, True)
    assert written(found) == ([("title", TITLE, "Split view")], [])


@pytest.mark.parametrize("first", ["the parent sync", "the product sync"])
def test_a_product_sync_of_the_repository_of_the_parent_issue_gives_it_no_local_issue(sync, isolated, tmp_path, first):
    """Rule 879: the twin field of a project is a twin field of the store, and while it is empty the sync config
    that names the parent issue says what it will name. So the parent issue is taken for every sync config of the
    state repository: a product sync of its repository counts it in no sync set and gives it no local issue,
    whichever of the two makes its sync run first, and the pair of the project is merged as before."""
    hub(sync)
    other = sync.github.issue(WORK, "An issue of the repository", status="Todo")
    store = started(sync, isolated, {}, (), project=board(twin=None))
    sync.registered("work", gs.coduck_config(product=ONE, repo=WORK))
    order = (NAME, "work") if first == "the parent sync" else ("work", NAME)

    found = {name: report(sync, tmp_path, name=name) for name in order}
    plan = planned(sync, tmp_path, name="work")
    edited(store, {BOARD_FILE: board(title="Split view")})
    again = {name: report(sync, tmp_path, name=name) for name in reversed(order)}

    assert [one["github"] for one in found["work"]["created"]["local"]] == [other]
    assert ([one["github"] for one in plan["sets"]["gh"]], plan["sets"]["missing_local"], plan["steps"]) == ([other], [], [])
    assert written(again[NAME]) == ([("title", TITLE, "Split view")], [])
    assert (again["work"]["created"], again["work"]["open_items"], again["work"]["status"], again[NAME]["status"]) == ({"local": [], "github": []}, [], 0, 0)
    held = tp.pair_of(KEY)
    assert held is not None and (held.twin, sync.github.state_of(PARENT)["title"]) == (PARENT, "Split view")
    assert len([name for name in sf.files_at(store) if name.startswith("issues/")]) == 1


def test_a_local_issue_that_comes_to_name_the_parent_issue_is_named_twice_for_every_sync_config(sync, isolated, tmp_path):
    """Rules 879 and 656: once the pairs cache pairs the project with the parent issue, a local issue whose twin
    field comes to name that issue names the twin of the project. Every sync config of the state repository reads
    the two as named twice, a product sync of another repository among them: it takes no pair of the issue into
    the pairs cache, which holds a twin once, and the pair of the project stays as it is."""
    store = synced(sync, isolated, tmp_path)
    sync.registered("notes", gs.coduck_config(product=ONE, repo=NOTES))
    edited(store, {"issues/1-fold-accents.md": issue("Fold accents", twin=PARENT)})

    other = report(sync, tmp_path, name="notes", status=(3,))
    found = report(sync, tmp_path, status=(3,))

    twice = [("named-twice", "1-fold-accents", PARENT), ("named-twice", KEY, PARENT)]
    assert [[(one["kind"], one["local"], one["github"]) for one in ran["open_items"]] for ran in (other, found)] == [twice, twice]
    assert (other["edits"], other["dropped"], tp.pair_of("1-fold-accents")) == ([], [], None)
    held = tp.pair_of(KEY)
    assert held is not None and held.twin == PARENT


INNER = "2-inner-epic"
INNER_FILE, INNER_KEY = f"projects/{INNER}.md", f"project:{INNER}"


@pytest.mark.parametrize("first", ["the outer sync", "the inner sync"])
def test_a_sub_issue_that_is_the_parent_issue_of_another_project_sync_gets_no_local_issue(sync, isolated, tmp_path, first):
    """Rule 879: an issue can be a sub-issue of one parent issue and the parent issue of another project sync, an
    epic inside an epic. The project that is paired with it takes it: the sync config of the outer parent issue
    gives it no local issue and counts it in no sync set, whichever of the two makes its sync run first, and each
    of the two projects is paired with its own parent issue and merged."""
    hub(sync)
    inner = child(sync, "Inner epic", status="Todo")
    leaf = child(sync, "A leaf", parent=inner, status="Todo")
    store = started(sync, isolated, {}, (), project=board(twin=None), more={INNER_FILE: sf.project("Inner epic", product=ONE)})
    sync.registered("inner", parent_config(parent=inner).replace(PROJECT, INNER))
    order = (NAME, "inner") if first == "the outer sync" else ("inner", NAME)

    found = {name: report(sync, tmp_path, name=name) for name in order}
    again = {name: report(sync, tmp_path, name=name) for name in reversed(order)}
    edited(store, {INNER_FILE: sf.file_at(store, INNER_FILE).replace("# Inner epic", "# Inner epic, renamed")})
    renamed = report(sync, tmp_path, name="inner")

    assert (found[NAME]["created"]["local"], [one["github"] for one in found["inner"]["created"]["local"]]) == ([], [leaf])
    assert [(ran["status"], ran["open_items"]) for ran in (*found.values(), *again.values())] == [(0, [])] * 4
    outer, inside = tp.pair_of(KEY), tp.pair_of(INNER_KEY)
    assert outer is not None and inside is not None and (outer.twin, inside.twin) == (PARENT, inner)
    assert ([(one["attribute"], one["to"]) for one in renamed["pushed"] if one["local"] == INNER_KEY], sync.github.state_of(inner)["title"]) == ([("title", "Inner epic, renamed")], "Inner epic, renamed")
    assert (project_file(store), len([name for name in sf.files_at(store) if name.startswith("issues/")])) == (board(), 1)


def test_a_pair_of_a_project_that_names_its_twin_no_more_is_dropped_by_any_sync_config(sync, isolated, tmp_path):
    """Rule 879: the pairs cache keeps none that no field names. Once the sync config of a parent issue is retired
    and the twin field of its project is emptied, the pair of that project is paired with nothing: the next sync
    run of any sync config of the state repository drops it, so that the issue is free again, and a product sync
    of its repository gives it a local issue."""
    store = synced(sync, isolated, tmp_path)
    sync.registered("work", gs.coduck_config(product=ONE, repo=WORK))
    kept = report(sync, tmp_path, name="work")
    assert (sync.run(tmp_path, "gh", "sync", "retire", NAME).status, sync.run(tmp_path, "project", "unset", PROJECT, "twin").status) == (0, 0)

    found = report(sync, tmp_path, name="work")

    assert (kept["dropped"], kept["created"]["local"], tp.pair_of(KEY) is None) == ([], [], True)
    assert ([(one["local"], one["github"]) for one in found["dropped"]], [one["github"] for one in found["created"]["local"]]) == ([(KEY, PARENT)], [PARENT])
    made = found["created"]["local"][0]["local"]
    assert (sf.file_at(store, f"issues/{made}.md"), found["status"]) == (issue(TITLE, "inbox", text=BRIEF, twin=PARENT), 0)


def issue_files(store: Path) -> list[str]:
    """The names of the local issues of the state repository."""
    return sorted(name.removeprefix("issues/").removesuffix(".md") for name in sf.files_at(store) if name.startswith("issues/"))


def test_an_issue_that_the_twin_of_a_project_names_stays_taken_after_retire_until_the_field_is_emptied(sync, isolated, tmp_path):
    """Rules 876 and 879: retire leaves the twin field of the project, and that field is what takes its issue for
    every other sync config of the state repository. So once the project sync is retired, and no sync config
    pairs the project any more, a product sync of the repository of the parent issue still counts that issue in
    no sync set and gives it no local issue, as before the retire, when it gave the other issue of the repository
    one; and it leaves the pair of the project in the pairs cache. Only when the field is emptied with coduck
    project unset is the issue free: the next sync run drops the pair and gives the issue a local issue."""
    hub(sync)
    other = sync.github.issue(WORK, "An issue of the repository", status="Todo")
    store = synced(sync, isolated, tmp_path)
    sync.registered("work", gs.coduck_config(product=ONE, repo=WORK))
    beside = report(sync, tmp_path, name="work")
    retired = sync.run(tmp_path, "gh", "sync", "retire", NAME)

    taken = report(sync, tmp_path, name="work")
    plan = planned(sync, tmp_path, name="work")
    still = (project_file(store), issue_files(store), tp.pair_of(KEY))
    unset = sync.run(tmp_path, "project", "unset", PROJECT, "twin")
    freed = report(sync, tmp_path, name="work")

    assert (retired.status, unset.status, [(row["name"], row["retired"] is not None) for row in syncdb.Db().configs()]) == (0, 0, [(NAME, True), ("work", False)])
    assert [(one["local"], one["github"]) for one in beside["created"]["local"]] == [("1-an-issue-of-the-repository", other)]
    assert (taken["created"], taken["dropped"], taken["open_items"], taken["status"]) == ({"local": [], "github": []}, [], [], 0)
    assert ([one["github"] for one in plan["sets"]["gh"]], plan["sets"]["missing_local"], plan["steps"]) == ([other], [], [])
    assert (still[0], still[1], still[2] is not None and still[2].twin) == (board(), ["1-an-issue-of-the-repository"], PARENT)
    assert ([(one["local"], one["github"]) for one in freed["dropped"]], [(one["local"], one["github"]) for one in freed["created"]["local"]], freed["status"]) == ([(KEY, PARENT)], [("2-the-split-view", PARENT)], 0)
    assert (sf.file_at(store, "issues/2-the-split-view.md"), tp.pair_of(KEY)) == (issue(TITLE, "inbox", text=BRIEF, twin=PARENT), None)


def test_a_twin_written_by_hand_takes_its_issue_from_a_product_sync_with_no_sync_config_that_pairs_the_project(sync, isolated, tmp_path):
    """Rule 879: the twin field of a project is a twin field of the store, whoever wrote it. A field that a person
    writes with coduck project set, while no sync config pairs the project with anything, takes the issue that it
    names from a product sync of the repository of that issue: the issue is in no sync set and gets no local
    issue, while every other issue of the repository gets one. Once the field is emptied, the issue is free and
    gets its local issue."""
    hub(sync)
    other = sync.github.issue(WORK, "An issue of the repository", status="Todo")
    store = seeded(isolated, {}, (), project=board(twin=None))
    sync.registered("work", gs.coduck_config(product=ONE, repo=WORK))
    written_by_hand = sync.run(tmp_path, "project", "set", PROJECT, "twin", PARENT)

    taken = report(sync, tmp_path, name="work")
    plan = planned(sync, tmp_path, name="work")
    still = (project_file(store), issue_files(store), [row["name"] for row in syncdb.Db().configs()])
    unset = sync.run(tmp_path, "project", "unset", PROJECT, "twin")
    freed = report(sync, tmp_path, name="work")

    assert (written_by_hand.status, unset.status) == (0, 0)
    assert ([(one["local"], one["github"]) for one in taken["created"]["local"]], taken["dropped"], taken["open_items"], taken["status"]) == ([("1-an-issue-of-the-repository", other)], [], [], 0)
    assert ([one["github"] for one in plan["sets"]["gh"]], plan["sets"]["missing_local"], plan["steps"]) == ([other], [], [])
    assert still == (board(), ["1-an-issue-of-the-repository"], ["work"])
    assert ([(one["local"], one["github"]) for one in freed["created"]["local"]], freed["dropped"], freed["status"]) == ([("2-the-split-view", PARENT)], [], 0)
    assert (sf.file_at(store, "issues/2-the-split-view.md"), project_file(store)) == (issue(TITLE, "inbox", text=BRIEF, twin=PARENT), board(twin=None))


def test_a_failure_of_the_pair_of_the_project_is_left_to_the_sync_config_that_pairs_it(sync, isolated, tmp_path):
    """Rules 879 and 760: the failures of a state repository are those of every sync config of it, and a failure of
    the pair of a project is of the sync config that pairs the project alone. A sync run of another sync config of
    the state repository, which holds no such pair, leaves it where it is, so the write that GitHub refused is not
    sent again while neither side changed; and it leaves what the user asked to try again for that pair to the
    sync config that pairs it, whose next sync run sends the write."""
    store = synced(sync, isolated, tmp_path)
    sync.registered("notes", gs.coduck_config(product=ONE, repo=NOTES))
    edited(store, {BOARD_FILE: board(title="Split view")})
    sync.github.refuse({"op": "update", "address": PARENT}, 422, "Validation Failed")
    report(sync, tmp_path, status=(3,))

    def kept() -> list[tuple]:
        return [(one["local"], one["attribute"]) for one in syncdb.Db().failures("coduck:default")]

    before = len(sync.github.requests())
    report(sync, tmp_path, name="notes")
    after_other = kept()
    again = report(sync, tmp_path, status=(3,))
    quiet = sent(sync, before, "update")
    retried = sync.run(tmp_path, "gh", "sync", "retry", f"project:{PROJECT}")
    other = report(sync, tmp_path, name="notes")
    waiting = [(one["local"], one["attribute"], one["kind"]) for one in syncdb.Db().waiting("coduck:default")]
    mended = report(sync, tmp_path)

    assert (after_other, quiet, [(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]]) == ([(KEY, "title")], [], [("failure", KEY, "title")])
    assert (retried.status, waiting, [entry for entry in syncdb.Db().log("notes") if entry["step"] == "retry"], other["status"]) == (0, [(KEY, "title", "retry")], [], 0)
    assert (written(mended), sync.github.state_of(PARENT)["title"], mended["status"], kept()) == (([("title", TITLE, "Split view")], []), "Split view", 0, [])


def test_a_bare_id_names_an_issue_and_a_project_without_a_pair_is_refused(sync, isolated, tmp_path):
    """Rule 879: diff, take and retry take project: and a project where they take an issue, and a bare id still
    names an issue. A project that is no project of the state repository, and one that the sync holds no pair of,
    are refused in words that say so."""
    store = synced(sync, isolated, tmp_path)
    edited(store, {"projects/2-other.md": sf.project("Other", product=ONE)})

    bare = sync.run(tmp_path, "gh", "sync", "diff", "1")
    nowhere = sync.run(tmp_path, "gh", "sync", "diff", "project:99")
    unpaired = sync.run(tmp_path, "gh", "sync", "diff", "project:2")
    equal = sync.run(tmp_path, "gh", "sync", "diff", f"project:{PROJECT}")

    assert (bare.status, "names no local issue of a sync config" in bare.err) == (1, True)
    assert sf.outcome(nowhere) == (1, "", "coduck: there is no project 99\n")
    assert sf.outcome(unpaired) == (1, "", "coduck: the GitHub sync holds no pair of project:2-other: a sync run of a project sync with a parent issue pairs its project with that issue\n")
    assert sf.outcome(equal) == (0, f"{KEY} and {PARENT}: no sync attribute differs\n", "")


def test_the_watch_carries_a_change_of_the_project_to_the_parent_issue(sync, isolated, tmp_path):
    """Rules 877 and 787: the watch of a project sync hears a change of the file of its project, and with a parent
    issue the title of the project is a sync attribute of the pair of the project: a title changed with coduck
    project set starts a sync run at once, which writes it to the parent issue, and the watch prints the line of
    that step with the key of the pair."""
    synced(sync, isolated, tmp_path)

    def ended(count: int) -> list[int]:
        deadline = time.monotonic() + tw.WAIT
        while True:
            found = tw.read(lambda db: [row["status"] for row in db.connection.execute("SELECT status FROM runs WHERE config = ? AND ended IS NOT NULL ORDER BY run", (NAME,))])
            if len(found) >= count or time.monotonic() > deadline:
                return found
            time.sleep(0.1)

    running = tw.Watching(sync, tmp_path, tmp_path / "watch.err", (NAME,), tw.NEVER)
    try:
        at_start = ended(2)
        changed = sync.run(tmp_path, "project", "set", PROJECT, "title", "Split", "view")
        after = ended(3)
        line = running.line()
    finally:
        running.stop()

    assert (at_start, changed.status, after) == ([0, 0], 0, [0, 0, 0])
    assert line is not None and line.partition("  step ")[2].partition("  ")[2] == f'write-github  done  {KEY}  {PARENT}  title: "{TITLE}" to "Split view"'
    assert (sync.github.state_of(PARENT)["title"], tw.lock_is_free()) == ("Split view", True)


# ==== setup with a parent issue

LOGIN = gh.LOGIN
MADE = "2-the-split-view"


def parent_hub(sync: gs.Sync, isolated) -> Path:
    """A state repository with the project of the tests, which holds one issue, and on GitHub the parent issue with
    two sub-issues, one of them in another repository; answers the state repository."""
    store = seeded(isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), project=board("1-fold-accents", twin=None))
    hub(sync)
    child(sync, "From work")
    child(sync, "From notes", repo=NOTES)
    return store


def test_setup_takes_a_parent_issue_into_a_project_that_exists(sync, setup_of, isolated, tmp_path):
    """Rule 880: where setup asks what to sync with on GitHub, it also takes a parent issue, as OWNER/NAME#N, which a
    line above the question says. It shows the issue with its sub-issues by repository, goes the way of a project
    sync with a project of CoDuck, offers no folder of files, and takes the repository of the parent issue as the
    one for a new twin, which the sync config then leaves out. After the yes the sync config is registered, and
    nothing is written to either side."""
    store = parent_hub(sync, isolated)
    before = (sf.main(store), sync.github.holds())
    setup = setup_of()

    said = setup.answers(
        ("Where do you start?", "1"),
        (f"Which repository or GitHub Project? gh runs as {LOGIN}.", PARENT),
        ("Which project?", "1"),
        ("In which repository is a twin made for an issue that starts here?", ""),
        ("Which issues?", ""),
        ("What is synced?", ""),
        ("More settings? [no]", ""),
        ("Name of the sync config? [the-split-view]", NAME),
        (f"In which file is it kept? [{NAME}.toml]", ""),
    )
    last = su.last_question(setup)
    setup.type("yes")
    ran = setup.closed()

    assert said[1].splitlines()[0] == "  A parent issue is taken too, as OWNER/NAME#N or as the address of its page: its sub-issues are then synced with the board of a project in CoDuck."
    assert f'  Parent issue "{TITLE}", open: 2 sub-issues, in {NOTES} (1) and {WORK} (1).' in said[2].splitlines()
    assert "A folder of Markdown files" not in said[2]
    assert su.options(said[3]) == [f"{WORK} the repository of the parent issue, which holds 1 sub-issue default", f"{NOTES} holds 1 sub-issue", "another repository"]
    assert (ran.status, ran.err, su.question(last)) == (0, "", "Register it? [yes]")
    assert (tmp_path / f"{NAME}.toml").read_text() == parent_config()
    assert f"registered sync config {NAME}: project {PROJECT} in default with {PARENT}\n" in ran.out
    assert (sorted(su.registered()), sf.main(store), sync.github.holds()) == ([NAME], *before)


def test_setup_sends_each_check_of_a_project_sync_with_a_parent_issue_once(sync, setup_of, isolated, tmp_path):
    """Rule 893: for a project sync with a parent issue the questions read the login, the parent issue, the issue
    statuses of its repository, that repository, the list of the sub-issues and the issue statuses of the other
    repository that this list brings. The checks of new, which ask for the first four again, send nothing, and
    the plan of a first sync run, whose look reads the parent issue by its number and the list, sends the list
    alone, which is read anew as every list: up to the last question no request of a check comes twice. After the
    yes the checks send each of theirs once more."""
    parent_hub(sync, isolated)
    script = (
        ("Where do you start?", "1"),
        (f"Which repository or GitHub Project? gh runs as {LOGIN}.", PARENT),
        ("Which project?", "1"),
        ("In which repository is a twin made for an issue that starts here?", ""),
        ("Which issues?", ""),
        ("What is synced?", ""),
        ("More settings? [no]", ""),
        ("Name of the sync config? [the-split-view]", NAME),
        (f"In which file is it kept? [{NAME}.toml]", ""),
    )

    before, after = su.asked_of_github(sync, setup_of(), script)

    assert [(one.op, one.address) for one in before] == [("user", None), ("issue", PARENT), ("statuses", None), ("repository", None), (tp.LIST, PARENT), ("statuses", None), (tp.LIST, PARENT)]
    assert [one.body["variables"]["name"] for one in before if one.op == "statuses" and isinstance(one.body, dict)] == ["work", "notes"]
    assert [(one.op, one.address) for one in after] == [("user", None), ("issue", PARENT), ("statuses", None), ("repository", None)]
    assert (su.sent_twice(before), su.sent_twice(after), sorted(su.registered())) == ([tp.LIST], [], [NAME])


def test_setup_makes_a_project_with_the_title_and_the_text_of_the_parent_issue(sync, setup_of, isolated, tmp_path):
    """Rule 880: a new project that setup makes for a parent issue takes the title of that issue and its text as
    the brief, so setup asks for its product alone; it is made after the last yes and before the sync config is
    registered. The address of the page of the issue names it as well. A first sync run then has nothing to
    settle: it writes the twin of the project, finds the pair, and creates the local issues of the sub-issues."""
    store = parent_hub(sync, isolated)
    setup = setup_of()

    said = setup.answers(
        ("Where do you start?", "1"),
        (f"Which repository or GitHub Project? gh runs as {LOGIN}.", f"https://github.com/{WORK}/issues/1"),
        ("Which project?", "2"),
        ("Which product is the new project about?", "1"),
        ("In which repository is a twin made for an issue that starts here?", NOTES),
        ("Which issues?", ""),
        ("What is synced?", ""),
        ("More settings? [no]", ""),
        ("Name of the sync config? [the-split-view]", NAME),
        (f"In which file is it kept? [{NAME}.toml]", ""),
    )
    last = su.last_question(setup)
    at_the_question = sf.files_at(store)
    setup.type("yes")
    ran = setup.closed()
    found = report(sync, tmp_path)

    key = f"project:{MADE}"
    assert f'  The new project takes the title and the text of the parent issue: "{TITLE}".' in said[3].splitlines()
    assert f"The project {MADE} is made after your yes, with the title and the text of the parent issue and an empty board: a first sync run would create no issue on GitHub, and a local issue for each sub-issue of the parent issue that the filters pass.\n" in last
    assert (ran.status, ran.err, f"projects/{MADE}.md" in at_the_question) == (0, "", False)
    assert (tmp_path / f"{NAME}.toml").read_text() == parent_config(create_in=NOTES).replace(PROJECT, MADE)
    assert [line for line in ran.out.splitlines() if "project" in line and MADE in line][-3:-1] == [f"created project {MADE}, open", f"project {MADE} has the text of the parent issue"]
    assert (found["conflicts"], found["open_items"], found["edits"], found["status"]) == ([], [], [{"local": key, "github": PARENT}], 0)
    assert sf.file_at(store, f"projects/{MADE}.md") == sf.project(TITLE, product=ONE, twin=PARENT, issues=["2-from-notes", "3-from-work"], text=BRIEF)


@pytest.mark.parametrize("text", [BRIEF, ""], ids=["with a text", "with no text"])
def test_setup_closes_the_project_it_makes_for_a_closed_parent_issue(sync, setup_of, isolated, tmp_path, text):
    """Rule 880: a project that setup makes for a parent issue that is closed is closed too, by the maker of
    project set, so that the first sync run has nothing to settle: no conflict of the state waits. The line after
    the yes says each thing that was written, and no other: the text of the parent issue where it has one, and
    that the project is closed."""
    store = parent_hub(sync, isolated)
    sync.github.edit(PARENT, state="closed", body=text)
    setup = setup_of()

    said = setup.answers(
        ("Where do you start?", "1"),
        (f"Which repository or GitHub Project? gh runs as {LOGIN}.", PARENT),
        ("Which project?", "2"),
        ("Which product is the new project about?", "1"),
        ("In which repository is a twin made for an issue that starts here?", ""),
        ("Which issues?", ""),
        ("What is synced?", ""),
        ("More settings? [no]", ""),
        ("Name of the sync config? [the-split-view]", NAME),
        (f"In which file is it kept? [{NAME}.toml]", ""),
    )
    su.last_question(setup)
    setup.type("yes")
    ran = setup.closed()
    found = report(sync, tmp_path)

    line = f"project {MADE} has the text of the parent issue and is closed, as that issue is" if text else f"project {MADE} is closed, as the parent issue is"
    assert f'  Parent issue "{TITLE}", closed: 2 sub-issues, in {NOTES} (1) and {WORK} (1).' in said[2].splitlines()
    assert (ran.status, ran.err, [one for one in ran.out.splitlines() if one.startswith(f"project {MADE} ")]) == (0, "", [line])
    assert (found["conflicts"], found["open_items"], found["pushed"], [one["attribute"] for one in found["pulled"]], found["status"]) == ([], [], [], ["twin"], 0)
    assert sf.file_at(store, f"projects/{MADE}.md") == sf.project(TITLE, product=ONE, state="closed", twin=PARENT, issues=["2-from-notes", "3-from-work"], text=text or None)


def test_setup_takes_a_parent_issue_from_this_machine_and_offers_it_no_folder_of_files(sync, setup_of, isolated, tmp_path):
    """Rule 880: a user who starts from this machine with a project of CoDuck is asked for a GitHub Project and may
    type a parent issue; a new project that was given a title before then takes the title of the parent issue. One
    who starts with a folder of files is told that a parent issue needs a project of CoDuck, and asked again. A
    parent issue that gh cannot read is refused in the words of new, and the question is asked again."""
    parent_hub(sync, isolated)
    folder = tmp_path / "files"
    folder.mkdir()
    of_files = setup_of()
    told = of_files.answers(("Where do you start?", "2"), ("Where are the local issues?", "3"), ("Which files?", str(folder)), ("Which repository or GitHub Project on GitHub?", PARENT), ("Which repository or GitHub Project on GitHub?", ""))
    of_files.stopped()
    setup = setup_of()

    said = setup.answers(
        ("Where do you start?", "2"),
        ("Where are the local issues?", "2"),
        ("Which project?", "2"),
        ("Title of the new project?", "A title of my own"),
        ("Which product is the new project about?", "1"),
        ("Which GitHub Project?", f"{WORK}#99"),
        ("Which GitHub Project?", PARENT),
        ("In which repository is a twin made for an issue that starts here?", ""),
        ("Which issues?", ""),
        ("What is synced?", ""),
        ("More settings? [no]", ""),
        ("Name of the sync config? [the-split-view]", NAME),
        (f"In which file is it kept? [{NAME}.toml]", ""),
    )
    ran = setup.refused_all()

    assert told[4].splitlines()[0] == "  A parent issue needs a project of CoDuck, whose title, brief and state are synced with it, and these issues are files. Type a repository as OWNER/NAME, or a GitHub Project as orgs/NAME/projects/NUMBER or users/NAME/projects/NUMBER."
    assert "A parent issue is taken too" not in told[3]
    assert said[6].splitlines()[0] == f"  gh cannot read the parent issue {WORK}#99: GitHub answered 404, Not Found"
    assert f"  The new project takes the title and the text of the parent issue: it is made as {MADE}." in said[7].splitlines()
    assert su.config_in(ran.out) == parent_config().replace(PROJECT, MADE)
    assert sorted(su.registered()) == []


def test_a_text_of_the_parent_issue_that_opens_with_a_heading_goes_below_the_title_of_the_project(sync, isolated, tmp_path):
    """Rules 877 and 711: the text of the parent issue is the brief of the project as it is, also where it opens
    with a heading of level one of its own: it is written below the title of the project, as the text of a twin is
    written below the title of its issue, and reads back as the same text, so the next sync run writes nothing."""
    store = synced(sync, isolated, tmp_path)
    headed = "# Goals\n\nShip it."
    sync.github.edit(PARENT, body=headed)

    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    assert written(found) == ([], [("text", digest(BRIEF), digest(headed))])
    line = "-" * 3
    assert project_file(store) == f"{line}\nproduct: {ONE}\nstate: open\ntwin: {PARENT}\n{line}\n# {TITLE}\n\n{headed}\n"
    assert (written(again), again["status"], base_of("text")) == (([], []), 0, Base(headed, headed))


def test_the_plan_of_a_world_made_by_hand_merges_the_pair_of_the_project_by_no_mapping():
    """Rules 877 and 878, in a World made by hand: the pair of the project of a project sync with a parent issue is
    among the pairs a plan merges whatever its filters pass, in no sync set, and merged in its title, its text and
    its state by no attribute value mapping: open and closed are compared as they are written. It gets no step of
    the project and none of the comments, and the plan of another sync config leaves the key alone."""
    board_name, parent = "12-the-split-view", f"{pc.REPO}#7"
    key = f"project:{board_name}"
    config = pc.config("coduck", root="project", project=board_name, create_product=pc.PRODUCT, repo=None, parent=parent, fields=pc.FIELDS | {"projects", "comments"}, github=pc.syncconfig.Filter(author=("nobody",)))
    project = pc.syncplan.Local(key, parent, {"title": "The split view", "text": "The brief.", "state": "closed"}, None, pc.CHANGED, None, frozenset(), False)
    issue_on_github = pc.syncplan.Remote(parent, {"title": "The split view, renamed", "text": "The brief.", "state": "open"}, "node of the parent", "octocat", pc.UPDATED, frozenset())
    held = pc.syncplan.Cached(key, parent, {attribute: Base(value, value) for attribute, value in (("title", "The split view"), ("text", "The brief."), ("state", "open"))}, None)

    plan = pc.syncplan.plan(pc.world(config, [project], [issue_on_github], [held], maps={pc.REPO: {"state": pc.STATES}}))
    other = pc.syncplan.plan(pc.world(pc.coduck_config(repo="acme/elsewhere"), [project], [issue_on_github], [held]))

    assert (dict(plan.sets.paired), sorted(plan.sets.gh), sorted(plan.sets.local)) == ({key: parent}, [], [])
    assert pc.shown(plan.steps) == [pc.step("write-github", key, parent, "state", "open", "closed"), pc.step("write-local", key, parent, "title", "The split view", "The split view, renamed")]
    assert (dict(other.sets.paired), other.steps) == ({}, ())
    assert [pc.syncplan.project_key(board_name), pc.syncplan.is_project(key), pc.syncplan.is_project("12-the-split-view"), pc.syncplan.is_project(None)] == [key, True, False, False]
