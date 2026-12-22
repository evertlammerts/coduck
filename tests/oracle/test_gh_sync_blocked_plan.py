"""Rules 913 to 917: the plan of the sync of what blocks an issue, held with Worlds made by hand, with no repository,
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


# Rule 913: nothing is synced without `blocked-by` among `relations`.


@pytest.mark.parametrize("relations", [frozenset(), frozenset({"children"})], ids=["no relation", "the children alone"])
def test_a_sync_config_that_does_not_name_blocked_by_plans_nothing_of_it(relations):
    """Rule 913: a sync config that does not name `blocked-by` merges nothing of what blocks an issue, whatever the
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


# Rule 914: the two values, and the first merge.

FIRST = [
    ("neither side holds a blocker: that is the sync base", (), (), [], Base(NONE, NONE)),
    ("both sides hold the same blocker: that is the sync base", (A,), (G,), [], Base(frozenset({A}), frozenset({G}))),
    ("the local issue holds a blocker and its twin none: the twin is blocked", (A,), (), [block(C, J, G)], Base(NONE, NONE)),
    ("the twin holds a blocker and the local issue none: the local issue is blocked", (), (G,), [add(C, J, A)], Base(NONE, NONE)),
    ("each side holds a blocker of its own: each gets that of the other", (A,), (H,), [block(C, J, G), add(C, J, B)], Base(NONE, NONE)),
    ("both hold one blocker and the local issue another: the sync base takes the first before the step of the second", (A, B), (G,), [block(C, J, H)], Base(frozenset({A}), frozenset({G}))),
]


@pytest.mark.parametrize(("local_blockers", "twin_blockers", "steps", "before"), [case[1:] for case in FIRST], ids=[case[0] for case in FIRST])
def test_a_pair_without_a_sync_base_of_what_blocks_it_gets_the_union_of_the_two_sides(local_blockers, twin_blockers, steps, before):
    """Rule 914: a pair with no sync base of `blocked-by` gets, on each side, what either side holds: a blocker
    that one side alone holds is added on the other, nothing is removed, and nothing is a conflict. The sync base
    that the pair has before its steps holds the blockers that both sides hold already, and each step moves it by
    its one blocker."""
    found = world([issue(A, G), issue(B, H), issue(C, J, *local_blockers)], [pc.remote(G), pc.remote(H), pc.remote(J)], [synced(A, G), synced(B, H), synced(C, J)], {J: twin_blockers})
    plan = syncplan.plan(found)

    one = blocked(found)[C]
    assert (of_blockers(plan), items(plan), one.base) == (steps, [], before)
    assert (one.local, one.github, one.refused) == (frozenset(local_blockers), frozenset(twin_blockers), NONE)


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
    """Rule 914: with a sync base, the set is merged by its members, as the labels of an issue are: a blocker that
    one side added is added on the other and one that it removed is removed there, so a blocker added on one side
    and another added on the other both stay, and nothing is a conflict."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, *local_blockers), issue(D, K)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    found = world(locals_, remotes, [synced(A, G), synced(B, H), base(C, J, *was), synced(D, K)], {J: twin_blockers})
    plan = syncplan.plan(found)

    one = blocked(found)[C]
    assert (of_blockers(plan), items(plan), one.merged.base) == (steps, [], left)


def test_a_step_holds_the_relation_that_it_makes_or_takes_away():
    """Rule 916: each step of what blocks a pair names one blocker: `block` and `unblock` the twin of the blocker,
    by its address, and `add-blocker` and `remove-blocker` its local issue; and each holds, as the sync base it
    leaves, the two issues of that blocker, so that a sync run moves the sync base of the pair member by member."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, A, B), issue(D, K)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    plan = syncplan.plan(world(locals_, remotes, [synced(A, G), synced(B, H), base(C, J, (A,), (G,)), synced(D, K)], {J: (K,)}))

    assert [(one.step, one.where, one.base) for one in plan.steps if one.step in syncplan.BLOCKING] == [("block", H, Base(B, H)), ("add-blocker", D, Base(D, K)), ("remove-blocker", A, Base(A, G))]


