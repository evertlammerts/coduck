import { Redline as R } from "./core.js";
import { RedlineTasks as T } from "./tasks.js";
import { esc, S, I, plural, reviewUrl, send, toast, finished, modeNow, andList } from "./state.js";
import { statusHtml } from "./list.js";
import { renderModal, rerender, reload, queued, act } from "./review.js";
import { renderMermaid } from "./files.js";
import { switchTab } from "./app.js";

export { NO_MARK, tasksNow, taskOf, renderTasks, renderTaskMenu, openTaskMenu, takenNote, shownText, changeTaskFile, stepTask, dropTask, taskDialogHtml, openTaskDialog, syncTaskDialog, sendDialog, confirmNewTask, confirmNewEpic, showTaskFile };

// The Tasks tab: rules 28 and 29. It shows the epic and task files of the branch head under the reviewer's waiting
// changes, and every control sends the new text of the files it changes as edits.
const STATE_CLS = { todo: "todo", "in progress": "prog", paused: "paused", complete: "done", cancelled: "cancel" };
const BLOCKS = new Set(["P", "UL", "OL", "PRE", "BLOCKQUOTE", "TABLE", "HR", "DIV", "H1", "H2", "H3", "H4", "H5", "H6"]);
const NO_MARK = { draft: null, withdraws: [], pending: [], builds: [], stale: false, taken: false };
// The tab changes files only on an open review whose branch exists, and only while it holds the epic and task
// files of the head the review is shown at: a change is built on those files.
const canChangeTasks = () => !finished() && !!S.rv.head && !!S.tasks && !S.tasks.error && S.tasks.head === S.rv.head;

function tasksNow() {
  const head = S.tasks ? S.tasks.files : new Map();
  const lay = finished() ? { files: new Map(head), marks: new Map() } : T.overlay(head, S.rv.edits, S.rv.drafts);
  const epics = Array.from(lay.files.keys()).filter(T.isEpic).sort();
  const path = epics.includes(S.epic) ? S.epic : epics[0] || null;
  return { head, lay, epics, path, board: path ? T.board(lay.files, path) : null };
}

const taskOf = (v, path) => (v.board && v.board.by.get(path)) || (v.lay.files.has(path) ? T.readTask(v.lay.files, path) : null);

function waitingHtml(lay, path) {
  const m = lay.marks.get(path);
  if (!m) return "";
  const out = [];
  if (m.draft || m.withdraws.length) out.push('<span class="lbl lbl-draft" data-rl="waiting" data-waits="draft" title="A draft of yours changes this file; Post all posts it">draft</span>');
  if (m.pending.length && !m.stale) out.push('<span class="lbl lbl-edit" data-rl="waiting" data-waits="pull" title="An edit of yours changes this file; it is on the branch once redline pull has run and its result is committed">waiting for redline pull</span>');
  if (m.taken) out.push('<span class="lbl lbl-edit" data-rl="waiting" data-waits="commit" title="redline pull took your edit of this file into the worktree; it is on the branch once that is committed">taken in, not committed yet</span>');
  if (m.stale) out.push('<span class="lbl lbl-stale" data-rl="waiting" data-waits="earlier" title="An earlier change of yours to this file still waits and does not show here: the file changed on the branch since, or several edits of it wait. A new change builds on the file as the branch has it, and replaces a draft of it.">an earlier change waits</span>');
  return out.join("");
}

function statePill(t, plain) {
  if (t.missing) return '<span class="tk-state s-bad" data-rl="state" data-state="" title="The epic links to a file that does not exist">no file</span>';
  if (!t.header.ok) return '<span class="tk-state s-bad" data-rl="state" data-state="" title="redline cannot read the header of this file">header</span>';
  const cls = t.state ? STATE_CLS[t.state] : "bad";
  const label = esc(t.state || (t.stateRaw ? `${t.stateRaw}?` : "no state"));
  if (plain || !canChangeTasks()) return `<span class="tk-state s-${cls}" data-rl="state" data-state="${esc(t.state || "")}">${label}</span>`;
  return `<button type="button" class="tk-state s-${cls}" data-act="task-state-menu" data-rl="state" data-state="${esc(t.state || "")}" data-path="${esc(t.path)}" title="${t.state ? "Change the state" : "Not one of the five states; pick one"}">${label}${I.down}</button>`;
}

const projectChip = (name) => `<a class="pchip" href="/?project=${encodeURIComponent(name)}" title="Every review of ${esc(name)}, across repos">${I.project}${esc(name)}</a>`;
const requestLink = (raw) => `<a href="${esc(R.referenceUrl(...raw.split("#")))}" target="_blank" rel="noopener noreferrer">${esc(raw)}</a>`;

