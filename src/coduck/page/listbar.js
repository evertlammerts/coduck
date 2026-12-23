// The list pattern: a search field above a card whose top row is a quiet bar, with the states of the list and their
// counts at the left and text buttons at the right that each open a small panel, a filter menu with its own search
// and counts or the sort; the facets in a panel at the left that folds, rules 174 to 176; the two sections Starred
// and Everything else with their pagers, rule 177; the filters kept in the address; the counts of each choice taken
// through the other filters; the line of key hints and the cursor of j and k. Rows can be checked: a box on each row
// and one for every row the filters keep, and while a row is checked the bar says how many and offers the actions on
// them in the place of its filters, each pick one commit with its Undo. The control at the end of a bar pins the view
// of its page, rules 143 to 151d and 184; a pinned view is unpinned with its Undo and renamed in its dialog here, on
// Home and at its list alike, rules 7.1 to 7.6. The search field of a list whose view says so takes a filter, rule
// 973: the server alone reads the text, and the field shows the rows of the text it took last and, under it, the
// server's words for a text it refuses. Issues and the inbox give it, rule 974, and Home shows the copy of a text
// that the server refuses for a pinned view. An ask that fails is no answer and takes the place of none.
// Takes esc and plural from state.js, the pieces, the dispatcher, the commit of many changes and its turn from ui.js,
// and change, below, the pinned views, the names that a filter keeps and newest from things.js. Offers listSearch,
// filtered, filterKept, filterAgain, filterRead, filterEmpty, filterCopy, listBar, listFacets, facetsFolded,
// listSections, pageOf, PER, keysLine, readParams, queryOf, writeParams, pinnedViews, pinnedOf, viewPin,
// viewPinClicked, viewUnpin, viewPencil, viewRenameClicked, viewsOff, passes, counts, step, NO_PRODUCT, NO_PROJECT,
// productKey, productChoices, rowCheck, selectAll, checked, toggleCheck, clearChecks, openAction, stateAction,
// labelAction, projectAction, parentAction.
import { esc, plural, cssEsc } from "./state.js";
import { IC, MOST, ISSUE_STATES, MEANS, look, dot, num, isOpen, productWords, help, empty, menu, closeMenu, closesOwn, matchesWords, on, toast, dialog, closeDialog, dialogOpen, formError, failed, commit, pending, inTurn, copy } from "./ui.js";
import { change, below, views, viewHref, pinView, renameView, unpinView, drawn, matching, newest } from "./things.js";

export { listSearch, filtered, filterKept, filterAgain, filterRead, filterEmpty, filterCopy, listBar, listFacets, facetsFolded, listSections, pageOf, PER, keysLine, readParams, queryOf, writeParams, pinnedViews, pinnedOf, viewPin, viewPinClicked, viewUnpin, viewPencil, viewRenameClicked, viewsOff, passes, counts, step, NO_PRODUCT, NO_PROJECT, productKey, productChoices, rowCheck, selectAll, checked, toggleCheck, clearChecks, openAction, stateAction, labelAction, projectAction, parentAction };

// The product a row is under, as the Product facet and menus count it: its name, or NO_PRODUCT, the value "none" of
// the address, for a row whose product field is empty or names no product. No name of a thing can be "none".
const NO_PRODUCT = "none";
const productKey = (r) => (r.product && r.product.title != null ? r.product.name : NO_PRODUCT);
// The value of the Project facet of the rows in no project, as the address writes it.
const NO_PROJECT = "none";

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
let wired = false;

// ==== the rows checked

// The names checked on each bar since the page loaded, and the box clicked last, where a run checked with Shift
// starts.
const picks = new Map();
// What each bar selects from, as drawn last: rows, the names of the rows the filters show, each with a box, in the
// order they stand on the page; all, those that Select all takes; actions(names), the actions on the names checked;
// onSelect(), which draws the view again. And the actions on the rows checked now, none while none is.
const selects = new Map();
const acts = new Map();
function picked(barId) {
  if (!picks.has(barId)) picks.set(barId, { names: new Set(), last: null });
  return picks.get(barId);
}

// Every draw of a list whose rows can be checked comes here, through selectAll, whether a row is checked or not: a
// row that the filters no longer show is no longer checked, the actions are those on the rows checked now, and an
// open panel of the bar draws its choices again from them, or closes when no row is checked.
function selecting(barId, sel) {
  selects.set(barId, sel);
  const shown = new Set(sel.rows);
  const p = picked(barId);
  for (const name of [...p.names]) if (!shown.has(name)) p.names.delete(name);
  acts.set(barId, p.names.size ? sel.actions(checked(barId)) : []);
  refreshPanel(barId);
  queueMicrotask(() => paintChecks(barId));
}

// The boxes of a bar as the names checked say, the rows they stand in marked, and Select all mixed where some are.
function paintChecks(barId) {
  const p = picked(barId);
  const of = `[data-bar="${CSS.escape(barId)}"]`;
  for (const box of document.querySelectorAll(`[data-cd=row-check]${of}`)) {
    const on = p.names.has(box.dataset.name);
    if (box.checked !== on) box.checked = on;
    const row = box.closest(".ck-row, .ck-line, .board-card, .inbox-row");
    if (row) row.classList.toggle("ck-checked", on);
  }
  for (const all of document.querySelectorAll(`[data-cd=select-all]${of}`)) all.indeterminate = all.classList.contains("mixed");
}

// The names checked on a bar, in the order their rows stand on the page.
function checked(barId) {
  const sel = selects.get(barId);
  const p = picked(barId);
  return sel ? sel.rows.filter((name) => p.names.has(name)) : [...p.names];
}

function toggleCheck(barId, name) {
  const p = picked(barId);
  if (!p.names.delete(name)) p.names.add(name);
  p.last = name;
  const sel = selects.get(barId);
  if (sel) sel.onSelect();
}

function clearChecks(barId) {
  const p = picked(barId);
  p.names.clear();
  p.last = null;
  const sel = selects.get(barId);
  if (sel) sel.onSelect();
}

// The box of a row, which checks it; title is what it says on hover.
const rowCheck = (barId, name, title) =>
  `<input type="checkbox" class="ck-check" data-cd="row-check" data-do="row-check" data-bar="${esc(barId)}" data-name="${esc(name)}"${picked(barId).names.has(name) ? " checked" : ""} aria-label="Select ${esc(name)}" title="${esc(title || "Select it, to act on several at once (x)")}">`;

// The box that checks every row the filters show, for a list whose rows are sel (as selects holds it): checked when
// every one is, mixed when some row is, and disabled when none shows. A view whose list draws no box, as an empty
// board, still calls it, with no rows, so that what was checked and an open panel of its actions go.
function selectAll(barId, sel) {
  wire();
  selecting(barId, sel);
  const p = picked(barId);
  const every = sel.all.length > 0 && sel.all.every((name) => p.names.has(name));
  const mixed = !every && p.names.size > 0;
  return `<input type="checkbox" class="ck-check ck-all${mixed ? " mixed" : ""}" data-cd="select-all" data-do="select-all" data-bar="${esc(barId)}"${every ? " checked" : ""}${sel.all.length ? "" : " disabled"} aria-label="Select every row the filters show" title="Select every row the filters show">`;
}

// The field above a list: what is typed goes to the onSearch of the bar of that id, or to o.onSearch for a list
// with no bar; o.cls replaces the class of the field's label, o.label its words for a reader. With o.filter the field
// takes a filter, rule 973, and what is typed goes to the server: the question mark at its right end, the note under
// it and the line of the count are drawn with it, the note at once where the text of the list is refused.
const searches = new Map();
const listSearch = (id, value, placeholder, o) => {
  const opts = o || {};
  wire();
  if (opts.onSearch) searches.set(id, opts.onSearch);
  const bar = `data-bar="${esc(id)}"`;
  const input = (more) => `<input type="search" data-cd="list-search" data-do="list-search" ${bar} data-keep="search:${esc(id)}" value="${esc(value || "")}" placeholder="${esc(placeholder)}" aria-label="${esc(opts.label || placeholder)}" autocomplete="off" spellcheck="false"${more}>`;
  if (!opts.filter) return `<label class="search ${opts.cls || "ck-lsearch"}">${IC.search}${input("")}</label>`;
  const x = fieldOf(id, opts.filter);
  const refusal = opts.filter.held().refusal;
  if (refusal) {
    x.refusal = refusal;
    x.shows = true;
  }
  x.invalid = x.shows && !x.refusal.failed;
  x.noted = x.shows ? noteHtml(x) : "";
  const described = `${x.invalid ? ' aria-invalid="true"' : ""}${x.shows ? ` aria-describedby="${noteId(id)}"` : ""}`;
  return (
    `<label class="search ${opts.cls || "ck-lsearch"} ck-filter${x.invalid ? " filter-refused" : ""}" data-cd="filter-box" ${bar}><span class="filter-q">${IC.search}</span><span class="filter-bad">${IC.alert}</span>${input(described)}<button type="button" class="ck-help filter-help" data-cd="filter-help" data-do="filter-help" ${bar} aria-haspopup="dialog" aria-expanded="false" aria-label="${HOW}" title="${HOW}">?</button></label>` +
    `<div class="filter-note" id="${noteId(id)}" data-f="filter-note" ${bar} role="status"${x.shows ? ' data-cd="filter-note"' : ""}>${x.noted}</div>` +
    `<span class="ck-unseen" data-cd="filter-count" ${bar} role="status"></span>`
  );
};

