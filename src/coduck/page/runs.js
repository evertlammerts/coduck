import { CoDuck as R } from "./core.js";
import { esc, S, I, plural, apiUrl, fileOf, cssEsc, docOf, getJson, toast, toastToo, isReviewer, finished, modeNow, threadById, draftById, messagesOf, andList } from "./state.js";
import { syncNoteEditor, renderChrome, rerender, focusComposer, write, act } from "./review.js";
import { replaceComposer, syncSubmit } from "./threads.js";
import { saveEditor, editStart, fileMark, syncEditor } from "./edits.js";
import { tasksNow, takenNote, syncTaskDialog } from "./tasktab.js";
import { loadRuntimes, chosenFor, nothingFor, onLabel, runLabel, outputWords, openRunDialog, closeRunDialog, openPicker, askKey } from "./picker.js";
import { flash, reveal } from "./app.js";

export { copyOutput, chooseRun, KEY_ITEM, KEY_FORM, VERSION_FORM, UV_INSTALL, DUCKDB_INSTALL, RUN, RUN_DIALOGS, STOPPED_BY_SAVE, onKey, store, readerOwns, branchOwns, noteOwner, scriptAt, stripHtml, syncCaret, followCaret, refreshScript, refreshBatch, runBlock, confirmRun, answeredYes, pump, cancelRun, settle, closeText, sweepRuns, abandonRuns, postReply, keepAsEdit, listRuns, othersHtml, cancelOther, refreshAllGo, insertBlock, fieldTextKey, showPart };

async function copyOutput(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    toast("The browser did not let the page copy the output; select its text instead.");
    return;
  }
  toast("Output copied");
}

// Rule 77: what a reader chose on a runnable block is kept while the page is open, for the blocks chosen on last.
const KEPT_CHOICES = 400;
function rememberRun(key, what, value) {
  const kept = S.runChoices.get(key) || {};
  S.runChoices.delete(key);
  S.runChoices.set(key, Object.assign(kept, { [what]: value }));
  while (S.runChoices.size > KEPT_CHOICES) S.runChoices.delete(S.runChoices.keys().next().value);
}

// Only the view that shows is built, and of a folded output only what its fold shows, so another view or the whole
// output draws the block's outputs again, or what a run of it shows, and nothing else of the page.
function chooseRun(el, what, value) {
  rememberRun(el.dataset.runKey, what, value);
  const block = el.closest("[data-cd=runnable]");
  const run = block && blockOf(block);
  if (!run) rerender();
  else if (el.closest("[data-cd=run-live]")) refreshBlock(block, run);
  else redrawOutputs(block, run);
}

// The block an element shows, read again from the text it was rendered from, or null when that text no longer holds
// it there.
function blockOf(el) {
  const at = el.dataset.textKey ? textAt(el.dataset.textKey) : null;
  const run = at && R.readRunBlocks(at.text)[Number(el.dataset.index)];
  if (!run || run.kind !== el.dataset.kind) return null;
  return Object.assign(run, { textKey: el.dataset.textKey, textId: el.dataset.text });
}

// A rendered file marks what the branch added or changed, which its outputs drawn anew take again.
function redrawOutputs(block, run) {
  const old = Array.from(block.children).find((c) => c.matches("[data-cd=outputs]"));
  if (!old) return;
  const holder = document.createElement("div");
  holder.innerHTML = R.blockOutputsHtml(run, block.hasAttribute("data-ls"));
  old.replaceWith(holder.firstElementChild);
  const root = block.closest(".cd-md[data-place]");
  const f = root && root.dataset.place ? fileOf(root.dataset.place) : null;
  if (f && f.newText != null) {
    R.markBlocks(root, R.fileRows(f, "full"));
    if (!root.closest("[data-cd=split-rendered]")) for (const el of root.querySelectorAll(".cd-block-added, .cd-block-changed")) el.setAttribute("data-nav-change", "");
  }
  const inner = block.closest(".ren-inner");
  if (inner && inner._layout) inner._layout();
}

// Rule 78: running a block from the page. The server finds what a block can run on, and runs it with the key of
// rule 79; two runs go at once, and the page queues the rest. A run's outputs go into a text being written, or are
// the reader's alone, in the page's memory, until they are posted as a reply, kept as an edit of a file, or dropped.
const MOST_GOING = 2;
const WATCH_MS = 300;
const SHOWN_LINES = 20;
const KEY_ITEM = "coduck.key";
const KEY_FORM = /^[0-9a-f]{64}$/i;
const VERSION_FORM = /^\d+\.\d+\.\d+$/;
const UV_INSTALL = "curl -LsSf https://astral.sh/uv/install.sh | sh";
const DUCKDB_INSTALL = "curl https://install.duckdb.org | sh";
const RUN = { runtimes: null, asking: null, error: null, choices: new Map(), last: {}, typed: new Set(), trusted: new Set(), batches: new Map(), pending: new Set(), queue: [], going: 0, waitingKey: false, slotWait: false, key: null, timer: 0, pick: null, spec: null, ask: null, keyAsk: null, under: null, lastField: null, others: [], stopping: new Set(), cancelLater: new Set(), limits: null, listing: null, listTimer: 0 };
const RUN_DIALOGS = ["run-pick", "run-spec", "run-trust", "run-key"];
const STOPPED_BY_SAVE = "The run was stopped and its outputs were not written: the text was saved while its block ran.";
const STOPPED_BY_CLOSE = "The run was stopped and its outputs were not written: the text was closed while its block ran.";
const STOPPED_BY_LEAVING = "The run was stopped: the text its block stood in is no longer on the page.";
const trustItem = () => `coduck.trust.${S.opening}`;
const onKey = (on) => JSON.stringify(on);
const ACTIVE = ["queued", "waiting", "starting", "going"];

function storedKey() {
  try {
    return localStorage.getItem(KEY_ITEM) || RUN.key;
  } catch {
    return RUN.key;
  }
}

// A page that may not store keeps the key and the answers to its questions until it is reloaded.
function store(item, value) {
  try {
    if (value == null) localStorage.removeItem(item);
    else localStorage.setItem(item, value);
  } catch {
    // Kept in the page's memory only.
  }
}

