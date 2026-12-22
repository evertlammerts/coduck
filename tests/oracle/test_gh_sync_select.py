"""Rule 939: `select` under `[sync]` of a sync config says on which side issues are selected for the GitHub sync.
With `both`, which a sync config that names none has, each sync set holds the issues of its side that pass the
filters. With `github` the local sync set holds, of those, only the local issues whose twin field names an issue,
and with `local` the sync set of GitHub only the issues that a twin field of the store names: the side that selects
nothing holds issues of pairs alone. So no plan holds a create for an issue of that side, while a pair is merged as
ever, in both directions, where one of its issues is in a sync set. An issue of that side that passes the filters
and has no counterpart is not selected: it leaves nothing to settle, a plan counts it in a line of its own and
names it under `not_selected` of its document, `coduck gh sync list ISSUE` names no set of the sync config for it,
and a look asks GitHub nothing for its sake. The failure of a create is left to a sync config that selects its
issue. `coduck gh sync new` checks nothing of `select` against another sync config, hands nothing over for it with
`-r`, and names in the refusal of a public repository what the sync config does there. `create_with` of the side on
which a sync config creates nothing gives its labels to no issue and keeps them out of the merge all the same.

The first tests hold the sets and the plan with Worlds made by hand, of `tests/syncpaircases.py`; the rest run the
commands in the child Python of `tests/ghsyncfixtures.py` against the stand-in for GitHub of `tests/ghapi.py`. No
test reaches GitHub."""

from __future__ import annotations

import datetime
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import test_gh_sync_children as ch
import test_gh_sync_comments as tc
import test_gh_sync_new as tn
import test_gh_sync_parent as tp
import test_gh_sync_project as tj

import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
import syncpaircases as pc
from coduck import syncconfig, syncdb, syncplan, syncrun
from coduck.syncconfig import Choice, Filter
from conftest import REVIEWER, Result
from syncpaircases import (
    ELSEWHERE,
    FILE,
    OTHER_FILE,
    OTHER_PRODUCT,
    A,
    B,
    C,
    D,
    G,
    H,
    J,
    shown,
    step,
)

PRODUCT = gs.PRODUCT
# The repository of a team, and the one of a piece of software from which issues come in.
WORK, CLIENT = gs.REPO, "acme/client"
NAME = "work"
STORE = "coduck:default"
FOLD = "1-fold-accents"
# The keys of the documents that plan -j and run -j print for a sync config that names no select.
PLAN_KEYS = ["format", "config", "sets", "steps", "links", "not_issue_files", "open_items", "creates_left"]
REPORT_KEYS = ["format", "config", "run", "status", "pushed", "pulled", "created", "posted", "received", "edited", "conflicts", "stays_local", "left", "local_parents", "edits", "moved", "renamed", "dropped", "skipped", "not_issue_files", "open_items", "failures", "creates_left", "folder"]
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of", "update-times", "parents", "parent")
# The two lines by which a plan counts the issues that are not selected.
WITHOUT_A_TWIN = "{} without a twin: this sync config selects issues on GitHub alone."
WITHOUT_A_LOCAL_ISSUE = "{} without a local issue: this sync config selects local issues alone."
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def selecting(select: str, more: str = "") -> str:
    """The table `[sync]` of a sync config that selects issues on the side named, with the keys given after it."""
    return f'[sync]\nselect = "{select}"\n{more}'


def issue(title: str, state: str = "todo", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, text=text, **fields)


def started(sync: gs.Sync, isolated, issues: dict[str, str], config: str, name: str = NAME) -> Path:
    """A state repository with the issues given, the repository of the tests on GitHub where it is not there yet,
    and the sync config given registered under the name; answers the state repository."""
    store = gs.seeded(isolated, issues)
    if WORK not in sync.github.holds()["repos"]:
        sync.github.repo(WORK)
    sync.registered(name, config)
    return store


