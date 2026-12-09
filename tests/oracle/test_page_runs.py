"""Rules 78 to 82 in the page. Run on a runnable block runs its script on what its picker chose, one run for each,
shows each run as it goes with Cancel, and puts the outputs where the block stands: into a text being written, in
place of the outputs that stood there; to this reader alone on a posted comment, with Post as a reply, or in a
Markdown file, with Keep as a suggested edit. Someone else's code asks first, a run specification is made from a
block, and every request about runs carries the key that the page asks for once. A composer says how to run and runs
from its Write tab, a comment on a code block of a text offers a copy of it that runs, a suggestion says that it
never runs, and a spinner drawn anew goes on turning.

The DuckDB programs and uv are stand-ins from runfixtures, so that no test fetches or builds anything, except in the
tests on the real DuckDB programs of the machine, which hold DuckDB to 1 GB and two threads."""

import json
import re
import sys
import time

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import statefixtures as sf
import system
from conftest import AGENT
from outputcases import block
from runfixtures import (
    REAL_VERSIONS,
    SMALL_SQL,
    bin_with,
    executable,
    finished,
    keyed,
    make_venv,
    real_duckdb,
    run_environment,
    runs_root,
    standin_duckdb,
    standin_uv,
    started,
    state,
)

expect.set_options(timeout=15_000)

WIDTH, HEIGHT = 1500, 950
FENCE = "`" * 3
PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
INSTALLED = {"source": "installed", "version": "1.5.6"}
NEWER = {"source": "installed", "version": "2.0.1"}
VENV = {"source": "venv"}
CONV = '[data-cd=composer][data-key="conv"]'
PRIVATE = "Only you see it, and it is gone when you reload the page."


def output(*rows: str) -> str:
    return block("output v1", *rows)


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
    """A page whose errors fail the test."""
    context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT})
    errors: list[str] = []
    made = context.new_page()
    made.on("pageerror", lambda error: errors.append(str(error)))
    yield made
    context.close()
    assert errors == []


@pytest.fixture(autouse=True)
def nothing_left(start_server):
    """After each test, whose runs have all ended, its servers keep no folder of a run and no process works in one;
    the servers then stop, as start_server stops them."""
    yield
    root = runs_root()
    deadline = time.monotonic() + 10
    while True:
        folders = sorted(str(p) for p in root.glob("*/run-*")) if root.is_dir() else []
        working = sorted(str(pid) for pid in system.working_in(root))
        if (not folders and not working) or time.monotonic() > deadline:
            break
        time.sleep(0.1)
    assert (folders, working) == ([], [])


def installed(isolated, *versions: str) -> None:
    """Stand-in DuckDB programs of the versions, installed in the test's home folder."""
    for version in versions:
        standin_duckdb(isolated.home / ".duckdb" / "cli" / version / "duckdb", version)


def serve(start_server, tmp_path, *, uv=True, **overrides):
    """A server that runs code, with a stand-in uv first on its path, the one given, or no uv at all."""
    if uv is None:
        return start_server(run_environment(tmp_path, PATH=str(bin_with(tmp_path / "bin", "git")), **overrides))
    folder = standin_uv(tmp_path / "uv-bin") if uv is True else uv
    return start_server(run_environment(tmp_path, path=(folder,), **overrides))


def knows_the_key(page) -> None:
    """Gives the page the key, as a reader did before in this browser."""
    page.add_init_script(f"localStorage.setItem('coduck.key', {json.dumps(keyed()['X-Coduck-Key'])})")


def review(page, server, name: str, tab: str | None = None) -> None:
    page.goto(server.url(f"/reviews/{name}"))
    expect(page.locator("[data-cd=review-head]")).to_be_visible()
    if tab:
        page.locator(f"[data-cd=tab][data-tab={tab}]").click()


def runnable(scope):
    return scope.locator("[data-cd=runnable]")


def message(page, words: str):
    return page.locator("[data-cd=message]", has_text=words)


def on_attr(on: dict) -> str:
    return json.dumps(on, separators=(",", ":"))


def picker(page):
    return page.locator("[data-cd=run-picker]")


def choice(page, on: dict):
    return picker(page).locator(f"[data-cd=run-choice][data-on='{on_attr(on)}']")


def choose(page, scope, *ons: dict) -> None:
    """Opens the picker of the block in scope and checks exactly what is given."""
    scope.locator("[data-cd=run-pick]").click()
    expect(picker(page).locator("[data-cd=run-choice]").first).to_be_visible()
    boxes = picker(page).locator("[data-cd=run-choice]")
    for n in range(boxes.count()):
        box = boxes.nth(n)
        want = json.loads(box.get_attribute("data-on") or "{}") in ons
        if box.is_checked() != want:
            box.set_checked(want)
            expect(box).to_be_checked(checked=want)


def pick(page, scope, *ons: dict) -> None:
    """Runs the block in scope on exactly what is given, chosen in its picker."""
    choose(page, scope, *ons)
    picker(page).locator("[data-cd=run-start]").click()
    expect(picker(page)).to_have_count(0)


def write_tab(page, key: str = "conv"):
    page.locator(f'[data-act=cmp-tab][data-key="{key}"][data-tab=write]').click()
    return page.locator(f'textarea.cmp-text[data-key="{key}"]')


def preview_tab(page, key: str = "conv"):
    page.locator(f'[data-act=cmp-tab][data-key="{key}"][data-tab=preview]').click()
    return page.locator(f'[data-cd=composer][data-key="{key}"] .cmp-preview')


def outputs_of(page, text: str) -> list:
    """Each runnable block of the text with its outputs, as the page reads them: the header fields and the text."""
    return page.evaluate("(text) => window.CoDuck.readRunBlocks(text).map((b) => [b.code, b.outputs.map((o) => [o.fields, o.text])])", text)


def answer_yes(page) -> None:
    dialog = page.locator("[data-cd=trust-dialog]")
    expect(dialog).to_be_visible()
    dialog.locator("[data-cd=trust-run]").click()
    expect(dialog).to_have_count(0)


def test_run_in_a_comment_being_written_puts_the_output_into_the_text(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6", "2.0.1")
    make_venv(repo.worktree / ".venv")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    colours = "echo \x1b[1;32mone\x1b[0m"
    written = "Two runs.\n\n" + block("sql run", colours) + "\n" + output("duckdb: 0.0.1", "", "old") + "\n" + output("duckdb: 0.0.2", "", "older") + "\nAfter.\n"

    page.locator(f"{CONV} textarea").fill(written)
    shown = runnable(preview_tab(page))
    pick(page, shown, INSTALLED, NEWER)
    expect(shown.locator("[data-cd=output]")).to_have_count(2)
    expect(shown.locator("[data-cd=run-config]")).to_have_text(["1.5.6", "2.0.1"])
    area = write_tab(page)

    assert area.input_value() == "Two runs.\n\n" + block("sql run", colours) + "\n" + output("duckdb: 1.5.6 (standin)", "", "one") + "\n" + output("duckdb: 2.0.1 (standin)", "", "one") + "\nAfter.\n"
    assert server.drafts(name) == []

    page.locator("[data-cd=note-add]").click()
    script = block("python run calc.py", "raise ValueError('no')") + "\nBetween.\n\n" + block("python run calc.py", "print(2)")
    page.locator("[data-cd=note-text]").fill(script)
    parts = runnable(page.locator("[data-cd=note-preview]"))
    expect(parts).to_have_count(2)
    parts.nth(1).locator("[data-cd=run-block]").click()
    expect(parts.nth(1).locator("[data-cd=output]")).to_have_count(1)
    text = page.locator("[data-cd=note-text]").input_value()
    (first, raised), (second, after) = outputs_of(page, text)

    assert [first, second] == ["raise ValueError('no')\n", "print(2)\n"]
    assert raised[0][0] == [["python", PYTHON], ["exit", "1"]] and "ValueError: no" in raised[0][1]
    assert after == [[[["python", PYTHON], ["stopped", "not run, part 1 raised ValueError"]], ""]]
    assert text.startswith(block("python run calc.py", "raise ValueError('no')") + "\n" + FENCE + "output v1\n")


def test_shift_enter_runs_the_block_under_the_caret(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    make_venv(repo.worktree / ".venv")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    go = tmp_path / "go"
    code = f"echo caret\nwait for {go}"
    written = "Before.\n\n" + block("sql run", code) + "\nAfter."
    area = page.locator(f"{CONV} textarea")
    area.fill(written)

    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", written.index("caret"))
    page.keyboard.press("Shift+Enter")
    strip = page.locator(f"{CONV} [data-cd=run-strip]")
    expect(strip.locator("[data-cd=run-row]")).to_have_attribute("data-phase", "running")
    expect(strip.locator("[data-cd=run-lines]")).to_have_text("caret")
    assert area.input_value() == written
    go.touch()
    expect(area).to_have_value(re.compile("duckdb: 1.5.6"))
    assert area.input_value() == "Before.\n\n" + block("sql run", code) + "\n" + output("duckdb: 1.5.6 (standin)", "", "caret") + "\nAfter."
    expect(strip.locator("[data-cd=run-row]")).to_have_count(0)

    now = area.input_value()
    area.evaluate("(ta) => { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }")
    page.keyboard.press("Shift+Enter")
    expect(area).to_have_value(now + "\n")
    expect(strip.locator("[data-cd=run-row]")).to_have_count(0)

    page.locator(f"{CONV} [data-cd=insert-python]").click()
    expect(area).to_have_value(now + "\n\n" + block("python run", ""))
    assert area.evaluate("(ta) => [ta.selectionStart, ta.selectionEnd]") == [len(now) + 2 + len(FENCE + "python run\n")] * 2
    page.keyboard.type("print(6 * 7)")
    page.keyboard.press("Shift+Enter")
    expect(area).to_have_value(re.compile(r"\n\n42\n" + FENCE + r"\n$"))
    assert area.input_value() == now + "\n\n" + block("python run", "print(6 * 7)") + "\n" + output(f"python: {PYTHON}", "", "42")


def test_a_run_on_a_posted_comment_is_private_and_can_be_posted_as_a_reply(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "echo described"))))
    server = serve(start_server, tmp_path)
    mine = "Mine.\n\n" + block("sql run", "echo private")
    line = 1
    tid = server.new_thread(name, path="doc.md", side="new", lines=(line, line), commit=g.head(repo.worktree), body=mine)
    knows_the_key(page)
    review(page, server, name, "files")

    posted = runnable(message(page, "Mine."))
    posted.locator("[data-cd=run-block]").click()
    result = posted.locator("[data-cd=run-result]")
    expect(result.locator("[data-cd=output-text]")).to_have_text("private")
    expect(result.locator("[data-cd=run-private]")).to_have_text(PRIVATE)
    expect(result.locator("[data-cd=run-reply]")).to_be_visible()
    assert [e["body"] for e in server.thread(name, tid)["events"] if e["type"] == "message"] == [mine]
    assert server.drafts(name) == []

    review(page, server, name, "files")
    expect(runnable(message(page, "Mine."))).to_have_count(1)
    expect(page.locator("[data-cd=run-result]")).to_have_count(0)

    posted.locator("[data-cd=run-block]").click()
    expect(result.locator("[data-cd=output-text]")).to_have_text("private")
    result.locator("[data-cd=run-reply]").click()
    expect(result).to_have_count(0)
    replies = server.drafts(name)
    assert [(d["kind"], d["thread"]) for d in replies] == [("reply", tid)]
    assert replies[0]["body"] == "Ran my block again on duckdb 1.5.6:\n\n" + block("sql run", "echo private") + "\n" + output("duckdb: 1.5.6 (standin)", "", "private")
    assert [e["body"] for e in server.thread(name, tid)["events"] if e["type"] == "message"] == [mine]

    review(page, server, name)
    described = runnable(page.locator(".desc-inner"))
    described.locator("[data-cd=run-block]").click()
    answer_yes(page)
    expect(described.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("described")
    expect(described.locator("[data-cd=run-reply], [data-cd=run-keep]")).to_have_count(0)
    described.locator("[data-cd=run-discard]").click()
    expect(described.locator("[data-cd=run-result]")).to_have_count(0)


GUIDE = "# Guide\n\n" + block("sql run", "echo kept") + "\n" + output("duckdb: 0.1.0", "", "old") + "\nThe end.\n"


def test_a_run_in_a_file_can_be_kept_as_a_suggested_edit(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"guide.md": GUIDE}, "Add the guide")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name, "files")

    card = page.locator('[data-cd=file][data-path="guide.md"]')
    card.locator("[data-cd=view][data-view=rendered]").click()
    shown = runnable(card.locator(".ren-inner"))
    shown.locator("[data-cd=run-block]").click()
    answer_yes(page)
    result = shown.locator("[data-cd=run-result]")
    expect(result.locator("[data-cd=output-text]")).to_have_text("kept")
    expect(result.locator("[data-cd=run-private]")).to_have_text("Only you see it, and it is gone when you reload the page; the file does not change.")
    expect(shown.locator(":scope > [data-cd=outputs] [data-cd=output-text]")).to_have_text("old")
    assert server.drafts(name) == []

    result.locator("[data-cd=run-keep]").click()
    expect(card.locator("[data-cd=edit-draft]")).to_have_count(1)
    expect(page.locator("[data-cd=run-result]")).to_have_count(0)
    drafts = server.drafts(name)
    assert [(d["kind"], d["path"]) for d in drafts] == [("edit", "guide.md")]
    assert drafts[0]["text"] == "# Guide\n\n" + block("sql run", "echo kept") + "\n" + output("duckdb: 1.5.6 (standin)", "", "kept") + "\nThe end.\n"
    assert (repo.worktree / "guide.md").read_text() == GUIDE


