// The board of a project, in two layouts on the same data: In order, the project's issues in their order with the
// children of each nested under it, and By state, a column for each state chosen with a card for each issue the
// project names itself. Its filters (Open, All and the State menu as one, Only blocked, Labels) and its layout live
// in the address; folds, Accept and Add issue act on it one write at a time.
// Takes esc and plural from state.js, the requests from things.js, the pieces from ui.js, the bar from listbar.js
// and the marks of open threads from comments.js. Offers readBoard, boardQuery, setBoard, wireBoard, boardHtml,
// boardKey, onlyBlocked.
import { esc, plural } from "./state.js";
import { rows, set, add, create, href, pathOf } from "./things.js";
import { failed, wrote, look, productField, closesOwn, problemsMark, IC, ISSUE_STATES, OPEN_STATES, MEANS, isOpen, pill, chip, dot, num, issueRow, empty, help, finder, dialog, toast, nameHint, formError, on, productWords } from "./ui.js";
import { listBar, step } from "./listbar.js";
import { threadMarks } from "./comments.js";

export { readBoard, boardQuery, setBoard, wireBoard, boardHtml, boardKey, onlyBlocked };

const NO_STATE = "No state is chosen, so the board has no column. Choose Open, All or a state under State.";
const HOW_ORDER = "The order is the project's <code>issues</code>, and under a parent that issue's <code>children</code>. A row that stands in the place of an issue says why: a name that leads nowhere, an issue shown above, or where a loop closes.";
const HOW_STATE = "A card for each issue the project names, with its children as a count; In order shows them under it. The closed states share one column, a part for each.";

let root = null;
let redraw = () => {};
let project = null;
let byName = new Map();
let offered = new Map();
let products = [];
let talks = {};
// readBoard fills it when a project mounts.
const f = { layout: "order", states: [], blocked: false, labels: [] };
const folded = new Set();
let cur = null;

const sameSet = (a, b) => a.length === b.length && a.every((x) => b.includes(x));
// Open and All are two views of the State menu: Open is the states that are not closed, All is every state.
const stateView = () => (sameSet(f.states, OPEN_STATES) ? "open" : sameSet(f.states, ISSUE_STATES) ? "all" : null);
const setStates = (list) => (f.states = ISSUE_STATES.filter((s) => list.includes(s)));
const filtering = () => stateView() === null || f.blocked || f.labels.length > 0;

// The address names the states chosen by hand; Open, the default, needs nothing, All is state=all and none at all
// is state=none.
function readBoard(p) {
  f.layout = p.get("layout") === "state" ? "state" : "order";
  const vals = p.getAll("state").map((v) => v.replace(/-/g, " "));
  if (!vals.length) setStates(OPEN_STATES);
  else if (vals.includes("all")) setStates(ISSUE_STATES);
  else if (vals.includes("none")) setStates([]);
  else setStates(vals);
  if (vals.length && !vals.includes("none") && !f.states.length) setStates(OPEN_STATES);
  f.blocked = p.get("blocked") === "1";
  f.labels = [...new Set(p.getAll("label").filter(Boolean))];
}

function boardQuery(q) {
  if (f.layout === "state") q.set("layout", "state");
  const view = stateView();
  if (view === "all") q.set("state", "all");
  else if (!f.states.length) q.set("state", "none");
  else if (!view) for (const s of f.states) q.append("state", s);
  if (f.blocked) q.set("blocked", "1");
  for (const l of f.labels) q.append("label", l);
}

// o: project (its view), issues (the issue rows), products (the product rows), marks (what GET /api/comments counts
// for each issue, by name).
function setBoard(o) {
  project = o.project;
  talks = o.marks || {};
  byName = new Map(o.issues.map((r) => [r.name, r]));
  products = o.products.filter((r) => !r.unreadable);
  offered = new Map(products.map((r) => [r.name, r.labels]));
}

function onlyBlocked() {
  f.blocked = true;
}

// ==== what the board shows

// What a row of the server's board is: an issue, or what stands in its place.
const kindOf = (r) => (r.missing ? "missing" : r.loop ? "loop" : r.repeat ? "repeat" : r.unreadable ? "unreadable" : "issue");
// The issue's own row where the page holds it, which counts its blockers and children, else the board's row.
const full = (r) => byName.get(r.name) || r;

