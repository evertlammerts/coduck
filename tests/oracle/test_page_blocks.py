"""Rules 69 to 71 and 77 in the page: which blocks run, which blocks are one script, how an output block is read and
written, and how a runnable block and its outputs are shown wherever the page renders Markdown. Run is on every
runnable block; what it does is in test_page_runs.py, and no test here starts DuckDB."""

import re
import time

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import outputcases as cases
from outputcases import block

expect.set_options(timeout=10_000)

F = "-" * 3
WIDTH, HEIGHT = 1500, 950
V156 = "duckdb: 1.5.6 (069cc9f9b5)"
V201 = "duckdb: 2.0.1 (8d78114e90)"
EPIC_PATH = "plan/demo.epic.md"
ONE = "plan/tasks/one.task.md"


def output(text: str, *header: str, info: str = "output v1") -> str:
    """An output block: the header lines, the empty line and the text."""
    return block(info, *header, "", *text.splitlines())


def sql(code: str, *outputs: str, info: str = "sql run") -> str:
    return "\n".join([block(info, code), *outputs])


def python(code: str, *outputs: str, info: str = "python run") -> str:
    return "\n".join([block(info, code), *outputs])


@pytest.fixture
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def page(browser):
    """A page whose errors fail the test, which may read and write the clipboard."""
    context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, permissions=["clipboard-read", "clipboard-write"])
    errors: list[str] = []
    made = context.new_page()
    made.on("pageerror", lambda error: errors.append(str(error)))
    yield made
    context.close()
    assert errors == []


def review(page, server, repo, tab: str | None = None) -> None:
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(page.locator(".prhead")).to_be_visible()
    if tab:
        page.locator(f"[data-rl=tab][data-tab={tab}]").click()


def shown_file(page, path: str, view: str):
    card = page.locator(f'[data-rl=file][data-path="{path}"]')
    card.locator(f"[data-rl=view][data-view={view}]").click()
    return card


def message(page, words: str):
    return page.locator("[data-rl=message]", has_text=words)


def runnable(scope):
    return scope.locator("[data-rl=runnable]")


def core(page, body: str, *args):
    """Runs a function body on the page's Redline, as R, with args."""
    return page.evaluate(f"(args) => {{ const R = window.Redline; {body} }}", list(args))


