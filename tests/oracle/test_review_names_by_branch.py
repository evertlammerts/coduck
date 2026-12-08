"""Rules 340 to 342 and 344, on the tables of `tests/namecases.py`: a review is named by its product, its branch as git
holds it and its round, the first round never written with its number; a text is a name by the rule of a product, a
round from 2 and git's rules for a branch, or as a name of before; the ref of a name keeps the branch's components,
each @ doubled, under a last component of @ and the round, so that no ref is the folder of another; and a new review
of a branch takes one more than the highest round among the names by branch of its product and branch."""

import tempfile
from pathlib import Path

import gitfixtures as g
import namecases as cases
import statefixtures as sf

PRODUCT = "1-coduck"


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
