"""Rules 354, 369 to 371, 373 and 395 on one machine: every write of a review is an entry of the log of actions,
judged by its landing rule when it is made. A write that lands is an entry whose part names the review's ref, what
it was made over and what it made, and the commit that carries its action id; a write that does not land is refused
at once with its rule's words, and nothing enters the log and nothing is held. The cases are the table of
tests/entrycases.py, each standing for a row of tests/landingcases.py, whose verdict and words it takes. The server
runs without its pusher's thread, so that every entry stays pending in the log, where the test reads it."""

from __future__ import annotations

import contextlib
import functools
import http.client
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import entrycases as ec
import gitfixtures as g
import gitstarts as gs
import landingcases as lc
import logfixtures as lf
import statefixtures as sf
import storedfixtures as st
from conftest import CoDuck, Response, Result, Server, showed_of

ROWS = {row.name: row for row in lc.LANDINGS}
BRANCH = lc.NAME.partition(":")[2]
NOTES = g.NOTES_ON_BRANCH + "epsilon\n"
EDITED = NOTES + "zeta\n"
RELEASE = "release/1.5"
CONVERSATION = "conversation"
# A refusal of the route's own check of what an approval sends, rule 373, and a refusal of a landing rule.
MALFORMED = 400
REFUSED = 409


@dataclass
class Bench:
    """The review of BRANCH, its worktree, the server and the command, and the ids the steps made."""

    repo: g.Repo
    coduck: CoDuck
    note: Callable[[str], Path]
    server: Server
    worktree: Path
    store: Path
    name: str = lc.NAME
    ids: dict[str, str] = field(default_factory=dict)

    def open(self) -> None:
        name = self.coduck.opened(self.coduck(self.worktree, "review", "new", self.note(lc.DESCRIPTION)))
        assert name == lc.NAME

    @property
    def at(self) -> str:
        return self.server.at(self.name)

    def tip(self) -> str | None:
        return g.rev_parse(self.store, g.review_ref(self.name))

    def view(self) -> dict:
        return self.server.review(self.name)

    def command(self, *args: object, env: dict | None = None) -> Result:
        return self.coduck(self.worktree, *args, env=env)

    def text(self, text: str) -> Path:
        return self.note(text)


@pytest.fixture
def bench(repo, coduck, note, start_server, isolated) -> Bench:
    worktree = g.branch_worktree(repo, BRANCH, {"notes.txt": NOTES}, "Add epsilon", start=g.BRANCH)
    return Bench(repo, coduck, note, start_server(argv=gs.quiet_server()), worktree, sf.state_path(isolated))


@dataclass(frozen=True)
class Said:
    """How a write was answered: whether it was made, the words of its refusal, the route's status, None for a
    command, and the route's answer."""

    made: bool
    words: str | None
    status: int | None
    answer: dict


def said(answer: Response | Result) -> Said:
    if isinstance(answer, Result):
        refused = answer.status != 0
        words = answer.err.removeprefix("coduck: ").removesuffix("\n") if refused else None
        return Said(not refused, words, None, {})
    body = answer.json if isinstance(answer.json, dict) else {}
    return Said(answer.ok, None if answer.ok else body.get("error"), answer.status, body)


def entries() -> list[dict]:
    return lf.entries() if lf.log_file().exists() else []


def thread(bench: Bench, body: str) -> None:
    head = g.head(bench.worktree)
    bench.ids["thread"] = bench.server.new_thread(bench.name, path="notes.txt", side="new", lines=(1, 1), commit=head, body=body)


def other_product(bench: Bench) -> None:
    sf.hand_commit(bench.store, {f"products/{lc.OTHER_PRODUCT}.md": sf.product("Pond")})
    g.move_signal(bench.store)


def upstream(bench: Bench) -> None:
    g.git(bench.repo.root, "config", f"branch.{BRANCH}.remote", "origin")
    g.git(bench.repo.root, "config", f"branch.{BRANCH}.merge", f"refs/heads/{BRANCH}")


def named_before(bench: Bench) -> None:
    bench.name = g.named_before(bench.store, bench.name)


