"""The steps that bring a review from one format to the next, rule 46: one function per step, keyed by the format
it starts from, so that a new format adds a step and changes nothing else."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from redline import git, review

# A migration writes as no one's side, under a name of its own that wait and what is new never take for a write.
MIGRATOR = review.Writer("redline", None)


def to_2(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 2: the review records its format and the names the reviewer wrote under before writes recorded their
    side, taken from the web user's name in the repo's settings now; a finished review that lacks the time it
    finished gets the time of the commit that finished it, and a closed one that lacks its span the span it has
    now."""
    record = current.review
    lacking: dict = {}
    if record["state"] != "open" and "finished" not in record:
        finished = finishing(git_dir, number, current.commit)
        lacking["finished"] = review.iso(git.commit_times(git_dir, [finished])[finished])
    if record["state"] == "closed" and "closedHead" not in record:
        between = review.live_span(git_dir, record)
        lacking |= {"closedBase": between.start, "closedHead": between.head}
    kept = {k: v for k, v in record.items() if k not in ("format", "reviewers")}
    return {"review.json": review.dump({"format": 2, "reviewers": [review.webuser(git_dir)]} | kept | lacking)}


def to_3(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 3: the conversation can hold the ready signal, rule 52, and notes are files of their own, rule 56. The
    note a done review was marked done with becomes a note, added under the name and on the side of the commit that
    marked it done, at the time it finished, when it holds what a note must hold; nothing else changes but the
    format."""
    record = current.review
    made = {"review.json": review.dump({k: v for k, v in record.items() if k != "note"} | {"format": 3})}
    try:
        text = review.note_text(record.get("note"))
    except review.Malformed:
        return made
    finished = finishing(git_dir, number, current.commit)
    (by,) = [c for c in review.changes(git_dir, {number: current.commit})[number] if c.sha == finished]
    note = {"author": by.author, "role": by.side(record["reviewers"]), "at": record["finished"], "text": text, "seq": 1}
    made[review.note_file(review.fresh_id(set()))] = review.dump(note)
    return made


def to_4(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 4: a message and the opening of a thread can record the name a command posted them through for the
    reviewer, rule 59; nothing changes but the format."""
    return {"review.json": review.dump(current.review | {"format": 4})}


def to_5(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 5: a review can hold run specifications, files of their own, rule 73; nothing changes but the
    format."""
    return {"review.json": review.dump(current.review | {"format": 5})}


STEPS: dict[int, Callable[[Path, int, review.Snapshot], dict[str, bytes]]] = {1: to_2, 2: to_3, 3: to_4, 4: to_5}


def finishing(git_dir: Path, number: int, tip: str) -> str:
    """The first commit of review number's chain, which ends at tip, whose review is no longer open; each commit's
    record is read as the tip's is, so that one that is no JSON object refuses the review."""
    chain = [sha for sha, _, _ in git.authored(git_dir, tip)]
    records = git.read_blobs(git_dir, [f"{sha}:review.json" for sha in chain])
    return next(sha for sha, data in zip(chain, records, strict=True) if data is not None and review.record_of(git_dir, number, data)["state"] != "open")


def migrate(git_dir: Path) -> int:
    """Brings every review of the repo to the format this version reads, one commit per step, and says how many
    reviews it changed. A numbered ref that holds no review.json is no review, and is passed over as the listing
    passes over it. Refused, before it writes anything, when a review holds no record it can read, states no format
    or is in a newer format."""
    tips = review.numbers(git_dir)
    blobs = git.read_blobs(git_dir, [f"{tip}:review.json" for tip in tips.values()])
    reviews = {number: review.record_of(git_dir, number, data) for number, data in zip(tips, blobs, strict=True) if data is not None}
    for number, record in reviews.items():
        if review.format_in(git_dir, number, record) > review.FORMAT:
            review.readable(git_dir, number, record)
    migrated = 0
    for number in reviews:
        changed = False
        while (found := review.format_in(git_dir, number, review.tip_of(git_dir, number).review)) < review.FORMAT:
            review.update(git_dir, number, MIGRATOR, review.MIGRATE, stepped(git_dir, number, found), read=review.tip_of)
            changed = True
        migrated += 1 if changed else 0
    return migrated


def stepped(git_dir: Path, number: int, start: int) -> Callable[[review.Snapshot], dict[str, bytes]]:
    """The change of one step, from format start, which changes nothing in a review another run migrated meanwhile,
    and is refused when the step does not leave the review in the next format, so that no migration runs without
    end."""

    def change(current: review.Snapshot) -> dict[str, bytes]:
        if review.format_in(git_dir, number, current.review) != start:
            return {}
        made = STEPS[start](git_dir, number, current)
        if review.format_in(git_dir, number, json.loads(made["review.json"])) != start + 1:
            raise review.Refused(f"the step from format {start} of review {number} of {review.repo_name(git_dir)} does not write format {start + 1}")
        return made

    return change
