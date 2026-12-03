"""The forms of an epic and of a task file, and what the migration of reviews into the state repository makes of
them and reads besides. CoDuck gives such files no meaning; the migration reads them once, at the head of the branch
of every open review, to make issues of them: the children an epic's issue gets, the links of their texts, the map of
project names to products, and the products a clone's remotes fit. A task file's
name ends in `.task.md`, an epic's in `.epic.md`. A task's header holds its `state`, one of the five, the task files
it `waits-for`, each a path as written from the task's own folder or, with a leading slash, from the repo's root, and
its `pull-requests`, each `owner/repo#N`; an epic's optional header holds a `project`. An epic's tasks are the items
of its lists that open with a link to a task file. Data alone. Lines count from 1."""

F = "-" * 3
STATES = "todo, in progress, paused, complete, cancelled"


def header(*lines: str) -> str:
    return "\n".join([F, *lines, F, "", "# Title", ""])


def task(*lines: str, title: str = "A task") -> str:
    return "\n".join([F, *lines, F, "", f"# {title}", "", "Text.", ""])


GOOD = task("state: todo")
EPIC = "# The epic\n\n- [One](tasks/one.task.md)\n- [Two](tasks/two.task.md)\n"

# name, the epic and task files of a branch by path, the file read, what is wrong with its form by line: nothing for
# a file of the form.
TASKS = [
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
        {"t/one.task.md": task("state: todo", "pull-requests:", "  - example/coduck#25", "  - #136", "  - https://example.test/coduck/pull/1")},
        "t/one.task.md",
        [[5, '"#136" is no pull request in the form owner/repo#N'], [6, '"https://example.test/coduck/pull/1" is no pull request in the form owner/repo#N']],
    ),
    ("a field CoDuck does not know", {"t/one.task.md": task("state: paused", "paused-since: 2026-11-11")}, "t/one.task.md", []),
    ("an epic without a header", {"e.epic.md": EPIC, "tasks/one.task.md": GOOD, "tasks/two.task.md": GOOD}, "e.epic.md", []),
    ("an epic with a project", {"p/e.epic.md": header("project: review-page")}, "p/e.epic.md", []),
    (
        "an epic whose project is no project name",
        {"p/e.epic.md": header("project: Review Page")},
        "p/e.epic.md",
        [[2, '"Review Page" is no project name: lowercase letters and digits in words joined by single hyphens']],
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

# The same, for an item of an epic whose task file the branch does not hold.
MISSING = [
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

# name, the epic's path, its text, its task items as [line, path]. A task item is a list item that Markdown reads as
# beginning with a link to a task file, at any nesting, whose first line is spaces, a list marker, one to four spaces
# and that link; what the item holds after its first paragraph is the task's summary in the epic.
EPICS = [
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

# The children that the issue of each epic of EPICS gets when the migration makes issues of it, by the name of the
# case: each task item's path with the children of its own issue, in the order of the epic's list, an item once at its
# first place, and an item inside another item's summary a child of that item's issue.
CHILDREN = {
    "no list": [],
    "items, mentions, nesting, code and link forms": [("p/tasks/one.task.md", [("p/tasks/three.task.md", [])]), ("p/tasks/two.task.md", []), ("p/tasks/five.task.md", []), ("p/tasks/seven.task.md", [])],
    "a link from the repo's root": [("tasks/one.task.md", [])],
    "a header before the items": [("one.task.md", [])],
    "links to other sites": [("d.task.md", [])],
    "a first line in another form is no task item: a tab or five spaces after the marker, a marker alone on its line, a quote, a tab before the marker": [("g.task.md", [])],
    "any link that Markdown reads counts: by reference, with brackets in its text, with parentheses in its target": [("a.task.md", []), ("b.task.md", []), ("d(1).task.md", [])],
    "the target as Markdown reads it: entities, escapes, percent escapes": [(path, []) for path in ("a&b.task.md", "c_d.task.md", "e f.task.md", "%FF.task.md", "g h.task.md", "i.task.md", "j&amp;k.task.md", "l&copym.task.md")],
    "fenced code inside a list": [("real.task.md", []), ("also.task.md", [])],
}

# The epic and the task files that LINKS and the tests of the migration's issues share, on the branch of an open
# review: the epic's issue is the first made, then one issue per task in the order of the epic's list.
LINKED_EPIC = "p/e.epic.md"
LINKED = {
    LINKED_EPIC: "# The epic\n\nThe plan.\n\n- [One](tasks/one.task.md)\n- [Two](tasks/two.task.md)\n",
    "p/tasks/one.task.md": task("state: todo", title="One"),
    "p/tasks/two.task.md": task("state: todo", title="Two"),
}
LINKED_ISSUES = {LINKED_EPIC: "1-the-epic", "p/tasks/one.task.md": "2-one", "p/tasks/two.task.md": "3-two"}

# name, the text below the title of p/tasks/one.task.md, the text of its issue, the links listed in the output as
# not in the state repository. A link outside code whose target, read from the file's own folder and without its
# anchor, is the epic or one of its tasks becomes the issue's file name with the anchor kept; any other relative link
# stays as written and is listed; an address with a scheme stays and is not listed.
LINKS = [
    ("an inline link to a task", "See [two](two.task.md) first.\n", "See [two](3-two.md) first.\n", []),
    ("an inline link with an anchor", "See [the goal](two.task.md#goal).\n", "See [the goal](3-two.md#goal).\n", []),
    ("a link to the epic", "A part of [the epic](../e.epic.md).\n", "A part of [the epic](1-the-epic.md).\n", []),
    ("a link to the task itself, by another way", "Here: [one](./one.task.md).\n", "Here: [one](2-one.md).\n", []),
    ("a reference link", "See [two][t].\n\n[t]: two.task.md\n", "See [two][t].\n\n[t]: 3-two.md\n", []),
    ("a link inside a fence stays as it is", "```\n[two](two.task.md)\n```\n", "```\n[two](two.task.md)\n```\n", []),
    ("a link inside a code span stays as it is", "Write `[two](two.task.md)` for a link.\n", "Write `[two](two.task.md)` for a link.\n", []),
    ("a link to another file of the branch stays and is listed", "See [the notes](../notes.md).\n", "See [the notes](../notes.md).\n", ["../notes.md"]),
    ("an address with a scheme stays and is not listed", "See [the site](https://example.test/tool).\n", "See [the site](https://example.test/tool).\n", []),
]

# The products of the state repository that MAPS name, and the name of the map file as the command line gives it.
MAP_PRODUCTS = ["1-the-tool", "2-pages", "3-pages", "4-docs"]
MAP_FILE = "products.map"


def map_line(line: int, words: str) -> str:
    """How the migration refuses a line of the map, before it writes anything, rule 123."""
    return f"{MAP_FILE}:{line}: {words}"


NO_MAP_LINE = "a line of the map is a project name or *, a space, and a product"

# name, the map file's text, what it gives, map key to product name, or the refusal of its first line that is wrong
MAPS = [
    ("projects and the star, each product in full", "split-view 1-the-tool\npages-move 4-docs\n* 4-docs\n", {"split-view": "1-the-tool", "pages-move": "4-docs", "*": "4-docs"}),
    ("a product by its id or by its words", "split-view 1\npages-move docs\n", {"split-view": "1-the-tool", "pages-move": "4-docs"}),
    ("an empty map gives nothing", "", {}),
    ("a project name in capitals", "Split-View 1\n", map_line(1, f"{NO_MAP_LINE}: Split-View 1")),
    ("a line of three words", "split-view 1 2\n", map_line(1, f"{NO_MAP_LINE}: split-view 1 2")),
    ("a line without a product", "split-view 1\npages-move\n", map_line(2, f"{NO_MAP_LINE}: pages-move")),
    ("an empty line", "split-view 1\n\n* 4\n", map_line(2, "an empty line is no line of the map")),
    ("a product that is not there", "split-view 9\n", map_line(1, "there is no product 9")),
    ("words that two products have", "* pages\n", map_line(1, "pages is the words of 2-pages and 3-pages; name the product in full")),
    ("a key given twice", "split-view 1\nsplit-view 4\n", map_line(2, "split-view has a line of the map already, line 1")),
]

# name, the remotes of a clone as (name, URL), the products of the state repository with their origins, None for a
# product without one, and the products that fit, each as (product, remote, URL as recorded in found). format.md
# section 9, as the remote's guard compares too: the host and the path whatever their case, without the scheme, a user
# name, a port, the slashes at either end and a closing .git, and a local path or file address as the folder it
# resolves to; a host that is a name of the ssh configuration is not recognised, and nothing reads that configuration. A URL
# is recorded as the record's origin is, without its user and password, but for the short form user@host:path.
PRODUCTS = [
    ("an https origin and an ssh remote of one repository fit", [("origin", "git@example.test:tool.git")], {"1-the-tool": "https://example.test/tool"}, [("1-the-tool", "origin", "git@example.test:tool.git")]),
    ("the host in another case, a user, a leading slash and .git", [("upstream", "ssh://git@Example.TEST/tool.git")], {"1-the-tool": "https://example.test/tool"}, [("1-the-tool", "upstream", "ssh://Example.TEST/tool.git")]),
    ("a remote that is not the origin fits", [("origin", "https://example.test/fork-of-tool"), ("upstream", "https://example.test/tool")], {"1-the-tool": "https://example.test/tool"}, [("1-the-tool", "upstream", "https://example.test/tool")]),
    ("a password is no part of the URL recorded", [("origin", "https://ada:not-a-real-token@example.test/tool.git")], {"1-the-tool": "https://example.test/tool"}, [("1-the-tool", "origin", "https://example.test/tool.git")]),
    ("a remote through a name of the ssh configuration does not fit", [("origin", "git@example-test-bot:tool.git")], {"1-the-tool": "https://example.test/tool"}, []),
    ("the path in another case fits", [("origin", "https://example.test/Tool")], {"1-the-tool": "https://example.test/tool"}, [("1-the-tool", "origin", "https://example.test/Tool")]),
    ("a port is no part of the comparison", [("origin", "ssh://git@example.test:2222/tool.git")], {"1-the-tool": "https://example.test/tool"}, [("1-the-tool", "origin", "ssh://example.test:2222/tool.git")]),
    ("a remote that is a product's local origin fits, both read as the folder they name", [("origin", "file:///srv/git/tool")], {"1-the-tool": "/srv/git/../git/tool/"}, [("1-the-tool", "origin", "file:///srv/git/tool")]),
    ("no product fits", [("origin", "https://example.test/other")], {"1-the-tool": "https://example.test/tool", "2-docs": None}, []),
    ("a clone without remotes fits nothing", [], {"1-the-tool": "https://example.test/tool"}, []),
    (
        "two products fit",
        [("origin", "https://example.test/tool.git")],
        {"1-the-tool": "https://example.test/tool", "2-tool-again": "git@example.test:tool"},
        [("1-the-tool", "origin", "https://example.test/tool.git"), ("2-tool-again", "origin", "https://example.test/tool.git")],
    ),
]
