"""Rules 421 to 425: the signal of a change, `changed` in the state folder, one line of sixteen hex digits that every
write of CoDuck writes anew once its ref, the drafts or the pins moved, and that every write route answers beside
what it answered before; `wait` and `watch` follow it, so that another process's write wakes a wait within half a
second and is printed by a watch within a second, while a ref moved by hand, which moves no signal, is found by their
fallbacks and by the server's watch within its own; and a setting changed in the user's configuration reaches the
server's next request."""

from __future__ import annotations

import http.client
import json
import os
import select
import signal
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

import gitfixtures as g
import gitstarts as gs
import latencyfixtures as lf
import statefixtures as sf
import system
from conftest import (
    AGENT,
    CLIUSER,
    CoDuck,
    Response,
    Server,
    answered,
    environment,
    git_config,
)

ISSUE, PROJECT, PAGE = "2-split-the-parser", "1-the-feed", "2-coducks-page"
FILES = sf.REVIEWED | {
    f"products/{PAGE}.md": sf.product("CoDuck's page"),
    f"projects/{PROJECT}.md": sf.project("The feed", issues=[ISSUE]),
    f"issues/{ISSUE}.md": sf.issue("Split the parser", state="todo", labels=["core"]),
}
WATCHER = "backlog-session"
SPEC = {"name": "Parser", "python": "3.12", "requirements": []}
VIEW = {"name": "Core", "page": "issues", "query": "labels=core"}
# The seconds a process must start no git after a look before a test writes, so that the write lands just after the
# look and a poll of the old pace, two seconds for wait and one for watch, would take most of that pace to see it.
QUIET = 0.2
# Rule 423: a wait reads the signal every quarter of a second, so it wakes within half a second of a write, here with
# the slack a loaded machine needs; a wait that polls every two seconds takes about 1.8 after a look.
WAKE = 1.0
# Rule 420: a watch prints another process's write within a second, here with the slack a loaded machine needs; one
# that lists its refs only at its fallback of three seconds takes about 2.8 after a look.
PRINT = 2.0
# Rule 423: the fallbacks that find a ref moved by hand, by reader, and the slack a loaded machine needs over each.
FALLBACKS = {"server": 3, "wait": 2, "watch": 3}
SLACK = 3


def signal_now(isolated) -> str | None:
    return lf.signal_of(isolated.state)


@dataclass(frozen=True)
class Opened:
    """A review opened by the command, its server, and the state repository with a project and an issue."""

    repo: g.Repo
    server: Server
    store: Path
    name: str

    @property
    def at(self) -> str:
        return self.server.at(self.name)


@pytest.fixture
def opened(repo, coduck, start_server, isolated, note) -> Opened:
    sf.seed(isolated, FILES)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    return Opened(repo, start_server(), sf.state_path(isolated), name)


def drafted(o: Opened) -> dict:
    return {"draft": o.server.act_ok(o.name, "scratch", "reply", thread="conversation", body="Eva drafts a reply.").json["id"]}


def noted(o: Opened) -> dict:
    return {"note": o.server.post(f"{o.at}/notes", {"text": "Landed in the release."}).expect_ok().json["note"]}


def specified(o: Opened) -> dict:
    return {"spec": o.server.post(f"{o.at}/specs", SPEC).expect_ok().json["spec"]}


def based(o: Opened) -> dict:
    g.create_branch(o.repo.root, "other", "main")
    return {}


