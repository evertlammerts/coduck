"""Rule 938, what the GitHub sync does with `create_with`: the labels that a side of a sync config names there are
given to every issue that the sync creates on that side, and to nothing else.

A new twin is created with the labels that the merge gives it and those of `create_with` of the side of GitHub, in
the one request of its create; a new local issue, in CoDuck or as a file, is made with the labels that arrive and
those of its side, in the commit or the file that makes it; and both hold where the sync config does not sync
`labels`, since these labels are no sync attribute. A pair that the sync found, a twin written by hand and a create
that an earlier sync run began get none.

Such a label has no counterpart on the other side: it is carried in neither direction, removed from neither side,
never put back where a person took it off, no conflict, no open item and no line of what stays local. The sync base
of labels holds it in the half of its own side alone, for a new pair from the transaction of its create. That
holds for every sync config of the local issue store, whichever of them names the label and whichever runs first,
since they share the pairs and the sync base; so `new` refuses a sync config where one of two of a store names
under `create_with` a label that a row of the labels or the filter of both sides of the other names, and `new -r`
hands nothing over. The filter of a side compares a label as it is written, so one by such a label selects what
the sync created there.

A plan says in a line after the line of the creates which labels each new issue gets, and its document holds
`create_with` only where the sync config names labels; the first entry of a create in the sync log holds the
labels, and `coduck gh sync diff` lists no difference for one.

The first tests hold the functions to their values, with no repository and no GitHub, and with no database but for
the one of the labels of a local issue store, which registers its sync configs by hand; the others run the commands,
each in the child Python of tests/ghsyncfixtures.py with no pause after a write, against the stand-in for GitHub of
tests/ghapi.py: no test reaches GitHub."""

from __future__ import annotations

import inspect
import json
import subprocess
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest

import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
import syncpaircases as pc
from coduck import syncconfig, syncdb, syncplan, syncrun, syncvalues
from coduck.syncvalues import Base
from conftest import Result, environment

PRODUCT, REPO = gs.PRODUCT, gs.REPO
OTHER = "acme/notes"
NAME = "work"
STORE = "coduck:default"
KILLED = -9
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of", "update-times")
# The keys of the document that plan -j prints for a sync config that names no create_with, rule 734.
PLAN_KEYS = ["format", "config", "sets", "steps", "links", "not_issue_files", "open_items", "creates_left"]
# The tables of create_with, which stand after the two sides of a sync config: the labels of each side.
ON_GITHUB = '[product.github.create_with]\nlabels = ["Python"]\n'
LOCALLY = '[product.coduck.create_with]\nlabels = ["from-github"]\n'
BOTH = f"{ON_GITHUB}\n{LOCALLY}"
# What new refuses a sync config with beside one of its local issue store, around the words of what differs.
REFUSED = "coduck: the sync config {name} is of the same local issue store and maps a value differently: {found}; two sync configs of one local issue store map every value alike\n"
NO_MERGE = "is a label of create_with in one of the two, which no merge carries, and"
BY_A_ROW = "a row of sync.value_mappings.labels of the other names it"
BY_THE_FILTER = "the filter of both sides of the other names it"
# A row that spells one label in another case on each side, which two sync configs map alike with and without.
SPELLED = '[[sync.value_mappings.labels]]\nlocal = "python"\ngithub = "Python"\n'


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def issue(title: str, state: str = "todo", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, text=text, **fields)


def read(text: str) -> syncconfig.Config:
    """The sync config of a text, as a sync run reads it."""
    return syncconfig.checked(syncconfig.parsed(text), Path.home())


def started(sync: gs.Sync, isolated, issues: dict[str, str], more: str = BOTH, name: str = NAME) -> Path:
    """A state repository with the issues given, the repository of the tests on GitHub where it is not there yet,
    and a product sync of the two with the tables given after its sides, by default create_with of both sides,
    registered under the name; answers the state repository."""
    store = gs.seeded(isolated, issues)
    if REPO not in sync.github.holds()["repos"]:
        sync.github.repo(REPO)
    sync.registered(name, gs.coduck_config(more=more))
    return store


def run(sync: gs.Sync, cwd: Path, *args: object, name: str = NAME) -> Result:
    return sync.run(cwd, "gh", "sync", "run", *args, name, timeout=120)


