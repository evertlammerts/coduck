// The app bar above every page, outside #app: the three lines that open the feed, with the count of what is new
// on them; the mark, which goes to the reviews; the tabs; the search with its popup; the inbox with its count; the
// settings with the number of what needs attention and its menu. The feed itself: pinned projects, the reviews
// that need the reader, the newest of the inbox. The keyboard shortcuts dialog, the key ?, the keys of the page
// that is shown, and Escape, which closes the topmost menu, panel or dialog before the page sees the key.
// Takes S, esc, plural and LOGO from state.js, the reviews menu from list.js, the pieces from ui.js and the
// requests from things.js. Offers mountShell, feedOpen, closeFeed, updateFeed, registerKeys, openShortcuts, overPage.
import { S, esc, plural, LOGO } from "./state.js";
import { reviewsMenuHtml, choiceOf } from "./list.js";
import { IC, pill, num, ago, productWords, dialog, dialogOpen, menuOpen, escape, matchesWords, failedLine } from "./ui.js";
import { feed, search, rows, href, watch, newest } from "./things.js";

export { mountShell, feedOpen, closeFeed, updateFeed, registerKeys, openShortcuts, overPage };

let nav = "";
let page = "";
let feedIs = false;
let settingsIs = false;
let told = null;
let feedFailed = null;
let askFeed = null;
let reviewsShown = null;
let closeSearch = () => false;
const keyTables = new Map();
const keyHandlers = new Map();

const bar = () => document.getElementById("appbar");
const feedOpen = () => feedIs;

// nav names the tab or icon that is on (reviews, projects, issues, inbox, settings, or none); this names the
// page whose keys the shortcuts dialog shows first.
function mountShell(on, thisPage) {
  nav = on || "";
  page = thisPage || "";
  const el = bar();
  if (!el) return;
  el.innerHTML = barHtml();
  askFeed = newest(feed);
  wireSearch(el.querySelector("[data-cd=search]"));
  el.addEventListener("click", clicked);
  watch(() => readFeed());
  readFeed();
}

function barHtml() {
  const tab = (id, label, to, icon) => `<a class="ck-tab${nav === id ? " on" : ""}" href="${to}" data-cd="app-tab" data-tab="${id}"${nav === id ? ' aria-current="page"' : ""}>${icon}${label}</a>`;
  const tabs = `<nav class="ck-nav" aria-label="Pages">${tab("reviews", "Reviews", "/", IC.review)}${tab("projects", "Projects", "/projects", IC.project)}${tab("issues", "Issues", "/issues", IC.issue)}</nav>`;
  const feedBtn = `<button type="button" class="icon-btn menu-btn ck-feedbtn" data-cd="menu" aria-label="New for you" aria-expanded="false" title="New for you: your pinned projects, the reviews that need you, and the newest of the inbox">${IC.lines}<span class="badge-slot"></span></button>`;
  const brand = `<a class="brand" href="/" data-cd="brand" title="Reviews">${LOGO}<span>CoDuck</span></a>`;
  const find = `<div class="ck-searchwrap"><label class="search ck-search">${IC.search}<input type="search" data-cd="search" placeholder="Search" aria-label="Search by title or name" title="Search by title or name" autocomplete="off" spellcheck="false"></label></div>`;
  const inbox = `<a class="icon-btn ck-ibtn${nav === "inbox" ? " on" : ""}" href="/inbox" data-cd="inbox" aria-label="Inbox" title="The inbox"${nav === "inbox" ? ' aria-current="page"' : ""}>${IC.inbox}<b class="ck-ib-n zero" data-cd="inbox-count" data-n="0">0</b></a>`;
  const cog = `<span class="ck-setwrap"><button type="button" class="icon-btn ck-ibtn${nav === "settings" ? " on" : ""}" data-cd="settings" aria-label="Settings" aria-expanded="false" title="Settings: products and problems"${nav === "settings" ? ' aria-current="page"' : ""}>${IC.cog}<b class="ck-ib-n warn zero" data-cd="settings-count" data-n="0">0</b></button></span>`;
  return `<div class="ck-bar">${feedBtn}${brand}${tabs}<span class="grow"></span>${find}${inbox}${cog}</div>`;
}

