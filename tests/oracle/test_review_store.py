"""Rules 114, 342 and 344: a review lives in the state repository, as the ref of its name, changed only by a commit on
that ref by compare and swap; nothing of it is in a clone; an open takes its name under a lock, so that two opens of one
branch at once make one review, and a branch with an open review takes no other, whichever clone opens it.
Rules 31 and 32 as they were: every commit names the head and the merge base it covered, read back only in the form
CoDuck writes them, and the record keeps the clone's origin without its credentials."""

import json
import os
import sys
from pathlib import Path

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, PRODUCT, REVIEWER, rival_git, side_trailers

NAME = f"{PRODUCT}:{g.BRANCH}"
TROUBLESHOOTING = (21, 22)
SUGGESTION = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"


def opened_line(name: str, branch: str = g.BRANCH, product: str = PRODUCT) -> str:
    return f"opened review {name} of {branch} for product {product}\n"


def test_open_writes_only_a_ref_of_the_store(repo, coduck, isolated, note):
    store = sf.state_path(isolated)
    main = sf.main(store)
    refs_before, objects_before, status_before = g.refs(repo.root), g.objects(repo.root), g.status(repo.worktree)
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)

    made = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))

    assert sf.outcome(made) == (0, opened_line(NAME), "")
    assert coduck.opened(made) == NAME
    assert g.refs(store) == {sf.MAIN: main, g.review_ref(NAME): g.commit_of(store, g.review_ref(NAME))}
    assert (g.refs(repo.root), g.objects(repo.root), g.status(repo.worktree)) == (refs_before, objects_before, status_before)
    assert not isolated.repos_file.exists()
    stored = g.read_review(store, NAME)
    assert {key: value for key, value in stored.review.items() if key != "opened"} == {
        "format": 9,
        "reviewers": [],
        "product": PRODUCT,
        "origin": g.ORIGIN,
        "found": {"url": g.ORIGIN},
        "branch": g.BRANCH,
        "base": "main",
        "head": head,
        "mergeBase": start,
        "title": g.TITLE,
        "author": AGENT,
        "state": "open",
    }
    assert stored.description == g.DESCRIPTION
    assert set(stored.files) == {"review.json", "PR.md"}
    opening = g.commit_info(store, g.review_ref(NAME))
    assert (opening.parents, opening.author_name, opening.author_email, opening.committer_name) == ([], AGENT, "", AGENT)
    assert st.without_action(opening.message) == f"open review {NAME} by {AGENT}\n\nHead: {head}\nMerge-Base: {start}\n" + "".join(f"{line}\n" for line in side_trailers("agent"))


def test_the_clone_holds_nothing_of_the_review(repo, coduck, server, isolated, note):
    refs_before, objects_before = g.refs(repo.root), g.objects(repo.root)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)

    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=SUGGESTION)
    coduck.ok(repo.worktree, "review", "reply", tid, note("Shorter it is."))
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft for later.")
    server.post(f"/api/reviews/{name}/notes", {"text": "Waits for another review."}).expect_ok()
    coduck.ok(repo.worktree, "review", "note", "add", note("The pull request is example/coduck#7."))
    server.post(f"/api/reviews/{name}/specs", {"name": "plain", "python": "3.12", "requirements": ["duckdb"]}).expect_ok()
    server.post_all(name, "approve", "Fine.").expect_ok()
    server.done(name).expect_ok()
    store = sf.state_path(isolated)

    assert (g.refs(repo.root), g.objects(repo.root)) == (refs_before, objects_before)
    assert g.refs(repo.root, "refs/coduck/") == {}
    assert list(g.stored(store)) == [name]
    assert server.review(name)["review"]["state"] == "done"