def report(sync: gs.Sync, cwd: Path, name: str = NAME, status: tuple[int, ...] = (0,)) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran = run(sync, cwd, "-j", "-y", name=name)
    assert ran.status in status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def one_round(sync: gs.Sync, cwd: Path, name: str = NAME) -> dict:
    """One sync run that writes without asking and makes one round, so that what it leaves is what the steps of its
    one plan left; answers its report."""
    done = subprocess.run(gh.syncing("gh", "sync", "run", "-j", "-y", name, MAX_ROUNDS=1), cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
    return json.loads(done.stdout)


def plan(sync: gs.Sync, cwd: Path, name: str = NAME) -> dict:
    """The document of the plan of a sync run."""
    ran = sync.run(cwd, "gh", "sync", "plan", "-j", name)
    assert ran.status == 0, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def text_of(store: Path, name: str) -> str:
    return sf.file_at(store, f"issues/{name}.md")


def edited(store: Path, name: str, text: str) -> None:
    """Changes the file of a local issue as a person does, by a commit on main of the state repository."""
    sf.hand_commit(store, {f"issues/{name}.md": text}, when=None)


def writes(github: gh.GitHub, since: int = 0) -> list[str]:
    """The requests that came to the stand-in after the first `since` and that are no reads, each as what the
    stand-in took it for with the address of its issue."""
    return [f"{one.op} {one.address}" for one in github.requests()[since:] if one.method != "GET" and one.op not in QUERIES]


def created_with(github: gh.GitHub) -> list[list[str]]:
    """The labels that each request of a create named, in the order the requests came."""
    return [one.body["labels"] for one in github.requests() if one.op == "create" and isinstance(one.body, dict)]


def labels_on(github: gh.GitHub, *twins: str) -> list[list[str]]:
    return [github.state_of(twin)["labels"] for twin in twins]


def base_of(local: str, key: str = STORE) -> Base | None:
    """The sync base of labels that the pairs cache holds for the pair of a local issue, None for none."""
    return next((pair.base.get("labels") for pair in syncdb.Db().pairs(key) if pair.local == local), None)


def halves(local: frozenset[str] | Sequence[str], github: frozenset[str] | Sequence[str]) -> Base:
    return Base(frozenset(local), frozenset(github))


def left(found: dict) -> tuple:
    """What a report holds of what a sync run wrote, found in conflict or left open."""
    return found["pushed"], found["pulled"], found["conflicts"], found["stays_local"], found["open_items"], found["failures"]


NOTHING = ([], [], [], [], [], [])


# ==== the functions, by their values


def test_a_label_of_create_with_has_no_counterpart_in_the_mapping_of_labels():
    """A label that is out of the merge of labels on a side stands in the attribute value mapping of labels in a
    row of its own, with nothing on the other side: it is written to neither side and means the same as no label,
    in any case, also where both sides hold a label of that name, and a label of one name that is out on both sides
    is out on both. Every other label maps as before, by the rows of the sync config and else to itself. The
    labels that are out are those given, which every reader of the mapping names for the local issue store: the
    function has no default for them and takes none from the sync config by itself. A sync config that does not
    sync labels has no mapping of them, and no other mapping changes."""
    rows = '[[sync.value_mappings.labels]]\nlocal = "defect"\ngithub = "bug"\n'
    config = read(gs.coduck_config(more=f"{BOTH}\n{rows}"))
    plain = read(gs.coduck_config(more=rows))
    none: dict[str, tuple[str, ...]] = {"github": (), "local": ()}

    labels = syncrun.maps_of(config, None, None, None, config.create_with)["labels"]
    of_the_store = syncrun.maps_of(plain, None, None, None, {"github": ("Python", "triage"), "local": ("triage",)})["labels"]

    assert [labels.local_of(name) for name in ("Python", "python", "bug", "search")] == [None, None, "defect", "search"]
    assert [labels.github_of(name) for name in ("from-github", "From-GitHub", "defect", "search")] == [None, None, "bug", "search"]
    assert [labels.github_of("Python"), labels.local_of("from-github"), labels.same("Python", "Python"), labels.same("from-github", "from-github"), labels.same("search", "Search")] == [None, None, False, False, True]
    assert [of_the_store.local_of("Python"), of_the_store.github_of("python"), of_the_store.local_of("Triage"), of_the_store.github_of("triage"), of_the_store.github_of("defect")] == [None, None, None, None, "bug"]
    assert inspect.signature(syncrun.maps_of).parameters["out"].default is inspect.Parameter.empty
    assert syncrun.maps_of(config, None, None, None, none) == syncrun.maps_of(plain, None, None, None, none) == {attribute: syncvalues.value_map(attribute, plain.rows[attribute]) for attribute in syncconfig.MAPPED}
    assert {attribute: found for attribute, found in syncrun.maps_of(config, None, None, None, config.create_with).items() if attribute != "labels"} == {attribute: found for attribute, found in syncrun.maps_of(plain, None, None, None, none).items() if attribute != "labels"}
    assert "labels" not in syncrun.maps_of(read(gs.coduck_config(more=f'{BOTH}\n[sync]\nexcluded_fields = ["labels"]\n')), None, None, None, {"github": ("Python",), "local": ("from-github",)})


def test_a_new_issue_is_given_the_labels_of_its_side_beside_those_that_have_a_counterpart():
    """What a new twin is created with holds the labels of the local issue that have a counterpart on GitHub and
    those of create_with of the side of GitHub, and what a new local issue is made with the labels of the twin that
    have a counterpart and those of create_with of the local side. A label of the other issue that is spelled as one
    of them is not carried: the new issue holds the label once, as the sync config spells it. Where the sync config
    does not sync labels, the new issue holds those of create_with alone; one that names no create_with gives
    none."""
    more = '[product.github.create_with]\nlabels = ["Python", "from CoDuck"]\n\n[product.coduck.create_with]\nlabels = ["from-github"]\n'
    config = read(gs.coduck_config(more=more))
    unsynced = read(gs.coduck_config(more=f'{more}\n[sync]\nexcluded_fields = ["labels"]\n'))
    plain = read(gs.coduck_config())
    local = {"title": "Fold accents", "text": "", "labels": frozenset({"search", "python", "from-github"})}
    remote = pc.remote(f"{REPO}#1", labels=frozenset({"bug", "From-GitHub", "Python"}))

    def sent(one: syncconfig.Config) -> object:
        return syncrun.sending(one, local, syncrun.maps_of(one, None, None, None, one.create_with))["labels"]

    def arrived(one: syncconfig.Config) -> object:
        return syncrun.arriving(one, remote, syncrun.maps_of(one, None, None, None, one.create_with), None)["labels"]

    assert (sent(config), arrived(config)) == (frozenset({"Python", "from CoDuck", "search"}), frozenset({"bug", "from-github"}))
    assert (sent(unsynced), arrived(unsynced)) == (frozenset({"Python", "from CoDuck"}), frozenset({"from-github"}))
    assert (sent(plain), arrived(plain)) == (frozenset({"search", "python", "from-github"}), frozenset({"bug", "From-GitHub", "Python"}))


def test_the_labels_out_of_the_merge_are_those_of_every_sync_config_of_the_store_that_is_not_retired(isolated, tmp_path):
    """The labels that are out of the merge of labels for a local issue store are those that its sync configs name
    under create_with, each side by itself and a label once in any case, in the spelling that was met first: those
    of the sync config given, which may not be registered yet, and of every registered one of the store. A sync
    config of another local issue store gives none, nor does one that is retired, one whose file is gone or one
    whose file cannot be read, for which no sync run is made."""
    folder = tmp_path / "issues"
    db = syncdb.Db()
    gs.kept("naming", gs.coduck_config(more=BOTH), "default")
    gs.kept("more", gs.coduck_config(repo=OTHER, more='[product.github.create_with]\nlabels = ["python", "triage"]\n'), "default")
    gs.kept("retired", gs.coduck_config(more='[product.github.create_with]\nlabels = ["gone"]\n'), "default")
    gs.kept("lost", gs.coduck_config(more='[product.coduck.create_with]\nlabels = ["lost"]\n'), "default")
    gs.kept("unread", gs.coduck_config(more='[product.github.create_with]\nlabels = ["unread"]\n'), "default")
    gs.kept("files", gs.files_config(folder, more='[product.files.create_with]\nlabels = ["of-files"]\n'))
    db.retire("retired")
    db.file_of("lost").unlink()
    db.file_of("unread").unlink()
    db.file_of("unread").mkdir()
    new = read(gs.coduck_config(more='[product.coduck.create_with]\nlabels = ["From-GitHub", "new"]\n'))
    files = db.config("files")[1]

    assert syncrun.out_of_merge(db, STORE, db.config("more")[1]) == {"github": ("python", "triage"), "local": ("from-github",)}
    assert syncrun.out_of_merge(db, STORE, new) == {"github": ("python", "triage"), "local": ("From-GitHub", "new")}
    assert syncrun.out_of_merge(db, syncconfig.store_key(files, None), files) == {"github": (), "local": ("of-files",)}


# What two sync configs of one local issue store say of a label of create_with: the tables after the two sides of
# each, and the words of what new refuses the second for, None where it takes it.
CLASHES = [
    ("neither names create_with", "", SPELLED, None),
    ("a row of the other names the label on its side, in another case", ON_GITHUB, '[[sync.value_mappings.labels]]\nlocal = "py"\ngithub = "python"\n', f'labels: "Python" on GitHub {NO_MERGE} {BY_A_ROW}'),
    ("a row of the one that is registered names a label of the new one", SPELLED, ON_GITHUB, f'labels: "Python" on GitHub {NO_MERGE} {BY_A_ROW}'),
    ("a row of the other names a local label", LOCALLY, '[[sync.value_mappings.labels]]\nlocal = ["triage", "From-GitHub"]\ngithub = "inbound"\n', f'labels: "from-github" locally {NO_MERGE} {BY_A_ROW}'),
    ("a row of the other names the label on the other side alone", ON_GITHUB, '[[sync.value_mappings.labels]]\nlocal = "Python"\ngithub = "py3"\n', None),
    ("the filter of both sides of the other names the label of GitHub", ON_GITHUB, '[sync.filters]\nlabels = { any = ["bug", "python"] }\n', f'labels: "Python" on GitHub {NO_MERGE} {BY_THE_FILTER}'),
    ("the filter of both sides of the other names the local label", LOCALLY, '[sync.filters]\nlabels = { all = ["from-github"] }\n', f'labels: "from-github" locally {NO_MERGE} {BY_THE_FILTER}'),
    ("the filter of both sides of the one that is registered names a label of the new one", '[sync.filters]\nlabels = { any = ["Python"] }\n', ON_GITHUB, f'labels: "Python" on GitHub {NO_MERGE} {BY_THE_FILTER}'),
    ("a row carries a value of the filter of both sides to the label, of which the row is named", ON_GITHUB, '[[sync.value_mappings.labels]]\nlocal = "py"\ngithub = "Python"\n\n[sync.filters]\nlabels = { any = ["py"] }\n', f'labels: "Python" on GitHub {NO_MERGE} {BY_A_ROW}'),
    ("a row carries a value of the filter of both sides that is spelled as the label to another label", ON_GITHUB, '[[sync.value_mappings.labels]]\nlocal = "Python"\ngithub = "py3"\n\n[sync.filters]\nlabels = { any = ["Python"] }\n', None),
    ("the filter of a side of the other names the label", ON_GITHUB, '[product.github.filters]\nlabels = { any = ["Python"] }\n', None),
    ("both name the label on one side", ON_GITHUB, '[product.github.create_with]\nlabels = ["python", "triage"]\n', None),
    ("one names a label on GitHub and the other one of that name locally", ON_GITHUB, '[product.coduck.create_with]\nlabels = ["Python"]\n', None),
    ("the label of GitHub is named before the local one", BOTH, '[[sync.value_mappings.labels]]\nlocal = "from-github"\ngithub = "Python"\n', f'labels: "Python" on GitHub {NO_MERGE} {BY_A_ROW}'),
]


@pytest.mark.parametrize(("registered", "new", "words"), [case[1:] for case in CLASHES], ids=[case[0] for case in CLASHES])
def test_a_label_of_create_with_of_one_sync_config_is_one_that_the_other_does_not_carry(registered: str, new: str, words: str | None):
    """A label that one of two sync configs of a local issue store names under create_with is out of the merge of
    labels on that side for both, so the two are at odds where the other gives it a counterpart: a row of its
    labels names the label on that side, in any case, or a value of its filter of both sides stands for it there,
    the value itself locally and on GitHub what its rows write for the value. Whichever of the two names the label,
    the words are the same. A row that names the label on the other side, the filter of one side and a second
    create_with that names it are taken."""
    one, other = read(gs.coduck_config(more=new)), read(gs.coduck_config(more=registered))

    assert syncconfig.label_clash(one, other) == words


def test_the_last_lines_of_a_plan_name_the_labels_of_each_side_that_gets_a_new_issue():
    """After the line of the creates, a plan says for each side on which it creates an issue and for which its
    document holds labels of create_with which labels each new issue gets there, GitHub before the local side: one
    label, two with `and`, more with commas. A side on which nothing is created has no line, nor has a document
    without the key, and the lines that follow stay in their order."""

    def document(steps: Sequence[str], **more: object) -> dict:
        held = [{"step": word, "local": None, "github": None, "attribute": None, "from": None, "to": None, "where": REPO} for word in steps]
        return {"steps": held, "links": {"local": None, "github": "https://github.com/acme/work/issues", "shown_too_many": 0}, "not_issue_files": [], "open_items": [], "creates_left": 2} | more

    both = {"github": ["Python"], "local": ["from-github", "triage"]}
    three = {"github": ["Python", "needs triage", "from CoDuck"], "local": []}
    creates = "A sync run would create 1 issue on GitHub and 1 issue locally."
    after = ["To look at them first:", "  on GitHub        https://github.com/acme/work/issues", "2 creates on GitHub are left for a later sync run."]

    assert syncplan.summary_lines(document(["create-github", "create-local"], create_with=both)) == [creates, "Each issue created on GitHub gets the label Python.", "Each issue created locally gets the labels from-github and triage.", *after]
    assert syncplan.summary_lines(document(["create-github", "create-local"], create_with=three)) == [creates, "Each issue created on GitHub gets the labels Python, needs triage and from CoDuck.", *after]
    assert syncplan.summary_lines(document(["create-github", "create-local"])) == [creates, *after]
    assert syncplan.summary_lines(document(["create-local", "link"], create_with=both)) == ["A sync run would create 0 issues on GitHub and 1 issue locally.", "Each issue created locally gets the labels from-github and triage.", "It would change 1 relation on GitHub and 0 relations locally.", *after]
    assert syncplan.summary_lines(document(["found"], create_with=both)) == ["A sync run would write nothing to either side.", *after]


def test_the_document_of_a_plan_holds_create_with_only_where_the_sync_config_names_labels():
    """The document of a plan holds create_with, the labels of each side as lists in the order of the file, where
    its sync config names labels for a side, whether the plan creates an issue or not; the document of a sync
    config that names none has the keys it had."""
    naming = pc.coduck_config(create_with={"github": ("Python", "from CoDuck"), "local": ()})

    def keys(config: syncconfig.Config, *locals_: syncplan.Local) -> dict:
        return syncplan.plan_json(syncplan.plan(pc.world(config, locals_)), {})

    assert keys(naming, pc.local(pc.A))["create_with"] == {"github": ["Python", "from CoDuck"], "local": []}
    assert keys(naming)["create_with"] == {"github": ["Python", "from CoDuck"], "local": []}
    assert list(keys(naming)) == [*PLAN_KEYS, "create_with"]
    assert list(keys(replace(naming, create_with={"github": (), "local": ()}), pc.local(pc.A))) == PLAN_KEYS
    assert list(keys(pc.coduck_config(), pc.local(pc.A))) == PLAN_KEYS


# ==== a create on each side


def test_a_new_twin_is_created_with_the_labels_of_create_with(sync, isolated, tmp_path):
    """Every twin that the sync creates holds the labels of create_with of the side of GitHub beside those of its
    local issue, from the one request of its create: no request adds a label after it. The local issues keep the
    labels they had, and a second sync run finds nothing to write."""
    more = '[product.github.create_with]\nlabels = ["Python", "from CoDuck"]\n'
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["search"]), "2-sort-by-date": issue("Sort by date")}, more)
    first, second = f"{REPO}#1", f"{REPO}#2"

    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    assert found["created"] == {"local": [], "github": [{"local": "1-fold-accents", "github": first, "where": REPO}, {"local": "2-sort-by-date", "github": second, "where": REPO}]}
    assert created_with(sync.github) == [["Python", "from CoDuck", "search"], ["Python", "from CoDuck"]]
    assert labels_on(sync.github, first, second) == [["Python", "from CoDuck", "search"], ["Python", "from CoDuck"]]
    assert writes(sync.github) == ["create None", f"set-status {first}", "create None", f"set-status {second}"]
    assert (text_of(store, "1-fold-accents"), text_of(store, "2-sort-by-date")) == (issue("Fold accents", labels=["search"], twin=first), issue("Sort by date", twin=second))
    assert (left(found)[2:], again["created"], left(again)) == (NOTHING[2:], {"local": [], "github": []}, NOTHING)


