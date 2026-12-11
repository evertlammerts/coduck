"""What the page tests of the relation and of a description changed on both sides share, rules 460 to 464 and 473 to
476: a server whose sync takes no turns, for a branch here ahead of its recorded head that a turn would record; a
review whose branch here stands to its recorded head in each relation; a clone's record of the remote branch in each
branch relation; the mark, the sentence and Record this head of a review's page with the words the rules give them;
the descriptions a conflict is made of; the editor of the description; and what the page sends and is answered, in
their order."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Locator, Page

import gitfixtures as g
import gitstarts as gs
import landingcases as lc
import reviewpage as rp
import syncfixtures as sync
from pagefixtures import cd

FIFTH = {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}
OTHER_FIFTH = {"notes.txt": g.NOTES_ON_BRANCH + "zeta\n"}
# The branch of a review whose clone this machine loses, and the title it is opened under.
LOST = "lost"
LOST_TITLE = "Add a file this machine loses"


# ==== the review and how the code here stands to its recorded head


def quiet(start_server):
    """A server whose sync takes no turn, so that a branch here that moved ahead of the recorded head stays unrecorded
    while the test reads it (rule 354)."""
    return start_server(argv=gs.quiet_server())


# The relations of rule 355 a review is arranged in, and the server each needs: a turn of the sync records a branch
# that moved ahead, and a head where the record holds none, so those two take a quiet one.
QUIET = ("ahead", "unrecorded")


def started(case: str, start_server):
    return quiet(start_server) if case in QUIET else start_server()


@dataclass(frozen=True)
class Arranged:
    """A review and the two heads its relation is read from: the branch's head here, None where this machine lacks
    the branch, and the head its record holds, None where it holds none."""

    name: str
    shown: str | None
    recorded: str | None


def arranged(case: str, repo: g.Repo, coduck, note, server, isolated) -> Arranged:
    """The review of the demo repo's branch with the branch here moved so that it stands to the recorded head as case
    says, ahead, behind, diverged or unrecorded (a record that holds no head, with the branch here), or a review of a
    branch this machine lost, none; each in a way no turn of the sync records but ahead and unrecorded, which take a
    quiet server."""
    if case == "none":
        name, head = lost_review(repo, coduck, note)
        return Arranged(name, None, head)
    name = rp.opened(coduck, repo.worktree, note)
    first = g.head(repo.worktree)
    if case == "ahead":
        return Arranged(name, g.commit_files(repo.worktree, FIFTH, "Add a fifth note"), first)
    if case == "behind":
        later = g.commit_files(repo.worktree, FIFTH, "Add a fifth note")
        assert sync.head_first(server, name) == later
        return Arranged(name, g.drop_last_commit(repo.worktree), later)
    if case == "diverged":
        return Arranged(name, g.replace_last_commit(repo.worktree, {"extra.txt": "extra\n"}, "Add a file"), first)
    if case == "unrecorded":
        g.rewrite_review(rp.store(isolated), name, rp.kept(isolated, name).review | {"head": None, "mergeBase": None})
        return Arranged(name, first, None)
    raise ValueError(case)


def lost_review(repo: g.Repo, coduck, note) -> tuple[str, str]:
    """A review of a branch that this machine then loses, its worktree, its branch and its commits gone; answers its
    name and its recorded head."""
    worktree = g.branch_worktree(repo, LOST, {"lost.txt": "lost\n"}, LOST_TITLE)
    name = rp.opened(coduck, worktree, note, f"# {LOST_TITLE}\n")
    head = g.head(worktree)
    g.remove_worktree(repo, worktree)
    g.delete_branch(repo.root, LOST)
    g.prune_unreachable(repo.root)
    return name, head


def short(sha: str | None) -> str:
    assert sha is not None
    return sha[:7]


# Rule 460: the words of the mark by the relation, and by the branch relation where the relation is same.
WORDS = {"none": "No code here", "behind": "Behind the recorded head", "diverged": "Not the recorded head", "ahead": "Head not recorded yet"}
BRANCH_WORDS = {"behind": "Remote branch is ahead", "diverged": "Remote branch parted"}


def sentence_of(case: str, shown: str | None, recorded: str | None) -> str:
    """Rule 461: the sentence of the branch line for the relation case, its commits by their first seven digits;
    unrecorded is the relation none of a record that holds no head."""
    c, r = (None if shown is None else shown[:7]), (None if recorded is None else recorded[:7])
    return {
        "ahead": f"The branch here is at {c}, after the recorded head {r}. The review reads {r} until the head is recorded, which the server does within seconds.",
        "behind": f"The branch here is at {c}, before the recorded head {r}. Fetch the branch to read what the review records.",
        "diverged": f"The branch here is at {c}, which is neither the recorded head {r} nor after it, as after a rebase. The review reads {r}.",
        "none": f"No clone of this machine holds the recorded head {r}, so the review shows no changes.",
        "unrecorded": "The review has no recorded head yet; the server records the branch's head within seconds.",
    }[case]


def refusal(words: str) -> re.Pattern:
    """The words of a refusal as the view gives them, which may stand at the start of a sentence with a capital."""
    return re.compile(f"[{re.escape(words[0].upper())}{re.escape(words[0])}]{re.escape(words[1:])}")


def remote_branch_at(clone: Path, head: str, relation: int) -> str:
    """Sets the clone's record of the remote branch, origin/BRANCH, so that the head given stands to it in the branch
    relation given, rule 366: 1 at the head; 2 at a commit on it, as one pushed from another clone; 3 at the commit
    before it; 4 at a commit beside it on that one. Answers that commit."""
    before = g.commit_of(clone, f"{head}~1")
    target = {1: head, 3: before}.get(relation)
    if target is None:
        on = head if relation == 2 else before
        tree = g.git(clone, "rev-parse", f"{on}^{{tree}}").strip()
        target = g.git(clone, "commit-tree", tree, "-p", on, "-m", "Pushed to the branch from another clone").strip()
    g.fetched(clone, f"origin/{g.BRANCH}", target)
    return target


# ==== the page of the review


def mark(page: Page) -> Locator:
    """The mark of rule 460 in the review's first line."""
    return rp.head(page).locator(cd("review-relation"))


