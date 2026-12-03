"""Rule 59: a session posts a message for the reviewer with -w on reply and comment. The message is the reviewer's
write and records which session posted it; every reading of the sides takes it as the reviewer's, and for wait and
show -u it is the posting session's own."""

import argparse
import json
import time
from datetime import UTC, datetime

import gitfixtures as g
from coduck import cli
from conftest import (
    AGENT,
    CLIUSER,
    REVIEWER,
    VERSION,
    WEBUSER,
    git_config,
    review_problems,
    validators,
)

FORMAT = 4
# The format this version writes, which a review of format 3 reaches through the step to FORMAT.
CURRENT = 7
TROUBLESHOOTING = (21, 22)
HOUR = 3600
SESSION = "author-session"
FORK = "fork-session"
AS_SESSION = ("-n", SESSION)
AS_FORK = ("-n", FORK)
NEEDS_INPUT, READY = "needs-input", "ready"


def open_early(repo, coduck, note) -> None:
    """Opens the review under the session's name after making the branch's one commit an hour old, so that no branch
    commit is at or after a write of the reviewer's unless the test makes one."""
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))


def version(repo, number: int = 1) -> str:
    return g.commit_of(repo.root, f"refs/coduck/{number}")


def listed(server, repo, number: int = 1) -> dict:
    (found,) = [r for r in server.reviews()["reviews"] if (r["repo"], r["number"]) == (repo.name, number)]
    return found


def state(server, repo) -> tuple[str | None, list[str]]:
    """The review's state and what is new in it for the reviewer."""
    entry = listed(server, repo)
    return entry["status"], entry["new"]


def status(server, repo) -> str | None:
    return listed(server, repo)["status"]


def new(server, repo) -> tuple[list[str], datetime | None]:
    """What is new for the reviewer, and since when."""
    entry = listed(server, repo)
    return entry["new"], None if entry["newSince"] is None else datetime.fromisoformat(entry["newSince"])


def acted(repo) -> int:
    """The committer time of the review ref's newest commit."""
    return g.committer_time(repo.root, "refs/coduck/1")


def second(when: int) -> datetime:
    return datetime.fromtimestamp(when, UTC)


def news(server, repo, **seen: str) -> dict:
    query = "&".join(f"{name}={value}" for name, value in seen.items())
    answer = server.get(f"/api/reviews/{repo.name}/1/news?{query}")
    assert answer.status == 200, answer.body
    return answer.json


def added_events(repo, before: str) -> dict[str, list[dict]]:
    """The events each thread gained since the review's version before, without their times."""
    now, was = g.read_review(repo.root, 1).threads, g.read_review(repo.root, 1, before).threads
    found = {tid: events[len(was.get(tid, [])) :] for tid, events in now.items()}
    return {tid: [{k: v for k, v in e.items() if k != "at"} for e in events] for tid, events in found.items() if events}


def waiting(coduck, cwd, *named: str) -> list[str]:
    """The threads that show -u lists as waiting on the caller that the options before the command's name give."""
    return sorted(t["id"] for t in json.loads(coduck.ok(cwd, *named, "show", "-u", "-j").out)["threads"])


def test_a_session_posts_a_reply_and_a_thread_for_the_reviewer(repo, coduck, server, note):
    coduck.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", "feature")
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    new_line = {"path": "calc.py", "side": "new", "startLine": 13, "endLine": 13, "commit": head}
    old_line = {"path": "doc.md", "side": "old", "startLine": removed, "endLine": removed, "commit": start}
    posts = [
        (FORK, AS_FORK, ("reply", "-w", tid), "Status 1, as we agreed.", None),
        (FORK, AS_FORK, ("comment", "-w", "calc.py:13"), "Refuse an empty list.", (new_line, ["    return sum(values) / len(values)"])),
        (AGENT, (), ("reply", "-w", "conversation"), "Under the default name.", None),
        (AGENT, (), ("comment", "-w", f"doc.md:{removed}", "old"), "Keep this line.", (old_line, ["Run the command in a worktree. Read what it prints."])),
    ]

    for poster, named, args, body, opening in posts:
        before = version(repo)
        printed = coduck.ok(repo.worktree, *named, *args, note(body))
        commit = g.commit_info(repo.root, "refs/coduck/1")
        added = added_events(repo, before)
        (thread,) = added
        said = {"author": REVIEWER, "role": "reviewer", "through": poster}

        assert printed.out == ("reply: review 1\n" if opening is None else f"comment: review 1, thread {thread}\n"), args
        assert (commit.parents, commit.author_name, commit.author_email, commit.committer_name) == ([before], REVIEWER, "", REVIEWER), args
        assert commit.message == f"{args[0]} by {REVIEWER}\n\nHead: {head}\nMerge-Base: {start}\nRole: reviewer\nThrough: {poster}\nCoduck: {VERSION}\n", args
        assert f"Through: {poster}" in g.trailers(repo.root, commit.sha), args
        if opening is None:
            assert added == {args[2]: [{"type": "message", **said, "body": body}]}, args
        else:
            anchor, lines = opening
            assert added == {thread: [{"type": "open", **said, "anchor": anchor, "lines": lines}, {"type": "message", **said, "body": body}]}, args

    assert [e.get("through") for e in g.read_review(repo.root, 1).threads[tid]] == [None, None, FORK]


