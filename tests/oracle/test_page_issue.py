"""The page of one issue on the example state: its head, the state menu, the title in place, its product, its labels,
first in its column from 1.3.0 (rule 237), the text edited as Markdown, what it is a part of, its children, what blocks it and what it blocks, the names of
reviews, a name that leads nowhere, a file CoDuck cannot read, links in the text, and the page following a command;
through the page's data-cd hooks."""

from datetime import datetime

from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

README = "17-write-the-readme-of-duckling"
LABELLED = "18-a-label-nobody-offers"
LABELLED_TITLE = "A label that nobody offers"
COG = "19-move-the-cog"
THEME = "25-a-dark-theme"
PINS = "14-keep-the-pins-in-a-file"
LOCK = "16-a-lock-for-the-pins-file"
FOLDING = "12-fold-the-feed-sections"
NOWHERE = "99-never-written"
EMPTY_PLAN = "5-an-empty-plan"
STATES = ["inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled"]
VALUES = "(found) => found.map((el) => el.dataset.value)"


def head(page):
    return page.locator(cd("head", kind="issue"))


def side(page, which: str):
    return page.locator(cd("side", side=which))


def side_rows(page, which: str) -> list[str]:
    return side(page, which).locator(cd("side-row")).evaluate_all(pf.NAMES)


def same_time(value: str | None, expected: str) -> bool:
    return value is not None and datetime.fromisoformat(value) == datetime.fromisoformat(expected)


def pick(page, which: str, value: str) -> None:
    """Chooses a value in the open picker of that name, found by the words typed into its search."""
    picker = pf.menu(page, which)
    expect(picker).to_be_visible()
    picker.locator(cd("ck-find")).fill(value)
    pf.choice(picker, value).click()


def remove(page, row, hook: str) -> None:
    """Takes the row's name out through the row's own menu, More, whose one item Remove carries the hook; no such
    control stands in the row itself."""
    expect(row.locator(cd(hook))).to_have_count(0)
    more = row.locator(cd("row-menu"))
    expect(more).to_have_attribute("title", "More")
    more.click()
    item = page.locator(cd("ck-menu")).locator(cd(hook))
    expect(item).to_have_text("Remove")
    item.click()


def test_the_head_shows_state_title_id_product_labels_name_history(server, example_state, tab):
    top = head(tab)
    history = top.locator(cd("fact-history"))

    tab.goto(server.url(f"/issues/{README}"))

    expect(top).to_have_attribute("data-name", README)
    expect(top.locator(cd("issue-state"))).to_have_attribute("data-state", "todo")
    expect(top.locator(cd("issue-state"))).to_have_text("todo")
    expect(top.locator(cd("title"))).to_have_text("Write the readme of Duckling")
    expect(top.locator(cd("num"))).to_have_text("17")
    expect(top.locator(cd("title-edit"))).to_have_count(1)
    expect(tab).to_have_title("17: Write the readme of Duckling: CoDuck")
    product = top.locator(cd("fact-product"))
    expect(product.locator(cd("product-pill"))).to_have_text("Duckling")
    expect(product.locator(cd("product-pill"))).to_have_attribute("href", "/products/3-duckling")
    expect(product.locator(cd("product-change"))).to_have_text("Change")
    expect(top.locator(cd("fact-labels"))).to_have_count(0)
    labels = side(tab, "labels").locator(cd("fact-labels"))
    expect(labels.locator(cd("label"))).to_have_count(1)
    expect(labels.locator(cd("label", label="docs"))).to_have_attribute("data-stray", "1")
    expect(labels.locator(cd("label-add"))).to_have_text("Add label")
    expect(top.locator(cd("fact-name")).locator(cd("name-copy"))).to_have_attribute("data-name", README)
    expect(top.locator(cd("fact-name"))).to_contain_text(README)
    expect(history).to_contain_text("created by")
    expect(history).to_contain_text("last changed by")
    assert history.locator(cd("person")).evaluate_all(pf.NAMES) == [pf.AGENT, pf.SESSION]
    times = history.locator(cd("time")).evaluate_all("(found) => found.map((el) => el.getAttribute('datetime'))")
    assert len(times) == 2
    assert same_time(times[0], pf.created_at(README))
    assert same_time(times[1], pf.at(42))
    expect(tab.locator(cd("triage-link"))).to_have_count(0)

    tab.goto(server.url("/issues/1-the-feed-forgets-its-scroll"))

    expect(top.locator(cd("issue-state"))).to_have_attribute("data-state", "inbox")
    expect(tab.locator(cd("triage-link"))).to_have_text("Triage it in the inbox")
    expect(tab.locator(cd("triage-link"))).to_have_attribute("href", "/inbox?issue=1-the-feed-forgets-its-scroll")
    expect(side(tab, "labels").locator(cd("fact-labels")).locator(cd("label", label="page"))).not_to_have_attribute("data-stray", "1")


def test_the_state_menu(server, example_state, tab):
    menu = pf.menu(tab, "issue-state")
    state = head(tab).locator(cd("issue-state"))
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(state).to_have_attribute("data-state", "todo")
    before = example_state.version

    state.click()

    expect(menu).to_contain_text("The state, in the issue's header. Choosing one commits at once.")
    expect(menu).to_contain_text("Open")
    expect(menu).to_contain_text("Closed")
    assert menu.locator(cd("ck-choice")).evaluate_all(VALUES) == STATES
    expect(pf.choice(menu, "todo")).to_have_attribute("aria-checked", "true")
    expect(pf.choice(menu, "inbox")).to_contain_text("Reported, and nobody has triaged it yet")
    expect(pf.choice(menu, "cancelled")).to_contain_text("Not done, and not to be done")

    tab.keyboard.press("Escape")

    expect(menu).to_have_count(0)
    assert sf.main(example_state.path) == before

    state.click()
    pf.choice(menu, "paused").click()

    expect(pf.toast(tab)).to_have_text(f"issues/{LABELLED}.md: state todo becomes paused")
    expect(state).to_have_attribute("data-state", "paused")
    assert pf.file_at(example_state, f"issues/{LABELLED}.md") == sf.issue(LABELLED_TITLE, state="paused", labels=["p1"])
    assert pf.subjects_since(example_state, before) == [f"set state of issue {LABELLED} to paused"]

    after = sf.main(example_state.path)
    state.click()
    pf.choice(menu, "paused").click()
    tab.wait_for_timeout(500)

    assert sf.main(example_state.path) == after
    expect(state).to_have_attribute("data-state", "paused")


