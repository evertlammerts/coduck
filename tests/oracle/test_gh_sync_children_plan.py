"""Rules 901 to 909: the plan of the sync of the children of an issue, held with Worlds made by hand, with no
repository, no database and no GitHub. With `relations = ["children"]` a sync config merges one more sync attribute
for each of its pairs, `parent`: which issue the pair is a part of. Locally that is the issue whose list of children
names the local issue, among the local issues that the sync config pairs; on GitHub the parent of the twin, where
that parent is the twin of a pair. It is merged against a sync base that the pairs cache keeps for the sync config,
and what follows are the steps `link` and `unlink`, for the twin, and `add-child` and `remove-child`, for the local
issue, which stand in a plan after the steps of the project and before those of the comments.

The commands are held in tests/oracle/test_gh_sync_children.py and the project syncs in
tests/oracle/test_gh_sync_children_projects.py."""

from __future__ import annotations

from dataclasses import replace

import pytest

import syncpaircases as pc
from coduck import syncconfig, syncplan
from coduck.syncvalues import Base, Taken
from syncpaircases import A, B, C, D, G, H, J, items, shown, step

CHILDREN = frozenset({"children"})
CONFIG = pc.coduck_config(relations=CHILDREN)
# The name of the sync config of the Worlds of pc.world, and what the pairs cache keeps the sync base of parent under.
NAME = "work"
SLOT = f"parent {NAME}"
K = f"{pc.REPO}#44"
OUTSIDE = f"{pc.ELSEWHERE}#7"
PROJECT, BOARD = "orgs/acme/projects/7", "12-launch"
PARENT_ISSUE = f"{pc.REPO}#1"


def issue(key: str, twin: str | None, *parents: str, **given) -> syncplan.Local:
    """A local issue that is a child of the issues named."""
    return replace(pc.local(key, twin, **given), parents=tuple(parents))


def world(locals_, remotes, pairs=(), above: dict[str, str | None] | None = None, config: syncconfig.Config = CONFIG, **changes) -> syncplan.World:
    """A World in which the look read the parent of every twin: the one given for it, and else none."""
    return pc.world(config, locals_, remotes, pairs, parents={one.address: None for one in remotes} | (above or {}), **changes)


def base(key: str, twin: str, local: str | None, github: str | None) -> syncplan.Cached:
    """A pair whose sync base of the parent holds the two halves given, and of every other sync attribute what the
    issues of pc.local and pc.remote hold."""
    held = pc.based(pc.local(key, twin), pc.remote(twin)).base
    return syncplan.Cached(key, twin, {**held, SLOT: Base(local, github)}, None)


def synced(key: str, twin: str) -> syncplan.Cached:
    """A pair with a sync base of every sync attribute but the parent."""
    return pc.based(pc.local(key, twin), pc.remote(twin))


def kin(found: syncplan.World) -> dict[str, syncplan.Kin]:
    reading = syncplan.read_world(found)
    return syncplan.kinship(found, reading, syncplan.sets(found, reading))


def of_parent(plan: syncplan.Plan) -> list[tuple]:
    return [one for one in shown(plan.steps) if one[0] in syncplan.KIN]


def link(child: str, twin: str, parent: str) -> tuple:
    return step("link", child, twin, "parent", None, parent, parent)


def unlink(child: str, twin: str, parent: str) -> tuple:
    return step("unlink", child, twin, "parent", parent, None, parent)


def add(child: str, twin: str, parent: str) -> tuple:
    return step("add-child", child, twin, "parent", None, parent, parent)


def remove(child: str, twin: str, parent: str) -> tuple:
    return step("remove-child", child, twin, "parent", parent, None, parent)


# Rule 900: nothing is synced without `relations`.


