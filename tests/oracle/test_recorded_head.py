"""Rules 354 to 356 and 359: the span a review records, its head and its merge base, which a write of the author's side
records first when the branch moved ahead and which the explicit action head records on request; the state that
reads the recorded head while the code shows the clone's branch; the base kept as a branch name and resolved by each
clone; and the span a done freezes."""

import json

import gitfixtures as g
import gitstarts as gs
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, REVIEWER

NEEDS_INPUT, APPROVED = "needs-input", "approved"
FIFTH = {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}
OTHER_HEAD = "the branch here is at another commit than the review recorded; the author's next write records it"


def recorded(store, name: str) -> tuple[str | None, str | None]:
    """The head and the merge base the review's record holds."""
    record = g.read_review(store, name).review
    return record["head"], record["mergeBase"]


def subjects(store, name: str, count: int) -> list[str]:
    """The first line of the review ref's newest commits, newest first."""
    return [g.commit_info(store, sha).message.split("\n")[0] for sha in g.history(store, g.review_ref(name))[:count]]


def head_moved(name: str) -> str:
    return f"the recorded head of review {name} moved meanwhile, on another machine: the code diverged; reconcile the branch and write again"


def test_a_write_of_the_author_records_a_head_that_moved_ahead_first(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)
    later = g.commit_files(repo.worktree, FIFTH, "Add a fifth note")
    before = recorded(store, name)

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A fifth note is in."))
    head_commit = g.history(store, g.review_ref(name))[1]

    assert before == (first, start)
    assert recorded(store, name) == (later, start)
    assert subjects(store, name, 3) == [f"reply by {AGENT}", f"head by {AGENT}", f"open review {name} by {AGENT}"]
    assert g.changed_paths(store, head_commit) == {"review.json"}
    assert st.without_action_trailer(g.trailers(store, head_commit))[:2] == [f"Head: {later}", f"Merge-Base: {start}"]
    assert st.without_action_trailer(g.trailers(store, g.review_ref(name)))[:2] == [f"Head: {later}", f"Merge-Base: {start}"]


