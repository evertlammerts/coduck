"""Rules 391 and 351: every write of main is an entry of the log of actions whose one part holds its changes as
data. Applied again on a main that moved, as a replay builds it, a change lands where what it was made over still
holds; a text changed on both sides in other lines is merged by lines; what does not land is held back whole, a
batch among it, with the words the same write gets when it is made now, where it is refused at once and logs
nothing. A change a command makes is made over the value its write read. The line of what a commit on main or on a
comments ref was made over is what its entry was made over, a text given by its blob."""

import entryfixtures as ef
import gitfixtures as g
import logfixtures as lf
import statefixtures as sf
from conftest import AGENT, REVIEWER

MAIN = sf.MAIN
ORIGIN_P = "https://example.test/p"
ORIGIN_Q = "https://example.test/q"
ORIGIN_R = "https://example.test/r"
TEXT = "One.\nTwo.\nThree.\nFour.\nFive."
FILES = sf.PRODUCTS | {
    "products/3-p.md": sf.product("P", origin=ORIGIN_P),
    "issues/1-a.md": sf.issue("A", text=TEXT),
    "issues/2-b.md": sf.issue("B", state="todo"),
}
ISSUE = {"kind": "issue", "name": "1-a"}
TITLE_MOVED = "issue 1-a has another title since it was opened"
TEXT_MOVED = "issue 1-a has another text since it was opened"
STATE_MOVED = "issue 1-a has another state since it was read"


def offline(isolated):
    """The state repository of FILES, which no push reaches, and its first commit."""
    store = ef.offline(isolated, FILES)
    return store, sf.head(store)


def by_blob(value: object) -> object:
    """What an entry was made over as the line of its commit gives it, rule 351: each text by the id git gives it as
    a blob, where the entry holds the text itself for its merge."""
    if isinstance(value, dict):
        return {key: sf.blob_id(item.encode()) if key == "text" and isinstance(item, str) else by_blob(item) for key, item in value.items()}
    if isinstance(value, list):
        return [by_blob(item) for item in value]
    return value


def test_every_write_of_main_is_an_entry_whose_one_part_holds_its_changes_as_data(server, coduck, isolated, tmp_path):
    store, first = offline(isolated)
    attached = tmp_path / "notes.txt"
    attached.write_bytes(b"Notes of A.\n")

    coduck.ok(tmp_path, "issues", "set", "2-b", "state", "paused")
    server.put("/api/issues/1-a/title", {"value": "A, mine", "over": "A"}).expect_ok()
    server.changes([sf.set_change("issue", "1-a", "state", "todo", over="inbox"), sf.set_change("issue", "2-b", "title", "B, mine", over="B")]).expect_ok()
    created = coduck.ok(tmp_path, "issues", "new", "-p", "1", "-t", "Check the log").out.removeprefix("created issue ").split(",")[0]
    coduck.ok(tmp_path, "attach", "issue", "1-a", "notes.txt")
    made = ef.after(store, MAIN, first)
    logged = lf.entries()
    created_file = sf.file_at(store, f"issues/{created}.md")
    before = [(ef.subject(store, sha), ef.stamped(store, sha)) for sha in made]
    # The entry holds the bytes it attaches, so the replay reads no file.
    attached.unlink()
    theirs = ef.came_in_on_main(store, first, {"issues/2-b.md": sf.issue("B", state="todo", labels=["remote"])})
    ef.replayed(tmp_path, MAIN)
    again = ef.after(store, MAIN, theirs)

    assert [entry["kind"] for entry in logged] == ["set", "set", "set", "create", "attach"]
    assert [[part["ref"] for part in entry["parts"]] for entry in logged] == [[MAIN]] * 5
    assert [g.version_of(store, sha) for sha in made] == [entry["id"] for entry in logged]
    assert [g.commit_info(store, sha).author_name for sha in made] == [AGENT, REVIEWER, REVIEWER, AGENT, AGENT]
    assert g.commit_info(store, again[0]).parents == [theirs]
    assert [g.version_of(store, sha) for sha in again] == [entry["id"] for entry in logged]
    assert [(ef.subject(store, sha), ef.stamped(store, sha)) for sha in again] == before
    assert sf.files_at(store) == sf.files_at(store, theirs) | {
        "issues/1-a.md": sf.issue("A, mine", state="todo", text=TEXT),
        "issues/2-b.md": sf.issue("B, mine", state="paused", labels=["remote"]),
        f"issues/{created}.md": created_file,
        "assets/issues/1-a/notes.txt": "Notes of A.\n",
    }
    assert g.commit_of(store, lf.copy_of(MAIN)) == theirs
    assert lf.pending_ids(MAIN) == [entry["id"] for entry in logged]
    assert ef.held() == []


