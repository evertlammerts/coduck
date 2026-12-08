"""What the server keeps between requests, rule 428, against a fresh read: the catalog made from the one before and
what a move of main or of the review refs changed, the stamps of the comments refs kept by commit and the attaches
kept with the catalog's commit, after every kind of write; readers at once that follow a move once; and the clone the
listing chooses for each review, which must be the one clone_of chooses, rule 360."""

from __future__ import annotations

import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path

import gitfixtures as g
import statefixtures as sf
from coduck import assets, clones, comments, common, issues, review
from coduck import git as coduck_git
from coduck import state as store
from conftest import AGENT, PRODUCT, REVIEWER
from statecases import EmptyFolder, Link

AUTHOR = common.Writer(AGENT, common.AGENT)
EVA = common.Writer(REVIEWER, common.REVIEWER)
MAIN = "refs/heads/main"
DERIVED = ("problems", "reviewed_by", "reviewed_through", "projects_of", "parents_of", "blocking", "boards_of", "attached")
THINGS = {
    "products/2-the-page.md": sf.product("The page"),
    "projects/1-board.md": sf.project("Board", issues=["1-a", "2-b"]),
    "issues/1-a.md": sf.issue("A", state="todo", children=["2-b"], blocked_by=["9"]),
    "issues/2-b.md": sf.issue("B"),
    # A reference to an id no issue has yet, whose hint a new issue of that id gives.
    "issues/3-c.md": sf.issue("C", state="in progress", blocked_by=["4"]),
}


def seen(cat: issues.Catalog) -> dict:
    """What a catalog holds and what is derived from it, with the order of its things and of its review refs."""
    return {"catalog": cat, "order": {kind: list(held) for kind, held in cat.things.items()}, "tips": list(cat.tips.items())} | {part: getattr(cat, part) for part in DERIVED}


def answers(cat: issues.Catalog) -> dict:
    """What the routes of the lists answer from a catalog."""
    return {
        "feed": issues.feed(cat, ["1-board"]),
        "lists": [issues.listing(kind, cat) for kind in issues.KINDS],
        "views": [issues.one("issue", name, cat) for name in sorted(cat.things["issue"])],
        "search": issues.search(cat, "a"),
        "problems": issues.problems_view(cat),
        "reviews": review.listing(cat),
    }


def fresh_commented(where: Path) -> dict[str, store.Stamp]:
    """The stamps of the comments refs read from git alone, nothing kept."""
    heads = g.refs(where, issues.COMMENTS)
    return {name.removeprefix(issues.COMMENTS): store.stamped(*coduck_git.commit_stamps(where, [sha])[sha]) for name, sha in heads.items()}


def by_hand(path: Path, files: dict, parents: list[str] | None = None, when: int = sf.T1) -> str:
    """A commit on main made by hand of the files over main's tree, on the parents given, main by default."""
    old = g.commit_of(path, MAIN)
    commit = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, sf.entries_at(path, old), files)), parents or [old], "Change by hand\n", sf.HAND, when)
    g.git(path, "update-ref", MAIN, commit, old)
    return commit


def checked(path: Path, reading: Callable[[store.Snapshot], issues.Catalog] = issues.catalog) -> issues.Catalog:
    """The server's catalog now, after it held one, checked against a catalog read anew: what it holds, what the
    lists answer from it, and the stamps of the comments refs."""
    kept = issues.current()
    fresh = reading(store.read())
    assert seen(kept) == seen(fresh)
    assert answers(kept) == answers(fresh)
    assert issues.commented(path) == fresh_commented(path)
    return kept


def counted_reads(monkeypatch) -> list[str]:
    """The commits at which the catalog is read anew from here on."""
    reads: list[str] = []
    reading = issues.catalog

    def counted(snapshot, stamps=True):
        reads.append(snapshot.commit)
        return reading(snapshot, stamps)

    monkeypatch.setattr(issues, "catalog", counted)
    return reads


def merged_by_hand(path: Path) -> None:
    """A merge on main made by hand, of a commit beside main's newest one that adds an issue."""
    old, base = g.commit_of(path, MAIN), g.commit_of(path, f"{MAIN}~1")
    added = {"issues/6-f.md": sf.issue("F")}
    side = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, sf.entries_at(path, base), added)), [base], "Add F aside\n", "Side Writer", sf.T0)
    by_hand(path, added, [old, side])