def report(sync: gs.Sync, cwd: Path, name: str = NAME, status: tuple[int, ...] = (0,)) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran = sync.run(cwd, "gh", "sync", "run", "-j", "-y", name, timeout=120)
    assert ran.status in status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def planned(sync: gs.Sync, cwd: Path, name: str = NAME) -> dict:
    """The document of the plan of a sync run, which writes nothing."""
    ran = sync.run(cwd, "gh", "sync", "plan", "-j", name)
    assert (ran.status, ran.err) == (0, ""), (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def printed(sync: gs.Sync, cwd: Path, name: str = NAME) -> list[str]:
    """The lines that coduck gh sync plan prints."""
    ran = sync.run(cwd, "gh", "sync", "plan", name)
    assert (ran.status, ran.err) == (0, ""), (ran.status, ran.out, ran.err)
    return ran.out.splitlines()


def writes(github: gh.GitHub, since: int = 0) -> list[str]:
    """The requests that came to the stand-in after the first `since` and that are no reads, each as what the
    stand-in took it for with the address of its issue."""
    return [f"{one.op} {one.address}" for one in github.requests()[since:] if one.method != "GET" and one.op not in QUERIES]


def asked(github: gh.GitHub, *ops: str, since: int = 0) -> list[tuple[str, Any]]:
    """The requests that came to the stand-in after the first `since` and that it took for one of the kinds given,
    each as that kind and its body, or for a request without one the last part of its path."""
    return [(one.op, one.path.rpartition("/")[2] if one.body is None else one.body) for one in github.requests()[since:] if one.op in ops]


def issues_of(github: gh.GitHub, repo: str) -> list[str]:
    """The addresses of the issues that the repository holds on GitHub."""
    return [address for address, held in github.holds()["issues"].items() if held["repo"] == repo]


def files_of(store: Path) -> list[str]:
    """The names of the issues that the state repository holds."""
    return sorted(path.removeprefix("issues/").removesuffix(".md") for path in sf.files_at(store) if path.startswith("issues/"))


def text_of(store: Path, name: str) -> str:
    return sf.file_at(store, f"issues/{name}.md")


def pairs() -> dict[str, str]:
    return {pair.local: pair.twin for pair in syncdb.Db().pairs(STORE)}


def failures() -> list[tuple[str, str | None, str]]:
    """The failures that the database keeps for the state repository of the tests, each as its local issue, its
    sync attribute and what GitHub answered."""
    return [(failure["local"], failure["attribute"], failure["answer"]) for failure in syncdb.Db().failures(STORE)]


def held_by(sync: gs.Sync, cwd: Path, named: str) -> dict[str, list[str]]:
    """What coduck gh sync list ISSUE gives: each sync config that has the issue in one of its sets, with the names
    of those sets."""
    ran = sync.run(cwd, "gh", "sync", "list", "-j", named)
    assert (ran.status, ran.err) == (0, ""), (ran.status, ran.out, ran.err)
    return {one["name"]: one["sets"] for one in json.loads(ran.out)["configs"]}


def plan_of(config: syncconfig.Config, locals, remotes=(), cached=(), **changes) -> syncplan.Plan:
    return syncplan.plan(pc.world(config, locals, remotes, cached, **changes))


def found_sets(plan: syncplan.Plan) -> tuple:
    found = plan.sets
    return set(found.gh), set(found.local), dict(found.paired), found.missing_remote, found.missing_local, found.unselected


# ==== the sets and the plan, of Worlds made by hand


def test_the_side_that_selects_nothing_holds_only_issues_of_pairs():
    """With `github` the local sync set holds, of the local issues that pass the filters, those whose twin field
    names an issue, and with `local` the sync set of GitHub holds, of the issues that pass, those that a twin field
    of the store names. The other sets follow as ever: the pairs are those of `both`, no local issue is left to get
    a twin with `github`, and no issue on GitHub is left to get a local issue with `local`. The issues of that side
    that pass and have no counterpart are the ones that are not selected. An issue that passes no filter is in no
    set under any value, and is not counted."""
    elsewhere = f"{ELSEWHERE}#3"
    locals = [pc.local(A), pc.local(B, G), pc.local(C, elsewhere), pc.local(D, H, product=OTHER_PRODUCT), pc.local("16-not-taken-on", state="inbox"), pc.local("17-of-another-product", product=OTHER_PRODUCT)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(elsewhere), pc.remote(f"{ELSEWHERE}#4")]
    cached = [pc.based(locals[1], remotes[0]), pc.based(locals[2], remotes[3]), pc.based(locals[3], remotes[1])]

    both, github, local = (plan_of(pc.coduck_config(select=select), locals, remotes, cached) for select in ("both", "github", "local"))

    merged = {B: G, C: elsewhere, D: H}
    assert found_sets(both) == ({G, H, J}, {A, B, C}, merged, (A,), (J,), ())
    assert found_sets(github) == ({G, H, J}, {B, C}, merged, (), (J,), (A,))
    assert found_sets(local) == ({G, H}, {A, B, C}, merged, (A,), (), (J,))
    assert [syncconfig.Config.__dataclass_fields__["select"].default, pc.coduck_config().select] == ["both", "both"]


def test_what_is_in_no_set_is_not_counted_among_the_issues_that_are_not_selected():
    """A twin that two local issues name is in no set, with those issues, and the twin of a file that is no issue
    file any more, whose pair the pairs cache keeps, has a counterpart: with `local` the first is not counted, and
    the second stays in the sync set of GitHub as with `both`, and is not counted either. A file that is no issue
    file is not counted with `github`."""
    twice = [pc.local(A, G), pc.local(B, G)]
    broken = [pc.local(FILE, issue=False), pc.local(OTHER_FILE)]
    kept = [pc.cached(FILE, H)]

    named_twice = plan_of(pc.coduck_config(select="local"), twice, [pc.remote(G), pc.remote(J)])
    with_local, with_github = (plan_of(pc.files_config(select=select), broken, [pc.remote(H), pc.remote(J)], kept) for select in ("local", "github"))

    assert found_sets(named_twice) == (set(), set(), {}, (), (), (J,))
    assert found_sets(with_local) == ({H}, {OTHER_FILE}, {}, (OTHER_FILE,), (), (J,))
    assert found_sets(with_github) == ({H, J}, set(), {}, (), (J,), (OTHER_FILE,))


def test_no_issue_of_the_side_that_selects_nothing_gets_a_counterpart():
    """No plan holds a create for an issue of the side that selects nothing, whatever `since` and the cap on creates
    say, and it leaves no create for a later sync run; the other side gets its counterparts as ever. Of the issues
    that pass and have no counterpart, the ones that are not selected are those last changed on or after the day
    that `since` names, as the ones that get a counterpart with `both` are."""
    day = datetime.datetime(2026, 11, 1, tzinfo=datetime.UTC).timestamp()
    locals = [pc.local(A, changed=day - 1), pc.local(B, changed=day), pc.local(C, G)]
    remotes = [pc.remote(G), pc.remote(H, updated="2026-10-31T23:59:59Z"), pc.remote(J, updated="2026-11-01T00:00:00Z")]
    cached = [pc.based(locals[2], remotes[0])]

    def made(select: str, since: datetime.date | None, allowed: int) -> tuple[list[tuple], int, tuple[str, ...]]:
        plan = plan_of(pc.coduck_config(select=select, since=since), locals, remotes, cached, creates_allowed=allowed)
        return shown(plan.steps), plan.creates_left, plan.sets.unselected

    arrive = [step("create-local", github=H, where=pc.PRODUCT), step("create-local", github=J, where=pc.PRODUCT)]
    leave = [step("create-github", A, where=WORK), step("create-github", B, where=WORK)]
    november = datetime.date(2026, 11, 1)
    assert [made("github", None, allowed) for allowed in (400, 0)] == [(arrive, 0, (A, B))] * 2
    assert [made("github", november, allowed) for allowed in (400, 0)] == [(arrive[1:], 0, (B,))] * 2
    assert [made("local", None, allowed) for allowed in (400, 1, 0)] == [(leave, 0, (H, J)), (leave[:1], 1, (H, J)), ([], 2, (H, J))]
    assert made("local", november, 400) == (leave[1:], 0, (J,))


def test_the_filters_of_the_side_that_selects_nothing_say_which_pairs_stay():
    """A pair is merged while one of its issues is in a sync set, under every value. So the filters of the side
    that selects nothing say which paired issues of that side keep their pair in the sync: with `github` a pair
    whose twin the GitHub filter does not pass stays while its local issue passes the local filter, and leaves once
    neither passes; with `local` a pair whose local issue the local filter does not pass stays while its twin
    passes. The default of the local filter holds under every value: an issue in the inbox that came in keeps its
    pair only while its twin is in the sync set of GitHub."""
    confirmed = Filter(labels=Choice(True, ("confirmed",)))
    locals = [pc.local(A, G), pc.local(B, H, product=OTHER_PRODUCT), pc.local(C, J, state="inbox"), pc.local(D, f"{WORK}#44", state="inbox")]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J, labels=frozenset({"confirmed"})), pc.remote(f"{WORK}#44")]
    cached = [pc.based(local, remote) for local, remote in zip(locals, remotes, strict=True)]

    github = plan_of(pc.coduck_config(select="github", github=confirmed), locals, remotes, cached)
    local = plan_of(pc.coduck_config(select="local", local=confirmed), locals, remotes, cached)

    assert found_sets(github) == ({J}, {A}, {A: G, C: J}, (), (), ())
    assert found_sets(local) == ({G, H, J, f"{WORK}#44"}, set(), {A: G, B: H, C: J, D: f"{WORK}#44"}, (), (), ())


def test_what_the_filters_do_not_pass_is_not_counted_and_the_filter_of_both_sides_narrows_the_pairs():
    """The issues that are not selected are among those that the filters pass. With `github` a local issue without
    a twin that the local filter does not pass, or the filter of both sides, is not counted, and with `local`
    neither is an issue on GitHub that no local issue names and that the GitHub filter does not pass, or the filter
    of both sides, which reads an issue on GitHub by the attribute value mapping of its repository. The filter of
    both sides narrows both sync sets under every value, so a pair of which neither issue passes it is merged no
    more, while the filter of the side that selects nothing leaves a pair whose other issue is in its sync set."""
    started, further = Filter(state=("in progress",)), f"{WORK}#44"
    locals = [pc.local(A, state="in progress"), pc.local(B), pc.local(C, G, state="in progress"), pc.local(D, H)]
    remotes = [pc.remote(G, state="In progress"), pc.remote(H), pc.remote(J, state="In progress"), pc.remote(further)]
    cached = [pc.based(locals[2], remotes[0]), pc.based(locals[3], remotes[1])]

    def found(select: str, **filters: Filter) -> tuple:
        return found_sets(plan_of(pc.coduck_config(select=select, **filters), locals, remotes, cached))

    assert found("github", local=started) == ({G, H, J, further}, {C}, {C: G, D: H}, (), (J, further), (A,))
    assert found("github", both=started) == ({G, J}, {C}, {C: G}, (), (J,), (A,))
    assert found("local", github=Filter(state=("In progress",))) == ({G}, {A, B, C, D}, {C: G, D: H}, (A, B), (), (J,))
    assert found("local", both=started) == ({G}, {A, C}, {C: G}, (A,), (), (J,))


