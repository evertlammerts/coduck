// The Reviews list at /, rule 125: the search field and the list bar with Product, Project and Labels and Pin this
// view, then Open, Ready and Done, where the reviews whose first project is one stand together under it; and the
// reviews of the feed, the count of what is new on the feed button, and the keys of the list.
// Takes CoDuck from core.js, the state, the icons and the requests of the review page from state.js, the feed and the
// search from shell.js, the list pattern from listbar.js, the rows of the state repository, the listing it shares and
// its watch from things.js, and the pieces from ui.js. Offers choiceOf, loadListing, pollListing, reviewsMenuHtml, patchTitle, patchList, renderList,
// setWindow, REVIEWS_KEYS and listKey.
import { CoDuck as R } from "./core.js";
import { esc, S, I, plural, baseRef, reviewUrl, apiUrl, cssEsc, fmtDate, getJson, readSeen, seenQuery } from "./state.js";
import { updateFeed, searchAgain } from "./shell.js";
import { keysLine, step, listSearch, listBar, readParams, queryOf, writeParams, pinnedViews, viewPin, viewPinClicked, passes, counts, NO_PRODUCT, productKey, productChoices } from "./listbar.js";
import { rows, listed, watch, idOf } from "./things.js";
import { IC, pill, chip, num, help, keepPlace, matchesWords, on, listen } from "./ui.js";

export { choiceOf, loadListing, pollListing, reviewsMenuHtml, patchTitle, patchList, renderList, setWindow, REVIEWS_KEYS, listKey };

const newCount = () => (S.listing ? S.listing.reviews.filter((r) => !r.refused && r.new.length).length : 0);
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
  return el.matches("a[href]") ? `[href="${cssEsc(el.getAttribute("href"))}"]` : null;
}

// The digest is read before the listing, so a change landing between the two shows on the next poll.
// One listing read runs at a time; a caller that changed something asks for a fresh read, which starts once the
// read in flight is done, since that one may have been answered before the change.
let listingRead = null;
function loadListing(fresh) {
  if (listingRead && !fresh) return listingRead;
  const after = listingRead ? listingRead.catch(() => {}) : Promise.resolve();
  const mine = after.then(() => readListing()).finally(() => {
    if (listingRead === mine) listingRead = null;
  });
  listingRead = mine;
  return mine;
}

async function readListing() {
  const now = await getJson("/api/version");
  S.listing = await getJson("/api/reviews");
  S.listVersion = now.version;
  listed(S.listing, now.version);
  S.listNotice = null;
  news.clear();
  newsRead += 1;
  updateFeed();
  searchAgain();
  updateBadge();
  if (!S.name) renderLists();
}

// Waiting times and idle marks age with no change to the listing, so the feed is drawn again at every poll and the
// list patched at least once a minute.
async function pollListing() {
  if (S.listPolling || (document.hidden && S.name)) return;
  S.listPolling = true;
  try {
    const now = await getJson("/api/version");
    if (!S.listing || now.version !== S.listVersion) await loadListing();
    else {
      // The ages in the feed move with the clock, also while the listing stays the same.
      updateFeed();
      if (!S.name && Date.now() - S.listPatched > 60000) {
        if (document.hidden) patchTitle();
        else patchList();
      }
    }
  } catch (err) {
    // The next poll tries again; the list says so while it has never read the listing.
    if (!S.listing && !S.name) {
      S.listNotice = err.message;
      renderLists();
    }
  } finally {
    S.listPolling = false;
  }
}

// The open and the ready reviews in the groups and the order of the list page, rule 57.
function reviewsMenuHtml() {
  const all = '<a class="rv-all" href="/" data-act="follow-menu" data-cd="menu-all">All reviews</a>';
  if (!S.listing) return `<p class="rv-note" data-cd="menu-loading">Loading the reviews</p>${all}`;
  const found = sections(readable());
  const group = (sec, title) => {
    const list = found[sec];
    const body = list.length ? itemsHtml(groupsOf(list, true), menuGroupHtml, menuRowHtml) : `<p class="rv-note" data-cd="menu-empty">${NONE[sec]}</p>`;
    return `<section class="rv-group" data-cd="menu-group" data-group="${sec}"><h2 class="rv-gh" data-cd="menu-heading">${title}<span class="cnt" data-cd="menu-count">${list.length}</span></h2>${body}</section>`;
  };
  return group("open", "Open") + group("ready", "Ready") + all;
}

