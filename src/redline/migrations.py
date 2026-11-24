"""The steps that bring a review from one format to the next, rule 46: one function per step, keyed by the format
it starts from, so that a new format adds a step and changes nothing else."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from redline import git, review

# A migration writes as no one's side, under a name of its own that wait and the turn never take for a write.
MIGRATOR = review.Writer("redline", None)


def to_2(git_dir: Path, number: int, current: review.Snapshot) -> dict:
    """Format 2: the review records its format and the names the reviewer wrote under before writes recorded their
    side, taken from the web user's name in the repo's settings now; a finished review that lacks the time it
    finished gets the time of the commit that finished it, and a closed one that lacks its span the span it has
    now."""
    record = current.review
    lacking: dict = {}
    if record["state"] != "open" and "finished" not in record:
        lacking["finished"] = review.iso(finished_at(git_dir, number, current.commit))
    if record["state"] == "closed" and "closedHead" not in record:
        between = review.live_span(git_dir, record)
        lacking |= {"closedBase": between.start, "closedHead": between.head}
    kept = {k: v for k, v in record.items() if k not in ("format", "reviewers")}
    return {"format": 2, "reviewers": [review.webuser(git_dir)]} | kept | lacking


STEPS: dict[int, Callable[[Path, int, review.Snapshot], dict]] = {1: to_2}


def finished_at(git_dir: Path, number: int, tip: str) -> int:
    """The committer time of the first commit of review number's chain, which ends at tip, whose review is no longer
    open; each commit's record is read as the tip's is, so that one that is no JSON object refuses the review."""
    chain = [sha for sha, _, _ in git.authored(git_dir, tip)]
    records = git.read_blobs(git_dir, [f"{sha}:review.json" for sha in chain])
    finished = next(sha for sha, data in zip(chain, records, strict=True) if data is not None and review.record_of(git_dir, number, data)["state"] != "open")
    return git.commit_times(git_dir, [finished])[finished]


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
        result = STEPS[start](git_dir, number, current)
        if review.format_in(git_dir, number, result) != start + 1:
            raise review.Refused(f"the step from format {start} of review {number} of {review.repo_name(git_dir)} does not write format {start + 1}")
        return {"review.json": review.dump(result)}

    return change
