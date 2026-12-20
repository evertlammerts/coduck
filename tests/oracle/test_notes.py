"""Rule 56: notes, facts about a review that nobody is asked to answer, by either side, on a review of any state; and
Done, which takes no note any more."""

import json
import time
from datetime import UTC, datetime

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, PRODUCT, REVIEWER, side_trailers

HOUR = 3600
SESSION = "notes-worker"
AS_SESSION = ("-n", SESSION)
PULL_REQUEST = "Pull request [owner/demo#7](https://github.com/owner/demo/pull/7), opened from `feature`."
WAITS = "Waits for review demo/2, which this branch is stacked on."
LIMIT = 10_000


def open_early(repo, coduck, note, *options: str) -> str:
    """Opens the review of the fixture's branch after making its one commit an hour old, and answers its name."""
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    return coduck.opened(coduck(repo.worktree, "review", "new", *options, note(g.DESCRIPTION)))


def version(store, name: str) -> str:
    return g.commit_of(store, g.review_ref(name))


def acted(store, name: str) -> int:
    return g.committer_time(store, g.review_ref(name))


def notes_url(name: str, nid: str | None = None) -> str:
    return f"/api/reviews/{name}/notes" + (f"/{nid}" if nid else "")


def stored(store, name: str) -> dict[str, dict]:
    """The notes of the review's tree, by id."""
    files = g.read_review(store, name).files
    return {path.removeprefix("notes/").removesuffix(".json"): json.loads(text) for path, text in files.items() if path.startswith("notes/")}


def as_stored(record: dict, formerly: str, span: tuple[str, str]) -> dict:
    """What the record of a review of a clone becomes in the state repository, in format 9: without its format of
    before, its repo and its project, with the product its clone's origin fits, the URL it was found by and its address
    of before, its base by its branch name and the span it records, its head and its merge base, rule 361."""
    kept = {key: value for key, value in record.items() if key not in ("format", "repo", "project")}
    named = {"base": record["base"].removeprefix("refs/heads/"), "head": span[0], "mergeBase": span[1]}
    return kept | {"format": 9, "product": PRODUCT, "found": {"url": g.ORIGIN}, "formerly": formerly} | named


def added_id(result) -> str:
    """The id that coduck review note add prints for the note it added."""
    words = result.out.split()
    assert words[:2] == ["added", "note"] and len(words) == 6, result.out
    return words[2]


def lines(items: list[str]) -> str:
    return "".join(f"{item}\n" for item in items)


