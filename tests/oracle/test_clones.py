"""Rules 120 and 360: the clone of a review. The registry of the state repository's folder on this machine names the
clones of each product by their shared git directories, in the order they came, and no record names one: an open puts
the clone it runs in there. A review's clone is the first registered clone of its product that has its branch, else the
first that holds its recorded head, and every read of code goes there. A review with no such clone, as after the clone's
folder moved, reads as a branch that is gone: the review shows no changes, keeps the state its history gives, takes what
needs no code and refuses what needs code, until a command run where the clone is now, which its remotes fit, finds it
again; `coduck product register` puts the clone it runs in in the registry for the product its remotes fit and commits
nothing, and takes any clone: one that holds neither the review's branch nor its recorded head leaves the review
reading as one whose branch is gone, which is the user's to see and set right."""

import json
import shutil
from pathlib import Path

import gitfixtures as g
import runfixtures as rf
import statefixtures as sf

DESCRIPTION = "# Keep the split as tall as its column\n\nThe split view keeps its height.\n"
TROUBLESHOOTING = (21, 22)


def open_review(coduck, worktree: Path, note, description: str = DESCRIPTION) -> str:
    return coduck.opened(coduck.ok(worktree, "review", "new", note(description)))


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


def missing(name: str, branch: str = g.BRANCH, product: str = sf.REVIEWED_PRODUCT) -> str:
    return f"no clone of product {product} on this machine has branch {branch} of review {name}; run the command in a clone that has it, or put such a clone in the registry with coduck product register"


def registry(isolated) -> dict:
    """The registry of clones of the state repository of the test, rule 360."""
    return json.loads((isolated.state / "coduck" / "clones.json").read_text())


def tip(isolated, name: str) -> str:
    return g.commit_of(sf.state_path(isolated), g.review_ref(name))


def test_the_registry_names_the_clone(repo, coduck, server, note, isolated, tmp_path):
    twin = g.make_repo(tmp_path / "twins", "demo")
    g.rename_branch(twin.root, g.BRANCH, "split")
    inside = twin.worktree / "sub"
    inside.mkdir()

    here = open_review(coduck, repo.worktree, note)
    there = open_review(coduck, inside, note, "# Keep the split in the twin\n")
    store = sf.state_path(isolated)

    assert ["clone" in g.read_review(store, name).review for name in (here, there)] == [False, False]
    assert registry(isolated) == {"format": 1, "clones": {sf.REVIEWED_PRODUCT: [clone_of(repo), clone_of(twin)]}}
    assert [server.review(name)["clone"] for name in (here, there)] == [{"path": clone_of(repo)}, {"path": clone_of(twin)}]
    assert [server.entry(name)["clone"] for name in (here, there)] == [{"path": clone_of(repo)}, {"path": clone_of(twin)}]
    assert f"clone {clone_of(repo)}" in coduck.ok(tmp_path, "review", "show", "-r", here).out.split("\n")
    assert server.review(here)["head"] == g.head(repo.worktree)
    assert server.review(there)["head"] == g.head(twin.worktree)


