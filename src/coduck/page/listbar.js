// The list pattern: a search field above a card whose top row is a quiet bar, with the states of the list and their
// counts at the left and text buttons at the right that each open a small panel, a filter menu with its own search
// and counts or the sort; groups of rows that fold; the filters kept in the address; the counts of each choice
// taken through the other filters; the line of key hints and the cursor of j and k.
// Takes esc from state.js and the pieces and the dispatcher from ui.js. Offers listSearch, listBar, groupHtml,
// foldsOf, keysLine, readParams, writeParams, passes, counts, step, NO_PRODUCT, productKey, productChoices.
import { esc } from "./state.js";
import { IC, menu, closeMenu, closesOwn, matchesWords, on } from "./ui.js";

export { listSearch, listBar, groupHtml, foldsOf, keysLine, readParams, writeParams, passes, counts, step, NO_PRODUCT, productKey, productChoices };

// The product a row is under, as the Product facet and menus count it: its name, or NO_PRODUCT, the value "none" of
// the address, for a row whose product field is empty or names no product. No name of a thing can be "none".
const NO_PRODUCT = "none";
const productKey = (r) => (r.product && r.product.title != null ? r.product.name : NO_PRODUCT);

// The choices of a Product menu, from the counts by productKey: the products, then Under no product while a row is
// under none or it is the one chosen.
function productChoices(products, byProduct, chosen) {
  const list = products.map((p) => ({ value: p.name, label: p.title, n: byProduct.get(p.name) || 0 }));
  const none = byProduct.get(NO_PRODUCT) || 0;
  if (none || chosen === NO_PRODUCT) list.push({ value: NO_PRODUCT, label: "Under no product", n: none });
  return list;
}

// The specs of the bars drawn last, by id, so that a control reads the one its bar was drawn from.
const bars = new Map();
const folds = new Map();
let wired = false;

// The field above a list: what is typed goes to the onSearch of the bar of that id, or to o.onSearch for a list
// with no bar; o.cls replaces the class of the field's label, o.label its words for a reader.
const searches = new Map();
const listSearch = (id, value, placeholder, o) => {
  const opts = o || {};
  wire();
  if (opts.onSearch) searches.set(id, opts.onSearch);
  return `<label class="search ${opts.cls || "ck-lsearch"}">${IC.search}<input type="search" data-cd="list-search" data-do="list-search" data-bar="${esc(id)}" data-keep="search:${esc(id)}" value="${esc(value || "")}" placeholder="${esc(placeholder)}" aria-label="${esc(opts.label || placeholder)}" autocomplete="off" spellcheck="false"></label>`;
};

const clearTo = (m) => (Array.isArray(m.def) ? m.def : m.def != null ? [m.def] : []);
const sameSet = (a, b) => a.length === b.length && a.every((x) => b.includes(x));
const atDefault = (m, sort) => (sort ? (m.chosen || [])[0] === m.def : sameSet(m.chosen || [], clearTo(m)));

function menuButton(barId, m, sort) {
  const chosen = m.chosen || [];
  const labelOf = (v) => ((m.choices || []).find((c) => c.value === v) || { label: v }).label;
  let label = esc(m.label);
  if (sort) label = `${esc(m.label)}: ${esc(labelOf(chosen[0]))}`;
  else if (chosen.length === 1) label = esc(labelOf(chosen[0]));
  else if (chosen.length > 1) label = `${esc(m.label)} <span class="ck-lmenu-n">${chosen.length}</span>`;
  let pressed = !atDefault(m, sort);
  if (m.text != null) {
    label = m.text;
    pressed = !!m.on;
  }
  return `<button type="button" class="ck-lmenu${pressed ? " on" : ""}" data-cd="bar-menu" data-do="bar-menu" data-bar="${esc(barId)}" data-menu="${esc(m.id)}" aria-pressed="${pressed}" aria-haspopup="true" title="${esc(m.title || m.label)}">${label}${IC.down}</button>`;
}