function taskMetaHtml(v, t) {
  const out = [];
  for (const w of t.waits) {
    const other = w.path && taskOf(v, w.path);
    if (!other) out.push(`<span class="tk-m bad">waits for ${esc(w.raw)}</span>`);
    else out.push(`<span class="tk-m${other.state === "complete" || other.state === "cancelled" ? " done" : ""}">waits for <button type="button" class="link" data-act="task-open" data-path="${esc(w.path)}">${esc(other.title)}</button></span>`);
  }
  if (t.requests.length) {
    const shown = t.requests.slice(0, 2).map((r) => (r.ok ? requestLink(r.raw) : `<span class="bad">${esc(r.raw)}</span>`));
    out.push(`<span class="tk-m">${shown.join(", ")}${t.requests.length > 2 ? ` and ${t.requests.length - 2} more` : ""}</span>`);
  }
  if (t.boxes.total) out.push(`<span class="tk-m${t.boxes.done === t.boxes.total ? " ok" : ""}" title="Boxes ticked in the task's text">${I.check}${t.boxes.done} of ${t.boxes.total}</span>`);
  const wrong = t.problems.filter(([, reason]) => !reason.startsWith("it waits for ") || reason.includes("itself"));
  if (wrong.length && t.header.ok && t.state) out.push(`<span class="tk-m bad" title="${esc(wrong.map(([, reason]) => reason).join("; "))}">${plural(wrong.length, "problem")}</span>`);
  out.push(waitingHtml(v.lay, t.path));
  return out.join("");
}

// A rendered task item in two parts: its first paragraph, and the rest, which is its summary.
function splitItem(li) {
  const kids = Array.from(li.childNodes).filter((n) => n.nodeType !== 3 || n.nodeValue.trim());
  const html = (nodes) => nodes.map((n) => (n.nodeType === 3 ? esc(n.nodeValue) : n.outerHTML)).join("");
  if (kids.length && kids[0].nodeType === 1 && kids[0].tagName === "P") return { head: kids[0].innerHTML, rest: html(kids.slice(1)) };
  const cut = kids.findIndex((n) => n.nodeType === 1 && BLOCKS.has(n.tagName));
  return cut < 0 ? { head: html(kids), rest: "" } : { head: html(kids.slice(0, cut)), rest: html(kids.slice(cut)) };
}

function epicDoc(v) {
  const b = v.board;
  const can = canChangeTasks();
  const doc = R.renderMarkdown(b.epic.text, b.epic.path, { boxes: can, noHeader: true, textKey: ["epic", b.epic.path] });
  doc.dataset.place = `epic:${b.epic.path}`;
  const byLine = new Map(b.tasks.map((t) => [String(t.item.line), t]));
  const found = Array.from(doc.querySelectorAll("li[data-ls]")).filter((li) => byLine.has(li.dataset.ls));
  let lastList = null;
  for (const li of found) if (!li.parentElement.closest("li")) lastList = li.parentElement;
  // Inner items first, so that a task item nested in a summary is decorated before its parent is rebuilt.
  for (const li of found.slice().reverse()) {
    const t = byLine.get(li.dataset.ls);
    const group = T.siblings(b.epic, t.path);
    const at = group.findIndex((it) => it.path === t.path);
    const link = li.querySelector("a");
    link.classList.add("tk-title");
    link.setAttribute("draggable", "false");
    const part = splitItem(li);
    const p = esc(t.path);
    const tools = can
      ? `<span class="tk-tools"><button type="button" class="icon-btn" data-act="task-summary-open" data-rl="edit-summary" data-path="${p}" title="${t.item.summary ? "Edit the summary" : "Add a summary: a few lines about the task, in the epic"}">${I.pencil}</button><button type="button" class="icon-btn" data-act="task-up" data-rl="move-up" data-path="${p}" title="Move up, with its summary"${at > 0 ? "" : " disabled"}>${I.up}</button><button type="button" class="icon-btn" data-act="task-down" data-rl="move-down" data-path="${p}" title="Move down, with its summary"${at < group.length - 1 ? "" : " disabled"}>${I.dn}</button></span>`
      : "";
    li.dataset.rl = "task-item";
    li.dataset.task = t.path;
    li.className = `tk-item${S.task === t.path ? " sel" : ""}`;
    if (can) li.setAttribute("draggable", "true");
    li.parentElement.classList.add("tk-list");
    li.innerHTML = `<span class="tk-grip"${can ? ' title="Drag to move the task within its list"' : ""}>${can ? I.grip : ""}</span>${statePill(t)}<span class="tk-text">${part.head}</span>${tools}<span class="tk-meta">${taskMetaHtml(v, t)}</span><div class="tk-sum" data-rl="summary">${part.rest}</div>`;
  }
  if (can) {
    const add = '<label class="tk-add">' + I.plus + '<input type="text" data-rl="add-task" placeholder="Add a task: type its title and press Enter" autocomplete="off"></label>';
    if (lastList) lastList.insertAdjacentHTML("afterend", add);
    else doc.insertAdjacentHTML("beforeend", add);
  }
  return doc;
}

