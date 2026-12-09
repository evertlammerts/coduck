"""The watch through a replay where the oracle tests do not reach the order of its looks, rule 394: a commit that a
replay made again is read once also where the remote takes it between two looks, and the watch forgets an action id
only from the look after the one whose read of the log of actions no longer held its entry; a commit of an entry
that changed nothing is never read, and one made by hand is read as ever."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from coduck import actions, common, watch

REF = "refs/coduck/branches/1-coduck/feature/@1"
EID = "0123456789abcdef0123456789abcdef"


@dataclass
class Read:
    """What the stand in of the log of actions answers for one read: the ids of the entries it holds."""

    ids: list[str]
    broken: str | None = None

    def live(self) -> dict[str, None]:
        return dict.fromkeys(self.ids)


@pytest.fixture
def log(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Read]]:
    """The reads of the log of actions the watch makes, given in their order by the test."""
    reads: list[Read] = []
    monkeypatch.setattr(actions, "read", lambda: reads.pop(0))
    yield reads
    assert reads == []


def reply(sha: str) -> watch.Commit:
    message = common.commit_message("reply to the conversation", {}, [("Action", EID), ("Role", common.AGENT)])
    return watch.Commit(REF, sha, "ada", 0, message, (("M", "threads/conversation.jsonl"),))


def test_a_reply_made_again_and_taken_between_two_looks_is_read_once(log):
    seen = watch.Seen()
    log += [Read([EID]), Read([]), Read([]), Read([])]

    seen.look()
    first = watch.unseen([reply("a" * 40)], seen)
    # Between the two looks a replay made the reply again and the remote took it, so its entry left the log.
    seen.look()
    again = watch.unseen([reply("b" * 40)], seen)
    seen.look()
    kept = set(seen.keys)
    seen.look()

    assert [commit.sha for commit in first] == ["a" * 40]
    assert again == []
    assert kept == set()


def test_an_id_stays_while_the_log_cannot_be_read(log):
    seen = watch.Seen()
    log += [Read([EID]), Read([], broken="broken at record 2"), Read([], broken="broken at record 2")]

    seen.look()
    watch.unseen([reply("a" * 40)], seen)
    seen.look()
    seen.look()
    again = watch.unseen([reply("b" * 40)], seen)

    assert again == []
    assert seen.keys == {(REF, EID)}


def test_a_commit_of_an_entry_that_changed_nothing_is_never_read_and_one_by_hand_is():
    empty = watch.Commit(REF, "c" * 40, "ada", 0, reply("c" * 40).message, ())
    by_hand = watch.Commit(REF, "d" * 40, "ada", 0, "Moved by hand\n", ())

    assert watch.unseen([empty, by_hand], watch.Seen()) == [by_hand]