// ==== the search field as a filter field, rule 973
//
// The page holds no rule of the language: the server reads the text, and all that the page knows of a mistake is the
// words and the place that the server gave. At every change of the text the field asks the route for the names that
// the text keeps; a text of blanks alone is not asked and keeps every row. A text is taken when the server answers
// with names: the view then holds it as the text of its list, with its rows and its address. A text is refused when
// the server answers with words and a place: the rows and the address stay those of the text taken last, and the note
// under the field says the refusal once the text stood still for STILL_MS, or at Enter; while a note shows, each
// refusal takes the place of the one before as it comes, and the note goes when a text is taken. An answer that a
// later change of the text overtook is dropped unseen.

// The milliseconds from an ask without an answer to its mark, and from the last change of the text to the note of a
// refusal and to the line that says the count.
const ASKING_MS = 300;
const STILL_MS = 1000;
// How much of the text the copy in the note shows around the place of the mistake, in characters.
const BEFORE = 30;
const AFTER = 20;
const HOW = "How to filter";
const NO_VIEW = "The text in the field is no filter, so there is no view to pin";
// What the note says of a text whose request the server could not read, for the status that says so.
const TOO_LONG = "it is too long for a request";
// The status of a read that the server refuses while it cannot read the state repository: no filter is refused
// with it, since one that is no filter is refused before anything is read.
const UNREADABLE = 409;
// The room that a popover keeps to the edge of the window, in pixels, as placed of ui.js keeps it.
const EDGE = 8;
// The most characters that the query of a pinned view holds, as the pins take it (pins.QUERY_LENGTH).
const PIN_QUERY = 2000;
// The statuses of a failed ask that the page keeps as the route's own answer, as matching of things.js keeps them,
// so that the text is not asked again until main, the comments or the pins move.
const KEPT = [404, 414];

// An ask that failed, held as a refusal is and shown by the same times: the words of the failure, alone as failure
// and in the sentence of the note as words, and no place, so no copy. again says whether a later ask can pass: one
// that the server did not answer, one that it answered with a failure of its own, and one that it refused as it
// refuses every read while the state repository cannot be read, can; any other the request itself causes, as a
// text too long for its line, and cannot. kept says whether the page keeps the failure as an answer: a list whose
// own text failed so is not asked again with its rows, where every other failure of that text is.
function unasked(text, err) {
  const failure = err.status === 414 ? TOO_LONG : err.message;
  return { text, words: `CoDuck could not ask about this text: ${failure}.`, failure, place: 0, failed: true, again: !err.status || err.status >= 500 || err.status === UNREADABLE, kept: KEPT.includes(err.status) };
}

// What the server answers for the text of a list of a kind, {text, names, refusal}: the names that the text keeps,
// as a set, null for a text of blanks alone, which is not asked; or the refusal, {text, words, place}, with no name
// kept. An ask that fails, which the server answers with neither, fails no read with it: it is held as a refusal
// is, with no name kept, and its refusal, as unasked gives it, says failed.
async function filtered(kind, text) {
  if (!text.trim()) return { text, names: null, refusal: null };
  try {
    return { text, names: new Set(await matching(kind, text)), refusal: null };
  } catch (err) {
    return { text, names: new Set(), refusal: err.status === 400 ? { text, words: err.message, place: (err.body && err.body.place) || 0 } : unasked(text, err) };
  }
}

// A failure never takes the place of an answer: what a view holds for a text once a read answered got for it,
// where it held was. That is got, but where got is a failure and was is what the server answered for the same
// text, its names or its refusal, which then stays, with its rows, until an ask of the text is answered.
const filterKept = (was, got) => (got.refusal && got.refusal.failed && was && was.text === got.text && !(was.refusal && was.refusal.failed) ? was : got);

// The filter fields by the id of their bar. o is what the view gives as filter: kind, the kind of thing the list
// holds; text(), the text of the list, as its address holds it; held(), what the server answered for that text, as
// filtered gives it; take(text, names), which makes a text the list's, with the names it keeps, null for no text;
// rows(), the element that holds the rows; shown(), how many rows the list shows; marked(), which draws what
// follows the note and is no row, as the control that pins the view; view(), where the list pins views, the name
// of the pinned view whose filters the list shows, or null; and leaves, true for a field that Enter and
// Escape leave, as that of the inbox, rule 974. Of each field: refusal, of the text answered last where the server
// refused it or could not be asked; shows, whether the note shows; invalid, whether the note that shows says a
// refusal, and not that the server could not be asked; answered, whether the text of the field was taken; eager,
// whether Enter was pressed on it; parting, whether Enter was pressed, in a field that it leaves, on a text whose
// answer had not come, and the reader neither changed the text nor left the field since, so that the field is left
// once that text is taken; rested, whether it stood still for STILL_MS; and the two timers.
const fields = new Map();
function fieldOf(id, o) {
  if (!fields.has(id)) fields.set(id, { id, ask: newest((text) => filtered(o.kind, text)), refusal: null, shows: false, invalid: false, noted: "", answered: true, eager: false, parting: false, rested: true, still: 0, pulse: 0 });
  const x = fields.get(id);
  x.o = o;
  return x;
}
const noteId = (id) => `filter-note-${id}`;
const partOf = (x, hook) => document.querySelector(`[data-cd="${hook}"][data-bar="${cssEsc(x.id)}"]`);
const noteOf = (x) => document.getElementById(noteId(x.id));

// Whether the note of the field of a bar says that its text is no filter, so that its view draws what is off
// meanwhile. A note that says that the server could not be asked says nothing of the text.
const filterRefused = (id) => fields.has(id) && fields.get(id).invalid;
// What the server answered last for the text of the list of a bar where it refused that text or could not be
// asked about it, or null: under either the list shows no row.
const ownRefusal = (id) => (fields.has(id) ? fields.get(id).o.held().refusal : null);

// The text of the field changed: the timers start anew, and the text is asked, or taken at once where it is empty.
function typed(x, el) {
  const text = el.value;
  clearTimeout(x.still);
  clearTimeout(x.pulse);
  x.eager = false;
  x.parting = false;
  x.rested = false;
  x.answered = false;
  say(x, "");
  x.still = setTimeout(() => {
    x.rested = true;
    settled(x);
  }, STILL_MS);
  if (!text.trim()) {
    x.ask.drop();
    asking(x, false);
    return taken(x, text, null);
  }
  x.pulse = setTimeout(() => asking(x, true), ASKING_MS);
  return answer(x, text);
}

// The answer of the text that the field holds. An ask that failed takes the place of no answer here either: where
// the list holds what the server answered for that very text, the text is taken, or refused, as the list holds it.
async function answer(x, text) {
  const asked = await x.ask(text);
  if (!asked) return;
  const got = filterKept(x.o.held(), asked);
  clearTimeout(x.pulse);
  asking(x, false);
  if (!got.refusal) return taken(x, text, got.names);
  x.refusal = got.refusal;
  x.parting = false;
  if (x.shows || x.eager || x.rested) note(x, true);
}

// A text is taken: the note goes, and the view draws the rows of the text and writes its address. Where Enter was
// pressed on the text before its answer came, in a field that Enter leaves, the field is left now, as Enter leaves
// it on a text that was taken already.
function taken(x, text, names) {
  const el = x.parting && partOf(x, "list-search");
  x.refusal = null;
  x.answered = true;
  x.parting = false;
  note(x, false);
  x.o.take(text.trim(), names);
  if (x.rested) settled(x);
  if (el && el === document.activeElement) el.blur();
}

// What the page says of a text once it stood still: its refusal, or how many rows the list shows.
function settled(x) {
  const el = partOf(x, "list-search");
  if (x.refusal && el && el.value === x.refusal.text) note(x, true);
  else if (x.answered) say(x, shownWords(x.o.shown(), x.o.kind));
}
const shownWords = (n, kind) => `${n || "No"} ${n > 1 ? `${kind}s` : kind} shown`;

function say(x, words) {
  const line = partOf(x, "filter-count");
  if (line && line.textContent !== words) line.textContent = words;
}

