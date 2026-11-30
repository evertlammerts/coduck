"""Rule 14: double hyphens only where git needs them."""

import ast
import io
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOUBLE = "-" * 2
GIT_ARGUMENT_FILES = {ROOT / "src" / "coduck" / "git.py", ROOT / "tests" / "gitfixtures.py"}
VENDORED = ROOT / "src" / "coduck" / "page" / "vendor"
SKILL = ROOT / "src" / "coduck" / "SKILL.md"
FENCE = "-" * 3
LAYOUT = [
    "src/coduck/git.py",
    "src/coduck/review.py",
    "src/coduck/cli.py",
    "src/coduck/server.py",
    "src/coduck/page/index.html",
    "src/coduck/page/app.js",
    "src/coduck/page/style.css",
    "src/coduck/page/core.js",
    "src/coduck/SKILL.md",
    "src/coduck/tasks.py",
    "src/coduck/page/tasks.js",
    "src/coduck/page/blocks.js",
    "src/coduck/page/state.js",
    "src/coduck/page/list.js",
    "src/coduck/page/review.js",
    "src/coduck/page/files.js",
    "src/coduck/page/threads.js",
    "src/coduck/page/edits.js",
    "src/coduck/page/tasktab.js",
    "src/coduck/page/runs.js",
    "src/coduck/page/picker.js",
    "src/coduck/page/actions.js",
    "src/coduck/page/files.css",
    "src/coduck/page/threads.css",
    "src/coduck/page/dialogs.css",
    "src/coduck/page/list.css",
    "src/coduck/page/tasks.css",
    "src/coduck/page/runs.css",
]
COMMANDS = ["open", "base", "describe", "project", "show", "reply", "resolve", "reopen", "comment", "pull", "wait", "ready", "note", "done", "list", "serve", "bundle", "push", "register", "skill", "check", "version", "migrate", "key"]
SKIPPED_DIRS = {"__pycache__", ".pytest_cache"}
OLD_NAME = "red" + "line"
OLD_NAMES = (OLD_NAME, OLD_NAME.capitalize(), OLD_NAME.upper())
FORMATS_UNDER_THE_OLD_NAME = [ROOT / "src" / "coduck" / "schema" / str(number) for number in range(1, 6)]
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


def test_command_has_no_long_options(coduck, tmp_path):
    top = coduck(tmp_path, "-h")
    per_command = {name: coduck(tmp_path, name, "-h") for name in COMMANDS}
    long_help = coduck(tmp_path, DOUBLE + "help")

    assert top.status == 0, top.err
    assert [name for name in COMMANDS if name not in top.out] == []
    assert DOUBLE not in top.out + top.err
    assert {name: r.status for name, r in per_command.items() if r.status != 0} == {}
    assert [name for name, r in per_command.items() if DOUBLE in r.out + r.err] == []
    assert long_help.status == 2


def test_old_name_stays_only_where_it_is_history():
    """CoDuck was named otherwise until format 5. That name stays in the schemas of the formats written under it,
    which describe what those versions wrote, and nowhere else: not in a path, and not in a line of the source, the
    tests, the documentation or the deployment files."""
    beside = [ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "pyproject.toml", *sorted(path for path in (ROOT / "deploy").rglob("*") if path.is_file())]
    files = [path for path in [*checked_files(), *beside] if not any(path.is_relative_to(kept) for kept in FORMATS_UNDER_THE_OLD_NAME)]

    def lines(path: Path) -> list[str]:
        try:
            return path.read_text().splitlines()
        except UnicodeDecodeError:
            return []

    named = [str(path.relative_to(ROOT)) for path in files if any(name in str(path.relative_to(ROOT)) for name in OLD_NAMES)]
    found = [f"{path.relative_to(ROOT)}:{n}" for path in files for n, line in enumerate(lines(path), start=1) if any(name in line for name in OLD_NAMES)]

    assert (named, found) == ([], [])