def test_a_new_local_issue_and_a_new_file_are_made_with_the_labels_of_create_with(sync, isolated, tmp_path):
    """Every local issue that the sync creates holds the labels of create_with of its side beside those that
    arrive: an issue in CoDuck from the one commit that makes it, and a file of a folder as it is written. The
    issue on GitHub keeps its labels, nothing is written there, and a second sync run finds nothing to write."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow", labels=["search"])
    store = started(sync, isolated, {}, '[product.coduck.create_with]\nlabels = ["triage", "from-github"]\n')
    folder = tmp_path / "issues"
    folder.mkdir()
    sync.registered("files", gs.files_config(folder, more='[product.files.create_with]\nlabels = ["from-github"]\n'))
    commits = len(sf.log(store))

    found = report(sync, tmp_path)
    of_files = report(sync, tmp_path, name="files")

    new = folder / "1-search-is-slow.md"
    assert (found["created"], of_files["created"]) == ({"local": [{"local": "1-search-is-slow", "github": arriving, "where": PRODUCT}], "github": []}, {"local": [{"local": str(new), "github": arriving, "where": str(new)}], "github": []})
    assert text_of(store, "1-search-is-slow") == issue("Search is slow", "inbox", labels=["from-github", "search", "triage"], twin=arriving)
    assert len(sf.log(store)) == commits + 1
    assert new.read_text() == sf.thing([("state", "inbox"), ("labels", ["from-github", "search"]), ("twin", arriving)], "Search is slow", None)
    assert (labels_on(sync.github, arriving), writes(sync.github)) == ([["search"]], [])
    assert [left(report(sync, tmp_path, name=name)) for name in (NAME, "files")] == [NOTHING, NOTHING]


def test_create_with_holds_where_labels_are_not_synced(sync, isolated, tmp_path):
    """The labels of create_with are no sync attribute: a sync config that leaves labels out of what it syncs gives
    them to each issue it creates all the same, and no other label, since it carries none. The pairs have no sync
    base of labels."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow", labels=["bug"])
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["search"])}, f'{BOTH}\n[sync]\nexcluded_fields = ["labels"]\n')
    twin = f"{REPO}#2"

    found = report(sync, tmp_path)

    assert found["created"] == {"local": [{"local": "2-search-is-slow", "github": arriving, "where": PRODUCT}], "github": [{"local": "1-fold-accents", "github": twin, "where": REPO}]}
    assert (created_with(sync.github), labels_on(sync.github, twin, arriving)) == ([["Python"]], [["Python"], ["bug"]])
    assert (text_of(store, "1-fold-accents"), text_of(store, "2-search-is-slow")) == (issue("Fold accents", labels=["search"], twin=twin), issue("Search is slow", "inbox", labels=["from-github"], twin=arriving))
    assert (base_of("1-fold-accents"), base_of("2-search-is-slow"), left(found)[2:]) == (None, None, NOTHING[2:])