// Rule 151e: a group of the feed is of a project, or of a product for the reviews in no project.
function menuGroupHtml(item) {
  const [what, value, heading] = item.project ? ["project", item.project, item.project] : ["product", item.product.name, item.product.title];
  return `<div class="rv-project" data-cd="menu-project-group" data-${what}="${esc(value)}"><h3 class="rv-ph" data-cd="menu-project-heading">${esc(heading)}</h3>${item.rows.map(menuRowHtml).join("")}</div>`;
}

function menuRowHtml(r) {
  const mark = r.new.length ? `<span class="wait" data-cd="new-mark" data-reason="${esc(r.new[0])}" title="${esc(newTitle(r))}">${I.clock}<span class="wait-t">${esc(newText(r))}</span></span>` : "";
  const state = r.status === "approved" ? pill.review(r.state, r.status) : "";
  const inner = `${mark}${state}<span class="rv-t" data-cd="menu-title" title="${esc(r.title)}">${esc(r.title)}</span><span class="rv-where" data-cd="menu-where" title="${esc(r.name)}">${esc(idOf(r.name))}</span>`;
  const attrs = `class="rv-row" data-cd="menu-row" data-review="${esc(r.name)}" data-name="${esc(r.name)}"`;
  if (r.name === S.name) return `<span ${attrs} aria-current="page">${inner}</span>`;
  return `<a ${attrs} href="${reviewUrl(r.name)}" data-act="follow-menu">${inner}</a>`;
}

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

// The filters, as the address holds them: the words, a product, a project or none for the reviews nothing names,
// labels a review must each hold, and how far back the finished ones go.
const DEFAULTS = { q: "", product: "", project: "", label: [], done: "14" };
const NO_ONE = "none";
const PLACEHOLDER = "Filter by title, id, author, branch, product or project";
let f = null;
// The titles and labels of what the rows name, as main holds them.
let things = { products: [], projects: new Map(), issues: new Map() };
// The pinned views, as pinnedViews answers them; a read that failed keeps those read before.
let pinned = { views: [], problem: null };

const readable = () => (S.listing ? S.listing.reviews.filter((r) => !r.refused) : []);
const titleOf = (project) => (things.projects.has(project) ? things.projects.get(project).title : project);
const named = (r) => r.partOf.issues.length + r.projects.length > 0;
const TESTS = {
  product: (r, x) => !x.product || productKey(r) === x.product,
  project: (r, x) => !x.project || (x.project === NO_ONE ? !named(r) : r.projects.includes(x.project)),
  label: (r, x) => x.label.every((l) => r.labels.includes(l)),
  q: (r, x) => matchesWords([r.title, idOf(r.name), r.author, r.branch, r.product && r.product.title ? r.product.title : "", ...r.projects.map(titleOf)].join("\n"), x.q),
};

function sections(list) {
  const reach = f && (f.q.trim() || f.done === "all") ? Infinity : Number(f ? f.done : "14") * DAY;
  const at = (iso) => new Date(iso).getTime();
  const latest = (a, b) => at(b.activity) - at(a.activity);
  return {
    open: list.filter((r) => r.state === "open" && r.status !== "ready").sort(latest),
    ready: list.filter((r) => r.state === "open" && r.status === "ready").sort(latest),
    done: list.filter((r) => r.state !== "open" && ago(r.finished) <= reach).sort((a, b) => at(b.finished) - at(a.finished)),
  };
}

