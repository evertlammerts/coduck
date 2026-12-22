"""Rules 900 to 909: the children of an issue, synced with the sub-issues of its twin. A sync config that names
`relations = ["children"]` under `[sync]` keeps, for its pairs, a local issue a child of another exactly where its
twin is a sub-issue of the twin of the other: the sync attribute `parent` of the pair of the child, merged against a
sync base that is kept for the sync config. A look asks GitHub for the parent of each twin of its pairs, by node
ids, a hundred in a request. The steps `link` and `unlink` write GitHub and `add-child` and `remove-child` the local
issue; before a link or an unlink the step asks for the parent that the twin has, and no request ever takes a twin
from another parent.

The first tests hold the sync config, the side of GitHub and the stand-in for GitHub of tests/ghapi.py; the rest
run the commands of a product sync, each in the child Python of tests/ghsyncfixtures.py with no pause after a write,
against that stand-in. No test reaches GitHub. The plan is held with Worlds made by hand in
tests/oracle/test_gh_sync_children_plan.py, and the project syncs in tests/oracle/test_gh_sync_children_projects.py."""

from __future__ import annotations

import io
import json
import subprocess
import tomllib
from pathlib import Path

import pytest

import ghapi
import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
from coduck import cli, syncconfig, syncdb, syncgithub, syncplan, syncrun
from coduck import gh as coduck_gh
from coduck.syncvalues import Base
from conftest import Result, environment

NAME = "work"
WORK, NOTES = gs.REPO, "acme/notes"
ONE = gs.PRODUCT
STORE = "coduck:default"
# What turns the sync of the children on, and what the pairs cache keeps the sync base of a parent under.
CHILDREN = '[sync]\nrelations = ["children"]\n'
SLOT = f"parent {NAME}"
# What the stand-in takes the requests of sub-issues for: the parents of the twins of a look, the parent of one
# issue, which a step asks for, and the two writes.
LOOK, ASK, LINK, UNLINK = "parents", "parent", "add-sub-issue", "remove-sub-issue"
STEPS = (ASK, LINK, UNLINK)
# The local issues of the tests, by their names, with the titles they and their twins have.
P, Q, C, X = "1-the-list", "2-the-rows", "3-the-height", "4-the-width"
TITLES = {P: "The list", Q: "The rows", C: "The height", X: "The width"}


@pytest.fixture
def sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> gs.Sync:
    """The stand-in for gh with its GitHub, also first on the PATH of the test's own process, for the tests that
    call the side of GitHub or a sync run themselves."""
    made = gs.started(tmp_path)
    for name, value in made.stand_in.env().items():
        monkeypatch.setenv(name, value)
    return made


def local(name: str, twin: str | None = None, children: tuple[str, ...] | list[str] = (), state: str = "todo", **fields) -> str:
    """The file of the local issue of the name, with its title, its children and its twin."""
    return sf.issue(TITLES[name], product=ONE, state=state, children=list(children), twin=twin, **fields)


def family(sync: gs.Sync, isolated, children: dict[str, list[str]] | None = None, config: str | None = None, names: tuple[str, ...] = (P, Q, C), more: dict[str, str] | None = None) -> tuple[Path, dict[str, str]]:
    """A state repository with the local issues named, each with a twin of its title in the repository of the tests
    and with the children given for it, and the smallest product sync that syncs the children, or the one given,
    registered; answers the state repository and the twin of each local issue."""
    sync.github.repo(WORK)
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo") for name in names}
    store = gs.seeded(isolated, {name: local(name, twins[name], (children or {}).get(name, ())) for name in names} | (more or {}))
    sync.registered(NAME, gs.coduck_config(more=CHILDREN) if config is None else config)
    return store, twins


def edited(store: Path, twins: dict[str, str], children: dict[str, list[str]]) -> None:
    """Gives each local issue named the children given, as a person does, by one commit on main."""
    sf.hand_commit(store, {f"issues/{name}.md": local(name, twins.get(name), listed) for name, listed in children.items()}, when=None)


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


def sent(sync: gs.Sync, since: int, *ops: str) -> list[gh.Request]:
    """The requests that came after the first `since`, all of them or those the stand-in took for one of the names."""
    return [one for one in sync.github.requests()[since:] if not ops or one.op in ops]


def variables(request: gh.Request) -> dict:
    assert isinstance(request.body, dict)
    return request.body["variables"]


def steps_sent(sync: gs.Sync, since: int) -> list[tuple[str, dict]]:
    """What a step of a parent asked and wrote after the first `since` requests, each with its variables."""
    return [(one.op, variables(one)) for one in sent(sync, since, *STEPS)]


def node(sync: gs.Sync, address: str) -> str:
    return sync.github.state_of(address)["node_id"]


def asks(sync: gs.Sync, child: str) -> tuple[str, dict]:
    return (ASK, {"issue": node(sync, child)})


def links(sync: gs.Sync, parent: str, child: str) -> tuple[str, dict]:
    return (LINK, {"parent": node(sync, parent), "child": node(sync, child)})


def unlinks(sync: gs.Sync, parent: str, child: str) -> tuple[str, dict]:
    return (UNLINK, {"parent": node(sync, parent), "child": node(sync, child)})


def of_parent(found: dict) -> tuple[list[dict], list[dict]]:
    """What a report holds of the sync attribute parent: what was written to GitHub and what locally."""
    return [one for one in found["pushed"] if one["attribute"] == "parent"], [one for one in found["pulled"] if one["attribute"] == "parent"]


def pushed(child: str, twin: str, before: str | None, after: str | None) -> dict:
    return {"local": child, "github": twin, "attribute": "parent", "from": before, "to": after}


def base_of(name: str) -> Base | None:
    """The sync base of the parent that the pairs cache keeps for the local issue, for the sync config of the tests."""
    pair = next((one for one in syncdb.Db().pairs(STORE) if one.local == name), None)
    return None if pair is None else pair.base.get(SLOT)


def children_of(store: Path, name: str, twins: dict[str, str] | None = None) -> list[str]:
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


def never_replaces(sync: gs.Sync) -> bool:
    """Rule 905: whether no request that came names what takes an issue from the parent it has."""
    return not any(word in json.dumps([one.path, one.query, one.body]) for one in sync.github.requests() for word in ("replaceParent", "replace_parent"))


# ==== rule 900: the sync config


def test_a_sync_config_syncs_the_children_only_where_its_relations_name_them():
    """Rule 900: `relations = ["children"]` under `[sync]` turns the sync of the children on, for a product and for
    a project of CoDuck; a sync config that does not name it, or names no relation, syncs none. The format stays 1
    and `children` is the first of the relations this version takes; a folder of files is refused, in words that
    name the key."""
    on = syncconfig.checked(tomllib.loads(gs.coduck_config(more=CHILDREN)), Path.home())
    off = syncconfig.checked(tomllib.loads(gs.coduck_config()), Path.home())
    none = syncconfig.checked(tomllib.loads(gs.coduck_config(more="[sync]\nrelations = []\n")), Path.home())

    assert (on.relations, off.relations, none.relations) == (frozenset({"children"}), frozenset(), frozenset())
    assert (syncplan.syncs_children(on), syncplan.syncs_children(off), syncplan.syncs_children(none)) == (True, False, False)
    assert on.fields == off.fields and "parent" not in on.fields and syncconfig.FORMAT == 1 and syncconfig.RELATIONS[0] == "children"
    with pytest.raises(syncconfig.Invalid) as files:
        syncconfig.checked(tomllib.loads(gs.files_config(Path("/work/issues"), more=CHILDREN)), Path.home())
    with pytest.raises(syncconfig.Invalid) as another:
        syncconfig.checked(tomllib.loads(gs.coduck_config(more='[sync]\nrelations = ["parents"]\n')), Path.home())
    assert (files.value.key, another.value.key) == ("sync.relations", "sync.relations.1")
    assert "a folder of files" in str(files.value) and "children" in str(another.value)


def test_new_refuses_relations_for_a_folder_of_files_and_registers_them_for_coduck(sync, isolated, tmp_path):
    """Rule 900: coduck gh sync new takes a sync config that syncs the children of the issues of CoDuck, and refuses
    one for a folder of files before it asks GitHub anything."""
    gs.seeded(isolated)
    sync.github.repo(WORK)
    folder = tmp_path / "issues"
    folder.mkdir()

    files = sync.run(tmp_path, "gh", "sync", "new", "files", sync.written("files", gs.files_config(folder, more=CHILDREN)))
    asked = len(sync.github.requests())
    taken = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, gs.coduck_config(more=CHILDREN)))

    assert (files.status, asked) == (1, 0) and "sync.relations: a relation between issues is synced for issues in CoDuck" in files.err
    assert taken.status == 0, taken.err
    assert syncdb.Db().config(NAME)[1].relations == frozenset({"children"})


# ==== rule 904: the side of GitHub, and the stand-in


def test_the_parents_of_issues_are_asked_by_their_node_ids_a_hundred_in_a_request(sync):
    """Rule 904: one query of GraphQL names up to a hundred node ids and answers, for each, the parent that the
    issue has, as its address, or none: 230 issues take three requests, and no issue and no list is read. An id that
    names no issue any more, which GitHub answers with null and an error beside the data of the others, and one that
    names a pull request are in no answer."""
    sync.github.repo(WORK)
    sync.github.repo(NOTES)
    with sync.github.changing() as held:
        made = [ghapi.make_issue(held, WORK, f"Part {number}") for number in range(230)]
        above = ghapi.make_issue(held, NOTES, "The whole")
        for address in made[:5]:
            ghapi.link(held, above, address)
        ghapi.link(held, made[0], made[7])
    pull, gone = sync.github.pull_request(WORK), sync.github.issue(WORK, "Told long ago")
    ids = [node(sync, address) for address in made]
    others = [node(sync, pull), node(sync, gone), "I_never"]
    sync.github.delete(gone)
    github = syncgithub.GitHub()
    left = sync.github.remaining()

    found = github.parents(ids)
    beside = github.parents([ids[7], *others])

    requests = sync.github.requests()
    assert found == {one: (above if at < 5 else made[0] if at == 7 else None) for at, one in enumerate(ids)}
    assert beside == {ids[7]: made[0]}
    assert [(one.op, one.method, one.path) for one in requests] == [(LOOK, "POST", "graphql")] * 4
    assert [variables(one) for one in requests] == [{"ids": ids[:100]}, {"ids": ids[100:200]}, {"ids": ids[200:]}, {"ids": [ids[7], *others]}]
    assert all(isinstance(one.body, dict) and one.body["query"].startswith("query ") and "parent" in one.body["query"] for one in requests)
    assert (github.parents([]), len(sync.github.requests()), left - sync.github.remaining()) == ({}, 4, 4)
    assert never_replaces(sync) and sync.github.unsent() == []