def test_a_change_of_main_made_offline_lands_on_a_main_that_moved(server, isolated, tmp_path):
    store, first = offline(isolated)

    mine = server.put("/api/issues/1-a/state", {"value": "todo", "over": "inbox"}).expect_ok().json["version"]
    theirs = ef.came_in_on_main(store, first, {"issues/1-a.md": sf.issue("A", labels=["remote"], text=TEXT)})
    ef.replayed(tmp_path, MAIN)

    assert g.commit_info(store, MAIN).parents == [theirs]
    assert g.version_of(store, MAIN) == mine
    assert sf.files_at(store) == sf.files_at(store, theirs) | {"issues/1-a.md": sf.issue("A", state="todo", labels=["remote"], text=TEXT)}
    assert g.commit_of(store, lf.copy_of(MAIN)) == theirs
    assert lf.pending_ids(MAIN) == [mine]
    assert ef.held() == []


def test_a_title_changed_on_both_sides_holds_the_second_back(server, isolated, tmp_path):
    store, first = offline(isolated)

    mine = server.put("/api/issues/1-a/title", {"value": "A, mine", "over": "A"}).expect_ok().json["version"]
    theirs = ef.came_in_on_main(store, first, {"issues/1-a.md": sf.issue("A, theirs", text=TEXT)})
    ef.replayed(tmp_path, MAIN)
    after_the_replay = sf.main(store)
    held = ef.held()
    now = server.put("/api/issues/1-a/title", {"value": "A, mine", "over": "A"})

    assert after_the_replay == theirs
    assert g.commit_of(store, lf.copy_of(MAIN)) == theirs
    assert held == [(mine, "set", ISSUE, [TITLE_MOVED])]
    assert lf.pending_ids(MAIN) == []
    # Made now, the same write is refused at once with the same words and enters no log.
    assert (now.status, now.json) == (409, {"error": TITLE_MOVED, "value": "A, theirs"})
    assert sf.main(store) == theirs
    assert lf.entry_ids() == [mine]


def test_an_issues_text_changed_on_both_sides_in_other_lines_lands_merged(server, isolated, tmp_path):
    store, first = offline(isolated)
    ours = TEXT.replace("One.", "One, mine.")
    merged = ours.replace("Five.", "Five, theirs.")

    mine = server.put("/api/issues/1-a/text", {"value": ours, "over": TEXT}).expect_ok().json["version"]
    theirs = ef.came_in_on_main(store, first, {"issues/1-a.md": sf.issue("A", text=TEXT.replace("Five.", "Five, theirs."))})
    ef.replayed(tmp_path, MAIN)
    replayed_main = sf.head(store)
    after_the_replay = sf.file_at(store, "issues/1-a.md")
    held = ef.held()
    # Made now, a text set over another text than the one main holds is merged the same way.
    now = server.put("/api/issues/1-a/text", {"value": ours.replace("Three.", "Three, mine."), "over": ours})

    assert g.commit_info(store, replayed_main).parents == [theirs]
    assert g.version_of(store, replayed_main) == mine
    assert after_the_replay == sf.issue("A", text=merged)
    assert held == []
    assert (now.status, now.json["value"]) == (200, merged.replace("Three.", "Three, mine."))
    assert g.commit_info(store, MAIN).parents == [replayed_main]
    assert sf.file_at(store, "issues/1-a.md") == sf.issue("A", text=merged.replace("Three.", "Three, mine."))


