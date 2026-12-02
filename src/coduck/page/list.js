import { CoDuck as R } from "./core.js";
import { esc, STATE, STATUSES, S, F, I, plural, baseRef, reviewUrl, apiUrl, cssEsc, fmtDate, getJson, readSeen, seenQuery, andList } from "./state.js";
import { projectChoicesHtml, renderChrome } from "./review.js";
import { updateFeed } from "./shell.js";
import { keysLine, step } from "./listbar.js";

export { choiceOf, loadListing, pollListing, stateHtml, statusHtml, reviewsMenuHtml, projectsInUse, projectLinkHtml, writeFilters, patchTitle, patchList, syncFilters, renderLists, renderList, setFilters, removeRepo, REVIEWS_KEYS, listKey };

const newCount = () => (S.listing ? S.listing.reviews.filter((r) => r.new.length).length : 0);
const badgeTitle = (n) => `${plural(n, "review")} ${n === 1 ? "has" : "have"} something new for you`;
function newBadgeHtml() {
  const n = newCount();
  return `<b class="ck-ib-n ck-new-n${n ? "" : " zero"}" data-cd="new-badge" data-count="${n}" title="${badgeTitle(n)}">${n}</b>`;
}
// The feed button holds the badge's place from the start, so that a listing arriving late fills it on any page.
function updateBadge() {
  if (!S.listing) return;
  const n = newCount();
  for (const slot of document.querySelectorAll("#appbar .badge-slot")) {
    const badge = slot.querySelector("[data-cd=new-badge]");
    if (!badge) {
      slot.innerHTML = newBadgeHtml();
      continue;
    }
    badge.dataset.count = String(n);
    badge.title = badgeTitle(n);
    badge.classList.toggle("zero", !n);
    badge.textContent = String(n);
  }
}

// What names a choice of a menu across a redraw, so that the keyboard's focus stays on it.
function choiceOf(el) {
  if (el.matches("a[href]")) return `[href="${cssEsc(el.getAttribute("href"))}"]`;
  if (el.matches("[data-cd=project-choice]")) return `[data-project="${cssEsc(el.dataset.project)}"]`;
  return el.matches("[data-cd=project-none]") ? "[data-cd=project-none]" : null;
}

function updateMenus() {
  updateFeed();
  const menu = S.menu === "project" ? document.querySelector("#chrome .pm-choices") : null;
  if (!menu) return;
  const html = projectChoicesHtml(S.rv.review.project || "");
  if (html === S.menuChoices) return;
  const same = menu.contains(document.activeElement) ? choiceOf(document.activeElement) : null;
  menu.innerHTML = html;
  S.menuChoices = html;
  const again = same && menu.querySelector(same);
  if (again) again.focus();
}

// The digest is read before the listing, so a change landing between the two shows on the next poll.
// One listing read runs at a time; a caller that changed something asks for a fresh read, which starts once the
// read in flight is done, since that one may have been answered before the change.
// Only a read that the reviewer's own action asked for may redraw the list's rows, so that nothing else moves
// them under the reviewer.
let listingRead = null;
let readsStarted = 0;
function loadListing(fresh, own) {
  if (listingRead && !fresh) return listingRead;
  const after = listingRead ? listingRead.catch(() => {}) : Promise.resolve();
  const mine = after.then(() => readListing(own)).finally(() => {
    if (listingRead === mine) listingRead = null;
  });
  listingRead = mine;
  return mine;
}

async function readListing(own) {
  readsStarted += 1;
  const started = readsStarted;
  const now = await getJson("/api/version");
  S.listing = await getJson("/api/reviews");
  S.listVersion = now.version;
  S.listNotice = null;
  if (S.removal && started > S.removal.after) S.removal = null;
  news.clear();
  newsRead += 1;
  updateMenus();
  updateBadge();
  if (!S.repo) {
    syncFilters();
    if (own || !S.drawn) renderLists();
    else if (document.hidden) patchTitle();
    else patchList();
  }
}

