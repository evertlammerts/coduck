"""Rules 430 to 434, 456 and 159 where the oracle tests do not decide them: a remote written with a query names the
repository it names without one, as an origin and a recorded remote are kept; a clone of no product of the review
that holds its recorded head reads its code, as it found the review; wait puts its clone in the registry as every
command that finds its review there does; the view of a linked file reads one catalog for every clone it tries; and
two registers of different clones at once both stay in the registry."""

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import pytest

import gitfixtures as g
import linkcases as lc
import statefixtures as sf
from coduck import issues, links
from conftest import PRODUCT

# A remote of the product's origin and one of a fork, each written with a token in its query.
ORIGIN_WITH_QUERY = f"{g.ORIGIN}.git?token=example-token#top"
FORK_WITH_QUERY = "https://example.test/fork/coduck.git?token=example-token"
FORK = "https://example.test/ada/coduck-fork"


def registered(isolated) -> dict:
    return json.loads((isolated.state / "coduck" / "clones.json").read_text())["clones"]


def test_a_clone_whose_remote_carries_a_query_is_a_clone_of_the_product_with_that_origin(repo, coduck, isolated, note):
    g.git(repo.root, "config", "remote.origin.url", ORIGIN_WITH_QUERY)

    opened = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))

    assert opened.status == 0, opened.err
    record = g.read_review(sf.state_path(isolated), coduck.opened(opened)).review
    assert (record["product"], record["found"], record["origin"]) == (PRODUCT, {"url": f"{g.ORIGIN}.git"}, f"{g.ORIGIN}.git")
    assert issues.one_repository(ORIGIN_WITH_QUERY, g.ORIGIN) and issues.one_repository("https://ada:example-token@example.test/coduck#readme", g.ORIGIN)
    assert not issues.one_repository("https://example.test/coduck-two?coduck", g.ORIGIN)


def test_ready_finds_the_remote_the_record_names_where_the_clone_writes_it_with_a_query(repo, coduck, server, isolated, note):
    g.git(repo.root, "remote", "add", "fork", FORK_WITH_QUERY)
    g.git(repo.root, "config", f"branch.{g.BRANCH}.remote", "fork")
    g.git(repo.root, "config", f"branch.{g.BRANCH}.merge", f"refs/heads/{g.BRANCH}")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.post_all(name, "approve").expect_ok()
    g.pushed(repo.worktree, "fork")

    said = coduck(repo.worktree, "review", "ready")

    assert sf.outcome(said) == (0, f"review {name} is ready\n", "")
    assert g.read_review(sf.state_path(isolated), name).review["remote"] == {"url": "https://example.test/fork/coduck.git", "branch": g.BRANCH}