// The mark of an ask that waits: on the box of the field, and on the rows, which are busy meanwhile.
function asking(x, on) {
  const box = partOf(x, "filter-box");
  const rows = x.o.rows();
  if (box && on) box.dataset.state = "asking";
  else if (box) delete box.dataset.state;
  if (rows && on) rows.setAttribute("aria-busy", "true");
  else if (rows) rows.removeAttribute("aria-busy");
}

// The note shown with the refusal held, or taken away: the field is described by it while it shows. While it says
// a refusal the field is invalid, with the border and the sign of a warning, and the view draws what follows that
// when it comes and when it goes; a note that says that the server could not be asked marks nothing, since it says
// nothing of the text. It is drawn by itself and draws no row. Its element stands in the page empty while no note
// shows, so that a screen reader hears what comes into it.
function note(x, shows) {
  const was = x.shows;
  const marked = x.invalid;
  x.shows = shows;
  x.invalid = shows && !x.refusal.failed;
  const box = partOf(x, "filter-box");
  const el = partOf(x, "list-search");
  const slot = noteOf(x);
  const html = shows ? noteHtml(x) : "";
  if (box && el && slot && (was !== shows || x.noted !== html)) {
    x.noted = html;
    box.classList.toggle("filter-refused", x.invalid);
    slot.innerHTML = html;
    if (shows) {
      slot.dataset.cd = "filter-note";
      el.setAttribute("aria-describedby", slot.id);
    } else {
      delete slot.dataset.cd;
      el.removeAttribute("aria-describedby");
    }
    if (x.invalid) el.setAttribute("aria-invalid", "true");
    else el.removeAttribute("aria-invalid");
  }
  if (marked !== x.invalid) x.o.marked();
}

// The copy of the text that was asked, with the character at the place of the mistake marked, an empty cell where
// the place is past the end: at most BEFORE characters before it and AFTER after it, an ellipsis at an end that is
// cut. A character counts once, as the server counts it, also one that a string holds as two units. A refusal
// without a place has no copy.
function filterCopy(r) {
  if (!r.place) return "";
  const chars = Array.from(r.text);
  const at = r.place - 1;
  const from = Math.max(0, at - BEFORE);
  const to = Math.min(chars.length, at + 1 + AFTER);
  const cut = (yes) => (yes ? "…" : "");
  return `${cut(from > 0)}${esc(chars.slice(from, at).join(""))}<span class="filter-at" data-cd="filter-at" data-place="${r.place}">${esc(chars[at] || "")}</span>${esc(chars.slice(at + 1, to).join(""))}${cut(to < chars.length)}`;
}

// The copy in the note of a field, where a click on it selects the marked character in the field.
function echoHtml(x, r) {
  const copy = filterCopy(r);
  return copy ? `<button type="button" class="filter-echo" data-cd="filter-echo" data-do="filter-echo" data-bar="${esc(x.id)}" title="Select this place in the field">${copy}</button>` : "";
}

// Whose rows the list shows, for the note: those of its text, or none while the server refuses its own text, as
// at an address written by hand, or could not be asked about it. Of a text that could not be asked the sentence
// says what the page does: the view asks the text of its list again with its rows at every read, but where the
// page keeps the failure as an answer; where the note is about another text, typed since, it names the text of
// the list. Of a refused text of a pinned view it names the view and how to mend it: unpin, mend, pin again.
function whoseRows(x) {
  const own = x.o.held().refusal;
  const text = x.o.text();
  if (!own) return text ? `The rows are still those of <code>${esc(text)}</code>.` : "The rows are still those without a text.";
  if (own.failed) {
    const it = x.refusal.text === own.text ? "it" : `<code>${esc(own.text)}</code>`;
    return own.kept ? `No row shows, since CoDuck cannot ask about ${it}.` : `No row shows until CoDuck can ask about ${it}; it asks again by itself.`;
  }
  const view = x.o.view ? x.o.view() : null;
  return view ? `No row shows: the view ${esc(view)} holds a text that is no filter. Unpin it with Pinned, then mend the text and pin it again.` : "No row shows: this address holds a text that is no filter.";
}

// The note: the words of the refusal as they came, the copy with its mark, whose rows the list shows, and the
// actions, of which the first does what Escape does. The sentence on quotes and How to filter are about writing a
// filter, so the note of an ask that failed, which says nothing of the text, has neither.
function noteHtml(x) {
  const r = x.refusal;
  const bar = `data-bar="${esc(x.id)}"`;
  const text = x.o.held().refusal ? "" : x.o.text();
  const undo = text ? `Put <code>${esc(text)}</code> back` : "Empty the field";
  const quotes = r.failed ? "" : " To search for a text as it is written, put it in quotes.";
  const how = r.failed ? "" : `<span aria-hidden="true">·</span><button type="button" class="link" data-cd="filter-how" data-do="filter-how" ${bar}>${HOW}</button>`;
  return (
    `<p class="ck-hint warn filter-words" data-cd="filter-words">${esc(r.words)}</p>${echoHtml(x, r)}` +
    `<p class="ck-hint filter-shows" data-cd="filter-shows">${whoseRows(x)}${quotes}</p>` +
    `<p class="filter-acts"><button type="button" class="link" data-cd="filter-back" data-do="filter-back" ${bar} title="Escape does the same">${undo}</button>${how}</p>`
  );
}

// Escape, and the first action of the note: while the text of the field is refused or could not be asked, whether
// its note shows yet or not, and while a note shows, over a list that has a text, the field gets that text back
// and the note goes, with the rows as they are; else the field is emptied, which takes the empty text. So Escape
// does the same in the second before the note of a refusal as after it.
function back(x, el) {
  const refused = x.shows || (x.refusal && el.value === x.refusal.text);
  const text = refused && !x.o.held().refusal ? x.o.text() : "";
  if (!text) {
    if (!el.value) return;
    el.value = "";
    return typed(x, el);
  }
  clearTimeout(x.still);
  clearTimeout(x.pulse);
  x.ask.drop();
  asking(x, false);
  el.value = text;
  x.refusal = null;
  x.eager = false;
  x.parting = false;
  x.rested = true;
  x.answered = true;
  note(x, false);
}

// A view that read its rows again asks again a text of the field that could not be asked, as every read that failed
// is read again once the server answers, where a later ask can pass: a failure that the text itself causes is not
// asked again, since it would fail at every read and each failure would make the page read again. The text of the
// list is not asked here: the view asks it with its rows, at every read.
function filterAgain(id) {
  const x = fields.get(id);
  const el = x && partOf(x, "list-search");
  if (el && x.refusal && x.refusal.again && el.value === x.refusal.text && el.value !== x.o.text()) answer(x, el.value);
}

// A view tells its field after each read of the names of the text of its list, so that the note comes and goes
// with the draw of that read. While the field holds that text, the note says what the read answered for it: its
// refusal, or that it could not be asked, as at an address written by hand, at once and with no wait, and nothing
// once the server took the text. While the field holds another text, typed since, the note stays the field's own,
// and is drawn again where it shows, since it says whose rows the list shows.
function filterRead(id) {
  const x = fields.get(id);
  const el = x && partOf(x, "list-search");
  if (!el) return;
  const refusal = x.o.held().refusal;
  if (el.value !== x.o.text()) {
    if (x.shows) note(x, true);
  } else if (refusal) {
    x.refusal = refusal;
    note(x, true);
  } else if (x.refusal && x.refusal.text === el.value) {
    x.refusal = null;
    x.answered = true;
    note(x, false);
  }
}

// The field of a bar emptied by its view, as by the chip of its text: the empty text is taken at once, as where the
// reader empties the field, and the view draws its list without a text.
function filterEmpty(id) {
  const x = fields.get(id);
  const el = x && partOf(x, "list-search");
  if (!el) return;
  el.value = "";
  typed(x, el);
}

// The lines of the panel behind the question mark, for a list of issues: what to type, each a framed example that a
// click adds to the field (true) or a pattern, whose names are the reader's own, and what it keeps, as HTML. DAY
// stands for the first day of the month now, in UTC.
const LINES = [
  [[["label:core", false]], "carries the label core"],
  [[["label:core,p1", false]], "carries one of the two; <code>label:core label:p1</code> carries both"],
  [[["-label:core", false]], "does not carry it; <code>NOT</code> before a term says the same"],
  [[["no:label", true], ["has:twin", true]], "has no label; is paired with an issue on GitHub"],
  [[["is:open", true], ["is:closed", true], ["is:blocked", true]], "open; closed; an issue that blocks it is open"],
  [[['state:todo,"in progress"', true]], "in one of the two states"],
  [[["project:3", false], ["parent:412", false]], "a thing by its name or by its id"],
  [[["(no:label OR no:assignee) is:open", true]], "side by side is \"and\"; <code>OR</code> and parentheses as written"],
  [[["created:>=DAY", true]], "made on that day or after; <code>updated:DAY..DAY21</code> is a range"],
  [[['"list bar"', false]], "these words together; quotes also make words of what a filter would read, and inside them a quote is written <code>\\\"</code>"],
];
// What a condition of a list of issues names, as the server's table of an issue has them.
const NAMED = ["assignee", "author", "blocked-by", "blocks", "child", "created", "is", "label", "milestone", "parent", "product", "project", "pull-request", "review", "state", "twin", "updated"];
const DOCS = "coduck docs filters";

