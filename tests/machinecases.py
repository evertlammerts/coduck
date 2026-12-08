"""The tables of the machines of the model, rules 366, 368 and 372, which the tests of the model read with no
repository: the relations of two commits with the numbers and letters the owner gave them, each case on a history of
commits by their parents (`RELATIONS`, `RELATION_CASES`); the sync machine's table, one row for every combination
of a state, whether parts are pending, whether the ref holds a commit no entry made and how the last push ended,
with the next step (`SYNC`), and its transitions on a history that grows (`TRANSITIONS`); and the review machine
(`REVIEW_MACHINE`): each case a review whose writes are made one by one, with the state it must read after each of
its commits, and each trigger of the machine with a review in which it occurs and the states before and after it
(`TRIGGER_CASES`). Data alone, with `Review`, which makes a review's record, history, conversation and what its
commits hold from its writes."""

import copy
from datetime import UTC, datetime
from typing import Any

# name, the number of the branch relation and the letter of the state relation, as the owner numbered them
RELATIONS = [("SAME", 1, "A"), ("BEHIND", 2, "B"), ("AHEAD", 3, "C"), ("DIVERGED", 4, "D")]

# Each commit by its parent, None for a first commit: c1, c2, c3 and c5 a line, c4 a second child of c2, d1 the
# first commit of a history of its own, as two instances make who open the same review while offline.
PARENTS = {"c1": None, "c2": "c1", "c3": "c2", "c5": "c3", "c4": "c2", "d1": None}

# name, the local commit, the remote's commit or None, the relation
RELATION_CASES = [
    ("one commit", "c2", "c2", "SAME"),
    ("the first commit of a history", "c1", "c1", "SAME"),
    ("the remote's is a child of the local one", "c2", "c3", "BEHIND"),
    ("the remote's is two commits past the local one", "c1", "c3", "BEHIND"),
    ("the local one is a child of the remote's", "c3", "c2", "AHEAD"),
    ("the local one is two commits past the remote's", "c3", "c1", "AHEAD"),
    ("there is no remote one", "c3", None, "AHEAD"),
    ("there is no remote one for a first commit", "c1", None, "AHEAD"),
    ("both are children of one commit", "c3", "c4", "DIVERGED"),
    ("both are children of one commit, the other way round", "c4", "c3", "DIVERGED"),
    ("the remote's is a child of an older commit of the local history", "c5", "c4", "DIVERGED"),
    ("two histories with no commit in common", "c3", "d1", "DIVERGED"),
    ("two first commits", "d1", "c1", "DIVERGED"),
]

# How the last push of a ref ended, rule 388: the remote took it, sent or up to date; the push could not reach the
# remote; the remote refused it because it moved, fetch first or not a fast forward; the remote's own rule refused it.
# None is a ref not pushed since the instance started.
ACCEPTED, UNREACHABLE, MOVED, DECLINED = "accepted", "unreachable", "moved", "declined"
ANY = [None, ACCEPTED, UNREACHABLE, MOVED, DECLINED]

# What the sync does next for one ref, rule 368, a word for each step of its table: nothing, and the next fetch
# looks; take the incoming commits in, recording accepted the parts the remote holds; push; push again after the next
# fetch that reaches the remote; fetch; nothing but say the refusal, until the next change, Try again, a new setting or
# a start; replay, then push; nothing but say the problem, never built again.
LOOK, TAKE_IN, PUSH, PUSH_AFTER_FETCH, FETCH, SAY, REPLAY, PROBLEM = "look", "take in", "push", "push after a fetch", "fetch", "say", "replay", "problem"
BOTH = (False, True)

# the state relation of the local tip and the incoming tip, whether parts are pending on the ref, whether a commit
# between its copy and its local tip is one no entry made, how its last push ended, the next step: the table of rule
# 368, one row for each combination, a row of the table that holds for any value once for each
SYNC = [
    *[("SAME", False, False, outcome, LOOK) for outcome in ANY],
    *[("SAME", pending, unlogged, outcome, TAKE_IN) for pending in BOTH for unlogged in BOTH if pending or unlogged for outcome in ANY],
    *[("BEHIND", pending, unlogged, outcome, TAKE_IN) for pending in BOTH for unlogged in BOTH for outcome in ANY],
    *[("AHEAD", pending, unlogged, outcome, step) for pending in BOTH for unlogged in BOTH for outcome, step in ((None, PUSH), (ACCEPTED, PUSH), (UNREACHABLE, PUSH_AFTER_FETCH), (MOVED, FETCH), (DECLINED, SAY))],
    *[("DIVERGED", True, False, outcome, REPLAY) for outcome in ANY],
    *[("DIVERGED", pending, True, outcome, PROBLEM) for pending in BOTH for outcome in ANY],
    *[("DIVERGED", False, False, outcome, PROBLEM) for outcome in ANY],
]