// The counts follow every change of main; the open feed redraws its own parts with them, from its newest read only.
// A read that fails keeps what the feed told before, and says so in the open feed while it has told nothing.
async function readFeed() {
  try {
    const got = await askFeed();
    if (!got) return;
    told = got;
    feedFailed = null;
  } catch (err) {
    feedFailed = err;
    if (feedIs && !told) drawFeedParts();
    return;
  }
  const el = bar();
  if (!el) return;
  const count = (hook, n, title) => {
    const b = el.querySelector(`[data-cd=${hook}]`);
    b.textContent = String(n);
    b.dataset.n = String(n);
    b.classList.toggle("zero", !n);
    b.parentElement.title = title;
  };
  count("inbox-count", told.inbox, `The inbox: ${plural(told.inbox, "issue")} that nobody has triaged yet`);
  const att = told.problems ? 1 : 0;
  count("settings-count", att, `Settings: products and problems${told.problems ? `. Needs attention: ${plural(told.problems, "problem")}` : ""}`);
  if (feedIs) drawFeedParts();
}

// One click handler for the bar: the icons carry their numbers inside them, so a click on a number is a click on
// its icon.
function clicked(e) {
  const b = e.target.closest("[data-cd=menu], [data-cd=settings], [data-cd=settings-item]");
  if (!b) return;
  const hook = b.dataset.cd;
  if (hook === "menu") return feedIs ? closeFeed() : openFeed();
  if (hook === "settings") return settingsIs ? closeSettings() : openSettings();
  if (b.dataset.item === "keys") {
    closeSettings();
    openShortcuts();
  }
}

function openFeed() {
  closeSettings();
  feedIs = true;
  const btn = bar().querySelector("[data-cd=menu]");
  btn.setAttribute("aria-expanded", "true");
  reviewsShown = reviewsMenuHtml();
  btn.insertAdjacentHTML("afterend", `<aside class="menu reviews-menu ck-feed" data-cd="menu-panel"><section class="ck-feed-sec ck-feed-pinned" data-cd="feed-pins"></section><section class="ck-feed-sec ck-feed-reviews" data-cd="feed-reviews">${reviewsShown}</section><section class="ck-feed-sec ck-feed-inbox" data-cd="feed-inbox"></section></aside>`);
  drawFeedParts();
  btn.focus();
  readFeed();
}

function closeFeed() {
  if (!feedIs) return;
  feedIs = false;
  const el = bar();
  const panel = el.querySelector("[data-cd=menu-panel]");
  if (panel) panel.remove();
  el.querySelector("[data-cd=menu]").setAttribute("aria-expanded", "false");
}

const feedHead = (icon, title, n, hint) => `<h2 class="ck-feed-h">${icon}<span>${esc(title)}</span><span class="cnt">${n}</span>${hint ? `<span class="ck-feed-hint">${esc(hint)}</span>` : ""}</h2>`;

function drawFeedParts() {
  const el = bar();
  const pins = el.querySelector("[data-cd=feed-pins]");
  const inbox = el.querySelector("[data-cd=feed-inbox]");
  if (!pins || !inbox) return;
  inbox.hidden = !told && !!feedFailed;
  if (!told && feedFailed) {
    pins.innerHTML = failedLine("the feed", feedFailed, true);
    pins.querySelector("[data-cd=read-retry]").addEventListener("click", readFeed);
    inbox.innerHTML = "";
    return;
  }
  if (!told) {
    pins.innerHTML = `${feedHead(IC.pin, "Pinned projects", "")}<p class="rv-note">Loading the pinned projects</p>`;
    inbox.innerHTML = `${feedHead(IC.inbox, "Newest in the inbox", "")}<p class="rv-note">Loading the inbox</p>`;
    return;
  }
  // A pin of a name that is no project, or of one CoDuck cannot read, stands on Projects alone, where it can be
  // taken away.
  const tile = (p) => {
    const r = p.project;
    return `<a class="ck-feed-tile" href="${esc(href("project", r.name))}" data-cd="feed-pin" data-name="${esc(r.name)}" title="${esc(r.title)}">${IC.project}<span class="ck-feed-tile-t">${esc(r.title)}</span><span class="ck-feed-tile-p">${esc(productWords(r.product))}</span></a>`;
  };
  const pinned = told.pins.filter((p) => p.project && !p.project.unreadable);
  pins.dataset.n = String(pinned.length);
  const tiles = pinned.length ? `<div class="ck-feed-tiles">${pinned.map(tile).join("")}</div>` : '<p class="rv-note" data-cd="empty">No project is pinned. Pin one in Projects or on its page.</p>';
  pins.innerHTML = `${feedHead(IC.pin, "Pinned projects", told.pinsProblem ? "" : pinned.length)}${told.pinsProblem ? `<p class="rv-note ck-bad" data-cd="pins-problem">${esc(told.pinsProblem)}</p>` : tiles}`;
  const row = (r) => `<a class="rv-row ck-feed-in" href="${esc(href("issue", r.name))}" data-cd="feed-issue" data-name="${esc(r.name)}"><span class="rv-t" title="${esc(r.title)}">${esc(r.title)}</span><span class="rv-where">${esc(productWords(r.product))}, ${esc(ago(r.created ? r.created.at : null))}</span></a>`;
  inbox.dataset.n = String(told.inbox);
  inbox.innerHTML = `${feedHead(IC.inbox, "Newest in the inbox", told.inbox)}${told.newest.length ? told.newest.map(row).join("") : '<p class="rv-note" data-cd="empty">Nothing waits for triage.</p>'}<a class="rv-all ck-feed-more" href="/inbox" data-cd="feed-inbox-all">Open the inbox, ${esc(plural(told.inbox, "issue"))}</a>`;
}

