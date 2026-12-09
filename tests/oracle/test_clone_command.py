"""Rules 446 to 449: coduck clone runs git clone as the user typed it, with git's end of options marker, the URL and
the folder given, and puts the new clone in the registry: of the product -p names, else of the one product whose
origin is that repository, else of a product it makes, its title from -t or from the URL's last segment and its
origin the URL without credentials. Where two products fit, the clone enters no list. -p and -t together are a wrong
use, and a failing git makes nothing. Every clone of these tests is of a repository the test made, by its path."""

import json
from pathlib import Path

import pytest

import gitfixtures as g
import statefixtures as sf
from conftest import AGENT

DOUBLE = "-" * 2


def source(parent: Path, name: str = "pond") -> Path:
    """A repository of the test to clone by its path, with main checked out."""
    made = g.make_repo(parent, name, origin=None)
    g.switch(made.root, "main")
    return made.root


def bare_of(root: Path, path: Path) -> Path:
    """A bare repository at path that holds the main of the repository at root, as a host keeps one."""
    g.init_bare(path)
    g.push_branch(root, path, "main")
    g.point_head(path, "main")
    return path


def folder(path: Path) -> Path:
    path.mkdir(parents=True)
    return path


def registry(isolated) -> dict | None:
    """The registry of clones of the test's state repository, None where none was written."""
    path = isolated.state / "coduck" / "clones.json"
    return json.loads(path.read_text()) if path.exists() else None


def clone_dir(path: Path) -> Path:
    """The clone a folder holds, as the registry names it: its shared git directory, resolved."""
    return (path / ".git").resolve()


def registered(clone: Path, product: str) -> str:
    return f"clone {clone} is a clone of product {product} on this machine\n"


def name_of(title: str) -> str:
    """The name the first product of a state repository takes with the title."""
    return sf.coduck_module("issues").name_for("1", title)


def test_clone_runs_git_clone_with_the_url_and_the_folder_given(coduck, isolated, tmp_path):
    pond = source(tmp_path / "sources")
    work = folder(tmp_path / "work")
    # git's own words for the same clone into another folder.
    plain = g.git_run(work, "clone", str(pond), "by-git")
    assert plain.returncode == 0, plain.stderr
    hyphened = source(work, "-pond")

    made = coduck(work, "clone", pond, "copy")
    # A URL that starts with a hyphen reaches git after git's end of options marker, which git would else take for
    # its options.
    marked = coduck(work, "clone", "-p", "pond", DOUBLE, "-pond", "second")

    assert (made.status, made.err) == (0, plain.stderr.replace("by-git", "copy"))
    assert made.out == plain.stdout + f"created product 1-pond with origin {pond}\n" + registered(clone_dir(work / "copy"), "1-pond")
    assert (g.head(work / "copy"), g.git(work / "copy", "config", "remote.origin.url").strip()) == (g.commit_of(pond, "main"), str(pond))
    assert marked.status == 0, marked.err
    assert marked.out.endswith(registered(clone_dir(work / "second"), "1-pond"))
    assert g.head(work / "second") == g.commit_of(hyphened, "main")
    assert registry(isolated) == {"format": 1, "clones": {"1-pond": [str(clone_dir(work / "copy")), str(clone_dir(work / "second"))]}}


def test_p_and_t_together_are_a_usage_error_and_nothing_is_cloned(coduck, isolated, tmp_path):
    pond = source(tmp_path / "sources")
    work = folder(tmp_path / "work")

    made = coduck(work, "clone", "-p", "pond", "-t", "Pond", pond, "copy")

    assert (made.status, made.out) == (2, "")
    assert "-p names a product that exists and -t the title of one to make: give one of them" in made.err
    assert list(work.iterdir()) == []
    assert (sf.main(sf.state_path(isolated)), registry(isolated)) == (None, None)


