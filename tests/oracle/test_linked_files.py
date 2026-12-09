"""Rules 155 to 165, the route under them: GET /api/linked?url=ADDRESS reads the file that an address on github.com
names from a clone that a review names, whose remote names that repository: the longest ref the clone holds, a
tracking branch of that remote before a tag before a local branch, the remote's HEAD and a full commit; a branch under
open review answers the review; the first such clone by path is read. It fetches nothing, writes nothing, reads no
clone no review names, and no answer holds a remote's URL or the address."""

import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import pytest

import gitfixtures as g
import linkcases as lc
import statefixtures as sf
from conftest import PRODUCT

USAGE = "# Usage\n\n## Options\n\nRun it with no options.\n"
BINARY = b"\x00\x01\x02 no text\n"
FILES = {
    "README.md": g.Entry(g.FILE, "# Linked demo\n"),
    "docs/usage.md": g.Entry(g.FILE, USAGE),
    "docs/my notes.md": g.Entry(g.FILE, "# Notes\n"),
    "docs/latest.md": g.Entry(g.LINK, "usage.md"),
    "assets/logo.bin": g.Entry(g.FILE, BINARY),
    "vendor/lib": g.Entry(g.SUBMODULE, "1" * 40),
}
SHAPE = "not the address of a file on github.com: CoDuck reads https://github.com/OWNER/REPO/blob/REF/PATH, with no user, password or port"


@dataclass(frozen=True)
class Linked:
    """A clone whose remote is the repository of linkcases on github.com, with the review of its branch: the commit
    main of the fixture repo started at, the commit of FILES that the remote's main and HEAD point at, and one more
    commit of the branch."""

    repo: g.Repo
    clone: str
    review: str
    start: str
    files: str
    later: str


def linked(tmp_path: Path, coduck, note, name: str = "demo", remote: str = "origin", branch: str = g.BRANCH) -> Linked:
    repo = g.github_clone(tmp_path / "clones", name, lc.OWNER, lc.REPO, remote)
    start = g.commit_of(repo.root, "main")
    files = g.commit_entries(repo.worktree, FILES, "Write the docs")
    later = g.commit_files(repo.worktree, {"docs/later.md": "# Later\n"}, "Write one more page")
    g.fetched(repo.root, f"{remote}/main", files)
    g.set_remote_head(repo.root, remote, "main")
    if branch != g.BRANCH:
        g.git(repo.worktree, "branch", "-m", branch)
    review = coduck.opened(coduck(repo.worktree, "review", "new", "-p", PRODUCT, note(f"# Write the docs of {name}\n")))
    return Linked(repo, str(repo.git_dir.resolve()), review, start, files, later)


def read(server, address: str):
    return server.get(f"/api/linked?url={quote(address, safe='')}")


def answer(server, address: str) -> dict:
    found = read(server, address)
    assert found.status == 200, found.body
    return found.json


def at(path: str, ref: str = "main") -> str:
    return f"{lc.BASE}/blob/{ref}/{quote(path)}"


def file_answer(link: Linked, path: str, commit: str, *, ref: str = "main", read_ref: str | None = "refs/remotes/origin/main", remote: str = "origin", kind: str = "file", language: str = "markdown", text: str | None = USAGE) -> dict:
    return {"ref": ref, "read": read_ref, "commit": commit, "clone": link.clone, "remote": remote, "path": path, "kind": kind, "language": language, "text": text}


def no_file(path: str, ref: str, commit: str, clone: str, why: str) -> dict:
    return {"error": f"{path} is no file at {ref} ({commit[:7]}) in the clone {clone}: {why}"}


def test_a_file_is_read_from_a_clone_a_review_names(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)

    plain = read(server, at("docs/usage.md"))
    headed = answer(server, at("docs/usage.md") + "#options")
    in_capitals = answer(server, f"https://github.com/{lc.OWNER.upper()}/{lc.REPO.title()}/blob/main/docs/usage.md")
    spaced = answer(server, at("docs/my notes.md"))

    assert (plain.status, plain.json) == (200, file_answer(link, "docs/usage.md", link.files))
    assert headed == in_capitals == plain.json
    assert answer(server, f" {at('docs/usage.md')}") == plain.json
    assert spaced == file_answer(link, "docs/my notes.md", link.files, text="# Notes\n")


