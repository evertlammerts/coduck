"""Rule 21: the command prints the skill for agents that ships with it."""

from pathlib import Path

from conftest import CLIUSER, WEBUSER, git_config

SKILL = Path(__file__).resolve().parents[2] / "src" / "redline" / "SKILL.md"


def test_skill_prints_the_skill_that_ships_with_the_command(redline, tmp_path):
    printed = redline(tmp_path, "skill")

    assert printed.status == 0, printed.err
    assert printed.out == SKILL.read_text()
    assert printed.err == ""
    assert printed.out.startswith("-" * 3 + "\nname: redline\n")


def test_skill_reads_no_repo_and_no_names(redline, tmp_path):
    equal_names = git_config({CLIUSER: "Evert", WEBUSER: "evert"})

    refused = redline(tmp_path, "register", env=equal_names)
    printed = redline(tmp_path, "skill", env=equal_names)

    assert (refused.status, CLIUSER in refused.err) == (1, True), "the names must stop a command that reads them, or the next line shows nothing"
    assert printed.status == 0, printed.err
    assert printed.out == SKILL.read_text()


def test_skill_takes_no_arguments(redline, tmp_path):
    refused = [redline(tmp_path, "skill", *extra) for extra in (["more"], ["-r", "1"], ["-j"])]

    assert [r.status for r in refused] == [2, 2, 2]
    assert [r.out for r in refused] == ["", "", ""]
