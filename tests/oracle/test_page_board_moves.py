"""Moving on a project's board, and what the board adds to the actions on many rows, on the board of
tests/boardcases.py: a row dragged by its grip, which stands at the right inside the row, within its own list, and
Shift+J and Shift+K, each one move of one item; a card of By state dropped on a column, which takes its state; Accept
all for the proposed issues as one commit; the action Projects, which takes out only the issues the project names
itself; x; and the Undo of each; through the page's data-cd hooks."""

import time
from urllib.parse import urlsplit

from playwright.sync_api import expect

import boardcases as bc
import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

BOARD = f"/projects/{bc.P}"
PROJECT = f"projects/{bc.P}.md"
BOARD_ROWS = f'{cd("board-row")}, {cd("board-stand")}'
ROWS = "(found) => found.map((el) => [el.dataset.name, el.dataset.depth])"
# The rows of In order under Open, by name and depth: C2 again where its loop closes, and X, which leads nowhere.
DEFAULT = [(bc.A, 0), (bc.B, 0), (bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.X, 0)]


def expect_rows(page, rows: list[tuple[str, int]]) -> None:
    """Waits until In order shows exactly these rows, each a name and its depth, in their order."""
    want = [[name, str(depth)] for name, depth in rows]
    deadline = time.monotonic() + 10
    while (last := page.locator(BOARD_ROWS).evaluate_all(ROWS)) != want:
        if time.monotonic() > deadline:
            raise AssertionError(f"the rows are {last}, not {want}")
        time.sleep(0.05)


def row(page, name: str):
    return page.locator(cd("board-row", name=name))


def card(page, name: str):
    return page.locator(cd("board-card", name=name))


def grip(page, name: str):
    return row(page, name).locator(cd("board-grip"))


def column(page, state: str):
    return page.locator(cd("board-col", col=state))


def by_card(page, name: str):
    """Where a person takes hold of a card to drag it: its id, which is no control."""
    return card(page, name).locator(cd("num"))


def seeded(isolated):
    bc.seed(isolated)
    return sf.state_path(isolated)


def moved(item: str, before: str) -> dict:
    return sf.move_change("project", bc.P, "issues", item, before=before)


def listed_over(change: dict, items: list[str]) -> dict:
    """A change of a list made over the list as given, in order, as an Undo is made over what the change it undoes
    left."""
    return change | {"over": items}


def test_drag_reorders_in_its_list(server, isolated, tab):
    path = seeded(isolated)
    original = sf.files_at(path)
    assert original == bc.FILES | {"format": "1\n"}
    c = row(tab, bc.C)
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)
    expect(grip(tab, bc.C)).to_be_visible()
    held, line, title = grip(tab, bc.C).bounding_box(), c.bounding_box(), c.locator(cd("row-title")).bounding_box()
    assert held is not None and line is not None and title is not None
    assert title["x"] + title["width"] < held["x"] and held["x"] > line["x"] + line["width"] / 2
    assert held["x"] + held["width"] <= line["x"] + line["width"]
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    # C2 is a child of C, and moving it to another parent is no move within its list.
    pf.drag(tab, grip(tab, bc.C2), row(tab, bc.A), at=0.25)
    pf.drag(tab, grip(tab, bc.C), row(tab, bc.A), at=0.25)

    first = pf.landed(tab, path, before)
    expect_rows(tab, [(bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.A, 0), (bc.B, 0), (bc.X, 0)])
    pf.expect_committed(tab, [PROJECT])
    assert sf.subjects(path, f"{before}..{sf.MAIN}") == [f"move {bc.C} in issues of project {bc.P}"]
    assert sf.files_at(path) == original | bc.project_file([bc.C, bc.A, bc.B, bc.D, bc.X])

    tab.goto(server.url(f"{BOARD}?state=all"))
    expect(row(tab, bc.C1)).to_be_visible()
    pf.drag(tab, grip(tab, bc.C2), row(tab, bc.C1), at=0.25)
    pf.landed(tab, path, first)

    pf.expect_committed(tab, [f"issues/{bc.C}.md"])
    assert sent == [[moved(bc.C, bc.A)], [sf.move_change("issue", bc.C, "children", bc.C2, before=bc.C1)]]
    assert sf.files_at(path) == original | bc.project_file([bc.C, bc.A, bc.B, bc.D, bc.X]) | bc.issue_file(bc.C, children=[bc.C2, bc.C1])


