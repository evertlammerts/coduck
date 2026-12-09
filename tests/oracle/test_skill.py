"""Rule 21: the command prints the skill for agents that ships with it; rule 110: the skill names no epic or task
file, no Tasks tab and no `coduck check`; and the skill leaves an issue's `complete` and `cancelled`, and the state of
a new issue, to the user's word."""

import re
from pathlib import Path

from conftest import CLIUSER, WEBUSER, git_config

SKILL = Path(__file__).resolve().parents[2] / "src" / "coduck" / "SKILL.md"
NAMED_NOWHERE = [r"\.epic\.md", r"\.task\.md", r"(?i)\bepics?\b", r"(?i)\btask files?\b", r"(?i)\btasks tab\b", r"\bcoduck check\b", r"`check`"]
USERS_STATES = ("`complete`", "`cancelled`")
GIVING = re.compile(r"\b(?:set|sets|give|gives|leave|leaves|mark|marks|make|makes)\b")
USERS_WORD = re.compile(
    r"\b(?:unless|only when|only if|until|when|if|once|after) the user\b|\bthe user (?:tells|told|asks|asked|decides|decided|says|said)\b|\bthe user's (?:word|decision)\b"
)


def sentences(text: str) -> list[str]:
    """The sentences of the text, white space made single spaces; a paragraph and a list item end one at the latest."""
    blocks = re.split(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.) )", text)
    return [said for block in blocks for said in re.split(r"(?<=[.!?])\s+(?=[A-Z`*])", " ".join(block.split())) if said]


def test_skill_prints_the_skill_that_ships_with_the_command(coduck, tmp_path):
    printed = coduck(tmp_path, "skill")

    assert printed.status == 0, printed.err
    assert printed.out == SKILL.read_text()
    assert printed.err == ""
    assert printed.out.startswith("-" * 3 + "\nname: coduck\n")


def test_skill_reads_no_repo_and_no_names(coduck, tmp_path):
    equal_names = git_config({CLIUSER: "Eva", WEBUSER: "eva"})

    refused = coduck(tmp_path, "product", "register", env=equal_names)
    printed = coduck(tmp_path, "skill", env=equal_names)

    assert (refused.status, CLIUSER in refused.err) == (1, True), "the names must stop a command that reads them, or the next line shows nothing"
    assert printed.status == 0, printed.err
    assert printed.out == SKILL.read_text()


def test_the_skill_names_no_epic_or_task_file():
    words = " ".join(SKILL.read_text().split())

    found = {pattern: re.findall(pattern, words) for pattern in NAMED_NOWHERE}

    assert {pattern: hits for pattern, hits in found.items() if hits} == {}


def test_a_session_gives_an_issue_complete_cancelled_or_a_state_at_its_making_only_on_the_users_word():
    """Every sentence that has a session give an issue `complete` or `cancelled`, or a state with `-s`, makes the
    user's word its condition, so that the rule is said one way wherever it is said."""
    said = sentences(SKILL.read_text())
    closing = [s for s in said if any(state in s for state in USERS_STATES) and GIVING.search(s)]
    with_s = [s for s in said if "`-s`" in s and GIVING.search(s) and re.search(r"\bstate\b", s)]

    assert closing and with_s, "the skill says who gives an issue these states"
    assert [s for s in closing + with_s if not USERS_WORD.search(s)] == []


def test_skill_takes_no_arguments(coduck, tmp_path):
    refused = [coduck(tmp_path, "skill", *extra) for extra in (["more"], ["-r", "1"], ["-j"])]

    assert [r.status for r in refused] == [2, 2, 2]
    assert [r.out for r in refused] == ["", "", ""]