@pytest.mark.parametrize(("option", "value", "words"), [("-p", "nothing", "there is no product nothing"), ("-t", " ", "a title is one line that holds more than space")], ids=["-p naming no product", "-t of no title"])
def test_a_wrong_p_or_t_ends_it_before_git_clones(coduck, isolated, tmp_path, option, value, words):
    """Rule 446: before git, -p is looked up and -t checked as a title, and a refusal ends the command, so that
    nothing is cloned."""
    pond = source(tmp_path / "sources")
    work = folder(tmp_path / "work")
    sf.seed(isolated, {"products/1-coduck.md": sf.product("CoDuck")})
    before = g.refs(sf.state_path(isolated))

    made = coduck(work, "clone", option, value, pond, "copy")

    assert (made.status, made.out) == (1, "")
    assert made.err.startswith(f"coduck: {words}")
    assert list(work.iterdir()) == []
    assert (g.refs(sf.state_path(isolated)), registry(isolated)) == (before, None)


def test_without_dir_the_clone_is_the_folder_git_made(coduck, isolated, tmp_path):
    pond = source(tmp_path / "sources")
    work = folder(tmp_path / "work")

    made = coduck(work, "clone", pond)

    assert made.status == 0, made.err
    assert made.out.endswith(f"created product 1-pond with origin {pond}\n" + registered(clone_dir(work / "pond"), "1-pond"))
    assert registry(isolated) == {"format": 1, "clones": {"1-pond": [str(clone_dir(work / "pond"))]}}


def test_without_dir_a_second_new_folder_makes_it_refuse_to_guess(coduck, isolated, tmp_path):
    """Rule 447: without DIR, the clone is the one entry git added to the folder; where a hook of the user's template
    added another, the command cannot tell which, keeps what git made and puts nothing in the registry."""
    pond = source(tmp_path / "sources")
    work = folder(tmp_path / "work")
    template = folder(tmp_path / "template" / "hooks").parent
    (template / "hooks" / "post-checkout").write_text("#!/bin/sh\nmkdir ../stray\n")
    (template / "hooks" / "post-checkout").chmod(0o755)

    made = coduck(work, "clone", pond, env={"GIT_TEMPLATE_DIR": str(template)})

    assert made.status == 1
    assert made.err.endswith(f"coduck: git cloned {pond}, and coduck cannot tell into which folder; run coduck product register in the clone\n")
    assert sorted(entry.name for entry in work.iterdir()) == ["pond", "stray"]
    assert g.head(work / "pond") == g.commit_of(pond, "main")
    assert (sf.main(sf.state_path(isolated)), registry(isolated)) == (None, None)


def spellings(pond: Path, sources: Path, user: Path) -> dict[str, tuple[str, str | None, dict[str, str]]]:
    """Each way of naming a repository to clone that rule 448 takes the title pond from: the URL, the origin of the
    product it makes where that is not the URL as git wrote it, and the environment of the command."""
    bare = bare_of(pond, sources / "pond.git")
    user.write_text(f'[url "{sources}/"]\n\tinsteadOf = https://token@example.test/ducks/\n')
    return {
        "a bare repository": (str(bare), None, {}),
        "a path with a closing slash": (f"{pond}/", None, {}),
        "the git directory of a worktree": (f"{pond}/.git", None, {}),
        "a file address": (f"file://{bare}", None, {}),
        "a relative path": ("../sources/pond", None, {}),
        "an address with a token": ("https://token@example.test/ducks/pond.git", "https://example.test/ducks/pond.git", {"GIT_CONFIG_GLOBAL": str(user)}),
    }


SPELLINGS = ["a bare repository", "a path with a closing slash", "the git directory of a worktree", "a file address", "a relative path", "an address with a token"]


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_a_clone_of_a_new_origin_makes_its_product_from_the_url_and_registers_the_clone(coduck, isolated, tmp_path, spelling):
    pond = source(tmp_path / "sources")
    work = folder(tmp_path / "work")
    url, origin, env = spellings(pond, tmp_path / "sources", tmp_path / "user.gitconfig")[spelling]

    made = coduck(work, "clone", url, "copy", env=env)

    store = sf.state_path(isolated)
    written = g.git(work / "copy", "config", "remote.origin.url").strip()
    origin = written if origin is None else origin
    assert made.status == 0, made.err
    assert made.out.endswith(f"created product 1-pond with origin {origin}\n" + registered(clone_dir(work / "copy"), "1-pond"))
    files = sf.files_at(store)
    assert ([path for path in files if path.startswith("products/")], files["products/1-pond.md"]) == (["products/1-pond.md"], sf.product("pond", origin=origin))
    assert (sf.log(store)[0].author_name, sf.subjects(store)[0]) == (AGENT, "create product 1-pond")
    assert registry(isolated) == {"format": 1, "clones": {"1-pond": [str(clone_dir(work / "copy"))]}}


