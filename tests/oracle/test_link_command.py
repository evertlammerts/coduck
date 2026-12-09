"""Rules 166 to 168: coduck link PATH[#HEADING], run in a worktree of a clone, prints the address on github.com of the
file at PATH, read from the folder it runs in, on the current branch, or with -a on a branch, a tag, HEAD or a full
commit, of the remote -o names, by default the upstream remote of the branch, else origin. It takes the owner and
repository from the remote's URL as written, without its credentials, prints the heading as given, and refuses with
exit 1 what it cannot make an address of. Whether a commit is pushed is the user's to know, and is not checked."""

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import pytest

import gitfixtures as g
import linkcases as lc
from conftest import PRODUCT

DOCS = {"docs/usage.md": "# Usage\n\n## Options\n", "docs/my notes.md": "# Notes\n"}


@dataclass(frozen=True)
class Clone:
    """A clone whose remote origin is the repository of linkcases on github.com, its branch with DOCS committed and
    on the remote as the clone knows it, the remote's main and HEAD at that commit, and the tag v1.2.0 at the commit
    main started at, which holds no docs."""

    repo: g.Repo
    docs: str
    start: str


def clone(tmp_path: Path, name: str = "demo") -> Clone:
    repo = g.github_clone(tmp_path / "clones", name, lc.OWNER, lc.REPO)
    start = g.commit_of(repo.root, "main")
    docs = g.commit_files(repo.worktree, DOCS, "Write the docs")
    g.fetched(repo.root, f"origin/{g.BRANCH}", docs)
    g.fetched(repo.root, "origin/main", docs)
    g.set_remote_head(repo.root, "origin", "main")
    g.tag(repo.root, "v1.2.0", start, "The release before the docs")
    return Clone(repo, docs, start)


def blob(ref: str, path: str, owner: str = lc.OWNER, repo: str = lc.REPO) -> str:
    return f"https://github.com/{owner}/{repo}/blob/{ref}/{path}"


def test_link_prints_the_current_branch_from_the_folder_it_runs_in(coduck, tmp_path):
    made = clone(tmp_path)
    docs = made.repo.worktree / "docs"

    printed = [
        coduck(docs, "link", "usage.md#options"),
        coduck(made.repo.worktree, "link", "docs/usage.md"),
        coduck(tmp_path, "-C", docs, "link", "usage.md"),
        coduck(docs, "link", "my notes.md"),
        coduck(docs, "link", "../doc.md"),
    ]

    assert [(r.status, r.out, r.err) for r in printed] == [
        (0, f"{blob(g.BRANCH, 'docs/usage.md')}#options\n", ""),
        (0, f"{blob(g.BRANCH, 'docs/usage.md')}\n", ""),
        (0, f"{blob(g.BRANCH, 'docs/usage.md')}\n", ""),
        (0, f"{blob(g.BRANCH, quote('docs/my notes.md'))}\n", ""),
        (0, f"{blob(g.BRANCH, 'doc.md')}\n", ""),
    ]


def test_link_a_names_a_tag_head_and_a_commit(coduck, tmp_path):
    made = clone(tmp_path)
    g.fetched(made.repo.root, "origin/release/1.1", made.docs)
    worktree = made.repo.worktree

    printed = [
        coduck(worktree, "link", "-a", "v1.2.0", "doc.md"),
        coduck(worktree, "link", "-a", "HEAD", "docs/usage.md"),
        coduck(worktree, "link", "-a", made.docs, "docs/usage.md"),
        coduck(worktree, "link", "-a", "release/1.1", "docs/usage.md"),
        coduck(worktree, "link", "-a", "main", "docs/usage.md#options"),
    ]

    assert [(r.status, r.out, r.err) for r in printed] == [
        (0, f"{blob('v1.2.0', 'doc.md')}\n", ""),
        (0, f"{blob('HEAD', 'docs/usage.md')}\n", ""),
        (0, f"{blob(made.docs, 'docs/usage.md')}\n", ""),
        (0, f"{blob('release/1.1', 'docs/usage.md')}\n", ""),
        (0, f"{blob('main', 'docs/usage.md')}#options\n", ""),
    ]