def test_a_sync_base_moves_without_a_step_where_both_sides_came_to_the_same_blockers():
    """Rule 914: a blocker that both sides added, and one that both removed, writes nothing: the sync base takes
    what the two sides hold."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, B)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    found = world(locals_, remotes, [synced(A, G), synced(B, H), base(C, J, (A,), (G,))], {J: (H,)})
    plan = syncplan.plan(found)

    one = blocked(found)[C]
    assert (of_blockers(plan), items(plan), one.merged.outcome, one.merged.base) == ([], [], "both", Base(frozenset({B}), frozenset({H})))
    assert one.base == Base(frozenset({B}), frozenset({H}))


def test_a_blocker_that_the_sync_config_does_not_pair_is_in_neither_value_and_is_never_removed():
    """Rule 914: a local blocker that is no local issue of a pair, as one with no twin, and an issue on GitHub that
    blocks the twin and is the twin of no pair, are in neither value: no step names one, none is removed, and none
    gets a counterpart. A sync base that held them holds them no more: a blocker that names no twin stands in no
    sync base."""
    locals_ = [issue(A, G), issue(B, None, state="inbox"), issue(C, J, A, B)]
    remotes = [pc.remote(G), pc.remote(J)]
    first = world(locals_, remotes, [synced(A, G), synced(C, J)], {J: (G, OUTSIDE)})
    was = world(locals_, remotes, [synced(A, G), base(C, J, (A, B), (G, OUTSIDE))], {J: (G, OUTSIDE)})

    plans = [syncplan.plan(first), syncplan.plan(was)]

    assert [(of_blockers(plan), items(plan), [one.step for one in plan.steps if one.step.startswith("create")]) for plan in plans] == [([], [], [])] * 2
    assert [(one.local, one.github, one.base) for one in (blocked(first)[C], blocked(was)[C])] == [(frozenset({A}), frozenset({G}), Base(frozenset({A}), frozenset({G})))] * 2


def test_a_pair_whose_blockers_the_look_did_not_read_is_not_merged():
    """Rule 915: a twin that the World holds no blockers of was not asked about or could not be resolved, and what
    blocks its pair is not merged in that look."""
    locals_ = [issue(A, G), issue(B, H, A)]
    found = pc.world(CONFIG, locals_, [pc.remote(G), pc.remote(H)], [synced(A, G), synced(B, H)], blockers={G: ()})

    assert (list(blocked(found)), of_blockers(syncplan.plan(found))) == ([A], [])


def test_a_pair_whose_blockers_the_look_did_not_read_is_no_blocker_of_that_look_either():
    """Rules 914 and 915: a twin that the look could not resolve, as one that was deleted on GitHub, is no pair of
    that look on either side: its local issue is in no local value, though the look holds its twin, so that the
    blocker which GitHub lists no more is not read as removed there, and the sync base keeps it."""
    locals_ = [issue(A, G), issue(B, H, A)]
    remotes = [pc.remote(G), pc.remote(H)]
    found = pc.world(CONFIG, locals_, remotes, [synced(A, G), base(B, H, (A,), (G,))], blockers={H: ()})
    read = world(locals_, remotes, [synced(A, G), base(B, H, (A,), (G,))])

    one = blocked(found)[B]
    assert (of_blockers(syncplan.plan(found)), one.local, one.github, one.base) == ([], NONE, NONE, Base(frozenset({A}), frozenset({G})))
    assert of_blockers(syncplan.plan(read)) == [remove(B, H, A)]


# Rule 914: the sync base before the steps, and a blocker that is no pair for a while.

BEFORE = [
    ("a blocker that both sides added is in it", (A,), (G,), ((), ()), ((A,), (G,))),
    ("a blocker that both sides removed is out of it", (), (), ((A,), (G,)), ((), ())),
    ("a blocker that one side added is not, until its step is done", (A, B), (G,), ((), ()), ((A,), (G,))),
    ("a blocker that one side removed stays, until its step is done", (B,), (G, H), ((A, B), (G, H)), ((A, B), (G, H))),
]


@pytest.mark.parametrize(("local_blockers", "twin_blockers", "was", "before"), [case[1:] for case in BEFORE], ids=[case[0] for case in BEFORE])
def test_the_sync_base_takes_what_both_sides_agree_on_before_any_step(local_blockers, twin_blockers, was, before):
    """Rule 914: the sync base that a pair has before its steps holds, of each blocker among the pairs, what the two
    sides hold now where they agree, and else what it held: so a step that fails, or that is never taken, leaves a
    sync base which knows the blockers that both sides held, and one of them that a side removes later is removed
    on the other."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, *local_blockers)]
    found = world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J)], [synced(A, G), synced(B, H), base(C, J, *was)], {J: twin_blockers})

    assert blocked(found)[C].base == Base(frozenset(before[0]), frozenset(before[1]))