def test_shift_j_k_move(server, isolated, tab):
    path = seeded(isolated)
    original = sf.files_at(path)
    b = row(tab, bc.B)
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    tab.keyboard.press("j")
    expect(row(tab, bc.A)).to_have_attribute("aria-current", "true")
    tab.keyboard.press("Shift+K")

    expect(pf.toast(tab)).to_contain_text("It is the first of its list already.")

    tab.keyboard.press("j")
    expect(b).to_have_attribute("aria-current", "true")
    tab.keyboard.down("Shift")
    for _ in range(4):
        tab.keyboard.down("J")
    tab.keyboard.up("J")
    tab.keyboard.up("Shift")

    down = pf.landed(tab, path, before)
    expect_rows(tab, [(bc.A, 0), (bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.B, 0), (bc.X, 0)])
    expect(b).to_have_attribute("aria-current", "true")
    assert sf.file_at(path, PROJECT) == bc.project_file([bc.A, bc.C, bc.B, bc.D, bc.X])[PROJECT]

    tab.keyboard.press("Shift+K")

    pf.landed(tab, path, down)
    expect_rows(tab, DEFAULT)
    expect(b).to_have_attribute("aria-current", "true")

    for _ in range(3):
        tab.keyboard.press("j")
    expect(row(tab, bc.L)).to_have_attribute("aria-current", "true")
    tab.keyboard.press("Shift+J")

    expect(pf.toast(tab)).to_contain_text("It is the last of its list already.")

    tab.keyboard.press("Shift+K")

    expect(pf.toast(tab)).to_contain_text("It is the first of its list already.")
    assert sent == [[moved(bc.B, bc.D)], [moved(bc.B, bc.C)]]
    assert sf.subjects(path, f"{before}..{sf.MAIN}") == [f"move {bc.B} in issues of project {bc.P}"] * 2
    assert sf.files_at(path) == original


def test_shift_j_k_step_over_what_the_filters_hide(server, isolated, tab):
    path = seeded(isolated)
    original = sf.files_at(path)
    a = row(tab, bc.A)
    tab.goto(server.url(f"{BOARD}?state=todo&state=in-progress"))
    # B, proposed, stands between A and C in the project's issues, and the filter hides it.
    expect_rows(tab, [(bc.A, 0), (bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.X, 0)])
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    tab.keyboard.press("j")
    expect(a).to_have_attribute("aria-current", "true")
    tab.keyboard.press("Shift+J")

    down = pf.landed(tab, path, before)
    expect_rows(tab, [(bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.A, 0), (bc.X, 0)])
    expect(a).to_have_attribute("aria-current", "true")

    tab.keyboard.press("Shift+K")

    pf.landed(tab, path, down)
    expect_rows(tab, [(bc.A, 0), (bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.X, 0)])
    assert sent == [[moved(bc.A, bc.D)], [moved(bc.A, bc.C)]]
    assert sf.files_at(path) == original | bc.project_file([bc.B, bc.A, bc.C, bc.D, bc.X])


def test_a_card_dropped_on_a_column_takes_its_state(server, isolated, tab):
    path = seeded(isolated)
    original = sf.files_at(path)
    tab.goto(server.url(f"{BOARD}?layout=state"))
    expect(column(tab, "proposed").locator(cd("board-card", name=bc.B))).to_be_visible()
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    pf.drag(tab, by_card(tab, bc.C), column(tab, "in progress"))
    # A press and a release on a card opens its issue, and a drag that ends on the card must not.
    expect(column(tab, "in progress").locator(cd("board-card", name=bc.C))).to_be_visible()
    pf.drag(tab, by_card(tab, bc.B), column(tab, "todo"))

    todo = pf.landed(tab, path, before)
    expect(column(tab, "todo").locator(cd("board-card", name=bc.B))).to_be_visible()
    expect(column(tab, "proposed")).to_have_attribute("data-n", "0")
    pf.expect_committed(tab, [f"issues/{bc.B}.md"])

    tab.goto(server.url(f"{BOARD}?layout=state&state=all"))
    complete = tab.locator(cd("board-zone", state="complete"))
    expect(complete).to_have_attribute("data-n", "0")
    pf.drag(tab, by_card(tab, bc.A), complete)
    pf.landed(tab, path, todo)

    expect(complete.locator(cd("board-card", name=bc.A))).to_be_visible()
    assert sent == [[sf.set_change("issue", bc.B, "state", "todo", over="proposed")], [sf.set_change("issue", bc.A, "state", "complete", over="todo")]]
    assert sf.subjects(path, f"{before}..{sf.MAIN}") == [f"set state of issue {bc.A} to complete", f"set state of issue {bc.B} to todo"]
    assert sf.files_at(path) == original | bc.issue_file(bc.B, state="todo") | bc.issue_file(bc.A, state="complete")


