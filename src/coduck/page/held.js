// The view Held back, at /held: every action written on this instance that did not land, newest first, as GET
// /api/held gives them, each a card with its kind, its thing, when it was written and when it was held, why, what it
// held, and Try again, Drop with its question, and for a Post all Back to drafts. It is a page and no dialog, so that
// Escape, a click beside a card and a redraw close nothing on it.
// Takes esc and plural from state.js, the requests from things.js and the pieces from ui.js. Offers mount, refresh
// and keys.
import { esc, plural } from "./state.js";
import { held, retryHeld, dropHeld, heldToDrafts, rows, href, newest, drawn } from "./things.js";
import { IC, num, help, time, toast, failed, keepPlace, failedRead, readWorked, on } from "./ui.js";

export { mount, refresh, keys };

const keys = null;
const ABOUT = "What you wrote on this instance that did not land: the state changed at the remote before it got there, in a way the write was not made over. Nothing of it is applied, here or at the remote, until you try it again; Drop takes it away for good.";
// The words of each kind of entry, by the first word of the subject of the commit it would have made.
const KINDS = { post: "Post all", describe: "Description", reply: "Reply", thread: "New thread", comment: "Comment", resolve: "Resolve", reopen: "Reopen", edit: "Edit", apply: "Apply", withdraw: "Withdraw", done: "Done", base: "Base", labels: "Labels", product: "Product", note: "Note", head: "Head", ready: "Ready", remote: "Remote", open: "Open", spec: "Run specification", pull: "Pull", make: "Change", create: "Change", set: "Change", add: "Change", remove: "Change", move: "Change", attach: "Change", pin: "Pin", unpin: "Unpin", rename: "Rename", star: "Star", unstar: "Unstar" };
const VERDICTS = { approve: "Approve", comment: "Comment" };

let root = null;
let got = null;
let shown = "";
let fetchAll = null;
let placed = false;
// The entries whose Drop question is open, and the control of each entry whose write is on its way.
const asking = new Set();
const sending = new Map();

async function mount(el) {
  root = el;
  fetchAll = newest(load);
  on("held-retry", (btn) => retry(btn.dataset.id));
  on("held-drop", (btn) => ask(btn.dataset.id, true));
  on("held-drop-keep", (btn) => ask(btn.dataset.id, false));
  on("held-drop-confirm", (btn) => drop(btn.dataset.id));
  on("held-drafts", (btn) => toDrafts(btn.dataset.id));
  await refresh();
  toHash();
}

// Rule 467: the page follows the held entries, which move apart from main, and draws again in place only when what
// it read differs from what it drew.
async function refresh() {
  let found;
  try {
    found = await fetchAll();
  } catch (err) {
    failedRead(root, err, !!got, { title: "Held back" });
    return;
  }
  if (!found) return;
  readWorked();
  got = found;
  const now = JSON.stringify([got.list, got.titles, [...asking], [...sending]]);
  if (now === shown) return;
  if (shown) keepPlace(root, draw);
  else draw();
}

async function load() {
  const [list, issues, projects, products] = await Promise.all([held(), rows("issue").catch(() => []), rows("project").catch(() => []), rows("product").catch(() => [])]);
  const titles = {};
  for (const [kind, all] of [["issue", issues], ["project", projects], ["product", products]]) for (const r of all) titles[`${kind} ${r.name}`] = r.title;
  return { list, titles };
}

// An address of a review's line names the first of its entries.
function toHash() {
  if (placed || !got) return;
  placed = true;
  const at = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
  if (at && root.contains(at)) at.scrollIntoView();
}