function panelHtml() {
  const day = `${new Date().toISOString().slice(0, 8)}01`;
  const dated = (text) => text.replace("DAY21", `${day.slice(0, 8)}21`).replaceAll("DAY", day);
  const one = ([text, framed]) => (framed ? `<button type="button" class="filter-example" data-cd="filter-example" data-text="${esc(dated(text))}" title="Add it to the field"><code>${esc(dated(text))}</code></button>` : `<code>${esc(text)}</code>`);
  const lines = LINES.map(([what, keeps]) => `<div class="filter-line"><span class="filter-what">${what.map(one).join("")}</span><span class="filter-keeps">${dated(keeps)}</span></div>`).join("");
  const names = NAMED.map((name) => `<code data-cd="filter-attribute">${esc(name)}</code>`).join(", ");
  return (
    `<div class="ck-bp-h" data-cd="filter-heading">${HOW}</div><div class="filter-help-body"><p class="ck-hint">Words keep the issues whose name or title holds each of them. A filter says more:</p>${lines}` +
    `<p class="ck-hint">A condition names one of: ${names}. The whole language: <button type="button" class="ck-namecopy" data-cd="filter-docs" data-text="${DOCS}" title="Copy the command"><code class="ck-namebox">${DOCS}</code>${IC.copy}</button></p>` +
    `<p class="ck-hint">The filter joins the state and the filters at the left by "and". A click on a framed example adds it to the field.</p></div>`
  );
}

// The panel opens at a click on the question mark, or at Enter on it, and never on hover, since it holds buttons: a
// dialog under the field, which Escape and a press outside close as every popover. Its right edge stands at the
// right edge of the field where the panel stands inside the window so; where it does not, as under a field that is
// narrower than the panel and stands at the left of the page, its left edge stands at the left edge of the field,
// as far as the window has room, which is where menu puts it. A click on a framed example adds it to the text of
// the field, after one blank where the field holds a text, and closes the panel.
function openPanel(x) {
  const btn = partOf(x, "filter-help");
  if (!btn || closesOwn(btn, "filter-help")) return;
  const under = partOf(x, "filter-box").getBoundingClientRect();
  const panel = menu(btn, panelHtml(), { id: "filter-help", cls: "wide filter-panel", at: under });
  panel.dataset.cd = "filter-panel";
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", HOW);
  const left = under.right - panel.offsetWidth;
  if (left >= EDGE) panel.style.left = `${left}px`;
  btn.setAttribute("aria-expanded", "true");
  const closed = new MutationObserver(() => {
    if (panel.isConnected) return;
    closed.disconnect();
    const now = partOf(x, "filter-help");
    if (now) now.setAttribute("aria-expanded", "false");
  });
  closed.observe(panel.parentElement, { childList: true });
  panel.addEventListener("click", (e) => {
    const docs = e.target.closest("[data-cd=filter-docs]");
    const example = e.target.closest("[data-cd=filter-example]");
    const el = partOf(x, "list-search");
    if (docs) copy(docs.dataset.text);
    if (!example || !el) return;
    closeMenu();
    el.value = el.value.trim() ? `${el.value.replace(/\s+$/, "")} ${example.dataset.text}` : example.dataset.text;
    el.focus();
    typed(x, el);
  });
  panel.querySelector("button").focus();
}

function wireFilters() {
  const fieldAt = (el) => fields.get(el.dataset.bar);
  on("filter-help", (el, e) => {
    if (e.type === "click" && fieldAt(el)) openPanel(fieldAt(el));
  });
  on("filter-how", (el, e) => {
    if (e.type === "click" && fieldAt(el)) openPanel(fieldAt(el));
  });
  on("filter-back", (el, e) => {
    const x = e.type === "click" && fieldAt(el);
    const field = x && partOf(x, "list-search");
    if (!field) return;
    back(x, field);
    field.focus();
  });
  // The place is selected by the units of the field's text, where a character may be two.
  on("filter-echo", (el, e) => {
    const x = e.type === "click" && fieldAt(el);
    const field = x && partOf(x, "list-search");
    if (!field || !x.refusal) return;
    const chars = Array.from(x.refusal.text);
    const start = chars.slice(0, x.refusal.place - 1).join("").length;
    const end = start + (chars[x.refusal.place - 1] || "").length;
    field.focus();
    field.setSelectionRange(Math.min(start, field.value.length), Math.min(end, field.value.length));
  });
  // Enter shows the refusal of the text at once, also one that is answered after the key. Escape is the page's own
  // in such a field, so that no browser empties it beside: the shell took it before where it closed something. In
  // a field that the keys leave, rule 974, Escape leaves it after that, and Enter leaves it on a text that was
  // taken: at once, or, on a text whose answer has not come, when the answer takes it, since until then a key
  // typed is meant for the field. Enter on a text that is refused or could not be asked stays in the field.
  const fieldIn = (el) => (el.matches && el.matches("[data-cd=list-search]") ? fields.get(el.dataset.bar) : null);
  document.addEventListener("keydown", (e) => {
    const el = e.target;
    const x = fieldIn(el);
    if (!x || e.isComposing || e.keyCode === 229) return;
    if (e.key === "Enter") {
      x.eager = true;
      if (x.refusal && el.value === x.refusal.text) note(x, true);
      else if (x.o.leaves && x.answered) el.blur();
      else if (x.o.leaves) x.parting = true;
    } else if (e.key === "Escape") {
      e.preventDefault();
      back(x, el);
      if (x.o.leaves) el.blur();
    }
  });
  // A reader who left the field after Enter, by a click or a key, and came back to it means to type again.
  document.addEventListener("focusout", (e) => {
    const x = fieldIn(e.target);
    if (x) x.parting = false;
  });
}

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
// select, for a list whose rows can be checked: {rows, all, onSelect} as selects holds them, and actions(names), the
// actions on the names checked, in the order they stand;
// tail, HTML at the right end while no row is checked;
// onState(value), onToggle(id, on), onMenu(id, values), onSearch(text).
// A menu: id, label, title, head, placeholder, multi (stays open, several may be chosen), choices [{value, label,
// n, html, words}], chosen [values], def (the values Clear goes back to), text and on (the button's own words, as
// HTML, and whether it reads as chosen), add (the words of a row that adds what was typed).
// An action, a menu while rows are checked: id, label, head, placeholder, n (how many rows it acts on), choices
// [{value, label, html, words, has}], has being how many of the rows have the choice, keep (stays open after a pick),
// add, run(begin) (where the view runs its writes in turn, or none), and pick(value, state, made), state being
// "true", "mixed" or "false" as the choice shows, which writes and gives the promise of its write.
function listBar(spec) {
  wire();
  bars.set(spec.id, spec);
  const sel = spec.select || null;
  const all = sel ? selectAll(spec.id, sel) : "";
  const n = sel ? picked(spec.id).names.size : 0;
  let left = spec.states
    ? spec.states.map((x) => `<button type="button" class="ck-lstate${x.value === spec.state ? " on" : ""}" data-cd="bar-state" data-do="bar-state" data-bar="${esc(spec.id)}" data-value="${esc(x.value)}" data-n="${x.n}" aria-pressed="${x.value === spec.state}">${x.icon || ""}${esc(x.label)}<span class="ck-lstate-n">${x.n}</span></button>`).join("")
    : `<span class="ck-lcount" data-cd="bar-count">${spec.count || ""}</span>`;
  const toggles = (spec.toggles || []).map((t) => `<button type="button" class="ck-ltoggle${t.on ? " on" : ""}" data-cd="bar-toggle" data-do="bar-toggle" data-bar="${esc(spec.id)}" data-toggle="${esc(t.id)}" data-n="${t.n}" aria-pressed="${!!t.on}" title="${esc(t.title || t.label)}">${t.icon || ""}${esc(t.label)}<span class="ck-ltoggle-n">${t.n}</span></button>`);
  let right = [...toggles, ...(spec.menus || []).map((m) => menuButton(spec.id, m, false)), spec.sort ? menuButton(spec.id, spec.sort, true) : "", spec.tail || ""].join("");
  // M is every row that shows a box, a dimmed one too, so that N, which counts only those, never passes it.
  if (n) {
    left = `<span class="ck-lsel" data-cd="bar-selected" data-n="${n}" data-total="${sel.rows.length}"><b>${n}</b> of ${sel.rows.length} selected</span>`;
    right = acts.get(spec.id).map((a) => `<button type="button" class="ck-lmenu" data-cd="bar-action" data-do="bar-action" data-bar="${esc(spec.id)}" data-action="${esc(a.id)}" aria-haspopup="true" title="${esc(a.head || a.label)}">${esc(a.label)}${IC.down}</button>`).join("");
  }
  if (!sel) refreshPanel(spec.id);
  return `<div class="ck-lbar${n ? " selecting" : ""}" data-cd="list-bar" data-bar="${esc(spec.id)}">${all}<div class="ck-lbar-l">${left}</div><span class="grow"></span><div class="ck-lbar-r">${right}</div></div>`;
}