def test_a_note_is_added_changed_and_removed_by_either_side(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", "feature")
    before = version(store, name)

    by_the_agent = coduck(repo.worktree, *AS_SESSION, "review", "note", "add", note(PULL_REQUEST))

    assert (by_the_agent.status, by_the_agent.err) == (0, "")
    first = added_id(by_the_agent)
    assert by_the_agent.out == f"added note {first} to review {name}\n"
    commit = g.commit_info(store, g.review_ref(name))
    assert (commit.parents, commit.author_name, st.without_action(commit.message)) == ([before], SESSION, f"note by {SESSION}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("agent")))
    assert g.changed_paths(store, g.review_ref(name)) == {f"notes/{first}.json"}
    record = stored(store, name)[first]
    assert {k: v for k, v in record.items() if k != "at"} == {"author": SESSION, "role": "agent", "text": PULL_REQUEST, "seq": 1}

    by_the_reviewer = server.post(notes_url(name), {"text": WAITS})

    assert by_the_reviewer.status == 200, by_the_reviewer.body
    second = by_the_reviewer.json["note"]
    assert by_the_reviewer.json == {"version": g.version_of(store, g.review_ref(name)), "note": second}
    assert len(second) == 8 and int(second, 16) >= 0 and second != first
    assert g.commit_info(store, g.review_ref(name)).message.startswith(f"note by {REVIEWER}\n")
    assert {k: v for k, v in stored(store, name)[second].items() if k != "at"} == {"author": REVIEWER, "role": "reviewer", "text": WAITS, "seq": 2}

    changed = server.put(notes_url(name, nid=first), {"text": PULL_REQUEST + " It is merged."})
    coduck.ok(repo.worktree, *AS_SESSION, "review", "note", "edit", second, note(WAITS + " It landed."))

    assert changed.status == 200, changed.body
    assert changed.json == {"version": g.version_of(store, g.history(store, g.review_ref(name))[1])}
    now = stored(store, name)
    assert {k: now[first][k] for k in ("author", "role", "at")} == {k: record[k] for k in ("author", "role", "at")}
    assert (now[first]["text"], now[first]["changedBy"], now[first]["changedRole"]) == (PULL_REQUEST + " It is merged.", REVIEWER, "reviewer")
    assert (now[second]["text"], now[second]["changedBy"], now[second]["changedRole"]) == (WAITS + " It landed.", SESSION, "agent")
    assert [n["id"] for n in server.review(name)["notes"]] == [first, second]
    assert server.review(name)["notes"][0] == {"id": first} | now[first]
    unchanged = version(store, name)

    same_by_the_page = server.put(notes_url(name, nid=first), {"text": PULL_REQUEST + " It is merged."})
    same_by_the_command = coduck(repo.worktree, *AS_SESSION, "review", "note", "edit", second, note(WAITS + " It landed."))

    assert (same_by_the_page.status, same_by_the_page.json) == (200, {"version": g.version_of(store, unchanged)})
    assert (same_by_the_command.status, same_by_the_command.out) == (0, f"changed note {second} of review {name}\n")
    assert (version(store, name), stored(store, name)) == (unchanged, now)

    removed = server.delete(notes_url(name, nid=first))
    taken = coduck(repo.worktree, "review", "note", "remove", second)

    assert removed.status == 200, removed.body
    assert (taken.status, taken.out) == (0, f"removed note {second} from review {name}\n")
    assert stored(store, name) == {}
    assert server.review(name)["notes"] == []
    history = g.history(store, g.review_ref(name))
    assert [g.commit_info(store, sha).message.split(" by ")[0] for sha in history[:6]] == ["note"] * 6
    refs = g.refs(store, g.STORED)

    gone = [
        server.delete(notes_url(name, nid=first)).status,
        server.put(notes_url(name, nid=second), {"text": "Again."}).status,
        server.put(notes_url(name, nid="notanid"), {"text": "Again."}).status,
        coduck(repo.worktree, "review", "note", "remove", first),
        coduck(repo.worktree, "review", "note", "edit", second, note("Again.")),
    ]

    assert gone[:3] == [404, 404, 404]
    assert [(r.status, r.err) for r in gone[3:]] == [(1, f"coduck: the review has no note {first}\n"), (1, f"coduck: the review has no note {second}\n")]
    assert g.refs(store, g.STORED) == refs


def test_a_note_changes_no_state_and_is_new_for_no_one(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    names = {1: open_early(repo, coduck, note)}
    approved = g.branch_worktree(repo, "approved", {"approved.txt": "approved\n"}, "Add approved")
    g.restamp(approved, int(time.time()) - HOUR)
    names[2] = coduck.opened(coduck(approved, "review", "new", note("# Add approved\n")))
    server.post_all(names[2], "approve").expect_ok()
    seen = {n: (version(store, name), server.entry(name)["head"]) for n, name in names.items()}

    def read(number: int) -> tuple:
        entry = server.entry(names[number])
        return entry["status"], entry["new"]

    server.post(notes_url(names[1]), {"text": WAITS}).expect_ok()
    coduck.ok(repo.worktree, "review", "note", "add", note(PULL_REQUEST))
    unreviewed = read(1)
    coduck.ok(approved, "review", "note", "add", note(PULL_REQUEST))
    server.post(notes_url(names[2]), {"text": WAITS}).expect_ok()
    still_approved = read(2)
    g.pushed(approved)
    coduck.ok(approved, "review", "ready")
    nid = added_id(coduck.ok(approved, "review", "note", "add", note("Merged upstream.")))
    server.put(notes_url(names[2], nid), {"text": "Merged upstream, see owner/demo#7."}).expect_ok()
    server.delete(notes_url(names[2], nid)).expect_ok()
    still_ready = read(2)
    news = {n: server.get(f"/api/reviews/{name}/news?seenVersion={seen[n][0]}&seenHead={seen[n][1]}").json for n, name in names.items()}

    assert unreviewed == ("needs-input", ["unreviewed"])
    assert still_approved == ("approved", [])
    assert still_ready == ("ready", [])
    assert news == {1: {"commits": 0, "actions": 0}, 2: {"commits": 0, "actions": 1}}


def test_a_note_moves_the_activity_and_wakes_no_wait(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Over to you.")
    since = version(store, name)
    waiting = [coduck.spawn(repo.worktree, "review", "wait", "-s", since, "-t", "4"), coduck.spawn(repo.worktree, "-n", SESSION, "review", "wait", "-s", since, "-t", "4")]
    g.wait_past(acted(store, name))

    server.post(notes_url(name), {"text": WAITS}).expect_ok()
    nid = added_id(coduck.ok(repo.worktree, "review", "note", "add", note(PULL_REQUEST)))
    server.put(notes_url(name, nid=nid), {"text": PULL_REQUEST + " Merged."}).expect_ok()
    noted = acted(store, name)

    woke = [coduck.finish(w, timeout=20) for w in waiting]
    assert [(w.status, w.out) for w in woke] == [(1, ""), (1, "")]
    assert datetime.fromisoformat(server.entry(name)["activity"]) == datetime.fromtimestamp(noted, UTC)

    coduck.ok(repo.worktree, "-n", SESSION, "review", "note", "remove", nid)
    server.act_ok(name, "direct", "reply", thread="conversation", body="One more thing.")
    answered = coduck(repo.worktree, "review", "wait", "-s", since, "-t", "5")

    assert answered.status == 0, answered.err
    assert "One more thing." in answered.out
    assert "note" not in [line.split(" by ")[0] for line in answered.out.splitlines()]


def test_a_finished_review_takes_notes(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    server.done(name).expect_ok()
    record = g.read_review(store, name).review

    added = server.post(notes_url(name), {"text": PULL_REQUEST})
    nid = added_id(coduck.ok(repo.worktree, "review", "note", "add", "-r", name, note(WAITS)))
    changed = server.put(notes_url(name, nid=nid), {"text": WAITS + " It landed."})
    coduck.ok(repo.worktree, "review", "note", "remove", "-r", name, added.json["note"])

    assert (added.status, changed.status) == (200, 200), (added.body, changed.body)
    assert [n["text"] for n in stored(store, name).values()] == [WAITS + " It landed."]
    assert g.read_review(store, name).review == record
    assert server.entry(name)["status"] is None


def test_a_note_must_hold_text_within_the_limit(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    nid = server.post(notes_url(name), {"text": WAITS}).json["note"]
    refs = g.refs(store, g.STORED)
    bodies = [{"text": ""}, {"text": " \n\t"}, {"text": "x" * (LIMIT + 1)}, {"text": 5}, {"text": None}, {}, {"text": "A note.", "more": 1}]

    by_the_page = [server.post(notes_url(name), body).status for body in bodies]
    changed_by_the_page = [server.put(notes_url(name, nid=nid), body).status for body in bodies]
    by_the_command = [coduck(repo.worktree, "review", "note", "add", note(text)) for text in ("", "\n\n", "x" * (LIMIT + 1))]
    changed_by_the_command = coduck(repo.worktree, "review", "note", "edit", nid, note(""))
    usage = [coduck(repo.worktree, "review", "note", "add").status, coduck(repo.worktree, "review", "note", "remove", nid, note(WAITS)).status, coduck(repo.worktree, "review", "note", "edit", nid).status, coduck(repo.worktree, "review", "note", "edit", nid, "remove", nid).status]

    assert by_the_page == changed_by_the_page == [400] * len(bodies)
    assert [(r.status, r.err) for r in by_the_command] == [(1, "coduck: a note holds text\n")] * 2 + [(1, f"coduck: a note holds at most {LIMIT} characters\n")]
    assert (changed_by_the_command.status, changed_by_the_command.err) == (1, "coduck: a note holds text\n")
    assert usage == [2, 2, 2, 2]
    assert g.refs(store, g.STORED) == refs

    longest = server.post(notes_url(name), {"text": "x" * LIMIT})
    markdown = coduck(repo.worktree, "review", "note", "add", note("# A heading\n\n- one\n- two\n\n" + "A line.\n" * 40))

    assert longest.status == 200, longest.body
    assert markdown.status == 0, markdown.err
    assert len(stored(store, name)) == 3


def test_show_lists_the_notes(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    tid = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=g.head(repo.worktree), body="Say which status.")
    first = added_id(coduck.ok(repo.worktree, *AS_SESSION, "review", "note", "add", note(PULL_REQUEST + "\n\nA second paragraph.\n")))
    g.wait_past(acted(store, name))
    second = server.post(notes_url(name), {"text": WAITS}).json["note"]
    server.put(notes_url(name, nid=first), {"text": PULL_REQUEST + " Merged.\n"}).expect_ok()
    notes = stored(store, name)

    shown = coduck.ok(repo.worktree, "review", "show").out.splitlines()
    as_json = json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)
    waiting = coduck.ok(repo.worktree, "review", "show", "-u").out

    heads = [n for n, line in enumerate(shown) if line.startswith(("note ", "thread ", "conversation"))]
    assert [shown[n].split(" ")[0] for n in heads] == ["note", "note", "thread"]
    assert shown[heads[0]] == f"note {first} by {SESSION} at {notes[first]['at']}, changed by {REVIEWER} at {notes[first]['changedAt']}"
    assert shown[heads[0] + 1] == f"  {PULL_REQUEST} Merged."
    assert shown[heads[1]] == f"note {second} by {REVIEWER} at {notes[second]['at']}"
    assert shown[heads[1] + 1] == f"  {WAITS}"
    assert shown[heads[2]].startswith(f"thread {tid} ")
    assert as_json["notes"] == [{"id": first} | notes[first], {"id": second} | notes[second]]
    assert "note " not in waiting


def test_done_takes_no_note(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    first_name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))
    names = (first_name, second_name)
    refs = g.refs(store, g.STORED)
    # Named with -r, since the done can land before the wait has looked for the open review of its branch.
    waiting = coduck.spawn(repo.worktree, "review", "wait", "-r", first_name, "-s", version(store, first_name), "-t", "30")

    with_a_note = [server.post(f"/api/reviews/{first_name}/done", {"note": "Landed."}).status, server.post(f"/api/reviews/{first_name}/done", {"note": None}).status]
    with_a_file = coduck(repo.worktree, "review", "done", note("Landed.\n"))
    helped = coduck(repo.worktree, "review", "done", "-h").out

    assert with_a_note == [400, 400]
    assert with_a_file.status == 2
    assert "FILE" not in helped
    assert g.refs(store, g.STORED) == refs

    by_the_page = server.post(f"/api/reviews/{first_name}/done", {})
    by_the_command = coduck(second, "review", "done")

    assert by_the_page.status == 200, by_the_page.body
    assert (by_the_command.status, by_the_command.out) == (0, f"review {second_name} is done\n")
    assert ["note" in g.read_review(store, n).review for n in names] == [False, False]
    assert ["note" in server.entry(n) for n in names] == [False, False]
    woke = coduck.finish(waiting, timeout=20)
    assert woke.status == 0, woke.err
    assert woke.out.splitlines()[-2] == "  the review is done now"


def test_migration_turns_a_done_note_into_a_note(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    names = ["by the reviewer", "by the author", "without a note", "open", "older"]
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, f"b{n}", {f"b{n}.txt": f"b{n}\n"}, f"Add b{n}") for n in range(2, len(names) + 1)}
    opened = {n: coduck.opened(coduck(path, "review", "new", note(f"# Review {n}\n"))) for n, path in worktrees.items()}
    server.done(opened[1]).expect_ok()
    coduck.ok(worktrees[2], *AS_SESSION, "review", "done")
    server.done(opened[3]).expect_ok()
    server.done(opened[5]).expect_ok()
    for n in worktrees:
        g.as_format_7(store, opened[n], repo.root, n)
    texts = {1: "Landed upstream in owner/demo#7.", 2: "Dropped: superseded by review 4.", 5: "Merged into main."}
    # As 0.7.0 to 0.10.0 marked a review done: with its note in review.json from the commit that marked it done on.
    for n, text in texts.items():
        stamp = g.as_format_1 if n == 5 else g.as_format_2
        stamp(repo.root, n)
        g.rewrite_history(repo.root, n, lambda record, text=text: record | ({"note": text} if record["state"] == "done" else {}), lambda event: event, lambda line: True)
    g.as_format_2(repo.root, 3)
    g.as_format_2(repo.root, 4)
    before = {n: g.read_review(repo.root, n) for n in worktrees}

    coduck.ok(repo.worktree, "state", "migrate")

    moved = {n: f"{repo.name}{n}-review-{n}" for n in worktrees}
    spans = {n: (b.review["doneHead"], b.review["doneBase"]) if b.review["state"] == "done" else (g.head(worktrees[n]), g.merge_base(repo.root, "main", g.head(worktrees[n]))) for n, b in before.items()}
    after = {n: g.read_review(store, moved[n]) for n in worktrees}
    assert {n: before[n].review.get("note") for n in worktrees} == {1: texts[1], 2: texts[2], 3: None, 4: None, 5: texts[5]}
    assert {n: a.review for n, a in after.items()} == {n: as_stored({k: v for k, v in before[n].review.items() if k != "note"} | ({"reviewers": [REVIEWER]} if n == 5 else {}), f"{repo.name}/{n}", spans[n]) for n in worktrees}
    notes = {n: list(stored(store, moved[n]).values()) for n in worktrees}
    finished = {n: before[n].review.get("finished") for n in worktrees}
    assert notes == {
        1: [{"author": REVIEWER, "role": "reviewer", "at": finished[1], "text": texts[1], "seq": 1}],
        2: [{"author": SESSION, "role": "agent", "at": finished[2], "text": texts[2], "seq": 1}],
        3: [],
        4: [],
        5: [{"author": REVIEWER, "role": "reviewer", "at": finished[5], "text": texts[5], "seq": 1}],
    }
    assert [n["text"] for n in server.review(moved[1])["notes"]] == [texts[1]]
    assert (server.entry(moved[2])["noteCount"], server.entry(moved[2])["newestNote"]) == (1, server.review(moved[2])["notes"][0])
    assert AGENT not in [n["author"] for found in notes.values() for n in found]


def test_notes_keep_the_order_they_were_added_in(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    added = [server.post(notes_url(name), {"text": text}).json["note"] for text in (PULL_REQUEST, WAITS)]
    notes = stored(store, name)
    # Both in one second, the first under the highest id there is and the second under the lowest.
    at = notes[added[0]]["at"]
    renamed = {f"notes/{nid}.json": None for nid in added} | {
        "notes/ffffffff.json": json.dumps(notes[added[0]] | {"at": at}),
        "notes/00000000.json": json.dumps(notes[added[1]] | {"at": at}),
    }
    g.rewrite_files(store, name, renamed)

    listed_entry = server.entry(name)
    shown = [line.split(" ")[1] for line in coduck.ok(repo.worktree, "review", "show").out.splitlines() if line.startswith("note ")]

    assert [n["id"] for n in server.review(name)["notes"]] == ["ffffffff", "00000000"]
    assert shown == ["ffffffff", "00000000"]
    assert (listed_entry["noteCount"], listed_entry["newestNote"]["id"]) == (2, "00000000")
    assert "notes" not in listed_entry

    third = server.post(notes_url(name), {"text": "A third fact."}).json["note"]

    assert stored(store, name)[third]["seq"] == 3


def test_the_listing_carries_how_many_notes_and_the_newest(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second_name = coduck.opened(coduck(second, "review", "new", note("# Add second\n")))
    first = server.post(notes_url(name), {"text": PULL_REQUEST}).json["note"]
    g.wait_past(acted(store, name))
    later = server.post(notes_url(name), {"text": WAITS}).json["note"]
    newest_added = server.entry(name)["newestNote"]["id"]
    g.wait_past(acted(store, name))
    server.put(notes_url(name, nid=first), {"text": PULL_REQUEST + " Merged."}).expect_ok()
    entry, without = server.entry(name), server.entry(second_name)

    assert newest_added == later
    assert (entry["noteCount"], entry["newestNote"]) == (2, server.review(name)["notes"][0])
    assert entry["newestNote"]["id"] == first
    assert (without["noteCount"], without["newestNote"]) == (0, None)


def test_a_note_that_is_no_json_refuses_its_review_and_can_be_removed(repo, coduck, server, isolated, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    g.git(other.worktree, "branch", "-m", "work")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    other_name = coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n")))
    store = sf.state_path(isolated)
    server.post(notes_url(name), {"text": WAITS}).expect_ok()
    g.rewrite_files(store, name, {"notes/12345678.json": "{not json", "notes/0abcdef0.json": "[]"})
    reason = f"review {name} holds a note 0abcdef0 that is no JSON object"

    listing = server.reviews()
    shown = coduck(repo.worktree, "review", "show")
    viewed = server.get(f"/api/reviews/{name}")

    assert [e for e in listing["reviews"] if "refused" in e] == [{"name": name, "refused": reason}]
    assert [e["name"] for e in listing["reviews"] if "refused" not in e] == [other_name]
    assert (shown.status, shown.err) == (1, f"coduck: {reason}\n")
    assert (viewed.status, viewed.json) == (409, {"error": reason})

    by_the_command = coduck(repo.worktree, "review", "note", "remove", "12345678")
    by_the_page = server.delete(notes_url(name, nid="0abcdef0"))

    assert (by_the_command.status, by_the_page.status) == (0, 200), (by_the_command.err, by_the_page.body)
    assert [n["text"] for n in stored(store, name).values()] == [WAITS]
    assert {e["name"]: e.get("refused") for e in server.reviews()["reviews"]} == {name: None, other_name: None}


def test_migration_drops_a_done_note_that_holds_no_text(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    server.done(name).expect_ok()
    g.as_format_7(store, name, repo.root, 1)
    g.as_format_2(repo.root, 1)
    g.rewrite_history(repo.root, 1, lambda record: record | ({"note": " "} if record["state"] == "done" else {}), lambda event: event, lambda line: True)

    coduck.ok(repo.worktree, "state", "migrate")

    moved = f"{repo.name}1-edit-the-guide-the-calculator-and-the-notes"
    review = g.read_review(store, moved)
    assert (review.review["format"], "note" in review.review, stored(store, moved)) == (9, False, {})
