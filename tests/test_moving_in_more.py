"""Rule 123, coduck state migrate beyond what tests/oracle/test_moving_in.py pins: a run killed between the transaction
of the state repository and those of the clones, a transaction of the state repository that git refuses for one of its
refs, a record other than planned found by the checks, two clones that keep one review, a record of format 7 that lacks
a field the migration reads, a map that cannot be read, a ref gone from its clone before it is removed, an issue that
would not read as written, and what the migration makes of epics in forms that file does not hold. The clones are built
in the test's own folder with reviews in format 7 as CoDuck 0.22.0 kept them, every text invented."""

import os
import shutil
import signal
import sys
from pathlib import Path

import gitfixtures as g
import migrationcases as mc
import statefixtures as sf
from coduck import migrations

F = mc.F
T = sf.T0
DAY = 86_400
TOOL = "https://example.test/tool"
PRODUCTS = {"products/1-the-tool.md": sf.product("The tool", origin=TOOL), "products/2-pages.md": sf.product("Pages")}
DESCRIBED = "\n\nWhat the review is about.\n"
NAMES = ["tool1-keep-the-layout", "tool2-draw-the-layout-again"]


def record_7(repo: str, title: str, *, branch: str = g.BRANCH, opened: int = T, project: str | None = "layout") -> dict:
    made = {"format": 7, "reviewers": [], "repo": repo, "branch": branch, "base": "refs/heads/main", "title": title, "author": "tool-session", "opened": sf.iso(opened), "state": "open"}
    return made | ({"project": project} if project else {})


def listed(isolated, *repos: g.Repo) -> None:
    isolated.repos_file.parent.mkdir(parents=True, exist_ok=True)
    isolated.repos_file.write_text("".join(f"{repo.git_dir.resolve()}\n" for repo in repos))


def two_reviews(tmp_path: Path, isolated) -> tuple[g.Repo, list[str]]:
    """A listed clone whose remote is the origin of product 1-the-tool, with two open reviews of project layout; their
    tips."""
    sf.seed(isolated, PRODUCTS)
    tool = g.make_repo(tmp_path / "clones", "tool", origin=TOOL)
    g.branch_worktree(tool, "split", {"split.txt": "split\n"}, "Add the split")
    tips = [
        g.review_7(tool.root, 1, record_7("tool", "Keep the layout"), f"# Keep the layout{DESCRIBED}", when=T)[-1],
        g.review_7(tool.root, 2, record_7("tool", "Draw the layout again", branch="split", opened=T + DAY), f"# Draw the layout again{DESCRIBED}", when=T + DAY)[-1],
    ]
    listed(isolated, tool)
    return tool, tips


KILLER = """#!{python}
import os
import signal
import subprocess
import sys

args = sys.argv[1:]
proc = subprocess.run([{git!r}, *args])
if proc.returncode == 0 and "update-ref" in args and any({store!r} in arg for arg in args):
    os.kill(os.getppid(), signal.SIGKILL)
sys.exit(proc.returncode)
"""


def killing_git(tmp_path: Path, store: Path) -> dict[str, str | None]:
    """A PATH whose git kills the process that ran it right after a ref update of the state repository succeeded."""
    folder = tmp_path / "killing-bin"
    folder.mkdir()
    wrapper = folder / "git"
    wrapper.write_text(KILLER.format(python=sys.executable, git=shutil.which("git"), store=str(store)))
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}


