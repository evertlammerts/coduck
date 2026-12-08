"""Rule 384 and its rulings (a) to (f), in one process, each with the fault that a disk or a stop can bring: an
acceptance is one record, so a stop inside it accepts nothing; a mark that cannot be appended refuses nothing; a
failure once a step's records may be in the file cuts them back out, and a cut that fails too stops the process from
writing; the log is rewritten between steps alone, and past its limit only where that shrinks it; a copy moves only
forward, and an acceptance reads the whole chain to its commit; a ref is durable before its mark; a held entry keeps
what its refusal carried; and an entry takes the time git gives its commit."""

from __future__ import annotations

import errno
import os
from pathlib import Path

import pytest

from coduck import actions, cli, common, git, state
from test_write_lock_more import FAMILY, REF, entry, made, written

# A second ref of the tests' family, for a step that moves two refs.
OTHER = "refs/heads/kept-beside-it"
NESTED = "refs/heads/kept/in/new/folders"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Path:
    family = actions.family
    monkeypatch.setattr(actions, "family", lambda ref: FAMILY if ref in (REF, OTHER, NESTED) else family(ref))
    monkeypatch.setitem(actions.APPLY, FAMILY, made)
    monkeypatch.setattr(actions, "POISONED", [])
    where = state.make()
    git.set_config(where, "remote.origin.url", str(where.parent / "nowhere.git"))
    return where


def ids_on(store: Path, ref: str = REF) -> list[str | None]:
    """The action ids of the ref's commits, oldest first."""
    tip = git.ref_commit(store, ref)
    return [] if tip is None else [common.trailers(message).get("Action") for message in reversed(git.messages(store, tip))]


def pending_ids(ref: str = REF) -> list[str]:
    return [found["id"] for found in actions.pending(ref)]


def failing_on(monkeypatch: pytest.MonkeyPatch, name: str, when, error: int = errno.EIO) -> None:
    """Makes os.NAME raise an OSError of the errno given once when says so of its arguments."""
    real = getattr(os, name)
    armed = [True]

    def failing(*args):
        if armed[0] and when(*args):
            armed[0] = False
            raise OSError(error, os.strerror(error))
        return real(*args)

    monkeypatch.setattr(os, name, failing)


def is_log(handle: int) -> bool:
    return os.path.realpath(f"/proc/self/fd/{handle}") == os.path.realpath(actions.path())


def test_an_acceptance_of_several_entries_is_one_record(store):
    """Rule 384 (a): the acceptance of a push that holds two entries writes one record, then its mark."""
    first, second = written(), written()
    tip = git.ref_commit(store, REF)
    assert tip is not None

    actions.accepted({REF: tip})

    records = [found.payload for found in actions.read().records]
    assert records[-2:] == [{"format": 1, "kind": "accepted", "parts": [{"id": first["id"], "ref": REF, "commit": tip}, {"id": second["id"], "ref": REF, "commit": tip}]}, {"format": 1, "kind": "applied", "alone": False}]
    assert pending_ids() == []


