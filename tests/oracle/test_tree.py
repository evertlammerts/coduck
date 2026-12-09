"""Rules 128 to 142, the route under them: GET /api/reviews/NAME/tree?path=FOLDER&head=SHA answers one level of the
tree of a commit of the review's clone, the head the page shows or else the review's head now, folders first and then
every other entry, each group by the code points of the names, with the kind each mode gives; it reads the clone
alone and writes nothing."""

import shutil

import pytest

import gitfixtures as g
import reviewcases as rc
import statefixtures as sf
from conftest import PRODUCT

# A branch whose head holds a folder of every kind of entry, the names chosen so that the order of code points differs
# from an order of letters: capitals before lowercase, an underscore between, a letter past z last.
TREE = {
    "Makefile": g.Entry(g.FILE, "all:\n"),
    "Docs/guide.md": g.Entry(g.FILE, "# Guide\n"),
    "assets/logo.bin": g.Entry(g.FILE, b"\x00\x01\x02 no text\n"),
    "src/coduck/cli.py": g.Entry(g.FILE, "print('cli')\n"),
    "src/coduck/run.sh": g.Entry(g.EXECUTABLE, "#!/bin/sh\nexit 0\n"),
    "src/coduck/latest.md": g.Entry(g.LINK, "cli.py"),
    "src/coduck/vendored": g.Entry(g.SUBMODULE, "1" * 40),
    "src/coduck/page/app.js": g.Entry(g.FILE, "export {};\n"),
    "src/coduck/Page2/old.js": g.Entry(g.FILE, "export {};\n"),
    "src/coduck/Zeta.md": g.Entry(g.FILE, "# Zeta\n"),
    "src/coduck/_init.py": g.Entry(g.FILE, ""),
    "src/coduck/über.md": g.Entry(g.FILE, "# Über\n"),
}
BIG = {f"big/f{n:04}.txt": g.Entry(g.FILE, "one of many\n") for n in range(4999)} | {"big/nested/inner.txt": g.Entry(g.FILE, "below the level\n")}


def entry(path: str, kind: str) -> dict:
    return {"name": path.rsplit("/", 1)[-1], "path": path, "kind": kind}


TOP = [entry("Docs", "folder"), entry("assets", "folder"), entry("src", "folder"), entry("Makefile", "file"), entry("calc.py", "file"), entry("doc.md", "file"), entry("notes.txt", "file")]
CODUCK = [
    entry("src/coduck/Page2", "folder"),
    entry("src/coduck/page", "folder"),
    entry("src/coduck/Zeta.md", "file"),
    entry("src/coduck/_init.py", "file"),
    entry("src/coduck/cli.py", "file"),
    entry("src/coduck/latest.md", "link"),
    entry("src/coduck/run.sh", "file"),
    entry("src/coduck/vendored", "submodule"),
    entry("src/coduck/über.md", "file"),
]
NO_FOLDER = "no such folder at the head: {path}"


def scene(repo, coduck, note, extra: dict | None = None) -> tuple[str, str]:
    """The review of a branch whose head holds TREE beside the files of the fixture repo; answers its name and head."""
    head = g.commit_entries(repo.worktree, TREE | (extra or {}), "Lay out the tree")
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))), head


def listing(server, name: str, query: str = "") -> dict:
    answer = server.tree(name, query)
    assert answer.status == 200, answer.body
    return answer.json


def test_the_top_lists_one_level_folders_first_by_code_point(repo, coduck, server, note):
    name, head = scene(repo, coduck, note)

    found = server.tree(name)

    assert (found.status, found.json) == (200, {"head": head, "path": "", "entries": TOP})


def test_a_folder_lists_files_links_and_submodules_with_their_paths(repo, coduck, server, note):
    name, head = scene(repo, coduck, note)

    coduck_folder = listing(server, name, "path=src/coduck")
    src = listing(server, name, "path=src")
    assets = listing(server, name, "path=assets")
    page = listing(server, name, "path=src/coduck/Page2")

    assert coduck_folder == {"head": head, "path": "src/coduck", "entries": CODUCK}
    assert src == {"head": head, "path": "src", "entries": [entry("src/coduck", "folder")]}
    # The route reads no blob, so a binary file is a file like any other.
    assert assets["entries"] == [entry("assets/logo.bin", "file")]
    assert page["entries"] == [entry("src/coduck/Page2/old.js", "file")]


