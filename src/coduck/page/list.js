// The Reviews list at /reviews, rules 173 to 185 and 232: the search field, the bar with Open, Done and All and Pin this view, the
// facets at the left, then Starred and Everything else, each paged, a review's row with its star; a row that opens a
// review records where it was opened from, and the way back lands on it again, rules 193 and 197. And the reviews of
// the feed, Open and Ready with their groups, which serve the feed's issues too, the count of what is new on the feed
// button, and the keys of the list.
// Takes CoDuck from core.js, the state, the icons and the requests of the review page from state.js, the feed and the
// search from shell.js, the list pattern from listbar.js, the rows of the state repository, the listing it shares,
// the stars and its watch from things.js, the pieces from ui.js and the origin of the way back from way.js. Offers
// choiceOf, loadListing, pollListing, reviewsMenuHtml, groupsOf, shortAge, patchTitle, patchList, renderList,
// REVIEWS_KEYS, listKey and keptBy, which Home's segments of the views of the Reviews list read.
import { CoDuck as R } from "./core.js";
import { esc, S, I, plural, baseRef, reviewUrl, apiUrl, cssEsc, fmtDate, getJson, readSeen, seenQuery } from "./state.js";
import { updateFeed, searchAgain } from "./shell.js";
import { keysLine, step, listSearch, listBar, listFacets, facetsFolded, listSections, pageOf, PER, readParams, queryOf, writeParams, pinnedViews, pinnedOf, viewPin, viewPinClicked, passes, counts, NO_PRODUCT, NO_PROJECT, productKey } from "./listbar.js";
import { rows, stars, listed, watch, idOf, newest } from "./things.js";
import { IC, relationWords, pill, chip, num, help, star, starClicked, keepPlace, matchesWords, on, listen } from "./ui.js";
import { record, opens, taken } from "./way.js";

export { choiceOf, loadListing, pollListing, reviewsMenuHtml, groupsOf, shortAge, patchTitle, patchList, renderList, REVIEWS_KEYS, listKey, keptBy };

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
// list patched at least once a minute. Rule 487: a poll asked while one is under way follows it, since what that one
// reads may be older than the move of the signal that asked.
let listAgain = false;
async function pollListing() {
  if (S.listPolling) {
    listAgain = true;
    return;
  }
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
    if (listAgain) {
      listAgain = false;
      pollListing();
    }
  }
}

// The open and the ready reviews in the groups and the order of the list page, rule 57.
function reviewsMenuHtml() {
  const all = '<a class="rv-all" href="/reviews" data-act="follow-menu" data-cd="menu-all">All reviews</a>';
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
  // Rule 464: the feed draws the state of an approved review, and of one whose code here is not the recorded head.
  const state = r.status === "approved" || (r.state === "open" && relationWords(r.relation, r.head, r.recorded && r.recorded.head)) ? pill.review(r.state, r.status, r.relation, r.head, r.recorded && r.recorded.head) : "";
  const inner = `${mark}${state}<span class="rv-t" data-cd="menu-title" title="${esc(r.title)}">${esc(r.title)}</span><span class="rv-where" data-cd="menu-where" title="${esc(r.name)}">${esc(idOf(r.name))}</span>`;
  const attrs = `class="rv-row" data-cd="menu-row" data-review="${esc(r.name)}" data-name="${esc(r.name)}"`;
  if (r.name === S.name) return `<span ${attrs} aria-current="page">${inner}</span>`;
  return `<a ${attrs} href="${reviewUrl(r.name)}" data-act="follow-menu">${inner}</a>`;
}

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
// The age the feed gives its rows, as 4m, 3h or 2d.
const shortAge = (iso) => (iso ? span(ago(iso)) : "");

// The filters, as the address holds them: the words, the state, a product, a project or none for the reviews nothing
// names, labels a review must each hold, and the page of each section.
const DEFAULTS = { q: "", state: "open", product: "", project: "", label: [], spage: "1", page: "1" };
const VIEW = { q: "", state: "open", product: "", project: "", label: [] };
const STATES = ["open", "done", "all"];
const PLACEHOLDER = "Filter by title, id, author, branch, product or project";
let f = null;
// The titles and labels of what the rows name, as main holds them.
let things = { products: [], projects: new Map(), issues: new Map() };
// The pinned views and the stars, as their reads answer them; a read that failed keeps those read before.
let pinned = { views: [], problem: null };
let starred = { names: new Set(), problem: null };
let starsRead = false;
let landing = null;

