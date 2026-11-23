"""The page's tasks.js: the text each change on the Tasks tab writes, and the changes it lays over the head."""

import pytest
from playwright.sync_api import sync_playwright

import gitfixtures as g
import taskcases as cases

F = cases.F
E = "plan/e.epic.md"


@pytest.fixture
def run(repo, redline, server, note):
    """Runs a function of the page's RedlineTasks, as T, on arguments, in a page of a review."""
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(server.url(f"/r/{repo.name}/1"))
            page.wait_for_function("() => window.RedlineTasks")
            yield lambda body, *args: page.evaluate(f"(args) => {{ const T = window.RedlineTasks; const epic = (text) => T.readEpic(new Map([['{E}', text]]), '{E}'); {body} }}", list(args))
            assert errors == []
        finally:
            browser.close()


def links(*names: str, sep: str = "\n") -> str:
    return sep.join(f"- [{n}](t/{n}.task.md)" for n in names) + "\n"


TIGHT = "# Epic\n\n" + links("a", "b", "c") + "\nAfter.\n"
LOOSE = "# Epic\n\n- [a](t/a.task.md)\n\n  About a.\n\n- [b](t/b.task.md)\n\n  About b,\n  on two lines.\n\n- [c](t/c.task.md)\n\nAfter.\n"
MOVE = "const [text, task, before] = args; return T.moveItem(epic(text), 'plan/t/' + task + '.task.md', before && 'plan/t/' + before + '.task.md');"


def test_a_task_item_moves_with_its_summary(run):
    assert run(MOVE, TIGHT, "c", "a") == "# Epic\n\n" + links("c", "a", "b") + "\nAfter.\n"
    assert run(MOVE, TIGHT, "a", None) == "# Epic\n\n" + links("b", "c", "a") + "\nAfter.\n"
    assert run(MOVE, TIGHT, "a", "c") == "# Epic\n\n" + links("b", "a", "c") + "\nAfter.\n"
    assert run(MOVE, TIGHT, "c", None) is None
    assert run(MOVE, TIGHT, "a", "a") is None
    assert run(MOVE, TIGHT, "a", "b") is None
    assert run(MOVE, LOOSE, "c", "a") == "# Epic\n\n- [c](t/c.task.md)\n\n- [a](t/a.task.md)\n\n  About a.\n\n- [b](t/b.task.md)\n\n  About b,\n  on two lines.\n\nAfter.\n"
    assert run(MOVE, LOOSE, "a", None) == "# Epic\n\n- [b](t/b.task.md)\n\n  About b,\n  on two lines.\n\n- [c](t/c.task.md)\n\n- [a](t/a.task.md)\n\n  About a.\n\nAfter.\n"
    assert run(MOVE, LOOSE, "b", "a") == "# Epic\n\n- [b](t/b.task.md)\n\n  About b,\n  on two lines.\n\n- [a](t/a.task.md)\n\n  About a.\n\n- [c](t/c.task.md)\n\nAfter.\n"


def test_a_task_item_moves_only_within_its_list(run):
    nested = "- [a](t/a.task.md)\n\n  - [n1](t/n1.task.md)\n  - [n2](t/n2.task.md)\n\n- [b](t/b.task.md)\n\nText between.\n\n- [c](t/c.task.md)\n"
    groups = "const e = epic(args[0]); return e.items.map((it) => T.siblings(e, it.path).map((s) => T.nameOf(s.path).split('.')[0]).join(''));"

    assert run(groups, nested) == ["ab", "n1n2", "n1n2", "ab", "c"]
    assert run(MOVE, nested, "n2", "n1") == nested.replace("  - [n1](t/n1.task.md)\n  - [n2](t/n2.task.md)\n", "  - [n2](t/n2.task.md)\n  - [n1](t/n1.task.md)\n")
    assert run(MOVE, nested, "n1", "a") is None
    assert run(MOVE, nested, "c", "a") is None
    assert run(MOVE, nested, "b", "a") == "- [b](t/b.task.md)\n\n- [a](t/a.task.md)\n\n  - [n1](t/n1.task.md)\n  - [n2](t/n2.task.md)\n\nText between.\n\n- [c](t/c.task.md)\n"