def test_a_plan_counts_the_issues_that_stay_unpaired_in_a_line_of_its_own():
    """A plan counts the issues that are not selected in a line of its own, after the line of the creates and
    before the line of the relations: the local issues that stay without a twin, or the issues on GitHub that stay
    without a local issue; it has no such line where there is none. The document of a plan names them under
    `not_selected`, a local issue as `local` and an issue on GitHub as `github`, where `select` is not `both`, also
    where there is none, and holds no such key for `both`. Its five sets hold none of them."""
    locals = [pc.local(A), pc.local(B), pc.local(C, G), pc.local(D, state="inbox")]
    remotes = [pc.remote(G), pc.remote(H)]
    cached = [pc.based(locals[2], remotes[0])]

    documents = {select: syncplan.plan_json(plan_of(pc.coduck_config(select=select), locals, remotes, cached), {}) for select in syncconfig.SELECTS}
    lines = {select: syncplan.plan_lines(document, {}) for select, document in documents.items()}
    alone = syncplan.plan_json(plan_of(pc.coduck_config(select="github"), locals[:1]), {})
    none = syncplan.plan_json(plan_of(pc.coduck_config(select="github"), locals[2:3], remotes[:1], cached), {})
    related = documents["github"] | {"steps": [*documents["github"]["steps"], {"step": "link"}]}

    assert [list(documents[select]) for select in syncconfig.SELECTS] == [PLAN_KEYS, [*PLAN_KEYS, "not_selected"], [*PLAN_KEYS, "not_selected"]]
    assert (documents["github"]["not_selected"], documents["local"]["not_selected"], none["not_selected"]) == ([{"local": A}, {"local": B}], [{"github": H}], [])
    assert [(documents[select]["sets"]["missing_remote"], documents[select]["sets"]["missing_local"]) for select in ("github", "local")] == [([], [{"github": H}]), ([{"local": A}, {"local": B}], [])]
    assert lines["both"] == [
        "sync config work: 2 issues on GitHub and 3 local issues in its sync sets, 1 pair",
        f"  create on GitHub  {A}  in {WORK}",
        f"  create on GitHub  {B}  in {WORK}",
        f"  create locally  {H}  in {pc.PRODUCT}",
        "A sync run would create 2 issues on GitHub and 1 issue locally.",
    ]
    assert lines["github"] == [
        "sync config work: 2 issues on GitHub and 1 local issue in its sync sets, 1 pair",
        f"  create locally  {H}  in {pc.PRODUCT}",
        "A sync run would create 0 issues on GitHub and 1 issue locally.",
        WITHOUT_A_TWIN.format("2 local issues stay"),
    ]
    assert lines["local"] == [
        "sync config work: 1 issue on GitHub and 3 local issues in its sync sets, 1 pair",
        f"  create on GitHub  {A}  in {WORK}",
        f"  create on GitHub  {B}  in {WORK}",
        "A sync run would create 2 issues on GitHub and 0 issues locally.",
        WITHOUT_A_LOCAL_ISSUE.format("1 issue on GitHub stays"),
    ]
    assert syncplan.summary_lines(alone) == ["A sync run would write nothing to either side.", WITHOUT_A_TWIN.format("1 local issue stays")]
    assert syncplan.summary_lines(none) == ["A sync run would write nothing to either side."]
    assert syncplan.summary_lines(related)[1:] == [WITHOUT_A_TWIN.format("2 local issues stay"), "It would change 1 relation on GitHub and 0 relations locally."]


def test_the_first_line_of_a_plan_counts_the_issues_of_the_sync_sets_and_none_that_is_not_selected():
    """Rules 662 to 664 and 939: the first line of a plan counts the issues of the two sync sets and the pairs. An
    issue that is not selected is in no sync set, and is counted in the line of its own alone. A pair is counted
    where only one of its issues is in a sync set: an issue that came in from GitHub and stands in the inbox is
    in no local sync set, since the local filter takes on no issue of the inbox, and its pair is merged for its
    twin. So with `github` the line can count fewer local issues than pairs, and the local issues that it counts
    are those of pairs: here two local issues in todo have no twin, four pairs have their local issue in the
    inbox, and two have it in todo. With `both` the line counts what it counted before `select`: every local
    issue that passes the filters, with or without a twin."""
    twins = [f"{WORK}#{at}" for at in range(51, 57)]
    locals = [pc.local(A), pc.local(B), *(pc.local(f"{at}-came-in", twin, state="inbox" if at < 25 else "todo") for at, twin in enumerate(twins, start=21))]
    remotes = [pc.remote(twin) for twin in twins]
    cached = [pc.based(local, remote) for local, remote in zip(locals[2:], remotes, strict=True)]

    documents = {select: syncplan.plan_json(plan_of(pc.coduck_config(select=select), locals, remotes, cached), {}) for select in ("github", "both")}
    lines = {select: syncplan.plan_lines(document, {}) for select, document in documents.items()}

    assert lines["github"] == [
        "sync config work: 6 issues on GitHub and 2 local issues in its sync sets, 6 pairs",
        "A sync run would write nothing to either side.",
        WITHOUT_A_TWIN.format("2 local issues stay"),
    ]
    assert (documents["github"]["sets"]["local"], documents["github"]["not_selected"]) == ([{"local": "25-came-in"}, {"local": "26-came-in"}], [{"local": A}, {"local": B}])
    assert lines["both"][0] == "sync config work: 6 issues on GitHub and 4 local issues in its sync sets, 6 pairs"
    assert [one["local"] for one in documents["both"]["sets"]["local"]] == [A, B, "25-came-in", "26-came-in"]


# What a project sync is rooted in on GitHub, each with the sync config of such a World made by hand, an issue on
# its board, an issue on GitHub that is in the project there, the pair of the two as the pairs cache holds it, and
# the names of the project on the two sides.
ROOTED = {
    "a parent issue": (tp.parent_sync, tp.on_board, tp.sub_issue, tp.pair, tp.BOARD, tp.P),
    "a GitHub Project": (tj.project_sync, tj.on_board, tj.item, tj.pair, tj.BOARD, tj.GITHUB_PROJECT),
}


@pytest.mark.parametrize(("config", "standing", "member", "pair", "board", "there"), list(ROOTED.values()), ids=list(ROOTED))
def test_in_a_project_sync_select_holds_for_the_issues_without_a_counterpart_alone(config, standing, member, pair, board, there):
    """In a project sync the two sync sets are the board and the sub-issues of the parent issue, or the items of the
    GitHub Project, and `select` holds for them as for a product sync. With `github` an issue that was put onto the
    board and has no twin stays there and gets none, and one that has a twin is a pair, whose twin is linked under
    the parent issue, or put into the GitHub Project. With `local` a sub-issue, or an item, that no local issue
    names stays as it is, and the twin of a local issue brings that issue onto the board. The other side gets its
    counterparts as ever."""
    on_board, with_twin, beside = standing(A), standing(B, H), pc.local(C, J)
    remotes = [pc.remote(H), member(J), member(G)]
    cached = [pair(with_twin, remotes[0], None), pair(beside, remotes[1], None)]

    github, local = (plan_of(config(select=select), [on_board, with_twin, beside], remotes, cached) for select in ("github", "local"))

    taken_in, put = step("put-in", B, H, "projects", False, True, there), step("put-in", C, J, "projects", False, True, board)
    assert shown(github.steps) == [step("create-local", github=G, where=pc.PRODUCT), taken_in, put]
    assert shown(local.steps) == [step("create-github", A, where=pc.REPO), taken_in, put]
    assert (github.sets.unselected, local.sets.unselected, github.sets.paired, local.sets.paired) == ((A,), (G,), {B: H, C: J}, {B: H, C: J})


