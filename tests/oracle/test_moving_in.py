"""Rule 123: coduck state migrate brings every review that a clone still keeps into the state repository. It plans by
reading alone and refuses what it cannot bring before it writes anything; it copies each review with its whole history
and adds one commit of format 8 on it, makes the projects of the reviews' project names and the issues of the epics of
open reviews, writes all of that in one transaction of the store, checks what it wrote, and only then deletes the
clones' review refs, each clone in one transaction conditioned on what it copied. Then the step inside the state
repository, rule 361, adds one commit of format 9 on each review, in a transaction of its own. Run again, it does what
is left.

The clones are built in the test's own folder with reviews in format 7 as CoDuck 0.22.0 kept them
(gitfixtures.review_7), every text invented."""

import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import gitfixtures as g
import migrationcases as mc
import reviewcases as rc
import statefixtures as sf
from conftest import REVIEWER, VERSION, commit_problems, review_problems

F = mc.F
DAY = 86_400
T = sf.T0
TOOL = "https://example.test/tool"
DOCS = "https://example.test/docs"
PRODUCTS = {
    "products/1-the-tool.md": sf.product("The tool", origin=TOOL),
    "products/2-pages.md": sf.product("Pages"),
    "products/3-docs.md": sf.product("Docs", origin=DOCS),
}
MAP = "pages-move 2-pages\n* 3-docs\n"
DESCRIBED = "\n\nWhat the review is about.\n"
STDIN = "-" * 2 + "stdin"


