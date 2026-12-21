"""Rules 910 to 913: what blocks an issue in a project sync. The pairs of a project sync are the issues on the board
of its project, so what blocks an issue is synced between them, with a GitHub Project and with a parent issue alike:
a blocker that does not stand on the board is no pair, stays on its side and is never removed, since a relation
never brings an issue into a sync set. A project sync that does not name `blocked-by` plans, sends and prints what
it did before, in both of its modes.

Each command runs in the child Python of tests/ghsyncfixtures.py with no pause after a write, against the stand-in
for GitHub of tests/ghapi.py. No test reaches GitHub. The product sync is held in
tests/oracle/test_gh_sync_blocked.py and the plan in tests/oracle/test_gh_sync_blocked_plan.py."""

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
BLOCKED = '[sync]\nrelations = ["blocked-by"]\n'
BOTH = '[sync]\nrelations = ["children", "blocked-by"]\n'
CHILDREN = '[sync]\nrelations = ["children"]\n'
SLOT = f"blocked-by {NAME}"
# What the stand-in takes the requests of blockers for: those of the twins of a look, asked with their parents or by
# themselves, those of one issue, and the two writes.
WITH_PARENTS, LOOK, OF_ONE, BLOCK, UNBLOCK = "parents", "blocked-by", "blocked-by-of", "add-blocked-by", "remove-blocked-by"
WRITES = (BLOCK, UNBLOCK)
# The request for the parents of the twins of a look as CoDuck 1.10.0 sent it.
PARENTS_ALONE = "query SyncParents($ids: [ID!]!) { nodes(ids: $ids) { ... on Issue { id parent { id number repository { nameWithOwner } } } } }"
# The local issues of the tests, by their names, with the titles they and their twins have.
P, C, X = "1-the-list", "2-the-height", "3-the-width"
TITLES = {P: "The list", C: "The height", X: "The width"}


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def local(name: str, twin: str | None = None, blockers: tuple[str, ...] | list[str] = ()) -> str:
    """The file of the local issue of the name, with its title, the issues that block it and its twin."""
    return sf.issue(TITLES[name], product=ONE, state="todo", blocked_by=list(blockers), twin=twin)


def board(*names: str, twin: str) -> str:
    """The file of the project of the tests, with the issues given on its board and the twin given, which a first
    sync run of a project sync would write."""
    return sf.project(TITLE, product=ONE, twin=twin, issues=list(names), text=BRIEF)


def seeded(isolated, issues: dict[str, str], on_board: tuple[str, ...], twin: str) -> Path:
    sf.seed(isolated, {f"products/{ONE}.md": sf.product("Work"), BOARD_FILE: board(*on_board, twin=twin)} | {f"issues/{name}.md": text for name, text in issues.items()})
    return sf.state_path(isolated)