// A name that leads nowhere, where a loop closes, an issue shown above and a file that cannot be read have no state
// and no labels: they stand through every choice of states, and drop out when only blocked or a label is asked.
const standsShow = () => !f.blocked && !f.labels.length && f.states.length > 0;
function passes(r, skip) {
  if (skip !== "state" && !f.states.includes(r.state)) return false;
  if (skip !== "blocked" && f.blocked && !(isOpen(r.state) && r.blocked)) return false;
  if (skip !== "labels" && !f.labels.every((l) => r.labels.includes(l))) return false;
  return true;
}

// Each issue of the board once, at the first place it shows with its children.
function model() {
  const top = project.board || [];
  const walked = new Map();
  const visit = (list) => {
    for (const r of list) {
      if (kindOf(r) === "issue" && !walked.has(r.name)) walked.set(r.name, r);
      visit(r.children || []);
    }
  };
  visit(top);
  return { top, walked };
}

function openOf(r, m) {
  if (r.openChildren != null) return r.openChildren;
  const w = m.walked.get(r.name);
  return w ? w.children.filter((c) => c.open).length : 0;
}

// The rows In order. A row that does not match still shows, dimmed, when an issue under it does, so that the
// nesting stays readable; what stands in the place of an issue never makes its parent show.
function layoutRows(list, depth, parent) {
  const out = [];
  for (const r of list) {
    const kind = kindOf(r);
    if (kind !== "issue") {
      if (standsShow()) out.push({ r, kind, depth, parent, stand: true });
      continue;
    }
    const row = full(r);
    const kids = (r.children || []).length;
    const inner = kids ? layoutRows(r.children, depth + 1, r.name) : [];
    const self = passes(row);
    if (!self && !inner.some((e) => !e.stand)) continue;
    const shut = kids > 0 && folded.has(r.name);
    out.push({ r: row, kind, depth, parent, dim: !self, kids, folded: shut });
    if (!shut) out.push(...inner);
  }
  return out;
}

const productName = (r) => (r.product ? r.product.name : null);
const differs = (r) => productName(r) !== productName(project);
const offeredOf = (r) => offered.get(productName(r));
const inboxMark = (r) => (r.state === "inbox" ? `<a class="ck-mark board-inbox" href="${esc(href("inbox", null, { issue: r.name }))}" title="Its state is inbox, so it is in the inbox too, until triage gives it todo or cancelled">${IC.inbox}also in the inbox</a>` : "");
const acceptButton = (r) => (r.state === "proposed" ? `<button type="button" class="btn xs board-accept" data-cd="accept" data-do="accept" data-name="${esc(r.name)}" title="Accept it: give it the state todo, accepted and not started (a)">${IC.check}Accept</button>` : "");
const current = (name) => (cur === name ? ' aria-current="true"' : "");

function standHtml(r, kind, depth) {
  const pad = depth ? ` style="margin-left:${depth * 24}px"` : "";
  const ref = () => chip.issue({ name: r.name, title: r.title, state: r.state, unreadable: r.unreadable });
  if (kind === "missing") return `<div class="ck-row board-stand bad"${pad}>${IC.alert}<span><code>${esc(r.name)}</code> is the name of no issue. It stays in the file as written.</span></div>`;
  if (kind === "loop") return `<div class="ck-row board-stand loop"${pad}>${IC.loop}<span>The loop closes here: ${ref()} is above, and is named again as a part of itself.</span></div>`;
  if (kind === "repeat") return `<div class="ck-row board-stand again"${pad}>${ref()}<span>is shown above; a board shows each issue once.</span></div>`;
  return `<div class="ck-row board-stand bad"${pad}>${ref()}<span>CoDuck cannot read its file, so the board shows none of its fields and none of its children.</span></div>`;
}

function stand(r, kind, depth, parent) {
  return `<div class="board-node" data-cd="board-stand" data-name="${esc(r.name)}" data-depth="${depth}" data-parent="${esc(parent || "")}" data-why="${kind}">${standHtml(r, kind, depth)}</div>`;
}

