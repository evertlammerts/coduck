"""Rules 365, 366, 368 and 372: the machines of the model, as functions of values with no git, no file and no clock.
`model.relation` says how a local commit stands to the remote's, one of four values that carry the owner's number and
letter; `model.sync_step` says what the sync does next for one ref, by the state relation of its local and incoming
tips, whether parts are pending on it, whether it holds a commit no entry made and how its last push ended;
`model.review_state` reads the state of a review from its own record, history and conversation and what its commits
hold, with the head the record holds in the place of a clone's. The cases are the
tables of `tests/machinecases.py`; none of these tests needs a repository."""

import ast
import builtins
import copy
import importlib
import importlib.util
import inspect
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType

import pytest

import machinecases as mc

# The names the model gives the answers of the sync and the ends of a push, by the words of the tables.
STEP_NAMES = {mc.LOOK: "LOOK", mc.TAKE_IN: "TAKE_IN", mc.PUSH: "PUSH", mc.PUSH_AFTER_FETCH: "PUSH_AFTER_FETCH", mc.FETCH: "FETCH", mc.SAY: "SAY", mc.REPLAY: "REPLAY", mc.PROBLEM: "PROBLEM"}
OUTCOME_NAMES = {mc.ACCEPTED: "ACCEPTED", mc.UNREACHABLE: "UNREACHABLE", mc.MOVED: "MOVED", mc.DECLINED: "DECLINED"}
STATE_NAMES = {mc.NEEDS_INPUT: "NEEDS_INPUT", mc.APPROVED: "APPROVED", mc.READY: "READY", mc.DONE: "DONE"}
MACHINE_STATE_NAMES = STATE_NAMES | {mc.AWAY: "AWAY", mc.AWAY_READY: "AWAY_READY"}
TRIGGER_NAMES = {mc.APPROVAL: "APPROVAL", mc.VOID: "VOID", mc.KEPT: "KEPT", mc.CHANGED: "CHANGED", mc.MARK: "MARK", mc.SIGNAL: "SIGNAL", mc.FINISH: "FINISH"}


@pytest.fixture
def model() -> ModuleType:
    return importlib.import_module("coduck.model")


def ancestry(parents: Mapping[str, str | None]) -> Callable[[str, str], bool]:
    """is_ancestor as the caller answers it from git, here from a table of parents: whether a is b or one of its
    ancestors. Like git, it cannot answer for a commit it does not hold."""

    def is_ancestor(a: str, b: str) -> bool:
        if a not in parents or b not in parents:
            raise ValueError(f"no such commit: {a if a not in parents else b}")
        sha: str | None = b
        while sha is not None:
            if sha == a:
                return True
            sha = parents[sha]
        return False

    return is_ancestor


def outcome(model: ModuleType, word: str | None):
    return None if word is None else getattr(model, OUTCOME_NAMES[word])


def inputs(model: ModuleType, step: tuple[dict, list[dict], list[dict], dict]) -> tuple:
    """The arguments of review_state for a review as the table holds it after one of its commits."""
    record, history, conversation, held = copy.deepcopy(step)
    return record, [model.Commit(**commit) for commit in history], conversation, held


def test_the_relation_of_two_commits_in_each_of_its_four_cases(model):
    relations = {name: getattr(model, name) for name, _, _ in mc.RELATIONS}

    found = {name: model.relation(local, remote, ancestry(mc.PARENTS)) for name, local, remote, _ in mc.RELATION_CASES}

    assert found == {name: relations[expected] for name, _, _, expected in mc.RELATION_CASES}
    assert {name: (value.number, value.letter) for name, value in relations.items()} == {name: (number, letter) for name, number, letter in mc.RELATIONS}


