"""CoDuck's settings from 1.0.0: coduck.webuser, coduck.cliuser, coduck.runseconds, coduck.runmemory and coduck.rundisk
are read from the state repository's git configuration, where git's own layers apply: the state repository's
configuration, then the user's global one, then the system's. A clone's own configuration is read for none of them, by
the server, by a command wherever it runs, or for the limits of a run.

The tests' environment gives the names as git's environment layer, which stands for the global one; a test about the
state repository's own layer takes that layer away."""

import json

import gitfixtures as g
import runfixtures as rf
import statefixtures as sf
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER

# The environment without the layer that gives the tests their names, so that only the files of git's layers do.
NO_NAMES = {"GIT_CONFIG_COUNT": "0"}


def named(store, repo) -> None:
    """Gives the state repository and the clone names of their own, each its own, in their own configuration."""
    for where, who in ((store, "store"), (repo.root, "clone")):
        g.git(where, "config", CLIUSER, f"{who}-agent")
        g.git(where, "config", WEBUSER, f"{who.capitalize()} Reviewer")


def messages(store, name: str) -> list[tuple[str, str | None, str]]:
    return [(e["author"], e.get("through"), e["body"]) for e in g.read_review(store, name).threads["conversation"] if e["type"] == "message"]


def test_the_names_of_the_state_repository_are_used_and_those_of_a_clone_are_not(repo, coduck, start_server, isolated, note):
    store = sf.state_path(isolated)
    named(store, repo)
    server = start_server(NO_NAMES)

    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION), env=NO_NAMES))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("From the agent."), env=NO_NAMES)
    coduck.ok(repo.worktree, "review", "reply", "-w", "conversation", note("For the reviewer."), env=NO_NAMES)
    server.act_ok(name, "direct", "reply", thread="conversation", body="From the page.")

    assert g.read_review(store, name).review["author"] == "store-agent"
    assert messages(store, name) == [("store-agent", None, "From the agent."), ("Store Reviewer", "store-agent", "For the reviewer."), ("Store Reviewer", None, "From the page.")]
    assert [c.author_name for c in reversed(sf.log(store, g.review_ref(name)))] == ["store-agent", "store-agent", "Store Reviewer", "Store Reviewer"]
    assert server.review(name)["reviewer"] == "Store Reviewer"


def test_a_clones_own_names_are_not_read_where_the_state_repository_has_none(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    g.git(repo.root, "config", CLIUSER, "clone-agent")
    g.git(repo.root, "config", WEBUSER, "Clone Reviewer")

    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("From the agent."))
    server.act_ok(name, "direct", "reply", thread="conversation", body="From the page.")

    assert g.read_review(store, name).review["author"] == AGENT
    assert messages(store, name) == [(AGENT, None, "From the agent."), (REVIEWER, None, "From the page.")]
    assert server.review(name)["reviewer"] == REVIEWER


def test_without_any_setting_the_global_user_name_is_the_reviewers(repo, coduck, start_server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    user = tmp_path / "global.gitconfig"
    user.write_text("[user]\n\tname = Global Name\n")
    only_global = NO_NAMES | {"GIT_CONFIG_GLOBAL": str(user)}
    server = start_server(only_global)

    name = coduck.opened(coduck(repo.worktree, "-n", "page-session", "review", "new", note(g.DESCRIPTION), env=only_global))
    coduck.ok(repo.worktree, "-n", "page-session", "review", "reply", "-w", "conversation", note("For the reviewer."), env=only_global)
    server.act_ok(name, "direct", "reply", thread="conversation", body="From the page.")

    # The clone's own user.name, which every repo of the tests has, is no reviewer's name.
    assert g.git(repo.root, "config", "user.name").strip() == g.OWNER_NAME
    assert messages(store, name) == [("Global Name", "page-session", "For the reviewer."), ("Global Name", None, "From the page.")]
    assert server.review(name)["reviewer"] == "Global Name"


def test_a_command_in_a_clone_and_one_outside_any_repo_read_the_same_names(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    named(store, repo)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION), env=NO_NAMES))
    tid = server.new_thread(name, path="doc.md", side="new", lines=(1, 1), commit=g.head(repo.worktree), body="Why this title?")
    version = coduck.version(tmp_path, "-r", name)
    coduck.ok(tmp_path, "review", "reply", "-r", name, tid, note("It names the guide."), env=NO_NAMES)
    places = {"in the clone": repo.worktree, "outside any repo": tmp_path}

    # Under the clone's own name the reply would be news and the thread would wait on the caller.
    waited = {where: coduck(cwd, "review", "wait", "-r", name, "-s", version, "-t", "1", env=NO_NAMES) for where, cwd in places.items()}
    unanswered = {where: coduck(cwd, "review", "show", "-u", "-j", "-r", name, env=NO_NAMES) for where, cwd in places.items()}
    for where, cwd in places.items():
        coduck.ok(cwd, "review", "reply", "-r", name, "conversation", note(f"Written {where}."), env=NO_NAMES)

    assert [(r.status, r.out) for r in waited.values()] == [(1, "")] * 2
    assert [json.loads(r.out)["threads"] for r in unanswered.values()] == [[], []]
    assert messages(store, name) == [("store-agent", None, "Written in the clone."), ("store-agent", None, "Written outside any repo.")]


def test_a_run_reads_its_limits_from_the_state_repository(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    for key, (in_store, in_clone) in {"coduck.runseconds": ("7", "99"), "coduck.runmemory": ("64M", "1G"), "coduck.rundisk": ("64M", "lots")}.items():
        g.git(store, "config", key, in_store)
        g.git(repo.root, "config", key, in_clone)

    def limits() -> dict:
        found = server.get(f"/api/reviews/{name}/runs", headers=rf.keyed()).expect_ok().json["limits"]
        return {key: found[key] for key in ("seconds", "memory")}

    first = limits()
    g.git(store, "config", "coduck.runseconds", "9")
    g.git(repo.root, "config", "coduck.runseconds", "11")

    assert first == {"seconds": 7, "memory": "64M"}
    assert limits() == {"seconds": 9, "memory": "64M"}


def test_a_server_with_no_name_to_write_as_says_what_to_set_and_where_the_quickstart_shows_it(coduck, tmp_path):
    ran = coduck(tmp_path, "server", "run", "-p", "0", env=NO_NAMES)

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == (
        f"coduck: git has neither {WEBUSER} nor user.name set, and the server needs a name to write as; "
        f"set {WEBUSER} for your user in git, as the Quickstart shows\n"
    )
    assert " " + "-" * 2 not in ran.err
