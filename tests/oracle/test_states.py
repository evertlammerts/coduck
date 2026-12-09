"""Rules 50 to 52 and 85: the state of an open review, what is new for the reviewer since their last write, the ready
signal of the author's side, and the mark needs input that a message can carry."""

import json
import time
from datetime import UTC, datetime

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from coduck import issues
from conftest import AGENT, CLIUSER, REVIEWER, WEBUSER, git_config, side_trailers

TROUBLESHOOTING = (21, 22)
HOUR = 3600
NEEDS_INPUT, APPROVED, READY = "needs-input", "approved", "ready"
SESSION = "states-worker"
FORK = "states-fork"
MARK_REFUSAL = "the review is done, so a message to it cannot mark it as needing input; a message without the mark is taken"
SUGGESTION = "Shorter:\n\n```suggestion\nIt says why and exits with status 1.\n```"
NEEDS_INPUT_REFUSAL = "the ready signal is given on a review that is approved, and refused on any other"


def open_early(repo, coduck, note, *options: str) -> str:
    """Opens the review of the fixture's branch after making its one commit an hour old, so that no branch commit is
    at or after a write of the reviewer's unless the test makes one, and answers its name."""
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    return coduck.opened(coduck(repo.worktree, "review", "new", *options, note(g.DESCRIPTION)))


def migrated(repo, number: int, title: str) -> str:
    """The name of a review of the store with the title once a migration brought it back as review number of the
    repo."""
    return issues.name_for(f"{repo.name}{number}", title)


def status(server, name: str) -> str | None:
    """The state of the review, on which the listing and the review view agree."""
    entry, view = server.entry(name)["status"], server.review(name)["status"]
    assert entry == view, (entry, view)
    return entry


def new(server, name: str) -> tuple[list[str], datetime | None]:
    """What is new for the reviewer, and since when."""
    entry = server.entry(name)
    return entry["new"], None if entry["newSince"] is None else datetime.fromisoformat(entry["newSince"])


def acted(store, name: str) -> int:
    """The committer time of the review ref's newest commit."""
    return g.committer_time(store, g.review_ref(name))


def version(store, name: str) -> str:
    return g.commit_of(store, g.review_ref(name))


def second(when: int) -> datetime:
    return datetime.fromtimestamp(when, UTC)


def approve(server, store, name: str) -> int:
    """Approves the review with a Post all, and says when its commit was written."""
    server.post_all(name, "approve").expect_ok()
    return acted(store, name)


def events_of(store, name: str, kind: str) -> list[dict]:
    return [e for e in g.read_review(store, name).threads.get("conversation", []) if e["type"] == kind]


def lines(items: list[str]) -> str:
    return "".join(f"{item}\n" for item in items)


def test_a_review_needs_input_until_it_is_approved(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)

    opened = status(server, name)
    server.post_all(name, "comment", "A first look.").expect_ok()
    commented = status(server, name)
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft, which is no write.")
    drafted = status(server, name)
    server.post_all(name, "approve", "Fine.").expect_ok()
    approved = status(server, name)
    server.post_all(name, "comment", "One more thing.").expect_ok()
    commented_again = status(server, name)
    server.post_all(name, "approve").expect_ok()
    approved_again = status(server, name)
    server.done(name).expect_ok()
    done = status(server, name)

    assert [opened, commented, drafted] == [NEEDS_INPUT] * 3
    assert events_of(store, name, "message")[-1]["body"] == "A draft, which is no write."
    assert approved == commented_again == approved_again == APPROVED
    assert done is None


