"""The wrapper commands where the oracle leaves their code uncovered, rules 443, 447, 448, 451 and 452: no part of a
URL's credentials reaches the state repository or a line the command prints; the new clone is a repository of its own
and never the one around it; a wrong label and a registry this version cannot write end worktree add and gh pr
checkout before git or gh runs; and the description, the detached checkout and the refused note of a pull request. Every URL
on example.test is rewritten by git's configuration to a repository of the test, so nothing reaches the network, and
the gh of every test is the stand-in of tests/ghfixtures.py."""

import json
from pathlib import Path

import pytest

import ghfixtures as gh
import gitfixtures as g
import statefixtures as sf
from conftest import PRODUCT

TOKEN = "example-token"
BRANCH = "split-height"
NUMBER = 12
TITLE = "Keep the split as tall as its column"


def source(parent: Path) -> Path:
    """A repository of the test to clone, with main checked out, and a bare one beside it that holds its main, as a
    host keeps one; answers the bare one."""
    made = g.make_repo(parent, "pond", origin=None)
    g.switch(made.root, "main")
    bare = g.init_bare(parent / "pond.git")
    g.push_branch(made.root, bare, "main")
    g.point_head(bare, "main")
    return bare


def rewritten(tmp_path: Path, url: str, to: Path) -> dict[str, str]:
    """The environment of a command whose git reads the URL as the repository at to, by a configuration of the user
    that rewrites it whole."""
    user = tmp_path / "user.gitconfig"
    user.write_text(f'[url "{to}"]\n\tinsteadOf = {url}\n')
    return {"GIT_CONFIG_GLOBAL": str(user)}


def registry(isolated) -> dict | None:
    path = isolated.state / "coduck" / "clones.json"
    return json.loads(path.read_text()) if path.exists() else None


def holding(isolated, made, secret: str) -> list[str]:
    """Every place of the state repository and of what the command printed that holds the secret: a path or the text
    of a file of main, the subject of a commit on main, and a line of standard output or of standard error."""
    store = sf.state_path(isolated)
    files = sf.files_at(store) if sf.main(store) else {}
    found = [f"file {path}" for path, text in files.items() if secret in path or secret in text]
    found += [f"subject {subject}" for subject in sf.subjects(store) if secret in subject]
    return found + [f"output {line}" for line in (made.out + made.err).splitlines() if secret in line]


URLS = {"in the query": f"https://example.test/ducks/pond.git?token={TOKEN}", "before the host": f"https://{TOKEN}@example.test/ducks/pond.git"}


@pytest.mark.parametrize("where", URLS)
def test_a_token_of_the_url_reaches_no_file_subject_or_line_of_a_clone_that_makes_its_product(coduck, isolated, tmp_path, where):
    """Rules 447 and 448: the product a clone makes takes its title from the URL without its credentials, its query
    and its fragment, and its origin likewise."""
    bare = source(tmp_path / "sources")
    work = tmp_path / "work"
    work.mkdir()

    made = coduck(work, "clone", URLS[where], "copy", env=rewritten(tmp_path, URLS[where], bare))

    assert made.status == 0, made.err
    assert made.out.endswith(f"created product 1-pond with origin https://example.test/ducks/pond.git\nclone {(work / 'copy' / '.git').resolve()} is a clone of product 1-pond on this machine\n")
    assert holding(isolated, made, TOKEN) == []


def test_a_token_before_the_host_is_not_in_the_refusal_of_a_folder_it_cannot_tell(coduck, isolated, tmp_path):
    """Rule 447: git clones into the empty folder that is there already, so that no entry is new, and the refusal
    names the URL without its credentials."""
    url = URLS["before the host"]
    bare = source(tmp_path / "sources")
    work = tmp_path / "work"
    (work / "pond").mkdir(parents=True)

    made = coduck(work, "clone", url, env=rewritten(tmp_path, url, bare))

    assert made.status == 1
    assert made.err.endswith("coduck: git cloned https://example.test/ducks/pond.git, and coduck cannot tell into which folder; run coduck product register in the clone\n")
    assert g.head(work / "pond") == g.commit_of(bare, "main")
    assert holding(isolated, made, TOKEN) == []
    assert registry(isolated) is None