// Waiting times and idle marks age with no change to the listing, so the list is patched at least once a minute
// and an open menu at every poll.
async function pollListing() {
  if (S.listPolling || (document.hidden && S.repo)) return;
  S.listPolling = true;
  try {
    const now = await getJson("/api/version");
    // A removal waits for a read that started after it, which an unchanged digest would never start.
    const removed = !!S.removal && S.removal.after !== Infinity;
    if (!S.listing || now.version !== S.listVersion || removed) await loadListing(false, removed);
    else {
      updateMenus();
      if (!S.repo && Date.now() - S.listPatched > 60000) {
        if (document.hidden) patchTitle();
        else patchList();
      }
    }
  } catch {
    // The next poll tries again.
  } finally {
    S.listPolling = false;
  }
}

function stateHtml(state) {
  return `<span class="state ${esc(state)}">${STATE[state] || esc(state)}</span>`;
}

function statusHtml(status) {
  const [label, title] = STATUSES[status] || [status, ""];
  return `<span class="state ${esc(status)}" data-cd="status" data-status="${esc(status)}" title="${title}">${status === "needs-input" ? "" : I.check}${esc(label)}</span>`;
}

// The open and the ready reviews in the groups and the order of the list page, rule 57.
function reviewsMenuHtml() {
  const all = '<a class="rv-all" href="/" data-act="follow-menu" data-cd="menu-all">All reviews</a>';
  if (!S.listing) return `<p class="rv-note" data-cd="menu-loading">Loading the reviews</p>${all}`;
  const found = sections(S.listing.reviews);
  const group = (sec, title) => {
    const rows = found[sec];
    const body = rows.length ? itemsHtml(groupsOf(rows), menuProjectHtml, menuRowHtml) : `<p class="rv-note" data-cd="menu-empty">${NONE[sec]}</p>`;
    return `<section class="rv-group" data-cd="menu-group" data-group="${sec}"><h2 class="rv-gh" data-cd="menu-heading">${title}<span class="cnt" data-cd="menu-count">${rows.length}</span></h2>${body}</section>`;
  };
  return group("open", "Open") + group("ready", "Ready") + all;
}

function menuProjectHtml(item) {
  return `<div class="rv-project" data-cd="menu-project-group" data-project="${esc(item.project)}"><h3 class="rv-ph" data-cd="menu-project-heading">${esc(item.project)}</h3>${item.rows.map(menuRowHtml).join("")}</div>`;
}

function menuRowHtml(r) {
  const name = `${r.repo}/${r.number}`;
  const mark = r.new.length ? `<span class="wait" data-cd="new-mark" data-reason="${esc(r.new[0])}" title="${esc(newTitle(r))}">${I.clock}<span class="wait-t">${esc(newText(r))}</span></span>` : "";
  const chip = r.status === "approved" ? statusHtml(r.status) : "";
  const inner = `${mark}${chip}<span class="rv-t" data-cd="menu-title" title="${esc(r.title)}">${esc(r.title)}</span><span class="rv-where" data-cd="menu-where" title="${esc(name)}">${esc(name)}</span>`;
  const attrs = `class="rv-row" data-cd="menu-row" data-review="${esc(name)}"`;
  if (r.repo === S.repo && r.number === S.number) return `<span ${attrs} aria-current="page">${inner}</span>`;
  return `<a ${attrs} href="${reviewUrl(r.repo, r.number)}" data-act="follow-menu">${inner}</a>`;
}

const projectsInUse = () => [...new Set((S.listing ? S.listing.reviews : []).map((r) => r.project).filter(Boolean))].sort();
const projectLinkHtml = (name) => `<a class="pchip" href="/?project=${encodeURIComponent(name)}" data-cd="project-link" title="Every review of ${esc(name)}, across repos">${I.project}${esc(name)}</a>`;

