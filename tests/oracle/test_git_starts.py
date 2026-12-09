"""Rules 423 to 429: how many git processes an operation starts, counted by the stand-in for git of
tests/gitstarts.py on the default repo and, for the lists, on 30 reviews and 100 issues. A server's starts are
counted on a server whose pusher's thread does not run, so that they are the route's alone."""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

import gitfixtures as g
import gitstarts as gs
import statefixtures as sf
from conftest import CoDuck, Server

ISSUE = "1-the-board-forgets-its-filter"
DEFAULT = sf.REVIEWED | {f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo")}
# The issues of the larger state, over open states and finished ones, and how many reviews it holds.
STATES = ("inbox", "todo", "in progress", "complete")
ISSUES = 100
REVIEWS = 30
HEX16 = re.compile(r"[0-9a-f]{16}")
# Seconds within which a poll of the server's watch or of coduck watch reads nothing again while the signal holds,
# rule 423, less what a loaded machine takes to ask.
HOLDS = 2.5


def large_files() -> dict[str, str]:
    """The files of a state of ISSUES issues of the product of the repos, the first of them DEFAULT's, and one project
    that holds ten of them."""
    issues = {f"issues/{n}-issue-number-{n}.md": sf.issue(f"Issue number {n}", state=STATES[n % len(STATES)]) for n in range(2, ISSUES + 1)}
    project = {"projects/1-the-first-ten.md": sf.project("The first ten", issues=[ISSUE, *(f"{n}-issue-number-{n}" for n in range(2, 11))])}
    return DEFAULT | issues | project


@dataclass
class Bench:
    """Reviews of the default repo, the first named name, and a server with the stand-in on its path whose pusher's
    thread does not run."""

    repo: g.Repo
    coduck: CoDuck
    starts: gs.Starts
    server: Server
    name: str
    note: Callable[[str], Path]
    store: Path

    def warm(self) -> None:
        """Reads what a page reads first, so that what the server keeps between requests is kept."""
        self.server.get("/api/feed").expect_ok()
        self.server.review(self.name)

    def during(self, request: Callable[[], object]) -> list[gs.Start]:
        return self.starts.during(self.server, request)

    def command(self, *args: object) -> list[gs.Start]:
        return self.starts.ok(self.coduck, self.repo.worktree, *args)

    def read(self) -> None:
        """Rule 428: a read that takes the catalog and nothing else, the state repository as a whole."""
        self.server.get("/api/state").expect_ok()


def opened(repo: g.Repo, coduck: CoDuck, note, branch: str | None = None) -> str:
    """Opens a review of the branch checked out in the repo's worktree, or of a new branch at the head of the
    fixture's branch, which the worktree then checks out, by the command without the stand-in."""
    if branch is not None:
        g.create_branch(repo.root, branch, g.BRANCH)
        g.switch(repo.worktree, branch)
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


def reviewed(server: Server, names: list[str]) -> None:
    """A write of the reviewer on each review, which records the head the branch has, so that none holds news for the
    reviewer."""
    for name in names:
        server.act_ok(name, "direct", "reply", thread="conversation", body="The reviewer reads the change.")


@pytest.fixture
def benches(repo, coduck, isolated, note, tmp_path, start_server):
    """Makes the bench of the default repo, with one review, or of the larger state, with REVIEWS reviews and ISSUES
    issues; the reviewer has written last on every review."""

    def make(large: bool = False) -> Bench:
        sf.seed(isolated, large_files() if large else DEFAULT)
        names = [opened(repo, coduck, note, None if n == 0 else f"topic-{n}") for n in range(REVIEWS if large else 1)]
        arranging = start_server()
        reviewed(arranging, names)
        arranging.stop()
        starts = gs.Starts(tmp_path)
        server = start_server(starts.env, gs.quiet_server())
        return Bench(repo, coduck, starts, server, names[0], note, sf.state_path(isolated))

    return make


def reply(bench: Bench) -> list[gs.Start]:
    return bench.command("review", "reply", "conversation", bench.note("The agent answers.\n"))


def ready(bench: Bench) -> list[gs.Start]:
    bench.server.post_all(bench.name, "approve").expect_ok()
    g.pushed(bench.repo.worktree)
    return bench.command("review", "ready")


def ready_named(bench: Bench) -> list[gs.Start]:
    """A ready on a review whose record names its remote already, which the author's reply recorded from the branch's
    upstream, so that the ready records none."""
    g.git(bench.repo.root, "config", f"branch.{g.BRANCH}.remote", "origin")
    g.git(bench.repo.root, "config", f"branch.{g.BRANCH}.merge", f"refs/heads/{g.BRANCH}")
    bench.coduck.ok(bench.repo.worktree, "review", "reply", "conversation", bench.note("Pushed."))
    return ready(bench)


def show(bench: Bench) -> list[gs.Start]:
    return bench.command("review", "show", "-u")


def view(bench: Bench) -> list[gs.Start]:
    bench.warm()
    return bench.during(lambda: bench.server.review(bench.name))


def listing(bench: Bench) -> list[gs.Start]:
    bench.warm()
    bench.server.reviews()
    return bench.during(bench.server.reviews)


def feed(bench: Bench) -> list[gs.Start]:
    bench.warm()
    return bench.during(lambda: bench.server.get("/api/feed").expect_ok())


def watch(bench: Bench) -> list[gs.Start]:
    bench.warm()
    bench.server.get("/api/state/watch").expect_ok()
    return bench.during(lambda: bench.server.get("/api/state/watch").expect_ok())


def wait_poll(bench: Bench) -> list[gs.Start]:
    """What a second of polls adds to a wait with nothing new since the version it is given: a wait of two seconds
    against one of one, each of which reads once more at its time limit, rule 423. That read at the limit is one read:
    beyond a wait that reads once and ends, it asks once each what that wait asked."""
    since = bench.coduck.version(bench.repo.worktree)
    runs = [bench.starts.command(bench.coduck, bench.repo.worktree, "review", "wait", "-s", since, "-t", limit) for limit in ("0", "1", "2")]
    assert [result.status for result, _ in runs] == [1, 1, 1], [result.err for result, _ in runs]
    (_, once), (_, shorter), (_, longer) = runs
    at_limit = gs.beyond(shorter, once)
    assert (at_limit != [], gs.beyond(at_limit, once), gs.repeated(at_limit)) == (True, [], {}), bench.starts.report("the read of coduck review wait at its time limit", at_limit)
    return gs.beyond(longer, shorter)


def route_reply(bench: Bench) -> list[gs.Start]:
    bench.warm()
    return bench.during(lambda: bench.server.act_ok(bench.name, "direct", "reply", thread="conversation", body="Eva answers the agent."))


def issue_comment(bench: Bench) -> list[gs.Start]:
    bench.warm()
    bench.server.comments("issues", ISSUE)
    return bench.during(lambda: bench.server.new_comment("issues", ISSUE, "Is the filter kept in the address?"))


def drafted(bench: Bench, drafts: int) -> None:
    """Drafts of the reviewer, each a new thread on its own line of the guide."""
    head = g.head(bench.repo.worktree)
    for line in range(1, drafts + 1):
        anchor = bench.server.anchor("doc.md", "new", (line, line), head)
        bench.server.act_ok(bench.name, "scratch", "thread", anchor=anchor, body=f"A draft on line {line}.")


def post_all(drafts: int) -> Callable[[Bench], list[gs.Start]]:
    def posted(bench: Bench) -> list[gs.Start]:
        drafted(bench, drafts)
        bench.warm()
        return bench.during(lambda: bench.server.post_all(bench.name, "comment", "The drafts.").expect_ok())

    return posted


def star(bench: Bench) -> list[gs.Start]:
    bench.warm()
    return bench.during(lambda: bench.server.put(f"/api/pins/stars/issues/{ISSUE}", {}).expect_ok())


def by_command(bench: Bench) -> None:
    bench.command("issue", "set", ISSUE, "state", "complete")


def by_route(bench: Bench) -> None:
    bench.server.put(f"/api/issues/{ISSUE}/state", {"value": "complete"}).expect_ok()


def first_read(write: Callable[[Bench], None]) -> Callable[[Bench], list[gs.Start]]:
    """Rule 428: what the first read after a write of main starts beyond what the same read started before it."""

    def counted(bench: Bench) -> list[gs.Start]:
        bench.warm()
        bench.read()
        before = bench.during(bench.read)
        write(bench)
        return gs.beyond(bench.during(bench.read), before)

    return counted


@dataclass(frozen=True)
class Row:
    """A row of rule 429's table: what is counted, its bound, how, and whether on the larger state."""

    what: str
    bound: int
    count: Callable[[Bench], list[gs.Start]]
    large: bool = False


ROWS = [
    Row("coduck review reply", 13, reply),
    Row("coduck review ready", 17, ready_named),
    Row("coduck review ready that records its remote", 21, ready),
    Row("coduck review show -u", 14, show),
    Row("the view of a review", 11, view),
    Row("/api/reviews with 1 review", 6, listing),
    Row("/api/reviews with 30 reviews and 100 issues", 6, listing, large=True),
    Row("/api/feed", 4, feed),
    Row("/api/feed with 30 reviews and 100 issues", 4, feed, large=True),
    Row("GET /api/state/watch with the signal unmoved", 0, watch),
    Row("a second of polls of coduck review wait with the signal unmoved", 0, wait_poll),
    Row("the route reply", 6, route_reply),
    Row("a comment on an issue", 9, issue_comment),
    Row("Post all of one draft", 8, post_all(1)),
    Row("Post all of nine drafts", 8, post_all(9)),
    Row("a star", 6, star),
    Row("the first read after a write of main, beyond the read before it", 3, first_read(by_command)),
]


@pytest.mark.parametrize("row", ROWS, ids=[row.what for row in ROWS])
def test_each_operation_starts_no_more_git_processes_than_its_bound(benches, row):
    """Rule 429."""
    bench = benches(row.large)

    found = row.count(bench)

    assert len(found) <= row.bound, bench.starts.report(row.what, found, row.bound)


def commit_of_drafts(bench: Bench) -> list[gs.Start]:
    """Post all of drafts that change nine files of the review, a new thread's log each and the record."""
    drafted(bench, 8)
    tip = g.commit_of(bench.store, g.review_ref(bench.name))
    found = bench.during(lambda: bench.server.post_all(bench.name, "comment", "Eight new threads.").expect_ok())
    changed = {path for path, blob in g.tree_files(bench.store, g.review_ref(bench.name)).items() if g.tree_files(bench.store, tip).get(path) != blob}
    assert len(changed) >= 9, f"Post all changed {sorted(changed)}"
    return found


WRITES = {
    "coduck review reply": reply,
    "the route reply": route_reply,
    "Post all of nine changed files": commit_of_drafts,
}


@pytest.mark.parametrize("write", WRITES.values(), ids=WRITES.keys())
def test_a_write_to_a_review_starts_four_git_processes_for_its_commit(benches, write):
    """Rule 427: hash-object, mktree, commit-tree and update-ref, one each, however many files the commit changes;
    nothing else writes an object or a ref."""
    bench = benches()

    found = gs.commit_starts(write(bench))

    assert gs.counted(found) == Counter(gs.COMMIT), bench.starts.report("the commit of the write", found, len(gs.COMMIT))


@pytest.mark.parametrize("write", [by_command, by_route], ids=["by a command", "by the server"])
def test_the_first_read_after_a_write_of_main_reads_only_what_the_write_changed(benches, write):
    """Rule 428: on ISSUES issues, the catalog after a move of main follows what the move changed, so the first read
    after it starts no more than three processes beyond the read before, as on the default repo."""
    bench = benches(large=True)

    found = first_read(write)(bench)

    assert len(found) <= 3, bench.starts.report("the first read after a write of main, beyond the read before it,", found, 3)


def test_the_listings_starts_do_not_grow_with_reviews_that_have_no_news(benches):
    """Rule 428: the listing reads each clone's branches once, and the times of a review's span only for one with news
    for its reviewer, so 30 reviews with none start no more than one."""
    bench = benches()
    one = listing(bench)
    names = [opened(bench.repo, bench.coduck, bench.note, f"topic-{n}") for n in range(1, REVIEWS)]
    reviewed(bench.server, names)

    thirty = listing(bench)

    assert len(thirty) <= len(one), bench.starts.report(f"the listing of 30 reviews, where one review took {len(one)},", thirty)


def opening(bench: Bench) -> tuple[tuple[object, ...], int]:
    g.create_branch(bench.repo.root, "topic-1", g.BRANCH)
    g.switch(bench.repo.worktree, "topic-1")
    return ("review", "new", bench.note(g.DESCRIPTION)), 0


def readying(bench: Bench) -> tuple[tuple[object, ...], int]:
    bench.server.post_all(bench.name, "approve").expect_ok()
    g.pushed(bench.repo.worktree)
    return ("review", "ready"), 0


# Each command whose facts are counted: what it takes after coduck, made ready for, and how it ends, a wait with
# nothing new with 1.
COMMANDS: dict[str, Callable[[Bench], tuple[tuple[object, ...], int]]] = {
    "open": opening,
    "reply": lambda bench: (("review", "reply", "conversation", bench.note("The agent answers.\n")), 0),
    "ready": readying,
    "show -u": lambda bench: (("review", "show", "-u"), 0),
    "wait": lambda bench: (("review", "wait", "-s", bench.coduck.version(bench.repo.worktree), "-t", "1"), 1),
}
# The options with which git config writes a setting; with none of them it reads.
WRITING = {"-" * 2 + option for option in ("replace-all", "unset-all", "unset", "add")}


def facts(starts: list[gs.Start]) -> list[gs.Start]:
    """Rule 425: the starts that ask git a fact of a repository or a folder: what rev-parse answers, and settings."""
    return [start for start in starts if start.command == "rev-parse" or (start.command == "config" and not WRITING & set(start.given))]


@pytest.mark.parametrize("command", COMMANDS.values(), ids=COMMANDS.keys())
def test_a_command_asks_git_each_fact_of_its_repositories_once(benches, command):
    """Rule 425: the environment variables git reads as naming a repository, that the state repository is bare, the
    shared git directory of a folder, whether git reads a repository at a path, each once a path, and the settings
    once for the command."""
    bench = benches()
    args, status = command(bench)

    result, found = bench.starts.command(bench.coduck, bench.repo.worktree, *args)

    assert result.status == status, result.err
    asked = facts(found)
    settings = [start for start in asked if start.command == "config" and Path(start.repository or "").resolve() == bench.store.resolve()]
    assert (gs.repeated(asked), len(settings) <= 1) == ({}, True), bench.starts.report(f"the facts that coduck {args[0]} {args[1]} asked", asked)


def poll_server(bench: Bench) -> list[gs.Start]:
    """The starts of the polls of the server's watch that end within HOLDS seconds of the last that read, of which
    there is one at least."""
    bench.warm()
    bench.server.get("/api/state/watch").expect_ok()
    read = time.monotonic()
    found: list[gs.Start] = []
    polls = 0
    while True:
        polled = bench.during(lambda: bench.server.get("/api/state/watch").expect_ok())
        if time.monotonic() - read > HOLDS:
            assert polls, f"no poll of the watch ended within {HOLDS} seconds of the one before"
            return found
        found += polled
        polls += 1
        time.sleep(0.1)


def poll_watch(bench: Bench) -> list[gs.Start]:
    """The starts of coduck watch, once it has read what it starts from and started nothing for half a second, over
    the next HOLDS seconds less that half."""
    mark = bench.starts.mark()
    proc = bench.coduck.spawn(bench.repo.worktree, "watch", env=bench.starts.env)
    deadline = time.monotonic() + 30
    seen, calm = 0, time.monotonic()
    while time.monotonic() - calm < 0.5 or not seen:
        assert time.monotonic() < deadline, "coduck watch started no git, or never stopped starting it, within 30 seconds"
        assert proc.poll() is None, f"coduck watch ended with {proc.returncode}"
        time.sleep(0.05)
        now = len(bench.starts.since(mark, proc.pid))
        if now != seen:
            seen, calm = now, time.monotonic()
    time.sleep(HOLDS - 0.5)
    found = bench.starts.since(mark, proc.pid)[seen:]
    proc.kill()
    proc.communicate()
    return found


POLLS = {
    "the server's watch": poll_server,
    "coduck review wait": wait_poll,
    "coduck watch": poll_watch,
}


@pytest.mark.parametrize("poll", POLLS.values(), ids=POLLS.keys())
def test_a_poll_with_the_signal_unmoved_starts_no_git(benches, poll):
    """Rule 423: the server's watch, coduck review wait and coduck watch read the signal, and do their git work only
    when it moved, or for a hand at their fallback, which comes after the polls counted here."""
    bench = benches()

    found = poll(bench)

    assert found == [], bench.starts.report("the polls with the signal unmoved", found, 0)


def signal_of(bench: Bench) -> str:
    """The signal of a change as the state folder holds it, rule 422."""
    return (bench.store.parent / "changed").read_text().strip()


def test_the_watch_answers_the_signal_and_starts_no_git_while_it_holds(benches):
    """Rule 424: the watch answers the signal beside its digests; while the signal holds it starts no git, and once
    another process's write moved it, the next poll answers the new signal and the moved digests at once."""
    bench = benches()
    bench.warm()
    first = bench.server.get("/api/state/watch").expect_ok().json
    on_file = signal_of(bench)
    holding = bench.during(lambda: bench.server.get("/api/state/watch").expect_ok())
    held = bench.server.get("/api/state/watch").expect_ok().json
    bench.coduck.ok(bench.repo.worktree, "review", "reply", "conversation", bench.note("The agent answers.\n"))

    moved = bench.server.get("/api/state/watch").expect_ok().json

    assert (first.get("signal"), bool(HEX16.fullmatch(on_file))) == (on_file, True), first
    assert held == first
    assert holding == [], bench.starts.report("a poll of the watch while the signal holds", holding, 0)
    assert (moved["signal"], moved["signal"] != on_file, moved["reviews"] != first["reviews"]) == (signal_of(bench), True, True)
