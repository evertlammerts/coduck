"""The landing rules of the model where the oracle leaves them open, rules 369 and 370: a Post all judges each of its
drafts on what the drafts before it made, for the kinds of write whose effect a later draft can meet, the messages
they make among them, and answers MERGE where a drafted describe meets another description; a Post all held back
says every reason once; a write that names an edit the review lacks says that edit is held back; and the writes that
are never an entry of the log have no landing rule."""

from dataclasses import replace

import pytest

from coduck import model

NAME = "1-coduck:feature"
HEAD = "3f1a" * 10
NEW_HEAD = "7c2e" * 10
MERGE_BASE = "9d04" * 10
BLOB = "8b2e" * 10
THREAD = "1a2b3c4d"
MESSAGE = "0a1b2c3d"
EDIT = "9c0d1e2f"
OTHER_EDIT = "3b4c5d6e"
NEW_EDIT = "6a7b8c9d"
NEW_THREAD = "5b6c7d8e"
NEW_MESSAGE = "2d3e4f5a"
REPLY_MESSAGE = "7e8f9a0b"
DESCRIPTION = "Read the record of a review from its ref.\n"
NEW_DESCRIPTION = "Read the record of a review from its ref, once.\n"
PATH = "src/coduck/model.py"
CAME_IN = f"a message came in on thread {THREAD}; read it and resolve it again"


def review(**changed) -> model.Review:
    """An open review whose one thread holds two messages and whose edit EDIT is pending."""
    record = {"state": "open", "head": HEAD, "mergeBase": MERGE_BASE, "base": "main", "product": "1-coduck", "labels": []}
    threads = {THREAD: {"messages": 2, "resolved": False, "ids": ["5e6f7a8b", MESSAGE], "applied": []}}
    made = model.Review(name=NAME, record=record, description=DESCRIPTION, blob=BLOB, threads=threads, edits={EDIT: "pending"}, status=model.NEEDS_INPUT)
    return replace(made, **changed)


def post(*drafts: dict) -> model.Part:
    return model.Part("post", {"verdict": "comment", "drafts": list(drafts)})


def draft(kind: str, inputs: dict, over: dict | None = None, made: dict | None = None) -> dict:
    return {"kind": kind, "inputs": inputs, "over": over or {}, "made": made or {}}


REPLY = draft("reply", {"thread": THREAD, "body": "Fixed.", "mark": False}, made={"message": REPLY_MESSAGE})


def resolve(messages: int) -> dict:
    return draft("resolve", {"thread": THREAD}, {"messages": messages})


def replacing(edit: str, made: str) -> dict:
    return draft("edit", {"path": PATH, "replaces": [edit]}, {"pending": [edit]}, {"edit": made})


def test_a_drafted_resolve_is_judged_on_the_messages_the_drafts_before_it_added():
    assert model.lands(post(REPLY, resolve(3)), review()) == model.Landing(model.LANDS)
    assert model.lands(post(REPLY, resolve(2)), review()) == model.Landing(model.HELD, CAME_IN)


def test_a_drafted_apply_makes_its_edit_pending_and_its_message_applied_for_the_drafts_after_it():
    apply = draft("apply", {"thread": THREAD, "message": MESSAGE}, made={"edit": NEW_EDIT})

    assert model.lands(post(apply, replacing(NEW_EDIT, OTHER_EDIT)), review()) == model.Landing(model.LANDS)
    assert model.lands(post(replacing(NEW_EDIT, OTHER_EDIT)), review()) == model.Landing(model.HELD, f"edit {NEW_EDIT} is held back with the entry that made it")
    assert model.lands(post(apply, apply), review()) == model.Landing(model.LANDS)