def test_another_error_of_the_query_for_the_parents_is_a_failure(sync):
    """Rule 904: only an id that names nothing is taken. A limit of the rate fails as one that goes away, and any
    other error of the query, as an answer that holds no node for each id, as a refusal."""
    sync.github.repo(WORK)
    twin = node(sync, sync.github.issue(WORK, "The list"))
    sync.github.refuse(LOOK, 200, {"data": {"nodes": [None]}, "errors": [{"type": "RATE_LIMITED", "message": "API rate limit exceeded"}]})
    sync.github.refuse(LOOK, 200, {"data": {"nodes": [None]}, "errors": [{"type": "FORBIDDEN", "message": "Resource not accessible"}]})
    sync.github.refuse(LOOK, 200, {"data": {"nodes": []}})
    github = syncgithub.GitHub()

    with pytest.raises(syncgithub.Passing):
        github.parents([twin])
    with pytest.raises(syncgithub.Refusal) as forbidden:
        github.parents([twin])
    with pytest.raises(syncgithub.Refusal):
        github.parents([twin])

    assert forbidden.value.status == 403


# ==== rule 904: what a look asks


def test_a_look_asks_for_the_parent_of_each_twin_of_its_pairs_in_one_request(sync, isolated, tmp_path):
    """Rule 904: a look of a sync config that syncs the children asks GitHub for the parent of each twin of its
    pairs, by their node ids in the order of the local issues, in one request, and for nothing else of a parent:
    a plan sends that one request, and a twin that no local issue of a pair names is not asked about."""
    twins = family(sync, isolated)[1]
    sync.github.issue(WORK, "Nobody took this on", status="Backlog")
    before = len(sync.github.requests())

    planned(sync, tmp_path)

    asked = sent(sync, before, LOOK, *STEPS)
    assert [(one.op, variables(one)) for one in asked] == [(LOOK, {"ids": [node(sync, twins[name]) for name in (P, Q, C)]})]
    assert never_replaces(sync) and sync.github.unsent() == []


def test_a_look_asks_for_the_parents_of_more_than_a_hundred_twins_a_hundred_in_a_request(sync, isolated, tmp_path):
    """Rule 904: the twins of 101 pairs take two requests, of a hundred node ids and of one."""
    sync.github.repo(WORK)
    with sync.github.changing() as held:
        made = [ghapi.make_issue(held, WORK, f"Part {number}", status="Todo") for number in range(1, 102)]
    gs.seeded(isolated, {f"{number}-part-{number}": sf.issue(f"Part {number}", product=ONE, state="todo", twin=address) for number, address in enumerate(made, 1)})
    sync.registered(NAME, gs.coduck_config(more='[sync]\nfields = ["title", "state"]\nrelations = ["children"]\n'))
    before = len(sync.github.requests())

    found = planned(sync, tmp_path)

    ids = [node(sync, address) for address in made]
    assert len(found["sets"]["paired"]) == 101
    assert [variables(one) for one in sent(sync, before, LOOK)] == [{"ids": ids[:100]}, {"ids": ids[100:]}]


def test_a_sync_config_that_names_no_relation_asks_nothing_of_a_parent_and_syncs_none(sync, isolated, tmp_path):
    """Rule 900: on a state that holds children locally and sub-issues on GitHub, a sync config that names no
    relation plans, sends and prints what it would without them: its plan holds no step of a parent, no request
    asks for a parent or writes one, the local children and the sub-issues stay as they are, and its report holds
    the lines it held before, with no local parent named."""
    store, twins = family(sync, isolated, {P: [C]}, config=gs.coduck_config())
    sync.github.sub_issue(twins[Q], twins[C])

    plan = planned(sync, tmp_path)
    first = run(sync, tmp_path, "-y")
    again = report(sync, tmp_path)

    assert [one["step"] for one in plan["steps"]] == ["found", "found", "found"] and plan["open_items"] == []
    assert first.out.splitlines() == [f"sync run 1 of {NAME}", *(f"  pair found         {name}  {twins[name]}" for name in (P, Q, C)), f"folder: {syncdb.open_folder(NAME)}", "Nothing is left."]
    assert (again["pushed"], again["pulled"], again["failures"], again["open_items"], again["status"]) == ([], [], [], [], 0)
    assert sent(sync, 0, LOOK, *STEPS) == []
    assert (children_of(store, P, twins), sync.github.parent_of(twins[C]), [pair.base.get(SLOT) for pair in syncdb.Db().pairs(STORE)]) == ([C], twins[Q], [None, None, None])
    assert again["local_parents"] == []


# ==== rules 902 and 905: a product sync, in each direction


def test_a_child_that_is_added_removed_and_moved_locally_is_linked_unlinked_and_moved_on_github(sync, isolated, tmp_path):
    """Rules 902 and 905: with a sync base, a child that was added to a local issue has its twin linked under the
    twin of that issue; one that was removed has its twin unlinked; and one that was moved to another local issue
    has its twin unlinked and then linked. Before each write the step asks GitHub for the parent that the twin
    has, the link names the two issues by their node ids, and the report lists each write as pushed, with the
    parent before and after by its address."""
    store, twins = family(sync, isolated)
    p, q, c = (twins[name] for name in (P, Q, C))
    first = report(sync, tmp_path)
    bases = [base_of(name) for name in (P, Q, C)]

    edited(store, twins, {P: [C]})
    before = len(sync.github.requests())
    added = report(sync, tmp_path)
    for_add = (steps_sent(sync, before), sync.github.sub_issues(p), base_of(C))

    edited(store, twins, {P: [], Q: [C]})
    before = len(sync.github.requests())
    moved = report(sync, tmp_path)
    for_move = (steps_sent(sync, before), sync.github.sub_issues(p), sync.github.sub_issues(q), base_of(C))

    edited(store, twins, {Q: []})
    before = len(sync.github.requests())
    removed = report(sync, tmp_path)
    for_remove = (steps_sent(sync, before), sync.github.sub_issues(q), sync.github.parent_of(c), base_of(C))

    assert (of_parent(first), bases) == (([], []), [Base(None, None)] * 3)
    assert for_add == ([asks(sync, c), links(sync, p, c)], [c], Base(P, p))
    assert of_parent(added) == ([pushed(C, c, None, p)], [])
    assert for_move == ([asks(sync, c), unlinks(sync, p, c), asks(sync, c), links(sync, q, c)], [], [c], Base(Q, q))
    assert of_parent(moved) == ([pushed(C, c, p, None), pushed(C, c, None, q)], [])
    assert for_remove == ([asks(sync, c), unlinks(sync, q, c)], [], None, Base(None, None))
    assert of_parent(removed) == ([pushed(C, c, q, None)], [])
    assert [(one["status"], one["failures"], one["open_items"], one["local_parents"]) for one in (added, moved, removed)] == [(0, [], [], [])] * 3
    assert never_replaces(sync) and sync.github.unsent() == []


def test_a_sub_issue_that_is_added_removed_and_moved_on_github_is_added_removed_and_moved_locally(sync, isolated, tmp_path):
    """Rules 902, 905 and 908: with a sync base, a twin that was linked under the twin of another pair makes its
    local issue a child of the local issue of that pair, at the end of its children, by the maker of coduck issue
    add under the name of the sync; one that was unlinked is taken out of the children, by the maker of coduck
    issue remove; and one that was moved is taken out of the one list and added to the other. No request writes
    GitHub for it, and the report lists each write as pulled, with the parent before and after by its local name."""
    store, twins = family(sync, isolated, {P: [X]}, names=(P, Q, C), more={X: local(X, None, state="inbox")})
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path)

    sync.github.sub_issue(p, c)
    before = len(sync.github.requests())
    added = report(sync, tmp_path)
    for_add = (steps_sent(sync, before), children_of(store, P, twins), sf.subjects(store)[0], base_of(C))

    sync.github.unlink(c)
    sync.github.sub_issue(q, c)
    moved = report(sync, tmp_path)
    for_move = (children_of(store, P, twins), children_of(store, Q, twins), sf.subjects(store)[:2], base_of(C))

    sync.github.unlink(c)
    removed = report(sync, tmp_path)
    for_remove = (children_of(store, Q, twins), sf.subjects(store)[0], base_of(C))

    assert for_add == ([], [X, C], f"add {C} to children of issue {P}", Base(P, p))
    assert of_parent(added) == ([], [pushed(C, c, None, P)])
    assert for_move == ([X], [C], [f"add {C} to children of issue {Q}", f"remove {C} from children of issue {P}"], Base(Q, q))
    assert of_parent(moved) == ([], [pushed(C, c, P, None), pushed(C, c, None, Q)])
    assert for_remove == ([], f"remove {C} from children of issue {Q}", Base(None, None))
    assert of_parent(removed) == ([], [pushed(C, c, Q, None)])
    assert sf.log(store)[0].author_name == "gh-sync"
    assert [(one["status"], one["failures"], one["open_items"]) for one in (added, moved, removed)] == [(0, [], [])] * 3
    assert sent(sync, 0, *STEPS) == [] and sync.github.parent_of(c) is None


FIRST = [
    ("neither side holds the relation", {}, None, ([], []), {P: []}, None, Base(None, None)),
    ("both sides hold the relation", {P: [C]}, P, ([], []), {P: [C]}, P, Base(P, "p")),
    ("the local side alone holds it, and the twin is linked", {P: [C]}, None, ([{"to": "p"}], []), {P: [C]}, P, Base(P, "p")),
    ("GitHub alone holds it, and the local issue becomes a child", {}, P, ([], [{"to": P}]), {P: [C]}, P, Base(P, "p")),
]


@pytest.mark.parametrize(("children", "above", "written", "listed", "parent", "left"), [case[1:] for case in FIRST], ids=[case[0] for case in FIRST])
def test_the_first_sync_run_with_relations_makes_the_relation_on_the_side_that_lacks_it(sync, isolated, tmp_path, children, above, written, listed, parent, left):
    """Rule 902: the first sync run of a sync config that syncs the children finds pairs with no sync base of the
    parent. Where both sides say the same, that is the sync base; where one side holds a parent and the other
    none, the relation is made on the side that lacks it; and after it both sides hold the relation, with the
    sync base of it."""
    store, twins = family(sync, isolated, children)
    if above is not None:
        sync.github.sub_issue(twins[above], twins[C])

    found = report(sync, tmp_path)

    wrote = tuple([{"to": twins[P] if one["to"] == "p" else one["to"]} for one in side] for side in written)
    assert tuple([{"to": one["to"]} for one in side] for side in of_parent(found)) == wrote
    assert ({name: children_of(store, name, twins) for name in listed}, sync.github.parent_of(twins[C])) == (listed, None if parent is None else twins[parent])
    assert base_of(C) == Base(left.local, twins[P] if left.github == "p" else left.github)
    assert (found["status"], found["open_items"], found["failures"]) == (0, [], [])


