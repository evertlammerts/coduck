"""Rules 450 to 455, in the form of rules 525 and 526: coduck gh pr checkout needs gh on the PATH, and refuses before
anything else without it; CoDuck's options follow checkout, and every argument from the first that is none of them is
gh's; the spelling of 1.6.0, coduck pr checkout, is refused as no command. It runs gh pr checkout as typed and
then gh pr view of the branch gh checked out, and nothing else of gh; the head the view names must be on that branch.
The review is opened in the worktree gh checked out, against the pull request's base, with its title and text as the
description and its address as a note, naming the remote of the upstream gh set where that is the branch of its own
name. A branch with an open review is only checked out, and a failing gh opens nothing. The gh of every test is the
stand-in of tests/ghfixtures.py, behind which the PATH holds git alone, and the isolation of every test leaves gh no
token and no configuration of the user's."""

import json
import os
from pathlib import Path

import pytest

import ghfixtures as gh
import gitfixtures as g
import statefixtures as sf
from conftest import GH_TOKENS, PRODUCT

DOUBLE = "-" * 2
BRANCH = "split-height"
NAME = f"{PRODUCT}:{BRANCH}"
NUMBER = 12
URL = f"https://example.test/coduck/pull/{NUMBER}"
TITLE = "Keep the split as tall as its column"
BODY = "The split view keeps its height.\r\nIt no longer shrinks when a file opens.\r\n"
TEXT = f"# {TITLE}\n\nThe split view keeps its height.\nIt no longer shrinks when a file opens.\n"
FORK = "https://example.test/fork/coduck.git"
SWITCHED = f"Switched to a new branch '{BRANCH}'\n"
NO_GH = "coduck gh pr checkout runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login"


@pytest.fixture
def stand_in(tmp_path) -> gh.Gh:
    return gh.stand_in(tmp_path / "gh")


def pulled(repo: g.Repo, remote: str = "origin") -> str:
    """The head of the pull request, a commit after main that the clone holds as gh's fetch left it, under the
    tracking branch of the pull request's branch of the remote given, and on no local branch; that remote's main, the
    pull request's base, is main as the clone has it."""
    g.create_branch(repo.root, "incoming", "main")
    head = g.commit_on_main(repo, {"split.txt": "The split keeps its height.\n"}, "Keep the split as tall as its column", branch="incoming")
    g.fetched(repo.root, f"{remote}/{BRANCH}", head)
    g.fetched(repo.root, f"{remote}/main", g.commit_of(repo.root, "main"))
    g.delete_branch(repo.root, "incoming")
    return head


def checkout(head: str, branch: str = BRANCH, merge: str | None = f"refs/heads/{BRANCH}", remote: str | None = "origin") -> gh.Checkout:
    """gh pr checkout of the pull request as gh makes the branch of a pull request of the repository itself."""
    return gh.Checkout(branch, head, remote, merge)


def view(head: str, base: str = "main", body: str = BODY, repository: str = g.ORIGIN) -> gh.View:
    return gh.View(gh.pull_request(NUMBER, TITLE, body, base, head, BRANCH, repository))


def opened(name: str, branch: str) -> str:
    return f"opened review {name} of {branch} for product {PRODUCT}\n"


def registry(isolated) -> dict | None:
    """The registry of clones of the test's state repository, None where none was written."""
    path = isolated.state / "coduck" / "clones.json"
    return json.loads(path.read_text()) if path.exists() else None


def notes_of(found: g.ReviewTree) -> dict[str, dict]:
    """The notes of a review's commit, by id."""
    return {path.removeprefix("notes/").removesuffix(".json"): json.loads(text) for path, text in found.files.items() if path.startswith("notes/")}


def test_without_gh_on_the_path_it_is_refused_before_anything_else(repo, coduck, isolated, tmp_path):
    alone = gh.only_git(tmp_path / "git-alone")
    nowhere = tmp_path / "nowhere"
    nowhere.mkdir()
    store = sf.state_path(isolated)
    before = (g.refs(store), registry(isolated), g.refs(repo.root, "refs/heads/"), g.worktrees(repo.root))
    # Outside every clone, and with an option that names nothing, the missing gh is still what it says first.
    asked = [(repo.root, ("gh", "pr", "checkout", str(NUMBER))), (repo.root, ("gh", "pr", "checkout", "-p", "nothing", str(NUMBER))), (nowhere, ("gh", "pr", "checkout", str(NUMBER)))]

    made = [coduck(cwd, *args, env={"PATH": str(alone)}) for cwd, args in asked]

    assert [path.name for path in alone.iterdir()] == ["git"]
    assert [sf.outcome(result) for result in made] == [(1, "", f"coduck: {NO_GH}\n")] * len(asked)
    assert (g.refs(store), registry(isolated), g.refs(repo.root, "refs/heads/"), g.worktrees(repo.root)) == before


