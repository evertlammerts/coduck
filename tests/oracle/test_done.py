"""Rules 35, 36 and 56: Done ends a review and takes no note, and CoDuck does not merge."""

import json
import time
from datetime import datetime

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from coduck import issues
from conftest import AGENT, REVIEWER, Server, side_trailers

TROUBLESHOOTING = (21, 22)
SUGGESTION = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"


def version(store, name: str) -> str:
    return g.commit_of(store, g.review_ref(name))


def lines(items: list[str]) -> str:
    return "".join(f"{item}\n" for item in items)


def test_done_ends_the_review_and_records_its_span(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head, start = g.head(repo.worktree), g.commit_of(repo.root, "main")
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="A fourth note.")
    before, version_before = server.review(name), version(store, name)
    started = int(time.time())

    marked = server.done(name)

    assert marked.status == 200, marked.body
    assert marked.json == {"version": g.version_of(store, g.review_ref(name))}
    record = g.read_review(store, name).review
    assert record == before["review"] | {"state": "done", "finished": record["finished"], "doneBase": start, "doneHead": head}
    assert started <= datetime.fromisoformat(record["finished"]).timestamp() <= time.time()
    commit = g.commit_info(store, g.review_ref(name))
    assert (commit.parents, commit.author_name, st.without_action(commit.message)) == ([version_before], REVIEWER, f"done by {REVIEWER}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("reviewer")))
    assert g.changed_paths(store, g.review_ref(name)) == {"review.json"}

    g.commit_files(repo.worktree, {"notes.txt": "rewritten\n"}, "Go on after Done")
    moved_on = server.review(name), server.entry(name), server.get(f"/api/reviews/{name}/news").json
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    deleted = server.review(name), server.entry(name), server.get(f"/api/reviews/{name}/news").json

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
    shown = server.get(f"/api/reviews/{name}/file?path=notes.txt")
    assert shown.status == 200, shown.body
    assert shown.json["newText"] == g.NOTES_ON_BRANCH
    assert coduck(repo.root, "review", "show", "-r", name).status == 0


def test_done_is_refused_while_drafts_exist(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    draft = server.act_ok(name, "scratch", "reply", thread="conversation", body="Not posted yet.").json["id"]
    refs_before = (g.refs(repo.root), g.refs(store))

    by_the_page = server.done(name)
    by_the_command = coduck(repo.worktree, "review", "done")

    assert by_the_page.status == 409, by_the_page.body
    assert "draft" in by_the_page.json["error"]
    assert by_the_command.status == 1
    assert "draft" in by_the_command.err
    assert (g.refs(repo.root), g.refs(store)) == refs_before
    assert [d["id"] for d in server.drafts(name)] == [draft]

    server.delete(f"/api/reviews/{name}/drafts/{draft}").expect_ok()
    marked = server.done(name)

    assert marked.status == 200, marked.body
    assert g.read_review(store, name).review["state"] == "done"


def test_done_goes_through_with_pending_edits(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    (edit,) = g.read_review(store, name).edits

    marked = server.done(name)
    pulled = coduck(repo.worktree, "review", "pull", "-r", name)

    assert marked.status == 200, marked.body
    review = g.read_review(store, name)
    assert review.review["state"] == "done"
    assert "note" not in review.review
    assert review.edits[edit]["state"] == "pending"
    assert [(e["id"], e["state"]) for e in server.review(name)["edits"]] == [(edit, "pending")]
    assert server.entry(name)["pendingEdits"] == 1
    assert pulled.status == 1
    assert pulled.err.strip()
    assert (repo.worktree / "notes.txt").read_text() == g.NOTES_ON_BRANCH


def test_done_review_takes_messages_only_and_frees_its_branch(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    g.create_branch(repo.root, "stable", "main")
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=SUGGESTION)
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    (edit,) = g.read_review(store, name).edits
    server.done(name).expect_ok()
    worktree = repo.worktree

    in_the_thread = server.act(name, "direct", "reply", thread=tid, body="A late thought.")
    agent_in_the_thread = coduck(worktree, "review", "reply", "-r", name, tid, note("The agent's late answer."))
    in_the_conversation = server.act(name, "direct", "reply", thread="conversation", body="Thanks.")
    agent_in_the_conversation = coduck(worktree, "review", "reply", "-r", name, "conversation", note("The agent's thanks."))

    assert [in_the_thread.status, in_the_conversation.status] == [200, 200], [in_the_thread.body, in_the_conversation.body]
    assert [agent_in_the_thread.status, agent_in_the_conversation.status] == [0, 0], [agent_in_the_thread.err, agent_in_the_conversation.err]
    review = g.read_review(store, name)
    assert review.messages(tid)[-2:] == ["A late thought.", "The agent's late answer."]
    assert review.messages("conversation") == ["Thanks.", "The agent's thanks."]

    ref_before = version(store, name)
    by_the_page = {
        "thread": server.act(name, "direct", "thread", anchor=Server.anchor("calc.py", "new", (2, 2), head), body="Too late."),
        "resolve": server.act(name, "direct", "resolve", thread=tid),
        "reopen": server.act(name, "direct", "reopen", thread=tid),
        "apply": server.act(name, "direct", "apply", thread=tid, message=0),
        "edit": server.act(name, "direct", "edit", path="calc.py", commit=head, text="late\n"),
        "withdraw": server.act(name, "direct", "withdraw", edit=edit),
        "describe": server.act(name, "direct", "describe", text="# Too late\n"),
        "draft": server.act(name, "scratch", "reply", thread="conversation", body="A draft, too late."),
        "post": server.post_all(name, "approve", summary="Too late."),
        "base": server.post(f"/api/reviews/{name}/base", {"base": "stable"}),
        "done": server.done(name),
    }
    by_the_command = {
        "describe": coduck(worktree, "review", "text", "-r", name, note("# Too late\n")),
        "resolve": coduck(worktree, "review", "resolve", "-r", name, tid),
        "reopen": coduck(worktree, "review", "reopen", "-r", name, tid),
        "comment": coduck(worktree, "review", "comment", "-r", name, "calc.py:2", note("Too late.")),
        "pull": coduck(worktree, "review", "pull", "-r", name),
        "base": coduck(worktree, "review", "set", "-r", name, "base", "stable"),
        "done": coduck(worktree, "review", "done", "-r", name),
    }

    # Rule 369: a reopen of an open thread and a done of a done review set what is there already, so they are nothing.
    nothing = {"reopen", "done"}
    assert {kind: answer.status for kind, answer in by_the_page.items() if answer.status != (200 if kind in nothing else 409)} == {}
    assert {kind: r.status for kind, r in by_the_command.items() if (r.status, bool(r.err.strip())) != ((0, False) if kind in nothing else (1, True))} == {}
    assert version(store, name) == ref_before
    assert server.drafts(name) == []

    reopened = coduck(worktree, "review", "new", note("# The same branch, reviewed again\n"))

    assert reopened.status == 0, reopened.err
    again = g.read_review(store, coduck.opened(reopened)).review
    assert (again["branch"], again["state"]) == ("feature", "open")
    assert g.read_review(store, name).review["state"] == "done"
    assert json.loads(coduck.ok(worktree, "review", "show", "-j").out)["review"]["title"] == "The same branch, reviewed again"


def test_wait_returns_on_done(repo, coduck, server, note):
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    names = [coduck.opened(coduck(path, "review", "new", note(text))) for path, text in ((repo.worktree, g.DESCRIPTION), (second, "# Add an unrelated file\n"))]
    waiting = [coduck.spawn(path, "review", "wait", "-r", name, "-s", coduck.version(path), "-t", "30") for name, path in zip(names, (repo.worktree, second), strict=True)]

    server.done(names[0]).expect_ok()
    server.done(names[1]).expect_ok()
    woke = [coduck.finish(proc, timeout=20) for proc in waiting]

    assert [w.status for w in woke] == [0, 0], [w.err for w in woke]
    assert ["  the review is done now" in w.out.splitlines() for w in woke] == [True, True]


def test_a_done_by_the_command_wakes_a_waiter_of_the_same_name(repo, coduck, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-r", name, "-s", coduck.version(repo.worktree), "-t", "30")

    coduck.ok(repo.worktree, "review", "done")
    woke = coduck.finish(waiting, timeout=20)

    assert woke.status == 0, woke.err
    assert f"done by {AGENT}" in woke.out
    assert "the review is done" in woke.out


def test_done_after_the_branch_landed_keeps_the_span_last_reviewed(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    start, first = g.commit_of(repo.root, "main"), g.head(repo.worktree)
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=first, body="Add a fifth note too.")
    second = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    coduck.ok(repo.worktree, "review", "reply", tid, note("Added."))
    reviewed = server.review(name)
    landed = g.land(repo, "feature")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note(f"Landed in main as {landed}."))

    assert (server.review(name)["head"], server.review(name)["mergeBase"]) == (second, second)
    assert st.without_action_trailer(g.trailers(store, g.review_ref(name))) == [f"Head: {second}", f"Merge-Base: {start}", *side_trailers("agent")]
    for git_dir in (repo.root, store):
        g.git(git_dir, "config", "trailer.separators", "=")
        g.git(git_dir, "config", "trailer.head.key", "Kopf")

    marked = server.done(name)

    for git_dir in (repo.root, store):
        g.forget_setting(git_dir, "trailer.separators")
        g.forget_setting(git_dir, "trailer.head.key")
    assert marked.status == 200, marked.body
    record = g.read_review(store, name).review
    assert (record["doneBase"], record["doneHead"]) == (start, second)
    assert st.without_action_trailer(g.trailers(store, g.review_ref(name))) == [f"Head: {second}", f"Merge-Base: {start}", *side_trailers("reviewer")]
    view = server.review(name)
    assert (view["head"], view["mergeBase"]) == (second, start)
    assert view["files"] == reviewed["files"]
    assert [c["sha"] for c in view["commits"]] == [first, second]
    assert server.entry(name)["head"] == second


def test_done_after_the_branch_is_gone_keeps_the_span_last_reviewed(repo, coduck, server, isolated, note):
    other = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    kept_name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    gone_name = coduck.opened(coduck(other, "review", "new", note("# Add an unrelated file\n")))
    names = (kept_name, gone_name)
    store = sf.state_path(isolated)
    start, head, pruned = g.commit_of(repo.root, "main"), g.head(repo.worktree), g.head(other)
    for name, path, commit in ((kept_name, "notes.txt", head), (gone_name, "extra.txt", pruned)):
        server.new_thread(name, path=path, side="new", lines=(1, 1), commit=commit, body="Still needed?")
    reviewed = server.review(kept_name)
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    g.remove_worktree(repo, other)
    g.delete_branch(repo.root, "second")
    g.prune_unreachable(repo.root)
    for name in names:
        server.act_ok(name, "direct", "reply", thread="conversation", body="Where did it go?")

    assert (g.has_object(repo.root, head), g.has_object(repo.root, pruned)) == (True, False)
    assert [st.without_action_trailer(g.trailers(store, g.review_ref(n))) for n in names] == [[f"Head: {commit}", f"Merge-Base: {start}", *side_trailers("reviewer")] for commit in (head, pruned)]

    marked = [server.done(n) for n in names]

    assert [m.status for m in marked] == [200, 200], [m.body for m in marked]
    kept, gone = (g.read_review(store, n).review for n in names)
    assert (kept["doneBase"], kept["doneHead"]) == (start, head)
    assert (gone["doneBase"], gone["doneHead"]) == (start, pruned)
    assert st.without_action(g.commit_info(store, g.review_ref(kept_name)).message) == f"done by {REVIEWER}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("reviewer"))
    assert st.without_action(g.commit_info(store, g.review_ref(gone_name)).message) == f"done by {REVIEWER}\n\nHead: {pruned}\nMerge-Base: {start}\n" + lines(side_trailers("reviewer"))
    view = server.review(kept_name)
    assert (view["head"], view["mergeBase"], view["files"]) == (head, start, reviewed["files"])
    unchecked = server.review(gone_name)
    assert (unchecked["head"], unchecked["mergeBase"], unchecked["files"]) == (pruned, start, [])


def test_command_done_ends_the_review(repo, coduck, server, isolated, note):
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    first_name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))
    names = (first_name, second_name)
    store = sf.state_path(isolated)

    marked = [coduck(repo.worktree, "review", "done"), coduck(second, "review", "done", "-r", second_name)]

    assert [(r.status, r.out) for r in marked] == [(0, f"review {first_name} is done\n"), (0, f"review {second_name} is done\n")], [r.err for r in marked]
    assert [g.read_review(store, n).review["state"] for n in names] == ["done"] * 2
    assert [g.commit_info(store, g.review_ref(n)).author_name for n in names] == [AGENT] * 2
    assert coduck.ok(second, "review", "show", "-r", second_name).out.splitlines()[2] == "second into main, done"

    tip = g.commit_of(store, g.review_ref(first_name))
    again = coduck(repo.worktree, "review", "done", "-r", first_name)

    # Rule 369: a done of a done review is nothing, which is no refusal and writes no commit.
    assert (again.status, again.out, again.err) == (0, f"review {first_name} is done\n", "")
    assert g.commit_of(store, g.review_ref(first_name)) == tip


def test_the_server_does_not_merge(repo, coduck, server, isolated, note):
    worktree = repo.worktree
    g.create_branch(repo.root, "stable", "main")
    other = g.branch_worktree(repo, "other", {"extra.txt": "extra\n"}, "Add an unrelated file")
    made: dict[str, str] = {}

    def path() -> str:
        return f"/api/reviews/{made['name']}"

    def opened() -> None:
        made["name"] = coduck.opened(coduck(worktree, "review", "new", note(g.DESCRIPTION)))

    def thread() -> None:
        made["thread"] = server.new_thread(made["name"], path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(worktree), body=SUGGESTION)

    def edit() -> None:
        server.act_ok(made["name"], "direct", "edit", path="notes.txt", commit=g.head(worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
        made["edit"] = next(e["id"] for e in server.review(made["name"])["edits"] if e["path"] == "notes.txt")

    def draft() -> None:
        made["draft"] = server.act_ok(made["name"], "scratch", "reply", thread="conversation", body="A draft.").json["id"]

    def drop() -> None:
        draft()
        server.delete(f"{path()}/drafts/{made['draft']}").expect_ok()

    def another() -> None:
        made["other"] = coduck.opened(coduck(other, "review", "new", note("# Add an unrelated file\n")))

    actions = {
        "open": opened,
        "thread": thread,
        "reply": lambda: coduck.ok(worktree, "review", "reply", made["thread"], note("Shorter it is.")),
        "resolve": lambda: server.act_ok(made["name"], "direct", "resolve", thread=made["thread"]),
        "reopen": lambda: coduck.ok(worktree, "review", "reopen", made["thread"]),
        "comment": lambda: coduck.ok(worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?")),
        "apply": lambda: server.act_ok(made["name"], "direct", "apply", thread=made["thread"], message=0),
        "edit": edit,
        "withdraw": lambda: server.act_ok(made["name"], "direct", "withdraw", edit=made["edit"]),
        "pull": lambda: coduck.ok(worktree, "review", "pull"),
        "describe by the command": lambda: coduck.ok(worktree, "review", "text", note(g.DESCRIPTION + "\nOne more paragraph.\n")),
        "describe by the page": lambda: server.act_ok(made["name"], "direct", "describe", text=g.DESCRIPTION),
        "draft": draft,
        "draft changed": lambda: server.put(f"{path()}/drafts/{made['draft']}", {"kind": "reply", "thread": "conversation", "body": "A reworded draft."}).expect_ok(),
        "post all": lambda: server.post_all(made["name"], "approve").expect_ok(),
        "draft dropped": drop,
        "base by the command": lambda: coduck.ok(worktree, "review", "set", "base", "stable"),
        "base by the page": lambda: server.post(f"{path()}/base", {"base": "main"}).expect_ok(),
        "done by the page": lambda: server.done(made["name"]).expect_ok(),
        "a message after done": lambda: server.act_ok(made["name"], "direct", "reply", thread="conversation", body="Thanks."),
        "another open": another,
        "done by the command": lambda: coduck.ok(other, "review", "done"),
    }
    moved = {}

    for what, action in actions.items():
        before = g.refs(repo.root)
        action()
        after = g.refs(repo.root)
        if after != before:
            moved[what] = {name: (before.get(name), after.get(name)) for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
    routes = [server.post(f"{path()}/{name}") for name in ("merge", "close")]

    assert moved == {}
    assert [r.status for r in routes] == [404, 404]
    assert [g.read_review(sf.state_path(isolated), made[n]).review["state"] for n in ("name", "other")] == ["done", "done"]


def test_reviews_merged_or_closed_before_are_migrated_and_keep_their_span(repo, coduck, server, isolated, note):
    branches = {n: g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}") for n, name in ((2, "second"), (3, "third"))}
    worktrees = {1: repo.worktree} | branches
    store = sf.state_path(isolated)
    opened = {1: coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))}
    for n, path in branches.items():
        opened[n] = coduck.opened(coduck(path, "review", "new", note(f"# Add {path.name}\n")))
    start = g.commit_of(repo.root, "main")
    heads = {n: g.head(path) for n, path in worktrees.items()}
    files = {1: "notes.txt", 2: "second.txt", 3: "third.txt"}
    threads = {n: server.new_thread(opened[n], path=files[n], side="new", lines=(1, 1), commit=heads[n], body="Still needed?") for n in worktrees}
    before = {n: server.review(opened[n]) for n in worktrees}
    landed = g.land(repo, "feature")
    for n in worktrees:
        g.as_format_7(store, opened[n], repo.root, n)
        g.as_format_1(repo.root, n)
    g.finished_before(repo.root, 1, "merged", mergeCommit=landed, mergedBase=start, mergedHead=heads[1])
    g.finished_before(repo.root, 2, "closed", closedBase=start, closedHead=heads[2])
    g.finished_before(repo.root, 3, "closed")
    coduck.ok(repo.root, "state", "migrate")
    titles = {1: g.TITLE} | {n: f"Add {path.name}" for n, path in branches.items()}
    names = {n: issues.name_for(f"{repo.name}{n}", titles[n]) for n in worktrees}
    moved_on = {n: g.commit_files(path, {"notes.txt": "rewritten\n"}, "Go on after it finished") for n, path in worktrees.items()}

    entries = {n: server.entry(names[n]) for n in worktrees}
    views = {n: server.review(names[n]) for n in worktrees}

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
    assert coduck.ok(repo.root, "review", "show", "-r", names[1]).out.splitlines()[2] == "feature into main, merged"

    g.remove_worktree(repo, branches[3])
    g.delete_branch(repo.root, "third")
    without_its_branch = server.review(names[3])

    assert (without_its_branch["head"], without_its_branch["mergeBase"], without_its_branch["files"]) == (heads[3], start, before[3]["files"])
    assert server.entry(names[3])["head"] == heads[3]
    worktrees[3] = repo.root

    for n, path in worktrees.items():
        refs_before = g.refs(store, g.STORED)
        refused = [
            server.act(names[n], "direct", "describe", text="# Too late\n").status,
            server.act(names[n], "direct", "resolve", thread=threads[n]).status,
            server.done(names[n]).status,
            coduck(path, "review", "done", "-r", names[n]).status,
            coduck(path, "review", "text", "-r", names[n], note("# Too late\n")).status,
        ]

        # Rule 369: a done of a finished review is nothing, which is no refusal and writes no commit.
        assert refused == [409, 409, 200, 0, 1], n
        assert g.refs(store, g.STORED) == refs_before

        server.act_ok(names[n], "direct", "reply", thread=threads[n], body="A late word.")
        coduck.ok(path, "review", "reply", "-r", names[n], "conversation", note("The agent's late word."))

        review = g.read_review(store, names[n])
        assert review.messages(threads[n])[-1] == "A late word."
        assert review.messages("conversation") == ["The agent's late word."]
        assert review.review["state"] == ("merged" if n == 1 else "closed")
