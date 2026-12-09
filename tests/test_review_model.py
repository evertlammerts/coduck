"""The model of reviews kept in the state repository, rules 114 to 122, driven through review.py, issues.py and
migrations.to_8 directly: opening with a name under the lock and naming holders in one transaction, naming a review,
the listing past a ref it cannot read, a missing clone and register, product and labels, threads on a file as a
whole following their path, and the products a clone's remotes fit."""

from __future__ import annotations

import json
import re
import shutil
import threading
from pathlib import Path

import pytest

import gitfixtures as g
import migrationcases as mc
import reviewcases as rc
import statefixtures as sf
import storedfixtures as st
from coduck import common, issues, migrations, review
from coduck import git as coduck_git
from coduck import state as store
from conftest import AGENT, PRODUCT, REVIEWER

AUTHOR = common.Writer(AGENT, common.AGENT)
EVA = common.Writer(REVIEWER, common.REVIEWER)
NAME = f"{PRODUCT}:{g.BRANCH}"
MAIN = "main"
HOLDERS = {
    "projects/1-split.md": sf.project("Split", product=PRODUCT),
    "projects/2-pages.md": sf.project("Pages", product=PRODUCT, issues=["1-height"]),
    "issues/1-height.md": sf.issue("Height", product=PRODUCT, state="todo"),
}


def clone_of(repo: g.Repo) -> Path:
    return repo.git_dir.resolve()


def opened(clone: Path, branch: str = g.BRANCH, description: str = g.DESCRIPTION, **more) -> str:
    return review.open_review(clone, branch, MAIN, description, AUTHOR, PRODUCT, **more)


def tip(isolated, name: str) -> str:
    return g.commit_of(sf.state_path(isolated), g.review_ref(name))


def test_two_opens_of_one_branch_at_once_make_one_review_and_refuse_the_other(repo, isolated, monkeypatch):
    clone = clone_of(repo)
    # Each open's first read of the state repository waits for the other's: without the lock both read no review.
    meeting = threading.Barrier(2, timeout=1)
    reading = store.read

    def met() -> store.Snapshot:
        try:
            meeting.wait()
        except threading.BrokenBarrierError:
            pass
        return reading()

    monkeypatch.setattr(store, "read", met)
    outcomes: list[str] = []

    def open_one(description: str) -> None:
        try:
            outcomes.append(opened(clone, g.BRANCH, description))
        except common.Refused as refused:
            outcomes.append(str(refused))

    work = [threading.Thread(target=open_one, args=(text,)) for text in (g.DESCRIPTION, "# Edit the guide once more\n")]
    for thread in work:
        thread.start()
    for thread in work:
        thread.join(30)

    assert sorted(outcomes) == sorted([NAME, f"branch {g.BRANCH} has an open review already: review {NAME}"])
    assert list(g.stored(sf.state_path(isolated))) == [NAME]


def test_open_names_the_review_in_its_holders_in_one_transaction(repo, isolated, monkeypatch):
    sf.seed(isolated, sf.REVIEWED | HOLDERS)
    path = sf.state_path(isolated)
    main = sf.main(path)
    moving = coduck_git.transaction
    rival: list[str] = []

    def after_a_rival(git_dir: Path, lines: list[str]) -> None:
        if not rival:
            rival.append(sf.hand_commit(path, {"issues/2-rival.md": sf.issue("Rival", product=PRODUCT)}))
        moving(git_dir, lines)

    monkeypatch.setattr(coduck_git, "transaction", after_a_rival)
    name = opened(clone_of(repo), holders=[("project", "1-split"), ("issue", "1-height")])
    log = sf.log(path)

    assert name == NAME
    assert [c.message.split("\n")[0] for c in log[:2]] == [f"add {name} to reviews of project 1-split; add {name} to reviews of issue 1-height", "Change the files by hand"]
    assert (log[1].sha, log[1].parents) == (rival[0], [main])
    assert sf.changes(path, log[0].sha) == {"projects/1-split.md": "M", "issues/1-height.md": "M"}
    assert sf.file_at(path, "projects/1-split.md") == sf.project("Split", product=PRODUCT, reviews=[name])
    assert list(g.stored(path)) == [name]
    cat = issues.catalog(store.read(), stamps=False)
    assert issues.projects_of(cat, name) == {"projects": ["1-split"], "through": [{"project": "2-pages", "issues": ["1-height"]}]}
    assert issues.all_projects_of(cat, name) == ["1-split", "2-pages"]
    assert issues.review_part_of(cat, name) == {"projects": ["1-split"], "issues": ["1-height"]}