def test_a_run_killed_after_the_stores_transaction_is_finished_by_the_next(coduck, isolated, tmp_path):
    tool, tips = two_reviews(tmp_path, isolated)
    store = sf.state_path(isolated)

    killed = coduck(tmp_path, "state", "migrate", env=killing_git(tmp_path, store), timeout=120)

    assert killed.status == -signal.SIGKILL
    assert sorted(g.stored(store)) == NAMES
    assert g.refs(tool.root, "refs/coduck/") == {"refs/coduck/1": tips[0], "refs/coduck/2": tips[1]}
    written = g.refs(store)

    again = coduck(tmp_path, "state", "migrate", timeout=120)

    assert (again.status, again.err) == (0, "")
    assert again.out.splitlines() == [f"tool/{n}: review {name} was copied before; removed it from its clone" for n, name in enumerate(NAMES, start=1)] + [migrations.NOTHING_LEFT, "brought 2 reviews to format 9 in the state repository"]
    # The step to format 9 inside the state repository, rule 361, adds one commit on each review that was written.
    assert {ref: g.commit_info(store, sha).parents for ref, sha in g.refs(store).items() if ref != sf.MAIN} == {ref: [sha] for ref, sha in written.items() if ref != sf.MAIN}
    assert sf.main(store) == written[sf.MAIN]
    assert g.refs(tool.root, "refs/coduck/") == {}
    assert [g.commit_info(store, f"{g.review_ref(name)}~1").parents for name in NAMES] == [[tip] for tip in tips]


def test_a_store_transaction_that_git_refuses_for_one_ref_writes_none(coduck, isolated, tmp_path):
    tool, tips = two_reviews(tmp_path, isolated)
    store = sf.state_path(isolated)
    before = g.refs(store)
    # The last ref of the transaction cannot be locked, so the ones before it are written only if it is not atomic.
    lock = store / "refs" / "coduck" / "reviews" / f"{NAMES[-1]}.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("")

    refused = coduck(tmp_path, "state", "migrate", timeout=120)

    assert (refused.status, refused.out) == (1, "")
    assert refused.err.startswith(f"coduck: could not write the reviews into the state repository {store}: "), refused.err
    assert g.refs(store) == before
    assert g.refs(tool.root, "refs/coduck/") == {"refs/coduck/1": tips[0], "refs/coduck/2": tips[1]}

    lock.unlink()
    moved = coduck(tmp_path, "state", "migrate", timeout=120)

    assert (moved.status, moved.err) == (0, "")
    assert sorted(g.stored(store)) == NAMES
    assert g.refs(tool.root, "refs/coduck/") == {}


def test_a_record_other_than_planned_stops_the_run_before_any_clone(isolated, tmp_path, monkeypatch):
    tool, tips = two_reviews(tmp_path, isolated)
    store = sf.state_path(isolated)
    real = migrations.commit

    def then_rewritten(built: migrations.Built) -> None:
        real(built)
        ref = g.review_ref(NAMES[0])
        files = {path: g.git(store, "cat-file", "blob", blob) for path, blob in g.tree_files(store, ref).items()}
        files["review.json"] = files["review.json"].replace('"product": "1-the-tool"', '"product": "2-pages"')
        tree = g.nested_tree(store, {path: g.hash_text(store, text) for path, text in files.items()})
        rewritten = g.git(store, "commit-tree", tree, "-p", tips[0], input="migrate by coduck\n").strip()
        g.git(store, "update-ref", ref, rewritten)

    monkeypatch.setattr(migrations, "commit", then_rewritten)

    report = migrations.migrate(None, tmp_path)

    assert report.refusals == [
        f"review tool/1, copied to {NAMES[0]}, holds a record whose product is not as planned",
        f"the clone {tool.git_dir.resolve()} has 2 reviews to copy, and 1 of them is copied as planned",
        migrations.CHECKS_FAILED,
    ]
    assert report.lines[:2] == [f"tool/1: review {NAMES[0]}, product 1-the-tool", f"tool/2: review {NAMES[1]}, product 1-the-tool"]
    assert g.refs(tool.root, "refs/coduck/") == {"refs/coduck/1": tips[0], "refs/coduck/2": tips[1]}


def test_two_clones_that_keep_one_review_are_refused_and_nothing_is_written(isolated, tmp_path):
    tool, tips = two_reviews(tmp_path, isolated)
    copy = g.make_repo(tmp_path / "copies", "copy", origin=TOOL)
    g.git(copy.root, "fetch", "-q", str(tool.root), "refs/coduck/1:refs/coduck/1")
    listed(isolated, tool, copy)
    store = sf.state_path(isolated)
    before = g.refs(store)
    opening = g.history(tool.root, tips[0])[-1]

    report = migrations.migrate(None, tmp_path)

    assert report.refusals == [f"reviews tool/1 and copy/1 are one review, opened by the commit {opening}: delete the ref of the one not to keep and migrate again"]
    assert report.lines == []
    assert g.refs(store) == before
    assert (g.refs(tool.root, "refs/coduck/"), g.refs(copy.root, "refs/coduck/")) == ({"refs/coduck/1": tips[0], "refs/coduck/2": tips[1]}, {"refs/coduck/1": tips[0]})