def test_t_gives_the_title_of_the_product_it_makes(coduck, isolated, tmp_path):
    pond = source(tmp_path / "sources")
    work = folder(tmp_path / "work")
    title = "The pond of the ducks"

    made = coduck(work, "clone", "-t", title, pond, "copy")

    product = name_of(title)
    assert made.status == 0, made.err
    assert made.out.endswith(f"created product {product} with origin {pond}\n" + registered(clone_dir(work / "copy"), product))
    assert sf.files_at(sf.state_path(isolated))[f"products/{product}.md"] == sf.product(title, origin=str(pond))


def test_a_clone_of_a_known_origin_makes_no_product(coduck, isolated, tmp_path):
    pond = source(tmp_path / "sources")
    work = folder(tmp_path / "work")
    sf.seed(isolated, {"products/1-pond.md": sf.product("Pond", origin=str(pond))})
    store = sf.state_path(isolated)
    before = sf.main(store)

    # The URL names the repository of the product's origin another way.
    made = coduck(work, "clone", f"{pond}/.git", "copy")

    assert made.status == 0, made.err
    assert made.out.endswith(registered(clone_dir(work / "copy"), "1-pond"))
    assert "created product" not in made.out
    assert sf.main(store) == before
    assert registry(isolated) == {"format": 1, "clones": {"1-pond": [str(clone_dir(work / "copy"))]}}


def test_clone_p_of_a_fork_registers_it_for_the_product_named(coduck, isolated, tmp_path):
    pond = source(tmp_path / "sources")
    fork = bare_of(pond, tmp_path / "forks" / "pond.git")
    work = folder(tmp_path / "work")
    sf.seed(isolated, {"products/1-pond.md": sf.product("Pond", origin=str(pond))})
    store = sf.state_path(isolated)
    before = sf.main(store)

    made = coduck(work, "clone", "-p", "pond", fork, "copy")

    assert made.status == 0, made.err
    assert made.out.endswith(registered(clone_dir(work / "copy"), "1-pond"))
    assert "created product" not in made.out
    assert (sf.main(store), g.git(work / "copy", "config", "remote.origin.url").strip()) == (before, str(fork))
    assert registry(isolated) == {"format": 1, "clones": {"1-pond": [str(clone_dir(work / "copy"))]}}


def test_a_clone_that_fits_two_products_enters_no_list(coduck, isolated, tmp_path):
    pond = source(tmp_path / "sources")
    work = folder(tmp_path / "work")
    sf.seed(isolated, {"products/1-pond.md": sf.product("Pond", origin=str(pond)), "products/2-pond-again.md": sf.product("Pond again", origin=f"{pond}/.git")})
    store = sf.state_path(isolated)
    before = sf.main(store)

    made = coduck(work, "clone", pond, "copy")

    assert made.status == 0, made.err
    assert made.out.endswith("the clone fits 1-pond and 2-pond-again by their origins; coduck review new names the product with -p\n")
    assert g.head(work / "copy") == g.commit_of(pond, "main")
    assert sf.main(store) == before
    assert registry(isolated) in (None, {"format": 1, "clones": {}})


def test_a_failing_clone_makes_no_product_and_registers_nothing(coduck, isolated, tmp_path):
    missing = tmp_path / "sources" / "missing.git"
    work = folder(tmp_path / "work")
    plain = g.git_run(work, "clone", str(missing), "copy")
    assert plain.returncode not in (0, 1)

    made = coduck(work, "clone", missing, "copy")

    assert sf.outcome(made) == (plain.returncode, plain.stdout, plain.stderr + f"coduck: git clone exited with {plain.returncode}, so no product was made and no clone registered\n")
    assert list(work.iterdir()) == []
    assert (sf.main(sf.state_path(isolated)), registry(isolated)) == (None, None)
