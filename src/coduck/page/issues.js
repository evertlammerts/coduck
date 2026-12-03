// The view Issues, at /issues: the issues that are not in the inbox and that no project includes, directly or through
// a parent, grouped by state with the closed ones behind Closed; the list bar, a state menu on each row, the way to
// the inbox and New issue; rows checked, and the actions on them; Pin this view, which pins the address as it is.
// Takes esc and plural from state.js, the requests and names from things.js, the pieces from ui.js, the list pattern,
// the actions on the rows checked and the pinned views from listbar.js and the marks of open threads from comments.js.
// Offers mount, refresh, keys and key.
import { esc, plural } from "./state.js";
import { rows, create, href, issuesOutside, newest } from "./things.js";
import { IC, ISSUE_STATES, MEANS, isOpen, issueRow, empty, help, keepPlace, failedRead, readWorked, nameHint, formError, labelsFieldHtml, labelsField, productField, matchesWords, on, dialog, wrote, failed, pill } from "./ui.js";
import { listSearch, listBar, groupHtml, foldsOf, readParams, queryOf, writeParams, pinnedViews, viewPin, viewPinClicked, passes, counts, step, NO_PRODUCT, productKey, productChoices, rowCheck, toggleCheck, stateAction, labelAction, projectAction } from "./listbar.js";
import { threadMarks, readMarks } from "./comments.js";

export { mount, refresh, keys, key };

const keys = { title: "Issues", rows: [["j k", "move"], ["x", "select the row"], ["Enter", "open the issue"], ["/", "search"], ["n", "new issue"]] };
const DEFAULTS = { q: "", state: "open", product: "", label: [], sort: "activity" };
const GROUPS = { open: ["in progress", "todo", "paused", "proposed"], closed: ["complete", "cancelled"] };
const SORTS = [
  { value: "activity", label: "Latest activity" },
  { value: "created", label: "Created" },
];
const TESTS = {
  state: (r, f) => isOpen(r.state) === (f.state === "open"),
  product: (r, f) => !f.product || productKey(r) === f.product,
  label: (r, f) => f.label.every((l) => r.labels.includes(l)),
  q: (r, f) => matchesWords(`${r.name} ${r.title}`, f.q),
};

let root = null;
let f = null;
let outside = [];
let inbox = 0;
let products = [];
let projects = [];
let known = [];
let offered = new Map();
let talks = {};
let cursor = null;
let reveal = null;
let drawn = false;
// Which read the rows are of, and what the head and the rows were last drawn from.
let reads = 0;
let headOf = -1;
let rowsOf = "";
let fetchRows = null;
// The pinned views, as pinnedViews answers them; a read that failed keeps those read before.
let pinned = { views: [], problem: null };

// The rows are read first, so that a redraw is one step and keepPlace can keep the reader's place; only the newest
// read draws. Answers whether this read is the one to draw.
async function load() {
  const got = await fetchRows();
  if (!got) return false;
  const [issues, things, plans, said, told] = got;
  if (told) pinned = told;
  // A refresh of the counts of comments that failed keeps the marks drawn, and says so as a failed read does.
  if (said.marks) talks = said.marks.issues;
  if (!said.failure) readWorked();
  else if (drawn) failedRead(root, said.failure, true);
  reads += 1;
  outside = issuesOutside(issues).filter((r) => !r.unreadable);
  inbox = issues.filter((r) => r.state === "inbox").length;
  known = [...new Set(issues.flatMap((r) => r.labels || []))];
  projects = plans;
  products = things.filter((p) => !p.unreadable);
  offered = new Map(products.map((p) => [p.name, p.labels || []]));
  return true;
}

async function mount(el) {
  root = el;
  fetchRows = newest(() => Promise.all([rows("issue"), rows("product"), rows("project"), readMarks(), pinnedViews()]));
  f = readParams(DEFAULTS);
  f.state = f.state === "closed" ? "closed" : "open";
  f.sort = f.sort === "created" ? "created" : "activity";
  on("new-issue", (b, e) => e.type === "click" && newIssue());
  on("view-pin", (b, e) => (e.type === "click" ? viewPinClicked(b, "issues", queryOf(f, DEFAULTS)) : undefined));
  try {
    if (!(await load())) return;
  } catch (err) {
    failedRead(root, err, drawn, { title: "Issues" });
    return;
  }
  if (!drawn) build();
}

function build() {
  if (f.product && f.product !== NO_PRODUCT && !products.some((p) => p.name === f.product)) f.product = "";
  root.innerHTML = `<div class="ck-wrap issues-page"><div class="ck-head issues-head" data-f="head"></div>${listSearch("issues", f.q, "Search the issues in no project by title or name")}<div class="ck-lcard issues-card" data-f="card"></div></div>`;
  headOf = -1;
  rowsOf = "";
  draw();
  drawn = true;
}