# A git that holds every coduck process at each read of review refs until another process has made the same number of
# reads, or until a few seconds passed: without the lock two opens read the same refs and both take id 1, while under
# the lock the second cannot read before the first has made its ref.
LOCKSTEP_GIT = """#!{python}
import os
import subprocess
import sys
import time

args = sys.argv[1:]
code = subprocess.call([{git!r}, *args])
if ("for-each-ref" in args or "show-ref" in args) and any(arg.startswith("refs/coduck/") for arg in args):
    me = str(os.getppid())
    count = sum(1 for name in os.listdir({folder!r}) if name.startswith(me + "-"))
    open(os.path.join({folder!r}, me + "-" + str(count)), "x").close()
    deadline = time.monotonic() + {wait}
    while time.monotonic() < deadline and not any(name.endswith("-" + str(count)) and not name.startswith(me + "-") for name in os.listdir({folder!r})):
        time.sleep(0.05)
sys.exit(code)
"""


def lockstep_git(tmp_path: Path, wait: float = 3) -> dict[str, str]:
    real = next(Path(folder) / "git" for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file())
    reads, folder = tmp_path / "lockstep-reads", tmp_path / "lockstep-bin"
    reads.mkdir()
    folder.mkdir()
    wrapper = folder / "git"
    wrapper.write_text(LOCKSTEP_GIT.format(python=sys.executable, git=str(real), folder=str(reads), wait=wait))
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}


def test_two_opens_of_one_branch_at_once_make_one_review_and_refuse_the_other(repo, coduck, isolated, note, tmp_path):
    env = lockstep_git(tmp_path)
    first_text, second_text = note(g.DESCRIPTION), note("# Edit the guide once more\n")

    racing = [coduck.spawn(repo.worktree, "review", "new", text, env=env) for text in (first_text, second_text)]
    results = [coduck.finish(proc, timeout=60) for proc in racing]

    assert sorted(sf.outcome(r) for r in results) == [(0, opened_line(NAME), ""), (1, "", f"coduck: branch {g.BRANCH} has an open review already: review {NAME}\n")]
    assert list(g.stored(sf.state_path(isolated))) == [NAME]


def test_a_second_open_review_of_a_branch_in_one_clone_is_refused(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    refs_before = g.refs(store)

    again = coduck(repo.worktree, "review", "new", note("# Edit the guide once more\n"))

    assert sf.outcome(again) == (1, "", f"coduck: branch {g.BRANCH} has an open review already: review {name}\n")
    assert g.refs(store) == refs_before

    server.done(name).expect_ok()
    after_done = coduck(repo.worktree, "review", "new", note("# Edit the guide once more\n"))

    assert sf.outcome(after_done) == (0, opened_line(f"{NAME}:2"), "")


def test_two_clones_of_a_product_have_one_open_review_of_a_branch(repo, coduck, isolated, note, tmp_path):
    twin = g.make_repo(tmp_path / "twins", "twin")
    store = sf.state_path(isolated)

    first = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))
    other = coduck(twin.worktree, "review", "new", note(g.DESCRIPTION))
    shown = {path: coduck(path, "review", "show", "-j") for path in (repo.worktree, twin.worktree)}

    assert [sf.outcome(r) for r in (first, other)] == [(0, opened_line(NAME), ""), (1, "", f"coduck: branch {g.BRANCH} has an open review already: review {NAME}\n")]
    assert list(g.stored(store)) == [NAME]
    assert [json.loads(shown[path].out)["name"] for path in (repo.worktree, twin.worktree)] == [NAME, NAME]


