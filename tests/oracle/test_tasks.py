"""Rules 24, 25 and 30: the header of a file, the fields of epic and task files, and `redline check`."""

import os

import pytest

import gitfixtures as g
import taskcases as cases
from redline import tasks

F = cases.F
EPIC = f"{F}\nproject: demo\n{F}\n\n# Demo\n\n- [One](tasks/one.task.md)\n- [Two](tasks/two.task.md)\n"
ONE = f"{F}\nstate: in progress\nwaits-for:\n  - two.task.md\n{F}\n\n# One\n"
TWO = f"{F}\nstate: todo\n{F}\n\n# Two\n"


def as_read(header: tasks.Header) -> dict:
    fields = [{"key": f.key, "line": f.line} | ({"value": f.value} if f.items is None else {"items": list(f.items)}) for f in header.fields]
    return {"present": header.present, "unclosed": header.unclosed, "crlf": header.crlf, "ok": header.ok, "fields": fields, "problems": [list(p) for p in header.problems]}


@pytest.mark.parametrize(("text", "expected"), [pytest.param(text, expected, id=name) for name, text, expected in cases.HEADERS])
def test_header_cases(text, expected):
    assert as_read(tasks.parse_header(text)) == expected


@pytest.mark.parametrize(("files", "path", "expected"), [pytest.param(files, path, expected, id=name) for name, files, path, expected in cases.PROBLEMS])
def test_task_and_epic_problems(files, path, expected):
    assert [list(p) for p in tasks.problems_of(files, path)] == expected


def test_check_reports_problems_with_path_and_line(repo, redline):
    g.write_files(repo.worktree, {"p/demo.epic.md": EPIC.replace("project: demo", "project: Demo Project"), "p/tasks/one.task.md": ONE.replace("in progress", "doing"), "p/notes.md": f"{F}\nstate: nonsense\n{F}\n"})
    status_before = g.status(repo.worktree)

    checked = redline(repo.worktree, "check", "p")
    from_inside = redline(repo.worktree / "p" / "tasks", "check", "one.task.md", "../demo.epic.md")

    assert checked.status == 1, checked.err
    assert checked.out.splitlines() == [
        'p/demo.epic.md:2: "Demo Project" is no project name: lowercase letters and digits in words joined by single hyphens',
        f'p/tasks/one.task.md:2: "doing" is no state; a state is one of {cases.STATES}',
        "p/tasks/one.task.md:4: it waits for two.task.md, which is no task file",
    ]
    assert from_inside.status == 1, from_inside.err
    assert [line.split(":")[0] for line in from_inside.out.splitlines()] == ["one.task.md", "one.task.md", "../demo.epic.md"]
    assert g.status(repo.worktree) == status_before


def test_check_passes_clean_files(repo, redline):
    g.write_files(repo.worktree, {"p/demo.epic.md": EPIC, "p/tasks/one.task.md": ONE, "p/tasks/two.task.md": TWO})

    checked = redline(repo.worktree, "check", "p/demo.epic.md", "p/tasks")
    no_file = redline(repo.worktree, "check", "p/missing.task.md")
    no_task = redline(repo.worktree, "check", "doc.md")
    long_option = redline(repo.worktree, "check", "-x")

    assert (checked.status, checked.out) == (0, "3 epic and task files, no problems\n")
    assert (no_file.status, no_file.out) == (2, "") and "p/missing.task.md" in no_file.err
    assert (no_task.status, no_task.out) == (2, "") and "doc.md" in no_task.err
    assert long_option.status == 2


def test_check_reads_the_files_as_they_are_and_follows_no_link(repo, redline, tmp_path):
    outside = tmp_path / "outside.task.md"
    outside.write_text(f"{F}\nstate: from outside\n{F}\n")
    g.write_files(repo.worktree, {"p/tasks/two.task.md": TWO})
    (repo.worktree / "p" / "windows.task.md").write_bytes(TWO.replace("\n", "\r\n").encode())
    (repo.worktree / "p" / "out.task.md").symlink_to(outside)
    (repo.worktree / "p" / "alias.task.md").symlink_to("tasks/two.task.md")
    (repo.worktree / "linked").symlink_to(tmp_path, target_is_directory=True)
    (repo.worktree / "empty").mkdir()

    walked = redline(repo.worktree, "check")
    named = redline(repo.worktree, "check", "p/out.task.md")
    alias = redline(repo.worktree, "check", "p/alias.task.md")
    through_a_folder = redline(repo.worktree, "check", "linked/outside.task.md")
    a_linked_folder = redline(repo.worktree, "check", "linked")
    above = redline(repo.worktree / "p", "check", "../..")
    no_worktree = redline(tmp_path, "check")
    nothing_there = redline(repo.worktree, "check", "empty")
    twice = redline(repo.worktree, "check", "p", "p/windows.task.md", "p/tasks")

    assert walked.status == 1
    assert walked.out.splitlines() == ["p/windows.task.md:1: the file has Windows line endings, and a header needs lines that end in a line feed alone"]
    assert "from outside" not in walked.out + named.out + alias.out + through_a_folder.out + a_linked_folder.out
    assert (named.status, alias.status, through_a_folder.status, a_linked_folder.status, above.status, no_worktree.status) == (2, 2, 2, 2, 2, 2)
    assert (nothing_there.status, nothing_there.out) == (0, "no epic or task files here\n")
    assert twice.out == walked.out


