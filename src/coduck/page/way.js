// The way back, rules 192 to 199: the line under the app bar of an issue's and a review's page that leads to the view
// one of whose rows opened the thing in this tab, with N of M and the previous and the next of those rows. A view
// records its origin when one of its rows opens a thing; the click on the way back leaves a return that the view at
// that address takes once, to bring its row back. Both live in the tab's session storage alone.
// Takes S and esc from state.js and the requests and addresses from things.js. Offers record, opens, drawWay, taken
// and here.
import { S, esc } from "./state.js";
import { rows, view, href, idOf, watch, newest } from "./things.js";

export { record, opens, drawWay, taken, here };

const ORIGIN = "coduck.origin";
const RETURN = "coduck.return";
const KINDS = ["issue", "review"];
const SECTIONS = ["starred", "rest"];
const LISTING_MS = 250;

const ARROW = '<svg class="ic" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13 8H3.5M7.5 4L3.5 8l4 4"/></svg>';
const LEFT = '<svg class="ic" width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 4L6 8l4 4"/></svg>';
const RIGHT = '<svg class="ic" width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 4l4 4-4 4"/></svg>';

let shown = null;
// The return as this load found it: undefined until it is first asked for, then null once it is taken.
let back;
// The one wait for the page's listing of the reviews, while it has none.
let listing = null;

function kept(key) {
  try {
    return JSON.parse(sessionStorage.getItem(key));
  } catch {
    return null;
  }
}

// A value the storage refuses takes the one it held away, so that the thing shows its own place, not an older origin.
function keep(key, value) {
  try {
    if (value == null) sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    forget(key);
  }
}

function forget(key) {
  try {
    sessionStorage.removeItem(key);
  } catch {
    // A storage that is off holds nothing to take away.
  }
}

const text = (x) => typeof x === "string";
// Rule 6.4: an origin of a shape this version does not read is none, the feed's of an older version among them, each
// of which has feed set; a label that starts "The feed: " may be a project's board.
const valid = (o) => !!o && text(o.label) && text(o.href) && o.href.startsWith("/") && KINDS.includes(o.kind) && Array.isArray(o.rows) && o.rows.every(text) && (o.section === null || SECTIONS.includes(o.section)) && o.feed == null;

// Rule 193: the origin of the rows a view showed, kept for the tab until a row of a view opens a thing again.
function record(origin) {
  const o = {
    label: origin.label,
    href: origin.href || `${location.pathname}${location.search}`,
    kind: origin.kind,
    rows: [...new Set(origin.rows)],
    section: origin.section || null,
  };
  if (valid(o)) keep(ORIGIN, o);
}

// The thing whose page an address shows, a thread or a file of it too, or null.
function thingAt(address) {
  let url;
  try {
    url = new URL(address, location.href);
  } catch {
    return null;
  }
  if (url.origin !== location.origin) return null;
  const [, top, name] = url.pathname.split("/");
  const kind = { issues: "issue", reviews: "review" }[top];
  if (!kind || !name) return null;
  try {
    return { kind, name: decodeURIComponent(name) };
  } catch {
    return null;
  }
}

// What opens a thing is a link, or a row of data-href where app.js follows it, on a click with no text selected.
function opener(e, root) {
  const link = e.target.closest("a[href]");
  if (link) return root.contains(link) ? link : null;
  if (String(window.getSelection()) || e.target.closest("button, input, select, textarea, label")) return null;
  const row = e.target.closest("[data-href]");
  return row && root.contains(row) ? row : null;
}

