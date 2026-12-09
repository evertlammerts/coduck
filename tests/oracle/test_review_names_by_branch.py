"""Rules 340 to 348, on the tables of `tests/namecases.py` and on reviews opened in the repos of the tests: a review is
named by its product, its branch as git holds it and its round, the first round never written with its number; a text
is a name by the rule of a product, a round from 2 and git's rules for a branch, or as a name of before; the ref of a
name keeps the branch's components, each @ doubled, under a last component of @ and the round, so that no ref is the
folder of another; reviews of before and reviews by branch are listed side by side; a new review of a branch takes one
more than the highest round among the names by branch of its product and branch, and none while a review of the two is
open; a review named by its product keeps it; a short form names the newest round of a branch, or a round of it, in
the one product that has it, and a name of before by its id or its words as before; a name is one segment of an
address, and an item of a list as it is; and an open whose ref git cannot write is refused with git's words."""

import tempfile
from pathlib import Path
from urllib.parse import quote

import gitfixtures as g
import namecases as cases
import statefixtures as sf

PRODUCT = "1-coduck"
PAGE = "2-the-page"
ON_THE_PAGE = {f"products/{PAGE}.md": sf.product("The page")}
OLD = "12-fix-the-parser"
SECOND = "# Add an unrelated file\n"


def names():
    return sf.coduck_module("names")


def by_branch(branches: list[str], round: int) -> list[tuple[str, str, str, int]]:
    """The name of each branch of the product of the tests at the round, with its product, branch and round."""
    return [(f"{PRODUCT}:{branch}" + ("" if round == 1 else f":{round}"), PRODUCT, branch, round) for branch in branches]


ALL_NAMES = cases.NAMES + by_branch(cases.TAKEN, 1) + by_branch(cases.TAKEN, 2)


def test_a_name_is_the_product_the_branch_and_a_round_after_the_first():
    module = names()

    assert [module.name_for(product, branch, round) for _, product, branch, round in ALL_NAMES] == [name for name, *_ in ALL_NAMES]


def test_every_name_reads_back_as_its_product_branch_and_round():
    module = names()

    assert {name: module.parts(name) for name, *_ in ALL_NAMES} == {name: (product, branch, round) for name, product, branch, round in ALL_NAMES}
    assert {name: module.parts(name) for name in cases.OLD_NAMES} == dict.fromkeys(cases.OLD_NAMES)


def test_the_first_round_is_never_written_with_its_number():
    module = names()
    firsts = [(product, branch) for _, product, branch, _ in ALL_NAMES]
    numbered = [f"{product}:{branch}:1" for product, branch in firsts]

    assert [module.name_for(product, branch, 1) for product, branch in firsts] == [f"{product}:{branch}" for product, branch in firsts]
    assert {text: (module.is_review_name(text), module.parts(text)) for text in numbered} == dict.fromkeys(numbered, (False, None))
    assert [module.name_of(module.ref_of(f"{product}:{branch}")) for product, branch in firsts] == [f"{product}:{branch}" for product, branch in firsts]


def test_a_text_is_a_name_by_the_rules_of_a_product_a_round_and_git_for_the_branch():
    module = names()
    refused = [branch for branch in cases.REFUSED if ":" not in branch]
    no_names = cases.NO_NAMES + [name for name, *_ in by_branch(refused, 1) + by_branch(refused, 2)]

    assert {branch: module.is_branch(branch) for branch in cases.TAKEN} == dict.fromkeys(cases.TAKEN, True)
    assert {branch: module.is_branch(branch) for branch in cases.REFUSED} == dict.fromkeys(cases.REFUSED, False)
    assert [name for name in [name for name, *_ in ALL_NAMES] + cases.OLD_NAMES if not module.is_review_name(name)] == []
    assert [text for text in no_names if module.is_review_name(text)] == []
    assert {text: module.parts(text) for text in no_names} == dict.fromkeys(no_names)