def test_every_answer_of_what_the_server_keeps_is_the_one_a_fresh_read_gives(repo, isolated, monkeypatch):
    path = sf.state_path(isolated)
    sf.hand_commit(path, THINGS)
    clone = repo.git_dir.resolve()
    name = review.open_review(clone, g.BRANCH, "main", g.DESCRIPTION, AUTHOR, PRODUCT)
    reading = issues.catalog
    reads: list[str] = []

    def counted(snapshot, stamps=True):
        reads.append(snapshot.commit)
        return reading(snapshot, stamps)

    monkeypatch.setattr(issues, "catalog", counted)
    issues.current()
    held = issues.current()
    answers(held)

    def topic() -> None:
        g.branch_worktree(repo, "topic", {"notes.txt": "a topic\n"}, "Start a topic")
        review.open_review(clone, "topic", "main", g.DESCRIPTION, AUTHOR, PRODUCT)

    def replied() -> None:
        review.act(review.place_of(name), EVA, "reply", review.action_of({"kind": "reply", "thread": "conversation", "body": "Looked at it."}))

    def review_back() -> None:
        ref = g.review_ref(name)
        g.git(path, "update-ref", ref, g.commit_of(path, f"{ref}~1"))

    def two_by_hand() -> None:
        by_hand(path, {"issues/2-b.md": sf.issue("B, twice")})
        by_hand(path, {"projects/1-board.md": sf.project("Board", issues=["2-b"])})

    # Each write, and whether the catalog after it is read anew, where only a fresh read can say what it changed.
    writes: list[tuple[str, Callable[[], object], bool]] = [
        ("a new issue", lambda: issues.create_issue(AUTHOR, "D", "", product=PRODUCT), False),
        ("a changed issue", lambda: issues.set_value(EVA, "issue", "2-b", "state", "todo"), False),
        ("a comment", lambda: comments.act(EVA, "issue", "1-a", {"kind": "thread", "body": "Is this so?"}), False),
        ("a second comment", lambda: comments.act(AUTHOR, "project", "1-board", {"kind": "thread", "body": "And this?"}), False),
        ("an attach", lambda: assets.attach(AUTHOR, "issue", "1-a", "shot.png", b"a picture"), False),
        ("a review opened", topic, False),
        ("a review written", replied, False),
        ("a review labelled", lambda: review.change_labels(review.place_of(name), EVA, ["bug"]), False),
        ("a review whose branch moved", lambda: g.commit_files(repo.worktree, {"notes.txt": "moved on\n"}, "Move the branch on"), False),
        ("an issue changed by hand", lambda: by_hand(path, {"issues/2-b.md": sf.issue("B, by hand", state="paused")}), False),
        ("an issue taken away by hand", lambda: by_hand(path, {"issues/3-c.md": None}), False),
        ("a link where an issue goes", lambda: by_hand(path, {"issues/5-e.md": Link("1-a.md")}), False),
        ("a review ref moved back by hand", review_back, False),
        ("two commits by hand", two_by_hand, False),
        ("a merge by hand", lambda: merged_by_hand(path), True),
        ("main moved back by hand", lambda: g.git(path, "update-ref", MAIN, g.commit_of(path, f"{MAIN}~1")), True),
        ("a file that is no thing's", lambda: by_hand(path, {"issues/notes.txt": "loose\n"}), True),
        ("a folder named as an issue's file", lambda: by_hand(path, {"issues/7-g.md/inner.txt": "inside\n"}), True),
        ("a file where the products go", lambda: by_hand(path, {"products/1-coduck.md": None, "products/2-the-page.md": None, "products": "no folder\n"}), True),
        # Last, since a commit by hand over a tree keeps no empty folder of it.
        ("an empty folder", lambda: by_hand(path, {"projects/inner": EmptyFolder()}), True),
    ]
    anew = []
    for _, write, _ in writes:
        write()
        before = len(reads)
        kept = issues.current()
        anew.append(len(reads) > before)
        fresh = reading(store.read())

        assert seen(kept) == seen(fresh)
        assert answers(kept) == answers(fresh)
        assert issues.commented(path) == fresh_commented(path)
    assert anew == [expected for *_, expected in writes]


def test_the_comments_stamps_are_read_only_for_newest_commits_not_read_before(isolated, monkeypatch):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B")})
    path = sf.state_path(isolated)
    comments.act(AUTHOR, "issue", "1-a", {"kind": "thread", "body": "Is this still so?"})
    first = issues.commented(path)
    asked: list[list[str]] = []
    stamping = coduck_git.commit_stamps

    def counted(git_dir, tips):
        asked.append(list(tips))
        return stamping(git_dir, tips)

    monkeypatch.setattr(coduck_git, "commit_stamps", counted)
    again = issues.commented(path)
    comments.act(EVA, "issue", "2-b", {"kind": "thread", "body": "And this one?"})
    after = issues.commented(path)

    assert again == first
    assert asked == [[], [g.commit_of(path, sf.comments_ref("issues", "2-b"))]]
    assert (after["issues/1-a"], after["issues/2-b"].by) == (first["issues/1-a"], REVIEWER)
    assert after == fresh_commented(path)


