"""Links in rendered Markdown: relative links to files of the repo, heading ids, references to GitHub, other sites,
and the endpoint that serves any file of the branch head."""

from dataclasses import dataclass

import pytest
from playwright.sync_api import Page, expect, sync_playwright

import gitfixtures as g

DOUBLE = "-" * 2

STEPS = "".join(f"\n## Step\n\nStep {n} says a little, over\ntwo short lines.\n" for n in range(30))

GUIDE = "# Guide\n\nSee [the setup](setup.md?plain=1#install) and [the top](?raw=1#guide).\n" + STEPS

GUIDE_ON_BRANCH = GUIDE.replace("Step 0 says a little", "Step 0 says a lot")

CHANGED_LINE = 7


def sections(first: int, last: int) -> str:
    return "".join(f"\n## Section {n}\n\nSection {n} says a little, over\ntwo short lines.\n" for n in range(first, last + 1))


SETUP = (
    "# Setup\n\n## Install\n\nInstall it.\n"
    + sections(1, 20)
    + "\n## Run it: once!\n\nRun it once. Then read [step 3 of the guide](guide.md#step-3); [a sibling](missing.md)"
    " and [one too far](../../x.md) are no files of the head. Go [back to the top](#setup).\n"
    + sections(21, 40)
)

RUNNER = "def run():\n    return 1\n"

MODE = "# Mode\n" + sections(1, 30) + "\n## Later\n\nThe later part.\n" + sections(31, 40)

DESCRIPTION = """# Link the docs

- [Step 20](docs/guide.md#step-20) of the guide
- [Running once](docs/setup.md#run-it-once)
- [The runner](./tools/run.py)
- [Later](docs/mode.md#later) in a file whose mode alone changes
- [Outside](../elsewhere.md), [missing](docs/missing.md), [a folder](docs/), [the old notes](old.md)
- [A site](https://example.test/page)
- Fixes coduck/coduck#123 and docs/setup.md#2, not #45, and not `coduck/coduck#7`.
"""

HEADINGS = """# Guide
## Install
## Install
## Install 1
## Run it: once!
## Q & A
## `ast_node` and *Émile*
## 2. Über die Brücke
## Part Ⅳ
## Install
"""

COMMENT = "## Step\n\n```suggestion\nreplacement\n```\n\n## Step\n\n[Second](#step-1)\n"


@pytest.fixture
def linked(repo, coduck, note):
    """The name of a review whose description links to a changed guide, a file whose mode alone changes, an unchanged
    setup file (beside one of the same name at the root) and runner, and some places that are no files of the head."""
    docs = {"docs/guide.md": GUIDE, "docs/setup.md": SETUP, "setup.md": "# Root setup\n", "docs/mode.md": MODE, "tools/run.py": RUNNER, "old.md": "Old.\n"}
    g.commit_on_main(repo, docs, "Add the docs")
    g.merge_into_branch(repo.worktree, "main")
    (repo.worktree / "docs" / "mode.md").chmod(0o755)
    g.git(repo.worktree, "add", "docs/mode.md")
    g.commit_files(repo.worktree, {"docs/guide.md": GUIDE_ON_BRANCH, "old.md": None}, "Reword the guide, drop the old notes, make the mode file executable")
    return coduck.opened(coduck(repo.worktree, "review", "new", note(DESCRIPTION)))


@dataclass
class Watched:
    page: Page
    errors: list[str]


@pytest.fixture
def watched():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield Watched(page, errors)
        finally:
            browser.close()


LINKS = """(root) => [...root.querySelectorAll("a")].map((a) => ({
  text: a.textContent,
  href: a.getAttribute("href"),
  path: a.dataset.path || null,
  anchor: a.dataset.anchor || null,
  target: a.getAttribute("target"),
}))"""

NOTES = """(root) => [...root.querySelectorAll(".cd-nolink")].map((el) => [el.textContent, el.dataset.note])"""

TOP = """(el) => el.getBoundingClientRect().top - el.closest(".col, .modal-body").getBoundingClientRect().top"""


def in_page(name: str, path: str, anchor: str | None = None) -> dict:
    return {
        "text": None,
        "href": f"/reviews/{name}/blob/{path}" + (f"#{anchor}" if anchor else ""),
        "path": path,
        "anchor": anchor,
        "target": None,
    }


def elsewhere(text: str, href: str) -> dict:
    return {"text": text, "href": href, "path": None, "anchor": None, "target": "_blank"}


