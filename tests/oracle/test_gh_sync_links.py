"""Rule 733: the link of a plan to CoDuck's page is the Issues list with a filter, of the filter language, that
keeps the local issues which a sync run of the sync config would create twins from: those of its local sync set
that have no twin. The filter is a tree made of the sync config (`syncrun.without_twin`): no twin, the product or
the project, the states that the filter of both sides and the local filter pass, with the default of the local
side where neither names one, their labels, assignees and milestones, each by the name the local side has for
it, the projects of the local filter, and the day of `since`. A sync config that has no local issue of the page to
look at first has no filter and so no such link: one for files, one with `select = "github"`, and one whose filters
pass no state together. The address holds the text of that tree in `q` and `state=all`, and nothing else.

So the list at the link shows the issues that the plan has a create for, and neither the lines of a plan nor its
document count issues shown too many. Three rules of a sync config the language says more widely than the sync
reads them: a project, which a filter keeps also for a part of an issue on the board; `since`, which a filter
reads of the latest activity; and a milestone, which a filter compares without regard to case. For a sync config
that holds one of them, the links of a plan hold how many issues the list shows that a sync run would not create
and which issues a filter cannot leave out, and a plan says both in a line where that number is not 0. The
Issues list of the page leaves out the inbox whatever its filter keeps. So for a sync config whose filters pass the
state `inbox`, the links hold how many issues of the inbox a sync run would create a twin from, and a plan says in
a line that the list does not show them. Every such number is counted on the commit of main that the plan was made
of.

The table of the filters needs no repository; the rest run the commands in the child Python of
`tests/ghsyncfixtures.py` against the stand-in for GitHub of `tests/ghapi.py`. No test reaches GitHub."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import test_gh_sync_created_parent as tc
import test_gh_sync_parent as tp
import test_gh_sync_project as tj
import test_gh_sync_run as tr

import ghfixtures as gh
import ghsyncfixtures as gs
import gitfixtures as g
import pagefixtures as pf
import statefixtures as sf
from coduck import filters, issues, state, syncconfig, syncplan, syncrun
from pagefixtures import cd

PRODUCT, REPO = gs.PRODUCT, gs.REPO
NAME = "work"
PAGE = "http://localhost:8090/issues"
# What a filter cannot leave out, as the links of a plan name it.
A_PART = "an issue that is only a part of an issue on a board"
ONLY_SAID = "an issue of which only a comment or an attached file is from the day of since or later"
OTHER_CASE = "an issue whose milestone differs from the one named by the case of a letter"
# The start of the filter of the smallest product sync of the tests, and its default of the states.
ROOTED = f"no:twin product:{PRODUCT}"
TAKEN_ON = "-state:inbox,proposed"
# The line under the link of a plan for the issues of the inbox, which the list at the link leaves out.
ONE_IN_THE_INBOX = "                   (does not show 1 issue in the inbox that a sync run would create a twin from: coduck issue list -q with this filter lists it)"
BOTH, LOCAL = "[sync.filters]\n", "[product.coduck.filters]\n"
SEVEN = '["inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled"]'
# A filter of both sides on a label, an assignee, a milestone and a state, with a row of each that gives the value
# another name on GitHub: the filter names the local one.
MAPPED = (
    '[sync.filters]\nlabels = { all = ["bug"] }\nassignees = { any = ["ada"] }\nmilestone = ["next"]\nstate = ["todo"]\n\n'
    '[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n\n'
    '[[sync.value_mappings.assignees]]\nlocal = "ada"\ngithub = "alovelace"\n\n'
    '[[sync.value_mappings.milestone]]\nlocal = "next"\ngithub = "1.9"\n\n'
    '[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "In review"\n'
)
# Each kind of sync config with the text of its filter and what that filter cannot leave out.
FILTERS = [
    ("a product sync", gs.coduck_config(), f"{ROOTED} {TAKEN_ON}", []),
    (
        "labels of which an issue holds every one and labels of which it holds one",
        gs.coduck_config(more=f'{BOTH}labels = {{ all = ["shared", "needs triage"] }}\n\n{LOCAL}labels = {{ any = ["search", "a,b", "c"] }}\n'),
        f'{ROOTED} {TAKEN_ON} label:shared label:"needs triage" label:search,"a,b",c',
        [],
    ),
    ("states of the local filter", gs.coduck_config(more=f'{LOCAL}state = ["todo", "in progress", "inbox"]\n'), f'{ROOTED} state:inbox,todo,"in progress"', []),
    ("states of both sides under the default of the local side", gs.coduck_config(more=f'{BOTH}state = ["proposed", "todo", "complete"]\n'), f"{ROOTED} state:todo,complete", []),
    ("states of both filters", gs.coduck_config(more=f'{BOTH}state = ["todo", "paused"]\n\n{LOCAL}state = ["paused", "inbox"]\n'), f"{ROOTED} state:paused", []),
    ("every state", gs.coduck_config(more=f"{LOCAL}state = {SEVEN}\n"), ROOTED, []),
    ("a state that is none beside one that is, which the sync compares as it is written", gs.coduck_config(more=f'{LOCAL}state = ["Todo", "open", "paused"]\n'), f"{ROOTED} state:paused", []),
    (
        "assignees",
        gs.coduck_config(more=f'{BOTH}assignees = {{ any = ["ada", "grace"] }}\n\n{LOCAL}assignees = {{ all = ["mallard", "drake"] }}\n'),
        f"{ROOTED} {TAKEN_ON} assignee:ada,grace assignee:mallard assignee:drake",
        [],
    ),
    ("milestones", gs.coduck_config(more=f'{BOTH}milestone = ["1.8"]\n\n{LOCAL}milestone = ["1.8", "next up"]\n'), f'{ROOTED} {TAKEN_ON} milestone:1.8 milestone:1.8,"next up"', [OTHER_CASE]),
    ("projects of the local filter", gs.coduck_config(more=f'{LOCAL}projects = {{ any = ["3-search", "4-export"] }}\n'), f"{ROOTED} {TAKEN_ON} project:3-search,4-export", [A_PART]),
    ("since", gs.coduck_config(more='[sync]\nsince = "2026-12-01"\n'), f"{ROOTED} {TAKEN_ON} updated:>=2026-12-01", [ONLY_SAID]),
    ("a project sync with a GitHub Project", tj.project_config(), f"no:twin project:{tj.PROJECT} {TAKEN_ON}", [A_PART]),
    ("a project sync with a parent issue", tp.parent_config(), f"no:twin project:{tp.PROJECT} {TAKEN_ON}", [A_PART]),
    ("a project sync that creates its parent issue", tc.creating(), f"no:twin project:{tp.PROJECT} {TAKEN_ON}", [A_PART]),
    ("issues selected on both sides", gs.coduck_config(more='[sync]\nselect = "both"\n'), f"{ROOTED} {TAKEN_ON}", []),
    ("issues selected locally alone", gs.coduck_config(more='[sync]\nselect = "local"\n'), f"{ROOTED} {TAKEN_ON}", []),
    ("values that have another name on GitHub", gs.coduck_config(more=MAPPED), f"{ROOTED} state:todo label:bug assignee:ada milestone:next", [OTHER_CASE]),
    (
        "every rule at once",
        tp.parent_config(
            more='[sync]\nsince = "2026-12-01"\n\n[sync.filters]\nstate = ["todo", "in progress", "paused"]\nlabels = { any = ["shared", "core"] }\nmilestone = ["1.8"]\n\n'
            '[project.coduck.filters]\nstate = ["todo", "paused", "complete"]\nassignees = { all = ["ada"] }\nprojects = { all = ["3-search"] }\n'
        ),
        f"no:twin project:{tp.PROJECT} state:todo,paused label:shared,core assignee:ada milestone:1.8 project:3-search updated:>=2026-12-01",
        [A_PART, OTHER_CASE, ONLY_SAID],
    ),
]
# The sync configs that have no filter. Three have no local issue of the page to look at first: one for files, one
# that selects issues on GitHub alone, and one whose filters pass no state together. Two have a filter that no text
# says: one that would be longer than a filter may be, and one that names a value with a character that no filter
# holds.
UNSAID = [
    ("a sync config for files", gs.files_config(Path("/tmp/issues"))),
    ("issues selected on GitHub alone", gs.coduck_config(more=f'[sync]\nselect = "github"\nsince = "2026-12-01"\n\n{BOTH}labels = {{ all = ["shared"] }}\n')),
    ("states that no issue passes together", gs.coduck_config(more=f'{BOTH}state = ["todo"]\n\n{LOCAL}state = ["paused"]\n')),
    ("a state of both sides that the default of the local side leaves out", gs.coduck_config(more=f'{BOTH}state = ["inbox", "proposed"]\n')),
    ("states that are none, which the sync compares as it is written", gs.coduck_config(more=f'{LOCAL}state = ["Todo", "open"]\n')),
    ("a filter of more than a thousand characters", gs.coduck_config(more=f"{BOTH}labels = {{ all = {json.dumps([f'a-label-of-some-length-{n}' for n in range(40)])} }}\n")),
    ("a label with a line end", gs.coduck_config(more=f'{BOTH}labels = {{ all = ["two\\nlines"] }}\n')),
]


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def config_of(text: str) -> syncconfig.Config:
    return syncconfig.checked(syncconfig.parsed(text), Path.home())


def issue(title: str, state: str = "todo", **fields) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, **fields)


def planned(sync: gs.Sync, cwd: Path, name: str = NAME) -> dict:
    """The document of the plan of a sync run, which writes nothing."""
    ran = sync.run(cwd, "gh", "sync", "plan", "-j", name)
    assert (ran.status, ran.err) == (0, ""), (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def printed(sync: gs.Sync, cwd: Path, name: str = NAME) -> list[str]:
    """The lines that coduck gh sync plan prints from the one that names the links on."""
    ran = sync.run(cwd, "gh", "sync", "plan", name)
    assert (ran.status, ran.err) == (0, ""), (ran.status, ran.out, ran.err)
    lines = ran.out.splitlines()
    return lines[lines.index("To look at them first:") :] if "To look at them first:" in lines else []


def synced(sync: gs.Sync, cwd: Path, name: str = NAME) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran = sync.run(cwd, "gh", "sync", "run", "-j", "-y", name, timeout=120)
    assert ran.status == 0, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def creates(document: dict) -> list[str]:
    """The local issues that a plan has a create for, in the order of names."""
    return [step["local"] for step in document["steps"] if step["step"] == "create-github" and not syncplan.is_project(step["local"])]


def text_of(link: str) -> str:
    """The filter of a link to CoDuck's page, which is the Issues list with that filter and every state, and with
    nothing else in its address."""
    found = urlsplit(link)
    query = parse_qs(found.query, strict_parsing=True)
    assert (f"{found.scheme}://{found.netloc}{found.path}", found.fragment, sorted(query), query["state"]) == (PAGE, "", ["q", "state"], ["all"])
    (text,) = query["q"]
    return text


def kept(text: str) -> list[str]:
    """The issues that a filter keeps of what main holds now, in the order of names."""
    return issues.matching(issues.catalog(state.read()), issues.issue_filter(text))


def shows_what_it_creates_from(sync: gs.Sync, cwd: Path, name: str = NAME) -> tuple[str, list[str]]:
    """Holds the link of the plan to the issues the plan has a create for; answers the filter of the link and
    those issues."""
    document = planned(sync, cwd, name)
    text = text_of(document["links"]["local"])
    assert kept(text) == creates(document)
    return text, creates(document)


@pytest.mark.parametrize(("config", "text", "left_in"), [case[1:] for case in FILTERS], ids=[case[0] for case in FILTERS])
def test_the_filter_of_a_sync_config_is_a_tree_with_one_text(config, text, left_in):
    """The filter of what a sync run would create twins from, for each kind of sync config: a tree made by code,
    whose text the language reads back as the same tree and takes for an issue, so that the table of an issue can
    say every rule the tree holds; and with it the issues that a filter cannot leave out for that sync config."""
    found = syncrun.without_twin(config_of(config))

    assert found is not None
    tree, cannot = found
    assert (filters.written(tree), list(cannot)) == (text, left_in)
    assert issues.issue_filter(text) == tree
    assert filters.checked(tree, issues.ISSUE_ATTRIBUTES) == tree


@pytest.mark.parametrize("config", [case[1] for case in UNSAID], ids=[case[0] for case in UNSAID])
def test_a_sync_config_with_nothing_to_look_at_or_no_text_for_its_filter_has_none(config):
    """A sync config for files has no filter, since its issues are no issues of the page, and neither has one
    that selects no local issue, one with `select = "github"` and one whose filters pass no state together:
    there is nothing to look at first on that side, and no filter that keeps nothing is written for it. Neither
    has one whose filter no text says: one longer than a filter may be, and one that names a value with a control
    character, which no filter holds."""
    assert syncrun.without_twin(config_of(config)) is None


def test_the_link_of_a_product_sync_shows_exactly_what_the_plan_creates_from(sync, isolated, tmp_path):
    """The link of a plan is the Issues list with the filter of the sync config in `q` and every state, escaped
    as an address is, and its links hold no count. The filter keeps the issues that the plan has a create for:
    not the one in the inbox and not the proposed one, which the local sync set leaves out, and after a sync run
    not the issues that got a twin."""
    store = gs.seeded(isolated, gs.ISSUES)
    sync.github.repo(REPO)
    sync.registered(NAME, gs.coduck_config())

    first = planned(sync, tmp_path)
    before = shows_what_it_creates_from(sync, tmp_path)
    synced(sync, tmp_path)
    nothing_left = planned(sync, tmp_path)
    sf.hand_commit(store, {"issues/5-wrap-lines.md": issue("Wrap lines", state="complete"), "issues/6-undo.md": issue("Undo", state="inbox")}, when=None)
    after = shows_what_it_creates_from(sync, tmp_path)

    link = f"{PAGE}?q=no%3Atwin+product%3A{PRODUCT}+-state%3Ainbox%2Cproposed&state=all"
    assert first["links"] == {"local": link, "github": None}
    assert before == (f"{ROOTED} {TAKEN_ON}", ["1-fold-accents", "2-sort-by-date"])
    assert (creates(nothing_left), nothing_left["links"]) == ([], {"local": None, "github": None})
    assert after == (f"{ROOTED} {TAKEN_ON}", ["5-wrap-lines"])
    assert printed(sync, tmp_path) == ["To look at them first:", f"  on this machine  {link}"]


def test_the_link_of_a_product_sync_with_filters_shows_exactly_what_the_plan_creates_from(sync, isolated, tmp_path):
    """The filter of both sides and the local filter of a product sync, each rule as the local side has it: every
    label of one, one label of the other, a state, one of two assignees in whatever case, and a milestone. Each
    issue but two fails one rule, and the link shows those two; after a sync run it shows the one that came
    since."""
    filtered = (
        '[sync.filters]\nlabels = { all = ["shared"] }\nmilestone = ["1.8"]\n\n'
        '[product.coduck.filters]\nstate = ["todo", "proposed"]\nlabels = { any = ["search", "export"] }\nassignees = { any = ["ada", "grace"] }\n'
    )
    held = {
        "1-fold-accents": issue("Fold accents", labels=["shared", "search"], assignees=["ada"], milestone="1.8"),
        "2-sort-by-date": issue("Sort by date", state="proposed", labels=["Shared", "export", "more"], assignees=["mallard", "Grace"], milestone="1.8"),
        "3-no-label-of-both": issue("No label of both", labels=["search"], assignees=["ada"], milestone="1.8"),
        "4-no-label-of-ours": issue("No label of ours", labels=["shared"], assignees=["ada"], milestone="1.8"),
        "5-another-state": issue("Another state", state="in progress", labels=["shared", "search"], assignees=["ada"], milestone="1.8"),
        "6-another-assignee": issue("Another assignee", labels=["shared", "search"], assignees=["mallard"], milestone="1.8"),
        "7-no-milestone": issue("No milestone", labels=["shared", "search"], assignees=["ada"]),
        "8-another-product": sf.issue("Another product", product="2-notes", state="todo", labels=["shared", "search"], assignees=["ada"], milestone="1.8"),
    }
    store = gs.seeded(isolated, held, {PRODUCT: sf.product("Work"), "2-notes": sf.product("Notes")})
    sync.github.repo(REPO, assignable=(gh.LOGIN, "ada", "grace", "mallard"), milestones=("1.8",))
    sync.registered(NAME, gs.coduck_config(more=filtered))

    before = shows_what_it_creates_from(sync, tmp_path)
    links = planned(sync, tmp_path)["links"]
    synced(sync, tmp_path)
    sf.hand_commit(store, {"issues/9-wrap-lines.md": issue("Wrap lines", labels=["shared", "export"], assignees=["grace"], milestone="1.8")}, when=None)
    after = shows_what_it_creates_from(sync, tmp_path)

    text = f"{ROOTED} state:proposed,todo label:shared label:search,export assignee:ada,grace milestone:1.8"
    assert before == (text, ["1-fold-accents", "2-sort-by-date"])
    assert after == (text, ["9-wrap-lines"])
    assert (links["shown_too_many"], links["cannot_leave_out"], printed(sync, tmp_path)[2:]) == (0, [OTHER_CASE], [])


def test_the_filter_names_each_value_as_the_local_side_has_it_where_github_has_another_name(sync, isolated, tmp_path):
    """The filters of a sync config hold the values of the local side, and an attribute value mapping gives one
    another name on GitHub. The filter of the link names the local one: each issue but one fails one rule by
    holding the name that GitHub has for a label, an assignee or a milestone, or a state that the filter of both
    sides leaves out, and the link shows the one that the plan creates from; after a sync run it shows the one
    that came since."""
    held = {
        "1-fold-accents": issue("Fold accents", labels=["bug"], assignees=["ada"], milestone="next"),
        "2-the-label-of-github": issue("The label of GitHub", labels=["defect"], assignees=["ada"], milestone="next"),
        "3-the-login-of-github": issue("The login of GitHub", labels=["bug"], assignees=["alovelace"], milestone="next"),
        "4-the-milestone-of-github": issue("The milestone of GitHub", labels=["bug"], assignees=["ada"], milestone="1.9"),
        "5-another-state": issue("Another state", state="paused", labels=["bug"], assignees=["ada"], milestone="next"),
    }
    store = gs.seeded(isolated, held)
    sync.github.repo(REPO, assignable=(gh.LOGIN, "alovelace"), milestones=("1.9",))
    sync.registered(NAME, gs.coduck_config(more=MAPPED))

    before = shows_what_it_creates_from(sync, tmp_path)
    links = planned(sync, tmp_path)["links"]
    made = synced(sync, tmp_path)["created"]["github"]
    sf.hand_commit(store, {"issues/9-wrap-lines.md": issue("Wrap lines", labels=["Bug", "more"], assignees=["Ada"], milestone="next")}, when=None)
    after = shows_what_it_creates_from(sync, tmp_path)

    text = f"{ROOTED} state:todo label:bug assignee:ada milestone:next"
    twin = sync.github.state_of(made[0]["github"])
    assert before == (text, ["1-fold-accents"])
    assert (twin["labels"], twin["assignees"], twin["milestone"]) == (["defect"], ["alovelace"], "1.9")
    assert after == (text, ["9-wrap-lines"])
    assert links == {"local": f"{PAGE}?q=no%3Atwin+product%3A{PRODUCT}+state%3Atodo+label%3Abug+assignee%3Aada+milestone%3Anext&state=all", "github": None, "shown_too_many": 0, "cannot_leave_out": [OTHER_CASE]}


def test_a_link_of_a_sync_config_that_takes_the_inbox_counts_the_issues_that_the_list_does_not_show(sync, isolated, tmp_path, coduck):
    """The Issues list of the page leaves out the inbox whatever its filter keeps. Where the filters of a sync
    config pass the state `inbox`, the filter of the link keeps the issue of the inbox that the plan creates
    from, and the list at the link does not show it. So the links of such a sync config hold how many issues of
    the inbox a sync run would create a twin from, the plan says so in a line under the link while that number is
    not 0, and `coduck issue list -q` with the filter lists them. After a sync run the number is that of the
    issues that came since."""
    store = gs.seeded(isolated, gs.ISSUES)
    sync.github.repo(REPO)
    sync.registered(NAME, gs.coduck_config(more=f'{LOCAL}state = ["inbox", "todo"]\n'))

    before = shows_what_it_creates_from(sync, tmp_path)
    document = planned(sync, tmp_path)
    lines = printed(sync, tmp_path)
    listed = coduck.ok(tmp_path, "issue", "list", "-q", before[0]).out
    synced(sync, tmp_path)
    sf.hand_commit(store, {"issues/5-wrap-lines.md": issue("Wrap lines"), "issues/6-undo.md": issue("Undo", state="inbox"), "issues/7-redo.md": issue("Redo", state="inbox")}, when=None)
    after = shows_what_it_creates_from(sync, tmp_path)
    then = planned(sync, tmp_path)["links"]
    emptied = {name: issue(title) for name, title in (("6-undo", "Undo"), ("7-redo", "Redo"))}
    sf.hand_commit(store, {f"issues/{name}.md": text for name, text in emptied.items()}, when=None)
    none_there = (planned(sync, tmp_path)["links"], printed(sync, tmp_path))

    text = f"{ROOTED} state:inbox,todo"
    link = f"{PAGE}?q=no%3Atwin+product%3A{PRODUCT}+state%3Ainbox%2Ctodo&state=all"
    assert before == (text, ["1-fold-accents", "3-crash-on-paste"])
    assert document["links"] == {"local": link, "github": None, "not_shown": 1}
    assert lines == ["To look at them first:", f"  on this machine  {link}", ONE_IN_THE_INBOX]
    assert sorted(line.split()[0] for line in listed.splitlines() if line.split()[0] in gs.ISSUES) == ["1-fold-accents", "3-crash-on-paste"]
    assert (after, then) == ((text, ["5-wrap-lines", "6-undo", "7-redo"]), {"local": link, "github": None, "not_shown": 2})
    assert none_there == ({"local": link, "github": None, "not_shown": 0}, ["To look at them first:", f"  on this machine  {link}"])


def test_the_link_of_a_project_sync_with_a_github_project_shows_exactly_what_the_plan_creates_from(sync, isolated, tmp_path):
    """A project sync with a GitHub Project: the filter names the project, and the link shows the issues of the
    board that the plan creates twins from, not the one off the board and not the proposed one on it."""
    held = {"1-read-tokens": tj.issue("Read tokens"), "2-build-a-tree": tj.issue("Build a tree", state="in progress"), "3-report-errors": tj.issue("Report errors", state="proposed"), "4-off-the-board": tj.issue("Off the board")}
    store = tj.started(sync, isolated, held, ("1-read-tokens", "2-build-a-tree", "3-report-errors"))

    before = shows_what_it_creates_from(sync, tmp_path, tj.NAME)
    links = planned(sync, tmp_path, tj.NAME)["links"]
    synced(sync, tmp_path, tj.NAME)
    tj.edited(store, {"issues/5-recover.md": tj.issue("Recover"), tj.BOARD_FILE: tj.board("1-read-tokens", "2-build-a-tree", "3-report-errors", "5-recover")})
    after = shows_what_it_creates_from(sync, tmp_path, tj.NAME)

    text = f"no:twin project:{tj.PROJECT} {TAKEN_ON}"
    assert before == (text, ["1-read-tokens", "2-build-a-tree"])
    assert after == (text, ["5-recover"])
    assert links == {"local": f"{PAGE}?q=no%3Atwin+project%3A{tj.PROJECT}+-state%3Ainbox%2Cproposed&state=all", "github": None, "shown_too_many": 0, "cannot_leave_out": [A_PART]}


def test_the_link_of_a_project_sync_with_a_parent_issue_shows_exactly_what_the_plan_creates_from(sync, isolated, tmp_path):
    """A project sync with a parent issue, whose project is a pair of its own and no issue of the list: the link
    shows the issues of the board that the plan creates twins from."""
    held = {"1-fold-accents": tp.issue("Fold accents"), "2-sort-by-date": tp.issue("Sort by date", state="paused"), "3-crash-on-paste": tp.issue("Crash on paste", state="inbox"), "4-off-the-board": tp.issue("Off the board")}
    store = tp.started(sync, isolated, held, ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste"))

    before = shows_what_it_creates_from(sync, tmp_path, tp.NAME)
    synced(sync, tmp_path, tp.NAME)
    tp.edited(store, {"issues/5-split-panes.md": tp.issue("Split panes"), tp.BOARD_FILE: tp.board("1-fold-accents", "2-sort-by-date", "3-crash-on-paste", "5-split-panes")})
    after = shows_what_it_creates_from(sync, tmp_path, tp.NAME)

    text = f"no:twin project:{tp.PROJECT} {TAKEN_ON}"
    assert before == (text, ["1-fold-accents", "2-sort-by-date"])
    assert after == (text, ["5-split-panes"])


@pytest.mark.parametrize("select", ["both", "local"])
def test_the_link_shows_exactly_what_the_plan_creates_from_where_local_issues_are_selected(sync, isolated, tmp_path, select):
    """`select` of `both` and of `local` select the local issues alike, so the link and its filter are those of
    a sync config that names no `select`: before a sync run the link shows the issues that the plan creates
    from, and after one, which gave each its twin, the one that came since."""
    store = gs.seeded(isolated, gs.ISSUES)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow")
    sync.registered(NAME, gs.coduck_config(more=f'[sync]\nselect = "{select}"\n'))

    before = shows_what_it_creates_from(sync, tmp_path)
    synced(sync, tmp_path)
    sf.hand_commit(store, {"issues/9-wrap-lines.md": issue("Wrap lines")}, when=None)
    after = shows_what_it_creates_from(sync, tmp_path)

    assert before == (f"{ROOTED} {TAKEN_ON}", ["1-fold-accents", "2-sort-by-date"])
    assert after == (f"{ROOTED} {TAKEN_ON}", ["9-wrap-lines"])


def test_a_sync_config_that_selects_on_github_alone_has_no_link_to_the_page(sync, isolated, tmp_path):
    """With `select = "github"` no local issue is selected, so the plan has no create of a twin: there is nothing
    to look at first on this machine, the sync config has no filter, and its plan has no link to CoDuck's page,
    before a sync run and after one."""
    gs.seeded(isolated, gs.ISSUES)
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow")
    config = gs.coduck_config(more='[sync]\nselect = "github"\n')
    sync.registered(NAME, config)

    document = planned(sync, tmp_path)
    lines = printed(sync, tmp_path)
    synced(sync, tmp_path)
    after = planned(sync, tmp_path)

    on_github = f"https://github.com/{REPO}/issues?q=is%3Aissue"
    assert syncrun.without_twin(config_of(config)) is None
    assert (creates(document), document["links"]) == ([], {"local": None, "github": on_github})
    assert [step["github"] for step in document["steps"]] == [arriving]
    assert lines == ["To look at them first:", f"  on GitHub        {on_github}"]
    assert (creates(after), after["links"]) == ([], {"local": None, "github": None})


def test_a_sync_config_for_files_has_no_link_to_the_page(sync, isolated, tmp_path):
    """The issues of a sync config for files are no issues of CoDuck's page: its plan creates twins and has no
    local link."""
    gs.seeded(isolated, {})
    sync.github.repo(REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold.md").write_text(sf.thing([("state", "todo")], "Fold accents", None))
    sync.registered("files", gs.files_config(folder))

    document = planned(sync, tmp_path, "files")

    assert ([step["step"] for step in document["steps"]], document["links"]) == (["create-github"], {"local": None, "github": None})
    assert printed(sync, tmp_path, "files") == []


def test_a_plan_whose_filter_cannot_be_written_has_no_local_link(sync, isolated, tmp_path):
    """Where no text says the filter of a sync config, as one longer than a filter may be, the plan creates its
    twins and has no link to CoDuck's page."""
    labels = [f"a-label-of-some-length-{n}" for n in range(40)]
    gs.seeded(isolated, {"1-fold-accents": issue("Fold accents", labels=labels)})
    sync.github.repo(REPO)
    sync.registered(NAME, gs.coduck_config(more=f"[sync.filters]\nlabels = {{ all = {json.dumps(labels)} }}\n"))

    document = planned(sync, tmp_path)

    assert (creates(document), document["links"]) == (["1-fold-accents"], {"local": None, "github": None})
    assert printed(sync, tmp_path) == []


