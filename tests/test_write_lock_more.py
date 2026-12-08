"""Rules 381, 382 and 384, in one process: the write lock keeps the refs an operation listed only while no CoDuck
process wrote since, a write refused while it applies leaves nothing in the log, a replay that meets a family of
refs no module registered stops before it writes anything, and a ref moved makes its folder durable."""

from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest

from coduck import actions, common, git, state

# A ref of the state repository of a family of the tests' own, which no check of reviews or comments reads.
REF = "refs/heads/kept-in-the-log"
FAMILY = "kept"


def made(git_dir: Path, entry: dict, part: dict, parent: str | None) -> str:
    """A commit of the part on its parent, of an empty tree, named by the entry, the same from the same entry."""
    tree = git.write_tree(git_dir, {})
    message = common.commit_message(f"{entry['kind']} by {entry['by']['name']}", {}, [("Action", entry["id"])])
    when = f"{common.seconds(entry['at'])} +0000"
    return git.commit_tree(git_dir, tree, [] if parent is None else [parent], message, entry["by"]["name"], dates=(when, when))


def entry(kind: str = "note") -> dict:
    return {"id": common.action_id(), "at": common.now(), "by": {"name": "agent", "role": common.AGENT, "through": None}, "coduck": None, "kind": kind, "parts": [{"ref": REF, "inputs": {}, "over": {}, "made": {}}]}


def written(refuse: bool = False) -> dict:
    """One write of the review ref as a writer makes it: judged, appended, applied, marked, under the lock."""
    with git.operation(), actions.locked():
        made_now = entry()
        actions.append(made_now)
        tip = git.ref_commit(state.path(), REF)
        commit = made(state.path(), made_now, made_now["parts"][0], tip)
        if refuse:
            raise common.Refused("the review changed while the write was made")
        git.update_ref(state.path(), REF, commit, tip)
        actions.applied()
    return made_now


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Path:
    family = actions.family
    monkeypatch.setattr(actions, "family", lambda ref: FAMILY if ref == REF else family(ref))
    monkeypatch.setitem(actions.APPLY, FAMILY, made)
    return state.make()


def test_a_write_of_another_process_between_the_listing_and_the_lock_is_seen(store):
    """Rule 382: the refs an operation listed before another writer moved one are read anew once it takes the lock."""
    first = written()
    listed = threading.Event()
    lock_now = threading.Event()
    seen: list[str | None] = []

    def reader() -> None:
        with git.operation():
            git.refs(store, "refs/heads/")
            listed.set()
            lock_now.wait(30)
            with actions.locked():
                seen.append(git.refs(store, "refs/heads/").get(REF))

    thread = threading.Thread(target=reader)
    thread.start()
    listed.wait(30)
    second = written()
    lock_now.set()
    thread.join(30)

    tip = git.ref_commit(store, REF)
    assert tip is not None and seen == [tip]
    assert [common.trailers(message).get("Action") for message in git.messages(store, tip)][:2] == [second["id"], first["id"]]


def test_with_nothing_written_since_the_listing_the_lock_lists_no_refs_again(store, monkeypatch):
    """Rule 382: taking the lock costs no for-each-ref where no CoDuck process wrote since the operation listed."""
    written()
    lists: list[tuple[str, ...]] = []
    real = git.listing
    monkeypatch.setattr(git, "listing", lambda git_dir, prefixes: lists.append(tuple(prefixes)) or real(git_dir, prefixes))

    with git.operation():
        git.refs(store, "refs/heads/")
        with actions.locked():
            git.refs(store, "refs/heads/")
        with actions.locked():
            git.refs(store, "refs/heads/")

    assert lists == [git.KNOWN]


def test_a_write_refused_while_it_applies_leaves_nothing_in_the_log(store):
    """Rule 384, items 4 and 5: an entry whose write is refused before any of its refs moved is cut back out of the
    log, so that no later holder applies it."""
    git.set_config(store, "remote.origin.url", str(store.parent / "nowhere.git"))
    written()
    before = actions.path().read_bytes()

    with pytest.raises(common.Refused, match="changed while the write was made"):
        written(refuse=True)
    actions.recover()

    assert actions.path().read_bytes() == before
    assert actions.read().unfinished() == []


def test_a_replay_that_meets_a_family_with_no_applier_stops_before_it_writes(store, monkeypatch):
    """A part of a family no module registered is a fault of the program: the replay stops with words that name the
    family, writes no record, moves no ref and holds nothing back."""
    git.set_config(store, "remote.origin.url", str(store.parent / "nowhere.git"))
    pending = written()
    tip = git.ref_commit(store, REF)
    assert tip is not None
    git.update_ref(store, actions.incoming_of(REF), made(store, entry("reply"), {}, None), None)
    before = actions.path().read_bytes()
    refs = git.listing(store, ["refs/"])
    monkeypatch.delitem(actions.APPLY, FAMILY)

    with pytest.raises(actions.NoApplier, match=f"family {FAMILY}"):
        actions.replay([REF])

    assert (actions.path().read_bytes(), git.listing(store, ["refs/"])) == (before, refs)
    assert [found["id"] for found in actions.pending(REF)] == [pending["id"]]
    assert actions.held() == []