def test_a_change_ends_an_approval(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    g.create_branch(repo.root, "stable", "main")
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    descriptions = iter(f"{g.DESCRIPTION}\nParagraph {n}.\n" for n in range(1, 20))

    def branch_commit() -> None:
        g.wait_past(acted(store, name))
        g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
        st.record_head(server, name).expect_ok()

    def described_in_post_all() -> None:
        server.act_ok(name, "scratch", "describe", text=next(descriptions))
        server.post_all(name, "comment").expect_ok()

    def described_and_back(side: str) -> None:
        kept = g.read_review(store, name).description
        assert kept is not None
        if side == "author":
            coduck.ok(repo.worktree, "review", "text", note(next(descriptions)))
            coduck.ok(repo.worktree, "review", "text", note(kept))
        else:
            server.act_ok(name, "direct", "describe", text=next(descriptions))
            server.act_ok(name, "scratch", "describe", text=kept)
            server.post_all(name, "comment").expect_ok()

    changes = {
        ("author", "a reply"): (None, lambda: coduck.ok(repo.worktree, "review", "reply", "conversation", note("Pushed upstream."))),
        ("author", "a new thread"): (None, lambda: coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Refuse an empty list?"))),
        ("author", "a reopen"): (lambda: server.act_ok(name, "direct", "resolve", thread=tid), lambda: coduck.ok(repo.worktree, "review", "reopen", tid)),
        ("author", "a new description"): (None, lambda: coduck.ok(repo.worktree, "review", "text", note(next(descriptions)))),
        ("author", "a new description after the ready signal"): (None, lambda: coduck.ok(repo.worktree, "review", "text", note(next(descriptions)))),
        ("author", "a description changed and changed back"): (None, lambda: described_and_back("author")),
        ("author", "a new base"): (None, lambda: coduck.ok(repo.worktree, "review", "set", "base", "stable")),
        ("reviewer", "a reply"): (None, lambda: server.act_ok(name, "direct", "reply", thread="conversation", body="One more thought.")),
        ("reviewer", "a new thread"): (None, lambda: server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=g.head(repo.worktree), body="Why delta?")),
        ("reviewer", "a reopen"): (lambda: coduck.ok(repo.worktree, "review", "resolve", tid), lambda: server.act_ok(name, "direct", "reopen", thread=tid)),
        ("reviewer", "a new description"): (None, lambda: server.act_ok(name, "direct", "describe", text=next(descriptions))),
        ("reviewer", "a new description after the ready signal"): (None, lambda: server.act_ok(name, "direct", "describe", text=next(descriptions))),
        ("reviewer", "a new description in Post all"): (None, described_in_post_all),
        ("reviewer", "a new description in Post all after the ready signal"): (None, described_in_post_all),
        ("reviewer", "a description changed and changed back in Post all"): (None, lambda: described_and_back("reviewer")),
        ("reviewer", "a new base"): (None, lambda: server.post(f"/api/reviews/{name}/base", {"base": "main"}).expect_ok()),
        ("author", "a branch commit"): (None, branch_commit),
    }
    after_ready = {what for what in changes if what[1].endswith("after the ready signal")}

    approved, ended, refused = {}, {}, {}
    g.pushed(repo.worktree)
    for what, (setup, change) in changes.items():
        if setup is not None:
            setup()
        approve(server, store, name)
        if what in after_ready:
            coduck.ok(repo.worktree, "review", "ready")
        approved[what] = status(server, name)
        change()
        ended[what] = status(server, name)
        refused[what] = coduck(repo.worktree, "review", "ready").status
    plain = {what for what in changes if what[1] in ("a reply", "a new thread", "a reopen") or "changed back" in what[1]}

    assert approved == {what: READY if what in after_ready else APPROVED for what in changes}
    assert ended == {what: APPROVED if what in plain else NEEDS_INPUT for what in changes}
    assert refused == {what: 0 if what in plain else 1 for what in changes}

    last = approve(server, store, name)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file", when=last + 5)
    after_a_base_commit = status(server, name)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note", when=last - 5)
    st.record_head(server, name).expect_ok()
    after_a_commit_dated_before = status(server, name)

    assert after_a_base_commit == APPROVED
    assert after_a_commit_dated_before == NEEDS_INPUT


def test_another_head_of_the_branch_ends_an_approval(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    an_hour_ago = int(time.time()) - HOUR
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=an_hour_ago)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file", when=an_hour_ago)
    st.record_head(server, name).expect_ok()
    refused_as = (1, f"coduck: review {name} needs input; {NEEDS_INPUT_REFUSAL}\n")
    moves = {
        "a reset": lambda: g.drop_last_commit(repo.worktree),
        "a rebase that keeps its committer times": lambda: g.rebase_keeping_times(repo.worktree),
    }

    found, expected, dated_before = {}, {}, {}
    for what, move in moves.items():
        approved_at = approve(server, store, name)
        approved = status(server, name)
        move()
        st.record_head(server, name).expect_ok()
        dated_before[what] = g.committer_time(repo.root, "feature") < approved_at
        refused = coduck(repo.root, "review", "ready", "-r", name)
        found[what] = (approved, status(server, name), new(server, name), (refused.status, refused.err))
        expected[what] = (APPROVED, NEEDS_INPUT, (["commits"], second(approved_at)), refused_as)

    assert found == expected
    assert dated_before == {"a reset": True, "a rebase that keeps its committer times": True}


def test_an_approval_holds_only_for_a_head_it_recorded(repo, coduck, server, isolated, note):
    first = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    feature, start = g.head(repo.worktree), g.merge_base(repo.root, "main", "feature")
    second_branch = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    g.restamp(second_branch, int(time.time()) - HOUR)
    added = coduck.opened(coduck(second_branch, "review", "new", note("# Add second\n")))
    g.detach(repo.worktree)
    g.delete_branch(repo.root, "feature")
    approved_at = {number: approve(server, store, name) for number, name in ((1, first), (2, added))}
    g.as_format_7(store, added, repo.root, 2)
    g.as_format_1(repo.root, 2, heads=False)
    coduck.ok(repo.root, "state", "migrate")
    without_heads = migrated(repo, 2, "Add second")

    assert st.without_action_trailer(g.trailers(store, g.review_ref(first)))[:2] == [f"Head: {feature}", f"Merge-Base: {start}"]

    def seen(name: str) -> tuple:
        return status(server, name), new(server, name)

    def seen_and_refused(name: str) -> tuple:
        refused = coduck(repo.root, "review", "ready", "-r", name)
        return *seen(name), (refused.status, refused.err)

    found = {"approved while the branch was gone, and it still is": seen(first)}
    g.create_branch(repo.root, "feature", feature)
    found["approved while the branch was gone, and it is back"] = seen(first)
    found["migrated without heads, with the branch"] = seen_and_refused(without_heads)
    g.detach(second_branch)
    g.delete_branch(repo.root, "second")
    found["migrated without heads, with the branch gone"] = seen_and_refused(without_heads)

    def refused_as(name: str) -> tuple:
        return 1, f"coduck: review {name} needs input; {NEEDS_INPUT_REFUSAL}\n"

    assert found == {
        "approved while the branch was gone, and it still is": (APPROVED, ([], None)),
        "approved while the branch was gone, and it is back": (APPROVED, ([], None)),
        "migrated without heads, with the branch": (NEEDS_INPUT, (["commits"], second(approved_at[2])), refused_as(without_heads)),
        "migrated without heads, with the branch gone": (NEEDS_INPUT, (["commits"], second(approved_at[2])), refused_as(without_heads)),
    }


def test_what_is_no_change_keeps_an_approval(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    current = {"name": name}
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=SUGGESTION)
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Refuse an empty list?"))
    question = g.read_review(store, name).thread_with("Refuse an empty list?")
    server.act_ok(name, "scratch", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    approve(server, store, name)

    def withdraw() -> None:
        (pending,) = [e["id"] for e in server.review(name)["edits"] if e["state"] == "pending" and e["path"] == "calc.py"]
        server.act_ok(name, "direct", "withdraw", edit=pending)

    def migrate() -> None:
        g.as_format_7(store, name, repo.root, 1)
        g.as_format_1(repo.root, 1)
        coduck.ok(repo.worktree, "state", "migrate")
        current["name"] = migrated(repo, 1, g.TITLE)

    steps = {
        "the reviewer applies a suggestion": lambda: server.act_ok(name, "direct", "apply", thread=tid, message=0),
        "the reviewer edits a file": lambda: server.act_ok(name, "direct", "edit", path="calc.py", commit=head, text=g.CALC_ON_BRANCH.replace("return a + b", "return b + a")),
        "the reviewer withdraws an edit": withdraw,
        "the reviewer resolves a thread": lambda: server.act_ok(name, "direct", "resolve", thread=tid),
        "the author resolves a thread": lambda: coduck.ok(repo.worktree, "review", "resolve", question),
        "the reviewer drafts a reply": lambda: server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft."),
        "the author takes the edits in": lambda: coduck.ok(repo.worktree, "review", "pull"),
        "a migration": migrate,
    }

    kept = {}
    for what, step in steps.items():
        step()
        kept[what] = status(server, current["name"])

    assert kept == dict.fromkeys(steps, APPROVED)
    assert [e["state"] for e in g.read_review(store, current["name"]).edits.values()].count("taken") == 2
    assert g.read_review(store, current["name"]).review["format"] == 9


def test_an_approval_with_edits_bounces_back_when_they_are_committed(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    server.act_ok(name, "scratch", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    approved_at = approve(server, store, name)

    with_a_pending_edit = status(server, name), new(server, name)
    coduck.ok(repo.worktree, "review", "pull")
    pulled = status(server, name), new(server, name)
    g.wait_past(approved_at)
    g.commit_staged(repo.worktree, f"[{REVIEWER}] Add a fifth note")
    committed_at = g.committer_time(repo.root, "feature")
    st.record_head(server, name).expect_ok()
    committed = status(server, name), new(server, name)

    assert with_a_pending_edit == pulled == (APPROVED, ([], None))
    assert committed == (NEEDS_INPUT, (["commits"], second(committed_at)))


def test_ready_needs_an_approval_and_ends_with_it(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    approve(server, store, name)

    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")
    ready = status(server, name)
    server.act_ok(name, "direct", "resolve", thread=tid)
    after_no_change = status(server, name)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A check failed upstream: the fix is the next commit."))
    after_a_message = status(server, name)
    approve(server, store, name)
    approved_again = status(server, name)
    coduck.ok(repo.worktree, "review", "ready")
    ready_again = status(server, name)
    server.post_all(name, "comment", "One more thing.").expect_ok()
    after_a_comment = status(server, name)
    g.wait_past(approve(server, store, name))
    coduck.ok(repo.worktree, "review", "ready")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    st.record_head(server, name).expect_ok()
    after_a_commit = status(server, name)

    assert ready == after_no_change == after_a_message == ready_again == after_a_comment == READY
    assert approved_again == APPROVED
    assert after_a_commit == NEEDS_INPUT
    assert len(events_of(store, name, "ready")) == 3


def test_a_review_is_new_for_the_reviewer_since_their_last_write(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    opened = datetime.fromisoformat(g.read_review(store, name).review["opened"])
    g.create_branch(repo.root, "stable", "main")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for a look."))
    never = new(server, name)
    drafted = server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    never_with_a_draft = new(server, name)
    server.delete(f"/api/reviews/{name}/drafts/{drafted['id']}").expect_ok()

    assert never == (["unreviewed"], opened)
    assert never_with_a_draft == (["unreviewed", "drafts"], opened)

    last = approve(server, store, name)
    approved = new(server, name)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file", when=last + 5)
    nothing_yet = new(server, name)

    assert approved == nothing_yet == ([], None)

    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")
    said_ready = acted(store, name)
    ready = new(server, name)
    drafted = server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    ready_with_a_draft = new(server, name)
    server.delete(f"/api/reviews/{name}/drafts/{drafted['id']}").expect_ok()

    assert ready == (["ready"], second(said_ready))
    assert ready_with_a_draft == (["ready", "drafts"], second(said_ready))

    coduck.ok(repo.worktree, "review", "text", note(g.DESCRIPTION + "\nOne more paragraph.\n"))
    described_at = acted(store, name)
    updated = new(server, name)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=last - 5)
    st.record_head(server, name).expect_ok()
    committed_before = new(server, name)
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\nzeta\n"}, "Add a sixth note", when=last)
    st.record_head(server, name).expect_ok()
    committed = new(server, name)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A check failed upstream, so the notes came in."))
    replied = new(server, name)
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted answer.")
    every_reason = new(server, name)

    assert updated == (["updated"], second(described_at))
    assert committed_before == (["commits", "updated"], second(last))
    assert committed == (["commits", "updated"], second(last))
    assert replied == (["messages", "commits", "updated"], second(last))
    assert every_reason == (["messages", "commits", "updated", "drafts"], second(last))

    server.post_all(name, "comment", "Seen.").expect_ok()
    seen = new(server, name)
    coduck.ok(repo.worktree, "review", "set", "base", "stable")
    based_at = acted(store, name)
    based = new(server, name)
    coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note("Refuse an empty list?"))
    asked = new(server, name)

    assert seen == ([], None)
    assert based == (["updated"], second(based_at))
    assert asked == (["messages", "updated"], second(based_at))


def test_the_ready_reason_lasts_until_the_authors_next_write(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    approve(server, store, name)
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")
    said_ready = acted(store, name)

    ready = status(server, name), new(server, name)
    server.post(f"/api/reviews/{name}/notes", {"text": "Waits for review demo/2."}).expect_ok()
    after_the_reviewers_note = status(server, name), new(server, name)
    coduck.ok(repo.worktree, "review", "note", "add", note("Pull request owner/demo#7."))
    after_the_authors_note = status(server, name), new(server, name)

    assert ready == after_the_reviewers_note == (READY, (["ready"], second(said_ready)))
    assert after_the_authors_note == (READY, ([], None))


def test_a_post_all_under_another_name_in_a_migrated_review_is_the_authors(repo, coduck, start_server, server, isolated, note):
    names = {1: open_early(repo, coduck, note)}
    store = sf.state_path(isolated)
    second_branch = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    g.restamp(second_branch, int(time.time()) - HOUR)
    names[2] = coduck.opened(coduck(second_branch, "review", "new", note("# Add second\n")))
    # Bea's Post all, made before writes recorded their side, reads as the author's once the migration pins the reviewer.
    bea = start_server(git_config({WEBUSER: "Bea", CLIUSER: AGENT}))
    for name in names.values():
        approve(server, store, name)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("One more change after all."))
    for name in names.values():
        g.wait_past(acted(store, name))
        bea.act_ok(name, "scratch", "reply", thread="conversation", body="Bea had a thought.")
        bea.post_all(name, "comment").expect_ok()
    posted_at = acted(store, names[2])
    for number, name in names.items():
        g.as_format_7(store, name, repo.root, number)
        g.as_format_1(repo.root, number)
    coduck.ok(repo.worktree, "state", "migrate")
    moved = {number: migrated(repo, number, title) for number, title in ((1, g.TITLE), (2, "Add second"))}

    assert [status(server, moved[n]) for n in (1, 2)] == [APPROVED, APPROVED]
    assert new(server, moved[1])[0] == ["messages"]
    assert new(server, moved[2]) == (["messages"], second(posted_at))


def test_show_says_the_state_of_the_review(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)

    shown = [coduck.ok(repo.worktree, "review", "show").out.splitlines()[2]]
    approve(server, store, name)
    shown.append(coduck.ok(repo.worktree, "review", "show").out.splitlines()[2])
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")
    shown.append(coduck.ok(repo.worktree, "review", "show").out.splitlines()[2])
    as_json = json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)
    server.done(name).expect_ok()
    done = coduck.ok(repo.worktree, "review", "show", "-r", name).out.splitlines()

    assert [line.split(", ")[1:3] for line in shown] == [["open", NEEDS_INPUT], ["open", APPROVED], ["open", READY]]
    assert as_json["status"] == READY
    assert done[2] == f"{g.BRANCH} into main, done"
    assert done[1].split(", ")[-1] == f"opened by {AGENT} at {g.read_review(store, name).review['opened']}"


def test_an_open_thread_answered_before_the_reviewers_last_write_is_not_new(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It exits with 1."))
    answered_at = acted(store, name)
    answered = new(server, name)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Looking at the rest first.")
    written_elsewhere = new(server, name)

    assert answered == (["messages"], second(answered_at))
    assert written_elsewhere == ([], None)
    assert server.thread(name, tid)["state"] == "open"
    assert server.thread(name, tid)["events"][-1]["role"] == "agent"

    server.act_ok(name, "direct", "resolve", thread=tid)
    coduck.ok(repo.worktree, "review", "reply", tid, note("One more word on a resolved thread."))
    on_a_resolved_thread = new(server, name)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Thanks.")
    coduck.ok(repo.worktree, "review", "reopen", tid)
    reopened_at = acted(store, name)
    reopened = new(server, name)

    assert on_a_resolved_thread[0] == ["messages"]
    assert reopened == (["messages"], second(reopened_at))


def test_any_write_of_the_reviewer_takes_the_mark_away(repo, coduck, server, note):
    name = open_early(repo, coduck, note)
    g.create_branch(repo.root, "stable", "main")
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=SUGGESTION)

    def withdraw() -> None:
        (pending,) = [e["id"] for e in server.review(name)["edits"] if e["state"] == "pending" and e["path"] == "notes.txt"]
        server.act_ok(name, "direct", "withdraw", edit=pending)

    writes = {
        "a reply": lambda: server.act_ok(name, "direct", "reply", thread="conversation", body="Seen."),
        "a new thread": lambda: server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body="Refuse an empty list?"),
        "a resolve": lambda: server.act_ok(name, "direct", "resolve", thread=tid),
        "a reopen": lambda: server.act_ok(name, "direct", "reopen", thread=tid),
        "an applied suggestion": lambda: server.act_ok(name, "direct", "apply", thread=tid, message=0),
        "an edit": lambda: server.act_ok(name, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n"),
        "a withdrawal": withdraw,
        "a new description": lambda: server.act_ok(name, "direct", "describe", text=g.DESCRIPTION + "\nShorter.\n"),
        "a new base": lambda: server.post(f"/api/reviews/{name}/base", {"base": "stable"}).expect_ok(),
        "a Post all": lambda: server.post_all(name, "comment").expect_ok(),
    }

    marked, cleared = {}, {}
    for what, write in writes.items():
        coduck.ok(repo.worktree, "review", "reply", "conversation", note(f"Before {what}."))
        marked[what] = new(server, name)[0]
        write()
        cleared[what] = new(server, name)

    assert marked == {what: ["messages"] for what in writes}
    assert cleared == dict.fromkeys(writes, ([], None))

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Before a draft."))
    drafted = server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    with_a_draft = new(server, name)[0]
    server.delete(f"/api/reviews/{name}/drafts/{drafted['id']}").expect_ok()
    server.done(name).expect_ok()
    done = server.entry(name)

    assert with_a_draft == ["messages", "drafts"]
    assert (done["status"], done["new"], done["newSince"]) == (None, [], None)


def test_drafts_are_new_since_the_oldest_draft(repo, coduck, server, note):
    name = open_early(repo, coduck, note)
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")

    assert new(server, name) == ([], None)

    first = server.act_ok(name, "scratch", "reply", thread="conversation", body="A drafted reply.").json
    one_draft = new(server, name)

    assert one_draft == (["drafts"], datetime.fromisoformat(first["at"]))

    anchor = server.anchor("doc.md", "new", TROUBLESHOOTING, g.head(repo.worktree))
    server.act_ok(name, "scratch", "thread", anchor=anchor, body="A drafted thread.")
    changed = server.put(f"/api/reviews/{name}/drafts/{first['id']}", {"kind": "reply", "thread": "conversation", "body": "A reworded reply."})
    drafts = server.drafts(name)
    two_drafts = new(server, name)

    assert changed.status == 200, changed.body
    assert [d["at"] for d in drafts if d["id"] == first["id"]] == [changed.json["at"]]
    assert two_drafts == (["drafts"], min(datetime.fromisoformat(d["at"]) for d in drafts))
    assert server.entry(name)["drafts"] == 2

    for draft in drafts:
        server.delete(f"/api/reviews/{name}/drafts/{draft['id']}").expect_ok()

    assert new(server, name) == ([], None)


def test_listing_carries_status_and_new(repo, coduck, server, note):
    names = [open_early(repo, coduck, note)]
    second_branch = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    names.append(coduck.opened(coduck(second_branch, "review", "new", note("# Add second\n"))))
    server.done(names[1]).expect_ok()
    gone = ("turn", "reasons", "waitingSince", "approved")

    entries = [server.entry(name) for name in names]
    views = [server.review(name) for name in names]

    assert [(e["status"], e["new"], e["newSince"]) for e in entries] == [(NEEDS_INPUT, ["unreviewed"], entries[0]["opened"]), (None, [], None)]
    assert [v["status"] for v in views] == [NEEDS_INPUT, None]
    assert [field for e in entries for field in gone if field in e] == []
    assert [field for v in views for field in gone if field in v] == []


def test_list_prints_the_state_of_each_open_review(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    names = {"needs input": open_early(repo, coduck, note)}
    for kind in ("approved", "ready", "done"):
        path = g.branch_worktree(repo, kind, {f"{kind}.txt": f"{kind}\n"}, f"Add {kind}")
        g.restamp(path, int(time.time()) - HOUR)
        names[kind] = coduck.opened(coduck(path, "review", "new", note(f"# Add {kind}\n")))
        approve(server, store, names[kind])
        if kind == "ready":
            g.pushed(path)
            coduck.ok(path, "review", "ready")
    server.done(names["done"]).expect_ok()

    printed = coduck.ok(tmp_path, "review", "list").out.splitlines()

    assert {line.split()[0]: line.split()[1] for line in printed} == {names["needs input"]: NEEDS_INPUT, names["approved"]: APPROVED, names["ready"]: READY}


def test_ready_is_refused_unless_approved(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    finished = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    added = coduck.opened(coduck(finished, "review", "new", note("# Add second\n")))
    approve(server, store, added)
    server.done(added).expect_ok()
    needs_input = f"coduck: review {name} needs input; {NEEDS_INPUT_REFUSAL}\n"

    unreviewed = coduck(repo.worktree, "review", "ready")
    server.post_all(name, "comment", "A first look.").expect_ok()
    commented = coduck(repo.worktree, "review", "ready")
    approve(server, store, name)
    coduck.ok(repo.worktree, "review", "reply", "-i", "conversation", note("One more change after all."))
    before = version(store, name)
    changed = coduck(repo.worktree, "review", "ready")
    done = coduck(finished, "review", "ready", "-r", added)

    assert [(r.status, r.out, r.err) for r in (unreviewed, commented, changed)] == [(1, "", needs_input)] * 3
    assert (done.status, done.out, done.err) == (1, "", f"coduck: review {added} is done, and a done review takes no ready signal\n")
    assert version(store, name) == before
    assert [events_of(store, n, "ready") for n in (name, added)] == [[], []]


def test_ready_records_one_event_and_one_commit(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    approve(server, store, name)
    g.pushed(repo.worktree)
    before = version(store, name)
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-s", before, "-t", "30")

    said = coduck(repo.worktree, "-n", SESSION, "review", "ready")

    assert (said.status, said.out, said.err) == (0, f"review {name} is ready\n", "")
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", "feature")
    commit = g.commit_info(store, g.review_ref(name))
    remote = g.commit_info(store, f"{g.review_ref(name)}~1")
    assert (commit.parents, remote.parents, commit.author_name, st.without_action(commit.message)) == ([remote.sha], [before], SESSION, f"ready by {SESSION}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("agent")))
    assert g.changed_paths(store, g.review_ref(name)) == {"threads/conversation.jsonl"}
    (signal,) = events_of(store, name, "ready")
    assert g.read_review(store, name).threads["conversation"][-1] == signal
    assert {k: v for k, v in signal.items() if k != "at"} == {"type": "ready", "author": SESSION, "role": "agent"}
    assert abs(datetime.fromisoformat(signal["at"]).timestamp() - acted(store, name)) <= 1
    woke = coduck.finish(waiting, timeout=20)
    assert woke.status == 0, woke.err
    assert f"{SESSION} gave the ready signal at {signal['at']}" in woke.out
    assert f"{SESSION} gave the ready signal at {signal['at']}" in coduck.ok(repo.worktree, "review", "show").out
    assert AGENT not in [e["author"] for e in events_of(store, name, "ready")]


def test_ready_twice_changes_nothing(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    approve(server, store, name)
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")
    refs = g.refs(store, g.STORED)

    again = coduck(repo.worktree, "review", "ready")

    assert (again.status, again.out, again.err) == (0, f"review {name} is ready\n", "")
    assert g.refs(store, g.STORED) == refs
    assert status(server, name) == READY


def test_the_page_has_no_way_to_give_the_ready_signal(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    approve(server, store, name)
    refs = g.refs(store, g.STORED)

    answers = [
        server.post(f"/api/reviews/{name}/ready", {}).status,
        server.act(name, "direct", "ready").status,
        server.act(name, "scratch", "ready").status,
        server.act(name, "direct", "ready", thread="conversation").status,
    ]

    assert answers == [404, 400, 400, 400]
    assert g.refs(store, g.STORED) == refs
    assert server.drafts(name) == []
    assert status(server, name) == APPROVED


def waiting(coduck, cwd, *named: str) -> list[str]:
    """The threads that show -u lists as waiting on the caller that the options before the command's name give."""
    return sorted(t["id"] for t in json.loads(coduck.ok(cwd, *named, "review", "show", "-u", "-j").out)["threads"])


def test_a_message_without_the_mark_ends_neither_an_approval_nor_the_ready_signal(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")

    def writes(step: str) -> dict:
        return {
            "the author replies": lambda: coduck.ok(repo.worktree, "review", "reply", tid, note(f"It exits with 1, {step}.")),
            "the author starts a thread": lambda: coduck.ok(repo.worktree, "review", "comment", "calc.py:13", note(f"Refuse an empty list, {step}?")),
            "the author resolves": lambda: coduck.ok(repo.worktree, "review", "resolve", tid),
            "the author reopens": lambda: coduck.ok(repo.worktree, "review", "reopen", tid),
            "a session replies for the reviewer": lambda: coduck.ok(repo.worktree, "-n", FORK, "review", "reply", "-w", "conversation", note(f"As we agreed, {step}.")),
            "a session starts a thread for the reviewer": lambda: coduck.ok(repo.worktree, "-n", FORK, "review", "comment", "-w", "calc.py:2", note(f"Why not sum, {step}?")),
            "the reviewer replies": lambda: server.act_ok(name, "direct", "reply", thread="conversation", body=f"I merged it, {step}."),
            "the reviewer starts a thread": lambda: server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body=f"Why delta, {step}?"),
            "the reviewer resolves": lambda: server.act_ok(name, "direct", "resolve", thread=tid),
            "the reviewer reopens": lambda: server.act_ok(name, "direct", "reopen", thread=tid),
            "the reviewer posts all with Comment": lambda: server.post_all(name, "comment", f"One more thought, {step}.").expect_ok(),
        }

    found = {}
    approve(server, store, name)
    for what, write in writes(APPROVED).items():
        write()
        found[(APPROVED, what)] = status(server, name)
    g.pushed(repo.worktree)
    said = coduck(repo.worktree, "review", "ready")
    for what, write in writes(READY).items():
        write()
        found[(READY, what)] = status(server, name)

    assert found == {(step, what): step for step in (APPROVED, READY) for what in writes(step)}
    assert (said.status, said.out, said.err) == (0, f"review {name} is ready\n", "")
    assert events_of(store, name, NEEDS_INPUT) == []


def test_a_message_with_the_mark_ends_an_approval_and_the_ready_signal(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")

    def marks(step: str) -> dict:
        return {
            "the author replies with -i": lambda: coduck.ok(repo.worktree, "review", "reply", "-i", tid, note(f"Which status, {step}?")),
            "the author starts a thread with -i": lambda: coduck.ok(repo.worktree, "review", "comment", "-i", "calc.py:13", note(f"Refuse an empty list, {step}?")),
            "a session replies for the reviewer with -w -i": lambda: coduck.ok(repo.worktree, "-n", FORK, "review", "reply", "-w", "-i", "conversation", note(f"One more thing, {step}.")),
            "a session starts a thread for the reviewer with -w -i": lambda: coduck.ok(repo.worktree, "-n", FORK, "review", "comment", "-w", "-i", "calc.py:2", note(f"Why not sum, {step}?")),
            "the reviewer replies with the mark": lambda: server.act_ok(name, "direct", "reply", thread=tid, body=f"Status 2, {step}.", needsInput=True),
            "the reviewer starts a thread with the mark": lambda: server.act_ok(name, "direct", "thread", anchor=server.anchor("notes.txt", "new", (4, 4), head), body=f"Why delta, {step}?", needsInput=True),
            "the reviewer posts all with Comment and the mark": lambda: server.post_all(name, "comment", f"Not yet, {step}.", needs_input=True).expect_ok(),
        }

    found, expected = {}, {}
    for step in (APPROVED, READY):
        for what, mark in marks(step).items():
            approve(server, store, name)
            if step == READY:
                g.pushed(repo.worktree)
                coduck.ok(repo.worktree, "review", "ready")
            before = status(server, name)
            mark()
            found[(step, what)] = (before, status(server, name))
            expected[(step, what)] = (step, NEEDS_INPUT)

    assert found == expected
    assert len(events_of(store, name, NEEDS_INPUT)) == len(found)


def test_the_mark_is_an_event_of_the_conversation_in_the_commit_of_its_message(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    approve(server, store, name)
    conversation = "threads/conversation.jsonl"

    def posted(write) -> tuple:
        before = version(store, name)
        write()
        commit = g.commit_info(store, g.review_ref(name))
        events = g.read_review(store, name).threads["conversation"]
        made = {path for path in g.changed_paths(store, g.review_ref(name)) if path != conversation}
        return commit.parents == [before], commit.message.split("\n")[0], len(made), {k: v for k, v in events[-1].items() if k != "at"}, events[-2]["type"]

    found = {
        "reply -i": posted(lambda: coduck.ok(repo.worktree, "-n", SESSION, "review", "reply", "-i", tid, note("Which status do you want?"))),
        "comment -i": posted(lambda: coduck.ok(repo.worktree, "-n", SESSION, "review", "comment", "-i", "calc.py:13", note("Refuse an empty list?"))),
        "reply -w -i": posted(lambda: coduck.ok(repo.worktree, "-n", FORK, "review", "reply", "-w", "-i", "conversation", note("Not yet, as we agreed."))),
        "comment -w -i": posted(lambda: coduck.ok(repo.worktree, "-n", FORK, "review", "comment", "-w", "-i", "calc.py:2", note("Why not sum?"))),
        "a reply in the page": posted(lambda: server.act_ok(name, "direct", "reply", thread=tid, body="Status 2.", needsInput=True)),
        "a thread in the page": posted(lambda: server.act_ok(name, "direct", "thread", anchor=server.anchor("notes.txt", "new", (4, 4), head), body="Why delta?", needsInput=True)),
        "a Post all": posted(lambda: server.post_all(name, "comment", "Not yet.", needs_input=True).expect_ok()),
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
    assert {k: v for k, v in g.read_review(store, name).threads[tid][-1].items() if k != "id"} | {"at": ""} == {"type": "message", "author": REVIEWER, "role": "reviewer", "at": "", "body": "Status 2."}
    assert g.read_review(store, name).threads["conversation"][-2] | {"at": ""} == {"type": "verdict", "author": REVIEWER, "role": "reviewer", "at": "", "verdict": "comment", "summary": "Not yet."}


def test_show_and_wait_say_who_marked_the_review(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    approve(server, store, name)
    before = version(store, name)
    waiting_author = coduck.spawn(repo.worktree, "-n", SESSION, "review", "wait", "-s", before, "-t", "30")

    server.act_ok(name, "direct", "reply", thread="conversation", body="Not yet.", needsInput=True)
    coduck.ok(repo.worktree, "-n", FORK, "review", "reply", "-w", "-i", "conversation", note("Not yet, as we agreed."))
    marks = events_of(store, name, NEEDS_INPUT)
    woke = coduck.finish(waiting_author, timeout=20)
    shown = coduck.ok(repo.worktree, "review", "show").out
    as_json = json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)
    (conversation,) = [t for t in as_json["threads"] if t["id"] == "conversation"]

    lines = [f"  {REVIEWER} marked the review as needing input at {marks[0]['at']}", f"  {REVIEWER} (through {FORK}) marked the review as needing input at {marks[1]['at']}"]
    assert woke.status == 0, woke.err
    assert f"  {lines[0]}" in woke.out.splitlines()
    assert [line in shown.splitlines() for line in lines] == [True, True]
    assert [e for e in conversation["events"] if e["type"] == NEEDS_INPUT] == marks
    assert as_json["status"] == NEEDS_INPUT


def test_the_mark_is_no_ones_word(repo, coduck, server, note):
    name = open_early(repo, coduck, note)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(name, "direct", "reply", thread="conversation", body="Look at the guide first.")

    coduck.ok(repo.worktree, "-n", SESSION, "review", "reply", "-i", tid, note("Which status do you want?"))
    after_the_authors_mark = waiting(coduck, repo.worktree, "-n", SESSION)
    coduck.ok(repo.worktree, "-n", SESSION, "review", "reply", "conversation", note("Seen the guide."))
    server.act_ok(name, "direct", "reply", thread=tid, body="Status 2.", needsInput=True)
    after_the_reviewers_mark = waiting(coduck, repo.worktree, "-n", SESSION)

    assert after_the_authors_mark == ["conversation"]
    assert after_the_reviewers_mark == [tid]


def test_ready_is_refused_after_the_mark_until_a_new_approval(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    marks = {
        "the reviewer's": lambda: server.act_ok(name, "direct", "reply", thread="conversation", body="Not yet.", needsInput=True),
        "the author's": lambda: coduck.ok(repo.worktree, "review", "reply", "-i", "conversation", note("A check failed upstream: the fix is the next commit.")),
        "the reviewer's through a session": lambda: coduck.ok(repo.worktree, "-n", FORK, "review", "reply", "-w", "-i", "conversation", note("Not yet, as we agreed.")),
    }
    refused_as = (1, "", f"coduck: review {name} needs input; {NEEDS_INPUT_REFUSAL}\n")

    found = {}
    g.pushed(repo.worktree)
    for what, mark in marks.items():
        approve(server, store, name)
        coduck.ok(repo.worktree, "review", "ready")
        mark()
        before = version(store, name)
        refused = coduck(repo.worktree, "review", "ready")
        wrote_nothing = version(store, name) == before
        coduck.ok(repo.worktree, "review", "reply", "conversation", note("The fix is in."))
        after_a_plain_message = coduck(repo.worktree, "review", "ready")
        approve(server, store, name)
        said = coduck(repo.worktree, "review", "ready")
        found[what] = ((refused.status, refused.out, refused.err), wrote_nothing, (after_a_plain_message.status, after_a_plain_message.out, after_a_plain_message.err), (said.status, said.out), status(server, name))

    assert found == dict.fromkeys(marks, (refused_as, True, refused_as, (0, f"review {name} is ready\n"), READY))


def test_the_mark_is_taken_on_any_open_review_and_refused_on_a_finished_one(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    finished = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    added = coduck.opened(coduck(finished, "review", "new", note("# Add second\n")))
    server.done(added).expect_ok()

    coduck.ok(repo.worktree, "review", "reply", "-i", "conversation", note("A question before you look: is the guide the place?"))
    marked = status(server, name), [(e["author"], e["role"]) for e in events_of(store, name, NEEDS_INPUT)]
    server.act_ok(name, "direct", "reply", thread="conversation", body="It is.", needsInput=True)
    marked_again = status(server, name), len(events_of(store, name, NEEDS_INPUT))
    approve(server, store, name)
    approved = status(server, name)
    refs = g.refs(store, g.STORED)
    refused = [coduck(finished, "review", "reply", "-r", added, "-i", "conversation", note("Landed?")), coduck(finished, "-n", FORK, "review", "reply", "-r", added, "-w", "-i", "conversation", note("Landed, as we agreed?"))]
    answer = server.act(added, "direct", "reply", thread="conversation", body="Landed?", needsInput=True)

    assert marked == (NEEDS_INPUT, [(AGENT, "agent")])
    assert marked_again == (NEEDS_INPUT, 2)
    assert approved == APPROVED
    assert [(r.status, r.out, r.err) for r in refused] == [(1, "", f"coduck: {MARK_REFUSAL}\n")] * 2
    assert (answer.status, answer.json["error"]) == (409, MARK_REFUSAL)
    assert g.refs(store, g.STORED) == refs


def test_the_page_marks_only_a_message_that_posts_at_once(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    approve(server, store, name)
    refs = g.refs(store, g.STORED)
    post = f"/api/reviews/{name}/post"

    answers = {
        "a drafted reply": server.act(name, "scratch", "reply", thread="conversation", body="Later.", needsInput=True),
        "a resolve": server.act(name, "direct", "resolve", thread=tid, needsInput=True),
        "a description": server.act(name, "direct", "describe", text=g.DESCRIPTION + "\nShorter.\n", needsInput=True),
        "a mark that is no true or false": server.act(name, "direct", "reply", thread="conversation", body="Later.", needsInput="yes"),
        "an approval": server.post(post, {"verdict": "approve", "needsInput": True}),
        "a Post all mark that is no true or false": server.post(post, {"verdict": "comment", "summary": "Later.", "needsInput": 1}),
        "a mark in Post all with no message": server.post(post, {"verdict": "comment", "needsInput": True}),
        "a mark in Post all with a blank summary": server.post(post, {"verdict": "comment", "summary": " \n", "needsInput": True}),
    }

    assert {what: a.status for what, a in answers.items()} == dict.fromkeys(answers, 400)
    assert g.refs(store, g.STORED) == refs
    assert server.drafts(name) == []

    server.act_ok(name, "direct", "reply", thread="conversation", body="No mark.", needsInput=False)
    server.post(post, {"verdict": "comment", "summary": "No mark either.", "needsInput": False}).expect_ok()

    assert (status(server, name), events_of(store, name, NEEDS_INPUT)) == (APPROVED, [])


def test_a_history_whose_verdicts_and_posts_do_not_pair_up_needs_input(repo, coduck, server, isolated, note, tmp_path):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    fewer = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    g.restamp(fewer, int(time.time()) - HOUR)
    added = coduck.opened(coduck(fewer, "review", "new", note("# Add second\n")))
    other = g.make_repo(tmp_path / "others", "other")
    work = g.branch_worktree(other, "work", {"other.txt": "other\n"}, "Change the other repo")
    elsewhere = coduck.opened(coduck(work, "review", "new", note("# Change the other repo\n")))
    for each in (name, added):
        approve(server, store, each)
    server.post_all(elsewhere, "approve").expect_ok()
    events = g.read_review(store, name).threads["conversation"]
    # By other hands: in the first review one approving verdict more than the reviewer's Post all commits, in the
    # second one such commit more than their verdicts.
    g.rewrite_files(store, name, {"threads/conversation.jsonl": "".join(json.dumps(e) + "\n" for e in [*events, events[-1]])})
    g.rewrite_files(store, added, {}, message=f"post by {REVIEWER}\n\nRole: reviewer\n")

    listing = server.reviews()
    refused = {name: coduck(repo.worktree, "review", "ready"), added: coduck(fewer, "review", "ready")}

    assert [(r["name"], r["status"]) for r in listing["reviews"]] == [(name, NEEDS_INPUT), (added, NEEDS_INPUT), (elsewhere, APPROVED)]
    assert [server.review(each)["status"] for each in (name, added)] == [NEEDS_INPUT, NEEDS_INPUT]
    assert [coduck.ok(path, "review", "show").out.splitlines()[2].split(", ")[1:3] for path in (repo.worktree, fewer)] == [["open", NEEDS_INPUT]] * 2
    assert {each: (r.status, r.err) for each, r in refused.items()} == {each: (1, f"coduck: review {each} needs input; {NEEDS_INPUT_REFUSAL}\n") for each in (name, added)}