def test_a_new_task_item_goes_after_the_last(run):
    add = "const [text, title, path] = args; return T.addItem(epic(text), title, path);"

    assert run(add, TIGHT, "New one", "plan/t/new.task.md") == "# Epic\n\n" + links("a", "b", "c") + "- [New one](t/new.task.md)\n\nAfter.\n"
    assert run(add, LOOSE, "New", "plan/t/new.task.md") == LOOSE.replace("- [c](t/c.task.md)\n", "- [c](t/c.task.md)\n\n- [New](t/new.task.md)\n")
    assert run(add, "# Epic\n\nNo tasks yet.\n", "First [one]", "other/first.task.md") == "# Epic\n\nNo tasks yet.\n\n- [First \\[one\\]](../other/first.task.md)\n"
    assert run(add, "", "First", "plan/first.task.md") == "- [First](first.task.md)\n"
    assert run(add, "1. [a](t/a.task.md)\n2. [b](t/b.task.md)\n", "c", "plan/t/c.task.md") == "1. [a](t/a.task.md)\n2. [b](t/b.task.md)\n3. [c](t/c.task.md)\n"
    assert run(add, "999999999. [a](t/a.task.md)\n", "b", "plan/t/b.task.md") == "999999999. [a](t/a.task.md)\n999999999. [b](t/b.task.md)\n"
    wrapped = "- [a](t/a.task.md)\n- [b](t/b.task.md), with a note\n  that runs on.\n"
    assert run(add, wrapped, "c", "plan/t/c.task.md") == wrapped + "- [c](t/c.task.md)\n"
    with_a_summary = "- [a](t/a.task.md)\n- [b](t/b.task.md)\n\n  About b.\n"
    assert run(add, with_a_summary, "c", "plan/t/c.task.md") == with_a_summary + "\n- [c](t/c.task.md)\n"
    unwritable = ("plan/t/a b.task.md", "a#b.task.md", "a?b.task.md", "a%20b.task.md", "a(1).task.md", "../a.task.md", "plan//a.task.md", ".git/a.task.md", "a[1].task.md", "a&amp;b.task.md", "https:a.task.md", "a\\b.task.md", "")
    unwritable += ("t/.git./a.task.md", "t/.GIT../a.task.md")
    assert [run("return T.writable(args[0]);", path) for path in ("plan/t/a.task.md", "plan/über_1/a-b.c.task.md", "t/.github/a.task.md", *unwritable[:-2])] == [True, True, True] + [False] * (len(unwritable) - 2)
    assert [run("return T.writable(args[0]);", path) for path in ("plan/t/a.task.md", "plan/über_1/a-b.c.task.md", *unwritable)] == [True, True] + [False] * len(unwritable)
    assert run("return T.taskPathFor(epic(args[0]), args[1]);", TIGHT, "Write the  Docs, now!") == "plan/t/write-the-docs-now.task.md"
    assert run("return T.taskPathFor(epic(args[0]), args[1]);", "# Epic\n", "Ünïcode") == "plan/unicode.task.md"