def test_running_shows_progress_and_cancel_stops_it(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    make_venv(repo.worktree / ".venv")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    hold, go = tmp_path / "hold", tmp_path / "go"
    release = standin_duckdb(tmp_path / "uv-cache" / "duckdb_cli" / "duckdb", "1.5.3")
    server = serve(start_server, tmp_path, uv=standin_uv(tmp_path / "uv-bin", release=release, hold=hold))
    knows_the_key(page)
    review(page, server, name)
    code = f"echo first\nwait for {go}"
    page.locator(f"{CONV} textarea").fill(block("sql run", code))
    shown = runnable(preview_tab(page))

    choose(page, shown)
    picker(page).locator("[data-cd=run-version]").fill("1.5.3")
    picker(page).locator("[data-cd=run-version-add]").click()
    expect(choice(page, {"source": "release", "version": "1.5.3"})).to_be_checked()
    picker(page).locator("[data-cd=run-start]").click()
    row = shown.locator("[data-cd=run-row]")
    expect(row).to_have_attribute("data-phase", "fetching")
    expect(row.locator("[data-cd=run-phase]")).to_contain_text("Fetching through uv")
    expect(row.locator("[data-cd=run-time]")).to_have_text(re.compile(r"^\d+ s$"))
    expect(row.locator("[data-cd=run-prepare]")).to_contain_text("Downloading duckdb-cli")
    expect(shown.locator("[data-cd=run-block]")).to_have_text("Running")
    hold.touch()
    expect(row).to_have_attribute("data-phase", "running")
    expect(row.locator("[data-cd=run-lines]")).to_have_text("first")
    expect(row.locator("[data-cd=run-time]")).to_have_text(re.compile(r"^\d+(\.\d)? s of 60 s$"))
    shown.locator("[data-cd=run-block]").click()
    expect(row).to_have_count(1)
    row.locator("[data-cd=run-cancel]").click()
    expect(shown.locator("[data-cd=output]")).to_have_count(1)
    (_, outs), = outputs_of(page, write_tab(page).input_value())
    assert outs[0][1] == "first\n"
    assert re.fullmatch(r"cancelled at \d+(\.\d)? s", dict(outs[0][0])["stopped"])
    assert dict(outs[0][0])["duckdb"] == "1.5.3 (standin)"

    stubborn = "import signal, time\nsignal.signal(signal.SIGTERM, lambda *_: print('asked to end', flush=True))\nprint('first', flush=True)\ntime.sleep(60)"
    page.locator(f"{CONV} textarea").fill(block("python run", stubborn))
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    row = shown.locator("[data-cd=run-row]")
    expect(row.locator("[data-cd=run-lines]")).to_have_text("first")
    row.locator("[data-cd=run-cancel]").click()
    expect(row).to_have_attribute("data-phase", "stopping")
    expect(row.locator("[data-cd=run-cancel]")).to_have_text("Stopping")
    expect(row.locator("[data-cd=run-lines]")).to_have_text(re.compile(r"^first\nasked to end"))
    expect(shown.locator("[data-cd=output]")).to_have_count(1, timeout=30_000)
    (_, outs), = outputs_of(page, write_tab(page).input_value())
    assert outs[0][1].startswith("first\nasked to end\n") and dict(outs[0][0])["stopped"].startswith("cancelled at")


def test_more_than_two_configurations_wait_their_turn(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.4.4", "1.5.6", "2.0.1")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    go = tmp_path / "go"
    page.locator(f"{CONV} textarea").fill(block("sql run", f"echo turn\nwait for {go}"))
    shown = runnable(preview_tab(page))

    pick(page, shown, {"source": "installed", "version": "1.4.4"}, INSTALLED, NEWER)
    rows = shown.locator("[data-cd=run-row]")
    expect(rows).to_have_count(3)
    expect(rows.nth(1)).to_have_attribute("data-phase", "running")
    expect(rows.nth(0)).to_have_attribute("data-phase", "running")
    expect(rows.nth(2)).to_have_attribute("data-phase", "queued")
    expect(rows.nth(2).locator("[data-cd=run-phase]")).to_have_text("Waits for its turn: two runs go at once")
    go.touch()
    expect(shown.locator("[data-cd=output]")).to_have_count(3)
    expect(shown.locator("[data-cd=run-config]")).to_have_text(["1.4.4", "1.5.6", "2.0.1"])


def test_a_run_waits_while_the_server_runs_two(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    go = tmp_path / "go"
    others = [started(server, name, "sql", [f"wait for {go}"], INSTALLED, file=f"other-{n}.sql") for n in (1, 2)]
    knows_the_key(page)
    review(page, server, name)
    written = block("sql run", "echo waited")
    page.locator(f"{CONV} textarea").fill(written)
    shown = runnable(preview_tab(page))
    elsewhere = page.locator("[data-cd=other-runs] [data-cd=other-run]")
    expect(elsewhere).to_have_count(2)
    expect(elsewhere.nth(0)).to_contain_text("other-1.sql")

    shown.locator("[data-cd=run-block]").click()
    row = shown.locator("[data-cd=run-row]")
    expect(row).to_have_attribute("data-phase", "waiting")
    expect(row.locator("[data-cd=run-phase]")).to_have_text("Waits for its turn: the server runs two at once, and starts this one when one of them ends")
    elsewhere.nth(0).locator("[data-cd=other-cancel]").click()
    expect(shown.locator("[data-cd=output-text]")).to_have_text("waited")
    expect(elsewhere).to_have_count(1)
    assert finished(server, others[0])["outcome"] == "stopped"
    go.touch()
    assert finished(server, others[1])["outcome"] == "finished"
    expect(elsewhere).to_have_count(0)


def test_runs_the_page_did_not_start_show_with_cancel(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo before the reload\nsleep 300"))
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=run-row]")).to_have_attribute("data-phase", "running")

    page.reload()
    elsewhere = page.locator("[data-cd=other-runs] [data-cd=other-run]")
    expect(elsewhere).to_have_count(1)
    expect(elsewhere).to_contain_text("DuckDB 1.5.6")
    expect(elsewhere.locator("[data-cd=other-phase]")).to_have_text(re.compile("^Running"))
    expect(page.locator("[data-cd=other-runs]")).to_contain_text("not started by this page")
    elsewhere.locator("[data-cd=other-cancel]").click()
    expect(elsewhere).to_have_count(0)
    assert server.get(f"/api/reviews/{name}/runs", headers=keyed()).json["runs"] == []


def test_someone_elses_code_asks_first(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"guide.md": GUIDE}, "Add the guide")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "-n", "other-agent", "review", "reply", "conversation", note("First of theirs.\n\n" + block("sql run", "echo theirs, first")))
    coduck.ok(repo.worktree, "-n", "other-agent", "review", "reply", "conversation", note("Second of theirs.\n\n" + block("sql run", "echo theirs, second")))
    server = serve(start_server, tmp_path)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Of mine.\n\n" + block("sql run", "echo mine"))
    knows_the_key(page)
    review(page, server, name)
    dialog = page.locator("[data-cd=trust-dialog]")

    own = runnable(message(page, "Of mine."))
    own.locator("[data-cd=run-block]").click()
    expect(own.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("mine")
    expect(dialog).to_have_count(0)

    first = runnable(message(page, "First of theirs."))
    first.locator("[data-cd=run-block]").click()
    expect(dialog).to_contain_text("other-agent")
    expect(dialog).to_contain_text("It runs on this machine as you, with your own permissions")
    expect(dialog.locator("[data-cd=trust-code]")).to_have_text("echo theirs, first")
    dialog.locator("[data-cd=trust-cancel]").click()
    expect(dialog).to_have_count(0)
    expect(first.locator("[data-cd=run-live] > *")).to_have_count(0)

    first.locator("[data-cd=run-block]").click()
    answer_yes(page)
    expect(first.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("theirs, first")
    second = runnable(message(page, "Second of theirs."))
    second.locator("[data-cd=run-block]").click()
    expect(second.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("theirs, second")
    expect(dialog).to_have_count(0)

    page.reload()
    first.locator("[data-cd=run-block]").click()
    expect(first.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("theirs, first")
    expect(dialog).to_have_count(0)

    page.locator("[data-cd=tab][data-tab=files]").click()
    card = page.locator('[data-cd=file][data-path="guide.md"]')
    card.locator("[data-cd=view][data-view=rendered]").click()
    runnable(card).locator("[data-cd=run-block]").click()
    expect(dialog).to_contain_text(AGENT)
    answer_yes(page)
    expect(runnable(card).locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("kept")
    trusted = page.evaluate("() => Object.keys(localStorage).filter((k) => k.startsWith('coduck.trust.')).map((k) => JSON.parse(localStorage.getItem(k)))")
    assert trusted == [["other-agent", AGENT]]


def test_a_specification_is_made_from_a_block_and_used_again(repo, coduck, start_server, note, isolated, tmp_path, page):
    make_venv(repo.worktree / ".venv")
    interpreter = make_venv(tmp_path / "specified", duckdb="2.0.1", packages={"pandas": "2.2.3"}) / "bin" / "python"
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("python run", "import duckdb\nprint('again', duckdb.__version__)"))))
    server = serve(start_server, tmp_path, uv=standin_uv(tmp_path / "uv-bin", interpreter=interpreter))
    knows_the_key(page)
    review(page, server, name)
    code = "import duckdb; import pandas\nimport os\nif False:\n    import annotationlib, compression.zstd\nfrom collections import Counter\nprint(duckdb.__version__, pandas.__version__)"
    page.locator(f"{CONV} textarea").fill(block("python run", code))
    shown = runnable(preview_tab(page))

    choose(page, shown)
    expect(choice(page, VENV)).to_be_visible()
    picker(page).locator("[data-cd=spec-new]").click()
    dialog = page.locator("[data-cd=spec-dialog]")
    expect(dialog.locator("[data-cd=spec-name]")).to_have_value("duckdb 2.0.1 with pandas")
    expect(dialog.locator("[data-cd=spec-python]")).to_have_value("3.13")
    expect(dialog.locator("[data-cd=spec-requirements]")).to_have_value("duckdb==2.0.1\npandas")
    expect(dialog.locator("[data-cd=spec-from]")).to_contain_text("From the block's imports: duckdb, pandas.")
    dialog.locator("[data-cd=spec-name]").fill("pandas on 3.13")
    dialog.locator("[data-cd=spec-save]").click()
    expect(dialog).to_have_count(0)
    (spec,) = server.review(name)["specs"]
    assert (spec["name"], spec["python"], spec["requirements"]) == ("pandas on 3.13", "3.13", ["duckdb==2.0.1", "pandas"])
    made = {"source": "spec", "spec": spec["id"]}
    expect(choice(page, made)).to_be_checked()
    expect(picker(page)).to_contain_text("pandas on 3.13")
    choice(page, VENV).set_checked(False)
    expect(picker(page).locator("[data-cd=run-start]")).to_have_text("Run on pandas on 3.13")
    picker(page).locator("[data-cd=run-start]").click()
    expect(shown.locator("[data-cd=output]")).to_have_count(1)
    expect(shown.locator("[data-cd=run-block]")).to_have_text("Run on pandas on 3.13")
    (_, outs), = outputs_of(page, write_tab(page).input_value())
    assert outs == [[[["python", PYTHON], ["duckdb", "2.0.1 (standin)"], ["packages", "pandas 2.2.3"]], "2.0.1 2.2.3\n"]]

    described = runnable(page.locator(".desc-inner"))
    choose(page, described, made)
    picker(page).locator("[data-cd=run-start]").click()
    answer_yes(page)
    expect(described.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("again 2.0.1")

    choose(page, described, made)
    picker(page).locator(f"[data-cd=spec-change][data-spec='{spec['id']}']").click()
    expect(dialog.locator("[data-cd=spec-requirements]")).to_have_value("duckdb==2.0.1\npandas")
    dialog.locator("[data-cd=spec-requirements]").fill("duckdb==2.0.1\npandas\nnumpy")
    dialog.locator("[data-cd=spec-save]").click()
    expect(dialog).to_have_count(0)
    assert [s["requirements"] for s in server.review(name)["specs"]] == [["duckdb==2.0.1", "pandas", "numpy"]]
    expect(picker(page)).to_contain_text("numpy")
    picker(page).locator(f"[data-cd=spec-change][data-spec='{spec['id']}']").click()
    dialog.locator("[data-cd=spec-remove]").click()
    expect(dialog).to_have_count(0)
    expect(choice(page, made)).to_have_count(0)
    assert server.review(name)["specs"] == []


def test_nothing_to_run_on_says_what_to_install(repo, coduck, start_server, note, isolated, tmp_path, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "SELECT 1;") + "\n" + block("python run", "print(1)"))))
    server = serve(start_server, tmp_path, uv=None)
    knows_the_key(page)
    review(page, server, name)
    sql, python = runnable(page.locator(".desc-inner")).nth(0), runnable(page.locator(".desc-inner")).nth(1)

    sql.locator("[data-cd=run-block]").click()
    nothing = picker(page).locator("[data-cd=run-nothing]")
    expect(nothing).to_contain_text("Nothing here runs SQL")
    expect(nothing).to_contain_text("curl -LsSf https://astral.sh/uv/install.sh | sh")
    expect(nothing).to_contain_text("curl https://install.duckdb.org | sh")
    expect(picker(page).locator("[data-cd=run-choice]")).to_have_count(0)
    expect(picker(page).locator("[data-cd=run-start]")).to_be_disabled()
    picker(page).locator("[data-cd=pick-cancel]").click()
    expect(sql.locator("[data-cd=run-block]")).to_have_attribute("title", re.compile("^Nothing here runs SQL"))

    python.locator("[data-cd=run-block]").click()
    expect(nothing).to_contain_text("Nothing here runs Python")
    expect(nothing).to_contain_text("curl -LsSf https://astral.sh/uv/install.sh | sh")
    expect(nothing).to_contain_text(".venv")
    expect(page.locator("[data-cd=trust-dialog], [data-cd=key-dialog]")).to_have_count(0)


def test_runs_that_are_off_say_why(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    state().mkdir(parents=True, exist_ok=True)
    (state() / "runs").write_text("not a folder\n")
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo off"))
    shown = runnable(preview_tab(page))

    shown.locator("[data-cd=run-block]").click()
    off = picker(page).locator("[data-cd=run-off]")
    expect(off).to_contain_text("runs are off")
    expect(off).to_contain_text("is no folder")
    expect(picker(page).locator("[data-cd=run-start]")).to_be_disabled()
    picker(page).locator("[data-cd=pick-cancel]").click()
    expect(shown.locator("[data-cd=run-block]")).to_have_attribute("title", re.compile("runs are off"))


def test_the_page_asks_for_the_key_once(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    key = keyed()["X-Coduck-Key"]
    review(page, server, name)
    dialog = page.locator("[data-cd=key-dialog]")
    expect(page.locator(f"{CONV} textarea")).to_be_visible()
    expect(dialog).to_have_count(0)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo keyed"))
    shown = runnable(preview_tab(page))

    shown.locator("[data-cd=run-block]").click()
    expect(dialog).to_contain_text("coduck server key")
    dialog.locator("[data-cd=key-input]").fill("0" * 64 if key != "0" * 64 else "1" * 64)
    dialog.locator("[data-cd=key-save]").click()
    expect(dialog.locator("[data-cd=key-error]")).to_contain_text("The server refused this key. Run coduck server key in a terminal")
    expect(dialog.locator("[data-cd=key-error]")).not_to_contain_text("X-Coduck-Key")
    dialog.locator("[data-cd=key-input]").fill(key.upper())
    dialog.locator("[data-cd=key-save]").click()
    expect(dialog).to_have_count(0)
    expect(shown.locator("[data-cd=output-text]")).to_have_text("keyed")
    assert page.evaluate("() => localStorage.getItem('coduck.key')") == key

    area = write_tab(page)
    area.fill(block("sql run", "echo twice"))
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=output-text]")).to_have_text("twice")
    expect(dialog).to_have_count(0)
    page.reload()
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo again"))
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=output-text]")).to_have_text("again")
    expect(dialog).to_have_count(0)


def test_the_picker_lists_what_the_block_can_run_on(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6", "2.0.1")
    standin_duckdb(repo.worktree / "build" / "release" / "duckdb", "2.1.0")
    make_venv(repo.worktree / ".venv", duckdb="1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "echo listed") + "\n" + block("python run", "print(1)"))))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    sql, python = runnable(page.locator(".desc-inner")).nth(0), runnable(page.locator(".desc-inner")).nth(1)
    expect(sql.locator("[data-cd=run-block]")).to_have_text("Run on 2.0.1")
    expect(python.locator("[data-cd=run-block]")).to_have_text("Run on this branch")

    sql.locator("[data-cd=run-pick]").click()
    expect(choice(page, INSTALLED)).to_be_visible()
    listed = [json.loads(box.get_attribute("data-on") or "{}") for box in picker(page).locator("[data-cd=run-choice]").all()]
    assert listed == [INSTALLED, NEWER, {"source": "build", "build": "release"}, *({"source": "release", "version": v} for v in ("2.0.0", "1.5.5", "1.5.4", "1.5.3", "1.5.2", "1.5.1", "1.5.0"))]
    expect(picker(page).locator("[data-cd=pick-installed]")).to_contain_text("run at once")
    expect(picker(page).locator("[data-cd=pick-installed]")).to_contain_text("~/.duckdb/cli/1.5.6/duckdb")
    expect(picker(page).locator("[data-cd=pick-releases]")).to_contain_text("fetched with uv the first time")
    expect(picker(page).locator("[data-cd=run-limits]")).to_contain_text("A run here has 60 s")
    expect(choice(page, NEWER)).to_be_checked()
    picker(page).locator("[data-cd=run-version]").fill("v1.4.4")
    picker(page).locator("[data-cd=run-version]").press("Enter")
    expect(choice(page, {"source": "release", "version": "1.4.4"})).to_be_checked()
    picker(page).locator("[data-cd=run-version]").fill("nope")
    picker(page).locator("[data-cd=run-version-add]").click()
    expect(picker(page).locator("[data-cd=run-version-error]")).to_have_text("A DuckDB version is three numbers, as 1.5.3.")
    expect(picker(page).locator("[data-cd=run-start]")).to_have_text("Run on 2")
    picker(page).locator("[data-cd=pick-cancel]").click()
    expect(sql.locator("[data-cd=run-block]")).to_have_text("Run on 2")

    python.locator("[data-cd=run-pick]").click()
    expect(picker(page).locator("[data-cd=pick-venv]")).to_contain_text(f"Python {PYTHON}, duckdb 1.5.6")
    expect(choice(page, VENV)).to_be_checked()
    expect(picker(page).locator("[data-cd=pick-specs]")).to_contain_text("kept in the review for everyone in it")
    expect(picker(page).locator("[data-cd=spec-new]")).to_be_visible()


@pytest.mark.parametrize(
    ("scope", "words"),
    [
        (True, "A run here has 60 s and 4G of memory, preparing aside."),
        (False, "A run here has 60 s, preparing aside. No scope holds its memory here, so DuckDB's own memory setting is its limit, not 4G."),
    ],
)
def test_the_picker_says_what_holds_a_runs_memory(repo, coduck, start_server, note, isolated, tmp_path, page, scope, words):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "SELECT 1;"))))
    server = serve(start_server, tmp_path)
    listing = json.dumps({"runs": [], "going": 0, "most": 2, "limits": {"seconds": 60, "memory": "4G", "scope": scope}})
    page.route(f"**/api/reviews/{name}/runs", lambda route: route.fulfill(content_type="application/json", body=listing) if route.request.method == "GET" else route.continue_())
    knows_the_key(page)
    review(page, server, name)
    runnable(page.locator(".desc-inner")).locator("[data-cd=run-pick]").click()

    expect(picker(page).locator("[data-cd=run-limits]")).to_have_text(words)