// ==== the facets at the left, rules 174 to 176

// The fold holds while the tab does, for both lists; a storage that is off keeps the panel open.
const FOLD = "coduck.facets";
function facetsFolded() {
  try {
    return sessionStorage.getItem(FOLD) === "folded";
  } catch {
    return false;
  }
}
const SHOWN_LABELS = 10;
const facetSpecs = new Map();
// Of each panel, whether every label shows, and the words that find one.
const finding = new Map();
const findOf = (id) => finding.get(id) || finding.set(id, { all: false, words: "" }).get(id);
const chosenOf = (f) => (f.product ? 1 : 0) + (f.project ? 1 : 0) + f.label.length;

// spec: id (the bar's), kind (issue or review, for the words), rows (every row of the list), f and tests (the
// filters and one test each, named product, project and label), products and projects (rows with a name and a
// title), projectValues(r) (the values of the Project facet a row counts under, NO_PROJECT among them), noProject
// (the words of that value), onMenu(facet, values), the change a choice makes, and redraw(), which draws the list
// again.
function listFacets(spec) {
  wire();
  facetSpecs.set(spec.id, spec);
  const { f, kind } = spec;
  const n = chosenOf(f);
  const bar = ` data-bar="${esc(spec.id)}"`;
  if (facetsFolded()) {
    return `<aside class="ck-facets folded" data-cd="facets"${bar} aria-expanded="false" aria-label="Filters"><button type="button" class="btn sm ck-facets-open" data-cd="facets-fold" data-do="facets-fold"${bar} data-n="${n}" aria-expanded="false" title="Show the filters">${IC.tag}Filters${n ? `<span class="cnt">${n}</span>` : ""}</button></aside>`;
  }
  const value = (facet, v, count, on, inner, title) => `<button type="button" class="inbox-fv${on ? " on" : ""}" data-cd="facet-value" data-do="facet-value"${bar} data-facet="${facet}" data-value="${esc(v)}" data-n="${count}" aria-pressed="${on}" title="${esc(title)}">${inner}<span class="inbox-fn">${count}</span></button>`;
  const section = (facet, title, body) => {
    const any = facet === "label" ? f.label.length > 0 : !!f[facet];
    return `<div class="inbox-facet" data-cd="facet" data-facet="${facet}"><div class="inbox-fh"><span>${esc(title)}</span>${any ? `<button type="button" class="link" data-cd="facet-clear" data-do="facet-clear"${bar} data-facet="${facet}" title="Clear this filter">clear</button>` : ""}</div>${body}</div>`;
  };
  const count = (facet, valuesOf) => counts(spec.rows, f, spec.tests, facet, valuesOf);

  const pc = count("product", productKey);
  const prods = spec.products.filter((p) => pc.get(p.name) || p.name === f.product).map((p) => value("product", p.name, pc.get(p.name) || 0, f.product === p.name, `${IC.product}<span class="inbox-fl">${esc(p.title)}</span>`, f.product === p.name ? "Show every product" : `Show only ${p.title}`));
  if (pc.get(NO_PRODUCT) || f.product === NO_PRODUCT) prods.push(value("product", NO_PRODUCT, pc.get(NO_PRODUCT) || 0, f.product === NO_PRODUCT, `${IC.alert}<span class="inbox-fl">Under no product</span>`, `Only those whose product field names no product`));

  const jc = count("project", spec.projectValues);
  const projs = spec.projects
    .filter((p) => jc.get(p.name) || p.name === f.project)
    .sort((a, b) => (jc.get(b.name) || 0) - (jc.get(a.name) || 0) || a.title.localeCompare(b.title))
    .map((p) => value("project", p.name, jc.get(p.name) || 0, f.project === p.name, `${IC.project}<span class="inbox-fl">${esc(p.title)}</span>`, f.project === p.name ? "Show every project" : `Only those of ${p.title}`));
  projs.push(value("project", NO_PROJECT, jc.get(NO_PROJECT) || 0, f.project === NO_PROJECT, `${IC.project}<span class="inbox-fl">${esc(spec.noProject)}</span>`, `Only those ${spec.noProject.toLowerCase()}`));

  const find = findOf(spec.id);
  const lc = count("label", (r) => r.labels);
  const rest = [...lc.entries()].filter(([l]) => !f.label.includes(l) && matchesWords(l, find.words)).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const label = (l, c, on) => value("label", l, c, on, `${IC.tag}<span class="inbox-fl">${esc(l)}</span>`, on ? "Drop this label from the filter" : "Only those that carry this label too");
  const shown = find.all || find.words ? rest : rest.slice(0, SHOWN_LABELS);
  const labels = [...f.label.map((l) => label(l, lc.get(l) || 0, true)), ...shown.map(([l, c]) => label(l, c, false))];
  const more = rest.length > SHOWN_LABELS && !find.words ? `<button type="button" class="link inbox-fmore" data-cd="facet-more" data-do="facet-more"${bar}>${find.all ? "Show fewer" : `Show all ${rest.length} labels`}</button>` : "";
  const field = `<input class="tk-find ck-facet-find" data-cd="facet-find" data-do="facet-find"${bar} data-keep="facet-find:${esc(spec.id)}" placeholder="Find a label" aria-label="Find a label" value="${esc(find.words)}" autocomplete="off" spellcheck="false">`;
  const note = f.label.length > 1 ? `<p class="inbox-fnote">A ${kind} shows when it carries every one of them.</p>` : "";
  const bare = !lc.size && !f.label.length;
  const labelBody = bare ? `<p class="inbox-fnote">No ${kind} here carries a label.</p>` : `${field}${note}${labels.join("") || '<p class="inbox-fnote">No label matches.</p>'}${more}`;

  const head = `<div class="ck-facets-h"><span>Filters</span><span class="grow"></span><button type="button" class="icon-btn ck-facets-fold" data-cd="facets-fold" data-do="facets-fold"${bar} data-n="${n}" aria-expanded="true" title="Fold the filters away">${IC.left}</button></div>`;
  return `<aside class="ck-facets" data-cd="facets"${bar} aria-expanded="true" aria-label="Filters">${head}${section("product", "Product", prods.join(""))}${section("project", "Project", projs.join(""))}${section("label", "Labels", labelBody)}</aside>`;
}

function wireFacets() {
  const specOf = (el, e, type = "click") => (e.type === type ? facetSpecs.get(el.dataset.bar) : null);
  on("facet-value", (el, e) => {
    const spec = specOf(el, e);
    if (!spec) return;
    const { facet, value } = el.dataset;
    const now = spec.f[facet === "label" ? "label" : facet];
    if (facet === "label") spec.onMenu("label", now.includes(value) ? now.filter((l) => l !== value) : [...now, value]);
    else spec.onMenu(facet, now === value ? [] : [value]);
  });
  on("facet-clear", (el, e) => {
    const spec = specOf(el, e);
    if (spec) spec.onMenu(el.dataset.facet, []);
  });
  on("facet-more", (el, e) => {
    const spec = specOf(el, e);
    if (!spec) return;
    const find = findOf(spec.id);
    find.all = !find.all;
    spec.redraw();
  });
  on("facet-find", (el, e) => {
    const spec = specOf(el, e, "input");
    if (!spec) return;
    findOf(spec.id).words = el.value;
    spec.redraw();
  });
  on("facets-fold", (el, e) => {
    const spec = specOf(el, e);
    if (!spec) return;
    try {
      sessionStorage.setItem(FOLD, facetsFolded() ? "open" : "folded");
    } catch {
      // A storage that is off cannot fold the panel.
    }
    spec.redraw();
    const again = document.querySelector(`[data-cd=facets-fold][data-bar="${cssEsc(spec.id)}"]`);
    if (again) again.focus();
  });
}

// ==== the two sections and their pagers, rule 177

// How many rows a page of each section shows.
const PER = { starred: 10, rest: 25 };
// The page of a section of total rows, clamped to those there are; from and to count from one.
function pageOf(total, per, asked) {
  const pages = Math.max(1, Math.ceil(total / per));
  const page = Math.min(pages, Math.max(1, Math.floor(Number(asked)) || 1));
  return { page, pages, from: total ? (page - 1) * per + 1 : 0, to: Math.min(total, page * per) };
}

