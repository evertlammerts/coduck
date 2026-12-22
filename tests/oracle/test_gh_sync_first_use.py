"""Rules 840 to 846: what a first use of the GitHub sync showed, with the GitHub that a person has.

Rule 840: in CoDuck the reviewer's name stands for one login, so a local assignee written as that login, in any
case, is the reviewer: it reaches the twin as that login, and where GitHub holds the login, a local issue that
names the login or the reviewer's name holds it already. Rule 841: GitHub answers whether a login can be assigned
exactly in case and assigns a login written in any case, so a login that it says no to is looked up in the list
of the logins that can be assigned, and sent as the list spells it. Rule 842: an interrupt at the question of a
sync run ends it with 130 and one line. Rule 843: where gh lacks the scope for GitHub Projects, setup says so in
the sentence of new and gives its prompt again. Rule 844: the summary of setup shows what a first user needs to
say yes. Rule 845: the page on the sync shows a whole sync config with each of the three filters. Rule 846: the
pages say where the milestone of an issue is written by hand.

GitHub is the stand-in of tests/ghapi.py behind the stand-in for gh of tests/ghfixtures.py, and no test reaches
GitHub."""

from __future__ import annotations

import json
import os
import pty
import select
import signal
import sqlite3
import subprocess
import time
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import test_gh_sync_setup as su

import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
import syncconfigcases as sc
from coduck import syncconfig, syncdb, tasks
from coduck.syncvalues import Base
from conftest import REVIEWER, environment

PRODUCT, REPO, LOGIN = gs.PRODUCT, gs.REPO, gh.LOGIN
NAME = "work"
# The writes that carry an assignee, as the stand-in notes each.
CARRY = ("create", "update", "add-assignees", "remove-assignees")
STAYS = "stays-local"


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def issue(title: str, state: str = "todo", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, text=text, **fields)


def started(sync: gs.Sync, isolated, files: dict[str, str], text: str | None = None) -> Path:
    """A state repository with the issues given, and the smallest sync config of its product and the repository of
    the tests, or the one given, registered; answers the state repository. The test makes the repository first."""
    store = gs.seeded(isolated, files)
    sync.registered(NAME, gs.coduck_config() if text is None else text)
    return store


def report(sync: gs.Sync, cwd: Path, status: int = 0) -> dict:
    """One sync run that writes without asking, which must end with the status; answers its report."""
    ran = sync.run(cwd, "gh", "sync", "run", "-j", "-y", NAME)
    assert ran.status == status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def assigned(sync: gs.Sync, cwd: Path, issue: str, *names: str) -> None:
    """Adds assignees to a local issue with the command, as a person does."""
    ran = sync.run(cwd, "issue", "add", issue, "assignees", *names)
    assert (ran.status, ran.err) == (0, ""), (ran.status, ran.err)


def held(store: Path, name: str) -> list[str]:
    """The assignees of a local issue of the state repository, sorted."""
    people = tasks.parse_header(sf.file_at(store, f"issues/{name}.md")).get("assignees")
    return sorted([] if people is None or people.items is None else people.items)


def on_github(sync: gs.Sync, address: str) -> list[str]:
    return sync.github.state_of(address)["assignees"]


def sent(sync: gs.Sync, *ops: str, since: int = 0) -> list[tuple[str, Any]]:
    """The requests that came to the stand-in after the first `since` and that it took for one of the kinds given,
    each as that kind and its body, or for a request without one the last part of its path."""
    return [(one.op, one.path.rpartition("/")[2] if one.body is None else one.body) for one in sync.github.requests()[since:] if one.op in ops]


def bases() -> dict[str, Base]:
    """The sync base of the assignees of each pair of the state repository of the test, by its local issue."""
    return {pair.local: pair.base["assignees"] for pair in syncdb.Db().pairs("coduck:default")}


def staying() -> list[tuple[str, object]]:
    """The entries of the sync log that name a local value which GitHub cannot take: the local issue and the values."""
    return [(entry["local"], entry["before"]) for entry in syncdb.Db().log(NAME) if entry["step"] == STAYS]


