"""Rules 351, 354, 355 and 360, past what the oracle reaches: a head recorded before an author's write that is then
refused stays recorded, a clone that lacks a review's merge base fails no listing, the version of the listing moves
with every clone a review is read in, and a changed note names the text it replaced by its blob."""

import json
import shutil

import pytest

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from coduck import clones, review
from conftest import AGENT, REVIEWER

FIFTH = {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}
# A long option of git, built so that no double hyphen stands in this file.
DEPTH = "-" * 2 + "depth"


def recorded(store, name: str) -> tuple[str | None, str | None]:
    record = g.read_review(store, name).review
    return record["head"], record["mergeBase"]


def subjects(store, name: str, count: int) -> list[str]:
    return [g.commit_info(store, sha).message.split("\n")[0] for sha in g.history(store, g.review_ref(name))[:count]]


@pytest.mark.parametrize(
    ("args", "words"),
    [
        (("review", "ready"), "needs input; the ready signal is given on a review that is approved"),
        (("review", "reply", "0000aaaa"), "0000aaaa"),
    ],
    ids=["a ready the new head refuses", "a reply to no thread"],
)
def test_a_head_recorded_before_a_refused_write_stays_recorded(repo, coduck, server, isolated, note, args, words):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    start = g.merge_base(repo.root, "main", g.BRANCH)
    server.post_all(name, "approve").expect_ok()
    # The branch rewritten, which no turn of the server records and the author's write records first (rule 354).
    later = g.replace_last_commit(repo.worktree, FIFTH, "Add a fifth note")
    message = [note("A message.")] if args[1] == "reply" else []

    refused = coduck(repo.worktree, *args, *message)
    shown = json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)

    assert (refused.status, words in refused.err) == (1, True), refused.err
    assert recorded(store, name) == (later, start)
    assert subjects(store, name, 2) == [f"head by {AGENT}", f"post by {REVIEWER}"]
    assert shown["status"] == "needs-input"


def test_a_clone_that_lacks_the_merge_base_fails_no_listing(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second = coduck.opened(coduck(g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second"), "review", "new", note("# Add second\n")))
    head = g.head(repo.worktree)
    shallow = tmp_path / "shallow"
    g.git(tmp_path, "clone", "-q", DEPTH, "1", "-b", g.BRANCH, f"file://{repo.root}", str(shallow))
    g.git(shallow, "checkout", "-q", "-d")
    g.git(shallow, "branch", "-q", "-D", g.BRANCH)
    coduck.ok(shallow, "product", "register", sf.REVIEWED_PRODUCT)
    shutil.rmtree(repo.root.parent)

    answer = server.get("/api/reviews")

    assert answer.status == 200, answer.body
    rows = {row["name"]: row for row in answer.json["reviews"]}
    assert (rows[name]["head"], rows[name]["relation"]) == (head, "same")
    assert rows[second]["clone"] is None


def test_the_listing_version_moves_with_a_clone_listed_under_another_product(repo, coduck, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    product = g.read_review(sf.state_path(isolated), name).review["product"]
    registry = clones.read()
    clones.save({"9-elsewhere": registry.pop(product)} | registry)
    assert review.clone_of(g.read_review(sf.state_path(isolated), name).review) is not None
    before = review.listing_version()["version"]

    g.commit_files(repo.worktree, FIFTH, "Add a fifth note")

    assert review.listing_version()["version"] != before


def test_a_changed_note_names_the_text_it_replaced_by_its_blob(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    text = "The guide is ready for a second look.\n" * 40
    added = server.post(f"{server.at(name)}/notes", {"text": text}).expect_ok().json["note"]

    server.put(f"{server.at(name)}/notes/{added}", {"text": "The guide had its second look."}).expect_ok()
    _, over, _ = st.parts_of(g.commit_info(store, g.review_ref(name)).message)

    assert over == {"text": sf.blob_id(text.encode())}