// spec: id; states [{value, label, n, icon}] with state the one chosen, or count (HTML) where a list has no states;
// toggles [{id, label, n, on, icon, title}]; menus [menu]; sort (a menu with def, the sort Clear has no part in);
// onState(value), onToggle(id, on), onMenu(id, values), onSearch(text), onFold(group).
// A menu: id, label, title, head, placeholder, multi (stays open, several may be chosen), choices [{value, label,
// n, html, words}], chosen [values], def (the values Clear goes back to), text and on (the button's own words, as
// HTML, and whether it reads as chosen), add (the words of a row that adds what was typed).
function listBar(spec) {
  wire();
  bars.set(spec.id, spec);
  const left = spec.states
    ? spec.states.map((x) => `<button type="button" class="ck-lstate${x.value === spec.state ? " on" : ""}" data-cd="bar-state" data-do="bar-state" data-bar="${esc(spec.id)}" data-value="${esc(x.value)}" data-n="${x.n}" aria-pressed="${x.value === spec.state}">${x.icon || ""}${esc(x.label)}<span class="ck-lstate-n">${x.n}</span></button>`).join("")
    : `<span class="ck-lcount" data-cd="bar-count">${spec.count || ""}</span>`;
  const toggles = (spec.toggles || []).map((t) => `<button type="button" class="ck-ltoggle${t.on ? " on" : ""}" data-cd="bar-toggle" data-do="bar-toggle" data-bar="${esc(spec.id)}" data-toggle="${esc(t.id)}" data-n="${t.n}" aria-pressed="${!!t.on}" title="${esc(t.title || t.label)}">${t.icon || ""}${esc(t.label)}<span class="ck-ltoggle-n">${t.n}</span></button>`);
  const right = [...toggles, ...(spec.menus || []).map((m) => menuButton(spec.id, m, false)), spec.sort ? menuButton(spec.id, spec.sort, true) : ""].join("");
  return `<div class="ck-lbar" data-cd="list-bar" data-bar="${esc(spec.id)}"><div class="ck-lbar-l">${left}</div><span class="grow"></span><div class="ck-lbar-r">${right}</div></div>`;
}

function menuOf(barId, id) {
  const spec = bars.get(barId);
  if (!spec) return null;
  if (spec.sort && spec.sort.id === id) return { spec, m: spec.sort, sort: true };
  const m = (spec.menus || []).find((x) => x.id === id);
  return m ? { spec, m, sort: false } : null;
}

function panelRows(found, q) {
  const { m } = found;
  const shown = (m.choices || []).filter((c) => matchesWords(`${c.value} ${c.label} ${c.words || ""}`, q)).slice(0, 80);
  const rows = shown.map((c, i) => {
    const on = (m.chosen || []).includes(c.value);
    const mark = on ? IC.check : '<span class="pm-gap"></span>';
    return `<button type="button" class="tk-mi ck-bp-row${i === 0 ? " on" : ""}${on ? " is-on" : ""}" data-cd="ck-choice" data-value="${esc(c.value)}"${c.n != null ? ` data-n="${c.n}"` : ""} role="menuitemcheckbox" aria-checked="${on}">${mark}<span class="t">${c.html || esc(c.label)}</span>${c.n != null ? `<span class="ck-bp-n">${c.n}</span>` : ""}</button>`;
  });
  const exact = (m.choices || []).some((c) => c.value === q || c.label === q);
  if (m.add && q && !exact) rows.push(`<button type="button" class="tk-mi ck-bp-row${shown.length ? "" : " on"}" data-cd="ck-new">${IC.plus}<span class="t">${esc(m.add)} <b>${esc(q)}</b></span></button>`);
  if (!rows.length) rows.push('<div class="tk-cap" data-cd="ck-none">Nothing matches.</div>');
  return rows.join("");
}

const clearHtml = (found) => (!found.sort && !atDefault(found.m, false) ? '<button type="button" class="link" data-cd="ck-clear">Clear</button>' : "");

