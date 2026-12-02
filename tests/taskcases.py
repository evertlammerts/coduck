"""The cases that the command (`coduck/tasks.py`) and the page (`page/core.js`, `page/tasks.js`) read epic and task
files by, so that the two cannot drift apart: rules 24 and 25. The cases of rule 26, the task items of an epic, are
the page's alone, since only the page reads an epic as Markdown. Lines count from 1."""

F = "-" * 3
STATES = "todo, in progress, paused, complete, cancelled"


def header(*lines: str) -> str:
    return "\n".join([F, *lines, F, "", "# Title", ""])


def scalar(key: str, line: int, value: str) -> dict:
    return {"key": key, "line": line, "value": value}


def listed(key: str, line: int, *items: str) -> dict:
    return {"key": key, "line": line, "items": list(items)}


def read(fields: list[dict], problems: list[list] | None = None) -> dict:
    return {"present": True, "unclosed": False, "crlf": False, "ok": not problems, "fields": fields, "problems": problems or []}


ABSENT = {"present": False, "unclosed": False, "crlf": False, "ok": False, "fields": [], "problems": []}
UNCLOSED = ABSENT | {"unclosed": True}
WINDOWS = ABSENT | {"crlf": True}

# name, text, what the header reads as
HEADERS = [
    ("a value, a list on lines, a list in brackets", header("state: in progress", "waits-for:", "  - one.task.md", "  - two.task.md", "pull-requests: [a/b#1, c/d#2]"), read([scalar("state", 2, "in progress"), listed("waits-for", 3, "one.task.md", "two.task.md"), listed("pull-requests", 6, "a/b#1", "c/d#2")])),
    ("an empty list in brackets and a key with nothing", header("waits-for: []", "pull-requests:"), read([listed("waits-for", 2), listed("pull-requests", 3)])),
    ("quotes are removed, and every value is text", header('state: "paused"', "since: 2026-11-11", "done: no", "version: 9.3", "items: ['a', \"c\"]"), read([scalar("state", 2, "paused"), scalar("since", 3, "2026-11-11"), scalar("done", 4, "no"), scalar("version", 5, "9.3"), listed("items", 6, "a", "c")])),
    ("a value keeps a colon and loses the space around it", header("title: one: two  "), read([scalar("title", 2, "one: two")])),
    ("a header with no field", f"{F}\n{F}\ntext", read([])),
    ("a header with no field, then three hyphens in the text", f"{F}\n{F}\n{F}\nstate: todo\n{F}\n", read([])),
    ("no header", "# Title\n\nstate: todo\n", ABSENT),
    ("an empty file", "", ABSENT),
    ("a byte order mark first", "\ufeff" + header("state: todo"), ABSENT),
    ("three hyphens with a space after", F + " \nstate: todo\n" + F + "\n", ABSENT),
    ("a header that never closes", F + "\nstate: todo\n\n# Title\n", UNCLOSED),
    ("an empty line", header("state: todo", "", "waits-for: []"), read([scalar("state", 2, "todo"), listed("waits-for", 4)], [[3, "an empty line inside the header"]])),
    ("a comment", header("# the state", "state: todo"), read([scalar("state", 3, "todo")], [[2, "a comment, which the header does not take"]])),
    ("a value inside a value", header("review:", "  repo: duckdb", "  number: 3"), read([listed("review", 2)], [[3, "an indented line that is no list item"], [4, "an indented line that is no list item"]])),
    ("a list item under a value", header("state: todo", "  - stray"), read([scalar("state", 2, "todo")], [[3, "an indented line that is no list item"]])),
    ("words that are no field", header("just some words"), read([], [[2, "not a field in the form key: value"]])),
    ("a key without a space after its colon", header("state:todo"), read([], [[2, "not a field in the form key: value"]])),
    ("a key twice", header("state: todo", "state: paused"), read([scalar("state", 2, "todo"), scalar("state", 3, "paused")], [[3, "the field state appears twice"]])),
    ("a list that does not close", header("waits-for: [one.task.md"), read([listed("waits-for", 2, "one.task.md")], [[2, "a list that opens with [ and never closes"]])),
    ("Windows line endings", header("state: todo").replace("\n", "\r\n"), WINDOWS),
    ("a list in brackets splits at every comma, quoted or not", header('waits-for: ["a,b.task.md", c]'), read([listed("waits-for", 2, '"a', 'b.task.md"', "c")])),
    ("only the space and the tab are space", header("state: todo\u0085", "since: \ufeff2026", "note: a\u2028b", "owner: \tx\t "), read([scalar("state", 2, "todo\u0085"), scalar("since", 3, "\ufeff2026"), scalar("note", 4, "a\u2028b"), scalar("owner", 5, "x")])),
    ("a tab where the space after the colon goes", header("state:\ttodo"), read([], [[2, "not a field in the form key: value"]])),
    ("a list item that starts with a tab", header("waits-for:", "  - \tone.task.md"), read([listed("waits-for", 2)], [[3, "an indented line that is no list item"]])),
]


