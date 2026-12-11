"""Rule 4.14 of the page of 1.7.0: the view of a review gives the repository its branch lives in, with the source it
came from, by the first of these that holds: the record's remote.url, which the ready signal checks; the record's
origin; its found.url; the clone here, the remote of its branch's upstream, then its remote origin; a clone here with
no remote, by its folder; else none. Each address is given without credentials (rule 4.15). A view whose record names
one of the three addresses starts no git process beyond those it started in 1.6.1; one whose record names none may
read the clone's configuration once, so that it costs what a view of a record with a remote costs on 1.6.1, 12, and
keeps nothing between requests (the coordinator's ruling on the release's bound of no more git than before)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

import gitfixtures as g
import gitstarts as gs
import reviewpage as rp

# The addresses of the cases, each of its own so that a source the view should not have read shows by its address.
READY_REMOTE = "https://example.test/acme/widgets-ready.git"
RECORDED_ORIGIN = "git@example.test-alias:acme/widgets.git"
FOUND = "https://example.test/acme/widgets-found.git"
FORK = "https://example.test/acme/widgets-fork.git"
FORK_WITH_TOKEN = "https://robot:s3cret@example.test/acme/widgets-fork.git"
CLONE_ORIGIN = "https://example.test/acme/widgets-here.git"
CLONE_ORIGIN_WITH_TOKEN = "https://robot:s3cret@example.test/acme/widgets-here.git"
RECORD_KEYS = ("remote", "origin", "found")


@dataclass(frozen=True)
class Case:
    """A case of rule 4.14: which of the record's sources it keeps, what the clone here holds (upstream: a remote fork
    as the branch's upstream beside the remote origin; origin: the remote origin alone; bare: no remote at all; gone:
    no clone here), the repository the view gives, and the bound of the git processes the view starts: as many as
    the view of 1.6.1 started for it, counted on that version, or, for a record that names no address, 12."""

    keeps: tuple[str, ...]
    clone: str
    repository: Callable[[g.Repo], dict | None]
    bound: int


CASES = {
    "the record's remote": Case(RECORD_KEYS, "upstream", lambda repo: {"source": "remote", "url": READY_REMOTE}, 12),
    "the record's origin": Case(("origin", "found"), "upstream", lambda repo: {"source": "origin", "url": RECORDED_ORIGIN}, 11),
    "the record's origin over a clone here with no remote": Case(("origin",), "bare", lambda repo: {"source": "origin", "url": RECORDED_ORIGIN}, 11),
    "the record's found": Case(("found",), "upstream", lambda repo: {"source": "found", "url": FOUND}, 11),
    "the upstream of the clone here": Case((), "upstream", lambda repo: {"source": "upstream", "url": FORK}, 12),
    "the remote origin of the clone here": Case((), "origin", lambda repo: {"source": "clone-origin", "url": CLONE_ORIGIN}, 12),
    "a clone here with no remote": Case((), "bare", lambda repo: {"source": "folder", "path": str(repo.root.resolve())}, 12),
    "no clone here and nothing recorded": Case((), "gone", lambda repo: None, 5),
    "no clone here and the record's origin": Case(("origin",), "gone", lambda repo: {"source": "origin", "url": RECORDED_ORIGIN}, 5),
}


def arranged(case: Case, repo: g.Repo, coduck, note, isolated, tmp_path: Path) -> str:
    """Opens the review of the demo repo's branch, rewrites its record to keep only the sources of the case, each with
    its own address, and makes the clone here hold what the case says; answers the review's name."""
    name = rp.opened(coduck, repo.worktree, note)
    record = {key: value for key, value in rp.kept(isolated, name).review.items() if key not in RECORD_KEYS}
    sources = {"remote": {"url": READY_REMOTE, "branch": g.BRANCH}, "origin": RECORDED_ORIGIN, "found": {"url": FOUND}}
    g.rewrite_review(rp.store(isolated), name, record | {key: sources[key] for key in case.keeps})
    if case.clone in ("upstream", "origin"):
        g.git(repo.root, "remote", "set-url", "origin", CLONE_ORIGIN_WITH_TOKEN)
    if case.clone == "upstream":
        g.add_setting(repo.root, "remote.fork.url", FORK_WITH_TOKEN)
        g.add_setting(repo.root, f"branch.{g.BRANCH}.remote", "fork")
        g.add_setting(repo.root, f"branch.{g.BRANCH}.merge", f"refs/heads/{g.BRANCH}")
    if case.clone == "bare":
        g.forget_setting(repo.root, "remote.origin.url")
    if case.clone == "gone":
        rp.move_away(repo, tmp_path)
    return name


