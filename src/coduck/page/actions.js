import { CoDuckTasks as T } from "./tasks.js";
import { S, threadUrl, fileIndex, docOf, newKey, send, toast, modeNow, threadById, draftById, firstEvent, toggle } from "./state.js";
import { renderLists, setFilters, removeRepo } from "./list.js";
import { setProject, openNoteEditor, saveNote, removeNote, renderNotes, renderModal, changeBase, focusBaseInput, markDone, focusDone, focusMenuButton, renderChrome, rerender, focusComposer, refreshPlace, write, act, syncFinish, hidePush, showPushed } from "./review.js";
import { openDiagram, closeDiagram, fitDiagram, fillCard, renderTree, showFromBadge, setFile } from "./files.js";
import { marked, draftContext, composer, seen, submitComposer, openNewComment, insertSuggestion, copyCode, replaceComposer, placeOfComposer, postAll } from "./threads.js";
import { saveEditor, openFileEditor, openDescriptionEditor } from "./edits.js";
import { tasksNow, taskOf, openTaskMenu, shownText, changeTaskFile, stepTask, openTaskDialog, sendDialog, confirmNewTask, confirmNewEpic, showTaskFile } from "./tasktab.js";
import { copyOutput, chooseRun, RUN, RUN_DIALOGS, STOPPED_BY_SAVE, branchOwns, refreshScript, refreshBatch, runBlock, confirmRun, answeredYes, cancelRun, closeText, abandonRuns, postReply, keepAsEdit, cancelOther, insertBlock, showPart } from "./runs.js";
import { loadRuntimes, chosenFor, closeRunDialog, openPicker, pickedScript, addTyped, openSpec, saveSpec, saveKey, giveUpKey } from "./picker.js";
import { navigate, switchTab, gotoFile, gotoThread, copyLink, gotoDraft } from "./app.js";

export { ACT };

// Run and its picker stand on a drawn block, and in the Write tab of a composer for the block the caret is in.
const RUNS_FROM = "[data-cd=runnable], [data-cd=run-at-caret]";