def test_every_argument_after_checkout_reaches_gh_as_given(repo, coduck, isolated, stand_in):
    head = pulled(repo)
    # gh's -b names the local branch, which takes the place of the pull request's own.
    stand_in.play(checkout(head, branch="keep-split"), view(head))
    given = ["-b", "keep-split", f"{DOUBLE}force", DOUBLE, str(NUMBER)]

    made = coduck(repo.root, "gh", "pr", "checkout", "-l", "page", *given, env=stand_in.env())

    starts = stand_in.starts()
    assert made.status == 0, made.err
    assert starts[0].args == ["pr", "checkout", *given]
    assert len(starts) == 2
    record = g.read_review(sf.state_path(isolated), f"{PRODUCT}:keep-split").review
    assert (record["branch"], record.get("labels"), record["head"]) == ("keep-split", ["page"], head)


def test_coducks_options_end_at_the_first_argument_that_is_none_of_them(repo, coduck, isolated, stand_in):
    """Rule 525: from the first argument that is no option of CoDuck's and no value of one on, every argument is gh's,
    CoDuck's letters among them; gh pr checkout takes no -l, so gh refuses it and nothing is opened."""
    head = pulled(repo)
    stand_in.play(checkout(head, branch="local"), view(head))
    store = sf.state_path(isolated)

    options_first = coduck(repo.root, "gh", "pr", "checkout", "-l", "page", str(NUMBER), "-b", "local", env=stand_in.env())
    opened = g.stored(store)
    number_first = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), "-l", "page", env=stand_in.env())

    starts = stand_in.starts()
    assert options_first.status == 0, options_first.err
    assert (starts[0].args, len(starts)) == (["pr", "checkout", str(NUMBER), "-b", "local"], 3)
    record = g.read_review(store, f"{PRODUCT}:local").review
    assert (record["branch"], record.get("labels")) == ("local", ["page"])
    assert starts[2].args == ["pr", "checkout", str(NUMBER), "-l", "page"]
    assert sf.outcome(number_first) == (gh.FLAG_ERROR, "", f"unknown shorthand flag: 'l' in -l\ncoduck: gh pr checkout exited with {gh.FLAG_ERROR}, so no review was opened\n")
    assert g.stored(store) == opened


def test_no_argument_for_gh_at_all_is_allowed(repo, coduck, isolated, stand_in):
    """Rule 525: gh pr checkout alone lets the user choose a pull request, so CoDuck's options may be all there is."""
    head = pulled(repo)
    stand_in.play(checkout(head), view(head))

    made = coduck(repo.root, "gh", "pr", "checkout", "-l", "page", env=stand_in.env())

    assert made.status == 0, made.err
    assert stand_in.starts()[0].args == ["pr", "checkout"]
    assert g.read_review(sf.state_path(isolated), NAME).review.get("labels") == ["page"]


def test_h_right_after_checkout_prints_coducks_help(repo, coduck, isolated, stand_in):
    """Rule 525: -h right after checkout is CoDuck's and runs no gh; after gh's first argument it is gh's, and reaches
    gh as given."""
    head = pulled(repo)
    stand_in.play(checkout(head), view(head))

    helped = coduck(repo.root, "gh", "pr", "checkout", "-h", env=stand_in.env())
    starts = stand_in.starts()
    passed = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), "-h", env=stand_in.env())

    assert (helped.status, helped.err, starts) == (0, "", [])
    assert helped.out.startswith("usage: coduck gh pr checkout ")
    assert stand_in.starts()[0].args == ["pr", "checkout", str(NUMBER), "-h"]
    assert "usage: coduck" not in passed.out + passed.err


def test_the_spelling_of_1_6_0_is_refused_as_no_command(repo, coduck, isolated, stand_in):
    """Rule 526: pr is no command from 1.7.0, refused as any word that is no command is, with no near miss named,
    before gh runs and before anything is read or written."""
    head = pulled(repo)
    stand_in.play(checkout(head), view(head))
    store = sf.state_path(isolated)
    before = (g.refs(store), registry(isolated), g.refs(repo.root, "refs/heads/"), g.worktrees(repo.root))

    made = [coduck(repo.root, *args, env=stand_in.env()) for args in (("pr", "checkout", str(NUMBER)), ("pr", "-l", "page", "checkout", str(NUMBER)))]

    assert [sf.outcome(result) for result in made] == [(2, "", "coduck: pr is no command; coduck -h lists them\n")] * 2
    assert stand_in.starts() == []
    assert (g.refs(store), registry(isolated), g.refs(repo.root, "refs/heads/"), g.worktrees(repo.root)) == before


