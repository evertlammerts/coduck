"""The pages of docs/ stay true to the command and to each other: a command line they show is spelled as the tree
spells it, with options its usage has; no page names a command that is gone; a link between pages leads to a page,
and to a heading of it where it names one; and the pages keep to the repository's rule on hyphens and dashes."""

import re
from pathlib import Path

import pytest

import commandcases as cc

DOCS = Path(__file__).resolve().parents[1] / "docs"
PAGES = sorted(DOCS.rglob("*.md"))
FENCE = re.compile(r"^```(\w*)[^\n]*\n(.*?)^```\s*$", re.MULTILINE | re.DOTALL)
SPAN = re.compile(r"`([^`]+)`")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#+\s+(.*?)\s*$", re.MULTILINE)
# What stands between coduck and its command: the name and the folder.
BEFORE = re.compile(r"^(?:-[nC] \S+ )*")
OPTION = re.compile(r"(?<![\w-])-[A-Za-z](?![\w-])")
QUOTED = re.compile(r'"[^"]*"')


def named(page: Path) -> str:
    return str(page.relative_to(DOCS))


def anchor(heading: str) -> str:
    """The anchor a git host gives a heading: lowercase, blanks as hyphens, and no other character but letters, digits,
    hyphens and underscores."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def command_lines(text: str) -> list[str]:
    """The commands a page shows: the lines of its sh blocks, and the spans of its prose, that start with coduck."""
    in_blocks = [line.strip() for kind, block in FENCE.findall(text) if kind == "sh" for line in block.splitlines()]
    in_prose = [" ".join(span.split()) for span in SPAN.findall(FENCE.sub("", text))]
    return [line for line in (*in_blocks, *in_prose) if line.startswith("coduck ")]


def spelled_now(line: str) -> bool:
    said = BEFORE.sub("", QUOTED.sub("TEXT", line.removeprefix("coduck ")))
    words = tuple(said.split())
    fits = [one for one in cc.TREE if words[: len(one.words)] == one.words]
    if not fits:
        # A thing alone, as coduck held, and the help of a thing or of the command, as coduck issue -h.
        group = tuple(word for word in words if word != "-h")
        return group == words[: len(group)] and len(words) - len(group) <= 1 and any(one.words[: len(group)] == group for one in cc.TREE)
    usage = max(fits, key=lambda one: len(one.words)).usage
    return set(OPTION.findall(said)) <= set(OPTION.findall(usage)) | {"-h"}


def test_the_documentation_has_pages():
    assert [named(page) for page in PAGES if page.name == "index.md"] == ["index.md"]


@pytest.mark.parametrize("page", PAGES, ids=named)
def test_a_page_shows_each_command_as_the_tree_spells_it(page):
    text = page.read_text()

    assert [line for line in command_lines(text) if not spelled_now(line)] == []
    assert cc.named_gone(text) == []


@pytest.mark.parametrize("page", PAGES, ids=named)
def test_a_link_to_a_page_leads_to_it_and_to_its_heading(page):
    text = page.read_text()
    lost = []
    for target in LINK.findall(FENCE.sub("", text)):
        if "://" in target:
            continue
        path, _, part = target.partition("#")
        other = page if not path else (page.parent / path).resolve()
        if not other.is_file() or (part and part not in {anchor(heading) for heading in HEADING.findall(FENCE.sub("", other.read_text()))}):
            lost.append(target)

    assert lost == []


@pytest.mark.parametrize("page", PAGES, ids=named)
def test_a_page_has_no_double_hyphen_and_no_dash(page):
    text = page.read_text()

    assert [mark for mark in ("-" * 2, "\u2014", "\u2013") if mark in text] == []