def test_a_removed_task_item_takes_its_summary_along(run):
    remove = "const [text, task] = args; return T.removeItem(epic(text), 'plan/t/' + task + '.task.md');"

    assert run(remove, TIGHT, "b") == "# Epic\n\n" + links("a", "c") + "\nAfter.\n"
    assert run(remove, LOOSE, "b") == "# Epic\n\n- [a](t/a.task.md)\n\n  About a.\n\n- [c](t/c.task.md)\n\nAfter.\n"
    assert run(remove, LOOSE, "c") == "# Epic\n\n- [a](t/a.task.md)\n\n  About a.\n\n- [b](t/b.task.md)\n\n  About b,\n  on two lines.\n\nAfter.\n"
    assert run(remove, "# Epic\n\n- [a](t/a.task.md)\n\nAfter.\n", "a") == "# Epic\n\n\nAfter.\n"
    assert run(remove, TIGHT, "zzz") is None
    spaced_out = "- [a](t/a.task.md)\n \t\n- [b](t/b.task.md)\n"
    assert run("const [text, title, path] = args; return T.addItem(epic(text), title, path);", spaced_out, "c", "plan/t/c.task.md") == spaced_out + "\n- [c](t/c.task.md)\n"
    assert run(MOVE, spaced_out, "b", "a") == "- [b](t/b.task.md)\n\n- [a](t/a.task.md)\n"
    wide = "- [a](t/a.task.md)\n\n\n- [b](t/b.task.md)\n"
    assert run("const [text, title, path] = args; return T.addItem(epic(text), title, path);", wide, "c", "plan/t/c.task.md") == wide + "\n- [c](t/c.task.md)\n"
    assert run(MOVE, wide, "b", "a") == "- [b](t/b.task.md)\n\n- [a](t/a.task.md)\n"
    assert run(remove, wide, "a") == "- [b](t/b.task.md)\n"
    returns = "# Epic\rwith a line that ends in a carriage return\n\n- [a](t/a.task.md)\n- [b](t/b.task.md)\n"
    assert run("return epic(args[0]).items.map((it) => [it.path, it.line]);", returns) == [["plan/t/a.task.md", 4], ["plan/t/b.task.md", 5]]
    in_the_header = f"{F}\nproject: p\rjunk\n{F}\n- [a](t/a.task.md)\n\n  About a.\n"
    assert run("const e = epic(args[0]); return e.items.map((it) => [it.path, it.line, it.summary]);", in_the_header) == [["plan/t/a.task.md", 5, "About a."]]
    refused = "const e = epic(args[0]); const tries = [() => T.addItem(e, 'x', 'plan/t/x.task.md'), () => T.itemLine(e, 'x', 'plan/t/x.task.md'), () => T.setSummary(e, 'plan/t/a.task.md', 'More.'), () => T.removeItem(e, 'plan/t/a.task.md'), () => T.moveItem(e, 'plan/t/a.task.md', null), () => T.tick(args[0], 4, true), () => T.setValue(args[1], 'state', 'paused')]; return tries.map((t) => { try { t(); return 'done'; } catch (err) { return err.message.includes('carriage returns'); } });"
    assert run(refused, returns, f"{F}\nstate: todo\n{F}\n\nText\rwith a carriage return.\n") == [True] * 7
    twice = "- [a](t/a.task.md)\n- [b](t/b.task.md)\n\n  About b.\n\n- [a again](t/a.task.md)\n\n  More about a.\n"
    assert run(remove, twice, "a") == "- [b](t/b.task.md)\n\n  About b.\n"
    inside = "- [a](t/a.task.md)\n\n  - [n](t/n.task.md)\n  - [a too](t/a.task.md)\n\n- [b](t/b.task.md)\n"
    assert run(remove, inside, "a") == "- [b](t/b.task.md)\n"
    assert run("const e = epic(args[0]); return T.nested(e, 'plan/t/a.task.md').map((it) => it.title);", inside) == ["n"]
    under_a_repeat = "- [a](t/a.task.md)\n- [a again](t/a.task.md)\n  - [child](t/c.task.md)\n"
    assert run("const e = epic(args[0]); return T.nested(e, 'plan/t/a.task.md').map((it) => it.title);", under_a_repeat) == ["child"]
    assert run(remove, under_a_repeat, "a") == ""
    a_repeat_inside = "- [c](t/c.task.md)\n- [a](t/a.task.md)\n  - [c again](t/c.task.md)\n  - [n](t/n.task.md)\n"
    assert run("const e = epic(args[0]); return T.nested(e, 'plan/t/a.task.md').map((it) => it.title);", a_repeat_inside) == ["c again", "n"]
    assert [run("return T.same(args[0], args[1]);", a, b) for a, b in (("x\n", "x"), ("x\n\n\n", "x\n"), ("x \n", "x\n"), ("x\n", "y\n"), (None, None), (None, ""))] == [True, True, False, False, True, False]