def test_a_stop_inside_an_acceptance_accepts_nothing_and_applies_nothing_twice(store):
    """Rule 384 (a): a loss of power inside the append of an acceptance leaves a torn tail, which recovery cuts, so
    that no copy moves past an entry still pending and no entry is applied twice after."""
    first, second = written(), written()
    tip = git.ref_commit(store, REF)
    assert tip is not None
    log = actions.path().read_bytes()
    whole = actions.frame({"kind": "accepted", "parts": [{"id": first["id"], "ref": REF, "commit": tip}, {"id": second["id"], "ref": REF, "commit": tip}]})
    actions.path().write_bytes(log + whole[: len(whole) // 2])

    actions.recover()
    third = written()

    assert actions.path().read_bytes().startswith(log)
    assert git.ref_commit(store, actions.copy_of(REF)) is None
    assert pending_ids() == [first["id"], second["id"], third["id"]]
    assert ids_on(store) == [first["id"], second["id"], third["id"]]


def test_a_mark_that_cannot_be_appended_refuses_nothing(store, monkeypatch):
    """Rule 384 (b): a write whose ref moved and whose mark meets a full disk is answered; the next holder's recovery
    writes the mark, and the write is in the ref once."""
    written()
    real = os.write
    armed = [True]

    def full(handle, data):
        if armed[0] and b'"kind":"applied"' in bytes(data):
            armed[0] = False
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(handle, data)

    monkeypatch.setattr(os, "write", full)
    made_now = written()
    monkeypatch.setattr(os, "write", real)
    actions.recover()

    assert ids_on(store).count(made_now["id"]) == 1
    assert pending_ids().count(made_now["id"]) == 1
    assert actions.read().records[-1].payload["kind"] == "applied"


def test_a_folder_fsync_that_fails_after_the_rename_withdraws_the_entry(store, monkeypatch):
    """Rule 384 (c): with no remote every write starts the log anew; where the folder's fsync fails after the
    rename, the entry is cut back out of the new log, so the refusal holds and no recovery applies it."""
    git.unset_config(store, "remote.origin.url")
    written()
    before = git.ref_commit(store, REF)
    real = actions.synced
    monkeypatch.setattr(actions, "synced", lambda where: (_ for _ in ()).throw(OSError(errno.EIO, "Input/output error")))
    attempt = entry()

    with pytest.raises(common.Refused, match="Input/output error; nothing was written"), git.operation(), actions.locked():
        actions.append(attempt)
    monkeypatch.setattr(actions, "synced", real)
    actions.recover()

    assert attempt["id"] not in [found.payload.get("entry", {}).get("id") for found in actions.read().records]
    assert git.ref_commit(store, REF) == before


def test_a_rename_of_the_log_that_fails_leaves_the_log_as_it_was(store, monkeypatch):
    """Rule 384 (c): a rewrite whose rename fails leaves the old log, and a stale new file the next rewrite writes over."""
    git.unset_config(store, "remote.origin.url")
    written()
    before = actions.path().read_bytes()
    failing_on(monkeypatch, "replace", lambda source, target: str(target) == str(actions.path()))

    with pytest.raises(common.Refused, match="nothing was written"), git.operation(), actions.locked():
        actions.append(entry())
    after = written()

    assert actions.path().read_bytes() != before
    assert [found.payload["entry"]["id"] for found in actions.read().records if found.payload["kind"] == "entry"] == [after["id"]]


def test_an_fsync_of_the_log_that_fails_cuts_the_append_back(store, monkeypatch):
    """Rule 384, items 5 and 6: an append whose fsync fails is cut back byte for byte and refused."""
    written()
    before = actions.path().read_bytes()
    failing_on(monkeypatch, "fsync", is_log)
    attempt = entry()

    with pytest.raises(common.Refused, match="nothing was written"), git.operation(), actions.locked():
        actions.append(attempt)
    actions.recover()

    assert actions.path().read_bytes() == before
    assert attempt["id"] not in ids_on(store)


def test_an_append_that_fails_partway_is_cut_back_and_the_next_write_lands(store, monkeypatch):
    """Rule 384, item 5: a full disk inside an append leaves the log at a record's boundary."""
    written()
    before = actions.path().read_bytes()
    real = os.write
    armed = [True]

    def partial(handle, data):
        if armed[0] and b'"kind":"entry"' in bytes(data):
            armed[0] = False
            real(handle, bytes(data)[: len(data) // 2])
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(handle, data)

    monkeypatch.setattr(os, "write", partial)
    with pytest.raises(common.Refused, match="No space left on device"), git.operation(), actions.locked():
        actions.append(entry())
    monkeypatch.setattr(os, "write", real)
    after = written()

    assert actions.path().read_bytes().startswith(before)
    assert pending_ids()[-1] == after["id"]


def test_a_cut_back_that_fails_too_stops_the_process_from_writing(store, monkeypatch):
    """Rule 384 (c): an append whose fsync fails and whose cut back fails too may stand whole in the log, so the
    process says so and writes nothing more to it, while another process recovers it as an entry made."""
    written()
    failing_on(monkeypatch, "fsync", is_log)
    failing_on(monkeypatch, "ftruncate", lambda handle, size: is_log(handle))
    attempt = entry()

    with pytest.raises(actions.Broken, match="may hold a write that was refused, since it could not be cut back out"), git.operation(), actions.locked():
        actions.append(attempt)
    with pytest.raises(actions.Broken, match="this process writes nothing more to it"):
        written()

    assert attempt["id"] in [found["id"] for found in actions.pending(REF)]
    assert attempt["id"] not in ids_on(store)


def test_the_log_is_rewritten_between_steps_and_past_its_limit_only_where_that_shrinks_it(store, monkeypatch):
    """Rule 384 (d): past the limit, a log of live entries is not written anew at every append, one of more dead
    records than live ones is, and a step's records are never split by a rewrite."""
    monkeypatch.setattr(actions, "REWRITE", 4)
    for _ in range(5):
        written()
    inode = actions.path().stat().st_ino
    last = written()
    assert actions.path().stat().st_ino == inode

    below = git.messages(store, git.ref_commit(store, REF) or "")
    fifth = git.line_of(store, git.ref_commit(store, REF) or "", count=2)[1][0]
    assert len(below) == 6
    actions.accepted({REF: fifth})
    kept = written()

    assert actions.path().stat().st_ino != inode
    records = actions.read().records
    assert [found.payload["kind"] for found in records] == ["header", "entry", "applied", "entry", "applied"]
    assert [records[1].payload["entry"]["id"], records[3].payload["entry"]["id"]] == [last["id"], kept["id"]]
    assert pending_ids() == [last["id"], kept["id"]]


def test_recovery_past_the_limit_holds_back_inside_its_step_with_no_rewrite(store, monkeypatch):
    """Rule 384 (d): a recovery that holds an entry back past the limit writes its held record inside its step, so
    that no mark of a rewrite closes the step before its refs moved."""
    written()
    tip = git.ref_commit(store, REF)
    assert tip is not None
    actions.accepted({REF: tip})
    for _ in range(3):
        written()
    monkeypatch.setattr(actions, "REWRITE", 2)
    stopped = entry()
    with git.operation(), actions.locked():
        actions.append(stopped)
        actions.holding().open = None
    inode = actions.path().stat().st_ino

    def refused(git_dir, held_entry, part, parent):
        if held_entry["id"] == stopped["id"]:
            raise common.Refused("the review is done")
        return made(git_dir, held_entry, part, parent)

    monkeypatch.setitem(actions.APPLY, FAMILY, refused)
    actions.recover()

    kinds = [found.payload["kind"] for found in actions.read().records]
    assert actions.path().stat().st_ino == inode
    assert kinds[-3:] == ["entry", "held", "applied"]
    assert [found["id"] for found in actions.held()] == [stopped["id"]]


def test_a_copy_moves_only_forward(store):
    """Rule 384 (e): an acceptance of a commit that is no descendant of the copy, as a slower push's, is passed over."""
    written()
    older = git.ref_commit(store, REF)
    written()
    newer = git.ref_commit(store, REF)
    assert older is not None and newer is not None

    actions.accepted({REF: newer})
    actions.accepted({REF: older})

    assert git.ref_commit(store, actions.copy_of(REF)) == newer
    assert pending_ids() == []


def test_the_first_acceptance_reads_the_whole_chain_past_a_commit_by_hand(store):
    """Rule 384 (e): with no copy yet, an acceptance finds every pending entry its commit holds, also below a commit
    no entry made."""
    first = written()
    tip = git.ref_commit(store, REF)
    assert tip is not None
    hand = git.commit_tree(store, git.write_tree(store, {}), [tip], "A commit by hand\n", "hand")
    git.update_ref(store, REF, hand, tip)
    second = written()
    after = git.ref_commit(store, REF)
    assert after is not None

    actions.accepted({REF: after})

    assert (first["id"] in ids_on(store), pending_ids()) == (True, [])
    assert second["id"] in ids_on(store)


def test_a_ref_folder_that_cannot_be_made_durable_fails_the_step_and_recovery_finishes_it(store, monkeypatch):
    """Rule 384 (f): a write whose ref's folder fails its fsync is refused before its mark; the next holder makes the
    folder durable and marks it, the write once in its ref."""
    written()
    folder = os.path.realpath(store / "refs" / "heads")
    failing_on(monkeypatch, "fsync", lambda handle: os.path.realpath(f"/proc/self/fd/{handle}") == folder)

    with pytest.raises(git.NotDurable, match="could not be made durable"):
        written()
    attempt = actions.read().records[-1].payload["entry"]
    actions.recover()

    assert ids_on(store).count(attempt["id"]) == 1
    assert actions.read().records[-1].payload["kind"] == "applied"


def test_the_new_folders_above_a_ref_are_made_durable(store, monkeypatch):
    """Rule 384 (f): the folders git makes on the way to a new ref are synced up to the one that stood."""
    synced: list[str] = []
    real = os.fsync
    monkeypatch.setattr(os, "fsync", lambda handle: synced.append(os.path.realpath(f"/proc/self/fd/{handle}")) or real(handle))
    tip = made(store, entry(), {"ref": NESTED}, None)

    git.update_ref(store, NESTED, tip, None)

    heads = os.path.realpath(store / "refs" / "heads")
    assert [os.path.join(heads, *parts) for parts in (("kept", "in", "new"), ("kept", "in"), ("kept",), ())] == [found for found in synced if found.startswith(heads)]


def test_a_stop_inside_a_transaction_of_two_refs_is_finished_by_recovery(store):
    """Rule 384, items 8 and (a): an acceptance whose transaction stopped with one of its refs moved, as a loss of
    power inside git's commit of loose refs can leave it, is finished by recovery from its record: the copy and what
    the remote is seen to hold both stand at the commit."""
    written()
    tip = git.ref_commit(store, REF)
    assert tip is not None
    with git.operation(), actions.locked():
        hold = actions.holding()
        actions.written(hold, [{"kind": "accepted", "parts": [{"id": None, "ref": REF, "commit": tip}]}])
        git.update_ref(store, actions.copy_of(REF), tip, None)

    actions.recover()

    assert (git.ref_commit(store, actions.copy_of(REF)), git.ref_commit(store, actions.incoming_of(REF))) == (tip, tip)
    assert actions.read().records[-1].payload["kind"] == "applied"


STOPS = ["before the new file's fsync", "before the rename", "before the folder's fsync"]


class Stop(BaseException):
    """What a kill of the process at a step of the rewrite stands for."""


@pytest.mark.parametrize("at", STOPS)
def test_a_stop_at_each_step_of_a_rewrite_leaves_a_whole_log(store, monkeypatch, at):
    """Rule 384, item 11: a stop at any step of writing the log anew leaves the log before it or the log after it,
    whole; a stale new file is written over by the next rewrite, and the entry of the stopped write is either not
    there or finished once by recovery."""
    git.unset_config(store, "remote.origin.url")
    written()
    real_fsync, real_replace, real_synced = os.fsync, os.replace, actions.synced
    new = str(actions.folder() / actions.NEW)

    def fsync(handle):
        if at == STOPS[0] and os.path.realpath(f"/proc/self/fd/{handle}") == os.path.realpath(new):
            raise Stop
        return real_fsync(handle)

    def replace(source, target):
        if at == STOPS[1] and str(source) == new:
            raise Stop
        return real_replace(source, target)

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "replace", replace)
    if at == STOPS[2]:
        monkeypatch.setattr(actions, "synced", lambda where: (_ for _ in ()).throw(Stop()))
    attempt = entry()
    with pytest.raises(Stop), git.operation(), actions.locked():
        actions.append(attempt)
    monkeypatch.setattr(os, "fsync", real_fsync)
    monkeypatch.setattr(os, "replace", real_replace)
    monkeypatch.setattr(actions, "synced", real_synced)
    actions.forget_seen()

    actions.recover()
    after = written()

    entries = [found.payload["entry"]["id"] for found in actions.read().records if found.payload["kind"] == "entry"]
    assert entries == [after["id"]]
    assert ids_on(store).count(attempt["id"]) == (1 if at == STOPS[2] else 0)
    assert ids_on(store).count(after["id"]) == 1


class Merged(common.Refused):
    """A refusal that carries the merged text with git's markers, as state.Conflicted does."""

    def __init__(self, words: str, conflict: str) -> None:
        super().__init__(words)
        self.conflict = conflict


def test_a_held_entry_keeps_what_its_refusal_carried(store, monkeypatch):
    """Rule 390: the merged text with git's markers that a refusal carries is kept with the held entry, and GET
    /api/held gives it as shows.conflict, after the entry's own shows."""
    held: dict = {**entry("describe"), "shows": {"text": "Our text.\n", "conflict": None}}
    with git.operation(), actions.locked():
        actions.append(held)
        tip = git.ref_commit(store, REF)
        git.update_ref(store, REF, made(store, held, held["parts"][0], tip), tip)
        actions.applied()
    theirs = git.commit_tree(store, git.write_tree(store, {}), [], "Their text\n", "Ada")
    git.update_ref(store, actions.incoming_of(REF), theirs, None)
    merged = "<<<<<<< this instance\nOur text.\n=======\nTheir text.\n>>>>>>> the remote\n"

    def refused(git_dir, held_entry, part, parent):
        raise Merged("the description changed on both sides in the same lines:", merged)

    monkeypatch.setitem(actions.APPLY, FAMILY, refused)
    with git.operation():
        actions.replay([REF])
    (item,) = actions.held_items()

    assert item["shows"] == {"text": "Our text.\n", "conflict": merged}
    assert item["reasons"] == ["the description changed on both sides in the same lines:"]


@pytest.mark.parametrize(("drafts", "shows", "count"), [({"opening": "a" * 32, "ids": [], "items": []}, {"verdict": "approve"}, 0), ({"opening": "a" * 32, "ids": ["d1", "d2"], "items": [{}, {}]}, {}, 2), (None, {"drafts": [{}, {}, {}]}, 3)])
def test_held_counts_the_drafts_of_a_post_all(drafts, shows, count):
    """Rule 464 of the commands: a held Post all is said with the number of drafts it consumed, none for an approval
    with none, never the number of the keys of what its entry keeps of them."""
    assert cli.drafts_of(shows, {"drafts": drafts}) == count


@pytest.mark.parametrize(("given", "at"), [("@1765190000 +0000", "2025-12-08T10:33:20+00:00"), ("1765190000 +0100", "2025-12-08T10:33:20+00:00"), ("2025-12-08T11:33:20+01:00", "2025-12-08T10:33:20+00:00"), ("Mon, 08 Dec 2025 10:33:20 +0000", "2025-12-08T10:33:20+00:00")])
def test_an_entry_takes_the_time_git_gives_its_commit(monkeypatch, given, at):
    """Rule 358: an entry's time is the committer date of git's environment where it is set, in every form git reads
    it, else the clock's."""
    monkeypatch.setenv("GIT_COMMITTER_DATE", given)
    made_now = actions.entry(common.Writer("agent", common.AGENT), "note", [], drafts={"ids": []})

    assert made_now["at"] == at
    assert set(made_now) == {"id", "at", "by", "coduck", "kind", "parts", "drafts"}
    assert made_now["by"] == {"name": "agent", "role": common.AGENT, "through": None}
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    assert common.seconds(actions.entry(common.Writer("agent", common.AGENT), "note", [])["at"]) > 1765190000


def test_the_records_of_one_call_are_one_frame_and_a_stop_inside_it_leaves_none_of_them(store):
    """Rule 384 (a): the records a step writes in one call, as recovery's verdicts or a try again's, go into the file
    as one record that holds them, read back as the records it holds; a stop inside its append is a torn tail, and
    recovery cuts it whole."""
    first, second = written(), written()
    before = actions.path().read_bytes()
    verdicts = [actions.held_record(first["id"], ["one reason"], None), actions.held_record(second["id"], ["another"], None)]

    with git.operation(), actions.locked():
        actions.written(actions.holding(), verdicts)
    grown = actions.path().read_bytes()[len(before) :]
    records = actions.read().records

    assert grown.count(b"\n") == 1
    assert [(found.payload["kind"], found.payload.get("id")) for found in records[-2:]] == [("held", first["id"]), ("held", second["id"])]
    assert records[-1].number == records[-2].number
    actions.path().write_bytes(before + grown[: len(grown) // 2])
    actions.forget_seen()
    actions.recover()
    assert actions.path().read_bytes() == before
    assert actions.held() == []


def test_a_try_again_held_again_writes_its_record_and_its_verdict_as_one_frame(store, monkeypatch):
    """Rule 384 (a): a try again that is held again writes retried and held in one frame, then its mark."""
    held = entry()
    with git.operation(), actions.locked():
        actions.append(held)
        actions.holding().open = None
    monkeypatch.setitem(actions.APPLY, FAMILY, lambda git_dir, given, part, parent: (_ for _ in ()).throw(common.Refused("the review is done")))
    actions.recover()

    with pytest.raises(actions.HeldAgain, match="the review is done"):
        actions.retry(held["id"])

    last = actions.path().read_bytes().split(b"\n")[-3:-1]
    assert [line.split(b" ", 2)[2].count(b'"kind"') for line in last] == [3, 1]
    assert [(found.payload["kind"]) for found in actions.read().records[-3:]] == ["retried", "held", "applied"]


def test_a_withdrawal_whose_cut_back_fails_says_so_and_stops_the_process_writing(store, monkeypatch):
    """Rule 384 (c): a write refused after its entry was appended, whose cut back fails, says that the log may hold
    the write it refused in the place of its own refusal, and the process writes and recovers nothing more."""
    written()
    failing_on(monkeypatch, "ftruncate", lambda handle, size: is_log(handle))
    attempt = entry()

    with pytest.raises(actions.Broken, match="may hold a write that was refused"), git.operation(), actions.locked():
        actions.append(attempt)
        raise common.Refused("the review is done")
    with pytest.raises(actions.Broken, match="this process writes nothing more to it"):
        written()
    actions.recover()

    assert attempt["id"] in pending_ids()
    assert attempt["id"] not in ids_on(store)


def test_recovery_of_an_acceptance_makes_its_incoming_refs_durable(store, monkeypatch):
    """Rule 384 (f): recovery of a first acceptance, stopped after its refs moved, makes durable the folders of the
    copy and of what the remote is seen to hold, the new ones above them among them, before its mark."""
    written()
    tip = git.ref_commit(store, REF)
    assert tip is not None
    with git.operation(), actions.locked():
        actions.written(actions.holding(), [{"kind": "accepted", "parts": [{"id": None, "ref": REF, "commit": tip}]}])
        git.transaction(store, [f"create {actions.copy_of(REF)} {tip}", f"update {actions.incoming_of(REF)} {tip}"])
    synced: list[str] = []
    real = os.fsync
    monkeypatch.setattr(os, "fsync", lambda handle: synced.append(os.path.realpath(f"/proc/self/fd/{handle}")) or real(handle))

    actions.recover()

    for folder in ("refs/incoming/heads", "refs/incoming", "refs/fetched/heads", "refs/fetched"):
        assert os.path.realpath(store / folder) in synced, folder
    assert actions.read().records[-1].payload["kind"] == "applied"


def test_an_entry_takes_any_date_git_reads_and_refuses_one_git_refuses(monkeypatch):
    """Rule 358: a committer date in a form the parser does not read is asked of git, and one git takes for no date
    is refused in git's words, as git refuses the commit."""
    monkeypatch.setenv("GIT_COMMITTER_DATE", "12/08/2025 10:33:20 +0000")
    assert actions.entry(common.Writer("agent", common.AGENT), "note", [])["at"] == "2025-12-08T10:33:20+00:00"

    monkeypatch.setenv("GIT_COMMITTER_DATE", "not a date at all")
    with pytest.raises(common.Refused, match="which git takes for no date: fatal: invalid date format"):
        actions.entry(common.Writer("agent", common.AGENT), "note", [])
