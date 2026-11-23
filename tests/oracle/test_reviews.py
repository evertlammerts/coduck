"""Rules 1, 2, 11 and 12: a review lives in its ref, no write is lost, the repo list, and who wrote what."""

import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import pairwise
from pathlib import Path

import gitfixtures as g
from conftest import AGENT, CLIUSER, NAMES, REVIEWER, WEBUSER, git_config

TROUBLESHOOTING = (21, 22)


def registered(isolated) -> list[Path]:
    return [Path(line).resolve() for line in isolated.repos_file.read_text().splitlines() if line.strip()]


def test_open_writes_only_the_review_ref(repo, redline, note):
    refs_before = g.refs(repo.root)
    description = note(g.DESCRIPTION)

    result = redline(repo.worktree, "open", description)

    assert result.status == 0, result.err
    refs_after = g.refs(repo.root)
    assert set(refs_after) == set(refs_before) | {"refs/redline/1"}
    assert {name: sha for name, sha in refs_after.items() if name != "refs/redline/1"} == refs_before
    assert g.status(repo.worktree) == ""
    assert g.status(repo.root) == ""
    review = g.read_review(repo.root, 1)
    assert set(review.files) == {"review.json", "PR.md"}
    assert review.description == g.DESCRIPTION
    assert review.review["repo"] == repo.name
    assert review.review["branch"] == "feature"
    assert review.review["base"] == "refs/heads/main"
    assert review.review["title"] == g.TITLE
    assert review.review["author"] == AGENT
    assert review.review["state"] == "open"
    datetime.fromisoformat(review.review["opened"])
    assert g.commit_info(repo.root, "refs/redline/1").parents == []


def test_open_numbers_reviews_in_order(repo, redline, note):
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    third = g.branch_worktree(repo, "third", {"calc.py": "print(1)\n"}, "Rewrite the calculator")

    results = [
        redline(repo.worktree, "open", note(g.DESCRIPTION)),
        redline(second, "open", "-", input="# Rewrite the notes\n"),
        redline(third, "open", note("# Rewrite the calculator\n")),
    ]

    assert [r.status for r in results] == [0, 0, 0], [r.err for r in results]
    assert set(g.refs(repo.root, "refs/redline/")) == {"refs/redline/1", "refs/redline/2", "refs/redline/3"}
    branches = [g.read_review(repo.root, n).review["branch"] for n in (1, 2, 3)]
    assert branches == ["feature", "second", "third"]
    assert g.read_review(repo.root, 2).description == "# Rewrite the notes\n"


def test_concurrent_opens_get_different_numbers(repo, redline, note):
    names = ["one", "two", "three", "four"]
    worktrees = [g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for name in names]
    descriptions = [note(f"# Add {name}\n") for name in names]

    procs = [redline.spawn(wt, "open", desc) for wt, desc in zip(worktrees, descriptions, strict=True)]
    results = [redline.finish(proc, timeout=60) for proc in procs]

    assert [r.status for r in results] == [0, 0, 0, 0], [r.err for r in results]
    assert set(g.refs(repo.root, "refs/redline/")) == {f"refs/redline/{n}" for n in (1, 2, 3, 4)}
    assert sorted(g.read_review(repo.root, n).review["branch"] for n in (1, 2, 3, 4)) == sorted(names)