def test_a_blocker_that_is_no_pair_of_a_look_stays_in_the_sync_base_and_nothing_is_merged_for_it():
    """Rule 914: a blocker that the sync base holds can be no pair of a look, as one whose twin could not be read
    and one whose twin GitHub could not resolve. Nothing is merged for it in that look, whatever the two sides
    hold of it, and the sync base keeps it. Once it is a pair again, the merge against that sync base carries what
    a side changed meanwhile: a blocker that a colleague removed on GitHub while it was no pair is removed
    locally, and does not come back from the local side."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, A, B)]
    pairs = [synced(A, G), synced(B, H), base(C, J, (A, B), (G, H))]
    not_read = world(locals_, [pc.remote(H), pc.remote(J)], pairs, {J: (H,)}, failed={(A, "twin"): "GitHub answered 403"})
    unresolved = pc.world(CONFIG, locals_, [pc.remote(G), pc.remote(H), pc.remote(J)], pairs, blockers={H: (), J: (H,)})
    back = world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J)], pairs, {J: (H,)})

    away = [blocked(found)[C] for found in (not_read, unresolved)]
    assert [of_blockers(syncplan.plan(found)) for found in (not_read, unresolved)] == [[]] * 2
    assert [(one.local, one.github, one.base) for one in away] == [(frozenset({B}), frozenset({H}), Base(frozenset({A, B}), frozenset({G, H})))] * 2
    assert (of_blockers(syncplan.plan(back)), blocked(back)[C].base) == ([remove(C, J, A)], Base(frozenset({A, B}), frozenset({G, H})))


def test_a_blocker_whose_local_issue_is_gone_or_names_another_twin_leaves_the_sync_base():
    """Rule 914: the sync base names a relation between two pairs. A blocker that it holds stands while its local
    issue is there and names the twin that the sync base holds for it: one whose local issue is gone leaves the
    sync base, and so does one whose twin field names another twin, which is then merged as a blocker that the
    sync base never held, so that the twin of the pair is blocked by the new twin and nothing is removed for the
    one that it names no more."""
    pairs = [synced(A, G), synced(B, H), base(C, J, (A, B), (G, H))]
    gone = world([issue(B, H), issue(C, J, B)], [pc.remote(H), pc.remote(J)], pairs, {J: (G, H)})
    another = world([issue(A, K), issue(B, H), issue(C, J, A, B)], [pc.remote(K), pc.remote(H), pc.remote(J)], pairs, {J: (H,)})

    assert (of_blockers(syncplan.plan(gone)), blocked(gone)[C].base) == ([], Base(frozenset({B}), frozenset({H})))
    assert (of_blockers(syncplan.plan(another)), blocked(another)[C].base) == ([block(C, J, K)], Base(frozenset({B}), frozenset({H})))


# Rule 917: a failure is that of one blocker.


def test_a_blocker_whose_failure_stays_is_left_out_of_the_merge_and_the_others_of_its_pair_are_merged():
    """Rule 917: a failure of `blocked-by` is that of one blocker. It stays while the local issue is blocked by
    that blocker and its twin is not, as they were when the step failed: no step names the blocker then, the sync
    base keeps what it held of it, the plan holds the failure among its open items, and every other blocker of the
    pair is merged, as every other pair is. It stays no more once the blocker left the local issue, once the twin
    is blocked by the twin of the blocker, and once the twin field of the blocker names another twin."""
    locals_ = [issue(A, G, B), issue(B, H, A, C), issue(C, J)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    pairs = [synced(A, G), synced(B, H), synced(C, J)]
    kept = {B: {A: syncplan.Refused(G, True, False)}}
    found = world(locals_, remotes, pairs, failed={(B, "blocked-by"): "GitHub answered 422: a cycle"}, refused=kept)
    plan = syncplan.plan(found)

    one = blocked(found)[B]
    assert (of_blockers(plan), items(plan)) == ([block(A, G, H), block(B, H, J)], [("failure", B, H, "blocked-by")])
    assert (one.refused, one.local, one.github, one.base) == (frozenset({A}), frozenset({A, C}), NONE, Base(NONE, NONE))
    mended = [
        world([issue(A, G, B), issue(B, H, C), issue(C, J)], remotes, pairs, refused=kept),
        world(locals_, remotes, pairs, {H: (G,)}, refused=kept),
        world([issue(A, K, B), issue(B, H, A, C), issue(C, J)], [pc.remote(K), pc.remote(H), pc.remote(J)], pairs, refused=kept),
    ]
    assert [blocked(one)[B].refused for one in mended] == [NONE] * 3
    assert [[step for step in of_blockers(syncplan.plan(one)) if step[1] == B] for one in mended] == [[block(B, H, J)], [block(B, H, J)], [block(B, H, J), block(B, H, K)]]


def test_a_blocker_whose_removal_failed_stays_in_the_sync_base_while_its_failure_stays():
    """Rule 917: the failure of a step that takes a blocker away is kept with the side that held the blocker, and
    stays while that side holds it and the other does not: the blocker is left out of the merge, and the sync base
    keeps it, so that the removal is carried once the failure is gone."""
    locals_ = [issue(A, G), issue(B, H)]
    remotes = [pc.remote(G), pc.remote(H)]
    pairs = [synced(A, G), base(B, H, (A,), (G,))]
    kept = {B: {A: syncplan.Refused(G, False, True)}}
    stays = world(locals_, remotes, pairs, {H: (G,)}, refused=kept)
    again = world(locals_, remotes, pairs, {H: (G,)})

    one = blocked(stays)[B]
    assert (of_blockers(syncplan.plan(stays)), one.refused, one.base) == ([], frozenset({A}), Base(frozenset({A}), frozenset({G})))
    assert of_blockers(syncplan.plan(again)) == [unblock(B, H, G)]


def test_a_twin_that_moved_is_a_blocker_by_the_address_it_has_now():
    """Rule 914: the twin of a pair that moved is read under the address its twin field names and holds the address
    it moved to, by which it blocks another twin and by which a step names it."""
    moved = f"{pc.ELSEWHERE}#9"
    locals_ = [issue(A, G), issue(B, H, A), issue(C, J)]
    remotes = [pc.remote(G, at=moved), pc.remote(H), pc.remote(J)]
    plan = syncplan.plan(world(locals_, remotes, [synced(A, G), synced(B, H), synced(C, J)], {J: (moved,)}, under={moved: G}))

    assert of_blockers(plan) == [block(B, H, moved), add(C, J, A)]


# Rule 916: where the steps stand, the documents of a plan and of a report, and an open step.


def test_the_steps_of_what_blocks_a_pair_stand_after_those_of_the_children_and_before_the_comments():
    """Rule 916: the steps of `blocked-by` stand in a plan with those of the children: after the creates, the
    writes of every pair and the steps of a parent, and before the comments; pair by pair in the order of the local
    keys, for each pair the writes to GitHub before the local ones, an addition before a removal, and the
    blockers of each in the order of their names."""
    both = pc.coduck_config(relations=BOTH, fields=pc.FIELDS | {"comments"})
    thread = syncplan.Thread("t1", (syncplan.Message("m1", "A word", None, "ada", "2026-11-01T12:00:00+00:00"),))
    locals_ = [replace(issue(A, G), parents=(B,)), issue(B, H, title="Another title"), issue(C, J, B, A), issue(D, None)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    pairs = [synced(A, G), synced(B, H), base(C, J, (D,), (K,))]
    found = pc.world(both, locals_, remotes, pairs, parents=dict.fromkeys((G, H, J)), blockers={G: (H,), H: (), J: (K,)}, threads={A: thread}, comments={G: ()})

    words = [one.step for one in syncplan.plan(found).steps]

    assert words == ["create-github", "create-local", "write-github", "link", "add-blocker", "block", "block", "post"]
    assert of_blockers(syncplan.plan(found)) == [add(A, G, B), block(C, J, G), block(C, J, H)]


def test_the_document_and_the_lines_of_a_plan_name_each_step_of_what_blocks_a_pair():
    """Rule 916: the document of a plan gives a step of `blocked-by` as every step, with the sync attribute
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
    assert lines[5:] == ["A sync run would create 0 issues on GitHub and 0 issues locally.", "It would change 2 relations on GitHub and 2 relations locally."]
    assert list(document) == ["format", "config", "sets", "steps", "links", "not_issue_files", "open_items", "creates_left"]


