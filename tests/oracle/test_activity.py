"""Rules 178 and 200 to 202: an issue's latest activity is the newest of the last change of its file on main and the
newest commit on its comments ref; a project's is the newest of its file's last change, of the last change of each
issue on its board, and of the newest commit on the comments refs of the project and of those issues; a review's is
as it was. Every row and view of issues and projects carries it as `activity`, a stamp as `changed` is or null, and
an issue's row carries `projects`, those whose board holds it directly or through the issues it is a part of. A
comment still moves no version of main and changes no review, and a comments ref this version cannot read counts by
its newest commit."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path

import gitfixtures as g
import statefixtures as sf
from conftest import AGENT, REVIEWER
from statecases import F

ISSUE, OTHER, MERGED = "1-the-feed-counts-twice", "2-the-pager-is-off-by-one", "3-brought-in-by-a-merge"
FILES = sf.PRODUCTS | {
    f"issues/{ISSUE}.md": sf.issue("The feed counts twice", state="todo"),
    f"issues/{OTHER}.md": sf.issue("The pager is off by one", state="todo"),
}
SESSION = "fork-session"


def listing(server, folder: str) -> dict:
    return server.get(f"/api/{folder}").expect_ok().json


def rows(server, folder: str) -> dict[str, dict]:
    return {row["name"]: row for row in listing(server, folder)[folder]}


def tip_stamp(store: Path, folder: str, name: str, by: str, role: str | None) -> dict:
    """The stamp of the newest commit on the comments ref of the thing, by the author time of that commit."""
    return sf.stamp(g.author_time(store, sf.comments_ref(folder, name)), by, role)


def first_word(store: Path, folder: str, name: str) -> str:
    return g.commit_info(store, sf.comments_ref(folder, name)).message.split(" ")[0]


def merged_in(store: Path, files: dict[str, str]) -> str:
    """Adds the files to main by a merge alone, of main and a commit that changes nothing, so that no commit but a
    merge ever added them and they have no stamp."""
    old = g.commit_of(store, sf.MAIN)
    entries = sf.entries_at(store, old)
    side = sf.make_commit(store, sf.tree_of(store, entries), [old], "Keep the files as they are\n", sf.HAND, sf.T1)
    merge = sf.make_commit(store, sf.tree_of(store, sf.with_files(store, entries, files)), [old, side], "Merge a side line\n", sf.HAND, sf.T1)
    g.git(store, "update-ref", sf.MAIN, merge, old)
    return merge


def by_hand_on_comments(store: Path, folder: str, name: str, files: dict[str, str | None], when: int) -> str:
    """Commits the files on the comments ref of the thing as another program would, None taking one away; answers
    the new tip."""
    ref = sf.comments_ref(folder, name)
    old = g.commit_of(store, ref)
    new = sf.make_commit(store, sf.tree_of(store, sf.with_files(store, sf.entries_at(store, old), files)), [old], "Change the comments by hand\n", sf.HAND, when)
    g.git(store, "update-ref", ref, new, old)
    return new


def test_a_comment_moves_an_issues_activity_and_not_its_changed(server, isolated):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    merged_in(store, {f"issues/{MERGED}.md": sf.issue("Brought in by a merge", state="todo")})
    before = listing(server, "issues")

    server.new_comment("issues", ISSUE, "Does the count hold the inbox?")
    server.new_comment("issues", MERGED, "Where did this issue come from?")
    commented = listing(server, "issues")
    view = server.get(f"/api/issues/{ISSUE}").expect_ok().json["issue"]
    found = server.get("/api/search?q=feed+counts").expect_ok().json["issues"]
    later = int(time.time()) + 3600
    sf.hand_commit(store, {f"issues/{ISSUE}.md": sf.issue("The feed counts twice", state="in progress")}, when=later)
    changed = rows(server, "issues")

    def stamps(answer: dict) -> dict:
        return {row["name"]: (row["changed"], row["activity"]) for row in answer["issues"]}

    on_issue = tip_stamp(store, "issues", ISSUE, REVIEWER, "reviewer")
    assert commented["version"] == before["version"]
    assert stamps(before) == {ISSUE: (sf.stamp(sf.T0), sf.stamp(sf.T0)), OTHER: (sf.stamp(sf.T0), sf.stamp(sf.T0)), MERGED: (None, None)}
    assert stamps(commented) == {
        ISSUE: (sf.stamp(sf.T0), on_issue),
        OTHER: (sf.stamp(sf.T0), sf.stamp(sf.T0)),
        MERGED: (None, tip_stamp(store, "issues", MERGED, REVIEWER, "reviewer")),
    }
    assert (view["changed"], view["activity"]) == (sf.stamp(sf.T0), on_issue)
    assert [(row["name"], row["activity"]) for row in found] == [(ISSUE, on_issue)]
    # The newest of the two wins: here a change of the file an hour after the comment.
    assert (changed[ISSUE]["changed"], changed[ISSUE]["activity"]) == (sf.stamp(later), sf.stamp(later))


def test_a_reply_a_resolve_and_a_reopen_move_it_and_name_the_writer(coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    tid = server.new_comment("issues", ISSUE, "Which of the two counts is right?")
    seen = [(first_word(store, "issues", ISSUE), rows(server, "issues")[ISSUE]["activity"], tip_stamp(store, "issues", ISSUE, REVIEWER, "reviewer"))]
    actions = [
        (lambda: coduck.ok(tmp_path, "issue", "reply", "1", tid, note("The one without the inbox.")), AGENT, "agent"),
        (lambda: server.comment("issues", ISSUE, "resolve", thread=tid).expect_ok(), REVIEWER, "reviewer"),
        (lambda: coduck.ok(tmp_path, "issue", "reopen", "1", tid), AGENT, "agent"),
        (lambda: coduck.ok(tmp_path, "-n", SESSION, "issue", "reply", "-w", "1", tid, note("Posted for the reviewer.")), REVIEWER, "reviewer"),
    ]

    for act, by, role in actions:
        act()
        seen.append((first_word(store, "issues", ISSUE), rows(server, "issues")[ISSUE]["activity"], tip_stamp(store, "issues", ISSUE, by, role)))

    assert [word for word, _, _ in seen] == ["comment", "reply", "resolve", "reopen", "reply"]
    assert [shown for _, shown, _ in seen] == [stamped for _, _, stamped in seen]
    assert [(shown["by"], shown["role"]) for _, shown, _ in seen] == [(REVIEWER, "reviewer"), (AGENT, "agent"), (REVIEWER, "reviewer"), (AGENT, "agent"), (REVIEWER, "reviewer")]
    assert rows(server, "issues")[OTHER]["activity"] == sf.stamp(sf.T0)


BOARD, FEED, PAGER = "1-the-board", "2-the-feed", "3-the-pager"
PARENT, CHILD, LONE = "1-draw-the-board", "2-draw-the-cards", "3-page-the-rows"
BOARDS = sf.PRODUCTS | {
    f"projects/{BOARD}.md": sf.project("The board", issues=[PARENT]),
    f"projects/{FEED}.md": sf.project("The feed", issues=[CHILD]),
    f"projects/{PAGER}.md": sf.project("The pager", issues=[LONE]),
    f"issues/{PARENT}.md": sf.issue("Draw the board", state="todo", children=[CHILD]),
    f"issues/{CHILD}.md": sf.issue("Draw the cards", state="todo"),
    f"issues/{LONE}.md": sf.issue("Page the rows", state="todo"),
}


def test_a_comment_on_an_issue_of_the_board_moves_the_projects_activity(coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, BOARDS)
    store = sf.state_path(isolated)
    server.put(f"/api/pins/{BOARD}", {}).expect_ok()
    before = rows(server, "projects")

    server.new_comment("issues", CHILD, "Do the cards keep their order?")
    on_child = rows(server, "projects")
    issues = rows(server, "issues")
    coduck.ok(tmp_path, "project", "comment", "3", note("The pager waits for the board."))
    on_project = rows(server, "projects")
    view = server.get(f"/api/projects/{BOARD}").expect_ok().json["project"]
    pinned = server.get("/api/feed").expect_ok().json["pins"]
    found = server.get("/api/search?q=the+board").expect_ok().json["projects"]

    def stamps(answer: dict) -> dict:
        return {name: (row["changed"], row["active"], row["activity"]) for name, row in answer.items()}

    t0 = sf.stamp(sf.T0)
    child = tip_stamp(store, "issues", CHILD, REVIEWER, "reviewer")
    own = tip_stamp(store, "projects", PAGER, AGENT, "agent")
    assert stamps(before) == {BOARD: (t0, t0, t0), FEED: (t0, t0, t0), PAGER: (t0, t0, t0)}
    # The child stands on the board through its parent and on the feed directly; the pager holds neither.
    assert stamps(on_child) == {BOARD: (t0, t0, child), FEED: (t0, t0, child), PAGER: (t0, t0, t0)}
    assert stamps(on_project) == {BOARD: (t0, t0, child), FEED: (t0, t0, child), PAGER: (t0, t0, own)}
    # A comment on an issue moves that issue alone, never the issue it is a part of.
    assert {name: row["activity"] for name, row in issues.items()} == {PARENT: t0, CHILD: child, LONE: t0}
    assert (view["active"], view["activity"]) == (t0, child)
    assert [(pin["name"], pin["project"]["activity"]) for pin in pinned] == [(BOARD, child)]
    assert [(row["name"], row["activity"]) for row in found] == [(BOARD, child)]


def test_a_note_moves_a_reviews_activity_and_a_run_specification_does_not(repo, coduck, server, isolated, note):
    held = "1-review-the-feed"
    sf.seed(isolated, sf.REVIEWED | {f"issues/{held}.md": sf.issue("Review the feed", state="todo")})
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-c", held, note(g.DESCRIPTION)))
    store = sf.state_path(isolated)

    def acted() -> int:
        return g.committer_time(store, g.review_ref(name))

    def activity() -> datetime:
        return datetime.fromisoformat(server.entry(name)["activity"])

    opened = activity()
    g.wait_past(acted())
    server.post(f"/api/reviews/{name}/specs", {"name": "plain 3.13", "python": "3.13", "requirements": []}).expect_ok()
    after_a_spec = activity()
    g.wait_past(acted())
    tip = g.commit_of(store, g.review_ref(name))
    server.new_comment("issues", held, "Is the review of the feed done?")
    after_a_comment = activity()
    untouched = g.commit_of(store, g.review_ref(name))
    issue = rows(server, "issues")[held]
    coduck.ok(repo.worktree, "review", "note", "add", note("The feed is drawn by shell.js."))
    after_a_note = activity()

    assert opened == after_a_spec == after_a_comment
    assert untouched == tip
    assert after_a_note > opened
    assert after_a_note == datetime.fromtimestamp(acted(), UTC)
    assert issue["activity"] == tip_stamp(store, "issues", held, REVIEWER, "reviewer")
    assert issue["activity"] != issue["changed"]


TOP, CLOSED_ONE, BROKEN = "2-the-board", "10-the-feed", "3-a-broken-board"
TREE = sf.PRODUCTS | {
    f"projects/{TOP}.md": sf.project("The board", issues=["11-parent", "30-direct", "61-broken-parent", "80-in-the-inbox", "21-grandchild"]),
    f"projects/{CLOSED_ONE}.md": sf.project("The feed", state="closed", issues=["12-other-parent", "41-loop-b"]),
    f"projects/{BROKEN}.md": f"{F}\nproduct: 1-coduck\nissues:\n  - 70-on-a-broken-board\n{F}\n# A broken board\n",
    "issues/11-parent.md": sf.issue("Parent", state="todo", children=["20-child"]),
    "issues/12-other-parent.md": sf.issue("Other parent", state="todo", children=["20-child"]),
    "issues/20-child.md": sf.issue("Child", state="todo", children=["21-grandchild"]),
    "issues/21-grandchild.md": sf.issue("Grandchild", state="todo"),
    "issues/30-direct.md": sf.issue("Direct", state="todo"),
    "issues/40-loop-a.md": sf.issue("Loop a", state="todo", children=["41-loop-b"]),
    "issues/41-loop-b.md": sf.issue("Loop b", state="todo", children=["40-loop-a"]),
    "issues/50-alone.md": sf.issue("Alone", state="todo"),
    "issues/60-under-a-broken-parent.md": sf.issue("Under a broken parent", state="todo"),
    "issues/61-broken-parent.md": f"{F}\nproduct: 1-coduck\nchildren:\n  - 60-under-a-broken-parent\n{F}\n# A broken parent\n",
    "issues/70-on-a-broken-board.md": sf.issue("On a broken board", state="todo"),
    "issues/80-in-the-inbox.md": sf.issue("In the inbox"),
}
BOTH = [TOP, CLOSED_ONE]


def test_an_issues_projects_follow_its_parents_to_the_boards(server, isolated):
    sf.seed(isolated, TREE)
    store = sf.state_path(isolated)
    before = rows(server, "issues")
    view = server.get("/api/issues/20-child").expect_ok().json["issue"]
    sf.hand_commit(store, {"issues/30-direct.md": sf.issue("Direct", state="todo", children=["50-alone"])})
    after = rows(server, "issues")

    # In the order of names, so 2 before 10; a closed project's board holds its issues too; a project or a parent
    # that cannot be read holds nothing; a loop ends where it began.
    assert {name: row["projects"] for name, row in before.items()} == {
        "11-parent": [TOP],
        "12-other-parent": [CLOSED_ONE],
        "20-child": BOTH,
        "21-grandchild": BOTH,
        "30-direct": [TOP],
        "40-loop-a": [CLOSED_ONE],
        "41-loop-b": [CLOSED_ONE],
        "50-alone": [],
        "60-under-a-broken-parent": [],
        "61-broken-parent": [TOP],
        "70-on-a-broken-board": [],
        "80-in-the-inbox": [TOP],
    }
    assert view["projects"] == BOTH
    assert (after["50-alone"]["projects"], after["30-direct"]["projects"]) == ([TOP], [TOP])


def test_list_j_of_issues_and_projects_carries_them(coduck, server, isolated, tmp_path):
    sf.seed(isolated, BOARDS)
    store = sf.state_path(isolated)
    server.new_comment("issues", CHILD, "Do the cards keep their order?")
    child = tip_stamp(store, "issues", CHILD, REVIEWER, "reviewer")

    listed = {folder: json.loads(coduck.ok(tmp_path, thing, "list", "-j").out) for folder, thing in (("issues", "issue"), ("projects", "project"))}

    assert listed == {folder: listing(server, folder) for folder in ("issues", "projects")}
    assert {row["name"]: (row["projects"], row["activity"]) for row in listed["issues"]["issues"]} == {
        PARENT: ([BOARD], sf.stamp(sf.T0)),
        CHILD: ([BOARD, FEED], child),
        LONE: ([PAGER], sf.stamp(sf.T0)),
    }
    assert {row["name"]: row["activity"] for row in listed["projects"]["projects"]} == {BOARD: child, FEED: child, PAGER: sf.stamp(sf.T0)}


PLANNED = [f"{n}-planned-{n}" for n in range(1, 13)]
FEED_FILES = (
    sf.PRODUCTS
    | {f"issues/{name}.md": sf.issue(f"Planned {name.split('-')[0]}", state="todo") for name in PLANNED}
    | {
        "issues/13-in-the-inbox.md": sf.issue("In the inbox"),
        "issues/14-complete.md": sf.issue("Complete", state="complete"),
        "issues/15-cancelled.md": sf.issue("Cancelled", state="cancelled"),
        "issues/16-in-progress.md": sf.issue("In progress", state="todo"),
        "issues/17-paused.md": sf.issue("Paused", state="todo"),
        "issues/18-proposed.md": sf.issue("Proposed", state="todo"),
        "issues/i1-no-state.md": f"{F}\nproduct: 1-coduck\n{F}\n# No state\n",
        "projects/1-the-feed.md": sf.project("The feed", issues=["13-in-the-inbox", "5-planned-5"]),
    }
)


def test_the_feed_answers_the_ten_latest_open_issues_outside_the_inbox(server, isolated):
    sf.seed(isolated, FEED_FILES)
    store = sf.state_path(isolated)
    # One commit a day later puts three issues into the other open states at one time, which their names order.
    sf.hand_commit(
        store,
        {
            "issues/16-in-progress.md": sf.issue("In progress", state="in progress"),
            "issues/17-paused.md": sf.issue("Paused", state="paused"),
            "issues/18-proposed.md": sf.issue("Proposed", state="proposed"),
        },
    )
    before = server.get("/api/feed").expect_ok().json

    for name in ("13-in-the-inbox", "14-complete", "i1-no-state", "12-planned-12"):
        server.new_comment("issues", name, "Is this one in the feed?")
    g.wait_past(int(time.time()))
    server.new_comment("issues", "9-planned-9", "And this one, later?")
    after = server.get("/api/feed").expect_ok().json
    issues = rows(server, "issues")

    changed = ["16-in-progress", "17-paused", "18-proposed"]
    assert (before["inbox"], before["open"], [row["name"] for row in before["latest"]]) == (1, 15, [*changed, *PLANNED[:7]])
    assert (after["inbox"], after["open"], [row["name"] for row in after["latest"]]) == (1, 15, ["9-planned-9", "12-planned-12", *changed, *PLANNED[:5]])
    assert after["latest"] == [issues[row["name"]] for row in after["latest"]]
    assert [row["activity"] for row in after["latest"][:4]] == [
        tip_stamp(store, "issues", "9-planned-9", REVIEWER, "reviewer"),
        tip_stamp(store, "issues", "12-planned-12", REVIEWER, "reviewer"),
        sf.stamp(sf.T1),
        sf.stamp(sf.T1),
    ]
    assert after["latest"][-1]["projects"] == ["1-the-feed"]


def test_an_unreadable_comments_ref_counts_by_its_newest_commit(server, isolated):
    sf.seed(isolated, BOARDS)
    store = sf.state_path(isolated)
    server.new_comment("issues", CHILD, "Do the cards keep their order?")
    version = sf.main(store)
    later = int(time.time()) + 3600
    by_hand_on_comments(store, "issues", CHILD, {"notes.txt": "Kept beside the threads by hand.\n"}, later)
    try:
        comments = server.get(f"/api/issues/{CHILD}/comments")
        issues = listing(server, "issues")
        projects = rows(server, "projects")
        feed = server.get("/api/feed").expect_ok().json
    finally:
        by_hand_on_comments(store, "issues", CHILD, {"notes.txt": None}, later + 60)

    assert comments.status == 409
    assert issues["version"] == version
    assert {row["name"]: row["activity"] for row in issues["issues"]}[CHILD] == sf.stamp(later)
    assert (projects[BOARD]["activity"], projects[FEED]["activity"], projects[PAGER]["activity"]) == (sf.stamp(later), sf.stamp(later), sf.stamp(sf.T0))
    assert [row["name"] for row in feed["latest"]][:1] == [CHILD]
