import { CoDuck as R } from "./core.js";
import { CoDuckTasks as T } from "./tasks.js";
import { NAV_OFFSET, HEAD_ROOM, PANE_OFFSET, POLL_MS, CONVERSATION, S, F, threadUrl, apiUrl, blobUrl, fileIndex, fileOf, isMd, cssEsc, docOf, newKey, getJson, markSeen, toast, threadById, draftById, composersOf } from "./state.js";
import { loadListing, pollListing, writeFilters, patchTitle, patchList, syncFilters, renderLists, renderList, setFilters, REVIEWS_KEYS, listKey } from "./list.js";
import { setProject, syncNoteEditor, saveNote, renderOverview, canChangeBase, renderModal, changeBase, renderChrome, fitTopbar, renderBody, renderReview, scroller, rerender, renderFailure, shownOf, reload, queued } from "./review.js";
import { closeDiagram, tabInDiagram, viewOf, fillCard, renderFiles } from "./files.js";
import { sitting, marked, messageNumbers, submitComposer, openNewComment, syncSubmit } from "./threads.js";
import { syncEditor } from "./edits.js";
import { tasksNow, taskOf, renderTaskMenu, changeTaskFile, dropTask, openTaskDialog, syncTaskDialog, confirmNewTask, confirmNewEpic, showTaskFile } from "./tasktab.js";
import { RUN, RUN_DIALOGS, runBlock, listRuns, refreshAllGo, fieldTextKey, followCaret } from "./runs.js";
import { loadRuntimes, choose, addTyped, saveSpec, saveKey } from "./picker.js";
import { ACT } from "./actions.js";
import { route, resolve, nothingHtml } from "./router.js";
import { mountShell, registerKeys, overPage } from "./shell.js";
import { listen } from "./ui.js";
import { watch, href } from "./things.js";
import * as Issues from "./issues.js";
import * as Issue from "./issue.js";
import * as Inbox from "./inbox.js";
import * as Projects from "./projects.js";
import * as Project from "./project.js";
import * as Products from "./products.js";
import * as Problems from "./problems.js";

export { flash, reveal, navigate, switchTab, gotoFile, gotoThread, copyLink, gotoDraft, taking, takingOn };

function flash(el) {
  el.classList.remove("flash");
  void el.offsetWidth;
  el.classList.add("flash");
}

// A target in a split pane is shown by bringing the split to the top of the column and the target near the top of
// its pane; the pane's other side follows by aligned scrolling.
function reveal(el, target) {
  const at = target || el;
  const outer = el.closest(".col, .ov");
  const pane = el.closest(".split-pane");
  if (pane && outer) {
    outer.scrollTop += pane.closest("[data-cd=file]").getBoundingClientRect().top - outer.getBoundingClientRect().top;
    pane.scrollTop += at.getBoundingClientRect().top - pane.getBoundingClientRect().top - PANE_OFFSET;
    const bottom = pane.getBoundingClientRect().bottom - 2 * PANE_OFFSET;
    if (el.getBoundingClientRect().top > bottom) pane.scrollTop += el.getBoundingClientRect().top - bottom;
  } else if (outer) outer.scrollTop += at.getBoundingClientRect().top - outer.getBoundingClientRect().top - NAV_OFFSET;
  flash(el);
}

// How far a target sits below the line where reading goes on: near the top of the column, or near the top of the
// split pane holding it while that pane is in view. Every target of a pane scrolled past is above, and every target
// of a pane further down is below, in the order of the pane's text.
function belowReading(el, col) {
  const view = col.getBoundingClientRect();
  const line = view.top + HEAD_ROOM;
  const top = el.getBoundingClientRect().top;
  const pane = el.closest(".split-pane");
  if (!pane) return top - line;
  const box = pane.getBoundingClientRect();
  const inPane = top - box.top + pane.scrollTop;
  if (box.bottom <= line) return -1e9 + inPane;
  if (box.top >= view.bottom) return box.top - line + inPane;
  return top - box.top - PANE_OFFSET;
}

const scrollState = (col, el) => `${col.scrollTop}/${el.closest(".split-pane") ? el.closest(".split-pane").scrollTop : ""}`;

