"""Rule 124: the page of a review from 1.0.0, as the mockup draws it. Its first line holds the state, from 1.5.0 the
mark of how the code here stands to the recorded head after it (rule 460), the title, the id, Scratch and Direct and
Post all, and stays while the body scrolls, and from 1.4.0 so does the tab row under it, with the tabs and the steps
(rule 310); the facts under the two hold the product with Change and a help that says how it was found, the author,
the counts, the branch into its base, the name with its copy control and its help, and the line that says when no
clone of this machine holds the branch or the review's recorded head (rule 465); from 1.3.0 the labels with Add
label stand in the column of Overview, in its order of rule 235: Notes, Your review, Labels, Part of, Files changed,
Open threads, Commits. The column's Part of adds the review to issues and projects and takes it out, writing their
files, and shows a project reached through an issue without a cross; there are two tabs. A change of product or
labels is an event of the conversation and ends no approval. Each control writes once per activation, keeps an open
menu and what is typed through a redraw, says when its write fails and keeps what was typed, and a read answered late
never replaces a newer one. From 1.7.0 the first line holds no id; the facts are two lines, where the review belongs,
its product first, and where it lands with who opened it and its commits, the counts of files, threads and drafts
standing on the tab and in the column; and About this review stands in Part of's place in the column, with Part of,
the code here, Change base, Change the product for a review named before 1.5.0, and Copy name. Driven through the
data-cd hooks."""

import re

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

ON = re.compile(rp.ON)
ISSUE = "3-show-the-product"
OTHER_ISSUE = "4-keep-the-labels"
PROJECT = "2-the-review-page"
LIST_PROJECT = "5-the-reviews-list"
HOLDERS = {
    f"issues/{ISSUE}.md": sf.issue("Show the product of a review", state="todo"),
    f"issues/{OTHER_ISSUE}.md": sf.issue("Keep the labels of a review", state="todo"),
    f"projects/{PROJECT}.md": sf.project("The review page", issues=[OTHER_ISSUE]),
    f"projects/{LIST_PROJECT}.md": sf.project("The reviews list"),
}
FIRST_LINE = ("review-state", "top-title", "mode", "post-all")


def post_all_says(n: int) -> re.Pattern:
    return re.compile(rf"^\s*Post all\s*{n}\s*$")


def test_the_head_shows_state_title_id_mode_and_post_all(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("doc.md", "new", (21, 21), g.head(repo.worktree)), body="Say which status.")
    first, facts, state = rp.head(tab), rp.facts(tab), rp.state_pill(tab)

    tab.goto(rp.address(server, name))

    expect(first).to_have_attribute("data-name", name)
    expect(state).to_have_attribute("data-state", "needs-input")
    expect(state).to_have_text("Needs input")
    expect(first.locator(cd("top-title"))).to_have_text(g.TITLE)
    expect(first.locator(cd("num"))).to_have_count(0)
    expect(first.locator(cd("mode")).locator("[data-mode=scratch]")).to_have_class(ON)
    expect(first.locator(cd("mode")).locator("[data-mode=direct]")).not_to_have_class(ON)
    expect(first.locator(cd("post-all"))).to_have_text(post_all_says(1))
    boxes = [rp.box(first.locator(cd(hook))) for hook in FIRST_LINE]
    assert [b["x"] for b in boxes] == sorted(b["x"] for b in boxes)
    assert max(b["y"] for b in boxes) < min(b["y"] + b["height"] for b in boxes)
    expect(facts).to_contain_text("1 commit")
    for words in ("files changed", "open thread", "draft"):
        expect(facts).not_to_contain_text(words)
    expect(rp.tab_button(tab, "files").locator(".cnt")).to_have_text("3")
    expect(tab.locator('[data-sec="threads"]')).to_contain_text("0 open")
    author = facts.locator(cd("review-author"))
    expect(author).to_contain_text(f"{rp.AGENT}")
    expect(author).to_contain_text("opened this review")
    expect(author.locator('[title="Agent"]')).to_have_count(1)
    expect(author.locator("time")).to_have_count(1)
    branch = facts.locator(cd("review-branch"))
    expect(branch).to_contain_text(re.compile(r"feature\s*into\s*main"))
    expect(facts.locator(cd("change-base"))).to_have_count(0)
    about = tab.locator(cd("review-about"))
    expect(about.locator(cd("change-base"))).to_have_count(1)
    expect(facts.locator(cd("review-name"))).to_have_count(0)
    expect(about.locator(cd("name-copy"))).to_have_attribute("title", name)
    expect(facts.locator(cd("clone-missing"))).to_have_count(0)

    server.post_all(name, "approve").expect_ok()

    expect(state).to_have_attribute("data-state", "approved")
    expect(state).to_have_text("Approved")
    expect(first.locator(cd("post-all"))).to_have_text(post_all_says(0))
    expect(tab.locator('[data-sec="threads"]')).to_contain_text("1 open")
    expect(facts).not_to_contain_text("draft")

    server.done(name).expect_ok()

    expect(state).to_have_attribute("data-state", "done")
    expect(state).to_have_text("Done")
    expect(facts).to_contain_text(re.compile(r"\bdone\b"))