def test_a_summary_sits_under_the_items_first_paragraph(run):
    summary = "const [text, task, to] = args; const e = epic(text); return [e.items.find((it) => it.path.endsWith(task + '.task.md')).summary, T.setSummary(e, 'plan/t/' + task + '.task.md', to)];"
    wrapped = "- [a](t/a.task.md), with a note\n  that runs on.\n- [b](t/b.task.md)\n"

    assert run(summary, TIGHT, "b", "New.\n\n- point\n") == ["", "# Epic\n\n- [a](t/a.task.md)\n- [b](t/b.task.md)\n\n  New.\n\n  - point\n- [c](t/c.task.md)\n\nAfter.\n"]
    assert run(summary, LOOSE, "b", "Shorter.") == ["About b,\non two lines.", LOOSE.replace("  About b,\n  on two lines.\n", "  Shorter.\n")]
    assert run(summary, LOOSE, "a", "  \n") == ["About a.", LOOSE.replace("- [a](t/a.task.md)\n\n  About a.\n", "- [a](t/a.task.md)\n")]
    assert run(summary, LOOSE, "a", "About a.") == ["About a.", None]
    assert run(summary, wrapped, "a", "More.") == ["", "- [a](t/a.task.md), with a note\n  that runs on.\n\n  More.\n- [b](t/b.task.md)\n"]
    assert run(summary, "10. [a](t/a.task.md)\n", "a", "Deep.") == ["", "10. [a](t/a.task.md)\n\n    Deep.\n"]
    assert run(summary, TIGHT, "c", "\tcode, by a tab\n\n \tand again")[1] == "# Epic\n\n- [a](t/a.task.md)\n- [b](t/b.task.md)\n- [c](t/c.task.md)\n\n      code, by a tab\n\n      and again\n\nAfter.\n"
    tabbed = "- [a](t/a.task.md)\n\n\t\tcode, by its indent\n\n\tText.\n"
    assert run(summary, tabbed, "a", "      code, by its indent\n\n  Text.") == ["      code, by its indent\n\n  Text.", None]
    assert run(summary, tabbed, "a", "      code, by its indent")[1] == "- [a](t/a.task.md)\n\n        code, by its indent\n"
    assert run(summary, TIGHT, "a", "```\none\n  \ntwo\n```")[1] == "# Epic\n\n- [a](t/a.task.md)\n\n  ```\n  one\n    \n  two\n  ```\n- [b](t/b.task.md)\n- [c](t/c.task.md)\n\nAfter.\n"


def test_a_field_change_rewrites_only_its_lines(run):
    task = f"{F}\nstate: todo\nwaits-for: [a.task.md]\nowner:   someone  \npull-requests:\n  - a/b#1\n{F}\n\n# T\n\nstate: todo\n"

    assert run("return T.setValue(args[0], 'state', 'in progress');", task) == task.replace("state: todo\nwaits", "state: in progress\nwaits")
    assert run("return T.setValue(args[0], 'state', 'paused');", f"{F}\nowner: x\n{F}\n") == f"{F}\nowner: x\nstate: paused\n{F}\n"
    assert run("return T.changeList(args[0], 'waits-for', 'b.task.md', true);", task) == task.replace("waits-for: [a.task.md]", "waits-for:\n  - a.task.md\n  - b.task.md")
    assert run("return T.changeList(args[0], 'waits-for', 'a.task.md', false);", task) == task.replace("waits-for: [a.task.md]", "waits-for: []")
    assert run("return T.changeList(args[0], 'pull-requests', 'c/d#2', true);", task) == task.replace("  - a/b#1\n", "  - a/b#1\n  - c/d#2\n")
    assert run("return T.changeList(args[0], 'pull-requests', 'a/b#1', false);", task) == task.replace("pull-requests:\n  - a/b#1\n", "pull-requests: []\n")
    assert run("return T.changeList(args[0], 'waits-for', 'a.task.md', true);", task) is None
    assert run("return T.changeList(args[0], 'waits-for', 'zzz', false);", task) is None
    assert run("return T.setValue(args[0], 'state', 'paused');", "# No header\n") is None
    odd = f"{F}\nstate: todo\nwaits-for:\n  - \" a.task.md\"\n  - '\"b\".task.md'\n  - \"'c'\"\n{F}\n"
    added = run("return T.changeList(args[0], 'waits-for', 'd.task.md', true);", odd)
    assert added == odd.replace("  - \"'c'\"\n", "  - \"'c'\"\n  - d.task.md\n")
    assert run("const h = window.Redline.parseHeader(args[0]); return [h.ok, h.fields[1].items];", added) == [True, [" a.task.md", '"b".task.md', "'c'", "d.task.md"]]
    assert run("return T.changeList(args[0], 'waits-for', ' a.task.md', false);", added) == added.replace('  - " a.task.md"\n', "")
    assert run("return T.setValue(args[0], 'state', 'paused');", f"{F}\nstate: todo\n\n{F}\n") is None


