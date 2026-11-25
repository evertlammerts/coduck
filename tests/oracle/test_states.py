"""Rules 50 to 52: the state of an open review, what is new for the reviewer since their last write, and the ready
signal of the author's side."""

import json
import time
from datetime import UTC, datetime

import gitfixtures as g
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER, git_config, side_trailers

TROUBLESHOOTING = (21, 22)
HOUR = 3600
NEEDS_INPUT, APPROVED, READY = "needs-input", "approved", "ready"
SESSION = "states-worker"
SUGGESTION = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"
NEEDS_INPUT_REFUSAL = "the ready signal is given on an approved review, with no change since the approval"


def open_early(repo, redline, note, *options: str) -> None:
    """Opens the review of the fixture's branch after making its one commit an hour old, so that no branch commit is
    at or after a write of the reviewer's unless the test makes one."""
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    redline.ok(repo.worktree, "open", *options, note(g.DESCRIPTION))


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
    return g.committer_time(repo.root, f"refs/redline/{number}")


def version(repo, number: int = 1) -> str:
    return g.commit_of(repo.root, f"refs/redline/{number}")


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


def test_a_review_needs_input_until_it_is_approved(repo, redline, server, note):
    open_early(repo, redline, note)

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
    assert approved == approved_again == APPROVED
    assert commented_again == NEEDS_INPUT
    assert done is None


def test_a_change_ends_an_approval(repo, redline, server, note):
    open_early(repo, redline, note)
    g.create_branch(repo.root, "stable", "main")
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    descriptions = iter(f"{g.DESCRIPTION}\nParagraph {n}.\n" for n in range(1, 10))

    def branch_commit() -> None:
        g.wait_past(acted(repo))
        g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")

    changes = {
        ("author", "a reply"): (None, lambda: redline.ok(repo.worktree, "reply", "conversation", note("Pushed upstream."))),
        ("author", "a new thread"): (None, lambda: redline.ok(repo.worktree, "comment", "calc.py:13", note("Refuse an empty list?"))),
        ("author", "a reopen"): (lambda: server.act_ok(repo.name, 1, "direct", "resolve", thread=tid), lambda: redline.ok(repo.worktree, "reopen", tid)),
        ("author", "a new description"): (None, lambda: redline.ok(repo.worktree, "describe", note(next(descriptions)))),
        ("author", "a new base"): (None, lambda: redline.ok(repo.worktree, "base", "stable")),
        ("reviewer", "a reply"): (None, lambda: server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="One more thought.")),
        ("reviewer", "a new thread"): (None, lambda: server.new_thread(repo.name, 1, path="notes.txt", side="new", lines=(4, 4), commit=g.head(repo.worktree), body="Why delta?")),
        ("reviewer", "a reopen"): (lambda: redline.ok(repo.worktree, "resolve", tid), lambda: server.act_ok(repo.name, 1, "direct", "reopen", thread=tid)),
        ("reviewer", "a new description"): (None, lambda: server.act_ok(repo.name, 1, "direct", "describe", text=next(descriptions))),
        ("reviewer", "a new base"): (None, lambda: server.post(f"/api/reviews/{repo.name}/1/base", {"base": "main"}).expect_ok()),
        ("author", "a branch commit"): (None, branch_commit),
    }

    approved, ended = {}, {}
    for what, (setup, change) in changes.items():
        if setup is not None:
            setup()
        approve(server, repo)
        approved[what] = status(server, repo)
        change()
        ended[what] = status(server, repo)

    assert approved == dict.fromkeys(changes, APPROVED)
    assert ended == dict.fromkeys(changes, NEEDS_INPUT)

    last = approve(server, repo)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file", when=last + 5)
    after_a_base_commit = status(server, repo)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note", when=last - 5)
    after_a_commit_dated_before = status(server, repo)

    assert after_a_base_commit == APPROVED
    assert after_a_commit_dated_before == NEEDS_INPUT


def test_another_head_of_the_branch_ends_an_approval(repo, redline, server, note):
    open_early(repo, redline, note)
    an_hour_ago = int(time.time()) - HOUR
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=an_hour_ago)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file", when=an_hour_ago)
    refused_as = (1, f"redline: review 1 needs input; {NEEDS_INPUT_REFUSAL}\n")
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
        refused = redline(repo.root, "ready", "-r", "1")
        found[what] = (approved, status(server, repo), new(server, repo), (refused.status, refused.err))
        expected[what] = (APPROVED, NEEDS_INPUT, (["commits"], second(approved_at)), refused_as)

    assert found == expected
    assert dated_before == {"a reset": True, "a rebase that keeps its committer times": True}


