"""Rules 901 to 908: the plan of the sync of the children of an issue, held with Worlds made by hand, with no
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
    ("the twin is under an issue outside the pairs, and the local issue holds a parent: the link is planned, and the sync run fails it", (A,), OUTSIDE, [link(B, H, G)], Base(A, G), "push"),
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
    assert "A sync run would create 0 issues on GitHub and 0 issues locally." in lines
    assert list(document) == ["format", "config", "sets", "steps", "links", "not_issue_files", "open_items", "creates_left"]


def entry(step_id: int, word: str, local: str, github: str, before: object, after: object, result: str = "done", login: str | None = None, answer: str | None = None) -> dict:
    return {"step_id": step_id, "step": word, "local": local, "github": github, "attribute": "parent", "before": before, "after": after, "where": after or before, "login": login, "result": result, "answer": answer}


def test_a_report_lists_a_step_of_a_parent_among_what_was_written_and_names_the_local_parents_left_alone():
    """Rules 903 and 905: the report of a sync run holds a link and an unlink that were sent among what was pushed
    and a local add and remove among what was pulled, each with the sync attribute `parent`. A step that found the
    twin as it was to leave it and sent nothing says so in the answer of its last entry and is in no list. The
    local parents that the sync leaves alone stand in a list of their own, `local_parents`, each with the local
    issue, its twin and that parent, which the plan gives at every sync run; and the file STATUS marks a step of a
    parent as a write of its side."""
    locals_ = [issue(A, G), issue(B, H), issue(C, J, A, B)]
    plan = syncplan.plan(world(locals_, [pc.remote(G), pc.remote(H), pc.remote(J)], [synced(A, G), synced(B, H), base(C, J, A, G)], {J: G}))
    entries = [
        entry(1, "unlink", C, J, H, None, login="drake"),
        entry(2, "link", C, J, None, G, login="drake"),
        entry(3, "remove-child", D, K, B, None),
        entry(4, "add-child", D, K, None, A),
        entry(5, "link", B, H, None, G, login="drake", answer="the twin was a sub-issue of acme/work#41 already, so nothing was sent"),
        entry(6, "link", A, G, None, J, result="failed", login="drake", answer="GitHub answered 422: Sub issue may not create a circular dependency"),
    ]
    entries[5] = entries[5] | {"result": "begun"}
    entries.append(entries[5] | {"result": "failed"})

    report = syncplan.report_json(NAME, 7, 3, entries, plan, "/the/folder")
    lines = syncplan.report_lines(report, {})

    assert report["pushed"] == [{"local": C, "github": J, "attribute": "parent", "from": H, "to": None}, {"local": C, "github": J, "attribute": "parent", "from": None, "to": G}]
    assert report["pulled"] == [{"local": D, "github": K, "attribute": "parent", "from": B, "to": None}, {"local": D, "github": K, "attribute": "parent", "from": None, "to": A}]
    assert report["local_parents"] == [{"local": C, "github": J, "parent": B}]
    assert report["failures"] == [{"local": A, "github": G, "attribute": "parent", "step": "link", "answer": "GitHub answered 422: Sub issue may not create a circular dependency"}]
    assert list(report)[list(report).index("stays_local") :][:4] == ["stays_local", "left", "local_parents", "edits"]
    assert lines[1:6] == [
        f"  pushed             {C}  {J}  parent: {H} to none",
        f"  pushed             {C}  {J}  parent: none to {G}",
        f"  pulled             {D}  {K}  parent: {B} to none",
        f"  pulled             {D}  {K}  parent: none to {A}",
        f"  parent left local  {C}  {J}  {B}",
    ]
    done = [one for one in entries if one["result"] == "done" and one["answer"] is None]
    assert syncplan.status_lines([], done) == [f"> {C} {J} parent", f"< {D} {K} parent"]


def test_an_open_step_of_a_parent_is_merged_again_by_the_next_sync_run():
    """Rule 905: a step of `parent` that an earlier sync run left open is neither made again nor taken as made by
    what its entries say: both sides are read and the parent is merged again, as an open write of a sync attribute
    is."""
    for word in syncplan.KIN:
        begun = [entry(1, word, C, J, None, G, result="begun") | {"at": "2026-11-01T12:00:00+00:00"}]
        assert syncplan.recovery(begun, J, None, pc.NOW, 15) == "remerge"
        assert syncplan.recovery([*begun, begun[0] | {"result": "done"}], J, None, pc.NOW, 15) == "done"
