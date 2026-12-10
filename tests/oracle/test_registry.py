"""Rules 430 to 437 and 467: the registry of clones of this machine and how a command finds its review from the clone
it runs in. The registry names each clone of a product by its shared git directory, passes over one whose folder is
gone and leaves it out at its next write, and reads as empty where this version cannot read it, refusing every write.
The products of a clone are those the registry names for it, else those whose origin is one of its remotes. A clone
enters the registry by an open, by a command that reads its review's code in it and by coduck product register, never by
the server or a command run outside it. Without -r a command takes the open review of the current branch in a product of
its clone, whichever clone of the product it runs in, and reads its code in the clone it runs in where that one has the
branch. A clone that fits no product is told how to name its product, with the command that would make one, and no
command of a review makes one. coduck product register puts the clone it runs in in the registry, coduck product
unregister takes it out, and neither commits anything. A moved clone is found again by its remotes, and what needs code
where no clone of this machine has the branch says where to run it. The new commands of a review read the screen names;
those that write no review read none."""

import json
import re
import shlex
import shutil
from pathlib import Path

import pytest

import ghfixtures as gh
import gitfixtures as g
import statefixtures as sf
from coduck import clones
from conftest import CLIUSER, PRODUCT, WEBUSER, git_config

PAGE = "2-the-page"
FIFTH = {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}
# The remote of a fork, which is the origin of no product.
FORK = "https://example.test/ada/coduck-fork"


def registry_file(isolated) -> Path:
    return isolated.state / "coduck" / "clones.json"


def registry(isolated) -> dict:
    """The registry of clones of the test's own state folder."""
    return json.loads(registry_file(isolated).read_text())


def clone_of(repo: g.Repo) -> str:
    return str(repo.git_dir.resolve())


def git_dir_of(folder: Path) -> str:
    return str((folder / ".git").resolve())


def apart(tmp_path: Path, name: str, when: int, origin: str | None = g.ORIGIN) -> g.Repo:
    """A repo of its own whose branch holds no commit of a review opened in another repo of the test: made in the same
    second as that one, its branch's commit would be the same, so its last commit takes the time given and the commit
    it replaces is pruned."""
    made = g.make_repo(tmp_path / name, name, origin=origin)
    g.restamp(made.worktree, when)
    g.prune_unreachable(made.root)
    return made


def second_clone(repo: g.Repo, tmp_path: Path, name: str, origin: str = g.ORIGIN) -> Path:
    """Another clone of the repo's code, as git clone makes it, with main and the branch where the repo has them, the
    branch checked out and the remote origin given; answers its folder, which is its one worktree."""
    root = tmp_path / name
    g.git(tmp_path, "clone", "-q", str(repo.root), str(root))
    for branch in ("main", g.BRANCH):
        g.git(root, "update-ref", f"refs/heads/{branch}", g.commit_of(repo.root, branch))
    g.git(root, "checkout", "-q", g.BRANCH)
    g.git(root, "config", "remote.origin.url", origin)
    return root


def with_page(isolated, origin: str | None = None) -> None:
    store = sf.state_path(isolated)
    sf.hand_commit(store, {f"products/{PAGE}.md": sf.product("The page") if origin is None else sf.product("The page", origin=origin)})


def named_in_show(result) -> str:
    """The name show prints at the start of its second line, before the product."""
    assert result.status == 0, result.err
    line = result.out.split("\n")[1]
    assert ", product " in line, line
    return line.split(", product ", 1)[0]


def is_clone_of(clone: str, product: str) -> str:
    return f"clone {clone} is a clone of product {product} on this machine\n"


def fits_no_product(branch: str) -> str:
    return f"this clone fits no product, so its branch {branch} names no review here; name the review with -r REVIEW, or the clone's product once with coduck product register PRODUCT"


# How a refusal of a command says to name the product: with -p for an open, by position for product register.
WITH_P = "with -p"
BY_REGISTER = "with coduck product register PRODUCT"