def test_a_project_link_counts_the_parts_of_an_issue_on_the_board(sync, isolated, tmp_path):
    """A filter keeps for a project every issue on its board and every part of such an issue, and the sync set
    holds the issues on the board alone. So the links of a plan of a project sync hold how many issues the list
    shows that a sync run would not create, with what a filter cannot leave out, and the plan says so in a line
    under the link while that number is not 0. An issue that the cap on creates leaves for a later sync run is
    none of them."""
    held = {
        "1-read-tokens": tj.issue("Read tokens", children=["2-read-a-number", "3-read-a-word"]),
        "2-read-a-number": tj.issue("Read a number", children=["4-read-a-digit"]),
        "3-read-a-word": tj.issue("Read a word"),
        "4-read-a-digit": tj.issue("Read a digit"),
        "5-build-a-tree": tj.issue("Build a tree"),
    }
    tj.started(sync, isolated, held, ("1-read-tokens", "3-read-a-word", "5-build-a-tree"))

    document = planned(sync, tmp_path, tj.NAME)
    lines = printed(sync, tmp_path, tj.NAME)
    capped = json.loads(tr.child(sync, tmp_path, "syncrun.CREATES_PER_HOUR = 2", "plan", "-j", tj.NAME).out)

    text = text_of(document["links"]["local"])
    assert (creates(document), kept(text)) == (["1-read-tokens", "3-read-a-word", "5-build-a-tree"], ["1-read-tokens", "2-read-a-number", "3-read-a-word", "4-read-a-digit", "5-build-a-tree"])
    assert (document["links"]["shown_too_many"], document["links"]["cannot_leave_out"]) == (2, [A_PART])
    assert (creates(capped), capped["creates_left"], capped["links"]) == (["1-read-tokens", "3-read-a-word"], 1, document["links"])
    assert lines[:3] == ["To look at them first:", f"  on this machine  {document['links']['local']}", f"                   (also shows 2 issues that a sync run would not create: a filter cannot leave out {A_PART})"]