def test_a_fork_clone_with_the_branch_at_the_recorded_head_reads_the_code_and_enters_no_registry(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    fork = tmp_path / "forks" / "fork"
    g.git(tmp_path, "clone", "-q", "-b", g.BRANCH, str(repo.root), str(fork))
    g.git(fork, "remote", "set-url", "origin", FORK)
    shutil.move(repo.root, tmp_path / "moved")
    before = registered(isolated)

    shown = coduck(fork, "review", "show")
    commented = coduck(fork, "review", "comment", "notes.txt:1", note("On the first line.\n"))
    named = coduck(fork, "review", "show", "-r", name)

    assert shown.status == 0, shown.err
    assert f"clone {(fork / '.git').resolve()}" in shown.out.split("\n")
    assert sf.outcome(commented)[0::2] == (0, ""), commented.err
    assert f"clone {(fork / '.git').resolve()}" in named.out.split("\n")
    assert registered(isolated) == before


def test_wait_puts_the_clone_it_finds_its_review_in_in_the_registry_and_refuses_one_it_cannot_read(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    moved = tmp_path / "moved" / repo.root.name
    moved.parent.mkdir()
    shutil.move(repo.root, moved)
    g.repair_worktrees(moved)

    waited = coduck(repo.worktree, "review", "wait", "-t", "0")
    after = registered(isolated)
    file = isolated.state / "coduck" / "clones.json"
    file.write_text("[]\n")
    refused = coduck(repo.worktree, "review", "wait", "-r", name, "-t", "0")

    assert (waited.status, waited.out, waited.err.startswith(f"no news on review {name} since ")) == (1, "", True), waited.err
    assert after[PRODUCT][-1] == str((moved / ".git").resolve())
    assert sf.outcome(refused) == (1, "", f"coduck: the registry of clones {file} cannot be read: it is no object of a format and the clones; mend it or take it away\n")


def test_the_view_of_a_linked_file_reads_one_catalog_for_every_clone_it_tries(coduck, note, tmp_path, isolated, monkeypatch):
    sf.seed(isolated, sf.REVIEWED, message=sf.MADE_FOR_REVIEWS)
    for n in range(3):
        made = g.github_clone(tmp_path / "clones", f"demo-{n}", lc.OWNER, lc.REPO)
        g.fetched(made.root, "origin/main", g.commit_of(made.root, "main"))
        g.git(made.worktree, "branch", "-m", f"topic-{n}")
        coduck.opened(coduck(made.worktree, "review", "new", "-p", PRODUCT, note(f"# A review of demo {n}\n")))
    built = []
    catalog = issues.catalog
    monkeypatch.setattr(issues, "catalog", lambda *args, **kwargs: built.append(1) or catalog(*args, **kwargs))

    shown = links.linked_view(f"{lc.BASE}/blob/main/{quote('notes.txt')}")

    assert (shown.get("ref"), len(built)) == ("main", 1)


@pytest.mark.parametrize("count", [6])
def test_registers_of_different_clones_at_once_all_stay_in_the_registry(coduck, isolated, tmp_path, count):
    sf.seed(isolated, sf.REVIEWED, message=sf.MADE_FOR_REVIEWS)
    made = [g.make_repo(tmp_path / f"clone-{n}", f"clone-{n}") for n in range(count)]

    with ThreadPoolExecutor(count) as pool:
        results = list(pool.map(lambda clone: coduck(clone.worktree, "product", "register"), made))

    assert [r.status for r in results] == [0] * count, [r.err for r in results]
    assert sorted(registered(isolated)[PRODUCT]) == sorted(str(clone.git_dir.resolve()) for clone in made)


def test_a_clone_of_something_else_with_a_branch_of_that_name_reads_and_writes_nothing_of_the_review(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    recorded = g.head(repo.worktree)
    other = g.make_repo(tmp_path / "others", "other", origin=FORK)
    theirs = g.restamp(other.worktree, sf.T0)
    g.prune_unreachable(other.root)
    # The other clone holds the review's recorded commit, as after a fetch, on no branch of its own.
    g.git(other.root, "fetch", "-q", str(repo.root), g.BRANCH)
    store = sf.state_path(isolated)
    before = g.rev_parse(store, g.review_ref(name))

    shown = coduck(other.worktree, "review", "show", "-r", name)
    headed = coduck(other.worktree, "review", "head", "-r", name)

    assert theirs != recorded
    assert f"clone {repo.git_dir.resolve()}" in shown.out.split("\n"), shown.out + shown.err
    assert (headed.status, headed.out) == (0, f"review {name} has head {recorded} recorded already\n"), headed.err
    assert g.rev_parse(store, g.review_ref(name)) == before
    assert g.read_review(store, name).review["head"] == recorded


def test_the_view_of_a_linked_file_takes_no_review_where_a_command_in_that_clone_would_be_refused_for_two(coduck, note, tmp_path, isolated):
    sf.seed(isolated, sf.REVIEWED, message=sf.MADE_FOR_REVIEWS)
    coduck.ok(tmp_path, "product", "new", "-t", "CoDuck's page")
    made = g.github_clone(tmp_path / "clones", "demo", lc.OWNER, lc.REPO)
    g.fetched(made.root, "origin/main", g.commit_of(made.root, "main"))
    g.git(made.worktree, "branch", "-m", "topic")
    g.fetched(made.root, "origin/topic", g.head(made.worktree))
    address = f"{lc.BASE}/blob/topic/{quote('notes.txt')}"
    first = coduck.opened(coduck(made.worktree, "review", "new", "-p", PRODUCT, note("# A review of the topic\n")))

    with_one = links.linked_view(address)
    coduck.opened(coduck(made.worktree, "review", "new", "-p", "2-coducks-page", note("# The same branch for the page\n")))
    with_two = links.linked_view(address)
    refused = coduck(made.worktree, "review", "show")

    assert with_one == {"review": first, "path": "notes.txt"}
    assert "review" not in with_two and with_two.get("ref") == "topic"
    assert refused.status == 1 and "name the review with -r" in refused.err