def test_a_sync_config_that_names_no_relation_plans_nothing_of_a_parent():
    """Rule 900: a sync config that does not name `children` merges no parent, whatever the two sides hold: its
    plan is the plan of the same World without the children and the sub-issues, and names no local parent."""
    plain = pc.coduck_config()
    locals_ = [issue(A, G), issue(B, H, A), issue(C, J, A, B)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    pairs = [synced(A, G), synced(B, H), synced(C, J)]

    related = syncplan.plan(world(locals_, remotes, pairs, {H: G, J: OUTSIDE}, config=plain))
    bare = syncplan.plan(pc.world(plain, [pc.local(A, G), pc.local(B, H), pc.local(C, J)], remotes, pairs))

    assert (shown(related.steps), items(related), related.local_parents) == (shown(bare.steps), items(bare), ()) == ([], [], ())
    assert kin(world(locals_, remotes, pairs, {H: G}, config=plain)) == {}


# Rules 901 and 902: the two values, and the first merge.

FIRST = [
    ("neither side holds a parent: that is the sync base", (), None, [], Base(None, None), "equal"),
    ("both sides hold the same parent: that is the sync base", (A,), G, [], Base(A, G), "equal"),
    ("the local issue holds a parent and its twin none: the twin is linked", (A,), None, [link(B, H, G)], Base(A, G), "push"),
    ("the twin holds a parent and the local issue none: the local issue becomes a child", (), G, [add(B, H, A)], Base(A, G), "pull"),
    ("the twin is under an issue outside the pairs, and the local issue holds no parent: nothing differs", (), OUTSIDE, [], Base(None, None), "equal"),
]


@pytest.mark.parametrize(("local_parents", "above", "steps", "left", "outcome"), [case[1:] for case in FIRST], ids=[case[0] for case in FIRST])
def test_a_pair_without_a_sync_base_of_its_parent_is_merged_for_the_first_time(local_parents, above, steps, left, outcome):
    """Rule 902: a pair with no sync base of `parent`. Where both sides say the same, that is the sync base; where
    one side holds a parent and the other none, the relation is made on the side that lacks it; and a parent on
    GitHub that is the twin of no pair equals none."""
    found = world([issue(A, G), issue(B, H, *local_parents)], [pc.remote(G), pc.remote(H)], [synced(A, G), synced(B, H)], {H: above})
    plan = syncplan.plan(found)

    merged = kin(found)[B].merged
    assert merged is not None
    assert (of_parent(plan), items(plan), merged.outcome, merged.base) == (steps, [], outcome, left)
    assert [one.base for one in plan.steps if one.step in syncplan.KIN] == [left] * len(steps)


def under_another(other: str, child: str, parent: str) -> str:
    """What the link of a twin that is a sub-issue of another issue is refused with."""
    return f"its twin is a sub-issue of {other} on GitHub, which gives an issue one parent, and the GitHub sync never takes an issue from another parent: unlink it from {other} there, or take {child} out of the children of {parent}"


@pytest.mark.parametrize("was", [None, Base(None, None)], ids=["with no sync base", "with a sync base of no parent"])
def test_a_link_that_an_issue_outside_the_pairs_stops_is_no_step_but_the_failure_a_sync_run_would_make(was):
    """Rule 905: where the local issue holds a parent and the look read its twin under an issue outside the pairs,
    GitHub will not take the link, and the sync never takes a twin from another parent. So the plan holds no link:
    the pair is not merged, and its open item is the failure that a sync run would make of it, with the words of
    that failure, which name the other parent. The document of the plan gives those words in `answer`, its lines
    after the line of the open item, and the local parent is not named as one that is left alone. Rule 950: the
    open item names the parent that the pair was to get, the local parent with its twin: as `parent` in the
    document, and after the sync attribute in its line."""
    pairs = [synced(A, G), synced(B, H) if was is None else base(B, H, was.local, was.github)]
    found = world([issue(A, G), issue(B, H, A)], [pc.remote(G), pc.remote(H)], pairs, {H: OUTSIDE})
    plan = syncplan.plan(found)

    one = kin(found)[B]
    words = under_another(OUTSIDE, B, A)
    document = syncplan.plan_json(plan, {})
    assert (of_parent(plan), items(plan), plan.local_parents) == ([], [("failure", B, H, "parent")], ())
    assert (one.merged, one.blocked, one.local, one.github, one.above) == (None, OUTSIDE, A, None, OUTSIDE)
    assert plan.answers == {(B, "parent"): words}
    assert (plan.parents, document["open_items"]) == ({B: {"local": A, "github": G}}, [{"kind": "failure", "local": B, "github": H, "attribute": "parent", "since": None, "parent": {"local": A, "github": G}, "answer": words}])
    assert syncplan.plan_lines(document, {})[1:] == ["A sync run would write nothing to either side.", "A sync run would leave 1 open item:", f"  F {B} {H} parent {A} {G}: {words}"]


def test_two_different_parents_without_a_sync_base_are_a_conflict_that_a_choice_settles():
    """Rule 902: a pair with no sync base whose local issue is a child of one pair and whose twin is a sub-issue of
    the twin of another is a conflict of `parent`, an open item that writes nothing; the side the user took is
    written to the other: the twin is unlinked and linked, or the local issue is taken out of the one list of
    children and added to the other."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, A)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    pairs = [synced(A, G), synced(B, H), synced(C, J)]

    open_ = syncplan.plan(world(locals_, remotes, pairs, {J: H}))
    ours = syncplan.plan(world(locals_, remotes, pairs, {J: H}, taken={(C, "parent"): Taken("local", None)}))
    theirs = syncplan.plan(world(locals_, remotes, pairs, {J: H}, taken={(C, "parent"): Taken("github", None)}))

    assert (of_parent(open_), items(open_)) == ([], [("conflict", C, J, "parent")])
    assert (of_parent(ours), items(ours)) == ([unlink(C, J, H), link(C, J, G)], [])
    assert (of_parent(theirs), items(theirs)) == ([remove(C, J, A), add(C, J, B)], [])
    assert [one.base for one in ours.steps] == [Base(None, None), Base(A, G)]
    assert [one.base for one in theirs.steps] == [Base(None, None), Base(B, H)]


# Rule 902: the merge against the sync base, in each direction.

CHANGES = [
    ("a child added locally", Base(None, None), (A,), None, [link(C, J, G)], [Base(A, G)]),
    ("a child removed locally", Base(A, G), (), G, [unlink(C, J, G)], [Base(None, None)]),
    ("a child moved locally", Base(A, G), (B,), G, [unlink(C, J, G), link(C, J, H)], [Base(None, None), Base(B, H)]),
    ("a sub-issue added on GitHub", Base(None, None), (), G, [add(C, J, A)], [Base(A, G)]),
    ("a sub-issue removed on GitHub", Base(A, G), (A,), None, [remove(C, J, A)], [Base(None, None)]),
    ("a sub-issue moved on GitHub", Base(A, G), (A,), H, [remove(C, J, A), add(C, J, B)], [Base(None, None), Base(B, H)]),
    ("a sub-issue moved on GitHub under an issue outside the pairs, which is removed locally", Base(A, G), (A,), OUTSIDE, [remove(C, J, A)], [Base(None, None)]),
    ("nothing changed", Base(A, G), (A,), G, [], []),
    ("both sides made the same move", Base(A, G), (B,), H, [], []),
    ("both sides removed the relation", Base(A, G), (), None, [], []),
]


@pytest.mark.parametrize(("was", "local_parents", "above", "steps", "bases"), [case[1:] for case in CHANGES], ids=[case[0] for case in CHANGES])
def test_what_one_side_changed_since_the_sync_base_reaches_the_other(was, local_parents, above, steps, bases):
    """Rule 902: each side is compared with its own half of the sync base. A child that one side added is added
    on the other, one that it removed is removed there, and one that it moved is moved: on GitHub by an unlink
    and a link, locally out of the one list of children and into the other. The step that takes the relation away
    leaves a sync base of no parent, and the one that makes the new relation the sync base of that relation, so
    that a move that stopped between the two is carried on by the next merge."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, *local_parents)]
    pairs = [synced(A, G), synced(B, H), base(C, J, was.local, was.github)]
    plan = syncplan.plan(world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J)], pairs, {J: above}))

    assert (of_parent(plan), items(plan)) == (steps, [])
    assert [one.base for one in plan.steps if one.step in syncplan.KIN] == bases