def test_a_part_in_the_inbox_is_not_counted_as_shown_since_the_list_leaves_out_the_inbox(sync, isolated, tmp_path):
    """A project sync whose local filter passes the state `inbox`: the filter keeps a part of an issue on the
    board that is in the inbox, which a sync run would not create and which the list does not show either, so it
    is none of the issues shown too many; and the issue of the inbox on the board, which the plan creates from, is
    counted as not shown. The plan says both in a line each."""
    held = {
        "1-read-tokens": tj.issue("Read tokens", children=["2-read-a-number", "3-read-a-word"]),
        "2-read-a-number": tj.issue("Read a number"),
        "3-read-a-word": tj.issue("Read a word", state="inbox"),
        "4-build-a-tree": tj.issue("Build a tree", state="inbox"),
    }
    tj.started(sync, isolated, held, ("1-read-tokens", "4-build-a-tree"), tj.project_config(more='[project.coduck.filters]\nstate = ["inbox", "todo"]\n'))

    document = planned(sync, tmp_path, tj.NAME)
    lines = printed(sync, tmp_path, tj.NAME)

    text = text_of(document["links"]["local"])
    assert (text, creates(document), kept(text)) == (f"no:twin project:{tj.PROJECT} state:inbox,todo", ["1-read-tokens", "4-build-a-tree"], ["1-read-tokens", "2-read-a-number", "3-read-a-word", "4-build-a-tree"])
    assert {key: document["links"][key] for key in syncplan.LINK_CAVEATS} == {"shown_too_many": 1, "cannot_leave_out": [A_PART], "not_shown": 1}
    assert lines[2:4] == [f"                   (also shows 1 issue that a sync run would not create: a filter cannot leave out {A_PART})", ONE_IN_THE_INBOX]


