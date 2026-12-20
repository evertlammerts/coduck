"""Rules 41 to 44: a command can say who writes, the agent's side is everyone but the reviewer, and CoDuck's own
texts name no person and no machine."""

import itertools
import json
import re
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import commandcases as cc
import gitfixtures as g
import statefixtures as sf
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER, Server, git_config

TROUBLESHOOTING = (21, 22)
HOUR = 3600
SESSION = "names-worker"
OTHER = "tasks-worker"
AS_SESSION = ("-n", SESSION)
AS_OTHER = ("-n", OTHER)
MALFORMED = ["", "an\nagent", "an\ragent", "an <agent>", "agent>", "agent ", " agent", "'agent'", "\\agent", "agent:"]
ROOT = Path(__file__).resolve().parents[2]
PEOPLE = ("evert", "lammerts", "ewoerd")
PERSONAL = (*PEOPLE, "box")


def elsewhere(tmp_path: Path) -> Path:
    """A new folder outside every repo, where a command starts."""
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    return folder


def version(store: Path, name: str) -> str:
    return g.commit_of(store, g.review_ref(name))


def acted(store: Path, name: str) -> int:
    """The committer time of the review ref's newest commit."""
    return g.committer_time(store, g.review_ref(name))


def waiting(coduck, cwd: Path, *before: str, named: tuple[str, ...] = ()) -> list[str]:
    """The threads that show -u lists as waiting on the caller, the options before the command's name given."""
    return sorted(t["id"] for t in json.loads(coduck.ok(cwd, *before, "review", "show", *named, "-u", "-j").out)["threads"])


def state(entry: dict) -> tuple[str | None, list[str]]:
    """The entry's state and what is new in it for the reviewer."""
    return entry["status"], entry["new"]


def since(entry: dict) -> datetime:
    return datetime.fromisoformat(entry["newSince"])


def second(when: int) -> datetime:
    return datetime.fromtimestamp(when, UTC)


def news(server, name: str, **seen: str) -> dict:
    query = "&".join(f"{key}={value}" for key, value in seen.items())
    answer = server.get(f"/api/reviews/{name}/news" + (f"?{query}" if query else ""))
    assert answer.status == 200, answer.body
    return answer.json


def write_commands(repo, coduck, server, note, tmp_path: Path) -> tuple[str, list[tuple[Path, tuple]]]:
    """Arranges a review on which each kind of write command has work to do, in an order in which each succeeds, the
    open on a second branch, and answers the review's name with the commands."""
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Is this paragraph needed?")
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    second = g.branch_worktree(repo, "second", {"notes.txt": "one\n"}, "Rewrite the notes")
    g.create_branch(repo.root, "stable", "main")
    return name, [
        (second, ("review", "new", note("# Rewrite the notes\n"))),
        (repo.worktree, ("review", "text", note(g.DESCRIPTION + "\nOne more paragraph.\n"))),
        (repo.worktree, ("review", "reply", "conversation", note("A reply from the agent."))),
        (repo.worktree, ("review", "comment", "calc.py:13", note("A question from the agent."))),
        (repo.worktree, ("review", "set", "base", "stable")),
        (repo.worktree, ("review", "resolve", tid)),
        (repo.worktree, ("review", "reopen", tid)),
        (repo.worktree, ("review", "pull")),
        (repo.worktree, ("review", "done")),
    ]


