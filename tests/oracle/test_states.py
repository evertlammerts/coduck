"""Rules 50 to 52 and 85: the state of an open review, what is new for the reviewer since their last write, the ready
signal of the author's side, and the mark needs input that a message can carry."""

import json
import time
from datetime import UTC, datetime

import gitfixtures as g
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER, git_config, side_trailers

TROUBLESHOOTING = (21, 22)
HOUR = 3600
NEEDS_INPUT, APPROVED, READY = "needs-input", "approved", "ready"
SESSION = "states-worker"
FORK = "states-fork"
MARK_REFUSAL = "the review is done, so a message to it cannot mark it as needing input; a message without the mark is taken"
SUGGESTION = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"
NEEDS_INPUT_REFUSAL = "the ready signal is given on a review that is approved, and refused on any other"


def open_early(repo, coduck, note, *options: str) -> None:
    """Opens the review of the fixture's branch after making its one commit an hour old, so that no branch commit is
    at or after a write of the reviewer's unless the test makes one."""
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    coduck.ok(repo.worktree, "open", *options, note(g.DESCRIPTION))


def listed(server, repo, number: int = 1) -> dict:
    (found,) = [r for r in server.reviews()["reviews"] if (r["repo"], r["number"]) == (repo.name, number)]
    return found


def status(server, repo, number: int = 1) -> str | None:
    """The state of the review, on which the listing and the review view agree."""
    entry, view = listed(server, repo, number)["status"], server.review(repo.name, number)["status"]
    assert entry == view, (entry, view)
    return entry


def new(server, repo, number: int = 1) -> tuple[list[str], datetime | None]:
    """What is new for the reviewer, and since when."""
    entry = listed(server, repo, number)
    return entry["new"], None if entry["newSince"] is None else datetime.fromisoformat(entry["newSince"])


def acted(repo, number: int = 1) -> int:
    """The committer time of the review ref's newest commit."""
    return g.committer_time(repo.root, f"refs/coduck/{number}")


def version(repo, number: int = 1) -> str:
    return g.commit_of(repo.root, f"refs/coduck/{number}")


def second(when: int) -> datetime:
    return datetime.fromtimestamp(when, UTC)


def approve(server, repo, number: int = 1) -> int:
    """Approves the review with a Post all, and says when its commit was written."""
    server.post_all(repo.name, number, "approve").expect_ok()
    return acted(repo, number)


def events_of(repo, kind: str, number: int = 1) -> list[dict]:
    return [e for e in g.read_review(repo.root, number).threads.get("conversation", []) if e["type"] == kind]


def lines(items: list[str]) -> str:
    return "".join(f"{item}\n" for item in items)


def test_a_review_needs_input_until_it_is_approved(repo, coduck, server, note):
    open_early(repo, coduck, note)

    opened = status(server, repo)
    server.post_all(repo.name, 1, "comment", "A first look.").expect_ok()
    commented = status(server, repo)
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft, which is no write.")
    drafted = status(server, repo)
    server.post_all(repo.name, 1, "approve", "Fine.").expect_ok()
    approved = status(server, repo)
    server.post_all(repo.name, 1, "comment", "One more thing.").expect_ok()
    commented_again = status(server, repo)
    server.post_all(repo.name, 1, "approve").expect_ok()
    approved_again = status(server, repo)
    server.done(repo.name, 1).expect_ok()
    done = status(server, repo)

    assert [opened, commented, drafted] == [NEEDS_INPUT] * 3
    assert events_of(repo, "message")[-1]["body"] == "A draft, which is no write."
    assert approved == commented_again == approved_again == APPROVED
    assert done is None


def test_a_change_ends_an_approval(repo, coduck, server, note):
    open_early(repo, coduck, note)
    g.create_branch(repo.root, "stable", "main")
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    descriptions = iter(f"{g.DESCRIPTION}\nParagraph {n}.\n" for n in range(1, 20))

    def branch_commit() -> None:
        g.wait_past(acted(repo))
        g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")

    def described_in_post_all() -> None:
        server.act_ok(repo.name, 1, "scratch", "describe", text=next(descriptions))
        server.post_all(repo.name, 1, "comment").expect_ok()

    def described_and_back(side: str) -> None:
        kept = g.read_review(repo.root, 1).description
        assert kept is not None
        if side == "author":
            coduck.ok(repo.worktree, "describe", note(next(descriptions)))
            coduck.ok(repo.worktree, "describe", note(kept))
        else:
            server.act_ok(repo.name, 1, "direct", "describe", text=next(descriptions))
            server.act_ok(repo.name, 1, "scratch", "describe", text=kept)
            server.post_all(repo.name, 1, "comment").expect_ok()

    changes = {
        ("author", "a reply"): (None, lambda: coduck.ok(repo.worktree, "reply", "conversation", note("Pushed upstream."))),
        ("author", "a new thread"): (None, lambda: coduck.ok(repo.worktree, "comment", "calc.py:13", note("Refuse an empty list?"))),
        ("author", "a reopen"): (lambda: server.act_ok(repo.name, 1, "direct", "resolve", thread=tid), lambda: coduck.ok(repo.worktree, "reopen", tid)),
        ("author", "a new description"): (None, lambda: coduck.ok(repo.worktree, "describe", note(next(descriptions)))),
        ("author", "a new description after the ready signal"): (None, lambda: coduck.ok(repo.worktree, "describe", note(next(descriptions)))),
        ("author", "a description changed and changed back"): (None, lambda: described_and_back("author")),
        ("author", "a new base"): (None, lambda: coduck.ok(repo.worktree, "base", "stable")),
        ("reviewer", "a reply"): (None, lambda: server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="One more thought.")),
        ("reviewer", "a new thread"): (None, lambda: server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=g.head(repo.worktree), body="Why delta?")),
        ("reviewer", "a reopen"): (lambda: coduck.ok(repo.worktree, "resolve", tid), lambda: server.act_ok(repo.name, 1, "direct", "reopen", thread=tid)),
        ("reviewer", "a new description"): (None, lambda: server.act_ok(repo.name, 1, "direct", "describe", text=next(descriptions))),
        ("reviewer", "a new description after the ready signal"): (None, lambda: server.act_ok(repo.name, 1, "direct", "describe", text=next(descriptions))),
        ("reviewer", "a new description in Post all"): (None, described_in_post_all),
        ("reviewer", "a new description in Post all after the ready signal"): (None, described_in_post_all),
        ("reviewer", "a description changed and changed back in Post all"): (None, lambda: described_and_back("reviewer")),
        ("reviewer", "a new base"): (None, lambda: server.post(f"/api/reviews/{repo.name}/1/base", {"base": "main"}).expect_ok()),
        ("author", "a branch commit"): (None, branch_commit),
    }
    after_ready = {what for what in changes if what[1].endswith("after the ready signal")}

    approved, ended, refused = {}, {}, {}
    for what, (setup, change) in changes.items():
        if setup is not None:
            setup()
        approve(server, repo)
        if what in after_ready:
            coduck.ok(repo.worktree, "ready")
        approved[what] = status(server, repo)
        change()
        ended[what] = status(server, repo)
        refused[what] = coduck(repo.worktree, "ready").status
    plain = {what for what in changes if what[1] in ("a reply", "a new thread", "a reopen") or "changed back" in what[1]}

    assert approved == {what: READY if what in after_ready else APPROVED for what in changes}
    assert ended == {what: APPROVED if what in plain else NEEDS_INPUT for what in changes}
    assert refused == {what: 0 if what in plain else 1 for what in changes}

    last = approve(server, repo)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file", when=last + 5)
    after_a_base_commit = status(server, repo)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note", when=last - 5)
    after_a_commit_dated_before = status(server, repo)

    assert after_a_base_commit == APPROVED
    assert after_a_commit_dated_before == NEEDS_INPUT


