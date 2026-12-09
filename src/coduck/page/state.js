import { CoDuck as R } from "./core.js";

export { esc, MINUS, NAV_OFFSET, HEAD_ROOM, PANE_OFFSET, BADGE_ROOM, HOVER_BAND, POLL_MS, WATCH_SHOWN_MS, WATCH_HIDDEN_MS, CONVERSATION, STATUS, STATE, STATUSES, S, I, LOGO, plural, baseName, dirName, short, shortRef, baseRef, nameSegment, reviewUrl, threadUrl, apiUrl, blobUrl, linkedUrl, fileIndex, fileOf, isMd, cssEsc, docOf, isWhole, newKey, wholeKey, fmtDate, lineWords, locLabel, excerpt, getJson, send, readSeen, markSeen, seenQuery, toast, toastToo, isReviewer, mine, avatar, agentTag, throughTag, FINISHED_TAKES, finished, modeNow, threadById, draftById, draftsOn, openThreads, firstEvent, messagesOf, textOf, composersOf, andList, toggle };

const esc = R.escapeHtml;
const MINUS = "−";
const NAV_OFFSET = 96;
const HEAD_ROOM = 48;
const PANE_OFFSET = 40;
const BADGE_ROOM = 24;
const HOVER_BAND = 24;
const POLL_MS = 3000;
// Rule 487: the pace of the watch while the tab is shown and while it is hidden.
const WATCH_SHOWN_MS = 500;
const WATCH_HIDDEN_MS = 3000;
const CONVERSATION = "conversation";
const STATUS = { A: "Added", M: "Modified", D: "Deleted", T: "Type changed" };
const STATE = { open: "Open", done: "Done", merged: "Merged", closed: "Closed" };
const STATUSES = {
  "needs-input": ["Needs input", "Not approved, or changed or marked as needing input since your latest approval"],
  approved: ["Approved", "You approved the branch, and since then it did not change and no message marked it as needing input"],
  ready: ["Ready", "Approved, and the author says nothing more is in flight"],
};

function storedMode() {
  try {
    return localStorage.getItem("coduck.mode") === "direct" ? "direct" : "scratch";
  } catch {
    return "scratch";
  }
}

const S = {
  listing: null,
  name: null,
  rv: null,
  // Rules 472 and 475: every entry of GET /api/held, as the review page read it last.
  held: [],
  // Rule 486: the drafts this load posted as a message, which are posted no more while a read still shows them.
  posted: new Set(),
  files: [],
  blob: null,
  tab: "overview",
  treeOpen: true,
  menu: null,
  view: new Map(),
  layout: new Map(),
  extent: new Map(),
  expanded: new Map(),
  fileClosed: new Set(),
  dirClosed: new Set(),
  // Rules 128 to 141: All files, the head's listings by folder, the folders opened under All files, and the paths
  // opened from the tree; the page's memory alone, so a load forgets them.
  wholeTree: false,
  headTree: new Map(),
  dirOpened: new Set(),
  treeOpened: new Set(),
  active: null,
  navLast: null,
  // Rule 314: the words of the last step, which every redraw of the tab row draws again until the next step.
  navWords: "",
  colRaf: 0,
  mode: storedMode(),
  comp: new Map(),
  threadOpen: new Map(),
  modal: null,
  verdict: "comment",
  busy: 0,
  posting: false,
  postError: null,
  // Rules 474 and 481: a Post all the server refused shows its words, and one refused for a drafted description the
  // conflict its draft met, {draft, conflict, value}, while postError holds the words.
  postRefused: false,
  postConflict: null,
  recordingHead: false,
  // Rule 475: the held description whose Drop question is open, and the one whose drop is on its way, by entry id.
  descDrop: null,
  descDropping: null,
  seen: null,
  seenRemote: null,
  stale: false,
  doneError: null,
  doneSending: false,
  noteEdit: null,
  noteRemoving: null,
  noteOpen: new Set(),
  baseText: "",
  baseError: null,
  baseSending: false,
  listVersion: null,
  listPolling: false,
  listPatched: 0,
  opening: null,
  seenBefore: null,
  visitShas: new Set(),
  pushed: [],
  hides: 0,
  shown: false,
  failed: false,
  listNotice: null,
  things: { issues: new Map(), projects: new Map(), products: new Map() },
  address: null,
  target: null,
  mark: null,
  missing: null,
  link: null,
  diagram: null,
  runChoices: new Map(),
};