def test_link_names_a_commit_without_asking_whether_it_is_pushed(coduck, tmp_path):
    made = clone(tmp_path)
    local = g.commit_files(made.repo.worktree, {"docs/local.md": "# Only here\n"}, "Write a page not pushed yet")

    printed = coduck(made.repo.worktree, "link", "-a", local, "docs/local.md")

    assert (printed.status, printed.out, printed.err) == (0, f"{blob(local, 'docs/local.md')}\n", "")


def test_link_o_and_the_upstream_remote_by_default(coduck, tmp_path):
    made = clone(tmp_path)
    root = made.repo.root
    g.git(root, "config", "remote.fork.url", f"{g.GITHUB}coduck-forks/{lc.REPO}.git")
    g.fetched(root, f"fork/{g.BRANCH}", made.docs)
    g.fetched(root, "fork/main", made.docs)
    worktree = made.repo.worktree

    by_origin = coduck(worktree, "link", "docs/usage.md")
    g.git(root, "config", f"branch.{g.BRANCH}.remote", "fork")
    by_upstream = coduck(worktree, "link", "docs/usage.md")
    named = coduck(worktree, "link", "-o", "origin", "docs/usage.md")
    # The upstream of the branch the address names, not of the current one.
    of_main = coduck(worktree, "link", "-a", "main", "docs/usage.md")

    assert [(r.status, r.out) for r in (by_origin, by_upstream, named, of_main)] == [
        (0, f"{blob(g.BRANCH, 'docs/usage.md')}\n"),
        (0, f"{blob(g.BRANCH, 'docs/usage.md', owner='coduck-forks')}\n"),
        (0, f"{blob(g.BRANCH, 'docs/usage.md')}\n"),
        (0, f"{blob('main', 'docs/usage.md')}\n"),
    ]


URLS = [
    ("https with a user and a token", "https://not-a-real-token@github.com/CoDuck-Examples/Linked-Demo.git"),
    ("https with a user and a password", "https://reader:not-a-real-token@github.com/CoDuck-Examples/Linked-Demo"),
    ("ssh in the short form", "git@github.com:CoDuck-Examples/Linked-Demo.git"),
    ("ssh as a URL", "ssh://git@github.com/CoDuck-Examples/Linked-Demo.git"),
]


@pytest.mark.parametrize("url", [pytest.param(url, id=case) for case, url in URLS])
def test_link_keeps_owner_case_and_drops_credentials(coduck, tmp_path, url):
    made = clone(tmp_path)
    g.git(made.repo.root, "config", "remote.origin.url", url)
    g.add_setting(made.repo.root, f"url.{g.NOWHERE}.insteadOf", url[: url.index("github.com") + len("github.com") + 1])

    printed = coduck(made.repo.worktree, "link", "docs/usage.md")

    assert (printed.status, printed.out, printed.err) == (0, f"{blob(g.BRANCH, 'docs/usage.md', owner='CoDuck-Examples', repo='Linked-Demo')}\n", "")
    assert "not-a-real-token" not in printed.out


def remote_elsewhere(made: Clone) -> tuple[Path, tuple]:
    g.git(made.repo.root, "config", "remote.origin.url", "https://not-a-real-token@git.example.test/coduck-examples/linked-demo.git")
    return made.repo.worktree, ("docs/usage.md",)


def an_ssh_alias(made: Clone) -> tuple[Path, tuple]:
    g.git(made.repo.root, "config", "remote.origin.url", "github.com-work:coduck-examples/linked-demo.git")
    return made.repo.worktree, ("docs/usage.md",)


def detached(made: Clone) -> tuple[Path, tuple]:
    g.detach(made.repo.worktree)
    return made.repo.worktree, ("docs/usage.md",)


def not_pushed(made: Clone) -> tuple[Path, tuple]:
    g.git(made.repo.root, "update-ref", "-d", f"refs/remotes/origin/{g.BRANCH}")
    return made.repo.worktree, ("docs/usage.md",)


def at_the_branch(made: Clone, path: str, why: str) -> str:
    return f"{path} is no file at the branch {g.BRANCH} ({made.docs[:7]}): {why}"


def with_a_submodule(made: Clone) -> tuple[Path, tuple]:
    commit = g.commit_entries(made.repo.worktree, {"vendor/lib": g.Entry(g.SUBMODULE, "1" * 40)}, "Add a submodule")
    g.fetched(made.repo.root, f"origin/{g.BRANCH}", commit)
    return made.repo.worktree, ("vendor/lib",)