def test_accept_all_proposed(server, isolated, tab):
    path = seeded(isolated)
    sf.hand_commit(path, bc.issue_file(bc.L, state="proposed"))
    original = sf.files_at(path)
    every = tab.locator(cd("accept-all"))
    tab.goto(server.url(BOARD))
    expect(every).to_have_text("Accept all 2 proposed")
    expect(every).to_have_attribute("data-n", "2")
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    held = pf.hold(tab, lambda method, url: method == "POST" and urlsplit(url).path == "/api/changes")

    every.dblclick()
    pf.until(lambda: tab.evaluate("true") and held.seen >= 1, what="Accept all on its way")
    held.release()

    accepted = pf.landed(tab, path, before)
    pf.expect_committed(tab, [f"issues/{bc.B}.md", f"issues/{bc.L}.md"])
    expect(every).to_have_count(0)
    expect(row(tab, bc.B).locator(cd("issue-state"))).to_have_attribute("data-state", "todo")
    forward = [sf.set_change("issue", bc.B, "state", "todo", over="proposed"), sf.set_change("issue", bc.L, "state", "todo", over="proposed")]
    assert sent == [forward]
    assert sf.subjects(path, f"{before}..{sf.MAIN}") == [pf.subject(forward)]
    assert sf.files_at(path) == original | bc.issue_file(bc.B, state="todo") | bc.issue_file(bc.L, state="todo")

    pf.toast(tab).locator(cd("toast-undo")).click()

    pf.landed(tab, path, accepted)
    expect(every).to_have_text("Accept all 2 proposed")
    assert sent[1:] == [[sf.set_change("issue", bc.L, "state", "proposed", over="todo"), sf.set_change("issue", bc.B, "state", "proposed", over="todo")]]
    assert sf.files_at(path) == original

    sf.hand_commit(path, bc.issue_file(bc.B, state="todo"), when=None)

    expect(every).to_have_text("Accept the proposed one")
    expect(every).to_have_attribute("data-n", "1")

    tab.goto(server.url(f"{BOARD}?layout=state"))

    expect(every).to_have_text("Accept the proposed one")


def test_projects_action_keeps_children(server, isolated, tab):
    path = seeded(isolated)
    original = sf.files_at(path)
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)

    pf.click_box(tab, bc.C2)
    projects = pf.open_action(tab, "board", "projects")

    expect(pf.choice(projects, bc.P)).to_have_attribute("aria-checked", "false")

    tab.keyboard.press("Escape")
    expect(projects).to_have_count(0)
    pf.click_box(tab, bc.C)
    projects = pf.open_action(tab, "board", "projects")

    expect(pf.choice(projects, bc.P)).to_have_attribute("aria-checked", "mixed")

    tab.keyboard.press("Escape")
    expect(projects).to_have_count(0)
    pf.click_box(tab, bc.C2)
    projects = pf.open_action(tab, "board", "projects")

    expect(pf.choice(projects, bc.P)).to_have_attribute("aria-checked", "true")

    sent = pf.sent_changes(tab)
    before = sf.main(path)
    pf.choice(projects, bc.P).click()

    made = pf.landed(tab, path, before)
    expect_rows(tab, [(bc.A, 0), (bc.B, 0), (bc.X, 0)])
    pf.expect_committed(tab, [PROJECT])
    assert sent == [[sf.remove_change("project", bc.P, "issues", [bc.C])]]
    assert sf.changes(path, made) == {PROJECT: "M"}
    assert sf.files_at(path) == original | bc.project_file([bc.A, bc.B, bc.D, bc.X])


