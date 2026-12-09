"""Rules 155 to 164 in the page: links to files of other repositories. In every Markdown text the page renders, a
link to a file on github.com is a gh-link and keeps its address; every other address stays an ordinary link. A plain
click opens CoDuck's view of the file in a new tab, a click with a modifier and a middle click go to github.com. The
view goes on to github.com for a repository no clone of a review knows, and to the review's own view of the file for a
branch under review; otherwise it names what it read, opens at the heading, makes the relative links of a Markdown
file into addresses at the same ref, says why when the ref or the file is not there, and opens at the top for a
heading it lacks or a line anchor. github.com is stubbed: a request to any other address than a stubbed one fails the
test. Driven through the data-cd hooks, on the table ADDRESSES of linkcases."""

import re
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import linkcases as lc
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

ON = re.compile(rp.ON)
ADDRESS = f"{lc.BASE}/blob/main/docs/usage.md#options"
LINKED = f"See [the usage]({ADDRESS})."
ISSUE = "3-read-the-usage"
PROJECT = "2-the-docs"
UNKNOWN = f"https://github.com/{lc.OWNER}/elsewhere/blob/main/README.md"
MOVED = f"https://github.com/{lc.OWNER}/other-tool/blob/main/README.md"


def expect_gh_links(scope, count: int = 1, address: str = ADDRESS) -> None:
    """Waits until scope holds count gh-links to the address, each opening in a new tab."""
    found = rp.gh_links(scope, address)
    expect(found).to_have_count(count)
    for n in range(count):
        expect(found.nth(n)).to_have_attribute("target", "_blank")
        expect(found.nth(n)).to_have_attribute("rel", re.compile(r"\bnoopener\b"))


# The targets of the gh-links to an address that a scope holds of its own, outside the threads drawn among its blocks.
OWN = """(root, [address, threads]) => [...root.querySelectorAll('a[data-cd="gh-link"]')]
  .filter((el) => el.getAttribute("href") === address && !el.closest(threads))
  .map((el) => el.getAttribute("target"))"""


def expect_own_gh_links(scope, count: int = 1, address: str = ADDRESS) -> None:
    """Waits until scope holds count gh-links to the address of its own, leaving out those of the threads drawn
    among its blocks, each opening in a new tab."""
    pf.until(lambda: scope.evaluate(OWN, [address, "[data-cd=thread]"]) == ["_blank"] * count, what=f"{count} gh-links of the text's own to {address}")


# Notes each click and auxclick on a link that reaches the window, after the page's own listeners on the document,
# with whether the page prevented its default, and then prevents it, so that no tab goes to github.com.
WATCH_CLICKS = """() => {
  window.coduckClicks = [];
  for (const type of ["click", "auxclick"]) {
    window.addEventListener(type, (e) => {
      const a = e.target.closest && e.target.closest("a");
      if (!a) return;
      window.coduckClicks.push([type, e.button, e.ctrlKey || e.metaKey, e.defaultPrevented, a.getAttribute("href")]);
      e.preventDefault();
    });
  }
}"""


def an_issue_linking(isolated, text: str) -> pf.State:
    return rp.seeded(isolated, {f"issues/{ISSUE}.md": sf.issue("Read the usage", state="todo", text=text)})


def known(repo, coduck, note) -> tuple[str, str]:
    """The review of the demo repo's branch, so that its clone is one a review names, and that clone made to know the
    repository of linkcases; answers the review's name and main's commit."""
    name = rp.opened(coduck, repo.worktree, note)
    return name, rp.hosted_repo(repo)


def followed(page: Page, link: Locator) -> Page:
    """Clicks the link plainly and answers the tab it opened."""
    expect(link).to_be_visible()
    with page.context.expect_page() as opened:
        link.click()
    return opened.value