def test_a_folder_inside_another_repository_is_never_taken_for_the_new_clone(repo, coduck, isolated, tmp_path):
    """Rule 447: inside clone A, git clones into the empty folder there, and a hook of the user's template makes
    another folder beside it, the one new entry, which is inside A and no repository of its own: the command refuses,
    keeps the clone and puts neither it nor A in the registry."""
    bare = source(tmp_path / "sources")
    (repo.root / "pond").mkdir()
    template = tmp_path / "template"
    (template / "hooks").mkdir(parents=True)
    (template / "hooks" / "post-checkout").write_text("#!/bin/sh\nmkdir -p ../stray\n")
    (template / "hooks" / "post-checkout").chmod(0o755)

    made = coduck(repo.root, "clone", "-p", PRODUCT, bare, env={"GIT_TEMPLATE_DIR": str(template)})

    assert made.status == 1, made.out
    assert made.err.endswith(f"coduck: git cloned {bare}, and coduck cannot tell into which folder; run coduck product register in the clone\n")
    assert (repo.root / "stray").is_dir()
    assert g.head(repo.root / "pond") == g.commit_of(bare, "main")
    assert registry(isolated) is None


def unreadable_registry(isolated) -> None:
    path = isolated.state / "coduck" / "clones.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{")


@pytest.mark.parametrize("wrong", ["a label of space", "a registry this version cannot read"])
def test_a_wrong_label_or_registry_ends_worktree_add_before_git_makes_a_worktree(repo, coduck, isolated, note, wrong):
    """Rule 443: the labels are checked and the registry must be one this version can write before git runs, so that
    a wrong option makes no worktree; an open refuses the same in the same words."""
    options = ("-l", " ") if wrong == "a label of space" else ()
    if wrong != "a label of space":
        unreadable_registry(isolated)
    refused = coduck(repo.worktree, "review", "new", *options, note(g.DESCRIPTION))
    assert refused.status == 1, refused.out
    before = (g.refs(repo.root, "refs/heads/"), g.worktrees(repo.root))

    made = coduck(repo.root, "worktree", *options, "add", "-b", BRANCH, f"../{BRANCH}")

    assert sf.outcome(made) == (1, "", refused.err)
    assert not (repo.root.parent / BRANCH).exists()
    assert (g.refs(repo.root, "refs/heads/"), g.worktrees(repo.root)) == before


def pulled(repo: g.Repo) -> str:
    """The head of the pull request, a commit after main on origin's branch of its name as gh's fetch left it, with
    origin's main, its base, at main."""
    g.create_branch(repo.root, "incoming", "main")
    head = g.commit_on_main(repo, {"split.txt": "The split keeps its height.\n"}, TITLE, branch="incoming")
    g.fetched(repo.root, f"origin/{BRANCH}", head)
    g.fetched(repo.root, "origin/main", g.commit_of(repo.root, "main"))
    g.delete_branch(repo.root, "incoming")
    return head


def playing(tmp_path: Path, head: str, body: str = "", repository: str = g.ORIGIN) -> gh.Gh:
    return gh.stand_in(tmp_path / "gh", gh.Checkout(BRANCH, head, "origin", f"refs/heads/{BRANCH}"), gh.View(gh.pull_request(NUMBER, TITLE, body, "main", head, BRANCH, repository)))


@pytest.mark.parametrize("wrong", ["a label of space", "a registry this version cannot read"])
def test_a_wrong_label_or_registry_ends_pr_checkout_before_gh_runs(repo, coduck, isolated, note, tmp_path, wrong):
    """Rule 443 by rule 450: the same checks come before gh runs, so that gh is never started."""
    options = ("-l", " ") if wrong == "a label of space" else ()
    if wrong != "a label of space":
        unreadable_registry(isolated)
    refused = coduck(repo.worktree, "review", "new", *options, note(g.DESCRIPTION))
    assert refused.status == 1, refused.out
    stand_in = playing(tmp_path, pulled(repo))

    made = coduck(repo.root, "gh", "pr", "checkout", *options, str(NUMBER), env=stand_in.env())

    assert sf.outcome(made) == (1, "", refused.err)
    assert stand_in.starts() == []
    assert g.rev_parse(repo.root, f"refs/heads/{BRANCH}") is None