async function refresh() {
  try {
    if (!(await load())) return;
  } catch (err) {
    failedRead(root, err, drawn, { title: "Issues" });
    return;
  }
  if (!drawn) return build();
  keepPlace(root, draw);
  if (reveal) {
    const made = root.querySelector(`[data-cd=issue-row][data-name="${CSS.escape(reveal)}"]`);
    reveal = null;
    if (made) made.scrollIntoView({ block: "center" });
  }
}

const at = (r) => {
  const stamp = f.sort === "created" ? r.created : r.changed;
  const t = stamp ? Date.parse(stamp.at) : 0;
  return Number.isNaN(t) ? 0 : t;
};

// A key that leaves the same rows shown draws the bar alone: drawing a few hundred rows anew is what a key cannot
// afford.
function draw() {
  if (headOf !== reads) {
    headOf = reads;
    const open = outside.filter((r) => isOpen(r.state)).length;
    const about = `The issues that are not in the inbox and that no project includes, directly or through a parent. The others are on the boards of their projects, and what nobody has triaged yet waits in <a href="${esc(href("inbox"))}">the inbox</a>.`;
    root.querySelector("[data-f=head]").innerHTML =
      `<h1 data-cd="page-title">Issues</h1>${help(about, "About issues")}<span class="muted" data-cd="page-count">${esc(plural(open, "open issue"))} in no project, ${outside.length} in all</span><span class="grow"></span>` +
      `<a class="btn issues-inbox" href="${esc(href("inbox"))}" data-cd="inbox-button" data-n="${inbox}" title="What nobody has triaged yet">${IC.inbox}The inbox<span class="cnt">${inbox}</span></a>` +
      `<button type="button" class="btn primary" data-do="new-issue" data-cd="new-issue" title="Write a new issue (n)">${IC.plus}New issue</button>`;
  }
  const shown = outside.filter((r) => passes(r, f, TESTS));
  const when = new Map(shown.map((r) => [r, at(r)]));
  shown.sort((a, b) => when.get(b) - when.get(a));
  const groups = GROUPS[f.state].map((s) => ({ s, list: shown.filter((r) => r.state === s) })).filter((g) => g.list.length);
  const narrowed = !!(f.q || f.product || f.label.length);
  const card = root.querySelector("[data-f=card]");
  const bar = card.querySelector("[data-cd=list-bar]");
  // The rows of a folded group are shown too, for Select all, in the order of the groups.
  const order = groups.flatMap((g) => g.list.map((r) => r.name));
  const of = [reads, f.state, !!f.product, narrowed && !groups.length, [...foldsOf("issues")].join(" "), ...groups.map((g) => `${g.s}:${g.list.map((r) => r.name).join(" ")}`)].join("\n");
  if (bar && of === rowsOf) bar.outerHTML = barHtml(order);
  else {
    rowsOf = of;
    const body = groups.length
      ? groups.map((g) => groupHtml({ bar: "issues", value: g.s, label: pill.plain(g.s), n: g.list.length, noun: "issue", body: g.list.map(rowHtml).join("") })).join("")
      : empty(narrowed ? "No issue outside a project matches the filters." : f.state === "open" ? "Every open issue is in a project or in the inbox." : "No issue outside a project is complete or cancelled.");
    card.innerHTML = barHtml(order) + body;
  }
  writeParams(f, DEFAULTS);
}

function rowHtml(r) {
  return issueRow(r, { state: "menu", product: f.product ? false : undefined, offered: r.product ? offered.get(r.product.name) || [] : [], current: r.name === cursor, cls: "issues-row", lead: rowCheck("issues", r.name), meta: threadMarks(talks[r.name]) });
}

// The actions on the issues checked: their state, their labels and the projects that name them.
function actions(names) {
  const byName = new Map(outside.map((r) => [r.name, r]));
  const list = names.map((n) => byName.get(n)).filter(Boolean);
  const offers = [...new Set(list.flatMap((r) => (r.product ? offered.get(r.product.name) || [] : [])))];
  return [stateAction(list), labelAction(list, { offered: offers, known }), projectAction(list, { projects })];
}