def test_the_last_lines_of_a_plan_count_the_relations_that_a_sync_run_would_change():
    """Rule 925: a plan whose steps hold steps of a relation between issues, of the parent of a pair or of what
    blocks one, says in one line how many relations a sync run would change on GitHub and how many locally, each
    such step being one: after the line that counts the issues it would create, which stays as it is, and before
    the one of the comments. A plan with no such step holds no such line."""
    def last_lines(*words: str) -> list[str]:
        steps = [{"step": word, "local": A, "github": G, "attribute": None, "from": None, "to": None, "where": H} for word in words]
        return syncplan.summary_lines({"steps": steps, "links": {"local": None, "github": None, "shown_too_many": 0}, "not_issue_files": [], "open_items": [], "creates_left": 0})

    created = "A sync run would create {} on GitHub and {} locally."

    assert last_lines("block") == [created.format("0 issues", "0 issues"), "It would change 1 relation on GitHub and 0 relations locally."]
    assert last_lines("add-child") == [created.format("0 issues", "0 issues"), "It would change 0 relations on GitHub and 1 relation locally."]
    assert last_lines(*syncplan.KIN, *syncplan.BLOCKING) == [created.format("0 issues", "0 issues"), "It would change 4 relations on GitHub and 4 relations locally."]
    assert last_lines("create-github", "create-local", "create-local", "write-github", "unlink", "link", "remove-blocker", "post", "receive") == [
        created.format("1 issue", "2 issues"),
        "It would change 2 relations on GitHub and 1 relation locally.",
        "It would post 1 message to GitHub and bring in 1 comment.",
    ]
    assert last_lines("create-github", "write-local", "put-in", "post") == [created.format("1 issue", "0 issues"), "It would post 1 message to GitHub and bring in 0 comments."]
    assert last_lines() == ["A sync run would write nothing to either side."]