def test_board_keys(server, isolated, tab):
    seeded(isolated)
    bar = pf.bar(tab, "board")
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)

    tab.keyboard.press("j")
    tab.keyboard.press("x")

    expect(row(tab, bc.A)).to_have_attribute("aria-current", "true")
    pf.expect_checked(tab, [bc.A], [bc.B])
    expect(pf.selected(tab, "board")).to_have_text("1 of 5 selected")
    pf.expect_attrs(bar.locator(cd("bar-action")), "data-action", ["state", "labels", "projects"])
    for hook in ("bar-state", "bar-toggle", "bar-menu"):
        expect(bar.locator(cd(hook))).to_have_count(0)

    tab.keyboard.press("j")
    tab.keyboard.press("x")

    pf.expect_checked(tab, [bc.A, bc.B])

    tab.keyboard.press("x")

    pf.expect_checked(tab, [bc.A], [bc.B])

    tab.keyboard.press("k")
    for _ in range(4):
        tab.keyboard.down("x")
    tab.keyboard.up("x")

    pf.expect_checked(tab, [], [bc.A, bc.B])
    expect(bar.locator(cd("bar-selected"))).to_have_count(0)
    expect(bar.locator(cd("bar-state", value="open"))).to_have_attribute("aria-pressed", "true")
    expect(bar.locator(cd("bar-toggle", toggle="blocked"))).to_be_visible()

    tab.goto(server.url(f"{BOARD}?layout=state"))
    expect(card(tab, bc.B)).to_be_visible()
    tab.keyboard.press("j")
    tab.keyboard.press("x")

    expect(card(tab, bc.B)).to_have_attribute("aria-current", "true")
    pf.expect_checked(tab, [bc.B], [bc.A, bc.C])
    expect(pf.selected(tab, "board")).to_have_text("1 of 3 selected")

    tab.keyboard.press("?")

    page_keys = pf.dialog(tab, "shortcuts").locator(cd("shortcut-section", page="project"))
    expect(page_keys.locator(cd("shortcut", keys="x"))).to_contain_text("select the row")
    expect(page_keys.locator(cd("shortcut", keys="Shift+J Shift+K"))).to_contain_text("move it down or up in its list")


def test_undo_of_issues_taken_out_of_the_project_puts_them_back_in_their_place(server, isolated, tab):
    path = seeded(isolated)
    original = sf.files_at(path)
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)
    pf.click_box(tab, bc.C)
    pf.click_box(tab, bc.B)
    projects = pf.open_action(tab, "board", "projects")
    expect(pf.choice(projects, bc.P)).to_have_attribute("aria-checked", "true")
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    pf.choice(projects, bc.P).click()
    out = pf.landed(tab, path, before)
    expect_rows(tab, [(bc.A, 0), (bc.X, 0)])
    assert sf.file_at(path, PROJECT) == bc.project_file([bc.A, bc.D, bc.X])[PROJECT]
    pf.toast(tab).locator(cd("toast-undo")).click()
    pf.landed(tab, path, out)

    expect_rows(tab, DEFAULT)
    forward = [sf.remove_change("project", bc.P, "issues", [bc.B]), sf.remove_change("project", bc.P, "issues", [bc.C])]
    # Each goes back before the item that followed it, the last taken out first, so that C is there when B needs it,
    # and each is made over the list its removal left.
    inverse = [
        listed_over(sf.add_change("project", bc.P, "issues", [bc.C], before=bc.D), [bc.A, bc.D, bc.X]),
        listed_over(sf.add_change("project", bc.P, "issues", [bc.B], before=bc.C), [bc.A, bc.C, bc.D, bc.X]),
    ]
    assert sent == [forward, inverse]
    assert sf.subjects(path, f"{before}..{sf.MAIN}") == [pf.subject(inverse), pf.subject(forward)]
    assert sf.files_at(path) == original


