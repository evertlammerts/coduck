"""A drafted thread on a review's description that a version before 1.5.0 kept, rule 353: its anchor names the lines
by a commit of the review's own history, so it is read as the blob of the description at that commit, the text it
was written on; Post all posts it so, and the view shows it so. One whose commit is in no history of the review is
refused at Post all in words that name the draft, and nothing is written."""

import json

import gitfixtures as g
import statefixtures as sf

DRAFT = "1a2b3c4d"
BODY = "Is the title the right one?"


def kept_before(isolated, opening: str, commit: str, line: str) -> None:
    """The drafts file of the review as 1.4.1 writes it, with one drafted thread on the first line of the description
    by the commit it was read at."""
    draft = {"id": DRAFT, "kind": "thread", "anchor": {"side": "new", "startLine": 1, "endLine": 1, "commit": commit}, "body": BODY, "at": "2026-12-04T10:00:00+00:00", "kept": {"lines": [line]}}
    isolated.drafts_dir.mkdir(parents=True, exist_ok=True)
    (isolated.drafts_dir / f"{opening}.json").write_text(json.dumps([draft], indent=2) + "\n", encoding="utf-8")


def test_a_kept_thread_on_the_description_by_a_commit_posts_on_the_blob_of_its_text(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    commit = g.commit_of(store, g.review_ref(name))
    blob = g.git(store, "rev-parse", f"{commit}:PR.md").strip()
    first = g.DESCRIPTION.split("\n")[0]
    kept_before(isolated, server.review(name)["opening"], commit, first)
    wanted = {"side": "new", "startLine": 1, "endLine": 1, "blob": blob}

    shown = server.drafts(name)
    posted = server.post_all(name, "comment")
    after = g.read_review(store, name)
    (tid,) = [tid for tid in after.threads if tid != "conversation"]

    assert [(d["id"], d["anchor"]) for d in shown] == [(DRAFT, wanted)]
    assert posted.status == 200, posted.body
    assert (after.threads[tid][0]["anchor"], after.threads[tid][0]["lines"], after.messages(tid)) == (wanted, [first], [BODY])
    assert server.drafts(name) == []


def test_a_kept_thread_on_a_description_the_review_never_held_is_refused_and_names_the_draft(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    before = g.commit_of(store, g.review_ref(name))
    elsewhere = g.head(repo.worktree)
    kept_before(isolated, server.review(name)["opening"], elsewhere, g.DESCRIPTION.split("\n")[0])

    shown = server.drafts(name)
    posted = server.post_all(name, "comment")

    assert [(d["id"], d["anchor"]["commit"]) for d in shown] == [(DRAFT, elsewhere)]
    assert (posted.status, posted.json["error"]) == (409, f"draft {DRAFT} is a thread on a description this review no longer holds, written at {elsewhere}; drop the draft")
    assert g.commit_of(store, g.review_ref(name)) == before
    assert [d["id"] for d in server.drafts(name)] == [DRAFT]


def test_a_wording_edit_of_a_kept_draft_whose_lines_changed_since_is_saved(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    first = g.DESCRIPTION.split("\n")[0]
    kept_before(isolated, server.review(name)["opening"], g.commit_of(store, g.review_ref(name)), first)
    coduck.ok(repo.worktree, "review", "text", note(g.DESCRIPTION.replace(first, "# Edit the guide and the calculator", 1)))
    (shown,) = server.drafts(name)

    changed = server.put(f"/api/reviews/{name}/drafts/{DRAFT}", {"kind": "thread", "anchor": shown["anchor"], "body": "Is the old title the right one?"})

    assert changed.status == 200, changed.body
    assert [(d["id"], d["anchor"], d["body"]) for d in server.drafts(name)] == [(DRAFT, shown["anchor"], "Is the old title the right one?")]


def test_the_view_and_the_poll_give_one_digest_of_a_kept_draft(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    kept_before(isolated, server.review(name)["opening"], g.commit_of(store, g.review_ref(name)), g.DESCRIPTION.split("\n")[0])

    viewed = server.review(name)["draftsDigest"]
    polled = server.get(f"/api/reviews/{name}/version").expect_ok().json["drafts"]

    assert viewed == polled
