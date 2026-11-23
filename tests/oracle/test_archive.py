"""Rules 31 and 32: every action records what it covered, and a repo's reviews can be pushed to an archive."""

from datetime import UTC, datetime

import pytest

import gitfixtures as g
from conftest import AGENT, REVIEWER
from redline import review

TROUBLESHOOTING = (21, 22)
SUGGESTION = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"
FIRST_TITLE = "edit-the-guide-the-calculator-and-the-notes"
SECOND_TITLE = "add-an-unrelated-file"


def every_write(repo, redline, server, note, written) -> None:
    """Writes to two reviews with every kind of action, through the command and through the server, and after each
    write calls written with the review's number, the action's first line without its author, the author, and the
    branch head and merge base the review compares at that write."""
    root, worktree = repo.root, repo.worktree
    start, first = g.commit_of(root, "main"), g.head(worktree)

    redline.ok(worktree, "open", note(g.DESCRIPTION))
    written(1, "open review 1", AGENT, first, start)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=first, body=SUGGESTION)
    written(1, "thread", REVIEWER, first, start)
    redline.ok(worktree, "reply", tid, note("Shorter it is."))
    written(1, "reply", AGENT, first, start)
    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    written(1, "resolve", REVIEWER, first, start)
    redline.ok(worktree, "reopen", tid)
    written(1, "reopen", AGENT, first, start)
    redline.ok(worktree, "comment", "calc.py:13", note("Should mean refuse an empty list?"))
    written(1, "comment", AGENT, first, start)
    server.act_ok(repo.name, 1, "direct", "apply", thread=tid, message=0)
    written(1, "apply", REVIEWER, first, start)
    server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=first, text=g.NOTES_ON_BRANCH + "epsilon\n")
    written(1, "edit", REVIEWER, first, start)
    (withdrawn,) = [e["id"] for e in server.review(repo.name, 1)["edits"] if e["path"] == "notes.txt"]
    server.act_ok(repo.name, 1, "direct", "withdraw", edit=withdrawn)
    written(1, "withdraw", REVIEWER, first, start)
    redline.ok(worktree, "pull")
    written(1, "pull", AGENT, first, start)
    second = g.commit_staged(worktree, f"[{REVIEWER}] Shorter troubleshooting paragraph")
    redline.ok(worktree, "describe", note(g.DESCRIPTION + "\nThe guide is shorter now.\n"))
    written(1, "describe", AGENT, second, start)
    server.act_ok(repo.name, 1, "direct", "describe", text=g.DESCRIPTION)
    written(1, "describe", REVIEWER, second, start)
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="Good to go.")
    server.post_all(repo.name, 1, "approve").expect_ok()
    written(1, "post", REVIEWER, second, start)
    g.create_branch(root, "partial", first)
    redline.ok(worktree, "base", "partial")
    written(1, "base", AGENT, second, first)
    server.post(f"/api/reviews/{repo.name}/1/base", {"base": "main"}).expect_ok()
    written(1, "base", REVIEWER, second, start)
    redline.ok(worktree, "project", "redline-archive")
    written(1, "project", AGENT, second, start)
    server.post(f"/api/reviews/{repo.name}/1/project", {"project": None}).expect_ok()
    written(1, "project", REVIEWER, second, start)
    server.merge(repo.name, 1).expect_ok()
    written(1, "merge", REVIEWER, second, start)
    g.commit_files(worktree, {"notes.txt": "rewritten\n"}, "Go on after the merge")
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Merged, thanks.")
    written(1, "reply", REVIEWER, second, start)

    other = g.branch_worktree(repo, "other", {"extra.txt": "extra\n"}, "Add an unrelated file")
    merged = g.commit_of(root, "main")
    redline.ok(other, "open", note("# Add an unrelated file\n"))
    written(2, "open review 2", AGENT, g.head(other), merged)
    redline.ok(other, "close")
    written(2, "close", AGENT, g.head(other), merged)


