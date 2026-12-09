"""Where the remote of the state repository and the reviews kept there meet: one comparison of an origin with a URL,
for the product a clone's remotes give a review and for the guard of the remote, rules 112 and 118; the review refs
pushed with main and the comments, rule 112; and a review's threads listed in the order they were opened."""

from __future__ import annotations

import pytest

import gitfixtures as g
import remotefixtures as rf
import statefixtures as sf
from coduck import common, issues, review
from conftest import AGENT, PRODUCT, REVIEWER

AUTHOR = common.Writer(AGENT, common.AGENT)
EVA = common.Writer(REVIEWER, common.REVIEWER)
MAIN = "refs/heads/main"
ORIGIN = "https://example.test/ada/coduck"

# url, origin, whether they name one repository: the forms of the remote's guard and of the products a clone's
# remotes fit, compared by one rule.
HOSTED = [
    ("the host in another case", "https://EXAMPLE.test/ada/coduck", True),
    ("the owner and the repository in another case", "https://example.test/Ada/CoDuck", True),
    ("a closing .git", f"{ORIGIN}.git", True),
    ("a closing slash", f"{ORIGIN}/", True),
    ("a user name", "https://git@example.test/ada/coduck", True),
    ("a user name and a password", "https://ada:not-a-real-token@example.test/ada/coduck.git", True),
    ("the ssh short form", "git@example.test:ada/coduck.git", True),
    ("the ssh short form with a path from the root", "git@example.test:/ada/coduck.git", True),
    ("an ssh address with a port", "ssh://git@example.test:2222/ada/coduck/", True),
    ("another repository of the owner", "https://example.test/ada/coduck-state", False),
    ("another host", "https://other.example.test/ada/coduck", False),
    ("a name of the ssh configuration", "git@example-test-bot:ada/coduck.git", False),
    ("a path of this machine that reads like the address", "/example.test/ada/coduck", False),
]


@pytest.mark.parametrize(("url", "same"), [pytest.param(url, same, id=case) for case, url, same in HOSTED])
def test_an_address_of_a_host_names_the_origin_by_host_and_path_in_any_case(url, same):
    assert issues.one_repository(url, ORIGIN) is same
    assert issues.one_repository(ORIGIN, url) is same


def test_an_address_without_a_host_or_a_path_names_no_repository():
    assert [issues.origin_key(url) for url in ("https://example.test/", "https:///ada/coduck", "::coduck")] == [None] * 3
    assert not issues.one_repository("https://example.test/", "https://example.test")


def test_a_path_of_this_machine_names_the_repository_it_resolves_to(tmp_path):
    tool = g.init_bare(tmp_path / "origins" / "tool.git")
    other = g.init_bare(tmp_path / "origins" / "other.git")
    link = tmp_path / "tool-link"
    link.symlink_to(tool)
    forms = [str(tool), f"{tool}/", f"{tmp_path}/origins/tool", f"file://{tool}", str(link)]

    assert [issues.one_repository(form, str(tool)) for form in forms] == [True] * len(forms)
    assert not issues.one_repository(str(other), str(tool))
    assert not issues.one_repository(f"https://example.test{tool}", str(tool))


def test_a_clones_remotes_fit_a_product_by_the_same_comparison(tmp_path):
    tool = g.init_bare(tmp_path / "origins" / "tool.git")
    link = tmp_path / "tool-link"
    link.symlink_to(tool)
    cat = sf.catalog({"products/1-the-tool.md": sf.product("The tool", origin="https://example.test/tool"), "products/2-local.md": sf.product("A local tool", origin=str(tool))})
    remotes = [("origin", "https://example.test/Tool"), ("upstream", "ssh://git@example.test:22/tool/"), ("mine", str(link)), ("other", "https://example.test/tools")]

    assert issues.products_for(cat, remotes) == [("1-the-tool", "origin", "https://example.test/Tool"), ("1-the-tool", "upstream", "ssh://example.test:22/tool/"), ("2-local", "mine", str(link))]