function problemsHtml(problems) {
  return problems.length ? `<ul class="tk-problems">${problems.map(([line, reason]) => `<li data-rl="task-problem">Line ${line}: ${esc(reason)}.</li>`).join("")}</ul>` : "";
}

function epicCardHtml(v) {
  const epic = v.board.epic;
  const p = esc(epic.path);
  const edit = canChangeTasks() ? `<button type="button" class="btn sm" data-act="task-edit-text" data-path="${p}" title="Edit the whole file">${I.pencil}Edit text</button>` : "";
  const fields = epic.header.ok ? epic.header.fields.map((f) => `<tr><th>${esc(f.key)}</th><td>${f.key === "project" && epic.project ? projectChip(epic.project) : esc(f.items ? f.items.join(", ") : f.value)}</td></tr>`).join("") : "";
  const head = fields ? `<table class="rl-header tk-header" data-rl="header"><tbody>${fields}</tbody></table>` : "";
  const wrong = epic.problems.length ? `<div class="notice fail tk-wrong"><b>${epic.header.present && !epic.header.ok ? "redline cannot read this header." : "This epic needs a look."}</b>${problemsHtml(epic.problems)}</div>` : "";
  return `<section class="desc-card tk-epic" data-rl="epic" data-path="${p}"><header class="desc-head"><code class="path">${p}</code>${waitingHtml(v.lay, epic.path)}<span class="grow"></span>${edit}</header><div class="tk-top">${wrong}${head}</div><div class="desc-inner tk-doc"></div></section>`;
}

function noEpicHtml(v) {
  const tasks = Array.from(v.lay.files.keys()).filter(T.isTask).sort();
  if (!S.rv.head) return `<section class="tk-none" data-rl="no-epic"><p class="notice">The branch ${esc(S.rv.review.branch)} is gone, so there are no epic and task files to show.</p></section>`;
  const start = canChangeTasks() ? `<p><button type="button" class="btn primary" data-act="epic-new-open" data-rl="new-epic-open">${I.plus}New epic</button></p>` : "";
  const loose = tasks.length ? `<p class="muted">Task files on the branch:</p><ul class="tk-others">${tasks.map((path) => otherTaskHtml(taskOf(v, path))).join("")}</ul>` : "";
  return `<section class="tk-none" data-rl="no-epic"><p class="notice">The branch holds no epic. An epic is a Markdown file whose name ends in <code>.epic.md</code>; each list item of it that begins with a link to a file ending in <code>.task.md</code> is one of its tasks.</p>${start}${loose}</section>`;
}

const otherTaskHtml = (t) => `<li>${statePill(t, true)}<button type="button" class="link" data-act="task-open" data-path="${esc(t.path)}">${esc(t.title)}</button><code class="muted-sm">${esc(t.path)}</code></li>`;

function tasksSideHtml(v) {
  const out = [];
  const start = canChangeTasks() ? `<button type="button" class="btn xs" data-act="epic-new-open" data-rl="new-epic-open">${I.plus}New epic</button>` : "";
  if (v.epics.length > 1 || (v.epics.length && start)) {
    const rows = v.epics.map((path) => `<li><button type="button" class="tk-choice${path === v.path ? " on" : ""}" data-act="epic-choose" data-rl="epic-choice" data-path="${esc(path)}">${esc(T.readEpic(v.lay.files, path).title)}<code class="muted-sm">${esc(path)}</code></button></li>`).join("");
    out.push(`<section class="side-sec"><h3 class="side-h">Epics on the branch ${start}</h3><ul class="side-list">${rows}</ul></section>`);
  }
  if (!v.board) return out.join("");
  const project = v.board.epic.project;
  const others = project && S.listing ? S.listing.reviews.filter((r) => r.project === project && r.state === "open" && !(r.repo === S.repo && r.number === S.number)) : [];
  if (project) {
    const rows = others.map((r) => `<li><a class="tk-review" data-rl="project-review" data-review="${esc(r.repo)}/${r.number}" href="${reviewUrl(r.repo, r.number)}"><span>${esc(r.title)} <span class="muted">#${r.number}</span></span><span class="muted-sm">${esc(r.repo)} ${statusHtml(r.status)}</span></a></li>`).join("");
    out.push(`<section class="side-sec"><h3 class="side-h">Other open reviews of ${projectChip(project)}</h3>${rows ? `<ul class="side-list">${rows}</ul>` : '<p class="side-p">None.</p>'}</section>`);
  }
  const count = (state) => v.board.tasks.filter((t) => t.state === state).length;
  const unread = v.board.tasks.filter((t) => !t.state).length;
  const counts = T.STATES.map((s) => `<div class="side-row"><span class="tk-count"><i class="tk-dot s-${STATE_CLS[s]}"></i>${s}</span><b>${count(s)}</b></div>`).join("") + (unread ? `<div class="side-row"><span class="tk-count"><i class="tk-dot s-bad"></i>no readable state</span><b>${unread}</b></div>` : "");
  out.push(`<section class="side-sec"><h3 class="side-h">Tasks by state</h3>${counts}</section>`);
  if (v.board.others.length) out.push(`<section class="side-sec"><h3 class="side-h">Task files that are no task of this epic</h3><ul class="tk-others">${v.board.others.map(otherTaskHtml).join("")}</ul></section>`);
  return out.join("");
}