// Steps on from the target shown last while nothing has scrolled, because that target is still the first one in view.
// Changes are in the Files tab; threads are stepped through in the tab shown, the description's on Overview.
function navigate(kind, dir) {
  if (kind === "change" && S.tab !== "files") switchTab("files");
  const col = scroller();
  const pos = document.getElementById("navpos");
  if (!col || !pos) return;
  const label = kind === "change" ? "change" : "thread";
  const els = Array.from(col.querySelectorAll(kind === "change" ? "[data-nav-change]" : "[data-nav-thread]")).filter((el) => el.getClientRects().length > 0);
  if (!els.length) {
    pos.textContent = `No ${label}s shown`;
    return;
  }
  const last = S.navLast && S.navLast.kind === kind && S.navLast.at === scrollState(col, S.navLast.el) ? els.indexOf(S.navLast.el) : -1;
  let idx;
  if (last >= 0) idx = last + dir;
  else if (dir > 0) idx = els.findIndex((el) => belowReading(el, col) + el.getBoundingClientRect().height > 0);
  else idx = els.findLastIndex((el) => belowReading(el, col) < 0);
  if (idx < 0 || idx >= els.length) {
    pos.textContent = dir > 0 ? `No more ${label}s below` : `No more ${label}s above`;
    return;
  }
  reveal(els[idx]);
  S.navLast = { kind, el: els[idx], at: scrollState(col, els[idx]) };
  pos.textContent = `${label.charAt(0).toUpperCase() + label.slice(1)} ${idx + 1} of ${els.length}`;
}

function switchTab(tab) {
  if (S.tab === tab) return;
  S.tab = tab;
  S.menu = null;
  S.tmenu = null;
  S.navLast = null;
  renderChrome();
  renderBody();
}

function gotoFile(path) {
  switchTab("files");
  const i = fileIndex(path);
  if (i < 0) return;
  if (S.fileClosed.has(path)) {
    S.fileClosed.delete(path);
    fillCard(i);
  }
  const card = document.getElementById(`card-${i}`);
  const col = document.getElementById("col");
  col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top - 12;
}

function gotoThread(id) {
  const t = threadById(id);
  if (!t || !t.anchor) return;
  S.threadOpen.set(id, true);
  showIn(t.anchor.path, () => document.getElementById(`thread-${id}`));
}

const threadEl = (id) => document.querySelector(`[data-cd=thread][data-thread="${cssEsc(id)}"]`);
function targetEl(to) {
  const box = threadEl(to.thread);
  return box && to.message != null ? box.querySelector(`[data-cd=message][data-number="${to.message}"]`) : box;
}

// Rule 58: what an address names shows where the review draws it, marked until the reader's next click or key.
// Whether the review holds it is read from the review, since what is held need not be drawn, as under an open
// editor; every review holds its conversation.
function openTarget(to) {
  const t = threadById(to.thread);
  if (!t && to.thread !== CONVERSATION) {
    S.missing = `This review holds no thread ${to.thread}.`;
    renderChrome();
    return;
  }
  const held = to.message == null || (to.message >= 1 && to.message <= messageNumbers(t).size);
  if (t) S.threadOpen.set(t.id, true);
  S.modal = null;
  renderModal();
  S.mark = held ? { thread: to.thread, message: to.message } : null;
  showIn(t && t.anchor ? docOf(t.anchor) : null, () => (held ? targetEl(to) : threadEl(to.thread)));
  if (held) return;
  S.missing = `Thread ${to.thread} of this review holds no comment ${to.message}.`;
  renderChrome();
}

function unmark() {
  if (!S.mark && !S.missing) return;
  S.mark = null;
  S.missing = null;
  for (const el of document.querySelectorAll(".addressed")) el.classList.remove("addressed");
  for (const el of document.querySelectorAll("[data-cd=address-missing]")) el.remove();
}

async function copyLink(path) {
  const address = location.origin + path;
  try {
    await navigator.clipboard.writeText(address);
  } catch {
    S.link = address;
    S.modal = "link";
    renderModal();
    const field = document.querySelector("[data-cd=link-field]");
    field.focus();
    field.select();
    return;
  }
  toast("Link copied");
}