def test_every_write_is_one_commit_by_compare_and_swap(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")
    before = g.commit_of(store, g.review_ref(name))
    rival_text = note("The rival's answer.")
    env, ran = rival_git(tmp_path, repo.worktree, "review", "reply", "conversation", rival_text)

    replied = coduck(repo.worktree, "review", "reply", "conversation", note("My answer."), env=env)

    assert ran.exists()
    assert sf.outcome(replied) == (0, f"reply: review {name}, thread conversation\n", "")
    chain = g.history(store, g.review_ref(name))
    assert chain[2] == before
    assert [g.commit_info(store, sha).message.split("\n")[0] for sha in chain[:3]] == [f"reply by {AGENT}", "reply by rival-agent", f"reply by {REVIEWER}"]
    assert [len(g.commit_info(store, sha).parents) for sha in chain] == [1] * (len(chain) - 1) + [0]
    assert [e["body"] for e in g.read_review(store, name).threads["conversation"] if e["type"] == "message"] == ["A first look.", "The rival's answer.", "My answer."]


def test_the_opening_commit_keys_the_drafts(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    # The key is the opening's version, the action id of the open, rule 352.
    opening = g.version_of(store, g.history(store, g.review_ref(name))[-1])
    draft = server.act_ok(name, "scratch", "reply", thread="conversation", body="Kept for Post all.").json

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("An answer while the draft waits."))
    server.post(f"/api/reviews/{name}/notes", {"text": "A note while the draft waits."}).expect_ok()

    saved = json.loads((isolated.drafts_dir / f"{opening}.json").read_text())
    assert [d["id"] for d in saved] == [draft["id"]]
    assert [(d["id"], d["body"]) for d in server.drafts(name)] == [(draft["id"], "Kept for Post all.")]
    assert server.get(f"/api/reviews/{name}/version").expect_ok().json["opening"] == opening
    assert server.review(name)["opening"] == opening
    assert server.entry(name)["opening"] == opening
    assert (g.version_of(store, g.history(store, g.review_ref(name))[-1]), opening != g.history(store, g.review_ref(name))[-1]) == (opening, True)


def every_write(repo, coduck, server, note, store, written) -> tuple[str, str]:
    """Writes to two reviews with every kind of action, through the command and through the server, and after each
    write calls written with the review's name, the action's first line without its author, the author, and the
    branch head and merge base the review records at that write; for the commit an author's write makes first, of its
    head or its remote, also how many commits before the newest it stands. Answers the two names."""
    root, worktree = repo.root, repo.worktree
    start, first = g.commit_of(root, "main"), g.head(worktree)
    sf.hand_commit(store, {"products/2-the-page.md": sf.product("The page", labels=["page"])})

    # Named before 1.5.0, so that the review changes its product as every review of before does, rule 345.
    name = g.named_before(store, coduck.opened(coduck(worktree, "review", "new", note(g.DESCRIPTION))))
    written(name, f"open review {name}", AGENT, first, start)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=first, body=SUGGESTION)
    written(name, "thread", REVIEWER, first, start)
    g.git(root, "config", "branch.feature.remote", "origin")
    g.git(root, "config", "branch.feature.merge", "refs/heads/feature")
    coduck.ok(worktree, "review", "reply", tid, note("Shorter it is."))
    written(name, "remote", AGENT, first, start, 1)
    written(name, "reply", AGENT, first, start)
    server.act_ok(name, "direct", "resolve", thread=tid)
    written(name, "resolve", REVIEWER, first, start)
    coduck.ok(worktree, "review", "reopen", tid)
    written(name, "reopen", AGENT, first, start)
    coduck.ok(worktree, "review", "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    written(name, "comment", AGENT, first, start)
    coduck.ok(worktree, "review", "comment", "notes.txt", note("Is this file still needed?"))
    written(name, "comment", AGENT, first, start)
    server.act_ok(name, "direct", "apply", thread=tid, message=0)
    written(name, "apply", REVIEWER, first, start)
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=first, text=g.NOTES_ON_BRANCH + "epsilon\n")
    written(name, "edit", REVIEWER, first, start)
    (withdrawn,) = [e["id"] for e in server.review(name)["edits"] if e["path"] == "notes.txt"]
    server.act_ok(name, "direct", "withdraw", edit=withdrawn)
    written(name, "withdraw", REVIEWER, first, start)
    coduck.ok(worktree, "review", "pull")
    written(name, "pull", AGENT, first, start)
    # A turn of the server records a branch that moved ahead, rule 354, so it is stopped until the author's write did.
    server.stop()
    second = g.commit_staged(worktree, f"[{REVIEWER}] Shorter troubleshooting paragraph")
    coduck.ok(worktree, "review", "text", note(g.DESCRIPTION + "\nThe guide is shorter now.\n"))
    server.start()
    written(name, "head", AGENT, second, start, 1)
    written(name, "describe", AGENT, second, start)
    server.act_ok(name, "direct", "describe", text=g.DESCRIPTION)
    written(name, "describe", REVIEWER, second, start)
    server.act_ok(name, "scratch", "reply", thread="conversation", body="Good to go.")
    server.post_all(name, "approve").expect_ok()
    written(name, "post", REVIEWER, second, start)
    g.create_branch(root, "partial", first)
    coduck.ok(worktree, "review", "set", "base", "partial")
    written(name, "base", AGENT, second, first)
    server.post(f"/api/reviews/{name}/base", {"base": "main"}).expect_ok()
    written(name, "base", REVIEWER, second, start)
    coduck.ok(worktree, "review", "set", "product", "the-page")
    written(name, "product", AGENT, second, start)
    server.product(name, PRODUCT).expect_ok()
    written(name, "product", REVIEWER, second, start)
    coduck.ok(worktree, "review", "add", "labels", "page", "backport")
    written(name, "labels", AGENT, second, start)
    server.labels(name, remove=["backport"]).expect_ok()
    written(name, "labels", REVIEWER, second, start)
    server.done(name).expect_ok()
    written(name, "done", REVIEWER, second, start)
    g.commit_files(worktree, {"notes.txt": "rewritten\n"}, "Go on after Done")
    server.act_ok(name, "direct", "reply", thread="conversation", body="Thanks.")
    written(name, "reply", REVIEWER, second, start)

    other = g.branch_worktree(repo, "other", {"extra.txt": "extra\n"}, "Add an unrelated file")
    other_name = coduck.opened(coduck(other, "review", "new", note("# Add an unrelated file\n")))
    written(other_name, f"open review {other_name}", AGENT, g.head(other), start)
    coduck.ok(other, "review", "done")
    written(other_name, "done", AGENT, g.head(other), start)
    return name, other_name