def test_check_without_paths_reads_the_worktree(repo, redline):
    nothing = redline(repo.worktree, "check")
    g.write_files(repo.worktree, {"p/demo.epic.md": EPIC, "p/tasks/one.task.md": ONE, "q/other.task.md": "# No header\n", ".gitignore": "ignored/\n", "ignored/bad.task.md": "# No header\n"})

    everything = redline(repo.worktree, "check")
    below = redline(repo.worktree / "p", "check")

    assert (nothing.status, nothing.out) == (0, "no epic or task files here\n")
    assert everything.status == 1
    assert [line.split(":")[0] for line in everything.out.splitlines()] == ["p/tasks/one.task.md", "q/other.task.md"]
    assert [line.split(":")[0] for line in below.out.splitlines()] == ["tasks/one.task.md"]


def test_check_looks_at_each_name_as_it_is_given(repo, redline, tmp_path):
    g.write_files(repo.worktree, {"p/tasks/two.task.md": TWO})
    (repo.worktree / "linked").symlink_to(tmp_path, target_is_directory=True)

    through_nothing = redline(repo.worktree, "check", "missing/../p")
    a_file_as_a_folder = redline(repo.worktree, "check", "p/tasks/two.task.md/")
    back_out_of_a_link = redline(repo.worktree, "check", "linked/..")
    (repo.worktree / "p" / "alias").symlink_to("tasks", target_is_directory=True)
    through_a_link_and_back = redline(repo.worktree, "check", "p/alias/../tasks")
    through_a_folder_and_back = redline(repo.worktree, "check", "p/tasks/../tasks")
    by_its_whole_path = redline(repo.worktree, "check", str(repo.worktree / "p"))
    a_folder_with_a_slash = redline(repo.worktree, "check", "p/")
    one_bad_name = redline(repo.worktree, "check", "p", "missing.task.md")
    a_file_as_a_folder_with_a_dot = redline(repo.worktree, "check", "p/tasks/two.task.md/.")
    a_folder_with_dots = redline(repo.worktree, "check", "./p/./tasks/.")
    no_name = redline(repo.worktree, "check", "")

    assert (through_nothing.status, through_nothing.out) == (2, "") and "missing/../p" in through_nothing.err
    assert (a_file_as_a_folder.status, a_file_as_a_folder.out) == (2, "")
    assert (back_out_of_a_link.status, back_out_of_a_link.out) == (2, "") and "link" in back_out_of_a_link.err
    assert (through_a_link_and_back.status, through_a_link_and_back.out) == (2, "") and "link" in through_a_link_and_back.err
    assert (through_a_folder_and_back.status, through_a_folder_and_back.out) == (0, "1 epic and task file, no problems\n")
    assert (by_its_whole_path.status, by_its_whole_path.out) == (0, "1 epic and task file, no problems\n")
    assert (a_folder_with_a_slash.status, a_folder_with_a_slash.out) == (0, "1 epic and task file, no problems\n")
    assert (one_bad_name.status, one_bad_name.out) == (2, "")
    assert (a_file_as_a_folder_with_a_dot.status, a_file_as_a_folder_with_a_dot.out) == (2, "")
    assert (a_folder_with_dots.status, a_folder_with_dots.out) == (0, "1 epic and task file, no problems\n")
    assert (no_name.status, no_name.out) == (2, "")