function gotoDraft(id) {
  const d = draftById(id);
  if (d && d.anchor) showIn(d.anchor.path, () => document.querySelector(`[data-cd=draft][data-draft="${cssEsc(id)}"]`));
}

// Brings the tab that shows the file, or the description for null, and the element find gives into view.
function showIn(path, find) {
  if (path == null) {
    if (S.tab !== "overview") switchTab("overview");
    else renderOverview();
  } else {
    if (S.tab !== "files") switchTab("files");
    S.fileClosed.delete(path);
    if (fileIndex(path) >= 0) fillCard(fileIndex(path));
    else renderFiles();
  }
  const el = find();
  if (el) reveal(el);
}

// Headings in comments placed among a document's blocks have ids of their own, which a link to the document skips.
function showHeading(root, anchor) {
  const heading = root && anchor && Array.from(root.querySelectorAll("[id]")).find((el) => el.id === `user-content-${anchor}` && el.closest(".cd-md, .prose") === root);
  if (!heading) return;
  if (heading.closest(".modal")) heading.scrollIntoView({ block: "start" });
  else reveal(heading);
}

// A link to a heading of a changed Markdown file shows the file rendered, since its diff has no headings.
function openPath(path, anchor) {
  if (S.tab === "tasks" && (T.isTask(path) || T.isEpic(path)) && showTaskFile(path)) return;
  const f = fileOf(path);
  if (!f) return openBlob(path, anchor);
  S.modal = null;
  renderModal();
  if (anchor && isMd(f) && viewOf(f) === "diff") {
    S.view.set(path, "rendered");
    if (S.tab === "files") fillCard(fileIndex(path));
  }
  gotoFile(path);
  showHeading(document.querySelector(`#card-${fileIndex(path)} .ren-inner > .cd-md`), anchor);
}

async function openBlob(path, anchor) {
  const blob = { path, data: null, error: null };
  S.blob = blob;
  S.modal = "blob";
  renderModal();
  try {
    blob.data = await getJson(`${apiUrl(S.repo, S.number)}/blob?path=${encodeURIComponent(path)}`);
  } catch (err) {
    blob.error = err.message;
  }
  if (S.blob !== blob || S.modal !== "blob") return;
  renderModal();
  showHeading(document.querySelector("#overlay .modal-body > .cd-md"), anchor);
}

// Rule 63: a press on a line number and a move over others of its file and side take the lines between for a
// comment. The drag lives outside the page's markup, so a redraw while it is under way keeps it and its range.
let taking = null;
let escaped = false;
let swallow = false;
const EDGE = 40;
const takingOn = (path) => (taking && taking.moved && taking.path === path ? { side: taking.side, startLine: Math.min(taking.start, taking.end), endLine: Math.max(taking.start, taking.end) } : null);
const numberAt = (el) => (el && el.closest ? el.closest("[data-cd=line][data-act=line]") : null);
const cardOf = (path) => document.querySelector(`[data-cd=file][data-path="${cssEsc(path)}"]`);

// A file may be a thousand lines shown whole, so a drag marks the rows as the page would draw them by their
// classes alone: a row of the unified layouts by its line on the range's side, a side by side cell by its own.
function markRows(path, sel) {
  const card = cardOf(path);
  if (!card) return;
  const inside = (n) => !!sel && n != null && Number(n) >= sel.startLine && Number(n) <= sel.endLine;
  for (const tr of card.querySelectorAll("tr.ln:not(.pair)")) tr.classList.toggle("sel", inside(sel && tr.dataset[sel.side]));
  for (const td of card.querySelectorAll("tr.ln.pair td.num")) {
    const on = inside(sel && td.dataset[sel.side]);
    td.classList.toggle("sel", on);
    td.nextElementSibling.classList.toggle("sel", on);
  }
}
const markTaken = (path) => markRows(path, takingOn(path) || marked(S.comp.get(newKey(path))));

// What scrolls the drag's rows: the files column, or the split view's source pane.
function rowsBox(t) {
  const card = cardOf(t.path);
  const pane = t.split ? card && card.querySelector("[data-cd=split-source]") : scroller();
  if (!pane) return null;
  const box = pane.getBoundingClientRect();
  return { pane, top: box.top, bottom: box.bottom };
}