def test_the_ref_of_a_name_and_the_name_of_a_ref_map_to_each_other():
    module = names()

    assert {name: module.ref_of(name) for name, _ in cases.REFS} == dict(cases.REFS)
    assert {ref: module.name_of(ref) for _, ref in cases.REFS} == {ref: name for name, ref in cases.REFS}
    assert [name for name, *_ in ALL_NAMES if module.name_of(module.ref_of(name)) != name] == []
    assert [name for name, _, _, round in ALL_NAMES if not module.ref_of(name).startswith(cases.PREFIX) or not module.ref_of(name).endswith(f"/@{round}")] == []


def test_branches_that_start_each_other_all_have_refs(tmp_path):
    module = names()
    made = [module.name_for(PRODUCT, branch, round) for branch, round in cases.SIDE_BY_SIDE]

    # The refs hold a commit that is no review, which the check of every test's repos refuses, so it never sees them.
    with tempfile.TemporaryDirectory(dir=tmp_path) as folder:
        store = g.init_bare(Path(folder) / "throwaway.git")
        commit = g.lone_commit(store, "Stand in for a review")
        updates = {name: g.git_run(store, "update-ref", module.ref_of(name), commit, "") for name in made}
        listed = g.refs(store, cases.PREFIX)

    assert {name: proc.stderr.strip() for name, proc in updates.items() if proc.returncode != 0} == {}
    assert {module.name_of(ref): tip for ref, tip in listed.items()} == dict.fromkeys(made, commit)


def test_a_ref_no_name_maps_to_is_a_review_this_version_cannot_read():
    module = names()

    assert {ref: module.name_of(ref) for ref in cases.REFS_OF_NO_NAME} == dict.fromkeys(cases.REFS_OF_NO_NAME)
    assert [ref for ref in cases.REFS_OF_NO_NAME if module.is_review_name(ref)] == []


def test_the_first_review_of_a_branch_is_named_without_a_number_and_the_next_with_2():
    module = names()
    opened: list[str] = []
    for _ in range(3):
        opened.append(module.name_for(PRODUCT, "feature/x", module.next_round(opened, PRODUCT, "feature/x")))

    assert opened == [f"{PRODUCT}:feature/x", f"{PRODUCT}:feature/x:2", f"{PRODUCT}:feature/x:3"]


def test_rounds_count_only_names_by_branch():
    module = names()

    assert [module.next_round(listed, product, branch) for listed, product, branch, _ in cases.ROUNDS] == [round for *_, round in cases.ROUNDS]


def open_review(coduck, worktree: Path, note, description: str = g.DESCRIPTION, *options: str) -> str:
    return coduck.opened(coduck.ok(worktree, "review", "new", *options, note(description)))


def second_review(repo: g.Repo, coduck, note, branch: str = "second") -> str:
    """The review of a branch of the repo of its own, opened in its own worktree."""
    return open_review(coduck, g.branch_worktree(repo, branch, {"extra.txt": "extra\n"}, "Add an unrelated file"), note, SECOND)


def named_in_show(result) -> str:
    """The name show prints at the start of its second line, before the product."""
    assert result.status == 0, result.err
    line = result.out.split("\n")[1]
    assert ", product " in line, line
    return line.split(", product ", 1)[0]


def looked_up(server, given: str):
    return server.get(f"/api/names/reviews/{quote(given, safe='')}")