def test_a_holder_that_is_not_there_writes_nothing(repo, isolated):
    sf.seed(isolated, sf.REVIEWED | HOLDERS)
    path = sf.state_path(isolated)
    main = sf.main(path)

    with pytest.raises(common.NotFound, match="there is no issue 9"):
        opened(clone_of(repo), holders=[("project", "1-split"), ("issue", "9")])
    with pytest.raises(common.NotFound, match="there is no product 9-nothing"):
        review.open_review(clone_of(repo), g.BRANCH, MAIN, g.DESCRIPTION, AUTHOR, "9-nothing")

    assert (sf.main(path), g.stored(path)) == (main, {})


def test_a_second_open_review_of_the_branch_is_refused_in_every_clone(repo, isolated, tmp_path):
    name = opened(clone_of(repo))
    twin = g.make_repo(tmp_path / "twins", "twin")

    for clone in (clone_of(repo), clone_of(twin)):
        with pytest.raises(common.Refused, match=f"^branch {g.BRANCH} has an open review already: review {re.escape(name)}$"):
            opened(clone, description="# Again\n")

    assert list(g.stored(sf.state_path(isolated))) == [name]
    assert (review.here(repo.worktree, ()).ref, review.here(twin.worktree, ()).ref) == (review.ref(name), review.ref(name))


@pytest.mark.parametrize(("label", "names", "given", "expected"), rc.LOOKUPS, ids=[case[0] for case in rc.LOOKUPS])
def test_a_review_is_found_by_its_name_its_id_or_its_words(repo, isolated, label, names, given, expected):
    path = sf.state_path(isolated)
    first = opened(clone_of(repo))
    held = g.commit_of(path, g.review_ref(first))
    for name in names:
        g.git(path, "update-ref", g.review_ref(name), held, "")
    if first not in names:
        g.git(path, "update-ref", "-d", g.review_ref(first), held)

    if isinstance(expected, rc.Refused):
        with pytest.raises(common.Refused) as refused:
            review.found(given)
        assert (str(refused.value), isinstance(refused.value, common.NotFound)) == (expected.message, expected.not_found)
    else:
        place = review.found(given)
        assert (place.ref, place.shown, place.clone) == (review.ref(expected), f"review {expected}", clone_of(repo))


def test_the_listing_lists_the_others_past_a_ref_it_cannot_read(repo, isolated):
    path = sf.state_path(isolated)
    name = opened(clone_of(repo))
    held = g.commit_of(path, g.review_ref(name))
    older = {key: value for key, value in g.read_review(path, name).review.items() if key not in g.OF_THE_STORE} | {"format": 7, "repo": repo.name}
    bad = {"Bad_Name": held, "5-empty": g.lone_commit(path, "No review"), "6-older": held}
    for ref_name, commit in bad.items():
        g.git(path, "update-ref", g.review_ref(ref_name), commit, "")
    g.rewrite_review(path, "6-older", older)

    # The refs no schema allows go before the test ends, whatever it found, since the check of every test's refs reads them.
    try:
        listing = review.listing()["reviews"]
        cat = issues.catalog(store.read(), stamps=False)

        assert [entry["name"] for entry in listing] == [NAME, "5-empty", "6-older", "Bad_Name"]
        assert [entry.get("refused") for entry in listing[1:]] == [
            "review 5-empty holds no review.json",
            rc.stored_older("6-older", 7),
            f"review Bad_Name {issues.NO_REVIEW_RULE}",
        ]
        assert (listing[0]["product"], listing[0]["clone"], listing[0]["status"], listing[0]["opening"]) == ({"name": PRODUCT, "title": "CoDuck"}, {"path": str(clone_of(repo))}, "needs-input", g.version_of(path, held))
        assert [(p.path, p.group, p.name) for p in cat.problems if p.group == "review"] == [(g.review_ref("5-empty"), "review", "5-empty"), (g.review_ref("6-older"), "review", "6-older"), (g.review_ref("Bad_Name"), "review", None)]
        assert (sorted(cat.reviews), sorted(cat.taken["review"])) == ([name], sorted([name, "5-empty", "6-older"]))
        with pytest.raises(common.Refused) as refused:
            review.found("6")
        assert str(refused.value) == rc.stored_older("6-older", 7)
        assert review.here(repo.worktree, ()).ref == review.ref(name)
    finally:
        for ref_name in bad:
            g.git(path, "update-ref", "-d", g.review_ref(ref_name))


