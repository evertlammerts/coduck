"""The command, the routes and the runs of reviews kept in the state repository where the oracle leaves them open: the
order of the list and its refused refs under -p and -j, the head lines of show for a migrated review and the events of
labels, a wait that reads the state repository alone, the refusal that points at a review a clone still keeps from
before, the refusal of a review of the state repository in an older format, the place of an anchor on the
description, a listing past a review whose files cannot be read, a state repository git cannot read, the shapes the
routes of product and labels take, the hint of the names route, the page's addresses of a review, a run that carries
its review's name, and the settings, the names and the run limits, read in the state repository alone."""

import json
import shutil
from pathlib import Path
from urllib.parse import urlencode

import pytest

import gitfixtures as g
import reviewcases as rc
import runfixtures as rf
import statefixtures as sf
from coduck import common, issues, migrations, review
from conftest import AGENT, NAMES, PRODUCT, git_config

NAME = f"{PRODUCT}:{g.BRANCH}"
NAMED_HOW = "a review is named in full, by its branch, or by its branch and round, and one opened before 1.5.0 by its id or by its words, as coduck review list prints them"


def copied(store: Path, source: str, names: list[str]) -> None:
    """Makes the state repository keep the review named source under each of the names too, as a hand would."""
    tip = g.commit_of(store, g.review_ref(source))
    for name in names:
        g.git(store, "update-ref", g.review_ref(name), tip, "")


def move_away(repo: g.Repo, tmp_path: Path) -> None:
    moved = tmp_path / "moved" / repo.name
    moved.parent.mkdir(parents=True)
    shutil.move(repo.root, moved)