def sentence(page: Page) -> Locator:
    """The sentence of rule 461, from 1.7.0 a line of its own in the head under the line of the branch."""
    return rp.facts(page).locator(cd("branch-relation"))


def record_button(page: Page) -> Locator:
    return rp.facts(page).locator(cd("record-head"))


def shown_words(locator: Locator) -> str:
    """The text the element shows, without what is hidden, its white space joined."""
    return " ".join(locator.evaluate("(el) => el.innerText").split())


def relation_marks(scope: Locator) -> Locator:
    """The marks of rule 464 inside the scope, each in the pill of a review's state."""
    return scope.locator(f"{cd('review-state')} {cd('relation-mark')}")


def post_dialog(page: Page) -> Locator:
    return page.locator('[role=dialog][aria-label="Post your review"]')


def verdict(page: Page, which: str) -> Locator:
    return post_dialog(page).locator(cd("verdict", verdict=which))


def open_post(page: Page) -> Locator:
    """Opens the dialog of Post all and answers it."""
    rp.head(page).locator(cd("post-all")).click()
    dialog = post_dialog(page)
    dialog.wait_for()
    return dialog


def summary(page: Page) -> Locator:
    return post_dialog(page).locator(f"{cd('composer')} textarea")


def sending(scope: Locator, *hooks: str) -> bool:
    """Whether one of the elements of the hooks in the scope, a composer or its control, carries the state sending of
    rule 488."""
    return scope.locator(", ".join(f'{cd(hook)}[data-state="sending"]' for hook in hooks)).count() > 0


# A watch of the toast that notes, each time its words change, the words and whether the text given stands then in
# the elements of the selector given, so that a test can tell what was drawn before the toast said its words.
TOAST_SEEN = """([selector, text]) => {
  window.coduckToasts = [];
  const toast = document.getElementById("toast");
  new MutationObserver(() => {
    const drawn = [...document.querySelectorAll(selector)].some((el) => el.textContent.includes(text));
    window.coduckToasts.push([toast.textContent, drawn]);
  }).observe(toast, { childList: true, characterData: true, subtree: true });
}"""


def watch_toast(page: Page, selector: str, text: str) -> None:
    page.evaluate(TOAST_SEEN, [selector, text])