def test_the_version_of_the_listing_moves_with_main_the_reviews_and_the_branch(repo, isolated):
    opened(clone_of(repo))
    path = sf.state_path(isolated)
    first = review.listing_version()
    sf.hand_commit(path, {"issues/1-later.md": sf.issue("Later", product=PRODUCT)})
    after_main = review.listing_version()
    g.commit_files(repo.worktree, {"notes.txt": "moved on\n"}, "Move the branch on")
    after_branch = review.listing_version()

    assert len({first["version"], after_main["version"], after_branch["version"]}) == 3
    assert review.listing_version() == after_branch


def test_a_missing_clone_reads_as_a_gone_branch_and_refuses_what_needs_code(repo, isolated, tmp_path):
    name = opened(clone_of(repo))
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)
    on_lines = review.act(review.place_of(name), EVA, "thread", review.action_of({"kind": "thread", "anchor": {"path": "doc.md", "side": "new", "startLine": 1, "endLine": 1, "commit": head}, "body": "On a line."}))
    shutil.move(repo.root, tmp_path / "moved")
    place = review.place_of(name)
    missing = f"no clone of product {PRODUCT} on this machine has branch {g.BRANCH} of review {name}; run the command in a clone that has it, or put such a clone in the registry with coduck product register"

    view = review.review_view(name)
    refused = [
        lambda: review.act(place, EVA, "thread", review.action_of({"kind": "thread", "anchor": {"path": "doc.md", "side": "new", "commit": head}, "body": "On the file."})),
        lambda: review.act(place, EVA, "edit", review.action_of({"kind": "edit", "path": "notes.txt", "commit": head, "text": "new\n"})),
        lambda: review.change_base(place, AUTHOR, "main"),
        lambda: review.agent_anchor(place, review.load(place).review, "doc.md:1", False),
        lambda: review.file_view(place, "doc.md"),
    ]
    for write in refused:
        with pytest.raises(common.Refused) as why:
            write()
        assert str(why.value) == missing
    review.act(place, EVA, "reply", review.action_of({"kind": "reply", "thread": "conversation", "body": "Where did it go?"}))
    done = review.done(place, EVA)

    assert place.clone is None
    assert (view["head"], view["mergeBase"], view["files"], view["clone"]) == (None, None, [], None)
    assert [(t["outdated"], t["place"]) for t in view["threads"] if t["id"] == on_lines["thread"]] == [(True, None)]
    record = g.read_review(sf.state_path(isolated), name).review
    assert (record["state"], record["doneHead"], record["doneBase"]) == ("done", head, start)
    assert g.trailers(sf.state_path(isolated), g.commit_of_version(sf.state_path(isolated), g.review_ref(name), done["version"]))[:2] == [f"Head: {head}", f"Merge-Base: {start}"]


def test_register_records_a_moved_clone_and_takes_any_other(repo, isolated, tmp_path):
    name = opened(clone_of(repo))
    other = g.make_repo(tmp_path / "elsewhere", "other")
    g.rename_branch(other.root, g.BRANCH, "topic")
    # Made in the same second, its head would be the review's: another time and a prune leave it no commit of the review.
    g.restamp(other.worktree, sf.T0)
    g.prune_unreachable(other.root)
    moved = tmp_path / "moved" / repo.name
    shutil.move(repo.root, moved)
    g.repair_worktrees(moved)
    new_clone = (moved / ".git").resolve()
    before = tip(isolated, name)

    elsewhere = review.register_clone(clone_of(other), None)
    gone = review.state_view(review.place_of(name), review.load(review.place_of(name)))
    made = review.register_clone(new_clone, None)
    again = review.register_clone(new_clone, PRODUCT)
    registered = json.loads((isolated.state / "coduck" / "clones.json").read_text())["clones"][PRODUCT]

    assert (elsewhere, gone["clone"], gone["head"], gone["mergeBase"]) == ([PRODUCT], None, None, None)
    assert (made, again) == ([PRODUCT], [PRODUCT])
    assert registered[-2:] == [str(clone_of(other)), str(new_clone)]
    assert tip(isolated, name) == before
    assert review.place_of(name).clone == new_clone
    assert review.here(repo.worktree, ()).ref == review.ref(name)
    assert review.news(review.place_of(name), before, "someone else") == []