STEPS = {
    "done": lambda b: b.server.done(b.name).expect_ok(),
    "thread": lambda b: thread(b, "Why alpha?"),
    "suggestion": lambda b: thread(b, "Capitals:\n\n```suggestion\nAlpha\n```"),
    "resolved": lambda b: b.server.act_ok(b.name, "direct", "resolve", thread=b.ids["thread"]),
    "applied": lambda b: b.ids.update(edit=b.server.act_ok(b.name, "direct", "apply", thread=b.ids["thread"], message=0).json["edit"]),
    "mark": lambda b: b.server.act_ok(b.name, "direct", "reply", thread=CONVERSATION, body="Not yet.", needsInput=True),
    "drafted reply": lambda b: b.server.act_ok(b.name, "scratch", "reply", thread=CONVERSATION, body="Drafted."),
    "edit": lambda b: b.ids.update(edit=b.server.act_ok(b.name, "direct", "edit", path="notes.txt", commit=g.head(b.worktree), text=EDITED).json["edit"]),
    "withdrawn": lambda b: b.server.act_ok(b.name, "direct", "withdraw", edit=b.ids["edit"]),
    "taken": lambda b: b.coduck.ok(b.worktree, "review", "pull"),
    "described": lambda b: b.server.act_ok(b.name, "direct", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION),
    "note": lambda b: b.ids.update(note=b.server.post(f"{b.at}/notes", {"text": "Measured once."}).expect_ok().json["note"]),
    "note changed": lambda b: b.server.put(f"{b.at}/notes/{b.ids['note']}", {"text": "Measured twice."}).expect_ok(),
    "spec": lambda b: b.ids.update(spec=b.server.post(f"{b.at}/specs", lc.RUN).expect_ok().json["spec"]),
    "spec changed": lambda b: b.server.put(f"{b.at}/specs/{b.ids['spec']}", lc.NEW_RUN).expect_ok(),
    "release": lambda b: g.create_branch(b.repo.root, RELEASE, "main"),
    "based": lambda b: b.server.post(f"{b.at}/base", {"base": RELEASE}).expect_ok(),
    "labelled": lambda b: b.server.labels(b.name, add=["slow"]).expect_ok(),
    "approved": lambda b: b.server.post_all(b.name, "approve").expect_ok(),
    "pushed": lambda b: g.pushed(b.worktree),
    "ready": lambda b: b.coduck.ok(b.worktree, "review", "ready"),
    "moved": lambda b: g.commit_files(b.worktree, {"notes.txt": EDITED}, "Add zeta"),
    "named before": named_before,
    "other product": other_product,
    "producted": lambda b: b.server.product(b.name, lc.OTHER_PRODUCT).expect_ok(),
    "upstream": upstream,
    "replied": lambda b: b.coduck.ok(b.worktree, "review", "reply", CONVERSATION, b.text("Pushed.")),
}


def anchor(bench: Bench) -> dict:
    return Server.anchor("notes.txt", "new", (1, 1), commit=g.head(bench.worktree))


def showing(bench: Bench, **changed: object) -> dict:
    """What the view gives for an approval, with the values given in the place of the view's."""
    return showed_of(bench.view()) | changed


def without(bench: Bench, left: str) -> dict:
    return {key: value for key, value in showed_of(bench.view()).items() if key != left}


def head_over(bench: Bench, **changed: object) -> Response:
    return bench.server.post(f"{bench.at}/head", {"over": st.head_over(bench.view()) | changed})