const ACT = {
  tab: (el) => switchTab(el.dataset.tab),
  "task-open": (el) => showTaskFile(el.dataset.path),
  "task-close": () => {
    S.task = null;
    rerender();
  },
  "epic-choose": (el) => {
    S.epic = el.dataset.path;
    S.task = null;
    rerender();
  },
  "task-state-menu": (el) => openTaskMenu("state", el),
  "task-wait-menu": (el) => openTaskMenu("wait", el),
  "task-set-state": (el) => changeTaskFile(el.dataset.path, (text) => T.setValue(text, "state", el.dataset.state)),
  "task-wait-add": (el) => changeTaskFile(el.dataset.task, (text) => T.changeList(text, "waits-for", T.relPath(el.dataset.task, el.dataset.path), true)),
  "task-wait-remove": (el) => changeTaskFile(el.dataset.task, (text) => T.changeList(text, "waits-for", el.dataset.raw, false)),
  "task-pr-remove": (el) => changeTaskFile(el.dataset.path, (text) => T.changeList(text, "pull-requests", el.dataset.pr, false)),
  tick: (el) => {
    const line = Number(el.dataset.line);
    const checked = el.checked;
    const shown = shownText(tasksNow(), el.dataset.path);
    changeTaskFile(el.dataset.path, (text) => {
      const next = T.tick(text, line, checked, shown === undefined ? null : shown);
      if (next == null) toast("The file changed before the box could be ticked; tick it again.");
      return next;
    });
  },
  "task-up": (el) => stepTask(el.dataset.path, -1),
  "task-down": (el) => stepTask(el.dataset.path, 1),
  "task-summary-open": (el) => {
    const t = taskOf(tasksNow(), el.dataset.path);
    const v = tasksNow();
    const summary = t && t.item ? t.item.summary : "";
    if (v.board) openTaskDialog({ kind: "task-summary", epic: v.board.epic.path, path: el.dataset.path, text: summary, opened: summary, by: branchOwns() }, "summary-text");
  },
  "task-summary-save": () => {
    const d = S.tdialog;
    if (!d || d.kind !== "task-summary") return;
    const stopped = abandonRuns(JSON.stringify(["tdialog"]));
    sendDialog((v) => {
      if (!v.board || v.board.epic.path !== d.epic || !v.board.by.has(d.path)) throw new Error("The task is no longer a task of this epic, so the summary has no place to go.");
      return [{ path: v.board.epic.path, text: T.setSummary(v.board.epic, d.path, d.text) }].filter((c) => c.text != null);
    }, null, stopped ? STOPPED_BY_SAVE : null);
  },
  "task-new-confirm": () => confirmNewTask(),
  "epic-new-open": () => openTaskDialog({ kind: "epic-new", path: "", title: "", project: S.rv.review.project || "" }, "new-path"),
  "epic-new-confirm": () => confirmNewEpic(),
  "task-delete-open": (el) => {
    const v = tasksNow();
    openTaskDialog({ kind: "task-delete", epic: v.board ? v.board.epic.path : null, path: el.dataset.path }, "delete-confirm");
  },
  "task-delete-confirm": () => {
    const d = S.tdialog;
    if (!d || d.kind !== "task-delete") return;
    sendDialog(
      (v) => {
        if ((v.board ? v.board.epic.path : null) !== d.epic) throw new Error("The epic shown is no longer the one this was opened on; close this and delete the task from the epic shown now.");
        const epic = v.board && v.board.by.has(d.path) ? [{ path: v.board.epic.path, text: T.removeItem(v.board.epic, d.path) }] : [];
        if (!epic.length && !v.lay.files.has(d.path)) throw new Error(`${d.path} is gone from the branch already.`);
        return [...epic, { path: d.path, text: null }];
      },
      () => {
        if (S.task === d.path) S.task = null;
      },
    );
  },
  "task-edit-text": (el) => openFileEditor(el.dataset.path),

  "copy-thread-link": (el) => copyLink(threadUrl(el.dataset.thread)),
  "copy-link": (el, e) => {
    if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    copyLink(el.getAttribute("href"));
  },
  // The block itself is the drawing, where a click that ends a selection of its text opens nothing.
  "enlarge-diagram": (el) => {
    if (el.matches(".cd-mermaid") && String(window.getSelection())) return;
    openDiagram(el.closest(".cd-mermaid"));
  },
  "run-view": (el) => chooseRun(el.closest("[data-cd=outputs]"), "view", el.dataset.view),
  "run-as": (el) => chooseRun(el.closest("[data-cd=output]"), "as", el.dataset.as),
  "run-fold": (el) => {
    const folded = el.closest("[data-fold]");
    chooseRun(folded, "fold", folded.dataset.fold === "open" ? "shut" : "open");
  },
  "run-copy": (el) => copyOutput(el.dataset.text),
  "run-part": (el) => showPart(el),
  "run-block": (el) => {
    const block = el.closest(RUNS_FROM);
    if (block && block.dataset.textKey) runBlock(block.dataset.textKey, Number(block.dataset.index));
  },
  "run-pick": (el) => {
    const block = el.closest(RUNS_FROM);
    if (block && block.dataset.textKey) openPicker(block.dataset.textKey, Number(block.dataset.index));
  },
  "run-look": () => {
    RUN.runtimes = null;
    renderModal();
    loadRuntimes().then(() => {
      renderModal();
      const s = pickedScript();
      if (s) refreshScript(s.textKey, s.kind, s.name, s.block.index);
    });
  },
  "run-version-add": () => addTyped(),
  "run-start": () => {
    const s = pickedScript();
    if (!s) return;
    const configs = chosenFor(s.id, s.kind, s.block.outputs);
    if (!configs.length) return;
    closeRunDialog();
    confirmRun(s, configs);
  },
  "run-cancel": (el) => {
    const batch = RUN.batches.get(el.dataset.batch);
    if (batch) cancelRun(batch, Number(el.dataset.n));
  },
  "run-discard": (el) => {
    const batch = RUN.batches.get(el.dataset.batch);
    if (!batch || batch.active) return;
    RUN.batches.delete(batch.id);
    refreshBatch(batch);
  },
  "run-reply": (el) => {
    const batch = RUN.batches.get(el.dataset.batch);
    if (batch && batch.result && batch.reply) postReply(batch);
  },
  "run-keep": (el) => {
    const batch = RUN.batches.get(el.dataset.batch);
    if (batch && batch.result && batch.path) keepAsEdit(batch);
  },
  "spec-new": () => openSpec(null),
  "spec-change": (el, e) => {
    e.preventDefault();
    const spec = S.rv.specs.find((x) => x.id === el.dataset.spec);
    if (spec) openSpec(spec);
  },
  "spec-back": () => {
    RUN.spec = null;
    if (RUN.pick) {
      S.modal = "run-pick";
      renderModal();
    } else closeRunDialog();
  },
  "spec-save": () => saveSpec(false, false),
  "spec-save-run": () => saveSpec(false, true),
  "spec-remove": () => saveSpec(true, false),
  "trust-run": () => answeredYes(),
  "key-save": () => saveKey(),
  "other-cancel": (el) => cancelOther(el.dataset.run),
  "cmp-block": (el) => insertBlock(el.dataset.key, el.dataset.kind),
  "diagram-fit": () => fitDiagram(S.diagram),
  "diagram-close": () => closeDiagram(),
  "diagram-bg": () => {
    if (S.diagram.pressedOutside && S.diagram.releasedOutside) closeDiagram();
  },
  "toggle-reviews": () => {
    S.menu = S.menu === "reviews" ? null : "reviews";
    renderChrome();
    focusMenuButton();
  },
  // The panel closes as the page itself goes, so that a page brought back by the browser shows it closed; a row
  // opened in another tab leaves it open.
  "follow-menu": (el, e) => {
    if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    S.menu = null;
    renderChrome();
  },
  "toggle-commits": () => {
    S.menu = S.menu === "commits" ? null : "commits";
    renderChrome();
  },
  "toggle-tree": () => {
    S.treeOpen = !S.treeOpen;
    renderChrome();
    renderTree();
  },
  "toggle-dir": (el) => {
    toggle(S.dirClosed, el.dataset.dir);
    renderTree();
  },
  "goto-file": (el) => gotoFile(el.dataset.path),
  "goto-thread": (el) => gotoThread(el.dataset.id),
  "note-add": () => openNoteEditor(null),
  "note-edit": (el) => {
    const n = S.rv.notes.find((x) => x.id === el.dataset.id);
    if (n) openNoteEditor(n);
  },
  "note-save": () => saveNote(),
  "note-remove": (el) => {
    S.noteRemoving = el.dataset.id;
    renderNotes();
  },
  "note-remove-no": () => {
    S.noteRemoving = null;
    renderNotes();
  },
  "note-remove-yes": (el) => removeNote(el.dataset.id),
  "note-more": (el) => {
    toggle(S.noteOpen, el.dataset.id);
    renderNotes();
  },
  "post-goto-thread": (el) => {
    ACT["modal-close"]();
    if (el.dataset.thread) gotoThread(el.dataset.thread);
    else gotoDraft(el.dataset.draft);
  },
  // Rule 68: a file folded from its head stuck at the top of the column keeps that head there, so that the next file
  // follows it and not whatever the kept scroll would show.
  "toggle-file": (el) => {
    const i = fileIndex(el.dataset.path);
    const card = document.getElementById(`card-${i}`);
    const col = document.getElementById("col");
    const stuck = !S.fileClosed.has(el.dataset.path) && card && col && card.getBoundingClientRect().top < col.getBoundingClientRect().top;
    toggle(S.fileClosed, el.dataset.path);
    fillCard(i);
    if (stuck) col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top;
  },
  "set-view": (el) => {
    setFile("view", el);
    const card = el.dataset.val === "split" && document.getElementById(`card-${fileIndex(el.dataset.path)}`);
    const col = document.getElementById("col");
    if (card && col) col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top;
  },
  badge: (el) => showFromBadge(el),
  "set-layout": (el) => setFile("layout", el),
  "set-extent": (el) => setFile("extent", el),
  // Rule 65: opened lines are kept by their numbers on the old side, which a commit on the branch does not move, so
  // they stay the same lines when the agent adds, moves or takes back a change.
  expand: (el) => {
    const p = el.dataset.path;
    const [from, to] = [Number(el.dataset.from), Number(el.dataset.to)];
    const fold = el.closest("[data-cd=fold]");
    const [first, last] = [Number(fold.dataset.from), Number(fold.dataset.to)];
    const rest = from > first ? first : to < last ? last : null;
    const was = el.getBoundingClientRect().top;
    if (!S.expanded.has(p)) S.expanded.set(p, []);
    S.expanded.get(p).push([from, to]);
    fillCard(fileIndex(p));
    // Rule 66: the control of the same step stays where it was on the screen, so that the next step needs no scrolling.
    const card = document.getElementById(`card-${fileIndex(p)}`);
    const left = rest != null && card && Array.from(card.querySelectorAll("[data-cd=fold]")).find((f) => Number(f.dataset.from) <= rest && rest <= Number(f.dataset.to));
    const col = document.getElementById("col");
    const again = left && (left.querySelector(`[data-cd=${el.dataset.cd}]`) || left.querySelector("[data-act=expand]"));
    if (again && col) col.scrollTop += again.getBoundingClientRect().top - was;
  },
  nav: (el) => navigate(el.dataset.kind, Number(el.dataset.dir)),
  "remove-repo": (el) => removeRepo(el.dataset.repo),
  "dismiss-notice": () => {
    S.actionNotice = null;
    renderLists();
  },
  "list-show": () => {
    renderLists();
    document.getElementById("lists").focus({ preventScroll: true });
  },
  "filter-repo": (el) => setFilters({ repo: el.dataset.val }),
  "done-window": (el) => setFilters({ done: el.dataset.window }),
  "clear-filters": () => setFilters({ q: "", repo: "", project: "" }),
  "all-projects": () => setFilters({ project: "" }),
  "toggle-project": () => {
    S.menu = S.menu === "project" ? null : "project";
    S.projectError = null;
    renderChrome();
    const input = document.querySelector("[data-cd=project-input]");
    if (input) input.focus();
  },
  "set-project": (el) => setProject(el.dataset.val || null),
  "show-pushed": () => showPushed(),
  "toast-close": () => hidePush(),
  "set-mode": (el) => {
    if (S.mode === el.dataset.val) return;
    S.mode = el.dataset.val;
    try {
      localStorage.setItem("coduck.mode", S.mode);
    } catch {
      // A page that may not store keeps the mode until it is reloaded.
    }
    rerender();
    toast(S.mode === "scratch" ? "Scratch mode: comments and edits are drafts until Post all." : "Direct mode: everything posts at once.");
  },
  line: (el, e) => {
    const path = el.closest("[data-cd=file]").dataset.path;
    const side = el.dataset.side;
    const n = Number(el.dataset.line);
    const prev = S.comp.get(newKey(path));
    const commit = side === "old" ? S.rv.mergeBase : S.rv.head;
    // Rule 62: only a comment whose lines have a position in the review shown widens, from where they sit now.
    const sits = e.shiftKey && prev && prev.anchor.side === side ? marked(prev) : null;
    const from = sits ? sits.startLine : n;
    openNewComment(path, { path, side, startLine: Math.min(from, n), endLine: Math.max(from, n), commit });
  },
  "block-comment": (el) => {
    const desc = el.dataset.desc === "true";
    const place = desc ? null : el.dataset.place;
    const lines = { side: "new", startLine: Number(el.dataset.from), endLine: Number(el.dataset.to) };
    openNewComment(place, desc ? Object.assign(lines, { commit: S.rv.version }) : Object.assign({ path: place }, lines, { commit: S.rv.head }));
  },
  "toggle-thread": (el) => {
    const t = threadById(el.dataset.id);
    const open = S.threadOpen.has(t.id) ? S.threadOpen.get(t.id) : t.state !== "resolved";
    S.threadOpen.set(t.id, !open);
    refreshPlace(docOf(t.anchor));
  },
  resolve: (el) => {
    const mode = modeNow();
    S.threadOpen.delete(el.dataset.id);
    write(() => act({ kind: "resolve", thread: el.dataset.id }, mode));
  },
  reopen: (el) => {
    const mode = modeNow();
    S.threadOpen.delete(el.dataset.id);
    write(() => act({ kind: "reopen", thread: el.dataset.id }, mode));
  },
  "open-reply": (el) => {
    const t = threadById(el.dataset.id);
    const c = composer(`reply:${t.id}`, { kind: "reply", thread: t.id, anchor: t.position ? Object.assign({}, t.anchor, t.position) : null, lines: firstEvent(t).lines || [] });
    refreshPlace(docOf(t.anchor));
    focusComposer(c.key);
  },
  "draft-edit": (el) => {
    const d = draftById(el.dataset.id);
    if (!d) return;
    const c = composer(`draft:${d.id}`, Object.assign({ kind: "draft", draft: d.id, text: d.body }, draftContext(d), seen(d)));
    refreshPlace(placeOfComposer(c));
    focusComposer(c.key);
  },
  "draft-delete": (el) => {
    const id = el.dataset.id;
    const editors = Array.from(S.comp.values()).filter((c) => c.draft === id);
    for (const c of editors) closeText(JSON.stringify(["comp", c.key]));
    write(
      () => send("DELETE", `/drafts/${encodeURIComponent(id)}`),
      () => {
        for (const c of editors) if (S.comp.get(c.key) === c) S.comp.delete(c.key);
        if (editors.some((c) => c.key === S.modal)) S.modal = null;
      },
    );
  },
  "cmp-tab": (el) => {
    const c = S.comp.get(el.dataset.key);
    if (!c) return;
    c.tab = el.dataset.tab;
    replaceComposer(c.key);
    if (c.tab === "write") focusComposer(c.key);
  },
  "cmp-suggest": (el) => insertSuggestion(el.dataset.key),
  "cmp-copy-code": (el) => copyCode(el.dataset.key),
  "cmp-cancel": (el) => {
    const c = S.comp.get(el.dataset.key);
    if (!c) return;
    closeText(JSON.stringify(["comp", c.key]));
    if (c.key === "conv") {
      c.text = "";
      c.tab = "write";
      replaceComposer(c.key);
      syncFinish();
      return;
    }
    const place = placeOfComposer(c);
    S.comp.delete(c.key);
    refreshPlace(place);
  },
  "cmp-submit": (el) => submitComposer(el.dataset.key),
  "cmp-mark": (el) => submitComposer(el.dataset.key, true),
  "edit-file": (el) => openFileEditor(el.dataset.path),
  "edit-description": () => openDescriptionEditor(),
  "editor-save": (el) => saveEditor(el.dataset.key),
  "editor-cancel": (el) => {
    closeText(JSON.stringify(["comp", el.dataset.key]));
    S.comp.delete(el.dataset.key);
    if (S.modal === el.dataset.key) S.modal = null;
    rerender();
  },
  withdraw: (el) => {
    const mode = modeNow();
    write(() => act({ kind: "withdraw", edit: el.dataset.id }, mode), () => toast(mode === "scratch" ? "Withdraw saved as a draft until Post all." : "The edit is withdrawn."));
  },
  apply: (el) => {
    if (el.disabled) return;
    el.disabled = true;
    const mode = modeNow();
    const thread = el.closest("[data-cd=thread]").dataset.thread;
    const message = Number(el.closest(".msg[data-mi]").dataset.mi);
    write(() => act({ kind: "apply", thread, message }, mode), () => toast(mode === "scratch" ? "Apply saved as a draft until Post all." : "Applied as a pending edit for the agent to take in.")).finally(() => {
      el.disabled = false;
    });
  },
  "summary-discard": () => {
    closeText(JSON.stringify(["comp", "summary"]));
    S.comp.delete("summary");
    syncFinish();
  },
  "open-done": () => {
    S.modal = "done";
    S.menu = null;
    S.doneError = null;
    renderModal();
    focusDone();
  },
  "done-submit": () => markDone(),
  "open-post": () => {
    S.modal = "post";
    S.menu = null;
    S.postError = null;
    renderModal();
    focusComposer("summary");
  },
  "modal-close": () => {
    if (RUN_DIALOGS.includes(S.modal)) {
      if (S.modal === "run-key") giveUpKey();
      RUN.ask = null;
      RUN.spec = null;
      closeRunDialog();
      return;
    }
    if (S.modal === "tasks") {
      closeText(JSON.stringify(["tdialog"]));
      S.tdialog = null;
    }
    if (S.modal === "note") closeText(JSON.stringify(["note-edit"]));
    S.modal = null;
    renderModal();
  },
  "modal-bg": (el, e) => {
    if (e.target === el) ACT["modal-close"]();
  },
  verdict: (el) => {
    S.verdict = el.dataset.val;
    renderModal();
  },
  "post-submit": () => postAll(),
  "open-base": () => {
    S.modal = "base";
    S.menu = null;
    S.baseText = S.rv.review.base;
    S.baseError = null;
    renderModal();
    focusBaseInput();
  },
  "base-submit": () => changeBase(),
};