// The number of the drag's side at that height, or the nearest one where that side has none; the rows are in the
// order they show from top to bottom.
function lineAt(t, y) {
  const card = cardOf(t.path);
  const scope = card && (t.split ? card.querySelector("[data-cd=split-source]") : card);
  const cells = scope ? scope.querySelectorAll(`[data-cd=line][data-act=line][data-side="${t.side}"]`) : [];
  let lo = 0;
  let hi = cells.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (cells[mid].getBoundingClientRect().bottom <= y) lo = mid + 1;
    else hi = mid;
  }
  if (!cells.length) return null;
  if (lo === cells.length) return cells[lo - 1];
  if (lo === 0 || cells[lo].getBoundingClientRect().top <= y) return cells[lo];
  return y - cells[lo - 1].getBoundingClientRect().bottom < cells[lo].getBoundingClientRect().top - y ? cells[lo - 1] : cells[lo];
}

// Once a drag is under way only the pointer's height counts, kept inside what scrolls the rows, so that a hand that
// drifts off the narrow column of numbers loses nothing, and rows under a file's sticky head are still found.
function takeAt(y) {
  const t = taking;
  const box = rowsBox(t);
  const cell = box && lineAt(t, Math.min(Math.max(y, box.top + 1), box.bottom - 1));
  if (!cell) return;
  const n = Number(cell.dataset.line);
  if (n === t.end) return;
  t.end = n;
  t.moved = true;
  markTaken(t.path);
}

// Near the top or bottom of what scrolls the rows, or past it, they scroll faster the closer the pointer is to its
// edge, and the range follows.
function scrollNearEdge() {
  const t = taking;
  if (!t || t.raf) return;
  const step = () => {
    t.raf = 0;
    const box = taking === t && rowsBox(t);
    if (!box) return;
    const by = t.y < box.top + EDGE ? Math.max(t.y - box.top - EDGE, -EDGE) : t.y > box.bottom - EDGE ? Math.min(t.y - box.bottom + EDGE, EDGE) : 0;
    const before = box.pane.scrollTop;
    if (by) box.pane.scrollTop += Math.sign(by) * Math.max(1, Math.round(Math.abs(by) / 2));
    if (box.pane.scrollTop === before) return;
    takeAt(t.y);
    t.raf = requestAnimationFrame(step);
  };
  t.raf = requestAnimationFrame(step);
}

// The click that ends a drag, or a press given up with Escape or by the window losing focus, starts no comment of
// its own; a click comes in the same task as the release that makes it.
function swallowClick() {
  swallow = true;
  setTimeout(() => {
    swallow = false;
  });
}

// A read waiting on the drag goes on only after the click of its press has been handled: a press without a move is
// that click, which a read redrawing the rows first would lose.
function endTaking(cancelled) {
  const t = taking;
  taking = null;
  cancelAnimationFrame(t.raf);
  setTimeout(t.done);
  if (cancelled) {
    if (t.moved) markTaken(t.path);
    return;
  }
  if (!t.moved) return;
  swallowClick();
  openNewComment(t.path, { path: t.path, side: t.side, startLine: Math.min(t.start, t.end), endLine: Math.max(t.start, t.end), commit: t.side === "old" ? S.rv.mergeBase : S.rv.head });
}

document.addEventListener("mousedown", (e) => {
  if (taking) endTaking(true);
  escaped = false;
  const cell = !e.button && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey ? numberAt(e.target) : null;
  if (!cell) return;
  // A press that starts no text selection also keeps the focus where it is.
  e.preventDefault();
  let done;
  const ended = new Promise((resolve) => {
    done = resolve;
  });
  const n = Number(cell.dataset.line);
  taking = { path: cell.closest("[data-cd=file]").dataset.path, side: cell.dataset.side, split: !!cell.closest("[data-cd=split-source]"), start: n, end: n, moved: false, y: e.clientY, raf: 0, ended, done };
});
document.addEventListener("mousemove", (e) => {
  if (!taking) return;
  if (!(e.buttons & 1)) {
    endTaking(true);
    return;
  }
  taking.y = e.clientY;
  takeAt(e.clientY);
  scrollNearEdge();
});
document.addEventListener("mouseup", (e) => {
  if (e.button) return;
  if (taking) endTaking(false);
  else if (escaped) {
    escaped = false;
    swallowClick();
  }
});
window.addEventListener("blur", () => {
  if (!taking) return;
  endTaking(true);
  escaped = true;
});
window.addEventListener(
  "click",
  (e) => {
    if (!swallow) return;
    swallow = false;
    e.preventDefault();
    e.stopPropagation();
  },
  true,
);