def test_another_head_of_the_branch_ends_an_approval(repo, coduck, server, note):
    open_early(repo, coduck, note)
    an_hour_ago = int(time.time()) - HOUR
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=an_hour_ago)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file", when=an_hour_ago)
    refused_as = (1, f"coduck: review 1 needs input; {NEEDS_INPUT_REFUSAL}\n")
    moves = {
        "a reset": lambda: g.drop_last_commit(repo.worktree),
        "a rebase that keeps its committer times": lambda: g.rebase_keeping_times(repo.worktree),
        "the branch deleted": lambda: (g.detach(repo.worktree), g.delete_branch(repo.root, "feature")),
    }

    found, expected, dated_before = {}, {}, {}
    for what, move in moves.items():
        approved_at = approve(server, repo)
        approved = status(server, repo)
        move()
        if what != "the branch deleted":
            dated_before[what] = g.committer_time(repo.root, "feature") < approved_at
        refused = coduck(repo.root, "ready", "-r", "1")
        found[what] = (approved, status(server, repo), new(server, repo), (refused.status, refused.err))
        expected[what] = (APPROVED, NEEDS_INPUT, (["commits"], second(approved_at)), refused_as)

    assert found == expected
    assert dated_before == {"a reset": True, "a rebase that keeps its committer times": True}


def test_an_approval_holds_only_for_a_head_it_recorded(repo, coduck, server, note):
    open_early(repo, coduck, note)
    feature = g.head(repo.worktree)
    second_branch = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    g.restamp(second_branch, int(time.time()) - HOUR)
    coduck.ok(second_branch, "open", note("# Add second\n"))
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    approved_at = {number: approve(server, repo, number) for number in (1, 2)}
    g.as_format_1(repo.root, 2, heads=False)
    coduck.ok(repo.root, "migrate")

    assert not [line for line in g.trailers(repo.root, "refs/coduck/1") if line.startswith("Head: ")]

    def seen(number: int) -> tuple:
        refused = coduck(repo.root, "ready", "-r", str(number))
        return status(server, repo, number), new(server, repo, number), (refused.status, refused.err)

    found = {"approved while the branch was gone, and it still is": seen(1)}
    g.create_branch(repo.root, "feature", feature)
    found["approved while the branch was gone, and it is back"] = seen(1)
    found["migrated without heads, with the branch"] = seen(2)
    g.detach(second_branch)
    g.delete_branch(repo.root, "second")
    found["migrated without heads, with the branch gone"] = seen(2)

    def refused_as(number: int) -> tuple:
        return 1, f"coduck: review {number} needs input; {NEEDS_INPUT_REFUSAL}\n"

    assert found == {
        "approved while the branch was gone, and it still is": (NEEDS_INPUT, ([], None), refused_as(1)),
        "approved while the branch was gone, and it is back": (NEEDS_INPUT, (["commits"], second(approved_at[1])), refused_as(1)),
        "migrated without heads, with the branch": (NEEDS_INPUT, (["commits"], second(approved_at[2])), refused_as(2)),
        "migrated without heads, with the branch gone": (NEEDS_INPUT, ([], None), refused_as(2)),
    }