def test_check_reports_a_file_it_cannot_read_where_it_is_asked_for(repo, redline):
    waits = ONE.replace("in progress", "doing").replace("  - two.task.md\n", "  - missing.task.md\n  - locked.task.md\n  - closed/in.task.md\n")
    g.commit_files(repo.worktree, {"q/closed/in.task.md": TWO}, "Add a task in a folder of its own")
    g.write_files(repo.worktree, {"p/tasks/two.task.md": TWO, "q/locked.task.md": TWO, "q/waits.task.md": waits, "q/alone.task.md": ONE.replace("two.task.md", "alone.task.md")})
    (repo.worktree / "q" / "closed").chmod(0)
    (repo.worktree / "q" / "nul.task.md").write_bytes(TWO.encode() + b"\0")
    (repo.worktree / "q" / "latin.task.md").write_bytes(TWO.encode() + b"caf\xe9\n")
    (repo.worktree / "q" / "locked.task.md").chmod(0)

    elsewhere = redline(repo.worktree, "check", "p")
    there = redline(repo.worktree, "check", "q")
    (repo.worktree / "q" / "closed").chmod(0o755)

    assert (elsewhere.status, elsewhere.out) == (0, "1 epic and task file, no problems\n")
    assert there.status == 1, there.err
    assert there.out.splitlines() == [
        "q/alone.task.md:3: it waits for itself through the tasks it waits for",
        "q/closed/in.task.md:1: the file cannot be read: Permission denied",
        "q/latin.task.md:1: the file is no text: it is not UTF-8",
        "q/locked.task.md:1: the file cannot be read: Permission denied",
        "q/nul.task.md:1: the file is no text: it holds a NUL byte",
        'q/waits.task.md:2: "doing" is no state; a state is one of ' + cases.STATES,
        "q/waits.task.md:4: it waits for missing.task.md, which is no task file",
    ]


def test_check_finds_a_task_that_git_ignores_whether_or_not_it_is_named(repo, redline):
    g.write_files(repo.worktree, {".gitignore": "ignored/\n", "ignored/dep.task.md": "# No header\n", "p/one.task.md": ONE.replace("two.task.md", "../ignored/dep.task.md")})

    walked = redline(repo.worktree, "check")
    with_it_named = redline(repo.worktree, "check", "p", "ignored/dep.task.md")

    assert (walked.status, walked.out) == (0, "1 epic and task file, no problems\n")
    assert with_it_named.status == 1
    assert with_it_named.out.splitlines() == ["ignored/dep.task.md:1: a task file opens with a header: its fields between two lines of three hyphens"]


def test_check_calls_a_file_that_is_no_text_no_task_file(repo, redline):
    g.write_files(repo.worktree, {"p/one.task.md": ONE.replace("two.task.md", "raw.task.md"), "p/long.task.md": ONE.replace("two.task.md", "n" * 300 + ".task.md")})
    (repo.worktree / "p" / "raw.task.md").write_bytes(b"\xff\xfe no text")
    (repo.worktree / "p" / "pipe.task.md").unlink(missing_ok=True)
    os.mkfifo(repo.worktree / "p" / "pipe.task.md")

    long_name = redline(repo.worktree, "check", "p/long.task.md")
    a_pipe = redline(repo.worktree, "check", "p/pipe.task.md", timeout=20)
    (repo.worktree / "p" / "pipe.task.md").unlink()
    (repo.worktree / "p" / "long.task.md").unlink()
    assert (long_name.status, long_name.out) == (1, f"p/long.task.md:4: it waits for {'n' * 300}.task.md, which is no task file\n")
    assert (a_pipe.status, a_pipe.out) == (2, "")

    checked = redline(repo.worktree, "check", "p/one.task.md")
    both = redline(repo.worktree, "check", "p")

    assert checked.out.splitlines() == ["p/one.task.md:4: it waits for raw.task.md, which is no task file"]
    assert both.out.splitlines() == [*checked.out.splitlines(), "p/raw.task.md:1: the file is no text: it is not UTF-8"]
    assert (checked.status, both.status) == (1, 1)


def test_check_reads_a_named_file_in_a_folder_it_cannot_enter(repo, redline):
    g.commit_files(repo.worktree, {"q/closed/in.task.md": TWO, "q/closed/deep/er.task.md": TWO, "p/two.task.md": TWO}, "Add tasks")
    (repo.worktree / "q" / "closed").chmod(0)

    named = redline(repo.worktree, "check", "q/closed/in.task.md")
    deeper = redline(repo.worktree, "check", "q/closed/deep/er.task.md")
    its_folder = redline(repo.worktree, "check", "q/closed/deep")
    elsewhere = redline(repo.worktree, "check", "p")
    (repo.worktree / "q" / "closed").chmod(0o755)

    assert (named.status, named.out) == (1, "q/closed/in.task.md:1: the file cannot be read: Permission denied\n")
    assert (deeper.status, deeper.out) == (1, "q/closed/deep/er.task.md:1: the file cannot be read: Permission denied\n")
    assert (its_folder.status, its_folder.out) == (deeper.status, deeper.out)
    assert (elsewhere.status, elsewhere.out) == (0, "1 epic and task file, no problems\n")