def test_second_open_review_of_a_branch_is_refused(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    refs_before = g.refs(repo.root)

    result = redline(repo.worktree, "open", note("# The same branch again\n"))

    assert result.status == 1
    assert result.err.strip()
    assert g.refs(repo.root) == refs_before
    assert g.read_review(repo.root, 1).description == g.DESCRIPTION


def test_branch_reused_after_its_review_is_done_gets_a_new_review(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.done(repo.name, 1).expect_ok()
    done = g.rev_parse(repo.root, "refs/redline/1")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")

    result = redline(repo.worktree, "open", note("# Add a fifth note\n"))

    assert result.status == 0, result.err
    second = g.read_review(repo.root, 2)
    assert second.review["branch"] == "feature"
    assert second.review["state"] == "open"
    assert second.description == "# Add a fifth note\n"
    assert g.rev_parse(repo.root, "refs/redline/1") == done
    assert g.read_review(repo.root, 1).review["state"] == "done"


def test_open_on_base_or_detached_head_is_refused(repo, redline, note):
    description = note(g.DESCRIPTION)
    refs_before = g.refs(repo.root)

    detached = redline(repo.root, "open", description)
    g.switch(repo.root, "main")
    on_base = redline(repo.root, "open", description)
    onto_itself = redline(repo.worktree, "open", "-b", "feature", description)

    assert [detached.status, on_base.status, onto_itself.status] == [1, 1, 1]
    assert detached.err.strip() and on_base.err.strip() and onto_itself.err.strip()
    assert g.refs(repo.root) == refs_before
    redline.ok(repo.worktree, "open", description)
    assert set(g.refs(repo.root, "refs/redline/")) == {"refs/redline/1"}


def test_thread_ids_are_eight_hex_digits(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)

    evert = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    redline.ok(repo.worktree, "reply", "conversation", note("Ready for review."))

    review = g.read_review(repo.root, 1)
    agent = review.thread_with("Should mean refuse an empty list?")
    assert re.fullmatch(r"[0-9a-f]{8}", evert)
    assert re.fullmatch(r"[0-9a-f]{8}", agent)
    assert evert != agent
    assert {f"threads/{evert}.jsonl", f"threads/{agent}.jsonl", "threads/conversation.jsonl"} <= set(review.files)
    assert review.messages("conversation") == ["Ready for review."]
    assert "conversation" in {t["id"] for t in server.review(repo.name, 1)["threads"]}


def test_concurrent_replies_both_land(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opened = g.rev_parse(repo.root, "refs/redline/1")
    agent_bodies = [f"Agent reply {i}." for i in range(4)]
    evert_bodies = [f"Evert reply {i}." for i in range(4)]
    agent_files = [note(body) for body in agent_bodies]

    procs = [redline.spawn(repo.worktree, "reply", "conversation", path) for path in agent_files]
    with ThreadPoolExecutor(len(evert_bodies)) as pool:
        responses = list(
            pool.map(lambda body: server.act(repo.name, 1, "direct", "reply", thread="conversation", body=body), evert_bodies)
        )
    results = [redline.finish(proc, timeout=60) for proc in procs]

    assert [r.status for r in results] == [0, 0, 0, 0], [r.err for r in results]
    assert all(resp.ok for resp in responses), [resp.status for resp in responses]
    review = g.read_review(repo.root, 1)
    assert sorted(review.messages("conversation")) == sorted(agent_bodies + evert_bodies)
    chain = g.history(repo.root, "refs/redline/1")
    assert len(chain) == 1 + len(agent_bodies) + len(evert_bodies)
    assert chain[-1] == opened


def test_clashing_ref_update_is_retried(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opened = g.rev_parse(repo.root, "refs/redline/1")
    marker = tmp_path / "clashed"
    g.install_clashing_git(
        tmp_path / "bin",
        worktree=repo.worktree,
        body_file=note("A rival reply that lands first."),
        author="rival-agent",
        marker=marker,
    )
    path = f"{tmp_path / 'bin'}:{os.environ['PATH']}"

    result = redline(repo.worktree, "reply", "conversation", note("The agent's own reply."), env={"PATH": path})

    assert result.status == 0, result.err
    assert marker.exists(), "the command updated no ref through git update-ref, so no clash was made"
    review = g.read_review(repo.root, 1)
    assert review.messages("conversation") == ["A rival reply that lands first.", "The agent's own reply."]
    own, rival, first = g.history(repo.root, "refs/redline/1")
    assert first == opened
    assert g.commit_info(repo.root, own).parents == [rival]
    assert "rival-agent" in g.commit_info(repo.root, rival).message
    assert AGENT in g.commit_info(repo.root, own).message


def test_thread_files_only_grow(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)

    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(21, 22), commit=head, body="Is this paragraph needed?")
    redline.ok(repo.worktree, "reply", tid, note("It is: the first failure confuses everyone."))
    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    redline.ok(repo.worktree, "reopen", tid)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Thanks for the change.")
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    redline.ok(repo.worktree, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))

    versions = [g.read_review(repo.root, 1, rev=sha) for sha in reversed(g.history(repo.root, "refs/redline/1"))]
    for older, newer in pairwise(versions):
        for path, text in older.files.items():
            if path.startswith("threads/"):
                assert path in newer.files, f"{path} vanished in {newer.commit}"
                assert newer.files[path].startswith(text), f"{path} was rewritten in {newer.commit}"
    thread_versions = {v.files[f"threads/{tid}.jsonl"] for v in versions if f"threads/{tid}.jsonl" in v.files}
    assert len(thread_versions) == 4


def test_thread_state_follows_from_events(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    tid = g.read_review(repo.root, 1).thread_with("Should mean refuse an empty list?")

    resolved = server.act(repo.name, 1, "direct", "resolve", thread=tid)

    assert resolved.ok, resolved.body
    assert server.thread(repo.name, 1, tid)["state"] == "resolved"
    assert [e["type"] for e in g.read_review(repo.root, 1).threads[tid]] == ["open", "message", "resolve"]
    assert g.changed_paths(repo.root, "refs/redline/1") == {f"threads/{tid}.jsonl"}

    reopened = redline(repo.worktree, "reopen", tid)

    assert reopened.status == 0, reopened.err
    assert server.thread(repo.name, 1, tid)["state"] == "open"
    assert [e["type"] for e in g.read_review(repo.root, 1).threads[tid]] == ["open", "message", "resolve", "reopen"]
    assert g.changed_paths(repo.root, "refs/redline/1") == {f"threads/{tid}.jsonl"}


def test_open_registers_its_repo_once(repo, redline, note, isolated, tmp_path):
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    other = g.make_repo(tmp_path / "elsewhere", name="other")

    first_open = redline(repo.worktree, "open", note(g.DESCRIPTION))
    second_open = redline(second, "open", note("# Rewrite the notes\n"))

    assert first_open.status == 0, first_open.err
    assert second_open.status == 0, second_open.err
    assert registered(isolated) == [repo.git_dir.resolve()]

    other_open = redline(other.worktree, "open", note(g.DESCRIPTION))

    assert other_open.status == 0, other_open.err
    assert registered(isolated) == [repo.git_dir.resolve(), other.git_dir.resolve()]


def test_server_lists_reviews_of_all_registered_repos(repo, redline, server, note, tmp_path):
    followup = g.branch_worktree(repo, "followup", {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", start="feature")
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(followup, "open", "-b", "feature", note("##  Add a fifth note\n"))
    before = server.reviews()
    redline.ok(other.worktree, "open", note("Change the other repo\n\nA description without a heading.\n"))

    after = server.reviews()

    def rows(listing):
        return {
            (r["repo"], r["number"], r["title"], r["branch"], r["base"], r["state"], r["author"], r["openThreads"], r["drafts"])
            for r in listing["reviews"]
        }

    demo = {
        ("demo", 1, g.TITLE, "feature", "refs/heads/main", "open", AGENT, 0, 0),
        ("demo", 2, "Add a fifth note", "followup", "refs/heads/feature", "open", AGENT, 0, 0),
    }
    assert rows(before) == demo
    assert rows(after) == demo | {("other", 1, "Change the other repo", "feature", "refs/heads/main", "open", AGENT, 0, 0)}
    assert {(r["name"], r["missing"]) for r in after["repos"]} == {("demo", False), ("other", False)}


def test_missing_repo_shows_as_missing(repo, redline, server, note, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))
    shutil.rmtree(other.worktree)
    shutil.rmtree(other.root)

    listing = server.get("/api/reviews")

    assert listing.status == 200
    assert {(r["name"], r["missing"]) for r in listing.json["repos"]} == {("demo", False), ("other", True)}
    assert {(r["repo"], r["number"]) for r in listing.json["reviews"]} == {("demo", 1)}


def test_missing_repo_can_be_removed(repo, redline, server, note, isolated, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))
    shutil.rmtree(other.worktree)
    shutil.rmtree(other.root)

    removed = server.delete("/api/repos/other")

    assert removed.ok, removed.body
    assert registered(isolated) == [repo.git_dir.resolve()]
    assert {r["name"] for r in server.reviews()["repos"]} == {"demo"}


def test_second_repo_with_a_taken_name_is_refused(redline, note, isolated, tmp_path):
    first = g.make_repo(tmp_path / "a")
    second = g.make_repo(tmp_path / "b")
    redline.ok(first.worktree, "open", note(g.DESCRIPTION))

    result = redline(second.worktree, "open", note(g.DESCRIPTION))

    assert result.status == 1
    assert result.err.strip()
    assert g.refs(second.root, "refs/redline/") == {}
    assert registered(isolated) == [first.git_dir.resolve()]


def every_write_command(repo, redline, server, note) -> list[tuple[Path, tuple]]:
    """Arranges a review on which each write command has work to do, in an order in which each succeeds."""
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(21, 22), commit=head, body="Is this paragraph needed?")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    return [
        (second, ("open", note("# Rewrite the notes\n"))),
        (repo.worktree, ("describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))),
        (repo.worktree, ("reply", "conversation", note("A reply from the agent."))),
        (repo.worktree, ("comment", "calc.py:13", note("A question from the agent."))),
        (repo.worktree, ("resolve", tid)),
        (repo.worktree, ("reopen", tid)),
        (repo.worktree, ("pull",)),
        (repo.worktree, ("done",)),
    ]


def test_commands_write_as_the_cliuser(repo, redline, server, note):
    by_default = git_config({WEBUSER: REVIEWER})
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=by_default)
    redline.ok(repo.worktree, "reply", "conversation", note("Written under the default name."), env=by_default)

    redline.ok(repo.worktree, "reply", "conversation", note("Written under the name set."), env=git_config(NAMES | {CLIUSER: "another-agent"}))

    review = g.read_review(repo.root, 1)
    assert review.review["author"] == "agent"
    assert [(e["author"], e["body"]) for e in review.threads["conversation"] if e["type"] == "message"] == [
        ("agent", "Written under the default name."),
        ("another-agent", "Written under the name set."),
    ]
    commits = [g.commit_info(repo.root, sha) for sha in g.history(repo.root, "refs/redline/1")]
    assert [(c.author_name, c.author_email, c.committer_name) for c in commits] == [
        ("another-agent", "", "another-agent"),
        ("agent", "", "agent"),
        ("agent", "", "agent"),
    ]


def test_cliuser_equal_to_the_webuser_is_refused(repo, redline, server, note):
    for cwd, args in every_write_command(repo, redline, server, note):
        refs_before = g.refs(repo.root)
        status_before = g.status(cwd)

        refused = redline(cwd, *args, env=git_config({CLIUSER: REVIEWER, WEBUSER: REVIEWER}))
        refused_under_another_webuser = redline(cwd, *args, env=git_config({CLIUSER: "Ada Reviewer", WEBUSER: "Ada Reviewer"}))
        refused_as_the_user_name = redline(cwd, *args, env=git_config({CLIUSER: g.OWNER_NAME}))

        for result in (refused, refused_under_another_webuser, refused_as_the_user_name):
            assert result.status == 1, args
            assert result.err.strip(), args
        assert g.refs(repo.root) == refs_before, args
        assert g.status(cwd) == status_before, args
        redline.ok(cwd, *args)
        assert g.refs(repo.root) != refs_before, args


def test_events_and_commits_carry_the_author(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opened = g.commit_info(repo.root, "refs/redline/1")
    redline.ok(repo.worktree, "reply", "conversation", note("The agent writes first."))
    agent_reply = g.commit_info(repo.root, "refs/redline/1")
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Evert answers.")
    evert_reply = g.commit_info(repo.root, "refs/redline/1")
    redline.ok(repo.worktree, "comment", "calc.py:13", note("A question from the agent."))
    agent_comment = g.commit_info(repo.root, "refs/redline/1")

    review = g.read_review(repo.root, 1)
    assert review.review["author"] == AGENT
    assert [(e["author"], e["body"]) for e in review.threads["conversation"] if e["type"] == "message"] == [
        (AGENT, "The agent writes first."),
        (REVIEWER, "Evert answers."),
    ]
    comment = review.thread_with("A question from the agent.")
    assert {e["author"] for e in review.threads[comment]} == {AGENT}
    for events in review.threads.values():
        for event in events:
            datetime.fromisoformat(event["at"])
    writers = [(c.author_name, c.author_email, c.committer_name) for c in (opened, agent_reply, evert_reply, agent_comment)]
    assert writers == [(AGENT, "", AGENT), (AGENT, "", AGENT), (REVIEWER, "", REVIEWER), (AGENT, "", AGENT)]
    assert "open" in opened.message
    assert "reply" in agent_reply.message and "reply" in evert_reply.message


def test_describe_replaces_the_description(repo, redline, note):
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second, "open", note("# Rewrite the notes\n"))
    refs_before = g.refs(repo.root)
    described = "# Edit the guide and the calculator\n\nThe notes stay as they are.\n"

    result = redline(repo.worktree, "describe", note(described))

    assert result.status == 0, result.err
    refs_after = g.refs(repo.root)
    assert {name: sha for name, sha in refs_after.items() if name != "refs/redline/1"} == {
        name: sha for name, sha in refs_before.items() if name != "refs/redline/1"
    }
    assert g.commit_info(repo.root, "refs/redline/1").parents == [refs_before["refs/redline/1"]]
    assert g.changed_paths(repo.root, "refs/redline/1") == {"PR.md", "review.json"}
    first = g.read_review(repo.root, 1)
    assert first.description == described
    assert first.review["title"] == "Edit the guide and the calculator"
    assert g.status(repo.worktree) == ""

    named = redline(repo.worktree, "describe", "-r", "2", note("# Rewrite the notes from scratch\n"))

    assert named.status == 0, named.err
    assert g.read_review(repo.root, 2).description == "# Rewrite the notes from scratch\n"
    assert g.read_review(repo.root, 2).review["title"] == "Rewrite the notes from scratch"
    assert g.read_review(repo.root, 1).description == described


def test_list_shows_open_reviews_of_every_registered_repo(repo, redline, note, tmp_path):
    other = g.make_repo(tmp_path / "elsewhere", name="other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))

    result = redline(tmp_path, "list")

    assert result.status == 0, result.err
    for text in ("demo", g.TITLE, "other", "Change the other repo"):
        assert text in result.out