def test_what_is_no_change_keeps_an_approval(repo, coduck, server, note):
    open_early(repo, coduck, note)
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=SUGGESTION)
    coduck.ok(repo.worktree, "comment", "calc.py:13", note("Refuse an empty list?"))
    question = g.read_review(repo.root, 1).thread_with("Refuse an empty list?")
    server.act_ok(repo.name, 1, "scratch", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    approve(server, repo)

    def withdraw() -> None:
        (pending,) = [e["id"] for e in server.review(repo.name, 1)["edits"] if e["state"] == "pending" and e["path"] == "calc.py"]
        server.act_ok(repo.name, 1, "direct", "withdraw", edit=pending)

    def migrate() -> None:
        g.as_format_1(repo.root, 1)
        coduck.ok(repo.worktree, "migrate")

    steps = {
        "the reviewer applies a suggestion": lambda: server.act_ok(repo.name, 1, "direct", "apply", thread=tid, message=0),
        "the reviewer edits a file": lambda: server.act_ok(repo.name, 1, "direct", "edit", path="calc.py", commit=head, text=g.CALC_ON_BRANCH.replace("return a + b", "return b + a")),
        "the reviewer withdraws an edit": withdraw,
        "the reviewer resolves a thread": lambda: server.act_ok(repo.name, 1, "direct", "resolve", thread=tid),
        "the author resolves a thread": lambda: coduck.ok(repo.worktree, "resolve", question),
        "the reviewer changes the project": lambda: server.post(f"/api/reviews/{repo.name}/1/project", {"project": "coduck-states"}).expect_ok(),
        "the author changes the project": lambda: coduck.ok(repo.worktree, "project", "other-effort"),
        "the reviewer drafts a reply": lambda: server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft."),
        "the author takes the edits in": lambda: coduck.ok(repo.worktree, "pull"),
        "a migration": migrate,
    }

    kept = {}
    for what, step in steps.items():
        step()
        kept[what] = status(server, repo)

    assert kept == dict.fromkeys(steps, APPROVED)
    assert [e["state"] for e in g.read_review(repo.root, 1).edits.values()].count("taken") == 2
    assert g.read_review(repo.root, 1).review["format"] == 7


def test_an_approval_with_edits_bounces_back_when_they_are_committed(repo, coduck, server, note):
    open_early(repo, coduck, note)
    server.act_ok(repo.name, 1, "scratch", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    approved_at = approve(server, repo)

    with_a_pending_edit = status(server, repo), new(server, repo)
    coduck.ok(repo.worktree, "pull")
    pulled = status(server, repo), new(server, repo)
    g.wait_past(approved_at)
    g.commit_staged(repo.worktree, f"[{REVIEWER}] Add a fifth note")
    committed_at = g.committer_time(repo.root, "feature")
    committed = status(server, repo), new(server, repo)

    assert with_a_pending_edit == pulled == (APPROVED, ([], None))
    assert committed == (NEEDS_INPUT, (["commits"], second(committed_at)))


def test_ready_needs_an_approval_and_ends_with_it(repo, coduck, server, note):
    open_early(repo, coduck, note)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    approve(server, repo)

    coduck.ok(repo.worktree, "ready")
    ready = status(server, repo)
    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    coduck.ok(repo.worktree, "project", "coduck-states")
    after_no_change = status(server, repo)
    coduck.ok(repo.worktree, "reply", "conversation", note("A check failed upstream: the fix is the next commit."))
    after_a_message = status(server, repo)
    approve(server, repo)
    approved_again = status(server, repo)
    coduck.ok(repo.worktree, "ready")
    ready_again = status(server, repo)
    server.post_all(repo.name, 1, "comment", "One more thing.").expect_ok()
    after_a_comment = status(server, repo)
    g.wait_past(approve(server, repo))
    coduck.ok(repo.worktree, "ready")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    after_a_commit = status(server, repo)

    assert ready == after_no_change == after_a_message == ready_again == after_a_comment == READY
    assert approved_again == APPROVED
    assert after_a_commit == NEEDS_INPUT
    assert len(events_of(repo, "ready")) == 3


def test_a_review_is_new_for_the_reviewer_since_their_last_write(repo, coduck, server, note):
    open_early(repo, coduck, note)
    opened = datetime.fromisoformat(g.read_review(repo.root, 1).review["opened"])
    g.create_branch(repo.root, "stable", "main")
    coduck.ok(repo.worktree, "reply", "conversation", note("Ready for a look."))
    server.post(f"/api/reviews/{repo.name}/1/project", {"project": "coduck-states"}).expect_ok()
    never = new(server, repo)
    drafted = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    never_with_a_draft = new(server, repo)
    server.delete(f"/api/reviews/{repo.name}/1/drafts/{drafted['id']}").expect_ok()

    assert never == (["unreviewed"], opened)
    assert never_with_a_draft == (["unreviewed", "drafts"], opened)

    last = approve(server, repo)
    approved = new(server, repo)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file", when=last + 5)
    nothing_yet = new(server, repo)

    assert approved == nothing_yet == ([], None)

    coduck.ok(repo.worktree, "ready")
    said_ready = acted(repo)
    ready = new(server, repo)
    drafted = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    ready_with_a_draft = new(server, repo)
    server.delete(f"/api/reviews/{repo.name}/1/drafts/{drafted['id']}").expect_ok()

    assert ready == (["ready"], second(said_ready))
    assert ready_with_a_draft == (["ready", "drafts"], second(said_ready))

    coduck.ok(repo.worktree, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))
    described_at = acted(repo)
    updated = new(server, repo)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=last - 5)
    committed_before = new(server, repo)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note", when=last)
    committed = new(server, repo)
    coduck.ok(repo.worktree, "reply", "conversation", note("A check failed upstream, so the notes came in."))
    replied = new(server, repo)
    server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted answer.")
    every_reason = new(server, repo)

    assert updated == (["updated"], second(described_at))
    assert committed_before == (["commits", "updated"], second(last))
    assert committed == (["commits", "updated"], second(last))
    assert replied == (["messages", "commits", "updated"], second(last))
    assert every_reason == (["messages", "commits", "updated", "drafts"], second(last))

    server.post_all(repo.name, 1, "comment", "Seen.").expect_ok()
    seen = new(server, repo)
    coduck.ok(repo.worktree, "base", "stable")
    based_at = acted(repo)
    based = new(server, repo)
    coduck.ok(repo.worktree, "comment", "calc.py:13", note("Refuse an empty list?"))
    asked = new(server, repo)

    assert seen == ([], None)
    assert based == (["updated"], second(based_at))
    assert asked == (["messages", "updated"], second(based_at))


