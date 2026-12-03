"""Rule 120: the clone of a review. The record names the shared git directory the review was opened in, and every
read of code goes there. A clone missing from that path reads as a branch that is gone: the review shows no changes,
needs input, takes what needs no code and refuses what needs code; `coduck register`, run where the clone is now,
records its new path, and takes any clone: one that does not hold the review's branch makes it read as a review whose
branch is gone, which is the user's to see and set right."""

import shutil
from pathlib import Path

import gitfixtures as g
import runfixtures as rf
import statefixtures as sf
from conftest import AGENT

DESCRIPTION = "# Keep the split as tall as its column\n\nThe split view keeps its height.\n"
TROUBLESHOOTING = (21, 22)


def open_review(coduck, worktree: Path, note, description: str = DESCRIPTION) -> str:
    return coduck.opened(coduck.ok(worktree, "open", note(description)))


def clone_of(repo: g.Repo) -> str:
    return str(repo.git_dir.resolve())


def move_away(repo: g.Repo, tmp_path: Path, repair: bool = False) -> Path:
    """Moves the repo's folder elsewhere, as a person who moves a checkout does, so that its git directory is gone
    from the path the review recorded; with repair, its linked worktrees find it again. Answers the new folder."""
    moved = tmp_path / "moved" / repo.name
    moved.parent.mkdir(parents=True)
    shutil.move(repo.root, moved)
    if repair:
        g.repair_worktrees(moved)
    return moved


def missing(name: str, clone: str) -> str:
    return f"the clone of review {name} is missing from {clone}; run coduck register in the clone where it is now"


def tip(isolated, name: str) -> str:
    return g.commit_of(sf.state_path(isolated), g.review_ref(name))


def test_the_record_names_the_clone(repo, coduck, server, note, isolated, tmp_path):
    twin = g.make_repo(tmp_path / "twins", "demo")
    inside = twin.worktree / "sub"
    inside.mkdir()

    here = open_review(coduck, repo.worktree, note)
    there = open_review(coduck, inside, note, "# Keep the split in the twin\n")
    store = sf.state_path(isolated)

    assert {name: g.read_review(store, name).review["clone"] for name in (here, there)} == {here: clone_of(repo), there: clone_of(twin)}
    assert [server.review(name)["clone"] for name in (here, there)] == [{"path": clone_of(repo), "missing": False}, {"path": clone_of(twin), "missing": False}]
    assert [server.entry(name)["clone"] for name in (here, there)] == [{"path": clone_of(repo), "missing": False}, {"path": clone_of(twin), "missing": False}]
    assert f"clone {clone_of(repo)}" in coduck.ok(tmp_path, "show", "-r", here).out.split("\n")
    assert server.review(here)["head"] == g.head(repo.worktree)
    assert server.review(there)["head"] == g.head(twin.worktree)


