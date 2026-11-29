"""Rules 78 and 79 in the page. Run on a runnable block runs its script on what its picker chose, one run for each,
shows each run as it goes with Cancel, and puts the outputs where the block stands: into a text being written, in
place of the outputs that stood there; to this reader alone on a posted comment, with Post as a reply, or in a
Markdown file, with Keep as a suggested edit. Someone else's code asks first, a run specification is made from a
block, and every request about runs carries the key that the page asks for once.

The DuckDB programs and uv are stand-ins from runfixtures, so that no test fetches or builds anything, except in the
tests on the real DuckDB programs of the machine, which hold DuckDB to 1 GB and two threads."""

import json
import os
import re
import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
from conftest import AGENT
from outputcases import block
from runfixtures import (
    REAL_VERSIONS,
    SMALL_SQL,
    bin_with,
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
CONV = '[data-rl=composer][data-key="conv"]'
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
        working = sorted(entry.name for entry in Path("/proc").iterdir() if entry.name.isdigit() and inside(entry, root))
        if (not folders and not working) or time.monotonic() > deadline:
            break
        time.sleep(0.1)
    assert (folders, working) == ([], [])


def inside(entry: Path, root: Path) -> bool:
    try:
        return Path(os.readlink(entry / "cwd")).is_relative_to(root)
    except OSError:
        return False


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
    page.add_init_script(f"localStorage.setItem('redline.key', {json.dumps(keyed()['X-Redline-Key'])})")


def review(page, server, repo, tab: str | None = None) -> None:
    page.goto(server.url(f"/r/{repo.name}/1"))
    expect(page.locator(".prhead")).to_be_visible()
    if tab:
        page.locator(f"[data-rl=tab][data-tab={tab}]").click()


def runnable(scope):
    return scope.locator("[data-rl=runnable]")


def message(page, words: str):
    return page.locator("[data-rl=message]", has_text=words)


def on_attr(on: dict) -> str:
    return json.dumps(on, separators=(",", ":"))


def picker(page):
    return page.locator("[data-rl=run-picker]")


def choice(page, on: dict):
    return picker(page).locator(f"[data-rl=run-choice][data-on='{on_attr(on)}']")


def choose(page, scope, *ons: dict) -> None:
    """Opens the picker of the block in scope and checks exactly what is given."""
    scope.locator("[data-rl=run-pick]").click()
    expect(picker(page).locator("[data-rl=run-choice]").first).to_be_visible()
    boxes = picker(page).locator("[data-rl=run-choice]")
    for n in range(boxes.count()):
        box = boxes.nth(n)
        want = json.loads(box.get_attribute("data-on") or "{}") in ons
        if box.is_checked() != want:
            box.set_checked(want)
            expect(box).to_be_checked(checked=want)


def pick(page, scope, *ons: dict) -> None:
    """Runs the block in scope on exactly what is given, chosen in its picker."""
    choose(page, scope, *ons)
    picker(page).locator("[data-rl=run-start]").click()
    expect(picker(page)).to_have_count(0)


def write_tab(page, key: str = "conv"):
    page.locator(f'[data-act=cmp-tab][data-key="{key}"][data-tab=write]').click()
    return page.locator(f'textarea.cmp-text[data-key="{key}"]')


def preview_tab(page, key: str = "conv"):
    page.locator(f'[data-act=cmp-tab][data-key="{key}"][data-tab=preview]').click()
    return page.locator(f'[data-rl=composer][data-key="{key}"] .cmp-preview')


def outputs_of(page, text: str) -> list:
    """Each runnable block of the text with its outputs, as the page reads them: the header fields and the text."""
    return page.evaluate("(text) => window.Redline.readRunBlocks(text).map((b) => [b.code, b.outputs.map((o) => [o.fields, o.text])])", text)


def answer_yes(page) -> None:
    dialog = page.locator("[data-rl=trust-dialog]")
    expect(dialog).to_be_visible()
    dialog.locator("[data-rl=trust-run]").click()
    expect(dialog).to_have_count(0)


def test_run_in_a_comment_being_written_puts_the_output_into_the_text(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6", "2.0.1")
    make_venv(repo.worktree / ".venv")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, repo)
    colours = "echo \x1b[1;32mone\x1b[0m"
    written = "Two runs.\n\n" + block("sql run", colours) + "\n" + output("duckdb: 0.0.1", "", "old") + "\n" + output("duckdb: 0.0.2", "", "older") + "\nAfter.\n"

    page.locator(f"{CONV} textarea").fill(written)
    shown = runnable(preview_tab(page))
    pick(page, shown, INSTALLED, NEWER)
    expect(shown.locator("[data-rl=output]")).to_have_count(2)
    expect(shown.locator("[data-rl=run-config]")).to_have_text(["1.5.6", "2.0.1"])
    area = write_tab(page)

    assert area.input_value() == "Two runs.\n\n" + block("sql run", colours) + "\n" + output("duckdb: 1.5.6 (standin)", "", "one") + "\n" + output("duckdb: 2.0.1 (standin)", "", "one") + "\nAfter.\n"
    assert server.drafts(repo.name, 1) == []

    page.locator("[data-rl=note-add]").click()
    script = block("python run calc.py", "raise ValueError('no')") + "\nBetween.\n\n" + block("python run calc.py", "print(2)")
    page.locator("[data-rl=note-text]").fill(script)
    parts = runnable(page.locator("[data-rl=note-preview]"))
    expect(parts).to_have_count(2)
    parts.nth(1).locator("[data-rl=run-block]").click()
    expect(parts.nth(1).locator("[data-rl=output]")).to_have_count(1)
    text = page.locator("[data-rl=note-text]").input_value()
    (first, raised), (second, after) = outputs_of(page, text)

    assert [first, second] == ["raise ValueError('no')\n", "print(2)\n"]
    assert raised[0][0] == [["python", PYTHON], ["exit", "1"]] and "ValueError: no" in raised[0][1]
    assert after == [[[["python", PYTHON], ["stopped", "not run, part 1 raised ValueError"]], ""]]
    assert text.startswith(block("python run calc.py", "raise ValueError('no')") + "\n" + FENCE + "output v1\n")


def test_shift_enter_runs_the_block_under_the_caret(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    make_venv(repo.worktree / ".venv")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, repo)
    go = tmp_path / "go"
    code = f"echo caret\nwait for {go}"
    written = "Before.\n\n" + block("sql run", code) + "\nAfter."
    area = page.locator(f"{CONV} textarea")
    area.fill(written)

    area.evaluate("(ta, at) => { ta.focus(); ta.setSelectionRange(at, at); }", written.index("caret"))
    page.keyboard.press("Shift+Enter")
    strip = page.locator(f"{CONV} [data-rl=run-strip]")
    expect(strip.locator("[data-rl=run-row]")).to_have_attribute("data-phase", "running")
    expect(strip.locator("[data-rl=run-lines]")).to_have_text("caret")
    assert area.input_value() == written
    go.touch()
    expect(area).to_have_value(re.compile("duckdb: 1.5.6"))
    assert area.input_value() == "Before.\n\n" + block("sql run", code) + "\n" + output("duckdb: 1.5.6 (standin)", "", "caret") + "\nAfter."
    expect(strip.locator("[data-rl=run-row]")).to_have_count(0)

    now = area.input_value()
    area.evaluate("(ta) => { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }")
    page.keyboard.press("Shift+Enter")
    expect(area).to_have_value(now + "\n")
    expect(strip.locator("[data-rl=run-row]")).to_have_count(0)

    page.locator(f"{CONV} [data-rl=insert-python]").click()
    expect(area).to_have_value(now + "\n\n" + block("python run", ""))
    assert area.evaluate("(ta) => [ta.selectionStart, ta.selectionEnd]") == [len(now) + 2 + len(FENCE + "python run\n")] * 2
    page.keyboard.type("print(6 * 7)")
    page.keyboard.press("Shift+Enter")
    expect(area).to_have_value(re.compile(r"\n\n42\n" + FENCE + r"\n$"))
    assert area.input_value() == now + "\n\n" + block("python run", "print(6 * 7)") + "\n" + output(f"python: {PYTHON}", "", "42")


def test_a_run_on_a_posted_comment_is_private_and_can_be_posted_as_a_reply(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + block("sql run", "echo described")))
    server = serve(start_server, tmp_path)
    mine = "Mine.\n\n" + block("sql run", "echo private")
    line = 1
    tid = server.new_thread(repo.name, 1, path="doc.md", side="new", lines=(line, line), commit=g.head(repo.worktree), body=mine)
    knows_the_key(page)
    review(page, server, repo, "files")

    posted = runnable(message(page, "Mine."))
    posted.locator("[data-rl=run-block]").click()
    result = posted.locator("[data-rl=run-result]")
    expect(result.locator("[data-rl=output-text]")).to_have_text("private")
    expect(result.locator("[data-rl=run-private]")).to_have_text(PRIVATE)
    expect(result.locator("[data-rl=run-reply]")).to_be_visible()
    assert [e["body"] for e in server.thread(repo.name, 1, tid)["events"] if e["type"] == "message"] == [mine]
    assert server.drafts(repo.name, 1) == []

    review(page, server, repo, "files")
    expect(runnable(message(page, "Mine."))).to_have_count(1)
    expect(page.locator("[data-rl=run-result]")).to_have_count(0)

    posted.locator("[data-rl=run-block]").click()
    expect(result.locator("[data-rl=output-text]")).to_have_text("private")
    result.locator("[data-rl=run-reply]").click()
    expect(result).to_have_count(0)
    replies = server.drafts(repo.name, 1)
    assert [(d["kind"], d["thread"]) for d in replies] == [("reply", tid)]
    assert replies[0]["body"] == "Ran my block again on duckdb 1.5.6:\n\n" + block("sql run", "echo private") + "\n" + output("duckdb: 1.5.6 (standin)", "", "private")
    assert [e["body"] for e in server.thread(repo.name, 1, tid)["events"] if e["type"] == "message"] == [mine]

    review(page, server, repo)
    described = runnable(page.locator(".desc-inner"))
    described.locator("[data-rl=run-block]").click()
    answer_yes(page)
    expect(described.locator("[data-rl=run-result] [data-rl=output-text]")).to_have_text("described")
    expect(described.locator("[data-rl=run-reply], [data-rl=run-keep]")).to_have_count(0)
    described.locator("[data-rl=run-discard]").click()
    expect(described.locator("[data-rl=run-result]")).to_have_count(0)