def test_the_sync_step_of_every_state_pending_unlogged_and_outcome(model):
    """The table of rule 368, which answers every combination of its inputs, and its transitions: each event moves the
    tips of a ref that starts in one state, the relation of the tips it leaves is the state the transition names, and
    the sync then answers the step the transition names, on what the caller then holds."""
    relations = {name: getattr(model, name) for name, _, _ in mc.RELATIONS}
    steps = {word: getattr(model, name) for word, name in STEP_NAMES.items()}
    every = {(state, pending, unlogged, end) for state, _, _ in mc.RELATIONS for pending in mc.BOTH for unlogged in mc.BOTH for end in mc.ANY}

    found = {(state, pending, unlogged, end): model.sync_step(relations[state], pending, unlogged, outcome(model, end)) for state, pending, unlogged, end, _ in mc.SYNC}

    assert set(found) == every and len(mc.SYNC) == len(every)
    assert found == {(state, pending, unlogged, end): steps[step] for state, pending, unlogged, end, step in mc.SYNC}

    walked, expected = {}, {}
    for event, before, after, (pending, unlogged, end), step in mc.TRANSITIONS:
        parents = dict(mc.START_PARENTS)
        tips = dict(zip(("local", "incoming"), mc.STARTS[before], strict=True))
        started = model.relation(tips["local"], tips["incoming"], ancestry(parents))
        move = mc.MOVES[event]
        if move is not None:
            moving, onto, how = move
            target = tips[onto]
            if how != "it":
                child = f"n{len(parents)}"
                parents[child] = target if how == "child" else parents[target]
                target = child
            tips[moving] = target
        now = model.relation(tips["local"], tips["incoming"], ancestry(parents))
        walked[event, before] = (started, now, model.sync_step(now, pending, unlogged, outcome(model, end)))
        expected[event, before] = (relations[before], relations[after], steps[step])

    assert walked == expected


@pytest.mark.parametrize(("review", "states"), [pytest.param(review, states, id=name) for name, review, states in mc.REVIEW_MACHINE])
def test_the_review_machine_reads_each_state_from_the_history_alone(model, review, states):
    """Rule 372: after each commit of the review that this version reads, one of format 9, the state its record,
    history and conversation and what its commits hold give, each value left as it was given."""
    given = [inputs(model, step) for step, state in zip(review.steps, states, strict=True) if state != mc.U]
    kept = copy.deepcopy(given)

    found = [model.review_state(*values) for values in given]

    assert found == [getattr(model, STATE_NAMES[state]) for state in states if state != mc.U]
    assert given == kept