function taskPanelHtml(v, path) {
  const t = taskOf(v, path);
  const p = esc(path);
  const can = canChangeTasks();
  const head = `<header class="tk-phead"><code class="path" title="${p}">${p}</code>${waitingHtml(v.lay, path)}<span class="grow"></span><button type="button" class="icon-btn" data-act="task-close" title="Close">${I.x}</button></header>`;
  let card;
  if (!t.header.ok) card = `<div class="notice fail tk-wrong"><b>${t.header.present ? "redline cannot read this header, so its controls are off." : "This file has no header, so it has no state."}</b>${problemsHtml(t.problems)}${can ? "Edit text can repair it." : ""}</div>`;
  else {
    const states = T.STATES.map((s) => `<button type="button" class="s-${STATE_CLS[s]}${t.state === s ? " on" : ""}" data-act="task-set-state" data-rl="panel-state" data-state="${s}" data-path="${p}"${can ? "" : " disabled"}>${s}</button>`).join("");
    const waits = t.waits
      .map((w) => {
        const other = w.path && taskOf(v, w.path);
        const label = other ? `<i class="tk-dot s-${other.state ? STATE_CLS[other.state] : "bad"}" title="${esc(other.state || "no readable state")}"></i><button type="button" class="link" data-act="task-open" data-path="${esc(w.path)}">${esc(other.title)}</button>` : esc(w.raw);
        const drop = can ? `<button type="button" data-act="task-wait-remove" data-rl="wait-remove" data-path="${esc(w.path || w.raw)}" data-task="${p}" data-raw="${esc(w.raw)}" title="No longer wait for it">${I.x}</button>` : "";
        return `<span class="tk-chip${other ? "" : " bad"}">${label}${drop}</span>`;
      })
      .join("");
    const requests = t.requests.map((r) => `<span class="tk-chip${r.ok ? "" : " bad"}">${r.ok ? requestLink(r.raw) : esc(r.raw)}${can ? `<button type="button" data-act="task-pr-remove" data-rl="pr-remove" data-pr="${esc(r.raw)}" data-path="${p}" title="Remove it">${I.x}</button>` : ""}</span>`).join("");
    const more = can ? `<button type="button" class="btn xs" data-act="task-wait-menu" data-rl="wait-add" data-path="${p}">${I.plus}Add</button>` : "";
    const field = can ? `<input type="text" class="tk-in" data-rl="pr-input" data-path="${p}" placeholder="owner/repo#N, then Enter" spellcheck="false" autocomplete="off">` : "";
    const unknown = t.unknown.map((f) => `<tr><th>${esc(f.key)}</th><td>${esc(f.text)}<span class="tk-kept">not a field redline knows: shown, and kept as written</span></td></tr>`).join("");
    const none = '<span class="muted">none</span>';
    card = `<table class="tk-card"><tbody><tr><th>State</th><td><div class="seg tk-states">${states}</div></td></tr><tr><th>Waits for</th><td><div class="tk-chips">${waits || (can ? "" : none)}${more}</div></td></tr><tr><th>Pull requests</th><td><div class="tk-chips">${requests || (can ? "" : none)}${field}</div></td></tr>${unknown}</tbody></table>${t.problems.length ? `<div class="notice tk-wrong">${problemsHtml(t.problems)}</div>` : ""}`;
  }
  const tools = can ? `<footer class="tk-pfoot"><button type="button" class="btn sm" data-act="task-edit-text" data-rl="task-edit" data-path="${p}">${I.pencil}Edit text</button><button type="button" class="btn sm danger" data-act="task-delete-open" data-rl="task-delete" data-path="${p}">Delete task</button></footer>` : "";
  return `${head}<div class="tk-pbody" data-keep="task-panel">${card}<div class="rl-md tk-ptext">${R.renderMarkdownPlain(t.text, path, { boxes: can, noHeader: true, textKey: ["task", path] })}</div></div>${tools}`;
}