function orderRow(e, m) {
  if (e.stand) return stand(e.r, e.kind, e.depth, e.parent);
  const r = e.r;
  const fold = e.kids ? `<button type="button" class="board-fold" data-cd="board-fold" data-do="board-fold" data-name="${esc(r.name)}" aria-expanded="${!e.folded}" title="${e.folded ? "Unfold" : "Fold"} its ${plural(e.kids, "child", "children")} (Left and Right)">${e.folded ? IC.right : IC.down}</button>` : '<span class="board-fold-gap"></span>';
  const meta = `${inboxMark(r)}${threadMarks(talks[r.name])}${e.folded ? `<span class="ck-mark board-folded" data-cd="board-folded">${plural(e.kids, "child", "children")} folded</span>` : ""}`;
  const shown = issueRow(r, { state: "menu", product: differs(r) ? undefined : false, partOf: false, time: false, offered: offeredOf(r), openChildren: openOf(r, m), lead: fold, side: acceptButton(r), meta, depth: e.depth, cls: "board-irow" });
  const dim = e.dim ? ' data-dim="1" title="Does not match the filters, and shows because a row under it does"' : "";
  return `<div class="board-node${e.dim ? " dim" : ""}" data-cd="board-row" data-do="board-open" data-name="${esc(r.name)}" data-depth="${e.depth}" data-parent="${esc(e.parent || "")}"${dim}${current(r.name)}>${shown}</div>`;
}

function card(r, m) {
  const marks = [];
  if (r.blocked) marks.push(`<span class="ck-mark blocked" data-cd="blocked-mark" title="An issue it names in blocked-by is open">${IC.block}${r.blockers != null ? `Blocked by ${r.blockers}` : "Blocked"}</span>`);
  if (r.childCount) {
    const open = openOf(r, m);
    marks.push(`<span class="ck-mark" data-cd="children-mark" title="Issues that are a part of this one; In order shows them under it">${IC.tree}${plural(r.childCount, "child", "children")}${open ? `, ${open} open` : ""}</span>`);
  }
  const inbox = inboxMark(r);
  if (inbox) marks.push(inbox);
  const talk = threadMarks(talks[r.name]);
  if (talk) marks.push(talk);
  const problems = problemsMark(r);
  if (problems) marks.push(problems);
  const labels = r.labels.length ? `<div class="board-card-l">${chip.labels(r.labels, { max: 3, offered: offeredOf(r) })}</div>` : "";
  const foot = acceptButton(r);
  const cls = ["board-card", isOpen(r.state) ? "" : "closed", r.state === "proposed" ? "proposed" : ""].filter(Boolean).join(" ");
  return `<div class="${cls}" data-cd="board-card" data-do="board-open" data-name="${esc(r.name)}" data-keep="card:${esc(r.name)}"${current(r.name)}>
    <div class="board-card-top">${pill.issue(r.state, { menu: r.name })}${differs(r) ? chip.product(r.product, { link: false }) : ""}</div>
    <div class="ck-tl board-card-tl"><a class="board-card-t" data-cd="row-title" href="${esc(href("issue", r.name))}" title="${esc(r.title)}">${esc(r.title)}</a>${num(r.name)}</div>
    ${marks.length ? `<div class="board-card-m">${marks.join("")}</div>` : ""}${labels}${foot ? `<div class="board-card-f">${foot}</div>` : ""}
  </div>`;
}