GUIDE = "# Guide\n\n" + block("sql run", "echo kept") + "\n" + output("duckdb: 0.1.0", "", "old") + "\nThe end.\n"


def test_a_run_in_a_file_can_be_kept_as_a_suggested_edit(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"guide.md": GUIDE}, "Add the guide")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, repo, "files")

    card = page.locator('[data-rl=file][data-path="guide.md"]')
    card.locator("[data-rl=view][data-view=rendered]").click()
    shown = runnable(card.locator(".ren-inner"))
    shown.locator("[data-rl=run-block]").click()
    answer_yes(page)
    result = shown.locator("[data-rl=run-result]")
    expect(result.locator("[data-rl=output-text]")).to_have_text("kept")
    expect(result.locator("[data-rl=run-private]")).to_have_text("Only you see it, and it is gone when you reload the page; the file does not change.")
    expect(shown.locator(":scope > [data-rl=outputs] [data-rl=output-text]")).to_have_text("old")
    assert server.drafts(repo.name, 1) == []

    result.locator("[data-rl=run-keep]").click()
    expect(card.locator("[data-rl=edit-draft]")).to_have_count(1)
    expect(page.locator("[data-rl=run-result]")).to_have_count(0)
    drafts = server.drafts(repo.name, 1)
    assert [(d["kind"], d["path"]) for d in drafts] == [("edit", "guide.md")]
    assert drafts[0]["text"] == "# Guide\n\n" + block("sql run", "echo kept") + "\n" + output("duckdb: 1.5.6 (standin)", "", "kept") + "\nThe end.\n"
    assert (repo.worktree / "guide.md").read_text() == GUIDE