def test_a_remote_added_after_the_review_opened_counts(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    clone = str(repo.git_dir.resolve())
    unknown = answer(server, at("doc.md"))
    g.git(repo.root, "config", "remote.fork.url", f"{g.GITHUB}{lc.OWNER}/{lc.REPO}.git")
    g.unreachable(repo.root)
    head = g.head(repo.worktree)
    g.fetched(repo.root, "fork/main", head)

    found = answer(server, at("doc.md"))

    assert unknown == {"known": False}
    assert found == {"ref": "main", "read": "refs/remotes/fork/main", "commit": head, "clone": clone, "remote": "fork", "path": "doc.md", "kind": "file", "language": "markdown", "text": g.DOC_ON_BRANCH}
    # The record keeps the URL its product was found by, origin's; the clone's remotes are read as they are now.
    assert g.read_review(sf.state_path(isolated), name).review["found"] == {"url": g.ORIGIN}


def test_an_unknown_repository_and_a_missing_clone_answer_known_false(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)
    other = answer(server, f"https://github.com/{lc.OWNER}/another-demo/blob/main/README.md")
    shutil.move(link.repo.root, tmp_path / "moved")

    gone = answer(server, at("README.md"))

    assert (other, gone) == ({"known": False}, {"known": False})


def test_the_longest_ref_wins_and_the_rest_is_the_path(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)
    g.fetched(link.repo.root, "origin/release/1.1", link.files)
    g.tag(link.repo.root, "release", link.start)

    longest = answer(server, f"{lc.BASE}/blob/release/1.1/docs/usage.md")
    encoded = answer(server, f"{lc.BASE}/blob/release%2F1.1/docs/usage.md")
    shorter = read(server, f"{lc.BASE}/blob/release/docs/usage.md")
    tagged = answer(server, f"{lc.BASE}/blob/release/doc.md")

    assert longest == file_answer(link, "docs/usage.md", link.files, ref="release/1.1", read_ref="refs/remotes/origin/release/1.1")
    assert encoded == longest
    # The tag release is the longest ref of release/docs/usage.md, and its commit holds no docs.
    assert (shorter.status, shorter.json) == (404, no_file("docs/usage.md", "release", link.start, link.clone, "nothing is there"))
    assert tagged == file_answer(link, "doc.md", link.start, ref="release", read_ref="refs/tags/release", text=g.DOC)


def test_tracking_branch_before_tag_before_local_branch(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)
    g.fetched(link.repo.root, "origin/shared", link.files)
    g.tag(link.repo.root, "shared", link.start)
    g.create_branch(link.repo.root, "shared", link.later)
    address = f"{lc.BASE}/blob/shared/doc.md"

    tracked = answer(server, address)
    g.git(link.repo.root, "update-ref", "-d", "refs/remotes/origin/shared")
    tagged = answer(server, address)
    g.git(link.repo.root, "update-ref", "-d", "refs/tags/shared")
    local = answer(server, address)

    assert [(a["read"], a["commit"]) for a in (tracked, tagged, local)] == [("refs/remotes/origin/shared", link.files), ("refs/tags/shared", link.start), ("refs/heads/shared", link.later)]
    assert {a["ref"] for a in (tracked, tagged, local)} == {"shared"}


def test_head_is_the_remotes_head_and_refused_when_unknown(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)

    head = answer(server, at("docs/usage.md", "HEAD"))
    g.set_remote_head(link.repo.root, "origin", None)
    unknown = read(server, at("docs/usage.md", "HEAD"))

    # The remote's HEAD, never the clone's own, which the review's branch holds at another commit.
    assert head == file_answer(link, "docs/usage.md", link.files, ref="HEAD", read_ref="refs/remotes/origin/HEAD")
    assert g.head(link.repo.worktree) == link.later
    assert (unknown.status, unknown.json) == (404, {"error": f"the clone {link.clone} does not know which branch is HEAD of remote origin; git remote set-head origin BRANCH says it"})


def test_a_full_commit_is_exact_and_a_tag_is_peeled(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)
    g.tag(link.repo.root, "v1.2.0", link.files, "The first release with docs")
    missing = "0" * 40

    exact = answer(server, at("docs/later.md", link.later))
    peeled = answer(server, at("docs/usage.md", "v1.2.0"))
    lacked = read(server, at("doc.md", missing))

    assert exact == file_answer(link, "docs/later.md", link.later, ref=link.later, read_ref=None, text="# Later\n")
    assert peeled == file_answer(link, "docs/usage.md", link.files, ref="v1.2.0", read_ref="refs/tags/v1.2.0")
    assert (lacked.status, lacked.json) == (404, {"error": f"the clone {link.clone} holds no branch, tag or commit of remote origin that {missing}/doc.md starts with; it may not have fetched it"})


def test_a_branch_under_open_review_answers_the_review_and_a_done_one_does_not(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)
    g.fetched(link.repo.root, f"origin/{g.BRANCH}", link.later)
    address = at("docs/usage.md", g.BRANCH) + "#options"

    open_review = answer(server, address)
    server.done(link.review).expect_ok()
    done = answer(server, address)

    assert open_review == {"review": link.review, "path": "docs/usage.md"}
    assert done == file_answer(link, "docs/usage.md", link.later, ref=g.BRANCH, read_ref=f"refs/remotes/origin/{g.BRANCH}")


def test_two_clones_review_first_then_the_first_by_path(repo, coduck, server, note, tmp_path):
    first, second = linked(tmp_path, coduck, note, "one"), linked(tmp_path, coduck, note, "two", branch="docs")
    g.fetched(second.repo.root, "origin/main", second.later)
    topic = g.branch_worktree(second.repo, "topic", {"topic.txt": "a topic\n"}, "Start a topic")
    g.fetched(second.repo.root, "origin/topic", g.head(topic))
    under_review = coduck.opened(coduck(topic, "review", "new", "-p", PRODUCT, note("# Write the topic\n")))
    g.fetched(first.repo.root, "origin/topic", first.files)

    by_path = answer(server, at("README.md"))
    only_the_second = answer(server, at("docs/later.md"))
    reviewed = answer(server, at("topic.txt", "topic"))

    assert first.clone < second.clone
    assert (by_path["clone"], by_path["commit"]) == (first.clone, first.files)
    assert (only_the_second["clone"], only_the_second["commit"]) == (second.clone, second.later)
    # The first clone by path holds the branch too, and a review of it in the second wins.
    assert reviewed == {"review": under_review, "path": "topic.txt"}


def test_a_binary_file_and_a_link(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)

    binary = answer(server, at("assets/logo.bin"))
    linked_file = answer(server, at("docs/latest.md"))

    assert binary == file_answer(link, "assets/logo.bin", link.files, language="plaintext", text=None)
    # A link is shown with its target and never followed.
    assert linked_file == file_answer(link, "docs/latest.md", link.files, kind="link", text="usage.md")


def test_nothing_a_folder_and_a_submodule_are_refused_with_words(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)
    asked = {"docs/gone.md": "nothing is there", "docs": "it is a folder", "vendor/lib": "it is a submodule"}

    answers = {path: read(server, at(path)) for path in asked}

    assert {path: (a.status, a.json) for path, a in answers.items()} == {path: (404, no_file(path, "main", link.files, link.clone, why)) for path, why in asked.items()}


@pytest.mark.parametrize("address", [pytest.param(address, id=case) for case, address, named in lc.ADDRESSES if named is None] + [pytest.param(address, id=case) for case, address in lc.DOTTED])
def test_other_shapes_are_refused_without_repeating_the_address(repo, coduck, server, note, tmp_path, address):
    linked(tmp_path, coduck, note)

    found = read(server, address)

    assert (found.status, found.json) == (400, {"error": SHAPE})
    assert address not in found.body.decode()


def test_the_query_of_the_route_is_one_address(repo, coduck, server, note, tmp_path):
    linked(tmp_path, coduck, note)
    address = quote(at("README.md"), safe="")

    answers = [server.get("/api/linked"), server.get(f"/api/linked?url={address}&url={address}"), server.get("/api/linked?url="), server.get(f"/api/linked?url={address}&path=README.md")]

    assert [(a.status, a.json) for a in answers] == [
        (400, {"error": "name one address with ?url="}),
        (400, {"error": "name one address with ?url="}),
        (400, {"error": "a query value is empty or holds a NUL"}),
        (400, {"error": "name one address with ?url="}),
    ]


def test_the_query_plays_no_part(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)

    plain = answer(server, at("docs/usage.md"))
    queried = answer(server, at("docs/usage.md") + "?plain=1")
    lines = answer(server, at("docs/usage.md") + "?plain=1#L10-L20")

    assert plain == queried == lines == file_answer(link, "docs/usage.md", link.files)


# A git on the path that logs each command the server runs, so that a fetch, a pull, a clone or an ls-remote shows.
LOGGING_GIT = """#!{python}
import os
import sys

with open({log!r}, "a") as out:
    out.write(" ".join(sys.argv[1:]) + "\\n")
os.execv({git!r}, [{git!r}, *sys.argv[1:]])
"""


def logging_git(tmp_path: Path) -> tuple[dict[str, str], Path]:
    real = next(Path(folder) / "git" for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file())
    folder, log = tmp_path / "logging-bin", tmp_path / "git.log"
    folder.mkdir()
    wrapper = folder / "git"
    wrapper.write_text(LOGGING_GIT.format(python=sys.executable, log=str(log), git=str(real)))
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, log


def held(git_dir: Path) -> tuple:
    return g.refs(git_dir), g.objects(git_dir), (git_dir / "config").read_bytes()


def test_reading_fetches_and_writes_nothing(repo, coduck, start_server, isolated, note, tmp_path):
    # With no remote of the state repository, no fetch or push of the server's sync runs beside the reads, rule 386.
    sf.seed(isolated, sf.REVIEWED, remote=False)
    first, second = linked(tmp_path, coduck, note, "one"), linked(tmp_path, coduck, note, "two", branch="docs")
    env, log = logging_git(tmp_path)
    server = start_server(env)
    store = sf.state_path(isolated)
    before = {where: held(where) for where in (store, first.repo.git_dir, second.repo.git_dir)}
    statuses = [g.status(first.repo.worktree), g.status(second.repo.worktree)]
    log.write_text("")

    answers = [read(server, address) for address in (at("docs/usage.md"), at("docs/usage.md", "HEAD"), at("docs/gone.md"), at("README.md", "v9"), f"https://github.com/{lc.OWNER}/another-demo/blob/main/README.md", "docs/usage.md")]

    assert [a.status for a in answers] == [200, 200, 404, 404, 200, 400]
    assert {where: held(where) for where in before} == before
    assert [g.status(first.repo.worktree), g.status(second.repo.worktree)] == statuses
    reached = [line for line in log.read_text().splitlines() if any(word in line.split() for word in ("fetch", "pull", "clone", "ls-remote", "remote-https"))]
    assert reached == []
    assert not any("push" in line.split() and str(first.repo.git_dir) in line for line in log.read_text().splitlines())


def test_a_clone_no_review_names_is_never_read(repo, coduck, server, note, tmp_path):
    unreviewed = g.github_clone(tmp_path / "clones", "unreviewed", lc.OWNER, lc.REPO)
    g.fetched(unreviewed.root, "origin/main", g.head(unreviewed.worktree))
    g.set_remote_head(unreviewed.root, "origin", "main")
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))

    found = [answer(server, at("doc.md")), answer(server, at("doc.md", "HEAD"))]

    assert found == [{"known": False}, {"known": False}]


def test_no_answer_holds_a_remote_url(repo, coduck, server, note, tmp_path):
    link = linked(tmp_path, coduck, note)
    secret = "not-a-real-token"
    g.git(link.repo.root, "config", "remote.origin.url", f"https://{secret}@github.com/{lc.OWNER}/{lc.REPO}.git")
    g.add_setting(link.repo.root, f"url.{g.NOWHERE}.insteadOf", f"https://{secret}@github.com/")

    answers = [read(server, address) for address in (at("docs/usage.md"), at("docs/gone.md"), at("README.md", "v9"), at("README.md", "HEAD"))]
    g.set_remote_head(link.repo.root, "origin", None)
    answers.append(read(server, at("README.md", "HEAD")))

    assert [a.status for a in answers] == [200, 404, 404, 200, 404]
    for found in answers:
        text = found.body.decode()
        assert secret not in text and "github.com" not in text, text
    assert json.loads(answers[0].body)["remote"] == "origin"