function taskMenuHtml(v) {
  const m = S.tmenu;
  if (!m || !canChangeTasks()) return "";
  const style = `left:${Math.max(8, Math.min(m.x, window.innerWidth - 340))}px;top:${Math.max(8, Math.min(m.y, window.innerHeight - 280))}px`;
  const t = taskOf(v, m.path);
  if (!t) return "";
  const p = esc(m.path);
  if (m.kind === "state") {
    const items = T.STATES.map((s) => `<button type="button" class="tk-mi${t.state === s ? " on" : ""}" data-act="task-set-state" data-rl="state-choice" data-state="${s}" data-path="${p}"><i class="tk-dot s-${STATE_CLS[s]}"></i>${s}</button>`).join("");
    return `<div class="tk-menu" style="${style}"><div class="tk-cap">The state, in the task's header</div>${items}</div>`;
  }
  const has = new Set(t.waits.map((w) => w.path));
  const from = v.board ? v.board.tasks.filter((o) => !o.missing) : Array.from(v.lay.files.keys()).filter(T.isTask).map((o) => taskOf(v, o));
  const items = from.filter((o) => o.path !== m.path && !has.has(o.path)).map((o) => `<button type="button" class="tk-mi" data-act="task-wait-add" data-rl="wait-choice" data-path="${esc(o.path)}" data-task="${p}" data-find="${esc(o.title.toLowerCase())}">${statePill(o, true)}<span>${esc(o.title)}</span></button>`).join("");
  return `<div class="tk-menu wide" style="${style}"><input type="text" class="tk-find" data-rl="wait-find" placeholder="Find a task" autocomplete="off"><div class="tk-mlist">${items || '<div class="tk-cap">No other task to wait for.</div>'}</div></div>`;
}

function renderTasks() {
  const body = document.getElementById("body");
  const v = tasksNow();
  if (S.task && !v.lay.files.has(S.task)) S.task = null;
  const failed = S.tasks && S.tasks.error ? `<p class="notice fail" data-rl="tasks-unread">The epic and task files could not be read, so nothing can be changed here until they are: ${esc(S.tasks.error)}. The page tries again by itself.</p>` : "";
  const main = v.board ? epicCardHtml(v) : failed ? "" : noEpicHtml(v);
  const panel = S.task ? `<aside class="tk-panel" data-rl="task-panel" data-path="${esc(S.task)}">${taskPanelHtml(v, S.task)}</aside>` : "";
  body.innerHTML = `<div class="tk${panel ? " with-panel" : ""}"><div class="ov" id="ov"><div class="ov-grid"><div class="ov-main">${failed}${main}</div><aside class="ov-side">${tasksSideHtml(v)}</aside></div></div>${panel}</div><div id="tk-menu">${taskMenuHtml(v)}</div>`;
  const inner = body.querySelector(".tk-doc");
  if (inner) inner.appendChild(epicDoc(v));
  renderMermaid(body);
}

function renderTaskMenu() {
  const el = document.getElementById("tk-menu");
  if (el) el.innerHTML = taskMenuHtml(tasksNow());
}

function openTaskMenu(kind, el) {
  const r = el.getBoundingClientRect();
  const same = S.tmenu && S.tmenu.kind === kind && S.tmenu.path === el.dataset.path;
  S.tmenu = same ? null : { kind, path: el.dataset.path, x: r.left, y: r.bottom + 4 };
  renderTaskMenu();
  const find = document.querySelector("[data-rl=wait-find]");
  if (find) find.focus();
}