def test_a_sync_base_moves_without_a_step_where_both_sides_came_to_the_same_parent():
    """Rule 902: where both sides hold the same parent and the sync base does not say so, nothing is written, and
    the merge gives the sync base that a sync run keeps."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, B)]
    found = world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J)], [synced(A, G), synced(B, H), base(C, J, A, G)], {J: H})

    merged = kin(found)[C].merged

    assert merged is not None and (merged.outcome, merged.base) == ("both", Base(B, H))
    assert of_parent(syncplan.plan(found)) == []


def test_a_change_of_both_sides_to_different_parents_is_a_conflict():
    """Rule 902: a relation that both sides changed, to two different parents, is a conflict, and so is a child
    that one side moved and the other removed."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J), issue(D, K, B)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    pairs = [synced(A, G), synced(B, H), synced(C, J), base(D, K, A, G)]

    moved = syncplan.plan(world(locals_, remotes, pairs, {K: J}))
    removed = syncplan.plan(world(locals_, remotes, pairs, {K: None}))

    assert (of_parent(moved), items(moved)) == ([], [("conflict", D, K, "parent")])
    assert (of_parent(removed), items(removed)) == ([], [("conflict", D, K, "parent")])


# Rule 903: one parent on GitHub, several in CoDuck.


def test_a_local_issue_with_several_parents_is_merged_with_the_one_whose_twin_is_the_parent_on_github():
    """Rule 903: of the local parents among the pairs, the one whose twin is the parent on GitHub is the value of
    the local side, so the two sides are equal; the others are left alone and named."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J), issue(D, K, A, B, C)]
    found = world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)], [synced(A, G), synced(B, H), synced(C, J), synced(D, K)], {K: H})

    plan = syncplan.plan(found)
    one = kin(found)[D]

    assert (one.local, one.github, one.others) == (B, H, (A, C))
    assert (of_parent(plan), items(plan)) == ([], [])
    assert plan.local_parents == ({"local": D, "github": K, "parent": A}, {"local": D, "github": K, "parent": C})


def test_a_local_issue_with_several_parents_is_else_merged_with_the_first_by_the_order_of_names():
    """Rule 903: where the twin has no parent, or one that is none of the local parents, the first local parent by
    the order of names is the value of the local side, a run of digits read as its number, and the others are
    left alone and named."""
    nine, ten = "9-the-list", "10-the-rows"
    locals_ = [issue(ten, G), issue(nine, H), issue(C, J, ten, nine)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    pairs = [synced(ten, G), synced(nine, H), synced(C, J)]

    plan = syncplan.plan(world(locals_, remotes, pairs))

    assert of_parent(plan) == [link(C, J, H)]
    assert plan.local_parents == ({"local": C, "github": J, "parent": ten},)


HELD = [
    ("GitHub moved the twin under the twin of a third pair: the local issue is moved", (A, B), Base(B, H), J, [remove(D, K, B), add(D, K, C)], (A,)),
    ("the same where the parent of the sync base is the first by name", (A, B), Base(A, G), J, [remove(D, K, A), add(D, K, C)], (B,)),
    ("GitHub unlinked the twin: the local issue leaves the parent that the sync base holds", (A, B), Base(B, H), None, [remove(D, K, B)], (A,)),
    ("a pair that comes first by name was added: the parent of the sync base stays the one merged", (A, B), Base(B, H), H, [], (A,)),
    ("the local issue left the parent of the sync base: the first by name of those left is merged", (A, C), Base(B, H), H, [unlink(D, K, H), link(D, K, G)], (C,)),
]


@pytest.mark.parametrize(("local_parents", "was", "above", "steps", "others"), [case[1:] for case in HELD], ids=[case[0] for case in HELD])
def test_of_several_local_parents_the_one_that_the_sync_base_holds_is_merged_before_the_first_by_name(local_parents, was, above, steps, others):
    """Rules 902 and 903: where the parent on GitHub is the twin of none of the local parents, the local parent
    that the sync base holds is the value of the local side, before the first by the order of names. So a change
    that GitHub alone made is read as one whatever the names of the parents are: the local issue leaves the parent
    that GitHub took it from, and no conflict is left for a change of one side. The others are left alone."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J), issue(D, K, *local_parents)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    pairs = [synced(A, G), synced(B, H), synced(C, J), base(D, K, was.local, was.github)]
    found = world(locals_, remotes, pairs, {K: above})

    plan = syncplan.plan(found)

    assert (of_parent(plan), items(plan)) == (steps, [])
    assert kin(found)[D].others == others


# Rule 909: a sync base whose parent is no pair of this look, or no pair of the store any more.

AWAY = [
    ("both sides hold the relation still: nothing is merged, and the sync base stays", (A,), G, [], [], "equal", None, ()),
    ("GitHub unlinked the twin: nothing is written, and the sync base stays until the parent is a pair again", (A,), None, [], [], "equal", None, ()),
    ("GitHub moved the twin under the twin of a pair: the local issue becomes a child of that one too", (A,), H, [add(C, J, B)], [], "pull", Base(B, H), ()),
    ("the local issue left the parent: nothing is written, and the sync base stays", (), G, [], [], "equal", None, ()),
    ("the local issue moved to a pair: its link is stopped by the parent that the twin still has", (B,), G, [], [("failure", C, J, "parent")], None, None, ()),
    ("the local issue became a child of a pair too: that one is left alone and named", (A, B), G, [], [], "equal", None, (B,)),
    ("both sides let go of the relation: the sync base moves", (), None, [], [], "equal", Base(None, None), ()),
    ("both sides moved to the same pair: the sync base moves", (B,), H, [], [], "equal", Base(B, H), ()),
    ("the local issue moved to a pair and the twin was unlinked by hand: the twin is linked", (B,), None, [link(C, J, H)], [], "push", Base(B, H), ()),
]