function barHtml(order) {
  const byState = counts(outside, f, TESTS, "state", (r) => (isOpen(r.state) ? "open" : "closed"));
  const byProduct = counts(outside, f, TESTS, "product", productKey);
  const byLabel = counts(outside, f, TESTS, "label", (r) => r.labels);
  for (const l of f.label) if (!byLabel.has(l)) byLabel.set(l, 0);
  return listBar({
    id: "issues",
    states: [
      { value: "open", label: "Open", n: byState.get("open") || 0, icon: IC.issue },
      { value: "closed", label: "Closed", n: byState.get("closed") || 0, icon: IC.check },
    ],
    state: f.state,
    menus: [
      { id: "product", label: "Product", placeholder: "Filter products", choices: productChoices(products, byProduct, f.product), chosen: f.product ? [f.product] : [] },
      { id: "labels", label: "Labels", multi: true, placeholder: "Filter labels", choices: [...byLabel.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([l, n]) => ({ value: l, label: l, n })), chosen: f.label },
    ],
    sort: { id: "sort", label: "Sort", choices: SORTS, chosen: [f.sort], def: "activity" },
    tail: viewPin("issues", queryOf(f, DEFAULTS), pinned),
    select: { rows: order, all: order, actions, onSelect: () => keepPlace(root, draw) },
    onState: (v) => change({ state: v }),
    onMenu: (id, values) => change(id === "product" ? { product: values[0] || "" } : id === "labels" ? { label: values } : { sort: values[0] || "activity" }),
    onSearch: (q) => change({ q: q.trim() }),
    onFold: () => keepPlace(root, draw),
  });
}

function change(to) {
  Object.assign(f, to);
  keepPlace(root, draw);
}

function key(e) {
  const list = [...root.querySelectorAll("[data-cd=issue-row]")];
  if (e.key === "j" || e.key === "k") {
    const now = step(list, e.key === "j" ? 1 : -1);
    if (now) cursor = now.dataset.name;
    return true;
  }
  if (e.key === "Enter" || e.key === "x") {
    const now = list.find((r) => r.getAttribute("aria-current") === "true");
    if (!now) return false;
    if (e.key === "x") toggleCheck("issues", now.dataset.name);
    else location.href = href("issue", now.dataset.name);
    return true;
  }
  if (e.key === "/") {
    root.querySelector("[data-cd=list-search]").focus();
    return true;
  }
  if (e.key === "n") {
    newIssue();
    return true;
  }
  return false;
}

// A new issue of a product, in the state chosen, todo unless another is; one in the inbox goes to the inbox.
async function newIssue() {
  let issues;
  try {
    issues = await rows("issue");
  } catch (err) {
    return failed(err);
  }
  const def = f.product && f.product !== NO_PRODUCT ? f.product : products[0] ? products[0].name : "";
  let chosen = () => [];
  const option = (value, label, on) => `<option value="${esc(value)}"${on ? " selected" : ""}>${esc(label)}</option>`;
  dialog({
    id: "new-issue",
    title: "New issue",
    ok: "Create the issue",
    hint: "Writes one file in issues/",
    body:
      productField(products, { chosen: def }) +
      `<label class="ck-field"><span>Title</span><input class="ck-input" data-cd="field" data-field="title" placeholder="What is to be done or decided, in one line" autocomplete="off"></label>` +
      `<p class="ck-hint issues-name" data-cd="name-hint"></p>` +
      `<label class="ck-field"><span>State</span><select class="ck-input" data-cd="field" data-field="state">${ISSUE_STATES.map((s) => option(s, `${s}: ${MEANS[s].toLowerCase()}`, s === "todo")).join("")}</select></label>` +
      `<p class="ck-hint issues-note">You write it, so you say which it is. One in the state inbox goes to the inbox instead of this list; to report something, use the inbox.</p>` +
      `<label class="ck-field"><span>Text <span class="muted">Markdown, optional</span></span><textarea class="ck-input issues-ta" data-cd="field" data-field="text" rows="5" placeholder="What is to be done or decided"></textarea></label>` +
      labelsFieldHtml() +
      `<p class="ck-hint">It is in no project yet: a project can include it from its board, or from the issue's own page.</p>` +
      `<p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      chosen = labelsField(box, () => products.find((x) => x.name === box.querySelector("[data-field=product]").value) || null);
      nameHint(box, issues, { tail: "The name never changes; the title can." });
      box.querySelector("[data-field=title]").focus();
    },
    async onOk(box) {
      const value = (k) => box.querySelector(`[data-field="${k}"]`).value;
      const fail = (words) => formError(box, words);
      const title = value("title").trim();
      if (!title) return fail("An issue needs a title.");
      const labels = chosen();
      let made;
      try {
        made = await create("issue", { title, text: value("text"), product: value("product"), state: value("state"), labels });
      } catch (err) {
        return fail(err.message);
      }
      wrote("issue", made.name, `a new issue in the state ${esc(made.state)}`);
      if (made.state !== "inbox") {
        cursor = made.name;
        reveal = made.name;
        if (isOpen(made.state) !== (f.state === "open")) f.state = isOpen(made.state) ? "open" : "closed";
      }
      return true;
    },
  });
}