// Rule 60: two or more reviews of a section's rows whose first project, by the order of names, is one stand together
// where the first of them stands, in the rows' order; a project with one review there, and a review without one,
// stays a row. An item of two or more rows is a group. byProduct, for the feed, rule 151e: the reviews in no project
// stand together by their product in the same way, by the product the Product filter counts them under, so that one
// whose product is gone stays a row.
function groupsOf(list, byProduct) {
  const items = [];
  const of = new Map();
  for (const r of list) {
    const project = r.projects[0] || null;
    const product = !project && byProduct && productKey(r) !== NO_PRODUCT ? r.product : null;
    const key = project ? `project ${project}` : product ? `product ${product.name}` : null;
    const item = key && of.get(key);
    if (item) item.rows.push(r);
    else {
      const made = { project, product, rows: [r] };
      if (key) of.set(key, made);
      items.push(made);
    }
  }
  return items;
}

// The view of one project draws no groups, since every row there is of the project it names.
const listItems = (list) => (f.project && f.project !== NO_ONE ? list.map((r) => ({ project: null, rows: [r] })) : groupsOf(list));
const itemsHtml = (items, groupHtml, rowHtml) => items.map((item) => (item.rows.length > 1 ? groupHtml(item) : rowHtml(item.rows[0]))).join("");