# ==== the commands, against the stand-in for GitHub


@pytest.mark.parametrize("select", ["github", "local"])
def test_an_issue_that_is_not_selected_leaves_nothing_to_settle(sync, isolated, tmp_path, select):
    """A local issue that passes the filters and has no twin, with `github`, and an issue of the repository that no
    local issue names, with `local`, is not selected: a sync run creates no counterpart for it and writes nothing
    of it, on either side or into the sync log, leaves no open item and no failure, skips nothing, and ends with 0,
    as does the next one. The issue of the other side gets its counterpart as ever."""
    sync.github.repo(WORK)
    there = sync.github.issue(WORK, "Search is slow", status="Todo")
    store = started(sync, isolated, {FOLD: issue("Fold accents")}, gs.coduck_config(more=selecting(select)))
    before = len(sync.github.requests())

    first, second = report(sync, tmp_path), report(sync, tmp_path)
    status = sync.run(tmp_path, "gh", "sync", "status", NAME)

    arrived, left = "2-search-is-slow", f"{WORK}#2"
    created = {"local": [{"local": arrived, "github": there, "where": PRODUCT}], "github": []} if select == "github" else {"local": [], "github": [{"local": FOLD, "github": left, "where": WORK}]}
    untouched = FOLD if select == "github" else there
    assert (first["created"], second["created"]) == (created, {"local": [], "github": []})
    assert [(one["status"], one["open_items"], one["failures"], one["skipped"], one["creates_left"]) for one in (first, second)] == [(0, [], [], [], 0)] * 2
    assert [entry["step"] for entry in syncdb.Db().log(NAME) if untouched in (entry["local"], entry["github"])] == []
    assert (status.status, status.out.splitlines()[0]) == (0, f"sync config {NAME}: no open items")
    if select == "github":
        assert (files_of(store), text_of(store, FOLD), writes(sync.github, before), issues_of(sync.github, WORK)) == ([FOLD, arrived], issue("Fold accents"), [], [there])
        assert pairs() == {arrived: there}
    else:
        assert (files_of(store), issues_of(sync.github, WORK), pairs()) == ([FOLD], [there, left], {FOLD: left})


def test_the_commands_count_what_stays_unpaired_in_a_plan_and_in_no_report(sync, isolated, tmp_path):
    """coduck gh sync plan prints the line that counts the issues which are not selected after the line of the
    creates, also where a sync run would write nothing, and with -j names them under `not_selected`; an issue that
    the filters do not pass is not counted. The report of a sync run holds no such line and no such key."""
    waiting = {FOLD: issue("Fold accents"), "2-sort-by-date": issue("Sort by date", "in progress"), "3-dark-mode": issue("Dark mode"), "4-crash-on-paste": issue("Crash on paste", "inbox")}
    sync.github.repo(WORK)
    there = sync.github.issue(WORK, "Search is slow", status="Todo")
    started(sync, isolated, waiting, gs.coduck_config(more=selecting("github")))

    before, document = printed(sync, tmp_path), planned(sync, tmp_path)
    ran = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME, timeout=120)
    after, found = printed(sync, tmp_path), report(sync, tmp_path)

    counted = WITHOUT_A_TWIN.format("3 local issues stay")
    assert before[:4] == [
        f"sync config {NAME}: 1 issue on GitHub and 0 local issues in its sync sets, 0 pairs",
        f"  create locally  {there}  in {PRODUCT}",
        "A sync run would create 0 issues on GitHub and 1 issue locally.",
        counted,
    ]
    assert after == [f"sync config {NAME}: 1 issue on GitHub and 1 local issue in its sync sets, 1 pair", "A sync run would write nothing to either side.", counted]
    assert (list(document), document["not_selected"]) == ([*PLAN_KEYS, "not_selected"], [{"local": FOLD}, {"local": "2-sort-by-date"}, {"local": "3-dark-mode"}])
    assert (ran.status, ran.err, [line for line in ran.out.splitlines() if "without a twin" in line or "not selected" in line]) == (0, "", [])
    assert (list(found), found["status"]) == (REPORT_KEYS, 0)


def test_list_names_no_set_for_it(sync, isolated, tmp_path):
    """coduck gh sync list ISSUE reads the sets, so it names no set of a sync config for an issue that the sync
    config does not select: a local issue without a twin for one that selects on GitHub alone, and an issue on
    GitHub that no local issue names for one that selects locally alone. A sync config that selects an issue names
    its sets, and a pair is named by both as ever."""
    gs.seeded(isolated, {FOLD: issue("Fold accents"), "2-sort-by-date": issue("Sort by date", twin=f"{WORK}#2")})
    sync.github.repo(WORK)
    sync.github.repo(CLIENT)
    sync.registered("in", gs.coduck_config(more=selecting("github")))
    sync.registered("out", gs.coduck_config(repo=CLIENT, more=selecting("local")))
    for address, title in ((f"{WORK}#1", "Search is slow"), (f"{WORK}#2", "Sort by date"), (f"{CLIENT}#1", "Export to PDF")):
        tn.kept_issue(address, title, state="S_3")
    sent = len(sync.github.requests())

    found = {named: held_by(sync, tmp_path, named) for named in (FOLD, "2-sort-by-date", f"{WORK}#1", f"{WORK}#2", f"{CLIENT}#1")}

    assert found == {
        FOLD: {"out": ["local", "missing_remote"]},
        "2-sort-by-date": {"in": ["local", "paired"], "out": ["local", "paired"]},
        f"{WORK}#1": {"in": ["gh", "missing_local"]},
        f"{WORK}#2": {"in": ["gh"]},
        f"{CLIENT}#1": {},
    }
    assert len(sync.github.requests()) == sent


@pytest.mark.parametrize("select", ["github", "local"])
def test_a_pair_is_synced_both_ways_whatever_select_says(sync, server, isolated, tmp_path, select):
    """A pair is merged as with `both`, in both directions, under every value: a title that changed locally reaches
    the twin and a label that the twin gained reaches the local issue, in one sync run, and so do the comments, a
    message of the mirrored thread to the twin and a comment of the twin into the thread."""
    store, twin = tc.paired(sync, isolated, tmp_path, gs.coduck_config(more=selecting(select)))
    sf.hand_commit(store, {f"issues/{tc.FOLD}.md": tc.issue("Fold every accent", text=tc.FOLDED, twin=twin)}, when=None)
    sync.github.edit(twin, labels=["search"])
    server.new_comment("issues", tc.FOLD, tc.ASKED, mirrored=True)
    sync.github.comment(twin, "Seen on the board as well.", by="mallard")

    found = tc.report(sync, tmp_path)

    assert [(one["local"], one["attribute"], one["to"]) for one in found["pushed"]] == [(tc.FOLD, "title", "Fold every accent")]
    assert [(one["local"], one["attribute"], one["to"]) for one in found["pulled"]] == [(tc.FOLD, "labels", ["search"])]
    assert (sync.github.state_of(twin)["title"], "  - search\n" in text_of(store, tc.FOLD)) == ("Fold every accent", True)
    assert ([one["local"] for one in found["posted"]], [one["local"] for one in found["received"]]) == ([tc.FOLD], [tc.FOLD])
    assert sorted(tc.said(sync.github, twin)) == sorted([("mallard", "Seen on the board as well."), (gh.LOGIN, tc.ASKED)])
    assert sorted(one.author for one in tc.mirrored().messages) == sorted([REVIEWER, "mallard"])
    assert (found["status"], found["open_items"], found["created"]) == (0, [], {"local": [], "github": []})