def test_a_tick_changes_one_character(run):
    text = "# T\n\n- [ ] one\n  - [x] nested\n1. [X] numbered\n- [link](x) no box\n"

    assert run("return T.tick(args[0], 3, true);", text) == text.replace("- [ ] one", "- [x] one")
    assert run("return T.tick(args[0], 4, false);", text) == text.replace("  - [x] nested", "  - [ ] nested")
    assert run("return T.tick(args[0], 5, false);", text) == text.replace("1. [X] numbered", "1. [ ] numbered")
    assert run("return T.tick(args[0], 6, true);", text) is None
    assert run("return T.tick(args[0], 99, true);", text) is None
    assert run("return T.tick(args[0], 3, true, args[0]);", text) == text.replace("- [ ] one", "- [x] one")
    odd = "> - [ ] quoted\n-\t[ ] after a tab\n-\n  [ ] on the second line\n- - [ ] a list in a list\n"
    assert run("return [1, 2, 4, 5].reduce((t, line) => T.tick(t, line, true), args[0]);", odd) == odd.replace("[ ]", "[x]")


def test_a_tick_finds_its_box_in_a_text_that_changed_since_it_was_shown(run):
    shown = "# T\n\n- [ ] one\n- [ ] two\n"
    tick = "return T.tick(args[0], 3, true, args[1]);"

    moved = "an added line\n" + shown
    assert run(tick, moved, shown) == moved.replace("- [ ] one", "- [x] one")
    assert run(tick, shown.replace("- [ ] one", "- [x] one"), shown) == shown.replace("- [ ] one", "- [x] one")
    assert run("return T.tick(args[0], 3, false, args[1]);", shown.replace("- [ ] one", "- [x] one"), shown) == shown
    assert run(tick, moved + "- [ ] one\n", shown) is None
    assert run(tick, shown.replace("- [ ] one", "- [ ] another"), shown) is None
    assert run(tick, "```\n- [ ] one\n```\n", shown) is None
    assert run("return T.tick(args[0], 2, true);", "```\n- [ ] one\n```\n") is None
    assert run("return T.tick(args[0], 2, true, args[1]);", moved, shown) is None
    assert run("return T.tick(args[0], 99, true, args[1]);", moved, shown) is None


def test_boxes_and_titles_are_read_as_markdown_reads_them(run):
    read = "const files = new Map([['t.task.md', args[0]]]); const t = T.readTask(files, 't.task.md'); return [t.title, t.boxes];"
    head = f"{F}\nstate: todo\n{F}\n\n"

    assert run(read, head + "```md\n# In code\n- [x] in code\n```\n\n# The `real` title\n\n- [x] one\n- [ ] two\n> - [x] quoted\n\n[ ] no list\n") == ["The real title", {"total": 3, "done": 2}]
    assert run(read, head + "Text.\n\nA title\n=======\n") == ["A title", {"total": 0, "done": 0}]
    assert run(read, head + "## Only a second level\n") == ["t", {"total": 0, "done": 0}]
    no_boxes = "- \\[ ] escaped\n- &#91; ] an entity\n- [x]no space\n- [x] a box\n"
    assert run(read, head + no_boxes)[1] == {"total": 1, "done": 1}
    shown = run("const el = window.Redline.renderMarkdown(args[0], 't.task.md'); return [el.querySelectorAll('[data-rl=checkbox]').length, el.querySelector('[data-rl=checkbox]').dataset.line];", head + no_boxes)
    assert shown == [1, "8"]


