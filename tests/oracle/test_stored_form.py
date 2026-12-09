"""Rules 350, 351 and 357: a review's record in format 9, which names no fact of one machine; every commit CoDuck writes
on a ref of the state repository naming its action and what it was made over; and the remote a review names for the
ready signal, the branch's upstream."""

import json

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, PRODUCT, REVIEWER, commit_problems, side_trailers

TROUBLESHOOTING = (21, 22)
SUGGESTION = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"
FORK = "https://example.test/fork/coduck"


def upstream(repo, branch: str, remote: str, merge: str | None = None) -> None:
    """Gives the branch an upstream, as git push with its option to set one does: the remote, a name or a URL, and the
    branch there, the branch of the same name unless merge names another."""
    g.git(repo.root, "config", f"branch.{branch}.remote", remote)
    g.git(repo.root, "config", f"branch.{branch}.merge", f"refs/heads/{merge or branch}")


def record_of(store, name: str) -> dict:
    return g.read_review(store, name).review


def test_a_review_opened_now_is_in_format_9_and_valid_in_its_schemas(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body=SUGGESTION)
    coduck.ok(repo.worktree, "review", "reply", tid, note("Shorter it is."))
    server.act_ok(name, "direct", "reply", thread="conversation", body="One more thought.")
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Refuse an empty list?"))
    server.act_ok(name, "direct", "apply", thread=tid, message=0)
    coduck.ok(repo.worktree, "review", "note", "add", note("Pull request example/coduck#7."))
    review = g.read_review(store, name)
    messages = [event for events in review.threads.values() for event in events if event["type"] == "message"]
    (applied,) = [event for event in review.threads[tid] if event["type"] == "apply"]

    assert review.review["format"] == 9
    assert [problem for sha in g.history(store, g.review_ref(name)) for problem in commit_problems(store, g.review_ref(name), sha)] == []
    assert len(messages) == 4
    assert [type(event.get("id")) for event in messages] == [str] * 4
    assert len({event["id"] for event in messages}) == 4
    # A suggestion applied by its message's place among the thread's messages names the message by its id.
    assert applied["message"] == next(event["id"] for event in review.threads[tid] if event["type"] == "message")


def test_the_record_names_no_path_no_full_ref_and_no_remotes_name(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    main = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", main)
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    names = [
        coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))),
        coduck.opened(coduck(second, "review", "new", "-b", "refs/remotes/origin/main", note("# Add an unrelated file\n"))),
    ]
    texts = [g.read_blob(store, g.review_ref(name), "review.json") or "" for name in names]
    records = [{key: value for key, value in json.loads(text).items() if key != "opened"} for text in texts]
    common = {"format": 9, "reviewers": [], "product": PRODUCT, "origin": g.ORIGIN, "base": "main", "author": AGENT, "state": "open"}

    # Rule 439 of the commands: the first open finds the product by the clone's remotes and says so; the second takes
    # it from the registry, which the first put the clone in.
    assert records == [
        common | {"branch": g.BRANCH, "title": g.TITLE, "head": g.head(repo.worktree), "mergeBase": main, "found": {"url": g.ORIGIN}},
        common | {"branch": "second", "title": "Add an unrelated file", "head": g.head(second), "mergeBase": main, "baseRemote": g.ORIGIN},
    ]
    assert [(str(tmp_path) in text, str(tmp_path.resolve()) in text, "refs/" in text) for text in texts] == [(False, False, False)] * 2