const WINDOWS = [["14", "14 days"], ["30", "30 days"], ["90", "90 days"], ["all", "All"]];
const MINUTE = 60000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;
const IDLE_AFTER = 7 * DAY;
// What is new for the reviewer, rule 51: the words a row shows for its first reason, and the words of its tooltip.
const REASONS = {
  unreviewed: ["Not reviewed yet", "you have not written in it yet"],
  messages: ["New messages", "the author wrote a message, started a thread or reopened one"],
  commits: ["New commits", "the branch has commits since your last write"],
  updated: ["New description or base", "the author changed the description or the base"],
  ready: ["Said ready", "the author gave the ready signal"],
  drafts: ["Your drafts", "you have drafts to post"],
};
const reasonWords = (reason, which) => (REASONS[reason] || [reason, reason])[which];
const newTitle = (r) => `New for you since ${fmtDate(r.newSince)}: ${r.new.map((x) => reasonWords(x, 1)).join("; ")}`;
const newText = (r) => `${reasonWords(r.new[0], 0)}, ${span(ago(r.newSince))}`;
const NONE = { open: "No review is open.", ready: "No review is ready." };
const ago = (iso) => Date.now() - new Date(iso).getTime();
function span(ms) {
  const t = Math.max(0, ms);
  if (t < HOUR) return `${Math.max(1, Math.floor(t / MINUTE))}m`;
  if (t < DAY) return `${Math.floor(t / HOUR)}h`;
  return `${Math.floor(t / DAY)}d`;
}

function readFilters() {
  const p = new URLSearchParams(location.search);
  F.q = p.get("q") || "";
  F.repo = p.get("repo") || "";
  F.project = p.get("project") || "";
  F.done = WINDOWS.some((w) => w[0] === p.get("done")) ? p.get("done") : "14";
}

function writeFilters() {
  const p = new URLSearchParams();
  if (F.q) p.set("q", F.q);
  if (F.repo) p.set("repo", F.repo);
  if (F.project) p.set("project", F.project);
  if (F.done !== "14") p.set("done", F.done);
  const query = p.toString();
  history.replaceState(null, "", query ? `/?${query}` : "/");
}

const words = () => F.q.toLowerCase().split(/\s+/).filter(Boolean);

function matches(r) {
  if ((F.repo && r.repo !== F.repo) || (F.project && r.project !== F.project)) return false;
  const hay = [r.title, `#${r.number}`, r.author, r.branch, r.repo, r.project || ""].join("\n").toLowerCase();
  return words().every((w) => hay.includes(w));
}

function sections(list) {
  const reach = words().length || F.done === "all" ? Infinity : Number(F.done) * DAY;
  const at = (iso) => new Date(iso).getTime();
  const latest = (a, b) => at(b.activity) - at(a.activity);
  return {
    open: list.filter((r) => r.state === "open" && r.status !== "ready").sort(latest),
    ready: list.filter((r) => r.state === "open" && r.status === "ready").sort(latest),
    done: list.filter((r) => r.state !== "open" && ago(r.finished) <= reach).sort((a, b) => at(b.finished) - at(a.finished)),
  };
}

// Rule 60: two or more reviews of one project in a section's rows stand together where the first of them stands,
// in the rows' order; a project with one review there, and a review without one, stays a row. An item of two or
// more rows is a group.
function groupsOf(rows) {
  const items = [];
  const ofProject = new Map();
  for (const r of rows) {
    const item = r.project && ofProject.get(r.project);
    if (item) item.rows.push(r);
    else {
      const made = { project: r.project, rows: [r] };
      if (r.project) ofProject.set(r.project, made);
      items.push(made);
    }
  }
  return items;
}

// The project's own view draws no groups, since every row there is of the project it names.
const listItems = (rows) => (F.project ? rows.map((r) => ({ project: r.project, rows: [r] })) : groupsOf(rows));
const itemsHtml = (items, groupHtml, rowHtml) => items.map((item) => (item.rows.length > 1 ? groupHtml(item) : rowHtml(item.rows[0]))).join("");

const news = new Map();
const lastNews = new Map();
const currentNews = new Map();
let newsRead = 0;
let asking = [];
function unreadOf(r) {
  const pair = readSeen(r.id);
  if (pair && pair.version === r.version && pair.head === r.head) {
    lastNews.delete(r.id);
    currentNews.delete(r.id);
    return 0;
  }
  const key = `${r.id} ${r.version} ${r.head} ${pair ? `${pair.version} ${pair.head}` : "never"}`;
  currentNews.set(r.id, key);
  if (!news.has(key)) {
    news.set(key, null);
    asking.push([key, r.id, `${apiUrl(r.repo, r.number)}/news?${seenQuery(pair)}`]);
  }
  if (news.get(key) == null) return lastNews.get(r.id) || 0;
  lastNews.set(r.id, news.get(key));
  return news.get(key);
}

