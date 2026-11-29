(function () {
  "use strict";

  const R = window.Redline;
  const T = window.RedlineTasks;
  const esc = R.escapeHtml;
  const MINUS = "−";
  const NAV_OFFSET = 96;
  const HEAD_ROOM = 48;
  const PANE_OFFSET = 40;
  const BADGE_ROOM = 24;
  const HOVER_BAND = 24;
  const POLL_MS = 3000;
  const CONVERSATION = "conversation";
  const STATUS = { A: "Added", M: "Modified", D: "Deleted", T: "Type changed" };
  const STATE = { open: "Open", done: "Done", merged: "Merged", closed: "Closed" };
  const STATUSES = {
    "needs-input": ["Needs input", "Not approved, or changed since your latest approval"],
    approved: ["Approved", "Your latest verdict approves the branch, and nothing changed since"],
    ready: ["Ready", "Approved, and the author says nothing more is in flight"],
  };

  function storedMode() {
    try {
      return localStorage.getItem("redline.mode") === "direct" ? "direct" : "scratch";
    } catch {
      return "scratch";
    }
  }

  const S = {
    listing: null,
    repo: null,
    number: null,
    rv: null,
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
    active: null,
    navLast: null,
    colRaf: 0,
    mode: storedMode(),
    comp: new Map(),
    threadOpen: new Map(),
    modal: null,
    verdict: "comment",
    busy: 0,
    posting: false,
    postError: null,
    seen: null,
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
    projectText: "",
    projectError: null,
    projectSending: false,
    hides: 0,
    shown: false,
    failed: false,
    listNotice: null,
    actionNotice: null,
    drawn: null,
    menuChoices: null,
    removal: null,
    address: null,
    target: null,
    mark: null,
    missing: null,
    link: null,
    tasks: null,
    epic: null,
    task: null,
    tmenu: null,
    tdialog: null,
    drag: null,
    diagram: null,
    runChoices: new Map(),
  };
  const F = { q: "", repo: "", project: "", done: "14" };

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
  const LOGO = '<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><rect width="22" height="22" rx="6" fill="#1f2328"/><path d="M6 7.5h10M6 14.5h7" stroke="#fff" stroke-width="1.7" stroke-linecap="round"/><path d="M6 11h10" stroke="#ff6b6b" stroke-width="1.7" stroke-linecap="round"/></svg>';

  const plural = (n, word, many) => `${n} ${n === 1 ? word : many || word + "s"}`;
  const baseName = (p) => p.split("/").pop();
  const dirName = (p) => (p.includes("/") ? p.slice(0, p.lastIndexOf("/") + 1) : "");
  const short = (sha) => (sha ? sha.slice(0, 7) : "");
  function shortRef(ref) {
    const prefix = ["refs/heads/", "refs/remotes/"].find((p) => ref.startsWith(p));
    return prefix ? ref.slice(prefix.length) : ref;
  }
  const isRemote = (ref) => ref.startsWith("refs/remotes/");
  const baseRef = (ref) => `<code class="ref" data-rl="base" data-remote="${isRemote(ref)}" title="${esc(shortRef(ref))}${isRemote(ref) ? ": a remote tracking branch, as the last fetch left it" : ""}">${esc(shortRef(ref))}</code>`;
  const reviewUrl = (repo, n) => `/r/${encodeURIComponent(repo)}/${n}`;
  const threadUrl = (id, k) => `${reviewUrl(S.repo, S.number)}/thread/${encodeURIComponent(id)}${k == null ? "" : `/${k}`}`;
  const apiUrl = (repo, n) => `/api/reviews/${encodeURIComponent(repo)}/${n}`;
  const blobUrl = (path, review) => `${review ? reviewUrl(review.repo, review.number) : reviewUrl(S.repo, S.number)}/blob/${path.split("/").map(encodeURIComponent).join("/")}`;
  const fileIndex = (path) => S.files.findIndex((f) => f.path === path);
  const fileOf = (path) => S.files.find((f) => f.path === path);
  const isMd = (f) => f.language === "markdown" && f.newText != null;
  const cssEsc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s);
  // A thread on the description has no path, so null names the description wherever a file path would go.
  const docOf = (anchor) => (anchor && "path" in anchor ? anchor.path : null);
  const newKey = (place) => `new:${place == null ? "" : place}`;
  function fmtDate(iso) {
    return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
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

  async function getJson(url, options) {
    const resp = await fetch(url, options);
    const body = await resp.json().catch(() => null);
    if (!resp.ok) throw Object.assign(new Error((body && body.error) || `${resp.status} ${resp.statusText}`), { status: resp.status });
    return body;
  }

  function send(method, path, body) {
    const options = { method, headers: { "X-Redline": "1" } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return getJson(`${apiUrl(S.repo, S.number)}${path}`, options);
  }

  const seenKey = (id) => `redline.seen.${id}`;
  const FULL_ID = /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/;
  function readSeen(id) {
    let pair = null;
    try {
      pair = JSON.parse(localStorage.getItem(seenKey(id)));
    } catch {
      return null;
    }
    const field = (value) => (typeof value === "string" && FULL_ID.test(value) ? value : null);
    const seen = pair && typeof pair === "object" ? { version: field(pair.version), head: field(pair.head) } : null;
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

  const newCount = () => (S.listing ? S.listing.reviews.filter((r) => r.new.length).length : 0);
  const badgeTitle = (n) => `${plural(n, "review")} ${n === 1 ? "has" : "have"} something new for you`;
  function newBadgeHtml(link) {
    const n = newCount();
    const attrs = `class="new-badge${n ? "" : " zero"}" data-rl="new-badge" data-count="${n}" title="${badgeTitle(n)}"`;
    const inner = `<span class="nb-words">New for you</span><b>${n}</b>`;
    return link ? `<a ${attrs} href="/">${inner}</a>` : `<span ${attrs}>${inner}</span>`;
  }
  // Every top bar holds the badge's place from the start, so that a listing arriving late fills it on any page.
  const badgeSlot = () => `<span class="badge-slot">${S.listing ? newBadgeHtml(!!S.repo) : ""}</span>`;
  function updateBadge() {
    if (!S.listing) return;
    const n = newCount();
    for (const slot of document.querySelectorAll(".badge-slot")) {
      const badge = slot.querySelector("[data-rl=new-badge]");
      if (!badge) {
        slot.innerHTML = newBadgeHtml(!!S.repo);
        continue;
      }
      badge.dataset.count = String(n);
      badge.title = badgeTitle(n);
      badge.classList.toggle("zero", !n);
      badge.querySelector("b").textContent = String(n);
    }
    fitTopbar();
  }

  // What names a choice of a menu across a redraw, so that the keyboard's focus stays on it.
  function choiceOf(el) {
    if (el.matches("a[href]")) return `[href="${cssEsc(el.getAttribute("href"))}"]`;
    if (el.matches("[data-rl=project-choice]")) return `[data-project="${cssEsc(el.dataset.project)}"]`;
    return el.matches("[data-rl=project-none]") ? "[data-rl=project-none]" : null;
  }

  function updateMenus() {
    const menu = S.menu === "reviews" ? document.querySelector("#chrome [data-rl=menu-panel]") : S.menu === "project" ? document.querySelector("#chrome .pm-choices") : null;
    if (!menu) return;
    const html = S.menu === "reviews" ? reviewsMenuHtml() : projectChoicesHtml(S.rv.review.project || "");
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
    if (S.repo) updateBadge();
    else {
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
  const agentTag = (m) => (isReviewer(m) ? "" : '<span class="tag tag-agent">Agent</span>');
  const throughTag = (m) => (m.through ? `<span class="through" data-rl="through">through ${esc(m.through)}</span>` : "");

  // What a finished review still takes, each at once and never as a draft.
  const FINISHED_TAKES = "messages, notes and a change of project";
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

  // An item's at is where it sits at the head the page shows, or null when it sits nowhere there.
  function itemsFor(doc) {
    const out = [];
    const at = (side, place) => place && { side, startLine: place.startLine, endLine: place.endLine };
    for (const t of S.rv.threads) {
      if (t.anchor && docOf(t.anchor) === doc) out.push({ kind: "thread", t, at: at(t.anchor.side, t.place) });
    }
    for (const d of S.rv.drafts) {
      if (d.kind === "thread" && docOf(d.anchor) === doc) out.push({ kind: "draft", d, at: at(d.anchor.side, d.place) });
    }
    for (const c of composersOf("comment", (x) => x.place === doc)) {
      const sits = sitting(c);
      out.push({ kind: "composer", c, at: sits && at(c.anchor.side, sits.place) });
    }
    return out;
  }

  const composersOf = (kind, match) => Array.from(S.comp.values()).filter((c) => c.kind === kind && match(c));

  // Rule 62: an open composer of a new comment sits where a thread with its anchor would, which only the description
  // shown can change for one on the description, the branch head for one on a file, and the merge base too for one
  // on removed lines.
  function readingOf(anchor, v) {
    if (!("path" in anchor)) return v.description;
    return anchor.side === "old" ? `${v.mergeBase} ${v.head}` : v.head;
  }
  const lineSpan = (anchor) => ({ startLine: anchor.startLine, endLine: anchor.endLine });
  // A composer keeps where its anchor sits for each read it was asked about, so that an answer for one read never
  // stands in for another's.
  const openedHere = (anchor) => new Map([[readingOf(anchor, S.rv), { position: lineSpan(anchor), place: lineSpan(anchor) }]]);
  const knows = (c, v) => !!c.places && c.places.has(readingOf(c.anchor, v));

  function sitting(c) {
    return (c.places && c.places.get(readingOf(c.anchor, S.rv))) || null;
  }

  // The request names the read it asks about, so the answer holds for that read whatever the review did since; an
  // anchor the server refuses would be refused when posted too, and sits nowhere. A request that fails otherwise
  // holds no read back: the composer is unplaced for that read, and the next poll reads and asks again.
  function askPlace(c, v) {
    const a = c.anchor;
    const reading = readingOf(a, v);
    if (c.asking && c.asking.anchor === a && c.asking.reading === reading) return c.asking.run;
    const state = { head: v.head || "", mergeBase: v.mergeBase || "", version: v.version };
    const query = new URLSearchParams(Object.assign("path" in a ? { path: a.path } : {}, { side: a.side, startLine: a.startLine, endLine: a.endLine, commit: a.commit }, state));
    const keep = (sits) => {
      if (c.anchor === a) c.places.set(reading, sits);
    };
    const run = getJson(`${apiUrl(S.repo, S.number)}/place?${query}`)
      .then(
        (got) => keep({ position: got.position, place: got.place }),
        (err) => {
          if (err.status >= 400 && err.status < 500) keep({ position: null, place: null });
        },
      )
      .finally(() => {
        if (c.asking && c.asking.run === run) c.asking = null;
      });
    c.asking = { anchor: a, reading, run };
    return run;
  }

  // Asked before a review read is shown, so that the page shows it with the place of every composer for it, also of
  // one opened while the answers were on their way; it answers the composers it asked about.
  async function placeComposers(v, asked = new Set()) {
    for (;;) {
      const due = composersOf("comment", (c) => !asked.has(c) && !knows(c, v));
      if (!due.length) return asked;
      for (const c of due) asked.add(c);
      await Promise.all(due.map((c) => askPlace(c, v)));
    }
  }

  // Rule 62: a comment whose lines are unchanged at the head shown takes them there, so that a post records that
  // head; one whose lines changed keeps the commit and lines it was opened on.
  function followLines() {
    for (const c of composersOf("comment", () => true)) {
      const sits = sitting(c);
      if (!sits || !sits.position) continue;
      const commit = !("path" in c.anchor) ? S.rv.version : c.anchor.side === "old" ? S.rv.mergeBase : S.rv.head;
      if (c.anchor.commit === commit && c.anchor.startLine === sits.position.startLine && c.anchor.endLine === sits.position.endLine) continue;
      c.anchor = Object.assign({}, c.anchor, sits.position, { commit });
      c.places = openedHere(c.anchor);
    }
  }

  // Only the read shown needs its answers: the next read asks for its own.
  function forgetOtherReads() {
    for (const c of composersOf("comment", () => true)) {
      const sits = sitting(c);
      c.places = sits ? new Map([[readingOf(c.anchor, S.rv), sits]]) : new Map();
    }
  }

  // A composer kept from a draft that went is made after the read is shown, so it waits under the heading for its
  // answer; one the read asked about already is not asked twice for it.
  function placeTheRest(asked) {
    const v = S.rv;
    const rest = composersOf("comment", (c) => !sitting(c) && !asked.has(c));
    if (!rest.length) return;
    Promise.all(rest.map((c) => askPlace(c, v))).then(() => {
      if (S.rv !== v) return;
      if (rest.some((c) => !knows(c, v))) S.stale = true;
      if (!rest.some(sitting)) return;
      followLines();
      rerender();
    });
  }

  // A place is no position, so a composer whose lines changed marks no rows.
  function marked(c) {
    const sits = c && sitting(c);
    return sits && sits.position ? Object.assign({ side: c.anchor.side }, sits.position) : null;
  }

  function itemHtml(it) {
    if (it.kind === "thread") return threadHtml(it.t);
    if (it.kind === "draft") return draftThreadHtml(it.d);
    return `<div class="new-wrap">${composerHtml(it.c)}</div>`;
  }

  function looseHtml(items, caption, hook) {
    return items.length ? `<div class="unplaced" data-rl="${hook}"><div class="unplaced-cap">${caption}</div>${items.map(itemHtml).join("")}</div>` : "";
  }

  function draftTools(id) {
    return `<span class="grow"></span><button type="button" class="btn xs" data-act="draft-edit" data-id="${esc(id)}">Edit</button><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(id)}">Delete</button>`;
  }

  function whenHtml(m, o) {
    if (o.draft) return '<span class="lbl lbl-draft">Draft</span>';
    const time = `<time datetime="${esc(m.at)}" title="${esc(fmtDate(m.at))}">${R.relTime(m.at)}</time>`;
    return o.number ? `<a class="msg-link" href="${threadUrl(o.thread, o.number)}" data-act="copy-link" data-rl="message-link">${time}</a>` : time;
  }
  const numberAttrs = (o) => (o.number ? ` data-number="${o.number}"` : "");
  const addressed = (thread, number) => (S.mark && S.mark.thread === thread && S.mark.message === number ? " addressed" : "");

  // A thread's messages are numbered from 1 in the order the page shows them, a verdict's summary among them.
  function messageNumbers(t) {
    const out = new Map();
    (t ? t.events : []).forEach((e, i) => {
      if (e.type === "message" || (e.type === "verdict" && e.summary)) out.set(i, out.size + 1);
    });
    return out;
  }

  const copyLinkHtml = (id) => `<button type="button" class="th-copy" data-act="copy-thread-link" data-rl="copy-thread-link" data-thread="${esc(id)}" title="Copy the address of this thread">${I.link}Copy link</button>`;

  function msgHtml(m, o) {
    const body = R.renderBody(m.body, o.lines || [], { canApply: o.canApply, applied: o.applied, doc: o.doc, textKey: o.textKey });
    const mi = o.index == null ? "" : ` data-mi="${o.index}"`;
    const mark = o.fresh ? '<span class="lbl lbl-new" data-rl="message-new">New</span>' : "";
    const marked = o.number ? addressed(o.thread, o.number) : "";
    return `<div class="msg ${isReviewer(m) ? "human" : "agent"}${o.draft ? " pending" : ""}${o.fresh ? " fresh" : ""}${marked}" data-rl="message"${mi}${numberAttrs(o)}>${avatar(m)}<div class="msg-main"><div class="msg-head"><span class="who">${esc(m.author)}</span>${throughTag(m)}${agentTag(m)}${whenHtml(m, o)}${mark}${o.tools || ""}</div><div class="msg-body prose">${body}</div></div></div>`;
  }

  function stateEventHtml(e) {
    const what = { resolve: "resolved the thread", reopen: "reopened the thread", apply: `applied the suggestion of message ${e.message + 1} as a pending edit` }[e.type];
    return `<div class="th-event">${e.type === "reopen" ? I.comment : I.check}<span><b>${esc(e.author)}</b> ${what}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
  }

  function outdatedHtml(t) {
    const a = t.anchor;
    const lines = firstEvent(t).lines || [];
    const rows = lines.map((text, i) => `<div class="od-line"><span class="od-n">${a.startLine + i}</span><span class="od-t">${esc(text) || " "}</span></div>`).join("");
    const what = a.side === "old" ? "The merge base has moved, or the branch no longer removes them." : "They have changed since.";
    return `<div class="od-src" data-rl="written-on"><div class="od-cap">Written on ${a.side === "old" ? "old " : ""}${lineWords(a.startLine, a.endLine)} at <code>${esc(short(a.commit))}</code>. ${what}</div>${rows}</div>`;
  }

  // A suggestion is applied from a message holding exactly one, on a file's new side lines that are current; the
  // server finds the suggestion the same way.
  function applyState(t, index, body) {
    if (t.events.some((e) => e.type === "apply" && e.message === index)) return "applied";
    const fits = !finished() && t.anchor && "path" in t.anchor && t.anchor.side === "new" && t.position;
    const found = R.parseBody(body).filter((seg) => seg.kind === "suggestion");
    const anchored = firstEvent(t).lines || [];
    const changes = found.length === 1 && (found[0].lines.length !== anchored.length || found[0].lines.some((line, i) => line !== anchored[i]));
    return fits && changes && !draftsOn(t.id, ["apply"]).some((d) => d.message === index) ? "open" : null;
  }

  function freshIn(t) {
    const cut = t.events.length - (t.newEvents || 0);
    return new Set(t.events.map((e, i) => (i >= cut && e.role === "agent" ? i : -1)).filter((i) => i >= 0));
  }
  const newDot = '<span class="tdot" data-rl="thread-new" title="New since you last looked"></span>';
  const newSince = () => (S.seenBefore ? "New since you last looked" : "New: you have not opened this review here before");

  function threadHtml(t) {
    const resolved = t.state === "resolved";
    const fresh = freshIn(t);
    const open = S.threadOpen.has(t.id) ? S.threadOpen.get(t.id) : !resolved;
    const replies = draftsOn(t.id, ["reply"]);
    const pendingState = draftsOn(t.id, ["resolve", "reopen", "apply"]);
    const lines = firstEvent(t).lines || [];
    const at = t.place || t.anchor;
    const labels = [];
    if (t.outdated) labels.push('<span class="lbl lbl-outdated">Outdated</span>');
    if (resolved) labels.push(`<span class="lbl lbl-resolved">${I.check}Resolved</span>`);
    if (replies.length) labels.push(`<span class="lbl lbl-draft">${plural(replies.length, "draft reply", "draft replies")}</span>`);
    for (const d of pendingState) labels.push(`<span class="lbl lbl-draft">${{ resolve: "Resolve", reopen: "Reopen", apply: "Apply" }[d.kind]} drafted</span>`);
    if (t.events.some((e) => e.type === "apply")) labels.push(`<span class="lbl lbl-applied">${I.check}Suggestion applied</span>`);
    const first = messagesOf(t)[0];
    const sum = open || !first ? "" : `<span class="th-sum"><b>${esc(first.author)}</b> ${throughTag(first)} ${esc(excerpt(first.body))}</span><span class="th-n">${plural(messagesOf(t).length, "message")}</span>`;
    const head = `<button type="button" class="th-head" data-act="toggle-thread" data-id="${t.id}" aria-expanded="${open}">${open ? I.down : I.right}${fresh.size ? newDot : ""}<span class="th-loc" data-rl="thread-lines">${locLabel(t.anchor.side, at.startLine, at.endLine)}</span>${labels.join("")}${sum}</button>`;
    const attrs = `data-rl="thread" data-thread="${t.id}"${t.place ? ` data-line="${t.place.endLine}"` : ""}${t.outdated ? ' data-outdated="true"' : ""}${staysOpen(t) ? " data-nav-thread" : ""} id="thread-${t.id}"`;
    const cls = `thread${resolved ? " resolved" : ""}${t.outdated ? " outdated" : ""}${open ? "" : " collapsed"}${fresh.size ? " has-news" : ""}${addressed(t.id, null)}`;
    if (!open) return `<div class="${cls}" ${attrs}>${head}${copyLinkHtml(t.id)}</div>`;
    let index = -1;
    const numbers = messageNumbers(t);
    const events = t.events
      .map((e, i) => {
        if (e.type !== "message") return ["resolve", "reopen", "apply"].includes(e.type) ? stateEventHtml(e) : "";
        index += 1;
        const state = applyState(t, index, e.body);
        return msgHtml(e, { lines, index, canApply: state === "open", applied: state === "applied", doc: docOf(t.anchor), fresh: fresh.has(i), thread: t.id, number: numbers.get(i), textKey: ["msg", t.id, i] });
      })
      .join("");
    const drafted = replies
      .map((d) => {
        const c = S.comp.get(`draft:${d.id}`);
        if (c) return `<div class="msg-edit">${composerHtml(c)}</div>`;
        return msgHtml(mine({ body: d.body }), { lines, draft: true, tools: draftTools(d.id), doc: docOf(t.anchor), textKey: ["draft", d.id] });
      })
      .join("");
    const pendingWhat = (d) => (d.kind === "apply" ? `Applies the suggestion of message ${d.message + 1} as a pending edit` : `${d.kind === "resolve" ? "Resolves" : "Reopens"} the thread`);
    const drafts = pendingState
      .map((d) => `<div class="th-event pending" data-rl="draft-state" data-draft="${esc(d.id)}"><span class="lbl lbl-draft">Draft</span><span>${pendingWhat(d)} when you post</span><span class="grow"></span><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div>`)
      .join("");
    const rc = S.comp.get(`reply:${t.id}`);
    const kept = composersOf("reply", (c) => c.thread === t.id && c !== rc)
      .map((c) => `<div class="msg-edit">${composerHtml(c)}</div>`)
      .join("");
    const reply = rc ? composerHtml(rc) : `<button type="button" class="reply-fake" data-act="open-reply" data-id="${t.id}">Write a reply</button>`;
    const toggle = finished() || draftsOn(t.id, ["resolve", "reopen"]).length ? "" : `<button type="button" class="btn" data-act="${resolved ? "reopen" : "resolve"}" data-id="${t.id}">${resolved ? "Reopen" : "Resolve"}</button>`;
    return `<div class="${cls}" ${attrs}>${head}${copyLinkHtml(t.id)}${t.outdated ? outdatedHtml(t) : ""}<div class="th-msgs">${events}${drafted}${drafts}${kept}</div><div class="th-foot${rc ? " has-cmp" : ""}">${reply}${toggle}</div></div>`;
  }

  // The anchor and lines a draft's suggestions replace: a drafted thread's own while it is current, and a drafted
  // reply's thread's, as for a reply not drafted.
  function draftContext(d) {
    if (d.kind === "thread") return readable(d) ? { anchor: Object.assign({}, d.anchor, d.position), lines: R.anchorLines(textOf(docOf(d.anchor), d.anchor.side), d.position) } : { anchor: d.anchor, lines: d.lines || [] };
    const t = threadById(d.thread);
    return t && t.anchor && t.position ? { anchor: Object.assign({}, t.anchor, t.position), lines: firstEvent(t).lines || [] } : { anchor: null, lines: [] };
  }

  function draftThreadHtml(d) {
    const c = S.comp.get(`draft:${d.id}`);
    const at = d.place || d.anchor;
    const note = d.position ? "New thread, held until you post" : `New thread on ${lineWords(d.anchor.startLine, d.anchor.endLine)} at <code>${esc(short(d.anchor.commit))}</code>, which have changed since`;
    const head = `<div class="th-head static"><span class="th-loc">${locLabel(d.anchor.side, at.startLine, at.endLine)}</span><span class="lbl lbl-draft">Draft</span><span class="th-note">${note}</span></div>`;
    const lines = draftContext(d).lines;
    const body = c ? `<div class="msg-edit">${composerHtml(c)}</div>` : `<div class="th-msgs">${msgHtml(mine({ body: d.body }), { lines, draft: true, tools: draftTools(d.id), doc: docOf(d.anchor), textKey: ["draft", d.id] })}</div>`;
    return `<div class="thread draft" data-rl="draft" data-draft="${esc(d.id)}" data-nav-thread>${head}${body}</div>`;
  }

  const SUBMIT = {
    comment: ["Save draft", "Comment"],
    reply: ["Save draft reply", "Reply"],
    conv: ["Save draft", "Comment"],
  };

  function submitLabel(c) {
    if (c.kind === "draft") return "Update draft";
    return SUBMIT[c.kind][modeNow() === "scratch" ? 0 : 1];
  }
  function hintFor(c) {
    if (c.kind === "draft") return "Still a draft until Post all.";
    if (finished()) return c.kind === "comment" ? `The review is ${S.rv.review.state} and takes no new threads; copy the text or cancel.` : `The review is ${S.rv.review.state}: messages post at once.`;
    return S.mode === "scratch" ? "Scratch mode: kept as a draft until Post all." : "Direct mode: posts at once.";
  }
  function placeholderFor(c) {
    if (c.kind === "reply") return "Write a reply";
    if (c.kind === "conv") return "Add to the conversation";
    if (c.kind === "summary") return "Sum up the review (optional)";
    return "Leave a comment";
  }

  // The lines a suggestion replaces: those of a new side anchor at the head the page shows, on an open review.
  function suggestLines(c) {
    return !finished() && c.anchor && c.anchor.side === "new" && c.lines && c.lines.length ? c.lines : null;
  }

  function quoteHtml(c) {
    const a = c.anchor;
    const rows = c.lines.map((text, i) => `<div class="od-line"><span class="od-n">${a.startLine + i}</span><span class="od-t">${esc(text) || " "}</span></div>`).join("");
    return `<div class="cmp-ctx">${c.place == null ? "Description, " : ""}${locLabel(a.side, a.startLine, a.endLine)} at <code>${esc(short(a.commit))}</code></div><div class="od-src cmp-quote">${rows}</div>`;
  }

  // The file a comment's thread is on, whose folder the comment's relative links start from.
  function commentDoc(c) {
    if (c.kind === "comment") return c.place;
    const d = c.draft && draftById(c.draft);
    if (d && d.kind === "thread") return docOf(d.anchor);
    const t = threadById(c.thread || (d && d.thread));
    return t ? docOf(t.anchor) : null;
  }

  function composerHtml(c) {
    const k = esc(c.key);
    const tab = (id, label) => `<button type="button" class="cmp-tab${c.tab === id ? " on" : ""}" data-act="cmp-tab" data-key="${k}" data-tab="${id}">${label}</button>`;
    const suggest = suggestLines(c) ? `<button type="button" class="btn xs ghost" data-act="cmp-suggest" data-key="${k}" title="Insert a suggestion block with the anchored lines">${I.suggest}Suggest change</button>` : "";
    const ctx = c.kind === "comment" ? quoteHtml(c) : "";
    const rows = Math.min(Math.max(c.text.split("\n").length + 1, c.kind === "summary" ? 4 : 5), 16);
    const preview = c.text.trim() ? R.renderBody(c.text, suggestLines(c) || [], { doc: commentDoc(c), newTab: true, textKey: ["comp", c.key] }) : '<p class="muted">Nothing to preview.</p>';
    const area = c.tab === "preview" ? `<div class="cmp-preview prose">${preview}</div>` : `<textarea class="cmp-text" data-key="${k}" rows="${rows}" placeholder="${placeholderFor(c)}">${esc(c.text)}</textarea>`;
    const cancel = `<button type="button" class="btn" data-act="cmp-cancel" data-key="${k}"${c.key === "conv" && !c.text ? " hidden" : ""}>${c.key === "conv" ? "Clear" : "Cancel"}</button>`;
    const foot =
      c.kind === "summary"
        ? ""
        : `<div class="cmp-foot"><span class="cmp-hint">${hintFor(c)}</span><span class="grow"></span>${cancel}<button type="button" class="btn primary" data-act="cmp-submit" data-rl="composer-submit" data-key="${k}"${canSubmit(c) ? "" : " disabled"}>${submitLabel(c)}</button></div>`;
    const scratch = modeNow() === "scratch" || c.kind === "draft" ? " scratch" : "";
    const block = (kind, label) => `<button type="button" class="btn xs ghost" data-act="cmp-block" data-kind="${kind}" data-key="${k}" data-rl="insert-${kind}" title="Put an empty ${label} block that runs into the text; Shift Enter in it runs it">${I.plus}${label}</button>`;
    const blocks = `<span class="cmp-blocks"><span class="muted">Code that runs:</span>${block("sql", "SQL")}${block("python", "Python")}</span>`;
    const strip = c.tab === "write" ? `<div class="rl-run-strip" data-rl="run-strip" data-key="${k}">${stripHtml(c.key)}</div>` : "";
    return `<div class="composer kind-${c.kind}${scratch}" data-rl="composer" data-key="${k}"><div class="cmp-tabs">${tab("write", "Write")}${tab("preview", "Preview")}<span class="grow"></span>${blocks}${suggest}</div>${ctx}${area}${strip}${foot}</div>`;
  }

  const canSubmit = (c) => !c.sending && !!c.text.trim() && !(finished() && c.kind === "comment");

  // A submit button is disabled while its text is on its way, so that a click then is not lost without a word.
  function syncButtons(c) {
    for (const btn of document.querySelectorAll(`[data-act="cmp-submit"][data-key="${cssEsc(c.key)}"], [data-act="editor-save"][data-key="${cssEsc(c.key)}"]`)) {
      btn.disabled = btn.dataset.act === "editor-save" ? !canSave(c) : !canSubmit(c);
    }
  }

  function composer(key, init) {
    if (!S.comp.has(key)) S.comp.set(key, Object.assign({ key, text: "", tab: "write" }, init));
    return S.comp.get(key);
  }

  // Rule 65: a thread, a draft and a comment being written have as many lines around them shown as git's diff gives
  // a change. Rule 66: a fold opens this many lines at a time.
  const CONTEXT = 3;
  const STEP = 20;

  // Rule 65: the unchanged lines between changes fold, but for the lines the reader opened and those near what sits
  // on the file, wherever it sits. Each part left folded is one row, and the last one before a change carries that
  // change's heading, so that the heading stays above the change while lines open under it.
  function rowsFor(file, extent, items) {
    const full = R.fileRows(file, "full");
    if (extent === "full") return full;
    const gaps = [];
    let cur = [];
    let next = 0;
    for (const r of full) {
      if (r.hunk == null) cur.push(r);
      else if (r.hunk >= next) {
        gaps[r.hunk] = cur;
        cur = [];
        next = r.hunk + 1;
      }
    }
    const last = file.hunks.length;
    gaps[last] = cur;
    const opened = S.expanded.get(file.path) || [];
    const at = items.filter((it) => it.at).map((it) => it.at);
    const line = (a, r) => (a.side === "old" ? r.oldNo : r.newNo);
    const shown = (r) => opened.some(([a, b]) => r.oldNo >= a && r.oldNo <= b) || at.some((a) => line(a, r) >= a.startLine - CONTEXT && line(a, r) <= a.endLine + CONTEXT);
    const stretch = (g) => {
      const gap = gaps[g] || [];
      const on = gap.map(shown);
      const out = [];
      for (let i = 0; i < gap.length; ) {
        let j = i + 1;
        while (j < gap.length && on[j] === on[i]) j += 1;
        if (on[i]) out.push(...gap.slice(i, j));
        else out.push({ type: "hunk", hunk: null, oldFrom: gap[i].oldNo, oldTo: gap[j - 1].oldNo, newFrom: gap[i].newNo, newTo: gap[j - 1].newNo, first: g === 0 && i === 0, last: g === last && j === gap.length, hidden: j - i, oldNo: null, newNo: null, text: "" });
        i = j;
      }
      return out;
    };
    const out = [];
    for (const r of R.fileRows(file, "hunks")) {
      if (r.type !== "hunk") {
        out.push(r);
        continue;
      }
      const before = stretch(r.hunk);
      const fold = before.findLast((x) => x.type === "hunk");
      if (fold) fold.hunk = r.hunk;
      out.push(...before);
      if (!before.length) out.push(r);
    }
    out.push(...stretch(last));
    return out;
  }

  function hunkHtml(file, r, cols) {
    const h = r.hunk == null ? null : file.hunks[r.hunk];
    const heading = h ? `<span class="hrange">@@ -${h.oldStart},${h.oldLines} +${h.newStart},${h.newLines} @@</span><span class="hctx">${esc(h.header || "")}</span>` : "";
    return `<tr class="hunk"><td class="code" colspan="${cols}">${r.hidden ? foldHtml(file, r) : ""}${heading}</td></tr>`;
  }

  // Rule 66: a fold opens a step next to the rows under it, a step next to those over it, or whole; one at the top
  // of the file has nothing over it, one at its end nothing under it, and one no longer than a step opens only whole.
  function foldHtml(file, r) {
    const open = (hook, from, to, icon, label) => `<button type="button" class="link hmore" data-act="expand" data-rl="${hook}" data-path="${esc(file.path)}" data-from="${from}" data-to="${to}">${icon}${label}</button>`;
    const steps = r.hidden > STEP;
    const down = steps && !r.first ? open("fold-down", r.oldFrom, r.oldFrom + STEP - 1, I.foldDown, `Show lines ${r.newFrom} to ${r.newFrom + STEP - 1}`) : "";
    const up = steps && !r.last ? open("fold-up", r.oldTo - STEP + 1, r.oldTo, I.foldUp, `Show lines ${r.newTo - STEP + 1} to ${r.newTo}`) : "";
    const all = open("fold-all", r.oldFrom, r.oldTo, I.unfold, `Show all ${plural(r.hidden, "line")}`);
    return `<span class="fold" data-rl="fold" data-hidden="${r.hidden}" data-from="${r.oldFrom}" data-to="${r.oldTo}">${down}${all}${up}</span>`;
  }

  // A thread on the old side sits on removed lines, so only their numbers start one; and only on an open review.
  function numCell(side, row, cls, named) {
    const n = side === "old" ? row.oldNo : row.newNo;
    if (n == null) return `<td class="num${cls}"></td>`;
    const act = finished() ? "" : ' data-act="line"';
    const hook = side === "new" || row.type === "del" ? ` data-rl="line"${act} data-side="${side}" data-line="${n}"` : "";
    const plus = hook && act ? `<button type="button" class="ln-plus" data-rl="line-plus" tabindex="-1" title="Comment on this line; drag over other lines, or shift click one, to take the lines between too">+</button>` : "";
    return `<td class="num${cls}"${hook}${named ? ` data-${side}="${n}"` : ""}>${n}${plus}</td>`;
  }
  function marker(row) {
    return row.type === "add" ? "+" : row.type === "del" ? "-" : "";
  }
  function selected(sel, side, n) {
    return !!sel && sel.side === side && n != null && n >= sel.startLine && n <= sel.endLine;
  }

  // A row names its lines, and a side by side cell its own, so that a drag marks them without drawing the file anew;
  // the split's source shows one number, the old one on a removed line.
  function uniRow(file, r, start, sel, compact) {
    const on = selected(sel, "old", r.oldNo) || selected(sel, "new", r.newNo);
    const nums = compact ? numCell(r.type === "del" ? "old" : "new", r, "") : numCell("old", r, "") + numCell("new", r, "");
    const line = `${r.oldNo != null ? ` data-old="${r.oldNo}"` : ""}${r.type !== "del" && r.newNo != null ? ` data-new="${r.newNo}"` : ""}`;
    return `<tr class="ln ${r.type}${on ? " sel" : ""}"${line}${start ? " data-nav-change" : ""}>${nums}<td class="code"><span class="mk">${marker(r)}</span>${R.rowHtml(file, r) || " "}</td></tr>`;
  }

  function sbsRow(file, p, start, sel) {
    const cell = (row, side) => {
      if (!row) return '<td class="num empty"></td><td class="code empty"></td>';
      const on = selected(sel, side, side === "old" ? row.oldNo : row.newNo) ? " sel" : "";
      return `${numCell(side, row, ` ${row.type}${on}`, true)}<td class="code ${row.type}${on}"><span class="mk">${marker(row)}</span>${R.rowHtml(file, row, side) || " "}</td>`;
    };
    return `<tr class="ln pair"${start ? " data-nav-change" : ""}>${cell(p.left, "old")}${cell(p.right, "new")}</tr>`;
  }

  function diffHtml(file, rows, layout, items) {
    const sbs = layout === "sbs";
    const compact = layout === "compact";
    const cols = sbs ? 4 : compact ? 2 : 3;
    const sel = takingOn(file.path) || marked(S.comp.get(newKey(file.path)));
    const out = [];
    const placed = new Set();
    const emit = (cands) => {
      for (const it of items) {
        if (!it.at || placed.has(it) || !cands.some((r) => r && R.rowMatchesAnchor(r, it.at))) continue;
        placed.add(it);
        out.push(`<tr class="item"><td colspan="${cols}">${itemHtml(it)}</td></tr>`);
      }
    };
    let prev = null;
    for (const r of sbs ? R.sideBySide(rows) : rows) {
      if (r.type === "hunk") {
        out.push(hunkHtml(file, sbs ? r.left : r, cols));
        prev = null;
        continue;
      }
      const start = r.change != null && r.change !== prev;
      out.push(sbs ? sbsRow(file, r, start, sel) : uniRow(file, r, start, sel, compact));
      prev = r.change;
      emit(sbs ? [r.left, r.right] : [r]);
    }
    const colg = sbs ? '<col class="c-num"><col><col class="c-num"><col>' : compact ? '<col class="c-num"><col>' : '<col class="c-num"><col class="c-num"><col>';
    const outdated = items.filter((it) => !it.at);
    const unseen = items.filter((it) => it.at && !placed.has(it));
    return `${looseHtml(outdated, "On lines that have changed since", "changed-since")}${looseHtml(unseen, "On lines this view does not show", "not-shown")}<table class="diff ${layout}"><colgroup>${colg}</colgroup><tbody>${out.join("")}</tbody></table>`;
  }

  // Mermaid is most of the page's script weight, so it is fetched only for a page that shows a diagram.
  let mermaidScript = null;
  function renderMermaid(root) {
    if (!root.querySelector("pre.mermaid")) return Promise.resolve();
    if (!mermaidScript) {
      mermaidScript = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "/static/vendor/mermaid.min.js";
        script.onload = resolve;
        script.onerror = () => reject(new Error("mermaid did not load"));
        document.head.appendChild(script);
      });
    }
    return mermaidScript.then(() => R.renderMermaid(root, false)).then(() => offerLarge(root)).catch(() => {});
  }

  const ENLARGE = `<button type="button" class="dg-open" data-act="enlarge-diagram" data-rl="enlarge-diagram" aria-label="Enlarge the diagram" title="Enlarge the diagram">${I.enlarge}</button>`;

  // Rule 61: a drawn diagram opens large from its control or from a click on it.
  function offerLarge(root) {
    for (const block of root.querySelectorAll(".rl-mermaid")) {
      if (!R.drawnDiagram(block) || block.querySelector("[data-rl=enlarge-diagram]")) continue;
      block.dataset.act = "enlarge-diagram";
      block.insertAdjacentHTML("beforeend", ENLARGE);
    }
  }

  // The dialog stands apart from the overlay of the other dialogs, which it may open over and which a poll redraws.
  // A poll may also draw the page anew under it, so the diagram's control is known by its place among the page's.
  let diagramsOpened = 0;
  const enlargeControls = () => Array.from(document.querySelectorAll("[data-rl=enlarge-diagram]"));
  function openDiagram(block) {
    if (S.diagram) return;
    const drawn = R.drawnDiagram(block);
    diagramsOpened += 1;
    const svg = R.renamedCopy(drawn, `rl-large-${diagramsOpened}-`);
    svg.removeAttribute("style");
    const layer = document.createElement("div");
    layer.className = "dg-back";
    layer.dataset.act = "diagram-bg";
    layer.dataset.rl = "diagram-backdrop";
    layer.innerHTML = `<div class="dg" role="dialog" aria-modal="true" aria-label="The diagram, large" data-rl="diagram-dialog" tabindex="-1"><div class="dg-stage" data-rl="diagram-stage"></div><div class="dg-tools"><button type="button" class="btn sm" data-act="diagram-fit" data-rl="diagram-fit" title="Show the whole diagram">Fit</button><button type="button" class="icon-btn" data-act="diagram-close" data-rl="diagram-close" aria-label="Close" title="Close">${I.x}</button></div></div>`;
    const frame = layer.querySelector(".dg");
    const stage = layer.querySelector(".dg-stage");
    stage.append(svg);
    document.body.append(layer);
    const view = drawn.viewBox.baseVal;
    const place = enlargeControls().indexOf(block.querySelector("[data-rl=enlarge-diagram]"));
    const d = { layer, frame, stage, svg, place, w: view.width, h: view.height, fit: 1, s: 1, x: 0, y: 0, pointers: new Map(), pressedOutside: false, releasedOutside: false };
    S.diagram = d;
    // Browsers differ in where they send the click that ends a drag, so a click outside is judged by its press and release.
    layer.addEventListener("pointerdown", (e) => {
      d.pressedOutside = !frame.contains(e.target);
    });
    layer.addEventListener("pointerup", (e) => {
      // A touch delivers its release to the element it pressed, wherever the finger lifts, so the place decides.
      const at = frame.getBoundingClientRect();
      d.releasedOutside = e.clientX < at.left || e.clientX > at.right || e.clientY < at.top || e.clientY > at.bottom;
    });
    layer.addEventListener("wheel", (e) => wheelDiagram(d, e), { passive: false });
    frame.addEventListener("pointerdown", (e) => pressDiagram(d, e));
    frame.addEventListener("pointermove", (e) => moveDiagram(d, e));
    frame.addEventListener("lostpointercapture", (e) => d.pointers.delete(e.pointerId));
    fitDiagram(d);
    frame.focus();
  }

  function closeDiagram() {
    const d = S.diagram;
    S.diagram = null;
    d.layer.remove();
    const again = enlargeControls()[d.place];
    if (again) again.focus({ preventScroll: true });
  }

  function fitDiagram(d) {
    const [w, h] = [d.stage.clientWidth, d.stage.clientHeight];
    d.fit = Math.min(w / d.w, h / d.h);
    d.s = d.fit;
    d.x = (w - d.w * d.s) / 2;
    d.y = (h - d.h * d.s) / 2;
    placeDiagram(d);
  }

  function placeDiagram(d) {
    d.svg.style.width = `${d.w * d.s}px`;
    d.svg.style.height = `${d.h * d.s}px`;
    d.svg.style.transform = `translate(${d.x}px, ${d.y}px)`;
  }

  // From the whole diagram up to eight times that.
  function zoomDiagram(d, x, y, factor) {
    const s = Math.min(8 * d.fit, Math.max(d.fit, d.s * factor));
    d.x = x - ((x - d.x) * s) / d.s;
    d.y = y - ((y - d.y) * s) / d.s;
    d.s = s;
    placeDiagram(d);
  }

  function wheelDiagram(d, e) {
    e.preventDefault();
    if (!d.frame.contains(e.target)) return;
    const at = d.stage.getBoundingClientRect();
    // Firefox counts a mouse wheel in lines, and a touchpad's pinch comes as a wheel with ctrlKey in small steps.
    const step = e.deltaY * (e.deltaMode === 1 ? 16 : 1) * (e.ctrlKey ? 0.01 : 0.002);
    zoomDiagram(d, e.clientX - at.left, e.clientY - at.top, Math.exp(-step));
  }

  function spreadOf(pointers) {
    const all = Array.from(pointers.values());
    const x = all.reduce((sum, p) => sum + p[0], 0) / all.length;
    const y = all.reduce((sum, p) => sum + p[1], 0) / all.length;
    return { x, y, apart: all.length > 1 ? Math.hypot(all[0][0] - all[1][0], all[0][1] - all[1][1]) : 0 };
  }

  function pressDiagram(d, e) {
    if (e.button || e.target.closest(".dg-tools")) return;
    d.frame.setPointerCapture(e.pointerId);
    d.pointers.set(e.pointerId, [e.clientX, e.clientY]);
  }

  function moveDiagram(d, e) {
    if (!d.pointers.has(e.pointerId)) return;
    const before = spreadOf(d.pointers);
    d.pointers.set(e.pointerId, [e.clientX, e.clientY]);
    const after = spreadOf(d.pointers);
    d.x += after.x - before.x;
    d.y += after.y - before.y;
    const at = d.stage.getBoundingClientRect();
    zoomDiagram(d, after.x - at.left, after.y - at.top, before.apart && after.apart ? after.apart / before.apart : 1);
  }

  // Tab and Shift+Tab go round the dialog's controls, from the frame that holds the focus first.
  function tabInDiagram(d, back) {
    const controls = Array.from(d.layer.querySelectorAll("button"));
    const at = controls.indexOf(document.activeElement);
    const n = controls.length;
    controls[at < 0 ? (back ? n - 1 : 0) : (at + (back ? n - 1 : 1)) % n].focus();
  }

  // Bars sit in one column left of the text and badges in one right of it, so they are placed by measuring the
  // blocks after layout.
  function layoutGutter(inner, root, badges) {
    const g = inner.querySelector(".gutter");
    if (!g || !root.isConnected) return;
    const base = inner.getBoundingClientRect();
    const left = root.offsetLeft - 22;
    const bars = Array.from(root.querySelectorAll(".rl-block-added, .rl-block-changed")).map((el) => {
      const r = el.getBoundingClientRect();
      const added = el.classList.contains("rl-block-added");
      return `<div class="gbar ${added ? "added" : "changed"}" style="left:${left}px;top:${Math.round(r.top - base.top)}px;height:${Math.max(Math.round(r.height), 6)}px" title="${added ? "Added" : "Changed"} on this branch"></div>`;
    });
    // Blocks that start too close together for two badges, as a table and its header row, share one.
    const marks = [];
    const tops = Array.from(badges || [], ([block, list]) => ({ top: Math.round(block.getBoundingClientRect().top - base.top), list })).sort((a, b) => a.top - b.top);
    for (const mark of tops) {
      const last = marks[marks.length - 1];
      if (last && mark.top - last.top < BADGE_ROOM) last.list = last.list.concat(mark.list);
      else marks.push(mark);
    }
    const right = root.offsetLeft + root.offsetWidth + 10;
    g.innerHTML = bars.join("") + marks.map((mark) => badgeHtml(mark.list, right, mark.top)).join("");
  }

  const itemSelector = (it) => (it.kind === "thread" ? `[data-rl=thread][data-thread="${it.t.id}"]` : `[data-rl=draft][data-draft="${it.d.id}"]`);

  // A badge stands for the threads and drafted threads on a block of the split's rendered side.
  function badgeHtml(list, left, top) {
    const live = list.some((it) => it.kind === "draft" || it.t.state === "open");
    const drafted = list.some((it) => it.kind === "draft");
    const what = plural(list.length, "thread");
    return `<button type="button" class="gbadge${live ? " live" : ""}${drafted ? " has-draft" : ""}" style="left:${left}px;top:${top}px" data-act="badge" data-rl="split-badge" data-items="${esc(list.map(itemSelector).join(", "))}" title="${what} here; show ${list.length === 1 ? "it" : "the first"} in the source">${I.comment}<span>${list.length}</span></button>`;
  }

  // Rendered text has only new side lines, so an item on removed lines sits by the next line kept.
  function renderedLine(at, rows) {
    if (at.side !== "old") return at.endLine;
    const i = rows ? rows.findIndex((r) => R.rowMatchesAnchor(r, at)) : -1;
    for (let j = Math.max(i, 0); rows && j < rows.length; j += 1) if (rows[j].newNo != null && rows[j].type !== "del") return rows[j].newNo;
    return Infinity;
  }

  // Items sit right after their block, in markup the block's parent takes: inside a list item, so that no item is
  // added to the count of an ordered list, and a row after a row.
  function placeAfter(block, html) {
    const items = `<div class="flow-items">${html}</div>`;
    if (block.tagName === "LI") {
      const nested = Array.from(block.children).find((c) => c.matches("ul, ol"));
      if (nested) nested.insertAdjacentHTML("beforebegin", items);
      else block.insertAdjacentHTML("beforeend", items);
    }
    else if (block.tagName === "TR") block.insertAdjacentHTML("afterend", `<tr class="flow-tr"><td colspan="${block.children.length}">${items}</td></tr>`);
    else if (block.tagName === "THEAD" || block.tagName === "TBODY") block.closest("table").insertAdjacentHTML("afterend", items);
    else block.insertAdjacentHTML("afterend", items);
  }

  const spans = (el, y, least) => {
    const r = el.getBoundingClientRect();
    return r.top <= y && y < Math.max(r.bottom, r.top + (least || 0));
  };

  // The block a comment starts on is the one at the pointer's height, so that the whole band from the button in the
  // margin to the text keeps the button; of nested blocks there, as an item in its list, the innermost, which comes
  // last in the document. Below a block shorter than the button, as a rule, the band goes on for the button's height
  // where no other block is. Threads placed among the blocks hold no button.
  function blockAtHeight(root, y, x) {
    if (Array.from(root.querySelectorAll(".flow-items")).some((el) => spans(el, y))) return null;
    let found = null;
    let near = null;
    for (const block of root.querySelectorAll("[data-ls]")) {
      if (spans(block, y)) found = block;
      else if (spans(block, y, HOVER_BAND)) near = block;
    }
    // Outputs side by side share their height: the one under the pointer is meant, or, in the margin, the first.
    const beside = found && found.matches(".rl-cmp-cols > [data-ls]") ? Array.from(found.parentElement.children).filter((el) => spans(el, y)) : [];
    if (beside.length > 1) found = beside.find((el) => el.getBoundingClientRect().left <= x && x < el.getBoundingClientRect().right) || (x < beside[0].getBoundingClientRect().left ? beside[0] : found);
    return found || near;
  }

  // Rendered text with its threads after their blocks; in a split, where the threads sit in the source beside it,
  // with a badge by each block that has threads, and the changes left to the source rows to step through.
  function mountMarkdown(inner, text, place, rows, split) {
    if (inner._ro) inner._ro.disconnect();
    inner.innerHTML = '<div class="gutter"></div>';
    const root = R.renderMarkdown(text, place, { textKey: place == null ? ["desc"] : ["file", place] });
    root.dataset.place = place == null ? "" : place;
    inner.appendChild(root);
    if (rows) {
      R.markBlocks(root, rows);
      if (!split) for (const el of root.querySelectorAll(".rl-block-added, .rl-block-changed")) el.setAttribute("data-nav-change", "");
    }
    const items = itemsFor(place).filter((it) => !split || it.kind !== "composer");
    // A badge stands by the part of a runnable block its lines are on, its code or an output, while threads placed in
    // the text follow the whole block. Badges are grouped as the blocks stand when they are laid out, since a block's
    // outputs can be drawn again in another view.
    const grouped = () => {
      const found = new Map();
      const away = [];
      for (const it of items) {
        const at = it.at && R.blockForLine(root, renderedLine(it.at, rows));
        const block = at && (split ? at : at.closest("[data-rl=runnable]") || at);
        if (!block) {
          away.push(it);
          continue;
        }
        if (!found.has(block)) found.set(block, []);
        found.get(block).push(it);
      }
      return { groups: found, loose: away };
    };
    const { groups, loose } = grouped();
    if (!split) {
      for (const [block, list] of groups) placeAfter(block, list.map(itemHtml).join(""));
      if (loose.length) root.insertAdjacentHTML("afterbegin", `<div class="flow-items">${looseHtml(loose, "On lines that have changed since", "changed-since")}</div>`);
    }
    const tool = document.createElement("div");
    tool.className = "hovertool";
    inner.appendChild(tool);
    inner.addEventListener("mousemove", (e) => {
      if (tool.contains(e.target) || finished()) return;
      // In the margin, the plus shown stays while the pointer stays at its block's height, so that it can be reached.
      if (tool._block && tool._block.isConnected && e.clientX < root.getBoundingClientRect().left && spans(tool._block, e.clientY) && tool.classList.contains("show")) return;
      const b = blockAtHeight(root, e.clientY, e.clientX);
      tool._block = b;
      if (!b) {
        tool.classList.remove("show");
        return;
      }
      const [ls, le] = R.lineRange(b);
      const view = (inner.closest(".split-pane") || scroller() || document.documentElement).getBoundingClientRect();
      tool.style.top = `${Math.round(Math.max(b.getBoundingClientRect().top, view.top) - inner.getBoundingClientRect().top)}px`;
      // An output beside another has its plus on its own left edge, where the pointer reaches it from inside the output.
      const left = b.getBoundingClientRect().left - root.getBoundingClientRect().left;
      tool.style.left = `${left > 1 && b.matches(".rl-cmp-cols > [data-ls]") ? root.offsetLeft + left - 14 : root.offsetLeft - 52}px`;
      tool.innerHTML = `<button type="button" class="ht-btn primary" data-act="block-comment" data-place="${place == null ? "" : esc(place)}" data-desc="${place == null}" data-from="${ls}" data-to="${le}" title="Comment on ${lineWords(ls, le)}">${I.plus}</button>`;
      tool.classList.add("show");
    });
    inner.addEventListener("mouseleave", () => tool.classList.remove("show"));
    const layout = () => layoutGutter(inner, root, split ? grouped().groups : null);
    inner._layout = layout;
    layout();
    renderMermaid(root).then(layout);
    inner._ro = new ResizeObserver(layout);
    inner._ro.observe(root);
    return root;
  }

  const LEGEND = '<span class="legend"><i class="lgd-added"></i>Added</span><span class="legend"><i class="lgd-changed"></i>Changed</span>';

  function mountRendered(card, f) {
    const body = card.querySelector(".card-body");
    body.innerHTML += `<div class="flow-cap"><span>Rendered at <code>${esc(short(S.rv.head))}</code></span><span class="grow"></span>${LEGEND}</div><div class="ren-inner flow-inner"></div>`;
    mountMarkdown(body.querySelector(".ren-inner"), f.newText, f.path, R.fileRows(f, "full"));
  }

  // The split fills the files column below the card's head, so that both panes scroll inside the view.
  function sizeSplit(card) {
    const split = card.querySelector(".split");
    const col = document.getElementById("col");
    if (split && col) split.style.height = `${Math.max(360, col.clientHeight - card.querySelector(".card-head").offsetHeight - 2)}px`;
  }

  // The whole file's source with its threads and pending edits on the left and the file rendered at head on the
  // right, each scrolling on its own and kept aligned by source line.
  function mountSplit(card, f, items) {
    const body = card.querySelector(".card-body");
    const rows = R.fileRows(f, "full");
    const span = `${esc(short(S.rv.mergeBase))} to ${esc(short(S.rv.head))}`;
    const source = `<div class="split-col"><div class="split-cap"><b>Source</b><span>the whole file, threads inline</span><span class="grow"></span><code>${span}</code></div><div class="split-pane" data-rl="split-source">${editsHtml(f.path)}${diffHtml(f, rows, "compact", items)}<div class="pane-end"></div></div></div>`;
    const rendered = `<div class="split-col"><div class="split-cap"><b>Rendered</b><span>at <code>${esc(short(S.rv.head))}</code></span><span class="grow"></span>${LEGEND}</div><div class="split-pane" data-rl="split-rendered"><div class="ren-inner"></div><div class="pane-end"></div></div></div>`;
    body.innerHTML = `<div class="split">${source}${rendered}</div>`;
    sizeSplit(card);
    const left = body.querySelector("[data-rl=split-source]");
    const right = body.querySelector("[data-rl=split-rendered]");
    const root = mountMarkdown(right.querySelector(".ren-inner"), f.newText, f.path, rows, true);
    left._sync = R.syncScroll(left, right, root);
    // Text wraps anew when the split changes size, so the rendered side aligns again with the source rows; rendered
    // text that grows or shrinks by itself, as when an image or a diagram arrives, keeps the text in view in place.
    const split = body.querySelector(".split");
    left._ro = new ResizeObserver((entries) => (entries.some((e) => e.target === split) ? left._sync.fromDiff() : left._sync.keepRendered()));
    left._ro.observe(split);
    left._ro.observe(root);
  }

  function statBar(f) {
    const total = f.additions + f.deletions;
    const add = total ? Math.round((f.additions / total) * 5) : 0;
    let s = "";
    for (let i = 0; i < 5; i += 1) s += `<i class="${i < add ? "a" : f.deletions && i >= add ? "d" : "n"}"></i>`;
    return `<span class="sbar" aria-hidden="true">${s}</span>`;
  }

  function seg(name, path, opts, cur, hook) {
    const buttons = opts.map(([v, label]) => {
      const rl = hook ? ` data-rl="${hook}" data-${hook}="${v}"` : "";
      return `<button type="button" class="${v === cur ? "on" : ""}" data-act="set-${name}" data-path="${path}" data-val="${v}"${rl}>${label}</button>`;
    });
    return `<div class="seg" role="group">${buttons.join("")}</div>`;
  }

  function cardHeadHtml(f) {
    const closed = S.fileClosed.has(f.path);
    const p = esc(f.path);
    const ctr = [];
    if (!closed && !f.binary) {
      const v = viewOf(f);
      if (isMd(f)) ctr.push(seg("view", p, [["diff", "Diff"], ["rendered", "Rendered"], ["split", "Split"]], v, "view"));
      if (v === "diff" && f.hunks.length) {
        ctr.push(seg("layout", p, [["unified", "Unified"], ["sbs", "Side by side"]], layoutOf(f), "layout"));
        ctr.push(seg("extent", p, [["hunks", "Changes"], ["full", "Full file"]], extentOf(f), "extent"));
      }
    }
    if (!closed && !finished() && isMd(f)) {
      const editing = S.comp.get(`file:${f.path}`);
      ctr.push(`<button type="button" class="btn sm" data-act="edit-file" data-rl="edit-file" data-path="${p}" title="Edit the file; the change waits as a pending edit until the agent takes it in">${I.pencil}${editing && editing.text !== editing.base ? "Continue editing" : "Edit"}</button>`);
    }
    if (!closed && (T.isTask(f.path) || T.isEpic(f.path)) && f.newText != null) ctr.push(`<button type="button" class="btn sm" data-act="task-open" data-rl="show-in-tasks" data-path="${p}" title="Show it on the Tasks tab">Tasks</button>`);
    const open = S.rv.threads.filter((t) => t.anchor && t.anchor.path === f.path && t.state === "open").length;
    const edits = editCount(f.path);
    const chip = (open ? `<span class="chip chip-th" title="${plural(open, "open thread")}">${I.comment}${open}</span>` : "") + (edits ? `<span class="chip chip-edit" title="${plural(edits, "edit")} waiting for the agent">${I.pencil}${plural(edits, "edit")}</span>` : "");
    const del = f.deletions ? `<span class="d">${MINUS}${f.deletions}</span>` : "";
    return `<header class="card-head"><button type="button" class="icon-btn" data-act="toggle-file" data-path="${p}" title="${closed ? "Expand" : "Collapse"} this file">${closed ? I.right : I.down}</button><span class="st st-${esc(f.status)}" title="${STATUS[f.status] || esc(f.status)}">${esc(f.status)}</span><span class="path" title="${p}"><span class="pdir">${esc(dirName(f.path))}</span><span class="pbase">${esc(baseName(f.path))}</span></span><span class="dstat"><span class="a">+${f.additions}</span>${del}${statBar(f)}</span>${chip}<span class="grow"></span>${ctr.join("")}</header>`;
  }

  // The edits that wait on a file for the agent: pending ones in the review, and drafted edits and applied
  // suggestions; on a finished review nothing waits.
  function editCount(path) {
    if (finished()) return 0;
    const pending = S.rv.edits.filter((e) => e.path === path && e.state === "pending").length;
    const applying = S.rv.drafts.filter((d) => d.kind === "apply" && docOf((threadById(d.thread) || {}).anchor) === path).length;
    return pending + applying + S.rv.drafts.filter((d) => d.kind === "edit" && d.path === path).length;
  }

  // A pending edit's change as the rows of its hunks, without the patch's headers.
  function patchHtml(patch) {
    const lines = (patch || "").replace(/\n$/, "").split("\n");
    const start = lines.findIndex((l) => l.startsWith("@@"));
    const rows = (start < 0 ? [] : lines.slice(start)).map((l) => {
      if (l.startsWith("@@")) return `<div class="rl-sg-line rl-sg-ctx ep-hunk">${esc(l)}</div>`;
      const cls = { "+": "rl-sg-add", "-": "rl-sg-del" }[l[0]] || "rl-sg-ctx";
      return `<div class="rl-sg-line ${cls}"><span class="rl-sg-sign">${l[0] === "+" || l[0] === "-" ? l[0] : ""}</span>${esc(l.slice(1)) || " "}</div>`;
    });
    return `<div class="edit-diff">${rows.join("")}</div>`;
  }

  const editOf = (id) => S.rv.edits.find((e) => e.id === id) || { id, path: null, state: "gone" };

  function editsHtml(path) {
    const pending = S.rv.edits.filter((e) => e.path === path && e.state === "pending");
    const drafted = S.rv.drafts.filter((d) => d.kind === "edit" && d.path === path);
    const boxes = pending.map((e) => {
      const withdraw = S.rv.drafts.find((d) => d.kind === "withdraw" && d.edit === e.id);
      const tools = finished()
        ? ""
        : withdraw
          ? `<span class="lbl lbl-draft">Withdraw drafted</span><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(withdraw.id)}">Delete draft</button>`
          : `<button type="button" class="btn xs" data-act="withdraw" data-rl="withdraw" data-id="${esc(e.id)}" title="Take the edit back before the agent takes it in">Withdraw</button>`;
      return `<div class="thread editcard" data-rl="pending-edit" data-edit="${esc(e.id)}"><div class="th-head static"><span class="lbl lbl-edit">${I.pencil}Edit by ${esc(e.author)}</span><span class="th-note">${{ add: "Adds the file. ", remove: "Removes the file. " }[e.change] || ""}${finished() ? `Never taken in: the review is ${esc(S.rv.review.state)}` : "Pending: the agent takes it in with redline pull"}</span><span class="grow"></span>${tools}</div>${patchHtml(e.patch)}</div>`;
    });
    for (const d of S.rv.drafts.filter((x) => x.kind === "withdraw" && editOf(x.edit).path === path && editOf(x.edit).state !== "pending")) {
      boxes.push(`<div class="thread editcard draft" data-rl="withdraw-draft" data-draft="${esc(d.id)}"><div class="th-head static"><span class="lbl lbl-draft">Draft</span><span class="th-note">A withdraw of an edit that is ${esc(editOf(d.edit).state)} now; posting it changes nothing</span><span class="grow"></span><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div></div>`);
    }
    for (const d of drafted) {
      const edit = `<button type="button" class="btn xs" data-act="edit-file" data-path="${esc(path)}">Edit</button>`;
      boxes.push(`<div class="thread editcard draft" data-rl="edit-draft" data-draft="${esc(d.id)}"><div class="th-head static"><span class="lbl lbl-draft">Draft</span><span class="th-note">${d.text == null ? "A removal of the file" : "An edit of the whole file"} at <code>${esc(short(d.commit))}</code>, held until you post</span><span class="grow"></span>${d.text == null ? "" : edit}<button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div>${d.patch ? patchHtml(d.patch) : ""}</div>`);
    }
    return boxes.length ? `<div class="unplaced">${boxes.join("")}</div>` : "";
  }

  function viewOf(f) {
    return (isMd(f) && S.view.get(f.path)) || "diff";
  }
  function layoutOf(f) {
    return S.layout.get(f.path) || "unified";
  }
  function extentOf(f) {
    return S.extent.get(f.path) || "hunks";
  }

  function release(el) {
    if (!el) return;
    el.querySelectorAll(".ren-inner").forEach((x) => x._ro && x._ro.disconnect());
    el.querySelectorAll("[data-rl=split-source]").forEach((x) => {
      x._sync.destroy();
      x._ro.disconnect();
    });
  }

  function fillCard(i) {
    const f = S.files[i];
    const card = document.getElementById(`card-${i}`);
    if (!f || !card) return;
    const panes = panePoints(card);
    release(card);
    const closed = S.fileClosed.has(f.path);
    card.classList.toggle("closed", closed);
    card.innerHTML = `${cardHeadHtml(f)}<div class="card-body"></div>`;
    if (closed) return;
    const body = card.querySelector(".card-body");
    const items = itemsFor(f.path);
    const note = f.error ? `<div class="card-note fail">This file did not load: ${esc(f.error)}</div>` : f.binary ? '<div class="card-note">Binary file, not shown.</div>' : f.hunks.length || viewOf(f) !== "diff" ? "" : '<div class="card-note">No lines changed.</div>';
    if (note) body.innerHTML = editsHtml(f.path) + note + looseHtml(items, "Threads on this file", "file-threads");
    else if (viewOf(f) === "split") mountSplit(card, f, items);
    else if (viewOf(f) === "rendered") {
      body.innerHTML = editsHtml(f.path);
      mountRendered(card, f);
    } else body.innerHTML = editsHtml(f.path) + diffHtml(f, rowsFor(f, extentOf(f), items), layoutOf(f), items);
    keepPanes(card, panes);
  }

  function treeFileHtml(f, depth) {
    const del = f.deletions ? `<span class="d">${MINUS}${f.deletions}</span>` : "";
    const edits = editCount(f.path);
    const mark = edits ? `<span class="tedit" data-rl="tree-edit" title="${plural(edits, "edit")} waiting for the agent">${I.pencil}</span>` : "";
    return `<button type="button" class="tfile${S.active === f.path ? " on" : ""}" data-act="goto-file" data-path="${esc(f.path)}" title="${esc(f.path)}" style="padding-left:${14 + depth * 14}px"><span class="st st-${esc(f.status)}">${esc(f.status)}</span><span class="tname">${esc(baseName(f.path))}</span>${mark}<span class="tmeta"><span class="a">+${f.additions}</span>${del}</span></button>`;
  }

  function treeHtml() {
    const root = { dirs: new Map(), files: [] };
    for (const f of S.files) {
      let n = root;
      for (const part of f.path.split("/").slice(0, -1)) {
        if (!n.dirs.has(part)) n.dirs.set(part, { name: part, dirs: new Map(), files: [] });
        n = n.dirs.get(part);
      }
      n.files.push(f);
    }
    const out = [];
    const walk = (n, depth, prefix) => {
      for (const d of n.dirs.values()) {
        let node = d;
        let name = d.name;
        let full = `${prefix}${d.name}/`;
        while (node.files.length === 0 && node.dirs.size === 1) {
          const only = node.dirs.values().next().value;
          name += `/${only.name}`;
          full += `${only.name}/`;
          node = only;
        }
        const closed = S.dirClosed.has(full);
        out.push(`<button type="button" class="tdir" data-act="toggle-dir" data-dir="${esc(full)}" style="padding-left:${8 + depth * 14}px">${closed ? I.right : I.down}${I.folder}<span class="tname">${esc(name)}</span></button>`);
        if (!closed) walk(node, depth + 1, full);
      }
      for (const f of n.files) out.push(treeFileHtml(f, depth));
    };
    walk(root, 0, "");
    const add = S.files.reduce((a, f) => a + f.additions, 0);
    const del = S.files.reduce((a, f) => a + f.deletions, 0);
    return `<div class="tree-head"><span class="tree-title">${plural(S.files.length, "file")}</span><span class="tree-tot"><span class="a">+${add}</span><span class="d">${MINUS}${del}</span></span><span class="grow"></span><button type="button" class="icon-btn" data-act="toggle-tree" title="Hide the file tree">${I.sidebar}</button></div><div class="tree-list">${out.join("")}</div>`;
  }

  function renderTree() {
    const t = document.getElementById("tree");
    if (!t) return;
    t.innerHTML = treeHtml();
    t.classList.toggle("hidden", !S.treeOpen);
  }

  function stateHtml(state) {
    return `<span class="state ${esc(state)}">${STATE[state] || esc(state)}</span>`;
  }

  function statusHtml(status) {
    const [label, title] = STATUSES[status] || [status, ""];
    return `<span class="state ${esc(status)}" data-rl="status" data-status="${esc(status)}" title="${title}">${status === "needs-input" ? "" : I.check}${esc(label)}</span>`;
  }

  // The open and the ready reviews in the groups and the order of the list page, rule 57.
  function reviewsMenuHtml() {
    const all = '<a class="rv-all" href="/" data-act="follow-menu" data-rl="menu-all">All reviews</a>';
    if (!S.listing) return `<p class="rv-note" data-rl="menu-loading">Loading the reviews</p>${all}`;
    const found = sections(S.listing.reviews);
    const group = (sec, title) => {
      const rows = found[sec];
      const body = rows.length ? itemsHtml(groupsOf(rows), menuProjectHtml, menuRowHtml) : `<p class="rv-note" data-rl="menu-empty">${NONE[sec]}</p>`;
      return `<section class="rv-group" data-rl="menu-group" data-group="${sec}"><h2 class="rv-gh" data-rl="menu-heading">${title}<span class="cnt" data-rl="menu-count">${rows.length}</span></h2>${body}</section>`;
    };
    return group("open", "Open") + group("ready", "Ready") + all;
  }

  function menuProjectHtml(item) {
    return `<div class="rv-project" data-rl="menu-project-group" data-project="${esc(item.project)}"><h3 class="rv-ph" data-rl="menu-project-heading">${esc(item.project)}</h3>${item.rows.map(menuRowHtml).join("")}</div>`;
  }

  function menuRowHtml(r) {
    const name = `${r.repo}/${r.number}`;
    const mark = r.new.length ? `<span class="wait" data-rl="new-mark" data-reason="${esc(r.new[0])}" title="${esc(newTitle(r))}">${I.clock}<span class="wait-t">${esc(newText(r))}</span></span>` : "";
    const chip = r.status === "approved" ? statusHtml(r.status) : "";
    const inner = `${mark}${chip}<span class="rv-t" data-rl="menu-title" title="${esc(r.title)}">${esc(r.title)}</span><span class="rv-where" data-rl="menu-where" title="${esc(name)}">${esc(name)}</span>`;
    const attrs = `class="rv-row" data-rl="menu-row" data-review="${esc(name)}"`;
    if (r.repo === S.repo && r.number === S.number) return `<span ${attrs} aria-current="page">${inner}</span>`;
    return `<a ${attrs} href="${reviewUrl(r.repo, r.number)}" data-act="follow-menu">${inner}</a>`;
  }

  function topbarHtml() {
    const open = S.menu === "reviews";
    if (open) S.menuChoices = reviewsMenuHtml();
    const panel = open ? `<aside class="menu reviews-menu" data-rl="menu-panel">${S.menuChoices}</aside>` : "";
    const start = `<button type="button" class="icon-btn menu-btn" data-act="toggle-reviews" data-rl="menu" aria-label="Reviews" title="Reviews" aria-expanded="${open}">${I.lines}</button>${panel}<a class="brand" href="/">${LOGO}<span>redline</span></a>${badgeSlot()}`;
    const rv = S.rv;
    if (!rv) return `<header class="topbar">${start}</header>`;
    const title = `<span class="top-repo" data-rl="top-repo" title="${esc(S.repo)}">${esc(S.repo)}</span><span class="top-t" data-rl="top-title" title="${esc(rv.review.title)}">${esc(rv.review.title)}</span>`;
    const change = finished() ? "" : `<button type="button" class="btn xs" data-act="open-base" data-rl="change-base" title="Review the branch against another base">Change base</button>`;
    const refs = `<div class="refs" title="The base and the branch under review">${I.branch}${baseRef(rv.review.base)}${I.left}<code class="ref" data-rl="branch" title="${esc(rv.review.branch)}">${esc(rv.review.branch)}</code>${change}</div>`;
    const modeBtn = (m, label, title) => `<button type="button" class="${S.mode === m ? "on" : ""}" data-act="set-mode" data-val="${m}" data-mode="${m}" title="${title}">${label}</button>`;
    const mode = `<div class="mode" data-rl="mode"><span class="mode-l">Comments</span><div class="seg">${modeBtn("scratch", "Scratch", "Comments and edits are drafts until Post all")}${modeBtn("direct", "Direct", "Everything you do posts at once")}</div></div>`;
    const n = rv.drafts.length;
    const post = `<button type="button" class="btn primary post" data-act="open-post" data-rl="post-all" title="Post your drafts together, with a summary and a verdict">Post all<span class="post-n${n ? "" : " zero"}">${n}</span></button>`;
    const done = `<span class="mode-note" data-rl="finished">${STATE[rv.review.state]}: messages post at once</span>`;
    return `<header class="topbar">${start}${title}${refs}<span class="grow"></span>${finished() ? done : mode + post}</header>`;
  }

  function prheadHtml() {
    const rv = S.rv;
    const menu =
      S.menu === "commits"
        ? `<div class="menu commits-menu">${commitItems(
            (c) => `<div class="cm${c.new ? " fresh" : ""}"><code>${esc(short(c.sha))}</code><span class="cm-s">${esc(c.subject)}</span><time title="${esc(fmtDate(c.at))}">${R.relTime(c.at)}</time></div>`,
            (text) => `<div class="new-div">${esc(text)}</div>`,
          )}</div>`
        : "";
    const fresh = rv.commits.filter((c) => c.new).length;
    const newc = fresh ? `<span class="newc" title="Commits new since you last looked">${fresh} new</span>` : "";
    const open = openThreads().length;
    const drafts = rv.drafts.length;
    const missing = S.missing ? `<p class="notice addr-missing" data-rl="address-missing">${esc(S.missing)}</p>` : "";
    return `<section class="prhead"><h1>${esc(rv.review.title)} <span class="num">#${S.number}</span></h1><div class="prmeta">${finished() ? stateHtml(rv.review.state) : statusHtml(rv.status)}${projectHtml()}<span class="dot"></span><span class="by"><span class="av av-agent xs">${I.bot}</span><b>${esc(rv.review.author)}</b><span class="tag tag-agent">Agent</span><span>opened this review</span><time title="${esc(fmtDate(rv.review.opened))}">${R.relTime(rv.review.opened)}</time></span><span class="dot"></span><span class="commits"><button type="button" class="link" data-act="toggle-commits" aria-expanded="${S.menu === "commits"}">${I.commit}${plural(rv.commits.length, "commit")}</button>${menu}</span>${newc}<span class="dot"></span><span>${plural(S.files.length, "file")} changed</span><span class="dot"></span><span class="mc"><b>${open}</b> open ${open === 1 ? "thread" : "threads"}</span><span class="mc${drafts ? " has" : ""}"><b>${drafts}</b> ${drafts === 1 ? "draft" : "drafts"}</span></div>${missing}${othersHtml()}</section>`;
  }

  const projectsInUse = () => [...new Set((S.listing ? S.listing.reviews : []).map((r) => r.project).filter(Boolean))].sort();
  const projectLinkHtml = (name) => `<a class="pchip" href="/?project=${encodeURIComponent(name)}" data-rl="project-link" title="Every review of ${esc(name)}, across repos">${I.project}${esc(name)}</a>`;

  function projectHtml() {
    const p = S.rv.review.project || "";
    const label = p ? projectLinkHtml(p) : '<span class="nochip">No project</span>';
    const change = `<button type="button" class="btn xs" data-act="toggle-project" data-rl="change-project" aria-expanded="${S.menu === "project"}" title="Set the project this review belongs to">${p ? "Change" : "Set project"}</button>`;
    return `<span class="projwrap" data-rl="project" data-project="${esc(p)}">${label}${change}${S.menu === "project" ? projectMenuHtml(p) : ""}</span>`;
  }

  function projectChoicesHtml(p) {
    const mark = (on) => (on ? I.check : '<span class="pm-gap"></span>');
    const held = S.projectSending ? " disabled" : "";
    const item = (name) => {
      const n = (S.listing ? S.listing.reviews : []).filter((r) => r.project === name);
      const where = [...new Set(n.map((r) => r.repo))].sort();
      return `<button type="button" class="sw-item${p === name ? " on" : ""}" data-act="set-project" data-val="${esc(name)}" data-rl="project-choice" data-project="${esc(name)}"${held}><span class="sw-t pm-t">${mark(p === name)}${esc(name)}</span><span class="sw-m">${plural(n.length, "review")} in ${esc(andList(where))}</span></button>`;
    };
    const none = `<button type="button" class="sw-item${p ? "" : " on"}" data-act="set-project" data-val="" data-rl="project-none"${held}><span class="sw-t pm-t">${mark(!p)}No project</span><span class="sw-m">the review stays out of every project view</span></button>`;
    return projectsInUse().map(item).join("") + none;
  }

  function projectMenuHtml(p) {
    const error = S.projectError ? `<p class="notice fail pm-err" data-rl="project-error">${esc(S.projectError)}</p>` : "";
    S.menuChoices = projectChoicesHtml(p);
    return `<div class="menu pmenu"><div class="pm-cap">Project of this review</div><div class="pm-choices">${S.menuChoices}</div><form class="pm-new" data-form="new-project"><input class="base-input" data-rl="project-input" placeholder="New project name" autocomplete="off" spellcheck="false" value="${esc(S.projectText)}"${S.projectSending ? " disabled" : ""}><button type="submit" class="btn sm" data-rl="project-confirm"${S.projectSending ? " disabled" : ""}>Set</button></form>${error}</div>`;
  }

  function andList(items) {
    return items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
  }

  function setProject(name) {
    if (S.projectSending) return;
    S.projectSending = true;
    renderChrome();
    queued(async () => {
      try {
        await send("POST", "/project", { project: name });
      } catch (err) {
        S.projectSending = false;
        if (S.menu === "project") S.projectError = err.message;
        else toast(`The project did not change: ${err.message}`);
        renderChrome();
        const field = document.querySelector("[data-rl=project-input]");
        if (field) field.focus();
        return;
      }
      try {
        await reload();
      } catch (err) {
        S.stale = true;
        toast(`Saved, but the page could not refresh: ${err.message}`);
      }
      S.projectSending = false;
      if (S.menu === "project") S.menu = null;
      S.projectError = null;
      S.projectText = "";
      rerender();
      loadListing(true).catch(() => {});
    });
  }

  function tabsHtml() {
    const files = S.tab === "files";
    const tree = files && !S.treeOpen ? `<button type="button" class="btn sm" data-act="toggle-tree" title="Show the file tree">${I.sidebar}File tree</button>` : "";
    const step = (kind, label, dir, key) =>
      `<button type="button" class="icon-btn" data-act="nav" data-kind="${kind}" data-dir="${dir}" title="${dir > 0 ? "Next" : "Previous"} ${label.toLowerCase()} (${key})">${dir > 0 ? I.dn : I.up}</button><kbd>${key}</kbd>`;
    const group = (kind, label, keys) =>
      `<div class="navgrp" data-rl="nav-group" data-kind="${kind}"><span class="nav-l">${label}</span>${step(kind, label, 1, keys[1])}${step(kind, label, -1, keys[0])}</div>`;
    const nav = S.tab === "tasks" ? "" : `<div class="nav">${tree}${files ? group("change", "Change", ["p", "n"]) : ""}${group("thread", "Thread", ["k", "j"])}<span id="navpos" class="navpos"></span></div>`;
    const tab = (id, label) => `<button type="button" class="tab${S.tab === id ? " on" : ""}" data-act="tab" data-rl="tab" data-tab="${id}">${label}</button>`;
    return `<nav class="tabs"><div class="tabs-l">${tab("overview", "Overview")}${tab("files", `Files changed<span class="cnt">${S.files.length}</span>`)}${tab("tasks", "Tasks")}</div>${nav}</nav>`;
  }

  function descHtml() {
    const rv = S.rv;
    const c = S.comp.get("desc");
    const drafted = rv.drafts.filter((d) => d.kind === "describe");
    const note = drafted
      .map((d) => {
        const change = `<div class="desc-draft" data-rl="describe-draft-change">${patchHtml(d.patch)}<div class="desc-draft-ren prose" data-rl="describe-draft-text">${draftPreview(d)}</div></div>`;
        return `<div class="th-event pending" data-rl="describe-draft"><span class="lbl lbl-draft">Draft</span><span>A new description is drafted and replaces this one when you post: its changes, then the text as it will read</span><span class="grow"></span><button type="button" class="btn xs" data-act="edit-description">Edit</button><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div>${change}`;
      })
      .join("");
    const edit = c || finished() ? "" : `<span class="grow"></span><button type="button" class="btn sm" data-act="edit-description" data-rl="edit-description" title="Edit the description">${I.pencil}Edit</button>`;
    const head = `<header class="desc-head"><span class="av av-agent sm">${I.bot}</span><span class="who">${esc(rv.review.author)}</span><span class="tag tag-agent">Agent</span><span class="muted">wrote the description</span>${edit}</header>`;
    if (c) return `<section class="desc-card editing">${head}${editorHtml(c)}${editorFootHtml(c)}</section>`;
    return `<section class="desc-card">${head}${note}<div class="ren-inner desc-inner"></div></section>`;
  }

  // Rendered with its source lines and a place of its own, so that a refresh keeps the text read in it in place.
  function draftPreview(d) {
    const md = R.renderMarkdown(d.text, undefined, { textKey: ["desc-draft", d.id] });
    md.dataset.place = `draft:${d.id}`;
    return md.outerHTML;
  }

  const editorPreview = (c) => (c.text.trim() ? `<div class="rl-md">${R.renderMarkdownPlain(c.text, c.path, { newTab: true, textKey: ["comp", c.key] })}</div>` : '<p class="muted">Nothing to preview.</p>');

  // An editor replaces a whole text: a file of the branch, at the commit it was opened on, or the description.
  function editorHtml(c) {
    const k = esc(c.key);
    const preview = editorPreview(c);
    return `<div class="editor" data-rl="editor" data-key="${k}"><div class="de-col"><div class="de-cap">Markdown</div><textarea class="cmp-text mono de-text" data-key="${k}" spellcheck="false"${c.locked ? " readonly" : ""}>${esc(c.text)}</textarea></div><div class="de-col"><div class="de-cap">Preview</div><div class="de-preview prose">${preview}</div></div></div>`;
  }

  const editsDraft = (c) => !!c.draft && !!draftById(c.draft);

  function editorHint(c) {
    if (finished()) return `The review is ${esc(S.rv.review.state)}, so this can no longer be saved; copy the text or cancel.`;
    if (editsDraft(c)) return "Still a draft until Post all.";
    const what = c.kind === "file" ? "a pending edit for the agent to take in" : "the new description";
    return modeNow() === "scratch" ? `Scratch mode: kept as a draft until Post all, then ${what}.` : `Direct mode: saving makes ${what} at once.`;
  }

  function editorFootHtml(c, place) {
    const k = esc(c.key);
    const label = editsDraft(c) ? "Update draft" : modeNow() === "scratch" ? "Save draft" : c.kind === "file" ? "Save edit" : "Save description";
    return `<div class="${place || "cmp-foot"}${modeNow() === "scratch" || editsDraft(c) ? " scratch" : ""}"><span class="cmp-hint">${editorHint(c)}</span><span class="grow"></span><button type="button" class="btn" data-act="editor-cancel" data-key="${k}">Cancel</button><button type="button" class="btn primary" data-act="editor-save" data-rl="editor-save" data-key="${k}"${canSave(c) ? "" : " disabled"}>${label}</button></div>`;
  }

  const canSave = (c) => !finished() && !c.sending && c.text !== c.base && (c.kind !== "desc" || !!c.text.trim());

  function fileModalHtml(c) {
    return `<div class="modal-back" data-act="modal-bg"><div class="modal wide" role="dialog" aria-modal="true" aria-label="Edit ${esc(c.path)}"><header class="modal-head"><h2>Edit <code>${esc(c.path)}</code></h2><span class="muted">at <code>${esc(short(c.commit))}</code></span><button type="button" class="icon-btn" data-act="modal-close" title="Close; the text stays until you cancel it">${I.x}</button></header><div class="modal-body fill">${editorHtml(c)}</div>${editorFootHtml(c, "modal-foot")}</div></div>`;
  }

  function blobHtml(b) {
    if (b.error) return `<p class="notice fail">${esc(b.error)}</p>`;
    if (!b.data) return '<p class="muted">Loading the file.</p>';
    if (b.data.text == null) return '<p class="muted">Binary file, not shown.</p>';
    if (b.data.language === "markdown") return `<div class="rl-md">${R.renderMarkdownPlain(b.data.text, b.path, { newTab: true, textKey: ["blob", b.path] })}</div>`;
    return `<div class="rl-md"><pre class="rl-code"><code class="hljs">${R.highlightLines(b.data.text, b.data.language).join("\n")}</code></pre></div>`;
  }

  function blobModalHtml() {
    const b = S.blob;
    const at = b.data ? `<span class="muted">read only, at <code>${esc(short(b.data.head))}</code></span>` : "";
    return `<div class="modal-back" data-act="modal-bg"><div class="modal wide" role="dialog" aria-modal="true" aria-label="${esc(b.path)}" data-rl="blob" data-path="${esc(b.path)}"><header class="modal-head"><h2><code>${esc(b.path)}</code></h2>${at}<button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${blobHtml(b)}</div></div></div>`;
  }

  // What holds back Done: drafts, which the server refuses it for, and text typed but not saved.
  function finishHeld() {
    const n = S.rv.drafts.length;
    if (n) return `Post or drop your ${plural(n, "draft")} first.`;
    const typed = Array.from(S.comp.values()).filter((c) => (c.base == null ? c.text.trim() : c.text !== c.base));
    if (typed.length === 1 && typed[0].kind === "summary") return "Post or discard the summary you wrote for Post all first.";
    return typed.length ? "Send, save or cancel the text you are writing first." : "";
  }

  const summaryTyped = () => !!(S.comp.get("summary") && S.comp.get("summary").text.trim());

  function finishHtml() {
    const rv = S.rv;
    const state = rv.review.state;
    if (state === "done") return `<section class="finish done ended" data-rl="finish">${I.check}<div><b>Done</b>. The review takes only ${FINISHED_TAKES} now, and they post at once.</div></section>`;
    if (state === "merged") return `<section class="finish done merged" data-rl="finish">${I.merge}<div><b>Merged</b> into ${baseRef(rv.review.base)} as <code>${esc(short(rv.review.mergeCommit))}</code>. The review takes only ${FINISHED_TAKES} now, and they post at once.</div></section>`;
    if (state !== "open") return `<section class="finish done" data-rl="finish">${I.x}<div><b>Closed</b> without merging. The review takes only ${FINISHED_TAKES} now, and they post at once.</div></section>`;
    const held = finishHeld();
    const what = `Mark the review done once its work has landed, upstream or with a merge outside redline, or is dropped. It leaves the open sections of your list, frees <code class="ref">${esc(rv.review.branch)}</code> for a new review, and ends the agent's wait. Say where the work landed in a note, before or after.`;
    const discard = summaryTyped() ? ' <button type="button" class="btn xs" data-act="summary-discard" data-rl="summary-discard">Discard the summary</button>' : "";
    const button = `<span class="grow"></span><button type="button" class="btn primary" data-act="open-done" data-rl="done"${held ? " disabled" : ""}>${I.check}Done</button>`;
    return `<section class="finish" data-rl="finish"><h3 class="fin-h">${I.check}Done</h3><p class="fin-p">${what}</p>${held ? `<p class="notice" data-rl="finish-held">${held}${discard}</p>` : ""}<div class="fin-actions">${button}</div></section>`;
  }

  function tlMsgHtml(m, o) {
    const keep = o.keep ? ` data-keep="${esc(o.keep)}"` : "";
    const mark = o.fresh ? '<span class="lbl lbl-new" data-rl="message-new">New</span>' : "";
    const marked = o.number ? addressed(CONVERSATION, o.number) : "";
    return `<div class="tl-item ${isReviewer(m) ? "human" : "agent"}${o.draft ? " pending" : ""}${o.fresh ? " fresh" : ""}${marked}"${keep} data-rl="message"${numberAttrs(o)}>${avatar(m, "lg")}<div class="tl-card"><div class="tl-head"><span class="who">${esc(m.author)}</span>${throughTag(m)}${agentTag(m)}<span class="muted">commented</span>${whenHtml(m, Object.assign({ thread: CONVERSATION }, o))}${mark}${o.tools || ""}</div><div class="tl-body prose">${R.renderBody(m.body, [], { textKey: o.textKey })}</div></div></div>`;
  }

  function verdictHtml(e, keep, number, i) {
    const ok = e.verdict === "approve";
    const ev = `<div class="tl-event" data-keep="${keep}"><span class="ev-ic${ok ? " ok" : ""}">${ok ? I.check : I.comment}</span><span><b>${esc(e.author)}</b> ${ok ? "approved these changes" : "reviewed"}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
    return ev + (e.summary ? tlMsgHtml({ author: e.author, role: e.role, at: e.at, body: e.summary }, { keep: `${keep}s`, number, textKey: ["msg", CONVERSATION, i] }) : "");
  }

  function baseEventHtml(e, keep) {
    return `<div class="tl-event" data-keep="${keep}" data-rl="base-event"><span class="ev-ic">${I.branch}</span><span><b>${esc(e.author)}</b> changed the base from ${baseRef(e.from)} to ${baseRef(e.to)}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
  }

  function projectEventHtml(e, keep) {
    const name = (p) => (p ? `<b>${esc(p)}</b>` : "none");
    return `<div class="tl-event" data-keep="${keep}"><span class="ev-ic">${I.project}</span><span><b>${esc(e.author)}</b> changed the project from ${name(e.from)} to ${name(e.to)}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
  }

  function readyEventHtml(e, keep) {
    return `<div class="tl-event" data-keep="${keep}" data-rl="ready-event"><span class="ev-ic ok">${I.check}</span><span><b>${esc(e.author)}</b> gave the ready signal: nothing more is in flight</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
  }

  function convHtml() {
    const t = threadById(CONVERSATION);
    const shown = { message: (e, k, fresh, number, i) => tlMsgHtml(e, { keep: k, fresh, number, textKey: ["msg", CONVERSATION, i] }), verdict: (e, k, fresh, number, i) => verdictHtml(e, k, number, i), base: baseEventHtml, project: projectEventHtml, ready: readyEventHtml };
    const fresh = t ? freshIn(t) : new Set();
    const numbers = messageNumbers(t);
    const first = Math.min(...Array.from(fresh).filter((i) => shown[t.events[i].type]));
    const mark = `<div class="new-div tl-news">${newDot}${esc(newSince())}</div>`;
    const items = (t ? t.events : []).map((e, i) => (i === first ? mark : "") + (shown[e.type] ? shown[e.type](e, `m${i}`, fresh.has(i), numbers.get(i), i) : "")).join("");
    const drafts = draftsOn(CONVERSATION, ["reply"])
      .map((d) => {
        const c = S.comp.get(`draft:${d.id}`);
        if (c) return `<div class="tl-item human pending">${avatar(mine({}), "lg")}<div>${composerHtml(c)}</div></div>`;
        return tlMsgHtml(mine({ body: d.body }), { draft: true, tools: draftTools(d.id), keep: `d${d.id}`, textKey: ["draft", d.id] });
      })
      .join("");
    const c = composer("conv", { kind: "conv", thread: CONVERSATION });
    const kept = composersOf("conv", (x) => x !== c)
      .map((x) => `<div class="tl-item human pending">${avatar(mine({}), "lg")}<div>${composerHtml(x)}</div></div>`)
      .join("");
    return `<h2 class="sec-h conv-h">Conversation${copyLinkHtml(CONVERSATION)}</h2><div class="timeline${addressed(CONVERSATION, null)}" data-rl="thread" data-thread="${CONVERSATION}">${items}${drafts}${kept}<div class="tl-item tl-new">${avatar(mine({}), "lg")}<div>${composerHtml(c)}</div></div></div>`;
  }

  function commitItems(row, divider) {
    const at = S.rv.commits.findIndex((c) => c.new);
    return S.rv.commits.map((c, i) => (i === at ? divider(newSince()) : "") + row(c)).join("");
  }

  function sideHtml() {
    const rv = S.rv;
    const n = rv.drafts.length;
    const modeText = S.mode === "scratch" ? "Scratch mode: comments and edits stay drafts until you post them all together." : "Direct mode: what you do posts at once.";
    const commits = commitItems(
      (c) => `<li class="s-commit${c.new ? " fresh" : ""}" data-rl="commit" data-sha="${esc(c.sha)}"${c.new ? ' data-new="true"' : ""}><code>${esc(short(c.sha))}</code><span>${esc(c.subject)}</span><time title="${esc(fmtDate(c.at))}">${R.relTime(c.at)}</time></li>`,
      (text) => `<li class="new-div" data-rl="new-divider">${esc(text)}</li>`,
    );
    const files = S.files
      .map((f) => `<li><button type="button" class="s-file" data-act="goto-file" data-path="${esc(f.path)}" title="${esc(f.path)}"><span class="st st-${esc(f.status)}">${esc(f.status)}</span><span class="s-fn">${esc(baseName(f.path))}</span><span class="a">+${f.additions}</span>${f.deletions ? `<span class="d">${MINUS}${f.deletions}</span>` : ""}</button></li>`)
      .join("");
    const open = openThreads();
    const threads = open
      .map((t) => {
        const where = t.anchor.path == null ? "Description" : baseName(t.anchor.path);
        const at = t.position || t.anchor;
        const last = messagesOf(t).pop();
        return `<li><button type="button" class="s-thread" data-act="goto-thread" data-id="${t.id}"><span class="s-loc">${freshIn(t).size ? '<span class="tdot" title="New since you last looked"></span>' : ""}${esc(where)}<span class="muted">${t.outdated ? "outdated" : `${t.anchor.side === "old" ? "old " : ""}${lineWords(at.startLine, at.endLine)}`}</span></span><span class="s-ex">${esc(excerpt(last ? last.body : "", 84))}</span></button></li>`;
      })
      .join("");
    const resolved = rv.threads.filter((t) => t.id !== CONVERSATION).length - open.length;
    const yours = finished()
      ? `<p class="side-p">The review is ${esc(rv.review.state)}: it takes only ${FINISHED_TAKES}, and they post at once.</p>`
      : `<p class="side-p">${modeText}</p><div class="side-row"><span class="mc${n ? " has" : ""}"><b>${n}</b> ${n === 1 ? "draft" : "drafts"} waiting</span><button type="button" class="btn sm" data-act="open-post">Post all</button></div>`;
    return `${notesHtml()}<section class="side-sec"><h3 class="side-h">Your review</h3>${yours}</section><section class="side-sec"><h3 class="side-h">Open threads <span class="muted">${open.length} open, ${resolved} resolved</span></h3><ul class="side-list">${threads || '<li class="muted">None open.</li>'}</ul></section><section class="side-sec"><h3 class="side-h">Commits</h3><ul class="side-list" data-rl="commit-list">${commits || '<li class="muted">None.</li>'}</ul></section><section class="side-sec"><h3 class="side-h">Files changed</h3><ul class="side-list">${files || '<li class="muted">None.</li>'}</ul></section>`;
  }

  function notesHtml() {
    const notes = S.rv.notes;
    const count = notes.length ? ` <span class="muted">${notes.length}</span>` : "";
    const add = `<button type="button" class="btn xs" data-act="note-add" data-rl="note-add" title="Add a fact about this review that nobody needs to answer">${I.plus}Add</button>`;
    const lede = notes.length ? '<p class="nt-side-def">Facts about this review. Nobody answers a note, and a note wakes nobody.</p>' : '<p class="nt-none">None yet. A note keeps a fact about the review that nobody needs to answer, such as where its pull request is.</p>';
    return `<section class="side-sec nt-side" data-rl="notes"><h3 class="side-h"><span class="nt-sh">${I.note}Notes${count}</span>${add}</h3>${lede}${notes.map(noteCardHtml).join("")}</section>`;
  }

  function noteCardHtml(n) {
    const changed = !!n.changedAt;
    const [who, side, when] = changed ? [n.changedBy, n.changedRole, n.changedAt] : [n.author, n.role, n.at];
    const full = `Added by ${n.author} ${fmtDate(n.at)}${changed ? `, changed by ${n.changedBy} ${fmtDate(n.changedAt)}` : ""}`;
    const by = `<span class="nt-by" data-rl="note-by" title="${esc(full)}">${side === "agent" ? I.bot : ""}<b>${esc(who)}</b>, ${changed ? "changed " : ""}<time>${R.relTime(when)}</time></span>`;
    const tools = `<span class="nt-tools"><button type="button" class="icon-btn nt-tool" data-act="note-edit" data-rl="note-edit" data-id="${esc(n.id)}" title="Change the note">${I.pencil}</button><button type="button" class="icon-btn nt-tool" data-act="note-remove" data-rl="note-remove" data-id="${esc(n.id)}" title="Remove the note">${I.trash}</button></span>`;
    const confirm =
      S.noteRemoving === n.id
        ? `<div class="nt-confirm"><span>Remove the note for both sides? It wakes nobody.</span><span class="grow"></span><button type="button" class="btn xs" data-act="note-remove-no" data-rl="note-remove-keep">Keep</button><button type="button" class="btn xs danger-solid" data-act="note-remove-yes" data-rl="note-remove-confirm" data-id="${esc(n.id)}">Remove</button></div>`
        : "";
    const open = S.noteOpen.has(n.id);
    const more = `<button type="button" class="link nt-more" data-act="note-more" data-rl="note-more" data-id="${esc(n.id)}"${open ? "" : " hidden"}>${open ? "Show less" : "Show all"}</button>`;
    return `<article class="nt-card" data-rl="note" data-note="${esc(n.id)}"><div class="nt-body prose${open ? "" : " clamp"}">${R.renderBody(n.text, [], { textKey: ["note", n.id] })}</div>${more}<footer class="nt-foot">${by}<span class="grow"></span>${tools}</footer>${confirm}</article>`;
  }

  // A folded note shows Show all only when its text runs past the fold, measured again as its images load.
  function measureNotes() {
    for (const body of document.querySelectorAll("[data-rl=note] .nt-body.clamp")) {
      const loading = Array.from(body.querySelectorAll("img")).filter((img) => !img.complete);
      for (const img of loading) img.addEventListener("load", measureNotes, { once: true });
      if (body.scrollHeight > body.clientHeight + 4) body.parentElement.querySelector("[data-rl=note-more]").hidden = false;
      else if (!loading.length) body.classList.remove("clamp");
    }
  }

  function noteModalHtml() {
    const ed = S.noteEdit;
    const title = ed.id ? "Change the note" : "New note";
    const preview = ed.text.trim() ? R.renderBody(ed.text, [], { newTab: true, textKey: ["note-edit"] }) : '<p class="muted">Nothing to preview.</p>';
    const error = ed.error ? `<p class="notice fail ne-error" data-rl="note-error">${esc(ed.error)}</p>` : "";
    const head = `<div class="ne-head"><span class="nt-ic">${I.note}</span><b>${title}</b><span class="muted">on review ${esc(S.repo)}/${S.number}</span><span class="grow"></span><button type="button" class="icon-btn" data-act="modal-close" title="Close without saving">${I.x}</button></div>`;
    const area = `<textarea class="cmp-text mono ne-text" data-rl="note-text" spellcheck="false" placeholder="A fact about the review: a link, where the work went, what it waits for."${ed.sending ? " disabled" : ""}>${esc(ed.text)}</textarea>`;
    const cols = `<div class="ne-cols"><div class="ne-col"><div class="de-cap">Markdown</div>${area}</div><div class="ne-col"><div class="de-cap">Preview</div><div class="ne-preview prose" data-rl="note-preview">${preview}</div></div></div>`;
    const foot = `<div class="ne-foot"><span class="cmp-hint">Saves at once, also in Scratch mode. A note asks nobody for an answer and wakes nobody.</span><span class="grow"></span><button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn nt-save" data-act="note-save" data-rl="note-save"${canSaveNote() ? "" : " disabled"}>Save note</button></div>`;
    return `<div class="modal-back" data-act="modal-bg"><div class="modal nt-modal" role="dialog" aria-modal="true" aria-label="${title}" data-rl="note-editor"><div class="nt-editor ne-split">${head}${cols}${error}${foot}</div></div></div>`;
  }

  const canSaveNote = () => !!S.noteEdit && !S.noteEdit.sending && !!S.noteEdit.text.trim() && S.noteEdit.text !== S.noteEdit.base;

  function syncNoteEditor() {
    const preview = document.querySelector("[data-rl=note-preview]");
    if (preview) preview.innerHTML = S.noteEdit.text.trim() ? R.renderBody(S.noteEdit.text, [], { newTab: true, textKey: ["note-edit"] }) : '<p class="muted">Nothing to preview.</p>';
    const save = document.querySelector("[data-rl=note-save]");
    if (save) save.disabled = !canSaveNote();
  }

  function openNoteEditor(n) {
    S.modal = "note";
    S.menu = null;
    S.noteRemoving = null;
    S.noteEdit = { id: n ? n.id : null, text: n ? n.text : "", base: n ? n.text : "", by: n ? noteOwner(n) : readerOwns(), sending: false, error: null };
    renderModal();
    const area = document.querySelector("[data-rl=note-text]");
    if (area) {
      area.focus();
      area.setSelectionRange(area.value.length, area.value.length);
    }
  }

  // A note is written at once in both comment modes, rule 56, and its dialog keeps what was typed until it lands.
  function saveNote() {
    const ed = S.noteEdit;
    if (!canSaveNote()) return;
    ed.sending = true;
    const stopped = abandonRuns(JSON.stringify(["note-edit"]));
    ed.error = null;
    renderModal();
    queued(async () => {
      try {
        await (ed.id ? send("PUT", `/notes/${encodeURIComponent(ed.id)}`, { text: ed.text }) : send("POST", "/notes", { text: ed.text }));
      } catch (err) {
        ed.sending = false;
        ed.error = err.message;
        if (S.noteEdit === ed && S.modal === "note") {
          renderModal();
          const area = document.querySelector("[data-rl=note-text]");
          if (area) area.focus();
        } else toast(err.message);
        return;
      }
      if (S.noteEdit === ed) {
        S.noteEdit = null;
        if (S.modal === "note") S.modal = null;
      }
      let failed = null;
      try {
        await reload();
      } catch (err) {
        S.stale = true;
        failed = err;
      }
      rerender();
      toast(failed ? `Note saved, but the page could not refresh: ${failed.message}` : stopped ? STOPPED_BY_SAVE : "Note saved. It wakes no waiting agent and asks nobody for an answer.");
    });
  }

  function removeNote(id) {
    S.noteRemoving = null;
    write(
      () => send("DELETE", `/notes/${encodeURIComponent(id)}`),
      () => toast("Note removed. It wakes nobody."),
    );
  }

  function missingSpanHtml() {
    const rv = S.rv;
    if (rv.head && rv.mergeBase) return "";
    const base = esc(shortRef(rv.review.base));
    const why = rv.head ? `${esc(rv.review.branch)} and ${base} share no history, or ${base} is gone; change the base to see them` : `the branch ${esc(rv.review.branch)} is gone`;
    return `<p class="notice" data-rl="no-span">No changes to show: ${why}.</p>`;
  }

  // Threads, drafts, edits and open composers on files the review no longer changes, so that none is out of sight.
  function strayHtml() {
    const shown = new Set(S.files.map((f) => f.path));
    const paths = new Map();
    const add = (path, html) => {
      if (path == null || shown.has(path)) return;
      if (!paths.has(path)) paths.set(path, [editsHtml(path)]);
      if (html) paths.get(path).push(html);
    };
    for (const t of S.rv.threads) if (t.anchor) add(t.anchor.path, threadHtml(t));
    for (const d of S.rv.drafts) {
      if (d.kind === "thread") add(d.anchor.path, draftThreadHtml(d));
      if (d.kind === "edit") add(d.path, "");
    }
    for (const e of S.rv.edits) if (e.state === "pending") add(e.path, "");
    for (const c of S.comp.values()) if (c.kind === "comment" && c.place != null) add(c.place, itemHtml({ kind: "composer", c }));
    for (const c of S.comp.values()) if (c.kind === "file") add(c.path, `<div class="thread editcard draft" data-rl="kept-editor" data-key="${esc(c.key)}"><div class="th-head static"><span class="lbl lbl-draft">Not saved</span><span class="th-note">An edit of the whole file at <code>${esc(short(c.commit))}</code>, open in an editor</span><span class="grow"></span><button type="button" class="btn xs" data-act="edit-file" data-path="${esc(c.path)}">Continue editing</button><button type="button" class="btn xs danger" data-act="editor-cancel" data-key="${esc(c.key)}">Cancel</button></div></div>`);
    for (const d of S.rv.drafts) if (d.kind === "withdraw") add(editOf(d.edit).path, "");
    if (!paths.size) return "";
    const parts = Array.from(paths, ([path, html]) => `<div class="unplaced-cap">${esc(path)}</div>${html.join("")}`);
    return `<section class="card stray"><header class="card-head"><span class="path">Threads and edits on files the review no longer changes</span></header><div class="card-body"><div class="unplaced">${parts.join("")}</div></div></section>`;
  }

  function renderOverview() {
    const body = document.getElementById("body");
    body.innerHTML = `<div class="ov" id="ov"><div class="ov-grid"><div class="ov-main">${missingSpanHtml()}${descHtml()}${convHtml()}${finishHtml()}</div><aside class="ov-side">${sideHtml()}</aside></div></div>`;
    const desc = body.querySelector(".desc-inner");
    if (desc) mountMarkdown(desc, S.rv.description, null, null);
    measureNotes();
  }

  function renderNotes() {
    const el = document.querySelector("[data-rl=notes]");
    if (el) el.outerHTML = notesHtml();
    measureNotes();
  }

  function renderFiles() {
    const body = document.getElementById("body");
    if (!S.files.length) {
      body.innerHTML = `<div class="ov"><div class="ov-grid">${missingSpanHtml() || '<p class="notice">The branch changes no files.</p>'}</div><div class="cards">${strayHtml()}</div></div>`;
      return;
    }
    body.innerHTML = `<div class="files"><aside class="tree${S.treeOpen ? "" : " hidden"}" id="tree"></aside><div class="col" id="col"><div class="cards">${S.files.map((f, i) => `<section class="card" id="card-${i}" data-rl="file" data-path="${esc(f.path)}"></section>`).join("")}${strayHtml()}<div class="cards-end">End of the changes</div></div></div></div>`;
    renderTree();
    S.files.forEach((f, i) => fillCard(i));
    document.getElementById("col").addEventListener("scroll", onColScroll, { passive: true });
  }

  const DRAFT_KIND = { thread: "New thread", resolve: "Resolve", reopen: "Reopen", apply: "Apply suggestion", edit: "Edit", withdraw: "Withdraw edit", describe: "Description" };
  function draftWhere(d) {
    if (d.kind === "withdraw") return (S.rv.edits.find((e) => e.id === d.edit) || { path: d.edit }).path;
    if (d.kind === "thread") return `${d.anchor.path == null ? "Description" : baseName(d.anchor.path)}, ${lineWords(d.anchor.startLine, d.anchor.endLine)}`;
    if (d.kind === "edit") return d.path;
    if (d.kind === "describe") return "Description";
    if (d.thread === CONVERSATION) return "Conversation";
    const t = threadById(d.thread);
    return t && t.anchor ? threadWhere(t) : d.thread;
  }

  function threadWhere(t) {
    const at = t.position || t.anchor;
    return `${t.anchor.path == null ? "Description" : baseName(t.anchor.path)}, ${t.outdated ? "outdated" : lineWords(at.startLine, at.endLine)}`;
  }

  // A thread is unresolved as the review will be once the drafts are posted, for Approve and for j and k: rules 54
  // and 55.
  const draftedOn = (t, kind) => S.rv.drafts.some((d) => d.kind === kind && d.thread === t.id);
  const staysOpen = (t) => t.id !== CONVERSATION && (t.state === "open" ? !draftedOn(t, "resolve") : draftedOn(t, "reopen"));
  function unresolvedItems() {
    const threads = S.rv.threads.filter(staysOpen).map((t) => ({ id: t.id, hook: `data-thread="${esc(t.id)}"`, where: threadWhere(t), body: (messagesOf(t).pop() || {}).body }));
    const drafted = S.rv.drafts.filter((d) => d.kind === "thread").map((d) => ({ id: d.id, hook: `data-draft="${esc(d.id)}"`, where: draftWhere(d), body: d.body }));
    return [...threads, ...drafted];
  }

  // Post all writes the drafts as saved, so a draft open in an editor with changes not saved holds it back.
  function unsavedDrafts() {
    return Array.from(S.comp.values()).filter((c) => {
      const d = c.draft && draftById(c.draft);
      return d && c.text !== (d.kind === "edit" || d.kind === "describe" ? d.text : d.body);
    });
  }

  function canPost() {
    const c = S.comp.get("summary");
    return !finished() && !unsavedDrafts().length && (S.rv.drafts.length > 0 || S.verdict === "approve" || !!(c && c.text.trim()));
  }

  // A dialog left open while the review was finished elsewhere keeps what was typed in it, to be copied.
  const endedHtml = (hook, what) => (finished() ? `<p class="notice" data-rl="${hook}">The review is ${esc(S.rv.review.state)} now and takes no ${what}; what you typed here stays to be copied.</p>` : "");

  function postModalHtml() {
    const drafts = S.rv.drafts;
    const list = drafts
      .map((d) => {
        const kind = d.kind === "reply" ? (d.thread === CONVERSATION ? "Comment" : "Reply") : DRAFT_KIND[d.kind] || d.kind;
        return `<li><span class="pl-kind">${esc(kind)}</span><span class="pl-where">${esc(draftWhere(d))}</span><span class="pl-ex">${esc(excerpt(d.body || d.text || "", 70))}</span></li>`;
      })
      .join("");
    const n = drafts.length;
    const unsaved = unsavedDrafts().map((c) => draftWhere(draftById(c.draft)));
    const held = unsaved.length ? `<p class="notice" data-rl="post-held">Update or cancel the draft you are editing first: ${esc(unsaved.join(", "))}.</p>` : "";
    const intro = `${endedHtml("post-finished", "Post all")}${held}<p class="muted">${n ? `${plural(n, "draft")} will post together, in one commit:` : "No drafts. You can still post a summary or approve."}</p>`;
    const verdict = (v, title, text) => `<button type="button" class="verdict${S.verdict === v ? " on" : ""}" role="radio" aria-checked="${S.verdict === v}" data-act="verdict" data-val="${v}" data-rl="verdict" data-verdict="${v}"><span class="radio"></span><span><b>${title}</b><span class="muted">${text}</span></span></button>`;
    const c = composer("summary", { kind: "summary" });
    const open = S.verdict === "approve" ? unresolvedItems() : [];
    const links = open.map((x) => `<li><button type="button" class="link pl-where" data-act="post-goto-thread" data-rl="unresolved-thread" ${x.hook} title="Close the dialog and show the thread">${esc(x.where)}</button><span class="pl-ex">${esc(excerpt(x.body, 70))}</span></li>`).join("");
    const ask = open.length ? `<div class="notice ask" data-rl="unresolved"><p>${open.length === 1 ? "1 thread is" : `${open.length} threads are`} not resolved. Approve anyway, or look at them first:</p><ul class="post-list">${links}</ul></div>` : "";
    const unread = S.stale && S.postError ? `<p class="notice fail" data-rl="post-error">${esc(S.postError)}</p>` : "";
    return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Post your review"><header class="modal-head"><h2>Post your review</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${intro}${n ? `<ul class="post-list">${list}</ul>` : ""}<div class="fld">Summary <span class="muted">optional</span></div>${composerHtml(c)}<div class="fld">Verdict</div><div class="verdicts" role="radiogroup">${verdict("comment", "Comment", "Post the drafts and the summary, no verdict.")}${verdict("approve", "Approve", "Post them and approve the branch.")}</div>${ask}${unread}</div><footer class="modal-foot"><button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn primary" data-act="post-submit" data-rl="post-confirm"${canPost() ? "" : " disabled"}>${open.length ? "Approve anyway" : "Post review"}</button></footer></div></div>`;
  }

  function baseModalHtml() {
    const error = S.baseError ? `<p class="notice fail" data-rl="base-error">${esc(S.baseError)}</p>` : "";
    const intro = `${endedHtml("base-finished", "change of base")}<p class="muted">The review shows <code class="ref">${esc(S.rv.review.branch)}</code> against ${baseRef(S.rv.review.base)} now. Name a local branch, as <code>main</code>, or a remote tracking branch, as <code>origin/main</code>, by its short or full name. The change posts at once, in both modes.</p>`;
    return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Change the base"><header class="modal-head"><h2>Change the base</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${intro}<div class="fld">New base</div><input type="text" class="base-input" data-rl="base-input" spellcheck="false" value="${esc(S.baseText)}"${S.baseSending ? " disabled" : finished() ? " readonly" : ""}>${error}</div><footer class="modal-foot"><button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn primary" data-act="base-submit" data-rl="base-confirm"${canChangeBase() ? "" : " disabled"}>Change base</button></footer></div></div>`;
  }

  function linkModalHtml() {
    return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Copy the link"><header class="modal-head"><h2>Copy the link</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body"><p class="muted">The browser did not let the page copy the address. Copy it from the field.</p><input type="text" class="base-input" data-rl="link-field" readonly value="${esc(S.link)}"></div></div></div>`;
  }

  function canChangeBase() {
    return !!S.baseText.trim() && !S.baseSending && !finished();
  }

  const pendingEdits = () => S.rv.edits.filter((e) => e.state === "pending").length;

  function doneModalHtml() {
    const n = pendingEdits();
    const held = finishHeld();
    const intro = `<p class="muted">The review ends: it takes only ${FINISHED_TAKES} from then on, <code class="ref">${esc(S.rv.review.branch)}</code> can be reviewed again in a new review, and the agent waiting on it learns of it. Done takes no note: say where the work landed, or that it was dropped, in a note.</p>`;
    const pending = n ? `<p class="notice" data-rl="done-pending">${plural(n, "pending edit")} of yours will never be taken in.</p>` : "";
    const why = held ? `<p class="notice" data-rl="done-held">${held}</p>` : "";
    const error = S.doneError ? `<p class="notice fail" data-rl="done-error">${esc(S.doneError)}</p>` : "";
    const go = !held && !S.doneSending && !finished();
    return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Mark the review done"><header class="modal-head"><h2>Mark the review done</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${endedHtml("done-finished", "Done")}${intro}${pending}${why}${error}</div><footer class="modal-foot"><button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn primary" data-act="done-submit" data-rl="done-confirm"${go ? "" : " disabled"}>Mark done</button></footer></div></div>`;
  }

  function renderModal() {
    sweepRuns();
    const ov = document.getElementById("overlay");
    if (!ov) return;
    // A dialog of the Tasks tab goes with the review's end; while the task files are only being read again it stays.
    if (S.modal === "tasks" && (!S.tdialog || ((finished() || !S.rv.head) && !S.tdialog.sending))) S.modal = null;
    if (S.modal === "note" && !S.noteEdit) S.modal = null;
    const c = S.modal && S.modal !== "post" && S.modal !== "base" && S.modal !== "done" && S.modal !== "note" && S.comp.get(S.modal);
    // The poll redraws the overlay, which would otherwise put the reader of a dialog back at its top.
    const kept = S.modal && ov._modal === S.modal && ov._blob === S.blob && ov.querySelector(".modal-body");
    const top = kept ? kept.scrollTop : 0;
    const runs = { "run-pick": () => RUN.pick && pickerHtml(), "run-spec": () => RUN.spec && specHtml(), "run-trust": () => RUN.ask && trustHtml(), "run-key": () => RUN.keyAsk && keyHtml() };
    const run = runs[S.modal] ? runs[S.modal]() : null;
    ov.innerHTML = run ? run : S.modal === "post" ? postModalHtml() : S.modal === "base" ? baseModalHtml() : S.modal === "done" ? doneModalHtml() : S.modal === "note" ? noteModalHtml() : S.modal === "blob" ? blobModalHtml() : S.modal === "link" ? linkModalHtml() : S.modal === "tasks" && S.tdialog ? taskDialogHtml() : c ? fileModalHtml(c) : "";
    ov._modal = S.modal;
    ov._blob = S.blob;
    if (S.modal === "blob") renderMermaid(ov);
    const body = ov.querySelector(".modal-body");
    if (kept && body) body.scrollTop = top;
  }

  function changeBase() {
    const base = S.baseText.trim();
    if (!canChangeBase()) return;
    S.baseSending = true;
    renderModal();
    queued(async () => {
      let made;
      try {
        made = await send("POST", "/base", { base });
      } catch (err) {
        S.baseSending = false;
        S.baseError = err.message;
        if (S.modal !== "base") toast(err.message);
        renderModal();
        focusBaseInput();
        return;
      }
      S.baseSending = false;
      if (S.modal === "base") S.modal = null;
      S.baseError = null;
      let failed = null;
      try {
        await reload();
      } catch (err) {
        S.stale = true;
        failed = err;
      }
      rerender();
      const done = `The review is against ${shortRef(made.base)} now`;
      toast(failed ? `${done}, but the page could not refresh and still shows the base before: ${failed.message}` : `${done}.`);
    });
  }

  function focusBaseInput() {
    const input = document.querySelector("[data-rl=base-input]");
    if (input) input.focus();
  }

  function markDone() {
    if (S.doneSending || finished()) return;
    const shown = pendingEdits();
    S.doneSending = true;
    S.doneError = null;
    renderModal();
    // Done takes its turn after every write on its way, and reads the review again first, so that it counts what a
    // save made also when that save's own refresh failed.
    queued(async () => {
      const failed = (message) => {
        S.doneSending = false;
        S.doneError = message;
        if (S.modal !== "done") toast(message);
        rerender();
        focusDone();
      };
      try {
        await reload();
      } catch (err) {
        S.stale = true;
        failed(`The page could not read the review again, so Done waits: ${err.message}`);
        return;
      }
      const ended = finished() ? `The review is ${S.rv.review.state} already.` : "";
      const held = ended || finishHeld() || (pendingEdits() !== shown ? "Your pending edits changed while Done waited for its turn; look at what the dialog says now and confirm again." : "");
      if (held) {
        failed(held);
        return;
      }
      try {
        await send("POST", "/done", {});
      } catch (err) {
        failed(err.message);
        return;
      }
      S.doneSending = false;
      if (S.modal === "done") S.modal = null;
      // The page shows the review finished, as it is, until the refresh brings the rest.
      S.rv.review = Object.assign({}, S.rv.review, { state: "done" });
      rerender();
      let message = "The review is done.";
      try {
        await reload();
      } catch (err) {
        S.stale = true;
        message = `The review is done, but the page could not refresh: ${err.message}`;
      }
      rerender();
      toast(message);
    });
  }

  function focusDone() {
    const button = document.querySelector("[data-rl=done-confirm]");
    if (button) button.focus();
  }

  // The Tasks tab's fields that hold what is typed only in the page, so a redraw gives it back to them.
  const TYPED = ["add-task", "pr-input", "wait-find"];
  const FIELDS = "[data-rl=link-field], [data-rl=project-input], [data-rl=base-input], [data-rl=note-text], [data-rl=new-title], [data-rl=new-path], [data-rl=new-project], [data-rl=summary-text], [data-rl=add-task], [data-rl=pr-input], [data-rl=wait-find], [data-rl=run-version], [data-rl=spec-name], [data-rl=spec-python], [data-rl=spec-requirements], [data-rl=key-input]";
  function keepField() {
    const el = document.activeElement;
    if (!el || !el.matches(FIELDS)) return () => {};
    const hook = el.dataset.rl;
    const [start, end, direction, typed] = [el.selectionStart, el.selectionEnd, el.selectionDirection, el.value];
    return () => {
      const again = document.querySelector(`[data-rl=${hook}]`);
      if (!again || again.disabled) return;
      again.focus();
      again.setSelectionRange(start, end, direction);
      if (!TYPED.includes(hook)) return;
      // What was typed goes back with an input event, so that what follows the typing, as a filter, follows again.
      again.value = typed;
      again.setSelectionRange(start, end, direction);
      again.dispatchEvent(new Event("input", { bubbles: true }));
    };
  }

  function keepMenu() {
    const menu = document.querySelector("#chrome .menu");
    const top = menu ? menu.scrollTop : 0;
    const focused = menu && menu.contains(document.activeElement) ? choiceOf(document.activeElement) : null;
    return () => {
      const again = document.querySelector("#chrome .menu");
      if (again) again.scrollTop = top;
      const choice = focused && again && again.querySelector(focused);
      if (choice) choice.focus();
    };
  }

  function focusMenuButton() {
    const button = document.querySelector("#chrome [data-rl=menu]");
    if (button) button.focus();
  }

  function renderChrome() {
    const el = document.getElementById("chrome");
    if (!el) return;
    el.innerHTML = S.rv ? topbarHtml() + prheadHtml() + tabsHtml() : topbarHtml();
    fitTopbar();
  }

  // Rule 57: as room runs out, the top bar gives way in this order: the title down to 12 characters, the word
  // Comments, the names down to 8 characters each, the badge's words, and then the rest of the title. No floor is
  // wider than its part's whole text, which is measured with nothing given way.
  const GIVE_WAY = ["no-label", "cut-names", "badge-count", "no-title"];
  function fitTopbar() {
    const bar = document.querySelector("#chrome .topbar");
    if (!bar) return;
    bar.classList.remove(...GIVE_WAY);
    const title = bar.querySelector(".top-t");
    const refs = bar.querySelector(".refs");
    const names = Array.from(bar.querySelectorAll(".top-repo, .refs .ref"));
    for (const el of [title, refs, ...names]) if (el) el.style.minWidth = "";
    const padding = (el) => parseFloat(getComputedStyle(el).paddingLeft) + parseFloat(getComputedStyle(el).paddingRight);
    const wide = names.map((el) => el.getBoundingClientRect().width);
    const whole = refs ? refs.getBoundingClientRect().width : 0;
    if (title) title.style.minWidth = `min(12ch, ${title.scrollWidth}px)`;
    for (const el of names) el.style.minWidth = `min(calc(8ch + ${padding(el)}px), ${el.scrollWidth}px)`;
    // The base and the branch shrink inside a box of their own, which may shrink only as far as they may.
    if (refs) {
      const given = names.reduce((sum, el, i) => sum + (refs.contains(el) ? wide[i] - parseFloat(getComputedStyle(el).minWidth) : 0), 0);
      refs.style.minWidth = `${whole - given}px`;
    }
    for (const step of GIVE_WAY) {
      if (bar.scrollWidth <= bar.clientWidth) return;
      bar.classList.add(step);
      if (step === "no-title" && title) title.style.minWidth = "0px";
    }
  }

  function renderBody() {
    release(document.getElementById("body"));
    if (S.tab === "overview") renderOverview();
    else if (S.tab === "tasks") renderTasks();
    else renderFiles();
    renderModal();
  }

  function renderReview() {
    S.shown = true;
    document.title = `${S.rv.review.title}: redline`;
    document.getElementById("app").innerHTML = `<div id="chrome"></div><main id="body" class="body"></main><div id="overlay"></div><div id="toast" class="toast" role="status" aria-live="polite"></div><div class="toast act push" data-rl="toast" role="status" aria-live="polite"><span class="toast-msg"></span><button type="button" class="tbtn" data-act="show-pushed" data-rl="toast-show">Show them</button><button type="button" class="tx" data-act="toast-close" title="Dismiss">${I.x}</button></div>`;
    renderChrome();
    renderBody();
  }

  const KEEPABLE = "[data-keep], [data-rl=thread], [data-rl=draft], [data-rl=file], .composer[data-key], tr.ln, .rl-md [data-ls]";

  // The text of a diff row or a rendered block, without the line numbers, the marks of added and removed lines, and
  // the threads placed inside it, so that a line keeps its name when it turns from added into context.
  function ownText(el) {
    const cells = el.matches("tr.ln") ? el.querySelectorAll("td.code") : [el];
    const parts = [];
    for (const cell of cells) {
      const walk = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT, { acceptNode: (n) => (n.parentElement.closest(".flow-items, .mk") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
      let text = "";
      while (walk.nextNode()) text += walk.currentNode.nodeValue;
      parts.push(text.trim());
    }
    return parts.join("\u0000");
  }

  // What names an element across a redraw: threads, drafts, files and composers by their ids, and rows and rendered
  // blocks by their text, so that text inserted above leaves them their names; a removed row is named apart from a
  // kept row of the same text. Each part is a field of its own, so that no text can pass for another kind or place.
  // Blank ones are no reading point.
  function nameOf(el) {
    if (el.dataset.rl === "thread") return JSON.stringify(["thread", el.dataset.thread]);
    if (el.dataset.rl === "draft") return JSON.stringify(["draft", el.dataset.draft]);
    if (el.dataset.rl === "file") return JSON.stringify(["file", el.dataset.path]);
    if (el.matches(".composer")) return JSON.stringify(["composer", el.dataset.key]);
    if (el.dataset.keep) return JSON.stringify(["kept", el.dataset.keep]);
    const text = ownText(el);
    if (!text.replace(/\u0000/g, "")) return null;
    if (el.matches("tr.ln")) return JSON.stringify([el.matches(".del") ? "removed row" : "row", el.closest("[data-rl=file]").dataset.path, text]);
    const md = el.closest(".rl-md");
    return JSON.stringify(["block", md ? md.dataset.place : "", text]);
  }

  // Every element that can hold the reading point, named by its name and how many before it share that name; what a
  // split pane inside the box holds scrolls with that pane, not with the box.
  function named(box) {
    const seen = new Map();
    const out = [];
    for (const el of box.querySelectorAll(KEEPABLE)) {
      const pane = el.closest(".split-pane");
      if (pane && pane !== box) continue;
      const name = nameOf(el);
      if (name == null) continue;
      const n = seen.get(name) || 0;
      seen.set(name, n + 1);
      out.push({ el, key: `${name}#${n}` });
    }
    return out;
  }

  const scroller = () => document.querySelector("#body .col, #body .ov");

  // The element at the top of the view: the nearest one starting at or above it.
  function readingPoint(box) {
    const top = box.getBoundingClientRect().top;
    let best = null;
    for (const { el, key } of named(box)) {
      const at = el.getBoundingClientRect().top - top;
      if (at <= 1 && (!best || at > best.at) && el.getClientRects().length) best = { key, at };
    }
    return best;
  }

  function keepPoint(box, kept) {
    box.scrollTop = kept.pixels;
    const found = kept.point && named(box).find((x) => x.key === kept.point.key);
    if (found) box.scrollTop += found.el.getBoundingClientRect().top - box.getBoundingClientRect().top - kept.point.at;
  }

  // The text at the top of each split's source pane, by file, which a redraw keeps there as it keeps the text read.
  function panePoints(scope) {
    return new Map(Array.from(scope.querySelectorAll("[data-rl=split-source]"), (pane) => [pane.closest("[data-rl=file]").dataset.path, { pixels: pane.scrollTop, point: readingPoint(pane) }]));
  }

  function keepPanes(scope, points) {
    for (const pane of scope.querySelectorAll("[data-rl=split-source]")) {
      const kept = points.get(pane.closest("[data-rl=file]").dataset.path);
      if (!kept) continue;
      keepPoint(pane, kept);
      pane._sync.fromDiff();
    }
  }

  // Redraws the review so that the text being read stays where it was, whatever grew or went above it.
  function rerender() {
    sweepRuns();
    const box = scroller();
    const kept = { pixels: box ? box.scrollTop : 0, point: box && readingPoint(box) };
    const panes = panePoints(document);
    const scrolls = new Map(Array.from(document.querySelectorAll("textarea[data-key]"), (ta) => [ta.dataset.key, ta.scrollTop]));
    const focused = document.activeElement && document.activeElement.matches("textarea[data-key]") ? document.activeElement : null;
    const caret = focused && { key: focused.dataset.key, start: focused.selectionStart, end: focused.selectionEnd };
    const field = keepField();
    const menu = keepMenu();
    renderChrome();
    renderBody();
    menu();
    field();
    const after = scroller();
    if (after) keepPoint(after, kept);
    keepPanes(document, panes);
    if (caret) focusComposer(caret.key, caret);
    for (const ta of document.querySelectorAll("textarea[data-key]")) if (scrolls.has(ta.dataset.key)) ta.scrollTop = scrolls.get(ta.dataset.key);
  }

  function focusComposer(key, caret) {
    const ta = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
    if (!ta) return;
    ta.focus({ preventScroll: !!caret });
    const at = caret ? [caret.start, caret.end] : [ta.value.length, ta.value.length];
    ta.setSelectionRange(at[0], at[1]);
  }

  function refreshPlace(place) {
    const i = place == null ? -1 : fileIndex(place);
    if (S.tab !== "files" || i < 0) {
      rerender();
      return;
    }
    renderChrome();
    fillCard(i);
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
    meta.push(`<span class="r-by" data-rl="author" title="Opened by ${esc(r.author)}">${I.bot}${esc(r.author)}</span>`);
    if (r.project && !grouped) meta.push(projectLinkHtml(r.project));
    meta.push(`<code class="ref">${esc(r.branch)}</code><span>into</span>${baseRef(r.base)}`);
    if (r.openThreads) meta.push(`<span class="chip chip-th">${I.comment}${plural(r.openThreads, "open thread")}</span>`);
    if (r.drafts) meta.push(`<span class="chip chip-draft" title="Drafts you have not posted">${plural(r.drafts, "draft")}</span>`);
    const left = r.state === "open" ? "Your edits, waiting for the agent to take them in" : "Your edits that were pending when the review finished, never taken in";
    if (r.pendingEdits) meta.push(`<span class="chip chip-edit" title="${left}">${I.pencil}${plural(r.pendingEdits, "pending edit")}</span>`);
    if (isIdle(r)) meta.push(IDLE_MARK);
    const mark = r.state === "open" ? `<span class="wait" data-rl="new-mark" hidden>${I.clock}<span class="wait-t"></span></span>` : "";
    const href = reviewUrl(r.repo, r.number);
    const state = r.state === "open" ? statusHtml(r.status) : stateHtml(r.state);
    return `<div class="rl-row" data-rl="row" data-review="${esc(r.repo)}/${r.number}" data-href="${href}"><span class="udot"></span><div class="r-top">${state}<a class="r-t" href="${href}">${esc(r.title)}</a><span class="r-num">#${r.number}</span></div><div class="r-side">${mark}<span class="when"></span></div><div class="r-meta">${meta.join("")}</div>${rowNoteHtml(r)}</div>`;
  }

  // The first line of the note added or changed last, rule 56, without the marks that would make it a heading, a
  // list item or a quote, read with the whole note's link definitions and links into the row's own review.
  function rowNoteHtml(r) {
    const newest = r.newestNote;
    if (!newest) return "";
    const line = (newest.text.split("\n").find((l) => l.trim()) || "").replace(/^\s*(?:#{1,6}|[-*+]|\d{1,9}[.)]|>)\s+/, "");
    const more = r.noteCount > 1 ? `<span class="dot"></span><span class="r-more">${plural(r.noteCount - 1, "more note")}</span>` : "";
    return `<div class="r-notes" data-rl="row-note" title="The newest note of the review">${I.note}<span class="r-nt">${R.renderInline(newest.text, line, { repo: r.repo, number: r.number })}</span>${more}</div>`;
  }

  const isIdle = (r) => r.state === "open" && ago(r.activity) > IDLE_AFTER;
  const IDLE_MARK = `<span class="lbl lbl-idle" data-rl="idle">${I.idle}<span class="idle-t"></span></span>`;

  // A row stays where it was drawn, under the reviewer's hand; only what does not move it follows the newest
  // listing.
  function patchRow(el, r) {
    const sec = el.closest("[data-rl=section]").dataset.section;
    const newMark = el.querySelector("[data-rl=new-mark]");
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
    let idle = el.querySelector("[data-rl=idle]");
    if (idle && !isIdle(r)) idle.remove();
    if (!idle && isIdle(r)) {
      el.querySelector(".r-meta").insertAdjacentHTML("beforeend", IDLE_MARK);
      idle = el.querySelector("[data-rl=idle]");
    }
    if (isIdle(r)) {
      idle.title = `No activity since ${fmtDate(r.activity)}`;
      idle.querySelector(".idle-t").textContent = `idle ${span(ago(r.activity))}`;
    }
    const fresh = unreadOf(r);
    let mark = el.querySelector("[data-rl=unread]");
    el.classList.toggle("unread", !!fresh);
    if (!fresh && mark) mark.remove();
    if (fresh && !mark) {
      mark = document.createElement("span");
      mark.className = "newc";
      mark.dataset.rl = "unread";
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
    const n = newCount();
    document.title = `${n ? `(${n}) ` : ""}Reviews: redline`;
  }

  function patchList() {
    const el = document.getElementById("lists");
    if (!el) return;
    S.listPatched = Date.now();
    patchTitle();
    const byKey = new Map((S.listing ? S.listing.reviews : []).map((r) => [`${r.repo}/${r.number}`, r]));
    const drawnByKey = new Map((S.drawn ? S.drawn.reviews : []).map((r) => [`${r.repo}/${r.number}`, r]));
    const entry = (row) => byKey.get(row.dataset.review) || drawnByKey.get(row.dataset.review);
    for (const row of el.querySelectorAll("[data-rl=row]")) {
      const r = entry(row);
      if (r) patchRow(row, r);
    }
    for (const group of el.querySelectorAll("[data-rl=project-group]")) {
      const n = Array.from(group.querySelectorAll("[data-rl=row]"), entry).filter((r) => r && r.new.length).length;
      const mark = group.querySelector("[data-rl=group-new]");
      mark.hidden = !n;
      mark.title = badgeTitle(n);
      mark.querySelector(".wait-t").textContent = `${n} new for you`;
    }
    const bar = document.querySelector("[data-rl=list-changed]");
    if (bar) bar.hidden = !S.drawn || rowsKey() === S.drawnKey;
    askNews();
  }

  function listGroupHtml(item) {
    const heading = `<div class="lgroup-h" data-rl="group-heading">${projectLinkHtml(item.project)}<span class="muted" data-rl="group-count">${plural(item.rows.length, "review")}</span><span class="wait" data-rl="group-new" hidden>${I.clock}<span class="wait-t"></span></span></div>`;
    return `<div class="lgroup" data-rl="project-group" data-project="${esc(item.project)}">${heading}${item.rows.map((r) => listRowHtml(r, true)).join("")}</div>`;
  }

  function sectionHtml(sec, title, hint, rows, empty, tools) {
    const body = rows.length ? itemsHtml(listItems(rows), listGroupHtml, listRowHtml) : `<p class="lsec-empty">${empty}</p>`;
    return `<section class="lsec" data-rl="section" data-section="${sec}"><h2 class="lsec-h">${title}<span class="muted">${plural(rows.length, "review")}</span><span class="lsec-hint">${hint}</span><span class="grow"></span>${tools || ""}</h2>${body}</section>`;
  }

  function windowHtml() {
    if (words().length) return '<span class="lsec-note">The text filter searches finished reviews of any age</span>';
    return `<div class="seg" role="group" data-rl="done-window" title="How far back finished reviews go">${WINDOWS.map(([v, label]) => `<button type="button" class="${F.done === v ? "on" : ""}" data-act="done-window" data-window="${v}">${label}</button>`).join("")}</div>`;
  }

  function projectViewHtml() {
    if (!F.project) return "";
    const mine = S.listing.reviews.filter((r) => r.project === F.project);
    const open = mine.filter((r) => r.state === "open").length;
    const repos = [...new Set(mine.map((r) => r.repo))].sort();
    const where = repos.length ? `, in ${andList(repos)}` : "";
    return `<div class="pview"><span class="pview-ic">${I.project}</span><div class="pview-t"><b>${esc(F.project)}</b><span class="muted" data-rl="project-summary">${plural(mine.length, "review")}, ${open} open${esc(where)}</span></div><span class="grow"></span><button type="button" class="btn sm" data-act="all-projects">All projects</button></div>`;
  }

  function missingHtml() {
    return S.listing.repos
      .filter((repo) => repo.missing)
      .map((repo) => `<div class="notice missing" data-rl="missing-repo" data-repo="${esc(repo.name)}"><span>The repo <b>${esc(repo.name)}</b> is not at its registered path any more.</span><span class="grow"></span><button type="button" class="btn sm" data-act="remove-repo" data-rl="remove-repo" data-repo="${esc(repo.name)}" title="Take the repo off the list"${S.removal ? " disabled" : ""}>Remove</button></div>`)
      .join("");
  }

  function refusedHtml() {
    return S.listing.repos
      .filter((repo) => repo.refused)
      .map((repo) => `<div class="notice missing" data-rl="refused-repo" data-repo="${esc(repo.name)}"><span>The reviews of <b>${esc(repo.name)}</b> cannot be read: ${esc(repo.refused)}.</span></div>`)
      .join("");
  }

  function filtersHtml() {
    return `<div class="filters"><label class="search">${I.search}<input type="search" data-rl="filter-text" placeholder="Filter by title, number, author, branch, repo or project" autocomplete="off" spellcheck="false"></label><select class="pick" data-rl="filter-repo" title="Repo"></select><select class="pick" data-rl="filter-project" title="Project"></select><button type="button" class="link" data-act="clear-filters" hidden>Clear filters</button></div>`;
  }

  // The address can name a value nothing uses any more, which stays a choice so that the select can show it.
  function syncFilters() {
    const text = document.querySelector("[data-rl=filter-text]");
    if (!text) return;
    if (text.value !== F.q) text.value = F.q;
    const fill = (hook, label, values, chosen) => {
      const el = document.querySelector(`[data-rl=${hook}]`);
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
    const action = S.actionNotice ? `<p class="notice fail action-notice"><span>${esc(S.actionNotice)}</span><span class="grow"></span><button type="button" class="btn sm" data-act="dismiss-notice" data-rl="dismiss-notice">Dismiss</button></p>` : "";
    const notice = (S.listNotice ? `<p class="notice fail">${esc(S.listNotice)}</p>` : "") + action;
    if (!S.listing) {
      el.innerHTML = notice;
      return;
    }
    if (!S.listing.repos.length) {
      el.innerHTML = `${notice}<p class="notice">No repos are registered. <code>redline open</code> in a worktree opens a review and registers its repo.</p>`;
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
  }

  function renderList() {
    readFilters();
    const bar = '<div class="notice list-changed" data-rl="list-changed" hidden><span>The list changed.</span><span class="grow"></span><button type="button" class="btn sm" data-act="list-show" data-rl="list-show">Show</button></div>';
    document.getElementById("app").innerHTML = `<div id="chrome"></div><main id="body" class="body"><div class="ov"><div class="list">${filtersHtml()}${bar}<div id="lists" tabindex="-1"></div></div></div></main>`;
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

  function renderFailure(err) {
    S.shown = false;
    S.failed = true;
    document.getElementById("app").innerHTML = `<div id="chrome"></div><main id="body" class="body"><div class="ov"><div class="list"><p class="notice fail">${esc(err.message)}</p></div></div></main>`;
    renderChrome();
  }

  function flash(el) {
    el.classList.remove("flash");
    void el.offsetWidth;
    el.classList.add("flash");
  }

  // A target in a split pane is shown by bringing the split to the top of the column and the target near the top of
  // its pane; the pane's other side follows by aligned scrolling.
  function reveal(el, target) {
    const at = target || el;
    const outer = el.closest(".col, .ov");
    const pane = el.closest(".split-pane");
    if (pane && outer) {
      outer.scrollTop += pane.closest("[data-rl=file]").getBoundingClientRect().top - outer.getBoundingClientRect().top;
      pane.scrollTop += at.getBoundingClientRect().top - pane.getBoundingClientRect().top - PANE_OFFSET;
      const bottom = pane.getBoundingClientRect().bottom - 2 * PANE_OFFSET;
      if (el.getBoundingClientRect().top > bottom) pane.scrollTop += el.getBoundingClientRect().top - bottom;
    } else if (outer) outer.scrollTop += at.getBoundingClientRect().top - outer.getBoundingClientRect().top - NAV_OFFSET;
    flash(el);
  }

  // How far a target sits below the line where reading goes on: near the top of the column, or near the top of the
  // split pane holding it while that pane is in view. Every target of a pane scrolled past is above, and every target
  // of a pane further down is below, in the order of the pane's text.
  function belowReading(el, col) {
    const view = col.getBoundingClientRect();
    const line = view.top + HEAD_ROOM;
    const top = el.getBoundingClientRect().top;
    const pane = el.closest(".split-pane");
    if (!pane) return top - line;
    const box = pane.getBoundingClientRect();
    const inPane = top - box.top + pane.scrollTop;
    if (box.bottom <= line) return -1e9 + inPane;
    if (box.top >= view.bottom) return box.top - line + inPane;
    return top - box.top - PANE_OFFSET;
  }

  const scrollState = (col, el) => `${col.scrollTop}/${el.closest(".split-pane") ? el.closest(".split-pane").scrollTop : ""}`;

  // Steps on from the target shown last while nothing has scrolled, because that target is still the first one in view.
  // Changes are in the Files tab; threads are stepped through in the tab shown, the description's on Overview.
  function navigate(kind, dir) {
    if (kind === "change" && S.tab !== "files") switchTab("files");
    const col = scroller();
    const pos = document.getElementById("navpos");
    if (!col || !pos) return;
    const label = kind === "change" ? "change" : "thread";
    const els = Array.from(col.querySelectorAll(kind === "change" ? "[data-nav-change]" : "[data-nav-thread]")).filter((el) => el.getClientRects().length > 0);
    if (!els.length) {
      pos.textContent = `No ${label}s shown`;
      return;
    }
    const last = S.navLast && S.navLast.kind === kind && S.navLast.at === scrollState(col, S.navLast.el) ? els.indexOf(S.navLast.el) : -1;
    let idx;
    if (last >= 0) idx = last + dir;
    else if (dir > 0) idx = els.findIndex((el) => belowReading(el, col) + el.getBoundingClientRect().height > 0);
    else idx = els.findLastIndex((el) => belowReading(el, col) < 0);
    if (idx < 0 || idx >= els.length) {
      pos.textContent = dir > 0 ? `No more ${label}s below` : `No more ${label}s above`;
      return;
    }
    reveal(els[idx]);
    S.navLast = { kind, el: els[idx], at: scrollState(col, els[idx]) };
    pos.textContent = `${label.charAt(0).toUpperCase() + label.slice(1)} ${idx + 1} of ${els.length}`;
  }

  function onColScroll() {
    if (S.colRaf) return;
    S.colRaf = requestAnimationFrame(() => {
      S.colRaf = 0;
      const col = document.getElementById("col");
      if (!col) return;
      const line = col.getBoundingClientRect().top + 90;
      let act = null;
      for (const c of col.querySelectorAll(".card[data-rl=file]")) {
        if (c.getBoundingClientRect().top <= line) act = c.dataset.path;
        else break;
      }
      act = act || (S.files[0] && S.files[0].path);
      if (act === S.active) return;
      S.active = act;
      document.querySelectorAll(".tfile").forEach((b) => b.classList.toggle("on", b.dataset.path === act));
    });
  }

  function switchTab(tab) {
    if (S.tab === tab) return;
    S.tab = tab;
    S.menu = null;
    S.tmenu = null;
    S.navLast = null;
    renderChrome();
    renderBody();
  }

  function gotoFile(path) {
    switchTab("files");
    const i = fileIndex(path);
    if (i < 0) return;
    if (S.fileClosed.has(path)) {
      S.fileClosed.delete(path);
      fillCard(i);
    }
    const card = document.getElementById(`card-${i}`);
    const col = document.getElementById("col");
    col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top - 12;
  }

  function gotoThread(id) {
    const t = threadById(id);
    if (!t || !t.anchor) return;
    S.threadOpen.set(id, true);
    showIn(t.anchor.path, () => document.getElementById(`thread-${id}`));
  }

  const threadEl = (id) => document.querySelector(`[data-rl=thread][data-thread="${cssEsc(id)}"]`);
  function targetEl(to) {
    const box = threadEl(to.thread);
    return box && to.message != null ? box.querySelector(`[data-rl=message][data-number="${to.message}"]`) : box;
  }

  // Rule 58: what an address names shows where the review draws it, marked until the reader's next click or key.
  // Whether the review holds it is read from the review, since what is held need not be drawn, as under an open
  // editor; every review holds its conversation.
  function openTarget(to) {
    const t = threadById(to.thread);
    if (!t && to.thread !== CONVERSATION) {
      S.missing = `This review holds no thread ${to.thread}.`;
      renderChrome();
      return;
    }
    const held = to.message == null || (to.message >= 1 && to.message <= messageNumbers(t).size);
    if (t) S.threadOpen.set(t.id, true);
    S.modal = null;
    renderModal();
    S.mark = held ? { thread: to.thread, message: to.message } : null;
    showIn(t && t.anchor ? docOf(t.anchor) : null, () => (held ? targetEl(to) : threadEl(to.thread)));
    if (held) return;
    S.missing = `Thread ${to.thread} of this review holds no comment ${to.message}.`;
    renderChrome();
  }

  function unmark() {
    if (!S.mark && !S.missing) return;
    S.mark = null;
    S.missing = null;
    for (const el of document.querySelectorAll(".addressed")) el.classList.remove("addressed");
    for (const el of document.querySelectorAll("[data-rl=address-missing]")) el.remove();
  }

  async function copyLink(path) {
    const address = location.origin + path;
    try {
      await navigator.clipboard.writeText(address);
    } catch {
      S.link = address;
      S.modal = "link";
      renderModal();
      const field = document.querySelector("[data-rl=link-field]");
      field.focus();
      field.select();
      return;
    }
    toast("Link copied");
  }

  async function copyOutput(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      toast("The browser did not let the page copy the output; select its text instead.");
      return;
    }
    toast("Output copied");
  }

  // Rule 77: what a reader chose on a runnable block is kept while the page is open, for the blocks chosen on last.
  const KEPT_CHOICES = 400;
  function rememberRun(key, what, value) {
    const kept = S.runChoices.get(key) || {};
    S.runChoices.delete(key);
    S.runChoices.set(key, Object.assign(kept, { [what]: value }));
    while (S.runChoices.size > KEPT_CHOICES) S.runChoices.delete(S.runChoices.keys().next().value);
  }

  // Only the view that shows is built, and of a folded output only what its fold shows, so another view or the whole
  // output draws the block's outputs again, or what a run of it shows, and nothing else of the page.
  function chooseRun(el, what, value) {
    rememberRun(el.dataset.runKey, what, value);
    const block = el.closest("[data-rl=runnable]");
    const run = block && blockOf(block);
    if (!run) rerender();
    else if (el.closest("[data-rl=run-live]")) refreshBlock(block, run);
    else redrawOutputs(block, run);
  }

  // The block an element shows, read again from the text it was rendered from, or null when that text no longer holds
  // it there.
  function blockOf(el) {
    const at = el.dataset.textKey ? textAt(el.dataset.textKey) : null;
    const run = at && R.readRunBlocks(at.text)[Number(el.dataset.index)];
    if (!run || run.kind !== el.dataset.kind) return null;
    return Object.assign(run, { textKey: el.dataset.textKey, textId: el.dataset.text });
  }

  // A rendered file marks what the branch added or changed, which its outputs drawn anew take again.
  function redrawOutputs(block, run) {
    const old = Array.from(block.children).find((c) => c.matches("[data-rl=outputs]"));
    if (!old) return;
    const holder = document.createElement("div");
    holder.innerHTML = R.blockOutputsHtml(run, block.hasAttribute("data-ls"));
    old.replaceWith(holder.firstElementChild);
    const root = block.closest(".rl-md[data-place]");
    const f = root && root.dataset.place ? fileOf(root.dataset.place) : null;
    if (f && f.newText != null) {
      R.markBlocks(root, R.fileRows(f, "full"));
      if (!root.closest("[data-rl=split-rendered]")) for (const el of root.querySelectorAll(".rl-block-added, .rl-block-changed")) el.setAttribute("data-nav-change", "");
    }
    const inner = block.closest(".ren-inner");
    if (inner && inner._layout) inner._layout();
  }

  // Rule 78: running a block from the page. The server finds what a block can run on, and runs it with the key of
  // rule 79; two runs go at once, and the page queues the rest. A run's outputs go into a text being written, or are
  // the reader's alone, in the page's memory, until they are posted as a reply, kept as an edit of a file, or dropped.
  const MOST_GOING = 2;
  const WATCH_MS = 300;
  const SHOWN_LINES = 20;
  const KEY_ITEM = "redline.key";
  const KEY_FORM = /^[0-9a-f]{64}$/i;
  const VERSION_FORM = /^\d+\.\d+\.\d+$/;
  const UV_INSTALL = "curl -LsSf https://astral.sh/uv/install.sh | sh";
  const DUCKDB_INSTALL = "curl https://install.duckdb.org | sh";
  const RUN = { runtimes: null, asking: null, error: null, choices: new Map(), last: {}, typed: new Set(), trusted: new Set(), batches: new Map(), pending: new Set(), queue: [], going: 0, waitingKey: false, slotWait: false, key: null, timer: 0, pick: null, spec: null, ask: null, keyAsk: null, under: null, lastField: null, others: [], stopping: new Set(), cancelLater: new Set(), limits: null, listing: null, listTimer: 0 };
  const RUN_DIALOGS = ["run-pick", "run-spec", "run-trust", "run-key"];
  const STOPPED_BY_SAVE = "The run was stopped and its outputs were not written: the text was saved while its block ran.";
  const STOPPED_BY_CLOSE = "The run was stopped and its outputs were not written: the text was closed while its block ran.";
  const STOPPED_BY_LEAVING = "The run was stopped: the text its block stood in is no longer on the page.";
  const trustItem = () => `redline.trust.${S.opening}`;
  const onKey = (on) => JSON.stringify(on);
  const ACTIVE = ["queued", "waiting", "starting", "going"];

  function storedKey() {
    try {
      return localStorage.getItem(KEY_ITEM) || RUN.key;
    } catch {
      return RUN.key;
    }
  }

  // A page that may not store keeps the key and the answers to its questions until it is reloaded.
  function store(item, value) {
    try {
      if (value == null) localStorage.removeItem(item);
      else localStorage.setItem(item, value);
    } catch {
      // Kept in the page's memory only.
    }
  }

  function trusted() {
    try {
      const list = JSON.parse(localStorage.getItem(trustItem()) || "[]");
      return Array.isArray(list) ? list : [];
    } catch {
      return [];
    }
  }

  function trust(author) {
    const list = trusted();
    if (!list.includes(author)) list.push(author);
    store(trustItem(), JSON.stringify(list));
    RUN.trusted.add(JSON.stringify([trustItem(), author]));
  }

  const isTrusted = (author) => trusted().includes(author) || RUN.trusted.has(JSON.stringify([trustItem(), author]));

  // Whose a text is: the reader's, or another author's. A note is whoever changed it last, or else wrote it. An editor
  // keeps whose its text was when it opened, whatever became of that text in the review since.
  const readerOwns = () => ({ author: S.rv.reviewer, own: true });
  const branchOwns = () => ({ author: S.rv.review.author, own: false });
  const noteOwner = (n) => ((n.changedAt ? n.changedRole : n.role) === "reviewer" ? readerOwns() : { author: n.changedAt ? n.changedBy : n.author, own: false });

  // A rendered text by the key it was rendered under: its text, who wrote it and whether that is the reader, the text
  // it was opened on when it is someone else's open for editing, where it stands in words, and where a run's outputs
  // go: into the text, or to the reader alone, with the thread a reply can go to or the file an edit can keep them in.
  // The branch's own texts, its files, the description, the epic and tasks, are the review's author's.
  function textAt(textKey) {
    let k;
    try {
      k = JSON.parse(textKey);
    } catch {
      return null;
    }
    const rv = S.rv;
    const reader = readerOwns();
    const theirs = (author) => ({ author, own: false });
    const branch = branchOwns();
    if (k[0] === "msg") {
      const t = threadById(k[1]);
      const e = t && t.events[k[2]];
      if (!e) return null;
      const by = isReviewer(e) && !e.through ? reader : theirs(e.through || e.author);
      return Object.assign({ text: e.type === "verdict" ? e.summary : e.body, where: "a comment", goes: "private", reply: t.id }, by);
    }
    if (k[0] === "draft") {
      const d = draftById(k[1]);
      return d ? Object.assign({ text: d.body, where: "your draft", goes: "private", reply: d.kind === "reply" ? d.thread : null }, reader) : null;
    }
    if (k[0] === "comp") {
      const c = S.comp.get(k[1]);
      if (!c) return null;
      if (c.kind === "file") return Object.assign({ text: c.text, origin: c.base, where: `the file ${c.path} on the branch`, goes: "text" }, c.by);
      if (c.kind === "desc") return Object.assign({ text: c.text, origin: c.base, where: "the description", goes: "text" }, c.by);
      return Object.assign({ text: c.text, where: "your comment", goes: "text" }, reader);
    }
    if (k[0] === "note-edit") {
      const ed = S.noteEdit;
      return ed ? Object.assign({ text: ed.text, origin: ed.id ? ed.base : null, where: "a note", goes: "text" }, ed.by) : null;
    }
    if (k[0] === "tdialog") return S.tdialog && S.tdialog.text != null ? Object.assign({ text: S.tdialog.text, origin: S.tdialog.opened == null ? null : S.tdialog.opened, where: "a task's summary in the epic", goes: "text" }, S.tdialog.opened == null ? reader : S.tdialog.by) : null;
    if (k[0] === "desc") return Object.assign({ text: rv.description, where: "the description", goes: "private" }, branch);
    if (k[0] === "desc-draft") {
      const d = draftById(k[1]);
      return d ? Object.assign({ text: d.text, origin: rv.description, where: "your draft of the description", goes: "private" }, branch) : null;
    }
    if (k[0] === "file") {
      const f = fileOf(k[1]);
      return f && f.newText != null ? Object.assign({ text: f.newText, where: `the file ${k[1]} on the branch`, goes: finished() ? "private" : "file", path: k[1] }, branch) : null;
    }
    if (k[0] === "blob") return S.blob && S.blob.path === k[1] && S.blob.data && S.blob.data.text != null ? Object.assign({ text: S.blob.data.text, where: `the file ${k[1]}`, goes: "private" }, branch) : null;
    if (k[0] === "note") {
      const n = rv.notes.find((x) => x.id === k[1]);
      return n ? Object.assign({ text: n.text, where: "a note", goes: "private" }, noteOwner(n)) : null;
    }
    if (k[0] === "epic" || k[0] === "task") {
      const text = tasksNow().lay.files.get(k[1]);
      return text == null ? null : Object.assign({ text, where: `the file ${k[1]} on the branch`, goes: "private" }, branch);
    }
    return null;
  }

  // Rule 70: the parts of a named block are the blocks of its text with its kind and name; a block alone is its script.
  const scriptIdOf = (textKey, b) => JSON.stringify([textKey, b.kind, b.name || b.index]);

  function scriptAt(textKey, index) {
    const at = textAt(textKey);
    if (!at) return null;
    const blocks = R.readRunBlocks(at.text);
    const b = blocks[index];
    if (!b) return null;
    const parts = b.name ? blocks.filter((x) => x.kind === b.kind && x.name === b.name) : [b];
    return { id: scriptIdOf(textKey, b), textKey, at, block: b, parts, kind: b.kind, name: b.name };
  }

  // Whose code a script is. A text of someone else's opened for editing holds their code where a part is as a block of
  // the text it was opened on, and the reader's where every part differs from those.
  function ownerOf(s) {
    const at = s.at;
    if (at.origin == null) return { own: at.own, author: at.author };
    const before = R.readRunBlocks(at.origin);
    const theirs = s.parts.some((p) => before.some((b) => b.kind === p.kind && b.code === p.code));
    return theirs ? { own: at.own, author: at.author } : { own: true, author: S.rv.reviewer };
  }

  function loadRuntimes() {
    if (RUN.asking) return RUN.asking;
    RUN.asking = getJson(`${apiUrl(S.repo, S.number)}/runtimes`)
      .then(
        (got) => {
          RUN.runtimes = got;
          RUN.error = null;
        },
        (err) => {
          RUN.error = err.message;
        },
      )
      .finally(() => {
        RUN.asking = null;
      });
    return RUN.asking;
  }

  const versionOrder = (a, b) => {
    const [x, y] = [a.split(".").map(Number), b.split(".").map(Number)];
    for (let i = 0; i < 3; i += 1) if (x[i] !== y[i]) return x[i] - y[i];
    return 0;
  };

  // The releases the picker offers, newest first: those uv can fetch that are not installed, and versions typed by
  // hand.
  function releasesOffered() {
    const rt = RUN.runtimes;
    const have = new Set(rt.sql.installed.map((p) => p.version));
    return Array.from(new Set([...rt.sql.releases, ...RUN.typed]))
      .filter((v) => !have.has(v))
      .sort((a, b) => versionOrder(b, a));
  }

  // Every configuration a block of the kind can run on, in the order the picker lists them.
  function offered(kind) {
    const rt = RUN.runtimes;
    if (!rt || rt.off) return [];
    if (kind === "sql") return [...rt.sql.installed.map((p) => ({ source: "installed", version: p.version })), ...rt.sql.builds.map((b) => ({ source: "build", build: b.build })), ...(rt.uv ? releasesOffered().map((version) => ({ source: "release", version })) : [])];
    return [...(rt.python.venv ? [{ source: "venv" }] : []), ...(rt.uv ? S.rv.specs.map((s) => ({ source: "spec", spec: s.id })) : [])];
  }

  function inOrder(kind, list) {
    const all = offered(kind).map(onKey);
    const keys = new Set(list.map(onKey));
    return offered(kind).filter((on, i) => keys.has(all[i]));
  }

  // What a script runs on: what its reader chose for it in the page; else, for SQL, the DuckDB versions its block's
  // outputs say they ran on, where they can run here; else what the reader ran a block of the kind on last; else the
  // newest DuckDB installed, the branch's build or the newest release, or the branch's .venv or the first
  // specification.
  function chosenFor(id, kind, outputs) {
    const can = offered(kind);
    const has = (on) => can.some((c) => onKey(c) === onKey(on));
    const kept = RUN.choices.get(id);
    if (kept) return inOrder(kind, kept.filter(has));
    const said = kind === "sql" ? outputs.map(R.outputLabel).filter((v) => VERSION_FORM.test(v)) : [];
    const fromOutputs = said.map((version) => [{ source: "installed", version }, { source: "release", version }].find(has)).filter(Boolean);
    if (fromOutputs.length) return inOrder(kind, fromOutputs);
    const last = (RUN.last[kind] || []).filter(has);
    if (last.length) return inOrder(kind, last);
    const rt = RUN.runtimes;
    if (!rt || rt.off) return [];
    if (kind === "sql") {
      const installed = rt.sql.installed;
      if (installed.length) return [{ source: "installed", version: installed[installed.length - 1].version }];
      if (rt.sql.builds.length) return [{ source: "build", build: rt.sql.builds[0].build }];
      const releases = can.filter((on) => on.source === "release");
      return releases.length ? [releases[0]] : [];
    }
    return can.length ? [can[0]] : [];
  }

  // Why nothing can run a block of the kind, or null.
  function nothingFor(kind) {
    const rt = RUN.runtimes;
    if (!rt) return null;
    if (rt.off) return rt.off;
    if (kind === "sql" && !rt.uv && !rt.sql.installed.length && !rt.sql.builds.length) return "Nothing here runs SQL: no DuckDB program is installed or built, and uv, which fetches DuckDB, is not on the server's path";
    if (kind === "python" && !rt.uv && !rt.python.venv) return "Nothing here runs Python: the branch has no worktree with a .venv, and uv, which makes environments from run specifications, is not on the server's path";
    return null;
  }

  function onLabel(on) {
    if (on.source === "installed") return `DuckDB ${on.version}`;
    if (on.source === "release") return `DuckDB ${on.version} through uv`;
    if (on.source === "build") return `the branch's build/${on.build}`;
    if (on.source === "venv") return "the branch's .venv";
    const spec = S.rv.specs.find((x) => x.id === on.spec);
    return spec ? spec.name : "a run specification that is gone";
  }

  // What Run says it runs on: a version, the branch, a specification's name, or how many.
  function runLabel(chosen) {
    if (chosen.length > 1) return `Run on ${chosen.length}`;
    if (!chosen.length) return "Run";
    const on = chosen[0];
    if (on.source === "installed" || on.source === "release") return `Run on ${on.version}`;
    if (on.source === "build" || on.source === "venv") return "Run on this branch";
    const spec = S.rv.specs.find((x) => x.id === on.spec);
    return spec ? `Run on ${spec.name}` : "Run";
  }

  // What an output says it ran on, in a sentence.
  function outputWords(o) {
    const label = R.outputLabel(o);
    return /^\d/.test(label) ? `duckdb ${label}` : label === "not said" ? "what it does not say" : label;
  }

  // Rule 78: what a block shows of running: Run, which does nothing while its script runs, and under the code each
  // run as it goes, or what the runs left for the reader.
  R.keepRunState((run) => runParts(run));

  function runParts(run) {
    const id = run.textKey ? scriptIdOf(run.textKey, run) : null;
    const batch = id && RUN.batches.get(id);
    const shows = !!batch && batch.codes[run.part - 1] === run.code;
    return { go: goHtml(run, id, shows && batch.active), live: shows ? liveHtml(batch, run.part, run) : "" };
  }

  function goHtml(run, id, running) {
    const chosen = RUN.runtimes ? chosenFor(id, run.kind, run.outputs) : [];
    const why = nothingFor(run.kind);
    const label = running ? "Running" : runLabel(chosen);
    const title = running ? "It runs: what it does shows under the code, with Cancel" : why || (chosen.length ? `Run on ${andList(chosen.map(onLabel))}` : run.name ? `Run ${run.name}, from its first part` : "Run the block");
    return `<span class="rl-run-go" data-rl="run-go"><button type="button" class="rl-run-btn${running ? " running" : ""}" data-act="run-block" data-rl="run-block" title="${esc(title)}"${running ? ' aria-busy="true"' : ""}>${running ? '<span class="rl-spin" aria-hidden="true"></span>' : I.play}${esc(label)}</button><button type="button" class="rl-run-pick" data-act="run-pick" data-rl="run-pick" title="Choose what it runs on" aria-label="Choose what it runs on">${I.down}</button></span>`;
  }

  function phaseOf(r) {
    const v = r.view;
    if (r.state === "queued") return ["queued", RUN.waitingKey ? "Waits for the key that redline key prints" : "Waits for its turn: two runs go at once"];
    if (r.state === "waiting") return ["waiting", "Waits for its turn: the server runs two at once, and starts this one when one of them ends"];
    if (r.state === "unstarted") return ["unstarted", `Did not start: ${r.error}`];
    if (r.state === "cancelled") return ["cancelled", "Cancelled before it started"];
    if (r.state === "lost") return ["lost", r.error];
    if (!v) return ["starting", "Starting"];
    if (v.phase === "done") return ["done", v.outcome === "failed" ? `Failed: ${v.error}` : v.outcome === "stopped" ? "Stopped" : "Done"];
    if (v.stopping) return ["stopping", `Stopping: asked to end, and ended by force if it has not within ${v.preparing === "building" ? 30 : 5} s`];
    if (v.phase === "preparing") {
      if (v.preparing === "fetching") return ["fetching", "Fetching through uv, which keeps what it fetched for the next run"];
      if (v.preparing === "building") return ["building", "Building the branch's duckdb, as its first import after a change does"];
      return ["preparing", "Preparing"];
    }
    return ["running", "Running"];
  }

  function timeOf(r) {
    const v = r.view;
    if (!v || !r.began) return "";
    if (v.phase === "preparing") return `${Math.round((Date.now() - r.began) / 1000)} s`;
    if (v.seconds == null) return "";
    return v.phase === "done" ? `${v.seconds} s` : `${v.seconds} s of ${v.limits.seconds} s`;
  }

  const lastLines = (text, most) => {
    const rows = text.replace(/\n$/, "").split("\n");
    return rows.length > most ? [`(${rows.length - most} lines before these)`, ...rows.slice(-most)].join("\n") : rows.join("\n");
  };

  // One configuration of a run: its phase, its time, Cancel while it may still end, what the part printed so far, and
  // that the server does not answer while it does not; a part of null shows what every part printed.
  function runRowHtml(batch, r, part) {
    const v = r.view;
    const [phase, words] = phaseOf(r);
    const time = timeOf(r);
    const n = batch.runs.indexOf(r);
    const going = ACTIVE.includes(r.state);
    const cancel = going ? `<button type="button" class="btn xs" data-act="run-cancel" data-rl="run-cancel" data-batch="${esc(batch.id)}" data-n="${n}">${(v && v.stopping) || r.stopAsked || r.cancel ? "Stopping" : "Cancel"}</button>` : "";
    const prepared = v && v.phase === "preparing" && v.prepareText ? `<pre class="rl-live-lines rl-live-prepare" data-rl="run-prepare">${esc(lastLines(R.printable(v.prepareText), 4))}</pre>` : "";
    const printed = !v ? "" : part == null ? v.parts.map((p, i) => (p.text ? (v.parts.length > 1 ? `Part ${i + 1}:\n` : "") + p.text : "")).join("") : (v.parts[part - 1] || {}).text || "";
    const lines = printed ? `<pre class="rl-live-lines" data-rl="run-lines">${esc(lastLines(R.printable(printed), SHOWN_LINES))}</pre>` : "";
    const unanswered = r.unanswered && going ? `<p class="rl-live-unanswered" data-rl="run-unanswered">${esc(r.unanswered)}</p>` : "";
    return `<div class="rl-live-row" data-rl="run-row" data-phase="${phase}" data-on="${esc(onKey(r.on))}"><div class="rl-live-line"><span class="rl-chip">${esc(onLabel(r.on))}</span><span class="rl-live-phase" data-rl="run-phase">${esc(words)}</span>${time ? `<span class="muted" data-rl="run-time">${time}</span>` : ""}<span class="grow"></span>${cancel}</div>${unanswered}${prepared}${lines}</div>`;
  }

  // What did not run, each with what it printed while it prepared, folded when that is long.
  const FOLD_PREPARED = 6;
  function failedHtml(batch) {
    const list = [...batch.failed, ...(batch.note ? [{ words: batch.note, printed: "" }] : [])];
    const printed = (text) => {
      const rows = text.replace(/\n$/, "").split("\n");
      return `<details class="rl-prepared" data-rl="run-prepared"${rows.length > FOLD_PREPARED ? "" : " open"}><summary>What it printed while it prepared, ${plural(rows.length, "line")}</summary><pre>${esc(rows.join("\n"))}</pre></details>`;
    };
    return list.length ? `<ul class="rl-live-failed" data-rl="run-failed">${list.map((f) => `<li>${esc(f.words)}${f.printed ? printed(f.printed) : ""}</li>`).join("")}</ul>` : "";
  }

  // An output's value of a field of its header, or null.
  const valueOf = (o, name) => (o.fields.find(([n, value]) => n === name && value) || [null, null])[1];

  // How an output ended, by the fields that say so; an exit status of 0 says nothing.
  const endOf = (o, name) => {
    const value = valueOf(o, name);
    return name === "exit" && value === "0" ? null : value;
  };

  // Each of the reader's outputs that ran on what a stored output ran on, the same duckdb and python, says whether it
  // is the same, the same text that ended the same way, and else stands compared with it, with what differs in how
  // the two ended; the others show as they are.
  function mineHtml(outs, stored) {
    const html = [];
    const rest = [];
    for (const o of outs) {
      const twin = stored.find((s) => valueOf(s, "duckdb") === valueOf(o, "duckdb") && valueOf(s, "python") === valueOf(o, "python"));
      if (!twin) {
        rest.push(o);
        continue;
      }
      const ends = ["exit", "stopped"].filter((name) => endOf(twin, name) !== endOf(o, name)).map((name) => `${name}: ${endOf(o, name) || "none"} in yours, ${endOf(twin, name) || "none"} in the stored one`);
      const label = esc(R.outputLabel(o));
      const key = `mine.${R.keyOf(JSON.stringify([twin.fields, twin.text, o.fields, o.text]))}`;
      if (twin.text === o.text && !ends.length) html.push(`<p class="rl-mine-same" data-rl="run-same">${I.check}Your output on ${label} is the same as the stored one.</p>`);
      else if (twin.text === o.text) html.push(`<div class="rl-mine-differs" data-rl="run-differs"><p>Your output on ${label} differs from the stored one in how it ended: ${esc(ends.join("; "))}. The text is the same; the stored one shows first.</p>${R.outputsHtml([twin], `${key}:stored`)}${R.outputsHtml([o], `${key}:yours`)}</div>`);
      else html.push(`<div class="rl-mine-differs" data-rl="run-differs"><p>Your output on ${label} differs from the stored one${ends.length ? `, also in how it ended: ${esc(ends.join("; "))}` : ""}:</p>${R.outputsHtml([twin, o], key, ["the stored one", "yours"])}</div>`);
    }
    if (rest.length) html.push(R.outputsHtml(rest, `mine.${R.keyOf(JSON.stringify(rest.map((o) => [o.fields, o.text])))}`));
    return html.join("");
  }

  // What a run shows under a part of its script: each configuration as it goes; then, for outputs that went into the
  // text, only what did not go, and for outputs of the reader's alone, those outputs, compared with the block's own,
  // and once for the run, under its first part, what can be done with them.
  function liveHtml(batch, part, run) {
    const discard = (words) => `<button type="button" class="btn xs" data-act="run-discard" data-rl="run-discard" data-batch="${esc(batch.id)}">${words}</button>`;
    if (batch.active) {
      const what = batch.name ? `${esc(batch.name)}, from its first part,` : "the block";
      return `<div class="rl-live" data-rl="run-progress"><div class="rl-live-head"><span class="rl-spin" aria-hidden="true"></span><b>Running ${what}</b><span class="muted">in a folder of its own, with your permissions</span></div>${batch.runs.map((r) => runRowHtml(batch, r, part)).join("")}</div>`;
    }
    if (batch.goes === "text") return batch.failed.length || batch.note ? `<div class="rl-live rl-live-done" data-rl="run-done">${failedHtml(batch)}${discard("Dismiss")}</div>` : "";
    const outs = batch.result ? batch.result[part - 1] || [] : [];
    const first = part === 1;
    const held = batch.posting ? " disabled" : "";
    const action = !first || !batch.result ? "" : batch.goes === "file" ? `<button type="button" class="btn xs primary" data-act="run-keep" data-rl="run-keep" data-batch="${esc(batch.id)}" title="Make an edit of the file with these outputs after the block, as the file editor would">Keep as a suggested edit</button>` : batch.reply ? `<button type="button" class="btn xs primary" data-act="run-reply" data-rl="run-reply" data-batch="${esc(batch.id)}" title="Reply with the block and these outputs"${held}>Post as a reply</button>` : "";
    const note = `Only you see it, and it is gone when you reload the page${batch.goes === "file" ? "; the file does not change" : ""}.`;
    const head = `<div class="rl-mine-head">${I.eye}<b>Your run.</b><span data-rl="run-private">${note}</span><span class="grow"></span>${action}${first ? discard("Discard") : ""}</div>`;
    return `<div class="rl-mine" data-rl="run-result">${head}${first ? failedHtml(batch) : ""}${outs.length ? mineHtml(outs, run ? run.outputs : []) : ""}</div>`;
  }

  // In the Write tab the blocks are not drawn, so their runs show under the text.
  function stripHtml(key) {
    const textKey = JSON.stringify(["comp", key]);
    return Array.from(RUN.batches.values())
      .filter((b) => b.textKey === textKey && (b.active || b.failed.length || b.note))
      .map((b) => {
        const what = b.name ? esc(b.name) : `${b.kind === "sql" ? "SQL" : "Python"} block ${b.index + 1}`;
        const rows = b.active ? b.runs.map((r) => runRowHtml(b, r, null)).join("") : `${failedHtml(b)}<button type="button" class="btn xs" data-act="run-discard" data-rl="run-discard" data-batch="${esc(b.id)}">Dismiss</button>`;
        return `<div class="rl-live" data-rl="run-progress"><div class="rl-live-head">${b.active ? '<span class="rl-spin" aria-hidden="true"></span>' : ""}<b>${b.active ? "Running" : "Ran"} ${what}</b></div>${rows}</div>`;
      })
      .join("");
  }

  // Draws again what the page shows of a script's runs: on each of its blocks, and under the text it is written in.
  function refreshScript(textKey, kind, name, index) {
    const at = textAt(textKey);
    const blocks = at ? R.readRunBlocks(at.text) : [];
    for (const el of document.querySelectorAll("[data-rl=runnable]")) {
      if (el.dataset.textKey !== textKey || el.dataset.kind !== kind) continue;
      if (name ? el.dataset.name !== name : Number(el.dataset.index) !== index) continue;
      const run = blocks[Number(el.dataset.index)];
      if (run && run.kind === kind) refreshBlock(el, Object.assign(run, { textKey }));
    }
    const k = JSON.parse(textKey);
    if (k[0] !== "comp") return;
    for (const strip of document.querySelectorAll("[data-rl=run-strip]")) if (strip.dataset.key === k[1]) strip.innerHTML = stripHtml(k[1]);
  }

  const refreshBatch = (batch) => refreshScript(batch.textKey, batch.kind, batch.name, batch.index);

  function refreshBlock(el, run) {
    const parts = runParts(run);
    const go = el.querySelector(":scope > .rl-run-src [data-rl=run-go]");
    if (go) go.outerHTML = parts.go;
    const live = el.querySelector(":scope > [data-rl=run-live]");
    if (live) live.innerHTML = parts.live;
  }

  async function runBlock(textKey, index) {
    const first = scriptAt(textKey, index);
    if (!first) {
      toast("The block is no longer where it was; run it where it stands now.");
      return;
    }
    const was = RUN.batches.get(first.id);
    if ((was && was.active) || RUN.pending.has(first.id)) return;
    RUN.pending.add(first.id);
    try {
      if (!RUN.runtimes) await loadRuntimes();
    } finally {
      RUN.pending.delete(first.id);
    }
    const s = scriptAt(textKey, index);
    if (!s) return;
    const configs = chosenFor(s.id, s.kind, s.block.outputs);
    if (!RUN.runtimes || nothingFor(s.kind) || !configs.length) {
      openPicker(textKey, index);
      return;
    }
    confirmRun(s, configs);
  }

  // A Run without anything to run on starts nothing and says why. The question before someone else's code holds the
  // code it shows, and that code is what runs.
  function confirmRun(s, configs) {
    if (!configs.length) {
      toast(nothingFor(s.kind) ? `${nothingFor(s.kind)}.` : "Nothing is checked to run it on: choose in the picker, the control beside Run.");
      return;
    }
    const who = ownerOf(s);
    if (who.own || isTrusted(who.author)) {
      begin(s, configs, who);
      return;
    }
    RUN.ask = { script: s, configs, author: who.author, where: s.at.where, code: s.parts.map((p) => p.code).join("\n") };
    openRunDialog("run-trust");
    const yes = document.querySelector("[data-rl=trust-run]");
    if (yes) yes.focus();
  }

  // Rule 78: the answer runs what the question showed. Where the block's code or its author changed meanwhile, as when
  // a poll brought a new text, the question is asked again for what stands there now.
  function answeredYes() {
    const a = RUN.ask;
    if (!a) return;
    RUN.ask = null;
    closeRunDialog();
    const now = scriptAt(a.script.textKey, a.script.block.index);
    const same = !!now && now.id === a.script.id && now.parts.length === a.script.parts.length && now.parts.every((p, n) => p.code === a.script.parts[n].code) && ownerOf(now).author === a.author;
    if (same) {
      trust(a.author);
      begin(a.script, a.configs, ownerOf(now));
    } else if (now) confirmRun(now, chosenFor(now.id, now.kind, now.block.outputs).length ? chosenFor(now.id, now.kind, now.block.outputs) : a.configs);
    else toast("The block is no longer where it was, so nothing ran.");
  }

  // A dialog of running opens over the dialog that was open, and closing it gives that one back as it was: its text,
  // caret and scroll.
  function openRunDialog(kind) {
    if (!RUN_DIALOGS.includes(S.modal)) RUN.under = { modal: S.modal, back: keptView() };
    S.modal = kind;
    S.menu = null;
    renderModal();
  }

  function closeRunDialog() {
    const under = RUN.under;
    RUN.under = null;
    S.modal = under ? under.modal : null;
    renderModal();
    if (under) under.back();
  }

  const SCROLLED = ["#overlay .modal-body", "#overlay .de-preview", "#overlay .de-text", "#overlay [data-rl=note-text]", "#overlay [data-rl=note-preview]", "#overlay #tk-preview", "#overlay [data-rl=summary-text]"];
  function fieldSelector(el) {
    if (!el || !el.isConnected || !el.matches("textarea, input")) return null;
    if (el.dataset.key) return `${el.tagName.toLowerCase()}[data-key="${cssEsc(el.dataset.key)}"]`;
    return el.dataset.rl ? `[data-rl="${cssEsc(el.dataset.rl)}"]` : null;
  }

  function keptView() {
    const active = document.activeElement;
    const field = fieldSelector(active) ? active : RUN.lastField && RUN.lastField.isConnected ? RUN.lastField : null;
    const selector = fieldSelector(field);
    const caret = field ? [field.selectionStart, field.selectionEnd] : null;
    const fieldTop = field ? field.scrollTop : 0;
    const tops = SCROLLED.map((s) => {
      const el = document.querySelector(s);
      return el ? el.scrollTop : null;
    });
    return () => {
      SCROLLED.forEach((s, n) => {
        const el = document.querySelector(s);
        if (el && tops[n] != null) el.scrollTop = tops[n];
      });
      const again = selector && document.querySelector(selector);
      if (!again) return;
      again.focus({ preventScroll: true });
      if (caret && caret[0] != null) again.setSelectionRange(caret[0], caret[1]);
      again.scrollTop = fieldTop;
    };
  }

  function begin(s, configs, who) {
    const was = RUN.batches.get(s.id);
    if (was && was.active) return;
    if (!configs.length) {
      confirmRun(s, configs);
      return;
    }
    RUN.choices.set(s.id, configs);
    RUN.last[s.kind] = configs;
    const runs = configs.map((on) => ({ on, state: "queued", view: null, error: null, rid: null, began: null, cancel: false, reading: false, unanswered: null, stopWanted: false }));
    const batch = { id: s.id, textKey: s.textKey, kind: s.kind, name: s.name, index: s.block.index, codes: s.parts.map((p) => p.code), goes: s.at.goes, reply: s.at.reply || null, path: s.at.path || null, author: who.author, own: who.own, runs, active: true, failed: [], note: null, result: null, written: null, abandoned: false, posting: false };
    RUN.batches.set(s.id, batch);
    for (const r of runs) RUN.queue.push([batch, r]);
    refreshBatch(batch);
    if (storedKey()) pump();
    else askKey(null);
  }

  // A read or a stop that gets no answer within a few seconds counts as unanswered, and is asked again. A start is
  // never given up, since the server starts a run before it answers: past the deadline late is called, and the same
  // request is waited for.
  const ANSWER_MS = 6000;
  async function runRequest(method, url, body, late) {
    const options = { method, headers: { "X-Redline-Key": storedKey() || "" } };
    if (method !== "GET") options.headers["X-Redline"] = "1";
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    const ended = new AbortController();
    const timer = setTimeout(() => (late ? late() : ended.abort()), ANSWER_MS);
    if (!late) options.signal = ended.signal;
    try {
      return await getJson(url, options);
    } catch (err) {
      if (ended.signal.aborted) throw new Error(`no answer within ${ANSWER_MS / 1000} s`);
      throw err;
    } finally {
      clearTimeout(timer);
    }
  }

  function pump() {
    while (RUN.going < MOST_GOING && RUN.queue.length && !RUN.waitingKey && !RUN.slotWait) {
      const [batch, r] = RUN.queue.shift();
      if (r.state === "queued" || r.state === "waiting") startRun(batch, r);
    }
  }

  // A start the server refuses while it runs two, of this review or another, waits for one of them to end; one it
  // refuses while the listing then shows a free place is tried once again, as the place may have freed meanwhile. A
  // Cancel pressed before the server answered is sent once the answer names the run.
  async function startRun(batch, r) {
    RUN.going += 1;
    const waited = r.state === "waiting";
    r.state = "starting";
    refreshBatch(batch);
    const late = () => {
      r.unanswered = "The server has not answered the start yet; the page waits for its answer and sends it no second start.";
      refreshBatch(batch);
    };
    try {
      const got = await runRequest("POST", `${apiUrl(S.repo, S.number)}/runs`, { kind: batch.kind, file: batch.name, parts: batch.codes, on: r.on }, late);
      r.unanswered = null;
      r.rid = got.run;
      r.state = "going";
      r.began = Date.now();
      if (r.cancel) stopRun(r);
      watch();
    } catch (err) {
      RUN.going -= 1;
      r.unanswered = null;
      const place = err.status === 409 && !r.cancel ? await placeOnServer() : null;
      if (r.cancel) {
        r.state = "cancelled";
        settle(batch);
      } else if (err.status === 403 || (place && place.refused && place.refused.status === 403)) {
        r.state = waited ? "waiting" : "queued";
        RUN.queue.unshift([batch, r]);
        askKey(err.status === 403 ? err.message : place.refused.message);
      } else if (place && place.full) {
        r.state = "waiting";
        RUN.queue.unshift([batch, r]);
        RUN.slotWait = true;
        listSoon();
      } else if (place && place.free && !r.retried) {
        r.retried = true;
        r.state = "queued";
        RUN.queue.unshift([batch, r]);
      } else {
        r.state = "unstarted";
        r.error = place && place.refused ? place.refused.message : err.message;
        settle(batch);
      }
      pump();
    }
    refreshBatch(batch);
  }

  // Whether the server has a free place, has none, or refused to say.
  async function placeOnServer() {
    try {
      const got = await runRequest("GET", `${apiUrl(S.repo, S.number)}/runs`);
      noteListed(got);
      return got.going >= got.most ? { full: true } : { free: true };
    } catch (err) {
      return { refused: err };
    }
  }

  const waitingForPlace = () => Array.from(RUN.batches.values()).some((b) => b.runs.some((r) => r.state === "waiting"));

  // A listing refused while a run waits for a place ends the wait as a refused read ends a run: for the key it asks
  // for the key, otherwise the waiting runs end with the server's words.
  function listingRefused(err) {
    if (!waitingForPlace() || !refusal(err)) return;
    if (err.status === 403) {
      askKey(err.message);
      return;
    }
    for (const [batch, r] of RUN.queue.splice(0)) {
      if (r.state !== "waiting") {
        RUN.queue.push([batch, r]);
        continue;
      }
      r.state = "unstarted";
      r.error = err.message;
      settle(batch);
      refreshBatch(batch);
    }
    RUN.slotWait = false;
    listSoon();
    pump();
  }

  function watch() {
    if (!RUN.timer) RUN.timer = setInterval(watchRuns, WATCH_MS);
  }

  function watchRuns() {
    const going = [];
    for (const batch of RUN.batches.values()) for (const r of batch.runs) if (r.state === "going") going.push([batch, r]);
    if (!going.length) {
      clearInterval(RUN.timer);
      RUN.timer = 0;
      return;
    }
    if (RUN.waitingKey) return;
    for (const [batch, r] of going) {
      if (r.stopWanted && !r.stopping) stopRun(r);
      if (!r.reading) readRun(batch, r);
    }
  }

  // A run ends for the page when the server says so, or when the server refuses to read it, with its words; while the
  // server does not answer, the run says so and the page asks again.
  function lose(batch, r, error) {
    if (r.state !== "going") return;
    r.state = "lost";
    r.error = error;
    RUN.going -= 1;
    settle(batch);
    pump();
  }

  const refusal = (err) => err.status >= 400 && err.status < 500;
  const unanswered = (err) => `The server does not answer (${err.message}); the page asks again.`;

  async function readRun(batch, r) {
    r.reading = true;
    try {
      r.view = await runRequest("GET", `/api/runs/${encodeURIComponent(r.rid)}`);
      r.unanswered = null;
      if (r.view.limits) RUN.limits = r.view.limits;
      if (r.view.phase === "done" && r.state === "going") {
        r.state = "ended";
        RUN.going -= 1;
        settle(batch);
        pump();
      }
    } catch (err) {
      if (err.status === 403) askKey(err.message);
      else if (refusal(err)) lose(batch, r, err.status === 404 ? "The server no longer knows this run: it stopped or started again meanwhile" : err.message);
      else r.unanswered = unanswered(err);
    } finally {
      r.reading = false;
    }
    refreshBatch(batch);
  }

  function cancelRun(batch, n) {
    const r = batch.runs[n];
    if (!r) return;
    if (r.state === "queued" || r.state === "waiting") {
      r.state = "cancelled";
      settle(batch);
    } else if (r.state === "starting") r.cancel = true;
    else if (r.state === "going") stopRun(r);
    refreshBatch(batch);
  }

  async function stopRun(r) {
    r.stopAsked = true;
    r.stopWanted = false;
    r.stopping = true;
    const batch = Array.from(RUN.batches.values()).find((b) => b.runs.includes(r));
    try {
      r.view = await runRequest("DELETE", `/api/runs/${encodeURIComponent(r.rid)}`);
      r.unanswered = null;
    } catch (err) {
      if (err.status === 403) {
        r.stopWanted = true;
        askKey(err.message);
      } else if (refusal(err) && batch) lose(batch, r, err.message);
      else {
        r.unanswered = unanswered(err);
        r.stopWanted = true;
      }
    } finally {
      r.stopping = false;
    }
    if (batch) refreshBatch(batch);
  }

  function settle(batch) {
    if (!batch.active || batch.runs.some((r) => ACTIVE.includes(r.state))) return;
    batch.active = false;
    deliver(batch);
  }

  // A text closed while its block runs keeps no outputs of that run, which is stopped, and the page says so.
  function closeText(textKey) {
    if (abandonRuns(textKey)) toast(STOPPED_BY_CLOSE);
  }

  // Every run of the page whose text left it, however it left (posted, deleted, removed, here or in another tab), is
  // stopped, and the page says so; what such a run gave to the reader alone has nowhere to show and goes too. A read
  // of the review that failed in part says nothing of what left.
  function sweepRuns() {
    if (!S.rv || S.stale) return;
    let stopped = false;
    for (const batch of Array.from(RUN.batches.values())) {
      if (batch.abandoned || textAt(batch.textKey)) continue;
      if (batch.active) stopped = abandonRuns(batch.textKey) || stopped;
      else RUN.batches.delete(batch.id);
    }
    if (stopped) toastToo(STOPPED_BY_LEAVING);
  }

  // Rule 78: a text saved or posted while its block runs keeps no outputs of that run, which is stopped.
  function abandonRuns(textKey) {
    let any = false;
    for (const batch of RUN.batches.values()) {
      if (batch.textKey !== textKey || !batch.active) continue;
      any = true;
      batch.abandoned = true;
      batch.runs.forEach((r, n) => cancelRun(batch, n));
    }
    return any;
  }

  const printableHeader = (header) => Object.fromEntries(Object.entries(header || {}).map(([name, value]) => [name, Array.isArray(value) ? value.map((v) => R.printable(String(v))) : value == null ? value : R.printable(String(value))]));

  // Each run that ran a part gives an output for every part, from the header and text the server measured, as text:
  // terminal sequences and control characters taken out of both. A run in which no part ran gives none, and says why,
  // with what it printed while it prepared.
  function deliver(batch) {
    if (batch.abandoned) {
      RUN.batches.delete(batch.id);
      refreshBatch(batch);
      return;
    }
    const made = [];
    batch.failed = [];
    const failure = (r, words) => batch.failed.push({ words: `${onLabel(r.on)}: ${words}`, printed: r.view && r.view.outcome === "failed" ? R.printable(r.view.prepareText || "") : "" });
    for (const r of batch.runs) {
      const v = r.view;
      if (r.state !== "ended") {
        failure(r, phaseOf(r)[1]);
        continue;
      }
      if (v.outcome === "failed" || !v.parts.some((p) => p.ran)) {
        failure(r, v.error || "stopped before any part ran");
        continue;
      }
      try {
        made.push(v.parts.map((p) => R.writeOutput(printableHeader(p.header), R.printable(p.text))));
      } catch (err) {
        failure(r, err.message);
        continue;
      }
      if (v.error) failure(r, v.error);
    }
    const perPart = batch.codes.map((_, n) => made.map((outputs) => outputs[n]));
    if (batch.goes === "text") {
      if (made.length) writeIntoText(batch, perPart);
      if (!batch.failed.length && !batch.note) RUN.batches.delete(batch.id);
    } else if (made.length) {
      batch.written = perPart;
      batch.result = perPart.map((list) => list.map(R.readWritten));
    }
    refreshBatch(batch);
  }

  // The blocks of a text that are the parts that ran: those of its name, or the block alone at the place the run was
  // started from, while their code is what was sent; else null.
  function partsIn(batch, text) {
    const blocks = R.readRunBlocks(text);
    const parts = batch.name ? blocks.filter((b) => b.kind === batch.kind && b.name === batch.name) : [blocks[batch.index]].filter((b) => b && b.kind === batch.kind && !b.name);
    return parts.length === batch.codes.length && parts.every((b, n) => b.code === batch.codes[n]) ? parts : null;
  }

  function writeIntoText(batch, perPart) {
    const at = textAt(batch.textKey);
    if (!at) {
      batch.note = "The text the block stood in was closed, so its outputs were not written.";
      return;
    }
    const parts = partsIn(batch, at.text);
    if (!parts) {
      batch.note = "The code changed while it ran, so its outputs were not written into the text.";
      return;
    }
    setText(batch.textKey, R.putOutputs(at.text, parts.map((b, n) => ({ index: b.index, outputs: perPart[n] }))));
  }

  // A text being written takes the new text where it is shown, with the caret and the scroll where they were.
  function setText(textKey, text) {
    const k = JSON.parse(textKey);
    const field = k[0] === "comp" ? `textarea[data-key="${cssEsc(k[1])}"]` : k[0] === "note-edit" ? "[data-rl=note-text]" : "[data-rl=summary-text]";
    const ta = document.querySelector(field);
    const caret = ta && document.activeElement === ta ? [ta.selectionStart, ta.selectionEnd] : null;
    const scroll = ta ? ta.scrollTop : 0;
    const old = ta ? ta.value : "";
    let same = 0;
    while (same < old.length && same < text.length && old[same] === text[same]) same += 1;
    const moved = (at) => (at <= same ? at : at + text.length - old.length);
    if (k[0] === "comp") {
      const c = S.comp.get(k[1]);
      if (!c) return;
      c.text = text;
      if (c.kind === "file" || c.kind === "desc") {
        if (ta) {
          ta.value = text;
          syncEditor(ta, c);
        }
      } else replaceComposer(c.key);
    } else if (k[0] === "note-edit" && S.noteEdit) {
      S.noteEdit.text = text;
      if (ta) ta.value = text;
      syncNoteEditor();
    } else if (k[0] === "tdialog" && S.tdialog) {
      S.tdialog.text = text;
      if (ta) ta.value = text;
      syncTaskDialog();
    }
    const now = document.querySelector(field);
    if (!now) return;
    now.scrollTop = scroll;
    if (caret) {
      now.focus({ preventScroll: true });
      now.setSelectionRange(moved(caret[0]), moved(caret[1]));
    }
    if (k[0] === "comp" && S.comp.get(k[1])) syncSubmit(now, S.comp.get(k[1]));
  }

  // Rule 78: a reply with the block, all its parts, and the outputs of this reader's run, as runnable blocks again,
  // so that it stands on its own.
  function replyText(batch) {
    const said = andList(batch.result[0].map(outputWords));
    const intro = batch.own ? `Ran my block again on ${said}:` : `Ran ${batch.author}'s block on ${said}:`;
    const parts = batch.codes.map((code, n) => [R.runBlockText(batch.kind, batch.name, code), ...batch.written[n]].join("\n"));
    return `${intro}\n\n${parts.join("\n")}`;
  }

  // A reply is posted once, however often its button is pressed while it goes.
  function postReply(batch) {
    if (batch.posting) return;
    batch.posting = true;
    refreshBatch(batch);
    const mode = modeNow();
    const body = replyText(batch);
    write(
      () => act({ kind: "reply", thread: batch.reply, body }, mode),
      () => {
        RUN.batches.delete(batch.id);
        toast(mode === "scratch" ? "Added as a draft reply with the block and your outputs; Post all posts it." : "Posted as a reply with the block and your outputs.");
      },
    ).finally(() => {
      batch.posting = false;
      if (RUN.batches.get(batch.id) === batch) refreshBatch(batch);
    });
  }

  // Rule 78 and rule 22: the outputs kept as an edit of the file, made as the file editor makes one, from the text
  // the editor would open on, with the outputs after the block in it.
  function keepAsEdit(batch) {
    const path = batch.path;
    const key = `file:${path}`;
    if (S.comp.has(key)) {
      toast(`An edit of ${path} is open in the editor: save or cancel it first, then keep the outputs.`);
      return;
    }
    if (fileMark(path).taken) {
      toast(takenNote(path));
      return;
    }
    const from = editStart(path);
    const parts = from.text == null ? null : partsIn(batch, from.text);
    if (!parts) {
      toast(`The block is not the same in your edit of ${path}, so the outputs have no place there.`);
      return;
    }
    const text = R.putOutputs(from.text, parts.map((b, n) => ({ index: b.index, outputs: batch.written[n] })));
    S.comp.set(key, { key, kind: "file", path, commit: from.commit, text, base: from.text, by: branchOwns(), draft: from.draft, replaces: from.replaces });
    RUN.batches.delete(batch.id);
    refreshBatch(batch);
    saveEditor(key);
  }

  function openPicker(textKey, index) {
    RUN.pick = { textKey, index, typed: "", error: null };
    openRunDialog("run-pick");
    const drawn = () => {
      if (S.modal === "run-pick" && RUN.pick && RUN.pick.textKey === textKey) renderModal();
      const s = scriptAt(textKey, index);
      if (s) refreshScript(textKey, s.kind, s.name, s.block.index);
    };
    loadRuntimes().then(drawn);
    listRuns().then(drawn);
  }

  function pickedScript() {
    return RUN.pick ? scriptAt(RUN.pick.textKey, RUN.pick.index) : null;
  }

  // The configurations a picker shows checked, which a click changes for the script as a whole.
  function choose(on, checked) {
    const s = pickedScript();
    if (!s) return;
    const now = chosenFor(s.id, s.kind, s.block.outputs).filter((c) => onKey(c) !== onKey(on));
    RUN.choices.set(s.id, inOrder(s.kind, checked ? [...now, on] : now));
    renderModal();
    refreshScript(s.textKey, s.kind, s.name, s.block.index);
  }

  function addTyped() {
    const p = RUN.pick;
    const s = pickedScript();
    if (!p || !s || !RUN.runtimes) return;
    const version = p.typed.trim().replace(/^v/, "");
    const rt = RUN.runtimes;
    p.error = null;
    if (!VERSION_FORM.test(version)) p.error = "A DuckDB version is three numbers, as 1.5.3.";
    else if (rt.sql.installed.some((x) => x.version === version)) {
      p.typed = "";
      choose({ source: "installed", version }, true);
      return;
    } else if (!rt.uv) p.error = `DuckDB ${version} is not installed, and uv, which would fetch it, is not on the server's path.`;
    else {
      RUN.typed.add(version);
      p.typed = "";
      choose({ source: "release", version }, true);
      return;
    }
    renderModal();
  }

  // A path under the server's home folder, which runtimes gives, shows as ~/...
  function shownPath(path) {
    const home = ((RUN.runtimes && RUN.runtimes.home) || "").replace(/\/+$/, "");
    return home && path && path.startsWith(`${home}/`) ? `~${path.slice(home.length)}` : path;
  }

  // Without a scope nothing holds a run's memory but DuckDB's own setting, so the page does not name the server's.
  const limitsWords = (l) => (l.scope ? `A run here has ${l.seconds} s and ${l.memory} of memory, preparing aside.` : `A run here has ${l.seconds} s, preparing aside. No scope holds its memory here, so DuckDB's own memory setting is its limit, not ${l.memory}.`);

  function pickerHtml() {
    const s = pickedScript();
    const frame = (title, body, foot) => `<div class="modal-back" data-act="modal-bg"><div class="modal rl-picker" role="dialog" aria-modal="true" aria-label="${esc(title)}" data-rl="run-picker"><header class="modal-head"><h2>${esc(title)}</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${body}</div><footer class="modal-foot">${foot}</footer></div></div>`;
    const close = '<button type="button" class="btn" data-act="modal-close" data-rl="pick-cancel">Cancel</button>';
    const look = '<button type="button" class="btn" data-act="run-look" data-rl="run-look" title="Ask the server again what the block can run on">Look again</button>';
    if (!s) return frame("Run on", '<p class="muted">The block is no longer where it was.</p>', close);
    const rt = RUN.runtimes;
    const title = s.name ? `${s.name} runs on` : "Run on";
    if (!rt) {
      const body = RUN.error ? `<p class="notice fail" data-rl="run-off">The page could not ask the server what the block can run on: ${esc(RUN.error)}</p>` : '<p class="muted" data-rl="run-looking">Asking the server what the block can run on.</p>';
      return frame(title, body, `<span class="grow"></span>${look}${close}`);
    }
    const chosen = chosenFor(s.id, s.kind, s.block.outputs);
    const on = (c) => chosen.some((x) => onKey(x) === onKey(c));
    const box = (c, label, sub, state, more) => `<label class="rl-pick-row"><input type="checkbox" data-rl="run-choice" data-on="${esc(onKey(c))}"${on(c) ? " checked" : ""}><span class="rl-pick-name">${esc(label)}</span><span class="rl-pick-sub">${sub}</span><span class="rl-pick-state">${state}</span>${more || ""}</label>`;
    const section = (hook, head, note, body) => `<section class="rl-pick-sec" data-rl="${hook}"><h3>${head}${note ? ` <span class="muted">${note}</span>` : ""}</h3>${body}</section>`;
    const code = (path) => `<code>${esc(shownPath(path))}</code>`;
    const why = nothingFor(s.kind);
    let body;
    if (rt.off) body = `<p class="notice fail" data-rl="run-off">${esc(rt.off)}</p>`;
    else if (s.kind === "sql") {
      const installed = rt.sql.installed.map((p) => box({ source: "installed", version: p.version }, `DuckDB ${p.version}`, code(p.path), "ready")).join("");
      const builds = rt.sql.builds.map((b) => box({ source: "build", build: b.build }, `build/${b.build}`, code(b.path), "ready")).join("");
      const noBuild = rt.worktree == null ? "The branch is checked out in no worktree, so nothing of it is built." : `No DuckDB program is built in <code>build/</code> of ${code(rt.worktree)}, as <code>build/release/duckdb</code>.`;
      const chips = releasesOffered().map((v) => `<label class="rl-pick-chip"><input type="checkbox" data-rl="run-choice" data-on="${esc(onKey({ source: "release", version: v }))}"${on({ source: "release", version: v }) ? " checked" : ""}>${esc(v)}</label>`).join("");
      const typed = `<div class="rl-pick-typed"><span>Another version</span><input type="text" class="base-input" data-rl="run-version" placeholder="for example 1.5.3" autocomplete="off" spellcheck="false" value="${esc(RUN.pick.typed)}"><button type="button" class="btn sm" data-act="run-version-add" data-rl="run-version-add">Add</button></div>${RUN.pick.error ? `<p class="notice fail" data-rl="run-version-error">${esc(RUN.pick.error)}</p>` : ""}`;
      const releases = rt.uv ? `<div class="rl-pick-chips">${chips}</div>${typed}` : `<p class="muted">uv is not on the server's path; with it, any release from 1.5.0 on would run here, fetched the first time.</p>${rt.sql.installed.length ? typed : ""}`;
      body =
        section("pick-installed", "On this machine", "run at once", installed || '<p class="muted">No DuckDB program is installed as <code>~/.duckdb/cli/VERSION/duckdb</code>.</p>') +
        section("pick-builds", "This branch", builds ? "run at once" : "", builds || `<p class="muted">${noBuild}</p>`) +
        section("pick-releases", "Released", rt.uv ? "fetched with uv the first time" : "", releases);
    } else {
      const venv = rt.python.venv;
      const sub = venv ? `Python ${esc(venv.python || "of unknown version")}${venv.duckdb ? `, duckdb ${esc(venv.duckdb)}` : ", no duckdb"}${venv.editable ? ", an editable install: its first import after a change of the branch builds it, before the script runs" : ""}` : "";
      const noVenv = rt.worktree == null ? "The branch is checked out in no worktree, so it has no .venv." : `The worktree ${code(rt.worktree)} has no .venv.`;
      const change = (x) => `<button type="button" class="btn xs" data-act="spec-change" data-rl="spec-change" data-spec="${esc(x.id)}">Change</button>`;
      const what = (x) => `Python ${esc(x.python)} · ${esc(x.requirements.join(", "))}`;
      const off = (x) => `<div class="rl-pick-row rl-pick-off" data-rl="spec-unrunnable"><span></span><span class="rl-pick-name">${esc(x.name)}</span><span class="rl-pick-sub">${what(x)}</span><span class="rl-pick-state">needs uv, which is not on the server's path</span>${change(x)}</div>`;
      const specs = S.rv.specs.map((x) => (rt.uv ? box({ source: "spec", spec: x.id }, x.name, what(x), "fetched the first time", change(x)) : off(x))).join("");
      const make = `<button type="button" class="link" data-act="spec-new" data-rl="spec-new">${I.plus}New run specification from this block</button>`;
      body =
        section("pick-venv", "This branch", venv ? (venv.editable ? "may build first" : "runs at once") : "", venv ? box({ source: "venv" }, "The branch's .venv", sub, venv.editable ? "may build first" : "ready") : `<p class="muted">${noVenv}</p>`) +
        section("pick-specs", "Run specifications of this review", "kept in the review for everyone in it", rt.uv ? `${specs}${make}` : `${specs}<p class="muted">A run specification runs through uv, which is not on the server's path.</p>`);
    }
    if (why && !rt.off) body += whatToInstall(s.kind, why);
    const limits = RUN.limits ? `<p class="muted rl-pick-limits" data-rl="run-limits">${esc(limitsWords(RUN.limits))}</p>` : "";
    const foot = `<span class="cmp-hint">Check two or more to compare their outputs.</span><span class="grow"></span>${look}${close}<button type="button" class="btn primary" data-act="run-start" data-rl="run-start"${chosen.length ? "" : " disabled"}>${I.play}${esc(runLabel(chosen))}</button>`;
    return frame(title, body + limits, foot);
  }

  function whatToInstall(kind, why) {
    const command = (text) => `<pre class="rl-install"><code>${esc(text)}</code></pre>`;
    const sql = `<p>To run SQL, install uv, which fetches DuckDB releases, or DuckDB's command line program, which then runs at once:</p>${command(UV_INSTALL)}${command(DUCKDB_INSTALL)}<p class="muted">The page finds uv on the server's path and a program in <code>~/.duckdb/cli/VERSION/duckdb</code> once they are there: Look again asks the server.</p>`;
    const python = `<p>To run Python, install uv, and make a run specification here, or check the branch out in a worktree with a .venv:</p>${command(UV_INSTALL)}<p class="muted">The page finds uv on the server's path once it is there: Look again asks the server.</p>`;
    return `<div class="notice rl-nothing" data-rl="run-nothing"><p><b>${esc(why)}.</b></p>${kind === "sql" ? sql : python}</div>`;
  }

  // Rule 73: a run specification made from a block: the newest Python uv has, duckdb pinned to the newest release,
  // and the packages the block imports.
  function openSpec(spec) {
    const s = pickedScript();
    const rt = RUN.runtimes;
    if (spec) RUN.spec = { id: spec.id, name: spec.name, python: spec.python, requirements: spec.requirements.join("\n"), error: null, sending: false };
    else {
      const pythons = Array.from(new Set((rt ? rt.python.pythons : []).map((p) => p.version.split(".").slice(0, 2).join(".")))).sort((a, b) => versionOrder(`${b}.0`, `${a}.0`));
      const newest = rt ? rt.sql.releases[rt.sql.releases.length - 1] : null;
      const imported = s ? Array.from(new Set(s.parts.flatMap((p) => R.imports(p.code)))) : [];
      const others = imported.filter((name) => name !== "duckdb");
      const requirements = [newest ? `duckdb==${newest}` : "duckdb", ...others];
      const name = [newest ? `duckdb ${newest}` : "duckdb", others.length ? `with ${others.join(", ")}` : ""].filter(Boolean).join(" ");
      RUN.spec = { id: null, name, python: pythons[0] || "", requirements: requirements.join("\n"), imported, error: null, sending: false };
    }
    openRunDialog("run-spec");
    const name = document.querySelector("[data-rl=spec-name]");
    if (name) name.focus();
  }

  function specHtml() {
    const d = RUN.spec;
    const rt = RUN.runtimes;
    const pythons = Array.from(new Set((rt ? rt.python.pythons : []).map((p) => p.version.split(".").slice(0, 2).join("."))));
    const held = d.sending ? " disabled" : "";
    const from = d.imported ? `<p class="muted" data-rl="spec-from">${d.imported.length ? `From the block's imports: ${esc(d.imported.join(", "))}.` : "The block imports no package."} A package without a version gets the newest release on each machine; every output says which version it got.</p>` : "";
    const body = `<p class="muted">A Python version and the packages to install with it, kept in the review so that everyone in it can run on it. An output does not name it: it says what it ran on.</p><div class="fld">Name <span class="muted">how it is listed where one runs</span></div><input type="text" class="base-input" data-rl="spec-name" value="${esc(d.name)}" autocomplete="off"${held}><div class="fld">Python <span class="muted">${pythons.length ? `${esc(andList(pythons))} ${pythons.length === 1 ? "is" : "are"} on this machine; uv fetches any other` : "uv fetches the version named"}</span></div><input type="text" class="base-input" data-rl="spec-python" value="${esc(d.python)}" placeholder="for example 3.13" list="rl-pythons" autocomplete="off"${held}><datalist id="rl-pythons">${pythons.map((v) => `<option value="${esc(v)}"></option>`).join("")}</datalist><div class="fld">Packages, one per line, as for pip</div><textarea class="cmp-text mono rl-spec-text" data-rl="spec-requirements" rows="5" spellcheck="false"${held}>${esc(d.requirements)}</textarea>${from}${d.error ? `<p class="notice fail" data-rl="spec-error">${esc(d.error)}</p>` : ""}`;
    const remove = d.id ? `<button type="button" class="btn danger" data-act="spec-remove" data-rl="spec-remove"${held}>Remove</button>` : "";
    const foot = `${remove}<span class="grow"></span><button type="button" class="btn" data-act="spec-back" data-rl="spec-cancel">Cancel</button><button type="button" class="btn" data-act="spec-save" data-rl="spec-save"${held}>Save</button><button type="button" class="btn primary" data-act="spec-save-run" data-rl="spec-save-run"${held}>${I.play}Save and run</button>`;
    const title = d.id ? "Change the run specification" : "New run specification";
    return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="${title}" data-rl="spec-dialog"><header class="modal-head"><h2>${title}</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${body}</div><footer class="modal-foot">${foot}</footer></div></div>`;
  }

  // A specification is written at once in both comment modes, as a note is; the picker then has it checked.
  function saveSpec(remove, thenRun) {
    const d = RUN.spec;
    if (!d || d.sending) return;
    d.sending = true;
    d.error = null;
    renderModal();
    const fields = { name: d.name, python: d.python.trim(), requirements: d.requirements.split("\n").map((r) => r.trim()).filter(Boolean) };
    queued(async () => {
      let made;
      try {
        if (remove) await send("DELETE", `/specs/${encodeURIComponent(d.id)}`);
        else made = d.id ? await send("PUT", `/specs/${encodeURIComponent(d.id)}`, fields) : await send("POST", "/specs", fields);
      } catch (err) {
        d.sending = false;
        d.error = err.message;
        if (RUN.spec === d && S.modal === "run-spec") renderModal();
        else toast(err.message);
        return;
      }
      try {
        await reload();
      } catch (err) {
        S.stale = true;
      }
      const s = pickedScript();
      const id = d.id || (made && made.spec);
      if (s && id) {
        const now = chosenFor(s.id, s.kind, s.block.outputs).filter((c) => !(c.source === "spec" && c.spec === id));
        RUN.choices.set(s.id, remove ? now : [...now, { source: "spec", spec: id }]);
      }
      RUN.spec = null;
      if (thenRun) closeRunDialog();
      else S.modal = "run-pick";
      rerender();
      toast(remove ? "The run specification is removed for everyone in the review." : "The run specification is saved in the review, for everyone in it.");
      if (thenRun && s) confirmRun(s, chosenFor(s.id, s.kind, s.block.outputs));
    });
  }

  function trustHtml() {
    const a = RUN.ask;
    const body = `<p class="rl-trust">This block is from ${esc(a.where)}, written by <b>${esc(a.author)}</b>. It runs on this machine as you, with your own permissions: it can read and change any of your files, start programs and reach the network. It runs in a folder made for the run, which is removed afterwards.</p><pre class="rl-trust-code" data-rl="trust-code">${esc(a.code)}</pre><p class="muted">The page asks once for code by ${esc(a.author)} in this review, and keeps your answer in this browser.</p>`;
    const foot = `<span class="grow"></span><button type="button" class="btn" data-act="modal-close" data-rl="trust-cancel">Cancel</button><button type="button" class="btn primary" data-act="trust-run" data-rl="trust-run">${I.play}Run it</button>`;
    return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Run code you did not write" data-rl="trust-dialog"><header class="modal-head"><h2>Run code you did not write?</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${body}</div><footer class="modal-foot">${foot}</footer></div></div>`;
  }

  // Rule 79: the first run in a browser asks for the key, and a refused key asks again.
  function askKey(error) {
    RUN.waitingKey = true;
    if (error) {
      store(KEY_ITEM, null);
      RUN.key = null;
    }
    RUN.keyAsk = { error, typed: RUN.keyAsk ? RUN.keyAsk.typed : "", wrong: null };
    if (S.modal === "run-key") renderModal();
    else openRunDialog("run-key");
    const field = document.querySelector("[data-rl=key-input]");
    if (field) field.focus();
  }

  function keyHtml() {
    const k = RUN.keyAsk;
    const refused = k.error ? '<p class="notice fail" data-rl="key-error">The server refused this key. Run redline key in a terminal on the machine the server runs on, and paste what it prints.</p>' : "";
    const wrong = k.wrong ? `<p class="notice fail" data-rl="key-wrong">${esc(k.wrong)}</p>` : "";
    const body = `<p>Running code on this machine takes the key of this server, so that no other account or program can make it run code as you. Run <code>redline key</code> in a terminal on the machine the server runs on, and paste what it prints here. The page keeps it in this browser and sends it with each request about a run.</p>${refused}<input type="text" class="base-input mono" data-rl="key-input" placeholder="64 hexadecimal digits" autocomplete="off" spellcheck="false" value="${esc(k.typed)}">${wrong}`;
    const foot = `<span class="grow"></span><button type="button" class="btn" data-act="modal-close" data-rl="key-cancel">Cancel</button><button type="button" class="btn primary" data-act="key-save" data-rl="key-save">Save the key and run</button>`;
    return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="The key for running code" data-rl="key-dialog"><header class="modal-head"><h2>The key for running code</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${body}</div><footer class="modal-foot">${foot}</footer></div></div>`;
  }

  // The server's key is in small letters, so the page sends it so, however it was typed.
  function saveKey() {
    const k = RUN.keyAsk;
    if (!k) return;
    const key = k.typed.trim().toLowerCase();
    if (!KEY_FORM.test(key)) {
      k.wrong = "A key is the 64 hexadecimal digits that redline key prints.";
      renderModal();
      return;
    }
    RUN.key = key;
    store(KEY_ITEM, key);
    RUN.keyAsk = null;
    RUN.waitingKey = false;
    if (S.modal === "run-key") closeRunDialog();
    const again = Array.from(RUN.cancelLater);
    RUN.cancelLater.clear();
    again.forEach(cancelOther);
    pump();
    listRuns();
  }

  // Without the key nothing queued starts, and a run already going can no longer be read.
  function giveUpKey() {
    RUN.keyAsk = null;
    RUN.waitingKey = false;
    RUN.cancelLater.clear();
    const touched = new Set();
    for (const [batch, r] of RUN.queue.splice(0)) {
      if (r.state !== "queued" && r.state !== "waiting") continue;
      r.state = "unstarted";
      r.error = "no key was given";
      touched.add(batch);
    }
    for (const batch of RUN.batches.values()) {
      for (const r of batch.runs) {
        if (r.state !== "going") continue;
        r.state = "lost";
        r.error = "The page cannot read the run without the key; the server ends it as it would";
        RUN.going -= 1;
        touched.add(batch);
      }
    }
    for (const batch of touched) settle(batch);
  }

  // The runs of this review that go on the server and that this page did not start, as from another tab or before a
  // reload, show above the review with Cancel; a run that waits for a place starts when the server has one. Without
  // the key the page asks nothing of them.
  function listRuns() {
    if (!storedKey() || !S.rv || RUN.waitingKey) return Promise.resolve();
    if (RUN.listing) return RUN.listing;
    RUN.listing = runRequest("GET", `${apiUrl(S.repo, S.number)}/runs`)
      .then(noteListed, listingRefused)
      .finally(() => {
        RUN.listing = null;
      });
    return RUN.listing;
  }

  function noteListed(got) {
    RUN.limits = got.limits || RUN.limits;
    const starting = Array.from(RUN.batches.values()).some((b) => b.runs.some((r) => r.state === "starting"));
    if (!starting) {
      const mine = new Set(Array.from(RUN.batches.values()).flatMap((b) => b.runs.map((r) => r.rid)).filter(Boolean));
      const others = got.runs.filter((run) => !mine.has(run.id));
      for (const id of Array.from(RUN.stopping)) if (!others.some((run) => run.id === id)) RUN.stopping.delete(id);
      if (JSON.stringify(others) !== JSON.stringify(RUN.others)) {
        RUN.others = others;
        renderChrome();
      }
    }
    if (RUN.slotWait && got.going < got.most) {
      RUN.slotWait = false;
      pump();
    }
    listSoon();
  }

  // While runs of others show or one of the page's waits for a place, the list is asked for every second.
  function listSoon() {
    if (RUN.slotWait && !waitingForPlace()) RUN.slotWait = false;
    const wanted = RUN.others.length > 0 || RUN.slotWait;
    if (wanted && !RUN.listTimer) RUN.listTimer = setInterval(listRuns, 1000);
    if (!wanted && RUN.listTimer) {
      clearInterval(RUN.listTimer);
      RUN.listTimer = 0;
    }
  }

  function othersHtml() {
    if (!RUN.others.length) return "";
    const rows = RUN.others.map((o) => {
      const stopping = RUN.stopping.has(o.id);
      const phase = stopping ? "Stopping" : o.phase === "preparing" ? "Preparing" : "Running";
      return `<div class="rl-other" data-rl="other-run" data-run="${esc(o.id)}"><span class="rl-chip">${esc(onLabel(o.on))}</span><span>${o.kind === "sql" ? "SQL" : "Python"}${o.file ? ` <code>${esc(o.file)}</code>` : " block"}</span><span class="muted" data-rl="other-phase">${phase}</span><span class="grow"></span><button type="button" class="btn xs" data-act="other-cancel" data-rl="other-cancel" data-run="${esc(o.id)}"${stopping ? " disabled" : ""}>${stopping ? "Stopping" : "Cancel"}</button></div>`;
    });
    return `<div class="rl-others" data-rl="other-runs"><p class="rl-others-p">Runs of this review not started by this page, as from another tab or before a reload: what they print is not written here.</p>${rows.join("")}</div>`;
  }

  async function cancelOther(id) {
    RUN.stopping.add(id);
    renderChrome();
    try {
      await runRequest("DELETE", `/api/runs/${encodeURIComponent(id)}`);
    } catch (err) {
      RUN.stopping.delete(id);
      if (err.status === 403) {
        RUN.cancelLater.add(id);
        askKey(err.message);
      } else toast(`The run was not stopped: ${err.message}`);
      renderChrome();
    }
    listRuns();
  }

  // Run says what it runs on once the page knows what the server offers, which it asks for when the review opens.
  function refreshAllGo() {
    const texts = new Map();
    for (const el of document.querySelectorAll("[data-rl=runnable][data-text-key]")) {
      const key = el.dataset.textKey;
      if (!texts.has(key)) {
        const at = textAt(key);
        texts.set(key, at ? R.readRunBlocks(at.text) : []);
      }
      const run = texts.get(key)[Number(el.dataset.index)];
      if (run && run.kind === el.dataset.kind) refreshBlock(el, Object.assign(run, { textKey: key }));
    }
  }

  function insertBlock(key, kind) {
    const c = S.comp.get(key);
    if (!c) return;
    const ta = c.tab === "write" ? document.querySelector(`textarea[data-key="${cssEsc(key)}"]`) : null;
    const [from, to] = ta ? [ta.selectionStart, ta.selectionEnd] : [c.text.length, c.text.length];
    const before = c.text.slice(0, from);
    const after = c.text.slice(to);
    const lead = !before || before.endsWith("\n\n") ? "" : before.endsWith("\n") ? "\n" : "\n\n";
    const open = "`".repeat(3) + `${kind} run\n`;
    c.text = `${before}${lead}${open}\n${"`".repeat(3)}\n${after && !after.startsWith("\n") ? "\n" : ""}${after}`;
    c.tab = "write";
    replaceComposer(key);
    const caret = before.length + lead.length + open.length;
    focusComposer(key, { start: caret, end: caret });
    const now = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
    if (now) syncSubmit(now, c);
  }

  // The text a field holds, by the key its blocks render under.
  function fieldTextKey(el) {
    if (el.matches("textarea[data-key]") && S.comp.has(el.dataset.key)) return JSON.stringify(["comp", el.dataset.key]);
    if (el.matches("[data-rl=note-text]") && S.noteEdit) return JSON.stringify(["note-edit"]);
    if (el.matches("[data-rl=summary-text]") && S.tdialog) return JSON.stringify(["tdialog"]);
    return null;
  }

  // Rule 70: a part is found by the text it was rendered from, since a block of the same name in another comment is
  // a script of its own.
  function showPart(el) {
    const from = el.closest("[data-rl=runnable]");
    const to = Array.from(document.querySelectorAll("[data-rl=runnable]")).find((b) => b.dataset.text === from.dataset.text && b.dataset.script === from.dataset.script && b.dataset.part === el.dataset.to);
    if (!to) return;
    if (to.closest(".col, .ov")) reveal(to);
    else {
      to.scrollIntoView({ block: "start" });
      flash(to);
    }
  }

  function gotoDraft(id) {
    const d = draftById(id);
    if (d && d.anchor) showIn(d.anchor.path, () => document.querySelector(`[data-rl=draft][data-draft="${cssEsc(id)}"]`));
  }

  // Brings the tab that shows the file, or the description for null, and the element find gives into view.
  function showIn(path, find) {
    if (path == null) {
      if (S.tab !== "overview") switchTab("overview");
      else renderOverview();
    } else {
      if (S.tab !== "files") switchTab("files");
      S.fileClosed.delete(path);
      if (fileIndex(path) >= 0) fillCard(fileIndex(path));
      else renderFiles();
    }
    const el = find();
    if (el) reveal(el);
  }

  // Headings in comments placed among a document's blocks have ids of their own, which a link to the document skips.
  function showHeading(root, anchor) {
    const heading = root && anchor && Array.from(root.querySelectorAll("[id]")).find((el) => el.id === `user-content-${anchor}` && el.closest(".rl-md, .prose") === root);
    if (!heading) return;
    if (heading.closest(".modal")) heading.scrollIntoView({ block: "start" });
    else reveal(heading);
  }

  // A link to a heading of a changed Markdown file shows the file rendered, since its diff has no headings.
  function openPath(path, anchor) {
    if (S.tab === "tasks" && (T.isTask(path) || T.isEpic(path)) && showTaskFile(path)) return;
    const f = fileOf(path);
    if (!f) return openBlob(path, anchor);
    S.modal = null;
    renderModal();
    if (anchor && isMd(f) && viewOf(f) === "diff") {
      S.view.set(path, "rendered");
      if (S.tab === "files") fillCard(fileIndex(path));
    }
    gotoFile(path);
    showHeading(document.querySelector(`#card-${fileIndex(path)} .ren-inner > .rl-md`), anchor);
  }

  async function openBlob(path, anchor) {
    const blob = { path, data: null, error: null };
    S.blob = blob;
    S.modal = "blob";
    renderModal();
    try {
      blob.data = await getJson(`${apiUrl(S.repo, S.number)}/blob?path=${encodeURIComponent(path)}`);
    } catch (err) {
      blob.error = err.message;
    }
    if (S.blob !== blob || S.modal !== "blob") return;
    renderModal();
    showHeading(document.querySelector("#overlay .modal-body > .rl-md"), anchor);
  }

  // A badge shows, of the threads it stands for, the one that comes first in the split's source, opened, below the
  // first of the lines it is on.
  function showFromBadge(el) {
    const card = el.closest("[data-rl=file]");
    const source = () => card.querySelector("[data-rl=split-source]");
    let item = source() && source().querySelector(el.dataset.items);
    if (!item) return;
    const t = item.dataset.thread ? threadById(item.dataset.thread) : null;
    if (t && item.classList.contains("collapsed")) {
      S.threadOpen.set(t.id, true);
      fillCard(fileIndex(card.dataset.path));
      item = source().querySelector(`[data-rl=thread][data-thread="${t.id}"]`);
    }
    const on = t || draftById(item.dataset.draft);
    const at = on && on.anchor.side === "new" && on.place;
    reveal(item, at && source().querySelector(`[data-new="${at.startLine}"]`));
  }

  function toggle(set, key) {
    if (set.has(key)) set.delete(key);
    else set.add(key);
  }

  function setFile(key, el) {
    S[key].set(el.dataset.path, el.dataset.val);
    fillCard(fileIndex(el.dataset.path));
  }

  async function removeRepo(name) {
    if (S.removal) return;
    S.removal = { name, after: Infinity };
    S.actionNotice = null;
    renderLists();
    try {
      await getJson(`/api/repos/${encodeURIComponent(name)}`, { method: "DELETE", headers: { "X-Redline": "1" } });
    } catch (err) {
      S.removal = null;
      S.actionNotice = `Could not remove ${name}: ${err.message}`;
      renderLists();
      return;
    }
    S.removal.after = readsStarted;
    loadListing(true, true).catch(() => {});
  }

  // A version answer and a loaded review compare by these fields alone, so that the page knows what it shows even when
  // the review moved between the two reads.
  const shownOf = (v, drafts) => JSON.stringify([v.id, v.version, v.head, v.mergeBase, drafts]);

  // The opening, the pair seen before the visit and the review shown change together, and only from a review read
  // with the pair kept under its own opening, so that a review replaced at the address inherits nothing.
  async function reload() {
    const base = apiUrl(S.repo, S.number);
    const seen = await getJson(`${base}/version`);
    const read = async (opening) => {
      const before = opening === S.opening ? S.seenBefore : readSeen(opening);
      const query = seenQuery(before);
      return { opening, before, rv: await getJson(query ? `${base}?${query}` : base) };
    };
    let got = await read(seen.id);
    if (got.rv.id !== got.opening) got = await read(got.rv.id);
    if (got.rv.id !== got.opening) throw new Error("the review changed while it was read");
    const { opening, before, rv } = got;
    const replaced = !!S.rv && opening !== S.opening;
    const shown = replaced ? null : S.rv;
    const at = `mergeBase=${rv.mergeBase}&head=${rv.head}`;
    const load = (f) => getJson(`${base}/file?path=${encodeURIComponent(f.path)}&${at}`).catch((err) => Object.assign({}, f, { error: err.message, hunks: [] }));
    let files = S.files;
    if (!shown || rv.head !== shown.head || rv.mergeBase !== shown.mergeBase) files = await Promise.all(rv.files.map(load));
    else if (files.some((f) => f.error)) files = await Promise.all(files.map((f) => (f.error ? load(f) : f)));
    let tasks = S.tasks;
    if (!shown || !tasks || tasks.error || rv.head !== shown.head) {
      tasks = await getJson(`${base}/tasks`).then(
        (got) => ({ head: got.head, files: new Map(got.files.map((f) => [f.path, f.text])), error: got.head === rv.head ? null : "the branch moved while they were read" }),
        (err) => ({ head: rv.head, files: new Map(), error: err.message }),
      );
    }
    const asked = await placeComposers(rv);
    // A read waits for a drag over line numbers to end, so that the drag takes the lines the reader sees.
    while (taking) {
      await taking.ended;
      await placeComposers(rv, asked);
    }
    S.files = files;
    S.tasks = tasks;
    S.opening = opening;
    S.seenBefore = before;
    S.rv = rv;
    S.seen = shownOf(rv, rv.draftsDigest);
    // A composer whose place request failed has the next poll read again, as a file that could not be read does.
    S.stale = S.files.some((f) => f.error) || !!S.tasks.error || composersOf("comment", (c) => !knows(c, rv)).length > 0;
    followLines();
    forgetOtherReads();
    reconcile();
    placeTheRest(asked);
    if (!shown) S.visitShas = new Set(rv.commits.map((c) => c.sha));
    if (replaced) hidePush();
    const listed = (v) => v.commits.map((c) => c.sha).join(" ");
    if (shown && (rv.head !== shown.head || listed(rv) !== listed(shown))) showPush(rv.head === shown.head);
  }

  // An editor whose draft went (posted or dropped, here or in another tab) keeps the text it holds: an editor of a
  // whole text then saves it as a new action, and an editor of a drafted message turns into a composer of a new one,
  // a composer of its own beside any composer already open in the same place.
  function reconcile() {
    for (const [key, c] of Array.from(S.comp)) {
      if (!c.draft) continue;
      if (draftById(c.draft)) {
        if (c.kind === "draft") Object.assign(c, readable(draftById(c.draft)) ? seen(draftById(c.draft)) : { origin: draftById(c.draft) });
        continue;
      }
      const d = c.origin;
      if (c.kind !== "draft" && c.text !== c.base) c.draft = null;
      else if (c.kind !== "draft" || !d || c.text === d.body) {
        closeText(JSON.stringify(["comp", key]));
        S.comp.delete(key);
        if (S.modal === key) S.modal = null;
      }
      else {
        closeText(JSON.stringify(["comp", key]));
        S.comp.delete(key);
        const kept = `kept:${d.id}`;
        const fresh = { key: kept, text: c.text, tab: "write" };
        if (d.kind === "thread") S.comp.set(kept, Object.assign(fresh, { kind: "comment" }, anchorNow(c)));
        else S.comp.set(kept, Object.assign(fresh, { kind: d.thread === CONVERSATION ? "conv" : "reply", thread: d.thread, anchor: c.anchor, lines: c.lines }));
      }
    }
  }

  const shownAt = () => `${S.rv.head} ${S.rv.mergeBase} ${S.rv.version}`;

  // A drafted thread that sits nowhere now, or on a file the diff no longer holds, as after a change of base, has no
  // lines to read, so an editor of it keeps the lines it read last, with the head, merge base and version it read
  // them at.
  const readable = (d) => d.kind !== "thread" || (!!d.position && textOf(docOf(d.anchor), d.anchor.side) != null);

  // An editor of a drafted message knows its draft as last seen: what it says, where it sat, on which lines, and the
  // head, merge base and version that place was worked out at.
  function seen(d) {
    const lines = d.kind !== "thread" ? [] : readable(d) ? R.anchorLines(textOf(docOf(d.anchor), d.anchor.side), d.position) : d.lines || [];
    return { origin: d, originAt: shownAt(), originLines: lines };
  }

  // A drafted thread seen current at the head, merge base and version the page still shows is anchored where it sat,
  // as a comment started there would be; otherwise it keeps the anchor it was written on, which the server moves
  // with its lines or refuses as outdated.
  function anchorNow(c) {
    const d = c.origin;
    const place = docOf(d.anchor);
    if (!d.position || c.originAt !== shownAt()) return { place, anchor: d.anchor, lines: c.originLines, places: new Map() };
    const commit = place == null ? S.rv.version : d.anchor.side === "old" ? S.rv.mergeBase : S.rv.head;
    const anchor = Object.assign({}, d.anchor, d.position, { commit });
    return { place, anchor, lines: c.originLines, places: openedHere(anchor) };
  }

  // Writes and live reloads run one at a time, so that a click made during a reload waits for it instead of racing it.
  let queue = Promise.resolve();
  function queued(task) {
    S.busy += 1;
    const run = queue.then(task).finally(() => {
      S.busy -= 1;
    });
    queue = run.catch(() => {});
    return run;
  }

  // A write that landed retires what it sent after the refresh, so that a text field still shown until the redraw
  // stays bound to the page's state; when the reload fails, the next poll reloads whatever the version says. A run
  // that answers HELD sent nothing, so there is nothing to refresh or retire.
  const HELD = Symbol("held");
  function write(run, done) {
    return queued(async () => {
      let made;
      try {
        made = await run();
      } catch (err) {
        toast(err.message);
        return;
      }
      if (made === HELD) {
        rerender();
        return;
      }
      try {
        await reload();
      } catch (err) {
        S.stale = true;
        toast(`Saved, but the page could not refresh: ${err.message}`);
      }
      if (done) done(made);
      rerender();
    });
  }

  function act(action, mode) {
    return send("POST", "/actions", Object.assign({ mode }, action));
  }

  // A composer of a new message sent while its text grew keeps what was typed meanwhile; an editor of a draft, which
  // replaces the draft whole, keeps its whole latest text.
  function submitComposer(key) {
    const c = S.comp.get(key);
    if (c && (c.kind === "file" || c.kind === "desc")) {
      saveEditor(key);
      return;
    }
    const d = c && c.kind === "draft" ? draftById(c.draft) : null;
    if (!c || !canSubmit(c) || (c.kind === "draft" && !d)) return;
    c.sending = true;
    const stopped = abandonRuns(JSON.stringify(["comp", key]));
    syncButtons(c);
    const body = c.text;
    const mode = modeNow();
    let run;
    if (d) {
      const fields = Object.assign({}, d, { body });
      delete fields.id;
      delete fields.at;
      delete fields.position;
      delete fields.place;
      delete fields.lines;
      run = () => send("PUT", `/drafts/${encodeURIComponent(d.id)}`, fields);
    } else if (c.kind === "comment") run = () => act({ kind: "thread", anchor: c.anchor, body }, mode);
    else run = () => act({ kind: "reply", thread: c.thread, body }, mode);
    write(run, () => {
      if (stopped) toast(STOPPED_BY_SAVE);
      if (S.comp.get(key) !== c || (d && c.text !== body)) return;
      if (c.text.startsWith(body) && c.text !== body) c.text = c.text.slice(body.length);
      else if (c.text !== body) return;
      else if (key === "conv") {
        c.text = "";
        c.tab = "write";
      } else S.comp.delete(key);
      if (mode === "scratch" && !d && !stopped) toast("Saved as a draft until Post all.");
    }).finally(() => {
      c.sending = false;
      syncButtons(c);
    });
  }

  // An editor opened on a drafted edit or description changes that draft; one opened on the text the page shows
  // follows the mode. It keeps its whole latest text when it changed while a save was on its way.
  function saveEditor(key) {
    const c = S.comp.get(key);
    if (!c || !canSave(c)) return;
    if (!editsDraft(c)) c.draft = null;
    c.sending = true;
    syncButtons(c);
    const text = c.text;
    const mode = modeNow();
    const fields = c.kind === "file" ? Object.assign({ kind: "edit", path: c.path, commit: c.commit, text }, c.replaces && c.replaces.length ? { replaces: c.replaces } : {}) : { kind: "describe", text };
    // A file saved back as the head has it needs no edit: its draft is dropped and the pending edit withdrawn.
    // What waits on the file is read now, not when the editor opened: a pull may have come between.
    const waits = c.kind === "file" ? fileMark(c.path) : NO_MARK;
    if (waits.taken) {
      c.sending = false;
      syncButtons(c);
      toast(takenNote(c.path));
      return;
    }
    // The editor's text holds the pending edit it opened on; a change of the file it has not seen would be left beside it.
    const drafted = c.kind === "file" && c.draft ? draftById(c.draft) : null;
    if (c.kind === "file" && (waits.builds.some((id) => !(c.replaces || []).includes(id)) || (waits.draft && waits.draft !== c.draft) || (drafted && drafted.text !== c.base))) {
      c.sending = false;
      syncButtons(c);
      toast(`Another change of ${c.path} was made since this editor opened. Copy what you typed, cancel, and open the file again to build on that change.`);
      return;
    }
    const restores = c.kind === "file" && text === headText(c.path);
    const restore = async () => {
      if (c.draft) await send("DELETE", `/drafts/${encodeURIComponent(c.draft)}`);
      for (const id of waits.builds) await act({ kind: "withdraw", edit: id }, mode);
    };
    const run = restores ? restore : c.draft ? () => send("PUT", `/drafts/${encodeURIComponent(c.draft)}`, fields) : () => act(fields, mode);
    const stopped = abandonRuns(JSON.stringify(["comp", key]));
    const drafting = !!c.draft || mode === "scratch";
    c.locked = !drafting && c.kind === "file";
    const ta = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
    if (ta && c.locked) ta.readOnly = true;
    write(run, (made) => {
      if (S.comp.get(key) !== c) return;
      if (c.text === text) {
        S.comp.delete(key);
        if (S.modal === key) S.modal = null;
      } else {
        c.base = text;
        if (mode === "scratch" && made && made.id) c.draft = made.id;
      }
      toast(stopped ? STOPPED_BY_SAVE : restores ? (c.draft || waits.builds.length ? "The file is as the branch has it again." : "The file is as the branch has it, and nothing of yours waited on it.") : drafting ? "Saved as a draft until Post all." : c.kind === "file" ? "Saved as a pending edit for the agent to take in." : "The description is saved.");
    }).finally(() => {
      c.sending = false;
      c.locked = false;
      const now = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
      if (now) now.readOnly = false;
      syncButtons(c);
    });
  }

  // What an editor of a file starts from: the reviewer's draft of the file, else their one pending edit of it when
  // that edit is current, else the file at the head; and the pending edits that text holds, which the editor's
  // edit then replaces: rule 23.
  function editStart(path) {
    const d = S.rv.drafts.find((x) => x.kind === "edit" && x.path === path);
    if (d) return { text: d.text, commit: d.commit, draft: d.id, replaces: d.replaces || [] };
    const head = headText(path);
    const lay = T.overlay(new Map(head == null ? [] : [[path, head]]), S.rv.edits, S.rv.drafts, (p) => p === path);
    const m = lay.marks.get(path);
    return { text: lay.files.has(path) ? lay.files.get(path) : null, commit: S.rv.head, draft: null, replaces: m ? m.builds : [] };
  }

  // What waits on one file, as the Tasks tab reads it for its files: rule 29.
  function fileMark(path) {
    const head = headText(path);
    return T.overlay(new Map(head == null ? [] : [[path, head]]), S.rv.edits, S.rv.drafts, (p) => p === path).marks.get(path) || NO_MARK;
  }

  function headText(path) {
    const f = fileOf(path);
    return f ? f.newText : S.tasks && S.tasks.files.has(path) ? S.tasks.files.get(path) : null;
  }

  function openFileEditor(path) {
    const key = `file:${path}`;
    if (!S.comp.has(key) && !finished() && fileMark(path).taken) {
      toast(takenNote(path));
      return;
    }
    if (!S.comp.has(key)) {
      const from = editStart(path);
      if (from.text == null) {
        toast(`${path} has no text to edit: it is not on the branch, or a change of yours removes it.`);
        return;
      }
      S.comp.set(key, { key, kind: "file", path, commit: from.commit, text: from.text, base: from.text, by: branchOwns(), draft: from.draft, replaces: from.replaces });
    }
    S.modal = key;
    S.menu = null;
    renderModal();
    focusComposer(key, { start: 0, end: 0 });
  }

  function openDescriptionEditor() {
    if (!S.comp.has("desc")) {
      const d = S.rv.drafts.find((x) => x.kind === "describe");
      const text = d ? d.text : S.rv.description;
      S.comp.set("desc", { key: "desc", kind: "desc", text, base: text, by: branchOwns(), draft: d ? d.id : null });
    }
    if (S.tab !== "overview") switchTab("overview");
    else rerender();
    focusComposer("desc", { start: 0, end: 0 });
  }

  function syncEditor(ta, c) {
    const box = document.querySelector(`.editor[data-key="${cssEsc(c.key)}"]`);
    const preview = box && box.querySelector(".de-preview");
    if (preview) preview.innerHTML = editorPreview(c);
    syncButtons(c);
    syncFinish();
  }

  function syncFinish() {
    const fin = document.querySelector("[data-rl=finish]");
    if (fin) fin.outerHTML = finishHtml();
    if (S.modal !== "done") return;
    const field = keepField();
    renderModal();
    field();
  }

  function openNewComment(place, anchor) {
    const key = newKey(place);
    const prev = S.comp.get(key);
    const lines = R.anchorLines(textOf(place, anchor.side) || "", anchor);
    S.comp.set(key, { key, kind: "comment", place, anchor, lines, places: openedHere(anchor), text: prev ? prev.text : "", tab: "write" });
    refreshPlace(place);
    focusComposer(key);
  }

  function insertSuggestion(key) {
    const c = S.comp.get(key);
    const lines = c && suggestLines(c);
    if (!lines) return;
    const block = R.suggestionBlock(lines);
    const ta = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
    const at = ta ? ta.selectionStart : c.text.length;
    const before = c.text.slice(0, at);
    const lead = before && !before.endsWith("\n") ? "\n" : "";
    c.text = before + lead + block + c.text.slice(ta ? ta.selectionEnd : at);
    c.tab = "write";
    replaceComposer(key);
    const caret = before.length + lead.length + block.indexOf("\n") + 1;
    focusComposer(key, { start: caret, end: caret });
  }

  function replaceComposer(key) {
    const c = S.comp.get(key);
    const el = document.querySelector(`.composer[data-key="${cssEsc(key)}"]`);
    if (c && el) el.outerHTML = composerHtml(c);
  }

  function syncSubmit(ta, c) {
    const box = ta.closest(".composer");
    syncButtons(c);
    const clear = box && box.querySelector('[data-act="cmp-cancel"]');
    if (clear && c.key === "conv") clear.hidden = !c.text;
    const post = document.querySelector('[data-act="post-submit"]');
    if (post) post.disabled = !canPost();
    syncFinish();
  }

  function placeOfComposer(c) {
    if (c.kind === "comment") return c.place;
    if (c.kind === "reply") return docOf(threadById(c.thread).anchor);
    if (c.kind === "draft") {
      const d = draftById(c.draft);
      if (!d) return null;
      if (d.kind === "thread") return docOf(d.anchor);
      const t = threadById(d.thread);
      return t && t.anchor ? docOf(t.anchor) : null;
    }
    return null;
  }

  function postAll() {
    if (!canPost() || S.posting) return;
    S.posting = true;
    S.postError = null;
    const c = S.comp.get("summary");
    const summary = c && c.text.trim() ? c.text : null;
    const body = summary == null ? { verdict: S.verdict } : { verdict: S.verdict, summary };
    const approved = S.verdict === "approve";
    const asked = approved ? unresolvedItems().map((x) => x.id).join(" ") : null;
    const n = S.rv.drafts.length;
    const posted = new Set(S.rv.drafts.map((d) => d.id));
    const sent = Array.from(S.comp.values()).filter((x) => posted.has(x.draft)).map((x) => [x, x.text]);
    const summaryText = c ? c.text : null;
    // A write on its way when Approve was pressed can bring threads the dialog did not name: then it asks again. After
    // a refresh that failed the page's threads may be old ones, so the review is read again before anything is posted.
    write(
      async () => {
        if (S.stale) {
          try {
            await reload();
          } catch (err) {
            S.postError = `The review could not be read again, so nothing was posted: ${err.message}. Reload the page before you post.`;
            if (S.modal !== "post") toast(S.postError);
            return HELD;
          }
        }
        return approved && unresolvedItems().map((x) => x.id).join(" ") !== asked ? HELD : send("POST", "/post", body);
      },
      () => {
        const stopped = [abandonRuns(JSON.stringify(["comp", "summary"])), ...sent.map(([x]) => abandonRuns(JSON.stringify(["comp", x.key])))].some(Boolean);
        S.modal = null;
        S.verdict = "comment";
        if (c && S.comp.get("summary") === c && c.text === summaryText) S.comp.delete("summary");
        for (const [x, text] of sent) if (S.comp.get(x.key) === x && x.text === text) S.comp.delete(x.key);
        toast(`Review posted${n ? ` with ${plural(n, "draft")}` : ""}${approved ? ", approved" : ""}.${stopped ? ` ${STOPPED_BY_SAVE}` : ""}`);
      },
    ).finally(() => {
      S.posting = false;
    });
  }

  // The Tasks tab: rules 28 and 29. It shows the epic and task files of the branch head under the reviewer's waiting
  // changes, and every control sends the new text of the files it changes as edits.
  const STATE_CLS = { todo: "todo", "in progress": "prog", paused: "paused", complete: "done", cancelled: "cancel" };
  const BLOCKS = new Set(["P", "UL", "OL", "PRE", "BLOCKQUOTE", "TABLE", "HR", "DIV", "H1", "H2", "H3", "H4", "H5", "H6"]);
  const NO_MARK = { draft: null, withdraws: [], pending: [], builds: [], stale: false, taken: false };
  // The tab changes files only on an open review whose branch exists, and only while it holds the epic and task
  // files of the head the review is shown at: a change is built on those files.
  const canChangeTasks = () => !finished() && !!S.rv.head && !!S.tasks && !S.tasks.error && S.tasks.head === S.rv.head;

  function tasksNow() {
    const head = S.tasks ? S.tasks.files : new Map();
    const lay = finished() ? { files: new Map(head), marks: new Map() } : T.overlay(head, S.rv.edits, S.rv.drafts);
    const epics = Array.from(lay.files.keys()).filter(T.isEpic).sort();
    const path = epics.includes(S.epic) ? S.epic : epics[0] || null;
    return { head, lay, epics, path, board: path ? T.board(lay.files, path) : null };
  }

  const taskOf = (v, path) => (v.board && v.board.by.get(path)) || (v.lay.files.has(path) ? T.readTask(v.lay.files, path) : null);

  function waitingHtml(lay, path) {
    const m = lay.marks.get(path);
    if (!m) return "";
    const out = [];
    if (m.draft || m.withdraws.length) out.push('<span class="lbl lbl-draft" data-rl="waiting" data-waits="draft" title="A draft of yours changes this file; Post all posts it">draft</span>');
    if (m.pending.length && !m.stale) out.push('<span class="lbl lbl-edit" data-rl="waiting" data-waits="pull" title="An edit of yours changes this file; it is on the branch once redline pull has run and its result is committed">waiting for redline pull</span>');
    if (m.taken) out.push('<span class="lbl lbl-edit" data-rl="waiting" data-waits="commit" title="redline pull took your edit of this file into the worktree; it is on the branch once that is committed">taken in, not committed yet</span>');
    if (m.stale) out.push('<span class="lbl lbl-stale" data-rl="waiting" data-waits="earlier" title="An earlier change of yours to this file still waits and does not show here: the file changed on the branch since, or several edits of it wait. A new change builds on the file as the branch has it, and replaces a draft of it.">an earlier change waits</span>');
    return out.join("");
  }

  function statePill(t, plain) {
    if (t.missing) return '<span class="tk-state s-bad" data-rl="state" data-state="" title="The epic links to a file that does not exist">no file</span>';
    if (!t.header.ok) return '<span class="tk-state s-bad" data-rl="state" data-state="" title="redline cannot read the header of this file">header</span>';
    const cls = t.state ? STATE_CLS[t.state] : "bad";
    const label = esc(t.state || (t.stateRaw ? `${t.stateRaw}?` : "no state"));
    if (plain || !canChangeTasks()) return `<span class="tk-state s-${cls}" data-rl="state" data-state="${esc(t.state || "")}">${label}</span>`;
    return `<button type="button" class="tk-state s-${cls}" data-act="task-state-menu" data-rl="state" data-state="${esc(t.state || "")}" data-path="${esc(t.path)}" title="${t.state ? "Change the state" : "Not one of the five states; pick one"}">${label}${I.down}</button>`;
  }

  const projectChip = (name) => `<a class="pchip" href="/?project=${encodeURIComponent(name)}" title="Every review of ${esc(name)}, across repos">${I.project}${esc(name)}</a>`;
  const requestLink = (raw) => `<a href="${esc(R.referenceUrl(...raw.split("#")))}" target="_blank" rel="noopener noreferrer">${esc(raw)}</a>`;

  function taskMetaHtml(v, t) {
    const out = [];
    for (const w of t.waits) {
      const other = w.path && taskOf(v, w.path);
      if (!other) out.push(`<span class="tk-m bad">waits for ${esc(w.raw)}</span>`);
      else out.push(`<span class="tk-m${other.state === "complete" || other.state === "cancelled" ? " done" : ""}">waits for <button type="button" class="link" data-act="task-open" data-path="${esc(w.path)}">${esc(other.title)}</button></span>`);
    }
    if (t.requests.length) {
      const shown = t.requests.slice(0, 2).map((r) => (r.ok ? requestLink(r.raw) : `<span class="bad">${esc(r.raw)}</span>`));
      out.push(`<span class="tk-m">${shown.join(", ")}${t.requests.length > 2 ? ` and ${t.requests.length - 2} more` : ""}</span>`);
    }
    if (t.boxes.total) out.push(`<span class="tk-m${t.boxes.done === t.boxes.total ? " ok" : ""}" title="Boxes ticked in the task's text">${I.check}${t.boxes.done} of ${t.boxes.total}</span>`);
    const wrong = t.problems.filter(([, reason]) => !reason.startsWith("it waits for ") || reason.includes("itself"));
    if (wrong.length && t.header.ok && t.state) out.push(`<span class="tk-m bad" title="${esc(wrong.map(([, reason]) => reason).join("; "))}">${plural(wrong.length, "problem")}</span>`);
    out.push(waitingHtml(v.lay, t.path));
    return out.join("");
  }

  // A rendered task item in two parts: its first paragraph, and the rest, which is its summary.
  function splitItem(li) {
    const kids = Array.from(li.childNodes).filter((n) => n.nodeType !== 3 || n.nodeValue.trim());
    const html = (nodes) => nodes.map((n) => (n.nodeType === 3 ? esc(n.nodeValue) : n.outerHTML)).join("");
    if (kids.length && kids[0].nodeType === 1 && kids[0].tagName === "P") return { head: kids[0].innerHTML, rest: html(kids.slice(1)) };
    const cut = kids.findIndex((n) => n.nodeType === 1 && BLOCKS.has(n.tagName));
    return cut < 0 ? { head: html(kids), rest: "" } : { head: html(kids.slice(0, cut)), rest: html(kids.slice(cut)) };
  }

  function epicDoc(v) {
    const b = v.board;
    const can = canChangeTasks();
    const doc = R.renderMarkdown(b.epic.text, b.epic.path, { boxes: can, noHeader: true, textKey: ["epic", b.epic.path] });
    doc.dataset.place = `epic:${b.epic.path}`;
    const byLine = new Map(b.tasks.map((t) => [String(t.item.line), t]));
    const found = Array.from(doc.querySelectorAll("li[data-ls]")).filter((li) => byLine.has(li.dataset.ls));
    let lastList = null;
    for (const li of found) if (!li.parentElement.closest("li")) lastList = li.parentElement;
    // Inner items first, so that a task item nested in a summary is decorated before its parent is rebuilt.
    for (const li of found.slice().reverse()) {
      const t = byLine.get(li.dataset.ls);
      const group = T.siblings(b.epic, t.path);
      const at = group.findIndex((it) => it.path === t.path);
      const link = li.querySelector("a");
      link.classList.add("tk-title");
      link.setAttribute("draggable", "false");
      const part = splitItem(li);
      const p = esc(t.path);
      const tools = can
        ? `<span class="tk-tools"><button type="button" class="icon-btn" data-act="task-summary-open" data-rl="edit-summary" data-path="${p}" title="${t.item.summary ? "Edit the summary" : "Add a summary: a few lines about the task, in the epic"}">${I.pencil}</button><button type="button" class="icon-btn" data-act="task-up" data-rl="move-up" data-path="${p}" title="Move up, with its summary"${at > 0 ? "" : " disabled"}>${I.up}</button><button type="button" class="icon-btn" data-act="task-down" data-rl="move-down" data-path="${p}" title="Move down, with its summary"${at < group.length - 1 ? "" : " disabled"}>${I.dn}</button></span>`
        : "";
      li.dataset.rl = "task-item";
      li.dataset.task = t.path;
      li.className = `tk-item${S.task === t.path ? " sel" : ""}`;
      if (can) li.setAttribute("draggable", "true");
      li.parentElement.classList.add("tk-list");
      li.innerHTML = `<span class="tk-grip"${can ? ' title="Drag to move the task within its list"' : ""}>${can ? I.grip : ""}</span>${statePill(t)}<span class="tk-text">${part.head}</span>${tools}<span class="tk-meta">${taskMetaHtml(v, t)}</span><div class="tk-sum" data-rl="summary">${part.rest}</div>`;
    }
    if (can) {
      const add = '<label class="tk-add">' + I.plus + '<input type="text" data-rl="add-task" placeholder="Add a task: type its title and press Enter" autocomplete="off"></label>';
      if (lastList) lastList.insertAdjacentHTML("afterend", add);
      else doc.insertAdjacentHTML("beforeend", add);
    }
    return doc;
  }

  function problemsHtml(problems) {
    return problems.length ? `<ul class="tk-problems">${problems.map(([line, reason]) => `<li data-rl="task-problem">Line ${line}: ${esc(reason)}.</li>`).join("")}</ul>` : "";
  }

  function epicCardHtml(v) {
    const epic = v.board.epic;
    const p = esc(epic.path);
    const edit = canChangeTasks() ? `<button type="button" class="btn sm" data-act="task-edit-text" data-path="${p}" title="Edit the whole file">${I.pencil}Edit text</button>` : "";
    const fields = epic.header.ok ? epic.header.fields.map((f) => `<tr><th>${esc(f.key)}</th><td>${f.key === "project" && epic.project ? projectChip(epic.project) : esc(f.items ? f.items.join(", ") : f.value)}</td></tr>`).join("") : "";
    const head = fields ? `<table class="rl-header tk-header" data-rl="header"><tbody>${fields}</tbody></table>` : "";
    const wrong = epic.problems.length ? `<div class="notice fail tk-wrong"><b>${epic.header.present && !epic.header.ok ? "redline cannot read this header." : "This epic needs a look."}</b>${problemsHtml(epic.problems)}</div>` : "";
    return `<section class="desc-card tk-epic" data-rl="epic" data-path="${p}"><header class="desc-head"><code class="path">${p}</code>${waitingHtml(v.lay, epic.path)}<span class="grow"></span>${edit}</header><div class="tk-top">${wrong}${head}</div><div class="desc-inner tk-doc"></div></section>`;
  }

  function noEpicHtml(v) {
    const tasks = Array.from(v.lay.files.keys()).filter(T.isTask).sort();
    if (!S.rv.head) return `<section class="tk-none" data-rl="no-epic"><p class="notice">The branch ${esc(S.rv.review.branch)} is gone, so there are no epic and task files to show.</p></section>`;
    const start = canChangeTasks() ? `<p><button type="button" class="btn primary" data-act="epic-new-open" data-rl="new-epic-open">${I.plus}New epic</button></p>` : "";
    const loose = tasks.length ? `<p class="muted">Task files on the branch:</p><ul class="tk-others">${tasks.map((path) => otherTaskHtml(taskOf(v, path))).join("")}</ul>` : "";
    return `<section class="tk-none" data-rl="no-epic"><p class="notice">The branch holds no epic. An epic is a Markdown file whose name ends in <code>.epic.md</code>; each list item of it that begins with a link to a file ending in <code>.task.md</code> is one of its tasks.</p>${start}${loose}</section>`;
  }

  const otherTaskHtml = (t) => `<li>${statePill(t, true)}<button type="button" class="link" data-act="task-open" data-path="${esc(t.path)}">${esc(t.title)}</button><code class="muted-sm">${esc(t.path)}</code></li>`;

  function tasksSideHtml(v) {
    const out = [];
    const start = canChangeTasks() ? `<button type="button" class="btn xs" data-act="epic-new-open" data-rl="new-epic-open">${I.plus}New epic</button>` : "";
    if (v.epics.length > 1 || (v.epics.length && start)) {
      const rows = v.epics.map((path) => `<li><button type="button" class="tk-choice${path === v.path ? " on" : ""}" data-act="epic-choose" data-rl="epic-choice" data-path="${esc(path)}">${esc(T.readEpic(v.lay.files, path).title)}<code class="muted-sm">${esc(path)}</code></button></li>`).join("");
      out.push(`<section class="side-sec"><h3 class="side-h">Epics on the branch ${start}</h3><ul class="side-list">${rows}</ul></section>`);
    }
    if (!v.board) return out.join("");
    const project = v.board.epic.project;
    const others = project && S.listing ? S.listing.reviews.filter((r) => r.project === project && r.state === "open" && !(r.repo === S.repo && r.number === S.number)) : [];
    if (project) {
      const rows = others.map((r) => `<li><a class="tk-review" data-rl="project-review" data-review="${esc(r.repo)}/${r.number}" href="${reviewUrl(r.repo, r.number)}"><span>${esc(r.title)} <span class="muted">#${r.number}</span></span><span class="muted-sm">${esc(r.repo)} ${statusHtml(r.status)}</span></a></li>`).join("");
      out.push(`<section class="side-sec"><h3 class="side-h">Other open reviews of ${projectChip(project)}</h3>${rows ? `<ul class="side-list">${rows}</ul>` : '<p class="side-p">None.</p>'}</section>`);
    }
    const count = (state) => v.board.tasks.filter((t) => t.state === state).length;
    const unread = v.board.tasks.filter((t) => !t.state).length;
    const counts = T.STATES.map((s) => `<div class="side-row"><span class="tk-count"><i class="tk-dot s-${STATE_CLS[s]}"></i>${s}</span><b>${count(s)}</b></div>`).join("") + (unread ? `<div class="side-row"><span class="tk-count"><i class="tk-dot s-bad"></i>no readable state</span><b>${unread}</b></div>` : "");
    out.push(`<section class="side-sec"><h3 class="side-h">Tasks by state</h3>${counts}</section>`);
    if (v.board.others.length) out.push(`<section class="side-sec"><h3 class="side-h">Task files that are no task of this epic</h3><ul class="tk-others">${v.board.others.map(otherTaskHtml).join("")}</ul></section>`);
    return out.join("");
  }

  function taskPanelHtml(v, path) {
    const t = taskOf(v, path);
    const p = esc(path);
    const can = canChangeTasks();
    const head = `<header class="tk-phead"><code class="path" title="${p}">${p}</code>${waitingHtml(v.lay, path)}<span class="grow"></span><button type="button" class="icon-btn" data-act="task-close" title="Close">${I.x}</button></header>`;
    let card;
    if (!t.header.ok) card = `<div class="notice fail tk-wrong"><b>${t.header.present ? "redline cannot read this header, so its controls are off." : "This file has no header, so it has no state."}</b>${problemsHtml(t.problems)}${can ? "Edit text can repair it." : ""}</div>`;
    else {
      const states = T.STATES.map((s) => `<button type="button" class="s-${STATE_CLS[s]}${t.state === s ? " on" : ""}" data-act="task-set-state" data-rl="panel-state" data-state="${s}" data-path="${p}"${can ? "" : " disabled"}>${s}</button>`).join("");
      const waits = t.waits
        .map((w) => {
          const other = w.path && taskOf(v, w.path);
          const label = other ? `<i class="tk-dot s-${other.state ? STATE_CLS[other.state] : "bad"}" title="${esc(other.state || "no readable state")}"></i><button type="button" class="link" data-act="task-open" data-path="${esc(w.path)}">${esc(other.title)}</button>` : esc(w.raw);
          const drop = can ? `<button type="button" data-act="task-wait-remove" data-rl="wait-remove" data-path="${esc(w.path || w.raw)}" data-task="${p}" data-raw="${esc(w.raw)}" title="No longer wait for it">${I.x}</button>` : "";
          return `<span class="tk-chip${other ? "" : " bad"}">${label}${drop}</span>`;
        })
        .join("");
      const requests = t.requests.map((r) => `<span class="tk-chip${r.ok ? "" : " bad"}">${r.ok ? requestLink(r.raw) : esc(r.raw)}${can ? `<button type="button" data-act="task-pr-remove" data-rl="pr-remove" data-pr="${esc(r.raw)}" data-path="${p}" title="Remove it">${I.x}</button>` : ""}</span>`).join("");
      const more = can ? `<button type="button" class="btn xs" data-act="task-wait-menu" data-rl="wait-add" data-path="${p}">${I.plus}Add</button>` : "";
      const field = can ? `<input type="text" class="tk-in" data-rl="pr-input" data-path="${p}" placeholder="owner/repo#N, then Enter" spellcheck="false" autocomplete="off">` : "";
      const unknown = t.unknown.map((f) => `<tr><th>${esc(f.key)}</th><td>${esc(f.text)}<span class="tk-kept">not a field redline knows: shown, and kept as written</span></td></tr>`).join("");
      const none = '<span class="muted">none</span>';
      card = `<table class="tk-card"><tbody><tr><th>State</th><td><div class="seg tk-states">${states}</div></td></tr><tr><th>Waits for</th><td><div class="tk-chips">${waits || (can ? "" : none)}${more}</div></td></tr><tr><th>Pull requests</th><td><div class="tk-chips">${requests || (can ? "" : none)}${field}</div></td></tr>${unknown}</tbody></table>${t.problems.length ? `<div class="notice tk-wrong">${problemsHtml(t.problems)}</div>` : ""}`;
    }
    const tools = can ? `<footer class="tk-pfoot"><button type="button" class="btn sm" data-act="task-edit-text" data-rl="task-edit" data-path="${p}">${I.pencil}Edit text</button><button type="button" class="btn sm danger" data-act="task-delete-open" data-rl="task-delete" data-path="${p}">Delete task</button></footer>` : "";
    return `${head}<div class="tk-pbody" data-keep="task-panel">${card}<div class="rl-md tk-ptext">${R.renderMarkdownPlain(t.text, path, { boxes: can, noHeader: true, textKey: ["task", path] })}</div></div>${tools}`;
  }

  function taskMenuHtml(v) {
    const m = S.tmenu;
    if (!m || !canChangeTasks()) return "";
    const style = `left:${Math.max(8, Math.min(m.x, window.innerWidth - 340))}px;top:${Math.max(8, Math.min(m.y, window.innerHeight - 280))}px`;
    const t = taskOf(v, m.path);
    if (!t) return "";
    const p = esc(m.path);
    if (m.kind === "state") {
      const items = T.STATES.map((s) => `<button type="button" class="tk-mi${t.state === s ? " on" : ""}" data-act="task-set-state" data-rl="state-choice" data-state="${s}" data-path="${p}"><i class="tk-dot s-${STATE_CLS[s]}"></i>${s}</button>`).join("");
      return `<div class="tk-menu" style="${style}"><div class="tk-cap">The state, in the task's header</div>${items}</div>`;
    }
    const has = new Set(t.waits.map((w) => w.path));
    const from = v.board ? v.board.tasks.filter((o) => !o.missing) : Array.from(v.lay.files.keys()).filter(T.isTask).map((o) => taskOf(v, o));
    const items = from.filter((o) => o.path !== m.path && !has.has(o.path)).map((o) => `<button type="button" class="tk-mi" data-act="task-wait-add" data-rl="wait-choice" data-path="${esc(o.path)}" data-task="${p}" data-find="${esc(o.title.toLowerCase())}">${statePill(o, true)}<span>${esc(o.title)}</span></button>`).join("");
    return `<div class="tk-menu wide" style="${style}"><input type="text" class="tk-find" data-rl="wait-find" placeholder="Find a task" autocomplete="off"><div class="tk-mlist">${items || '<div class="tk-cap">No other task to wait for.</div>'}</div></div>`;
  }

  function renderTasks() {
    const body = document.getElementById("body");
    const v = tasksNow();
    if (S.task && !v.lay.files.has(S.task)) S.task = null;
    const failed = S.tasks && S.tasks.error ? `<p class="notice fail" data-rl="tasks-unread">The epic and task files could not be read, so nothing can be changed here until they are: ${esc(S.tasks.error)}. The page tries again by itself.</p>` : "";
    const main = v.board ? epicCardHtml(v) : failed ? "" : noEpicHtml(v);
    const panel = S.task ? `<aside class="tk-panel" data-rl="task-panel" data-path="${esc(S.task)}">${taskPanelHtml(v, S.task)}</aside>` : "";
    body.innerHTML = `<div class="tk${panel ? " with-panel" : ""}"><div class="ov" id="ov"><div class="ov-grid"><div class="ov-main">${failed}${main}</div><aside class="ov-side">${tasksSideHtml(v)}</aside></div></div>${panel}</div><div id="tk-menu">${taskMenuHtml(v)}</div>`;
    const inner = body.querySelector(".tk-doc");
    if (inner) inner.appendChild(epicDoc(v));
    renderMermaid(body);
  }

  function renderTaskMenu() {
    const el = document.getElementById("tk-menu");
    if (el) el.innerHTML = taskMenuHtml(tasksNow());
  }

  function openTaskMenu(kind, el) {
    const r = el.getBoundingClientRect();
    const same = S.tmenu && S.tmenu.kind === kind && S.tmenu.path === el.dataset.path;
    S.tmenu = same ? null : { kind, path: el.dataset.path, x: r.left, y: r.bottom + 4 };
    renderTaskMenu();
    const find = document.querySelector("[data-rl=wait-find]");
    if (find) find.focus();
  }

  // Runs one change of the Tasks tab, in its turn after every write and refresh before it. make gets what the tab
  // shows then and answers the files it changes, in order, as {path, text}, a text of null for a file that goes.
  // Each becomes an edit built on what the tab shows, on the head it was read at, which replaces the pending edit
  // that text holds; a file with an edit draft has that draft changed, whatever the mode, as the file editor does.
  // A file that is back at its text at the head, the empty lines at its end aside, needs no edit, so its draft is
  // dropped and the pending edit withdrawn. after hears how it ended: with the error, or with none.
  function changeTasks(make, after, instead) {
    const mode = modeNow();
    return queued(async () => {
      let drafted = mode === "scratch";
      const sent = [];
      let failed = null;
      try {
        if (!canChangeTasks()) throw new Error(finished() ? `The review is ${S.rv.review.state} and takes no changes.` : "The epic and task files are being read again; try once more.");
        const v = tasksNow();
        const steps = [];
        for (const { path, text } of make(v) || []) {
          const m = v.lay.marks.get(path) || NO_MARK;
          const head = v.head.has(path) ? v.head.get(path) : null;
          const shown = v.lay.files.has(path) ? v.lay.files.get(path) : null;
          if (text === shown) continue;
          if (m.taken) throw new Error(takenNote(path));
          if (text != null && [shown, text].some((t) => t != null && t.includes("\r"))) throw new Error(`${path} has Windows line endings or other carriage returns, which the Tasks tab does not write; Edit text changes such a file.`);
          if (T.same(text, head)) {
            if (m.draft) steps.push({ path, run: () => send("DELETE", `/drafts/${encodeURIComponent(m.draft)}`) });
            for (const id of m.builds) steps.push({ path, run: () => act({ kind: "withdraw", edit: id }, mode) });
            continue;
          }
          const fields = Object.assign({ kind: "edit", path, commit: S.rv.head, text }, m.builds.length ? { replaces: m.builds } : {});
          if (m.draft) drafted = true;
          steps.push({ path, run: m.draft ? () => send("PUT", `/drafts/${encodeURIComponent(m.draft)}`, fields) : () => act(fields, mode) });
        }
        for (const step of steps) {
          await step.run();
          sent.push(step.path);
        }
      } catch (err) {
        failed = sent.length ? new Error(`Only a part of this was saved. ${andList(Array.from(new Set(sent)))} went through; then: ${err.message}`) : err;
      }
      S.tmenu = null;
      let note = failed ? failed.message : sent.length ? (drafted ? "Saved as a draft until Post all." : "Saved as a pending edit, taken in with redline pull.") : null;
      if (sent.length || failed) {
        try {
          await reload();
        } catch (err) {
          S.stale = true;
          if (!failed) note = `Saved, but the page could not refresh: ${err.message}`;
        }
      }
      if (after) after(failed);
      rerender();
      if (note) toast(instead && !failed ? instead : note);
    });
  }

  const takenNote = (path) => `redline pull took your last change of ${path} into the worktree, and it is not committed yet; the page changes the file again once it is.`;
  const shownText = (v, path) => (v.lay.files.has(path) ? v.lay.files.get(path) : undefined);

  function changeTaskFile(path, change) {
    return changeTasks((v) => {
      const text = shownText(v, path);
      if (text === undefined) throw new Error(`${path} is no longer among the files the tab shows.`);
      const next = change(text);
      return next == null ? [] : [{ path, text: next }];
    });
  }

  function changeEpic(change, after) {
    return changeTasks((v) => {
      const next = v.board ? change(v.board.epic) : null;
      return next == null ? [] : [{ path: v.board.epic.path, text: next }];
    }, after);
  }

  function stepTask(path, by) {
    changeEpic((epic) => {
      const group = T.siblings(epic, path);
      const at = group.findIndex((it) => it.path === path);
      const to = at + by;
      if (at < 0 || to < 0 || to >= group.length) return null;
      return T.moveItem(epic, path, by < 0 ? group[to].path : to + 1 < group.length ? group[to + 1].path : null);
    });
  }

  function dropTask(task, onto) {
    if (task === onto) return;
    changeEpic((epic) => {
      const group = T.siblings(epic, task);
      const from = group.findIndex((it) => it.path === task);
      const to = group.findIndex((it) => it.path === onto);
      if (from < 0 || to < 0) {
        toast("A task moves within its own list; another list takes it through Edit text.");
        return null;
      }
      return T.moveItem(epic, task, from < to ? (to + 1 < group.length ? group[to + 1].path : null) : onto);
    });
  }

  const UNWRITABLE = "names a file of the repo with letters, digits, dots, hyphens, underscores and slashes only";

  function newTaskPreview(d, v) {
    const title = d.title.trim();
    if (!v.board || v.board.epic.path !== d.epic) return { error: "The epic is gone." };
    if (!title) return { error: "Type a title." };
    if (!T.isTask(d.path) || !T.writable(d.path)) return { error: `The file's path ends in .task.md and ${UNWRITABLE}.` };
    if (v.board.by.has(d.path)) return { error: `${d.path} is a task of this epic already.` };
    try {
      return { file: v.lay.files.has(d.path) ? null : T.newTask(title), epic: T.addItem(v.board.epic, title, d.path), line: T.itemLine(v.board.epic, title, d.path) };
    } catch (err) {
      return { error: err.message };
    }
  }

  function newEpicPreview(d, v) {
    const title = d.title.trim();
    const project = d.project.trim();
    if (!T.isEpic(d.path) || !T.writable(d.path)) return { error: `The file's path ends in .epic.md and ${UNWRITABLE}.` };
    if (v.lay.files.has(d.path)) return { error: `${d.path} exists already.` };
    if (!title) return { error: "Type a title." };
    if (project && (!T.PROJECT.test(project) || project.length > 64)) return { error: "A project name is lowercase letters and digits in words joined by single hyphens." };
    return { file: T.newEpic(title, project) };
  }

  const dialogPreview = (d) => (d.kind === "task-new" ? newTaskPreview(d, tasksNow()) : newEpicPreview(d, tasksNow()));

  const fileLinesHtml = (text) => `<div class="edit-diff">${text.replace(/\n$/, "").split("\n").map((line) => `<div class="rl-sg-line rl-sg-add"><span class="rl-sg-sign">+</span>${esc(line) || " "}</div>`).join("")}</div>`;

  function taskDialogBody(d) {
    const made = dialogPreview(d);
    if (made.error) return `<p class="muted" data-rl="new-error">${esc(made.error)}</p>`;
    const more = d.kind === "task-new" ? `<div class="tk-cap">One line more in <code>${esc(tasksNow().path)}</code></div>${fileLinesHtml(made.line)}` : "";
    const file = made.file == null ? `<div class="tk-cap" data-rl="new-existing">The file <code>${esc(d.path)}</code> exists and stays as it is; the epic lists it.</div>` : `<div class="tk-cap">New file <code>${esc(d.path)}</code></div>${fileLinesHtml(made.file)}`;
    return `${file}${more}`;
  }

  const summaryPreview = (d) => (d.text.trim() ? `<div class="rl-md">${R.renderMarkdownPlain(d.text, tasksNow().path, { part: true, newTab: true, textKey: ["tdialog"] })}</div>` : '<p class="muted">Nothing to preview.</p>');

  function taskDialogHtml() {
    const d = S.tdialog;
    const frame = (hook, title, body, foot, wide) => `<div class="modal-back" data-act="modal-bg"><div class="modal${wide ? " wide tk-short" : ""}" role="dialog" aria-modal="true" aria-label="${esc(title)}" data-rl="${hook}"><header class="modal-head"><h2>${esc(title)}</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header>${body}<footer class="modal-foot">${foot}</footer></div></div>`;
    const cancel = '<button type="button" class="btn" data-act="modal-close">Cancel</button>';
    const how = modeNow() === "scratch" ? "Save draft" : "Save edit";
    const refused = d.error ? `<p class="notice fail" data-rl="dialog-error">${esc(d.error)}</p>` : "";
    const off = d.sending ? " disabled" : "";
    const held = d.sending ? " readonly" : "";
    const input = (hook, value) => `<input type="text" class="base-input" data-rl="${hook}" value="${esc(value)}" spellcheck="false" autocomplete="off"${held}>`;
    if (d.kind === "task-new") {
      const ok = !dialogPreview(d).error && !d.sending;
      const body = `<div class="modal-body">${refused}<div class="fld">Title</div>${input("new-title", d.title)}<div class="fld">File <span class="muted">beside the epic's last task unless you change it</span></div>${input("new-path", d.path)}<div class="fld">What it writes</div><div id="tk-preview">${taskDialogBody(d)}</div></div>`;
      return frame("new-task", "Add a task", body, `<span class="cmp-hint">It starts as todo with its title only.</span><span class="grow"></span>${cancel}<button type="button" class="btn primary" data-act="task-new-confirm" data-rl="new-confirm"${ok ? "" : " disabled"}>${how}</button>`);
    }
    if (d.kind === "epic-new") {
      const ok = !dialogPreview(d).error && !d.sending;
      const body = `<div class="modal-body">${refused}<div class="fld">File <span class="muted">its name ends in .epic.md</span></div>${input("new-path", d.path)}<div class="fld">Title</div>${input("new-title", d.title)}<div class="fld">Project <span class="muted">optional: the name that groups reviews across repos</span></div>${input("new-project", d.project)}<div class="fld">What it writes</div><div id="tk-preview">${taskDialogBody(d)}</div></div>`;
      return frame("new-epic", "New epic", body, `<span class="grow"></span>${cancel}<button type="button" class="btn primary" data-act="epic-new-confirm" data-rl="new-confirm"${ok ? "" : " disabled"}>${how}</button>`);
    }
    const t = taskOf(tasksNow(), d.path);
    const name = t ? t.title : d.path;
    if (d.kind === "task-summary") {
      const preview = summaryPreview(d);
      const body = `<div class="modal-body fill"><div class="editor"><div class="de-col"><div class="de-cap">Summary, in Markdown</div><textarea class="cmp-text mono de-text" data-rl="summary-text" spellcheck="false" placeholder="A few lines about the task, for someone reading the epic."${held}>${esc(d.text)}</textarea></div><div class="de-col"><div class="de-cap">Preview</div><div class="de-preview prose" id="tk-preview">${preview}</div></div></div></div>`;
      return frame("summary-editor", `Summary of ${name}`, body, `<span class="cmp-hint">Written into the epic, indented under the task's line; the task file does not change.</span><span class="grow"></span>${cancel}${refused ? `<span class="cmp-hint" data-rl="dialog-error">${esc(d.error)}</span>` : ""}<button type="button" class="btn primary" data-act="task-summary-save" data-rl="summary-save"${off}>${how}</button>`, true);
    }
    const v = tasksNow();
    const every = v.board ? v.board.tasks.filter((o) => !o.missing).concat(v.board.others) : Array.from(v.lay.files.keys()).filter(T.isTask).sort().map((path) => taskOf(v, path));
    const waiting = every.filter((o) => o.waits.some((w) => w.path === d.path));
    const inside = v.board ? T.nested(v.board.epic, d.path) : [];
    const note =
      (waiting.length ? `<p class="notice">${esc(andList(waiting.map((o) => o.title)))} ${waiting.length === 1 ? "waits" : "wait"} for it and will say so until that is changed there.</p>` : "") +
      (inside.length ? `<p class="notice" data-rl="delete-nested">Its item holds ${inside.length === 1 ? "a task item" : "task items"} of its own: ${esc(andList(inside.map((it) => it.title)))}. ${inside.length === 1 ? "It leaves" : "They leave"} the epic with it, and ${inside.length === 1 ? "its file stays" : "their files stay"}.</p>` : "");
    const body = `<div class="modal-body">${refused}<p>This removes <code>${esc(d.path)}</code> and takes its item, with its summary, out of the epic. To stop work on a task and keep its text, set it to cancelled.</p>${note}</div>`;
    return frame("delete-task", `Delete the task ${name}`, body, `<span class="grow"></span>${cancel}<button type="button" class="btn primary" data-act="task-delete-confirm" data-rl="delete-confirm"${off}>${modeNow() === "scratch" ? "Delete, as a draft" : "Delete"}</button>`);
  }

  function openTaskDialog(d, focus) {
    S.tdialog = d;
    S.modal = "tasks";
    S.tmenu = null;
    renderModal();
    const field = document.querySelector(`#overlay [data-rl=${focus}]`);
    if (field) field.focus();
    if (field && field.setSelectionRange) field.setSelectionRange(field.value.length, field.value.length);
  }

  function syncTaskDialog() {
    const d = S.tdialog;
    const preview = document.getElementById("tk-preview");
    if (!d || !preview) return;
    if (d.kind === "task-summary") preview.innerHTML = summaryPreview(d);
    else {
      preview.innerHTML = taskDialogBody(d);
      const go = document.querySelector("#overlay [data-rl=new-confirm]");
      if (go) go.disabled = !!dialogPreview(d).error || !!d.sending;
    }
  }

  // A dialog stays open, with what was typed in it, until its change has landed; a refused change says why in it.
  function sendDialog(make, landed, instead) {
    const d = S.tdialog;
    if (!d || d.sending) return;
    d.sending = true;
    d.error = null;
    renderModal();
    // What a change does when it ends concerns its own dialog alone: one dismissed meanwhile stays dismissed.
    const ended = (err) => {
      d.sending = false;
      d.error = err ? err.message : null;
      if (!err && landed) landed();
      if (S.tdialog !== d || err) return;
      S.tdialog = null;
      if (S.modal === "tasks") S.modal = null;
    };
    changeTasks(make, ended, instead);
  }

  function confirmNewTask() {
    const d = S.tdialog;
    if (!d || d.kind !== "task-new" || dialogPreview(d).error) return;
    sendDialog((v) => {
      const made = newTaskPreview(d, v);
      if (made.error) throw new Error(made.error);
      return [...(made.file == null ? [] : [{ path: d.path, text: made.file }]), { path: v.board.epic.path, text: made.epic }];
    });
  }

  function confirmNewEpic() {
    const d = S.tdialog;
    if (!d || d.kind !== "epic-new" || dialogPreview(d).error) return;
    S.epic = d.path;
    sendDialog((v) => {
      const made = newEpicPreview(d, v);
      if (made.error) throw new Error(made.error);
      return [{ path: d.path, text: made.file }];
    });
  }

  function showTaskFile(path) {
    const v = tasksNow();
    if (!v.lay.files.has(path)) return false;
    if (T.isEpic(path)) S.epic = path;
    else S.task = path;
    S.modal = null;
    S.tmenu = null;
    if (S.tab !== "tasks") switchTab("tasks");
    else rerender();
    return true;
  }

  const ACT = {
    tab: (el) => switchTab(el.dataset.tab),
    "task-open": (el) => showTaskFile(el.dataset.path),
    "task-close": () => {
      S.task = null;
      rerender();
    },
    "epic-choose": (el) => {
      S.epic = el.dataset.path;
      S.task = null;
      rerender();
    },
    "task-state-menu": (el) => openTaskMenu("state", el),
    "task-wait-menu": (el) => openTaskMenu("wait", el),
    "task-set-state": (el) => changeTaskFile(el.dataset.path, (text) => T.setValue(text, "state", el.dataset.state)),
    "task-wait-add": (el) => changeTaskFile(el.dataset.task, (text) => T.changeList(text, "waits-for", T.relPath(el.dataset.task, el.dataset.path), true)),
    "task-wait-remove": (el) => changeTaskFile(el.dataset.task, (text) => T.changeList(text, "waits-for", el.dataset.raw, false)),
    "task-pr-remove": (el) => changeTaskFile(el.dataset.path, (text) => T.changeList(text, "pull-requests", el.dataset.pr, false)),
    tick: (el) => {
      const line = Number(el.dataset.line);
      const checked = el.checked;
      const shown = shownText(tasksNow(), el.dataset.path);
      changeTaskFile(el.dataset.path, (text) => {
        const next = T.tick(text, line, checked, shown === undefined ? null : shown);
        if (next == null) toast("The file changed before the box could be ticked; tick it again.");
        return next;
      });
    },
    "task-up": (el) => stepTask(el.dataset.path, -1),
    "task-down": (el) => stepTask(el.dataset.path, 1),
    "task-summary-open": (el) => {
      const t = taskOf(tasksNow(), el.dataset.path);
      const v = tasksNow();
      const summary = t && t.item ? t.item.summary : "";
      if (v.board) openTaskDialog({ kind: "task-summary", epic: v.board.epic.path, path: el.dataset.path, text: summary, opened: summary, by: branchOwns() }, "summary-text");
    },
    "task-summary-save": () => {
      const d = S.tdialog;
      if (!d || d.kind !== "task-summary") return;
      const stopped = abandonRuns(JSON.stringify(["tdialog"]));
      sendDialog((v) => {
        if (!v.board || v.board.epic.path !== d.epic || !v.board.by.has(d.path)) throw new Error("The task is no longer a task of this epic, so the summary has no place to go.");
        return [{ path: v.board.epic.path, text: T.setSummary(v.board.epic, d.path, d.text) }].filter((c) => c.text != null);
      }, null, stopped ? STOPPED_BY_SAVE : null);
    },
    "task-new-confirm": () => confirmNewTask(),
    "epic-new-open": () => openTaskDialog({ kind: "epic-new", path: "", title: "", project: S.rv.review.project || "" }, "new-path"),
    "epic-new-confirm": () => confirmNewEpic(),
    "task-delete-open": (el) => {
      const v = tasksNow();
      openTaskDialog({ kind: "task-delete", epic: v.board ? v.board.epic.path : null, path: el.dataset.path }, "delete-confirm");
    },
    "task-delete-confirm": () => {
      const d = S.tdialog;
      if (!d || d.kind !== "task-delete") return;
      sendDialog(
        (v) => {
          if ((v.board ? v.board.epic.path : null) !== d.epic) throw new Error("The epic shown is no longer the one this was opened on; close this and delete the task from the epic shown now.");
          const epic = v.board && v.board.by.has(d.path) ? [{ path: v.board.epic.path, text: T.removeItem(v.board.epic, d.path) }] : [];
          if (!epic.length && !v.lay.files.has(d.path)) throw new Error(`${d.path} is gone from the branch already.`);
          return [...epic, { path: d.path, text: null }];
        },
        () => {
          if (S.task === d.path) S.task = null;
        },
      );
    },
    "task-edit-text": (el) => openFileEditor(el.dataset.path),

    "copy-thread-link": (el) => copyLink(threadUrl(el.dataset.thread)),
    "copy-link": (el, e) => {
      if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      copyLink(el.getAttribute("href"));
    },
    // The block itself is the drawing, where a click that ends a selection of its text opens nothing.
    "enlarge-diagram": (el) => {
      if (el.matches(".rl-mermaid") && String(window.getSelection())) return;
      openDiagram(el.closest(".rl-mermaid"));
    },
    "run-view": (el) => chooseRun(el.closest("[data-rl=outputs]"), "view", el.dataset.view),
    "run-as": (el) => chooseRun(el.closest("[data-rl=output]"), "as", el.dataset.as),
    "run-fold": (el) => {
      const folded = el.closest("[data-fold]");
      chooseRun(folded, "fold", folded.dataset.fold === "open" ? "shut" : "open");
    },
    "run-copy": (el) => copyOutput(el.dataset.text),
    "run-part": (el) => showPart(el),
    "run-block": (el) => {
      const block = el.closest("[data-rl=runnable]");
      if (block && block.dataset.textKey) runBlock(block.dataset.textKey, Number(block.dataset.index));
    },
    "run-pick": (el) => {
      const block = el.closest("[data-rl=runnable]");
      if (block && block.dataset.textKey) openPicker(block.dataset.textKey, Number(block.dataset.index));
    },
    "run-look": () => {
      RUN.runtimes = null;
      renderModal();
      loadRuntimes().then(() => {
        renderModal();
        const s = pickedScript();
        if (s) refreshScript(s.textKey, s.kind, s.name, s.block.index);
      });
    },
    "run-version-add": () => addTyped(),
    "run-start": () => {
      const s = pickedScript();
      if (!s) return;
      const configs = chosenFor(s.id, s.kind, s.block.outputs);
      if (!configs.length) return;
      closeRunDialog();
      confirmRun(s, configs);
    },
    "run-cancel": (el) => {
      const batch = RUN.batches.get(el.dataset.batch);
      if (batch) cancelRun(batch, Number(el.dataset.n));
    },
    "run-discard": (el) => {
      const batch = RUN.batches.get(el.dataset.batch);
      if (!batch || batch.active) return;
      RUN.batches.delete(batch.id);
      refreshBatch(batch);
    },
    "run-reply": (el) => {
      const batch = RUN.batches.get(el.dataset.batch);
      if (batch && batch.result && batch.reply) postReply(batch);
    },
    "run-keep": (el) => {
      const batch = RUN.batches.get(el.dataset.batch);
      if (batch && batch.result && batch.path) keepAsEdit(batch);
    },
    "spec-new": () => openSpec(null),
    "spec-change": (el, e) => {
      e.preventDefault();
      const spec = S.rv.specs.find((x) => x.id === el.dataset.spec);
      if (spec) openSpec(spec);
    },
    "spec-back": () => {
      RUN.spec = null;
      if (RUN.pick) {
        S.modal = "run-pick";
        renderModal();
      } else closeRunDialog();
    },
    "spec-save": () => saveSpec(false, false),
    "spec-save-run": () => saveSpec(false, true),
    "spec-remove": () => saveSpec(true, false),
    "trust-run": () => answeredYes(),
    "key-save": () => saveKey(),
    "other-cancel": (el) => cancelOther(el.dataset.run),
    "cmp-block": (el) => insertBlock(el.dataset.key, el.dataset.kind),
    "diagram-fit": () => fitDiagram(S.diagram),
    "diagram-close": () => closeDiagram(),
    "diagram-bg": () => {
      if (S.diagram.pressedOutside && S.diagram.releasedOutside) closeDiagram();
    },
    "toggle-reviews": () => {
      S.menu = S.menu === "reviews" ? null : "reviews";
      renderChrome();
      focusMenuButton();
    },
    // The panel closes as the page itself goes, so that a page brought back by the browser shows it closed; a row
    // opened in another tab leaves it open.
    "follow-menu": (el, e) => {
      if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      S.menu = null;
      renderChrome();
    },
    "toggle-commits": () => {
      S.menu = S.menu === "commits" ? null : "commits";
      renderChrome();
    },
    "toggle-tree": () => {
      S.treeOpen = !S.treeOpen;
      renderChrome();
      renderTree();
    },
    "toggle-dir": (el) => {
      toggle(S.dirClosed, el.dataset.dir);
      renderTree();
    },
    "goto-file": (el) => gotoFile(el.dataset.path),
    "goto-thread": (el) => gotoThread(el.dataset.id),
    "note-add": () => openNoteEditor(null),
    "note-edit": (el) => {
      const n = S.rv.notes.find((x) => x.id === el.dataset.id);
      if (n) openNoteEditor(n);
    },
    "note-save": () => saveNote(),
    "note-remove": (el) => {
      S.noteRemoving = el.dataset.id;
      renderNotes();
    },
    "note-remove-no": () => {
      S.noteRemoving = null;
      renderNotes();
    },
    "note-remove-yes": (el) => removeNote(el.dataset.id),
    "note-more": (el) => {
      toggle(S.noteOpen, el.dataset.id);
      renderNotes();
    },
    "post-goto-thread": (el) => {
      ACT["modal-close"]();
      if (el.dataset.thread) gotoThread(el.dataset.thread);
      else gotoDraft(el.dataset.draft);
    },
    // Rule 68: a file folded from its head stuck at the top of the column keeps that head there, so that the next file
    // follows it and not whatever the kept scroll would show.
    "toggle-file": (el) => {
      const i = fileIndex(el.dataset.path);
      const card = document.getElementById(`card-${i}`);
      const col = document.getElementById("col");
      const stuck = !S.fileClosed.has(el.dataset.path) && card && col && card.getBoundingClientRect().top < col.getBoundingClientRect().top;
      toggle(S.fileClosed, el.dataset.path);
      fillCard(i);
      if (stuck) col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top;
    },
    "set-view": (el) => {
      setFile("view", el);
      const card = el.dataset.val === "split" && document.getElementById(`card-${fileIndex(el.dataset.path)}`);
      const col = document.getElementById("col");
      if (card && col) col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top;
    },
    badge: (el) => showFromBadge(el),
    "set-layout": (el) => setFile("layout", el),
    "set-extent": (el) => setFile("extent", el),
    // Rule 65: opened lines are kept by their numbers on the old side, which a commit on the branch does not move, so
    // they stay the same lines when the agent adds, moves or takes back a change.
    expand: (el) => {
      const p = el.dataset.path;
      const [from, to] = [Number(el.dataset.from), Number(el.dataset.to)];
      const fold = el.closest("[data-rl=fold]");
      const [first, last] = [Number(fold.dataset.from), Number(fold.dataset.to)];
      const rest = from > first ? first : to < last ? last : null;
      const was = el.getBoundingClientRect().top;
      if (!S.expanded.has(p)) S.expanded.set(p, []);
      S.expanded.get(p).push([from, to]);
      fillCard(fileIndex(p));
      // Rule 66: the control of the same step stays where it was on the screen, so that the next step needs no scrolling.
      const card = document.getElementById(`card-${fileIndex(p)}`);
      const left = rest != null && card && Array.from(card.querySelectorAll("[data-rl=fold]")).find((f) => Number(f.dataset.from) <= rest && rest <= Number(f.dataset.to));
      const col = document.getElementById("col");
      const again = left && (left.querySelector(`[data-rl=${el.dataset.rl}]`) || left.querySelector("[data-act=expand]"));
      if (again && col) col.scrollTop += again.getBoundingClientRect().top - was;
    },
    nav: (el) => navigate(el.dataset.kind, Number(el.dataset.dir)),
    "remove-repo": (el) => removeRepo(el.dataset.repo),
    "dismiss-notice": () => {
      S.actionNotice = null;
      renderLists();
    },
    "list-show": () => {
      renderLists();
      document.getElementById("lists").focus({ preventScroll: true });
    },
    "filter-repo": (el) => setFilters({ repo: el.dataset.val }),
    "done-window": (el) => setFilters({ done: el.dataset.window }),
    "clear-filters": () => setFilters({ q: "", repo: "", project: "" }),
    "all-projects": () => setFilters({ project: "" }),
    "toggle-project": () => {
      S.menu = S.menu === "project" ? null : "project";
      S.projectError = null;
      renderChrome();
      const input = document.querySelector("[data-rl=project-input]");
      if (input) input.focus();
    },
    "set-project": (el) => setProject(el.dataset.val || null),
    "show-pushed": () => showPushed(),
    "toast-close": () => hidePush(),
    "set-mode": (el) => {
      if (S.mode === el.dataset.val) return;
      S.mode = el.dataset.val;
      try {
        localStorage.setItem("redline.mode", S.mode);
      } catch {
        // A page that may not store keeps the mode until it is reloaded.
      }
      rerender();
      toast(S.mode === "scratch" ? "Scratch mode: comments and edits are drafts until Post all." : "Direct mode: everything posts at once.");
    },
    line: (el, e) => {
      const path = el.closest("[data-rl=file]").dataset.path;
      const side = el.dataset.side;
      const n = Number(el.dataset.line);
      const prev = S.comp.get(newKey(path));
      const commit = side === "old" ? S.rv.mergeBase : S.rv.head;
      // Rule 62: only a comment whose lines have a position in the review shown widens, from where they sit now.
      const sits = e.shiftKey && prev && prev.anchor.side === side ? marked(prev) : null;
      const from = sits ? sits.startLine : n;
      openNewComment(path, { path, side, startLine: Math.min(from, n), endLine: Math.max(from, n), commit });
    },
    "block-comment": (el) => {
      const desc = el.dataset.desc === "true";
      const place = desc ? null : el.dataset.place;
      const lines = { side: "new", startLine: Number(el.dataset.from), endLine: Number(el.dataset.to) };
      openNewComment(place, desc ? Object.assign(lines, { commit: S.rv.version }) : Object.assign({ path: place }, lines, { commit: S.rv.head }));
    },
    "toggle-thread": (el) => {
      const t = threadById(el.dataset.id);
      const open = S.threadOpen.has(t.id) ? S.threadOpen.get(t.id) : t.state !== "resolved";
      S.threadOpen.set(t.id, !open);
      refreshPlace(docOf(t.anchor));
    },
    resolve: (el) => {
      const mode = modeNow();
      S.threadOpen.delete(el.dataset.id);
      write(() => act({ kind: "resolve", thread: el.dataset.id }, mode));
    },
    reopen: (el) => {
      const mode = modeNow();
      S.threadOpen.delete(el.dataset.id);
      write(() => act({ kind: "reopen", thread: el.dataset.id }, mode));
    },
    "open-reply": (el) => {
      const t = threadById(el.dataset.id);
      const c = composer(`reply:${t.id}`, { kind: "reply", thread: t.id, anchor: t.position ? Object.assign({}, t.anchor, t.position) : null, lines: firstEvent(t).lines || [] });
      refreshPlace(docOf(t.anchor));
      focusComposer(c.key);
    },
    "draft-edit": (el) => {
      const d = draftById(el.dataset.id);
      if (!d) return;
      const c = composer(`draft:${d.id}`, Object.assign({ kind: "draft", draft: d.id, text: d.body }, draftContext(d), seen(d)));
      refreshPlace(placeOfComposer(c));
      focusComposer(c.key);
    },
    "draft-delete": (el) => {
      const id = el.dataset.id;
      const editors = Array.from(S.comp.values()).filter((c) => c.draft === id);
      for (const c of editors) closeText(JSON.stringify(["comp", c.key]));
      write(
        () => send("DELETE", `/drafts/${encodeURIComponent(id)}`),
        () => {
          for (const c of editors) if (S.comp.get(c.key) === c) S.comp.delete(c.key);
          if (editors.some((c) => c.key === S.modal)) S.modal = null;
        },
      );
    },
    "cmp-tab": (el) => {
      const c = S.comp.get(el.dataset.key);
      if (!c) return;
      c.tab = el.dataset.tab;
      replaceComposer(c.key);
      if (c.tab === "write") focusComposer(c.key);
    },
    "cmp-suggest": (el) => insertSuggestion(el.dataset.key),
    "cmp-cancel": (el) => {
      const c = S.comp.get(el.dataset.key);
      if (!c) return;
      closeText(JSON.stringify(["comp", c.key]));
      if (c.key === "conv") {
        c.text = "";
        c.tab = "write";
        replaceComposer(c.key);
        syncFinish();
        return;
      }
      const place = placeOfComposer(c);
      S.comp.delete(c.key);
      refreshPlace(place);
    },
    "cmp-submit": (el) => submitComposer(el.dataset.key),
    "edit-file": (el) => openFileEditor(el.dataset.path),
    "edit-description": () => openDescriptionEditor(),
    "editor-save": (el) => saveEditor(el.dataset.key),
    "editor-cancel": (el) => {
      closeText(JSON.stringify(["comp", el.dataset.key]));
      S.comp.delete(el.dataset.key);
      if (S.modal === el.dataset.key) S.modal = null;
      rerender();
    },
    withdraw: (el) => {
      const mode = modeNow();
      write(() => act({ kind: "withdraw", edit: el.dataset.id }, mode), () => toast(mode === "scratch" ? "Withdraw saved as a draft until Post all." : "The edit is withdrawn."));
    },
    apply: (el) => {
      if (el.disabled) return;
      el.disabled = true;
      const mode = modeNow();
      const thread = el.closest("[data-rl=thread]").dataset.thread;
      const message = Number(el.closest(".msg[data-mi]").dataset.mi);
      write(() => act({ kind: "apply", thread, message }, mode), () => toast(mode === "scratch" ? "Apply saved as a draft until Post all." : "Applied as a pending edit for the agent to take in.")).finally(() => {
        el.disabled = false;
      });
    },
    "summary-discard": () => {
      closeText(JSON.stringify(["comp", "summary"]));
      S.comp.delete("summary");
      syncFinish();
    },
    "open-done": () => {
      S.modal = "done";
      S.menu = null;
      S.doneError = null;
      renderModal();
      focusDone();
    },
    "done-submit": () => markDone(),
    "open-post": () => {
      S.modal = "post";
      S.menu = null;
      S.postError = null;
      renderModal();
      focusComposer("summary");
    },
    "modal-close": () => {
      if (RUN_DIALOGS.includes(S.modal)) {
        if (S.modal === "run-key") giveUpKey();
        RUN.ask = null;
        RUN.spec = null;
        closeRunDialog();
        return;
      }
      if (S.modal === "tasks") {
        closeText(JSON.stringify(["tdialog"]));
        S.tdialog = null;
      }
      if (S.modal === "note") closeText(JSON.stringify(["note-edit"]));
      S.modal = null;
      renderModal();
    },
    "modal-bg": (el, e) => {
      if (e.target === el) ACT["modal-close"]();
    },
    verdict: (el) => {
      S.verdict = el.dataset.val;
      renderModal();
    },
    "post-submit": () => postAll(),
    "open-base": () => {
      S.modal = "base";
      S.menu = null;
      S.baseText = S.rv.review.base;
      S.baseError = null;
      renderModal();
      focusBaseInput();
    },
    "base-submit": () => changeBase(),
  };

  // Rule 63: a press on a line number and a move over others of its file and side take the lines between for a
  // comment. The drag lives outside the page's markup, so a redraw while it is under way keeps it and its range.
  let taking = null;
  let escaped = false;
  let swallow = false;
  const EDGE = 40;
  const takingOn = (path) => (taking && taking.moved && taking.path === path ? { side: taking.side, startLine: Math.min(taking.start, taking.end), endLine: Math.max(taking.start, taking.end) } : null);
  const numberAt = (el) => (el && el.closest ? el.closest("[data-rl=line][data-act=line]") : null);
  const cardOf = (path) => document.querySelector(`[data-rl=file][data-path="${cssEsc(path)}"]`);

  // A file may be a thousand lines shown whole, so a drag marks the rows as the page would draw them by their
  // classes alone: a row of the unified layouts by its line on the range's side, a side by side cell by its own.
  function markRows(path, sel) {
    const card = cardOf(path);
    if (!card) return;
    const inside = (n) => !!sel && n != null && Number(n) >= sel.startLine && Number(n) <= sel.endLine;
    for (const tr of card.querySelectorAll("tr.ln:not(.pair)")) tr.classList.toggle("sel", inside(sel && tr.dataset[sel.side]));
    for (const td of card.querySelectorAll("tr.ln.pair td.num")) {
      const on = inside(sel && td.dataset[sel.side]);
      td.classList.toggle("sel", on);
      td.nextElementSibling.classList.toggle("sel", on);
    }
  }
  const markTaken = (path) => markRows(path, takingOn(path) || marked(S.comp.get(newKey(path))));

  // What scrolls the drag's rows: the files column, or the split view's source pane.
  function rowsBox(t) {
    const card = cardOf(t.path);
    const pane = t.split ? card && card.querySelector("[data-rl=split-source]") : scroller();
    if (!pane) return null;
    const box = pane.getBoundingClientRect();
    return { pane, top: box.top, bottom: box.bottom };
  }

  // The number of the drag's side at that height, or the nearest one where that side has none; the rows are in the
  // order they show from top to bottom.
  function lineAt(t, y) {
    const card = cardOf(t.path);
    const scope = card && (t.split ? card.querySelector("[data-rl=split-source]") : card);
    const cells = scope ? scope.querySelectorAll(`[data-rl=line][data-act=line][data-side="${t.side}"]`) : [];
    let lo = 0;
    let hi = cells.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (cells[mid].getBoundingClientRect().bottom <= y) lo = mid + 1;
      else hi = mid;
    }
    if (!cells.length) return null;
    if (lo === cells.length) return cells[lo - 1];
    if (lo === 0 || cells[lo].getBoundingClientRect().top <= y) return cells[lo];
    return y - cells[lo - 1].getBoundingClientRect().bottom < cells[lo].getBoundingClientRect().top - y ? cells[lo - 1] : cells[lo];
  }

  // Once a drag is under way only the pointer's height counts, kept inside what scrolls the rows, so that a hand that
  // drifts off the narrow column of numbers loses nothing, and rows under a file's sticky head are still found.
  function takeAt(y) {
    const t = taking;
    const box = rowsBox(t);
    const cell = box && lineAt(t, Math.min(Math.max(y, box.top + 1), box.bottom - 1));
    if (!cell) return;
    const n = Number(cell.dataset.line);
    if (n === t.end) return;
    t.end = n;
    t.moved = true;
    markTaken(t.path);
  }

  // Near the top or bottom of what scrolls the rows, or past it, they scroll faster the closer the pointer is to its
  // edge, and the range follows.
  function scrollNearEdge() {
    const t = taking;
    if (!t || t.raf) return;
    const step = () => {
      t.raf = 0;
      const box = taking === t && rowsBox(t);
      if (!box) return;
      const by = t.y < box.top + EDGE ? Math.max(t.y - box.top - EDGE, -EDGE) : t.y > box.bottom - EDGE ? Math.min(t.y - box.bottom + EDGE, EDGE) : 0;
      const before = box.pane.scrollTop;
      if (by) box.pane.scrollTop += Math.sign(by) * Math.max(1, Math.round(Math.abs(by) / 2));
      if (box.pane.scrollTop === before) return;
      takeAt(t.y);
      t.raf = requestAnimationFrame(step);
    };
    t.raf = requestAnimationFrame(step);
  }

  // The click that ends a drag, or a press given up with Escape or by the window losing focus, starts no comment of
  // its own; a click comes in the same task as the release that makes it.
  function swallowClick() {
    swallow = true;
    setTimeout(() => {
      swallow = false;
    });
  }

  // A read waiting on the drag goes on only after the click of its press has been handled: a press without a move is
  // that click, which a read redrawing the rows first would lose.
  function endTaking(cancelled) {
    const t = taking;
    taking = null;
    cancelAnimationFrame(t.raf);
    setTimeout(t.done);
    if (cancelled) {
      if (t.moved) markTaken(t.path);
      return;
    }
    if (!t.moved) return;
    swallowClick();
    openNewComment(t.path, { path: t.path, side: t.side, startLine: Math.min(t.start, t.end), endLine: Math.max(t.start, t.end), commit: t.side === "old" ? S.rv.mergeBase : S.rv.head });
  }

  document.addEventListener("mousedown", (e) => {
    if (taking) endTaking(true);
    escaped = false;
    const cell = !e.button && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey ? numberAt(e.target) : null;
    if (!cell) return;
    // A press that starts no text selection also keeps the focus where it is.
    e.preventDefault();
    let done;
    const ended = new Promise((resolve) => {
      done = resolve;
    });
    const n = Number(cell.dataset.line);
    taking = { path: cell.closest("[data-rl=file]").dataset.path, side: cell.dataset.side, split: !!cell.closest("[data-rl=split-source]"), start: n, end: n, moved: false, y: e.clientY, raf: 0, ended, done };
  });
  document.addEventListener("mousemove", (e) => {
    if (!taking) return;
    if (!(e.buttons & 1)) {
      endTaking(true);
      return;
    }
    taking.y = e.clientY;
    takeAt(e.clientY);
    scrollNearEdge();
  });
  document.addEventListener("mouseup", (e) => {
    if (e.button) return;
    if (taking) endTaking(false);
    else if (escaped) {
      escaped = false;
      swallowClick();
    }
  });
  window.addEventListener("blur", () => {
    if (!taking) return;
    endTaking(true);
    escaped = true;
  });
  window.addEventListener(
    "click",
    (e) => {
      if (!swallow) return;
      swallow = false;
      e.preventDefault();
      e.stopPropagation();
    },
    true,
  );

  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-act]");
    const act = el ? el.dataset.act : null;
    if (S.menu && !["toggle-reviews", "toggle-commits", "toggle-project"].includes(act) && !e.target.closest(".menu")) {
      S.menu = null;
      renderChrome();
    }
    if (S.tmenu && !["task-state-menu", "task-wait-menu"].includes(act) && !e.target.closest(".tk-menu")) {
      S.tmenu = null;
      renderTaskMenu();
    }
    if (act && ACT[act]) {
      ACT[act](el, e);
      return;
    }
    const row = e.target.closest("[data-rl=row]");
    const plain = !e.button && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && !String(window.getSelection());
    if (row && plain && !e.target.closest("a, button, input, select")) location.href = row.dataset.href;
  });

  document.addEventListener("submit", (e) => {
    if (!e.target.matches("[data-form=new-project]")) return;
    e.preventDefault();
    const name = S.projectText.trim();
    if (name) setProject(name);
  });

  document.addEventListener("change", (e) => {
    if (e.target.matches("[data-rl=filter-repo]")) setFilters({ repo: e.target.value });
    else if (e.target.matches("[data-rl=filter-project]")) setFilters({ project: e.target.value });
    else if (e.target.matches("[data-rl=run-choice]")) choose(JSON.parse(e.target.dataset.on), e.target.checked);
  });

  // The text field written in last, which a dialog of running gives the focus back to, as a click on Run takes it away.
  document.addEventListener("focusin", (e) => {
    if (e.target.matches && e.target.matches("textarea, input[type=text]") && !RUN_DIALOGS.includes(S.modal)) RUN.lastField = e.target;
  });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) S.hides += 1;
    else if (S.repo) poll();
    else patchList();
  });
  window.addEventListener("pageshow", () => patchList());
  // Rebuilding a select's options under the hand closes it, so a focused filter takes new choices when it lets go.
  document.addEventListener("focusout", (e) => {
    if (e.target.matches && e.target.matches("[data-rl=filter-repo], [data-rl=filter-project]")) setTimeout(syncFilters);
  });
  window.addEventListener("storage", (e) => {
    if (e.key && !e.key.startsWith("redline.seen.")) return;
    if (document.hidden) patchTitle();
    else patchList();
  });

  R.linkFiles((path, anchor, review) => blobUrl(path, review) + (anchor ? `#${anchor}` : ""));
  R.keepRunChoices((key, what) => (S.runChoices.get(key) || {})[what] || null);

  // The capture runs before the click or key that may mark something new.
  window.addEventListener("click", unmark, true);
  window.addEventListener("keydown", unmark, true);

  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[data-thread-link]");
    if (!a || !S.rv || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    const to = R.threadAddress(a.getAttribute("href"));
    // The entry left keeps its view, which Back brings back.
    history.replaceState(viewNow(), "");
    history.pushState(null, "", threadUrl(to.thread, to.message));
    openTarget(to);
  });

  window.addEventListener("popstate", (e) => {
    if (S.diagram) closeDiagram();
    if (!S.rv) return;
    unmark();
    const to = R.threadAddress(location.href);
    if (e.state && e.state.tab) showView(e.state);
    else if (to) openTarget(to);
  });

  // An entry that holds a view holds the one the page is left with, for a load that comes back to it.
  window.addEventListener("pagehide", () => {
    if (S.shown && history.state && history.state.tab) history.replaceState(viewNow(), "");
  });

  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[data-path], a[data-anchor]");
    // On the list a link of a row's note opens its own review, so the browser follows it.
    if (!a || !S.rv || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    if (a.dataset.path == null) showHeading(a.closest(".rl-md, .prose"), a.dataset.anchor);
    else openPath(a.dataset.path, a.dataset.anchor);
  });

  document.addEventListener("input", (e) => {
    if (e.target.matches && e.target.matches("[data-rl=filter-text]")) {
      F.q = e.target.value;
      writeFilters();
      syncFilters();
      renderLists();
      return;
    }
    if (e.target.matches && e.target.matches("[data-rl=project-input]")) {
      S.projectText = e.target.value;
      return;
    }
    const hook = e.target.dataset ? e.target.dataset.rl : null;
    if (hook === "wait-find") {
      const q = e.target.value.trim().toLowerCase();
      for (const item of document.querySelectorAll("[data-rl=wait-choice]")) item.hidden = !!q && !item.dataset.find.includes(q);
      return;
    }
    if (S.tdialog && ["new-title", "new-path", "new-project", "summary-text"].includes(hook)) {
      const d = S.tdialog;
      if (hook === "new-title") {
        d.title = e.target.value;
        const v = tasksNow();
        if (d.kind === "task-new" && !d.pathTyped && v.board) {
          d.path = T.taskPathFor(v.board.epic, d.title);
          document.querySelector("#overlay [data-rl=new-path]").value = d.path;
        }
      } else if (hook === "new-path") {
        d.path = e.target.value.trim();
        d.pathTyped = true;
      } else if (hook === "new-project") d.project = e.target.value;
      else d.text = e.target.value;
      syncTaskDialog();
      return;
    }
    if (hook === "note-text" && S.noteEdit) {
      S.noteEdit.text = e.target.value;
      syncNoteEditor();
      return;
    }
    if (hook === "run-version" && RUN.pick) {
      RUN.pick.typed = e.target.value;
      return;
    }
    if (hook === "key-input" && RUN.keyAsk) {
      RUN.keyAsk.typed = e.target.value;
      return;
    }
    const field = { "spec-name": "name", "spec-python": "python", "spec-requirements": "requirements" }[hook];
    if (field && RUN.spec) {
      RUN.spec[field] = e.target.value;
      return;
    }
    if (e.target.matches && e.target.matches("[data-rl=base-input]")) {
      S.baseText = e.target.value;
      const go = document.querySelector("[data-rl=base-confirm]");
      if (go) go.disabled = !canChangeBase();
      return;
    }
    const ta = e.target.closest && e.target.closest("textarea[data-key]");
    const c = ta && S.comp.get(ta.dataset.key);
    if (!c) return;
    c.text = ta.value;
    if (c.kind === "file" || c.kind === "desc") syncEditor(ta, c);
    else syncSubmit(ta, c);
  });

  document.addEventListener("keydown", (e) => {
    if (taking && e.key === "Escape") {
      e.preventDefault();
      endTaking(true);
      escaped = true;
      return;
    }
    if (S.diagram) {
      if (e.key === "Escape") closeDiagram();
      if (e.key === "Tab") {
        e.preventDefault();
        tabInDiagram(S.diagram, e.shiftKey);
      }
      return;
    }
    if (e.key === "Escape") {
      if (S.modal) ACT["modal-close"]();
      else if (S.menu) {
        const reviews = S.menu === "reviews";
        S.menu = null;
        renderChrome();
        if (reviews) focusMenuButton();
      } else if (S.tmenu) {
        S.tmenu = null;
        renderTaskMenu();
      } else if (S.task && S.tab === "tasks") ACT["task-close"]();
      return;
    }
    if (!S.rv) return;
    const typing = e.target.closest && e.target.closest("textarea, input, select, [contenteditable]");
    if (typing && e.key === "Enter" && e.target.matches("[data-rl=base-input]")) {
      e.preventDefault();
      changeBase();
      return;
    }
    if (typing && (e.ctrlKey || e.metaKey) && e.key === "Enter" && e.target.matches("[data-rl=note-text]")) {
      e.preventDefault();
      saveNote();
      return;
    }
    if (typing && e.key === "Enter" && e.target.dataset.rl in ENTER) {
      e.preventDefault();
      ENTER[e.target.dataset.rl](e.target);
      return;
    }
    // Rule 78: Shift Enter runs the block the caret is in, and anywhere else makes the line break it always made.
    if (typing && e.key === "Enter" && e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey && e.target.matches("textarea")) {
      const key = fieldTextKey(e.target);
      const index = key ? R.runBlockAt(e.target.value, e.target.selectionStart) : null;
      if (index != null) {
        e.preventDefault();
        runBlock(key, index);
        return;
      }
    }
    if (typing) {
      const ta = e.target.closest("textarea[data-key]");
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && ta && ta.dataset.key !== "summary") {
        e.preventDefault();
        submitComposer(ta.dataset.key);
      }
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey || S.modal) return;
    const keys = { n: ["change", 1], p: ["change", -1], j: ["thread", 1], k: ["thread", -1] };
    const m = keys[e.key];
    if (!m) return;
    e.preventDefault();
    navigate(m[0], m[1]);
  });

  // What Enter does in a field of the Tasks tab.
  const ENTER = {
    "add-task": (el) => {
      const v = tasksNow();
      const title = el.value.trim();
      if (!title || !v.board) return;
      el.value = "";
      openTaskDialog({ kind: "task-new", epic: v.board.epic.path, title, path: T.taskPathFor(v.board.epic, title), pathTyped: false }, "new-title");
    },
    "new-title": () => (S.tdialog && S.tdialog.kind === "task-new" ? confirmNewTask() : confirmNewEpic()),
    "new-path": () => (S.tdialog && S.tdialog.kind === "task-new" ? confirmNewTask() : confirmNewEpic()),
    "new-project": () => confirmNewEpic(),
    "pr-input": (el) => {
      const ref = el.value.trim();
      if (!T.PULL_REQUEST.test(ref)) {
        toast("A pull request is written as owner/repo#N.");
        return;
      }
      const t = taskOf(tasksNow(), el.dataset.path);
      if (t && t.requests.some((r) => r.raw === ref)) {
        toast(`${ref} is listed already.`);
        return;
      }
      el.value = "";
      changeTaskFile(el.dataset.path, (text) => T.changeList(text, "pull-requests", ref, true));
    },
    "wait-find": () => {
      const first = Array.from(document.querySelectorAll("[data-rl=wait-choice]")).find((item) => !item.hidden);
      if (first) first.click();
    },
    "run-version": () => addTyped(),
    "key-input": () => saveKey(),
    "spec-name": () => saveSpec(false, false),
    "spec-python": () => saveSpec(false, false),
  };

  const taskItem = (target) => (target.closest ? target.closest("[data-rl=task-item]") : null);
  document.addEventListener("dragstart", (e) => {
    const item = taskItem(e.target);
    if (!item || !item.draggable) return;
    S.drag = item.dataset.task;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", S.drag);
    item.classList.add("dragging");
  });
  document.addEventListener("dragover", (e) => {
    const item = S.drag && taskItem(e.target);
    if (!item) return;
    e.preventDefault();
    for (const el of document.querySelectorAll(".tk-item.over")) if (el !== item) el.classList.remove("over");
    item.classList.add("over");
  });
  document.addEventListener("dragend", () => {
    S.drag = null;
    for (const el of document.querySelectorAll(".tk-item.over, .tk-item.dragging")) el.classList.remove("over", "dragging");
  });
  document.addEventListener("drop", (e) => {
    const item = S.drag && taskItem(e.target);
    if (!item) return;
    e.preventDefault();
    const task = S.drag;
    S.drag = null;
    dropTask(task, item.dataset.task);
  });

  window.addEventListener("resize", () => {
    fitTopbar();
    document.querySelectorAll("[data-rl=file]").forEach(sizeSplit);
  });

  // The poll is the one place the pair is written: only a tab that stayed visible while it learned that it shows what
  // is current may write, so that an older tab never writes an older pair over a newer one.
  async function poll() {
    if (S.busy || document.hidden) return;
    if (!S.shown) {
      if (S.failed) recover();
      return;
    }
    const hides = S.hides;
    listRuns();
    try {
      const now = await getJson(`${apiUrl(S.repo, S.number)}/version`);
      if (S.busy) return;
      if (S.stale || shownOf(now, now.drafts) !== S.seen) {
        await queued(async () => {
          const shownBefore = shownState();
          await reload();
          if (shownState() !== shownBefore) rerender();
        });
      }
      if (!document.hidden && S.hides === hides && !S.stale) markSeen();
    } catch {
      // The next poll tries again; a server that is down for a moment loses the page nothing.
    }
  }

  const shownState = () => JSON.stringify([S.seen, S.files.map((f) => f.error || null), S.tasks && [S.tasks.head, S.tasks.error || null], composersOf("comment", () => true).map((c) => !!sitting(c))]);

  async function recover() {
    try {
      await queued(reload);
    } catch {
      return;
    }
    if (!S.failed) return;
    S.failed = false;
    firstRender();
  }

  function viewNow() {
    const scroll = scroller();
    return { tab: S.tab, top: scroll ? scroll.scrollTop : 0 };
  }

  function showView(view) {
    switchTab(view.tab);
    const scroll = scroller();
    if (scroll) scroll.scrollTop = view.top;
  }

  // A load that comes back to an entry of the history shows the view the entry holds.
  function firstRender() {
    renderReview();
    if (history.state && history.state.tab) showView(history.state);
    else {
      if (S.address) openPath(...S.address);
      if (S.target) openTarget(S.target);
    }
    poll();
    loadRuntimes().then(refreshAllGo);
  }

  let pushTimer = 0;
  function showPush(onlyShown) {
    const fresh = S.rv.commits.filter((c) => !S.visitShas.has(c.sha));
    const t = document.querySelector("[data-rl=toast]");
    if (!t || (onlyShown && !t.classList.contains("show"))) return;
    S.pushed = fresh.map((c) => c.sha);
    if (!fresh.length) {
      hidePush();
      return;
    }
    t.querySelector(".toast-msg").textContent = `${S.rv.review.author} pushed ${plural(fresh.length, "commit")}`;
    t.classList.add("show");
    clearTimeout(pushTimer);
    pushTimer = setTimeout(hidePush, 20000);
  }

  function hidePush() {
    clearTimeout(pushTimer);
    const t = document.querySelector("[data-rl=toast]");
    if (t) t.classList.remove("show");
  }

  function showPushed() {
    hidePush();
    if (S.modal) ACT["modal-close"]();
    if (S.tab !== "overview") switchTab("overview");
    const list = document.querySelector("[data-rl=commit-list]");
    const rows = S.pushed.map((sha) => list && list.querySelector(`[data-rl=commit][data-sha="${sha}"]`)).filter(Boolean);
    if (!rows.length) return;
    rows[rows.length - 1].scrollIntoView({ block: "nearest" });
    rows[0].scrollIntoView({ block: "nearest" });
    rows.forEach(flash);
  }

  async function start() {
    const to = R.threadAddress(location.href);
    const m = location.pathname.match(/^\/r\/([^/]+)\/(\d+)(?:\/blob\/(.+))?$/);
    if (!m && !to) {
      renderList();
      setInterval(pollListing, POLL_MS);
      try {
        await loadListing();
      } catch (err) {
        S.listNotice = err.message;
        renderLists();
      }
      return;
    }
    S.repo = to ? to.repo : decodeURIComponent(m[1]);
    S.number = to ? to.number : Number(m[2]);
    S.address = m && m[3] ? [R.decoded(m[3]), R.decoded(location.hash.slice(1))] : null;
    S.target = to;
    R.showReview({ repo: S.repo, number: S.number });
    setInterval(() => {
      poll();
      pollListing();
    }, POLL_MS);
    loadListing().catch(() => {});
    try {
      await reload();
      firstRender();
    } catch (err) {
      renderFailure(err);
    }
  }

  start();
})();