def test_running_shows_progress_and_cancel_stops_it(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    make_venv(repo.worktree / ".venv")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    hold, go = tmp_path / "hold", tmp_path / "go"
    release = standin_duckdb(tmp_path / "uv-cache" / "duckdb_cli" / "duckdb", "1.5.3")
    server = serve(start_server, tmp_path, uv=standin_uv(tmp_path / "uv-bin", release=release, hold=hold))
    knows_the_key(page)
    review(page, server, repo)
    code = f"echo first\nwait for {go}"
    page.locator(f"{CONV} textarea").fill(block("sql run", code))
    shown = runnable(preview_tab(page))

    choose(page, shown)
    picker(page).locator("[data-rl=run-version]").fill("1.5.3")
    picker(page).locator("[data-rl=run-version-add]").click()
    expect(choice(page, {"source": "release", "version": "1.5.3"})).to_be_checked()
    picker(page).locator("[data-rl=run-start]").click()
    row = shown.locator("[data-rl=run-row]")
    expect(row).to_have_attribute("data-phase", "fetching")
    expect(row.locator("[data-rl=run-phase]")).to_contain_text("Fetching through uv")
    expect(row.locator("[data-rl=run-time]")).to_have_text(re.compile(r"^\d+ s$"))
    expect(row.locator("[data-rl=run-prepare]")).to_contain_text("Downloading duckdb-cli")
    expect(shown.locator("[data-rl=run-block]")).to_have_text("Running")
    hold.touch()
    expect(row).to_have_attribute("data-phase", "running")
    expect(row.locator("[data-rl=run-lines]")).to_have_text("first")
    expect(row.locator("[data-rl=run-time]")).to_have_text(re.compile(r"^\d+(\.\d)? s of 60 s$"))
    shown.locator("[data-rl=run-block]").click()
    expect(row).to_have_count(1)
    row.locator("[data-rl=run-cancel]").click()
    expect(shown.locator("[data-rl=output]")).to_have_count(1)
    (_, outs), = outputs_of(page, write_tab(page).input_value())
    assert outs[0][1] == "first\n"
    assert re.fullmatch(r"cancelled at \d+(\.\d)? s", dict(outs[0][0])["stopped"])

    stubborn = "import signal, time\nsignal.signal(signal.SIGTERM, lambda *_: print('asked to end', flush=True))\nprint('first', flush=True)\ntime.sleep(60)"
    page.locator(f"{CONV} textarea").fill(block("python run", stubborn))
    shown = runnable(preview_tab(page))
    shown.locator("[data-rl=run-block]").click()
    row = shown.locator("[data-rl=run-row]")
    expect(row.locator("[data-rl=run-lines]")).to_have_text("first")
    row.locator("[data-rl=run-cancel]").click()
    expect(row).to_have_attribute("data-phase", "stopping")
    expect(row.locator("[data-rl=run-cancel]")).to_have_text("Stopping")
    expect(row.locator("[data-rl=run-lines]")).to_have_text(re.compile(r"^first\nasked to end"))
    expect(shown.locator("[data-rl=output]")).to_have_count(1, timeout=30_000)
    (_, outs), = outputs_of(page, write_tab(page).input_value())
    assert outs[0][1].startswith("first\nasked to end\n") and dict(outs[0][0])["stopped"].startswith("cancelled at")


def test_more_than_two_configurations_wait_their_turn(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.4.4", "1.5.6", "2.0.1")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, repo)
    go = tmp_path / "go"
    page.locator(f"{CONV} textarea").fill(block("sql run", f"echo turn\nwait for {go}"))
    shown = runnable(preview_tab(page))

    pick(page, shown, {"source": "installed", "version": "1.4.4"}, INSTALLED, NEWER)
    rows = shown.locator("[data-rl=run-row]")
    expect(rows).to_have_count(3)
    expect(rows.nth(1)).to_have_attribute("data-phase", "running")
    expect(rows.nth(0)).to_have_attribute("data-phase", "running")
    expect(rows.nth(2)).to_have_attribute("data-phase", "queued")
    expect(rows.nth(2).locator("[data-rl=run-phase]")).to_have_text("Waits for its turn: two runs go at once")
    go.touch()
    expect(shown.locator("[data-rl=output]")).to_have_count(3)
    expect(shown.locator("[data-rl=run-config]")).to_have_text(["1.4.4", "1.5.6", "2.0.1"])


def test_a_run_that_cannot_start_says_why(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server = serve(start_server, tmp_path)
    go = tmp_path / "go"
    others = [started(server, repo, "sql", [f"wait for {go}"], INSTALLED) for _ in range(2)]
    knows_the_key(page)
    review(page, server, repo)
    written = block("sql run", "echo refused")
    page.locator(f"{CONV} textarea").fill(written)
    shown = runnable(preview_tab(page))

    shown.locator("[data-rl=run-block]").click()
    failed = shown.locator("[data-rl=run-failed]")
    expect(failed).to_have_text(re.compile(r"DuckDB 1\.5\.6: Did not start: two runs go at once at most"))
    expect(shown.locator("[data-rl=run-row]")).to_have_count(0)
    assert write_tab(page).input_value() == written
    go.touch()
    assert [finished(server, run)["outcome"] for run in others] == ["finished", "finished"]


def test_someone_elses_code_asks_first(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    g.commit_files(repo.worktree, {"guide.md": GUIDE}, "Add the guide")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    redline.ok(repo.worktree, "-n", "other-agent", "reply", "conversation", note("First of theirs.\n\n" + block("sql run", "echo theirs, first")))
    redline.ok(repo.worktree, "-n", "other-agent", "reply", "conversation", note("Second of theirs.\n\n" + block("sql run", "echo theirs, second")))
    server = serve(start_server, tmp_path)
    server.act_ok(repo.name, 1, "direct", "reply", thread="conversation", body="Of mine.\n\n" + block("sql run", "echo mine"))
    knows_the_key(page)
    review(page, server, repo)
    dialog = page.locator("[data-rl=trust-dialog]")

    own = runnable(message(page, "Of mine."))
    own.locator("[data-rl=run-block]").click()
    expect(own.locator("[data-rl=run-result] [data-rl=output-text]")).to_have_text("mine")
    expect(dialog).to_have_count(0)

    first = runnable(message(page, "First of theirs."))
    first.locator("[data-rl=run-block]").click()
    expect(dialog).to_contain_text("other-agent")
    expect(dialog).to_contain_text("It runs on this machine as you, with your own permissions")
    expect(dialog.locator("[data-rl=trust-code]")).to_have_text("echo theirs, first")
    dialog.locator("[data-rl=trust-cancel]").click()
    expect(dialog).to_have_count(0)
    expect(first.locator("[data-rl=run-live] > *")).to_have_count(0)

    first.locator("[data-rl=run-block]").click()
    answer_yes(page)
    expect(first.locator("[data-rl=run-result] [data-rl=output-text]")).to_have_text("theirs, first")
    second = runnable(message(page, "Second of theirs."))
    second.locator("[data-rl=run-block]").click()
    expect(second.locator("[data-rl=run-result] [data-rl=output-text]")).to_have_text("theirs, second")
    expect(dialog).to_have_count(0)

    page.reload()
    first.locator("[data-rl=run-block]").click()
    expect(first.locator("[data-rl=run-result] [data-rl=output-text]")).to_have_text("theirs, first")
    expect(dialog).to_have_count(0)

    page.locator("[data-rl=tab][data-tab=files]").click()
    card = page.locator('[data-rl=file][data-path="guide.md"]')
    card.locator("[data-rl=view][data-view=rendered]").click()
    runnable(card).locator("[data-rl=run-block]").click()
    expect(dialog).to_contain_text(AGENT)
    answer_yes(page)
    expect(runnable(card).locator("[data-rl=run-result] [data-rl=output-text]")).to_have_text("kept")
    trusted = page.evaluate("() => Object.keys(localStorage).filter((k) => k.startsWith('redline.trust.')).map((k) => JSON.parse(localStorage.getItem(k)))")
    assert trusted == [["other-agent", AGENT]]


def test_a_specification_is_made_from_a_block_and_used_again(repo, redline, start_server, note, isolated, tmp_path, page):
    make_venv(repo.worktree / ".venv")
    interpreter = make_venv(tmp_path / "specified", duckdb="2.0.1", packages={"pandas": "2.2.3"}) / "bin" / "python"
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + block("python run", "import duckdb\nprint('again', duckdb.__version__)")))
    server = serve(start_server, tmp_path, uv=standin_uv(tmp_path / "uv-bin", interpreter=interpreter))
    knows_the_key(page)
    review(page, server, repo)
    code = "import duckdb\nimport pandas, os\nfrom collections import Counter\nprint(duckdb.__version__, pandas.__version__)"
    page.locator(f"{CONV} textarea").fill(block("python run", code))
    shown = runnable(preview_tab(page))

    choose(page, shown)
    expect(choice(page, VENV)).to_be_visible()
    picker(page).locator("[data-rl=spec-new]").click()
    dialog = page.locator("[data-rl=spec-dialog]")
    expect(dialog.locator("[data-rl=spec-name]")).to_have_value("duckdb 2.0.1 with pandas")
    expect(dialog.locator("[data-rl=spec-python]")).to_have_value("3.13")
    expect(dialog.locator("[data-rl=spec-requirements]")).to_have_value("duckdb==2.0.1\npandas")
    expect(dialog.locator("[data-rl=spec-from]")).to_contain_text("From the block's imports: duckdb, pandas.")
    dialog.locator("[data-rl=spec-name]").fill("pandas on 3.13")
    dialog.locator("[data-rl=spec-save]").click()
    expect(dialog).to_have_count(0)
    (spec,) = server.review(repo.name)["specs"]
    assert (spec["name"], spec["python"], spec["requirements"]) == ("pandas on 3.13", "3.13", ["duckdb==2.0.1", "pandas"])
    made = {"source": "spec", "spec": spec["id"]}
    expect(choice(page, made)).to_be_checked()
    expect(picker(page)).to_contain_text("pandas on 3.13")
    choice(page, VENV).set_checked(False)
    picker(page).locator("[data-rl=run-start]").click()
    expect(shown.locator("[data-rl=output]")).to_have_count(1)
    (_, outs), = outputs_of(page, write_tab(page).input_value())
    assert outs == [[[["python", PYTHON], ["duckdb", "2.0.1 (standin)"], ["packages", "pandas 2.2.3"]], "2.0.1 2.2.3\n"]]

    described = runnable(page.locator(".desc-inner"))
    choose(page, described, made)
    picker(page).locator("[data-rl=run-start]").click()
    answer_yes(page)
    expect(described.locator("[data-rl=run-result] [data-rl=output-text]")).to_have_text("again 2.0.1")

    choose(page, described, made)
    picker(page).locator(f"[data-rl=spec-change][data-spec='{spec['id']}']").click()
    expect(dialog.locator("[data-rl=spec-requirements]")).to_have_value("duckdb==2.0.1\npandas")
    dialog.locator("[data-rl=spec-requirements]").fill("duckdb==2.0.1\npandas\nnumpy")
    dialog.locator("[data-rl=spec-save]").click()
    expect(dialog).to_have_count(0)
    assert [s["requirements"] for s in server.review(repo.name)["specs"]] == [["duckdb==2.0.1", "pandas", "numpy"]]
    expect(picker(page)).to_contain_text("numpy")
    picker(page).locator(f"[data-rl=spec-change][data-spec='{spec['id']}']").click()
    dialog.locator("[data-rl=spec-remove]").click()
    expect(dialog).to_have_count(0)
    expect(choice(page, made)).to_have_count(0)
    assert server.review(repo.name)["specs"] == []


def test_nothing_to_run_on_says_what_to_install(repo, redline, start_server, note, isolated, tmp_path, page):
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + block("sql run", "SELECT 1;") + "\n" + block("python run", "print(1)")))
    server = serve(start_server, tmp_path, uv=None)
    knows_the_key(page)
    review(page, server, repo)
    sql, python = runnable(page.locator(".desc-inner")).nth(0), runnable(page.locator(".desc-inner")).nth(1)

    sql.locator("[data-rl=run-block]").click()
    nothing = picker(page).locator("[data-rl=run-nothing]")
    expect(nothing).to_contain_text("Nothing here runs SQL")
    expect(nothing).to_contain_text("curl -LsSf https://astral.sh/uv/install.sh | sh")
    expect(nothing).to_contain_text("curl https://install.duckdb.org | sh")
    expect(picker(page).locator("[data-rl=run-choice]")).to_have_count(0)
    expect(picker(page).locator("[data-rl=run-start]")).to_be_disabled()
    page.locator("[data-rl=run-picker] [data-act=modal-close]").first.click()
    expect(sql.locator("[data-rl=run-block]")).to_have_attribute("title", re.compile("^Nothing here runs SQL"))

    python.locator("[data-rl=run-block]").click()
    expect(nothing).to_contain_text("Nothing here runs Python")
    expect(nothing).to_contain_text("curl -LsSf https://astral.sh/uv/install.sh | sh")
    expect(nothing).to_contain_text(".venv")
    expect(page.locator("[data-rl=trust-dialog], [data-rl=key-dialog]")).to_have_count(0)