function askNews() {
  const batch = asking;
  const read = newsRead;
  asking = [];
  for (const [key, id, url] of batch) {
    const keep = (count) => {
      if (read !== newsRead) return false;
      news.set(key, count);
      if (currentNews.get(id) !== key) return false;
      const changed = (lastNews.get(id) || 0) !== count;
      lastNews.set(id, count);
      return changed;
    };
    getJson(url).then(
      (n) => keep(n.commits + n.actions) && patchListSoon(),
      (err) => {
        // Only a review in a format this version does not read refuses news until the listing changes; other failures can pass.
        if (err.status === 409) keep(0) && patchListSoon();
        else if (read === newsRead) news.delete(key);
      },
    );
  }
}

let listFrame = 0;
function patchListSoon() {
  listFrame =
    listFrame ||
    requestAnimationFrame(() => {
      listFrame = 0;
      patchList();
    });
}

function listRowHtml(r, grouped) {
  const meta = [`<button type="button" class="rchip" data-act="filter-repo" data-val="${esc(r.repo)}" title="Show only ${esc(r.repo)}">${esc(r.repo)}</button>`];
  meta.push(`<span class="r-by" data-cd="author" title="Opened by ${esc(r.author)}">${I.bot}${esc(r.author)}</span>`);
  if (r.project && !grouped) meta.push(projectLinkHtml(r.project));
  meta.push(`<code class="ref">${esc(r.branch)}</code><span>into</span>${baseRef(r.base)}`);
  if (r.openThreads) meta.push(`<span class="chip chip-th">${I.comment}${plural(r.openThreads, "open thread")}</span>`);
  if (r.drafts) meta.push(`<span class="chip chip-draft" title="Drafts you have not posted">${plural(r.drafts, "draft")}</span>`);
  const left = r.state === "open" ? "Your edits, waiting for the agent to take them in" : "Your edits that were pending when the review finished, never taken in";
  if (r.pendingEdits) meta.push(`<span class="chip chip-edit" title="${left}">${I.pencil}${plural(r.pendingEdits, "pending edit")}</span>`);
  if (isIdle(r)) meta.push(IDLE_MARK);
  const mark = r.state === "open" ? `<span class="wait" data-cd="new-mark" hidden>${I.clock}<span class="wait-t"></span></span>` : "";
  const href = reviewUrl(r.repo, r.number);
  const state = r.state === "open" ? statusHtml(r.status) : stateHtml(r.state);
  return `<div class="cd-row" data-cd="row" data-review="${esc(r.repo)}/${r.number}" data-href="${href}"><span class="udot"></span><div class="r-top">${state}<a class="r-t" href="${href}">${esc(r.title)}</a><span class="r-num">#${r.number}</span></div><div class="r-side">${mark}<span class="when"></span></div><div class="r-meta">${meta.join("")}</div>${rowNoteHtml(r)}</div>`;
}