def test_readers_at_once_after_a_move_follow_the_catalog_once(isolated, monkeypatch):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A")})
    path = sf.state_path(isolated)
    issues.current()
    moved = sf.hand_commit(path, {"issues/2-b.md": sf.issue("B")})
    follows: list[str] = []
    following = issues.followed

    def slow(cat, where, main, tips):
        follows.append(main)
        time.sleep(0.2)
        return following(cat, where, main, tips)

    monkeypatch.setattr(issues, "followed", slow)
    got: list[issues.Catalog] = []
    readers = [threading.Thread(target=lambda: got.append(issues.current())) for _ in range(4)]
    for reader in readers:
        reader.start()
    for reader in readers:
        reader.join(10)

    assert follows == [moved]
    assert len(got) == 4 and all(cat is got[0] for cat in got)
    assert seen(got[0]) == seen(issues.catalog(store.read()))


def test_the_listing_chooses_each_reviews_clone_as_clone_of_does(repo, isolated, tmp_path):
    path = sf.state_path(isolated)
    sf.hand_commit(path, {"products/2-the-page.md": sf.product("The page")})
    # A clone registered first that keeps an old branch of the review's name, on a line of its own.
    old = g.make_repo(tmp_path / "old", "old")
    g.git(old.worktree, "checkout", "-q", "-B", g.BRANCH, "main")
    g.commit_files(old.worktree, {"old.txt": "an old line\n"}, "Keep an old line", when=sf.T0)
    clones.add(PRODUCT, old.git_dir.resolve())
    clone = repo.git_dir.resolve()
    first = review.open_review(clone, g.BRANCH, "main", g.DESCRIPTION, AUTHOR, PRODUCT)
    # The branch of a review gone from every clone, its head held by the old clone, which fetched it, and by this one.
    kept = g.branch_worktree(repo, "kept", {"notes.txt": "kept\n"}, "Keep this")
    held = review.open_review(clone, "kept", "main", g.DESCRIPTION, AUTHOR, PRODUCT)
    g.git(old.root, "fetch", "-q", str(repo.root), "kept:refs/remotes/up/kept")
    g.remove_worktree(repo, kept)
    g.git(repo.root, "branch", "-q", "-D", "kept")
    # A review named before 1.5.0 given another product, whose clones the registry lists under the product it had.
    g.branch_worktree(repo, "paged", {"notes.txt": "paged\n"}, "Page it")
    paged = g.named_before(path, review.open_review(clone, "paged", "main", g.DESCRIPTION, AUTHOR, PRODUCT))
    review.change_product(review.place_of(paged), EVA, "2-the-page")
    # A review whose one clone is gone.
    lost = g.make_repo(tmp_path / "lost", "lost")
    g.branch_worktree(lost, "lost", {"notes.txt": "lost\n"}, "Lose it")
    gone = review.open_review(lost.git_dir.resolve(), "lost", "main", g.DESCRIPTION, AUTHOR, PRODUCT)
    shutil.rmtree(lost.root)
    expected = {first: clone, held: old.git_dir.resolve(), paged: clone, gone: None}

    records = {name: g.read_review(path, name).review for name in expected}
    one_by_one = {name: review.clone_of(record) for name, record in records.items()}
    listed = {entry["name"]: entry["clone"] for entry in review.listing()["reviews"]}
    with coduck_git.remembering(), coduck_git.operation():
        in_one_operation = {entry["name"]: entry["clone"] for entry in review.listing(issues.current())["reviews"]}
        placed = {name: review.place_of(name).clone for name in expected}

    assert one_by_one == expected
    assert placed == expected
    assert listed == in_one_operation == {name: None if found is None else {"path": str(found)} for name, found in expected.items()}