def moved(o: Opened) -> dict:
    """Moves the review's branch past its recorded head, and answers the recorded span and base the page showed."""
    record = g.read_review(o.store, o.name).review
    g.commit_files(o.repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth item")
    return {"over": {"head": record["head"], "mergeBase": record["mergeBase"], "base": record["base"]}}


def renamed(o: Opened) -> dict:
    """The review as one named before 1.5.0, the one kind of review whose product a write changes."""
    return {"review": g.named_before(o.store, o.name)}


def pinned(o: Opened) -> dict:
    o.server.put(f"/api/pins/{PROJECT}", {}).expect_ok()
    return {}


def viewed(o: Opened) -> dict:
    o.server.post("/api/pins/views", VIEW).expect_ok()
    return {}


def starred(o: Opened) -> dict:
    o.server.put(f"/api/pins/stars/issues/{ISSUE}", {}).expect_ok()
    return {}


def uploaded(o: Opened) -> Response:
    """Attaches a file to the issue through the upload route, its bytes as they are."""
    conn = http.client.HTTPConnection("127.0.0.1", o.server.port, timeout=30)
    try:
        data = b"Notes on the parser.\n"
        conn.putrequest("POST", f"/api/issues/{ISSUE}/assets?name=notes.txt", skip_host=True, skip_accept_encoding=True)
        conn.putheader("Host", f"127.0.0.1:{o.server.port}")
        conn.putheader("X-Coduck", "1")
        conn.putheader("Content-Type", "text/plain")
        conn.putheader("Content-Length", str(len(data)))
        conn.endheaders(data)
        found = conn.getresponse()
        return answered("POST", found.status, found.read(), dict(found.getheaders()))
    finally:
        conn.close()


# Every write route of the server, rule 421: whose version its answer gives (that of the review, of main or of the
# issue's comments, or none), what the write needs first, and the write.
Write = Callable[[Opened, dict], Response]
ROUTES: dict[str, tuple[str | None, Callable[[Opened], dict] | None, Write]] = {
    "a reply": ("review", None, lambda o, f: o.server.act(o.name, "direct", "reply", thread="conversation", body="Eva answers.")),
    "a draft": (None, None, lambda o, f: o.server.act(o.name, "scratch", "reply", thread="conversation", body="Eva drafts a reply.")),
    "a draft changed": (None, drafted, lambda o, f: o.server.put(f"{o.at}/drafts/{f['draft']}", {"kind": "reply", "thread": "conversation", "body": "Eva drafts it again."})),
    "a draft dropped": (None, drafted, lambda o, f: o.server.delete(f"{o.at}/drafts/{f['draft']}")),
    "Post all": ("review", drafted, lambda o, f: o.server.post_all(o.name, "comment")),
    "done": ("review", None, lambda o, f: o.server.done(o.name)),
    "a note": ("review", None, lambda o, f: o.server.post(f"{o.at}/notes", {"text": "Landed in the release."})),
    "a note changed": ("review", noted, lambda o, f: o.server.put(f"{o.at}/notes/{f['note']}", {"text": "Landed in the next release."})),
    "a note removed": ("review", noted, lambda o, f: o.server.delete(f"{o.at}/notes/{f['note']}")),
    "a run specification": ("review", None, lambda o, f: o.server.post(f"{o.at}/specs", SPEC)),
    "a run specification changed": ("review", specified, lambda o, f: o.server.put(f"{o.at}/specs/{f['spec']}", SPEC | {"python": "3.13"})),
    "a run specification removed": ("review", specified, lambda o, f: o.server.delete(f"{o.at}/specs/{f['spec']}")),
    "a base": ("review", based, lambda o, f: o.server.post(f"{o.at}/base", {"base": "other"})),
    "a head": ("review", moved, lambda o, f: o.server.post(f"{o.at}/head", {"over": f["over"]})),
    "labels": ("review", None, lambda o, f: o.server.labels(o.name, add=["page"])),
    "a product": ("review", renamed, lambda o, f: o.server.product(f["review"], PAGE)),
    "an issue": ("main", None, lambda o, f: o.server.post("/api/issues", {"title": "Count the rows", "product": "1-coduck"})),
    "a title": ("main", None, lambda o, f: o.server.put(f"/api/issues/{ISSUE}/title", {"value": "Split the parser at headings"})),
    "a list": ("main", None, lambda o, f: o.server.post(f"/api/issues/{ISSUE}/labels", {"add": ["page"]})),
    "many changes": ("main", None, lambda o, f: o.server.changes([sf.set_change("issue", ISSUE, "state", "paused")])),
    "an attach": ("main", None, lambda o, f: uploaded(o)),
    "a comment": ("comments", None, lambda o, f: o.server.comment("issues", ISSUE, "thread", body="Does the parser split at every heading?")),
    "a pin": (None, None, lambda o, f: o.server.put(f"/api/pins/{PROJECT}", {})),
    "an unpin": (None, pinned, lambda o, f: o.server.delete(f"/api/pins/{PROJECT}")),
    "a view": (None, None, lambda o, f: o.server.post("/api/pins/views", VIEW)),
    "a view renamed": (None, viewed, lambda o, f: o.server.put("/api/pins/views/Core", {"name": "The core"})),
    "a view unpinned": (None, viewed, lambda o, f: o.server.delete("/api/pins/views/Core")),
    "a star": (None, None, lambda o, f: o.server.put(f"/api/pins/stars/issues/{ISSUE}", {})),
    "a star taken away": (None, starred, lambda o, f: o.server.delete(f"/api/pins/stars/issues/{ISSUE}")),
}


def version_of(o: Opened, of: str, fields: dict) -> str:
    """The version of the ref the write answers for: the review's, under the name it has by then, main's or the
    issue's comments'."""
    ref = {"review": g.review_ref(fields.get("review", o.name)), "main": sf.MAIN, "comments": sf.comments_ref("issues", ISSUE)}[of]
    return g.version_of(o.store, ref)


@pytest.mark.parametrize("route", ROUTES.values(), ids=ROUTES.keys())
def test_a_write_answers_its_version_and_the_new_signal(route, opened, isolated):
    versioned, needs, write = route
    fields = needs(opened) if needs is not None else {}
    before = signal_now(isolated)

    answer = write(opened, fields)
    after = signal_now(isolated)

    assert answer.ok, answer.body
    assert after is not None and after != before
    assert answer.signal == after
    if versioned is not None:
        assert answer.json["version"] == version_of(opened, versioned, fields)


@dataclass(frozen=True)
class Writing:
    """What a command's write needs: the repo, the runner, a note, the test's folder and the state home."""

    repo: g.Repo
    coduck: CoDuck
    note: Callable[[str], Path]
    folder: Path

    def review(self) -> Path:
        """Opens a review of the repo's branch, and answers the worktree the review's commands run in."""
        self.coduck.opened(self.coduck(self.repo.worktree, "review", "new", self.note(g.DESCRIPTION)))
        return self.repo.worktree


def with_base(w: Writing) -> tuple[Path, list[object]]:
    worktree = w.review()
    g.create_branch(w.repo.root, "other", "main")
    return worktree, ["review", "set", "base", "other"]


# Every kind of write of a command, rule 422, each with whether the state repository has a remote, and the folder the
# command runs in with its arguments; the server's writes are those of the routes above.
COMMANDS: dict[str, tuple[bool, Callable[[Writing], tuple[Path, list[object]]]]] = {
    "an open": (True, lambda w: (w.repo.worktree, ["review", "new", w.note(g.DESCRIPTION)])),
    "a reply": (True, lambda w: (w.review(), ["review", "reply", "conversation", w.note("The agent answers.")])),
    "a reply, with no remote": (False, lambda w: (w.review(), ["review", "reply", "conversation", w.note("The agent answers.")])),
    "a comment on lines": (True, lambda w: (w.review(), ["review", "comment", "calc.py:13", w.note("Is the mean of nothing an error?")])),
    "a message for the reviewer": (True, lambda w: (w.review(), ["review", "reply", "-w", "conversation", w.note("Posted for the reviewer.")])),
    "a note": (True, lambda w: (w.review(), ["review", "note", "add", w.note("Landed in the release.")])),
    "labels": (True, lambda w: (w.review(), ["review", "add", "labels", "page"])),
    "a description": (True, lambda w: (w.review(), ["review", "text", w.note("# Edit the guide\n\nThe guide alone.\n")])),
    "a base": (True, with_base),
    "done": (True, lambda w: (w.review(), ["review", "done"])),
    "an issue": (True, lambda w: (w.folder, ["issue", "new", "-p", "1", "-t", "Count the rows"])),
    "an issue, with no remote": (False, lambda w: (w.folder, ["issue", "new", "-p", "1", "-t", "Count the rows"])),
    "a state": (True, lambda w: (w.folder, ["issue", "set", "2", "state", "paused"])),
    "a list": (True, lambda w: (w.folder, ["issue", "add", "2", "labels", "page"])),
    "a text": (True, lambda w: (w.folder, ["issue", "text", "2", w.note("Split at every heading of level one.\n")])),
    "a comment on an issue": (True, lambda w: (w.folder, ["issue", "comment", "2", w.note("Does the parser split at every heading?")])),
    "an attach": (True, lambda w: (w.folder, ["issue", "attach", "2", w.note("Notes on the parser.\n")])),
}


@pytest.mark.parametrize("case", COMMANDS.values(), ids=COMMANDS.keys())
def test_every_write_moves_the_signal(case, repo, coduck, isolated, note, tmp_path):
    remote, write = case
    sf.seed(isolated, FILES, remote=remote)
    cwd, args = write(Writing(repo, coduck, note, tmp_path))
    before = signal_now(isolated)

    coduck.ok(cwd, *args)
    after = signal_now(isolated)

    assert after is not None and after != before


def test_a_drafts_write_moves_the_signal(opened, isolated):
    o = opened
    found = []

    def kept() -> None:
        watched = o.server.get("/api/state/watch")
        assert watched.status == 200, watched.body
        found.append((signal_now(isolated), watched.json["signal"]))

    # The push of the server's start moves the signal too, rule 422, as it records what the remote accepted.
    o.server.settled()
    kept()
    draft = o.server.act_ok(o.name, "scratch", "reply", thread="conversation", body="Eva drafts a reply.").json["id"]
    kept()
    o.server.put(f"{o.at}/drafts/{draft}", {"kind": "reply", "thread": "conversation", "body": "Eva drafts it again."}).expect_ok()
    kept()
    o.server.delete(f"{o.at}/drafts/{draft}").expect_ok()
    kept()
    refused = o.server.delete(f"{o.at}/drafts/{draft}")
    kept()

    signals = [held for held, _ in found]
    assert refused.status == 404, refused.body
    assert [watched for _, watched in found] == signals
    assert None not in signals[1:]
    # Each drafts write moves the signal, and a refused one, which writes nothing, leaves it.
    assert len(set(signals[:4])) == 4
    assert signals[4] == signals[3]


def ending(proc: subprocess.Popen, timeout: float) -> float:
    """The time.monotonic() at which the process ended, within the timeout."""
    deadline = time.monotonic() + timeout
    while proc.poll() is None:
        assert time.monotonic() < deadline, f"the process did not end within {timeout} seconds"
        time.sleep(0.005)
    return time.monotonic()


def test_wait_wakes_within_half_a_second_of_another_processs_write(repo, coduck, server, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    version = coduck.version(repo.worktree)
    log = gs.Starts(tmp_path)
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-s", version, "-t", "60", env=log.env)
    lf.settled(log, waiting.pid, QUIET)

    server.act_ok(name, "direct", "reply", thread="conversation", body="Eva answers at once.")
    written = time.monotonic()
    woke = ending(waiting, 30)
    out, err = waiting.communicate()

    assert waiting.returncode == 0, err
    assert "Eva answers at once." in out
    assert woke - written < WAKE


class Watching:
    """A watch in a process group of its own, whose lines are read one at a time and never without a bound."""

    def __init__(self, coduck: CoDuck, cwd: Path, env: dict[str, str | None]) -> None:
        self.proc = subprocess.Popen(coduck.command("-n", WATCHER, "watch"), cwd=cwd, env=environment(env), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        self.buffer = b""

    @property
    def pid(self) -> int:
        return self.proc.pid

    def line(self, timeout: float) -> tuple[dict, float]:
        """The next line printed, and the time.monotonic() at which it came."""
        assert self.proc.stdout is not None
        deadline = time.monotonic() + timeout
        while b"\n" not in self.buffer:
            left = deadline - time.monotonic()
            assert left > 0, f"the watch printed no line within {timeout} seconds"
            ready, _, _ = select.select([self.proc.stdout], [], [], left)
            if ready:
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                assert chunk, "the watch ended"
                self.buffer += chunk
        came = time.monotonic()
        text, _, self.buffer = self.buffer.partition(b"\n")
        return json.loads(text), came

    def stop(self) -> None:
        for number in (signal.SIGINT, signal.SIGKILL):
            try:
                os.killpg(self.proc.pid, number)
                self.proc.wait(timeout=10)
                break
            except ProcessLookupError:
                break
            except subprocess.TimeoutExpired:
                continue
        self.proc.communicate()
        deadline = time.monotonic() + 10
        while system.group_members(self.proc.pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert system.group_members(self.proc.pid) == []


def test_watch_prints_another_processs_write_within_a_second(server, coduck, isolated, tmp_path):
    sf.seed(isolated, FILES)
    log = gs.Starts(tmp_path)
    watching = Watching(coduck, tmp_path, log.env)
    try:
        lf.settled(log, watching.pid, QUIET)
        thread = server.new_comment("issues", ISSUE, "Does the parser split at every heading?")
        written = time.monotonic()
        printed, came = watching.line(30)
    finally:
        watching.stop()

    assert (printed["kind"], printed["name"], printed["event"], printed["thread"]) == ("issue", ISSUE, "comment", thread)
    assert came - written < PRINT


def by_hand(store: Path, ref: str, files: dict[str, str] | None = None) -> str:
    """A commit on the ref made by another program, as one git would: the files given in place of theirs, or the
    tree it holds; it moves no signal, since no CoDuck makes it."""
    old = g.commit_of(store, ref)
    tree = g.commit_info(store, old).tree if files is None else sf.tree_of(store, sf.with_files(store, sf.entries_at(store, old), files))
    commit = g.git(store, "commit-tree", tree, "-p", old, input="Moved by hand\n").strip()
    g.git(store, "update-ref", ref, commit, old)
    return commit


@pytest.mark.parametrize("reader", FALLBACKS)
def test_a_ref_moved_by_hand_is_seen_by_the_fallback(reader, repo, coduck, start_server, isolated, note, tmp_path):
    # With no remote, no outcome of a push moves what the server's watch answers, so the fallback alone can see the move.
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    bound = FALLBACKS[reader] + SLACK
    log = gs.Starts(tmp_path)
    before = signal_now(isolated)
    if reader == "server":
        server = start_server()
        server.put(f"/api/issues/{ISSUE}/title", {"value": "Split the parser at headings"}).expect_ok()
        signalled = signal_now(isolated)
        seen = server.get("/api/state/watch").json["version"]
        by_hand(store, sf.MAIN, {f"issues/{ISSUE}.md": sf.issue("Split the parser", state="paused", labels=["core"])})
        moved = time.monotonic()
        while (found := server.get("/api/state/watch").json["version"]) == seen and time.monotonic() - moved < bound:
            time.sleep(0.05)
        took = time.monotonic() - moved
        assert found != seen, f"the server's watch did not see main moved by hand within {bound} seconds"
    elif reader == "wait":
        name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
        before = signal_now(isolated)
        coduck.ok(repo.worktree, "review", "note", "add", note("Landed in the release."))
        signalled = signal_now(isolated)
        waiting = coduck.spawn(repo.worktree, "review", "wait", "-s", coduck.version(repo.worktree), "-t", "60", env=log.env)
        lf.settled(log, waiting.pid, QUIET)
        by_hand(store, g.review_ref(name))
        moved = time.monotonic()
        took = ending(waiting, 30) - moved
        out, err = waiting.communicate()
        assert (waiting.returncode, "Moved by hand" in out) == (0, True), err
    else:
        coduck.ok(tmp_path, "issue", "set", "2", "state", "in progress")
        signalled = signal_now(isolated)
        watching = Watching(coduck, tmp_path, log.env)
        try:
            lf.settled(log, watching.pid, QUIET)
            by_hand(store, sf.MAIN, {f"issues/{ISSUE}.md": sf.issue("Split the parser", state="paused", labels=["core"])})
            moved = time.monotonic()
            printed, came = watching.line(30)
        finally:
            watching.stop()
        took = came - moved
        assert (printed["kind"], printed["name"], printed["state"], printed["by"]) == ("issue", ISSUE, "paused", "Oracle Agent")

    # The CoDuck write before moved the signal, and the move by hand did not, so its fallback saw it.
    assert signalled is not None and signalled != before
    assert signal_now(isolated) == signalled
    assert took < bound


def test_a_setting_changed_in_the_users_configuration_reaches_the_next_request(repo, coduck, start_server, isolated, note, tmp_path):
    user = tmp_path / "user.gitconfig"
    user.write_text("[coduck]\n\twebuser = First Reviewer\n")
    env = {"GIT_CONFIG_GLOBAL": str(user)} | git_config({CLIUSER: AGENT})
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION), env=env))
    server = start_server(env)
    shown = [server.review(name)["reviewer"]]
    server.act_ok(name, "direct", "reply", thread="conversation", body="Before the change.")

    user.write_text("[coduck]\n\twebuser = Second Reviewer\n")
    shown.append(server.review(name)["reviewer"])
    server.act_ok(name, "direct", "reply", thread="conversation", body="After the change.")
    store = sf.state_path(isolated)
    said = [(event["author"], event["body"]) for event in g.read_review(store, name).threads["conversation"] if event["type"] == "message"]

    assert shown == ["First Reviewer", "Second Reviewer"]
    assert said == [("First Reviewer", "Before the change."), ("Second Reviewer", "After the change.")]
