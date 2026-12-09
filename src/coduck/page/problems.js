// The view Problems, at /problems: what CoDuck found in the state repository and could not use as written, by the
// server's groups with a chip to each, the thing each problem belongs to and what CoDuck does meanwhile; the loops of
// children and of blocked-by; the lines as coduck state problems prints them; or the words that nothing is wrong.
// Takes esc and plural from state.js, the requests from things.js and the pieces from ui.js. Offers mount, refresh
// and keys.
import { esc, plural } from "./state.js";
import { rows, problems, loops, href, newest } from "./things.js";
import { IC, num, help, chip, keepPlace, failedRead, readWorked, on } from "./ui.js";

export { mount, refresh, keys };

const keys = null;
const ABOUT = "What CoDuck found when it read the state repository and could not use as written. CoDuck reads each file by itself, so everything else keeps working: the rest of a file where it can, and every other file. It repairs nothing: a problem goes away when someone fixes the file, in an editor or with a commit.";
// The server's groups, in its order.
const GROUPS = [
  { id: "unreadable", title: "Files that are no text", rule: "A file of a product, a project or an issue that is not text, or that is a link or a submodule and no plain file. CoDuck reads nothing in it and uses none of its fields." },
  { id: "header", title: "A header CoDuck cannot read", rule: "A header that never ends, has Windows line endings or holds a line CoDuck cannot read, as an empty one or a field written twice; or a project or an issue whose file opens with no header. CoDuck uses none of the fields of such a file." },
  { id: "field", title: "A field CoDuck cannot use", rule: "A product or a state that is missing, a list where product, state or origin takes one value, or a pull request in another form than owner/repo#N. A file without its product or state, or with a list for one of them, is used for none of its fields; a pull request in another form leaves the rest of the file in use." },
  { id: "state", title: "A state CoDuck does not know", rule: "The state is none of the seven states of an issue, or neither open nor closed for a project. CoDuck uses none of the fields of such a file." },
  { id: "product", title: "A product that is not found", rule: "The product field names no product. The rest of the file is used." },
  { id: "reference", title: "A name that leads nowhere", rule: "A name in the children, the blocked-by or the issues of a file that is the name of no issue, or a name that a list holds twice. A name is matched exactly: an id alone, or an id with other words, names nothing. The rest of the file is used." },
  { id: "stray", title: "Files that are no product, project or issue", rule: "A file whose name follows no rule, or a folder inside one of the three folders. CoDuck reads nothing in it." },
  { id: "repository", title: "A folder that is no folder", rule: "One of the three folders, products, projects or issues, is a file. CoDuck reads nothing of that kind and writes none until it is a folder." },
  { id: "review", title: "Reviews CoDuck cannot read", rule: "A review ref whose name follows no rule, whose newest commit holds no review.json, or whose review is in a format this version does not read. CoDuck shows the review nowhere else, and leaves its ref as it is." },
];
const LOOPS_RULE = "Issues that block each other, or are each other's children. A loop is no problem of a file, and the count at the top leaves it out: every file in it is read as written. It is listed here so that one can be found. CoDuck does not prevent a loop and does not fail on one.";
const ICONS = { issue: "file", project: "project", product: "product", review: "review" };

let root = null;
let got = null;
let fetchAll = null;
let printed = false;
let placed = false;

async function mount(el) {
  root = el;
  fetchAll = newest(load);
  on("show-check", (btn, e) => e.type === "click" && showCheck(btn));
  let found;
  try {
    found = await fetchAll();
  } catch (err) {
    failedRead(root, err, false, { title: "Problems" });
    return;
  }
  if (!found) return;
  readWorked();
  got = found;
  draw();
  toHash();
}

// The rows are read first, so that the redraw itself is one step and keepPlace can keep the reader's place.
async function refresh() {
  let found;
  try {
    found = await fetchAll();
  } catch (err) {
    // A read that began after the first one takes its place, and so draws what the first would have drawn.
    failedRead(root, err, !!got, { title: "Problems" });
    return;
  }
  if (!found) return;
  readWorked();
  got = found;
  keepPlace(root, draw);
  toHash();
}

// The page is drawn after the browser looked for the group the address names, so the first draw goes there.
function toHash() {
  if (placed) return;
  placed = true;
  let id = location.hash.slice(1);
  try {
    id = decodeURIComponent(id);
  } catch {
    // An address with a broken escape names its group as written.
  }
  const at = id && document.getElementById(id);
  if (at && root.contains(at)) at.scrollIntoView();
}

