"""Rule 56: notes, facts about a review that nobody is asked to answer, by either side, on a review of any state; and
Done, which takes no note any more."""

import json
import time
from datetime import UTC, datetime

import gitfixtures as g
from conftest import AGENT, REVIEWER, side_trailers

HOUR = 3600
SESSION = "notes-worker"
AS_SESSION = ("-n", SESSION)
PULL_REQUEST = "Pull request [owner/demo#7](https://github.com/owner/demo/pull/7), opened from `feature`."
WAITS = "Waits for review demo/2, which this branch is stacked on."
LIMIT = 10_000


def open_early(repo, redline, note, *options: str) -> None:
    """Opens the review of the fixture's branch after making its one commit an hour old."""
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    redline.ok(repo.worktree, "open", *options, note(g.DESCRIPTION))


def listed(server, repo, number: int = 1) -> dict:
    (found,) = [r for r in server.reviews()["reviews"] if (r["repo"], r["number"]) == (repo.name, number)]
    return found


def version(repo, number: int = 1) -> str:
    return g.commit_of(repo.root, f"refs/redline/{number}")


def acted(repo, number: int = 1) -> int:
    return g.committer_time(repo.root, f"refs/redline/{number}")


def notes_url(repo, number: int = 1, nid: str | None = None) -> str:
    return f"/api/reviews/{repo.name}/{number}/notes" + (f"/{nid}" if nid else "")


def stored(repo, number: int = 1) -> dict[str, dict]:
    """The notes of the review's tree, by id."""
    files = g.read_review(repo.root, number).files
    return {path.removeprefix("notes/").removesuffix(".json"): json.loads(text) for path, text in files.items() if path.startswith("notes/")}


def added_id(result) -> str:
    """The id that redline note prints for the note it added."""
    words = result.out.split()
    assert words[:2] == ["added", "note"] and len(words) == 6, result.out
    return words[2]


def lines(items: list[str]) -> str:
    return "".join(f"{item}\n" for item in items)


