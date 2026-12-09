"""Rules 456 to 459 of the commands: the remote branch a ready signal checks, in the clone the command runs in, which must
hold the approved commit as the clone's last push or fetch left it; the words of each refusal; the remote the review
records by the action remote just before its first ready; and an upstream that counts only as the branch of its own
name on a remote. CoDuck never pushes or fetches: a push here is git's own, to a bare repository of the test, and a
remote branch the test sets by hand stands for a push to an address where no repository is."""

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, REVIEWER

READY = "ready"
FORK = "https://example.test/fork/coduck"
# The address of the product's origin in another form, which is the same repository.
ORIGIN_BY_SSH = "ssh://git@EXAMPLE.test/coduck.git"


def upstream(repo, branch: str, remote: str, merge: str | None = None) -> None:
    """Gives the branch an upstream, as git push with its option to set one does: the remote, a name or a URL, and the
    branch there, the branch of the same name unless merge names another."""
    g.git(repo.root, "config", f"branch.{branch}.remote", remote)
    g.git(repo.root, "config", f"branch.{branch}.merge", f"refs/heads/{merge or branch}")


def approved(coduck, server, note, worktree, title: str = g.DESCRIPTION) -> tuple[str, str]:
    """Opens the review of the branch checked out in the worktree and approves it; answers its name and the approved
    commit."""
    name = coduck.opened(coduck(worktree, "review", "new", note(title)))
    server.post_all(name, "approve").expect_ok()
    return name, g.head(worktree)


def record_of(store, name: str) -> dict:
    return g.read_review(store, name).review


def subjects(store, name: str, count: int) -> list[str]:
    """The first line of the review ref's newest commits, newest first."""
    return [g.commit_info(store, sha).message.split("\n")[0] for sha in g.history(store, g.review_ref(name))[:count]]


def outcome(result) -> tuple[int, str, str]:
    return result.status, result.out, result.err


def is_ready(name: str) -> tuple[int, str, str]:
    return 0, f"review {name} is ready\n", ""


def refused(words: str) -> tuple[int, str, str]:
    return 1, "", f"coduck: {words}\n"


def not_pushed(remote: str, commit: str, branch: str = g.BRANCH) -> str:
    return f"push the branch first: {remote}/{branch} does not hold the approved commit {commit}; push it, as with git push {remote} {branch}, and give the ready signal again"


def pushed_nowhere(commit: str, branch: str = g.BRANCH) -> str:
    return f"push the branch first: no remote branch {branch} that this clone knows holds the approved commit {commit}; push it, as with git push REMOTE {branch}, and give the ready signal again; a push from another clone shows here after git fetch"


def on_two(commit: str, first: str, second: str) -> str:
    return f"the approved commit {commit} of branch {g.BRANCH} is on {first}/{g.BRANCH} and {second}/{g.BRANCH}; name the remote for the ready signal with -o REMOTE"