def test_the_title_in_place(server, example_state, tab):
    top = head(tab)
    title = top.locator(cd("title"))
    field = top.locator(cd("title-input"))
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(title).to_have_text(LABELLED_TITLE)
    before = example_state.version

    top.locator(cd("title-edit")).click()

    expect(field).to_be_focused()
    expect(field).to_have_value(LABELLED_TITLE)
    expect(top.locator(cd("title-save"))).to_have_text("Save")
    expect(top.locator(cd("title-cancel"))).to_have_text("Cancel")
    expect(top).to_contain_text(f"The first heading of issues/{LABELLED}.md. The name stays as it is.")

    field.fill("Not saved")
    tab.keyboard.press("Escape")

    expect(field).to_have_count(0)
    expect(title).to_have_text(LABELLED_TITLE)
    assert sf.main(example_state.path) == before

    top.locator(cd("title-edit")).click()
    field.fill("A label nobody offers yet")
    tab.keyboard.press("Enter")

    expect(pf.toast(tab)).to_have_text(f'issues/{LABELLED}.md: the first heading becomes "A label nobody offers yet"; the name {LABELLED} stays')
    expect(title).to_have_text("A label nobody offers yet")
    expect(field).to_have_count(0)
    assert tab.url == server.url(f"/issues/{LABELLED}")
    assert pf.file_at(example_state, f"issues/{LABELLED}.md") == sf.issue("A label nobody offers yet", state="todo", labels=["p1"])
    assert pf.subjects_since(example_state, before) == [f"set title of issue {LABELLED}"]

    top.locator(cd("title-edit")).click()
    field.fill("A label that nobody offers yet")
    top.locator(cd("title-save")).click()

    expect(title).to_have_text("A label that nobody offers yet")


def test_change_product_keeps_labels(server, example_state, tab):
    product = head(tab).locator(cd("fact-product"))
    menu = pf.menu(tab, "product")
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(product.locator(cd("product-pill"))).to_have_text("CoDuck")
    before = example_state.version

    product.locator(cd("product-change")).click()

    expect(menu).to_contain_text("Another product moves the issue: its file stays where it is, and it keeps its labels.")
    expect(menu.locator(cd("ck-find"))).to_have_attribute("placeholder", "Find a product")
    pf.expect_attrs(menu.locator(cd("ck-choice")), "data-value", list(pf.PRODUCTS))

    pf.choice(menu, "2-coduck").click()

    expect(pf.toast(tab)).to_have_text(f"issues/{LABELLED}.md: product 1-coduck becomes 2-coduck; the issue keeps its labels and no file moves")
    expect(product.locator(cd("product-pill"))).to_have_text("CoDuck's server")
    expect(side(tab, "labels").locator(cd("fact-labels")).locator(cd("label", label="p1"))).to_have_count(1)
    assert pf.file_at(example_state, f"issues/{LABELLED}.md") == sf.issue(LABELLED_TITLE, product="2-coduck", state="todo", labels=["p1"])
    assert pf.subjects_since(example_state, before) == [f"set product of issue {LABELLED} to 2-coduck"]
    assert tab.url == server.url(f"/issues/{LABELLED}")


def test_labels_added_removed_offered_dashed(server, example_state, tab):
    labels = side(tab, "labels").locator(cd("fact-labels"))
    menu = pf.menu(tab, "label")
    path = f"issues/{LABELLED}.md"
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(labels.locator(cd("label", label="p1"))).to_have_attribute("data-stray", "1")
    before = example_state.version

    labels.locator(cd("label-add")).click()

    expect(menu).to_contain_text("Labels its product offers come first")
    expect(menu.locator(cd("ck-find"))).to_have_attribute("placeholder", "Find or type a label")
    expect(pf.choice(menu, "urgent")).to_contain_text("in use, not offered")
    offered = menu.locator(cd("ck-choice")).evaluate_all(VALUES)
    assert offered[:3] == ["core", "page", "docs"]
    assert "urgent" in offered[3:]
    assert "p1" not in offered
    expect(pf.choice(menu, "core")).to_contain_text("offered")

    pf.choice(menu, "core").click()

    expect(pf.toast(tab)).to_have_text(f"{path}: labels gains core")
    expect(labels.locator(cd("label", label="core"))).not_to_have_attribute("data-stray", "1")
    assert pf.file_at(example_state, path) == sf.issue(LABELLED_TITLE, state="todo", labels=["p1", "core"])

    labels.locator(cd("label-add")).click()
    menu.locator(cd("ck-find")).fill("flaky")

    expect(menu.locator(cd("ck-new"))).to_have_text("A new label flaky")

    tab.keyboard.press("Enter")

    expect(pf.toast(tab)).to_have_text(f"{path}: labels gains flaky")
    expect(labels.locator(cd("label", label="flaky"))).to_have_attribute("data-stray", "1")

    labels.locator(cd("label", label="p1")).locator(cd("label-remove")).click()

    expect(pf.toast(tab)).to_have_text(f"{path}: labels loses p1")
    expect(labels.locator(cd("label", label="p1"))).to_have_count(0)
    assert pf.file_at(example_state, path) == sf.issue(LABELLED_TITLE, state="todo", labels=["core", "flaky"])
    assert pf.subjects_since(example_state, before) == [f"remove p1 from labels of issue {LABELLED}", f"add flaky to labels of issue {LABELLED}", f"add core to labels of issue {LABELLED}"]


def test_the_text_edited_as_markdown(server, example_state, tab):
    card = tab.locator(cd("text"))
    body = card.locator(cd("text-body"))
    field = tab.locator(cd("text-input"))
    preview = tab.locator(cd("text-preview"))
    changed = "One file, written under a **lock**.\n\n- first\n- second"
    tab.goto(server.url(f"/issues/{PINS}"))
    expect(body).to_have_text("One file, written under a lock.")
    expect(card).to_contain_text(f"issues/{PINS}.md")
    expect(card.locator(cd("text-edit"))).to_have_text("Edit")
    before = example_state.version

    card.locator(cd("text-edit")).click()

    expect(field).to_be_focused()
    expect(field).to_have_value("One file, written under a lock.")
    expect(tab.locator(cd("text-save"))).to_have_text("Save")
    expect(tab.locator(cd("text-cancel"))).to_have_text("Cancel")

    field.fill(changed)

    expect(preview.locator("strong")).to_have_text("lock")
    expect(preview.locator("li")).to_have_count(2)

    tab.locator(cd("text-cancel")).click()

    expect(body).to_have_text("One file, written under a lock.")
    assert sf.main(example_state.path) == before

    card.locator(cd("text-edit")).click()
    field.fill(changed)
    tab.locator(cd("text-save")).click()

    expect(pf.toast(tab)).to_have_text(f"issues/{PINS}.md: the text below the title changes")
    expect(body.locator("strong")).to_have_text("lock")
    expect(body.locator("li")).to_have_count(2)
    assert server.get(f"/api/issues/{PINS}").expect_ok().json["issue"]["text"] == changed
    assert pf.file_at(example_state, f"issues/{PINS}.md").startswith(sf.issue("Keep the pins in a file of the state folder", state="todo", labels=["core"], blocked_by=[LOCK]))
    assert pf.subjects_since(example_state, before) == [f"set text of issue {PINS}"]

    card.locator(cd("text-edit")).click()
    field.fill("Saved with the keys.")
    tab.keyboard.press("Control+Enter")

    expect(body).to_have_text("Saved with the keys.")

    tab.goto(server.url(f"/issues/{LABELLED}"))

    expect(card.locator(cd("text-edit"))).to_have_text("Write a text")
    expect(body).to_have_text("The file has no text below its title.")