def entry(step_id: int, word: str, local: str, github: str, before: object, after: object, result: str = "done", login: str | None = None, answer: str | None = None, attribute: str = "blocked-by") -> dict:
    return {"step_id": step_id, "step": word, "local": local, "github": github, "attribute": attribute, "before": before, "after": after, "where": after or before, "login": login, "result": result, "answer": answer}


def test_a_report_lists_a_step_of_what_blocks_a_pair_among_what_was_written():
    """Rule 916: the report of a sync run holds a `block` and an `unblock` among what was pushed and an
    `add-blocker` and a `remove-blocker` among what was pulled, each with the sync attribute `blocked-by`, after
    the steps of a parent, in the order they were taken. A `block` that found the twin blocked by that issue
    already says so in the answer of its last entry and is in no list. A step that failed is a failure, and the
    file STATUS marks a step of `blocked-by` as a write of its side, and gives no mark to one that is done and sent
    nothing, as it is in no list of the report (rule 891)."""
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
    entries.append(entries[6] | {"result": "failed", "answer": "GitHub refused: Validation failed: a cycle"})

    report = syncplan.report_json(NAME, 7, 3, entries, plan, "/the/folder")
    lines = syncplan.report_lines(report, {})

    assert report["pushed"] == [
        {"local": C, "github": J, "attribute": "parent", "from": None, "to": G},
        {"local": C, "github": J, "attribute": "blocked-by", "from": None, "to": H},
        {"local": C, "github": J, "attribute": "blocked-by", "from": G, "to": None},
    ]
    assert report["pulled"] == [{"local": D, "github": K, "attribute": "blocked-by", "from": None, "to": A}, {"local": D, "github": K, "attribute": "blocked-by", "from": B, "to": None}]
    assert report["failures"] == [{"local": A, "github": G, "attribute": "blocked-by", "step": "block", "answer": "GitHub refused: Validation failed: a cycle", "other": {"local": C, "github": J}}]
    assert lines[1:6] == [
        f"  pushed             {C}  {J}  parent: none to {G}",
        f"  pushed             {C}  {J}  blocked-by: none to {H}",
        f"  pushed             {C}  {J}  blocked-by: {G} to none",
        f"  pulled             {D}  {K}  blocked-by: none to {A}",
        f"  pulled             {D}  {K}  blocked-by: {B} to none",
    ]
    assert syncplan.status_lines([], entries) == [f"> {C} {J} parent", f"> {C} {J} blocked-by", f"< {D} {K} blocked-by"]
    assert syncplan.status_lines([syncplan.item("failure", A, G, "blocked-by"), syncplan.item("conflict", A, G, "parent")], []) == [f"C {A} {G} parent", f"F {A} {G} blocked-by"]