function trusted() {
  try {
    const list = JSON.parse(localStorage.getItem(trustItem()) || "[]");
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

function trust(author) {
  const list = trusted();
  if (!list.includes(author)) list.push(author);
  store(trustItem(), JSON.stringify(list));
  RUN.trusted.add(JSON.stringify([trustItem(), author]));
}

const isTrusted = (author) => trusted().includes(author) || RUN.trusted.has(JSON.stringify([trustItem(), author]));

// Whose a text is: the reader's, or another author's. A note is whoever changed it last, or else wrote it. An editor
// keeps whose its text was when it opened, whatever became of that text in the review since.
const readerOwns = () => ({ author: S.rv.reviewer, own: true });
const branchOwns = () => ({ author: S.rv.review.author, own: false });
const noteOwner = (n) => ((n.changedAt ? n.changedRole : n.role) === "reviewer" ? readerOwns() : { author: n.changedAt ? n.changedBy : n.author, own: false });

// Rule 81: a comment of the reader's that opens a thread on the description or a Markdown file holds the review
// author's code in each block whose kind and code are those of a code block that text holds now on the branch's side,
// however the comment is stored and wherever its lines went; the rest of it is the reader's.
function copyOwns(anchor, where) {
  const place = anchor ? docOf(anchor) : undefined;
  const f = place == null ? null : fileOf(place);
  // A Markdown file the page could not read may hold any code, so every block on it is the author's until it is read.
  if (f && f.error && f.language === "markdown") return Object.assign({ where: `${where} on the file ${place}, which did not load` }, branchOwns());
  const text = !anchor ? null : place == null ? S.rv.description : f && f.language === "markdown" ? f.newText : null;
  if (text == null) return Object.assign({ where }, readerOwns());
  const from = place == null ? "the description" : `the file ${place} on the branch`;
  return Object.assign({ origin: originOf(text), where: `${where}, copied from ${from}` }, branchOwns());
}

// The code blocks of a text as one text of runnable blocks, read once for each text, since a run that goes asks for
// it several times a second.
const ORIGINS = new Map();
function originOf(text) {
  if (!ORIGINS.has(text)) {
    if (ORIGINS.size >= 8) ORIGINS.delete(ORIGINS.keys().next().value);
    ORIGINS.set(text, R.codeBlocks(text).map((b) => R.runBlockText(b.kind, null, b.code)).join("\n"));
  }
  return ORIGINS.get(text);
}

// A rendered text by the key it was rendered under: its text, who wrote it and whether that is the reader, the text
// it was opened on when it is someone else's open for editing, where it stands in words, and where a run's outputs
// go: into the text, or to the reader alone, with the thread a reply can go to or the file an edit can keep them in.
// The branch's own texts, its files, the description, the epic and tasks, are the review's author's.
function textAt(textKey) {
  let k;
  try {
    k = JSON.parse(textKey);
  } catch {
    return null;
  }
  const rv = S.rv;
  const reader = readerOwns();
  const theirs = (author) => ({ author, own: false });
  const branch = branchOwns();
  if (k[0] === "msg") {
    const t = threadById(k[1]);
    const e = t && t.events[k[2]];
    if (!e) return null;
    const text = { text: e.type === "verdict" ? e.summary : e.body, goes: "private", reply: t.id };
    if (!isReviewer(e) || e.through) return Object.assign(text, { where: "a comment" }, theirs(e.through || e.author));
    const opens = !!t.anchor && messagesOf(t)[0] === e;
    return Object.assign(text, copyOwns(opens ? t.anchor : null, "your comment"));
  }
  if (k[0] === "draft") {
    const d = draftById(k[1]);
    return d ? Object.assign({ text: d.body, goes: "private", reply: d.kind === "reply" ? d.thread : null }, copyOwns(d.kind === "thread" ? d.anchor : null, "your draft")) : null;
  }
  if (k[0] === "comp") {
    const c = S.comp.get(k[1]);
    if (!c) return null;
    if (c.kind === "file") return Object.assign({ text: c.text, origin: c.base, where: `the file ${c.path} on the branch`, goes: "text" }, c.by);
    if (c.kind === "desc") return Object.assign({ text: c.text, origin: c.base, where: "the description", goes: "text" }, c.by);
    const d = c.kind === "draft" ? draftById(c.draft) : null;
    const anchor = c.kind === "comment" ? c.anchor : d && d.kind === "thread" ? d.anchor : null;
    return Object.assign({ text: c.text, goes: "text" }, copyOwns(anchor, "your comment"));
  }
  if (k[0] === "note-edit") {
    const ed = S.noteEdit;
    return ed ? Object.assign({ text: ed.text, origin: ed.id ? ed.base : null, where: "a note", goes: "text" }, ed.by) : null;
  }
  if (k[0] === "tdialog") return S.tdialog && S.tdialog.text != null ? Object.assign({ text: S.tdialog.text, origin: S.tdialog.opened == null ? null : S.tdialog.opened, where: "a task's summary in the epic", goes: "text" }, S.tdialog.opened == null ? reader : S.tdialog.by) : null;
  if (k[0] === "desc") return Object.assign({ text: rv.description, where: "the description", goes: "private" }, branch);
  if (k[0] === "desc-draft") {
    const d = draftById(k[1]);
    return d ? Object.assign({ text: d.text, origin: rv.description, where: "your draft of the description", goes: "private" }, branch) : null;
  }
  if (k[0] === "file") {
    const f = fileOf(k[1]);
    return f && f.newText != null ? Object.assign({ text: f.newText, where: `the file ${k[1]} on the branch`, goes: finished() ? "private" : "file", path: k[1] }, branch) : null;
  }
  if (k[0] === "blob") return S.blob && S.blob.path === k[1] && S.blob.data && S.blob.data.text != null ? Object.assign({ text: S.blob.data.text, where: `the file ${k[1]}`, goes: "private" }, branch) : null;
  if (k[0] === "note") {
    const n = rv.notes.find((x) => x.id === k[1]);
    return n ? Object.assign({ text: n.text, where: "a note", goes: "private" }, noteOwner(n)) : null;
  }
  if (k[0] === "epic" || k[0] === "task") {
    const text = tasksNow().lay.files.get(k[1]);
    return text == null ? null : Object.assign({ text, where: `the file ${k[1]} on the branch`, goes: "private" }, branch);
  }
  return null;
}

// Rule 70: the parts of a named block are the blocks of its text with its kind and name; a block alone is its script.
const scriptIdOf = (textKey, b) => JSON.stringify([textKey, b.kind, b.name || b.index]);

function scriptAt(textKey, index) {
  const at = textAt(textKey);
  if (!at) return null;
  const blocks = R.readRunBlocks(at.text);
  const b = blocks[index];
  if (!b) return null;
  const parts = b.name ? blocks.filter((x) => x.kind === b.kind && x.name === b.name) : [b];
  return { id: scriptIdOf(textKey, b), textKey, at, block: b, parts, kind: b.kind, name: b.name };
}

// Whose code a script is. A text of someone else's opened for editing holds their code where a part is as a block of
// the text it was opened on, and the reader's where every part differs from those.
function ownerOf(s) {
  const at = s.at;
  if (at.origin == null) return { own: at.own, author: at.author };
  const before = R.readRunBlocks(at.origin);
  const theirs = s.parts.some((p) => before.some((b) => b.kind === p.kind && b.code === p.code));
  return theirs ? { own: at.own, author: at.author } : { own: true, author: S.rv.reviewer };
}

// Rule 78: what a block shows of running: Run, which does nothing while its script runs, and under the code each
// run as it goes, or what the runs left for the reader.
R.keepRunState((run) => runParts(run));

// The runs a block shows: those of its script while the block's code is what they ran.
function shownBatch(run) {
  const id = run.textKey ? scriptIdOf(run.textKey, run) : null;
  const batch = id && RUN.batches.get(id);
  return { id, batch: batch && batch.codes[run.part - 1] === run.code ? batch : null };
}

function runParts(run) {
  const { id, batch } = shownBatch(run);
  return { go: goHtml(run, id, !!batch && batch.active), live: batch ? liveHtml(batch, run.part, run) : "" };
}

// Rule 82: a spinner starts at the angle the clock gives, so that one drawn anew goes on where the last one was.
const SPIN_MS = 800; // One turn of .cd-spin in runs.css.
const spinHtml = () => `<span class="cd-spin" style="animation-delay: -${Math.round(performance.now() % SPIN_MS)}ms" aria-hidden="true"></span>`;

function goHtml(run, id, running) {
  const chosen = RUN.runtimes ? chosenFor(id, run.kind, run.outputs) : [];
  const why = nothingFor(run.kind);
  const label = running ? "Running" : runLabel(chosen);
  const title = running ? "It runs: what it does shows under the code, with Cancel" : why || (chosen.length ? `Run on ${andList(chosen.map(onLabel))}` : run.name ? `Run ${run.name}, from its first part` : "Run the block");
  const inner = `<button type="button" class="cd-run-btn${running ? " running" : ""}" data-act="run-block" data-cd="run-block" title="${esc(title)}"${running ? ' aria-busy="true"' : ""}>${running ? spinHtml() : I.play}${esc(label)}</button><button type="button" class="cd-run-pick" data-act="run-pick" data-cd="run-pick" title="Choose what it runs on" aria-label="Choose what it runs on">${I.down}</button>`;
  return `<span class="cd-run-go" data-cd="run-go" data-drawn="${drawnKey(inner)}">${inner}</span>`;
}

function phaseOf(r) {
  const v = r.view;
  if (r.state === "queued") return ["queued", RUN.waitingKey ? "Waits for the key that coduck key prints" : "Waits for its turn: two runs go at once"];
  if (r.state === "waiting") return ["waiting", "Waits for its turn: the server runs two at once, and starts this one when one of them ends"];
  if (r.state === "unstarted") return ["unstarted", `Did not start: ${r.error}`];
  if (r.state === "cancelled") return ["cancelled", "Cancelled before it started"];
  if (r.state === "lost") return ["lost", r.error];
  if (!v) return ["starting", "Starting"];
  if (v.phase === "done") return ["done", v.outcome === "failed" ? `Failed: ${v.error}` : v.outcome === "stopped" ? "Stopped" : "Done"];
  if (v.stopping) return ["stopping", `Stopping: asked to end, and ended by force if it has not within ${v.preparing === "building" ? 30 : 5} s`];
  if (v.phase === "preparing") {
    if (v.preparing === "fetching") return ["fetching", "Fetching through uv, which keeps what it fetched for the next run"];
    if (v.preparing === "building") return ["building", "Building the branch's duckdb, as its first import after a change does"];
    return ["preparing", "Preparing"];
  }
  return ["running", "Running"];
}

function timeOf(r) {
  const v = r.view;
  if (!v || !r.began) return "";
  if (v.phase === "preparing") return `${Math.round((Date.now() - r.began) / 1000)} s`;
  if (v.seconds == null) return "";
  return v.phase === "done" ? `${v.seconds} s` : `${v.seconds} s of ${v.limits.seconds} s`;
}

const lastLines = (text, most) => {
  const rows = text.replace(/\n$/, "").split("\n");
  return rows.length > most ? [`(${rows.length - most} lines before these)`, ...rows.slice(-most)].join("\n") : rows.join("\n");
};

// One configuration of a run: its phase, its time, Cancel while it may still end, what the part printed so far, and
// that the server does not answer while it does not; a part of null shows what every part printed.
function runRowHtml(batch, r, part) {
  const v = r.view;
  const [phase, words] = phaseOf(r);
  const time = timeOf(r);
  const n = batch.runs.indexOf(r);
  const going = ACTIVE.includes(r.state);
  const cancel = going ? `<button type="button" class="btn xs" data-act="run-cancel" data-cd="run-cancel" data-batch="${esc(batch.id)}" data-n="${n}">${(v && v.stopping) || r.stopAsked || r.cancel ? "Stopping" : "Cancel"}</button>` : "";
  const prepared = v && v.phase === "preparing" && v.prepareText ? `<pre class="cd-live-lines cd-live-prepare" data-cd="run-prepare">${esc(lastLines(R.printable(v.prepareText), 4))}</pre>` : "";
  const printed = !v ? "" : part == null ? v.parts.map((p, i) => (p.text ? (v.parts.length > 1 ? `Part ${i + 1}:\n` : "") + p.text : "")).join("") : (v.parts[part - 1] || {}).text || "";
  const lines = printed ? `<pre class="cd-live-lines" data-cd="run-lines">${esc(lastLines(R.printable(printed), SHOWN_LINES))}</pre>` : "";
  const unanswered = r.unanswered && going ? `<p class="cd-live-unanswered" data-cd="run-unanswered">${esc(r.unanswered)}</p>` : "";
  return `<div class="cd-live-row" data-cd="run-row" data-phase="${phase}" data-on="${esc(onKey(r.on))}"><div class="cd-live-line"><span class="cd-chip">${esc(onLabel(r.on))}</span><span class="cd-live-phase" data-cd="run-phase">${esc(words)}</span>${time ? `<span class="muted" data-cd="run-time">${time}</span>` : ""}<span class="grow"></span>${cancel}</div>${unanswered}${prepared}${lines}</div>`;
}

// What did not run, each with what it printed while it prepared, folded when that is long.
const FOLD_PREPARED = 6;
function failedHtml(batch) {
  const list = [...batch.failed, ...(batch.note ? [{ words: batch.note, printed: "" }] : [])];
  const printed = (text) => {
    const rows = text.replace(/\n$/, "").split("\n");
    return `<details class="cd-prepared" data-cd="run-prepared"${rows.length > FOLD_PREPARED ? "" : " open"}><summary>What it printed while it prepared, ${plural(rows.length, "line")}</summary><pre>${esc(rows.join("\n"))}</pre></details>`;
  };
  return list.length ? `<ul class="cd-live-failed" data-cd="run-failed">${list.map((f) => `<li>${esc(f.words)}${f.printed ? printed(f.printed) : ""}</li>`).join("")}</ul>` : "";
}

// An output's value of a field of its header, or null.
const valueOf = (o, name) => (o.fields.find(([n, value]) => n === name && value) || [null, null])[1];

// How an output ended, by the fields that say so; an exit status of 0 says nothing.
const endOf = (o, name) => {
  const value = valueOf(o, name);
  return name === "exit" && value === "0" ? null : value;
};

// Each of the reader's outputs that ran on what a stored output ran on, the same duckdb and python, says whether it
// is the same, the same text that ended the same way, and else stands compared with it, with what differs in how
// the two ended; the others show as they are.
function mineHtml(outs, stored) {
  const html = [];
  const rest = [];
  for (const o of outs) {
    const twin = stored.find((s) => valueOf(s, "duckdb") === valueOf(o, "duckdb") && valueOf(s, "python") === valueOf(o, "python"));
    if (!twin) {
      rest.push(o);
      continue;
    }
    const ends = ["exit", "stopped"].filter((name) => endOf(twin, name) !== endOf(o, name)).map((name) => `${name}: ${endOf(o, name) || "none"} in yours, ${endOf(twin, name) || "none"} in the stored one`);
    const label = esc(R.outputLabel(o));
    const key = `mine.${R.keyOf(JSON.stringify([twin.fields, twin.text, o.fields, o.text]))}`;
    if (twin.text === o.text && !ends.length) html.push(`<p class="cd-mine-same" data-cd="run-same">${I.check}Your output on ${label} is the same as the stored one.</p>`);
    else if (twin.text === o.text) html.push(`<div class="cd-mine-differs" data-cd="run-differs"><p>Your output on ${label} differs from the stored one in how it ended: ${esc(ends.join("; "))}. The text is the same; the stored one shows first.</p>${R.outputsHtml([twin], `${key}:stored`)}${R.outputsHtml([o], `${key}:yours`)}</div>`);
    else html.push(`<div class="cd-mine-differs" data-cd="run-differs"><p>Your output on ${label} differs from the stored one${ends.length ? `, also in how it ended: ${esc(ends.join("; "))}` : ""}:</p>${R.outputsHtml([twin, o], key, ["the stored one", "yours"])}</div>`);
  }
  if (rest.length) html.push(R.outputsHtml(rest, `mine.${R.keyOf(JSON.stringify(rest.map((o) => [o.fields, o.text])))}`));
  return html.join("");
}

// What a run shows under a part of its script: each configuration as it goes; then, for outputs that went into the
// text, only what did not go, and for outputs of the reader's alone, those outputs, compared with the block's own,
// and once for the run, under its first part, what can be done with them.
function liveHtml(batch, part, run) {
  const discard = (words) => `<button type="button" class="btn xs" data-act="run-discard" data-cd="run-discard" data-batch="${esc(batch.id)}">${words}</button>`;
  if (batch.active) {
    const what = batch.name ? `${esc(batch.name)}, from its first part,` : "the block";
    return `<div class="cd-live" data-cd="run-progress"><div class="cd-live-head">${spinHtml()}<b>Running ${what}</b><span class="muted">in a folder of its own, with your permissions</span></div>${batch.runs.map((r) => runRowHtml(batch, r, part)).join("")}</div>`;
  }
  if (batch.goes === "text") return batch.failed.length || batch.note ? `<div class="cd-live cd-live-done" data-cd="run-done">${failedHtml(batch)}${discard("Dismiss")}</div>` : "";
  const outs = batch.result ? batch.result[part - 1] || [] : [];
  const first = part === 1;
  const held = batch.posting ? " disabled" : "";
  const action = !first || !batch.result ? "" : batch.goes === "file" ? `<button type="button" class="btn xs primary" data-act="run-keep" data-cd="run-keep" data-batch="${esc(batch.id)}" title="Make an edit of the file with these outputs after the block, as the file editor would">Keep as a suggested edit</button>` : batch.reply ? `<button type="button" class="btn xs primary" data-act="run-reply" data-cd="run-reply" data-batch="${esc(batch.id)}" title="Reply with the block and these outputs"${held}>Post as a reply</button>` : "";
  const note = `Only you see it, and it is gone when you reload the page${batch.goes === "file" ? "; the file does not change" : ""}.`;
  const head = `<div class="cd-mine-head">${I.eye}<b>Your run.</b><span data-cd="run-private">${note}</span><span class="grow"></span>${action}${first ? discard("Discard") : ""}</div>`;
  return `<div class="cd-mine" data-cd="run-result">${head}${first ? failedHtml(batch) : ""}${outs.length ? mineHtml(outs, run ? run.outputs : []) : ""}</div>`;
}

const KIND_WORDS = { sql: "SQL", python: "Python" };

// In the Write tab the blocks are not drawn, so Run for the block the caret is in, and the runs, show under the text.
function stripHtml(key) {
  const caret = caretHtml(key);
  return `<div class="cd-strip-caret" data-cd="run-caret" data-drawn="${drawnKey(caret)}" data-caret="${caretOf(S.comp.get(key))}">${caret}</div><div class="cd-strip-runs">${stripRunsHtml(key)}</div>`;
}

// The place of the caret the strip's Run follows, which the page shows on the strip.
const caretOf = (c) => (c && c.caret != null ? String(c.caret) : "");

function stripRunsHtml(key) {
  const textKey = JSON.stringify(["comp", key]);
  return Array.from(RUN.batches.values())
    .filter((b) => b.textKey === textKey && (b.active || b.failed.length || b.note))
    .map((b) => {
      const what = b.name ? esc(b.name) : `${KIND_WORDS[b.kind]} block ${b.index + 1}`;
      const rows = b.active ? b.runs.map((r) => runRowHtml(b, r, null)).join("") : `${failedHtml(b)}<button type="button" class="btn xs" data-act="run-discard" data-cd="run-discard" data-batch="${esc(b.id)}">Dismiss</button>`;
      return `<div class="cd-live" data-cd="run-progress"><div class="cd-live-head">${b.active ? spinHtml() : ""}<b>${b.active ? "Running" : "Ran"} ${what}</b></div>${rows}</div>`;
    })
    .join("");
}

// Rule 80: Run for the block the caret is in, which runs it as Shift Enter does. The caret is where the reader last
// put it, since a text drawn anew without the focus has its own at the start.
function caretHtml(key) {
  const c = S.comp.get(key);
  const blocks = c ? R.readRunBlocks(c.text) : [];
  if (!blocks.length) return "";
  const index = c.caret == null ? null : R.runBlockAt(c.text, c.caret, blocks);
  if (index == null) return '<span class="muted">Put the caret in a block to run it.</span>';
  const textKey = JSON.stringify(["comp", key]);
  const b = Object.assign(blocks[index], { textKey });
  const { id, batch } = shownBatch(b);
  const what = b.name ? `the script ${esc(b.name)}, from its first part` : `the ${KIND_WORDS[b.kind]} block the caret is in`;
  return `<span class="cd-caret-run" data-cd="run-at-caret" data-text-key="${esc(textKey)}" data-index="${index}">${goHtml(b, id, !!batch && batch.active)}</span><span class="muted">${what}</span>`;
}

// What a Run says, the same for two drawings of one state, which differ only in the clock a spinner starts from.
const drawnKey = (html) => R.keyOf(html.replace(/animation-delay: -\d+ms/g, ""));

// A button drawn anew between its press and its release gets no click, so the strip's Run is drawn again only when
// what it says changed. The text and the caret change it, and so do a run, a choice and what the server offers, which
// ask for it anew.
function syncCaret(key, anew = false) {
  const c = S.comp.get(key);
  for (const el of document.querySelectorAll("[data-cd=run-strip] > [data-cd=run-caret]")) {
    if (el.parentElement.dataset.key !== key || !c) continue;
    if (!anew && el._text === c.text && el._caret === c.caret) continue;
    const html = caretHtml(key);
    const drawn = drawnKey(html);
    if (el.dataset.drawn !== drawn) {
      el.innerHTML = html;
      el.dataset.drawn = drawn;
    }
    Object.assign(el, { _text: c.text, _caret: c.caret });
    el.dataset.caret = caretOf(c);
  }
}

function followCaret(ta) {
  const c = S.comp.get(ta.dataset.key);
  if (!c) return;
  c.caret = ta.selectionStart;
  syncCaret(c.key);
}

// Draws again what the page shows of a script's runs: on each of its blocks, and under the text it is written in.
function refreshScript(textKey, kind, name, index) {
  const at = textAt(textKey);
  const blocks = at ? R.readRunBlocks(at.text) : [];
  for (const el of document.querySelectorAll("[data-cd=runnable]")) {
    if (el.dataset.textKey !== textKey || el.dataset.kind !== kind) continue;
    if (name ? el.dataset.name !== name : Number(el.dataset.index) !== index) continue;
    const run = blocks[Number(el.dataset.index)];
    if (run && run.kind === kind) refreshBlock(el, Object.assign(run, { textKey }));
  }
  const k = JSON.parse(textKey);
  if (k[0] !== "comp") return;
  for (const strip of document.querySelectorAll("[data-cd=run-strip]")) {
    const runs = strip.dataset.key === k[1] && strip.querySelector(":scope > .cd-strip-runs");
    if (runs) runs.innerHTML = stripRunsHtml(k[1]);
  }
  syncCaret(k[1], true);
}

const refreshBatch = (batch) => refreshScript(batch.textKey, batch.kind, batch.name, batch.index);

function refreshBlock(el, run) {
  const parts = runParts(run);
  const go = el.querySelector(":scope > .cd-run-src [data-cd=run-go]");
  if (go) go.outerHTML = parts.go;
  const live = el.querySelector(":scope > [data-cd=run-live]");
  if (live) live.innerHTML = parts.live;
}

async function runBlock(textKey, index) {
  const first = scriptAt(textKey, index);
  if (!first) {
    toast("The block is no longer where it was; run it where it stands now.");
    return;
  }
  const was = RUN.batches.get(first.id);
  if ((was && was.active) || RUN.pending.has(first.id)) return;
  RUN.pending.add(first.id);
  try {
    if (!RUN.runtimes) await loadRuntimes();
  } finally {
    RUN.pending.delete(first.id);
  }
  const s = scriptAt(textKey, index);
  if (!s) return;
  const configs = chosenFor(s.id, s.kind, s.block.outputs);
  if (!RUN.runtimes || nothingFor(s.kind) || !configs.length) {
    openPicker(textKey, index);
    return;
  }
  confirmRun(s, configs);
}

// A Run without anything to run on starts nothing and says why. The question before someone else's code holds the
// code it shows, and that code is what runs.
function confirmRun(s, configs) {
  if (!configs.length) {
    toast(nothingFor(s.kind) ? `${nothingFor(s.kind)}.` : "Nothing is checked to run it on: choose in the picker, the control beside Run.");
    return;
  }
  const who = ownerOf(s);
  if (who.own || isTrusted(who.author)) {
    begin(s, configs, who);
    return;
  }
  RUN.ask = { script: s, configs, author: who.author, where: s.at.where, code: s.parts.map((p) => p.code).join("\n") };
  openRunDialog("run-trust");
  const yes = document.querySelector("[data-cd=trust-run]");
  if (yes) yes.focus();
}

// Rule 78: the answer runs what the question showed. Where the block's code or its author changed meanwhile, as when
// a poll brought a new text, the question is asked again for what stands there now.
function answeredYes() {
  const a = RUN.ask;
  if (!a) return;
  RUN.ask = null;
  closeRunDialog();
  const now = scriptAt(a.script.textKey, a.script.block.index);
  const same = !!now && now.id === a.script.id && now.parts.length === a.script.parts.length && now.parts.every((p, n) => p.code === a.script.parts[n].code) && ownerOf(now).author === a.author;
  if (same) {
    trust(a.author);
    begin(a.script, a.configs, ownerOf(now));
  } else if (now) confirmRun(now, chosenFor(now.id, now.kind, now.block.outputs).length ? chosenFor(now.id, now.kind, now.block.outputs) : a.configs);
  else toast("The block is no longer where it was, so nothing ran.");
}

function begin(s, configs, who) {
  const was = RUN.batches.get(s.id);
  if (was && was.active) return;
  if (!configs.length) {
    confirmRun(s, configs);
    return;
  }
  RUN.choices.set(s.id, configs);
  RUN.last[s.kind] = configs;
  const runs = configs.map((on) => ({ on, state: "queued", view: null, error: null, rid: null, began: null, cancel: false, reading: false, unanswered: null, stopWanted: false }));
  const batch = { id: s.id, textKey: s.textKey, kind: s.kind, name: s.name, index: s.block.index, codes: s.parts.map((p) => p.code), goes: s.at.goes, reply: s.at.reply || null, path: s.at.path || null, author: who.author, own: who.own, runs, active: true, failed: [], note: null, result: null, written: null, abandoned: false, posting: false };
  RUN.batches.set(s.id, batch);
  for (const r of runs) RUN.queue.push([batch, r]);
  refreshBatch(batch);
  // What was run on last is what every script without a choice of its own runs on now.
  refreshAllGo();
  if (storedKey()) pump();
  else askKey(null);
}

// A read or a stop that gets no answer within a few seconds counts as unanswered, and is asked again. A start is
// never given up, since the server starts a run before it answers: past the deadline late is called, and the same
// request is waited for.
const ANSWER_MS = 6000;
async function runRequest(method, url, body, late) {
  const options = { method, headers: { "X-Coduck-Key": storedKey() || "" } };
  if (method !== "GET") options.headers["X-Coduck"] = "1";
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const ended = new AbortController();
  const timer = setTimeout(() => (late ? late() : ended.abort()), ANSWER_MS);
  if (!late) options.signal = ended.signal;
  try {
    return await getJson(url, options);
  } catch (err) {
    if (ended.signal.aborted) throw new Error(`no answer within ${ANSWER_MS / 1000} s`);
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

function pump() {
  while (RUN.going < MOST_GOING && RUN.queue.length && !RUN.waitingKey && !RUN.slotWait) {
    const [batch, r] = RUN.queue.shift();
    if (r.state === "queued" || r.state === "waiting") startRun(batch, r);
  }
}

// A start the server refuses while it runs two, of this review or another, waits for one of them to end; one it
// refuses while the listing then shows a free place is tried once again, as the place may have freed meanwhile. A
// Cancel pressed before the server answered is sent once the answer names the run.
async function startRun(batch, r) {
  RUN.going += 1;
  const waited = r.state === "waiting";
  r.state = "starting";
  refreshBatch(batch);
  const late = () => {
    r.unanswered = "The server has not answered the start yet; the page waits for its answer and sends it no second start.";
    refreshBatch(batch);
  };
  try {
    const got = await runRequest("POST", `${apiUrl(S.repo, S.number)}/runs`, { kind: batch.kind, file: batch.name, parts: batch.codes, on: r.on }, late);
    r.unanswered = null;
    r.rid = got.run;
    r.state = "going";
    r.began = Date.now();
    if (r.cancel) stopRun(r);
    watch();
  } catch (err) {
    RUN.going -= 1;
    r.unanswered = null;
    const place = err.status === 409 && !r.cancel ? await placeOnServer() : null;
    if (r.cancel) {
      r.state = "cancelled";
      settle(batch);
    } else if (err.status === 403 || (place && place.refused && place.refused.status === 403)) {
      r.state = waited ? "waiting" : "queued";
      RUN.queue.unshift([batch, r]);
      askKey(err.status === 403 ? err.message : place.refused.message);
    } else if (place && place.full) {
      r.state = "waiting";
      RUN.queue.unshift([batch, r]);
      RUN.slotWait = true;
      listSoon();
    } else if (place && place.free && !r.retried) {
      r.retried = true;
      r.state = "queued";
      RUN.queue.unshift([batch, r]);
    } else {
      r.state = "unstarted";
      r.error = place && place.refused ? place.refused.message : err.message;
      settle(batch);
    }
    pump();
  }
  refreshBatch(batch);
}

// Whether the server has a free place, has none, or refused to say.
async function placeOnServer() {
  try {
    const got = await runRequest("GET", `${apiUrl(S.repo, S.number)}/runs`);
    noteListed(got);
    return got.going >= got.most ? { full: true } : { free: true };
  } catch (err) {
    return { refused: err };
  }
}

const waitingForPlace = () => Array.from(RUN.batches.values()).some((b) => b.runs.some((r) => r.state === "waiting"));

// A listing refused while a run waits for a place ends the wait as a refused read ends a run: for the key it asks
// for the key, otherwise the waiting runs end with the server's words.
function listingRefused(err) {
  if (!waitingForPlace() || !refusal(err)) return;
  if (err.status === 403) {
    askKey(err.message);
    return;
  }
  for (const [batch, r] of RUN.queue.splice(0)) {
    if (r.state !== "waiting") {
      RUN.queue.push([batch, r]);
      continue;
    }
    r.state = "unstarted";
    r.error = err.message;
    settle(batch);
    refreshBatch(batch);
  }
  RUN.slotWait = false;
  listSoon();
  pump();
}

function watch() {
  if (!RUN.timer) RUN.timer = setInterval(watchRuns, WATCH_MS);
}

function watchRuns() {
  const going = [];
  for (const batch of RUN.batches.values()) for (const r of batch.runs) if (r.state === "going") going.push([batch, r]);
  if (!going.length) {
    clearInterval(RUN.timer);
    RUN.timer = 0;
    return;
  }
  if (RUN.waitingKey) return;
  for (const [batch, r] of going) {
    if (r.stopWanted && !r.stopping) stopRun(r);
    if (!r.reading) readRun(batch, r);
  }
}

// A run ends for the page when the server says so, or when the server refuses to read it, with its words; while the
// server does not answer, the run says so and the page asks again.
function lose(batch, r, error) {
  if (r.state !== "going") return;
  r.state = "lost";
  r.error = error;
  RUN.going -= 1;
  settle(batch);
  pump();
}

const refusal = (err) => err.status >= 400 && err.status < 500;
const unanswered = (err) => `The server does not answer (${err.message}); the page asks again.`;

async function readRun(batch, r) {
  r.reading = true;
  try {
    r.view = await runRequest("GET", `/api/runs/${encodeURIComponent(r.rid)}`);
    r.unanswered = null;
    if (r.view.limits) RUN.limits = r.view.limits;
    if (r.view.phase === "done" && r.state === "going") {
      r.state = "ended";
      RUN.going -= 1;
      settle(batch);
      pump();
    }
  } catch (err) {
    if (err.status === 403) askKey(err.message);
    else if (refusal(err)) lose(batch, r, err.status === 404 ? "The server no longer knows this run: it stopped or started again meanwhile" : err.message);
    else r.unanswered = unanswered(err);
  } finally {
    r.reading = false;
  }
  refreshBatch(batch);
}

function cancelRun(batch, n) {
  const r = batch.runs[n];
  if (!r) return;
  if (r.state === "queued" || r.state === "waiting") {
    r.state = "cancelled";
    settle(batch);
  } else if (r.state === "starting") r.cancel = true;
  else if (r.state === "going") stopRun(r);
  refreshBatch(batch);
}

async function stopRun(r) {
  r.stopAsked = true;
  r.stopWanted = false;
  r.stopping = true;
  const batch = Array.from(RUN.batches.values()).find((b) => b.runs.includes(r));
  try {
    r.view = await runRequest("DELETE", `/api/runs/${encodeURIComponent(r.rid)}`);
    r.unanswered = null;
  } catch (err) {
    if (err.status === 403) {
      r.stopWanted = true;
      askKey(err.message);
    } else if (refusal(err) && batch) lose(batch, r, err.message);
    else {
      r.unanswered = unanswered(err);
      r.stopWanted = true;
    }
  } finally {
    r.stopping = false;
  }
  if (batch) refreshBatch(batch);
}

function settle(batch) {
  if (!batch.active || batch.runs.some((r) => ACTIVE.includes(r.state))) return;
  batch.active = false;
  deliver(batch);
}

// A text closed while its block runs keeps no outputs of that run, which is stopped, and the page says so.
function closeText(textKey) {
  if (abandonRuns(textKey)) toast(STOPPED_BY_CLOSE);
}

// Every run of the page whose text left it, however it left (posted, deleted, removed, here or in another tab), is
// stopped, and the page says so; what such a run gave to the reader alone has nowhere to show and goes too. A read
// of the review that failed in part says nothing of what left.
function sweepRuns() {
  if (!S.rv || S.stale) return;
  let stopped = false;
  for (const batch of Array.from(RUN.batches.values())) {
    if (batch.abandoned || textAt(batch.textKey)) continue;
    if (batch.active) stopped = abandonRuns(batch.textKey) || stopped;
    else RUN.batches.delete(batch.id);
  }
  if (stopped) toastToo(STOPPED_BY_LEAVING);
}

// Rule 78: a text saved or posted while its block runs keeps no outputs of that run, which is stopped.
function abandonRuns(textKey) {
  let any = false;
  for (const batch of RUN.batches.values()) {
    if (batch.textKey !== textKey || !batch.active) continue;
    any = true;
    batch.abandoned = true;
    batch.runs.forEach((r, n) => cancelRun(batch, n));
  }
  return any;
}

const printableHeader = (header) => Object.fromEntries(Object.entries(header || {}).map(([name, value]) => [name, Array.isArray(value) ? value.map((v) => R.printable(String(v))) : value == null ? value : R.printable(String(value))]));

// Each run that ran a part gives an output for every part, from the header and text the server measured, as text:
// terminal sequences and control characters taken out of both. A run in which no part ran gives none, and says why,
// with what it printed while it prepared.
function deliver(batch) {
  if (batch.abandoned) {
    RUN.batches.delete(batch.id);
    refreshBatch(batch);
    return;
  }
  const made = [];
  batch.failed = [];
  const failure = (r, words) => batch.failed.push({ words: `${onLabel(r.on)}: ${words}`, printed: r.view && r.view.outcome === "failed" ? R.printable(r.view.prepareText || "") : "" });
  for (const r of batch.runs) {
    const v = r.view;
    if (r.state !== "ended") {
      failure(r, phaseOf(r)[1]);
      continue;
    }
    if (v.outcome === "failed" || !v.parts.some((p) => p.ran)) {
      failure(r, v.error || "stopped before any part ran");
      continue;
    }
    try {
      made.push(v.parts.map((p) => R.writeOutput(printableHeader(p.header), R.printable(p.text))));
    } catch (err) {
      failure(r, err.message);
      continue;
    }
    if (v.error) failure(r, v.error);
  }
  const perPart = batch.codes.map((_, n) => made.map((outputs) => outputs[n]));
  if (batch.goes === "text") {
    if (made.length) writeIntoText(batch, perPart);
    if (!batch.failed.length && !batch.note) RUN.batches.delete(batch.id);
  } else if (made.length) {
    batch.written = perPart;
    batch.result = perPart.map((list) => list.map(R.readWritten));
  }
  refreshBatch(batch);
}

// The blocks of a text that are the parts that ran: those of its name, or the block alone at the place the run was
// started from, while their code is what was sent; else null.
function partsIn(batch, text) {
  const blocks = R.readRunBlocks(text);
  const parts = batch.name ? blocks.filter((b) => b.kind === batch.kind && b.name === batch.name) : [blocks[batch.index]].filter((b) => b && b.kind === batch.kind && !b.name);
  return parts.length === batch.codes.length && parts.every((b, n) => b.code === batch.codes[n]) ? parts : null;
}

function writeIntoText(batch, perPart) {
  const at = textAt(batch.textKey);
  if (!at) {
    batch.note = "The text the block stood in was closed, so its outputs were not written.";
    return;
  }
  const parts = partsIn(batch, at.text);
  if (!parts) {
    batch.note = "The code changed while it ran, so its outputs were not written into the text.";
    return;
  }
  setText(batch.textKey, R.putOutputs(at.text, parts.map((b, n) => ({ index: b.index, outputs: perPart[n] }))));
}

// A text being written takes the new text where it is shown, with the caret and the scroll where they were.
function setText(textKey, text) {
  const k = JSON.parse(textKey);
  const field = k[0] === "comp" ? `textarea[data-key="${cssEsc(k[1])}"]` : k[0] === "note-edit" ? "[data-cd=note-text]" : "[data-cd=summary-text]";
  const ta = document.querySelector(field);
  const caret = ta && document.activeElement === ta ? [ta.selectionStart, ta.selectionEnd] : null;
  const scroll = ta ? ta.scrollTop : 0;
  const c = k[0] === "comp" ? S.comp.get(k[1]) : null;
  const old = c ? c.text : ta ? ta.value : "";
  const kept = R.movedBy(old, text);
  if (k[0] === "comp") {
    if (!c) return;
    c.text = text;
    if (c.caret != null) c.caret = kept(c.caret);
    if (c.kind === "file" || c.kind === "desc") {
      if (ta) {
        ta.value = text;
        syncEditor(ta, c);
      }
    } else replaceComposer(c.key);
  } else if (k[0] === "note-edit" && S.noteEdit) {
    S.noteEdit.text = text;
    if (ta) ta.value = text;
    syncNoteEditor();
  } else if (k[0] === "tdialog" && S.tdialog) {
    S.tdialog.text = text;
    if (ta) ta.value = text;
    syncTaskDialog();
  }
  const now = document.querySelector(field);
  if (!now) return;
  now.scrollTop = scroll;
  if (caret) {
    now.focus({ preventScroll: true });
    const from = kept(caret[0]);
    now.setSelectionRange(from, Math.max(from, kept(caret[1])));
  }
  if (k[0] === "comp" && S.comp.get(k[1])) syncSubmit(now, S.comp.get(k[1]));
}

// Rule 78: a reply with the block, all its parts, and the outputs of this reader's run, as runnable blocks again,
// so that it stands on its own.
function replyText(batch) {
  const said = andList(batch.result[0].map(outputWords));
  const intro = batch.own ? `Ran my block again on ${said}:` : `Ran ${batch.author}'s block on ${said}:`;
  const parts = batch.codes.map((code, n) => [R.runBlockText(batch.kind, batch.name, code), ...batch.written[n]].join("\n"));
  return `${intro}\n\n${parts.join("\n")}`;
}

// A reply is posted once, however often its button is pressed while it goes.
function postReply(batch) {
  if (batch.posting) return;
  batch.posting = true;
  refreshBatch(batch);
  const mode = modeNow();
  const body = replyText(batch);
  write(
    () => act({ kind: "reply", thread: batch.reply, body }, mode),
    () => {
      RUN.batches.delete(batch.id);
      toast(mode === "scratch" ? "Added as a draft reply with the block and your outputs; Post all posts it." : "Posted as a reply with the block and your outputs.");
    },
  ).finally(() => {
    batch.posting = false;
    if (RUN.batches.get(batch.id) === batch) refreshBatch(batch);
  });
}

// Rule 78 and rule 22: the outputs kept as an edit of the file, made as the file editor makes one, from the text
// the editor would open on, with the outputs after the block in it.
function keepAsEdit(batch) {
  const path = batch.path;
  const key = `file:${path}`;
  if (S.comp.has(key)) {
    toast(`An edit of ${path} is open in the editor: save or cancel it first, then keep the outputs.`);
    return;
  }
  if (fileMark(path).taken) {
    toast(takenNote(path));
    return;
  }
  const from = editStart(path);
  const parts = from.text == null ? null : partsIn(batch, from.text);
  if (!parts) {
    toast(`The block is not the same in your edit of ${path}, so the outputs have no place there.`);
    return;
  }
  const text = R.putOutputs(from.text, parts.map((b, n) => ({ index: b.index, outputs: batch.written[n] })));
  S.comp.set(key, { key, kind: "file", path, commit: from.commit, text, base: from.text, by: branchOwns(), draft: from.draft, replaces: from.replaces });
  RUN.batches.delete(batch.id);
  refreshBatch(batch);
  saveEditor(key);
}

// The runs of this review that go on the server and that this page did not start, as from another tab or before a
// reload, show above the review with Cancel; a run that waits for a place starts when the server has one. Without
// the key the page asks nothing of them.
function listRuns() {
  if (!storedKey() || !S.rv || RUN.waitingKey) return Promise.resolve();
  if (RUN.listing) return RUN.listing;
  RUN.listing = runRequest("GET", `${apiUrl(S.repo, S.number)}/runs`)
    .then(noteListed, listingRefused)
    .finally(() => {
      RUN.listing = null;
    });
  return RUN.listing;
}

function noteListed(got) {
  RUN.limits = got.limits || RUN.limits;
  const starting = Array.from(RUN.batches.values()).some((b) => b.runs.some((r) => r.state === "starting"));
  if (!starting) {
    const mine = new Set(Array.from(RUN.batches.values()).flatMap((b) => b.runs.map((r) => r.rid)).filter(Boolean));
    const others = got.runs.filter((run) => !mine.has(run.id));
    for (const id of Array.from(RUN.stopping)) if (!others.some((run) => run.id === id)) RUN.stopping.delete(id);
    if (JSON.stringify(others) !== JSON.stringify(RUN.others)) {
      RUN.others = others;
      renderChrome();
    }
  }
  if (RUN.slotWait && got.going < got.most) {
    RUN.slotWait = false;
    pump();
  }
  listSoon();
}

// While runs of others show or one of the page's waits for a place, the list is asked for every second.
function listSoon() {
  if (RUN.slotWait && !waitingForPlace()) RUN.slotWait = false;
  const wanted = RUN.others.length > 0 || RUN.slotWait;
  if (wanted && !RUN.listTimer) RUN.listTimer = setInterval(listRuns, 1000);
  if (!wanted && RUN.listTimer) {
    clearInterval(RUN.listTimer);
    RUN.listTimer = 0;
  }
}

function othersHtml() {
  if (!RUN.others.length) return "";
  const rows = RUN.others.map((o) => {
    const stopping = RUN.stopping.has(o.id);
    const phase = stopping ? "Stopping" : o.phase === "preparing" ? "Preparing" : "Running";
    return `<div class="cd-other" data-cd="other-run" data-run="${esc(o.id)}"><span class="cd-chip">${esc(onLabel(o.on))}</span><span>${o.kind === "sql" ? "SQL" : "Python"}${o.file ? ` <code>${esc(o.file)}</code>` : " block"}</span><span class="muted" data-cd="other-phase">${phase}</span><span class="grow"></span><button type="button" class="btn xs" data-act="other-cancel" data-cd="other-cancel" data-run="${esc(o.id)}"${stopping ? " disabled" : ""}>${stopping ? "Stopping" : "Cancel"}</button></div>`;
  });
  return `<div class="cd-others" data-cd="other-runs"><p class="cd-others-p">Runs of this review not started by this page, as from another tab or before a reload: what they print is not written here.</p>${rows.join("")}</div>`;
}

async function cancelOther(id) {
  RUN.stopping.add(id);
  renderChrome();
  try {
    await runRequest("DELETE", `/api/runs/${encodeURIComponent(id)}`);
  } catch (err) {
    RUN.stopping.delete(id);
    if (err.status === 403) {
      RUN.cancelLater.add(id);
      askKey(err.message);
    } else toast(`The run was not stopped: ${err.message}`);
    renderChrome();
  }
  listRuns();
}

// Run says what it runs on once the page knows what the server offers, which it asks for when the review opens.
function refreshAllGo() {
  for (const strip of document.querySelectorAll("[data-cd=run-strip]")) syncCaret(strip.dataset.key, true);
  const texts = new Map();
  for (const el of document.querySelectorAll("[data-cd=runnable][data-text-key]")) {
    const key = el.dataset.textKey;
    if (!texts.has(key)) {
      const at = textAt(key);
      texts.set(key, at ? R.readRunBlocks(at.text) : []);
    }
    const run = texts.get(key)[Number(el.dataset.index)];
    if (run && run.kind === el.dataset.kind) refreshGo(el, Object.assign(run, { textKey: key }));
  }
}

// What the server offers and what was run on last change only what a Run says, so a Run is drawn again only where
// that changed: a pointer pressed on it keeps its click, and the rest of its block, the reader's outputs among them,
// keeps its place.
function refreshGo(el, run) {
  const go = el.querySelector(":scope > .cd-run-src [data-cd=run-go]");
  if (!go) return;
  const { id, batch } = shownBatch(run);
  const holder = document.createElement("span");
  holder.innerHTML = goHtml(run, id, !!batch && batch.active);
  if (holder.firstElementChild.dataset.drawn !== go.dataset.drawn) go.replaceWith(holder.firstElementChild);
}

function insertBlock(key, kind) {
  const c = S.comp.get(key);
  if (!c) return;
  const ta = c.tab === "write" ? document.querySelector(`textarea[data-key="${cssEsc(key)}"]`) : null;
  const [from, to] = ta ? [ta.selectionStart, ta.selectionEnd] : [c.text.length, c.text.length];
  const before = c.text.slice(0, from);
  const after = c.text.slice(to);
  const lead = !before || before.endsWith("\n\n") ? "" : before.endsWith("\n") ? "\n" : "\n\n";
  const open = "`".repeat(3) + `${kind} run\n`;
  c.text = `${before}${lead}${open}\n${"`".repeat(3)}\n${after && !after.startsWith("\n") ? "\n" : ""}${after}`;
  c.tab = "write";
  replaceComposer(key);
  const caret = before.length + lead.length + open.length;
  focusComposer(key, { start: caret, end: caret });
  const now = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
  if (now) syncSubmit(now, c);
}

// The text a field holds, by the key its blocks render under.
function fieldTextKey(el) {
  if (el.matches("textarea[data-key]") && S.comp.has(el.dataset.key)) return JSON.stringify(["comp", el.dataset.key]);
  if (el.matches("[data-cd=note-text]") && S.noteEdit) return JSON.stringify(["note-edit"]);
  if (el.matches("[data-cd=summary-text]") && S.tdialog) return JSON.stringify(["tdialog"]);
  return null;
}

// Rule 70: a part is found by the text it was rendered from, since a block of the same name in another comment is
// a script of its own.
function showPart(el) {
  const from = el.closest("[data-cd=runnable]");
  const to = Array.from(document.querySelectorAll("[data-cd=runnable]")).find((b) => b.dataset.text === from.dataset.text && b.dataset.script === from.dataset.script && b.dataset.part === el.dataset.to);
  if (!to) return;
  if (to.closest(".col, .ov")) reveal(to);
  else {
    to.scrollIntoView({ block: "start" });
    flash(to);
  }
}