def test_the_ready_reason_lasts_until_the_authors_next_write(repo, coduck, server, note):
    open_early(repo, coduck, note)
    approve(server, repo)
    coduck.ok(repo.worktree, "ready")
    said_ready = acted(repo)

    ready = status(server, repo), new(server, repo)
    server.post(f"/api/reviews/{repo.name}/1/notes", {"text": "Waits for review demo/2."}).expect_ok()
    after_the_reviewers_note = status(server, repo), new(server, repo)
    coduck.ok(repo.worktree, "note", note("Pull request owner/demo#7."))
    after_the_authors_note = status(server, repo), new(server, repo)

    assert ready == after_the_reviewers_note == (READY, (["ready"], second(said_ready)))
    assert after_the_authors_note == (READY, ([], None))

    approve(server, repo)
    coduck.ok(repo.worktree, "ready")
    coduck.ok(repo.worktree, "project", "coduck-states")

    assert (status(server, repo), new(server, repo)) == (READY, ([], None))


def test_a_post_all_under_another_name_in_a_migrated_review_is_the_authors(repo, coduck, start_server, server, note):
    open_early(repo, coduck, note)
    second_branch = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    g.restamp(second_branch, int(time.time()) - HOUR)
    coduck.ok(second_branch, "open", note("# Add second\n"))
    # Bea's Post all, made before writes recorded their side, reads as the author's once the migration pins the reviewer.
    bea = start_server(git_config({WEBUSER: "Bea", CLIUSER: AGENT}))
    for number in (1, 2):
        approve(server, repo, number)
    coduck.ok(repo.worktree, "reply", "conversation", note("One more change after all."))
    for number in (1, 2):
        g.wait_past(acted(repo, number))
        bea.act_ok(repo.name, number, "scratch", "reply", thread="conversation", body="Bea had a thought.")
        bea.post_all(repo.name, number, "comment").expect_ok()
    posted_at = acted(repo, 2)
    for number in (1, 2):
        g.as_format_1(repo.root, number)
    coduck.ok(repo.worktree, "migrate")

    assert [status(server, repo, n) for n in (1, 2)] == [APPROVED, APPROVED]
    assert new(server, repo, 1)[0] == ["messages"]
    assert new(server, repo, 2) == (["messages"], second(posted_at))


def test_show_says_the_state_of_the_review(repo, coduck, server, note):
    open_early(repo, coduck, note)

    shown = [coduck.ok(repo.worktree, "show").out.splitlines()[1]]
    approve(server, repo)
    shown.append(coduck.ok(repo.worktree, "show").out.splitlines()[1])
    coduck.ok(repo.worktree, "ready")
    shown.append(coduck.ok(repo.worktree, "show").out.splitlines()[1])
    as_json = json.loads(coduck.ok(repo.worktree, "show", "-j").out)
    server.done(repo.name, 1).expect_ok()
    done = coduck.ok(repo.worktree, "show", "-r", "1").out.splitlines()[1]

    assert [line.split(", ")[1:3] for line in shown] == [["open", NEEDS_INPUT], ["open", APPROVED], ["open", READY]]
    assert as_json["status"] == READY
    assert done.split(", ")[1:3] == ["done", f"opened by {AGENT} at {g.read_review(repo.root, 1).review['opened']}"]


def test_an_open_thread_answered_before_the_reviewers_last_write_is_not_new(repo, coduck, server, note):
    open_early(repo, coduck, note)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, "reply", tid, note("It exits with 1."))
    answered_at = acted(repo)
    answered = new(server, repo)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Looking at the rest first.")
    written_elsewhere = new(server, repo)

    assert answered == (["messages"], second(answered_at))
    assert written_elsewhere == ([], None)
    assert server.thread(repo.name, 1, tid)["state"] == "open"
    assert server.thread(repo.name, 1, tid)["events"][-1]["role"] == "agent"

    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    coduck.ok(repo.worktree, "reply", tid, note("One more word on a resolved thread."))
    on_a_resolved_thread = new(server, repo)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Thanks.")
    coduck.ok(repo.worktree, "reopen", tid)
    reopened_at = acted(repo)
    reopened = new(server, repo)

    assert on_a_resolved_thread[0] == ["messages"]
    assert reopened == (["messages"], second(reopened_at))


