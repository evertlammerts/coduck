"""What a first user meets before the first review: a server that cannot start says what to do next, whether for a
port another program holds or a machine whose path has no git, and a command without git says the same."""

import os
import socket
import sys
from pathlib import Path

import pytest

import gitfixtures as g
from coduck import git


def without_git(tmp_path: Path) -> dict[str, str | None]:
    empty = tmp_path / "no-git-here"
    empty.mkdir()
    return {"PATH": str(empty)}


def no_git_message(env: dict[str, str | None]) -> str:
    return f"coduck: git is not on the path, which is {env['PATH']}; install git or put its folder on PATH"


def test_serve_on_a_port_another_program_holds_says_how_to_start_it_on_another(coduck, tmp_path):
    with socket.socket() as held:
        held.bind(("127.0.0.1", 0))
        held.listen()
        port = held.getsockname()[1]

        ran = coduck(tmp_path, "server", "run", "-p", port)

    assert (ran.status, ran.out) == (1, "")
    assert ran.err == f"coduck: port {port} is in use; start the server on another with coduck server run -p PORT\n"


def test_a_server_started_on_a_held_port_ends_with_that_message(start_server, tmp_path):
    with socket.socket() as held:
        held.bind(("127.0.0.1", 0))
        held.listen()
        port = held.getsockname()[1]

        with pytest.raises(RuntimeError) as unstarted:
            start_server(argv=[sys.executable, "-m", "coduck", "server", "run", "-p", str(port)])

    assert str(unstarted.value) == f"coduck server run exited with 1: coduck: port {port} is in use; start the server on another with coduck server run -p PORT"


def test_a_command_that_cannot_start_git_says_git_is_not_on_its_path_and_prints_the_path(repo, coduck, note, tmp_path):
    env = without_git(tmp_path)

    opened = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION), env=env)

    assert (opened.status, opened.out) == (1, "")
    assert opened.err == no_git_message(env) + "\n"


def test_a_server_that_cannot_start_git_says_git_is_not_on_its_path_and_prints_the_path(start_server, tmp_path):
    env = without_git(tmp_path)

    with pytest.raises(RuntimeError) as unstarted:
        start_server(env)

    assert str(unstarted.value) == f"coduck server run exited with 1: {no_git_message(env)}"


@pytest.mark.parametrize("limit", [{}, {"timeout": 5}], ids=["plain", "bounded"])
def test_git_that_cannot_start_says_the_same_in_the_plain_and_the_bounded_run(limit, tmp_path, monkeypatch):
    # The variables git hides are asked of git once; asking them with no git on the path would fail before the run.
    git.ignored_variables()
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(git.GitError) as refused:
        git.run(["status"], cwd=tmp_path, **limit)

    assert str(refused.value) == f"git is not on the path, which is {tmp_path}; install git or put its folder on PATH"


def test_the_refusal_without_a_path_set_names_the_path_that_the_search_falls_back_to():
    refused = git.not_found(FileNotFoundError(2, "No such file or directory", "git"), {})

    assert str(refused) == f"git is not on the path, which is {os.pathsep.join(os.get_exec_path({}))}; install git or put its folder on PATH"
    assert os.get_exec_path({}) != [] and "which is ;" not in str(refused)


def test_a_missing_working_folder_is_not_reported_as_a_missing_git(tmp_path):
    with pytest.raises(FileNotFoundError):
        git.run(["status"], cwd=tmp_path / "gone")