def test_an_issue_that_the_sync_did_not_create_gets_no_label_of_create_with(sync, isolated, tmp_path):
    """The labels are given at a create and nowhere else. A pair that the sync finds in a twin field, at its first
    sync run or once a person wrote the field, gets none on either side. And a create that an earlier sync run began
    is finished with what its request held: the twin that GitHub made got the labels from that request, and the
    sync run that takes it up sends no label, so one that a colleague took off meanwhile stays off."""
    sync.github.repo(REPO)
    found_twin = sync.github.issue(REPO, "Fold accents", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=found_twin), "2-sort-by-date": issue("Sort by date", "inbox"), "3-crash-on-paste": issue("Crash on paste", labels=["search"])})
    begun = f"{REPO}#2"

    sync.github.cut("create", "after")
    cut = run(sync, tmp_path, "-y")
    sync.github.edit(begun, labels=["search"])
    by_hand = sync.github.issue(REPO, "Sort by date", status="Todo")
    edited(store, "2-sort-by-date", issue("Sort by date", twin=by_hand))
    before = len(sync.github.requests())
    found = report(sync, tmp_path)

    assert (cut.status, created_with(sync.github)) == (KILLED, [["Python", "search"]])
    assert found["created"] == {"local": [], "github": [{"local": "3-crash-on-paste", "github": begun, "where": REPO}]}
    assert writes(sync.github, before) == [f"set-status {begun}"]
    assert labels_on(sync.github, found_twin, begun, by_hand) == [[], ["search"], []]
    assert [text_of(store, name) for name in ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste")] == [issue("Fold accents", twin=found_twin), issue("Sort by date", twin=by_hand), issue("Crash on paste", labels=["search"], twin=begun)]
    assert (left(found)[1:], left(report(sync, tmp_path))) == (NOTHING[1:], NOTHING)


@pytest.mark.parametrize(("more", "given"), [(ON_GITHUB, ["Python"]), ("", [])], ids=["with a label of create_with", "without the key"])
def test_a_create_that_was_cut_off_is_finished_alike_with_and_without_a_label_of_create_with(sync, isolated, tmp_path, more: str, given: list[str]):
    """A label of create_with on a twin changes nothing in how its other labels are merged. Where a sync run was cut
    off after GitHub made the twin and a colleague gave the twin a label before the next one, that sync run finishes
    the create with the sync base of what the twin holds, in which the label of create_with stands in the half of
    GitHub alone: the local labels read as changed since and are written, as they are for a sync config without the
    key, with no conflict and no open item, and the label of create_with stays on the twin."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["search"])}, more)
    twin = f"{REPO}#1"

    sync.github.cut("create", "after")
    cut = run(sync, tmp_path, "-y")
    sync.github.edit(twin, labels=[*given, "search", "urgent"])
    before = len(sync.github.requests())
    found = report(sync, tmp_path)

    assert (cut.status, created_with(sync.github)) == (KILLED, [[*given, "search"]])
    assert found["created"] == {"local": [], "github": [{"local": "1-fold-accents", "github": twin, "where": REPO}]}
    assert [one for one in found["pushed"] if one["attribute"] == "labels"] == [{"local": "1-fold-accents", "github": twin, "attribute": "labels", "from": [*given, "search", "urgent"], "to": [*given, "search"]}]
    assert (sorted(writes(sync.github, before)), labels_on(sync.github, twin)) == ([f"remove-label {twin}", f"set-status {twin}"], [[*given, "search"]])
    assert (text_of(store, "1-fold-accents"), base_of("1-fold-accents")) == (issue("Fold accents", labels=["search"], twin=twin), halves(["search"], [*given, "search"]))
    assert (found["status"], left(found)[1:], left(report(sync, tmp_path))) == (0, NOTHING[1:], NOTHING)


# ==== out of the merge of labels


def test_a_label_of_create_with_on_github_reaches_no_local_issue(sync, isolated, tmp_path):
    """A label that create_with gives on GitHub has no local counterpart: the local issue of a new twin does not
    get it, a local issue that the sync creates for an issue which a colleague gave that label is made without it,
    and where a colleague adds another label to a twin, that one arrives alone."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date", labels=["search"])}, ON_GITHUB)
    first, second = f"{REPO}#1", f"{REPO}#2"
    created = report(sync, tmp_path)
    arriving = sync.github.issue(REPO, "Search is slow", labels=["Python", "bug"])
    sync.github.edit(first, labels=["Python", "urgent"])

    found = report(sync, tmp_path)

    assert (labels_on(sync.github, first, second), left(created)[1:]) == ([["Python", "urgent"], ["Python", "search"]], NOTHING[1:])
    assert found["pulled"] == [{"local": "1-fold-accents", "github": first, "attribute": "labels", "from": [], "to": ["urgent"]}]
    assert [text_of(store, name) for name in ("1-fold-accents", "2-sort-by-date", "3-search-is-slow")] == [issue("Fold accents", twin=first, labels=["urgent"]), issue("Sort by date", labels=["search"], twin=second), issue("Search is slow", "inbox", labels=["bug"], twin=arriving)]
    assert (left(found)[2:], left(report(sync, tmp_path))) == (NOTHING[2:], NOTHING)


