"""Rules 913 to 917: what blocks an issue, synced with the issues that block its twin. A sync config that names
`blocked-by` among its `relations` keeps, for its pairs, a local issue blocked by another exactly where its twin is
blocked by the twin of the other: the sync attribute `blocked-by` of the pair, a set that is merged by its members
against a sync base which is kept for the sync config. A look asks GitHub for the issues that block each twin of its
pairs in the request that asks for its parent, or in one of that kind. The steps `block` and `unblock` write GitHub,
by the node ids of the twin and of the blocker, and `add-blocker` and `remove-blocker` the local issue.

The first tests hold the sync config, the side of GitHub and the stand-in for GitHub of tests/ghapi.py; the rest
run the commands of a product sync, each in the child Python of tests/ghsyncfixtures.py with no pause after a write,
against that stand-in. No test reaches GitHub. The plan is held with Worlds made by hand in
tests/oracle/test_gh_sync_blocked_plan.py, and the project syncs in tests/oracle/test_gh_sync_blocked_projects.py."""

from __future__ import annotations

import io
import json
import tomllib
from pathlib import Path

import pytest

import ghapi
import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
from coduck import (
    cli,
    synccommands,
    syncconfig,
    syncdb,
    syncgithub,
    syncplan,
    syncrun,
    syncsetup,
)
from coduck import gh as coduck_gh
from coduck.syncvalues import Base
from conftest import Result

NAME = "work"
WORK, NOTES = gs.REPO, "acme/notes"
ONE = gs.PRODUCT
STORE = "coduck:default"
# What turns the sync of what blocks an issue on, alone and beside the children, and what the pairs cache keeps the
# sync base of it under.
BLOCKED = '[sync]\nrelations = ["blocked-by"]\n'
BOTH = '[sync]\nrelations = ["children", "blocked-by"]\n'
CHILDREN = '[sync]\nrelations = ["children"]\n'
SLOT = f"blocked-by {NAME}"
# What the stand-in takes the requests of blockers for: those of the twins of a look, asked with their parents or by
# themselves, those of one issue, and the two writes.
WITH_PARENTS, LOOK, OF_ONE, BLOCK, UNBLOCK = "parents", "blocked-by", "blocked-by-of", "add-blocked-by", "remove-blocked-by"
READS = (WITH_PARENTS, LOOK, OF_ONE)
WRITES = (BLOCK, UNBLOCK)
# The request for the parents of the twins of a look as CoDuck 1.10.0 sent it.
PARENTS_ALONE = "query SyncParents($ids: [ID!]!) { nodes(ids: $ids) { ... on Issue { id parent { id number repository { nameWithOwner } } } } }"
# What GitHub was seen to answer a blocker that it refuses.
TAKEN = "An error occurred while adding the blocking issue to the issue. Validation failed: Target issue has already been taken"
CYCLE = "Validation failed: this dependency would create a cycle where the target is already blocked by the source"
# The local issues of the tests, by their names, with the titles they and their twins have.
P, Q, C, X = "1-the-list", "2-the-rows", "3-the-height", "4-the-width"
# A time long before any that a test's sync run writes.
LONG_AGO = "2026-01-02T03:04:05+00:00"
TITLES = {P: "The list", Q: "The rows", C: "The height", X: "The width"}
NONE = frozenset()


@pytest.fixture
def sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> gs.Sync:
    """The stand-in for gh with its GitHub, also first on the PATH of the test's own process, for the tests that
    call the side of GitHub or a sync run themselves."""
    made = gs.started(tmp_path)
    for name, value in made.stand_in.env().items():
        monkeypatch.setenv(name, value)
    return made


def local(name: str, twin: str | None = None, blockers: tuple[str, ...] | list[str] = (), state: str = "todo", **fields) -> str:
    """The file of the local issue of the name, with its title, the issues that block it and its twin."""
    return sf.issue(TITLES[name], product=ONE, state=state, blocked_by=list(blockers), twin=twin, **fields)


def family(sync: gs.Sync, isolated, blockers: dict[str, list[str]] | None = None, config: str | None = None, names: tuple[str, ...] = (P, Q, C), more: dict[str, str] | None = None) -> tuple[Path, dict[str, str]]:
    """A state repository with the local issues named, each with a twin of its title in the repository of the tests
    and blocked by the issues given for it, and the smallest product sync that syncs what blocks an issue, or the
    one given, registered; answers the state repository and the twin of each local issue."""
    sync.github.repo(WORK)
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo") for name in names}
    store = gs.seeded(isolated, {name: local(name, twins[name], (blockers or {}).get(name, ())) for name in names} | (more or {}))
    sync.registered(NAME, gs.coduck_config(more=BLOCKED) if config is None else config)
    return store, twins


def edited(store: Path, twins: dict[str, str], blockers: dict[str, list[str]]) -> None:
    """Gives each local issue named the blockers given, as a person does, by one commit on main."""
    sf.hand_commit(store, {f"issues/{name}.md": local(name, twins.get(name), listed) for name, listed in blockers.items()}, when=None)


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


def asked(request: gh.Request) -> str:
    assert isinstance(request.body, dict)
    return request.body["query"]


def writes_sent(sync: gs.Sync, since: int) -> list[tuple[str, dict]]:
    """What the steps of blocked-by wrote to GitHub after the first `since` requests, each with its variables."""
    return [(one.op, variables(one)) for one in sent(sync, since, *WRITES)]


def node(sync: gs.Sync, address: str) -> str:
    return sync.github.state_of(address)["node_id"]


def blocks(sync: gs.Sync, issue: str, blocker: str) -> tuple[str, dict]:
    return (BLOCK, {"issue": node(sync, issue), "blocker": node(sync, blocker)})


def unblocks(sync: gs.Sync, issue: str, blocker: str) -> tuple[str, dict]:
    return (UNBLOCK, {"issue": node(sync, issue), "blocker": node(sync, blocker)})


def of_blockers(found: dict) -> tuple[list[dict], list[dict]]:
    """What a report holds of the sync attribute blocked-by: what was written to GitHub and what locally."""
    return [one for one in found["pushed"] if one["attribute"] == "blocked-by"], [one for one in found["pulled"] if one["attribute"] == "blocked-by"]


def written(name: str, twin: str, before: str | None, after: str | None) -> dict:
    return {"local": name, "github": twin, "attribute": "blocked-by", "from": before, "to": after}


def base_of(name: str, slot: str = SLOT) -> Base | None:
    """The sync base of blocked-by that the pairs cache keeps for the local issue, for the sync config of the tests."""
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


def kept_failures() -> list[tuple]:
    """The failures of blocked-by that the database keeps: the local issue, the name it is kept under, and the form
    each side was kept with."""
    return [(one["local"], one["attribute"], one["local_form"], one["github_form"]) for one in syncdb.Db().failures(STORE) if str(one["attribute"]).startswith("blocked-by")]


def refused(name: str, blocker: str, twin: str, slot: str = SLOT) -> tuple:
    """The failure of a `block` that GitHub refused, as the database keeps it: for the one blocker, under the name of
    the sync config and that blocker, with the local issue blocked by it and its twin not blocked by the twin of
    the blocker."""
    return (name, f"{slot} {blocker}", True, {"blocker": twin, "blocked": False})


def named(sync: gs.Sync, *addresses: str) -> tuple[syncgithub.Blocker, ...]:
    """The issues at the addresses as the side of GitHub gives the blockers of an issue."""
    return tuple(syncgithub.Blocker(node(sync, one), one) for one in addresses)


def going(monkeypatch: pytest.MonkeyPatch, as_json: bool = True) -> tuple[syncrun.Run, io.StringIO]:
    """A sync run of the sync config of the tests in the test's own process, with no pause after a write, and what
    it prints: its report as the document of -j, or as its lines."""
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    row, config = syncrun.at_home(NAME)
    out = io.StringIO()
    return syncrun.Run(syncrun.sides_of(NAME, row, config), syncrun.Asked("yes"), as_json, out), out


def last_entry(word: str) -> tuple[str, str | None]:
    """What the last entry of the last step of the word says of it, with its answer."""
    entry = [one for one in syncdb.Db().log(NAME) if one["step"] == word][-1]
    return entry["result"], entry["answer"]


# ==== rule 913: the sync config


def test_a_sync_config_names_each_of_the_two_relations_without_the_other():
    """Rule 913: `relations` under `[sync]` takes `blocked-by` beside `children`, each without the other, for a
    product and for a project of CoDuck; a sync config that names neither syncs none. The format stays 1, the two
    are the relations this version takes, and `blocked-by` is no sync attribute of `fields`. A folder of files is
    refused whichever relation it names, in words that name the key."""
    found = {name: syncconfig.checked(tomllib.loads(gs.coduck_config(more=more)), Path.home()) for name, more in (("blocked", BLOCKED), ("children", CHILDREN), ("both", BOTH), ("neither", ""))}

    assert {name: one.relations for name, one in found.items()} == {"blocked": frozenset({"blocked-by"}), "children": frozenset({"children"}), "both": frozenset({"children", "blocked-by"}), "neither": frozenset()}
    assert {name: (syncplan.syncs_blockers(one), syncplan.syncs_children(one)) for name, one in found.items()} == {"blocked": (True, False), "children": (False, True), "both": (True, True), "neither": (False, False)}
    assert len({one.fields for one in found.values()}) == 1 and "blocked-by" not in found["blocked"].fields
    assert (syncconfig.FORMAT, syncconfig.RELATIONS, syncconfig.BLOCKED_BY) == (1, ("children", "blocked-by"), "blocked-by")
    for more in (BLOCKED, BOTH):
        with pytest.raises(syncconfig.Invalid) as files:
            syncconfig.checked(tomllib.loads(gs.files_config(Path("/work/issues"), more=more)), Path.home())
        assert files.value.key == "sync.relations" and "a folder of files" in str(files.value)
    with pytest.raises(syncconfig.Invalid) as another:
        syncconfig.checked(tomllib.loads(gs.coduck_config(more='[sync]\nrelations = ["blocked-by", "blocks"]\n')), Path.home())
    assert another.value.key == "sync.relations.2" and "children or blocked-by" in str(another.value)


def test_new_refuses_blocked_by_for_a_folder_of_files_and_registers_it_for_coduck(sync, isolated, tmp_path):
    """Rule 913: coduck gh sync new takes a sync config that syncs what blocks the issues of CoDuck, and refuses
    one for a folder of files before it asks GitHub anything."""
    gs.seeded(isolated)
    sync.github.repo(WORK)
    folder = tmp_path / "issues"
    folder.mkdir()

    files = sync.run(tmp_path, "gh", "sync", "new", "files", sync.written("files", gs.files_config(folder, more=BLOCKED)))
    before = len(sync.github.requests())
    taken = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, gs.coduck_config(more=BLOCKED)))

    assert (files.status, before) == (1, 0) and "sync.relations: a relation between issues is synced for issues in CoDuck" in files.err
    assert taken.status == 0, taken.err
    assert syncdb.Db().config(NAME)[1].relations == frozenset({"blocked-by"})


