"""Rules 531 to 537 and 546: coduck herdr marks shows each session's open reviews in herdr. A review belongs to the
session the owners file names for it, else its author; a pane shows its session's reviews and a workspace those of its
panes' sessions, each open review one glyph in the slot rv while it is new for the reviewer and rq otherwise. A round
reads the server's listing and herdr's panes, sets and clears the slots, and keeps what it found in marks.json in the
herdr folder of CoDuck's state folder; the watch runs a round when either changed or the slots are due for renewal;
and line prints a session's reviews and the thread it discusses for its status line, from those files alone. herdr
is the stand-in of tests/herdrfixtures.py, the server a stand-in for its listing beside it or a real one, and the
isolation of every test leaves no variable of herdr's."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

import gitfixtures as g
import herdrfixtures as hf
from conftest import AGENT, PRODUCT, CoDuck, Result
from herdrfixtures import DIM, GREY, OPEN_GLYPH, PEACH, READY_GLYPH, pieces, plain

ROOT = Path(__file__).resolve().parents[2]
DOUBLE = "-" * 2
THREAD = "http://localhost:8090/reviews/5-kite-tail/thread/a1b2c3d4"
EMPTY_CARRIED = {"pane": {}, "workspace": {}}
# Set when this module runs itself in a child pytest with herdr's variables set, so that the child checks only.
INSIDE = "CODUCK_TESTS_ISOLATION_CHILD"


def review(
    name: str,
    author: str,
    turn: str | None = "you",
    reasons: tuple[str, ...] = ("messages",),
    approved: bool = False,
    state: str = "open",
    since: str = "2026-12-01T10:00:00+00:00",
    status: str | None = None,
    opened: str | None = None,
) -> dict:
    """An entry of the server's listing: new for the reviewer when turn is "you", approved or ready otherwise when
    asked."""
    new = list(reasons) if turn == "you" else []
    status = None if state != "open" else status or ("approved" if approved else "needs-input")
    return {"name": name, "author": author, "state": state, "status": status, "new": new, "newSince": since if new else None, "opened": opened or since, "title": f"Review {name}"}


def hour(at: int) -> str:
    return f"2026-12-01T{at:02d}:00:00+00:00"


@dataclass
class Marks:
    """The stand-ins of one test, the runner and where the marks keep their files."""

    herdr: hf.Herdr
    listing: hf.Listing
    coduck: CoDuck
    folder: Path
    state: Path

    @property
    def home(self) -> str:
        return f"http://localhost:{self.listing.port}/"

    @property
    def herdr_folder(self) -> Path:
        return self.state / "coduck" / "herdr"

    @property
    def marks_file(self) -> Path:
        return self.herdr_folder / "marks.json"

    def run(self, *args: object, env: dict[str, str | None] | None = None) -> Result:
        return self.coduck(self.folder, "herdr", "marks", *args, env=self.herdr.env() | (env or {}))

    def once(self, port: int | None = None, env: dict[str, str | None] | None = None) -> Result:
        return self.run("once", "-p", self.listing.port if port is None else port, env=env)

    def reports(self) -> dict[str, dict[str, dict[str, str | None]]]:
        """What the runs since the last look reported per pane and per workspace."""
        return hf.reports(self.herdr.taken())

    def marks(self) -> dict[str, dict[str, str | None]]:
        """What the runs since the last look reported per pane."""
        return self.reports()["pane"]

    def line(self, name: str, columns: int = 120, used: int = 0) -> str:
        done = self.run("line", name, columns, used)
        assert done.status == 0, done.err
        return done.out

    def discussion(self, name: str, text: str | None = None) -> None:
        """The file discuss writes for the session called name, by default for thread a1b2c3d4 of 5-kite-tail."""
        folder = self.herdr_folder / "discussions"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.json").write_text(text or json.dumps({"review": "5-kite-tail", "thread": "a1b2c3d4", "url": THREAD, "agent": name}))

    def owners(self, text: str) -> None:
        self.herdr_folder.mkdir(parents=True, exist_ok=True)
        (self.herdr_folder / "owners.json").write_text(text)


@pytest.fixture
def m(coduck: CoDuck, isolated, tmp_path: Path) -> Iterator[Marks]:
    listing = hf.Listing()
    folder = tmp_path / "here"
    folder.mkdir()
    yield Marks(hf.stand_in(tmp_path / "herdr"), listing, coduck, folder, isolated.state)
    listing.close()


# Rule 533: a session's row and a workspace's row carry two slots, rv for the open reviews new for the reviewer and rq
# for the others, one glyph per review: ◆ while it needs input or is approved, ✓ once it is ready


def test_each_slot_holds_a_glyph_per_open_review_by_whether_it_is_new_for_the_reviewer(m: Marks):
    m.herdr.panes({"w1:p1": "new-asked", "w1:p2": "new-approved", "w1:p3": "new-ready", "w2:p1": "asked", "w2:p2": "approved", "w2:p3": "ready", "w3:p1": "done", "w4:p1": "mixed"})
    m.listing.reviews = [
        review("1-a", "new-asked"),
        review("2-a", "new-approved", reasons=("updated",), approved=True),
        review("3-a", "new-ready", reasons=("ready",), status="ready"),
        review("4-b", "asked", turn="agent"),
        review("5-b", "approved", turn="agent", approved=True),
        review("6-b", "ready", turn="agent", status="ready"),
        review("7-c", "done", state="done"),
        review("8-c", "done", turn="agent", state="done"),
        review("9-d", "mixed", since=hour(12)),
        review("10-d", "mixed", reasons=("ready",), status="ready", since=hour(9)),
        review("11-d", "mixed", turn="agent", status="ready", opened=hour(11)),
        review("12-d", "mixed", turn="agent", approved=True, opened=hour(8)),
        review("13-d", "mixed", state="done"),
    ]
    done = m.once()
    assert (done.status, done.out) == (0, ""), done.err
    assert m.marks() == {
        "w1:p1": {"rv": "◆"},
        "w1:p2": {"rv": "◆"},
        "w1:p3": {"rv": "✓"},
        "w2:p1": {"rq": "◆"},
        "w2:p2": {"rq": "◆"},
        "w2:p3": {"rq": "✓"},
        "w4:p1": {"rv": "✓◆", "rq": "◆✓"},
    }


def test_more_than_four_glyphs_in_a_slot_show_as_the_first_three_and_a_plus(m: Marks):
    m.herdr.panes({"w1:p1": "four", "w2:p1": "five", "w3:p1": "both"})
    m.listing.reviews = [
        *(review(f"{n}-a", "four") for n in range(1, 5)),
        *(review(f"{n + 10}-b", "five", reasons=("ready",), status="ready" if n < 3 else None, since=hour(14 - n)) for n in range(5, 0, -1)),
        *(review(f"{n + 20}-c", "both") for n in range(1, 6)),
        *(review(f"{n + 20}-c", "both", turn="agent") for n in range(6, 10)),
    ]
    assert m.once().status == 0
    assert m.marks() == {"w1:p1": {"rv": "◆◆◆◆"}, "w2:p1": {"rv": "◆◆◆+"}, "w3:p1": {"rv": "◆◆◆+", "rq": "◆◆◆◆"}}
    m.listing.reviews = [review(f"{n + 10}-b", "five", reasons=("ready",), status="ready" if n < 3 else None, since=hour(8 + n)) for n in range(5, 0, -1)]
    m.once()
    assert m.marks() == {"w1:p1": {"rv": None}, "w2:p1": {"rv": "✓✓◆+"}, "w3:p1": {"rv": None, "rq": None}}


# Rule 532: a review belongs to the session the owners file names for it, else its author; a pane shows its session's


def test_a_review_is_matched_to_every_pane_whose_title_is_its_author(m: Marks):
    m.herdr.panes({"w1:p1": "twin", "w2:p1": "twin", "w3:p1": "Twin", "w4:p1": "twins"})
    m.listing.reviews = [review("1-a", "twin"), review("2-a", "agent"), review("3-a", "gone")]
    assert m.once().status == 0
    assert m.marks() == {"w1:p1": {"rv": "◆"}, "w2:p1": {"rv": "◆"}}


def test_the_owners_file_names_another_session_for_a_review_by_its_name(m: Marks):
    m.herdr.panes({"w1:p1": "one", "w1:p2": "two"})
    m.listing.reviews = [review("1-a", "agent"), review("2-a", "one"), review("3-a", "one", reasons=("commits",))]
    m.owners(json.dumps({"1-a": "two", "3-a": "two", "9-b": "one", "a/2": "two", "2": "two"}))
    assert m.once().status == 0
    assert m.marks() == {"w1:p1": {"rv": "◆"}, "w1:p2": {"rv": "◆◆"}}
    assert plain(m.line("two")).strip() == "◆ 1 message   ◆ 3 commits"
    assert plain(m.line("one")).strip() == "◆ 2 message" and m.line("agent") == ""


@pytest.mark.parametrize("text", ["{not json", "[]", '{"1-a": 7}'])
def test_an_owners_file_that_cannot_be_read_is_passed_over(m: Marks, text: str):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review("1-a", "one")]
    m.owners(text)
    done = m.once()
    assert done.status == 0 and "owners.json" in done.err
    assert m.marks() == {"w1:p1": {"rv": "◆"}}


def test_a_review_whose_name_holds_a_control_character_is_passed_over(m: Marks):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review("1-x\x1b]0;T\x07", "one"), review("2-my-review", "one")]
    assert m.once().status == 0
    assert m.marks() == {"w1:p1": {"rv": "◆"}}
    out = m.line("one")
    assert "\x1b]0" not in out and pieces(out) == [("◆ 2 message", PEACH, f"{m.home}reviews/2-my-review")]


def test_a_review_coduck_cannot_read_is_passed_over(m: Marks):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [{"name": "2-b", "refused": "review 2-b holds a review.json that is no JSON object"}, review("1-a", "one")]
    assert m.once().status == 0
    assert m.marks() == {"w1:p1": {"rv": "◆"}} and plain(m.line("one")).strip() == "◆ 1 message"


# Rule 534: a round sets the slots that hold glyphs, clears those that emptied since the last, forgets a pane or a
# workspace herdr no longer lists, and keeps a slot herdr refused to clear for the next round


def test_a_slot_that_empties_is_cleared_while_the_other_stays_and_moves_with_a_renamed_session(m: Marks):
    m.herdr.panes({"w1:p1": "one", "w1:p2": "two"})
    m.listing.reviews = [review("1-a", "one"), review("2-a", "one", turn="agent"), review("3-a", "two")]
    m.once()
    assert m.marks() == {"w1:p1": {"rv": "◆", "rq": "◆"}, "w1:p2": {"rv": "◆"}}
    m.listing.reviews = [review("1-a", "one", turn="agent"), review("2-a", "one", turn="agent"), review("3-a", "two")]
    m.once()
    assert m.marks() == {"w1:p1": {"rv": None, "rq": "◆◆"}, "w1:p2": {"rv": "◆"}}
    m.once()
    assert m.marks() == {"w1:p1": {"rq": "◆◆"}, "w1:p2": {"rv": "◆"}}
    m.listing.reviews = [review("4-a", "one"), review("3-a", "two")]
    m.once()
    assert m.marks() == {"w1:p1": {"rv": "◆", "rq": None}, "w1:p2": {"rv": "◆"}}
    m.herdr.panes({"w1:p1": "one", "w1:p2": "other", "w5:p1": "two"})
    m.once()
    assert m.marks() == {"w1:p1": {"rv": "◆"}, "w1:p2": {"rv": None}, "w5:p1": {"rv": "◆"}}
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = []
    m.once()
    assert m.marks() == {"w1:p1": {"rv": None}}
    m.once()
    assert m.marks() == {}


def test_a_pane_or_workspace_that_herdr_refuses_does_not_stop_the_others(m: Marks):
    m.herdr.panes({"w1:p1": "one", "w1:p2": "two", "w2:p1": "three"})
    m.listing.reviews = [review("1-a", "one"), review("2-a", "two"), review("3-a", "three")]
    m.herdr.refuse_targets("w1:p2", "w2")
    done = m.once()
    assert done.status == 1 and done.out == "" and "pane w1:p2" in done.err and "workspace w2" in done.err
    assert done.err.count("\n") == 2, done.err
    assert m.reports() == {"pane": {"w1:p1": {"rv": "◆"}, "w1:p2": {"rv": "◆"}, "w2:p1": {"rv": "◆"}}, "workspace": {"w1": {"rv": "◆◆"}, "w2": {"rv": "◆"}}}
    assert plain(m.line("three")).strip() == "◆ 3 message"
    m.herdr.refuse_targets()
    m.listing.reviews = [review("1-a", "one"), review("3-a", "three")]
    assert m.once().status == 0
    assert m.marks() == {"w1:p1": {"rv": "◆"}, "w1:p2": {"rv": None}, "w2:p1": {"rv": "◆"}}
    m.listing.reviews = [review("3-a", "three")]
    m.herdr.refuse_targets("w1:p1")
    assert m.once().status == 1
    assert m.marks() == {"w1:p1": {"rv": None}, "w2:p1": {"rv": "◆"}}
    m.herdr.refuse_targets()
    assert m.once().status == 0
    assert m.marks() == {"w1:p1": {"rv": None}, "w2:p1": {"rv": "◆"}}
    assert m.once().status == 0
    assert m.marks() == {"w2:p1": {"rv": "◆"}}


def test_a_pane_whose_title_went_empty_loses_its_slots_and_so_does_a_workspace_whose_last_titled_pane_closed(m: Marks):
    m.herdr.panes({"w1:p1": "one", "w1:p2": "two"})
    m.listing.reviews = [review("1-a", "one"), review("2-a", "two", turn="agent")]
    m.once()
    assert m.reports() == {"pane": {"w1:p1": {"rv": "◆"}, "w1:p2": {"rq": "◆"}}, "workspace": {"w1": {"rv": "◆", "rq": "◆"}}}
    m.herdr.panes({"w1:p1": None, "w1:p2": "two"})
    m.once()
    assert m.reports() == {"pane": {"w1:p1": {"rv": None}, "w1:p2": {"rq": "◆"}}, "workspace": {"w1": {"rv": None, "rq": "◆"}}}
    m.herdr.panes({"w1:p1": ""})
    m.once()
    assert m.reports() == {"pane": {}, "workspace": {"w1": {"rq": None}}}
    m.once()
    assert m.reports() == {"pane": {}, "workspace": {}}


def test_the_old_workspace_of_a_pane_that_moved_loses_its_slots_and_a_closed_one_is_forgotten(m: Marks):
    m.herdr.panes({"w1:p1": "one", "w1:p2": ""})
    m.listing.reviews = [review("1-a", "one")]
    m.once()
    assert m.reports() == {"pane": {"w1:p1": {"rv": "◆"}}, "workspace": {"w1": {"rv": "◆"}}}
    m.herdr.panes({"w1:p2": "", "w2:p1": "one"})
    m.once()
    assert m.reports() == {"pane": {"w2:p1": {"rv": "◆"}}, "workspace": {"w1": {"rv": None}, "w2": {"rv": "◆"}}}
    m.herdr.panes({"w1:p2": ""})
    m.once()
    assert m.reports() == {"pane": {}, "workspace": {}}
    m.herdr.panes({"w1:p2": "", "w2:p1": "other"})
    m.once()
    assert m.reports() == {"pane": {}, "workspace": {}}


def test_while_coduck_does_not_answer_a_round_makes_no_call_of_herdr(m: Marks):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review("1-a", "one")]
    assert m.once().status == 0
    m.herdr.taken()
    before = (m.marks_file.read_bytes(), m.marks_file.stat().st_mtime_ns)
    done = m.once(hf.free_port())
    assert (done.status, done.out) == (1, "")
    assert done.err.count("\n") == 1 and "Traceback" not in done.err, done.err
    assert m.herdr.taken() == []
    assert (m.marks_file.read_bytes(), m.marks_file.stat().st_mtime_ns) == before


def test_a_round_reads_the_listing_of_a_real_server(repo, coduck: CoDuck, note, start_server, m: Marks):
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    server = start_server()
    m.herdr.panes({"w1:p1": AGENT, "w1:p2": "another"})
    done = m.once(server.port)
    assert (done.status, done.out) == (0, ""), done.err
    assert m.reports() == {"pane": {"w1:p1": {"rv": "◆"}}, "workspace": {"w1": {"rv": "◆"}}}
    kept = json.loads(m.marks_file.read_text())
    assert kept["link"] == f"http://localhost:{server.port}"
    assert kept["sessions"] == {AGENT: [{"slot": "rv", "glyph": OPEN_GLYPH, "label": g.BRANCH, "word": "new", "url": f"http://localhost:{server.port}/reviews/{PRODUCT}:{g.BRANCH}"}]}


def test_a_review_of_a_branch_with_a_slash_links_to_its_page(m: Marks):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review("3-lantern:docs/split", "one", since=hour(9)), review("4-lantern:keep(it)!", "one", since=hour(10))]
    assert m.once().status == 0
    pages = [f"{m.home}reviews/3-lantern:docs%2Fsplit", f"{m.home}reviews/4-lantern:keep(it)!"]
    assert [entry["url"] for entry in json.loads(m.marks_file.read_text())["sessions"]["one"]] == pages
    assert pieces(m.line("one")) == [("◆ docs/split message", PEACH, pages[0]), ("◆ keep(it)! message", PEACH, pages[1])]


@pytest.mark.parametrize(
    ("name", "label"),
    [("5-kite-tail", "5"), ("cellar2-sweep-the-steps", "cellar2"), ("3-lantern:split-height", "split-height"), ("3-lantern:split-height:2", "split-height:2"), ("3-lantern:docs/split", "docs/split")],
    ids=["before 1.5.0", "before 1.5.0 with letters", "by its branch", "a later round", "a branch with a slash"],
)
def test_a_review_is_labelled_by_its_short_form(m: Marks, name: str, label: str):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review(name, "one"), review("9-x", "one", turn="agent")]
    assert m.once().status == 0
    assert [entry["label"] for entry in json.loads(m.marks_file.read_text())["sessions"]["one"]] == [label, "9"]
    assert [shown for shown, _, _ in pieces(m.line("one"))] == [f"◆ {label} message", "◆ 9"]
    m.discussion("one", json.dumps({"review": name, "thread": "a1b2c3d4", "url": THREAD, "agent": "one"}))
    assert [shown for shown, _, _ in pieces(m.line("one"))] == [f"↳ {label} thread", f"◆ {label} message", "◆ 9"]


# Rule 531: what the marks keep lives in the folder herdr of CoDuck's state folder


def test_the_marks_and_the_discussions_live_in_the_herdr_folder_of_the_state_folder(m: Marks, isolated):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review("1-a", "one")]
    assert m.once().status == 0
    assert sorted(path.relative_to(isolated.state).as_posix() for path in isolated.state.rglob("*")) == ["coduck", "coduck/herdr", "coduck/herdr/marks.json"]
    m.discussion("one")
    assert [shown for shown, _, _ in pieces(m.line("one"))] == ["↳ 5 thread", "◆ 1 message"]
    without = {"XDG_STATE_HOME": None}
    assert m.once(env=without).status == 0
    assert (isolated.home / ".local" / "state" / "coduck" / "herdr" / "marks.json").is_file()
    assert sorted(path.name for path in (isolated.home / ".local" / "state" / "coduck" / "herdr").iterdir()) == ["marks.json"]
    done = m.run("line", "one", 120, 0, env=without)
    assert done.status == 0 and [shown for shown, _, _ in pieces(done.out)] == ["◆ 1 message"]


def test_two_writes_at_once_leave_the_last_ones_content(m: Marks, monkeypatch: pytest.MonkeyPatch):
    from coduck import cli

    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review("1-a", "one")]
    for name, value in m.herdr.env().items():
        monkeypatch.setenv(name, str(value))
    monkeypatch.chdir(m.folder)
    real = {"replace": os.replace, "rename": os.rename}
    second: list[int] = []

    def second_writer_first(source: str | os.PathLike[str], destination: str | os.PathLike[str], **kwargs: object) -> None:
        if Path(str(destination)).name == "marks.json" and not second:
            for name, original in real.items():
                monkeypatch.setattr(os, name, original)
            m.listing.reviews = [review("2-b", "one", turn="agent")]
            second.append(cli.main(["herdr", "marks", "once", "-p", str(m.listing.port)]))
        real["replace"](source, destination)

    for name in real:
        monkeypatch.setattr(os, name, second_writer_first)
    first = cli.main(["herdr", "marks", "once", "-p", str(m.listing.port)])
    assert (first, second) == (0, [0])
    assert [entry["label"] for entry in json.loads(m.marks_file.read_text())["sessions"]["one"]] == ["1"]
    assert list(m.herdr_folder.iterdir()) == [m.marks_file]


# Rule 535: the watch reads the listing's version and herdr's panes at its pace, runs a round when either changed or
# the slots are due for renewal, and outlives whatever fails


def reported(m: Marks, expected: dict, seconds: float = 20) -> None:
    """Waits until what the watch reported per pane since the last look reaches the expected."""
    found: dict = {}
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found |= m.marks()
        if found == expected:
            return
        time.sleep(0.1)
    raise AssertionError(found)


def test_watch_follows_the_list_and_survives_an_answer_it_cannot_read(m: Marks, tmp_path: Path):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review("1-a", "one")]
    watch = hf.watching(tmp_path / "watch", m.herdr.env(), "herdr", "marks", "watch", "-p", m.listing.port, POLL_SECONDS=0.2, RENEW_SECONDS=600)
    try:
        reported(m, {"w1:p1": {"rv": "◆"}})
        m.listing.text = "the server is starting"
        time.sleep(1.5)
        assert watch.poll() is None, (tmp_path / "watch" / "child.err").read_text()
        assert (tmp_path / "watch" / "child.err").read_text() != ""
        m.herdr.taken()
        m.listing.text = None
        m.listing.reviews = [review("1-a", "one", turn="agent")]
        reported(m, {"w1:p1": {"rv": None, "rq": "◆"}})
        m.herdr.panes({"w1:p1": "one", "w2:p1": "one"})
        reported(m, {"w1:p1": {"rq": "◆"}, "w2:p1": {"rq": "◆"}})
        watch.send_signal(signal.SIGINT)
        assert watch.wait(timeout=20) == 130
    finally:
        if watch.poll() is None:
            watch.terminate()
            watch.wait(timeout=20)


def test_watch_renews_the_slots_before_they_expire(m: Marks, tmp_path: Path):
    from coduck import herdr

    assert (herdr.POLL_SECONDS, herdr.RENEW_SECONDS) == (5, 30)
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review("1-a", "one")]
    watch = hf.watching(tmp_path / "watch", m.herdr.env(), "herdr", "marks", "watch", "-p", m.listing.port, POLL_SECONDS=0.1, RENEW_SECONDS=1)
    try:
        reported(m, {"w1:p1": {"rv": "◆"}})
        time.sleep(3.5)
        starts = m.herdr.taken()
        rounds = [start for start in starts if start.step == "pane report-metadata"]
        looks = [start for start in starts if start.step == "pane list"]
        assert all(hf.reports([one]) == {"pane": {"w1:p1": {"rv": "◆"}}, "workspace": {}} for one in rounds)
        assert 2 <= len(rounds) <= 6, [start.args for start in starts]
        assert len(looks) > 2 * len(rounds), [start.args for start in starts]
    finally:
        watch.terminate()
        watch.wait(timeout=20)


# Rule 536: line prints the review part of a session's status line from marks.json and the session's discussion file


def test_the_line_lists_the_new_reviews_first_in_peach_then_the_others_in_grey_each_by_its_id_as_a_link(m: Marks):
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [
        review("9-b", "one", turn="agent", opened=hour(10)),
        review("8-b", "one", turn="agent", approved=True, opened=hour(10)),
        review("3", "one", turn="agent", status="ready", opened=hour(11)),
        review("cellar2-sweep-the-steps", "one", reasons=("unreviewed",), since=hour(12)),
        review("5-a", "one", reasons=("messages", "commits"), since=hour(9)),
        review("6-a", "one", reasons=("ready",), status="ready", since=hour(10)),
        review("1-c", "other"),
        review("7-a", "one", turn=None, state="done"),
    ]
    m.once()
    out = m.line("one")
    home = m.home
    assert plain(out).rstrip("\n").lstrip() == "◆ 5 message   ✓ 6 ready   ◆ cellar2 new   ◆ 8   ◆ 9   ✓ 3"
    assert pieces(out) == [
        ("◆ 5 message", PEACH, f"{home}reviews/5-a"),
        ("✓ 6 ready", PEACH, f"{home}reviews/6-a"),
        ("◆ cellar2 new", PEACH, f"{home}reviews/cellar2-sweep-the-steps"),
        ("◆ 8", GREY, f"{home}reviews/8-b"),
        ("◆ 9", GREY, f"{home}reviews/9-b"),
        ("✓ 3", GREY, f"{home}reviews/3"),
    ]


@pytest.mark.parametrize(
    ("reasons", "word"),
    [(("unreviewed", "drafts"), "new"), (("messages", "commits"), "message"), (("commits", "updated"), "commits"), (("updated",), "updated"), (("ready",), "ready"), (("drafts",), "drafts")],
)
def test_the_word_is_the_first_reason_coduck_lists(m: Marks, reasons: tuple[str, ...], word: str):
    m.listing.reviews = [review("1-a", "one", reasons=reasons)]
    m.once()
    assert plain(m.line("one")).strip() == f"◆ 1 {word}"


def test_reviews_are_listed_by_how_long_they_are_new_and_an_unknown_reason_reads_new(m: Marks):
    m.listing.reviews = [
        review("1-a", "one", since=hour(12), opened="2026-11-27T09:00:00+00:00"),
        review("2-a", "one", reasons=("\x1b]0;x\x07", "commits"), since=hour(9), opened="2026-11-30T09:00:00+00:00"),
    ]
    m.once()
    out = m.line("one")
    assert plain(out).strip() == "◆ 2 new   ◆ 1 message" and "\x1b]0" not in out


@pytest.mark.parametrize("since", ["null", "missing"])
def test_a_new_review_without_a_time_it_became_new_is_ordered_by_when_it_was_opened(m: Marks, since: str):
    m.herdr.panes({"w1:p1": "one"})
    undated = review("2-a", "one", reasons=("ready",), status="ready", opened=hour(10))
    if since == "null":
        undated["newSince"] = None
    else:
        del undated["newSince"]
    m.listing.reviews = [review("1-a", "one", since=hour(12), opened=hour(8)), undated, review("3-a", "one", since=hour(9))]
    assert m.once().status == 0
    assert m.marks() == {"w1:p1": {"rv": "◆✓◆"}}
    assert plain(m.line("one")).strip() == "◆ 3 message   ✓ 2 ready   ◆ 1 message"


def test_the_line_ends_four_columns_before_the_edge_and_starts_with_no_space(m: Marks):
    m.listing.reviews = [review("1-a", "one"), review("2-a", "one", turn="agent")]
    m.once()
    for columns, used in ((120, 0), (90, 17)):
        out = m.line("one", columns, used)
        assert not out.startswith(" ") and out.endswith("\n")
        assert used + len(plain(out).rstrip("\n")) == columns - 4
        assert plain(out).rstrip("\n").endswith("◆ 1 message   ◆ 2")


def test_a_narrow_line_folds_the_grey_reviews_then_the_peach_ones_then_shows_the_slots(m: Marks):
    m.listing.reviews = [
        review("6-oar-grip", "one", reasons=("commits",), since=hour(10)),
        review("5-kite-tail", "one", since=hour(9)),
        review("2-sail-trim", "one", turn="agent", status="ready", opened=hour(9)),
        review("4-hull-paint", "one", turn="agent", approved=True, opened=hour(8)),
        review("7-x", "two", turn="agent"),
        review("8-y", "two", turn="agent"),
    ]
    m.once()
    home = m.home
    whole = "◆ 5 message   ◆ 6 commits   ◆ 4   ✓ 2"
    grey_folded = "◆ 5 message   ◆ 6 commits   +2"
    peach_folded = "◆ 5 message   ◆ +1   +2"
    for columns, shown in ((41, whole), (40, grey_folded), (34, grey_folded), (33, peach_folded), (27, peach_folded), (26, "◆◆   ◆✓"), (11, "◆◆   ◆✓"), (10, "")):
        assert plain(m.line("one", columns)) == (shown and " " * (columns - 4 - len(shown)) + shown + "\n"), columns
    assert pieces(m.line("one", 27))[1:] == [("◆ +1", PEACH, home), ("+2", GREY, home)]
    assert pieces(m.line("one", 11)) == [("◆◆", PEACH, home), ("◆✓", GREY, home)]
    assert plain(m.line("one", 60, used=31)).strip() == peach_folded and plain(m.line("one", 60, used=32)).strip() == "◆◆   ◆✓"
    assert plain(m.line("one", 40, used=27)) == " " * 2 + "◆◆   ◆✓\n" and m.line("one", 40, used=28) == ""
    assert [plain(m.line("two", columns)).strip() for columns in (13, 12, 6, 5)] == ["◆ 7   ◆ 8", "+2", "+2", ""]


def test_the_line_is_empty_for_a_session_without_reviews_and_once_the_state_is_stale(m: Marks):
    m.listing.reviews = [review("1-a", "one")]
    assert m.line("one") == ""
    m.once()
    assert m.line("two") == "" and m.line("one") != ""
    for age, shown in ((60, True), (100, False)):
        old = time.time() - age
        os.utime(m.marks_file, (old, old))
        assert (m.line("one") != "") == shown


@pytest.mark.parametrize(
    "state",
    [
        [],
        "reviews",
        {"link": "http://localhost:8090", "sessions": {}, "carried": []},
        {"link": "http://localhost:8090", "sessions": {"one": [{"label": "1-a"}]}, "carried": EMPTY_CARRIED},
        {"link": "http://localhost:8090", "sessions": {"one": [{"kind": "mine", "label": "a/1", "word": "message", "url": "http://localhost:8090/r/a/1"}]}, "marked": {"w1:p1": "◆"}},
    ],
    ids=["list", "text", "carried a list", "entry without keys", "older version"],
)
def test_a_state_of_another_shape_reads_as_no_state(m: Marks, state: object):
    m.herdr_folder.mkdir(parents=True)
    m.marks_file.write_text(json.dumps(state))
    assert m.line("one") == ""
    m.herdr.panes({"w1:p1": "one"})
    m.listing.reviews = [review("1-a", "one")]
    assert m.once().status == 0
    assert m.marks() == {"w1:p1": {"rv": "◆"}} and plain(m.line("one")).strip() == "◆ 1 message"


def test_a_discussion_shows_its_thread_in_dim_grey_as_a_link_also_without_reviews(m: Marks):
    m.discussion("one-discussion")
    out = m.line("one-discussion")
    assert pieces(out) == [("↳ 5 thread", DIM, THREAD)]
    assert plain(out) == " " * (116 - 10) + "↳ 5 thread\n"
    m.listing.reviews = [review("1-a", "one")]
    m.once()
    old = time.time() - 100
    os.utime(m.marks_file, (old, old))
    assert pieces(m.line("one-discussion")) == [("↳ 5 thread", DIM, THREAD)] and m.line("one") == ""


def test_the_thread_comes_before_the_reviews(m: Marks):
    m.listing.reviews = [review("1-a", "one"), review("2-a", "one", turn="agent")]
    m.once()
    m.discussion("one")
    out = m.line("one")
    assert pieces(out) == [("↳ 5 thread", DIM, THREAD), ("◆ 1 message", PEACH, f"{m.home}reviews/1-a"), ("◆ 2", GREY, f"{m.home}reviews/2-a")]
    assert plain(out).rstrip("\n").lstrip() == "↳ 5 thread   ◆ 1 message   ◆ 2"


def test_the_thread_is_the_last_piece_a_narrow_line_folds_away(m: Marks):
    m.listing.reviews = [
        review("6-oar-grip", "one", reasons=("commits",), since=hour(10)),
        review("5-kite-tail", "one", since=hour(9)),
        review("2-sail-trim", "one", turn="agent", status="ready", opened=hour(9)),
        review("4-hull-paint", "one", turn="agent", approved=True, opened=hour(8)),
    ]
    m.once()
    m.discussion("one")
    lead = "↳ 5 thread   "
    whole = lead + "◆ 5 message   ◆ 6 commits   ◆ 4   ✓ 2"
    grey_folded = lead + "◆ 5 message   ◆ 6 commits   +2"
    peach_folded = lead + "◆ 5 message   ◆ +1   +2"
    for columns, shown in (
        (54, whole),
        (53, grey_folded),
        (47, grey_folded),
        (46, peach_folded),
        (40, peach_folded),
        (39, lead + "◆◆   ◆✓"),
        (24, lead + "◆◆   ◆✓"),
        (23, lead.rstrip()),
        (14, lead.rstrip()),
        (13, ""),
    ):
        assert plain(m.line("one", columns)) == (shown and " " * (columns - 4 - len(shown)) + shown + "\n"), columns
    assert pieces(m.line("one", 14)) == [("↳ 5 thread", DIM, THREAD)]
    assert plain(m.line("one", 40, used=24)).strip() == "↳ 5 thread" and m.line("one", 40, used=25) == ""


@pytest.mark.parametrize(
    "text",
    [
        "{not json",
        "[]",
        json.dumps({"review": 5, "url": THREAD}),
        json.dumps({"review": "5-kite-tail"}),
        json.dumps({"review": "x\x1b]0;T\x07", "thread": "a1b2c3d4", "url": THREAD}),
        json.dumps({"review": "5-kite-tail", "thread": "a1b2c3d4", "url": "http://x\x07\x1b]0;T"}),
    ],
    ids=["text", "list", "number", "no url", "control in review", "control in url"],
)
def test_a_discussion_file_that_cannot_be_read_shows_no_thread(m: Marks, text: str):
    m.listing.reviews = [review("1-a", "one")]
    m.once()
    m.discussion("one", text)
    m.discussion("two", text)
    assert pieces(m.line("one")) == [("◆ 1 message", PEACH, f"{m.home}reviews/1-a")] and m.line("two") == ""


@pytest.mark.parametrize("name", ['a "quoted" \\ name', "-h", DOUBLE + "x"], ids=["quoted", "help", "long"])
def test_line_takes_any_name_after_the_end_of_options(m: Marks, name: str):
    m.listing.reviews = [review("1-a", name)]
    m.once()
    done = m.run("line", hf.END, name, 120, 0)
    assert done.status == 0, done.err
    assert plain(done.out).strip() == "◆ 1 message"


def test_line_runs_no_herdr(m: Marks):
    m.listing.reviews = [review("1-a", "one")]
    m.discussion("one")
    m.once()
    m.herdr.taken()
    alone = str(m.herdr.git_folder)
    envs: tuple[dict[str, str | None], ...] = ({"PATH": alone}, {"PATH": alone, "HERDR_BIN_PATH": str(m.herdr.program)})
    for env in envs:
        done = m.coduck(m.folder, "herdr", "marks", "line", "one", 120, 0, env=env)
        assert (done.status, done.err) == (0, "")
        assert [shown for shown, _, _ in pieces(done.out)] == ["↳ 5 thread", "◆ 1 message"]
    assert m.herdr.taken() == []


@pytest.mark.parametrize(("columns", "used"), [("wide", "0"), ("120", "1.5"), ("", "0"), ("120", "x")])
def test_columns_and_used_that_are_no_whole_numbers_are_a_usage_error(m: Marks, columns: str, used: str):
    done = m.run("line", "one", columns, used)
    assert (done.status, done.out) == (2, "")


# Rule 537: what a status line reads to call line only for a session with something to show


def test_marks_json_holds_each_sessions_reviews_under_sessions(m: Marks):
    m.herdr.panes({"w1:p1": "one", "w1:p2": "idle"})
    m.listing.reviews = [review("1-a", "one", reasons=("commits",), since=hour(9)), review("2-b", "one", turn="agent", status="ready"), review("3-c", "elsewhere", turn="agent")]
    assert m.once().status == 0
    kept = json.loads(m.marks_file.read_text())
    assert set(kept) == {"link", "sessions", "carried"} and kept["link"] == f"http://localhost:{m.listing.port}"
    assert kept["sessions"]["one"] == [
        {"slot": "rv", "glyph": OPEN_GLYPH, "label": "1", "word": "commits", "url": f"{m.home}reviews/1-a"},
        {"slot": "rq", "glyph": READY_GLYPH, "label": "2", "word": None, "url": f"{m.home}reviews/2-b"},
    ]
    assert kept["sessions"]["elsewhere"] == [{"slot": "rq", "glyph": OPEN_GLYPH, "label": "3", "word": None, "url": f"{m.home}reviews/3-c"}]
    assert kept["sessions"].get("idle", []) == []
    assert isinstance(kept["carried"], dict)


# Rule 546: the isolation of every test leaves no variable of herdr's, so that a run inside herdr never reaches it


def test_the_isolation_leaves_no_herdr_variable(tmp_path: Path):
    assert sorted(name for name in os.environ if name.startswith("HERDR_")) == []
    if os.environ.get(INSIDE):
        return
    inside_herdr = {
        "HERDR_BIN_PATH": str(tmp_path / "real-herdr"),
        "HERDR_SOCKET_PATH": str(tmp_path / "herdr.sock"),
        "HERDR_WORKSPACE_ID": "w9",
        "HERDR_PANE_ID": "w9:p1",
        "HERDR_ANY": "x",
        INSIDE: "1",
    }
    node = f"{Path(__file__).relative_to(ROOT).as_posix()}::test_the_isolation_leaves_no_herdr_variable"
    child = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", node],
        cwd=ROOT,
        env=os.environ | inside_herdr,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=170,
        check=False,
    )
    assert child.returncode == 0, child.stdout[-3000:]