// The first line of the note added or changed last, rule 56, without the marks that would make it a heading, a
// list item or a quote, read with the whole note's link definitions and links into the row's own review.
function rowNoteHtml(r) {
  const newest = r.newestNote;
  if (!newest) return "";
  const line = (newest.text.split("\n").find((l) => l.trim()) || "").replace(/^\s*(?:#{1,6}|[-*+]|\d{1,9}[.)]|>)\s+/, "");
  const more = r.noteCount > 1 ? `<span class="dot"></span><span class="r-more">${plural(r.noteCount - 1, "more note")}</span>` : "";
  return `<div class="r-notes" data-cd="row-note" title="The newest note of the review">${I.note}<span class="r-nt">${R.renderInline(newest.text, line, { repo: r.repo, number: r.number })}</span>${more}</div>`;
}

const isIdle = (r) => r.state === "open" && ago(r.activity) > IDLE_AFTER;
const IDLE_MARK = `<span class="lbl lbl-idle" data-cd="idle">${I.idle}<span class="idle-t"></span></span>`;

// A row stays where it was drawn, under the reviewer's hand; only what does not move it follows the newest
// listing.
function patchRow(el, r) {
  const sec = el.closest("[data-cd=section]").dataset.section;
  const newMark = el.querySelector("[data-cd=new-mark]");
  if (newMark) newMark.hidden = !r.new.length;
  if (newMark && r.new.length) {
    newMark.dataset.reason = r.new[0];
    newMark.title = newTitle(r);
    newMark.querySelector(".wait-t").textContent = newText(r);
  }
  const when = el.querySelector(".when");
  if (when && sec !== "done") {
    when.title = `Latest activity ${fmtDate(r.activity)}`;
    when.textContent = `updated ${R.relTime(r.activity)}`;
  } else if (when && r.finished) {
    when.title = fmtDate(r.finished);
    when.textContent = `${r.state} ${R.relTime(r.finished)}`;
  }
  let idle = el.querySelector("[data-cd=idle]");
  if (idle && !isIdle(r)) idle.remove();
  if (!idle && isIdle(r)) {
    el.querySelector(".r-meta").insertAdjacentHTML("beforeend", IDLE_MARK);
    idle = el.querySelector("[data-cd=idle]");
  }
  if (isIdle(r)) {
    idle.title = `No activity since ${fmtDate(r.activity)}`;
    idle.querySelector(".idle-t").textContent = `idle ${span(ago(r.activity))}`;
  }
  const fresh = unreadOf(r);
  let mark = el.querySelector("[data-cd=unread]");
  el.classList.toggle("unread", !!fresh);
  if (!fresh && mark) mark.remove();
  if (fresh && !mark) {
    mark = document.createElement("span");
    mark.className = "newc";
    mark.dataset.cd = "unread";
    mark.title = "New since you last looked";
    el.querySelector(".r-side").append(mark);
  }
  if (fresh) mark.textContent = `${fresh} new`;
}

// The bar offers Show only when Show would draw something other than what the rows show, texts patched in place
// aside.
function rowsKey() {
  if (!S.listing) return null;
  const found = sections(S.listing.reviews.filter(matches));
  const drawn = (r) => [r.repo, r.number, r.title, r.author, r.branch, r.base, r.project, r.openThreads, r.drafts, r.pendingEdits, r.state, r.status, r.noteCount, r.newestNote];
  const rows = Object.entries(found).map(([sec, list]) => [sec, listItems(list).map((item) => item.rows.map(drawn))]);
  return JSON.stringify([rows, S.listing.repos, projectViewHtml()]);
}

function patchTitle() {
  updateBadge();
  if (!document.getElementById("lists")) return;
  const n = newCount();
  document.title = `${n ? `(${n}) ` : ""}Reviews: CoDuck`;
}

function patchList() {
  const el = document.getElementById("lists");
  if (!el) return;
  S.listPatched = Date.now();
  patchTitle();
  const byKey = new Map((S.listing ? S.listing.reviews : []).map((r) => [`${r.repo}/${r.number}`, r]));
  const drawnByKey = new Map((S.drawn ? S.drawn.reviews : []).map((r) => [`${r.repo}/${r.number}`, r]));
  const entry = (row) => byKey.get(row.dataset.review) || drawnByKey.get(row.dataset.review);
  for (const row of el.querySelectorAll("[data-cd=row]")) {
    const r = entry(row);
    if (r) patchRow(row, r);
  }
  for (const group of el.querySelectorAll("[data-cd=project-group]")) {
    const n = Array.from(group.querySelectorAll("[data-cd=row]"), entry).filter((r) => r && r.new.length).length;
    const mark = group.querySelector("[data-cd=group-new]");
    mark.hidden = !n;
    mark.title = badgeTitle(n);
    mark.querySelector(".wait-t").textContent = `${n} new for you`;
  }
  const bar = document.querySelector("[data-cd=list-changed]");
  if (bar) bar.hidden = !S.drawn || rowsKey() === S.drawnKey;
  askNews();
}

function listGroupHtml(item) {
  const heading = `<div class="lgroup-h" data-cd="group-heading">${projectLinkHtml(item.project)}<span class="muted" data-cd="group-count">${plural(item.rows.length, "review")}</span><span class="wait" data-cd="group-new" hidden>${I.clock}<span class="wait-t"></span></span></div>`;
  return `<div class="lgroup" data-cd="project-group" data-project="${esc(item.project)}">${heading}${item.rows.map((r) => listRowHtml(r, true)).join("")}</div>`;
}

function sectionHtml(sec, title, hint, rows, empty, tools) {
  const body = rows.length ? itemsHtml(listItems(rows), listGroupHtml, listRowHtml) : `<p class="lsec-empty">${empty}</p>`;
  return `<section class="lsec" data-cd="section" data-section="${sec}"><h2 class="lsec-h">${title}<span class="muted">${plural(rows.length, "review")}</span><span class="lsec-hint">${hint}</span><span class="grow"></span>${tools || ""}</h2>${body}</section>`;
}

function windowHtml() {
  if (words().length) return '<span class="lsec-note">The text filter searches finished reviews of any age</span>';
  return `<div class="seg" role="group" data-cd="done-window" title="How far back finished reviews go">${WINDOWS.map(([v, label]) => `<button type="button" class="${F.done === v ? "on" : ""}" data-act="done-window" data-window="${v}">${label}</button>`).join("")}</div>`;
}

function projectViewHtml() {
  if (!F.project) return "";
  const mine = S.listing.reviews.filter((r) => r.project === F.project);
  const open = mine.filter((r) => r.state === "open").length;
  const repos = [...new Set(mine.map((r) => r.repo))].sort();
  const where = repos.length ? `, in ${andList(repos)}` : "";
  return `<div class="pview"><span class="pview-ic">${I.project}</span><div class="pview-t"><b>${esc(F.project)}</b><span class="muted" data-cd="project-summary">${plural(mine.length, "review")}, ${open} open${esc(where)}</span></div><span class="grow"></span><button type="button" class="btn sm" data-act="all-projects">All projects</button></div>`;
}

function missingHtml() {
  return S.listing.repos
    .filter((repo) => repo.missing)
    .map((repo) => `<div class="notice missing" data-cd="missing-repo" data-repo="${esc(repo.name)}"><span>The repo <b>${esc(repo.name)}</b> is not at its registered path any more.</span><span class="grow"></span><button type="button" class="btn sm" data-act="remove-repo" data-cd="remove-repo" data-repo="${esc(repo.name)}" title="Take the repo off the list"${S.removal ? " disabled" : ""}>Remove</button></div>`)
    .join("");
}

function refusedHtml() {
  return S.listing.repos
    .filter((repo) => repo.refused)
    .map((repo) => `<div class="notice missing" data-cd="refused-repo" data-repo="${esc(repo.name)}"><span>The reviews of <b>${esc(repo.name)}</b> cannot be read: ${esc(repo.refused)}.</span></div>`)
    .join("");
}

function filtersHtml() {
  return `<div class="filters"><label class="search">${I.search}<input type="search" data-cd="filter-text" placeholder="Filter by title, number, author, branch, repo or project" autocomplete="off" spellcheck="false"></label><select class="pick" data-cd="filter-repo" title="Repo"></select><select class="pick" data-cd="filter-project" title="Project"></select><button type="button" class="link" data-act="clear-filters" hidden>Clear filters</button></div>`;
}

// The address can name a value nothing uses any more, which stays a choice so that the select can show it.
function syncFilters() {
  const text = document.querySelector("[data-cd=filter-text]");
  if (!text) return;
  if (text.value !== F.q) text.value = F.q;
  const fill = (hook, label, values, chosen) => {
    const el = document.querySelector(`[data-cd=${hook}]`);
    if (el === document.activeElement) return;
    const html = [`<option value="">${label}</option>`, ...[...new Set([...values, ...(chosen ? [chosen] : [])])].sort().map((v) => `<option value="${esc(v)}">${esc(v)}</option>`)].join("");
    if (el.dataset.options !== html) {
      el.innerHTML = html;
      el.dataset.options = html;
    }
    el.value = chosen;
  };
  fill("filter-repo", "All repos", S.listing ? S.listing.repos.filter((repo) => !repo.missing).map((repo) => repo.name) : [], F.repo);
  fill("filter-project", "All projects", projectsInUse(), F.project);
  document.querySelector("[data-act=clear-filters]").hidden = !(F.q || F.repo || F.project);
}

// Only the reviewer's own actions and the first listing draw the rows.
function renderLists() {
  const el = document.getElementById("lists");
  if (!el) return;
  drawLists(el);
  patchList();
}

function drawLists(el) {
  S.drawn = S.listing;
  S.drawnKey = rowsKey();
  const action = S.actionNotice ? `<p class="notice fail action-notice"><span>${esc(S.actionNotice)}</span><span class="grow"></span><button type="button" class="btn sm" data-act="dismiss-notice" data-cd="dismiss-notice">Dismiss</button></p>` : "";
  const notice = (S.listNotice ? `<p class="notice fail">${esc(S.listNotice)}</p>` : "") + action;
  if (!S.listing) {
    el.innerHTML = notice;
    return;
  }
  if (!S.listing.repos.length) {
    el.innerHTML = `${notice}<p class="notice">No repos are registered. <code>coduck open</code> in a worktree opens a review and registers its repo.</p>`;
    return;
  }
  const found = sections(S.listing.reviews.filter(matches));
  const narrowed = words().length || F.repo || F.project ? "Nothing here matches the filters." : null;
  const label = WINDOWS.find((w) => w[0] === F.done)[1].toLowerCase();
  const anyAge = words().length || F.done === "all";
  el.innerHTML =
    notice +
    missingHtml() +
    refusedHtml() +
    projectViewHtml() +
    sectionHtml("open", "Open", "needs input or approved, latest activity first", found.open, narrowed || NONE.open) +
    sectionHtml("ready", "Ready", "nothing more in flight, latest activity first", found.ready, narrowed || NONE.ready) +
    sectionHtml("done", "Done", anyAge ? "any age, latest first" : `last ${label}, latest first`, found.done, narrowed || (anyAge ? "Nothing is done yet." : `Nothing was done in the last ${label}.`), windowHtml());
  const at = cursor && el.querySelector(`[data-cd=row][data-review="${cssEsc(cursor)}"]`);
  if (at) at.setAttribute("aria-current", "true");
}

// The keys of the list: j and k move a cursor over the rows shown, Enter opens the row under it, and / goes to the
// filter.
const REVIEWS_KEYS = { title: "Reviews", rows: [["j k", "move"], ["Enter", "open the review"], ["/", "filter"]] };
let cursor = null;
function listKey(e) {
  if (e.key === "/") {
    const field = document.querySelector("[data-cd=filter-text]");
    if (field) field.focus();
    return !!field;
  }
  const rows = Array.from(document.querySelectorAll("#lists [data-cd=row]")).filter((r) => r.getClientRects().length);
  if (e.key === "j" || e.key === "k") {
    const at = step(rows, e.key === "j" ? 1 : -1);
    cursor = at ? at.dataset.review : null;
    return !!at;
  }
  if (e.key !== "Enter" || (document.activeElement && document.activeElement.closest("a, button"))) return false;
  const at = rows.find((r) => r.getAttribute("aria-current") === "true");
  if (at) location.href = at.dataset.href;
  return !!at;
}

function renderList() {
  readFilters();
  const bar = '<div class="notice list-changed" data-cd="list-changed" hidden><span>The list changed.</span><span class="grow"></span><button type="button" class="btn sm" data-act="list-show" data-cd="list-show">Show</button></div>';
  const keys = keysLine([["j k", "move"], ["Enter", "opens the review"], ["/", "filter"]]);
  document.getElementById("app").innerHTML = `<div id="chrome"></div><main id="body" class="body"><div class="ov"><div class="list">${filtersHtml()}${keys}${bar}<div id="lists" tabindex="-1"></div></div></div></main>`;
  renderChrome();
  syncFilters();
  renderLists();
}

function setFilters(changes) {
  Object.assign(F, changes);
  writeFilters();
  syncFilters();
  renderLists();
}

async function removeRepo(name) {
  if (S.removal) return;
  S.removal = { name, after: Infinity };
  S.actionNotice = null;
  renderLists();
  try {
    await getJson(`/api/repos/${encodeURIComponent(name)}`, { method: "DELETE", headers: { "X-Coduck": "1" } });
  } catch (err) {
    S.removal = null;
    S.actionNotice = `Could not remove ${name}: ${err.message}`;
    renderLists();
    return;
  }
  S.removal.after = readsStarted;
  loadListing(true, true).catch(() => {});
}