def test_part_of_changes_the_other_file(server, example_state, tab):
    part = side(tab, "part")
    own = f"issues/{LABELLED}.md"
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(part).to_have_attribute("data-n", "0")
    expect(part).to_contain_text("No project includes it, and no issue names it as a child.")
    file_before = pf.file_at(example_state, own)

    part.locator(cd("add-project")).click()

    picker = pf.menu(tab, "project")
    expect(picker).to_contain_text("Open projects, of any product. The project names the issue; this issue's file does not change.")
    pf.until(lambda: sorted(picker.locator(cd("ck-choice")).evaluate_all(VALUES)) == ["1-the-feed", "2-pins-on-the-box", "3-the-search", EMPTY_PLAN], what="the open projects to choose from")

    pf.choice(picker, EMPTY_PLAN).click()

    expect(pf.toast(tab)).to_have_text(f"projects/{EMPTY_PLAN}.md: issues gains {LABELLED}; the issue's own file does not change")
    expect(part.locator(cd("side-row", name=EMPTY_PLAN))).to_have_count(1)
    assert LABELLED in pf.file_at(example_state, f"projects/{EMPTY_PLAN}.md")

    part.locator(cd("add-parent")).click()

    picker = pf.menu(tab, "issue")
    expect(picker).to_contain_text("Open issues, of any product. The one you pick names this issue in its children; this issue's file does not change.")

    pick(tab, "issue", THEME)

    expect(pf.toast(tab)).to_have_text(f"issues/{THEME}.md: children gains {LABELLED}")
    expect(part).to_have_attribute("data-n", "2")
    expect(part.locator(cd("side-row", name=THEME))).to_have_count(1)
    assert LABELLED in pf.file_at(example_state, f"issues/{THEME}.md")

    remove(tab, part.locator(cd("side-row", name=EMPTY_PLAN)), "unpart-project")

    expect(pf.toast(tab)).to_have_text(f"projects/{EMPTY_PLAN}.md: issues loses {LABELLED}; the issue stays an issue")
    expect(part.locator(cd("side-row", name=EMPTY_PLAN))).to_have_count(0)

    remove(tab, part.locator(cd("side-row", name=THEME)), "unpart-issue")

    expect(pf.toast(tab)).to_have_text(f"issues/{THEME}.md: children loses {LABELLED}")
    expect(part).to_have_attribute("data-n", "0")
    assert LABELLED not in pf.file_at(example_state, f"projects/{EMPTY_PLAN}.md")
    assert LABELLED not in pf.file_at(example_state, f"issues/{THEME}.md")
    assert pf.file_at(example_state, own) == file_before


def test_children_added_created_proposed_and_removed(server, example_state, tab):
    children = side(tab, "children")
    own = f"issues/{THEME}.md"
    form = pf.dialog(tab, "new-child")
    tab.goto(server.url(f"/issues/{THEME}"))
    expect(children).to_have_attribute("data-n", "0")
    expect(children).to_contain_text("No children.")
    child_before = pf.file_at(example_state, f"issues/{LABELLED}.md")

    children.locator(cd("add-child")).click()

    expect(pf.menu(tab, "issue")).to_contain_text("An existing issue, of any product. It goes at the end of the children.")

    pick(tab, "issue", LABELLED)

    expect(pf.toast(tab)).to_have_text(f"{own}: children gains {LABELLED}")

    children.locator(cd("add-child")).click()
    pick(tab, "issue", COG)

    pf.expect_names(children.locator(cd("side-row")), [LABELLED, COG])
    expect(children.locator(cd("side-row", name=LABELLED)).locator(cd("child-up"))).to_be_disabled()
    expect(children.locator(cd("side-row", name=COG)).locator(cd("child-down"))).to_be_disabled()

    children.locator(cd("side-row", name=COG)).locator(cd("child-up")).click()

    expect(pf.toast(tab)).to_have_text(f"{own}: children in a new order")
    pf.expect_names(children.locator(cd("side-row")), [COG, LABELLED])

    children.locator(cd("new-child")).click()

    expect(form).to_contain_text("A new child of 25")
    expect(form.locator(cd("field", field="product"))).to_have_value("1-coduck")
    expect(form).to_contain_text("It is created as proposed")
    expect(form.locator(cd("dialog-ok"))).to_have_text("Create the child")

    form.locator(cd("field", field="title")).fill("Pick a theme")

    expect(form.locator(cd("name-hint"))).to_have_text("Its name will be 40-pick-a-theme.")

    form.locator(cd("dialog-ok")).click()

    expect(pf.toast(tab)).to_have_text(f"issues/40-pick-a-theme.md: a new issue in the state proposed, and {own} names it")
    pf.expect_names(children.locator(cd("side-row")), [COG, LABELLED, "40-pick-a-theme"])
    expect(children.locator(cd("side-row", name="40-pick-a-theme")).locator(cd("issue-state"))).to_have_attribute("data-state", "proposed")
    assert pf.file_at(example_state, "issues/40-pick-a-theme.md") == sf.issue("Pick a theme", state="proposed")

    remove(tab, children.locator(cd("side-row", name=LABELLED)), "child-rm")

    expect(pf.toast(tab)).to_have_text(f"{own}: children loses {LABELLED}")
    pf.expect_names(children.locator(cd("side-row")), [COG, "40-pick-a-theme"])
    assert pf.file_at(example_state, own) == sf.issue("A dark theme", state="paused", labels=["page"], children=[COG, "40-pick-a-theme"])
    assert pf.file_at(example_state, f"issues/{LABELLED}.md") == child_before