function openBarMenu(btn) {
  const { bar, menu: id } = btn.dataset;
  if (closesOwn(btn, id)) return;
  const found = menuOf(bar, id);
  if (!found) return;
  const { m, sort } = found;
  const title = m.head || (sort ? "Sort by" : `Filter by ${m.label.toLowerCase().replace(/s$/, "")}`);
  const find = sort ? "" : `<input class="tk-find" data-cd="ck-find" placeholder="${esc(m.placeholder || `Filter ${m.label.toLowerCase()}`)}" autocomplete="off" spellcheck="false">`;
  const foot = clearHtml(found);
  const panel = menu(btn, `<div class="ck-bp-h">${esc(title)}</div>${find}<div class="tk-mlist ck-bp-list">${panelRows(found, "")}</div><div class="ck-bp-foot"${foot ? "" : " hidden"}>${foot}</div>`, { id, cls: "wide ck-bpanel" });
  panel.dataset.bar = bar;
  const input = panel.querySelector("input");
  const list = panel.querySelector(".ck-bp-list");
  const redraw = () => {
    const now = menuOf(bar, id);
    if (!now || !panel.isConnected) return;
    list.innerHTML = panelRows(now, input ? input.value.trim() : "");
    const f = panel.querySelector(".ck-bp-foot");
    f.innerHTML = clearHtml(now);
    f.hidden = !f.innerHTML;
  };
  const choose = (b) => {
    const now = menuOf(bar, id);
    if (!b || !now) return;
    const v = b.dataset.cd === "ck-new" ? input.value.trim() : b.dataset.value;
    const chosen = now.m.chosen || [];
    const next = now.m.multi ? (chosen.includes(v) ? chosen.filter((x) => x !== v) : [...chosen, v]) : now.sort ? [v] : chosen.includes(v) ? clearTo(now.m) : [v];
    if (!now.m.multi) closeMenu();
    now.spec.onMenu(now.m.id, next);
    if (now.m.multi) {
      if (input && b.dataset.cd === "ck-new") input.value = "";
      redraw();
      if (input) input.focus();
    }
  };
  panel.addEventListener("click", (e) => {
    if (e.target.closest("[data-cd=ck-clear]")) {
      const now = menuOf(bar, id);
      closeMenu();
      if (now) now.spec.onMenu(now.m.id, clearTo(now.m));
      return;
    }
    choose(e.target.closest(".ck-bp-row"));
  });
  if (input) {
    input.addEventListener("input", redraw);
    input.addEventListener("keydown", (e) => {
      const all = [...list.querySelectorAll(".ck-bp-row")];
      const at = all.findIndex((x) => x.classList.contains("on"));
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const next = all[Math.max(0, Math.min(all.length - 1, at + (e.key === "ArrowDown" ? 1 : -1)))];
        for (const x of all) x.classList.toggle("on", x === next);
        if (next) next.scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter") {
        e.preventDefault();
        choose(all[at]);
      }
    });
  }
}

// A group of rows inside a card, as the issues of one state, whose head folds it. o: bar, value, label (HTML), n,
// noun (the word for one row, as issue), body (HTML of its rows).
function groupHtml(o) {
  const folded = foldsOf(o.bar).has(o.value);
  const count = `${o.n} ${o.n === 1 ? o.noun || "row" : `${o.noun || "row"}s`}`;
  return `<div class="ck-lgroup" data-cd="list-group" data-group="${esc(o.value)}" data-n="${o.n}"><div class="ck-lgroup-h" data-cd="group-head"><button type="button" class="ck-lgroup-fold" data-cd="group-fold" data-do="group-fold" data-bar="${esc(o.bar)}" data-group="${esc(o.value)}" aria-expanded="${!folded}" title="${folded ? "Unfold" : "Fold"} them">${folded ? IC.right : IC.down}${o.label}<span class="muted">${esc(count)}</span></button></div>${folded ? "" : o.body}</div>`;
}

// The groups of a bar folded since the page loaded.
function foldsOf(barId) {
  if (!folds.has(barId)) folds.set(barId, new Set());
  return folds.get(barId);
}