def test_a_message_posted_for_the_reviewer_is_the_reviewers_write(repo, coduck, server, note):
    open_early(repo, coduck, note)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, *AS_SESSION, "reply", tid, note("Which status do you want?"))
    asked = state(server, repo)
    seen = listed(server, repo)
    before = version(repo)
    author_waits = coduck.spawn(repo.worktree, *AS_SESSION, "wait", "-s", before, "-t", "30")

    coduck.ok(repo.worktree, *AS_FORK, "reply", "-w", tid, note("Status 1, as we agreed."))
    posted = state(server, repo)
    woke = coduck.finish(author_waits, timeout=20)
    fork_from_before = coduck(repo.worktree, *AS_FORK, "wait", "-s", before, "-t", "2")
    fork_from_its_own = coduck(repo.worktree, *AS_FORK, "wait", "-t", "2")

    assert asked == (NEEDS_INPUT, ["messages"])
    assert posted == (NEEDS_INPUT, [])
    assert news(server, repo, seenVersion=seen["version"], seenHead=seen["head"]) == {"commits": 0, "actions": 0}
    assert woke.status == 0, woke.err
    assert "Status 1, as we agreed." in woke.out
    assert [(r.status, r.out) for r in (fork_from_before, fork_from_its_own)] == [(1, "")] * 2
    assert waiting(coduck, repo.worktree, *AS_SESSION) == [tid]
    assert waiting(coduck, repo.worktree) == [tid]
    assert waiting(coduck, repo.worktree, *AS_FORK) == []

    server.post_all(repo.name, 1, "approve").expect_ok()
    coduck.ok(repo.worktree, *AS_SESSION, "ready")
    said_ready = state(server, repo)
    before = version(repo)
    author_waits = coduck.spawn(repo.worktree, *AS_SESSION, "wait", "-s", before, "-t", "30")
    coduck.ok(repo.worktree, *AS_FORK, "comment", "-w", "calc.py:13", note("Refuse an empty list before it lands."))
    question = g.read_review(repo.root, 1).thread_with("Refuse an empty list before it lands.")
    after_the_post = state(server, repo)
    woke = coduck.finish(author_waits, timeout=20)
    fork = coduck(repo.worktree, *AS_FORK, "wait", "-s", before, "-t", "2")

    assert said_ready == (READY, ["ready"])
    assert after_the_post == (READY, ["ready"])
    assert woke.status == 0, woke.err
    assert "Refuse an empty list before it lands." in woke.out
    assert (fork.status, fork.out) == (1, "")
    assert waiting(coduck, repo.worktree, *AS_SESSION) == sorted([tid, question])
    assert waiting(coduck, repo.worktree, *AS_FORK) == ["conversation"]

    coduck.ok(repo.worktree, *AS_SESSION, "reply", question, note("Done in the next commit."))

    assert state(server, repo) == (READY, ["messages"])
    assert waiting(coduck, repo.worktree, *AS_FORK) == sorted(["conversation", question])