def task(*lines: str, title: str = "A task") -> str:
    return "\n".join([F, *lines, F, "", f"# {title}", "", "Text.", ""])


GOOD = task("state: todo")
EPIC = "# The epic\n\n- [One](tasks/one.task.md)\n- [Two](tasks/two.task.md)\n"

# name, the epic and task files of the repo by path, the file read, its problems
PROBLEMS = [
    ("a task with a state", {"t/one.task.md": GOOD}, "t/one.task.md", []),
    ("every state is a state", {f"t/{n}.task.md": task(f"state: {state}") for n, state in enumerate(STATES.split(", "))}, "t/3.task.md", []),
    ("a task without a header", {"t/one.task.md": "# One\n\nText.\n"}, "t/one.task.md", [[1, "a task file opens with a header: its fields between two lines of three hyphens"]]),
    ("a task whose header never closes", {"t/one.task.md": F + "\nstate: todo\n\n# One\n"}, "t/one.task.md", [[1, "the header that opens here is never closed by a second line of three hyphens"]]),
    ("a task whose header is unreadable", {"t/one.task.md": task("state: todo", "review:", "  number: 3")}, "t/one.task.md", [[4, "an indented line that is no list item"]]),
    ("a task without a state", {"t/one.task.md": task("waits-for: []")}, "t/one.task.md", [[1, "the header has no state"]]),
    ("a task with an empty state", {"t/one.task.md": task("state:")}, "t/one.task.md", [[1, "the header has no state"]]),
    ("a state that is none of the five", {"t/one.task.md": task("pull-requests: []", "state: on hold")}, "t/one.task.md", [[3, f'"on hold" is no state; a state is one of {STATES}']]),
    ("a state given as a list", {"t/one.task.md": task("state: [todo]")}, "t/one.task.md", [[2, "state takes one value"]]),
    (
        "what a task waits for is found from its own folder",
        {"t/one.task.md": task("state: todo", "waits-for:", "  - two.task.md", "  - ../u/three.task.md", "  - /t/two.task.md"), "t/two.task.md": GOOD, "u/three.task.md": GOOD},
        "t/one.task.md",
        [],
    ),
    (
        "waiting for a file that is missing, is no task, or is outside the repo",
        {"t/one.task.md": task("state: todo", "waits-for:", "  - missing.task.md", "  - notes.md", "  - ../../far.task.md"), "t/notes.md": "x"},
        "t/one.task.md",
        [[4, "it waits for missing.task.md, which is no task file"], [5, "it waits for notes.md, which is no task file"], [6, "it waits for ../../far.task.md, which is no task file"]],
    ),
    ("one value where a list goes", {"t/one.task.md": task("state: todo", "waits-for: two.task.md", "pull-requests: a/b#1"), "t/two.task.md": GOOD}, "t/one.task.md", []),
    (
        "tasks that wait for each other",
        {"t/one.task.md": task("state: todo", "waits-for: [two.task.md]"), "t/two.task.md": task("state: todo", "waits-for: [three.task.md]"), "t/three.task.md": task("state: todo", "pull-requests: []", "waits-for: [one.task.md]")},
        "t/three.task.md",
        [[4, "it waits for itself through the tasks it waits for"]],
    ),
    ("a task that waits for itself", {"t/one.task.md": task("state: todo", "waits-for: [one.task.md]")}, "t/one.task.md", [[3, "it waits for itself through the tasks it waits for"]]),
    (
        "pull requests in another form",
        {"t/one.task.md": task("state: todo", "pull-requests:", "  - duckdb/duckdb#25257", "  - #136", "  - https://github.com/duckdb/duckdb/pull/1")},
        "t/one.task.md",
        [[5, '"#136" is no pull request in the form owner/repo#N'], [6, '"https://github.com/duckdb/duckdb/pull/1" is no pull request in the form owner/repo#N']],
    ),
    ("a field CoDuck does not know", {"t/one.task.md": task("state: paused", "paused-since: 2026-11-11")}, "t/one.task.md", []),
    ("an epic without a header", {"e.epic.md": EPIC, "tasks/one.task.md": GOOD, "tasks/two.task.md": GOOD}, "e.epic.md", []),
    ("an epic with a project", {"p/e.epic.md": header("project: async-results")}, "p/e.epic.md", []),
    (
        "an epic whose project is no project name",
        {"p/e.epic.md": header("project: Async Results")},
        "p/e.epic.md",
        [[2, '"Async Results" is no project name: lowercase letters and digits in words joined by single hyphens']],
    ),
    ("an epic whose header is unreadable", {"e.epic.md": header("project: x", "", "owner: y")}, "e.epic.md", [[3, "an empty line inside the header"]]),
    ("an epic whose header never closes", {"e.epic.md": F + "\nproject: x\n\n# Epic\n"}, "e.epic.md", [[1, "the header that opens here is never closed by a second line of three hyphens"]]),
    ("a task with Windows line endings", {"t/one.task.md": GOOD.replace("\n", "\r\n")}, "t/one.task.md", [[1, "the file has Windows line endings, and a header needs lines that end in a line feed alone"]]),
    ("an epic with Windows line endings", {"e.epic.md": header("project: x").replace("\n", "\r\n")}, "e.epic.md", [[1, "the file has Windows line endings, and a header needs lines that end in a line feed alone"]]),
    (
        "what a task waits for is a path as written, not a link",
        {"t/one.task.md": task("state: todo", "waits-for:", "  - b%2Etask.md", "  - two.task.md#goal", "  - two.task.md?x", "  - ./two.task.md"), "t/b.task.md": GOOD, "t/two.task.md": GOOD},
        "t/one.task.md",
        [[4, "it waits for b%2Etask.md, which is no task file"], [5, "it waits for two.task.md#goal, which is no task file"], [6, "it waits for two.task.md?x, which is no task file"]],
    ),
    ("a state with a space that is no space", {"t/one.task.md": task("state: todo\u0085")}, "t/one.task.md", [[2, f'"todo\u0085" is no state; a state is one of {STATES}']]),
    ("an epic that links to tasks on other sites", {"e.epic.md": "- [A](https://example.test/a.task.md)\n- [B](//example.test/b.task.md)\n- [C](mailto:c.task.md)\n"}, "e.epic.md", []),
]

