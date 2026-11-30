import { Redline as R } from "./core.js";
import { RedlineTasks as T } from "./tasks.js";
import { esc, S, I, short, fileOf, cssEsc, docOf, send, toast, finished, modeNow, threadById, draftById } from "./state.js";
import { renderModal, rerender, focusComposer, write, act, syncFinish } from "./review.js";
import { syncButtons } from "./threads.js";
import { NO_MARK, takenNote } from "./tasktab.js";
import { STOPPED_BY_SAVE, branchOwns, abandonRuns } from "./runs.js";
import { switchTab } from "./app.js";

export { editCount, patchHtml, editOf, editsHtml, editorHtml, editorFootHtml, canSave, fileModalHtml, saveEditor, editStart, fileMark, openFileEditor, openDescriptionEditor, syncEditor };

// The edits that wait on a file for the agent: pending ones in the review, and drafted edits and applied
// suggestions; on a finished review nothing waits.
function editCount(path) {
  if (finished()) return 0;
  const pending = S.rv.edits.filter((e) => e.path === path && e.state === "pending").length;
  const applying = S.rv.drafts.filter((d) => d.kind === "apply" && docOf((threadById(d.thread) || {}).anchor) === path).length;
  return pending + applying + S.rv.drafts.filter((d) => d.kind === "edit" && d.path === path).length;
}

// A pending edit's change as the rows of its hunks, without the patch's headers.
function patchHtml(patch) {
  const lines = (patch || "").replace(/\n$/, "").split("\n");
  const start = lines.findIndex((l) => l.startsWith("@@"));
  const rows = (start < 0 ? [] : lines.slice(start)).map((l) => {
    if (l.startsWith("@@")) return `<div class="rl-sg-line rl-sg-ctx ep-hunk">${esc(l)}</div>`;
    const cls = { "+": "rl-sg-add", "-": "rl-sg-del" }[l[0]] || "rl-sg-ctx";
    return `<div class="rl-sg-line ${cls}"><span class="rl-sg-sign">${l[0] === "+" || l[0] === "-" ? l[0] : ""}</span>${esc(l.slice(1)) || " "}</div>`;
  });
  return `<div class="edit-diff">${rows.join("")}</div>`;
}

const editOf = (id) => S.rv.edits.find((e) => e.id === id) || { id, path: null, state: "gone" };

function editsHtml(path) {
  const pending = S.rv.edits.filter((e) => e.path === path && e.state === "pending");
  const drafted = S.rv.drafts.filter((d) => d.kind === "edit" && d.path === path);
  const boxes = pending.map((e) => {
    const withdraw = S.rv.drafts.find((d) => d.kind === "withdraw" && d.edit === e.id);
    const tools = finished()
      ? ""
      : withdraw
        ? `<span class="lbl lbl-draft">Withdraw drafted</span><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(withdraw.id)}">Delete draft</button>`
        : `<button type="button" class="btn xs" data-act="withdraw" data-rl="withdraw" data-id="${esc(e.id)}" title="Take the edit back before the agent takes it in">Withdraw</button>`;
    return `<div class="thread editcard" data-rl="pending-edit" data-edit="${esc(e.id)}"><div class="th-head static"><span class="lbl lbl-edit">${I.pencil}Edit by ${esc(e.author)}</span><span class="th-note">${{ add: "Adds the file. ", remove: "Removes the file. " }[e.change] || ""}${finished() ? `Never taken in: the review is ${esc(S.rv.review.state)}` : "Pending: the agent takes it in with redline pull"}</span><span class="grow"></span>${tools}</div>${patchHtml(e.patch)}</div>`;
  });
  for (const d of S.rv.drafts.filter((x) => x.kind === "withdraw" && editOf(x.edit).path === path && editOf(x.edit).state !== "pending")) {
    boxes.push(`<div class="thread editcard draft" data-rl="withdraw-draft" data-draft="${esc(d.id)}"><div class="th-head static"><span class="lbl lbl-draft">Draft</span><span class="th-note">A withdraw of an edit that is ${esc(editOf(d.edit).state)} now; posting it changes nothing</span><span class="grow"></span><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div></div>`);
  }
  for (const d of drafted) {
    const edit = `<button type="button" class="btn xs" data-act="edit-file" data-path="${esc(path)}">Edit</button>`;
    boxes.push(`<div class="thread editcard draft" data-rl="edit-draft" data-draft="${esc(d.id)}"><div class="th-head static"><span class="lbl lbl-draft">Draft</span><span class="th-note">${d.text == null ? "A removal of the file" : "An edit of the whole file"} at <code>${esc(short(d.commit))}</code>, held until you post</span><span class="grow"></span>${d.text == null ? "" : edit}<button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div>${d.patch ? patchHtml(d.patch) : ""}</div>`);
  }
  return boxes.length ? `<div class="unplaced">${boxes.join("")}</div>` : "";
}