function stateBoard(m) {
  const strays = standsShow() ? m.top.filter((r) => r.missing || r.unreadable) : [];
  const cards = m.top.filter((r) => !r.missing && !r.unreadable).map(full).filter((r) => passes(r));
  const drop = (list, s) => `<div class="board-drop">${list.map((r) => card(r, m)).join("") || `<p class="board-drop-e">${s === "inbox" ? "None waits for triage" : "None"}</p>`}</div>`;
  const cols = OPEN_STATES.filter((s) => f.states.includes(s)).map((s) => {
    const list = cards.filter((r) => r.state === s);
    return `<div class="board-col" data-cd="board-col" data-col="${esc(s)}" data-n="${list.length}"><div class="board-col-h">${pill.plain(s)}<span class="cnt">${list.length}</span></div><p class="board-col-m">${esc(MEANS[s])}</p>${drop(list, s)}</div>`;
  });
  const closed = ISSUE_STATES.filter((s) => !isOpen(s) && f.states.includes(s));
  if (closed.length) {
    const zones = closed.map((s) => {
      const list = cards.filter((r) => r.state === s);
      return `<div class="board-zone" data-cd="board-zone" data-state="${esc(s)}" data-n="${list.length}"><div class="board-zone-h">${pill.plain(s)}<span class="cnt">${list.length}</span></div>${drop(list, s)}</div>`;
    });
    const n = cards.filter((r) => closed.includes(r.state)).length;
    const note = closed.length > 1 ? "Complete or cancelled" : `${closed[0][0].toUpperCase()}${closed[0].slice(1)} only`;
    cols.push(`<div class="board-col closed" data-cd="board-col" data-col="closed" data-n="${n}"><div class="board-col-h"><span class="board-col-t">Closed</span><span class="cnt">${n}</span></div><p class="board-col-m">${esc(note)}</p>${zones.join("")}</div>`);
  }
  const strip = strays.length ? `<div class="board-strays" data-cd="board-strays">${strays.map((r) => stand(r, kindOf(r), 0, "")).join("")}</div>` : "";
  return `${strip}${cols.length ? `<div class="board-cols">${cols.join("")}</div>` : empty(NO_STATE)}`;
}

// The bar of the board: Open and All, Only blocked, Labels and State. Every count is of the distinct issues on the
// board, children included, through the other filters.
function barHtml(m) {
  const list = [...m.walked.values()].map(full);
  const n = (skip, test) => list.filter((r) => passes(r, skip) && test(r)).length;
  const byLabel = new Map();
  for (const r of list.filter((x) => passes(x, "labels"))) for (const l of r.labels) byLabel.set(l, (byLabel.get(l) || 0) + 1);
  for (const l of f.labels) if (!byLabel.has(l)) byLabel.set(l, 0);
  const view = stateView();
  const stateText = view ? { text: "State", on: false } : f.states.length ? {} : { text: 'State <span class="ck-lmenu-n">0</span>', on: true };
  return listBar({
    id: "board",
    states: [
      { value: "open", label: "Open", n: n("state", (r) => isOpen(r.state)), icon: IC.issue },
      { value: "all", label: "All", n: n("state", () => true) },
    ],
    state: view,
    toggles: [{ id: "blocked", label: "Only blocked", n: n("blocked", (r) => isOpen(r.state) && r.blocked), on: f.blocked, icon: IC.block, title: "Show only the open issues that an open issue blocks" }],
    menus: [
      { id: "labels", label: "Labels", multi: true, placeholder: "Filter labels", choices: [...byLabel.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([l, k]) => ({ value: l, label: l, n: k })), chosen: f.labels },
      {
        id: "state",
        label: "State",
        title: "The states the board shows; Open and All choose them too",
        multi: true,
        placeholder: "Filter states",
        choices: ISSUE_STATES.map((s) => ({ value: s, label: s, n: n("state", (r) => r.state === s), html: `<i class="ck-dot ${look(s)}"></i>${esc(s)}` })),
        chosen: f.states,
        def: OPEN_STATES,
        ...stateText,
      },
    ],
    onState(v) {
      setStates(v === "all" ? ISSUE_STATES : OPEN_STATES);
      redraw();
    },
    onToggle(id, isOn) {
      if (id === "blocked") f.blocked = isOn;
      redraw();
    },
    onMenu(id, values) {
      if (id === "labels") f.labels = values;
      else if (id === "state") setStates(values);
      redraw();
    },
  });
}

