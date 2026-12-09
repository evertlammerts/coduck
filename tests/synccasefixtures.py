"""What the cases of two instances that meet share, rules 376, 377, 354, 356, 382 and 422, beside tests/syncfixtures.py:
the entries an instance made since a moment, by their action ids, which a rewrite of its log does not lose; the
action ids each ref of the remote carries; the general promise of the sync, that every write landed once or is held
with its reason and that both instances read alike once they exchanged everything; and the stopper of
tests/logfixtures.py put in front of an instance's own git, so that its server can be held at a ref move while it
still reaches the remote only through the git that can cut it off."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

import logfixtures as lf
import syncfixtures as sync
from syncfixtures import Instance, Pace


def known(instance: Instance) -> set[str]:
    """The action ids of every entry the instance's log holds now."""
    return {entry["id"] for entry in instance.entries()}


def made_since(instance: Instance, before: set[str]) -> list[dict]:
    """The entries the instance's log holds that were not among the ids given, in the log's order."""
    return [entry for entry in instance.entries() if entry["id"] not in before]


def carried_at(remote: Path) -> dict[str, list[str]]:
    """Each ref of the families the fetch takes that the remote holds, with the action ids its chain carries, oldest
    first, a commit that carries none left out."""
    return {ref: [action for _, action in lf.carried(remote, sha) if action is not None] for ref, sha in sync.remote_refs(remote).items()}


def held_of(instance: Instance) -> dict[str, tuple[str, list[str]]]:
    """The entries held back on the instance, each by its action id with its kind and the words of its reasons."""
    return {item["id"]: (item["kind"], item["reasons"]) for item in instance.held()}


def promised(first: Instance, second: Instance, remote: Path, made: Sequence[dict], held: Mapping[str, list[str]], reviews: Sequence[str] = (), comments: Sequence[tuple[str, str]] = ()) -> None:
    """The promise of the sync, checked once both instances are at rest: of the entries the second made, those held
    gives are held there with exactly those words and reach no ref of the remote, and every other part of each is on
    the remote's ref it names exactly once; no ref of the remote carries an action id twice; neither instance holds
    anything else back or waits on the remote; and the two read main and each review and comments ref given alike."""
    sync.both_at_rest(first, second, remote)
    at = carried_at(remote)
    assert {ref: ids for ref, ids in at.items() if len(ids) != len(set(ids))} == {}
    assert {eid: reasons for eid, (_, reasons) in held_of(second).items()} == dict(held)
    assert held_of(first) == {}
    for entry in made:
        refs = [part["ref"] for part in entry["parts"]]
        if entry["id"] in held:
            assert [ref for ref, ids in at.items() if entry["id"] in ids] == [], entry
        else:
            assert [at.get(ref, []).count(entry["id"]) for ref in refs] == [1] * len(refs), entry
    assert [instance.view()["waiting"] for instance in (first, second)] == [0, 0]
    sync.reads_alike(first, second, reviews, comments)


def stopper_of(instance: Instance, folder: Path) -> lf.Stopper:
    """A stopper of tests/logfixtures.py whose git is the instance's own, the git that notes its calls and can cut it
    off from the remote, so that a server started with stopped_server goes through both."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("PATH", instance.net.path)
        return lf.Stopper(folder, instance.log)


def stopped_server(instance: Instance, stopper: lf.Stopper, pace: Pace) -> None:
    """Starts the instance's server with the stopper first on its path and the limits given."""
    instance.server = instance.starter(instance.env | stopper.env, argv=pace.argv())