def test_a_message_posted_for_the_reviewer_is_no_look_at_the_review(repo, coduck, server, note):
    open_early(repo, coduck, note)
    opened = datetime.fromisoformat(g.read_review(repo.root, 1).review["opened"])
    coduck.ok(repo.worktree, *AS_SESSION, "reply", "conversation", note("Ready for a look."))
    coduck.ok(repo.worktree, *AS_FORK, "reply", "-w", "conversation", note("We looked at it together."))
    coduck.ok(repo.worktree, *AS_FORK, "comment", "-w", "calc.py:13", note("Refuse an empty list."))

    assert new(server, repo) == (["unreviewed"], opened)

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Seen.")
    g.wait_past(acted(repo))
    committed_at = g.committer_time(repo.root, g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note"))
    coduck.ok(repo.worktree, *AS_SESSION, "reply", "conversation", note("The fifth note is in."))
    before_the_post = new(server, repo)
    coduck.ok(repo.worktree, *AS_FORK, "reply", "-w", "conversation", note("Fine, as we discussed."))

    assert before_the_post == (["messages", "commits"], second(committed_at))
    assert new(server, repo) == (["commits"], second(committed_at))

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Seen the note.")
    g.wait_past(acted(repo))
    coduck.ok(repo.worktree, *AS_SESSION, "describe", note(g.DESCRIPTION + "\nThe notes gain a fifth item.\n"))
    described_at = acted(repo)
    coduck.ok(repo.worktree, *AS_SESSION, "reply", "conversation", note("The description says so now."))
    before_the_post = new(server, repo)
    coduck.ok(repo.worktree, *AS_FORK, "reply", "-w", "conversation", note("Good, as we discussed."))

    assert before_the_post == (["messages", "updated"], second(described_at))
    assert new(server, repo) == (["updated"], second(described_at))

    server.post_all(repo.name, 1, "approve").expect_ok()
    coduck.ok(repo.worktree, *AS_SESSION, "ready")
    said_ready = acted(repo)
    ready = status(server, repo), new(server, repo)
    coduck.ok(repo.worktree, *AS_FORK, "reply", "-w", "conversation", note("One more thing, as we discussed."))

    assert ready == (READY, (["ready"], second(said_ready)))
    assert (status(server, repo), new(server, repo)) == (READY, (["ready"], second(said_ready)))

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Seen it all.")

    assert new(server, repo) == ([], None)


def test_a_through_trailer_counts_only_beside_the_reviewers_role(repo, coduck, note):
    coduck.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    record = g.read_review(repo.root, 1).review
    before = version(repo)
    # Commits by other hands, whose trailers no CoDuck wrote.
    for trailers in (f"Role: agent\nThrough: {FORK}\n", f"Through: {FORK}\n"):
        g.rewrite_review(repo.root, 1, record, message=f"rewrite by other hands\n\n{trailers}")

    from_before = coduck(repo.worktree, *AS_FORK, "wait", "-s", before, "-t", "2")
    from_its_own = coduck(repo.worktree, *AS_FORK, "wait", "-t", "2")

    assert [(r.status, r.out.count("rewrite by other hands")) for r in (from_before, from_its_own)] == [(0, 2)] * 2

    coduck.ok(repo.worktree, *AS_FORK, "reply", "-w", "conversation", note("Posted for the reviewer."))

    assert coduck(repo.worktree, *AS_FORK, "wait", "-t", "2").status == 1


def test_a_finished_review_takes_a_reply_posted_for_the_reviewer_and_no_thread(repo, coduck, server, note):
    coduck.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    server.done(repo.name, 1).expect_ok()
    before = version(repo)

    threads = [coduck(repo.worktree, *AS_FORK, "comment", "-r", "1", *given, "calc.py:13", note("Too late for a thread.")) for given in ((), ("-w",))]

    assert [(r.status, r.out, r.err) for r in threads] == [(1, "", "coduck: the review is done and takes only messages, notes and a change of project now\n")] * 2
    assert version(repo) == before

    coduck.ok(repo.worktree, *AS_FORK, "reply", "-r", "1", "-w", "conversation", note("It landed, as we agreed."))
    last = g.read_review(repo.root, 1).threads["conversation"][-1]

    assert (last["type"], last["author"], last["role"], last["through"]) == ("message", REVIEWER, "reviewer", FORK)
    assert g.read_review(repo.root, 1).review["state"] == "done"


def test_only_messages_can_be_posted_for_the_reviewer(repo, coduck, server, note, tmp_path):
    coduck.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post_all(repo.name, 1, "approve").expect_ok()
    g.create_branch(repo.root, "stable", "main")
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    archive = g.init_bare(tmp_path / "archive.git")
    bundle = tmp_path / "reviews.bundle"
    others = {
        "open": (second, (note("# Add second\n"),)),
        "describe": (repo.worktree, (note(g.DESCRIPTION + "\nOne more paragraph.\n"),)),
        "base": (repo.worktree, ("stable",)),
        "project": (repo.worktree, ("coduck-through",)),
        "resolve": (repo.worktree, (tid,)),
        "reopen": (repo.worktree, (tid,)),
        "pull": (repo.worktree, ()),
        "ready": (repo.worktree, ()),
        "note": (repo.worktree, (note("Waits for nothing."),)),
        "done": (repo.worktree, ()),
        "show": (repo.worktree, ()),
        "wait": (repo.worktree, ("-t", "0")),
        "list": (repo.worktree, ()),
        "bundle": (repo.worktree, (bundle,)),
        "push": (repo.worktree, (archive,)),
        "register": (repo.worktree, ()),
        "migrate": (repo.worktree, ()),
        "serve": (repo.worktree, ("-p", "0")),
        "skill": (repo.worktree, ()),
        "version": (repo.worktree, ()),
        "key": (repo.worktree, ()),
        "products": (repo.worktree, ("new", "-t", "CoDuck")),
        "projects": (repo.worktree, ("list",)),
        "issues": (repo.worktree, ("set", "1", "state", "todo")),
        "problems": (repo.worktree, ()),
        "remote": (repo.worktree, ()),
    }
    (commands,) = [action.choices for action in cli.parser()._actions if isinstance(action, argparse._SubParsersAction)]
    refs_before = g.refs(repo.root)
    status_before = g.status(repo.worktree)

    refused = {name: coduck(cwd, *AS_SESSION, name, "-w", *args, timeout=20) for name, (cwd, args) in others.items()}
    before_the_name = coduck(repo.worktree, *AS_SESSION, "-w", "reply", "conversation", note("Before the command's name."))
    by_the_page = [server.act(repo.name, 1, mode, "reply", thread="conversation", body="Through a name.", through=SESSION).status for mode in ("direct", "scratch")]

    assert sorted(commands) == sorted([*others, "reply", "comment"])
    assert {name: (r.status, r.out) for name, r in refused.items()} == dict.fromkeys(others, (2, ""))
    assert [name for name, r in refused.items() if "unrecognized arguments: -w" not in r.err] == []
    assert (before_the_name.status, "unrecognized arguments: -w" in before_the_name.err) == (2, True)
    assert by_the_page == [400, 400]
    assert server.drafts(repo.name, 1) == []
    assert g.refs(repo.root) == refs_before
    assert g.status(repo.worktree) == status_before
    assert not bundle.exists()

    replied = coduck(repo.worktree, *AS_SESSION, "reply", "-w", "conversation", note("For the reviewer."))
    commented = coduck(repo.worktree, *AS_SESSION, "comment", "-w", "calc.py:13", note("For the reviewer too."))

    assert [(r.status, r.err) for r in (replied, commented)] == [(0, "")] * 2
    assert [e["role"] for e in g.read_review(repo.root, 1).threads["conversation"] if e["type"] == "message"] == ["reviewer"]


def test_posting_for_the_reviewer_needs_the_reviewers_name(repo, coduck, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    g.forget_identity(repo.root)
    names_of_the_repos = git_config({CLIUSER: AGENT})
    named = ("-r", f"{repo.name}/1")
    coduck.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION), env=names_of_the_repos)
    refs_before = g.refs(repo.root)

    nameless = [
        coduck(repo.worktree, *AS_FORK, "reply", "-w", "conversation", note("For the reviewer."), env=names_of_the_repos),
        coduck(repo.worktree, *AS_FORK, "comment", "-w", "calc.py:13", note("For the reviewer."), env=names_of_the_repos),
        coduck(other.worktree, *AS_FORK, "reply", "-w", *named, "conversation", note("From a repo with a user name."), env=names_of_the_repos),
        coduck(outside, *AS_FORK, "-C", repo.worktree, "reply", "-w", "conversation", note("From elsewhere."), env=names_of_the_repos),
    ]

    assert [(r.status, r.out) for r in nameless] == [(1, "")] * 4
    assert [r.err for r in nameless if not ("-w" in r.err and WEBUSER in r.err and "user.name" in r.err)] == []
    assert g.refs(repo.root) == refs_before

    g.git(repo.root, "config", WEBUSER, "Ada")
    as_the_reviewer = coduck(repo.worktree, "-n", "ada", "reply", "-w", "conversation", note("Under the reviewer's own name."), env=names_of_the_repos)

    assert as_the_reviewer.status == 1
    assert "-n" in as_the_reviewer.err and WEBUSER in as_the_reviewer.err
    assert g.refs(repo.root) == refs_before

    from_the_other_repo = coduck(other.worktree, *AS_FORK, "reply", "-w", *named, "conversation", note("From a repo with a user name."), env=names_of_the_repos)
    from_elsewhere = coduck(outside, *AS_FORK, "-C", repo.worktree, "reply", "-w", "conversation", note("From elsewhere."), env=names_of_the_repos)

    assert [(r.status, r.err) for r in (from_the_other_repo, from_elsewhere)] == [(0, "")] * 2
    posted = [e for e in g.read_review(repo.root, 1).threads["conversation"] if e["type"] == "message"]
    assert [(e["author"], e["role"], e["through"], e["body"]) for e in posted] == [("Ada", "reviewer", FORK, text) for text in ("From a repo with a user name.", "From elsewhere.")]
    assert g.commit_info(repo.root, "refs/coduck/1").author_name == "Ada"


