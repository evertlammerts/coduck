"""What survives a replay where the oracle tests do not reach it, rules 390, 394 and 395: a held Post all put back to
drafts after its review's open was held because another instance opened that review puts them among the drafts of
the review that exists, also where recovery finishes the way back; and a watch started while a write is pending
tells that write no second time when a replay makes its commit again, with a start given by -s too."""

from __future__ import annotations

import json
import os
import select
import subprocess
import time
from pathlib import Path

import gitfixtures as g
import logfixtures as lf
import statefixtures as sf
import syncfixtures as sy
from conftest import REVIEWER

DRAFTED = "A drafted reply, posted offline."
OFFLINE = "Written while this machine was offline."


def held_post_on_a_review_opened_twice(isolated, repo, coduck, start_server, note, tmp_path):
    """The first instance opens a review offline, drafts a reply and posts it with Post all; the second opens the same
    review and marks it done; once the first is back, its open is held because the review exists and its Post all is
    held on a done review. Answers the first instance, the name, the id of the held Post all and its server."""
    first, second, remote = sy.pair(isolated, repo, coduck, start_server, tmp_path)
    first.offline()
    server = first.serve()
    name = coduck.opened(first.run("review", "new", note(g.DESCRIPTION)))
    server.act_ok(name, "scratch", "reply", thread="conversation", body=DRAFTED)
    assert server.post_all(name, "comment").ok
    assert coduck.opened(second.run("review", "new", note(g.DESCRIPTION))) == name
    second.ok("review", "done", "-r", name)
    second.serve()
    sy.at_rest(second, remote)
    first.online()
    sy.turned(first, remote)
    (post,) = [item["id"] for item in first.held() if item["kind"] == "post"]
    return first, name, post, server


def test_a_held_post_all_put_back_after_its_open_was_held_goes_to_the_review_that_exists(isolated, repo, coduck, start_server, note, tmp_path):
    first, name, post, server = held_post_on_a_review_opened_twice(isolated, repo, coduck, start_server, note, tmp_path)
    opening = server.review(name)["opening"]

    back = server.post(f"/api/held/{post}/drafts")
    kept = sorted(path.name for path in (first.folder / "drafts").iterdir())

    assert (back.status, back.json) == (200, {"review": name, "drafts": 1}), back.body
    assert [draft["body"] for draft in server.drafts(name)] == [DRAFTED]
    assert kept == [f"{opening}.json"]
    assert post not in [item["id"] for item in first.held()]


def test_recovery_between_the_way_back_and_its_drop_puts_the_drafts_with_the_review_that_exists(isolated, repo, coduck, start_server, note, tmp_path):
    first, name, post, server = held_post_on_a_review_opened_twice(isolated, repo, coduck, start_server, note, tmp_path)
    opening = server.review(name)["opening"]
    server.stop()
    # A stop after the record back and before the drafts and the drop leaves the record last in the log.
    with first.log.open("ab") as log:
        log.write(lf.framed({"kind": "back", "id": post, "format": 1}))

    listed = first.run("review", "list")
    kept = json.loads((first.folder / "drafts" / f"{opening}.json").read_text())

    assert listed.status == 0, listed.err
    assert [draft["body"] for draft in kept] == [DRAFTED]
    assert sorted(path.name for path in (first.folder / "drafts").iterdir()) == [f"{opening}.json"]
    assert [record.kind for record in first.records()][-3:] == ["back", "dropped", "applied"]


class Lines:
    """The lines of JSON a running watch prints, read one at a time and never without a bound."""

    def __init__(self, proc: subprocess.Popen[str]) -> None:
        self.proc = proc
        self.buffer = b""

    def within(self, seconds: float) -> list[dict]:
        assert self.proc.stdout is not None
        found = []
        deadline = time.monotonic() + seconds
        while (left := deadline - time.monotonic()) > 0:
            if b"\n" in self.buffer:
                text, _, self.buffer = self.buffer.partition(b"\n")
                found.append(json.loads(text))
                continue
            ready, _, _ = select.select([self.proc.stdout], [], [], left)
            if ready:
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                assert chunk, f"the watch ended with {self.proc.wait()}"
                self.buffer += chunk
        return found


def watched_through_a_replay(isolated, repo, coduck, start_server, note, tmp_path: Path, since: bool) -> list[dict]:
    """A watch started on the first instance while its reply made offline is pending, from now or with -s a time after
    that reply; then the second adds a note, the first's turn makes the reply again on it, and the first's reviewer
    replies. Answers what the watch printed."""
    first, second, remote = sy.pair(isolated, repo, coduck, start_server, tmp_path)
    name = coduck.opened(first.run("review", "new", note(g.DESCRIPTION)))
    ref = g.review_ref(name)
    first.serve()
    sy.at_rest(first, remote)
    second.serve()
    sy.turned(second, remote)
    first.offline()
    first.ok("review", "reply", "conversation", note(OFFLINE))
    made = first.tip(ref)
    start = ["-s", sf.iso(g.author_time(first.store, ref) + 1)] if since else []
    lines = Lines(coduck.spawn(tmp_path, "-n", "watching-session", "watch", "-k", "review", *start, env=first.env))
    before = lines.within(2)
    second.ok("review", "note", "add", "-r", name, note("Seen on the second machine."))
    sy.at_rest(second, remote)
    first.online()
    sy.turned(first, remote)
    assert first.tip(ref) != made
    first.served().act_ok(name, "direct", "reply", thread="conversation", body="Read after the replay.")
    return before + lines.within(5)


def test_a_watch_started_while_a_write_is_pending_tells_it_no_second_time_when_a_replay_makes_it_again(isolated, repo, coduck, start_server, note, tmp_path):
    printed = watched_through_a_replay(isolated, repo, coduck, start_server, note, tmp_path, since=False)

    assert [(line["event"], line["by"]) for line in printed] == [("reply", REVIEWER)]


def test_a_watch_from_a_time_after_a_pending_write_tells_it_no_second_time_either(isolated, repo, coduck, start_server, note, tmp_path):
    printed = watched_through_a_replay(isolated, repo, coduck, start_server, note, tmp_path, since=True)

    assert [(line["event"], line["by"]) for line in printed] == [("reply", REVIEWER)]