def imported(folder: Path, tree: ast.Module, name: str, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The module the tree is the source of, imported from a file of its own in the folder, and known by its name
    while the test runs, as its dataclasses need."""
    path = folder / f"{name}.py"
    path.write_text(ast.unparse(tree))
    spec = importlib.util.spec_from_file_location(f"coduck.{name}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def test_the_review_machine_names_every_pair_of_a_state_and_a_trigger_once(model, tmp_path, monkeypatch):
    """Rule 372: the table of transitions names every pair of a state of the machine and a trigger, none twice, each
    leading to a state of the machine, and every state reads as one of the four states of a review; each trigger has
    a case of its own in the table of triggers; and a table that lacks a pair stops the import of the model."""
    states, triggers = model.REVIEW_STATES, model.TRIGGERS
    pairs = [(state, trigger) for state, row in model.TRANSITIONS.items() for trigger in row]
    tree = ast.parse(Path(model.__file__).read_text())
    (table,) = [node.value for node in tree.body if isinstance(node, ast.Assign | ast.AnnAssign) and "TRANSITIONS" in {ast.unparse(t) for t in (node.targets if isinstance(node, ast.Assign) else [node.target])}]
    assert table is not None
    rows = [d for d in ast.walk(table) if isinstance(d, ast.Dict)]

    assert len(set(states)) == len(states) and len(set(triggers)) == len(triggers)
    assert sorted(pairs) == sorted((state, trigger) for state in states for trigger in triggers)
    assert [ast.unparse(d) for d in rows if len({ast.unparse(k) for k in d.keys if k is not None}) != len(d.keys)] == []
    assert {model.TRANSITIONS[state][trigger] for state, trigger in pairs} <= set(states)
    assert {model.READS.get(state, state) for state in states} == {getattr(model, name) for name in STATE_NAMES.values()}
    assert {getattr(model, TRIGGER_NAMES[trigger]) for _, trigger, *_ in mc.TRIGGER_CASES} == set(triggers)

    imported(tmp_path, tree, "model_as_it_is", monkeypatch)
    lacking = next(d for d in rows if d.keys and not any(isinstance(v, ast.Dict) for v in d.values))
    del lacking.keys[0], lacking.values[0]
    with pytest.raises(KeyError):
        imported(tmp_path, tree, "model_lacking_a_pair", monkeypatch)


def walked(model: ModuleType, review: mc.Review) -> list[tuple[int, str, str, str]]:
    """The walk of the review's history through the machine: for each trigger, the place of the commit it is read
    from, the trigger, and the state before and after it."""
    record, history, conversation, held = inputs(model, review.steps[-1])
    read = model.reading(record, history, conversation)
    state, seen, found = model.NEEDS_INPUT, None, []
    for at in range(len(history)):
        read_here, seen = model.triggers(at, record, history, held, read, seen)
        for trigger in read_here:
            found.append((at, trigger, state, model.MACHINE[state, trigger]))
            state = model.MACHINE[state, trigger]
    return found


@pytest.mark.parametrize(("trigger", "review", "at", "before", "after"), [pytest.param(*case, id=name) for name, *case in mc.TRIGGER_CASES])
def test_each_trigger_takes_the_review_machine_from_one_state_to_the_next(model, trigger, review, at, before, after):
    """Rule 372, one transition at a time: the commit at its place gives the trigger while the machine is in the state
    before, which leads to the state after, and the walk ends in the state review_state reads."""
    found = walked(model, review)
    state = {name: getattr(model, value) for name, value in MACHINE_STATE_NAMES.items()}

    assert (at, getattr(model, TRIGGER_NAMES[trigger]), state[before], state[after]) in found
    assert model.READS.get(found[-1][3], found[-1][3]) == model.review_state(*inputs(model, review.steps[-1]))


def test_every_pair_a_review_can_reach_has_a_case_of_its_own(model):
    """Rule 372: every pair of a state of the machine and a trigger is either the state before and the trigger of a
    case of the table of triggers, which pins where it leads, or named as one no review reaches, and no walk of a
    review of the tables meets a pair named so."""
    state = {name: getattr(model, value) for name, value in MACHINE_STATE_NAMES.items()}
    trigger = {name: getattr(model, value) for name, value in TRIGGER_NAMES.items()}
    cased = {(state[before], trigger[word]) for _, word, _, _, before, _ in mc.TRIGGER_CASES}
    unreachable = {(state[before], trigger[word]) for before, word in mc.NEVER_REACHED}
    reviews = [review for _, review, _ in mc.REVIEW_MACHINE] + [review for _, _, review, *_ in mc.TRIGGER_CASES]
    met = {(before, met_trigger) for review in reviews for _, met_trigger, before, _ in walked(model, review)}

    assert cased & unreachable == set()
    assert cased | unreachable == set(model.MACHINE)
    assert met & unreachable == set()


def refused(*args: object, **named: object) -> None:
    raise AssertionError("the model ran a process, opened a file or read the clock")


def test_two_instances_with_the_same_commits_read_the_same_state(model, monkeypatch):
    """Rule 372: two instances that hold the same commits of a review read the same state. Nothing of a machine goes
    in, no head of a clone among it; the second instance reads the same commits again, what they hold in another
    order, with git, files and the clock out of its reach, and reads what the first one reads."""
    assert list(inspect.signature(model.review_state).parameters) == ["record", "history", "conversation", "held"]

    first = {name: model.review_state(*inputs(model, review.steps[-1])) for name, review, _ in mc.REVIEW_MACHINE}
    again = {}
    for name, review, _ in mc.REVIEW_MACHINE:
        record, history, conversation, held = inputs(model, review.steps[-1])
        again[name] = (dict(reversed(record.items())), history, conversation, dict(reversed(held.items())))
    with monkeypatch.context() as away:
        for where, attribute in ((subprocess, "Popen"), (builtins, "open"), (time, "time"), (time, "time_ns")):
            away.setattr(where, attribute, refused)
        second = {name: model.review_state(*values) for name, values in again.items()}

    assert second == first == {name: getattr(model, STATE_NAMES[states[-1]]) for name, _, states in mc.REVIEW_MACHINE}