def test_setup_offers_blocked_by_where_it_asks_which_relations_are_kept_equal(monkeypatch, capsys):
    """Rule 913: line 5 of the summary of setup opens what is kept equal, and asks, for issues in CoDuck, which
    relations between issues are kept equal as well, with a row for each of the two; the answer enters the sync
    config as `relations`, in the order typed."""
    setup = syncsetup.Setup()
    setup.thing = syncsetup.Thing("repository", WORK)
    setup.root, setup.store, setup.local, setup.remote, setup.statuses = "product", "coduck", {"product": ONE}, {"repo": WORK}, {WORK: None}
    monkeypatch.setattr("sys.stdin", io.StringIO("\n\nblocked-by, children\n\n"))

    setup.line_5()

    said = capsys.readouterr().out
    assert "Keep relations between issues equal as well? One, or both with a comma; Enter\n  for none.\n    children    the children of an issue, as its sub-issues on GitHub\n    blocked-by  the issues that block an issue\n" in said
    assert setup.sync == {"relations": ["blocked-by", "children"]}
    assert setup.config().relations == frozenset({"children", "blocked-by"})


# ==== rules 915 and 916: the side of GitHub, and the stand-in


def test_what_blocks_issues_is_asked_by_their_node_ids_with_their_parents_or_alone(sync):
    """Rule 915: one query of GraphQL names up to a hundred node ids and answers, for each, the issues that block
    it, each with its node id and its address, in the order GitHub gives them: with the parent of each, in the
    request that asks for the parents, or alone, in one request of that kind. 130 issues take two requests. An id
    that names no issue any more and one that names a pull request are in no answer, and no issue and no list is
    read."""
    sync.github.repo(WORK)
    sync.github.repo(NOTES)
    with sync.github.changing() as hub:
        made = [ghapi.make_issue(hub, WORK, f"Part {number}") for number in range(130)]
        away = ghapi.make_issue(hub, NOTES, "In another repository")
        ghapi.link(hub, made[0], made[1])
        ghapi.block(hub, made[1], made[2])
        ghapi.block(hub, made[1], away)
        ghapi.block(hub, made[120], made[0])
    pull, gone = sync.github.pull_request(WORK), sync.github.issue(WORK, "Told long ago")
    ids = [node(sync, address) for address in made]
    others = [node(sync, pull), node(sync, gone), "I_never"]
    sync.github.delete(gone)
    github = syncgithub.GitHub()
    left = sync.github.remaining()

    above, blockers = github.related(ids, True)
    alone = github.related([ids[1], *others], False)

    requests = sync.github.requests()
    assert above == {one: (made[0] if at == 1 else None) for at, one in enumerate(ids)}
    assert blockers == {one: (named(sync, made[2], away) if at == 1 else named(sync, made[0]) if at == 120 else ()) for at, one in enumerate(ids)}
    assert alone == ({}, {ids[1]: named(sync, made[2], away)})
    assert [(one.op, one.method, one.path) for one in requests] == [(WITH_PARENTS, "POST", "graphql")] * 2 + [(LOOK, "POST", "graphql")]
    assert [variables(one) for one in requests] == [{"ids": ids[:100]}, {"ids": ids[100:]}, {"ids": [ids[1], *others]}]
    assert all(asked(one).startswith("query ") and "blockedBy(first: 50)" in asked(one) and "hasNextPage" in asked(one) for one in requests)
    assert ["parent {" in asked(one) for one in requests] == [True, True, False]
    assert (github.related([], True), github.related([], False), len(sync.github.requests()), left - sync.github.remaining()) == (({}, {}), ({}, {}), 3, 3)
    assert sync.github.unsent() == []


def test_an_issue_that_more_than_fifty_issues_block_is_asked_about_by_itself(sync):
    """Rule 915: the request for the issues of node ids asks for the first fifty that block each, with whether
    there are more. An issue with more is asked about by itself, in pages of a hundred after a cursor, and every
    one of its blockers is given; one with fifty or fewer costs no further request."""
    sync.github.repo(WORK)
    with sync.github.changing() as hub:
        made = [ghapi.make_issue(hub, WORK, f"Part {number}") for number in range(160)]
        for blocker in made[10:60]:
            ghapi.block(hub, made[0], blocker)
        for blocker in made[10:]:
            ghapi.block(hub, made[1], blocker)
    ids = [node(sync, address) for address in made[:3]]
    github = syncgithub.GitHub()

    above, blockers = github.related(ids, False)

    requests = sync.github.requests()
    assert (above, [len(blockers[one]) for one in ids]) == ({}, [50, 150, 0])
    assert [one.address for one in blockers[ids[0]]] == made[10:60] and [one.address for one in blockers[ids[1]]] == made[10:]
    assert [one.op for one in requests] == [LOOK, OF_ONE, OF_ONE]
    assert [variables(one) for one in requests[1:]] == [{"issue": ids[1], "after": None}, {"issue": ids[1], "after": "100"}]
    assert all("blockedBy(first: 100, after: $after)" in asked(one) for one in requests[1:])
    assert github.blockers_of(ids[2]) == () and sync.github.unsent() == []


def test_a_blocker_is_added_and_removed_by_the_node_ids_of_the_two_issues(sync):
    """Rule 916: `addBlockedBy` and `removeBlockedBy` name the issue and its blocker by their node ids. GitHub
    refuses a blocker that the issue has already and one that the issue itself blocks, each in its own words, and
    answers the removal of a blocker that the issue does not have as done. Neither moves an update time."""
    sync.github.repo(WORK)
    p, c = sync.github.issue(WORK, "The list"), sync.github.issue(WORK, "The height")
    times = [sync.github.state_of(one)["updated_at"] for one in (p, c)]
    github = syncgithub.GitHub()

    github.add_blocker(node(sync, p), node(sync, c))
    first = sync.github.blocked_by(p)
    with pytest.raises(syncgithub.Refusal) as twice:
        github.add_blocker(node(sync, p), node(sync, c))
    with pytest.raises(syncgithub.Refusal) as cycle:
        github.add_blocker(node(sync, c), node(sync, p))
    github.remove_blocker(node(sync, p), node(sync, c))
    github.remove_blocker(node(sync, p), node(sync, c))

    assert (first, sync.github.blocked_by(p), sync.github.blocked_by(c)) == ([c], [], [])
    assert [(one.value.status, one.value.answer) for one in (twice, cycle)] == [(422, TAKEN), (422, CYCLE)]
    assert syncgithub.TAKEN_ALREADY in TAKEN and syncgithub.TAKEN_ALREADY not in CYCLE
    assert [(one.op, variables(one)) for one in sync.github.requests()] == [blocks(sync, p, c), blocks(sync, p, c), blocks(sync, c, p), unblocks(sync, p, c), unblocks(sync, p, c)]
    assert [sync.github.state_of(one)["updated_at"] for one in (p, c)] == times and sync.github.unsent() == []


def test_the_stand_in_takes_a_blocker_that_closes_a_cycle_of_three_issues(sync):
    """Rule 916: GitHub was seen to refuse a blocker of an issue that the blocker is blocked by, and to take one
    that closes a longer cycle, and the stand-in does the same: of three issues that block each other in a ring,
    the third blocker is taken, and the one that would make two of them block each other is refused."""
    sync.github.repo(WORK)
    a, b, c = (sync.github.issue(WORK, title) for title in ("The list", "The rows", "The height"))
    github = syncgithub.GitHub()

    for issue, blocker in ((a, b), (b, c), (c, a)):
        github.add_blocker(node(sync, issue), node(sync, blocker))
    with pytest.raises(syncgithub.Refusal) as back:
        github.add_blocker(node(sync, b), node(sync, a))

    assert [sync.github.blocked_by(one) for one in (a, b, c)] == [[b], [c], [a]]
    assert (back.value.status, back.value.answer) == (422, CYCLE)


def test_the_stand_in_answers_the_list_of_issues_anew_after_a_blocker_of_one_of_them_changed(sync):
    """Rule 915: adding and removing a blocker move the update time of neither issue, and GitHub was seen to
    answer the list of the issues of a repository anew after it all the same, and not as not modified: each entry
    of that list holds a count of the issues that block its issue and of those it blocks. The stand-in holds
    those two counts, so the tag of that list moves with a blocker that is added and with one that is removed,
    and a list with nothing changed is answered as not modified."""
    sync.github.repo(WORK)
    a, b = (sync.github.issue(WORK, title) for title in ("The list", "The rows"))
    github = syncgithub.GitHub()
    times = [sync.github.state_of(one)["updated_at"] for one in (a, b)]

    def counts() -> list[dict]:
        listed = coduck_gh.api("GET", f"repos/{WORK}/issues?state=all&per_page=100&sort=updated&direction=asc").body
        assert isinstance(listed, list)
        return [one["issue_dependencies_summary"] for one in listed]

    first = github.changed(WORK, None, None)
    same = github.changed(WORK, None, first.etag)
    github.add_blocker(node(sync, a), node(sync, b))
    blocked = github.changed(WORK, None, first.etag)
    held = counts()
    again = github.changed(WORK, None, blocked.etag)
    sync.github.unblock(a, b)
    freed = github.changed(WORK, None, blocked.etag)

    assert [(one.same, len(one.issues)) for one in (first, same, blocked, again, freed)] == [(False, 2), (True, 0), (False, 2), (True, 0), (False, 2)]
    assert (held, counts()) == ([{"blocked_by": 1, "blocking": 0}, {"blocked_by": 0, "blocking": 1}], [{"blocked_by": 0, "blocking": 0}] * 2)
    assert (len({first.etag, blocked.etag}), freed.etag) == (2, first.etag)
    assert [sync.github.state_of(one)["updated_at"] for one in (a, b)] == times and sync.github.unsent() == []


def answering(changed) -> syncgithub.GitHub:
    """A side of GitHub that reads each answer to an operation of GraphQL as `changed` gives it, from the body of
    the request and the body of the answer."""

    def answered(method, path, body=None, headers=None):
        answer = coduck_gh.api(method, path, body, headers)
        return coduck_gh.ApiAnswer(answer.status, answer.headers, changed(body, answer.body)) if isinstance(body, dict) and "query" in body else answer

    return syncgithub.GitHub(answered)


