"""The table of forges, whose one entry is github.com: the command's table in links.py and the page's in core.js are
one; every forge of it keeps the rules by which a template is read as a pattern too, and one that breaks a rule is
refused with why; the refusals that name the table say what they said before it; and with an invented second forge
added to both tables, the command and the page read its addresses alike, coduck link and the view of a linked file
make and read them, and a repository named without a host goes to whichever forge is first."""

import json
from dataclasses import asdict
from pathlib import Path
from urllib.parse import quote, urlsplit

import pytest
from playwright.sync_api import Page, expect

import gitfixtures as g
import linkcases as lc
import reviewpage as rp
import statefixtures as sf
from coduck import common, links
from conftest import PRODUCT
from pagefixtures import cd

expect.set_options(timeout=10_000)

GITHUB = links.FORGES[0]
# A forge no one has, with another shape than github.com's and a git host apart from its web host.
EXAMPLE = links.Forge(
    host="code.example.test",
    file="https://code.example.test/projects/{group}/{name}/files/{rest}",
    issue="https://code.example.test/projects/{group}/{name}/issues/{number}",
    pull="https://code.example.test/projects/{group}/{name}/merge/{number}",
    remote="git.example.test/{group}/{name}",
)
WEB = "https://code.example.test/projects/grp/proj"
SSH = "ssh://git@git.example.test:2222/grp/proj.git"
DOCS = {"docs/usage.md": "# Usage\n\nRun it once.\n"}
# The line that opens the page's table of forges, before which a test puts a forge of its own.
TABLE = "const FORGES = ["
SHAPE = "not the address of a file on github.com: CoDuck reads https://github.com/OWNER/REPO/blob/REF/PATH, with no user, password or port"
PAGE_SHAPE = "This is not the address of a file on github.com, which CoDuck reads as https://github.com/OWNER/REPO/blob/REF/PATH, with no user, password or port."

# The addresses of the second forge, with what each names as owner, repository, segments and host, or None.
EXAMPLE_ADDRESSES = [
    (f"{WEB}/files/main/docs/usage.md", ["grp", "proj", "main", "docs", "usage.md", "code.example.test"]),
    (f"{WEB}/files/release/1.1/docs/usage.md?plain=1#top", ["grp", "proj", "release", "1.1", "docs", "usage.md", "code.example.test"]),
    (f"{WEB}/files/release%2F1.1/docs/my%20notes.md", ["grp", "proj", "release/1.1", "docs", "my notes.md", "code.example.test"]),
    ("https://Code.Example.Test/projects/Grp/Proj/files/HEAD/README.md", ["Grp", "Proj", "HEAD", "README.md", "code.example.test"]),
    (f"{WEB}/files/main", None),
    (f"{WEB}/blob/main/docs/usage.md", None),
    ("https://code.example.test/projects/grp/proj/FILES/main/docs/usage.md", None),
    ("https://code.example.test/grp/proj/files/main/docs/usage.md", None),
    ("https://code.example.test:443/projects/grp/proj/files/main/docs/usage.md", None),
    ("https://reader@code.example.test/projects/grp/proj/files/main/docs/usage.md", None),
    ("http://code.example.test/projects/grp/proj/files/main/docs/usage.md", None),
    ("https://git.example.test/projects/grp/proj/files/main/docs/usage.md", None),
    (f"{WEB}/files/main//usage.md", None),
    (f"{WEB}/files/main/docs/%2e%2e/usage.md", None),
    (f"{WEB}/files/main/docs/usage%00.md", None),
    ("https://code.example.test/coduck-examples/linked-demo/blob/main/README.md", None),
]


def with_example_first(tab: Page) -> None:
    """Serves the page's core.js with EXAMPLE before github.com in its table of forges."""

    def serve(route) -> None:
        response = route.fetch()
        body = response.text()
        assert body.count(TABLE) == 1
        route.fulfill(response=response, body=body.replace(TABLE, f"{TABLE}\n  {json.dumps(asdict(EXAMPLE))},"))

    tab.route("**/static/core.js", serve)