def test_the_numbers_of_the_links_are_counted_on_the_commit_of_main_that_the_plan_was_made_of(sync, isolated, monkeypatch):
    """The links count on the catalog that the look of the plan read its local issues from, so the numbers and
    the plan are of one commit of main, and counting reads main no second time. Here a part of an issue on the
    board comes to main after the look, while its plan is not made yet: the plan knows nothing of it and neither
    do its links, and the next plan counts it."""
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    held = {"1-read-tokens": tj.issue("Read tokens", children=["2-read-a-number"]), "2-read-a-number": tj.issue("Read a number")}
    store = tj.started(sync, isolated, held, ("1-read-tokens",))
    row, config = syncrun.at_home(tj.NAME)
    looked = syncrun.looked

    def then_main_moves(sides: syncrun.Sides) -> syncrun.Look:
        look = looked(sides)
        tj.edited(store, {"issues/1-read-tokens.md": tj.issue("Read tokens", children=["2-read-a-number", "3-read-a-word"]), "issues/3-read-a-word.md": tj.issue("Read a word")})
        return look

    monkeypatch.setattr(syncrun, "looked", then_main_moves)
    _, plan, links = syncrun.planned(syncrun.sides_of(tj.NAME, row, config))
    monkeypatch.setattr(syncrun, "looked", looked)
    later = syncrun.planned(syncrun.sides_of(tj.NAME, row, config))[2]

    assert ([local.key for local in plan.world.locals], links["shown_too_many"]) == (["1-read-tokens", "2-read-a-number"], 1)
    assert (kept(text_of(str(later["local"]))), later["shown_too_many"]) == (["1-read-tokens", "2-read-a-number", "3-read-a-word"], 2)


