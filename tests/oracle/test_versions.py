"""Rules 352, 353 and 358 on one instance: a version names a state of a ref for what orders and wakes alone, the action
id of its newest commit, or that commit's id where it carries none, and every route and command that takes a version
takes both; a thread on a review's description and a comment on lines of an issue's text name the blob of the text
they were written on and follow their lines from it as the text changes, a new one is refused on a text the thing
never had and on a commit; and a message carries an id made once, by which an apply names it, while a message of before
is named by its place as before. Then the same, and rules 394 and 395, through a replay, which builds the commits of
this instance's writes again on what another instance made: a version keeps naming its write, an anchor on a text
follows its lines through the text the replay merged, an id made once is found again, and the drafts, wait and watch go
by versions, so that nothing is kept by the hash of a commit the remote has not taken."""

import json
import os
import re
import select
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlencode

import pytest

import entryfixtures as ef
import gitfixtures as g
import gitstarts as gs
import logfixtures as lf
import statefixtures as sf
import syncfixtures as sy
from conftest import AGENT, REVIEWER
from logfixtures import Bench, action_of

ACTION_ID = re.compile(r"[0-9a-f]{32}")
MESSAGE_ID = re.compile(r"[0-9a-f]{8}")
ISSUE = "3-the-wait-gives-up"
ISSUE_PATH = f"issues/{ISSUE}.md"
TEXT = "The wait gives up after two minutes.\nA slow runner needs more.\n\nIt should wait as long as the page does."
ISSUE_FILE = sf.issue("The wait gives up", state="todo", text=TEXT)
COMMENTS = sf.comments_ref("issues", ISSUE)
TROUBLESHOOTING = (21, 22)
SUGGESTION = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"
UNKNOWN = "0" * 32


def opened(repo, coduck, note) -> str:
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


def with_the_issue(isolated):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {ISSUE_PATH: ISSUE_FILE})
    return store


def thread_id(result) -> str:
    """The thread a command's last line names."""
    assert result.status == 0, result.err
    found = re.search(r"thread ([0-9a-f]{8})", result.out)
    assert found is not None, result.out
    return found[1]


def blob_of(store, text: str) -> str:
    return g.git(store, "hash-object", "-" * 2 + "stdin", input=text).strip()


def threads_of(view: dict) -> dict[str, dict]:
    return {thread["id"]: thread for thread in view["threads"]}


def test_show_wait_and_the_page_name_a_version_by_its_action(repo, coduck, server, isolated, note, tmp_path):
    store = with_the_issue(isolated)
    name = opened(repo, coduck, note)
    ref = g.review_ref(name)
    opening = g.version_of(store, g.history(store, ref)[-1])
    before = coduck.version(repo.worktree)
    replied = server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.").json
    after = g.version_of(store, ref)

    shown = coduck.version(repo.worktree)
    as_json = json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)
    woke = coduck(repo.worktree, "review", "wait", "-s", before, "-t", "10")
    idle = coduck(repo.worktree, "review", "wait", "-s", after, "-t", "1")
    view = server.review(name)
    version = server.get(f"/api/reviews/{name}/version").expect_ok().json
    entry = server.entry(name)
    coduck.ok(tmp_path, "product", "new", "-t", "The page")
    main = server.get("/api/state/version").expect_ok().json["version"]
    server.new_comment("issues", ISSUE, "Does the wait give up too soon?")
    comments = server.comments("issues", ISSUE)

    assert [ACTION_ID.fullmatch(v) is not None for v in (opening, before, after, main, comments["version"])] == [True] * 5
    assert (before, after != before, after != g.commit_of(store, ref)) == (opening, True, True)
    assert (shown, as_json["version"], replied["version"], view["version"], version["version"], entry["version"]) == (after,) * 6
    assert (view["opening"], version["opening"], entry["opening"]) == (opening,) * 3
    assert (woke.status, woke.out.split("\n")[0]) == (0, f"reply by {REVIEWER}")
    assert (idle.status, idle.out, idle.err) == (1, "", f"no news on review {name} since {after}\n")
    assert (main, main != sf.main(store)) == (g.version_of(store, sf.MAIN), True)
    assert (comments["version"], comments["main"]) == (g.version_of(store, COMMENTS), main)