def test_a_page_of_blockers_that_names_a_cursor_already_sent_is_refused(sync):
    """Rule 915: the blockers of one issue are read page by page, each after the cursor that the answer before it
    named. An answer that names a cursor which was sent already would never end the read, so it is refused."""
    sync.github.repo(WORK)
    with sync.github.changing() as hub:
        made = [ghapi.make_issue(hub, WORK, f"Part {number}") for number in range(102)]
        for blocker in made[1:]:
            ghapi.block(hub, made[0], blocker)

    def again(asked_, answer):
        if "SyncBlockedByOf" in asked_["query"]:
            answer["data"]["node"]["blockedBy"]["pageInfo"] = {"hasNextPage": True, "endCursor": "100"}
        return answer

    with pytest.raises(syncgithub.Refusal) as refusal:
        answering(again).blockers_of(node(sync, made[0]))

    assert (refusal.value.status, refusal.value.answer) == (200, "the answer of GitHub cannot be read: it names a page of blockers that was read already")
    assert [variables(one)["after"] for one in sent(sync, 0, OF_ONE)] == [None, "100"]


def test_an_issue_that_is_gone_when_it_is_asked_about_by_itself_has_no_answer(sync):
    """Rule 915: an issue that more than fifty issues block is asked about by itself. One that was deleted between
    the request for the twins and that one has no answer, as an id that the first request could not resolve has
    none: it is in neither answer, the other issues are, and the look goes on."""
    sync.github.repo(WORK)
    with sync.github.changing() as hub:
        made = [ghapi.make_issue(hub, WORK, f"Part {number}") for number in range(53)]
        for blocker in made[2:]:
            ghapi.block(hub, made[0], blocker)
        ghapi.block(hub, made[1], made[2])
    ids = [node(sync, made[0]), node(sync, made[1])]

    def deleted(asked_, answer):
        if "SyncParents" in asked_["query"]:
            sync.github.delete(made[0])
        return answer

    github = answering(deleted)

    above, blockers = github.related(ids, True)

    assert (above, blockers) == ({ids[1]: None}, {ids[1]: named(sync, made[2])})
    assert [one.op for one in sync.github.requests()] == [WITH_PARENTS, OF_ONE]
    assert github.blockers_of(node(sync, sync.github.pull_request(WORK))) is None


@pytest.mark.parametrize("write", ["add_blocker", "remove_blocker"])
def test_a_write_of_a_blocker_that_is_answered_with_other_issues_has_failed(sync, write):
    """Rule 916: the answer to `addBlockedBy` and to `removeBlockedBy` names the issue and its blocker. One that
    names other issues than were sent is a write that failed."""
    sync.github.repo(WORK)
    p, c, x = (sync.github.issue(WORK, title) for title in ("The list", "The height", "The width"))
    sync.github.block(p, c)

    def other(asked_, answer):
        for root in ("addBlockedBy", "removeBlockedBy"):
            if isinstance(answer.get("data"), dict) and answer["data"].get(root):
                answer["data"][root]["blockingIssue"]["id"] = node(sync, p)
        return answer

    with pytest.raises(syncgithub.Refusal) as refusal:
        getattr(answering(other), write)(node(sync, p), node(sync, x if write == "add_blocker" else c))

    assert (refusal.value.status, refusal.value.answer) == (422, "GitHub answered the write of a blocker with other issues than were sent")


# ==== rule 915: what a look asks


LOOKS = [
    ("with the children too, one request asks for both", BOTH, [WITH_PARENTS], True),
    ("blocked-by alone, one request of that kind", BLOCKED, [LOOK], False),
    ("the children alone, the request of the parents as it was", CHILDREN, [WITH_PARENTS], None),
    ("neither, no request", "", [], None),
]


@pytest.mark.parametrize(("relations", "ops", "with_parents"), [case[1:] for case in LOOKS], ids=[case[0] for case in LOOKS])
def test_a_look_asks_for_what_blocks_each_twin_in_the_request_that_asks_for_its_parent(sync, isolated, tmp_path, relations, ops, with_parents):
    """Rule 915: a look of a sync config that syncs `blocked-by` asks GitHub for the issues that block each twin of
    its pairs, by their node ids in the order of the local issues: in the request that asks for the parents, where
    it syncs the children too, and else in one request of that kind which asks for no parent. A sync config that
    syncs the children alone sends the request for the parents as it was, and one that syncs neither sends none."""
    twins = family(sync, isolated, config=gs.coduck_config(more=relations))[1]
    sync.github.issue(WORK, "Nobody took this on", status="Backlog")
    before = len(sync.github.requests())

    planned(sync, tmp_path)

    found = sent(sync, before, *READS, *WRITES)
    assert [one.op for one in found] == ops
    assert [variables(one) for one in found] == [{"ids": [node(sync, twins[name]) for name in (P, Q, C)]}] * len(ops)
    if with_parents is None:
        assert [asked(one) for one in found] == [PARENTS_ALONE] * len(ops)
    else:
        assert ["blockedBy(first: 50)" in asked(one) and ("parent {" in asked(one)) == with_parents for one in found] == [True]
    assert sync.github.unsent() == []


def test_a_look_asks_for_what_blocks_more_than_a_hundred_twins_a_hundred_in_a_request(sync, isolated, tmp_path):
    """Rule 915: the twins of 101 pairs take two requests, of a hundred node ids and of one."""
    sync.github.repo(WORK)
    with sync.github.changing() as hub:
        made = [ghapi.make_issue(hub, WORK, f"Part {number}", status="Todo") for number in range(1, 102)]
    gs.seeded(isolated, {f"{number}-part-{number}": sf.issue(f"Part {number}", product=ONE, state="todo", twin=address) for number, address in enumerate(made, 1)})
    sync.registered(NAME, gs.coduck_config(more='[sync]\nfields = ["title", "state"]\nrelations = ["blocked-by"]\n'))
    before = len(sync.github.requests())

    found = planned(sync, tmp_path)

    ids = [node(sync, address) for address in made]
    assert len(found["sets"]["paired"]) == 101
    assert [variables(one) for one in sent(sync, before, LOOK)] == [{"ids": ids[:100]}, {"ids": ids[100:]}]


def test_a_twin_that_more_than_fifty_issues_block_is_asked_about_by_itself_and_all_of_them_are_merged(sync, isolated, tmp_path):
    """Rule 915: the look reads the first fifty issues that block each twin. A twin that more of them block is
    asked about by itself, so a blocker that stands after the fiftieth is merged as any other: the twin of a pair
    among them blocks the local issue too."""
    sync.github.repo(NOTES)
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    with sync.github.changing() as hub:
        for number in range(59):
            ghapi.block(hub, p, ghapi.make_issue(hub, NOTES, f"Elsewhere {number}"))
        ghapi.block(hub, p, c)
    before = len(sync.github.requests())

    found = report(sync, tmp_path)

    asked_ = [(one.op, variables(one)) for one in sent(sync, before, *READS)]
    assert asked_[:2] == [(LOOK, {"ids": [node(sync, twins[name]) for name in (P, Q, C)]}), (OF_ONE, {"issue": node(sync, p), "after": None})]
    assert of_blockers(found) == ([], [written(P, p, None, C)])
    assert (blockers_of(store, P), base_of(P), len(sync.github.blocked_by(p)), found["created"], found["status"]) == ([C], held((C,), (c,)), 60, {"local": [], "github": []}, 0)


# ==== rules 913 and 914: a sync config without blocked-by, and the first merge


@pytest.mark.parametrize("relations", ["", CHILDREN], ids=["no relation", "the children alone"])
def test_a_sync_config_that_does_not_name_blocked_by_asks_nothing_of_it_and_syncs_none(sync, isolated, tmp_path, relations):
    """Rule 913: on a state that holds blockers on both sides, a sync config that does not name `blocked-by` plans,
    sends and prints what it did before: its plan holds no step of a blocker, no request asks what blocks a twin or
    writes it, the request for the parents of a sync config that syncs the children is the one it was, the local
    blockers and those on GitHub stay as they are, and its report holds the lines it held before."""
    store, twins = family(sync, isolated, {P: [C]}, config=gs.coduck_config(more=relations))
    sync.github.block(twins[Q], twins[C])

    plan = planned(sync, tmp_path)
    first = run(sync, tmp_path, "-y")
    again = report(sync, tmp_path)

    assert [one["step"] for one in plan["steps"]] == ["found", "found", "found"] and plan["open_items"] == []
    assert first.out.splitlines() == [f"sync run 1 of {NAME}", *(f"  pair found         {name}  {twins[name]}" for name in (P, Q, C)), f"folder: {syncdb.open_folder(NAME)}", "Nothing is left."]
    assert (again["pushed"], again["pulled"], again["failures"], again["open_items"], again["status"]) == ([], [], [], [], 0)
    assert sent(sync, 0, LOOK, OF_ONE, *WRITES) == []
    assert {asked(one) for one in sent(sync, 0, WITH_PARENTS)} == ({PARENTS_ALONE} if relations else set())
    assert (blockers_of(store, P), sync.github.blocked_by(twins[Q]), sync.github.blocked_by(twins[P])) == ([C], [twins[C]], [])
    assert [pair.base.get(SLOT) for pair in syncdb.Db().pairs(STORE)] == [None, None, None]
    assert syncdb.Db().read_of(NAME, syncrun.BLOCKERS_READ) == (None, None)


FIRST = [
    ("neither side holds a blocker", [], [], ([], []), [], []),
    ("both sides hold the same blocker", [C], [C], ([], []), [C], [C]),
    ("the local side alone holds it, and the twin is blocked", [C], [], ([C], []), [C], [C]),
    ("GitHub alone holds it, and the local issue is blocked", [], [C], ([], [C]), [C], [C]),
    ("each side holds one of its own, and each gets the other", [C], [Q], ([C], [Q]), [C, Q], [C, Q]),
]


@pytest.mark.parametrize(("locally", "on_github", "wrote", "listed", "blocking"), [case[1:] for case in FIRST], ids=[case[0] for case in FIRST])
def test_the_first_sync_run_with_blocked_by_makes_each_side_hold_what_either_held(sync, isolated, tmp_path, locally, on_github, wrote, listed, blocking):
    """Rule 914: the first sync run of a sync config that syncs `blocked-by` finds pairs with no sync base of it,
    and gives each side what either holds: a blocker that one side alone holds is added on the other, nothing is
    removed, nothing waits, and after it both sides hold the same, which is the sync base."""
    store, twins = family(sync, isolated, {P: locally})
    p = twins[P]
    for name in on_github:
        sync.github.block(p, twins[name])

    found = report(sync, tmp_path)

    assert of_blockers(found) == ([written(P, p, None, twins[name]) for name in wrote[0]], [written(P, p, None, name) for name in wrote[1]])
    assert (blockers_of(store, P), sync.github.blocked_by(p)) == (listed, [twins[name] for name in sorted(blocking, key=lambda name: (name not in on_github, name))])
    assert [base_of(name) for name in (P, Q, C)] == [held(tuple(listed), tuple(twins[name] for name in blocking)), held(), held()]
    assert (found["status"], found["open_items"], found["failures"], found["conflicts"]) == (0, [], [], [])