def test_any_write_of_the_reviewer_takes_the_mark_away(repo, coduck, server, note):
    open_early(repo, coduck, note)
    g.create_branch(repo.root, "stable", "main")
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=SUGGESTION)

    def withdraw() -> None:
        (pending,) = [e["id"] for e in server.review(repo.name, 1)["edits"] if e["state"] == "pending" and e["path"] == "notes.txt"]
        server.act_ok(repo.name, 1, "direct", "withdraw", edit=pending)

    writes = {
        "a reply": lambda: server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Seen."),
        "a new thread": lambda: server.new_thread(repo.name, 1, path="calc.py", side="new", lines=(13, 13), commit=head, body="Refuse an empty list?"),
        "a resolve": lambda: server.act_ok(repo.name, 1, "direct", "resolve", thread=tid),
        "a reopen": lambda: server.act_ok(repo.name, 1, "direct", "reopen", thread=tid),
        "an applied suggestion": lambda: server.act_ok(repo.name, 1, "direct", "apply", thread=tid, message=0),
        "an edit": lambda: server.act_ok(repo.name, 1, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n"),
        "a withdrawal": withdraw,
        "a new description": lambda: server.act_ok(repo.name, 1, "direct", "describe", text=g.DESCRIPTION + "\nShorter.\n"),
        "a new base": lambda: server.post(f"/api/reviews/{repo.name}/1/base", {"base": "stable"}).expect_ok(),
        "a Post all": lambda: server.post_all(repo.name, 1, "comment").expect_ok(),
    }

    marked, cleared = {}, {}
    for what, write in writes.items():
        coduck.ok(repo.worktree, "reply", "conversation", note(f"Before {what}."))
        marked[what] = new(server, repo)[0]
        write()
        cleared[what] = new(server, repo)

    assert marked == {what: ["messages"] for what in writes}
    assert cleared == dict.fromkeys(writes, ([], None))

    coduck.ok(repo.worktree, "reply", "conversation", note("Before a project change."))
    server.post(f"/api/reviews/{repo.name}/1/project", {"project": "coduck-states"}).expect_ok()
    after_a_project_change = new(server, repo)[0]
    drafted = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    with_a_draft = new(server, repo)[0]
    server.delete(f"/api/reviews/{repo.name}/1/drafts/{drafted['id']}").expect_ok()
    server.done(repo.name, 1).expect_ok()
    done = listed(server, repo)

    assert after_a_project_change == ["messages"]
    assert with_a_draft == ["messages", "drafts"]
    assert (done["status"], done["new"], done["newSince"]) == (None, [], None)


def test_drafts_are_new_since_the_oldest_draft(repo, coduck, server, note):
    open_early(repo, coduck, note)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="A first look.")

    assert new(server, repo) == ([], None)

    first = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    one_draft = new(server, repo)

    assert one_draft == (["drafts"], datetime.fromisoformat(first["at"]))

    anchor = server.anchor("doc.md", "new", TROUBLESHOOTING, g.head(repo.worktree))
    server.act_ok(repo.name, 1, "scratch", "thread", anchor=anchor, body="A drafted thread.")
    changed = server.put(f"/api/reviews/{repo.name}/1/drafts/{first['id']}", {"kind": "reply", "thread": "conversation", "body": "A reworded reply."})
    drafts = server.drafts(repo.name, 1)
    two_drafts = new(server, repo)

    assert changed.status == 200, changed.body
    assert [d["at"] for d in drafts if d["id"] == first["id"]] == [changed.json["at"]]
    assert two_drafts == (["drafts"], min(datetime.fromisoformat(d["at"]) for d in drafts))
    assert listed(server, repo)["drafts"] == 2

    for draft in drafts:
        server.delete(f"/api/reviews/{repo.name}/1/drafts/{draft['id']}").expect_ok()

    assert new(server, repo) == ([], None)


def test_listing_carries_status_and_new(repo, coduck, server, note):
    open_early(repo, coduck, note)
    second_branch = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(second_branch, "open", note("# Add second\n"))
    server.done(repo.name, 2).expect_ok()
    gone = ("turn", "reasons", "waitingSince", "approved")

    entries = [listed(server, repo, n) for n in (1, 2)]
    views = [server.review(repo.name, n) for n in (1, 2)]

    assert [(e["status"], e["new"], e["newSince"]) for e in entries] == [(NEEDS_INPUT, ["unreviewed"], entries[0]["opened"]), (None, [], None)]
    assert [v["status"] for v in views] == [NEEDS_INPUT, None]
    assert [field for e in entries for field in gone if field in e] == []
    assert [field for v in views for field in gone if field in v] == []


def test_list_prints_the_state_of_each_open_review(repo, coduck, server, note, tmp_path):
    open_early(repo, coduck, note)
    for number, name in ((2, "approved"), (3, "ready"), (4, "done")):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        g.restamp(path, int(time.time()) - HOUR)
        coduck.ok(path, "open", note(f"# Add {name}\n"))
        approve(server, repo, number)
        if name == "ready":
            coduck.ok(path, "ready")
    server.done(repo.name, 4).expect_ok()

    printed = coduck.ok(tmp_path, "list").out.splitlines()

    assert {line.split()[0]: line.split()[1] for line in printed} == {f"{repo.name}/1": NEEDS_INPUT, f"{repo.name}/2": APPROVED, f"{repo.name}/3": READY}


def test_ready_is_refused_unless_approved(repo, coduck, server, note):
    open_early(repo, coduck, note)
    finished = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(finished, "open", note("# Add second\n"))
    approve(server, repo, 2)
    server.done(repo.name, 2).expect_ok()
    needs_input = f"coduck: review 1 needs input; {NEEDS_INPUT_REFUSAL}\n"

    unreviewed = coduck(repo.worktree, "ready")
    server.post_all(repo.name, 1, "comment", "A first look.").expect_ok()
    commented = coduck(repo.worktree, "ready")
    approve(server, repo)
    coduck.ok(repo.worktree, "reply", "-i", "conversation", note("One more change after all."))
    before = version(repo)
    changed = coduck(repo.worktree, "ready")
    done = coduck(finished, "ready", "-r", "2")

    assert [(r.status, r.out, r.err) for r in (unreviewed, commented, changed)] == [(1, "", needs_input)] * 3
    assert (done.status, done.out, done.err) == (1, "", "coduck: the review is done and takes only messages, notes and a change of project now\n")
    assert version(repo) == before
    assert [events_of(repo, "ready", n) for n in (1, 2)] == [[], []]


