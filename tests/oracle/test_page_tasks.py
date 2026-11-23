"""Rules 24 to 29 in the page: headers and checkboxes in rendered Markdown, and the Tasks tab."""

import time

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import taskcases as cases

expect.set_options(timeout=10_000)

F = cases.F

READ_CASES = """([headers, problems, items]) => {
  const R = window.Redline, T = window.RedlineTasks;
  const read = (text) => {
    const h = R.parseHeader(text);
    const fields = h.fields.map((f) => Object.assign({ key: f.key, line: f.line }, f.items ? { items: f.items } : { value: f.value }));
    return { present: h.present, unclosed: h.unclosed, crlf: h.crlf, ok: h.ok, fields, problems: h.problems };
  };
  return {
    headers: headers.map(read),
    problems: problems.map(([files, path]) => T.problemsOf(new Map(Object.entries(files)), path)),
    items: items.map(([path, text]) => T.readEpic(new Map([[path, text]]), path).items.map((it) => [it.line, it.path])),
  };
}"""


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1500, "height": 950})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield page
            assert errors == []
        finally:
            browser.close()


def until(check, timeout: float = 10):
    """Waits for what a click of the page writes, where nothing the page shows tells that it has landed."""
    deadline = time.monotonic() + timeout
    while not (value := check()):
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        time.sleep(0.1)
    return value


def open_review(page, server, repo, tab: str | None = None) -> None:
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.wait_for_function("() => window.RedlineTasks && document.querySelector('[data-rl=tab]')")
    if tab:
        page.locator(f"[data-rl=tab][data-tab={tab}]").click()