def test_a_github_file_is_a_gh_link_in_every_kind_of_text(repo, coduck, note, server, isolated, tab, github):
    rp.seeded(
        isolated,
        {
            f"products/{rp.PRODUCT}.md": sf.product("CoDuck", origin=g.ORIGIN, labels=["core", "page", "docs"], text=LINKED),
            f"issues/{ISSUE}.md": sf.issue("Read the usage", state="todo", text=LINKED),
            f"projects/{PROJECT}.md": sf.project("The docs", text=LINKED),
        },
    )
    server.new_comment("issues", ISSUE, LINKED)
    server.new_comment("projects", PROJECT, LINKED)
    worktree = g.branch_worktree(repo, "linked-docs", {"docs/linked.md": f"# Linked\n\n{LINKED}\n"}, "Link the usage")
    name = rp.opened(coduck, worktree, note, f"# Link the usage\n\n{LINKED}\n")
    coduck.ok(worktree, "review", "reply", "conversation", note(LINKED))
    coduck.ok(worktree, "review", "note", "add", note(LINKED))
    tid = server.new_thread(name, path="docs/linked.md", side="new", lines=(1, 1), commit=g.head(worktree), body=f"On the title: {LINKED}")
    rp.kept_on_both(repo, {"docs/kept.md": f"# Kept\n\n{LINKED}\n"}, worktree)

    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect_gh_links(tab.locator(cd("text-body")))
    expect_gh_links(tab.locator(cd("comments")))

    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    expect_gh_links(tab.locator(cd("brief")))
    expect_gh_links(tab.locator(cd("comments")))

    tab.goto(server.url(f"/products/{rp.PRODUCT}"))
    expect_gh_links(tab.locator("#ck-main"))

    tab.goto(rp.address(server, name))
    expect_gh_links(tab.locator(".desc-inner"))
    expect_gh_links(rp.conversation(tab))
    expect_gh_links(tab.locator(cd("note")))

    rp.tab_button(tab, "files").click()
    linked_card = rp.card(tab, "docs/linked.md")
    expect_gh_links(rp.thread(linked_card, tid))
    linked_card.locator(cd("view", view="rendered")).click()
    expect_own_gh_links(linked_card.locator(".ren-inner"))
    expect_gh_links(rp.thread(linked_card, tid))

    tab.goto(rp.address(server, name, "/blob/docs/kept.md"))
    expect_gh_links(tab.locator(cd("blob", path="docs/kept.md")))

    tab.goto(server.url("/reviews"))
    expect_gh_links(rp.row(tab, name).locator(cd("row-note")))


def test_other_addresses_stay_ordinary(repo, coduck, note, server, isolated, tab, github):
    listed = "".join(f"- [{label}]({address})\n" for label, address, _ in lc.ADDRESSES)
    an_issue_linking(isolated, listed)
    name = rp.opened(coduck, repo.worktree, note)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note(listed))
    tab.goto(server.url(f"/issues/{ISSUE}"))
    in_things = tab.locator(cd("text-body"))
    expect(in_things.locator("li")).to_have_count(len(lc.ADDRESSES))

    for scope in (in_things, None):
        if scope is None:
            tab.goto(rp.address(server, name))
            scope = rp.conversation(tab).locator(cd("message")).last
            expect(scope.locator("li")).to_have_count(len(lc.ADDRESSES))
        for label, _, named in lc.ADDRESSES:
            link = scope.locator("a, span.cd-nolink").filter(has_text=re.compile(rf"^{re.escape(label)}$"))
            expect(link).to_have_count(1)
            if named is None:
                expect(link).not_to_have_attribute("data-cd", "gh-link")
            else:
                expect(link).to_have_attribute("data-cd", "gh-link")
                expect(link).to_have_attribute("target", "_blank")


def test_a_click_opens_the_view_in_a_new_tab_and_a_modified_click_goes_to_github(repo, coduck, note, server, isolated, tab, github):
    an_issue_linking(isolated, LINKED)
    name, _ = known(repo, coduck, note)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note(LINKED))
    link = rp.gh_links(tab.locator(cd("text-body")), ADDRESS)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(link).to_have_attribute("href", ADDRESS)

    view = followed(tab, link)

    expect(rp.linked(view)).to_be_visible()
    assert rp.linked_url(view.url) == ADDRESS
    assert urlsplit(tab.url).path == f"/issues/{ISSUE}"
    view.close()

    tab.evaluate(WATCH_CLICKS)
    pages = len(tab.context.pages)

    link.click(modifiers=["ControlOrMeta"])
    link.click(button="middle")

    tab.evaluate("true")
    assert tab.evaluate("() => window.coduckClicks") == [["click", 0, True, False, ADDRESS], ["auxclick", 1, False, False, ADDRESS]]
    assert len(tab.context.pages) == pages
    assert [page.url for page in tab.context.pages if rp.linked_url(page.url)] == []
    assert github.asked == []
    assert urlsplit(tab.url).path == f"/issues/{ISSUE}"

    tab.goto(rp.address(server, name))
    in_review = followed(tab, rp.gh_links(rp.conversation(tab), ADDRESS))

    expect(rp.linked(in_review)).to_be_visible()
    assert rp.linked_url(in_review.url) == ADDRESS


