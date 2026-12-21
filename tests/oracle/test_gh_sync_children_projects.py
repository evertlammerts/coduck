"""Rules 901 and 907: the children of an issue in a project sync. The pairs of a project sync are the issues on the
board of its project, so the children are synced between them: with a GitHub Project between the items, and a child
of a board issue that does not stand on the board itself is not reached, since a relation never brings an issue
into a sync set. In a project sync with a parent issue, an issue on the board stays a direct sub-issue of the parent
issue whatever its local relations say: the parent issue reads as outside, the relation to another issue of the
board stays local, and each report names it among the local parents that are left alone.

Each command runs in the child Python of tests/ghsyncfixtures.py with no pause after a write, against the stand-in
for GitHub of tests/ghapi.py. No test reaches GitHub. The product sync is held in
tests/oracle/test_gh_sync_children.py and the plan in tests/oracle/test_gh_sync_children_plan.py."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
from coduck import syncdb
from coduck.syncvalues import Base
from conftest import Result

NAME = "rewrite"
WORK = gs.REPO
ONE = gs.PRODUCT
STORE = "coduck:default"
PROJECT, SPEC = "1-the-split-view", "orgs/acme/projects/7"
BOARD_FILE = f"projects/{PROJECT}.md"
TITLE, BRIEF = "The split view", "Two panes, side by side."
CHILDREN = '[sync]\nrelations = ["children"]\n'
SLOT = f"parent {NAME}"
# What the stand-in takes the requests of sub-issues for: the parents of the twins of a look, the parent of one
# issue, which a step asks for, and the two writes.
LOOK, ASK, LINK, UNLINK = "parents", "parent", "add-sub-issue", "remove-sub-issue"
STEPS = (ASK, LINK, UNLINK)
# The local issues of the tests, by their names, with the titles they and their twins have.
P, C, X, D = "1-the-list", "2-the-height", "3-the-width", "4-the-depth"
TITLES = {P: "The list", C: "The height", X: "The width", D: "The depth"}


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def local(name: str, twin: str | None = None, children: tuple[str, ...] | list[str] = ()) -> str:
    """The file of the local issue of the name, with its title, its children and its twin."""
    return sf.issue(TITLES[name], product=ONE, state="todo", children=list(children), twin=twin)


def board(*names: str, twin: str) -> str:
    """The file of the project of the tests, with the issues given on its board and the twin given, which a first
    sync run of a project sync would write (rule 876)."""
    return sf.project(TITLE, product=ONE, twin=twin, issues=list(names), text=BRIEF)


def seeded(isolated, issues: dict[str, str], on_board: tuple[str, ...], twin: str) -> Path:
    sf.seed(isolated, {f"products/{ONE}.md": sf.product("Work"), BOARD_FILE: board(*on_board, twin=twin)} | {f"issues/{name}.md": text for name, text in issues.items()})
    return sf.state_path(isolated)


def edited(store: Path, files: dict[str, str]) -> None:
    """Changes files of the state repository as a person does, by one commit on main."""
    sf.hand_commit(store, files, when=None)


def report(sync: gs.Sync, cwd: Path, status: tuple[int, ...] = (0,)) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran: Result = sync.run(cwd, "gh", "sync", "run", "-j", "-y", NAME, timeout=120)
    assert ran.status in status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def sent(sync: gs.Sync, since: int, *ops: str) -> list[gh.Request]:
    return [one for one in sync.github.requests()[since:] if not ops or one.op in ops]


def variables(request: gh.Request) -> dict:
    assert isinstance(request.body, dict)
    return request.body["variables"]


def node(sync: gs.Sync, address: str) -> str:
    return sync.github.state_of(address)["node_id"]


def steps_sent(sync: gs.Sync, since: int) -> list[tuple[str, dict]]:
    return [(one.op, variables(one)) for one in sent(sync, since, *STEPS)]


def of_parent(found: dict) -> tuple[list[dict], list[dict]]:
    return [one for one in found["pushed"] if one["attribute"] == "parent"], [one for one in found["pulled"] if one["attribute"] == "parent"]


def of_board(found: dict) -> tuple[list[dict], list[dict]]:
    return [one for one in found["pushed"] if one["attribute"] == "projects"], [one for one in found["pulled"] if one["attribute"] == "projects"]


def written(child: str, twin: str, before: object, after: object, attribute: str = "parent") -> dict:
    return {"local": child, "github": twin, "attribute": attribute, "from": before, "to": after}


def base_of(name: str) -> Base | None:
    pair = next((one for one in syncdb.Db().pairs(STORE) if one.local == name), None)
    return None if pair is None else pair.base.get(SLOT)


def children_of(store: Path, name: str) -> list[str]:
    """The children that the file of a local issue holds, in their order, as the lines of the list in its header."""
    lines = sf.file_at(store, f"issues/{name}.md").splitlines()
    if "children:" not in lines:
        return []
    listed = []
    for line in lines[lines.index("children:") + 1 :]:
        if not line.startswith("  - "):
            break
        listed.append(line.removeprefix("  - "))
    return listed


# ==== a project sync with a GitHub Project


def test_with_a_github_project_the_children_are_synced_between_the_issues_on_the_board(sync, isolated, tmp_path):
    """Rules 901 and 907: the pairs of a project sync are the issues on the board. A child of a board issue that
    stands on the board itself has its twin linked under the twin of that issue, both items of the GitHub Project;
    a child that does not stand on the board is not reached, though it has a twin: nothing is linked for it, it
    gets no item, and it is no local parent left alone either, since it is no pair of the sync config. A twin that
    is unlinked on GitHub takes the local issue out of the children, and the child that is no pair stays in them."""
    sync.github.repo(WORK)
    sync.github.project(SPEC, "The split view")
    p, c, x = (sync.github.issue(WORK, TITLES[name], status="Todo") for name in (P, C, X))
    for address in (p, c):
        sync.github.item(SPEC, address)
    store = seeded(isolated, {P: local(P, p), C: local(C, c), X: local(X, x)}, (P, C), SPEC)
    sync.registered(NAME, f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n\n{CHILDREN}')
    first = report(sync, tmp_path)

    edited(store, {f"issues/{P}.md": local(P, p, [C, X])})
    before = len(sync.github.requests())
    linked = report(sync, tmp_path)
    for_link = (steps_sent(sync, before), [variables(one) for one in sent(sync, before, LOOK)], sync.github.sub_issues(p), sync.github.parent_of(x))
    sync.github.unlink(c)
    unlinked = report(sync, tmp_path)

    assert (of_parent(first), [base_of(name) for name in (P, C, X)]) == (([], []), [Base(None, None), Base(None, None), None])
    assert of_parent(linked) == ([written(C, c, None, p)], [])
    assert for_link == ([(ASK, {"issue": node(sync, c)}), (LINK, {"parent": node(sync, p), "child": node(sync, c)})], [{"ids": [node(sync, p), node(sync, c)]}] * 2, [c], None)
    assert (of_parent(unlinked), children_of(store, P), base_of(C)) == (([], [written(C, c, P, None)]), [X], Base(None, None))
    assert [(one["local_parents"], one["failures"], one["open_items"], one["status"], of_board(one)) for one in (first, linked, unlinked)] == [([], [], [], 0, ([], []))] * 3
    assert ([item["content"] for item in sync.github.items_of(SPEC)], sf.file_at(store, BOARD_FILE)) == ([p, c], board(P, C, twin=SPEC))
    assert sync.github.unsent() == []


# ==== a project sync with a parent issue


def parent_sync(sync: gs.Sync, isolated, issues: dict[str, tuple[str | None, list[str]]], on_board: tuple[str, ...], under: tuple[str, ...], relations: str = CHILDREN) -> tuple[Path, str, dict[str, str]]:
    """A project sync of the project of the tests with a parent issue, which syncs the children, or the relations
    given: the parent issue with the title and the text of the project, a twin for each local issue that is given
    one, those named in `under` as sub-issues of the parent issue, and the local issues with their children;
    answers the state repository, the parent issue and the twins."""
    sync.github.repo(WORK)
    parent = sync.github.issue(WORK, TITLE, BRIEF)
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo") for name, (twin, _) in issues.items() if twin is not None}
    for name in under:
        sync.github.sub_issue(parent, twins[name])
    store = seeded(isolated, {name: local(name, twins.get(name), children) for name, (_, children) in issues.items()}, on_board, parent)
    sync.registered(NAME, f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nparent = "{parent}"\n\n{relations}')
    return store, parent, twins


def test_an_issue_on_the_board_stays_a_direct_sub_issue_of_the_parent_issue_whatever_its_local_relations_say(sync, isolated, tmp_path):
    """Rule 907: in a project sync with a parent issue, an issue on the board that is locally also a child of
    another board issue stays a direct sub-issue of the parent issue on GitHub: the parent issue reads as outside,
    no step asks for the parent of the twin or links it, and the local relation stays local. Each report names it
    among the local parents that are left alone, at every sync run, and it is no failure and no open item: the
    sync run ends with 0."""
    store, parent, twins = parent_sync(sync, isolated, {P: ("", []), C: ("", []), X: ("", [])}, (P, C, X), (P, C, X))
    p, c, x = (twins[name] for name in (P, C, X))
    first = report(sync, tmp_path)
    edited(store, {f"issues/{P}.md": local(P, p, [C, X])})
    before = len(sync.github.requests())

    found = report(sync, tmp_path)
    again = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME)

    left = [{"local": C, "github": c, "parent": P}, {"local": X, "github": x, "parent": P}]
    assert (first["local_parents"], of_parent(first), [base_of(name) for name in (P, C, X)]) == ([], ([], []), [Base(None, None)] * 3)
    assert (found["local_parents"], of_parent(found), of_board(found), found["failures"], found["open_items"], found["status"]) == (left, ([], []), ([], []), [], [], 0)
    assert (again.status, [line for line in again.out.splitlines() if line.startswith("  ")], again.out.splitlines()[-1]) == (0, [f"  parent left local  {C}  {c}  {P}", f"  parent left local  {X}  {x}  {P}"], "Nothing is left.")
    assert (steps_sent(sync, before), sync.github.sub_issues(parent), sync.github.sub_issues(p)) == ([], [p, c, x], [])
    assert (children_of(store, P), sf.file_at(store, BOARD_FILE), [base_of(name) for name in (C, X)]) == ([C, X], board(P, C, X, twin=parent), [Base(None, None)] * 2)
    assert [variables(one) for one in sent(sync, before, LOOK)][:1] == [{"ids": [node(sync, twins[name]) for name in (P, C, X)]}]
    assert sync.github.unsent() == []


def test_a_new_twin_of_a_board_issue_is_linked_under_the_parent_issue_and_not_under_the_twin_of_its_local_parent(sync, isolated, tmp_path):
    """Rule 907: a local issue on the board that is a child of another board issue and has no twin yet gets one,
    which is linked under the parent issue, as every new twin of the board is. Its local relation stays local and
    is named, also in the round that follows the create, and the sync run ends with 0."""
    store, parent, twins = parent_sync(sync, isolated, {P: ("", [D]), D: (None, [])}, (P, D), (P,))
    p = twins[P]

    found = report(sync, tmp_path)

    d = found["created"]["github"][0]["github"]
    assert [(one["local"], one["where"]) for one in found["created"]["github"]] == [(D, WORK)]
    assert (found["local_parents"], of_parent(found), found["failures"], found["open_items"], found["status"]) == ([{"local": D, "github": d, "parent": P}], ([], []), [], [], 0)
    assert (sync.github.parent_of(d), sync.github.sub_issues(parent), sync.github.sub_issues(p)) == (parent, [p, d], [])
    assert [(one.op, variables(one)) for one in sent(sync, 0, LINK, UNLINK)] == [(LINK, {"parent": node(sync, parent), "child": node(sync, d)})]
    assert children_of(store, P) == [D]


def made_by_the_sync(sync: gs.Sync, isolated, tmp_path: Path, status: str | None) -> tuple[Path, str, str, str]:
    """A project sync with a parent issue that syncs the children, whose board the sync made itself: the parent
    issue with two direct sub-issues, each with the issue status given or with none, and a project with an empty
    board, so that the first sync run, which is made here, makes a local issue for each sub-issue and puts it onto
    the board. A sub-issue with no issue status arrives in the inbox, which the default local filter leaves out of
    the local sync set, so its pair is in a sync set only while its twin is a direct sub-issue; one with Todo
    arrives in todo, in the local sync set while it stands on the board. Answers the state repository, the parent
    issue and the two twins, those of the local issues P and C."""
    sync.github.repo(WORK)
    parent = sync.github.issue(WORK, TITLE, BRIEF)
    p, c = (sync.github.issue(WORK, TITLES[name], status=status) for name in (P, C))
    for twin in (p, c):
        sync.github.sub_issue(parent, twin)
    store = seeded(isolated, {}, (), parent)
    sync.registered(NAME, f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nparent = "{parent}"\n\n{CHILDREN}')
    made = report(sync, tmp_path)
    state = "todo" if status else "inbox"
    assert [(one["local"], one["github"]) for one in made["created"]["local"]] == [(P, p), (C, c)]
    assert [sf.file_at(store, f"issues/{name}.md") for name in (P, C)] == [sf.issue(TITLES[name], product=ONE, state=state, twin=twin) for name, twin in ((P, p), (C, c))]
    assert (sf.file_at(store, BOARD_FILE), [base_of(name) for name in (P, C)]) == (board(P, C, twin=parent), [Base(None, None)] * 2)
    return store, parent, p, c


def planned(sync: gs.Sync, cwd: Path) -> dict:
    """The document of the plan of a sync run, which writes nothing."""
    ran = sync.run(cwd, "gh", "sync", "plan", "-j", NAME)
    assert ran.status == 0, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def steps_of(plan: dict) -> list[tuple]:
    return [(one["step"], one["local"], one["github"], one["attribute"], one["from"], one["to"], one["where"]) for one in plan["steps"]]


def in_a_set(plan: dict, *named: str) -> list[str]:
    """The sets of a plan that hold one of the issues named, a local issue by its key and an issue on GitHub by its
    address."""
    return [name for name, held in plan["sets"].items() if any(value in named for one in held for value in one.values())]


@pytest.mark.parametrize("status", [None, "Todo"], ids=["issues in the inbox, as a sync run makes them", "issues of the local sync set"])
def test_a_sub_issue_that_a_colleague_moved_below_another_leaves_the_board_and_stays_a_child(sync, isolated, tmp_path, status):
    """Rule 907: only a link is kept back for an issue on the board. A twin that a colleague moved from the parent
    issue under the twin of another board issue, by an unlink and a link, is no direct sub-issue any more: the list
    of the sub-issues lacks it, the look reads it by its number, the merge of `projects` takes its local issue off
    the board, and the merge of `parent` makes it a child of that issue locally, where it is none yet. So it is for
    an issue of the local sync set and for one in the inbox, as a sync run makes the issue of a sub-issue that
    nobody took on: the pair of such an issue left the sync sets with the unlink, and its parent is merged all the
    same in the plan that takes it off the board, for which the look names its twin in the request for the parents
    that it sends anyway, and sends no request more. A second sync run writes nothing, asks about that twin no
    more, and holds the issue and its twin in none of its sets."""
    store, parent, p, c = made_by_the_sync(sync, isolated, tmp_path, status)
    sync.github.unlink(c)
    sync.github.sub_issue(p, c)
    plan = planned(sync, tmp_path)
    before = len(sync.github.requests())

    moved = report(sync, tmp_path)
    of_move = sent(sync, before)
    later = report(sync, tmp_path)
    of_later = sent(sync, before + len(of_move))
    after = planned(sync, tmp_path)

    both, one = {"ids": [node(sync, p), node(sync, c)]}, {"ids": [node(sync, p)]}
    assert (steps_of(plan), plan["open_items"]) == ([("take-out", C, c, "projects", True, False, PROJECT), ("add-child", C, c, "parent", None, P, P)], [])
    assert of_board(moved) == ([], [written(C, c, True, False, "projects")])
    assert of_parent(moved) == ([], [written(C, c, None, P)])
    assert [(asked.op, asked.address) for asked in of_move] == [("user", None), ("issue", parent), ("sub-issues", parent), ("issue", c), (LOOK, None), ("issue", parent), ("sub-issues", parent), (LOOK, None)]
    assert [variables(asked) for asked in of_move if asked.op == LOOK] == [both, one]
    assert (children_of(store, P), sf.file_at(store, BOARD_FILE), sync.github.parent_of(c), base_of(C)) == ([C], board(P, twin=parent), p, Base(P, p))
    assert (moved["status"], moved["failures"], moved["local_parents"], moved["left"]) == (0, [], [], [{"local": C, "github": c}])
    assert (later["status"], later["pushed"], later["pulled"], later["left"], later["local_parents"]) == (0, [], [], [], [])
    assert ([(asked.op, asked.address, asked.status) for asked in of_later[:-1]], variables(of_later[-1])) == ([("user", None, 200), ("issue", parent, 304), ("sub-issues", parent, 304)], one)
    assert (steps_of(after), in_a_set(after, C, c), children_of(store, P), sf.file_at(store, BOARD_FILE)) == ([], [], [C], board(P, twin=parent))


@pytest.mark.parametrize("off_the_board", [False, True], ids=["an issue with no local issue", "the twin of a local issue that stands off the board"])
def test_a_sub_issue_that_a_colleague_moved_below_an_issue_outside_the_pairs_leaves_the_board_and_is_a_child_of_nothing(sync, isolated, tmp_path, off_the_board):
    """Rules 901 and 907: a parent that is the twin of no pair of the sync config is outside, also for a twin that
    leaves the board. A twin of an issue in the inbox that a colleague moved from the parent issue under an issue
    which is no direct sub-issue of it, one that has no local issue or the twin of a local issue that stands off
    the board, takes its local issue off the board, and that issue becomes a child of nothing: no step of a parent
    is planned or sent, no failure and no open item is left, and the sync base of its parent stays that of no
    parent. The sync run after it writes nothing."""
    store, parent, p, c = made_by_the_sync(sync, isolated, tmp_path, None)
    outside = sync.github.issue(WORK, TITLES[X], status="Todo")
    if off_the_board:
        edited(store, {f"issues/{X}.md": local(X, outside)})
    sync.github.unlink(c)
    sync.github.sub_issue(outside, c)
    plan = planned(sync, tmp_path)
    before = len(sync.github.requests())

    moved = report(sync, tmp_path)
    of_move = sent(sync, before)
    later = report(sync, tmp_path)
    after = planned(sync, tmp_path)

    assert ([one for one in steps_of(plan) if one[0] != "found"], plan["open_items"]) == ([("take-out", C, c, "projects", True, False, PROJECT)], [])
    assert (of_board(moved), of_parent(moved)) == (([], [written(C, c, True, False, "projects")]), ([], []))
    assert (moved["failures"], moved["open_items"], moved["local_parents"], moved["left"], moved["status"]) == ([], [], [], [{"local": C, "github": c}], 0)
    assert ([variables(one) for one in of_move if one.op == LOOK][:1], [one.op for one in of_move if one.op in STEPS]) == ([{"ids": [node(sync, p), node(sync, c)]}], [])
    assert (children_of(store, P), children_of(store, X) if off_the_board else [], sf.file_at(store, BOARD_FILE), sync.github.parent_of(c), base_of(C)) == ([], [], board(P, twin=parent), outside, Base(None, None))
    assert (later["status"], later["pushed"], later["pulled"], later["left"], later["local_parents"], later["failures"]) == (0, [], [], [], [], [])
    assert (steps_of(after), in_a_set(after, C, c), syncdb.Db().failures(STORE)) == ([], [], [])


def test_an_issue_that_a_sync_run_puts_onto_the_board_stays_a_direct_sub_issue_of_the_parent_issue(sync, isolated, tmp_path):
    """Rule 907: whether an issue is one of the board is read from the board that the plan leaves. A local issue off
    the board that is a child of a board issue, and whose twin a colleague made a sub-issue of the parent issue, is
    put onto the board; its twin stays a direct sub-issue, no link under the twin of its local parent is sent, which
    GitHub would refuse, and the local relation is named as left alone, at that sync run and at the next. Both end
    with 0 and leave no failure."""
    store, parent, twins = parent_sync(sync, isolated, {P: ("", [C]), C: ("", [])}, (P,), (P, C))
    p, c = twins[P], twins[C]

    first = report(sync, tmp_path)
    again = report(sync, tmp_path)

    left = [{"local": C, "github": c, "parent": P}]
    assert of_board(first) == ([], [written(C, c, False, True, "projects")])
    assert [(one["local_parents"], of_parent(one), one["failures"], one["open_items"], one["status"]) for one in (first, again)] == [(left, ([], []), [], [], 0)] * 2
    assert (steps_sent(sync, 0), sync.github.sub_issues(parent), sf.file_at(store, BOARD_FILE), children_of(store, P)) == ([], [p, c], board(P, C, twin=parent), [C])
    assert syncdb.Db().failures(STORE) == []


def test_an_issue_that_was_taken_off_the_board_is_not_linked_under_the_twin_of_its_local_parent(sync, isolated, tmp_path):
    """Rule 907: a local issue that is taken off the board has its twin unlinked from the parent issue, and leaves
    the pairs of the project sync with that. Its twin is not linked under the twin of the board issue that it is a
    child of locally, in that sync run or a later one: the user asked for the issue to leave the project, and a
    child of a board issue that does not stand on the board is not reached."""
    store, parent, twins = parent_sync(sync, isolated, {P: ("", [C]), C: ("", [])}, (P, C), (P, C))
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, {BOARD_FILE: board(P, twin=parent)})

    taken = report(sync, tmp_path)
    later = report(sync, tmp_path)

    assert (of_board(taken), of_parent(taken), taken["failures"], taken["status"]) == (([written(C, c, True, False, "projects")], []), ([], []), [], 0)
    assert (of_board(later), of_parent(later), later["local_parents"], later["status"]) == (([], []), ([], []), [], 0)
    assert (sync.github.parent_of(c), sync.github.sub_issues(p), children_of(store, P), base_of(C)) == (None, [], [C], None)
    assert [one.op for one in sent(sync, 0, LINK, UNLINK)] == [UNLINK]


def test_two_different_parents_of_a_board_issue_leave_no_open_item(sync, isolated, tmp_path):
    """Rule 907: for an issue of the board, two different parents are no conflict to settle, since GitHub's side
    holds. A twin that a colleague moved under the twin of a board issue and back under the parent issue, while its
    local issue was moved to the children of another board issue, changed on both sides since the sync base: it
    stands on the board again, its twin stays a direct sub-issue, and the local relation is left alone and named.
    Two sync runs in a row leave no open item for it and end with 0, nothing is linked or unlinked for a parent,
    and coduck gh sync take finds nothing to settle."""
    store, parent, twins = parent_sync(sync, isolated, {P: ("", []), C: ("", []), X: ("", [])}, (P, C, X), (P, C, X))
    p, c, x = (twins[name] for name in (P, C, X))
    report(sync, tmp_path)
    sync.github.unlink(c)
    sync.github.sub_issue(p, c)
    report(sync, tmp_path)
    kept = (base_of(C), children_of(store, P), sf.file_at(store, BOARD_FILE))
    sync.github.unlink(c)
    sync.github.sub_issue(parent, c)
    edited(store, {f"issues/{P}.md": local(P, p), f"issues/{X}.md": local(X, x, [C])})
    before = len(sync.github.requests())

    back = report(sync, tmp_path)
    again = report(sync, tmp_path)
    take = sync.run(tmp_path, "gh", "sync", "take", "2", "parent", "local")

    left = [{"local": C, "github": c, "parent": X}]
    assert kept == (Base(P, p), [C], board(P, X, twin=parent))
    assert (of_board(back), of_parent(back)) == (([], [written(C, c, False, True, "projects")]), ([], []))
    assert [(one["open_items"], one["conflicts"], one["failures"], one["local_parents"], one["status"]) for one in (back, again)] == [([], [], [], left, 0)] * 2
    assert (children_of(store, P), children_of(store, X), sync.github.parent_of(c), sync.github.sub_issues(x)) == ([], [C], parent, [])
    assert (take.status, "there is no open item to settle for the parent" in take.err, steps_sent(sync, before)) == (1, True, [])


def test_a_product_sync_beside_a_project_synced_with_a_parent_issue_leaves_the_board_issues_where_they_are(sync, isolated, tmp_path):
    """Rule 907: the board comes first for every sync config of the store. A product sync that syncs the children
    pairs the issues of the board of a project synced with a parent issue too, and that parent issue is taken for
    it, so it reads as outside. The twin of a board issue that is locally a child of another board issue is a
    direct sub-issue of the parent issue and stays one: the product sync sends no link for it and keeps no failure,
    names the local relation as left alone at every sync run, and ends with 0."""
    store, parent, twins = parent_sync(sync, isolated, {P: ("", [C]), C: ("", [])}, (P, C), (P, C))
    c = twins[C]
    of_project = report(sync, tmp_path)
    sync.registered("product", gs.coduck_config(more=CHILDREN))

    def of_product() -> dict:
        ran = sync.run(tmp_path, "gh", "sync", "run", "-j", "-y", "product", timeout=120)
        assert ran.status == 0, (ran.status, ran.out, ran.err)
        return json.loads(ran.out)

    first, again = of_product(), of_product()

    left = [{"local": C, "github": c, "parent": P}]
    assert of_project["local_parents"] == left
    assert [(one["local_parents"], of_parent(one), one["failures"], one["open_items"]) for one in (first, again)] == [(left, ([], []), [], [])] * 2
    assert (steps_sent(sync, 0), sync.github.parent_of(c), children_of(store, P), syncdb.Db().failures(STORE)) == ([], parent, [C], [])


# ==== rule 900: a project sync that names no relation


def no_relation(sync: gs.Sync, isolated, mode: str) -> tuple[Path, dict[str, str], list[str]]:
    """A project sync that names no relation, with a GitHub Project or with a parent issue, over a state that holds
    children locally and sub-issues on GitHub: three issues on the board whose twins are in the project, the second
    a child of the first locally, and the twin of the third a sub-issue of the twin of the first, which with a
    parent issue a colleague moved there after the first sync run. Answers the state repository, the twins, and
    the lines that the sync run after that prints for what it wrote."""
    if mode == "parent":
        store, _, twins = parent_sync(sync, isolated, {P: ("", [C]), C: ("", []), X: ("", [])}, (P, C, X), (P, C, X), relations="")
        assert sync.run(store, "gh", "sync", "run", "-y", NAME, timeout=120).status == 0
        sync.github.unlink(twins[X])
        sync.github.sub_issue(twins[P], twins[X])
        return store, twins, [f"  pulled             {X}  {twins[X]}  projects: in to out", f"  left its sync sets {X}  {twins[X]}"]
    sync.github.repo(WORK)
    sync.github.project(SPEC, "The split view")
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo") for name in (P, C, X)}
    for address in twins.values():
        sync.github.item(SPEC, address)
    store = seeded(isolated, {P: local(P, twins[P], [C]), C: local(C, twins[C]), X: local(X, twins[X])}, (P, C, X), SPEC)
    sync.registered(NAME, f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n')
    assert sync.run(store, "gh", "sync", "run", "-y", NAME, timeout=120).status == 0
    sync.github.sub_issue(twins[P], twins[X])
    return store, twins, ["  nothing to write"]


@pytest.mark.parametrize("mode", ["project", "parent"], ids=["with a GitHub Project", "with a parent issue"])
def test_a_project_sync_that_names_no_relation_asks_nothing_of_a_parent_and_syncs_none(sync, isolated, tmp_path, mode):
    """Rule 900: on a state that holds children locally and sub-issues on GitHub, a project sync that names no
    relation plans, sends and prints what it did before, in both of its modes: its plan holds no step of a parent,
    no request asks for the parent of a twin or links or unlinks one, the local children and the sub-issues stay
    as they are, and its report holds the lines it held before, with no local parent named. With a parent issue,
    a twin that a colleague moved under another twin leaves the board, as before, and its local issue becomes no
    child of anything."""
    store, twins, wrote = no_relation(sync, isolated, mode)
    p, x = twins[P], twins[X]
    before = len(sync.github.requests())

    planned = sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME)
    first = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME, timeout=120)
    again = report(sync, tmp_path)

    plan = json.loads(planned.out)
    assert [one["step"] for one in plan["steps"]] == (["take-out"] if mode == "parent" else []) and plan["open_items"] == []
    assert (first.status, first.out.splitlines()[1:-2], first.out.splitlines()[-1]) == (0, wrote, "Nothing is left.")
    assert (again["pushed"], again["pulled"], again["failures"], again["open_items"], again["status"]) == ([], [], [], [], 0)
    assert sent(sync, before, LOOK, *STEPS) == []
    assert (children_of(store, P), sync.github.parent_of(x), sync.github.parent_of(twins[C]) is None or mode == "parent") == ([C], p, True)
    assert [pair.base.get(SLOT) for pair in syncdb.Db().pairs(STORE) if not pair.local.startswith("project:")] == [None, None, None]
    assert again["local_parents"] == []


def test_the_sync_base_of_a_parent_is_kept_for_each_sync_config_apart(sync, isolated, tmp_path):
    """Rule 902: which issues are pairs differs between the sync configs of a local issue store, so the sync base
    of `parent` is kept for each sync config, under its name. A product sync and a project sync of the same issues
    each merge the relation for the first time by themselves: the one that runs first links the twin, and the other
    finds both sides equal and takes that as its own sync base, with no request for a step. An issue that then
    leaves the board is no pair of the project sync any more, and the product sync carries its relation on."""
    sync.github.repo(WORK)
    sync.github.project(SPEC, "The split view")
    p, c = (sync.github.issue(WORK, TITLES[name], status="Todo") for name in (P, C))
    for address in (p, c):
        sync.github.item(SPEC, address)
    store = seeded(isolated, {P: local(P, p, [C]), C: local(C, c)}, (P, C), SPEC)
    sync.registered(NAME, f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n\n{CHILDREN}')
    sync.registered("product", gs.coduck_config(more=CHILDREN))

    def of_product() -> dict:
        ran = sync.run(tmp_path, "gh", "sync", "run", "-j", "-y", "product", timeout=120)
        assert ran.status == 0, (ran.status, ran.out, ran.err)
        return json.loads(ran.out)

    first = of_product()
    before = len(sync.github.requests())
    second = report(sync, tmp_path)
    quiet = steps_sent(sync, before)
    pair = next(one for one in syncdb.Db().pairs(STORE) if one.local == C)
    edited(store, {BOARD_FILE: board(P, twin=SPEC)})
    off_board = report(sync, tmp_path)
    edited(store, {f"issues/{P}.md": local(P, p)})
    no_pair = report(sync, tmp_path)
    still = sync.github.parent_of(c)
    removed = of_product()

    assert (of_parent(first), of_parent(second), quiet) == (([written(C, c, None, p)], []), ([], []), [])
    assert (pair.base.get("parent product"), pair.base.get(SLOT)) == (Base(P, p), Base(P, p))
    assert (of_parent(off_board), of_board(off_board)[0]) == (([], []), [written(C, c, True, False, "projects")])
    assert (of_parent(no_pair), no_pair["status"], still) == (([], []), 0, p)
    assert of_parent(removed) == ([written(C, c, p, None)], [])
    kept = next(one for one in syncdb.Db().pairs(STORE) if one.local == C)
    assert (kept.base.get("parent product"), kept.base.get(SLOT), sync.github.parent_of(c)) == (Base(None, None), Base(P, p), None)
