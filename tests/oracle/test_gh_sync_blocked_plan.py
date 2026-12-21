"""Rules 910 to 914: the plan of the sync of what blocks an issue, held with Worlds made by hand, with no repository,
no database and no GitHub. With `blocked-by` among its `relations` a sync config merges one more sync attribute for
each of its pairs, `blocked-by`: the set of issues that block the pair, among the issues that the sync config pairs.
Locally that is what the field `blocked-by` of the local issue names; on GitHub the issues that block the twin. It is
merged as a set, against a sync base that the pairs cache keeps for the sync config, and what follows are the steps
`block` and `unblock`, for the twin, and `add-blocker` and `remove-blocker`, for the local issue, which stand in a
plan after the steps of the children and before those of the comments.

The commands are held in tests/oracle/test_gh_sync_blocked.py and the project syncs in
tests/oracle/test_gh_sync_blocked_projects.py."""

from __future__ import annotations

from dataclasses import replace

import pytest

import syncpaircases as pc
from coduck import syncconfig, syncplan
from coduck.syncvalues import Base
from syncpaircases import A, B, C, D, G, H, J, items, shown, step

BLOCKED = frozenset({"blocked-by"})
BOTH = frozenset({"children", "blocked-by"})
CONFIG = pc.coduck_config(relations=BLOCKED)
# The name of the sync config of the Worlds of pc.world, and what the pairs cache keeps the sync base of blocked-by
# under.
NAME = "work"
SLOT = f"blocked-by {NAME}"
K = f"{pc.REPO}#44"
OUTSIDE = f"{pc.ELSEWHERE}#7"
NONE = frozenset()


def issue(key: str, twin: str | None, *blockers: str, **given) -> syncplan.Local:
    """A local issue that the issues named block."""
    return replace(pc.local(key, twin, **given), blockers=tuple(blockers))


def world(locals_, remotes, pairs=(), blocked: dict[str, tuple[str, ...]] | None = None, config: syncconfig.Config = CONFIG, **changes) -> syncplan.World:
    """A World in which the look read what blocks every twin: the issues given for it, and else none, each twin
    under the address that its twin field names."""
    under = changes.get("under", {})
    return pc.world(config, locals_, remotes, pairs, blockers={under.get(one.address, one.address): () for one in remotes} | (blocked or {}), **changes)


def base(key: str, twin: str, local: tuple[str, ...] = (), github: tuple[str, ...] = ()) -> syncplan.Cached:
    """A pair whose sync base of blocked-by holds the two halves given, and of every other sync attribute what the
    issues of pc.local and pc.remote hold."""
    held = pc.based(pc.local(key, twin), pc.remote(twin)).base
    return syncplan.Cached(key, twin, {**held, SLOT: Base(frozenset(local), frozenset(github))}, None)


def synced(key: str, twin: str) -> syncplan.Cached:
    """A pair with a sync base of every sync attribute but blocked-by."""
    return pc.based(pc.local(key, twin), pc.remote(twin))


def blocked(found: syncplan.World) -> dict[str, syncplan.Blocked]:
    reading = syncplan.read_world(found)
    return syncplan.blocking(found, reading, syncplan.sets(found, reading))


def of_blockers(plan: syncplan.Plan) -> list[tuple]:
    return [one for one in shown(plan.steps) if one[0] in syncplan.BLOCKING]


def block(local: str, twin: str, blocker: str) -> tuple:
    return step("block", local, twin, "blocked-by", None, blocker, blocker)


def unblock(local: str, twin: str, blocker: str) -> tuple:
    return step("unblock", local, twin, "blocked-by", blocker, None, blocker)


def add(local: str, twin: str, blocker: str) -> tuple:
    return step("add-blocker", local, twin, "blocked-by", None, blocker, blocker)


def remove(local: str, twin: str, blocker: str) -> tuple:
    return step("remove-blocker", local, twin, "blocked-by", blocker, None, blocker)


# Rule 910: nothing is synced without `blocked-by` among `relations`.