def test_a_note_is_added_changed_and_removed_by_either_side(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", "feature")
    before = version(repo)

    by_the_agent = redline(repo.worktree, *AS_SESSION, "note", note(PULL_REQUEST))

    assert (by_the_agent.status, by_the_agent.err) == (0, "")
    first = added_id(by_the_agent)
    assert by_the_agent.out == f"added note {first} to review 1\n"
    commit = g.commit_info(repo.root, "refs/redline/1")
    assert (commit.parents, commit.author_name, commit.message) == ([before], SESSION, f"note by {SESSION}\n\nHead: {head}\nMerge-Base: {start}\n" + lines(side_trailers("agent")))
    assert g.changed_paths(repo.root, "refs/redline/1") == {f"notes/{first}.json"}
    record = stored(repo)[first]
    assert {k: v for k, v in record.items() if k != "at"} == {"author": SESSION, "role": "agent", "text": PULL_REQUEST, "seq": 1}

    by_the_reviewer = server.post(notes_url(repo), {"text": WAITS})

    assert by_the_reviewer.status == 200, by_the_reviewer.body
    second = by_the_reviewer.json["note"]
    assert by_the_reviewer.json == {"version": version(repo), "note": second}
    assert len(second) == 8 and int(second, 16) >= 0 and second != first
    assert g.commit_info(repo.root, "refs/redline/1").message.startswith(f"note by {REVIEWER}\n")
    assert {k: v for k, v in stored(repo)[second].items() if k != "at"} == {"author": REVIEWER, "role": "reviewer", "text": WAITS, "seq": 2}

    changed = server.put(notes_url(repo, nid=first), {"text": PULL_REQUEST + " It is merged."})
    redline.ok(repo.worktree, *AS_SESSION, "note", "-e", second, note(WAITS + " It landed."))

    assert changed.status == 200, changed.body
    assert changed.json == {"version": g.history(repo.root, "refs/redline/1")[1]}
    now = stored(repo)
    assert {k: now[first][k] for k in ("author", "role", "at")} == {k: record[k] for k in ("author", "role", "at")}
    assert (now[first]["text"], now[first]["changedBy"], now[first]["changedRole"]) == (PULL_REQUEST + " It is merged.", REVIEWER, "reviewer")
    assert (now[second]["text"], now[second]["changedBy"], now[second]["changedRole"]) == (WAITS + " It landed.", SESSION, "agent")
    assert [n["id"] for n in server.review(repo.name, 1)["notes"]] == [first, second]
    assert server.review(repo.name, 1)["notes"][0] == {"id": first} | now[first]
    unchanged = version(repo)

    same_by_the_page = server.put(notes_url(repo, nid=first), {"text": PULL_REQUEST + " It is merged."})
    same_by_the_command = redline(repo.worktree, *AS_SESSION, "note", "-e", second, note(WAITS + " It landed."))

    assert (same_by_the_page.status, same_by_the_page.json) == (200, {"version": unchanged})
    assert (same_by_the_command.status, same_by_the_command.out) == (0, f"changed note {second} of review 1\n")
    assert (version(repo), stored(repo)) == (unchanged, now)

    removed = server.delete(notes_url(repo, nid=first))
    taken = redline(repo.worktree, "note", "-d", second)

    assert removed.status == 200, removed.body
    assert (taken.status, taken.out) == (0, f"removed note {second} from review 1\n")
    assert stored(repo) == {}
    assert server.review(repo.name, 1)["notes"] == []
    history = g.history(repo.root, "refs/redline/1")
    assert [g.commit_info(repo.root, sha).message.split(" by ")[0] for sha in history[:6]] == ["note"] * 6
    refs = g.refs(repo.root, "refs/redline/")

    gone = [
        server.delete(notes_url(repo, nid=first)).status,
        server.put(notes_url(repo, nid=second), {"text": "Again."}).status,
        server.put(notes_url(repo, nid="notanid"), {"text": "Again."}).status,
        redline(repo.worktree, "note", "-d", first),
        redline(repo.worktree, "note", "-e", second, note("Again.")),
    ]

    assert gone[:3] == [404, 404, 404]
    assert [(r.status, r.err) for r in gone[3:]] == [(1, f"redline: the review has no note {first}\n"), (1, f"redline: the review has no note {second}\n")]
    assert g.refs(repo.root, "refs/redline/") == refs


def test_a_note_changes_no_state_and_is_new_for_no_one(repo, redline, server, note):
    open_early(repo, redline, note)
    approved = g.branch_worktree(repo, "approved", {"approved.txt": "approved\n"}, "Add approved")
    g.restamp(approved, int(time.time()) - HOUR)
    redline.ok(approved, "open", note("# Add approved\n"))
    server.post_all(repo.name, 2, "approve").expect_ok()
    seen = {n: (version(repo, n), listed(server, repo, n)["head"]) for n in (1, 2)}

    def read(number: int) -> tuple:
        entry = listed(server, repo, number)
        return entry["status"], entry["new"]

    server.post(notes_url(repo), {"text": WAITS}).expect_ok()
    redline.ok(repo.worktree, "note", note(PULL_REQUEST))
    unreviewed = read(1)
    redline.ok(approved, "note", note(PULL_REQUEST))
    server.post(notes_url(repo, 2), {"text": WAITS}).expect_ok()
    still_approved = read(2)
    redline.ok(approved, "ready")
    nid = added_id(redline.ok(approved, "note", note("Merged upstream.")))
    server.put(notes_url(repo, 2, nid), {"text": "Merged upstream, see owner/demo#7."}).expect_ok()
    server.delete(notes_url(repo, 2, nid)).expect_ok()
    still_ready = read(2)
    news = {n: server.get(f"/api/reviews/{repo.name}/{n}/news?seenVersion={seen[n][0]}&seenHead={seen[n][1]}").json for n in (1, 2)}

    assert unreviewed == ("needs-input", ["unreviewed"])
    assert still_approved == ("approved", [])
    assert still_ready == ("ready", [])
    assert news == {1: {"commits": 0, "actions": 0}, 2: {"commits": 0, "actions": 1}}


def test_a_note_moves_the_activity_and_wakes_no_wait(repo, redline, server, note):
    open_early(repo, redline, note)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Over to you.")
    since = version(repo)
    waiting = [redline.spawn(repo.worktree, "wait", "-s", since, "-t", "4"), redline.spawn(repo.worktree, "-n", SESSION, "wait", "-s", since, "-t", "4")]
    g.wait_past(acted(repo))

    server.post(notes_url(repo), {"text": WAITS}).expect_ok()
    nid = added_id(redline.ok(repo.worktree, "note", note(PULL_REQUEST)))
    server.put(notes_url(repo, nid=nid), {"text": PULL_REQUEST + " Merged."}).expect_ok()
    noted = acted(repo)

    woke = [redline.finish(w, timeout=20) for w in waiting]
    assert [(w.status, w.out) for w in woke] == [(1, ""), (1, "")]
    assert datetime.fromisoformat(listed(server, repo)["activity"]) == datetime.fromtimestamp(noted, UTC)

    redline.ok(repo.worktree, "-n", SESSION, "note", "-d", nid)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="One more thing.")
    answered = redline(repo.worktree, "wait", "-s", since, "-t", "5")

    assert answered.status == 0, answered.err
    assert "One more thing." in answered.out
    assert "note" not in [line.split(" by ")[0] for line in answered.out.splitlines()]


