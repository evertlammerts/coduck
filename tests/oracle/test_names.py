"""Rules 41 to 44: a command can say who writes, the agent's side is everyone but the reviewer, and redline's own
texts name no person and no machine."""

import argparse
import itertools
import json
import re
import time
from datetime import datetime
from pathlib import Path

import gitfixtures as g
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER, Server, git_config
from redline import cli

TROUBLESHOOTING = (21, 22)
HOUR = 3600
SESSION = "names-worker"
OTHER = "tasks-worker"
AS_SESSION = ("-n", SESSION)
AS_OTHER = ("-n", OTHER)
MALFORMED = ["", "an\nagent", "an\ragent", "an <agent>", "agent>", "agent ", " agent", "'agent'", "\\agent", "agent:"]
ROOT = Path(__file__).resolve().parents[2]
PEOPLE = ("evert", "lammerts", "ewoerd")
PERSONAL = (*PEOPLE, "box", "herdr", "claude", "codex")


def elsewhere(tmp_path: Path) -> Path:
    """A new folder outside every repo, where a command starts."""
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    return folder


def version(repo, number: int = 1) -> str:
    return g.commit_of(repo.root, f"refs/redline/{number}")


def acted(repo, number: int = 1) -> int:
    """The committer time of the review ref's newest commit."""
    return g.committer_time(repo.root, f"refs/redline/{number}")


def waiting(redline, cwd: Path, *before: str, named: tuple[str, ...] = ()) -> list[str]:
    """The threads that show -u lists as waiting on the caller, the options before the command's name given."""
    return sorted(t["id"] for t in json.loads(redline.ok(cwd, *before, "show", *named, "-u", "-j").out)["threads"])


def listed(server, repo, number: int = 1) -> dict:
    (found,) = [r for r in server.reviews()["reviews"] if (r["repo"], r["number"]) == (repo.name, number)]
    return found


def turn(entry: dict) -> tuple[str | None, list[str] | None]:
    return entry["turn"], entry.get("reasons")


def said_at(repo, thread: str, body: str) -> datetime:
    (found,) = [e["at"] for e in g.read_review(repo.root, 1).threads[thread] if e["type"] == "message" and e["body"] == body]
    return datetime.fromisoformat(found)


def news(server, repo, **seen: str) -> dict:
    query = "&".join(f"{name}={value}" for name, value in seen.items())
    answer = server.get(f"/api/reviews/{repo.name}/1/news" + (f"?{query}" if query else ""))
    assert answer.status == 200, answer.body
    return answer.json