def test_the_report_names_the_blocker_of_a_step_of_what_blocks_a_pair_that_failed():
    """Rule 921: a failure of a step of what blocks a pair is that of one blocker, so the report names it: in
    `other` of the failure, with the local issue of the blocker and its twin, and in the line of the failure
    after the sync attribute. The entry of the step holds one of the two, the twin for a step that writes GitHub
    and the local issue for one that writes locally, and the plan gives the other; a blocker that the plan holds
    no pair of is named by the one that the entry holds, and a step that stayed open is named as one that failed
    is."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, A), issue(D, K)]
    plan = syncplan.plan(world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)], [synced(A, G), synced(B, H), synced(C, J), synced(D, K)]))
    refused = "GitHub refused: Validation failed: a cycle"
    begun = [
        entry(1, "block", A, G, None, J, result="begun", login="drake"),
        entry(2, "unblock", A, G, H, None, result="begun", login="drake"),
        entry(3, "add-blocker", C, J, None, B, result="begun"),
        entry(4, "remove-blocker", C, J, A, None, result="begun"),
        entry(5, "block", B, H, None, OUTSIDE, result="begun", login="drake"),
        entry(6, "write-github", D, K, "The width", "The widths", result="begun", login="drake", attribute="title"),
    ]
    answers = {1: refused, 2: "GitHub answered 403: Forbidden", 3: "the local issue is not blocked by it", 5: refused, 6: "GitHub answered 422: Validation Failed"}
    entries = [*begun, *(one | {"result": "failed", "answer": answers[one["step_id"]]} for one in begun if one["step_id"] in answers)]

    report = syncplan.report_json(NAME, 7, 3, entries, plan, "/the/folder")
    lines = syncplan.report_lines(report, {})

    assert report["failures"] == [
        {"local": A, "github": G, "attribute": "blocked-by", "step": "block", "answer": refused, "other": {"local": C, "github": J}},
        {"local": A, "github": G, "attribute": "blocked-by", "step": "unblock", "answer": "GitHub answered 403: Forbidden", "other": {"local": B, "github": H}},
        {"local": C, "github": J, "attribute": "blocked-by", "step": "add-blocker", "answer": "the local issue is not blocked by it", "other": {"local": B, "github": H}},
        {"local": C, "github": J, "attribute": "blocked-by", "step": "remove-blocker", "answer": None, "other": {"local": A, "github": G}},
        {"local": B, "github": H, "attribute": "blocked-by", "step": "block", "answer": refused, "other": {"local": None, "github": OUTSIDE}},
        {"local": D, "github": K, "attribute": "title", "step": "write-github", "answer": "GitHub answered 422: Validation Failed"},
    ]
    assert lines[1:7] == [
        f"  failed             block  {A}  {G}  blocked-by  {C}  {J}: {refused}",
        f"  failed             unblock  {A}  {G}  blocked-by  {B}  {H}: GitHub answered 403: Forbidden",
        f"  failed             add-blocker  {C}  {J}  blocked-by  {B}  {H}: the local issue is not blocked by it",
        f"  failed             remove-blocker  {C}  {J}  blocked-by  {A}  {G}: the step stayed open",
        f"  failed             block  {B}  {H}  blocked-by  {OUTSIDE}: {refused}",
        f"  failed             write-github  {D}  {K}  title: GitHub answered 422: Validation Failed",
    ]


def test_the_open_item_of_blocked_by_is_listed_once_for_each_blocker_whose_failure_is_kept():
    """Rule 922: the pair is one open item of `blocked-by`, however many of its blockers failed, and status and
    the file STATUS list it once for each blocker whose failure is kept: `by_blocker` gives the open item with
    that blocker, the words it failed with and the time it failed at, in the order of the names of the blockers.
    An open item of another kind or of another sync attribute, and one of `blocked-by` of which no failure is
    kept, stands as it is. The document of status holds the blocker and those words, and a line of the file STATUS
    the blocker after the sync attribute."""
    since = "2026-11-01T12:00:00+00:00"
    items = [item | {"since": since} for item in (syncplan.item("conflict", A, G, "title"), syncplan.item("failure", A, G, "blocked-by"), syncplan.item("failure", B, H, "blocked-by"), syncplan.item("failure", C, J, "labels"))]
    kept = {
        A: [
            {"blocker": {"local": C, "github": J}, "answer": "GitHub refused: a cycle", "since": "2026-11-02T08:00:00+00:00"},
            {"blocker": {"local": B, "github": H}, "answer": "GitHub answered 403: Forbidden", "since": "2026-11-03T08:00:00+00:00"},
        ],
        C: [{"blocker": {"local": A, "github": G}, "answer": "GitHub refused: no", "since": since}],
    }

    listed = syncplan.by_blocker(items, kept)
    document = syncplan.status_json(NAME, None, listed)

    assert listed == [
        items[0],
        items[1] | {"blocker": {"local": B, "github": H}, "answer": "GitHub answered 403: Forbidden", "since": "2026-11-03T08:00:00+00:00"},
        items[1] | {"blocker": {"local": C, "github": J}, "answer": "GitHub refused: a cycle", "since": "2026-11-02T08:00:00+00:00"},
        items[2],
        items[3],
    ]
    assert document["open_items"] == [
        {"kind": "conflict", "local": A, "github": G, "attribute": "title", "since": since},
        {"kind": "failure", "local": A, "github": G, "attribute": "blocked-by", "since": "2026-11-03T08:00:00+00:00", "blocker": {"local": B, "github": H}, "answer": "GitHub answered 403: Forbidden"},
        {"kind": "failure", "local": A, "github": G, "attribute": "blocked-by", "since": "2026-11-02T08:00:00+00:00", "blocker": {"local": C, "github": J}, "answer": "GitHub refused: a cycle"},
        {"kind": "failure", "local": B, "github": H, "attribute": "blocked-by", "since": since},
        {"kind": "failure", "local": C, "github": J, "attribute": "labels", "since": since},
    ]
    assert syncplan.status_lines(listed, []) == [f"C {A} {G} title", f"F {A} {G} blocked-by {B} {H}", f"F {A} {G} blocked-by {C} {J}", f"F {B} {H} blocked-by", f"F {C} {J} labels"]
    assert syncplan.by_blocker(items, {}) == items
    unpaired = syncplan.by_blocker(items[1:2], {A: [{"blocker": {"local": D, "github": None}, "answer": "GitHub refused: no", "since": since}, {"blocker": {"local": B, "github": H}, "answer": "GitHub refused: no", "since": since}]})
    assert syncplan.status_lines(unpaired, []) == [f"F {A} {G} blocked-by {B} {H}", f"F {A} {G} blocked-by {D}"]


def test_a_plan_and_a_report_name_the_blockers_of_an_open_item_of_blocked_by():
    """Rule 922: the pair is one open item of `blocked-by`, however many of its blockers failed, and the document
    of a plan and the report of a sync run name them in it: `blockers`, a list with `local` and `github` for each
    blocker whose failure stays, in the order of their names, which no other open item holds. Their lines hold a
    line for each such blocker, as the file STATUS and status do, under a count that holds the pair once. A
    blocker whose failure stays no more, as one that blocks the twin by now, is not named."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, B, A), issue(D, K, A)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    pairs = [synced(A, G), synced(B, H), synced(C, J), synced(D, K)]
    kept = {C: {B: syncplan.Refused(H, True, False), A: syncplan.Refused(G, True, False)}, D: {A: syncplan.Refused(G, True, False)}}
    failed = {(C, "title"): "GitHub answered 422: Validation Failed", (C, "blocked-by"): "GitHub refused: a cycle"}
    plan = syncplan.plan(world(locals_, remotes, pairs, {K: (G,)}, failed=failed, refused=kept))
    since = "2026-11-01T12:00:00+00:00"

    document = syncplan.plan_json(plan, {})
    left = replace(plan, open_items=tuple(item | {"since": since} for item in plan.open_items), refused={C: ({"local": B, "github": H},)})
    report = syncplan.report_json(NAME, 7, 3, [], left, "/the/folder")

    title = {"kind": "failure", "local": C, "github": J, "attribute": "title", "since": None}
    of_blockers = {"kind": "failure", "local": C, "github": J, "attribute": "blocked-by", "since": None}
    assert plan.refused == {C: ({"local": A, "github": G}, {"local": B, "github": H})}
    assert document["open_items"] == [title, of_blockers | {"blockers": [{"local": A, "github": G}, {"local": B, "github": H}]}]
    assert syncplan.plan_lines(document, {})[-4:] == ["A sync run would leave 2 open items:", f"  F {C} {J} title", f"  F {C} {J} blocked-by {A} {G}", f"  F {C} {J} blocked-by {B} {H}"]
    assert report["open_items"] == [title | {"since": since}, of_blockers | {"since": since, "blockers": [{"local": B, "github": H}]}]
    assert syncplan.report_lines(report, {})[2:5] == ["2 open items:", f"  F {C} {J} title", f"  F {C} {J} blocked-by {B} {H}"]
    assert syncplan.plan_json(replace(plan, refused={}), {})["open_items"] == [title, of_blockers]


def test_an_open_step_of_what_blocks_a_pair_is_merged_again_by_the_next_sync_run():
    """Rule 916: a step of `blocked-by` that an earlier sync run left open is neither made again nor taken as made
    by what its entries say: both sides are read and the set is merged again, as an open write of a sync attribute
    is."""
    for word in syncplan.BLOCKING:
        begun = [entry(1, word, C, J, None, G, result="begun") | {"at": "2026-11-01T12:00:00+00:00"}]
        assert syncplan.recovery(begun, J, None, pc.NOW, 15) == "remerge"
        assert syncplan.recovery([*begun, begun[0] | {"result": "done"}], J, None, pc.NOW, 15) == "done"
    assert (syncplan.BLOCKING, syncplan.BLOCKING_ON_GITHUB) == (("block", "unblock", "add-blocker", "remove-blocker"), ("block", "unblock"))
    assert set(syncplan.BLOCKING) <= syncplan.WRITES
