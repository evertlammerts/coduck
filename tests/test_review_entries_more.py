"""Each write of a review made now is an entry of the log of actions whose applier makes its commit again, the same
commit on the same parent, rules 358, 380 and 389: the replay and recovery build a review's commits from the log
alone, with the ids, the times and the writer the entry holds, and no clone."""

from __future__ import annotations

import errno
import os

import pytest

import gitfixtures as g
import logfixtures as lf
import statefixtures as sf
from coduck import actions, common, review
from conftest import AGENT, PRODUCT, REVIEWER

AUTHOR = common.Writer(AGENT, common.AGENT)
EVA = common.Writer(REVIEWER, common.REVIEWER)
SUGGESTION = "Name the next one.\n\n```suggestion\nepsilon\n```\n"
LAST_LINE = g.DESCRIPTION + "\nThe guide gains a line.\n"
# A version of CoDuck other than the one that made the entries, as after an upgrade with entries in the log.
LATER = "9.9.9"


def act(name: str, by: common.Writer, kind: str, **fields: object) -> dict:
    return review.act(review.place_of(name), by, kind, review.action_of({"kind": kind, **fields}))


def opened(repo: g.Repo) -> str:
    return review.open_review(repo.git_dir.resolve(), g.BRANCH, "main", g.DESCRIPTION, AUTHOR, PRODUCT)


def showed_of(name: str) -> dict:
    view = review.review_view(name)
    return {"description": view["descriptionBlob"], "head": view["recorded"]["head"], "base": view["review"]["base"], "marks": view["marks"]}