def test_two_different_parents_are_a_conflict_that_diff_shows_and_take_settles(sync, isolated, tmp_path):
    """Rule 902: a pair whose local issue is a child of one pair and whose twin is a sub-issue of the twin of
    another, with no sync base, is a conflict of `parent`: an open item that writes nothing and ends the sync run
    with 3. coduck gh sync diff ISSUE parent prints the local parent, the parent on GitHub and the sync base, with no
    request, and coduck gh sync take ISSUE parent github makes the next sync run move the local issue, after which
    the choice is over. With local, it moves the twin."""
    store, twins = family(sync, isolated, {P: [C]})
    q, c = twins[Q], twins[C]
    sync.github.sub_issue(q, c)

    first = report(sync, tmp_path, status=(3,))
    before = len(sync.github.requests())
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    diff = sync.run(tmp_path, "gh", "sync", "diff", "3", "parent")
    every = sync.run(tmp_path, "gh", "sync", "diff", "-j", "3")
    merged = sync.run(tmp_path, "gh", "sync", "take", "3", "parent", "merged")
    taken = sync.run(tmp_path, "gh", "sync", "take", "3", "parent", "github")
    asked = len(sync.github.requests()) - before
    settled = report(sync, tmp_path)

    assert (first["open_items"], first["conflicts"], of_parent(first)) == ([{"kind": "conflict", "local": C, "github": c, "attribute": "parent", "since": first["open_items"][0]["since"]}], [{"local": C, "github": c, "attribute": "parent"}], ([], []))
    assert (status.status, status.out.splitlines()[1].split()[:4]) == (3, ["C", C, c, "parent"])
    assert (diff.status, diff.out.splitlines()) == (0, [f"{C} and {c}", "parent", f"  local   {P}", f"  github  {q}", "  base    none: the pair has no sync base for it"])
    assert (every.status, json.loads(every.out)) == (0, {"format": 1, "local": C, "github": c, "attributes": [{"attribute": "parent", "local": P, "github": q, "base": None}]})
    assert merged.status == 1 and "take local or github" in merged.err
    assert (taken.status, taken.out, asked) == (0, f"the next sync run writes the parent of {c} to {C}\n", 0)
    assert of_parent(settled) == ([], [pushed(C, c, P, None), pushed(C, c, None, Q)])
    assert (children_of(store, P, twins), children_of(store, Q, twins), sync.github.parent_of(c), base_of(C)) == ([], [C], q, Base(Q, q))
    assert (settled["status"], settled["open_items"], syncdb.Db().waiting(STORE)) == (0, [], [])
    assert [(entry["step"], entry["attribute"], entry["after"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "take"] == [("take", "parent", {"side": "github"})]


def test_a_conflict_of_the_parent_taken_locally_moves_the_twin(sync, isolated, tmp_path):
    """Rule 902: with the local side taken, the next sync run unlinks the twin from the parent it has and links it
    under the twin of the local parent, and coduck gh sync diff then says that nothing differs."""
    store, twins = family(sync, isolated, {P: [C]})
    p, q, c = (twins[name] for name in (P, Q, C))
    sync.github.sub_issue(q, c)
    report(sync, tmp_path, status=(3,))

    taken = sync.run(tmp_path, "gh", "sync", "take", "3", "parent", "local")
    before = len(sync.github.requests())
    settled = report(sync, tmp_path)
    diff = sync.run(tmp_path, "gh", "sync", "diff", "3")
    named = sync.run(tmp_path, "gh", "sync", "diff", "3", "parent")

    assert (taken.status, taken.out) == (0, f"the next sync run writes the local parent of {C} to {c}\n")
    assert steps_sent(sync, before) == [asks(sync, c), unlinks(sync, q, c), asks(sync, c), links(sync, p, c)]
    assert of_parent(settled) == ([pushed(C, c, q, None), pushed(C, c, None, p)], [])
    assert (children_of(store, P, twins), sync.github.parent_of(c), base_of(C), settled["status"]) == ([C], p, Base(P, p), 0)
    assert (diff.status, diff.out) == (0, f"{C} and {c}: no sync attribute differs\n")
    assert named.out.splitlines() == [f"{C} and {c}", "parent", f"  local   {P}", f"  github  {p}", f"  base    {P} locally, {p} on GitHub"]


def test_a_conflict_of_the_parent_stays_an_open_item_where_the_rest_of_its_pair_is_merged_anew(sync, isolated, tmp_path, monkeypatch):
    """Rule 902: the open item of a conflict of `parent` is that of the plan, whatever becomes of the other sync
    attributes of its pair. A plan that merges a pair it found as a sync run does, as one whose milestone the
    repository lacks, keeps the conflict of its parent; and so does a sync run that merges a pair again because its
    twin changed between the look and the write: the conflict is in its report, it ends with 3, and coduck gh sync
    take settles it."""
    store, twins = family(sync, isolated, {P: [C]}, more={C: local(C, None, milestone="1.0")})
    q, c = twins[Q], twins[C]
    sf.hand_commit(store, {f"issues/{C}.md": local(C, c, milestone="1.0")}, when=None)
    sync.github.sub_issue(q, c)
    conflict = {"kind": "conflict", "local": C, "github": c, "attribute": "parent", "since": None}

    first = planned(sync, tmp_path)
    report(sync, tmp_path, status=(3,))
    sf.hand_commit(store, {f"issues/{C}.md": sf.issue("The height of a row", product=ONE, state="todo", twin=c, milestone="1.0")}, when=None)
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sync.github.edit(c, body="Written meanwhile.")
    run_.keep(look)
    run_.carry(look, plan)
    status = run_.report(plan)
    taken = sync.run(tmp_path, "gh", "sync", "take", "3", "parent", "github")

    found = json.loads(out.getvalue())
    assert conflict in first["open_items"]
    assert [(one["attribute"], one["to"]) for one in found["pushed"]] == [("title", "The height of a row")] and C in run_.remerged
    assert (status, [one | {"since": None} for one in found["open_items"] if one["attribute"] == "parent"]) == (3, [conflict])
    assert (taken.status, taken.err) == (0, "")


# ==== rule 903: one parent on GitHub, several in CoDuck


def test_of_several_local_parents_the_one_on_github_is_merged_and_the_others_are_named_in_every_report(sync, isolated, tmp_path):
    """Rule 903: a local issue that is a child of several pairs is merged with the one whose twin is the parent on
    GitHub. The other local relations stay as they are, on the local side alone, and each report names them in a
    list of its own, `local_parents`, with the child, its twin and that parent, in its lines and with -j, at every
    sync run and with exit 0: they are no open item and no failure."""
    store, twins = family(sync, isolated, {P: [C], Q: [C]})
    q, c = twins[Q], twins[C]
    sync.github.sub_issue(q, c)
    before = len(sync.github.requests())

    first = report(sync, tmp_path)
    lines = run(sync, tmp_path, "-y")

    assert first["local_parents"] == [{"local": C, "github": c, "parent": P}] and of_parent(first) == ([], [])
    assert (lines.status, [line for line in lines.out.splitlines() if line.startswith("  ")]) == (0, [f"  parent left local  {C}  {c}  {P}"])
    assert lines.out.splitlines()[-1] == "Nothing is left."
    assert (children_of(store, P, twins), children_of(store, Q, twins), sync.github.parent_of(c), base_of(C)) == ([C], [C], q, Base(Q, q))
    assert steps_sent(sync, before) == [] and (first["status"], first["open_items"], first["failures"]) == (0, [], [])


def test_of_several_local_parents_the_first_by_name_is_linked_where_the_twin_has_none(sync, isolated, tmp_path):
    """Rule 903: where the twin has no parent, the first of the local parents by the order of names is merged: the
    twin is linked under its twin, and the other is named as left alone. Once that first relation is removed
    locally, the twin is moved under the twin of the one that is left, and nothing is left alone."""
    store, twins = family(sync, isolated, {P: [C], Q: [C]})
    p, q, c = (twins[name] for name in (P, Q, C))

    first = report(sync, tmp_path)
    edited(store, twins, {P: []})
    second = report(sync, tmp_path)

    assert (of_parent(first), first["local_parents"]) == (([pushed(C, c, None, p)], []), [{"local": C, "github": c, "parent": Q}])
    assert (of_parent(second), second["local_parents"]) == (([pushed(C, c, p, None), pushed(C, c, None, q)], []), [])
    assert (sync.github.parent_of(c), base_of(C), second["status"]) == (q, Base(Q, q), 0)


def test_a_twin_that_a_colleague_unlinked_is_linked_under_the_local_parent_that_is_left(sync, isolated, tmp_path):
    """Rule 903: the twin of a local issue with several local parents is a sub-issue of the twin of one of them
    while it has any. A colleague who unlinks the twin on GitHub takes the local issue out of the children of the
    parent that was merged, and the local parent that is left is then the one merged: the next round of the sync
    run links the twin under its twin. The twin is free once it was unlinked on GitHub for each local parent."""
    store, twins = family(sync, isolated, {P: [C], Q: [C]})
    q, c = twins[Q], twins[C]
    report(sync, tmp_path)

    sync.github.unlink(c)
    found = report(sync, tmp_path)
    after = (children_of(store, P), children_of(store, Q), sync.github.parent_of(c), base_of(C))
    sync.github.unlink(c)
    freed = report(sync, tmp_path)

    assert of_parent(found) == ([pushed(C, c, None, q)], [pushed(C, c, P, None)])
    assert (after, found["local_parents"], found["status"]) == (([], [C], q, Base(Q, q)), [], 0)
    assert of_parent(freed) == ([], [pushed(C, c, Q, None)])
    assert (children_of(store, Q), sync.github.parent_of(c), base_of(C), freed["status"]) == ([], None, Base(None, None), 0)


# ==== rule 909: a parent that is no pair of a look


def test_a_parent_that_leaves_the_pairs_keeps_the_sync_base_of_its_children(sync, isolated, tmp_path):
    """Rule 909: a parent that left the sync sets is no pair of the looks that follow, and equals none on both
    sides, which is no change of either: while both sides hold the relation, the sync base of the child stays. A
    colleague who unlinks the twin meanwhile changed GitHub's side alone, and nothing is written while the parent
    is away. Once the parent is a pair again, the local issue is taken out of its children, as for any sub-issue
    that was removed on GitHub: the relation does not come back from the local side."""
    sync.github.repo(WORK)
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo", labels=["work"]) for name in (P, C)}
    p, c = twins[P], twins[C]
    sync.github.sub_issue(p, c)
    store = gs.seeded(isolated, {P: local(P, p, [C], labels=["work"]), C: local(C, c, labels=["work"])})
    sync.registered(NAME, gs.coduck_config(more='[sync]\nrelations = ["children"]\n\n[sync.filters]\nlabels = { any = ["work"] }\n'))
    first = (report(sync, tmp_path)["status"], base_of(C))

    sf.hand_commit(store, {f"issues/{P}.md": local(P, p, [C])}, when=None)
    sync.github.edit(p, labels=[])
    away = report(sync, tmp_path)
    kept = base_of(C)
    sync.github.unlink(c)
    unlinked = report(sync, tmp_path)
    still = (base_of(C), children_of(store, P))
    sf.hand_commit(store, {f"issues/{P}.md": local(P, p, [C], labels=["work"])}, when=None)
    sync.github.edit(p, labels=["work"])
    back = report(sync, tmp_path)

    assert (first, kept, still) == ((0, Base(P, p)), Base(P, p), (Base(P, p), [C]))
    assert [(of_parent(one), one["open_items"], one["failures"], one["status"]) for one in (away, unlinked)] == [(([], []), [], [], 0)] * 2
    assert of_parent(back) == ([], [pushed(C, c, P, None)])
    assert (children_of(store, P), sync.github.parent_of(c), base_of(C), back["status"]) == ([], None, Base(None, None), 0)
    assert sent(sync, 0, LINK, UNLINK) == []


def test_a_child_that_moved_while_its_parent_was_no_pair_is_moved_on_github_once_the_parent_is_a_pair_again(sync, isolated, tmp_path):
    """Rules 906 and 909: a local issue that moves to another parent while the parent of its sync base is no pair
    asks for a link, which the parent that the twin still has stops: that parent is outside the pairs of the look,
    and no step names it. That is a failure which stays while it is so, with no request of a step. Once the parent
    is a pair again, the issue that stopped the link is outside the pairs no more, so the failure goes: the merge
    against the sync base, which stayed, finds the move that the local side made, and the twin is unlinked from the
    twin of the old parent and linked under that of the new one. Nothing is left, and the next sync run does
    nothing."""
    sync.github.repo(WORK)
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo", labels=["work"]) for name in (P, Q, C)}
    p, q, c = (twins[name] for name in (P, Q, C))
    sync.github.sub_issue(p, c)
    store = gs.seeded(isolated, {P: local(P, p, [C], labels=["work"]), Q: local(Q, q, labels=["work"]), C: local(C, c, labels=["work"])})
    sync.registered(NAME, gs.coduck_config(more='[sync]\nrelations = ["children"]\n\n[sync.filters]\nlabels = { any = ["work"] }\n'))
    first = (report(sync, tmp_path)["status"], base_of(C))

    sf.hand_commit(store, {f"issues/{P}.md": local(P, p), f"issues/{Q}.md": local(Q, q, [C], labels=["work"])}, when=None)
    sync.github.edit(p, labels=[])
    away = report(sync, tmp_path, status=(3,))
    kept = (kept_failures(), base_of(C))
    before = len(sync.github.requests())
    still = report(sync, tmp_path, status=(3,))
    quiet = steps_sent(sync, before)
    sf.hand_commit(store, {f"issues/{P}.md": local(P, p, labels=["work"])}, when=None)
    sync.github.edit(p, labels=["work"])
    before = len(sync.github.requests())
    back = report(sync, tmp_path)
    moved = (steps_sent(sync, before), sync.github.parent_of(c), base_of(C), kept_failures())
    again = report(sync, tmp_path)

    assert first == (0, Base(P, p))
    assert (of_parent(away), away["failures"]) == (([], []), [{"local": C, "github": c, "attribute": "parent", "step": "link", "answer": under_another(p, C, Q), "other": {"local": Q, "github": q}}])
    assert kept == ([(C, SLOT, Q, stopped_by(p))], Base(P, p))
    assert ([(one["kind"], one["local"], one["attribute"]) for one in still["open_items"]], still["failures"], quiet) == ([("failure", C, "parent")], [], [])
    assert of_parent(back) == ([pushed(C, c, p, None), pushed(C, c, None, q)], [])
    assert moved == ([asks(sync, c), unlinks(sync, p, c), asks(sync, c), links(sync, q, c)], q, Base(Q, q), [])
    assert (back["status"], back["open_items"], back["failures"]) == (0, [], [])
    assert (again["status"], of_parent(again), again["open_items"], children_of(store, P), children_of(store, Q)) == (0, ([], []), [], [], [C])
    assert never_replaces(sync) and sync.github.unsent() == []


# ==== rule 902: a sync config that takes the place of another


@pytest.mark.parametrize("synced", [True, False], ids=["the old one synced the children", "the old one synced no relation"])
def test_a_sync_config_that_takes_the_place_of_another_goes_on_from_what_it_kept_of_the_parents(sync, isolated, tmp_path, synced):
    """Rule 902: the sync base and the failures of `parent` are kept under the name of a sync config. coduck gh
    sync new -r OLD hands those of OLD to the sync config that takes its place, where both sync the children: so
    a relation that a colleague removed on GitHub while OLD synced it is removed locally by the new one, and does
    not come back from the local side, and a failure that stays is no failure anew. Where OLD synced no relation
    there is nothing to hand over: the first sync run of the new one merges each relation for the first time, and
    one that only one side holds is made on the other."""
    sync.github.repo(NOTES)
    away = sync.github.issue(NOTES, "In another repository")
    store, twins = family(sync, isolated, {P: [C, X]}, config=gs.coduck_config(more=CHILDREN if synced else ""), names=(P, C, X))
    p, c, x = (twins[name] for name in (P, C, X))
    sync.github.sub_issue(away, x)
    report(sync, tmp_path, status=(3,) if synced else (0,))
    before = (sync.github.parent_of(c), kept_failures())
    sync.github.unlink(c)

    sync.registered("next", gs.coduck_config(more=CHILDREN), "-r", NAME)
    handed = ({name: one.base.get("parent next") for one in syncdb.Db().pairs(STORE) for name in [one.local]}, [SLOT in one.base for one in syncdb.Db().pairs(STORE)], kept_failures())
    found = report(sync, tmp_path, name="next", status=(3,))

    words = {"local": X, "github": x, "attribute": "parent", "step": "link", "answer": under_another(away, X), "other": {"local": P, "github": p}}
    if synced:
        assert before == (p, [(X, SLOT, P, stopped_by(away))])
        assert handed == ({P: Base(None, None), C: Base(P, p), X: None}, [False] * 3, [(X, "parent next", P, stopped_by(away))])
        assert (of_parent(found), found["failures"]) == (([], [pushed(C, c, P, None)]), [])
        assert (children_of(store, P), sync.github.parent_of(c)) == ([X], None)
    else:
        assert before == (None, [])
        assert handed == ({P: None, C: None, X: None}, [False] * 3, [])
        assert (of_parent(found), found["failures"]) == (([pushed(C, c, None, p)], []), [words])
        assert (children_of(store, P), sync.github.parent_of(c)) == ([C, X], p)
    assert ([(one["kind"], one["local"], one["attribute"]) for one in found["open_items"]], kept_failures()) == ([("failure", X, "parent")], [(X, "parent next", P, stopped_by(away))])
    assert never_replaces(sync) and sync.github.unsent() == []


# ==== rule 907: a relation never brings an issue into a sync set


def test_a_relation_whose_other_end_is_no_pair_is_synced_on_neither_side(sync, isolated, tmp_path):
    """Rule 907: a child of a local issue that the sync config does not pair stays a child locally, and that issue
    gets no twin for it; a twin that is a sub-issue of an issue that is no twin of a pair stays where it is, and
    that issue gets no local issue for it. Nothing is created, nothing is linked or unlinked, nothing fails, and
    the sync run ends with 0."""
    sync.github.repo(NOTES)
    away = sync.github.issue(NOTES, "In another repository")
    store, twins = family(sync, isolated, {X: [P]}, names=(P, C), more={X: local(X, None, [P], state="inbox")})
    sync.github.sub_issue(away, twins[C])
    before = len(sync.github.requests())

    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    assert (found["created"], of_parent(found), found["failures"], found["open_items"], found["local_parents"], found["status"]) == ({"local": [], "github": []}, ([], []), [], [], [], 0)
    assert (again["status"], of_parent(again)) == (0, ([], []))
    assert steps_sent(sync, before) == [] and [one.op for one in sent(sync, before, "create")] == []
    assert (sync.github.parent_of(twins[C]), sync.github.parent_of(twins[P]), sf.file_at(store, f"issues/{X}.md")) == (away, None, local(X, None, [P], state="inbox"))
    assert ([base_of(name) for name in (P, C)], sorted(sf.files_at(store))) == ([Base(None, None)] * 2, sorted(["format", f"products/{ONE}.md", *(f"issues/{name}.md" for name in (P, C, X))]))


# ==== rules 905 and 906: an issue is never taken from another parent


def under_another(other: str, child: str = C, parent: str = P) -> str:
    """What the link of a twin that is a sub-issue of another issue is refused with."""
    return f"its twin is a sub-issue of {other} on GitHub, which gives an issue one parent, and the GitHub sync never takes an issue from another parent: unlink it from {other} there, or take {child} out of the children of {parent}"


def kept_failures() -> list[tuple[str, str | None, object, object]]:
    """The failures that the database keeps for the state repository of the tests: the local issue, the name it is
    kept under, and the form each side had."""
    return [(one["local"], one["attribute"], one["local_form"], one["github_form"]) for one in syncdb.Db().failures(STORE)]


def stopped_by(other: str) -> dict:
    """The form of the side of GitHub that the failure of a link is kept with which another issue stopped: that
    issue, and that it stopped the link."""
    return {"parent": other, "stopped": True}


def test_a_twin_under_an_issue_outside_the_pairs_stays_there_and_is_linked_once_it_is_freed(sync, isolated, tmp_path):
    """Rules 905 and 906: a twin that is a sub-issue of an issue outside the pairs is never taken from it. The
    look reads that parent with the request it sends anyway, so the plan holds no link that GitHub would refuse:
    it names the pair among the open items that a sync run would leave, as the failure it would be, in the words
    of that failure, which name the other parent. A sync run records that failure of `parent` of the pair, kept
    for the sync config with the local parent and that other parent, and sends no request for it. It stays while
    the twin has that parent: no step asks again and no link is sent. A twin that was moved under a third issue
    fails anew, in words that name that one. Once a colleague unlinked the twin, the next sync run links it, with
    no retry; and no request ever names what takes an issue from its parent."""
    sync.github.repo(NOTES)
    away, third = sync.github.issue(NOTES, "In another repository"), sync.github.issue(NOTES, "A third")
    twins = family(sync, isolated, {P: [C]})[1]
    p, c = twins[P], twins[C]
    sync.github.sub_issue(away, c)

    plan = planned(sync, tmp_path)
    lines = sync.run(tmp_path, "gh", "sync", "plan", NAME)
    before = len(sync.github.requests())
    first = report(sync, tmp_path, status=(3,))
    unasked = steps_sent(sync, before)
    kept = kept_failures()
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    quiet = (steps_sent(sync, before), [one.op for one in sent(sync, before, LOOK)])
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    sync.github.unlink(c)
    sync.github.sub_issue(third, c)
    before = len(sync.github.requests())
    moved = report(sync, tmp_path, status=(3,))
    tried = (steps_sent(sync, before), kept_failures())
    sync.github.unlink(c)
    before = len(sync.github.requests())
    mended = report(sync, tmp_path)

    assert ([one["step"] for one in plan["steps"]], plan["open_items"]) == (["found"] * 3, [{"kind": "failure", "local": C, "github": c, "attribute": "parent", "since": None, "other": {"local": P, "github": p}, "answer": under_another(away)}])
    assert (lines.status, lines.out.splitlines()[-2:]) == (0, ["A sync run would leave 1 open item:", f"  F {C} {c} parent {P} {p}: {under_another(away)}"])
    assert (first["failures"], unasked) == ([{"local": C, "github": c, "attribute": "parent", "step": "link", "answer": under_another(away), "other": {"local": P, "github": p}}], [])
    assert kept == [(C, SLOT, P, stopped_by(away))]
    assert ([(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], again["failures"], quiet) == ([("failure", C, "parent")], [], ([], [LOOK]))
    assert (status.status, status.out.splitlines()[1].split()[:4]) == (3, ["F", C, c, "parent"])
    assert (moved["failures"], tried) == ([{"local": C, "github": c, "attribute": "parent", "step": "link", "answer": under_another(third), "other": {"local": P, "github": p}}], ([], [(C, SLOT, P, stopped_by(third))]))
    assert (of_parent(mended), steps_sent(sync, before)) == (([pushed(C, c, None, p)], []), [asks(sync, c), links(sync, p, c)])
    assert (sync.github.parent_of(c), base_of(C), kept_failures(), mended["status"], mended["open_items"]) == (p, Base(P, p), [], 0, [])
    assert [one.op for one in sent(sync, 0, LINK, UNLINK)] == [LINK]
    assert never_replaces(sync) and sync.github.unsent() == []


def test_the_open_item_of_a_link_that_failed_names_the_parent(sync, isolated, tmp_path):
    """Rule 950: the open item of a failure of `parent` names the parent that the pair was to get, after the sync
    attribute, by its local issue and its twin, as the open item of `blocked-by` names its blocker. So do the
    lines and the document of a plan, also for a link that no sync run tried yet, the report of a sync run and
    its lines, coduck gh sync status, and the file STATUS of the folder of open items; with -j the open item
    holds it as `other`, with `local` and `github`, the key by which a failure of a report names the other issue
    of its relation. The words of a failure that no sync run made yet stand after the parent in the line of a
    plan."""
    sync.github.repo(NOTES)
    away = sync.github.issue(NOTES, "In another repository")
    twins = family(sync, isolated, {P: [C]})[1]
    p, c = twins[P], twins[C]
    sync.github.sub_issue(away, c)

    plan = planned(sync, tmp_path)
    plan_lines = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    first = report(sync, tmp_path, status=(3,))
    printed = run(sync, tmp_path, "-y").out.splitlines()
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    document = json.loads(sync.run(tmp_path, "gh", "sync", "status", "-j", NAME).out)
    lines = (Path(first["folder"]) / "STATUS").read_text().splitlines()
    later = planned(sync, tmp_path)
    later_lines = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()

    item = {"kind": "failure", "local": C, "github": c, "attribute": "parent"}
    named = {"local": P, "github": p}
    since = first["open_items"][0]["since"]
    assert plan["open_items"] == [item | {"since": None, "other": named, "answer": under_another(away)}]
    assert plan_lines[-2:] == ["A sync run would leave 1 open item:", f"  F {C} {c} parent {P} {p}: {under_another(away)}"]
    assert first["open_items"] == [item | {"since": since, "other": named}]
    assert printed[2:4] == ["1 open item:", f"  F {C} {c} parent {P} {p}"]
    assert (status.status, status.out.splitlines()[:2]) == (3, [f"sync config {NAME}: 1 open item", f"F  {C}  {c}  parent  {P}  {p}  since {since}"])
    assert document["open_items"] == [item | {"since": since, "other": named}]
    assert lines == [f"F {C} {c} parent {P} {p}"]
    assert (later["open_items"], later_lines[-2:]) == ([item | {"since": None, "other": named}], ["A sync run would leave 1 open item:", f"  F {C} {c} parent {P} {p}"])


def test_the_open_item_of_a_link_that_github_refused_names_the_parent_and_one_of_no_parent_names_none(sync, isolated, tmp_path):
    """Rule 950: the parent that an open item of `parent` names is the local parent that the failure was kept
    with, with the twin that the pairs cache holds for it: so that of a link which GitHub refused names the
    parent that the twin was to be linked under, in the report of the sync run that made the failure and in
    every plan, report and status after it. A failure that was kept with no local parent, as that of an unlink
    which GitHub refused after the local issue left its parent, names none."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    sync.github.refuse(ASK, 200, {"data": {"node": None}, "errors": [{"type": "FORBIDDEN", "message": "Resource not accessible by integration"}]})

    first = report(sync, tmp_path, status=(3,))
    plan = planned(sync, tmp_path)
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    sync.github.sub_issue(p, c)
    report(sync, tmp_path)
    edited(store, twins, {P: []})
    sync.github.refuse(UNLINK, 200, {"data": {"removeSubIssue": None}, "errors": [{"type": "FORBIDDEN", "message": "Resource not accessible by integration"}]})
    unlinked = report(sync, tmp_path, status=(3,))
    after = sync.run(tmp_path, "gh", "sync", "status", NAME)

    named = {"local": P, "github": p}
    assert ([one["step"] for one in first["failures"]], [one.get("other") for one in first["open_items"]], [one.get("other") for one in plan["open_items"]]) == (["link"], [named], [named])
    assert status.out.splitlines()[1].split()[:6] == ["F", C, c, "parent", P, p]
    assert ([one["step"] for one in unlinked["failures"]], kept_failures(), ["other" in one for one in unlinked["open_items"]]) == (["unlink"], [(C, SLOT, None, {"parent": p})], [False])
    assert after.out.splitlines()[1].split()[:5] == ["F", C, c, "parent", "since"]


def test_the_failure_of_a_link_goes_when_the_local_relation_is_removed_or_after_a_retry(sync, isolated, tmp_path):
    """Rule 906: the failure of a link stays only while the local issue has the parent it had. Once the local
    relation is removed, nothing is left to link: the failure goes and the sync run ends with 0, the twin where it
    was. And coduck gh sync retry ISSUE parent makes the next sync run try a failure again, which fails as before
    while the twin has that parent, with no request for the link."""
    sync.github.repo(NOTES)
    away = sync.github.issue(NOTES, "In another repository")
    store, twins = family(sync, isolated, {P: [C]})
    c = twins[C]
    sync.github.sub_issue(away, c)
    report(sync, tmp_path, status=(3,))

    retried = sync.run(tmp_path, "gh", "sync", "retry", "3", "parent")
    before = len(sync.github.requests())
    after_retry = report(sync, tmp_path, status=(3,))
    tried = steps_sent(sync, before)
    edited(store, twins, {P: []})
    before = len(sync.github.requests())
    removed = report(sync, tmp_path)

    assert (retried.status, retried.out, tried) == (0, f"the next sync run tries again what failed for {C}: parent\n", [])
    assert [(one["step"], one["answer"]) for one in after_retry["failures"]] == [("link", under_another(away))]
    assert [entry["run"] for entry in syncdb.Db().log(NAME) if entry["step"] == "retry"] == [after_retry["run"]]
    assert (removed["status"], removed["open_items"], removed["failures"], of_parent(removed), kept_failures()) == (0, [], [], ([], []), [])
    assert (steps_sent(sync, before), sync.github.parent_of(c), base_of(C)) == ([], away, Base(None, None))


def test_the_failure_of_a_link_goes_once_the_issue_that_stopped_it_is_the_twin_of_a_pair(sync, isolated, tmp_path):
    """Rule 906: the failure of a link that an issue outside the pairs stopped stays only while the look finds the
    link stopped by that issue. Once that issue is the twin of a pair, as one that came into the sync sets, the
    twin is a sub-issue of the twin of a pair, which the merge reads as it reads any: with no sync base, the local
    parent and that pair are two different parents, the conflict that coduck gh sync take settles. No failure is
    kept, and no link or unlink is sent."""
    sync.github.repo(WORK)
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo", labels=[] if name == Q else ["work"]) for name in (P, Q, C)}
    p, q, c = (twins[name] for name in (P, Q, C))
    sync.github.sub_issue(q, c)
    store = gs.seeded(isolated, {P: local(P, p, [C], labels=["work"]), Q: local(Q, q), C: local(C, c, labels=["work"])})
    sync.registered(NAME, gs.coduck_config(more='[sync]\nrelations = ["children"]\n\n[sync.filters]\nlabels = { any = ["work"] }\n'))
    first = report(sync, tmp_path, status=(3,))
    kept = kept_failures()

    sf.hand_commit(store, {f"issues/{Q}.md": local(Q, q, labels=["work"])}, when=None)
    sync.github.edit(q, labels=["work"])
    before = len(sync.github.requests())
    inside = report(sync, tmp_path, status=(3,))
    after = (steps_sent(sync, before), kept_failures(), base_of(C))
    taken = sync.run(tmp_path, "gh", "sync", "take", "3", "parent", "github")
    settled = report(sync, tmp_path)

    assert ([(one["step"], one["answer"]) for one in first["failures"]], kept) == ([("link", under_another(q))], [(C, SLOT, P, stopped_by(q))])
    assert ([(one["kind"], one["local"], one["attribute"]) for one in inside["open_items"]], inside["failures"], of_parent(inside)) == ([("conflict", C, "parent")], [], ([], []))
    assert (after, taken.status) == (([], [], None), 0)
    assert of_parent(settled) == ([], [pushed(C, c, P, None), pushed(C, c, None, Q)])
    assert (children_of(store, P), children_of(store, Q), sync.github.parent_of(c), base_of(C), settled["status"]) == ([], [C], q, Base(Q, q), 0)
    assert sent(sync, 0, LINK, UNLINK) == [] and never_replaces(sync)


def test_the_failure_of_a_link_that_a_choice_asks_for_stays_while_an_issue_outside_the_pairs_stops_it(sync, isolated, tmp_path):
    """Rule 906: a look judges a failure of `parent` with the choices of the user, as the plan merges with them. A
    local issue that moved to another parent while a colleague moved its twin under an issue outside the pairs is a
    conflict. With `local` taken, the merge asks for a link, which that issue stops: a failure of the sync run that
    finds it so, kept as a stopped link. While nothing changes it is a failure that stays: each sync run that
    follows names it among its open items and not among what failed in it, writes no step into the sync log and
    sends no request of a step, and the choice waits."""
    sync.github.repo(NOTES)
    away = sync.github.issue(NOTES, "In another repository")
    store, twins = family(sync, isolated, {P: [C]})
    p, c = twins[P], twins[C]
    sync.github.sub_issue(p, c)
    first = (report(sync, tmp_path)["status"], base_of(C))

    edited(store, twins, {P: [], Q: [C]})
    sync.github.unlink(c)
    sync.github.sub_issue(away, c)
    conflict = report(sync, tmp_path, status=(3,))
    taken = sync.run(tmp_path, "gh", "sync", "take", "3", "parent", "local")
    stopped = report(sync, tmp_path, status=(3,))
    kept = kept_failures()
    before = len(sync.github.requests())
    later = [report(sync, tmp_path, status=(3,)) for _ in range(2)]

    assert first == (0, Base(P, p))
    assert ([(one["kind"], one["local"], one["attribute"]) for one in conflict["open_items"]], conflict["failures"], taken.status) == ([("conflict", C, "parent")], [], 0)
    assert (stopped["failures"], kept) == ([{"local": C, "github": c, "attribute": "parent", "step": "link", "answer": under_another(away, C, Q), "other": {"local": Q, "github": twins[Q]}}], [(C, SLOT, Q, stopped_by(away))])
    assert [([(one["kind"], one["local"], one["attribute"]) for one in found["open_items"]], found["failures"]) for found in later] == [([("failure", C, "parent")], [])] * 2
    assert [(entry["run"], entry["result"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "link"] == [(stopped["run"], "begun"), (stopped["run"], "failed")]
    assert (steps_sent(sync, before), kept_failures(), base_of(C), sync.github.parent_of(c)) == ([], kept, Base(P, p), away)
    assert [(one["local"], one["attribute"], one["kind"], one["side"]) for one in syncdb.Db().waiting(STORE)] == [(C, "parent", "take", "local")]
    assert sent(sync, 0, LINK, UNLINK) == [] and never_replaces(sync) and sync.github.unsent() == []


def test_a_failure_whose_step_learnt_no_parent_stays_only_while_the_twin_has_the_parent_that_the_look_read(sync, isolated, tmp_path):
    """Rule 906: a step whose request for the parent of the twin GitHub refused learnt no parent. Its failure is
    kept with the parent that the look read, here none, so that the one judgement holds for it too: it stays while
    the twin has that parent, with no request for a step, and goes once the twin has another, here the wanted one
    that a colleague linked it under, after which both sides say the same and nothing is left."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    sync.github.refuse(ASK, 200, {"data": {"node": None}, "errors": [{"type": "FORBIDDEN", "message": "Resource not accessible by integration"}]})

    first = report(sync, tmp_path, status=(3,))
    kept = kept_failures()
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    quiet = steps_sent(sync, before)
    sync.github.sub_issue(p, c)
    mended = report(sync, tmp_path)

    assert [(one["step"], one["answer"]) for one in first["failures"]] == [("link", "GitHub refused: Resource not accessible by integration")]
    assert kept == [(C, SLOT, P, {"parent": None})]
    assert ([(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], again["failures"], quiet) == ([("failure", C, "parent")], [], [])
    assert (mended["status"], mended["open_items"], mended["failures"], of_parent(mended), kept_failures(), base_of(C)) == (0, [], [], ([], []), [], Base(P, p))
    assert sent(sync, 0, LINK, UNLINK) == []


def test_a_move_whose_unlink_github_refused_is_a_failure_that_stays_and_is_not_sent_again(sync, isolated, tmp_path):
    """Rule 906: a failure that names a parent and is none of a link which that parent stopped stays while both
    sides are as they were, though that parent is the twin of a pair and the one that the sync base holds. The
    unlink of a move that GitHub refused is kept with the new local parent and the parent that the twin has, as no
    stopped link: the next sync run sends no request of a step for it, and after coduck gh sync retry ISSUE parent
    the move is made."""
    store, twins = family(sync, isolated, {P: [C]})
    p, q, c = (twins[name] for name in (P, Q, C))
    sync.github.sub_issue(p, c)
    report(sync, tmp_path)
    edited(store, twins, {P: [], Q: [C]})
    sync.github.refuse(UNLINK, 200, {"data": {"removeSubIssue": None}, "errors": [{"type": "FORBIDDEN", "message": "Resource not accessible by integration"}]})

    first = report(sync, tmp_path, status=(3,))
    kept = (kept_failures(), base_of(C), sync.github.parent_of(c))
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    quiet = steps_sent(sync, before)
    retried = sync.run(tmp_path, "gh", "sync", "retry", "3", "parent")
    before = len(sync.github.requests())
    mended = report(sync, tmp_path)

    assert [(one["step"], one["answer"]) for one in first["failures"]] == [("unlink", "GitHub refused: Resource not accessible by integration")]
    assert kept == ([(C, SLOT, Q, {"parent": p})], Base(P, p), p)
    assert ([(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], again["failures"], quiet) == ([("failure", C, "parent")], [], [])
    assert (retried.status, steps_sent(sync, before)) == (0, [asks(sync, c), unlinks(sync, p, c), asks(sync, c), links(sync, q, c)])
    assert (of_parent(mended), sync.github.parent_of(c), base_of(C), kept_failures(), mended["status"]) == (([pushed(C, c, p, None), pushed(C, c, None, q)], []), q, Base(Q, q), [], 0)


def test_a_loop_is_carried_to_github_link_by_link_until_github_refuses_the_link_that_closes_it(sync, isolated, tmp_path):
    """Rule 906: a loop among the local issues, each a child of the next, is carried to GitHub link by link, and
    GitHub refuses the link that would close it: that one is a failure of `parent` with GitHub's words, kept with
    no parent, since the twin has none, which stays while the twin has none and the local issue that parent, and
    goes once the local relation is removed. CoDuck names the loop among its issues itself."""
    store, twins = family(sync, isolated, {P: [C], Q: [P], C: [Q]})
    p, q, c = (twins[name] for name in (P, Q, C))

    first = report(sync, tmp_path, status=(3,))
    kept = kept_failures()
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    edited(store, twins, {P: []})
    mended = report(sync, tmp_path)

    refused = f"GitHub refused: Failed to add sub-issue #{c.rpartition('#')[2]} to parent #{p.rpartition('#')[2]}. Sub issue may not create a circular dependency"
    assert of_parent(first) == ([pushed(P, p, None, q), pushed(Q, q, None, c)], [])
    assert first["failures"] == [{"local": C, "github": c, "attribute": "parent", "step": "link", "answer": refused, "other": {"local": P, "github": p}}]
    assert (kept, kept_failures()) == ([(C, SLOT, P, {"parent": None})], [])
    assert (sync.github.parent_of(p), sync.github.parent_of(q), sync.github.parent_of(c)) == (q, c, None)
    assert (again["failures"], [(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], steps_sent(sync, before)) == ([], [("failure", C, "parent")], [])
    assert (mended["status"], mended["open_items"], of_parent(mended), [base_of(name) for name in (P, Q, C)]) == (0, [], ([], []), [Base(Q, q), Base(C, c), Base(None, None)])
    assert never_replaces(sync) and sync.github.unsent() == []


# ==== rule 905: what a step asks before it writes, and what it leaves


def going(monkeypatch: pytest.MonkeyPatch, as_json: bool = True) -> tuple[syncrun.Run, io.StringIO]:
    """A sync run of the sync config of the tests in the test's own process, with no pause after a write, and what
    it prints: its report as the document of -j, or as its lines."""
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    row, config = syncrun.at_home(NAME)
    out = io.StringIO()
    return syncrun.Run(syncrun.sides_of(NAME, row, config), syncrun.Asked("yes"), as_json, out), out


def last_entry(word: str) -> tuple[str, str | None]:
    """What the last entry of the last step of that word says of it, with its answer."""
    found = [entry for entry in syncdb.Db().log(NAME) if entry["step"] == word][-1]
    return found["result"], found["answer"]


def test_an_unlink_is_sent_only_for_a_twin_under_the_parent_that_the_sync_base_holds(sync, isolated, tmp_path, monkeypatch):
    """Rule 905: before it unlinks a twin, the step asks GitHub for the parent that the twin has now, and sends the
    unlink only where that is the parent which the sync base holds. A twin that a colleague moved under another
    issue since the look is not under that parent any more, and GitHub's side changed: nothing is sent, the step
    fails in words that say what it found, no failure is kept and the sync base stays, and the next look merges the
    parent anew."""
    store, twins = family(sync, isolated, {P: [C]})
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path)
    edited(store, twins, {P: []})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sync.github.unlink(c)
    sync.github.sub_issue(q, c)
    before = len(sync.github.requests())

    run_.keep(look)
    run_.carry(look, plan)
    status = run_.report(plan)
    after = report(sync, tmp_path, status=(3,))

    found = json.loads(out.getvalue())
    assert [one for one in plan.steps if one.step in syncplan.KIN] == [syncplan.Step("unlink", C, c, "parent", p, None, p, Base(None, None))]
    assert (steps_sent(sync, before)[:1], [one.op for one in sent(sync, before, UNLINK, LINK)]) == ([asks(sync, c)], [])
    assert last_entry("unlink") == ("failed", f"the twin was no sub-issue of {p} any more but one of {q}, so nothing was sent: GitHub changed since the look, and the next look merges the parent anew")
    assert (status, of_parent(found), [(one["step"], one["attribute"]) for one in found["failures"]], kept_failures()) == (3, ([], []), [("unlink", "parent")], [])
    assert sync.github.parent_of(c) == q
    assert [(one["kind"], one["local"], one["attribute"]) for one in after["open_items"]] == [("conflict", C, "parent")] and base_of(C) == Base(P, p)
    assert never_replaces(sync) and sync.github.unsent() == []


@pytest.mark.parametrize("as_json", [True, False], ids=["the document of -j", "the lines"])
def test_an_unlink_that_finds_the_twin_with_no_parent_sends_nothing_and_is_in_no_list(sync, isolated, tmp_path, monkeypatch, as_json):
    """Rules 891 and 905: an unlink whose twin a colleague unlinked since the look finds the twin as it was to
    leave it: the local issue is no child any more and the twin has no parent, so both sides agree. It sends
    nothing and is done, with the sync base of no parent on both sides; its last entry says what it found, the
    report lists it in no group, in its lines and in the document of -j alike, and the sync run ends with 0. The
    next sync run plans nothing and sends no request of a step."""
    store, twins = family(sync, isolated, {P: [C]})
    p, c = twins[P], twins[C]
    first = report(sync, tmp_path)
    edited(store, twins, {P: []})
    run_, out = going(monkeypatch, as_json)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sync.github.unlink(c)
    before = len(sync.github.requests())

    run_.keep(look)
    run_.carry(look, plan)
    status = run_.report(plan)
    left = (steps_sent(sync, before), base_of(C), kept_failures(), syncdb.Db().open_steps(NAME))
    before = len(sync.github.requests())
    next_plan = planned(sync, tmp_path)
    after = report(sync, tmp_path)

    assert [one for one in plan.steps if one.step in syncplan.KIN] == [syncplan.Step("unlink", C, c, "parent", p, None, p, Base(None, None))]
    assert last_entry("unlink") == ("done", f"the twin was no sub-issue of {p} any more, so nothing was sent")
    assert (status, left) == (0, ([asks(sync, c)], Base(None, None), [], []))
    if as_json:
        found = json.loads(out.getvalue())
        assert (found["pushed"], found["pulled"], found["failures"], found["open_items"], found["status"]) == ([], [], [], [], 0)
    else:
        assert out.getvalue().splitlines() == [f"sync run {first['run'] + 1} of {NAME}", "  nothing to write", f"folder: {syncdb.open_folder(NAME)}", "Nothing is left."]
    assert (next_plan["steps"], next_plan["open_items"], steps_sent(sync, before)) == ([], [], [])
    assert (after["status"], of_parent(after), after["failures"], after["open_items"]) == (0, ([], []), [], [])
    assert ([one.op for one in sent(sync, 0, LINK, UNLINK)], children_of(store, P), sync.github.parent_of(c)) == ([LINK], [], None)
    assert never_replaces(sync) and sync.github.unsent() == []


def test_a_move_goes_on_with_its_link_after_an_unlink_that_found_the_twin_with_no_parent(sync, isolated, tmp_path, monkeypatch):
    """Rules 891 and 905: a move is an unlink and a link, and the link is sent once the unlink is done. Where a
    colleague unlinked the twin since the look, the unlink finds it with no parent, sends nothing and is done, in
    no list of the report, with the sync base of no parent that an unlink leaves: so the link under the twin of the
    new parent is sent in the same sync run, and is the one step that the report lists."""
    store, twins = family(sync, isolated, {P: [C]})
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path)
    edited(store, twins, {P: [], Q: [C]})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sync.github.unlink(c)
    before = len(sync.github.requests())

    run_.keep(look)
    run_.carry(look, plan)
    status = run_.report(plan)

    found = json.loads(out.getvalue())
    assert [one.step for one in plan.steps if one.step in syncplan.KIN] == ["unlink", "link"]
    assert steps_sent(sync, before) == [asks(sync, c), asks(sync, c), links(sync, q, c)]
    assert (last_entry("unlink"), last_entry("link")) == (("done", f"the twin was no sub-issue of {p} any more, so nothing was sent"), ("done", None))
    assert (status, of_parent(found), found["failures"], found["open_items"]) == (0, ([pushed(C, c, None, q)], []), [], [])
    assert (sync.github.parent_of(c), base_of(C), children_of(store, Q), kept_failures()) == (q, Base(Q, q), [C], [])
    assert never_replaces(sync) and sync.github.unsent() == []


def test_a_link_that_finds_the_twin_under_the_wanted_parent_sends_nothing_and_is_in_no_list(sync, isolated, tmp_path, monkeypatch):
    """Rules 891 and 905: a link whose twin a colleague linked under the wanted parent since the look finds the
    twin as it was to leave it. It sends nothing and is done, with the sync base of the relation; its last entry
    says what it found, and the report lists it in no group."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sync.github.sub_issue(p, c)
    before = len(sync.github.requests())

    run_.keep(look)
    run_.carry(look, plan)
    status = run_.report(plan)

    found = json.loads(out.getvalue())
    assert steps_sent(sync, before) == [asks(sync, c)]
    assert last_entry("link") == ("done", f"the twin was a sub-issue of {p} already, so nothing was sent")
    assert (status, of_parent(found), found["failures"], found["open_items"], base_of(C)) == (0, ([], []), [], [], Base(P, p))


def test_a_link_whose_twin_came_under_another_issue_since_the_look_is_refused_by_the_step(sync, isolated, tmp_path, monkeypatch):
    """Rules 905 and 906: a plan holds a link only for a twin that the look read with no parent, so the step of a
    link finds its twin under another issue only where it came there between the look and the step. It asks for
    the parent of the twin first, sends no link, and fails in the words that name that issue, as a failure of
    `parent` kept with the local parent and that issue, which the next sync run leaves as it is, with no request
    of a step."""
    sync.github.repo(NOTES)
    away = sync.github.issue(NOTES, "In another repository")
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sync.github.sub_issue(away, c)
    before = len(sync.github.requests())

    run_.keep(look)
    run_.carry(look, plan)
    status = run_.report(plan)
    asked = steps_sent(sync, before)
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))

    found = json.loads(out.getvalue())
    assert [(one.step, one.after) for one in plan.steps if one.step in syncplan.KIN] == [("link", p)] and plan.answers == {}
    assert (status, asked, last_entry("link")) == (3, [asks(sync, c)], ("failed", under_another(away)))
    assert (found["failures"], kept_failures()) == ([{"local": C, "github": c, "attribute": "parent", "step": "link", "answer": under_another(away), "other": {"local": P, "github": p}}], [(C, SLOT, P, stopped_by(away))])
    assert ([(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], again["failures"], steps_sent(sync, before)) == ([("failure", C, "parent")], [], [])
    assert (sync.github.parent_of(c), never_replaces(sync), sync.github.unsent()) == (away, True, [])


def test_a_link_whose_twin_came_under_the_twin_of_another_pair_since_the_look_is_a_conflict_at_the_next_sync_run(sync, isolated, tmp_path, monkeypatch):
    """Rules 902 and 906: a link whose twin a colleague linked under the twin of another pair since the look is
    refused by the step as one under any other issue, and its failure is kept as that of a link which that issue
    stopped. That issue is the twin of a pair, so the next look does not find the link stopped: the failure goes,
    and the merge reads what both sides changed since the sync base, two different parents, which is the conflict
    that coduck gh sync take settles. No link and no unlink is sent."""
    store, twins = family(sync, isolated)
    q, c = twins[Q], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sync.github.sub_issue(q, c)

    run_.keep(look)
    run_.carry(look, plan)
    status = run_.report(plan)
    kept = kept_failures()
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    after = (steps_sent(sync, before), kept_failures(), base_of(C))
    taken = sync.run(tmp_path, "gh", "sync", "take", "3", "parent", "github")
    settled = report(sync, tmp_path)

    found = json.loads(out.getvalue())
    assert (status, last_entry("link"), [(one["step"], one["answer"]) for one in found["failures"]]) == (3, ("failed", under_another(q)), [("link", under_another(q))])
    assert kept == [(C, SLOT, P, stopped_by(q))]
    assert ([(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], again["failures"], after) == ([("conflict", C, "parent")], [], ([], [], Base(None, None)))
    assert of_parent(settled) == ([], [pushed(C, c, P, None), pushed(C, c, None, Q)])
    assert (taken.status, children_of(store, P), children_of(store, Q), sync.github.parent_of(c), base_of(C), settled["status"]) == (0, [], [C], q, Base(Q, q), 0)
    assert sent(sync, 0, LINK, UNLINK) == [] and never_replaces(sync) and sync.github.unsent() == []


def test_a_child_and_its_parent_that_one_sync_run_creates_are_linked_in_its_next_round(sync, isolated, tmp_path):
    """Rule 905: the steps of a parent stand after the creates, and a pair that the sync run creates is no pair of
    the plan that created it. A local issue and its child that have no twin yet both get one in the first round of
    a sync run, and the second round, which finds the two pairs, links the one twin under the other."""
    sync.github.repo(WORK)
    store = gs.seeded(isolated, {P: local(P, None, [C]), C: local(C)})
    sync.registered(NAME, gs.coduck_config(more=CHILDREN))

    found = report(sync, tmp_path)

    p, c = (one["github"] for one in sorted(found["created"]["github"], key=lambda one: one["local"]))
    ops = [one.op for one in sent(sync, 0, "create", *STEPS)]
    assert [one["local"] for one in found["created"]["github"]] == [P, C]
    assert of_parent(found) == ([pushed(C, c, None, p)], [])
    assert (ops, sync.github.parent_of(c), base_of(C), found["status"]) == (["create", "create", ASK, LINK], p, Base(P, p), 0)
    assert children_of(store, P) == [C]


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_link_that_was_cut_off_is_made_once(sync, isolated, tmp_path, when):
    """Rule 905: a sync run that stopped at the request which links a twin left its step open. The next sync run
    reads both sides and merges the parent again: where GitHub took the link before the stop, the look finds the
    twin under its parent, the step is ended as made and the sync base takes the relation; where the request never
    came, the step is ended as never made and the plan links the twin. Either way the twin is linked once."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    sync.github.cut(LINK, when)

    killed = run(sync, tmp_path, "-y")
    open_ = [(step[0]["step"], step[-1]["result"]) for step in syncdb.Db().open_steps(NAME)]
    found = report(sync, tmp_path)

    results = [entry["result"] for entry in syncdb.Db().log(NAME) if entry["step"] == "link"]
    assert (killed.status, open_) == (-9, [("link", "begun")])
    assert results == (["begun", "done"] if when == "after" else ["begun", "failed", "begun", "done"])
    assert of_parent(found) == ([pushed(C, c, None, p)], [])
    assert ([one.op for one in sent(sync, 0, LINK)], sync.github.parent_of(c), base_of(C), syncdb.Db().open_steps(NAME), found["status"]) == ([LINK], p, Base(P, p), [], 0)


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_move_whose_unlink_was_cut_off_is_carried_on_by_the_next_sync_run(sync, isolated, tmp_path, when):
    """Rule 905: a move is an unlink and a link, and a sync run that stopped at the request of the unlink left
    that step open. Where GitHub took the unlink before the stop, the next sync run finds the twin with no parent:
    it ends the step as made, with the sync base of no parent that the step leaves, and so merges the move on, as
    a link under the new parent, and no conflict. Where the request never came, the step is ended as never made
    and the plan holds the whole move. Either way the twin is unlinked once and linked once after the link of
    the first sync run."""
    store, twins = family(sync, isolated, {P: [C]})
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path)
    edited(store, twins, {P: [], Q: [C]})
    sync.github.cut(UNLINK, when)

    killed = run(sync, tmp_path, "-y")
    open_ = [(step[0]["step"], step[-1]["result"]) for step in syncdb.Db().open_steps(NAME)]
    found = report(sync, tmp_path)

    results = [entry["result"] for entry in syncdb.Db().log(NAME) if entry["step"] == "unlink"]
    assert (killed.status, open_) == (-9, [("unlink", "begun")])
    assert results == (["begun", "done"] if when == "after" else ["begun", "failed", "begun", "done"])
    assert of_parent(found) == ([pushed(C, c, p, None), pushed(C, c, None, q)], [])
    assert ([one.op for one in sent(sync, 0, LINK, UNLINK)], sync.github.parent_of(c), base_of(C)) == ([LINK, UNLINK, LINK], q, Base(Q, q))
    assert (syncdb.Db().open_steps(NAME), found["open_items"], found["failures"], found["status"]) == ([], [], [], 0)


def test_a_move_whose_local_step_was_cut_off_is_carried_on_by_the_next_sync_run(sync, isolated, tmp_path, monkeypatch):
    """Rule 905: a move that GitHub made is taken locally as a `remove-child` and an `add-child`. A sync run that
    stopped after it took the local issue out of the one list of children, before its step said so, left that step
    open. The next sync run finds the local issue no child of that parent: it ends the step as made, with the sync
    base of no parent, and adds the local issue to the children of the new parent, with no conflict."""
    store, twins = family(sync, isolated, {P: [C]})
    q, c = twins[Q], twins[C]
    sync.github.sub_issue(twins[P], c)
    report(sync, tmp_path)
    sync.github.unlink(c)
    sync.github.sub_issue(q, c)
    run_, _ = going(monkeypatch)
    plan = syncrun.planned(run_.sides, True)[1]
    run_.begin(next(one for one in plan.steps if one.step == "remove-child"))
    edited(store, twins, {P: []})

    open_ = [(step[0]["step"], step[-1]["result"]) for step in syncdb.Db().open_steps(NAME)]
    found = report(sync, tmp_path)

    assert ([one.step for one in plan.steps if one.step in syncplan.KIN], open_) == (["remove-child", "add-child"], [("remove-child", "begun")])
    assert of_parent(found) == ([], [pushed(C, c, P, None), pushed(C, c, None, Q)])
    assert (children_of(store, P), children_of(store, Q), base_of(C), sync.github.parent_of(c)) == ([], [C], Base(Q, q), q)
    assert (syncdb.Db().open_steps(NAME), found["open_items"], found["failures"], found["status"]) == ([], [], [], 0)


def test_a_sync_run_takes_its_own_link_as_made_while_github_still_answers_the_twin_without_its_parent(sync, isolated, tmp_path):
    """Rule 904: the sync takes its own write as made. A sync run that linked a twin reads both sides again, and
    where GitHub still answers that twin with no parent, the twin has the parent all the same; so has it for a
    sync run of the sync config that starts within the seconds of doubt, since the database keeps the write with
    its time. Nothing is unlinked and the local issue stays a child. Once those seconds are over, the answer of
    GitHub is read as it is."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    sync.github.lag_links(9)

    def ran(seconds: int) -> dict:
        made = subprocess.run(gh.syncing("gh", "sync", "run", "-j", "-y", NAME, DOUBT_SECONDS=seconds), cwd=tmp_path, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
        assert made.returncode == 0, (made.returncode, made.stdout, made.stderr)
        return json.loads(made.stdout)

    first, second = ran(600), ran(600)
    kept = (children_of(store, P), base_of(C))
    later = ran(0)

    assert (of_parent(first), of_parent(second), kept) == (([pushed(C, c, None, p)], []), ([], []), ([C], Base(P, p)))
    assert of_parent(later) == ([], [pushed(C, c, P, None)])
    assert ([one.op for one in sent(sync, 0, LINK, UNLINK)], sync.github.parent_of(c)) == ([LINK], p)


@pytest.mark.parametrize("word", ["link", "unlink"])
def test_a_link_or_an_unlink_whose_answer_was_lost_is_listed_as_written(sync, isolated, tmp_path, monkeypatch, capsys, word):
    """Rules 747, 891 and 905: GitHub took the link or the unlink of a step and its answer never came, so the step
    sends its request again: it asks for the parent of the twin first, finds the twin as the step was to leave it,
    and sends nothing more. The step wrote all the same, by its first request, so it is done with its sync base,
    the report lists it as pushed, and its last entry holds no answer."""
    store, twins = family(sync, isolated, {P: [C]} if word == "unlink" else {})
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [] if word == "unlink" else [C]})
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    api = coduck_gh.api
    lost = []
    mutation = "removeSubIssue" if word == "unlink" else "addSubIssue"

    def losing(method, path, body=None, headers=None):
        answer = api(method, path, body, headers)
        if not lost and isinstance(body, dict) and mutation in str(body.get("query")):
            lost.append(path)
            raise coduck_gh.Unreached("gh api got no answer: the connection was closed")
        return answer

    monkeypatch.setattr(coduck_gh, "api", losing)
    before = len(sync.github.requests())

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    said = capsys.readouterr()
    found = json.loads(said.out)
    write = unlinks(sync, p, c) if word == "unlink" else links(sync, p, c)
    assert (status, said.err, lost) == (0, "", ["graphql"])
    assert steps_sent(sync, before) == [asks(sync, c), write, asks(sync, c)]
    assert of_parent(found) == ([pushed(C, c, p, None) if word == "unlink" else pushed(C, c, None, p)], [])
    assert (last_entry(word), found["failures"], syncdb.Db().open_steps(NAME)) == (("done", None), [], [])
    assert (sync.github.parent_of(c), base_of(C)) == ((None, Base(None, None)) if word == "unlink" else (p, Base(P, p)))


def test_after_a_yes_an_issue_whose_parents_changed_since_the_plan_is_skipped(sync, isolated, tmp_path, monkeypatch):
    """Rule 905: after a yes at a terminal a sync run writes what its plan showed and no more. A local issue that
    became a child of another issue since the plan was made changed, as one whose values changed did: it is skipped
    and named, no step of its parent is taken, and the next sync run shows it."""
    store, twins = family(sync, isolated)
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    edited(store, twins, {P: [], Q: [C]})
    before = len(sync.github.requests())

    run_.held_to(plan)
    run_.keep(look)
    run_.carry(look, plan)
    run_.report(plan)
    during = steps_sent(sync, before)
    after = report(sync, tmp_path)

    found = json.loads(out.getvalue())
    assert [(one.step, one.local, one.after) for one in plan.steps if one.step in syncplan.KIN] == [("link", C, p)]
    assert (found["skipped"], of_parent(found), during) == ([{"local": C, "why": "it changed after the plan was made"}], ([], []), [])
    assert of_parent(after) == ([pushed(C, c, None, q)], [])
    assert (sync.github.parent_of(c), sync.github.sub_issues(p)) == (q, [])


def test_a_step_that_makes_a_relation_is_not_taken_where_the_twin_field_of_the_parent_changed(sync, isolated, tmp_path, monkeypatch):
    """Rule 905: a link names the twin of the local parent as the plan read it. Where the twin field of that
    parent changed while the sync run went, the parent is skipped and named, as every issue whose twin field
    changed is, and the link is not sent: the next sync run plans by the twin fields as they are then."""
    store, twins = family(sync, isolated)
    c = twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sf.hand_commit(store, {f"issues/{P}.md": local(P, None, [C])}, when=None)
    before = len(sync.github.requests())

    run_.keep(look)
    run_.carry(look, plan)
    run_.report(plan)

    found = json.loads(out.getvalue())
    assert [one["local"] for one in found["skipped"]] == [P]
    assert (steps_sent(sync, before), of_parent(found), sync.github.parent_of(c), base_of(C)) == ([], ([], []), None, Base(None, None))


def test_what_the_database_keeps_of_the_parents_in_another_form_is_read_as_nothing_kept(sync, isolated, tmp_path):
    """Rules 894 and 904: the database stays in format 1, so the versions that share it share its rows. What it
    keeps of the parents that a look read, and of the links that the sync runs made lately, is read as nothing kept
    where it is in another form than this version writes, as the time that the other rows of that table hold: no
    command ends with a traceback, a sync run goes by what GitHub answers and keeps both rows anew, and coduck gh
    sync diff says that the sync holds no parent of the pair until then."""
    twins = family(sync, isolated, {P: [C]})[1]
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    for source in (syncrun.PARENTS_READ, syncrun.PARENTS_WRITTEN):
        syncdb.Db().keep_read(NAME, source, "2026-12-15T16:03:35Z", None)

    diff = sync.run(tmp_path, "gh", "sync", "diff", "3", "parent")
    syncdb.Db().keep_read(NAME, syncrun.PARENTS_WRITTEN, json.dumps({c: [True, 4102444800.0], p: "under"}), None)
    syncdb.Db().keep_read(NAME, syncrun.PARENTS_READ, json.dumps({c: 7}), None)
    found = report(sync, tmp_path)
    again = sync.run(tmp_path, "gh", "sync", "diff", "3", "parent")

    assert (diff.status, diff.out, diff.err) == (1, "", f"coduck: the GitHub sync holds no parent of both {C} and {c} yet: the sync config {NAME} syncs it, and no sync run of it has read it from GitHub for the two; a sync run of {NAME} reads it, where the two are a pair that it merges\n")
    assert (found["status"], of_parent(found), found["failures"], sync.github.parent_of(c), base_of(C)) == (0, ([], []), [], p, Base(P, p))
    assert (again.status, again.out.splitlines()[2:4]) == (0, [f"  local   {P}", f"  github  {p}"])
    assert json.loads(str(syncdb.Db().read_of(NAME, syncrun.PARENTS_READ)[0])) == {twins[P]: None, twins[Q]: None, c: p}