def counted(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


# The lines of the migration's output. Those of F2 are as the design gives them; the others are recommendations,
# each kept here alone so that a decision changes one line.
def moved(address: str, name: str, product: str) -> str:
    return f"{address}: review {name}, product {product}"


def made_issue(name: str, path: str, address: str) -> str:
    return f"made issue {name} from {path} of {address}"


def made_project(name: str, state: str, reviews: list[str]) -> str:
    return f"made project {name}, {state}, naming reviews {', '.join(reviews)}"


def summary(reviews: int, clones: int, projects: int, issues: int) -> str:
    return f"moved {counted(reviews, 'review')} of {counted(clones, 'clone')} into the state repository; made {counted(projects, 'project')} and {counted(issues, 'issue')}"


NOTHING_LEFT = "every review of the clones is in the state repository"
# The lines of the step to format 9 inside the state repository, rule 361, words the design leaves to the build.
IN_FORMAT = "every review and every ref of comments of the state repository is in the format this version reads"


def to_9(reviews: int) -> str:
    return f"brought {counted(reviews, 'review')} to format 9 in the state repository"


def changed_after_copy(address: str, name: str) -> str:
    return f"coduck: review {address} changed in its clone after it was copied to {name}; nothing of it was removed there"


def added_to_project(name: str, reviews: list[str]) -> str:
    """Recommended: the line of a project of the store that the words of a review project name fit."""
    return f"added {'review' if len(reviews) == 1 else 'reviews'} {', '.join(reviews)} to project {name}"


def copied_before(address: str, name: str) -> str:
    """Recommended: the line of a review a run copied before, whose ref a later run takes out of its clone."""
    return f"{address}: review {name} was copied before; removed it from its clone"


def link_listed(issue: str, target: str) -> str:
    """Recommended: the line of a link of a migrated text that stays as written."""
    return f"issue {issue} links to {target}, which is not in the state repository"


def wait_left_out(issue: str, path: str, epic: str) -> str:
    """Recommended: the line of a waits-for path that names no task of the epic."""
    return f"issue {issue} waits for {path}, which is no task of {epic}; it is left out of blocked-by"


NONE_FITS = "no product has an origin that is a remote of its clone"


def two_fit(one: str, other: str) -> str:
    return f"{one} and {other} both have an origin that is a remote of its clone"


def no_product(address: str, why: str) -> str:
    """Recommended: the refusal of a review that gets no product, phase 1."""
    return f"coduck: review {address} gets no product: {why}, and the map names none for it"


def iso(when: int) -> str:
    return sf.iso(when)


def record_7(repo: str, title: str, *, branch: str = g.BRANCH, author: str = "tool-session", opened: int = T, project: str | None = None, origin: str | None = None, reviewers: list[str] | None = None) -> dict:
    """A record of an open review as CoDuck 0.22.0 wrote it at opening."""
    made = {"format": 7, "reviewers": reviewers or [], "repo": repo, "branch": branch, "base": "refs/heads/main", "title": title, "author": author, "opened": iso(opened), "state": "open"}
    return made | ({"project": project} if project else {}) | ({"origin": origin} if origin else {})


def done_write(repo: g.Repo, record: dict, when: int) -> g.Write:
    """The commit of a Done by the reviewer, with the span its branch has in the clone."""
    head = g.commit_of(repo.root, f"refs/heads/{record['branch']}")
    start = g.merge_base(repo.root, "main", head)
    return g.Write("done", REVIEWER, {"review.json": g.record_text(record | {"state": "done", "finished": iso(when), "doneBase": start, "doneHead": head})}, role="reviewer")


@dataclass
class Review:
    """A review of a clone as the test built it, and what the migration should make of it."""

    repo: g.Repo
    number: int
    name: str
    product: str
    chain: list[str]
    found: dict | None = None

    @property
    def address(self) -> str:
        return f"{self.repo.name}/{self.number}"

    @property
    def tip(self) -> str:
        return self.chain[-1]

    @property
    def opening(self) -> str:
        return self.chain[0]


@dataclass
class Scene:
    store: Path
    main: str
    reviews: list[Review]
    clones: list[g.Repo]
    map: Path


def clone(tmp_path: Path, name: str, origin: str | None = None) -> g.Repo:
    return g.make_repo(tmp_path / "clones", name, origin=origin)


def listed(isolated, *repos: g.Repo) -> None:
    """The former list of registered repos, as versions before 1.0.0 kept it, naming the clones given."""
    isolated.repos_file.parent.mkdir(parents=True, exist_ok=True)
    isolated.repos_file.write_text("".join(f"{repo.git_dir.resolve()}\n" for repo in repos))


def built(*repos: g.Repo) -> None:
    """The clones hold valid reviews of format 7 before the migration, so that a failure after it is the migration's."""
    assert [problem for repo in repos for problem in review_problems(repo.git_dir)] == []


def migrate(coduck, cwd: Path, *args: object, env: dict | None = None):
    return coduck(cwd, "state", "migrate", *args, env=env, timeout=120)


def lines(result) -> list[str]:
    return result.out.splitlines()


def header_of(text: str) -> dict:
    """The fields of the header of a file as CoDuck writes one: a value on its key's line, a list an item a line."""
    if not text.startswith(f"{F}\n"):
        return {}
    found: dict = {}
    key = None
    for line in text.split("\n")[1:]:
        if line == F:
            break
        if line.startswith("  - ") and key is not None:
            found[key].append(line.removeprefix("  - "))
        else:
            key, _, value = line.partition(":")
            found[key] = value.strip() if value.strip() else []
    return found


def body_of(text: str) -> str:
    """What follows the header of a file."""
    if not text.startswith(f"{F}\n"):
        return text
    return text.split(f"\n{F}\n", 1)[1]


def thing_files(store: Path, folder: str) -> dict[str, str]:
    return {path.removeprefix(f"{folder}/").removesuffix(".md"): text for path, text in sf.files_at(store).items() if path.startswith(f"{folder}/")}


def as_9(record: dict, product: str, formerly: str, found: dict | None, span: tuple[str, str]) -> dict:
    """B3 and rule 361: the record of format 9 of one of format 7, read by its fields, the order aside: no clone, the
    URL alone of how the product was found, the base by its branch name and the span recorded, its head and its merge
    base."""
    kept = {k: v for k, v in record.items() if k not in ("format", "repo", "project")}
    named = {"base": record["base"].removeprefix("refs/heads/"), "head": span[0], "mergeBase": span[1]}
    return kept | {"format": 9, "product": product, "formerly": formerly} | named | ({} if found is None else {"found": {"url": found["url"]}})


def of_today(store: Path, name: str) -> str:
    """The commit of the step of today on the review named name, the step to format 8, under the step to format 9."""
    (parent,) = g.commit_info(store, g.review_ref(name)).parents
    return parent


def outside_reviews(repo: g.Repo) -> dict:
    """Everything of a clone but its review refs: every other ref, what HEAD holds, the configuration, the worktrees and
    the status of each, whether a fetch wrote FETCH_HEAD, and every object the repo holds."""
    git_dir = repo.git_dir
    trees = g.worktrees(repo.root)
    return {
        "refs": {name: sha for name, sha in g.refs(repo.root).items() if not name.startswith("refs/coduck/")},
        "head": (git_dir / "HEAD").read_text(),
        "config": (git_dir / "config").read_bytes(),
        "worktrees": trees,
        "status": {path: g.status(path) for path in trees},
        "fetched": (git_dir / "FETCH_HEAD").exists(),
        "objects": g.objects(repo.root),
    }


def review_refs(repo: g.Repo) -> dict[str, str]:
    return g.refs(repo.root, "refs/coduck/") | g.refs(repo.root, g.FORMER_REFS)


THREAD = "1a2b3c4d"
NOTE = "5c6d7e8f"
EDIT = "9a8b7c6d"
SPEC = "0a1b2c3d"
DRAFT = {"id": "4e5f6a7b", "kind": "reply", "thread": "conversation", "body": "A draft the reviewer has not posted yet.", "at": iso(T + 6 * DAY)}


def tool_1_writes(repo: g.Repo, when: int) -> list[g.Write]:
    """Review tool/1 as it was used: a thread of the reviewer's on a line of the branch and the agent's answer, a note,
    a pending edit, a run specification and a message posted through a session for the reviewer."""
    head = g.head(repo.worktree)
    line = g.line_number(g.NOTES_ON_BRANCH, "delta")
    opened = {"type": "open", "author": REVIEWER, "role": "reviewer", "at": iso(when + 60), "anchor": {"path": "notes.txt", "side": "new", "startLine": line, "endLine": line, "commit": head}, "lines": ["delta"]}
    asked = {"type": "message", "author": REVIEWER, "role": "reviewer", "at": iso(when + 60), "body": "Is delta the last item?"}
    answered = {"type": "message", "author": "tool-session", "role": "agent", "at": iso(when + 120), "body": "Yes, delta ends the list."}
    edit = {"author": REVIEWER, "at": iso(when + 180), "commit": head, "path": "notes.txt", "state": "pending", "seq": 1, "change": "edit"}
    patch = "@@ -4 +4,2 @@\n delta\n+epsilon\n"
    note = {"author": "tool-session", "role": "agent", "at": iso(when + 240), "text": "The pull request is example/tool#7.", "seq": 1}
    spec = {"name": "tables", "python": "3.12", "requirements": ["duckdb"], "author": REVIEWER, "role": "reviewer", "at": iso(when + 300), "seq": 1}
    posted = {"type": "message", "author": REVIEWER, "role": "reviewer", "through": "fork-session", "at": iso(when + 360), "body": "Keep the column as it is, as we agreed."}
    return [
        g.Write("thread", REVIEWER, {f"threads/{THREAD}.jsonl": g.jsonl(opened, asked)}, role="reviewer"),
        g.Write("reply", "tool-session", {f"threads/{THREAD}.jsonl": g.jsonl(opened, asked, answered)}),
        g.Write("edit", REVIEWER, {f"edits/{EDIT}.json": g.record_text(edit), f"edits/{EDIT}.patch": patch, f"edits/{EDIT}.base": g.NOTES_ON_BRANCH, f"edits/{EDIT}.text": g.NOTES_ON_BRANCH + "epsilon\n"}, role="reviewer"),
        g.Write("note", "tool-session", {f"notes/{NOTE}.json": g.record_text(note)}),
        g.Write("spec", REVIEWER, {f"specs/{SPEC}.json": g.record_text(spec)}, role="reviewer"),
        g.Write("reply", REVIEWER, {"threads/conversation.jsonl": g.jsonl(posted)}, role="reviewer", through="fork-session"),
    ]


def scene(tmp_path: Path, isolated, extra_products: dict | None = None) -> Scene:
    """Two clones of the former list, with five reviews in format 7: tool, whose ssh remote is the origin of product
    1-the-tool, holds an open review and two done ones, of the project names layout and old-layout; pages, without a
    remote, holds an open review of project pages-move whose branch holds an epic of two tasks, and an open one of no
    project, which the map's star gives 3-docs. tool/1 has the reviewer's drafts."""
    main = sf.seed(isolated, PRODUCTS | (extra_products or {}))
    store = sf.state_path(isolated)
    tool = clone(tmp_path, "tool", "git@example.test:tool.git")
    g.branch_worktree(tool, "split", {"split.txt": "split\n"}, "Add the split")
    g.branch_worktree(tool, "old", {"old.txt": "old\n"}, "Add the old layout")
    pages = clone(tmp_path, "pages")
    g.commit_files(pages.worktree, mc.LINKED, "Write the epic and its tasks")
    g.branch_worktree(pages, "loose", {"loose.txt": "loose\n"}, "Gather the loose pages")
    found = {"remote": "origin", "url": "git@example.test:tool.git"}
    origin = "git@example.test:tool.git"

    def opened(repo: g.Repo, number: int, title: str, day: int, *, done: bool = False, writes: tuple = (), **fields) -> list[str]:
        record = record_7(repo.name, title, opened=T + day * DAY, **fields)
        steps = [*writes, *([done_write(repo, record, T + day * DAY + 600)] if done else [])]
        return g.review_7(repo.root, number, record, f"# {title}{DESCRIBED}", steps, when=T + day * DAY)

    reviews = [
        Review(tool, 1, "tool1-keep-the-layout-in-one-column", "1-the-tool", opened(tool, 1, "Keep the layout in one column", 1, project="layout", origin=origin, writes=tuple(tool_1_writes(tool, T + DAY))), found),
        Review(tool, 2, "tool2-draw-the-layout-again", "1-the-tool", opened(tool, 2, "Draw the layout again", 2, done=True, branch="split", project="layout", origin=origin), found),
        Review(tool, 3, "tool3-take-the-old-layout-out", "1-the-tool", opened(tool, 3, "Take the old layout out", 3, done=True, branch="old", project="old-layout", origin=origin), found),
        Review(pages, 1, "pages1-move-the-pages-into-one-folder", "2-pages", opened(pages, 1, "Move the pages into one folder", 4, author="pages-session", project="pages-move")),
        Review(pages, 2, "pages2-name-the-loose-pages", "3-docs", opened(pages, 2, "Name the loose pages", 5, author="pages-session", branch="loose")),
    ]
    built(tool, pages)
    listed(isolated, tool, pages)
    drafts = isolated.drafts_dir / f"{reviews[0].opening}.json"
    drafts.parent.mkdir(parents=True, exist_ok=True)
    drafts.write_text(json.dumps([DRAFT], ensure_ascii=False))
    mapped = tmp_path / "products.map"
    mapped.write_text(MAP)
    return Scene(store, main, reviews, [tool, pages], mapped)


def main_output(s: Scene) -> str:
    names = {r.address: r.name for r in s.reviews}
    return "".join(
        f"{line}\n"
        for line in [
            *(moved(r.address, r.name, r.product) for r in s.reviews[:4]),
            *(made_issue(mc.LINKED_ISSUES[path], path, "pages/1") for path in mc.LINKED),
            moved("pages/2", names["pages/2"], "3-docs"),
            made_project("1-layout", "open", [names["tool/1"], names["tool/2"]]),
            made_project("2-old-layout", "closed", [names["tool/3"]]),
            made_project("3-pages-move", "open", [names["pages/1"]]),
            summary(5, 2, 3, 3),
        ]
    )


# Where the trailers of a commit name an action id, rule 351, which the tests read as this alone.
ACTION = "Action: <id>"


def trailers_of_the_step(repo: g.Repo, review: Review) -> list[str]:
    """The trailers of the commit of the step to format 8: the span from the clone, its action, no side, and the
    version."""
    record = json.loads(g.read_blob(repo.root, review.tip, "review.json") or "{}")
    return [*g.span_trailers(repo.root, record), ACTION, f"Coduck: {VERSION}"]


def with_action(trailers: list[str]) -> list[str]:
    """The trailers with the one that names an action id of 32 hex digits read as ACTION."""
    return [ACTION if re.fullmatch(r"Action: [0-9a-f]{32}", line) else line for line in trailers]


def test_every_review_moves_with_its_whole_history(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    histories = {r.name: g.history(r.repo.root, r.tip) for r in s.reviews}
    expected_trailers = {r.name: trailers_of_the_step(r.repo, r) for r in s.reviews}

    result = migrate(coduck, tmp_path, "-m", s.map)

    assert (result.status, result.out, result.err) == (0, f"{main_output(s)}{to_9(5)}\n", "")
    stored = g.stored(s.store)
    assert sorted(stored) == sorted(r.name for r in s.reviews)
    for r in s.reviews:
        tip = stored[r.name]
        today = of_today(s.store, r.name)
        step = g.commit_info(s.store, today)
        assert step.parents == [r.tip], r.address
        assert g.history(s.store, tip) == [tip, today, *histories[r.name]], r.address
        assert (step.author_name, step.author_email, step.committer_name, step.message.split("\n")[0]) == ("coduck", "", "coduck", "migrate by coduck"), r.address
        assert with_action(g.trailers(s.store, today)) == expected_trailers[r.name], r.address
        assert commit_problems(s.store, r.name, today) == commit_problems(s.store, r.name, tip) == []
    assert [review_refs(repo) for repo in s.clones] == [{}, {}]


def test_only_review_json_changes_and_every_blob_stays(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    records = {r.name: json.loads(g.read_blob(r.repo.root, r.tip, "review.json") or "{}") for r in s.reviews}
    spans = {r.name: (head := g.commit_of(r.repo.root, f"refs/heads/{records[r.name]['branch']}"), g.merge_base(r.repo.root, "main", head)) for r in s.reviews}

    result = migrate(coduck, tmp_path, "-m", s.map)

    assert (result.status, result.out) == (0, f"{main_output(s)}{to_9(5)}\n")

    for r in s.reviews:
        tip = g.commit_of(s.store, g.review_ref(r.name))
        before, after = g.tree_files(r.repo.root, r.tip), g.tree_files(s.store, tip)
        assert g.changed_paths(s.store, tip) == g.changed_paths(s.store, of_today(s.store, r.name)) == {"review.json"}, r.address
        assert {path: blob for path, blob in after.items() if path != "review.json"} == {path: blob for path, blob in before.items() if path != "review.json"}, r.address
        assert g.history(s.store, tip)[-1] == r.opening, r.address
        assert g.read_review(s.store, r.name).review == as_9(records[r.name], r.product, r.address, r.found, spans[r.name]), r.address


@pytest.mark.parametrize(("repo_name", "letters"), rc.MIGRATED, ids=[case[0] for case in rc.MIGRATED])
def test_names_of_moved_reviews_carry_the_repos_letters(coduck, isolated, tmp_path, repo_name, letters):
    sf.seed(isolated, PRODUCTS)
    made = clone(tmp_path, repo_name, TOOL)
    g.review_7(made.root, 4, record_7(repo_name, "Name the clone's letters"), f"# Name the clone's letters{DESCRIBED}", when=T)
    g.review_7(made.root, 12, record_7(repo_name, "日本語"), f"# 日本語{DESCRIBED}", when=T)
    built(made)
    listed(isolated, made)

    result = migrate(coduck, tmp_path)

    assert result.status == 0, result.err
    assert sorted(g.stored(sf.state_path(isolated))) == sorted([f"{letters}12", f"{letters}4-name-the-clones-letters"])
    assert lines(result)[:2] == [moved(f"{repo_name}/4", f"{letters}4-name-the-clones-letters", "1-the-tool"), moved(f"{repo_name}/12", f"{letters}12", "1-the-tool")]


@pytest.mark.parametrize(("case", "clone_name", "number", "before", "eight", "after"), [(*case, rc.RECORDS_9[case[0]]) for case in rc.RECORDS], ids=[case[0] for case in rc.RECORDS])
def test_the_record_of_format_9_by_the_table(coduck, isolated, tmp_path, case, clone_name, number, before, eight, after):
    sf.seed(isolated, {f"products/{name}.md": sf.product(name, origin=origin) for name, origin in rc.RECORD_PRODUCTS.items()})
    made = clone(tmp_path, clone_name, rc.RECORD_CLONES[clone_name])
    g.branch_worktree(made, "split", {"split.txt": "split\n"}, "Add the split")
    for tracked in rc.RECORD_TRACKED:
        g.fetched(made.root, tracked, g.commit_of(made.root, "main"))
    head = g.commit_of(made.root, "refs/heads/split")
    start = g.merge_base(made.root, "main", head)

    def filled(record: dict) -> dict:
        place = {rc.CLONE: str(made.git_dir.resolve()), rc.BASE: start, rc.HEAD: head}
        return {key: place.get(value, value) if isinstance(value, str) else value for key, value in record.items()}

    g.review_7(made.root, number, filled(before), f"# {before['title']}{DESCRIBED}", when=T)
    built(made)
    listed(isolated, made)
    mapped = tmp_path / "products.map"
    mapped.write_text(rc.RECORD_MAP)

    result = migrate(coduck, tmp_path, "-m", mapped)

    assert result.status == 0, result.err
    (name,) = g.stored(sf.state_path(isolated))
    assert g.read_review(sf.state_path(isolated), name, of_today(sf.state_path(isolated), name)).review == filled(eight)
    assert g.read_review(sf.state_path(isolated), name).review == filled(after)


def test_products_come_from_remotes_then_the_map(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)

    result = migrate(coduck, tmp_path, "-m", s.map)

    assert (result.status, result.out) == (0, f"{main_output(s)}{to_9(5)}\n")
    records = {r.address: g.read_review(s.store, r.name).review for r in s.reviews}
    assert {address: (record["product"], record.get("found")) for address, record in records.items()} == {
        "tool/1": ("1-the-tool", {"url": "git@example.test:tool.git"}),
        "tool/2": ("1-the-tool", {"url": "git@example.test:tool.git"}),
        "tool/3": ("1-the-tool", {"url": "git@example.test:tool.git"}),
        "pages/1": ("2-pages", None),
        "pages/2": ("3-docs", None),
    }


@pytest.mark.parametrize(("case", "remotes", "products", "fits"), mc.PRODUCTS, ids=[case[0] for case in mc.PRODUCTS])
def test_a_clones_remotes_fit_a_product_as_the_format_says(coduck, isolated, tmp_path, case, remotes, products, fits):
    sf.seed(isolated, {f"products/{name}.md": sf.product(name, origin=origin) for name, origin in products.items()})
    made = clone(tmp_path, "tool")
    for remote, url in remotes:
        g.git(made.root, "config", f"remote.{remote}.url", url)
    tip = g.review_7(made.root, 1, record_7("tool", "Fit the remote"), f"# Fit the remote{DESCRIBED}", when=T)[-1]
    built(made)
    listed(isolated, made)
    store = sf.state_path(isolated)
    main = sf.main(store)

    result = migrate(coduck, tmp_path)

    if len(fits) == 1:
        ((product, remote, url),) = fits
        assert (result.status, result.out, result.err) == (0, f"{moved('tool/1', 'tool1-fit-the-remote', product)}\n{summary(1, 1, 0, 0)}\n{to_9(1)}\n", "")
        record = g.read_review(store, "tool1-fit-the-remote", of_today(store, "tool1-fit-the-remote")).review
        assert (record["product"], record["found"]) == (product, {"remote": remote, "url": url})
        assert g.read_review(store, "tool1-fit-the-remote").review["found"] == {"url": url}
    else:
        why = NONE_FITS if not fits else two_fit(fits[0][0], fits[1][0])
        assert (result.status, result.out, result.err) == (1, "", f"{no_product('tool/1', why)}\n")
        assert (g.stored(store), sf.main(store), review_refs(made)) == ({}, main, {"refs/coduck/1": tip})


def test_a_review_without_a_product_refuses_before_anything_is_written(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    s.map.write_text("pages-move 2-pages\n")
    before = {repo.name: (review_refs(repo), outside_reviews(repo)) for repo in s.clones}

    result = migrate(coduck, tmp_path, "-m", s.map)

    assert (result.status, result.out, result.err) == (1, "", f"{no_product('pages/2', NONE_FITS)}\n")
    assert (g.stored(s.store), sf.main(s.store), g.refs(s.store)) == ({}, s.main, {sf.MAIN: s.main})
    assert {repo.name: (review_refs(repo), outside_reviews(repo)) for repo in s.clones} == before


def refusal_cases():
    """What phase 1 refuses, each made in the scene: the change to make, and the address the refusal names."""

    def same_letters(tmp_path, isolated, s):
        twin = clone(tmp_path, "To-ol", TOOL)
        g.review_7(twin.root, 1, record_7("To-ol", "Keep the layout in one column"), f"# Keep the layout in one column{DESCRIBED}", when=T)
        listed(isolated, *s.clones, twin)
        return "To-ol/1"

    def name_held(tmp_path, isolated, s):
        other = clone(tmp_path, "other", TOOL)
        (tip,) = g.review_7(other.root, 1, record_7("other", "Another review"), f"# Another review{DESCRIBED}", when=T)
        g.git(s.store, "fetch", "-q", str(other.root), f"refs/coduck/1:{g.review_ref(s.reviews[0].name)}")
        g.git(other.root, "update-ref", "-d", "refs/coduck/1", tip)
        return "tool/1"

    def two_projects(tmp_path, isolated, s):
        sf.hand_commit(s.store, {"projects/4-layout.md": sf.project("Layout", product="1-the-tool"), "projects/5-layout.md": sf.project("Layout again", product="1-the-tool")})
        return "tool/1"

    def epic_without_project(tmp_path, isolated, s):
        pages = s.clones[1]
        loose = next(path for path, branch in g.worktrees(pages.root).items() if branch == "refs/heads/loose")
        g.commit_files(loose, {"loose.epic.md": "# The loose epic\n\n- [Count](count.task.md)\n", "count.task.md": mc.task("state: todo", title="Count")}, "Write an epic")
        return "pages/2"

    def task_unreadable(tmp_path, isolated, s):
        pages = s.clones[1]
        g.commit_files(pages.worktree, {"p/tasks/two.task.md": mc.task("state: todo", "review:", "  number: 3", title="Two")}, "Break a task")
        return "pages/1"

    return {
        "two reviews that get one name": same_letters,
        "a name that a review of the store holds with another opening": name_held,
        "a project name whose words two projects of the store have": two_projects,
        "an epic that names no project on a review that has none": epic_without_project,
        "a task file of an open review's epic that cannot be read": task_unreadable,
    }


@pytest.mark.parametrize("case", list(refusal_cases()))
def test_what_the_plan_refuses_writes_nothing(coduck, isolated, tmp_path, case):
    s = scene(tmp_path, isolated)
    address = refusal_cases()[case](tmp_path, isolated, s)
    clones = [g.Repo(Path(line).parent, Path(line).parent) for line in isolated.repos_file.read_text().split()]
    store_refs = g.refs(s.store)
    before = {str(repo.root): (review_refs(repo), outside_reviews(repo)) for repo in clones}

    result = migrate(coduck, tmp_path, "-m", s.map)

    assert (result.status, result.out) == (1, "")
    assert result.err.startswith("coduck: ") and address in result.err, result.err
    assert g.refs(s.store) == store_refs
    assert {str(repo.root): (review_refs(repo), outside_reviews(repo)) for repo in clones} == before


def test_a_review_in_no_format_it_knows_refuses_before_anything_is_written(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    pages = s.clones[1]
    broken = g.lone_commit(pages.root, "open review 9 by pages-session\n", {"review.json": "{not json\n", "PR.md": "# Broken\n"})
    g.git(pages.root, "update-ref", "refs/coduck/9", broken, "")
    store_refs = g.refs(s.store)
    before = {repo.name: (review_refs(repo), outside_reviews(repo)) for repo in s.clones}

    result = migrate(coduck, tmp_path, "-m", s.map)

    assert (result.status, result.out) == (1, "")
    assert result.err.startswith("coduck: ") and "review 9 of pages" in result.err, result.err
    assert g.refs(s.store) == store_refs
    assert {repo.name: (review_refs(repo), outside_reviews(repo)) for repo in s.clones} == before


def test_project_names_become_projects_with_their_reviews(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    names = {r.address: r.name for r in s.reviews}

    migrate(coduck, tmp_path, "-m", s.map)

    projects = thing_files(s.store, "projects")
    assert sorted(projects) == ["1-layout", "2-old-layout", "3-pages-move"]
    assert {name: header_of(text) for name, text in projects.items()} == {
        "1-layout": {"product": "1-the-tool", "state": "open", "reviews": [names["tool/1"], names["tool/2"]]},
        "2-old-layout": {"product": "1-the-tool", "state": "closed", "reviews": [names["tool/3"]]},
        "3-pages-move": {"product": "2-pages", "state": "open", "reviews": [names["pages/1"]], "issues": ["1-the-epic"]},
    }
    assert {name: body_of(text) for name, text in projects.items()} == {name: f"# {name.split('-', 1)[1]}\n" for name in projects}
    made = {c.message.split("\n")[0]: c for c in sf.log(s.store) if c.message.startswith("create project ")}
    assert sorted(made) == ["create project 1-layout", "create project 2-old-layout", "create project 3-pages-move"]
    for commit in made.values():
        assert (commit.author_name, commit.committer_name) == ("coduck", "coduck")
        assert not any(line.startswith("Role:") for line in g.trailers(s.store, commit.sha))


def test_an_existing_project_with_those_words_is_used(coduck, isolated, tmp_path):
    sf.seed(isolated, PRODUCTS | {"projects/5-layout.md": sf.project("Layout", product="1-the-tool", state="closed", reviews=["9-kept-as-it-was"])})
    store = sf.state_path(isolated)
    tool = clone(tmp_path, "tool", TOOL)
    g.review_7(tool.root, 1, record_7("tool", "Keep the layout in one column", project="layout"), f"# Keep the layout in one column{DESCRIBED}", when=T)
    g.review_7(tool.root, 2, record_7("tool", "Draw the layout again", project="layout", opened=T + DAY), f"# Draw the layout again{DESCRIBED}", when=T + DAY)
    built(tool)
    listed(isolated, tool)
    main = sf.main(store)
    names = ["tool1-keep-the-layout-in-one-column", "tool2-draw-the-layout-again"]

    result = migrate(coduck, tmp_path)

    assert (result.status, result.err) == (0, "")
    assert result.out == "".join(f"{line}\n" for line in [moved("tool/1", names[0], "1-the-tool"), moved("tool/2", names[1], "1-the-tool"), added_to_project("5-layout", names), summary(2, 1, 0, 0), to_9(2)])
    assert sorted(thing_files(store, "projects")) == ["5-layout"]
    assert sf.file_at(store, "projects/5-layout.md") == sf.project("Layout", product="1-the-tool", state="closed", reviews=["9-kept-as-it-was", *names])
    (added,) = g.git(store, "rev-list", f"{main}..{sf.MAIN}").split()
    assert g.commit_info(store, added).message.split("\n")[0] == f"add {', '.join(names)} to reviews of project 5-layout"
    assert sf.changes(store, added) == {"projects/5-layout.md": "M"}


EPIC = "p/e.epic.md"
EPIC_TEXT = "# Move the pages\n\nWhy and how.\n\n- [Gather](tasks/gather.task.md)\n\n  The summary of gathering.\n\n  - [Count](tasks/count.task.md) a task inside the summary\n- [Write](tasks/write.task.md)\n- [Gone](tasks/gone.task.md)\n"
EPIC_TASKS = {
    "p/tasks/gather.task.md": f"{F}\nstate: in progress\nowner: someone\npull-requests:\n  - example/tool#3\n{F}\n\n# Gather\n\nGather [the pages](../pages.md).\n",
    "p/tasks/count.task.md": f"{F}\nstate: complete\n{F}\n\n# Count\n\nCount them.\n",
    "p/tasks/write.task.md": f"{F}\nstate: todo\nwaits-for:\n  - gather.task.md\n  - missing.task.md\n{F}\n\n# Write\n\nAfter [gathering](gather.task.md#end).\n",
}
EPIC_ISSUES = {EPIC: "1-move-the-pages", "p/tasks/gather.task.md": "2-gather", "p/tasks/count.task.md": "3-count", "p/tasks/write.task.md": "4-write"}
ADA, BEN = ("Ada Writer", T - 5 * DAY), ("Ben Writer", T - 4 * DAY)


def commit_as(worktree: Path, files: dict, message: str, author: tuple[str, int]) -> str:
    g.write_files(worktree, files)
    g.git(worktree, "add", *files)
    g.git(worktree, "commit", "-q", "-m", message, env={"GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": "writer@example.invalid", **g.dated(author[1])})
    return g.head(worktree)


def epic_scene(tmp_path: Path, isolated) -> tuple[Path, g.Repo, dict[str, str]]:
    """Clone pages without a remote: the open review pages/1 of project pages-move, whose branch holds an epic of three
    tasks, one inside another's summary, written by two people on two days; and the done review pages/2, whose branch
    holds an epic too."""
    sf.seed(isolated, PRODUCTS)
    pages = clone(tmp_path, "pages")
    first = commit_as(pages.worktree, {EPIC: EPIC_TEXT, "p/tasks/gather.task.md": EPIC_TASKS["p/tasks/gather.task.md"], "p/tasks/count.task.md": EPIC_TASKS["p/tasks/count.task.md"]}, "Write the epic", ADA)
    second = commit_as(pages.worktree, {"p/tasks/write.task.md": EPIC_TASKS["p/tasks/write.task.md"]}, "Write the last task", BEN)
    done = g.branch_worktree(pages, "finished", {"f/old.epic.md": "# An old epic\n\n- [Old](old.task.md)\n", "f/old.task.md": mc.task("state: todo", title="Old")}, "Write an old epic")
    g.review_7(pages.root, 1, record_7("pages", "Move the pages into one folder", project="pages-move", author="pages-session"), f"# Move the pages into one folder{DESCRIBED}", when=T)
    record = record_7("pages", "Finish the old pages", branch="finished", project="pages-move", author="pages-session", opened=T + DAY)
    g.review_7(pages.root, 2, record, f"# Finish the old pages{DESCRIBED}", [done_write(pages, record, T + DAY + 60)], when=T + DAY)
    assert done.exists()
    built(pages)
    listed(isolated, pages)
    mapped = tmp_path / "products.map"
    mapped.write_text(MAP)
    return mapped, pages, {EPIC: first, "p/tasks/gather.task.md": first, "p/tasks/count.task.md": first, "p/tasks/write.task.md": second}


def test_the_epic_and_tasks_of_an_open_review_become_issues(coduck, isolated, tmp_path):
    mapped, _, _ = epic_scene(tmp_path, isolated)
    store = sf.state_path(isolated)

    result = migrate(coduck, tmp_path, "-m", mapped)

    assert (result.status, result.err) == (0, "")
    out = lines(result)
    assert out[:5] == [moved("pages/1", "pages1-move-the-pages-into-one-folder", "2-pages"), *(made_issue(name, path, "pages/1") for path, name in EPIC_ISSUES.items())]
    assert set(out) >= {
        link_listed("1-move-the-pages", "tasks/gone.task.md"),
        link_listed("2-gather", "../pages.md"),
        wait_left_out("4-write", "missing.task.md", EPIC),
        made_project("1-pages-move", "open", ["pages1-move-the-pages-into-one-folder", "pages2-finish-the-old-pages"]),
    }
    assert out[-2:] == [summary(2, 1, 1, 4), to_9(2)]
    issues = thing_files(store, "issues")
    assert sorted(issues) == sorted(EPIC_ISSUES.values())
    assert {name: header_of(text) for name, text in issues.items()} == {
        "1-move-the-pages": {"product": "2-pages", "state": "todo", "children": ["2-gather", "4-write"]},
        "2-gather": {"product": "2-pages", "state": "in progress", "owner": "someone", "pull-requests": ["example/tool#3"], "children": ["3-count"]},
        "3-count": {"product": "2-pages", "state": "complete"},
        "4-write": {"product": "2-pages", "state": "todo", "blocked-by": ["2-gather"]},
    }
    assert {name: body_of(text) for name, text in issues.items()} == {
        "1-move-the-pages": "# Move the pages\n\nWhy and how.\n\n- [Gather](2-gather.md)\n\n  The summary of gathering.\n\n  - [Count](3-count.md) a task inside the summary\n- [Write](4-write.md)\n- [Gone](tasks/gone.task.md)\n",
        "2-gather": "# Gather\n\nGather [the pages](../pages.md).\n",
        "3-count": "# Count\n\nCount them.\n",
        "4-write": "# Write\n\nAfter [gathering](2-gather.md#end).\n",
    }
    assert header_of(sf.file_at(store, "projects/1-pages-move.md"))["issues"] == ["1-move-the-pages"]


def test_issues_brought_in_keep_the_author_and_date_of_their_files(coduck, isolated, tmp_path):
    mapped, pages, added_by = epic_scene(tmp_path, isolated)
    store = sf.state_path(isolated)

    migrate(coduck, tmp_path, "-m", mapped)

    made = {c.message.split("\n")[0]: c for c in sf.log(store) if c.message.startswith("create issue ")}
    assert sorted(made) == sorted(f"create issue {name}" for name in EPIC_ISSUES.values())
    for path, name in EPIC_ISSUES.items():
        commit = made[f"create issue {name}"]
        source = g.commit_info(pages.root, added_by[path])
        assert (commit.author_name, g.author_date(store, commit.sha), commit.committer_name) == (source.author_name, g.author_date(pages.root, source.sha), "coduck"), name
        assert not any(line.startswith("Role:") for line in g.trailers(store, commit.sha)), name
        assert sf.changes(store, commit.sha) == {f"issues/{name}.md": "A"}, name


LIVE_EPIC = "p/review-page.epic.md"
LIVE_TEXT = "# The product on the review page\n\nThe head of a review names its product.\n\n- [Read](tasks/read.task.md)\n- [Draw](tasks/draw.task.md)\n- [Change](tasks/change.task.md)\n- [Test](tasks/test.task.md)\n"
LIVE_TASKS = {f"p/tasks/{task}.task.md": mc.task("state: todo", title=task.capitalize()) for task in ("read", "draw", "change", "test")}
LIVE_ISSUES = {LIVE_EPIC: "1-the-product-on-the-review-page", "p/tasks/read.task.md": "2-read", "p/tasks/draw.task.md": "3-draw", "p/tasks/change.task.md": "4-change", "p/tasks/test.task.md": "5-test"}
LIVE_REVIEW = "pages1-show-the-product-on-the-review-page"
# name, what a commit on the branch after the approval gives the task files, none for no commit, the review's status
# after the move, the epic's state, and the state and pull requests of each task's issue
LIVE = [
    ("the branch as it was approved", None, "approved", "todo", {"2-read": ("todo", []), "3-draw": ("todo", []), "4-change": ("todo", []), "5-test": ("todo", [])}),
    (
        "tasks that moved on after the approval",
        {"p/tasks/read.task.md": mc.task("state: complete", title="Read"), "p/tasks/draw.task.md": mc.task("state: in progress", "pull-requests:", "  - example/coduck#12", title="Draw")},
        "needs-input",
        "todo",
        {"2-read": ("complete", []), "3-draw": ("in progress", ["example/coduck#12"]), "4-change": ("todo", []), "5-test": ("todo", [])},
    ),
    (
        "every task closed after the approval",
        {path: mc.task("state: cancelled" if "test" in path else "state: complete", title=path.split("/")[-1].removesuffix(".task.md").capitalize()) for path in LIVE_TASKS},
        "needs-input",
        "complete",
        {"2-read": ("complete", []), "3-draw": ("complete", []), "4-change": ("complete", []), "5-test": ("cancelled", [])},
    ),
]


@pytest.mark.parametrize(("moved_on", "status", "epic_state", "tasks"), [pytest.param(*case[1:], id=case[0]) for case in LIVE])
def test_an_approved_review_whose_tasks_moved_on_brings_them_in_as_its_head_holds_them(coduck, isolated, tmp_path, server, moved_on, status, epic_state, tasks):
    sf.seed(isolated, PRODUCTS)
    store = sf.state_path(isolated)
    pages = clone(tmp_path, "pages")
    written = commit_as(pages.worktree, {LIVE_EPIC: LIVE_TEXT, **LIVE_TASKS}, "Plan the product on the review page", ADA)
    approve = {"type": "verdict", "author": REVIEWER, "role": "reviewer", "at": iso(T + 60), "verdict": "approve", "summary": "The plan reads well."}
    record = record_7("pages", "Show the product on the review page", project="pages-move", author="pages-session")
    g.review_7(pages.root, 1, record, f"# Show the product on the review page{DESCRIBED}", [g.Write("post", REVIEWER, {"threads/conversation.jsonl": g.jsonl(approve)}, role="reviewer")], when=T)
    approved_head = g.head(pages.worktree)
    if moved_on is not None:
        commit_as(pages.worktree, moved_on, "Move the tasks on", BEN)
    built(pages)
    listed(isolated, pages)
    mapped = tmp_path / "products.map"
    mapped.write_text(MAP)

    result = migrate(coduck, tmp_path, "-m", mapped)

    assert (result.status, result.err) == (0, "")
    assert lines(result) == [
        moved("pages/1", LIVE_REVIEW, "2-pages"),
        *(made_issue(name, path, "pages/1") for path, name in LIVE_ISSUES.items()),
        made_project("1-pages-move", "open", [LIVE_REVIEW]),
        summary(1, 1, 1, 5),
        to_9(1),
    ]
    issues = {name: header_of(text) for name, text in thing_files(store, "issues").items()}
    assert issues[LIVE_ISSUES[LIVE_EPIC]] == {"product": "2-pages", "state": epic_state, "children": ["2-read", "3-draw", "4-change", "5-test"]}
    assert {name: (fields["state"], fields.get("pull-requests", [])) for name, fields in issues.items() if name != LIVE_ISSUES[LIVE_EPIC]} == tasks
    made = {c.message.split("\n")[0]: c for c in sf.log(store) if c.message.startswith("create issue ")}
    assert {name: (made[f"create issue {name}"].author_name, g.author_date(store, made[f"create issue {name}"].sha)) for name in LIVE_ISSUES.values()} == dict.fromkeys(LIVE_ISSUES.values(), (ADA[0], g.author_date(pages.root, written)))
    assert (server.entry(LIVE_REVIEW)["status"], server.review(LIVE_REVIEW)["status"]) == (status, status)
    assert (server.review(LIVE_REVIEW)["head"] == approved_head) == (moved_on is None)


@pytest.mark.parametrize(("case", "text", "rewritten", "kept"), mc.LINKS, ids=[case[0] for case in mc.LINKS])
def test_links_to_tasks_are_rewritten_and_others_listed(coduck, isolated, tmp_path, case, text, rewritten, kept):
    sf.seed(isolated, PRODUCTS)
    pages = clone(tmp_path, "pages")
    g.commit_files(pages.worktree, mc.LINKED | {"p/tasks/one.task.md": f"{F}\nstate: todo\n{F}\n\n# One\n\n{text}"}, "Write the epic")
    g.review_7(pages.root, 1, record_7("pages", "Link the tasks", project="pages-move"), f"# Link the tasks{DESCRIBED}", when=T)
    built(pages)
    listed(isolated, pages)
    mapped = tmp_path / "products.map"
    mapped.write_text(MAP)
    one = mc.LINKED_ISSUES["p/tasks/one.task.md"]

    result = migrate(coduck, tmp_path, "-m", mapped)

    assert result.status == 0, result.err
    assert body_of(sf.file_at(sf.state_path(isolated), f"issues/{one}.md")) == f"# One\n\n{rewritten}"
    assert [line for line in lines(result) if line.startswith(f"issue {one} links to ")] == [link_listed(one, target) for target in kept]


def tree_of(store: Path, name: str) -> list:
    """The children of an issue, each with its own, as the files of main name them."""
    return [(child, tree_of(store, child)) for child in header_of(sf.file_at(store, f"issues/{name}.md")).get("children", [])]


@pytest.mark.parametrize(("case", "path", "text", "items"), mc.EPICS, ids=[case[0] for case in mc.EPICS])
def test_an_epic_gives_its_issue_the_children_of_its_list(coduck, isolated, tmp_path, case, path, text, items):
    sf.seed(isolated, PRODUCTS)
    pages = clone(tmp_path, "pages")
    ids = {task: n for n, (_, task) in enumerate(items, start=2)}
    g.commit_files(pages.worktree, {path: text} | {task: mc.task("state: todo", title=f"Task {n}") for task, n in ids.items()}, "Write the epic")
    project = re.search(r"^project: (\S+)$", text, re.MULTILINE)
    g.review_7(pages.root, 1, record_7("pages", "Read the epic", project=project[1] if project else "pages-move"), f"# Read the epic{DESCRIBED}", when=T)
    built(pages)
    listed(isolated, pages)
    mapped = tmp_path / "products.map"
    mapped.write_text("* 2-pages\n")

    result = migrate(coduck, tmp_path, "-m", mapped)

    assert result.status == 0, result.err
    made = dict(re.findall(r"^made issue (\S+) from (.+) of pages/1$", result.out, re.MULTILINE))
    by_path = {source: name for name, source in made.items()}
    assert {source: name.split("-", 1)[0] for source, name in by_path.items() if source != path} == {task: str(n) for task, n in ids.items()}
    assert by_path[path].split("-", 1)[0] == "1"

    def named(tree: list) -> list:
        return [(by_path[task], named(children)) for task, children in tree]

    assert tree_of(sf.state_path(isolated), by_path[path]) == named(mc.CHILDREN[case])


WRAPPER = """#!{python}
import json
import os
import subprocess
import sys

args = sys.argv[1:]
data = sys.stdin.buffer.read() if "update-ref" in args and {stdin!r} in args else None
here = os.getcwd()
in_store = any({store!r} in arg for arg in args) or os.path.realpath(here) == {store!r}
if "update-ref" in args:
    with open({log!r}, "a") as out:
        out.write(json.dumps({{"args": args, "cwd": here, "store": in_store, "input": None if data is None else data.decode(errors="replace")}}) + "\\n")
fire = in_store and "update-ref" in args and {rival!r} and not os.path.exists({marker!r})
if fire and {before!r}:
    open({marker!r}, "x").close()
    subprocess.run([{python!r}, {rival!r}], check=True)
proc = subprocess.run([{git!r}, *args], input=data)
if fire and not {before!r} and proc.returncode == 0:
    open({marker!r}, "x").close()
    subprocess.run([{python!r}, {rival!r}], check=True)
sys.exit(proc.returncode)
"""


def real_git() -> str:
    return str(next(Path(folder) / "git" for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file()))


@dataclass
class Watched:
    env: dict
    log: Path
    marker: Path

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []


def watched_git(tmp_path: Path, store: Path, rival: str | None = None, before: bool = False) -> Watched:
    """A PATH whose git logs every update-ref with what it read, and runs the rival script once, just before or just
    after the first update-ref of the state repository, with the real git."""
    folder = tmp_path / "watched-bin"
    folder.mkdir()
    log, marker = tmp_path / "update-refs.jsonl", tmp_path / "rival-ran"
    script = None
    if rival is not None:
        script = tmp_path / "rival.py"
        script.write_text(rival)
    wrapper = folder / "git"
    wrapper.write_text(WRAPPER.format(python=sys.executable, stdin=STDIN, store=str(store), log=str(log), rival=None if script is None else str(script), marker=str(marker), before=before, git=real_git()))
    wrapper.chmod(0o755)
    return Watched({"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, log, marker)


def rival_script(*commands: list[str]) -> str:
    """A script that runs the git commands given with the real git, one after another."""
    return "\n".join(["import subprocess", *(f"subprocess.run([{real_git()!r}, *{command!r}], check=True)" for command in commands), ""])


def store_lines(call: dict) -> list[str]:
    return [line for line in re.split(r"[\n\0]", call["input"] or "") if line.split(" ", 1)[0] in ("create", "update", "delete", "verify")]


def test_everything_lands_in_one_transaction(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    git = watched_git(tmp_path, s.store)

    result = migrate(coduck, tmp_path, "-m", s.map, env=git.env)

    assert result.status == 0, result.err
    calls = git.calls()
    (transaction, step) = [call for call in calls if call["store"]]
    assert STDIN in transaction["args"] and STDIN in step["args"]
    written = store_lines(transaction)
    stored = g.stored(s.store)
    today = {name: of_today(s.store, name) for name in stored}
    assert sorted(written) == sorted([*(f"create {g.review_ref(name)} {today[name]}" for name in stored), f"update {sf.MAIN} {sf.main(s.store)} {s.main}"])
    assert calls.index(transaction) == 0
    assert sorted(store_lines(step)) == sorted(f"update {g.review_ref(name)} {tip} {today[name]}" for name, tip in stored.items())
    assert calls.index(step) == len(calls) - 1
    for repo in s.clones:
        own = [call for call in calls if not call["store"] and str(repo.git_dir.resolve()) in json.dumps(call)]
        assert len(own) == 1, repo.name
        assert sorted(store_lines(own[0])) == sorted(f"delete refs/coduck/{r.number} {r.tip}" for r in s.reviews if r.repo == repo)


def test_a_main_that_moved_meanwhile_takes_the_chain_again(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    late = sf.hand_commit(s.store, {"products/4-late.md": sf.product("Late")})
    g.git(s.store, "update-ref", sf.MAIN, s.main, late)
    git = watched_git(tmp_path, s.store, rival_script(["-C", str(s.store), "update-ref", sf.MAIN, late, s.main]), before=True)

    result = migrate(coduck, tmp_path, "-m", s.map, env=git.env)

    assert (result.status, result.out, result.err) == (0, f"{main_output(s)}{to_9(5)}\n", "")
    assert git.marker.exists()
    assert g.is_ancestor(s.store, late, sf.MAIN)
    assert "products/4-late.md" in sf.files_at(s.store)
    assert sorted(g.stored(s.store)) == sorted(r.name for r in s.reviews)
    assert sorted(thing_files(s.store, "issues")) == sorted(mc.LINKED_ISSUES.values())


OTHER_THREAD = """import subprocess

def run(*args, input=None):
    return subprocess.run([{git!r}, "-C", {store!r}, *args], input=input, check=True, capture_output=True, text=True).stdout.strip()

tip = run("rev-parse", {ref!r})
blob = run("hash-object", "-w", {stdin!r}, input={text!r})
inside = [line for line in run("ls-tree", tip + ":threads").split("\\n") if not line.endswith("\\t" + {file!r})]
threads = run("mktree", input="".join(line + "\\n" for line in [*inside, "100644 blob " + blob + "\\t" + {file!r}]))
top = [line for line in run("ls-tree", tip).split("\\n") if not line.endswith("\\tthreads")]
tree = run("mktree", input="".join(line + "\\n" for line in [*top, "040000 tree " + threads + "\\tthreads"]))
run("update-ref", {ref!r}, run("commit-tree", tree, "-p", {parent!r}, "-m", "migrate by coduck"), tip)
"""


def broken_checks(s: Scene) -> dict[str, str]:
    """For each check of F6 that a rival can break from outside, right after the store's transaction, the rival: the
    copy's tip is no longer a child of what was copied, a blob of the copy is not the one copied, or main no longer
    holds what the migration wrote."""
    first = s.reviews[0]
    ref = g.review_ref(first.name)
    other = g.jsonl({"type": "message", "author": REVIEWER, "role": "reviewer", "at": iso(T), "body": "Not what was copied."})
    return {
        "a review's ref points at the commit it was copied from again": rival_script(["-C", str(s.store), "update-ref", ref, first.tip]),
        "a thread's log differs in the copy": OTHER_THREAD.format(git=real_git(), store=str(s.store), ref=ref, stdin=STDIN, text=other, file=f"{THREAD}.jsonl", parent=first.tip),
        "main points where it pointed before": rival_script(["-C", str(s.store), "update-ref", sf.MAIN, s.main]),
    }


@pytest.mark.parametrize("case", ["a review's ref points at the commit it was copied from again", "a thread's log differs in the copy", "main points where it pointed before"])
def test_the_clones_lose_their_refs_only_after_the_checks(coduck, isolated, tmp_path, case):
    s = scene(tmp_path, isolated)
    git = watched_git(tmp_path, s.store, broken_checks(s)[case])
    before = {repo.name: (review_refs(repo), outside_reviews(repo)) for repo in s.clones}

    result = migrate(coduck, tmp_path, "-m", s.map, env=git.env)

    assert git.marker.exists()
    assert result.status == 1
    assert result.err.startswith("coduck: "), result.err
    assert {repo.name: (review_refs(repo), outside_reviews(repo)) for repo in s.clones} == before
    assert [call for call in git.calls() if not call["store"]] == []


def test_a_ref_that_moved_after_the_copy_is_left(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    first = s.reviews[0]
    files = {path: g.git(first.repo.root, "cat-file", "blob", blob) for path, blob in g.tree_files(first.repo.root, first.tip).items()}
    later = {"type": "message", "author": "tool-session", "role": "agent", "at": iso(T + 7 * DAY), "body": "One more push."}
    files["threads/conversation.jsonl"] += g.jsonl(later)
    tree = g.nested_tree(first.repo.root, {path: g.hash_text(first.repo.root, text) for path, text in files.items()})
    moved_on = g.git(first.repo.root, "commit-tree", tree, "-p", first.tip, input="reply by tool-session\n").strip()
    git = watched_git(tmp_path, s.store, rival_script(["-C", str(first.repo.root), "update-ref", "refs/coduck/1", moved_on, first.tip]))

    result = migrate(coduck, tmp_path, "-m", s.map, env=git.env)

    assert git.marker.exists()
    assert result.status == 1
    assert result.err == f"{changed_after_copy('tool/1', first.name)}\n"
    assert result.out == main_output(s)
    assert review_refs(first.repo) == {"refs/coduck/1": moved_on}
    assert review_refs(s.clones[1]) == {}
    assert g.commit_info(s.store, g.review_ref(first.name)).parents == [first.tip]

    again = migrate(coduck, tmp_path, "-m", s.map)

    assert (again.status, again.err) == (1, f"{changed_after_copy('tool/1', first.name)}\n")
    assert review_refs(first.repo) == {"refs/coduck/1": moved_on}


def test_running_twice_does_what_is_left_and_no_more(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    first_run = migrate(coduck, tmp_path, "-m", s.map)
    assert (first_run.status, first_run.out) == (0, f"{main_output(s)}{to_9(5)}\n")
    stored = g.stored(s.store)
    main = sf.main(s.store)
    tool = s.clones[0]
    first = s.reviews[0]
    # As a crash between the store's transaction and the clone's would leave it.
    g.git(tool.root, "update-ref", "refs/coduck/1", first.tip, "")
    late = g.review_7(tool.root, 4, record_7("tool", "Shade the layout", project="layout", opened=T + 8 * DAY), f"# Shade the layout{DESCRIBED}", when=T + 8 * DAY)
    built(tool)

    again = migrate(coduck, tmp_path, "-m", s.map)

    name = "tool4-shade-the-layout"
    assert (again.status, again.err) == (0, "")
    assert again.out == "".join(f"{line}\n" for line in [copied_before("tool/1", first.name), moved("tool/4", name, "1-the-tool"), added_to_project("1-layout", [name]), summary(1, 1, 0, 0), to_9(1)])
    assert g.stored(s.store) == stored | {name: g.commit_of(s.store, g.review_ref(name))}
    assert g.commit_info(s.store, of_today(s.store, name)).parents == [late[-1]]
    assert g.git(s.store, "rev-list", f"{main}..{sf.MAIN}").split() == [sf.main(s.store)]
    assert sf.subjects(s.store)[0] == f"add {name} to reviews of project 1-layout"
    assert review_refs(tool) == {}
    settled = (g.refs(s.store), sf.files_at(s.store))

    third = migrate(coduck, tmp_path, "-m", s.map)

    assert (third.status, third.out, third.err) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n", "")
    assert (g.refs(s.store), sf.files_at(s.store)) == settled


def test_drafts_and_seen_marks_carry_over(coduck, isolated, tmp_path, start_server):
    s = scene(tmp_path, isolated)
    folder = isolated.drafts_dir
    drafts = {path.name: path.read_bytes() for path in folder.iterdir()}

    migrate(coduck, tmp_path, "-m", s.map)

    assert {path.name: path.read_bytes() for path in folder.iterdir()} == drafts
    server = start_server()
    first = s.reviews[0]
    view = server.review(first.name)
    version = server.get(f"/api/reviews/{first.name}/version").expect_ok().json
    assert view["drafts"] == [DRAFT]
    assert (view["opening"], version["opening"]) == (first.opening, first.opening)
    assert [(r.name, server.review(r.name)["drafts"]) for r in s.reviews[1:]] == [(r.name, []) for r in s.reviews[1:]]


def test_nothing_of_a_clone_but_its_review_refs_changes(coduck, isolated, tmp_path):
    s = scene(tmp_path, isolated)
    before = {repo.name: outside_reviews(repo) for repo in s.clones}

    result = migrate(coduck, tmp_path, "-m", s.map)

    assert result.status == 0, result.err
    assert {repo.name: outside_reviews(repo) for repo in s.clones} == before
    assert [review_refs(repo) for repo in s.clones] == [{}, {}]


OLDER = [pytest.param(form, False, id=f"format {form}") for form in range(1, 7)] + [pytest.param(5, True, id="format 5 under the former ref")]


@pytest.mark.parametrize(("form", "former"), OLDER)
def test_a_review_of_an_older_format_goes_through_every_step(coduck, isolated, tmp_path, form, former):
    sf.seed(isolated, PRODUCTS)
    store = sf.state_path(isolated)
    tool = clone(tmp_path, "tool", TOOL)
    # A thread and its answer alone, which every format holds: notes came with format 3 and run specifications with 5.
    g.review_7(tool.root, 1, record_7("tool", "Keep the layout in one column"), f"# Keep the layout in one column{DESCRIBED}", tool_1_writes(tool, T)[:2], when=T)
    old = g.as_kept_before(tool.root, 1, form) if former else g.AS_FORMAT[form](tool.root, 1)
    built(tool)
    listed(isolated, tool)
    name = "tool1-keep-the-layout-in-one-column"

    result = migrate(coduck, tmp_path)

    assert result.status == 0, result.err
    assert lines(result)[-3:] == [moved("tool/1", name, "1-the-tool"), summary(1, 1, 0, 0), to_9(1)]
    chain = g.history(store, g.review_ref(name))
    steps = chain[: chain.index(old)][::-1]
    assert [g.read_review(store, name, sha).review["format"] for sha in steps] == list(range(form + 1, 10))
    assert [g.commit_info(store, sha).message.split("\n")[0] for sha in steps] == ["migrate by coduck"] * len(steps)
    assert [problem for sha in steps for problem in commit_problems(store, f"{name} at {sha}", sha)] == []
    assert review_refs(tool) == {}


def test_a_restored_bundle_of_before_moves_in_with_migrate_in_its_clone(coduck, isolated, tmp_path):
    sf.seed(isolated, PRODUCTS)
    store = sf.state_path(isolated)
    docs = clone(tmp_path, "docs", DOCS)
    listed_one = clone(tmp_path, "tool", TOOL)
    tip = g.review_7(docs.root, 1, record_7("docs", "Write the docs again"), f"# Write the docs again{DESCRIBED}", when=T)[-1]
    bundle = tmp_path / "docs.bundle"
    g.git(docs.root, "bundle", "create", str(bundle), "refs/coduck/1")
    g.git(docs.root, "update-ref", "-d", "refs/coduck/1", tip)
    g.fetch_bundle(docs.root, bundle)
    built(docs)
    listed(isolated, listed_one)

    elsewhere = migrate(coduck, tmp_path)

    assert (elsewhere.status, elsewhere.out, elsewhere.err) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n", "")
    assert review_refs(docs) == {"refs/coduck/1": tip}

    here = migrate(coduck, docs.worktree)

    assert (here.status, here.err) == (0, "")
    assert lines(here) == [moved("docs/1", "docs1-write-the-docs-again", "3-docs"), summary(1, 1, 0, 0), to_9(1)]
    assert g.commit_info(store, of_today(store, "docs1-write-the-docs-again")).parents == [tip]
    assert review_refs(docs) == {}


@pytest.mark.parametrize(("case", "text", "outcome"), mc.MAPS, ids=[case[0] for case in mc.MAPS])
def test_a_map_gives_products_or_is_refused_by_line(coduck, isolated, tmp_path, case, text, outcome):
    sf.seed(isolated, {f"products/{name}.md": sf.product(name) for name in mc.MAP_PRODUCTS})
    store = sf.state_path(isolated)
    main = sf.main(store)
    pages = clone(tmp_path, "pages")
    keys = list(outcome) if isinstance(outcome, dict) else ["split-view"]
    for number, key in enumerate(keys, start=1):
        g.review_7(pages.root, number, record_7("pages", f"Review {number}", project=None if key == "*" else key, opened=T + number), f"# Review {number}{DESCRIBED}", when=T + number)
    built(pages)
    listed(isolated, pages)
    (tmp_path / mc.MAP_FILE).write_text(text)

    result = migrate(coduck, tmp_path, "-m", mc.MAP_FILE)

    if isinstance(outcome, dict):
        assert result.status == 0, result.err
        assert {key: g.read_review(store, f"pages{n}-review-{n}").review["product"] for n, key in enumerate(keys, start=1)} == outcome
    else:
        assert (result.status, result.out, result.err) == (1, "", f"coduck: {outcome}\n")
        assert (g.stored(store), sf.main(store), sorted(review_refs(pages))) == ({}, main, ["refs/coduck/1"])