@pytest.mark.parametrize(("local_parents", "above", "steps", "open_", "outcome", "left", "others"), [case[1:] for case in AWAY], ids=[case[0] for case in AWAY])
def test_while_the_parent_of_the_sync_base_is_no_pair_a_side_that_still_holds_it_is_unchanged(local_parents, above, steps, open_, outcome, left, others):
    """Rule 909: the parent that the sync base of a pair names can be no pair of a look, as one that left the sync
    sets or whose twin could not be read. It then equals none on both sides, which is no change of either: each
    side is read by the relation itself, unchanged while the local issue is a child of that local parent and
    while the twin has that parent on GitHub. While either is so and neither side holds a parent among the pairs,
    the sync base stays and no step names that parent, so that the change of the other side is carried once the
    parent is a pair again, and a relation that one side removed meanwhile does not come back from the other.
    What the sides hold among the pairs of the look is merged as for a pair with no sync base, also once neither
    side holds the relation: a twin that was unlinked from that parent by hand, as the failure of its link says,
    is linked under the twin of the local parent."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, *local_parents)]
    pairs = [synced(A, G), synced(B, H), base(C, J, A, G)]
    found = world(locals_, [pc.remote(H), pc.remote(J)], pairs, {J: above}, failed={(A, "twin"): "GitHub answered 403"})

    plan = syncplan.plan(found)
    one = kin(found)[C]

    assert (of_parent(plan), [entry for entry in items(plan) if entry[3] == "parent"]) == (steps, open_)
    assert (None if one.merged is None else (one.merged.outcome, one.merged.base), one.others) == (None if outcome is None else (outcome, left), others)
    assert plan.local_parents == tuple({"local": C, "github": J, "parent": parent} for parent in others)
    assert (one.blocked, sorted(kin(found))) == (G if outcome is None else None, [B, C])


def test_a_sync_base_whose_parent_is_no_pair_of_the_store_any_more_is_none():
    """Rule 909: the sync base of a parent names a relation between two pairs, and holds while those two are a
    pair of the store, by the twin field of that local issue. A local parent that was deleted and whose twin got a
    new local issue, and one that names another twin by now, are that pair no more: the child is merged as a pair
    with no sync base, so that its twin under the same issue on GitHub makes it a child of the new local issue,
    and the child of a parent with a new twin has its twin linked under that one. Nothing is unlinked and no child
    is taken out for a parent that was deleted or paired anew."""
    new, other = "20-the-list-again", f"{pc.REPO}#50"
    again = world([issue(new, G), issue(C, J)], [pc.remote(G), pc.remote(J)], [synced(new, G), base(C, J, A, G)], {J: G})
    anew = world([issue(A, other), issue(C, J, A)], [pc.remote(other), pc.remote(J)], [synced(A, other), base(C, J, A, G)], {J: None})

    assert of_parent(syncplan.plan(again)) == [add(C, J, new)]
    assert of_parent(syncplan.plan(anew)) == [link(C, J, other)]
    assert [syncplan.standing(found, Base(A, G)) for found in (again, anew)] == [None, None]
    assert syncplan.standing(world([issue(A, G)], [pc.remote(G)]), Base(A, G)) == Base(A, G)


def test_a_parent_that_the_sync_config_does_not_pair_is_no_parent_on_either_side():
    """Rules 901 and 907: a relation whose other end is no pair of the sync config is not synced, and brings no
    issue into a sync set. A local parent with no twin is none, also where it is in the sync set and gets a twin
    by this plan; one whose twin was not read is none; a parent on GitHub that no local issue names is none, and
    it gets its local issue by the rule of every issue of the sync set, never for the relation."""
    unpaired, unread = issue(A, None), issue(D, K)
    locals_ = [unpaired, unread, issue(B, H, A, D), issue(C, J)]
    found = world(locals_, [pc.remote(H), pc.remote(J)], [synced(B, H), synced(C, J), synced(D, K)], {H: None, J: OUTSIDE}, failed={(D, "twin"): "GitHub answered 403"})

    plan = syncplan.plan(found)
    held = kin(found)

    assert of_parent(plan) == [] and plan.local_parents == ()
    assert [(one.local, one.github, one.others) for one in (held[B], held[C])] == [(None, None, ()), (None, None, ())]
    assert [one for one in shown(plan.steps) if one[0] == "create-github"] == [step("create-github", A, where=pc.REPO)]
    assert [one for one in shown(plan.steps) if one[0] == "create-local"] == []
    assert plan.sets == syncplan.plan(pc.world(CONFIG, [pc.local(A), pc.local(D, K), pc.local(B, H), pc.local(C, J)], [pc.remote(H), pc.remote(J)], [synced(B, H), synced(C, J), synced(D, K)], failed={(D, "twin"): "GitHub answered 403"})).sets


def test_a_pair_whose_parent_the_look_did_not_read_is_not_merged():
    """Rule 904: the plan merges the parent of a pair only where its World holds the parent of the twin, as the
    look read it: a twin of which it holds none, as one that GitHub could not resolve, changes nothing."""
    locals_ = [issue(A, G), issue(B, H, A)]
    found = pc.world(CONFIG, locals_, [pc.remote(G), pc.remote(H)], [synced(A, G), base(B, H, None, None)], parents={G: None})

    plan = syncplan.plan(found)

    assert (of_parent(plan), items(plan), sorted(kin(found))) == ([], [], [A])


def test_a_failure_of_the_parent_that_stays_leaves_the_pair_out_of_the_merge():
    """Rule 906: while the World holds a failure of `parent` of a pair, its parent is not merged, and the failure
    is an open item of that sync attribute; the local parents that are left alone are named all the same."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, A, B)]
    found = world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J)], [synced(A, G), synced(B, H), synced(C, J)], {J: OUTSIDE}, failed={(C, "parent"): f"its twin is a sub-issue of {OUTSIDE}"})

    plan = syncplan.plan(found)

    assert (of_parent(plan), items(plan)) == ([], [("failure", C, J, "parent")])
    assert (kin(found)[C].merged, kin(found)[C].above) == (None, OUTSIDE)
    assert plan.local_parents == ({"local": C, "github": J, "parent": B},)