def test_the_product_pill_changes_with_change(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    # Named before 1.5.0, so that the review changes its product as every review of before does, rule 345.
    name = g.named_before(rp.store(isolated), rp.opened(coduck, repo.worktree, note))
    server.post_all(name, "approve", "Fine as it is.").expect_ok()
    shown, picker = rp.product(tab), pf.menu(tab, "product")
    # From 1.7.0 Change the product and its question mark stand in About this review, the question mark without the
    # clone, which Code here names.
    change = tab.locator(cd("review-about")).locator(cd("about-product"))
    pill = shown.locator(cd("product-pill"))
    tab.goto(rp.address(server, name))
    expect(pill).to_have_text("CoDuck")
    expect(pill).to_have_attribute("href", f"/products/{rp.PRODUCT}")
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "approved")
    found = rp.help_of(tab, change)
    for words in ("origin", g.ORIGIN):
        expect(found).to_contain_text(words)
    expect(found).not_to_contain_text(rp.clone_of(repo))
    tab.keyboard.press("Escape")
    expect(tab.locator(cd("review-about")).locator(cd("code-path"))).to_have_attribute("title", rp.clone_of(repo))
    before, main_before = rp.tip(isolated, name), sf.main(rp.store(isolated))

    change.locator(cd("product-change")).click()

    expect(picker).to_be_visible()
    pf.expect_attrs(picker.locator(cd("ck-choice")), "data-value", [rp.PRODUCT, rp.SERVER_PRODUCT])
    expect(pf.choice(picker, rp.PRODUCT)).to_have_attribute("aria-checked", "true")
    expect(pf.choice(picker, rp.SERVER_PRODUCT)).to_contain_text("CoDuck's server")

    pf.choice(picker, rp.SERVER_PRODUCT).click()

    expect(pill).to_have_text("CoDuck's server")
    expect(pill).to_have_attribute("href", f"/products/{rp.SERVER_PRODUCT}")
    rp.pumped(tab, lambda: rp.kept(isolated, name).review["product"] == rp.SERVER_PRODUCT, what="the record naming the new product")
    assert g.commit_info(rp.store(isolated), g.review_ref(name)).parents == [before]
    assert rp.subject(isolated, name) == f"product by {rp.REVIEWER}"
    assert rp.events_of(isolated, name, "product") == [{"type": "product", "author": rp.REVIEWER, "role": "reviewer", "from": rp.PRODUCT, "to": rp.SERVER_PRODUCT}]
    assert sf.main(rp.store(isolated)) == main_before
    event = rp.conversation(tab).locator(cd("product-event"))
    expect(event).to_have_count(1)
    expect(event).to_contain_text(rp.REVIEWER)
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "approved")
    assert server.entry(name)["status"] == "approved"
    changed = rp.help_of(tab, change)
    expect(changed).to_contain_text(re.compile("changed", re.IGNORECASE))
    expect(changed).not_to_contain_text(rp.clone_of(repo))


