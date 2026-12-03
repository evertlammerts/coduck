"""Links to files of other repositories where the page tests of rules 155 to 164 leave off: githubFile reads every
address as links.github_file does; the previews of the editors mark a file of github.com as the text they preview
will, and a plain click there opens the view; the view links its relative links at the ref as the address writes it,
an encoded slash and all; an address githubFile refuses is refused at once, with no link to it, and one with white
space before it is read; and the view has no keys of its own."""

from dataclasses import astuple
from urllib.parse import quote

from playwright.sync_api import Page, expect

import gitfixtures as g
import linkcases as lc
import reviewpage as rp
import statefixtures as sf
from coduck import links
from pagefixtures import cd

expect.set_options(timeout=10_000)

ADDRESS = f"{lc.BASE}/blob/main/docs/usage.md#options"
LINKED = f"See [the usage]({ADDRESS})."
ISSUE = "3-read-the-usage"


def opened_from(page: Page, link) -> Page:
    with page.context.expect_page() as opened:
        link.click()
    return opened.value


def test_the_editors_previews_mark_a_file_of_github(repo, coduck, note, server, isolated, tab, github):
    rp.seeded(isolated, {f"issues/{ISSUE}.md": sf.issue("Read the usage", state="todo", text="Nothing linked yet.")})
    name = rp.opened(coduck, repo.worktree, note)
    rp.hosted_repo(repo)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    tab.locator(cd("text")).locator(cd("text-edit")).click()
    tab.locator(cd("text-input")).fill(LINKED)
    in_issue = rp.gh_links(tab.locator(cd("text-preview")), ADDRESS)
    expect(in_issue).to_have_attribute("target", "_blank")

    view = opened_from(tab, in_issue)

    expect(rp.linked(view)).to_have_attribute("data-path", "docs/usage.md")
    view.close()
    expect(tab.locator(cd("text-input"))).to_have_value(LINKED)

    tab.goto(rp.address(server, name))
    composer = rp.conversation(tab).locator(cd("composer")).last
    composer.locator("textarea").fill(LINKED)
    composer.locator("[data-act=cmp-tab][data-tab=preview]").click()

    expect(rp.gh_links(composer, ADDRESS)).to_have_count(1)


def test_the_relative_links_of_the_view_keep_the_ref_as_the_address_writes_it(repo, coduck, note, server, isolated, tab, github):
    rp.opened(coduck, repo.worktree, note)
    main = rp.hosted_repo(repo)
    g.fetched(repo.root, f"{rp.HOSTED_REMOTE}/release/1.1", main)
    view = rp.linked(tab)

    for ref in ("release/1.1", "release%2F1.1"):
        tab.goto(server.url(rp.linked_address(f"{lc.BASE}/blob/{ref}/docs/usage.md")))

        expect(view).to_have_attribute("data-path", "docs/usage.md")
        expect(view.locator(cd("linked-at"))).to_contain_text(", release/1.1, commit ")
        expect(rp.gh_links(view, f"{lc.BASE}/blob/{ref}/docs/guide.md#setup")).to_have_count(1)
        expect(rp.gh_links(view, f"{lc.BASE}/blob/{ref}/notes.txt")).to_have_count(1)


def test_a_query_that_is_no_address_of_github_is_refused_with_no_link_to_it(repo, coduck, note, server, isolated, tab, github):
    rp.opened(coduck, repo.worktree, note)
    rp.hosted_repo(repo)
    refused = tab.locator(cd("linked-not"))

    for address in ("javascript:alert(1)", f"{lc.BASE}/tree/main/docs"):
        tab.goto(server.url(f"/linked?url={quote(address, safe='')}"))

        expect(refused).to_contain_text("not the address of a file on github.com")
        expect(refused.locator(cd("linked-host"))).to_have_count(0)
        expect(tab.locator(f'a[href="{address}"]')).to_have_count(0)
        expect(tab.locator(cd("linked-at"))).to_have_count(0)


def test_the_view_has_no_keys_of_its_own(repo, coduck, note, server, isolated, tab, github):
    rp.opened(coduck, repo.worktree, note)
    rp.hosted_repo(repo)
    tab.goto(server.url(rp.linked_address(f"{lc.BASE}/blob/main/docs/guide.md")))
    expect(rp.linked(tab)).to_have_attribute("data-path", "docs/guide.md")
    errors: list[str] = []
    tab.on("pageerror", lambda err: errors.append(str(err)))

    tab.keyboard.press("?")

    shortcuts = tab.locator(cd("ck-dialog", dialog="shortcuts"))
    expect(shortcuts).to_contain_text("This page has no keys of its own.")
    assert errors == []


# Beyond the table: what a URL parser drops before and inside an address, a control character as written, and an
# escape of one beside a byte that is no part of a character.
MORE = [
    f"\t\n {lc.BASE}/blob/main/README.md",
    f"{lc.BASE}/blob/ma\tin/docs/us\nage.md",
    f"{lc.BASE}/blob/main/docs/usage\x01.md",
    f"{lc.BASE}/blob/main/docs/usage%00%E0.md",
    f"{lc.BASE}/blob/main/docs/caf%C3%A9%E0.md",
    f"{lc.BASE}/blob/main/docs/%2e/usage.md",
    f"{lc.BASE}/blob/main/%EF%BB%BFREADME.md",
    f"{lc.BASE}/blob/main/%EF%BB%BF.",
    f"{lc.BASE}/blob/main/docs/usage.md\x7f",
]


def test_github_file_reads_every_address_as_the_server_does(server, tab):
    tab.goto(server.url("/"))
    addresses = [address for _, address, _ in lc.ADDRESSES] + [address for _, address in lc.DOTTED] + MORE

    read = tab.evaluate("(all) => all.map((a) => { const f = window.CoDuck.githubFile(a); return f && [f.owner, f.repo, ...f.segments]; })", addresses)

    expected = [None if (named := links.github_file(address)) is None else [named.owner, named.repo, *named.segments] for address in addresses]
    assert list(zip(addresses, read, strict=True)) == list(zip(addresses, expected, strict=True))
    assert [None if named is None else list(astuple(named)[:2]) + list(named.segments) for _, _, named in lc.ADDRESSES] == read[: len(lc.ADDRESSES)]


def test_an_address_github_file_refuses_is_refused_at_once_and_white_space_before_one_is_read(repo, coduck, note, server, isolated, tab, github):
    rp.opened(coduck, repo.worktree, note)
    rp.hosted_repo(repo)
    errors: list[str] = []
    tab.on("pageerror", lambda err: errors.append(str(err)))
    refused = tab.locator(cd("linked-not"))
    address = f"{lc.BASE}/blob/main/docs/usage%00.md"

    tab.goto(server.url(f"/linked?url={quote(address, safe='')}"))

    expect(refused).to_contain_text("not the address of a file on github.com")
    expect(tab.locator(cd("linked-loading"))).to_have_count(0)
    expect(refused.locator("a")).to_have_count(0)

    tab.goto(server.url(f"/linked?url={quote(' ' + lc.BASE + '/blob/main/docs/usage.md', safe='')}"))

    expect(rp.linked(tab)).to_have_attribute("data-path", "docs/usage.md")
    expect(tab.locator(cd("linked-at"))).to_contain_text(f"github.com/{lc.OWNER}/{lc.REPO}, main, commit ")
    assert errors == []
