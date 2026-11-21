(function () {
  "use strict";

  const R = window.Redline;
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
  const STATE = { open: "Open", merged: "Merged", closed: "Closed" };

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
    seen: null,
    stale: false,
    finish: null,
    finishError: null,
    baseText: "",
    baseError: null,
    baseSending: false,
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
    merge: svg('<circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="8" r="1.5"/><path d="M4.5 5v6M4.5 5c0 3 3 3 5.5 3"/>', 16),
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
  const baseRef = (ref) => `<code class="ref" data-rl="base" data-remote="${isRemote(ref)}"${isRemote(ref) ? ' title="A remote tracking branch, as the last fetch left it"' : ""}>${esc(shortRef(ref))}</code>`;
  const reviewUrl = (repo, n) => `/r/${encodeURIComponent(repo)}/${n}`;
  const apiUrl = (repo, n) => `/api/reviews/${encodeURIComponent(repo)}/${n}`;
  const blobUrl = (path) => `${reviewUrl(S.repo, S.number)}/blob/${path.split("/").map(encodeURIComponent).join("/")}`;
  const fileIndex = (path) => S.files.findIndex((f) => f.path === path);
  const fileOf = (path) => S.files.find((f) => f.path === path);
  const isMd = (f) => f.language === "markdown" && f.newText != null;
  const cssEsc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s);
  // A thread on the description has no path, so null names the description wherever a file path would go.
  const placeOf = (anchor) => (anchor && "path" in anchor ? anchor.path : null);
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
  function excerpt(body, max) {
    const t = (body || "")
      .replace(/```suggestion[\s\S]*?```/g, " (suggested change) ")
      .replace(/[`*_#>]/g, "")
      .replace(/\s+/g, " ")
      .trim();
    const n = max || 90;
    return t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t;
  }

  async function getJson(url, options) {
    const resp = await fetch(url, options);
    const body = await resp.json().catch(() => null);
    if (!resp.ok) throw new Error((body && body.error) || `${resp.status} ${resp.statusText}`);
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

  let toastTimer = 0;
  function toast(msg) {
    const t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("show"), 3200);
  }

  // Who wrote what: the server writes as the reviewer, every other author is an agent.
  const isHuman = (who) => who === S.rv.reviewer;
  function avatar(who, size) {
    const cls = size ? ` ${size}` : "";
    return isHuman(who) ? `<span class="av av-human${cls}" title="Reviewer">${esc(who.charAt(0))}</span>` : `<span class="av av-agent${cls}" title="Agent">${I.bot}</span>`;
  }
  const agentTag = (who) => (isHuman(who) ? "" : '<span class="tag tag-agent">Agent</span>');

  // A merged or closed review takes only messages, and no drafts.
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

  // An item's at is where it sits at the head the page shows, or null when its lines changed.
  function itemsFor(place) {
    const out = [];
    for (const t of S.rv.threads) {
      if (t.anchor && placeOf(t.anchor) === place) out.push({ kind: "thread", t, at: t.position && { side: t.anchor.side, endLine: t.position.endLine } });
    }
    for (const d of S.rv.drafts) {
      if (d.kind === "thread" && placeOf(d.anchor) === place) out.push({ kind: "draft", d, at: d.position && { side: d.anchor.side, endLine: d.position.endLine } });
    }
    for (const c of composersOf("comment", (x) => x.place === place)) out.push({ kind: "composer", c, at: inPlace(c) ? { side: c.anchor.side, endLine: c.anchor.endLine } : null });
    return out;
  }

  const composersOf = (kind, match) => Array.from(S.comp.values()).filter((c) => c.kind === kind && match(c));

  // An open composer keeps the commit and lines it was opened on; it sits by those line numbers only while the
  // text the page shows still holds those lines there.
  function inPlace(c) {
    const text = textOf(c.place, c.anchor.side);
    return text != null && R.anchorLines(text, c.anchor).join("\n") === c.lines.join("\n");
  }

  function itemHtml(it) {
    if (it.kind === "thread") return threadHtml(it.t);
    if (it.kind === "draft") return draftThreadHtml(it.d);
    return `<div class="new-wrap">${composerHtml(it.c)}</div>`;
  }

  function looseHtml(items, caption) {
    return items.length ? `<div class="unplaced"><div class="unplaced-cap">${caption}</div>${items.map(itemHtml).join("")}</div>` : "";
  }

  function draftTools(id) {
    return `<span class="grow"></span><button type="button" class="btn xs" data-act="draft-edit" data-id="${esc(id)}">Edit</button><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(id)}">Delete</button>`;
  }

  function msgHtml(m, o) {
    const when = o.draft ? '<span class="lbl lbl-draft">Draft</span>' : `<time datetime="${esc(m.at)}" title="${esc(fmtDate(m.at))}">${R.relTime(m.at)}</time>`;
    const body = R.renderBody(m.body, o.lines || [], { canApply: o.canApply, applied: o.applied, doc: o.doc });
    const mi = o.index == null ? "" : ` data-mi="${o.index}"`;
    return `<div class="msg ${isHuman(m.author) ? "human" : "agent"}${o.draft ? " pending" : ""}"${mi}>${avatar(m.author)}<div class="msg-main"><div class="msg-head"><span class="who">${esc(m.author)}</span>${agentTag(m.author)}${when}${o.tools || ""}</div><div class="msg-body prose">${body}</div></div></div>`;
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
    return `<div class="od-src"><div class="od-cap">Written on ${a.side === "old" ? "old " : ""}${lineWords(a.startLine, a.endLine)} at <code>${esc(short(a.commit))}</code>. ${what}</div>${rows}</div>`;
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

  function threadHtml(t) {
    const resolved = t.state === "resolved";
    const open = S.threadOpen.has(t.id) ? S.threadOpen.get(t.id) : !resolved;
    const replies = draftsOn(t.id, ["reply"]);
    const pendingState = draftsOn(t.id, ["resolve", "reopen", "apply"]);
    const lines = firstEvent(t).lines || [];
    const at = t.position || t.anchor;
    const labels = [];
    if (t.outdated) labels.push('<span class="lbl lbl-outdated">Outdated</span>');
    if (resolved) labels.push(`<span class="lbl lbl-resolved">${I.check}Resolved</span>`);
    if (replies.length) labels.push(`<span class="lbl lbl-draft">${plural(replies.length, "draft reply", "draft replies")}</span>`);
    for (const d of pendingState) labels.push(`<span class="lbl lbl-draft">${{ resolve: "Resolve", reopen: "Reopen", apply: "Apply" }[d.kind]} drafted</span>`);
    if (t.events.some((e) => e.type === "apply")) labels.push(`<span class="lbl lbl-applied">${I.check}Suggestion applied</span>`);
    const first = messagesOf(t)[0];
    const sum = open || !first ? "" : `<span class="th-sum"><b>${esc(first.author)}</b> ${esc(excerpt(first.body))}</span><span class="th-n">${plural(messagesOf(t).length, "message")}</span>`;
    const head = `<button type="button" class="th-head" data-act="toggle-thread" data-id="${t.id}" aria-expanded="${open}">${open ? I.down : I.right}<span class="th-loc">${locLabel(t.anchor.side, at.startLine, at.endLine)}</span>${labels.join("")}${sum}</button>`;
    const attrs = `data-rl="thread" data-thread="${t.id}"${t.position ? ` data-line="${t.position.endLine}"` : ""}${t.outdated ? ' data-outdated="true"' : ""} data-nav-thread id="thread-${t.id}"`;
    const cls = `thread${resolved ? " resolved" : ""}${t.outdated ? " outdated" : ""}${open ? "" : " collapsed"}`;
    if (!open) return `<div class="${cls}" ${attrs}>${head}</div>`;
    let index = -1;
    const events = t.events
      .map((e) => {
        if (e.type !== "message") return ["resolve", "reopen", "apply"].includes(e.type) ? stateEventHtml(e) : "";
        index += 1;
        const state = applyState(t, index, e.body);
        return msgHtml(e, { lines, index, canApply: state === "open", applied: state === "applied", doc: placeOf(t.anchor) });
      })
      .join("");
    const drafted = replies
      .map((d) => {
        const c = S.comp.get(`draft:${d.id}`);
        if (c) return `<div class="msg-edit">${composerHtml(c)}</div>`;
        return msgHtml({ author: S.rv.reviewer, body: d.body }, { lines, draft: true, tools: draftTools(d.id), doc: placeOf(t.anchor) });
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
    return `<div class="${cls}" ${attrs}>${head}${t.outdated ? outdatedHtml(t) : ""}<div class="th-msgs">${events}${drafted}${drafts}${kept}</div><div class="th-foot${rc ? " has-cmp" : ""}">${reply}${toggle}</div></div>`;
  }

  // The anchor and lines a draft's suggestions replace: a drafted thread's own while it is current, and a drafted
  // reply's thread's, as for a reply not drafted.
  function draftContext(d) {
    if (d.kind === "thread") return readable(d) ? { anchor: Object.assign({}, d.anchor, d.position), lines: R.anchorLines(textOf(placeOf(d.anchor), d.anchor.side), d.position) } : { anchor: d.anchor, lines: d.lines || [] };
    const t = threadById(d.thread);
    return t && t.anchor && t.position ? { anchor: Object.assign({}, t.anchor, t.position), lines: firstEvent(t).lines || [] } : { anchor: null, lines: [] };
  }

  function draftThreadHtml(d) {
    const c = S.comp.get(`draft:${d.id}`);
    const at = d.position || d.anchor;
    const note = d.position ? "New thread, held until you post" : `New thread on ${lineWords(d.anchor.startLine, d.anchor.endLine)} at <code>${esc(short(d.anchor.commit))}</code>, which have changed since`;
    const head = `<div class="th-head static"><span class="th-loc">${locLabel(d.anchor.side, at.startLine, at.endLine)}</span><span class="lbl lbl-draft">Draft</span><span class="th-note">${note}</span></div>`;
    const lines = draftContext(d).lines;
    const body = c ? `<div class="msg-edit">${composerHtml(c)}</div>` : `<div class="th-msgs">${msgHtml({ author: S.rv.reviewer, body: d.body }, { lines, draft: true, tools: draftTools(d.id), doc: placeOf(d.anchor) })}</div>`;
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
    if (d && d.kind === "thread") return placeOf(d.anchor);
    const t = threadById(c.thread || (d && d.thread));
    return t ? placeOf(t.anchor) : null;
  }

  function composerHtml(c) {
    const k = esc(c.key);
    const tab = (id, label) => `<button type="button" class="cmp-tab${c.tab === id ? " on" : ""}" data-act="cmp-tab" data-key="${k}" data-tab="${id}">${label}</button>`;
    const suggest = suggestLines(c) ? `<button type="button" class="btn xs ghost" data-act="cmp-suggest" data-key="${k}" title="Insert a suggestion block with the anchored lines">${I.suggest}Suggest change</button>` : "";
    const ctx = c.kind === "comment" ? quoteHtml(c) : "";
    const rows = Math.min(Math.max(c.text.split("\n").length + 1, c.kind === "summary" ? 4 : 5), 16);
    const preview = c.text.trim() ? R.renderBody(c.text, suggestLines(c) || [], { doc: commentDoc(c) }) : '<p class="muted">Nothing to preview.</p>';
    const area = c.tab === "preview" ? `<div class="cmp-preview prose">${preview}</div>` : `<textarea class="cmp-text" data-key="${k}" rows="${rows}" placeholder="${placeholderFor(c)}">${esc(c.text)}</textarea>`;
    const cancel = `<button type="button" class="btn" data-act="cmp-cancel" data-key="${k}"${c.key === "conv" && !c.text ? " hidden" : ""}>${c.key === "conv" ? "Clear" : "Cancel"}</button>`;
    const foot =
      c.kind === "summary"
        ? ""
        : `<div class="cmp-foot"><span class="cmp-hint">${hintFor(c)}</span><span class="grow"></span>${cancel}<button type="button" class="btn primary" data-act="cmp-submit" data-rl="composer-submit" data-key="${k}"${canSubmit(c) ? "" : " disabled"}>${submitLabel(c)}</button></div>`;
    const scratch = modeNow() === "scratch" || c.kind === "draft" ? " scratch" : "";
    return `<div class="composer kind-${c.kind}${scratch}" data-rl="composer" data-key="${k}"><div class="cmp-tabs">${tab("write", "Write")}${tab("preview", "Preview")}<span class="grow"></span>${suggest}</div>${ctx}${area}${foot}</div>`;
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

  // A fold that holds a thread opens, so that no thread hides in it.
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
    const opened = S.expanded.get(file.path) || new Set();
    const wanted = (g) => opened.has(g) || (gaps[g] || []).some((r) => items.some((it) => it.at && R.rowMatchesAnchor(r, it.at)));
    const out = [];
    for (const r of R.fileRows(file, "hunks")) {
      if (r.type !== "hunk") {
        out.push(r);
        continue;
      }
      const gap = gaps[r.hunk] || [];
      if (gap.length && wanted(r.hunk)) out.push(...gap);
      else out.push(Object.assign({}, r, { gap: r.hunk, hidden: gap.length }));
    }
    if (gaps[last].length) {
      if (wanted(last)) out.push(...gaps[last]);
      else out.push({ type: "hunk", trailing: true, gap: last, hidden: gaps[last].length, oldNo: null, newNo: null, text: "" });
    }
    return out;
  }

  function hunkHtml(file, r, cols) {
    const more = (label) => `<button type="button" class="link hmore" data-act="expand" data-path="${esc(file.path)}" data-gap="${r.gap}">${I.unfold}${label}</button>`;
    if (r.trailing) return `<tr class="hunk"><td class="code" colspan="${cols}">${more(`Show the last ${plural(r.hidden, "line")}`)}</td></tr>`;
    const h = file.hunks[r.hunk];
    const range = `@@ -${h.oldStart},${h.oldLines} +${h.newStart},${h.newLines} @@`;
    return `<tr class="hunk"><td class="code" colspan="${cols}">${r.hidden ? more(`Show ${plural(r.hidden, "line")} above`) : ""}<span class="hrange">${range}</span><span class="hctx">${esc(h.header || "")}</span></td></tr>`;
  }

  // A thread on the old side sits on removed lines, so only their numbers start one; and only on an open review.
  function numCell(side, row, cls) {
    const n = side === "old" ? row.oldNo : row.newNo;
    if (n == null) return `<td class="num${cls}"></td>`;
    const act = finished() ? "" : ' data-act="line"';
    const hook = side === "new" || row.type === "del" ? ` data-rl="line"${act} data-side="${side}" data-line="${n}"` : "";
    const plus = hook && act ? `<button type="button" class="ln-plus" data-rl="line-plus" tabindex="-1" title="Comment on this line; shift click another line to take the lines between too">+</button>` : "";
    return `<td class="num${cls}"${hook}>${n}${plus}</td>`;
  }
  function marker(row) {
    return row.type === "add" ? "+" : row.type === "del" ? "-" : "";
  }
  function selected(sel, side, n) {
    return !!sel && sel.side === side && n != null && n >= sel.startLine && n <= sel.endLine;
  }

  // The split's source shows one number, the old one on a removed line, and names the new side line a row shows.
  function uniRow(file, r, start, sel, compact) {
    const on = selected(sel, "old", r.oldNo) || selected(sel, "new", r.newNo);
    const nums = compact ? numCell(r.type === "del" ? "old" : "new", r, "") : numCell("old", r, "") + numCell("new", r, "");
    const line = compact && r.type !== "del" && r.newNo != null ? ` data-new="${r.newNo}"` : "";
    return `<tr class="ln ${r.type}${on ? " sel" : ""}"${line}${start ? " data-nav-change" : ""}>${nums}<td class="code"><span class="mk">${marker(r)}</span>${R.rowHtml(file, r) || " "}</td></tr>`;
  }

  function sbsRow(file, p, start, sel) {
    const cell = (row, side) => {
      if (!row) return '<td class="num empty"></td><td class="code empty"></td>';
      const on = selected(sel, side, side === "old" ? row.oldNo : row.newNo) ? " sel" : "";
      return `${numCell(side, row, ` ${row.type}${on}`)}<td class="code ${row.type}${on}"><span class="mk">${marker(row)}</span>${R.rowHtml(file, row, side) || " "}</td>`;
    };
    return `<tr class="ln pair"${start ? " data-nav-change" : ""}>${cell(p.left, "old")}${cell(p.right, "new")}</tr>`;
  }

  function diffHtml(file, rows, layout, items) {
    const sbs = layout === "sbs";
    const compact = layout === "compact";
    const cols = sbs ? 4 : compact ? 2 : 3;
    const sel = S.comp.get(newKey(file.path));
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
      out.push(sbs ? sbsRow(file, r, start, sel && sel.anchor) : uniRow(file, r, start, sel && sel.anchor, compact));
      prev = r.change;
      emit(sbs ? [r.left, r.right] : [r]);
    }
    const colg = sbs ? '<col class="c-num"><col><col class="c-num"><col>' : compact ? '<col class="c-num"><col>' : '<col class="c-num"><col class="c-num"><col>';
    const outdated = items.filter((it) => !it.at);
    const unseen = items.filter((it) => it.at && !placed.has(it));
    return `${looseHtml(outdated, "On lines that have changed since")}${looseHtml(unseen, "On lines this view does not show")}<table class="diff ${layout}"><colgroup>${colg}</colgroup><tbody>${out.join("")}</tbody></table>`;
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
    return mermaidScript.then(() => R.renderMermaid(root, false)).catch(() => {});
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
  function blockAtHeight(root, y) {
    if (Array.from(root.querySelectorAll(".flow-items")).some((el) => spans(el, y))) return null;
    let found = null;
    let near = null;
    for (const block of root.querySelectorAll("[data-ls]")) {
      if (spans(block, y)) found = block;
      else if (spans(block, y, HOVER_BAND)) near = block;
    }
    return found || near;
  }

  // Rendered text with its threads after their blocks; in a split, where the threads sit in the source beside it,
  // with a badge by each block that has threads, and the changes left to the source rows to step through.
  function mountMarkdown(inner, text, place, rows, split) {
    if (inner._ro) inner._ro.disconnect();
    inner.innerHTML = '<div class="gutter"></div>';
    const root = R.renderMarkdown(text, place);
    root.dataset.place = place == null ? "" : place;
    inner.appendChild(root);
    if (rows) {
      R.markBlocks(root, rows);
      if (!split) for (const el of root.querySelectorAll(".rl-block-added, .rl-block-changed")) el.setAttribute("data-nav-change", "");
    }
    const items = itemsFor(place).filter((it) => !split || it.kind !== "composer");
    const groups = new Map();
    const loose = [];
    for (const it of items) {
      const block = it.at && R.blockForLine(root, renderedLine(it.at, rows));
      if (!block) {
        loose.push(it);
        continue;
      }
      if (!groups.has(block)) groups.set(block, []);
      groups.get(block).push(it);
    }
    if (!split) {
      for (const [block, list] of groups) placeAfter(block, list.map(itemHtml).join(""));
      if (loose.length) root.insertAdjacentHTML("afterbegin", `<div class="flow-items">${looseHtml(loose, "On lines that have changed since")}</div>`);
    }
    const tool = document.createElement("div");
    tool.className = "hovertool";
    inner.appendChild(tool);
    inner.addEventListener("mousemove", (e) => {
      if (tool.contains(e.target) || finished()) return;
      const b = blockAtHeight(root, e.clientY);
      if (!b) {
        tool.classList.remove("show");
        return;
      }
      const [ls, le] = R.lineRange(b);
      const view = (inner.closest(".split-pane") || scroller() || document.documentElement).getBoundingClientRect();
      tool.style.top = `${Math.round(Math.max(b.getBoundingClientRect().top, view.top) - inner.getBoundingClientRect().top)}px`;
      tool.style.left = `${root.offsetLeft - 52}px`;
      tool.innerHTML = `<button type="button" class="ht-btn primary" data-act="block-comment" data-place="${place == null ? "" : esc(place)}" data-desc="${place == null}" data-from="${ls}" data-to="${le}" title="Comment on ${lineWords(ls, le)}">${I.plus}</button>`;
      tool.classList.add("show");
    });
    inner.addEventListener("mouseleave", () => tool.classList.remove("show"));
    const layout = () => layoutGutter(inner, root, split ? groups : null);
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
        ctr.push(seg("layout", p, [["unified", "Unified"], ["sbs", "Side by side"]], layoutOf(f)));
        ctr.push(seg("extent", p, [["hunks", "Changes"], ["full", "Full file"]], extentOf(f)));
      }
    }
    if (!closed && !finished() && isMd(f)) {
      const editing = S.comp.get(`file:${f.path}`);
      ctr.push(`<button type="button" class="btn sm" data-act="edit-file" data-rl="edit-file" data-path="${p}" title="Edit the file; the change waits as a pending edit until the agent takes it in">${I.pencil}${editing && editing.text !== editing.base ? "Continue editing" : "Edit"}</button>`);
    }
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
    const applying = S.rv.drafts.filter((d) => d.kind === "apply" && placeOf((threadById(d.thread) || {}).anchor) === path).length;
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
      return `<div class="thread editcard" data-rl="pending-edit" data-edit="${esc(e.id)}"><div class="th-head static"><span class="lbl lbl-edit">${I.pencil}Edit by ${esc(e.author)}</span><span class="th-note">${finished() ? `Never taken in: the review is ${esc(S.rv.review.state)}` : "Pending: the agent takes it in with redline pull"}</span><span class="grow"></span>${tools}</div>${patchHtml(e.patch)}</div>`;
    });
    for (const d of S.rv.drafts.filter((x) => x.kind === "withdraw" && editOf(x.edit).path === path && editOf(x.edit).state !== "pending")) {
      boxes.push(`<div class="thread editcard draft" data-rl="withdraw-draft" data-draft="${esc(d.id)}"><div class="th-head static"><span class="lbl lbl-draft">Draft</span><span class="th-note">A withdraw of an edit that is ${esc(editOf(d.edit).state)} now; posting it changes nothing</span><span class="grow"></span><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div></div>`);
    }
    for (const d of drafted) {
      const edit = `<button type="button" class="btn xs" data-act="edit-file" data-path="${esc(path)}">Edit</button>`;
      boxes.push(`<div class="thread editcard draft" data-rl="edit-draft" data-draft="${esc(d.id)}"><div class="th-head static"><span class="lbl lbl-draft">Draft</span><span class="th-note">An edit of the whole file at <code>${esc(short(d.commit))}</code>, held until you post</span><span class="grow"></span>${edit}<button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div>${d.patch ? patchHtml(d.patch) : ""}</div>`);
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
    if (note) body.innerHTML = editsHtml(f.path) + note + looseHtml(items, "Threads on this file");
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

  function topbarHtml() {
    const brand = `<a class="brand" href="/">${LOGO}<span>redline</span></a>`;
    const rv = S.rv;
    if (!rv) return `<header class="topbar">${brand}</header>`;
    const others = S.listing.reviews.filter((r) => r.state === "open" || (r.repo === S.repo && r.number === S.number));
    const menu =
      S.menu === "switcher"
        ? `<div class="menu sw-menu">${others
            .map((r) => {
              const on = r.repo === S.repo && r.number === S.number;
              return `<a class="sw-item${on ? " on" : ""}" href="${reviewUrl(r.repo, r.number)}"><span class="sw-t">${esc(r.title)}</span><span class="sw-m"><span class="repo">${esc(r.repo)}</span><code>${esc(r.branch)}</code><span>${plural(r.openThreads, "open thread")}</span></span></a>`;
            })
            .join("")}</div>`
        : "";
    const switcher = `<div class="switcher"><button type="button" class="sw-btn" data-act="toggle-switcher" aria-expanded="${S.menu === "switcher"}" title="Switch review"><span class="repo">${esc(S.repo)}</span><span class="sw-title">${esc(rv.review.title)}</span>${I.down}</button>${menu}</div>`;
    const change = finished() ? "" : `<button type="button" class="btn xs" data-act="open-base" data-rl="change-base" title="Review the branch against another base">Change base</button>`;
    const refs = `<div class="refs" title="The branch under review merges into its base">${I.branch}${baseRef(rv.review.base)}${I.left}<code class="ref">${esc(rv.review.branch)}</code>${change}</div>`;
    const modeBtn = (m, label, title) => `<button type="button" class="${S.mode === m ? "on" : ""}" data-act="set-mode" data-val="${m}" data-mode="${m}" title="${title}">${label}</button>`;
    const mode = `<div class="mode" data-rl="mode"><span class="mode-l">Comments</span><div class="seg">${modeBtn("scratch", "Scratch", "Everything you do is a draft until Post all")}${modeBtn("direct", "Direct", "Everything you do posts at once")}</div></div>`;
    const n = rv.drafts.length;
    const post = `<button type="button" class="btn primary post" data-act="open-post" data-rl="post-all" title="Post your drafts together, with a summary and a verdict">Post all<span class="post-n${n ? "" : " zero"}">${n}</span></button>`;
    const done = `<span class="mode-note" data-rl="finished">${STATE[rv.review.state]}: messages post at once</span>`;
    return `<header class="topbar">${brand}${switcher}${refs}<span class="grow"></span>${finished() ? done : mode + post}</header>`;
  }

  function prheadHtml() {
    const rv = S.rv;
    const menu =
      S.menu === "commits"
        ? `<div class="menu commits-menu">${rv.commits.map((c) => `<div class="cm"><code>${esc(short(c.sha))}</code><span class="cm-s">${esc(c.subject)}</span><time title="${esc(fmtDate(c.at))}">${R.relTime(c.at)}</time></div>`).join("")}</div>`
        : "";
    const open = openThreads().length;
    const drafts = rv.drafts.length;
    return `<section class="prhead"><h1>${esc(rv.review.title)} <span class="num">#${S.number}</span></h1><div class="prmeta">${stateHtml(rv.review.state)}<span class="by"><span class="av av-agent xs">${I.bot}</span><b>${esc(rv.review.author)}</b><span class="tag tag-agent">Agent</span><span>opened this review</span><time title="${esc(fmtDate(rv.review.opened))}">${R.relTime(rv.review.opened)}</time></span><span class="dot"></span><span class="commits"><button type="button" class="link" data-act="toggle-commits" aria-expanded="${S.menu === "commits"}">${I.commit}${plural(rv.commits.length, "commit")}</button>${menu}</span><span class="dot"></span><span>${plural(S.files.length, "file")} changed</span><span class="dot"></span><span class="mc"><b>${open}</b> open ${open === 1 ? "thread" : "threads"}</span><span class="mc${drafts ? " has" : ""}"><b>${drafts}</b> ${drafts === 1 ? "draft" : "drafts"}</span></div></section>`;
  }

  function tabsHtml() {
    const files = S.tab === "files";
    const tree = files && !S.treeOpen ? `<button type="button" class="btn sm" data-act="toggle-tree" title="Show the file tree">${I.sidebar}File tree</button>` : "";
    const group = (kind, label, keys) =>
      `<div class="navgrp"><span class="nav-l">${label}</span><button type="button" class="icon-btn" data-act="nav" data-kind="${kind}" data-dir="-1" title="Previous ${label.toLowerCase()} (${keys[0]})">${I.up}</button><button type="button" class="icon-btn" data-act="nav" data-kind="${kind}" data-dir="1" title="Next ${label.toLowerCase()} (${keys[1]})">${I.dn}</button><span class="keys"><kbd>${keys[0]}</kbd><kbd>${keys[1]}</kbd></span></div>`;
    const nav = `<div class="nav">${tree}${files ? group("change", "Change", ["p", "n"]) : ""}${group("thread", "Thread", ["k", "j"])}<span id="navpos" class="navpos"></span></div>`;
    const tab = (id, label) => `<button type="button" class="tab${S.tab === id ? " on" : ""}" data-act="tab" data-rl="tab" data-tab="${id}">${label}</button>`;
    return `<nav class="tabs"><div class="tabs-l">${tab("overview", "Overview")}${tab("files", `Files changed<span class="cnt">${S.files.length}</span>`)}</div>${nav}</nav>`;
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
    const md = R.renderMarkdown(d.text);
    md.dataset.place = `draft:${d.id}`;
    return md.outerHTML;
  }

  const editorPreview = (c) => (c.text.trim() ? `<div class="rl-md">${R.renderMarkdownPlain(c.text, c.path)}</div>` : '<p class="muted">Nothing to preview.</p>');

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
    if (b.data.language === "markdown") return `<div class="rl-md">${R.renderMarkdownPlain(b.data.text, b.path)}</div>`;
    return `<div class="rl-md"><pre class="rl-code"><code class="hljs">${R.highlightLines(b.data.text, b.data.language).join("\n")}</code></pre></div>`;
  }

  function blobModalHtml() {
    const b = S.blob;
    const at = b.data ? `<span class="muted">read only, at <code>${esc(short(b.data.head))}</code></span>` : "";
    return `<div class="modal-back" data-act="modal-bg"><div class="modal wide" role="dialog" aria-modal="true" aria-label="${esc(b.path)}" data-rl="blob" data-path="${esc(b.path)}"><header class="modal-head"><h2><code>${esc(b.path)}</code></h2>${at}<button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${blobHtml(b)}</div></div></div>`;
  }

  // What holds back a merge or a close: drafts, which the server refuses them for, and text typed but not saved.
  function finishHeld() {
    const n = S.rv.drafts.length;
    if (n) return `Post or drop your ${plural(n, "draft")} first.`;
    const typed = Array.from(S.comp.values()).filter((c) => (c.base == null ? c.text.trim() : c.text !== c.base));
    if (typed.length === 1 && typed[0].kind === "summary") return "Post or discard the summary you wrote for Post all first.";
    return typed.length ? "Send, save or cancel the text you are writing first." : "";
  }

  // A base that is a remote tracking branch moves only with a fetch, so the server refuses to merge into it.
  function baseRefused() {
    const base = S.rv.review.base;
    return isRemote(base) ? `Merge is not offered: the base <code>${esc(shortRef(base))}</code> is a remote tracking branch, which redline cannot move. Merge upstream and close the review, or change its base to a local branch.` : "";
  }

  // Merge waits for the edits of Evert's that the agent has not taken in; Close does not.
  function editsWaiting() {
    const n = S.rv.edits.filter((e) => e.state === "pending").length;
    const them = n === 1 ? "it" : "them";
    return n ? `Merge waits for ${plural(n, "edit")} of yours: withdraw ${them}, or have the agent take ${them} in with <code>redline pull</code>. Closing leaves ${them} out.` : "";
  }

  const summaryTyped = () => !!(S.comp.get("summary") && S.comp.get("summary").text.trim());

  function finishHtml() {
    const rv = S.rv;
    const state = rv.review.state;
    if (state === "merged") return `<section class="finish done merged" data-rl="finish">${I.merge}<div><b>Merged</b> into ${baseRef(rv.review.base)} as <code>${esc(short(rv.review.mergeCommit))}</code>. The review takes only messages now, and they post at once.</div></section>`;
    if (state !== "open") return `<section class="finish done" data-rl="finish">${I.x}<div><b>Closed</b> without merging. The review takes only messages now, and they post at once.</div></section>`;
    const held = finishHeld();
    const waits = baseRefused() || editsWaiting();
    const error = S.finishError ? `<p class="notice fail" data-rl="finish-error">${esc(S.finishError)}</p>` : "";
    const confirm = { merge: `Merge <code class="ref">${esc(rv.review.branch)}</code> into ${baseRef(rv.review.base)} now?`, close: "Close the review without merging?" }[S.finish];
    const actions = confirm
      ? `<span class="fin-q">${confirm}</span><span class="grow"></span><button type="button" class="btn" data-act="finish-cancel">Cancel</button><button type="button" class="btn ${S.finish === "merge" ? "primary" : "danger"}" data-act="finish-confirm" data-rl="finish-confirm"${held || (S.finish === "merge" && waits) ? " disabled" : ""}>${S.finish === "merge" ? "Confirm merge" : "Close review"}</button>`
      : `<span class="grow"></span><button type="button" class="btn" data-act="finish-start" data-val="close" data-rl="close"${held ? " disabled" : ""}>Close without merging</button><button type="button" class="btn primary" data-act="finish-start" data-val="merge" data-rl="merge"${held || waits ? " disabled" : ""}>${I.merge}Merge</button>`;
    const what = `Merging makes one merge commit of <code class="ref">${esc(rv.review.branch)}</code> into ${baseRef(rv.review.base)}, titled “${esc(rv.review.title)}”. The branch stays for the agent to clean up, and pushing ${baseRef(rv.review.base)} is your own step.`;
    const left = waits ? `<p class="notice" data-rl="${baseRefused() ? "finish-base" : "finish-pending"}">${waits}</p>` : "";
    return `<section class="finish" data-rl="finish"><h3 class="fin-h">${I.merge}Merge or close</h3><p class="fin-p">${what}</p>${held ? `<p class="notice" data-rl="finish-held">${held}${summaryTyped() ? ' <button type="button" class="btn xs" data-act="summary-discard" data-rl="summary-discard">Discard the summary</button>' : ""}</p>` : ""}${left}${error}<div class="fin-actions">${actions}</div></section>`;
  }

  function tlMsgHtml(m, o) {
    const when = o && o.draft ? '<span class="lbl lbl-draft">Draft</span>' : `<time title="${esc(fmtDate(m.at))}">${R.relTime(m.at)}</time>`;
    const keep = o && o.keep ? ` data-keep="${esc(o.keep)}"` : "";
    return `<div class="tl-item ${isHuman(m.author) ? "human" : "agent"}${o && o.draft ? " pending" : ""}"${keep}>${avatar(m.author, "lg")}<div class="tl-card"><div class="tl-head"><span class="who">${esc(m.author)}</span>${agentTag(m.author)}<span class="muted">commented</span>${when}${(o && o.tools) || ""}</div><div class="tl-body prose">${R.renderBody(m.body, [], {})}</div></div></div>`;
  }

  function verdictHtml(e, keep) {
    const ok = e.verdict === "approve";
    const ev = `<div class="tl-event" data-keep="${keep}"><span class="ev-ic${ok ? " ok" : ""}">${ok ? I.check : I.comment}</span><span><b>${esc(e.author)}</b> ${ok ? "approved these changes" : "reviewed"}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
    return ev + (e.summary ? tlMsgHtml({ author: e.author, at: e.at, body: e.summary }, { keep: `${keep}s` }) : "");
  }

  function baseEventHtml(e, keep) {
    return `<div class="tl-event" data-keep="${keep}" data-rl="base-event"><span class="ev-ic">${I.branch}</span><span><b>${esc(e.author)}</b> changed the base from ${baseRef(e.from)} to ${baseRef(e.to)}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
  }

  function convHtml() {
    const t = threadById(CONVERSATION);
    const shown = { message: (e, k) => tlMsgHtml(e, { keep: k }), verdict: verdictHtml, base: baseEventHtml };
    const items = (t ? t.events : []).map((e, i) => (shown[e.type] ? shown[e.type](e, `m${i}`) : "")).join("");
    const drafts = draftsOn(CONVERSATION, ["reply"])
      .map((d) => {
        const c = S.comp.get(`draft:${d.id}`);
        if (c) return `<div class="tl-item human pending">${avatar(S.rv.reviewer, "lg")}<div>${composerHtml(c)}</div></div>`;
        return tlMsgHtml({ author: S.rv.reviewer, body: d.body }, { draft: true, tools: draftTools(d.id), keep: `d${d.id}` });
      })
      .join("");
    const c = composer("conv", { kind: "conv", thread: CONVERSATION });
    const kept = composersOf("conv", (x) => x !== c)
      .map((x) => `<div class="tl-item human pending">${avatar(S.rv.reviewer, "lg")}<div>${composerHtml(x)}</div></div>`)
      .join("");
    return `<h2 class="sec-h">Conversation</h2><div class="timeline" data-rl="thread" data-thread="${CONVERSATION}">${items}${drafts}${kept}<div class="tl-item tl-new">${avatar(S.rv.reviewer, "lg")}<div>${composerHtml(c)}</div></div></div>`;
  }

  function sideHtml() {
    const rv = S.rv;
    const n = rv.drafts.length;
    const modeText = S.mode === "scratch" ? "Scratch mode: what you do stays a draft until you post it all together." : "Direct mode: what you do posts at once.";
    const commits = rv.commits.map((c) => `<li class="s-commit"><code>${esc(short(c.sha))}</code><span>${esc(c.subject)}</span><time title="${esc(fmtDate(c.at))}">${R.relTime(c.at)}</time></li>`).join("");
    const files = S.files
      .map((f) => `<li><button type="button" class="s-file" data-act="goto-file" data-path="${esc(f.path)}" title="${esc(f.path)}"><span class="st st-${esc(f.status)}">${esc(f.status)}</span><span class="s-fn">${esc(baseName(f.path))}</span><span class="a">+${f.additions}</span>${f.deletions ? `<span class="d">${MINUS}${f.deletions}</span>` : ""}</button></li>`)
      .join("");
    const open = openThreads();
    const threads = open
      .map((t) => {
        const where = t.anchor.path == null ? "Description" : baseName(t.anchor.path);
        const at = t.position || t.anchor;
        const last = messagesOf(t).pop();
        return `<li><button type="button" class="s-thread" data-act="goto-thread" data-id="${t.id}"><span class="s-loc">${esc(where)}<span class="muted">${t.outdated ? "outdated" : `${t.anchor.side === "old" ? "old " : ""}${lineWords(at.startLine, at.endLine)}`}</span></span><span class="s-ex">${esc(excerpt(last ? last.body : "", 84))}</span></button></li>`;
      })
      .join("");
    const resolved = rv.threads.filter((t) => t.id !== CONVERSATION).length - open.length;
    const yours = finished()
      ? `<p class="side-p">The review is ${esc(rv.review.state)}: it takes only messages, and they post at once.</p>`
      : `<p class="side-p">${modeText}</p><div class="side-row"><span class="mc${n ? " has" : ""}"><b>${n}</b> ${n === 1 ? "draft" : "drafts"} waiting</span><button type="button" class="btn sm" data-act="open-post">Post all</button></div>`;
    return `<section class="side-sec"><h3 class="side-h">Your review</h3>${yours}</section><section class="side-sec"><h3 class="side-h">Open threads <span class="muted">${open.length} open, ${resolved} resolved</span></h3><ul class="side-list">${threads || '<li class="muted">None open.</li>'}</ul></section><section class="side-sec"><h3 class="side-h">Commits</h3><ul class="side-list">${commits || '<li class="muted">None.</li>'}</ul></section><section class="side-sec"><h3 class="side-h">Files changed</h3><ul class="side-list">${files || '<li class="muted">None.</li>'}</ul></section>`;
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
    if (!t || !t.anchor) return d.thread;
    const at = t.position || t.anchor;
    return `${t.anchor.path == null ? "Description" : baseName(t.anchor.path)}, ${t.outdated ? "outdated" : lineWords(at.startLine, at.endLine)}`;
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
    return !unsavedDrafts().length && (S.rv.drafts.length > 0 || S.verdict === "approve" || !!(c && c.text.trim()));
  }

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
    const intro = `${held}<p class="muted">${n ? `${plural(n, "draft")} will post together, in one commit:` : "No drafts. You can still post a summary or approve."}</p>`;
    const verdict = (v, title, text) => `<button type="button" class="verdict${S.verdict === v ? " on" : ""}" role="radio" aria-checked="${S.verdict === v}" data-act="verdict" data-val="${v}" data-rl="verdict" data-verdict="${v}"><span class="radio"></span><span><b>${title}</b><span class="muted">${text}</span></span></button>`;
    const c = composer("summary", { kind: "summary" });
    return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Post your review"><header class="modal-head"><h2>Post your review</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${intro}${n ? `<ul class="post-list">${list}</ul>` : ""}<div class="fld">Summary <span class="muted">optional</span></div>${composerHtml(c)}<div class="fld">Verdict</div><div class="verdicts" role="radiogroup">${verdict("comment", "Comment", "Post the drafts and the summary, no verdict.")}${verdict("approve", "Approve", "Post them and approve the branch.")}</div></div><footer class="modal-foot"><button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn primary" data-act="post-submit" data-rl="post-confirm"${canPost() ? "" : " disabled"}>Post review</button></footer></div></div>`;
  }

  function baseModalHtml() {
    const error = S.baseError ? `<p class="notice fail" data-rl="base-error">${esc(S.baseError)}</p>` : "";
    const intro = `<p class="muted">The review shows <code class="ref">${esc(S.rv.review.branch)}</code> against ${baseRef(S.rv.review.base)} now. Name a local branch, as <code>main</code>, or a remote tracking branch, as <code>origin/main</code>, by its short or full name. The change posts at once, in both modes.</p>`;
    return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Change the base"><header class="modal-head"><h2>Change the base</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${intro}<div class="fld">New base</div><input type="text" class="base-input" data-rl="base-input" spellcheck="false" value="${esc(S.baseText)}"${S.baseSending ? " disabled" : ""}>${error}</div><footer class="modal-foot"><button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn primary" data-act="base-submit" data-rl="base-confirm"${S.baseText.trim() && !S.baseSending ? "" : " disabled"}>Change base</button></footer></div></div>`;
  }

  function renderModal() {
    const ov = document.getElementById("overlay");
    if (!ov) return;
    const c = S.modal && S.modal !== "post" && S.modal !== "base" && S.comp.get(S.modal);
    // The poll redraws the overlay, which would otherwise put the reader of a file back at its top.
    const kept = S.modal === "blob" && ov._blob === S.blob && ov.querySelector(".modal-body");
    const top = kept ? kept.scrollTop : 0;
    ov.innerHTML = S.modal === "post" ? postModalHtml() : S.modal === "base" ? baseModalHtml() : S.modal === "blob" ? blobModalHtml() : c ? fileModalHtml(c) : "";
    ov._blob = S.modal === "blob" ? S.blob : null;
    if (S.modal === "blob") renderMermaid(ov);
    if (kept) ov.querySelector(".modal-body").scrollTop = top;
  }

  function changeBase() {
    const base = S.baseText.trim();
    if (!base || S.baseSending) return;
    S.baseSending = true;
    renderModal();
    queued(async () => {
      let made;
      try {
        made = await send("POST", "/base", { base });
      } catch (err) {
        S.baseSending = false;
        S.baseError = err.message;
        renderModal();
        focusBaseInput();
        return;
      }
      S.baseSending = false;
      S.modal = null;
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

  function renderChrome() {
    const el = document.getElementById("chrome");
    if (el) el.innerHTML = topbarHtml() + prheadHtml() + tabsHtml();
  }

  function renderBody() {
    release(document.getElementById("body"));
    if (S.tab === "overview") renderOverview();
    else renderFiles();
    renderModal();
  }

  function renderReview() {
    document.title = `${S.rv.review.title}: redline`;
    document.getElementById("app").innerHTML = '<div id="chrome"></div><main id="body" class="body"></main><div id="overlay"></div><div id="toast" class="toast" role="status" aria-live="polite"></div>';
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
    const box = scroller();
    const kept = { pixels: box ? box.scrollTop : 0, point: box && readingPoint(box) };
    const panes = panePoints(document);
    const scrolls = new Map(Array.from(document.querySelectorAll("textarea[data-key]"), (ta) => [ta.dataset.key, ta.scrollTop]));
    const focused = document.activeElement && document.activeElement.matches("textarea[data-key]") ? document.activeElement : null;
    const caret = focused && { key: focused.dataset.key, start: focused.selectionStart, end: focused.selectionEnd };
    const typingBase = document.activeElement && document.activeElement.matches("[data-rl=base-input]");
    renderChrome();
    renderBody();
    if (typingBase) focusBaseInput();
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

  function reviewRowHtml(r) {
    const counts = [];
    if (r.openThreads) counts.push(plural(r.openThreads, "open thread"));
    if (r.drafts) counts.push(plural(r.drafts, "draft"));
    return `<a class="rv-row" href="${reviewUrl(r.repo, r.number)}">${stateHtml(r.state)}<span class="rv-t">${esc(r.title)}</span><span class="rv-m"><span>#${r.number}</span><code class="ref">${esc(r.branch)}</code><span>into</span>${baseRef(r.base)}<span>by ${esc(r.author)}</span>${counts.map((c) => `<span>${c}</span>`).join("")}</span></a>`;
  }

  function renderList() {
    document.title = "Reviews: redline";
    const L = S.listing;
    const sections = L.repos.map((repo) => {
      const reviews = L.reviews.filter((r) => r.repo === repo.name);
      const head = repo.missing
        ? `<h2 class="repo-h">${esc(repo.name)}<span class="lbl lbl-missing">missing</span><span class="grow"></span><button type="button" class="btn sm" data-act="remove-repo" data-repo="${esc(repo.name)}" title="The repo is gone from its registered path; take it off the list">Remove</button></h2>`
        : `<h2 class="repo-h">${esc(repo.name)}<span class="muted">${plural(reviews.length, "review")}</span></h2>`;
      const rows = repo.missing ? '<p class="muted">The repo is not at its registered path any more.</p>' : reviews.map(reviewRowHtml).join("") || '<p class="muted">No reviews yet.</p>';
      return `<section class="repo">${head}${rows}</section>`;
    });
    const empty = '<p class="notice">No repos are registered. <code>redline open</code> in a worktree opens a review and registers its repo.</p>';
    document.getElementById("app").innerHTML = `<div id="chrome">${topbarHtml()}</div><main id="body" class="body"><div class="ov"><div class="list">${sections.join("") || empty}</div></div></main>`;
  }

  function renderFailure(err) {
    document.getElementById("app").innerHTML = `<div id="chrome">${topbarHtml()}</div><main id="body" class="body"><div class="ov"><div class="list"><p class="notice fail">${esc(err.message)}</p></div></div></main>`;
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
    const path = t.anchor.path;
    if (path == null) {
      if (S.tab !== "overview") switchTab("overview");
      else renderOverview();
    } else {
      if (S.tab !== "files") switchTab("files");
      S.fileClosed.delete(path);
      if (fileIndex(path) >= 0) fillCard(fileIndex(path));
      else renderFiles();
    }
    const el = document.getElementById(`thread-${id}`);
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
    const at = on && on.anchor.side === "new" && on.position;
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
    try {
      await getJson(`/api/repos/${encodeURIComponent(name)}`, { method: "DELETE", headers: { "X-Redline": "1" } });
      S.listing = await getJson("/api/reviews");
      renderList();
    } catch (err) {
      renderFailure(err);
    }
  }

  // The version answer is read before the review, so a change landing between the two shows on the next poll.
  async function reload() {
    const base = apiUrl(S.repo, S.number);
    const seen = await getJson(`${base}/version`);
    const rv = await getJson(base);
    if (!S.rv || rv.head !== S.rv.head || rv.mergeBase !== S.rv.mergeBase) {
      const at = `mergeBase=${rv.mergeBase}&head=${rv.head}`;
      const load = (f) => getJson(`${base}/file?path=${encodeURIComponent(f.path)}&${at}`).catch((err) => Object.assign({}, f, { error: err.message, hunks: [] }));
      S.files = await Promise.all(rv.files.map(load));
    }
    S.rv = rv;
    S.seen = JSON.stringify(seen);
    S.stale = false;
    reconcile();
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
        S.comp.delete(key);
        if (S.modal === key) S.modal = null;
      }
      else {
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
  const readable = (d) => d.kind !== "thread" || (!!d.position && textOf(placeOf(d.anchor), d.anchor.side) != null);

  // An editor of a drafted message knows its draft as last seen: what it says, where it sat, on which lines, and the
  // head, merge base and version that place was worked out at.
  function seen(d) {
    const lines = d.kind !== "thread" ? [] : readable(d) ? R.anchorLines(textOf(placeOf(d.anchor), d.anchor.side), d.position) : d.lines || [];
    return { origin: d, originAt: shownAt(), originLines: lines };
  }

  // A drafted thread seen current at the head, merge base and version the page still shows is anchored where it sat,
  // as a comment started there would be; otherwise it keeps the anchor it was written on, which the server moves
  // with its lines or refuses as outdated.
  function anchorNow(c) {
    const d = c.origin;
    const place = placeOf(d.anchor);
    if (!d.position || c.originAt !== shownAt()) return { place, anchor: d.anchor, lines: c.originLines };
    const commit = place == null ? S.rv.version : d.anchor.side === "old" ? S.rv.mergeBase : S.rv.head;
    const anchor = Object.assign({}, d.anchor, d.position, { commit });
    return { place, anchor, lines: c.originLines };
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
  // stays bound to the page's state; when the reload fails, the next poll reloads whatever the version says.
  function write(run, done) {
    return queued(async () => {
      let made;
      try {
        made = await run();
      } catch (err) {
        toast(err.message);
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
    syncButtons(c);
    const body = c.text;
    const mode = modeNow();
    let run;
    if (d) {
      const fields = Object.assign({}, d, { body });
      delete fields.id;
      delete fields.position;
      delete fields.lines;
      run = () => send("PUT", `/drafts/${encodeURIComponent(d.id)}`, fields);
    } else if (c.kind === "comment") run = () => act({ kind: "thread", anchor: c.anchor, body }, mode);
    else run = () => act({ kind: "reply", thread: c.thread, body }, mode);
    write(run, () => {
      if (S.comp.get(key) !== c || (d && c.text !== body)) return;
      if (c.text.startsWith(body) && c.text !== body) c.text = c.text.slice(body.length);
      else if (c.text !== body) return;
      else if (key === "conv") {
        c.text = "";
        c.tab = "write";
      } else S.comp.delete(key);
      if (mode === "scratch" && !d) toast("Saved as a draft until Post all.");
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
    const fields = c.kind === "file" ? { kind: "edit", path: c.path, commit: c.commit, text } : { kind: "describe", text };
    const run = c.draft ? () => send("PUT", `/drafts/${encodeURIComponent(c.draft)}`, fields) : () => act(fields, mode);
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
      toast(drafting ? "Saved as a draft until Post all." : c.kind === "file" ? "Saved as a pending edit for the agent to take in." : "The description is saved.");
    }).finally(() => {
      c.sending = false;
      c.locked = false;
      const now = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
      if (now) now.readOnly = false;
      syncButtons(c);
    });
  }

  function openFileEditor(path) {
    const f = fileOf(path);
    const key = `file:${path}`;
    if (!S.comp.has(key)) {
      const d = S.rv.drafts.find((x) => x.kind === "edit" && x.path === path);
      const text = d ? d.text : f.newText;
      S.comp.set(key, { key, kind: "file", path, commit: d ? d.commit : S.rv.head, text, base: text, draft: d ? d.id : null });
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
      S.comp.set("desc", { key: "desc", kind: "desc", text, base: text, draft: d ? d.id : null });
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
  }

  function finishReview() {
    const what = S.finish;
    queued(async () => {
      const held = finishHeld() || (what === "merge" ? (baseRefused() || editsWaiting()).replace(/<\/?code>/g, "") : "");
      if (held) {
        S.finish = null;
        S.finishError = held;
        syncFinish();
        return;
      }
      try {
        await send("POST", `/${what}`, {});
      } catch (err) {
        S.finish = null;
        S.finishError = err.message;
        rerender();
        return;
      }
      S.finish = null;
      S.finishError = null;
      try {
        await reload();
      } catch (err) {
        S.stale = true;
        toast(`Done, but the page could not refresh: ${err.message}`);
      }
      rerender();
      toast(what === "merge" ? `Merged into ${shortRef(S.rv.review.base)}.` : "The review is closed.");
    });
  }

  function openNewComment(place, anchor) {
    const key = newKey(place);
    const prev = S.comp.get(key);
    const lines = R.anchorLines(textOf(place, anchor.side) || "", anchor);
    S.comp.set(key, { key, kind: "comment", place, anchor, lines, text: prev ? prev.text : "", tab: "write" });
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
    if (c.kind === "reply") return placeOf(threadById(c.thread).anchor);
    if (c.kind === "draft") {
      const d = draftById(c.draft);
      if (!d) return null;
      if (d.kind === "thread") return placeOf(d.anchor);
      const t = threadById(d.thread);
      return t && t.anchor ? placeOf(t.anchor) : null;
    }
    return null;
  }

  function postAll() {
    if (!canPost() || S.posting) return;
    S.posting = true;
    const c = S.comp.get("summary");
    const summary = c && c.text.trim() ? c.text : null;
    const body = summary == null ? { verdict: S.verdict } : { verdict: S.verdict, summary };
    const approved = S.verdict === "approve";
    const n = S.rv.drafts.length;
    const posted = new Set(S.rv.drafts.map((d) => d.id));
    const sent = Array.from(S.comp.values()).filter((x) => posted.has(x.draft)).map((x) => [x, x.text]);
    const summaryText = c ? c.text : null;
    write(
      () => send("POST", "/post", body),
      () => {
        S.modal = null;
        S.verdict = "comment";
        if (c && S.comp.get("summary") === c && c.text === summaryText) S.comp.delete("summary");
        for (const [x, text] of sent) if (S.comp.get(x.key) === x && x.text === text) S.comp.delete(x.key);
        toast(`Review posted${n ? ` with ${plural(n, "draft")}` : ""}${approved ? ", approved" : ""}.`);
      },
    ).finally(() => {
      S.posting = false;
    });
  }

  const ACT = {
    tab: (el) => switchTab(el.dataset.tab),
    "toggle-switcher": () => {
      S.menu = S.menu === "switcher" ? null : "switcher";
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
    "toggle-file": (el) => {
      toggle(S.fileClosed, el.dataset.path);
      fillCard(fileIndex(el.dataset.path));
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
    expand: (el) => {
      const p = el.dataset.path;
      if (!S.expanded.has(p)) S.expanded.set(p, new Set());
      S.expanded.get(p).add(Number(el.dataset.gap));
      fillCard(fileIndex(p));
    },
    nav: (el) => navigate(el.dataset.kind, Number(el.dataset.dir)),
    "remove-repo": (el) => removeRepo(el.dataset.repo),
    "set-mode": (el) => {
      if (S.mode === el.dataset.val) return;
      S.mode = el.dataset.val;
      try {
        localStorage.setItem("redline.mode", S.mode);
      } catch {
        // A page that may not store keeps the mode until it is reloaded.
      }
      rerender();
      toast(S.mode === "scratch" ? "Scratch mode: everything is a draft until Post all." : "Direct mode: everything posts at once.");
    },
    line: (el, e) => {
      const path = el.closest("[data-rl=file]").dataset.path;
      const side = el.dataset.side;
      const n = Number(el.dataset.line);
      const prev = S.comp.get(newKey(path));
      const commit = side === "old" ? S.rv.mergeBase : S.rv.head;
      const from = e.shiftKey && prev && prev.anchor.side === side && prev.anchor.commit === commit ? prev.anchor.startLine : n;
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
      refreshPlace(placeOf(t.anchor));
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
      refreshPlace(placeOf(t.anchor));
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
      S.comp.delete("summary");
      syncFinish();
    },
    "finish-start": (el) => {
      S.finish = el.dataset.val;
      S.finishError = null;
      syncFinish();
    },
    "finish-cancel": () => {
      S.finish = null;
      syncFinish();
    },
    "finish-confirm": () => finishReview(),
    "open-post": () => {
      S.modal = "post";
      S.menu = null;
      renderModal();
      focusComposer("summary");
    },
    "modal-close": () => {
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

  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-act]");
    const act = el ? el.dataset.act : null;
    if (S.menu && act !== "toggle-switcher" && act !== "toggle-commits" && !e.target.closest(".menu")) {
      S.menu = null;
      renderChrome();
    }
    if (act && ACT[act]) ACT[act](el, e);
  });

  R.linkFiles((path, anchor) => blobUrl(path) + (anchor ? `#${anchor}` : ""));

  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[data-path], a[data-anchor]");
    if (!a || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    if (a.dataset.path == null) showHeading(a.closest(".rl-md, .prose"), a.dataset.anchor);
    else openPath(a.dataset.path, a.dataset.anchor);
  });

  document.addEventListener("input", (e) => {
    if (e.target.matches && e.target.matches("[data-rl=base-input]")) {
      S.baseText = e.target.value;
      const go = document.querySelector("[data-rl=base-confirm]");
      if (go) go.disabled = !S.baseText.trim();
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
    if (e.key === "Escape") {
      if (S.modal) ACT["modal-close"]();
      else if (S.menu) {
        S.menu = null;
        renderChrome();
      }
      return;
    }
    if (!S.rv) return;
    const typing = e.target.closest && e.target.closest("textarea, input, select, [contenteditable]");
    if (typing && e.key === "Enter" && e.target.matches("[data-rl=base-input]")) {
      e.preventDefault();
      changeBase();
      return;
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

  window.addEventListener("resize", () => document.querySelectorAll("[data-rl=file]").forEach(sizeSplit));

  async function poll() {
    if (S.busy || document.hidden) return;
    try {
      const now = await getJson(`${apiUrl(S.repo, S.number)}/version`);
      if (S.busy || (!S.stale && JSON.stringify(now) === S.seen)) return;
      await queued(async () => {
        await reload();
        rerender();
      });
    } catch {
      // The next poll tries again; a server that is down for a moment loses the page nothing.
    }
  }

  async function start() {
    const m = location.pathname.match(/^\/r\/([^/]+)\/(\d+)(?:\/blob\/(.+))?$/);
    try {
      if (!m) {
        S.listing = await getJson("/api/reviews");
        renderList();
        return;
      }
      S.repo = decodeURIComponent(m[1]);
      S.number = Number(m[2]);
      const [listing] = await Promise.all([getJson("/api/reviews"), reload()]);
      S.listing = listing;
      renderReview();
      if (m[3]) openPath(R.decoded(m[3]), R.decoded(location.hash.slice(1)));
      setInterval(poll, POLL_MS);
    } catch (err) {
      renderFailure(err);
    }
  }

  start();
})();
