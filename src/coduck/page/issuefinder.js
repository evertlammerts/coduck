// The finder of issues at the caret of a box, rules 491 to 500: in a field where a text of the state repository is
// written, # and the words typed after it open a list of the issues the page reads, filtered by those words, under
// the caret's line; choosing one puts a Markdown link to the issue's page in the place of the # and the words.
// Takes CoDuck from core.js, esc from state.js, rows and idOf from things.js, and menu, closeMenu, swap, controlOf,
// matchesWords, isOpen, dot and num from ui.js. Offers BOXES, queryAt, ranked, rowHtml, caretRect, choose and close.
import { CoDuck as R } from "./core.js";
import { esc } from "./state.js";
import { rows, idOf } from "./things.js";
import { menu, closeMenu, swap, controlOf, matchesWords, isOpen, dot, num } from "./ui.js";

export { BOXES, queryAt, ranked, rowHtml, caretRect, choose, close };

// Rule 491: a box is known by this selector alone.
const BOXES = "textarea[data-attach], textarea[data-cd=field][data-field=text], input[data-cd=field][data-field=why]";
const MOST = 8;
const MODIFIERS = ["Control", "Meta", "Alt", "AltGraph", "Shift", "OS"];

// Rule 492: the # that the caret of text stands after, with the query between them, as {hash, query}, or null where
// the finder opens nothing.
const AT_HASH = /(^|[\s([{"'])#([\p{L}\p{Nd} -]*)$/u;
function queryAt(text, caret) {
  const before = String(text || "").slice(0, caret);
  const found = AT_HASH.exec(before);
  // Single spaces are checked apart from the pattern, which would else try every split of a long query that a full
  // stop ends.
  if (!found || /^ | {2}/.test(found[2])) return null;
  const hash = found.index + found[1].length;
  const start = before.lastIndexOf("\n", hash - 1) + 1;
  // A # that starts a line is a heading's until a letter or a digit follows it.
  if (/^ {0,3}$/.test(before.slice(start, hash)) && !/^[\p{L}\p{Nd}]/u.test(found[2])) return null;
  if ((before.slice(start).match(/`/g) || []).length % 2 || R.fenceLeftOpen(before)) return null;
  return { hash, query: found[2] };
}

// Rule 493: the readable issues whose name and title hold every word of the query, at most MOST: one whose id is the
// query first, then those whose id starts with it, then the rest, and in each the open ones first, then the newest
// made, then by name, as the search of the top bar orders issues (issues.search).
function ranked(issues, query) {
  const q = String(query || "").trim().toLowerCase();
  const tier = (r) => (!q ? 2 : idOf(r.name) === q ? 0 : idOf(r.name).startsWith(q) ? 1 : 2);
  const made = (r) => (r.created && r.created.at) || "";
  const newer = (a, b) => (made(a) === made(b) ? 0 : made(a) < made(b) ? 1 : -1);
  return (issues || [])
    .filter((r) => !r.unreadable && matchesWords(`${r.name} ${r.title}`, q))
    .sort((a, b) => tier(a) - tier(b) || isOpen(b.state) - isOpen(a.state) || newer(a, b) || byName(a.name, b.name))
    .slice(0, MOST);
}

// A name's place among names, as issues.order gives it: by the letters of its id, its number, then the whole name.
function byName(a, b) {
  const key = (name) => {
    const id = /^([a-z]*)(0|[1-9][0-9]*)$/.exec(idOf(name));
    return id ? [id[1], Number(id[2]), name] : ["", -1, name];
  };
  const [x, y] = [key(a), key(b)];
  for (let i = 0; i < x.length; i += 1) if (x[i] !== y[i]) return x[i] < y[i] ? -1 : 1;
  return 0;
}

// Rule 494: an issue's row, the dot of its state, its title on one line and its id; a closed issue's is muted.
const rowHtml = (r, marked) =>
  `<button type="button" class="tk-mi${marked ? " on" : ""}${isOpen(r.state) ? "" : " closed"}" data-cd="finder-row" data-name="${esc(r.name)}" role="option" aria-selected="${!!marked}" tabindex="-1">${dot(r.state)}<span class="t" title="${esc(r.title)}">${esc(r.title)}</span>${num(r.name)}</button>`;

// Rule 497: the rectangle of the window that the finder of the # at hash stands under: the line of the caret, the
// line of the character typed last before it, from the # where the two are on one line and from the start of the
// caret's line where the query wrapped; measured on a copy of the box's text and style that stands out of sight.
const COPIED = ["fontFamily", "fontSize", "fontStyle", "fontWeight", "fontVariant", "fontStretch", "lineHeight", "letterSpacing", "wordSpacing", "textTransform", "textIndent", "tabSize", "whiteSpace", "wordBreak", "overflowWrap", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "borderTopWidth", "borderRightWidth", "borderBottomWidth", "borderLeftWidth"];
function caretRect(box, hash, caret = hash + 1) {
  const style = getComputedStyle(box);
  const single = box.tagName === "INPUT";
  const text = box.value;
  const last = Math.max(hash, caret - 1);
  const mirror = document.createElement("div");
  for (const p of COPIED) mirror.style[p] = style[p];
  Object.assign(mirror.style, { position: "absolute", top: "0", left: "-9999px", visibility: "hidden", boxSizing: "border-box", borderStyle: "solid", borderColor: "transparent" });
  if (single) mirror.style.whiteSpace = "pre";
  else mirror.style.width = `${box.clientWidth + parseFloat(style.borderLeftWidth) + parseFloat(style.borderRightWidth)}px`;
  const mark = (at) => Object.assign(document.createElement("span"), { textContent: text.slice(at, at + 1) || "#" });
  const [atHash, atLast] = [mark(hash), last > hash ? mark(last) : null];
  mirror.append(text.slice(0, hash), atHash, ...(atLast ? [text.slice(hash + 1, last), atLast, text.slice(last + 1)] : [text.slice(hash + 1)]));
  document.body.append(mirror);
  const [outer, edge, from, to] = [mirror.getBoundingClientRect(), box.getBoundingClientRect(), atHash.getBoundingClientRect(), (atLast || atHash).getBoundingClientRect()];
  mirror.remove();
  const wrapped = !single && to.top - from.top > 1;
  const left = wrapped ? edge.left + box.clientLeft + parseFloat(style.paddingLeft) - box.scrollLeft : edge.left + from.left - outer.left - box.scrollLeft;
  if (single) return { left, right: left, top: edge.top, bottom: edge.bottom, width: 0, height: edge.height };
  const line = parseFloat(style.lineHeight) || to.height;
  const top = edge.top + to.top - outer.top - box.scrollTop - (line - to.height) / 2;
  return { left, right: left, top, bottom: top + line, width: 0, height: line };
}

// The finder open: its box, the place of its # and the end of what was typed after it, the query, the issues read,
// which it keeps while it reads them again, the rows shown and the one marked, and its popover. shut is the # whose
// finder Escape or a space after words that fit nothing closed, which typing on there opens no more.
let open = null;
let shut = null;
let escaped = false;

const usable = (box) => box.isConnected && !box.disabled && !box.readOnly && box.matches(BOXES);
const caretQuery = (box) => (box.selectionStart === box.selectionEnd ? queryAt(box.value, box.selectionStart) : null);
const placeOf = (box) => {
  const r = box.getBoundingClientRect();
  return `${r.left} ${r.top} ${r.width} ${r.height} ${box.scrollLeft} ${box.scrollTop} ${innerWidth} ${innerHeight}`;
};

function paint() {
  const o = open;
  o.shown = o.issues ? ranked(o.issues, o.query) : [];
  o.at = Math.max(0, Math.min(o.at, o.shown.length - 1));
  const q = o.query.trim();
  const cap = `<div class="tk-cap ck-if-cap"><span class="ck-if-words">${q ? `Issues with <b>${esc(q)}</b>` : "Issues, the open and newest first"}</span><span class="ck-if-keys">Enter or Tab links it</span></div>`;
  const body = o.shown.length
    ? o.shown.map((r, i) => rowHtml(r, i === o.at)).join("")
    : o.issues
      ? '<div class="tk-cap" data-cd="finder-none">No issue has these words.</div>'
      : o.failed
        ? `<div class="tk-cap ck-if-failed" data-cd="finder-failed">CoDuck could not read the issues: ${esc(o.failed.message)}</div>`
        : '<div class="tk-cap" data-cd="finder-reading">Reading the issues</div>';
  o.m = menu(o.box, cap + body, { id: "issue-finder", cls: "ck-issue-finder", at: caretRect(o.box, o.hash, o.hash + 1 + o.query.length) });
  o.m.setAttribute("role", "listbox");
  o.placed = placeOf(o.box);
}

// The issues are read as the issue picker reads them, kept until main moves, so that no key sends a request.
function ask() {
  const o = open;
  rows("issue").then(
    (list) => {
      if (open !== o || o.issues === list) return;
      o.issues = list;
      o.failed = null;
      paint();
    },
    (err) => {
      if (open !== o || o.issues) return;
      o.failed = err;
      paint();
    },
  );
}

// What an input in a box does, how being typed, deleted or put: text typed opens the finder at a # or filters it, a
// deletion only filters it, and text the page put in moves it with its #, or in another box, as an upload's link,
// leaves it alone.
function follow(box, how) {
  const put = how === "put";
  if (open && open.box !== box && put) return;
  const q = usable(box) ? caretQuery(box) : null;
  if (open && (open.box !== box || !q || (!put && q.hash !== open.hash))) close();
  if (shut && (shut.box !== box || !q || shut.hash !== q.hash)) shut = null;
  if (!q || (!open && (how !== "typed" || shut))) return;
  const fresh = !open;
  if (fresh) open = { box, hash: q.hash, query: q.query, end: 0, at: 0, issues: null, failed: null, shown: [], m: null, placed: "" };
  if (q.query !== open.query) open.at = 0;
  Object.assign(open, { hash: q.hash, query: q.query, end: box.selectionStart });
  paint();
  ask();
  if (fresh) watch(open);
  if (how === "typed" && q.query.endsWith(" ") && open.issues && !open.shown.length) close(true);
}

// Closes the finder and leaves the text as it is; shutting keeps its # closed to typing on there.
function close(shutting) {
  if (!open) return;
  const was = open;
  open = null;
  shut = shutting ? { box: was.box, hash: was.hash } : null;
  if (was.m && was.m.isConnected) closeMenu();
}

// The shell's Escape and a press outside close the popover itself, and the finder closes with it.
function sync() {
  if (open && !(open.m && open.m.isConnected)) close(escaped);
}

// Rule 498: the issue chosen goes in as a link to its page in the place of the # and the query, through swap, so
// that the box's state follows as it follows typing, with the caret right after it.
function choose(name) {
  const o = open;
  const r = o && o.shown.find((x) => x.name === name);
  if (!r) return;
  // A redraw can set the box's text without an input event, and then the # is no longer where the finder saw it.
  const q = caretQuery(o.box);
  close();
  if (!q || q.hash !== o.hash) return;
  const link = `[${String(r.title).replace(/[\\[\]]/g, "\\$&")}](/issues/${r.name})`;
  swap(o.box, o.hash, o.hash + 1 + q.query.length, link, o.hash + link.length);
}

function mark(by) {
  const o = open;
  o.at = Math.max(0, Math.min(o.shown.length - 1, o.at + by));
  o.m.querySelectorAll("[data-cd=finder-row]").forEach((b, i) => {
    b.classList.toggle("on", i === o.at);
    b.setAttribute("aria-selected", String(i === o.at));
  });
}

// Rules 497 and 500, once a frame while the finder is open: it follows its box where the page, the box or a pane
// scrolled it, and the box a redraw drew in its place where that one has the focus with its caret at the same #;
// it closes when the box lost the focus or can no longer be saved or posted.
function watch(o) {
  requestAnimationFrame(() => {
    sync();
    if (open !== o) return;
    const now = document.activeElement;
    if (now !== o.box) {
      const again = !o.box.isConnected && now && now.matches && now.matches(BOXES) && controlOf(now) === controlOf(o.box) ? caretQuery(now) : null;
      if (!again || again.hash !== o.hash) return close();
      Object.assign(o, { box: now, query: again.query, end: now.selectionStart });
      paint();
      ask();
    } else if (!usable(o.box)) return close();
    else if (placeOf(o.box) !== o.placed) paint();
    watch(o);
  });
}

document.addEventListener("input", (e) => {
  if (!e.target.matches || !e.target.matches(BOXES)) return;
  sync();
  follow(e.target, !e.isTrusted ? "put" : /^insert/.test(e.inputType || "") ? "typed" : "deleted");
});

// Rule 496: the caret may move inside what was typed after the #, which then filters by the words before it; out of
// it, or with a selection, the finder closes. The browser tells of a caret moved by keys one after another only once,
// so every key also looks where the caret of the key before it went.
function caretMoved() {
  sync();
  if (!open || document.activeElement !== open.box) return;
  const box = open.box;
  const caret = box.selectionStart;
  const q = box.selectionEnd === caret && caret > open.hash && caret <= open.end ? queryAt(box.value, caret) : null;
  if (!q || q.hash !== open.hash) return close();
  if (q.query === open.query) return;
  Object.assign(open, { query: q.query, at: 0 });
  paint();
}
document.addEventListener("selectionchange", caretMoved);
document.addEventListener("keyup", caretMoved, true);

// Rule 495: the keys the finder takes never reach the box, a dialog or the review; a key with Ctrl, Cmd or Alt is the
// box's own and closes it, and an input method's keys are the input method's.
document.addEventListener(
  "keydown",
  (e) => {
    caretMoved();
    if (!open || e.target !== open.box || e.isComposing || e.keyCode === 229) return;
    if (e.ctrlKey || e.metaKey || e.altKey) {
      if (!MODIFIERS.includes(e.key)) close();
      return;
    }
    const choosing = (e.key === "Enter" || e.key === "Tab") && open.shown.length;
    if (!choosing && !["ArrowDown", "ArrowUp", "Escape"].includes(e.key)) return;
    e.preventDefault();
    e.stopPropagation();
    if (choosing) choose(open.shown[open.at].name);
    else if (e.key === "Escape") close(true);
    else mark(e.key === "ArrowDown" ? 1 : -1);
  },
  true,
);
// The shell's Escape closes the topmost popover before any page sees the key, the finder's among them; the finder
// learns of it before the next key or press can be taken for what closed it.
window.addEventListener(
  "keydown",
  (e) => {
    const plain = e.key === "Escape" && !e.isComposing && e.keyCode !== 229;
    escaped = escaped || plain;
    sync();
    escaped = plain;
  },
  true,
);

// A press on the list keeps the focus in the box, so that its click chooses a row.
document.addEventListener(
  "mousedown",
  (e) => {
    sync();
    escaped = false;
    if (open && open.m && open.m.contains(e.target)) e.preventDefault();
  },
  true,
);
document.addEventListener(
  "click",
  (e) => {
    const row = open && e.target.closest && e.target.closest("[data-cd=finder-row]");
    if (!row || !open.m.contains(row)) return;
    e.preventDefault();
    e.stopPropagation();
    choose(row.dataset.name);
  },
  true,
);

// A focus that went to another control closes the finder at once; one that went nowhere, as where a redraw took the
// box away, is the next frame's to judge.
document.addEventListener("focusout", (e) => {
  if (open && e.target === open.box && e.relatedTarget && e.relatedTarget !== open.box) close();
});