def test_a_move_and_a_drop_offer_undo(server, isolated, tab):
    path = seeded(isolated)
    original = sf.files_at(path)
    undo = pf.toast(tab).locator(cd("toast-undo"))
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)
    expect(grip(tab, bc.C)).to_be_visible()
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    pf.drag(tab, grip(tab, bc.C), row(tab, bc.A), at=0.25)
    reordered = pf.landed(tab, path, before)
    pf.expect_committed(tab, [PROJECT])
    undo.click()
    back = pf.landed(tab, path, reordered)

    expect_rows(tab, DEFAULT)
    assert sf.files_at(path) == original

    tab.goto(server.url(f"{BOARD}?layout=state"))
    expect(card(tab, bc.B)).to_be_visible()
    pf.drag(tab, by_card(tab, bc.B), column(tab, "todo"))
    dropped = pf.landed(tab, path, back)
    pf.expect_committed(tab, [f"issues/{bc.B}.md"])
    undo.click()
    pf.landed(tab, path, dropped)

    expect(column(tab, "proposed").locator(cd("board-card", name=bc.B))).to_be_visible()
    assert sent == [
        [moved(bc.C, bc.A)],
        [listed_over(moved(bc.C, bc.D), [bc.C, bc.A, bc.B, bc.D, bc.X])],
        [sf.set_change("issue", bc.B, "state", "todo", over="proposed")],
        [sf.set_change("issue", bc.B, "state", "proposed", over="todo")],
    ]
    assert sf.files_at(path) == original


# ==== the fixes after the reviews of the page

# What a drag that the board did not start, as a file from another program, sends to a column.
FOREIGN_DROP = """(col) => {
  const at = document.querySelector(`[data-cd=board-col][data-col="${col}"]`);
  for (const type of ["dragenter", "dragover", "drop"]) at.dispatchEvent(new DragEvent(type, {bubbles: true, cancelable: true, dataTransfer: new DataTransfer()}));
}"""


def middle(box) -> tuple[float, float]:
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def navigations(page) -> list[str]:
    """Every address the page sets out to load from now on."""
    found: list[str] = []
    page.on("request", lambda request: found.append(request.url) if request.is_navigation_request() else None)
    return found


def test_a_drop_the_board_did_not_start_writes_nothing_after_a_drag_a_redraw_cut_short(server, isolated, tab):
    path = seeded(isolated)
    tab.goto(server.url(f"{BOARD}?layout=state"))
    expect(by_card(tab, bc.B)).to_be_visible()
    start, over = by_card(tab, bc.B).bounding_box(), column(tab, "todo").bounding_box()
    assert start is not None and over is not None
    tab.mouse.move(*middle(start))
    tab.mouse.down()
    tab.mouse.move(over["x"] + over["width"] / 2, over["y"] + 40, steps=8)
    theirs = sf.hand_commit(path, bc.issue_file(bc.A, labels=["l1", "fresh"]), when=None)
    expect(card(tab, bc.A)).to_contain_text("fresh")
    tab.mouse.move(5, 5, steps=8)
    tab.mouse.up()
    sent = pf.sent_changes(tab)

    tab.evaluate(FOREIGN_DROP, "paused")
    # A drag the board starts, after which whatever the drop before it sent stands before its own.
    pf.drag(tab, by_card(tab, bc.C), column(tab, "paused"))

    pf.landed(tab, path, theirs)
    assert sent == [[sf.set_change("issue", bc.C, "state", "paused", over="in progress")]]
    assert sf.file_at(path, f"issues/{bc.B}.md") == bc.FILES[f"issues/{bc.B}.md"]


def test_a_card_another_writer_changed_during_its_drag_is_refused_on_the_drop_and_says_who(server, isolated, tab):
    path = seeded(isolated)
    tab.goto(server.url(f"{BOARD}?layout=state"))
    expect(by_card(tab, bc.A)).to_be_visible()
    start, over = by_card(tab, bc.A).bounding_box(), column(tab, "in progress").bounding_box()
    assert start is not None and over is not None
    tab.mouse.move(*middle(start))
    tab.mouse.down()
    tab.mouse.move(over["x"] + over["width"] / 2, over["y"] + over["height"] / 2, steps=8)
    theirs = sf.hand_commit(path, bc.issue_file(bc.A, state="paused"), when=None)
    expect(column(tab, "paused").locator(cd("board-card", name=bc.A))).to_be_visible()
    sent = pf.sent_changes(tab)

    tab.mouse.move(over["x"] + over["width"] / 2, over["y"] + over["height"] / 2 + 20, steps=4)
    tab.mouse.up()

    pf.until(lambda: tab.evaluate("true") and len(sent) == 1, what="the drop sent")
    # The drop is made over the state the card had when its drag began.
    assert sent == [[sf.set_change("issue", bc.A, "state", "in progress", over="todo")]]
    expect(pf.toast(tab)).to_contain_text(f"issues/{bc.A}.md")
    expect(pf.toast(tab)).to_contain_text(sf.HAND)
    assert sf.main(path) == theirs