def test_relative_links_resolve_against_the_documents_folder(linked, repo, coduck, note, server, watched):
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Start at [step 1](docs/guide.md#step-1), as owner/repo#9 asks.\n"))
    page = watched.page
    page.goto(server.url(f"/reviews/{linked}"))
    description = page.locator(".desc-inner .cd-md")
    expect(description).to_contain_text("Link the docs")

    links = description.evaluate(LINKS)
    notes = description.evaluate(NOTES)
    codes = description.locator("code").all_text_contents()
    message = page.locator(".tl-body", has_text="Start at").evaluate(LINKS)
    page.locator("[data-cd=tab][data-tab=files]").click()
    guide = page.locator('[data-cd=file][data-path="docs/guide.md"]')
    guide.locator("[data-cd=view][data-view=rendered]").click()
    in_guide = guide.locator(".cd-md").evaluate(LINKS)

    assert links == [
        in_page(linked, "docs/guide.md", "step-20") | {"text": "Step 20"},
        in_page(linked, "docs/setup.md", "run-it-once") | {"text": "Running once"},
        in_page(linked, "tools/run.py") | {"text": "The runner"},
        in_page(linked, "docs/mode.md", "later") | {"text": "Later"},
        in_page(linked, "docs/missing.md") | {"text": "missing"},
        in_page(linked, "docs") | {"text": "a folder"},
        in_page(linked, "old.md") | {"text": "the old notes"},
        elsewhere("A site", "https://example.test/page"),
        elsewhere("coduck/coduck#123", "https://github.com/coduck/coduck/issues/123"),
        elsewhere("docs/setup.md#2", "https://github.com/docs/setup.md/issues/2"),
    ]
    assert notes == [["Outside", "outside the repo"]]
    assert codes == ["coduck/coduck#7"]
    assert message == [in_page(linked, "docs/guide.md", "step-1") | {"text": "step 1"}, elsewhere("owner/repo#9", "https://github.com/owner/repo/issues/9")]
    assert in_guide == [in_page(linked, "docs/setup.md", "install") | {"text": "the setup"}, in_page(linked, "docs/guide.md", "guide") | {"text": "the top", "path": None}]
    assert watched.errors == []


def test_headings_get_the_ids_github_gives_them(linked, server, watched):
    watched.page.goto(server.url(f"/reviews/{linked}"))
    watched.page.wait_for_function("() => window.CoDuck")

    ids = watched.page.evaluate("(text) => [...window.CoDuck.renderMarkdown(text).querySelectorAll('h1, h2')].map((h) => h.id)", HEADINGS)

    expected = ["guide", "install", "install-1", "install-1-1", "run-it-once", "q" + DOUBLE + "a", "ast_node-and-émile", "2-über-die-brücke", "part-ⅳ", "install-2"]
    assert ids == [f"user-content-{slug}" for slug in expected]


def test_a_comment_counts_its_headings_across_its_suggestions(linked, server, watched):
    watched.page.goto(server.url(f"/reviews/{linked}"))
    watched.page.wait_for_function("() => window.CoDuck")

    found = watched.page.evaluate(
        """(text) => {
      const root = document.createElement("div");
      root.innerHTML = window.CoDuck.renderBody(text, ["original"], {});
      return [[...root.querySelectorAll("h2")].map((h) => h.id), root.querySelectorAll(".cd-suggestion").length];
    }""",
        COMMENT,
    )

    assert found == [["user-content-step", "user-content-step-1"], 1]


def test_comments_resolve_links_against_the_folder_of_the_file_they_are_on(linked, repo, coduck, note, server, watched):
    head = g.head(repo.worktree)
    server.new_thread(linked, path="docs/guide.md", side="new", lines=(CHANGED_LINE, CHANGED_LINE), commit=head, body="Posted: [the setup](setup.md).")
    server.act_ok(linked, "scratch", "thread", anchor=server.anchor("docs/guide.md", "new", (5, 5), head), body="Drafted: [the setup](setup.md).")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("In the conversation: [the setup](setup.md).\n"))
    page = watched.page
    page.goto(server.url(f"/reviews/{linked}"))
    conversation = page.locator(".tl-body", has_text="In the conversation")
    expect(conversation).to_be_visible()
    in_conversation = conversation.evaluate(LINKS)
    page.locator("[data-cd=tab][data-tab=files]").click()
    guide = page.locator('[data-cd=file][data-path="docs/guide.md"]')

    posted = guide.locator(".msg-body", has_text="Posted").evaluate(LINKS)
    drafted = guide.locator(".msg-body", has_text="Drafted").evaluate(LINKS)
    guide.locator("[data-act=open-reply]").click()
    guide.locator("[data-cd=composer] textarea").fill("Previewed: [the setup](setup.md).")
    guide.locator("[data-act=cmp-tab][data-tab=preview]").click()
    previewed = guide.locator(".cmp-preview").evaluate(LINKS)

    assert posted == drafted == previewed == [in_page(linked, "docs/setup.md") | {"text": "the setup"}]
    assert in_conversation == [in_page(linked, "setup.md") | {"text": "the setup"}]
    assert watched.errors == []