function draw() {
  const list = got.list;
  for (const id of [...asking]) if (!list.some((e) => e.id === id)) asking.delete(id);
  shown = JSON.stringify([list, got.titles, [...asking], [...sending]]);
  const count = list.length ? plural(list.length, "action") : "none";
  const body = list.length
    ? `<p class="held-lede">What you wrote on this instance that did not land, because the state changed at the remote before it got there. Each stays here, applied nowhere, until you try it again or drop it. Newest first.</p>${list.map(card).join("")}`
    : `<div class="held-none" data-cd="held-none">${IC.check}<div>Nothing is held back. Everything you wrote here landed, or waits to be pushed.</div></div>`;
  root.innerHTML = `<div class="ck-wrap held-page" data-cd="held-list"><div class="ck-head"><h1 data-cd="page-title">Held back</h1>${help(ABOUT, "About held back actions")}<span class="muted" data-cd="page-count">${count}</span></div>${body}</div>`;
}

function card(e) {
  // A refusal over a conflict carries the conflict in its words too, which the block of what it held shows once.
  const conflicted = !!e.shows && typeof e.shows.conflict === "string";
  const reasons = (e.reasons || []).map((r) => `<p>${esc(conflicted ? String(r).split("\n")[0] : r)}</p>`).join("");
  const asked = asking.has(e.id);
  const tool = (name, words, cls = "") => {
    const busy = sending.get(e.id) === name;
    return `<button type="button" class="btn sm${cls}" data-do="${name}" data-cd="${name}" data-id="${esc(e.id)}"${name === "held-drop" ? ` aria-expanded="${asked}"` : ""}${busy ? ' data-state="sending" aria-busy="true" disabled' : sending.has(e.id) ? " disabled" : ""}>${busy ? "Sending" : words}</button>`;
  };
  const tools = [e.kind === "post" ? tool("held-drafts", "Back to drafts", " primary") : "", tool("held-retry", "Try again"), tool("held-drop", "Drop")].join("");
  const question = asked
    ? `<div class="nt-confirm held-ask" data-cd="held-drop-ask"><span>Drop it for good? It is written nowhere, here or at the remote.</span><span class="grow"></span><button type="button" class="btn xs" data-do="held-drop-keep" data-cd="held-drop-keep" data-id="${esc(e.id)}">Keep it</button><button type="button" class="btn xs danger-solid" data-do="held-drop-confirm" data-cd="held-drop-confirm" data-id="${esc(e.id)}"${sending.get(e.id) === "held-drop-confirm" ? ' data-state="sending" aria-busy="true" disabled' : ""}>${sending.get(e.id) === "held-drop-confirm" ? "Sending" : "Drop"}</button></div>`
    : "";
  const when = `written ${time(e.at, true)}, held ${time(e.heldAt, true)}`;
  const head = `<header class="held-head"><span class="lbl held-kind">${esc(KINDS[e.kind] || e.kind)}</span><span class="held-thing">${thingHtml(e)}</span><span class="grow"></span><span class="held-when">${when}</span></header>`;
  return `<article class="held-card" id="held-${esc(e.id)}" data-cd="held-entry" data-id="${esc(e.id)}" data-kind="${esc(e.kind)}" data-keep="held ${esc(e.id)}">${head}<div class="held-why" data-cd="held-reason">${IC.alert}<div>${reasons}</div></div>${showsHtml(e)}<footer class="held-tools">${tools}</footer>${question}</article>`;
}

// A review by its name, an issue, a project or a product by its title and id, and main or the pins by what they are.
function thingHtml(e) {
  const t = e.thing;
  if (t && t.kind === "review") return `on review <a href="${esc(href("review", t.name))}" data-cd="held-thing" data-kind="review" data-name="${esc(t.name)}">${esc(t.name)}</a>`;
  if (t) {
    const title = got.titles[`${t.kind} ${t.name}`];
    return `on ${esc(t.kind)} <a href="${esc(href(t.kind, t.name))}" data-cd="held-thing" data-kind="${esc(t.kind)}" data-name="${esc(t.name)}">${esc(title == null ? t.name : title)}</a> ${num(t.name)}`;
  }
  if (e.ref === "refs/heads/main") return "on main of the state repository";
  if (e.ref && e.ref.startsWith("refs/coduck/pins/")) return "on your pins";
  return e.ref ? `on <code>${esc(e.ref)}</code>` : "";
}