def test_a_local_label_of_that_name_is_not_written_to_the_twin(sync, isolated, tmp_path):
    """A local label that is spelled as a label of create_with of the side of GitHub, in any case, is no label of
    the merge either: where a person gives it to the local issue of a pair, it stays there and the twin does not
    get it, while another label that was added with it is written. It is no open item and no line of what stays
    local, and the next sync run writes nothing."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Fold accents", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, ON_GITHUB)
    report(sync, tmp_path)
    edited(store, "1-fold-accents", issue("Fold accents", labels=["python", "search"], twin=twin))
    before = len(sync.github.requests())

    found = report(sync, tmp_path)

    assert found["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "labels", "from": [], "to": ["search"]}]
    assert (writes(sync.github, before), labels_on(sync.github, twin)) == ([f"add-labels {twin}"], [["search"]])
    assert (text_of(store, "1-fold-accents"), base_of("1-fold-accents")) == (issue("Fold accents", labels=["python", "search"], twin=twin), halves(["python", "search"], ["search"]))
    assert (left(found)[1:], left(report(sync, tmp_path))) == (NOTHING[1:], NOTHING)


def test_the_sync_base_of_a_new_pair_holds_the_label_in_the_half_of_its_side_alone(sync, isolated, tmp_path):
    """A new pair has its sync base of labels from the transaction of its create: the half of the side on which the
    issue was created holds the labels of create_with beside those the two issues share, and the other half holds
    the shared ones alone. So the sync run that follows reads no change and writes nothing."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow", labels=["bug"])
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["search"])})

    found = one_round(sync, tmp_path)
    of_the_create = (base_of("1-fold-accents"), base_of("2-search-is-slow"))
    again = report(sync, tmp_path)

    assert found["created"] == {"local": [{"local": "2-search-is-slow", "github": arriving, "where": PRODUCT}], "github": [{"local": "1-fold-accents", "github": f"{REPO}#2", "where": REPO}]}
    assert of_the_create == (halves(["search"], ["Python", "search"]), halves(["bug", "from-github"], ["bug"]))
    assert (left(again), base_of("1-fold-accents"), base_of("2-search-is-slow")) == (NOTHING, *of_the_create)


def test_a_label_of_create_with_that_was_taken_off_is_not_put_back(sync, isolated, tmp_path):
    """Where a person takes a label of create_with off the issue that the sync created with it, the half of its side
    of the sync base lets it go and nothing is written: no later sync run adds the label again. And a label of that
    name which a person gives to an issue of a pair that lacked it stays on its side alone, in the half of that
    side."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow", labels=["bug"])
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["search"])})
    twin = f"{REPO}#2"
    report(sync, tmp_path)
    sync.github.edit(twin, labels=["search"])
    edited(store, "2-search-is-slow", issue("Search is slow", "inbox", labels=["bug"], twin=arriving))
    before = len(sync.github.requests())

    taken_off = [left(report(sync, tmp_path)), left(report(sync, tmp_path))]
    off = (labels_on(sync.github, twin, arriving), text_of(store, "1-fold-accents"), text_of(store, "2-search-is-slow"), base_of("1-fold-accents"), base_of("2-search-is-slow"))
    sync.github.edit(arriving, labels=["Python", "bug"])
    edited(store, "1-fold-accents", issue("Fold accents", labels=["from-github", "search"], twin=twin))
    added = [left(report(sync, tmp_path)), left(report(sync, tmp_path))]

    assert (taken_off, added, writes(sync.github, before)) == ([NOTHING, NOTHING], [NOTHING, NOTHING], [])
    assert off == ([["search"], ["bug"]], issue("Fold accents", labels=["search"], twin=twin), issue("Search is slow", "inbox", labels=["bug"], twin=arriving), halves(["search"], ["search"]), halves(["bug"], ["bug"]))
    assert (labels_on(sync.github, twin, arriving), text_of(store, "1-fold-accents"), text_of(store, "2-search-is-slow")) == ([["search"], ["Python", "bug"]], issue("Fold accents", labels=["from-github", "search"], twin=twin), issue("Search is slow", "inbox", labels=["bug"], twin=arriving))
    assert (base_of("1-fold-accents"), base_of("2-search-is-slow")) == (halves(["from-github", "search"], ["search"]), halves(["bug"], ["Python", "bug"]))


def test_a_label_of_create_with_is_no_conflict_in_a_pair_without_a_sync_base(sync, isolated, tmp_path):
    """A pair that the sync has not seen is merged with no sync base, where two sets of labels that differ are a
    conflict. A label of create_with on its side is no such difference: the pair whose issues differ in those labels
    alone is equal, with no conflict, no open item and no line of what stays local, nothing is written, and its sync
    base takes each label in the half of its side."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Fold accents", status="Todo", labels=["Python", "search"])
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["from-github", "search"], twin=twin)})

    found = report(sync, tmp_path)

    assert (found["edits"], found["status"], left(found)) == ([{"local": "1-fold-accents", "github": twin}], 0, NOTHING)
    assert (writes(sync.github), labels_on(sync.github, twin), text_of(store, "1-fold-accents")) == ([], [["Python", "search"]], issue("Fold accents", labels=["from-github", "search"], twin=twin))
    assert base_of("1-fold-accents") == halves(["from-github", "search"], ["Python", "search"])
    assert sync.run(tmp_path, "gh", "sync", "status", NAME).out.splitlines()[0] == f"sync config {NAME}: no open items"


# ==== what the commands show


