"""Rules 24 and 27 in the page: the page reads a header as the command does, and in every Markdown file it shows a
readable header renders as a table of its fields and a list item that opens with a box as a checkbox; the text of an
issue or a project, below its file's own header, and a comment are no file and draw no header; driven through the
page's data-cd test hooks."""

from playwright.sync_api import expect

import gitfixtures as g
import statecases as cases
import statefixtures as sf
from pagefixtures import cd

expect.set_options(timeout=10_000)

F = cases.F
READ = """(headers) => headers.map((text) => {
  const h = window.CoDuck.parseHeader(text);
  const fields = h.fields.map((f) => Object.assign({ key: f.key, line: f.line }, f.items ? { items: f.items } : { value: f.value }));
  return { present: h.present, unclosed: h.unclosed, crlf: h.crlf, ok: h.ok, fields, problems: h.problems };
})"""
GUIDE = "plan/guide.md"
GUIDE_TEXT = f"{F}\nowner: coduck\n{F}\n\n# Guide\n\nText of the guide.\n\n- [x] a done box\n- [ ] an open box\n"
NO_HEADER = "[data-cd=header], [data-cd=header-problem]"


def files_of(page, server, name: str) -> None:
    page.goto(server.url(f"/reviews/{name}"))
    page.locator(cd("tab", tab="files")).click()


def rendered(page, path: str):
    card = page.locator(cd("file", path=path))
    card.locator(cd("view", view="rendered")).click()
    return card.locator(".ren-inner .cd-md").first


def test_page_reads_headers_as_the_command_does(repo, coduck, note, server, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tab.goto(server.url(f"/reviews/{name}"))
    tab.wait_for_function("() => window.CoDuck")

    read = tab.evaluate(READ, [text for _, text, _ in cases.HEADERS])

    assert {name: got for (name, _, expected), got in zip(cases.HEADERS, read, strict=True) if got != expected} == {}


def test_page_renders_a_header_as_a_table(repo, coduck, note, server, tab):
    g.commit_files(repo.worktree, {GUIDE: GUIDE_TEXT}, "Add the guide")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    files_of(tab, server, name)

    shown = rendered(tab, GUIDE)
    header = shown.locator(cd("header"))

    expect(header).to_be_visible()
    assert header.locator("tr").all_inner_texts() == ["owner\tcoduck"]
    assert (header.get_attribute("data-ls"), header.get_attribute("data-le")) == ("1", "3")
    expect(shown.locator("h1")).to_have_text("Guide")
    expect(shown.locator("hr")).to_have_count(0)

    tab.locator(cd("file", path=GUIDE)).locator(cd("edit-file")).click()
    expect(tab.locator("[data-cd=editor] .de-preview [data-cd=header]")).to_be_visible()


def test_page_renders_checkboxes(repo, coduck, note, server, tab):
    g.commit_files(repo.worktree, {GUIDE: GUIDE_TEXT}, "Add the guide")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    files_of(tab, server, name)

    shown = rendered(tab, GUIDE)
    boxes = shown.locator(cd("checkbox"))

    expect(boxes).to_have_count(2)
    assert [(b.is_checked(), b.is_disabled(), b.get_attribute("data-line")) for b in boxes.all()] == [(True, True, "9"), (False, True, "10")]
    expect(shown).not_to_contain_text("[x]")


def test_page_renders_a_header_only_where_a_file_has_one(repo, coduck, note, server, tab):
    ruled = f"{F}\n\nA file that opens with a rule.\n\n{F}\n\nAnd holds another.\n"
    unclosed = f"{F}\nstate: todo\n\n# Unclosed\n"
    g.commit_files(repo.worktree, {"ruled.md": ruled, "plan/unclosed.md": unclosed, GUIDE: GUIDE_TEXT}, "Add files that open with three hyphens")
    (repo.worktree / "plan" / "windows.md").write_bytes(GUIDE_TEXT.replace("\n", "\r\n").encode())
    g.git(repo.worktree, "add", "plan/windows.md")
    g.commit_staged(repo.worktree, "Add a file with Windows line endings")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.new_thread(name, path="doc.md", side="new", lines=(1, 1), commit=g.head(repo.worktree), body=f"{F}\nstate: todo\n{F}\n\nA comment that looks like a header.")
    files_of(tab, server, name)

    expect(rendered(tab, "ruled.md").locator("hr")).to_have_count(2)
    expect(rendered(tab, "ruled.md").locator(NO_HEADER)).to_have_count(0)
    expect(rendered(tab, GUIDE).locator(cd("header"))).to_contain_text("coduck")
    expect(rendered(tab, "plan/unclosed.md").locator(NO_HEADER)).to_have_count(0)
    expect(rendered(tab, "plan/unclosed.md").locator("hr")).to_have_count(1)
    expect(rendered(tab, "plan/unclosed.md").locator("h1")).to_have_text("Unclosed")
    expect(rendered(tab, "plan/windows.md").locator(NO_HEADER)).to_have_count(0)
    expect(rendered(tab, "plan/windows.md").locator("h1")).to_have_text("Guide")
    expect(tab.locator("[data-cd=thread] [data-cd=header], [data-cd=thread] [data-cd=header-problem]")).to_have_count(0)


def test_the_text_of_an_issue_or_a_project_and_a_comment_draw_no_header(isolated, server, tab):
    looks_like_a_header = f"{F}\nowner: someone\n{F}\n\nThe text goes on below."
    issue, project = "5-a-text-that-opens-with-rules", "6-a-brief-that-opens-with-rules"
    sf.seed(isolated, sf.PRODUCTS | {f"issues/{issue}.md": sf.issue("A text that opens with rules", state="todo", text=looks_like_a_header), f"projects/{project}.md": sf.project("A brief that opens with rules", text=looks_like_a_header)})
    server.new_comment("issues", issue, looks_like_a_header)
    tab.goto(server.url(f"/issues/{issue}"))

    shown = {
        "the text": tab.locator(cd("text")).locator(cd("text-body")),
        "the comment": tab.locator(cd("comments")).locator(cd("message", number="1")),
    }
    for where, scope in shown.items():
        expect(scope, where).to_contain_text("owner: someone")
        expect(scope.locator(NO_HEADER), where).to_have_count(0)
    tab.locator(cd("text-edit")).click()
    expect(tab.locator(cd("text-preview"))).to_contain_text("owner: someone")
    expect(tab.locator(cd("text-preview")).locator(NO_HEADER)).to_have_count(0)

    tab.goto(server.url(f"/projects/{project}?tab=brief"))
    brief = tab.locator(cd("brief")).locator(cd("text-body"))

    expect(brief).to_contain_text("owner: someone")
    expect(brief.locator(NO_HEADER)).to_have_count(0)
