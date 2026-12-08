"""What the tests share of the stored form of rules 351 and 354: the message of a commit CoDuck writes, read without
the line of what its action was made over and without its Action trailer, each checked for its form as it is taken
out, so that a test pins the rest of a message as it pinned it before they came; and a review's head recorded by the
explicit action of the server."""

from __future__ import annotations

import json
import re

ACTION = re.compile(r"Action: (?P<id>[0-9a-f]{32})")
# The trailers that follow Action, rule 351; Head and Merge-Base come before it.
AFTER_ACTION = ("Role: ", "Through: ", "Coduck: ")


def parts_of(message: str) -> tuple[str, dict, list[str]]:
    """The subject of a commit's message, what its action was made over and its trailers, one per line. It fails
    unless the message is its subject, one paragraph of one line of JSON that holds a mapping under over and nothing
    else, and the paragraph of the trailers."""
    paragraphs = message.rstrip("\n").split("\n\n")
    assert len(paragraphs) == 3, f"the message {message!r} is not a subject, a line of JSON and the trailers"
    subject, made_over, trailers = paragraphs
    assert "\n" not in subject and "\n" not in made_over, message
    over = json.loads(made_over)
    assert isinstance(over, dict) and list(over) == ["over"] and isinstance(over["over"], dict), message
    return subject, over["over"], trailers.split("\n")


def action_of(lines: list[str]) -> str:
    """The action id of the one Action trailer among the trailers, which follows Head and Merge-Base and comes before
    Role, Through and Coduck, rule 351."""
    found = [n for n, line in enumerate(lines) if line.startswith("Action:")]
    assert len(found) == 1, f"the trailers {lines} hold {len(found)} Action trailers"
    (at,) = found
    named = ACTION.fullmatch(lines[at])
    assert named is not None, f"{lines[at]!r} names no action id of 32 hex digits"
    assert not [line for line in lines[:at] if line.startswith(AFTER_ACTION)], lines
    assert [line for line in lines[at + 1 :] if not line.startswith(AFTER_ACTION)] == [], lines
    return named["id"]


def without_action(message: str) -> str:
    """The message as CoDuck wrote it before 1.5.0: the subject, a blank line and the trailers but Action, after the
    form of the line of what it was made over and of the Action trailer is checked, as parts_of and action_of do."""
    subject, _, lines = parts_of(message)
    action_of(lines)
    kept = [line for line in lines if not line.startswith("Action:")]
    return f"{subject}\n" + ("\n" + "".join(f"{line}\n" for line in kept) if kept else "")


def without_action_trailer(lines: list[str]) -> list[str]:
    """The trailers of a commit but Action, after its form is checked as action_of does."""
    action_of(lines)
    return [line for line in lines if not line.startswith("Action:")]


def head_over(view: dict) -> dict:
    """What the explicit action head is made over, as the view of a review gives it, rules 354 and 356: the recorded
    span and the base, with the URL of the remote whose branch the base is, left out for a local base."""
    record = view["review"]
    remote = {"baseRemote": record["baseRemote"]} if "baseRemote" in record else {}
    return {"head": view["recorded"]["head"], "mergeBase": view["recorded"]["mergeBase"], "base": record["base"]} | remote


def record_head(server, name: str):
    """Records the head of the review's branch in this machine's clone as the review's head, by the explicit action
    head, made over what the view gives (head_over), rule 354. Answers the server's answer."""
    return server.post(f"{server.at(name)}/head", {"over": head_over(server.review(name))})


def approval_over(name: str) -> dict:
    """What an approval that a test makes in its own process with review.post_all is made over, as the route takes it
    from what the page showed, rules 356 and 370: the four values the view of the review gives, the base as one value
    with its remote."""
    from coduck import review, server
    from conftest import showed_of

    return server.showed_of(showed_of(review.review_view(name)))