function boardHtml() {
  const m = model();
  const order = f.layout === "order";
  const parents = [...m.walked.values()].filter((r) => r.children.length);
  const allFolded = parents.length > 0 && parents.every((r) => folded.has(r.name));
  const layout = (value, label, title) => `<button type="button" class="${f.layout === value ? "on" : ""}" data-cd="board-layout" data-do="board-layout" data-layout="${value}" aria-pressed="${f.layout === value}" title="${title}">${label}</button>`;
  const tools = `<div class="board-tools">
    <div class="seg" role="group" aria-label="Layout">${layout("order", "In order", "The project's issues in their order, children under their parent (v)")}${layout("state", "By state", "A column for each state (v)")}</div>${help(order ? HOW_ORDER : HOW_STATE, "About the board")}
    ${order && parents.length ? `<button type="button" class="btn sm ghost" data-cd="board-fold-all" data-do="board-fold-all">${allFolded ? "Unfold all" : "Fold all"}</button>` : ""}
    <span class="grow"></span>
    <button type="button" class="btn primary sm" data-cd="add-issue" data-do="add-issue" title="Add an issue of any product, or make a new one (n)">${IC.plus}Add issue</button>
  </div>`;
  if (!m.top.length) {
    return `${tools}<div class="board-empty">${empty("The project names no issues yet.", "Add an existing issue of any product, or make a new one: a new one is created as proposed, shows here marked so, and never in the inbox.")}<button type="button" class="btn primary sm" data-cd="add-issue" data-do="add-issue">${IC.plus}Add issue</button></div>`;
  }
  const filt = filtering() ? `<p class="board-filtered" data-cd="filtered">The board is filtered.${order && f.states.length ? " A dimmed row does not match, and shows because a row under it does." : ""}<button type="button" class="btn xs" data-cd="clear-filters" data-do="clear-filters">Clear the filters</button></p>` : "";
  if (!order) return `${tools}${filt}<div class="ck-lcard board-list">${barHtml(m)}</div>${stateBoard(m)}`;
  const shown = f.states.length ? layoutRows(m.top, 0, null) : [];
  const body = !f.states.length ? empty(NO_STATE) : shown.length ? `<div class="board-order">${shown.map((e) => orderRow(e, m)).join("")}</div>` : empty("No issue on the board matches the filters.");
  return `${tools}${filt}<div class="ck-lcard board-list">${barHtml(m)}${body}</div>`;
}

// ==== what the board does


function accept(name) {
  const r = byName.get(name);
  if (!r || r.state !== "proposed") {
    toast(`Only a proposed issue is accepted; this one is ${esc(r ? r.state || "a file CoDuck cannot read" : "gone")}.`);
    return;
  }
  return set("issue", name, "state", "todo").then(() => wrote("issue", name, "state proposed becomes todo"), failed);
}

async function addIssue(anchor) {
  if (closesOwn(anchor, "add-issue")) return;
  let list;
  try {
    list = await rows("issue");
  } catch (err) {
    return failed(err);
  }
  const at = anchor && anchor.isConnected ? anchor : root.querySelector("[data-cd=add-issue]");
  if (!at || !project) return;
  const own = new Set((project.board || []).map((r) => r.name));
  const walked = model().walked;
  const items = list
    .filter((r) => !r.unreadable && !own.has(r.name))
    .map((r) => ({
      value: r.name,
      words: `${r.name} ${r.title}`,
      html: `${dot(r.state)}<span class="t">${esc(r.title)}</span>${num(r.name)}<span class="muted-sm board-fi">${walked.has(r.name) ? "on the board under a parent" : esc(productWords(r.product))}</span>`,
    }));
  finder(at, {
    id: "add-issue",
    caption: "Find an issue of any product, or type the title of a new one. The project's issues gain it at the end.",
    placeholder: "Find an issue, or type a new title",
    items,
    cls: "ck-pick-issue",
    create: (q) => `<span class="t">New issue: <b>${esc(q)}</b></span><span class="muted-sm board-fi">created as proposed</span>`,
    onPick: (value, made) => (made ? newIssue(value) : addOne(value)),
  });
}

function addOne(name) {
  const into = project.name;
  add("project", into, "issues", [name]).then(() => {
    cur = name;
    wrote("project", into, `issues gains ${esc(name)}; the issue's own file does not change`);
  }, failed);
}