def example_clone(tmp_path: Path, url: str = SSH) -> tuple[g.Repo, str]:
    """A clone whose remote origin is the repository grp/proj of EXAMPLE, by the URL given, with the docs committed on
    its branch, which origin's branch, its main and its HEAD name."""
    made = g.make_repo(tmp_path / "clones", "proj", origin=None)
    g.git(made.root, "config", "remote.origin.url", url)
    docs = g.commit_files(made.worktree, DOCS, "Write the docs")
    for branch in (g.BRANCH, "main"):
        g.fetched(made.root, f"origin/{branch}", docs)
    g.set_remote_head(made.root, "origin", "main")
    return made, docs


def test_the_tables_of_the_command_and_of_the_page_are_one_and_their_first_forge_is_the_default(server, tab):
    tab.goto(server.url("/"))

    page = tab.evaluate("() => [window.CoDuck.FORGES, window.CoDuck.defaultForge() === window.CoDuck.FORGES[0]]")

    assert page == [[asdict(forge) for forge in links.FORGES], True]
    assert [forge.host for forge in links.FORGES] == ["github.com"]
    assert links.default_forge() is links.FORGES[0]


def test_every_forge_keeps_the_rules_of_a_template():
    assert [links.broken(forge) for forge in (*links.FORGES, EXAMPLE)] == [None, None]


BROKEN = [
    ("a host in capitals", {"host": "Code.Example.Test"}, "Code.Example.Test is no host in lowercase"),
    ("another scheme", {"file": "http://code.example.test/projects/{group}/{name}/files/{rest}"}, "the file template http://code.example.test/projects/{group}/{name}/files/{rest} is no address on https://code.example.test"),
    ("an issue on another host", {"issue": "https://issues.example.test/{group}/{name}/{number}"}, "the issue template https://issues.example.test/{group}/{name}/{number} is no address on https://code.example.test"),
    ("a port on the git host", {"remote": "git.example.test:2222/{group}/{name}"}, "the remote template git.example.test:2222/{group}/{name} is no host in lowercase and a path"),
    ("two variables in one segment", {"file": "https://code.example.test/projects/{group}-{name}/files/{rest}"}, "the file template https://code.example.test/projects/{group}-{name}/files/{rest} holds '{group}-{name}', which is neither one whole variable nor a literal segment"),
    ("the ref in the query", {"file": "https://code.example.test/{group}/{name}/browse/{rest}?at={ref}"}, "the file template https://code.example.test/{group}/{name}/browse/{rest}?at={ref} holds '{rest}?at={ref}', which is neither one whole variable nor a literal segment"),
    ("two dots", {"file": "https://code.example.test/projects/../{group}/{name}/files/{rest}"}, "the file template https://code.example.test/projects/../{group}/{name}/files/{rest} holds '..', which is neither one whole variable nor a literal segment"),
    ("one name", {"file": "https://code.example.test/{name}/files/{rest}", "remote": "git.example.test/{name}"}, "the file template https://code.example.test/{name}/files/{rest} names other than two variables of the repository"),
    ("three names", {"file": "https://code.example.test/{site}/{group}/{name}/files/{rest}"}, "the file template https://code.example.test/{site}/{group}/{name}/files/{rest} names other than two variables of the repository"),
    ("rest before the end", {"file": "https://code.example.test/{rest}/{group}/{name}"}, "the file template https://code.example.test/{rest}/{group}/{name} does not end in {rest}"),
    ("rest in another template", {"issue": "https://code.example.test/projects/{group}/{name}/issues/{rest}"}, "the issue template https://code.example.test/projects/{group}/{name}/issues/{rest} names group, name, rest, not group, name, number"),
    ("a pull request without its number", {"pull": "https://code.example.test/projects/{group}/{name}/merge"}, "the pull template https://code.example.test/projects/{group}/{name}/merge names group, name, not group, name, number"),
    ("one name twice", {"remote": "git.example.test/{group}/{group}"}, "the remote template git.example.test/{group}/{group} names group, group, not group, name"),
]