def test_show_names_who_posted_for_the_reviewer(repo, coduck, server, note):
    coduck.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    before = version(repo)
    coduck.ok(repo.worktree, *AS_FORK, "reply", "-w", tid, note("Status 1, as we agreed."))
    coduck.ok(repo.worktree, *AS_FORK, "comment", "-w", "calc.py:13", note("Refuse an empty list."))
    review = g.read_review(repo.root, 1)
    question = review.thread_with("Refuse an empty list.")
    asked, replied = review.threads[question][-1]["at"], review.threads[tid][-1]["at"]

    shown = coduck.ok(repo.worktree, *AS_SESSION, "show").out.splitlines()
    unanswered = coduck.ok(repo.worktree, *AS_SESSION, "show", "-u").out.splitlines()
    waited = coduck.ok(repo.worktree, *AS_SESSION, "wait", "-s", before, "-t", "5").out.splitlines()
    as_json = json.loads(coduck.ok(repo.worktree, *AS_SESSION, "show", "-j").out)
    posted = sorted(f"{REVIEWER} (through {FORK}) at {at}:" for at in (asked, replied))

    for printed in (shown, unanswered, waited):
        assert sorted(line.strip() for line in printed if "(through " in line) == posted
    assert f"  {REVIEWER} at {review.threads[tid][1]['at']}:" in shown
    assert f"thread {question} on calc.py, line 13, open, now line 13" in unanswered
    assert {t["id"]: [(e["type"], e["author"], e["role"], e.get("through")) for e in t["events"]] for t in as_json["threads"]} == {
        tid: [("open", REVIEWER, "reviewer", None), ("message", REVIEWER, "reviewer", None), ("message", REVIEWER, "reviewer", FORK)],
        question: [("open", REVIEWER, "reviewer", FORK), ("message", REVIEWER, "reviewer", FORK)],
    }