def toasts(page: Page) -> list[list]:
    """Every change of the toast's words noted since watch_toast, with whether the text stood drawn then."""
    return page.evaluate("() => window.coduckToasts")


# ==== a description changed on both sides, rules 473 to 476


# The descriptions of tests/landingcases.py under a heading of their own, so that the review keeps one title and a
# conflict stands after the first line; git's merged text keeps the heading in front of each.
HEADING = "# Read the record\n\n"
DESCRIPTION = HEADING + lc.DESCRIPTION
NEW = HEADING + lc.NEW_DESCRIPTION
OTHER = HEADING + lc.OTHER_DESCRIPTION
MERGED = HEADING + lc.MERGED_DESCRIPTION
RIVAL = HEADING + lc.RIVAL_DESCRIPTION
CONFLICT = HEADING + lc.CONFLICT
# Where the caret of the mending editor stands: at the first marker.
FIRST_MARKER = len(HEADING)
# This instance's change written with Markdown in it, and the conflict it makes with RIVAL.
BOLD = NEW.replace("ref, once.", "ref, **once**.")
BOLD_CONFLICT = CONFLICT.replace("ref, once.", "ref, **once**.")
# A text the reader mends a conflict of NEW and RIVAL into.
MENDED = HEADING + "Read the record of a review from its ref, once, at each turn.\nKeep the head it recorded.\nSay when the base is gone.\n"
# A second change of the reader's that touches the first line alone, and its clean merge with OTHER.
AGAIN = HEADING + "Read the record of a review from its ref, once and for all.\nKeep the head it recorded.\nSay when the base is gone.\n"
AGAIN_MERGED = HEADING + "Read the record of a review from its ref, once and for all.\nKeep the head it recorded.\nSay when the base or the head is gone.\n"

STRIP = (
    "The description changed while you edited it, in the same lines. Your lines stand between <<<<<<< this instance and =======, "
    "the other change's between ======= and >>>>>>> the remote. Keep the lines you want and take the three marker lines out; "
    "saving makes the text the description."
)
SAVE_WAITS = "Save waits until the markers are out."
POST_CONFLICT = "The description changed since you drafted yours, in the same lines. Mend your draft, then post."
HELD_LINE = re.compile(r"Your change of the description, written here at .+, did not land:\s*a change at the remote touched the same lines\.")


def editor(page: Page) -> Locator:
    """The editor of the description, on the card of Overview."""
    return page.locator(".desc-card").locator(cd("editor"))


def editor_text(page: Page) -> Locator:
    return editor(page).locator("textarea")


def save_button(page: Page) -> Locator:
    return page.locator(".desc-card").locator(cd("editor-save"))


def strip(page: Page) -> Locator:
    """The strip of rule 473 above the panes of the mending editor."""
    return page.locator(".desc-card").locator(cd("describe-conflict"))


def drawn_description(page: Page) -> Locator:
    """The description as the card of Overview renders it."""
    return page.locator(".desc-card .desc-inner")


def edit_description(page: Page) -> None:
    """Opens the editor of the description, or of the drafted description where one is drafted."""
    page.locator(cd("edit-description")).click()
    editor_text(page).wait_for()


def caret(locator: Locator) -> list[int]:
    return locator.evaluate("(el) => [el.selectionStart, el.selectionEnd]")


# ==== what the page sends and is answered


def sent(page: Page, method: str, ending: str) -> list[dict]:
    """The bodies of the requests of the method the page sends from now on to an address whose path ends so, in the
    order sent, an empty one for a request without a body."""
    found: list[dict] = []
    page.on("request", lambda request: found.append(request.post_data_json or {}) if request.method == method and urlsplit(request.url).path.endswith(ending) else None)
    return found


def exchanges(page: Page) -> list[tuple[str, str, str]]:
    """Every request the page sends and every answer it is given from now on, in their order, as asked or answered,
    the method and the path."""
    found: list[tuple[str, str, str]] = []
    page.on("request", lambda request: found.append(("asked", request.method, urlsplit(request.url).path)))
    page.on("response", lambda answer: found.append(("answered", answer.request.method, urlsplit(answer.url).path)))
    return found