def test_a_finished_review_takes_notes(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.done(repo.name, 1).expect_ok()
    record = g.read_review(repo.root, 1).review

    added = server.post(notes_url(repo), {"text": PULL_REQUEST})
    nid = added_id(redline.ok(repo.worktree, "note", "-r", "1", note(WAITS)))
    changed = server.put(notes_url(repo, nid=nid), {"text": WAITS + " It landed."})
    redline.ok(repo.worktree, "note", "-r", "1", "-d", added.json["note"])

    assert (added.status, changed.status) == (200, 200), (added.body, changed.body)
    assert [n["text"] for n in stored(repo).values()] == [WAITS + " It landed."]
    assert g.read_review(repo.root, 1).review == record
    assert listed(server, repo)["status"] is None


def test_a_note_must_hold_text_within_the_limit(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    nid = server.post(notes_url(repo), {"text": WAITS}).json["note"]
    refs = g.refs(repo.root, "refs/redline/")
    bodies = [{"text": ""}, {"text": " \n\t"}, {"text": "x" * (LIMIT + 1)}, {"text": 5}, {"text": None}, {}, {"text": "A note.", "more": 1}]

    by_the_page = [server.post(notes_url(repo), body).status for body in bodies]
    changed_by_the_page = [server.put(notes_url(repo, nid=nid), body).status for body in bodies]
    by_the_command = [redline(repo.worktree, "note", note(text)) for text in ("", "\n\n", "x" * (LIMIT + 1))]
    changed_by_the_command = redline(repo.worktree, "note", "-e", nid, note(""))
    usage = [redline(repo.worktree, "note").status, redline(repo.worktree, "note", "-d", nid, note(WAITS)).status, redline(repo.worktree, "note", "-e", nid).status, redline(repo.worktree, "note", "-e", nid, "-d", nid).status]

    assert by_the_page == changed_by_the_page == [400] * len(bodies)
    assert [(r.status, r.err) for r in by_the_command] == [(1, "redline: a note holds text\n")] * 2 + [(1, f"redline: a note holds at most {LIMIT} characters\n")]
    assert (changed_by_the_command.status, changed_by_the_command.err) == (1, "redline: a note holds text\n")
    assert usage == [2, 2, 2, 2]
    assert g.refs(repo.root, "refs/redline/") == refs

    longest = server.post(notes_url(repo), {"text": "x" * LIMIT})
    markdown = redline(repo.worktree, "note", note("# A heading\n\n- one\n- two\n\n" + "A line.\n" * 40))

    assert longest.status == 200, longest.body
    assert markdown.status == 0, markdown.err
    assert len(stored(repo)) == 3


def test_show_lists_the_notes(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(21, 22), commit=g.head(repo.worktree), body="Say which status.")
    first = added_id(redline.ok(repo.worktree, *AS_SESSION, "note", note(PULL_REQUEST + "\n\nA second paragraph.\n")))
    g.wait_past(acted(repo))
    second = server.post(notes_url(repo), {"text": WAITS}).json["note"]
    server.put(notes_url(repo, nid=first), {"text": PULL_REQUEST + " Merged.\n"}).expect_ok()
    notes = stored(repo)

    shown = redline.ok(repo.worktree, "show").out.splitlines()
    as_json = json.loads(redline.ok(repo.worktree, "show", "-j").out)
    waiting = redline.ok(repo.worktree, "show", "-u").out

    heads = [n for n, line in enumerate(shown) if line.startswith(("note ", "thread ", "conversation"))]
    assert [shown[n].split(" ")[0] for n in heads] == ["note", "note", "thread"]
    assert shown[heads[0]] == f"note {first} by {SESSION} at {notes[first]['at']}, changed by {REVIEWER} at {notes[first]['changedAt']}"
    assert shown[heads[0] + 1] == f"  {PULL_REQUEST} Merged."
    assert shown[heads[1]] == f"note {second} by {REVIEWER} at {notes[second]['at']}"
    assert shown[heads[1] + 1] == f"  {WAITS}"
    assert shown[heads[2]].startswith(f"thread {tid} ")
    assert as_json["notes"] == [{"id": first} | notes[first], {"id": second} | notes[second]]
    assert "note " not in waiting


def test_done_takes_no_note(repo, redline, server, note):
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(second, "open", note("# Add second\n"))
    refs = g.refs(repo.root, "refs/redline/")
    waiting = redline.spawn(repo.worktree, "wait", "-s", version(repo), "-t", "30")

    with_a_note = [server.post(f"/api/reviews/{repo.name}/1/done", {"note": "Landed."}).status, server.post(f"/api/reviews/{repo.name}/1/done", {"note": None}).status]
    with_a_file = redline(repo.worktree, "done", note("Landed.\n"))
    helped = redline(repo.worktree, "done", "-h").out

    assert with_a_note == [400, 400]
    assert with_a_file.status == 2
    assert "FILE" not in helped
    assert g.refs(repo.root, "refs/redline/") == refs

    by_the_page = server.post(f"/api/reviews/{repo.name}/1/done", {})
    by_the_command = redline(second, "done")

    assert by_the_page.status == 200, by_the_page.body
    assert (by_the_command.status, by_the_command.out) == (0, "review 2 is done\n")
    assert ["note" in g.read_review(repo.root, n).review for n in (1, 2)] == [False, False]
    assert ["note" in listed(server, repo, n) for n in (1, 2)] == [False, False]
    woke = redline.finish(waiting, timeout=20)
    assert woke.status == 0, woke.err
    assert woke.out.splitlines()[-2] == "  the review is done now"


def test_migration_turns_a_done_note_into_a_note(repo, redline, server, note):
    names = ["by the reviewer", "by the author", "without a note", "open", "older"]
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, f"b{n}", {f"b{n}.txt": f"b{n}\n"}, f"Add b{n}") for n in range(2, len(names) + 1)}
    for n, path in worktrees.items():
        redline.ok(path, "open", note(f"# Review {n}\n"))
    server.done(repo.name, 1).expect_ok()
    redline.ok(worktrees[2], *AS_SESSION, "done")
    server.done(repo.name, 3).expect_ok()
    server.done(repo.name, 5).expect_ok()
    texts = {1: "Landed upstream in owner/demo#7.", 2: "Dropped: superseded by review 4.", 5: "Merged into main."}
    # As 0.7.0 to 0.10.0 marked a review done: with its note in review.json from the commit that marked it done on.
    for n, text in texts.items():
        stamp = g.as_format_1 if n == 5 else g.as_format_2
        stamp(repo.root, n)
        g.rewrite_history(repo.root, n, lambda record, text=text: record | ({"note": text} if record["state"] == "done" else {}), lambda event: event, lambda line: True)
    g.as_format_2(repo.root, 3)
    g.as_format_2(repo.root, 4)
    before = {n: g.read_review(repo.root, n) for n in worktrees}

    redline.ok(repo.worktree, "migrate")

    after = {n: g.read_review(repo.root, n) for n in worktrees}
    assert {n: before[n].review.get("note") for n in worktrees} == {1: texts[1], 2: texts[2], 3: None, 4: None, 5: texts[5]}
    assert {n: a.review for n, a in after.items()} == {n: {k: v for k, v in before[n].review.items() if k != "note"} | {"format": 4} | ({"reviewers": [REVIEWER]} if n == 5 else {}) for n in worktrees}
    notes = {n: list(stored(repo, n).values()) for n in worktrees}
    finished = {n: before[n].review.get("finished") for n in worktrees}
    assert notes == {
        1: [{"author": REVIEWER, "role": "reviewer", "at": finished[1], "text": texts[1], "seq": 1}],
        2: [{"author": SESSION, "role": "agent", "at": finished[2], "text": texts[2], "seq": 1}],
        3: [],
        4: [],
        5: [{"author": REVIEWER, "role": "reviewer", "at": finished[5], "text": texts[5], "seq": 1}],
    }
    assert [n["text"] for n in server.review(repo.name, 1)["notes"]] == [texts[1]]
    assert (listed(server, repo, 2)["noteCount"], listed(server, repo, 2)["newestNote"]) == (1, server.review(repo.name, 2)["notes"][0])
    assert AGENT not in [n["author"] for found in notes.values() for n in found]