def test_old_names_and_names_by_branch_are_listed_side_by_side(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    old = g.named_before(store, second_review(repo, coduck, note), OLD)
    name = open_review(coduck, repo.worktree, note)
    tip = g.commit_of(store, g.review_ref(name))
    unread = f"{cases.PREFIX}{PRODUCT}/a"
    g.git(store, "update-ref", unread, tip, "")

    # The ref no name maps to goes before the test ends, whatever it found, since the check of every test's refs reads it.
    try:
        listing = server.reviews()["reviews"]
        listed = coduck(tmp_path, "review", "list")
        problems = coduck(tmp_path, "state", "problems")
        kept = sf.coduck_module("state").reviews_of(store)
        viewed = [server.review(n)["name"] for n in (old, name)]
    finally:
        g.git(store, "update-ref", "-d", unread)

    assert (old, name, g.review_ref(old), g.review_ref(name)) == (OLD, f"{PRODUCT}:{g.BRANCH}", f"refs/coduck/reviews/{OLD}", f"{cases.PREFIX}{PRODUCT}/{g.BRANCH}/@1")
    assert kept == {OLD: g.commit_of(store, g.review_ref(OLD)), name: tip, unread: tip}
    assert {entry["name"]: "refused" in entry for entry in listing} == {OLD: False, name: False, unread: True}
    assert viewed == [OLD, name]
    assert listed.status == 0, listed.err
    rows = listed.out.splitlines()
    assert sorted(row.split("  ", 1)[0] for row in rows if not row.startswith(f"{unread}: ")) == sorted([OLD, name])
    assert len([row for row in rows if row.startswith(f"{unread}: ")]) == 1
    assert problems.status == 1
    assert len([line for line in problems.out.splitlines() if line.startswith(f"{unread}: ")]) == 1


def test_an_old_review_named_like_a_product_and_that_products_reviews_live_together(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    old = g.named_before(store, second_review(repo, coduck, note), PRODUCT)
    name = open_review(coduck, repo.worktree, note)

    replied = [coduck(tmp_path, "review", "reply", "-r", given, "conversation", note(f"To {given}.")) for given in (old, name)]

    assert (old, g.review_ref(old), g.review_ref(name)) == (PRODUCT, f"refs/coduck/reviews/{PRODUCT}", f"{cases.PREFIX}{PRODUCT}/{g.BRANCH}/@1")
    assert sorted(g.stored(store)) == sorted([old, name])
    assert [sf.outcome(r) for r in replied] == [(0, f"reply: review {n}, thread conversation\n", "") for n in (old, name)]
    assert [g.read_review(store, n).messages("conversation") for n in (old, name)] == [[f"To {old}."], [f"To {name}."]]
    assert [named_in_show(coduck(tmp_path, "review", "show", "-r", n)) for n in (old, name)] == [old, name]
    assert {entry["name"] for entry in server.reviews()["reviews"]} == {old, name}
    assert [(server.review(n)["name"], server.review(n)["review"]["branch"]) for n in (old, name)] == [(old, "second"), (name, g.BRANCH)]


def test_a_branch_with_an_open_review_takes_no_other(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, ON_THE_PAGE)
    name = open_review(coduck, repo.worktree, note)
    old = g.named_before(store, second_review(repo, coduck, note))
    second = repo.root.parent / f"{repo.name}-second"
    twin = g.make_repo(tmp_path / "twins", "twin")
    before = g.refs(store)

    again = coduck(repo.worktree, "review", "new", note("# Edit the guide once more\n"))
    in_the_twin = coduck(twin.worktree, "review", "new", note("# The twin's own change\n"))
    of_the_old = coduck(second, "review", "new", note(SECOND))
    held = g.refs(store)
    for_the_page = coduck(twin.worktree, "review", "new", "-p", PAGE, note("# The twin's own change\n"))
    server.done(name).expect_ok()
    server.done(old).expect_ok()
    next_round = coduck(repo.worktree, "review", "new", note("# Edit the guide once more\n"))
    first_by_branch = coduck(second, "review", "new", note(SECOND))

    assert [sf.outcome(r) for r in (again, in_the_twin)] == [(1, "", f"coduck: branch {g.BRANCH} has an open review already: review {name}\n")] * 2
    assert sf.outcome(of_the_old) == (1, "", f"coduck: branch second has an open review already: review {old}\n")
    assert held == before
    # Rounds count only the names by branch, so the branch of the review of before takes its first round.
    assert [coduck.opened(r) for r in (for_the_page, next_round, first_by_branch)] == [f"{PAGE}:{g.BRANCH}", f"{PRODUCT}:{g.BRANCH}:2", f"{PRODUCT}:second"]


def test_a_review_named_by_its_product_refuses_another_product(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, ON_THE_PAGE)
    name = open_review(coduck, repo.worktree, note)
    old = g.named_before(store, second_review(repo, coduck, note))
    before = g.refs(store)
    refusal = f"review {name} is named by its product, which it keeps; open a review of the branch for the other product"

    by_command = coduck(tmp_path, "review", "set", "-r", name, "product", PAGE)
    by_the_page = server.product(name, PAGE)
    kept = g.refs(store)
    of_the_old = coduck(tmp_path, "review", "set", "-r", old, "product", "the-page")
    back = server.product(old, PRODUCT)

    assert sf.outcome(by_command) == (1, "", f"coduck: {refusal}\n")
    assert (by_the_page.status, by_the_page.json["error"]) == (409, refusal)
    assert kept == before
    assert (g.read_review(store, name).review["product"], server.review(name)["product"]["name"]) == (PRODUCT, PRODUCT)
    assert sf.outcome(of_the_old) == (0, f"product of review {old}: {PAGE}\n", "")
    assert back.status == 200, back.body
    assert [e["to"] for e in g.read_review(store, old).threads["conversation"] if e["type"] == "product"] == [PAGE, PRODUCT]


def test_a_review_is_found_by_its_branch_and_by_its_branch_and_round(repo, coduck, server, isolated, note, tmp_path):
    first = open_review(coduck, repo.worktree, note)
    server.done(first).expect_ok()
    second = open_review(coduck, repo.worktree, note, "# Edit the guide once more\n")
    slashed = second_review(repo, coduck, note, "fix/null-arrays")
    forms = {
        f"{PRODUCT}:{g.BRANCH}": first,
        f"{PRODUCT}:{g.BRANCH}:1": first,
        f"{PRODUCT}:{g.BRANCH}:2": second,
        g.BRANCH: second,
        f"{g.BRANCH}:1": first,
        f"{g.BRANCH}:2": second,
        "fix/null-arrays": slashed,
        "fix/null-arrays:1": slashed,
    }

    shown = {given: named_in_show(coduck(tmp_path, "review", "show", "-r", given)) for given in forms}
    routed = {given: looked_up(server, given) for given in forms}
    absent = [f"{g.BRANCH}:3", f"{PRODUCT}:{g.BRANCH}:3", "fix", "null-arrays", "1"]
    nothing = {given: coduck(tmp_path, "review", "show", "-r", given) for given in absent}

    assert (first, second, slashed) == (f"{PRODUCT}:{g.BRANCH}", f"{PRODUCT}:{g.BRANCH}:2", f"{PRODUCT}:fix/null-arrays")
    assert shown == forms
    assert {given: (found.status, found.json) for given, found in routed.items()} == {given: (200, {"name": name}) for given, name in forms.items()}
    assert {given: (r.status, r.out) for given, r in nothing.items()} == dict.fromkeys(absent, (1, ""))
    assert {given: looked_up(server, given).status for given in absent} == dict.fromkeys(absent, 404)


def test_a_branch_of_two_products_is_refused_with_both_names(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, ON_THE_PAGE)
    ours = open_review(coduck, repo.worktree, note)
    twin = g.make_repo(tmp_path / "twins", "twin")
    theirs = open_review(coduck, twin.worktree, note, "# The twin's own change\n", "-p", PAGE)
    before = g.refs(store)

    commands = [coduck(tmp_path, "review", "show", "-r", g.BRANCH), coduck(tmp_path, "review", "reply", "-r", f"{g.BRANCH}:1", "conversation", note("To which one?"))]
    found = [looked_up(server, given) for given in (g.BRANCH, f"{g.BRANCH}:1")]
    in_full = [named_in_show(coduck(tmp_path, "review", "show", "-r", n)) for n in (ours, theirs)]

    assert (ours, theirs) == (f"{PRODUCT}:{g.BRANCH}", f"{PAGE}:{g.BRANCH}")
    assert [(r.status, r.out) for r in commands] == [(1, "")] * 2
    assert [(ours in r.err, theirs in r.err) for r in commands] == [(True, True)] * 2
    assert [(f.status, sorted(f.json["names"]), ours in f.json["error"], theirs in f.json["error"]) for f in found] == [(409, sorted([ours, theirs]), True, True)] * 2
    assert g.refs(store) == before
    assert in_full == [ours, theirs]


def test_a_short_form_of_an_old_name_still_finds_it(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    old = g.named_before(store, second_review(repo, coduck, note, "fix-the-parser"), OLD)
    server.done(old).expect_ok()
    older = g.named_before(store, open_review(coduck, repo.worktree, note), "coduck4-move-the-tree")
    by_branch = open_review(coduck, repo.root.parent / f"{repo.name}-fix-the-parser", note, "# Fix the parser again\n")
    # The words of the review of before are also the name of the branch, and a name of before is found first.
    forms = {OLD: OLD, "12": OLD, "fix-the-parser": OLD, "coduck4": older, "move-the-tree": older, "fix-the-parser:1": by_branch, by_branch: by_branch}

    shown = {given: named_in_show(coduck(tmp_path, "review", "show", "-r", given)) for given in forms}
    routed = {given: looked_up(server, given) for given in forms}
    no_id = coduck(tmp_path, "review", "show", "-r", "1")

    assert by_branch == f"{PRODUCT}:fix-the-parser"
    assert shown == forms
    assert {given: (found.status, found.json) for given, found in routed.items()} == {given: (200, {"name": name}) for given, name in forms.items()}
    # A name by branch has no id: its product's id names nothing of it.
    assert ((no_id.status, no_id.out), looked_up(server, "1").status) == ((1, ""), 404)


def test_a_name_with_a_slash_is_one_segment_of_an_address(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name = second_review(repo, coduck, note, "fix/null-arrays")
    segment = name.replace("/", "%2F")

    view = server.get(f"/api/reviews/{segment}")
    encoded = server.get(f"/api/reviews/{quote(name, safe='')}")
    version = server.get(f"/api/reviews/{segment}/version")
    replied = server.post(f"/api/reviews/{segment}/actions", {"mode": "direct", "kind": "reply", "thread": "conversation", "body": "Seen."})
    split = [server.get(f"/api/reviews/{name}"), server.get(f"/api/reviews/{name}/version")]
    pages = [server.get(f"/reviews/{segment}"), server.get(f"/reviews/{segment}/thread/conversation")]

    assert name == f"{PRODUCT}:fix/null-arrays"
    assert (view.status, view.json["name"], encoded.status, encoded.json["name"]) == (200, name, 200, name)
    assert (version.status, version.json["version"]) == (200, view.json["version"])
    assert replied.status == 200, replied.body
    assert g.read_review(store, name).messages("conversation") == ["Seen."]
    assert [answer.status for answer in split] == [404, 404]
    assert [(answer.status, answer.headers["Content-Type"].startswith("text/html")) for answer in pages] == [(200, True)] * 2


def test_a_star_and_a_reviews_list_keep_a_name_as_it_is(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {"issues/1-height.md": sf.issue("Height", state="todo"), "projects/1-split.md": sf.project("Split")})
    worktree = g.branch_worktree(repo, "fix/null-arrays", {"extra.txt": "extra\n"}, "Fix the null arrays")
    name = open_review(coduck, worktree, note, "# Fix the null arrays\n", "-c", "height")
    first = open_review(coduck, repo.worktree, note)

    added = coduck(tmp_path, "project", "add", "split", "reviews", "fix/null-arrays", first)
    starred = server.put(f"/api/pins/stars/reviews/{quote(name, safe='')}", {})

    assert sf.outcome(added) == (0, f"reviews of project 1-split: {name}, {first}\n", "")
    assert sf.file_at(store, "issues/1-height.md") == sf.issue("Height", state="todo", reviews=[name])
    assert sf.file_at(store, "projects/1-split.md") == sf.project("Split", reviews=[name, first])
    assert server.review(name)["partOf"] == {"issues": ["1-height"], "projects": ["1-split"]}
    assert (starred.status, starred.json["stars"]) == (200, {"issues": [], "reviews": [name]})
    assert server.get("/api/pins/stars").json == {"stars": {"issues": [], "reviews": [name]}}


def test_an_open_git_cannot_make_a_ref_for_is_refused_with_gits_words(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    # A component of 255 bytes is the longest a file system names, and the @ that the ref doubles makes it one more.
    branch = "a" * 254 + "@/b"
    worktree = g.add_worktree(repo.root, tmp_path / "long", branch, g.BRANCH)
    before = g.refs(store)

    made = coduck(worktree, "review", "new", note(SECOND))

    assert (made.status, made.out) == (1, "")
    assert made.err.startswith("coduck: ")
    assert f"cannot lock ref '{g.review_ref(f'{PRODUCT}:{branch}')}'" in made.err
    assert g.refs(store) == before