def test_migration_to_format_4_changes_only_the_format(repo, coduck, server, note):
    kinds = ["ready with a pending edit and a note", "done", "replaced edits"]
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, f"b{n}", {f"b{n}.txt": f"b{n}\n"}, f"Add b{n}") for n in range(2, len(kinds) + 1)}
    threads = {}
    for n, path in worktrees.items():
        coduck.ok(path, *AS_SESSION, "open", "-p", "coduck-format", note(f"# Review {n}\n"))
        threads[n] = server.new_thread(repo.name, n, path="doc.md" if n == 1 else f"b{n}.txt", side="new", lines=(1, 1), commit=g.head(path), body="Still needed?")
        coduck.ok(path, *AS_SESSION, "reply", threads[n], note("Yes."))
    server.act_ok(repo.name, 1, "scratch", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post_all(repo.name, 1, "approve", "Fine.").expect_ok()
    coduck.ok(repo.worktree, *AS_SESSION, "ready")
    server.post(f"/api/reviews/{repo.name}/1/notes", {"text": "Waits for review demo/2."}).expect_ok()
    server.done(repo.name, 2).expect_ok()
    head = g.head(worktrees[3])
    first = server.act_ok(repo.name, 3, "direct", "edit", path="b3.txt", commit=head, text="b3\nmore\n").json["edit"]
    server.act_ok(repo.name, 3, "direct", "edit", path="b3.txt", commit=head, text="b3\nmore\nstill more\n", replaces=[first])
    coduck.ok(worktrees[3], *AS_SESSION, "pull")
    coduck.ok(worktrees[3], *AS_FORK, "reply", "-w", threads[3], note("Keep it, as we agreed."))
    listed_before = {n: {k: v for k, v in listed(server, repo, n).items() if k not in ("version", "id")} for n in worktrees}
    tips = {n: g.as_format_3(repo.root, n) for n in worktrees}
    before = {n: g.read_review(repo.root, n) for n in worktrees}

    assert [b.review["format"] for b in before.values()] == [3] * len(kinds)
    assert review_problems(repo.git_dir) == []
    assert [e for b in before.values() for events in b.threads.values() for e in events if "through" in e] == []
    assert [line for n in worktrees for sha in g.history(repo.root, f"refs/coduck/{n}") for line in g.trailers(repo.root, sha) if line.startswith("Through:")] == []
    assert before[3].threads[threads[3]][-1] | {"at": ""} == {"type": "message", "author": REVIEWER, "role": "reviewer", "at": "", "body": "Keep it, as we agreed."}

    coduck.ok(repo.worktree, "migrate")

    after = {n: g.read_review(repo.root, n) for n in worktrees}
    added = {n: g.history(repo.root, f"refs/coduck/{n}")[: g.history(repo.root, f"refs/coduck/{n}").index(tip)] for n, tip in tips.items()}
    assert {n: len(commits) for n, commits in added.items()} == dict.fromkeys(worktrees, CURRENT - 3)
    assert [g.commit_info(repo.root, commits[0]).message.split("\n")[0] for commits in added.values()] == ["migrate by coduck"] * len(kinds)
    assert {n: g.read_review(repo.root, n, commits[-1]).review for n, commits in added.items()} == {n: b.review | {"format": FORMAT} for n, b in before.items()}
    assert {n: a.review for n, a in after.items()} == {n: b.review | {"format": CURRENT} for n, b in before.items()}
    assert {n: {p: t for p, t in a.files.items() if p != "review.json"} for n, a in after.items()} == {n: {p: t for p, t in b.files.items() if p != "review.json"} for n, b in before.items()}
    assert {n: {k: v for k, v in listed(server, repo, n).items() if k not in ("version", "id")} for n in worktrees} == listed_before
    assert (listed_before[1]["status"], listed_before[1]["noteCount"]) == (READY, 1)
    assert review_problems(repo.git_dir) == []

    coduck.ok(repo.worktree, *AS_FORK, "reply", "-w", threads[1], note("Not needed after all."))
    coduck.ok(repo.worktree, *AS_FORK, "comment", "-w", "calc.py:13", note("Refuse an empty list."))
    review = g.read_review(repo.root, 1)
    message = review.threads[threads[1]][-1]
    (opening,) = [events[0] for events in review.threads.values() if events[0].get("through")]
    resolve = {"type": "resolve", "author": REVIEWER, "role": "reviewer", "through": FORK, "at": message["at"]}
    third, fourth = validators(3), validators(FORMAT)
    assert third is not None and fourth is not None

    for event in (message, opening):
        assert (event["type"], event["through"]) in (("message", FORK), ("open", FORK))
        assert list(third["event"].iter_errors(event)) != [], event["type"]
        assert list(fourth["event"].iter_errors(event)) == [], event["type"]
        assert list(fourth["event"].iter_errors({k: v for k, v in event.items() if k != "through"})) == [], event["type"]
        for wrong in ({"role": "agent"}, {"through": "a <name>"}, {"through": ""}, {"through": " fork"}):
            assert list(fourth["event"].iter_errors(event | wrong)) != [], (event["type"], wrong)
        assert list(fourth["event"].iter_errors({k: v for k, v in event.items() if k != "role"})) != [], event["type"]
    assert list(fourth["event"].iter_errors(resolve)) != []
    assert list(fourth["event"].iter_errors({k: v for k, v in resolve.items() if k != "through"})) == []