// Runs one change of the Tasks tab, in its turn after every write and refresh before it. make gets what the tab
// shows then and answers the files it changes, in order, as {path, text}, a text of null for a file that goes.
// Each becomes an edit built on what the tab shows, on the head it was read at, which replaces the pending edit
// that text holds; a file with an edit draft has that draft changed, whatever the mode, as the file editor does.
// A file that is back at its text at the head, the empty lines at its end aside, needs no edit, so its draft is
// dropped and the pending edit withdrawn. after hears how it ended: with the error, or with none.
function changeTasks(make, after, instead) {
  const mode = modeNow();
  return queued(async () => {
    let drafted = mode === "scratch";
    const sent = [];
    let failed = null;
    try {
      if (!canChangeTasks()) throw new Error(finished() ? `The review is ${S.rv.review.state} and takes no changes.` : "The epic and task files are being read again; try once more.");
      const v = tasksNow();
      const steps = [];
      for (const { path, text } of make(v) || []) {
        const m = v.lay.marks.get(path) || NO_MARK;
        const head = v.head.has(path) ? v.head.get(path) : null;
        const shown = v.lay.files.has(path) ? v.lay.files.get(path) : null;
        if (text === shown) continue;
        if (m.taken) throw new Error(takenNote(path));
        if (text != null && [shown, text].some((t) => t != null && t.includes("\r"))) throw new Error(`${path} has Windows line endings or other carriage returns, which the Tasks tab does not write; Edit text changes such a file.`);
        if (T.same(text, head)) {
          if (m.draft) steps.push({ path, run: () => send("DELETE", `/drafts/${encodeURIComponent(m.draft)}`) });
          for (const id of m.builds) steps.push({ path, run: () => act({ kind: "withdraw", edit: id }, mode) });
          continue;
        }
        const fields = Object.assign({ kind: "edit", path, commit: S.rv.head, text }, m.builds.length ? { replaces: m.builds } : {});
        if (m.draft) drafted = true;
        steps.push({ path, run: m.draft ? () => send("PUT", `/drafts/${encodeURIComponent(m.draft)}`, fields) : () => act(fields, mode) });
      }
      for (const step of steps) {
        await step.run();
        sent.push(step.path);
      }
    } catch (err) {
      failed = sent.length ? new Error(`Only a part of this was saved. ${andList(Array.from(new Set(sent)))} went through; then: ${err.message}`) : err;
    }
    S.tmenu = null;
    let note = failed ? failed.message : sent.length ? (drafted ? "Saved as a draft until Post all." : "Saved as a pending edit, taken in with redline pull.") : null;
    if (sent.length || failed) {
      try {
        await reload();
      } catch (err) {
        S.stale = true;
        if (!failed) note = `Saved, but the page could not refresh: ${err.message}`;
      }
    }
    if (after) after(failed);
    rerender();
    if (note) toast(instead && !failed ? instead : note);
  });
}

const takenNote = (path) => `redline pull took your last change of ${path} into the worktree, and it is not committed yet; the page changes the file again once it is.`;
const shownText = (v, path) => (v.lay.files.has(path) ? v.lay.files.get(path) : undefined);

function changeTaskFile(path, change) {
  return changeTasks((v) => {
    const text = shownText(v, path);
    if (text === undefined) throw new Error(`${path} is no longer among the files the tab shows.`);
    const next = change(text);
    return next == null ? [] : [{ path, text: next }];
  });
}

function changeEpic(change, after) {
  return changeTasks((v) => {
    const next = v.board ? change(v.board.epic) : null;
    return next == null ? [] : [{ path: v.board.epic.path, text: next }];
  }, after);
}

function stepTask(path, by) {
  changeEpic((epic) => {
    const group = T.siblings(epic, path);
    const at = group.findIndex((it) => it.path === path);
    const to = at + by;
    if (at < 0 || to < 0 || to >= group.length) return null;
    return T.moveItem(epic, path, by < 0 ? group[to].path : to + 1 < group.length ? group[to + 1].path : null);
  });
}

function dropTask(task, onto) {
  if (task === onto) return;
  changeEpic((epic) => {
    const group = T.siblings(epic, task);
    const from = group.findIndex((it) => it.path === task);
    const to = group.findIndex((it) => it.path === onto);
    if (from < 0 || to < 0) {
      toast("A task moves within its own list; another list takes it through Edit text.");
      return null;
    }
    return T.moveItem(epic, task, from < to ? (to + 1 < group.length ? group[to + 1].path : null) : onto);
  });
}

const UNWRITABLE = "names a file of the repo with letters, digits, dots, hyphens, underscores and slashes only";

function newTaskPreview(d, v) {
  const title = d.title.trim();
  if (!v.board || v.board.epic.path !== d.epic) return { error: "The epic is gone." };
  if (!title) return { error: "Type a title." };
  if (!T.isTask(d.path) || !T.writable(d.path)) return { error: `The file's path ends in .task.md and ${UNWRITABLE}.` };
  if (v.board.by.has(d.path)) return { error: `${d.path} is a task of this epic already.` };
  try {
    return { file: v.lay.files.has(d.path) ? null : T.newTask(title), epic: T.addItem(v.board.epic, title, d.path), line: T.itemLine(v.board.epic, title, d.path) };
  } catch (err) {
    return { error: err.message };
  }
}