def people(*names: str) -> frozenset[str]:
    return frozenset(names)


# Rule 840: the login that the reviewer's name stands for, written locally, is the reviewer.


def test_a_local_assignee_written_as_the_login_of_the_reviewer_reaches_the_twin(sync, isolated, tmp_path):
    """Rule 840: the reviewer's name stands for the login gh runs as. A local issue that is assigned to that login
    as its text, as coduck issue add ISSUE assignees LOGIN writes it, gets a twin assigned to the login, in any case
    of its letters, and one that names the reviewer's name beside the login gets a twin assigned to it once. The
    sync base holds the login on both sides, the local issues keep what they were given, nothing stays local, and a
    second sync run writes nothing."""
    sync.github.repo(REPO)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date"), "3-crash-on-paste": issue("Crash on paste")})
    assigned(sync, tmp_path, "1", LOGIN)
    assigned(sync, tmp_path, "2", LOGIN.upper())
    assigned(sync, tmp_path, "3", REVIEWER, LOGIN)
    twins = [f"{REPO}#{number}" for number in (1, 2, 3)]

    report(sync, tmp_path)
    created = [(body["title"], body["assignees"]) for _, body in sent(sync, "create")]
    mark = len(sync.github.requests())
    again = report(sync, tmp_path)

    assert created == [("Fold accents", [LOGIN]), ("Sort by date", [LOGIN]), ("Crash on paste", [LOGIN])]
    assert [on_github(sync, twin) for twin in twins] == [[LOGIN]] * 3
    assert bases() == {
        "1-fold-accents": Base(people(LOGIN), people(LOGIN)),
        "2-sort-by-date": Base(people(LOGIN.upper()), people(LOGIN)),
        "3-crash-on-paste": Base(people(REVIEWER, LOGIN), people(LOGIN)),
    }
    assert [held(store, name) for name in ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste")] == [[LOGIN], [LOGIN.upper()], sorted([REVIEWER, LOGIN])]
    assert (again["pushed"], again["pulled"], again["status"], sent(sync, *CARRY, since=mark), staying()) == ([], [], 0, [], [])


def test_the_login_assigned_on_github_adds_nobody_to_a_local_issue_that_holds_it(sync, isolated, tmp_path):
    """Rule 840: where GitHub assigns the login to a twin whose local issue names that login, or the reviewer's
    name, the local issue holds it already: nothing is added locally, nobody is named twice, and nothing is sent.
    A local issue that names neither gets the reviewer's name. Taken away on GitHub, the login is taken away
    locally as the text it was written as."""
    sync.github.repo(REPO)
    twins = [sync.github.issue(REPO, title, status="Todo") for title in ("Fold accents", "Sort by date", "Crash on paste")]
    names = ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste")
    store = started(sync, isolated, {name: issue(title, twin=twin) for name, title, twin in zip(names, ("Fold accents", "Sort by date", "Crash on paste"), twins, strict=True)})
    report(sync, tmp_path)
    assigned(sync, tmp_path, "1", LOGIN)
    assigned(sync, tmp_path, "2", REVIEWER)
    for twin in twins:
        sync.github.edit(twin, assignees=[LOGIN])
    mark = len(sync.github.requests())

    found = report(sync, tmp_path)
    arrived = [held(store, name) for name in names]
    sync.github.edit(twins[0], assignees=[])
    taken = report(sync, tmp_path)

    assert arrived == [[LOGIN], [REVIEWER], [REVIEWER]]
    assert (found["pushed"], found["pulled"]) == ([], [{"local": "3-crash-on-paste", "github": twins[2], "attribute": "assignees", "from": [], "to": [REVIEWER]}])
    assert taken["pulled"] == [{"local": "1-fold-accents", "github": twins[0], "attribute": "assignees", "from": [LOGIN], "to": []}]
    assert (held(store, "1-fold-accents"), [on_github(sync, twin) for twin in twins]) == ([], [[], [LOGIN], [LOGIN]])
    assert (sent(sync, *CARRY, since=mark), staying()) == ([], [])


def test_a_sync_base_that_kept_the_login_as_a_name_with_no_counterpart_gives_it_up(sync, isolated, tmp_path):
    """Rule 840: a version that knew no local assignee written as the login left the login in the local half of
    the sync base alone, as a name with no counterpart, and wrote it nowhere. The next sync run reads it as a name
    the local issue gained since, and assigns the login to the twin."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Fold accents", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=[LOGIN], twin=twin)})
    sync.github.edit(twin, assignees=[LOGIN])
    report(sync, tmp_path)
    sync.github.edit(twin, assignees=[])
    db = syncdb.Db()
    pair = db.pairs("coduck:default")[0]
    db.keep_pair("coduck:default", replace(pair, base={**pair.base, "assignees": Base(people(LOGIN), people())}))
    mark = len(sync.github.requests())

    found = report(sync, tmp_path)

    assert found["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "assignees", "from": [], "to": [LOGIN]}]
    assert (sent(sync, *CARRY, since=mark), on_github(sync, twin), held(store, "1-fold-accents")) == ([("add-assignees", {"assignees": [LOGIN]})], [LOGIN], [LOGIN])
    assert bases() == {"1-fold-accents": Base(people(LOGIN), people(LOGIN))}


# Rule 841: GitHub answers whether a login can be assigned exactly in case, and its write takes any case.


def edited(store: Path, name: str, text: str) -> None:
    """Changes the file of a local issue as a person does, by a commit on main of the state repository."""
    sf.hand_commit(store, {f"issues/{name}.md": text}, when=None)


def test_a_login_written_in_another_case_is_assigned_in_the_spelling_github_holds(sync, isolated, tmp_path):
    """Rule 841: GitHub answers the question whether a login can be assigned exactly in case, 404 for a login
    written in another case than its account, while its write takes any case. So where the question answers 404,
    the sync run reads the list of the logins that can be assigned in the repository, once and only then, and a
    login that the list holds in another case is sent in the spelling of the list, in a create and in an add
    alike, and does not stay local. The local issue keeps its own spelling, the sync base holds each side as it is
    spelled, a login the list holds in no case stays local, and the next sync run writes nothing. A sync run in
    which every login answers 204 reads no list."""
    sync.github.repo(REPO, assignable=(LOGIN, "Mallard"))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=["Mallard"]), "2-sort-by-date": issue("Sort by date")})
    first, second, third = (f"{REPO}#{number}" for number in (1, 2, 3))
    mark = len(sync.github.requests())

    report(sync, tmp_path)
    exact = sent(sync, "assignable", "assignees", since=mark)
    edited(store, "2-sort-by-date", issue("Sort by date", assignees=["MALLARD", "bob"], twin=second))
    edited(store, "3-crash-on-paste", issue("Crash on paste", assignees=["mallard"]))
    mark = len(sync.github.requests())
    found = report(sync, tmp_path)
    asked = sorted(sent(sync, "assignable", "assignees", since=mark))
    carried = sent(sync, "create", "add-assignees", since=mark)
    mark = len(sync.github.requests())
    again = report(sync, tmp_path)

    assert exact == [("assignable", "Mallard")]
    assert asked == [("assignable", "MALLARD"), ("assignable", "Mallard"), ("assignable", "bob"), ("assignable", "mallard"), ("assignees", "assignees")]
    assert carried == [("create", {"title": "Crash on paste", "body": "", "labels": [], "assignees": ["Mallard"]}), ("add-assignees", {"assignees": ["Mallard"]})]
    assert [on_github(sync, twin) for twin in (first, second, third)] == [["Mallard"]] * 3
    assert [held(store, name) for name in ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste")] == [["Mallard"], ["MALLARD", "bob"], ["mallard"]]
    assert [one for one in found["pushed"] if one["attribute"] == "assignees"] == [{"local": "2-sort-by-date", "github": second, "attribute": "assignees", "from": [], "to": ["Mallard"]}]
    assert bases() == {"1-fold-accents": Base(people("Mallard"), people("Mallard")), "2-sort-by-date": Base(people("MALLARD", "bob"), people("Mallard")), "3-crash-on-paste": Base(people("mallard"), people("Mallard"))}
    assert staying() == [("2-sort-by-date", ["bob"])]
    assert (again["pushed"], again["pulled"], again["status"], sent(sync, *CARRY, since=mark), len(sent(sync, "assignees", since=mark))) == ([], [], 0, [], 1)


def test_a_login_that_is_sent_in_the_spelling_of_github_arrives_as_github_spells_it(sync, isolated, tmp_path):
    """Rule 841: a sync run that sends a local name in the spelling GitHub holds reads that login as it did. Where
    GitHub assigns it to a twin whose local issue holds it in no case, it arrives as GitHub spells it, whatever
    case the other local issues of the sync run write it in. Those keep their own spelling, and the next sync run
    writes nothing."""
    sync.github.repo(REPO, assignable=(LOGIN, "Mallard"))
    names = ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste")
    store = started(sync, isolated, {names[0]: issue("Fold accents", assignees=["MALLARD"]), names[1]: issue("Sort by date"), names[2]: issue("Crash on paste", assignees=["mallard"])})
    second = f"{REPO}#2"
    report(sync, tmp_path)
    sync.github.edit(second, assignees=["Mallard"])
    mark = len(sync.github.requests())

    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    assert found["pulled"] == [{"local": names[1], "github": second, "attribute": "assignees", "from": [], "to": ["Mallard"]}]
    assert [held(store, name) for name in names] == [["MALLARD"], ["Mallard"], ["mallard"]]
    assert bases() == {names[0]: Base(people("MALLARD"), people("Mallard")), names[1]: Base(people("Mallard"), people("Mallard")), names[2]: Base(people("mallard"), people("Mallard"))}
    assert (found["pushed"], again["pushed"], again["pulled"], again["status"], sent(sync, *CARRY, since=mark), staying()) == ([], [], [], 0, [], [])


def test_the_login_of_the_reviewer_named_in_another_case_is_sent_as_github_spells_it(sync, isolated, tmp_path):
    """Rule 841: where username names the login of the reviewer in another case than its account, the reviewer's
    name and that login written locally are sent in the spelling GitHub holds, and the login on GitHub still
    arrives as the reviewer's name."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow", assignees=(LOGIN,))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=[REVIEWER]), "2-sort-by-date": issue("Sort by date", assignees=[LOGIN.upper()])}, gs.coduck_config(more=f'username = "{LOGIN.upper()}"\n'))
    mark = len(sync.github.requests())

    report(sync, tmp_path)

    assert [body["assignees"] for _, body in sent(sync, "create")] == [[LOGIN], [LOGIN]]
    assert ([on_github(sync, f"{REPO}#{number}") for number in (2, 3)], held(store, "3-search-is-slow"), staying()) == ([[LOGIN], [LOGIN]], [REVIEWER], [])
    assert (sorted(sent(sync, "assignable", "assignees", since=mark)), arriving) == ([("assignable", LOGIN.upper()), ("assignees", "assignees")], f"{REPO}#1")


# Rule 842: an interrupt at the question of a sync run.

QUESTION = "Write this? [y/N] "
INTERRUPTED = "coduck: coduck gh sync run was interrupted at its question, so nothing of its plan was written\n"


def database() -> bytes:
    """The bytes of the database of the GitHub sync, once what its write ahead log holds is in the file itself."""
    path = syncdb.home() / "sync.db"
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    connection.close()
    return path.read_bytes()


def interrupted(sync: gs.Sync, cwd: Path, *args: object) -> tuple[int, str, str]:
    """A sync run whose standard input is a terminal, interrupted once it asked its question, on standard output or
    with -j on standard error: its exit status and what it printed to each. A sync run that does not ask or does
    not end within a minute is killed."""
    terminal, slave = pty.openpty()
    proc = subprocess.Popen(gh.syncing("gh", "sync", "run", *args), cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    os.close(slave)
    pipe = proc.stderr if "-j" in args else proc.stdout
    assert pipe is not None
    shown = b""
    try:
        end = time.monotonic() + 60
        while not shown.decode().endswith(QUESTION):
            ready, _, _ = select.select([pipe], [], [], max(end - time.monotonic(), 0))
            read = os.read(pipe.fileno(), 65536) if ready else b""
            assert read, f"the sync run asked nothing: it printed {shown.decode()!r}"
            shown += read
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=60)
    finally:
        proc.kill()
        os.close(terminal)
    asked = shown.decode()
    return (proc.returncode, out.decode(), asked + err.decode()) if "-j" in args else (proc.returncode, asked + out.decode(), err.decode())


def test_an_interrupt_at_the_question_of_a_sync_run_ends_it_with_130_and_one_line(sync, isolated, tmp_path):
    """Rule 842: an interrupt while a sync run waits at its question, as Ctrl-C at a terminal, ends the command
    with 130, as an interrupt ends coduck gh sync watch, with a line end after the question and one line on
    standard error that says nothing of the plan was written: no traceback. With -j the question is on standard
    error, and standard output stays empty. Nothing was written to either side, and the database of the GitHub
    sync stays as it was byte for byte."""
    sync.github.repo(REPO)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    before = (database(), sync.github.holds(), sf.main(store))
    planned = sync.run(tmp_path, "gh", "sync", "plan", NAME)
    mark = len(sync.github.requests())

    plain = interrupted(sync, tmp_path, NAME)
    in_json = interrupted(sync, tmp_path, "-j", NAME)

    assert plain == (130, planned.out + QUESTION + "\n", INTERRUPTED)
    assert in_json == (130, "", planned.out + QUESTION + "\n" + INTERRUPTED)
    assert (database(), sync.github.holds(), sf.main(store)) == before
    assert [one.op for one in sync.github.requests()[mark:] if one.method != "GET" and one.op != "statuses"] == []


# A child Python whose standard output is interrupted as it writes the question, before any answer is awaited.
CUT_AT_THE_QUESTION = """class Cut:
    def __init__(self, to):
        self.to = to

    def write(self, text):
        if text.endswith({question!r}):
            self.to.write(text)
            self.to.flush()
            raise KeyboardInterrupt
        return self.to.write(text)

    def __getattr__(self, name):
        return getattr(self.to, name)


sys.stdout = Cut(sys.stdout)
"""


def test_an_interrupt_while_the_question_of_a_sync_run_is_written_ends_it_as_one_at_the_question(sync, isolated, tmp_path):
    """Rule 842: the interrupt can reach the command while it still writes its question, as on a slow machine. That
    is an interrupt at the question too: exit 130, the line end, the one line on standard error and no traceback,
    with nothing written to either side."""
    sync.github.repo(REPO)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    before = (database(), sync.github.holds(), sf.main(store))
    planned = sync.run(tmp_path, "gh", "sync", "plan", NAME)
    terminal, slave = pty.openpty()
    program = gh.SYNCING.format(settings=CUT_AT_THE_QUESTION.format(question=QUESTION))
    try:
        ran = subprocess.run([gh.syncing()[0], "-c", program, "gh", "sync", "run", NAME], cwd=tmp_path, env=environment({**sync.stand_in.env()}), stdin=slave, capture_output=True, text=True, timeout=60, check=False)
    finally:
        os.close(slave)
        os.close(terminal)

    assert (ran.returncode, ran.stdout, ran.stderr) == (130, planned.out + QUESTION + "\n", INTERRUPTED)
    assert (database(), sync.github.holds(), sf.main(store)) == before


# Rules 843 and 844: what coduck gh sync setup says where it reads a GitHub Project, and in its summary.

BOARD = "orgs/acme/projects/7"
NO_SCOPE = "not taken: {login}, the login of gh, lacks the scope project, which a project sync needs to read and write the GitHub Project {project}; gh auth refresh -s project gives it; Enter reads it again."


@pytest.mark.parametrize("scopes", ["repo", "repo, read:project"])
def test_setup_names_the_scope_that_gh_lacks_for_a_github_project_and_reads_it_again(sync, isolated, tmp_path, scopes):
    """Rule 843: where the answers of GitHub name the scopes of the login of gh and project is none of them, setup
    does not take a GitHub Project: it says so in the one sentence that coduck gh sync new refuses such a sync
    config with, which names gh auth refresh -s project, and gives the prompt again. It does not ask GitHub for the
    GitHub Project, so it prints nothing of what GitHub would answer. The return key reads the same address again,
    with the scopes that the login has then: once it has the scope, the GitHub Project is taken."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.project(BOARD, "Roadmap")
    sync.github.account(scopes=scopes)
    setup = su.Setup(sync, tmp_path)

    said = setup.answers(("What do you want to sync?", BOARD), ("", ""))
    again = setup.asked() or ""
    asked = [one.op for one in sync.github.requests() if one.op in ("project", "items")]
    sync.github.account()
    setup.type("")
    taken = setup.asked() or ""
    ended = setup.stopped(True)

    refused = " ".join(said[1].split())
    assert refused == " ".join(again.split()) == NO_SCOPE.format(login=LOGIN, project=BOARD)
    assert (asked, "GitHub answered" in setup.out, ended.status) == ([], False, 1)
    assert taken.startswith(f'  Reading {BOARD} as {LOGIN} ...\n  ok: {BOARD} "Roadmap", no issues yet\n')


def test_the_summary_of_setup_says_what_a_first_user_needs(sync, isolated, tmp_path):
    """Rule 844: the summary of setup shows what a person who has never seen the sync needs to say yes. The line of
    which issues says that the closed ones of a repository come along. Where a rule narrows the issues and the
    local filter names no state, the line counts the issues in CoDuck that pass the rule and, of them, those in
    todo or further, so that the rest are those in inbox or proposed that stay behind. The last line names the
    reviewer with the login that the name stands for on GitHub. And where a sync config has the name that the
    repository would give, the name gets a number."""
    files = {
        "1-fold-accents": issue("Fold accents", labels=["search"]),
        "2-sort-by-date": issue("Sort by date", "in progress", labels=["search"]),
        "3-crash-on-paste": issue("Crash on paste", "inbox", labels=["search"]),
        "4-dark-mode": issue("Dark mode", "proposed"),
    }
    gs.seeded(isolated, files)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow", labels=("search",))
    sync.github.issue(REPO, "Export to PDF")
    sync.github.issue(REPO, "Tabs in code", status="Done", state="closed")
    gs.kept(NAME, gs.coduck_config(), "default")
    setup = su.Setup(sync, tmp_path)

    first = su.at_the_summary(setup, [("What do you want to sync?", REPO), ("Where do its issues go in CoDuck?", "")])
    setup.type("3")
    said = setup.answers(su.PICKED, ("Which issues? Now: every issue.", "3"), ("Which label?", "search"), ("Where must an issue carry it?", ""), ("Another rule for which issues?", ""))[1:]
    second = setup.asked() or ""
    ended = setup.stopped(True)

    assert su.line_of(first, 3) == f"all 3 issues of {REPO}, closed ones too; of {PRODUCT} the 2 in todo or further (2 in inbox or proposed stay behind)"
    assert said[3].startswith("  ok: on both sides: 3 of the 4 issues in CoDuck carry search\n")
    assert su.line_of(second, 3) == "on both sides those with the label search: 3 in CoDuck, 2 of them in todo or further; 1 on GitHub"
    assert su.line_of(second, 7) == f"GitHub is asked every 5 minutes; {REVIEWER} is {LOGIN} there"
    assert (su.line_of(second, 6), ended.status) == (f"{NAME}-2", 1)


def test_setup_names_no_issue_that_stays_behind_where_the_local_filter_names_a_state(sync, isolated, tmp_path):
    """Rule 844: an issue in inbox or proposed stays behind only where the local filter names no state. Where a
    rule names states for the issues in CoDuck, an issue in the inbox goes out by that rule, and the line of which
    issues says nothing of todo or further."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = su.Setup(sync, tmp_path)

    su.at_the_summary(setup, [("What do you want to sync?", REPO), ("Where do its issues go in CoDuck?", "")])
    setup.type("3")
    said = setup.answers(su.PICKED, ("Which issues? Now: every issue.", "6"), ("Where must an issue carry it?", "3"), ("Which state?", "inbox, todo"), ("Another rule for which issues?", ""))[1:]
    block = setup.asked() or ""
    ended = setup.stopped(True)

    assert su.rows(said[1]) == ["on both sides", f"on GitHub: of {REPO} only those come in", f"in CoDuck: of {PRODUCT} only those go out"]
    assert " ".join(said[3].split()).startswith("ok: in CoDuck: 2 of the 4 issues are in the state inbox or todo, and only those go out")
    assert su.line_of(block, 3) == f"of GitHub every issue; of {PRODUCT} the 2 in the state inbox or todo"
    assert ("todo or further" in su.line_of(block, 3), ended.status) == (False, 1)


# Rule 845: the page on the sync shows a whole sync config with the three filters.

SYNC_PAGE = Path(__file__).resolve().parents[2] / "docs" / "sync.md"
SHOWN_AFTER = "A sync config with each of the three filters written out"


def test_the_page_on_the_sync_shows_a_whole_sync_config_with_each_of_the_three_filters():
    """Rule 845: docs/sync.md shows one whole sync config in which each of the three filters is written out, so
    that nobody has to guess the names of their tables. It is one of the sync configs that the table of the tests
    holds as taken, byte for byte, and reads as the sentence above it says: the filter of both sides names a
    label, the local filter two states, and the GitHub filter two authors."""
    after = SYNC_PAGE.read_text().partition(SHOWN_AFTER)
    shown = after[2].partition("```toml\n")[2].partition("```\n")[0]

    config = syncconfig.checked(syncconfig.parsed(shown), Path("/home/ada"))

    assert after[1] and shown == sc.THREE_FILTERS
    assert sc.THREE_FILTERS in [case.text for case in sc.TAKEN]
    assert (config.both, config.local, config.github) == (
        syncconfig.Filter(labels=syncconfig.Choice(False, ("python",))),
        syncconfig.Filter(state=("todo", "in progress")),
        syncconfig.Filter(author=("ada", "octocat")),
    )
    assert [table in shown for table in ("[sync.filters]", "[product.coduck.filters]", "[product.github.filters]")] == [True] * 3


# Rule 846: where a milestone is written by hand.

DOCS = SYNC_PAGE.parent
BY_HAND = "**Writing a milestone by hand.**"
SAID_THERE = "issue.md#twin-assignees-and-milestone"


def test_the_pages_say_where_the_milestone_of_an_issue_is_written_by_hand(isolated, tmp_path):
    """Rule 846: no command sets the milestone of an issue, so the page on an issue says where it is written by
    hand: in the file of the issue, in a clone of the state repository, as the reference describes a change by
    hand, and for a folder of files in the header of the file. The page on the sync and the reference say that no
    command sets it and point there. What the page says holds: the line it names, written into the file of an
    issue by a commit on main, is the milestone that coduck issue show prints."""
    page, sync_page, reference = ((DOCS / name).read_text() for name in ("issue.md", "sync.md", "reference.md"))
    said = " ".join(page.partition(BY_HAND)[2].partition("\n\n")[0].split())
    store = gs.seeded(isolated)
    text = sf.file_at(store, "issues/1-fold-accents.md")
    sf.hand_commit(store, {"issues/1-fold-accents.md": text.replace("state: todo\n", "state: todo\nmilestone: 1.8.0\n")}, when=None)
    shown = subprocess.run(gh.syncing("issue", "show", "1"), cwd=tmp_path, env=environment({}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)

    assert [words in said for words in ("`issues/NAME.md`", "`milestone: 1.8.0`", "clone the state repository", "commit and push", "(reference.md#the-state-repository)", "in the header of the file")] == [True] * 6
    assert "No command sets it" in page.partition(BY_HAND)[0]
    assert [(SAID_THERE in text, "No command" in text) for text in (sync_page, reference)] == [(True, True)] * 2
    assert (shown.returncode, "milestone: 1.8.0\n" in shown.stdout, "state: todo\n" in text) == (0, True, True)