function svg(body, size) {
  const s = size || 16;
  return `<svg class="ic" width="${s}" height="${s}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}
const I = {
  down: svg('<path d="M4 6l4 4 4-4"/>'),
  right: svg('<path d="M6 4l4 4-4 4"/>'),
  sidebar: svg('<rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="M6.5 3v10"/>'),
  up: svg('<path d="M8 13V3.5M4 7.5l4-4 4 4"/>'),
  dn: svg('<path d="M8 3v9.5M4 8.5l4 4 4-4"/>'),
  left: svg('<path d="M13 8H3.5M7 4L3 8l4 4"/>', 14),
  unfold: svg('<path d="M8 1.5v4.5M5.5 3.5L8 6l2.5-2.5M8 14.5V10M5.5 12.5L8 10l2.5 2.5"/>', 14),
  foldUp: svg('<path d="M8 13V3.5M4 7.5l4-4 4 4"/>', 14),
  foldDown: svg('<path d="M8 3v9.5M4 8.5l4 4 4-4"/>', 14),
  folder: svg('<path d="M2 4h4l1.5 1.5h6.5v7H2z"/>', 14),
  file: svg('<path d="M4 1.5h5l3 3v10H4z"/><path d="M9 1.5v3h3"/>', 14),
  commit: svg('<circle cx="8" cy="8" r="2.5"/><path d="M1.5 8h4M10.5 8h4"/>', 14),
  branch: svg('<circle cx="5" cy="3.5" r="1.5"/><circle cx="5" cy="12.5" r="1.5"/><circle cx="11" cy="5" r="1.5"/><path d="M5 5v6M11 6.5c0 3-6 2.5-6 4.5"/>', 14),
  bot: svg('<rect x="3" y="5.5" width="10" height="7.5" rx="2"/><path d="M8 3.2v2.3"/><circle cx="8" cy="2.6" r="0.9" fill="currentColor" stroke="none"/><circle cx="6.2" cy="9.2" r="1" fill="currentColor" stroke="none"/><circle cx="9.8" cy="9.2" r="1" fill="currentColor" stroke="none"/>'),
  comment: svg('<path d="M2.5 3h11v7.5H8.5L5 13.5v-3H2.5z"/>', 14),
  plus: svg('<path d="M8 3.5v9M3.5 8h9"/>', 14),
  check: svg('<path d="M3 8.5l3 3 7-7"/>', 13),
  x: svg('<path d="M4 4l8 8M12 4l-8 8"/>'),
  suggest: svg('<path d="M2.5 4.5h6M2.5 8h4M2.5 11.5h6M12 9v5M9.5 11.5h5"/>', 14),
  pencil: svg('<path d="M10.5 2.5l3 3L6 13H3v-3z"/><path d="M9 4l3 3"/>', 14),
  trash: svg('<path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l0.7 8.5h5.6l0.7-8.5"/>', 14),
  note: svg('<path d="M3 2.5h10v6.5L8.5 13.5H3z"/><path d="M13 9H8.5v4.5"/><path d="M5.5 5.5h5M5.5 8h3"/>', 14),
  merge: svg('<circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="8" r="1.5"/><path d="M4.5 5v6M4.5 5c0 3 3 3 5.5 3"/>', 16),
  project: svg('<path d="M8 2l6 3-6 3-6-3z"/><path d="M2 8l6 3 6-3"/><path d="M2 11l6 3 6-3"/>', 13),
  clock: svg('<circle cx="8" cy="8" r="6"/><path d="M8 4.5V8l2.5 1.5"/>', 13),
  idle: svg('<path d="M13 9.5A5.5 5.5 0 1 1 6.5 3a4.5 4.5 0 0 0 6.5 6.5z"/>', 12),
  search: svg('<circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L14 14"/>', 15),
  grip: svg('<g fill="currentColor" stroke="none"><circle cx="6" cy="4" r="1"/><circle cx="10" cy="4" r="1"/><circle cx="6" cy="8" r="1"/><circle cx="10" cy="8" r="1"/><circle cx="6" cy="12" r="1"/><circle cx="10" cy="12" r="1"/></g>', 14),
  lines: svg('<path d="M2.5 4h11M2.5 8h11M2.5 12h11"/>', 18),
  enlarge: svg('<path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10"/>', 14),
  link: svg('<path d="M6.5 9.5l3-3"/><path d="M7.5 4.5l1-1a2.5 2.5 0 0 1 3.5 3.5l-1 1M8.5 11.5l-1 1A2.5 2.5 0 0 1 4 9l1-1"/>', 13),
  play: svg('<path d="M5 3.5v9l7-4.5z" fill="currentColor"/>', 14),
  eye: svg('<path d="M1.5 8s2.5-4.5 6.5-4.5S14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8z"/><circle cx="8" cy="8" r="2"/>', 14),
};
const LOGO = '<svg width="22" height="22" viewBox="0 0 32 32" aria-hidden="true" data-cd="mark"><path d="M26.24 9.21A14 14 0 1 0 26.24 22.79L22.75 20.85A10 10 0 1 1 22.75 11.15Z" fill="#1f2328"/><circle cx="14" cy="16" r="6" fill="none" stroke="#1f2328" stroke-width="3"/><path d="M24 13.2H28A2.8 2.8 0 0 1 28 18.8H24Z" fill="#e8590c"/></svg>';

const plural = (n, word, many) => `${n} ${n === 1 ? word : many || word + "s"}`;
const baseName = (p) => p.split("/").pop();
const dirName = (p) => (p.includes("/") ? p.slice(0, p.lastIndexOf("/") + 1) : "");
const short = (sha) => (sha ? sha.slice(0, 7) : "");
function shortRef(ref) {
  const prefix = ["refs/heads/", "refs/remotes/"].find((p) => ref.startsWith(p));
  return prefix ? ref.slice(prefix.length) : ref;
}
const isRemote = (ref) => ref.startsWith("refs/remotes/");
const baseRef = (ref) => `<code class="ref" data-cd="base" data-remote="${isRemote(ref)}" title="${esc(shortRef(ref))}${isRemote(ref) ? ": a remote tracking branch, as the last fetch left it" : ""}">${esc(shortRef(ref))}</code>`;
// Rule 477: a name is one segment of an address, its slashes written %2F and its colons, which a segment allows, as
// they are.
const nameSegment = (name) => encodeURIComponent(name).replace(/%3A/g, ":");
const reviewUrl = (name) => `/reviews/${nameSegment(name)}`;
const threadUrl = (id, k) => `${reviewUrl(S.name)}/thread/${encodeURIComponent(id)}${k == null ? "" : `/${k}`}`;
const apiUrl = (name) => `/api/reviews/${nameSegment(name)}`;
const blobUrl = (path, review) => `${reviewUrl(review ? review.name : S.name)}/blob/${path.split("/").map(encodeURIComponent).join("/")}`;
// CoDuck's view of a file of github.com, rule 156, the GitHub address whole in its query.
const linkedUrl = (address) => `/linked?url=${encodeURIComponent(address)}`;
const fileIndex = (path) => S.files.findIndex((f) => f.path === path);
const fileOf = (path) => S.files.find((f) => f.path === path);
const isMd = (f) => f.language === "markdown" && f.newText != null;
const cssEsc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s);
// A thread on the description has no path, so null names the description wherever a file path would go.
const docOf = (anchor) => (anchor && "path" in anchor ? anchor.path : null);
// Rule 122: a thread on a file as a whole names its path and side, and no lines.
const isWhole = (anchor) => !!anchor && "path" in anchor && anchor.startLine == null;
const newKey = (place) => `new:${place == null ? "" : place}`;
const wholeKey = (path) => `whole:${path}`;
// One formatter, made once: formatting with options is the dearest part of drawing a row of a list.
const DATE_TIME = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
function fmtDate(iso) {
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? String(at) : DATE_TIME.format(at);
}
function lineWords(a, b) {
  return a === b ? `line ${a}` : `lines ${a} to ${b}`;
}
function locLabel(side, a, b) {
  const w = lineWords(a, b);
  return side === "old" ? `Old ${w}` : w.charAt(0).toUpperCase() + w.slice(1);
}
// The marks of Markdown are taken out of an excerpt, but for the code of a fenced block, whose underscores and stars
// are its own.
function excerpt(body, max) {
  let fence = null;
  const rows = (body || "")
    .replace(/```suggestion[\s\S]*?```/g, " (suggested change) ")
    .split("\n")
    .map((row) => {
      const marks = /^\s*(`{3,}|~{3,})/.exec(row);
      if (!fence && marks) fence = marks[1];
      else if (fence && marks && marks[1][0] === fence[0] && marks[1].length >= fence.length) fence = null;
      else if (fence) return row;
      return marks ? row.replace(/[`~]/g, "") : row.replace(/[`*_#>]/g, "");
    });
  const t = rows.join(" ").replace(/\s+/g, " ").trim();
  const n = max || 90;
  return t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t;
}

