"""Rules 461 and 463: what show prints of the clone and the recorded head, and what base prints. show names the clone
the command reads the code in, the one it runs in where that has the branch, or says there is none on this machine;
its line of the head is the span it shows, and only where that head is not the one the review recorded does a line of
the recorded span follow, with how the head here stands to it, or that no head is recorded. base records the base by
its branch's name, read in the clone the command reads the code in, prints that name, and is refused on a finished
review."""

import json
import shutil

from test_registry import FIFTH, clone_of, git_dir_of, second_clone

import gitfixtures as g
import statefixtures as sf

AFTER = {"behind": "is behind it", "ahead": "is ahead of it", "diverged": "has diverged from it", "none": "cannot be compared with it here"}


def head_block(shown: str) -> list[str]:
    """The lines of show from the one of the head and merge base to the empty line before the description."""
    lines = shown.split("\n")
    start = next(n for n, line in enumerate(lines) if line.startswith("head "))
    return lines[start : lines.index("", start)]


def head_line(head: str | None, start: str | None) -> str:
    return f"head {head or 'gone'}, merge base {start or 'none'}"


def recorded_line(head: str, start: str, relation: str) -> str:
    return f"recorded head {head}, merge base {start}; the head here {AFTER[relation]}"


def test_show_says_how_the_head_here_stands_to_the_recorded_one(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)

    def shown(folder=repo.worktree) -> list[str]:
        return head_block(coduck.ok(folder, "review", "show").out)

    found = {"same": shown()}
    later = g.commit_files(repo.worktree, FIFTH, "Add a fifth note")
    found["ahead"] = shown()
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A fifth note is in."))
    g.drop_last_commit(repo.worktree)
    found["behind"] = shown()
    other = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "zeta\n"}, "Add another note")
    found["diverged"] = shown()
    as_json = json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)
    twin = second_clone(repo, tmp_path, "twin")
    elsewhere = g.commit_files(twin, {"twin.txt": "the twin's own\n"}, "Add the twin's own file")
    record = g.read_review(store, name).review
    # As another machine records a head that this clone never fetched.
    g.rewrite_review(store, name, record | {"head": elsewhere})
    found["none"] = shown()
    in_the_twin = coduck.ok(twin, "review", "show").out.split("\n")
    g.rewrite_review(store, name, record | {"head": None, "mergeBase": None})
    found["unrecorded"] = shown()

    assert found == {
        "same": [head_line(first, start)],
        "ahead": [head_line(later, start), recorded_line(first, start, "ahead")],
        "behind": [head_line(first, start), recorded_line(later, start, "behind")],
        "diverged": [head_line(other, start), recorded_line(later, start, "diverged")],
        "none": [head_line(other, start), recorded_line(elsewhere, start, "none")],
        "unrecorded": [head_line(other, start), "no head recorded"],
    }
    assert (as_json["recorded"], as_json["relation"]) == ({"head": later, "mergeBase": start}, "diverged")
    # Each clone with the branch shows its own code, and the twin's head is the one recorded.
    assert f"clone {git_dir_of(twin)}" in in_the_twin
    assert head_block("\n".join(in_the_twin)) == [head_line(elsewhere, start)]
    assert f"clone {clone_of(repo)}" in coduck.ok(repo.worktree, "review", "show").out.split("\n")


def test_show_says_no_clone_on_this_machine(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first, start = g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)
    shutil.move(repo.root, tmp_path / "moved")

    shown = coduck.ok(tmp_path, "review", "show", "-r", name).out
    as_json = json.loads(coduck.ok(tmp_path, "review", "show", "-r", name, "-j").out)

    assert shown.split("\n")[3] == "no clone on this machine"
    assert head_block(shown) == [head_line(None, None), recorded_line(first, start, "none")]
    assert (as_json["clone"], as_json["head"], as_json["recorded"], as_json["relation"]) == (None, None, {"head": first, "mergeBase": start}, "none")


def test_base_prints_the_name_it_records(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    main = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", main)
    g.create_branch(repo.root, "partial", main)
    twin = second_clone(repo, tmp_path, "twin")
    g.fetched(twin, "origin/stable", main)

    printed = {base: coduck(repo.worktree, "review", "set", "base", base) for base in ("origin/main", "partial", "refs/heads/main")}
    of_the_repo = coduck(repo.worktree, "review", "set", "base", "origin/stable")
    of_the_twin = coduck(twin, "review", "set", "base", "origin/stable")
    record = g.read_review(store, name).review
    server.done(name).expect_ok()
    finished = coduck(twin, "review", "set", "-r", name, "base", "main")

    assert {base: sf.outcome(r) for base, r in printed.items()} == {
        "origin/main": (0, f"review {name} is against main\n", ""),
        "partial": (0, f"review {name} is against partial\n", ""),
        "refs/heads/main": (0, f"review {name} is against main\n", ""),
    }
    assert sf.outcome(of_the_repo) == (1, "", "coduck: there is no local or remote tracking branch origin/stable\n")
    assert sf.outcome(of_the_twin) == (0, f"review {name} is against stable\n", "")
    assert (record["base"], record["baseRemote"]) == ("stable", g.ORIGIN)
    assert sf.outcome(finished) == (1, "", f"coduck: review {name} is done, and a done review keeps its base\n")