def test_a_branch_behind_the_recorded_head_records_nothing(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    start = g.merge_base(repo.root, "main", g.BRANCH)
    later = g.commit_files(repo.worktree, FIFTH, "Add a fifth note")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A fifth note is in."))
    g.drop_last_commit(repo.worktree)

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Dropped it again here."))

    assert recorded(store, name) == (later, start)
    assert subjects(store, name, 3) == [f"reply by {AGENT}", f"reply by {AGENT}", f"head by {AGENT}"]
    assert st.without_action_trailer(g.trailers(store, g.review_ref(name)))[:2] == [f"Head: {later}", f"Merge-Base: {start}"]


def test_the_server_never_records_a_rebased_branch_and_a_command_does(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first = g.head(repo.worktree)
    moved_main = g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    rebased = g.rebase(repo.worktree)

    server.act_ok(name, "direct", "reply", thread="conversation", body="Rebased?")
    after_the_server = recorded(store, name)[0], server.review(name)["relation"]
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Rebased on main."))

    assert after_the_server == (first, "diverged")
    assert recorded(store, name) == (rebased, moved_main)
    assert subjects(store, name, 3) == [f"reply by {AGENT}", f"head by {AGENT}", f"reply by {REVIEWER}"]


def test_a_head_recorded_over_a_base_changed_meanwhile_is_held_back(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    g.create_branch(repo.root, "stable", "main")
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    on_the_remote = coduck.opened(coduck(second, "review", "new", "-b", "origin/main", note("# Add an unrelated file\n")))
    shown = st.head_over(server.review(name))
    coduck.ok(repo.worktree, "review", "set", "base", "stable")
    # Branches rewritten, which no turn of the server records (rule 354), so that the head stays for the request.
    later = g.replace_last_commit(repo.worktree, FIFTH, "Add a fifth note")
    g.replace_last_commit(second, {"extra.txt": "more\n"}, "Add more")
    before = [g.commit_of(store, g.review_ref(n)) for n in (name, on_the_remote)]
    without_its_remote = {key: value for key, value in st.head_over(server.review(on_the_remote)).items() if key != "baseRemote"}

    refused = [server.post(f"{server.at(n)}/head", {"over": over}) for n, over in ((name, shown), (on_the_remote, without_its_remote))]
    unchanged = [g.commit_of(store, g.review_ref(n)) for n in (name, on_the_remote)], recorded(store, name)
    taken = [st.record_head(server, n) for n in (name, on_the_remote)]

    assert [(r.status, r.json["error"]) for r in refused] == [(409, head_moved(n)) for n in (name, on_the_remote)]
    assert unchanged == (before, (shown["head"], shown["mergeBase"]))
    assert [t.status for t in taken] == [200, 200], [t.body for t in taken]
    assert recorded(store, name) == (later, shown["mergeBase"])
    assert g.read_review(store, name).review["base"] == "stable"


def test_a_head_is_news_for_no_one(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")
    seen = server.entry(name)
    version = coduck.version(repo.worktree)
    # The branch rewritten each time, which no turn of the server records (rule 354): the explicit head and the
    # author's write record it.
    g.replace_last_commit(repo.worktree, FIFTH, "Add a fifth note")
    st.record_head(server, name).expect_ok()
    g.replace_last_commit(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note")
    coduck.ok(repo.worktree, "review", "add", "labels", "page")

    waits = [coduck(repo.worktree, *named, "review", "wait", "-s", version, "-t", "1") for named in ((), ("-n", "another-session"))]
    news = server.get(f"{server.at(name)}/news?seenVersion={seen['version']}&seenHead={seen['head']}").json

    assert subjects(store, name, 3) == [f"labels by {AGENT}", f"head by {AGENT}", f"head by {REVIEWER}"]
    assert [w.status for w in waits] == [1, 1], [w.out for w in waits]
    assert news["actions"] == 0
    assert server.entry(name)["new"] == ["commits"]


def test_the_state_reads_the_recorded_head_and_the_code_shows_the_clones_branch(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first = g.head(repo.worktree)
    server.post_all(name, "approve").expect_ok()
    # The branch rewritten, which no turn of the server records (rule 354), so that the recorded head stays until the
    # author's next write.
    later = g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Add a file")

    view, entry = server.review(name), server.entry(name)
    shown = json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)
    kept = recorded(store, name)[0]
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("One more file."))
    after_the_write = server.review(name)

    assert (view["status"], entry["status"], shown["status"]) == (APPROVED, APPROVED, APPROVED)
    assert (view["head"], view["recorded"]["head"], kept) == (later, first, first)
    assert "extra.txt" in {f["path"] for f in view["files"]}
    assert view["refusals"]["approve"] == OTHER_HEAD
    assert (after_the_write["status"], after_the_write["recorded"]["head"], after_the_write["refusals"]["approve"]) == (NEEDS_INPUT, later, None)


def test_a_machine_without_the_branch_shows_the_recorded_span(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)
    server.post_all(name, "approve").expect_ok()
    before = server.review(name)
    g.detach(repo.worktree)
    g.delete_branch(repo.root, g.BRANCH)

    view, entry = server.review(name), server.entry(name)

    assert (view["head"], view["mergeBase"], view["status"], view["relation"]) == (first, start, APPROVED, "same")
    assert view["files"] == before["files"]
    assert [c["sha"] for c in view["commits"]] == [first]
    assert (entry["head"], entry["status"]) == (first, APPROVED)


def test_every_view_says_how_the_shown_head_stands_to_the_recorded_one(repo, coduck, start_server, isolated, note):
    # A server without the turns of its sync, which would record the branch ahead below before it is read (rule 354).
    server = start_server(argv=gs.quiet_server())
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    pruned = coduck.opened(coduck(second, "review", "new", note("# Add an unrelated file\n")))
    lost = g.head(second)
    g.remove_worktree(repo, second)
    g.delete_branch(repo.root, "second")
    g.prune_unreachable(repo.root)

    def views(review: str) -> list[tuple]:
        shown = json.loads(coduck.ok(repo.root, "review", "show", "-r", review, "-j").out)
        return [(found["recorded"], found["relation"]) for found in (server.review(review), server.entry(review), shown)]

    found = {"same": views(name)}
    later = g.commit_files(repo.worktree, FIFTH, "Add a fifth note")
    found["ahead"] = views(name)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A fifth note is in."))
    g.drop_last_commit(repo.worktree)
    found["behind"] = views(name)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "zeta\n"}, "Add another note")
    found["diverged"] = views(name)
    found["none"] = views(pruned)

    assert found == {
        "same": [({"head": first, "mergeBase": start}, "same")] * 3,
        "ahead": [({"head": first, "mergeBase": start}, "ahead")] * 3,
        "behind": [({"head": later, "mergeBase": start}, "behind")] * 3,
        "diverged": [({"head": later, "mergeBase": start}, "diverged")] * 3,
        "none": [({"head": lost, "mergeBase": start}, "none")] * 3,
    }


def test_a_remote_base_is_found_by_the_remote_whose_url_fits_and_a_local_base_is_the_local_branch(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    fetched = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", fetched)
    local = g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    g.merge_into_branch(repo.worktree, "main")
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second", start=g.BRANCH)
    names = [
        coduck.opened(coduck(repo.worktree, "review", "new", "-b", "origin/main", note(g.DESCRIPTION))),
        coduck.opened(coduck(second, "review", "new", "-b", "main", note("# Add second\n"))),
    ]

    def resolved() -> list[tuple]:
        return [(view["mergeBase"], view["baseRef"]) for view in map(server.review, names)]

    found = {"as opened": resolved()}
    g.git(repo.root, "config", "remote.upstream.url", "ssh://git@EXAMPLE.test/coduck.git")
    g.forget_setting(repo.root, "remote.origin.url")
    g.fetched(repo.root, "upstream/main", fetched)
    g.git(repo.root, "update-ref", "-d", "refs/remotes/origin/main")
    found["the remote called otherwise"] = resolved()
    g.git(repo.root, "config", "remote.upstream.url", "https://example.test/elsewhere")
    found["no remote that fits"] = resolved()
    g.delete_branch(repo.root, "main")
    found["no local branch"] = resolved()
    records = [g.read_review(store, name).review for name in names]

    assert [(r["base"], r.get("baseRemote"), r["mergeBase"]) for r in records] == [("main", g.ORIGIN, fetched), ("main", None, local)]
    assert found == {
        "as opened": [(fetched, "refs/remotes/origin/main"), (local, "refs/heads/main")],
        "the remote called otherwise": [(fetched, "refs/remotes/upstream/main"), (local, "refs/heads/main")],
        "no remote that fits": [(None, None), (local, "refs/heads/main")],
        "no local branch": [(None, None), (None, None)],
    }


def test_a_change_of_base_records_the_new_merge_base(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)
    later = g.commit_files(repo.worktree, FIFTH, "Add a fifth note")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A fifth note is in."))
    g.create_branch(repo.root, "partial", first)
    g.fetched(repo.root, "origin/main", first)

    def changed() -> tuple:
        review = g.read_review(store, name)
        moved = review.threads["conversation"][-1]
        return (
            recorded(store, name),
            review.review.get("baseRemote"),
            st.without_action_trailer(g.trailers(store, g.review_ref(name)))[:2],
            (moved["from"], moved.get("fromRemote"), moved["to"], moved.get("toRemote")),
        )

    coduck.ok(repo.worktree, "review", "set", "base", "partial")
    by_the_command = changed()
    server.post(f"{server.at(name)}/base", {"base": "main"}).expect_ok()
    by_the_server = changed()
    server.post(f"{server.at(name)}/base", {"base": "origin/main"}).expect_ok()
    to_the_remote = changed()

    assert by_the_command == ((later, first), None, [f"Head: {later}", f"Merge-Base: {first}"], ("main", None, "partial", None))
    assert by_the_server == ((later, start), None, [f"Head: {later}", f"Merge-Base: {start}"], ("partial", None, "main", None))
    assert to_the_remote == ((later, first), g.ORIGIN, [f"Head: {later}", f"Merge-Base: {first}"], ("main", None, "main", g.ORIGIN))


def test_done_records_the_recorded_span(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    start = g.commit_of(repo.root, "main")
    by_the_server = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first = g.head(repo.worktree)
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    by_the_author = coduck.opened(coduck(second, "review", "new", note("# Add an unrelated file\n")))
    # Branches that no turn of the server records (rule 354): one behind its recorded head, and one whose last commit
    # was replaced, which a write of the author records first.
    g.drop_last_commit(repo.worktree)
    moved = g.replace_last_commit(second, {"extra.txt": "more\n"}, "Add more")

    server.done(by_the_server).expect_ok()
    coduck.ok(second, "review", "done")
    finished = [g.read_review(store, name).review for name in (by_the_server, by_the_author)]
    view = server.review(by_the_server)

    assert [(r["doneBase"], r["doneHead"]) for r in finished] == [(start, first), (start, moved)]
    assert subjects(store, by_the_author, 2) == [f"done by {AGENT}", f"head by {AGENT}"]
    assert (view["head"], view["mergeBase"], [c["sha"] for c in view["commits"]]) == (first, start, [first])


def test_a_head_after_done_does_not_land(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)
    server.done(name).expect_ok()
    g.commit_files(repo.worktree, FIFTH, "Add a fifth note")
    before = g.commit_of(store, g.review_ref(name))

    explicit = st.record_head(server, name)
    unchanged = g.commit_of(store, g.review_ref(name))
    coduck.ok(repo.worktree, "review", "reply", "-r", name, "conversation", note("A fifth note came after the done."))
    record = g.read_review(store, name).review

    assert (explicit.status, explicit.json["error"]) == (409, f"review {name} is done: commits after a done belong to the branch's next round")
    assert unchanged == before
    assert subjects(store, name, 2) == [f"reply by {AGENT}", f"done by {REVIEWER}"]
    assert (record["head"], record["mergeBase"], record["doneHead"], record["doneBase"]) == (first, start, first, start)