document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-act]");
  const act = el ? el.dataset.act : null;
  if (S.menu && !["toggle-commits", "toggle-project"].includes(act) && !e.target.closest(".menu")) {
    S.menu = null;
    renderChrome();
  }
  if (S.tmenu && !["task-state-menu", "task-wait-menu"].includes(act) && !e.target.closest(".tk-menu")) {
    S.tmenu = null;
    renderTaskMenu();
  }
  if (act && ACT[act]) {
    ACT[act](el, e);
    return;
  }
  const row = e.target.closest("[data-cd=row]");
  const plain = !e.button && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && !String(window.getSelection());
  if (row && plain && !e.target.closest("a, button, input, select")) location.href = row.dataset.href;
});

document.addEventListener("submit", (e) => {
  if (!e.target.matches("[data-form=new-project]")) return;
  e.preventDefault();
  const name = S.projectText.trim();
  if (name) setProject(name);
});

document.addEventListener("change", (e) => {
  if (e.target.matches("[data-cd=filter-repo]")) setFilters({ repo: e.target.value });
  else if (e.target.matches("[data-cd=filter-project]")) setFilters({ project: e.target.value });
  else if (e.target.matches("[data-cd=run-choice]")) choose(JSON.parse(e.target.dataset.on), e.target.checked);
});

// The text field written in last, which a dialog of running gives the focus back to, as a click on Run takes it away.
document.addEventListener("focusin", (e) => {
  if (e.target.matches && e.target.matches("textarea, input[type=text]") && !RUN_DIALOGS.includes(S.modal)) RUN.lastField = e.target;
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) S.hides += 1;
  else if (S.repo) poll();
  else patchList();
});
window.addEventListener("pageshow", () => patchList());
// Rebuilding a select's options under the hand closes it, so a focused filter takes new choices when it lets go.
document.addEventListener("focusout", (e) => {
  if (e.target.matches && e.target.matches("[data-cd=filter-repo], [data-cd=filter-project]")) setTimeout(syncFilters);
});
window.addEventListener("storage", (e) => {
  if (e.key && !e.key.startsWith("coduck.seen.")) return;
  if (document.hidden) patchTitle();
  else patchList();
});

R.linkFiles(
  (path, anchor, review) => blobUrl(path, review) + (anchor ? `#${anchor}` : ""),
  (path, anchor) => {
    const m = path.match(/^(issues|projects|products)\/([^/]+)\.md$/);
    return m ? href({ issues: "issue", projects: "project", products: "product" }[m[1]], m[2]) + (anchor ? `#user-content-${anchor}` : "") : null;
  },
);
R.keepRunChoices((key, what) => (S.runChoices.get(key) || {})[what] || null);

// The capture runs before the click or key that may mark something new.
window.addEventListener("click", unmark, true);
window.addEventListener("keydown", unmark, true);

document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-thread-link]");
  if (!a || !S.rv || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  const to = R.threadAddress(a.getAttribute("href"));
  // The entry left keeps its view, which Back brings back.
  history.replaceState(viewNow(), "");
  history.pushState(null, "", threadUrl(to.thread, to.message));
  openTarget(to);
});

window.addEventListener("popstate", (e) => {
  if (S.diagram) closeDiagram();
  if (!S.rv) return;
  unmark();
  const to = R.threadAddress(location.href);
  if (e.state && e.state.tab) showView(e.state);
  else if (to) openTarget(to);
});

// An entry that holds a view holds the one the page is left with, for a load that comes back to it.
window.addEventListener("pagehide", () => {
  if (S.shown && history.state && history.state.tab) history.replaceState(viewNow(), "");
});

document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-path], a[data-anchor]");
  // On the list a link of a row's note opens its own review, so the browser follows it.
  if (!a || !S.rv || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  if (a.dataset.path == null) showHeading(a.closest(".cd-md, .prose"), a.dataset.anchor);
  else openPath(a.dataset.path, a.dataset.anchor);
});