def test_a_missing_clone_shows_no_changes_and_needs_input(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    coduck.ok(repo.worktree, "comment", f"doc.md:{TROUBLESHOOTING[0]}-{TROUBLESHOOTING[1]}", note("Say which status."))
    server.new_thread(name, path="notes.txt", side="new", lines=None, commit=head, body="Is the list still needed?")
    server.post_all(name, "approve").expect_ok()
    assert server.entry(name)["status"] == "approved"
    clone = clone_of(repo)

    move_away(repo, tmp_path)
    view = server.review(name)
    entry = server.entry(name)
    shown = coduck.ok(tmp_path, "show", "-r", name).out.split("\n")

    assert (view["head"], view["mergeBase"], view["commits"], view["files"], view["unchangedFiles"]) == (None, None, [], [], [])
    assert [(t["outdated"], t["position"], t["place"]) for t in view["threads"] if t["id"] != "conversation"] == [(True, None, None)] * 2
    assert (view["status"], view["clone"]) == ("needs-input", {"path": clone, "missing": True})
    assert (entry["status"], entry["head"], entry["clone"]) == ("needs-input", None, {"path": clone, "missing": True})
    assert f"clone {clone}, missing" in shown
    assert "head gone, merge base none" in shown
    assert view["description"] == DESCRIPTION


def test_a_missing_clone_refuses_what_needs_code_and_takes_messages_and_notes(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    clone = clone_of(repo)
    agents = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    suggested = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Shorter:\n\n```suggestion\nfour\n```")
    coduck.ok(tmp_path, "products", "new", "-t", "CoDuck's page")
    move_away(repo, tmp_path, repair=True)
    before = tip(isolated, name)
    refusal = missing(name, clone)

    commands = [
        coduck(repo.worktree, "comment", "-r", name, "doc.md:1", note("On a line.")),
        coduck(repo.worktree, "comment", "-r", name, "notes.txt", note("On the file.")),
        coduck(repo.worktree, "base", "-r", name, "main"),
        coduck(repo.worktree, "pull", "-r", name),
        coduck(repo.worktree, "ready", "-r", name),
    ]
    answers = [
        server.act(name, "direct", "thread", anchor={"path": "doc.md", "side": "new", "startLine": 1, "endLine": 1, "commit": head}, body="On a line."),
        server.act(name, "direct", "thread", anchor={"path": "notes.txt", "side": "new", "commit": head}, body="On the file."),
        server.act(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n"),
        server.act(name, "direct", "apply", thread=suggested, message=0),
        server.post(f"/api/reviews/{name}/base", {"base": "main"}),
    ]

    assert [(r.status, r.out, r.err) for r in commands] == [(1, "", f"coduck: {refusal}\n")] * len(commands)
    assert [(a.status, a.json["error"]) for a in answers] == [(409, refusal)] * len(answers)
    assert tip(isolated, name) == before

    taken = [
        coduck(repo.worktree, "reply", "-r", name, "conversation", note("The checkout moved.")),
        coduck(repo.worktree, "resolve", "-r", name, agents),
        coduck(repo.worktree, "reopen", "-r", name, agents),
        coduck(repo.worktree, "describe", "-r", name, note(DESCRIPTION + "\nIt moved meanwhile.\n")),
        coduck(repo.worktree, "note", "-r", name, note("Waits for the checkout to settle.")),
        coduck(repo.worktree, "product", "-r", name, "2-coducks-page"),
        coduck(repo.worktree, "label", "-r", name, "page"),
    ]
    served = [
        server.act(name, "direct", "reply", thread=agents, body="Still open."),
        server.act(name, "direct", "resolve", thread=agents),
        server.post(f"/api/reviews/{name}/notes", {"text": "Noted by the reviewer."}),
    ]

    assert [(r.status, r.err) for r in taken] == [(0, "")] * len(taken)
    assert [a.status for a in served] == [200] * len(served), [a.body for a in served]
    assert len(g.history(sf.state_path(isolated), g.review_ref(name))) == len(g.history(sf.state_path(isolated), before)) + len(taken) + len(served)
    record = g.read_review(sf.state_path(isolated), name).review
    assert (record["product"], record["labels"], record["clone"], record["state"]) == ("2-coducks-page", ["page"], clone, "open")


def test_done_on_a_missing_clone_records_the_span_of_the_trailers(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    start = g.merge_base(repo.root, "main", "feature")
    later = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth item")
    coduck.ok(repo.worktree, "reply", "conversation", note("A fifth item is in."))
    store = sf.state_path(isolated)
    assert g.trailers(store, g.review_ref(name))[:2] == [f"Head: {later}", f"Merge-Base: {start}"]
    move_away(repo, tmp_path)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Where did the checkout go?")
    unspanned = g.trailers(store, g.review_ref(name))

    done = server.done(name)
    record = g.read_review(store, name).review

    assert not any(line.startswith(("Head:", "Merge-Base:")) for line in unspanned)
    assert done.ok, done.body
    assert (record["state"], record["doneHead"], record["doneBase"]) == ("done", later, start)
    assert g.trailers(store, g.review_ref(name))[:2] == [f"Head: {later}", f"Merge-Base: {start}"]


def test_register_records_a_moved_clone(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    finished_worktree = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    finished = open_review(coduck, finished_worktree, note, "# Add second\n")
    server.done(finished).expect_ok()
    moved = move_away(repo, tmp_path, repair=True)
    store = sf.state_path(isolated)
    before = tip(isolated, name)
    active = server.entry(name)["activity"]
    unregistered = coduck(repo.worktree, "show")

    registered = coduck(repo.worktree, "register")
    of_the_finished = coduck(repo.worktree, "register", "-r", finished)
    record = g.read_review(store, name).review
    commit = g.commit_info(store, g.review_ref(name))
    waited = coduck(repo.worktree, "wait", "-s", before, "-t", "1")
    clone = str((moved / ".git").resolve())

    assert (unregistered.status, unregistered.err) == (1, "coduck: branch feature has no open review in this clone\n")
    assert (registered.status, registered.out, registered.err) == (0, f"review {name} is in the clone {clone}\n", "")
    assert (of_the_finished.status, of_the_finished.out) == (0, f"review {finished} is in the clone {clone}\n")
    assert record["clone"] == clone
    assert (commit.parents, commit.message.split("\n")[0]) == ([before], f"register by {AGENT}")
    assert g.changed_paths(store, g.review_ref(name)) == {"review.json"}
    assert waited.status == 1, waited.out
    assert server.entry(name)["activity"] == active
    assert (server.review(name)["head"], server.review(name)["clone"]) == (head, {"path": clone, "missing": False})
    assert server.thread(name, tid)["position"] == {"startLine": TROUBLESHOOTING[0], "endLine": TROUBLESHOOTING[1]}
    assert f"clone {clone}" in coduck.ok(repo.worktree, "show").out.split("\n")


def test_register_takes_a_clone_of_something_else(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    on_lines = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    on_file = server.new_thread(name, path="notes.txt", side="new", lines=None, commit=head, body="Is the list still needed?")
    coduck.ok(repo.worktree, "reply", on_lines, note("Status 1, as the code says."))
    finished_worktree = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    finished = open_review(coduck, finished_worktree, note, "# Add second\n")
    server.done(finished).expect_ok()
    store = sf.state_path(isolated)
    threads = {n: g.read_review(store, n).threads for n in (name, finished)}
    move_away(repo, tmp_path)
    other = g.make_repo(tmp_path / "elsewhere", "other")
    g.rename_branch(other.root, "feature", "topic")
    clone = clone_of(other)

    registered = [coduck(other.worktree, "register", "-r", n) for n in (name, finished)]
    view = server.review(name)

    assert [(r.status, r.out, r.err) for r in registered] == [(0, f"review {n} is in the clone {clone}\n", "") for n in (name, finished)]
    assert [g.read_review(store, n).review["clone"] for n in (name, finished)] == [clone, clone]
    assert {n: g.read_review(store, n).threads for n in (name, finished)} == threads
    assert (view["head"], view["mergeBase"], view["commits"], view["files"], view["clone"]) == (None, None, [], [], {"path": clone, "missing": False})
    assert (view["status"], server.entry(name)["status"]) == ("needs-input", "needs-input")
    assert sorted((t["id"], t["outdated"], t["position"], t["place"]) for t in view["threads"] if t["id"] != "conversation") == sorted([(on_lines, True, None, None), (on_file, True, None, None)])
    assert [e["body"] for e in server.thread(name, on_lines)["events"] if e["type"] == "message"] == ["Say which status.", "Status 1, as the code says."]


def test_runs_on_a_missing_clone_are_refused(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    clone = clone_of(repo)
    move_away(repo, tmp_path)

    started = server.post(f"/api/reviews/{name}/runs", {"kind": "sql", "file": None, "parts": ["select 1;"], "on": {"source": "installed", "version": "1.5.6"}}, headers=rf.keyed())

    assert (started.status, started.json["error"]) == (409, missing(name, clone))
