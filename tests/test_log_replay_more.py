"""Rules 383, 384 (a) and (g) and 390, end to end with the commands: a replay whose incoming tip the local ref holds
keeps every pending commit, a step of two records that a loss of power tore between them applies nothing twice, and
coduck held says how many drafts a held Post all consumed."""

from __future__ import annotations

import pytest

import gitfixtures as g
import gitstarts as gs
import logfixtures as lf
import remotefixtures as rf
from conftest import AGENT
from pagefixtures import until

MAIN = lf.MAIN


@pytest.fixture
def benches(repo, coduck, isolated, note, tmp_path):
    return lf.bench_maker(repo, coduck, isolated, note, tmp_path)


@pytest.mark.parametrize("held", ["the first of two pending", "nothing pending"])
def test_a_replay_on_what_the_local_ref_holds_keeps_every_pending_commit(benches, tmp_path, held):
    """Rule 384 (g): a replay whose incoming tip is the commit of the first of two pending entries, as a push whose
    acceptance was lost leaves it, or the copy itself, accepts what the remote holds and moves no ref whose rebuilt
    tip is the tip it has: the pending commits stay on main."""
    bench = benches()
    store = bench.store
    copy = g.commit_of(store, lf.copy_of(MAIN))
    bench.ok("issue", "new", "-p", "1-coduck", "-t", "First pending", cwd=tmp_path)
    first = bench.tip(MAIN)
    bench.ok("issue", "new", "-p", "1-coduck", "-t", "Second pending", cwd=tmp_path)
    local = bench.tip(MAIN)
    ids = lf.pending_ids(MAIN)
    lf.fetched(store, MAIN, first if held == "the first of two pending" else copy)

    done = lf.replay(tmp_path, [MAIN])

    assert (done.status, done.err) == (0, "")
    assert bench.tip(MAIN) == local
    assert lf.pending_ids(MAIN) == (ids[1:] if held == "the first of two pending" else ids)
    assert g.commit_of(store, lf.copy_of(MAIN)) == (first if held == "the first of two pending" else copy)
    assert lf.ref_problems(store) == []


def test_an_acceptance_torn_between_two_records_applies_nothing_twice(benches, start_server, tmp_path):
    """Rule 384 (a) and (e): where a log holds the acceptance of the first of two entries whole and the second torn,
    as a loss of power inside an append of an older form left it, recovery accepts every entry the commit holds, so
    that the copy never stands past an entry still pending, and the next stop and recovery apply nothing twice."""
    bench = benches()
    store = bench.store
    name = bench.open()
    ref = g.review_ref(name)
    server = start_server(None, rf.quick(soon=1))
    until(lambda: g.refs(store, lf.FETCHED).get(lf.copy_of(ref)) == bench.tip(ref) and lf.pending_ids(ref) == [], timeout=30, what="the push of the open")
    server.stop()
    bench.ok("review", "reply", "conversation", bench.note("First reply."))
    bench.ok("review", "reply", "conversation", bench.note("Second reply."))
    tip = bench.tip(ref)
    one, two = lf.pending_ids(ref)
    whole = lf.framed({"format": 1, "kind": "accepted", "id": one, "ref": ref, "commit": tip})
    torn = lf.framed({"format": 1, "kind": "accepted", "id": two, "ref": ref, "commit": tip})
    log = lf.log_file()
    log.write_bytes(log.read_bytes() + whole + torn[: len(torn) // 2])

    listed = bench.run("review", "list", cwd=tmp_path)
    stopper = lf.Stopper(tmp_path, log)
    stopper.arm("before")
    stopped = bench.run("review", "reply", "conversation", bench.note("Third reply."), env=stopper.env)
    again = bench.run("review", "list", cwd=tmp_path)

    assert (listed.status, stopped.status, again.status) == (0, -9, 0), (listed.err, again.err)
    bodies = [event["body"] for event in g.read_review(store, name).threads["conversation"] if event["type"] == "message"]
    assert [sum(body.strip() == f"{which} reply." for body in bodies) for which in ("First", "Second", "Third")] == [1, 1, 1]
    assert lf.ref_problems(store) == []


def test_held_says_a_post_all_with_no_drafts_consumed_none(benches, start_server, tmp_path):
    """Rule 464 of the commands: an approval held back with no drafts is said as a Post all of 0 drafts."""
    bench = benches()
    name = bench.open()
    ref = g.review_ref(name)
    server = start_server(None, gs.quiet_server())
    before = bench.tip(ref)
    server.post_all(name, "approve").expect_ok()
    theirs = lf.instance_commit(bench.store, before, {g.DESCRIPTION_FILE: g.DESCRIPTION + "\nOne more paragraph.\n"}, f"describe by {AGENT}", AGENT, "agent")
    lf.fetched(bench.store, ref, theirs)

    ran = lf.replay(tmp_path, [ref])
    listed = bench.run("held", "list", cwd=tmp_path)

    assert (ran.status, ran.err) == (0, "")
    assert "  a Post all of 0 drafts, verdict approve\n" in listed.out