// An answer that is no success throws an error with the status, the server's words and its whole body. Rule 488: a
// request of the page that has no answer within the limit, LIMIT_MS unless its caller asks for another or for none
// (null), fails as one the server did not answer, so that nothing waits on it for ever; the limit is a timer of the
// page's own, as AbortSignal.timeout keeps a clock of its own. A signal the caller gives ends the request as well.
const LIMIT_MS = 20000;
async function getJson(url, options, limit = LIMIT_MS) {
  const stop = new AbortController();
  const given = options && options.signal;
  if (given && given.aborted) stop.abort();
  else if (given) given.addEventListener("abort", () => stop.abort(), { once: true });
  let timedOut = false;
  const timer =
    limit === null
      ? 0
      : setTimeout(() => {
          timedOut = true;
          stop.abort();
        }, limit);
  // The page cannot know whether a change that got no answer was written.
  const late = () => new Error(`the server did not answer within ${limit / 1000} seconds; if this was a change, it may have been written`);
  try {
    let resp;
    try {
      resp = await fetch(url, { ...options, signal: stop.signal });
    } catch (err) {
      throw timedOut ? late() : err;
    }
    const body = await resp.json().catch(() => null);
    if (timedOut) throw late();
    if (!resp.ok) throw Object.assign(new Error((body && body.error) || `${resp.status} ${resp.statusText}`), { status: resp.status, body });
    return body;
  } finally {
    clearTimeout(timer);
  }
}

