"""The pages of docs/ stay true to the command and to each other: a command line they show, or the skill shows, is
spelled as the tree spells it, with options its usage has; no page names a command that is gone; a link between pages
leads to a page, and to a heading of it where it names one; and the pages keep to the repository's rule on hyphens and
dashes. Rules 520 to 524 and 552: the package holds a link to each page and to nothing else, since the pages stay in
docs/ for GitHub Pages and the build follows a link to a file into the wheel and the sdist; each page opens with its
title, which coduck docs lists; a picture, which does not ship, says what it shows in its alt text; and the page on the
command names coduck docs and has a section on the integrations."""

import os
import re
from pathlib import Path

import pytest

import commandcases as cc

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PAGES = sorted(DOCS.rglob("*.md"))
PACKAGED = ROOT / "src" / "coduck" / "docs"
SKILL = ROOT / "src" / "coduck" / "SKILL.md"
# The files outside docs/ that a page links by their path, since the package must hold no address that names its
# owner's account.
BESIDE_THE_PAGES = (ROOT / "README.md", ROOT / "deploy" / "install.md")
TITLE = re.compile(r"# \S.*")
PICTURE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)")
IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
ALT = re.compile(r"""\balt\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)
FENCE = re.compile(r"^```(\w*)[^\n]*\n(.*?)^```\s*$", re.MULTILINE | re.DOTALL)
SPAN = re.compile(r"`([^`]+)`")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#+\s+(.*?)\s*$", re.MULTILINE)
# What stands between coduck and its command: the name and the folder.
BEFORE = re.compile(r"^(?:-[nC] \S+ )*")
OPTION = re.compile(r"(?<![\w-])-[A-Za-z](?![\w-])")
QUOTED = re.compile(r'"[^"]*"')
STANDS_FOR = re.compile(r"[A-Z]+|[\dX]+(?:\.[\dXYZ]+)+")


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
    if words and STANDS_FOR.fullmatch(words[0]):
        # Any thing's help, as coduck THING -h, and what coduck version prints, as coduck X.Y.Z.
        return words[1:] in ((), ("-h",))
    fits = [one for one in cc.TREE if words[: len(one.words)] == one.words]
    if not fits:
        # A thing alone, as coduck held, and the help of a thing or of the command, as coduck issue -h.
        group = tuple(word for word in words if word != "-h")
        return group == words[: len(group)] and len(words) - len(group) <= 1 and any(one.words[: len(group)] == group for one in cc.TREE)
    usage = max(fits, key=lambda one: len(one.words)).usage
    return set(OPTION.findall(said)) <= set(OPTION.findall(usage)) | {"-h"}


def test_the_documentation_has_pages():
    assert [named(page) for page in PAGES if page.name == "index.md"] == ["index.md"]


@pytest.mark.parametrize("page", [*PAGES, SKILL], ids=lambda path: str(path.relative_to(ROOT)))
def test_a_page_shows_each_command_as_the_tree_spells_it(page):
    text = page.read_text()

    assert [line for line in command_lines(text) if not spelled_now(line)] == []
    assert cc.named_gone(text) == []


@pytest.mark.parametrize("page", PAGES, ids=named)
def test_a_link_to_a_page_leads_to_it_and_to_its_heading(page):
    """Rule 523: a link that is no address leads to a page or a picture of docs/, or by its path in the repository to
    the README or the installation guide, which a reader of coduck docs finds there, and to a heading of it where it
    names one; to no other file outside docs/."""
    text = page.read_text()
    lost = []
    for target in LINK.findall(FENCE.sub("", text)):
        if "://" in target:
            continue
        path, _, part = target.partition("#")
        other = page if not path else (page.parent / path).resolve()
        if not other.is_file() or not (other.is_relative_to(DOCS) or other in BESIDE_THE_PAGES) or (part and part not in {anchor(heading) for heading in HEADING.findall(FENCE.sub("", other.read_text()))}):
            lost.append(target)

    assert lost == []


@pytest.mark.parametrize("page", PAGES, ids=named)
def test_a_page_has_no_double_hyphen_and_no_dash(page):
    text = page.read_text()

    assert [mark for mark in ("-" * 2, "\u2014", "\u2013") if mark in text] == []


def sections(text: str) -> dict[str, str]:
    """Each heading of a Markdown text, outside its fenced blocks, with the text below it up to the next heading of
    its level or a higher one, its subsections among it."""
    lines = text.split("\n")
    fenced, headings = False, []
    for n, line in enumerate(lines):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and (found := re.fullmatch(r"(#+)\s+(.*?)\s*", line)):
            headings.append((n, len(found[1]), found[2]))
    found = {}
    for at, (n, level, title) in enumerate(headings):
        end = next((m for m, deeper, _ in headings[at + 1 :] if deeper <= level), len(lines))
        found[title] = "\n".join(lines[n + 1 : end])
    return found


def spans(text: str) -> list[str]:
    return [" ".join(span.split()) for span in SPAN.findall(FENCE.sub("", text))]


def test_every_page_has_its_link_in_the_package_and_every_link_its_page():
    """Rule 520 with the pages kept in docs/: the package holds, for each page of docs/, the link
    src/coduck/docs/NAME.md to ../../../docs/NAME.md, which the build follows into the wheel and the sdist, and holds
    nothing else there, no picture among it; a page without its link would silently not ship."""
    pages = sorted(page.name for page in DOCS.glob("*.md"))
    held = sorted(path.name for path in PACKAGED.iterdir()) if PACKAGED.is_dir() else []

    assert "index.md" in pages
    assert held == pages
    assert {name: os.readlink(PACKAGED / name) if (PACKAGED / name).is_symlink() else None for name in held} == {name: f"../../../docs/{name}" for name in pages}
    assert [name for name in held if (PACKAGED / name).read_bytes() != (DOCS / name).read_bytes()] == []


@pytest.mark.parametrize("page", PAGES, ids=named)
def test_every_page_starts_with_its_title(page):
    """Rule 521: a page's first line is `# TITLE`, the title coduck docs lists beside its name."""
    first = page.read_text().split("\n", 1)[0]

    assert TITLE.fullmatch(first), first


@pytest.mark.parametrize("page", PAGES, ids=named)
def test_every_picture_has_alt_text(page):
    """Rule 523: no picture is in the installed package, so each says what it shows in its alt text, in Markdown and
    in HTML alike."""
    text = FENCE.sub("", page.read_text())

    bare = [target for alt, target in PICTURE.findall(text) if not alt.strip()]
    bare += [tag for tag in IMG.findall(text) if not any((said or other).strip() for said, other in ALT.findall(tag))]

    assert bare == []


def test_the_page_on_the_command_names_coduck_docs_beside_coduck_skill():
    """Rule 524: docs/cli.md names `coduck docs` in a paragraph that names `coduck skill`."""
    paragraphs = FENCE.sub("", (DOCS / "cli.md").read_text()).split("\n\n")

    beside = [said for said in paragraphs if any(span.startswith("coduck docs") for span in spans(said)) and any(span.startswith("coduck skill") for span in spans(said))]

    assert beside != []


def test_the_page_on_the_command_has_a_section_on_the_integrations():
    """Rule 552: docs/cli.md has a section Integrations, after the one on several agents and several machines, that
    names each command a reader of the page runs of gh and of herdr as the tree spells it, and says that CoDuck needs
    neither program."""
    text = (DOCS / "cli.md").read_text()
    found = sections(text)
    titles = list(found)
    commands = ("coduck gh pr checkout", "coduck gh pr link", "coduck gh pr watch", "coduck herdr marks watch", "coduck herdr marks line", "coduck herdr discuss")

    assert "Integrations" in found and "Several agents and several machines" in found
    assert titles.index("Integrations") > titles.index("Several agents and several machines")
    named_there = spans(found["Integrations"])
    assert [command for command in commands if not any(span == command or span.startswith(command + " ") for span in named_there)] == []
    assert "CoDuck needs neither" in " ".join(found["Integrations"].split())