def test_a_commit_of_before_names_its_version_by_its_hash(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    by_hand = g.rewrite_review(store, name, g.read_review(store, name).review)
    on_main = sf.hand_commit(store, {ISSUE_PATH: ISSUE_FILE}, when=None)
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    old = g.as_format_8(store, coduck.opened(coduck(second, "review", "new", note("# Add an unrelated file\n"))), repo.git_dir)
    first = g.history(store, g.review_ref(old))[-1]

    shown = coduck.version(repo.worktree)
    view = server.review(name)
    main = server.get("/api/state/version").expect_ok().json["version"]
    idle = coduck(repo.worktree, "review", "wait", "-s", by_hand, "-t", "1")
    server.act_ok(name, "direct", "reply", thread="conversation", body="Seen.")
    woke = coduck(repo.worktree, "review", "wait", "-s", by_hand, "-t", "10")
    seen = server.get(f"/api/reviews/{name}?seenVersion={by_hand}").expect_ok().json
    migrated = coduck(tmp_path, "state", "migrate")
    of_the_old = server.entry(old)

    assert (shown, view["version"], main) == (by_hand, by_hand, on_main)
    assert (idle.status, idle.err) == (1, f"no news on review {name} since {by_hand}\n")
    assert (woke.status, woke.out.split("\n")[0]) == (0, f"reply by {REVIEWER}")
    assert threads_of(seen)["conversation"]["newEvents"] == 1
    # The opening of a review of before carries no action id, and the migration's own commit carries one.
    assert migrated.status == 0, migrated.err
    assert (of_the_old["opening"], of_the_old["version"]) == (first, g.version_of(store, g.review_ref(old)))
    assert ACTION_ID.fullmatch(of_the_old["version"]) is not None


def test_every_route_and_command_that_takes_a_version_takes_an_action_id(repo, coduck, server, isolated, note, tmp_path):
    store = with_the_issue(isolated)
    name = opened(repo, coduck, note)
    ref = g.review_ref(name)
    first = g.version_of(store, ref)
    tid = thread_id(coduck(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?")))
    seen = server.get(f"/api/reviews/{name}/version").expect_ok().json
    server.act_ok(name, "direct", "reply", thread=tid, body="Yes, refuse it.")
    server.act_ok(name, "direct", "resolve", thread=tid)
    asked = thread_id(coduck(tmp_path, "issue", "comment", "3", note("Is two minutes enough?")))
    issue_seen = g.version_of(store, COMMENTS)
    server.comment("issues", ISSUE, "reply", thread=asked, body="Not for a slow runner.").expect_ok()
    server.comment("issues", ISSUE, "resolve", thread=asked).expect_ok()
    anchor = {"path": "calc.py", "side": "new", "startLine": 13, "endLine": 13, "commit": g.head(repo.worktree)}
    state = {"head": seen["head"], "mergeBase": seen["mergeBase"]}

    newer = server.get(f"/api/reviews/{name}?seenVersion={seen['version']}").expect_ok().json
    news = [server.get(f"/api/reviews/{name}/news?seenVersion={version}&seenHead={seen['head']}") for version in (first, seen["version"])]
    placed = server.get(f"/api/reviews/{name}/place?{urlencode(anchor | state | {'version': seen['version']})}")
    waited = coduck(repo.worktree, "review", "wait", "-s", seen["version"], "-t", "10")
    issue_waited = coduck(tmp_path, "issue", "wait", "-s", issue_seen, "-t", "10", "3")
    unanswered = json.loads(coduck.ok(repo.worktree, "review", "show", "-u", "-j").out)["threads"]
    issue_unanswered = json.loads(coduck.ok(tmp_path, "issue", "show", "-u", "-j", "3").out)["threads"]
    refused = [coduck(repo.worktree, "review", "wait", "-s", UNKNOWN, "-t", "0"), coduck(tmp_path, "issue", "wait", "-s", UNKNOWN, "-t", "0", "3")]
    unplaced = server.get(f"/api/reviews/{name}/place?{urlencode(anchor | state | {'version': UNKNOWN})}")

    assert [ACTION_ID.fullmatch(v) is not None for v in (first, seen["version"], issue_seen)] == [True] * 3
    assert threads_of(newer)[tid]["newEvents"] == 2
    assert [(answer.status, answer.json) for answer in news] == [(200, {"commits": 0, "actions": 1}), (200, {"commits": 0, "actions": 0})]
    assert (placed.status, placed.json["position"]) == (200, {"startLine": 13, "endLine": 13})
    assert (waited.status, issue_waited.status) == (0, 0), waited.err + issue_waited.err
    assert [(t["id"], t.get("answered")) for t in unanswered if t["id"] == tid] == [(tid, True)]
    assert [(t["id"], t.get("answered")) for t in issue_unanswered] == [(asked, True)]
    assert [sf.outcome(r) for r in refused] == [
        (1, "", f"coduck: {UNKNOWN} is no version of review {name}; show prints the current one\n"),
        (1, "", f"coduck: {UNKNOWN} is no version of the comments on issue {ISSUE}; comments prints the current one\n"),
    ]
    assert (unplaced.status, unplaced.json["error"]) == (400, f"{UNKNOWN} is no version of the review")


def test_a_thread_on_the_description_names_the_blob_of_its_text_and_follows_its_lines(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    blob = server.review(name)["descriptionBlob"]
    tid = server.new_thread(name, path=None, side="new", lines=(3, 4), blob=blob, body="Say what the troubleshooting covers.")
    opening = g.read_review(store, name).threads[tid][0]
    longer = g.DESCRIPTION.replace("\n\n", "\n\nWhy now: the guide was out of date.\n\n", 1)
    shorter = f"# {g.TITLE}\n\nThe notes gain a fourth item.\n"

    server.act_ok(name, "direct", "describe", text=longer)
    moved = server.thread(name, tid)
    server.act_ok(name, "direct", "describe", text=shorter)
    gone = server.thread(name, tid)

    assert blob == blob_of(store, g.DESCRIPTION)
    assert (opening["anchor"], opening["lines"]) == ({"side": "new", "startLine": 3, "endLine": 4, "blob": blob}, ["The guide gains a section on troubleshooting, and the", "calculator a mean."])
    assert server.review(name)["descriptionBlob"] == blob_of(store, shorter)
    assert (moved["position"], moved["outdated"]) == ({"startLine": 5, "endLine": 6}, False)
    assert (gone["position"], gone["outdated"]) == (None, True)


def test_a_comment_on_an_issues_text_names_the_blob_of_its_text_and_follows_its_lines(coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.seed(isolated, sf.REVIEWED | {ISSUE_PATH: ISSUE_FILE})
    blob = server.comments("issues", ISSUE)["blob"]
    on_lines = server.new_comment("issues", ISSUE, "Is two minutes enough?", anchor={"startLine": 7, "endLine": 8, "blob": blob})
    by_command = thread_id(coduck(tmp_path, "issue", "comment", "-l", "10", "3", note("As long as the page waits.")))
    opening = {tid: events[0] for tid, events in sf.comment_threads(store, "issues", ISSUE).items()}
    longer = ISSUE_FILE.replace(TEXT, f"Seen on the slow runner.\n\n{TEXT}")

    sf.hand_commit(store, {ISSUE_PATH: longer}, when=None)
    moved = threads_of(server.comments("issues", ISSUE))
    sf.hand_commit(store, {ISSUE_PATH: ISSUE_FILE.replace(TEXT, "It should wait as long as the page does.")}, when=None)
    gone = threads_of(server.comments("issues", ISSUE))

    assert blob == blob_of(store, ISSUE_FILE)
    assert {tid: (event["anchor"], event["lines"]) for tid, event in opening.items()} == {
        on_lines: ({"path": ISSUE_PATH, "side": "new", "startLine": 7, "endLine": 8, "blob": blob}, TEXT.split("\n")[:2]),
        by_command: ({"path": ISSUE_PATH, "side": "new", "startLine": 10, "endLine": 10, "blob": blob}, ["It should wait as long as the page does."]),
    }
    assert server.comments("issues", ISSUE)["blob"] == blob_of(store, sf.file_at(store, ISSUE_PATH))
    assert [(moved[tid]["position"], moved[tid]["outdated"]) for tid in (on_lines, by_command)] == [({"startLine": 9, "endLine": 10}, False), ({"startLine": 12, "endLine": 12}, False)]
    assert [(gone[tid]["position"], gone[tid]["outdated"]) for tid in (on_lines, by_command)] == [(None, True), ({"startLine": 7, "endLine": 7}, False)]


def test_an_anchor_on_a_text_the_thing_never_had_is_refused(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    sf.hand_commit(store, {ISSUE_PATH: ISSUE_FILE})
    ref = g.review_ref(name)
    stranger = g.hash_text(store, "A text this review never had.\n")
    of_main = g.hash_text(store, ISSUE_FILE)
    before = (g.commit_of(store, ref), sf.comment_tip(store, "issues", ISSUE))

    answers = [
        server.act(name, "direct", "thread", anchor={"side": "new", "startLine": 1, "endLine": 1, "blob": stranger}, body="On no text of it."),
        server.act(name, "direct", "thread", anchor={"side": "new", "startLine": 1, "endLine": 1, "blob": of_main}, body="On the issue's text."),
        server.act(name, "scratch", "thread", anchor={"side": "new", "startLine": 1, "endLine": 1, "blob": stranger}, body="A draft on no text of it."),
        server.comment("issues", ISSUE, "thread", body="On no text of it.", anchor={"startLine": 1, "endLine": 1, "blob": stranger}),
        server.comment("issues", ISSUE, "thread", body="On the description.", anchor={"startLine": 1, "endLine": 1, "blob": blob_of(store, g.DESCRIPTION)}),
    ]

    assert [answer.refused for answer in answers] == [True] * len(answers), [answer.body for answer in answers]
    assert (g.commit_of(store, ref), sf.comment_tip(store, "issues", ISSUE), server.drafts(name)) == (*before, [])
    # The texts the two had take each its own thread.
    assert server.act(name, "direct", "thread", anchor={"side": "new", "startLine": 1, "endLine": 1, "blob": server.review(name)["descriptionBlob"]}, body="On its own text.").status == 200
    assert server.comment("issues", ISSUE, "thread", body="On its own text.", anchor={"startLine": 1, "endLine": 1, "blob": of_main}).status == 200


def test_a_new_anchor_on_a_text_by_a_commit_is_refused_and_says_to_load_the_page_again(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    sf.hand_commit(store, {ISSUE_PATH: ISSUE_FILE})
    ref = g.review_ref(name)
    before = (g.commit_of(store, ref), sf.comment_tip(store, "issues", ISSUE))

    answers = [
        server.act(name, "direct", "thread", anchor={"side": "new", "startLine": 3, "endLine": 4, "commit": g.commit_of(store, ref)}, body="On the description."),
        server.act(name, "scratch", "thread", anchor={"side": "new", "startLine": 3, "endLine": 4, "commit": g.commit_of(store, ref)}, body="A draft on the description."),
        server.comment("issues", ISSUE, "thread", body="On the text.", anchor={"startLine": 7, "endLine": 8, "commit": sf.main(store)}),
    ]

    assert [(answer.refused, "load the page again" in answer.json["error"]) for answer in answers] == [(True, True)] * len(answers), [answer.body for answer in answers]
    assert (g.commit_of(store, ref), sf.comment_tip(store, "issues", ISSUE), server.drafts(name)) == (*before, [])


def test_a_message_carries_an_id_made_once(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body=SUGGESTION)
    coduck.ok(repo.worktree, "review", "reply", tid, note("Shorter it is."))
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Thanks for the look."))
    made = {t: [e["id"] for e in events if e["type"] == "message"] for t, events in g.read_review(store, name).threads.items()}

    server.act_ok(name, "direct", "resolve", thread=tid)
    coduck.ok(repo.worktree, "review", "reply", tid, note("Resolved, then."))
    later = {t: [e["id"] for e in events if e["type"] == "message"] for t, events in g.read_review(store, name).threads.items()}
    viewed = {t["id"]: [e["id"] for e in t["events"] if e["type"] == "message"] for t in server.review(name)["threads"]}

    ids = [message for found in later.values() for message in found]
    assert ([len(found) for found in made.values()], [MESSAGE_ID.fullmatch(message) is not None for message in ids]) == ([2, 2], [True] * 5)
    assert len(set(ids)) == 5
    assert {t: found[: len(made[t])] for t, found in later.items()} == made
    assert viewed == later


def test_an_apply_names_a_message_by_its_id_and_one_of_before_by_its_place(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = opened(repo, coduck, note)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    coduck.ok(repo.worktree, "review", "reply", tid, note(SUGGESTION))
    placed = server.new_thread(name, path="calc.py", side="new", lines=(1, 1), commit=head, body="Name it:\n\n```suggestion\ndef add(a, b):  # the sum\n```")
    before = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Shorter:\n\n```suggestion\nfour\n```")
    log = g.read_review(store, name).files[f"threads/{before}.jsonl"]
    # A message written before format 9 carries no id, which the migration leaves as it was.
    kept = "".join(json.dumps({k: v for k, v in event.items() if not (k == "id" and event["type"] == "message")}, ensure_ascii=False) + "\n" for event in map(json.loads, log.splitlines()))
    g.rewrite_files(store, name, {f"threads/{before}.jsonl": kept})
    (asked, suggested) = [e["id"] for e in server.thread(name, tid)["events"] if e["type"] == "message"]
    (named,) = [e["id"] for e in server.thread(name, placed)["events"] if e["type"] == "message"]

    by_id = server.act(name, "direct", "apply", thread=tid, message=suggested)
    no_such = server.act(name, "direct", "apply", thread=tid, message="0badc0de")
    at_its_place = server.act(name, "direct", "apply", thread=placed, message=0)
    by_place = server.act(name, "direct", "apply", thread=before, message=0)
    threads = g.read_review(store, name).threads

    def applied(thread: str) -> list[dict]:
        return [{k: v for k, v in e.items() if k != "at"} for e in threads[thread] if e["type"] == "apply"]

    assert [MESSAGE_ID.fullmatch(message) is not None for message in (asked, suggested, named)] == [True] * 3
    assert [a.status for a in (by_id, no_such, at_its_place, by_place)] == [200, 404, 200, 200], [a.body for a in (by_id, no_such, at_its_place, by_place)]
    # A place is read on the thread as it is when the apply is made, and the event names the message by its id.
    assert [applied(thread) for thread in (tid, placed, before)] == [[{"type": "apply", "author": REVIEWER, "role": "reviewer", "message": message}] for message in (suggested, named, 0)]
    assert sorted(e["path"] for e in server.review(name)["edits"] if e["state"] == "pending") == ["calc.py", "doc.md", "notes.txt"]


# Through a replay, rules 352, 353, 358, 394 and 395. One machine stands for both instances where the commit of the other
# one is enough, set up as the tests of the log of actions set it up; two instances on one remote where a server's turn
# or the other instance's own reading is what is tested.

# The description of the tests of a replay; the same with its last line changed by this instance; with a paragraph
# after its title added by another instance, and without its first paragraph by another; and each of the two merged
# with this instance's change, as git merge-file merges them.
OPENED = g.DESCRIPTION + "\nThe tests cover the mean.\n"
MINE = OPENED.replace("cover the mean.", "cover the mean and the guide.")
LONGER = OPENED.replace("\n\n", "\n\nWhy now: the guide was out of date.\n\n", 1)
SHORTER = OPENED.replace("The guide gains a section on troubleshooting, and the\ncalculator a mean.\n\n", "")
MERGED_LONGER = LONGER.replace("cover the mean.", "cover the mean and the guide.")
MERGED_SHORTER = SHORTER.replace("cover the mean.", "cover the mean and the guide.")
GUIDE = ["The guide gains a section on troubleshooting, and the", "calculator a mean."]
NOTED = {"notes/0a1b2c3d.json": lf.note_record("Seen on the other machine.")}
OFFLINE = "Written while this machine was offline."


@pytest.fixture
def benches(repo, coduck, isolated, note, tmp_path) -> Callable[..., Bench]:
    return lf.bench_maker(repo, coduck, isolated, note, tmp_path)


def noted(bench: Bench, ref: str, parent: str) -> str:
    """A note another instance's reviewer added on parent, which the remote holds and a fetch brought in."""
    theirs = lf.instance_commit(bench.store, parent, NOTED, "note by Ada", "Ada", "reviewer")
    lf.fetched(bench.store, ref, theirs)
    return theirs


def replayed(bench: Bench, *refs: str) -> None:
    ran = lf.replay(bench.tmp_path, refs)
    assert (ran.status, ran.err) == (0, "")


def shown_version(instance: sy.Instance) -> str:
    """The version show prints on its last line, in the instance's clone."""
    return instance.ok("review", "show").out.rstrip("\n").rsplit("\n", 1)[-1].removeprefix("version: ")


def met(isolated, repo, coduck, start_server, note, tmp_path, text: str = g.DESCRIPTION) -> tuple[sy.Instance, sy.Instance, Path, str]:
    """Two instances on one remote, each with its server, the first having opened a review with the text given, which
    both hold as the remote does. Answers the two, the remote and the review's name."""
    first, second, remote = sy.pair(isolated, repo, coduck, start_server, tmp_path)
    name = coduck.opened(first.run("review", "new", note(text)))
    first.serve()
    sy.at_rest(first, remote)
    second.serve()
    sy.turned(second, remote)
    return first, second, remote, name


def drafted(server, worktree: Path, name: str) -> list[str]:
    """A drafted reply in the conversation and a drafted thread on a line of the branch; answers their ids."""
    anchor = server.anchor("calc.py", "new", (13, 13), commit=g.head(worktree))
    return [
        server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted reply.").json["id"],
        server.act_ok(name, "scratch", "thread", anchor=anchor, body="A drafted thread.").json["id"],
    ]


def drafts_as_written(drafts: list[dict]) -> list[tuple]:
    return [(draft["kind"], draft.get("thread"), draft.get("anchor"), draft.get("body")) for draft in drafts]


class Printed:
    """The lines of JSON a running watch prints, read one at a time and never without a bound."""

    def __init__(self, proc: subprocess.Popen[str]) -> None:
        self.proc = proc
        self.buffer = b""

    def next(self, timeout: float = 20) -> dict | None:
        assert self.proc.stdout is not None
        deadline = time.monotonic() + timeout
        while b"\n" not in self.buffer:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            ready, _, _ = select.select([self.proc.stdout], [], [], left)
            if ready:
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                assert chunk, f"the watch ended with {self.proc.wait()}"
                self.buffer += chunk
        text, _, self.buffer = self.buffer.partition(b"\n")
        return json.loads(text)

    def line(self) -> dict:
        found = self.next()
        assert found is not None, "the watch printed no line within 20 seconds"
        return found

    def more(self, seconds: float) -> list[dict]:
        """Every line that comes within the seconds given."""
        found = []
        deadline = time.monotonic() + seconds
        while (printed := self.next(max(deadline - time.monotonic(), 0))) is not None:
            found.append(printed)
        return found


def watching(coduck, instance: sy.Instance, ref: str, cwd: Path) -> tuple[Printed, dict]:
    """A watch of the reviews on the instance from the time of the review's newest commit, and the line of that
    commit, which it prints first, so that it looks at the refs from then on; it runs under a name of its own, since
    a watch leaves out the changes of the name it runs under."""
    since = sf.iso(g.author_time(instance.store, ref))
    printed = Printed(coduck.spawn(cwd, "-n", "watching-session", "watch", "-k", "review", "-s", since, env=instance.env))
    return printed, printed.line()


def test_a_version_survives_a_replay_that_builds_its_commit_again(isolated, repo, coduck, start_server, note, tmp_path):
    first, second, remote, name = met(isolated, repo, coduck, start_server, note, tmp_path)
    ref = g.review_ref(name)
    server = first.served()
    opening = g.version_of(first.store, ref)
    first.offline()
    first.ok("review", "reply", "conversation", note(OFFLINE))
    made, version = g.commit_of(first.store, ref), shown_version(first)
    second.ok("review", "note", "add", "-r", name, note("Seen on the second machine."))
    sy.at_rest(second, remote)

    first.online()
    sy.turned(first, remote)
    sy.turned(second, remote)
    rebuilt = g.commit_of(first.store, ref)
    view = server.review(name)
    versioned = server.get(f"/api/reviews/{name}/version").expect_ok().json
    news = server.get(f"/api/reviews/{name}/news?seenVersion={version}&seenHead={versioned['head']}")

    assert version == action_of(first.store, made)
    assert rebuilt != made
    assert [action for _, action in lf.carried(first.store, rebuilt)][-1] == version
    assert (shown_version(first), view["version"], versioned["version"], server.entry(name)["version"]) == (version,) * 4
    assert (view["opening"], versioned["opening"]) == (opening, opening)
    assert (news.status, news.json) == (200, {"commits": 0, "actions": 0})
    assert shown_version(second) == version
    sy.reads_alike(first, second, [name])


def test_wait_s_takes_a_version_made_offline_after_its_replay(isolated, repo, coduck, start_server, note, tmp_path):
    first, second, remote, name = met(isolated, repo, coduck, start_server, note, tmp_path)
    ref = g.review_ref(name)
    first.offline()
    first.ok("review", "reply", "conversation", note(OFFLINE))
    made = g.commit_of(first.store, ref)
    version = action_of(first.store, made)
    waiting = coduck.spawn(first.repo.worktree, "review", "wait", "-s", version, "-t", "60", env=first.env)
    second.ok("review", "note", "add", "-r", name, note("Seen on the second machine."))
    sy.at_rest(second, remote)

    first.online()
    sy.turned(first, remote)
    rebuilt = g.commit_of(first.store, ref)
    still = waiting.poll() is None
    idle = first.run("review", "wait", "-s", version, "-t", "1")
    gone = first.run("review", "wait", "-s", made, "-t", "0")
    first.served().act_ok(name, "direct", "reply", thread="conversation", body="Read after the replay.")
    woke = coduck.finish(waiting, 30)
    after = first.run("review", "wait", "-s", version, "-t", "10")

    assert rebuilt != made and action_of(first.store, rebuilt) == version
    # The note the replay put before the version is news for no one, so the wait went on through the replay.
    assert still
    assert sf.outcome(idle) == (1, "", f"no news on review {name} since {version}\n")
    assert sf.outcome(gone) == (1, "", f"coduck: {made} is no version of review {name}; show prints the current one\n")
    assert [(result.status, result.out.split("\n")[0]) for result in (woke, after)] == [(0, f"reply by {REVIEWER}")] * 2


def test_watch_prints_a_change_made_again_once(isolated, repo, coduck, start_server, note, tmp_path):
    first, second, remote, name = met(isolated, repo, coduck, start_server, note, tmp_path)
    ref = g.review_ref(name)
    printed, opened_line = watching(coduck, first, ref, tmp_path)
    first.offline()
    first.ok("review", "reply", "conversation", note(OFFLINE))
    mine = printed.line()
    made = g.commit_of(first.store, ref)
    second.ok("review", "note", "add", "-r", name, note("Seen on the second machine."))
    sy.at_rest(second, remote)

    first.online()
    sy.turned(first, remote)
    rebuilt = g.commit_of(first.store, ref)
    first.served().act_ok(name, "direct", "reply", thread="conversation", body="Read after the replay.")
    after = printed.line()
    rest = printed.more(4)

    assert [(line["event"], line["by"]) for line in (opened_line, mine)] == [("open", AGENT), ("reply", AGENT)]
    assert rebuilt != made and action_of(first.store, rebuilt) == action_of(first.store, made)
    # The reply made again by the replay is printed no second time, and the note before it is news for no one.
    assert (after["event"], after["by"]) == ("reply", REVIEWER)
    assert rest == []


def test_watch_prints_a_reply_taken_in_between_two_of_its_looks(isolated, repo, coduck, start_server, note, tmp_path):
    first, second, remote, name = met(isolated, repo, coduck, start_server, note, tmp_path)
    ref = g.review_ref(name)
    opened = g.commit_of(first.store, ref)
    second.served().stop()
    printed, _ = watching(coduck, first, ref, tmp_path)
    bodies = ["The first reply there.", "The second reply there."]
    for body in bodies:
        second.ok("review", "reply", "-r", name, "conversation", note(body))
    # Restarted, the server of the second instance pushes both replies at once.
    second.serve()
    sy.at_rest(second, remote)

    sy.turned(first, remote)
    lines = [printed.line(), printed.line()]
    rest = printed.more(4)

    tip = g.commit_of(first.store, ref)
    # Taken in, as the second instance made them: two commits on the review as it was, none made again.
    assert (tip, len(lf.carried(first.store, tip, opened))) == (second.tip(ref), 2)
    assert g.read_review(first.store, name).messages("conversation")[-2:] == bodies
    assert [(line["event"], line["by"], line["thread"]) for line in lines] == [("reply", AGENT, "conversation")] * 2
    assert rest == []


def test_drafts_kept_while_offline_stay_with_their_review_through_a_replay(isolated, repo, coduck, start_server, note, tmp_path):
    first, second, remote, name = met(isolated, repo, coduck, start_server, note, tmp_path)
    ref = g.review_ref(name)
    server = first.served()
    opening = server.review(name)["opening"]
    first.offline()
    ids = drafted(server, first.repo.worktree, name)
    first.ok("review", "reply", "conversation", note(OFFLINE))
    made = first.tip(ref)
    before = server.drafts(name)
    second.ok("review", "note", "add", "-r", name, note("Seen on the second machine."))
    sy.at_rest(second, remote)

    first.online()
    sy.turned(first, remote)
    rebuilt = first.tip(ref)
    after = server.drafts(name)
    kept = sorted(path.name for path in (first.folder / "drafts").iterdir())
    posted = server.post_all(name, "comment", "Posted after the replay.")
    review = g.read_review(first.store, name)

    assert rebuilt != made
    assert opening == g.version_of(first.store, g.history(first.store, ref)[-1])
    assert [draft["id"] for draft in before] == ids
    assert after == before
    assert kept == [f"{opening}.json"]
    assert posted.ok, posted.body
    assert "A drafted reply." in review.messages("conversation")
    assert review.messages(review.thread_with("A drafted thread.")) == ["A drafted thread."]
    assert server.drafts(name) == []


def test_drafts_of_a_held_back_open_join_the_review_that_exists(isolated, repo, coduck, start_server, note, tmp_path):
    """Rules 389 and 395: an open made offline is held back when the remote holds a review of the branch that another
    instance opened, and the drafts kept under its version join, in their order, the drafts of the review that
    exists, where they are posted."""
    first, second, remote = sy.pair(isolated, repo, coduck, start_server, tmp_path)
    first.offline()
    server = first.serve()
    name = coduck.opened(first.run("review", "new", note(g.DESCRIPTION)))
    ref = g.review_ref(name)
    mine = g.version_of(first.store, ref)
    drafted(server, first.repo.worktree, name)
    before = server.drafts(name)
    theirs = coduck.opened(second.run("review", "new", note(g.DESCRIPTION)))
    second.serve()
    sy.at_rest(second, remote)

    first.online()
    sy.turned(first, remote)
    tips = (first.tip(ref), second.tip(ref))
    view = server.review(name)
    held = first.held()
    after = server.drafts(name)
    kept = sorted(path.name for path in (first.folder / "drafts").iterdir())
    posted = server.post_all(name, "comment")
    review = g.read_review(first.store, name)

    assert theirs == name
    assert tips[0] == tips[1]
    assert view["opening"] == g.version_of(second.store, g.history(second.store, ref)[-1]) != mine
    assert [(item["id"], item["kind"], item["reasons"]) for item in held] == [(mine, "open", [f"review {name} exists: it was opened on another instance"])]
    assert kept == [f"{view['opening']}.json"]
    assert drafts_as_written(after) == drafts_as_written(before)
    assert posted.ok, posted.body
    assert "A drafted reply." in review.messages("conversation")
    assert review.messages(review.thread_with("A drafted thread.")) == ["A drafted thread."]


def test_drafts_on_a_review_done_at_the_remote_stay_and_can_be_dropped_or_posted_as_messages(isolated, repo, coduck, start_server, note, tmp_path):
    """Rule 395 and trap 13: the drafts of a review that another instance marked done stay; Post all is refused as on
    every finished review, a drafted reply can be posted at once as a message, which a done review takes, and each
    draft can be dropped."""
    first, second, remote, name = met(isolated, repo, coduck, start_server, note, tmp_path)
    server = first.served()
    first.offline()
    reply, thread = drafted(server, first.repo.worktree, name)
    done = second.run("review", "done", "-r", name)
    sy.at_rest(second, remote)

    first.online()
    sy.turned(first, remote)
    state = server.review(name)["review"]["state"]
    kept = server.drafts(name)
    refused = server.post_all(name, "comment")
    sent = server.act(name, "direct", "reply", thread="conversation", body="A drafted reply.")
    dropped = [server.delete(f"{server.at(name)}/drafts/{draft}") for draft in (reply, thread)]

    assert done.status == 0, done.err
    assert state == "done"
    assert [(draft["id"], draft["kind"], draft.get("body")) for draft in kept] == [(reply, "reply", "A drafted reply."), (thread, "thread", "A drafted thread.")]
    assert (refused.status, refused.json["error"]) == (409, f"review {name} is done, and a done review takes no Post all")
    assert sent.status == 200, sent.body
    assert [answer.status for answer in dropped] == [200, 200]
    assert server.drafts(name) == []
    assert g.read_review(first.store, name).messages("conversation")[-1] == "A drafted reply."
    assert first.held() == []


def test_a_thread_on_the_description_follows_its_lines_through_a_merge_made_on_replay(benches, start_server):
    """Rule 353: a thread written offline on lines of a description this instance changed is applied, on the replay,
    after that change was merged with another instance's; its anchor moves by git's line diff to the merged text and
    names the blob of that text, which the review's history holds."""
    bench = benches()
    name = bench.coduck.opened(bench.run("review", "new", bench.note(OPENED)))
    ref = g.review_ref(name)
    theirs = lf.instance_commit(bench.store, bench.tip(ref), {g.DESCRIPTION_FILE: LONGER}, "describe by Ada", "Ada", "reviewer")
    bench.ok("review", "text", bench.note(MINE))
    server = start_server(None, gs.quiet_server())
    blob = server.review(name)["descriptionBlob"]
    tid = server.new_thread(name, path=None, side="new", lines=(3, 4), blob=blob, body="Say what the troubleshooting covers.")
    lf.fetched(bench.store, ref, theirs)

    replayed(bench, ref)
    review = g.read_review(bench.store, name)
    thread = server.thread(name, tid)

    assert blob == blob_of(bench.store, MINE)
    assert review.description == MERGED_LONGER
    assert (review.threads[tid][0]["anchor"], review.threads[tid][0]["lines"]) == ({"side": "new", "startLine": 5, "endLine": 6, "blob": blob_of(bench.store, MERGED_LONGER)}, GUIDE)
    assert (thread["position"], thread["outdated"]) == ({"startLine": 5, "endLine": 6}, False)
    assert lf.held_ids() == []


def test_a_comment_on_an_issues_text_follows_its_lines_through_a_replay_of_main(coduck, start_server, isolated, note, tmp_path):
    """Rule 353: a comment written offline on lines of an issue's text this instance changed is applied, on a replay
    of main and of its comments ref together, after that change was merged with the text another instance gave the
    issue; its anchor moves by git's line diff to the merged text and names the blob of that text, which main's
    history holds."""
    store = ef.offline(isolated, sf.REVIEWED | {ISSUE_PATH: ISSUE_FILE})
    other = ef.other_instance(store, tmp_path)
    changed = ISSUE_FILE.replace("page does.", "page does, and say so.")
    coduck.ok(tmp_path, "issue", "text", "3", note(changed.split("\n\n", 1)[1]))
    server = start_server(None, gs.quiet_server())
    blob = server.comments("issues", ISSUE)["blob"]
    tid = server.new_comment("issues", ISSUE, "Is two minutes enough?", anchor={"startLine": 7, "endLine": 8, "blob": blob})
    coduck.ok(tmp_path, "-n", ef.OTHER, "issue", "comment", "3", note("Seen there too."), env=other.env)
    longer = ISSUE_FILE.replace(TEXT, f"Seen on the slow runner.\n\n{TEXT}")
    ef.came_in_on_main(store, g.commit_of(store, lf.copy_of(sf.MAIN)), {ISSUE_PATH: longer})
    ef.came_in(store, other, COMMENTS)
    merged = longer.replace("page does.", "page does, and say so.")

    ef.replayed(tmp_path, sf.MAIN, COMMENTS)
    event = sf.comment_threads(store, "issues", ISSUE)[tid][0]
    thread = threads_of(server.comments("issues", ISSUE))[tid]

    assert blob == blob_of(store, changed)
    assert sf.file_at(store, ISSUE_PATH) == merged
    assert (event["anchor"], event["lines"]) == ({"path": ISSUE_PATH, "side": "new", "startLine": 9, "endLine": 10, "blob": blob_of(store, merged)}, TEXT.split("\n")[:2])
    assert (thread["position"], thread["outdated"]) == ({"startLine": 9, "endLine": 10}, False)
    assert ef.held() == []


def test_a_thread_whose_lines_a_merge_removed_reads_outdated_on_every_instance(isolated, repo, coduck, start_server, note, tmp_path):
    """Rule 353: where the merge the replay made took the lines of a thread written offline away, its anchor is written
    on the text it was written on, which the review's history lacks, and every instance reads the thread as outdated,
    with the text of its lines."""
    first, second, remote, name = met(isolated, repo, coduck, start_server, note, tmp_path, OPENED)
    server, there = first.served(), second.served()
    first.offline()
    first.ok("review", "text", note(MINE))
    blob = server.review(name)["descriptionBlob"]
    tid = server.new_thread(name, path=None, side="new", lines=(3, 4), blob=blob, body="Say what the troubleshooting covers.")
    second.ok("review", "text", "-r", name, note(SHORTER))
    sy.at_rest(second, remote)

    first.online()
    sy.turned(first, remote)
    sy.turned(second, remote)
    review = g.read_review(first.store, name)
    views = [server.thread(name, tid), there.thread(name, tid)]

    assert review.description == MERGED_SHORTER
    assert (review.threads[tid][0]["anchor"], review.threads[tid][0]["lines"]) == ({"side": "new", "startLine": 3, "endLine": 4, "blob": blob_of(first.store, MINE)}, GUIDE)
    assert [(view["position"], view["outdated"], view["events"][0]["lines"]) for view in views] == [(None, True, GUIDE)] * 2
    sy.reads_alike(first, second, [name])


def test_a_reply_to_a_thread_made_offline_finds_it_after_the_replay(benches, start_server):
    """Rule 358: a thread made offline keeps the id it was made with on the replay, so the replies made to it after
    land there, each message with its own id and time as it was made."""
    bench = benches()
    name = bench.open()
    ref = g.review_ref(name)
    opened = bench.tip(ref)
    theirs = noted(bench, ref, opened)
    tid = thread_id(bench.run("review", "comment", "calc.py:13", bench.note("Should mean refuse an empty list?")))
    made = [action_of(bench.store, bench.tip(ref))]
    server = start_server(None, gs.quiet_server())
    server.act_ok(name, "direct", "reply", thread=tid, body="Yes, refuse it.")
    made.append(action_of(bench.store, bench.tip(ref)))
    bench.ok("review", "reply", tid, bench.note("Refused it is."))
    made.append(action_of(bench.store, bench.tip(ref)))
    before = g.read_review(bench.store, name).threads[tid]

    replayed(bench, ref)

    assert [action for _, action in lf.carried(bench.store, bench.tip(ref), opened)] == [action_of(bench.store, theirs), *made]
    assert g.read_review(bench.store, name).threads[tid] == before
    assert (lf.pending_ids(ref), lf.held_ids()) == (made, [])


def test_an_entry_applied_twice_on_one_parent_makes_one_commit(benches, isolated, tmp_path):
    """Rule 358: applied on one parent, an entry makes one commit, whenever and wherever: a replay of a twin of the
    state folder at another time, and a replay stopped after it moved the ref, which the next command finishes by
    building the ref again, make the same commit, and no action id is on two commits."""
    bench = benches()
    name = bench.open()
    ref = g.review_ref(name)
    opened = bench.tip(ref)
    theirs = noted(bench, ref, opened)
    bench.ok("review", "reply", "conversation", bench.note("Made once."))
    eid = action_of(bench.store, bench.tip(ref))
    twin = tmp_path / "twin"
    shutil.copytree(isolated.state, twin, symlinks=True)

    in_twin = lf.replay(tmp_path, [ref], env={"XDG_STATE_HOME": str(twin)})
    g.wait_past(int(time.time()))
    stopper = lf.Stopper(tmp_path, lf.log_file())
    stopper.arm("after")
    stopped = lf.replay(tmp_path, [ref], env=stopper.env)
    moved = bench.tip(ref)
    listed = bench.run("review", "list", cwd=tmp_path)

    assert (in_twin.status, in_twin.err) == (0, "")
    assert (stopped.status, listed.status) == (-9, 0), listed.err
    assert bench.tip(ref) == moved == g.commit_of(twin / "coduck" / sf.FOLDER, ref)
    assert [action for _, action in lf.carried(bench.store, moved, opened)] == [action_of(bench.store, theirs), eid]
    assert lf.records()[-1].kind == "applied"
    assert lf.ref_problems(bench.store) == []


def test_an_apply_of_a_suggestion_made_offline_finds_its_message_after_a_replay(benches, start_server):
    """Rule 358: an apply made offline names its message by the id the message was made with, which the replay writes
    again, so the apply lands on the replay and its edit keeps its id."""
    bench = benches()
    name = bench.open()
    ref = g.review_ref(name)
    noted(bench, ref, bench.tip(ref))
    server = start_server(None, gs.quiet_server())
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(bench.repo.worktree), body="Say which status.")
    bench.ok("review", "reply", tid, bench.note(SUGGESTION))
    (_, suggested) = [e["id"] for e in server.thread(name, tid)["events"] if e["type"] == "message"]
    edit = server.act_ok(name, "direct", "apply", thread=tid, message=suggested).json["edit"]
    before = g.read_review(bench.store, name)

    replayed(bench, ref)
    after = g.read_review(bench.store, name)

    assert after.threads[tid] == before.threads[tid]
    assert [e["message"] for e in after.threads[tid] if e["type"] == "apply"] == [suggested]
    assert (list(after.edits), after.edits) == ([edit], before.edits)
    assert [e["state"] for e in server.review(name)["edits"]] == ["pending"]
    assert lf.held_ids() == []