def test_ready_records_one_event_and_one_commit(repo, coduck, server, note):
    open_early(repo, coduck, note)
    approve(server, repo)
    before = version(repo)
    waiting = coduck.spawn(repo.worktree, "wait", "-s", before, "-t", "30")

    said = coduck(repo.worktree, "-n", SESSION, "ready")

    assert (said.status, said.out, said.err) == (0, "review 1 is ready\n", "")
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", "feature")
    commit = g.commit_info(repo.root, "refs/coduck/1")
    assert (commit.parents, commit.author_name, commit.message) == ([before], SESSION, f"ready by {SESSION}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("agent")))
    assert g.changed_paths(repo.root, "refs/coduck/1") == {"threads/conversation.jsonl"}
    (signal,) = events_of(repo, "ready")
    assert g.read_review(repo.root, 1).threads["conversation"][-1] == signal
    assert {k: v for k, v in signal.items() if k != "at"} == {"type": "ready", "author": SESSION, "role": "agent"}
    assert abs(datetime.fromisoformat(signal["at"]).timestamp() - acted(repo)) <= 1
    woke = coduck.finish(waiting, timeout=20)
    assert woke.status == 0, woke.err
    assert f"{SESSION} gave the ready signal at {signal['at']}" in woke.out
    assert f"{SESSION} gave the ready signal at {signal['at']}" in coduck.ok(repo.worktree, "show").out
    assert AGENT not in [e["author"] for e in events_of(repo, "ready")]


def test_ready_twice_changes_nothing(repo, coduck, server, note):
    open_early(repo, coduck, note)
    approve(server, repo)
    coduck.ok(repo.worktree, "ready")
    refs = g.refs(repo.root, "refs/coduck/")

    again = coduck(repo.worktree, "ready")

    assert (again.status, again.out, again.err) == (0, "review 1 is ready\n", "")
    assert g.refs(repo.root, "refs/coduck/") == refs
    assert status(server, repo) == READY


def test_the_page_has_no_way_to_give_the_ready_signal(repo, coduck, server, note):
    open_early(repo, coduck, note)
    approve(server, repo)
    refs = g.refs(repo.root, "refs/coduck/")

    answers = [
        server.post(f"/api/reviews/{repo.name}/1/ready", {}).status,
        server.act(repo.name, 1, "direct", "ready").status,
        server.act(repo.name, 1, "scratch", "ready").status,
        server.act(repo.name, 1, "direct", "ready", thread="conversation").status,
    ]

    assert answers == [404, 400, 400, 400]
    assert g.refs(repo.root, "refs/coduck/") == refs
    assert server.drafts(repo.name, 1) == []
    assert status(server, repo) == APPROVED


def waiting(coduck, cwd, *named: str) -> list[str]:
    """The threads that show -u lists as waiting on the caller that the options before the command's name give."""
    return sorted(t["id"] for t in json.loads(coduck.ok(cwd, *named, "show", "-u", "-j").out)["threads"])


def test_a_message_without_the_mark_ends_neither_an_approval_nor_the_ready_signal(repo, coduck, server, note):
    open_early(repo, coduck, note)
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")

    def writes(step: str) -> dict:
        return {
            "the author replies": lambda: coduck.ok(repo.worktree, "reply", tid, note(f"It exits with 1, {step}.")),
            "the author starts a thread": lambda: coduck.ok(repo.worktree, "comment", "calc.py:13", note(f"Refuse an empty list, {step}?")),
            "the author resolves": lambda: coduck.ok(repo.worktree, "resolve", tid),
            "the author reopens": lambda: coduck.ok(repo.worktree, "reopen", tid),
            "a session replies for the reviewer": lambda: coduck.ok(repo.worktree, "-n", FORK, "reply", "-w", "conversation", note(f"As we agreed, {step}.")),
            "a session starts a thread for the reviewer": lambda: coduck.ok(repo.worktree, "-n", FORK, "comment", "-w", "calc.py:2", note(f"Why not sum, {step}?")),
            "the reviewer replies": lambda: server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body=f"I merged it, {step}."),
            "the reviewer starts a thread": lambda: server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=head, body=f"Why delta, {step}?"),
            "the reviewer resolves": lambda: server.act_ok(repo.name, 1, "direct", "resolve", thread=tid),
            "the reviewer reopens": lambda: server.act_ok(repo.name, 1, "direct", "reopen", thread=tid),
            "the reviewer posts all with Comment": lambda: server.post_all(repo.name, 1, "comment", f"One more thought, {step}.").expect_ok(),
        }

    found = {}
    approve(server, repo)
    for what, write in writes(APPROVED).items():
        write()
        found[(APPROVED, what)] = status(server, repo)
    said = coduck(repo.worktree, "ready")
    for what, write in writes(READY).items():
        write()
        found[(READY, what)] = status(server, repo)

    assert found == {(step, what): step for step in (APPROVED, READY) for what in writes(step)}
    assert (said.status, said.out, said.err) == (0, "review 1 is ready\n", "")
    assert events_of(repo, NEEDS_INPUT) == []


def test_a_message_with_the_mark_ends_an_approval_and_the_ready_signal(repo, coduck, server, note):
    open_early(repo, coduck, note)
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")

    def marks(step: str) -> dict:
        return {
            "the author replies with -i": lambda: coduck.ok(repo.worktree, "reply", "-i", tid, note(f"Which status, {step}?")),
            "the author starts a thread with -i": lambda: coduck.ok(repo.worktree, "comment", "-i", "calc.py:13", note(f"Refuse an empty list, {step}?")),
            "a session replies for the reviewer with -w -i": lambda: coduck.ok(repo.worktree, "-n", FORK, "reply", "-w", "-i", "conversation", note(f"One more thing, {step}.")),
            "a session starts a thread for the reviewer with -w -i": lambda: coduck.ok(repo.worktree, "-n", FORK, "comment", "-w", "-i", "calc.py:2", note(f"Why not sum, {step}?")),
            "the reviewer replies with the mark": lambda: server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body=f"Status 2, {step}.", needsInput=True),
            "the reviewer starts a thread with the mark": lambda: server.act_ok(repo.name, 1, "direct", "thread", anchor=server.anchor("notes.txt", "new", (4, 4), head), body=f"Why delta, {step}?", needsInput=True),
            "the reviewer posts all with Comment and the mark": lambda: server.post_all(repo.name, 1, "comment", f"Not yet, {step}.", needs_input=True).expect_ok(),
        }

    found, expected = {}, {}
    for step in (APPROVED, READY):
        for what, mark in marks(step).items():
            approve(server, repo)
            if step == READY:
                coduck.ok(repo.worktree, "ready")
            before = status(server, repo)
            mark()
            found[(step, what)] = (before, status(server, repo))
            expected[(step, what)] = (step, NEEDS_INPUT)

    assert found == expected
    assert len(events_of(repo, NEEDS_INPUT)) == len(found)