# What makes a sync config leave a local issue without a twin out of its local sync set: the tables after its two
# sides, and whether its plan then counts the issue as one that is not selected.
NOT_SELECTING = {
    "it selects issues on GitHub alone": (selecting("github"), True),
    "its local filter does not pass the issue": ('[product.coduck.filters]\nlabels = { any = ["search"] }\n', False),
}


@pytest.mark.parametrize(("more", "counted"), list(NOT_SELECTING.values()), ids=list(NOT_SELECTING))
def test_the_failure_of_a_create_is_left_to_a_sync_config_that_selects(sync, isolated, tmp_path, more, counted):
    """A create that GitHub refused is a failure that the store keeps for the local issue, and every sync config of
    the store reads it. One that does not select that issue, whether it selects issues on GitHub alone or its
    filters do not pass the issue, has the failure in no World: its plan and its sync run hold no open item for it
    and end with 0, and the failure stays as it was kept. A try again that the user asks for is left as well, to
    the sync config that selects the issue, whose next sync run creates the twin; no sync run of the other takes
    the try again away or creates a twin."""
    gs.seeded(isolated, {FOLD: issue("Fold accents")})
    sync.github.repo(WORK)
    sync.github.repo(CLIENT)
    sync.registered("team", gs.coduck_config())
    sync.registered("client", gs.coduck_config(repo=CLIENT, more=more))
    sync.github.refuse("create", 422, "Validation Failed")

    refused = report(sync, tmp_path, name="team", status=(3,))
    kept = failures()
    beside, document = report(sync, tmp_path, name="client"), planned(sync, tmp_path, name="client")
    retry = sync.run(tmp_path, "gh", "sync", "retry", FOLD)
    again = report(sync, tmp_path, name="client")
    waiting = [(choice["local"], choice["attribute"], choice["kind"]) for choice in syncdb.Db().waiting(STORE)]
    still = failures()
    tried = report(sync, tmp_path, name="team")

    assert [(one["step"], one["local"], one["answer"]) for one in refused["failures"]] == [("create-github", FOLD, "GitHub answered 422: Validation Failed")]
    assert ([(one["kind"], one["local"], one["attribute"]) for one in refused["open_items"]], kept) == ([("failure", FOLD, None)], [(FOLD, None, "GitHub answered 422: Validation Failed")])
    assert [(one["status"], one["open_items"], one["failures"], one["created"]) for one in (beside, again)] == [(0, [], [], {"local": [], "github": []})] * 2
    assert (document["open_items"], document["sets"]["local"], document.get("not_selected")) == ([], [], [{"local": FOLD}] if counted else None)
    assert (sf.outcome(retry), waiting, still) == ((0, f"the next sync run tries again what failed for {FOLD}\n", ""), [(FOLD, None, "retry")], kept)
    assert tried["created"] == {"local": [], "github": [{"local": FOLD, "github": f"{WORK}#1", "where": WORK}]}
    assert (failures(), issues_of(sync.github, CLIENT), syncdb.Db().waiting(STORE)) == ([], [], [])


def test_a_failure_of_a_create_that_no_sync_config_selects_waits_for_one_that_does(sync, isolated, tmp_path):
    """Once no sync config of the store selects the local issue of a create that GitHub refused, as after one that
    selects issues on GitHub alone took the place of the one that tried it, the failure is kept and is an open item
    of none: the plan of the new one counts the issue among those that stay without a twin, its sync run ends with
    0, and status and list show no open item of it. A try again that the user asks for is taken and waits as well.
    A sync config that selects the issue, registered later, reads both: without a try again its plan holds the
    failure as an open item and no create, and with one its sync run creates the twin and the failure is gone."""
    gs.seeded(isolated, {FOLD: issue("Fold accents"), "2-sort-by-date": issue("Sort by date")})
    sync.github.repo(WORK)
    sync.registered(NAME, gs.coduck_config())
    sync.github.refuse("create", 422, "Validation Failed", times=2)
    report(sync, tmp_path, status=(3,))
    kept = failures()
    sync.registered("inbound", gs.coduck_config(more=selecting("github")), "-r", NAME)

    ran, document = report(sync, tmp_path, name="inbound"), planned(sync, tmp_path, name="inbound")
    status, listed = sync.run(tmp_path, "gh", "sync", "status", "inbound"), sync.run(tmp_path, "gh", "sync", "list", "-j")
    sync.registered("outbound", gs.coduck_config())
    shown_again = planned(sync, tmp_path, name="outbound")
    retry = sync.run(tmp_path, "gh", "sync", "retry", FOLD)
    passed_by = report(sync, tmp_path, name="inbound")
    waiting, still = [(choice["local"], choice["attribute"], choice["kind"]) for choice in syncdb.Db().waiting(STORE)], failures()
    tried = report(sync, tmp_path, name="outbound", status=(3,))

    refusal = "GitHub answered 422: Validation Failed"
    assert kept == [(FOLD, None, refusal), ("2-sort-by-date", None, refusal)]
    assert [(one["status"], one["open_items"], one["failures"], one["created"]) for one in (ran, passed_by)] == [(0, [], [], {"local": [], "github": []})] * 2
    assert (document["open_items"], document["not_selected"]) == ([], [{"local": FOLD}, {"local": "2-sort-by-date"}])
    assert (status.status, status.out.splitlines()[0]) == (0, "sync config inbound: no open items")
    assert [(one["name"], one["open_items"]) for one in json.loads(listed.out)["configs"] if not one["retired"]] == [("inbound", 0)]
    assert ([(one["kind"], one["local"], one["attribute"]) for one in shown_again["open_items"]], [one["step"] for one in shown_again["steps"]]) == ([("failure", FOLD, None), ("failure", "2-sort-by-date", None)], [])
    assert (sf.outcome(retry), waiting, still) == ((0, f"the next sync run tries again what failed for {FOLD}\n", ""), [(FOLD, None, "retry")], kept)
    assert tried["created"] == {"local": [], "github": [{"local": FOLD, "github": f"{WORK}#1", "where": WORK}]}
    assert ([(one["kind"], one["local"]) for one in tried["open_items"]], failures(), syncdb.Db().waiting(STORE)) == ([("failure", "2-sort-by-date")], kept[1:], [])


# The sync config whose sync run comes first after the local issue of a create that GitHub refused stopped being
# one that CoDuck can read.
RUNS_NEXT = {"the one that tried the create": "team", "one that selects issues on GitHub alone": "client"}