// The keys of a list, as [["j k", "move"], ["Enter", "opens the review"]], in one quiet line below its filters.
const keysLine = (pairs) => `<p class="ck-keys" data-cd="key-hints">${pairs.map(([keys, what]) => `${keys.split(" ").map((k) => `<kbd>${esc(k)}</kbd>`).join(" ")} ${esc(what)}`).join(' <span aria-hidden="true">·</span> ')}</p>`;

// The filters of this address, each named in defaults with the value it has when the address names none: a list
// for a filter that repeats, true or false for a flag written 1, else text.
function readParams(defaults) {
  const p = new URLSearchParams(location.search);
  const f = {};
  for (const [key, def] of Object.entries(defaults)) {
    if (Array.isArray(def)) f[key] = p.has(key) ? [...new Set(p.getAll(key).filter(Boolean))] : [...def];
    else if (typeof def === "boolean") f[key] = p.has(key) ? p.get(key) === "1" : def;
    else f[key] = p.has(key) ? p.get(key) : def;
  }
  return f;
}

// Writes into the address each filter that differs from its default, and nothing else of the query.
function writeParams(f, defaults) {
  const q = new URLSearchParams();
  for (const [key, def] of Object.entries(defaults)) {
    const v = f[key];
    if (Array.isArray(def)) {
      if (!sameSet(v || [], def)) for (const one of v) q.append(key, one);
    } else if (typeof def === "boolean") {
      if (!!v !== def) q.set(key, v ? "1" : "0");
    } else if (v != null && v !== def) q.set(key, v);
  }
  const query = q.toString();
  history.replaceState(history.state, "", `${location.pathname}${query ? `?${query}` : ""}${location.hash}`);
}

// Whether a row passes every filter but the one skipped; tests holds one test per filter, (row, f) => boolean.
const passes = (row, f, tests, skip) => Object.entries(tests).every(([facet, test]) => facet === skip || test(row, f));

// How many rows hold each value of a filter, among those that pass every other filter; valuesOf gives a row's
// values, one or a list.
function counts(list, f, tests, facet, valuesOf) {
  const n = new Map();
  for (const r of list) {
    if (!passes(r, f, tests, facet)) continue;
    for (const v of [].concat(valuesOf(r))) n.set(v, (n.get(v) || 0) + 1);
  }
  return n;
}

// Moves the cursor of j and k by one among rows, from the row marked aria-current, or onto the first or the last;
// gives the row it is on.
function step(list, by) {
  if (!list.length) return null;
  const at = list.findIndex((r) => r.getAttribute("aria-current") === "true");
  const next = list[at < 0 ? (by > 0 ? 0 : list.length - 1) : Math.max(0, Math.min(list.length - 1, at + by))];
  for (const r of list) if (r !== next) r.removeAttribute("aria-current");
  next.setAttribute("aria-current", "true");
  next.scrollIntoView({ block: "nearest" });
  return next;
}

function wire() {
  if (wired) return;
  wired = true;
  on("bar-state", (el, e) => {
    const spec = e.type === "click" && bars.get(el.dataset.bar);
    if (spec && spec.onState) spec.onState(el.dataset.value);
  });
  on("bar-toggle", (el, e) => {
    const spec = e.type === "click" && bars.get(el.dataset.bar);
    if (spec && spec.onToggle) spec.onToggle(el.dataset.toggle, el.getAttribute("aria-pressed") !== "true");
  });
  on("bar-menu", (el, e) => {
    if (e.type === "click") openBarMenu(el);
  });
  on("list-search", (el, e) => {
    if (e.type !== "input") return;
    const spec = bars.get(el.dataset.bar);
    const fn = searches.get(el.dataset.bar) || (spec && spec.onSearch);
    if (fn) fn(el.value);
  });
  on("group-fold", (el, e) => {
    if (e.type !== "click") return;
    const set = foldsOf(el.dataset.bar);
    if (set.has(el.dataset.group)) set.delete(el.dataset.group);
    else set.add(el.dataset.group);
    const spec = bars.get(el.dataset.bar);
    if (spec && spec.onFold) spec.onFold(el.dataset.group);
  });
}