def test_blocked_by_and_blocks(server, example_state, tab):
    notice = tab.locator(cd("blocked-notice"))
    blocked_by = side(tab, "blocked-by")
    blocks = side(tab, "blocks")
    tab.goto(server.url(f"/issues/{PINS}"))

    expect(notice).to_contain_text("Blocked: an issue it names in blocked-by is open. It stays blocked until that one is complete or cancelled.")
    expect(notice.locator(cd("issue-ref", name=LOCK))).to_have_attribute("data-why", "open")
    expect(blocked_by).to_have_attribute("data-n", "1")
    expect(blocked_by.locator(cd("side-row", name=LOCK)).locator(cd("blocks-why"))).to_have_text("blocks it")

    blocked_by.locator(cd("add-blocker")).click()

    expect(pf.menu(tab, "issue")).to_contain_text("The issue that blocks this one, of any product. It blocks while it is open.")

    pick(tab, "issue", "32-a-readme-for-coduck")

    expect(pf.toast(tab)).to_have_text(f"issues/{PINS}.md: blocked-by gains 32-a-readme-for-coduck")
    expect(blocked_by.locator(cd("side-row", name="32-a-readme-for-coduck")).locator(cd("blocks-why"))).to_have_text("no longer blocks: complete")

    remove(tab, blocked_by.locator(cd("side-row", name=LOCK)), "blocker-rm")

    expect(pf.toast(tab)).to_have_text(f"issues/{PINS}.md: blocked-by loses {LOCK}")
    expect(notice).to_have_count(0)
    assert pf.file_at(example_state, f"issues/{PINS}.md") == sf.issue(
        "Keep the pins in a file of the state folder", state="todo", labels=["core"], blocked_by=["32-a-readme-for-coduck"], text="One file, written under a lock."
    )

    tab.goto(server.url(f"/issues/{LOCK}"))

    expect(blocks).to_have_attribute("data-n", "0")
    expect(blocks).to_contain_text("It blocks no issue.")
    expect(blocked_by).to_contain_text("Nothing blocks it.")
    lock_before = pf.file_at(example_state, f"issues/{LOCK}.md")

    blocks.locator(cd("add-blocks")).click()

    expect(pf.menu(tab, "issue")).to_contain_text("An issue that this one blocks. That issue's blocked-by gains this one; this file does not change.")

    pick(tab, "issue", COG)

    expect(pf.toast(tab)).to_have_text(f"issues/{COG}.md: blocked-by gains {LOCK}")
    expect(blocks.locator(cd("side-row", name=COG)).locator(cd("blocks-why"))).to_have_text("waits for this one")

    remove(tab, blocks.locator(cd("side-row", name=COG)), "blocks-rm")

    expect(pf.toast(tab)).to_have_text(f"issues/{COG}.md: blocked-by loses {LOCK}")
    expect(blocks).to_have_attribute("data-n", "0")
    assert pf.file_at(example_state, f"issues/{LOCK}.md") == lock_before

    tab.goto(server.url("/issues/20-loop-a"))

    expect(tab.locator(cd("loop-notice"))).to_contain_text("It is in a loop: 20 is blocked by 21, which is blocked by 20. Every issue in the loop shows as blocked until someone breaks it.")


def test_reviews_show_as_not_here_and_can_be_removed(server, example_state, tab):
    reviews = side(tab, "reviews")
    ref = reviews.locator(cd("review-ref", name="12-render-the-profile"))
    tab.goto(server.url("/issues/13-count-the-folded-rows"))

    expect(reviews).to_have_attribute("data-n", "1")
    expect(ref).to_contain_text("12-render-the-profile")
    expect(ref).to_contain_text("not here")
    expect(ref).to_have_attribute("title", "No review of this name is in this copy; it may be in another copy whose refs have not arrived. It stays in the file as written.")
    assert ref.evaluate("(el) => !el.closest('a')")
    row = reviews.locator(cd("side-row", name="12-render-the-profile"))
    more = row.locator(cd("row-menu"))
    expect(more).to_have_count(1)
    more.click()
    menu = tab.locator(cd("ck-menu"))
    expect(menu.locator(cd("review-remove"))).to_have_text("Remove")

    tab.goto(server.url(f"/issues/{LABELLED}"))

    expect(reviews).to_have_attribute("data-n", "0")
    expect(reviews).to_contain_text("No review is added to it.")
    expect(reviews.locator(cd("add-review"))).to_have_count(1)


def test_a_name_of_nothing_shows_not_found_and_can_be_removed(server, example_state, tab):
    children = side(tab, "children")
    box = tab.locator(cd("problem-box"))
    nowhere = children.locator(cd("side-row", name=NOWHERE))
    tab.goto(server.url(f"/issues/{FOLDING}"))

    expect(nowhere.locator(cd("issue-ref"))).to_have_attribute("data-why", "not found")
    expect(nowhere).to_contain_text(f"{NOWHERE} not found")
    expect(box).to_contain_text(f"Something in issues/{FOLDING}.md does not fit. CoDuck shows it as written and repairs nothing.")
    expect(box).to_contain_text(f"Line 8: children names {NOWHERE}, which is no issue")

    remove(tab, nowhere, "child-rm")

    expect(pf.toast(tab)).to_have_text(f"issues/{FOLDING}.md: children loses {NOWHERE}")
    expect(nowhere).to_have_count(0)
    expect(box).to_have_count(0)
    pf.expect_names(children.locator(cd("side-row")), ["13-count-the-folded-rows"])
    assert pf.file_at(example_state, f"issues/{FOLDING}.md") == sf.issue("Fold the sections of the feed", state="todo", labels=["page"], children=["13-count-the-folded-rows"])

    tab.goto(server.url(f"/issues/{NOWHERE}"))

    expect(tab.locator(cd("not-found"))).to_contain_text("No such issue")
    expect(tab.locator(cd("head"))).to_have_count(0)


def test_an_unreadable_issue_shows_problems_raw_text_no_control(server, example_state, tab):
    top = head(tab)
    box = tab.locator(cd("problem-box"))
    state = top.locator(cd("issue-state"))
    tab.goto(server.url("/issues/i1-no-state"))

    expect(box).to_contain_text("CoDuck cannot read issues/i1-no-state.md. It uses none of its fields and offers no control that would rewrite its header.")
    expect(box).to_contain_text("Line 1: the header has no state")
    raw = tab.locator(cd("raw"))
    expect(raw).to_be_visible()
    assert raw.evaluate("(el) => el.textContent").strip("\n") == pf.NO_STATE_ISSUE.strip("\n")
    expect(top.locator(cd("title"))).to_have_text("An issue without a state")
    expect(state).to_have_attribute("data-state", "")
    expect(state).to_have_text("cannot be read")
    assert state.evaluate("(el) => el.tagName !== 'BUTTON' && !el.closest('button')")
    expect(top.locator(cd("fact-product"))).to_contain_text("no product")
    expect(side(tab, "labels").locator(cd("fact-labels"))).to_contain_text("CoDuck cannot read its labels.")
    for control in ("title-edit", "product-change", "label-add", "label-remove", "text-edit", "add-child", "add-blocker"):
        expect(tab.locator(cd(control))).to_have_count(0)
    expect(tab.locator("#app")).to_contain_text("CoDuck cannot read the file, so it uses none of its fields: no children, reviews, blocked-by or pull requests.")
    before = example_state.version

    state.click(force=True)
    tab.wait_for_timeout(300)

    expect(pf.menu(tab, "issue-state")).to_have_count(0)
    assert sf.main(example_state.path) == before


