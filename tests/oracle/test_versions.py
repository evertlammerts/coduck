"""Rules 352, 353 and 358 on one instance: a version names a state of a ref for what orders and wakes alone, the action
id of its newest commit, or that commit's id where it carries none, and every route and command that takes a version
takes both; a thread on a review's description and a comment on lines of an issue's text name the blob of the text
they were written on and follow their lines from it as the text changes, a new one is refused on a text the thing
never had and on a commit; and a message carries an id made once, by which an apply names it, while a message of before
is named by its place as before."""

import json
import re
from urllib.parse import urlencode

import gitfixtures as g
import statefixtures as sf
from conftest import REVIEWER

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
    return coduck.opened(coduck(repo.worktree, "open", note(g.DESCRIPTION)))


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
    as_json = json.loads(coduck.ok(repo.worktree, "show", "-j").out)
    woke = coduck(repo.worktree, "wait", "-s", before, "-t", "10")
    idle = coduck(repo.worktree, "wait", "-s", after, "-t", "1")
    view = server.review(name)
    version = server.get(f"/api/reviews/{name}/version").expect_ok().json
    entry = server.entry(name)
    coduck.ok(tmp_path, "products", "new", "-t", "The page")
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
    old = g.as_format_8(store, coduck.opened(coduck(second, "open", note("# Add an unrelated file\n"))), repo.git_dir)
    first = g.history(store, g.review_ref(old))[-1]

    shown = coduck.version(repo.worktree)
    view = server.review(name)
    main = server.get("/api/state/version").expect_ok().json["version"]
    idle = coduck(repo.worktree, "wait", "-s", by_hand, "-t", "1")
    server.act_ok(name, "direct", "reply", thread="conversation", body="Seen.")
    woke = coduck(repo.worktree, "wait", "-s", by_hand, "-t", "10")
    seen = server.get(f"/api/reviews/{name}?seenVersion={by_hand}").expect_ok().json
    migrated = coduck(tmp_path, "migrate")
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
    tid = thread_id(coduck(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?")))
    seen = server.get(f"/api/reviews/{name}/version").expect_ok().json
    server.act_ok(name, "direct", "reply", thread=tid, body="Yes, refuse it.")
    server.act_ok(name, "direct", "resolve", thread=tid)
    asked = thread_id(coduck(tmp_path, "issues", "comment", "3", note("Is two minutes enough?")))
    issue_seen = g.version_of(store, COMMENTS)
    server.comment("issues", ISSUE, "reply", thread=asked, body="Not for a slow runner.").expect_ok()
    server.comment("issues", ISSUE, "resolve", thread=asked).expect_ok()
    anchor = {"path": "calc.py", "side": "new", "startLine": 13, "endLine": 13, "commit": g.head(repo.worktree)}
    state = {"head": seen["head"], "mergeBase": seen["mergeBase"]}

    newer = server.get(f"/api/reviews/{name}?seenVersion={seen['version']}").expect_ok().json
    news = [server.get(f"/api/reviews/{name}/news?seenVersion={version}&seenHead={seen['head']}") for version in (first, seen["version"])]
    placed = server.get(f"/api/reviews/{name}/place?{urlencode(anchor | state | {'version': seen['version']})}")
    waited = coduck(repo.worktree, "wait", "-s", seen["version"], "-t", "10")
    issue_waited = coduck(tmp_path, "issues", "wait", "-s", issue_seen, "-t", "10", "3")
    unanswered = json.loads(coduck.ok(repo.worktree, "show", "-u", "-j").out)["threads"]
    issue_unanswered = json.loads(coduck.ok(tmp_path, "issues", "comments", "-u", "-j", "3").out)["threads"]
    refused = [coduck(repo.worktree, "wait", "-s", UNKNOWN, "-t", "0"), coduck(tmp_path, "issues", "wait", "-s", UNKNOWN, "-t", "0", "3")]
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
    by_command = thread_id(coduck(tmp_path, "issues", "comment", "-l", "10", "3", note("As long as the page waits.")))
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
    coduck.ok(repo.worktree, "reply", tid, note("Shorter it is."))
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")
    coduck.ok(repo.worktree, "reply", "conversation", note("Thanks for the look."))
    made = {t: [e["id"] for e in events if e["type"] == "message"] for t, events in g.read_review(store, name).threads.items()}

    server.act_ok(name, "direct", "resolve", thread=tid)
    coduck.ok(repo.worktree, "reply", tid, note("Resolved, then."))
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
    coduck.ok(repo.worktree, "reply", tid, note(SUGGESTION))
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