@pytest.mark.parametrize("name", list(RUNS_NEXT.values()), ids=list(RUNS_NEXT))
def test_the_failure_of_a_create_goes_once_its_local_issue_cannot_be_read(sync, isolated, tmp_path, name):
    """An issue that CoDuck cannot read is in the local sync set of no sync config, and none can select it as it
    is, so the failure of its create is left to none: the next sync run of any sync config of the store drops it,
    as it did before the key, holds no open item for it and ends with 0. Once the issue is mended, the sync config
    that selects it creates the twin, with no try again asked for."""
    store = gs.seeded(isolated, {FOLD: issue("Fold accents")})
    sync.github.repo(WORK)
    sync.github.repo(CLIENT)
    sync.registered("team", gs.coduck_config())
    sync.registered("client", gs.coduck_config(repo=CLIENT, more=selecting("github")))
    sync.github.refuse("create", 422, "Validation Failed")
    report(sync, tmp_path, name="team", status=(3,))
    kept = failures()
    sf.hand_commit(store, {f"issues/{FOLD}.md": issue("Fold accents", state="doing")}, when=None)

    found = report(sync, tmp_path, name=name)
    dropped = failures()
    sf.hand_commit(store, {f"issues/{FOLD}.md": issue("Fold accents")}, when=None)
    mended = report(sync, tmp_path, name="team")

    assert kept == [(FOLD, None, "GitHub answered 422: Validation Failed")]
    assert (found["status"], found["open_items"], found["failures"], found["created"], dropped) == (0, [], [], {"local": [], "github": []}, [])
    assert (mended["created"], issues_of(sync.github, CLIENT)) == ({"local": [], "github": [{"local": FOLD, "github": f"{WORK}#1", "where": WORK}]}, [])


def test_a_look_asks_for_no_assignee_of_such_an_issue(sync, isolated, tmp_path):
    """A look asks GitHub what it can take of the assignees and the milestones of the local issues that a sync run
    may write. With `github` those are the local issues that have a twin: of one that is not selected it asks for
    no assignee and no milestone, neither in the plan that coduck gh sync new prints nor in one after it."""
    sync.github.repo(WORK, assignable=(gh.LOGIN, "ada", "bob"), milestones=("1.8.0",))
    twin = sync.github.issue(WORK, "Sort by date", status="Todo", assignees=["bob"])
    issues = {FOLD: issue("Fold accents", assignees=["ada"], milestone="1.8.0"), "2-sort-by-date": issue("Sort by date", assignees=["bob"], twin=twin)}
    started(sync, isolated, issues, gs.coduck_config(more=selecting("github")))

    document = planned(sync, tmp_path)

    assert asked(sync.github, "assignable", "milestones") == [("assignable", "bob")]
    assert (document["not_selected"], document["sets"]["paired"]) == ([{"local": FOLD}], [{"local": "2-sort-by-date", "github": twin}])


@pytest.mark.parametrize("order", [("client", "team"), ("team", "client")], ids=["the one that selects on GitHub alone runs first", "the one that selects on both sides runs first"])
def test_a_new_local_issue_gets_its_twin_through_the_sync_config_that_selects_it_whichever_runs_first(sync, isolated, tmp_path, order):
    """Two sync configs of one product are registered with no check of `select` between them: one that selects on
    GitHub alone, for the repository from which issues come in, and one that selects on both sides, for the
    repository of the team. A new local issue gets its twin through the second, in the repository of the team,
    whichever of the two runs first, and the first creates nothing for it."""
    store = gs.seeded(isolated, {FOLD: issue("Fold accents")})
    sync.github.repo(WORK)
    sync.github.repo(CLIENT)
    sync.registered("team", gs.coduck_config())
    sync.registered("client", gs.coduck_config(repo=CLIENT, more=selecting("github")))

    found = {name: report(sync, tmp_path, name=name) for name in order}
    later = {name: report(sync, tmp_path, name=name) for name in order}

    made = f"{WORK}#1"
    assert found["team"]["created"] == {"local": [], "github": [{"local": FOLD, "github": made, "where": WORK}]}
    assert [one["created"] for one in (found["client"], *later.values())] == [{"local": [], "github": []}] * 3
    assert (issues_of(sync.github, WORK), issues_of(sync.github, CLIENT), text_of(store, FOLD)) == ([made], [], issue("Fold accents", twin=made))
    assert [one["status"] for one in (*found.values(), *later.values())] == [0] * 4


def test_an_issue_that_came_in_through_one_sync_config_gets_no_second_twin_from_another(sync, isolated, tmp_path):
    """An issue of the repository from which issues come in gets its local issue through the sync config that
    selects on GitHub alone, with its twin field at once. The sync config of the same product that selects on both
    sides, for the repository of the team, then finds an issue that has a twin, and creates no second one."""
    store = gs.seeded(isolated, {})
    sync.github.repo(WORK)
    sync.github.repo(CLIENT)
    there = sync.github.issue(CLIENT, "Search is slow", status="Todo")
    sync.registered("team", gs.coduck_config())
    sync.registered("client", gs.coduck_config(repo=CLIENT, more=selecting("github")))

    found = [report(sync, tmp_path, name=name) for name in ("client", "team", "client", "team")]

    arrived = "1-search-is-slow"
    assert [one["created"] for one in found] == [{"local": [{"local": arrived, "github": there, "where": PRODUCT}], "github": []}, *[{"local": [], "github": []}] * 3]
    assert (issues_of(sync.github, WORK), text_of(store, arrived), pairs()) == ([], issue("Search is slow", twin=there), {arrived: there})
    assert [one["status"] for one in found] == [0] * 4


def test_a_sync_config_that_selects_on_github_alone_takes_the_place_of_one_with_both(sync, isolated, tmp_path):
    """coduck gh sync new -r hands nothing over for `select`. While the sync config that is replaced has an open
    create, the replacement is refused as ever. Once it is taken, the pairs of the store stay as they are, the new
    sync config merges them, and the local issue that the old one would have given a twin is counted in the plan
    as one that stays without one, and gets none."""
    sync.github.repo(WORK)
    there = sync.github.issue(WORK, "Search is slow", status="Todo")
    store = started(sync, isolated, {FOLD: issue("Fold accents")}, gs.coduck_config())
    report(sync, tmp_path)
    file = sync.written("work2", gs.coduck_config(more=selecting("github")))
    sf.hand_commit(store, {"issues/3-dark-mode.md": issue("Dark mode")}, when=None)
    sync.github.cut("create", "before")
    cut = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME, timeout=120)

    refused = sync.run(tmp_path, "gh", "sync", "new", "-r", NAME, "work2", file)
    finished = report(sync, tmp_path)
    sf.hand_commit(store, {"issues/4-export-to-pdf.md": issue("Export to PDF")}, when=None)
    held = pairs()
    replaced = sync.run(tmp_path, "gh", "sync", "new", "-r", NAME, "work2", file)
    found = report(sync, tmp_path, name="work2")

    assert (cut.status, refused.status, refused.out) == (tc.KILLED, 1, "")
    assert refused.err.startswith(f"coduck: the sync config {NAME} has an open step, step ") and ", create-github of 3-dark-mode, and is not retired while it has one: " in refused.err
    assert finished["created"] == {"local": [], "github": [{"local": "3-dark-mode", "github": f"{WORK}#3", "where": WORK}]}
    assert (replaced.status, replaced.err) == (0, "")
    assert replaced.out.splitlines() == [
        f"registered sync config work2: product {PRODUCT} in default with {WORK}",
        f"retired sync config {NAME}, from whose last read of GitHub work2 goes on",
        "sync config work2: 3 issues on GitHub and 3 local issues in its sync sets, 3 pairs",
        "A sync run would write nothing to either side.",
        WITHOUT_A_TWIN.format("1 local issue stays"),
    ]
    assert (held, pairs()) == ({FOLD: f"{WORK}#2", "2-search-is-slow": there, "3-dark-mode": f"{WORK}#3"}, held)
    assert (found["created"], found["status"], found["open_items"]) == ({"local": [], "github": []}, 0, [])
    assert (len(issues_of(sync.github, WORK)), text_of(store, "4-export-to-pdf")) == (3, issue("Export to PDF"))