def test_product_and_labels_are_facts_that_end_nothing(repo, isolated):
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"products/2-the-page.md": sf.product("The page", labels=["page"])})
    # Named before 1.5.0, so that the review changes its product as every review of before does, rule 345.
    name = g.named_before(path, opened(clone_of(repo), labels=["bug"]))
    place = review.place_of(name)
    review.post_all(place, EVA, "approve", "Fine.", showed=st.approval_over(name))
    since = tip(isolated, name)

    review.change_product(place, AUTHOR, "2-the-page")
    labelled = review.change_labels(place, AUTHOR, add=["page", "bug"], remove=[])
    taken = review.change_labels(place, EVA, remove=["bug"])
    with pytest.raises(common.NotFound):
        review.change_product(place, EVA, "2")
    # Rule 369: a label taken out already is nothing, which writes no commit and is no refusal.
    gone = review.change_labels(place, AUTHOR, remove=["bug"])
    record = g.read_review(path, name)
    entry = review.listing()["reviews"][0]

    assert (labelled["labels"], taken["labels"], gone["labels"]) == (["bug", "page"], ["page"], ["page"])
    assert gone["version"] == taken["version"]
    assert (record.review["product"], record.review["labels"]) == ("2-the-page", ["page"])
    assert [e["type"] for e in record.threads["conversation"]] == ["verdict", "product", "labels", "labels"]
    assert (entry["status"], entry["new"], entry["product"]) == ("approved", [], {"name": "2-the-page", "title": "The page"})
    assert review.news(place, since, AGENT) == []
    assert review.review_view(name)["offered"] == ["page"]


def follow_branch(repo: g.Repo) -> tuple[Path, str]:
    g.commit_on_main(repo, {"gone.txt": "a file the branch deletes\n"}, "Add a file the branch deletes")
    worktree = g.branch_worktree(repo, "follow", {"notes.txt": g.NOTES_ON_BRANCH, "gone.txt": None}, "Change the notes and drop the old file")
    return worktree, g.commit_of(repo.root, "main")


def whole_thread(name: str, path: str, side: str, commit: str) -> str:
    return review.act(review.place_of(name), EVA, "thread", review.action_of({"kind": "thread", "anchor": {"path": path, "side": side, "commit": commit}, "body": "As a whole."}))["thread"]


def sits(name: str, tid: str) -> tuple:
    (thread,) = [t for t in review.review_view(name)["threads"] if t["id"] == tid]
    return thread["position"], thread["place"], thread["outdated"]


def test_a_thread_on_a_file_as_a_whole_follows_its_path(repo, isolated):
    worktree, base = follow_branch(repo)
    name = opened(clone_of(repo), "follow", "# Follow the notes\n")
    head = g.head(worktree)
    on_new, on_old = whole_thread(name, "notes.txt", "new", head), whole_thread(name, "gone.txt", "old", base)
    opening = g.read_review(sf.state_path(isolated), name).threads[on_new][0]

    assert (opening["anchor"], "lines" in opening) == ({"path": "notes.txt", "side": "new", "commit": head}, False)
    assert [sits(name, on_new), sits(name, on_old)] == [({}, None, False), ({}, None, False)]
    g.commit_files(worktree, {"notes.txt": "rewritten\n"}, "Rewrite the notes")
    assert sits(name, on_new) == ({}, None, False)
    g.rename_file(worktree, "notes.txt", "list.txt", "Rename the notes")
    assert sits(name, on_new) == (None, None, True)
    g.commit_files(worktree, {"gone.txt": "back\n"}, "Bring the old file back")
    assert sits(name, on_old) == (None, None, True)


def test_a_thread_as_a_whole_is_refused_where_its_path_is_not_a_file_and_takes_no_suggestion(repo, isolated):
    worktree, base = follow_branch(repo)
    name = opened(clone_of(repo), "follow", "# Follow the notes\n")
    head = g.head(worktree)
    place = review.place_of(name)
    cases = [
        ({"path": "gone.txt", "side": "new", "commit": head}, "the head has no file gone.txt; for a file the branch deletes, put old before FILE"),
        ({"path": "notes.txt", "side": "old", "commit": base}, "the merge base has no file notes.txt, or the head still holds it: old takes a file the branch deletes"),
        ({"path": "gone.txt", "side": "old", "commit": head}, f"a thread on a file the branch deletes is written on the merge base, and {head} is not the merge base"),
    ]
    for anchor, words in cases:
        with pytest.raises(common.Malformed) as why:
            review.act(place, EVA, "thread", review.action_of({"kind": "thread", "anchor": anchor, "body": "No."}))
        assert str(why.value) == words
    tid = whole_thread(name, "notes.txt", "new", head)
    with pytest.raises(common.Malformed, match=f"^thread {tid} is on notes.txt as a whole, and a suggestion replaces lines$"):
        review.act(place, EVA, "apply", review.action_of({"kind": "apply", "thread": tid, "message": 0}))