# ==== rules 914 and 916: a product sync, in each direction


def test_a_blocker_that_is_added_and_removed_locally_is_added_and_removed_on_github(sync, isolated, tmp_path):
    """Rules 914 and 916: with a sync base, a blocker that was added to a local issue is added to its twin, by one
    request that names the twin and the twin of the blocker by their node ids, and one that was removed is removed
    there. No step asks GitHub anything before it writes, and the report lists each write as pushed, with the
    blocker by its address."""
    store, twins = family(sync, isolated)
    p, q, c = (twins[name] for name in (P, Q, C))
    first = report(sync, tmp_path)
    bases = [base_of(name) for name in (P, Q, C)]

    edited(store, twins, {P: [C, Q]})
    before = len(sync.github.requests())
    added = report(sync, tmp_path)
    for_add = (writes_sent(sync, before), sync.github.blocked_by(p), base_of(P))

    edited(store, twins, {P: [Q]})
    before = len(sync.github.requests())
    removed = report(sync, tmp_path)
    for_remove = (writes_sent(sync, before), sync.github.blocked_by(p), base_of(P))

    assert (of_blockers(first), bases) == (([], []), [held()] * 3)
    assert for_add == ([blocks(sync, p, q), blocks(sync, p, c)], [q, c], held((C, Q), (c, q)))
    assert of_blockers(added) == ([written(P, p, None, q), written(P, p, None, c)], [])
    assert for_remove == ([unblocks(sync, p, c)], [q], held((Q,), (q,)))
    assert of_blockers(removed) == ([written(P, p, c, None)], [])
    assert [(one["status"], one["failures"], one["open_items"]) for one in (added, removed)] == [(0, [], [])] * 2
    assert sent(sync, 0, "parent", "parents") == [] and sync.github.unsent() == []