WRITES = {
    "command open": lambda b: b.command("review", "new", b.text(lc.DESCRIPTION)),
    "thread": lambda b: b.server.act(b.name, "direct", "thread", anchor=anchor(b), body="Why alpha?"),
    "thread marked": lambda b: b.server.act(b.name, "direct", "thread", anchor=anchor(b), body="Why alpha?", needsInput=True),
    "command comment": lambda b: b.command("review", "comment", "-r", b.name, "notes.txt:1", b.text("Why alpha?")),
    "reply": lambda b: b.server.act(b.name, "direct", "reply", thread=CONVERSATION, body="Seen."),
    "reply marked": lambda b: b.server.act(b.name, "direct", "reply", thread=CONVERSATION, body="Seen.", needsInput=True),
    "reply to the thread": lambda b: b.server.act(b.name, "direct", "reply", thread=b.ids["thread"], body="Seen."),
    "command reply": lambda b: b.command("review", "reply", CONVERSATION, b.text("Done.")),
    "resolve": lambda b: b.server.act(b.name, "direct", "resolve", thread=b.ids["thread"]),
    "reopen": lambda b: b.server.act(b.name, "direct", "reopen", thread=b.ids["thread"]),
    "apply": lambda b: b.server.act(b.name, "direct", "apply", thread=b.ids["thread"], message=0),
    "edit": lambda b: b.server.act(b.name, "direct", "edit", path="notes.txt", commit=g.head(b.worktree), text=EDITED + "eta\n"),
    "edit replacing": lambda b: b.server.act(b.name, "direct", "edit", path="notes.txt", commit=g.head(b.worktree), text=EDITED + "eta\n", replaces=[b.ids["edit"]]),
    "withdraw": lambda b: b.server.act(b.name, "direct", "withdraw", edit=b.ids["edit"]),
    "describe": lambda b: b.server.act(b.name, "direct", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION),
    "command describe": lambda b: b.command("review", "text", b.text(lc.NEW_DESCRIPTION)),
    "post comment": lambda b: b.server.post_all(b.name, "comment", "Looked at it."),
    "approve": lambda b: b.server.post_all(b.name, "approve"),
    "approve showing another head": lambda b: b.server.approve(b.name, showing(b, head=g.commit_of(b.repo.root, "main"))),
    "approve showing another description": lambda b: b.server.approve(b.name, showing(b, description=lc.blob(lc.OTHER_DESCRIPTION))),
    "approve showing another base": lambda b: b.server.approve(b.name, showing(b, base=RELEASE)),
    "approve showing no mark": lambda b: b.server.approve(b.name, showing(b, marks=b.view()["marks"] - 1)),
    "approve showing nothing": lambda b: b.server.approve(b.name, None),
    **{f"approve without its {left}": functools.partial(lambda left, b: b.server.approve(b.name, without(b, left)), left) for left in ec.SHOWED},
    "note": lambda b: b.server.post(f"{b.at}/notes", {"text": "Measured on the page."}),
    "note change": lambda b: b.server.put(f"{b.at}/notes/{b.ids['note']}", {"text": "Measured twice."}),
    "note remove": lambda b: b.server.delete(f"{b.at}/notes/{b.ids['note']}"),
    "spec": lambda b: b.server.post(f"{b.at}/specs", lc.RUN),
    "spec change": lambda b: b.server.put(f"{b.at}/specs/{b.ids['spec']}", lc.NEW_RUN),
    "spec remove": lambda b: b.server.delete(f"{b.at}/specs/{b.ids['spec']}"),
    "done": lambda b: b.server.done(b.name),
    "command pull": lambda b: b.command("review", "pull"),
    "base": lambda b: b.server.post(f"{b.at}/base", {"base": RELEASE}),
    "product": lambda b: b.server.product(b.name, lc.OTHER_PRODUCT),
    "label": lambda b: b.server.labels(b.name, add=["slow"]),
    "label out": lambda b: b.server.labels(b.name, remove=["slow"]),
    "command ready": lambda b: b.command("review", "ready", "-r", b.name),
    "head": lambda b: head_over(b),
    "head over another head": lambda b: head_over(b, head=g.commit_of(b.repo.root, "main")),
    "head over another base": lambda b: head_over(b, base=RELEASE),
}


def words_of(row: lc.LandingCase, bench: Bench) -> str:
    """The row's reason with the ids the steps made in the place of the row's."""
    assert isinstance(row.reason, str), f"the row {row.name!r} gives no one reason"
    words = row.reason
    for made, ids in (("thread", (lc.THREAD,)), ("edit", (lc.EDIT, lc.OTHER_EDIT)), ("note", (lc.NOTE,))):
        for given in ids:
            if made in bench.ids:
                words = words.replace(given, bench.ids[made])
    return words