def test_a_link_in_the_description_opens_a_changed_file_at_its_heading(linked, repo, server, watched):
    server.new_thread(linked, path="docs/guide.md", side="new", lines=(3, 3), commit=g.head(repo.worktree), body="## Step 20\n\nA heading in a comment.")
    page = watched.page
    page.goto(server.url(f"/reviews/{linked}"))

    page.locator(".desc-inner a", has_text="Step 20").click()

    heading = page.locator('[data-cd=file][data-path="docs/guide.md"] .ren-inner > .cd-md > [id="user-content-step-20"]')
    expect(heading).to_be_in_viewport()
    assert heading.evaluate("(h) => h.nextElementSibling.textContent").startswith("Step 20 says")
    assert 0 <= heading.evaluate(TOP) <= 150
    assert watched.errors == []


def test_a_link_in_the_description_opens_any_other_file_read_only_at_its_heading(linked, server, watched):
    page = watched.page
    page.goto(server.url(f"/reviews/{linked}"))

    page.locator(".desc-inner a", has_text="Running once").click()

    blob = page.locator('[data-cd=blob][data-path="docs/setup.md"]')
    heading = blob.locator('[id="user-content-run-it-once"]')
    expect(heading).to_be_in_viewport()
    assert 0 <= heading.evaluate(TOP) <= 60
    assert blob.locator(".cd-md").evaluate(NOTES) == [["one too far", "outside the repo"]]
    blob.locator("a", has_text="back to the top").click()
    expect(blob.locator('[id="user-content-setup"]')).to_be_in_viewport()
    blob.locator("a", has_text="step 3 of the guide").click()
    expect(blob).to_have_count(0)
    step = page.locator('[data-cd=file][data-path="docs/guide.md"] [id="user-content-step-3"]')
    expect(step).to_be_in_viewport()
    assert 0 <= step.evaluate(TOP) <= 150
    assert watched.errors == []


def test_a_link_with_a_heading_renders_a_file_whose_mode_alone_changed(linked, server, watched):
    page = watched.page
    page.goto(server.url(f"/reviews/{linked}"))

    page.locator(".desc-inner a", has_text="Later").click()

    card = page.locator('[data-cd=file][data-path="docs/mode.md"]')
    heading = card.locator('[id="user-content-later"]')
    expect(heading).to_be_in_viewport()
    assert 0 <= heading.evaluate(TOP) <= 150
    card.locator("[data-cd=view][data-view=diff]").click()
    expect(card).to_contain_text("No lines changed.")
    card.locator("[data-cd=view][data-view=split]").click()
    expect(card.locator("[data-cd=split-rendered]")).to_contain_text("The later part.")
    assert watched.errors == []


def test_the_address_of_a_changed_or_deleted_file_opens_it_in_files(linked, server, watched):
    page = watched.page

    page.goto(server.url(f"/reviews/{linked}/blob/docs/guide.md#step-20"))

    heading = page.locator('[data-cd=file][data-path="docs/guide.md"] [id="user-content-step-20"]')
    expect(heading).to_be_in_viewport()
    assert 0 <= heading.evaluate(TOP) <= 150
    expect(page.locator("[data-cd=blob]")).to_have_count(0)
    page.goto(server.url(f"/reviews/{linked}"))
    page.locator("[data-cd=tab][data-tab=files]").click()
    guide = page.locator('[data-cd=file][data-path="docs/guide.md"]')
    guide.locator("[data-cd=view][data-view=rendered]").click()
    page.goto(server.url(guide.locator("a", has_text="the top").get_attribute("href")))
    top = page.locator('[data-cd=file][data-path="docs/guide.md"] [id="user-content-guide"]')
    expect(top).to_be_in_viewport()
    assert 0 <= top.evaluate(TOP) <= 150
    page.goto(server.url(f"/reviews/{linked}/blob/old.md"))
    expect(page.locator('[data-cd=file][data-path="old.md"]')).to_be_in_viewport()
    expect(page.locator('[data-cd=file][data-path="old.md"]')).to_contain_text("Old.")
    expect(page.locator("[data-cd=blob]")).to_have_count(0)
    assert watched.errors == []