const editorPreview = (c) => (c.text.trim() ? `<div class="rl-md">${R.renderMarkdownPlain(c.text, c.path, { newTab: true, textKey: ["comp", c.key] })}</div>` : '<p class="muted">Nothing to preview.</p>');

// An editor replaces a whole text: a file of the branch, at the commit it was opened on, or the description.
function editorHtml(c) {
  const k = esc(c.key);
  const preview = editorPreview(c);
  return `<div class="editor" data-rl="editor" data-key="${k}"><div class="de-col"><div class="de-cap">Markdown</div><textarea class="cmp-text mono de-text" data-key="${k}" spellcheck="false"${c.locked ? " readonly" : ""}>${esc(c.text)}</textarea></div><div class="de-col"><div class="de-cap">Preview</div><div class="de-preview prose">${preview}</div></div></div>`;
}

const editsDraft = (c) => !!c.draft && !!draftById(c.draft);

function editorHint(c) {
  if (finished()) return `The review is ${esc(S.rv.review.state)}, so this can no longer be saved; copy the text or cancel.`;
  if (editsDraft(c)) return "Still a draft until Post all.";
  const what = c.kind === "file" ? "a pending edit for the agent to take in" : "the new description";
  return modeNow() === "scratch" ? `Scratch mode: kept as a draft until Post all, then ${what}.` : `Direct mode: saving makes ${what} at once.`;
}

function editorFootHtml(c, place) {
  const k = esc(c.key);
  const label = editsDraft(c) ? "Update draft" : modeNow() === "scratch" ? "Save draft" : c.kind === "file" ? "Save edit" : "Save description";
  return `<div class="${place || "cmp-foot"}${modeNow() === "scratch" || editsDraft(c) ? " scratch" : ""}"><span class="cmp-hint">${editorHint(c)}</span><span class="grow"></span><button type="button" class="btn" data-act="editor-cancel" data-key="${k}">Cancel</button><button type="button" class="btn primary" data-act="editor-save" data-rl="editor-save" data-key="${k}"${canSave(c) ? "" : " disabled"}>${label}</button></div>`;
}

const canSave = (c) => !finished() && !c.sending && c.text !== c.base && (c.kind !== "desc" || !!c.text.trim());

function fileModalHtml(c) {
  return `<div class="modal-back" data-act="modal-bg"><div class="modal wide" role="dialog" aria-modal="true" aria-label="Edit ${esc(c.path)}"><header class="modal-head"><h2>Edit <code>${esc(c.path)}</code></h2><span class="muted">at <code>${esc(short(c.commit))}</code></span><button type="button" class="icon-btn" data-act="modal-close" title="Close; the text stays until you cancel it">${I.x}</button></header><div class="modal-body fill">${editorHtml(c)}</div>${editorFootHtml(c, "modal-foot")}</div></div>`;
}