def test_runs_that_are_off_say_why(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    state().mkdir(parents=True, exist_ok=True)
    (state() / "runs").write_text("not a folder\n")
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, repo)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo off"))
    shown = runnable(preview_tab(page))

    shown.locator("[data-rl=run-block]").click()
    off = picker(page).locator("[data-rl=run-off]")
    expect(off).to_contain_text("runs are off")
    expect(off).to_contain_text("is no folder")
    expect(picker(page).locator("[data-rl=run-start]")).to_be_disabled()
    page.locator("[data-rl=run-picker] [data-act=modal-close]").first.click()
    expect(shown.locator("[data-rl=run-block]")).to_have_attribute("title", re.compile("runs are off"))


def test_the_page_asks_for_the_key_once(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server = serve(start_server, tmp_path)
    key = keyed()["X-Redline-Key"]
    review(page, server, repo)
    dialog = page.locator("[data-rl=key-dialog]")
    expect(page.locator(f"{CONV} textarea")).to_be_visible()
    expect(dialog).to_have_count(0)
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo keyed"))
    shown = runnable(preview_tab(page))

    shown.locator("[data-rl=run-block]").click()
    expect(dialog).to_contain_text("redline key")
    dialog.locator("[data-rl=key-input]").fill("0" * 64 if key != "0" * 64 else "1" * 64)
    dialog.locator("[data-rl=key-save]").click()
    expect(dialog.locator("[data-rl=key-error]")).to_contain_text("run redline key in a terminal")
    dialog.locator("[data-rl=key-input]").fill(key)
    dialog.locator("[data-rl=key-save]").click()
    expect(dialog).to_have_count(0)
    expect(shown.locator("[data-rl=output]")).to_have_count(1)
    assert page.evaluate("() => localStorage.getItem('redline.key')") == key

    shown.locator("[data-rl=run-block]").click()
    expect(shown.locator("[data-rl=run-row]")).to_have_count(0)
    expect(shown.locator("[data-rl=output]")).to_have_count(1)
    expect(dialog).to_have_count(0)
    page.reload()
    page.locator(f"{CONV} textarea").fill(block("sql run", "echo again"))
    shown = runnable(preview_tab(page))
    shown.locator("[data-rl=run-block]").click()
    expect(shown.locator("[data-rl=output-text]")).to_have_text("again")
    expect(dialog).to_have_count(0)


def test_the_picker_lists_what_the_block_can_run_on(repo, redline, start_server, note, isolated, tmp_path, page):
    installed(isolated, "1.5.6", "2.0.1")
    standin_duckdb(repo.worktree / "build" / "release" / "duckdb", "2.1.0")
    make_venv(repo.worktree / ".venv", duckdb="1.5.6")
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION + "\n" + block("sql run", "echo listed") + "\n" + block("python run", "print(1)")))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, repo)
    sql, python = runnable(page.locator(".desc-inner")).nth(0), runnable(page.locator(".desc-inner")).nth(1)

    sql.locator("[data-rl=run-pick]").click()
    expect(choice(page, INSTALLED)).to_be_visible()
    listed = [json.loads(box.get_attribute("data-on") or "{}") for box in picker(page).locator("[data-rl=run-choice]").all()]
    assert listed == [INSTALLED, NEWER, {"source": "build", "build": "release"}, *({"source": "release", "version": v} for v in ("1.5.0", "1.5.1", "1.5.2", "1.5.3", "1.5.4", "1.5.5", "2.0.0"))]
    expect(picker(page).locator("[data-rl=pick-installed]")).to_contain_text("run at once")
    expect(picker(page).locator("[data-rl=pick-releases]")).to_contain_text("fetched with uv the first time")
    expect(choice(page, NEWER)).to_be_checked()
    picker(page).locator("[data-rl=run-version]").fill("v1.4.4")
    picker(page).locator("[data-rl=run-version]").press("Enter")
    expect(choice(page, {"source": "release", "version": "1.4.4"})).to_be_checked()
    picker(page).locator("[data-rl=run-version]").fill("nope")
    picker(page).locator("[data-rl=run-version-add]").click()
    expect(picker(page).locator("[data-rl=run-version-error]")).to_have_text("A DuckDB version is three numbers, as 1.5.3.")
    expect(picker(page).locator("[data-rl=run-start]")).to_have_text("Run on 2")
    page.locator("[data-rl=run-picker] [data-act=modal-close]").first.click()
    expect(sql.locator("[data-rl=run-block]")).to_have_text("Run on 2")

    python.locator("[data-rl=run-pick]").click()
    expect(picker(page).locator("[data-rl=pick-venv]")).to_contain_text(f"Python {PYTHON}, duckdb 1.5.6")
    expect(choice(page, VENV)).to_be_checked()
    expect(picker(page).locator("[data-rl=pick-specs]")).to_contain_text("kept in the review for everyone in it")
    expect(picker(page).locator("[data-rl=spec-new]")).to_be_visible()


@pytest.mark.parametrize("version", sorted(REAL_VERSIONS))
def test_a_real_duckdb_runs_from_the_page(repo, redline, start_server, note, isolated, tmp_path, page, version):
    program = isolated.home / ".duckdb" / "cli" / version / "duckdb"
    program.parent.mkdir(parents=True)
    program.symlink_to(real_duckdb(version))
    redline.ok(repo.worktree, "open", note(g.DESCRIPTION))
    server = serve(start_server, tmp_path)
    knows_the_key(page)
    review(page, server, repo)
    code = f"{SMALL_SQL}\n.once elsewhere.txt\nselect 1;\nselect 42 as answer;"
    page.locator(f"{CONV} textarea").fill(block("sql run", code))
    shown = runnable(preview_tab(page))

    shown.locator("[data-rl=run-block]").click()
    expect(shown.locator("[data-rl=output-table] tbody td")).to_have_text(["42"])
    text = write_tab(page).input_value()
    (_, outs), = outputs_of(page, text)

    assert outs[0][0] == [["duckdb", f"{version} ({REAL_VERSIONS[version]})"]]
    assert "\x1b" not in text and "│ answer │" in outs[0][1]