# Where a ref of each state starts, its local tip and its incoming tip, on the commits of START_PARENTS.
START_PARENTS = {"s0": None, "s1": "s0", "s2": "s1", "s3": "s1"}
STARTS = {"SAME": ("s1", "s1"), "BEHIND": ("s1", "s2"), "AHEAD": ("s2", "s1"), "DIVERGED": ("s3", "s2")}

# How an event moves the commits: which tip moves, "local" or "incoming", onto which one's commit, and how: onto that
# commit itself, onto a new child of it, as a write, a fetch that brings a commit and a replay make one, or onto a new
# child of its parent, as a hand that rewrote the remote's ref leaves it. None moves nothing.
MOVES = {
    "a local write": ("local", "local", "child"),
    "a commit the migration made": ("local", "local", "child"),
    "a fetch that brings commits": ("incoming", "incoming", "child"),
    "taking in": ("local", "incoming", "it"),
    "an accepted push": ("incoming", "local", "it"),
    "a push refused because the remote moved": None,
    "the fetch after it": ("incoming", "incoming", "child"),
    "a replay": ("local", "incoming", "child"),
    "a push that cannot reach the remote": None,
    "a fetch that brings nothing after a push the remote declined": None,
    "a fetch of a remote a hand rewrote": ("incoming", "incoming", "sibling"),
}

# The transitions of rule 368, the handover's 6.4 as the rule has them: the event, the state before and after it, the
# pending parts, the commits no entry made and the last push the caller holds after it, which it keeps but where rule
# 388 clears it, and the step the sync then answers. An accepted push sets the incoming tip, so the ref reads same; a
# fetch that changes nothing clears no outcome; offline the ref stays ahead.
TRANSITIONS = [
    ("a local write", "SAME", "AHEAD", (True, False, None), PUSH),
    ("a local write", "BEHIND", "DIVERGED", (True, False, None), REPLAY),
    ("a commit the migration made", "SAME", "AHEAD", (False, True, None), PUSH),
    ("a fetch that brings commits", "SAME", "BEHIND", (False, False, None), TAKE_IN),
    ("a fetch that brings commits", "AHEAD", "DIVERGED", (True, False, None), REPLAY),
    ("taking in", "BEHIND", "SAME", (False, False, None), LOOK),
    ("an accepted push", "AHEAD", "SAME", (False, False, ACCEPTED), LOOK),
    ("a push refused because the remote moved", "AHEAD", "AHEAD", (True, False, MOVED), FETCH),
    ("the fetch after it", "AHEAD", "DIVERGED", (True, False, MOVED), REPLAY),
    ("a replay", "DIVERGED", "AHEAD", (True, False, None), PUSH),
    ("a push that cannot reach the remote", "AHEAD", "AHEAD", (True, False, UNREACHABLE), PUSH_AFTER_FETCH),
    ("a fetch that brings nothing after a push the remote declined", "AHEAD", "AHEAD", (True, False, DECLINED), SAY),
    ("a fetch of a remote a hand rewrote", "SAME", "DIVERGED", (False, False, None), PROBLEM),
]

# The states of a review, rule 372, as the views name them; a review a done or an older version finished reads DONE.
NEEDS_INPUT, APPROVED, READY, DONE = "needs-input", "approved", "ready", "done"

REVIEWER = "Eva"
AUTHOR = "oracle-agent"
# A name that is neither the reviewer's nor the author's, as a session that wrote before writes recorded their side.
OTHER_NAME = "page-session"
HAND = "a hand"
URL = "https://example.test/coduck"
HEAD_1 = "3f1a" * 10
HEAD_2 = "7c2e" * 10
MERGE_BASE = "9d04" * 10
DESCRIPTION = b"# Keep the split as tall as its column\n\nThe split takes the height of its column.\n"
OTHER_DESCRIPTION = b"# Keep the split as tall as its column\n\nThe split and its tree take the height of their column.\n"
OPENED = 1_796_000_000
STEP = 60


