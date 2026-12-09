"""Rule 390, and rule 464 of the commands for the words of coduck held: an entry held back stays in the log with its
reasons and the time it was held, none of its parts applied; GET /api/held and coduck held list the held entries,
newest first; a try again judges an entry's held parts together on the local refs, where they land or are held again;
a drop takes an entry out of the log and writes nothing else; a held Post all can go back to drafts. One machine holds
an entry back on a replay of a ref whose incoming ref the test moved to a commit another instance made, as a fetch of a
later increment will."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

import pytest

import gitfixtures as g
import gitstarts as gs
import logfixtures as lf
import remotefixtures as rf
import statefixtures as sf
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER, git_config
from logfixtures import Bench, action_of

MAIN = sf.MAIN
FIRST = "Waits for the base."
OTHER = "Waits for the other review."
MINE = "Waits for the release."
NONE = "0" * 32
APPROVAL = "review {name} changed since you read it (its description, its recorded head, its base or a mark needs input): read it again and approve again"


@pytest.fixture
def benches(repo, coduck, isolated, note, tmp_path) -> Callable[..., Bench]:
    return lf.bench_maker(repo, coduck, isolated, note, tmp_path)


@dataclass(frozen=True)
class Held:
    """A review whose notes another instance changed while this one changed them too: its name and ref, the notes,
    the entries of this instance's changes, held back, and the commit of the other instance's change."""

    name: str
    ref: str
    notes: list[str]
    ids: list[str]
    theirs: str


def held_notes(bench: Bench, count: int = 1) -> Held:
    """A review with count notes, each changed by another instance's reviewer, whose commit the remote holds, and here
    by the agent from the text it was made with: the replay holds each change back, with the reason of rule 370."""
    name = bench.open()
    ref = g.review_ref(name)
    notes = []
    for n in range(count):
        added = bench.ok("review", "note", "add", bench.note(FIRST if count == 1 else f"{FIRST} {n + 1}")).out
        found = re.fullmatch(rf"added note (\S+) to review {re.escape(name)}\n", added)
        assert found is not None, added
        notes.append(found[1])
    before = bench.tip(ref)
    files = {}
    for nid in notes:
        record = json.loads(g.read_blob(bench.store, before, f"notes/{nid}.json") or "{}")
        files[f"notes/{nid}.json"] = json.dumps(record | {"text": OTHER, "changedBy": "Ada", "changedRole": "reviewer", "changedAt": "2026-12-08T09:30:00+00:00"}, indent=2, ensure_ascii=False) + "\n"
    theirs = lf.instance_commit(bench.store, before, files, "note by Ada", "Ada", "reviewer")
    ids = []
    for nid in notes:
        bench.ok("review", "note", "edit", nid, bench.note(MINE))
        ids.append(action_of(bench.store, bench.tip(ref)))
    lf.fetched(bench.store, ref, theirs)
    ran = lf.replay(bench.tmp_path, [ref])
    assert (ran.status, ran.err) == (0, "")
    return Held(name, ref, notes, ids, theirs)


def reason(nid: str) -> str:
    return f"note {nid} changed meanwhile"


def counts(pending: int, held: int) -> str:
    return f"pending: {pending}, held back: {held}, log: {lf.log_file().stat().st_size} bytes\n"


def test_a_held_back_action_is_listed_with_its_reason_by_the_command_and_the_server(benches, start_server, tmp_path):
    bench = benches()
    server = start_server(None, gs.quiet_server())
    watched = server.get("/api/state/watch").expect_ok().json.get("held")
    held = held_notes(bench)
    (entry,) = lf.actions().held()

    listed = bench.run("held", "list", cwd=tmp_path)
    as_json = bench.run("held", "list", "-j", cwd=tmp_path)
    answer = server.get("/api/held").expect_ok().json
    watching = server.get("/api/state/watch").expect_ok().json.get("held")

    assert rf.TIME.fullmatch(entry["at"]), entry["at"]
    assert (listed.status, listed.err) == (0, "")
    assert listed.out == f"held {held.ids[0]}: note on review {held.name}, made by {AGENT} at {entry['at']}\n  {reason(held.notes[0])}\n" + counts(0, 1)
    assert list(answer) == ["held"]
    (item,) = answer["held"]
    assert {key: item[key] for key in ("id", "kind", "at", "thing", "reasons")} == {"id": held.ids[0], "kind": "note", "at": entry["at"], "thing": {"kind": "review", "name": held.name}, "reasons": [reason(held.notes[0])]}
    assert rf.TIME.fullmatch(item["heldAt"]), item["heldAt"]
    assert "shows" in item
    assert (as_json.status, json.loads(as_json.out)) == (0, answer)
    assert watching is not None and watching != watched
    assert bench.tip(held.ref) == held.theirs
    assert (lf.pending_ids(held.ref), lf.held_ids()) == ([], held.ids)


def test_tried_again_a_held_action_lands_once_its_reason_is_gone(benches, start_server):
    """Tried again while its reason holds, the entry is held again and nothing moves; once the note is back at the
    text the change was made over, a try again lands it, pending, as a commit with its own action id and its own
    writer's name, at the log's end, after the write that took the reason away."""
    bench = benches()
    held = held_notes(bench)
    (nid,), (eid,) = held.notes, held.ids
    server = start_server(None, gs.quiet_server())
    refs = g.refs(bench.store, "refs/")

    again = server.post(f"/api/held/{eid}")
    still = (g.refs(bench.store, "refs/") == refs, lf.held_ids())
    bench.ok("review", "note", "edit", nid, bench.note(FIRST))
    restored = action_of(bench.store, bench.tip(held.ref))
    landed = server.post(f"/api/held/{eid}")

    assert (again.status, again.json["error"]) == (409, reason(nid))
    assert still == (True, [eid])
    assert landed.status == 200, landed.body
    tip = bench.tip(held.ref)
    assert [action for _, action in lf.carried(bench.store, tip, held.theirs)] == [restored, eid]
    assert g.commit_info(bench.store, tip).author_name == AGENT
    assert "Role: agent" in g.trailers(bench.store, tip)
    assert json.loads(g.read_blob(bench.store, tip, f"notes/{nid}.json") or "{}")["text"].strip() == MINE
    assert (lf.held_ids(), lf.pending_ids(held.ref)) == ([], [restored, eid])
    records = lf.records()
    entered = [record.number for record in records if record.kind == "entry" and record.payload["entry"]["id"] == restored]
    retried = [record.number for record in records if record.kind == "retried" and record.payload.get("id") == eid]
    assert entered and retried and max(retried) > entered[0]
    assert lf.ref_problems(bench.store) == []


def test_a_dropped_action_leaves_the_log_and_writes_nothing(benches, start_server, tmp_path):
    bench = benches()
    held = held_notes(bench)
    (eid,) = held.ids
    server = start_server(None, gs.quiet_server())
    refs = g.refs(bench.store, "refs/")

    dropped = server.delete(f"/api/held/{eid}")
    gone = server.delete(f"/api/held/{eid}")
    listed = bench.run("held", "list", cwd=tmp_path)

    assert dropped.status == 200, dropped.body
    assert g.refs(bench.store, "refs/") == refs
    assert lf.held_ids() == []
    assert eid not in lf.pending_ids(held.ref)
    assert (gone.status, gone.json["error"]) == (404, f"there is no held action {eid}; coduck held list lists them")
    assert (listed.status, listed.out, listed.err) == (0, counts(0, 0), "")
    assert lf.ref_problems(bench.store) == []


def test_a_held_post_all_goes_back_to_drafts(benches, start_server, tmp_path):
    """A Post all that approves, held back because the remote brought another description, holds its drafts; put
    back, they are the reviewer's drafts of the review again, as they were, and the entry leaves the log, writing no
    ref."""
    bench = benches()
    name = bench.open()
    ref = g.review_ref(name)
    server = start_server(None, gs.quiet_server())
    server.act_ok(name, "scratch", "reply", thread="conversation", body="Reads well.")
    before = bench.tip(ref)
    server.post_all(name, "approve").expect_ok()
    posted = action_of(bench.store, bench.tip(ref))
    theirs = lf.instance_commit(bench.store, before, {g.DESCRIPTION_FILE: g.DESCRIPTION + "\nOne more paragraph.\n"}, f"describe by {AGENT}", AGENT, "agent")
    lf.fetched(bench.store, ref, theirs)
    ran = lf.replay(tmp_path, [ref])
    (entry,) = lf.actions().held()
    drafts_held = server.drafts(name)
    listed = bench.run("held", "list", cwd=tmp_path)
    counted = counts(0, 1)

    back = server.post(f"/api/held/{posted}/drafts")

    assert (ran.status, ran.err) == (0, "")
    assert (lf.entry_id(entry), drafts_held) == (posted, [])
    assert listed.out == f"held {posted}: post on review {name}, made by {REVIEWER} at {entry['at']}\n  {APPROVAL.format(name=name)}\n  a Post all of 1 drafts, verdict approve\n" + counted
    assert back.status == 200, back.body
    assert back.json == {"review": name, "drafts": 1}
    assert [(draft["kind"], draft.get("thread"), draft.get("body")) for draft in server.drafts(name)] == [("reply", "conversation", "Reads well.")]
    assert lf.held_ids() == []
    assert bench.tip(ref) == theirs


def test_an_open_whose_holders_part_is_held_is_tried_again_whole(benches, tmp_path):
    """An open that names the review in an issue's reviews is one entry with a part on the review's ref and one on
    main. Where the remote's main no longer holds the issue, the part on main does not land, so neither part is
    applied: the review's ref is not there, and the entry is held on both refs. Once the issue is there again, a try
    again lands both parts together, the review's ref at the same commit as before."""
    issue = "20-keep-the-open-whole"
    bench = benches(extra={f"issues/{issue}.md": sf.issue("Keep the open whole", state="todo")})
    name = bench.open("-c", issue)
    ref = g.review_ref(name)
    opened = bench.tip(ref)
    open_id = action_of(bench.store, opened)
    copy = g.commit_of(bench.store, lf.copy_of(MAIN))
    theirs = lf.main_commit(bench.store, copy, {f"issues/{issue}.md": None})
    lf.fetched(bench.store, MAIN, theirs)
    ran = lf.replay(tmp_path, [MAIN])
    (entry,) = lf.actions().held()
    listed = bench.run("held", "list", cwd=tmp_path)
    held_refs = (g.rev_parse(bench.store, ref), bench.tip(MAIN))

    made = bench.ok("issue", "new", "-p", "1-coduck", "-s", "todo", "-t", "Keep the open whole", cwd=tmp_path)
    again = bench.run("held", "retry", open_id, cwd=tmp_path)

    assert (ran.status, ran.err) == (0, "")
    assert lf.entry_id(entry) == open_id
    assert listed.out.startswith(f"held {open_id}: open on review {name} and main, made by {AGENT} at {entry['at']}\n  ")
    assert held_refs == (None, theirs)
    assert issue in made.out
    assert (again.status, again.out, again.err) == (0, f"{open_id} landed: open on review {name} and main\n", "")
    assert bench.tip(ref) == opened
    assert name in sf.file_at(bench.store, f"issues/{issue}.md")
    assert lf.held_ids() == []
    assert lf.pending_ids(ref) == [open_id]
    assert open_id in lf.pending_ids(MAIN)
    assert lf.ref_problems(bench.store) == []