// The reviews of the open feed follow the listing; the keyboard's focus stays on the choice it was on.
function updateFeed() {
  const part = feedIs && bar().querySelector("[data-cd=feed-reviews]");
  if (!part) return;
  const html = reviewsMenuHtml();
  if (html === reviewsShown) return;
  const same = part.contains(document.activeElement) ? choiceOf(document.activeElement) : null;
  part.innerHTML = html;
  reviewsShown = html;
  const again = same && part.querySelector(same);
  if (again) again.focus();
}

async function openSettings() {
  closeFeed();
  settingsIs = true;
  const btn = bar().querySelector("[data-cd=settings]");
  btn.setAttribute("aria-expanded", "true");
  const n = told ? told.problems : null;
  const state = n == null ? "" : n ? `<span class="ck-set-state warn">${n}</span>` : '<span class="ck-set-state ok">none</span>';
  const item = (id, inner, to) => (to ? `<a class="sw-item ck-set-item" href="${to}" data-cd="settings-item" data-item="${id}" role="menuitem">${inner}</a>` : `<button type="button" class="sw-item ck-set-item" data-cd="settings-item" data-item="${id}" role="menuitem">${inner}</button>`);
  btn.insertAdjacentHTML(
    "afterend",
    `<div class="menu ck-settings" data-cd="settings-menu" role="menu">${item("products", `<span class="sw-t">${IC.product}Products<span class="ck-set-n" data-cd="products-count"></span></span><span class="sw-m">Look at the products, set them up, and add one</span>`, "/products")}${item("problems", `<span class="sw-t">${IC.alert}Problems${state}</span><span class="sw-m">What CoDuck could not use as written in the state repository</span>`, "/problems")}${item("keys", `<span class="sw-t">${IC.keyboard}Keyboard shortcuts<kbd class="ck-set-kbd">?</kbd></span><span class="sw-m">The keys of this page, and of the others</span>`)}</div>`,
  );
  try {
    const products = await rows("product");
    const at = settingsIs && bar().querySelector("[data-cd=products-count]");
    if (at) at.textContent = String(products.length);
  } catch {
    // The menu works without the count.
  }
}

function closeSettings() {
  if (!settingsIs) return;
  settingsIs = false;
  const el = bar();
  const m = el.querySelector("[data-cd=settings-menu]");
  if (m) m.remove();
  el.querySelector("[data-cd=settings]").setAttribute("aria-expanded", "false");
}

// The feed and the settings close as the page goes, so that a page the browser brings back shows them closed.
window.addEventListener("pagehide", () => {
  closeFeed();
  closeSettings();
});

// A click outside the open feed or settings, and outside their buttons, closes them.
document.addEventListener("click", (e) => {
  if (!e.target.closest) return;
  if (feedIs && !e.target.closest("[data-cd=menu-panel], [data-cd=menu]")) closeFeed();
  if (settingsIs && !e.target.closest("[data-cd=settings-menu], [data-cd=settings]")) closeSettings();
});