def until(check, timeout: float = 10) -> None:
    """Waits for what the page does where nothing it shows tells that it is done, as a copy to the clipboard."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"not true within {timeout} seconds")
        time.sleep(0.1)


def redraw(page, server, repo, words: str) -> None:
    """Posts a message in the conversation, which the page shows at a poll by drawing the review again."""
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body=words)
    expect(message(page, words)).to_have_count(1)


def conversation(repo, redline, note, *texts: str) -> None:
    for text in texts:
        redline.ok(repo.worktree, "reply", "conversation", note(text))


MARKED = "\n".join(
    [
        "Blocks of each kind.\n",
        sql("SELECT 42 AS answer;", output(cases.ONE_VALUE, V201)),
        block("sql", "SELECT 1;"),
        block("python", "print(1)"),
        python("print(2)"),
    ]
)


@pytest.fixture
def marked(repo, redline, note):
    """A review with the same blocks in its description, a comment, a note, a Markdown file it adds, an epic and a
    task it adds, and a file it does not change."""
    g.commit_on_main(repo, {"other.md": "# Other\n\n" + MARKED}, "Add a file the review does not change")
    g.merge_into_branch(repo.worktree, "main")
    epic = f"{F}\nproject: demo\n{F}\n\n# Demo epic\n\n{MARKED}\n- [One](tasks/one.task.md)\n"
    task = f"{F}\nstate: todo\n{F}\n\n# One\n\n{MARKED}"
    g.commit_files(repo.worktree, {"guide.md": "# Guide\n\n" + MARKED, EPIC_PATH: epic, ONE: task}, "Add the guide and the plan")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + MARKED))
    conversation(repo, redline, note, MARKED)
    redline.ok(repo.worktree, "note", note(MARKED))
    return repo


def test_only_blocks_marked_run_are_runnable(marked, server, page):
    def holds_the_marked_blocks(scope) -> None:
        blocks = runnable(scope)
        expect(blocks).to_have_count(2)
        expect(blocks.nth(0)).to_have_attribute("data-kind", "sql")
        expect(blocks.nth(1)).to_have_attribute("data-kind", "python")
        expect(blocks.nth(0).locator("[data-rl=output]")).to_have_count(1)
        expect(blocks.nth(1).locator("[data-rl=output]")).to_have_count(0)
        run = scope.locator("[data-rl=run-block]")
        expect(run).to_have_count(2)
        for n in range(2):
            expect(run.nth(n)).to_be_enabled()
        expect(scope.locator("pre.rl-code code.language-sql")).to_have_count(1)
        expect(scope.locator("pre.rl-code code.language-python")).to_have_count(1)
        expect(scope.locator("pre.rl-code", has_text="duckdb: 2.0.1")).to_have_count(0)

    review(page, server, marked)
    read = core(page, "return args[0].map((info) => R.runLine(info));", [info for info, _ in cases.RUN_LINES])
    assert {info: got for (info, expected), got in zip(cases.RUN_LINES, read, strict=True) if got != expected} == {}

    holds_the_marked_blocks(page.locator(".desc-inner"))
    holds_the_marked_blocks(message(page, "Blocks of each kind."))
    holds_the_marked_blocks(page.locator("[data-rl=note]"))
    page.locator('textarea.cmp-text[data-key="conv"]').fill(MARKED)
    page.locator('[data-act=cmp-tab][data-key="conv"][data-tab=preview]').click()
    holds_the_marked_blocks(page.locator('[data-rl=composer][data-key="conv"] .cmp-preview'))
    page.locator("[data-rl=edit-description]").click()
    holds_the_marked_blocks(page.locator("[data-rl=editor] .de-preview"))

    review(page, server, marked, "files")
    holds_the_marked_blocks(shown_file(page, "guide.md", "rendered").locator(".ren-inner"))
    holds_the_marked_blocks(shown_file(page, "guide.md", "split").locator("[data-rl=split-rendered]"))

    page.goto(server.url(f"/r/{marked.name}/1/blob/other.md"))
    holds_the_marked_blocks(page.locator('[data-rl=blob][data-path="other.md"]'))

    review(page, server, marked, "tasks")
    holds_the_marked_blocks(page.locator("[data-rl=epic]"))
    page.locator(f'[data-rl=task-item][data-task="{ONE}"] > .tk-text a.tk-title').click()
    holds_the_marked_blocks(page.locator(f'[data-rl=task-panel][data-path="{ONE}"]'))


def test_a_file_name_is_a_plain_name(repo, redline, server, note, page):
    named = "\n".join(["Named blocks.\n", python("x = 1", info="python run invoice.py"), python("x = 2", info="python run ../invoice.py"), sql("SELECT 1;", info="sql run a.sql b.sql"), block("bash run", "echo 2"), sql("SELECT 3;", info="SQL run")])
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + block("mermaid run", "graph LR", "  A ==> B")))
    conversation(repo, redline, note, named)
    review(page, server, repo)

    read = core(page, "return args[0].map((info) => R.runLine(info));", [info for info, _ in cases.FILE_NAMES])
    assert {info: got for (info, expected), got in zip(cases.FILE_NAMES, read, strict=True) if got != expected} == {}

    comment = message(page, "Named blocks.")
    expect(runnable(comment)).to_have_count(2)
    expect(runnable(comment).nth(0).locator("[data-rl=run-file]")).to_contain_text("invoice.py")
    expect(runnable(comment).nth(1)).to_have_attribute("data-kind", "sql")
    notes = comment.locator("[data-rl=block-note]")
    expect(notes).to_have_text(
        [
            "This block does not run: " + cases.plain_name("../invoice.py") + ".",
            "This block does not run: " + cases.MORE + ".",
            "This block does not run: " + cases.KIND + ".",
        ]
    )
    expect(comment.locator("pre.rl-code")).to_have_text(["x = 2", "SELECT 1;", "echo 2"])
    expect(comment.locator("pre.rl-code code.language-python")).to_have_text(["x = 2"])
    desc = page.locator(".desc-inner")
    expect(desc.locator(".rl-mermaid pre.mermaid > svg")).to_be_visible()
    expect(desc.locator("[data-rl=block-note]")).to_have_text(["This block does not run: " + cases.KIND + "."])


def test_blocks_with_one_file_name_are_the_parts_of_one_script(repo, redline, server, note, page):
    split = "\n".join(["Split by a suggestion.\n", python("a = 1", info="python run invoice.py"), block("suggestion", "b = 2"), python("print(a)", info="python run invoice.py")])
    alone = "\n".join(["Another comment.\n", python("print(a)", info="python run invoice.py")])
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    conversation(repo, redline, note, split, alone)
    review(page, server, repo)

    read = core(page, "return args[0].map((text) => R.readRunBlocks(text).map((b) => [b.kind, b.name, b.part, b.parts, b.outputs.length]));", [text for _, text, _ in cases.SCRIPTS])
    assert {name: got for (name, _, expected), got in zip(cases.SCRIPTS, read, strict=True) if got != expected} == {}
    codes = core(page, "return R.readRunBlocks(args[0]).map((b) => b.code);", cases.SCRIPTS[1][1])
    assert codes == ["a = 1\n", "SELECT 1;\n", "b = a\n", "print(a + b)\n"]

    parts = runnable(message(page, "Split by a suggestion."))
    expect(parts).to_have_count(2)
    expect(parts.locator("[data-rl=run-file]")).to_have_text([re.compile(r"invoice\.py\s*part 1 of 2"), re.compile(r"invoice\.py\s*part 2 of 2")])
    expect(message(page, "Split by a suggestion.").locator(".rl-suggestion")).to_have_count(1)
    other = runnable(message(page, "Another comment."))
    expect(other.locator("[data-rl=run-file]")).to_have_text(["invoice.py"])


READ_BLOCKS = """(texts) => texts.map((md) => {
  const fence = window.markdownit().parse(md, {}).find((t) => t.type === "fence");
  const o = window.Redline.readOutput(fence.info, fence.content);
  return o.plain ? { version: o.version, plain: true } : { version: o.version, plain: false, fields: o.fields, form: o.form, text: o.text };
})"""


def test_output_blocks_are_read_by_the_table(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    review(page, server, repo)

    read = page.evaluate(READ_BLOCKS, [text for _, text, _ in cases.READS])
    behind = core(page, "return args[0].map((md) => R.readRunBlocks(args[1] + '\\n' + md)[0].outputs.map((o) => ({ version: o.version, plain: false, fields: o.fields, form: o.form, text: o.text })));", [text for _, text, _ in cases.READS], block("sql run", "SELECT 1;"))

    assert {name: got for (name, _, expected), got in zip(cases.READS, read, strict=True) if got != expected} == {}
    assert {name: got for (name, _, expected), got in zip(cases.READS, behind, strict=True) if got != ([] if expected["plain"] else [expected])} == {}


def test_an_output_the_page_writes_reads_back_the_same(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    review(page, server, repo)

    written = core(page, "return args[0].map(([header, text]) => R.writeOutput(header, text));", [[header, text] for _, header, text, _, _, _ in cases.WRITES])
    back = core(page, "return args[0].map((md) => R.readRunBlocks(args[1] + '\\n' + md)[0].outputs.map((o) => [o.version, o.form, o.fields, o.text]));", written, block("sql run", "SELECT 1;"))
    refused = core(page, "return args[0].map((header) => { try { R.writeOutput(header, 'x\\n'); return null; } catch (err) { return err.message; } });", [header for _, header in cases.WRITE_REFUSED])

    assert {name: got for (name, _, _, expected, _, _), got in zip(cases.WRITES, written, strict=True) if got != expected} == {}
    assert {name: got for (name, _, _, _, fields, text), got in zip(cases.WRITES, back, strict=True) if got != [["v1", "full", [list(f) for f in fields], text]]} == {}
    assert {name: error for (name, _), error in zip(cases.WRITE_REFUSED, refused, strict=True) if not error} == {}


def test_a_box_is_read_into_cells(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    review(page, server, repo)

    tables = core(page, "return args[0].map((text) => { const t = R.readBox(text); return t && { names: t.names, types: t.types, rows: t.rows, gap: t.gap, gapColumn: t.gapColumn, footer: t.footer }; });", [text for _, text, _ in cases.TABLES])
    parts = core(page, "return args[0].map((text) => R.outputParts(text).map((p) => [p.kind, p.text]));", [text for _, text, _ in cases.PARTS])

    assert {name: got for (name, _, expected), got in zip(cases.TABLES, tables, strict=True) if got != expected} == {}
    assert {name: got for (name, _, expected), got in zip(cases.PARTS, parts, strict=True) if got != expected} == {}


def test_outputs_compare_by_cells_and_by_lines(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    review(page, server, repo)
    one, other = cases.ROUNDED_156, cases.ROUNDED_201

    compared = core(page, "return args[0].map((texts) => R.compareOutputs(texts));", [[one, other], [one, one], [one, other, one, cases.FETCHED_156]])
    cells = core(page, "return args[0].map(([a, b]) => R.differentCells(R.readBox(a), R.readBox(b)));", [[one, other], [one, cases.ONE_VALUE], [cases.PRICES_156, cases.PRICES_201]])
    diffs = core(page, "return args[0].map(([a, b]) => R.diffLines(a, b));", [[cases.FETCHED_156, cases.FETCHED_201], ["a\nb\nc\n", "a\nc\nd\n"], ["a\n", "a\n"], ["", "x\n"]])

    assert compared == [{"same": False, "groups": [[0], [1]]}, {"same": True, "groups": [[0, 1]]}, {"same": False, "groups": [[0, 2], [1], [3]]}]
    assert cells[0] == {"names": [False, False], "types": [False, False], "rows": [[False, True], [False, False], [False, False], [False, True]]}
    assert cells[1] == {"names": [True], "types": [True], "rows": [[True]]}
    assert [n for n, row in enumerate(cells[2]["rows"]) if any(row)] == cases.PRICES_DIFFER
    assert all(not row[0] for row in cells[2]["rows"])
    assert diffs == [
        [["del", "(2.675, 2.68)"], ["add", "(2.675, 2.67)"], ["same", "Python's own round: 2.67"]],
        [["same", "a"], ["del", "b"], ["same", "c"], ["add", "d"]],
        [["same", "a"]],
        [["add", "x"]],
    ]


def test_a_hand_written_output_is_read_leniently(repo, redline, server, note, page):
    loose = "\n".join(
        [
            "# Written by hand\n",
            sql("SELECT 1;", block("output", "DuckDB: v1.5.6", *cases.ROUNDED_156.splitlines())),
            sql("SELECT 2;", block("output v1", *cases.ROUNDED_201.splitlines())),
            sql("SELECT 3;", block("output", "Exit: 1", "duckdb: v2.0.1 (Cyanoptera) 8d78114e90", "", "Parser Error: syntax error")),
            sql("SELECT 5;", block("output v1", "duckdb:", "python: 3.13.1", "", "x")),
            sql("SELECT 6;", block("output v1", "duckdb:", "", "x")),
            sql("SELECT 4;", block("output v2", "duckdb: 2.0.1", "", "x")),
            "Text.\n",
            block("output v1", "duckdb: 2.0.1", "", "alone"),
        ]
    )
    g.commit_files(repo.worktree, {"loose.md": loose}, "Add outputs written by hand")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    review(page, server, repo, "files")

    shown = shown_file(page, "loose.md", "rendered").locator(".ren-inner")
    blocks = runnable(shown)
    expect(blocks).to_have_count(6)
    first, second, third, python_only, unsaid, fourth = (blocks.nth(n) for n in range(6))

    expect(first.locator("[data-rl=output]")).to_have_attribute("data-form", "lenient")
    expect(first.locator("[data-rl=output-lenient]")).to_have_text("header read leniently")
    expect(first.locator("[data-rl=run-config]")).to_have_text(["1.5.6"])
    expect(first.locator("[data-rl=output-table] tbody tr")).to_have_count(4)

    expect(second.locator("[data-rl=output]")).to_have_attribute("data-form", "none")
    expect(second.locator("[data-rl=output-unsaid]")).to_have_text("does not say what it ran on")
    expect(second.locator("[data-rl=run-config]")).to_have_text(["not said"])
    expect(second.locator("[data-rl=output-table] tbody tr")).to_have_count(4)

    expect(third.locator("[data-rl=output]")).to_have_attribute("data-form", "full")
    expect(third.locator("[data-rl=output-lenient], [data-rl=output-unsaid]")).to_have_count(0)
    expect(third.locator("[data-rl=run-config]")).to_have_text(["2.0.1"])
    expect(third.locator("[data-rl=output] .rl-out-head")).to_contain_text("8d78114e90")
    expect(third.locator("[data-rl=output] .rl-out-head")).to_contain_text("exit 1")
    expect(third.locator("[data-rl=output-text]")).to_have_text("Parser Error: syntax error")

    expect(python_only.locator("[data-rl=run-config]")).to_have_text(["python 3.13.1"])
    expect(python_only.locator("[data-rl=output-unsaid]")).to_have_count(0)
    expect(python_only.locator("[data-rl=output] .rl-out-head")).not_to_contain_text("duckdb")
    expect(unsaid.locator("[data-rl=run-config]")).to_have_text(["not said"])
    expect(unsaid.locator("[data-rl=output-unsaid]")).to_have_count(1)
    expect(unsaid.locator("[data-rl=output] .rl-out-head")).not_to_contain_text("duckdb")

    expect(fourth.locator("[data-rl=output]")).to_have_count(0)
    expect(shown.locator("[data-rl=block-note]")).to_have_text(
        [
            "An output block of version v2, which this page does not read, so it is shown as it is.",
            "An output block that follows no runnable block, so it is shown as it is.",
        ]
    )
    expect(shown.locator("pre.rl-code")).to_have_text([re.compile(r"duckdb: 2\.0\.1\s+x"), re.compile(r"duckdb: 2\.0\.1\s+alone")])


FILLER = "\n\n".join(["A paragraph that keeps the parts of the script apart, so that no two of them fit in one view."] * 20)
GUIDE = "\n".join(
    [
        "# An invoice\n",
        python("lines = [2.675, 0.125]", output("", "python: 3.13.1", V156), output("", "python: 3.13.1", V201), info="python run invoice.py"),
        FILLER + "\n",
        sql("SELECT 1;", info="sql run prices.sql"),
        python("cents = [round(x, 2) for x in lines]", info="python run invoice.py"),
        FILLER + "\n",
        sql("SELECT 2;"),
        python("print(sum(cents))", output("2.8\n", "python: 3.13.1", V156), info="python run invoice.py"),
    ]
)


def test_a_block_shows_its_file_and_its_parts(repo, redline, server, note, page):
    g.commit_files(repo.worktree, {"guide.md": GUIDE}, "Add the guide")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    review(page, server, repo, "files")

    shown = shown_file(page, "guide.md", "rendered").locator(".ren-inner")
    blocks = runnable(shown)
    expect(blocks).to_have_count(5)
    one, prices, two, unnamed, three = (blocks.nth(n) for n in range(5))
    expect(blocks.locator("[data-rl=run-file]")).to_have_text([re.compile(r"invoice\.py\s*part 1 of 3"), "prices.sql", re.compile(r"invoice\.py\s*part 2 of 3"), re.compile(r"invoice\.py\s*part 3 of 3")])
    expect(unnamed.locator("[data-rl=run-file]")).to_have_count(0)
    expect(one.locator(".rl-run-head")).to_contain_text("Python")
    expect(prices.locator(".rl-run-head")).to_contain_text("SQL")
    expect(one.locator("[data-rl=run-config]")).to_have_text(["1.5.6", "2.0.1"])
    expect(two.locator("[data-rl=run-config]")).to_have_count(0)
    expect(three.locator("[data-rl=run-config]")).to_have_text(["1.5.6"])
    for b in (one, prices, two, unnamed, three):
        expect(b.locator("[data-rl=run-block]")).to_be_enabled()

    expect(one.locator("[data-rl=part-before]")).to_be_disabled()
    expect(three.locator("[data-rl=part-after]")).to_be_disabled()
    expect(prices.locator("[data-rl=part-before], [data-rl=part-after]")).to_have_count(0)
    expect(two).not_to_be_in_viewport()

    one.locator("[data-rl=part-after]").click()
    expect(two).to_be_in_viewport()
    two.locator("[data-rl=part-after]").click()
    expect(three).to_be_in_viewport()
    three.locator("[data-rl=part-before]").click()
    expect(two).to_be_in_viewport()
    two.locator("[data-rl=part-before]").click()
    expect(one).to_be_in_viewport()

    split = shown_file(page, "guide.md", "split").locator("[data-rl=split-rendered]")
    expect(runnable(split).locator("[data-rl=run-file]")).to_have_text([re.compile(r"part 1 of 3"), "prices.sql", re.compile(r"part 2 of 3"), re.compile(r"part 3 of 3")])
    runnable(split).nth(0).locator("[data-rl=part-after]").click()
    expect(runnable(split).nth(2)).to_be_in_viewport()


def test_a_box_is_shown_as_a_table_and_copied_as_text(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    conversation(
        repo,
        redline,
        note,
        "Doubles.\n\n" + sql("SELECT 2.675::DOUBLE AS price;", output(cases.ROUNDED_201, V201)),
        "Nulls.\n\n" + sql("SELECT NULL;", output(cases.NULLS, V201)),
        "Nothing found.\n\n" + sql("SELECT 1 LIMIT 0;", output(cases.EMPTY, V201)),
        "Cut short.\n\n" + sql(".maxwidth 80", output(cases.CUT, V201)),
        "Printed by Python.\n\n" + python("print(1)", output(cases.FETCHED_201, "python: 3.13.1", V201)),
        "Bars in a name.\n\n" + sql("SELECT 1;", output(cases.BARS, V201)),
        "Begins with an empty line.\n\n" + sql("EXPLAIN SELECT a FROM t;", output(cases.PLAN_156, V156)),
    )
    review(page, server, repo)

    doubles = message(page, "Doubles.").locator("[data-rl=output]")
    table = doubles.locator("[data-rl=output-table]")
    expect(table.locator("thead th")).to_have_count(2)
    expect(table.locator("thead th .rl-name")).to_have_text(["price", "cents"])
    expect(table.locator("thead th .rl-type")).to_have_text(["double", "double"])
    expect(table.locator("tbody tr")).to_have_count(4)
    expect(table.locator("tbody tr").nth(0).locator("td")).to_have_text(["2.675", "2.67"])
    assert table.locator("tbody td").nth(0).evaluate("(td) => getComputedStyle(td).textAlign") == "right"
    expect(doubles.locator("[data-rl=output-text]")).to_have_count(0)

    doubles.locator("[data-rl=output-as][data-as=text]").click()
    expect(doubles.locator("[data-rl=output-text]")).to_be_visible()
    expect(table).to_have_count(0)
    assert doubles.locator("[data-rl=output-text]").inner_text() == cases.ROUNDED_201.rstrip("\n")
    doubles.locator("[data-rl=output-copy]").click()
    until(lambda: page.evaluate("() => navigator.clipboard.readText()") == cases.ROUNDED_201)

    redraw(page, server, repo, "A message that draws the page again.")
    expect(doubles.locator("[data-rl=output-text]")).to_be_visible()
    doubles.locator("[data-rl=output-as][data-as=table]").click()
    expect(table).to_be_visible()
    expect(doubles.locator("[data-rl=output-text]")).to_have_count(0)

    nulls = message(page, "Nulls.").locator("[data-rl=output-table]")
    expect(nulls.locator("tbody td")).to_have_text(["NULL", "x", "NULL", "1.5"])
    expect(nulls.locator("tbody td.rl-null")).to_have_count(2)

    empty = message(page, "Nothing found.").locator("[data-rl=output-table]")
    expect(empty.locator("thead th .rl-name")).to_have_text(["a", "b"])
    expect(empty.locator("tbody tr")).to_have_count(0)
    expect(empty.locator(".rl-drawn-foot")).to_have_text("0 rows")

    cut = message(page, "Cut short.").locator("[data-rl=output-table]")
    expect(cut.locator("thead th.rl-gapcol")).to_have_count(1)
    expect(cut.locator("tbody tr").nth(0).locator("td")).to_have_text(["0", "name 0", "long value long value …", "…", "third third third t…", "0"])
    expect(cut.locator(".rl-drawn-foot")).to_contain_text("6 columns (5 shown)")

    printed = message(page, "Printed by Python.").locator("[data-rl=output]")
    expect(printed.locator("[data-rl=output-as]")).to_have_count(0)
    expect(printed.locator("[data-rl=output-table]")).to_have_count(0)
    expect(printed.locator("[data-rl=output-text]")).to_have_text(cases.FETCHED_201.rstrip("\n"))

    bars = message(page, "Bars in a name.").locator("[data-rl=output]")
    expect(bars.locator("[data-rl=output-table]")).to_have_count(0)
    expect(bars.locator("[data-rl=output-text]")).to_be_visible()

    begins = message(page, "Begins with an empty line.").locator("[data-rl=output-text]")
    expect(begins).to_be_visible()
    assert begins.inner_text() == cases.PLAN_156.rstrip("\n")


def test_outputs_compared_mark_the_cells_that_differ(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    conversation(
        repo,
        redline,
        note,
        "Rounded on two versions.\n\n" + sql("SELECT round(2.675, 2);", output(cases.ROUNDED_156, V156), output(cases.ROUNDED_201, V201)),
        "The same on both.\n\n" + sql("SELECT 42 AS answer;", output(cases.ONE_VALUE, V156), output(cases.ONE_VALUE, V201)),
        "Python on two versions.\n\n" + python("print(1)", output(cases.FETCHED_156, "python: 3.13.1", V156), output(cases.FETCHED_201, "python: 3.13.1", V201)),
        "One failed.\n\n" + python("print(2)", output(cases.FETCHED_156, "python: 3.13.1", V156), output(cases.TRACEBACK, "python: 3.13.1", V201, "exit: 1")),
        "Seven outputs.\n\n" + sql("SELECT 1;", *(output(text, V201) for text in (cases.ROUNDED_156, cases.ROUNDED_201, cases.ONE_VALUE, cases.NULLS, cases.EMPTY, cases.NESTED, cases.CUT))),
    )
    review(page, server, repo)

    colours = message(page, "Seven outputs.").locator("[data-rl=run-config]")
    expect(colours).to_have_count(7)
    expect(colours).to_have_class([re.compile(rf"\brl-g{n % 6}\b") for n in range(7)])
    assert len({colours.nth(n).get_attribute("class") for n in range(6)}) == 6

    rounded = message(page, "Rounded on two versions.").locator("[data-rl=outputs]")
    verdict = rounded.locator("[data-rl=output-verdict]")
    expect(verdict).to_have_attribute("data-same", "false")
    expect(verdict).to_have_text(re.compile(r"2 different outputs:\s*1\.5\.6\s*against\s*2\.0\.1"))
    expect(rounded).to_have_attribute("data-view", "side")
    old, new = rounded.locator("[data-rl=output]").nth(0), rounded.locator("[data-rl=output]").nth(1)
    expect(old.locator("[data-rl=differs]")).to_have_count(0)
    expect(new.locator("[data-rl=output-table] [data-rl=differs]")).to_have_text(["2.67", "0.01"])
    expect(new.locator("[data-rl=output-text]")).to_have_count(0)
    expect(rounded.locator("[data-rl=output-diff]")).to_have_count(0)
    new.locator("[data-rl=output-as][data-as=text]").click()
    expect(new.locator("[data-rl=output-text] [data-rl=differs]")).to_have_text(["│  2.675 │   2.67 │", "│  0.015 │   0.01 │"])
    expect(new.locator("[data-rl=output-table]")).to_have_count(0)
    new.locator("[data-rl=output-as][data-as=table]").click()
    expect(new.locator("[data-rl=output-table]")).to_have_count(1)
    left, right = old.bounding_box(), new.bounding_box()
    assert left and right and right["x"] >= left["x"] + left["width"] - 1 and abs(right["y"] - left["y"]) < 2

    rounded.locator("[data-rl=output-view][data-view=stack]").click()
    expect(rounded).to_have_attribute("data-view", "stack")
    left, right = old.bounding_box(), new.bounding_box()
    assert left and right and right["y"] >= left["y"] + left["height"] - 1 and abs(right["x"] - left["x"]) < 2

    rounded.locator("[data-rl=output-view][data-view=diff]").click()
    expect(rounded).to_have_attribute("data-view", "diff")
    diff = rounded.locator("[data-rl=output-diff]")
    expect(diff).to_be_visible()
    expect(rounded.locator("[data-rl=output]")).to_have_count(0)
    expect(diff.locator("[data-op=del]")).to_have_text([re.compile(r"2\.675 │ 2\.68"), re.compile(r"0\.015 │ 0\.02")])
    expect(diff.locator("[data-op=add]")).to_have_text([re.compile(r"2\.675 │ 2\.67"), re.compile(r"0\.015 │ 0\.01")])
    expect(diff.locator("[data-op=add] [data-rl=differs]")).to_have_text(["7", "1"])

    rounded.locator("[data-rl=output-view][data-view=stack]").click()
    redraw(page, server, repo, "A message that draws the page again.")
    expect(rounded).to_have_attribute("data-view", "stack")

    same = message(page, "The same on both.").locator("[data-rl=outputs]")
    expect(same.locator("[data-rl=output-verdict]")).to_have_attribute("data-same", "true")
    expect(same.locator("[data-rl=output-verdict]")).to_have_text(re.compile(r"The same output on 1\.5\.6 and 2\.0\.1"))
    expect(same.locator("[data-rl=differs]")).to_have_count(0)

    printed = message(page, "Python on two versions.").locator("[data-rl=outputs]")
    expect(printed.locator("[data-rl=output]").nth(1).locator("[data-rl=differs]")).to_have_text(["(2.675, 2.67)"])
    expect(printed.locator("[data-rl=output]").nth(0).locator("[data-rl=differs]")).to_have_count(0)

    failed = message(page, "One failed.").locator("[data-rl=outputs]")
    expect(failed.locator("[data-rl=output-verdict]")).to_have_attribute("data-same", "false")
    expect(failed.locator("[data-rl=output]").nth(1)).to_have_class(re.compile(r"\brl-failed\b"))
    expect(failed.locator("[data-rl=output] [data-rl=differs]")).to_have_count(0)


def test_a_long_output_is_folded(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    conversation(
        repo,
        redline,
        note,
        "A thousand prices.\n\n" + sql("SELECT (i + 0.5) / 100 AS price, round(price, 2) AS cents FROM range(1000) t(i);", output(cases.PRICES_156, V156), output(cases.PRICES_201, V201)),
        "A short one.\n\n" + sql("SELECT 42 AS answer;", output(cases.ONE_VALUE, V201)),
        "Wide and long.\n\n" + sql("SELECT i, repeat('wide ', 40) AS w FROM range(40) t(i);", output(cases.LONG_WIDE, V201)),
    )
    review(page, server, repo)

    show_all = f"Show all {len(cases.PRICES_156.splitlines())} lines"

    def cut(out) -> bool:
        return out.locator(".rl-out-body").evaluate("(el) => el.scrollHeight > el.clientHeight + 1")

    prices = message(page, "A thousand prices.").locator("[data-rl=output]")
    old, new = prices.nth(0), prices.nth(1)
    expect(old.locator("[data-rl=output-fold]")).to_have_text(show_all)
    expect(new.locator("[data-rl=output-fold]")).to_have_text(show_all)
    assert cut(old) and cut(new)
    assert 0 < new.locator("[data-rl=output-table] tbody tr").count() < len(cases.PRICES_156_ROWS)
    expect(message(page, "A short one.").locator("[data-rl=output-fold]")).to_have_count(0)

    old.locator("[data-rl=output-fold]").click()
    expect(old.locator("[data-rl=output-fold]")).to_have_text("Show less")
    assert not cut(old) and cut(new)
    expect(old.locator("[data-rl=output-table] tbody tr")).to_have_count(len(cases.PRICES_156_ROWS) + 1)
    expect(old.locator("[data-rl=output-table] .rl-drawn-foot")).to_have_text("1000 rows(40 shown)")

    redraw(page, server, repo, "A message that draws the page again.")
    expect(old.locator("[data-rl=output-fold]")).to_have_text("Show less")
    assert not cut(old) and cut(new)

    old.locator("[data-rl=output-fold]").click()
    expect(old.locator("[data-rl=output-fold]")).to_have_text(show_all)
    assert cut(old)
    new.locator("[data-rl=output-fold]").click()
    expect(new.locator("[data-rl=output-table] [data-rl=differs]")).to_have_text(cases.PRICES_201_CENTS)

    wide = message(page, "Wide and long.").locator("[data-rl=output]")
    expect(wide.locator("[data-rl=output-fold]")).to_have_count(1)
    assert cut(wide)
    sideways = wide.locator(".rl-out-body")
    sideways.hover()
    page.mouse.wheel(80, 0)
    until(lambda: sideways.evaluate("(el) => el.scrollLeft") > 0)
    assert sideways.evaluate("(el) => el.scrollWidth > el.clientWidth")

    compared = message(page, "A thousand prices.").locator("[data-rl=outputs]")
    compared.locator("[data-rl=output-view][data-view=diff]").click()
    diff_fold = compared.locator("[data-rl=diff-fold]")
    expect(diff_fold).to_have_text(re.compile(r"^Show all \d+ lines$"))
    lines = compared.locator(".rl-diff-body")
    assert lines.evaluate("(el) => el.scrollHeight > el.clientHeight + 1")
    diff_fold.click()
    expect(diff_fold).to_have_text("Show less")
    assert lines.evaluate("(el) => el.scrollHeight <= el.clientHeight + 1")


PARTS_DOC = "\n".join(["# Lines\n", "Text before.\n", sql("SELECT 42 AS answer;", output(cases.ONE_VALUE, V156), output(cases.ONE_VALUE, V201)), "Text after.\n"])


def lines_of(text: str, first: str, last: str, after: int = 0) -> tuple[int, int]:
    """The lines, counted from 1, from the first line that is first, from line after on, to the next line that is last."""
    rows = text.splitlines()
    start = next(n for n in range(after, len(rows)) if rows[n] == first)
    end = next(n for n in range(start + 1, len(rows)) if rows[n] == last)
    return start + 1, end + 1


def test_a_block_and_each_output_have_lines_of_their_own(repo, redline, server, note, page):
    g.commit_files(repo.worktree, {"parts.md": PARTS_DOC}, "Add a block with two outputs")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    code = lines_of(PARTS_DOC, "```sql run", "```")
    first = lines_of(PARTS_DOC, "```output v1", "```")
    second = lines_of(PARTS_DOC, "```output v1", "```", first[1])
    head = g.head(repo.worktree)
    server.new_thread(repo.name, 1, path="parts.md", side="new", lines=(code[0] + 1, code[0] + 1), commit=head, body="On the code.")
    server.new_thread(repo.name, 1, path="parts.md", side="new", lines=(second[0] + 1, second[0] + 1), commit=head, body="On the second output.")
    review(page, server, repo, "files")

    card = shown_file(page, "parts.md", "rendered")
    block_ = runnable(card)
    plus = card.locator(".hovertool [data-act=block-comment]")
    covered = []
    for part in (block_.locator(".rl-run-code"), block_.locator("[data-rl=output]").nth(0), block_.locator("[data-rl=output]").nth(1)):
        part.hover()
        expect(plus).to_be_visible()
        covered.append((int(plus.get_attribute("data-from") or 0), int(plus.get_attribute("data-to") or 0)))
    assert covered == [code, first, second]

    after = block_.evaluate("(b) => { const next = b.nextElementSibling; return next && next.matches('.flow-items') ? Array.from(next.querySelectorAll('[data-rl=thread]'), (t) => t.textContent.includes('On the code.') ? 'code' : 'output') : null; }")
    assert sorted(after or []) == ["code", "output"]
    expect(block_.locator("[data-rl=thread]")).to_have_count(0)

    block_.locator(".rl-run-code").hover()
    plus.click()
    composer = card.locator("[data-rl=composer]")
    expect(composer).to_contain_text(f"Lines {code[0]} to {code[1]}")
    composer.locator("[data-act=cmp-suggest]").click()
    suggestion = composer.locator("textarea").input_value()
    assert "SELECT 42 AS answer;" in suggestion and "duckdb:" not in suggestion


MARKUP_HEADER = ['duckdb: <img src=x onerror="window.pwned=1">', "python: <script>window.pwned=2</script>", "packages: <b onmouseover=window.pwned=3>bold</b> 1, \"quoted\" & 'single'", "extensions: <img src=x onerror=window.pwned=4>", "exit: <img src=x onerror=window.pwned=5>", "stopped: <img src=x onerror=window.pwned=6>"]
MARKUP_TEXTS = ['<img src=x onerror="window.pwned=1">', "<script>window.pwned=2</script>", "<b onmouseover=window.pwned=3>bold</b> 1", "\"quoted\" & 'single'", "<img src=x onerror=window.pwned=4>", "exit <img src=x onerror=window.pwned=5>", "stopped: <img src=x onerror=window.pwned=6>"]
MARKUP_DOC = "\n".join(
    [
        "Markup everywhere.\n",
        sql("SELECT 1;", output(cases.MARKUP, *MARKUP_HEADER), output(cases.MARKUP.replace("single", "<i>double</i>"), V201), info="sql run x.sql"),
        python("print(1)", info="python run <img/src=x/onerror=window.pwned=7>"),
        block("output <img/src=x/onerror=window.pwned=8>", "x"),
    ]
)


def test_markup_in_blocks_and_outputs_shows_as_text_and_runs_nothing(repo, redline, server, note, page):
    g.commit_files(repo.worktree, {"markup.md": MARKUP_DOC}, "Add markup in blocks")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + MARKUP_DOC))
    conversation(repo, redline, note, MARKUP_DOC)

    def runs_nothing(scope) -> None:
        compared = scope.locator("[data-rl=outputs]")
        for view in ("side", "diff"):
            compared.locator(f"[data-rl=output-view][data-view={view}]").click()
            expect(compared).to_have_attribute("data-view", view)
            if view == "side":
                expect(compared.locator("[data-rl=output]")).to_have_count(2)
                for words in MARKUP_TEXTS:
                    expect(compared.locator("[data-rl=output] .rl-out-head").nth(0)).to_contain_text(words)
                expect(compared.locator("[data-rl=output-table] th .rl-name").nth(0)).to_have_text("<script>window.pwned=2</script>")
                expect(compared.locator("[data-rl=output-table] td").nth(0)).to_have_text('<img src=x onerror="window.pwned=1">')
                compared.locator("[data-rl=output-as][data-as=text]").nth(1).click()
                expect(compared.locator("[data-rl=output-text]")).to_contain_text("<i>double</i>")
            else:
                expect(compared.locator("[data-rl=output-diff]")).to_contain_text("<i>double</i>")
        expect(scope.locator("[data-rl=run-config]").nth(0)).to_have_text('<img src=x onerror="window.pwned=1">')
        expect(scope.locator("[data-rl=block-note]")).to_have_text(
            [
                "This block does not run: " + cases.plain_name("<img/src=x/onerror=window.pwned=7>") + ".",
                "An output block of version <img/src=x/onerror=window.pwned=8>, which this page does not read, so it is shown as it is.",
            ]
        )
        expect(scope.locator("img, script, [onerror], [onmouseover]")).to_have_count(0)
        expect(scope.locator("b, i", has_text=re.compile(r"bold|double"))).to_have_count(0)

    review(page, server, repo)
    runs_nothing(page.locator(".desc-inner"))
    runs_nothing(message(page, "Markup everywhere."))
    review(page, server, repo, "files")
    runs_nothing(shown_file(page, "markup.md", "rendered").locator(".ren-inner"))
    page.wait_for_timeout(300)
    assert page.evaluate("() => window.pwned") is None


def test_a_row_that_came_or_went_is_marked_whole(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    conversation(repo, redline, note, "A row more.\n\n" + sql("SELECT p FROM prices;", output(cases.ROUNDED_156, V156), output(cases.ROW_ADDED, V201)))
    review(page, server, repo)

    cells = core(page, "return args[0].map(([a, b]) => R.differentCells(R.readBox(a), R.readBox(b)).rows);", [[cases.ROUNDED_201, cases.ROW_ADDED], [cases.ROUNDED_156, cases.ROW_ADDED], [cases.ROW_ADDED, cases.ROUNDED_201]])

    assert cells[0] == [[False, False], [False, False], [True, True], [False, False], [False, False]]
    assert cells[1] == [[False, True], [False, False], [True, True], [False, False], [False, True]]
    assert cells[2] == [[False, False], [False, False], [False, False], [False, False]]
    new = message(page, "A row more.").locator("[data-rl=output]").nth(1)
    expect(new.locator("[data-rl=output-table] [data-rl=differs]")).to_have_text(["2.67", "0.5", "0.5", "0.01"])


def test_a_long_diff_marks_only_what_changed(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    conversation(repo, redline, note, "Fifteen hundred prices.\n\n" + sql("SELECT (i + 0.5) / 100 AS price, round(price, 2) AS cents FROM range(1500) t(i);", output(cases.PRICES_LONG_156, V156), output(cases.PRICES_LONG_201, V201)))
    review(page, server, repo)
    old, new = cases.PRICES_LONG_156.splitlines(), cases.PRICES_LONG_201.splitlines()
    changed = [n for n, (a, b) in enumerate(zip(old, new, strict=True)) if a != b]
    apart = "".join(f"a{n:05d}\n" for n in range(9300)), "".join(f"b{n:05d}\n" for n in range(9300))
    scattered = "".join(f"line {n:05d}\n" for n in range(9300)), "".join(f"line {n:05d}{'!' if n % 7 == 0 else ''}\n" for n in range(9300))

    ops = core(page, "return R.diffLines(args[0], args[1]);", cases.PRICES_LONG_156, cases.PRICES_LONG_201)
    cells = core(page, "return R.differentCells(R.readBox(args[0]), R.readBox(args[1])).rows.map((row) => row.map(Number).join(''));", cases.PRICES_LONG_156, cases.PRICES_LONG_201)
    timed = core(page, "return args[0].map(([a, b]) => { const start = performance.now(); const ops = R.diffLines(a, b); return [performance.now() - start, ops.filter(([op]) => op === 'same').length]; });", [apart, scattered])

    assert len(changed) == 649
    assert [line for op, line in ops if op == "del"] == [old[n] for n in changed]
    assert [line for op, line in ops if op == "add"] == [new[n] for n in changed]
    assert sum(op == "same" for op, _ in ops) == len(old) - len(changed)
    assert sorted(set(cells)) == ["00", "01"] and cells.count("01") == 649
    assert len(apart[0]) > 64_000 and timed[0][1] == 0 and timed[0][0] < 5000
    assert timed[1][1] == 9300 - len(range(0, 9300, 7)) and timed[1][0] < 5000
    shown = message(page, "Fifteen hundred prices.").locator("[data-rl=output]").nth(1)
    shown.locator("[data-rl=output-fold]").click()
    expect(shown.locator("[data-rl=output-table] tbody tr")).to_have_count(1500)
    expect(shown.locator("[data-rl=output-table] [data-rl=differs]")).to_have_count(649)


def test_a_diff_finds_a_short_difference_in_long_texts_whatever_their_lines(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    review(page, server, repo)
    same = ["same"] * 800
    one, other = cases.lines("first", *same, "last"), cases.lines("FIRST", *same, "LAST")
    tables = cases.many_rows(["first", *same, "last"]), cases.many_rows(["FIRST", *same, "LAST"])
    # A run keeps 64 KiB of each part: lines that repeat with a few changed among them, texts that share no line, and
    # texts that share every line in another order.
    rows = [f"row{n % 7}" for n in range(16400)]
    changed = {n * 1500 for n in range(10)}
    few = cases.lines(*rows), cases.lines(*(f"x{n}" if n in changed else row for n, row in enumerate(rows)))
    apart = cases.lines(*(["a"] * 16000)), cases.lines(*(["b"] * 16000))
    turned = cases.lines(*(f"{n:05d}" for n in range(9000))), cases.lines(*(f"{n:05d}" for n in reversed(range(9000))))

    ops = core(page, "return R.diffLines(args[0], args[1]);", one, other)
    cells = core(page, "return R.differentCells(R.readBox(args[0]), R.readBox(args[1])).rows.map((row) => row.map(Number).join(''));", *tables)
    timed = core(page, "return args[0].map(([a, b]) => { const start = performance.now(); const ops = R.diffLines(a, b); return [performance.now() - start, ops.filter(([op]) => op === 'same').length, ops.length]; });", [few, apart, turned])

    assert ops == [["del", "first"], ["add", "FIRST"], *[["same", "same"]] * 800, ["del", "last"], ["add", "LAST"]]
    assert [n for n, row in enumerate(cells) if row != "0"] == [0, 801]
    assert len(few[0]) > 64 * 1024 and timed[0][1:] == [16400 - 10, 16400 + 10]
    assert timed[1][1:] == [0, 32000]
    assert timed[2][2] == 18000 - timed[2][1]
    assert [ms for ms, _, _ in timed if ms >= 5000] == []


def test_the_diff_view_and_the_split_keep_the_lines_of_each_output(repo, redline, server, note, page):
    doc = "\n".join(["# Lines\n", FILLER + "\n", sql("SELECT round(2.675, 2);", output(cases.ROUNDED_156, V156), output(cases.ROUNDED_201, V201)), FILLER + "\n"])
    g.commit_files(repo.worktree, {"parts.md": doc}, "Add a block with two outputs between long paragraphs")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    first = lines_of(doc, "```output v1", "```")
    second = lines_of(doc, "```output v1", "```", first[1])
    server.new_thread(repo.name, 1, path="parts.md", side="new", lines=(second[0] + 1, second[0] + 1), commit=g.head(repo.worktree), body="On the second output.")
    review(page, server, repo, "files")

    card = shown_file(page, "parts.md", "split")
    rendered = card.locator("[data-rl=split-rendered]")
    badge = card.locator("[data-rl=split-badge]")
    later = runnable(rendered).locator("[data-rl=output]").nth(1)
    expect(badge).to_have_count(1)
    later.scroll_into_view_if_needed()
    until(lambda: abs(top(badge) - top(later)) <= 4)

    compared = runnable(rendered).locator("[data-rl=outputs]")
    compared.locator("[data-rl=output-view][data-view=diff]").click()
    diff = compared.locator("[data-rl=output-diff]")
    expect(diff).to_have_attribute("data-ls", str(first[0]))
    expect(diff).to_have_attribute("data-le", str(second[1]))
    until(lambda: abs(top(badge) - top(diff)) <= 4)
    source = card.locator("[data-rl=split-source]")
    source.evaluate("(pane, line) => { const row = pane.querySelector(`tr[data-new='${line}']`); pane.scrollTop += row.getBoundingClientRect().top - pane.getBoundingClientRect().top; }", first[0])
    until(lambda: abs(top(diff) - top(rendered)) <= 3)

    card.locator("[data-rl=view][data-view=rendered]").click()
    shown = runnable(card.locator(".ren-inner")).locator("[data-rl=output-diff]")
    shown.hover()
    plus = card.locator(".hovertool [data-act=block-comment]")
    expect(plus).to_be_visible()
    assert (plus.get_attribute("data-from"), plus.get_attribute("data-to")) == (str(first[0]), str(second[1]))


def top(locator) -> float:
    """How far down the view the element starts, or not a number while it is being drawn again."""
    found = locator.bounding_box()
    return found["y"] if found else float("nan")


def kept(locator) -> bool:
    """Whether the element is the one marked before, and not one drawn again in its place."""
    return locator.evaluate("(el) => el.dataset.keptMark === 'kept'")


def mark(locator) -> None:
    locator.evaluate("(el) => { el.dataset.keptMark = 'kept'; }")


LONG_DOC = "\n".join(
    [
        "# Long\n",
        FILLER + "\n",
        sql("SELECT round(2.675, 2);", output(cases.ROUNDED_156, V156), output(cases.ROUNDED_201, V201)),
        FILLER + "\n",
        sql("SELECT (i + 0.5) / 100 AS price, round(price, 2) AS cents FROM range(1000) t(i);", output(cases.PRICES_156, V156)),
        FILLER + "\n",
    ]
)


def test_choosing_a_view_draws_only_the_block_again(repo, redline, server, note, page):
    g.commit_files(repo.worktree, {"long.md": LONG_DOC}, "Add a long file")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    review(page, server, repo, "files")

    card = shown_file(page, "long.md", "rendered")
    inner = card.locator(".ren-inner")
    mark(inner)
    blocks = runnable(inner)
    blocks.nth(0).locator("[data-rl=output-view][data-view=diff]").click()
    expect(blocks.nth(0).locator("[data-rl=output-diff]")).to_be_visible()
    blocks.nth(1).locator("[data-rl=output-fold]").click()
    expect(blocks.nth(1).locator("[data-rl=output-fold]")).to_have_text("Show less")
    blocks.nth(1).locator("[data-rl=output-as][data-as=text]").click()
    expect(blocks.nth(1).locator("[data-rl=output-text]")).to_be_visible()
    assert kept(inner)

    card.locator("[data-rl=edit-file]").click()
    preview = page.locator("[data-rl=editor] .de-preview")
    shown = runnable(preview).nth(0)
    shown.locator("[data-rl=outputs]").scroll_into_view_if_needed()
    mark(preview)
    before = preview.evaluate("(el) => el.scrollTop")
    assert before > 0
    shown.locator("[data-rl=output-view][data-view=stack]").click()
    expect(shown.locator("[data-rl=outputs]")).to_have_attribute("data-view", "stack")
    shown.locator("[data-rl=output]").nth(1).locator("[data-rl=output-as][data-as=text]").click()
    expect(shown.locator("[data-rl=output-text]")).to_have_count(1)
    assert kept(preview) and preview.evaluate("(el) => el.scrollTop") == before
    page.locator("[data-act=modal-close]").first.click()

    review(page, server, repo)
    page.locator('textarea.cmp-text[data-key="conv"]').fill(LONG_DOC)
    page.locator('[data-act=cmp-tab][data-key="conv"][data-tab=preview]').click()
    composer = page.locator('[data-rl=composer][data-key="conv"]')
    written = runnable(composer).nth(0)
    written.locator("[data-rl=outputs]").scroll_into_view_if_needed()
    mark(composer)
    where = top(written)
    written.locator("[data-rl=output-view][data-view=diff]").click()
    expect(written.locator("[data-rl=output-diff]")).to_be_visible()
    assert kept(composer) and abs(top(written) - where) <= 1


def test_a_folded_diff_builds_only_what_it_shows(repo, redline, server, note, page):
    # A line more on one side pairs no line with another, so that each is escaped whole.
    hidden = [f"hidden {n}" for n in range(400)]
    one, other = cases.lines("shown a", *hidden), cases.lines("shown b", *(f"{line} zq" for line in hidden), "hidden more zq")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    conversation(repo, redline, note, "Folded.\n\n" + sql("SELECT 1;", output(one, V156), output(other, V201)))
    review(page, server, repo)
    compared = message(page, "Folded.").locator("[data-rl=outputs]")
    expect(compared).to_have_attribute("data-view", "side")
    count = """() => {
      const replace = String.prototype.replace;
      window.builtHidden = 0;
      String.prototype.replace = function (...args) {
        const text = String(this);
        if (text.startsWith("hidden") && text.endsWith("zq")) window.builtHidden += 1;
        return replace.apply(this, args);
      };
    }"""
    page.evaluate(count)

    compared.locator("[data-rl=output-view][data-view=diff]").click()
    fold = compared.locator("[data-rl=diff-fold]")
    expect(fold).to_have_text(re.compile(r"^Show all \d+ lines$"))
    expect(compared.locator("[data-rl=output-diff] .rl-diff-line")).to_have_count(30)
    assert page.evaluate("() => window.builtHidden") == 0

    fold.click()
    expect(fold).to_have_text("Show less")
    assert page.evaluate("() => window.builtHidden") > 0


def test_what_a_run_prints_is_kept_as_text(repo, redline, server, note, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    review(page, server, repo)

    kept = core(page, "return args[0].map((text) => R.printable(text));", [printed for _, printed, _ in cases.PRINTED])

    assert {name: got for (name, _, expected), got in zip(cases.PRINTED, kept, strict=True) if got != expected} == {}