def at(seconds: int) -> str:
    return datetime.fromtimestamp(seconds, UTC).isoformat(timespec="seconds")


class Review:
    """A review of the branch split of product 1-coduck as its ref holds it after each of its commits, oldest first:
    the record, the history, each commit as a mapping of what the model reads of it (its id, its author, its
    committer time in seconds, the action its subject names, the action id its Action trailer names, None for a
    commit of before 1.5.0, the side its Role trailer records, None for one written before writes recorded their
    side, the head its Head trailer names and the name it went through), the conversation's events, and what each
    commit holds of the description and the base, by its id. A write makes one commit; each method makes one and
    answers the review. late makes a commit's time and its events' that many seconds earlier than the clock, as a
    machine whose clock is behind writes them. A review of format 8 is one of before 1.5.0: its record names its clone
    and its base as a full ref and holds no recorded span, its commits carry no action id and their Head trailer
    names the branch's head in the clone, until migrate brings it to format 9."""

    def __init__(self, head: str | None = HEAD_1, reviewers: tuple[str, ...] = (), form: int = 9) -> None:
        self.branch_head = head
        kept = {"format": 8, "reviewers": list(reviewers), "product": "1-coduck", "clone": "/clones/coduck/.git", "origin": URL, "found": {"remote": "origin", "url": URL}}
        named = {"branch": "split", "base": "refs/heads/main", "title": "Keep the split as tall as its column", "author": AUTHOR, "opened": at(OPENED), "state": "open"}
        self.record: dict[str, Any] = kept | named
        if form == 9:
            self.record = self.migrated() | {"head": head, "mergeBase": None if head is None else MERGE_BASE}
        self.description = DESCRIPTION
        self.history: list[dict] = []
        self.conversation: list[dict] = []
        self.held: dict[str, tuple[bytes | None, str | None]] = {}
        self.steps: list[tuple[dict, list[dict], list[dict], dict]] = []
        self.commit("open", "agent")

    def migrated(self) -> dict[str, Any]:
        """The record as the step to format 9 of rule 361 writes it: no clone, found by its URL alone, the base by the
        branch's name, the span of the clone's branch as the recorded span."""
        record = {k: v for k, v in self.record.items() if k != "clone"}
        return record | {"format": 9, "found": {"url": URL}, "base": record["base"].removeprefix("refs/heads/"), "head": self.branch_head, "mergeBase": MERGE_BASE}

    def commit(self, action: str, role: str | None, author: str | None = None, events: tuple[dict, ...] = (), late: int = 0) -> "Review":
        when = OPENED + STEP * len(self.history) - late
        number = len(self.history) + 1
        sha = f"{number:040x}"
        name = author if author is not None else (REVIEWER if role == "reviewer" else AUTHOR)
        stored = self.record["format"] == 9
        head = self.record["head"] if stored else self.branch_head
        action_id = f"{number:032x}" if stored else None
        self.history.append({"sha": sha, "author": name, "at": when, "action": action, "action_id": action_id, "role": role, "head": head, "through": None})
        self.conversation.extend({**e, "at": at(when)} for e in events)
        self.held[sha] = (self.description, self.record["base"])
        self.steps.append(copy.deepcopy((self.record, self.history, self.conversation, self.held)))
        return self

    def migrate(self) -> "Review":
        """The step to format 9, one commit migrate by coduck for neither side, with an action id."""
        self.record = self.migrated()
        return self.commit("migrate", None, author="coduck")

    def brought_in(self) -> "Review":
        """The migration of 1.0.0 that brought the review from its clone into the state repository in format 8, a
        commit migrate with no action id."""
        return self.commit("migrate", None, author="coduck")

    def event(self, kind: str, role: str | None, author: str | None = None, **fields: object) -> dict:
        name = author if author is not None else (REVIEWER if role == "reviewer" else AUTHOR)
        return {"type": kind, "author": name, **({} if role is None else {"role": role}), **fields}

    def post(self, verdict: str, *, marked: bool = False, role: str | None = "reviewer", author: str | None = None, late: int = 0) -> "Review":
        """The reviewer's Post all with its verdict, and with the mark needs input when marked."""
        events = [self.event("verdict", role, author, verdict=verdict, summary="Read it all.")]
        if marked:
            events.append(self.event(NEEDS_INPUT, role, author))
        return self.commit("post", role, author, tuple(events), late)

    def approve(self, *, role: str | None = "reviewer", author: str | None = None, late: int = 0) -> "Review":
        return self.post("approve", role=role, author=author, late=late)

    def comment(self, *, marked: bool = False) -> "Review":
        return self.post("comment", marked=marked)

    def ready(self, role: str = "agent", author: str | None = None) -> "Review":
        return self.commit("ready", role, author, (self.event("ready", role, author),))

    def reply(self, role: str, *, marked: bool = False, late: int = 0) -> "Review":
        """A message in the conversation, with the mark needs input after it when marked."""
        events = [self.event("message", role, body="One more word.")]
        if marked:
            events.append(self.event(NEEDS_INPUT, role))
        return self.commit("reply", role, events=tuple(events), late=late)

    def thread(self, role: str, *, marked: bool = False) -> "Review":
        """A new thread on lines of the code, whose message is in a thread of its own; its mark is in the conversation."""
        return self.commit("thread" if role == "reviewer" else "comment", role, events=(self.event(NEEDS_INPUT, role),) if marked else ())

    def note(self, role: str) -> "Review":
        return self.commit("note", role)

    def head(self, sha: str) -> "Review":
        """The action head of rule 354, which records the head and its merge base."""
        self.record["head"], self.record["mergeBase"] = sha, MERGE_BASE
        return self.commit("head", "agent")

    def describe(self, text: bytes, role: str = "agent") -> "Review":
        self.description = text
        return self.commit("describe", role)

    def base(self, name: str) -> "Review":
        before, self.record["base"] = self.record["base"], name
        return self.commit("base", "agent", events=(self.event("base", "agent", **{"from": before, "to": name}),))

    def done(self) -> "Review":
        self.record |= {"state": "done", "finished": at(OPENED + STEP * len(self.history)), "doneBase": self.record["mergeBase"], "doneHead": self.record["head"]}
        return self.commit("done", "reviewer", events=(self.event("done", "reviewer"),))

    def finished(self, state: str) -> "Review":
        """A review of format 8 as an older version finished it, merged or closed, with the span it recorded."""
        self.record |= {"state": state, "finished": at(OPENED + STEP * len(self.history)), f"{state}Base": MERGE_BASE, f"{state}Head": self.branch_head}
        return self.commit({"merged": "merge", "closed": "close"}[state], "reviewer")

    def by_hand_a_verdict_more(self) -> "Review":
        """A commit other hands made that adds an approving verdict of the reviewer's with no Post all."""
        return self.commit("rewrite", None, author=HAND, events=(self.event("verdict", "reviewer", verdict="approve", summary="Read it all."),))

    def by_hand_a_post_more(self) -> "Review":
        """A commit other hands made, named post and of the reviewer's side, that adds no verdict."""
        return self.commit("post", "reviewer")