def test_a_map_that_cannot_be_read_is_refused_before_anything_is_written(isolated, tmp_path):
    tool, tips = two_reviews(tmp_path, isolated)
    store = sf.state_path(isolated)
    before = g.refs(store)
    missing = tmp_path / "missing.map"
    former = migrations.former_state_dir()
    (former / "drafts").mkdir(parents=True)
    (former / "drafts" / "kept.json").write_text("[]\n")

    report = migrations.migrate(missing, tmp_path)

    assert (report.lines, report.refusals) == ([], [f"cannot read the map {missing}: No such file or directory"])
    assert g.refs(store) == before
    assert g.refs(tool.root, "refs/coduck/") == {"refs/coduck/1": tips[0], "refs/coduck/2": tips[1]}
    assert (former / "drafts" / "kept.json").read_text() == "[]\n"


def test_a_record_of_format_7_without_a_field_the_migration_reads_is_refused(isolated, tmp_path):
    tool, tips = two_reviews(tmp_path, isolated)
    record = {key: value for key, value in record_7("tool", "Shade the layout", opened=T + 2 * DAY).items() if key != "reviewers"}
    late = g.review_7(tool.root, 3, record, f"# Shade the layout{DESCRIBED}", when=T + 2 * DAY)[-1]
    store = sf.state_path(isolated)
    before = g.refs(store)

    report = migrations.migrate(None, tmp_path)

    assert (report.lines, report.refusals) == ([], ["review tool/3 holds a record without the reviewers that format 7 gives every review"])
    assert g.refs(store) == before
    assert g.refs(tool.root, "refs/coduck/") == {"refs/coduck/1": tips[0], "refs/coduck/2": tips[1], "refs/coduck/3": late}
    g.git(tool.root, "update-ref", "-d", "refs/coduck/3", late)


def test_a_ref_gone_from_its_clone_is_neither_left_nor_removed(isolated, tmp_path):
    tool, tips = two_reviews(tmp_path, isolated)
    g.git(tool.root, "update-ref", "-d", "refs/coduck/1", tips[0])
    gone = migrations.Source(tool.git_dir.resolve(), "tool", 1, tips[0], g.history(tool.root, tips[0])[-1], {})
    kept = migrations.Source(tool.git_dir.resolve(), "tool", 2, tips[1], g.history(tool.root, tips[1])[-1], {})

    assert migrations.removed_from(tool.git_dir.resolve(), [(gone, NAMES[0]), (kept, NAMES[1])]) == ([], [kept])
    assert g.refs(tool.root, "refs/coduck/") == {}


def test_an_issue_that_would_not_read_as_written_is_refused_before_anything_is_written(isolated, tmp_path, monkeypatch):
    sf.seed(isolated, PRODUCTS)
    tool = g.make_repo(tmp_path / "clones", "tool", origin=TOOL)
    g.commit_files(tool.worktree, {"p/e.epic.md": "# The plan\n\n- [One](one.task.md)\n", "p/one.task.md": mc.task("state: todo", title="One")}, "Write the plan")
    tip = g.review_7(tool.root, 1, record_7("tool", "Plan the layout"), f"# Plan the layout{DESCRIBED}", when=T)[-1]
    listed(isolated, tool)
    store = sf.state_path(isolated)
    before = g.refs(store)
    real = migrations.issue_file

    def without_state(file: migrations.Read, header, names):
        data, listed_links = real(file, [line for line in header if not line.startswith("state:")], names)
        return data, listed_links

    monkeypatch.setattr(migrations, "issue_file", without_state)

    report = migrations.migrate(None, tmp_path)

    assert report.lines == []
    assert report.refusals == [
        "the epic file p/e.epic.md of review tool/1 cannot become an issue: issues/1-the-plan.md:1: the header has no state",
        "the task file p/one.task.md of review tool/1 cannot become an issue: issues/2-one.md:1: the header has no state",
    ]
    assert g.refs(store) == before
    assert g.refs(tool.root, "refs/coduck/") == {"refs/coduck/1": tip}