def test_coduck_runs_gh_pr_checkout_then_gh_pr_view_and_nothing_else(repo, coduck, isolated, stand_in):
    head = pulled(repo)
    stand_in.play(checkout(head), view(head))
    # A folder of the worktree that git does not track, which the checkout leaves as it is.
    inside = repo.root / "drafts"
    inside.mkdir()
    (inside / "kept.txt").write_text("kept\n")

    made = coduck(inside, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    starts = stand_in.starts()
    assert made.status == 0, made.err
    assert [(start.args, start.cwd) for start in starts[:1]] == [(["pr", "checkout", str(NUMBER)], inside.resolve())]
    assert [(sorted(gh.asked_fields(start.args) or []), start.cwd) for start in starts[1:]] == [(sorted(gh.FIELDS), repo.root.resolve())]
    assert (made.out.startswith(opened(NAME, BRANCH)), made.err) == (True, SWITCHED)
    assert g.read_review(sf.state_path(isolated), NAME).review["head"] == head


def test_a_pull_request_checked_out_into_a_worktree_of_its_own_gets_its_review_there(repo, coduck, isolated, stand_in):
    head = pulled(repo)
    stand_in.play(checkout(head), view(head))
    place = (repo.root.parent / BRANCH).resolve()

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), f"{DOUBLE}worktree", f"../{BRANCH}", env=stand_in.env())

    starts = stand_in.starts()
    assert made.status == 0, made.err
    assert made.out.startswith(opened(NAME, BRANCH))
    listed = g.worktrees(repo.root)
    assert (listed[place], listed[repo.root.resolve()]) == (f"refs/heads/{BRANCH}", None)
    assert [start.cwd for start in starts] == [repo.root.resolve(), place]
    record = g.read_review(sf.state_path(isolated), NAME).review
    assert (record["branch"], record["head"]) == (BRANCH, head)
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [str(repo.git_dir.resolve())]}}


@pytest.mark.parametrize("other", ["a commit of another branch", "a commit the clone lacks"])
def test_a_view_that_names_another_head_opens_nothing(repo, coduck, isolated, stand_in, other):
    head = pulled(repo)
    named = g.head(repo.worktree) if other == "a commit of another branch" else "f" * 40
    stand_in.play(checkout(head), view(named))

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert sf.outcome(made) == (1, "", f"{SWITCHED}coduck: gh pr view names pull request {URL}, whose head {named} branch {BRANCH} does not hold, so no review was opened; open it with coduck review new\n")
    assert g.rev_parse(repo.root, f"refs/heads/{BRANCH}") == head
    assert g.stored(sf.state_path(isolated)) == {}


def test_the_review_is_against_the_pull_requests_base_with_its_title_and_text(repo, coduck, isolated, stand_in):
    head = pulled(repo)
    # The pull request's base, which is not the base an open takes by default, as a local branch and as the branch of
    # the pull request's repository, which it is.
    g.create_branch(repo.root, "release", "main")
    g.fetched(repo.root, "origin/release", g.commit_of(repo.root, "main"))
    stand_in.play(checkout(head), view(head, base="release"))

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert made.status == 0, made.err
    found = g.read_review(sf.state_path(isolated), NAME)
    assert (found.review["base"], found.review.get("baseRemote"), found.review["title"], found.description) == ("release", g.ORIGIN, TITLE, TEXT)
    assert (found.review["head"], found.review["mergeBase"]) == (head, g.commit_of(repo.root, "main"))


def test_a_pull_request_of_the_clones_second_remote_takes_that_remotes_base(repo, coduck, isolated, stand_in):
    """Rule 452: the base is the branch of the pull request's own repository, here the clone's remote upstream, whose
    origin is a fork, which has a main of its own."""
    g.git(repo.root, "config", "remote.origin.url", FORK)
    g.git(repo.root, "config", "remote.upstream.url", g.ORIGIN)
    head = pulled(repo, "upstream")
    g.fetched(repo.root, "origin/main", g.head(repo.worktree))
    stand_in.play(checkout(head, remote="upstream"), view(head))

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert made.status == 0, made.err
    record = g.read_review(sf.state_path(isolated), NAME).review
    assert (record["base"], record.get("baseRemote"), record["mergeBase"]) == ("main", g.ORIGIN, g.commit_of(repo.root, "main"))