// Rule 193: only a plain click opens the thing in this tab; one with a modifier key or the middle button opens it in
// another, and this tab keeps its origin. The capture phase runs before the browser follows the link and before the
// row's own handler moves the page.
function opens(root, describe) {
  const seen = (e) => {
    if (!e.target.closest || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    const el = opener(e, root);
    const thing = el && thingAt(el.getAttribute("href") || el.dataset.href);
    if (!thing) return;
    const origin = describe(el, thing);
    if (origin) record(origin);
  };
  root.addEventListener("click", seen, true);
}

// Rule 197: the return is the next load's alone, whatever page that is, and is taken once.
function arrived() {
  if (back === undefined) {
    back = kept(RETURN);
    keep(RETURN, null);
    if (back && !(text(back.path) && KINDS.includes(back.kind) && text(back.name))) back = null;
  }
}

function taken(path = location.pathname) {
  arrived();
  const got = back && back.path === path ? { path: back.path, kind: back.kind, name: back.name, section: SECTIONS.includes(back.section) ? back.section : null, label: text(back.label) ? back.label : null } : null;
  back = null;
  return got;
}

const here = () => shown;

// The reviews of the listing the page reads, as it loads and at each poll after a failure. A read of the way's own
// would run beside or ahead of those, and list.js tells nobody when one lands, so the way looks for it, once however
// often it is asked.
function reviews() {
  if (S.listing) return Promise.resolve(S.listing.reviews);
  if (!listing) {
    listing = new Promise((done) => {
      const looking = setInterval(() => {
        if (!S.listing) return;
        clearInterval(looking);
        listing = null;
        done();
      }, LISTING_MS);
    });
  }
  return listing.then(() => S.listing.reviews);
}

const rowsOf = (kind) => (kind === "review" ? reviews() : rows(kind));

// Rule 196: an issue's own place is its first project's board, else the inbox while it is in it, else Issues. Rule
// 6.3: a review's follows the first entry of the head's line of where it belongs.
async function ownPlace(kind, name) {
  if (kind === "issue") {
    const [issue, projects] = await Promise.all([view("issue", name), rows("project")]);
    const first = issue.projects[0];
    if (first) return { label: `${titleOf(projects, first)}: board`, href: href("project", first) };
    if (issue.state === "inbox") return { label: "The inbox", href: href("inbox", null, { issue: name }) };
    return { label: "Issues", href: href("issues") };
  }
  const [listed, projects, issues] = await Promise.all([reviews(), rows("project"), rows("issue")]);
  const entry = listed.find((r) => r.name === name);
  const first = entry && !entry.refused ? firstEntry(entry.partOf, projects, issues) : null;
  if (first && first.project) return { label: `${titleOf(projects, first.project)}: reviews`, href: href("project", first.project, { tab: "reviews" }) };
  if (first) return { label: `Issue ${idOf(first.issue)}: reviews`, href: href("issue", first.issue) };
  return { label: "Reviews", href: href("reviews") };
}

// Rules 4.7 and 4.11: the first of what names a review, an issue CoDuck reads before a project, an issue on exactly
// one board with that board's project; a name that leads nowhere or cannot be read is none.
function firstEntry(partOf, projects, issues) {
  const readable = (list, n) => list.some((x) => x.name === n && !x.unreadable);
  const issue = issues.find((x) => x.name === partOf.issues.find((n) => readable(issues, n)));
  if (issue) return { issue: issue.name, project: issue.projects.length === 1 ? issue.projects[0] : null };
  const project = partOf.projects.find((n) => readable(projects, n));
  return project ? { project } : null;
}

function titleOf(list, name) {
  const r = list.find((x) => x.name === name);
  return r && r.title ? r.title : name;
}

function lineHtml(kind, name, way, titles) {
  const lead = `<a class="ck-way-back" href="${esc(way.href)}" data-cd="back" title="Back to ${esc(way.label)}, at this ${kind}">${ARROW}<span class="ck-way-label">${esc(way.label)}</span></a>`;
  if (way.own) return lead;
  const at = way.rows.indexOf(name);
  const step = (i, hook, icon, words) => {
    if (i < 0 || i >= way.rows.length) return `<span class="ck-walk-b off" data-cd="${hook}" aria-disabled="true" aria-label="${words}">${icon}</span>`;
    const to = way.rows[i];
    const title = titles.has(to) ? titles.get(to) : to;
    return `<a class="ck-walk-b" href="${esc(href(kind, to))}" data-cd="${hook}" data-name="${esc(to)}" title="${esc(title)}" aria-label="${words}: ${esc(title)}">${icon}</a>`;
  };
  return `${lead}<span class="ck-walk" data-cd="walk" data-at="${at + 1}" data-of="${way.rows.length}">${step(at - 1, "walk-prev", LEFT, "The one before")}<span class="ck-walk-n"><b>${at + 1}</b> of ${way.rows.length}</span>${step(at + 1, "walk-next", RIGHT, "The next")}</span>`;
}

function line(kind, name) {
  let nav = document.getElementById("ck-way");
  if (!nav) {
    nav = document.createElement("nav");
    nav.id = "ck-way";
    nav.className = "ck-way";
    nav.setAttribute("aria-label", "The way back");
    document.getElementById("app").before(nav);
  }
  nav.dataset.cd = "way-back";
  nav.dataset.kind = kind;
  nav.dataset.name = name;
  return nav;
}

// Rule 192: the line of an issue's or a review's page, once its name is resolved and before the view first draws, so
// that its room stands from then on, empty until its words are known. Rule 195: nothing here changes the origin, so
// the walk, a link to another thing and a reload keep it.
async function drawWay(kind, name) {
  shown = { kind, name };
  // The return stays for the view of the page, as an issue's, rule 6.3, which takes it before it first draws.
  arrived();
  const nav = line(kind, name);
  const origin = kept(ORIGIN);
  // Rule 228: the label the back link shows goes with the return, so that a view of several lists, as Home, brings
  // the row back in the list it was opened from.
  let label = null;
  let section = null;
  const draw = (way, titles) => {
    label = way.label;
    section = way.own ? null : way.section;
    nav.innerHTML = lineHtml(kind, name, way, titles);
  };
  nav.onclick = (e) => {
    const b = e.target.closest("[data-cd=back]");
    if (!b || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    keep(RETURN, { path: new URL(b.href).pathname, kind, name, section, label });
  };
  // Rule 6.1: an origin whose rows do not hold the thing stays for the next page that is among them.
  if (valid(origin) && origin.kind === kind && origin.rows.includes(name)) {
    draw(origin, new Map());
    try {
      const list = await rowsOf(kind);
      draw(origin, new Map(list.map((r) => [r.name, r.title])));
    } catch {
      // The walk works with the names as its titles.
    }
    return;
  }
  // Rule 196: the own place follows the thing while its page is open, in the room the line has; a read that fails
  // keeps what is shown, and the next change the watch hears of reads again.
  const ask = newest(() => ownPlace(kind, name));
  let placed = "";
  const place = async () => {
    let own;
    try {
      own = await ask();
    } catch {
      return;
    }
    if (!own || `${own.label}\n${own.href}` === placed) return;
    placed = `${own.label}\n${own.href}`;
    draw({ ...own, own: true }, new Map());
  };
  // The line is no part of what a write waits for (drawn()), so the watch gets nothing of the reads it waits on.
  watch(() => {
    place();
  });
  place();
}
