"""Rule 14: double hyphens only where git needs them."""

import ast
import io
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOUBLE = "-" * 2
GIT_ARGUMENT_FILES = {ROOT / "src" / "redline" / "git.py", ROOT / "tests" / "gitfixtures.py"}
VENDORED = ROOT / "src" / "redline" / "page" / "vendor"
SKILL = ROOT / "src" / "redline" / "SKILL.md"
FENCE = "-" * 3
LAYOUT = [
    "src/redline/git.py",
    "src/redline/review.py",
    "src/redline/cli.py",
    "src/redline/server.py",
    "src/redline/page/index.html",
    "src/redline/page/app.js",
    "src/redline/page/style.css",
    "src/redline/page/core.js",
    "src/redline/SKILL.md",
    "src/redline/tasks.py",
    "src/redline/page/tasks.js",
    "src/redline/page/blocks.js",
    "src/redline/page/state.js",
    "src/redline/page/list.js",
    "src/redline/page/review.js",
    "src/redline/page/files.js",
    "src/redline/page/threads.js",
    "src/redline/page/edits.js",
    "src/redline/page/tasktab.js",
    "src/redline/page/runs.js",
    "src/redline/page/picker.js",
    "src/redline/page/actions.js",
    "src/redline/page/files.css",
    "src/redline/page/threads.css",
    "src/redline/page/dialogs.css",
    "src/redline/page/list.css",
    "src/redline/page/tasks.css",
    "src/redline/page/runs.css",
]
COMMANDS = ["open", "base", "describe", "project", "show", "reply", "resolve", "reopen", "comment", "pull", "wait", "ready", "note", "done", "list", "serve", "bundle", "push", "register", "skill", "check", "version", "migrate", "key"]
SKIPPED_DIRS = {"__pycache__", ".pytest_cache"}
STRING_TOKENS = {tokenize.STRING, tokenize.FSTRING_MIDDLE}


def checked_files() -> list[Path]:
    return [
        path
        for top in ("src", "tests")
        for path in sorted((ROOT / top).rglob("*"))
        if path.is_file() and not SKIPPED_DIRS & set(path.relative_to(ROOT).parts) and not path.is_relative_to(VENDORED)
    ]


def docstring_lines(tree: ast.Module) -> set[int]:
    lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                lines.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    return lines


def outside_string_literals(path: Path) -> list[str]:
    """Every double hyphen of a Python file that is not inside a string literal, or is inside a docstring."""
    source = path.read_text()
    starts = [0]
    for line in source.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    docstrings = docstring_lines(ast.parse(source))
    literals = [
        (starts[token.start[0] - 1] + token.start[1], starts[token.end[0] - 1] + token.end[1])
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type in STRING_TOKENS and token.start[0] not in docstrings
    ]
    found = []
    index = source.find(DOUBLE)
    while index != -1:
        if not any(begin <= index and index + len(DOUBLE) <= end for begin, end in literals):
            found.append(f"{path.relative_to(ROOT)}:{source.count(chr(10), 0, index) + 1}")
        index = source.find(DOUBLE, index + 1)
    return found


def anywhere(path: Path) -> list[str]:
    try:
        text = path.read_text()
    except UnicodeDecodeError:
        return []
    return [f"{path.relative_to(ROOT)}:{n}" for n, line in enumerate(text.splitlines(), start=1) if DOUBLE in line]


def outside_front_matter(path: Path) -> list[str]:
    """Every double hyphen of the skill file outside the two lines that open and close its front matter, which the
    skill format requires."""
    lines = path.read_text().splitlines()
    closing = next((n for n in range(1, len(lines)) if lines[n] == FENCE), None) if lines[:1] == [FENCE] else None
    fences = set() if closing is None else {0, closing}
    return [f"{path.relative_to(ROOT)}:{n + 1}" for n, line in enumerate(lines) if DOUBLE in line and n not in fences]


CHECKS = dict.fromkeys(GIT_ARGUMENT_FILES, outside_string_literals) | {SKILL: outside_front_matter}


def test_no_double_hyphens_outside_git_arguments():
    missing = [path for path in LAYOUT if not (ROOT / path).is_file()]
    assert missing == [], "the check needs the files of the code layout to look at"

    found = [hit for path in checked_files() for hit in CHECKS.get(path, anywhere)(path)]

    assert found == []


def test_command_has_no_long_options(redline, tmp_path):
    top = redline(tmp_path, "-h")
    per_command = {name: redline(tmp_path, name, "-h") for name in COMMANDS}
    long_help = redline(tmp_path, DOUBLE + "help")

    assert top.status == 0, top.err
    assert [name for name in COMMANDS if name not in top.out] == []
    assert DOUBLE not in top.out + top.err
    assert {name: r.status for name, r in per_command.items() if r.status != 0} == {}
    assert [name for name, r in per_command.items() if DOUBLE in r.out + r.err] == []
    assert long_help.status == 2