N, A, R, D = NEEDS_INPUT, APPROVED, READY, DONE
# After a commit of format 8, which this version reads only once the step to format 9 brought it in.
U = "unread"

# name, the review after its writes, the state it must read after each of its commits, the open first, U after a
# commit of format 8: the transitions of rule 372 and the edges of today's states (rules 50 and 85), read from the
# record and the history.
REVIEW_MACHINE = [
    # needs input to approved
    ("a review just opened needs input", Review(), [N]),
    ("a Post all with the verdict approve approves it", Review().approve(), [N, A]),
    ("a Post all with the verdict comment approves nothing", Review().comment(), [N, N]),
    ("a later Post all with the verdict comment keeps the approval", Review().approve().comment(), [N, A, A]),
    ("a Post all of the author's side with the verdict approve approves nothing", Review().approve(role="agent"), [N, N]),
    ("an approval whose Post all recorded no head approves nothing", Review(head=None).approve(), [N, N]),
    ("an approval that recorded no head approves nothing once a head is recorded", Review(head=None).approve().head(HEAD_1), [N, N, N]),
    ("a new approval after a head is recorded approves", Review(head=None).approve().head(HEAD_1).approve(), [N, N, N, A]),
    # approved or ready to needs input
    ("another recorded head ends the approval", Review().approve().head(HEAD_2), [N, A, N]),
    ("another recorded head ends the ready signal", Review().approve().ready().head(HEAD_2), [N, A, R, N]),
    ("the approval's head recorded again holds the approval again", Review().approve().head(HEAD_2).head(HEAD_1), [N, A, N, A]),
    ("another description ends the approval", Review().approve().describe(OTHER_DESCRIPTION), [N, A, N]),
    ("another description of the reviewer's ends the ready signal", Review().approve().ready().describe(OTHER_DESCRIPTION, "reviewer"), [N, A, R, N]),
    ("a description changed and changed back keeps the approval", Review().approve().describe(OTHER_DESCRIPTION).describe(DESCRIPTION), [N, A, N, A]),
    ("another base ends the approval", Review().approve().base("release/1.5"), [N, A, N]),
    ("another base ends the ready signal", Review().approve().ready().base("release/1.5"), [N, A, R, N]),
    ("a base changed and changed back keeps the approval", Review().approve().base("release/1.5").base("main"), [N, A, N, A]),
    ("a mark of the reviewer's after the approval ends it", Review().approve().reply("reviewer", marked=True), [N, A, N]),
    ("a mark of the author's after the approval ends it", Review().approve().reply("agent", marked=True), [N, A, N]),
    ("a mark on a new thread after the approval ends it", Review().approve().thread("agent", marked=True), [N, A, N]),
    ("a Post all with the verdict comment and the mark ends the approval", Review().approve().comment(marked=True), [N, A, N]),
    ("a mark after the ready signal ends it", Review().approve().ready().reply("reviewer", marked=True), [N, A, R, N]),
    ("a message without the mark after a mark brings no approval back", Review().approve().reply("agent", marked=True).reply("agent"), [N, A, N, N]),
    ("a mark before the approval ends nothing", Review().reply("agent", marked=True).approve(), [N, N, A]),
    ("messages, threads and notes without the mark end no approval", Review().approve().reply("agent").reply("reviewer").thread("agent").thread("reviewer").note("agent").note("reviewer"), [N, A, A, A, A, A, A, A]),
    ("messages and a Post all without the mark end no ready signal", Review().approve().ready().reply("agent").reply("reviewer").comment(), [N, A, R, R, R, R]),
    # approved to ready
    ("a ready of the author's side after the approval makes it ready", Review().approve().ready(), [N, A, R]),
    ("a ready of the reviewer's side gives no ready signal", Review().approve().ready("reviewer"), [N, A, A]),
    ("a ready with no approval gives no ready signal", Review().ready(), [N, N]),
    ("a ready before the approval of a new head counts for nothing", Review().approve().ready().head(HEAD_2).approve(), [N, A, R, N, A]),
    ("a new approval after the ready signal reads approved", Review().approve().ready().approve(), [N, A, R, A]),
    ("a ready after the approval of a new head makes it ready", Review().approve().ready().head(HEAD_2).approve().ready(), [N, A, R, N, A, R]),
    # verdicts and Post all commits that do not pair up
    ("an approving verdict more than the reviewer's Post all commits needs input", Review().approve().by_hand_a_verdict_more(), [N, A, N]),
    ("a Post all commit of the reviewer's more than their verdicts needs input", Review().approve().by_hand_a_post_more(), [N, A, N]),
    # the side a write recorded prevails over the names the record keeps for the reviewer, which only a write that
    # recorded no side is read by
    ("an approval the author's side recorded under a name the record keeps for the reviewer approves nothing", Review(reviewers=(REVIEWER,)).approve(role="agent", author=REVIEWER), [N, N]),
    ("an approval the reviewer's side recorded under a name the record does not keep for the reviewer approves", Review(reviewers=(REVIEWER,)).approve(role="reviewer", author=OTHER_NAME), [N, A]),
    ("a ready the author's side recorded under a name the record keeps for the reviewer gives the ready signal", Review(reviewers=(REVIEWER,)).approve().ready("agent", author=REVIEWER), [N, A, R]),
    ("a ready the reviewer's side recorded under the author's name gives no ready signal", Review(reviewers=(REVIEWER,)).approve().ready("reviewer", author=AUTHOR), [N, A, A]),
    # writes of before 1.5.0, in format 8, read once the step to format 9 brought them in
    ("an approval made in format 8 stays approved though the step to format 9 names its base by the branch", Review(form=8).approve().migrate(), [U, U, A]),
    ("an approval made after the migration of 1.0.0 stays approved through the step to format 9", Review(form=8).brought_in().approve().migrate(), [U, U, U, A]),
    ("a ready given in format 8 stays through the step to format 9", Review(form=8).approve().ready().migrate(), [U, U, U, R]),
    ("a change of base in format 8 after the approval ends it", Review(form=8).approve().base("refs/heads/stable").migrate(), [U, U, U, N]),
    ("a change of base after the step to format 9 ends an approval made in format 8", Review(form=8).approve().migrate().base("release/1.5"), [U, U, A, N]),
    ("another recorded head after the step to format 9 ends an approval made in format 8", Review(form=8).approve().migrate().head(HEAD_2), [U, U, A, N]),
    ("an approval written before writes recorded their side, under the reviewer's name the record keeps, approves", Review(reviewers=(REVIEWER,), form=8).approve(role=None, author=REVIEWER).migrate(), [U, U, A]),
    ("an approval written before writes recorded their side, under another name, is the author's and approves nothing", Review(reviewers=(REVIEWER,), form=8).approve(role=None, author=OTHER_NAME).migrate(), [U, U, N]),
    # an open state to done
    ("a done ends a review that needs input", Review().done(), [N, D]),
    ("a done ends an approved review", Review().approve().done(), [N, A, D]),
    ("a done ends a ready review", Review().approve().ready().done(), [N, A, R, D]),
    ("messages and notes after a done leave it done", Review().approve().done().reply("agent").reply("reviewer").note("agent"), [N, A, D, D, D, D]),
    ("a review an older version merged reads as done", Review(form=8).approve().finished("merged").migrate(), [U, U, U, D]),
    ("a review an older version closed reads as done", Review(form=8).finished("closed").migrate(), [U, U, D]),
    # a value away from the approval's
    ("a note after another recorded head leaves it needing input", Review().approve().head(HEAD_2).note("agent"), [N, A, N, N]),
    ("a done after another recorded head reads done", Review().approve().head(HEAD_2).done(), [N, A, N, D]),
    ("a ready given while the approval's head was away gives the ready signal once it is back", Review().approve().head(HEAD_2).ready().head(HEAD_1), [N, A, N, N, R]),
    ("a mark while the approval's head was away ends the approval for good", Review().approve().head(HEAD_2).comment(marked=True).head(HEAD_1), [N, A, N, N, N]),
    # the history's order, not the times its commits carry
    ("a mark that comes after the approval ends it though its clock was behind", Review().approve().reply("agent", marked=True, late=10 * STEP), [N, A, N]),
    ("an approval that comes after a mark holds though its clock was behind", Review().reply("agent", marked=True).approve(late=10 * STEP), [N, N, A]),
]