def test_a_missing_clone_shows_no_changes_and_keeps_its_state(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    coduck.ok(repo.worktree, "review", "comment", f"doc.md:{TROUBLESHOOTING[0]}-{TROUBLESHOOTING[1]}", note("Say which status."))
    server.new_thread(name, path="notes.txt", side="new", lines=None, commit=head, body="Is the list still needed?")
    server.post_all(name, "approve").expect_ok()
    assert server.entry(name)["status"] == "approved"

    move_away(repo, tmp_path)
    view = server.review(name)
    entry = server.entry(name)
    shown = coduck.ok(tmp_path, "review", "show", "-r", name).out.split("\n")

    assert (view["head"], view["mergeBase"], view["commits"], view["files"], view["unchangedFiles"]) == (None, None, [], [], [])
    assert [(t["outdated"], t["position"], t["place"]) for t in view["threads"] if t["id"] != "conversation"] == [(True, None, None)] * 2
    # The state reads the recorded head, which no move of a clone changes.
    assert (view["status"], view["clone"]) == ("approved", None)
    assert (entry["status"], entry["head"], entry["clone"]) == ("approved", None, None)
    assert "no clone on this machine" in shown
    assert "head gone, merge base none" in shown
    assert view["description"] == DESCRIPTION


def test_a_missing_clone_refuses_what_needs_code_and_takes_messages_and_notes(repo, coduck, server, note, isolated, tmp_path):
    # Named before 1.5.0, so that the review changes its product as every review of before does.
    name = g.named_before(sf.state_path(isolated), open_review(coduck, repo.worktree, note))
    head = g.head(repo.worktree)
    agents = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    suggested = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Shorter:\n\n```suggestion\nfour\n```")
    coduck.ok(tmp_path, "product", "new", "-t", "CoDuck's page")
    # The commands run outside every clone: in the moved clone, which has the branch at the recorded head, they would
    # read the code there (rule 434 of the commands).
    move_away(repo, tmp_path, repair=True)
    before = tip(isolated, name)
    refusal = missing(name)

    commands = [
        coduck(tmp_path, "review", "comment", "-r", name, "doc.md:1", note("On a line.")),
        coduck(tmp_path, "review", "comment", "-r", name, "notes.txt", note("On the file.")),
        coduck(tmp_path, "review", "set", "-r", name, "base", "main"),
        coduck(tmp_path, "review", "pull", "-r", name),
        coduck(tmp_path, "review", "ready", "-r", name),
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
        coduck(tmp_path, "review", "reply", "-r", name, "conversation", note("The checkout moved.")),
        coduck(tmp_path, "review", "resolve", "-r", name, agents),
        coduck(tmp_path, "review", "reopen", "-r", name, agents),
        coduck(tmp_path, "review", "text", "-r", name, note(DESCRIPTION + "\nIt moved meanwhile.\n")),
        coduck(tmp_path, "review", "note", "add", "-r", name, note("Waits for the checkout to settle.")),
        coduck(tmp_path, "review", "set", "-r", name, "product", "2-coducks-page"),
        coduck(tmp_path, "review", "add", "-r", name, "labels", "page"),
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
    assert (record["product"], record["labels"], "clone" in record, record["state"]) == ("2-coducks-page", ["page"], False, "open")


def test_done_on_a_missing_clone_records_the_span_of_the_trailers(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    start = g.merge_base(repo.root, "main", "feature")
    later = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth item")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A fifth item is in."))
    store = sf.state_path(isolated)
    assert g.trailers(store, g.review_ref(name))[:2] == [f"Head: {later}", f"Merge-Base: {start}"]
    move_away(repo, tmp_path)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Where did the checkout go?")
    unspanned = g.trailers(store, g.review_ref(name))

    done = server.done(name)
    record = g.read_review(store, name).review

    assert unspanned[:2] == [f"Head: {later}", f"Merge-Base: {start}"]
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
    unregistered = coduck(repo.worktree, "review", "show")

    registered = coduck(repo.worktree, "product", "register")
    record = g.read_review(store, name).review
    waited = coduck(repo.worktree, "review", "wait", "-s", before, "-t", "1")
    clone = str((moved / ".git").resolve())

    # Without -r a command takes the open review of its product and branch, whichever clone it runs in, and a clone of
    # the product that has the branch shows its code and comes into the registry.
    assert (unregistered.status, unregistered.err) == (0, "")
    assert f"clone {clone}" in unregistered.out.split("\n")
    assert (registered.status, registered.out, registered.err) == (0, f"clone {clone} is a clone of product {sf.REVIEWED_PRODUCT} on this machine\n", "")
    assert ("clone" in record, registry(isolated)["clones"][sf.REVIEWED_PRODUCT]) == (False, [clone])
    assert tip(isolated, name) == before
    assert waited.status == 1, waited.out
    assert server.entry(name)["activity"] == active
    assert (server.review(name)["head"], server.review(name)["clone"]) == (head, {"path": clone})
    assert server.thread(name, tid)["position"] == {"startLine": TROUBLESHOOTING[0], "endLine": TROUBLESHOOTING[1]}
    assert f"clone {clone}" in coduck.ok(repo.worktree, "review", "show").out.split("\n")


def test_register_takes_a_clone_of_something_else(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    on_lines = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    on_file = server.new_thread(name, path="notes.txt", side="new", lines=None, commit=head, body="Is the list still needed?")
    coduck.ok(repo.worktree, "review", "reply", on_lines, note("Status 1, as the code says."))
    finished_worktree = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    finished = open_review(coduck, finished_worktree, note, "# Add second\n")
    server.done(finished).expect_ok()
    store = sf.state_path(isolated)
    threads = {n: g.read_review(store, n).threads for n in (name, finished)}
    move_away(repo, tmp_path)
    other = g.make_repo(tmp_path / "elsewhere", "other")
    g.rename_branch(other.root, "feature", "topic")
    # Made in the same second, its head would be the review's: another time and a prune leave it no commit of the review.
    g.restamp(other.worktree, sf.T0)
    g.prune_unreachable(other.root)
    clone = clone_of(other)
    before = {n: tip(isolated, n) for n in (name, finished)}

    registered = coduck(other.worktree, "product", "register")
    view = server.review(name)

    assert (registered.status, registered.out, registered.err) == (0, f"clone {clone} is a clone of product {sf.REVIEWED_PRODUCT} on this machine\n", "")
    assert {n: tip(isolated, n) for n in (name, finished)} == before
    assert clone in registry(isolated)["clones"][sf.REVIEWED_PRODUCT]
    assert {n: g.read_review(store, n).threads for n in (name, finished)} == threads
    assert (view["head"], view["mergeBase"], view["commits"], view["files"], view["clone"]) == (None, None, [], [], None)
    assert (view["status"], server.entry(name)["status"]) == ("needs-input", "needs-input")
    assert sorted((t["id"], t["outdated"], t["position"], t["place"]) for t in view["threads"] if t["id"] != "conversation") == sorted([(on_lines, True, None, None), (on_file, True, None, None)])
    assert [e["body"] for e in server.thread(name, on_lines)["events"] if e["type"] == "message"] == ["Say which status.", "Status 1, as the code says."]


def test_runs_on_a_missing_clone_are_refused(repo, coduck, server, note, isolated, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    move_away(repo, tmp_path)

    started = server.post(f"/api/reviews/{name}/runs", {"kind": "sql", "file": None, "parts": ["select 1;"], "on": {"source": "installed", "version": "1.5.6"}}, headers=rf.keyed())

    assert (started.status, started.json["error"]) == (409, missing(name))


def test_an_open_puts_its_clone_in_the_registry(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {"products/2-the-page.md": sf.product("The page")})
    twin = g.make_repo(tmp_path / "twins", "twin")
    split = g.branch_worktree(twin, "split", {"split.txt": "split\n"}, "Keep the split")
    unopened = (isolated.state / "coduck" / "clones.json").exists()

    first = open_review(coduck, repo.worktree, note)
    open_review(coduck, g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second"), note, "# Add second\n")
    open_review(coduck, split, note, "# Keep the split in the twin\n")
    for_the_page = coduck.opened(coduck.ok(twin.worktree, "review", "new", "-p", "the-page", note("# The page of the twin\n")))

    # A worktree is no clone of its own, and a clone stands in the list of each product it was opened for.
    assert unopened is False
    assert registry(isolated) == {"format": 1, "clones": {sf.REVIEWED_PRODUCT: [clone_of(repo), clone_of(twin)], "2-the-page": [clone_of(twin)]}}
    assert ["clone" in g.read_review(store, name).review for name in (first, for_the_page)] == [False, False]


def test_a_review_reads_its_code_in_the_first_registered_clone_that_has_its_branch(repo, coduck, server, isolated, note, tmp_path):
    open_review(coduck, repo.worktree, note)
    second, third = g.make_repo(tmp_path / "second", "second"), g.make_repo(tmp_path / "third", "third")
    topics = {clone.name: g.branch_worktree(clone, "topic", {"topic.txt": f"the topic of {clone.name}\n"}, f"Start the topic of {clone.name}") for clone in (second, third)}
    heads = {clone: g.head(worktree) for clone, worktree in topics.items()}
    name = open_review(coduck, topics["second"], note, "# Start the topic\n")
    before = tip(isolated, name)

    registered = coduck(topics["third"], "product", "register")
    of_the_second = server.review(name)
    g.detach(topics["second"])
    g.delete_branch(second.root, "topic")
    of_the_third = server.review(name)

    # The first clone lacks the branch, so the second, which opened the review, holds its code until its branch goes.
    assert registry(isolated)["clones"][sf.REVIEWED_PRODUCT] == [clone_of(repo), clone_of(second), clone_of(third)]
    assert (sf.outcome(registered), tip(isolated, name)) == ((0, f"clone {clone_of(third)} is a clone of product {sf.REVIEWED_PRODUCT} on this machine\n", ""), before)
    assert (of_the_second["head"], of_the_second["clone"]) == (heads["second"], {"path": clone_of(second)})
    assert (of_the_third["head"], of_the_third["clone"]) == (heads["third"], {"path": clone_of(third)})
    assert [f["path"] for f in of_the_third["files"]] == ["topic.txt"]


def test_a_review_with_no_registered_clone_reads_as_one_whose_branch_is_gone(repo, coduck, server, isolated, note, tmp_path):
    name = open_review(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    (isolated.state / "coduck" / "clones.json").unlink()

    view = server.review(name)
    entry = server.entry(name)
    refused = coduck(tmp_path, "review", "comment", "-r", name, "doc.md:1", note("On a line."))
    answered = server.act(name, "direct", "thread", anchor={"path": "doc.md", "side": "new", "startLine": 1, "endLine": 1, "commit": head}, body="On a line.")
    replied = coduck(tmp_path, "review", "reply", "-r", name, "conversation", note("Still here."))

    assert (view["head"], view["mergeBase"], view["files"], view["clone"], entry["clone"]) == (None, None, [], None, None)
    assert [(t["outdated"], t["position"]) for t in view["threads"] if t["id"] == tid] == [(True, None)]
    assert sf.outcome(refused) == (1, "", f"coduck: {missing(name)}\n")
    assert (answered.status, answered.json["error"]) == (409, missing(name))
    assert sf.outcome(replied) == (0, f"reply: review {name}, thread conversation\n", "")


def test_a_review_whose_product_changed_reads_its_code_in_a_clone_that_holds_its_recorded_head(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {"products/2-the-page.md": sf.product("The page")})
    name = g.named_before(store, open_review(coduck, repo.worktree, note))
    head = g.head(repo.worktree)
    coduck.ok(tmp_path, "review", "set", "-r", name, "product", "the-page")

    changed = server.review(name)
    record = g.read_review(store, name).review
    g.rewrite_review(store, name, record | {"head": None, "mergeBase": None})
    unrecorded = server.review(name)

    # The registry names the clone for the product the review had, and only the recorded head leads there.
    assert registry(isolated)["clones"] == {sf.REVIEWED_PRODUCT: [clone_of(repo)]}
    assert (changed["product"]["name"], changed["head"], changed["clone"]) == ("2-the-page", head, {"path": clone_of(repo)})
    assert (record["head"], unrecorded["head"], unrecorded["clone"]) == (head, None, None)