def opened_many(repo, count: int) -> list[str]:
    """Opens a review of each of count new branches at the branch of the repo, as a migration brings many in at once."""
    clone = repo.git_dir.resolve()
    names = []
    for n in range(count):
        g.git(repo.root, "branch", f"many-{n}", g.BRANCH)
        names.append(review.open_review(clone, f"many-{n}", "main", g.DESCRIPTION, AUTHOR, PRODUCT))
    return names


def test_the_server_pushes_the_review_refs_beside_main_all_of_them_at_once(repo, isolated, start_server):
    store, remote = sf.state_path(isolated), sf.seeded_remote(isolated)
    names = opened_many(repo, 39)
    pushed = g.refs(store, MAIN) | g.refs(store, g.STORED)
    assert len(pushed) == 40
    assert rf.refs_of(remote) == {}

    server = start_server(argv=rf.quick(soon=1))
    rf.until(lambda: rf.refs_of(remote) == pushed, timeout=rf.SLACK, what="the first push of the reviews")
    tid = server.new_thread(names[0], path="doc.md", side="new", lines=None, commit=g.head(repo.worktree), body="On the guide.")

    rf.until(lambda: rf.refs_of(remote) == g.refs(store, MAIN) | g.refs(store, g.STORED), timeout=rf.SLACK, what="the push of the thread")
    assert rf.refs_of(remote)[g.review_ref(names[0])] != pushed[g.review_ref(names[0])]
    assert tid in {t["id"] for t in server.review(names[0])["threads"]}
    assert rf.view(server)["last"]["ok"] is True


def test_the_test_of_a_new_remote_pushes_the_review_refs(repo, coduck, note, isolated, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store, remote = sf.state_path(isolated), rf.bare(tmp_path)

    coduck.ok(tmp_path, "state", "remote", "set", remote)

    assert rf.refs_of(remote) == g.refs(store, MAIN) | g.refs(store, g.STORED)
    assert g.review_ref(name) in rf.refs_of(remote)


def test_threads_are_listed_in_the_order_they_were_opened(repo, isolated, monkeypatch):
    clone = repo.git_dir.resolve()
    name = review.open_review(clone, g.BRANCH, "main", g.DESCRIPTION, AUTHOR, PRODUCT)
    place = review.place_of(name)
    head = g.head(repo.worktree)
    # The first two threads take ids in the other order than they are opened in; every other id, a message's among
    # them (rule 358), is random.
    first = iter(["ffffffff", None, None, "00000000"])
    fresh = review.fresh_id
    monkeypatch.setattr(review, "fresh_id", lambda taken: next(first, None) or fresh(taken))

    def thread(lines: tuple[int, int] | None) -> dict:
        at = {} if lines is None else {"startLine": lines[0], "endLine": lines[1]}
        return review.action_of({"kind": "thread", "anchor": {"path": "doc.md", "side": "new", "commit": head} | at, "body": "Look here."})

    review.act(place, EVA, "thread", thread(None))
    review.act(place, AUTHOR, "reply", review.action_of({"kind": "reply", "thread": review.CONVERSATION, "body": "Asked in the conversation."}))
    review.act(place, EVA, "thread", thread((1, 1)))
    review.add_draft(place, EVA, thread((2, 2)))
    review.add_draft(place, EVA, thread(None))
    review.post_all(place, EVA, "comment", None)
    posted = sorted(set(review.load(place).threads()) - {"ffffffff", review.CONVERSATION, "00000000"})
    opened = ["ffffffff", review.CONVERSATION, "00000000", *posted]

    assert len(posted) == 2
    assert [t["id"] for t in review.state_view(place, review.load(place))["threads"]] == opened
    assert [t["id"] for t in review.review_view(name)["threads"]] == opened


def test_show_prints_the_threads_in_the_order_they_were_opened(repo, coduck, note, server):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    made = [server.new_thread(name, path="doc.md", side="new", lines=lines, commit=head, body=f"Thread {n}.") for n, lines in enumerate([None, (1, 1), None, (2, 2)])]

    shown = coduck.ok(repo.worktree, "review", "show").out
    headings = [line.split(" ")[1] for line in shown.split("\n") if line.startswith("thread ")]

    assert headings == made
