"""Rule 331: each file a review changes names its two sides, the object git holds at its path in the merge base and
in the head of the span read, null where that commit holds nothing there and, for a submodule, the commit it names; in
the view of the review and in the answer of its file at the span it is asked at."""

import gitfixtures as g

LOGO = b"\x00\x01\x02 the old logo\n"
LOGO_AGAIN = b"\x00\x01\x02 the new logo\n"
# A commit the submodule names, which the clone does not hold, as a submodule's commit lives in its own repository.
DUCK = "0123456789abcdef0123456789abcdef01234567"


def object_at(clone, commit: str, path: str) -> str | None:
    """The id git gives the object at the path in the commit, as git rev-parse COMMIT:PATH says it; None for no object
    there."""
    found = g.git_run(clone, "rev-parse", f"{commit}:{path}")
    return found.stdout.strip() if found.returncode == 0 else None


def sides(clone, start: str, head: str, paths) -> dict[str, dict]:
    return {path: {"base": object_at(clone, start, path), "head": object_at(clone, head, path)} for path in paths}


def test_each_changed_file_names_the_objects_of_its_two_sides(repo, coduck, server, note):
    g.commit_on_main(repo, {"logo.bin": LOGO}, "Draw the logo")
    g.merge_into_branch(repo.worktree, "main")
    g.commit_files(repo.worktree, {"logo.bin": LOGO_AGAIN, "calc.py": None, "added.txt": "first\nsecond\n"}, "Draw the logo again, drop the calculator, add a text")
    g.commit_entries(repo.worktree, {"vendor/duck": g.Entry(g.SUBMODULE, DUCK)}, "Vendor the duck")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    view = server.review(name)

    files = {f["path"]: f for f in view["files"]}
    assert {path: (f["status"], f["binary"]) for path, f in files.items()} == {
        "added.txt": ("A", False),
        "calc.py": ("D", False),
        "doc.md": ("M", False),
        "logo.bin": ("M", True),
        "notes.txt": ("M", False),
        "vendor/duck": ("A", False),
    }
    expected = sides(repo.root, view["mergeBase"], view["head"], files)
    assert {path: f["blobs"] for path, f in files.items()} == expected
    assert {path: (blobs["base"] is None, blobs["head"] is None) for path, blobs in expected.items()} == {
        "added.txt": (True, False),
        "calc.py": (False, True),
        "doc.md": (False, False),
        "logo.bin": (False, False),
        "notes.txt": (False, False),
        "vendor/duck": (True, False),
    }
    assert files["vendor/duck"]["blobs"]["head"] == DUCK


def test_a_file_answer_names_the_sides_of_the_span_it_is_asked_at(repo, coduck, server, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    read = server.review(name)
    later = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n", "calc.py": None}, "Add a fifth note and drop the calculator")
    file = f"/api/reviews/{name}/file?path="
    at_read = f"&mergeBase={read['mergeBase']}&head={read['head']}"

    then = {path: server.get(f"{file}{path}{at_read}").expect_ok().json["blobs"] for path in ("notes.txt", "calc.py")}
    now = {path: server.get(f"{file}{path}").expect_ok().json["blobs"] for path in ("notes.txt", "calc.py")}

    assert then == sides(repo.root, read["mergeBase"], read["head"], ("notes.txt", "calc.py"))
    assert now == sides(repo.root, read["mergeBase"], later, ("notes.txt", "calc.py"))
    assert (now["calc.py"]["head"], then["calc.py"]["head"] is None) == (None, False)
    assert now["notes.txt"]["head"] != then["notes.txt"]["head"]
    assert {f["path"]: f["blobs"] for f in server.review(name)["files"] if f["path"] in now} == now