EPICS = {
    "p/a.epic.md": "Read this first.\n\n# The first plan\n\nSee [the end](#end).\n\n- [Shared](tasks/shared.task.md)\n- [Gone](tasks/gone.task.md)\n  - [Under](tasks/under.task.md)\n",
    "p/b.epic.md": f"{F}\nproject: plan-ahead\n{F}\n\n# The second plan\n\n- [Shared](tasks/shared.task.md)\n",
    "p/empty.epic.md": "# Nothing planned yet\n",
    "p/tasks/shared.task.md": mc.task("state: complete", title="Shared"),
    "p/tasks/under.task.md": mc.task("state: complete", title="Under"),
}


def test_what_the_migration_makes_of_epics_where_the_design_says_nothing(isolated, tmp_path):
    """Three epics on one branch: a task two epics name is one issue, a child of both; an item inside an item whose task
    file is missing is a child of the epic; an epic without tasks is todo, though all of none are closed; what stands
    above an epic's title stays above it; a link to an anchor alone is kept and not listed; an epic whose project no
    review carries makes a project of the review's product, open, naming no review; and every issue is written by the
    author of its file."""
    sf.seed(isolated, PRODUCTS)
    tool = g.make_repo(tmp_path / "clones", "tool", origin=TOOL)
    g.commit_files(tool.worktree, EPICS, "Write the plans")
    g.review_7(tool.root, 1, record_7("tool", "Plan the layout"), f"# Plan the layout{DESCRIBED}", when=T)
    listed(isolated, tool)
    store = sf.state_path(isolated)

    report = migrations.migrate(None, tmp_path)

    assert report.refusals == []
    assert report.lines == [
        "tool/1: review tool1-plan-the-layout, product 1-the-tool",
        "made issue 1-the-first-plan from p/a.epic.md of tool/1",
        "made issue 2-shared from p/tasks/shared.task.md of tool/1",
        "made issue 3-under from p/tasks/under.task.md of tool/1",
        "made issue 4-the-second-plan from p/b.epic.md of tool/1",
        "made issue 5-nothing-planned-yet from p/empty.epic.md of tool/1",
        "issue 1-the-first-plan links to tasks/gone.task.md, which is not in the state repository",
        "made project 1-layout, open, naming reviews tool1-plan-the-layout",
        "made project 2-plan-ahead, open, naming no review",
        "moved 1 review of 1 clone into the state repository; made 2 projects and 5 issues",
        "brought 1 review to format 9 in the state repository",
    ]
    assert sf.file_at(store, "issues/1-the-first-plan.md") == (
        f"{F}\nproduct: 1-the-tool\nstate: complete\nchildren:\n  - 2-shared\n  - 3-under\n{F}\n"
        "Read this first.\n\n# The first plan\n\nSee [the end](#end).\n\n- [Shared](2-shared.md)\n- [Gone](tasks/gone.task.md)\n  - [Under](3-under.md)\n"
    )
    assert sf.file_at(store, "issues/2-shared.md") == f"{F}\nproduct: 1-the-tool\nstate: complete\n{F}\n# Shared\n\nText.\n"
    assert sf.file_at(store, "issues/3-under.md") == f"{F}\nproduct: 1-the-tool\nstate: complete\n{F}\n# Under\n\nText.\n"
    assert sorted(name.removeprefix("issues/") for name in sf.files_at(store) if name.startswith("issues/")) == ["1-the-first-plan.md", "2-shared.md", "3-under.md", "4-the-second-plan.md", "5-nothing-planned-yet.md"]
    assert [(c.author_name, c.committer_name) for c in sf.log(store) if c.message.startswith("create issue ")] == [("Oracle Agent", "coduck")] * 5
    assert sf.file_at(store, "issues/4-the-second-plan.md") == f"{F}\nproduct: 1-the-tool\nstate: complete\nchildren:\n  - 2-shared\n{F}\n# The second plan\n\n- [Shared](2-shared.md)\n"
    assert sf.file_at(store, "issues/5-nothing-planned-yet.md") == f"{F}\nproduct: 1-the-tool\nstate: todo\n{F}\n# Nothing planned yet\n"
    assert sf.file_at(store, "projects/1-layout.md") == f"{F}\nproduct: 1-the-tool\nstate: open\nissues:\n  - 1-the-first-plan\n  - 5-nothing-planned-yet\nreviews:\n  - tool1-plan-the-layout\n{F}\n# layout\n"
    assert sf.file_at(store, "projects/2-plan-ahead.md") == f"{F}\nproduct: 1-the-tool\nstate: open\nissues:\n  - 4-the-second-plan\n{F}\n# plan-ahead\n"
    assert g.refs(tool.root, "refs/coduck/") == {}