def test_a_command_writes_under_the_name_it_is_given(repo, coduck, server, isolated, note, tmp_path):
    outside = elsewhere(tmp_path)
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(outside, *AS_SESSION, "-C", repo.worktree, "review", "new", note(g.DESCRIPTION)))
    named = ("-r", name)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Is this paragraph needed?")
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    g.create_branch(repo.root, "stable", "main")
    steps = [
        ("describe", repo.worktree, (*AS_SESSION, "review", "text", note(g.DESCRIPTION + "\nOne more paragraph.\n"))),
        ("reply", repo.worktree, (*AS_SESSION, "review", "reply", "conversation", note("A reply under the session's name."))),
        ("comment", outside, (*AS_SESSION, "review", "comment", *named, "calc.py:13", note("A question asked from elsewhere."))),
        ("base", outside, ("-C", repo.worktree, *AS_SESSION, "review", "set", "base", "stable")),
        ("resolve", repo.worktree, (*AS_SESSION, "review", "resolve", tid)),
        ("reopen", outside, (*AS_SESSION, "review", "reopen", *named, tid)),
        ("pull", outside, ("-C", repo.worktree, *AS_SESSION, "review", "pull")),
        ("done", outside, (*AS_SESSION, "review", "done", *named)),
    ]

    made = []
    for action, cwd, args in steps:
        before = version(store, name)
        coduck.ok(cwd, *args)
        made.append((action, g.commit_info(store, g.review_ref(name)), before))
    coduck.ok(repo.worktree, "review", "reply", "-r", name, "conversation", note("Under the default name."))

    opening = g.commit_info(store, g.history(store, g.review_ref(name))[-1])
    assert (opening.author_name, opening.author_email, opening.committer_name) == (SESSION, "", SESSION)
    assert [(c.parents, c.author_name, c.author_email, c.committer_name, c.message.split("\n")[0]) for _, c, _ in made] == [
        ([before], SESSION, "", SESSION, f"{action} by {SESSION}") for action, _, before in made
    ]
    assert g.commit_info(store, g.review_ref(name)).author_name == AGENT
    review = g.read_review(store, name)
    assert review.review["author"] == SESSION
    assert (review.review["state"], review.review["base"]) == ("done", "stable")
    question = review.thread_with("A question asked from elsewhere.")
    assert [(e["type"], e["author"]) for e in review.threads[question]] == [("open", SESSION), ("message", SESSION)]
    assert [(e["type"], e["author"]) for e in review.threads[tid]] == [("open", REVIEWER), ("message", REVIEWER), ("resolve", SESSION), ("reopen", SESSION)]
    assert [(e["type"], e["author"]) for e in review.threads["conversation"]] == [("message", SESSION), ("base", SESSION), ("message", AGENT)]
    assert [e["state"] for e in review.edits.values()] == ["taken"]
    assert g.status(repo.worktree).startswith("M  notes.txt\n")