def test_an_issues_text_changed_on_both_sides_in_the_same_lines_is_held_with_gits_markers(server, isolated, tmp_path):
    store, first = offline(isolated)
    their_text = TEXT.replace("Two.", "Two, theirs.")

    mine = server.put("/api/issues/1-a/text", {"value": TEXT.replace("Two.", "Two, mine."), "over": TEXT}).expect_ok().json["version"]
    theirs = ef.came_in_on_main(store, first, {"issues/1-a.md": sf.issue("A", text=their_text)})
    ef.replayed(tmp_path, MAIN)
    after_the_replay = sf.main(store)
    held = ef.held()
    now = server.put("/api/issues/1-a/text", {"value": TEXT.replace("Two.", "Two, mine again."), "over": TEXT})

    assert after_the_replay == theirs
    assert [(eid, kind, thing, len(reasons)) for eid, kind, thing, reasons in held] == [(mine, "set", ISSUE, 1)]
    (reason,) = held[0][3]
    assert reason.startswith(TEXT_MOVED)
    assert ef.sides(reason) == {"this instance": ["Two, mine."], "the remote": ["Two, theirs."]}
    assert (now.status, sorted(now.json)) == (409, ["conflict", "error", "value"])
    assert (now.json["error"], now.json["value"]) == (TEXT_MOVED, their_text)
    assert sorted(ef.sides(now.json["conflict"]).values()) == [["Two, mine again."], ["Two, theirs."]]
    assert sf.main(store) == theirs
    assert lf.entry_ids() == [mine]


def test_an_attach_of_a_name_taken_meanwhile_is_held_back(coduck, isolated, tmp_path):
    store, first = offline(isolated)
    (tmp_path / "notes.txt").write_bytes(b"Mine.\n")

    coduck.ok(tmp_path, "attach", "issue", "1-a", "notes.txt")
    mine = g.version_of(store, MAIN)
    theirs = ef.came_in_on_main(store, first, {"assets/issues/1-a/notes.txt": "Theirs.\n"})
    ef.replayed(tmp_path, MAIN)

    assert sf.main(store) == theirs
    assert sf.file_at(store, "assets/issues/1-a/notes.txt") == "Theirs.\n"
    assert ef.held() == [(mine, "attach", ISSUE, ["issue 1-a holds another file named notes.txt already"])]


def test_an_attach_of_the_same_bytes_meanwhile_changes_nothing_and_keeps_its_version(coduck, isolated, tmp_path):
    store, first = offline(isolated)
    (tmp_path / "notes.txt").write_bytes(b"The same notes.\n")

    coduck.ok(tmp_path, "attach", "issue", "1-a", "notes.txt")
    mine = g.version_of(store, MAIN)
    theirs = ef.came_in_on_main(store, first, {"assets/issues/1-a/notes.txt": "The same notes.\n"})
    ef.replayed(tmp_path, MAIN)

    # Rule 389: a part that changes nothing on the replay still makes its commit, so that its version names one.
    assert g.commit_info(store, MAIN).parents == [theirs]
    assert g.commit_info(store, MAIN).tree == g.commit_info(store, theirs).tree
    assert g.version_of(store, MAIN) == mine
    assert ef.held() == []