def test_a_link_of_a_sync_config_with_since_counts_the_issues_that_were_only_commented_since(sync, isolated, tmp_path, coduck, note):
    """`since` is read of the last change of the file of an issue, and a filter knows the latest activity alone,
    which a comment moves too. So the filter holds `updated:` from the day of `since` on, and the links count the
    issue that was last changed before that day and commented on it or later, here on that very day, which a
    sync run would not create."""
    day = sf.iso(sf.T1)[:10]
    held = {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date"), "3-crash-on-paste": issue("Crash on paste")}
    store = gs.seeded(isolated, held)
    sf.hand_commit(store, {"issues/1-fold-accents.md": issue("Fold accents", text="When a note is searched.")}, when=sf.T1)
    coduck.ok(tmp_path, "issue", "comment", "2-sort-by-date", note("Newest first?"), env=g.dated(sf.T1))
    sync.github.repo(REPO)
    sync.registered(NAME, gs.coduck_config(more=f'[sync]\nsince = "{day}"\n'))

    document = planned(sync, tmp_path)
    lines = printed(sync, tmp_path)

    text = text_of(document["links"]["local"])
    assert (text, creates(document), kept(text)) == (f"{ROOTED} {TAKEN_ON} updated:>={day}", ["1-fold-accents"], ["1-fold-accents", "2-sort-by-date"])
    assert (document["links"]["shown_too_many"], document["links"]["cannot_leave_out"]) == (1, [ONLY_SAID])
    assert lines[2] == f"                   (also shows 1 issue that a sync run would not create: a filter cannot leave out {ONLY_SAID})"


def test_a_link_of_a_sync_config_with_a_milestone_counts_the_issues_of_another_case(sync, isolated, tmp_path):
    """The sync compares a milestone as it is written and a filter without regard to case, so the links count the
    issue whose milestone differs from the one named by the case of a letter."""
    gs.seeded(isolated, {"1-fold-accents": issue("Fold accents", milestone="next"), "2-sort-by-date": issue("Sort by date", milestone="Next"), "3-crash-on-paste": issue("Crash on paste")})
    sync.github.repo(REPO, milestones=("next",))
    sync.registered(NAME, gs.coduck_config(more='[sync.filters]\nmilestone = ["next"]\n'))

    document = planned(sync, tmp_path)

    text = text_of(document["links"]["local"])
    assert (text, creates(document), kept(text)) == (f"{ROOTED} {TAKEN_ON} milestone:next", ["1-fold-accents"], ["1-fold-accents", "2-sort-by-date"])
    assert (document["links"]["shown_too_many"], document["links"]["cannot_leave_out"]) == (1, [OTHER_CASE])


def test_the_line_under_the_link_says_the_number_and_what_a_filter_cannot_leave_out():
    """The last lines of a plan, of documents made by hand: under the local link stands a line only where the
    links count an issue that a sync run would not create, with that number and with the issues that a filter
    cannot leave out, joined as a sentence lists them, and a line only where they count an issue of the inbox
    that the list does not show, after the first; links that hold no count, or one of 0, have no such line."""
    link = f"{PAGE}?q=no%3Atwin+project%3A{tj.PROJECT}+-state%3Ainbox%2Cproposed&state=all"

    def lines(**more) -> list[str]:
        return syncplan.summary_lines({"steps": [{"step": "create-github"}], "links": {"local": link, "github": None} | more, "not_issue_files": [], "open_items": [], "creates_left": 0})[1:]

    linked = ["To look at them first:", f"  on this machine  {link}"]
    under = "                   (also shows {} that a sync run would not create: a filter cannot leave out {})"
    assert (lines(), lines(shown_too_many=0, cannot_leave_out=[A_PART])) == (linked, linked)
    assert lines(shown_too_many=1, cannot_leave_out=[A_PART]) == [*linked, under.format("1 issue", A_PART)]
    assert lines(shown_too_many=2, cannot_leave_out=[A_PART, ONLY_SAID]) == [*linked, under.format("2 issues", f"{A_PART} or {ONLY_SAID}")]
    assert lines(shown_too_many=12, cannot_leave_out=[A_PART, OTHER_CASE, ONLY_SAID]) == [*linked, under.format("12 issues", f"{A_PART}, {OTHER_CASE} or {ONLY_SAID}")]
    several = "                   (does not show 3 issues in the inbox that a sync run would create twins from: coduck issue list -q with this filter lists them)"
    assert (lines(not_shown=0), lines(not_shown=1), lines(not_shown=3)) == (linked, [*linked, ONE_IN_THE_INBOX], [*linked, several])
    assert lines(shown_too_many=1, cannot_leave_out=[A_PART], not_shown=3) == [*linked, under.format("1 issue", A_PART), several]


def test_the_list_at_the_link_shows_the_issues_that_the_plan_creates_from(sync, isolated, tmp_path, server, tab):
    """The page: the Issues list at the address of the link, on the server of the test, shows a row for each
    issue that the plan has a create for, a closed one among them, and no other."""
    held = gs.ISSUES | {
        "5-wrap-lines": issue("Wrap lines", state="complete", labels=["search"]),
        "6-undo": issue("Undo", state="paused", labels=["Search", "editor"]),
        "7-redo": issue("Redo", labels=["editor"]),
        "8-paired": issue("Paired", labels=["search"], twin=f"{REPO}#1"),
    }
    gs.seeded(isolated, held)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Paired")
    sync.registered(NAME, gs.coduck_config(more='[sync.filters]\nlabels = { all = ["search"] }\n'))
    document = planned(sync, tmp_path)
    link = document["links"]["local"]

    tab.goto(server.url(link.removeprefix("http://localhost:8090")))

    want = ["2-sort-by-date", "5-wrap-lines", "6-undo"]
    assert (creates(document), link) == (want, f"{PAGE}?q=no%3Atwin+product%3A{PRODUCT}+-state%3Ainbox%2Cproposed+label%3Asearch&state=all")
    pf.until(lambda: sorted(tab.locator(cd("issue-row")).evaluate_all(pf.NAMES), key=issues.order) == want, what=f"the list showing {want}")
    assert tab.locator(cd("list-search")).input_value() == f"{ROOTED} {TAKEN_ON} label:search"


def test_the_list_at_the_link_leaves_out_the_issue_of_the_inbox_that_the_filter_keeps(sync, isolated, tmp_path, server, tab):
    """The page: for a sync config whose filters pass the state `inbox`, the Issues list at the address of the
    link shows a row for each issue outside the inbox that the plan has a create for, and none for the one in
    the inbox, which the filter of its search field keeps and the links count as not shown."""
    gs.seeded(isolated, gs.ISSUES)
    sync.github.repo(REPO)
    sync.registered(NAME, gs.coduck_config(more=f'{LOCAL}state = ["inbox", "todo", "in progress"]\n'))
    document = planned(sync, tmp_path)
    link = document["links"]["local"]

    tab.goto(server.url(link.removeprefix("http://localhost:8090")))

    text = f'{ROOTED} state:inbox,todo,"in progress"'
    assert (creates(document), kept(text), document["links"]["not_shown"]) == (["1-fold-accents", "2-sort-by-date", "3-crash-on-paste"], ["1-fold-accents", "2-sort-by-date", "3-crash-on-paste"], 1)
    pf.until(lambda: sorted(tab.locator(cd("issue-row")).evaluate_all(pf.NAMES), key=issues.order) == ["1-fold-accents", "2-sort-by-date"], what="the list showing the two issues outside the inbox")
    assert tab.locator(cd("list-search")).input_value() == text