def test_a_header_renders_as_the_readers_read_it(run):
    show = "const el = window.Redline.renderMarkdown(args[0], args[1]); return [el.querySelectorAll('[data-rl=header]').length, el.querySelectorAll('[data-rl=header-problem]').length, el.querySelectorAll('hr').length];"
    closed_by_windows = f"{F}\nstate: todo\n{F}\r\n\n# T\n"
    all_windows = f"{F}\r\nstate: todo\r\n{F}\r\n\r\n# T\r\n"

    assert run(show, f"{F}\nstate: todo\n{F}\n\n# T\n", "notes.md") == [1, 0, 0]
    assert run(show, closed_by_windows, "t.task.md") == [0, 1, 0]
    assert run(show, all_windows, "t.task.md") == [0, 1, 0]
    assert run(show, all_windows, "notes.md")[:2] == [0, 0]
    assert run(show, f"{F}\nstate: todo\n\n# T\n", "t.task.md") == [0, 1, 0]
    assert run("return [window.Redline.parseHeader(args[0]).unclosed, window.Redline.parseHeader(args[1]).crlf];", closed_by_windows, all_windows) == [True, True]
    a_return_inside = f"{F}\nstate: todo\nnote: a\r\r- [ ] in the header\n{F}\n\n- [ ] in the text\n"
    boxes = "const el = window.Redline.renderMarkdown(args[0], 't.task.md'); return [el.querySelectorAll('[data-rl=header] tr').length, el.querySelectorAll('[data-rl=checkbox]').length, T.readTask(new Map([['t.task.md', args[0]]]), 't.task.md').boxes.total];"
    assert run(boxes, a_return_inside) == [2, 1, 1]