@pytest.mark.parametrize("relations", [frozenset(), frozenset({"children"})], ids=["no relation", "the children alone"])
def test_a_sync_config_that_does_not_name_blocked_by_plans_nothing_of_it(relations):
    """Rule 910: a sync config that does not name `blocked-by` merges nothing of what blocks an issue, whatever the
    two sides hold: its plan is the plan of the same World without the blockers of either side."""
    plain = pc.coduck_config(relations=relations)
    locals_ = [issue(A, G), issue(B, H, A), issue(C, J, A, B)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    pairs = [synced(A, G), synced(B, H), synced(C, J)]

    related = syncplan.plan(world(locals_, remotes, pairs, {H: (J,), J: (OUTSIDE,)}, config=plain, parents=dict.fromkeys((G, H, J))))
    bare = syncplan.plan(pc.world(plain, [pc.local(A, G), pc.local(B, H), pc.local(C, J)], remotes, pairs, parents=dict.fromkeys((G, H, J))))

    assert (shown(related.steps), items(related)) == (shown(bare.steps), items(bare)) == ([], [])
    assert blocked(world(locals_, remotes, pairs, {H: (J,)}, config=plain)) == {}
    assert (syncplan.syncs_blockers(plain), syncplan.syncs_blockers(CONFIG), syncplan.syncs_children(CONFIG)) == (False, True, False)


# Rule 911: the two values, and the first merge.

FIRST = [
    ("neither side holds a blocker: that is the sync base", (), (), [], Base(NONE, NONE), "equal"),
    ("both sides hold the same blocker: that is the sync base", (A,), (G,), [], Base(frozenset({A}), frozenset({G})), "equal"),
    ("the local issue holds a blocker and its twin none: the twin is blocked", (A,), (), [block(C, J, G)], Base(frozenset({A}), frozenset({G})), "push"),
    ("the twin holds a blocker and the local issue none: the local issue is blocked", (), (G,), [add(C, J, A)], Base(frozenset({A}), frozenset({G})), "pull"),
    ("each side holds a blocker of its own: each gets that of the other", (A,), (H,), [block(C, J, G), add(C, J, B)], Base(frozenset({A, B}), frozenset({G, H})), "merged"),
]


@pytest.mark.parametrize(("local_blockers", "twin_blockers", "steps", "left", "outcome"), [case[1:] for case in FIRST], ids=[case[0] for case in FIRST])
def test_a_pair_without_a_sync_base_of_what_blocks_it_gets_the_union_of_the_two_sides(local_blockers, twin_blockers, steps, left, outcome):
    """Rule 911: a pair with no sync base of `blocked-by` gets, on each side, what either side holds: a blocker
    that one side alone holds is added on the other, nothing is removed, and nothing is a conflict."""
    found = world([issue(A, G), issue(B, H), issue(C, J, *local_blockers)], [pc.remote(G), pc.remote(H), pc.remote(J)], [synced(A, G), synced(B, H), synced(C, J)], {J: twin_blockers})
    plan = syncplan.plan(found)

    one = blocked(found)[C]
    assert one.merged is not None
    assert (of_blockers(plan), items(plan), one.merged.outcome, one.merged.base) == (steps, [], outcome, left)
    assert (one.local, one.github) == (frozenset(local_blockers), frozenset(twin_blockers))


CHANGED = [
    ("a blocker that was added locally is added on GitHub", (A,), (), ((), ()), [block(C, J, G)], Base(frozenset({A}), frozenset({G}))),
    ("a blocker that was removed locally is removed on GitHub", (), (G,), ((A,), (G,)), [unblock(C, J, G)], Base(NONE, NONE)),
    ("a blocker that was added on GitHub is added locally", (), (G,), ((), ()), [add(C, J, A)], Base(frozenset({A}), frozenset({G}))),
    ("a blocker that was removed on GitHub is removed locally", (A,), (), ((A,), (G,)), [remove(C, J, A)], Base(NONE, NONE)),
    ("a blocker added on each side: both stay", (A, B), (G, K), ((A,), (G,)), [block(C, J, H), add(C, J, D)], Base(frozenset({A, B, D}), frozenset({G, H, K}))),
    ("one added locally and another removed on GitHub", (A, B), (), ((A,), (G,)), [block(C, J, H), remove(C, J, A)], Base(frozenset({B}), frozenset({H}))),
    ("one removed locally and another added on GitHub", (), (G, K), ((A,), (G,)), [unblock(C, J, G), add(C, J, D)], Base(frozenset({D}), frozenset({K}))),
    ("nothing changed: nothing is written", (A,), (G,), ((A,), (G,)), [], None),
]


@pytest.mark.parametrize(("local_blockers", "twin_blockers", "was", "steps", "left"), [case[1:] for case in CHANGED], ids=[case[0] for case in CHANGED])
def test_what_one_side_changed_since_the_sync_base_reaches_the_other_blocker_by_blocker(local_blockers, twin_blockers, was, steps, left):
    """Rule 911: with a sync base, the set is merged by its members, as the labels of an issue are: a blocker that
    one side added is added on the other and one that it removed is removed there, so a blocker added on one side
    and another added on the other both stay, and nothing is a conflict."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, *local_blockers), issue(D, K)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    found = world(locals_, remotes, [synced(A, G), synced(B, H), base(C, J, *was), synced(D, K)], {J: twin_blockers})
    plan = syncplan.plan(found)

    one = blocked(found)[C]
    assert one.merged is not None
    assert (of_blockers(plan), items(plan), one.merged.base) == (steps, [], left)


def test_a_step_holds_the_relation_that_it_makes_or_takes_away():
    """Rule 913: each step of what blocks a pair names one blocker: `block` and `unblock` the twin of the blocker,
    by its address, and `add-blocker` and `remove-blocker` its local issue; and each holds, as the sync base it
    leaves, the two issues of that blocker, so that a sync run moves the sync base of the pair member by member."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, A, B), issue(D, K)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    plan = syncplan.plan(world(locals_, remotes, [synced(A, G), synced(B, H), base(C, J, (A,), (G,)), synced(D, K)], {J: (K,)}))

    assert [(one.step, one.where, one.base) for one in plan.steps if one.step in syncplan.BLOCKING] == [("block", H, Base(B, H)), ("add-blocker", D, Base(D, K)), ("remove-blocker", A, Base(A, G))]


def test_a_sync_base_moves_without_a_step_where_both_sides_came_to_the_same_blockers():
    """Rule 911: a blocker that both sides added, and one that both removed, writes nothing: the sync base takes
    what the two sides hold."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, B)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    found = world(locals_, remotes, [synced(A, G), synced(B, H), base(C, J, (A,), (G,))], {J: (H,)})
    plan = syncplan.plan(found)

    one = blocked(found)[C].merged
    assert one is not None
    assert (of_blockers(plan), items(plan), one.outcome, one.base) == ([], [], "both", Base(frozenset({B}), frozenset({H})))


def test_a_blocker_that_the_sync_config_does_not_pair_is_in_neither_value_and_is_never_removed():
    """Rule 911: a local blocker that is no local issue of a pair, as one with no twin, and an issue on GitHub that
    blocks the twin and is the twin of no pair, are in neither value: no step names one, none is removed, also
    where the sync base held it while it was a pair, and none gets a counterpart."""
    locals_ = [issue(A, G), issue(B, None, state="inbox"), issue(C, J, A, B)]
    remotes = [pc.remote(G), pc.remote(J)]
    first = world(locals_, remotes, [synced(A, G), synced(C, J)], {J: (G, OUTSIDE)})
    was = world(locals_, remotes, [synced(A, G), base(C, J, (A, B), (G, OUTSIDE))], {J: (G, OUTSIDE)})

    plans = [syncplan.plan(first), syncplan.plan(was)]

    assert [(of_blockers(plan), items(plan), [one.step for one in plan.steps if one.step.startswith("create")]) for plan in plans] == [([], [], [])] * 2
    merges = [blocked(first)[C].merged, blocked(was)[C].merged]
    assert [(one.local, one.github) for one in (blocked(first)[C], blocked(was)[C])] == [(frozenset({A}), frozenset({G}))] * 2
    assert [None if one is None else one.base for one in merges] == [Base(frozenset({A}), frozenset({G}))] * 2


def test_a_pair_whose_blockers_the_look_did_not_read_is_not_merged():
    """Rule 912: a twin that the World holds no blockers of was not asked about or could not be resolved, and what
    blocks its pair is not merged in that look."""
    locals_ = [issue(A, G), issue(B, H, A)]
    found = pc.world(CONFIG, locals_, [pc.remote(G), pc.remote(H)], [synced(A, G), synced(B, H)], blockers={G: ()})

    assert (list(blocked(found)), of_blockers(syncplan.plan(found))) == ([A], [])


def test_a_failure_of_what_blocks_a_pair_that_stays_leaves_the_pair_out_of_the_merge():
    """Rule 914: while a failure of `blocked-by` of a pair stays, nothing of it is merged for that pair, and the
    plan holds the failure among its open items; every other pair is merged."""
    locals_ = [issue(A, G, B), issue(B, H, A)]
    found = world(locals_, [pc.remote(G), pc.remote(H)], [synced(A, G), synced(B, H)], failed={(B, "blocked-by"): "GitHub answered 422: a cycle"})
    plan = syncplan.plan(found)

    assert (of_blockers(plan), items(plan)) == ([block(A, G, H)], [("failure", B, H, "blocked-by")])
    assert (blocked(found)[B].merged, blocked(found)[B].local) == (None, frozenset({A}))


def test_a_twin_that_moved_is_a_blocker_by_the_address_it_has_now():
    """Rule 911: the twin of a pair that moved is read under the address its twin field names and holds the address
    it moved to, by which it blocks another twin and by which a step names it."""
    moved = f"{pc.ELSEWHERE}#9"
    locals_ = [issue(A, G), issue(B, H, A), issue(C, J)]
    remotes = [pc.remote(G, at=moved), pc.remote(H), pc.remote(J)]
    plan = syncplan.plan(world(locals_, remotes, [synced(A, G), synced(B, H), synced(C, J)], {J: (moved,)}, under={moved: G}))

    assert of_blockers(plan) == [block(B, H, moved), add(C, J, A)]


# Rule 913: where the steps stand, the documents of a plan and of a report, and an open step.


def test_the_steps_of_what_blocks_a_pair_stand_after_those_of_the_children_and_before_the_comments():
    """Rule 913: the steps of `blocked-by` stand in a plan with those of the children: after the creates, the
    writes of every pair and the steps of a parent, and before the comments; pair by pair in the order of the local
    keys, for each pair the writes to GitHub before the local ones, an addition before a removal, and the
    blockers of each in the order of their names."""
    both = pc.coduck_config(relations=BOTH, fields=pc.FIELDS | {"comments"})
    thread = syncplan.Thread("t1", (syncplan.Message("m1", "A word", None, "evert", "2026-11-01T12:00:00+00:00"),))
    locals_ = [replace(issue(A, G), parents=(B,)), issue(B, H, title="Another title"), issue(C, J, B, A), issue(D, None)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    pairs = [synced(A, G), synced(B, H), base(C, J, (D,), (K,))]
    found = pc.world(both, locals_, remotes, pairs, parents=dict.fromkeys((G, H, J)), blockers={G: (H,), H: (), J: (K,)}, threads={A: thread}, comments={G: ()})

    words = [one.step for one in syncplan.plan(found).steps]

    assert words == ["create-github", "create-local", "write-github", "link", "add-blocker", "block", "block", "post"]
    assert of_blockers(syncplan.plan(found)) == [add(A, G, B), block(C, J, G), block(C, J, H)]


def test_the_document_and_the_lines_of_a_plan_name_each_step_of_what_blocks_a_pair():
    """Rule 913: the document of a plan gives a step of `blocked-by` as every step, with the sync attribute
    `blocked-by`, the blocker that the step adds in `to` or the one it removes in `from`, and that blocker in
    `where`; its lines say so in words, and that a sync run would write."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, B), issue(D, K, B)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    pairs = [synced(A, G), synced(B, H), base(C, J, (A,), (G,)), base(D, K, (B,), (H,))]
    plan = syncplan.plan(world(locals_, remotes, pairs, {J: (G,), K: (G,)}))

    document = syncplan.plan_json(plan, {})
    lines = syncplan.plan_lines(document, {})

    assert [one for one in document["steps"] if one["attribute"] == "blocked-by"] == [
        {"step": "block", "local": C, "github": J, "attribute": "blocked-by", "from": None, "to": H, "where": H},
        {"step": "unblock", "local": C, "github": J, "attribute": "blocked-by", "from": G, "to": None, "where": G},
        {"step": "add-blocker", "local": D, "github": K, "attribute": "blocked-by", "from": None, "to": A, "where": A},
        {"step": "remove-blocker", "local": D, "github": K, "attribute": "blocked-by", "from": B, "to": None, "where": B},
    ]
    assert lines[1:5] == [
        f"  block on GitHub by {H}  {C}  {J}",
        f"  unblock on GitHub from {G}  {C}  {J}",
        f"  block locally by {A}  {D}  {K}",
        f"  unblock locally from {B}  {D}  {K}",
    ]
    assert "A sync run would create 0 issues on GitHub and 0 issues locally." in lines
    assert list(document) == ["format", "config", "sets", "steps", "links", "not_issue_files", "open_items", "creates_left"]


def entry(step_id: int, word: str, local: str, github: str, before: object, after: object, result: str = "done", login: str | None = None, answer: str | None = None, attribute: str = "blocked-by") -> dict:
    return {"step_id": step_id, "step": word, "local": local, "github": github, "attribute": attribute, "before": before, "after": after, "where": after or before, "login": login, "result": result, "answer": answer}


def test_a_report_lists_a_step_of_what_blocks_a_pair_among_what_was_written():
    """Rule 913: the report of a sync run holds a `block` and an `unblock` among what was pushed and an
    `add-blocker` and a `remove-blocker` among what was pulled, each with the sync attribute `blocked-by`, after
    the steps of a parent, in the order they were taken. A `block` that found the twin blocked by that issue
    already says so in the answer of its last entry and is in no list. A step that failed is a failure, and the
    file STATUS marks a step of `blocked-by` as a write of its side."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, A)]
    plan = syncplan.plan(world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J)], [synced(A, G), synced(B, H), base(C, J, (A,), (G,))], {J: (G,)}))
    entries = [
        entry(1, "link", C, J, None, G, login="drake", attribute="parent"),
        entry(2, "block", C, J, None, H, login="drake"),
        entry(3, "unblock", C, J, G, None, login="drake"),
        entry(4, "add-blocker", D, K, None, A),
        entry(5, "remove-blocker", D, K, B, None),
        entry(6, "block", B, H, None, G, login="drake", answer=f"the twin was blocked by {G} already, so nothing was sent"),
        entry(7, "block", A, G, None, J, result="begun", login="drake"),
    ]
    entries.append(entries[6] | {"result": "failed", "answer": "GitHub answered 422: Validation failed: a cycle"})

    report = syncplan.report_json(NAME, 7, 3, entries, plan, "/the/folder")
    lines = syncplan.report_lines(report, {})

    assert report["pushed"] == [
        {"local": C, "github": J, "attribute": "parent", "from": None, "to": G},
        {"local": C, "github": J, "attribute": "blocked-by", "from": None, "to": H},
        {"local": C, "github": J, "attribute": "blocked-by", "from": G, "to": None},
    ]
    assert report["pulled"] == [{"local": D, "github": K, "attribute": "blocked-by", "from": None, "to": A}, {"local": D, "github": K, "attribute": "blocked-by", "from": B, "to": None}]
    assert report["failures"] == [{"local": A, "github": G, "attribute": "blocked-by", "step": "block", "answer": "GitHub answered 422: Validation failed: a cycle"}]
    assert lines[1:6] == [
        f"  pushed             {C}  {J}  parent: none to {G}",
        f"  pushed             {C}  {J}  blocked-by: none to {H}",
        f"  pushed             {C}  {J}  blocked-by: {G} to none",
        f"  pulled             {D}  {K}  blocked-by: none to {A}",
        f"  pulled             {D}  {K}  blocked-by: {B} to none",
    ]
    done = [one for one in entries if one["result"] == "done" and one["answer"] is None and one["attribute"] == "blocked-by"]
    assert syncplan.status_lines([], done) == [f"> {C} {J} blocked-by", f"< {D} {K} blocked-by"]
    assert syncplan.status_lines([syncplan.item("failure", A, G, "blocked-by"), syncplan.item("conflict", A, G, "parent")], []) == [f"C {A} {G} parent", f"F {A} {G} blocked-by"]


def test_an_open_step_of_what_blocks_a_pair_is_merged_again_by_the_next_sync_run():
    """Rule 913: a step of `blocked-by` that an earlier sync run left open is neither made again nor taken as made
    by what its entries say: both sides are read and the set is merged again, as an open write of a sync attribute
    is."""
    for word in syncplan.BLOCKING:
        begun = [entry(1, word, C, J, None, G, result="begun") | {"at": "2026-11-01T12:00:00+00:00"}]
        assert syncplan.recovery(begun, J, None, pc.NOW, 15) == "remerge"
        assert syncplan.recovery([*begun, begun[0] | {"result": "done"}], J, None, pc.NOW, 15) == "done"
    assert (syncplan.BLOCKING, syncplan.BLOCKING_ON_GITHUB) == (("block", "unblock", "add-blocker", "remove-blocker"), ("block", "unblock"))
    assert set(syncplan.BLOCKING) <= syncplan.WRITES