const sectionSpecs = new Map();

// spec: id (the bar's), kind (issue or review), sections [{id (starred or rest), title, rows (every row the section
// holds, in order), page, hint, none (the words of an empty section, or noneHtml, the same as HTML, where they hold
// the text of the search field), problem (words in the place of its rows)}], rowHtml(r), and onPage(section, page).
function listSections(spec) {
  wire();
  sectionSpecs.set(spec.id, spec);
  return spec.sections
    .map((sec) => {
      const per = PER[sec.id];
      const at = pageOf(sec.rows.length, per, sec.page);
      const turn = (to, cd, icon, words, off) => `<button type="button" class="ck-pg" data-cd="${cd}" data-do="page-turn" data-bar="${esc(spec.id)}" data-section="${sec.id}" data-to="${to}"${off ? " disabled" : ""} title="${words}" aria-label="${words}">${icon}</button>`;
      const pager = `<span class="ck-pager" data-cd="pager" data-section="${sec.id}" data-page="${at.page}" data-pages="${at.pages}"><span class="ck-pager-n">${sec.rows.length ? `<b>${at.from} to ${at.to}</b> of ${sec.rows.length}` : "none"}</span>${turn(at.page - 1, "page-prev", IC.left, "The page before", at.page <= 1)}${turn(at.page + 1, "page-next", IC.right, "The next page", at.page >= at.pages)}</span>`;
      const head = `<div class="ck-sec-h"><h2 class="lsec-h">${sec.id === "starred" ? `<span class="ck-sec-star">${IC.starred}</span>` : ""}${esc(sec.title)}<span class="muted">${plural(sec.rows.length, spec.kind)}</span>${help(sec.hint, sec.title)}</h2><span class="grow"></span>${pager}</div>`;
      const shown = sec.rows.slice(at.from ? at.from - 1 : 0, at.to);
      const none = sec.noneHtml ? `<p class="lsec-empty ck-empty" data-cd="empty">${sec.noneHtml}</p>` : empty(sec.none);
      const body = sec.problem ? `<p class="notice fail ck-sec-problem" data-cd="stars-problem">${esc(sec.problem)}</p>` : shown.length ? shown.map(spec.rowHtml).join("") : none;
      return `<section class="ck-sec" data-cd="section" data-section="${sec.id}" data-n="${sec.rows.length}">${head}<div class="ck-lcard ck-sec-card">${body}</div></section>`;
    })
    .join("");
}

function wireSections() {
  on("page-turn", (el, e) => {
    const spec = e.type === "click" && sectionSpecs.get(el.dataset.bar);
    if (!spec) return;
    spec.onPage(el.dataset.section, Number(el.dataset.to));
    const sec = document.querySelector(`[data-cd=section][data-section="${cssEsc(el.dataset.section)}"]`);
    if (sec) sec.scrollIntoView({ block: "nearest" });
  });
}

// The menu of a bar by the id of its panel; an action's panel, action-ID, only while a row is checked.
function menuOf(barId, id) {
  const spec = bars.get(barId);
  if (!spec) return null;
  if (id.startsWith("action-")) {
    const a = (acts.get(barId) || []).find((x) => `action-${x.id}` === id);
    return a ? { spec, m: a, sort: false, action: true } : null;
  }
  if (spec.sort && spec.sort.id === id) return { spec, m: spec.sort, sort: true };
  const m = (spec.menus || []).find((x) => x.id === id);
  return m ? { spec, m, sort: false } : null;
}

// A choice of an action is on when every row it acts on has it, mixed when some do; one of a filter when chosen.
function stateOf(found, c) {
  if (!found.action) return (found.m.chosen || []).includes(c.value) ? "true" : "false";
  return c.has && c.has >= found.m.n ? "true" : c.has ? "mixed" : "false";
}

function panelRows(found, q) {
  const { m } = found;
  const shown = (m.choices || []).filter((c) => matchesWords(`${c.value} ${c.label} ${c.words || ""}`, q)).slice(0, 80);
  const rows = shown.map((c, i) => {
    const st = stateOf(found, c);
    const mark = st === "true" ? IC.check : st === "mixed" ? '<span class="ck-bp-mixed"></span>' : '<span class="pm-gap"></span>';
    const n = found.action ? c.has || null : c.n;
    return `<button type="button" class="tk-mi ck-bp-row${i === 0 ? " on" : ""}${st !== "false" ? ` is-${st === "true" ? "on" : "mixed"}` : ""}" data-cd="ck-choice" data-value="${esc(c.value)}"${n != null ? ` data-n="${n}"` : ""} role="menuitemcheckbox" aria-checked="${st}">${mark}<span class="t">${c.html || esc(c.label)}</span>${n != null ? `<span class="ck-bp-n">${n}</span>` : ""}</button>`;
  });
  const exact = (m.choices || []).some((c) => c.value === q || c.label === q);
  if (m.add && q && !exact) rows.push(`<button type="button" class="tk-mi ck-bp-row${shown.length ? "" : " on"}" data-cd="ck-new">${IC.plus}<span class="t">${esc(m.add)} <b>${esc(q)}</b></span></button>`);
  if (!rows.length) rows.push('<div class="tk-cap" data-cd="ck-none">Nothing matches.</div>');
  return rows.join("");
}

const clearHtml = (found) => (!found.sort && !found.action && !atDefault(found.m, false) ? '<button type="button" class="link" data-cd="ck-clear">Clear</button>' : "");

// The panel of a bar that is open, so that a bar drawn again draws its choices again from the newest spec.
let panelOpen = null;
function refreshPanel(barId) {
  if (panelOpen && panelOpen.bar === barId) panelOpen.redraw();
}

function openBarMenu(btn) {
  const bar = btn.dataset.bar;
  const id = btn.dataset.action ? `action-${btn.dataset.action}` : btn.dataset.menu;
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
  // The choice the arrows are on stays where it is, and an action whose rows are no longer checked closes.
  const redraw = () => {
    if (!panel.isConnected) return;
    const now = menuOf(bar, id);
    if (!now) return closeMenu();
    const at = list.querySelector(".ck-bp-row.on");
    const value = at ? at.dataset.value : null;
    list.innerHTML = panelRows(now, input ? input.value.trim() : "");
    const again = value == null ? null : [...list.querySelectorAll(".ck-bp-row")].find((x) => x.dataset.value === value);
    if (again) for (const x of list.querySelectorAll(".ck-bp-row")) x.classList.toggle("on", x === again);
    const f = panel.querySelector(".ck-bp-foot");
    f.innerHTML = clearHtml(now);
    f.hidden = !f.innerHTML;
  };
  panelOpen = { bar, redraw };
  // A pick of an action writes once at a time, until the page shows what it wrote; more rows than one commit takes
  // are not acted on.
  const act = (now, b) => {
    if (pending()) return;
    const made = b.dataset.cd === "ck-new";
    if (now.m.n > MOST) {
      toast(`${plural(now.m.n, "row")} are checked, and CoDuck acts on at most ${MOST} at once, in one commit. Uncheck some and pick again; nothing is written.`, { fail: true });
      return;
    }
    const value = made ? input.value.trim() : b.dataset.value;
    if (!value) return;
    if (!now.m.keep) closeMenu();
    // The pick takes the turn now, and its changes are made when it runs, from the actions on the rows checked then,
    // which a view that runs its writes in turn (run) may have drawn again meanwhile.
    const begin = () => {
      const then = (acts.get(bar) || []).find((x) => `action-${x.id}` === id);
      const c = then && (made ? {} : (then.choices || []).find((x) => x.value === value));
      return c ? then.pick(value, made ? "false" : stateOf({ m: then, action: true }, c), made) : null;
    };
    inTurn(now.m.run ? now.m.run(begin) : begin());
    if (now.m.keep && panel.isConnected) {
      if (input && made) input.value = "";
      redraw();
      if (input) input.focus();
    }
  };
  const choose = (b) => {
    const now = menuOf(bar, id);
    if (!b || !now) return;
    if (now.action) return act(now, b);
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
  // A choice acts once for each press: the second click of a double click and a held Enter do nothing.
  panel.addEventListener("click", (e) => {
    if (e.detail > 1) return;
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
        if (!e.repeat) choose(all[at]);
      }
    });
  }
}

// The keys of a list, as [["j k", "move"], ["Enter", "opens the review"]], in one quiet line below its filters.
const keysLine = (pairs) => `<p class="ck-keys" data-cd="key-hints">${pairs.map(([keys, what]) => `${keys.split(" ").map((k) => `<kbd>${esc(k)}</kbd>`).join(" ")} ${esc(what)}`).join(' <span aria-hidden="true">·</span> ')}</p>`;