def test_a_blocker_that_is_added_and_removed_on_github_is_added_and_removed_locally(sync, isolated, tmp_path):
    """Rules 914 and 916: with a sync base, an issue that came to block a twin and is the twin of a pair blocks the
    local issue too, added to its field `blocked-by` by the maker of coduck issue add under the name of the sync;
    one that blocks the twin no more is taken out of the field, by the maker of coduck issue remove. No request
    writes GitHub for it, and the report lists each write as pulled, with the blocker by its local name."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)

    sync.github.block(p, c)
    added = report(sync, tmp_path)
    for_add = (blockers_of(store, P), sf.subjects(store)[0], base_of(P))

    sync.github.unblock(p, c)
    removed = report(sync, tmp_path)
    for_remove = (blockers_of(store, P), sf.subjects(store)[0], base_of(P))

    assert for_add == ([C], f"add {C} to blocked-by of issue {P}", held((C,), (c,)))
    assert of_blockers(added) == ([], [written(P, p, None, C)])
    assert for_remove == ([], f"remove {C} from blocked-by of issue {P}", held())
    assert of_blockers(removed) == ([], [written(P, p, C, None)])
    assert sf.log(store)[0].author_name == "gh-sync"
    assert [(one["status"], one["failures"], one["open_items"]) for one in (added, removed)] == [(0, [], [])] * 2
    assert writes_sent(sync, 0) == [] and sync.github.blocked_by(p) == []


def test_a_blocker_added_on_each_side_in_one_look_stays_on_both(sync, isolated, tmp_path):
    """Rule 914: the set is merged by its members. A blocker that was added locally and another that was added on
    GitHub since the last sync run both stay: the one is added to the twin and the other to the local issue, in
    one sync run, and nothing is a conflict."""
    store, twins = family(sync, isolated)
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path)

    edited(store, twins, {P: [Q]})
    sync.github.block(p, c)
    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    assert of_blockers(found) == ([written(P, p, None, q)], [written(P, p, None, C)])
    assert (blockers_of(store, P), sync.github.blocked_by(p), base_of(P)) == ([Q, C], [c, q], held((C, Q), (c, q)))
    assert (found["status"], found["open_items"], found["conflicts"], of_blockers(again), again["status"]) == (0, [], [], ([], []), 0)


def test_a_blocker_that_is_no_pair_stays_on_its_side_and_is_never_removed(sync, isolated, tmp_path):
    """Rule 914: a local blocker that the sync config does not pair, as one in the inbox with no twin, and an issue
    on GitHub that blocks a twin and is the twin of no pair, as one in another repository, stay where they are:
    neither gets a counterpart, nothing is created, and neither is removed, also by the sync runs that add and
    remove a blocker which is a pair beside them."""
    sync.github.repo(NOTES)
    away = sync.github.issue(NOTES, "In another repository")
    store, twins = family(sync, isolated, {P: [X]}, names=(P, C), more={X: local(X, None, state="inbox")})
    p, c = twins[P], twins[C]
    sync.github.block(p, away)
    before = len(sync.github.requests())

    first = report(sync, tmp_path)
    edited(store, twins, {P: [X, C]})
    added = report(sync, tmp_path)
    edited(store, twins, {P: [X]})
    removed = report(sync, tmp_path)

    assert (first["created"], of_blockers(first), first["failures"], first["open_items"], first["status"]) == ({"local": [], "github": []}, ([], []), [], [], 0)
    assert (of_blockers(added), of_blockers(removed)) == (([written(P, p, None, c)], []), ([written(P, p, c, None)], []))
    assert writes_sent(sync, before) == [blocks(sync, p, c), unblocks(sync, p, c)] and [one.op for one in sent(sync, before, "create")] == []
    assert (blockers_of(store, P), sync.github.blocked_by(p), base_of(P)) == ([X], [away], held())
    assert sorted(sf.files_at(store)) == sorted(["format", f"products/{ONE}.md", *(f"issues/{name}.md" for name in (P, C, X))])


def test_a_local_issue_and_its_blocker_that_one_sync_run_creates_are_blocked_in_its_next_round(sync, isolated, tmp_path):
    """Rule 916: the steps of `blocked-by` stand after the creates, and a pair that the sync run creates is no pair
    of the plan that created it. A local issue and its blocker that have no twin yet both get one in the first
    round of a sync run, and the second round, which finds the two pairs, has the one twin blocked by the other."""
    sync.github.repo(WORK)
    store = gs.seeded(isolated, {P: local(P, None, [C]), C: local(C)})
    sync.registered(NAME, gs.coduck_config(more=BLOCKED))

    found = report(sync, tmp_path)

    p, c = (one["github"] for one in sorted(found["created"]["github"], key=lambda one: one["local"]))
    assert [one["local"] for one in found["created"]["github"]] == [P, C]
    assert of_blockers(found) == ([written(P, p, None, c)], [])
    assert ([one.op for one in sent(sync, 0, "create", *WRITES)], sync.github.blocked_by(p), base_of(P), found["status"]) == (["create", "create", BLOCK], [c], held((C,), (c,)), 0)
    assert blockers_of(store, P) == [C]


def test_a_sync_config_that_syncs_both_relations_carries_each_in_one_sync_run(sync, isolated, tmp_path):
    """Rules 914 and 916: a sync config that names `children` and `blocked-by` merges the parent and the blockers
    of each pair by themselves, from the one request of each look: a child is linked and a blocker is added in one
    sync run, the steps of the parent before those of the blockers, and each keeps a sync base of its own."""
    sync.github.repo(WORK)
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo") for name in (P, Q, C)}
    p, q, c = (twins[name] for name in (P, Q, C))
    gs.seeded(isolated, {P: sf.issue(TITLES[P], product=ONE, state="todo", children=[C], twin=p), Q: local(Q, q, [C]), C: local(C, c)})
    sync.registered(NAME, gs.coduck_config(more=BOTH))
    before = len(sync.github.requests())

    found = report(sync, tmp_path)

    asked_ = sent(sync, before, *READS)
    assert found["pushed"] == [{"local": C, "github": c, "attribute": "parent", "from": None, "to": p}, written(Q, q, None, c)]
    assert (sync.github.parent_of(c), sync.github.blocked_by(q), base_of(Q), base_of(C, f"parent {NAME}")) == (p, [c], held((C,), (c,)), Base(P, p))
    assert {one.op for one in asked_} == {WITH_PARENTS} and all("blockedBy(first: 50)" in asked(one) and "parent {" in asked(one) for one in asked_)
    assert (found["status"], found["failures"], found["open_items"]) == (0, [], [])


# ==== rule 914: the sync base keeps what the sides agree on, and a blocker that is no pair for a while


def test_a_blocker_that_was_removed_on_one_side_while_it_was_no_pair_does_not_come_back(sync, isolated, tmp_path):
    """Rule 914: a blocker that left the sync sets is no pair of the looks that follow: nothing is merged for it,
    and the sync base keeps it. A colleague who removes it from the twin meanwhile changed GitHub's side alone, and
    nothing is written while the blocker is away. Once it is a pair again, the merge against that sync base takes
    it out of the local issue, as for any blocker that was removed on GitHub: it does not come back from the local
    side."""
    sync.github.repo(WORK)
    twins = {name: sync.github.issue(WORK, TITLES[name], status="Todo", labels=["work"]) for name in (P, C)}
    p, c = twins[P], twins[C]
    sync.github.block(p, c)
    store = gs.seeded(isolated, {P: local(P, p, [C], labels=["work"]), C: local(C, c, labels=["work"])})
    sync.registered(NAME, gs.coduck_config(more='[sync]\nrelations = ["blocked-by"]\n\n[sync.filters]\nlabels = { any = ["work"] }\n'))
    first = (report(sync, tmp_path)["status"], base_of(P))

    sf.hand_commit(store, {f"issues/{C}.md": local(C, c)}, when=None)
    sync.github.edit(c, labels=[])
    away = report(sync, tmp_path)
    kept = base_of(P)
    sync.github.unblock(p, c)
    unblocked = report(sync, tmp_path)
    still = (base_of(P), blockers_of(store, P))
    sf.hand_commit(store, {f"issues/{C}.md": local(C, c, labels=["work"])}, when=None)
    sync.github.edit(c, labels=["work"])
    back = report(sync, tmp_path)

    assert (first, kept, still) == ((0, held((C,), (c,))), held((C,), (c,)), (held((C,), (c,)), [C]))
    assert [(of_blockers(one), one["open_items"], one["failures"], one["status"]) for one in (away, unblocked)] == [(([], []), [], [], 0)] * 2
    assert of_blockers(back) == ([], [written(P, p, C, None)])
    assert (blockers_of(store, P), sync.github.blocked_by(p), base_of(P), back["status"]) == ([], [], held(), 0)
    assert writes_sent(sync, 0) == []


@pytest.mark.parametrize("what", ["transferred", "deleted"])
def test_a_blocker_whose_twin_was_transferred_or_deleted_on_github_is_not_removed_locally(sync, isolated, tmp_path, what):
    """Rules 914 and 915: GitHub names a blocker by the address it has now, and the look knows it by its node id.
    A blocker whose twin was moved to another repository, and which the look still holds where it was, is the
    blocker it was: nothing is written. One whose twin was deleted is an id that the look's request cannot resolve,
    so it is no pair of that look on either side: the local issue stays blocked by it, the sync base keeps it, and
    no later sync run writes anything for it."""
    sync.github.repo(NOTES)
    store, twins = family(sync, isolated, {P: [C]})
    p, c = twins[P], twins[C]
    first = report(sync, tmp_path)
    now = sync.github.transfer(c, NOTES) if what == "transferred" else None
    if now is None:
        sync.github.delete(c)
    before = len(sync.github.requests())

    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    assert of_blockers(first) == ([written(P, p, None, c)], [])
    assert [(of_blockers(one), one["failures"], one["open_items"]) for one in (found, again)] == [(([], []), [], [])] * 2
    assert (blockers_of(store, P), base_of(P), writes_sent(sync, before)) == ([C], held((C,), (c,)), [])
    assert sync.github.blocked_by(p) == ([now] if what == "transferred" else [])


def test_a_first_merge_whose_step_fails_keeps_what_both_sides_held_as_its_sync_base(sync, isolated, tmp_path):
    """Rule 914: at the first merge of a pair the sync base takes the blockers that both sides hold already, before
    any step. So where a step of that merge fails, a blocker which both sides held and which a colleague removes
    from the twin later is removed locally, and does not come back as a blocker that only the local side holds."""
    store, twins = family(sync, isolated, {P: [C, Q]})
    p, q, c = (twins[name] for name in (P, Q, C))
    sync.github.block(p, c)
    sync.github.block(q, p)

    first = report(sync, tmp_path, status=(3,))
    kept = (base_of(P), kept_failures())
    sync.github.unblock(p, c)
    before = len(sync.github.requests())
    second = report(sync, tmp_path, status=(3,))

    assert ([(one["step"], one["local"]) for one in first["failures"]], kept) == ([("block", P)], (held((C,), (c,)), [refused(P, Q, q)]))
    assert (of_blockers(second), writes_sent(sync, before)) == (([], [written(P, p, C, None)]), [])
    assert (blockers_of(store, P), sync.github.blocked_by(p), base_of(P), kept_failures()) == ([Q], [], held(), [refused(P, Q, q)])


def test_a_sync_base_takes_a_blocker_that_both_sides_added_though_a_step_of_its_pair_fails(sync, isolated, tmp_path):
    """Rule 914: a blocker that both sides came to hold since the sync base needs no step, and the sync base takes
    it before the steps of its pair, whatever becomes of them. So beside a blocker that GitHub refuses, one that
    both sides added and that a colleague removes from the twin later is removed locally, and is not added back
    to the twin."""
    store, twins = family(sync, isolated, names=(P, Q, C, X))
    p, c, x = (twins[name] for name in (P, C, X))
    report(sync, tmp_path)
    sync.github.block(c, p)
    sync.github.block(p, x)
    edited(store, twins, {P: [C, X]})

    second = report(sync, tmp_path, status=(3,))
    kept = (base_of(P), kept_failures())
    sync.github.unblock(p, x)
    before = len(sync.github.requests())
    third = report(sync, tmp_path, status=(3,))

    assert ([(one["step"], one["local"]) for one in second["failures"]], kept) == ([("block", P)], (held((X,), (x,)), [refused(P, C, c)]))
    assert (of_blockers(third), writes_sent(sync, before)) == (([], [written(P, p, X, None)]), [])
    assert (blockers_of(store, P), sync.github.blocked_by(p), base_of(P)) == ([C], [], held())


# ==== rule 914: a sync config that takes the place of another


@pytest.mark.parametrize("synced", [True, False], ids=["the old one synced blocked-by", "the old one synced no relation"])
def test_a_sync_config_that_takes_the_place_of_another_goes_on_from_what_it_kept_of_the_blockers(sync, isolated, tmp_path, synced):
    """Rule 914: the sync base and the failures of `blocked-by` are kept under the name of a sync config. coduck gh
    sync new -r OLD hands those of OLD to the sync config that takes its place, where both sync `blocked-by`: so a
    blocker that a colleague removed on GitHub while OLD synced it is removed locally by the new one, and does not
    come back from the local side, and a failure that stays is no failure anew: it keeps the time at which it
    failed, which coduck gh sync status gives for its blocker (rule 922), and OLD, which keeps it no more, lists
    its pair once, with no blocker. Where OLD synced no relation there
    is nothing to hand over: the first sync run of the new one merges each set for the first time, and gives each
    side what either holds."""
    store, twins = family(sync, isolated, {P: [C], C: [X], X: [C]}, config=gs.coduck_config(more=BLOCKED if synced else ""), names=(P, C, X))
    p, c, x = (twins[name] for name in (P, C, X))
    report(sync, tmp_path, status=(3,) if synced else (0,))
    before = (sync.github.blocked_by(p), kept_failures())
    if synced:
        sync.github.unblock(p, c)

    for one in syncdb.Db().failures(STORE):
        syncdb.Db().fail(STORE, one["local"], one["attribute"], one["answer"], one["local_form"], one["github_form"], LONG_AGO)
    listed = sync.run(tmp_path, "gh", "sync", "status", "-j", NAME)
    sync.registered("next", gs.coduck_config(more=BLOCKED), "-r", NAME)
    handed = ({name: base_of(name, "blocked-by next") for name in (P, C, X)}, [SLOT in one.base for one in syncdb.Db().pairs(STORE)], kept_failures())
    found = report(sync, tmp_path, name="next", status=(3,))
    retired, anew = (json.loads(sync.run(tmp_path, "gh", "sync", "status", "-j", name).out)["open_items"] for name in (NAME, "next"))

    failed = {"local": X, "github": x, "attribute": "blocked-by", "step": "block", "answer": f"GitHub refused: {CYCLE}", "other": {"local": C, "github": c}}
    if synced:
        assert before == ([c], [refused(X, C, c)])
        assert handed == ({P: held((C,), (c,)), C: held((X,), (x,)), X: held()}, [False] * 3, [refused(X, C, c, "blocked-by next")])
        assert (of_blockers(found), found["failures"]) == (([], [written(P, p, C, None)]), [])
        assert (blockers_of(store, P), sync.github.blocked_by(p)) == ([], [])
        # Rule 922: the failure keeps the time at which it failed, and the retired sync config lists its pair once.
        of_blocker = {"kind": "failure", "local": X, "github": x, "attribute": "blocked-by", "since": LONG_AGO, "blocker": {"local": C, "github": c}, "answer": f"GitHub refused: {CYCLE}"}
        assert (json.loads(listed.out)["open_items"], anew, [one["at"] for one in syncdb.Db().failures(STORE)]) == ([of_blocker], [of_blocker], [LONG_AGO])
        assert [{key: value for key, value in one.items() if key != "since"} for one in retired] == [{"kind": "failure", "local": X, "github": x, "attribute": "blocked-by"}]
    else:
        assert before == ([], [])
        assert handed == ({P: None, C: None, X: None}, [False] * 3, [])
        assert (of_blockers(found), found["failures"]) == (([written(P, p, None, c), written(C, c, None, x)], []), [failed])
        assert (blockers_of(store, P), sync.github.blocked_by(p)) == ([C], [c])
    assert ([(one["kind"], one["local"], one["attribute"]) for one in found["open_items"]], kept_failures()) == ([("failure", X, "blocked-by")], [refused(X, C, c, "blocked-by next")])
    assert sync.github.unsent() == []


# ==== rule 917: what GitHub refuses


def test_a_cycle_that_github_refuses_is_a_failure_that_stays_until_the_local_relation_changes(sync, isolated, tmp_path):
    """Rule 917: two local issues that block each other are a cycle, which CoDuck lets stand. The first is carried
    to GitHub and GitHub refuses the blocker of an issue that the blocker is blocked by: that is a failure of
    `blocked-by` of its pair, with GitHub's words, kept for that one blocker. It stays while the local issue is
    blocked by that blocker and its twin is not, so the next sync run sends no request for it, and it goes once
    the local relation is removed."""
    store, twins = family(sync, isolated, {P: [C], C: [P]})
    p, c = twins[P], twins[C]

    first = report(sync, tmp_path, status=(3,))
    kept = kept_failures()
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    edited(store, twins, {C: []})
    mended = report(sync, tmp_path)

    assert of_blockers(first) == ([written(P, p, None, c)], [])
    assert first["failures"] == [{"local": C, "github": c, "attribute": "blocked-by", "step": "block", "answer": f"GitHub refused: {CYCLE}", "other": {"local": P, "github": p}}]
    assert (kept, kept_failures()) == ([refused(C, P, p)], [])
    assert (sync.github.blocked_by(p), sync.github.blocked_by(c)) == ([c], [])
    assert (again["failures"], [(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], writes_sent(sync, before)) == ([], [("failure", C, "blocked-by")], [])
    assert (status.status, status.out.splitlines()[1].split()[:6]) == (3, ["F", C, c, "blocked-by", P, p])
    assert (mended["status"], mended["open_items"], of_blockers(mended), [base_of(name) for name in (P, C)]) == (0, [], ([], []), [held((C,), (c,)), held()])
    assert [one.op for one in sent(sync, 0, *WRITES)] == [BLOCK, BLOCK] and sync.github.unsent() == []


def test_a_longer_cycle_among_the_local_issues_is_carried_to_github_whole(sync, isolated, tmp_path):
    """Rule 917: GitHub was seen to refuse a blocker of an issue that the blocker is blocked by, and to take a
    blocker that closes a longer cycle. So three local issues that block each other in a ring are carried whole:
    each twin is blocked by the next, nothing fails and nothing is left."""
    twins = family(sync, isolated, {P: [C], C: [X], X: [P]}, names=(P, C, X))[1]
    p, c, x = (twins[name] for name in (P, C, X))

    found = report(sync, tmp_path)

    assert of_blockers(found) == ([written(P, p, None, c), written(C, c, None, x), written(X, x, None, p)], [])
    assert ([sync.github.blocked_by(one) for one in (p, c, x)], found["failures"], found["open_items"], found["status"]) == ([[c], [x], [p]], [], [], 0)
    assert kept_failures() == []


def test_a_failure_of_a_blocker_is_tried_again_after_a_retry_and_the_rest_of_its_pair_is_merged_meanwhile(sync, isolated, tmp_path):
    """Rule 917: a failure is that of one blocker. While it stays, the other blockers of its pair are merged as
    ever, so a blocker that came on GitHub meanwhile is added locally; a change on GitHub alone that would let the
    refused blocker through does not end the failure. coduck gh sync retry ISSUE blocked-by makes the next sync
    run merge that blocker again: it is sent once more, and GitHub takes it now."""
    store, twins = family(sync, isolated, {P: [C], C: [P]})
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path, status=(3,))

    sync.github.unblock(p, c)
    sync.github.block(c, q)
    before = len(sync.github.requests())
    waiting = report(sync, tmp_path, status=(3,))
    meanwhile = (blockers_of(store, P), blockers_of(store, C), kept_failures(), writes_sent(sync, before))
    before = len(sync.github.requests())
    unknown = sync.run(tmp_path, "gh", "sync", "retry", "1", "blocked-by")
    retried = sync.run(tmp_path, "gh", "sync", "retry", "3", "blocked-by")
    taken = sync.run(tmp_path, "gh", "sync", "take", "3", "blocked-by", "local")
    asked_ = len(sync.github.requests()) - before
    mended = report(sync, tmp_path)

    assert of_blockers(waiting) == ([], [written(P, p, C, None), written(C, c, None, Q)])
    assert meanwhile == ([], [P, Q], [refused(C, P, p)], [])
    assert (unknown.status, retried.status, retried.out, asked_) == (1, 0, f"the next sync run tries again what failed for {C}: blocked-by\n", 0)
    assert taken.status == 2 and "invalid choice: 'blocked-by'" in taken.err
    assert of_blockers(mended) == ([written(C, c, None, p)], [])
    assert (sync.github.blocked_by(c), blockers_of(store, C), base_of(C), kept_failures(), mended["status"]) == ([q, p], [P, Q], held((P, Q), (p, q)), [], 0)


def test_a_blocker_that_github_refuses_does_not_keep_the_other_blockers_of_its_pair_back(sync, isolated, tmp_path):
    """Rule 916: each step names one blocker, and a step that fails ends by itself. Of two blockers that a local
    issue got, the one that GitHub refuses is a failure and the other is added, with the sync base of that one
    alone; and once the local relation of the first is removed, nothing is left to write."""
    store, twins = family(sync, isolated, {P: [C], C: [P, Q]})
    p, q, c = (twins[name] for name in (P, Q, C))

    first = report(sync, tmp_path, status=(3,))
    kept = (sync.github.blocked_by(c), base_of(C), kept_failures())
    edited(store, twins, {C: [Q]})
    mended = report(sync, tmp_path)

    assert of_blockers(first) == ([written(P, p, None, c), written(C, c, None, q)], [])
    assert [(one["step"], one["local"]) for one in first["failures"]] == [("block", C)]
    assert kept == ([q], held((Q,), (q,)), [refused(C, P, p)])
    assert (of_blockers(mended), mended["status"], base_of(C), kept_failures()) == (([], []), 0, held((Q,), (q,)), [])


def test_a_refused_blocker_is_sent_once_in_a_sync_run_that_also_pulls_another_blocker_of_its_pair(sync, isolated, tmp_path):
    """Rule 917: the failure of a blocker stays whatever else of the set changes. In one sync run that goes round
    until nothing is left, a blocker that GitHub refuses and a blocker of the same pair that a colleague added on
    GitHub, which the same round adds locally: the refused one is sent once, the report holds one failure, and the
    round that follows sends nothing. The failure goes, with no request, once GitHub holds the blocker."""
    store, twins = family(sync, isolated, {P: [Q]})
    p, q, c = (twins[name] for name in (P, Q, C))
    sync.github.block(q, p)
    sync.github.block(p, c)
    before = len(sync.github.requests())

    found = run(sync, tmp_path, "-y")
    during = (writes_sent(sync, before), kept_failures(), blockers_of(store, P), base_of(P))
    sync.github.unblock(q, p)
    sync.github.block(p, q)
    before = len(sync.github.requests())
    mended = report(sync, tmp_path)

    assert (found.status, [line for line in found.out.splitlines() if "failed" in line]) == (3, [f"  failed             block  {P}  {p}  blocked-by  {Q}  {q}: GitHub refused: {CYCLE}"])
    assert during == ([blocks(sync, p, q)], [refused(P, Q, q)], [Q, C], held((C,), (c,)))
    assert (of_blockers(mended), writes_sent(sync, before), kept_failures(), mended["status"]) == (([], [written(Q, q, P, None)]), [], [], 0)
    assert (base_of(P), sync.github.blocked_by(p), blockers_of(store, Q)) == (held((C, Q), (c, q)), [c, q], [])


def test_two_blockers_of_one_pair_that_github_refuses_are_two_failures_and_one_open_item(sync, isolated, tmp_path):
    """Rule 917: each blocker that GitHub refuses is a failure of its own, kept with its own answer, and the pair
    is one open item of `blocked-by`. coduck gh sync retry ISSUE blocked-by tries every one of them again, each
    once."""
    twins = family(sync, isolated, {P: [Q, C]})[1]
    p, q, c = (twins[name] for name in (P, Q, C))
    sync.github.block(q, p)
    sync.github.block(c, p)

    first = report(sync, tmp_path, status=(3,))
    kept = kept_failures()
    before = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    quiet = writes_sent(sync, before)
    retried = sync.run(tmp_path, "gh", "sync", "retry", "1", "blocked-by")
    before = len(sync.github.requests())
    anew = report(sync, tmp_path, status=(3,))

    assert [(one["step"], one["local"]) for one in first["failures"]] == [("block", P), ("block", P)]
    assert kept == [refused(P, Q, q), refused(P, C, c)]
    assert ([(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], again["failures"], quiet) == ([("failure", P, "blocked-by")], [], [])
    assert (retried.status, writes_sent(sync, before), len(anew["failures"])) == (0, [blocks(sync, p, q), blocks(sync, p, c)], 2)
    assert kept_failures() == kept


def test_status_and_the_file_of_open_items_name_each_blocker_that_github_refused(sync, isolated, tmp_path):
    """Rule 922: of three blockers that a local issue got, GitHub refuses two and takes the third. coduck gh sync
    status lists the failure of each of the two in a line of its own, which names the blocker after the sync
    attribute, by its local issue and its twin, and counts each; with -j each holds `blocker`, with `local` and
    `github`, and `answer`, the words GitHub refused it with, and `since` the time at which that blocker failed.
    The blocker stands in the cell of the sync attribute, so the times stand in one column. The file STATUS of the
    folder of open items holds the same two, beside the marks of the blockers that were written. The report of
    the sync run holds the pair as one open item, which names the two in `blockers`, and so do the plan and the
    report of a later sync run, each with a line for each of the two under a count of one. The closing line of
    status says of a failure of `blocked-by` when it goes."""
    twins = family(sync, isolated, {P: [Q, C, X]}, names=(P, Q, C, X))[1]
    p, q, c, x = (twins[name] for name in (P, Q, C, X))
    sync.github.block(q, p)
    sync.github.block(c, p)

    first = report(sync, tmp_path, status=(3,))
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)
    document = json.loads(sync.run(tmp_path, "gh", "sync", "status", "-j", NAME).out)
    at = {str(one["attribute"]).rpartition(" ")[2]: one["at"] for one in syncdb.Db().failures(STORE)}
    lines = (Path(first["folder"]) / "STATUS").read_text().splitlines()
    plan = planned(sync, tmp_path)
    plan_lines = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    later = run(sync, tmp_path, "-y").out.splitlines()
    again = report(sync, tmp_path, status=(3,))

    named = [{"local": Q, "github": q}, {"local": C, "github": c}]
    assert of_blockers(first) == ([written(P, p, None, x)], [written(Q, q, None, P), written(C, c, None, P)])
    assert [(one["kind"], one["local"], one["attribute"], one["blockers"]) for one in first["open_items"]] == [("failure", P, "blocked-by", named)]
    assert (status.status, status.out.splitlines()[0], [line.split() for line in status.out.splitlines()[1:3]]) == (3, f"sync config {NAME}: 2 open items", [["F", P, p, "blocked-by", Q, q, "since", at[Q]], ["F", P, p, "blocked-by", C, c, "since", at[C]]])
    assert status.out.splitlines()[1:3] == [f"F  {P}  {p}  blocked-by  {Q}  {q}    since {at[Q]}", f"F  {P}  {p}  blocked-by  {C}  {c}  since {at[C]}"]
    assert status.out.splitlines()[-1] == f"F: {synccommands.SETTLES['failure']}" and "a failure of blocked-by goes once its blocker is taken out of the local issue or GitHub takes it" in status.out
    assert document["open_items"] == [
        {"kind": "failure", "local": P, "github": p, "attribute": "blocked-by", "since": at[Q], "blocker": {"local": Q, "github": q}, "answer": f"GitHub refused: {CYCLE}"},
        {"kind": "failure", "local": P, "github": p, "attribute": "blocked-by", "since": at[C], "blocker": {"local": C, "github": c}, "answer": f"GitHub refused: {CYCLE}"},
    ]
    assert lines == [f"F {P} {p} blocked-by {Q} {q}", f"F {P} {p} blocked-by {C} {c}", f"> {P} {p} blocked-by", f"< {Q} {q} blocked-by", f"< {C} {c} blocked-by"]
    assert plan["open_items"] == [{"kind": "failure", "local": P, "github": p, "attribute": "blocked-by", "since": None, "blockers": named}]
    assert plan_lines[-3:] == ["A sync run would leave 1 open item:", f"  F {P} {p} blocked-by {Q} {q}", f"  F {P} {p} blocked-by {C} {c}"]
    assert later[2:5] == ["1 open item:", f"  F {P} {p} blocked-by {Q} {q}", f"  F {P} {p} blocked-by {C} {c}"]
    assert again["open_items"] == [{"kind": "failure", "local": P, "github": p, "attribute": "blocked-by", "since": first["open_items"][0]["since"], "blockers": named}]


# ==== rule 916: a step whose answer was lost, and one that was cut off


def test_a_block_whose_answer_was_lost_is_sent_again_and_its_refusal_is_taken_as_done(sync, isolated, tmp_path, monkeypatch, capsys):
    """Rules 747 and 916: GitHub took the blocker of a step and its answer never came, so the step sends its
    request again, and GitHub refuses a blocker that the issue has already. That refusal is the step done: the
    twin is blocked as the step was to leave it, by its own first request, so it is done with its sync base, the
    report lists it as pushed, and its last entry holds no answer."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    api = coduck_gh.api
    lost = []

    def losing(method, path, body=None, headers=None):
        answer = api(method, path, body, headers)
        if not lost and isinstance(body, dict) and "addBlockedBy" in str(body.get("query")):
            lost.append(path)
            raise coduck_gh.Unreached("gh api got no answer: the connection was closed")
        return answer

    monkeypatch.setattr(coduck_gh, "api", losing)
    before = len(sync.github.requests())

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    said = capsys.readouterr()
    found = json.loads(said.out)
    assert (status, said.err, lost) == (0, "", ["graphql"])
    assert writes_sent(sync, before) == [blocks(sync, p, c), blocks(sync, p, c)]
    assert of_blockers(found) == ([written(P, p, None, c)], [])
    assert (last_entry("block"), found["failures"], syncdb.Db().open_steps(NAME)) == (("done", None), [], [])
    assert (sync.github.blocked_by(p), base_of(P)) == ([c], held((C,), (c,)))