const readable = () => (S.listing ? S.listing.reviews.filter((r) => !r.refused) : []);
const titleOf = (project) => (things.projects.has(project) ? things.projects.get(project).title : project);
const named = (r) => r.partOf.issues.length + r.projects.length > 0;
// The words match the titles of a review's projects, as titleOf names them.
const testsOf = (titled) => ({
  state: (r, x) => x.state === "all" || (r.state === "open") === (x.state === "open"),
  product: (r, x) => !x.product || productKey(r) === x.product,
  project: (r, x) => !x.project || (x.project === NO_PROJECT ? !named(r) : r.projects.includes(x.project)),
  label: (r, x) => x.label.every((l) => r.labels.includes(l)),
  q: (r, x) => matchesWords([r.title, r.name, idOf(r.name), r.author, r.branch, r.product && r.product.title ? r.product.title : "", ...r.projects.map(titled)].join("\n"), x.q),
});
const TESTS = testsOf((project) => titleOf(project));
// Rule 183: a state the list does not know, ready among them, reads as open; done of 1.1.0 is no filter now.
function fix(g) {
  if (!STATES.includes(g.state)) g.state = "open";
  return g;
}
const readView = (query) => fix(readParams(VIEW, query));

// Rule 219: what a view of the Reviews list keeps, by the code that keeps the list's own rows, so that a segment of
// Home and the list at the view's address cannot differ: the query read as the list reads its address, and the
// readable reviews that pass its tests, the words matching project titles by titled. Answers {f, rows}.
function keptBy(query, reviews, titled) {
  const g = readView(query);
  const tests = testsOf(titled);
  return { f: g, rows: reviews.filter((r) => !r.refused && passes(r, g, tests)) };
}
const at = (iso) => new Date(iso).getTime();
const latest = (a, b) => at(b.activity) - at(a.activity);

// The feed's Open and Ready, rule 57.
function sections(list) {
  return {
    open: list.filter((r) => r.state === "open" && r.status !== "ready").sort(latest),
    ready: list.filter((r) => r.state === "open" && r.status === "ready").sort(latest),
  };
}