def test_a_ref_moved_makes_the_folder_of_its_loose_file_durable(store, monkeypatch):
    """Rule 381: once git moved a loose ref, its folder is synced, so that the rename that put its file in place
    survives a loss of power."""
    synced: list[str] = []
    opened: dict[int, str] = {}
    real_open, real_fsync = os.open, os.fsync

    def opening(path, flags, *rest):
        handle = real_open(path, flags, *rest)
        opened[handle] = os.fspath(path)
        return handle

    def syncing(handle):
        synced.append(opened.get(handle, ""))
        return real_fsync(handle)

    monkeypatch.setattr(os, "open", opening)
    monkeypatch.setattr(os, "fsync", syncing)

    written()

    assert str(store / "refs" / "heads") in synced


def test_a_write_made_again_after_a_move_by_hand_leaves_one_entry(store):
    """Rule 384: a write whose compare and swap met a move by hand withdraws its entry and appends a new one under
    the same hold, so one write is one entry; withdrawn where its ref moved to it already, it is refused."""
    git.set_config(store, "remote.origin.url", str(store.parent / "nowhere.git"))
    with git.operation(), actions.locked():
        first = entry()
        actions.append(first)
        actions.withdrawn()
        second = entry()
        actions.append(second)
        tip = git.ref_commit(store, REF)
        git.update_ref(store, REF, made(store, second, second["parts"][0], tip), tip)
        with pytest.raises(common.Refused, match=f"entry {second['id']} .* moved a ref already"):
            actions.withdrawn()
        actions.applied()

    assert [found["id"] for found in actions.pending(REF)] == [second["id"]]
    assert [record.payload["entry"]["id"] for record in actions.read().records if record.payload["kind"] == "entry"] == [second["id"]]


def test_a_stop_between_a_withdrawal_and_the_next_append_leaves_nothing(store):
    """Rule 384: a holder that withdrew its entry and ended before it appended the next leaves nothing applied and
    nothing pending, as a kill there would."""
    git.set_config(store, "remote.origin.url", str(store.parent / "nowhere.git"))
    written()
    before = actions.path().read_bytes()
    refs = git.listing(store, ["refs/"])
    with git.operation(), actions.locked():
        actions.append(entry())
        actions.withdrawn()

    actions.recover()

    assert (actions.path().read_bytes(), git.listing(store, ["refs/"])) == (before, refs)
    assert len(actions.pending(REF)) == 1


def test_a_log_of_another_state_repository_is_written_anew_only_while_it_holds_nothing_to_apply(store, tmp_path):
    """Rule 384, item 7: a log whose header names another state repository is written anew with this one's header
    by the first write where it holds no live entry and no step without its mark; one that holds a pending entry
    stops every write with words that name the file, and stays as it was."""
    written()
    moved = tmp_path / "former.git"
    os.replace(store, moved)
    state.make()
    root = git.root_commit(store, git.ref_commit(store, state.MAIN) or "")

    anew = written()

    assert actions.read().header() == {"format": 1, "kind": "header", "state": root, "copies": {}}
    assert [found["kind"] for found in (record.payload for record in actions.read().records)] == ["header", "entry", "applied"]
    assert actions.read().records[1].payload["entry"]["id"] == anew["id"]

    git.set_config(store, "remote.origin.url", str(store.parent / "nowhere.git"))
    written()
    os.replace(store, tmp_path / "second.git")
    state.make()
    kept = actions.path().read_bytes()
    with pytest.raises(actions.Broken, match=f"the log of actions of {actions.path()} belongs to another state repository"):
        written()
    assert actions.path().read_bytes() == kept


def test_a_process_reads_only_what_was_appended_since_it_last_read_the_log(store, monkeypatch):
    """Rule 384, item 12: a process that lives reads, at each hold, only the bytes appended since it last read the log,
    where the file is the one it read and only grew; another writer's append is seen."""
    git.set_config(store, "remote.origin.url", str(store.parent / "nowhere.git"))
    written()
    read: list[int] = []
    real = actions.parsed
    monkeypatch.setattr(actions, "parsed", lambda data, before=None: read.append(len(data)) or real(data, before))
    actions.read()
    size = actions.path().stat().st_size

    after = written()
    with actions.locked():
        pass

    grown = actions.path().stat().st_size
    assert (sum(read[1:]), read[-1]) == (grown - size, grown - size)
    assert [found["id"] for found in actions.pending(REF)][-1] == after["id"]


def test_a_log_cut_back_and_written_on_or_written_anew_is_read_whole(store):
    """Rule 384, item 12: where the record a process read last is no longer where it read it, as after a cut back and
    another append at its place, or the file was written anew, the process reads the log whole again."""
    git.set_config(store, "remote.origin.url", str(store.parent / "nowhere.git"))
    written()
    with pytest.raises(common.Refused), git.operation(), actions.locked():
        refused = entry()
        actions.append(refused)
        actions.pending(REF)
        raise common.Refused("the write is refused after a reader saw its entry")
    second = written()

    assert [found["id"] for found in actions.pending(REF)][-1] == second["id"]
    assert refused["id"] not in [found["id"] for found in actions.pending(REF)]
    whole = actions.path().read_bytes()
    actions.path().write_bytes(b"")
    os.replace(actions.path(), actions.path().with_name("former.log"))
    actions.path().write_bytes(whole)
    assert [found["id"] for found in actions.pending(REF)][-1] == second["id"]