def test_notes_keep_the_order_they_were_added_in(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    added = [server.post(notes_url(repo), {"text": text}).json["note"] for text in (PULL_REQUEST, WAITS)]
    notes = stored(repo)
    # Both in one second, the first under the highest id there is and the second under the lowest.
    at = notes[added[0]]["at"]
    renamed = {f"notes/{nid}.json": None for nid in added} | {
        "notes/ffffffff.json": json.dumps(notes[added[0]] | {"at": at}),
        "notes/00000000.json": json.dumps(notes[added[1]] | {"at": at}),
    }
    g.rewrite_files(repo.root, 1, renamed)

    listed_entry = listed(server, repo)
    shown = [line.split(" ")[1] for line in redline.ok(repo.worktree, "show").out.splitlines() if line.startswith("note ")]

    assert [n["id"] for n in server.review(repo.name, 1)["notes"]] == ["ffffffff", "00000000"]
    assert shown == ["ffffffff", "00000000"]
    assert (listed_entry["noteCount"], listed_entry["newestNote"]["id"]) == (2, "00000000")
    assert "notes" not in listed_entry

    third = server.post(notes_url(repo), {"text": "A third fact."}).json["note"]

    assert stored(repo)[third]["seq"] == 3


def test_the_listing_carries_how_many_notes_and_the_newest(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    redline.ok(second, "open", note("# Add second\n"))
    first = server.post(notes_url(repo), {"text": PULL_REQUEST}).json["note"]
    g.wait_past(acted(repo))
    later = server.post(notes_url(repo), {"text": WAITS}).json["note"]
    newest_added = listed(server, repo)["newestNote"]["id"]
    g.wait_past(acted(repo))
    server.put(notes_url(repo, nid=first), {"text": PULL_REQUEST + " Merged."}).expect_ok()
    entry, without = listed(server, repo), listed(server, repo, 2)

    assert newest_added == later
    assert (entry["noteCount"], entry["newestNote"]) == (2, server.review(repo.name, 1)["notes"][0])
    assert entry["newestNote"]["id"] == first
    assert (without["noteCount"], without["newestNote"]) == (0, None)


def test_a_note_that_is_no_json_refuses_its_review_and_can_be_removed(repo, redline, server, note, tmp_path):
    other = g.make_repo(tmp_path / "others", "other")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(other.worktree, "open", note("# Change the other repo\n"))
    server.post(notes_url(repo), {"text": WAITS}).expect_ok()
    g.rewrite_files(repo.root, 1, {"notes/12345678.json": "{not json", "notes/0abcdef0.json": "[]"})
    reason = f"review 1 of {repo.name} holds a note 0abcdef0 that is no JSON object"

    listing = server.reviews()
    shown = redline(repo.worktree, "show")
    viewed = server.get(f"/api/reviews/{repo.name}/1")

    assert {r["name"]: r["refused"] for r in listing["repos"]} == {repo.name: reason, "other": None}
    assert [(r["repo"], r["number"]) for r in listing["reviews"]] == [("other", 1)]
    assert (shown.status, shown.err) == (1, f"redline: {reason}\n")
    assert (viewed.status, viewed.json) == (409, {"error": reason})

    by_the_command = redline(repo.worktree, "note", "-d", "12345678")
    by_the_page = server.delete(notes_url(repo, nid="0abcdef0"))

    assert (by_the_command.status, by_the_page.status) == (0, 200), (by_the_command.err, by_the_page.body)
    assert [n["text"] for n in stored(repo).values()] == [WAITS]
    assert {r["name"]: r["refused"] for r in server.reviews()["repos"]} == {repo.name: None, "other": None}


def test_migration_drops_a_done_note_that_holds_no_text(repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server.done(repo.name, 1).expect_ok()
    g.as_format_2(repo.root, 1)
    g.rewrite_history(repo.root, 1, lambda record: record | ({"note": " "} if record["state"] == "done" else {}), lambda event: event, lambda line: True)

    redline.ok(repo.worktree, "migrate")

    review = g.read_review(repo.root, 1)
    assert (review.review["format"], "note" in review.review, stored(repo)) == (4, False, {})