def test_waiting_changes_lie_over_the_head(run):
    lay = "const [head, edits, drafts] = args; const o = T.overlay(new Map(Object.entries(head)), edits, drafts); return [Object.fromEntries(o.files), Object.fromEntries(o.marks)];"
    head = {"a.task.md": "A", "b.task.md": "B", "e.epic.md": "E", "notes.md": "N"}

    def pending(eid, path, after, current=True, **more):
        return {"id": eid, "path": path, "state": "pending", "after": after, "current": current} | more

    def none(**marks):
        return {"draft": None, "withdraws": [], "pending": [], "builds": [], "stale": False, "taken": False} | marks

    assert run(lay, head, [], []) == [{k: v for k, v in head.items()}, {}]
    one = run(lay, head, [pending("e1", "a.task.md", "A1"), {"id": "e0", "path": "a.task.md", "state": "taken", "after": "old"}, pending("e9", "notes.md", "N1")], [])
    assert one == [head | {"a.task.md": "A1"}, {"a.task.md": none(pending=["e1"], builds=["e1"])}]
    assert run(lay, head, [pending("e1", "a.task.md", "A1"), pending("e2", "a.task.md", "A2")], []) == [head, {"a.task.md": none(pending=["e1", "e2"], stale=True)}]
    assert run(lay, head, [pending("e1", "a.task.md", "A1", current=False)], []) == [head, {"a.task.md": none(pending=["e1"], stale=True)}]
    assert run(lay, head, [{"id": "e1", "path": "a.task.md", "state": "pending", "current": True}], []) == [head, {"a.task.md": none(pending=["e1"], stale=True)}]
    added = run(lay, head, [pending("e1", "new.task.md", "NEW"), pending("e2", "b.task.md", None)], [])
    assert added == [{"a.task.md": "A", "e.epic.md": "E", "notes.md": "N", "new.task.md": "NEW"}, {"new.task.md": none(pending=["e1"], builds=["e1"]), "b.task.md": none(pending=["e2"], builds=["e2"])}]
    drafted = run(lay, head, [pending("e1", "a.task.md", "A1")], [{"id": "d1", "kind": "edit", "path": "a.task.md", "text": "A2", "current": True, "replaces": ["e1"]}, {"id": "d2", "kind": "reply", "thread": "t", "body": "x"}])
    assert drafted == [head | {"a.task.md": "A2"}, {"a.task.md": none(draft="d1", pending=["e1"], builds=["e1"])}]
    stale_draft = run(lay, head, [], [{"id": "d1", "kind": "edit", "path": "e.epic.md", "text": "E2", "current": False}])
    assert stale_draft == [head, {"e.epic.md": none(draft="d1", stale=True)}]
    withdrawn = run(lay, head, [pending("e1", "a.task.md", "A1")], [{"id": "d1", "kind": "withdraw", "edit": "e1"}])
    assert withdrawn == [head, {"a.task.md": none(withdraws=["d1"])}]
    two = run(lay, head, [pending("e1", "a.task.md", "A1"), pending("e2", "a.task.md", "A2")], [{"id": "d1", "kind": "withdraw", "edit": "e1"}])
    assert two == [head | {"a.task.md": "A2"}, {"a.task.md": none(withdraws=["d1"], pending=["e2"], builds=["e2"])}]
    pulled = {"id": "e1", "path": "a.task.md", "state": "taken", "after": "A1", "current": True, "seq": 2}
    assert run(lay, head, [pulled, pulled | {"id": "e0", "path": "b.task.md", "current": False}], []) == [head | {"a.task.md": "A1"}, {"a.task.md": none(taken=True)}]
    assert run(lay, head, [pulled | {"seq": 1}, pending("e2", "a.task.md", "A2", seq=2)], []) == [head | {"a.task.md": "A1"}, {"a.task.md": none(pending=["e2"], taken=True)}]
    assert run(lay, head, [pending("e0", "a.task.md", "A0", seq=1), pulled], []) == [head | {"a.task.md": "A1"}, {"a.task.md": none(pending=["e0"], taken=True)}]
    replaced_then_pulled = [{"id": "e0", "path": "a.task.md", "state": "withdrawn", "replacedBy": "e1"}, pulled | {"current": False}]
    assert run(lay, head, replaced_then_pulled, [{"id": "d1", "kind": "edit", "path": "a.task.md", "text": "A3", "current": True, "replaces": ["e0"]}]) == [head, {"a.task.md": none(draft="d1", stale=True)}]
    on_a_pulled_edit = run(lay, head, [pulled | {"current": False}], [{"id": "d1", "kind": "edit", "path": "a.task.md", "text": "A3", "current": True, "replaces": ["e1"]}])
    assert on_a_pulled_edit == [head, {"a.task.md": none(draft="d1", stale=True)}]
    before_the_text_was_kept = {k: v for k, v in pulled.items() if k != "after"}
    assert run(lay, head, [before_the_text_was_kept], []) == [head, {"a.task.md": none(taken=True)}]
    assert run(lay, head, [pulled | {"id": "e0", "seq": 1}, pulled | {"after": "A2"}], []) == [head | {"a.task.md": "A2"}, {"a.task.md": none(taken=True)}]
    over = run(lay, head, [pulled], [{"id": "d1", "kind": "edit", "path": "a.task.md", "text": "A3", "current": True}])
    assert over == [head | {"a.task.md": "A3"}, {"a.task.md": none(draft="d1", taken=True)}]
    only_this = "const [head, edits] = args; const o = T.overlay(new Map(Object.entries(head)), edits, [], (path) => path === 'notes.md'); return [o.files.get('notes.md'), Array.from(o.marks.keys())];"
    assert run(only_this, head, [pending("e9", "notes.md", "N1"), pending("e1", "a.task.md", "A1")]) == ["N1", ["notes.md"]]
    removed = run(lay, head, [], [{"id": "d1", "kind": "edit", "path": "b.task.md", "text": None, "current": True}])
    assert removed == [{k: v for k, v in head.items() if k != "b.task.md"}, {"b.task.md": none(draft="d1")}]