def test_links_open_files_of_the_state_repository(server, example_state, tab):
    body = tab.locator(cd("text-body"))
    tab.goto(server.url("/issues/39-links-in-the-text"))

    expect(body.locator("a", has_text="the feed")).to_have_attribute("href", "/projects/1-the-feed")
    expect(body.locator("a", has_text="the folding")).to_have_attribute("href", f"/issues/{FOLDING}")
    expect(body.locator("a", has_text="the server")).to_have_attribute("href", "/products/2-coduck")
    expect(body.locator("a", has_text="the web")).to_have_attribute("href", "https://example.test/page")
    expect(body.locator("a", has_text="the web")).to_have_attribute("target", "_blank")
    expect(body.locator("a", has_text="a plan")).to_have_count(0)
    plan = body.locator(".cd-nolink", has_text="a plan")
    expect(plan).to_have_count(1)
    assert "not in the state repository" in plan.evaluate("(el) => el.getAttribute('data-note') || el.title || ''")

    body.locator("a", has_text="the feed").click()

    tab.wait_for_url(server.url("/projects/1-the-feed"))


def test_the_page_follows_a_command_and_keeps_its_place(coduck, server, example_state, tab, tmp_path):
    long_text = "\n\n".join(f"Paragraph {n} of a text long enough to scroll the page." for n in range(1, 61))
    example_state.commit({f"issues/{COG}.md": sf.issue("Move the cog to the right", state="todo", pull_requests=["example/coduck#19"], text=long_text)})
    labels = side(tab, "labels").locator(cd("fact-labels"))
    reading = tab.locator(cd("text-body")).locator("p", has_text="Paragraph 30 of")
    # The text is long enough to fold, and a place in it is one the reader sees only with the text shown whole.
    fold = tab.locator(cd("text")).locator(cd("text-fold"))
    tab.set_viewport_size({"width": 1400, "height": 600})
    tab.goto(server.url(f"/issues/{COG}"))
    expect(fold).to_have_attribute("aria-expanded", "false")
    fold.click()
    expect(fold).to_have_attribute("aria-expanded", "true")
    expect(reading).to_be_visible()
    reading.evaluate("(el) => el.scrollIntoView({block: 'start'})")
    tab.wait_for_timeout(200)
    top = reading.evaluate("(el) => el.getBoundingClientRect().top")
    tab.evaluate("() => { window.keptAcrossPolls = true; }")

    coduck.ok(tmp_path, "issues", "add", "19", "labels", "flaky")

    expect(labels.locator(cd("label", label="flaky"))).to_have_count(1)
    expect(fold).to_have_attribute("aria-expanded", "true")
    assert abs(reading.evaluate("(el) => el.getBoundingClientRect().top") - top) < 2
    assert tab.evaluate("() => window.keptAcrossPolls === true")

    coduck.ok(tmp_path, "issues", "set", "19", "title", "Move the cog to the left")

    expect(head(tab).locator(cd("title"))).to_have_text("Move the cog to the left")
    expect(fold).to_have_attribute("aria-expanded", "true")
    assert abs(reading.evaluate("(el) => el.getBoundingClientRect().top") - top) < 2
    assert tab.evaluate("() => window.keptAcrossPolls === true")


# ==== the fixes after the outside reviews

PINS_TITLE = "Keep the pins in a file of the state folder"
PINS_TEXT = "One file, written under a lock."
WATCH = "/api/state/watch"


def requests_to(page, method: str, part: str) -> list[str]:
    """The addresses of every request of the method whose address holds the part, as they are sent from now on."""
    sent: list[str] = []
    page.on("request", lambda request: sent.append(request.url) if request.method == method and part in request.url else None)
    return sent


def blind(page) -> pf.Held:
    """Holds every read of the watch from now on, so that the page learns nothing of a change made behind it until
    release; a write reads the watch too, so the test releases right after the write is sent."""
    return pf.hold(page, lambda method, url: WATCH in url, count=1_000)


def settled(page) -> None:
    """Gives a second write the page should not send the time it would take to be sent and answered."""
    page.wait_for_timeout(600)


def two_children(example_state) -> None:
    example_state.commit({f"issues/{THEME}.md": sf.issue("A dark theme", state="paused", labels=["page"], children=[LABELLED, COG])})


def test_a_double_click_on_child_up_moves_once(server, example_state, tab):
    two_children(example_state)
    children = side(tab, "children")
    moves = requests_to(tab, "POST", f"/api/issues/{THEME}/children")
    tab.goto(server.url(f"/issues/{THEME}"))
    pf.expect_names(children.locator(cd("side-row")), [LABELLED, COG])
    before = example_state.version

    children.locator(cd("side-row", name=COG)).locator(cd("child-up")).dblclick()

    pf.expect_names(children.locator(cd("side-row")), [COG, LABELLED])
    expect(pf.toast(tab)).to_have_text(f"issues/{THEME}.md: children in a new order")
    settled(tab)
    assert len(moves) == 1
    assert pf.subjects_since(example_state, before) == [f"move {COG} in children of issue {THEME}"]


def test_a_double_click_on_the_cross_of_a_label_removes_it_once(server, example_state, tab):
    labels = side(tab, "labels").locator(cd("fact-labels"))
    removals = requests_to(tab, "POST", f"/api/issues/{LABELLED}/labels")
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(labels.locator(cd("label", label="p1"))).to_have_count(1)

    labels.locator(cd("label", label="p1")).locator(cd("label-remove")).dblclick()

    expect(labels.locator(cd("label", label="p1"))).to_have_count(0)
    expect(pf.toast(tab)).to_have_text(f"issues/{LABELLED}.md: labels loses p1")
    settled(tab)
    assert len(removals) == 1
    expect(pf.toast(tab)).to_have_text(f"issues/{LABELLED}.md: labels loses p1")


def test_two_saves_of_a_text_land_in_the_order_they_were_made(server, example_state, tab):
    field = tab.locator(cd("text-input"))
    body = tab.locator(cd("text")).locator(cd("text-body"))
    tab.goto(server.url(f"/issues/{PINS}"))
    expect(body).to_have_text(PINS_TEXT)
    first = pf.hold(tab, lambda method, url: method == "PUT" and f"/api/issues/{PINS}/text" in url)

    tab.locator(cd("text")).locator(cd("text-edit")).click()
    field.fill("First save.")
    tab.locator(cd("text-save")).click()
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the first save on its way")
    field.fill("Second save.")
    field.press("Control+Enter")
    first.release()

    pf.until(lambda: tab.evaluate("true") and server.get(f"/api/issues/{PINS}").json["issue"]["text"] == "Second save.", what="the second save landing last")
    expect(body).to_have_text("Second save.")
    settled(tab)
    assert server.get(f"/api/issues/{PINS}").json["issue"]["text"] == "Second save."


def test_two_saves_of_a_title_land_in_the_order_they_were_made(server, example_state, tab):
    top = head(tab)
    field = top.locator(cd("title-input"))
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(top.locator(cd("title"))).to_have_text(LABELLED_TITLE)
    first = pf.hold(tab, lambda method, url: method == "PUT" and f"/api/issues/{LABELLED}/title" in url)

    top.locator(cd("title-edit")).click()
    field.fill("First title")
    field.press("Enter")
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the first save on its way")
    field.fill("Second title")
    field.press("Enter")
    first.release()

    pf.until(lambda: tab.evaluate("true") and server.get(f"/api/issues/{LABELLED}").json["issue"]["title"] == "Second title", what="the second title landing last")
    expect(top.locator(cd("title"))).to_have_text("Second title")
    settled(tab)
    assert server.get(f"/api/issues/{LABELLED}").json["issue"]["title"] == "Second title"