@pytest.mark.parametrize("select", ["github", "local"])
def test_a_relation_between_two_pairs_is_synced_whatever_select_says(sync, isolated, tmp_path, select):
    """A sync config that syncs the children of an issue merges the parent of each of its pairs under every value
    of `select`, each way: a local issue that became a child of another has its twin linked, and a twin that was
    linked under the twin of another pair makes its local issue a child. A relation never brings an issue into a
    sync set: a child that has no twin gets none with `github`, and a sub-issue that no local issue names gets no
    local issue with `local`."""
    names = (ch.P, ch.Q, ch.C, ch.X)
    store, twins = ch.family(sync, isolated, config=gs.coduck_config(more=selecting(select, 'relations = ["children"]\n')), names=names)
    p, q, c, x = (twins[name] for name in names)
    ch.report(sync, tmp_path)

    ch.edited(store, twins, {ch.P: [ch.C]})
    sync.github.sub_issue(q, x)
    carried = ch.report(sync, tmp_path)
    alone = "5-the-depth"
    if select == "github":
        sf.hand_commit(store, {f"issues/{alone}.md": sf.issue("The depth", product=ch.ONE, state="todo"), f"issues/{ch.P}.md": ch.local(ch.P, p, [ch.C, alone])}, when=None)
    else:
        sync.github.sub_issue(p, sync.github.issue(ch.WORK, "The depth", status="Todo"))
    after, document = ch.report(sync, tmp_path), ch.planned(sync, tmp_path)

    assert ch.of_parent(carried) == ([ch.pushed(ch.C, c, None, p)], [ch.pushed(ch.X, x, None, ch.Q)])
    assert (sync.github.parent_of(c), ch.children_of(store, ch.Q), carried["status"]) == (p, [ch.X], 0)
    assert (ch.of_parent(after), after["created"], after["status"], after["open_items"]) == (([], []), {"local": [], "github": []}, 0, [])
    assert document["not_selected"] == ([{"local": alone}] if select == "github" else [{"github": f"{ch.WORK}#5"}])
    assert (len(issues_of(sync.github, ch.WORK)), len(files_of(store))) == ((4, 5) if select == "github" else (5, 4))


@pytest.mark.parametrize("select", ["github", "local"])
def test_a_project_sync_takes_what_has_a_counterpart_into_the_project_and_leaves_the_rest(sync, isolated, tmp_path, select):
    """A project sync with a parent issue, end to end. With `github` an issue that was put onto the board and has
    no twin stays on the board, without one, and is counted, and one that has a twin has it linked under the parent
    issue. With `local` a sub-issue that no local issue names stays as it is and is counted, and the twin of a
    local issue brings that issue onto the board. The pair of the project is merged under every value."""
    parent = tp.hub(sync)
    twin = sync.github.issue(tp.WORK, "Sort by date", status="In progress")
    orphan = sync.github.issue(tp.WORK, "From work", status="Todo")
    if select == "local":
        sync.github.sub_issue(parent, twin)
        sync.github.sub_issue(parent, orphan)
    issues = {FOLD: tp.issue("Fold accents"), "2-sort-by-date": tp.issue("Sort by date", "in progress", twin=twin)}
    on_board = (FOLD, "2-sort-by-date") if select == "github" else ()
    store = tp.started(sync, isolated, issues, on_board, config=tp.parent_config(more=selecting(select)))

    document = tp.planned(sync, tmp_path)
    found = tp.report(sync, tmp_path)

    moved = {"local": "2-sort-by-date", "github": twin, "attribute": "projects", "from": False, "to": True}
    assert {"local": tp.KEY, "github": parent} in document["sets"]["paired"]
    assert (found["created"], found["status"], found["open_items"]) == ({"local": [], "github": []}, 0, [])
    assert (files_of(store), text_of(store, FOLD), len(issues_of(sync.github, tp.WORK))) == ([FOLD, "2-sort-by-date"], issues[FOLD], 3)
    if select == "github":
        assert (document["not_selected"], tp.membership(found)) == ([{"local": FOLD}], ([moved], []))
        assert (sync.github.sub_issues(parent), sf.file_at(store, tp.BOARD_FILE)) == ([twin], tp.board(FOLD, "2-sort-by-date"))
    else:
        assert (document["not_selected"], tp.membership(found)) == ([{"github": orphan}], ([], [moved]))
        assert (sync.github.sub_issues(parent), sf.file_at(store, tp.BOARD_FILE)) == ([twin, orphan], tp.board("2-sort-by-date"))


def test_the_refusal_of_a_public_repository_says_what_the_sync_config_does_there(sync, isolated, tmp_path):
    """A public repository needs -y under every value of `select`, and the refusal says what the sync config does
    there: one that selects on GitHub alone creates no twin, and writes the issues of its pairs, so the refusal
    names the repository as the one whose issues the sync config writes; any other creates twins in it."""
    gs.seeded(isolated)
    sync.github.repo(CLIENT, private=False)
    files = {select: sync.written(select, gs.coduck_config(repo=CLIENT, more=selecting(select))) for select in syncconfig.SELECTS}

    refused = {select: sync.run(tmp_path, "gh", "sync", "new", select, file) for select, file in files.items()}
    agreed = sync.run(tmp_path, "gh", "sync", "new", "-y", "github", files["github"])

    public = "is public, so anyone can read everything that is synced there; agree to that with -y\n"
    creates, writes_there = (f"coduck: the repository {CLIENT}, {what}, {public}" for what in ("in which the sync config creates twins", "whose issues the sync config writes"))
    assert {select: sf.outcome(ran) for select, ran in refused.items()} == {"both": (1, "", creates), "local": (1, "", creates), "github": (1, "", writes_there)}
    assert (agreed.status, agreed.err, [row["name"] for row in syncdb.Db().configs()]) == (0, "", ["github"])


def test_the_repository_that_must_be_agreed_to_is_the_one_whose_issues_are_written(sync, isolated, tmp_path):
    """A product sync can name in `create_in` another repository for its new twins than the one whose issues it
    syncs. One that selects on GitHub alone creates no twin, so what it writes on GitHub are the issues of the
    repository it syncs: that one needs -y where it is public, and the refusal names it, while a public repository
    of `create_in`, in which it creates nothing, needs none. Any other sync config needs -y for the repository in
    which it creates twins, as ever."""
    gs.seeded(isolated)
    sync.github.repo(CLIENT, private=False)
    sync.github.repo(WORK)

    def new(name: str, repo: str, create_in: str, select: str) -> Result:
        file = sync.written(name, gs.coduck_config(repo=repo, more=f'create_in = "{create_in}"\n\n{selecting(select)}'))
        return sync.run(tmp_path, "gh", "sync", "new", name, file)

    synced = {select: new(f"{select}-syncs-the-public-one", CLIENT, WORK, select) for select in ("github", "both")}
    creates = {select: new(f"{select}-creates-in-the-public-one", WORK, CLIENT, select) for select in ("github", "both")}

    public = "is public, so anyone can read everything that is synced there; agree to that with -y\n"
    assert sf.outcome(synced["github"]) == (1, "", f"coduck: the repository {CLIENT}, whose issues the sync config writes, {public}")
    assert sf.outcome(creates["both"]) == (1, "", f"coduck: the repository {CLIENT}, in which the sync config creates twins, {public}")
    assert [(ran.status, ran.err) for ran in (synced["both"], creates["github"])] == [(0, ""), (0, "")]
    assert [row["name"] for row in syncdb.Db().configs()] == ["both-syncs-the-public-one", "github-creates-in-the-public-one"]