def subject_word(store: Path, commit: str) -> str:
    return g.commit_info(store, commit).message.split(" ", 1)[0]


def made_since(bench: Bench, before: str | None) -> list[tuple[str, str, str | None]]:
    """The commits the write put on the review's ref, oldest first: each with its subject's first word and its
    action id."""
    tip = bench.tip()
    if tip is None or tip == before:
        return []
    return [(sha, subject_word(bench.store, sha), action) for sha, action in lf.carried(bench.store, tip, before)]


def problems_of(bench: Bench) -> list[str]:
    """Rule 383 for the review's ref: where it is not its copy with the pending parts applied."""
    ref = g.review_ref(bench.name)
    return [problem for problem in lf.ref_problems(bench.store) if problem.startswith((f"{ref} ", f"{ref}:"))]


def test_every_case_stands_for_a_row_of_the_landing_table_and_every_row_kind_has_a_case():
    named = [case.row for case in ec.CASES]
    kinds = {row.part["kind"] for row in lc.LANDINGS}
    made = {ROWS[name].part["kind"] for name in named if name in ROWS}

    assert [name for name in named if name not in ROWS] == []
    assert sorted(kinds - made) == []
    assert [case.write for case in ec.CASES if case.write not in WRITES] == []
    assert [step for case in ec.CASES for step in case.steps if step not in STEPS] == []


@pytest.mark.parametrize("case", [pytest.param(case, id=f"{case.row} ({case.write})") for case in ec.CASES])
def test_each_kind_of_write_lands_or_is_refused_at_once_by_its_rule(bench, case):
    row = ROWS[case.row]
    kind = case.kind or row.part["kind"]
    if case.write != "command open":
        bench.open()
    for step in case.steps:
        STEPS[step](bench)
    before, logged = bench.tip(), entries()

    answer = said(WRITES[case.write](bench))

    added = [entry for entry in entries() if entry["id"] not in {e["id"] for e in logged}]
    made = made_since(bench, before)
    if row.verdict == lc.HELD:
        words = words_of(row, bench) if case.request is None else case.request
        assert (answer.made, answer.words) == (False, words)
        assert answer.status in (None, MALFORMED if words == lc.LOAD_AGAIN else REFUSED)
        assert (made, added) == ([], [])
    elif row.verdict == lc.NOTHING:
        assert answer.made, answer.words
        assert [word for _, word, _ in made] == [*case.first, *case.then]
        assert [entry["kind"] for entry in added] == [*case.first, *case.then]
    else:
        assert row.verdict == lc.LANDS, row.verdict
        assert answer.made, answer.words
        assert [word for _, word, _ in made] == [*case.first, kind, *case.then]
        assert [(entry["kind"], entry["id"]) for entry in added] == [(word, action) for _, word, action in made]
        (part,) = added[len(case.first)]["parts"]
        assert part["ref"] == g.review_ref(bench.name)
        assert set(row.part["over"]) <= set(part["over"]), part
        assert set(row.part["made"]) <= set(part["made"]), part
        ids = [key for key in ("thread", "note", "spec", "edit") if key in answer.answer]
        assert {key: part["made"].get(key) for key in ids} == {key: answer.answer[key] for key in ids}
    assert lf.held_ids() == []
    assert problems_of(bench) == []