@pytest.mark.parametrize("version", sorted(REAL_VERSIONS))
def test_a_real_duckdb_runs_from_the_page(repo, coduck, start_server, note, isolated, tmp_path, page, version):
    program = isolated.home / ".duckdb" / "cli" / version / "duckdb"
    program.parent.mkdir(parents=True)
    program.symlink_to(real_duckdb(version))
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    code = f"{SMALL_SQL}\n.once elsewhere.txt\nselect 1;\nselect 42 as answer;"
    page.locator(f"{CONV} textarea").fill(block("sql run", code))
    shown = runnable(preview_tab(page))

    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=output-table] tbody td")).to_have_text(["42"])
    text = write_tab(page).input_value()
    (_, outs), = outputs_of(page, text)

    assert outs[0][0] == [["duckdb", f"{version} ({REAL_VERSIONS[version]})"]]
    assert "\x1b" not in text and "│ answer │" in outs[0][1]


def trust_dialog(page):
    return page.locator("[data-cd=trust-dialog]")


def test_the_question_runs_what_it_showed(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "echo first"))))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    described = runnable(page.locator(".desc-inner"))
    dialog = trust_dialog(page)

    described.locator("[data-cd=run-block]").click()
    expect(dialog.locator("[data-cd=trust-code]")).to_have_text("echo first")
    coduck.ok(repo.worktree, "review", "text", note(g.DESCRIPTION + "\n" + block("sql run", "echo second")))
    expect(page.locator(".desc-inner")).to_contain_text("echo second")
    dialog.locator("[data-cd=trust-run]").click()
    expect(dialog.locator("[data-cd=trust-code]")).to_have_text("echo second")
    expect(described.locator("[data-cd=run-live] > *")).to_have_count(0)
    dialog.locator("[data-cd=trust-run]").click()
    expect(described.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("second")


def test_a_text_of_someone_elses_opened_for_editing_asks_for_their_blocks(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"guide.md": GUIDE}, "Add the guide")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "echo theirs") + "\n" + block("sql run", "echo also theirs"))))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    dialog = trust_dialog(page)

    def asks(block_) -> None:
        block_.locator("[data-cd=run-block]").click()
        expect(dialog).to_contain_text(AGENT)
        dialog.locator("[data-cd=trust-cancel]").click()
        expect(dialog).to_have_count(0)

    page.locator("[data-cd=edit-description]").click()
    editor = page.locator("[data-cd=editor]")
    asks(runnable(editor.locator(".de-preview")).nth(0))
    area = editor.locator(".de-text")
    area.fill(area.input_value().replace("echo theirs\n", "echo mine\n", 1))
    mine = runnable(editor.locator(".de-preview")).nth(0)
    mine.locator("[data-cd=run-block]").click()
    expect(area).to_have_value(re.compile(r"\n\nmine\n"))
    expect(dialog).to_have_count(0)
    page.locator("[data-cd=editor-save]").click()
    drafted = page.locator("[data-cd=describe-draft-text]")
    expect(runnable(drafted)).to_have_count(2)
    asks(runnable(drafted).nth(1))

    page.locator("[data-cd=tab][data-tab=files]").click()
    page.locator('[data-cd=file][data-path="guide.md"] [data-cd=edit-file]').click()
    asks(runnable(page.locator("[data-cd=editor] .de-preview")))
    page.locator("[data-act=modal-close]").first.click()

    assert server.drafts(name)[0]["kind"] == "describe"