def test_the_head_named_is_read_and_answered(repo, coduck, server, note):
    name, first = scene(repo, coduck, note)
    later = g.commit_files(repo.worktree, {"src/coduck/later.py": "print('later')\n"}, "Add a later file")
    main = g.commit_of(repo.root, "main")

    now = listing(server, name, "path=src/coduck")
    before = listing(server, name, f"path=src/coduck&head={first}")
    of_main = listing(server, name, f"head={main}")

    assert now == {"head": later, "path": "src/coduck", "entries": sorted([*CODUCK, entry("src/coduck/later.py", "file")], key=lambda e: (e["kind"] != "folder", e["name"]))}
    assert before == {"head": first, "path": "src/coduck", "entries": CODUCK}
    # The head named is read whether the review ever had it or not, as the file route reads the span it is given.
    assert of_main == {"head": main, "path": "", "entries": [entry("calc.py", "file"), entry("doc.md", "file"), entry("notes.txt", "file")]}


def test_a_done_review_lists_the_head_it_recorded(repo, coduck, server, note):
    name, recorded = scene(repo, coduck, note)
    server.done(name).expect_ok()
    later = g.commit_files(repo.worktree, {"later.txt": "after the review\n"}, "Go on after Done")

    done = listing(server, name)
    named = listing(server, name, f"head={later}")

    assert done == {"head": recorded, "path": "", "entries": TOP}
    assert (named["head"], entry("later.txt", "file") in named["entries"]) == (later, True)


def test_a_missing_clone_is_refused_in_the_words_of_register(repo, coduck, server, note, tmp_path):
    name, head = scene(repo, coduck, note)
    moved = tmp_path / "moved" / repo.name
    moved.parent.mkdir()
    shutil.move(repo.root, moved)
    refused = f"no clone of product {PRODUCT} on this machine has branch {g.BRANCH} of review {name}; run the command in a clone that has it, or put such a clone in the registry with coduck product register"

    answers = [server.tree(name), server.tree(name, f"path=src&head={head}")]

    assert [(a.status, a.json) for a in answers] == [(409, {"error": refused})] * 2


def test_a_review_whose_branch_is_gone_lists_the_head_it_recorded(repo, coduck, server, note):
    name, head = scene(repo, coduck, note)
    lone_tree = g.branch_worktree(repo, "lone-start", {"own.txt": "own\n"}, "Start a branch")
    lone = g.orphan_branch(lone_tree, "lone", {"own.txt": "own\n"}, "Start apart")
    apart = coduck.opened(coduck(lone_tree, "review", "new", note("# A branch of its own\n")))
    g.detach(repo.worktree)
    g.delete_branch(repo.root, g.BRANCH)

    gone = server.tree(name)
    named = server.tree(name, f"head={head}")
    without_a_merge_base = server.tree(apart)

    # The branch gone, the clone still holds the recorded head, whose tree the review shows, rule 355.
    assert (gone.status, gone.json) == (200, {"head": head, "path": "", "entries": TOP})
    assert (named.status, named.json) == (200, {"head": head, "path": "", "entries": TOP})
    # The route needs the head alone; a card needs both ends of the span, and the page offers no tree without them.
    assert (without_a_merge_base.status, without_a_merge_base.json) == (200, {"head": lone, "path": "", "entries": [entry("own.txt", "file")]})


def test_a_review_with_no_recorded_head_whose_branch_is_gone_has_no_clone_to_read(repo, coduck, server, isolated, note):
    name, head = scene(repo, coduck, note)
    store = sf.state_path(isolated)
    g.rewrite_review(store, name, g.read_review(store, name).review | {"head": None, "mergeBase": None})
    g.detach(repo.worktree)
    g.delete_branch(repo.root, g.BRANCH)

    refused = f"no clone of product {PRODUCT} on this machine has branch {g.BRANCH} of review {name}; run the command in a clone that has it, or put such a clone in the registry with coduck product register"

    answers = [server.tree(name), server.tree(name, f"head={head}")]

    assert [(a.status, a.json) for a in answers] == [(409, {"error": refused})] * 2


def test_a_review_that_is_not_there_or_not_read_is_refused(repo, coduck, server, isolated, note):
    name, _ = scene(repo, coduck, note)
    store = sf.state_path(isolated)
    record = g.read_review(store, name).review
    older = "2-an-older-review"
    g.git(store, "update-ref", g.review_ref(older), g.commit_of(store, g.review_ref(name)), "")
    g.rewrite_review(store, older, {k: v for k, v in record.items() if k not in g.OF_THE_STORE + g.OF_FORMAT_9} | {"format": 7, "repo": repo.name, "base": g.full_ref(record["base"])})

    nothing = server.tree("99-nothing")
    not_read = server.tree(older)

    assert (nothing.status, nothing.json) == (404, {"error": "there is no review 99-nothing"})
    assert (not_read.status, not_read.json) == (409, {"error": rc.stored_older(older, 7)})