def test_a_product_that_is_gone_shows_no_such_product_and_can_be_changed(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated)
    # Named before 1.5.0, so that the review changes its product as every review of before does, rule 345.
    name = g.named_before(rp.store(isolated), rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-p", rp.SERVER_PRODUCT))
    state.commit({f"products/{rp.SERVER_PRODUCT}.md": None})
    shown = rp.product(tab)

    tab.goto(rp.address(server, name))

    # From 1.7.0 the head reads "under no product", no link, and Change the product stands in About this review.
    expect(shown).to_have_text("under no product")
    expect(shown.locator(cd("product-pill"))).to_have_count(0)
    expect(shown.locator("a")).to_have_count(0)

    tab.locator(cd("review-about")).locator(cd("product-change")).click()
    pf.choice(pf.menu(tab, "product"), rp.PRODUCT).click()

    expect(shown.locator(cd("product-pill"))).to_have_text("CoDuck")
    rp.pumped(tab, lambda: rp.kept(isolated, name).review["product"] == rp.PRODUCT, what="the record naming the product")
    assert rp.events_of(isolated, name, "product") == [{"type": "product", "author": rp.REVIEWER, "role": "reviewer", "from": rp.SERVER_PRODUCT, "to": rp.PRODUCT}]


def test_labels_added_and_removed(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note)
    server.post_all(name, "approve").expect_ok()
    shown, picker = rp.labels(tab), pf.menu(tab, "label")
    find = picker.locator(cd("ck-find"))
    tab.goto(rp.address(server, name))
    expect(shown.locator(cd("label-add"))).to_be_visible()
    expect(shown.locator(cd("label"))).to_have_count(0)

    shown.locator(cd("label-add")).click()

    expect(picker).to_be_visible()
    expect(find).to_be_focused()
    pf.expect_attrs(picker.locator(cd("ck-choice")), "data-value", ["core", "page", "docs"])

    pf.choice(picker, "page").click()

    expect(rp.label(tab, "page")).to_be_visible()
    expect(rp.label(tab, "page")).not_to_have_attribute("data-stray", "1")
    rp.pumped(tab, lambda: rp.labels_of(isolated, name) == ["page"], what="the record holding page")

    shown.locator(cd("label-add")).click()
    pf.expect_attrs(picker.locator(cd("ck-choice")), "data-value", ["core", "docs"])
    find.fill("slow page")

    expect(picker.locator(cd("ck-new"))).to_have_text("A new label slow page")

    tab.keyboard.press("Enter")

    expect(rp.label(tab, "slow page")).to_have_attribute("data-stray", "1")
    rp.pumped(tab, lambda: rp.labels_of(isolated, name) == ["page", "slow page"], what="the record holding the new label")

    rp.label(tab, "page").locator(cd("label-remove")).click()

    expect(rp.label(tab, "page")).to_have_count(0)
    expect(rp.label(tab, "slow page")).to_be_visible()
    rp.pumped(tab, lambda: rp.labels_of(isolated, name) == ["slow page"], what="the record without page")
    assert rp.events_of(isolated, name, "labels") == [
        {"type": "labels", "author": rp.REVIEWER, "role": "reviewer", "added": ["page"]},
        {"type": "labels", "author": rp.REVIEWER, "role": "reviewer", "added": ["slow page"]},
        {"type": "labels", "author": rp.REVIEWER, "role": "reviewer", "removed": ["page"]},
    ]
    assert [g.commit_info(rp.store(isolated), sha).message.split("\n")[0] for sha in g.history(rp.store(isolated), g.review_ref(name))[:3]] == [f"labels by {rp.REVIEWER}"] * 3
    expect(rp.conversation(tab).locator(cd("labels-event"))).to_have_count(3)
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "approved")
    assert server.entry(name)["status"] == "approved"