def test_list_rows_go_by_id_and_refused_refs_show_unless_p_names_a_product(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    copied(sf.state_path(isolated), name, ["10-later", "2-second", "Bad_Name"])

    listed = coduck(tmp_path, "review", "list")
    of_the_product = coduck(tmp_path, "review", "list", "-p", "coduck")
    as_json = json.loads(coduck.ok(tmp_path, "review", "list", "-j").out)["reviews"]
    of_the_product_as_json = json.loads(coduck.ok(tmp_path, "review", "list", "-j", "-p", PRODUCT).out)["reviews"]

    assert listed.status == 0, listed.err
    assert [line.split()[0] for line in listed.out.splitlines()] == [name, "2-second", "10-later", "Bad_Name:"]
    assert listed.out.splitlines()[-1].startswith("Bad_Name: review Bad_Name follows no rule of a name")
    assert [line.split()[0] for line in of_the_product.out.splitlines()] == [name, "2-second", "10-later"]
    assert [(entry["name"], "refused" in entry) for entry in as_json] == [(name, False), ("10-later", False), ("2-second", False), ("Bad_Name", True)]
    assert [entry["name"] for entry in of_the_product_as_json] == [name, "10-later", "2-second"]


def test_show_prints_where_a_migrated_review_came_from_and_the_events_of_labels(repo, coduck, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-l", "page", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    g.rewrite_review(store, name, g.read_review(store, name).review | {"formerly": "demo/4"})
    coduck.ok(repo.worktree, "review", "add", "labels", "bug", "slow")
    emptied = coduck(repo.worktree, "review", "remove", "labels", "page", "bug", "slow")
    events = [e for e in g.read_review(store, name).threads["conversation"] if e["type"] == "labels"]

    lines = coduck.ok(repo.worktree, "review", "show").out.split("\n")

    assert (emptied.status, emptied.out) == (0, f"labels of review {name}: none\n")
    assert lines[3:6] == [f"clone {repo.git_dir.resolve()}", "formerly demo/4", f"head {g.head(repo.worktree)}, merge base {g.merge_base(repo.root, 'main', g.BRANCH)}"]
    assert f"  {AGENT} added the labels bug, slow at {events[0]['at']}" in lines
    assert f"  {AGENT} took out the labels page, bug, slow at {events[1]['at']}" in lines


def test_a_wait_reads_the_state_repository_alone_and_a_moved_clone_ends_none(repo, coduck, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    version = coduck.version(repo.worktree)
    move_away(repo, tmp_path)

    waited = coduck(tmp_path, "review", "wait", "-r", g.BRANCH, "-s", version, "-t", "1")
    nothing = coduck(tmp_path, "review", "wait", "-r", "demo/1", "-t", "0")

    assert (waited.status, waited.out, waited.err) == (1, "", f"no news on review {name} since {version}\n")
    assert (nothing.status, nothing.err) == (1, f"coduck: there is no review demo/1: {NAMED_HOW}\n")


def test_register_takes_a_clone_of_something_else_and_the_branch_reads_as_gone(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    other = g.make_repo(tmp_path / "elsewhere", "other")
    g.rename_branch(other.root, g.BRANCH, "topic")
    # Made in the same second, its head would be the review's: another time and a prune leave it no commit of the review.
    g.restamp(other.worktree, sf.T0)
    g.prune_unreachable(other.root)
    clone = other.git_dir.resolve()
    move_away(repo, tmp_path)

    registered = coduck(other.worktree, "product", "register")
    shown = coduck.ok(tmp_path, "review", "show", "-r", name).out.split("\n")

    assert (registered.status, registered.out, registered.err) == (0, f"clone {clone} is a clone of product {PRODUCT} on this machine\n", "")
    assert str(clone) in json.loads((isolated.state / "coduck" / "clones.json").read_text())["clones"][PRODUCT]
    assert shown[3:5] == ["no clone on this machine", "head gone, merge base none"]


def kept_review(repo: g.Repo, number: int, branch: str) -> None:
    record = {"format": 7, "reviewers": [], "repo": repo.name, "branch": branch, "base": "refs/heads/main", "title": f"Kept {number}", "author": "old-session", "opened": "2026-11-20T10:00:00+00:00", "state": "open"}
    g.review_7(repo.root, number, record, f"# Kept {number}\n")


def test_the_refusal_without_r_names_the_first_ref_a_clone_keeps_of_the_branch_from_before(repo, coduck, note):
    before = (migrations.CLONE_REFS, migrations.FORMER_REF_PREFIX)
    kept_review(repo, 3, "other")
    plain = coduck(repo.worktree, "review", "show")
    for number in (10, 5, 2):
        kept_review(repo, number, g.BRANCH)
    tip = g.commit_of(repo.root, "refs/coduck/2")
    g.git(repo.root, "update-ref", f"{g.FORMER_REFS}2", tip, "")
    g.git(repo.root, "update-ref", "-d", "refs/coduck/2", tip)

    kept = coduck(repo.worktree, "review", "reply", "conversation", note("Anyone here?"))
    with pytest.raises(common.Refused) as in_the_model:
        review.here(repo.worktree, before)
    for number in (10, 5):
        g.git(repo.root, "update-ref", "-d", f"refs/coduck/{number}")
    of_the_former_prefix = coduck(repo.worktree, "review", "show")
    g.detach(repo.worktree)
    detached = coduck(repo.worktree, "review", "show")

    assert (plain.status, plain.err) == (1, f"coduck: branch {g.BRANCH} has no open review of product {PRODUCT}\n")
    assert (kept.status, kept.err) == (1, f"coduck: {rc.kept_in_the_clone(g.BRANCH, 'refs/coduck/5')}\n")
    assert str(in_the_model.value) == rc.kept_in_the_clone(g.BRANCH, "refs/coduck/5")
    assert (of_the_former_prefix.status, of_the_former_prefix.err) == (1, f"coduck: {rc.kept_in_the_clone(g.BRANCH, f'{g.FORMER_REFS}2')}\n")
    assert (detached.status, detached.err) == (1, "coduck: HEAD is detached; name a review with -r REVIEW\n")


def test_a_description_anchor_is_placed_only_on_lines_of_a_text_the_description_had(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    state = server.get(f"/api/reviews/{name}/version").expect_ok().json
    blob = server.review(name)["descriptionBlob"]
    asked = {"side": "new", "startLine": "1", "endLine": "1", "head": state["head"], "mergeBase": state["mergeBase"], "version": state["version"]}

    on_its_text = server.get(f"/api/reviews/{name}/place?{urlencode(asked | {'blob': blob})}")
    past_the_end = server.get(f"/api/reviews/{name}/place?{urlencode(asked | {'startLine': '99', 'endLine': '99', 'blob': blob})}")
    on_a_file = server.get(f"/api/reviews/{name}/place?{urlencode(asked | {'blob': g.git(repo.root, 'rev-parse', f'{head}:doc.md').strip()})}")
    on_nothing = server.get(f"/api/reviews/{name}/place?{urlencode(asked | {'blob': '0' * 40})}")
    by_a_commit = server.get(f"/api/reviews/{name}/place?{urlencode(asked | {'commit': head})}")

    assert (on_its_text.status, on_its_text.json["position"]) == (200, {"startLine": 1, "endLine": 1})
    assert [answer.status for answer in (past_the_end, on_a_file, on_nothing)] == [400] * 3, [answer.body for answer in (past_the_end, on_a_file, on_nothing)]
    assert (by_a_commit.status, "load the page again" in by_a_commit.json["error"]) == (400, True)


def test_a_review_with_a_thread_edit_or_note_that_is_no_json_is_one_refused_entry_of_the_listing(repo, coduck, server, isolated, note, tmp_path):
    names = [coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))]
    for branch in ("thread", "edit", "note"):
        worktree = g.branch_worktree(repo, branch, {f"{branch}.txt": f"{branch}\n"}, f"Add {branch}")
        names.append(coduck.opened(coduck(worktree, "review", "new", note(f"# Add {branch}\n"))))
    store = sf.state_path(isolated)
    broken = {names[1]: "threads/1a2b3c4d.jsonl", names[2]: "edits/1a2b3c4d.json", names[3]: "notes/1a2b3c4d.json"}
    for name, path in broken.items():
        g.rewrite_files(store, name, {path: '{"type": "message"}\nnot json\n' if path.startswith("threads/") else "not json"})

    listing = server.reviews()["reviews"]
    listed = coduck(tmp_path, "review", "list")
    removed = server.delete(f"/api/reviews/{names[3]}/notes/1a2b3c4d")
    for name, path in broken.items():
        g.rewrite_files(store, name, {path: None})

    # The listing goes in the order git lists the refs, which for names by branch is the order of their branches.
    assert [(entry["name"], entry.get("refused")) for entry in listing] == sorted([
        (names[0], None),
        (names[1], f"review {names[1]} holds a thread 1a2b3c4d whose line 2 is no JSON object"),
        (names[2], f"review {names[2]} holds a record of edit 1a2b3c4d that is no JSON object"),
        (names[3], f"review {names[3]} holds a note 1a2b3c4d that is no JSON object"),
    ], key=lambda row: g.review_ref(row[0]))
    assert (listed.status, listed.out.splitlines()[0].split()[0], len(listed.out.splitlines())) == (0, names[0], 4)
    assert removed.status == 200, removed.body
    assert [entry.get("refused") for entry in server.reviews()["reviews"]] == [None] * 4


def test_a_state_repository_git_cannot_read_is_refused_in_gits_own_words(repo, coduck, isolated, note, tmp_path):
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    unreadable = git_config(NAMES | {"core.bare": "not-a-boolean"})

    listed = coduck(tmp_path, "review", "list", env=unreadable)

    assert listed.status == 1
    assert listed.err.startswith(f"coduck: git cannot read the state repository {sf.state_path(isolated)}: "), listed.err
    assert "core.bare" in listed.err


def test_a_review_of_the_store_below_format_8_is_refused_without_advice_wherever_it_shows(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    record = g.read_review(store, name).review
    g.rewrite_review(store, name, {key: value for key, value in record.items() if key not in g.OF_THE_STORE + g.OF_FORMAT_9} | {"format": 7, "repo": repo.name, "base": g.full_ref(record["base"])})
    refused = rc.stored_older(name, 7)

    shown = coduck(tmp_path, "review", "show", "-r", g.BRANCH)
    listed = coduck(tmp_path, "review", "list")
    problems = coduck(tmp_path, "state", "problems")
    answered = server.get(f"/api/reviews/{name}")

    assert issues.format_problem({"format": 3}) == "is in format 3, which this version of CoDuck does not read"
    assert (shown.status, shown.err) == (1, f"coduck: {refused}\n")
    assert (listed.status, listed.out) == (0, f"{name}: {refused}\n")
    assert (problems.status, problems.out) == (1, f"{g.review_ref(name)}: {refused}\n")
    assert (answered.status, answered.json["error"]) == (409, refused)
    assert server.reviews()["reviews"] == [{"name": name, "refused": refused}]


def test_the_routes_of_product_and_labels_refuse_another_shape(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    before = g.commit_of(store, g.review_ref(name))
    product = "a change of the product of a review takes its value, the name of a product in full"
    labels = "a change of the labels of a review takes add, remove or both, each a list of labels"

    answers = [
        server.put(f"/api/reviews/{name}/product", {"value": 1}),
        server.put(f"/api/reviews/{name}/product", {"value": PRODUCT, "over": PRODUCT}),
        server.post(f"/api/reviews/{name}/labels", {}),
        server.post(f"/api/reviews/{name}/labels", {"add": "page"}),
        server.post(f"/api/reviews/{name}/labels", {"add": ["page"], "set": ["bug"]}),
        server.post(f"/api/reviews/{name}/labels", {"add": [], "remove": []}),
        server.put("/api/reviews/1/product", {"value": PRODUCT}),
    ]

    assert [(a.status, a.json["error"]) for a in answers] == [
        (400, product),
        (400, product),
        (400, labels),
        (400, labels),
        (400, labels),
        (400, "name a label to add or to take out"),
        (404, "there is no review 1"),
    ]
    assert g.commit_of(store, g.review_ref(name)) == before


def test_the_names_route_hints_the_review_an_id_names(repo, coduck, server, isolated, note):
    # Named before 1.5.0, since only a name of before has an id, rule 346.
    name = g.named_before(sf.state_path(isolated), coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))))

    found = server.get("/api/names/reviews/1-the-guide")

    assert (found.status, found.json) == (404, {"error": f"there is no review 1-the-guide: {NAMED_HOW}", "hint": name})


def test_the_help_of_b_and_move_names_the_reviews_beside_the_issues_and_the_children(coduck, tmp_path):
    helped = {(kind, verb): " ".join(coduck.ok(tmp_path, kind, verb, "-h").out.split()) for kind in ("project", "issue") for verb in ("add", "move")}

    assert "-b ITEM place the items before ITEM (default: at the end), with issues or reviews only" in helped["project", "add"]
    assert "-b ITEM place the items before ITEM (default: at the end), with children or reviews only" in helped["issue", "add"]
    assert "coduck project move [-h] [-b ITEM] PROJECT FIELD ITEM" in helped["project", "move"]
    assert "FIELD issues or reviews" in helped["project", "move"]
    assert "coduck issue move [-h] [-b ITEM] ISSUE FIELD ITEM" in helped["issue", "move"]
    assert "or a review before another of its reviews" in helped["issue", "move"]


def test_the_page_answers_the_addresses_of_a_review_and_no_other(server):
    pages = ["/reviews", "/reviews/1-split", "/reviews/12", "/reviews/split", "/reviews/1-split/thread/1a2b3c4d", "/reviews/1-split/thread/1a2b3c4d/2", "/reviews/1-split/blob/src/split.py"]
    others = ["/reviews/", "/reviews/1-split/thread/1a2b3c4d/two", "/reviews/1-split/thread/1a2b3c4d/1/2", "/reviews/1-split/blob", "/reviews/1-split/files", "/r/demo/1"]

    served = [server.get(page) for page in pages]
    refused = [server.get(page) for page in others]

    assert [(a.status, a.headers["Content-Type"]) for a in served] == [(200, "text/html; charset=utf-8")] * len(pages)
    assert [(a.status, a.json) for a in refused] == [(404, {"error": f"nothing at GET {page}"}) for page in others]


def test_a_run_carries_its_reviews_name_and_its_limits_from_the_state_repository(repo, coduck, start_server, note, isolated, tmp_path):
    rf.standin_duckdb(isolated.home / ".duckdb" / "cli" / "1.5.6" / "duckdb")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    g.git(sf.state_path(isolated), "config", "coduck.runseconds", "30")
    g.git(repo.root, "config", "coduck.runseconds", "7")
    server = start_server(rf.run_environment(tmp_path))
    at = f"/api/reviews/{name}"

    started = server.post(f"{at}/runs", {"kind": "sql", "file": None, "parts": ["select 1;"], "on": {"source": "installed", "version": "1.5.6"}}, headers=rf.keyed())
    run = started.json["run"]
    going = server.get(f"{at}/runs", headers=rf.keyed()).json
    ended = rf.finished(server, run)
    move_away(repo, tmp_path)
    after = server.get(f"{at}/runs", headers=rf.keyed())
    offered = server.get(f"{at}/runtimes")

    assert started.status == 200, started.body
    assert [found["id"] for found in going["runs"]] in ([run], [])
    assert going["limits"]["seconds"] == 30
    assert (ended["review"], ended["limits"]["seconds"]) == (name, 30)
    assert (after.status, after.json["runs"], after.json["limits"]["seconds"]) == (200, [], 30)
    assert (offered.status, offered.json["worktree"]) == (200, None)


@pytest.mark.no_product
def test_every_setting_is_read_in_the_state_repository_and_none_in_a_clone(repo, coduck, start_server, note, isolated, tmp_path):
    named = tmp_path / "global.gitconfig"
    named.write_text("[user]\n\tname = Global Name\n[coduck]\n\tcliuser = global-agent\n")
    nameless = tmp_path / "nameless.gitconfig"
    nameless.write_text("")
    # Without the settings of the test's environment, which stand above every file, git's own layers decide.
    env = {"GIT_CONFIG_COUNT": "0", "GIT_CONFIG_GLOBAL": str(named)}
    g.git(repo.root, "config", "coduck.cliuser", "clone-agent")
    g.git(repo.root, "config", "coduck.webuser", "Clone Eva")
    store = sf.state_path(isolated)

    as_global = coduck(repo.worktree, "-n", "global name", "review", "show", env=env)
    as_clone = coduck(repo.worktree, "-n", "clone eva", "review", "show", env=env)
    nothing_made = store.exists()
    coduck.ok(tmp_path, "product", "new", "-o", g.ORIGIN, "-t", "CoDuck", env=env)
    g.git(store, "config", "coduck.cliuser", "store-agent")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION), env=env))
    unnamed = coduck(repo.worktree, "review", "reply", "-w", "conversation", note("For the reviewer."), env={**env, "GIT_CONFIG_GLOBAL": str(nameless)})
    server = start_server(env)
    server.act_ok(name, "direct", "reply", thread="conversation", body="As the global name.")
    g.git(store, "config", "coduck.webuser", "Store Eva")
    server.act_ok(name, "direct", "reply", thread="conversation", body="As the store's name.")
    coduck.ok(repo.worktree, "review", "reply", "-w", "conversation", note("Posted for the reviewer."), env=env)
    record = g.read_review(store, name)

    assert (as_global.status, as_global.err) == (1, "coduck: the name that -n gives, global name, is the name of coduck.webuser, Global Name, ignoring case: the server writes as coduck.webuser, so a command writes under another name\n")
    assert (as_clone.status, as_clone.err) == (1, f"coduck: this clone fits no product, so its branch {g.BRANCH} names no review here; name the review with -r REVIEW, or the clone's product once with coduck product register PRODUCT\n")
    assert not nothing_made
    assert g.commit_info(store, g.history(store, g.review_ref(name))[-1]).author_name == "store-agent"
    assert (unnamed.status, unnamed.err) == (1, "coduck: -w posts the message as the reviewer, under the name that coduck.webuser or else user.name gives, and git sets neither for the state repository\n")
    assert [(e["author"], e.get("through"), e["body"]) for e in record.threads["conversation"]] == [
        ("Global Name", None, "As the global name."),
        ("Store Eva", None, "As the store's name."),
        ("Store Eva", "store-agent", "Posted for the reviewer."),
    ]
    assert server.review(name)["reviewer"] == "Store Eva"


def test_show_u_marks_an_answered_thread_on_a_file_as_a_whole_and_only_the_answered_in_json(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    whole = coduck.ok(repo.worktree, "review", "comment", "notes.txt", note("Is this file still needed?")).out.strip().rsplit(" ", 1)[-1]
    waiting = coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Refuse an empty list?")).out.strip().rsplit(" ", 1)[-1]
    server.act_ok(name, "direct", "reply", thread=whole, body="It goes in the next round.")
    server.act_ok(name, "direct", "resolve", thread=whole)
    server.act_ok(name, "direct", "reply", thread=waiting, body="Yes, with a message.")

    shown = coduck.ok(repo.worktree, "review", "show", "-u").out.split("\n")
    as_json = {t["id"]: t.get("answered") for t in json.loads(coduck.ok(repo.worktree, "review", "show", "-u", "-j").out)["threads"]}

    assert f"thread {whole} on notes.txt as a whole, resolved, shown for the answer after your last write" in shown
    assert f"thread {waiting} on calc.py, line 13, open, now line 13" in shown
    assert as_json == {whole: True, waiting: None}