document.addEventListener("input", (e) => {
  if (e.target.matches && e.target.matches("[data-cd=filter-text]")) {
    F.q = e.target.value;
    writeFilters();
    syncFilters();
    renderLists();
    return;
  }
  if (e.target.matches && e.target.matches("[data-cd=project-input]")) {
    S.projectText = e.target.value;
    return;
  }
  const hook = e.target.dataset ? e.target.dataset.cd : null;
  if (hook === "wait-find") {
    const q = e.target.value.trim().toLowerCase();
    for (const item of document.querySelectorAll("[data-cd=wait-choice]")) item.hidden = !!q && !item.dataset.find.includes(q);
    return;
  }
  if (S.tdialog && ["new-title", "new-path", "new-project", "summary-text"].includes(hook)) {
    const d = S.tdialog;
    if (hook === "new-title") {
      d.title = e.target.value;
      const v = tasksNow();
      if (d.kind === "task-new" && !d.pathTyped && v.board) {
        d.path = T.taskPathFor(v.board.epic, d.title);
        document.querySelector("#overlay [data-cd=new-path]").value = d.path;
      }
    } else if (hook === "new-path") {
      d.path = e.target.value.trim();
      d.pathTyped = true;
    } else if (hook === "new-project") d.project = e.target.value;
    else d.text = e.target.value;
    syncTaskDialog();
    return;
  }
  if (hook === "note-text" && S.noteEdit) {
    S.noteEdit.text = e.target.value;
    syncNoteEditor();
    return;
  }
  if (hook === "run-version" && RUN.pick) {
    RUN.pick.typed = e.target.value;
    return;
  }
  if (hook === "key-input" && RUN.keyAsk) {
    RUN.keyAsk.typed = e.target.value;
    return;
  }
  const field = { "spec-name": "name", "spec-python": "python", "spec-requirements": "requirements" }[hook];
  if (field && RUN.spec) {
    RUN.spec[field] = e.target.value;
    return;
  }
  if (e.target.matches && e.target.matches("[data-cd=base-input]")) {
    S.baseText = e.target.value;
    const go = document.querySelector("[data-cd=base-confirm]");
    if (go) go.disabled = !canChangeBase();
    return;
  }
  const ta = e.target.closest && e.target.closest("textarea[data-key]");
  const c = ta && S.comp.get(ta.dataset.key);
  if (!c) return;
  c.text = ta.value;
  if (c.kind === "file" || c.kind === "desc") syncEditor(ta, c);
  else syncSubmit(ta, c);
});

document.addEventListener("keydown", (e) => {
  if (taking && e.key === "Escape") {
    e.preventDefault();
    endTaking(true);
    escaped = true;
    return;
  }
  if (S.diagram) {
    if (e.key === "Escape") closeDiagram();
    if (e.key === "Tab") {
      e.preventDefault();
      tabInDiagram(S.diagram, e.shiftKey);
    }
    return;
  }
  if (e.key === "Escape") {
    if (S.modal) ACT["modal-close"]();
    else if (S.menu) {
      S.menu = null;
      renderChrome();
    } else if (S.tmenu) {
      S.tmenu = null;
      renderTaskMenu();
    } else if (S.task && S.tab === "tasks") ACT["task-close"]();
    return;
  }
  if (!S.rv) return;
  const typing = e.target.closest && e.target.closest("textarea, input, select, [contenteditable]");
  if (typing && e.key === "Enter" && e.target.matches("[data-cd=base-input]")) {
    e.preventDefault();
    changeBase();
    return;
  }
  if (typing && (e.ctrlKey || e.metaKey) && e.key === "Enter" && e.target.matches("[data-cd=note-text]")) {
    e.preventDefault();
    saveNote();
    return;
  }
  if (typing && e.key === "Enter" && e.target.dataset.cd in ENTER) {
    e.preventDefault();
    ENTER[e.target.dataset.cd](e.target);
    return;
  }
  // Rule 78: Shift Enter runs the block the caret is in, and anywhere else makes the line break it always made.
  if (typing && e.key === "Enter" && e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey && e.target.matches("textarea")) {
    const key = fieldTextKey(e.target);
    const index = key ? R.runBlockAt(e.target.value, e.target.selectionStart) : null;
    if (index != null) {
      e.preventDefault();
      runBlock(key, index);
      return;
    }
  }
  if (typing) {
    const ta = e.target.closest("textarea[data-key]");
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && ta && ta.dataset.key !== "summary") {
      e.preventDefault();
      submitComposer(ta.dataset.key);
    }
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey || S.modal || overPage()) return;
  const keys = { n: ["change", 1], p: ["change", -1], j: ["thread", 1], k: ["thread", -1] };
  const m = keys[e.key];
  if (!m) return;
  e.preventDefault();
  navigate(m[0], m[1]);
});