def test_a_change_of_an_issue_that_is_not_selected_starts_no_sync_run_of_a_watch(isolated):
    """A watch makes a sync run where a local issue changed that is in the sync set of its sync config. For one
    that selects on GitHub alone, a local issue without a twin is in none, so a change of it starts no sync run,
    while a change of an issue that has a twin starts one as ever."""
    gs.seeded(isolated, {FOLD: issue("Fold accents"), "2-sort-by-date": issue("Sort by date", twin=f"{WORK}#2")})
    configs = [syncconfig.checked(syncconfig.parsed(gs.coduck_config(more=selecting(select))), Path.home()) for select in ("github", "both")]

    heard = [syncrun.heard(config, "default", frozenset(), [{"kind": "issue", "name": name}]) for config in configs for name in (FOLD, "2-sort-by-date")]

    assert heard == [False, True, True, True]


# ==== where select meets create_with


# For each value that creates nothing on one side: create_with of that side, the label it names, and the line of the
# creates of the plan, which creates on the other side alone.
NOWHERE = {
    "github": ('[product.github.create_with]\nlabels = ["Python"]\n', "Python", "A sync run would create 0 issues on GitHub and 1 issue locally."),
    "local": ('[product.coduck.create_with]\nlabels = ["from-github"]\n', "from-github", "A sync run would create 1 issue on GitHub and 0 issues locally."),
}


@pytest.mark.parametrize("select", list(NOWHERE))
def test_create_with_of_a_side_that_creates_nothing_gives_its_labels_to_no_issue(sync, isolated, tmp_path, select):
    """Rules 938 and 939: create_with of the side on which a sync config creates nothing, that of GitHub with
    `github` and the local one with `local`, is taken and gives its labels to no issue, not even to one that the
    sync config creates on the other side. Its labels stay out of the merge all the same: the issue that comes over
    with the label is created without it, and where a person gives it with another label to an issue of a pair, the
    other label is carried alone. The document of the plan holds create_with and then not_selected, and no line of
    the plan names a label."""
    sync.github.repo(WORK)
    pair_twin = sync.github.issue(WORK, "Sort by date", status="Todo")
    coming = sync.github.issue(WORK, "Search is slow", labels=["Python", "bug"])
    table, label, creates = NOWHERE[select]
    store = started(sync, isolated, {FOLD: issue("Fold accents", labels=["from-github", "search"]), "2-sort-by-date": issue("Sort by date", twin=pair_twin)}, gs.coduck_config(more=f"{table}\n{selecting(select)}"))

    lines, document = printed(sync, tmp_path), planned(sync, tmp_path)
    first = report(sync, tmp_path)
    if select == "github":
        sync.github.edit(pair_twin, labels=[label, "urgent"])
    else:
        sf.hand_commit(store, {"issues/2-sort-by-date.md": issue("Sort by date", labels=[label, "urgent"], twin=pair_twin)}, when=None)
    second, third = report(sync, tmp_path), report(sync, tmp_path)

    carried = [{"local": "2-sort-by-date", "github": pair_twin, "attribute": "labels", "from": [], "to": ["urgent"]}]
    made = [body["labels"] for _, body in asked(sync.github, "create")]
    assert (list(document), document["create_with"]) == ([*PLAN_KEYS, "create_with", "not_selected"], {"github": [label] if select == "github" else [], "local": [label] if select == "local" else []})
    assert (lines[lines.index(creates) + 1], [line for line in lines if line.startswith("Each issue")]) == (WITHOUT_A_TWIN.format("1 local issue stays") if select == "github" else WITHOUT_A_LOCAL_ISSUE.format("1 issue on GitHub stays"), [])
    if select == "github":
        arrived = "3-search-is-slow"
        assert (first["created"], made, document["not_selected"]) == ({"local": [{"local": arrived, "github": coming, "where": PRODUCT}], "github": []}, [], [{"local": FOLD}])
        assert (files_of(store), text_of(store, arrived), text_of(store, "2-sort-by-date")) == ([FOLD, "2-sort-by-date", arrived], issue("Search is slow", "inbox", labels=["bug"], twin=coming), issue("Sort by date", twin=pair_twin, labels=["urgent"]))
        assert (second["pulled"], second["pushed"], writes(sync.github)) == (carried, [], [])
    else:
        new_twin = f"{WORK}#3"
        assert (first["created"], made, document["not_selected"]) == ({"local": [], "github": [{"local": FOLD, "github": new_twin, "where": WORK}]}, [["search"]], [{"github": coming}])
        assert (files_of(store), [sync.github.state_of(twin)["labels"] for twin in (new_twin, pair_twin, coming)]) == ([FOLD, "2-sort-by-date"], [["search"], ["urgent"], ["Python", "bug"]])
        assert (second["pushed"], second["pulled"], writes(sync.github)) == (carried, [], ["create None", f"set-status {new_twin}", f"add-labels {pair_twin}"])
    assert [(one["status"], one["open_items"], one["conflicts"], one["stays_local"]) for one in (first, second, third)] == [(0, [], [], [])] * 3
    assert (third["pushed"], third["pulled"], third["created"]) == ([], [], {"local": [], "github": []})


# ==== the documents


def said(path: Path) -> str:
    """A text as one line of its words."""
    return " ".join(path.read_text().split())


def test_the_documents_and_the_help_say_what_select_does(sync, tmp_path):
    """The page on the GitHub sync and the reference show the key with a value, the two lines by which a plan
    counts the issues that are not selected, as the plan prints them, and the key of its document; the skill names
    the key and that line; the help of coduck gh sync plan names the line and the key, and that of coduck gh sync
    new what the refusal of a public repository says. No document says any more that nothing acts on the key.
    Where the two pages give the first line of a plan, they say what it counts: that there can be more pairs than
    local issues, since a pair is counted where one of its issues is in a sync set, and that an issue which is not
    selected is in no sync set and in neither number."""
    pages = {name: said(ROOT / "docs" / name) for name in ("sync.md", "reference.md")}
    skill = said(ROOT / "src" / "coduck" / "SKILL.md")
    helped: dict[str, Result] = {verb: sync.run(tmp_path, "gh", "sync", verb, "-h") for verb in ("plan", "new")}
    help_of = {verb: " ".join(ran.out.split()) for verb, ran in helped.items()}
    lines = [WITHOUT_A_TWIN.format("3 local issues stay"), WITHOUT_A_LOCAL_ISSUE.format("1 issue on GitHub stays")]

    assert [(name, wanted) for name, page in pages.items() for wanted in ('select = "github"', *lines, "`not_selected`") if wanted not in page] == []
    assert [name for name, page in pages.items() if "`select` selects issues on both sides, whatever it says" in page] == []
    assert [wanted for wanted in ('select = "github"', "without a twin: this sync config selects issues on GitHub alone") if wanted not in skill] == []
    assert [wanted for wanted in ("stay without a twin", "stay without a local issue", "not_selected") if wanted not in help_of["plan"]] == []
    assert "whose issues it writes" in help_of["new"]
    counted = {
        "sync.md": ("6 issues on GitHub and 2 local issues in its sync sets, 6 pairs", "A pair is merged where one of its issues is in a sync set, so there can be more pairs than local issues", "is in no sync set and in neither number"),
        "reference.md": ("N issues on GitHub and M local issues in its sync sets, P pairs", "A pair is counted where one of its issues is in a sync set, so P can be more than M", "is in no sync set, and in neither number"),
    }
    assert [(name, wanted) for name, wants in counted.items() for wanted in wants if wanted not in pages[name]] == []