def test_the_three_forms_of_an_anchor(repo, isolated):
    name = opened(clone_of(repo))
    place = review.place_of(name)
    record = review.load(place).review
    head = g.head(repo.worktree)
    commit = "a" * 40

    assert review.anchor_of({"path": "a.txt", "side": "old", "commit": commit}) == {"path": "a.txt", "side": "old", "commit": commit}
    assert review.anchor_of({"side": "new", "startLine": 1, "endLine": 2, "blob": commit}) == {"side": "new", "startLine": 1, "endLine": 2, "blob": commit}
    for wrong in ({"path": "a.txt", "side": "new", "startLine": 1, "commit": commit}, {"side": "new", "blob": commit}, {"side": "new", "startLine": 1, "endLine": 2, "commit": commit}, {"path": "a.txt", "side": "up", "commit": commit}):
        with pytest.raises(common.Malformed):
            review.anchor_of(wrong)
    assert review.agent_anchor(place, record, "notes:old.txt", False) == {"path": "notes:old.txt", "side": "new", "commit": head}
    assert review.agent_anchor(place, record, "notes.txt:2-3", False) == {"path": "notes.txt", "side": "new", "startLine": 2, "endLine": 3, "commit": head}
    assert review.anchored_lines(place, head, {"path": "notes.txt", "side": "new", "commit": head}) == []


@pytest.mark.parametrize(("remotes", "origins", "fits"), [pytest.param(*case[1:], id=case[0]) for case in mc.PRODUCTS])
def test_the_products_a_clone_s_remotes_fit(remotes, origins, fits):
    products = {f"products/{name}.md": sf.product(name, origin=origin) for name, origin in origins.items()}
    found = issues.products_for(sf.catalog(products), remotes)

    assert [(product, remote) for product, remote, _ in found] == [(product, remote) for product, remote, _ in fits]
    assert [url for _, _, url in found] == [issues.without_secrets(url) for _, _, url in fits]


def test_an_origin_is_compared_by_its_host_and_path():
    assert issues.origin_key("git@Example.TEST:team/tool.git") == issues.origin_key("https://example.test/team/tool") == ("example.test", "team/tool")
    assert issues.origin_key("ssh://git@example.test/team/tool.git") == ("example.test", "team/tool")
    assert issues.origin_key("example-test-bot:team/tool.git") == ("example-test-bot", "team/tool")
    assert [issues.origin_key(url) for url in ("/srv/git/tool.git", "./tool", "file:///srv/tool.git", "https://example.test/")] == [("", "/srv/git/tool"), ("", str(Path("tool").resolve())), ("", "/srv/tool"), None]


def test_the_product_found_from_the_clone_s_remotes(repo, isolated):
    clone = clone_of(repo)
    assert review.product_for_open(clone, None, None) == (PRODUCT, {"remote": "origin", "url": g.ORIGIN})
    g.git(repo.root, "config", "remote.origin.url", "https://example.test/elsewhere")
    refused = "no product fits this clone: no product has an origin that is a remote of it, and none was named for it on this machine; name the product with -p once (coduck product list lists them), or make one from this clone with: coduck product new -o https://example.test/elsewhere -t elsewhere"
    with pytest.raises(common.Refused, match=f"^{re.escape(refused)}$"):
        review.product_for_open(clone, None, None)


@pytest.mark.parametrize(("clone", "number", "seven", "eight"), [pytest.param(*case[1:], id=case[0]) for case in rc.RECORDS])
def test_to_8_makes_the_record_of_format_8(clone, number, seven, eight, tmp_path):
    path = tmp_path / clone / ".git"
    filled = {key: str(path) if value == rc.CLONE else value for key, value in eight.items()}
    source = migrations.Source(path, clone, number, "b" * 40, "c" * 40, seven)
    found = eight.get("found")

    made = json.loads(migrations.to_8(source, f"{clone}{number}-x", eight["product"], found if isinstance(found, dict) else None))

    assert made == filled
    assert list(made) == list(filled)