# name, what makes the case, the words of the refusal after "coduck: "
REFUSED = [
    ("a remote not on github.com", remote_elsewhere, lambda made: "remote origin is not on github.com, the one host whose addresses CoDuck makes: https://git.example.test/coduck-examples/linked-demo.git"),
    ("a remote through a name of the ssh configuration", an_ssh_alias, lambda made: "remote origin is not on github.com, the one host whose addresses CoDuck makes: github.com-work:coduck-examples/linked-demo.git"),
    ("no such remote", lambda made: (made.repo.worktree, ("-o", "fork", "docs/usage.md")), lambda made: "there is no remote fork in this clone"),
    ("a detached HEAD without -a", detached, lambda made: "HEAD is detached; name a ref with -a"),
    ("a branch the remote lacks", not_pushed, lambda made: f"branch {g.BRANCH} is not on remote origin as this clone knows it; push it, or name another ref with -a"),
    ("a ref the clone lacks", lambda made: (made.repo.worktree, ("-a", "v9", "docs/usage.md")), lambda made: "there is no branch, tag or commit v9 of remote origin in this clone"),
    ("a path outside the worktree", lambda made: (made.repo.worktree / "docs", ("../../elsewhere.md",)), lambda made: "../../elsewhere.md is outside this worktree"),
    ("a path that is no file at the tag", lambda made: (made.repo.worktree / "docs", ("-a", "v1.2.0", "usage.md")), lambda made: f"docs/usage.md is no file at the tag v1.2.0 ({made.start[:7]}): nothing is there"),
    ("a path that is no file at the branch", lambda made: (made.repo.worktree, ("docs/gone.md",)), lambda made: at_the_branch(made, "docs/gone.md", "nothing is there")),
    ("a folder", lambda made: (made.repo.worktree, ("docs",)), lambda made: at_the_branch(made, "docs", "it is a folder")),
    ("a submodule", with_a_submodule, lambda made: f"vendor/lib is no file at the branch {g.BRANCH} ({g.commit_of(made.repo.root, f'refs/remotes/origin/{g.BRANCH}')[:7]}): it is a submodule"),
    ("no worktree of a clone", lambda made: (made.repo.root.parent.parent, ("docs/usage.md",)), lambda made: "coduck link runs in a worktree of a clone"),
]


@pytest.mark.parametrize(("make", "words"), [pytest.param(make, words, id=case) for case, make, words in REFUSED])
def test_link_refuses_each_case_with_exit_1(coduck, tmp_path, make, words):
    made = clone(tmp_path)
    cwd, args = make(made)

    refused = coduck(cwd, "link", *args)

    assert (refused.status, refused.out, refused.err) == (1, "", f"coduck: {words(made)}\n")
    assert "not-a-real-token" not in refused.err


def test_link_prints_the_heading_as_given(coduck, tmp_path):
    made = clone(tmp_path)

    printed = [coduck(made.repo.worktree, "link", f"docs/usage.md#{heading}") for heading in ("Options", "no-such-heading", "L10-L20")]

    # The heading is no part of what is read, and no slug is made or checked.
    assert [(r.status, r.out) for r in printed] == [(0, f"{blob(g.BRANCH, 'docs/usage.md')}#{heading}\n") for heading in ("Options", "no-such-heading", "L10-L20")]


def test_the_address_link_prints_reads_back_through_the_route(coduck, server, note, tmp_path, repo):
    made = clone(tmp_path)
    coduck.ok(made.repo.worktree, "review", "new", "-p", PRODUCT, note("# Write the docs\n"))
    address = coduck.ok(made.repo.worktree, "link", "-a", "HEAD", "docs/usage.md#options").out.strip()

    found = server.get(f"/api/linked?url={quote(address, safe='')}")

    assert (found.status, found.json) == (
        200,
        {"ref": "HEAD", "read": "refs/remotes/origin/HEAD", "commit": made.docs, "clone": str(made.repo.git_dir.resolve()), "remote": "origin", "path": "docs/usage.md", "kind": "file", "language": "markdown", "text": DOCS["docs/usage.md"]},
    )