const news = new Map();
const lastNews = new Map();
const currentNews = new Map();
let newsRead = 0;
let asking = [];
function unreadOf(r) {
  const pair = readSeen(r.opening);
  if (pair && pair.version === r.version && pair.head === r.head) {
    lastNews.delete(r.opening);
    currentNews.delete(r.opening);
    return 0;
  }
  const key = `${r.opening} ${r.version} ${r.head} ${pair ? `${pair.version} ${pair.head}` : "never"}`;
  currentNews.set(r.opening, key);
  if (!news.has(key)) {
    news.set(key, null);
    asking.push([key, r.opening, `${apiUrl(r.name)}/news?${seenQuery(pair)}`]);
  }
  if (news.get(key) == null) return lastNews.get(r.opening) || 0;
  lastNews.set(r.opening, news.get(key));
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

// The labels a review's product offers, for the ones it does not, which a row marks as on the head.
const offeredOf = (r) => {
  const p = r.product && things.products.find((x) => x.name === r.product.name);
  return p ? p.labels || [] : [];
};

// A review's row: its state, title and id; its product, author, the first two of its projects but the one of the
// group it stands in and how many more, the branch into its base, what waits on it and its labels; the issues that
// name it, or that nothing does; a clone that is missing; its newest note. inProject is the project left out.
function listRowHtml(r, inProject) {
  const meta = [chip.product(r.product), `<span class="r-by" data-cd="author" title="Opened by ${esc(r.author)}"><span class="r-bot" title="Agent">${I.bot}</span>${esc(r.author)}</span>`];
  const projects = r.projects.filter((p) => p !== inProject);
  for (const p of projects.slice(0, 2)) meta.push(chip.project({ name: p, title: titleOf(p) }));
  if (projects.length > 2) meta.push(`<span class="ck-more" data-cd="project-more" title="${esc(projects.slice(2).map(titleOf).join(", "))}">+${projects.length - 2}</span>`);
  meta.push(`<code class="ref" data-cd="branch">${esc(r.branch)}</code><span>into</span>${baseRef(r.base)}`);
  if (r.openThreads) meta.push(`<span class="chip chip-th">${I.comment}${plural(r.openThreads, "open thread")}</span>`);
  if (r.drafts) meta.push(`<span class="chip chip-draft" title="Drafts you have not posted">${plural(r.drafts, "draft")}</span>`);
  const left = r.state === "open" ? "Your edits, waiting for the agent to take them in" : "Your edits that were pending when the review finished, never taken in";
  if (r.pendingEdits) meta.push(`<span class="chip chip-edit" title="${left}">${I.pencil}${plural(r.pendingEdits, "pending edit")}</span>`);
  if (isIdle(r)) meta.push(IDLE_MARK);
  if (r.labels.length) meta.push(`<span class="ck-labels">${r.labels.map((l) => chip.label(l, { offered: offeredOf(r) })).join("")}</span>`);
  const mark = r.state === "open" ? `<span class="wait" data-cd="new-mark" hidden>${I.clock}<span class="wait-t"></span></span>` : "";
  const href = reviewUrl(r.name);
  return `<div class="cd-row" data-cd="row" data-name="${esc(r.name)}" data-review="${esc(r.name)}" data-keep="review:${esc(r.name)}" data-href="${href}"${r.name === cursor ? ' aria-current="true"' : ""}><span class="udot"></span><div class="r-top">${pill.review(r.state, r.status)}<a class="r-t" href="${href}">${esc(r.title)}</a>${num(r.name)}</div><div class="r-side">${mark}<span class="when"></span></div><div class="r-meta">${meta.join("")}</div>${partHtml(r)}${cloneHtml(r)}${rowNoteHtml(r)}</div>`;
}

function partHtml(r) {
  const issue = (n) => {
    const x = things.issues.get(n);
    return chip.issue(x ? { name: n, title: x.title, state: x.state, unreadable: x.unreadable } : { name: n, missing: true }, { max: 44 });
  };
  if (r.partOf.issues.length) return `<div class="r-notes rl-part" data-cd="row-part"><span class="rl-part-l">Part of</span>${r.partOf.issues.map(issue).join("")}</div>`;
  return named(r) ? "" : `<div class="r-notes rl-part none" data-cd="row-part" title="No issue and no project names this review">${IC.link}No issue or project names it</div>`;
}

function cloneHtml(r) {
  return r.clone && r.clone.missing ? `<div class="r-notes rl-clone" data-cd="clone-missing" title="Run coduck register in the clone where it is now">${IC.alert}The clone <code>${esc(r.clone.path)}</code> is not on this machine, so the review shows no changes.</div>` : "";
}

// The first line of the note added or changed last, rule 56, without the marks that would make it a heading, a
// list item or a quote, read with the whole note's link definitions and links into the row's own review.
function rowNoteHtml(r) {
  const newest = r.newestNote;
  if (!newest) return "";
  const line = (newest.text.split("\n").find((l) => l.trim()) || "").replace(/^\s*(?:#{1,6}|[-*+]|\d{1,9}[.)]|>)\s+/, "");
  const more = r.noteCount > 1 ? `<span class="dot"></span><span class="r-more">${plural(r.noteCount - 1, "more note")}</span>` : "";
  return `<div class="r-notes" data-cd="row-note" title="The newest note of the review">${I.note}<span class="r-nt">${R.renderInline(newest.text, line, { name: r.name })}</span>${more}</div>`;
}

const isIdle = (r) => r.state === "open" && ago(r.activity) > IDLE_AFTER;
const IDLE_MARK = `<span class="lbl lbl-idle" data-cd="idle">${I.idle}<span class="idle-t"></span></span>`;

// What does not move a row is patched in place, as it ages with no change to the listing: what is new, when it was
// updated, the idle mark and the count of what is new since the reader last looked.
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
  const byName = new Map(readable().map((r) => [r.name, r]));
  for (const row of el.querySelectorAll("[data-cd=row]")) {
    const r = byName.get(row.dataset.name);
    if (r) patchRow(row, r);
  }
  for (const group of el.querySelectorAll("[data-cd=project-group]")) {
    const n = Array.from(group.querySelectorAll("[data-cd=row]"), (row) => byName.get(row.dataset.name)).filter((r) => r && r.new.length).length;
    const mark = group.querySelector("[data-cd=group-new]");
    mark.hidden = !n;
    mark.title = badgeTitle(n);
    mark.querySelector(".wait-t").textContent = `${n} new for you`;
  }
  askNews();
}

function listGroupHtml(item) {
  const heading = `<div class="lgroup-h" data-cd="group-heading">${chip.project({ name: item.project, title: titleOf(item.project) })}<span class="muted" data-cd="group-count">${plural(item.rows.length, "review")}</span><span class="wait" data-cd="group-new" hidden>${I.clock}<span class="wait-t"></span></span></div>`;
  return `<div class="lgroup" data-cd="project-group" data-project="${esc(item.project)}" data-keep="group:${esc(item.project)}">${heading}${item.rows.map((r) => listRowHtml(r, item.project)).join("")}</div>`;
}

function sectionHtml(sec, title, hint, list, none, tools) {
  const body = list.length ? itemsHtml(listItems(list), listGroupHtml, (r) => listRowHtml(r, null)) : `<p class="lsec-empty">${none}</p>`;
  return `<section class="lsec" data-cd="section" data-section="${sec}"><h2 class="lsec-h">${title}<span class="muted">${plural(list.length, "review")}</span><span class="lsec-hint">${hint}</span><span class="grow"></span>${tools || ""}</h2>${body}</section>`;
}

function windowHtml() {
  if (f.q.trim()) return '<span class="lsec-note">The text filter searches finished reviews of any age</span>';
  return `<div class="seg" role="group" data-cd="done-window" title="How far back finished reviews go">${WINDOWS.map(([v, label]) => `<button type="button" class="${f.done === v ? "on" : ""}" data-act="done-window" data-window="${v}">${label}</button>`).join("")}</div>`;
}

function refusedHtml() {
  return (S.listing ? S.listing.reviews : [])
    .filter((r) => r.refused)
    .map((r) => `<div class="notice missing" data-cd="refused-review" data-name="${esc(r.name)}"><span>The review <b>${esc(r.name)}</b> cannot be read: ${esc(r.refused)}.</span></div>`)
    .join("");
}

// The bar: how many reviews the filters let through, and the menus Product, Project and Labels, each counting its
// choices through the other filters.
function barHtml(all) {
  const byProduct = counts(all, f, TESTS, "product", productKey);
  const byProject = counts(all, f, TESTS, "project", (r) => (named(r) ? r.projects : [NO_ONE]));
  const byLabel = counts(all, f, TESTS, "label", (r) => r.labels);
  for (const l of f.label) if (!byLabel.has(l)) byLabel.set(l, 0);
  const inUse = new Set(all.flatMap((r) => r.projects));
  if (f.project && f.project !== NO_ONE) inUse.add(f.project);
  const projects = [...inUse].map((name) => ({ name, title: titleOf(name) })).sort((a, b) => a.title.localeCompare(b.title));
  const products = things.products.filter((p) => !p.unreadable);
  return listBar({
    id: "reviews",
    count: plural(all.filter((r) => passes(r, f, TESTS)).length, "review"),
    menus: [
      { id: "product", label: "Product", placeholder: "Filter products", choices: productChoices(products, byProduct, f.product), chosen: f.product ? [f.product] : [] },
      { id: "project", label: "Project", title: "The reviews a project names, directly or through its issues", placeholder: "Filter projects", choices: [{ value: NO_ONE, label: "Named by no issue or project", n: byProject.get(NO_ONE) || 0 }, ...projects.map((p) => ({ value: p.name, label: p.title, words: p.name, n: byProject.get(p.name) || 0 }))], chosen: f.project ? [f.project] : [] },
      { id: "labels", label: "Labels", multi: true, placeholder: "Filter labels", choices: [...byLabel.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([l, n]) => ({ value: l, label: l, n })), chosen: f.label },
    ],
    tail: viewPin("reviews", queryOf(f, DEFAULTS), pinned),
    onMenu: (id, values) => change(id === "product" ? { product: values[0] || "" } : id === "project" ? { project: values[0] || "" } : { label: values }),
    onSearch: (q) => change({ q }),
  });
}

function drawLists() {
  const el = document.getElementById("lists");
  const bar = document.querySelector("[data-f=reviews-bar]");
  const count = document.querySelector("[data-cd=page-count]");
  if (!el || !bar) return;
  const failed = S.listNotice ? `<p class="notice fail" data-cd="list-failed">CoDuck could not read the reviews: ${esc(S.listNotice)}</p>` : "";
  if (!S.listing) {
    el.innerHTML = failed;
    return;
  }
  const all = readable();
  if (count) count.textContent = plural(all.length, "review");
  bar.innerHTML = barHtml(all);
  if (!S.listing.reviews.length) {
    el.innerHTML = `${failed}<p class="notice" data-cd="no-reviews">No review is open yet. <code>coduck open</code> in a clone, on the branch to review, opens one.</p>`;
    writeParams(f, DEFAULTS);
    return;
  }
  const found = sections(all.filter((r) => passes(r, f, TESTS)));
  const narrowed = f.q.trim() || f.product || f.project || f.label.length ? "Nothing here matches the filters." : null;
  const label = WINDOWS.find((w) => w[0] === f.done)[1].toLowerCase();
  const anyAge = f.q.trim() || f.done === "all";
  el.innerHTML =
    failed +
    refusedHtml() +
    sectionHtml("open", "Open", "needs input or approved, latest activity first", found.open, narrowed || NONE.open) +
    sectionHtml("ready", "Ready", "nothing more in flight, latest activity first", found.ready, narrowed || NONE.ready) +
    sectionHtml("done", "Done", anyAge ? "any age, latest first" : `last ${label}, latest first`, found.done, narrowed || (anyAge ? "Nothing is done yet." : `Nothing was done in the last ${label}.`), windowHtml());
  writeParams(f, DEFAULTS);
}

// The list draws again in place whenever the listing, the filters or what the rows name change, keeping the reader's
// place, an open menu, the focus and what is typed.
function renderLists() {
  const root = document.getElementById("body");
  if (!root || !document.getElementById("lists")) return;
  keepPlace(root, drawLists, { scroller: ".ov" });
  patchList();
}

function change(to) {
  Object.assign(f, to);
  renderLists();
}

function setWindow(w) {
  change({ done: WINDOWS.some((x) => x[0] === w) ? w : "14" });
}

// The products, projects and issues the rows name, and the pinned views, read again whenever main or the pins move.
async function readThings() {
  const held = pinnedViews();
  try {
    const [products, projects, issues] = await Promise.all([rows("product"), rows("project"), rows("issue")]);
    things = { products, projects: new Map(projects.map((p) => [p.name, p])), issues: new Map(issues.map((i) => [i.name, i])) };
  } catch {
    // The rows keep the titles read before, or show the names.
  }
  pinned = (await held) || pinned;
  renderLists();
}

// The keys of the list: j and k move a cursor over the rows shown, Enter opens the row under it, and / goes to the
// search field.
const REVIEWS_KEYS = { title: "Reviews", rows: [["j k", "move"], ["Enter", "open the review"], ["/", "filter"]] };
let cursor = null;
function listKey(e) {
  if (e.key === "/") {
    const field = document.querySelector("[data-cd=list-search]");
    if (field) field.focus();
    return !!field;
  }
  const list = Array.from(document.querySelectorAll("#lists [data-cd=row]")).filter((r) => r.getClientRects().length);
  if (e.key === "j" || e.key === "k") {
    const at = step(list, e.key === "j" ? 1 : -1);
    cursor = at ? at.dataset.name : null;
    return !!at;
  }
  if (e.key !== "Enter" || (document.activeElement && document.activeElement.closest("a, button"))) return false;
  const at = list.find((r) => r.getAttribute("aria-current") === "true");
  if (at) location.href = at.dataset.href;
  return !!at;
}

function renderList() {
  f = readParams(DEFAULTS);
  if (!WINDOWS.some((w) => w[0] === f.done)) f.done = "14";
  const about = "Every review in the state repository, each of one product. A review is opened with the command, in its clone and on its branch: <code>coduck open</code>.";
  const keys = keysLine([["j k", "move"], ["Enter", "opens the review"], ["/", "filter"]]);
  const app = document.getElementById("app");
  app.innerHTML = `<main id="body" class="body"><div class="ov"><div class="list rl-page"><div class="ck-head rl-head"><h1 data-cd="page-title">Reviews</h1>${help(about, "About reviews")}<span class="muted" data-cd="page-count"></span></div>${listSearch("reviews", f.q, PLACEHOLDER)}<div class="ck-lcard rl-bar" data-f="reviews-bar"></div>${keys}<div id="lists" tabindex="-1"></div></div></div></main>`;
  listen(app);
  on("view-pin", (b, e) => (e.type === "click" ? viewPinClicked(b, "reviews", queryOf(f, DEFAULTS)) : undefined));
  renderLists();
  loadListing().catch((err) => {
    S.listNotice = err.message;
    renderLists();
  });
  readThings();
  watch(() => readThings());
}