def test_a_products_origin_changed_offline_lands_over_the_origin_it_replaced(server, isolated, tmp_path):
    store, first = offline(isolated)

    answer = server.put("/api/products/3-p/origin", {"value": ORIGIN_Q, "over": ORIGIN_P})
    mine = answer.expect_ok().json["version"]
    theirs = ef.came_in_on_main(store, first, {"products/3-p.md": sf.product("P, theirs", origin=ORIGIN_P)})
    ef.replayed(tmp_path, MAIN)

    assert answer.json["value"] == ORIGIN_Q
    assert g.commit_info(store, MAIN).parents == [theirs]
    assert g.version_of(store, MAIN) == mine
    assert sf.files_at(store) == sf.files_at(store, theirs) | {"products/3-p.md": sf.product("P, theirs", origin=ORIGIN_Q)}
    assert ef.held() == []


def test_a_product_and_an_origin_set_now_over_another_value_are_refused_and_log_nothing(server, isolated):
    store, first = offline(isolated)

    landed = [
        server.put("/api/issues/1-a/product", {"value": "2-coducks-page", "over": "1-coduck"}),
        server.changes([sf.set_change("product", "3-p", "origin", ORIGIN_Q, over=ORIGIN_P)]),
    ]
    written = sf.main(store)
    refused = [
        server.put("/api/issues/2-b/product", {"value": "2-coducks-page", "over": "2-coducks-page"}),
        server.put("/api/products/3-p/origin", {"value": ORIGIN_R, "over": ORIGIN_P}),
        server.changes([sf.set_change("product", "3-p", "origin", ORIGIN_R, over=ORIGIN_P)]),
    ]

    assert [answer.status for answer in landed] == [200, 200]
    assert len(ef.after(store, MAIN, first)) == 2
    assert sf.file_at(store, "issues/1-a.md") == sf.issue("A", product="2-coducks-page", text=TEXT)
    assert sf.file_at(store, "products/3-p.md") == sf.product("P", origin=ORIGIN_Q)
    assert [answer.status for answer in refused] == [409, 409, 409]
    assert sf.main(store) == written
    assert lf.entry_ids() == [answer.json["version"] for answer in landed]


def test_a_batch_that_does_not_land_is_held_back_as_a_whole(server, isolated, tmp_path):
    store, first = offline(isolated)
    batch = [sf.set_change("issue", "1-a", "state", "todo", over="inbox"), sf.set_change("issue", "2-b", "state", "complete", over="todo")]

    mine = server.changes(batch).expect_ok().json["version"]
    theirs = ef.came_in_on_main(store, first, {"issues/2-b.md": sf.issue("B", state="paused")})
    ef.replayed(tmp_path, MAIN)
    after_the_replay = sf.main(store)
    held = ef.held()
    now = server.changes(batch)

    assert after_the_replay == theirs
    assert sf.file_at(store, "issues/1-a.md") == sf.issue("A", text=TEXT)
    # Made now, the batch is refused as a whole, at once, and its words are those it is held back with.
    assert (now.status, now.json) == (409, {"error": "issue 2-b: issue 2-b has another state since it was read", "value": "paused", "change": 1})
    assert [(eid, kind, reasons) for eid, kind, _, reasons in held] == [(mine, "set", [now.json["error"]])]
    assert sf.main(store) == theirs
    assert lf.entry_ids() == [mine]