def test_a_twin_that_moved_is_a_parent_by_the_address_it_has_now():
    """Rules 901 and 905: the steps name each issue on GitHub by the address it has now, also a twin that moved to
    another repository and whose twin field names the address it had."""
    there = f"{pc.ELSEWHERE}#3"
    locals_ = [issue(A, G), issue(B, H, A)]
    found = pc.world(CONFIG, locals_, [pc.remote(G, at=there), pc.remote(H)], [synced(A, G), base(B, H, None, None)], under={there: G}, parents={G: None, H: None})

    plan = syncplan.plan(found)

    assert of_parent(plan) == [link(B, H, there)]
    arrived = pc.world(CONFIG, [issue(A, G), issue(B, H)], [pc.remote(G, at=there), pc.remote(H)], [synced(A, G), base(B, H, None, None)], under={there: G}, parents={G: None, H: there})
    assert of_parent(syncplan.plan(arrived)) == [add(B, H, A)]


# Rule 905: where the steps stand in a plan.


def test_the_steps_of_the_parent_stand_after_the_steps_of_the_project_and_before_the_comments():
    """Rule 905: a plan holds the steps of `parent` after the creates, after the writes of every pair and after
    the steps of the project, so that both twins exist and stand where the board puts them, and before the steps of
    the comments; pair by pair in the order of the local keys, the unlink of a move before its link."""
    config = pc.config("coduck", root="project", project=BOARD, create_product=pc.PRODUCT, repo=None, github_project=PROJECT, fields=pc.FIELDS | {"projects", "comments"}, relations=CHILDREN)
    slot = syncplan.projects_key(config)
    on_board = (BOARD,)
    locals_ = [issue(A, G, boards=on_board, title="Renamed"), issue(B, H, A, boards=on_board), issue(C, J, boards=on_board), issue(D, None, boards=on_board)]
    remotes = [pc.remote(G, projects=(PROJECT,)), pc.remote(H, projects=(PROJECT,)), pc.remote(J)]
    pairs = [
        syncplan.Cached(A, G, {**synced(A, G).base, slot: Base(True, True)}, None),
        syncplan.Cached(B, H, {**base(B, H, C, J).base, slot: Base(True, True)}, None),
        syncplan.Cached(C, J, {**synced(C, J).base, slot: Base(False, False)}, None),
    ]
    thread = syncplan.Thread("t1", (syncplan.Message("m1", "Seen on the board.", None, "ada", "2026-11-01T12:00:00+00:00"),))
    found = pc.world(config, locals_, remotes, pairs, parents={G: None, H: J, J: None}, threads={A: thread}, comments={G: ()})

    plan = syncplan.plan(found)

    assert [one[0] for one in shown(plan.steps)] == ["create-github", "write-github", "put-in", "unlink", "link", "post"]
    assert of_parent(plan) == [unlink(B, H, J), link(B, H, G)]
    assert set(syncplan.KIN) <= syncplan.WRITES


# Rule 907: a project sync with a parent issue.


def test_an_issue_on_the_board_of_a_project_synced_with_a_parent_issue_keeps_its_local_relation_local():
    """Rule 907: in a project sync with a parent issue, the twin of an issue on the board is a direct sub-issue of
    the parent issue, or is made one by the steps of the project, so no link under another twin is planned for it:
    the parent issue reads as outside, the local relation to another issue of the board stays local, and it is
    named among the local parents that are left alone, as no failure and no open item."""
    config = pc.config("coduck", root="project", project=BOARD, create_product=pc.PRODUCT, repo=None, parent=PARENT_ISSUE, fields=pc.FIELDS | {"projects"}, relations=CHILDREN)
    slot = syncplan.projects_key(config)
    on_board = (BOARD,)
    locals_ = [issue(A, G, boards=on_board), issue(B, H, A, boards=on_board), issue(C, J, A, boards=on_board)]
    remotes = [pc.remote(G, projects=(PARENT_ISSUE,)), pc.remote(H, projects=(PARENT_ISSUE,)), pc.remote(J)]
    pairs = [syncplan.Cached(key, twin, {**synced(key, twin).base, slot: Base(True, True)}, None) for key, twin in ((A, G), (B, H))] + [synced(C, J)]
    found = pc.world(config, locals_, remotes, pairs, parents={G: PARENT_ISSUE, H: PARENT_ISSUE, J: None})

    plan = syncplan.plan(found)

    assert shown(plan.steps) == [step("put-in", C, J, "projects", False, True, PARENT_ISSUE)]
    assert items(plan) == []
    assert plan.local_parents == ({"local": B, "github": H, "parent": A}, {"local": C, "github": J, "parent": A})
    assert [(key, one.merged) for key, one in kin(found).items() if key != A] == [(B, None), (C, None)]