def test_wait_and_show_count_the_given_name_as_the_caller(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    opened = version(store, name)
    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", "conversation", note("Ready for review."))
    coduck.ok(repo.worktree, *AS_SESSION, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    question = g.read_review(store, name).thread_with("Should mean refuse an empty list?")

    from_the_opening = coduck(repo.worktree, *AS_SESSION, "review", "wait", "-s", opened, "-t", "2")
    from_its_own_last = coduck(repo.worktree, *AS_SESSION, "review", "wait", "-t", "2")

    assert from_the_opening.status == from_its_own_last.status == 1, from_the_opening.out + from_its_own_last.out
    assert "Ready for review." not in from_the_opening.out + from_its_own_last.out
    assert waiting(coduck, repo.worktree, *AS_SESSION) == []

    answering = coduck.spawn(repo.worktree, *AS_SESSION, "review", "wait", "-s", version(store, name), "-t", "30")
    server.act_ok(name, "direct", "reply", thread=question, body="Yes, with a ValueError.")
    answered = coduck.finish(answering, timeout=20)

    assert answered.status == 0, answered.err
    assert "Yes, with a ValueError." in answered.out
    assert waiting(coduck, repo.worktree, *AS_SESSION) == [question]

    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", question, note("Done in the next commit."))

    assert waiting(coduck, repo.worktree, *AS_SESSION) == []

    # Named with -r, since the done can land before the wait has looked for the open review of its branch.
    ending = coduck.spawn(repo.worktree, *AS_SESSION, "review", "wait", "-r", name, "-s", version(store, name), "-t", "30")
    coduck.ok(repo.worktree, *AS_SESSION, "review", "done")
    ended = coduck.finish(ending, timeout=20)

    assert ended.status == 0, ended.err
    assert f"done by {SESSION}" in ended.out
    assert "  the review is done now" in ended.out.splitlines()


def test_another_agents_write_is_news(repo, coduck, server, isolated, note, tmp_path):
    outside = elsewhere(tmp_path)
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    named = ("-r", name)
    opened = version(store, name)

    asked = coduck.spawn(repo.worktree, *AS_SESSION, "review", "wait", "-s", opened, "-t", "30")
    coduck.ok(outside, *AS_OTHER, "review", "comment", *named, "calc.py:13", note("A question from the other session."))
    woke = coduck.finish(asked, timeout=20)
    question = g.read_review(store, name).thread_with("A question from the other session.")

    assert woke.status == 0, woke.err
    assert "A question from the other session." in woke.out
    assert waiting(coduck, repo.worktree, *AS_SESSION) == [question]
    assert waiting(coduck, outside, *AS_OTHER, named=named) == []

    answered = coduck.spawn(outside, *AS_OTHER, "review", "wait", *named, "-s", version(store, name), "-t", "30")
    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", question, note("Yes, with a ValueError."))
    other_woke = coduck.finish(answered, timeout=20)

    assert other_woke.status == 0, other_woke.err
    assert "Yes, with a ValueError." in other_woke.out
    assert waiting(coduck, outside, *AS_OTHER, named=named) == [question]
    assert waiting(coduck, repo.worktree, *AS_SESSION) == []

    before_the_default = version(store, name)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Under the default name."))
    for_the_session = coduck(repo.worktree, *AS_SESSION, "review", "wait", "-s", before_the_default, "-t", "5")
    for_the_default = coduck(repo.worktree, "review", "wait", "-s", opened, "-t", "5")

    assert for_the_session.status == 0, for_the_session.err
    assert "Under the default name." in for_the_session.out
    assert for_the_default.status == 0, for_the_default.err
    assert "A question from the other session." in for_the_default.out
    assert "Yes, with a ValueError." in for_the_default.out
    assert "Under the default name." not in for_the_default.out
    assert waiting(coduck, repo.worktree) == [question]


def test_a_given_name_equal_to_the_webuser_is_refused(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    # Without coduck.webuser the web user's name is the user.name that git gives the state repository.
    g.git(store, "config", "user.name", g.OWNER_NAME)
    name, commands = write_commands(repo, coduck, server, note, tmp_path)
    for cwd, args in commands:
        refs_before = (g.refs(repo.root), g.refs(store))
        status_before = g.status(cwd)

        refused = [coduck(cwd, "-n", given, *args) for given in (REVIEWER, REVIEWER.upper())]
        as_the_user_name = coduck(cwd, "-n", g.OWNER_NAME.lower(), *args, env=git_config({CLIUSER: AGENT}))

        for result in (*refused, as_the_user_name):
            assert result.status == 1, args
            assert "-n" in result.err and WEBUSER in result.err, (args, result.err)
        assert (g.refs(repo.root), g.refs(store)) == refs_before, args
        assert g.status(cwd) == status_before, args
        coduck.ok(cwd, *AS_SESSION, *args)
        assert (g.refs(repo.root), g.refs(store)) != refs_before, args

    readers = [coduck(repo.worktree, "-n", REVIEWER.lower(), *args) for args in (("review", "show", "-r", name, "-u"), ("review", "wait", "-r", name, "-t", "0"))]

    assert [(r.status, r.out) for r in readers] == [(1, "")] * 2
    assert ["-n" in r.err for r in readers] == [True, True]


def test_the_name_is_compared_with_the_webuser_of_the_state_repository_wherever_it_runs(repo, coduck, isolated, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    g.git(other.worktree, "branch", "-m", "work")
    names_of_the_repos = git_config({CLIUSER: AGENT})
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION), env=names_of_the_repos))
    coduck.ok(other.worktree, "review", "new", note("# Change the other repo\n"), env=names_of_the_repos)
    store = sf.state_path(isolated)
    g.git(store, "config", WEBUSER, "Ada")
    named = ("-r", name)

    refused = coduck(other.worktree, "-n", "ada", "review", "reply", *named, "conversation", note("Under the reviewer's name."), env=names_of_the_repos)
    written = coduck(other.worktree, "-n", g.OWNER_NAME, "review", "reply", *named, "conversation", note("Under the other repo's user name."), env=names_of_the_repos)
    shown_in_other = coduck(other.worktree, "-n", "ada", "review", "show", "-u", env=names_of_the_repos)

    assert refused.status == 1
    assert "-n" in refused.err and "Ada" in refused.err
    assert written.status == 0, written.err
    assert (shown_in_other.status, shown_in_other.out) == (1, "")
    assert "-n" in shown_in_other.err and "Ada" in shown_in_other.err
    assert [(e["author"], e["body"]) for e in g.read_review(store, name).threads["conversation"]] == [(g.OWNER_NAME, "Under the other repo's user name.")]


def test_a_malformed_given_name_is_refused(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    _, commands = write_commands(repo, coduck, server, note, tmp_path)
    readers = [coduck(repo.worktree, "-n", given, "review", "show", "-u") for given in MALFORMED]

    assert [(r.status, r.out) for r in readers] == [(1, "")] * len(MALFORMED)
    assert ["-n" in r.err and "one line" in r.err for r in readers] == [True] * len(MALFORMED)

    for (cwd, args), given in zip(commands, itertools.cycle(MALFORMED[::-1]), strict=False):
        refs_before = (g.refs(repo.root), g.refs(store))
        status_before = g.status(cwd)

        refused = coduck(cwd, "-n", given, *args)

        assert refused.status == 1, (args, given)
        assert "-n" in refused.err and "one line" in refused.err, (args, refused.err)
        assert (g.refs(repo.root), g.refs(store)) == refs_before, args
        assert g.status(cwd) == status_before, args
        coduck.ok(cwd, *AS_SESSION, *args)


def test_a_given_name_changes_nothing_for_a_command_that_writes_nothing(repo, coduck, isolated, note, tmp_path):
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for review."))
    store = sf.state_path(isolated)
    refs_before = (g.refs(repo.root), g.refs(store))
    commands = [("review", "show"), ("review", "show", "-j"), ("review", "list"), ("skill",), ("version",)]

    plain = [coduck(repo.worktree, *args) for args in commands]
    with_a_name = [coduck(repo.worktree, *AS_SESSION, *args) for args in commands]

    assert [(r.status, r.out, r.err) for r in with_a_name] == [(r.status, r.out, r.err) for r in plain]
    assert [r.status for r in plain] == [0, 0, 0, 0, 0]
    assert (g.refs(repo.root), g.refs(store)) == refs_before


def test_what_is_new_counts_every_name_but_the_reviewers_as_the_author(repo, coduck, server, isolated, note):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    g.create_branch(repo.root, "stable", "main")
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")

    assert state(server.entry(name)) == ("needs-input", [])

    coduck.ok(repo.worktree, *AS_OTHER, "review", "reply", tid, note("It exits with 1."))
    answered_at = acted(store, name)
    answered = server.entry(name)

    assert state(answered) == ("needs-input", ["messages"])
    assert since(answered) == second(answered_at)

    server.act_ok(name, "direct", "reply", thread=tid, body="Say so in the guide.")
    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", tid, note("The guide says so now."))
    first_answer_at = acted(store, name)
    coduck.ok(repo.worktree, *AS_OTHER, "review", "reply", tid, note("And so does the help."))
    answered_by_two = server.entry(name)

    assert state(answered_by_two) == ("needs-input", ["messages"])
    assert since(answered_by_two) == second(first_answer_at)

    server.act_ok(name, "direct", "resolve", thread=tid)
    resolved = state(server.entry(name))
    coduck.ok(repo.worktree, *AS_OTHER, "review", "text", note(g.DESCRIPTION + "\nOne more paragraph.\n"))
    described = state(server.entry(name))
    server.act_ok(name, "direct", "reply", thread="conversation", body="Review it against stable.")
    coduck.ok(repo.worktree, *AS_SESSION, "review", "set", "base", "stable")
    rebased = state(server.entry(name))

    assert resolved == ("needs-input", [])
    assert described == rebased == ("needs-input", ["updated"])

    server.post_all(name, "approve").expect_ok()
    approved = state(server.entry(name))
    coduck.ok(repo.worktree, *AS_OTHER, "review", "reply", "conversation", note("Pushed upstream as owner/demo#7."))
    after_another_name = state(server.entry(name))

    assert approved == ("approved", [])
    assert after_another_name == ("approved", ["messages"])


def test_news_counts_every_name_but_the_reviewers(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    seen = server.entry(name)
    coduck.ok(repo.worktree, *AS_OTHER, "review", "reply", tid, note("It exits with 1."))
    coduck.ok(repo.worktree, *AS_SESSION, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    server.act_ok(name, "direct", "reply", thread="conversation", body="What the reviewer writes is never new to the reviewer.")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Under the default name."))

    since_seen = news(server, name, seenVersion=seen["version"], seenHead=seen["head"])
    never = news(server, name)
    view = server.review(name)

    assert since_seen == {"commits": 0, "actions": 3}
    assert never == {"commits": 1, "actions": 4}
    assert view["reviewer"] == REVIEWER
    assert "agent" not in view


def test_a_clone_without_a_user_name_still_lists_what_is_new_its_news_and_its_view(repo, coduck, isolated, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    g.git(other.worktree, "branch", "-m", "work")
    g.forget_identity(other.root)
    names_of_the_repos = git_config({CLIUSER: AGENT})
    # Without coduck.webuser the web user's name is the user.name that git gives the state repository.
    g.git(sf.state_path(isolated), "config", "user.name", g.OWNER_NAME)
    names = [coduck.opened(coduck(path, "review", "new", note(text), env=names_of_the_repos)) for path, text in ((repo.worktree, g.DESCRIPTION), (other.worktree, "# Change the other repo\n"))]
    # Started in the first clone, the server reads no clone's names, so the other clone's lack of one is nothing to it.
    serving = coduck.spawn(tmp_path, "-C", repo.worktree, "server", "run", "-p", "0", env=names_of_the_repos)
    assert serving.stdout is not None
    first_line = serving.stdout.readline()
    match = re.fullmatch(r"listening on http://127\.0\.0\.1:(\d+)/\n", first_line)
    assert match is not None, coduck.finish(serving, timeout=10).err
    client = Server(tmp_path / "client")
    client.port = int(match.group(1))

    answers = {name: client.get(f"/api/reviews/{name}/news") for name in names}
    states = {name: state(client.entry(name)) for name in names}
    views = {name: client.get(f"/api/reviews/{name}") for name in names}

    assert {name: (a.status, a.json) for name, a in answers.items()} == {name: (200, {"commits": 1, "actions": 1}) for name in names}
    assert {name: (v.status, v.json["reviewer"]) for name, v in views.items()} == {name: (200, g.OWNER_NAME) for name in names}
    assert states == {name: ("needs-input", ["unreviewed"]) for name in names}


def sides_of_the_last_write(store, name: str, before: str | None) -> tuple[str | None, set]:
    """The Role trailer of the review's newest commit, and the roles of the events it added after the commit before."""
    now = g.read_review(store, name)
    was = g.read_review(store, name, before).threads if before else {}
    roles = {e.get("role") for tid, events in now.threads.items() for e in events[len(was.get(tid, [])) :]}
    role = next((line.removeprefix("Role: ") for line in g.trailers(store, g.review_ref(name)) if line.startswith("Role: ")), None)
    return role, roles


def test_every_write_records_its_side(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    g.create_branch(repo.root, "stable", "main")
    suggestion = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"
    tid = ""
    names: dict[int, str] = {}

    def opened(review: int, cwd, text: str) -> None:
        names[review] = coduck.opened(coduck(cwd, *AS_SESSION, "review", "new", note(text)))

    def thread() -> None:
        nonlocal tid
        tid = server.new_thread(names[1], path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=suggestion)

    def withdraw() -> None:
        (pending,) = [e["id"] for e in server.review(names[1])["edits"] if e["state"] == "pending"]
        server.act_ok(names[1], "direct", "withdraw", edit=pending)

    def post() -> None:
        server.act_ok(names[1], "scratch", "reply", thread="conversation", body="Good to go.")
        server.post_all(names[1], "approve", "Fine.").expect_ok()

    agent, reviewer = "agent", "reviewer"
    writes = [
        (agent, 1, lambda: opened(1, repo.worktree, g.DESCRIPTION)),
        (reviewer, 1, thread),
        (agent, 1, lambda: coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", tid, note("Shorter it is."))),
        (reviewer, 1, lambda: server.act_ok(names[1], "direct", "resolve", thread=tid)),
        (agent, 1, lambda: coduck.ok(repo.worktree, *AS_SESSION, "review", "reopen", tid)),
        (agent, 1, lambda: coduck.ok(repo.worktree, "review", "resolve", tid)),
        (reviewer, 1, lambda: server.act_ok(names[1], "direct", "reopen", thread=tid)),
        (agent, 1, lambda: coduck.ok(repo.worktree, *AS_SESSION, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))),
        (reviewer, 1, lambda: server.act_ok(names[1], "direct", "apply", thread=tid, message=0)),
        (reviewer, 1, withdraw),
        (reviewer, 1, lambda: server.act_ok(names[1], "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")),
        (agent, 1, lambda: coduck.ok(repo.worktree, *AS_SESSION, "review", "pull")),
        (agent, 1, lambda: coduck.ok(repo.worktree, *AS_SESSION, "review", "text", note(g.DESCRIPTION + "\nMore.\n"))),
        (reviewer, 1, lambda: server.act_ok(names[1], "direct", "describe", text=g.DESCRIPTION)),
        (reviewer, 1, post),
        (agent, 1, lambda: coduck.ok(repo.worktree, *AS_SESSION, "review", "set", "base", "stable")),
        (reviewer, 1, lambda: server.post(f"/api/reviews/{names[1]}/base", {"base": "main"}).expect_ok()),
        (reviewer, 1, lambda: server.done(names[1]).expect_ok()),
        (agent, 1, lambda: coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", "-r", names[1], "conversation", note("Thanks."))),
        (agent, 2, lambda: opened(2, g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second"), "# Add second\n")),
        (agent, 2, lambda: coduck.ok(repo.worktree, *AS_SESSION, "review", "done", "-r", names[2])),
    ]

    found = []
    for side, review, write in writes:
        before = g.rev_parse(store, g.review_ref(names[review])) if review in names else None
        write()
        role, roles = sides_of_the_last_write(store, names[review], before)
        found.append((side, role, roles <= {side}))

    assert found == [(side, side, True) for side, _, _ in writes]
    events = [e for n in (1, 2) for events in g.read_review(store, names[n]).threads.values() for e in events]
    assert {e["type"] for e in events} == {"open", "message", "resolve", "reopen", "apply", "verdict", "base"}
    assert [e for e in events if e["role"] != ("reviewer" if e["author"] == REVIEWER else "agent")] == []


def listed_state(server, name: str) -> tuple:
    return state(server.entry(name))


def test_what_is_new_and_news_read_the_side_from_the_review(repo, coduck, start_server, note):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    eva = start_server()
    name = coduck.opened(coduck(repo.worktree, "-n", "Bea", "review", "new", note(g.DESCRIPTION)))
    tid = eva.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, "-n", "Bea", "review", "reply", tid, note("It exits with 1."))
    # A server whose web user has the name the agent wrote under.
    bea = start_server(git_config({CLIUSER: AGENT, WEBUSER: "Bea"}))

    def read(server) -> tuple:
        roles = [(e["author"], e["role"]) for e in server.thread(name, tid)["events"]]
        return listed_state(server, name), news(server, name), roles

    assert read(eva) == read(bea) == (("needs-input", ["messages"]), {"commits": 1, "actions": 2}, [(REVIEWER, "reviewer"), (REVIEWER, "reviewer"), ("Bea", "agent")])


def test_a_changed_webuser_changes_nothing_in_an_existing_review(repo, coduck, repos_names_server, isolated, note):
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    store = sf.state_path(isolated)
    g.git(store, "config", WEBUSER, REVIEWER)
    server = repos_names_server()
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.post_all(name, "approve").expect_ok()
    g.wait_past(acted(store, name))
    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", tid, note("It exits with 1."))

    def read() -> tuple:
        view = server.review(name)
        roles = [(e["author"], e["role"]) for t in view["threads"] for e in t["events"]]
        return listed_state(server, name), news(server, name), roles, view["reviewer"]

    before = read()
    g.git(store, "config", WEBUSER, "Ada")
    after = read()

    assert before[:3] == after[:3]
    assert (before[3], after[3]) == (REVIEWER, "Ada")
    assert before[0] == ("approved", ["messages"])

    server.act_ok(name, "direct", "reply", thread=tid, body="Ada takes over the review.")

    assert listed_state(server, name) == ("approved", [])
    assert server.thread(name, tid)["events"][-1]["role"] == "reviewer"


def test_unusable_names_still_list_states(repo, coduck, start_server, isolated, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    g.git(other.worktree, "branch", "-m", "work")
    names = [coduck.opened(coduck(path, "review", "new", note(text))) for path, text in ((repo.worktree, g.DESCRIPTION), (other.worktree, "# Change the other repo\n"))]
    store = sf.state_path(isolated)
    server = start_server(git_config({WEBUSER: REVIEWER}))
    unusable = (REVIEWER, "an <agent>")

    found = {}
    for cliuser in unusable:
        # The server refuses to start under names it cannot use, so they turn unusable while it runs.
        g.git(store, "config", CLIUSER, cliuser)
        found[cliuser] = (
            {name: listed_state(server, name) for name in names},
            {name: (a.status, a.json) for name, a in ((name, server.get(f"/api/reviews/{name}/news")) for name in names)},
            [server.get(f"/api/reviews/{name}").status for name in names],
        )

    listed = {name: ("needs-input", ["unreviewed"]) for name in names}
    counted = {name: (200, {"commits": 1, "actions": 1}) for name in names}
    assert found == {cliuser: (listed, counted, [409, 409]) for cliuser in unusable}


def personal_words(text: str, listed: tuple[str, ...] = PERSONAL) -> list[str]:
    """The words of the text, runs of letters, that begin with one of the listed words in any case: so an account
    name that joins a first and a last name is caught, and git's revert and the page's checkbox are not."""
    return [word for word in re.findall(r"[^\W\d_]+", text) if word.casefold().startswith(listed)]


def without_the_repository_address(text: str) -> str:
    """The text without the address of CoDuck's own repository, as pyproject.toml names it, which is no person's name;
    what follows the address in a longer link stays."""
    address = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["urls"]["Repository"]
    return text.replace(address, "")


def test_shipped_texts_name_no_person_and_no_machine(coduck, tmp_path):
    helps = {"coduck -h": coduck(tmp_path, "-h")} | {f"coduck {' '.join(words)} -h": coduck(tmp_path, *words, "-h") for words in sorted(cc.PREFIXES)}
    texts = {name: (ROOT / "src" / "coduck" / name).read_text() for name in ("SKILL.md", "CHANGELOG.md")} | {name: (ROOT / name).read_text() for name in ("README.md", "docs/reference.md")}

    assert {name: r.status for name, r in helps.items() if r.status != 0} == {}
    found = {name: personal_words(without_the_repository_address(text)) for name, text in (texts | {name: r.out for name, r in helps.items()}).items()}

    assert {name: words for name, words in found.items() if words} == {}


def test_only_the_repository_address_is_let_through_the_shipped_texts_check():
    address = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["urls"]["Repository"]
    text = f"See {address}/blob/main/deploy/install.md, or {address}, but not Evert's {address}-box or {address}/lammerts."

    assert personal_words(without_the_repository_address(text)) == ["Evert", "box", "lammerts"]


def test_the_source_names_no_person():
    source = ROOT / "src" / "coduck"
    files = [path for path in sorted(source.rglob("*")) if path.is_file() and "__pycache__" not in path.parts and not path.is_relative_to(source / "page" / "vendor")]

    found = {str(path.relative_to(ROOT)): personal_words(path.read_text(), PEOPLE) for path in files}

    assert source / "review.py" in files
    assert {name: words for name, words in found.items() if words} == {}


def test_personal_words_are_found_in_any_case_and_inside_an_account_name():
    text = "Ask EVERT, or ewoerd/coduck, evertlammerts/projects, the Box, herdr panes, Claude's and codex; revert a checkbox."

    assert personal_words(text) == ["EVERT", "ewoerd", "evertlammerts", "Box"]