def test_an_open_panel_of_actions_closes_when_the_board_is_left_empty(server, isolated, tab):
    path = seeded(isolated)
    sf.hand_commit(path, bc.project_file([bc.A, bc.B]))
    tab.goto(server.url(BOARD))
    expect_rows(tab, [(bc.A, 0), (bc.B, 0)])
    pf.click_box(tab, bc.A)
    pf.click_box(tab, bc.B)
    projects = pf.open_action(tab, "board", "projects")
    expect(pf.choice(projects, bc.P)).to_have_attribute("aria-checked", "true")
    before = sf.main(path)

    pf.choice(projects, bc.P).click()

    pf.landed(tab, path, before)
    expect(tab.locator(cd("empty"))).to_contain_text("The project names no issues yet.")
    expect(projects).to_have_count(0)


def test_shift_j_then_shift_k_before_the_board_is_read_again(server, isolated, tab):
    path = seeded(isolated)
    original = sf.files_at(path)
    b = row(tab, bc.B)
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)
    tab.keyboard.press("j")
    tab.keyboard.press("j")
    expect(b).to_have_attribute("aria-current", "true")
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    reads = pf.hold(tab, lambda method, url: method == "GET" and urlsplit(url).path == f"/api/projects/{bc.P}", count=1_000)

    tab.keyboard.press("Shift+J")
    down = pf.landed(tab, path, before)
    pf.until(lambda: tab.evaluate("true") and reads.seen >= 1, what="the board asked for again, and held")
    tab.keyboard.press("Shift+K")
    reads.release()

    expect_rows(tab, [(bc.A, 0), (bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.B, 0), (bc.X, 0)])
    expect(b).to_have_attribute("aria-current", "true")

    tab.keyboard.press("Shift+K")

    pf.landed(tab, path, down)
    expect_rows(tab, DEFAULT)
    assert sent == [[moved(bc.B, bc.D)], [moved(bc.B, bc.C)]]
    assert sf.files_at(path) == original


def test_the_undo_of_a_move_after_another_writer_reordered_the_list_writes_nothing_and_says_who(server, isolated, tab):
    path = seeded(isolated)
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)
    tab.keyboard.press("j")
    tab.keyboard.press("j")
    expect(row(tab, bc.B)).to_have_attribute("aria-current", "true")
    before = sf.main(path)
    tab.keyboard.press("Shift+J")
    pf.landed(tab, path, before)
    pf.expect_committed(tab, [PROJECT])
    undo = pf.toast(tab).locator(cd("toast-undo"))
    undo.hover()
    theirs = sf.hand_commit(path, bc.project_file([bc.A, bc.C, bc.D, bc.X, bc.B]), when=None)
    expect_rows(tab, [(bc.A, 0), (bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.X, 0), (bc.B, 0)])
    sent = pf.sent_changes(tab)

    undo.click()

    pf.until(lambda: tab.evaluate("true") and len(sent) == 1, what="the undo sent")
    assert sent == [[listed_over(moved(bc.B, bc.C), [bc.A, bc.C, bc.B, bc.D, bc.X])]]
    expect(pf.toast(tab)).to_contain_text(PROJECT)
    expect(pf.toast(tab)).to_contain_text(sf.HAND)
    assert sf.main(path) == theirs