// An editor opened on a drafted edit or description changes that draft; one opened on the text the page shows
// follows the mode. It keeps its whole latest text when it changed while a save was on its way.
function saveEditor(key) {
  const c = S.comp.get(key);
  if (!c || !canSave(c)) return;
  if (!editsDraft(c)) c.draft = null;
  c.sending = true;
  syncButtons(c);
  const text = c.text;
  const mode = modeNow();
  const fields = c.kind === "file" ? Object.assign({ kind: "edit", path: c.path, commit: c.commit, text }, c.replaces && c.replaces.length ? { replaces: c.replaces } : {}) : { kind: "describe", text };
  // A file saved back as the head has it needs no edit: its draft is dropped and the pending edit withdrawn.
  // What waits on the file is read now, not when the editor opened: a pull may have come between.
  const waits = c.kind === "file" ? fileMark(c.path) : NO_MARK;
  if (waits.taken) {
    c.sending = false;
    syncButtons(c);
    toast(takenNote(c.path));
    return;
  }
  // The editor's text holds the pending edit it opened on; a change of the file it has not seen would be left beside it.
  const drafted = c.kind === "file" && c.draft ? draftById(c.draft) : null;
  if (c.kind === "file" && (waits.builds.some((id) => !(c.replaces || []).includes(id)) || (waits.draft && waits.draft !== c.draft) || (drafted && drafted.text !== c.base))) {
    c.sending = false;
    syncButtons(c);
    toast(`Another change of ${c.path} was made since this editor opened. Copy what you typed, cancel, and open the file again to build on that change.`);
    return;
  }
  const restores = c.kind === "file" && text === headText(c.path);
  const restore = async () => {
    if (c.draft) await send("DELETE", `/drafts/${encodeURIComponent(c.draft)}`);
    for (const id of waits.builds) await act({ kind: "withdraw", edit: id }, mode);
  };
  const run = restores ? restore : c.draft ? () => send("PUT", `/drafts/${encodeURIComponent(c.draft)}`, fields) : () => act(fields, mode);
  const stopped = abandonRuns(JSON.stringify(["comp", key]));
  const drafting = !!c.draft || mode === "scratch";
  c.locked = !drafting && c.kind === "file";
  const ta = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
  if (ta && c.locked) ta.readOnly = true;
  write(run, (made) => {
    if (S.comp.get(key) !== c) return;
    if (c.text === text) {
      S.comp.delete(key);
      if (S.modal === key) S.modal = null;
    } else {
      c.base = text;
      if (mode === "scratch" && made && made.id) c.draft = made.id;
    }
    toast(stopped ? STOPPED_BY_SAVE : restores ? (c.draft || waits.builds.length ? "The file is as the branch has it again." : "The file is as the branch has it, and nothing of yours waited on it.") : drafting ? "Saved as a draft until Post all." : c.kind === "file" ? "Saved as a pending edit for the agent to take in." : "The description is saved.");
  }).finally(() => {
    c.sending = false;
    c.locked = false;
    const now = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
    if (now) now.readOnly = false;
    syncButtons(c);
  });
}

// What an editor of a file starts from: the reviewer's draft of the file, else their one pending edit of it when
// that edit is current, else the file at the head; and the pending edits that text holds, which the editor's
// edit then replaces: rule 23.
function editStart(path) {
  const d = S.rv.drafts.find((x) => x.kind === "edit" && x.path === path);
  if (d) return { text: d.text, commit: d.commit, draft: d.id, replaces: d.replaces || [] };
  const head = headText(path);
  const lay = T.overlay(new Map(head == null ? [] : [[path, head]]), S.rv.edits, S.rv.drafts, (p) => p === path);
  const m = lay.marks.get(path);
  return { text: lay.files.has(path) ? lay.files.get(path) : null, commit: S.rv.head, draft: null, replaces: m ? m.builds : [] };
}

// What waits on one file, as the Tasks tab reads it for its files: rule 29.
function fileMark(path) {
  const head = headText(path);
  return T.overlay(new Map(head == null ? [] : [[path, head]]), S.rv.edits, S.rv.drafts, (p) => p === path).marks.get(path) || NO_MARK;
}

function headText(path) {
  const f = fileOf(path);
  return f ? f.newText : S.tasks && S.tasks.files.has(path) ? S.tasks.files.get(path) : null;
}

function openFileEditor(path) {
  const key = `file:${path}`;
  if (!S.comp.has(key) && !finished() && fileMark(path).taken) {
    toast(takenNote(path));
    return;
  }
  if (!S.comp.has(key)) {
    const from = editStart(path);
    if (from.text == null) {
      toast(`${path} has no text to edit: it is not on the branch, or a change of yours removes it.`);
      return;
    }
    S.comp.set(key, { key, kind: "file", path, commit: from.commit, text: from.text, base: from.text, by: branchOwns(), draft: from.draft, replaces: from.replaces });
  }
  S.modal = key;
  S.menu = null;
  renderModal();
  focusComposer(key, { start: 0, end: 0 });
}

function openDescriptionEditor() {
  if (!S.comp.has("desc")) {
    const d = S.rv.drafts.find((x) => x.kind === "describe");
    const text = d ? d.text : S.rv.description;
    S.comp.set("desc", { key: "desc", kind: "desc", text, base: text, by: branchOwns(), draft: d ? d.id : null });
  }
  if (S.tab !== "overview") switchTab("overview");
  else rerender();
  focusComposer("desc", { start: 0, end: 0 });
}

function syncEditor(ta, c) {
  const box = document.querySelector(`.editor[data-key="${cssEsc(c.key)}"]`);
  const preview = box && box.querySelector(".de-preview");
  if (preview) preview.innerHTML = editorPreview(c);
  syncButtons(c);
  syncFinish();
}