def test_the_mark_is_an_event_of_the_conversation_in_the_commit_of_its_message(repo, coduck, server, note):
    open_early(repo, coduck, note)
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    approve(server, repo)
    conversation = "threads/conversation.jsonl"

    def posted(write) -> tuple:
        before = version(repo)
        write()
        commit = g.commit_info(repo.root, "refs/coduck/1")
        events = g.read_review(repo.root, 1).threads["conversation"]
        made = {path for path in g.changed_paths(repo.root, "refs/coduck/1") if path != conversation}
        return commit.parents == [before], commit.message.split("\n")[0], len(made), {k: v for k, v in events[-1].items() if k != "at"}, events[-2]["type"]

    found = {
        "reply -i": posted(lambda: coduck.ok(repo.worktree, "-n", SESSION, "reply", "-i", tid, note("Which status do you want?"))),
        "comment -i": posted(lambda: coduck.ok(repo.worktree, "-n", SESSION, "comment", "-i", "calc.py:13", note("Refuse an empty list?"))),
        "reply -w -i": posted(lambda: coduck.ok(repo.worktree, "-n", FORK, "reply", "-w", "-i", "conversation", note("Not yet, as we agreed."))),
        "comment -w -i": posted(lambda: coduck.ok(repo.worktree, "-n", FORK, "comment", "-w", "-i", "calc.py:2", note("Why not sum?"))),
        "a reply in the page": posted(lambda: server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body="Status 2.", needsInput=True)),
        "a thread in the page": posted(lambda: server.act_ok(repo.name, 1, "direct", "thread", anchor=server.anchor("notes.txt", "new", (4, 4), head), body="Why delta?", needsInput=True)),
        "a Post all": posted(lambda: server.post_all(repo.name, 1, "comment", "Not yet.", needs_input=True).expect_ok()),
    }
    by_the_session = {"type": NEEDS_INPUT, "author": SESSION, "role": "agent"}
    through_the_fork = {"type": NEEDS_INPUT, "author": REVIEWER, "role": "reviewer", "through": FORK}
    by_the_reviewer = {"type": NEEDS_INPUT, "author": REVIEWER, "role": "reviewer"}

    assert found == {
        "reply -i": (True, f"reply by {SESSION}", 1, by_the_session, "verdict"),
        "comment -i": (True, f"comment by {SESSION}", 1, by_the_session, NEEDS_INPUT),
        "reply -w -i": (True, f"reply by {REVIEWER}", 0, through_the_fork, "message"),
        "comment -w -i": (True, f"comment by {REVIEWER}", 1, through_the_fork, NEEDS_INPUT),
        "a reply in the page": (True, f"reply by {REVIEWER}", 1, by_the_reviewer, NEEDS_INPUT),
        "a thread in the page": (True, f"thread by {REVIEWER}", 1, by_the_reviewer, NEEDS_INPUT),
        "a Post all": (True, f"post by {REVIEWER}", 0, by_the_reviewer, "verdict"),
    }
    assert g.read_review(repo.root, 1).threads[tid][-1] | {"at": ""} == {"type": "message", "author": REVIEWER, "role": "reviewer", "at": "", "body": "Status 2."}
    assert g.read_review(repo.root, 1).threads["conversation"][-2] | {"at": ""} == {"type": "verdict", "author": REVIEWER, "role": "reviewer", "at": "", "verdict": "comment", "summary": "Not yet."}


def test_show_and_wait_say_who_marked_the_review(repo, coduck, server, note):
    open_early(repo, coduck, note)
    approve(server, repo)
    before = version(repo)
    waiting_author = coduck.spawn(repo.worktree, "-n", SESSION, "wait", "-s", before, "-t", "30")

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Not yet.", needsInput=True)
    coduck.ok(repo.worktree, "-n", FORK, "reply", "-w", "-i", "conversation", note("Not yet, as we agreed."))
    marks = events_of(repo, NEEDS_INPUT)
    woke = coduck.finish(waiting_author, timeout=20)
    shown = coduck.ok(repo.worktree, "show").out
    as_json = json.loads(coduck.ok(repo.worktree, "show", "-j").out)
    (conversation,) = [t for t in as_json["threads"] if t["id"] == "conversation"]

    lines = [f"  {REVIEWER} marked the review as needing input at {marks[0]['at']}", f"  {REVIEWER} (through {FORK}) marked the review as needing input at {marks[1]['at']}"]
    assert woke.status == 0, woke.err
    assert f"  {lines[0]}" in woke.out.splitlines()
    assert [line in shown.splitlines() for line in lines] == [True, True]
    assert [e for e in conversation["events"] if e["type"] == NEEDS_INPUT] == marks
    assert as_json["status"] == NEEDS_INPUT


def test_the_mark_is_no_ones_word(repo, coduck, server, note):
    open_early(repo, coduck, note)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Look at the guide first.")

    coduck.ok(repo.worktree, "-n", SESSION, "reply", "-i", tid, note("Which status do you want?"))
    after_the_authors_mark = waiting(coduck, repo.worktree, "-n", SESSION)
    coduck.ok(repo.worktree, "-n", SESSION, "reply", "conversation", note("Seen the guide."))
    server.act_ok(repo.name, 1, "direct", "reply", thread=tid, body="Status 2.", needsInput=True)
    after_the_reviewers_mark = waiting(coduck, repo.worktree, "-n", SESSION)

    assert after_the_authors_mark == ["conversation"]
    assert after_the_reviewers_mark == [tid]