def test_a_drafted_edit_makes_its_edit_pending_and_withdraws_those_it_replaces_for_the_drafts_after_it():
    first = replacing(EDIT, NEW_EDIT)

    assert model.lands(post(first), review()) == model.Landing(model.LANDS)
    assert model.lands(post(first, replacing(EDIT, OTHER_EDIT)), review()) == model.Landing(model.HELD, f"edit {EDIT} was taken in or withdrawn meanwhile")
    assert model.lands(post(first, replacing(NEW_EDIT, OTHER_EDIT)), review()) == model.Landing(model.LANDS)


def test_a_drafted_withdraw_leaves_the_edit_withdrawn_for_the_drafts_after_it():
    withdraw = draft("withdraw", {"edit": EDIT})

    assert model.lands(post(withdraw, replacing(EDIT, NEW_EDIT)), review()) == model.Landing(model.HELD, f"edit {EDIT} was taken in or withdrawn meanwhile")


def test_a_post_all_with_a_drafted_describe_that_meets_another_description_merges():
    describe = draft("describe", {"text": NEW_DESCRIPTION}, {"text": DESCRIPTION})
    other = review(description="Read the record of a review.\n")

    assert model.lands(post(REPLY, describe), review()) == model.Landing(model.LANDS)
    assert model.lands(post(REPLY, describe), other) == model.Landing(model.MERGE)
    assert model.lands(post(resolve(1), describe), other) == model.Landing(model.HELD, CAME_IN)


def test_a_post_all_held_back_says_every_reason_once_in_its_order():
    showed = {"description": BLOB, "head": HEAD, "base": "main", "marks": 0}
    approval = model.Part("post", {"verdict": "approve", "drafts": [resolve(1)]}, {"showed": showed})
    done = {"state": "done", "head": HEAD, "mergeBase": MERGE_BASE, "base": "main"}

    moved = model.lands(approval, review(record={"state": "open", "head": NEW_HEAD, "mergeBase": MERGE_BASE, "base": "main"}))
    finished = model.lands(post(resolve(2), resolve(2), replacing(EDIT, NEW_EDIT)), review(record=done, status=None))

    changed = f"review {NAME} changed since you read it (its description, its recorded head, its base or a mark needs input): read it again and approve again"
    assert moved == model.Landing(model.HELD, f"{changed}; {CAME_IN}")
    done_words = [f"review {NAME} is done, and a done review takes no {what}" for what in ("Post all", "resolve or reopen", "edit")]
    assert finished == model.Landing(model.HELD, "; ".join(done_words))



def test_a_drafted_apply_finds_the_message_a_draft_before_it_made():
    opened = draft("thread", {"body": "Why one line?", "mark": False}, made={"thread": NEW_THREAD, "message": NEW_MESSAGE})
    replied = draft("reply", {"thread": NEW_THREAD, "body": "Use two.", "mark": False}, made={"message": REPLY_MESSAGE})

    def apply(message: str) -> dict:
        return draft("apply", {"thread": NEW_THREAD, "message": message}, made={"edit": NEW_EDIT})

    assert model.lands(post(opened, apply(NEW_MESSAGE)), review()) == model.Landing(model.LANDS)
    assert model.lands(post(opened, replied, apply(REPLY_MESSAGE)), review()) == model.Landing(model.LANDS)
    assert model.lands(post(opened, apply(REPLY_MESSAGE)), review()) == model.Landing(model.HELD, "the message of this suggestion is held back")


@pytest.mark.parametrize("kind", ["pull", "withdraw", "edit"])
def test_a_write_that_names_an_edit_the_review_lacks_says_that_edit_is_held_back(kind):
    named = draft(kind, {"edit": OTHER_EDIT}) if kind != "edit" else replacing(OTHER_EDIT, NEW_EDIT)

    held = model.lands(model.Part(**named), review())

    assert held == model.Landing(model.HELD, f"edit {OTHER_EDIT} is held back with the entry that made it")


@pytest.mark.parametrize("kind", ["register", "migrate", "project"])
def test_a_write_that_is_never_an_entry_has_no_landing_rule(kind):
    with pytest.raises(ValueError, match=f"no landing rule for a part {kind}"):
        model.lands(model.Part(kind), review())