def with_a_project(sync: gs.Sync, isolated, blockers: dict[str, list[str]], on_board: tuple[str, ...], relations: str) -> tuple[Path, dict[str, str]]:
    """A project sync of the project of the tests with a GitHub Project and the relations given: a twin for each of
    the three local issues, those on the board as items of the GitHub Project, and the local issues with their
    blockers; answers the state repository and the twins."""
    sync.github.repo(WORK)
    sync.github.project(SPEC, "The split view")
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo") for name in (P, C, X)}
    for name in on_board:
        sync.github.item(SPEC, twins[name])
    store = seeded(isolated, {name: local(name, twins[name], blockers.get(name, ())) for name in (P, C, X)}, on_board, SPEC)
    sync.registered(NAME, f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n\n{relations}')
    return store, twins


def with_a_parent(sync: gs.Sync, isolated, blockers: dict[str, list[str]], on_board: tuple[str, ...], relations: str) -> tuple[Path, str, dict[str, str]]:
    """A project sync of the project of the tests with a parent issue and the relations given: the parent issue
    with the title and the text of the project, a twin for each of the three local issues, those on the board as
    sub-issues of the parent issue, and the local issues with their blockers; answers the state repository, the
    parent issue and the twins."""
    sync.github.repo(WORK)
    parent = sync.github.issue(WORK, TITLE, BRIEF)
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo") for name in (P, C, X)}
    for name in on_board:
        sync.github.sub_issue(parent, twins[name])
    store = seeded(isolated, {name: local(name, twins[name], blockers.get(name, ())) for name in (P, C, X)}, on_board, parent)
    sync.registered(NAME, f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nparent = "{parent}"\n\n{relations}')
    return store, parent, twins


def edited(store: Path, files: dict[str, str]) -> None:
    """Changes files of the state repository as a person does, by one commit on main."""
    sf.hand_commit(store, files, when=None)


def report(sync: gs.Sync, cwd: Path, status: tuple[int, ...] = (0,), name: str = NAME) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran: Result = sync.run(cwd, "gh", "sync", "run", "-j", "-y", name, timeout=120)
    assert ran.status in status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def sent(sync: gs.Sync, since: int, *ops: str) -> list[gh.Request]:
    return [one for one in sync.github.requests()[since:] if not ops or one.op in ops]


def variables(request: gh.Request) -> dict:
    assert isinstance(request.body, dict)
    return request.body["variables"]


def asked(request: gh.Request) -> str:
    assert isinstance(request.body, dict)
    return request.body["query"]


def node(sync: gs.Sync, address: str) -> str:
    return sync.github.state_of(address)["node_id"]


def writes_sent(sync: gs.Sync, since: int) -> list[tuple[str, dict]]:
    return [(one.op, variables(one)) for one in sent(sync, since, *WRITES)]


def of_blockers(found: dict) -> tuple[list[dict], list[dict]]:
    return [one for one in found["pushed"] if one["attribute"] == "blocked-by"], [one for one in found["pulled"] if one["attribute"] == "blocked-by"]


def written(name: str, twin: str, before: object, after: object, attribute: str = "blocked-by") -> dict:
    return {"local": name, "github": twin, "attribute": attribute, "from": before, "to": after}


def base_of(name: str, slot: str = SLOT) -> Base | None:
    pair = next((one for one in syncdb.Db().pairs(STORE) if one.local == name), None)
    return None if pair is None else pair.base.get(slot)


def held(local_blockers: tuple[str, ...] = (), twins: tuple[str, ...] = ()) -> Base:
    return Base(frozenset(local_blockers), frozenset(twins))


def blockers_of(store: Path, name: str) -> list[str]:
    """The blockers that the file of a local issue holds, in their order, as the lines of the list in its header."""
    lines = sf.file_at(store, f"issues/{name}.md").splitlines()
    if "blocked-by:" not in lines:
        return []
    listed = []
    for line in lines[lines.index("blocked-by:") + 1 :]:
        if not line.startswith("  - "):
            break
        listed.append(line.removeprefix("  - "))
    return listed


# ==== a project sync with a GitHub Project


def test_with_a_github_project_what_blocks_an_issue_is_synced_between_the_issues_on_the_board(sync, isolated, tmp_path):
    """Rule 911: the pairs of a project sync are the issues on the board. A blocker of a board issue that stands on
    the board itself blocks the twin too, both items of the GitHub Project; one that does not stand on the board
    is not reached, though it has a twin: nothing is written for it and it gets no item. A blocker that a colleague
    removes on GitHub is removed locally, and the one that is no pair stays."""
    store, twins = with_a_project(sync, isolated, {}, (P, C), BLOCKED)
    p, c, x = (twins[name] for name in (P, C, X))
    first = report(sync, tmp_path)

    edited(store, {f"issues/{P}.md": local(P, p, [C, X])})
    before = len(sync.github.requests())
    added = report(sync, tmp_path)
    for_add = (writes_sent(sync, before), [variables(one) for one in sent(sync, before, LOOK)][:1], sync.github.blocked_by(p), sync.github.blocked_by(x))
    sync.github.unblock(p, c)
    removed = report(sync, tmp_path)

    assert (of_blockers(first), [base_of(name) for name in (P, C, X)]) == (([], []), [held(), held(), None])
    assert of_blockers(added) == ([written(P, p, None, c)], [])
    assert for_add == ([(BLOCK, {"issue": node(sync, p), "blocker": node(sync, c)})], [{"ids": [node(sync, p), node(sync, c)]}], [c], [])
    assert (of_blockers(removed), blockers_of(store, P), base_of(P)) == (([], [written(P, p, C, None)]), [X], held())
    assert [(one["failures"], one["open_items"], one["status"]) for one in (first, added, removed)] == [([], [], 0)] * 3
    assert ([item["content"] for item in sync.github.items_of(SPEC)], sf.file_at(store, BOARD_FILE)) == ([p, c], board(P, C, twin=SPEC))
    assert sent(sync, 0, WITH_PARENTS) == [] and sync.github.unsent() == []


# ==== a project sync with a parent issue


def test_with_a_parent_issue_what_blocks_an_issue_is_synced_between_the_issues_on_the_board(sync, isolated, tmp_path):
    """Rules 911 and 912: in a project sync with a parent issue the pairs are the issues on the board, and what
    blocks one of them is synced as for any pair: the board says nothing of blockers. The pair of the project and
    its parent issue has no `blocked-by`, and the parent issue is asked about by no request for it. With the
    children too, one request asks for the parent of each twin and for what blocks it."""
    store, parent, twins = with_a_parent(sync, isolated, {P: [C]}, (P, C, X), BOTH)
    p, c, x = (twins[name] for name in (P, C, X))
    sync.github.block(x, p)
    sync.github.block(parent, c)
    before = len(sync.github.requests())

    found = report(sync, tmp_path)

    looks = sent(sync, before, WITH_PARENTS, LOOK)
    assert of_blockers(found) == ([written(P, p, None, c)], [written(X, x, None, P)])
    assert (sync.github.blocked_by(p), blockers_of(store, X), sync.github.blocked_by(parent)) == ([c], [P], [c])
    assert [base_of(name) for name in (P, C, X)] == [held((C,), (c,)), held(), held((P,), (p,))] and base_of(f"project:{PROJECT}") is None
    assert [one.op for one in looks] == [WITH_PARENTS] * len(looks) and variables(looks[0]) == {"ids": [node(sync, twins[name]) for name in (P, C, X)]}
    assert all("blockedBy(first: 50)" in asked(one) and "parent {" in asked(one) for one in looks)
    assert (found["local_parents"], found["failures"], found["open_items"], found["status"]) == ([], [], [], 0)
    assert (sync.github.sub_issues(parent), sf.file_at(store, BOARD_FILE)) == ([p, c, x], board(P, C, X, twin=parent))
    assert sync.github.unsent() == []


# ==== rule 910: a project sync that does not name blocked-by


def without_blocked_by(sync: gs.Sync, isolated, mode: str, relations: str) -> tuple[Path, dict[str, str]]:
    """A project sync that does not name `blocked-by`, with a GitHub Project or with a parent issue and the
    relations given, over a state that holds blockers on both sides: three issues on the board whose twins are in
    the project, the first blocked by the second locally, and the twin of the third blocked by the twin of the
    first on GitHub. Answers the state repository and the twins, after a first sync run."""
    if mode == "parent":
        store, _, twins = with_a_parent(sync, isolated, {P: [C]}, (P, C, X), relations)
    else:
        store, twins = with_a_project(sync, isolated, {P: [C]}, (P, C, X), relations)
    sync.github.block(twins[X], twins[P])
    assert sync.run(store, "gh", "sync", "run", "-y", NAME, timeout=120).status == 0
    return store, twins


@pytest.mark.parametrize("relations", ["", CHILDREN], ids=["no relation", "the children alone"])
@pytest.mark.parametrize("mode", ["project", "parent"], ids=["with a GitHub Project", "with a parent issue"])
def test_a_project_sync_that_does_not_name_blocked_by_asks_nothing_of_it_and_syncs_none(sync, isolated, tmp_path, mode, relations):
    """Rule 910: on a state that holds blockers on both sides, a project sync that does not name `blocked-by`
    plans, sends and prints what it did before, in both of its modes, with no relation and with the children
    alone: its plan holds no step, no request asks what blocks a twin or writes it, the request for the parents of
    one that syncs the children is the one it was, for the twins on the board, the local blockers and those on
    GitHub stay as they are, and its report holds the lines it held before."""
    store, twins = without_blocked_by(sync, isolated, mode, relations)
    p, c, x = (twins[name] for name in (P, C, X))

    planned = sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME)
    first = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME, timeout=120)
    again = report(sync, tmp_path)

    plan = json.loads(planned.out)
    looks = sent(sync, 0, WITH_PARENTS)
    assert (plan["steps"], plan["open_items"]) == ([], [])
    assert (first.status, first.out.splitlines()) == (0, [f"sync run 2 of {NAME}", "  nothing to write", f"folder: {syncdb.open_folder(NAME)}", "Nothing is left."])
    assert (again["pushed"], again["pulled"], again["failures"], again["open_items"], again["status"]) == ([], [], [], [], 0)
    assert sent(sync, 0, LOOK, OF_ONE, *WRITES) == []
    assert ({asked(one) for one in looks}, bool(looks)) == (({PARENTS_ALONE}, True) if relations else (set(), False))
    assert [variables(one) for one in looks] == [{"ids": [node(sync, twins[name]) for name in (P, C, X)]}] * len(looks)
    assert (blockers_of(store, P), blockers_of(store, X), sync.github.blocked_by(x), sync.github.blocked_by(p)) == ([C], [], [p], [])
    assert [pair.base.get(SLOT) for pair in syncdb.Db().pairs(STORE)] == [None] * len(syncdb.Db().pairs(STORE))
    assert (sync.github.blocked_by(c), blockers_of(store, C)) == ([], [])
    assert syncdb.Db().failures(STORE) == []