@pytest.mark.parametrize(("change", "why"), [(change, why) for _, change, why in BROKEN], ids=[case for case, _, _ in BROKEN])
def test_a_forge_that_breaks_a_rule_of_a_template_is_refused_with_why(change, why):
    assert links.broken(links.Forge(**asdict(EXAMPLE) | change)) == why


def test_the_refusals_that_name_the_table_say_what_they_said(coduck, server, tab, tmp_path):
    elsewhere = g.make_repo(tmp_path / "elsewhere", origin="https://git.example.test/grp/proj.git")
    printed = coduck(elsewhere.worktree, "link", "doc.md")
    refused = server.get(f"/api/linked?url={quote(f'{lc.BASE}/tree/main/docs', safe='')}")

    tab.goto(server.url(f"/linked?url={quote(f'{lc.BASE}/tree/main/docs', safe='')}"))

    assert (printed.status, printed.out, printed.err) == (1, "", "coduck: remote origin is not on github.com, the one host whose addresses CoDuck makes: https://git.example.test/grp/proj.git\n")
    assert (links.not_a_file(), refused.status, refused.json) == (SHAPE, 400, {"error": SHAPE})
    expect(tab.locator(cd("linked-not"))).to_have_text(PAGE_SHAPE)
    expect(tab.locator(cd("page-title"))).to_have_text("A linked file")


def test_with_a_second_forge_the_command_and_the_page_read_every_address_alike(monkeypatch, server, tab):
    monkeypatch.setattr(links, "FORGES", (GITHUB, EXAMPLE))
    tab.goto(server.url("/"))
    tab.evaluate("(forge) => window.CoDuck.FORGES.push(forge)", asdict(EXAMPLE))
    addresses = [address for _, address, _ in lc.ADDRESSES] + [address for _, address in lc.DOTTED] + [address for address, _ in EXAMPLE_ADDRESSES]

    read = tab.evaluate("(all) => all.map((a) => { const f = window.CoDuck.githubFile(a); return f && [f.owner, f.repo, ...f.segments, f.forge.host]; })", addresses)

    expected = [None if (named := links.github_file(address)) is None else [named.owner, named.repo, *named.segments, named.forge.host] for address in addresses]
    assert list(zip(addresses, read, strict=True)) == list(zip(addresses, expected, strict=True))
    assert read[-len(EXAMPLE_ADDRESSES) :] == [named for _, named in EXAMPLE_ADDRESSES]
    assert read[: len(lc.ADDRESSES)] == [None if named is None else [named.owner, named.repo, *named.segments, "github.com"] for _, _, named in lc.ADDRESSES]