def test_an_approval_of_a_review_against_a_remotes_branch_sends_its_remote_and_lands(repo, coduck, note, start_server, isolated):
    fetched = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", fetched)
    worktree = g.branch_worktree(repo, BRANCH, {"notes.txt": NOTES}, "Add epsilon", start=g.BRANCH)
    bench = Bench(repo, coduck, note, start_server(argv=gs.quiet_server()), worktree, sf.state_path(isolated))
    name = coduck.opened(coduck(worktree, "review", "new", "-b", "origin/main", note(lc.DESCRIPTION)))
    shown = showed_of(bench.view())
    before = bench.tip()

    bare = said(bench.server.approve(name, {key: value for key, value in shown.items() if key != "baseRemote"}))
    after_bare = bench.tip()
    approved = said(bench.server.approve(name, shown))

    assert (shown["base"], shown["baseRemote"]) == ("main", g.ORIGIN)
    assert (bare.made, bare.words, bare.status) == (False, lc.CHANGED_SINCE, REFUSED)
    assert after_bare == before
    assert approved.made, approved.words
    assert [word for _, word, _ in made_since(bench, before)] == ["post"]
    assert bench.view()["status"] == "approved"


def test_a_head_recorded_before_an_authors_write_is_an_entry_of_its_own_that_stays_when_the_write_is_refused(bench):
    bench.open()
    bench.server.post_all(bench.name, "approve").expect_ok()
    recorded = bench.view()["recorded"]["head"]
    moved = g.commit_files(bench.worktree, {"notes.txt": EDITED}, "Add zeta")
    g.pushed(bench.worktree)
    before, logged = bench.tip(), entries()

    ready = bench.command("review", "ready")

    added = [entry for entry in entries() if entry["id"] not in {e["id"] for e in logged}]
    assert ready.status == 1 and ready.err.strip(), ready
    assert [(word, action) for _, word, action in made_since(bench, before)] == [("head", entry["id"]) for entry in added]
    assert [entry["kind"] for entry in added] == ["head"]
    (part,) = added[0]["parts"]
    assert (part["inputs"]["head"], part["over"]["head"]) == (moved, recorded)
    assert bench.view()["recorded"]["head"] == moved
    assert bench.view()["status"] == "needs-input"
    assert problems_of(bench) == []


# Rule 371: a describe made over a text that is no longer the description.


def described_by_the_author(bench: Bench, text: str) -> None:
    bench.coduck.ok(bench.worktree, "review", "text", bench.text(text))


def description(bench: Bench) -> str | None:
    return g.read_review(bench.store, bench.name).description


def values(found: object) -> list[object]:
    """Every value inside a JSON value, nested ones among them."""
    if isinstance(found, dict):
        return [found, *(item for value in found.values() for item in values(value))]
    if isinstance(found, list):
        return [found, *(item for value in found for item in values(value))]
    return [found]


def test_a_description_changed_on_both_sides_in_other_lines_is_merged_and_lands(bench):
    bench.open()
    described_by_the_author(bench, lc.OTHER_DESCRIPTION)
    before, logged = bench.tip(), entries()

    merged = said(bench.server.act(bench.name, "direct", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION))

    added = [entry for entry in entries() if entry["id"] not in {e["id"] for e in logged}]
    assert merged.made, merged.words
    assert description(bench) == lc.MERGED_DESCRIPTION
    assert [word for _, word, _ in made_since(bench, before)] == ["describe"]
    assert [entry["kind"] for entry in added] == ["describe"]
    (part,) = added[0]["parts"]
    assert (part["inputs"]["text"], part["over"]["text"]) == (lc.NEW_DESCRIPTION, lc.DESCRIPTION)
    assert lc.MERGED_DESCRIPTION in values(part)


def test_a_description_changed_on_both_sides_in_the_same_lines_is_held_with_gits_markers(bench):
    bench.open()
    described_by_the_author(bench, lc.RIVAL_DESCRIPTION)
    before, logged = bench.tip(), entries()
    reason = f"{lc.BOTH_SIDES}\n{lc.CONFLICT}"

    direct = bench.server.act(bench.name, "direct", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION)
    draft = bench.server.act_ok(bench.name, "scratch", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION).json["id"]
    posted = bench.server.post_all(bench.name, "comment")

    assert (direct.status, {key: direct.json.get(key) for key in ("error", "conflict", "value")}) == (REFUSED, {"error": reason, "conflict": lc.CONFLICT, "value": lc.RIVAL_DESCRIPTION})
    assert (posted.status, {key: posted.json.get(key) for key in ("error", "conflict", "value", "draft")}) == (REFUSED, {"error": reason, "conflict": lc.CONFLICT, "value": lc.RIVAL_DESCRIPTION, "draft": draft})
    assert description(bench) == lc.RIVAL_DESCRIPTION
    assert (bench.tip(), [e["id"] for e in entries()]) == (before, [e["id"] for e in logged])
    assert [d["id"] for d in bench.server.drafts(bench.name)] == [draft]
    assert lf.held_ids() == []