def test_a_plan_says_which_labels_each_new_issue_gets(sync, isolated, tmp_path):
    """A plan that creates an issue on a side for which the sync config names labels says so in a line after the
    line of the creates, for GitHub and then for the local side, and its document holds create_with with the labels
    of each side. Once the issues are created, a plan that creates on one side alone has the line of that side
    alone, and one that creates nothing has none, while its document still holds the key. The plan that new prints
    has the lines too."""
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow")
    more = f'{ON_GITHUB}\n[product.coduck.create_with]\nlabels = ["from-github", "triage"]\n'
    gs.seeded(isolated, {"1-fold-accents": issue("Fold accents")})
    registered = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, gs.coduck_config(more=more)))
    on_github, locally = "Each issue created on GitHub gets the label Python.", "Each issue created locally gets the labels from-github and triage."

    first = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    document = plan(sync, tmp_path)
    report(sync, tmp_path)
    nothing = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()
    kept = plan(sync, tmp_path)
    sync.github.issue(REPO, "Export to PDF")
    one_side = sync.run(tmp_path, "gh", "sync", "plan", NAME).out.splitlines()

    assert first[3:6] == ["A sync run would create 1 issue on GitHub and 1 issue locally.", on_github, locally]
    assert (registered.status, registered.out.splitlines()[1:]) == (0, first)
    assert (list(document), document["create_with"]) == ([*PLAN_KEYS, "create_with"], {"github": ["Python"], "local": ["from-github", "triage"]})
    assert ([line for line in nothing if line.startswith("Each issue")], nothing[1], kept["create_with"]) == ([], "A sync run would write nothing to either side.", document["create_with"])
    assert one_side[2:4] == ["A sync run would create 0 issues on GitHub and 1 issue locally.", locally] and on_github not in one_side


def test_the_log_holds_the_labels_of_a_create_and_diff_shows_no_difference(sync, isolated, tmp_path):
    """The first entry of a create in the sync log holds what the issue was created with, the labels of create_with
    among it. The report of the sync run, status and list are as for any create. diff lists no difference for a
    pair whose issues differ in such a label alone, and with labels it prints both sets as they are, with the sync
    base, as its help says. show prints the file of the sync config, with the key."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow", labels=["bug"])
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["search"])})
    twin = f"{REPO}#2"

    found = report(sync, tmp_path)
    begun = {entry["step"]: entry["after"]["labels"] for entry in syncdb.Db().log(NAME) if entry["step"] in ("create-github", "create-local") and entry["result"] == "begun"}
    differs = [sync.run(tmp_path, "gh", "sync", "diff", name) for name in ("1-fold-accents", "2-search-is-slow")]
    labels = [sync.run(tmp_path, "gh", "sync", "diff", name, "labels") for name in ("1-fold-accents", "2-search-is-slow")]
    status, listed, shown = (sync.run(tmp_path, "gh", "sync", *words) for words in (("status", NAME), ("list", twin), ("show", NAME)))
    helped = " ".join(sync.run(tmp_path, "gh", "sync", "diff", "-h").out.split())

    assert begun == {"create-github": ["Python", "search"], "create-local": ["bug", "from-github"]}
    assert (found["created"], left(found)[2:]) == ({"local": [{"local": "2-search-is-slow", "github": arriving, "where": PRODUCT}], "github": [{"local": "1-fold-accents", "github": twin, "where": REPO}]}, NOTHING[2:])
    assert [sf.outcome(one) for one in differs] == [(0, f"1-fold-accents and {twin}: no sync attribute differs\n", ""), (0, f"2-search-is-slow and {arriving}: no sync attribute differs\n", "")]
    assert [sf.outcome(one) for one in labels] == [
        (0, f"1-fold-accents and {twin}\nlabels\n  local   search\n  github  Python, search\n  base    search locally, Python, search on GitHub\n", ""),
        (0, f"2-search-is-slow and {arriving}\nlabels\n  local   bug, from-github\n  github  bug\n  base    bug, from-github locally, bug on GitHub\n", ""),
    ]
    assert (status.status, status.out.splitlines()[0], listed.status, "in gh" in listed.out) == (0, f"sync config {NAME}: no open items", 0, True)
    assert (shown.status, shown.out.endswith(gs.coduck_config(more=BOTH))) == (0, True)
    assert "names under create_with has no counterpart, so two sets of labels that differ in such labels alone do not differ; with labels as ATTRIBUTE both sets are printed as they are." in helped


# ==== beside another sync config of the local issue store


@pytest.mark.parametrize("order", [("naming", "beside"), ("beside", "naming")], ids=["the one that names the labels first", "the other one first"])
def test_no_sync_config_of_the_store_carries_a_label_of_create_with_whichever_runs_first(sync, isolated, tmp_path, order: tuple[str, str]):
    """Two sync configs of one local issue store merge the same pairs by one sync base. The labels that one of them
    names under create_with are out of the merge of labels for the other too: registered in either order, neither
    carries such a label that a person gave to an issue of a pair to the other side, whichever of the two makes its
    sync run first, and the pair is left the same. diff lists no difference for the pair, by the labels of every
    sync config of the store."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Fold accents", status="Todo")
    store = gs.seeded(isolated, {"1-fold-accents": issue("Fold accents", twin=twin)})
    texts = {"naming": gs.coduck_config(more=BOTH), "beside": gs.coduck_config()}
    for name in order:
        sync.registered(name, texts[name])
    for name in order:
        report(sync, tmp_path, name=name)
    sync.github.edit(twin, labels=["Python"])
    edited(store, "1-fold-accents", issue("Fold accents", labels=["from-github"], twin=twin))
    before = len(sync.github.requests())

    found = [left(report(sync, tmp_path, name=name)) for name in order]

    assert (found, writes(sync.github, before)) == ([NOTHING, NOTHING], [])
    assert (labels_on(sync.github, twin), text_of(store, "1-fold-accents")) == ([["Python"]], issue("Fold accents", labels=["from-github"], twin=twin))
    assert base_of("1-fold-accents") == halves(["from-github"], ["Python"])
    assert sf.outcome(sync.run(tmp_path, "gh", "sync", "diff", "1-fold-accents")) == (0, f"1-fold-accents and {twin}: no sync attribute differs\n", "")


