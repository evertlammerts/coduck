"""Rules 873 to 875: a project sync whose side of GitHub is a parent issue. The board of its project is the list of
the direct sub-issues of that issue: an issue stands on the board exactly when its twin is a sub-issue of the parent
issue, by the rules that hold for the items of a GitHub Project (765 to 770). A look reads the parent issue by its
number and the list of its sub-issues, each with the tag of its last answer, and while nothing changed on GitHub
nothing else of the board. Beside those two reads a look asks what GitHub can take of an assignee and a milestone,
once in the hour (rule 895), and lists the GitHub Projects that a GitHub filter names (rule 775); and a plan keeps
no tag, so the list is read anew by every plan after a change. A twin is linked under the parent issue and unlinked
by the node ids of the two, and an issue that is a sub-issue of another parent is never taken from it. Rules 890 to
892: the failure of a link keeps the parent that the twin had and stays only while the twin has it, a step that
found the twin as it was to leave it is listed in no group of a report, and a pair that leaves the sync sets says so
once.

The first tests hold the side of GitHub, `syncgithub`, and the stand-in for GitHub of tests/ghapi.py to the requests
of sub-issues; the next hold `syncplan` to the plan of the board, with Worlds made by hand; and the rest run the
commands, each in the child Python of tests/ghsyncfixtures.py with no pause after a write, against that stand-in,
which holds sub-issues as GitHub was seen to hold them. No test reaches GitHub. The pair of the project itself and
the parent issue, the twin field of the project and setup are in tests/oracle/test_gh_sync_parent_pair.py."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
import test_gh_sync_assignees as ta

import ghapi
import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
import syncpaircases as pc
from coduck import cli, syncdb, syncgithub, syncplan, syncrun
from coduck import gh as coduck_gh
from coduck.syncvalues import Base
from conftest import Result, environment
from syncpaircases import PRODUCT, A, B, C, D, G, H, J, items, shown, step

NAME = "epic"
WORK, NOTES, ELSEWHERE = gs.REPO, "acme/notes", "other/place"
ONE = gs.PRODUCT
PROJECT = "1-the-split-view"
BOARD_FILE = f"projects/{PROJECT}.md"
KEY = f"project:{PROJECT}"
TITLE, BRIEF = "The split view", "Two panes, side by side."
# The parent issue of the tests: the first issue of the repository WORK.
PARENT = f"{WORK}#1"
SLOT = f"projects {PROJECT} {PARENT}"
# What the stand-in takes the requests of sub-issues for: the list, the parent of an issue, and the two writes.
LIST, ASK, LINK, UNLINK = "sub-issues", "parent", "add-sub-issue", "remove-sub-issue"
LINKS = (ASK, LINK, UNLINK)
IN, OUT = (True, True), (False, False)


@pytest.fixture
def sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> gs.Sync:
    """The stand-in for gh with its GitHub, also first on the PATH of the test's own process, for the tests that
    call the side of GitHub themselves."""
    made = gs.started(tmp_path)
    for name, value in made.stand_in.env().items():
        monkeypatch.setenv(name, value)
    return made


def issue(title: str, state: str = "todo", product: str = ONE, **fields) -> str:
    return sf.issue(title, product=product, state=state, **fields)


def board(*names: str, twin: str | None = PARENT, title: str = TITLE, text: str | None = BRIEF, state: str = "open") -> str:
    """The file of the project of the tests, with the issues given on its board. It names the parent issue of the
    tests as its twin and holds its title and its text, so that the pair of the project has nothing to write."""
    return sf.project(title, product=ONE, state=state, twin=twin, issues=list(names), text=text)


def parent_config(more: str = "", parent: str = PARENT, create_in: str | None = None) -> str:
    """The smallest project sync with a parent issue: the project of the tests with the parent issue of the tests,
    which creates twins in the repository of the parent issue, or in the one given; and after it the tables given."""
    github = f'parent = "{parent}"\n' + ("" if create_in is None else f'create_in = "{create_in}"\n')
    return f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\n{github}' + (f"\n{more}" if more else "")


def hub(sync: gs.Sync) -> str:
    """The two repositories of the tests, and the parent issue in the first of them, with the title and the text of
    the project of the tests; answers its address."""
    sync.github.repo(WORK)
    sync.github.repo(NOTES)
    return sync.github.issue(WORK, TITLE, BRIEF)


def child(sync: gs.Sync, title: str, repo: str = WORK, parent: str = PARENT, **fields) -> str:
    """An issue on GitHub that is a sub-issue of the parent issue, as a colleague made it there; answers its address."""
    made = sync.github.issue(repo, title, **fields)
    sync.github.sub_issue(parent, made)
    return made


def seeded(isolated, issues: dict[str, str], on_board: tuple[str, ...], more: dict[str, str] | None = None, project: str | None = None) -> Path:
    """A state repository with the product of the tests, the issues given, and the project of the tests with the
    issues named on its board, or the file of it given; answers its path."""
    files = {f"products/{ONE}.md": sf.product("Work"), "products/2-notes.md": sf.product("Notes"), BOARD_FILE: board(*on_board) if project is None else project}
    sf.seed(isolated, files | {f"issues/{name}.md": text for name, text in issues.items()} | (more or {}))
    return sf.state_path(isolated)


def started(sync: gs.Sync, isolated, issues: dict[str, str], on_board: tuple[str, ...], config: str | None = None, **given) -> Path:
    """The state repository of seeded, GitHub with the two repositories and the parent issue where it is not there
    yet, and the smallest project sync with that parent issue, or the one given, registered; answers the state
    repository."""
    store = seeded(isolated, issues, on_board, **given)
    if WORK not in sync.github.holds()["repos"]:
        hub(sync)
    sync.registered(NAME, parent_config() if config is None else config)
    return store


def run(sync: gs.Sync, cwd: Path, *args: object, name: str = NAME) -> Result:
    return sync.run(cwd, "gh", "sync", "run", *args, name, timeout=120)


def report(sync: gs.Sync, cwd: Path, name: str = NAME, status: tuple[int, ...] = (0,)) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran = run(sync, cwd, "-j", "-y", name=name)
    assert ran.status in status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def planned(sync: gs.Sync, cwd: Path, name: str = NAME) -> dict:
    """The document of the plan of a sync run, which writes nothing."""
    ran = sync.run(cwd, "gh", "sync", "plan", "-j", name)
    assert ran.status == 0, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def edited(store: Path, files: dict[str, str | None]) -> None:
    """Changes files of the state repository as a person does, by a commit on main; None takes a file away."""
    sf.hand_commit(store, files, when=None)


def sent(sync: gs.Sync, since: int, *ops: str) -> list[gh.Request]:
    """The requests that came after the first `since`, all of them or those the stand-in took for one of the names."""
    return [one for one in sync.github.requests()[since:] if not ops or one.op in ops]


def asked(sync: gs.Sync, since: int, *ops: str) -> list[tuple[str, int]]:
    """What the stand-in took each request for that came after the first `since`, with the status it answered."""
    return [(one.op, one.status) for one in sent(sync, since, *ops)]


def variables(request: gh.Request) -> dict:
    assert isinstance(request.body, dict)
    return request.body["variables"]


def node(sync: gs.Sync, address: str) -> str:
    return sync.github.state_of(address)["node_id"]


def membership(found: dict) -> tuple[list[dict], list[dict]]:
    """What a report holds of the sync attribute projects: what was written to GitHub and what locally."""
    return [one for one in found["pushed"] if one["attribute"] == "projects"], [one for one in found["pulled"] if one["attribute"] == "projects"]


def pair_of(local: str, key: str = "coduck:default"):
    return next((one for one in syncdb.Db().pairs(key) if one.local == local), None)


def never_replaces(sync: gs.Sync) -> bool:
    """Rule 875: whether no request that came names what takes an issue from the parent it has."""
    return not any(word in json.dumps([one.path, one.query, one.body]) for one in sync.github.requests() for word in ("replaceParent", "replace_parent"))


# ==== the side of GitHub: the list of sub-issues, the parent of an issue, and the two writes


def test_the_list_of_sub_issues_holds_whole_issues_in_the_order_added_and_takes_a_tag(sync):
    """Rule 874: the list of the sub-issues of an issue holds each as a whole issue, in the order in which they
    were added, of whatever repository, and no pull request. Asked again with the tag of its answer it is answered
    as not modified, which costs nothing; the tag moves when a sub-issue is added, when one changes, and when one
    is taken out. The request names no filter and no time."""
    parent = hub(sync)
    first = child(sync, "First", labels=["python"], assignees=[gh.LOGIN], status="Todo")
    second = child(sync, "Second", repo=NOTES, body="Its text.")
    sync.github.sub_issue(parent, sync.github.pull_request(WORK))
    github = syncgithub.GitHub()
    before = len(sync.github.requests())

    listing = github.sub_issues(parent, None)
    left = sync.github.remaining()
    same = github.sub_issues(parent, listing.etag)
    unchanged = (same.same, same.issues, same.etag, sync.github.remaining())
    third = child(sync, "Third")
    added = github.sub_issues(parent, listing.etag)
    sync.github.edit(first, title="First, renamed")
    renamed = github.sub_issues(parent, added.etag)
    sync.github.unlink(second)
    taken_out = github.sub_issues(parent, renamed.etag)

    assert (listing.same, [one.address for one in listing.issues], listing.newest) == (False, [first, second], None)
    assert [(one.values["title"], one.values["text"], one.values["labels"], one.values["assignees"], one.node_id) for one in listing.issues] == [
        ("First", "", frozenset({"python"}), frozenset({gh.LOGIN}), node(sync, first)),
        ("Second", "Its text.", frozenset(), frozenset(), node(sync, second)),
    ]
    assert unchanged == (True, (), listing.etag, left)
    assert ([one.address for one in added.issues], [one.values["title"] for one in renamed.issues], [one.address for one in taken_out.issues]) == ([first, second, third], ["First, renamed", "Second", "Third"], [first, third])
    assert len({listing.etag, added.etag, renamed.etag, taken_out.etag}) == 4 and None not in (listing.etag, added.etag, renamed.etag, taken_out.etag)
    requests = sent(sync, before, LIST)
    assert [(one.method, one.path, one.query, one.status) for one in requests] == [("GET", f"repos/{WORK}/issues/1/sub_issues", {"per_page": "100"}, status) for status in (200, 304, 200, 200, 200)]
    assert [one.headers.get("if-none-match") for one in requests] == [None, listing.etag, listing.etag, added.etag, renamed.etag]


def test_a_list_of_sub_issues_of_more_than_one_page_is_read_page_by_page_and_names_no_tag(sync):
    """Rules 691 and 874: the list comes in pages of a hundred, each page after the first at the address that the
    answer before it named. A first page that is full holds no later sub-issue, so the listing of such a list names
    no tag, and the next look reads every page again."""
    parent = hub(sync)
    with sync.github.changing() as held:
        made = [ghapi.make_issue(held, WORK, f"Part {number}") for number in range(130)]
        for address in made:
            ghapi.link(held, parent, address)
    before = len(sync.github.requests())

    listing = syncgithub.GitHub().sub_issues(parent, None)

    assert ([one.address for one in listing.issues], listing.etag) == (made, None)
    assert [(one.op, one.query) for one in sent(sync, before, LIST)] == [(LIST, {"per_page": "100"}), (LIST, {"per_page": "100", "page": "2"})]


def test_the_parent_of_an_issue_is_asked_by_its_node_id(sync):
    """Rule 875: the parent that an issue has is asked of GraphQL by the node id of the issue, and answered as the
    node id and the address of that parent, in whatever repository it is, or as none."""
    parent = hub(sync)
    under, alone = child(sync, "Under it", repo=NOTES), sync.github.issue(WORK, "Alone")
    github = syncgithub.GitHub()
    before = len(sync.github.requests())

    found = [github.parent_of(node(sync, address)) for address in (under, alone)]

    assert found == [(node(sync, parent), parent), None]
    assert [(one.op, variables(one)) for one in sent(sync, before)] == [(ASK, {"issue": node(sync, under)}), (ASK, {"issue": node(sync, alone)})]
    with pytest.raises(syncgithub.Refusal) as unknown:
        github.parent_of("I_nowhere")
    assert unknown.value.status == 404


def test_an_issue_read_by_its_number_names_its_parent_and_its_tag_moves_with_the_parent(sync):
    """Rule 890: the answer of GitHub for an issue names the parent that the issue has, in whatever repository that
    is, and none for an issue that is a sub-issue of none; the read gives it as the address of that parent. The tag
    of the answer moves when the issue is linked and when it is unlinked, as GitHub was seen to move it, so an
    answer of not modified says that the issue has the parent it had at the read whose tag was sent."""
    parent = hub(sync)
    elsewhere = sync.github.issue(NOTES, "Another parent")
    under, alone = child(sync, "Under it"), sync.github.issue(WORK, "Alone")
    github = syncgithub.GitHub()

    first, none = github.issue(under, None), github.issue(alone, None)
    same = github.issue(under, first.etag)
    sync.github.unlink(under)
    freed = github.issue(under, first.etag)
    sync.github.sub_issue(elsewhere, under)
    moved = github.issue(under, freed.etag)

    assert [(read.kind, read.parent) for read in (first, none, same, freed, moved)] == [("ok", parent), ("ok", None), ("same", None), ("ok", None), ("ok", elsewhere)]
    assert len({first.etag, freed.etag, moved.etag}) == 3


def test_the_tag_of_an_issue_moves_when_it_gains_or_loses_a_sub_issue(sync):
    """Rule 874: the answer of the stand-in for an issue holds the count of its sub-issues, as that of GitHub does,
    so its tag moves when the issue gains a sub-issue, which was seen on GitHub some seconds after a link, and when
    it loses one, which was not seen there, while its update time stays. Asked again with the tag of the new
    answer, the issue is answered as not modified."""
    parent = hub(sync)
    github = syncgithub.GitHub()

    first = github.issue(parent, None)
    under = child(sync, "Under it")
    gained = github.issue(parent, first.etag)
    same = github.issue(parent, gained.etag)
    sync.github.unlink(under)
    lost = github.issue(parent, gained.etag)

    assert [read.kind for read in (first, gained, same, lost)] == ["ok", "ok", "same", "ok"]
    assert first.etag != gained.etag and gained.etag != lost.etag and None not in (first.etag, gained.etag, lost.etag)
    assert first.issue is not None and gained.issue is not None and lost.issue is not None
    assert first.issue.updated == gained.issue.updated == lost.issue.updated


def test_an_issue_is_linked_under_a_parent_and_unlinked_by_the_node_ids_of_the_two(sync):
    """Rule 875: a link names the parent issue and the sub-issue by their node ids, puts the issue at the end of
    the sub-issues, and answers the parent it has then; it moves the update time of neither. GitHub refuses the
    link of an issue that is a sub-issue of that parent already, of one that has another parent, and of one that
    the parent is itself a sub-issue of, each with one error of the type VALIDATION and words of its own, which
    the side of GitHub gives as a refusal in GitHub's words. An unlink answers as done also for an issue that has
    no parent. No request names what takes an issue from its parent."""
    parent = hub(sync)
    other = sync.github.issue(WORK, "Another parent")
    first, second, elsewhere, alone = child(sync, "First"), sync.github.issue(NOTES, "Second"), child(sync, "Elsewhere", parent=other), sync.github.issue(WORK, "Alone")
    times = [sync.github.state_of(address)["updated_at"] for address in (parent, second)]
    github = syncgithub.GitHub()
    before = len(sync.github.requests())

    linked = github.add_sub_issue(node(sync, parent), node(sync, second))
    after_link = (sync.github.sub_issues(parent), [sync.github.state_of(address)["updated_at"] for address in (parent, second)])
    with pytest.raises(syncgithub.Refusal) as twice:
        github.add_sub_issue(node(sync, parent), node(sync, second))
    with pytest.raises(syncgithub.Refusal) as taken:
        github.add_sub_issue(node(sync, parent), node(sync, elsewhere))
    with pytest.raises(syncgithub.Refusal) as loop:
        github.add_sub_issue(node(sync, second), node(sync, parent))
    unlinked = github.remove_sub_issue(node(sync, parent), node(sync, first))
    no_child = github.remove_sub_issue(node(sync, parent), node(sync, alone))

    assert (linked, after_link) == (node(sync, parent), ([first, second], times))
    assert [(error.value.status, error.value.answer) for error in (twice, taken, loop)] == [
        (422, "Failed to add sub-issue #1 to parent #1. Issue may not contain duplicate sub-issues and Sub issue may only have one parent"),
        (422, "Failed to add sub-issue #4 to parent #1. Sub issue may only have one parent"),
        (422, "Failed to add sub-issue #1 to parent #1. Sub issue may not create a circular dependency"),
    ]
    assert (unlinked, no_child) == (None, None)
    assert (sync.github.sub_issues(parent), sync.github.sub_issues(other)) == ([second], [elsewhere])
    assert [(one.op, variables(one)) for one in sent(sync, before)] == [
        (LINK, {"parent": node(sync, parent), "child": node(sync, second)}),
        (LINK, {"parent": node(sync, parent), "child": node(sync, second)}),
        (LINK, {"parent": node(sync, parent), "child": node(sync, elsewhere)}),
        (LINK, {"parent": node(sync, second), "child": node(sync, parent)}),
        (UNLINK, {"parent": node(sync, parent), "child": node(sync, first)}),
        (UNLINK, {"parent": node(sync, parent), "child": node(sync, alone)}),
    ]
    assert never_replaces(sync) and sync.github.unsent() == []


def test_the_stand_in_fails_on_an_unlink_of_an_issue_that_has_another_parent(sync):
    """Rule 875: the GitHub sync asks for the parent of an issue before it unlinks it, and sends no unlink for an
    issue that is a sub-issue of another parent. What GitHub does with such a request was not seen, so the stand-in
    for GitHub answers it with nothing: it fails on it, leaves the issue where it is, and the check after every
    test names the request."""
    parent = hub(sync)
    other = sync.github.issue(WORK, "Another parent")
    under = child(sync, "Under another", parent=other)
    sync.github.on_purpose = True

    with pytest.raises((syncgithub.Passing, syncgithub.Refusal)):
        syncgithub.GitHub().remove_sub_issue(node(sync, parent), node(sync, under))

    assert (sync.github.parent_of(under), sync.github.requests()[-1].op) == (other, UNLINK)
    assert [line.partition(": ")[0] for line in sync.github.unsent()] == ["POST graphql"] * len(sync.github.unsent()) and sync.github.unsent() != []


def test_an_unlink_asks_for_the_parent_first_and_is_sent_for_a_sub_issue_of_this_parent_alone(sync, isolated, tmp_path):
    """Rule 875: before it unlinks a twin, a step asks GitHub for the parent that the twin has now, as before a
    link. A twin that a colleague moved under another parent since the look, and one that has no parent any more,
    is no sub-issue of the parent issue of the sync config already: nothing is sent for it and the step is done,
    so an issue of another parent stays where it is on GitHub, whatever GitHub would answer an unlink of it."""
    parent = hub(sync)
    other = sync.github.issue(WORK, "Another parent")
    moved, loose, under = child(sync, "Moved since", parent=other), sync.github.issue(WORK, "Loose"), child(sync, "Under it")
    started(sync, isolated, {}, ())
    row, config = syncrun.at_home(NAME)
    going = syncrun.Run(syncrun.sides_of(NAME, row, config), syncrun.Asked("yes"), True, io.StringIO())
    before = len(sync.github.requests())

    for address in (moved, loose, under):
        going.set_child(node(sync, address), False)

    assert [(one.op, variables(one)) for one in sent(sync, before, *LINKS)] == [
        (ASK, {"issue": node(sync, moved)}),
        (ASK, {"issue": node(sync, loose)}),
        (ASK, {"issue": node(sync, under)}),
        (UNLINK, {"parent": node(sync, parent), "child": node(sync, under)}),
    ]
    assert (sync.github.parent_of(moved), sync.github.sub_issues(other), sync.github.sub_issues(parent)) == (other, [moved], [])
    assert never_replaces(sync) and sync.github.unsent() == []


@pytest.mark.parametrize("named", ["replaceParent", "replace_parent"])
def test_the_stand_in_takes_no_request_that_takes_an_issue_from_its_parent(sync, named):
    """Rule 875: a request that names what takes a sub-issue from the parent it has is none the GitHub sync sends:
    the stand-in for GitHub does not know it, and the check after every test names it."""
    parent = hub(sync)
    under = child(sync, "Under another", parent=sync.github.issue(WORK, "Another parent"))
    sync.github.on_purpose = True
    query = "mutation SyncAddSubIssue($parent: ID!, $child: ID!) { addSubIssue(input: {issueId: $parent, subIssueId: $child, " + named + ": true}) { issue { id } subIssue { id parent { id } } } }"

    with pytest.raises(syncgithub.Refusal):
        syncgithub.GitHub().asked(query, {"parent": node(sync, parent), "child": node(sync, under)})

    assert (sync.github.requests()[-1].op, sync.github.parent_of(under)) == ("unknown", f"{WORK}#2")
    assert sync.github.unsent() == ["POST graphql: it is none of the requests the GitHub sync sends"]
    assert not never_replaces(sync)


# ==== the plan of the board, of Worlds made by hand

BOARD = "12-the-split-view"
P = f"{pc.REPO}#7"
FIELDS = pc.FIELDS | {"projects"}


def parent_sync(**changes) -> syncplan.Config:
    """A project sync of the project BOARD in CoDuck with the parent issue P, which creates twins in the repository
    of that issue and whose new local issues get the product of the project."""
    return pc.config("coduck", **({"root": "project", "project": BOARD, "create_product": PRODUCT, "repo": None, "parent": P, "fields": FIELDS} | changes))


def on_board(key: str, twin: str | None = None, **values) -> syncplan.Local:
    return pc.local(key, twin, boards=(BOARD,), **values)


def sub_issue(address: str, **values) -> syncplan.Remote:
    """An issue on GitHub that is a direct sub-issue of the parent issue: the look gives it the address of the
    parent issue among its projects."""
    return pc.remote(address, projects=(P,), **values)


def pair(local: syncplan.Local, twin: syncplan.Remote, projects: tuple[bool, bool] | None) -> syncplan.Cached:
    """The pair of a local issue and its twin as the pairs cache holds it once the two were merged as they are, with
    the two halves of the sync base of projects given, or none of it."""
    held = pc.based(local, twin)
    return syncplan.Cached(held.local, held.twin, dict(held.base) | ({} if projects is None else {f"projects {BOARD} {P}": Base(*projects)}), None)


def plan_of(config, locals, remotes=(), pairs=(), **changes) -> syncplan.Plan:
    return syncplan.plan(pc.world(config, locals, remotes, pairs, **changes))


def test_a_parent_issue_is_what_a_project_sync_is_rooted_in_on_github():
    """Rule 873: a sync config names one of a GitHub Project and a parent issue, and what reads the side of GitHub of
    a project sync reads the one it names: the name under which the pairs cache keeps the sync base of projects, and
    whether an issue on GitHub is in the project, which for a parent issue is whether its address stands among the
    projects of the issue. A product sync is rooted in neither."""
    with_parent, with_project, product = parent_sync(), parent_sync(parent=None, github_project="orgs/acme/projects/7"), pc.coduck_config()

    assert [config.github_root for config in (with_parent, with_project, product)] == [P, "orgs/acme/projects/7", None]
    assert [syncplan.projects_key(config) for config in (with_parent, with_project)] == [f"projects {BOARD} {P}", f"projects {BOARD} orgs/acme/projects/7"]
    assert [syncplan.member(with_parent, remote) for remote in (sub_issue(G), pc.remote(H), pc.remote(J, projects=("orgs/acme/projects/7",)), None)] == [True, False, False, False]


def test_an_issue_stands_on_the_board_exactly_when_its_twin_is_a_sub_issue_of_the_parent():
    """Rules 765 and 873: what one side changed since the two were last equal reaches the other. An issue taken off
    the board has its twin taken out of the sub-issues of the parent issue, and one put back has it put back; a twin
    that was unlinked takes the issue off the board, and one that was linked puts it onto it. Each step names what
    it changes, the parent issue or the project in CoDuck. A sub-issue with no local issue gets one, with the
    product of the project, and an issue on the board with no twin gets one in the repository of the parent."""
    taken_off, put_back, unlinked, linked = pc.local(A, G), on_board(B, H), on_board(C, J), pc.local(D, f"{pc.REPO}#44")
    new_local, new_sub_issue = on_board("16-new"), sub_issue(f"{pc.REPO}#45")
    remotes = [sub_issue(G), pc.remote(H), pc.remote(J), sub_issue(f"{pc.REPO}#44"), new_sub_issue]
    pairs = [pair(taken_off, remotes[0], IN), pair(put_back, remotes[1], OUT), pair(unlinked, remotes[2], IN), pair(linked, remotes[3], OUT)]

    plan = plan_of(parent_sync(), [taken_off, put_back, unlinked, linked, new_local], remotes, pairs)

    assert shown(plan.steps) == [
        step("create-github", "16-new", where=pc.REPO),
        step("create-local", github=f"{pc.REPO}#45", where=PRODUCT),
        step("take-out", A, G, "projects", True, False, P),
        step("put-in", B, H, "projects", False, True, P),
        step("take-out", C, J, "projects", True, False, BOARD),
        step("put-in", D, f"{pc.REPO}#44", "projects", False, True, BOARD),
    ]
    assert (sorted(plan.sets.gh), sorted(plan.sets.local), items(plan)) == ([G, f"{pc.REPO}#44", f"{pc.REPO}#45"], [B, C, "16-new"], [])


@pytest.mark.parametrize("local_in", [True, False], ids=["the local issue is on the board", "the twin is a sub-issue"])
def test_a_pair_that_is_merged_for_the_first_time_with_one_issue_in_is_put_in_on_the_other_side(local_in):
    """Rules 770 and 873: a pair whose sync base says nothing of the project, with one of its two issues in and the
    other out, is put in on the side that is out."""
    local = on_board(A, G) if local_in else pc.local(A, G)
    remote = pc.remote(G) if local_in else sub_issue(G)

    plan = plan_of(parent_sync(), [local], [remote], [pair(local, remote, None)])

    assert shown(plan.steps) == [step("put-in", A, G, "projects", False, True, P if local_in else BOARD)]


def test_the_filters_apply_to_the_sub_issues_as_to_the_items_of_a_github_project():
    """Rules 667 and 873: the sync set of GitHub holds the sub-issues of the parent issue that pass the filter of
    both sides and the GitHub filter, and a sub-issue that passes neither gets no local issue; an issue that is no
    sub-issue is in no sync set, whatever it holds. A filter on projects still names GitHub Projects."""
    labelled = syncplan.Filter(labels=syncplan.Choice(False, ("python",)))
    passing, failing, elsewhere = sub_issue(G, labels=frozenset({"Python"})), sub_issue(H), pc.remote(J, labels=frozenset({"python"}))
    in_a_project = syncplan.Filter(projects=syncplan.Choice(False, ("orgs/acme/projects/7",)))
    listed = pc.remote(G, projects=(P, "orgs/acme/projects/7"))

    plan = plan_of(parent_sync(github=labelled), [], [passing, failing, elsewhere])
    filtered = plan_of(parent_sync(github=in_a_project), [], [listed, failing])

    assert (sorted(plan.sets.gh), shown(plan.steps)) == ([G], [step("create-local", github=G, where=PRODUCT)])
    assert sorted(filtered.sets.gh) == [G]


def test_a_pair_in_no_sync_set_that_was_in_the_project_is_merged_where_the_world_holds_its_twin():
    """Rule 881: whether an issue is in the project is merged for every pair whose sync base of projects says that
    it was in, also where the pair is in no sync set, as far as the World holds its twin. An issue in the inbox,
    which the default filter leaves out, is taken off the board once its twin is no sub-issue any more, and a twin
    that the GitHub filter does not pass is taken out once its issue left the board. A twin that the World lacks
    changes nothing. And nothing is taken on that was not in: an issue outside the sync sets that stands on the
    board with no sync base of projects, or with one that says out, is not linked."""
    labelled = syncplan.Filter(labels=syncplan.Choice(False, ("python",)))
    unlinked, left_board, unknown = on_board(A, G, state="inbox"), pc.local(B, H), on_board(C, J, state="inbox")
    never_in, was_out = on_board(D, f"{pc.REPO}#44", state="inbox"), on_board("16-was-out", f"{pc.REPO}#45", state="inbox")
    remotes = [pc.remote(G), sub_issue(H), pc.remote(f"{pc.REPO}#44"), pc.remote(f"{pc.REPO}#45")]
    pairs = [pair(unlinked, remotes[0], IN), pair(left_board, remotes[1], IN), pair(unknown, pc.remote(J), IN), pair(never_in, remotes[2], None), pair(was_out, remotes[3], OUT)]

    plan = plan_of(parent_sync(github=labelled), [unlinked, left_board, unknown, never_in, was_out], remotes, pairs)

    assert (sorted(plan.sets.gh), sorted(plan.sets.local), dict(plan.sets.paired), items(plan)) == ([], [], {}, [])
    assert shown(plan.steps) == [step("take-out", A, G, "projects", True, False, BOARD), step("take-out", B, H, "projects", True, False, P)]
    assert [one.base for one in plan.steps] == [Base(False, False)] * 2


def test_an_issue_that_a_project_of_another_sync_config_is_paired_with_is_in_no_set():
    """Rule 879: the twin field of a project is a twin field of the store. An issue on GitHub that a project of
    another sync config is paired with, which the World names with the key of that project, is in no sync set of
    this one and gets no local issue, also where it is a sub-issue of the parent issue, as the parent issue of an
    epic inside an epic is. A local issue whose twin field names such an issue names the twin of that project: the
    two are named twice, each an open item, and the plan takes no pair of the issue."""
    inner, named = "project:13-inner", on_board(A, H)
    taken, twice, free = sub_issue(G), sub_issue(H), sub_issue(J)

    plan = plan_of(parent_sync(), [named], [taken, twice, free], projects={inner: G, "project:14-other": H})

    assert (sorted(plan.sets.gh), plan.sets.missing_local, dict(plan.sets.paired), sorted(plan.sets.local)) == ([J], (J,), {}, [])
    assert shown(plan.steps) == [step("create-local", github=J, where=PRODUCT)]
    assert items(plan) == [("named-twice", A, H, None), ("named-twice", "project:14-other", H, None)]
    assert (dict(plan.reading.named_twice), plan.reading.unseen) == ({H: (A, "project:14-other")}, {})


# ==== a project sync with a parent issue, end to end against the stand-in for GitHub


def test_a_first_sync_run_reads_the_parent_and_the_list_and_gives_every_issue_a_counterpart(sync, isolated, tmp_path):
    """Rules 873 to 875, with 765 and 774. The first look reads the parent issue by its number and the list of its
    sub-issues, and no issue of the list by its number: after the request for the login these are its only
    requests, but for the issue statuses of a repository that the list brings and the sync has not met. Every
    sub-issue gets a local issue with the product of the
    project, on the board, at its end; every issue on the board that passes the default filter gets a twin in the
    repository of the parent issue, which is then linked under the parent issue by a request of its own, after the
    parent it has was asked for. An issue in the inbox stays local. The first entry of a create names the
    repository and the parent issue, and no request names a GitHub Project."""
    parent = hub(sync)
    from_work, from_notes = child(sync, "From work"), child(sync, "From notes", repo=NOTES, status="In progress")
    issues = {"1-fold-accents": issue("Fold accents"), "2-crash-on-paste": issue("Crash on paste", "inbox")}
    store = started(sync, isolated, issues, ("1-fold-accents", "2-crash-on-paste"))
    before = len(sync.github.requests())
    planned(sync, tmp_path)
    first_look = [(one.op, one.address, one.status) for one in sent(sync, before)]
    before = len(sync.github.requests())

    found = report(sync, tmp_path)

    made = f"{WORK}#3"
    arrived = {one["github"]: one["local"] for one in found["created"]["local"]}
    assert first_look == [("user", None, 200), ("issue", parent, 200), (LIST, parent, 200), ("statuses", None, 200)]
    assert asked(sync, before)[:3] == [("user", 200), ("issue", 200), (LIST, 200)]
    assert [one.address for one in sent(sync, before, "issue")][:1] == [parent] and from_work not in [one.address for one in sent(sync, before, "issue")]
    assert found["created"]["github"] == [{"local": "1-fold-accents", "github": made, "where": WORK}]
    assert (sorted(arrived), {one["where"] for one in found["created"]["local"]}) == ([from_notes, from_work], {ONE})
    assert sync.github.sub_issues(parent) == [from_work, from_notes, made]
    assert sf.file_at(store, BOARD_FILE) == board("1-fold-accents", "2-crash-on-paste", arrived[from_notes], arrived[from_work])
    assert [sf.file_at(store, f"issues/{arrived[address]}.md") for address in (from_notes, from_work)] == [issue("From notes", "in progress", twin=from_notes), issue("From work", "inbox", twin=from_work)]
    assert (sf.file_at(store, "issues/1-fold-accents.md"), sf.file_at(store, "issues/2-crash-on-paste.md")) == (issue("Fold accents", twin=made), issues["2-crash-on-paste"])
    assert [(one.op, variables(one)) for one in sent(sync, before, *LINKS)] == [(ASK, {"issue": node(sync, made)}), (LINK, {"parent": node(sync, parent), "child": node(sync, made)})]
    creates = [entry for entry in syncdb.Db().log(NAME) if entry["step"] == "create-github" and entry["result"] == "begun"]
    assert [(entry["local"], entry["where"], entry["after"]["projects"]) for entry in creates] == [("1-fold-accents", WORK, parent)]
    assert [one.op for one in sent(sync, 0) if one.op in ("project", "items", "items-of", "memberships", "update-times", "add-item", "archive-item")] == []
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(True, True)
    assert (found["status"], found["conflicts"], found["failures"], found["open_items"]) == (0, [], [], [])
    assert never_replaces(sync) and sync.github.unsent() == []


def test_a_look_with_nothing_changed_sends_the_two_conditional_reads_and_plans_nothing(sync, isolated, tmp_path):
    """Rule 874: once a sync run kept what it read, a look while nothing changed on GitHub sends, after the request
    for the login that every command of the sync starts with, exactly two reads: the parent issue by its number and
    the list of its sub-issues, each with the tag of its last answer and each answered as not modified, which costs
    nothing. The sub-issues are then those the list last named, with the values the database holds, so the plan
    holds no step."""
    hub(sync)
    child(sync, "From work")
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    report(sync, tmp_path)
    report(sync, tmp_path)
    before, left = len(sync.github.requests()), sync.github.remaining()

    plan = planned(sync, tmp_path)
    again = report(sync, tmp_path)

    looks = sent(sync, before)
    assert [(one.op, one.status) for one in looks] == [("user", 200), ("issue", 304), (LIST, 304)] * 2
    assert [(one.method, one.path, one.query, "if-none-match" in one.headers) for one in looks[1:3]] == [("GET", f"repos/{WORK}/issues/1", {}, True), ("GET", f"repos/{WORK}/issues/1/sub_issues", {"per_page": "100"}, True)]
    assert sync.github.remaining() == left - 2
    assert (plan["steps"], plan["open_items"], [len(plan["sets"][name]) for name in ("gh", "local", "paired")]) == ([], [], [2, 1, 3])
    assert (again["pushed"], again["pulled"], again["created"], again["status"]) == ([], [], {"local": [], "github": []}, 0)


def test_a_change_of_a_sub_issue_arrives_through_the_list_with_no_read_by_its_number(sync, isolated, tmp_path):
    """Rule 874: the tag of the list moves with every change of an issue in it, and the list holds each sub-issue
    whole. So a title that a colleague changes on GitHub arrives from the list: the look reads the parent issue,
    answered as not modified, and the list, answered anew, and reads no sub-issue by its number; of the issue that
    changed it reads the comments, as every look does (rule 698)."""
    hub(sync)
    twin = child(sync, "From work")
    store = started(sync, isolated, {}, ())
    report(sync, tmp_path)
    sync.github.edit(twin, title="From work, renamed")
    before = len(sync.github.requests())

    plan = planned(sync, tmp_path)
    looked = asked(sync, before)
    found = report(sync, tmp_path)

    local = "1-from-work"
    assert looked == [("user", 200), ("issue", 304), (LIST, 200), ("comments", 200)]
    assert [(one["step"], one["local"], one["github"], one["attribute"], one["to"]) for one in plan["steps"]] == [("write-local", local, twin, "title", "From work, renamed")]
    assert found["pulled"] == [{"local": local, "github": twin, "attribute": "title", "from": "From work", "to": "From work, renamed"}]
    assert sf.file_at(store, f"issues/{local}.md") == issue("From work, renamed", "inbox", twin=twin)
    assert [one.address for one in sent(sync, before, "issue")] == [PARENT] * len(sent(sync, before, "issue"))


# The requests of a look while nothing changed on GitHub: the login, and the two conditional reads of rule 874.
QUIET = [("user", None, 200), ("issue", PARENT, 304), (LIST, PARENT, 304)]
SPEC, OTHER_SPEC = "orgs/acme/projects/7", "orgs/acme/projects/8"
# One request as the tests of a look hold it: what the stand-in took it for, the issue it names, the status answered.
Noted = tuple[str, str | None, int]


def look_of_a_plan(sync: gs.Sync, cwd: Path, ahead: float = 0) -> tuple[dict, list[Noted], int]:
    """One coduck gh sync plan -j, from a command whose clock is ahead by the seconds given, as one that is run
    that much later: its document, each request of its look, as what the stand-in took it for, the issue it names
    and the status answered, and how many requests GitHub counted against the hourly limit."""
    before, left = len(sync.github.requests()), sync.github.remaining()
    done = subprocess.run([sys.executable, "-c", ta.LATER, str(ahead), "gh", "sync", "plan", "-j", NAME], cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    assert (done.returncode, done.stderr) == (0, ""), (done.returncode, done.stdout, done.stderr)
    return json.loads(done.stdout), [(one.op, one.address, one.status) for one in sent(sync, before)], left - sync.github.remaining()


def what_github_can_take(sync: gs.Sync, since: int, until: int | None = None) -> list[tuple[str, str]]:
    """The requests that ask what GitHub can take, of those that came after the first `since` and up to the first
    `until`: whether a login can be assigned and the milestones of a repository, each with its path, sorted, since
    no rule says in which order a look asks them."""
    return sorted((one.op, one.path) for one in sync.github.requests()[since:until] if one.op in ("assignable", "milestones"))


def as_a_rule_orders(noted: list[Noted]) -> tuple[Noted, list[Noted], list[Noted]]:
    """The requests of a look as far as a rule orders them: the first, which is the request for the login that every
    command of the sync starts with; the reads of an issue by its number and of a list of sub-issues as they came,
    since rule 874 reads the parent issue before its list; and every other request sorted, since no rule says when
    a look sends it."""
    reads = [one for one in noted[1:] if one[0] in ("issue", LIST)]
    return noted[0], reads, sorted((one for one in noted[1:] if one[0] not in ("issue", LIST)), key=str)


def test_a_look_reads_the_parent_issue_anew_once_after_it_gained_or_lost_a_sub_issue(sync, isolated, tmp_path):
    """Rule 874: where the tag of the parent issue moves when it gains or loses a sub-issue, as in the stand-in,
    the look after such a change reads the parent issue anew, by a request that counts, and the list with it. For
    the sync runs that happens once: the sync run keeps the new tag, and the look after it sends its two
    conditional reads, each answered as not modified. A plan keeps no tag, so every plan after the change reads
    the parent issue anew until a sync run kept it. So it is after a link that a colleague made, after an unlink,
    and after a link of the sync run itself, which the look of its next round finds."""
    hub(sync)
    child(sync, "From work")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ())
    report(sync, tmp_path)
    anew = [QUIET[0], ("issue", PARENT, 200), (LIST, PARENT, 200)]

    def looks(count: int = 1) -> list[list[Noted]]:
        return [look_of_a_plan(sync, tmp_path)[1][:3] for _ in range(count)]

    before_any = looks()
    another = child(sync, "Another")
    gained = looks(2)
    report(sync, tmp_path)
    kept_gained = looks()
    sync.github.unlink(another)
    lost = looks(2)
    report(sync, tmp_path)
    kept_lost = looks()
    edited(store, {BOARD_FILE: board("2-from-work", "1-fold-accents")})
    before = len(sync.github.requests())
    own = report(sync, tmp_path)
    of_parent = [one.status for one in sent(sync, before, "issue") if one.address == PARENT]
    kept_own = looks()

    assert (before_any, kept_gained, kept_lost, kept_own) == ([QUIET], [QUIET], [QUIET], [QUIET])
    assert (gained, lost) == ([anew] * 2, [anew] * 2)
    assert [one.op for one in sent(sync, before, *LINKS)] == [ASK, LINK] and len(own["created"]["github"]) == 1
    assert of_parent == [304, 200]


def test_a_look_asks_what_github_can_take_of_an_assignee_and_a_milestone_once_in_the_hour(sync, isolated, tmp_path):
    """Rules 874 and 895, with 780 to 782: an issue on the board that holds an assignee and a milestone has GitHub
    asked, beside the two conditional reads, whether that login can be assigned and which milestones there are,
    since the sync sends GitHub neither where it cannot take it. Both are asked of every repository that the look
    meets: here that of the twin, a sub-issue in another repository than the parent issue, and that of the parent
    issue. Each of these requests counts against the hourly limit, so the database keeps what GitHub answered: the
    registration asked each, once, the sync run after it asks none, and a plan within the hour of that answer
    sends the two reads and nothing else. The plan after the hour asks each again, after its two reads and in no
    order that a rule gives, and the hour then counts from that answer."""
    for repo in (WORK, NOTES):
        sync.github.repo(repo, assignable=(gh.LOGIN, "ada"), milestones=("1.8.0",))
    sync.github.issue(WORK, TITLE, BRIEF)
    twin = child(sync, "Fold accents", repo=NOTES, body="Fold them.", status="Todo", assignees=["ada"], milestone="1.8.0")
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", assignees=["ada"], milestone="1.8.0", twin=twin)}, ("1-fold-accents",))
    registered = len(sync.github.requests())
    found = report(sync, tmp_path)
    ran = len(sync.github.requests())

    looks = [look_of_a_plan(sync, tmp_path, ahead) for ahead in (0, 3000, 3700, 6000, 7400)]

    questions = sorted((op, f"repos/{repo}/{asked}") for repo in (WORK, NOTES) for op, asked in (("assignable", "assignees/ada"), ("milestones", "milestones")))
    answers = sorted([("assignable", None, 204), ("milestones", None, 200)] * 2)
    assert (what_github_can_take(sync, 0, registered), what_github_can_take(sync, registered, ran)) == (questions, [])
    assert (found["pushed"], found["pulled"], found["status"]) == ([], [], 0)
    assert [(came[:3], sorted(came[3:]), counted) for _, came, counted in looks] == [(QUIET, [], 1), (QUIET, [], 1), (QUIET, answers, 5), (QUIET, [], 1), (QUIET, answers, 5)]
    assert [(plan["steps"], plan["open_items"]) for plan, _, _ in looks] == [([], [])] * 5
    assert what_github_can_take(sync, ran) == sorted(questions * 2)
    assert syncrun.ANSWER_SECONDS == 3600


def test_a_github_filter_on_projects_has_each_github_project_listed_whole_at_every_look(sync, isolated, tmp_path):
    """Rules 874 and 775: the GitHub filter of a project sync with a parent issue may name GitHub Projects, and the
    list of the sub-issues does not say which GitHub Projects an issue is an item of. So every look reads, beside
    its two conditional reads, each GitHub Project that the filter names: its node id, and the whole list of its
    items, asked with no query. These requests come also while nothing changed, each counts against the hourly
    limit, and no rule says in which order a look sends them, or whether before or after its two reads. The GitHub
    Projects of a sub-issue are taken from those lists alone: a sub-issue that a colleague puts into one of them,
    which moves neither its update time nor the tag of the list of the sub-issues, is in the sync set at the next
    look and gets its local issue."""
    hub(sync)
    ids = [sync.github.project(SPEC, "The split view"), sync.github.project(OTHER_SPEC, "Another project")]
    in_first, in_other, in_none = child(sync, "In the first"), child(sync, "In the other", repo=NOTES), child(sync, "In none")
    sync.github.item(SPEC, in_first)
    sync.github.item(OTHER_SPEC, in_other)
    store = started(sync, isolated, {}, (), config=parent_config(f'[project.github.filters]\nprojects = {{ any = ["{SPEC}", "{OTHER_SPEC}"] }}\n'))
    first = report(sync, tmp_path)
    before = len(sync.github.requests())

    looks = [look_of_a_plan(sync, tmp_path) for _ in range(2)]
    listed = [variables(one) for one in sent(sync, before, "items")]
    sync.github.item(OTHER_SPEC, in_none)
    before = len(sync.github.requests())
    put_in = report(sync, tmp_path)

    quiet = as_a_rule_orders([*QUIET, *[("project", None, 200), ("items", None, 200)] * 2])
    assert ([(one["local"], one["github"]) for one in first["created"]["local"]], in_none in json.dumps(first)) == ([("1-in-the-other", in_other), ("2-in-the-first", in_first)], False)
    assert [(as_a_rule_orders(came), counted, plan["steps"]) for plan, came, counted in looks] == [(quiet, 5, [])] * 2
    assert sorted(listed, key=lambda one: one["project"]) == [{"project": ident, "after": None} for ident in sorted(ids) for _ in looks]
    assert as_a_rule_orders([(one.op, one.address, one.status) for one in sent(sync, before)][:7]) == quiet
    assert ([(one["local"], one["github"]) for one in put_in["created"]["local"]], put_in["status"]) == ([("3-in-none", in_none)], 0)
    assert sf.file_at(store, BOARD_FILE) == board("1-in-the-other", "2-in-the-first", "3-in-none")


def test_every_plan_after_a_change_reads_the_list_anew_until_a_sync_run_keeps_it(sync, isolated, tmp_path):
    """Rule 874: a plan keeps nothing of what its look read, so not the list of the sub-issues and its tag either.
    After a change of a sub-issue on GitHub, each plan sends the list with the tag that the last sync run kept, is
    answered anew, which counts against the hourly limit, and reads the comments of the issue that changed, as many
    plans as are made with no sync run between them; each holds the same step. The sync run that carries the
    change keeps the list with its new tag, and the look after it sends the two conditional reads alone."""
    hub(sync)
    twin = child(sync, "From work")
    started(sync, isolated, {}, ())
    report(sync, tmp_path)
    source = syncrun.sub_issues_of(PARENT)
    kept = syncdb.Db().read_of(NAME, source)
    sync.github.edit(twin, title="From work, renamed")

    looks = []
    for _ in range(2):
        before = len(sync.github.requests())
        looks.append((*look_of_a_plan(sync, tmp_path), [one.headers.get("if-none-match") for one in sent(sync, before, LIST)]))
    still = syncdb.Db().read_of(NAME, source)
    found = report(sync, tmp_path)
    quiet = look_of_a_plan(sync, tmp_path)
    renewed = syncdb.Db().read_of(NAME, source)

    local = "1-from-work"
    anew = [QUIET[0], QUIET[1], (LIST, PARENT, 200), ("comments", twin, 200)]
    assert [(came, counted, tags) for _, came, counted, tags in looks] == [(anew, 3, [kept[1]])] * 2 and kept[1] is not None
    assert [[(one["step"], one["local"], one["github"], one["attribute"], one["to"]) for one in plan["steps"]] for plan, _, _, _ in looks] == [[("write-local", local, twin, "title", "From work, renamed")]] * 2
    assert still == kept
    assert found["pulled"] == [{"local": local, "github": twin, "attribute": "title", "from": "From work", "to": "From work, renamed"}]
    assert (quiet[0]["steps"], quiet[1], quiet[2]) == ([], QUIET, 1)
    assert (renewed[0], renewed[1] in (None, kept[1])) == (kept[0], False)


def test_a_list_of_more_than_one_page_gives_every_sub_issue_and_is_read_whole_at_each_look(sync, isolated, tmp_path):
    """Rules 691 and 874: a look reads a list of sub-issues of more than a hundred page by page, and since a first
    page that is full names no tag, the next look reads every page again."""
    parent = hub(sync)
    with sync.github.changing() as held:
        for number in range(101):
            ghapi.link(held, parent, ghapi.make_issue(held, WORK, f"Part {number}"))
    started(sync, isolated, {}, ())
    before = len(sync.github.requests())

    plan = planned(sync, tmp_path)

    assert [(one.op, one.query, one.status) for one in sent(sync, before, LIST)] == [(LIST, {"per_page": "100"}, 200), (LIST, {"per_page": "100", "page": "2"}, 200)]
    assert (len(plan["sets"]["gh"]), [one["step"] for one in plan["steps"] if one["step"] != "found"]) == (101, ["create-local"] * 101)


def test_a_pull_request_among_the_sub_issues_is_left_out_with_no_report(sync, isolated, tmp_path):
    """Rule 874: an entry of the list that is a pull request gets no local issue, and no plan and no report names
    it."""
    parent = hub(sync)
    pull = sync.github.pull_request(WORK)
    sync.github.sub_issue(parent, pull)
    twin = child(sync, "From work")
    started(sync, isolated, {}, ())

    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path)

    assert ([one["github"] for one in plan["sets"]["gh"]], [one["github"] for one in found["created"]["local"]]) == ([twin], [twin])
    assert pull not in json.dumps([plan, found])


GONE = "is gone: GitHub answered 410, the issue was deleted, and the GitHub sync makes no parent issue"


@pytest.mark.parametrize(
    ("what", "words"),
    [
        ("gone", f"the parent issue {PARENT} {GONE}"),
        ("moved", f"the parent issue {PARENT} moved to {NOTES}#1 on GitHub, and a sync config names its parent issue where it is: register one that names {NOTES}#1"),
        ("hidden", f"gh cannot read the parent issue {PARENT}: GitHub answered 404, Not Found"),
    ],
    ids=["gone", "moved to another repository", "one that gh cannot read"],
)
def test_a_parent_issue_that_is_gone_moved_or_cannot_be_read_refuses_the_look(sync, isolated, tmp_path, what, words):
    """Rule 874: a parent issue that was deleted, that moved to another repository or that gh cannot read refuses
    a plan and a sync run, in words that name it and what GitHub answered, with nothing written to either side and
    the list of its sub-issues not asked for."""
    hub(sync)
    child(sync, "From work")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    before_local, before = sf.main(store), len(sync.github.requests())
    if what == "gone":
        sync.github.delete(PARENT)
    elif what == "moved":
        sync.github.transfer(PARENT, NOTES)
    else:
        sync.github.refuse({"op": "issue", "address": PARENT}, 404, "Not Found", times=4)

    refused = [sync.run(tmp_path, "gh", "sync", "plan", NAME), run(sync, tmp_path, "-y")]

    assert [sf.outcome(one) for one in refused] == [(1, "", f"coduck: {words}\n")] * 2
    assert (sf.main(store), sent(sync, before, LIST, "create", LINK)) == (before_local, [])


@pytest.mark.parametrize("ran", [False, True], ids=["before its first sync run", "after a sync run"])
def test_a_parent_issue_that_is_a_pull_request_by_now_refuses_the_look(sync, isolated, tmp_path, ran):
    """Rule 874: the parent of a project sync is an issue, at every look and not at its registration alone. A sync
    config that was registered while the address of its parent issue named an issue is refused once GitHub answers
    that address with a pull request: a plan and a sync run end with 1, in the words that `new` refuses a pull
    request with, after the request for the login and the read of that address, which is answered anew also where
    the database holds the issue with the tag of an earlier read. The list of the sub-issues is not asked for, and
    nothing is written to either side."""
    hub(sync)
    child(sync, "From work")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    if ran:
        report(sync, tmp_path)
    with sync.github.changing() as held:
        held["issues"][PARENT]["pull_request"] = True
    before_local, on_github, before = sf.main(store), sync.github.holds(), len(sync.github.requests())

    refused = [sync.run(tmp_path, "gh", "sync", "plan", NAME), run(sync, tmp_path, "-y")]

    assert [sf.outcome(one) for one in refused] == [(1, "", f"coduck: {PARENT} is a pull request, not an issue, and the parent of a project sync is an issue\n")] * 2
    assert [(one.op, one.address, one.status, "if-none-match" in one.headers) for one in sent(sync, before)] == [("user", None, 200, False), ("issue", PARENT, 200, ran)] * 2
    assert (sf.main(store), sync.github.holds()) == (before_local, on_github)


def test_new_refuses_a_parent_issue_that_is_no_issue_gh_can_read(sync, isolated, tmp_path):
    """Rules 874 and 718: coduck gh sync new reads the parent issue, and refuses a sync config whose parent issue is
    not there, was deleted, moved to another repository or is a pull request, in words that name it; it registers
    nothing. A sync config with a parent issue for a folder of files is refused before GitHub is asked anything."""
    hub(sync)
    seeded(isolated, {}, (), project=board(twin=None))
    pull = sync.github.pull_request(WORK)
    moved = sync.github.issue(WORK, "Moved since")
    sync.github.transfer(moved, NOTES)
    deleted = sync.github.issue(WORK, "Deleted since")
    sync.github.delete(deleted)
    folder = tmp_path / "files"
    folder.mkdir()
    files = f'format = 1\n\n[project.files]\nglob = "{folder}/*.md"\ncreate_in = "{folder}/{{number}}.md"\narchive = "{folder}/archive"\n\n[project.github]\nparent = "{PARENT}"\n'
    before = len(sync.github.requests())

    def refusal(text: str) -> tuple[int, str, str]:
        ran = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, text))
        return sf.outcome(ran)

    of_files = refusal(files)
    asked_for_files = len(sync.github.requests()) - before
    refused = [refusal(parent_config(parent=address)) for address in (f"{WORK}#99", deleted, moved, pull)]

    assert (of_files[0], of_files[1], asked_for_files) == (1, "", 0)
    assert "project.github.parent: a parent issue needs a project of CoDuck" in of_files[2]
    assert refused == [
        (1, "", f"coduck: gh cannot read the parent issue {WORK}#99: GitHub answered 404, Not Found\n"),
        (1, "", f"coduck: the parent issue {deleted} {GONE}\n"),
        (1, "", f"coduck: the parent issue {moved} moved to {NOTES}#1 on GitHub, and a sync config names its parent issue where it is: register one that names {NOTES}#1\n"),
        (1, "", f"coduck: {pull} is a pull request, not an issue, and the parent of a project sync is an issue\n"),
    ]
    assert [row["name"] for row in syncdb.Db().configs()] == []


def test_new_registers_a_project_sync_with_a_parent_issue_and_writes_nothing(sync, isolated, tmp_path):
    """Rules 873 and 715: coduck gh sync new registers a sync config with a parent issue, which names no repository
    for a new twin, and with one that names another; it prints the plan of a first sync run, lists the parent issue
    as the side of GitHub, and writes nothing to either side."""
    parent = hub(sync)
    twin = child(sync, "From work")
    store = seeded(isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    before_local, before = sf.main(store), sync.github.holds()

    ran = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, parent_config()))
    other = sync.run(tmp_path, "gh", "sync", "new", "-r", NAME, "epic2", sync.written("epic2", parent_config(create_in=NOTES)))
    listed = json.loads(sync.run(tmp_path, "gh", "sync", "list", "-j").out)["configs"]

    assert (ran.status, ran.err, other.status, other.err) == (0, "", 0, "")
    assert ran.out.splitlines()[:5] == [
        f"registered sync config {NAME}: project {PROJECT} in default with {parent}",
        f"sync config {NAME}: 1 issue on GitHub and 1 local issue in its sync sets, 1 pair",
        f"  take the pair  {KEY}  {parent}",
        f"  create on GitHub  1-fold-accents  in {WORK}",
        f"  create locally  {twin}  in {ONE}",
    ]
    assert f"  create on GitHub  1-fold-accents  in {NOTES}" in other.out.splitlines()
    assert f"  on GitHub        https://github.com/{WORK}/issues/1" in ran.out.splitlines()
    assert [(one["name"], one["kind"], one["local"], one["github"], one["retired"]) for one in listed] == [(NAME, "project", PROJECT, parent, True), ("epic2", "project", PROJECT, parent, False)]
    assert (sf.main(store), sync.github.holds()) == (before_local, before)


def test_new_sends_each_of_its_reads_once_for_a_parent_issue(sync, isolated, tmp_path):
    """Rule 893: new reads GitHub for its checks and then for the plan of a first sync run that it prints, and a
    request that reads one thing by its name is sent once for the two: the checks read the login, the parent
    issue, the issue statuses of its repository and that repository, and the plan, whose look asks for the login
    and reads the parent issue by its number again, with no tag since the database holds none, sends the list of
    the sub-issues alone."""
    parent = hub(sync)
    child(sync, "From work")
    seeded(isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))

    ran = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, parent_config()))

    assert (ran.status, ran.err, [row["name"] for row in syncdb.Db().configs()]) == (0, "", [NAME])
    assert came(sync, 0) == [("user", None, 200), ("issue", parent, 200), ("statuses", None, 200), ("repository", None, 200), (LIST, parent, 200)]


def test_new_with_r_sends_the_conditional_read_of_a_parent_issue_whose_tag_the_database_holds(sync, isolated, tmp_path):
    """Rule 893: the call that new holds for its checks and its plan sends every read that carries a tag. After a
    sync run of the sync config that the new one takes the place of, the database holds the tag of the parent
    issue. So the checks read the parent issue with no tag, and the look of the plan sends the conditional read of
    it that every look sends, which GitHub answers as not modified: the parent issue is asked for twice. The login,
    the issue statuses and the repository are sent once, and the look goes on with the list of the sub-issues."""
    parent = hub(sync)
    child(sync, "From work")
    started(sync, isolated, {}, ())
    report(sync, tmp_path)
    before = len(sync.github.requests())

    ran = sync.run(tmp_path, "gh", "sync", "new", "-r", NAME, "epic2", sync.written("epic2", parent_config()))

    noted = [(one.op, one.address, one.status, "if-none-match" in one.headers) for one in sent(sync, before)]
    assert (ran.status, ran.err, [(row["name"], row["retired"] is not None) for row in syncdb.Db().configs()]) == (0, "", [(NAME, True), ("epic2", False)])
    assert noted[:5] == [("user", None, 200, False), ("issue", parent, 200, False), ("statuses", None, 200, False), ("repository", None, 200, False), ("issue", parent, 304, True)]
    assert noted[5][:2] == (LIST, parent) and [one[:2] for one in noted].count(("issue", parent)) == 2


def test_a_new_sub_issue_arrives_on_the_board_and_one_that_is_unlinked_leaves_it(sync, isolated, tmp_path):
    """Rules 765 and 873, from GitHub: an issue that a colleague links under the parent issue gets a local issue on
    the board, at its end, and one that is unlinked there has its issue taken off the board; linked again, the
    issue is put back. The issue and its twin stay as they are, and nothing is written to GitHub."""
    parent = hub(sync)
    first = child(sync, "First", status="Todo")
    store = started(sync, isolated, {}, ())
    report(sync, tmp_path)
    before = len(sync.github.requests())

    second = child(sync, "Second", repo=NOTES)
    arrived = report(sync, tmp_path)
    sync.github.unlink(first)
    unlinked = report(sync, tmp_path)
    off = sf.file_at(store, BOARD_FILE)
    sync.github.sub_issue(parent, first)
    back = report(sync, tmp_path)

    assert arrived["created"]["local"] == [{"local": "2-second", "github": second, "where": ONE}]
    assert membership(unlinked) == ([], [{"local": "1-first", "github": first, "attribute": "projects", "from": True, "to": False}])
    assert off == board("2-second")
    assert membership(back) == ([], [{"local": "1-first", "github": first, "attribute": "projects", "from": False, "to": True}])
    assert sf.file_at(store, BOARD_FILE) == board("2-second", "1-first")
    assert sf.file_at(store, "issues/1-first.md") == issue("First", twin=first)
    assert [one.op for one in sent(sync, before) if one.method != "GET" and one.op not in ("statuses",)] == []
    assert [status for found in (arrived, unlinked, back) for status in [found["status"]]] == [0, 0, 0]


def test_an_issue_put_onto_the_board_is_linked_and_one_taken_off_is_unlinked(sync, isolated, tmp_path):
    """Rules 765, 774 and 875, from this machine: an issue that is put onto the board gets a twin where it has
    none, which is linked under the parent issue, and one that has a twin has that twin linked; an issue that is
    taken off the board has its twin taken out of the sub-issues of the parent issue. Before a link and before an
    unlink the parent that the twin has is asked for, nothing is archived, and the twin stays an issue as it is. A
    twin in another repository of the same owner is linked as any."""
    parent = hub(sync)
    elsewhere = sync.github.issue(NOTES, "Sort by date", status="In progress")
    issues = {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date", "in progress", twin=elsewhere)}
    store = started(sync, isolated, issues, ())
    report(sync, tmp_path)
    before = len(sync.github.requests())

    edited(store, {BOARD_FILE: board("1-fold-accents", "2-sort-by-date")})
    put = report(sync, tmp_path)
    made = f"{WORK}#2"
    linked = (sync.github.sub_issues(parent), [(one.op, variables(one)) for one in sent(sync, before, *LINKS)])
    before = len(sync.github.requests())
    edited(store, {BOARD_FILE: board("2-sort-by-date")})
    taken = report(sync, tmp_path)

    assert put["created"]["github"] == [{"local": "1-fold-accents", "github": made, "where": WORK}]
    assert membership(put) == ([{"local": "2-sort-by-date", "github": elsewhere, "attribute": "projects", "from": False, "to": True}], [])
    assert linked == (
        [made, elsewhere],
        [(ASK, {"issue": node(sync, made)}), (LINK, {"parent": node(sync, parent), "child": node(sync, made)}), (ASK, {"issue": node(sync, elsewhere)}), (LINK, {"parent": node(sync, parent), "child": node(sync, elsewhere)})],
    )
    assert membership(taken) == ([{"local": "1-fold-accents", "github": made, "attribute": "projects", "from": True, "to": False}], [])
    assert [(one.op, variables(one)) for one in sent(sync, before, *LINKS)] == [(ASK, {"issue": node(sync, made)}), (UNLINK, {"parent": node(sync, parent), "child": node(sync, made)})]
    assert (sync.github.sub_issues(parent), sync.github.state_of(made)["state"], sf.file_at(store, "issues/1-fold-accents.md")) == ([elsewhere], "open", issue("Fold accents", twin=made))
    logged = [line.partition("  step ")[2].partition("  ")[2] for line in sync.run(tmp_path, "gh", "sync", "log", NAME).out.splitlines() if "  take-out  " in line]
    assert logged == [f"take-out  begun  1-fold-accents  {made}  projects: in to out  {parent}", f"take-out  done  1-fold-accents  {made}  projects: in to out  {parent}"]
    assert (put["status"], taken["status"], never_replaces(sync), sync.github.unsent()) == (0, 0, True, [])


@pytest.mark.parametrize("local_in", [True, False], ids=["the local issue is on the board", "the twin is a sub-issue"])
def test_a_pair_made_by_hand_with_one_issue_in_is_put_in_on_the_other_side(sync, isolated, tmp_path, local_in):
    """Rules 770 and 873: a pair that the sync merges for the first time, made by writing the twin field, with one
    of its two issues in and the other out, is put in on the side that is out: its twin is linked under the parent
    issue, or its issue is put onto the board."""
    parent = hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", "Fold them.", status="Todo")
    if not local_in:
        sync.github.sub_issue(parent, twin)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",) if local_in else ())

    found = report(sync, tmp_path)

    moved = {"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}
    assert membership(found) == (([moved], []) if local_in else ([], [moved]))
    assert (sync.github.sub_issues(parent), sf.file_at(store, BOARD_FILE), found["status"]) == ([twin], board("1-fold-accents"), 0)


def test_an_issue_of_another_parent_is_never_taken_from_it(sync, isolated, tmp_path):
    """Rules 875 and 890: GitHub gives an issue one parent. An issue put onto the board whose twin is a sub-issue of
    another issue stays where it is on GitHub: the step fails for good, in words that name the other parent, as a
    failure of projects of its pair, which coduck gh sync status names; it is not tried again while the twin has
    that parent, and is tried again after coduck gh sync retry, which fails as before. Once a colleague unlinked the
    twin from the other parent, as the refusal says, the next sync run links it under the parent issue, with no
    retry. No request links it before that, and none names what takes an issue from its parent."""
    hub(sync)
    other = sync.github.issue(WORK, "Another parent")
    twin = child(sync, "Fold accents", parent=other, body="Fold them.", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",))
    words = f"its twin is a sub-issue of {other} on GitHub, which gives an issue one parent, and the GitHub sync never takes an issue from another parent: unlink it from {other} there, or take the local issue off the board"

    first = report(sync, tmp_path, status=(3,))
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    quiet = sent(sync, before, *LINKS)
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    retried = sync.run(tmp_path, "gh", "sync", "retry", "1")
    before = len(sync.github.requests())
    after_retry = report(sync, tmp_path, status=(3,))
    tried = [one.op for one in sent(sync, before, *LINKS)]
    sync.github.unlink(twin)
    mended = report(sync, tmp_path)

    assert [(one["local"], one["github"], one["attribute"], one["step"], one["answer"]) for one in first["failures"]] == [("1-fold-accents", twin, "projects", "put-in", words)]
    assert ([(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], again["failures"], quiet) == ([("failure", "1-fold-accents", "projects")], [], [])
    assert (status.status, status.out.splitlines()[1].split()[:4]) == (3, ["F", "1-fold-accents", twin, "projects"])
    assert (retried.status, tried) == (0, [ASK])
    assert [(one["step"], one["answer"]) for one in after_retry["failures"]] == [("put-in", words)]
    assert membership(mended) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert (sync.github.parent_of(twin), sf.file_at(store, BOARD_FILE), mended["status"]) == (PARENT, board("1-fold-accents"), 0)
    assert [entry["run"] for entry in syncdb.Db().log(NAME) if entry["step"] == "retry"] == [after_retry["run"]]
    assert [one.op for one in sent(sync, 0, LINK, UNLINK)] == [LINK]
    assert never_replaces(sync) and sync.github.unsent() == []


def another_parent(sync: gs.Sync, isolated) -> tuple[Path, str, str]:
    """A state repository whose issue 1-fold-accents stands on the board, with a twin that is a sub-issue of another
    issue than the parent issue; answers the state repository, that other issue and the twin."""
    hub(sync)
    other = sync.github.issue(WORK, "Another parent")
    twin = child(sync, "Fold accents", parent=other, body="Fold them.", status="Todo")
    return started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",)), other, twin


def refused_under(other: str) -> str:
    """What the link of a twin that is a sub-issue of the other issue is refused with."""
    return f"its twin is a sub-issue of {other} on GitHub, which gives an issue one parent, and the GitHub sync never takes an issue from another parent: unlink it from {other} there, or take the local issue off the board"


def kept_failures() -> list[tuple[str, str | None, object, object]]:
    """The failures that the database keeps for the state repository of the tests: the local issue, the name it is
    kept under, and the form each side had."""
    return [(one["local"], one["attribute"], one["local_form"], one["github_form"]) for one in syncdb.Db().failures("coduck:default")]


def came(sync: gs.Sync, since: int) -> list[tuple[str, str | None, int]]:
    """Each request that came after the first `since`: what the stand-in took it for, the issue it names, and the
    status answered."""
    return [(one.op, one.address, one.status) for one in sent(sync, since)]


def test_a_twin_freed_from_another_parent_is_linked_by_the_next_sync_run(sync, isolated, tmp_path):
    """Rule 890: the failure of a link keeps the parent that the twin had, and stays only while the twin has that
    parent. A look learns which parent it has with the requests it sends anyway: the twin of an issue on the board
    that the list of sub-issues lacks is read by its number at every look, with the tag of its last answer, and
    that tag moves when the issue is linked and when it is unlinked, each as was seen on GitHub. So while nothing
    changed the look is the three
    reads it was, each answered as not modified, and the failure stays, over as many sync runs as are made; once a
    colleague unlinked the twin from the other parent, the read of the twin is answered anew and names no parent,
    the look sends no request more than before, and the sync run of that look links the twin under the parent
    issue. Nobody asked to try again."""
    store, other, twin = another_parent(sync, isolated)
    quiet = [("user", None, 200), ("issue", PARENT, 304), (LIST, PARENT, 304), ("issue", twin, 304)]

    first = report(sync, tmp_path, status=(3,))
    kept = kept_failures()
    stayed = []
    for _ in range(2):
        before = len(sync.github.requests())
        found = report(sync, tmp_path, status=(3,))
        stayed.append((came(sync, before), found["failures"], [(one["kind"], one["local"], one["attribute"]) for one in found["open_items"]]))
    sync.github.unlink(twin)
    before = len(sync.github.requests())
    plan = planned(sync, tmp_path)
    freed = came(sync, before)
    before = len(sync.github.requests())
    mended = report(sync, tmp_path)

    assert [(one["step"], one["answer"]) for one in first["failures"]] == [("put-in", refused_under(other))]
    assert kept == [("1-fold-accents", SLOT, True, {"parent": other})]
    assert stayed == [(quiet, [], [("failure", "1-fold-accents", "projects")])] * 2
    assert freed == [*quiet[:3], ("issue", twin, 200)]
    assert [(one["step"], one["local"], one["github"], one["to"], one["where"]) for one in plan["steps"]] == [("put-in", "1-fold-accents", twin, True, PARENT)]
    assert came(sync, before)[:4] == freed and [one.op for one in sent(sync, before, *LINKS)] == [ASK, LINK]
    assert membership(mended) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert (sync.github.parent_of(twin), sync.github.sub_issues(other), sf.file_at(store, BOARD_FILE), mended["status"], kept_failures()) == (PARENT, [], board("1-fold-accents"), 0, [])
    assert [entry["step"] for entry in syncdb.Db().log(NAME) if entry["step"] == "retry"] == []
    assert never_replaces(sync) and sync.github.unsent() == []


def test_a_twin_moved_under_a_third_parent_fails_anew_in_the_words_for_that_parent(sync, isolated, tmp_path):
    """Rule 890: a twin that a colleague moved from the other parent under a third one has another parent than its
    failure names, so the failure is mended and the step is tried again in that sync run: it asks for the parent,
    is refused in the words for the parent that the twin has then, and the failure that stays names that one. The
    twin stays where the colleague put it."""
    _, other, twin = another_parent(sync, isolated)
    third = sync.github.issue(NOTES, "A third parent")
    report(sync, tmp_path, status=(3,))

    sync.github.unlink(twin)
    sync.github.sub_issue(third, twin)
    before = len(sync.github.requests())
    moved = report(sync, tmp_path, status=(3,))
    tried = [one.op for one in sent(sync, before, *LINKS)]
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))

    assert [(one["local"], one["github"], one["step"], one["answer"]) for one in moved["failures"]] == [("1-fold-accents", twin, "put-in", refused_under(third))]
    assert (tried, kept_failures()) == ([ASK], [("1-fold-accents", SLOT, True, {"parent": third})])
    assert (again["failures"], [(one["kind"], one["attribute"]) for one in again["open_items"]], sent(sync, before, *LINKS)) == ([], [("failure", "projects")], [])
    assert (sync.github.parent_of(twin), sync.github.sub_issues(other), sync.github.sub_issues(PARENT)) == (third, [], [])
    assert never_replaces(sync) and sync.github.unsent() == []


def read_by_another_sync_config(twin: str) -> str | None:
    """Reads the twin by its number and keeps the answer in the database, as the look of another sync config of the
    store does: the database then holds the tag of that answer for the twin. Answers that tag."""
    renewed = syncgithub.GitHub().issue(twin, None)
    assert renewed.issue is not None
    syncdb.Db().keep_remote(renewed.issue, renewed.etag)
    return renewed.etag


@pytest.mark.parametrize("freed", [True, False], ids=["the twin was freed", "the twin has the parent it had"])
def test_the_tag_of_a_twin_is_sent_only_while_the_database_holds_the_parent_of_that_read(sync, isolated, tmp_path, freed):
    """Rule 890: an answer of not modified says that the twin has the parent it had at the read whose tag was sent,
    so the database keeps that parent for the sync config, with the tag, and a look sends the tag of the twin of a
    failure only while it holds the parent of that very read. The database holds one tag for an issue, which every
    read of it by its number renews, also one of another sync config: after such a read of a twin that was freed
    meanwhile, the tag is that of an answer which names no parent, and a look that sent it would be answered as
    not modified and keep the failure for good. So that look reads the twin with no tag, and the answer names the
    parent that the twin has now: a twin that was freed is linked, and one that changed in another way and has
    the parent it had keeps its failure, with no request about its parent, after which the look is the quiet one
    again, the twin answered as not modified."""
    store, other, twin = another_parent(sync, isolated)
    report(sync, tmp_path, status=(3,))
    report(sync, tmp_path, status=(3,))
    kept = json.loads(syncdb.Db().read_of(NAME, syncrun.parents_beside(PARENT))[0] or "{}")

    if freed:
        sync.github.unlink(twin)
    else:
        sync.github.edit(twin, updated_at="2026-12-19T08:00:00Z")
    renewed = read_by_another_sync_config(twin)
    before = len(sync.github.requests())
    after = report(sync, tmp_path, status=(0,) if freed else (3,))
    reads = [(one.status, one.headers.get("if-none-match")) for one in sent(sync, before, "issue") if one.address == twin]
    asked_about = [one.op for one in sent(sync, before, *LINKS)]
    before = len(sync.github.requests())
    then = report(sync, tmp_path, status=(0,) if freed else (3,))

    assert kept == {twin: [other, kept[twin][1]]} and kept[twin][1] not in (None, renewed)
    assert reads[0] == (200, None)
    if freed:
        assert asked_about == [ASK, LINK]
        assert membership(after) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
        assert (sync.github.parent_of(twin), sf.file_at(store, BOARD_FILE), kept_failures()) == (PARENT, board("1-fold-accents"), [])
    else:
        assert (asked_about, after["failures"], [(one["kind"], one["attribute"]) for one in after["open_items"]]) == ([], [], [("failure", "projects")])
        assert (kept_failures(), sync.github.parent_of(twin)) == ([("1-fold-accents", SLOT, True, {"parent": other})], other)
        assert came(sync, before) == [("user", None, 200), ("issue", PARENT, 304), (LIST, PARENT, 304), ("issue", twin, 304)]
        assert (then["failures"], [(one["kind"], one["attribute"]) for one in then["open_items"]]) == ([], [("failure", "projects")])


def as_1_9_0_kept_it(local: str, answer: str) -> None:
    """Leaves in the database what CoDuck 1.9.0 kept of the failure of a link: the failure with whether each of the
    two issues was in the project, which names no parent, and no parent of a twin beside it."""
    db = syncdb.Db()
    db.fail("coduck:default", local, SLOT, answer, True, False)
    with db.transaction() as connection:
        connection.execute("DELETE FROM reads WHERE config = ? AND source = ?", (NAME, syncrun.parents_beside(PARENT)))


@pytest.mark.parametrize("change", ["nothing", "freed", "freed and read since", "moved"])
def test_a_failure_that_coduck_1_9_0_kept_is_judged_at_the_first_sync_run_of_this_version(sync, isolated, tmp_path, change):
    """Rule 890: a failure of a link that CoDuck 1.9.0 kept names no parent, and 1.9.0 kept no parent of a twin
    either, so no answer of not modified could say whether the twin has the parent it had. The first look of this
    version therefore reads the twin of such a failure with no tag: the answer is new, and the step is tried again
    in that sync run and judged by the parent that the twin has then. A twin that was freed is linked, also where
    the database holds the tag of a read made after the unlink, as a sync run of 1.9.0 or the look of another sync
    config left it, with which the read would be answered as not modified for good. A twin that has a parent, the
    one it had or a third one, fails anew, in the words for that parent, as a failure that names it; after that
    the look is the quiet one, the twin answered as not modified, and the failure stays."""
    store, other, twin = another_parent(sync, isolated)
    third = sync.github.issue(NOTES, "A third parent")
    first = report(sync, tmp_path, status=(3,))
    if change != "nothing":
        sync.github.unlink(twin)
    if change == "moved":
        sync.github.sub_issue(third, twin)
    if change == "freed and read since":
        read_by_another_sync_config(twin)
    as_1_9_0_kept_it("1-fold-accents", first["failures"][0]["answer"])
    now = {"nothing": other, "freed": None, "freed and read since": None, "moved": third}[change]

    before = len(sync.github.requests())
    after = report(sync, tmp_path, status=(3,) if now else (0,))
    judged = came(sync, before)
    before = len(sync.github.requests())
    then = report(sync, tmp_path, status=(3,) if now else (0,))

    assert judged[:4] == [("user", None, 200), ("issue", PARENT, 304), (LIST, PARENT, 304), ("issue", twin, 200)]
    assert [op for op, _, _ in judged if op in LINKS] == ([ASK] if now else [ASK, LINK])
    assert [(one["step"], one["answer"]) for one in after["failures"]] == ([("put-in", refused_under(now))] if now else [])
    assert kept_failures() == ([("1-fold-accents", SLOT, True, {"parent": now})] if now else [])
    assert (sync.github.parent_of(twin), sf.file_at(store, BOARD_FILE)) == (now or PARENT, board("1-fold-accents"))
    if now:
        assert came(sync, before) == [("user", None, 200), ("issue", PARENT, 304), (LIST, PARENT, 304), ("issue", twin, 304)]
        assert (then["failures"], [(one["kind"], one["attribute"]) for one in then["open_items"]]) == ([], [("failure", "projects")])
    assert never_replaces(sync) and sync.github.unsent() == []


def test_a_failure_whose_step_got_no_parent_stays_until_the_answer_for_its_twin_is_new(sync, isolated, tmp_path):
    """Rule 890: a step whose request for the parent of the twin GitHub refused could keep no parent with its
    failure, which then holds whether each of the two issues was in the project, as a failure that CoDuck 1.9.0
    kept. The database holds the parent of the read that the look of that sync run made, with its tag: so the
    failure stays while the read of the twin is answered as not modified, the look being the quiet one, and is
    tried again in the sync run whose look got a new answer for the twin, here that of a twin that was freed,
    which is linked."""
    store, _, twin = another_parent(sync, isolated)
    sync.github.refuse(ASK, 200, {"data": {"node": None}, "errors": [{"type": "FORBIDDEN", "message": "Resource not accessible by integration"}]})

    first = report(sync, tmp_path, status=(3,))
    kept = kept_failures()
    before = len(sync.github.requests())
    stays = report(sync, tmp_path, status=(3,))
    quiet = came(sync, before)
    sync.github.unlink(twin)
    before = len(sync.github.requests())
    mended = report(sync, tmp_path)

    assert [(one["step"], one["answer"]) for one in first["failures"]] == [("put-in", "GitHub answered 403: Resource not accessible by integration")]
    assert kept == [("1-fold-accents", SLOT, True, False)]
    assert quiet == [("user", None, 200), ("issue", PARENT, 304), (LIST, PARENT, 304), ("issue", twin, 304)]
    assert (stays["failures"], [(one["kind"], one["attribute"]) for one in stays["open_items"]]) == ([], [("failure", "projects")])
    assert came(sync, before)[:4] == [*quiet[:3], ("issue", twin, 200)] and [one.op for one in sent(sync, before, *LINKS)] == [ASK, LINK]
    assert membership(mended) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert (sync.github.parent_of(twin), sf.file_at(store, BOARD_FILE), kept_failures()) == (PARENT, board("1-fold-accents"), [])


def test_a_failure_of_another_parent_is_tried_again_once_a_side_changed(sync, isolated, tmp_path):
    """Rules 747 and 875: the failure of a link stays while the issue stands on the board and its twin is no
    sub-issue of the parent issue. Once the issue was taken off the board the failure is mended, with nothing sent,
    and an issue that is put back later is linked as any."""
    hub(sync)
    other = sync.github.issue(WORK, "Another parent")
    twin = child(sync, "Fold accents", parent=other, body="Fold them.", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",))
    report(sync, tmp_path, status=(3,))

    edited(store, {BOARD_FILE: board()})
    off = report(sync, tmp_path)
    sync.github.unlink(twin)
    edited(store, {BOARD_FILE: board("1-fold-accents")})
    back = report(sync, tmp_path)

    assert (off["open_items"], off["failures"], membership(off), syncdb.Db().failures("coduck:default")) == ([], [], ([], []), [])
    assert membership(back) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert (sync.github.parent_of(twin), sync.github.sub_issues(other)) == (PARENT, [])


def test_a_refusal_of_the_link_itself_is_a_failure_that_stays_in_the_words_of_github(sync, isolated, tmp_path):
    """Rules 747 and 875: where GitHub refuses the link itself, as for the limit of a hundred sub-issues, the step
    has failed for good, with what GitHub answered, and is not sent again while neither side changed. The create of
    a twin that GitHub then refuses to link is committed all the same, and the refusal is a step of its own."""
    hub(sync)
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    limit = {"data": {"addSubIssue": None}, "errors": [{"type": "VALIDATION", "message": "Parent issue may not have more than 100 sub-issues"}]}
    sync.github.refuse(LINK, 200, limit)

    first = report(sync, tmp_path, status=(3,))
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))

    made = f"{WORK}#2"
    assert first["created"]["github"] == [{"local": "1-fold-accents", "github": made, "where": WORK}]
    assert [(one["local"], one["github"], one["attribute"], one["step"], one["answer"]) for one in first["failures"]] == [("1-fold-accents", made, "projects", "put-in", "GitHub answered 422: Parent issue may not have more than 100 sub-issues")]
    assert ([(one["kind"], one["attribute"]) for one in again["open_items"]], sent(sync, before, *LINKS), sync.github.sub_issues(PARENT)) == ([("failure", "projects")], [], [])


def test_a_link_that_github_refused_is_tried_again_once_the_twin_has_a_parent(sync, isolated, tmp_path):
    """Rule 890: the failure of a link that GitHub itself refused keeps that the twin had no parent, and stays while
    it has none, whatever else changes on the twin. Once a colleague linked the twin under another issue, it has
    another parent than the failure names: the step is tried again, and is refused in the words for that parent,
    which say what is in the way now."""
    hub(sync)
    other = sync.github.issue(NOTES, "Another parent")
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    limit = {"data": {"addSubIssue": None}, "errors": [{"type": "VALIDATION", "message": "Parent issue may not have more than 100 sub-issues"}]}
    sync.github.refuse(LINK, 200, limit)
    report(sync, tmp_path, status=(3,))
    made = f"{WORK}#2"
    kept = kept_failures()

    sync.github.edit(made, updated_at="2026-12-19T08:00:00Z")
    before = len(sync.github.requests())
    stays = report(sync, tmp_path, status=(3,))
    quiet = sent(sync, before, *LINKS)
    sync.github.sub_issue(other, made)
    moved = report(sync, tmp_path, status=(3,))

    assert kept == [("1-fold-accents", SLOT, True, {"parent": None})]
    assert (stays["failures"], [(one["kind"], one["attribute"]) for one in stays["open_items"]], quiet) == ([], [("failure", "projects")], [])
    assert [(one["step"], one["answer"]) for one in moved["failures"]] == [("put-in", refused_under(other))]
    assert (kept_failures(), sync.github.parent_of(made), sync.github.sub_issues(PARENT)) == ([("1-fold-accents", SLOT, True, {"parent": other})], other, [])


def told(sync: gs.Sync, cwd: Path, as_json: bool, **constants: float) -> tuple[dict | None, list[str]]:
    """One sync run that writes without asking and ends with 0, with the constants of coduck.syncrun given, as the
    seconds for which a list of GitHub may lack a write; answers its report as the document of -j, or None and the
    lines it printed."""
    command = gh.syncing("gh", "sync", "run", *(["-j"] if as_json else []), "-y", NAME, **constants)
    done = subprocess.run(command, cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    assert (done.returncode, done.stderr) == (0, ""), (done.returncode, done.stdout, done.stderr)
    return (json.loads(done.stdout), []) if as_json else (None, done.stdout.splitlines())


def steps_logged(word: str) -> list[tuple[str, str | None]]:
    """What the sync log of the sync config of the tests says of the steps of the word: of each entry, what became
    of the step and the answer."""
    return [(entry["result"], entry["answer"]) for entry in syncdb.Db().log(NAME) if entry["step"] == word]


def log_lines(sync: gs.Sync, cwd: Path, word: str) -> list[str]:
    """The lines that coduck gh sync log prints for the steps of the word, each from the step on."""
    return [line.partition("  step ")[2].partition("  ")[2] for line in sync.run(cwd, "gh", "sync", "log", NAME).out.splitlines() if f"  {word}  " in line]


@pytest.mark.parametrize("as_json", [True, False], ids=["the document of -j", "the lines"])
def test_a_twin_that_is_a_sub_issue_of_the_parent_already_is_sent_nothing(sync, isolated, tmp_path, as_json):
    """Rules 875 and 891: before it links, a step asks GitHub for the parent that the twin has now. Where that is
    the parent issue of the sync config already, as where a colleague linked the twin after the look, it writes
    nothing, and the step is done: the sync base says in on both sides. Nothing was written, so the report lists
    the step in no group, in its lines and in the document of -j alike, and the last entry of the step in the sync
    log says in its answer what was found."""
    parent = hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", "Fold them.", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",))
    # The look reads the list before the colleague links the twin: the request for the parent of the twin is the
    # first one after the look, and the stand-in links the twin just before it answers.
    with sync.github.changing() as held:
        held["issues"][twin]["parent"], held["issues"][twin]["linked"] = held["issues"][parent]["node_id"], 1
        held["late"] = {twin: 1}

    found, lines = told(sync, tmp_path, as_json)

    words = "the twin was a sub-issue of the parent issue already, so nothing was sent"
    if found is not None:
        assert (membership(found), found["pushed"], found["pulled"], found["status"], found["failures"]) == (([], []), [], [], 0, [])
    else:
        assert [line for line in lines if line.startswith(("  pushed", "  pulled", "  failed"))] == [] and lines[-1] == "Nothing is left."
    assert steps_logged("put-in") == [("begun", None), ("done", words)]
    assert log_lines(sync, tmp_path, "put-in")[-1] == f"put-in  done  1-fold-accents  {twin}  projects: out to in  {parent}  {words}"
    assert [one.op for one in sent(sync, 0, *LINKS)] == [ASK]
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(True, True)
    assert (sync.github.sub_issues(parent), sf.file_at(store, BOARD_FILE)) == ([twin], board("1-fold-accents"))


@pytest.mark.parametrize("as_json", [True, False], ids=["the document of -j", "the lines"])
@pytest.mark.parametrize("moved", [False, True], ids=["a twin with no parent", "a twin under another parent"])
def test_a_twin_that_is_no_sub_issue_of_the_parent_any_more_is_not_reported_as_pushed(sync, isolated, tmp_path, moved, as_json):
    """Rules 875 and 891: an issue is taken off the board while its twin is no sub-issue of the parent issue any
    more: a colleague unlinked it, or moved it under another parent, since a sync run linked it, and that sync run
    is so recent that the look takes the twin as a sub-issue still, whatever the list says. The step that would
    unlink it asks for the parent of the twin, finds none or another, and sends nothing. It moves the sync base as
    a step that unlinked would, to out on both sides, and it is listed in no group of the report, in its lines and
    in the document of -j alike, since nothing was written: the last entry of the step in the sync log says in its
    answer that the twin was no sub-issue of the parent issue any more, and under which issue it was found where
    it has another parent. The twin stays where the colleague left it."""
    parent = hub(sync)
    other = sync.github.issue(NOTES, "Another parent")
    twin = sync.github.issue(WORK, "Fold accents", "Fold them.", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",))
    linked, _ = told(sync, tmp_path, True, DOUBT_SECONDS=600)
    assert linked is not None

    sync.github.unlink(twin)
    if moved:
        sync.github.sub_issue(other, twin)
    edited(store, {BOARD_FILE: board()})
    before = len(sync.github.requests())
    found, lines = told(sync, tmp_path, as_json, DOUBT_SECONDS=600)

    words = f"the twin was no sub-issue of the parent issue any more{f' but one of {other}' if moved else ''}, so nothing was sent"
    assert membership(linked) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    if found is not None:
        assert (membership(found), found["pushed"], found["pulled"], found["left"], found["failures"]) == (([], []), [], [], [{"local": "1-fold-accents", "github": twin}], [])
    else:
        assert lines[1:-2] == [f"  left its sync sets 1-fold-accents  {twin}"] and lines[-1] == "Nothing is left."
    assert steps_logged("take-out") == [("begun", None), ("done", words)]
    assert log_lines(sync, tmp_path, "take-out")[-1] == f"take-out  done  1-fold-accents  {twin}  projects: in to out  {parent}  {words}"
    assert [one.op for one in sent(sync, before, *LINKS)] == [ASK]
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(False, False)
    assert (sync.github.parent_of(twin), sync.github.sub_issues(parent), sf.file_at(store, BOARD_FILE)) == (other if moved else None, [], board())
    assert never_replaces(sync) and sync.github.unsent() == []


def test_the_file_status_marks_no_step_of_the_board_that_sent_nothing(sync, isolated, tmp_path):
    """Rules 756 and 891: the file STATUS of the folder of open items holds a line for each thing a sync run did. A
    step of the board that is done and sent nothing, since it found the twin as it was to leave it, did nothing:
    it gets no mark there, as it is in no list of the report, while the link that was sent is marked as a write of
    projects to GitHub."""
    parent = hub(sync)
    linked, sent_for = sync.github.issue(WORK, "Fold accents", status="Todo"), sync.github.issue(WORK, "Sort by date", status="Todo")
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=linked), "2-sort-by-date": issue("Sort by date", twin=sent_for)}, ("1-fold-accents", "2-sort-by-date"))
    # The first twin is a sub-issue of the parent issue already, and the first list of the sub-issues lacks it, as
    # one that GitHub lists some seconds late: the look plans its link, and the step finds the twin linked.
    with sync.github.changing() as held:
        held["issues"][linked]["parent"], held["issues"][linked]["linked"] = held["issues"][parent]["node_id"], 1
        held["late"] = {linked: 1}

    found = report(sync, tmp_path)

    assert membership(found) == ([{"local": "2-sort-by-date", "github": sent_for, "attribute": "projects", "from": False, "to": True}], [])
    assert steps_logged("put-in") == [("begun", None), ("done", "the twin was a sub-issue of the parent issue already, so nothing was sent"), ("begun", None), ("done", None)]
    assert (Path(found["folder"]) / "STATUS").read_text() == f"> 2-sort-by-date {sent_for} projects\n"
    assert [one.op for one in sent(sync, 0, *LINKS)] == [ASK, ASK, LINK]


def test_a_filter_that_passes_some_sub_issues_is_applied_by_the_sync_and_sends_nothing(sync, isolated, tmp_path):
    """Rules 667 and 873: the filters of the sync config apply to the sub-issues as they apply to the items of a
    GitHub Project: a sub-issue that the GitHub filter does not pass gets no local issue, and one that passes it
    does. The list of sub-issues takes no filter, so the request for it names none."""
    hub(sync)
    python, docs = child(sync, "In Python", labels=["Python"]), child(sync, "In the docs", labels=["docs"])
    more = '[project.github.filters]\nlabels = { any = ["python"] }\n'
    store = started(sync, isolated, {}, (), config=parent_config(more))

    found = report(sync, tmp_path)

    assert [one["github"] for one in found["created"]["local"]] == [python]
    assert sf.file_at(store, BOARD_FILE) == board("1-in-python")
    assert {json.dumps(one.query) for one in sent(sync, 0, LIST)} == {'{"per_page": "100"}'}
    assert docs not in json.dumps(found)


def test_a_sync_run_knows_what_it_linked_itself_without_waiting_for_the_list(sync, isolated, tmp_path):
    """Rule 875: a list of GitHub lags a write by seconds. A sync run that created a twin and linked it under the
    parent issue reads both sides again, and where the list of that look lacks the twin still, the twin is a
    sub-issue all the same: the issue stays on the board, and nothing is linked a second time."""
    parent = hub(sync)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    sync.github.lag_links(2)

    found = report(sync, tmp_path)

    made = f"{WORK}#2"
    assert (found["created"]["github"], membership(found)) == ([{"local": "1-fold-accents", "github": made, "where": WORK}], ([], []))
    assert len(sent(sync, 0, LIST)) >= 2 and [one.op for one in sent(sync, 0, LINK, UNLINK)] == [LINK]
    assert (sync.github.sub_issues(parent), sf.file_at(store, BOARD_FILE), found["status"]) == ([made], board("1-fold-accents"), 0)


KILLED = -9


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_link_that_was_cut_off_is_made_once(sync, isolated, tmp_path, when):
    """Rules 776 and 875: a sync run that stopped at the request which links a twin under the parent issue left its
    step open. The next sync run asks GitHub for the parent that the twin has now, and sends the link only where
    the twin is no sub-issue of the parent issue yet: so the twin is linked once, whether GitHub took the request
    before the stop or not, and the pair is committed as in on both sides."""
    parent = hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", "Fold them.", status="Todo")
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",))
    sync.github.cut(LINK, when)

    killed = run(sync, tmp_path, "-y")
    left = [(step[0]["step"], [entry["result"] for entry in step]) for step in syncdb.Db().open_steps(NAME)]
    before = len(sync.github.requests())
    found = report(sync, tmp_path)

    assert (killed.status, left) == (KILLED, [("put-in", ["begun"])])
    assert [one.op for one in sent(sync, before, *LINKS)] == ([ASK, ASK, LINK] if when == "before" else [ASK])
    assert membership(found) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(True, True)
    assert (sync.github.sub_issues(parent), syncdb.Db().open_steps(NAME), found["status"]) == ([twin], [], 0)


def test_an_open_link_that_the_plan_takes_up_is_listed_where_it_finds_the_twin_linked(sync, isolated, tmp_path):
    """Rules 776 and 891: a sync run stopped after GitHub took its link and before it read the answer, so its step
    is open. The next sync run cannot finish it before its plan, since its request for the parent of the twin gets
    no answer, so the plan takes the step up under its number. That step then finds the twin under the parent issue
    and sends nothing: but the request of the step itself may have made the link, as it did here, so the report
    lists the step as written and its last entry holds no answer, as for an open step that is finished before the
    plan. Only a step that sent no request of its own is listed in no group."""
    parent = hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", "Fold them.", status="Todo")
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",))
    sync.github.lag_links(9)
    sync.github.cut(LINK, "after")

    killed = run(sync, tmp_path, "-y")
    sync.github.refuse(ASK, 0, "", times=syncrun.TRIES)
    before = len(sync.github.requests())
    found = report(sync, tmp_path)

    assert (killed.status, sync.github.parent_of(twin)) == (KILLED, parent)
    assert [(one.op, one.status) for one in sent(sync, before, *LINKS)] == [(ASK, 0)] * syncrun.TRIES + [(ASK, 200)]
    assert membership(found) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert [(result, answer is None) for result, answer in steps_logged("put-in")] == [("begun", True), ("begun", False), ("done", True)]
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(True, True)
    assert (syncdb.Db().open_steps(NAME), found["status"], found["failures"]) == ([], 0, [])


def test_a_link_whose_answer_was_lost_is_listed_where_the_next_try_finds_the_twin_linked(sync, isolated, tmp_path, monkeypatch, capsys):
    """Rules 747 and 891: GitHub took the link of a step and its answer never came, so the step sends its request
    again: it asks for the parent of the twin first, finds the twin under the parent issue, and sends nothing more.
    The step wrote all the same, by its first request, so the report lists it as written and its last entry holds
    no answer: what a step found is its answer only where no request of that step can have made it so."""
    parent = hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", "Fold them.", status="Todo")
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",))
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    api = coduck_gh.api
    lost = []

    def losing(method, path, body=None, headers=None):
        answer = api(method, path, body, headers)
        if not lost and isinstance(body, dict) and "addSubIssue" in str(body.get("query")):
            lost.append(path)
            raise coduck_gh.Unreached("gh api got no answer: the connection was closed")
        return answer

    monkeypatch.setattr(coduck_gh, "api", losing)

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    said = capsys.readouterr()
    found = json.loads(said.out)
    assert (status, said.err, lost) == (0, "", ["graphql"])
    assert [one.op for one in sent(sync, 0, *LINKS)] == [ASK, LINK, ASK]
    assert membership(found) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert steps_logged("put-in") == [("begun", None), ("done", None)]
    assert (sync.github.sub_issues(parent), found["failures"], syncdb.Db().open_steps(NAME)) == ([twin], [], [])


def test_a_create_that_stopped_before_its_twin_was_linked_is_finished(sync, isolated, tmp_path):
    """Rules 774 and 875: a new twin is linked under the parent issue by a request of its own, once its twin field
    is written and before its pair is committed. A sync run that stopped before that request left its create open:
    the next sync run finishes it, links the twin, which has no parent, and commits the pair as in on both sides,
    so that no second twin is made."""
    parent = hub(sync)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    sync.github.cut(LINK, "before")

    killed = run(sync, tmp_path, "-y")
    found = report(sync, tmp_path)

    made = f"{WORK}#2"
    assert (killed.status, found["created"]["github"]) == (KILLED, [{"local": "1-fold-accents", "github": made, "where": WORK}])
    assert (sync.github.sub_issues(parent), sf.file_at(store, "issues/1-fold-accents.md"), [one.op for one in sent(sync, 0, "create")]) == ([made], issue("Fold accents", twin=made), ["create"])
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(True, True)
    assert (found["status"], found["failures"], syncdb.Db().open_steps(NAME)) == (0, [], [])


# ==== a pair in no sync set, the tag of the list, and what coduck gh sync list reads


def test_a_sub_issue_that_is_unlinked_takes_its_issue_off_the_board_also_where_the_filter_leaves_the_issue_out(sync, isolated, tmp_path):
    """Rule 881: a sub-issue that nobody took on arrives in the inbox, which the default filter of a sync config
    leaves out of its sync set. Its pair is merged all the same in whether it is in the project, since the sync run
    that made the issue put it onto the board: once a colleague unlinks the twin on GitHub, the look reads the twin
    by its number, since the list lacks it, and the plan takes the issue off the board, with its step and its line
    of the report, and the sync base then says out on both sides. The issue itself stays, nothing is written to
    GitHub, and the look after it sends the two conditional reads again. Linked again, the twin is in the sync set
    of GitHub and its issue is put back."""
    parent = hub(sync)
    twin = child(sync, "From work")
    store = started(sync, isolated, {}, ())
    report(sync, tmp_path)
    local = "1-from-work"
    on_the_board, as_made, before = sf.file_at(store, BOARD_FILE), sf.file_at(store, f"issues/{local}.md"), len(sync.github.requests())

    sync.github.unlink(twin)
    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path)
    off, held_pair, written_since = sf.file_at(store, BOARD_FILE), pair_of(local), [one.op for one in sent(sync, before) if one.method != "GET" and one.op != "statuses"]
    since = len(sync.github.requests())
    quiet = report(sync, tmp_path)
    looked = asked(sync, since)
    sync.github.sub_issue(parent, twin)
    back = report(sync, tmp_path)

    moved = {"local": local, "github": twin, "attribute": "projects"}
    assert (on_the_board, as_made) == (board(local), issue("From work", "inbox", twin=twin))
    assert [(one["step"], one["local"], one["github"], one["attribute"], one["from"], one["to"], one["where"]) for one in plan["steps"]] == [("take-out", local, twin, "projects", True, False, PROJECT)]
    assert membership(found) == ([], [moved | {"from": True, "to": False}])
    assert (off, sf.file_at(store, f"issues/{local}.md"), written_since) == (board(), as_made, [])
    assert held_pair is not None and held_pair.base[SLOT] == Base(False, False)
    assert twin in [one.address for one in sent(sync, before, "issue")]
    assert (membership(quiet), looked) == (([], []), [("user", 200), ("issue", 304), (LIST, 304)])
    assert membership(back) == ([], [moved | {"from": False, "to": True}])
    assert (sf.file_at(store, BOARD_FILE), found["status"], quiet["status"], back["status"]) == (board(local), 0, 0, 0)


@pytest.mark.parametrize("status", ["", "Todo"], ids=["an issue in the inbox", "an issue of the local sync set"])
def test_a_pair_whose_twin_was_unlinked_leaves_its_sync_sets_once(sync, isolated, tmp_path, status):
    """Rules 744 and 892: a sub-issue that a colleague unlinks on GitHub takes its issue off the board, and its pair
    is then in no sync set, which the sync run says once: its report prints one line, and its log holds one such
    step. So it is for an issue of the local sync set, whose pair leaves the sync sets once the issue is off the
    board, and so it is for an issue in the inbox, which the default filter leaves out: its pair left the sync sets
    with the unlink, before the step that takes the issue off the board, and that step, which rule 881 takes for a
    pair in no sync set, does not bring the pair back into one."""
    hub(sync)
    twin = child(sync, "From work", status=status) if status else child(sync, "From work")
    started(sync, isolated, {}, ())
    report(sync, tmp_path)
    local = "1-from-work"

    sync.github.unlink(twin)
    ran = run(sync, tmp_path, "-y")
    quiet = report(sync, tmp_path)

    assert (ran.status, ran.err, ran.out.split()[:2]) == (0, "", ["sync", "run"])
    steps = [(entry["step"], entry["result"]) for entry in syncdb.Db().log(NAME) if entry["run"] == int(ran.out.split()[2])]
    assert [line for line in ran.out.splitlines() if "left its sync sets" in line] == [f"  left its sync sets {local}  {twin}"]
    assert f"  pulled             {local}  {twin}  projects: in to out" in ran.out.splitlines()
    assert sorted(steps) == [("left", "done"), ("take-out", "begun"), ("take-out", "done")]
    assert (quiet["left"], membership(quiet), quiet["status"]) == ([], ([], []), 0)


@pytest.mark.parametrize("what", ["gone", "unread"])
def test_a_twin_in_no_sync_set_that_is_gone_or_cannot_be_read_changes_nothing(sync, isolated, tmp_path, what):
    """Rule 881: where the list of sub-issues lacks the twin of an issue in the inbox, and the read of that twin by
    its number says that it is gone or cannot be read, the look holds no answer about it: nothing is planned, the
    issue stays on the board, and the pair, which is in no sync set, leaves no open item."""
    hub(sync)
    twin = child(sync, "From work")
    store = started(sync, isolated, {}, ())
    report(sync, tmp_path)
    if what == "gone":
        sync.github.delete(twin)
    else:
        sync.github.unlink(twin)
        sync.github.refuse({"op": "issue", "address": twin}, 404, "Not Found", times=9)

    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path)

    assert (plan["steps"], plan["open_items"]) == ([], [])
    assert (membership(found), found["open_items"], found["failures"], found["status"]) == (([], []), [], [], 0)
    assert sf.file_at(store, BOARD_FILE) == board("1-from-work")


def test_an_issue_in_the_inbox_on_the_board_whose_twin_was_never_a_sub_issue_is_not_linked(sync, isolated, tmp_path):
    """Rule 881: nothing is taken on that was not in. An issue outside the local sync set that stands on the board,
    with a twin that is no sub-issue of the parent issue and no sync base of projects, is not linked: its pair is in
    no sync set, and a pair that the sync never had in the project is not merged."""
    parent = hub(sync)
    twin = sync.github.issue(WORK, "Crash on paste")
    store = started(sync, isolated, {"1-crash-on-paste": issue("Crash on paste", "inbox", twin=twin)}, ("1-crash-on-paste",))

    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    assert (membership(found), membership(again), sent(sync, 0, *LINKS)) == (([], []), ([], []), [])
    assert (sync.github.sub_issues(parent), sf.file_at(store, BOARD_FILE), again["status"]) == ([], board("1-crash-on-paste"), 0)


def test_the_tag_of_the_list_is_sent_only_while_the_database_holds_every_issue_of_it(sync, isolated, tmp_path):
    """Rule 874: an answer of not modified is read from what the database holds of the issues that the list last
    named. The database forgets an issue that a read by its number found moved, gone or unreadable, while the list
    and its tag stay as they were. The next look then sends the list with no tag, so that it is answered anew and
    names every sub-issue, and the board stays as it is: with the tag, the answer of not modified would be read
    without the forgotten issue, and its local issue taken off the board. The look after it sends the tag again."""
    hub(sync)
    first, second = child(sync, "First", status="Todo"), child(sync, "Second", status="Todo")
    store = started(sync, isolated, {}, ())
    report(sync, tmp_path)
    report(sync, tmp_path)
    syncrun.forget(syncdb.Db(), first)
    before = len(sync.github.requests())

    plan = planned(sync, tmp_path)
    listed = sent(sync, before, LIST)
    found = report(sync, tmp_path)
    before = len(sync.github.requests())
    report(sync, tmp_path)

    assert [(one.status, "if-none-match" in one.headers) for one in listed] == [(200, False)]
    assert (plan["steps"], sorted(one["github"] for one in plan["sets"]["gh"])) == ([], [first, second])
    assert (membership(found), sf.file_at(store, BOARD_FILE), found["status"]) == (([], []), board("1-first", "2-second"), 0)
    assert [(one.status, "if-none-match" in one.headers) for one in sent(sync, before, LIST)] == [(304, True)]


def test_new_refuses_a_parent_issue_in_a_repository_where_the_login_may_not_write_issues(sync, isolated, tmp_path):
    """Rules 874 and 718: the login of gh may write issues in the repository of the parent issue, also where the
    sync config creates twins in another repository. A parent issue in a repository that the login may only read is
    refused in the words of new, and nothing is registered."""
    sync.github.repo(WORK, permission="read")
    sync.github.repo(NOTES)
    parent = sync.github.issue(WORK, TITLE, BRIEF)
    seeded(isolated, {}, (), project=board(twin=None))

    ran = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, parent_config(create_in=NOTES)))

    assert sf.outcome(ran) == (1, "", f"coduck: {gh.LOGIN}, the login of gh, may not write issues in the repository {WORK}: the GitHub sync needs the right to push there or to triage its issues\n")
    assert (parent, [row["name"] for row in syncdb.Db().configs()]) == (PARENT, [])


def test_list_with_an_issue_reads_the_sub_issues_as_the_list_last_named_them(sync, isolated, tmp_path):
    """Rules 722 and 874: coduck gh sync list ISSUE works out the sets of a project sync with a parent issue from
    the sub-issues that its list last named, which the database keeps for the sync config, and not from what the
    database holds of the projects of an issue, which a sync run of another sync config that keeps the issue writes
    over with its own. A sub-issue in a repository that a product sync of the same state repository syncs is in a
    set of both, and so is its local issue; the parent issue, the twin of the project, is in no set."""
    hub(sync)
    twin = child(sync, "From notes", repo=NOTES, status="Todo")
    started(sync, isolated, {}, ())
    sync.registered("notes", gs.coduck_config(product=ONE, repo=NOTES))
    report(sync, tmp_path)
    report(sync, tmp_path, name="notes")

    def sets_of(named: str) -> dict[str, list[str]]:
        ran = sync.run(tmp_path, "gh", "sync", "list", "-j", named)
        assert ran.status == 0, (ran.status, ran.out, ran.err)
        return {one["name"]: one["sets"] for one in json.loads(ran.out)["configs"]}

    assert sets_of(twin) == {NAME: ["gh"], "notes": ["gh"]}
    assert sets_of("1-from-notes") == {NAME: ["local", "paired"], "notes": ["local", "paired"]}
    assert sets_of(PARENT) == {}


@pytest.mark.parametrize("other", ["able", "work"])
def test_list_with_an_issue_reads_the_store_anew_for_a_project_sync_with_a_parent_issue(sync, isolated, tmp_path, other):
    """Rules 722 and 879: coduck gh sync list ISSUE reads the local issue store once for the sync configs of a state
    repository that name no parent issue, and anew for a project sync with a parent issue, whose read holds its
    project as a local issue. So a product sync of the repository of the parent issue is worked out with its own
    local issues, among which that project is none, and with the project as one that another sync config pairs:
    the parent issue is in no set of it, whichever of the two sync configs comes first by its name. A sub-issue of
    that repository is in a set of both."""
    hub(sync)
    twin = child(sync, "Fold accents", status="Todo")
    started(sync, isolated, {}, ())
    sync.registered(other, gs.coduck_config(product=ONE, repo=WORK))
    report(sync, tmp_path)
    report(sync, tmp_path, name=other)

    def sets_of(named: str) -> dict[str, list[str]]:
        ran = sync.run(tmp_path, "gh", "sync", "list", "-j", named)
        assert ran.status == 0, (ran.status, ran.out, ran.err)
        return {one["name"]: one["sets"] for one in json.loads(ran.out)["configs"]}

    assert sets_of(PARENT) == {}
    assert sets_of(twin) == {NAME: ["gh"], other: ["gh"]}
    assert sets_of("1-fold-accents") == {NAME: ["local", "paired"], other: ["local", "paired"]}


def test_a_sync_run_right_after_another_takes_what_that_one_linked_as_made(sync, isolated, tmp_path):
    """Rule 875: a list of GitHub shows a write only some seconds later, and the database keeps what a sync run
    linked under the parent issue or unlinked, with the time. A sync run that starts within the seconds of doubt
    after the one that linked a new twin, while the list of sub-issues lacks that twin still, takes the twin as a
    sub-issue all the same: the issue stays on the board, and nothing is linked a second time. Once those seconds
    are over the list is read as GitHub gives it."""
    parent = hub(sync)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    sync.github.lag_links(9)

    def going(seconds: int) -> dict:
        done = subprocess.run(gh.syncing("gh", "sync", "run", "-j", "-y", NAME, DOUBT_SECONDS=seconds), cwd=tmp_path, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
        assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)

    first, second = going(600), going(600)
    kept = sf.file_at(store, BOARD_FILE)
    later = going(0)

    made = f"{WORK}#2"
    assert (first["created"]["github"], membership(first), membership(second), kept) == ([{"local": "1-fold-accents", "github": made, "where": WORK}], ([], []), ([], []), board("1-fold-accents"))
    assert membership(later) == ([], [{"local": "1-fold-accents", "github": made, "attribute": "projects", "from": True, "to": False}])
    assert (sync.github.sub_issues(parent), [one.op for one in sent(sync, 0, LINK, UNLINK)]) == ([made], [LINK])


# ==== what the database keeps for a parent issue, in another form than this version writes


def kept_as(source: str, said: str, tag: str | None = None, **named: str) -> None:
    """Leaves a row of the table reads for the sync config of the tests as another version may have written it: the
    text given in the place of a time, in which each name given stands for its address."""
    for name, address in named.items():
        said = said.replace(name, address)
    syncdb.Db().keep_read(NAME, source, said, tag)


A_TIME = "2026-12-20T10:00:00Z"


@pytest.mark.parametrize("said", [A_TIME, "7", '{"FIRST": true}', "[7]"])
def test_a_list_of_sub_issues_kept_in_another_form_is_read_anew(sync, isolated, tmp_path, said):
    """Rules 874 and 894: the database stays in format 1, so the versions that share it share what it keeps of the
    list of sub-issues. Where that is in another form than this version writes, as the time that other rows of
    the table hold, a value of another kind or a list of something else, the look reads it as nothing kept: it
    sends the list with no tag, which is answered anew and names every sub-issue, so the board stays as it is. The
    sync run keeps the list in the form of this version, and the look after it sends the tag again."""
    hub(sync)
    first, second = child(sync, "First", status="Todo"), child(sync, "Second", status="Todo")
    store = started(sync, isolated, {}, ())
    report(sync, tmp_path)
    report(sync, tmp_path)
    source = syncrun.sub_issues_of(PARENT)
    written = syncdb.Db().read_of(NAME, source)
    kept_as(source, said, written[1], FIRST=first)
    before = len(sync.github.requests())

    plan = planned(sync, tmp_path)
    listed = sent(sync, before, LIST)
    found = report(sync, tmp_path)
    anew = syncdb.Db().read_of(NAME, source)
    before = len(sync.github.requests())
    report(sync, tmp_path)

    assert [(one.status, "if-none-match" in one.headers) for one in listed] == [(200, False)]
    assert (plan["steps"], sorted(one["github"] for one in plan["sets"]["gh"])) == ([], [first, second])
    assert (membership(found), sf.file_at(store, BOARD_FILE), found["status"]) == (([], []), board("1-first", "2-second"), 0)
    assert written == (json.dumps([first, second]), written[1]) and anew == written
    assert [(one.status, "if-none-match" in one.headers) for one in sent(sync, before, LIST)] == [(304, True)]


@pytest.mark.parametrize("said", [A_TIME, "7", '{"TWIN": true}', "[7]"])
def test_list_with_an_issue_reads_a_list_of_sub_issues_kept_in_another_form_as_none(sync, isolated, tmp_path, said):
    """Rules 722, 874 and 894: coduck gh sync list ISSUE sends no request and takes the sub-issues from what the
    database keeps of their list. Where that is in another form than this version writes, it names no sub-issue:
    the command ends with 0 all the same, a sub-issue is in no set of GitHub of the sync config, and its local
    issue, which stands on the board, stays in the local sync set. After the next sync run, which keeps the list
    anew, the sets are what they were."""
    hub(sync)
    twin = child(sync, "From work", status="Todo")
    started(sync, isolated, {}, ())
    report(sync, tmp_path)

    def sets_of(named: str) -> dict[str, list[str]]:
        ran = sync.run(tmp_path, "gh", "sync", "list", "-j", named)
        assert (ran.status, ran.err) == (0, ""), (ran.status, ran.out, ran.err)
        return {one["name"]: one["sets"] for one in json.loads(ran.out)["configs"]}

    before = (sets_of(twin), sets_of("1-from-work"))
    kept_as(syncrun.sub_issues_of(PARENT), said, TWIN=twin)
    asked = len(sync.github.requests())
    other = (sets_of(twin), sets_of("1-from-work"))
    sent_by_list = sent(sync, asked)
    report(sync, tmp_path)

    assert before == ({NAME: ["gh"]}, {NAME: ["local", "paired"]})
    assert (other, sent_by_list) == (({}, {NAME: ["local", "paired"]}), [])
    assert (sets_of(twin), sets_of("1-from-work")) == before


@pytest.mark.parametrize("said", [A_TIME, '["TWIN"]', '{"TWIN": true}', '{"TWIN": [true]}', '{"TWIN": [true, "now"]}'])
def test_links_kept_in_another_form_are_read_as_none_and_written_anew(sync, isolated, tmp_path, said):
    """Rules 875 and 894: what the database keeps of the links that the sync runs made lately is read as nothing
    kept where it is in another form than this version writes: a value of another kind, or an entry that is no
    pair of whether the issue is a sub-issue and a time. The look then takes the list as GitHub gives it, so the
    twin of an issue on the board that the list lacks is linked, and that write keeps the links in the form of
    this version."""
    parent = hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", "Fold them.", status="Todo")
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="Fold them.", twin=twin)}, ("1-fold-accents",))
    source = syncrun.linked_under(PARENT)
    kept_as(source, said, TWIN=twin)

    found, _ = told(sync, tmp_path, True, DOUBT_SECONDS=600)

    anew = json.loads(syncdb.Db().read_of(NAME, source)[0] or "null")
    assert found is not None and membership(found) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert ([one.op for one in sent(sync, 0, *LINKS)], sync.github.sub_issues(parent)) == ([ASK, LINK], [twin])
    assert (list(anew), anew[twin][0], type(anew[twin][1])) == ([twin], True, float)


def test_a_link_kept_with_a_time_ahead_of_the_clock_is_not_taken(sync, isolated, tmp_path):
    """Rule 875: a look takes what the sync runs linked in the last seconds of doubt as made, whatever the list
    says. A link that the database keeps with a time ahead of the clock, as one written before the clock of the
    machine was set back, is none of those seconds: it would be taken until the clock caught up with it. Here the
    database says that the twin was linked a day from now, a colleague unlinked the twin, and the list of
    sub-issues lacks it: the look reads the list as GitHub gives it, and the sync run takes the issue off the
    board."""
    hub(sync)
    twin = child(sync, "From work", status="Todo")
    store = started(sync, isolated, {}, ())
    report(sync, tmp_path)
    sync.github.unlink(twin)
    kept_as(syncrun.linked_under(PARENT), json.dumps({twin: [True, time.time() + 86400]}))

    found, _ = told(sync, tmp_path, True, DOUBT_SECONDS=600)

    assert found is not None and membership(found) == ([], [{"local": "1-from-work", "github": twin, "attribute": "projects", "from": True, "to": False}])
    assert (sf.file_at(store, BOARD_FILE), sent(sync, 0, LINK, UNLINK), found["status"]) == (board(), [], 0)


@pytest.mark.parametrize("said", [A_TIME, '["TWIN"]', '{"TWIN": "OTHER"}', '{"TWIN": ["OTHER"]}', '{"TWIN": [7, null]}'])
def test_parents_kept_in_another_form_are_read_as_none_and_written_anew(sync, isolated, tmp_path, said):
    """Rules 890 and 894: what the database keeps of the parents of the twins beside the list is read as nothing
    kept where it is in another form than this version writes. The look then holds no parent for the tag of the
    twin of a failure, so it reads that twin with no tag: the answer names the parent that the failure names, the
    failure stays with no request about the parent, and the sync run keeps the parents in the form of this
    version, after which the look is the quiet one, the twin answered as not modified."""
    _, other, twin = another_parent(sync, isolated)
    report(sync, tmp_path, status=(3,))
    report(sync, tmp_path, status=(3,))
    source = syncrun.parents_beside(PARENT)
    written = syncdb.Db().read_of(NAME, source)[0]
    kept_as(source, said, TWIN=twin, OTHER=other)

    before = len(sync.github.requests())
    found = report(sync, tmp_path, status=(3,))
    read = came(sync, before)
    anew = syncdb.Db().read_of(NAME, source)[0]
    before = len(sync.github.requests())
    report(sync, tmp_path, status=(3,))

    quiet = [("user", None, 200), ("issue", PARENT, 304), (LIST, PARENT, 304), ("issue", twin, 304)]
    assert read == [*quiet[:3], ("issue", twin, 200)]
    assert (found["failures"], [(one["kind"], one["attribute"]) for one in found["open_items"]]) == ([], [("failure", "projects")])
    assert kept_failures() == [("1-fold-accents", SLOT, True, {"parent": other})]
    assert written is not None and json.loads(written)[twin][0] == other and anew == written
    assert came(sync, before) == quiet