@pytest.mark.parametrize("which", list(CASES))
def test_the_view_gives_the_repository_by_the_first_source_that_holds(which, repo, coduck, note, isolated, tmp_path, server):
    """Rules 4.14 and 4.15: the view names the repository and its source by the order of rule 4.14, each source
    above the one taken left out of the record, each below it present, every address without its credentials; and a
    review with no clone here still names the one its record gives (rule 4.19)."""
    case = CASES[which]
    name = arranged(case, repo, coduck, note, isolated, tmp_path)

    view = server.review(name)

    assert view.get("repository", "no repository field") == case.repository(repo)
    assert "s3cret" not in str(view.get("repository"))


@pytest.mark.parametrize("which", list(CASES))
def test_the_repository_costs_the_view_no_git_process_beyond_its_bound(which, repo, coduck, note, isolated, tmp_path, start_server):
    """Rule 4.14 within the release's bound that a review's page reads no more of git than before: the view, read a
    second time on a server whose pusher does not run, gives the repository and starts no more git processes than
    the case's bound: those of the view of 1.6.1 for the same review where the record names an address, 12 where it
    names none."""
    case = CASES[which]
    name = arranged(case, repo, coduck, note, isolated, tmp_path)
    starts = gs.Starts(tmp_path)
    server = start_server(starts.env, gs.quiet_server())
    server.get("/api/feed").expect_ok()
    server.review(name)

    found = starts.during(server, lambda: server.review(name))

    assert server.review(name).get("repository", "no repository field") == case.repository(repo)
    assert len(found) <= case.bound, starts.report(f"the view of the review, {which},", found, case.bound)


def test_a_review_as_the_command_opens_it_costs_the_view_what_it_cost_on_1_6_1(repo, coduck, note, start_server, tmp_path):
    """The bound of the release on the review as the command opens it, whose record names its origin and found: the
    view starts 11 git processes at most, as on 1.6.1, and reads nothing of the clone's configuration."""
    name = rp.opened(coduck, repo.worktree, note)
    starts = gs.Starts(tmp_path)
    server = start_server(starts.env, gs.quiet_server())
    server.get("/api/feed").expect_ok()
    server.review(name)

    found = starts.during(server, lambda: server.review(name))

    assert server.review(name).get("repository", "no repository field") == {"source": "origin", "url": g.ORIGIN}
    clone = repo.git_dir.resolve()
    of_clone = [s.shown(tmp_path) for s in found if s.command == "config" and s.repository is not None and Path(s.repository).resolve() == clone]
    assert (len(found) <= 11, of_clone) == (True, []), starts.report("the view of the review as opened", found, 11)


def test_a_review_as_the_command_opens_it_names_the_origin_of_its_clone(repo, coduck, note, isolated, server):
    """Rule 4.14 on a review as the command opens it, its record untouched: a branch with no upstream records no
    remote, so the view gives the record's origin, the remote origin of the clone the review was opened in, before
    the found.url the record holds beside it."""
    name = rp.opened(coduck, repo.worktree, note)
    record = rp.kept(isolated, name).review
    assert ("remote" in record, record.get("origin"), record.get("found")) == (False, g.ORIGIN, {"url": g.ORIGIN})

    view = server.review(name)

    assert view.get("repository", "no repository field") == {"source": "origin", "url": g.ORIGIN}