def test_a_save_over_a_text_that_changed_is_refused_and_loses_nothing(server, example_state, tab):
    field = tab.locator(cd("text-input"))
    conflict = tab.locator(cd("text-conflict"))
    tab.goto(server.url(f"/issues/{PINS}"))
    expect(tab.locator(cd("text-body"))).to_have_text(PINS_TEXT)
    polls = blind(tab)
    tab.locator(cd("text")).locator(cd("text-edit")).click()
    field.fill("Mine, written in the page.")
    theirs = sf.issue(PINS_TITLE, state="todo", labels=["core"], blocked_by=[LOCK], text="Theirs, written by another hand.")
    example_state.commit({f"issues/{PINS}.md": theirs})
    before = sf.head(example_state.path)

    tab.locator(cd("text-save")).click()
    polls.release()

    expect(conflict).to_contain_text(f"issues/{PINS}.md has another text since you opened the editor.")
    expect(field).to_have_value("Mine, written in the page.")
    expect(tab.locator(cd("text-stored"))).to_be_hidden()

    conflict.locator(cd("text-stored-show")).click()

    expect(conflict.locator(cd("text-stored-show"))).to_have_text("Show the stored text")
    expect(tab.locator(cd("text-stored"))).to_have_text("Theirs, written by another hand.")
    expect(field).to_have_value("Mine, written in the page.")
    assert pf.file_at(example_state, f"issues/{PINS}.md") == theirs
    assert sf.head(example_state.path) == before


def test_the_refusal_holds_when_the_page_has_seen_the_other_text(server, example_state, tab):
    field = tab.locator(cd("text-input"))
    tab.goto(server.url(f"/issues/{PINS}"))
    expect(tab.locator(cd("text-body"))).to_have_text(PINS_TEXT)
    tab.locator(cd("text")).locator(cd("text-edit")).click()
    field.fill("Mine, written in the page.")
    theirs = sf.issue(PINS_TITLE, state="todo", labels=["core"], blocked_by=[LOCK], text="Theirs, read by the page.")

    with tab.expect_response(lambda answer: answer.request.method == "GET" and answer.url.endswith(f"/api/issues/{PINS}"), timeout=15_000):
        example_state.commit({f"issues/{PINS}.md": theirs})
    tab.locator(cd("text-save")).click()

    expect(tab.locator(cd("text-conflict"))).to_contain_text("has another text since you opened the editor")
    expect(field).to_have_value("Mine, written in the page.")
    assert pf.file_at(example_state, f"issues/{PINS}.md") == theirs


def test_a_save_over_a_title_that_changed_is_refused_and_loses_nothing(server, example_state, tab):
    top = head(tab)
    field = top.locator(cd("title-input"))
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(top.locator(cd("title"))).to_have_text(LABELLED_TITLE)
    polls = blind(tab)
    top.locator(cd("title-edit")).click()
    field.fill("My title for it")
    theirs = sf.issue("Their title for it", state="todo", labels=["p1"])
    example_state.commit({f"issues/{LABELLED}.md": theirs})

    field.press("Enter")
    polls.release()

    expect(top.locator(cd("title-conflict"))).to_contain_text(f"issues/{LABELLED}.md has another title since you opened it: Their title for it")
    expect(field).to_have_value("My title for it")
    assert pf.file_at(example_state, f"issues/{LABELLED}.md") == theirs


def test_a_failed_read_behind_add_to_a_project_says_so_and_changes_nothing(server, example_state, tab):
    part = side(tab, "part")
    # The way back reads the projects as the page loads, rule 196, and the picker takes the rows that read kept, so
    # every read fails from the first.
    failed = pf.fail(tab, lambda method, url: method == "GET" and url.endswith("/api/projects"), count=1_000, error="the state repository could not be read")
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(part).to_have_attribute("data-n", "0")
    pf.until(lambda: tab.evaluate("true") and len(failed) > 0, what="the way back's read of the projects failing")
    before = len(failed)

    part.locator(cd("add-project")).click()

    expect(pf.toast(tab)).to_contain_text("the state repository could not be read")
    expect(pf.menu(tab, "project")).to_have_count(0)
    expect(head(tab).locator(cd("title"))).to_have_text(LABELLED_TITLE)
    assert len(failed) > before


def test_a_failed_read_behind_new_child_says_so_and_changes_nothing(server, example_state, tab):
    children = side(tab, "children")
    tab.goto(server.url(f"/issues/{THEME}"))
    expect(children).to_have_attribute("data-n", "0")
    failed = pf.fail(tab, lambda method, url: method == "GET" and url.endswith("/api/products"), error="the state repository could not be read")

    children.locator(cd("new-child")).click()

    expect(pf.toast(tab)).to_contain_text("the state repository could not be read")
    expect(pf.dialog(tab, "new-child")).to_have_count(0)
    expect(children).to_have_attribute("data-n", "0")
    assert len(failed) == 1


def test_add_to_a_project_closes_its_picker_after_a_redraw(server, example_state, tab):
    part = side(tab, "part")
    picker = pf.menu(tab, "project")
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(part).to_have_attribute("data-n", "0")

    part.locator(cd("add-project")).click()
    expect(picker).to_be_visible()
    server.post(f"/api/issues/{LABELLED}/labels", {"add": ["redrawn"]}).expect_ok()
    expect(side(tab, "labels").locator(cd("fact-labels")).locator(cd("label", label="redrawn"))).to_have_count(1)

    part.locator(cd("add-project")).click()

    expect(picker).to_have_count(0)


def test_the_pull_requests_link_to_github_and_name_a_wrong_form(server, example_state, tab):
    prs = side(tab, "prs")
    tab.goto(server.url(f"/issues/{COG}"))

    expect(prs).to_have_attribute("data-n", "1")
    link = prs.locator(cd("side-row", name="example/coduck#19")).locator("a")
    expect(link).to_have_text("example/coduck#19")
    expect(link).to_have_attribute("href", "https://github.com/example/coduck/pull/19")
    expect(link).to_have_attribute("target", "_blank")

    example_state.commit({f"issues/{COG}.md": sf.issue("Move the cog to the right", state="todo", pull_requests=["example/coduck#19", "#136"])})
    tab.reload()

    expect(prs).to_have_attribute("data-n", "2")
    wrong = prs.locator(cd("side-row", name="#136"))
    expect(wrong).to_contain_text("#136: not of the form owner/repo#N")
    expect(wrong.locator("a")).to_have_count(0)

    tab.goto(server.url(f"/issues/{THEME}"))

    expect(prs).to_contain_text("None in its pull-requests field.")