const lines = (a) => (a.startLine == null ? "" : a.startLine === a.endLine ? `, line ${a.startLine}` : `, lines ${a.startLine} to ${a.endLine}`);
function placeWords(p) {
  if (!p) return "";
  if (p.anchor) return `${p.anchor.path || "the description"}${lines(p.anchor)}`;
  if (p.thread) return p.thread === "conversation" ? "the conversation" : `thread ${p.thread}`;
  if (p.path) return p.path;
  if (p.edit) return `edit ${p.edit}`;
  return "";
}

// Rule 467: what the entry held, as text alone, so that nothing in it runs or links.
function showsHtml(e) {
  const s = e.shows || {};
  let inner = "";
  if (e.kind === "post") {
    const drafts = s.drafts || [];
    const verdict = VERDICTS[s.verdict] || s.verdict || "Post all";
    const summary = s.summary ? `, with the summary "${esc(s.summary)}"` : "";
    const lead = `${esc(verdict)}${summary}${drafts.length ? ` and ${plural(drafts.length, "draft")}:` : "."}`;
    const row = (d) => `<li><span class="held-dk">${esc(KINDS[d.kind] || d.kind || "")}</span><span class="held-dw">${esc(placeWords(d.place))}</span><span class="held-dt">${esc(d.text == null ? "" : d.text)}</span></li>`;
    const conflict = typeof s.conflict === "string" ? `<pre class="cd-code held-conflict">${esc(s.conflict)}</pre>` : "";
    inner = `<p class="held-sub">${lead}</p>${drafts.length ? `<ul class="held-drafts-list">${drafts.map(row).join("")}</ul>` : ""}${conflict}`;
  } else if (typeof s.conflict === "string" || typeof s.text === "string") {
    inner = `<pre class="cd-code held-conflict">${esc(typeof s.conflict === "string" ? s.conflict : s.text)}</pre>`;
  } else if (typeof s.body === "string") {
    inner = `<div class="held-text">${esc(s.body)}</div>`;
  } else if (typeof s.words === "string") {
    inner = `<p class="held-sub">${esc(s.words)}</p>`;
  }
  return inner ? `<div class="held-shows" data-cd="held-shows">${inner}</div>` : "";
}

// The question opens and closes inside the card alone, with no request.
function ask(id, open) {
  if (open) asking.add(id);
  else asking.delete(id);
  keepPlace(root, draw);
}

// Rule 488: a write's control says Sending until the page has drawn what it read after the answer, and its toast
// comes once that is drawn.
async function sent(id, name, run, words) {
  sending.set(id, name);
  keepPlace(root, draw);
  let toldErr = null;
  try {
    await run();
  } catch (err) {
    toldErr = err;
  }
  sending.delete(id);
  const before = shown;
  await refresh();
  if (shown === before) keepPlace(root, draw);
  await drawn();
  if (toldErr) return toldErr;
  toast(words);
  return null;
}

async function retry(id) {
  const err = await sent(id, "held-retry", () => retryHeld(id), "It landed, and goes to the remote with the next push.");
  if (!err) return;
  if (err.status === 409) toast(`Still held back: ${esc(err.message)}`, { fail: true });
  else failed(err);
}

async function drop(id) {
  const err = await sent(id, "held-drop-confirm", () => dropHeld(id), "Dropped.");
  if (err) failed(err);
}

async function toDrafts(id) {
  const entry = got && got.list.find((e) => e.id === id);
  const name = entry && entry.thing && entry.thing.kind === "review" ? entry.thing.name : null;
  const words = name ? `Your drafts are back on <a href="${esc(href("review", name))}" data-cd="toast-review">${esc(name)}</a>, to read again and post.` : "Your drafts are back, to read again and post.";
  const err = await sent(id, "held-drafts", () => heldToDrafts(id), words);
  if (err) failed(err);
}