function newEpicPreview(d, v) {
  const title = d.title.trim();
  const project = d.project.trim();
  if (!T.isEpic(d.path) || !T.writable(d.path)) return { error: `The file's path ends in .epic.md and ${UNWRITABLE}.` };
  if (v.lay.files.has(d.path)) return { error: `${d.path} exists already.` };
  if (!title) return { error: "Type a title." };
  if (project && (!T.PROJECT.test(project) || project.length > 64)) return { error: "A project name is lowercase letters and digits in words joined by single hyphens." };
  return { file: T.newEpic(title, project) };
}

const dialogPreview = (d) => (d.kind === "task-new" ? newTaskPreview(d, tasksNow()) : newEpicPreview(d, tasksNow()));

const fileLinesHtml = (text) => `<div class="edit-diff">${text.replace(/\n$/, "").split("\n").map((line) => `<div class="rl-sg-line rl-sg-add"><span class="rl-sg-sign">+</span>${esc(line) || " "}</div>`).join("")}</div>`;

function taskDialogBody(d) {
  const made = dialogPreview(d);
  if (made.error) return `<p class="muted" data-rl="new-error">${esc(made.error)}</p>`;
  const more = d.kind === "task-new" ? `<div class="tk-cap">One line more in <code>${esc(tasksNow().path)}</code></div>${fileLinesHtml(made.line)}` : "";
  const file = made.file == null ? `<div class="tk-cap" data-rl="new-existing">The file <code>${esc(d.path)}</code> exists and stays as it is; the epic lists it.</div>` : `<div class="tk-cap">New file <code>${esc(d.path)}</code></div>${fileLinesHtml(made.file)}`;
  return `${file}${more}`;
}

const summaryPreview = (d) => (d.text.trim() ? `<div class="rl-md">${R.renderMarkdownPlain(d.text, tasksNow().path, { part: true, newTab: true, textKey: ["tdialog"] })}</div>` : '<p class="muted">Nothing to preview.</p>');

function taskDialogHtml() {
  const d = S.tdialog;
  const frame = (hook, title, body, foot, wide) => `<div class="modal-back" data-act="modal-bg"><div class="modal${wide ? " wide tk-short" : ""}" role="dialog" aria-modal="true" aria-label="${esc(title)}" data-rl="${hook}"><header class="modal-head"><h2>${esc(title)}</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header>${body}<footer class="modal-foot">${foot}</footer></div></div>`;
  const cancel = '<button type="button" class="btn" data-act="modal-close">Cancel</button>';
  const how = modeNow() === "scratch" ? "Save draft" : "Save edit";
  const refused = d.error ? `<p class="notice fail" data-rl="dialog-error">${esc(d.error)}</p>` : "";
  const off = d.sending ? " disabled" : "";
  const held = d.sending ? " readonly" : "";
  const input = (hook, value) => `<input type="text" class="base-input" data-rl="${hook}" value="${esc(value)}" spellcheck="false" autocomplete="off"${held}>`;
  if (d.kind === "task-new") {
    const ok = !dialogPreview(d).error && !d.sending;
    const body = `<div class="modal-body">${refused}<div class="fld">Title</div>${input("new-title", d.title)}<div class="fld">File <span class="muted">beside the epic's last task unless you change it</span></div>${input("new-path", d.path)}<div class="fld">What it writes</div><div id="tk-preview">${taskDialogBody(d)}</div></div>`;
    return frame("new-task", "Add a task", body, `<span class="cmp-hint">It starts as todo with its title only.</span><span class="grow"></span>${cancel}<button type="button" class="btn primary" data-act="task-new-confirm" data-rl="new-confirm"${ok ? "" : " disabled"}>${how}</button>`);
  }
  if (d.kind === "epic-new") {
    const ok = !dialogPreview(d).error && !d.sending;
    const body = `<div class="modal-body">${refused}<div class="fld">File <span class="muted">its name ends in .epic.md</span></div>${input("new-path", d.path)}<div class="fld">Title</div>${input("new-title", d.title)}<div class="fld">Project <span class="muted">optional: the name that groups reviews across repos</span></div>${input("new-project", d.project)}<div class="fld">What it writes</div><div id="tk-preview">${taskDialogBody(d)}</div></div>`;
    return frame("new-epic", "New epic", body, `<span class="grow"></span>${cancel}<button type="button" class="btn primary" data-act="epic-new-confirm" data-rl="new-confirm"${ok ? "" : " disabled"}>${how}</button>`);
  }
  const t = taskOf(tasksNow(), d.path);
  const name = t ? t.title : d.path;
  if (d.kind === "task-summary") {
    const preview = summaryPreview(d);
    const body = `<div class="modal-body fill"><div class="editor"><div class="de-col"><div class="de-cap">Summary, in Markdown</div><textarea class="cmp-text mono de-text" data-rl="summary-text" spellcheck="false" placeholder="A few lines about the task, for someone reading the epic."${held}>${esc(d.text)}</textarea></div><div class="de-col"><div class="de-cap">Preview</div><div class="de-preview prose" id="tk-preview">${preview}</div></div></div></div>`;
    return frame("summary-editor", `Summary of ${name}`, body, `<span class="cmp-hint">Written into the epic, indented under the task's line; the task file does not change.</span><span class="grow"></span>${cancel}${refused ? `<span class="cmp-hint" data-rl="dialog-error">${esc(d.error)}</span>` : ""}<button type="button" class="btn primary" data-act="task-summary-save" data-rl="summary-save"${off}>${how}</button>`, true);
  }
  const v = tasksNow();
  const every = v.board ? v.board.tasks.filter((o) => !o.missing).concat(v.board.others) : Array.from(v.lay.files.keys()).filter(T.isTask).sort().map((path) => taskOf(v, path));
  const waiting = every.filter((o) => o.waits.some((w) => w.path === d.path));
  const inside = v.board ? T.nested(v.board.epic, d.path) : [];
  const note =
    (waiting.length ? `<p class="notice">${esc(andList(waiting.map((o) => o.title)))} ${waiting.length === 1 ? "waits" : "wait"} for it and will say so until that is changed there.</p>` : "") +
    (inside.length ? `<p class="notice" data-rl="delete-nested">Its item holds ${inside.length === 1 ? "a task item" : "task items"} of its own: ${esc(andList(inside.map((it) => it.title)))}. ${inside.length === 1 ? "It leaves" : "They leave"} the epic with it, and ${inside.length === 1 ? "its file stays" : "their files stay"}.</p>` : "");
  const body = `<div class="modal-body">${refused}<p>This removes <code>${esc(d.path)}</code> and takes its item, with its summary, out of the epic. To stop work on a task and keep its text, set it to cancelled.</p>${note}</div>`;
  return frame("delete-task", `Delete the task ${name}`, body, `<span class="grow"></span>${cancel}<button type="button" class="btn primary" data-act="task-delete-confirm" data-rl="delete-confirm"${off}>${modeNow() === "scratch" ? "Delete, as a draft" : "Delete"}</button>`);
}