def test_an_unknown_repository_goes_on_to_github(repo, coduck, note, server, isolated, tab, tmp_path, github):
    an_issue_linking(isolated, f"See [elsewhere]({UNKNOWN}) and [the other tool]({MOVED}).")
    known(repo, coduck, note)
    other = g.make_repo(tmp_path / "elsewhere", "other-tool")
    g.git(other.worktree, "branch", "-m", "work")
    g.add_setting(other.root, "remote.upstream.url", f"https://github.com/{lc.OWNER}/other-tool.git")
    g.fetched(other.root, "upstream/main", g.commit_of(other.root, "main"))
    rp.opened(coduck, other.worktree, note, "# Change the other tool\n\nIts checkout moves later.\n")
    rp.move_away(other, tmp_path)
    github.stub(UNKNOWN, MOVED)
    documents: list[str] = []
    tab.context.on("request", lambda request: documents.append(request.url) if request.resource_type == "document" else None)
    tab.goto(server.url(f"/issues/{ISSUE}"))

    for address in (UNKNOWN, MOVED):
        gone = followed(tab, rp.gh_links(tab.locator(cd("text-body")), address))

        gone.wait_for_url(address)
        expect(gone.locator("[data-stub]")).to_be_attached()
        assert any(rp.linked_url(url) == address for url in documents), documents
        gone.close()
    assert github.asked == [UNKNOWN, MOVED]


def test_a_branch_under_review_opens_the_reviews_file_view_at_the_heading(repo, coduck, note, server, isolated, tab, github):
    address = f"{lc.BASE}/blob/feature/docs/usage.md#options"
    an_issue_linking(isolated, f"See [the options on the branch]({address}).")
    name, _ = known(repo, coduck, note)
    head = g.merge_into_branch(repo.worktree, "main")
    g.fetched(repo.root, f"{rp.HOSTED_REMOTE}/feature", head)
    tab.goto(server.url(f"/issues/{ISSUE}"))

    view = followed(tab, rp.gh_links(tab.locator(cd("text-body")), address))

    view.wait_for_url(rp.address(server, name, "/blob/docs/usage.md#options"))
    blob = view.locator(cd("blob", path="docs/usage.md"))
    expect(blob).to_be_visible()
    expect(blob.locator('[id="user-content-options"]')).to_be_in_viewport()


def test_the_view_names_what_it_read_and_offers_the_address(repo, coduck, note, server, isolated, tab, github):
    _, main = known(repo, coduck, note)
    clone = rp.clone_of(repo)
    address = f"{lc.BASE}/blob/main/docs/usage.md"
    held = pf.hold(tab, lambda method, url: method == "GET" and urlsplit(url).path == "/api/linked")
    view = rp.linked(tab)

    tab.goto(server.url(rp.linked_address(address)))

    expect(tab.locator(cd("linked-loading"))).to_have_text("Reading the file")
    held.release()
    expect(view).to_have_attribute("data-path", "docs/usage.md")
    expect(view).to_have_attribute("data-commit", main)
    expect(view).to_have_attribute("data-clone", clone)
    expect(view.locator(cd("linked-at"))).to_have_text(f"github.com/{lc.OWNER}/{lc.REPO}, main, commit {main[:7]}, from the clone {clone}, remote {rp.HOSTED_REMOTE}, read only")
    expect(view.locator(cd("linked-host"))).to_have_text("Open on github.com")
    expect(view.locator(cd("linked-host"))).to_have_attribute("href", address)
    expect(view.locator('[id="user-content-options"]')).to_have_text("Options")
    expect(view).to_contain_text("Run it once.")
    expect(tab.locator(cd("linked-loading"))).to_have_count(0)

    for path, shown in (("docs/logo.bin", "Binary file, not shown."), ("latest.txt", "notes.txt"), ("calc.py", "def add(a, b):")):
        tab.goto(server.url(rp.linked_address(f"{lc.BASE}/blob/main/{path}")))

        expect(view).to_have_attribute("data-path", path)
        expect(view).to_contain_text(shown)
    expect(view.locator("code.hljs")).to_contain_text("return a + b")