def test_the_header_as_written_counts_the_fields_the_format_does_not_name(server, example_state, tab):
    fields = tab.locator(cd("fields"))
    example_state.commit({f"issues/{COG}.md": sf.issue("Move the cog to the right", state="todo", owner="someone", pull_requests=["example/coduck#19"])})
    tab.goto(server.url(f"/issues/{COG}"))

    expect(fields).to_contain_text("The header of the file, as written")
    expect(fields).to_contain_text("4 fields, 1 that the format does not name and CoDuck keeps as they are")

    fields.locator("summary").click()

    for key, value in (("product", "CoDuck"), ("state", "todo"), ("owner", "someone"), ("pull-requests", "example/coduck#19")):
        expect(fields.locator("tr", has_text=key)).to_contain_text(value)

    tab.goto(server.url(f"/issues/{LABELLED}"))

    expect(fields).to_contain_text("3 fields")
    expect(fields).not_to_contain_text("that the format does not name")


def test_child_down_moves_a_child_after_the_next(server, example_state, tab):
    two_children(example_state)
    children = side(tab, "children")
    tab.goto(server.url(f"/issues/{THEME}"))
    pf.expect_names(children.locator(cd("side-row")), [LABELLED, COG])
    before = example_state.version

    children.locator(cd("side-row", name=LABELLED)).locator(cd("child-down")).click()

    expect(pf.toast(tab)).to_have_text(f"issues/{THEME}.md: children in a new order")
    pf.expect_names(children.locator(cd("side-row")), [COG, LABELLED])
    expect(children.locator(cd("side-row", name=LABELLED)).locator(cd("child-down"))).to_be_disabled()
    assert pf.file_at(example_state, f"issues/{THEME}.md") == sf.issue("A dark theme", state="paused", labels=["page"], children=[COG, LABELLED])
    assert pf.subjects_since(example_state, before) == [f"move {LABELLED} in children of issue {THEME}"]


def test_a_blocker_that_leads_nowhere_does_not_block(server, example_state, tab):
    blocked_by = side(tab, "blocked-by")
    example_state.commit({f"issues/{COG}.md": sf.issue("Move the cog to the right", state="todo", blocked_by=["98-never-written"])})
    tab.goto(server.url(f"/issues/{COG}"))

    row = blocked_by.locator(cd("side-row", name="98-never-written"))
    expect(row.locator(cd("issue-ref"))).to_have_attribute("data-why", "not found")
    expect(row.locator(cd("blocks-why"))).to_have_text("does not block")
    expect(tab.locator(cd("blocked-notice"))).to_have_count(0)


# ==== the second round of fixes


def text_saves(page) -> pf.Held:
    return pf.hold(page, lambda method, url: method == "PUT" and f"/api/issues/{PINS}/text" in url)


def test_a_double_click_on_save_commits_once_and_says_what_it_committed(server, example_state, tab):
    body = tab.locator(cd("text")).locator(cd("text-body"))
    saved = f"issues/{PINS}.md: the text below the title changes"
    tab.goto(server.url(f"/issues/{PINS}"))
    expect(body).to_have_text(PINS_TEXT)
    before = example_state.version
    tab.locator(cd("text")).locator(cd("text-edit")).click()
    tab.locator(cd("text-input")).fill("A text saved with a double click.")
    first = text_saves(tab)

    tab.locator(cd("text-save")).dblclick()
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the first save on its way")
    first.release()

    expect(body).to_have_text("A text saved with a double click.")
    expect(tab.locator(cd("text-input"))).to_have_count(0)
    expect(pf.toast(tab)).to_have_text(saved)
    settled(tab)
    expect(pf.toast(tab)).to_have_text(saved)
    assert pf.subjects_since(example_state, before) == [f"set text of issue {PINS}"]


def test_a_save_refused_after_its_editor_was_closed_says_so_with_the_path(server, example_state, tab):
    tab.goto(server.url(f"/issues/{PINS}"))
    expect(tab.locator(cd("text-body"))).to_have_text(PINS_TEXT)
    blind(tab)
    tab.locator(cd("text")).locator(cd("text-edit")).click()
    tab.locator(cd("text-input")).fill("Mine, written in the page.")
    theirs = sf.issue(PINS_TITLE, state="todo", labels=["core"], blocked_by=[LOCK], text="Theirs, written by another hand.")
    example_state.commit({f"issues/{PINS}.md": theirs})
    save = text_saves(tab)

    tab.locator(cd("text-save")).click()
    pf.until(lambda: tab.evaluate("true") and save.seen == 1, what="the save on its way")
    tab.locator(cd("text-cancel")).click()
    expect(tab.locator(cd("text-input"))).to_have_count(0)
    save.release()

    expect(pf.toast(tab)).to_contain_text(f"issues/{PINS}.md")
    expect(pf.toast(tab)).to_contain_text("another text")
    assert pf.file_at(example_state, f"issues/{PINS}.md") == theirs


def test_a_press_on_the_redrawn_button_of_an_open_menu_closes_it(server, example_state, tab):
    states = pf.menu(tab, "issue-state")
    button = head(tab).locator(cd("issue-state"))
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(head(tab).locator(cd("title"))).to_have_text(LABELLED_TITLE)

    button.click()
    expect(states).to_be_visible()
    server.post(f"/api/issues/{LABELLED}/labels", {"add": ["redrawn"]}).expect_ok()
    expect(side(tab, "labels").locator(cd("fact-labels")).locator(cd("label", label="redrawn"))).to_have_count(1)

    button.click()

    expect(states).to_have_count(0)


def test_the_more_of_a_name_in_another_section_opens_the_menu_of_that_section(server, example_state, tab):
    example_state.commit({f"issues/{THEME}.md": sf.issue("A dark theme", state="paused", labels=["page"], children=[COG], blocked_by=[COG])})
    rows = tab.locator(cd("ck-menu", menu="row"))
    tab.goto(server.url(f"/issues/{THEME}"))
    as_child = side(tab, "children").locator(cd("side-row", name=COG)).locator(cd("row-menu"))
    as_blocker = side(tab, "blocked-by").locator(cd("side-row", name=COG)).locator(cd("row-menu"))
    expect(as_blocker).to_be_visible()

    as_child.click()
    expect(rows.locator(cd("child-rm"))).to_be_visible()
    as_blocker.focus()
    tab.keyboard.press("Enter")

    expect(rows.locator(cd("blocker-rm"))).to_be_visible()
    expect(rows.locator(cd("child-rm"))).to_have_count(0)


def test_typing_in_the_search_while_an_open_editor_is_drawn_again_stays_in_the_search(server, example_state, tab):
    search = pf.app_bar(tab).locator(cd("search"))
    field = tab.locator(cd("text-input"))
    tab.goto(server.url(f"/issues/{PINS}"))
    expect(tab.locator(cd("text-body"))).to_have_text(PINS_TEXT)
    tab.locator(cd("text")).locator(cd("text-edit")).click()
    field.fill("Mine, still being written.")
    search.click()
    tab.keyboard.type("pins")

    server.post(f"/api/issues/{PINS}/labels", {"add": ["redrawn"]}).expect_ok()
    expect(side(tab, "labels").locator(cd("fact-labels")).locator(cd("label", label="redrawn"))).to_have_count(1)
    tab.keyboard.type(" file")

    expect(search).to_be_focused()
    expect(search).to_have_value("pins file")
    expect(field).to_have_value("Mine, still being written.")