def no_product(url: str, title: str, how: str = WITH_P) -> str:
    return f"no product fits this clone: no product has an origin that is a remote of it, and none was named for it on this machine; name the product {how} once (coduck product list lists them), or make one from this clone with: coduck product new -o {url} -t {shlex.quote(title)}"


def no_remote(title: str, how: str = WITH_P) -> str:
    return f"no product fits this clone: it has no remote, and no product was named for it on this machine; name the product {how} once (coduck product list lists them), or make one with: coduck product new -t {shlex.quote(title)}, and name it {how}"


def missing(name: str, branch: str = g.BRANCH, product: str = PRODUCT) -> str:
    return f"no clone of product {product} on this machine has branch {branch} of review {name}; run the command in a clone that has it, or put such a clone in the registry with coduck product register"


def test_the_registry_names_each_clone_by_its_shared_git_directory_and_never_a_worktree(repo, coduck, isolated, note, tmp_path):
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    (second / "deeper").mkdir()
    linked = tmp_path / "a-link-to-the-repos"
    linked.symlink_to(repo.root.parent, target_is_directory=True)
    twin = g.make_repo(tmp_path / "twins", "twin")

    coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.opened(coduck(linked / second.name / "deeper", "review", "new", note("# Add second\n")))
    registered = coduck(twin.root, "product", "register")
    worktree = g.own_git_dir(repo.worktree).resolve()

    # The main worktree of the twin is detached: register runs in any folder of a clone.
    assert sf.outcome(registered) == (0, is_clone_of(clone_of(twin), PRODUCT), "")
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [clone_of(repo), clone_of(twin)]}}
    assert clones.of(PRODUCT) == [Path(clone_of(repo)), Path(clone_of(twin))]
    assert (clones.products_of(Path(clone_of(repo))), clones.products_of(worktree)) == ([PRODUCT], [])


def test_a_clone_whose_folder_is_gone_is_passed_over_and_left_out_at_the_next_write(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.opened(coduck(g.branch_worktree(repo, "page", {"page.txt": "page\n"}, "Add the page"), "review", "new", "-p", PAGE, note("# Add the page\n")))
    twin = g.make_repo(tmp_path / "twins", "twin")
    coduck.opened(coduck(g.branch_worktree(twin, "third", {"third.txt": "third\n"}, "Add third"), "review", "new", note("# Add third\n")))
    held = registry(isolated)
    shutil.move(repo.root, tmp_path / "moved")
    # A folder at the old place that holds no git directory, as a checkout made again there and not yet cloned.
    (repo.root / ".git").mkdir(parents=True)

    passed_over = (clones.of(PRODUCT), clones.of(PAGE))
    unwritten = registry(isolated)
    later = g.make_repo(tmp_path / "later", "later")
    coduck.opened(coduck(g.branch_worktree(later, "fourth", {"fourth.txt": "fourth\n"}, "Add fourth"), "review", "new", note("# Add fourth\n")))

    assert held == {"format": 1, "clones": {PRODUCT: [clone_of(repo), clone_of(twin)], PAGE: [clone_of(repo)]}}
    assert passed_over == ([Path(clone_of(twin))], [])
    assert unwritten == held
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [clone_of(twin), clone_of(later)]}}


UNREADABLE = [
    pytest.param(b'{"format": 1, "clones": {', id="no JSON"),
    pytest.param(json.dumps({"format": 2, "clones": {}}).encode(), id="another format"),
    pytest.param(json.dumps({"format": 1, "clones": {PRODUCT: "/a/clone/.git"}}).encode(), id="another shape"),
    pytest.param(json.dumps({"format": 1, "clones": {PRODUCT: ["/a/clone/.git"]}, "more": True}).encode(), id="another field"),
]