def test_the_sync_base_of_what_blocks_an_issue_is_kept_for_each_sync_config_apart(sync, isolated, tmp_path):
    """Rule 911: which issues are pairs differs between the sync configs of a local issue store, so the sync base
    of `blocked-by` is kept for each sync config, under its name. A product sync and a project sync of the same
    issues each merge the set for the first time by themselves: the one that runs first adds the blocker to the
    twin, and the other finds both sides equal and takes that as its own sync base, with no request that writes.
    An issue that then leaves the board is no pair of the project sync any more: that one merges nothing for it and
    keeps it in its sync base, and the product sync carries its relation on."""
    store, twins = with_a_project(sync, isolated, {P: [C]}, (P, C), BLOCKED)
    p, c = twins[P], twins[C]
    sync.registered("product", gs.coduck_config(more=BLOCKED))

    first = report(sync, tmp_path, name="product")
    before = len(sync.github.requests())
    second = report(sync, tmp_path)
    quiet = writes_sent(sync, before)
    kept = (base_of(P, "blocked-by product"), base_of(P))
    edited(store, {BOARD_FILE: board(P, twin=SPEC)})
    report(sync, tmp_path)
    edited(store, {f"issues/{P}.md": local(P, p)})
    no_pair = report(sync, tmp_path)
    still = sync.github.blocked_by(p)
    removed = report(sync, tmp_path, name="product")

    assert (of_blockers(first), of_blockers(second), quiet) == (([written(P, p, None, c)], []), ([], []), [])
    assert kept == (held((C,), (c,)), held((C,), (c,)))
    assert (of_blockers(no_pair), no_pair["status"], still) == (([], []), 0, [c])
    assert of_blockers(removed) == ([written(P, p, c, None)], [])
    assert (base_of(P, "blocked-by product"), base_of(P), sync.github.blocked_by(p)) == (held(), held((C,), (c,)), [])