// The filters of this address, or of the query given, each named in defaults with the value it has when the query
// names none: a list for a filter that repeats, true or false for a flag written 1, else text.
function readParams(defaults, query = location.search) {
  const p = new URLSearchParams(query);
  const f = {};
  for (const [key, def] of Object.entries(defaults)) {
    if (Array.isArray(def)) f[key] = p.has(key) ? [...new Set(p.getAll(key).filter(Boolean))] : [...def];
    else if (typeof def === "boolean") f[key] = p.has(key) ? p.get(key) === "1" : def;
    else f[key] = p.has(key) ? p.get(key) : def;
  }
  return f;
}

// The query of the address of these filters: each that differs from its default, and nothing else.
function queryOf(f, defaults) {
  const q = new URLSearchParams();
  for (const [key, def] of Object.entries(defaults)) {
    const v = f[key];
    if (Array.isArray(def)) {
      if (!sameSet(v || [], def)) for (const one of v) q.append(key, one);
    } else if (typeof def === "boolean") {
      if (!!v !== def) q.set(key, v ? "1" : "0");
    } else if (v != null && v !== def) q.set(key, v);
  }
  return q.toString();
}

// Writes into the address each filter that differs from its default, and nothing else of the query.
function writeParams(f, defaults) {
  const query = queryOf(f, defaults);
  history.replaceState(history.state, "", `${location.pathname}${query ? `?${query}` : ""}${location.hash}`);
}

// Rules 143 to 151d: the views pinned, as {views, problem, off}, where problem is the refusal of a pins file this
// version cannot read, which leaves no view, and off the failure of a read otherwise, which keeps the views read
// before with their controls off, rule 7.7.
let viewsBefore = [];
const pinnedViews = () => views().then(
  (v) => {
    viewsBefore = v;
    return { views: v, problem: null, off: null };
  },
  (err) => {
    if (err.status !== 409) return { views: viewsBefore, problem: null, off: err };
    viewsBefore = [];
    return { views: [], problem: err, off: null };
  },
);
// Rule 7.7: why the controls of a pinned view are off, or "" while they are on.
const viewsOff = (held) => (held.problem ? held.problem.message : held.off ? `CoDuck could not read the pinned views: ${held.off.message}` : "");

// Rule 184: the pinned view of a page whose filters equal those shown, f; read(query) reads a view's query as the
// page reads an address, its pages no part of it.
function pinnedOf(page, held, f, read) {
  const same = (v) => {
    const g = read(v.query);
    return Object.keys(g).every((k) => (Array.isArray(g[k]) ? sameSet(g[k], f[k] || []) : g[k] === f[k]));
  };
  return held.views.find((v) => v.page === page && same(v)) || null;
}

// The end of the bar of Issues and of the Reviews list. While the filters are those of a view of its own page the
// control reads Pinned, and a click unpins it. hit is that view, as pinnedOf gives it, query the query of the view
// that a pin would make, as the dialog sends it, and id the bar's, for a list whose search field takes a filter.
// The control is off, its title why, in this order: with a pins file CoDuck cannot read, and while a read of the
// views fails, rule 7.7; where it reads Pin this view, while the text of the search field is refused, or the
// list's own text is, rules 973 and 974, since the rows are then not those of the text; and where it reads Pin
// this view and the query is longer than the pins hold, so that nobody fills in a dialog to be refused. Pinned is
// never off for a text: it unpins the view whose filters the rows show, which a text in the field does not change.
function viewPin(held, hit, query, id) {
  const button = (on, attrs, title, words) => `<button type="button" class="ck-lmenu ck-viewpin${on ? " on" : ""}" data-do="view-pin" data-cd="view-pin" aria-pressed="${on}"${attrs} title="${esc(title)}">${IC.viewPin}${words}</button>`;
  const named = hit ? ` data-name="${esc(hit.name)}"` : "";
  const own = ownRefusal(id);
  const refused = own && !own.failed;
  if (held.problem) return button(false, " disabled", held.problem.message, "Pin this view");
  if (held.off) return button(!!hit, `${named} disabled`, viewsOff(held), hit ? "Pinned" : "Pin this view");
  if (hit) return button(true, named, `Pinned as ${hit.name}${refused ? ", whose text is no filter" : ""}; a click unpins it`, "Pinned");
  if (refused || filterRefused(id)) return button(false, " disabled", NO_VIEW, "Pin this view");
  if (query.length > PIN_QUERY) return button(false, " disabled", `Too long to pin: a pinned view holds at most ${PIN_QUERY} characters after the ? of its address, and this one has ${query.length}, since an address writes a quote, a colon or a comma as three. Shorten the text to pin it.`, "Pin this view");
  return button(false, "", "Pin the view as the address holds it: it gets a list of its own on Home", "Pin this view");
}

// A view is pinned under a name, as the address holds it now; a refusal keeps the dialog with what was typed. Gives
// the promise of an unpin, which ends once the page shows it, so that a second click meanwhile unpins nothing; the
// focus stays on the control, rule 8.9, or goes to the search field, its caret at the end, where the control is
// off by then, as over a text that is refused, and is on the control again after Undo. held is the views as the
// page read them, and text the text of the list where its search field takes a filter, rule 974, which the dialog
// shows as written under the address, since the address holds it percent encoded.
function viewPinClicked(b, page, query, held, text) {
  if (b.getAttribute("aria-pressed") === "true") {
    const v = held.views.find((x) => x.name === b.dataset.name);
    const again = () => {
      const now = document.querySelector("[data-cd=view-pin]");
      const field = document.querySelector("[data-cd=list-search]");
      if (now && !now.disabled) now.focus();
      else if (field) {
        field.focus();
        field.setSelectionRange(field.value.length, field.value.length);
      }
    };
    return viewUnpin(v, again);
  }
  dialog({
    id: "view-pin",
    title: "Pin this view",
    ok: "Pin the view",
    hint: `It shows on Home, under ${page === "issues" ? "Issues" : "Reviews"}`,
    body:
      `<label class="ck-field"><span>Name</span><input class="ck-input" data-cd="field" data-field="name" placeholder="A name for this view" autocomplete="off"></label>` +
      `<p class="ck-hint">The view is this address as it is now: <code>${esc(viewHref({ page, query }))}</code>.</p>` +
      (text ? `<p class="ck-hint" data-cd="view-text">Its text: <code>${esc(text)}</code></p>` : "") +
      `<p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      box.querySelector("[data-field=name]").focus();
    },
    async onOk(box) {
      const name = box.querySelector("[data-field=name]").value.trim();
      try {
        await pinView(name, page, query);
      } catch (err) {
        return formError(box, err.message);
      }
      await drawn();
      toast(`Pinned the view ${esc(name)}: it shows on Home.`);
      return true;
    },
  });
}

// Rules 7.2 and 7.6: a view unpinned at once, then a toast whose Undo pins a view of its name, page and query again,
// last among the views, refused in the server's words where a view holds the name or the query by then. Each ends
// once the page shows it, and then focus(undone) puts the focus where the page wants it. Gives the promise of the
// unpin.
function viewUnpin(v, focus) {
  const undo = () =>
    pinView(v.name, v.page, v.query)
      .then(drawn)
      .then(() => focus(true), failed);
  return unpinView(v.name)
    .then(drawn)
    .then(() => {
      focus(false);
      toast(`Unpinned the view ${esc(v.name)}.`, { undo });
    }, failed);
}

// Rule 7.4: the pencil that renames a view, on Home and in the head of a list at the view; off says why it is off,
// rule 7.7.
const viewPencil = (name, off) => `<button type="button" class="icon-btn ck-view-rename" data-do="view-rename" data-cd="view-rename" data-name="${esc(name)}" title="${esc(off || "Rename the view")}" aria-label="Rename the view ${esc(name)}"${off ? " disabled" : ""}>${IC.pencil}</button>`;

// Rules 7.3 and 8.8: the dialog that renames a view, its name selected in the field; a refusal keeps the dialog with
// the server's words and what was typed, and the name it has already writes nothing. An answer that comes once the
// dialog is gone closes no other. However the dialog closes, the focus goes back to the pencil of the view as the
// page draws it then, under its new name after a rename, unless another dialog took its place.
function viewRenameClicked(b, e) {
  if (e.type !== "click") return;
  const name = b.dataset.name;
  let now = name;
  b.focus();
  const box = dialog({
    id: "view-rename",
    title: "Rename the view",
    ok: "Rename the view",
    body: `<label class="ck-field"><span>Name</span><input class="ck-input" data-cd="field" data-field="name" value="${esc(name)}" placeholder="A name for this view" autocomplete="off"></label><p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      const field = box.querySelector("[data-field=name]");
      field.focus();
      field.select();
    },
    async onOk(box) {
      const to = box.querySelector("[data-field=name]").value.trim();
      if (to === name) return true;
      try {
        await renameView(name, to);
      } catch (err) {
        return box.isConnected ? formError(box, err.message) : failed(err);
      }
      now = to;
      await drawn();
      if (box.isConnected) closeDialog();
      toast(`Renamed the view ${esc(name)} to ${esc(to)}.`);
      return true;
    },
  });
  const back = box.parentElement;
  const closed = new MutationObserver(() => {
    if (back.isConnected) return;
    closed.disconnect();
    if (dialogOpen()) return;
    const pencil = document.querySelector(`[data-cd=view-rename][data-name="${cssEsc(now)}"]`);
    if (pencil) pencil.focus();
  });
  closed.observe(back.parentElement, { childList: true });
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