def test_a_sub_issue_that_was_moved_below_another_on_github_arrives_as_a_child_of_that_one():
    """Rule 907: only a link is kept back for an issue on the board. A twin that a colleague moved from the parent
    issue under the twin of another issue of the board leaves the board, by the merge of `projects`, and becomes a
    child of that issue locally, by the merge of `parent`; and the project itself, which the parent issue is the
    twin of, is no parent of any pair."""
    config = pc.config("coduck", root="project", project=BOARD, create_product=pc.PRODUCT, repo=None, parent=PARENT_ISSUE, fields=pc.FIELDS | {"projects"}, relations=CHILDREN)
    slot = syncplan.projects_key(config)
    on_board = (BOARD,)
    key = syncplan.project_key(BOARD)
    project = syncplan.Local(key, PARENT_ISSUE, {"title": "Launch", "text": "", "state": "open"}, None, pc.CHANGED, None, frozenset(), False)
    locals_ = [issue(A, G, boards=on_board), issue(B, H, boards=on_board), project]
    remotes = [pc.remote(G, projects=(PARENT_ISSUE,)), pc.remote(H), syncplan.Remote(PARENT_ISSUE, {"title": "Launch", "text": "", "state": "open"}, "node of the parent issue", "octocat", pc.UPDATED, frozenset())]
    pairs = [syncplan.Cached(one, twin, {**synced(one, twin).base, slot: Base(True, True)}, None) for one, twin in ((A, G), (B, H))]
    pairs.append(syncplan.Cached(key, PARENT_ISSUE, {attribute: Base(value, value) for attribute, value in (("title", "Launch"), ("text", ""), ("state", "open"))}, None))
    found = pc.world(config, locals_, remotes, pairs, parents={G: PARENT_ISSUE, H: G})

    plan = syncplan.plan(found)

    assert shown(plan.steps) == [step("take-out", B, H, "projects", True, False, BOARD), add(B, H, A)]
    assert sorted(kin(found)) == [A, B] and plan.local_parents == ()


def parent_config() -> syncconfig.Config:
    """A project sync of the board with the parent issue, which syncs the board and the children."""
    return pc.config("coduck", root="project", project=BOARD, create_product=pc.PRODUCT, repo=None, parent=PARENT_ISSUE, fields=pc.FIELDS | {"projects"}, relations=CHILDREN)


def on_the_board(config: syncconfig.Config, key: str, twin: str) -> syncplan.Cached:
    """A pair whose sync base says that both of its issues are in the project."""
    return syncplan.Cached(key, twin, {**synced(key, twin).base, syncplan.projects_key(config): Base(True, True)}, None)


@pytest.mark.parametrize("rooted", [{"parent": PARENT_ISSUE}, {"github_project": PROJECT}], ids=["with a parent issue", "with a GitHub Project"])
def test_a_pair_in_no_sync_set_is_merged_for_its_parent_in_the_plan_that_takes_it_off_the_board(rooted):
    """Rules 881 and 901: an issue in the inbox is outside the local sync set, so its pair is in a sync set only
    while its twin is in the project. Once the twin is in no more, the pair is in no sync set, and the plan that
    takes its local issue off the board merges its parent as well, since no later plan reads the two: a twin that
    was moved under the twin of a board issue makes its local issue a child of that issue, and so does one that
    was moved under the twin of another issue which leaves the board in the same plan. A pair in no sync set that
    the plan takes off no board, as one whose issue left the board before, is not merged, whatever parent the
    World holds of its twin: a relation brings no issue into a sync set."""
    config = pc.config("coduck", root="project", project=BOARD, create_product=pc.PRODUCT, repo=None, fields=pc.FIELDS | {"projects"}, relations=CHILDREN, **rooted)
    root = str(config.github_root)
    locals_ = [issue(A, G, boards=(BOARD,)), issue(B, H, boards=(BOARD,), state="inbox"), issue(C, J, boards=(BOARD,), state="inbox"), issue(D, K, state="inbox")]
    remotes = [pc.remote(G, projects=(root,)), pc.remote(H), pc.remote(J), pc.remote(K)]
    left_before = syncplan.Cached(D, K, {**synced(D, K).base, syncplan.projects_key(config): Base(False, False)}, None)
    pairs = [on_the_board(config, A, G), on_the_board(config, B, H), on_the_board(config, C, J), left_before]
    found = pc.world(config, locals_, remotes, pairs, parents={G: rooted.get("parent"), H: G, J: H, K: G})

    plan = syncplan.plan(found)

    assert (dict(plan.sets.paired), sorted(kin(found))) == ({A: G}, [A, B, C])
    assert shown(plan.steps) == [step("take-out", B, H, "projects", True, False, BOARD), step("take-out", C, J, "projects", True, False, BOARD), add(B, H, A), add(C, J, B)]
    assert ([one.base for one in plan.steps if one.step in syncplan.KIN], items(plan), plan.local_parents) == ([Base(A, G), Base(B, H)], [], ())


def test_an_issue_that_the_plan_puts_onto_the_board_keeps_its_local_relation_local():
    """Rule 907: whether an issue is one of the board is read from the board that the plan leaves, not from the
    local board alone. A local issue off the board whose twin a colleague made a sub-issue of the parent issue is
    put onto the board by the merge of `projects`, and its twin stays a direct sub-issue: no link under the twin
    of its local parent is planned, which GitHub would refuse, and the local relation is named as left alone."""
    config = parent_config()
    locals_ = [issue(A, G, boards=(BOARD,)), issue(B, H, A)]
    remotes = [pc.remote(G, projects=(PARENT_ISSUE,)), pc.remote(H, projects=(PARENT_ISSUE,))]
    found = pc.world(config, locals_, remotes, [on_the_board(config, A, G), synced(B, H)], parents={G: PARENT_ISSUE, H: PARENT_ISSUE})

    plan = syncplan.plan(found)

    assert shown(plan.steps) == [step("put-in", B, H, "projects", False, True, BOARD)]
    assert (items(plan), plan.local_parents, kin(found)[B].merged, kin(found)[B].blocked) == ([], ({"local": B, "github": H, "parent": A},), None, None)