// Rule 80: the strip under a composer's text names the block its caret is in, wherever keys, the pointer or the page
// put the caret. Most browsers fire a text control's selection changes at the control; one that fires them at the
// document leaves the focused control to say where the caret went.
document.addEventListener("selectionchange", (e) => {
  const at = e.target.matches ? e.target : document.activeElement;
  if (at && at.matches("textarea[data-key]")) followCaret(at);
});

// What Enter does in a field of the Tasks tab.
const ENTER = {
  "add-task": (el) => {
    const v = tasksNow();
    const title = el.value.trim();
    if (!title || !v.board) return;
    el.value = "";
    openTaskDialog({ kind: "task-new", epic: v.board.epic.path, title, path: T.taskPathFor(v.board.epic, title), pathTyped: false }, "new-title");
  },
  "new-title": () => (S.tdialog && S.tdialog.kind === "task-new" ? confirmNewTask() : confirmNewEpic()),
  "new-path": () => (S.tdialog && S.tdialog.kind === "task-new" ? confirmNewTask() : confirmNewEpic()),
  "new-project": () => confirmNewEpic(),
  "pr-input": (el) => {
    const ref = el.value.trim();
    if (!T.PULL_REQUEST.test(ref)) {
      toast("A pull request is written as owner/repo#N.");
      return;
    }
    const t = taskOf(tasksNow(), el.dataset.path);
    if (t && t.requests.some((r) => r.raw === ref)) {
      toast(`${ref} is listed already.`);
      return;
    }
    el.value = "";
    changeTaskFile(el.dataset.path, (text) => T.changeList(text, "pull-requests", ref, true));
  },
  "wait-find": () => {
    const first = Array.from(document.querySelectorAll("[data-cd=wait-choice]")).find((item) => !item.hidden);
    if (first) first.click();
  },
  "run-version": () => addTyped(),
  "key-input": () => saveKey(),
  "spec-name": () => saveSpec(false, false),
  "spec-python": () => saveSpec(false, false),
};

const taskItem = (target) => (target.closest ? target.closest("[data-cd=task-item]") : null);
document.addEventListener("dragstart", (e) => {
  const item = taskItem(e.target);
  if (!item || !item.draggable) return;
  S.drag = item.dataset.task;
  e.dataTransfer.effectAllowed = "move";
  e.dataTransfer.setData("text/plain", S.drag);
  item.classList.add("dragging");
});
document.addEventListener("dragover", (e) => {
  const item = S.drag && taskItem(e.target);
  if (!item) return;
  e.preventDefault();
  for (const el of document.querySelectorAll(".tk-item.over")) if (el !== item) el.classList.remove("over");
  item.classList.add("over");
});
document.addEventListener("dragend", () => {
  S.drag = null;
  for (const el of document.querySelectorAll(".tk-item.over, .tk-item.dragging")) el.classList.remove("over", "dragging");
});
document.addEventListener("drop", (e) => {
  const item = S.drag && taskItem(e.target);
  if (!item) return;
  e.preventDefault();
  const task = S.drag;
  S.drag = null;
  dropTask(task, item.dataset.task);
});

window.addEventListener("resize", fitTopbar);