def write_commands(repo, redline, server, note, tmp_path: Path) -> list[tuple[Path, tuple]]:
    """Arranges a review on which each kind of write command has work to do, in an order in which each succeeds;
    the review is open from a second branch so that every command here, open included, writes to the same repo."""
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Is this paragraph needed?")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    g.create_branch(repo.root, "stable", "main")
    return [
        (second, ("open", note("# Rewrite the notes\n"))),
        (repo.worktree, ("describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))),
        (repo.worktree, ("reply", "conversation", note("A reply from the agent."))),
        (repo.worktree, ("comment", "calc.py:13", note("A question from the agent."))),
        (repo.worktree, ("base", "stable")),
        (repo.worktree, ("project", "redline-names")),
        (repo.worktree, ("resolve", tid)),
        (repo.worktree, ("reopen", tid)),
        (repo.worktree, ("pull",)),
        (repo.worktree, ("done",)),
    ]


def test_a_command_writes_under_the_name_it_is_given(repo, redline, server, note, tmp_path):
    outside = elsewhere(tmp_path)
    named = ("-r", f"{repo.name}/1")
    redline.ok(outside, *AS_SESSION, "-C", repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Is this paragraph needed?")
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    g.create_branch(repo.root, "stable", "main")
    steps = [
        ("describe", repo.worktree, (*AS_SESSION, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))),
        ("reply", repo.worktree, (*AS_SESSION, "reply", "conversation", note("A reply under the session's name."))),
        ("comment", outside, (*AS_SESSION, "comment", *named, "calc.py:13", note("A question asked from elsewhere."))),
        ("base", outside, ("-C", repo.worktree, *AS_SESSION, "base", "stable")),
        ("project", outside, (*AS_SESSION, "project", *named, "redline-names")),
        ("resolve", repo.worktree, (*AS_SESSION, "resolve", tid)),
        ("reopen", outside, (*AS_SESSION, "reopen", *named, tid)),
        ("pull", outside, ("-C", repo.worktree, *AS_SESSION, "pull")),
        ("done", outside, (*AS_SESSION, "done", *named, note("Dropped, as asked.\n"))),
    ]

    made = []
    for action, cwd, args in steps:
        before = version(repo)
        redline.ok(cwd, *args)
        made.append((action, g.commit_info(repo.root, "refs/redline/1"), before))
    redline.ok(repo.worktree, "reply", "-r", "1", "conversation", note("Under the default name."))

    opening = g.commit_info(repo.root, g.history(repo.root, "refs/redline/1")[-1])
    assert (opening.author_name, opening.author_email, opening.committer_name) == (SESSION, "", SESSION)
    assert [(c.parents, c.author_name, c.author_email, c.committer_name, c.message.split("\n")[0]) for _, c, _ in made] == [
        ([before], SESSION, "", SESSION, f"{action} by {SESSION}") for action, _, before in made
    ]
    assert g.commit_info(repo.root, "refs/redline/1").author_name == AGENT
    review = g.read_review(repo.root, 1)
    assert review.review["author"] == SESSION
    assert (review.review["state"], review.review["note"], review.review["base"], review.review["project"]) == ("done", "Dropped, as asked.", "refs/heads/stable", "redline-names")
    question = review.thread_with("A question asked from elsewhere.")
    assert [(e["type"], e["author"]) for e in review.threads[question]] == [("open", SESSION), ("message", SESSION)]
    assert [(e["type"], e["author"]) for e in review.threads[tid]] == [("open", REVIEWER), ("message", REVIEWER), ("resolve", SESSION), ("reopen", SESSION)]
    assert [(e["type"], e["author"]) for e in review.threads["conversation"]] == [("message", SESSION), ("base", SESSION), ("project", SESSION), ("message", AGENT)]
    assert [e["state"] for e in review.edits.values()] == ["taken"]
    assert g.status(repo.worktree).startswith("M  notes.txt\n")


def test_wait_and_show_count_the_given_name_as_the_caller(repo, redline, server, note):
    redline.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    opened = version(repo)
    redline.ok(repo.worktree, *AS_SESSION, "reply", "conversation", note("Ready for review."))
    redline.ok(repo.worktree, *AS_SESSION, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    question = g.read_review(repo.root, 1).thread_with("Should mean refuse an empty list?")

    from_the_opening = redline(repo.worktree, *AS_SESSION, "wait", "-s", opened, "-t", "2")
    from_its_own_last = redline(repo.worktree, *AS_SESSION, "wait", "-t", "2")

    assert from_the_opening.status == from_its_own_last.status == 1, from_the_opening.out + from_its_own_last.out
    assert "Ready for review." not in from_the_opening.out + from_its_own_last.out
    assert waiting(redline, repo.worktree, *AS_SESSION) == []

    answering = redline.spawn(repo.worktree, *AS_SESSION, "wait", "-s", version(repo), "-t", "30")
    server.act_ok(repo.name, 1, "direct", "reply", thread=question, body="Yes, with a ValueError.")
    answered = redline.finish(answering, timeout=20)

    assert answered.status == 0, answered.err
    assert "Yes, with a ValueError." in answered.out
    assert waiting(redline, repo.worktree, *AS_SESSION) == [question]

    redline.ok(repo.worktree, *AS_SESSION, "reply", question, note("Done in the next commit."))

    assert waiting(redline, repo.worktree, *AS_SESSION) == []

    ending = redline.spawn(repo.worktree, *AS_SESSION, "wait", "-s", version(repo), "-t", "30")
    redline.ok(repo.worktree, *AS_SESSION, "done", note("Dropped, as asked.\n"))
    ended = redline.finish(ending, timeout=20)

    assert ended.status == 0, ended.err
    assert f"done by {SESSION}" in ended.out
    assert "the review is done now: Dropped, as asked." in ended.out


def test_another_agents_write_is_news(repo, redline, server, note, tmp_path):
    outside = elsewhere(tmp_path)
    named = ("-r", f"{repo.name}/1")
    redline.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    opened = version(repo)

    asked = redline.spawn(repo.worktree, *AS_SESSION, "wait", "-s", opened, "-t", "30")
    redline.ok(outside, *AS_OTHER, "comment", *named, "calc.py:13", note("A question from the other session."))
    woke = redline.finish(asked, timeout=20)
    question = g.read_review(repo.root, 1).thread_with("A question from the other session.")

    assert woke.status == 0, woke.err
    assert "A question from the other session." in woke.out
    assert waiting(redline, repo.worktree, *AS_SESSION) == [question]
    assert waiting(redline, outside, *AS_OTHER, named=named) == []

    answered = redline.spawn(outside, *AS_OTHER, "wait", *named, "-s", version(repo), "-t", "30")
    redline.ok(repo.worktree, *AS_SESSION, "reply", question, note("Yes, with a ValueError."))
    other_woke = redline.finish(answered, timeout=20)

    assert other_woke.status == 0, other_woke.err
    assert "Yes, with a ValueError." in other_woke.out
    assert waiting(redline, outside, *AS_OTHER, named=named) == [question]
    assert waiting(redline, repo.worktree, *AS_SESSION) == []

    before_the_default = version(repo)
    redline.ok(repo.worktree, "reply", "conversation", note("Under the default name."))
    for_the_session = redline(repo.worktree, *AS_SESSION, "wait", "-s", before_the_default, "-t", "5")
    for_the_default = redline(repo.worktree, "wait", "-s", opened, "-t", "5")

    assert for_the_session.status == 0, for_the_session.err
    assert "Under the default name." in for_the_session.out
    assert for_the_default.status == 0, for_the_default.err
    assert "A question from the other session." in for_the_default.out
    assert "Yes, with a ValueError." in for_the_default.out
    assert "Under the default name." not in for_the_default.out
    assert waiting(redline, repo.worktree) == [question]


def test_a_given_name_equal_to_the_webuser_is_refused(repo, redline, server, note, tmp_path):
    for cwd, args in write_commands(repo, redline, server, note, tmp_path):
        refs_before = g.refs(repo.root)
        status_before = g.status(cwd)

        refused = [redline(cwd, "-n", name, *args) for name in (REVIEWER, REVIEWER.upper())]
        as_the_user_name = redline(cwd, "-n", g.OWNER_NAME.lower(), *args, env=git_config({CLIUSER: AGENT}))

        for result in (*refused, as_the_user_name):
            assert result.status == 1, args
            assert "-n" in result.err and WEBUSER in result.err, (args, result.err)
        assert g.refs(repo.root) == refs_before, args
        assert g.status(cwd) == status_before, args
        redline.ok(cwd, *AS_SESSION, *args)
        assert g.refs(repo.root) != refs_before, args

    readers = [redline(repo.worktree, "-n", REVIEWER.lower(), *args) for args in (("show", "-r", "1", "-u"), ("wait", "-r", "1", "-t", "0"))]

    assert [(r.status, r.out) for r in readers] == [(1, "")] * 2
    assert ["-n" in r.err for r in readers] == [True, True]


def test_the_name_is_compared_with_the_webuser_of_the_reviews_repo(repo, redline, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    names_of_the_repos = git_config({CLIUSER: AGENT})
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=names_of_the_repos)
    redline.ok(other.worktree, "open", note("# Change the other repo\n"), env=names_of_the_repos)
    g.git(repo.root, "config", WEBUSER, "Ada")
    named = ("-r", f"{repo.name}/1")

    refused = redline(other.worktree, "-n", "ada", "reply", *named, "conversation", note("Under the reviewer's name."), env=names_of_the_repos)
    written = redline(other.worktree, "-n", g.OWNER_NAME, "reply", *named, "conversation", note("Under the other repo's user name."), env=names_of_the_repos)
    shown_in_other = redline(other.worktree, "-n", "ada", "show", "-u", env=names_of_the_repos)

    assert refused.status == 1
    assert "-n" in refused.err and "Ada" in refused.err
    assert written.status == 0, written.err
    assert shown_in_other.status == 0, shown_in_other.err
    assert [(e["author"], e["body"]) for e in g.read_review(repo.root, 1).threads["conversation"]] == [(g.OWNER_NAME, "Under the other repo's user name.")]


def test_a_malformed_given_name_is_refused(repo, redline, server, note, tmp_path):
    commands = write_commands(repo, redline, server, note, tmp_path)
    readers = [redline(repo.worktree, "-n", name, "show", "-u") for name in MALFORMED]

    assert [(r.status, r.out) for r in readers] == [(1, "")] * len(MALFORMED)
    assert ["-n" in r.err and "one line" in r.err for r in readers] == [True] * len(MALFORMED)

    for (cwd, args), name in zip(commands, itertools.cycle(MALFORMED[::-1]), strict=False):
        refs_before = g.refs(repo.root)
        status_before = g.status(cwd)

        refused = redline(cwd, "-n", name, *args)

        assert refused.status == 1, (args, name)
        assert "-n" in refused.err and "one line" in refused.err, (args, refused.err)
        assert g.refs(repo.root) == refs_before, args
        assert g.status(cwd) == status_before, args
        redline.ok(cwd, *AS_SESSION, *args)


def test_a_given_name_changes_nothing_for_a_command_that_writes_nothing(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(repo.worktree, "reply", "conversation", note("Ready for review."))
    (repo.worktree / "loose.task.md").write_text("# A task without a header\n")
    refs_before = g.refs(repo.root)
    commands = [("show",), ("show", "-j"), ("list",), ("check",), ("skill",), ("version",), ("register",)]

    plain = [redline(repo.worktree, *args) for args in commands]
    with_a_name = [redline(repo.worktree, *AS_SESSION, *args) for args in commands]

    assert [(r.status, r.out, r.err) for r in with_a_name] == [(r.status, r.out, r.err) for r in plain]
    assert [r.status for r in plain] == [0, 0, 0, 1, 0, 0, 0]
    assert g.refs(repo.root) == refs_before


def test_turn_counts_every_name_but_the_reviewers_as_the_agent(repo, redline, server, note):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    redline.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    g.create_branch(repo.root, "stable", "main")
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")

    assert turn(listed(server, repo)) == ("agent", None)

    redline.ok(repo.worktree, *AS_OTHER, "reply", tid, note("It exits with 1."))
    answered = listed(server, repo)

    assert turn(answered) == ("you", ["reply"])
    assert datetime.fromisoformat(answered["waitingSince"]) == said_at(repo, tid, "It exits with 1.")

    server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body="Say so in the guide.")
    redline.ok(repo.worktree, *AS_SESSION, "reply", tid, note("The guide says so now."))
    redline.ok(repo.worktree, *AS_OTHER, "reply", tid, note("And so does the help."))
    answered_by_two = listed(server, repo)

    assert turn(answered_by_two) == ("you", ["reply"])
    assert datetime.fromisoformat(answered_by_two["waitingSince"]) == said_at(repo, tid, "The guide says so now.")

    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    resolved = turn(listed(server, repo))
    redline.ok(repo.worktree, *AS_OTHER, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))
    described = turn(listed(server, repo))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Review it against stable.")
    redline.ok(repo.worktree, *AS_SESSION, "base", "stable")
    rebased = turn(listed(server, repo))

    assert resolved == ("agent", None)
    assert described == rebased == ("you", ["updated"])

    server.post_all(repo.name, 1, "approve").expect_ok()
    approved = listed(server, repo)
    g.wait_past(acted(repo))
    redline.ok(repo.worktree, *AS_OTHER, "reply", "conversation", note("Pushed upstream as owner/demo#7."))
    after_another_name = listed(server, repo)

    assert (turn(approved), approved["approved"]) == (("agent", None), True)
    assert (turn(after_another_name), after_another_name["approved"]) == (("you", ["reply"]), False)


def test_news_counts_every_name_but_the_reviewers(repo, redline, server, note):
    redline.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    seen = listed(server, repo)
    redline.ok(repo.worktree, *AS_OTHER, "reply", tid, note("It exits with 1."))
    redline.ok(repo.worktree, *AS_SESSION, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="What the reviewer writes is never new to the reviewer.")
    redline.ok(repo.worktree, "reply", "conversation", note("Under the default name."))

    since_seen = news(server, repo, seenVersion=seen["version"], seenHead=seen["head"])
    never = news(server, repo)
    view = server.review(repo.name, 1)

    assert since_seen == {"commits": 0, "actions": 3}
    assert never == {"commits": 1, "actions": 4}
    assert view["reviewer"] == REVIEWER
    assert "agent" not in view


def test_a_repo_without_the_webusers_name_still_lists_its_turns_and_news(repo, redline, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    g.forget_identity(other.root)
    names_of_the_repos = git_config({CLIUSER: AGENT})
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION), env=names_of_the_repos)
    redline.ok(other.worktree, "open", note("# Change the other repo\n"), env=names_of_the_repos)
    # The server starts as if in the first repo, whose user.name names the web user; the other repo has no such name.
    serving = redline.spawn(tmp_path, "-C", repo.worktree, "serve", "-p", "0", env=names_of_the_repos)
    assert serving.stdout is not None
    first_line = serving.stdout.readline()
    match = re.fullmatch(r"listening on http://127\.0\.0\.1:(\d+)/\n", first_line)
    assert match is not None, redline.finish(serving, timeout=10).err
    client = Server(tmp_path / "client")
    client.port = int(match.group(1))

    answers = {name: client.get(f"/api/reviews/{name}/1/news") for name in (repo.name, "other")}
    turns = {r["repo"]: r["turn"] for r in client.reviews()["reviews"]}

    assert {name: (a.status, a.json) for name, a in answers.items()} == {repo.name: (200, {"commits": 1, "actions": 1}), "other": (200, {"commits": 1, "actions": 1})}
    assert client.get("/api/reviews/other/1").status == 409
    assert WEBUSER in client.get("/api/reviews/other/1").json["error"]
    assert turns == {repo.name: "you", "other": "you"}


def sides_of_the_last_write(repo, number: int, before: str | None) -> tuple[str | None, set]:
    """The Role trailer of the review's newest commit, and the roles of the events it added after the commit before."""
    now = g.read_review(repo.root, number)
    was = g.read_review(repo.root, number, before).threads if before else {}
    roles = {e.get("role") for tid, events in now.threads.items() for e in events[len(was.get(tid, [])) :]}
    role = next((line.removeprefix("Role: ") for line in g.trailers(repo.root, f"refs/redline/{number}") if line.startswith("Role: ")), None)
    return role, roles


def test_every_write_records_its_side(repo, redline, server, note):
    head = g.head(repo.worktree)
    g.create_branch(repo.root, "stable", "main")
    suggestion = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"
    tid = ""

    def thread() -> None:
        nonlocal tid
        tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=suggestion)

    def withdraw() -> None:
        (pending,) = [e["id"] for e in server.review(repo.name, 1)["edits"] if e["state"] == "pending"]
        server.act_ok(repo.name, 1, "direct", "withdraw", edit=pending)

    def post() -> None:
        server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Good to go.")
        server.post_all(repo.name, 1, "approve", "Fine.").expect_ok()

    agent, reviewer = "agent", "reviewer"
    writes = [
        (agent, 1, lambda: redline.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))),
        (reviewer, 1, thread),
        (agent, 1, lambda: redline.ok(repo.worktree, *AS_SESSION, "reply", tid, note("Shorter it is."))),
        (reviewer, 1, lambda: server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)),
        (agent, 1, lambda: redline.ok(repo.worktree, *AS_SESSION, "reopen", tid)),
        (agent, 1, lambda: redline.ok(repo.worktree, "resolve", tid)),
        (reviewer, 1, lambda: server.act_ok(repo.name, 1, "direct", "reopen", thread=tid)),
        (agent, 1, lambda: redline.ok(repo.worktree, *AS_SESSION, "comment", "calc.py:13", note("Should mean refuse an empty list?"))),
        (reviewer, 1, lambda: server.act_ok(repo.name, 1, "direct", "apply", thread=tid, message=0)),
        (reviewer, 1, withdraw),
        (reviewer, 1, lambda: server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")),
        (agent, 1, lambda: redline.ok(repo.worktree, *AS_SESSION, "pull")),
        (agent, 1, lambda: redline.ok(repo.worktree, *AS_SESSION, "describe", note(g.DESCRIPTION + "\nMore.\n"))),
        (reviewer, 1, lambda: server.act_ok(repo.name, 1, "direct", "describe", text=g.DESCRIPTION)),
        (reviewer, 1, post),
        (agent, 1, lambda: redline.ok(repo.worktree, *AS_SESSION, "base", "stable")),
        (reviewer, 1, lambda: server.post(f"/api/reviews/{repo.name}/1/base", {"base": "main"}).expect_ok()),
        (agent, 1, lambda: redline.ok(repo.worktree, *AS_SESSION, "project", "redline-names")),
        (reviewer, 1, lambda: server.post(f"/api/reviews/{repo.name}/1/project", {"project": None}).expect_ok()),
        (reviewer, 1, lambda: server.done(repo.name, 1, "Landed elsewhere.").expect_ok()),
        (agent, 1, lambda: redline.ok(repo.worktree, *AS_SESSION, "reply", "-r", "1", "conversation", note("Thanks."))),
        (agent, 2, lambda: redline.ok(g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second"), *AS_SESSION, "open", note("# Add second\n"))),
        (agent, 2, lambda: redline.ok(repo.worktree, *AS_SESSION, "done", "-r", "2")),
    ]

    found = []
    for side, number, write in writes:
        before = g.rev_parse(repo.root, f"refs/redline/{number}")
        write()
        role, roles = sides_of_the_last_write(repo, number, before)
        found.append((side, role, roles <= {side}))

    assert found == [(side, side, True) for side, _, _ in writes]
    events = [e for n in (1, 2) for events in g.read_review(repo.root, n).threads.values() for e in events]
    assert {e["type"] for e in events} == {"open", "message", "resolve", "reopen", "apply", "verdict", "base", "project"}
    assert [e for e in events if e["role"] != ("reviewer" if e["author"] == REVIEWER else "agent")] == []


def listed_turn(server, repo, number: int = 1) -> tuple:
    entry = listed(server, repo, number)
    return entry["turn"], entry.get("reasons"), entry["approved"]


def test_turn_and_news_read_the_side_from_the_review(repo, redline, start_server, note):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    evert = start_server()
    redline.ok(repo.worktree, "-n", "Bea", "open", note(g.DESCRIPTION))
    tid = evert.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    redline.ok(repo.worktree, "-n", "Bea", "reply", tid, note("It exits with 1."))
    # A server whose web user has the name the agent wrote under.
    bea = start_server(git_config({CLIUSER: AGENT, WEBUSER: "Bea"}))

    def read(server) -> tuple:
        roles = [(e["author"], e["role"]) for e in server.thread(repo.name, 1, tid)["events"]]
        return listed_turn(server, repo), news(server, repo), roles

    assert read(evert) == read(bea) == (("you", ["reply"], False), {"commits": 1, "actions": 2}, [(REVIEWER, "reviewer"), (REVIEWER, "reviewer"), ("Bea", "agent")])


def test_a_changed_webuser_changes_nothing_in_an_existing_review(repo, redline, repos_names_server, note):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    g.git(repo.root, "config", WEBUSER, REVIEWER)
    server = repos_names_server()
    redline.ok(repo.worktree, *AS_SESSION, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.post_all(repo.name, 1, "approve").expect_ok()
    g.wait_past(acted(repo))
    redline.ok(repo.worktree, *AS_SESSION, "reply", tid, note("It exits with 1."))

    def read() -> tuple:
        view = server.review(repo.name, 1)
        roles = [(e["author"], e["role"]) for t in view["threads"] for e in t["events"]]
        return listed_turn(server, repo), news(server, repo), roles, view["reviewer"]

    before = read()
    g.git(repo.root, "config", WEBUSER, "Ada")
    after = read()

    assert before[:3] == after[:3]
    assert (before[3], after[3]) == (REVIEWER, "Ada")
    assert before[0] == ("you", ["reply"], False)

    server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body="Ada takes over the review.")

    assert listed_turn(server, repo) == ("agent", None, False)
    assert server.thread(repo.name, 1, tid)["events"][-1]["role"] == "reviewer"


def test_a_repo_with_unusable_names_still_lists_turns(repo, redline, start_server, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))
    g.git(repo.root, "config", CLIUSER, REVIEWER)
    g.git(other.root, "config", CLIUSER, "an <agent>")
    server = start_server(git_config({WEBUSER: REVIEWER}))

    turns = {name: listed_turn(server, repo if name == repo.name else other) for name in (repo.name, "other")}
    counts = {name: server.get(f"/api/reviews/{name}/1/news") for name in (repo.name, "other")}

    assert turns == {repo.name: ("you", ["unreviewed"], False), "other": ("you", ["unreviewed"], False)}
    assert {name: (a.status, a.json) for name, a in counts.items()} == {name: (200, {"commits": 1, "actions": 1}) for name in (repo.name, "other")}
    assert [server.get(f"/api/reviews/{name}/1").status for name in (repo.name, "other")] == [409, 409]


def personal_words(text: str, listed: tuple[str, ...] = PERSONAL) -> list[str]:
    """The words of the text, runs of letters, that begin with one of the listed words in any case: so an account
    name that joins a first and a last name is caught, and git's revert and the page's checkbox are not."""
    return [word for word in re.findall(r"[^\W\d_]+", text) if word.casefold().startswith(listed)]


def test_shipped_texts_name_no_person_and_no_machine(redline, tmp_path):
    (commands,) = [action.choices for action in cli.parser()._actions if isinstance(action, argparse._SubParsersAction)]
    helps = {"redline -h": redline(tmp_path, "-h")} | {f"redline {name} -h": redline(tmp_path, name, "-h") for name in commands}
    texts = {"SKILL.md": (ROOT / "src" / "redline" / "SKILL.md").read_text(), "README.md": (ROOT / "README.md").read_text()}

    assert {name: r.status for name, r in helps.items() if r.status != 0} == {}
    found = {name: personal_words(text) for name, text in (texts | {name: r.out for name, r in helps.items()}).items()}

    assert {name: words for name, words in found.items() if words} == {}


def test_the_source_names_no_person():
    source = ROOT / "src" / "redline"
    files = [path for path in sorted(source.rglob("*")) if path.is_file() and "__pycache__" not in path.parts and not path.is_relative_to(source / "page" / "vendor")]

    found = {str(path.relative_to(ROOT)): personal_words(path.read_text(), PEOPLE) for path in files}

    assert source / "review.py" in files
    assert {name: words for name, words in found.items() if words} == {}


def test_personal_words_are_found_in_any_case_and_inside_an_account_name():
    text = "Ask EVERT, or ewoerd/redline, evertlammerts/projects, the Box, herdr panes, Claude's and codex; revert a checkbox."

    assert personal_words(text) == ["EVERT", "ewoerd", "evertlammerts", "Box", "herdr", "Claude", "codex"]