@pytest.mark.parametrize(
    ("body", "description"),
    [
        ("", f"# {TITLE}\n"),
        ("One line.\nTwo lines.", f"# {TITLE}\n\nOne line.\nTwo lines."),
        ("One line.\r\nTwo lines.", f"# {TITLE}\n\nOne line.\nTwo lines."),
    ],
    ids=["an empty body", "a body without a final line end", "a body of carriage returns and line ends"],
)
def test_the_description_of_a_pull_request_is_its_title_and_its_body_as_a_file_holds_it(repo, coduck, isolated, tmp_path, body, description):
    """Rule 452: the description is the title as a heading, then an empty line and the body with its line ends
    \\r\\n made \\n, or the heading alone where the body is empty."""
    stand_in = playing(tmp_path, pulled(repo), body)

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert made.status == 0, made.err
    found = g.read_review(sf.state_path(isolated), f"{PRODUCT}:{BRANCH}")
    assert (found.review["title"], found.description) == (TITLE, description)


def test_a_pull_request_checked_out_with_a_detached_head_opens_nothing(repo, coduck, isolated, tmp_path):
    """Rule 451: gh's option detach checks the pull request out with no branch; the command says so, exit 1, and
    asks gh nothing more."""
    head = pulled(repo)
    stand_in = playing(tmp_path, head)

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), gh.DETACH, env=stand_in.env())

    assert sf.outcome(made) == (1, "", "coduck: the pull request is checked out with a detached HEAD, so no review was opened\n")
    assert [start.args for start in stand_in.starts()] == [["pr", "checkout", str(NUMBER), gh.DETACH]]
    assert g.rev_parse(repo.root, "HEAD") == head
    assert g.stored(sf.state_path(isolated)) == {}


def test_a_note_refused_after_the_open_says_the_review_was_opened(repo, coduck, isolated, tmp_path):
    """Rule 452: the pull request's address is longer than a note may be, so the note is refused once the review is
    open: the open's line, then the words that say so, exit 1, and the review stays."""
    long = "https://example.test/" + "a" * 10_000
    g.git(repo.root, "remote", "add", "long", long)
    head = pulled(repo)
    g.fetched(repo.root, "long/main", g.commit_of(repo.root, "main"))
    stand_in = playing(tmp_path, head, repository=long)
    name = f"{PRODUCT}:{BRANCH}"

    made = coduck(repo.root, "gh", "pr", "checkout", str(NUMBER), env=stand_in.env())

    assert made.status == 1
    assert made.out == f"opened review {name} of {BRANCH} for product {PRODUCT}\n"
    assert made.err.endswith(f"coduck: review {name} was opened and its note of the pull request was refused: a note holds at most 10000 characters\n")
    found = g.read_review(sf.state_path(isolated), name)
    assert (found.review["base"], found.review["baseRemote"], [path for path in found.files if path.startswith("notes/")]) == ("main", long, [])


def test_two_clones_of_one_url_with_a_query_make_one_product(coduck, isolated, tmp_path):
    """Rule 448: the second clone of a URL whose product the first made fits that product, whatever the URL's query,
    since two URLs of one repository are compared without it."""
    url = URLS["in the query"]
    bare = source(tmp_path / "sources")
    work = tmp_path / "work"
    work.mkdir()
    env = rewritten(tmp_path, url, bare)
    coduck.ok(work, "clone", url, "copy1", env=env)

    made = coduck(work, "clone", url, "copy2", env=env)

    assert made.status == 0, made.err
    assert "created product" not in made.out
    assert made.out.endswith(f"clone {(work / 'copy2' / '.git').resolve()} is a clone of product 1-pond on this machine\n")
    assert [path for path in sf.files_at(sf.state_path(isolated)) if path.startswith("products/")] == ["products/1-pond.md"]