@pytest.mark.parametrize("order", [("naming", "beside"), ("beside", "naming")], ids=["registered after the one that names the labels", "registered before it"])
def test_a_sync_config_that_names_no_label_holds_those_of_its_store_out_of_every_merge_it_makes(sync, isolated, tmp_path, order: tuple[str, str]):
    """The sync config of a local issue store that names no create_with holds the labels that another one of the
    store names out of every merge that it makes itself, registered before or after that one, where it is the first
    of the two to make a sync run. A pair with no sync base whose issues differ in such labels alone is merged with
    nothing left, and its sync base takes each label in the half of its side. The twin that it creates for a local
    issue which holds a label of that name is made without the label, which stays in the local half of the sync
    base alone. And where both issues of a pair hold the label and a person takes it off one, the other keeps it:
    nothing is written, by this sync config or by the one that names the label after it."""
    sync.github.repo(REPO)
    held = sync.github.issue(REPO, "Fold accents", status="Todo", labels=["Python"])
    differing = sync.github.issue(REPO, "Sort by date", status="Todo", labels=["Python", "search"])
    issues = {"1-fold-accents": issue("Fold accents", labels=["Python"], twin=held), "2-sort-by-date": issue("Sort by date", labels=["from-github", "search"], twin=differing)}
    store = gs.seeded(isolated, issues | {"3-crash-on-paste": issue("Crash on paste", labels=["Python", "search"])})
    texts = {"naming": gs.coduck_config(more=BOTH), "beside": gs.coduck_config()}
    for name in order:
        sync.registered(name, texts[name])
    created = f"{REPO}#3"

    first = report(sync, tmp_path, name="beside")
    merged = [base_of(name) for name in ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste")]
    edited(store, "1-fold-accents", issue("Fold accents", twin=held))
    before = len(sync.github.requests())
    taken_off = [left(report(sync, tmp_path, name=name)) for name in ("beside", "naming")]

    assert (first["created"], created_with(sync.github)) == ({"local": [], "github": [{"local": "3-crash-on-paste", "github": created, "where": REPO}]}, [["search"]])
    assert (first["status"], left(first)[1:]) == (0, NOTHING[1:])
    assert merged == [halves(["Python"], ["Python"]), halves(["from-github", "search"], ["Python", "search"]), halves(["Python", "search"], ["search"])]
    assert (taken_off, writes(sync.github, before)) == ([NOTHING, NOTHING], [])
    assert labels_on(sync.github, held, differing, created) == [["Python"], ["Python", "search"], ["search"]]
    assert [text_of(store, name) for name in ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste")] == [issue("Fold accents", twin=held), issues["2-sort-by-date"], issue("Crash on paste", labels=["Python", "search"], twin=created)]
    assert base_of("1-fold-accents") == halves([], ["Python"])


def test_a_look_and_list_read_the_labels_by_the_mapping_of_the_store_as_the_plan_does(sync, isolated, tmp_path):
    """The labels of create_with of a local issue store have no counterpart for everything that reads the mapping
    of labels for one of its sync configs, not for the merge of a pair alone: the lists that a look asks for, the
    issues that it takes from the database and the sets of coduck gh sync list go by the mapping that the plan is
    made with. new registers no two sync configs between which that shows, so the one that names the label is
    registered by hand here, beside one whose filter of both sides names it. That filter passes no issue by the
    label then, for each of them alike: the plan creates no local issue, the look asks for its list by the label of
    the GitHub filter alone, a later look asks about no issue that the database holds, and list names no set of the
    sync config for the issue."""
    sync.github.repo(REPO)
    labelled = sync.github.issue(REPO, "Search is slow", labels=["Python", "bug"])
    gs.seeded(isolated, {})
    sync.registered("filtered", gs.coduck_config(more='[product.github.filters]\nlabels = { any = ["bug"] }\n\n[sync.filters]\nlabels = { any = ["Python"] }\n'))
    gs.kept("naming", gs.coduck_config(repo=OTHER, more=ON_GITHUB), "default")
    by_hand = len(sync.github.requests())

    found = report(sync, tmp_path, name="filtered")
    asked = len(sync.github.requests())
    later = report(sync, tmp_path, name="filtered")
    listed = sync.run(tmp_path, "gh", "sync", "list", "-j", labelled)

    assert (found["created"], later["created"], plan(sync, tmp_path, name="filtered")["sets"]["gh"]) == ({"local": [], "github": []}, {"local": [], "github": []}, [])
    assert {one.query.get("labels") for one in sync.github.requests()[by_hand:] if one.op == "issues"} == {"bug"}
    assert "update-times" not in [one.op for one in sync.github.requests()[asked:]]
    assert (listed.status, json.loads(listed.out)["configs"]) == (0, [])


def test_a_look_of_a_project_sync_reads_the_labels_by_the_mapping_of_the_store_as_the_plan_does(sync, isolated, tmp_path):
    """A project sync with a GitHub Project goes by the one mapping of labels of its local issue store too, in the
    query that its look lists the items with and in the items that it takes from the database: beside a sync config,
    registered by hand, that names under create_with the label of its filter of both sides, the query holds the
    label of the GitHub filter alone, and a later look asks about no item that the database holds and that the
    filters passed by that label."""
    project, spec = "1-parser-rewrite", "orgs/acme/projects/7"
    sync.github.repo(REPO)
    sync.github.project(spec, "Parser rewrite")
    labelled = sync.github.issue(REPO, "Search is slow", labels=["Python", "bug"])
    sync.github.item(spec, labelled)
    sf.seed(isolated, gs.state_files({}) | {f"projects/{project}.md": sf.project("Parser rewrite", product=PRODUCT, twin=spec)})
    filters = '[project.github.filters]\nlabels = { any = ["bug"] }\n\n[sync.filters]\nlabels = { any = ["Python"] }\n'
    sync.registered("rewrite", f'format = 1\n\n[project.coduck]\nproject = "{project}"\n\n[project.github]\nproject = "{spec}"\ncreate_in = "{REPO}"\n\n{filters}')
    gs.kept("naming", gs.coduck_config(repo=OTHER, more=ON_GITHUB), "default")
    by_hand = len(sync.github.requests())

    found = report(sync, tmp_path, name="rewrite")
    sync.github.edit(labelled, labels=["Python"])
    asked = len(sync.github.requests())
    later = report(sync, tmp_path, name="rewrite")

    listings = [one.body["variables"]["query"] for one in sync.github.requests()[by_hand:] if one.op == "items" and isinstance(one.body, dict)]
    assert (found["created"], later["created"]) == ({"local": [], "github": []}, {"local": [], "github": []})
    assert set(listings) == {'label:"bug"'}
    assert [one.op for one in sync.github.requests()[asked:] if one.op in ("memberships", "issue")] == []


def test_new_refuses_a_row_that_names_a_label_of_create_with_of_another_sync_config(sync, isolated, tmp_path):
    """new refuses a sync config beside another one of its local issue store, not retired, where one of the two
    names under create_with a label that a row of the labels of the other names on that side, or that its filter of
    both sides names, whichever of the two is registered first, in words that name the label and its side, and
    before GitHub is asked. The same sync config is taken for another local issue store, and in the place of the one
    it was refused beside."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    folder = tmp_path / "issues"
    folder.mkdir()
    sync.registered(NAME, gs.coduck_config(more=ON_GITHUB))
    sync.registered("rows", gs.files_config(folder, more=SPELLED))
    asked = len(sync.github.requests())
    spelled = sync.written("spelled", gs.coduck_config(repo=OTHER, more=SPELLED))

    by_a_row = sync.run(tmp_path, "gh", "sync", "new", "spelled", spelled)
    by_the_filter = sync.run(tmp_path, "gh", "sync", "new", "filtered", sync.written("filtered", gs.coduck_config(repo=OTHER, more='[sync.filters]\nlabels = { any = ["python"] }\n')))
    registered_first = sync.run(tmp_path, "gh", "sync", "new", "naming", sync.written("naming", gs.files_config(folder, more=ON_GITHUB.replace("github", "files"))))
    unasked = len(sync.github.requests())
    replacing = sync.run(tmp_path, "gh", "sync", "new", "-r", NAME, "spelled", spelled)

    assert sf.outcome(by_a_row) == (1, "", REFUSED.format(name=NAME, found=f'labels: "Python" on GitHub {NO_MERGE} {BY_A_ROW}'))
    assert sf.outcome(by_the_filter) == (1, "", REFUSED.format(name=NAME, found=f'labels: "Python" on GitHub {NO_MERGE} {BY_THE_FILTER}'))
    assert sf.outcome(registered_first) == (1, "", REFUSED.format(name="rows", found=f'labels: "Python" locally {NO_MERGE} {BY_A_ROW}'))
    assert unasked == asked
    assert (replacing.status, replacing.err) == (0, "")
    assert {row["name"]: bool(row["retired"]) for row in syncdb.Db().configs()} == {NAME: True, "rows": False, "spelled": False}


def test_new_r_reads_the_same_base_of_labels(sync, isolated, tmp_path):
    """new -r hands nothing over for create_with: the sync base of labels is that of the local issue store, which
    the sync config that takes the place of another reads as it is. A label that the old one carried to both sides
    stays on both and is synced no more once the new one names it: taken off one side, it stays on the other. And
    a label that a later sync config names no more, held in one half of the sync base, is not carried while it
    stays as it is; once it changes, it is merged as any label."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["Python"])}, "")
    twin = f"{REPO}#1"
    report(sync, tmp_path)
    carried = (labels_on(sync.github, twin), base_of("1-fold-accents"))

    naming = sync.run(tmp_path, "gh", "sync", "new", "-r", NAME, "naming", sync.written("naming", gs.coduck_config(more=ON_GITHUB)))
    handed = base_of("1-fold-accents")
    edited(store, "1-fold-accents", issue("Fold accents", twin=twin))
    before = len(sync.github.requests())
    named = left(report(sync, tmp_path, name="naming"))
    synced_no_more = (writes(sync.github, before), labels_on(sync.github, twin), base_of("1-fold-accents"))
    plain = sync.run(tmp_path, "gh", "sync", "new", "-r", "naming", "plain", sync.written("plain", gs.coduck_config()))
    as_it_is = (left(report(sync, tmp_path, name="plain")), text_of(store, "1-fold-accents"), base_of("1-fold-accents"))
    sync.github.edit(twin, labels=[])
    report(sync, tmp_path, name="plain")
    sync.github.edit(twin, labels=["Python"])
    changed = report(sync, tmp_path, name="plain")

    assert (naming.status, naming.err, plain.status, plain.err) == (0, "", 0, "")
    assert (carried, handed) == (([["Python"]], halves(["Python"], ["Python"])), halves(["Python"], ["Python"]))
    assert (named, synced_no_more) == (NOTHING, ([], [["Python"]], halves([], ["Python"])))
    assert as_it_is == (NOTHING, issue("Fold accents", twin=twin), halves([], ["Python"]))
    assert changed["pulled"] == [{"local": "1-fold-accents", "github": twin, "attribute": "labels", "from": [], "to": ["Python"]}]
    assert (text_of(store, "1-fold-accents"), base_of("1-fold-accents")) == (issue("Fold accents", twin=twin, labels=["Python"]), halves(["Python"], ["Python"]))


# ==== beside the filters and a GitHub Project


def test_a_filter_by_the_label_selects_what_the_sync_created(sync, isolated, tmp_path):
    """The filter of a side compares a label as it is written, so a GitHub filter by the label of create_with has
    in the sync set of GitHub every issue that the sync created there, beside those that a colleague gave the
    label, and no other. Where a colleague takes the label off a twin, the twin leaves that sync set, its pair is
    merged on while its local issue is in the local one, and the label is not put back."""
    sync.github.repo(REPO)
    unlabelled = sync.github.issue(REPO, "Export to PDF")
    labelled = sync.github.issue(REPO, "Search is slow", labels=["Python"])
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, f'{ON_GITHUB}\n[product.github.filters]\nlabels = {{ any = ["Python"] }}\n')
    twin = f"{REPO}#3"

    found = report(sync, tmp_path)
    selected = plan(sync, tmp_path)["sets"]
    listed = sync.run(tmp_path, "gh", "sync", "list", twin)
    sync.github.edit(twin, labels=[])
    before = len(sync.github.requests())
    later = report(sync, tmp_path)
    left_out = plan(sync, tmp_path)["sets"]

    assert found["created"] == {"local": [{"local": "2-search-is-slow", "github": labelled, "where": PRODUCT}], "github": [{"local": "1-fold-accents", "github": twin, "where": REPO}]}
    assert (selected["gh"], selected["paired"]) == ([{"github": labelled}, {"github": twin}], [{"local": "1-fold-accents", "github": twin}, {"local": "2-search-is-slow", "github": labelled}])
    assert (listed.status, "in gh" in listed.out, unlabelled in json.dumps(selected)) == (0, True, False)
    assert (left(later), writes(sync.github, before), labels_on(sync.github, twin)) == (NOTHING, [], [[]])
    assert (left_out["gh"], left_out["paired"], text_of(store, "1-fold-accents")) == ([{"github": labelled}], selected["paired"], issue("Fold accents", twin=twin))


def test_a_project_sync_gives_the_labels_to_the_issues_it_creates_and_writes_no_field_of_the_github_project(sync, isolated, tmp_path):
    """A project sync gives the labels of create_with as a product sync does: the twin of an issue of the board is
    created with those of the side of GitHub and put into the GitHub Project, and the local issue of an item with
    those of the local side, on the board. Nothing else is written to the GitHub Project: of its writes, the one
    request that adds the item of the new twin came."""
    project, spec = "1-parser-rewrite", "orgs/acme/projects/7"
    sync.github.repo(REPO)
    sync.github.project(spec, "Parser rewrite")
    arriving = sync.github.issue(REPO, "Search is slow", labels=["bug"])
    sync.github.item(spec, arriving)
    board = {f"projects/{project}.md": sf.project("Parser rewrite", product=PRODUCT, twin=spec, issues=["1-fold-accents"])}
    sf.seed(isolated, gs.state_files({"1-fold-accents": issue("Fold accents", labels=["search"])}) | board)
    store = sf.state_path(isolated)
    config = f'format = 1\n\n[project.coduck]\nproject = "{project}"\ncreate_with = {{ labels = ["from-github"] }}\n\n[project.github]\nproject = "{spec}"\ncreate_in = "{REPO}"\ncreate_with = {{ labels = ["Python"] }}\n'
    sync.registered("rewrite", config)
    twin = f"{REPO}#2"

    found = report(sync, tmp_path, name="rewrite")

    assert found["created"] == {"local": [{"local": "2-search-is-slow", "github": arriving, "where": PRODUCT}], "github": [{"local": "1-fold-accents", "github": twin, "where": REPO}]}
    assert (created_with(sync.github), labels_on(sync.github, twin, arriving)) == ([["Python", "search"]], [["Python", "search"], ["bug"]])
    assert text_of(store, "2-search-is-slow") == issue("Search is slow", "inbox", labels=["bug", "from-github"], twin=arriving)
    assert writes(sync.github) == ["create None", "add-item None", f"set-status {twin}"]
    assert sorted(str(one["content"]) for one in sync.github.items_of(spec)) == [arriving, twin]
    assert sf.file_at(store, f"projects/{project}.md") == sf.project("Parser rewrite", product=PRODUCT, twin=spec, issues=["1-fold-accents", "2-search-is-slow"])
    assert (left(found)[2:], left(report(sync, tmp_path, name="rewrite"))) == (NOTHING[2:], NOTHING)