def test_an_issue_that_was_taken_off_the_board_is_not_linked_under_the_twin_of_its_local_parent():
    """Rule 907: a local issue that was taken off the board has its twin unlinked from the parent issue by the
    merge of `projects`. Its twin is a direct sub-issue at this look still, so no link under the twin of its local
    parent is planned: the issue leaves the pairs of the project sync, and its local relation stays as it is."""
    config = parent_config()
    locals_ = [issue(A, G, boards=(BOARD,)), issue(B, H, A)]
    remotes = [pc.remote(G, projects=(PARENT_ISSUE,)), pc.remote(H, projects=(PARENT_ISSUE,))]
    found = pc.world(config, locals_, remotes, [on_the_board(config, A, G), on_the_board(config, B, H)], parents={G: PARENT_ISSUE, H: PARENT_ISSUE})

    plan = syncplan.plan(found)

    assert shown(plan.steps) == [step("take-out", B, H, "projects", True, False, PARENT_ISSUE)]
    assert (items(plan), plan.local_parents) == ([], ({"local": B, "github": H, "parent": A},))


def test_a_board_issue_of_another_sync_config_of_the_store_keeps_its_local_relation_local():
    """Rule 907: the board comes first for every sync config of the store. A product sync that syncs the children
    pairs the issues of a board too, and the parent issue of that project is taken for it, so it reads as outside.
    A twin that is a sub-issue of the issue which a project of the store is paired with, and the twin of a local
    issue that stands on the board of such a project, is not linked under the twin of its local parent: the local
    relation is named as left alone, and is no failure. A twin under any other issue outside the pairs stops its
    link as a failure."""
    locals_ = [issue(A, G), issue(B, H, A), issue(C, J, A, boards=(BOARD,)), issue(D, K, A)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    pairs = [synced(A, G), synced(B, H), synced(C, J), synced(D, K)]
    found = world(locals_, remotes, pairs, {G: PARENT_ISSUE, H: PARENT_ISSUE, K: OUTSIDE}, projects={syncplan.project_key(BOARD): PARENT_ISSUE})

    plan = syncplan.plan(found)

    assert (of_parent(plan), items(plan)) == ([], [("failure", D, K, "parent")])
    assert plan.local_parents == ({"local": B, "github": H, "parent": A}, {"local": C, "github": J, "parent": A})
    assert of_parent(syncplan.plan(replace(found, projects={}))) == [link(C, J, G)]


@pytest.mark.parametrize("taken", [None, "local"])
def test_a_conflict_of_the_parent_of_a_board_issue_is_none_to_settle(taken):
    """Rule 907: for an issue of the board, two different parents are no conflict to settle, since GitHub's side
    holds: its twin is a direct sub-issue of the parent issue, or a sub-issue of the twin of another board issue
    that a colleague moved it under, and no link is planned for it. So no open item is left, with the local side
    taken or with no choice: the local relation is left alone and named. With GitHub's side taken, the local issue
    is moved, as the two local steps are planned for a board issue as for any pair."""
    config = parent_config()
    locals_ = [issue(A, G, boards=(BOARD,)), issue(B, H, boards=(BOARD,)), issue(C, J, A, boards=(BOARD,))]
    remotes = [pc.remote(G, projects=(PARENT_ISSUE,)), pc.remote(H, projects=(PARENT_ISSUE,)), pc.remote(J)]
    pairs = [on_the_board(config, A, G), on_the_board(config, B, H), on_the_board(config, C, J)]
    choice = {} if taken is None else {(C, "parent"): Taken(taken, None)}
    found = pc.world(config, locals_, remotes, pairs, parents={G: PARENT_ISSUE, H: PARENT_ISSUE, J: H}, taken=choice)

    plan = syncplan.plan(found)
    theirs = syncplan.plan(replace(found, taken={(C, "parent"): Taken("github", None)}))

    assert shown(plan.steps) == [step("take-out", C, J, "projects", True, False, BOARD)]
    assert (items(plan), plan.local_parents) == ([], ({"local": C, "github": J, "parent": A},))
    assert of_parent(theirs) == [remove(C, J, A), add(C, J, B)]


# Rule 905: the documents of a plan and of a report, and what the next sync run does with an open step.


def test_the_document_and_the_lines_of_a_plan_name_each_step_of_a_parent():
    """Rule 905: the document of a plan gives a step of `parent` as every step, with the sync attribute `parent`,
    the parent before and after, and in `where` the parent that the step links under or unlinks from; its lines
    say so in words, and that a sync run would write."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, B), issue(D, K, B)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)]
    pairs = [synced(A, G), synced(B, H), base(C, J, A, G), base(D, K, B, H)]
    plan = syncplan.plan(world(locals_, remotes, pairs, {J: G, K: G}))

    document = syncplan.plan_json(plan, {})
    lines = syncplan.plan_lines(document, {})

    assert [one for one in document["steps"] if one["attribute"] == "parent"] == [
        {"step": "unlink", "local": C, "github": J, "attribute": "parent", "from": G, "to": None, "where": G},
        {"step": "link", "local": C, "github": J, "attribute": "parent", "from": None, "to": H, "where": H},
        {"step": "remove-child", "local": D, "github": K, "attribute": "parent", "from": B, "to": None, "where": B},
        {"step": "add-child", "local": D, "github": K, "attribute": "parent", "from": None, "to": A, "where": A},
    ]
    assert lines[1:5] == [
        f"  unlink from {G}  {C}  {J}",
        f"  link under {H}  {C}  {J}",
        f"  take out of the children of {B}  {D}  {K}",
        f"  add to the children of {A}  {D}  {K}",
    ]
    assert lines[5:] == ["A sync run would create 0 issues on GitHub and 0 issues locally.", "It would change 2 relations on GitHub and 2 relations locally."]
    assert list(document) == ["format", "config", "sets", "steps", "links", "not_issue_files", "open_items", "creates_left"]


def entry(step_id: int, word: str, local: str, github: str, before: object, after: object, result: str = "done", login: str | None = None, answer: str | None = None) -> dict:
    return {"step_id": step_id, "step": word, "local": local, "github": github, "attribute": "parent", "before": before, "after": after, "where": after or before, "login": login, "result": result, "answer": answer}


def test_a_report_lists_a_step_of_a_parent_among_what_was_written_and_names_the_local_parents_left_alone():
    """Rules 903 and 905: the report of a sync run holds a link and an unlink that were sent among what was pushed
    and a local add and remove among what was pulled, each with the sync attribute `parent`. A step that found the
    twin as it was to leave it and sent nothing says so in the answer of its last entry and is in no list. The
    local parents that the sync leaves alone stand in a list of their own, `local_parents`, each with the local
    issue, its twin and that parent, which the plan gives at every sync run; and the file STATUS marks a step of a
    parent as a write of its side, and gives no mark to one that is done and sent nothing, as it is in no list of
    the report (rule 891)."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, A, B)]
    plan = syncplan.plan(world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J)], [synced(A, G), synced(B, H), base(C, J, A, G)], {J: G}))
    entries = [
        entry(1, "unlink", C, J, H, None, login="drake"),
        entry(2, "link", C, J, None, G, login="drake"),
        entry(3, "remove-child", D, K, B, None),
        entry(4, "add-child", D, K, None, A),
        entry(5, "link", B, H, None, G, login="drake", answer="the twin was a sub-issue of acme/work#41 already, so nothing was sent"),
        entry(6, "link", A, G, None, J, result="failed", login="drake", answer="GitHub refused: Sub issue may not create a circular dependency"),
    ]
    entries[5] = entries[5] | {"result": "begun"}
    entries.append(entries[5] | {"result": "failed"})

    report = syncplan.report_json(NAME, 7, 3, entries, plan, "/the/folder")
    lines = syncplan.report_lines(report, {})

    assert report["pushed"] == [{"local": C, "github": J, "attribute": "parent", "from": H, "to": None}, {"local": C, "github": J, "attribute": "parent", "from": None, "to": G}]
    assert report["pulled"] == [{"local": D, "github": K, "attribute": "parent", "from": B, "to": None}, {"local": D, "github": K, "attribute": "parent", "from": None, "to": A}]
    assert report["local_parents"] == [{"local": C, "github": J, "parent": B}]
    assert report["failures"] == [{"local": A, "github": G, "attribute": "parent", "step": "link", "answer": "GitHub refused: Sub issue may not create a circular dependency", "other": {"local": C, "github": J}}]
    assert list(report)[list(report).index("stays_local") :][:4] == ["stays_local", "left", "local_parents", "edits"]
    assert lines[1:6] == [
        f"  pushed             {C}  {J}  parent: {H} to none",
        f"  pushed             {C}  {J}  parent: none to {G}",
        f"  pulled             {D}  {K}  parent: {B} to none",
        f"  pulled             {D}  {K}  parent: none to {A}",
        f"  parent left local  {C}  {J}  {B}",
    ]
    assert syncplan.status_lines([], entries) == [f"> {C} {J} parent", f"< {D} {K} parent"]