# The same, for what only the page reports: a task item whose file does not exist.
PAGE_PROBLEMS = [
    ("an epic whose task file is missing", {"e.epic.md": EPIC, "tasks/one.task.md": GOOD}, "e.epic.md", [[4, "the task file tasks/two.task.md does not exist"]]),
    ("an epic whose task file is missing and whose header is unreadable", {"e.epic.md": header("project: x", "", "owner: y") + "\n- [One](one.task.md)\n"}, "e.epic.md", [[3, "an empty line inside the header"], [9, "the task file one.task.md does not exist"]]),
]

SUMMARY_LINES = [
    F,
    "project: demo",
    F,
    "",
    "# Demo",
    "",
    "See [One](tasks/one.task.md) first, a mention.",
    "",
    "- Plain text, no task.",
    "- [One](tasks/one.task.md), a note",
    "",
    "  A summary of one, with a mention of [Two](tasks/two.task.md).",
    "",
    "  - a point",
    "  - [Three](tasks/three.task.md) nested, a task of its own",
    "",
    "- [Two](tasks/two.task.md)",
    "- Words before the link: [Four](tasks/four.task.md)",
    "- [One](tasks/one.task.md) again, counted once",
    "1. [Five](./tasks/five.task.md#goal)",
    "* [A file that is no task](notes.md)",
    "- [Outside](../../far.task.md)",
    "",
    "```",
    "- [Six](tasks/six.task.md)",
    "```",
    "",
    "+ [Seven `code`](<tasks/seven.task.md> \"a title\")",
    "",
]
SUMMARY_EPIC = "\n".join(SUMMARY_LINES)