def test_a_control_whose_action_throws_reports_it_and_acts_again(server, example_state, chromium):
    page, errors = pf.other_tab(chromium)
    try:
        part = side(page, "part")
        # An answer without its rows makes the action fail as a defect of its own would. The way back reads the
        # projects as the page loads, rule 196, and the picker takes the rows that read kept, so it is broken from the
        # first.
        broken = pf.failing(page, lambda method, url: method == "GET" and url.endswith("/api/projects"), status=200, error="no rows in this answer")
        page.goto(server.url(f"/issues/{LABELLED}"))
        expect(part).to_have_attribute("data-n", "0")
        pf.until(lambda: page.evaluate("true") and len(broken.failed) > 0, what="the way back's read of the projects answered without rows")

        part.locator(cd("add-project")).click()

        pf.until(lambda: page.evaluate("true") and len(errors) > 0, what="the error reaching the page's error trap")
        assert len(errors) == 1
        expect(pf.menu(page, "project")).to_have_count(0)

        broken.on = False
        server.post(f"/api/issues/{LABELLED}/labels", {"add": ["read-again"]}).expect_ok()
        expect(side(page, "labels").locator(cd("fact-labels")).locator(cd("label", label="read-again"))).to_have_count(1)
        part.locator(cd("add-project")).click()

        expect(pf.menu(page, "project")).to_be_visible()
        assert len(errors) == 1
    finally:
        page.context.close()


# ==== the third round of fixes


def test_save_of_an_open_editor_keeps_the_focus_through_a_redraw(server, example_state, tab):
    field = tab.locator(cd("text-input"))
    save = tab.locator(cd("text-save"))
    tab.goto(server.url(f"/issues/{PINS}"))
    expect(tab.locator(cd("text-body"))).to_have_text(PINS_TEXT)
    tab.locator(cd("text")).locator(cd("text-edit")).click()
    field.fill("Mine, still being written.")

    save.focus()
    server.post(f"/api/issues/{PINS}/labels", {"add": ["redrawn"]}).expect_ok()

    expect(side(tab, "labels").locator(cd("fact-labels")).locator(cd("label", label="redrawn"))).to_have_count(1)
    expect(save).to_be_focused()
    expect(field).to_have_value("Mine, still being written.")


# ==== what is typed while a save is under way


def test_what_is_typed_while_the_text_is_saved_stays_in_the_open_editor(server, example_state, tab):
    field = tab.locator(cd("text-input"))
    body = tab.locator(cd("text")).locator(cd("text-body"))
    saved, typed = "Saved first.", "Saved first. Typed while it was saved."
    tab.goto(server.url(f"/issues/{PINS}"))
    expect(body).to_have_text(PINS_TEXT)
    before = example_state.version
    tab.locator(cd("text")).locator(cd("text-edit")).click()
    field.fill(saved)
    first = text_saves(tab)

    tab.locator(cd("text-save")).click()
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the save on its way")
    field.press("End")
    tab.keyboard.type(" Typed while it was saved.")
    first.release()

    pf.until(lambda: tab.evaluate("true") and server.get(f"/api/issues/{PINS}").json["issue"]["text"] == saved, what="the first save landing")
    settled(tab)
    expect(field).to_have_value(typed)

    tab.locator(cd("text-save")).click()

    expect(field).to_have_count(0)
    expect(body).to_have_text(typed)
    assert pf.subjects_since(example_state, before) == [f"set text of issue {PINS}", f"set text of issue {PINS}"]
    assert typed in pf.file_at(example_state, f"issues/{PINS}.md")


def test_what_is_typed_while_the_title_is_saved_stays_in_the_open_field(server, example_state, tab):
    top = head(tab)
    field = top.locator(cd("title-input"))
    saved, typed = "Saved first", "Saved first and typed while it was saved"
    tab.goto(server.url(f"/issues/{LABELLED}"))
    expect(top.locator(cd("title"))).to_have_text(LABELLED_TITLE)
    before = example_state.version
    first = pf.hold(tab, lambda method, url: method == "PUT" and f"/api/issues/{LABELLED}/title" in url)

    top.locator(cd("title-edit")).click()
    field.fill(saved)
    field.press("Enter")
    pf.until(lambda: tab.evaluate("true") and first.seen == 1, what="the save on its way")
    field.press("End")
    tab.keyboard.type(" and typed while it was saved")
    first.release()

    pf.until(lambda: tab.evaluate("true") and server.get(f"/api/issues/{LABELLED}").json["issue"]["title"] == saved, what="the first save landing")
    settled(tab)
    expect(field).to_have_value(typed)

    field.press("Enter")

    expect(field).to_have_count(0)
    expect(top.locator(cd("title"))).to_have_text(typed)
    assert pf.subjects_since(example_state, before) == [f"set title of issue {LABELLED}", f"set title of issue {LABELLED}"]
    assert f"# {typed}\n" in pf.file_at(example_state, f"issues/{LABELLED}.md")


# ==== 1.3.0

SIDES = "(found) => found.map((el) => el.dataset.side)"


def test_the_labels_stand_first_in_the_column(server, example_state, tab):
    top = head(tab)
    sides = tab.locator(cd("side"))
    labels = side(tab, "labels")
    for name, shown in ((README, ["docs"]), (LABELLED, ["p1"]), (FOLDING, ["page"])):
        tab.goto(server.url(f"/issues/{name}"))

        expect(labels.locator(cd("fact-labels"))).to_be_visible()
        assert sides.evaluate_all(SIDES)[:2] == ["labels", "part"]
        expect(labels).to_have_attribute("data-n", str(len(shown)))
        expect(labels).to_contain_text("Labels")
        pf.expect_attrs(labels.locator(cd("label")), "data-label", shown)
        expect(labels.locator(cd("label-add"))).to_have_text("Add label")
        expect(labels.locator(cd("label-remove"))).to_have_count(len(shown))
        expect(top.locator(cd("fact-product"))).to_be_visible()
        expect(top.locator(cd("fact-labels"))).to_have_count(0)
        expect(top.locator(cd("label"))).to_have_count(0)

    tab.goto(server.url("/issues/i1-no-state"))

    expect(labels).to_contain_text("CoDuck cannot read its labels.")
    assert sides.evaluate_all(SIDES)[0] == "labels"
    expect(labels.locator(cd("label-add"))).to_have_count(0)
    expect(top.locator(cd("fact-labels"))).to_have_count(0)

    tab.goto(server.url("/projects/1-the-feed"))

    expect(tab.locator(cd("head", kind="project")).locator(cd("fact-labels")).locator(cd("label", label="page"))).to_have_count(1)
