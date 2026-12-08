"""Rule 392: a comment, a reply, a resolve and a reopen on an issue are entries of its comments ref, judged by the
rules of a review's threads: a new thread lands while the thing's file is on main, a reply while its thread exists,
a resolve or a reopen while the thread holds the number of messages it was made over. The first comment on a thing
adds to a ref that exists, so first comments of two instances meet in one ref."""

import entryfixtures as ef
import gitfixtures as g
import logfixtures as lf
import statefixtures as sf

MAIN = sf.MAIN
FILES = sf.PRODUCTS | {"issues/1-a.md": sf.issue("A", text="The text of A."), "issues/2-b.md": sf.issue("B", state="todo")}
COMMENTS = sf.comments_ref("issues", "1-a")
ISSUE = {"kind": "issue", "name": "1-a"}


def comment(coduck, tmp_path, note, issue: str, body: str, env: dict | None = None) -> str:
    """Starts a thread on the issue by the command, on this instance or, with its environment, on another; answers
    its id."""
    named = ("-n", ef.OTHER) if env else ()
    return coduck.ok(tmp_path, *named, "issues", "comment", issue, note(body), env=env).out.split(" ")[1]


def bodies(threads: dict, tid: str) -> list[str]:
    return [event["body"] for event in threads[tid] if event["type"] == "message"]


def test_first_comments_on_one_issue_made_on_two_instances_meet_in_one_ref(coduck, isolated, note, tmp_path):
    store = ef.offline(isolated, FILES)
    other = ef.other_instance(store, tmp_path)

    mine = comment(coduck, tmp_path, note, "1-a", "Made here first.")
    first = g.commit_of(store, COMMENTS)
    version = g.version_of(store, COMMENTS)
    my_thread = sf.comment_files(store, "issues", "1-a")[f"threads/{mine}.jsonl"]
    theirs = comment(coduck, tmp_path, note, "1-a", "Made there first.", other.env)
    came = ef.came_in(store, other, COMMENTS)
    ef.replayed(tmp_path, COMMENTS)
    files = sf.comment_files(store, "issues", "1-a")
    threads = sf.comment_threads(store, "issues", "1-a")

    assert (g.commit_info(store, first).parents, g.commit_info(store, came).parents) == ([], [])
    assert ef.after(store, COMMENTS) == [came, sf.comment_tip(store, "issues", "1-a")]
    assert g.version_of(store, COMMENTS) == version
    assert files == sf.comment_files(store, "issues", "1-a", came) | {f"threads/{mine}.jsonl": my_thread}
    assert (bodies(threads, mine), bodies(threads, theirs)) == (["Made here first."], ["Made there first."])
    assert g.commit_of(store, lf.copy_of(COMMENTS)) == came
    assert lf.pending_ids(COMMENTS) == [version]
    assert ef.held() == []


def test_a_reply_lands_while_its_thread_exists_on_a_ref_another_instance_moved(coduck, server, isolated, note, tmp_path):
    store = ef.offline(isolated, FILES)
    tid = comment(coduck, tmp_path, note, "1-a", "Does the log keep it?")
    opened = sf.comment_tip(store, "issues", "1-a")
    # The other instance holds the thread as the remote took it.
    other = ef.other_instance(store, tmp_path)

    coduck.ok(tmp_path, "-n", ef.OTHER, "issues", "reply", "1-a", tid, note("It does."), env=other.env)
    mine = server.comment("issues", "1-a", "reply", thread=tid, body="Then the replay finds it.").expect_ok().json["version"]
    came = ef.came_in(store, other, COMMENTS)
    ef.replayed(tmp_path, COMMENTS)

    # The thread the remote holds already is passed over, and the reply made again on what came in.
    assert ef.after(store, COMMENTS) == [opened, came, sf.comment_tip(store, "issues", "1-a")]
    assert g.version_of(store, COMMENTS) == mine
    assert bodies(sf.comment_threads(store, "issues", "1-a"), tid) == ["Does the log keep it?", "It does.", "Then the replay finds it."]
    assert lf.pending_ids(COMMENTS) == [mine]
    assert ef.held() == []


def test_a_resolve_of_a_comment_thread_that_missed_a_message_is_held_back(coduck, isolated, note, tmp_path):
    store = ef.offline(isolated, FILES)
    missed = comment(coduck, tmp_path, note, "1-a", "Is the state right?")
    quiet = comment(coduck, tmp_path, note, "1-a", "Is the title right?")
    other = ef.other_instance(store, tmp_path)

    coduck.ok(tmp_path, "-n", ef.OTHER, "issues", "reply", "1-a", missed, note("It is not."), env=other.env)
    coduck.ok(tmp_path, "issues", "resolve", "1-a", missed)
    held_one = g.version_of(store, COMMENTS)
    coduck.ok(tmp_path, "issues", "resolve", "1-a", quiet)
    landed = g.version_of(store, COMMENTS)
    came = ef.came_in(store, other, COMMENTS)
    ef.replayed(tmp_path, COMMENTS)
    threads = sf.comment_threads(store, "issues", "1-a")

    assert g.commit_info(store, COMMENTS).parents == [came]
    assert g.version_of(store, COMMENTS) == landed
    assert [[event["type"] for event in threads[tid]] for tid in (missed, quiet)] == [["open", "message", "message"], ["open", "message", "resolve"]]
    assert ef.held() == [(held_one, "resolve", ISSUE, [f"a message came in on thread {missed}; read it and resolve it again"])]
    assert lf.pending_ids(COMMENTS) == [landed]


def test_a_reply_whose_thread_is_held_back_is_held_back_with_it(coduck, isolated, note, tmp_path):
    store = ef.offline(isolated, FILES)
    first = sf.head(store)
    other_ref = sf.comments_ref("issues", "2-b")
    thing = {"kind": "issue", "name": "2-b"}

    comment(coduck, tmp_path, note, "2-b", "Is B wanted?")
    taken = g.commit_of(store, other_ref)
    earlier = g.version_of(store, other_ref)
    coduck.ok(tmp_path, "issues", "set", "1-a", "state", "todo")
    on_main = g.version_of(store, MAIN)
    tid = comment(coduck, tmp_path, note, "2-b", "Is B still wanted?")
    opened = g.version_of(store, other_ref)
    coduck.ok(tmp_path, "issues", "reply", "2-b", tid, note("Say so here."))
    replied = g.version_of(store, other_ref)
    # Rule 392: a new thread needs the thing's file on main as the replay builds it, and a hand took it away there;
    # the remote holds the first thread on B.
    theirs = ef.came_in_on_main(store, first, {"issues/2-b.md": None})
    lf.fetched(store, other_ref, taken)
    ef.replayed(tmp_path, MAIN, other_ref)
    held = ef.held()
    now = coduck(tmp_path, "issues", "comment", "2-b", note("Made now."))

    assert g.commit_info(store, MAIN).parents == [theirs]
    assert g.version_of(store, MAIN) == on_main
    assert g.commit_of(store, other_ref) == g.commit_of(store, lf.copy_of(other_ref)) == taken
    assert [(eid, kind, what) for eid, kind, what, _ in held] == [(replied, "reply", thing), (opened, "comment", thing)]
    # Made now, a new thread on a thing whose file main lacks is refused at once, with the words it is held with.
    assert sf.outcome(now) == (1, "", "coduck: there is no issue 2-b\n")
    assert [reasons for *_, reasons in held] == [[f"thread {tid} is held back with the entry that opened it"], ["there is no issue 2-b"]]
    assert lf.pending_ids(MAIN) == [on_main]
    assert lf.entry_ids() == [earlier, on_main, opened, replied]