function newIssue(title) {
  const into = project.name;
  const mine = productName(project);
  const def = products.some((p) => p.name === mine) ? mine : products[0] && products[0].name;
  const known = [...byName.values()];
  dialog({
    id: "project-issue",
    title: "A new issue in this project",
    ok: "Create the issue",
    hint: "Writes the issue's file, and adds its name at the end of the project's issues",
    body: `<label class="ck-field"><span>Title</span><input class="ck-input" data-cd="field" data-field="title" value="${esc(title)}" autocomplete="off"></label>
      <p class="ck-hint board-fhint" data-cd="name-hint"></p>
      ${productField(products, { chosen: def })}
      <p class="ck-hint board-fhint">The project's own product, unless the issue is about another one.</p>
      <label class="ck-field"><span>Text <span class="muted">Markdown, optional</span></span><textarea class="ck-input board-text" data-cd="field" data-field="text" rows="5" placeholder="What is to be done or decided"></textarea></label>
      <p class="ck-hint">It is created as <b>proposed</b>: it shows on this board marked as proposed and never in the inbox, and it is accepted by giving it todo.</p>
      <p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      nameHint(box, known);
      box.querySelector("[data-field=title]").focus();
    },
    async onOk(box) {
      const field = (k) => box.querySelector(`[data-field=${k}]`);
      const fail = (words) => formError(box, words);
      const t = field("title").value.trim();
      if (!t) {
        field("title").focus();
        return fail("An issue needs a title.");
      }
      const fields = { title: t, text: field("text").value, state: "proposed", projects: [into] };
      if (field("product").value) fields.product = field("product").value;
      try {
        const made = await create("issue", fields);
        cur = made.name;
        wrote("issue", made.name, `a new issue in the state proposed, and <code>${esc(pathOf("project", into))}</code> names it`);
        return true;
      } catch (err) {
        return fail(err.message);
      }
    },
  });
}

// el is the root of the view; again() draws it anew, keeping the reader's place.
function wireBoard(el, again) {
  root = el;
  redraw = again;
  const click = (fn) => (b, e) => e.type === "click" && fn(b, e);
  on(
    "board-layout",
    click((b) => {
      f.layout = b.dataset.layout === "state" ? "state" : "order";
      redraw();
    }),
  );
  on(
    "board-fold",
    click((b) => {
      const name = b.dataset.name;
      if (folded.has(name)) folded.delete(name);
      else folded.add(name);
      redraw();
    }),
  );
  on(
    "board-fold-all",
    click(() => {
      const parents = [...model().walked.values()].filter((r) => r.children.length).map((r) => r.name);
      const all = parents.every((n) => folded.has(n));
      folded.clear();
      if (!all) for (const n of parents) folded.add(n);
      redraw();
    }),
  );
  on(
    "clear-filters",
    click(() => {
      Object.assign(f, { blocked: false, labels: [] });
      setStates(OPEN_STATES);
      redraw();
    }),
  );
  on(
    "accept",
    click((b) => accept(b.dataset.name)),
  );
  on(
    "add-issue",
    click((b) => addIssue(b)),
  );
  on("board-open", (b, e) => {
    if (e.type !== "click" || e.target.closest("a, button, input, select, textarea, [role=link]")) return;
    location.href = href("issue", b.dataset.name);
  });
}

function boardKey(e) {
  const order = f.layout === "order";
  const list = [...root.querySelectorAll(order ? "[data-cd=board-row]" : "[data-cd=board-card]")];
  const at = list.find((x) => x.getAttribute("aria-current") === "true");
  const k = e.key;
  if (k === "j" || k === "k") {
    const now = step(list, k === "j" ? 1 : -1);
    if (now) cur = now.dataset.name;
    return !!now;
  }
  if (k === "Enter" && at) {
    location.href = href("issue", at.dataset.name);
    return true;
  }
  if (k === "s" && at) {
    const b = at.querySelector("[data-cd=issue-state][data-do]");
    if (b) b.click();
    return !!b;
  }
  if (k === "a" && at) {
    accept(at.dataset.name);
    return true;
  }
  if ((k === "ArrowLeft" || k === "ArrowRight") && at && order) {
    const name = at.dataset.name;
    const parent = !!at.querySelector("[data-cd=board-fold]");
    if (k === "ArrowLeft" && parent && !folded.has(name)) folded.add(name);
    else if (k === "ArrowRight" && parent && folded.has(name)) folded.delete(name);
    else if (k === "ArrowLeft" && at.dataset.parent) cur = at.dataset.parent;
    else return false;
    redraw();
    return true;
  }
  if (k === "n") {
    addIssue(root.querySelector("[data-cd=add-issue]"));
    return true;
  }
  if (k === "v") {
    f.layout = order ? "state" : "order";
    redraw();
    return true;
  }
  return false;
}