function openTaskDialog(d, focus) {
  S.tdialog = d;
  S.modal = "tasks";
  S.tmenu = null;
  renderModal();
  const field = document.querySelector(`#overlay [data-rl=${focus}]`);
  if (field) field.focus();
  if (field && field.setSelectionRange) field.setSelectionRange(field.value.length, field.value.length);
}

function syncTaskDialog() {
  const d = S.tdialog;
  const preview = document.getElementById("tk-preview");
  if (!d || !preview) return;
  if (d.kind === "task-summary") preview.innerHTML = summaryPreview(d);
  else {
    preview.innerHTML = taskDialogBody(d);
    const go = document.querySelector("#overlay [data-rl=new-confirm]");
    if (go) go.disabled = !!dialogPreview(d).error || !!d.sending;
  }
}

// A dialog stays open, with what was typed in it, until its change has landed; a refused change says why in it.
function sendDialog(make, landed, instead) {
  const d = S.tdialog;
  if (!d || d.sending) return;
  d.sending = true;
  d.error = null;
  renderModal();
  // What a change does when it ends concerns its own dialog alone: one dismissed meanwhile stays dismissed.
  const ended = (err) => {
    d.sending = false;
    d.error = err ? err.message : null;
    if (!err && landed) landed();
    if (S.tdialog !== d || err) return;
    S.tdialog = null;
    if (S.modal === "tasks") S.modal = null;
  };
  changeTasks(make, ended, instead);
}

function confirmNewTask() {
  const d = S.tdialog;
  if (!d || d.kind !== "task-new" || dialogPreview(d).error) return;
  sendDialog((v) => {
    const made = newTaskPreview(d, v);
    if (made.error) throw new Error(made.error);
    return [...(made.file == null ? [] : [{ path: d.path, text: made.file }]), { path: v.board.epic.path, text: made.epic }];
  });
}

function confirmNewEpic() {
  const d = S.tdialog;
  if (!d || d.kind !== "epic-new" || dialogPreview(d).error) return;
  S.epic = d.path;
  sendDialog((v) => {
    const made = newEpicPreview(d, v);
    if (made.error) throw new Error(made.error);
    return [{ path: d.path, text: made.file }];
  });
}

function showTaskFile(path) {
  const v = tasksNow();
  if (!v.lay.files.has(path)) return false;
  if (T.isEpic(path)) S.epic = path;
  else S.task = path;
  S.modal = null;
  S.tmenu = null;
  if (S.tab !== "tasks") switchTab("tasks");
  else rerender();
  return true;
}