ELSEWHERE = "https://example.test/elsewhere/coduck"


@pytest.mark.parametrize(
    ("base", "repository", "words"),
    [
        ("release", g.ORIGIN, "the pull request's base release is no branch of origin that this clone knows; fetch it, then run coduck review new -b origin/release"),
        ("main", ELSEWHERE, f"the pull request is of {ELSEWHERE}, and no remote of this clone is that repository; add a remote for it and fetch it, then run coduck review new -b REMOTE/main"),
    ],
    ids=["no branch of the remote", "no remote of its repository"],
)
def test_a_base_that_is_no_branch_of_the_pull_requests_repository_opens_nothing(repo, coduck, isolated, stand_in, base, repository, words):
    """Rule 452: the base is never a local branch of its name, which the clone holds here; where the remote of the
    pull request's repository lacks the branch, or no remote of the clone is that repository, nothing is opened."""
    head = pulled(repo)
    g.create_branch(repo.root, "release", "main")
    stand_in.play(checkout(head), view(head, base=base, repository=repository))

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert sf.outcome(made) == (1, "", f"{SWITCHED}coduck: {words}\n")
    assert g.rev_parse(repo.root, f"refs/heads/{BRANCH}") == head
    assert g.stored(sf.state_path(isolated)) == {}


def test_the_pull_request_is_a_note_of_the_review(repo, coduck, isolated, stand_in):
    head = pulled(repo)
    stand_in.play(checkout(head), view(head))

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert made.status == 0, made.err
    notes = notes_of(g.read_review(sf.state_path(isolated), NAME))
    assert [note["text"] for note in notes.values()] == [URL]
    assert sf.outcome(made) == (0, opened(NAME, BRANCH) + f"added note {next(iter(notes))} to review {NAME}\n", SWITCHED)


@pytest.mark.parametrize(("remote", "url"), [("origin", g.ORIGIN), (FORK, FORK)], ids=["a remote of the clone", "a fork by its URL"])
def test_the_review_names_the_remote_gh_set_for_the_branch(repo, coduck, isolated, stand_in, remote, url):
    head = pulled(repo)
    stand_in.play(checkout(head, remote=remote), view(head))

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert made.status == 0, made.err
    assert g.read_review(sf.state_path(isolated), NAME).review["remote"] == {"url": url, "branch": BRANCH}


@pytest.mark.parametrize(
    ("given", "branch", "merge"),
    [((), BRANCH, f"refs/pull/{NUMBER}/head"), (("-b", "keep-split"), "keep-split", f"refs/heads/{BRANCH}")],
    ids=["a pull ref", "a branch of another name"],
)
def test_a_branch_whose_upstream_is_a_pull_ref_names_no_remote(repo, coduck, isolated, stand_in, given, branch, merge):
    head = pulled(repo)
    stand_in.play(checkout(head, branch=branch, merge=merge), view(head))

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), *given, env=stand_in.env())

    assert made.status == 0, made.err
    record = g.read_review(sf.state_path(isolated), f"{PRODUCT}:{branch}").review
    assert (record["branch"], "remote" in record) == (branch, False)


def test_a_pull_request_whose_branch_has_an_open_review_is_only_checked_out(repo, coduck, isolated, note, stand_in, tmp_path):
    twin = g.make_repo(tmp_path / "twins", "twin")
    there = g.branch_worktree(twin, BRANCH, {"split.txt": "split\n"}, "Keep the split")
    assert coduck.opened(coduck.ok(there, "review", "new", note(g.DESCRIPTION))) == NAME
    store = sf.state_path(isolated)
    tip = g.commit_of(store, g.review_ref(NAME))
    head = pulled(repo)
    stand_in.play(checkout(head), view(head))

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert sf.outcome(made) == (0, f"branch {BRANCH} has an open review already: review {NAME}; the pull request is checked out and nothing was opened\n", SWITCHED)
    assert g.rev_parse(repo.root, f"refs/heads/{BRANCH}") == head
    assert (g.stored(store), notes_of(g.read_review(store, NAME))) == ({NAME: tip}, {})