def test_held_prints_each_held_action_newest_first_with_its_reason_and_the_counts(benches, tmp_path):
    bench = benches()
    held = held_notes(bench, 2)
    bench.ok("review", "reply", "conversation", bench.note("Pending while two are held."))
    made = {lf.entry_id(entry): entry["at"] for entry in lf.actions().held()}

    listed = bench.run("held", "list", cwd=tmp_path)

    lines = [f"held {eid}: note on review {held.name}, made by {AGENT} at {made[eid]}\n  {reason(nid)}\n" for nid, eid in reversed(list(zip(held.notes, held.ids, strict=True)))]
    assert (listed.status, listed.err) == (0, "")
    assert listed.out == "\n".join(lines) + counts(1, 2)


def test_held_t_says_whether_the_action_landed_or_is_held_again(benches, tmp_path):
    """Rules 464 and 467: held -t writes as the entry's own writer, whatever name the command runs under."""
    bench = benches()
    held = held_notes(bench)
    (nid,), (eid,) = held.notes, held.ids
    others = git_config({CLIUSER: "someone-else", WEBUSER: REVIEWER})

    again = bench.run("held", "retry", eid, env=others, cwd=tmp_path)
    bench.ok("review", "note", "edit", nid, bench.note(FIRST))
    landed = bench.run("held", "retry", eid, env=others, cwd=tmp_path)

    assert (again.status, again.out, again.err) == (1, "", f"coduck: {eid} is held back again: {reason(nid)}\n")
    assert (landed.status, landed.out, landed.err) == (0, f"{eid} landed: note on review {held.name}\n", "")
    tip = bench.tip(held.ref)
    assert (action_of(bench.store, tip), g.commit_info(bench.store, tip).author_name) == (eid, AGENT)


def test_held_d_drops_and_an_unknown_id_is_refused(benches, tmp_path):
    bench = benches()
    held = held_notes(bench)
    (eid,) = held.ids
    refs = g.refs(bench.store, "refs/")

    dropped = bench.run("held", "drop", eid, cwd=tmp_path)
    again = bench.run("held", "drop", eid, cwd=tmp_path)
    unknown = bench.run("held", "retry", NONE, cwd=tmp_path)
    usage = [bench.run("held", *args, cwd=tmp_path) for args in (("retry", eid, "drop", eid), ("retry", "-j", eid), ("drop", "-j", eid))]

    assert (dropped.status, dropped.out, dropped.err) == (0, f"dropped {eid}: note on review {held.name}\n", "")
    assert (again.status, again.out, again.err) == (1, "", f"coduck: there is no held action {eid}; coduck held list lists them\n")
    assert (unknown.status, unknown.out, unknown.err) == (1, "", f"coduck: there is no held action {NONE}; coduck held list lists them\n")
    assert [(result.status, result.out) for result in usage] == [(2, "")] * 3
    assert g.refs(bench.store, "refs/") == refs
    assert lf.held_ids() == []