def losing_blocks(monkeypatch: pytest.MonkeyPatch, sync: gs.Sync, blocker: str, took: bool) -> list[str]:
    """Has gh get no answer for the first requests that add the blocker, as many as a step tries: requests that
    GitHub takes, where `took`, and that never reach it otherwise. Answers the list that gains each of them."""
    api = coduck_gh.api
    lost: list[str] = []
    wanted = node(sync, blocker)

    def losing(method, path, body=None, headers=None):
        if isinstance(body, dict) and "addBlockedBy" in str(body.get("query")) and body["variables"]["blocker"] == wanted and len(lost) < syncrun.TRIES:
            lost.append(path)
            if took:
                api(method, path, body, headers)
            raise coduck_gh.Unreached("gh api got no answer: the connection was closed")
        return api(method, path, body, headers)

    monkeypatch.setattr(coduck_gh, "api", losing)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    return lost


def test_a_block_that_gets_no_answer_on_any_try_leaves_the_rest_of_its_pair_to_the_next_look(sync, isolated, tmp_path, monkeypatch, capsys):
    """Rules 747 and 916: GitHub took the blocker of a step and no try of the step got an answer, so nobody knows
    what the twin is blocked by: the step stays open, the other blocker of its pair is not sent in that round, and
    the sync run ends with 3. The next sync run reads both sides: it finds the twin blocked, ends the open step as
    made, lists it as pushed once, and sends the blocker that was left."""
    store, twins = family(sync, isolated)
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path)
    edited(store, twins, {P: [C, Q]})
    lost = losing_blocks(monkeypatch, sync, q, True)
    before = len(sync.github.requests())

    first = cli.main(["gh", "sync", "run", "-j", "-y", NAME])
    stopped = (json.loads(capsys.readouterr().out), [(step[0]["step"], step[0]["after"], step[-1]["result"]) for step in syncdb.Db().open_steps(NAME)], writes_sent(sync, before), base_of(P))
    before = len(sync.github.requests())
    second = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    assert (first, len(lost), of_blockers(stopped[0])) == (3, syncrun.TRIES, ([], []))
    assert stopped[1:] == ([("block", q, "begun")], [blocks(sync, p, q)] * syncrun.TRIES, held())
    assert (second, of_blockers(found), writes_sent(sync, before)) == (0, ([written(P, p, None, q), written(P, p, None, c)], []), [blocks(sync, p, c)])
    assert (syncdb.Db().open_steps(NAME), sync.github.blocked_by(p), base_of(P), found["failures"]) == ([], [q, c], held((C, Q), (c, q)), [])