def rebuilt(store, ref: str, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The kinds of the entries pending on the ref, once each was built again on the parent of its commit, under
    another version of CoDuck than the one that made it, and found to make that very commit."""
    commits = {common.trailers(g.commit_info(store, sha).message).get("Action"): sha for sha in g.history(store, ref)}
    entries = actions.pending(ref)
    monkeypatch.setattr(common, "package_version", lambda: LATER)
    for entry in entries:
        (part,) = entry["parts"]
        parents = g.commit_info(store, commits[entry["id"]]).parents
        assert review.applied_part(store, entry, part, parents[0] if parents else None) == commits[entry["id"]], entry["kind"]
    return [entry["kind"] for entry in entries]


def test_every_entry_of_a_review_makes_its_commit_again_on_its_parent(repo, isolated, tmp_path, monkeypatch):
    name = opened(repo)
    store = sf.state_path(isolated)
    # With a remote set every entry stays in the log until the remote takes its commit, which nothing pushes here.
    g.git(store, "config", "remote.origin.url", str(tmp_path / "nowhere.git"))
    head = g.head(repo.worktree)
    on_line = {"path": "doc.md", "side": "new", "startLine": 1, "endLine": 1, "commit": head}
    tid = act(name, EVA, "thread", anchor=on_line, body="Why this title?")["thread"]
    act(name, AUTHOR, "reply", thread=tid, body="It says what the guide is.")
    act(name, EVA, "resolve", thread=tid)
    act(name, AUTHOR, "reopen", thread=tid)
    suggested = act(name, EVA, "thread", anchor={"path": "notes.txt", "side": "new", "startLine": 4, "endLine": 4, "commit": head}, body=SUGGESTION)["thread"]
    act(name, EVA, "apply", thread=suggested, message=0)
    edit = act(name, EVA, "edit", path="calc.py", commit=head, text=g.CALC_ON_BRANCH + "\n# Kept.\n")["edit"]
    act(name, EVA, "withdraw", edit=edit)
    act(name, AUTHOR, "describe", text=LAST_LINE)
    # Made over the text it started from, which the description no longer is: merged by lines.
    act(name, EVA, "describe", text=g.DESCRIPTION.replace(g.TITLE, f"{g.TITLE}, once"), over=g.DESCRIPTION)
    place = review.place_of(name)
    nid = review.add_note(place, AUTHOR, "Measured on the page.")["note"]
    review.change_note(place, EVA, nid, "Measured twice.")
    review.remove_note(place, AUTHOR, nid)
    sid = review.add_spec(place, EVA, {"name": "the guide", "python": "3.12", "requirements": ["duckdb"]})["spec"]
    review.change_spec(place, EVA, sid, {"name": "the guide", "python": "3.13", "requirements": ["duckdb"]})
    review.remove_spec(place, EVA, sid)
    review.change_labels(place, AUTHOR, add=["slow"])
    review.change_labels(place, EVA, remove=["slow"])
    review.add_draft(place, EVA, review.action_of({"kind": "thread", "anchor": {**on_line, "startLine": 2, "endLine": 2}, "body": "And this one?"}))
    review.add_draft(place, EVA, review.action_of({"kind": "reply", "thread": tid, "body": "Drafted."}))
    review.post_all(place, EVA, "comment", "Looked again.")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "zeta\n"}, "Add a sixth note")
    act(name, AUTHOR, "reply", thread=review.CONVERSATION, body="Pushed the sixth note.")
    review.post_all(review.place_of(name), EVA, "approve", None, showed=showed_of(name))
    review.done(review.place_of(name), EVA)

    kinds = rebuilt(store, g.review_ref(name), monkeypatch)

    expected = ["open", "thread", "reply", "resolve", "reopen", "thread", "apply", "edit", "withdraw", "describe", "describe"]
    expected += ["note"] * 3 + ["spec"] * 3 + ["labels"] * 2 + ["post", "head", "reply", "post", "done"]
    assert kinds == expected
    assert len(kinds) == len(g.history(store, g.review_ref(name)))
    assert g.read_review(store, name).description == g.DESCRIPTION.replace(g.TITLE, f"{g.TITLE}, once") + "\nThe guide gains a line.\n"


def test_the_facts_of_a_review_its_ready_and_its_pull_make_their_commits_again(repo, isolated, tmp_path, monkeypatch):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {"products/2-the-page.md": sf.product("The page")})
    # Named before 1.5.0, the one kind of review whose product can change, rule 345.
    name = g.named_before(store, opened(repo))
    g.git(store, "config", "remote.origin.url", str(tmp_path / "nowhere.git"))
    head = g.head(repo.worktree)
    g.git(repo.root, "branch", "release", head)
    place = review.place_of(name)
    review.change_product(place, AUTHOR, "2-the-page")
    review.set_remote(place, AUTHOR, g.git(repo.root, "config", "remote.origin.url").strip(), g.BRANCH)
    review.change_base(place, EVA, "release")
    act(name, EVA, "edit", path="calc.py", commit=head, text=g.CALC_ON_BRANCH + "\n# Kept.\n")
    review.pull(review.place_of(name), repo.worktree, AUTHOR)
    review.post_all(review.place_of(name), EVA, "approve", None, showed=showed_of(name))
    g.pushed(repo.worktree)
    review.ready(review.place_of(name), AUTHOR)

    kinds = rebuilt(store, g.review_ref(name), monkeypatch)

    assert kinds == ["product", "remote", "base", "edit", "pull", "post", "ready"]


def test_an_open_that_names_its_review_in_a_project_makes_both_its_commits_again(repo, isolated, tmp_path, monkeypatch):
    sf.seed(isolated, sf.REVIEWED | {"projects/1-split.md": sf.project("Split", product=PRODUCT)})
    store = sf.state_path(isolated)
    g.git(store, "config", "remote.origin.url", str(tmp_path / "nowhere.git"))
    before = sf.main(store)
    name = review.open_review(repo.git_dir.resolve(), g.BRANCH, "main", g.DESCRIPTION, AUTHOR, PRODUCT, holders=[("project", "1-split")])

    (entry,) = actions.pending(g.review_ref(name))
    monkeypatch.setattr(common, "package_version", lambda: LATER)

    assert [part["ref"] for part in entry["parts"]] == [g.review_ref(name), sf.MAIN]
    assert review.applied_part(store, entry, entry["parts"][0], None) == g.commit_of(store, g.review_ref(name))
    assert actions.APPLY["main"](store, entry, entry["parts"][1], before) == sf.main(store)


def test_a_post_all_whose_drafts_folder_cannot_be_made_durable_loses_no_draft(repo, isolated, monkeypatch):
    """Rule 395: the drafts of a Post all leave the drafts file only once the review's ref holds the post's commit; a
    failure there leaves the entry for the next holder of the lock, which takes them out."""
    name = opened(repo)
    tid = act(name, EVA, "thread", anchor={"path": "doc.md", "side": "new", "startLine": 1, "endLine": 1, "commit": g.head(repo.worktree)}, body="Why?")["thread"]
    place = review.place_of(name)
    review.add_draft(place, EVA, review.action_of({"kind": "reply", "thread": tid, "body": "Drafted."}))
    opening = review.opening_of(place.store, review.load(place))
    folder = review.drafts_file(opening).parent
    durable = os.fsync
    failed: list[int] = []

    def failing(handle: int) -> None:
        if not failed and os.path.samestat(os.fstat(handle), os.stat(folder)):
            failed.append(handle)
            raise OSError(errno.EIO, "Input/output error")
        durable(handle)

    monkeypatch.setattr(os, "fsync", failing)
    with pytest.raises(OSError):
        review.post_all(place, EVA, "comment", "Posted once.")
    monkeypatch.setattr(os, "fsync", durable)
    actions.recover()

    replies = [e for e in g.read_review(sf.state_path(isolated), name).threads[tid] if e["type"] == "message" and e["body"] == "Drafted."]
    assert (failed != [], len(replies), review.read_drafts(opening)) == (True, 1, [])


def test_a_head_is_recorded_with_the_merge_base_of_the_base_the_record_holds(repo, isolated, monkeypatch):
    """Rules 354 and 370: the span a head records is read against the base of the record it is made over, read
    under the lock, never against a base an earlier read saw."""
    name = opened(repo)
    store = sf.state_path(isolated)
    first = g.head(repo.worktree)
    g.git(repo.root, "branch", "release", first)
    moved = g.commit_files(repo.worktree, {"more.txt": "more\n"}, "Add a file past the release branch")
    stale = review.load(review.place_of(name))
    review.change_base(review.place_of(name), EVA, "release")
    reads: list[int] = []
    fresh = review.load

    def stale_first(place: review.Place) -> review.Snapshot:
        reads.append(1)
        return stale if len(reads) == 1 else fresh(place)

    monkeypatch.setattr(review, "load", stale_first)
    review.record_head(review.place_of(name), EVA)
    monkeypatch.setattr(review, "load", fresh)

    record = g.read_review(store, name).review
    assert (record["base"], record["head"], record["mergeBase"]) == ("release", moved, first)


def test_a_drafted_resolve_is_made_over_the_messages_its_thread_held_when_it_was_drafted(repo, isolated):
    """Rule 370: a resolve drafted before a message came in is refused at Post all with the rule's words."""
    name = opened(repo)
    tid = act(name, EVA, "thread", anchor={"path": "doc.md", "side": "new", "startLine": 1, "endLine": 1, "commit": g.head(repo.worktree)}, body="Why?")["thread"]
    review.add_draft(review.place_of(name), EVA, review.action_of({"kind": "resolve", "thread": tid}))
    act(name, AUTHOR, "reply", thread=tid, body="Because of the title.")

    with pytest.raises(common.Refused, match=f"a message came in on thread {tid}; read it and resolve it again"):
        review.post_all(review.place_of(name), EVA, "comment", None)


def test_an_apply_of_a_suggestion_applied_already_changes_nothing_on_a_machine_without_the_clone(repo, isolated):
    """Rule 369: a suggestion applied already is NOTHING before the clone is asked for."""
    name = opened(repo)
    store = sf.state_path(isolated)
    suggested = act(name, EVA, "thread", anchor={"path": "notes.txt", "side": "new", "startLine": 4, "endLine": 4, "commit": g.head(repo.worktree)}, body=SUGGESTION)["thread"]
    act(name, EVA, "apply", thread=suggested, message=0)
    version = g.version_of(store, g.review_ref(name))
    review.unregister_clone(repo.git_dir.resolve(), None)

    again = act(name, EVA, "apply", thread=suggested, message=0)

    assert (again, g.version_of(store, g.review_ref(name))) == ({"version": version}, version)


def test_a_describe_whose_merge_gives_the_description_as_it_is_writes_nothing(repo, isolated):
    """Rules 369 and 371: the text a clean merge gives is judged again, and the description it already is changes
    nothing."""
    name = opened(repo)
    store = sf.state_path(isolated)
    act(name, AUTHOR, "describe", text=LAST_LINE)
    version = g.version_of(store, g.review_ref(name))

    again = act(name, EVA, "describe", text=g.DESCRIPTION, over=g.DESCRIPTION)

    assert (again, g.version_of(store, g.review_ref(name))) == ({"version": version}, version)


def test_drafts_put_back_by_a_step_that_stopped_before_its_drop_leave_no_held_post_all(repo, coduck, isolated, note, tmp_path, monkeypatch):
    """Rules 390 and 395: back to drafts is one step that the next holder of the lock finishes, so that no stop leaves
    both the drafts and the held Post all to post."""
    bench = lf.bench_maker(repo, coduck, isolated, note, tmp_path)()
    name = bench.open()
    ref = g.review_ref(name)
    place = review.place_of(name)
    review.add_draft(place, EVA, review.action_of({"kind": "reply", "thread": review.CONVERSATION, "body": "Reads well."}))
    opening = review.opening_of(place.store, review.load(place))
    before = bench.tip(ref)
    review.post_all(review.place_of(name), EVA, "approve", None, showed=showed_of(name))
    posted = lf.action_of(bench.store, bench.tip(ref))
    theirs = lf.instance_commit(bench.store, before, {g.DESCRIPTION_FILE: g.DESCRIPTION + "\nOne more paragraph.\n"}, f"describe by {AGENT}", AGENT, "agent")
    lf.fetched(bench.store, ref, theirs)
    with actions.locked():
        actions.replay([ref])
    held = lf.held_ids()

    def stopped(eid: str) -> dict:
        raise KeyboardInterrupt

    dropping = actions.drop
    monkeypatch.setattr(actions, "drop", stopped)
    with pytest.raises(KeyboardInterrupt):
        review.drafts_back(posted)
    monkeypatch.setattr(actions, "drop", dropping)
    actions.recover()

    assert held == [posted]
    assert (lf.held_ids(), [draft.get("body") for draft in review.read_drafts(opening)]) == ([], ["Reads well."])


def test_recovery_makes_drafts_put_back_durable_where_the_step_that_put_them_back_could_not(repo, coduck, isolated, note, tmp_path, monkeypatch):
    """Rules 384, 390 and 395: where back to drafts renamed the drafts file and then failed to make its folder
    durable, recovery, which finds the drafts there already, makes file and folder durable before it drops the entry."""
    bench = lf.bench_maker(repo, coduck, isolated, note, tmp_path)()
    name = bench.open()
    ref = g.review_ref(name)
    place = review.place_of(name)
    review.add_draft(place, EVA, review.action_of({"kind": "reply", "thread": review.CONVERSATION, "body": "Reads well."}))
    opening = review.opening_of(place.store, review.load(place))
    folder = review.drafts_file(opening).parent
    before = bench.tip(ref)
    review.post_all(review.place_of(name), EVA, "approve", None, showed=showed_of(name))
    posted = lf.action_of(bench.store, bench.tip(ref))
    theirs = lf.instance_commit(bench.store, before, {g.DESCRIPTION_FILE: g.DESCRIPTION + "\nOne more paragraph.\n"}, f"describe by {AGENT}", AGENT, "agent")
    lf.fetched(bench.store, ref, theirs)
    with actions.locked():
        actions.replay([ref])
    durable = os.fsync
    synced: list[str] = []

    def watched(handle: int) -> None:
        if os.path.samestat(os.fstat(handle), os.stat(folder)):
            synced.append("folder")
            if synced == ["folder"]:
                raise OSError(errno.EIO, "Input/output error")
        durable(handle)

    monkeypatch.setattr(os, "fsync", watched)
    with pytest.raises(OSError):
        review.drafts_back(posted)
    failed = list(synced)
    actions.recover()
    monkeypatch.setattr(os, "fsync", durable)

    assert (failed, synced[len(failed) :]) == (["folder"], ["folder"])
    assert (lf.held_ids(), [draft.get("body") for draft in review.read_drafts(opening)]) == ([], ["Reads well."])