def test_an_approval_holds_only_for_a_head_it_recorded(repo, redline, server, note):
    open_early(repo, redline, note)
    feature = g.head(repo.worktree)
    second_branch = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    g.restamp(second_branch, int(time.time()) - HOUR)
    redline.ok(second_branch, "open", note("# Add second\n"))
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    approved_at = {number: approve(server, repo, number) for number in (1, 2)}
    g.as_format_1(repo.root, 2, heads=False)
    redline.ok(repo.root, "migrate")

    assert not [line for line in g.trailers(repo.root, "refs/redline/1") if line.startswith("Head: ")]

    def seen(number: int) -> tuple:
        refused = redline(repo.root, "ready", "-r", str(number))
        return status(server, repo, number), new(server, repo, number), (refused.status, refused.err)

    found = {"approved while the branch was gone, and it still is": seen(1)}
    g.create_branch(repo.root, "feature", feature)
    found["approved while the branch was gone, and it is back"] = seen(1)
    found["migrated without heads, with the branch"] = seen(2)
    g.detach(second_branch)
    g.delete_branch(repo.root, "second")
    found["migrated without heads, with the branch gone"] = seen(2)

    def refused_as(number: int) -> tuple:
        return 1, f"redline: review {number} needs input; {NEEDS_INPUT_REFUSAL}\n"

    assert found == {
        "approved while the branch was gone, and it still is": (NEEDS_INPUT, ([], None), refused_as(1)),
        "approved while the branch was gone, and it is back": (NEEDS_INPUT, (["commits"], second(approved_at[1])), refused_as(1)),
        "migrated without heads, with the branch": (NEEDS_INPUT, (["commits"], second(approved_at[2])), refused_as(2)),
        "migrated without heads, with the branch gone": (NEEDS_INPUT, ([], None), refused_as(2)),
    }