LANDED = {"p/landed.epic.md": "# The landed plan\n\n- [Old](tasks/old.task.md)\n", "p/tasks/old.task.md": mc.task("state: complete", title="Old")}


def test_only_the_epics_a_branch_adds_become_issues(isolated, tmp_path):
    """An epic and its tasks landed on main stand on the base of every review opened since: no review brings them in,
    so they become no issue, twice or once, and each review says so in a line. A branch that adds an epic brings it in
    with its tasks; one that adds a task to the landed epic brings in nothing, since the epic decides."""
    sf.seed(isolated, PRODUCTS)
    tool = g.make_repo(tmp_path / "clones", "tool", origin=TOOL)
    g.commit_on_main(tool, LANDED, "Land the plan")
    g.branch_worktree(tool, "fresh", {"p/fresh.epic.md": "# The fresh plan\n\n- [New](tasks/new.task.md)\n", "p/tasks/new.task.md": mc.task("state: todo", title="New")}, "Plan afresh")
    g.branch_worktree(tool, "other", {"other.txt": "other\n"}, "Change another file")
    more = {"p/tasks/extra.task.md": mc.task("state: todo", title="Extra"), "p/landed.epic.md": LANDED["p/landed.epic.md"] + "- [Extra](tasks/extra.task.md)\n"}
    g.branch_worktree(tool, "more", more, "Add a task to the landed plan")
    titles = {"fresh": "Plan afresh", "other": "Change another file", "more": "Add a task to the landed plan"}
    for number, (branch, title) in enumerate(titles.items(), start=1):
        g.review_7(tool.root, number, record_7("tool", title, branch=branch, opened=T + number * DAY), f"# {title}{DESCRIBED}", when=T + number * DAY)
    listed(isolated, tool)
    store = sf.state_path(isolated)
    names = ["tool1-plan-afresh", "tool2-change-another-file", "tool3-add-a-task-to-the-landed-plan"]
    landed = "the epic file p/landed.epic.md of review tool/{} stands on its base already, so no review brings it in"

    report = migrations.migrate(None, tmp_path)

    assert report.refusals == []
    assert report.lines == [
        f"tool/1: review {names[0]}, product 1-the-tool",
        "made issue 1-the-fresh-plan from p/fresh.epic.md of tool/1",
        "made issue 2-new from p/tasks/new.task.md of tool/1",
        landed.format(1),
        f"tool/2: review {names[1]}, product 1-the-tool",
        landed.format(2),
        f"tool/3: review {names[2]}, product 1-the-tool",
        landed.format(3),
        f"made project 1-layout, open, naming reviews {', '.join(names)}",
        "moved 3 reviews of 1 clone into the state repository; made 1 project and 2 issues",
        "brought 3 reviews to format 9 in the state repository",
    ]
    assert sorted(name for name in sf.files_at(store) if name.startswith("issues/")) == ["issues/1-the-fresh-plan.md", "issues/2-new.md"]
    assert sf.file_at(store, "projects/1-layout.md") == f"{F}\nproduct: 1-the-tool\nstate: open\nissues:\n  - 1-the-fresh-plan\nreviews:\n" + "".join(f"  - {name}\n" for name in names) + f"{F}\n# layout\n"
    assert g.refs(tool.root, "refs/coduck/") == {}