@pytest.mark.parametrize(("code", "words"), [(1, "GraphQL: Could not resolve to a PullRequest with the number of 12.\n"), (2, ""), (4, "To get started with GitHub CLI, please run:  gh auth login\n")], ids=["failed", "cancelled", "not logged in"])
def test_a_failing_checkout_ends_it_with_ghs_code_and_opens_nothing(repo, coduck, isolated, stand_in, code, words):
    head = pulled(repo)
    stand_in.play(gh.Checkout(BRANCH, head, code=code, words=words), view(head))
    before = (g.refs(sf.state_path(isolated)), g.refs(repo.root, "refs/heads/"), g.worktrees(repo.root))

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert sf.outcome(made) == (code, "", f"{words}coduck: gh pr checkout exited with {code}, so no review was opened\n")
    assert [start.args for start in stand_in.starts()] == [["pr", "checkout", str(NUMBER)]]
    assert (g.refs(sf.state_path(isolated)), g.refs(repo.root, "refs/heads/"), g.worktrees(repo.root)) == before
    assert registry(isolated) is None


def missing_a_field(head: str) -> gh.View:
    pull = gh.pull_request(NUMBER, TITLE, BODY, "main", head, BRANCH)
    return gh.View({key: value for key, value in pull.items() if key != "headRefOid"})


REFUSED = f'no pull requests found for branch "{BRANCH}"\n'
# JSON nested deeper than Python's reader goes, rule 911.
NESTED = "[" * 100_000 + "]" * 100_000


@pytest.mark.parametrize(
    ("failure", "said", "exact"),
    [("gh fails", REFUSED.strip(), True), ("no JSON object", "", False), ("a field missing", "headRefOid", False), ("JSON nested too deep", "", False)],
    ids=["gh fails", "no JSON object", "a field missing", "JSON nested too deep"],
)
def test_a_view_that_fails_after_the_checkout_opens_nothing_and_says_so(repo, coduck, isolated, stand_in, failure, said, exact):
    head = pulled(repo)
    views = {"gh fails": gh.View(None, code=1, words=REFUSED), "no JSON object": gh.View(["not", "an", "object"]), "a field missing": missing_a_field(head), "JSON nested too deep": gh.View(NESTED)}
    stand_in.play(checkout(head), views[failure])

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    opening = f"{SWITCHED}coduck: gh checked out branch {BRANCH}, and gh pr view could not say its pull request: "
    closing = "; open the review with coduck review new\n"
    assert (made.status, made.out) == (1, "")
    assert made.err.startswith(opening) and made.err.endswith(closing), made.err
    words = made.err.removeprefix(opening).removesuffix(closing)
    # WORDS are gh's standard error where gh failed, and else what was missing, which the rule does not word.
    assert words != ""
    assert (words == said) if exact else (said in words)
    assert g.rev_parse(repo.root, f"refs/heads/{BRANCH}") == head
    assert g.stored(sf.state_path(isolated)) == {}


@pytest.mark.parametrize("option", ["-p", "-i", "-c"])
def test_a_wrong_option_of_coduck_ends_it_before_gh_runs(repo, coduck, isolated, note, stand_in, option):
    """Rule 450: the checks of rule 443, of the clone, the product, the projects and the issues, come before gh runs,
    and refuse in the words an open refuses in."""
    head = pulled(repo)
    stand_in.play(checkout(head), view(head))
    refused = coduck(repo.worktree, "review", "new", option, "nothing", note(g.DESCRIPTION))
    assert refused.status == 1, refused.out

    made = coduck(repo.root, "gh", "pr", "checkout", option, "nothing", str(NUMBER), env=stand_in.env())

    assert sf.outcome(made) == (1, "", refused.err)
    assert stand_in.starts() == []
    assert g.rev_parse(repo.root, f"refs/heads/{BRANCH}") is None


@pytest.fixture(scope="module")
def users_gh(tmp_path_factory):
    """The environment of a user logged in to gh, by a token and by a configuration, as the tests may be started in,
    set before the isolation of a test takes the test's own environment from it."""
    folder = tmp_path_factory.mktemp("users-gh")
    (folder / "hosts.yml").write_text("example.test:\n    oauth_token: example-token\n")
    with pytest.MonkeyPatch.context() as patch:
        for name in GH_TOKENS:
            patch.setenv(name, "example-token")
        patch.setenv("GH_CONFIG_DIR", str(folder))
        yield folder


def test_the_isolation_leaves_gh_no_token_and_no_configuration_of_the_user(users_gh, isolated):
    configuration = Path(os.environ.get("GH_CONFIG_DIR", ""))

    assert [name for name in GH_TOKENS if name in os.environ] == []
    assert configuration.is_relative_to(isolated.home)
    assert not configuration.is_relative_to(users_gh)
