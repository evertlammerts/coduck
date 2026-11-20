"""Rule 13: reviews are backed up, through `redline bundle FILE`, the piece of the hourly backup that redline owns."""

import gitfixtures as g

TROUBLESHOOTING = (21, 22)


def two_reviews(repo, redline, server, note) -> None:
    """Review 1 with a thread, a reply and a pending edit; review 2 with only its description."""
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second, "open", note("# Add an unrelated file\n"))
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    redline.ok(repo.worktree, "reply", tid, note("Status 1, as the code says."))
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")


def test_bundle_restores_every_review(repo, redline, server, note, tmp_path):
    two_reviews(repo, redline, server, note)
    bundle = tmp_path / "backup" / "reviews.bundle"
    bundle.parent.mkdir()

    result = redline(repo.worktree, "bundle", bundle)

    assert result.status == 0, result.err
    restored = g.init_repo(tmp_path / "restored")
    g.fetch_bundle(restored, bundle)
    assert g.refs(restored, "refs/redline/") == g.refs(repo.root, "refs/redline/")
    for number in (1, 2):
        assert g.read_review(restored, number) == g.read_review(repo.root, number)
    first = g.read_review(restored, 1)
    tid = first.thread_with("Say which status.")
    assert first.messages(tid) == ["Say which status.", "Status 1, as the code says."]
    assert [(e["path"], e["state"]) for e in first.edits.values()] == [("notes.txt", "pending")]
    assert set(first.patches) == set(first.edits)


def test_bundle_holds_only_review_refs(repo, redline, server, note, tmp_path):
    two_reviews(repo, redline, server, note)
    bundle = tmp_path / "reviews.bundle"

    result = redline(repo.worktree, "bundle", bundle)

    assert result.status == 0, result.err
    restored = g.init_repo(tmp_path / "restored")
    assert sorted(g.bundle_heads(restored, bundle)) == ["refs/redline/1", "refs/redline/2"]
    g.fetch_bundle(restored, bundle)
    for branch in ("main", "feature", "second"):
        assert not g.has_object(restored, g.commit_of(repo.root, branch)), branch