function send(method, path, body) {
  const options = { method, headers: { "X-Coduck": "1" } };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  return getJson(`${apiUrl(S.name)}${path}`, options);
}

const seenKey = (id) => `coduck.seen.${id}`;
const FULL_ID = /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/;
// Rule 352: a version is an action id, or a commit's id where its commit carries none.
const VERSION_ID = /^(?:[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64})$/;
function readSeen(id) {
  let pair = null;
  try {
    pair = JSON.parse(localStorage.getItem(seenKey(id)));
  } catch {
    return null;
  }
  const field = (value, form) => (typeof value === "string" && form.test(value) ? value : null);
  const seen = pair && typeof pair === "object" ? { version: field(pair.version, VERSION_ID), head: field(pair.head, FULL_ID) } : null;
  return seen && (seen.version || seen.head) ? seen : null;
}
function markSeen() {
  if (!S.opening || !S.rv) return;
  try {
    localStorage.setItem(seenKey(S.opening), JSON.stringify({ version: S.rv.version, head: S.rv.head }));
  } catch {
    // A page that may not store marks everything new on the next visit.
  }
}
function seenQuery(pair) {
  const p = new URLSearchParams();
  if (pair && pair.version) p.set("seenVersion", pair.version);
  if (pair && pair.head) p.set("seenHead", pair.head);
  return p.toString();
}

let toastTimer = 0;
let toastGiven = false;
function toast(msg) {
  const t = document.getElementById("toast");
  if (!t) return;
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 3200);
  toastGiven = true;
  queueMicrotask(() => {
    toastGiven = false;
  });
}

// A notice that comes in the same turn as another joins it, so that neither hides the other.
function toastToo(msg) {
  const t = document.getElementById("toast");
  toast(toastGiven && t && t.textContent ? `${t.textContent} ${msg}` : msg);
}

// Who wrote what is the side each write recorded, which the review view gives every event as its role.
const isReviewer = (m) => m.role === "reviewer";
const mine = (m) => ({ ...m, author: S.rv.reviewer, role: "reviewer" });
function avatar(m, size) {
  const cls = size ? ` ${size}` : "";
  return isReviewer(m) ? `<span class="av av-human${cls}" title="Reviewer">${esc(m.author.charAt(0))}</span>` : `<span class="av av-agent${cls}" title="Agent">${I.bot}</span>`;
}
// The robot of an agent's avatar says Agent in its title; no words beside the name repeat it.
const agentTag = () => "";
const throughTag = (m) => (m.through ? `<span class="through" data-cd="through">through ${esc(m.through)}</span>` : "");

// What a finished review still takes, each at once and never as a draft.
const FINISHED_TAKES = "messages, notes and changes of its product and labels";
const finished = () => S.rv.review.state !== "open";
const modeNow = () => (finished() ? "direct" : S.mode);
const threadById = (id) => S.rv.threads.find((t) => t.id === id);
const draftById = (id) => S.rv.drafts.find((d) => d.id === id);
const draftsOn = (tid, kinds) => S.rv.drafts.filter((d) => d.thread === tid && kinds.includes(d.kind));
const openThreads = () => S.rv.threads.filter((t) => t.id !== CONVERSATION && t.state === "open");
const firstEvent = (t) => t.events[0] || {};
const messagesOf = (t) => t.events.filter((e) => e.type === "message");

function textOf(place, side) {
  if (place == null) return S.rv.description;
  const f = fileOf(place);
  if (!f) return null;
  return side === "old" ? f.oldText : f.newText;
}

const composersOf = (kind, match) => Array.from(S.comp.values()).filter((c) => c.kind === kind && match(c));

function andList(items) {
  return items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

function toggle(set, key) {
  if (set.has(key)) set.delete(key);
  else set.add(key);
}