async function load() {
  const [list, looped, issues, projects, products] = await Promise.all([problems(), loops(), rows("issue"), rows("project"), rows("product")]);
  const byName = (all) => new Map(all.map((r) => [r.name, r]));
  // A review that cannot be read is in no listing, so its problem names no thing to open.
  return { list, loops: looped.loops, more: looped.more, found: { issue: byName(issues), project: byName(projects), product: byName(products), review: new Map() } };
}

function draw() {
  const { list, loops: ls } = got;
  const files = new Set(list.map((p) => p.path)).size;
  const count = list.length ? `${plural(list.length, "problem")} in ${plural(files, "file or folder", "files or folders")}` : "nothing is wrong";
  let body;
  if (list.length) {
    const by = GROUPS.map((g) => ({ g, items: list.filter((p) => p.group === g.id) })).filter((x) => x.items.length);
    const chips = by.map(({ g, items }) => `<a href="#${g.id}" data-cd="problems-chip" data-group="${g.id}" data-n="${items.length}">${esc(g.title)} <b>${items.length}</b></a>`).join("");
    const loopsChip = ls.length ? `<a href="#loops" class="loop" data-cd="loops-chip" data-n="${ls.length}">Loops <b>${ls.length}</b></a>` : "";
    const groups = by.map(({ g, items }) => `<section class="lsec problems-sec" id="${g.id}" data-cd="problem-group" data-group="${g.id}"${g.id === "review" ? ' data-kind="review"' : ""} data-n="${items.length}"><h2 class="lsec-h"><span data-cd="group-title">${esc(g.title)}</span><span class="muted">${plural(items.length, "problem")}</span></h2><p class="problems-rule">${esc(g.rule)}</p>${items.map(row).join("")}</section>`).join("");
    body = `${tools(list)}<nav class="problems-index" data-cd="problems-index">${chips}${loopsChip}</nav>${groups}`;
  } else {
    body = `<div class="problems-none" data-cd="no-problems">${IC.check}<div><b>Nothing is wrong.</b> CoDuck read every file of the state repository and could use each one as written.</div></div>`;
  }
  root.innerHTML = `<div class="ck-wrap"><div class="ck-head"><h1 data-cd="page-title">Problems</h1>${help(ABOUT, "About problems")}<span class="muted" data-cd="page-count">${count}</span></div>${body}${loopsHtml()}</div>`;
}

const checkWords = (open) => (open ? "Hide what <code>coduck state problems</code> prints" : "Show them as <code>coduck state problems</code> prints them");

function tools(list) {
  const text = ["$ coduck state problems", ...list.map((p) => `${p.path}${p.line == null ? "" : `:${p.line}`}: ${p.words}`)].join("\n");
  return `<div class="problems-tools"><button type="button" class="btn sm" data-do="show-check" data-cd="show-check" aria-expanded="${printed}">${IC.file}<span>${checkWords(printed)}</span></button><span class="muted-sm">The command reports the same problems, one per line with its file and line.</span></div><pre class="cd-code problems-check" data-cd="check-text"${printed ? "" : " hidden"}>${esc(text)}</pre>`;
}

function showCheck(btn) {
  printed = !printed;
  root.querySelector("[data-cd=check-text]").hidden = !printed;
  btn.setAttribute("aria-expanded", String(printed));
  btn.querySelector("span").innerHTML = checkWords(printed);
}

function row(p) {
  const line = p.line == null ? "" : String(p.line);
  const thing = p.kind ? got.found[p.kind].get(p.name) : null;
  const where = `<code class="problems-path">${esc(p.path)}</code>${line ? `<span class="problems-line">line ${line}</span>` : ""}${about(p, thing)}`;
  return `<div class="problems-row" data-cd="problem" data-path="${esc(p.path)}" data-line="${line}" data-keep="problem:${esc(p.path)}:${line}:${esc(p.words)}"><span class="problems-ic">${IC.alert}</span><div class="problems-body"><div class="problems-top">${where}</div><div class="problems-what">${esc(p.words)}</div>${nowhere(p)}<div class="problems-mean"><b>Meanwhile.</b> ${esc(meanwhile(p, thing))} <span class="problems-rep">It repairs nothing.</span></div></div></div>`;
}

function about(p, thing) {
  if (!thing) return "";
  const shown = thing.title.length > 72 ? `${thing.title.slice(0, 70).replace(/\s+\S*$/, "")}...` : thing.title;
  return `<a class="problems-about" data-cd="problem-about" href="${esc(href(p.kind, p.name))}" title="Open the ${esc(p.kind)}: ${esc(thing.title)}">${IC[ICONS[p.kind]]}<span>${esc(shown)}</span>${num(p.name)}</a>`;
}