def test_a_dialog_of_running_returns_to_what_was_open(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    filler = "\n\n".join(["A paragraph that makes the file long, so that its preview scrolls."] * 40)
    g.commit_files(repo.worktree, {"long.md": f"# Long\n\n{filler}\n\n" + block("sql run", "echo at the end")}, "Add a long file")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    review(page, server, name)

    page.locator("[data-cd=note-add]").click()
    typed = "A new note.\n\n" + block("sql run", "echo noted")
    area = page.locator("[data-cd=note-text]")
    area.fill(typed)
    caret = typed.index("noted")
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", caret)
    page.keyboard.press("Shift+Enter")
    keyed_dialog = page.locator("[data-cd=key-dialog]")
    keyed_dialog.locator("[data-cd=key-input]").fill(keyed()["X-Coduck-Key"])
    keyed_dialog.locator("[data-cd=key-save]").click()
    expect(page.locator("[data-cd=note-editor]")).to_be_visible()
    expect(area).to_have_value(typed + "\n" + output("duckdb: 1.5.6 (standin)", "", "noted"))
    assert area.evaluate("(ta) => [document.activeElement === ta, ta.selectionStart]") == [True, caret]
    page.locator("[data-act=modal-close]").first.click()

    page.locator("[data-cd=tab][data-tab=files]").click()
    page.locator('[data-cd=file][data-path="long.md"] [data-cd=edit-file]').click()
    preview = page.locator("[data-cd=editor] .de-preview")
    text = page.locator("[data-cd=editor] .de-text")
    text.evaluate("(ta) => { ta.focus(); ta.setSelectionRange(40, 40); ta.scrollTop = 200; }")
    runnable(preview).scroll_into_view_if_needed()
    kept = [preview.evaluate("(el) => el.scrollTop"), text.evaluate("(ta) => ta.scrollTop")]
    runnable(preview).locator("[data-cd=run-pick]").click()
    picker(page).locator("[data-cd=pick-cancel]").click()
    expect(preview).to_be_visible()
    assert [preview.evaluate("(el) => el.scrollTop"), text.evaluate("(ta) => ta.scrollTop")] == kept
    assert text.evaluate("(ta) => [document.activeElement === ta, ta.selectionStart]") == [True, 40]


def test_saving_a_comment_while_its_block_runs_stops_the_run_and_says_so(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    written = "Saved early.\n\n" + block("sql run", "echo early\nsleep 300")
    page.locator(f"{CONV} textarea").fill(written)
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=run-lines]")).to_have_text("early")

    page.locator(f"{CONV} [data-cd=composer-submit]").click()
    expect(page.locator("#toast")).to_have_text("The run was stopped and its outputs were not written: the text was saved while its block ran.")
    assert [d["body"] for d in server.drafts(name)] == [written]
    expect(page.locator("[data-cd=other-runs] [data-cd=other-run]")).to_have_count(0)
    (run,) = server.get(f"/api/reviews/{name}/runs", headers=keyed()).json["runs"] or [None]
    assert run is None or finished(server, run["id"])["outcome"] == "stopped"


def test_outputs_go_to_the_block_the_run_started_from(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    go = tmp_path / "go"
    same = block("sql run", f"echo same\nwait for {go}")
    page.locator(f"{CONV} textarea").fill(same + "\n" + same)
    shown = runnable(preview_tab(page))
    shown.nth(1).locator("[data-cd=run-block]").click()
    expect(shown.nth(1).locator("[data-cd=run-row]")).to_have_attribute("data-phase", "running")
    area = write_tab(page)
    changed = same + "\n" + block("sql run", f"echo changed\nwait for {go}")
    area.fill(changed)
    go.touch()
    expect(page.locator(f"{CONV} [data-cd=run-strip] [data-cd=run-failed]")).to_have_text("The code changed while it ran, so its outputs were not written into the text.")
    assert area.input_value() == changed

    area.fill(same + "\n" + same)
    shown = runnable(preview_tab(page))
    shown.nth(1).locator("[data-cd=run-block]").click()
    expect(shown.nth(1).locator("[data-cd=output]")).to_have_count(1)
    expect(shown.nth(0).locator("[data-cd=output]")).to_have_count(0)


def test_outputs_kept_in_a_file_take_its_line_ends(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    crlf = "# Guide\r\n\r\n```sql run\r\necho crlf\r\n```\r\n\r\nThe end.\r\n"
    g.commit_files(repo.worktree, {"guide.md": crlf}, "Add a guide with Windows line ends")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name, "files")
    card = page.locator('[data-cd=file][data-path="guide.md"]')
    card.locator("[data-cd=view][data-view=rendered]").click()
    runnable(card).locator("[data-cd=run-block]").click()
    answer_yes(page)
    runnable(card).locator("[data-cd=run-keep]").click()
    expect(card.locator("[data-cd=edit-draft]")).to_have_count(1)

    (drafted,) = server.drafts(name)
    assert drafted["text"] == "# Guide\r\n\r\n```sql run\r\necho crlf\r\n```\r\n\r\n```output v1\r\nduckdb: 1.5.6 (standin)\r\n\r\ncrlf\r\n```\r\n\r\nThe end.\r\n"


def test_post_as_a_reply_posts_once(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    server.act_ok(name, "direct", "reply", thread="conversation", body="Once.\n\n" + block("sql run", "echo once"))
    knows_the_key(page)
    review(page, server, name)
    posted = runnable(message(page, "Once."))
    posted.locator("[data-cd=run-block]").click()
    posted.locator("[data-cd=run-reply]").dblclick()
    expect(posted.locator("[data-cd=run-result]")).to_have_count(0)
    server.act_ok(name, "direct", "reply", thread="conversation", body="A message that comes after both clicks.")
    expect(message(page, "A message that comes after both clicks.")).to_have_count(1)

    assert [d["kind"] for d in server.drafts(name)] == ["reply"]


def test_a_run_the_server_will_not_read_ends_with_its_words(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    go = tmp_path / "go"
    page.locator(f"{CONV} textarea").fill(block("sql run", f"echo held\nwait for {go}") + "\n" + block("sql run", f"echo also held\nwait for {go}"))
    shown = runnable(preview_tab(page))
    first, second = shown.nth(0), shown.nth(1)
    first.locator("[data-cd=run-block]").click()
    second.locator("[data-cd=run-block]").click()
    expect(first.locator("[data-cd=run-lines]")).to_have_text("held")
    expect(second.locator("[data-cd=run-lines]")).to_have_text("also held")

    page.route("**/api/runs/*", lambda route: route.abort() if route.request.method == "GET" else route.continue_())
    expect(first.locator("[data-cd=run-unanswered]")).to_contain_text("The server does not answer")
    expect(first.locator("[data-cd=run-row]")).to_have_attribute("data-phase", "running")
    page.unroute("**/api/runs/*")
    refusal = json.dumps({"error": "runs are off: the folder of runs is gone. The server looks again only when it starts again."})
    page.route("**/api/runs/*", lambda route: route.fulfill(status=409, content_type="application/json", body=refusal))
    expect(first.locator("[data-cd=run-failed]")).to_contain_text("DuckDB 1.5.6: runs are off: the folder of runs is gone")
    expect(second.locator("[data-cd=run-failed]")).to_contain_text("runs are off")
    expect(page.locator("[data-cd=run-row]")).to_have_count(0)
    page.unroute("**/api/runs/*")
    go.touch()
    expect(page.locator("[data-cd=other-runs] [data-cd=other-run]")).to_have_count(0)


def test_a_failed_preparation_shows_what_it_printed(repo, coduck, start_server, note, isolated, tmp_path, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    lines = [f"error: line {n} of what uv said" for n in range(1, 21)]
    failing = "\n".join(["#!/bin/sh", 'if [ "$1" = python ]; then echo "[]"; exit 0; fi', *(f"echo '{line}' >&2" for line in lines), "exit 1", ""])
    executable(tmp_path / "uv-bin" / "uv", failing)
    server = serve(start_server, tmp_path, uv=tmp_path / "uv-bin")
    knows_the_key(page)
    review(page, server, name)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo never"))
    shown = runnable(preview_tab(page))
    choose(page, shown)
    picker(page).locator("[data-cd=run-version]").fill("1.5.3")
    picker(page).locator("[data-cd=run-version-add]").click()
    picker(page).locator("[data-cd=run-start]").click()

    failed = shown.locator("[data-cd=run-failed]")
    expect(failed).to_contain_text("DuckDB 1.5.3 through uv: uv exited with 1 while preparing")
    printed = failed.locator("[data-cd=run-prepared]")
    expect(printed.locator("summary")).to_have_text("What it printed while it prepared, 20 lines")
    expect(printed).not_to_have_attribute("open", "")
    printed.locator("summary").click()
    expect(printed.locator("pre")).to_have_text("\n".join(lines))


def test_a_specification_runs_only_with_uv(repo, coduck, start_server, note, isolated, tmp_path, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("python run", "print('specified')"))))
    server = serve(start_server, tmp_path, uv=None)
    sid = server.post(f"/api/reviews/{name}/specs", {"name": "pandas on 3.12", "python": "3.12", "requirements": ["duckdb==2.0.1", "pandas"]}).expect_ok().json["spec"]
    knows_the_key(page)
    review(page, server, name)
    described = runnable(page.locator(".desc-inner"))

    described.locator("[data-cd=run-pick]").click()
    specs = picker(page).locator("[data-cd=pick-specs]")
    expect(specs.locator("[data-cd=spec-unrunnable]")).to_contain_text("pandas on 3.12")
    expect(specs.locator("[data-cd=spec-unrunnable]")).to_contain_text("needs uv, which is not on the server's path")
    expect(picker(page).locator("[data-cd=run-choice]")).to_have_count(0)
    picker(page).locator(f"[data-cd=spec-change][data-spec='{sid}']").click()
    page.locator("[data-cd=spec-save-run]").click()
    expect(page.locator("#toast")).to_contain_text("Nothing here runs Python")
    expect(described.locator("[data-cd=run-block]")).to_have_text("Run")
    expect(described.locator("[data-cd=run-progress]")).to_have_count(0)


def test_what_a_private_run_offers_stands_once_per_run(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    body = "Two parts.\n\n" + block("sql run calc.sql", "echo one") + "\nBetween.\n\n" + block("sql run calc.sql", "echo two")
    server.act_ok(name, "direct", "reply", thread="conversation", body=body)
    knows_the_key(page)
    review(page, server, name)
    parts = runnable(message(page, "Two parts."))
    parts.nth(1).locator("[data-cd=run-block]").click()
    expect(parts.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text(["one", "two"])
    expect(parts.locator("[data-cd=run-reply]")).to_have_count(1)
    expect(parts.locator("[data-cd=run-discard]")).to_have_count(1)
    expect(parts.nth(0).locator("[data-cd=run-reply]")).to_have_count(1)


def test_an_excerpt_keeps_the_code_of_a_block(repo, coduck, start_server, note, isolated, tmp_path, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    server.new_thread(name, path="doc.md", side="new", lines=(1, 1), commit=g.head(repo.worktree), body="Rounding _as_ written:\n\n" + block("sql run", "select round_even(2.5, 0) as half_even;"))
    review(page, server, name)
    expect(page.locator(".s-thread .s-ex")).to_have_text("Rounding as written: sql run select round_even(2.5, 0) as half_even;")


def test_a_private_run_is_compared_with_the_stored_outputs(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    stored = "duckdb: 1.5.6 (standin)"
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Right.\n\n" + block("sql run", "echo right") + "\n" + output(stored, "", "right")))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Wrong.\n\n" + block("sql run", "echo right") + "\n" + output(stored, "", "typed wrongly")))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)

    right = runnable(message(page, "Right."))
    right.locator("[data-cd=run-block]").click()
    answer_yes(page)
    expect(right.locator("[data-cd=run-same]")).to_have_text("Your output on 1.5.6 is the same as the stored one.")
    expect(right.locator("[data-cd=run-result] [data-cd=run-differs]")).to_have_count(0)

    wrong = runnable(message(page, "Wrong."))
    wrong.locator("[data-cd=run-block]").click()
    differs = wrong.locator("[data-cd=run-differs]")
    expect(differs).to_contain_text("Your output on 1.5.6 differs from the stored one")
    compared = differs.locator("[data-cd=outputs]")
    expect(compared.locator("[data-cd=output-verdict]")).to_have_attribute("data-same", "false")
    expect(compared.locator("[data-cd=output-verdict]")).to_contain_text("the stored one against yours")
    expect(compared.locator("[data-cd=output]")).to_have_count(2)
    compared.locator("[data-cd=output-view][data-view=diff]").click()
    expect(compared.locator("[data-cd=output-diff] [data-op=del]")).to_have_text(["typed wrongly"])
    expect(compared.locator("[data-cd=output-diff] [data-op=add]")).to_have_text(["right"])


STOPPED_BY_SAVE = "The run was stopped and its outputs were not written: the text was saved while its block ran."
STOPPED_BY_CLOSE = "The run was stopped and its outputs were not written: the text was closed while its block ran."


def going_runs(server, name) -> list:
    return server.get(f"/api/reviews/{name}/runs", headers=keyed()).json["runs"]


def ends_stopped(server, name) -> None:
    """Every run of the review that goes ends, stopped."""
    for run in going_runs(server, name):
        assert finished(server, run["id"])["outcome"] == "stopped"


def test_an_editor_compares_with_the_text_it_was_opened_on(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "echo first"))))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    page.locator("[data-cd=edit-description]").click()
    editor = page.locator("[data-cd=editor]")
    expect(runnable(editor.locator(".de-preview"))).to_have_count(1)

    coduck.ok(repo.worktree, "review", "text", note("# A new title\n\n" + block("sql run", "echo replaced")))
    expect(page.locator("[data-cd=top-title]")).to_contain_text("A new title")
    runnable(editor.locator(".de-preview")).locator("[data-cd=run-block]").click()
    expect(trust_dialog(page)).to_contain_text(AGENT)
    expect(trust_dialog(page).locator("[data-cd=trust-code]")).to_have_text("echo first")


def test_a_note_editor_compares_with_the_note_it_was_opened_on(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "review", "note", "add", note("Noted.\n\n" + block("sql run", "echo first")))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    (noted,) = server.get(f"/api/reviews/{name}").json["notes"]
    page.locator("[data-cd=note-edit]").click()
    preview = page.locator("[data-cd=note-editor] [data-cd=note-preview]")
    expect(runnable(preview)).to_have_count(1)

    coduck.ok(repo.worktree, "review", "note", "edit", noted["id"], note("Noted again.\n\n" + block("sql run", "echo replaced")))
    expect(page.locator("[data-cd=note]")).to_contain_text("Noted again.")
    runnable(preview).locator("[data-cd=run-block]").click()
    expect(trust_dialog(page)).to_contain_text(AGENT)
    expect(trust_dialog(page).locator("[data-cd=trust-code]")).to_have_text("echo first")


OTHER = "other-session"


@pytest.mark.parametrize("since", ["deleted in another tab", "changed by the reviewer in another tab", "changed by an author the reader trusts"])
def test_a_note_editor_keeps_whose_note_it_opened_on(repo, coduck, start_server, note, isolated, tmp_path, page, since):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "review", "note", "add", note("Noted.\n\n" + block("sql run", "echo first")))
    coduck.ok(repo.worktree, "-n", OTHER, "review", "reply", "conversation", note("Trusted.\n\n" + block("sql run", "echo trusted")))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    (noted,) = server.get(f"/api/reviews/{name}").json["notes"]
    trusting = runnable(message(page, "Trusted."))
    trusting.locator("[data-cd=run-block]").click()
    expect(trust_dialog(page)).to_contain_text(OTHER)
    answer_yes(page)
    expect(trusting.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("trusted")
    page.locator("[data-cd=note-edit]").click()
    preview = page.locator("[data-cd=note-editor] [data-cd=note-preview]")
    expect(runnable(preview)).to_have_count(1)

    url = f"/api/reviews/{name}/notes/{noted['id']}"
    if since == "deleted in another tab":
        server.delete(url).expect_ok()
        expect(page.locator("[data-cd=note]")).to_have_count(0)
    elif since == "changed by the reviewer in another tab":
        server.put(url, {"text": "Changed.\n\n" + block("sql run", "echo replaced")}).expect_ok()
        expect(page.locator("[data-cd=note]")).to_contain_text("Changed.")
    else:
        coduck.ok(repo.worktree, "-n", OTHER, "review", "note", "edit", noted["id"], note("Changed.\n\n" + block("sql run", "echo replaced")))
        expect(page.locator("[data-cd=note]")).to_contain_text("Changed.")
    runnable(preview).locator("[data-cd=run-block]").click()

    expect(trust_dialog(page)).to_contain_text(AGENT)
    expect(trust_dialog(page).locator("[data-cd=trust-code]")).to_have_text("echo first")


def test_a_file_editor_compares_with_the_file_it_was_opened_on(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"guide.md": "# Guide\n\n" + block("sql run", "echo first")}, "Add the guide")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name, "files")
    page.locator('[data-cd=file][data-path="guide.md"] [data-cd=edit-file]').click()
    preview = page.locator("[data-cd=editor] .de-preview")
    expect(runnable(preview)).to_have_count(1)

    g.commit_files(repo.worktree, {"guide.md": "# Guide\n\n" + block("sql run", "echo replaced")}, "Replace the guide's block")
    expect(page.locator('[data-cd=file][data-path="guide.md"]')).to_contain_text("echo replaced")
    runnable(preview).locator("[data-cd=run-block]").click()
    expect(trust_dialog(page)).to_contain_text(AGENT)
    expect(trust_dialog(page).locator("[data-cd=trust-code]")).to_have_text("echo first")


def test_saving_posting_or_closing_a_text_stops_its_runs_and_says_so(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    long = block("sql run", "echo going\nsleep 300")

    page.locator("[data-cd=open-post], [data-act=open-post]").first.click()
    page.locator('textarea.cmp-text[data-key="summary"]').fill("A summary.\n\n" + long)
    page.locator('[data-act=cmp-tab][data-key="summary"][data-tab=preview]').click()
    summary = runnable(page.locator('[data-cd=composer][data-key="summary"]'))
    summary.locator("[data-cd=run-block]").click()
    expect(summary.locator("[data-cd=run-lines]")).to_have_text("going")
    page.locator("[data-cd=post-confirm]").click()
    expect(page.locator("#toast")).to_contain_text(STOPPED_BY_SAVE)
    ends_stopped(server, name)

    page.locator(f"{CONV} textarea").fill(long)
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=run-lines]")).to_have_text("going")
    page.locator(f'{CONV} [data-act=cmp-cancel]').click()
    expect(page.locator("#toast")).to_have_text(STOPPED_BY_CLOSE)
    ends_stopped(server, name)

    page.locator(f"{CONV} textarea").fill("Drafted.\n\n" + long)
    page.locator(f"{CONV} [data-cd=composer-submit]").click()
    drafted = message(page, "Drafted.")
    drafted.locator("[data-act=draft-edit]").click()
    editing = page.locator('[data-cd=composer][data-key^="draft:"]')
    editing.locator("[data-act=cmp-tab][data-tab=preview]").click()
    runnable(editing).locator("[data-cd=run-block]").click()
    expect(runnable(editing).locator("[data-cd=run-lines]")).to_have_text("going")
    (draft,) = server.drafts(name)
    server.delete(f"/api/reviews/{name}/drafts/{draft['id']}").expect_ok()
    expect(page.locator("#toast")).to_have_text(STOPPED_BY_CLOSE)
    ends_stopped(server, name)


GOING = block("sql run", "echo going\nsleep 300")


def run_until_going(scope) -> None:
    runnable(scope).locator("[data-cd=run-block]").click()
    expect(runnable(scope).locator("[data-cd=run-lines]")).to_have_text("going")


def cancel_the_description_editor(page) -> str:
    page.locator("[data-cd=edit-description]").click()
    editor = page.locator("[data-cd=editor]")
    area = editor.locator(".de-text")
    area.fill(area.input_value() + "\n" + GOING)
    run_until_going(editor.locator(".de-preview"))
    page.locator(".desc-card [data-act=editor-cancel]").click()
    return STOPPED_BY_CLOSE


def cancel_the_note_editor(page) -> str:
    page.locator("[data-cd=note-add]").click()
    page.locator("[data-cd=note-text]").fill("A note.\n\n" + GOING)
    run_until_going(page.locator("[data-cd=note-preview]"))
    page.locator("[data-cd=note-editor] .ne-foot [data-act=modal-close]").click()
    return STOPPED_BY_CLOSE


def save_the_editor_of_a_draft(page) -> str:
    page.locator(f"{CONV} textarea").fill("Drafted.")
    page.locator(f"{CONV} [data-cd=composer-submit]").click()
    message(page, "Drafted.").locator("[data-act=draft-edit]").click()
    editing = page.locator('[data-cd=composer][data-key^="draft:"]')
    editing.locator("textarea").fill("Drafted.\n\n" + GOING)
    editing.locator("[data-act=cmp-tab][data-tab=preview]").click()
    run_until_going(editing)
    editing.locator("[data-cd=composer-submit]").click()
    return STOPPED_BY_SAVE


def delete_a_drafted_edit_whose_editor_runs(page) -> str:
    page.locator("[data-cd=tab][data-tab=files]").click()
    page.locator('[data-cd=file][data-path="guide.md"] [data-cd=edit-file]').click()
    area = page.locator("[data-cd=editor] .de-text")
    area.fill(area.input_value() + "A line of mine.\n")
    page.locator("[data-cd=editor-save]").click()
    drafted = page.locator("[data-cd=edit-draft]")
    drafted.locator("[data-act=edit-file]").click()
    area.fill(area.input_value() + "\n" + GOING)
    run_until_going(page.locator("[data-cd=editor] .de-preview"))
    dialog = page.locator('[role=dialog][aria-label="Edit guide.md"]')
    dialog.locator(".modal-head [data-act=modal-close]").click()
    expect(dialog).to_have_count(0)
    drafted.locator("[data-act=draft-delete]").click()
    return STOPPED_BY_CLOSE