def test_a_plain_push_to_one_remote_is_enough_for_ready(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    # Where the branch started, as git worktree add -b sets it from the remote's main: no upstream for Ready, rule 459.
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    upstream(repo, g.BRANCH, "origin", "main")
    fork = g.init_bare(tmp_path / "fork.git")
    g.git(repo.root, "remote", "add", "fork", str(fork))
    name, commit = approved(coduck, server, note, repo.worktree)

    g.git(repo.worktree, "push", "fork", g.BRANCH)
    said = coduck(repo.worktree, "review", "ready")

    assert g.rev_parse(repo.root, f"refs/remotes/fork/{g.BRANCH}") == commit
    assert g.git(repo.root, "config", f"branch.{g.BRANCH}.merge").strip() == "refs/heads/main"
    assert outcome(said) == is_ready(name)
    assert record_of(store, name)["remote"] == {"url": g.git(repo.root, "config", "remote.fork.url").strip(), "branch": g.BRANCH}
    assert server.entry(name)["status"] == READY


def test_the_records_remote_decides_once_it_names_one(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    upstream(repo, g.BRANCH, "origin")
    name, commit = approved(coduck, server, note, repo.worktree)
    named = record_of(store, name)["remote"]
    # The clone calls the record's repository upstream now, and the branch's upstream and the one remote that holds the
    # commit are the fork.
    g.git(repo.root, "config", "remote.upstream.url", ORIGIN_BY_SSH)
    g.forget_setting(repo.root, "remote.origin.url")
    g.git(repo.root, "config", "remote.fork.url", FORK)
    upstream(repo, g.BRANCH, "fork")
    g.pushed(repo.worktree, "fork")
    before = g.commit_of(store, g.review_ref(name))

    not_yet = coduck(repo.worktree, "review", "ready")
    unchanged = g.commit_of(store, g.review_ref(name)) == before
    g.pushed(repo.worktree, "upstream")
    said = coduck(repo.worktree, "review", "ready")

    assert named == {"url": g.ORIGIN, "branch": g.BRANCH}
    assert (outcome(not_yet), unchanged) == (refused(not_pushed("upstream", commit)), True)
    assert outcome(said) == is_ready(name)
    assert record_of(store, name)["remote"] == named
    assert g.commit_info(store, g.review_ref(name)).parents == [before]


def test_an_upstream_of_the_branchs_own_name_decides_where_the_record_names_none(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, commit = approved(coduck, server, note, repo.worktree)
    g.git(repo.root, "config", "remote.fork.url", FORK)
    upstream(repo, g.BRANCH, "fork")
    g.pushed(repo.worktree)
    before = g.refs(store, g.STORED)

    not_yet = coduck(repo.worktree, "review", "ready")
    unchanged = g.refs(store, g.STORED) == before
    g.pushed(repo.worktree, "fork")
    said = coduck(repo.worktree, "review", "ready")

    # Before the push to the fork, origin alone holds the commit, which would decide without the upstream.
    assert (outcome(not_yet), unchanged) == (refused(not_pushed("fork", commit)), True)
    assert outcome(said) == is_ready(name)
    assert record_of(store, name)["remote"] == {"url": FORK, "branch": g.BRANCH}
    assert subjects(store, name, 3) == [f"ready by {AGENT}", f"remote by {AGENT}", f"post by {REVIEWER}"]


def test_two_remotes_holding_the_approved_commit_ask_for_o(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, commit = approved(coduck, server, note, repo.worktree)
    g.git(repo.root, "config", "remote.fork.url", FORK)
    g.pushed(repo.worktree)
    g.pushed(repo.worktree, "fork")
    before = g.refs(store, g.STORED)

    asked = coduck(repo.worktree, "review", "ready")
    unchanged = g.refs(store, g.STORED) == before
    said = coduck(repo.worktree, "review", "ready", "-o", "fork")

    # The design names the two remotes and not their order.
    assert outcome(asked) in {refused(on_two(commit, "fork", "origin")), refused(on_two(commit, "origin", "fork"))}
    assert unchanged
    assert outcome(said) == is_ready(name)
    assert record_of(store, name)["remote"] == {"url": FORK, "branch": g.BRANCH}


def test_o_names_the_remote_and_the_record_follows_it(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    upstream(repo, g.BRANCH, "origin")
    name, _ = approved(coduck, server, note, repo.worktree)
    g.git(repo.root, "config", "remote.fork.url", FORK)
    g.pushed(repo.worktree)
    g.pushed(repo.worktree, "fork")
    by_origin = {"url": g.ORIGIN, "branch": g.BRANCH}

    to_fork = coduck(repo.worktree, "review", "ready", "-o", "fork")
    followed = record_of(store, name)["remote"], subjects(store, name, 2)
    remote_commit = g.commit_info(store, f"{g.review_ref(name)}~1")
    back = coduck(repo.worktree, "review", "ready", "-o", "origin")
    after_back = record_of(store, name)["remote"], subjects(store, name, 3)
    refs = g.refs(store, g.STORED)
    again = coduck(repo.worktree, "review", "ready")

    assert outcome(to_fork) == is_ready(name)
    assert followed == ({"url": FORK, "branch": g.BRANCH}, [f"ready by {AGENT}", f"remote by {AGENT}"])
    assert st.parts_of(remote_commit.message)[1] == {"remote": by_origin}
    # A review that reads ready takes no second ready; -o still records its remote.
    assert outcome(back) == is_ready(name)
    assert after_back == (by_origin, [f"remote by {AGENT}", f"ready by {AGENT}", f"remote by {AGENT}"])
    assert (outcome(again), g.refs(store, g.STORED) == refs) == (is_ready(name), True)
    assert len([e for e in g.read_review(store, name).threads["conversation"] if e["type"] == READY]) == 1


def test_ready_on_a_branch_never_pushed_says_to_push_it_first(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, commit = approved(coduck, server, note, repo.worktree)
    before = g.refs(store, g.STORED)

    never = coduck(repo.worktree, "review", "ready")
    g.fetched(repo.root, f"origin/{g.BRANCH}", g.commit_of(repo.root, "main"))
    behind = coduck(repo.worktree, "review", "ready")
    unchanged = g.refs(store, g.STORED) == before
    g.pushed(repo.worktree)
    said = coduck(repo.worktree, "review", "ready")

    assert [outcome(never), outcome(behind)] == [refused(pushed_nowhere(commit))] * 2
    assert unchanged
    assert outcome(said) == is_ready(name)


def test_ready_checks_the_remote_branches_of_the_clone_it_runs_in(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    name, commit = approved(coduck, server, note, repo.worktree)
    # A second clone of the product, made from the first, whose record of origin's branch holds the approved commit.
    second = tmp_path / "second"
    g.git(tmp_path, "clone", "-q", str(repo.root), str(second))
    g.git(second, "config", "remote.origin.url", g.ORIGIN)
    g.git(second, "checkout", "-q", g.BRANCH)

    in_the_first = coduck(repo.worktree, "review", "ready", "-r", name)
    in_the_second = coduck(second, "review", "ready", "-r", name)

    assert g.rev_parse(second, f"refs/remotes/origin/{g.BRANCH}") == commit
    assert g.rev_parse(repo.root, f"refs/remotes/origin/{g.BRANCH}") is None
    assert outcome(in_the_first) == refused(pushed_nowhere(commit))
    assert outcome(in_the_second) == is_ready(name)
    assert record_of(store, name)["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}


def test_an_upstream_that_is_a_url_no_remote_is_refuses_until_o_names_a_remote(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, _ = approved(coduck, server, note, repo.worktree)
    # Set after the open, as gh sets one for a fork, so that the record names none; origin alone holds the commit.
    upstream(repo, g.BRANCH, "https://reviewer:not-a-secret@example.test/fork/coduck")
    g.pushed(repo.worktree)
    named = record_of(store, name).get("remote")
    before = g.refs(store, g.STORED)

    asked = coduck(repo.worktree, "review", "ready")
    unchanged = g.refs(store, g.STORED) == before
    said = coduck(repo.worktree, "review", "ready", "-o", "origin")

    assert named is None
    words = f"branch {g.BRANCH} has {FORK} as its upstream, and no remote of this clone is that repository; add a remote for it, or name another one with -o REMOTE"
    assert (outcome(asked), unchanged) == (refused(words), True)
    assert outcome(said) == is_ready(name)
    assert record_of(store, name)["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}


def test_each_refusal_of_ready_says_what_to_do(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    _, commit = approved(coduck, server, note, repo.worktree)
    g.fetched(repo.root, f"origin/{g.BRANCH}", g.commit_of(repo.root, "main"))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    upstream(repo, "second", FORK)
    elsewhere, _ = approved(coduck, server, note, second, "# Add second\n")
    g.pushed(second)
    before = g.refs(store, g.STORED)

    found = {
        "-o names no remote of the clone": coduck(repo.worktree, "review", "ready", "-o", "mirror"),
        "the remote chosen lacks the approved commit": coduck(repo.worktree, "review", "ready", "-o", "origin"),
        "the record's URL is no remote of the clone": coduck(second, "review", "ready"),
    }

    assert record_of(store, elsewhere)["remote"] == {"url": FORK, "branch": "second"}
    assert {what: outcome(result) for what, result in found.items()} == {
        "-o names no remote of the clone": refused("this clone has no remote mirror; git remote lists its remotes"),
        "the remote chosen lacks the approved commit": refused(not_pushed("origin", commit)),
        "the record's URL is no remote of the clone": refused(f"review {elsewhere} names {FORK} for the ready signal, and no remote of this clone is that repository; add a remote for it, or name another one with -o REMOTE"),
    }
    assert g.refs(store, g.STORED) == before


def test_the_first_ready_records_the_remote_it_checked_before_its_ready(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, commit = approved(coduck, server, note, repo.worktree)
    start = g.merge_base(repo.root, "main", g.BRANCH)
    before = g.commit_of(store, g.review_ref(name))
    g.pushed(repo.worktree)

    said = coduck(repo.worktree, "review", "ready")
    ready, remote = (g.commit_info(store, rev) for rev in (g.review_ref(name), f"{g.review_ref(name)}~1"))

    assert outcome(said) == is_ready(name)
    assert record_of(store, name)["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}
    assert subjects(store, name, 3) == [f"ready by {AGENT}", f"remote by {AGENT}", f"post by {REVIEWER}"]
    assert (ready.parents, remote.parents) == ([remote.sha], [before])
    assert (g.changed_paths(store, remote.sha), g.changed_paths(store, ready.sha)) == ({"review.json"}, {"threads/conversation.jsonl"})
    assert st.parts_of(remote.message)[1] == {"remote": None}
    for sha in (remote.sha, ready.sha):
        assert st.without_action_trailer(g.trailers(store, sha))[:2] == [f"Head: {commit}", f"Merge-Base: {start}"]
    assert server.entry(name)["status"] == READY


def test_a_refused_ready_records_no_remote(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    upstream(repo, g.BRANCH, "origin")
    named, commit = approved(coduck, server, note, repo.worktree)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    unnamed, other = approved(coduck, server, note, second, "# Add second\n")
    g.git(repo.root, "config", "remote.fork.url", FORK)
    main = g.commit_of(repo.root, "main")
    g.pushed(repo.worktree)
    g.fetched(repo.root, f"fork/{g.BRANCH}", main)
    g.fetched(repo.root, "fork/second", main)
    before = g.refs(store, g.STORED)

    to_fork = coduck(repo.worktree, "review", "ready", "-o", "fork")
    nowhere = coduck(second, "review", "ready")

    assert outcome(to_fork) == refused(not_pushed("fork", commit))
    assert outcome(nowhere) == refused(pushed_nowhere(other, "second"))
    assert g.refs(store, g.STORED) == before
    assert (record_of(store, named)["remote"], record_of(store, unnamed).get("remote")) == ({"url": g.ORIGIN, "branch": g.BRANCH}, None)
    assert [server.entry(n)["status"] for n in (named, unnamed)] == ["approved", "approved"]