def test_a_block_that_got_no_answer_is_taken_up_by_the_next_round_of_its_sync_run(sync, isolated, tmp_path, monkeypatch, capsys):
    """Rules 747 and 916: a step whose request never reached GitHub got no answer on any try and stays open. A
    later round of the same sync run, which another pair's write brought about, plans the same step: it takes the
    open step up, with no second step for that blocker, sends its request, and the step is done once and listed as
    pushed once."""
    store, twins = family(sync, isolated)
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path)
    edited(store, twins, {P: [Q], C: [Q]})
    lost = losing_blocks(monkeypatch, sync, q, False)
    before = len(sync.github.requests())

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    steps = [(entry["step_id"], entry["result"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "block" and entry["local"] == P]
    assert (status, len(lost), writes_sent(sync, before)) == (0, syncrun.TRIES, [blocks(sync, c, q), blocks(sync, p, q)])
    assert (len({step_id for step_id, _ in steps}), [result for _, result in steps]) == (1, ["begun", "begun", "done"])
    assert of_blockers(found) == ([written(P, p, None, q), written(C, c, None, q)], [])
    assert (syncdb.Db().open_steps(NAME), base_of(P), base_of(C), found["failures"]) == ([], held((Q,), (q,)), held((Q,), (q,)), [])


def test_a_block_that_finds_the_twin_blocked_by_that_issue_already_is_done_and_in_no_list(sync, isolated, tmp_path, monkeypatch):
    """Rule 916: a blocker that a colleague added on GitHub between the look and the step is refused as one that
    the issue has already. The twin is as the step was to leave it and no request of the step made it so: the step
    is done, with its sync base, says what it found as the answer of its last entry, and is in no list of the
    report, so the sync run ends with 0. Rule 891: the file STATUS of the folder of open items has no line for it
    either, since it did nothing."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sync.github.block(p, c)
    before = len(sync.github.requests())

    run_.keep(look)
    run_.carry(look, plan)
    status = run_.report(plan)

    found = json.loads(out.getvalue())
    assert writes_sent(sync, before) == [blocks(sync, p, c)]
    assert (status, of_blockers(found), found["failures"], found["open_items"]) == (0, ([], []), [], [])
    assert last_entry("block") == ("done", f"the twin was blocked by {c} already, so nothing was sent")
    assert (Path(found["folder"]) / "STATUS").read_text() == ""
    assert (sync.github.blocked_by(p), base_of(P)) == ([c], held((C,), (c,)))


def test_an_unblock_whose_answer_was_lost_is_sent_again_and_answered_as_done(sync, isolated, tmp_path, monkeypatch, capsys):
    """Rules 747 and 916: GitHub answers the removal of a blocker that the issue does not have as done, so an
    `unblock` whose answer was lost is sent again and ends as any other: done, with its sync base, and listed as
    pushed."""
    store, twins = family(sync, isolated, {P: [C]})
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: []})
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    api = coduck_gh.api
    lost = []

    def losing(method, path, body=None, headers=None):
        answer = api(method, path, body, headers)
        if not lost and isinstance(body, dict) and "removeBlockedBy" in str(body.get("query")):
            lost.append(path)
            raise coduck_gh.Unreached("gh api got no answer: the connection was closed")
        return answer

    monkeypatch.setattr(coduck_gh, "api", losing)
    before = len(sync.github.requests())

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    assert (status, lost, writes_sent(sync, before)) == (0, ["graphql"], [unblocks(sync, p, c), unblocks(sync, p, c)])
    assert (of_blockers(found), last_entry("unblock"), sync.github.blocked_by(p), base_of(P)) == (([written(P, p, c, None)], []), ("done", None), [], held())


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_block_that_was_cut_off_is_made_once(sync, isolated, tmp_path, when):
    """Rule 916: a sync run that stopped at the request which adds a blocker left its step open. The next sync run
    reads both sides and merges the set again: where GitHub took the blocker before the stop, the look finds it,
    the step is ended as made and the sync base takes the blocker; where the request never came, the step is ended
    as never made and the plan adds the blocker. Either way it is added once."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    sync.github.cut(BLOCK, when)

    killed = run(sync, tmp_path, "-y")
    open_ = [(step[0]["step"], step[-1]["result"]) for step in syncdb.Db().open_steps(NAME)]
    found = report(sync, tmp_path)

    results = [entry["result"] for entry in syncdb.Db().log(NAME) if entry["step"] == "block"]
    assert (killed.status, open_) == (-9, [("block", "begun")])
    assert results == (["begun", "done"] if when == "after" else ["begun", "failed", "begun", "done"])
    assert of_blockers(found) == ([written(P, p, None, c)], [])
    assert ([one.op for one in sent(sync, 0, BLOCK)], sync.github.blocked_by(p), base_of(P), syncdb.Db().open_steps(NAME), found["status"]) == ([BLOCK], [c], held((C,), (c,)), [], 0)


def test_an_add_blocker_that_was_cut_off_is_ended_as_made_by_the_next_sync_run(sync, isolated, tmp_path, monkeypatch):
    """Rule 916: a sync run that stopped after it added a blocker to a local issue, before its step said so, left
    that step open. The next sync run finds the local issue blocked by that issue: it ends the step as made, lists
    it as pulled, and the sync base takes the blocker, with nothing written twice."""
    store, twins = family(sync, isolated)
    p, c = twins[P], twins[C]
    report(sync, tmp_path)
    sync.github.block(p, c)
    run_, _ = going(monkeypatch)
    plan = syncrun.planned(run_.sides, True)[1]
    run_.begin(next(one for one in plan.steps if one.step == "add-blocker"))
    edited(store, twins, {P: [C]})
    commits = len(sf.log(store))

    open_ = [(step[0]["step"], step[-1]["result"]) for step in syncdb.Db().open_steps(NAME)]
    found = report(sync, tmp_path)

    assert ([one.step for one in plan.steps if one.step in syncplan.BLOCKING], open_) == (["add-blocker"], [("add-blocker", "begun")])
    assert of_blockers(found) == ([], [written(P, p, None, C)])
    assert (blockers_of(store, P), base_of(P), len(sf.log(store)), writes_sent(sync, 0)) == ([C], held((C,), (c,)), commits, [])
    assert (syncdb.Db().open_steps(NAME), found["open_items"], found["failures"], found["status"]) == ([], [], [], 0)


def test_a_step_is_not_taken_where_the_twin_field_of_its_blocker_changed(sync, isolated, tmp_path, monkeypatch):
    """Rule 916: a `block` names the twin of the blocker as the plan read it. Where the twin field of that blocker
    changed while the sync run went, the blocker is skipped and named, as every issue whose twin field changed is,
    and the step is not sent: the next sync run plans by the twin fields as they are then."""
    store, twins = family(sync, isolated)
    p = twins[P]
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    sf.hand_commit(store, {f"issues/{C}.md": local(C, None)}, when=None)
    before = len(sync.github.requests())

    run_.keep(look)
    run_.carry(look, plan)
    run_.report(plan)

    found = json.loads(out.getvalue())
    assert [one["local"] for one in found["skipped"]] == [C]
    assert (writes_sent(sync, before), of_blockers(found), sync.github.blocked_by(p), base_of(P)) == ([], ([], []), [], held())


def test_after_a_yes_an_issue_whose_blockers_changed_since_the_plan_is_skipped(sync, isolated, tmp_path, monkeypatch):
    """Rule 916: after a yes at a terminal a sync run writes what its plan showed and no more. A local issue that
    another issue came to block since the plan was made changed, as one whose values changed did: it is skipped
    and named, no step of its blockers is taken, and the next sync run shows it."""
    store, twins = family(sync, isolated)
    p, q, c = (twins[name] for name in (P, Q, C))
    report(sync, tmp_path)
    edited(store, twins, {P: [C]})
    run_, out = going(monkeypatch)
    look, plan, _ = syncrun.planned(run_.sides, True)
    edited(store, twins, {P: [Q]})
    before = len(sync.github.requests())

    run_.held_to(plan)
    run_.keep(look)
    run_.carry(look, plan)
    run_.report(plan)
    during = writes_sent(sync, before)
    after = report(sync, tmp_path)

    found = json.loads(out.getvalue())
    assert [(one.step, one.local, one.after) for one in plan.steps if one.step in syncplan.BLOCKING] == [("block", P, c)]
    assert (found["skipped"], of_blockers(found), during) == ([{"local": P, "why": "it changed after the plan was made"}], ([], []), [])
    assert of_blockers(after) == ([written(P, p, None, q)], [])
    assert sync.github.blocked_by(p) == [q]


# ==== rule 915: diff, and what the database keeps of a look


def test_diff_shows_the_two_sets_and_the_sync_base_of_what_blocks_a_pair(sync, isolated, tmp_path):
    """Rules 914 and 915: coduck gh sync diff ISSUE blocked-by prints what blocks the local issue, among the local
    issues of the pairs, what blocked its twin when the GitHub sync last read it, among their twins, and the sync
    base, with no request; without the sync attribute it names `blocked-by` only where the two differ. A sync
    config that does not sync it holds none."""
    sync.github.repo(NOTES)
    away = sync.github.issue(NOTES, "In another repository")
    store, twins = family(sync, isolated, {P: [C]})
    p, q, c = (twins[name] for name in (P, Q, C))
    sync.github.block(p, away)
    report(sync, tmp_path)
    before = len(sync.github.requests())

    equal = sync.run(tmp_path, "gh", "sync", "diff", "1")
    named = sync.run(tmp_path, "gh", "sync", "diff", "1", "blocked-by")
    edited(store, twins, {P: [C, Q]})
    differs = sync.run(tmp_path, "gh", "sync", "diff", "1")
    every = sync.run(tmp_path, "gh", "sync", "diff", "-j", "1")
    asked_ = len(sync.github.requests()) - before

    assert (equal.status, equal.out) == (0, f"{P} and {p}: no sync attribute differs\n")
    assert named.out.splitlines() == [f"{P} and {p}", "blocked-by", f"  local   {C}", f"  github  {c}", f"  base    {C} locally, {c} on GitHub"]
    assert differs.out.splitlines() == [f"{P} and {p}", "blocked-by", f"  local   {Q}, {C}", f"  github  {c}", f"  base    {C} locally, {c} on GitHub"]
    assert (every.status, json.loads(every.out)) == (0, {"format": 1, "local": P, "github": p, "attributes": [{"attribute": "blocked-by", "local": [Q, C], "github": [c], "base": {"local": [C], "github": [c]}}]})
    assert asked_ == 0
    assert json.loads(str(syncdb.Db().read_of(NAME, syncrun.BLOCKERS_READ)[0])) == {p: [away, c], q: [], c: []}


def test_diff_without_a_sync_attribute_names_the_relations_that_no_sync_run_has_read_yet(sync, isolated, tmp_path):
    """Rule 923: coduck gh sync diff ISSUE with no sync attribute compares the relations of a pair only where a
    sync run has read them from GitHub. Where a sync config syncs a relation and none has, as before its first
    sync run, it ends as ever and then says so in one line, in the words that diff ISSUE blocked-by and diff ISSUE
    parent are refused with there: one line for the relations that the same sync configs sync, which names each.
    So it never says that no sync attribute differs alone for a pair whose relations it could not compare. With
    -j the document names those relations in `not_read`, which it holds only then. Where several sync configs
    sync a relation and none has read it, the line names them all and a sync run of the first as the one that
    reads it, as the refusal of diff ISSUE blocked-by does. It sends no request, and says nothing more once a
    sync run has read them."""
    store, twins = family(sync, isolated, {P: [C]}, config=gs.coduck_config())
    p = twins[P]
    report(sync, tmp_path)
    sync.registered("next", gs.coduck_config(more=BOTH), "-r", NAME)
    before = len(sync.github.requests())

    def not_read(relations: str, what: str, names: str = "the sync config next syncs", those: str = "it", name: str = "next") -> str:
        return f"the GitHub sync holds no {relations} of both {P} and {p} yet: {names} {what}, and no sync run of {those} has read {what} from GitHub for the two; a sync run of {name} reads {what}, where the two are a pair that it merges"

    both = sync.run(tmp_path, "gh", "sync", "diff", "1")
    document = sync.run(tmp_path, "gh", "sync", "diff", "-j", "1")
    sf.hand_commit(store, {f"issues/{P}.md": local(P, p, [C]).replace(TITLES[P], "The lists")}, when=None)
    differs = sync.run(tmp_path, "gh", "sync", "diff", "1")
    sf.hand_commit(store, {f"issues/{P}.md": local(P, p, [C])}, when=None)
    asked_ = len(sync.github.requests()) - before
    sync.registered("alone", gs.coduck_config(more=BLOCKED), "-r", "next")
    one = sync.run(tmp_path, "gh", "sync", "diff", "1")
    sync.registered("beside", gs.coduck_config(more=CHILDREN))
    two = sync.run(tmp_path, "gh", "sync", "diff", "1")
    sync.registered("also", gs.coduck_config(more=BLOCKED))
    several = sync.run(tmp_path, "gh", "sync", "diff", "1")
    refused_ = sync.run(tmp_path, "gh", "sync", "diff", "1", "blocked-by")
    assert sync.run(tmp_path, "gh", "sync", "retire", "also").status == 0
    report(sync, tmp_path, name="alone")
    report(sync, tmp_path, name="beside")
    read = sync.run(tmp_path, "gh", "sync", "diff", "1")
    whole = sync.run(tmp_path, "gh", "sync", "diff", "-j", "1")

    assert (both.status, both.err, both.out.splitlines()) == (0, "", [f"{P} and {p}: no sync attribute differs", not_read("parent and no blocked-by", "them")])
    assert (document.status, json.loads(document.out)) == (0, {"format": 1, "local": P, "github": p, "attributes": [], "not_read": ["parent", "blocked-by"]})
    assert (differs.status, differs.out.splitlines()[:2], differs.out.splitlines()[-1]) == (0, [f"{P} and {p}", "title"], not_read("parent and no blocked-by", "them"))
    assert (one.status, one.out.splitlines()) == (0, [f"{P} and {p}: no sync attribute differs", not_read("blocked-by", "it", "the sync config alone syncs", name="alone")])
    assert (two.status, two.out.splitlines()) == (0, [f"{P} and {p}: no sync attribute differs", not_read("parent", "it", "the sync config beside syncs", name="beside"), not_read("blocked-by", "it", "the sync config alone syncs", name="alone")])
    of_two = not_read("blocked-by", "it", "the sync configs alone, also sync", "them", "alone")
    assert (several.status, several.out.splitlines()) == (0, [f"{P} and {p}: no sync attribute differs", not_read("parent", "it", "the sync config beside syncs", name="beside"), of_two])
    assert (refused_.status, refused_.out, refused_.err) == (1, "", f"coduck: {of_two}\n")
    assert (read.status, read.out, json.loads(whole.out)) == (0, f"{P} and {p}: no sync attribute differs\n", {"format": 1, "local": P, "github": p, "attributes": []})
    assert asked_ == 0


def test_a_look_whose_request_for_the_blockers_github_refuses_is_refused_with_no_status(sync, isolated, tmp_path):
    """Rules 915 and 924: GitHub answers the request of a look for what blocks its twins, a request of its GraphQL
    API, with 200 and an error where it refuses it. A plan is then refused with what GitHub said and no status,
    since GitHub gave none, and nothing is written."""
    family(sync, isolated, {P: [C]})
    before = len(sync.github.requests())
    sync.github.refuse(LOOK, 200, {"data": None, "errors": [{"type": "FORBIDDEN", "message": "Resource not accessible by integration"}]})

    refused = sync.run(tmp_path, "gh", "sync", "plan", NAME)

    assert (refused.status, refused.out, refused.err) == (1, "", f"coduck: gh cannot read {WORK} on GitHub, which refused: Resource not accessible by integration\n")
    assert writes_sent(sync, before) == []


def test_diff_holds_no_blocked_by_for_a_sync_config_that_does_not_sync_it(sync, isolated, tmp_path):
    """Rule 915: a sync config that does not sync `blocked-by` keeps nothing of what blocks a twin, so coduck gh
    sync diff ISSUE blocked-by is refused for its pairs, in words that say that no sync config syncs it. Where one
    syncs it and no sync run of it has read what blocks the twin, as before its first sync run, and where what the
    database keeps of a look is in another form than this version writes, which is read as nothing kept, the
    refusal says that, and that a sync run of that sync config reads it; so it is for `parent`."""
    twins = family(sync, isolated, {P: [C]})[1]
    p = twins[P]
    sync.registered("old", gs.coduck_config(), "-r", NAME)
    report(sync, tmp_path, name="old")

    none = [sync.run(tmp_path, "gh", "sync", "diff", "1", attribute) for attribute in ("blocked-by", "parent")]
    sync.registered("next", gs.coduck_config(more=BOTH), "-r", "old")
    fresh = [sync.run(tmp_path, "gh", "sync", "diff", "1", attribute) for attribute in ("blocked-by", "parent")]
    report(sync, tmp_path, name="next")
    syncdb.Db().keep_read("next", syncrun.BLOCKERS_READ, json.dumps({p: "nothing"}), None)
    other = sync.run(tmp_path, "gh", "sync", "diff", "1", "blocked-by")
    report(sync, tmp_path, name="next")
    again = sync.run(tmp_path, "gh", "sync", "diff", "1", "blocked-by")

    def no_config(attribute: str) -> str:
        return f"coduck: the GitHub sync holds no {attribute} of both {P} and {p}: no sync config that is not retired syncs it for them\n"

    def not_read(attribute: str) -> str:
        return f"coduck: the GitHub sync holds no {attribute} of both {P} and {p} yet: the sync config next syncs it, and no sync run of it has read it from GitHub for the two; a sync run of next reads it, where the two are a pair that it merges\n"

    assert [(one.status, one.out, one.err) for one in none] == [(1, "", no_config("blocked-by")), (1, "", no_config("parent"))]
    assert [(one.status, one.out, one.err) for one in (*fresh, other)] == [(1, "", not_read("blocked-by")), (1, "", not_read("parent")), (1, "", not_read("blocked-by"))]
    assert (again.status, again.out.splitlines()[2:4]) == (0, [f"  local   {C}", f"  github  {twins[C]}"])