// A name that leads nowhere, from the problem's field and the name as written; a name written twice leads somewhere.
const twice = (p) => p.group === "reference" && !!p.ref && got.found.issue.has(p.ref);
function nowhere(p) {
  if (!p.ref || (p.group !== "reference" && p.group !== "product") || twice(p)) return "";
  const shown = p.group === "product" ? chip.product({ name: p.ref, title: null }, { full: true }) : chip.issue({ name: p.ref, missing: true });
  return `<div class="problems-ref"><span class="muted-sm"><code>${esc(p.field || p.group)}</code> names</span>${shown}</div>`;
}

// A field CoDuck cannot use leaves the rest of a usable file in use, as a pull request in another form does; the
// other problems of the group make the file unusable.
function meanwhile(p, thing) {
  if (p.group === "stray") return "It is in no view of the page; every other file is read as usual.";
  if (p.group === "review") return "The review is on no list, in no feed and in no count, and its ref stays as it is; every other review is read as usual.";
  if (p.group === "repository") return "CoDuck reads nothing of that kind and writes none until it is a folder; the other folders are read as usual.";
  if (p.group === "product") return `The ${p.kind} shows under no product, with this problem: in the lists of all products, and in no product's own. Its other fields are used.`;
  if (p.group === "reference") {
    if (twice(p)) return "The page counts the name once, at its first place, and the file keeps it as written.";
    const field = p.field;
    if (field === "blocked-by") return "The name shows as not found on the issue, and stays in the file. It blocks nothing.";
    if (field === "issues") return "The name shows as not found on the board of the project, and stays in the file.";
    return "The name shows as not found where it is listed, and stays in the file.";
  }
  if (thing && !thing.unreadable) return "Its other fields are used, and the value stays in the file as written.";
  const raw = p.group === "unreadable" ? "" : " and its raw text";
  if (p.kind === "project") return `The project shows with this problem${raw}, and none of its parts; its issues are still issues. Projects lists it apart, and the page offers no control that would rewrite its header.`;
  if (p.kind === "product") return `The product is listed by the name of its file, with this problem${raw}, and the page offers no control that would rewrite its header. The issues and projects that name it are still shown.`;
  const blocks = p.group === "state" ? " An issue whose state cannot be read blocks nothing." : "";
  return `The issue shows with this problem${raw}, and the page offers no control that would rewrite its header. It is in no inbox, list or count.${blocks}`;
}

function loopsHtml() {
  const { loops: ls, more } = got;
  if (!ls.length) return "";
  const rest = more ? `<p class="problems-rule problems-more" data-cd="loops-more">And more: CoDuck lists the first ${ls.length} loops it finds, and there are others.</p>` : "";
  return `<section class="lsec problems-sec" id="loops" data-cd="loops" data-n="${ls.length}"><h2 class="lsec-h">Loops<span class="muted">${plural(ls.length, "loop")}</span></h2><p class="problems-rule">${esc(LOOPS_RULE)}</p>${ls.map(loopRow).join("")}${rest}</section>`;
}

function loopRow(l) {
  const { issue, project } = got.found;
  const verb = l.field === "blocked-by" ? "is blocked by" : "has as a child";
  const chain = [...l.names, l.names[0]].map((n, i) => `${i ? `<span class="problems-verb">${verb}</span>` : ""}${chip.issue(issue.get(n) || { name: n, missing: true }, { max: 46 })}`).join("");
  const boards = [...new Set(l.names.flatMap((n) => (issue.has(n) ? issue.get(n).partOf.projects : [])))];
  const where = boards.length ? `<span class="muted-sm">on the board of</span>${boards.map((b) => chip.project({ name: b, title: project.has(b) ? project.get(b).title : null })).join("")}` : "";
  const mean = l.field === "blocked-by" ? "Every issue in the loop shows as blocked until someone breaks it, by removing a name from one blocked-by." : "A board shows each issue once and marks where the loop closes; nothing that follows children runs for ever.";
  return `<div class="problems-row loop" data-cd="loop" data-field="${esc(l.field)}" data-keep="loop:${esc(l.field)}:${esc(l.names.join(" "))}"><span class="problems-ic">${IC.loop}</span><div class="problems-body"><div class="problems-top"><span class="problems-loopt">A loop of ${esc(l.field)}, of ${plural(l.names.length, "issue")}</span>${where}</div><div class="problems-chain">${chain}</div><div class="problems-mean"><b>Meanwhile.</b> CoDuck shows the relations as written. ${esc(mean)} <span class="problems-rep">It repairs nothing.</span></div></div></div>`;
}