// The list's Starred and Everything else as the filters keep them, by latest activity; with the stars refused every
// review is under Everything else, rule 190.
function sectionsNow() {
  const kept = readable().filter((r) => passes(r, f, TESTS)).sort(latest);
  const on = (r) => !starred.problem && starred.names.has(r.name);
  return { starred: kept.filter(on), rest: kept.filter((r) => !on(r)) };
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

// A review's row, rule 180: its star, its state, title and id; its product, author, the first two of its projects and
// how many more, the branch into its base, what waits on it and its labels; the issues that name it, or that nothing
// does; a clone that is missing; its newest note.
function listRowHtml(r) {
  const meta = [chip.product(r.product), `<span class="r-by" data-cd="author" title="Opened by ${esc(r.author)}"><span class="r-bot" title="Agent">${I.bot}</span>${esc(r.author)}</span>`];
  const projects = r.projects;
  for (const p of projects.slice(0, 2)) meta.push(chip.project({ name: p, title: titleOf(p) }));
  if (projects.length > 2) meta.push(`<span class="ck-more" data-cd="project-more" title="${esc(projects.slice(2).map(titleOf).join(", "))}">+${projects.length - 2}</span>`);
  meta.push(`<code class="ref" data-cd="branch">${esc(r.branch)}</code><span>into</span>${baseRef(r.baseRef || r.base)}`);
  if (r.openThreads) meta.push(`<span class="chip chip-th">${I.comment}${plural(r.openThreads, "open thread")}</span>`);
  if (r.drafts) meta.push(`<span class="chip chip-draft" title="Drafts you have not posted">${plural(r.drafts, "draft")}</span>`);
  const left = r.state === "open" ? "Your edits, waiting for the agent to take them in" : "Your edits that were pending when the review finished, never taken in";
  if (r.pendingEdits) meta.push(`<span class="chip chip-edit" title="${left}">${I.pencil}${plural(r.pendingEdits, "pending edit")}</span>`);
  if (isIdle(r)) meta.push(IDLE_MARK);
  if (r.labels.length) meta.push(`<span class="ck-labels">${r.labels.map((l) => chip.label(l, { offered: offeredOf(r), href: labelHref(l), filter: true })).join("")}</span>`);
  const mark = r.state === "open" ? `<span class="wait" data-cd="new-mark" hidden>${I.clock}<span class="wait-t"></span></span>` : "";
  const href = reviewUrl(r.name);
  return `<div class="cd-row" data-cd="row" data-name="${esc(r.name)}" data-review="${esc(r.name)}" data-keep="review:${esc(r.name)}" data-href="${href}"${r.name === cursor ? ' aria-current="true"' : ""}>${star("review", r.name, { on: starred.names.has(r.name), problem: starred.problem })}<div class="r-top">${pill.review(r.state, r.status, r.relation, r.head, r.recorded && r.recorded.head)}<a class="r-t" href="${href}">${esc(r.title)}</a>${num(r.name)}</div><div class="r-side">${mark}<span class="when"></span></div><div class="r-meta">${meta.join("")}</div>${partHtml(r)}${cloneHtml(r)}${rowNoteHtml(r)}</div>`;
}

function partHtml(r) {
  const issue = (n) => {
    const x = things.issues.get(n);
    return chip.issue(x ? { name: n, title: x.title, state: x.state, unreadable: x.unreadable } : { name: n, missing: true }, { max: 44 });
  };
  if (r.partOf.issues.length) return `<div class="r-notes rl-part" data-cd="row-part"><span class="rl-part-l">Part of</span>${r.partOf.issues.map(issue).join("")}</div>`;
  return named(r) ? "" : `<div class="r-notes rl-part none" data-cd="row-part" title="No issue and no project names this review">${IC.link}No issue or project names it</div>`;
}

// Rule 465: the listing names the clone of this machine a review's code is read in, or null where there is none.
function cloneHtml(r) {
  const words = `No clone of this machine holds the branch ${r.branch} or the review's recorded head, so the review shows no changes.`;
  return r.clone ? "" : `<div class="r-notes rl-clone" data-cd="clone-missing" title="${esc(words)} Run coduck product register in a clone that has the branch to put it in the registry.">${IC.alert}No clone of this machine holds the branch <code>${esc(r.branch)}</code> or the review's recorded head, so the review shows no changes.</div>`;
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
  const newMark = el.querySelector("[data-cd=new-mark]");
  if (newMark) newMark.hidden = !r.new.length;
  if (newMark && r.new.length) {
    newMark.dataset.reason = r.new[0];
    newMark.title = newTitle(r);
    newMark.querySelector(".wait-t").textContent = newText(r);
  }
  const when = el.querySelector(".when");
  if (when && r.state === "open") {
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
  askNews();
}

function refusedHtml() {
  return (S.listing ? S.listing.reviews : [])
    .filter((r) => r.refused)
    .map((r) => `<div class="notice missing" data-cd="refused-review" data-name="${esc(r.name)}"><span>The review <b>${esc(r.name)}</b> cannot be read: ${esc(r.refused)}.</span></div>`)
    .join("");
}

// The bar: Open, Done and All with how many reviews each holds through the other filters, and Pin this view.
function barHtml(all, view) {
  const byState = counts(all, f, TESTS, "state", (r) => [r.state === "open" ? "open" : "done", "all"]);
  return listBar({
    id: "reviews",
    states: [
      { value: "open", label: "Open", n: byState.get("open") || 0, icon: IC.review },
      { value: "done", label: "Done", n: byState.get("done") || 0, icon: IC.check },
      { value: "all", label: "All", n: byState.get("all") || 0, icon: IC.lines },
    ],
    state: f.state,
    tail: viewPin(pinned, view),
    onState: (v) => change({ state: v, spage: "1", page: "1" }),
    onSearch: (q) => change({ q, spage: "1", page: "1" }),
  });
}

// Rule 239: a label of a row is the list's address with it added to the filters shown, at the first page of each
// section; one among the filters already is no link. A plain click adds it in place, one with a modifier is the
// browser's.
const labelHref = (l) => (f.label.includes(l) ? undefined : `/reviews?${queryOf({ ...f, label: [...f.label, l], spage: "1", page: "1" }, DEFAULTS)}`);
function labelFilter(el, e) {
  if (e.type !== "click" || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  change({ label: [...f.label, el.dataset.label], spage: "1", page: "1" });
}

// Rule 194: the words of the view a row opens a review from.
function labelOf(section) {
  const view = pinnedOf("reviews", pinned, f, readView);
  const head = `${view ? view.name : "Reviews"}${section === "starred" ? ": starred" : ""}`;
  if (view) return head;
  const bits = [];
  if (f.state !== "open") bits.push(f.state === "done" ? "done" : "of any state");
  if (f.product) bits.push(f.product === NO_PRODUCT ? "under no product" : (things.products.find((p) => p.name === f.product) || { title: f.product }).title);
  if (f.project) bits.push(f.project === NO_PROJECT ? "named by no issue or project" : titleOf(f.project));
  for (const l of f.label) bits.push(`labelled ${l}`);
  if (f.q.trim()) bits.push(`matching ${f.q.trim()}`);
  return bits.length ? `${head} (${bits.join(", ")})` : head;
}

// Rule 193: the origin a row of a section records, every row of that section on every page.
function originOf(sec) {
  if (!sec || !f) return null;
  const section = sec.dataset.section === "starred" ? "starred" : "rest";
  return { label: labelOf(section), kind: "review", rows: sectionsNow()[section].map((r) => r.name), section };
}

// Rule 197: the way back shows the page that holds its row now, in the section it was opened from or else in the
// other, with the row under the cursor; it waits for the listing and the stars, which decide where the row stands.
function land() {
  if (!landing || !S.listing || !starsRead) return null;
  const back = landing;
  landing = null;
  if (back.kind !== "review") return null;
  const now = sectionsNow();
  for (const sec of back.section === "starred" ? ["starred", "rest"] : ["rest", "starred"]) {
    const i = now[sec].findIndex((r) => r.name === back.name);
    if (i < 0) continue;
    f[sec === "starred" ? "spage" : "page"] = String(Math.floor(i / PER[sec]) + 1);
    cursor = back.name;
    return back.name;
  }
  return null;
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
  const view = pinnedOf("reviews", pinned, f, readView);
  if (count) count.textContent = view ? `the pinned view ${view.name}` : plural(all.length, "review");
  const now = sectionsNow();
  // Until the stars were read once no section knows its rows, so no page is clamped and the address stays as it is.
  if (starsRead) {
    f.spage = String(pageOf(now.starred.length, PER.starred, f.spage).page);
    f.page = String(pageOf(now.rest.length, PER.rest, f.page).page);
  }
  bar.innerHTML = barHtml(all, view);
  document.querySelector("[data-f=layout]").classList.toggle("folded", facetsFolded());
  const projects = [...new Set([...things.projects.keys(), ...all.flatMap((r) => r.projects)])].filter((name) => !(things.projects.get(name) || {}).unreadable).map((name) => ({ name, title: titleOf(name) }));
  document.querySelector("[data-f=reviews-facets]").innerHTML = listFacets({
    id: "reviews",
    kind: "review",
    rows: all,
    f,
    tests: TESTS,
    products: things.products.filter((p) => !p.unreadable),
    projects,
    projectValues: (r) => (named(r) ? r.projects : [NO_PROJECT]),
    noProject: "Named by no issue or project",
    onMenu: (facet, values) => change({ [facet]: facet === "label" ? values : values[0] || "", spage: "1", page: "1" }),
    redraw: () => renderLists(),
  });
  const none = S.listing.reviews.length ? "" : '<p class="notice" data-cd="no-reviews">No review is open yet. <code>coduck review new</code> in a clone, on the branch to review, opens one.</p>';
  el.innerHTML =
    failed +
    refusedHtml() +
    none +
    listSections({
      id: "reviews",
      kind: "review",
      rowHtml: listRowHtml,
      onPage: (sec, page) => change({ [sec === "starred" ? "spage" : "page"]: String(page) }),
      sections: [
        { id: "starred", title: "Starred", rows: now.starred, page: f.spage, problem: starred.problem ? starred.problem.message : null, hint: `The reviews you starred that the filters keep, ${PER.starred} to a page. A star is yours alone, set and taken away on a row or on the review's page.`, none: "No starred review is kept by the filters. A star on a row, or s on the row under the cursor, puts it here." },
        { id: "rest", title: "Everything else", rows: now.rest, page: f.page, hint: `Every other review the filters keep, ${PER.rest} to a page. A review's activity is the latest of its last write, its branch head's commit and your newest draft.`, none: "No other review is kept by the filters." },
      ],
    });
  if (starsRead) writeParams(f, DEFAULTS);
}

// The list draws again in place whenever the listing, the filters or what the rows name change, keeping the reader's
// place, an open menu, the focus and what is typed.
function renderLists() {
  const root = document.getElementById("body");
  if (!root || !document.getElementById("lists")) return;
  const landed = land();
  keepPlace(root, drawLists, { scroller: ".ov" });
  patchList();
  const row = landed && document.querySelector(`#lists [data-cd=row][data-name="${cssEsc(landed)}"]`);
  if (row) row.scrollIntoView({ block: "center" });
}

function change(to) {
  Object.assign(f, to);
  renderLists();
}

// The products, projects and issues the rows name, the pinned views and the stars, read again whenever main or the
// pins move; only the newest read draws, so that an older answer never undoes a newer one. A read of one part that
// failed keeps what that part read before.
let askThings = null;
async function readThings() {
  askThings =
    askThings ||
    newest(() =>
      Promise.all([
        Promise.all([rows("product"), rows("project"), rows("issue")]).catch(() => null),
        pinnedViews(),
        stars().then(
          (x) => ({ names: new Set(x.reviews), problem: null }),
          (err) => (err.status === 409 ? { names: new Set(), problem: err } : null),
        ),
      ]),
    );
  const got = await askThings();
  if (!got) return;
  const [found, held, marks] = got;
  if (found) {
    const [products, projects, issues] = found;
    things = { products, projects: new Map(projects.map((p) => [p.name, p])), issues: new Map(issues.map((i) => [i.name, i])) };
  }
  pinned = held || pinned;
  if (marks) {
    starred = marks;
    starsRead = true;
  }
  renderLists();
}

// The keys of the list: j and k move a cursor over the rows shown, Enter opens the row under it, s stars it or takes
// its star away, and / goes to the search field.
const REVIEWS_KEYS = { title: "Reviews", rows: [["j k", "move"], ["Enter", "open the review"], ["s", "star or unstar it"], ["/", "filter"]] };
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
  const now = list.find((r) => r.getAttribute("aria-current") === "true");
  if (e.key === "s") {
    // s acts once for each press, as on the other lists; the shell lets a held key of this list repeat.
    if (e.repeat) return true;
    const b = now && now.querySelector("[data-cd=star]");
    if (b && !b.disabled) b.click();
    return !!now;
  }
  if (e.key !== "Enter" || (document.activeElement && document.activeElement.closest("a, button"))) return false;
  if (now) {
    const origin = originOf(now.closest("[data-cd=section]"));
    if (origin) record(origin);
    location.href = now.dataset.href;
  }
  return !!now;
}

function renderList() {
  f = fix(readParams(DEFAULTS));
  landing = taken();
  const about = "Every review in the state repository, each of one product. <b>Starred</b> holds those you starred, <b>Everything else</b> the others, both by latest activity. The search, the state and the filters at the left keep the same reviews in both. A review is opened with the command, in its clone and on its branch: <code>coduck review new</code>.";
  const keys = keysLine([["j k", "move"], ["Enter", "opens the review"], ["s", "stars or unstars it"], ["/", "filter"]]);
  const app = document.getElementById("app");
  app.innerHTML = `<main id="body" class="body"><div class="ov"><div class="list rl-page"><div class="ck-head rl-head"><h1 data-cd="page-title">Reviews</h1>${help(about, "About reviews")}<span class="muted" data-cd="page-count"></span></div><div class="ck-listing" data-f="layout"><div class="ck-listing-side" data-f="reviews-facets"></div><div class="ck-listing-main">${listSearch("reviews", f.q, PLACEHOLDER)}<div class="ck-lcard rl-bar" data-f="reviews-bar"></div>${keys}<div id="lists" tabindex="-1"></div></div></div></div></div></main>`;
  listen(app);
  on("view-pin", (b, e) => (e.type === "click" ? viewPinClicked(b, "reviews", queryOf(f, VIEW)) : undefined));
  on("star", starClicked);
  on("label-filter", labelFilter);
  opens(app, (a, t) => (t.kind === "review" ? originOf(a.closest("[data-cd=section]")) : null));
  renderLists();
  loadListing().catch((err) => {
    S.listNotice = err.message;
    renderLists();
  });
  readThings();
  watch(() => readThings());
}