def test_the_view_opens_at_the_heading(repo, coduck, note, server, isolated, tab, github):
    known(repo, coduck, note)

    tab.goto(server.url(rp.linked_address(ADDRESS)))

    heading = rp.linked(tab).locator('[id="user-content-options"]')
    expect(heading).to_have_text("Options")
    expect(heading).to_be_in_viewport()
    expect(tab.locator(cd("linked-at"))).not_to_be_in_viewport()


def test_a_relative_link_in_the_view_is_a_github_address_at_the_same_ref(repo, coduck, note, server, isolated, tab, github):
    known(repo, coduck, note)
    view = rp.linked(tab)
    tab.goto(server.url(rp.linked_address(f"{lc.BASE}/blob/HEAD/docs/usage.md")))
    expect(view).to_have_attribute("data-path", "docs/usage.md")
    guide = f"{lc.BASE}/blob/HEAD/docs/guide.md#setup"

    expect(rp.gh_links(view, guide)).to_have_count(1)
    expect(rp.gh_links(view, f"{lc.BASE}/blob/HEAD/notes.txt")).to_have_count(1)
    expect(view.locator('a[href="#user-content-options"]')).to_have_count(1)
    expect(view.locator('span.cd-nolink[data-note="outside the repo"]', has_text="outside")).to_have_count(1)
    pages = len(tab.context.pages)

    rp.gh_links(view, guide).click()

    tab.wait_for_url(lambda url: rp.linked_url(url) == guide)
    expect(view).to_have_attribute("data-path", "docs/guide.md")
    expect(view.locator('[id="user-content-setup"]')).to_have_text("Setup")
    assert len(tab.context.pages) == pages


def test_a_missing_ref_or_file_says_why(repo, coduck, note, server, isolated, tab, github):
    _, main = known(repo, coduck, note)
    clone, at = rp.clone_of(repo), main[:7]
    refused = tab.locator(cd("linked-not"))

    for address, words in (
        (f"{lc.BASE}/blob/fix/gone/docs/usage.md", f"the clone {clone} holds no branch, tag or commit of remote {rp.HOSTED_REMOTE} that fix/gone/docs/usage.md starts with; it may not have fetched it"),
        (f"{lc.BASE}/blob/main/docs/gone.md", f"docs/gone.md is no file at main ({at}) in the clone {clone}: nothing is there"),
        (f"{lc.BASE}/blob/main/docs", f"docs is no file at main ({at}) in the clone {clone}: it is a folder"),
        (f"{lc.BASE}/blob/main/vendored", f"vendored is no file at main ({at}) in the clone {clone}: it is a submodule"),
    ):
        tab.goto(server.url(rp.linked_address(address)))

        expect(refused).to_contain_text(words)
        expect(refused.locator(cd("linked-host"))).to_have_attribute("href", address)
        expect(tab.locator(cd("linked-at"))).to_have_count(0)


def test_a_missing_heading_and_a_line_anchor_open_at_the_top(repo, coduck, note, server, isolated, tab, github):
    known(repo, coduck, note)
    view = rp.linked(tab)
    options = view.locator('[id="user-content-options"]')

    for address in (f"{lc.BASE}/blob/main/docs/usage.md#no-such-heading", f"{lc.BASE}/blob/main/docs/usage.md#L10-L20", f"{lc.BASE}/blob/main/docs/usage.md?plain=1"):
        tab.goto(server.url(rp.linked_address(address)))

        expect(view).to_have_attribute("data-path", "docs/usage.md")
        expect(options).to_be_attached()
        expect(view.locator(cd("linked-at"))).to_be_in_viewport()
        expect(options).not_to_be_in_viewport()
        expect(view.locator(cd("linked-host"))).to_have_attribute("href", address)
        assert parse_qs(urlsplit(tab.url).query)["url"] == [address]