def test_page_reads_headers_as_the_command_does(page, repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    open_review(page, server, repo)
    problems = cases.PROBLEMS + cases.PAGE_PROBLEMS

    read = page.evaluate(READ_CASES, [[text for _, text, _ in cases.HEADERS], [[files, path] for _, files, path, _ in problems], [[path, text] for _, path, text, _ in cases.ITEMS]])

    assert {name: got for (name, _, expected), got in zip(cases.HEADERS, read["headers"], strict=True) if got != expected} == {}
    assert {name: got for (name, _, _, expected), got in zip(problems, read["problems"], strict=True) if got != expected} == {}
    assert {name: got for (name, _, _, expected), got in zip(cases.ITEMS, read["items"], strict=True) if got != expected} == {}


EPIC_PATH = "plan/demo.epic.md"
ONE, TWO, THREE = "plan/tasks/one.task.md", "plan/tasks/two.task.md", "plan/tasks/three.task.md"
EPIC = f"""{F}
project: demo
{F}

# Demo epic

Intro with a mention of [Two](tasks/two.task.md).

- [One](tasks/one.task.md), first

  A summary of one.

  - [ ] a box in the summary

- [Two](tasks/two.task.md)
- [Three](tasks/three.task.md)
"""
ONE_TEXT = f"{F}\nstate: in progress\nwaits-for: []\npull-requests:\n  - duckdb/duckdb#1\nowner: someone\n{F}\n\n# One\n\nText of one.\n\n- [x] a done box\n- [ ] an open box\n"
TWO_TEXT = f"{F}\nstate: todo\n{F}\n\n# Two\n\nText of two.\n"
THREE_TEXT = f"{F}\nstate: todo\nwaits-for:\n  - two.task.md\n{F}\n\n# Three\n"
FILES = {EPIC_PATH: EPIC, ONE: ONE_TEXT, TWO: TWO_TEXT, THREE: THREE_TEXT}


@pytest.fixture
def planned(repo, redline, note):
    """A review whose branch adds an epic with three tasks."""
    g.commit_files(repo.worktree, FILES, "Add the plan")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    return repo


def edits_of(server, repo, path: str, state: str = "pending", number: int = 1) -> list[dict]:
    return [e for e in server.review(repo.name, number)["edits"] if e["path"] == path and e["state"] == state]


def direct(page) -> None:
    page.locator("[data-rl=mode] [data-mode=direct]").click()


def item(page, path: str):
    return page.locator(f'[data-rl=task-item][data-task="{path}"]')


def pill(page, path: str):
    return item(page, path).locator("> [data-rl=state]")


def order(page) -> list[str]:
    return [el.get_attribute("data-task") for el in page.locator("[data-rl=task-item]").all()]


def choose_state(page, path: str, state: str) -> None:
    pill(page, path).click()
    page.locator(f'[data-rl=state-choice][data-state="{state}"]').click()


def panel(page, path: str):
    return page.locator(f'[data-rl=task-panel][data-path="{path}"]')


def open_panel(page, path: str):
    item(page, path).locator("> .tk-text a.tk-title").click()
    expect(panel(page, path)).to_be_visible()
    return panel(page, path)


def test_tasks_view_lists_the_task_and_epic_files(planned, redline, server):
    g.commit_files(planned.worktree, {"plan/notes.md": "# Notes\n"}, "Add notes")
    (planned.worktree / "plan" / "raw.task.md").write_bytes(b"\xff\xfe not text")
    g.git(planned.worktree, "add", "plan/raw.task.md")
    g.commit_staged(planned.worktree, "Add a file that is no text")

    view = server.get(f"/api/reviews/{planned.name}/1/tasks").json

    assert view["head"] == g.head(planned.worktree)
    assert {f["path"]: f["text"] for f in view["files"]} == FILES
    assert [f["path"] for f in view["files"]] == sorted(FILES)

    server.merge(planned.name).expect_ok()
    g.commit_files(planned.worktree, {TWO: None}, "After the merge")

    assert {f["path"] for f in server.get(f"/api/reviews/{planned.name}/1/tasks").json["files"]} == set(FILES)


def test_page_renders_a_header_as_a_table(page, planned, server):
    open_review(page, server, planned, "files")
    card = page.locator(f'[data-rl=file][data-path="{EPIC_PATH}"]')
    card.locator("[data-rl=view][data-view=rendered]").click()

    header = card.locator("[data-rl=header]")

    expect(header).to_be_visible()
    assert header.locator("tr").all_inner_texts() == ["project\tdemo"]
    assert (header.get_attribute("data-ls"), header.get_attribute("data-le")) == ("1", "3")
    expect(card.locator(".rl-md h1")).to_have_text("Demo epic")
    expect(card.locator(".rl-md hr")).to_have_count(0)

    card.locator("[data-rl=edit-file]").click()
    expect(page.locator("[data-rl=editor] .de-preview [data-rl=header]")).to_be_visible()


def test_page_renders_checkboxes(page, planned, server):
    open_review(page, server, planned, "files")
    card = page.locator(f'[data-rl=file][data-path="{ONE}"]')
    card.locator("[data-rl=view][data-view=rendered]").click()

    boxes = card.locator("[data-rl=checkbox]")

    expect(boxes).to_have_count(2)
    assert [(b.is_checked(), b.is_disabled(), b.get_attribute("data-line")) for b in boxes.all()] == [(True, True, "13"), (False, True, "14")]
    expect(card.locator(".rl-md")).not_to_contain_text("[x]")

    page.locator("[data-rl=tab][data-tab=tasks]").click()
    shown = open_panel(page, ONE)
    assert [b.is_disabled() for b in shown.locator("[data-rl=checkbox]").all()] == [False, False]


def test_page_shows_an_epic_with_its_tasks(page, planned, server):
    open_review(page, server, planned, "tasks")

    expect(page.locator(f'[data-rl=epic][data-path="{EPIC_PATH}"]')).to_be_visible()
    expect(page.locator("[data-rl=task-item]")).to_have_count(3)
    assert order(page) == [ONE, TWO, THREE]
    assert [pill(page, path).get_attribute("data-state") for path in (ONE, TWO, THREE)] == ["in progress", "todo", "todo"]
    expect(item(page, ONE).locator("> [data-rl=summary]")).to_contain_text("A summary of one.")
    expect(item(page, ONE).locator(".tk-text")).to_contain_text("One, first")
    expect(item(page, THREE).locator(".tk-meta")).to_contain_text("waits for Two")
    expect(item(page, ONE).locator(".tk-meta")).to_contain_text("duckdb/duckdb#1")
    expect(item(page, ONE).locator(".tk-meta")).to_contain_text("1 of 2")
    expect(page.locator("[data-rl=epic] [data-rl=header]")).to_contain_text("demo")

    shown = open_panel(page, ONE)
    expect(shown.locator("[data-rl=panel-state].on")).to_have_text("in progress")
    expect(shown).to_contain_text("owner")
    expect(shown).to_contain_text("Text of one.")

    page.locator(".tk-doc p a", has_text="Two").click()
    expect(panel(page, TWO)).to_be_visible()
    assert order(page) == [ONE, TWO, THREE]


def test_page_changes_a_state(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    ref_before = g.rev_parse(planned.root, "refs/redline/1")

    shown = open_panel(page, ONE)
    shown.locator('[data-rl=panel-state][data-state="paused"]').click()

    expect(pill(page, ONE)).to_have_attribute("data-state", "paused")
    expect(item(page, ONE).locator('[data-rl=waiting][data-waits="draft"]')).to_be_visible()
    assert g.rev_parse(planned.root, "refs/redline/1") == ref_before
    (draft,) = server.drafts(planned.name)
    assert (draft["path"], draft["text"]) == (ONE, ONE_TEXT.replace("state: in progress", "state: paused"))

    server.post_all(planned.name, 1, "comment").expect_ok()
    direct(page)
    choose_state(page, TWO, "in progress")

    expect(pill(page, TWO)).to_have_attribute("data-state", "in progress")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    (edit,) = edits_of(server, planned, TWO)
    assert edit["after"] == TWO_TEXT.replace("state: todo", "state: in progress")
    assert [line for line in edit["patch"].splitlines() if line[:1] in "+-" and line[:3] not in ("+++", F)] == ["-state: todo", "+state: in progress"]

    redline.ok(planned.worktree, "pull")

    assert (planned.worktree / TWO).read_text() == TWO_TEXT.replace("state: todo", "state: in progress")
    assert (planned.worktree / ONE).read_text() == ONE_TEXT.replace("state: in progress", "state: paused")


def test_page_adds_reorders_and_deletes_a_task(page, planned, redline, server):
    new = "plan/tasks/write-the-docs.task.md"
    open_review(page, server, planned, "tasks")
    direct(page)

    page.locator("[data-rl=add-task]").fill("Write the docs")
    page.locator("[data-rl=add-task]").press("Enter")
    dialog = page.locator("[data-rl=new-task]")
    expect(dialog.locator("[data-rl=new-path]")).to_have_value(new)
    expect(dialog).to_contain_text("- [Write the docs](tasks/write-the-docs.task.md)")
    dialog.locator("[data-rl=new-confirm]").click()

    expect(page.locator("[data-rl=task-item]")).to_have_count(4)
    assert order(page) == [ONE, TWO, THREE, new]
    expect(pill(page, new)).to_have_attribute("data-state", "todo")
    (added,) = edits_of(server, planned, new)
    assert (added["change"], added["after"]) == ("add", f"{F}\nstate: todo\n{F}\n\n# Write the docs\n")
    (listed,) = edits_of(server, planned, EPIC_PATH)
    assert listed["after"] == EPIC + "- [Write the docs](tasks/write-the-docs.task.md)\n"

    item(page, new).hover()
    item(page, new).locator("[data-rl=move-up]").click()
    expect(page.locator("[data-rl=task-item]").nth(2)).to_have_attribute("data-task", new)
    page.drag_and_drop(f'[data-rl=task-item][data-task="{THREE}"] .tk-grip', f'[data-rl=task-item][data-task="{TWO}"]')
    expect(page.locator("[data-rl=task-item]").nth(1)).to_have_attribute("data-task", THREE)
    assert order(page) == [ONE, THREE, TWO, new]
    expect(item(page, ONE).locator("[data-rl=move-up]")).to_be_disabled()

    open_panel(page, TWO).locator("[data-rl=task-delete]").click()
    page.locator("[data-rl=delete-task] [data-rl=delete-confirm]").click()

    expect(page.locator("[data-rl=task-item]")).to_have_count(3)
    assert order(page) == [ONE, THREE, new]
    expect(page.locator("[data-rl=task-panel]")).to_have_count(0)
    (listed,) = edits_of(server, planned, EPIC_PATH)
    (removed,) = edits_of(server, planned, TWO)
    assert removed["change"] == "remove"
    assert len(edits_of(server, planned, EPIC_PATH, "withdrawn")) == 3

    pulled = redline(planned.worktree, "pull")

    assert pulled.status == 0, pulled.err
    assert not (planned.worktree / TWO).exists()
    assert (planned.worktree / new).read_text() == added["after"]
    assert g.staged_paths(planned.worktree) == [EPIC_PATH, TWO, new]
    assert (planned.worktree / EPIC_PATH).read_text() == listed["after"]
    assert [line for line in listed["after"].splitlines() if line.startswith("- [")] == [
        "- [One](tasks/one.task.md), first",
        "- [Three](tasks/three.task.md)",
        "- [Write the docs](tasks/write-the-docs.task.md)",
    ]
    assert "A summary of one." in listed["after"]


def test_page_edits_a_summary_and_ticks_a_box(page, planned, server):
    open_review(page, server, planned, "tasks")

    item(page, TWO).hover()
    item(page, TWO).locator("[data-rl=edit-summary]").click()
    page.locator("[data-rl=summary-text]").fill("A **bold** summary.\n\n- a point")
    expect(page.locator("#tk-preview strong")).to_have_text("bold")
    page.locator("[data-rl=summary-save]").click()

    expect(item(page, TWO).locator("> [data-rl=summary] strong")).to_have_text("bold")
    item(page, ONE).locator("> [data-rl=summary] [data-rl=checkbox]").check()
    ticked = "- [x] a box in the summary"
    (draft,) = until(lambda: [d for d in server.drafts(planned.name) if ticked in d["text"]])
    expect(item(page, ONE).locator("> [data-rl=summary] [data-rl=checkbox]")).to_be_checked()
    assert draft["path"] == EPIC_PATH
    assert draft["text"] == EPIC.replace("- [ ] a box in the summary", "- [x] a box in the summary").replace(
        "- [Two](tasks/two.task.md)\n", "- [Two](tasks/two.task.md)\n\n  A **bold** summary.\n\n  - a point\n"
    )

    item(page, TWO).hover()
    item(page, TWO).locator("[data-rl=edit-summary]").click()
    expect(page.locator("[data-rl=summary-text]")).to_have_value("A **bold** summary.\n\n- a point")
    page.locator("[data-rl=summary-text]").fill("")
    page.locator("[data-rl=summary-save]").click()
    expect(item(page, TWO).locator("> [data-rl=summary]")).to_be_empty()

    shown = open_panel(page, ONE)
    shown.locator("[data-rl=checkbox]").nth(1).check()
    expect(item(page, ONE).locator(".tk-meta")).to_contain_text("2 of 2")
    drafts = {d["path"]: d["text"] for d in server.drafts(planned.name)}
    assert drafts == {EPIC_PATH: EPIC.replace("- [ ] a box in the summary", "- [x] a box in the summary"), ONE: ONE_TEXT.replace("- [ ] an open box", "- [x] an open box")}


def test_page_sets_relations_and_pull_requests(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    shown = open_panel(page, TWO)

    shown.locator("[data-rl=wait-add]").click()
    page.locator("[data-rl=wait-find]").fill("thr")
    expect(page.locator(f'[data-rl=wait-choice][data-path="{ONE}"]')).to_be_hidden()
    page.locator("[data-rl=wait-find]").press("Enter")

    expect(shown.locator(f'[data-rl=wait-remove][data-path="{THREE}"]')).to_be_visible()
    expect(shown.locator("[data-rl=task-problem]")).to_contain_text("it waits for itself through the tasks it waits for")
    shown.locator("[data-rl=pr-input]").fill("not a pull request")
    shown.locator("[data-rl=pr-input]").press("Enter")
    expect(page.locator("#toast")).to_contain_text("owner/repo#N")
    shown.locator("[data-rl=pr-input]").fill("duckdb/duckdb#77")
    shown.locator("[data-rl=pr-input]").press("Enter")
    expect(shown.locator('[data-rl=pr-remove][data-pr="duckdb/duckdb#77"]')).to_be_visible()
    (edit,) = edits_of(server, planned, TWO)
    assert edit["after"] == TWO_TEXT.replace("state: todo\n", "state: todo\nwaits-for:\n  - three.task.md\npull-requests:\n  - duckdb/duckdb#77\n")

    shown.locator(f'[data-rl=wait-remove][data-path="{THREE}"]').click()
    expect(shown.locator("[data-rl=wait-remove]")).to_have_count(0)
    expect(shown.locator("[data-rl=task-problem]")).to_have_count(0)
    shown.locator('[data-rl=pr-remove][data-pr="duckdb/duckdb#77"]').click()
    expect(shown.locator("[data-rl=pr-remove]")).to_have_count(0)
    (edit,) = edits_of(server, planned, TWO)
    assert edit["after"] == TWO_TEXT.replace("state: todo\n", "state: todo\nwaits-for: []\npull-requests: []\n")

    redline.ok(planned.worktree, "pull")
    assert redline(planned.worktree, "check", "plan").status == 0


def test_page_creates_an_epic_on_an_empty_branch(page, repo, redline, server, note, tmp_path):
    empty = g.add_worktree(repo.root, tmp_path / "empty", "empty")
    redline.ok(empty, "open", note(g.DESCRIPTION))
    page.goto(server.url(f"/r/{repo.name}/1"))
    page.locator("[data-rl=tab][data-tab=tasks]").click()
    direct(page)

    expect(page.locator("[data-rl=no-epic]")).to_be_visible()
    page.locator("[data-rl=new-epic-open]").first.click()
    dialog = page.locator("[data-rl=new-epic]")
    expect(dialog.locator("[data-rl=new-confirm]")).to_be_disabled()
    dialog.locator("[data-rl=new-path]").fill("plan/first.epic.md")
    dialog.locator("[data-rl=new-title]").fill("The first plan")
    dialog.locator("[data-rl=new-project]").fill("Not A Project")
    expect(dialog.locator("[data-rl=new-confirm]")).to_be_disabled()
    dialog.locator("[data-rl=new-project]").fill("first-plan")
    dialog.locator("[data-rl=new-confirm]").click()

    expect(page.locator('[data-rl=epic][data-path="plan/first.epic.md"]')).to_be_visible()
    expect(page.locator("[data-rl=epic] h1")).to_have_text("The first plan")
    page.locator("[data-rl=add-task]").fill("Start here")
    page.locator("[data-rl=add-task]").press("Enter")
    expect(page.locator("[data-rl=new-task] [data-rl=new-path]")).to_have_value("plan/start-here.task.md")
    page.locator("[data-rl=new-task] [data-rl=new-confirm]").click()
    expect(page.locator("[data-rl=task-item]")).to_have_count(1)

    pulled = redline(empty, "pull")

    assert pulled.status == 0, pulled.err
    assert (empty / "plan" / "first.epic.md").read_text() == f"{F}\nproject: first-plan\n{F}\n\n# The first plan\n\n- [Start here](start-here.task.md)\n"
    assert (empty / "plan" / "start-here.task.md").read_text() == f"{F}\nstate: todo\n{F}\n\n# Start here\n"
    assert redline(empty, "check").status == 0


def test_page_shows_header_problems(page, repo, redline, server, note):
    files = FILES | {
        EPIC_PATH: EPIC + "- [Four](tasks/four.task.md)\n",
        ONE: f"{F}\nstate: todo\nreview:\n  number: 3\n{F}\n\n# One\n",
        TWO: TWO_TEXT.replace("state: todo", "state: on hold"),
    }
    g.commit_files(repo.worktree, files, "Add a plan with problems")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    open_review(page, server, repo, "tasks")
    direct(page)

    assert [pill(page, path).inner_text().strip() for path in (ONE, TWO, "plan/tasks/four.task.md")] == ["header", "on hold?", "no file"]
    expect(page.locator("[data-rl=epic] [data-rl=task-problem]")).to_contain_text("the task file plan/tasks/four.task.md does not exist")
    shown = open_panel(page, ONE)
    expect(shown.locator("[data-rl=task-problem]")).to_contain_text("Line 4: an indented line that is no list item.")
    expect(shown.locator("[data-rl=panel-state]")).to_have_count(0)
    expect(shown.locator("[data-rl=task-edit]")).to_be_visible()

    choose_state(page, TWO, "paused")

    expect(pill(page, TWO)).to_have_attribute("data-state", "paused")
    (edit,) = edits_of(server, repo, TWO)
    assert edit["after"] == TWO_TEXT.replace("state: todo", "state: paused")

    page.locator("[data-rl=tab][data-tab=files]").click()
    card = page.locator(f'[data-rl=file][data-path="{ONE}"]')
    card.locator("[data-rl=view][data-view=rendered]").click()
    expect(card.locator("[data-rl=header-problem]")).to_contain_text("Line 4: an indented line that is no list item.")
    expect(card.locator("[data-rl=header-problem] pre")).to_contain_text("number: 3")


def test_finished_review_shows_tasks_without_controls(page, planned, server):
    server.merge(planned.name).expect_ok()
    open_review(page, server, planned, "tasks")

    expect(page.locator("[data-rl=task-item]")).to_have_count(3)
    expect(page.locator("button[data-rl=state]")).to_have_count(0)
    expect(page.locator("[data-rl=add-task], [data-rl=edit-summary], [data-rl=move-up], [data-rl=new-epic-open]")).to_have_count(0)
    expect(item(page, ONE).locator("> [data-rl=summary] [data-rl=checkbox]")).to_be_disabled()
    shown = open_panel(page, ONE)
    expect(shown.locator("[data-rl=panel-state]").first).to_be_disabled()
    expect(shown.locator("[data-rl=task-edit], [data-rl=task-delete], [data-rl=wait-add], [data-rl=pr-input]")).to_have_count(0)


def test_page_stacks_changes_of_one_file_into_one_edit(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    shown = open_panel(page, ONE)

    shown.locator('[data-rl=panel-state][data-state="complete"]').click()
    expect(pill(page, ONE)).to_have_attribute("data-state", "complete")
    shown.locator("[data-rl=pr-input]").fill("duckdb/duckdb#2")
    shown.locator("[data-rl=pr-input]").press("Enter")
    expect(shown.locator('[data-rl=pr-remove][data-pr="duckdb/duckdb#2"]')).to_be_visible()
    shown.locator("[data-rl=checkbox]").nth(1).check()
    expect(item(page, ONE).locator(".tk-meta")).to_contain_text("2 of 2")

    final = ONE_TEXT.replace("state: in progress", "state: complete").replace("  - duckdb/duckdb#1\n", "  - duckdb/duckdb#1\n  - duckdb/duckdb#2\n").replace("- [ ] an open box", "- [x] an open box")
    (edit,) = edits_of(server, planned, ONE)
    replaced = edits_of(server, planned, ONE, "withdrawn")
    assert edit["after"] == final
    assert len(replaced) == 2 and all("replacedBy" in e for e in replaced)

    pulled = redline(planned.worktree, "pull")

    assert pulled.status == 0, pulled.err
    assert (planned.worktree / ONE).read_text() == final


def test_page_undo_drops_the_draft(page, planned, server):
    open_review(page, server, planned, "tasks")

    choose_state(page, TWO, "paused")
    expect(pill(page, TWO)).to_have_attribute("data-state", "paused")
    assert len(server.drafts(planned.name)) == 1
    choose_state(page, TWO, "todo")
    expect(pill(page, TWO)).to_have_attribute("data-state", "todo")
    expect(item(page, TWO).locator("[data-rl=waiting]")).to_have_count(0)
    assert server.drafts(planned.name) == []

    direct(page)
    choose_state(page, TWO, "paused")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    choose_state(page, TWO, "todo")

    expect(pill(page, TWO)).to_have_attribute("data-state", "todo")
    expect(item(page, TWO).locator("[data-rl=waiting]")).to_have_count(0)
    assert edits_of(server, planned, TWO) == []
    assert len(edits_of(server, planned, TWO, "withdrawn")) == 1

    choose_state(page, TWO, "complete")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    page.locator("[data-rl=mode] [data-mode=scratch]").click()
    choose_state(page, TWO, "todo")

    expect(pill(page, TWO)).to_have_attribute("data-state", "todo")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="draft"]')).to_be_visible()
    assert [d["kind"] for d in server.drafts(planned.name)] == ["withdraw"]
    assert len(edits_of(server, planned, TWO)) == 1


def test_page_shows_waiting_changes_on_the_tab(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    direct(page)

    choose_state(page, TWO, "complete")

    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    expect(item(page, THREE).locator(".tk-meta .tk-m.done")).to_contain_text("waits for Two")
    expect(page.locator(f'[data-rl=epic][data-path="{EPIC_PATH}"] > header [data-rl=waiting]')).to_have_count(0)

    redline.ok(planned.worktree, "pull")
    g.commit_staged(planned.worktree, "[Evert] Complete two")

    expect(item(page, TWO).locator("[data-rl=waiting]")).to_have_count(0)
    expect(pill(page, TWO)).to_have_attribute("data-state", "complete")


def test_page_builds_on_the_head_when_an_edit_is_not_current(page, planned, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    choose_state(page, TWO, "paused")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    (first,) = edits_of(server, planned, TWO)

    by_the_agent = TWO_TEXT + "\nA line the agent added.\n"
    g.commit_files(planned.worktree, {TWO: by_the_agent}, "Add a line to two")

    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="earlier"]')).to_be_visible()
    expect(pill(page, TWO)).to_have_attribute("data-state", "todo")

    choose_state(page, TWO, "complete")

    pending = until(lambda: len(found := edits_of(server, planned, TWO)) == 2 and found)
    expect(pill(page, TWO)).to_have_attribute("data-state", "todo")
    assert [e["id"] for e in pending if e["id"] == first["id"]] == [first["id"]]
    (second,) = [e for e in pending if e["id"] != first["id"]]
    assert second["after"] == by_the_agent.replace("state: todo", "state: complete")
    assert "replacedBy" not in first


def pump(page, check, timeout: float = 10):
    """Waits as until does, while the page's requests keep running, for tests that hold one of them."""
    waited = 0.0
    while not (value := check()):
        if waited > timeout:
            raise AssertionError(f"not true within {timeout} seconds")
        page.wait_for_timeout(100)
        waited += 0.1
    return value


def hold(page, pattern: str):
    """Holds the page's requests that match the pattern until the function it answers is called."""
    held: list = []
    free: list = []

    def handle(route):
        if free:
            route.continue_()
        else:
            held.append(route)

    def release():
        free.append(True)
        for route in held:
            route.continue_()

    page.route(pattern, handle)
    return held, release


def test_tasks_view_reads_plain_files_only(planned, redline, server):
    (planned.worktree / "plan" / "link.task.md").symlink_to("tasks/one.task.md")
    g.git(planned.worktree, "add", "plan/link.task.md")
    g.commit_staged(planned.worktree, "Add a link to a task")

    assert {f["path"] for f in server.get(f"/api/reviews/{planned.name}/1/tasks").json["files"]} == set(FILES)

    g.detach(planned.worktree)
    g.delete_branch(planned.root, "feature")

    assert server.get(f"/api/reviews/{planned.name}/1/tasks").json == {"head": None, "files": []}


def test_page_file_editor_builds_on_a_pending_edit(page, repo, redline, server, note):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    open_review(page, server, repo, "files")
    direct(page)
    card = page.locator('[data-rl=file][data-path="doc.md"]')
    first = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
    both = first.replace("in its own worktree.", "in a worktree of its own.")

    card.locator("[data-rl=edit-file]").click()
    page.locator("[data-rl=editor] textarea").fill(first)
    page.locator("[data-rl=editor-save]").click()
    (one,) = pump(page, lambda: edits_of(server, repo, "doc.md"))

    card.locator("[data-rl=edit-file]").click()
    expect(page.locator("[data-rl=editor] textarea")).to_have_value(first)
    page.locator("[data-rl=editor] textarea").fill(both)
    page.locator("[data-rl=editor-save]").click()
    (two,) = pump(page, lambda: [e for e in edits_of(server, repo, "doc.md") if e["id"] != one["id"]])

    assert two["after"] == both
    (replaced,) = edits_of(server, repo, "doc.md", "withdrawn")
    assert (replaced["id"], replaced["replacedBy"]) == (one["id"], two["id"])

    card.locator("[data-rl=edit-file]").click()
    expect(page.locator("[data-rl=editor] textarea")).to_have_value(both)
    page.locator("[data-rl=editor] textarea").fill(g.DOC_ON_BRANCH)
    page.locator("[data-rl=editor-save]").click()
    pump(page, lambda: not edits_of(server, repo, "doc.md"))

    assert len(edits_of(server, repo, "doc.md", "withdrawn")) == 2
    assert server.drafts(repo.name) == []


def test_page_renders_a_header_only_where_a_file_has_one(page, repo, redline, server, note):
    ruled = f"{F}\n\nA file that opens with a rule.\n\n{F}\n\nAnd holds another.\n"
    unclosed = f"{F}\nstate: todo\n\n# Unclosed\n"
    windows = TWO_TEXT.replace("\n", "\r\n")
    g.commit_files(repo.worktree, {"ruled.md": ruled, "plan/unclosed.task.md": unclosed, "plan/plain.md": TWO_TEXT}, "Add files that open with three hyphens")
    (repo.worktree / "plan" / "windows.task.md").write_bytes(windows.encode())
    g.git(repo.worktree, "add", "plan/windows.task.md")
    g.commit_staged(repo.worktree, "Add a task with Windows line endings")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    head = g.head(repo.worktree)
    server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(1, 1), commit=head, body=f"{F}\nstate: todo\n{F}\n\nA comment that looks like a header.")
    open_review(page, server, repo, "files")

    def rendered(path: str):
        card = page.locator(f'[data-rl=file][data-path="{path}"]')
        card.locator("[data-rl=view][data-view=rendered]").click()
        return card.locator(".ren-inner .rl-md").first

    expect(rendered("ruled.md").locator("hr")).to_have_count(2)
    expect(rendered("ruled.md").locator("[data-rl=header], [data-rl=header-problem]")).to_have_count(0)
    expect(rendered("plan/plain.md").locator("[data-rl=header]")).to_contain_text("todo")
    expect(rendered("plan/unclosed.task.md").locator("[data-rl=header-problem]")).to_contain_text("Line 1: the header that opens here is never closed")
    expect(rendered("plan/unclosed.task.md").locator("h1")).to_have_text("Unclosed")
    expect(rendered("plan/windows.task.md").locator("[data-rl=header]")).to_have_count(0)
    expect(rendered("plan/windows.task.md").locator("[data-rl=header-problem]")).to_contain_text("Line 1: the file has Windows line endings")
    expect(page.locator("[data-rl=thread] [data-rl=header], [data-rl=thread] [data-rl=header-problem]")).to_have_count(0)

    page.locator("[data-rl=tab][data-tab=tasks]").click()
    page.locator('[data-act=task-open][data-path="plan/windows.task.md"]').click()
    expect(panel(page, "plan/windows.task.md").locator("[data-rl=task-problem]")).to_contain_text("Windows line endings")


def test_page_lists_several_epics(page, planned, server):
    other = "plan/other.epic.md"
    g.commit_files(planned.worktree, {other: "# The other epic\n\n- [Three](tasks/three.task.md)\n"}, "Add a second epic")
    open_review(page, server, planned, "tasks")

    expect(page.locator("[data-rl=epic-choice]")).to_have_count(2)
    expect(page.locator(f'[data-rl=epic][data-path="{EPIC_PATH}"]')).to_be_visible()
    page.locator(f'[data-rl=epic-choice][data-path="{other}"]').click()

    expect(page.locator(f'[data-rl=epic][data-path="{other}"]')).to_be_visible()
    assert order(page) == [THREE]
    expect(page.locator(".tk-others")).to_contain_text("One")


def test_page_changes_a_draft_in_direct_mode(page, planned, server):
    open_review(page, server, planned, "tasks")
    shown = open_panel(page, ONE)
    shown.locator("[data-rl=checkbox]").nth(1).check()
    expect(item(page, ONE).locator(".tk-meta")).to_contain_text("2 of 2")
    ref_before = g.rev_parse(planned.root, "refs/redline/1")

    direct(page)
    shown.locator('[data-rl=panel-state][data-state="complete"]').click()

    expect(pill(page, ONE)).to_have_attribute("data-state", "complete")
    (draft,) = server.drafts(planned.name)
    assert draft["text"] == ONE_TEXT.replace("- [ ] an open box", "- [x] an open box").replace("state: in progress", "state: complete")
    assert edits_of(server, planned, ONE) == []
    assert g.rev_parse(planned.root, "refs/redline/1") == ref_before


def test_page_reads_the_task_files_again_after_a_failed_read(page, planned, server):
    failed = []

    def fail_once(route):
        if failed:
            route.continue_()
        else:
            failed.append(route)
            route.fulfill(status=500, body='{"error": "the read failed"}', content_type="application/json")

    page.route("**/api/reviews/*/1/tasks", fail_once)
    open_review(page, server, planned, "tasks")

    expect(page.locator("[data-rl=tasks-unread]")).to_contain_text("the read failed")
    expect(page.locator("[data-rl=new-epic-open], [data-rl=no-epic]")).to_have_count(0)
    expect(page.locator("[data-rl=task-item]")).to_have_count(3)
    expect(page.locator("[data-rl=tasks-unread]")).to_have_count(0)


def test_page_keeps_a_dialog_until_its_change_lands(page, planned, server):
    g.commit_files(planned.worktree, {"plan/blocker": "a file where a folder would go\n"}, "Add a file")
    open_review(page, server, planned, "tasks")

    page.locator("[data-rl=add-task]").fill("Under a file")
    page.locator("[data-rl=add-task]").press("Enter")
    dialog = page.locator("[data-rl=new-task]")
    dialog.locator("[data-rl=new-path]").fill("plan/blocker/under.task.md")
    dialog.locator("[data-rl=new-confirm]").click()

    expect(dialog.locator("[data-rl=dialog-error]")).to_contain_text("plan/blocker is a file")
    expect(dialog.locator("[data-rl=new-title]")).to_have_value("Under a file")
    assert server.drafts(planned.name) == []

    dialog.locator("[data-rl=new-path]").fill("plan/tasks/a#b.task.md")
    expect(dialog.locator("[data-rl=new-confirm]")).to_be_disabled()
    dialog.locator("[data-rl=new-path]").fill("plan/tasks/under.task.md")
    dialog.locator("[data-rl=new-title]").press("Enter")
    dialog.locator("[data-rl=new-title]").press("Enter")

    expect(dialog).to_have_count(0)
    expect(page.locator("[data-rl=task-item]")).to_have_count(4)
    assert sorted(d["path"] for d in server.drafts(planned.name)) == [EPIC_PATH, "plan/tasks/under.task.md"]


@pytest.mark.parametrize("mode", ["scratch", "direct"])
def test_page_builds_each_change_in_its_turn(page, planned, server, mode):
    open_review(page, server, planned, "tasks")
    page.locator(f"[data-rl=mode] [data-mode={mode}]").click()
    shown = open_panel(page, ONE)
    held, release = hold(page, "**/api/reviews/*/1/actions")

    shown.locator('[data-rl=panel-state][data-state="paused"]').click()
    pump(page, lambda: held)
    shown.locator("[data-rl=checkbox]").nth(1).check()
    page.wait_for_timeout(300)
    release()

    both = ONE_TEXT.replace("state: in progress", "state: paused").replace("- [ ] an open box", "- [x] an open box")
    if mode == "scratch":
        pump(page, lambda: [d for d in server.drafts(planned.name) if d["text"] == both])
        assert len(server.drafts(planned.name)) == 1
    else:
        pump(page, lambda: [e for e in edits_of(server, planned, ONE) if e["after"] == both])
        assert len(edits_of(server, planned, ONE)) == 1
    expect(item(page, ONE).locator('[data-rl=waiting][data-waits="earlier"]')).to_have_count(0)


def test_page_builds_a_change_on_the_head_it_names(page, planned, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    held, release = hold(page, "**/api/reviews/*/1/tasks")
    by_the_agent = TWO_TEXT + "\nA line the agent added.\n"
    head = g.commit_files(planned.worktree, {TWO: by_the_agent}, "Add a line to two")
    pump(page, lambda: held)

    choose_state(page, TWO, "complete")
    page.wait_for_timeout(300)
    release()

    (edit,) = pump(page, lambda: edits_of(server, planned, TWO))
    assert (edit["commit"], edit["after"]) == (head, by_the_agent.replace("state: todo", "state: complete"))


def test_page_deletes_every_item_of_a_task(page, repo, redline, server, note):
    epic = "# Epic\n\n- [One](tasks/one.task.md)\n\n  - [Two](tasks/two.task.md)\n\n- [Three](tasks/three.task.md)\n- [One again](tasks/one.task.md)\n"
    g.commit_files(repo.worktree, FILES | {EPIC_PATH: epic}, "Add an epic that lists a task twice")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    open_review(page, server, repo, "tasks")
    direct(page)

    open_panel(page, ONE).locator("[data-rl=task-delete]").click()
    expect(page.locator("[data-rl=delete-task] [data-rl=delete-nested]")).to_contain_text("Two")
    page.locator("[data-rl=delete-task] [data-rl=delete-confirm]").click()

    expect(page.locator("[data-rl=task-item]")).to_have_count(1)
    (listed,) = edits_of(server, repo, EPIC_PATH)
    assert listed["after"] == "# Epic\n\n- [Three](tasks/three.task.md)\n"
    expect(page.locator(".tk-others")).to_contain_text("Two")


def test_page_marks_an_edit_that_was_pulled_and_not_committed(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    choose_state(page, TWO, "complete")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()

    redline.ok(planned.worktree, "pull")

    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="commit"]')).to_be_visible()
    expect(pill(page, TWO)).to_have_attribute("data-state", "complete")

    g.commit_staged(planned.worktree, "[Evert] Complete two")

    expect(item(page, TWO).locator("[data-rl=waiting]")).to_have_count(0)
    expect(pill(page, TWO)).to_have_attribute("data-state", "complete")


def test_page_keeps_the_wait_search_across_a_redraw(page, planned, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    shown = open_panel(page, TWO)
    shown.locator("[data-rl=wait-add]").click()
    page.locator("[data-rl=wait-find]").fill("thr")
    expect(page.locator(f'[data-rl=wait-choice][data-path="{ONE}"]')).to_be_hidden()

    head = g.commit_files(planned.worktree, {"plan/other.md": "x\n"}, "A commit that redraws the page")
    page.wait_for_function("(head) => document.querySelector('[data-rl=commit-list], [data-rl=tab]') && fetch(location.pathname.replace('/r/', '/api/reviews/') + '/version').then((r) => r.json()).then((v) => v.head === head)", arg=head)
    page.wait_for_timeout(4000)

    expect(page.locator("[data-rl=wait-find]")).to_have_value("thr")
    expect(page.locator(f'[data-rl=wait-choice][data-path="{ONE}"]')).to_be_hidden()
    page.locator("[data-rl=wait-find]").press("Enter")
    (edit,) = pump(page, lambda: edits_of(server, planned, TWO))
    assert "  - three.task.md" in edit["after"]


def test_closed_review_shows_its_tasks_without_controls_also_once_its_branch_is_gone(page, planned, redline, server):
    controls = page.locator("button[data-rl=state], [data-rl=add-task], [data-rl=new-epic-open]")
    server.close(planned.name).expect_ok()
    open_review(page, server, planned, "tasks")

    expect(page.locator("[data-rl=task-item]")).to_have_count(3)
    expect(controls).to_have_count(0)

    g.detach(planned.worktree)
    g.delete_branch(planned.root, "feature")
    page.reload()
    page.locator("[data-rl=tab][data-tab=tasks]").click()

    expect(page.locator("[data-rl=task-item]")).to_have_count(3)
    expect(controls).to_have_count(0)


def test_open_review_whose_branch_is_gone_says_so_and_shows_no_controls(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    expect(page.locator("[data-rl=task-item]")).to_have_count(3)

    g.detach(planned.worktree)
    g.delete_branch(planned.root, "feature")
    page.reload()
    page.locator("[data-rl=tab][data-tab=tasks]").click()

    expect(page.locator("[data-rl=no-epic]")).to_contain_text("The branch feature is gone")
    expect(page.locator("[data-rl=new-epic-open]")).to_have_count(0)


def test_page_says_when_only_a_part_of_a_change_landed(page, planned, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    seen: list = []

    def refuse_the_second(route):
        seen.append(route)
        if len(seen) == 2:
            route.fulfill(status=409, body='{"error": "the second write was refused"}', content_type="application/json")
        else:
            route.continue_()

    page.route("**/api/reviews/*/1/actions", refuse_the_second)
    page.locator("[data-rl=add-task]").fill("Half a task")
    page.locator("[data-rl=add-task]").press("Enter")
    dialog = page.locator("[data-rl=new-task]")
    dialog.locator("[data-rl=new-confirm]").click()

    expect(dialog.locator("[data-rl=dialog-error]")).to_contain_text("Only a part of this was saved")
    expect(dialog.locator("[data-rl=dialog-error]")).to_contain_text("the second write was refused")
    expect(dialog.locator("[data-rl=new-title]")).to_have_value("Half a task")
    assert [e["change"] for e in edits_of(server, planned, "plan/tasks/half-a-task.task.md")] == ["add"]
    assert edits_of(server, planned, EPIC_PATH) == []
    expect(page.locator(".tk-others")).to_contain_text("Half a task")
    expect(dialog.locator("[data-rl=new-existing]")).to_be_visible()

    dialog.locator("[data-rl=new-confirm]").click()

    expect(dialog).to_have_count(0)
    assert order(page)[-1] == "plan/tasks/half-a-task.task.md"
    assert [e["change"] for e in edits_of(server, planned, "plan/tasks/half-a-task.task.md")] == ["add"]
    (listed,) = edits_of(server, planned, EPIC_PATH)
    assert listed["after"] == EPIC + "- [Half a task](tasks/half-a-task.task.md)\n"


def test_page_keeps_a_dialog_while_the_task_files_are_read_again(page, planned, server):
    open_review(page, server, planned, "tasks")
    item(page, TWO).hover()
    item(page, TWO).locator("[data-rl=edit-summary]").click()
    page.locator("[data-rl=summary-text]").fill("Typed and not saved yet.")
    failed = []

    def fail_once(route):
        if failed:
            route.continue_()
        else:
            failed.append(route)
            route.fulfill(status=500, body='{"error": "the read failed"}', content_type="application/json")

    page.route("**/api/reviews/*/1/tasks", fail_once)
    g.commit_files(planned.worktree, {"plan/other.md": "x\n"}, "A commit that makes the page read again")
    pump(page, lambda: failed)
    page.wait_for_timeout(4000)

    expect(page.locator("[data-rl=summary-text]")).to_have_value("Typed and not saved yet.")
    page.locator("[data-rl=summary-save]").click()
    expect(item(page, TWO).locator("> [data-rl=summary]")).to_contain_text("Typed and not saved yet.")

    item(page, THREE).hover()
    item(page, THREE).locator("[data-rl=edit-summary]").click()
    expect(page.locator("[data-rl=summary-editor]")).to_be_visible()
    server.post_all(planned.name, 1, "comment").expect_ok()
    server.close(planned.name).expect_ok()
    expect(page.locator("[data-rl=summary-editor]")).to_have_count(0)


def test_page_ticks_follow_what_came_before_them(page, planned, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    shown = open_panel(page, ONE)
    held, release = hold(page, "**/api/reviews/*/1/actions")

    shown.locator("[data-rl=pr-input]").fill("duckdb/duckdb#2")
    shown.locator("[data-rl=pr-input]").press("Enter")
    pump(page, lambda: held)
    box = shown.locator("[data-rl=checkbox]").nth(1)
    box.check()
    box.uncheck()
    box.check()
    release()

    final = ONE_TEXT.replace("  - duckdb/duckdb#1\n", "  - duckdb/duckdb#1\n  - duckdb/duckdb#2\n").replace("- [ ] an open box", "- [x] an open box")
    pump(page, lambda: [e for e in edits_of(server, planned, ONE) if e["after"] == final])
    assert len(edits_of(server, planned, ONE)) == 1


def test_page_does_not_take_back_a_change_that_waits_for_its_commit(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    choose_state(page, TWO, "paused")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    redline.ok(planned.worktree, "pull")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="commit"]')).to_be_visible()
    before = g.rev_parse(planned.root, "refs/redline/1")

    choose_state(page, TWO, "todo")

    expect(page.locator("#toast")).to_contain_text("not committed yet")
    expect(pill(page, TWO)).to_have_attribute("data-state", "paused")
    assert g.rev_parse(planned.root, "refs/redline/1") == before

    choose_state(page, TWO, "complete")

    expect(page.locator("#toast")).to_contain_text("not committed yet")
    expect(pill(page, TWO)).to_have_attribute("data-state", "paused")
    assert g.rev_parse(planned.root, "refs/redline/1") == before

    item(page, ONE).hover()
    item(page, ONE).locator("[data-rl=move-down]").click()
    until(lambda: len(edits_of(server, planned, EPIC_PATH)) == 1)

    g.git(planned.worktree, "add", TWO)
    g.commit_staged(planned.worktree, "Pause two")
    expect(item(page, TWO).locator("[data-rl=waiting]")).to_have_count(0)
    choose_state(page, TWO, "complete")

    expect(pill(page, TWO)).to_have_attribute("data-state", "complete")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    assert [e["after"] for e in edits_of(server, planned, TWO) if e["state"] == "pending"] == [TWO_TEXT.replace("state: todo", "state: complete")]


def test_page_replaces_a_draft_that_is_not_current(page, planned, server):
    open_review(page, server, planned, "tasks")
    choose_state(page, TWO, "paused")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="draft"]')).to_be_visible()
    by_the_agent = TWO_TEXT + "\nA line the agent added.\n"
    head = g.commit_files(planned.worktree, {TWO: by_the_agent}, "Add a line to two")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="earlier"]')).to_be_visible()

    choose_state(page, TWO, "complete")

    expect(pill(page, TWO)).to_have_attribute("data-state", "complete")
    (draft,) = server.drafts(planned.name)
    assert (draft["commit"], draft["text"], draft["current"]) == (head, by_the_agent.replace("state: todo", "state: complete"), True)


def test_page_names_every_task_that_waits_for_a_deleted_one(page, planned, server):
    g.commit_files(planned.worktree, {"plan/loose.task.md": f"{F}\nstate: todo\nwaits-for:\n  - tasks/two.task.md\n{F}\n\n# A loose task\n"}, "Add a task no epic lists")
    open_review(page, server, planned, "tasks")

    open_panel(page, TWO).locator("[data-rl=task-delete]").click()

    expect(page.locator("[data-rl=delete-task] .notice").first).to_contain_text("Three and A loose task wait for it")


def test_page_does_not_write_a_file_with_windows_line_endings(page, repo, redline, server, note):
    g.commit_files(repo.worktree, FILES, "Add the plan")
    (repo.worktree / EPIC_PATH).write_bytes(EPIC.replace("\n", "\r\n").encode())
    g.git(repo.worktree, "add", EPIC_PATH)
    g.commit_staged(repo.worktree, "Give the epic Windows line endings")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    open_review(page, server, repo, "tasks")

    expect(page.locator("[data-rl=task-item]")).to_have_count(3)
    item(page, TWO).hover()
    item(page, TWO).locator("[data-rl=move-up]").click()

    expect(page.locator("#toast")).to_contain_text("Windows line endings")
    assert server.drafts(repo.name) == []
    assert order(page) == [ONE, TWO, THREE]


def test_page_does_not_open_the_editor_on_a_change_that_waits_for_its_commit(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    choose_state(page, TWO, "paused")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    shown = open_panel(page, TWO)
    shown.locator("[data-rl=task-edit]").click()
    editor = page.locator("[data-rl=editor]")
    expect(editor).to_be_visible()
    editor.locator("textarea").fill(TWO_TEXT)
    redline.ok(planned.worktree, "pull")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="commit"]')).to_be_visible()
    before = g.rev_parse(planned.root, "refs/redline/1")

    page.locator("[data-rl=editor-save]").click()

    expect(page.locator("#toast")).to_contain_text("not committed yet")
    assert g.rev_parse(planned.root, "refs/redline/1") == before
    page.locator("[data-act=editor-cancel]").click()
    expect(editor).to_have_count(0)

    panel(page, TWO).locator("[data-rl=task-edit]").click()

    expect(page.locator("#toast")).to_contain_text("not committed yet")
    expect(editor).to_have_count(0)


def test_page_marks_a_draft_and_the_pending_edit_under_it(page, planned, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    choose_state(page, TWO, "paused")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    page.locator("[data-rl=mode] [data-mode=scratch]").click()

    choose_state(page, TWO, "complete")

    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="draft"]')).to_be_visible()
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    expect(pill(page, TWO)).to_have_attribute("data-state", "complete")
    assert len(edits_of(server, planned, TWO)) == 1


def test_page_keeps_a_summary_whose_task_left_the_epic(page, planned, server):
    open_review(page, server, planned, "tasks")
    item(page, TWO).hover()
    item(page, TWO).locator("[data-rl=edit-summary]").click()
    page.locator("[data-rl=summary-text]").fill("Words that must not be lost.")
    g.commit_files(planned.worktree, {EPIC_PATH: EPIC.replace("- [Two](tasks/two.task.md)\n", "")}, "Take two out of the epic")
    expect(page.locator("[data-rl=task-item]")).to_have_count(2)

    page.locator("[data-rl=summary-save]").click()

    dialog = page.locator("[data-rl=summary-editor]")
    expect(dialog.locator("[data-rl=dialog-error]")).to_contain_text("no longer a task of this epic")
    expect(dialog.locator("[data-rl=summary-text]")).to_have_value("Words that must not be lost.")
    assert server.drafts(planned.name) == []


def test_page_deletes_a_task_where_there_is_no_epic(page, repo, redline, server, note):
    windows = "plan/tasks/windows.task.md"
    g.commit_files(repo.worktree, {TWO: TWO_TEXT, THREE: THREE_TEXT}, "Add two tasks and no epic")
    (repo.worktree / windows).write_bytes(TWO_TEXT.replace("\n", "\r\n").encode())
    g.git(repo.worktree, "add", windows)
    g.commit_staged(repo.worktree, "Add a task with Windows line endings")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    open_review(page, server, repo, "tasks")

    page.locator(f'[data-act=task-open][data-path="{TWO}"]').click()
    panel(page, TWO).locator("[data-rl=task-delete]").click()
    dialog = page.locator("[data-rl=delete-task]")
    expect(dialog.locator(".notice").first).to_contain_text("Three waits for it")
    held, release = hold(page, "**/api/reviews/*/1/actions")
    dialog.locator("[data-rl=delete-confirm]").click()
    pump(page, lambda: held)
    expect(panel(page, TWO)).to_be_visible()
    release()

    expect(dialog).to_have_count(0)
    expect(panel(page, TWO)).to_have_count(0)
    page.locator(f'[data-act=task-open][data-path="{windows}"]').click()
    panel(page, windows).locator("[data-rl=task-delete]").click()
    dialog.locator("[data-rl=delete-confirm]").click()
    expect(dialog).to_have_count(0)
    assert {d["path"]: d["change"] for d in until(lambda: len(server.drafts(repo.name)) == 2 and server.drafts(repo.name))} == {TWO: "remove", windows: "remove"}


def test_page_lists_a_task_file_that_exists(page, planned, server):
    loose = "plan/loose.task.md"
    g.commit_files(planned.worktree, {loose: TWO_TEXT.replace("# Two", "# A loose task")}, "Add a task no epic lists")
    open_review(page, server, planned, "tasks")
    held, release = hold(page, "**/api/reviews/*/1/actions")

    page.locator("[data-rl=add-task]").fill("A loose task")
    page.locator("[data-rl=add-task]").press("Enter")
    dialog = page.locator("[data-rl=new-task]")
    dialog.locator("[data-rl=new-path]").fill(TWO)
    expect(dialog.locator("[data-rl=new-confirm]")).to_be_disabled()
    expect(dialog).to_contain_text("is a task of this epic already")
    dialog.locator("[data-rl=new-path]").fill(loose)
    expect(dialog.locator("[data-rl=new-existing]")).to_contain_text("exists and stays as it is")
    dialog.locator("[data-rl=new-confirm]").click()
    pump(page, lambda: held)
    expect(dialog.locator("[data-rl=new-title]")).to_have_attribute("readonly", "")
    release()

    expect(dialog).to_have_count(0)
    assert order(page) == [ONE, TWO, THREE, loose]
    (draft,) = server.drafts(planned.name)
    assert (draft["path"], draft["text"]) == (EPIC_PATH, EPIC + "- [A loose task](loose.task.md)\n")


def test_page_editor_does_not_save_over_a_change_it_has_not_seen(page, planned, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    open_panel(page, TWO).locator("[data-rl=task-edit]").click()
    area = page.locator("[data-rl=editor] textarea")
    area.fill(TWO_TEXT + "\nA line from the editor.\n")
    paused = TWO_TEXT.replace("state: todo", "state: paused")
    server.act_ok(planned.name, 1, "direct", "edit", path=TWO, commit=g.head(planned.worktree), text=paused)
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()

    page.locator("[data-rl=editor-save]").click()

    expect(page.locator("#toast")).to_contain_text("Another change of plan/tasks/two.task.md was made since this editor opened")
    expect(area).to_have_value(TWO_TEXT + "\nA line from the editor.\n")
    assert [e["after"] for e in edits_of(server, planned, TWO)] == [paused]


def test_page_reads_an_epic_with_a_carriage_return_and_does_not_write_it(page, repo, redline, server, note):
    epic = EPIC.replace("# Demo epic\n", "# Demo epic\rwith a line that ends in a carriage return\n")
    g.commit_files(repo.worktree, FILES | {EPIC_PATH: epic}, "Add an epic that holds a carriage return")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    open_review(page, server, repo, "tasks")

    assert order(page) == [ONE, TWO, THREE]
    item(page, THREE).hover()
    item(page, THREE).locator("[data-rl=move-up]").click()

    expect(page.locator("#toast")).to_contain_text("carriage returns")
    assert server.drafts(repo.name) == []
    assert order(page) == [ONE, TWO, THREE]


def test_page_keeps_a_summary_for_the_epic_it_was_written_in(page, planned, server):
    first = "plan/a.epic.md"
    g.commit_files(planned.worktree, {first: "# The first epic\n\n- [Two](tasks/two.task.md)\n\n  Two, as the first epic sees it.\n"}, "Add an epic that sorts first")
    open_review(page, server, planned, "tasks")
    page.locator(f'[data-rl=epic-choice][data-path="{first}"]').click()
    expect(page.locator(f'[data-rl=epic][data-path="{first}"]')).to_be_visible()
    item(page, TWO).hover()
    item(page, TWO).locator("[data-rl=edit-summary]").click()
    page.locator("[data-rl=summary-text]").fill("Written for the first epic.")
    g.commit_files(planned.worktree, {first: None}, "Remove the first epic")
    expect(page.locator(f'[data-rl=epic][data-path="{EPIC_PATH}"]')).to_be_visible()

    page.locator("[data-rl=summary-save]").click()

    dialog = page.locator("[data-rl=summary-editor]")
    expect(dialog.locator("[data-rl=dialog-error]")).to_contain_text("no longer a task of this epic")
    expect(dialog.locator("[data-rl=summary-text]")).to_have_value("Written for the first epic.")
    assert server.drafts(planned.name) == []


def test_page_says_why_a_draft_built_on_a_pulled_edit_is_not_posted(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    choose_state(page, TWO, "paused")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    page.locator("[data-rl=mode] [data-mode=scratch]").click()
    choose_state(page, TWO, "complete")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="draft"]')).to_be_visible()
    redline.ok(planned.worktree, "pull")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="commit"]')).to_be_visible()

    expect(pill(page, TWO)).to_have_attribute("data-state", "paused")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="earlier"]')).to_be_visible()
    posted = server.post_all(planned.name, 1, "comment")
    assert posted.status == 409 and "the branch does not hold yet" in posted.json["error"]

    g.git(planned.worktree, "add", TWO)
    g.commit_staged(planned.worktree, "[Evert] Pause two")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="commit"]')).to_have_count(0)
    choose_state(page, TWO, "complete")

    expect(pill(page, TWO)).to_have_attribute("data-state", "complete")
    (draft,) = server.drafts(planned.name)
    assert (draft["commit"], draft["text"], draft.get("replaces")) == (g.head(planned.worktree), TWO_TEXT.replace("state: todo", "state: complete"), None)
    server.post_all(planned.name, 1, "comment").expect_ok()


def test_page_posts_a_draft_built_on_a_pulled_edit_once_it_is_committed(page, planned, redline, server):
    open_review(page, server, planned, "tasks")
    direct(page)
    choose_state(page, TWO, "paused")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="pull"]')).to_be_visible()
    page.locator("[data-rl=mode] [data-mode=scratch]").click()
    choose_state(page, TWO, "complete")
    until(lambda: [d for d in server.drafts(planned.name) if d["kind"] == "edit"])
    redline.ok(planned.worktree, "pull")
    g.git(planned.worktree, "add", TWO)
    g.commit_staged(planned.worktree, "[Evert] Pause two")
    expect(item(page, TWO).locator('[data-rl=waiting][data-waits="commit"]')).to_have_count(0)

    posted = server.post_all(planned.name, 1, "comment")

    assert posted.ok, posted.body
    redline.ok(planned.worktree, "pull")
    assert (planned.worktree / TWO).read_text() == TWO_TEXT.replace("state: todo", "state: complete")


def test_page_says_why_it_adds_no_task_to_an_epic_with_a_carriage_return(page, repo, redline, server, note):
    epic = EPIC.replace("# Demo epic\n", "# Demo epic\rwith a line that ends in a carriage return\n")
    g.commit_files(repo.worktree, FILES | {EPIC_PATH: epic}, "Add an epic that holds a carriage return")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    open_review(page, server, repo, "tasks")

    page.locator("[data-rl=add-task]").fill("One more")
    page.locator("[data-rl=add-task]").press("Enter")
    dialog = page.locator("[data-rl=new-task]")
    expect(dialog).to_contain_text("carriage returns")
    expect(dialog.locator("[data-rl=new-confirm]")).to_be_disabled()
    page.keyboard.press("Escape")
    item(page, TWO).hover()
    item(page, TWO).locator("[data-rl=edit-summary]").click()
    page.locator("[data-rl=summary-text]").fill("A summary.")
    page.locator("[data-rl=summary-save]").click()

    expect(page.locator("[data-rl=summary-editor] [data-rl=dialog-error]")).to_contain_text("carriage returns")
    assert server.drafts(repo.name) == []


def test_page_says_when_a_task_to_delete_is_gone_already(page, planned, server):
    open_review(page, server, planned, "tasks")
    open_panel(page, TWO).locator("[data-rl=task-delete]").click()
    dialog = page.locator("[data-rl=delete-task]")
    expect(dialog).to_be_visible()
    g.commit_files(planned.worktree, {TWO: None, EPIC_PATH: EPIC.replace("- [Two](tasks/two.task.md)\n", "")}, "Remove two")
    expect(page.locator("[data-rl=task-item]")).to_have_count(2)

    dialog.locator("[data-rl=delete-confirm]").click()

    expect(dialog.locator("[data-rl=dialog-error]")).to_contain_text("is gone from the branch already")
    assert server.drafts(planned.name) == []


def test_page_editor_does_not_save_over_a_draft_that_changed_under_it(page, planned, server):
    open_review(page, server, planned, "tasks")
    choose_state(page, TWO, "paused")
    (draft,) = until(lambda: server.drafts(planned.name))
    open_panel(page, TWO).locator("[data-rl=task-edit]").click()
    area = page.locator("[data-rl=editor] textarea")
    expect(area).to_have_value(draft["text"])
    area.fill(draft["text"] + "\nFrom this editor.\n")
    elsewhere = TWO_TEXT.replace("state: todo", "state: complete")
    server.put(f"/api/reviews/{planned.name}/1/drafts/{draft['id']}", {"kind": "edit", "path": TWO, "commit": draft["commit"], "text": elsewhere}).expect_ok()
    expect(pill(page, TWO)).to_have_attribute("data-state", "complete")

    page.locator("[data-rl=editor-save]").click()

    expect(page.locator("#toast")).to_contain_text("Another change of plan/tasks/two.task.md was made since this editor opened")
    assert [d["text"] for d in server.drafts(planned.name)] == [elsewhere]