@pytest.mark.parametrize("held", UNREADABLE)
def test_a_registry_this_version_cannot_read_reads_as_empty_and_refuses_every_write(repo, coduck, server, isolated, note, tmp_path, held):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    store = sf.state_path(isolated)
    file = registry_file(isolated)
    file.write_bytes(held)
    refs = g.refs(store)

    view = server.review(name)
    shown = coduck(tmp_path, "review", "show", "-r", name)
    listed = coduck(tmp_path, "review", "list")
    opened = coduck(second, "review", "new", note("# Add second\n"))
    registered = coduck(repo.worktree, "product", "register")
    read = clones.of(PRODUCT)

    refused = re.compile(rf"coduck: the registry of clones {re.escape(str(file))} cannot be read: .+; mend it or take it away\n")
    assert (view["clone"], view["head"]) == (None, None)
    assert shown.status == 0, shown.err
    assert "no clone on this machine" in shown.out.split("\n")
    assert (listed.status, listed.out.split()[:1]) == (0, [name])
    assert [(r.status, r.out, refused.fullmatch(r.err) is not None) for r in (opened, registered)] == [(1, "", True)] * 2, [r.err for r in (opened, registered)]
    assert g.refs(store) == refs
    assert file.read_bytes() == held
    assert read == []


def test_a_registered_clone_takes_its_products_from_the_registry_and_any_other_from_its_remotes(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    twin = apart(tmp_path, "twin", sf.T0)
    third = apart(tmp_path, "third", sf.T1)
    name = coduck.opened(coduck(twin.worktree, "review", "new", note(g.DESCRIPTION)))
    coduck.opened(coduck(g.branch_worktree(repo, "page", {"page.txt": "page\n"}, "Add the page"), "review", "new", "-p", PAGE, note("# Add the page\n")))

    # Registered for the page alone, the repo is no clone of the product its origin is the origin of.
    in_the_repo = coduck(repo.worktree, "review", "show")
    in_the_third = coduck(third.worktree, "review", "show")

    assert sf.outcome(in_the_repo) == (1, "", f"coduck: branch {g.BRANCH} has no open review of product {PAGE}\n")
    assert named_in_show(in_the_third) == name


def test_a_product_the_registry_names_that_is_gone_from_main_counts_for_nothing(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    store = sf.state_path(isolated)
    coduck.opened(coduck(g.branch_worktree(repo, "page", {"page.txt": "page\n"}, "Add the page"), "review", "new", "-p", PAGE, note("# Add the page\n")))

    while_there = coduck(g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second"), "review", "new", note("# Add second\n"))
    sf.hand_commit(store, {f"products/{PAGE}.md": None}, when=sf.T2)
    once_gone = coduck(g.branch_worktree(repo, "third", {"third.txt": "third\n"}, "Add third"), "review", "new", note("# Add third\n"))

    assert sf.outcome(while_there) == (0, f"opened review {PAGE}:second of second for product {PAGE}\n", "")
    assert sf.outcome(once_gone) == (0, f"opened review {PRODUCT}:third of third for product {PRODUCT}\n", "")


def test_a_command_that_finds_its_review_from_its_clone_puts_it_in_the_registry(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    twin = second_clone(repo, tmp_path, "twin")
    third = second_clone(repo, tmp_path, "third")
    lacking = apart(tmp_path, "lacking", sf.T0)
    g.rename_branch(lacking.root, g.BRANCH, "topic")

    replied = coduck(twin, "review", "reply", "conversation", note("From the second clone."))
    shown = coduck(third, "review", "show", "-r", name)
    elsewhere = coduck(lacking.worktree, "review", "show", "-r", name)

    assert sf.outcome(replied) == (0, f"reply: review {name}, thread conversation\n", "")
    assert [named_in_show(r) for r in (shown, elsewhere)] == [name, name]
    # The clone that lacks the branch reads no code of the review, so it stays out.
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [clone_of(repo), git_dir_of(twin), git_dir_of(third)]}}


def test_the_server_and_a_command_run_outside_the_clone_add_nothing(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    twin = second_clone(repo, tmp_path, "twin")
    held = registry(isolated)

    server.review(name)
    server.reviews()
    server.act_ok(name, "direct", "reply", thread="conversation", body="A first look.")
    listed = coduck(twin, "review", "list")
    shown = coduck(tmp_path, "review", "show", "-r", name)
    coduck(tmp_path, "review", "wait", "-r", name, "-t", "0")

    assert (listed.status, shown.status) == (0, 0), (listed.err, shown.err)
    assert registry(isolated) == held == {"format": 1, "clones": {PRODUCT: [clone_of(repo)]}}


def test_a_clone_named_with_p_once_needs_it_no_more_in_it_or_its_worktrees(repo, coduck, isolated, note, tmp_path):
    fork = g.make_repo(tmp_path / "forks", "fork", origin=FORK)
    second = g.branch_worktree(fork, "second", {"second.txt": "second\n"}, "Add second")
    (fork.worktree / "deeper").mkdir()

    unnamed = coduck(fork.worktree, "review", "new", note(g.DESCRIPTION))
    named = coduck.opened(coduck(fork.worktree, "review", "new", "-p", "coduck", note(g.DESCRIPTION)))
    plain = coduck(second, "review", "new", note("# Add second\n"))
    shown = coduck(fork.worktree / "deeper", "review", "show")

    assert sf.outcome(unnamed) == (1, "", f"coduck: {no_product(FORK, 'coduck-fork')}\n")
    assert named == f"{PRODUCT}:{g.BRANCH}"
    assert sf.outcome(plain) == (0, f"opened review {PRODUCT}:second of second for product {PRODUCT}\n", "")
    assert named_in_show(shown) == named
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [clone_of(fork)]}}


def test_without_r_every_clone_of_the_product_takes_the_one_open_review_of_the_branch(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    twin = second_clone(repo, tmp_path, "twin")
    (twin / "deeper").mkdir()
    third = apart(tmp_path, "third", sf.T0)

    shown = [coduck(folder, "review", "show") for folder in (twin / "deeper", third.worktree)]
    replied = coduck(twin, "review", "reply", "conversation", note("From the second clone."))
    again = coduck(twin, "review", "new", note("# The twin's own change\n"))

    assert [named_in_show(r) for r in shown] == [name, name]
    assert sf.outcome(replied) == (0, f"reply: review {name}, thread conversation\n", "")
    assert sf.outcome(again) == (1, "", f"coduck: branch {g.BRANCH} has an open review already: review {name}\n")
    assert list(g.stored(sf.state_path(isolated))) == [name]


def test_without_r_a_clone_that_fits_no_product_says_how_to_name_it(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    fork = apart(tmp_path, "fork", sf.T0, origin=FORK)

    refused = [coduck(fork.worktree, *args) for args in (("review", "show"), ("review", "reply", "conversation", note("From the fork.")))]
    by_name = coduck(fork.worktree, "review", "show", "-r", name)
    coduck.ok(fork.worktree, "product", "register", PRODUCT)
    once_named = coduck(fork.worktree, "review", "show")

    assert [sf.outcome(r) for r in refused] == [(1, "", f"coduck: {fits_no_product(g.BRANCH)}\n")] * 2
    assert [named_in_show(r) for r in (by_name, once_named)] == [name, name]


def test_without_r_a_branch_with_no_open_review_names_its_product(repo, coduck, server, isolated, note, tmp_path):
    with_page(isolated)

    before_any = coduck(repo.worktree, "review", "show")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.done(name).expect_ok()
    once_done = coduck(repo.worktree, "review", "show")
    coduck.ok(repo.worktree, "product", "register", PAGE)
    of_two = coduck(repo.worktree, "review", "reply", "conversation", note("Anyone here?"))

    assert [sf.outcome(r) for r in (before_any, once_done)] == [(1, "", f"coduck: branch {g.BRANCH} has no open review of product {PRODUCT}\n")] * 2
    assert sf.outcome(of_two) == (1, "", f"coduck: branch {g.BRANCH} has no open review of products {PRODUCT} and {PAGE}\n")


def test_without_r_two_products_with_an_open_review_of_the_branch_are_refused_with_both_names(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    other = coduck.opened(coduck(repo.worktree, "review", "new", "-p", PAGE, note("# The page's side of it\n")))

    refused = [coduck(repo.worktree, *args) for args in (("review", "show"), ("review", "reply", "conversation", note("Which one?")))]
    by_name = coduck(repo.worktree, "review", "show", "-r", other)

    assert (first, other) == (f"{PRODUCT}:{g.BRANCH}", f"{PAGE}:{g.BRANCH}")
    assert [sf.outcome(r) for r in refused] == [(1, "", f"coduck: branch {g.BRANCH} has an open review in each of products {PRODUCT} and {PAGE}: {first} and {other}; name the review with -r\n")] * 2
    assert named_in_show(by_name) == other


def test_a_write_in_a_second_clone_with_the_branch_records_the_head_of_that_clone(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    start = g.merge_base(repo.root, "main", g.BRANCH)
    twin = second_clone(repo, tmp_path, "twin")
    later = g.commit_files(twin, FIFTH, "Add a fifth note")

    coduck.ok(twin, "review", "reply", "conversation", note("A fifth note is in."))
    record = g.read_review(sf.state_path(isolated), name).review
    view = server.review(name)

    assert (record["head"], record["mergeBase"]) == (later, start)
    assert registry(isolated)["clones"][PRODUCT] == [clone_of(repo), git_dir_of(twin)]
    # Of the two clones with the branch, the server reads the one whose branch holds the recorded head.
    assert (view["head"], view["clone"]) == (later, {"path": git_dir_of(twin)})


def test_pull_runs_in_any_clone_of_the_product_that_has_the_branch_checked_out(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    twin = second_clone(repo, tmp_path, "twin")
    on_main = tmp_path / "twin-on-main"
    g.git(twin, "worktree", "add", "-q", str(on_main), "main")

    elsewhere = coduck(on_main, "review", "pull", "-r", name)
    pulled = coduck(twin, "review", "pull")

    assert sf.outcome(elsewhere) == (1, "", f"coduck: review {name} is of {g.BRANCH}; pull runs in a worktree that has it checked out\n")
    assert pulled.status == 0, pulled.err
    assert ((twin / "notes.txt").read_text(), (repo.worktree / "notes.txt").read_text()) == (g.NOTES_ON_BRANCH + "epsilon\n", g.NOTES_ON_BRANCH)
    assert [e["state"] for e in server.review(name)["edits"]] == ["taken"]


def test_a_command_outside_every_clone_reads_the_clone_the_registry_gives(repo, coduck, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first = g.head(repo.worktree)
    twin = second_clone(repo, tmp_path, "twin")
    coduck.ok(twin, "product", "register")
    later = g.commit_files(twin, FIFTH, "Add a fifth note")

    shown = coduck.ok(tmp_path, "review", "show", "-r", name).out.split("\n")
    coduck.ok(tmp_path, "review", "comment", "-r", name, "doc.md:1", note("On the first line."))
    record = g.read_review(sf.state_path(isolated), name).review

    # Both clones have the branch; the first in the registry whose branch holds the recorded head is the repo.
    assert registry(isolated)["clones"][PRODUCT] == [clone_of(repo), git_dir_of(twin)]
    assert f"clone {clone_of(repo)}" in shown
    assert record["head"] == first != later


def test_an_open_in_a_clone_that_fits_no_product_gives_the_command_that_makes_one(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    with_secrets = g.make_repo(tmp_path / "secrets", "secrets", origin="https://ada:not-a-real-token@example.test/ada/pond.git/")
    upstream_only = g.make_repo(tmp_path / "upstreams", "upstreams", origin=None)
    g.git(upstream_only.root, "config", "remote.upstream.url", "git@example.test:ada/the-tool.git")
    main = sf.main(store)

    refused = [coduck(clone.worktree, "review", "new", note(g.DESCRIPTION)) for clone in (with_secrets, upstream_only)]

    assert [sf.outcome(r) for r in refused] == [
        (1, "", f"coduck: {no_product('https://example.test/ada/pond.git/', 'pond')}\n"),
        (1, "", f"coduck: {no_product('git@example.test:ada/the-tool.git', 'the-tool')}\n"),
    ]
    assert (sf.main(store), g.stored(store), registry_file(isolated).exists()) == (main, {}, False)


def test_the_command_given_makes_a_product_the_next_open_finds_without_p(repo, coduck, isolated, note, tmp_path):
    pond = g.make_repo(tmp_path / "ponds", "pond", origin="https://example.test/ada/pond.git")
    refused = coduck(pond.worktree, "review", "new", note(g.DESCRIPTION))
    given = refused.err.rstrip("\n").rsplit("with: ", 1)[-1]

    made = coduck(tmp_path, *shlex.split(given)[1:])
    opened = coduck(pond.worktree, "review", "new", note(g.DESCRIPTION))

    assert given == "coduck product new -o https://example.test/ada/pond.git -t pond"
    assert made.status == 0, made.err
    assert sf.outcome(opened) == (0, f"opened review 2-pond:{g.BRANCH} of {g.BRANCH} for product 2-pond\n", "")


def test_a_clone_with_no_remote_is_given_a_command_without_an_origin(repo, coduck, isolated, note, tmp_path):
    lone = g.make_repo(tmp_path / "lone", "lone", origin=None)

    refused = coduck(lone.worktree, "review", "new", note(g.DESCRIPTION))
    coduck.ok(tmp_path, "product", "new", "-t", "lone")
    still = coduck(lone.worktree, "review", "new", note(g.DESCRIPTION))
    named = coduck(lone.worktree, "review", "new", "-p", "lone", note(g.DESCRIPTION))

    # The title is the name of the clone's own folder, not of the worktree the command runs in.
    assert sf.outcome(refused) == (1, "", f"coduck: {no_remote('lone')}\n")
    assert sf.outcome(still) == (1, "", f"coduck: {no_remote('lone')}\n")
    assert sf.outcome(named) == (0, f"opened review 2-lone:{g.BRANCH} of {g.BRANCH} for product 2-lone\n", "")


def test_no_command_of_a_review_makes_a_product(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    fork = g.make_repo(tmp_path / "forks", "fork", origin=FORK)
    main = sf.main(store)

    commands = {
        "open": coduck(fork.worktree, "review", "new", note(g.DESCRIPTION)),
        "register": coduck(fork.worktree, "product", "register"),
        "show": coduck(fork.worktree, "review", "show"),
        "open -p": coduck(fork.worktree, "review", "new", "-p", "coduck-fork", note(g.DESCRIPTION)),
        "register -p": coduck(fork.worktree, "product", "register", "coduck-fork"),
    }

    assert {how: sf.outcome(r) for how, r in commands.items()} == {
        "open": (1, "", f"coduck: {no_product(FORK, 'coduck-fork')}\n"),
        "register": (1, "", f"coduck: {no_product(FORK, 'coduck-fork', BY_REGISTER)}\n"),
        "show": (1, "", f"coduck: {fits_no_product(g.BRANCH)}\n"),
        "open -p": (1, "", "coduck: there is no product coduck-fork\n"),
        "register -p": (1, "", "coduck: there is no product coduck-fork\n"),
    }
    assert (sf.main(store), g.stored(store), registry_file(isolated).exists()) == (main, {}, False)


def test_register_puts_the_clone_it_runs_in_in_the_registry_of_its_product(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    (repo.worktree / "deeper").mkdir()
    twin = g.make_repo(tmp_path / "twins", "twin")

    registered = [coduck(repo.worktree / "deeper", "product", "register")]
    # A file replaced by a rename is a new file, so the same file tells that the registers after the first wrote nothing.
    held = registry_file(isolated).stat().st_ino
    registered += [coduck(folder, "product", "register") for folder in (repo.root, repo.worktree)]
    sf.hand_commit(store, {"products/2-coduck-again.md": sf.product("CoDuck again", origin="git@example.test:coduck.git")})
    of_two = coduck(twin.worktree, "product", "register")
    outside = coduck(tmp_path, "product", "register")

    assert [sf.outcome(r) for r in registered] == [(0, is_clone_of(clone_of(repo), PRODUCT), "")] * 3
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [clone_of(repo)]}}
    assert registry_file(isolated).stat().st_ino == held
    assert sf.outcome(of_two) == (1, "", f"coduck: {PRODUCT} and 2-coduck-again both have an origin that is a remote of this clone; name the product {BY_REGISTER}\n")
    assert (outside.status, outside.out, "not a git repository" in outside.err) == (1, "", True), outside.err


def test_register_p_names_the_product_of_a_clone_that_fits_none(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    fork = g.make_repo(tmp_path / "forks", "fork", origin=FORK)
    clone = clone_of(fork)

    unnamed = coduck(fork.worktree, "product", "register")
    by_words = coduck(fork.worktree, "product", "register", "coduck")
    read_back = coduck(fork.worktree, "product", "register")
    by_id = coduck(fork.worktree, "product", "register", "2")
    both = coduck(fork.worktree, "product", "register")

    assert sf.outcome(unnamed) == (1, "", f"coduck: {no_product(FORK, 'coduck-fork', BY_REGISTER)}\n")
    assert [sf.outcome(r) for r in (by_words, read_back)] == [(0, is_clone_of(clone, PRODUCT), "")] * 2
    assert sf.outcome(by_id) == (0, is_clone_of(clone, PAGE), "")
    assert sf.outcome(both) == (0, is_clone_of(clone, PRODUCT) + is_clone_of(clone, PAGE), "")
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [clone], PAGE: [clone]}}


def test_register_d_takes_the_clone_out_and_its_remotes_still_fit(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    clone = clone_of(repo)
    coduck.ok(repo.worktree, "product", "register", PAGE)

    out_of_one = coduck(repo.worktree, "product", "unregister", PAGE)
    after_one = registry(isolated)
    coduck.ok(repo.worktree, "product", "register", PAGE)
    out_of_every = coduck(repo.worktree, "product", "unregister")
    after_every = registry(isolated)
    in_none = coduck(repo.worktree, "product", "unregister")
    shown = coduck(repo.worktree, "review", "show")

    assert sf.outcome(out_of_one) == (0, f"clone {clone} is no longer a clone of product {PAGE} on this machine\n", "")
    assert after_one == {"format": 1, "clones": {PRODUCT: [clone]}}
    assert sf.outcome(out_of_every) == (0, f"clone {clone} is no longer a clone of product {PRODUCT} on this machine\nclone {clone} is no longer a clone of product {PAGE} on this machine\n", "")
    assert after_every == {"format": 1, "clones": {}}
    assert sf.outcome(in_none) == (0, f"clone {clone} is in the registry for no product\n", "")
    assert named_in_show(shown) == name


def test_register_commits_nothing_and_takes_no_r(repo, coduck, isolated, note, tmp_path):
    with_page(isolated)
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    refs = g.refs(store)

    done = [coduck(repo.worktree, *args) for args in (("product", "register"), ("product", "register", PAGE), ("product", "unregister", PAGE), ("product", "unregister"))]
    with_r = coduck(repo.worktree, "product", "register", "-r", name)

    assert [r.status for r in done] == [0] * len(done), [r.err for r in done]
    assert g.refs(store) == refs
    assert (with_r.status, with_r.out, "unrecognized arguments: -r" in with_r.err) == (2, "", True), with_r.err


def test_a_moved_clone_is_found_again_by_its_remotes_with_no_register(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    moved = tmp_path / "moved" / repo.name
    moved.parent.mkdir()
    shutil.move(repo.root, moved)
    g.repair_worktrees(moved)
    clone = git_dir_of(moved)

    shown = coduck(repo.worktree, "review", "show")
    replied = coduck(repo.worktree, "review", "reply", "conversation", note("The checkout moved."))
    view = server.review(name)

    assert named_in_show(shown) == name
    assert f"clone {clone}" in shown.out.split("\n")
    assert sf.outcome(replied) == (0, f"reply: review {name}, thread conversation\n", "")
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [clone]}}
    assert (view["clone"], view["head"]) == ({"path": clone}, head)


def test_what_needs_code_with_no_clone_here_says_where_to_run_it(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.post_all(name, "approve").expect_ok()
    shutil.move(repo.root, tmp_path / "moved")
    lacking = apart(tmp_path, "lacking", sf.T0)
    g.rename_branch(lacking.root, g.BRANCH, "topic")
    store = sf.state_path(isolated)
    before = g.commit_of(store, g.review_ref(name))

    needing = {
        "comment on lines": coduck(lacking.worktree, "review", "comment", "-r", name, "doc.md:1", note("On a line.")),
        "comment on a file": coduck(lacking.worktree, "review", "comment", "-r", name, "notes.txt", note("On the file.")),
        "base": coduck(lacking.worktree, "review", "set", "-r", name, "base", "main"),
        "pull": coduck(lacking.worktree, "review", "pull", "-r", name),
        "head": coduck(lacking.worktree, "review", "head", "-r", name),
        "ready": coduck(lacking.worktree, "review", "ready", "-r", name),
    }
    unchanged = g.commit_of(store, g.review_ref(name))
    needing_none = [
        coduck(lacking.worktree, "review", "reply", "-r", name, "conversation", note("The checkout moved.")),
        coduck(lacking.worktree, "review", "note", "add", "-r", name, note("Waits for the checkout.")),
        coduck(lacking.worktree, "review", "add", "-r", name, "labels", "page"),
        coduck(tmp_path, "review", "text", "-r", name, note(g.DESCRIPTION + "\nIt moved meanwhile.\n")),
        coduck(tmp_path, "review", "done", "-r", name),
    ]

    assert {what: sf.outcome(r) for what, r in needing.items()} == dict.fromkeys(needing, (1, "", f"coduck: {missing(name)}\n"))
    assert unchanged == before
    assert [(r.status, r.err) for r in needing_none] == [(0, "")] * len(needing_none)
    assert registry(isolated) == {"format": 1, "clones": {PRODUCT: [clone_of(repo)]}}


def test_the_new_commands_that_write_no_review_read_no_names(repo, coduck, isolated, note, tmp_path):
    stand_in = gh.stand_in(tmp_path / "gh")
    equal_names = git_config({CLIUSER: "Eva", WEBUSER: "eva"}) | stand_in.env()
    coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    refs = (g.refs(repo.root), g.refs(store))
    worktrees = g.worktrees(repo.root)

    reading = {
        "worktree": coduck(repo.root, "worktree", "add", str(tmp_path / "made-here"), "-b", "made-here", env=equal_names),
        "clone": coduck(tmp_path, "clone", str(repo.root), str(tmp_path / "cloned-here"), env=equal_names),
        "pr": coduck(repo.root, "gh", "pr", "checkout", "7", env=equal_names),
        "head": coduck(repo.worktree, "review", "head", env=equal_names),
        "register": coduck(repo.worktree, "product", "register", env=equal_names),
    }
    not_reading = {" ".join(command): coduck(tmp_path, *command, env=equal_names) for command in (("review", "list"), ("state", "remote", "show"), ("state", "list"))}
    joined = g.init_bare(tmp_path / "remotes" / "joined.git")
    g.git(store, "push", "-q", str(joined), "refs/heads/main")
    not_reading["join"] = coduck(tmp_path, "state", "join", "team", joined, env=equal_names)

    assert {command: (r.status, r.out, CLIUSER in r.err) for command, r in reading.items()} == dict.fromkeys(reading, (1, "", True)), {c: r.err for c, r in reading.items()}
    assert ((tmp_path / "made-here").exists(), (tmp_path / "cloned-here").exists(), stand_in.starts()) == (False, False, [])
    assert ((g.refs(repo.root), g.refs(store)), g.worktrees(repo.root)) == (refs, worktrees)
    assert {command: r.status for command, r in not_reading.items()} == dict.fromkeys(not_reading, 0), {c: r.err for c, r in not_reading.items()}