def test_every_review_commit_names_the_head_and_merge_base(repo, redline, server, note):
    checked: dict[int, list[str]] = {1: [], 2: []}

    def written(number: int, action: str, author: str, head: str, start: str) -> None:
        tip = f"refs/redline/{number}"
        checked[number].append(action.split(" ")[0])
        assert g.commit_info(repo.root, tip).message == f"{action} by {author}\n\nHead: {head}\nMerge-Base: {start}\n", action
        assert g.trailers(repo.root, tip) == [f"Head: {head}", f"Merge-Base: {start}"], action

    every_write(repo, redline, server, note, written)

    assert [len(g.history(repo.root, f"refs/redline/{n}")) for n in (1, 2)] == [len(checked[1]), len(checked[2])]
    kinds = {"open", "thread", "reply", "resolve", "reopen", "comment", "apply", "edit", "withdraw", "pull", "describe", "post", "base", "project", "merge", "close"}
    assert set(checked[1] + checked[2]) == kinds


def test_wait_reads_only_the_line_that_names_the_action(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    version = redline.version(repo.worktree)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Say more.")

    woke = redline(repo.worktree, "wait", "-s", version, "-t", "10")

    assert woke.status == 0, woke.err
    assert woke.out.split("\n")[0] == f"reply by {REVIEWER}"
    assert "Head:" not in woke.out and "Merge-Base:" not in woke.out


def test_trailers_are_left_out_when_the_branch_is_gone(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    g.create_branch(repo.root, "to-delete", "main")
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(second, "open", "-b", "to-delete", note("# Add an unrelated file\n"))
    third = g.branch_worktree(repo, "third", {"own.txt": "own\n"}, "Start the third branch")
    lone = g.orphan_branch(third, "lone", {"own.txt": "own\n"}, "Start apart")
    redline.ok(third, "open", note("# A branch of its own\n"))
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    g.delete_branch(repo.root, "to-delete")

    for number in (1, 2, 3):
        server.act_ok(repo.name, number, "direct", "reply", thread="conversation", body="Still there?")

    messages = [g.commit_info(repo.root, f"refs/redline/{n}").message for n in (1, 2, 3)]
    assert messages == [f"reply by {REVIEWER}\n", f"reply by {REVIEWER}\n\nHead: {g.head(second)}\n", f"reply by {REVIEWER}\n\nHead: {lone}\n"]
    assert [g.trailers(repo.root, f"refs/redline/{n}") for n in (1, 2, 3)] == [[], [f"Head: {g.head(second)}"], [f"Head: {lone}"]]


def test_open_records_the_origin(repo, redline, note, tmp_path):
    url = "git@example.invalid:owner/demo.git"
    g.git(repo.root, "remote", "add", "origin", url)
    g.git(repo.root, "config", "url.https://example.invalid/owner/.insteadOf", "git@example.invalid:owner/")
    without = g.make_repo(tmp_path / "others", "plain")

    with_origin = redline(repo.worktree, "open", note(g.DESCRIPTION))
    without_origin = redline(without.worktree, "open", note(g.DESCRIPTION))

    assert with_origin.status == 0, with_origin.err
    assert without_origin.status == 0, without_origin.err
    assert g.read_review(repo.root, 1).review["origin"] == url
    assert "origin" not in g.read_review(without.root, 1).review


def test_open_records_the_origin_without_its_credentials_and_from_the_first_url(repo, redline, note):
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

    for number, urls in enumerate(configured, start=1):
        g.git(repo.root, "config", "remote.origin.url", urls[0])
        for url in urls[1:]:
            g.add_setting(repo.root, "remote.origin.url", url)
        redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
        recorded.append(g.read_review(repo.root, number).review["origin"])
        redline.ok(repo.worktree, "close")
        g.forget_setting(repo.root, "remote.origin.url")

    assert recorded == [
        "https://example.invalid/team/demo.git",
        "http://example.invalid/team/demo.git",
        "https://example.invalid/team/demo.git",
        "ftp://example.invalid/team/demo.git",
        "ssh://example.invalid/team/demo.git",
        "git@example.invalid:team/demo.git",
        "https://first.example.invalid/team/demo.git",
    ]


def entry(server, repo, number: int) -> dict:
    (found,) = [e for e in server.reviews()["reviews"] if (e["repo"], e["number"]) == (repo.name, number)]
    return found


def test_close_records_the_span_and_a_closed_review_keeps_it(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head, start = g.head(repo.worktree), g.commit_of(repo.root, "main")
    tid = server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body="A fourth note.")
    before = server.review(repo.name, 1)

    closed = server.close(repo.name, 1)

    assert closed.ok, closed.body
    record = g.read_review(repo.root, 1).review
    assert (record["state"], record["closedBase"], record["closedHead"]) == ("closed", start, head)

    g.commit_files(repo.worktree, {"notes.txt": "rewritten\n"}, "Go on after the close")
    moved_on = server.review(repo.name, 1), entry(server, repo, 1), server.get(f"/api/reviews/{repo.name}/1/news").json
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    deleted = server.review(repo.name, 1), entry(server, repo, 1), server.get(f"/api/reviews/{repo.name}/1/news").json

    for view, listed, news in (moved_on, deleted):
        assert (view["head"], view["mergeBase"]) == (head, start)
        assert view["files"] == before["files"]
        assert [c["sha"] for c in view["commits"]] == [head]
        assert [t["position"] for t in view["threads"] if t["id"] == tid] == [{"startLine": 4, "endLine": 4}]
        assert listed["head"] == head
        assert news == {"commits": 1, "actions": 1}
    shown = server.get(f"/api/reviews/{repo.name}/1/file?path=notes.txt")
    assert shown.status == 200, shown.body
    assert shown.json["newText"] == g.NOTES_ON_BRANCH

    g.rewrite_review(repo.root, 1, {name: value for name, value in record.items() if name not in ("closedBase", "closedHead")})
    closed_before_the_fields = server.review(repo.name, 1)

    assert (closed_before_the_fields["head"], closed_before_the_fields["mergeBase"], closed_before_the_fields["files"]) == (None, None, [])
    assert entry(server, repo, 1)["head"] is None


def test_a_review_closed_without_its_branch_keeps_no_span(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")

    closed = server.close(repo.name, 1)

    assert closed.ok, closed.body
    record = g.read_review(repo.root, 1).review
    assert (record["closedBase"], record["closedHead"]) == (None, None)
    assert g.commit_info(repo.root, "refs/redline/1").message == f"close by {REVIEWER}\n"
    g.create_branch(repo.root, "feature", head)
    view = server.review(repo.name, 1)
    assert (view["head"], view["mergeBase"], view["files"]) == (None, None, [])


def stamp(opened: str) -> str:
    return datetime.fromisoformat(opened).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def archive_ref(repo, number: int, title: str) -> str:
    """Where review number goes in an archive, title being its title as the name carries it, taken from its opening."""
    opening = g.history(repo.root, f"refs/redline/{number}")[-1]
    return f"refs/redline/{repo.name}/{stamp(g.read_review(repo.root, number, opening).review['opened'])}-{number}-{title}"


def two_reviews(repo, redline, server, note) -> None:
    """Review 1 with a thread and a reply, and review 2 with only its description."""
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second, "open", note("# Add an unrelated file\n"))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    redline.ok(repo.worktree, "reply", tid, note("Status 1, as the code says."))


def review_tips(repo) -> dict[str, str]:
    return {archive_ref(repo, 1, FIRST_TITLE): g.commit_of(repo.root, "refs/redline/1"), archive_ref(repo, 2, SECOND_TITLE): g.commit_of(repo.root, "refs/redline/2")}


def test_push_sends_every_review_under_its_archive_name(repo, redline, server, note, tmp_path):
    two_reviews(repo, redline, server, note)
    archive = g.init_bare(tmp_path / "archive.git")

    pushed = redline(repo.worktree, "push", archive)

    assert pushed.status == 0, pushed.err
    assert (pushed.out, pushed.err) == (f"sent 2 reviews of demo to {archive}, 0 already there\n", "")
    assert g.refs(archive) == review_tips(repo)
    for number, title in ((1, FIRST_TITLE), (2, SECOND_TITLE)):
        assert g.read_review(archive, number, archive_ref(repo, number, title)) == g.read_review(repo.root, number)
    assert [b for b in ("main", "feature", "second") if g.has_object(archive, g.commit_of(repo.root, b))] == []


def test_archive_name_is_taken_from_the_opening(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    named = archive_ref(repo, 1, FIRST_TITLE)
    redline.ok(repo.worktree, "describe", note("# Another title altogether\n"))
    g.rewrite_review(repo.root, 1, g.read_review(repo.root, 1).review | {"opened": "2001-02-03T04:05:06+00:00"})
    archive = g.init_bare(tmp_path / "archive.git")

    pushed = redline(repo.worktree, "push", archive)

    assert pushed.status == 0, pushed.err
    assert g.refs(archive) == {named: g.commit_of(repo.root, "refs/redline/1")}


@pytest.mark.parametrize(
    ("opened", "written"),
    [
        ("2026-11-23T09:08:07+00:00", "20261123T090807Z"),
        ("2026-11-23T01:30:00+02:00", "20261122T233000Z"),
        ("2026-12-31T22:15:00-05:00", "20270101T031500Z"),
        ("2026-11-23T09:08:07Z", "20261123T090807Z"),
    ],
)
def test_archive_name_writes_the_opening_in_utc(opened, written):
    assert review.archive_name("demo", opened, 7, "Fix the guide") == f"refs/redline/demo/{written}-7-fix-the-guide"


@pytest.mark.parametrize(
    ("title", "words"),
    [
        ("Fix the guide!!!", "fix-the-guide"),
        ("(draft) Fix   the guide.", "draft-fix-the-guide"),
        ("Café crème, 2 cups", "caf-cr-me-2-cups"),
        ("A" * 70, "a" * 60),
        ("Word " * 20, "-".join(["word"] * 12)),
    ],
)
def test_archive_name_turns_the_title_into_words_of_at_most_60_characters(title, words):
    assert review.archive_name("demo", "2026-11-23T09:08:07+00:00", 7, title) == f"refs/redline/demo/20261123T090807Z-7-{words}"


@pytest.mark.parametrize("title", ["日本語のタイトル", "Ελληνικά", "!!! ???"])
def test_a_title_without_letters_or_digits_is_left_out_of_the_name(title):
    assert review.archive_name("demo", "2026-11-23T09:08:07+00:00", 3, title) == "refs/redline/demo/20261123T090807Z-3"


def test_push_sends_only_numbered_review_refs(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tip = g.commit_of(repo.root, "refs/redline/1")
    for name in ("refs/redline/notes", "refs/redline/01", "refs/redline/1x"):
        g.git(repo.root, "update-ref", name, tip)
    g.git(repo.root, "tag", "-a", "-m", "A tag on the review", "on-the-review", tip)
    g.git(repo.root, "tag", "on-main", "main")
    archive = g.init_bare(tmp_path / "archive.git")
    for key, value in (("push.default", "matching"), ("push.followTags", "true")):
        g.git(repo.root, "config", key, value)

    pushed = redline(repo.worktree, "push", archive)

    assert pushed.status == 0, pushed.err
    assert pushed.out == f"sent 1 review of demo to {archive}, 0 already there\n"
    assert g.refs(archive) == {archive_ref(repo, 1, FIRST_TITLE): tip}


def test_push_refuses_a_numbered_ref_that_is_no_review(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    start = g.commit_of(repo.root, "main")
    g.git(repo.root, "update-ref", "refs/redline/2", start)
    archive = g.init_bare(tmp_path / "archive.git")
    g.push_branch(repo.root, archive, "main")
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    g.git(repo.root, "remote", "add", "archive", str(archive))
    for key, value in (("remote.archive.push", "refs/heads/*:refs/heads/*"), ("push.default", "matching")):
        g.git(repo.root, "config", key, value)

    refused = redline(repo.worktree, "push", archive)

    assert refused.status == 1
    assert (refused.out, refused.err) == ("", f"redline: refs/redline/2 is no review: its first commit {start} holds no review.json\n")
    assert g.refs(archive) == {"refs/heads/main": start}


def test_push_refuses_the_name_of_a_remote(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    archive = g.init_bare(tmp_path / "archive.git")
    g.git(repo.root, "remote", "add", "archive", str(archive))
    g.git(repo.root, "config", "remote.mirrored.mirror", "true")
    (repo.git_dir / "remotes").mkdir()
    (repo.git_dir / "remotes" / "old").write_text(f"URL: {archive}\n")
    refs_before = g.refs(repo.root)

    refused = [redline(repo.worktree, "push", name) for name in ("archive", "mirrored", "old")]

    assert [r.status for r in refused] == [1, 1, 1]
    assert [r.out for r in refused] == ["", "", ""]
    reason = "is the name of a remote, whose own settings (refspecs, push URLs, mirroring) would take part in the push; name the archive by its URL or path"
    assert [r.err for r in refused] == [f"redline: {name} {reason}\n" for name in ("archive", "mirrored", "old")]
    assert g.refs(archive) == {}
    assert g.refs(repo.root) == refs_before


def test_push_refuses_a_remote_by_its_whole_name_only(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    named = "archive\u00a0copy"
    behind_the_name = g.init_bare(tmp_path / "archive-copy.git")
    g.git(repo.root, "remote", "add", named, str(behind_the_name))
    at_a_path = g.init_bare(repo.worktree / "archive")

    by_name = redline(repo.worktree, "push", named)
    by_path = redline(repo.worktree, "push", "archive")

    assert by_name.status == 1
    assert by_name.err.startswith(f"redline: {named} is the name of a remote,")
    assert by_path.status == 0, by_path.err
    assert by_path.out == "sent 1 review of demo to archive, 0 already there\n"
    assert g.refs(behind_the_name) == {}
    assert g.refs(at_a_path) == {archive_ref(repo, 1, FIRST_TITLE): g.commit_of(repo.root, "refs/redline/1")}


@pytest.mark.parametrize(
    "record",
    [
        "not json",
        "[1, 2]",
        '{"title": "No time"}',
        '{"opened": 7, "title": "A number for a time"}',
        '{"opened": "yesterday", "title": "No time in ISO 8601"}',
        '{"opened": "2026-11-23T09:08:07+00:00"}',
        '{"opened": "2026-11-23T09:08:07+00:00", "title": 3}',
    ],
)
def test_push_refuses_a_numbered_ref_whose_record_holds_no_time_or_title(repo, redline, note, tmp_path, record):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    opening = g.lone_commit(repo.root, "Not an opening", {"review.json": record, "notes.txt": g.NOTES})
    g.git(repo.root, "update-ref", "refs/redline/2", opening)
    archive = g.init_bare(tmp_path / "archive.git")

    refused = redline(repo.worktree, "push", archive)

    assert refused.status == 1
    reason = f"refs/redline/2 is no review: the review.json of its first commit {opening} does not hold the time and the title of an opening"
    assert (refused.out, refused.err) == ("", f"redline: {reason}\n")
    assert g.refs(archive) == {}


def test_push_sends_whatever_the_settings_for_submodules_say(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    archive = g.init_bare(tmp_path / "archive.git")
    for key, value in (("push.recurseSubmodules", "only"), ("submodule.recurse", "true")):
        g.git(repo.root, "config", key, value)

    pushed = redline(repo.worktree, "push", archive)

    assert pushed.status == 0, pushed.err
    assert pushed.out == f"sent 1 review of demo to {archive}, 0 already there\n"
    assert g.refs(archive) == {archive_ref(repo, 1, FIRST_TITLE): g.commit_of(repo.root, "refs/redline/1")}


def test_push_refuses_a_repo_whose_name_cannot_be_part_of_a_ref_name(redline, note, tmp_path):
    spaced = g.make_repo(tmp_path / "spaced", "my repo")
    redline.ok(spaced.worktree, "open", note(g.DESCRIPTION))
    archive = g.init_bare(tmp_path / "archive.git")

    refused = redline(spaced.worktree, "push", archive)

    assert refused.status == 1
    reason = f"repo my repo has a name that cannot be part of a ref name, so its reviews cannot be pushed: git refuses {archive_ref(spaced, 1, FIRST_TITLE)}"
    assert (refused.out, refused.err) == ("", f"redline: {reason}\n")
    assert g.refs(archive) == {}


def test_push_never_forces_and_lands_the_others(repo, redline, server, note, tmp_path):
    two_reviews(repo, redline, server, note)
    archive = g.init_bare(tmp_path / "archive.git")
    clashing = g.lone_commit(archive, "Another review under the same name")
    g.git(archive, "update-ref", archive_ref(repo, 1, FIRST_TITLE), clashing)

    pushed = redline(repo.worktree, "push", archive)

    assert pushed.status == 1
    assert pushed.out == f"sent 1 review of demo to {archive}, 0 already there\n"
    assert pushed.err == f"review 1 was refused as {archive_ref(repo, 1, FIRST_TITLE)}: [rejected] (fetch first)\n"
    assert g.refs(archive) == review_tips(repo) | {archive_ref(repo, 1, FIRST_TITLE): clashing}


def test_push_never_deletes(repo, redline, server, note, tmp_path):
    two_reviews(repo, redline, server, note)
    archive = g.init_bare(tmp_path / "archive.git")
    redline.ok(repo.worktree, "push", archive)
    sent = g.refs(archive)
    g.git(repo.root, "update-ref", "-d", "refs/redline/2")

    pushed = redline(repo.worktree, "push", archive)

    assert pushed.status == 0, pushed.err
    assert pushed.out == f"sent 0 reviews of demo to {archive}, 1 already there\n"
    assert g.refs(archive) == sent


def test_push_changes_no_local_ref(repo, redline, server, note, tmp_path):
    two_reviews(repo, redline, server, note)
    archive = g.init_bare(tmp_path / "archive.git")
    refs_before = g.refs(repo.root)
    status_before = [g.status(path) for path in (repo.root, repo.worktree)]

    pushed = redline(repo.worktree, "push", archive)

    assert pushed.status == 0, pushed.err
    assert g.refs(archive) == review_tips(repo)
    assert g.refs(repo.root) == refs_before
    assert [g.status(path) for path in (repo.root, repo.worktree)] == status_before


def test_push_fails_when_the_repository_cannot_be_reached(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    refs_before = g.refs(repo.root)
    missing = tmp_path / "nowhere.git"

    pushed = [redline(repo.worktree, "push", missing), redline(repo.worktree, "push", "no-such-remote")]

    assert [p.status for p in pushed] == [1, 1]
    assert [p.out for p in pushed] == ["", ""]
    assert [p.err.startswith("redline: ") and "does not appear to be a git repository" in p.err for p in pushed] == [True, True]
    assert g.refs(repo.root) == refs_before
    assert not missing.exists()


def test_a_second_push_sends_only_what_is_new(repo, redline, server, note, tmp_path):
    two_reviews(repo, redline, server, note)
    archive = g.init_bare(tmp_path / "archive.git")
    redline.ok(repo.worktree, "push", archive)
    first = g.refs(archive)
    redline.ok(repo.worktree, "reply", "conversation", note("One more word."))
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="And one of mine.")

    pushed = redline(repo.worktree, "push", archive)

    assert pushed.status == 0, pushed.err
    assert pushed.out == f"sent 1 review of demo to {archive}, 1 already there\n"
    assert g.refs(archive) == review_tips(repo)
    named = archive_ref(repo, 1, FIRST_TITLE)
    assert g.history(archive, named)[2:] == g.history(archive, first[named])
    assert g.refs(archive)[archive_ref(repo, 2, SECOND_TITLE)] == first[archive_ref(repo, 2, SECOND_TITLE)]


def test_push_refuses_a_repo_without_reviews(repo, redline, tmp_path):
    archive = g.init_bare(tmp_path / "archive.git")

    refused = redline(repo.worktree, "push", archive)

    assert refused.status == 1
    assert refused.out == ""
    assert refused.err.startswith("redline: ") and refused.err.strip() != "redline:"
    assert g.refs(archive) == {}


def test_push_takes_one_repository(repo, redline, note, tmp_path):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    archive = g.init_bare(tmp_path / "archive.git")

    refused = [redline(repo.worktree, "push"), redline(repo.worktree, "push", archive, archive)]

    assert [r.status for r in refused] == [2, 2]
    assert [r.out for r in refused] == ["", ""]
    assert g.refs(archive) == {}


def test_server_actions_never_push(repo, redline, server, note, tmp_path):
    archive = g.init_bare(tmp_path / "archive.git")
    g.git(repo.root, "remote", "add", "origin", str(archive))
    for key, value in (("remote.origin.push", "refs/redline/*:refs/redline/*"), ("remote.pushDefault", "origin")):
        g.git(repo.root, "config", key, value)
    seen: list[dict[str, str]] = []

    every_write(repo, redline, server, note, lambda *_: seen.append(g.refs(archive)))

    assert seen and all(refs == {} for refs in seen)
    assert g.refs(archive) == {}
