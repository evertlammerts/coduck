"""Rule 118: a review's product is found at opening from the clone's remotes by format.md section 9, else named with
-p, else the open is refused; the record keeps how it was found; coduck product and the page change it with an event
product, which is news for no one and ends nothing; a product whose file is gone shows as no such product."""

import json
import re
import shlex

import pytest

import gitfixtures as g
import migrationcases as mc
import statefixtures as sf
from conftest import AGENT, PRODUCT, REVIEWER

NAME = "1-coduck:feature"
PAGE = "2-the-page"


def no_product(remotes: list[tuple[str, str]], folder: str) -> str:
    """Rule 435: how an open refuses a clone that fits no product, with the command that makes one from its remote
    origin, else its first remote, titled by the URL's last segment, or for a clone with no remote, by its folder."""
    if not remotes:
        return f"no product fits this clone: it has no remote, and no product was named for it on this machine; name the product with -p once (coduck product list lists them), or make one with: coduck product new -t {shlex.quote(folder)}, and name it with -p"
    url = dict(remotes).get("origin", remotes[0][1])
    title = re.split("[/:]", url.rstrip("/").removesuffix("/.git").removesuffix(".git"))[-1]
    return f"no product fits this clone: no product has an origin that is a remote of it, and none was named for it on this machine; name the product with -p once (coduck product list lists them), or make one from this clone with: coduck product new -o {url} -t {shlex.quote(title)}"


def with_remotes(repo, remotes: list[tuple[str, str]]) -> None:
    """Gives the repo exactly these remotes, by name and URL."""
    g.forget_setting(repo.root, "remote.origin.url")
    for remote, url in remotes:
        g.git(repo.root, "config", f"remote.{remote}.url", url)


def seeded(isolated, origins: dict[str, str | None]) -> None:
    sf.seed(isolated, {f"products/{name}.md": sf.product(name.split("-", 1)[1].replace("-", " ").capitalize(), origin=origin) for name, origin in origins.items()})


def test_open_finds_the_product_from_a_remote(repo, coduck, server, isolated, note):
    made = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))

    assert sf.outcome(made) == (0, f"opened review {NAME} of {g.BRANCH} for product {PRODUCT}\n", "")
    record = g.read_review(sf.state_path(isolated), NAME).review
    assert (record["product"], record["found"]) == (PRODUCT, {"url": g.ORIGIN})
    assert server.review(NAME)["product"] == {"name": PRODUCT, "title": "CoDuck"}
    assert server.entry(NAME)["product"] == {"name": PRODUCT, "title": "CoDuck"}
    assert coduck.ok(repo.worktree, "review", "show").out.split("\n")[1].startswith(f"{NAME}, product {PRODUCT} (CoDuck), opened by {AGENT} at ")


ONE_FITS = [pytest.param(*case[1:], id=case[0]) for case in mc.PRODUCTS if len(case[3]) == 1]
NONE_OR_TWO = [pytest.param(*case[1:], id=case[0]) for case in mc.PRODUCTS if len(case[3]) != 1]


@pytest.mark.parametrize(("remotes", "origins", "fits"), ONE_FITS)
def test_https_origin_and_ssh_remote_fit(repo, coduck, isolated, note, remotes, origins, fits):
    seeded(isolated, origins)
    with_remotes(repo, remotes)
    ((product, _, url),) = fits

    made = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))

    assert sf.outcome(made) == (0, f"opened review {product}:{g.BRANCH} of {g.BRANCH} for product {product}\n", "")
    record = g.read_review(sf.state_path(isolated), f"{product}:{g.BRANCH}").review
    assert (record["product"], record["found"]) == (product, {"url": url})


