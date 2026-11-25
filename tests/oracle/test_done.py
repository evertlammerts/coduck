"""Rules 35, 36 and 56: Done ends a review and takes no note, and redline does not merge."""

import json
import time
from datetime import datetime

import gitfixtures as g
from conftest import AGENT, REVIEWER, Server, side_trailers

TROUBLESHOOTING = (21, 22)
SUGGESTION = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"


def entry(server, repo, number: int = 1) -> dict:
    (found,) = [e for e in server.reviews()["reviews"] if (e["repo"], e["number"]) == (repo.name, number)]
    return found


def version(repo, number: int = 1) -> str:
    return g.commit_of(repo.root, f"refs/redline/{number}")


def lines(items: list[str]) -> str:
    return "".join(f"{item}\n" for item in items)


def outside(repo) -> dict[str, str]:
    """The refs of the repo outside refs/redline/."""
    return {name: sha for name, sha in g.refs(repo.root).items() if not name.startswith("refs/redline/")}


def test_done_ends_the_review_and_records_its_span(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head, start = g.head(repo.worktree), g.commit_of(repo.root, "main")
    tid = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="A fourth note.")
    before, version_before = server.review(repo.name, 1), version(repo)
    started = int(time.time())

    marked = server.done(repo.name, 1)

    assert marked.status == 200, marked.body
    assert marked.json == {"version": version(repo)}
    record = g.read_review(repo.root, 1).review
    assert record == before["review"] | {"state": "done", "finished": record["finished"], "doneBase": start, "doneHead": head}
    assert started <= datetime.fromisoformat(record["finished"]).timestamp() <= time.time()
    commit = g.commit_info(repo.root, "refs/redline/1")
    assert (commit.parents, commit.author_name, commit.message) == ([version_before], REVIEWER, f"done by {REVIEWER}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("reviewer")))
    assert g.changed_paths(repo.root, "refs/redline/1") == {"review.json"}

    g.commit_files(repo.worktree, {"notes.txt": "rewritten\n"}, "Go on after Done")
    moved_on = server.review(repo.name, 1), entry(server, repo), server.get(f"/api/reviews/{repo.name}/1/news").json
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    deleted = server.review(repo.name, 1), entry(server, repo), server.get(f"/api/reviews/{repo.name}/1/news").json

    for view, listed, news in (moved_on, deleted):
        assert news == {"commits": 1, "actions": 1}
        assert (view["head"], view["mergeBase"]) == (head, start)
        assert view["files"] == before["files"]
        assert [c["sha"] for c in view["commits"]] == [head]
        assert [t["position"] for t in view["threads"] if t["id"] == tid] == [{"startLine": 4, "endLine": 4}]
        assert "note" not in listed
        assert {k: listed[k] for k in ("state", "finished", "head", "status", "new", "newSince")} == {
            "state": "done",
            "finished": record["finished"],
            "head": head,
            "status": None,
            "new": [],
            "newSince": None,
        }
    shown = server.get(f"/api/reviews/{repo.name}/1/file?path=notes.txt")
    assert shown.status == 200, shown.body
    assert shown.json["newText"] == g.NOTES_ON_BRANCH
    assert redline(repo.root, "show", "-r", "1").status == 0


def test_done_is_refused_while_drafts_exist(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    draft = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Not posted yet.").json["id"]
    refs_before = g.refs(repo.root)

    by_the_page = server.done(repo.name, 1)
    by_the_command = redline(repo.worktree, "done")

    assert by_the_page.status == 409, by_the_page.body
    assert "draft" in by_the_page.json["error"]
    assert by_the_command.status == 1
    assert "draft" in by_the_command.err
    assert g.refs(repo.root) == refs_before
    assert [d["id"] for d in server.drafts(repo.name, 1)] == [draft]

    server.delete(f"/api/reviews/{repo.name}/1/drafts/{draft}").expect_ok()
    marked = server.done(repo.name, 1)

    assert marked.status == 200, marked.body
    assert g.read_review(repo.root, 1).review["state"] == "done"


def test_done_goes_through_with_pending_edits(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    (edit,) = g.read_review(repo.root, 1).edits

    marked = server.done(repo.name, 1)
    pulled = redline(repo.worktree, "pull", "-r", "1")

    assert marked.status == 200, marked.body
    review = g.read_review(repo.root, 1)
    assert review.review["state"] == "done"
    assert "note" not in review.review
    assert review.edits[edit]["state"] == "pending"
    assert [(e["id"], e["state"]) for e in server.review(repo.name, 1)["edits"]] == [(edit, "pending")]
    assert entry(server, repo)["pendingEdits"] == 1
    assert pulled.status == 1
    assert pulled.err.strip()
    assert (repo.worktree / "notes.txt").read_text() == g.NOTES_ON_BRANCH


def test_done_review_takes_messages_only_and_frees_its_branch(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    g.create_branch(repo.root, "stable", "main")
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=SUGGESTION)
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    (edit,) = g.read_review(repo.root, 1).edits
    server.done(repo.name, 1).expect_ok()
    worktree = repo.worktree

    in_the_thread = server.act(repo.name, 1, "direct", "reply", thread=tid, body="A late thought.")
    agent_in_the_thread = redline(worktree, "reply", "-r", "1", tid, note("The agent's late answer."))
    in_the_conversation = server.act(repo.name, 1, "direct", "reply", thread="conversation", body="Thanks.")
    agent_in_the_conversation = redline(worktree, "reply", "-r", "1", "conversation", note("The agent's thanks."))

    assert [in_the_thread.status, in_the_conversation.status] == [200, 200], [in_the_thread.body, in_the_conversation.body]
    assert [agent_in_the_thread.status, agent_in_the_conversation.status] == [0, 0], [agent_in_the_thread.err, agent_in_the_conversation.err]
    review = g.read_review(repo.root, 1)
    assert review.messages(tid)[-2:] == ["A late thought.", "The agent's late answer."]
    assert review.messages("conversation") == ["Thanks.", "The agent's thanks."]

    ref_before = version(repo)
    by_the_page = {
        "thread": server.act(repo.name, 1, "direct", "thread", anchor=Server.anchor("calc.py", "new", (2, 2), head), body="Too late."),
        "resolve": server.act(repo.name, 1, "direct", "resolve", thread=tid),
        "reopen": server.act(repo.name, 1, "direct", "reopen", thread=tid),
        "apply": server.act(repo.name, 1, "direct", "apply", thread=tid, message=0),
        "edit": server.act(repo.name, 1, "direct", "edit", path="calc.py", commit=head, text="late\n"),
        "withdraw": server.act(repo.name, 1, "direct", "withdraw", edit=edit),
        "describe": server.act(repo.name, 1, "direct", "describe", text="# Too late\n"),
        "draft": server.act(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft, too late."),
        "post": server.post_all(repo.name, 1, "approve", summary="Too late."),
        "base": server.post(f"/api/reviews/{repo.name}/1/base", {"base": "stable"}),
        "done": server.done(repo.name, 1),
    }
    by_the_command = {
        "describe": redline(worktree, "describe", "-r", "1", note("# Too late\n")),
        "resolve": redline(worktree, "resolve", "-r", "1", tid),
        "reopen": redline(worktree, "reopen", "-r", "1", tid),
        "comment": redline(worktree, "comment", "-r", "1", "calc.py:2", note("Too late.")),
        "pull": redline(worktree, "pull", "-r", "1"),
        "base": redline(worktree, "base", "-r", "1", "stable"),
        "done": redline(worktree, "done", "-r", "1"),
    }

    assert {kind: answer.status for kind, answer in by_the_page.items() if answer.status != 409} == {}
    assert {kind: r.status for kind, r in by_the_command.items() if r.status != 1 or not r.err.strip()} == {}
    assert version(repo) == ref_before
    assert server.drafts(repo.name, 1) == []

    reopened = redline(worktree, "open", note("# The same branch, reviewed again\n"))

    assert reopened.status == 0, reopened.err
    again = g.read_review(repo.root, 2).review
    assert (again["branch"], again["state"]) == ("feature", "open")
    assert g.read_review(repo.root, 1).review["state"] == "done"
    assert json.loads(redline.ok(worktree, "show", "-j").out)["review"]["title"] == "The same branch, reviewed again"


def test_wait_returns_on_done(repo, redline, server, note):
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second, "open", note("# Add an unrelated file\n"))
    waiting = [redline.spawn(path, "wait", "-r", n, "-s", redline.version(path), "-t", "30") for n, path in ((1, repo.worktree), (2, second))]

    server.done(repo.name, 1).expect_ok()
    server.done(repo.name, 2).expect_ok()
    woke = [redline.finish(proc, timeout=20) for proc in waiting]

    assert [w.status for w in woke] == [0, 0], [w.err for w in woke]
    assert ["  the review is done now" in w.out.splitlines() for w in woke] == [True, True]


def test_a_done_by_the_command_wakes_a_waiter_of_the_same_name(repo, redline, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    waiting = redline.spawn(repo.worktree, "wait", "-r", "1", "-s", redline.version(repo.worktree), "-t", "30")

    redline.ok(repo.worktree, "done")
    woke = redline.finish(waiting, timeout=20)

    assert woke.status == 0, woke.err
    assert f"done by {AGENT}" in woke.out
    assert "the review is done" in woke.out


def test_done_after_the_branch_landed_keeps_the_span_last_reviewed(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    start, first = g.commit_of(repo.root, "main"), g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=first, body="Add a fifth note too.")
    second = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    redline.ok(repo.worktree, "reply", tid, note("Added."))
    reviewed = server.review(repo.name, 1)
    landed = g.land(repo, "feature")
    redline.ok(repo.worktree, "reply", "conversation", note(f"Landed in main as {landed}."))

    assert (server.review(repo.name, 1)["head"], server.review(repo.name, 1)["mergeBase"]) == (second, second)
    assert g.trailers(repo.root, "refs/redline/1") == [f"Head: {second}", f"Merge-Base: {second}", *side_trailers("agent")]
    g.git(repo.root, "config", "trailer.separators", "=")
    g.git(repo.root, "config", "trailer.head.key", "Kopf")

    marked = server.done(repo.name, 1)

    g.forget_setting(repo.root, "trailer.separators")
    g.forget_setting(repo.root, "trailer.head.key")
    assert marked.status == 200, marked.body
    record = g.read_review(repo.root, 1).review
    assert (record["doneBase"], record["doneHead"]) == (start, second)
    assert g.trailers(repo.root, "refs/redline/1") == [f"Head: {second}", f"Merge-Base: {start}", *side_trailers("reviewer")]
    view = server.review(repo.name, 1)
    assert (view["head"], view["mergeBase"]) == (second, start)
    assert view["files"] == reviewed["files"]
    assert [c["sha"] for c in view["commits"]] == [first, second]
    assert entry(server, repo)["head"] == second


def test_done_after_the_branch_is_gone_keeps_the_span_last_reviewed(repo, redline, server, note):
    other = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(other, "open", note("# Add an unrelated file\n"))
    start, head, pruned = g.commit_of(repo.root, "main"), g.head(repo.worktree), g.head(other)
    for number, path, commit in ((1, "notes.txt", head), (2, "extra.txt", pruned)):
        server.new_thread(repo.name, number, path=path, side="new", lines=(1, 1), commit=commit, body="Still needed?")
    reviewed = server.review(repo.name, 1)
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    g.remove_worktree(repo, other)
    g.delete_branch(repo.root, "second")
    g.prune_unreachable(repo.root)
    for number in (1, 2):
        server.act_ok(repo.name, number, "direct", "reply", thread="conversation", body="Where did it go?")

    assert (g.has_object(repo.root, head), g.has_object(repo.root, pruned)) == (True, False)
    assert [g.trailers(repo.root, f"refs/redline/{n}") for n in (1, 2)] == [side_trailers("reviewer")] * 2

    marked = [server.done(repo.name, n) for n in (1, 2)]

    assert [m.status for m in marked] == [200, 200], [m.body for m in marked]
    kept, gone = (g.read_review(repo.root, n).review for n in (1, 2))
    assert (kept["doneBase"], kept["doneHead"]) == (start, head)
    assert (gone["doneBase"], gone["doneHead"]) == (None, None)
    assert g.commit_info(repo.root, "refs/redline/1").message == f"done by {REVIEWER}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("reviewer"))
    assert g.commit_info(repo.root, "refs/redline/2").message == f"done by {REVIEWER}\n\n" + lines(side_trailers("reviewer"))
    view = server.review(repo.name, 1)
    assert (view["head"], view["mergeBase"], view["files"]) == (head, start, reviewed["files"])
    nothing = server.review(repo.name, 2)
    assert (nothing["head"], nothing["mergeBase"], nothing["files"]) == (None, None, [])


def test_command_done_ends_the_review(repo, redline, server, note):
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second, "open", note("# Add second\n"))

    marked = [redline(repo.worktree, "done"), redline(second, "done", "-r", "2")]

    assert [(r.status, r.out) for r in marked] == [(0, "review 1 is done\n"), (0, "review 2 is done\n")], [r.err for r in marked]
    assert [g.read_review(repo.root, n).review["state"] for n in (1, 2)] == ["done"] * 2
    assert [g.commit_info(repo.root, f"refs/redline/{n}").author_name for n in (1, 2)] == [AGENT] * 2
    assert ", done, opened by" in redline.ok(second, "show", "-r", "2").out.splitlines()[1]

    again = redline(repo.worktree, "done", "-r", "1")

    assert again.status == 1
    assert again.err.strip()


def test_the_server_does_not_merge(repo, redline, server, note):
    worktree = repo.worktree
    g.create_branch(repo.root, "stable", "main")
    other = g.branch_worktree(repo, "other", {"extra.txt": "extra\n"}, "Add an unrelated file")
    path = f"/api/reviews/{repo.name}/1"
    made: dict[str, str] = {}

    def thread() -> None:
        made["thread"] = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(worktree), body=SUGGESTION)

    def edit() -> None:
        server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=g.head(worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
        made["edit"] = next(e["id"] for e in server.review(repo.name, 1)["edits"] if e["path"] == "notes.txt")

    def draft() -> None:
        made["draft"] = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft.").json["id"]

    def drop() -> None:
        draft()
        server.delete(f"{path}/drafts/{made['draft']}").expect_ok()

    actions = {
        "open": lambda: redline.ok(worktree, "open", note(g.DESCRIPTION)),
        "thread": thread,
        "reply": lambda: redline.ok(worktree, "reply", made["thread"], note("Shorter it is.")),
        "resolve": lambda: server.act_ok(repo.name, 1, "direct", "resolve", thread=made["thread"]),
        "reopen": lambda: redline.ok(worktree, "reopen", made["thread"]),
        "comment": lambda: redline.ok(worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?")),
        "apply": lambda: server.act_ok(repo.name, 1, "direct", "apply", thread=made["thread"], message=0),
        "edit": edit,
        "withdraw": lambda: server.act_ok(repo.name, 1, "direct", "withdraw", edit=made["edit"]),
        "pull": lambda: redline.ok(worktree, "pull"),
        "describe by the command": lambda: redline.ok(worktree, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n")),
        "describe by the page": lambda: server.act_ok(repo.name, 1, "direct", "describe", text=g.DESCRIPTION),
        "draft": draft,
        "draft changed": lambda: server.put(f"{path}/drafts/{made['draft']}", {"kind": "reply", "thread": "conversation", "body": "A reworded draft."}).expect_ok(),
        "post all": lambda: server.post_all(repo.name, 1, "approve").expect_ok(),
        "draft dropped": drop,
        "base by the command": lambda: redline.ok(worktree, "base", "stable"),
        "base by the page": lambda: server.post(f"{path}/base", {"base": "main"}).expect_ok(),
        "project by the command": lambda: redline.ok(worktree, "project", "redline-done"),
        "project by the page": lambda: server.post(f"{path}/project", {"project": None}).expect_ok(),
        "done by the page": lambda: server.done(repo.name, 1).expect_ok(),
        "a message after done": lambda: server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Thanks."),
        "another open": lambda: redline.ok(other, "open", note("# Add an unrelated file\n")),
        "done by the command": lambda: redline.ok(other, "done"),
    }
    moved = {}

    for what, action in actions.items():
        before = outside(repo)
        action()
        after = outside(repo)
        if after != before:
            moved[what] = {name: (before.get(name), after.get(name)) for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
    routes = [server.post(f"{path}/{name}") for name in ("merge", "close")]

    assert moved == {}
    assert [r.status for r in routes] == [404, 404]
    assert [g.read_review(repo.root, n).review["state"] for n in (1, 2)] == ["done", "done"]


def test_reviews_merged_or_closed_before_are_migrated_and_keep_their_span(repo, redline, server, note):
    branches = {n: g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for n, name in ((2, "second"), (3, "third"))}
    worktrees = {1: repo.worktree} | branches
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    for path in branches.values():
        redline.ok(path, "open", note(f"# Add {path.name}\n"))
    start = g.commit_of(repo.root, "main")
    heads = {n: g.head(path) for n, path in worktrees.items()}
    files = {1: "notes.txt", 2: "second.txt", 3: "third.txt"}
    threads = {n: server.new_thread(repo.name, n, path=files[n], side="new", lines=(1, 1), commit=heads[n], body="Still needed?") for n in worktrees}
    before = {n: server.review(repo.name, n) for n in worktrees}
    landed = g.land(repo, "feature")
    for n in worktrees:
        g.as_format_1(repo.root, n)
    g.finished_before(repo.root, 1, "merged", mergeCommit=landed, mergedBase=start, mergedHead=heads[1])
    g.finished_before(repo.root, 2, "closed", closedBase=start, closedHead=heads[2])
    g.finished_before(repo.root, 3, "closed")
    redline.ok(repo.root, "migrate")
    moved_on = {n: g.commit_files(path, {"notes.txt": "rewritten\n"}, "Go on after it finished") for n, path in worktrees.items()}

    entries = {n: entry(server, repo, n) for n in worktrees}
    views = {n: server.review(repo.name, n) for n in worktrees}

    assert {n: (e["state"], e["status"], e["new"], e["head"]) for n, e in entries.items()} == {
        1: ("merged", None, [], heads[1]),
        2: ("closed", None, [], heads[2]),
        3: ("closed", None, [], heads[3]),
    }
    for n in (1, 2, 3):
        assert (views[n]["head"], views[n]["mergeBase"]) == (heads[n], start)
        assert views[n]["files"] == before[n]["files"]
        assert [t["position"] for t in views[n]["threads"] if t["id"] == threads[n]] == [{"startLine": 1, "endLine": 1}]
    assert moved_on[3] != heads[3]
    assert "merged" in redline.ok(repo.root, "show", "-r", "1").out.splitlines()[1]

    g.remove_worktree(repo, branches[3])
    g.delete_branch(repo.root, "third")
    without_its_branch = server.review(repo.name, 3)

    assert (without_its_branch["head"], without_its_branch["mergeBase"], without_its_branch["files"]) == (heads[3], start, before[3]["files"])
    assert entry(server, repo, 3)["head"] == heads[3]
    worktrees[3] = repo.root

    for n, path in worktrees.items():
        refs_before = g.refs(repo.root, "refs/redline/")
        refused = [
            server.act(repo.name, n, "direct", "describe", text="# Too late\n").status,
            server.act(repo.name, n, "direct", "resolve", thread=threads[n]).status,
            server.done(repo.name, n).status,
            redline(path, "done", "-r", n).status,
            redline(path, "describe", "-r", n, note("# Too late\n")).status,
        ]

        assert refused == [409, 409, 409, 1, 1], n
        assert g.refs(repo.root, "refs/redline/") == refs_before

        server.act_ok(repo.name, n, "direct", "reply", thread=threads[n], body="A late word.")
        redline.ok(path, "reply", "-r", n, "conversation", note("The agent's late word."))

        review = g.read_review(repo.root, n)
        assert review.messages(threads[n])[-1] == "A late word."
        assert review.messages("conversation") == ["The agent's late word."]
        assert review.review["state"] == ("merged" if n == 1 else "closed")
