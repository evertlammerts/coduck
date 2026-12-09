"""Rules 1, 2 and 12: a review lives in its ref, no write is lost, and who wrote what."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import pairwise
from pathlib import Path

import gitfixtures as g
import statefixtures as sf
from conftest import (
    AGENT,
    CLIUSER,
    NAMES,
    PRODUCT,
    REVIEWER,
    WEBUSER,
    git_config,
    rival_git,
)

TROUBLESHOOTING = (21, 22)
NAME = "1-coduck:feature"


def test_open_writes_only_the_review_ref(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    refs_before, store_before = g.refs(repo.root), g.refs(store)
    description = note(g.DESCRIPTION)

    result = coduck(repo.worktree, "review", "new", description)

    name = coduck.opened(result)
    store_after = g.refs(store)
    assert set(store_after) == set(store_before) | {g.review_ref(name)}
    assert {ref: sha for ref, sha in store_after.items() if ref != g.review_ref(name)} == store_before
    assert g.refs(repo.root) == refs_before
    assert g.status(repo.worktree) == ""
    assert g.status(repo.root) == ""
    review = g.read_review(store, name)
    assert set(review.files) == {"review.json", "PR.md"}
    assert review.description == g.DESCRIPTION
    # The clone is a fact of this machine, kept in its registry and not in the record, rule 360.
    assert "clone" not in review.review
    assert json.loads((isolated.state / "coduck" / "clones.json").read_text())["clones"] == {PRODUCT: [str(repo.git_dir.resolve())]}
    assert review.review["branch"] == "feature"
    assert review.review["base"] == "main"
    assert review.review["title"] == g.TITLE
    assert review.review["author"] == AGENT
    assert review.review["state"] == "open"
    datetime.fromisoformat(review.review["opened"])
    assert g.commit_info(store, g.review_ref(name)).parents == []


def test_open_gives_reviews_ids_in_order(repo, coduck, isolated, note):
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    third = g.branch_worktree(repo, "third", {"calc.py": "print(1)\n"}, "Rewrite the calculator")
    store = sf.state_path(isolated)

    results = [
        coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)),
        coduck(second, "review", "new", "-", input="# Rewrite the notes\n"),
        coduck(third, "review", "new", note("# Rewrite the calculator\n")),
    ]

    names = [coduck.opened(r) for r in results]
    assert names == [NAME, "1-coduck:second", "1-coduck:third"]
    assert set(g.stored(store)) == set(names)
    branches = [g.read_review(store, n).review["branch"] for n in names]
    assert branches == ["feature", "second", "third"]
    assert g.read_review(store, names[1]).description == "# Rewrite the notes\n"


def test_concurrent_opens_get_different_ids(repo, coduck, isolated, note):
    names = ["one", "two", "three", "four"]
    worktrees = [g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for name in names]
    descriptions = [note(f"# Add {name}\n") for name in names]
    store = sf.state_path(isolated)

    procs = [coduck.spawn(wt, "review", "new", desc) for wt, desc in zip(worktrees, descriptions, strict=True)]
    results = [coduck.finish(proc, timeout=60) for proc in procs]

    assert [r.status for r in results] == [0, 0, 0, 0], [r.err for r in results]
    opened = [coduck.opened(r) for r in results]
    assert set(g.stored(store)) == set(opened)
    assert opened == [f"1-coduck:{name}" for name in names]
    assert sorted(g.read_review(store, n).review["branch"] for n in opened) == sorted(names)


def test_second_open_review_of_a_branch_is_refused(repo, coduck, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    refs_before = (g.refs(repo.root), g.refs(store))

    result = coduck(repo.worktree, "review", "new", note("# The same branch again\n"))

    assert result.status == 1
    assert result.err.strip()
    assert (g.refs(repo.root), g.refs(store)) == refs_before
    assert g.read_review(store, name).description == g.DESCRIPTION


def test_branch_reused_after_its_review_is_done_gets_a_new_review(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    server.done(name).expect_ok()
    done = g.rev_parse(store, g.review_ref(name))
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")

    result = coduck(repo.worktree, "review", "new", note("# Add a fifth note\n"))

    assert coduck.opened(result) == "1-coduck:feature:2"
    second = g.read_review(store, coduck.opened(result))
    assert second.review["branch"] == "feature"
    assert second.review["state"] == "open"
    assert second.description == "# Add a fifth note\n"
    assert g.rev_parse(store, g.review_ref(name)) == done
    assert g.read_review(store, name).review["state"] == "done"


def test_open_on_base_or_detached_head_is_refused(repo, coduck, isolated, note):
    description = note(g.DESCRIPTION)
    store = sf.state_path(isolated)
    refs_before = (g.refs(repo.root), g.refs(store))

    detached = coduck(repo.root, "review", "new", description)
    g.switch(repo.root, "main")
    on_base = coduck(repo.root, "review", "new", description)
    onto_itself = coduck(repo.worktree, "review", "new", "-b", "feature", description)

    assert [detached.status, on_base.status, onto_itself.status] == [1, 1, 1]
    assert detached.err.strip() and on_base.err.strip() and onto_itself.err.strip()
    assert (g.refs(repo.root), g.refs(store)) == refs_before
    assert coduck.opened(coduck(repo.worktree, "review", "new", description)) == NAME
    assert set(g.stored(store)) == {NAME}


def test_thread_ids_are_eight_hex_digits(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)

    eva = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for review."))

    review = g.read_review(sf.state_path(isolated), name)
    agent = review.thread_with("Should mean refuse an empty list?")
    assert re.fullmatch(r"[0-9a-f]{8}", eva)
    assert re.fullmatch(r"[0-9a-f]{8}", agent)
    assert eva != agent
    assert {f"threads/{eva}.jsonl", f"threads/{agent}.jsonl", "threads/conversation.jsonl"} <= set(review.files)
    assert review.messages("conversation") == ["Ready for review."]
    assert "conversation" in {t["id"] for t in server.review(name)["threads"]}


def test_concurrent_replies_both_land(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    opened = g.rev_parse(store, g.review_ref(name))
    agent_bodies = [f"Agent reply {i}." for i in range(4)]
    eva_bodies = [f"Eva reply {i}." for i in range(4)]
    agent_files = [note(body) for body in agent_bodies]

    procs = [coduck.spawn(repo.worktree, "review", "reply", "conversation", path) for path in agent_files]
    with ThreadPoolExecutor(len(eva_bodies)) as pool:
        responses = list(
            pool.map(lambda body: server.act(name, "direct", "reply", thread="conversation", body=body), eva_bodies)
        )
    results = [coduck.finish(proc, timeout=60) for proc in procs]

    assert [r.status for r in results] == [0, 0, 0, 0], [r.err for r in results]
    assert all(resp.ok for resp in responses), [resp.status for resp in responses]
    review = g.read_review(store, name)
    assert sorted(review.messages("conversation")) == sorted(agent_bodies + eva_bodies)
    chain = g.history(store, g.review_ref(name))
    assert len(chain) == 1 + len(agent_bodies) + len(eva_bodies)
    assert chain[-1] == opened


def test_clashing_ref_update_is_retried(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    opened = g.rev_parse(store, g.review_ref(name))
    env, marker = rival_git(tmp_path, repo.worktree, "review", "reply", "conversation", note("A rival reply that lands first."))

    result = coduck(repo.worktree, "review", "reply", "conversation", note("The agent's own reply."), env=env)

    assert result.status == 0, result.err
    assert marker.exists(), "the command updated no ref through git update-ref, so no clash was made"
    review = g.read_review(store, name)
    assert review.messages("conversation") == ["A rival reply that lands first.", "The agent's own reply."]
    own, rival, first = g.history(store, g.review_ref(name))
    assert first == opened
    assert g.commit_info(store, own).parents == [rival]
    assert "rival-agent" in g.commit_info(store, rival).message
    assert AGENT in g.commit_info(store, own).message


def test_thread_files_only_grow(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)

    tid = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=head, body="Is this paragraph needed?")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It is: the first failure confuses everyone."))
    server.act_ok(name, "direct", "resolve", thread=tid)
    coduck.ok(repo.worktree, "review", "reopen", tid)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Thanks for the change.")
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    coduck.ok(repo.worktree, "review", "text", note(g.DESCRIPTION + "\nOne more paragraph.\n"))

    versions = [g.read_review(store, name, rev=sha) for sha in reversed(g.history(store, g.review_ref(name)))]
    for older, newer in pairwise(versions):
        for path, text in older.files.items():
            if path.startswith("threads/"):
                assert path in newer.files, f"{path} vanished in {newer.commit}"
                assert newer.files[path].startswith(text), f"{path} was rewritten in {newer.commit}"
    thread_versions = {v.files[f"threads/{tid}.jsonl"] for v in versions if f"threads/{tid}.jsonl" in v.files}
    assert len(thread_versions) == 4


def test_thread_state_follows_from_events(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    tid = g.read_review(store, name).thread_with("Should mean refuse an empty list?")

    resolved = server.act(name, "direct", "resolve", thread=tid)

    assert resolved.ok, resolved.body
    assert server.thread(name, tid)["state"] == "resolved"
    assert [e["type"] for e in g.read_review(store, name).threads[tid]] == ["open", "message", "resolve"]
    assert g.changed_paths(store, g.review_ref(name)) == {f"threads/{tid}.jsonl"}

    reopened = coduck(repo.worktree, "review", "reopen", tid)

    assert reopened.status == 0, reopened.err
    assert server.thread(name, tid)["state"] == "open"
    assert [e["type"] for e in g.read_review(store, name).threads[tid]] == ["open", "message", "resolve", "reopen"]
    assert g.changed_paths(store, g.review_ref(name)) == {f"threads/{tid}.jsonl"}


def test_server_lists_the_reviews_of_every_clone(repo, coduck, server, note, tmp_path):
    followup = g.branch_worktree(repo, "followup", {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", start="feature")
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    coduck.ok(followup, "review", "new", "-b", "feature", note("##  Add a fifth note\n"))
    before = server.reviews()
    coduck.ok(other.worktree, "review", "new", note("Change the other repo\n\nA description without a heading.\n"))

    after = server.reviews()

    def rows(listing):
        return {
            (r["name"], r["clone"]["path"], r["title"], r["branch"], r["base"], r["state"], r["author"], r["openThreads"], r["drafts"])
            for r in listing["reviews"]
        }

    demo = {
        (NAME, str(repo.git_dir.resolve()), g.TITLE, "feature", "main", "open", AGENT, 0, 0),
        ("1-coduck:followup", str(repo.git_dir.resolve()), "Add a fifth note", "followup", "feature", "open", AGENT, 0, 0),
    }
    assert rows(before) == demo
    assert rows(after) == demo | {("1-coduck:work", str(other.git_dir.resolve()), "Change the other repo", "work", "main", "open", AGENT, 0, 0)}


def every_write_command(repo, coduck, server, note) -> list[tuple[Path, tuple]]:
    """Arranges a review on which each write command has work to do, in an order in which each succeeds."""
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=head, body="Is this paragraph needed?")
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    return [
        (second, ("review", "new", note("# Rewrite the notes\n"))),
        (repo.worktree, ("review", "text", note(g.DESCRIPTION + "\nOne more paragraph.\n"))),
        (repo.worktree, ("review", "reply", "conversation", note("A reply from the agent."))),
        (repo.worktree, ("review", "comment", "calc.py:13", note("A question from the agent."))),
        (repo.worktree, ("review", "resolve", tid)),
        (repo.worktree, ("review", "reopen", tid)),
        (repo.worktree, ("review", "pull")),
        (repo.worktree, ("review", "done")),
    ]


def test_commands_write_as_the_cliuser(repo, coduck, server, isolated, note):
    by_default = git_config({WEBUSER: REVIEWER})
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION), env=by_default))
    store = sf.state_path(isolated)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Written under the default name."), env=by_default)

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Written under the name set."), env=git_config(NAMES | {CLIUSER: "another-agent"}))

    review = g.read_review(store, name)
    assert review.review["author"] == "agent"
    assert [(e["author"], e["body"]) for e in review.threads["conversation"] if e["type"] == "message"] == [
        ("agent", "Written under the default name."),
        ("another-agent", "Written under the name set."),
    ]
    commits = [g.commit_info(store, sha) for sha in g.history(store, g.review_ref(name))]
    assert [(c.author_name, c.author_email, c.committer_name) for c in commits] == [
        ("another-agent", "", "another-agent"),
        ("agent", "", "agent"),
        ("agent", "", "agent"),
    ]


def test_cliuser_equal_to_the_webuser_is_refused(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    # Without coduck.webuser the web user's name is the user.name that git gives the state repository.
    g.git(store, "config", "user.name", g.OWNER_NAME)
    for cwd, args in every_write_command(repo, coduck, server, note):
        refs_before = (g.refs(repo.root), g.refs(store))
        status_before = g.status(cwd)

        refused = coduck(cwd, *args, env=git_config({CLIUSER: REVIEWER, WEBUSER: REVIEWER}))
        refused_under_another_webuser = coduck(cwd, *args, env=git_config({CLIUSER: "Ada Reviewer", WEBUSER: "Ada Reviewer"}))
        refused_as_the_user_name = coduck(cwd, *args, env=git_config({CLIUSER: g.OWNER_NAME}))

        for result in (refused, refused_under_another_webuser, refused_as_the_user_name):
            assert result.status == 1, args
            assert result.err.strip(), args
        assert (g.refs(repo.root), g.refs(store)) == refs_before, args
        assert g.status(cwd) == status_before, args
        coduck.ok(cwd, *args)
        assert (g.refs(repo.root), g.refs(store)) != refs_before, args


def test_events_and_commits_carry_the_author(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    ref = g.review_ref(name)
    opened = g.commit_info(store, ref)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("The agent writes first."))
    agent_reply = g.commit_info(store, ref)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Eva answers.")
    eva_reply = g.commit_info(store, ref)
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("A question from the agent."))
    agent_comment = g.commit_info(store, ref)

    review = g.read_review(store, name)
    assert review.review["author"] == AGENT
    assert [(e["author"], e["body"]) for e in review.threads["conversation"] if e["type"] == "message"] == [
        (AGENT, "The agent writes first."),
        (REVIEWER, "Eva answers."),
    ]
    comment = review.thread_with("A question from the agent.")
    assert {e["author"] for e in review.threads[comment]} == {AGENT}
    for events in review.threads.values():
        for event in events:
            datetime.fromisoformat(event["at"])
    writers = [(c.author_name, c.author_email, c.committer_name) for c in (opened, agent_reply, eva_reply, agent_comment)]
    assert writers == [(AGENT, "", AGENT), (AGENT, "", AGENT), (REVIEWER, "", REVIEWER), (AGENT, "", AGENT)]
    assert "open" in opened.message
    assert "reply" in agent_reply.message and "reply" in eva_reply.message


def test_describe_replaces_the_description(repo, coduck, isolated, note):
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_name = coduck.opened(coduck(second, "review", "new", note("# Rewrite the notes\n")))
    store = sf.state_path(isolated)
    ref = g.review_ref(name)
    refs_before, clone_before = g.refs(store), g.refs(repo.root)
    described = "# Edit the guide and the calculator\n\nThe notes stay as they are.\n"

    result = coduck(repo.worktree, "review", "text", note(described))

    assert result.status == 0, result.err
    refs_after = g.refs(store)
    assert {ref_name: sha for ref_name, sha in refs_after.items() if ref_name != ref} == {ref_name: sha for ref_name, sha in refs_before.items() if ref_name != ref}
    assert g.refs(repo.root) == clone_before
    assert g.commit_info(store, ref).parents == [refs_before[ref]]
    assert g.changed_paths(store, ref) == {"PR.md", "review.json"}
    first = g.read_review(store, name)
    assert first.description == described
    assert first.review["title"] == "Edit the guide and the calculator"
    assert g.status(repo.worktree) == ""

    named = coduck(repo.worktree, "review", "text", "-r", second_name, note("# Rewrite the notes from scratch\n"))

    assert named.status == 0, named.err
    assert g.read_review(store, second_name).description == "# Rewrite the notes from scratch\n"
    assert g.read_review(store, second_name).review["title"] == "Rewrite the notes from scratch"
    assert g.read_review(store, name).description == described


def test_list_shows_the_open_reviews_of_every_clone(repo, coduck, note, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    g.git(other.worktree, "branch", "-m", "work")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    other_name = coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n")))

    result = coduck(tmp_path, "review", "list")

    assert result.status == 0, result.err
    for text in (name, g.TITLE, other_name, "Change the other repo"):
        assert text in result.out