def test_what_is_no_change_keeps_an_approval(repo, redline, server, note):
    open_early(repo, redline, note)
    head = g.head(repo.worktree)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=SUGGESTION)
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Refuse an empty list?"))
    question = g.read_review(repo.root, 1).thread_with("Refuse an empty list?")
    server.act_ok(repo.name, 1, "scratch", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    approve(server, repo)

    def withdraw() -> None:
        (pending,) = [e["id"] for e in server.review(repo.name, 1)["edits"] if e["state"] == "pending" and e["path"] == "calc.py"]
        server.act_ok(repo.name, 1, "direct", "withdraw", edit=pending)

    def migrate() -> None:
        g.as_format_1(repo.root, 1)
        redline.ok(repo.worktree, "migrate")

    steps = {
        "the reviewer applies a suggestion": lambda: server.act_ok(repo.name, 1, "direct", "apply", thread=tid, message=0),
        "the reviewer edits a file": lambda: server.act_ok(repo.name, 1, "direct", "edit", path="calc.py", commit=head, text=g.CALC_ON_BRANCH.replace("return a + b", "return b + a")),
        "the reviewer withdraws an edit": withdraw,
        "the reviewer resolves a thread": lambda: server.act_ok(repo.name, 1, "direct", "resolve", thread=tid),
        "the author resolves a thread": lambda: redline.ok(repo.worktree, "resolve", question),
        "the reviewer changes the project": lambda: server.post(f"/api/reviews/{repo.name}/1/project", {"project": "redline-states"}).expect_ok(),
        "the author changes the project": lambda: redline.ok(repo.worktree, "project", "other-effort"),
        "the reviewer drafts a reply": lambda: server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A draft."),
        "the author takes the edits in": lambda: redline.ok(repo.worktree, "pull"),
        "a migration": migrate,
    }

    kept = {}
    for what, step in steps.items():
        step()
        kept[what] = status(server, repo)

    assert kept == dict.fromkeys(steps, APPROVED)
    assert [e["state"] for e in g.read_review(repo.root, 1).edits.values()].count("taken") == 2
    assert g.read_review(repo.root, 1).review["format"] == 3


def test_an_approval_with_edits_bounces_back_when_they_are_committed(repo, redline, server, note):
    open_early(repo, redline, note)
    server.act_ok(repo.name, 1, "scratch", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    approved_at = approve(server, repo)

    with_a_pending_edit = status(server, repo), new(server, repo)
    redline.ok(repo.worktree, "pull")
    pulled = status(server, repo), new(server, repo)
    g.wait_past(approved_at)
    g.commit_staged(repo.worktree, f"[{REVIEWER}] Add a fifth note")
    committed_at = g.committer_time(repo.root, "feature")
    committed = status(server, repo), new(server, repo)

    assert with_a_pending_edit == pulled == (APPROVED, ([], None))
    assert committed == (NEEDS_INPUT, (["commits"], second(committed_at)))


def test_ready_needs_an_approval_and_ends_with_it(repo, redline, server, note):
    open_early(repo, redline, note)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    approve(server, repo)

    redline.ok(repo.worktree, "ready")
    ready = status(server, repo)
    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    redline.ok(repo.worktree, "project", "redline-states")
    after_no_change = status(server, repo)
    redline.ok(repo.worktree, "reply", "conversation", note("A check failed upstream: the fix is the next commit."))
    after_a_change = status(server, repo)
    approve(server, repo)
    approved_again = status(server, repo)
    redline.ok(repo.worktree, "ready")
    ready_again = status(server, repo)
    server.post_all(repo.name, 1, "comment", "One more thing.").expect_ok()
    after_a_comment = status(server, repo)
    g.wait_past(approve(server, repo))
    redline.ok(repo.worktree, "ready")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    after_a_commit = status(server, repo)

    assert ready == after_no_change == ready_again == READY
    assert approved_again == APPROVED
    assert after_a_change == after_a_comment == after_a_commit == NEEDS_INPUT
    assert len(events_of(repo, "ready")) == 3


def test_a_review_is_new_for_the_reviewer_since_their_last_write(repo, redline, server, note):
    open_early(repo, redline, note)
    opened = datetime.fromisoformat(g.read_review(repo.root, 1).review["opened"])
    g.create_branch(repo.root, "stable", "main")
    redline.ok(repo.worktree, "reply", "conversation", note("Ready for a look."))
    server.post(f"/api/reviews/{repo.name}/1/project", {"project": "redline-states"}).expect_ok()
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

    redline.ok(repo.worktree, "ready")
    said_ready = acted(repo)
    ready = new(server, repo)
    drafted = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    ready_with_a_draft = new(server, repo)
    server.delete(f"/api/reviews/{repo.name}/1/drafts/{drafted['id']}").expect_ok()

    assert ready == (["ready"], second(said_ready))
    assert ready_with_a_draft == (["ready", "drafts"], second(said_ready))

    redline.ok(repo.worktree, "describe", note(g.DESCRIPTION + "\nOne more paragraph.\n"))
    described_at = acted(repo)
    updated = new(server, repo)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=last - 5)
    committed_before = new(server, repo)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note", when=last)
    committed = new(server, repo)
    redline.ok(repo.worktree, "reply", "conversation", note("A check failed upstream, so the notes came in."))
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
    redline.ok(repo.worktree, "base", "stable")
    based_at = acted(repo)
    based = new(server, repo)
    redline.ok(repo.worktree, "comment", "calc.py:13", note("Refuse an empty list?"))
    asked = new(server, repo)

    assert seen == ([], None)
    assert based == (["updated"], second(based_at))
    assert asked == (["messages", "updated"], second(based_at))


def test_the_ready_reason_lasts_until_the_authors_next_write(repo, redline, server, note):
    open_early(repo, redline, note)
    approve(server, repo)
    redline.ok(repo.worktree, "ready")
    said_ready = acted(repo)

    ready = status(server, repo), new(server, repo)
    server.post(f"/api/reviews/{repo.name}/1/notes", {"text": "Waits for review demo/2."}).expect_ok()
    after_the_reviewers_note = status(server, repo), new(server, repo)
    redline.ok(repo.worktree, "note", note("Pull request owner/demo#7."))
    after_the_authors_note = status(server, repo), new(server, repo)

    assert ready == after_the_reviewers_note == (READY, (["ready"], second(said_ready)))
    assert after_the_authors_note == (READY, ([], None))

    approve(server, repo)
    redline.ok(repo.worktree, "ready")
    redline.ok(repo.worktree, "project", "redline-states")

    assert (status(server, repo), new(server, repo)) == (READY, ([], None))


def test_a_post_all_under_another_name_in_a_migrated_review_is_the_authors(repo, redline, start_server, server, note):
    open_early(repo, redline, note)
    second_branch = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    g.restamp(second_branch, int(time.time()) - HOUR)
    redline.ok(second_branch, "open", note("# Add second\n"))
    # Bea's Post all, made before writes recorded their side, reads as the author's once the migration pins the reviewer.
    bea = start_server(git_config({WEBUSER: "Bea", CLIUSER: AGENT}))
    for number in (1, 2):
        approve(server, repo, number)
    redline.ok(repo.worktree, "reply", "conversation", note("One more change after all."))
    for number in (1, 2):
        g.wait_past(acted(repo, number))
        bea.act_ok(repo.name, number, "scratch", "reply", thread="conversation", body="Bea had a thought.")
        bea.post_all(repo.name, number, "comment").expect_ok()
    posted_at = acted(repo, 2)
    for number in (1, 2):
        g.as_format_1(repo.root, number)
    redline.ok(repo.worktree, "migrate")

    assert [status(server, repo, n) for n in (1, 2)] == [NEEDS_INPUT, NEEDS_INPUT]
    assert new(server, repo, 1)[0] == ["messages"]
    assert new(server, repo, 2) == (["messages"], second(posted_at))


def test_show_says_the_state_of_the_review(repo, redline, server, note):
    open_early(repo, redline, note)

    shown = [redline.ok(repo.worktree, "show").out.splitlines()[1]]
    approve(server, repo)
    shown.append(redline.ok(repo.worktree, "show").out.splitlines()[1])
    redline.ok(repo.worktree, "ready")
    shown.append(redline.ok(repo.worktree, "show").out.splitlines()[1])
    as_json = json.loads(redline.ok(repo.worktree, "show", "-j").out)
    server.done(repo.name, 1).expect_ok()
    done = redline.ok(repo.worktree, "show", "-r", "1").out.splitlines()[1]

    assert [line.split(", ")[1:3] for line in shown] == [["open", NEEDS_INPUT], ["open", APPROVED], ["open", READY]]
    assert as_json["status"] == READY
    assert done.split(", ")[1:3] == ["done", f"opened by {AGENT} at {g.read_review(repo.root, 1).review['opened']}"]


def test_an_open_thread_answered_before_the_reviewers_last_write_is_not_new(repo, redline, server, note):
    open_early(repo, redline, note)
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    redline.ok(repo.worktree, "reply", tid, note("It exits with 1."))
    answered_at = acted(repo)
    answered = new(server, repo)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Looking at the rest first.")
    written_elsewhere = new(server, repo)

    assert answered == (["messages"], second(answered_at))
    assert written_elsewhere == ([], None)
    assert server.thread(repo.name, 1, tid)["state"] == "open"
    assert server.thread(repo.name, 1, tid)["events"][-1]["role"] == "agent"

    server.act_ok(repo.name, 1, "direct", "resolve", thread=tid)
    redline.ok(repo.worktree, "reply", tid, note("One more word on a resolved thread."))
    on_a_resolved_thread = new(server, repo)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Thanks.")
    redline.ok(repo.worktree, "reopen", tid)
    reopened_at = acted(repo)
    reopened = new(server, repo)

    assert on_a_resolved_thread[0] == ["messages"]
    assert reopened == (["messages"], second(reopened_at))


def test_any_write_of_the_reviewer_takes_the_mark_away(repo, redline, server, note):
    open_early(repo, redline, note)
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
        redline.ok(repo.worktree, "reply", "conversation", note(f"Before {what}."))
        marked[what] = new(server, repo)[0]
        write()
        cleared[what] = new(server, repo)

    assert marked == {what: ["messages"] for what in writes}
    assert cleared == dict.fromkeys(writes, ([], None))

    redline.ok(repo.worktree, "reply", "conversation", note("Before a project change."))
    server.post(f"/api/reviews/{repo.name}/1/project", {"project": "redline-states"}).expect_ok()
    after_a_project_change = new(server, repo)[0]
    drafted = server.act_ok(repo.name, 1, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    with_a_draft = new(server, repo)[0]
    server.delete(f"/api/reviews/{repo.name}/1/drafts/{drafted['id']}").expect_ok()
    server.done(repo.name, 1).expect_ok()
    done = listed(server, repo)

    assert after_a_project_change == ["messages"]
    assert with_a_draft == ["messages", "drafts"]
    assert (done["status"], done["new"], done["newSince"]) == (None, [], None)


def test_drafts_are_new_since_the_oldest_draft(repo, redline, server, note):
    open_early(repo, redline, note)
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


def test_listing_carries_status_and_new(repo, redline, server, note):
    open_early(repo, redline, note)
    second_branch = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(second_branch, "open", note("# Add second\n"))
    server.done(repo.name, 2).expect_ok()
    gone = ("turn", "reasons", "waitingSince", "approved")

    entries = [listed(server, repo, n) for n in (1, 2)]
    views = [server.review(repo.name, n) for n in (1, 2)]

    assert [(e["status"], e["new"], e["newSince"]) for e in entries] == [(NEEDS_INPUT, ["unreviewed"], entries[0]["opened"]), (None, [], None)]
    assert [v["status"] for v in views] == [NEEDS_INPUT, None]
    assert [field for e in entries for field in gone if field in e] == []
    assert [field for v in views for field in gone if field in v] == []


def test_list_prints_the_state_of_each_open_review(repo, redline, server, note, tmp_path):
    open_early(repo, redline, note)
    for number, name in ((2, "approved"), (3, "ready"), (4, "done")):
        path = g.branch_worktree(repo, name, {f"{name}.txt": f"{name}\n"}, f"Add {name}")
        g.restamp(path, int(time.time()) - HOUR)
        redline.ok(path, "open", note(f"# Add {name}\n"))
        approve(server, repo, number)
        if name == "ready":
            redline.ok(path, "ready")
    server.done(repo.name, 4).expect_ok()

    printed = redline.ok(tmp_path, "list").out.splitlines()

    assert {line.split()[0]: line.split()[1] for line in printed} == {f"{repo.name}/1": NEEDS_INPUT, f"{repo.name}/2": APPROVED, f"{repo.name}/3": READY}


def test_ready_is_refused_unless_approved(repo, redline, server, note):
    open_early(repo, redline, note)
    finished = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(finished, "open", note("# Add second\n"))
    approve(server, repo, 2)
    server.done(repo.name, 2).expect_ok()
    needs_input = f"redline: review 1 needs input; {NEEDS_INPUT_REFUSAL}\n"

    unreviewed = redline(repo.worktree, "ready")
    server.post_all(repo.name, 1, "comment", "A first look.").expect_ok()
    commented = redline(repo.worktree, "ready")
    approve(server, repo)
    redline.ok(repo.worktree, "reply", "conversation", note("One more change after all."))
    before = version(repo)
    changed = redline(repo.worktree, "ready")
    done = redline(finished, "ready", "-r", "2")

    assert [(r.status, r.out, r.err) for r in (unreviewed, commented, changed)] == [(1, "", needs_input)] * 3
    assert (done.status, done.out, done.err) == (1, "", "redline: the review is done and takes only messages, notes and a change of project now\n")
    assert version(repo) == before
    assert [events_of(repo, "ready", n) for n in (1, 2)] == [[], []]


def test_ready_records_one_event_and_one_commit(repo, redline, server, note):
    open_early(repo, redline, note)
    approve(server, repo)
    before = version(repo)
    waiting = redline.spawn(repo.worktree, "wait", "-s", before, "-t", "30")

    said = redline(repo.worktree, "-n", SESSION, "ready")

    assert (said.status, said.out, said.err) == (0, "review 1 is ready\n", "")
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", "feature")
    commit = g.commit_info(repo.root, "refs/redline/1")
    assert (commit.parents, commit.author_name, commit.message) == ([before], SESSION, f"ready by {SESSION}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("agent")))
    assert g.changed_paths(repo.root, "refs/redline/1") == {"threads/conversation.jsonl"}
    (signal,) = events_of(repo, "ready")
    assert g.read_review(repo.root, 1).threads["conversation"][-1] == signal
    assert {k: v for k, v in signal.items() if k != "at"} == {"type": "ready", "author": SESSION, "role": "agent"}
    assert abs(datetime.fromisoformat(signal["at"]).timestamp() - acted(repo)) <= 1
    woke = redline.finish(waiting, timeout=20)
    assert woke.status == 0, woke.err
    assert f"{SESSION} gave the ready signal at {signal['at']}" in woke.out
    assert f"{SESSION} gave the ready signal at {signal['at']}" in redline.ok(repo.worktree, "show").out
    assert AGENT not in [e["author"] for e in events_of(repo, "ready")]


def test_ready_twice_changes_nothing(repo, redline, server, note):
    open_early(repo, redline, note)
    approve(server, repo)
    redline.ok(repo.worktree, "ready")
    refs = g.refs(repo.root, "refs/redline/")

    again = redline(repo.worktree, "ready")

    assert (again.status, again.out, again.err) == (0, "review 1 is ready\n", "")
    assert g.refs(repo.root, "refs/redline/") == refs
    assert status(server, repo) == READY


def test_the_page_has_no_way_to_give_the_ready_signal(repo, redline, server, note):
    open_early(repo, redline, note)
    approve(server, repo)
    refs = g.refs(repo.root, "refs/redline/")

    answers = [
        server.post(f"/api/reviews/{repo.name}/1/ready", {}).status,
        server.act(repo.name, 1, "direct", "ready").status,
        server.act(repo.name, 1, "scratch", "ready").status,
        server.act(repo.name, 1, "direct", "ready", thread="conversation").status,
    ]

    assert answers == [404, 400, 400, 400]
    assert g.refs(repo.root, "refs/redline/") == refs
    assert server.drafts(repo.name, 1) == []
    assert status(server, repo) == APPROVED