def test_a_change_a_command_makes_records_the_value_its_write_read_as_what_it_was_made_over(server, coduck, isolated, tmp_path):
    store, first = offline(isolated)

    coduck.ok(tmp_path, "issues", "set", "1-a", "state", "todo")
    coduck.ok(tmp_path, "issues", "set", "2-b", "state", "complete")
    coduck.ok(tmp_path, "products", "set", "3-p", "origin", ORIGIN_Q)
    made = ef.after(store, MAIN, first)
    versions = [g.version_of(store, sha) for sha in made]
    overs = [ef.made_over(store, sha) for sha in made]
    theirs = ef.came_in_on_main(store, first, {"issues/1-a.md": sf.issue("A", state="paused", text=TEXT), "products/3-p.md": sf.product("P", origin=ORIGIN_R)})
    ef.replayed(tmp_path, MAIN)
    their_files = sf.files_at(store, theirs)
    held = ef.held()
    # Made now over the values the commands read, the page's writes are refused with the words of what was held.
    page = [server.put("/api/issues/1-a/state", {"value": "todo", "over": "inbox"}), server.put("/api/products/3-p/origin", {"value": ORIGIN_Q, "over": ORIGIN_P})]

    assert ["inbox" in ef.leaves(overs[0]), "todo" in ef.leaves(overs[1]), ORIGIN_P in ef.leaves(overs[2])] == [True, True, True]
    assert g.commit_info(store, MAIN).parents == [theirs]
    assert g.version_of(store, MAIN) == versions[1]
    assert sf.files_at(store) == their_files | {"issues/2-b.md": sf.issue("B", state="complete")}
    assert [answer.status for answer in page] == [409, 409]
    assert page[0].json["error"] == STATE_MOVED
    assert held == [(versions[2], "set", {"kind": "product", "name": "3-p"}, [page[1].json["error"]]), (versions[0], "set", ISSUE, [STATE_MOVED])]


def test_a_create_whose_name_was_taken_meanwhile_is_held_back(coduck, isolated, tmp_path):
    store, first = offline(isolated)

    made = coduck.ok(tmp_path, "issues", "new", "-p", "1", "-t", "Check the log").out
    mine = g.version_of(store, MAIN)
    theirs = ef.came_in_on_main(store, first, {"issues/3-check-the-log.md": sf.issue("Check the log", text="Made on another instance.")})
    ef.replayed(tmp_path, MAIN)

    assert made == "created issue 3-check-the-log, inbox\n"
    assert sf.main(store) == theirs
    assert ef.held() == [(mine, "create", {"kind": "issue", "name": "3-check-the-log"}, ["issue 3-check-the-log exists: it was made on another instance"])]


def test_the_line_of_what_a_commit_on_main_or_a_comments_ref_was_made_over_is_its_entrys(server, coduck, isolated, note, tmp_path):
    store, first = offline(isolated)
    shown = server.get("/api/issues/1-a").expect_ok().json["issue"]["text"]

    server.put("/api/issues/1-a/text", {"value": TEXT.replace("Five.", "Five, changed."), "over": shown}).expect_ok()
    server.put("/api/issues/2-b/title", {"value": "B, mine", "over": "B"}).expect_ok()
    coduck.ok(tmp_path, "issues", "set", "2-b", "state", "paused")
    thread = coduck.ok(tmp_path, "issues", "comment", "1-a", note("Is five the last?")).out.split(" ")[1]
    server.comment("issues", "1-a", "reply", thread=thread, body="It is.").expect_ok()
    coduck.ok(tmp_path, "issues", "resolve", "1-a", thread)
    comments = sf.comments_ref("issues", "1-a")
    on_main = ef.after(store, MAIN, first)
    on_comments = ef.after(store, comments)
    logged = {entry["id"]: entry for entry in lf.entries()}
    parts = {sha: logged[g.version_of(store, sha)]["parts"] for sha in on_main + on_comments}
    overs = {sha: ef.made_over(store, sha) for sha in parts}

    assert shown == TEXT
    assert [[part["ref"] for part in found] for found in parts.values()] == [[MAIN]] * 3 + [[comments]] * 3
    assert list(overs.values()) == [by_blob(part["over"]) for (part,) in parts.values()]
    # A text it was made over is named by the id git gives it as a blob, and not by the text.
    assert sf.blob_id(TEXT.encode()) in ef.leaves(overs[on_main[0]])
    assert TEXT not in ef.leaves(overs[on_main[0]])
    assert "todo" in ef.leaves(overs[on_main[2]])
    assert [overs[sha] for sha in on_comments[:2]] == [{}, {}]
    assert 2 in ef.leaves(overs[on_comments[2]])