// Opens the panel of an action of a bar from a key, as a click on its button does; says whether the button is there.
function openAction(barId, id) {
  const btn = document.querySelector(`[data-cd=bar-action][data-bar="${CSS.escape(barId)}"][data-action="${CSS.escape(id)}"]`);
  if (btn) openBarMenu(btn);
  return !!btn;
}

// ==== the actions on the issues checked, each one commit of one change per issue, in the order the issues stand
// on the page. rows are the issue rows checked, in that order; o.run(begin), where a view runs its writes in turn,
// is kept as the action's run, which the bar gives the pick to, and o.landed(), what the toast waits for, goes to
// each write. A pick writes at once: it runs inside the run, so it must not wait for the run itself.

function writeOf(o, list, what) {
  return list.length ? commit(list, { what, landed: o.landed }) : null;
}
// The names a list of changes adds or removes, or how many issues they are when they are more than three.
function namesOf(done) {
  const names = done.flatMap((c) => c.add || c.remove || []);
  return names.length > 3 ? plural(names.length, "issue") : names.map(esc).join(", ");
}
const onMany = (done) => (done.length > 1 ? ` on ${plural(done.length, "issue")}` : "");
// The choices every row has first, then those more rows have, the order given after that.
const byHas = (n) => (a, b) => Number(b.has === n) - Number(a.has === n) || b.has - a.has;

// A state goes to each row whose state differs, over the state the row shows. o.choices replace the states, and
// o.pick(state) what a pick does, as on the inbox.
function stateAction(rows, o) {
  const opts = o || {};
  const has = (s) => rows.filter((r) => r.state === s).length;
  const choices = opts.choices || ISSUE_STATES.map((s) => ({ value: s, label: s, html: `<i class="ck-dot ${look(s)}"></i>${esc(s)}<span class="muted-sm ck-mi-note">${esc(MEANS[s])}</span>` }));
  return {
    id: "state",
    label: "State",
    head: "Give the issues checked a state",
    placeholder: "Filter states",
    n: rows.length,
    run: opts.run,
    choices: choices.map((c) => ({ ...c, has: has(c.value) })),
    pick(state) {
      if (opts.pick) return opts.pick(state);
      const to = rows.filter((r) => r.state !== state);
      return writeOf(opts, to.map((r) => change.set("issue", r.name, "state", state, r.state)), (done) => (done.length === 1 ? `state ${esc(done[0].over)} becomes ${esc(state)}` : `state becomes ${esc(state)}${onMany(done)}`));
    },
  };
}

// A label every row carries is taken away from all; one some carry, or none, or a new one, goes to those that lack
// it. The choices are the labels of the rows, then o.offered (those their products offer) and o.known (those in use
// elsewhere).
function labelAction(rows, o) {
  const opts = o || {};
  const n = rows.length;
  const has = (l) => rows.filter((r) => r.labels.includes(l)).length;
  const labels = [...new Set([...rows.flatMap((r) => r.labels), ...(opts.offered || []), ...(opts.known || [])])].sort((a, b) => a.localeCompare(b));
  const choices = labels.map((l) => ({ value: l, label: l, html: `${IC.tag}${esc(l)}`, has: has(l) })).sort(byHas(n));
  return {
    id: "labels",
    label: "Labels",
    head: "Labels of the issues checked",
    placeholder: "Find or type a label",
    keep: true,
    add: "Add the label",
    n,
    run: opts.run,
    choices,
    pick(label, state) {
      const take = state === "true";
      const to = rows.filter((r) => r.labels.includes(label) === take);
      const made = to.map((r) => (take ? change.remove("issue", r.name, "labels", [label]) : change.add("issue", r.name, "labels", [label])));
      return writeOf(opts, made, (done) => `labels ${take ? "loses" : "gains"} ${esc(label)}${onMany(done)}`);
    },
  };
}

// A project that names every row loses them all; one that names some, or none, gains those it lacks, at the end of
// its issues. Only what a project names itself counts, not an issue under one it names. o.projects are the project
// rows: the open ones are offered, and a closed one that names a row.
function projectAction(rows, o) {
  const n = rows.length;
  const has = (p) => rows.filter((r) => r.partOf.projects.includes(p.name)).length;
  const list = o.projects.filter((p) => !p.unreadable && (p.state === "open" || has(p)));
  const choices = list.map((p) => ({ value: p.name, label: p.title, words: p.name, has: has(p), html: `${IC.project}${esc(p.title)}<span class="muted-sm">${esc(productWords(p.product))}</span>` })).sort(byHas(n));
  return {
    id: "projects",
    label: "Projects",
    head: "Projects that name the issues checked",
    placeholder: "Find a project",
    keep: true,
    n,
    run: o.run,
    choices,
    pick(name, state) {
      const take = state === "true";
      const to = rows.filter((r) => r.partOf.projects.includes(name) === take);
      const made = to.map((r) => (take ? change.remove("project", name, "issues", [r.name]) : change.add("project", name, "issues", [r.name])));
      return writeOf(o, made, (done) => `issues ${take ? "loses" : "gains"} ${namesOf(done)}; ${take ? "the issues stay issues" : "their own files do not change"}`);
    },
  };
}

// Each row becomes a child of the open issue picked, at the end of its children; o.issues are the issue rows. No
// row, and nothing under one, is offered, so that no pick makes a loop of children.
function parentAction(rows, o) {
  const skip = new Set(rows.map((r) => r.name));
  for (const r of rows) for (const name of below(r.name, o.issues)) skip.add(name);
  const list = o.issues.filter((r) => !r.unreadable && isOpen(r.state) && !skip.has(r.name));
  return {
    id: "issue",
    label: "Add to an issue",
    head: "Make each a child of another issue: that issue's file changes, theirs do not",
    placeholder: "Find an open issue, of any product",
    n: rows.length,
    run: o.run,
    choices: list.map((r) => ({ value: r.name, label: r.title, words: r.name, html: `${dot(r.state)}${esc(r.title)} ${num(r.name)}` })),
    pick(parent) {
      const to = rows.filter((r) => !r.partOf.issues.includes(parent));
      return writeOf(o, to.map((r) => change.add("issue", parent, "children", [r.name])), (done) => `children gains ${namesOf(done)}; their own files do not change`);
    },
  };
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
  on("bar-action", (el, e) => {
    if (e.type === "click") openBarMenu(el);
  });
  // A click with Shift gives every box from the one clicked last to this one, in their order on the page, the state
  // this one takes.
  on("row-check", (el, e) => {
    const sel = e.type === "click" && selects.get(el.dataset.bar);
    if (!sel) return;
    const p = picked(el.dataset.bar);
    const boxes = Array.from(document.querySelectorAll(`[data-cd=row-check][data-bar="${CSS.escape(el.dataset.bar)}"]`), (b) => b.dataset.name);
    const to = boxes.indexOf(el.dataset.name);
    const from = e.shiftKey && p.last != null ? boxes.indexOf(p.last) : -1;
    const run = from >= 0 && to >= 0 ? boxes.slice(Math.min(from, to), Math.max(from, to) + 1) : [el.dataset.name];
    for (const name of run) {
      if (el.checked) p.names.add(name);
      else p.names.delete(name);
    }
    p.last = el.dataset.name;
    sel.onSelect();
  });
  // The click has already turned the box: checked now, from unchecked or mixed, takes every row; unchecked lets all go.
  on("select-all", (el, e) => {
    const sel = e.type === "click" && selects.get(el.dataset.bar);
    if (!sel) return;
    const p = picked(el.dataset.bar);
    if (el.checked) for (const name of sel.all) p.names.add(name);
    else p.names.clear();
    p.last = null;
    sel.onSelect();
  });
  on("list-search", (el, e) => {
    if (e.type !== "input") return;
    if (fields.has(el.dataset.bar)) return typed(fields.get(el.dataset.bar), el);
    const spec = bars.get(el.dataset.bar);
    const fn = searches.get(el.dataset.bar) || (spec && spec.onSearch);
    if (fn) fn(el.value);
  });
  wireFilters();
  wireFacets();
  wireSections();
}
