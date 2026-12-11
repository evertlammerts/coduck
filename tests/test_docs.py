"""The pages of docs/ stay true to the command and to each other: a command line they show, or the skill shows, is
spelled as the tree spells it, with options its usage has; no page names a command that is gone; a link between pages
leads to a page, and to a heading of it where it names one; and the pages keep to the repository's rule on hyphens and
dashes. Rules 520 to 524 and 552: the package holds a link to each page and to nothing else, since the pages stay in
docs/ for GitHub Pages and the build follows a link to a file into the wheel and the sdist; each page opens with its
title, which coduck docs lists; a picture, which does not ship, says what it shows in its alt text; and the page on the
command names coduck docs and has a section on the integrations. The README keeps its opening, the quickstart and a
section that names every page, and the reference holds the sections that moved from it word for word, but for the
edits listed."""

import os
import re
import tomllib
from pathlib import Path

import pytest

import commandcases as cc

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PAGES = sorted(DOCS.rglob("*.md"))
PACKAGED = ROOT / "src" / "coduck" / "docs"
SKILL = ROOT / "src" / "coduck" / "SKILL.md"
README = ROOT / "README.md"
# Where the README names a page: the address of the repository, as pyproject.toml gives it, and the page's path.
ADDRESS = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["urls"]["Repository"] + "/blob/main/"
# The files outside docs/ that a page links by their path, since the package must hold no address that names its
# owner's account.
BESIDE_THE_PAGES = (README, ROOT / "deploy" / "install.md")
README_SECTIONS = ("Quickstart", "Platforms", "Documentation", "What CoDuck does not do", "Licence")
# The README before its reference moved into docs/reference.md, by the id of its blob, which no rewrite of the
# history changes.
README_BEFORE_THE_MOVE = "fc279b6aefe92160cb5759d844e42f657bf2a282"
MOVED = (
    "Concepts",
    "The page",
    "The command",
    "Runnable blocks and their outputs",
    "Products, projects and issues",
    "Running code blocks",
    "Settings",
    "How a review is stored",
    "Moving in from before 1.0.0",
    "The step to format 9",
    "Where things are kept",
    "The server",
    "The HTTP API",
    "Backup and restore",
)
INSTALL_ADDRESS = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["urls"]["Repository"] + "/blob/main/deploy/install.md"
# Each edit of the moved text, in its words: why, the words before and the words now.
MOVE_EDITS = (
    ("docs/concepts.md is the page Concepts", "## Concepts\n\n- **Review.**", "## The words CoDuck uses\n\n[Concepts](concepts.md) explains the four kinds of things CoDuck keeps and how they relate; these are the words CoDuck uses for them and for their parts.\n\n- **Review.**"),
    ("the opening stays in the README", "(see [CoDuck](#coduck))", "(see [CoDuck](../README.md#coduck))"),
    ("a page holds no address of the repository", f"[deploy/install.md]({INSTALL_ADDRESS}) has the steps", "[deploy/install.md](../deploy/install.md) has the steps"),
    ("a page holds no address of the repository", f"[deploy/install.md]({INSTALL_ADDRESS}) describes the script", "[deploy/install.md](../deploy/install.md) describes the script"),
    (
        "the head of a project has the product's Change",
        "The page has no Change for the product of a project: `coduck project set PROJECT product` gives it another.",
        "The page has a Change for the product of a project, and `coduck project set PROJECT product` gives it another too.",
    ),
    ("the button reads Apply suggestion", "Apply appears on a posted message", "Apply suggestion appears on a posted message"),
    (
        "a comment is the latest activity of its thing",
        "so it changes neither the file nor `main`, nor when the thing was last active.",
        "so it changes neither the file nor `main`, but it is the thing's latest activity.",
    ),
    (
        "a row of Issues counts only the threads that wait",
        'The rows of Issues and of the inbox, and the rows and cards of a board, show "N open threads" while any is open and "N waiting for you" while any waits, and',
        'The rows of the inbox, and the rows and cards of a board, show "N open threads" while any is open and "N waiting for you" while any waits, the rows of Issues "N threads waiting" while any waits, and',
    ),
)
TITLE = re.compile(r"# \S.*")
PICTURE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)")
IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
ALT = re.compile(r"""\balt\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)
# A fenced block of three backticks or more, which only a line of at least as many closes, so that a block of four
# can show one of three.
FENCE = re.compile(r"^[ \t]*(?P<mark>`{3,})(?P<kind>\w*)[^\n]*\n(?P<body>.*?)^[ \t]*(?P=mark)`*[ \t]*$", re.MULTILINE | re.DOTALL)
FENCE_LINE = re.compile(r"[ \t]*(`{3,})[^`]*")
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
    in_blocks = [line.strip() for block in FENCE.finditer(text) if block["kind"] == "sh" for line in block["body"].splitlines()]
    in_prose = [" ".join(span.split()) for span in SPAN.findall(FENCE.sub("", text))]
    return [line for line in (*in_blocks, *in_prose) if line.startswith("coduck ")]


def spelled_now(line: str) -> bool:
    said = BEFORE.sub("", QUOTED.sub("TEXT", line.removeprefix("coduck ")))
    words = tuple(said.split())
    if words and STANDS_FOR.fullmatch(words[0]):
        # A placeholder in the place of the thing names no command of the tree, as coduck THING VERB, coduck THING -h
        # and the words of a refusal, coduck WORDS runs PROGRAM; nor does what coduck version prints, coduck X.Y.Z.
        return True
    fits = [one for one in cc.TREE if words[: len(one.words)] == one.words]
    if not fits:
        # A thing alone, as coduck held, and the help of a thing or of the command, as coduck issue -h.
        group = tuple(word for word in words if word != "-h")
        return group == words[: len(group)] and len(words) - len(group) <= 1 and any(one.words[: len(group)] == group for one in cc.TREE)
    one = max(fits, key=lambda one: len(one.words))
    options = set(OPTION.findall(one.usage)) | {"-h"}
    if one.usage.endswith(f" {cc.REST}"):
        # Rule 525: after CoDuck's options and the words its usage spells after them, as add of worktree, the words
        # are the program's, its own options among them.
        valued = set(re.findall(r"(-[A-Za-z]) [A-Z]+\]", one.usage))
        then = tuple(re.findall(r"\] ([a-z]+)\b", one.usage))
        at = len(one.words)
        while at < len(words) and words[at].strip("[]") in options:
            at += 2 if words[at].strip("[]") in valued else 1
        if words[at : at + len(then)] == then:
            said = " ".join(words[:at])
    return set(OPTION.findall(said)) <= options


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
    names one; to no other file outside docs/. A code span is no link, as `[TITLE](/issues/NAME)` in the reference."""
    text = page.read_text()
    lost = []
    for target in LINK.findall(SPAN.sub("", FENCE.sub("", text))):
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


def headings(text: str) -> list[tuple[int, int, str]]:
    """Each heading of a Markdown text outside its fenced blocks, as its line's index, its level and its title; a
    block is closed by a line of no fewer backticks than opened it."""
    found, mark = [], ""
    for n, line in enumerate(text.split("\n")):
        fence = FENCE_LINE.fullmatch(line)
        if mark:
            if fence and fence[1].startswith(mark) and line.strip() == fence[1]:
                mark = ""
        elif fence:
            mark = fence[1]
        elif heading := re.fullmatch(r"(#+)\s+(.*?)\s*", line):
            found.append((n, len(heading[1]), heading[2]))
    return found


def sections(text: str) -> dict[str, str]:
    """Each heading of a Markdown text, outside its fenced blocks, with the text below it up to the next heading of
    its level or a higher one, its subsections among it."""
    lines = text.split("\n")
    found, every = {}, headings(text)
    for at, (n, level, title) in enumerate(every):
        end = next((m for m, deeper, _ in every[at + 1 :] if deeper <= level), len(lines))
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


def level_two(text: str) -> dict[str, str]:
    """Each section of level two of a Markdown text, by its title, from its heading to the next of its level."""
    lines = text.split("\n")
    tops = [(n, title) for n, level, title in headings(text) if level == 2]
    ends = [*(n for n, _ in tops[1:]), len(lines)]
    return {title: "\n".join(lines[n:end]) for (n, title), end in zip(tops, ends, strict=True)}


def paragraphs(text: str) -> str:
    """A Markdown text as its blocks between empty lines, each one line of its words, so that a block may be wrapped
    anew and still hold the same words."""
    return "\n\n".join(" ".join(block.split()) for block in re.split(r"\n[ \t]*\n", text) if block.strip())


def test_the_readme_keeps_its_opening_and_quickstart_and_names_every_page():
    """README.md has its title and no section but the quickstart, the platforms, the documentation, what CoDuck does
    not do and the licence; the section Documentation names every page of docs/ by its address in the repository, the
    index first and the reference last."""
    text = README.read_text()
    named_there = LINK.findall(SPAN.sub("", FENCE.sub("", sections(text).get("Documentation", ""))))

    assert [(level, title) for _, level, title in headings(text)] == [(1, "CoDuck"), *((2, title) for title in README_SECTIONS)]
    assert all(address.startswith(ADDRESS) for address in named_there), "by its address, since the README is also shown where no path of the repository leads"
    paths = [address.removeprefix(ADDRESS) for address in named_there]
    assert (paths[:1], paths[-1:]) == (["docs/index.md"], ["docs/reference.md"])
    assert sorted(paths) == sorted(f"docs/{named(page)}" for page in PAGES)