def test_a_link_to_no_file_at_the_head_opens_the_read_only_view_which_says_so(linked, server, watched):
    page = watched.page
    page.goto(server.url(f"/reviews/{linked}"))

    page.locator(".desc-inner a", has_text="missing").click()

    expect(page.locator('[data-cd=blob][data-path="docs/missing.md"]')).to_contain_text("no such file at the head")
    assert watched.errors == []


def test_the_read_only_view_highlights_code_and_has_a_route_of_its_own(linked, server, watched):
    page = watched.page
    page.goto(server.url(f"/reviews/{linked}"))
    page.locator(".desc-inner a", has_text="The runner").click()
    expect(page.locator('[data-cd=blob][data-path="tools/run.py"] .hljs-keyword')).to_have_text(["def", "return"])

    page.goto(server.url(f"/reviews/{linked}/blob/docs/setup.md#run-it-once"))

    heading = page.locator('[data-cd=blob][data-path="docs/setup.md"] [id="user-content-run-it-once"]')
    expect(heading).to_be_in_viewport()
    assert 0 <= heading.evaluate(TOP) <= 60
    page.goto(server.url(f"/reviews/{linked}/blob/tools/run.py#%E0"))
    expect(page.locator('[data-cd=blob][data-path="tools/run.py"]')).to_contain_text("def run")
    assert server.get(f"/reviews/{linked}/blob/").status == 404
    assert watched.errors == []


def test_blob_serves_any_file_of_the_branch_head(linked, repo, server):
    head = g.head(repo.worktree)

    setup = server.get(f"/api/reviews/{linked}/blob?path=docs/setup.md")
    guide = server.get(f"/api/reviews/{linked}/blob?path=docs/guide.md")
    runner = server.get(f"/api/reviews/{linked}/blob?path=tools/run.py")

    assert setup.status == 200, setup.body
    assert setup.json == {"path": "docs/setup.md", "head": head, "language": "markdown", "text": SETUP}
    assert guide.json["text"] == GUIDE_ON_BRANCH
    assert runner.json["language"] == "python"


@pytest.mark.parametrize("path", ["docs/missing.md", "docs", "old.md"])
def test_blob_of_no_file_at_the_head_is_not_found(linked, server, path):
    resp = server.get(f"/api/reviews/{linked}/blob?path={path}")

    assert resp.status == 404
    assert path in resp.json["error"]


@pytest.mark.parametrize("path", ["../elsewhere.md", "/etc/passwd", "docs/../old.md"])
def test_blob_of_a_path_outside_the_repo_is_refused(linked, server, path):
    assert server.get(f"/api/reviews/{linked}/blob?path={path}").status == 400


STATE_TEXT = """See [the feed](../projects/1-the-feed.md), [its brief](../projects/1-the-feed.md#the-brief), [the folding](12-fold-the-feed-sections.md),
[the server](../products/2-coduck.md), [the top](#links) and [the web](https://example.test/page).

Not in the state repository: [a plan](../notes/plan.md), [too far](../../x.md), [a folder](../issues/) and [the format](../format).
"""
RENDERED = """(text) => {
  const root = window.CoDuck.renderMarkdown(text, "issues/39-links-in-the-text.md", { things: true });
  return {
    links: [...root.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href"), a.getAttribute("target")]),
    notes: [...root.querySelectorAll(".cd-nolink")].map((el) => [el.textContent, el.dataset.note]),
  };
}"""


def test_a_link_to_a_file_of_the_state_repository_opens_its_page(server, example_state, tab):
    tab.goto(server.url("/issues"))
    tab.wait_for_function("() => Boolean(window.CoDuck && document.querySelector('#appbar [data-cd=app-tab]'))")

    found = tab.evaluate(RENDERED, STATE_TEXT)

    assert found["links"] == [
        ["the feed", "/projects/1-the-feed", None],
        ["its brief", "/projects/1-the-feed#user-content-the-brief", None],
        ["the folding", "/issues/12-fold-the-feed-sections", None],
        ["the server", "/products/2-coduck", None],
        ["the top", "#user-content-links", None],
        ["the web", "https://example.test/page", "_blank"],
    ]


def test_a_link_outside_the_three_folders_is_no_link(server, example_state, tab):
    tab.goto(server.url("/issues"))
    tab.wait_for_function("() => Boolean(window.CoDuck && document.querySelector('#appbar [data-cd=app-tab]'))")

    found = tab.evaluate(RENDERED, STATE_TEXT)

    assert found["notes"] == [[text, "not in the state repository"] for text in ("a plan", "too far", "a folder", "the format")]