def test_a_move_of_more_commits_than_followed_is_read_anew_and_one_of_as_many_is_followed(repo, isolated, monkeypatch):
    path = sf.state_path(isolated)
    sf.hand_commit(path, THINGS)
    review.open_review(repo.git_dir.resolve(), g.BRANCH, "main", g.DESCRIPTION, AUTHOR, PRODUCT)
    issues.current()
    reads = counted_reads(monkeypatch)

    def moved(count: int, since: int) -> None:
        for n in range(since, since + count):
            by_hand(path, {f"issues/{1 + n % 2}-{'ab'[n % 2]}.md": sf.issue(f"Changed {n}"), f"issues/{10 + n}-new.md": sf.issue(f"New {n}")}, when=sf.T1 + n)

    moved(issues.FOLLOWED, 0)
    checked(path)
    followed = list(reads)
    moved(issues.FOLLOWED + 1, issues.FOLLOWED)
    checked(path)

    assert (followed, reads) == ([], [g.commit_of(path, MAIN)])


def test_a_review_ref_deleted_by_hand_and_made_again_reads_as_a_fresh_read(repo, isolated):
    path = sf.state_path(isolated)
    clone = repo.git_dir.resolve()
    first = review.open_review(clone, g.BRANCH, "main", g.DESCRIPTION, AUTHOR, PRODUCT)
    g.branch_worktree(repo, "topic", {"notes.txt": "a topic\n"}, "Start a topic")
    second = review.open_review(clone, "topic", "main", g.DESCRIPTION, AUTHOR, PRODUCT)
    review.change_labels(review.place_of(second), EVA, ["bug"])
    ref = g.review_ref(second)
    tip, older = g.commit_of(path, ref), g.commit_of(path, f"{ref}~1")
    issues.current()

    g.git(path, "update-ref", "-d", ref)
    gone = checked(path)
    g.git(path, "update-ref", ref, tip)
    back = checked(path)
    # Both moves between two requests, the ref made again at an older commit of its own.
    g.git(path, "update-ref", "-d", ref)
    g.git(path, "update-ref", ref, older)
    again = checked(path)

    assert (list(gone.reviews), list(back.reviews), list(again.reviews)) == ([first], [first, second], [first, second])
    assert (back.reviews[second]["labels"], again.reviews[second]["labels"]) == (["bug"], [])


def test_a_record_this_version_cannot_read_is_refused_while_it_is_there_and_read_again_after(repo, isolated):
    path = sf.state_path(isolated)
    name = review.open_review(repo.git_dir.resolve(), g.BRANCH, "main", g.DESCRIPTION, AUTHOR, PRODUCT)
    ref = g.review_ref(name)
    tip = g.commit_of(path, ref)
    newer = issues.REVIEW_FORMAT + 1
    words = f"review {name} is in format {newer}, written by a newer CoDuck"
    issues.current()

    # The ref is put back before the test ends, whatever it found, since the check of every test's refs reads it.
    try:
        g.rewrite_review(path, name, g.read_review(path, name).review | {"format": newer})
        refused = checked(path)
    finally:
        g.git(path, "update-ref", ref, tip)
    read = checked(path)

    assert ([problem.words for problem in refused.problems if problem.group == "review"], list(refused.reviews)) == ([words], [])
    assert review.listing(refused)["reviews"] == [{"name": name, "refused": words}]
    assert ([problem for problem in read.problems if problem.group == "review"], list(read.reviews)) == ([], [name])
    assert "refused" not in review.listing(read)["reviews"][0]


def test_a_things_file_made_a_folder_and_a_file_again_reads_as_a_fresh_read(repo, isolated):
    path = sf.state_path(isolated)
    sf.hand_commit(path, THINGS)
    folder = {"issues/2-b.md": None, "issues/2-b.md/inner.txt": "inside\n"}

    def file(text: str) -> dict:
        return {"issues/2-b.md/inner.txt": None, "issues/2-b.md": text}

    issues.current()
    by_hand(path, folder, when=sf.T1 + 1)
    made = checked(path)
    by_hand(path, file(sf.issue("B, back")), when=sf.T1 + 2)
    checked(path)
    # Two moves between two requests, back to the same bytes and then to others.
    by_hand(path, folder, when=sf.T1 + 3)
    by_hand(path, file(sf.issue("B, back")), when=sf.T1 + 4)
    same = checked(path)
    by_hand(path, folder, when=sf.T1 + 5)
    by_hand(path, file(sf.issue("B, once more")), when=sf.T1 + 6)
    other = checked(path)

    assert ("2-b" in made.things["issue"], "2-b" in made.taken["issue"]) == (False, True)
    assert (same.things["issue"]["2-b"].title, same.stamps["issues/2-b.md"][0].at) == ("B, back", sf.iso(sf.T1 + 4))
    assert (other.things["issue"]["2-b"].title, "issues/2-b.md/inner.txt" in other.stamps) == ("B, once more", False)