# name, the epic's path, its text, its task items as [line, path]: rule 26, read by the page
ITEMS = [
    ("no list", "e.epic.md", "# Epic\n\nA [mention](one.task.md) only.\n", []),
    (
        "items, mentions, nesting, code and link forms",
        "p/demo.epic.md",
        SUMMARY_EPIC,
        [[10, "p/tasks/one.task.md"], [15, "p/tasks/three.task.md"], [17, "p/tasks/two.task.md"], [20, "p/tasks/five.task.md"], [28, "p/tasks/seven.task.md"]],
    ),
    ("a link from the repo's root", "p/e.epic.md", "- [One](/tasks/one.task.md)\n", [[1, "tasks/one.task.md"]]),
    ("a header before the items", "e.epic.md", header("project: x") + "\n- [One](one.task.md)\n", [[7, "one.task.md"]]),
    ("links to other sites", "e.epic.md", "- [A](https://example.test/a.task.md)\n- [B](//example.test/b.task.md)\n- [C](HTTP://x/c.task.md)\n- [D](d.task.md)\n", [[4, "d.task.md"]]),
    (
        "a first line in another form is no task item: a tab or five spaces after the marker, a marker alone on its line, a quote, a tab before the marker",
        "e.epic.md",
        "-\t[B](b.task.md)\n-     [C](c.task.md)\n-\n  [E](e.task.md)\n> - [F](f.task.md)\n- Parent\n\t- [H](h.task.md)\n- [G](g.task.md)\n",
        [[8, "g.task.md"]],
    ),
    (
        "any link that Markdown reads counts: by reference, with brackets in its text, with parentheses in its target",
        "e.epic.md",
        "- [A][a]\n- [One [draft]](b.task.md)\n- [D](d(1).task.md)\n- [not a link] (e.task.md)\n\n[a]: a.task.md\n",
        [[1, "a.task.md"], [2, "b.task.md"], [3, "d(1).task.md"]],
    ),
    (
        "the target as Markdown reads it: entities, escapes, percent escapes",
        "e.epic.md",
        "- [A](a&amp;b.task.md)\n- [B](c\\_d.task.md)\n- [C](e%20f.task.md)\n- [D](%FF.task.md)\n- [E](<g h.task.md>)\n- [F](i.task.md 'a title')\n- [G](j\\&amp;k.task.md)\n- [H](l&copym.task.md)\n",
        [[1, "a&b.task.md"], [2, "c_d.task.md"], [3, "e f.task.md"], [4, "%FF.task.md"], [5, "g h.task.md"], [6, "i.task.md"], [7, "j&amp;k.task.md"], [8, "l&copym.task.md"]],
    ),
    (
        "fenced code inside a list",
        "e.epic.md",
        "- Parent\n  - Example\n    ```\n    - [Ghost](ghost.task.md)\n    ```\n- [Real](real.task.md)\n\n~~~\n- [Ghost](ghost2.task.md)\n~~~\n- ```\n  - [Ghost](ghost3.task.md)\n  ```\n- [Also real](also.task.md)\n",
        [[6, "real.task.md"], [14, "also.task.md"]],
    ),
]