def test_the_undo_of_a_removal_after_another_writer_reordered_the_list_writes_nothing_and_says_who(server, isolated, tab):
    path = seeded(isolated)
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)
    pf.click_box(tab, bc.B)
    projects = pf.open_action(tab, "board", "projects")
    expect(pf.choice(projects, bc.P)).to_have_attribute("aria-checked", "true")
    before = sf.main(path)
    pf.choice(projects, bc.P).click()
    pf.landed(tab, path, before)
    pf.expect_committed(tab, [PROJECT])
    undo = pf.toast(tab).locator(cd("toast-undo"))
    undo.hover()
    theirs = sf.hand_commit(path, bc.project_file([bc.C, bc.A, bc.D, bc.X]), when=None)
    expect_rows(tab, [(bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.A, 0), (bc.X, 0)])
    sent = pf.sent_changes(tab)

    undo.click()

    pf.until(lambda: tab.evaluate("true") and len(sent) == 1, what="the undo sent")
    assert sent == [[listed_over(sf.add_change("project", bc.P, "issues", [bc.B], before=bc.C), [bc.A, bc.C, bc.D, bc.X])]]
    expect(pf.toast(tab)).to_contain_text(PROJECT)
    expect(pf.toast(tab)).to_contain_text(sf.HAND)
    assert sf.main(path) == theirs


def test_accept_all_takes_the_proposed_issues_the_filters_show(server, isolated, tab):
    path = seeded(isolated)
    sf.hand_commit(path, bc.issue_file(bc.L, state="proposed"))
    original = sf.files_at(path)
    every = tab.locator(cd("accept-all"))
    tab.goto(server.url(f"{BOARD}?blocked=1"))
    expect_rows(tab, [(bc.B, 0)])
    expect(every).to_have_text("Accept the proposed one")
    expect(every).to_have_attribute("data-n", "1")
    sent = pf.sent_changes(tab)
    before = sf.main(path)

    every.click()

    pf.landed(tab, path, before)
    expect(every).to_have_count(0)
    assert sent == [[sf.set_change("issue", bc.B, "state", "todo", over="proposed")]]
    assert sf.files_at(path) == original | bc.issue_file(bc.B, state="todo")

    tab.goto(server.url(f"{BOARD}?label=l1"))

    expect_rows(tab, [(bc.A, 0), (bc.C, 0), (bc.C2, 1)])
    expect(every).to_have_count(0)


# ==== what the outside review found that no test pinned


def test_a_move_while_one_is_being_written_is_ignored(server, isolated, tab):
    path = seeded(isolated)
    original = sf.files_at(path)
    tab.goto(server.url(BOARD))
    expect_rows(tab, DEFAULT)
    tab.keyboard.press("j")
    tab.keyboard.press("j")
    expect(row(tab, bc.B)).to_have_attribute("aria-current", "true")
    sent = pf.sent_changes(tab)
    before = sf.main(path)
    held = pf.hold(tab, lambda method, url: method == "POST" and urlsplit(url).path in ("/api/changes", f"/api/projects/{bc.P}/issues"))

    tab.keyboard.press("Shift+J")
    pf.until(lambda: tab.evaluate("true") and held.seen >= 1, what="the move on its way, and held")
    tab.keyboard.press("Shift+J")
    held.release()

    down = pf.landed(tab, path, before)
    expect_rows(tab, [(bc.A, 0), (bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.B, 0), (bc.X, 0)])
    tab.keyboard.press("Shift+K")
    pf.landed(tab, path, down)
    assert sent == [[moved(bc.B, bc.D)], [moved(bc.B, bc.C)]]
    assert sf.files_at(path) == original


def test_a_click_at_the_end_of_a_drag_opens_nothing(server, isolated, tab):
    path = seeded(isolated)
    tab.goto(server.url(f"{BOARD}?layout=state"))
    expect(by_card(tab, bc.C)).to_be_visible()
    loads = navigations(tab)
    before = sf.main(path)

    # Each drag ends on what it began on, where a click would open the issue.
    pf.drag(tab, by_card(tab, bc.C), card(tab, bc.C), at=0.9)
    tab.locator(cd("board-layout", layout="order")).click()
    expect_rows(tab, DEFAULT)
    pf.drag(tab, grip(tab, bc.C), row(tab, bc.C), at=0.75)
    pf.drag(tab, grip(tab, bc.C), row(tab, bc.A), at=0.25)

    pf.landed(tab, path, before)
    expect_rows(tab, [(bc.C, 0), (bc.C2, 1), (bc.L, 2), (bc.C2, 3), (bc.A, 0), (bc.B, 0), (bc.X, 0)])
    assert sf.subjects(path, f"{before}..{sf.MAIN}") == [f"move {bc.C} in issues of project {bc.P}"]
    assert loads == []