@pytest.mark.parametrize("close", [cancel_the_description_editor, cancel_the_note_editor, save_the_editor_of_a_draft, delete_a_drafted_edit_whose_editor_runs], ids=lambda close: close.__name__)
def test_every_way_a_text_is_closed_or_saved_stops_its_runs(repo, coduck, start_server, note, isolated, tmp_path, page, close):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"guide.md": "# Guide\n\nThe text.\n"}, "Add the guide")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)

    said = close(page)

    expect(page.locator("#toast")).to_contain_text(said)
    ends_stopped(server, name)


STOPPED_BY_LEAVING = "The run was stopped: the text its block stood in is no longer on the page."


def a_shown_draft(page):
    """A draft of a message as the page shows it, and its Delete."""
    page.locator(f"{CONV} textarea").fill("Drafted.\n\n" + GOING)
    page.locator(f"{CONV} [data-cd=composer-submit]").click()
    shown = message(page, "Drafted.")
    return shown, shown.locator("[data-act=draft-delete]")


def a_shown_draft_of_the_description(page):
    """A draft of the description as the page shows it, and its Delete."""
    page.locator("[data-cd=edit-description]").click()
    area = page.locator("[data-cd=editor] .de-text")
    area.fill(area.input_value() + "\n" + GOING)
    page.locator("[data-cd=editor-save]").click()
    return page.locator("[data-cd=describe-draft-text]"), page.locator("[data-cd=describe-draft] [data-act=draft-delete]")


@pytest.mark.parametrize("leave", ["posted with Post all", "deleted"])
@pytest.mark.parametrize("draft", [a_shown_draft, a_shown_draft_of_the_description], ids=lambda draft: draft.__name__)
def test_a_run_from_a_shown_draft_stops_when_the_draft_leaves(repo, coduck, start_server, note, isolated, tmp_path, page, draft, leave):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    shown, delete = draft(page)
    run_until_going(shown)

    if leave == "deleted":
        delete.click()
    else:
        page.locator("[data-cd=open-post], [data-act=open-post]").first.click()
        page.locator("[data-cd=post-confirm]").click()

    expect(page.locator("#toast")).to_contain_text(STOPPED_BY_LEAVING)
    ends_stopped(server, name)


@pytest.mark.parametrize("where", ["here", "in another tab"])
def test_a_run_from_a_note_stops_when_the_note_is_removed(repo, coduck, start_server, note, isolated, tmp_path, page, where):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    page.locator("[data-cd=note-add]").click()
    page.locator("[data-cd=note-text]").fill("A note.\n\n" + GOING)
    page.locator("[data-cd=note-save]").click()
    card = page.locator("[data-cd=note]")
    run_until_going(card)

    if where == "here":
        card.locator("[data-cd=note-remove]").click()
        card.locator("[data-cd=note-remove-confirm]").click()
    else:
        (noted,) = server.get(f"/api/reviews/{name}").json["notes"]
        server.delete(f"/api/reviews/{name}/notes/{noted['id']}").expect_ok()

    expect(page.locator("#toast")).to_contain_text(STOPPED_BY_LEAVING)
    ends_stopped(server, name)


def test_a_wait_for_a_place_ends_with_a_refused_listing(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    go = tmp_path / "go"
    others = [started(server, name, "sql", [f"wait for {go}"], INSTALLED) for _ in range(2)]
    knows_the_key(page)
    review(page, server, name)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo waits") + "\n" + block("sql run", "echo also waits"))
    shown = runnable(preview_tab(page))
    listing = f"**/api/reviews/{name}/runs"
    refusal = json.dumps({"error": "runs are off: the folder of runs is gone. The server looks again only when it starts again."})

    shown.nth(0).locator("[data-cd=run-block]").click()
    expect(shown.nth(0).locator("[data-cd=run-row]")).to_have_attribute("data-phase", "waiting")
    page.route(listing, lambda route: route.fulfill(status=409, content_type="application/json", body=refusal) if route.request.method == "GET" else route.continue_())
    expect(shown.nth(0).locator("[data-cd=run-failed]")).to_contain_text("runs are off: the folder of runs is gone")
    page.unroute(listing)

    shown.nth(1).locator("[data-cd=run-block]").click()
    expect(shown.nth(1).locator("[data-cd=run-row]")).to_have_attribute("data-phase", "waiting")
    page.route(listing, lambda route: route.fulfill(status=403, content_type="application/json", body=json.dumps({"error": "no key"})) if route.request.method == "GET" else route.continue_())
    expect(page.locator("[data-cd=key-dialog]")).to_be_visible()
    page.unroute(listing)
    page.locator("[data-cd=key-input]").fill(keyed()["X-Coduck-Key"])
    page.locator("[data-cd=key-save]").click()
    expect(shown.nth(1).locator("[data-cd=run-row]")).to_have_attribute("data-phase", "waiting")

    shown.nth(1).locator("[data-cd=run-cancel]").click()
    expect(shown.nth(1).locator("[data-cd=run-row]")).to_have_count(0)
    go.touch()
    assert [finished(server, run)["outcome"] for run in others] == ["finished", "finished"]


# Counts the page's intervals that ask for the listing of runs, by the function they call, so that a test can wait
# for the asking to end.
LISTING_TIMERS = """(() => {
  const live = new Set();
  const set = window.setInterval.bind(window);
  const clear = window.clearInterval.bind(window);
  window.setInterval = (fn, ms, ...rest) => {
    const id = set(fn, ms, ...rest);
    if (fn && fn.name === "listRuns") live.add(id);
    return id;
  };
  window.clearInterval = (id) => {
    live.delete(id);
    return clear(id);
  };
  window.listingTimers = () => live.size;
})();"""


def test_cancelling_the_last_run_that_waits_for_a_place_ends_the_asking(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    other = g.branch_worktree(repo, "other", {"other.txt": "other\n"}, "Add other")
    other_review = coduck.opened(coduck(other, "review", "new", note("# Add other\n")))
    server = serve(start_server, tmp_path)
    go = tmp_path / "go"
    elsewhere = [started(server, other_review, "sql", [f"wait for {go}"], INSTALLED) for _ in range(2)]
    page.add_init_script(LISTING_TIMERS)
    knows_the_key(page)
    review(page, server, name)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo waits"))
    shown = runnable(preview_tab(page))

    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=run-row]")).to_have_attribute("data-phase", "waiting")
    page.wait_for_function("() => window.listingTimers() === 1")
    shown.locator("[data-cd=run-cancel]").click()
    expect(shown.locator("[data-cd=run-row]")).to_have_count(0)

    page.wait_for_function("() => window.listingTimers() === 0", timeout=15_000)
    go.touch()
    assert [finished(server, run)["outcome"] for run in elsewhere] == ["finished", "finished"]


def test_a_start_refused_as_a_place_frees_is_tried_again(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo started"))
    shown = runnable(preview_tab(page))
    starts = f"**/api/reviews/{name}/runs"
    refused = []

    def refuse_once(route) -> None:
        if route.request.method == "POST" and not refused:
            refused.append(route.request.url)
            route.fulfill(status=409, content_type="application/json", body=json.dumps({"error": "two runs go at once at most: wait for one to end, or stop one"}))
        else:
            route.continue_()

    page.route(starts, refuse_once)
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=output-text]")).to_have_text("started")
    assert len(refused) == 1


def test_a_cancel_refused_for_the_key_is_sent_again_with_it(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo held\nsleep 300"))
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=run-lines]")).to_have_text("held")
    refused = []

    def refuse_once(route) -> None:
        if route.request.method == "DELETE" and not refused:
            refused.append(route.request.url)
            route.fulfill(status=403, content_type="application/json", body=json.dumps({"error": "no key"}))
        else:
            route.continue_()

    page.route("**/api/runs/*", refuse_once)
    shown.locator("[data-cd=run-cancel]").click()
    expect(page.locator("[data-cd=key-dialog]")).to_be_visible()
    page.locator("[data-cd=key-input]").fill(keyed()["X-Coduck-Key"])
    page.locator("[data-cd=key-save]").click()
    expect(shown.locator("[data-cd=output]")).to_have_count(1)
    (_, outs), = outputs_of(page, write_tab(page).input_value())
    assert dict(outs[0][0])["stopped"].startswith("cancelled at")


def test_a_cancel_of_another_pages_run_refused_for_the_key_is_sent_again(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    run = started(server, name, "sql", ["echo held\nsleep 300"], INSTALLED)
    knows_the_key(page)
    review(page, server, name)
    elsewhere = page.locator("[data-cd=other-runs] [data-cd=other-run]")
    expect(elsewhere).to_have_count(1)
    refused = []

    def refuse_once(route) -> None:
        if route.request.method == "DELETE" and not refused:
            refused.append(route.request.url)
            route.fulfill(status=403, content_type="application/json", body=json.dumps({"error": "no key"}))
        else:
            route.continue_()

    page.route("**/api/runs/*", refuse_once)
    elsewhere.locator("[data-cd=other-cancel]").click()
    expect(page.locator("[data-cd=key-dialog]")).to_be_visible()
    page.locator("[data-cd=key-input]").fill(keyed()["X-Coduck-Key"])
    page.locator("[data-cd=key-save]").click()

    assert finished(server, run)["outcome"] == "stopped"
    expect(elsewhere).to_have_count(0)


def test_a_request_about_a_run_that_never_ends_counts_as_unanswered(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    go = tmp_path / "go"
    page.locator(f"{CONV} textarea").fill(block("sql run", f"echo held\nwait for {go}"))
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=run-lines]")).to_have_text("held")

    page.route("**/api/runs/*", lambda route: None)
    expect(shown.locator("[data-cd=run-unanswered]")).to_contain_text("The server does not answer", timeout=20_000)
    page.unroute("**/api/runs/*")
    go.touch()
    expect(shown.locator("[data-cd=output-text]")).to_have_text("held", timeout=20_000)


def held_starts(page, name) -> list:
    """Sends every start of a run to the server but holds back its answer: each held start is its route and the
    server's answer, for the test to let through."""
    held: list = []

    def hold(route) -> None:
        if route.request.method == "POST":
            held.append((route, route.fetch()))
        else:
            route.continue_()

    page.route(f"**/api/reviews/{name}/runs", hold)
    return held


@pytest.mark.parametrize("cancel", [False, True], ids=["waited for", "cancelled meanwhile"])
def test_a_start_answered_late_is_waited_for_and_never_sent_twice(repo, coduck, start_server, note, isolated, tmp_path, page, cancel):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    go = tmp_path / "go"
    page.locator(f"{CONV} textarea").fill(block("sql run", f"echo held\nwait for {go}"))
    shown = runnable(preview_tab(page))
    held = held_starts(page, name)

    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=run-unanswered]")).to_contain_text("The server has not answered the start yet", timeout=20_000)
    expect(shown.locator("[data-cd=run-row]")).to_have_attribute("data-phase", "starting")
    shown.locator("[data-cd=run-block]").click()
    if cancel:
        shown.locator("[data-cd=run-cancel]").click()
    ((route, answer),) = held
    route.fulfill(response=answer)
    run = answer.json()["run"]

    assert [r["id"] for r in going_runs(server, name)] in ([run], [])
    if cancel:
        assert finished(server, run)["outcome"] == "stopped"
        expect(shown.locator("[data-cd=run-row]")).to_have_count(0)
    else:
        expect(shown.locator("[data-cd=run-lines]")).to_have_text("held")
        expect(shown.locator("[data-cd=run-unanswered]")).to_have_count(0)
        go.touch()
        expect(shown.locator("[data-cd=output-text]")).to_have_text("held")
    assert len(held) == 1


def test_the_same_text_with_another_end_is_not_the_same_output(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ends.\n\n" + block("sql run", "echo x\nsleep 300") + "\n" + output("duckdb: 1.5.6 (standin)", "", "x")))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    shown = runnable(message(page, "Ends."))
    shown.locator("[data-cd=run-block]").click()
    answer_yes(page)
    expect(shown.locator("[data-cd=run-lines]")).to_have_text("x")
    shown.locator("[data-cd=run-cancel]").click()

    differs = shown.locator("[data-cd=run-differs]")
    expect(differs).to_contain_text("Your output on 1.5.6 differs from the stored one in how it ended: stopped: cancelled at")
    expect(shown.locator("[data-cd=run-same]")).to_have_count(0)
    expect(differs.locator("[data-cd=output]")).to_have_count(2)


def test_the_same_text_without_the_stored_exit_status_is_not_the_same_output(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Exits.\n\n" + block("sql run", "echo x") + "\n" + output("duckdb: 1.5.6 (standin)", "exit: 3", "", "x")))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    shown = runnable(message(page, "Exits."))
    shown.locator("[data-cd=run-block]").click()
    answer_yes(page)

    differs = shown.locator("[data-cd=run-differs]")
    expect(differs).to_contain_text("Your output on 1.5.6 differs from the stored one in how it ended: exit: none in yours, 3 in the stored one.")
    expect(shown.locator("[data-cd=run-same]")).to_have_count(0)


def test_header_values_a_run_reports_are_kept_as_text(repo, coduck, start_server, note, isolated, tmp_path, page):
    standin_duckdb(isolated.home / ".duckdb" / "cli" / "1.5.6" / "duckdb", "1.5.6\x1b[1m\x07")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo plain"))
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=output]")).to_have_count(1)

    assert write_tab(page).input_value() == block("sql run", "echo plain") + "\n" + output("duckdb: 1.5.6 (standin)", "", "plain")


def test_paths_under_the_home_folder_are_short_without_an_installed_duckdb(coduck, start_server, note, isolated, tmp_path, page):
    home_repo = g.make_repo(isolated.home / "work")
    sf.seed(isolated, sf.REVIEWED, message=sf.MADE_FOR_REVIEWS)
    name = coduck.opened(coduck(home_repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "SELECT 1;"))))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    runnable(page.locator(".desc-inner")).locator("[data-cd=run-pick]").click()

    expect(picker(page).locator("[data-cd=pick-builds]")).to_contain_text(f"~/{home_repo.worktree.relative_to(isolated.home)}")


HOW_TO_RUN = "Shift Enter in Write runs the block the caret is in."


def says(scope, words: str) -> None:
    """The element shows and says the words, since a hidden one keeps its text."""
    expect(scope).to_be_visible()
    expect(scope).to_have_text(words)