// The poll is the one place the pair is written: only a tab that stayed visible while it learned that it shows what
// is current may write, so that an older tab never writes an older pair over a newer one.
async function poll() {
  if (S.busy || document.hidden) return;
  if (!S.shown) {
    if (S.failed) recover();
    return;
  }
  const hides = S.hides;
  listRuns();
  try {
    const now = await getJson(`${apiUrl(S.repo, S.number)}/version`);
    if (S.busy) return;
    if (S.stale || shownOf(now, now.drafts) !== S.seen) {
      await queued(async () => {
        const shownBefore = shownState();
        await reload();
        if (shownState() !== shownBefore) rerender();
      });
    }
    if (!document.hidden && S.hides === hides && !S.stale) markSeen();
  } catch {
    // The next poll tries again; a server that is down for a moment loses the page nothing.
  }
}

const shownState = () => JSON.stringify([S.seen, S.files.map((f) => f.error || null), S.tasks && [S.tasks.head, S.tasks.error || null], composersOf("comment", () => true).map((c) => !!sitting(c))]);

async function recover() {
  try {
    await queued(reload);
  } catch {
    return;
  }
  if (!S.failed) return;
  S.failed = false;
  firstRender();
}

function viewNow() {
  const scroll = scroller();
  return { tab: S.tab, top: scroll ? scroll.scrollTop : 0 };
}

function showView(view) {
  switchTab(view.tab);
  const scroll = scroller();
  if (scroll) scroll.scrollTop = view.top;
}

// A load that comes back to an entry of the history shows the view the entry holds.
function firstRender() {
  renderReview();
  if (history.state && history.state.tab) showView(history.state);
  else {
    if (S.address) openPath(...S.address);
    if (S.target) openTarget(S.target);
  }
  poll();
  loadRuntimes().then(refreshAllGo);
}

// In the order the shortcuts dialog lists the keys of the other pages.
const VIEWS = { projects: Projects, project: Project, issues: Issues, issue: Issue, inbox: Inbox, products: Products, problems: Problems };
const REVIEW_KEYS = { title: "A review", rows: [["n p", "the next or the previous change"], ["j k", "the next or the previous thread"]] };
const TITLES = { issues: "Issues", issue: "Issue", inbox: "Inbox", projects: "Projects", project: "Project", products: "Products", product: "Product", problems: "Problems" };

// The address picks the one view this load shows, under the app bar of every page.
async function start() {
  const at = route();
  registerKeys("reviews", REVIEWS_KEYS, listKey);
  if (at.view === "review") registerKeys("review", REVIEW_KEYS);
  for (const [id, view] of Object.entries(VIEWS)) if (view.keys && id !== at.view) registerKeys(id, view.keys);
  mountShell(at.nav, at.page);
  if (at.view === "reviews") startList();
  else if (at.view === "review") startReview(at.params.thread, at.params.review);
  else startView(at);
}

async function startView(at) {
  const app = document.getElementById("app");
  app.innerHTML = `<main class="ck-main" id="ck-main" data-view="${at.view}"></main>`;
  const root = app.firstElementChild;
  listen(root);
  setInterval(() => {
    if (!document.hidden) pollListing();
  }, POLL_MS);
  loadListing().catch(() => {});
  document.title = `${TITLES[at.page] || "Nothing here"}: CoDuck`;
  if (at.view === "nothing") {
    root.innerHTML = nothingHtml();
    return;
  }
  const view = VIEWS[at.view];
  const params = { ...at.params };
  if (at.kind) {
    params.name = await resolve(at.kind, params.name, root, at.tail);
    if (!params.name) return;
  }
  registerKeys(at.page, view.keys, view.key);
  view.mount(root, params);
  watch((change) => view.refresh(change));
}

async function startList() {
  renderList();
  setInterval(pollListing, POLL_MS);
  try {
    await loadListing();
  } catch (err) {
    S.listNotice = err.message;
    renderLists();
  }
}

async function startReview(to, m) {
  S.repo = to ? to.repo : decodeURIComponent(m[1]);
  S.number = to ? to.number : Number(m[2]);
  S.address = m && m[3] ? [R.decoded(m[3]), R.decoded(location.hash.slice(1))] : null;
  S.target = to;
  R.showReview({ repo: S.repo, number: S.number });
  setInterval(() => {
    poll();
    pollListing();
  }, POLL_MS);
  loadListing().catch(() => {});
  try {
    await reload();
    firstRender();
  } catch (err) {
    renderFailure(err);
  }
}

start();