def test_coduck_link_and_the_view_of_a_linked_file_make_and_read_the_second_forges_addresses(monkeypatch, repo, coduck, note, tmp_path):
    monkeypatch.setattr(links, "FORGES", (GITHUB, EXAMPLE))
    made, docs = example_clone(tmp_path)
    coduck.opened(coduck(made.worktree, "review", "new", "-p", PRODUCT, note("# Write the docs\n")))
    elsewhere, _ = example_clone(tmp_path / "elsewhere", "https://elsewhere.example.test/grp/proj.git")

    made_here = [links.address(made.worktree, "docs/usage.md#top", None, None), links.address(made.worktree, "docs/usage.md", "HEAD", None)]
    with pytest.raises(common.Refused) as refused:
        links.address(elsewhere.worktree, "docs/usage.md", None, None)
    shown = links.linked_view(f"{WEB}/files/HEAD/docs/usage.md")

    assert made_here == [f"{WEB}/files/{g.BRANCH}/docs/usage.md#top", f"{WEB}/files/HEAD/docs/usage.md"]
    assert str(refused.value) == "remote origin is not on github.com or code.example.test, the hosts whose addresses CoDuck makes: https://elsewhere.example.test/grp/proj.git"
    assert (shown["ref"], shown["commit"], shown["remote"], shown["text"]) == ("HEAD", docs, "origin", DOCS["docs/usage.md"])
    assert links.linked_view("https://github.com/grp/proj/blob/HEAD/docs/usage.md") == {"known": False}
    assert [links.remote_repository(url) for url in (SSH, "git@GIT.example.test:grp/proj.git", f"{WEB}.git", "git@git.example.test:grp/sub/proj.git")] == [(EXAMPLE, "grp", "proj"), (EXAMPLE, "grp", "proj"), None, None]
    assert [links.fits("git@git.example.test:GRP/proj.git", "grp", "proj", EXAMPLE), links.fits(SSH, "grp", "proj"), links.fits(SSH, "grp", "proj", GITHUB)] == [True, False, False]


def test_a_repository_named_without_a_host_goes_to_the_first_forge(monkeypatch, isolated, server, tab):
    monkeypatch.setattr(links, "FORGES", (EXAMPLE, GITHUB))
    rp.seeded(isolated, {"issues/3-read-the-usage.md": sf.issue("Read the usage", state="todo", text="See grp/proj#7.", pull_requests=["grp/proj#8"])})
    with_example_first(tab)

    tab.goto(server.url("/issues/3-read-the-usage"))

    expect(tab.locator(cd("text")).locator(f'a[href="{WEB}/issues/7"]')).to_have_text("grp/proj#7")
    expect(tab.locator(cd("side", side="prs")).locator(cd("side-row", name="grp/proj#8")).locator("a")).to_have_attribute("href", f"{WEB}/merge/8")
    assert tab.evaluate("() => window.CoDuck.defaultForge().host") == "code.example.test"
    assert links.default_forge() is EXAMPLE
    assert [links.fits(SSH, "grp", "proj"), links.fits("git@github.com:grp/proj.git", "grp", "proj")] == [True, False]


def test_the_view_of_a_file_of_the_second_forge_names_it_by_the_table(server, tab):
    with_example_first(tab)
    answers = iter([
        (200, {"ref": "main", "read": "refs/remotes/origin/main", "commit": lc.COMMIT, "clone": "/clones/proj", "remote": "origin", "path": "docs/usage.md", "kind": "file", "language": "markdown", "text": "# Usage\n\nSee [the guide](guide.md).\n"}),
        (404, {"error": "the clone /clones/proj holds no branch, tag or commit of remote origin that gone/usage.md starts with; it may not have fetched it"}),
    ])
    tab.route(lambda url: urlsplit(url).path == "/api/linked", lambda route: route.fulfill(**dict(zip(("status", "json"), next(answers), strict=True))))
    view = tab.locator(cd("linked"))

    tab.goto(server.url(rp.linked_address(f"{WEB}/files/main/docs/usage.md")))

    expect(view.locator(cd("linked-at"))).to_have_text(f"git.example.test/grp/proj, main, commit {lc.COMMIT[:7]}, from the clone /clones/proj, remote origin, read only")
    expect(view.locator(cd("linked-host"))).to_have_text("Open on code.example.test")
    expect(view.locator(cd("linked-host"))).to_have_attribute("href", f"{WEB}/files/main/docs/usage.md")
    expect(rp.gh_links(view, f"{WEB}/files/main/docs/guide.md")).to_have_text("the guide")

    tab.goto(server.url(rp.linked_address(f"{WEB}/files/gone/usage.md")))

    expect(view.locator(cd("page-title"))).to_have_text("A file of git.example.test/grp/proj")
    expect(view.locator(cd("linked-host"))).to_have_text("Open on code.example.test")