def there_but_hidden(scope) -> None:
    """The element is on the page and hidden, which to_be_hidden alone does not tell from its being absent."""
    expect(scope).to_have_count(1)
    expect(scope).to_be_hidden()


def test_the_composer_says_how_to_run_and_runs_from_the_write_tab(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6", "2.0.1")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    review(page, server, name)
    area = page.locator(f"{CONV} textarea")
    hint = page.locator(f"{CONV} [data-cd=run-hint]")
    caret = page.locator(f"{CONV} [data-cd=run-strip] [data-cd=run-caret]")
    area.fill("Nothing here runs.\n\n" + block("python", "print(1)"))
    expect(page.locator(f"{CONV} [data-cd=run-strip]")).to_have_count(1)
    there_but_hidden(hint)
    there_but_hidden(caret)

    written = "Before.\n\n" + block("sql run", "echo from the strip") + "\nAfter."
    area.fill(written)
    says(hint, HOW_TO_RUN)
    expect(caret).to_have_text("Put the caret in a block to run it.")
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", written.index("from the strip"))
    expect(caret.locator("[data-cd=run-block]")).to_have_text("Run on 2.0.1")
    expect(caret).to_contain_text("the SQL block the caret is in")
    choose(page, caret, INSTALLED)
    picker(page).locator("[data-cd=pick-cancel]").click()
    expect(caret.locator("[data-cd=run-block]")).to_have_text("Run on 1.5.6")

    caret.locator("[data-cd=run-block]").click()
    asked = page.locator("[data-cd=key-dialog]")
    asked.locator("[data-cd=key-input]").fill(keyed()["X-Coduck-Key"])
    asked.locator("[data-cd=key-save]").click()
    expect(area).to_have_value("Before.\n\n" + block("sql run", "echo from the strip") + "\n" + output("duckdb: 1.5.6 (standin)", "", "from the strip") + "\nAfter.")
    assert server.drafts(name) == []

    preview_tab(page)
    expect(hint).to_be_visible()
    expect(page.locator(f"{CONV} [data-cd=run-strip]")).to_have_count(0)
    write_tab(page).fill("No block now.")
    there_but_hidden(hint)
    there_but_hidden(caret)

    page.locator("[data-cd=open-post], [data-act=open-post]").first.click()
    summary = page.locator('[data-cd=composer][data-key="summary"]')
    there_but_hidden(summary.locator("[data-cd=run-hint]"))
    summary.locator("textarea").fill("A summary.\n\n" + block("python run", "print(1)"))
    says(summary.locator("[data-cd=run-hint]"), HOW_TO_RUN)


DESIGN = "# Design\n\nA paragraph.\n\n" + block("python", "print(6 * 7)") + "\n" + block("sql run prices.sql", "echo priced") + "\n" + block("text", "not code") + "\nThe end.\n"
COPIED = block("python run", "print(6 * 7)")
IN_COPY = len(FENCE + "python run\n")


def rendered_design(page, server, name):
    review(page, server, name, "files")
    card = page.locator('[data-cd=file][data-path="design.md"]')
    card.locator("[data-cd=view][data-view=rendered]").click()
    return card


def comment_on(card, part):
    """The composer of a comment started by the plus beside a part of a rendered text."""
    part.hover()
    card.locator(".hovertool [data-act=block-comment]").click()
    composer = card.locator("[data-cd=composer]")
    expect(composer).to_be_visible()
    return composer


def test_run_this_code_copies_a_block_of_the_text_into_the_comment(repo, coduck, start_server, note, isolated, tmp_path, page):
    make_venv(repo.worktree / ".venv")
    g.commit_files(repo.worktree, {"design.md": DESIGN, "notes.txt": block("python", "print(1)")}, "Add the design and notes")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql", "select 42;"))))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    card = rendered_design(page, server, name)
    copy = card.locator("[data-cd=run-this-code]")

    for part in (card.locator(".ren-inner p", has_text="A paragraph."), card.locator(".ren-inner pre.cd-code", has_text="not code")):
        composer = comment_on(card, part)
        expect(composer.locator("[data-cd=composer-submit]")).to_be_visible()
        expect(copy).to_have_count(0)
        composer.locator("[data-act=cmp-cancel]").click()
        expect(composer).to_have_count(0)

    composer = comment_on(card, card.locator(".ren-inner pre.cd-code", has_text="print(6 * 7)"))
    area = composer.locator("textarea")
    copy.click()
    expect(area).to_have_value(COPIED)
    assert area.evaluate("(ta) => [document.activeElement === ta, ta.selectionStart, ta.selectionEnd]") == [True, IN_COPY, IN_COPY]
    page.keyboard.press("Shift+Enter")
    answer_yes(page)
    ran = COPIED + "\n" + output(f"python: {PYTHON}", "", "42")
    expect(area).to_have_value(ran)
    area.evaluate("(ta) => ta.setSelectionRange(0, 0)")
    copy.click()
    assert area.input_value() == ran
    assert area.evaluate("(ta) => ta.selectionStart") == IN_COPY
    assert server.drafts(name) == []
    assert (repo.worktree / "design.md").read_text() == DESIGN
    composer.locator("[data-act=cmp-cancel]").click()

    card.locator("[data-cd=view][data-view=diff]").click()
    card.locator(f'[data-cd=line][data-side=new][data-line="{DESIGN.splitlines().index("echo priced") + 1}"]').click()
    composer = card.locator("[data-cd=composer]")
    composer.locator("textarea").fill("Mine.")
    copy.click()
    expect(composer.locator("textarea")).to_have_value("Mine.\n\n" + block("sql run", "echo priced"))
    composer.locator("[data-act=cmp-cancel]").click()

    notes = page.locator('[data-cd=file][data-path="notes.txt"]')
    notes.locator('[data-cd=line][data-side=new][data-line="2"]').click()
    expect(notes.locator("[data-cd=composer] [data-cd=composer-submit]")).to_be_visible()
    expect(notes.locator("[data-cd=run-this-code]")).to_have_count(0)
    notes.locator("[data-act=cmp-cancel]").click()

    review(page, server, name)
    page.locator(".desc-inner pre.cd-code", has_text="select 42;").hover()
    page.locator(".desc-inner .hovertool [data-act=block-comment]").click()
    described = page.locator('[data-cd=composer][data-key="new:"]')
    described.locator("[data-cd=run-this-code]").click()
    expect(described.locator("textarea")).to_have_value(block("sql run", "select 42;"))
    described.locator("[data-cd=composer-submit]").click()
    expect(described).to_have_count(0)
    page.locator("[data-cd=draft] [data-act=draft-edit]").click()
    editing = page.locator('[data-cd=composer][data-key^="draft:"]')
    editing.locator("[data-cd=run-this-code]").click()
    expect(editing.locator("textarea")).to_have_value(block("sql run", "select 42;"))
    assert [(d["kind"], d["body"]) for d in server.drafts(name)] == [("thread", block("sql run", "select 42;"))]


DOES_NOT_RUN = "A suggestion is a change of lines and never runs, also when a block in it is marked run."


def test_a_suggestion_never_runs_and_says_so(repo, coduck, start_server, note, isolated, tmp_path, page):
    make_venv(repo.worktree / ".venv")
    g.commit_files(repo.worktree, {"design.md": DESIGN}, "Add the design")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    card = rendered_design(page, server, name)
    composer = comment_on(card, card.locator(".ren-inner pre.cd-code", has_text="print(6 * 7)"))
    area = composer.locator("textarea")
    said = composer.locator("[data-cd=suggestion-runs-not]")

    composer.locator("[data-act=cmp-suggest]").click()
    suggested = "````suggestion\n" + block("python", "print(6 * 7)") + "````\n"
    expect(area).to_have_value(suggested)
    there_but_hidden(said)
    marked = suggested.replace(FENCE + "python\n", FENCE + "python run\n")
    area.fill(marked)
    says(said, f"{DOES_NOT_RUN} Run this code puts a copy of the code into the comment, where Shift Enter runs it.")
    shown = preview_tab(page, "new:design.md")
    expect(shown.locator(".cd-suggestion")).to_have_count(1)
    expect(runnable(shown)).to_have_count(0)
    expect(said).to_be_visible()

    composer.locator("[data-cd=run-this-code]").click()
    expect(area).to_have_value(marked + "\n" + COPIED)
    page.keyboard.press("Shift+Enter")
    answer_yes(page)
    ran = marked + "\n" + COPIED + "\n" + output(f"python: {PYTHON}", "", "42")
    expect(area).to_have_value(ran)
    starts: list[str] = []
    page.on("request", lambda r: starts.append(r.url) if r.method == "POST" and r.url.endswith("/runs") else None)
    inside = ran.index("print(6 * 7)")
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", inside)
    expect(composer.locator("[data-cd=run-caret]")).to_have_text("Put the caret in a block to run it.")
    page.keyboard.press("Shift+Enter")
    expect(area).to_have_value(ran[:inside] + "\n" + ran[inside:])
    expect(composer.locator("[data-cd=run-caret]")).to_have_text("Put the caret in a block to run it.")
    assert starts == []
    composer.locator("[data-act=cmp-cancel]").click()
    expect(composer).to_have_count(0)

    composer = comment_on(card, card.locator(".ren-inner p", has_text="A paragraph."))
    composer.locator("[data-act=cmp-suggest]").click()
    composer.locator("textarea").fill("````suggestion\n" + block("python run", "print(1)") + "````\n")
    says(said, f"{DOES_NOT_RUN} To run code, write it in a block of its own outside the suggestion.")
    expect(composer.locator("[data-cd=run-this-code]")).to_have_count(0)
    assert server.drafts(name) == []


# Reads every spinner the selector finds, each with its turn so far, the length of a turn and the time of the page's
# clock, and marks each as read; while any spinner is one read before, it reads nothing, so that waiting for a
# reading waits until every spinner has been drawn anew.
SPINNERS = """(selector) => {
  const all = Array.from(document.querySelectorAll(selector));
  if (!all.length || all.some((el) => el.coduckRead)) return null;
  const now = document.timeline.currentTime;
  return all.map((el) => {
    el.coduckRead = true;
    const [turn] = el.getAnimations();
    const timing = turn ? turn.effect.getComputedTiming() : null;
    return timing ? [timing.progress, timing.duration, now] : null;
  });
}"""


def spinners_go_on(page, selector: str, count: int, redraws: int = 3) -> None:
    """Each spinner drawn anew stands where the one before it would stand by now, over several redraws."""
    before = page.wait_for_function(SPINNERS, arg=selector).json_value()
    assert len(before) == count and None not in before
    for _ in range(redraws):
        after = page.wait_for_function(SPINNERS, arg=selector).json_value()
        assert len(after) == count and None not in after
        for (was, turn, then), (now, _, at) in zip(before, after):
            gap = abs(now - (was + (at - then) / turn)) % 1
            assert min(gap, 1 - gap) < 0.1, (was, now, at - then)
        before = after


def test_the_spinner_goes_on_across_redraws(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    go = tmp_path / "go"
    written = block("sql run", f"echo turning\nwait for {go}")
    page.locator(f"{CONV} textarea").fill(written)
    shown = runnable(preview_tab(page))
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=run-lines]")).to_have_text("turning")

    spinners_go_on(page, f"{CONV} .cd-spin", 2)
    area = write_tab(page)
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", written.index("turning"))
    expect(page.locator(f"{CONV} [data-cd=run-caret] [data-cd=run-block]")).to_have_text("Running")
    spinners_go_on(page, f"{CONV} [data-cd=run-strip] [data-cd=run-progress] .cd-spin", 1)
    go.touch()
    expect(area).to_have_value(re.compile("duckdb: 1.5.6"))


SCRIPT = block("sql run s.sql", "echo one") + "\n" + block("sql run s.sql", "echo two")
SCRIPT_RAN = block("sql run s.sql", "echo one") + "\n" + output("duckdb: 1.5.6 (standin)", "", "one") + "\n" + block("sql run s.sql", "echo two") + "\n" + output("duckdb: 1.5.6 (standin)", "", "two")


def starts_a_run(page):
    return page.expect_request(lambda r: r.method == "POST" and r.url.endswith("/runs"))


def test_the_caret_stays_in_its_block_when_outputs_land_around_it(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    area = page.locator(f"{CONV} textarea")
    caret = page.locator(f"{CONV} [data-cd=run-caret]")
    area.fill(SCRIPT)
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", SCRIPT.index("echo two"))
    expect(caret).to_contain_text("the script s.sql, from its first part")

    with starts_a_run(page):
        caret.locator("[data-cd=run-block]").click()
    expect(area).to_have_value(SCRIPT_RAN)
    expect(caret).to_contain_text("the script s.sql, from its first part")
    expect(caret.locator("[data-cd=run-at-caret]")).to_have_attribute("data-index", "1")
    expect(caret).to_have_attribute("data-caret", str(SCRIPT_RAN.index("echo two")))
    with starts_a_run(page):
        caret.locator("[data-cd=run-block]").click()
    expect(page.locator(f"{CONV} [data-cd=run-strip] [data-cd=run-row]")).to_have_count(0)

    area.fill(SCRIPT)
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", SCRIPT.index("echo two") + 2)
    page.keyboard.press("Shift+Enter")
    expect(area).to_have_value(SCRIPT_RAN)
    there = SCRIPT_RAN.index("echo two") + 2
    assert area.evaluate("(ta) => [document.activeElement === ta, ta.selectionStart, ta.selectionEnd]") == [True, there, there]


# Marks the element the selector finds and says whether it was one not marked before, so that waiting for it waits
# until the element has been drawn anew.
DRAWN_ANEW = """(selector) => {
  const el = document.querySelector(selector);
  if (!el || el.coduckSeen) return false;
  el.coduckSeen = true;
  return true;
}"""


def test_the_strips_run_stays_put_while_another_block_runs(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    go = tmp_path / "go"
    written = block("sql run", f"echo going\nwait for {go}") + "\n" + block("sql run", "echo idle")
    area = page.locator(f"{CONV} textarea")
    area.fill(written)
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", written.index("going"))
    page.keyboard.press("Shift+Enter")
    expect(page.locator(f"{CONV} [data-cd=run-strip] [data-cd=run-lines]")).to_have_text("going")

    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", written.index("idle"))
    run = page.locator(f"{CONV} [data-cd=run-caret] [data-cd=run-block]")
    expect(run).to_have_text("Run on 1.5.6")
    run.evaluate("(el) => { el.coduckKept = true; }")
    for _ in range(3):
        page.wait_for_function(DRAWN_ANEW, arg=f"{CONV} [data-cd=run-strip] [data-cd=run-progress] .cd-spin")
    assert run.evaluate("(el) => el.coduckKept === true")

    page.evaluate("(at) => { document.querySelector('[data-act=set-mode][data-val=direct]').click(); document.querySelector(at).coduckKept = true; }", f"{CONV} [data-cd=run-caret] [data-cd=run-block]")
    expect(run).to_have_text("Run on 1.5.6")
    for _ in range(3):
        page.wait_for_function(DRAWN_ANEW, arg=f"{CONV} [data-cd=run-strip] [data-cd=run-progress] .cd-spin")
    assert run.evaluate("(el) => el.coduckKept === true")
    go.touch()
    expect(area).to_have_value(re.compile("going\n"))


def test_the_strip_follows_a_caret_that_only_the_document_reports(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    review(page, server, name)
    written = "Before.\n\n" + block("sql run", "echo here") + "\nAfter."
    area = page.locator(f"{CONV} textarea")
    area.fill(written)
    caret = page.locator(f"{CONV} [data-cd=run-caret]")
    expect(caret).to_have_text("Put the caret in a block to run it.")

    area.evaluate("(ta, at) => { ta.addEventListener('selectionchange', (e) => e.stopPropagation()); ta.focus(); ta.setSelectionRange(at, at); }", written.index("here"))
    expect(caret).to_have_text("Put the caret in a block to run it.")
    page.evaluate("() => document.dispatchEvent(new Event('selectionchange'))")
    expect(caret).to_contain_text("the SQL block the caret is in")


def test_run_this_code_copies_once_outside_an_open_fence_and_beside_a_named_part(repo, coduck, start_server, note, isolated, tmp_path, page):
    g.commit_files(repo.worktree, {"design.md": DESIGN}, "Add the design")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    card = rendered_design(page, server, name)
    composer = comment_on(card, card.locator(".ren-inner pre.cd-code", has_text="print(6 * 7)"))
    area = composer.locator("textarea")
    copy = composer.locator("[data-cd=run-this-code]")

    unfinished = "````suggestion\n" + block("python run", "print(6 * 7)")
    area.fill(unfinished)
    copy.click()
    closed = unfinished + "````\n\n" + COPIED
    expect(area).to_have_value(closed)
    assert [code for code, _ in outputs_of(page, closed)] == ["print(6 * 7)\n"]
    copy.click()
    assert area.input_value() == closed

    named = block("python run calc.py", "print(6 * 7)")
    area.fill(named)
    copy.click()
    expect(area).to_have_value(named + "\n" + COPIED)


def apart(a: dict, b: dict) -> bool:
    """Two boxes on the page share no point."""
    return a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"]


def test_a_narrow_composer_keeps_its_controls_inside(repo, coduck, start_server, note, isolated, tmp_path, page):
    g.commit_files(repo.worktree, {"design.md": DESIGN}, "Add the design")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    card = rendered_design(page, server, name)
    composer = comment_on(card, card.locator(".ren-inner pre.cd-code", has_text="print(6 * 7)"))
    composer.evaluate("(el) => { el.style.width = '420px'; }")

    outer = composer.bounding_box()
    assert outer and outer["width"] == 420
    controls = composer.locator(".cmp-tabs button")
    expect(controls).to_have_count(6)
    expect(composer.locator(".cmp-tabs [data-cd=run-this-code]")).to_have_count(1)
    boxes = [control.bounding_box() for control in controls.all()]
    for inner in boxes:
        assert inner and outer["x"] <= inner["x"] and inner["x"] + inner["width"] <= outer["x"] + outer["width"], (outer, inner)
        assert outer["y"] <= inner["y"] and inner["y"] + inner["height"] <= outer["y"] + outer["height"], (outer, inner)
    assert [(n, m) for n, a in enumerate(boxes) for m, b in enumerate(boxes) if n < m and a and b and not apart(a, b)] == []
    composer.locator("[data-act=cmp-suggest]").click()
    expect(composer.locator("textarea")).to_have_value(re.compile("^````suggestion\n"))


PY = block("python", "print(1)")
PY_FOUND = {"kind": "python", "code": "print(1)\n"}
SQL_FOUND = {"kind": "sql", "code": "select 1;\n"}
# What a comment on the lines from first to last, counted from 1, of each text finds to copy.
CODE_BLOCKS = [
    ("a code line", PY, 2, 2, PY_FOUND),
    ("the opening fence alone", PY, 1, 1, PY_FOUND),
    ("the closing fence alone", PY, 3, 3, PY_FOUND),
    ("the whole block", PY, 1, 3, PY_FOUND),
    ("lines across two blocks", PY + "\n" + block("sql", "select 1;"), 2, 6, None),
    ("a tilde fence", "~~~python\nprint(1)\n~~~\n", 2, 2, PY_FOUND),
    ("a fence indented two spaces", "  ```sql\n  select 1;\n  ```\n", 2, 2, SQL_FOUND),
    ("a fence in a list item", "- One.\n\n  ```python\n  print(1)\n  ```\n", 4, 4, PY_FOUND),
    ("a fence in a quote", "> ```sql\n> select 1;\n> ```\n", 2, 2, SQL_FOUND),
    ("python inside a markdown fence", "````markdown\n" + PY + "````\n", 3, 3, None),
    ("python with more words", "```python title=x\nprint(1)\n```\n", 2, 2, None),
    ("Python in capitals", "```Python\nprint(1)\n```\n", 2, 2, PY_FOUND),
    ("a block marked run", block("sql run", "select 1;"), 2, 2, SQL_FOUND),
    ("a block marked run with a file name", block("python run calc.py", "print(1)"), 2, 2, PY_FOUND),
    ("a block marked run with a bad file name", block("sql run bad!name", "select 1;"), 2, 2, None),
    ("another language", block("text", "print(1)"), 2, 2, None),
    ("an unclosed fence at the end", "Text.\n\n```python\nprint(1)\n", 4, 4, PY_FOUND),
    ("lines past the end", PY, 4, 5, None),
]


def test_the_block_a_comment_is_on_is_found_by_its_lines(repo, coduck, start_server, note, isolated, tmp_path, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    review(page, server, name)
    found = page.evaluate("(cases) => cases.map(([text, first, last]) => window.CoDuck.codeBlockAt(text, first, last))", [[text, first, last] for _, text, first, last, _ in CODE_BLOCKS])

    assert [(what, got) for (what, *_, want), got in zip(CODE_BLOCKS, found) if got != want] == []


def test_an_unchanged_copy_asks_as_the_block_it_was_copied_from(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"design.md": DESIGN}, "Add the design")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    card = rendered_design(page, server, name)
    dialog = trust_dialog(page)
    starts: list[str] = []
    page.on("request", lambda r: starts.append(r.url) if r.method == "POST" and r.url.endswith("/runs") else None)
    copied = block("sql run", "echo priced")

    composer = comment_on(card, runnable(card.locator(".ren-inner")).locator(".cd-run-code"))
    composer.locator("[data-cd=run-this-code]").click()
    area = composer.locator("textarea")
    expect(area).to_have_value(copied)
    page.keyboard.press("Shift+Enter")
    expect(dialog).to_contain_text(AGENT)
    expect(dialog).to_contain_text("copied from the file design.md on the branch")
    expect(dialog.locator("[data-cd=trust-code]")).to_have_text("echo priced")
    dialog.locator("[data-cd=trust-cancel]").click()
    expect(dialog).to_have_count(0)
    assert starts == []
    assert area.input_value() == copied

    changed = block("sql run", "echo prices")
    area.fill(changed)
    area.evaluate("(ta) => { ta.focus(); ta.setSelectionRange(ta.value.indexOf('echo'), ta.value.indexOf('echo')); }")
    page.keyboard.press("Shift+Enter")
    expect(area).to_have_value(changed + "\n" + output("duckdb: 1.5.6 (standin)", "", "prices"))
    expect(dialog).to_have_count(0)

    area.fill(copied)
    composer.locator("[data-cd=composer-submit]").click()
    drafted = runnable(card.locator("[data-cd=draft]"))
    drafted.locator("[data-cd=run-block]").click()
    expect(dialog).to_contain_text(AGENT)
    dialog.locator("[data-cd=trust-cancel]").click()
    expect(drafted.locator("[data-cd=run-live] > *")).to_have_count(0)

    page.locator("[data-cd=open-post], [data-act=open-post]").first.click()
    page.locator("[data-cd=post-confirm]").click()
    posted = runnable(card.locator("[data-cd=thread] [data-cd=message]"))
    expect(posted).to_have_count(1)
    posted.locator("[data-cd=run-block]").click()
    expect(dialog).to_contain_text(AGENT)
    answer_yes(page)
    expect(posted.locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("priced")


def asks_and_is_cancelled(page, block_) -> None:
    """Run on the block asks before running code of the review's author's, and Cancel runs nothing."""
    dialog = trust_dialog(page)
    block_.locator("[data-cd=run-block]").click()
    expect(dialog).to_contain_text(AGENT)
    dialog.locator("[data-cd=trust-cancel]").click()
    expect(dialog).to_have_count(0)
    expect(block_.locator("[data-cd=run-live] > *")).to_have_count(0)


def test_a_block_with_code_of_the_text_asks_wherever_the_comment_is(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"design.md": DESIGN, "notes.txt": block("sql", "echo priced")}, "Add the design and notes")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql", "echo described"))))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    card = rendered_design(page, server, name)
    dialog = trust_dialog(page)
    copied, mine = block("sql run", "echo priced"), block("sql run", "echo mine")

    comment_on(card, runnable(card.locator(".ren-inner")).locator(".cd-run-code")).locator("[data-cd=run-this-code]").click()
    composer = comment_on(card, card.locator(".ren-inner pre.cd-code", has_text="print(6 * 7)"))
    area = composer.locator("textarea")
    expect(area).to_have_value(copied)
    written = copied + "\n" + mine
    area.fill(written)
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", written.index("priced"))
    page.keyboard.press("Shift+Enter")
    expect(dialog).to_contain_text(AGENT)
    dialog.locator("[data-cd=trust-cancel]").click()
    expect(dialog).to_have_count(0)
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", written.index("mine"))
    page.keyboard.press("Shift+Enter")
    expect(area).to_have_value(written + "\n" + output("duckdb: 1.5.6 (standin)", "", "mine"))
    expect(dialog).to_have_count(0)

    composer.locator("[data-cd=composer-submit]").click()
    drafted = runnable(card.locator("[data-cd=draft]"))
    expect(drafted).to_have_count(2)
    asks_and_is_cancelled(page, drafted.nth(0))
    drafted.nth(1).locator("[data-cd=run-block]").click()
    expect(drafted.nth(1).locator("[data-cd=run-same]")).to_have_text("Your output on 1.5.6 is the same as the stored one.")
    expect(dialog).to_have_count(0)

    page.locator("[data-cd=open-post], [data-act=open-post]").first.click()
    page.locator("[data-cd=post-confirm]").click()
    posted = runnable(card.locator("[data-cd=thread] [data-cd=message]"))
    expect(posted).to_have_count(2)
    asks_and_is_cancelled(page, posted.nth(0))
    posted.nth(1).locator("[data-cd=run-block]").click()
    expect(posted.nth(1).locator("[data-cd=run-same]")).to_have_text("Your output on 1.5.6 is the same as the stored one.")
    expect(dialog).to_have_count(0)

    card.locator("[data-act=open-reply]").click()
    replying = card.locator('[data-cd=composer][data-key^="reply:"] textarea')
    replying.fill(copied)
    replying.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", copied.index("priced"))
    page.keyboard.press("Shift+Enter")
    expect(replying).to_have_value(copied + "\n" + output("duckdb: 1.5.6 (standin)", "", "priced"))
    expect(dialog).to_have_count(0)

    notes = page.locator('[data-cd=file][data-path="notes.txt"]')
    notes.locator('[data-cd=line][data-side=new][data-line="2"]').click()
    noted = notes.locator("[data-cd=composer] textarea")
    noted.fill(copied)
    noted.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", copied.index("priced"))
    page.keyboard.press("Shift+Enter")
    expect(noted).to_have_value(copied + "\n" + output("duckdb: 1.5.6 (standin)", "", "priced"))
    expect(dialog).to_have_count(0)

    review(page, server, name)
    page.locator(".desc-inner pre.cd-code", has_text="echo described").hover()
    page.locator(".desc-inner .hovertool [data-act=block-comment]").click()
    page.locator('[data-cd=composer][data-key="new:"] [data-cd=run-this-code]').click()
    page.keyboard.press("Shift+Enter")
    expect(dialog).to_contain_text(AGENT)
    expect(dialog).to_contain_text("copied from the description")
    dialog.locator("[data-cd=trust-cancel]").click()
    expect(dialog).to_have_count(0)


def test_a_copy_in_an_outdated_thread_asks_while_the_text_holds_its_code(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"design.md": DESIGN}, "Add the design")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    line = DESIGN.splitlines().index("A paragraph.") + 1
    server.new_thread(name, path="design.md", side="new", lines=(line, line), commit=g.head(repo.worktree), body="Outdated.\n\n" + block("sql run", "echo priced"))
    g.commit_files(repo.worktree, {"design.md": DESIGN.replace("A paragraph.", "A changed paragraph.")}, "Change the paragraph")
    knows_the_key(page)
    review(page, server, name, "files")

    expect(page.locator("[data-cd=thread][data-outdated=true]")).to_have_count(1)
    asks_and_is_cancelled(page, runnable(message(page, "Outdated.")))


def test_run_this_code_is_offered_on_the_branchs_side_only(repo, coduck, start_server, note, isolated, tmp_path, page):
    g.commit_on_main(repo, {"design.md": DESIGN}, "Add the design")
    g.rebase(repo.worktree)
    g.commit_files(repo.worktree, {"design.md": DESIGN.replace("print(6 * 7)", "print(6 * 8)")}, "Change the design")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    review(page, server, name, "files")
    card = page.locator('[data-cd=file][data-path="design.md"]')
    line = DESIGN.splitlines().index("print(6 * 7)") + 1

    card.locator(f'[data-cd=line][data-side=old][data-line="{line}"]').click()
    composer = card.locator("[data-cd=composer]")
    expect(composer.locator("[data-cd=composer-submit]")).to_be_visible()
    expect(composer.locator("[data-cd=run-this-code]")).to_have_count(0)
    composer.locator("[data-act=cmp-cancel]").click()
    card.locator(f'[data-cd=line][data-side=new][data-line="{line}"]').click()
    expect(composer.locator("[data-cd=run-this-code]")).to_be_visible()


def test_a_run_that_changes_the_default_shows_it_on_every_run(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6", "2.0.1")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "echo described"))))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    described = runnable(page.locator(".desc-inner"))
    expect(described.locator("[data-cd=run-block]")).to_have_text("Run on 2.0.1")
    page.locator(".desc-inner p").first.hover()
    page.locator(".desc-inner .hovertool [data-act=block-comment]").click()
    other = page.locator('[data-cd=composer][data-key="new:"]')
    other.locator("textarea").fill(block("sql run", "echo other"))
    other.locator("textarea").evaluate("(ta) => { ta.focus(); ta.setSelectionRange(ta.value.indexOf('echo'), ta.value.indexOf('echo')); }")
    expect(other.locator("[data-cd=run-caret] [data-cd=run-block]")).to_have_text("Run on 2.0.1")

    area = page.locator(f"{CONV} textarea")
    area.fill(block("sql run", "echo first"))
    area.evaluate("(ta) => { ta.focus(); ta.setSelectionRange(ta.value.indexOf('echo'), ta.value.indexOf('echo')); }")
    strip = page.locator(f"{CONV} [data-cd=run-caret]")
    choose(page, strip, INSTALLED)
    picker(page).locator("[data-cd=pick-cancel]").click()
    strip.locator("[data-cd=run-block]").click()
    expect(area).to_have_value(re.compile("duckdb: 1.5.6"))

    expect(described.locator("[data-cd=run-block]")).to_have_text("Run on 1.5.6")
    expect(other.locator("[data-cd=run-caret] [data-cd=run-block]")).to_have_text("Run on 1.5.6")


# The opening marks of the fence each text leaves open at its end, which would hold what is put after it.
OPEN_FENCES = [
    ("an open backtick fence", "Text.\n\n```python\nprint(1)\n", "```"),
    ("an open tilde fence", "~~~\nx\n", "~~~"),
    ("an open suggestion of four backticks", "````suggestion\n" + PY, "````"),
    ("an open fence in a list item", "- One.\n\n  ```python\n  print(1)\n", None),
    ("an open fence in an ordered list", "1. One.\n\n   ```sql\n   select 1;\n", None),
    ("an open fence in a quote", "> ```sql\n> select 1;\n", None),
    ("a closed fence", PY, None),
    ("a closed fence without a final line end", PY.rstrip("\n"), None),
    ("an indented opening", "   ```python\nprint(1)\n", "```"),
    ("four tildes and three after them", "~~~~\nx\n~~~\n", "~~~~"),
    ("backticks and tildes after them", "```\nx\n~~~\n", "```"),
    ("an opening line alone", FENCE, FENCE),
    ("no text", "", None),
]


def test_a_fence_left_open_is_found_by_the_table(repo, coduck, start_server, note, isolated, tmp_path, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    review(page, server, name)
    found = page.evaluate("(texts) => texts.map((text) => window.CoDuck.fenceLeftOpen(text))", [text for _, text, _ in OPEN_FENCES])

    assert [(what, got) for (what, _, want), got in zip(OPEN_FENCES, found) if got != want] == []


def ran(text: str) -> str:
    return output("duckdb: 1.5.6 (standin)", "", text)


def runs_with_the_caret_put(page, go, written: str, start: int, place: tuple[int, int], focused: bool) -> None:
    """Runs the script of the block at start, from the strip's Run or with Shift Enter, puts the selection at place
    while it runs, with the focus in the text or not, and lets the run end."""
    area = page.locator(f"{CONV} textarea")
    rows = page.locator(f"{CONV} [data-cd=run-strip] [data-cd=run-row]")
    go.unlink(missing_ok=True)
    area.fill(written)
    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", start)
    if focused:
        page.keyboard.press("Shift+Enter")
    else:
        page.locator(f"{CONV} [data-cd=run-caret] [data-cd=run-block]").click()
    expect(rows).to_have_attribute("data-phase", "running")
    area.evaluate("(ta, [a, b, focused]) => { if (focused) ta.focus(); ta.setSelectionRange(a, b); }", [*place, focused])
    if not focused:
        expect(page.locator(f"{CONV} [data-cd=run-caret]")).to_have_attribute("data-caret", str(place[0]))
    go.touch()
    expect(rows).to_have_count(0)


def test_a_caret_outside_the_blocks_keeps_its_place_when_outputs_land(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    area = page.locator(f"{CONV} textarea")
    caret = page.locator(f"{CONV} [data-cd=run-caret]")
    go = tmp_path / "go"
    first = block("sql run s.sql", f"echo one\nwait for {go}")
    second, third = block("sql run s.sql", "echo two"), block("sql run s.sql", "echo three")

    three = "Intro.\n\n" + first + "\nOne.\n\n" + second + "\nTwo.\n\n" + third
    three_ran = "Intro.\n\n" + first + "\n" + ran("one") + "\nOne.\n\n" + second + "\n" + ran("two") + "\nTwo.\n\n" + third + "\n" + ran("three")
    longer = first + "\n" + ran("a much longer output of the first part") + "\nOne.\n\n" + second + "\n" + ran("an even longer output of the second part") + "\nEnd.\n"
    shorter = first + "\n" + ran("one") + "\nOne.\n\n" + second + "\n" + ran("two") + "\nEnd.\n"
    alone = block("sql run", f"echo x\nwait for {go}")
    alone_ran = alone + "\n" + ran("x")

    at = three.index("Two.") + 1
    runs_with_the_caret_put(page, go, three, three.index("echo one"), (at, at), focused=False)
    expect(area).to_have_value(three_ran)
    expect(caret).to_have_attribute("data-caret", str(three_ran.index("Two.") + 1))
    expect(caret).to_have_text("Put the caret in a block to run it.")
    runs_with_the_caret_put(page, go, three, three.index("echo one"), (at, at), focused=True)
    expect(area).to_have_value(three_ran)
    assert area.evaluate("(ta) => [ta.selectionStart, ta.selectionEnd]") == [three_ran.index("Two.") + 1] * 2

    at = longer.index("One.") + 1
    runs_with_the_caret_put(page, go, longer, longer.index("echo one"), (at, at), focused=False)
    expect(area).to_have_value(shorter)
    expect(caret).to_have_attribute("data-caret", str(shorter.index("One.") + 1))
    runs_with_the_caret_put(page, go, longer, longer.index("echo one"), (at, longer.index("even longer")), focused=True)
    expect(area).to_have_value(shorter)
    assert area.evaluate("(ta) => [ta.selectionStart, ta.selectionEnd]") == [shorter.index("One.") + 1, shorter.index("\nEnd.") - 1]

    runs_with_the_caret_put(page, go, alone, alone.index("echo x"), (len(alone), len(alone)), focused=False)
    expect(area).to_have_value(alone_ran)
    expect(caret).to_have_attribute("data-caret", str(len(alone_ran)))
    runs_with_the_caret_put(page, go, alone, alone.index("echo x"), (len(alone), len(alone)), focused=True)
    expect(area).to_have_value(alone_ran)
    assert area.evaluate("(ta) => [ta.selectionStart, ta.selectionEnd]") == [len(alone_ran)] * 2


PARTS = [block("sql run s.sql", f"echo {n}") for n in ("one", "two", "three")]
THREE = "Intro.\n\n" + PARTS[0] + "\nOne.\n\n" + PARTS[1] + "\nTwo.\n\n" + PARTS[2]
THREE_RAN = "Intro.\n\n" + PARTS[0] + "\n" + ran("one") + "\nOne.\n\n" + PARTS[1] + "\n" + ran("two") + "\nTwo.\n\n" + PARTS[2] + "\n" + ran("three")
LONGER = PARTS[0] + "\n" + ran("a much longer output of the first part") + "\nOne.\n\n" + PARTS[1] + "\n" + ran("an even longer output of the second part") + "\nEnd.\n"
SHORTER = PARTS[0] + "\n" + ran("one") + "\nOne.\n\n" + PARTS[1] + "\n" + ran("two") + "\nEnd.\n"
ALONE = block("sql run", "echo x")
ALONE_RAN = ALONE + "\n" + ran("x")
# Where a place of the text before outputs were put in goes in the text after: the text before, the text after, the
# place before, and the place after.
MOVED = [
    ("before the first block", THREE, THREE_RAN, THREE.index("Intro.") + 2, THREE_RAN.index("Intro.") + 2),
    ("in a block's code", THREE, THREE_RAN, THREE.index("echo two") + 3, THREE_RAN.index("echo two") + 3),
    ("on a block's closing fence", THREE, THREE_RAN, THREE.index("One.") - 3, THREE_RAN.index(ran("one")) - 3),
    ("in the prose between parts 1 and 2", THREE, THREE_RAN, THREE.index("One.") + 4, THREE_RAN.index("One.") + 4),
    ("in the prose between parts 2 and 3", THREE, THREE_RAN, THREE.index("Two.") + 1, THREE_RAN.index("Two.") + 1),
    ("right after a block", THREE, THREE_RAN, THREE.index("One.") - 1, THREE_RAN.index("One.") - 1),
    ("at the end, right after the last block", THREE, THREE_RAN, len(THREE), len(THREE_RAN)),
    ("in prose after shorter outputs", LONGER, SHORTER, LONGER.index("One.") + 1, SHORTER.index("One.") + 1),
    ("in prose at the end after shorter outputs", LONGER, SHORTER, LONGER.index("End.") + 2, SHORTER.index("End.") + 2),
    ("in an old output", LONGER, SHORTER, LONGER.index("much longer"), SHORTER.index("\nOne.") - 1),
    ("in the blank line before an old output", LONGER, SHORTER, len(PARTS[0]), SHORTER.index("\nOne.") - 1),
    ("at the end of the text after one block", ALONE, ALONE_RAN, len(ALONE), len(ALONE_RAN)),
    ("past the end of a text whose blocks changed", THREE, ALONE, len(THREE), len(ALONE)),
    ("in a text whose blocks changed", THREE, ALONE, 3, 3),
    ("before the start", ALONE, ALONE_RAN, -4, 0),
]


def test_a_place_moves_with_the_outputs_by_the_table(repo, coduck, start_server, note, isolated, tmp_path, page):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    review(page, server, name)
    made = page.evaluate(
        "(cases) => cases.map(([old, writes]) => window.CoDuck.putOutputs(old, writes.map(([index, texts]) => ({ index, outputs: texts.map((t) => window.CoDuck.writeOutput({ duckdb: '1.5.6 (standin)' }, t)) }))))",
        [[THREE, [[0, ["one"]], [1, ["two"]], [2, ["three"]]]], [LONGER, [[0, ["one"]], [1, ["two"]]]], [ALONE, [[0, ["x"]]]]],
    )
    assert made == [THREE_RAN, SHORTER, ALONE_RAN]
    moved = page.evaluate("(cases) => cases.map(([old, text, at]) => window.CoDuck.movedBy(old, text)(at))", [[old, text, at] for _, old, text, at, _ in MOVED])

    assert [(what, got, want) for (what, *_, want), got in zip(MOVED, moved) if got != want] == []


def test_a_run_started_elsewhere_leaves_other_blocks_as_they_are_drawn(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6", "2.0.1")
    stored = output("duckdb: 2.0.1 (standin)", "", "two")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + block("sql run", "echo one") + "\n" + block("sql run", "echo two") + "\n" + stored)))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, name)
    described = runnable(page.locator(".desc-inner"))
    defaulted, chosen = described.nth(0), described.nth(1)
    chosen.locator("[data-cd=run-block]").click()
    answer_yes(page)
    expect(chosen.locator("[data-cd=run-same]")).to_be_visible()
    expect(defaulted.locator("[data-cd=run-block]")).to_have_text("Run on 2.0.1")
    for kept in (chosen.locator("[data-cd=run-go]"), chosen.locator("[data-cd=run-result]")):
        kept.evaluate("(el) => { el.coduckKept = true; }")

    area = page.locator(f"{CONV} textarea")
    area.fill(block("sql run", "echo elsewhere"))
    area.evaluate("(ta) => { ta.focus(); ta.setSelectionRange(ta.value.indexOf('echo'), ta.value.indexOf('echo')); }")
    strip = page.locator(f"{CONV} [data-cd=run-caret]")
    choose(page, strip, INSTALLED)
    picker(page).locator("[data-cd=pick-cancel]").click()
    strip.locator("[data-cd=run-block]").click()
    expect(area).to_have_value(re.compile("duckdb: 1.5.6"))

    expect(defaulted.locator("[data-cd=run-block]")).to_have_text("Run on 1.5.6")
    expect(chosen.locator("[data-cd=run-block]")).to_have_text("Run on 2.0.1")
    assert chosen.locator("[data-cd=run-go]").evaluate("(el) => el.coduckKept === true")
    assert chosen.locator("[data-cd=run-result]").evaluate("(el) => el.coduckKept === true")


def test_a_comment_on_a_file_that_did_not_load_asks_for_every_block(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"design.md": DESIGN}, "Add the design")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    line = DESIGN.splitlines().index("A paragraph.") + 1
    server.new_thread(name, path="design.md", side="new", lines=(line, line), commit=g.head(repo.worktree), body="Mine.\n\n" + block("sql run", "echo anything"))
    knows_the_key(page)
    page.route(lambda url: "/file?path=design.md" in url, lambda route: route.fulfill(status=500, content_type="application/json", body=json.dumps({"error": "the file could not be read"})))
    review(page, server, name, "files")

    expect(page.locator('[data-cd=file][data-path="design.md"]')).to_contain_text("This file did not load")
    asks_and_is_cancelled(page, runnable(message(page, "Mine.")))


OWNED = "# Owned\n\nA paragraph.\n\n" + block("sql linenums", "echo numbered") + "\n" + block("sql run", "echo priced") + "\nThe end.\n"


def test_the_code_the_text_holds_now_decides_whose_a_block_is(repo, coduck, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"owned.md": OWNED}, "Add a text with code")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server = serve(start_server, tmp_path)
    line = OWNED.splitlines().index("A paragraph.") + 1
    server.new_thread(name, path="owned.md", side="new", lines=(line, line), commit=g.head(repo.worktree), body="Mine.\n\n" + block("sql run", "echo numbered") + "\n" + block("sql run", "echo priced"))
    knows_the_key(page)
    review(page, server, name, "files")
    blocks_ = runnable(message(page, "Mine."))

    asks_and_is_cancelled(page, blocks_.nth(0))
    asks_and_is_cancelled(page, blocks_.nth(1))
    g.commit_files(repo.worktree, {"owned.md": OWNED.replace("echo priced", "echo repriced")}, "Change the code")
    expect(page.locator('[data-cd=file][data-path="owned.md"]')).to_contain_text("echo repriced")
    blocks_.nth(1).locator("[data-cd=run-block]").click()
    expect(blocks_.nth(1).locator("[data-cd=run-result] [data-cd=output-text]")).to_have_text("priced")
    expect(trust_dialog(page)).to_have_count(0)
    asks_and_is_cancelled(page, blocks_.nth(0))