def test_a_command_that_meets_the_same_conflict_is_refused_with_the_same_text(bench, tmp_path):
    """A describe of the command is made over the description it read, so it meets a conflict on a replay alone: on a
    description another instance changed in the same lines it is held back, and its try again refused, with the text a
    describe of the page made now is refused with, git's merged text with this instance's side and the remote's."""
    bench.open()
    ref = g.review_ref(bench.name)
    theirs = lf.instance_commit(bench.store, bench.tip() or "", {g.DESCRIPTION_FILE: lc.RIVAL_DESCRIPTION}, "describe by Ada", "Ada", "reviewer")
    described_by_the_author(bench, lc.NEW_DESCRIPTION)
    eid = lf.action_of(bench.store, bench.tip() or "")
    lf.fetched(bench.store, ref, theirs)
    reason = f"{lc.BOTH_SIDES}\n{lc.CONFLICT}"

    ran = lf.replay(tmp_path, [ref])
    (held,) = lf.actions().held_items()
    listed = bench.command("held", "list")
    again = bench.command("held", "retry", eid)
    page = bench.server.act(bench.name, "direct", "describe", text=lc.NEW_DESCRIPTION, over=lc.DESCRIPTION)

    assert (ran.status, ran.err) == (0, "")
    assert (held["id"], held["kind"], held["reasons"], held["shows"].get("conflict")) == (eid, "describe", [reason], lc.CONFLICT)
    assert "\n".join(f"  {line}" for line in reason.rstrip("\n").split("\n")) in listed.out
    assert (page.status, page.json["error"], page.json["conflict"]) == (REFUSED, reason, lc.CONFLICT)
    assert (again.status, again.out, again.err.rstrip("\n")) == (1, "", f"coduck: {eid} is held back again: {page.json['error']}".rstrip("\n"))
    assert (description(bench), bench.tip()) == (lc.RIVAL_DESCRIPTION, theirs)


# Rule 395: the drafts a Post all consumes leave the drafts file under the same lock as its entry.


def test_a_post_all_stopped_before_its_drafts_were_written_leaves_none_to_post_again(repo, coduck, note, start_server, isolated, tmp_path):
    worktree = g.branch_worktree(repo, BRANCH, {"notes.txt": NOTES}, "Add epsilon", start=g.BRANCH)
    stopper = lf.Stopper(tmp_path, lf.log_file())
    server = start_server(stopper.env, gs.quiet_server())
    bench = Bench(repo, coduck, note, server, worktree, sf.state_path(isolated))
    bench.open()
    drafted = ["The first draft.", "The second draft."]
    ids = [server.act_ok(bench.name, "scratch", "reply", thread=CONVERSATION, body=body).json["id"] for body in drafted]
    before = bench.tip()

    stopper.arm("after")
    with contextlib.suppress(OSError, http.client.HTTPException):
        server.post_all(bench.name, "comment")
    stopped = stopper.stopped()
    server.restart()
    after_the_stop = bench.view()
    again = server.post_all(bench.name, "comment", "Nothing more.")

    assert stopped is not None and g.review_ref(bench.name) in stopped.moves()
    (posting,) = [entry for entry in entries() if entry["kind"] == "post" and entry["drafts"]["ids"] == ids]
    assert after_the_stop["drafts"] == []
    assert again.ok, again.body
    assert g.read_review(bench.store, bench.name).messages(CONVERSATION) == drafted
    assert [(word, action) for _, word, action in made_since(bench, before)][:1] == [("post", posting["id"])]
    assert [word for _, word, _ in made_since(bench, before)] == ["post", "post"]
    assert problems_of(bench) == []
