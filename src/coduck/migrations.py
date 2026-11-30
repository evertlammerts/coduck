"""The steps that bring a review from one format to the next, rule 46: one function per step, keyed by the format
it starts from, so that a new format adds a step and changes nothing else. Formats 1 to 5 were written when CoDuck
had another name, under another ref and with another state folder; a migration moves both."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

from coduck import git, review

# A migration writes as no one's side, under a name of its own that wait and what is new never take for a write.
MIGRATOR = review.Writer("coduck", None)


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


def to_6(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 6: the review is kept under the ref that its number names since CoDuck has its name, and its commits
    from here on name the version that wrote them in the Coduck trailer; nothing changes in its files but the
    format."""
    return {"review.json": review.dump(current.review | {"format": 6})}


STEPS: dict[int, Callable[[Path, int, review.Snapshot], dict[str, bytes]]] = {1: to_2, 2: to_3, 3: to_4, 4: to_5, 5: to_6}


def finishing(git_dir: Path, number: int, tip: str) -> str:
    """The first commit of review number's chain, which ends at tip, whose review is no longer open; each commit's
    record is read as the tip's is, so that one that is no JSON object refuses the review."""
    chain = [sha for sha, _, _ in git.authored(git_dir, tip)]
    records = git.read_blobs(git_dir, [f"{sha}:review.json" for sha in chain])
    return next(sha for sha, data in zip(chain, records, strict=True) if data is not None and review.record_of(git_dir, number, data)["state"] != "open")


def reviews_at(git_dir: Path, tips: dict[int, str]) -> dict[int, dict]:
    """The record of each numbered ref that holds a review.json, read in whatever format it is in."""
    blobs = git.read_blobs(git_dir, [f"{tip}:review.json" for tip in tips.values()])
    return {number: review.record_of(git_dir, number, data) for number, data in zip(tips, blobs, strict=True) if data is not None}


def migrate(git_dir: Path) -> int:
    """Brings every review of the repo to the format this version reads, one commit per step, and to the ref this
    version keeps it under, and says how many reviews it changed. A numbered ref that holds no review.json is no
    review, and is passed over as the listing passes over it. Refused, before it writes anything, when a review
    holds no record it can read, states no format or is in a newer format, and when a number names a review both
    where formats 1 to 5 were kept and where this version keeps reviews."""
    current, unmoved = review.numbers_by_place(git_dir)
    reviews, former = reviews_at(git_dir, current), reviews_at(git_dir, unmoved)
    for number, record in [*reviews.items(), *former.items()]:
        if review.format_in(git_dir, number, record) > review.FORMAT:
            review.readable(git_dir, number, record)
    for number in sorted(set(reviews) & set(former)):
        raise review.Refused(f"review {number} of {review.repo_name(git_dir)} is kept twice, under {review.former_ref(number)} and under {review.ref(number)}: delete the ref that is not the review, then migrate again")
    migrated = 0
    for number in former:
        move(git_dir, number)
        migrated += 1
    for number in reviews:
        changed = False
        while (found := review.format_in(git_dir, number, review.tip_of(git_dir, number).review)) < review.FORMAT:
            review.update(git_dir, number, MIGRATOR, review.MIGRATE, stepped(git_dir, number, found), read=review.tip_of)
            changed = True
        migrated += 1 if changed else 0
    return migrated


def move(git_dir: Path, number: int) -> None:
    """Brings a review kept where formats 1 to 5 were to this version's format and ref: the commits of its steps on
    top of its newest commit, then one transaction that puts the last of them under the review's ref and deletes the
    former ref while it still holds the commit the steps started from. Made again from the new newest commit when
    another writer moved the former ref first, so that no write is lost and the review is under one ref throughout."""
    failure = None
    for _ in range(review.ATTEMPTS):
        start = git.ref_commit(git_dir, review.former_ref(number))
        if start is None:
            return
        current = review.snapshot(git_dir, start)
        while (found := review.format_in(git_dir, number, current.review)) < review.FORMAT:
            made = stepped(git_dir, number, found)(current)
            current = review.snapshot(git_dir, review.commit_change(git_dir, current, made, review.MIGRATE, MIGRATOR))
        try:
            git.move_ref(git_dir, review.former_ref(number), start, review.ref(number), current.commit)
            return
        except git.GitError as error:
            failure = error
        review.pause()
    raise review.Refused(f"could not move {review.former_ref(number)} to {review.ref(number)}: {failure}")


def move_state() -> bool:
    """Empties the state folder of the versions that wrote formats 1 to 5 into this version's, and says whether
    there was one: its registered repos join the list, but for one whose name another repo holds there; each file
    of drafts moves, but for one whose name a file holds there; and the former folder goes, with its key and what
    it remembers of runs, which a server makes anew."""
    former, current = review.former_state_dir(), review.state_dir()
    if not former.is_dir():
        return False
    listed = former / "repos"
    if listed.is_file():
        with review.repos_list() as (file, paths):
            for path in [Path(line) for line in listed.read_text().split("\n") if line.strip()]:
                if review.repo_name(path) not in {review.repo_name(held) for held in paths}:
                    file.write(f"{path}\n")
                    paths.append(path)
    drafts = former / "drafts"
    if drafts.is_dir():
        (current / "drafts").mkdir(parents=True, exist_ok=True)
        for file in sorted(drafts.iterdir()):
            if not (current / "drafts" / file.name).exists():
                file.rename(current / "drafts" / file.name)
    shutil.rmtree(former)
    return True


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