def test_ready_is_refused_after_the_mark_until_a_new_approval(repo, coduck, server, note):
    open_early(repo, coduck, note)
    marks = {
        "the reviewer's": lambda: server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Not yet.", needsInput=True),
        "the author's": lambda: coduck.ok(repo.worktree, "reply", "-i", "conversation", note("A check failed upstream: the fix is the next commit.")),
        "the reviewer's through a session": lambda: coduck.ok(repo.worktree, "-n", FORK, "reply", "-w", "-i", "conversation", note("Not yet, as we agreed.")),
    }
    refused_as = (1, "", f"coduck: review 1 needs input; {NEEDS_INPUT_REFUSAL}\n")

    found = {}
    for what, mark in marks.items():
        approve(server, repo)
        coduck.ok(repo.worktree, "ready")
        mark()
        before = version(repo)
        refused = coduck(repo.worktree, "ready")
        wrote_nothing = version(repo) == before
        coduck.ok(repo.worktree, "reply", "conversation", note("The fix is in."))
        after_a_plain_message = coduck(repo.worktree, "ready")
        approve(server, repo)
        said = coduck(repo.worktree, "ready")
        found[what] = ((refused.status, refused.out, refused.err), wrote_nothing, (after_a_plain_message.status, after_a_plain_message.out, after_a_plain_message.err), (said.status, said.out), status(server, repo))

    assert found == dict.fromkeys(marks, (refused_as, True, refused_as, (0, "review 1 is ready\n"), READY))


def test_the_mark_is_taken_on_any_open_review_and_refused_on_a_finished_one(repo, coduck, server, note):
    open_early(repo, coduck, note)
    finished = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    coduck.ok(finished, "open", note("# Add second\n"))
    server.done(repo.name, 2).expect_ok()

    coduck.ok(repo.worktree, "reply", "-i", "conversation", note("A question before you look: is the guide the place?"))
    marked = status(server, repo), [(e["author"], e["role"]) for e in events_of(repo, NEEDS_INPUT)]
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="It is.", needsInput=True)
    marked_again = status(server, repo), len(events_of(repo, NEEDS_INPUT))
    approve(server, repo)
    approved = status(server, repo)
    refs = g.refs(repo.root, "refs/coduck/")
    refused = [coduck(finished, "reply", "-r", "2", "-i", "conversation", note("Landed?")), coduck(finished, "-n", FORK, "reply", "-r", "2", "-w", "-i", "conversation", note("Landed, as we agreed?"))]
    answer = server.act(repo.name, 2, "direct", "reply", thread="conversation", body="Landed?", needsInput=True)

    assert marked == (NEEDS_INPUT, [(AGENT, "agent")])
    assert marked_again == (NEEDS_INPUT, 2)
    assert approved == APPROVED
    assert [(r.status, r.out, r.err) for r in refused] == [(1, "", f"coduck: {MARK_REFUSAL}\n")] * 2
    assert (answer.status, answer.json["error"]) == (409, MARK_REFUSAL)
    assert g.refs(repo.root, "refs/coduck/") == refs


def test_the_page_marks_only_a_message_that_posts_at_once(repo, coduck, server, note):
    open_early(repo, coduck, note)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    approve(server, repo)
    refs = g.refs(repo.root, "refs/coduck/")
    post = f"/api/reviews/{repo.name}/1/post"

    answers = {
        "a drafted reply": server.act(repo.name, 1, "scratch", "reply", thread="conversation", body="Later.", needsInput=True),
        "a resolve": server.act(repo.name, 1, "direct", "resolve", thread=tid, needsInput=True),
        "a description": server.act(repo.name, 1, "direct", "describe", text=g.DESCRIPTION + "\nShorter.\n", needsInput=True),
        "a mark that is no true or false": server.act(repo.name, 1, "direct", "reply", thread="conversation", body="Later.", needsInput="yes"),
        "an approval": server.post(post, {"verdict": "approve", "needsInput": True}),
        "a Post all mark that is no true or false": server.post(post, {"verdict": "comment", "summary": "Later.", "needsInput": 1}),
        "a mark in Post all with no message": server.post(post, {"verdict": "comment", "needsInput": True}),
        "a mark in Post all with a blank summary": server.post(post, {"verdict": "comment", "summary": " \n", "needsInput": True}),
    }

    assert {what: a.status for what, a in answers.items()} == dict.fromkeys(answers, 400)
    assert g.refs(repo.root, "refs/coduck/") == refs
    assert server.drafts(repo.name, 1) == []

    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="No mark.", needsInput=False)
    server.post(post, {"verdict": "comment", "summary": "No mark either.", "needsInput": False}).expect_ok()

    assert (status(server, repo), events_of(repo, NEEDS_INPUT)) == (APPROVED, [])


def test_a_history_whose_verdicts_and_posts_do_not_pair_up_needs_input(repo, coduck, server, note, tmp_path):
    open_early(repo, coduck, note)
    fewer = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    g.restamp(fewer, int(time.time()) - HOUR)
    coduck.ok(fewer, "open", note("# Add second\n"))
    other = g.make_repo(tmp_path / "others", "other")
    coduck.ok(other.worktree, "open", note("# Change the other repo\n"))
    for number in (1, 2):
        approve(server, repo, number)
    server.post_all("other", 1, "approve").expect_ok()
    events = g.read_review(repo.root, 1).threads["conversation"]
    # By other hands: in review 1 one approving verdict more than the reviewer's Post all commits, in review 2 one
    # such commit more than their verdicts.
    g.rewrite_files(repo.root, 1, {"threads/conversation.jsonl": "".join(json.dumps(e) + "\n" for e in [*events, events[-1]])})
    g.rewrite_files(repo.root, 2, {}, message=f"post by {REVIEWER}\n\nRole: reviewer\n")

    listing = server.reviews()
    refused = {1: coduck(repo.worktree, "ready"), 2: coduck(fewer, "ready")}

    assert [(r["repo"], r["number"], r["status"]) for r in listing["reviews"]] == [(repo.name, 1, NEEDS_INPUT), (repo.name, 2, NEEDS_INPUT), ("other", 1, APPROVED)]
    assert [server.review(repo.name, n)["status"] for n in (1, 2)] == [NEEDS_INPUT, NEEDS_INPUT]
    assert [coduck.ok(path, "show").out.splitlines()[1].split(", ")[1:3] for path in (repo.worktree, fewer)] == [["open", NEEDS_INPUT]] * 2
    assert {n: (r.status, r.err) for n, r in refused.items()} == {n: (1, f"coduck: review {n} needs input; {NEEDS_INPUT_REFUSAL}\n") for n in (1, 2)}