def test_a_label_the_product_does_not_offer_is_kept_and_marked(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    # Named before 1.5.0, so that the review changes its product as every review of before does, rule 345.
    name = g.named_before(rp.store(isolated), rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page", "-l", "flaky"))
    tab.goto(rp.address(server, name))
    expect(rp.label(tab, "page")).not_to_have_attribute("data-stray", "1")
    expect(rp.label(tab, "flaky")).to_have_attribute("data-stray", "1")

    tab.locator(cd("review-about")).locator(cd("product-change")).click()
    pf.choice(pf.menu(tab, "product"), rp.SERVER_PRODUCT).click()

    expect(rp.product(tab).locator(cd("product-pill"))).to_have_text("CoDuck's server")
    expect(rp.label(tab, "page")).to_have_attribute("data-stray", "1")
    expect(rp.label(tab, "flaky")).to_have_attribute("data-stray", "1")
    rp.pumped(tab, lambda: rp.kept(isolated, name).review["product"] == rp.SERVER_PRODUCT, what="the record naming the new product")
    assert rp.labels_of(isolated, name) == ["page", "flaky"]

    rp.labels(tab).locator(cd("label-add")).click()

    pf.expect_attrs(pf.menu(tab, "label").locator(cd("ck-choice")), "data-value", ["server"])


def test_the_name_copies(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    tab.context.grant_permissions(["clipboard-read", "clipboard-write"])
    # From 1.7.0 the name is Copy name in About this review, the name in its tooltip.
    shown = tab.locator(cd("review-about")).locator(cd("about-name"))
    tab.goto(rp.address(server, name))
    expect(shown.locator(cd("name-copy"))).to_have_attribute("title", name)

    shown.locator(cd("name-copy")).click()

    rp.copied(tab, name)
    told = rp.help_of(tab, shown)
    expect(told).to_contain_text("never changes")
    expect(told).not_to_contain_text("Made from")


def test_the_name_of_a_review_made_from_one_of_before_says_where_it_was_made_from(repo, coduck, note, server, isolated, tab):
    name = rp.opened(coduck, repo.worktree, note)
    g.rewrite_review(rp.store(isolated), name, rp.kept(isolated, name).review | {"formerly": "example-tool/4"}, message="migrate\n")
    shown = tab.locator(cd("review-about")).locator(cd("about-name"))

    tab.goto(rp.address(server, name))

    expect(shown.locator(cd("name-copy"))).to_have_attribute("title", name)
    told = rp.help_of(tab, shown)
    expect(told).to_contain_text("never changes")
    expect(told).to_contain_text("Made from the review example-tool/4")


def test_part_of_adds_and_removes_issues_and_projects(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated, HOLDERS)
    name = rp.opened(coduck, repo.worktree, note)
    part = rp.part_of(tab)
    review_before, main_before = rp.tip(isolated, name), rp.main_of(state)
    tab.goto(rp.address(server, name))
    expect(part).to_contain_text("Part of")
    expect(part.locator(cd("holder"))).to_have_count(0)
    expect(rp.help_of(tab, part)).to_contain_text("Read from the issues and projects that name this review")
    tab.keyboard.press("Escape")

    part.locator(cd("hold-issue")).click()

    picker = pf.menu(tab, "issue")
    rp.pumped(tab, lambda: {ISSUE, OTHER_ISSUE} <= set(rp.values(picker)), what="the issues to choose from")

    rp.pick(tab, "issue", ISSUE)

    expect(rp.holder(tab, "issue", ISSUE).locator(cd("issue-ref", name=ISSUE))).to_be_visible()
    expect(rp.holder(tab, "issue", ISSUE).locator(cd("unhold", kind="issue", name=ISSUE))).to_have_count(1)
    rp.pumped(tab, lambda: pf.file_at(state, f"issues/{ISSUE}.md") == sf.issue("Show the product of a review", state="todo", reviews=[name]), what="the issue naming the review")

    part.locator(cd("hold-project")).click()
    rp.pick(tab, "project", LIST_PROJECT)

    expect(rp.holder(tab, "project", LIST_PROJECT).locator(cd("project-ref", name=LIST_PROJECT))).to_be_visible()
    rp.pumped(tab, lambda: pf.file_at(state, f"projects/{LIST_PROJECT}.md") == sf.project("The reviews list", reviews=[name]), what="the project naming the review")

    part.locator(cd("hold-issue")).click()

    picker = pf.menu(tab, "issue")
    rp.pumped(tab, lambda: OTHER_ISSUE in rp.values(picker), what="the issue left to choose")
    assert ISSUE not in rp.values(picker)

    tab.keyboard.press("Escape")
    part.locator(cd("hold-project")).click()

    picker = pf.menu(tab, "project")
    rp.pumped(tab, lambda: PROJECT in rp.values(picker), what="the project left to choose")
    assert LIST_PROJECT not in rp.values(picker)

    tab.keyboard.press("Escape")
    rp.holder(tab, "issue", ISSUE).locator(cd("unhold")).click()

    expect(rp.holder(tab, "issue", ISSUE)).to_have_count(0)
    rp.pumped(tab, lambda: name not in pf.file_at(state, f"issues/{ISSUE}.md"), what="the issue no longer naming the review")

    rp.holder(tab, "project", LIST_PROJECT).locator(cd("unhold")).click()

    expect(part.locator(cd("holder"))).to_have_count(0)
    rp.pumped(tab, lambda: name not in pf.file_at(state, f"projects/{LIST_PROJECT}.md"), what="the project no longer naming the review")
    assert pf.subjects_since(state, main_before) == [
        f"remove {name} from reviews of project {LIST_PROJECT}",
        f"remove {name} from reviews of issue {ISSUE}",
        f"add {name} to reviews of project {LIST_PROJECT}",
        f"add {name} to reviews of issue {ISSUE}",
    ]
    assert rp.tip(isolated, name) == review_before


def test_a_project_reached_only_through_an_issue_shows_without_a_cross(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated, HOLDERS)
    name = rp.opened(coduck, repo.worktree, note)
    coduck.ok(repo.worktree, "issue", "add", OTHER_ISSUE, "reviews", name)
    through = rp.holder(tab, "project", PROJECT)

    tab.goto(rp.address(server, name))

    expect(rp.holder(tab, "issue", OTHER_ISSUE).locator(cd("unhold"))).to_have_count(1)
    expect(through).to_have_attribute("data-through", OTHER_ISSUE)
    expect(through.locator(cd("project-ref", name=PROJECT))).to_be_visible()
    expect(through).to_contain_text("through")
    expect(through.locator(cd("unhold"))).to_have_count(0)

    state.commit({f"projects/{PROJECT}.md": sf.project("The review page", issues=[OTHER_ISSUE], reviews=[name])})

    expect(through.locator(cd("unhold", kind="project", name=PROJECT))).to_have_count(1)
    expect(through).to_have_count(1)
    expect(through).not_to_have_attribute("data-through", OTHER_ISSUE)


def test_a_missing_clone_says_so(repo, coduck, note, server, isolated, tab, tmp_path):
    name = rp.opened(coduck, repo.worktree, note)
    rp.move_away(repo, tmp_path)
    missing, facts = rp.facts(tab).locator(cd("clone-missing")), rp.facts(tab)

    tab.goto(rp.address(server, name))

    expect(missing).to_contain_text(f"No clone of this machine holds the branch {g.BRANCH} or the review's recorded head, so the review shows no changes.")
    expect(missing).to_contain_text("coduck product register")
    expect(facts).to_contain_text("0 commits")
    expect(rp.tab_button(tab, "files").locator(".cnt")).to_have_text("0")
    expect(rp.state_pill(tab)).to_have_attribute("data-state", "needs-input")

    rp.tab_button(tab, "files").click()

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(tab.locator(cd("file"))).to_have_count(0)

    rp.tab_button(tab, "overview").click()
    rp.direct(tab)
    composer = rp.conversation(tab).locator(cd("composer")).last
    composer.locator("textarea").fill("Where did the checkout go?")
    composer.locator(cd("composer-submit")).click()

    expect(rp.conversation(tab)).to_contain_text("Where did the checkout go?")
    rp.pumped(tab, lambda: "Where did the checkout go?" in rp.kept(isolated, name).messages("conversation"), what="the message in the review")


def test_there_are_two_tabs(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    overview, files = rp.tab_button(tab, "overview"), rp.tab_button(tab, "files")

    tab.goto(rp.address(server, name))

    pf.expect_attrs(tab.locator(cd("tab")), "data-tab", ["overview", "files"])
    expect(overview).to_have_class(ON)
    expect(overview).to_contain_text("Overview")
    expect(files).to_contain_text("Files changed")
    expect(files.locator(".cnt")).to_have_text("3")
    expect(rp.part_of(tab)).to_be_visible()
    assert rp.box(rp.head(tab))["y"] < rp.box(overview)["y"]

    files.click()

    expect(files).to_have_class(ON)
    expect(overview).not_to_have_class(ON)
    pf.expect_attrs(tab.locator(cd("file")), "data-path", ["calc.py", "doc.md", "notes.txt"])
    expect(rp.part_of(tab)).to_be_hidden()
    expect(rp.head(tab).locator(cd("top-title"))).to_be_visible()


def test_the_first_line_stays_while_the_body_scrolls(repo, coduck, note, server, tab):
    long = g.DESCRIPTION + "".join(f"\nParagraph {n} of a description long enough to scroll the page.\n" for n in range(1, 81))
    worktree = g.branch_worktree(repo, "long", {"long.txt": rp.numbered(400)}, "Add a long file")
    name = rp.opened(coduck, worktree, note, long)
    title, shown = rp.head(tab).locator(cd("top-title")), rp.product(tab)
    tab.goto(rp.address(server, name))
    expect(title).to_be_visible()
    expect(shown).to_be_in_viewport()
    line_at, facts_at = rp.box(title)["y"], rp.box(shown)["y"]

    tab.mouse.move(500, 700)
    tab.mouse.wheel(0, 2000)

    pf.until(lambda: rp.box(shown)["y"] < facts_at - 300, what="the facts scrolling up with the body")
    assert rp.box(title)["y"] == pytest.approx(line_at, abs=1)
    for hook in FIRST_LINE:
        expect(rp.head(tab).locator(cd(hook))).to_be_in_viewport()

    rp.tab_button(tab, "files").click()
    first_line = rp.card(tab, "long.txt").locator('[data-cd=line][data-side=new][data-line="1"]')
    expect(first_line).to_be_visible()
    first_line.scroll_into_view_if_needed()
    at = rp.box(first_line)["y"]
    assert rp.box(title)["y"] == pytest.approx(line_at, abs=1)
    first_line.hover()
    tab.mouse.wheel(0, 3000)

    pf.until(lambda: rp.box(first_line)["y"] < at - 1000, what="the card scrolling up")
    assert rp.box(title)["y"] == pytest.approx(line_at, abs=1)
    expect(title).to_be_in_viewport()
    expect(rp.head(tab).locator(cd("post-all"))).to_be_in_viewport()


# ==== one activation at a time, redraws, failures and late reads


def test_a_double_click_on_a_choice_of_change_writes_once(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    # Named before 1.5.0, so that the review changes its product as every review of before does, rule 345.
    name = g.named_before(rp.store(isolated), rp.opened(coduck, repo.worktree, note))
    tab.goto(rp.address(server, name))
    expect(rp.product(tab).locator(cd("product-pill"))).to_have_text("CoDuck")
    held = rp.held(tab, "PUT", f"/api/reviews/{name}/product")

    tab.locator(cd("review-about")).locator(cd("product-change")).click()
    pf.choice(pf.menu(tab, "product"), rp.SERVER_PRODUCT).dblclick()
    rp.pumped(tab, lambda: held.seen >= 1, what="the change sent")
    held.release()

    expect(rp.product(tab).locator(cd("product-pill"))).to_have_text("CoDuck's server")
    rp.pumped(tab, lambda: rp.kept(isolated, name).review["product"] == rp.SERVER_PRODUCT, what="the record naming the new product")
    assert held.seen == 1
    assert len(rp.events_of(isolated, name, "product")) == 1


def test_a_double_click_on_a_labels_cross_writes_once(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page", "-l", "docs")
    tab.goto(rp.address(server, name))
    expect(rp.label(tab, "page")).to_be_visible()
    held = rp.held(tab, "POST", f"/api/reviews/{name}/labels")
    sent = rp.writes(tab)

    rp.label(tab, "page").locator(cd("label-remove")).dblclick()
    rp.pumped(tab, lambda: held.seen >= 1, what="the removal sent")
    held.release()

    expect(rp.label(tab, "page")).to_have_count(0)
    expect(rp.label(tab, "docs")).to_be_visible()
    rp.pumped(tab, lambda: rp.labels_of(isolated, name) == ["docs"], what="the record without page")
    assert (held.seen, sent) == (1, [("POST", f"/api/reviews/{name}/labels")])
    assert rp.events_of(isolated, name, "labels") == [{"type": "labels", "author": rp.REVIEWER, "role": "reviewer", "removed": ["page"]}]


def test_a_double_click_on_add_to_a_project_writes_once(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated, HOLDERS)
    name = rp.opened(coduck, repo.worktree, note)
    before = rp.main_of(state)
    tab.goto(rp.address(server, name))
    expect(rp.part_of(tab).locator(cd("hold-project"))).to_be_visible()
    held = rp.held(tab, "POST", f"/api/projects/{LIST_PROJECT}/reviews", "/api/changes")

    rp.part_of(tab).locator(cd("hold-project")).click()
    picker = pf.menu(tab, "project")
    picker.locator(cd("ck-find")).fill(LIST_PROJECT)
    pf.choice(picker, LIST_PROJECT).dblclick()
    rp.pumped(tab, lambda: held.seen >= 1, what="the addition sent")
    held.release()

    expect(rp.holder(tab, "project", LIST_PROJECT)).to_be_visible()
    rp.pumped(tab, lambda: rp.main_of(state) != before, what="a commit on main")
    assert held.seen == 1
    assert pf.subjects_since(state, before) == [f"add {name} to reviews of project {LIST_PROJECT}"]
    assert pf.file_at(state, f"projects/{LIST_PROJECT}.md") == sf.project("The reviews list", reviews=[name])


def test_a_redraw_keeps_an_open_menu_its_words_and_the_focus(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, HOLDERS)
    name = rp.opened(coduck, repo.worktree, note)
    picker = pf.menu(tab, "label")
    find = picker.locator(cd("ck-find"))
    tab.goto(rp.address(server, name))
    expect(rp.part_of(tab)).to_be_visible()
    rp.labels(tab).locator(cd("label-add")).click()
    find.fill("slo")

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A reply that redraws the review."))

    expect(rp.conversation(tab)).to_contain_text("A reply that redraws the review.")
    expect(picker).to_be_visible()
    expect(find).to_be_focused()
    expect(find).to_have_value("slo")

    coduck.ok(repo.worktree, "issue", "add", ISSUE, "reviews", name)

    expect(rp.holder(tab, "issue", ISSUE)).to_be_visible()
    expect(picker).to_be_visible()
    expect(find).to_be_focused()
    expect(find).to_have_value("slo")

    tab.keyboard.type("w")

    expect(find).to_have_value("slow")
    expect(picker.locator(cd("ck-new"))).to_have_text("A new label slow")


def test_a_failed_write_says_so_and_keeps_what_was_typed(repo, coduck, note, server, isolated, tab):
    state = rp.seeded(isolated, HOLDERS)
    name = rp.opened(coduck, repo.worktree, note)
    picker = pf.menu(tab, "label")
    find = picker.locator(cd("ck-find"))
    before, main_before = rp.tip(isolated, name), rp.main_of(state)
    tab.goto(rp.address(server, name))
    expect(rp.labels(tab).locator(cd("label-add"))).to_be_visible()
    refused = rp.failed(tab, "POST", f"/api/reviews/{name}/labels", error="the review could not be written")

    rp.labels(tab).locator(cd("label-add")).click()
    find.fill("slow page")
    tab.keyboard.press("Enter")

    expect(rp.say(tab, "the review could not be written")).to_be_visible()
    expect(picker).to_be_visible()
    expect(find).to_have_value("slow page")
    expect(rp.label(tab, "slow page")).to_have_count(0)
    assert len(refused) == 1
    assert rp.tip(isolated, name) == before

    find.focus()
    tab.keyboard.press("Enter")

    expect(rp.label(tab, "slow page")).to_be_visible()
    rp.pumped(tab, lambda: rp.labels_of(isolated, name) == ["slow page"], what="the label written at the second try")

    tab.keyboard.press("Escape")
    refused = rp.failed(tab, "POST", f"/api/issues/{ISSUE}/reviews", "/api/changes", error="the state repository could not be written")
    rp.part_of(tab).locator(cd("hold-issue")).click()
    rp.pick(tab, "issue", ISSUE)

    expect(rp.say(tab, "the state repository could not be written")).to_be_visible()
    expect(rp.holder(tab, "issue", ISSUE)).to_have_count(0)
    assert len(refused) == 1
    assert rp.main_of(state) == main_before


def test_a_late_read_never_replaces_a_newer_one(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note)
    tab.goto(rp.address(server, name))
    expect(rp.labels(tab).locator(cd("label-add"))).to_be_visible()
    rp.watch_drawn(tab, f"{cd('review-labels')} {cd('label')}", "label")
    late = pf.late(tab, lambda method, url: method == "GET" and url.split("?", 1)[0].endswith(f"/api/reviews/{name}"), count=1)

    coduck.ok(repo.worktree, "review", "add", "labels", "page")
    rp.pumped(tab, lambda: len(late.held) == 1, timeout=15, what="the read after the command, answered and held")
    rp.labels(tab).locator(cd("label-add")).click()
    rp.pick(tab, "label", "docs")

    rp.pumped(tab, lambda: rp.labels_of(isolated, name) == ["page", "docs"], what="the record holding both labels")
    late.deliver()

    expect(rp.label(tab, "page")).to_be_visible()
    expect(rp.label(tab, "docs")).to_be_visible()
    after = rp.requests(tab)
    rp.pumped(tab, lambda: len(after) >= 2, timeout=15, what="two more requests of the page after it drew both labels")
    expect(rp.label(tab, "docs")).to_be_visible()
    seen = [sorted(labels) for labels in rp.drawn(tab)]
    newest = seen.index(["docs", "page"])
    assert ["page"] not in seen[newest:], seen


# ==== 1.3.0

# From 1.7.0 About this review, which holds Part of, stands in Part of's place.
COLUMN = ["notes", "yours", "labels", "about", "files", "threads", "commits"]


def column(page):
    """The sections of a review's column, each by its data-sec, in the order they stand."""
    return page.locator("[data-sec]").evaluate_all("(found) => found.map((el) => el.dataset.sec)")


def test_the_overview_column_holds_notes_yours_labels_part_of_files_threads_commits(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, HOLDERS)
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page", "-c", ISSUE)
    server.new_thread(name, path="doc.md", side="new", lines=(21, 21), commit=g.head(repo.worktree), body="Say which status.")
    tab.goto(rp.address(server, name))
    expect(rp.labels(tab).locator(cd("label", label="page"))).to_be_visible()
    expect(rp.holder(tab, "issue", ISSUE)).to_be_visible()

    pf.until(lambda: column(tab) == COLUMN, what=f"the column in the order {COLUMN}")

    labels = tab.locator('[data-sec="labels"]')
    expect(labels.locator(cd("review-labels"))).to_have_count(1)
    expect(tab.locator('[data-sec="about"]').locator(cd("part-of"))).to_have_count(1)
    expect(tab.locator('[data-sec="files"]')).to_contain_text("Files changed")
    expect(tab.locator('[data-sec="threads"]')).to_contain_text("doc.md")
    expect(tab.locator('[data-sec="notes"]')).to_contain_text("Notes")
    expect(tab.locator('[data-sec="yours"]')).to_contain_text("Your review")


def test_the_labels_stand_in_the_column_and_on_no_other_tab(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION, "-l", "page", "-l", "flaky")
    section = tab.locator('[data-sec="labels"]')
    shown = rp.labels(tab)
    tab.goto(rp.address(server, name))

    expect(section.locator(cd("review-labels"))).to_have_count(1)
    expect(shown).to_have_attribute("data-n", "2")
    pf.expect_attrs(shown.locator(cd("label")), "data-label", ["page", "flaky"])
    for value in ("page", "flaky"):
        expect(rp.label(tab, value).locator(cd("label-remove"))).to_have_count(1)
    expect(shown.locator(cd("label-add"))).to_have_text("Add label")
    expect(section).to_contain_text("Labels")
    expect(section).to_contain_text("2")
    expect(section.locator(cd("help"))).to_have_count(1)
    expect(rp.facts(tab)).to_be_visible()
    expect(rp.facts(tab).locator(cd("label"))).to_have_count(0)
    expect(rp.facts(tab).locator(cd("review-labels"))).to_have_count(0)
    expect(rp.facts(tab).locator(cd("review-branch"))).not_to_contain_text("flaky")

    rp.tab_button(tab, "files").click()

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    expect(rp.card(tab, "doc.md")).to_be_visible()
    expect(tab.locator(f"{cd('label')}:visible")).to_have_count(0)
    expect(shown).to_be_hidden()

    rp.tab_button(tab, "overview").click()
    rp.label(tab, "flaky").locator(cd("label-remove")).click()

    expect(rp.label(tab, "flaky")).to_have_count(0)
    expect(shown).to_have_attribute("data-n", "1")
    rp.pumped(tab, lambda: rp.labels_of(isolated, name) == ["page"], what="the record without flaky")
