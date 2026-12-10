"""Rules 521 and 522: coduck docs lists the pages of the documentation that the package holds, index first and the
others by name, each with its title, lined up as state list lines up its columns, or with -j as a list; coduck docs
PAGE prints a page byte for byte, PAGE its name or its name with .md as a link between pages writes it, or with -j as
its name, title and text; any other PAGE is refused with exit 1 and no file outside the folder is read; and the
command reads no state repository and no screen name and writes nothing, as coduck skill."""

import json
from pathlib import Path

import pytest

from conftest import CLIUSER, WEBUSER, git_config

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
# A name of no page: none at all, a file beside the folder, one the package holds outside it, a link's heading and a
# picture.
NO_PAGE = ["nothing", "../README", "../SKILL", "concepts.md#the-four-kinds", "pictures/x"]


def pages() -> list[tuple[str, str]]:
    """Each page by its name and its title, the text of its first line after `# `, index first and the others by
    name."""
    names = sorted(page.stem for page in DOCS.glob("*.md"))
    ordered = ["index", *(name for name in names if name != "index")]
    return [(name, (DOCS / f"{name}.md").read_text().split("\n", 1)[0].removeprefix("# ")) for name in ordered]


def test_docs_lists_every_page_with_its_title_index_first(coduck, tmp_path):
    listed = pages()
    width = max(len(name) for name, _ in listed)

    printed = coduck(tmp_path, "docs")

    assert (DOCS / "index.md").is_file() and len(listed) > 1
    assert (printed.status, printed.err) == (0, "")
    assert printed.out == "".join(f"{name.ljust(width)}  {title}\n" for name, title in listed)


def test_docs_j_lists_the_pages_as_json(coduck, tmp_path):
    printed = coduck(tmp_path, "docs", "-j")

    assert (printed.status, printed.err) == (0, "")
    assert json.loads(printed.out) == [{"name": name, "title": title} for name, title in pages()]


def test_docs_prints_a_page_as_the_package_holds_it(coduck, tmp_path):
    listed = pages()

    printed = {name: coduck(tmp_path, "docs", name) for name, _ in listed}
    as_json = {name: coduck(tmp_path, "docs", "-j", name) for name, _ in listed}

    assert {name: (ran.status, ran.err) for name, ran in printed.items()} == dict.fromkeys(printed, (0, ""))
    assert {name: ran.out for name, ran in printed.items()} == {name: (DOCS / f"{name}.md").read_text() for name, _ in listed}
    assert {name: (ran.status, ran.err) for name, ran in as_json.items()} == dict.fromkeys(as_json, (0, ""))
    assert {name: json.loads(ran.out) for name, ran in as_json.items()} == {name: {"name": name, "title": title, "text": (DOCS / f"{name}.md").read_text()} for name, title in listed}


def test_docs_takes_the_name_with_md_as_a_link_writes_it(coduck, tmp_path):
    names = [name for name, _ in pages()]

    plain = {name: coduck(tmp_path, "docs", name) for name in names}
    linked = {name: coduck(tmp_path, "docs", f"{name}.md") for name in names}
    linked_json = coduck(tmp_path, "docs", "-j", "concepts.md")

    assert {name: (ran.status, ran.out, ran.err) for name, ran in linked.items()} == {name: (0, plain[name].out, "") for name in names}
    assert (linked_json.status, json.loads(linked_json.out)["name"]) == (0, "concepts")


@pytest.mark.parametrize("page", NO_PAGE)
def test_docs_refuses_a_page_it_does_not_have(coduck, tmp_path, page):
    refused = coduck(tmp_path, "docs", page)

    assert (refused.status, refused.out, refused.err) == (1, "", f"coduck: there is no page {page}; coduck docs lists them\n")


def test_docs_reads_no_state_repository(coduck, isolated, tmp_path):
    """No state folder is made, a current that names no state repository stops nothing, and equal screen names, which
    stop a command that reads them, stop it neither."""
    equal_names = git_config({CLIUSER: "Eva", WEBUSER: "eva"})
    folder = isolated.state / "coduck"

    fresh = [coduck(tmp_path, "docs", *page) for page in ((), ("index",))]
    made = isolated.state.exists()
    with_equal_names = [coduck(tmp_path, "docs", *page, env=equal_names) for page in ((), ("index",))]
    refused_by_the_names = coduck(tmp_path, "product", "register", env=equal_names)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "current").write_text("gone\n")
    needing_one = coduck(tmp_path, "issue", "list")
    kept = sorted(path.name for path in folder.iterdir())
    named_none = [coduck(tmp_path, "docs", *page) for page in ((), ("index",))]

    assert [(ran.status, ran.err) for ran in fresh] == [(0, "")] * 2
    assert made is False
    assert (refused_by_the_names.status, CLIUSER in refused_by_the_names.err) == (1, True), "the names stop a command that reads them"
    assert [(ran.status, ran.out, ran.err) for ran in with_equal_names] == [(0, ran.out, "") for ran in fresh]
    assert (needing_one.status, "gone" in needing_one.err) == (1, True), "a current that names none stops what needs one"
    assert [(ran.status, ran.out, ran.err) for ran in named_none] == [(0, ran.out, "") for ran in fresh]
    assert sorted(path.name for path in folder.iterdir()) == kept