# The states of the machine itself, beside the four a review reads as: an approval that stands while a value it saw is
# away, before and after the ready signal, which reads as needs input until the value is back.
AWAY, AWAY_READY = "away", "away-ready"

# The triggers the machine reads from one commit, rule 372: an approval; a Post all that stands for none; the values
# after the commit are those the standing approval saw, or are not; a mark needs input after the standing approval's
# verdict, which the machine reads at that approving Post all, since the conversation does not say which commit added
# the mark; a ready of the author's side; the review finished.
APPROVAL, VOID, KEPT, CHANGED, MARK, SIGNAL, FINISH = "approval", "void", "kept", "changed", "mark", "signal", "finish"

# name, the trigger, a review in which it occurs, the place of the commit it is read from, the state of the machine
# before it and after it: each trigger at least once, so that the transitions are pinned one by one
TRIGGER_CASES = [
    ("an approval of a review that needs input", APPROVAL, Review().approve(), 1, N, A),
    ("an approval of a new head while the old approval's head is away", APPROVAL, Review().approve().head(HEAD_2).approve(), 3, AWAY, A),
    ("a Post all that recorded no head", VOID, Review(head=None).approve(), 1, N, N),
    ("a Post all commit of the reviewer's with no verdict to pair with", VOID, Review().approve().by_hand_a_post_more(), 2, A, N),
    ("a verdict more than the reviewer's Post all commits", VOID, Review().approve().by_hand_a_verdict_more(), 2, A, N),
    ("the approval's description back", KEPT, Review().approve().describe(OTHER_DESCRIPTION).describe(DESCRIPTION), 3, AWAY, A),
    ("the approval's base back after the ready signal", KEPT, Review().approve().ready().base("release/1.5").base("main"), 4, AWAY_READY, R),
    ("a note that leaves every value as the approval saw it", KEPT, Review().approve().ready().note("agent"), 3, R, R),
    ("another recorded head", CHANGED, Review().approve().head(HEAD_2), 2, A, AWAY),
    ("another base after the ready signal", CHANGED, Review().approve().ready().base("release/1.5"), 3, R, AWAY_READY),
    ("a mark after the approval's verdict", MARK, Review().approve().reply("agent", marked=True), 1, A, N),
    ("a ready of the author's side", SIGNAL, Review().approve().ready(), 2, A, R),
    ("a done of a review that needs input", FINISH, Review().done(), 1, N, D),
    ("a done of a ready review", FINISH, Review().approve().ready().done(), 3, R, D),
    ("the values after a mark ended the approval", KEPT, Review().approve().reply("agent", marked=True), 2, N, N),
    ("another recorded head after a mark ended the approval", CHANGED, Review().approve().reply("agent", marked=True).head(HEAD_2), 3, N, N),
    ("a mark after a Post all with the verdict comment", MARK, Review().comment(marked=True), 1, N, N),
    ("a ready with no approval", SIGNAL, Review().ready(), 1, N, N),
    ("a second approval of the same values", APPROVAL, Review().approve().approve(), 2, A, A),
    ("a note after the approval", KEPT, Review().approve().note("agent"), 2, A, A),
    ("a done of an approved review", FINISH, Review().approve().done(), 2, A, D),
    ("an approval after the ready signal", APPROVAL, Review().approve().ready().approve(), 3, R, A),
    ("a Post all commit with no verdict after the ready signal", VOID, Review().approve().ready().by_hand_a_post_more(), 3, R, N),
    ("a mark after a Post all with the verdict comment, after the ready signal", MARK, Review().approve().ready().comment(marked=True), 3, R, N),
    ("a second ready signal", SIGNAL, Review().approve().ready().ready(), 3, R, R),
    ("a Post all commit with no verdict while the approval's head is away", VOID, Review().approve().head(HEAD_2).by_hand_a_post_more(), 3, AWAY, N),
    ("a note while the approval's head is away", CHANGED, Review().approve().head(HEAD_2).note("agent"), 3, AWAY, AWAY),
    ("a mark while the approval's head is away", MARK, Review().approve().head(HEAD_2).comment(marked=True), 3, AWAY, N),
    ("a ready while the approval's head is away", SIGNAL, Review().approve().head(HEAD_2).ready(), 3, AWAY, AWAY_READY),
    ("a done while the approval's head is away", FINISH, Review().approve().head(HEAD_2).done(), 3, AWAY, D),
    ("an approval of a new head after the ready signal", APPROVAL, Review().approve().ready().head(HEAD_2).approve(), 4, AWAY_READY, A),
    ("a Post all commit with no verdict while the ready approval's head is away", VOID, Review().approve().ready().head(HEAD_2).by_hand_a_post_more(), 4, AWAY_READY, N),
    ("a note while the ready approval's head is away", CHANGED, Review().approve().ready().head(HEAD_2).note("agent"), 4, AWAY_READY, AWAY_READY),
    ("a mark while the ready approval's head is away", MARK, Review().approve().ready().head(HEAD_2).comment(marked=True), 4, AWAY_READY, N),
    ("a second ready while the ready approval's head is away", SIGNAL, Review().approve().ready().head(HEAD_2).ready(), 4, AWAY_READY, AWAY_READY),
    ("a done while the ready approval's head is away", FINISH, Review().approve().ready().head(HEAD_2).done(), 4, AWAY_READY, D),
]

# The pairs of a state and a trigger no review reaches, each with why, so that every pair has a case above or is
# here: done is entered by a finish alone, which is read at the newest commit after every other trigger of it.
NEVER_REACHED = {(D, trigger): "a finish is the last trigger the machine reads" for trigger in (APPROVAL, VOID, KEPT, CHANGED, MARK, SIGNAL, FINISH)}