@pytest.mark.parametrize(("remotes", "origins", "fits"), NONE_OR_TWO)
def test_none_or_two_fitting_ask_for_p(repo, coduck, isolated, note, remotes, origins, fits):
    seeded(isolated, origins)
    with_remotes(repo, remotes)
    store = sf.state_path(isolated)
    before = g.refs(store)
    refused = no_product(remotes, repo.root.name) if not fits else f"{fits[0][0]} and {fits[1][0]} both have an origin that is a remote of this clone; name the product with -p"
    name = f"{next(iter(origins))}:{g.BRANCH}"

    made = coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))
    named = coduck(repo.worktree, "review", "new", "-p", next(iter(origins)), note(g.DESCRIPTION))

    assert sf.outcome(made) == (1, "", f"coduck: {refused}\n")
    assert sf.outcome(named) == (0, f"opened review {name} of {g.BRANCH} for product {next(iter(origins))}\n", "")
    assert set(g.refs(store)) == set(before) | {g.review_ref(name)}
    assert "found" not in g.read_review(store, name).review


def test_p_names_the_product_in_full_by_id_or_words(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {f"products/{PAGE}.md": sf.product("The page"), "products/3-another-page.md": sf.product("Another page")})
    given = [("in full", PAGE), ("by its id", "2"), ("by its words", "the-page"), ("where a remote fits another product", "the-page")]
    with_remotes(repo, [("origin", "https://example.test/elsewhere")])
    recorded = {}
    for how, value in given:
        if how == "where a remote fits another product":
            with_remotes(repo, [("origin", g.ORIGIN)])
        name = coduck.opened(coduck(repo.worktree, "review", "new", "-p", value, note(g.DESCRIPTION)))
        recorded[how] = g.read_review(store, name).review
        server.done(name).expect_ok()
    sf.hand_commit(store, {"products/4-the-page.md": sf.product("The page again")}, when=sf.T2)
    before = g.refs(store)
    unknown = coduck(repo.worktree, "review", "new", "-p", "9", note(g.DESCRIPTION))
    several = coduck(repo.worktree, "review", "new", "-p", "the-page", note(g.DESCRIPTION))

    assert {how: (r["product"], "found" in r) for how, r in recorded.items()} == {how: (PAGE, False) for how, _ in given}
    assert sf.outcome(unknown) == (1, "", "coduck: there is no product 9\n")
    assert sf.outcome(several) == (1, "", "coduck: the-page is the words of 2-the-page and 4-the-page; name the product in full\n")
    assert g.refs(store) == before


def test_product_changes_it_with_an_event_and_wakes_no_wait(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {f"products/{PAGE}.md": sf.product("The page", labels=["page"])})
    # Named before 1.5.0, so that the review changes its product as every review of before does, rule 345.
    name = g.named_before(store, coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION))))
    server.post_all(name, "approve", "Fine.").expect_ok()
    version = coduck.version(repo.worktree)
    news_before = server.get(f"/api/reviews/{name}/news?seenVersion={version}").json
    g.wait_past(g.committer_time(store, g.review_ref(name)))
    active = server.entry(name)["activity"]

    by_the_agent = coduck(tmp_path, "review", "set", "-r", name, "product", "the-page")
    by_the_reviewer = server.product(name, PRODUCT)
    unknown = server.product(name, "9-nothing")
    short = server.product(name, "2")
    waited = coduck(repo.worktree, "review", "wait", "-s", version, "-t", "2")
    record = g.read_review(store, name)
    events = [e for e in record.threads["conversation"] if e["type"] == "product"]

    assert sf.outcome(by_the_agent) == (0, f"product of review {name}: {PAGE}\n", "")
    assert (by_the_reviewer.status, by_the_reviewer.json) == (200, {"version": g.version_of(store, g.review_ref(name)), "product": PRODUCT})
    assert unknown.status == 404
    assert short.status == 404
    assert [{k: v for k, v in e.items() if k != "at"} for e in events] == [
        {"type": "product", "author": AGENT, "role": "agent", "from": PRODUCT, "to": PAGE},
        {"type": "product", "author": REVIEWER, "role": "reviewer", "from": PAGE, "to": PRODUCT},
    ]
    assert [g.commit_info(store, sha).message.split("\n")[0] for sha in g.history(store, g.review_ref(name))[:2]] == [f"product by {REVIEWER}", f"product by {AGENT}"]
    assert (record.review["product"], record.review["found"]) == (PRODUCT, {"url": g.ORIGIN})
    assert waited.status == 1, waited.out
    assert server.get(f"/api/reviews/{name}/news?seenVersion={version}").json == news_before
    entry = server.entry(name)
    assert (entry["status"], entry["new"]) == ("approved", [])
    assert entry["activity"] > active
    shown = coduck.ok(repo.worktree, "review", "show").out.split("\n")
    assert f"  {AGENT} changed the product from {PRODUCT} to {PAGE} at {events[0]['at']}" in shown