def test_every_commit_coduck_writes_names_its_action_and_what_it_was_made_over(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    seeded = sf.main(store)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It exits with 1."))
    server.act_ok(name, "direct", "resolve", thread=tid)
    coduck.ok(repo.worktree, "review", "reopen", tid)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    coduck.ok(repo.worktree, "review", "text", note(g.DESCRIPTION + "\nThe notes gain a fifth item too.\n"))
    server.post_all(name, "approve").expect_ok()
    server.done(name).expect_ok()
    made = coduck.ok(tmp_path, "issue", "new", "-p", "1", "-t", "Check the commits")
    issue = made.out.removeprefix("created issue ").split(",")[0]
    server.changes([sf.set_change("issue", issue, "state", "todo")]).expect_ok()
    coduck.ok(tmp_path, "issue", "comment", issue, note("Every commit names its action."))
    (thread,) = sf.comment_threads(store, "issues", issue)
    server.comment("issues", issue, "reply", thread=thread, body="And what it was made over.").expect_ok()
    on_review = g.history(store, g.review_ref(name))
    on_main = g.history(store, f"{seeded}..{sf.MAIN}")
    on_comments = g.history(store, sf.comments_ref("issues", issue))
    parts = {sha: st.parts_of(g.commit_info(store, sha).message) for sha in on_review + on_main + on_comments}
    actions = {sha: st.action_of(lines) for sha, (_, _, lines) in parts.items()}

    assert [len(found) for found in (on_review, on_main, on_comments)] == [9, 2, 2]
    assert [parts[sha][0].split(" by ")[0] for sha in reversed(on_review)] == [f"open review {name}", "thread", "reply", "resolve", "reopen", "head", "describe", "post", "done"]
    assert len(set(actions.values())) == len(parts)
    for sha in on_review:
        record = json.loads(g.read_blob(store, sha, "review.json") or "")
        span = [line for line in parts[sha][2] if line.startswith(("Head: ", "Merge-Base: "))]
        assert span == [f"Head: {record['head']}", f"Merge-Base: {record['mergeBase']}"], parts[sha][0]
    (described,) = [sha for sha in on_review if parts[sha][0] == f"describe by {AGENT}"]
    # A text the action was made over is named by the id git gives it as a blob.
    assert sf.blob_id(g.DESCRIPTION.encode()) in parts[described][1].values()
    # A resolve and a reopen are made over the number of messages of their thread.
    assert [2 in parts[sha][1].values() for sha in on_review if parts[sha][0].startswith(("resolve by ", "reopen by "))] == [True, True]
    assert [(parts[sha][0].split(" ")[0], st.without_action_trailer(parts[sha][2])) for sha in on_main + on_comments] == [
        ("set", side_trailers("reviewer")),
        ("create", side_trailers("agent")),
        ("reply", side_trailers("reviewer")),
        ("comment", side_trailers("agent")),
    ]


def test_the_remote_for_ready_is_the_branchs_upstream_never_the_origin(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    third = g.branch_worktree(repo, "third", {"third.txt": "third\n"}, "Add third")
    upstream(repo, "second", "origin")
    g.git(repo.root, "config", "remote.fork.url", "https://reviewer:not-a-secret@example.test/fork/coduck")
    upstream(repo, "third", "fork")

    names = [coduck.opened(coduck(path, "review", "new", note(f"# Open {path.name}\n"))) for path in (repo.worktree, second, third)]

    assert [record_of(store, name).get("remote") for name in names] == [None, {"url": g.ORIGIN, "branch": "second"}, {"url": FORK, "branch": "third"}]


def test_a_branch_pushed_after_the_open_gets_its_remote_at_the_next_write(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    upstream(repo, g.BRANCH, "origin")

    server.act_ok(name, "direct", "reply", thread="conversation", body="Pushed yet?")
    after_the_reviewer = record_of(store, name).get("remote")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Pushed."))
    after_the_author = record_of(store, name).get("remote")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("And again."))
    subjects = [g.commit_info(store, sha).message.split("\n")[0] for sha in g.history(store, g.review_ref(name))[:4]]

    assert after_the_reviewer is None
    assert after_the_author == record_of(store, name)["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}
    assert subjects == [f"reply by {AGENT}", f"reply by {AGENT}", f"remote by {AGENT}", f"reply by {REVIEWER}"]


def test_a_clone_finds_the_remote_by_its_url_whatever_it_calls_it(repo, coduck, server, isolated, note):
    head = g.head(repo.worktree)
    upstream(repo, g.BRANCH, "origin")
    g.fetched(repo.root, f"origin/{g.BRANCH}", head)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    as_origin = server.review(name)["branch"]["remote"]

    g.git(repo.root, "config", "remote.upstream.url", "ssh://git@EXAMPLE.test/coduck.git")
    g.forget_setting(repo.root, "remote.origin.url")
    g.fetched(repo.root, f"upstream/{g.BRANCH}", head)
    g.git(repo.root, "update-ref", "-d", f"refs/remotes/origin/{g.BRANCH}")
    as_upstream = server.review(name)["branch"]["remote"]
    g.git(repo.root, "config", "remote.upstream.url", FORK)
    elsewhere = server.review(name)["branch"]["remote"]

    assert record_of(sf.state_path(isolated), name)["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}
    assert (as_origin, as_upstream, elsewhere) == (f"origin/{g.BRANCH}", f"upstream/{g.BRANCH}", None)


def test_an_upstream_that_is_where_the_branch_started_names_no_remote(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    g.add_setting(repo.root, "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    started = g.add_worktree(repo.root, repo.root.parent / "demo-topic", "topic", "origin/main")
    g.commit_files(started, {"topic.txt": "topic\n"}, "Add a topic")
    here = g.branch_worktree(repo, "here", {"here.txt": "here\n"}, "Add here")
    upstream(repo, "here", ".")
    pushed = g.branch_worktree(repo, "pushed", {"pushed.txt": "pushed\n"}, "Add pushed")
    upstream(repo, "pushed", "origin")

    assert (g.git(repo.root, "config", "branch.topic.remote").strip(), g.git(repo.root, "config", "branch.topic.merge").strip()) == ("origin", "refs/heads/main")

    names = [coduck.opened(coduck(path, "review", "new", note(f"# Open {path.name}\n"))) for path in (started, here, pushed)]

    assert [record_of(store, name).get("remote") for name in names] == [None, None, {"url": g.ORIGIN, "branch": "pushed"}]


def test_an_upstream_set_as_a_url_names_that_url(repo, coduck, isolated, note):
    upstream(repo, g.BRANCH, "https://reviewer:not-a-secret@example.test/fork/coduck.git")

    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    assert record_of(sf.state_path(isolated), name)["remote"] == {"url": f"{FORK}.git", "branch": g.BRANCH}