def test_every_review_commit_names_the_head_and_merge_base(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    checked: dict[str, list[str]] = {}

    def written(name: str, action: str, author: str, head: str, start: str, back: int = 0) -> None:
        tip = f"{g.review_ref(name)}~{back}"
        checked.setdefault(name, []).append(action.split(" ")[0])
        sides = side_trailers("reviewer" if author == REVIEWER else "agent")
        assert st.without_action(g.commit_info(store, tip).message) == f"{action} by {author}\n\nHead: {head}\nMerge-Base: {start}\n" + "".join(f"{line}\n" for line in sides), action
        assert st.without_action_trailer(g.trailers(store, tip)) == [f"Head: {head}", f"Merge-Base: {start}", *sides], action

    names = every_write(repo, coduck, server, note, store, written)

    assert [len(g.history(store, g.review_ref(n))) for n in names] == [len(checked[n]) for n in names]
    kinds = {"open", "thread", "reply", "resolve", "reopen", "comment", "apply", "edit", "withdraw", "pull", "describe", "post", "base", "product", "labels", "done", "head", "remote"}
    assert set(checked[names[0]] + checked[names[1]]) == kinds
    assert g.refs(repo.root, "refs/coduck/") == {}


def test_wait_reads_only_the_line_that_names_the_action(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    version = coduck.version(repo.worktree)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Say more.")

    woke = coduck(repo.worktree, "review", "wait", "-s", version, "-t", "10")

    assert woke.status == 0, woke.err
    assert woke.out.split("\n")[0] == f"reply by {REVIEWER}"
    assert "Head:" not in woke.out and "Merge-Base:" not in woke.out


def test_trailers_are_left_out_when_the_branch_is_gone(repo, coduck, server, isolated, note):
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    g.create_branch(repo.root, "to-delete", "main")
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    against_gone = coduck.opened(coduck(second, "review", "new", "-b", "to-delete", note("# Add an unrelated file\n")))
    third = g.branch_worktree(repo, "third", {"own.txt": "own\n"}, "Start the third branch")
    lone = g.orphan_branch(third, "lone", {"own.txt": "own\n"}, "Start apart")
    apart = coduck.opened(coduck(third, "review", "new", note("# A branch of its own\n")))
    feature, start = g.head(repo.worktree), g.commit_of(repo.root, "main")
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    g.delete_branch(repo.root, "to-delete")
    store = sf.state_path(isolated)
    names = (first, against_gone, apart)

    for name in names:
        server.act_ok(name, "direct", "reply", thread="conversation", body="Still there?")

    sides = side_trailers("reviewer")
    recorded = [[f"Head: {feature}", f"Merge-Base: {start}", *sides], [f"Head: {g.head(second)}", f"Merge-Base: {start}", *sides], [f"Head: {lone}", *sides]]
    assert [st.without_action_trailer(g.trailers(store, g.review_ref(n))) for n in names] == recorded
    assert [g.commit_info(store, g.review_ref(n)).message.split("\n")[0] for n in names] == [f"reply by {REVIEWER}"] * 3


def test_a_trailer_in_another_form_is_not_read(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    start, first = g.commit_of(repo.root, "main"), g.head(repo.worktree)
    seen = server.entry(name)
    g.land(repo, "feature")
    # A commit by other hands whose last paragraph names a branch where a commit id goes, and a side in another case.
    record = g.read_review(store, name).review
    g.rewrite_review(store, name, record, message=f"rewrite\n\nHead: main\nMerge-Base: {start}\nRole: Reviewer\n")

    news = server.get(f"/api/reviews/{name}/news?seenVersion={seen['version']}&seenHead={seen['head']}").json
    server.done(name).expect_ok()

    assert news == {"commits": 0, "actions": 1}
    ended = g.read_review(store, name).review
    assert (ended["doneBase"], ended["doneHead"]) == (start, first)


def test_open_records_the_origin_without_its_credentials(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    configured = [
        ["https://alice:example-token@example.invalid/team/demo.git"],
        ["http://alice@example.invalid/team/demo.git"],
        ["https://example.invalid/team/demo.git?password=example-token#token=example-token"],
        ["ftp://alice:example-token@example.invalid/team/demo.git"],
        ["ssh://git@example.invalid/team/demo.git"],
        ["git@example.invalid:team/demo.git"],
        ["https://first.example.invalid/team/demo.git", "https://second.example.invalid/team/demo.git"],
    ]
    recorded = []
    for urls in configured:
        g.git(repo.root, "config", "remote.origin.url", urls[0])
        for url in urls[1:]:
            g.add_setting(repo.root, "remote.origin.url", url)
        name = coduck.opened(coduck(repo.worktree, "review", "new", "-p", PRODUCT, note(g.DESCRIPTION)))
        recorded.append(g.read_review(store, name).review)
        server.done(name).expect_ok()
        g.forget_setting(repo.root, "remote.origin.url")

    assert [r["origin"] for r in recorded] == [
        "https://example.invalid/team/demo.git",
        "http://example.invalid/team/demo.git",
        "https://example.invalid/team/demo.git",
        "ftp://example.invalid/team/demo.git",
        "ssh://example.invalid/team/demo.git",
        "git@example.invalid:team/demo.git",
        "https://first.example.invalid/team/demo.git",
    ]
    assert ["found" in r for r in recorded] == [False] * len(configured)
    assert not any("example-token" in json.dumps(r) for r in recorded)

    # A rewrite of the URL that git applies when it fetches is not what the clone's configuration says.
    g.git(repo.root, "config", "remote.origin.url", "https://ada:example-token@example.test/coduck.git")
    g.git(repo.root, "config", "url.https://example.invalid/owner/.insteadOf", "https://example.test/")
    # The opens with -p put the clone in the registry; out of it again, the clone's remotes find the product.
    coduck.ok(repo.worktree, "product", "unregister")
    fitted = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    found = g.read_review(store, fitted).review
    server.done(fitted).expect_ok()
    g.forget_setting(repo.root, "remote.origin.url")
    without = g.read_review(store, coduck.opened(coduck(repo.worktree, "review", "new", "-p", PRODUCT, note(g.DESCRIPTION)))).review

    assert (found["origin"], found["found"], found["product"]) == ("https://example.test/coduck.git", {"url": "https://example.test/coduck.git"}, PRODUCT)
    assert ("origin" in without, "found" in without, without["product"]) == (False, False, PRODUCT)


def test_show_prints_the_head_of_a_review(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {"projects/1-split.md": sf.project("Split", product=PRODUCT)})
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-l", "page", "-l", "backport", "-i", "split", note(g.DESCRIPTION)))
    opened = g.read_review(store, name).review["opened"]

    shown = coduck(tmp_path, "review", "show", "-r", name)

    assert shown.status == 0, shown.err
    assert shown.out.split("\n")[:9] == [
        g.TITLE,
        f"{name}, product {PRODUCT} (CoDuck), opened by {AGENT} at {opened}",
        f"{g.BRANCH} into main, open, needs-input",
        f"clone {repo.git_dir.resolve()}",
        "labels: page, backport",
        "projects: 1-split",
        f"head {g.head(repo.worktree)}, merge base {g.merge_base(repo.root, 'main', g.BRANCH)}",
        "",
        "description",
    ]
    assert json.loads(coduck.ok(tmp_path, "review", "show", "-j", "-r", name).out)["review"] == g.read_review(store, name).review


def test_the_commands_name_the_review_in_their_output(repo, coduck, server, isolated, note, tmp_path):
    # Named before 1.5.0, so that the review changes its product as every review of before does, rule 345.
    name = g.named_before(sf.state_path(isolated), coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))))
    g.create_branch(repo.root, "partial", g.commit_of(repo.root, "main"))
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")

    outputs = {
        "reply": coduck(repo.worktree, "review", "reply", tid, note("Status 1.")),
        "resolve": coduck(repo.worktree, "review", "resolve", tid),
        "reopen": coduck(tmp_path, "review", "reopen", "-r", name, tid),
        "describe": coduck(repo.worktree, "review", "text", note(g.DESCRIPTION)),
        "base": coduck(repo.worktree, "review", "set", "base", "partial"),
        "pull": coduck(repo.worktree, "review", "pull"),
        "product": coduck(repo.worktree, "review", "set", "product", "coduck"),
        "label": coduck(repo.worktree, "review", "add", "labels", "page"),
    }
    server.post(f"/api/reviews/{name}/base", {"base": "main"}).expect_ok()
    server.post_all(name, "approve").expect_ok()
    g.pushed(repo.worktree)
    outputs["ready"] = coduck(repo.worktree, "review", "ready")
    added = coduck(repo.worktree, "review", "note", "add", note("Landed as example/coduck#9."))
    nid = added.out.split(" ")[2] if added.status == 0 else ""
    outputs["done"] = coduck(tmp_path, "review", "done", "-r", name)

    assert {what: sf.outcome(result) for what, result in outputs.items()} == {
        "reply": (0, f"reply: review {name}, thread {tid}\n", ""),
        "resolve": (0, f"resolve: review {name}\n", ""),
        "reopen": (0, f"reopen: review {name}\n", ""),
        "describe": (0, f"text: review {name}\n", ""),
        "base": (0, f"review {name} is against partial\n", ""),
        "pull": (0, f"review {name} has no pending edits\n", ""),
        "product": (0, f"product of review {name}: {PRODUCT}\n", ""),
        "label": (0, f"labels of review {name}: page\n", ""),
        "ready": (0, f"review {name} is ready\n", ""),
        "done": (0, f"review {name} is done\n", ""),
    }
    assert sf.outcome(added) == (0, f"added note {nid} to review {name}\n", "")