def test_the_report_names_the_parent_of_a_step_of_a_parent_that_failed():
    """Rule 921: a failure of a step of the parent of a pair names the parent that the step was to link the twin
    under or to unlink it from, or the local issue whose children it was to change: in `other` of the failure,
    with the local issue and its twin, and in the line of the failure after the sync attribute. The entry of the
    step holds one of the two, and the plan gives the other. The key is not `parent`, which the report holds in
    `local_parents` as the name of a local issue."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J), issue(D, K)]
    plan = syncplan.plan(world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(K)], [synced(A, G), synced(B, H), synced(C, J), synced(D, K)], {J: None, K: None}))
    refused = "GitHub refused: Sub issue may not create a circular dependency"
    begun = [
        entry(1, "link", C, J, None, G, result="begun", login="drake"),
        entry(2, "unlink", D, K, H, None, result="begun", login="drake"),
        entry(3, "add-child", C, J, None, B, result="begun"),
        entry(4, "remove-child", D, K, A, None, result="begun"),
    ]
    answers = {1: refused, 2: "GitHub answered 403: Forbidden", 3: "the local issue is no child of it"}
    entries = [*begun, *(one | {"result": "failed", "answer": answers[one["step_id"]]} for one in begun if one["step_id"] in answers)]

    report = syncplan.report_json(NAME, 7, 3, entries, plan, "/the/folder")
    lines = syncplan.report_lines(report, {})

    assert report["failures"] == [
        {"local": C, "github": J, "attribute": "parent", "step": "link", "answer": refused, "other": {"local": A, "github": G}},
        {"local": D, "github": K, "attribute": "parent", "step": "unlink", "answer": "GitHub answered 403: Forbidden", "other": {"local": B, "github": H}},
        {"local": C, "github": J, "attribute": "parent", "step": "add-child", "answer": "the local issue is no child of it", "other": {"local": B, "github": H}},
        {"local": D, "github": K, "attribute": "parent", "step": "remove-child", "answer": None, "other": {"local": A, "github": G}},
    ]
    assert [sorted(one) for one in report["failures"]] == [["answer", "attribute", "github", "local", "other", "step"]] * 4
    assert lines[1:5] == [
        f"  failed             link  {C}  {J}  parent  {A}  {G}: {refused}",
        f"  failed             unlink  {D}  {K}  parent  {B}  {H}: GitHub answered 403: Forbidden",
        f"  failed             add-child  {C}  {J}  parent  {B}  {H}: the local issue is no child of it",
        f"  failed             remove-child  {D}  {K}  parent  {A}  {G}: the step stayed open",
    ]


def test_an_open_step_of_a_parent_is_merged_again_by_the_next_sync_run():
    """Rule 905: a step of `parent` that an earlier sync run left open is neither made again nor taken as made by
    what its entries say: both sides are read and the parent is merged again, as an open write of a sync attribute
    is."""
    for word in syncplan.KIN:
        begun = [entry(1, word, C, J, None, G, result="begun") | {"at": "2026-11-01T12:00:00+00:00"}]
        assert syncplan.recovery(begun, J, None, pc.NOW, 15) == "remerge"
        assert syncplan.recovery([*begun, begun[0] | {"result": "done"}], J, None, pc.NOW, 15) == "done"