def test_a_folder_the_head_lacks_or_a_file_is_refused(repo, coduck, server, note):
    name, _ = scene(repo, coduck, note)
    asked = {
        "a folder that is not there": ("path=src/gone", "src/gone"),
        "a file": ("path=doc.md", "doc.md"),
        "a link": ("path=src/coduck/latest.md", "src/coduck/latest.md"),
        "a submodule": ("path=src/coduck/vendored", "src/coduck/vendored"),
        "a head the clone lacks": (f"path=src&head={'0' * 40}", "src"),
    }

    answers = {what: server.tree(name, query) for what, (query, _) in asked.items()}

    assert {what: (a.status, a.json) for what, a in answers.items()} == {what: (404, {"error": NO_FOLDER.format(path=path)}) for what, (_, path) in asked.items()}


MALFORMED = [
    ("an empty path", "path=", "a query value is empty or holds a NUL"),
    ("an empty head", "head=", "a query value is empty or holds a NUL"),
    ("a NUL", "path=src%00", "a query value is empty or holds a NUL"),
    ("a path given twice", "path=src&path=assets", "the tree takes path and head, each at most once"),
    ("a head given twice", "head={head}&head={head}", "the tree takes path and head, each at most once"),
    ("another key", "path=src&depth=2", "the tree takes path and head, each at most once"),
    ("a short head", "head={short}", "head names a commit by its full id"),
    ("a head that is no id", "head=main", "head names a commit by its full id"),
    ("a dotted path", "path=src/../assets", "not a path of a file in the repo: 'src/../assets'"),
    ("an empty part", "path=src//coduck", "not a path of a file in the repo: 'src//coduck'"),
    ("a closing slash", "path=src/", "not a path of a file in the repo: 'src/'"),
    ("an opening slash", "path=/src", "not a path of a file in the repo: '/src'"),
]


@pytest.mark.parametrize(("query", "words"), [pytest.param(query, words, id=what) for what, query, words in MALFORMED])
def test_a_malformed_query_is_refused(repo, coduck, server, note, query, words):
    name, head = scene(repo, coduck, note)

    answer = server.tree(name, query.format(head=head, short=head[:12]))

    assert (answer.status, answer.json) == (400, {"error": words})


def test_a_folder_of_five_thousand_entries_answers_one_level(repo, coduck, server, note):
    name, head = scene(repo, coduck, note, BIG)

    big = listing(server, name, "path=big")

    assert (big["head"], big["path"], len(big["entries"])) == (head, "big", 5000)
    assert big["entries"][0] == entry("big/nested", "folder")
    assert big["entries"][1:] == [entry(f"big/f{n:04}.txt", "file") for n in range(4999)]
    assert entry("big", "folder") in listing(server, name)["entries"]


def snapshot(isolated, repo) -> dict:
    """What a read must leave as it was: the refs, objects and configuration of the state repository and of the
    clone, the status of the clone's worktree, and every file of the state folder outside the state repository."""
    store = sf.state_path(isolated)
    outside = {path.relative_to(isolated.state).as_posix(): path.read_bytes() for path in isolated.state.rglob("*") if path.is_file() and store not in path.parents}
    return {
        "store": (g.refs(store), g.objects(store), (store / "config").read_bytes()),
        "clone": (g.refs(repo.root), g.objects(repo.root), (repo.git_dir / "config").read_bytes(), g.status(repo.worktree)),
        "state folder": outside,
    }


def test_the_tree_writes_nothing(repo, coduck, start_server, isolated, note):
    name, head = scene(repo, coduck, note)
    server = start_server()
    server.tree(name).expect_ok()
    server.settled()
    before = snapshot(isolated, repo)

    answers = [
        server.tree(name),
        server.tree(name, "path=src/coduck"),
        server.tree(name, f"path=src&head={head}"),
        server.tree(name, "path=src/gone"),
        server.tree(name, "path=src//coduck"),
        server.tree(name, f"head={'0' * 40}"),
    ]

    assert [a.status for a in answers] == [200, 200, 200, 404, 400, 404]
    assert snapshot(isolated, repo) == before