def test_a_product_that_is_gone_shows_as_no_such_product(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {f"products/{PAGE}.md": sf.product("The page")})
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-p", PAGE, note(g.DESCRIPTION)))
    sf.hand_commit(store, {f"products/{PAGE}.md": None}, message="Take the page away by hand\n", when=sf.T2)

    view = server.review(name)
    entry = server.entry(name)
    shown = coduck(repo.worktree, "review", "show")
    listed = coduck(tmp_path, "review", "list")
    replied = coduck(repo.worktree, "review", "reply", "conversation", note("Still here."))

    assert (view["product"], entry["product"]) == ({"name": PAGE, "title": None}, {"name": PAGE, "title": None})
    assert shown.status == 0, shown.err
    assert shown.out.split("\n")[1].startswith(f"{name}, product {PAGE} (no such product), opened by {AGENT} at ")
    assert listed.status == 0, listed.err
    assert listed.out.startswith(f"{name}  ")
    assert replied.status == 0, replied.err
    assert json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)["review"]["product"] == PAGE


def test_list_shows_names_products_and_takes_p_a_and_j(repo, coduck, server, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    sf.hand_commit(store, {f"products/{PAGE}.md": sf.product("The page"), "projects/1-split.md": sf.project("Split", product=PRODUCT)})
    first = coduck.opened(coduck(repo.worktree, "review", "new", "-i", "split", note(g.DESCRIPTION)))
    second_tree = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    second = coduck.opened(coduck(second_tree, "review", "new", "-p", "the-page", note("# Add an unrelated file\n")))
    third_tree = g.branch_worktree(repo, "third", {"third.txt": "third\n"}, "Add a third file")
    third = coduck.opened(coduck(third_tree, "review", "new", note("# Add a third file\n")))
    coduck.ok(third_tree, "review", "done")
    rows = {
        first: (first, "needs-input", PRODUCT, f"{g.BRANCH} into main", "1-split", g.TITLE),
        second: (second, "needs-input", PAGE, "second into main", "", "Add an unrelated file"),
        third: (third, "done", PRODUCT, "third into main", "", "Add a third file"),
    }

    listed = coduck(tmp_path, "review", "list")
    of_the_page = coduck(tmp_path, "review", "list", "-p", "the-page")
    every = coduck(tmp_path, "review", "list", "-a")
    as_json = json.loads(coduck(tmp_path, "review", "list", "-j").out)
    every_as_json = json.loads(coduck(tmp_path, "review", "list", "-a", "-j", "-p", PRODUCT).out)
    unknown = coduck(tmp_path, "review", "list", "-p", "9")

    assert sf.outcome(listed) == (0, sf.aligned([rows[first], rows[second]]), "")
    # A column that no row fills is left out, as the list always did.
    assert sf.outcome(of_the_page) == (0, sf.aligned([rows[second][:4] + rows[second][5:]]), "")
    # By name, the product's first, rule 343.
    assert sf.outcome(every) == (0, sf.aligned([rows[first], rows[third], rows[second]]), "")
    assert [entry["name"] for entry in as_json["reviews"]] == [first, second]
    assert as_json["reviews"] == [entry for entry in server.reviews()["reviews"] if entry["name"] in (first, second)]
    assert [entry["name"] for entry in every_as_json["reviews"]] == [first, third]
    assert sf.outcome(unknown) == (1, "", "coduck: there is no product 9\n")