// The search asks the server for products, projects and issues by the words of their titles and names, and looks
// through the reviews the page holds; arrows move, Enter opens, Escape closes.
const KIND_WORD = { issue: "Issue", project: "Project", review: "Review", product: "Product" };
function wireSearch(input) {
  const ask = newest(search);
  let pop = null;
  let popFor = "";
  const remove = () => {
    if (pop) pop.remove();
    pop = null;
  };
  // A popup closed drops the answer on its way, which would open it again.
  const close = () => {
    ask.drop();
    remove();
  };
  const line = (x, i) => {
    const st = x.kind === "issue" ? pill.issue(x.r.unreadable ? null : x.r.state) : x.kind === "project" ? pill.project(x.r.unreadable ? null : x.r.state) : `<span class="ck-kind">${x.kind === "review" ? IC.review : IC.product}</span>`;
    const id = x.kind === "review" ? `<span class="ck-num">${esc(x.name)}</span>` : num(x.name);
    return `<a class="ck-sr${i === 0 ? " on" : ""}" href="${esc(x.to)}" data-cd="search-result" data-kind="${x.kind}" data-name="${esc(x.name)}" aria-selected="${i === 0}"><span class="ck-sr-k">${KIND_WORD[x.kind]}</span>${st}<span class="ck-sr-t">${esc(x.r.title)}</span>${id}</a>`;
  };
  const draw = async () => {
    const q = input.value.trim();
    if (!q) {
      ask.drop();
      return close();
    }
    let found;
    try {
      found = await ask(q);
    } catch (err) {
      found = { issues: [], projects: [], products: [], error: err.message };
    }
    if (!found || input.value.trim() !== q || document.activeElement !== input) return;
    const reviews = (S.listing ? S.listing.reviews : [])
      .filter((r) => matchesWords(`${r.title} ${r.repo}/${r.number} #${r.number} ${r.branch}`, q))
      .slice(0, 4)
      .map((r) => ({ kind: "review", name: `${r.repo}/${r.number}`, r, to: `/r/${encodeURIComponent(r.repo)}/${r.number}` }));
    const of = (kind, list) => (list || []).map((r) => ({ kind, name: r.name, r, to: href(kind, r.name) }));
    const all = [...of("issue", found.issues), ...of("project", found.projects), ...reviews, ...of("product", found.products)];
    remove();
    popFor = q;
    pop = document.createElement("div");
    pop.className = "ck-search-pop";
    pop.dataset.cd = "search-pop";
    pop.setAttribute("role", "listbox");
    pop.innerHTML = all.length ? all.map(line).join("") : `<div class="ck-sr-cap" data-cd="search-none">${found.error ? esc(found.error) : "Nothing matches."}</div>`;
    // A press on a result keeps the focus in the field, whose blur would take the result away before the click.
    pop.addEventListener("mousedown", (e) => e.preventDefault());
    input.closest(".ck-searchwrap").appendChild(pop);
  };
  let closing = 0;
  input.addEventListener("input", draw);
  // A field that has the focus again, with words in it, shows their results again, and searches them again when its
  // popup is of other words.
  input.addEventListener("focus", () => {
    clearTimeout(closing);
    const q = input.value.trim();
    if (q && (!pop || popFor !== q)) draw();
  });
  input.addEventListener("blur", () => {
    closing = setTimeout(close, 150);
  });
  input.addEventListener("keydown", (e) => {
    if (!pop) return;
    const all = [...pop.querySelectorAll("[data-cd=search-result]")];
    const at = all.findIndex((a) => a.classList.contains("on"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const next = all[Math.max(0, Math.min(all.length - 1, at + (e.key === "ArrowDown" ? 1 : -1)))];
      for (const a of all) {
        a.classList.toggle("on", a === next);
        a.setAttribute("aria-selected", String(a === next));
      }
    } else if (e.key === "Enter" && all[at]) {
      e.preventDefault();
      location.href = all[at].getAttribute("href");
    }
  });
  closeSearch = () => {
    const was = !!pop;
    close();
    return was;
  };
}

// table: {title, rows: [[keys, what]]}, the keys of a page for the dialog; handler(event), for the page that is
// shown, takes a key no field, menu, panel or dialog has, and gives true when it used it.
function registerKeys(id, table, handler) {
  if (table) keyTables.set(id, table);
  if (handler) keyHandlers.set(id, handler);
}

const EVERYWHERE = { title: "On every page", rows: [["?", "these shortcuts"], ["Escape", "close a menu, a panel or a dialog"]] };
function openShortcuts() {
  const kbd = (k) => k.split(" ").map((x) => `<kbd>${esc(x)}</kbd>`).join(" ");
  const table = (rows) => `<table class="ck-keys-t">${rows.map(([k, w]) => `<tr data-cd="shortcut" data-keys="${esc(k)}"><th>${kbd(k)}</th><td>${esc(w)}</td></tr>`).join("")}</table>`;
  const section = (id, heading, rows) => `<section class="ck-keys-sec" data-cd="shortcut-section" data-page="${esc(id)}">${heading}${table(rows)}</section>`;
  const mine = keyTables.get(page);
  const others = [...keyTables.entries()].filter(([id]) => id !== page);
  const body = `${mine ? section(page, `<h3 class="ck-keys-h">On this page: ${esc(mine.title)}</h3>`, mine.rows) : '<p class="ck-hint">This page has no keys of its own.</p>'}${section("everywhere", `<h3 class="ck-keys-h">${EVERYWHERE.title}</h3>`, EVERYWHERE.rows)}<h3 class="ck-keys-h">On the other pages</h3><div class="ck-keys-grid">${others.map(([id, t]) => section(id, `<h4>${esc(t.title)}</h4>`, t.rows)).join("")}</div>`;
  dialog({ id: "shortcuts", title: "Keyboard shortcuts", ok: false, wide: true, body });
}

const typing = (e) => !!(e.target.closest && e.target.closest("input, textarea, select, [contenteditable]"));
// A checkbox takes no typing: `?` and the keys of a page of products, projects and issues act from it, and Enter
// on it is its own.
const box = (e) => !!(e.target.matches && e.target.matches("input[type=checkbox]"));
const control = (e) => !!(e.target.closest && e.target.closest("a[href], button, [role=link], [role=button], [role=menuitem], [role=tab]"));

// What stands over the page, so that no key of the page or of a review acts under it: "dialog" for a dialog, one of
// the review's or the large diagram, under which ? does nothing either; "panel" for a popover, the feed or the
// settings, over which ? still opens the shortcuts; null for nothing.
function overPage() {
  if (dialogOpen() || document.querySelector(".modal-back, [data-cd=diagram-backdrop]")) return "dialog";
  if (menuOpen() || feedIs || settingsIs) return "panel";
  return null;
}

// Escape and ? are the shell's before any page sees them; a key the shell does not use goes on to the page.
window.addEventListener(
  "keydown",
  (e) => {
    if (e.key === "Escape") {
      let closed = escape() || closeSearch();
      if (!closed && settingsIs) {
        closeSettings();
        bar().querySelector("[data-cd=settings]").focus();
        closed = true;
      }
      if (!closed && feedIs) {
        closeFeed();
        bar().querySelector("[data-cd=menu]").focus();
        closed = true;
      }
      if (closed) {
        e.preventDefault();
        e.stopPropagation();
      }
      return;
    }
    if (e.key === "?" && !e.ctrlKey && !e.metaKey && !e.altKey && !(typing(e) && !box(e)) && overPage() !== "dialog") {
      e.preventDefault();
      e.stopPropagation();
      closeSettings();
      openShortcuts();
    }
  },
  true,
);

// On a page of products, projects and issues a key held down acts once, but for moving the cursor, and Enter on a
// focused control is that control's: the page's Enter, as opening the row of the cursor, needs the focus on no
// control. The keys of the reviews list act as they always did.
const MOVES = new Set(["j", "k", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"]);
document.addEventListener("keydown", (e) => {
  const ours = page !== "reviews";
  if (ours && e.repeat && !MOVES.has(e.key)) return;
  const handler = keyHandlers.get(page);
  const field = typing(e) && !(ours && box(e));
  if (!handler || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || field || overPage() || (ours && e.key === "Enter" && (control(e) || box(e)))) return;
  if (handler(e)) e.preventDefault();
});
