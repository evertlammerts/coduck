(function () {
  "use strict";

  const ENTITY = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ENTITY[c]);
  }

  function splitLines(text) {
    if (text == null) return [];
    const lines = text.split("\n");
    if (lines.length && lines[lines.length - 1] === "") lines.pop();
    return lines;
  }

  function highlightWhole(text, language) {
    if (language && language !== "plaintext" && window.hljs.getLanguage(language)) {
      return window.hljs.highlight(text, { language, ignoreIllegals: true }).value;
    }
    return escapeHtml(text);
  }

  // Highlighting runs on the whole text so multi line strings and comments keep their colors;
  // the spans are then closed and reopened at every line break.
  function highlightLines(text, language) {
    if (text == null) return [];
    const html = highlightWhole(text, language);
    const out = [];
    const open = [];
    let cur = "";
    const re = /(<span[^>]*>)|(<\/span>)|(\n)|([^<\n]+)/g;
    let m;
    while ((m = re.exec(html)) !== null) {
      if (m[1]) {
        open.push(m[1]);
        cur += m[1];
      } else if (m[2]) {
        open.pop();
        cur += m[2];
      } else if (m[3]) {
        out.push(cur + "</span>".repeat(open.length));
        cur = open.join("");
      } else {
        cur += m[4];
      }
    }
    if (!text.endsWith("\n")) out.push(cur + "</span>".repeat(open.length));
    return out;
  }

  function hunkRows(hunk, index) {
    return hunk.lines.map((l) => ({
      type: l.type === "+" ? "add" : l.type === "-" ? "del" : "ctx",
      oldNo: l.oldNo == null ? null : l.oldNo,
      newNo: l.newNo == null ? null : l.newNo,
      text: l.text,
      hunk: index,
    }));
  }

  function numberChanges(rows) {
    let change = -1;
    let inRun = false;
    for (const r of rows) {
      const changed = r.type === "add" || r.type === "del";
      if (changed && !inRun) change += 1;
      inRun = changed;
      r.change = changed ? change : null;
    }
    return change + 1;
  }

  // mode "hunks": hunk header rows plus the hunks; mode "full": every line of the file.
  function fileRows(file, mode) {
    const rows = [];
    if (mode === "hunks") {
      file.hunks.forEach((h, i) => {
        rows.push({ type: "hunk", header: h.header, oldStart: h.oldStart, newStart: h.newStart, hunk: i, oldNo: null, newNo: null, text: "" });
        rows.push(...hunkRows(h, i));
      });
      numberChanges(rows);
      return rows;
    }
    const newLines = splitLines(file.newText);
    let o = 1;
    let n = 1;
    file.hunks.forEach((h, i) => {
      const stop = h.newLines === 0 ? h.newStart + 1 : h.newStart;
      while (n < stop && n <= newLines.length) {
        rows.push({ type: "ctx", oldNo: o, newNo: n, text: newLines[n - 1], hunk: null });
        o += 1;
        n += 1;
      }
      for (const r of hunkRows(h, i)) {
        rows.push(r);
        if (r.oldNo != null) o = r.oldNo + 1;
        if (r.newNo != null) n = r.newNo + 1;
      }
    });
    while (n <= newLines.length) {
      rows.push({ type: "ctx", oldNo: o, newNo: n, text: newLines[n - 1], hunk: null });
      o += 1;
      n += 1;
    }
    numberChanges(rows);
    return rows;
  }

  function sideBySide(rows) {
    const out = [];
    let i = 0;
    while (i < rows.length) {
      const r = rows[i];
      if (r.type === "add" || r.type === "del") {
        const dels = [];
        const adds = [];
        while (i < rows.length && rows[i].type === "del") dels.push(rows[i++]);
        while (i < rows.length && rows[i].type === "add") adds.push(rows[i++]);
        const k = Math.max(dels.length, adds.length);
        for (let j = 0; j < k; j += 1) {
          out.push({ type: "change", left: dels[j] || null, right: adds[j] || null, change: (dels[0] || adds[0]).change });
        }
      } else {
        out.push({ type: r.type, left: r, right: r, change: null, header: r.header });
        i += 1;
      }
    }
    return out;
  }

  const prepared = new WeakMap();
  function prepareFile(file) {
    let p = prepared.get(file);
    if (!p) {
      p = { oldHtml: highlightLines(file.oldText, file.language), newHtml: highlightLines(file.newText, file.language) };
      prepared.set(file, p);
    }
    return p;
  }
  function rowHtml(file, row, side) {
    const p = prepareFile(file);
    const useOld = side === "old" || (side == null && row.type === "del");
    if (useOld) return row.oldNo == null ? "" : p.oldHtml[row.oldNo - 1] || "";
    return row.newNo == null ? "" : p.newHtml[row.newNo - 1] || "";
  }

  function codeFenceHtml(content, lang) {
    if (lang && window.hljs.getLanguage(lang)) {
      return window.hljs.highlight(content, { language: lang, ignoreIllegals: true }).value;
    }
    return escapeHtml(content);
  }

  let fileHref = () => "";
  function linkFiles(href) {
    fileHref = href;
  }

  const SCHEME = /^(?:[a-z][a-z\d+.-]*:|\/\/)/i;
  const REFERENCE = /(?<![\w/.#-])([a-z\d][a-z\d-]*\/[\w.-]+)#(\d+)(?![\w-])/gi;

  function decoded(text) {
    try {
      return decodeURIComponent(text);
    } catch {
      return text;
    }
  }

  // The path from the repo's root that a link names from the file doc, or null when it leaves the repo. In a text
  // that is no file of the repo, as the description, and after a leading slash, a link starts at the root, as on GitHub.
  function repoPath(doc, link) {
    const parts = link.startsWith("/") || !doc ? [] : doc.split("/").slice(0, -1);
    for (const part of link.split("/")) {
      if (part === "..") {
        if (!parts.length) return null;
        parts.pop();
      } else if (part && part !== ".") parts.push(part);
    }
    return parts.join("/");
  }

  const textToken = (state, content) => Object.assign(new state.Token("text", "", 0), { content });

  function references(state) {
    for (const block of state.tokens) {
      if (block.type !== "inline") continue;
      let inLink = false;
      block.children = block.children.flatMap((t) => {
        if (t.type === "link_open" || t.type === "link_close") inLink = t.type === "link_open";
        if (t.type !== "text" || inLink) return [t];
        const out = [];
        let at = 0;
        for (const m of t.content.matchAll(REFERENCE)) {
          const open = new state.Token("link_open", "a", 1);
          open.attrs = [["href", `https://github.com/${m[1]}/issues/${m[2]}`]];
          out.push(textToken(state, t.content.slice(at, m.index)), open, textToken(state, m[0]), new state.Token("link_close", "a", -1));
          at = m.index + m[0].length;
        }
        return out.length ? [...out, textToken(state, t.content.slice(at))] : [t];
      });
    }
  }

  function links(state) {
    const doc = state.env && state.env.doc;
    for (const block of state.tokens) {
      let open = null;
      for (const t of block.type === "inline" ? block.children : []) {
        if (t.type === "link_close") t.tag = open.tag;
        if (t.type !== "link_open") continue;
        open = t;
        const href = t.attrGet("href");
        if (SCHEME.test(href)) {
          t.attrSet("target", "_blank");
          t.attrSet("rel", "noopener noreferrer");
          continue;
        }
        const [target, anchor] = href.split(/#(.*)/s);
        const link = target.split("?")[0];
        if (!link) {
          t.attrSet("href", doc && !state.env.comment ? fileHref(doc, anchor) : `#${anchor || ""}`);
          t.attrSet("data-anchor", decoded(anchor || ""));
          continue;
        }
        if (anchor != null) t.attrSet("data-anchor", decoded(anchor));
        const path = repoPath(doc, decoded(link));
        if (path == null) {
          t.tag = "span";
          t.attrs = [["class", "rl-nolink"], ["data-note", "outside the repo"]];
        } else {
          t.attrSet("href", fileHref(path, anchor));
          t.attrSet("data-path", path);
        }
      }
    }
  }

  // GitHub's heading ids: the text in lowercase with only letters (Ⅳ too), digits, underscores, hyphens and spaces kept, each
  // space a hyphen, and a repeated id followed by -1, -2 and so on, counted over all renderings that share an env;
  // with GitHub's prefix, which keeps them apart from the page's own ids.
  function headingIds(state) {
    if (!state.env.headings) state.env.headings = new Map();
    const seen = state.env.headings;
    state.tokens.forEach((t, i) => {
      if (t.type !== "heading_open") return;
      const text = state.tokens[i + 1].children.filter((c) => c.type === "text" || c.type === "code_inline").map((c) => c.content).join("");
      const base = text.toLowerCase().replace(/[^\p{L}\p{M}\p{Nd}\p{Nl}\p{Pc} -]/gu, "").replace(/ /g, "-");
      let id = base;
      while (seen.has(id)) {
        seen.set(base, seen.get(base) + 1);
        id = `${base}-${seen.get(base)}`;
      }
      seen.set(id, 0);
      t.attrSet("id", `user-content-${id}`);
    });
  }

  function makeMd(withLines) {
    const md = window.markdownit({ html: false, linkify: true, typographer: false });
    md.core.ruler.push("redline_references", references);
    md.core.ruler.push("redline_links", links);
    md.core.ruler.push("redline_headings", headingIds);
    if (withLines) {
      md.core.ruler.push("redline_lines", (state) => {
        for (const t of state.tokens) {
          if (t.map && t.nesting >= 0 && t.type !== "inline") {
            t.attrSet("data-ls", String(t.map[0] + 1));
            t.attrSet("data-le", String(t.map[1]));
          }
        }
      });
    }
    const where = (t) => (t.attrGet && t.attrGet("data-ls") ? ` data-ls="${t.attrGet("data-ls")}" data-le="${t.attrGet("data-le")}"` : "");
    md.renderer.rules.fence = (tokens, idx) => {
      const t = tokens[idx];
      const lang = (t.info || "").trim().split(/\s+/)[0];
      if (lang === "mermaid") {
        return `<div class="rl-mermaid"${where(t)}><pre class="mermaid">${escapeHtml(t.content)}</pre></div>\n`;
      }
      const cls = lang ? ` language-${escapeHtml(lang)}` : "";
      return `<pre class="rl-code"${where(t)}><code class="hljs${cls}">${codeFenceHtml(t.content, lang)}</code></pre>\n`;
    };
    md.renderer.rules.code_block = (tokens, idx) => {
      const t = tokens[idx];
      return `<pre class="rl-code"${where(t)}><code class="hljs">${escapeHtml(t.content)}</code></pre>\n`;
    };
    return md;
  }
  const mdLines = makeMd(true);
  const mdPlain = makeMd(false);

  // doc is the path of the file the text is, whose folder its relative links start from.
  function renderMarkdown(text, doc) {
    const el = document.createElement("div");
    el.className = "rl-md";
    el.innerHTML = mdLines.render(text || "", { doc });
    return el;
  }

  function lineRange(el) {
    return [Number(el.dataset.ls), Number(el.dataset.le)];
  }

  function leafBlocks(root) {
    return Array.from(root.querySelectorAll("[data-ls]")).filter((el) => !el.querySelector("[data-ls]"));
  }

  function blockForLine(root, line) {
    let best = null;
    let bestSpan = Infinity;
    let after = null;
    let before = null;
    for (const el of root.querySelectorAll("[data-ls]")) {
      const [ls, le] = lineRange(el);
      if (ls <= line && line <= le && le - ls < bestSpan) {
        best = el;
        bestSpan = le - ls;
      }
      if (ls > line && (!after || ls < lineRange(after)[0])) after = el;
      if (le < line && (!before || le > lineRange(before)[1])) before = el;
    }
    return best || after || before;
  }

  // A block's own lines are those no mapped block inside it covers, so a list item's own text counts
  // even when the item holds a nested list.
  function ownLines(el) {
    const [ls, le] = lineRange(el);
    const own = new Set();
    for (let l = ls; l <= le; l += 1) own.add(l);
    for (const inner of el.querySelectorAll("[data-ls]")) {
      const [a, b] = lineRange(inner);
      for (let l = a; l <= b; l += 1) own.delete(l);
    }
    return Array.from(own);
  }

  // A block is "added" when all its own lines are new, and "changed" when some are new or lines were
  // removed inside it or right before it. A removal belongs to the block of the next new line, the next
  // block when that line renders none, and the last block when no block follows.
  function markBlocks(root, rows) {
    const added = new Set();
    const removalsBefore = [];
    let pendingRemoval = false;
    for (const r of rows) {
      if (r.type === "del") pendingRemoval = true;
      else if (r.newNo != null) {
        if (r.type === "add") added.add(r.newNo);
        if (pendingRemoval) removalsBefore.push(r.newNo);
        pendingRemoval = false;
      }
    }
    const blocks = Array.from(root.querySelectorAll("[data-ls]"))
      .map((el) => [el, ownLines(el)])
      .filter(([, own]) => own.length > 0);
    const lastLine = ([, own]) => own[own.length - 1];
    const ordered = blocks.slice().sort((a, b) => a[1][0] - b[1][0]);
    const holder = (line) => {
      const found = blocks.find(([, own]) => own.includes(line)) || ordered.find(([, own]) => own[0] > line);
      return found ? found[0] : null;
    };
    const last = blocks.length ? blocks.reduce((a, b) => (lastLine(b) > lastLine(a) ? b : a))[0] : null;
    const removedIn = new Set(removalsBefore.map((line) => holder(line) || last));
    if (pendingRemoval) removedIn.add(last);
    for (const [el, own] of blocks) {
      const removed = removedIn.has(el);
      const allAdded = own.every((l) => added.has(l));
      el.classList.remove("rl-block-added", "rl-block-changed");
      if (removed || own.some((l) => added.has(l))) el.classList.add(allAdded && !removed ? "rl-block-added" : "rl-block-changed");
    }
  }

  let mermaidReady = false;
  function renderMermaid(root, dark) {
    const nodes = root.querySelectorAll("pre.mermaid:not([data-processed])");
    if (!nodes.length || !window.mermaid) return Promise.resolve();
    if (!mermaidReady) {
      window.mermaid.initialize({ startOnLoad: false, theme: dark ? "dark" : "neutral", securityLevel: "strict" });
      mermaidReady = true;
    }
    return window.mermaid.run({ nodes: Array.from(nodes) }).catch(() => {});
  }

  function anchorLines(text, anchor) {
    return splitLines(text).slice(anchor.startLine - 1, anchor.endLine);
  }
  function rowMatchesAnchor(row, anchor) {
    if (anchor.side === "old") return row.type !== "add" && row.oldNo === anchor.endLine;
    return row.type !== "del" && row.newNo === anchor.endLine;
  }

  // A suggestion is a top level fenced block whose info string is exactly suggestion, found the way Markdown
  // finds fences, so a fence inside another block or one named suggestion-something is plain Markdown.
  function parseBody(body) {
    const lines = (body || "").split("\n");
    const segments = [];
    const text = (from, to) => {
      const part = lines.slice(from, to).join("\n");
      if (part.trim()) segments.push({ kind: "md", text: part });
    };
    let at = 0;
    for (const t of mdPlain.parse(body || "", {})) {
      if (t.type !== "fence" || t.level !== 0 || !t.map || t.info.trim() !== "suggestion") continue;
      text(at, t.map[0]);
      segments.push({ kind: "suggestion", lines: splitLines(t.content) });
      at = t.map[1];
    }
    text(at, lines.length);
    return segments;
  }

  function renderBody(body, lines, opts) {
    const o = opts || {};
    const env = { doc: o.doc, comment: true };
    return parseBody(body)
      .map((s) => {
        if (s.kind === "md") return mdPlain.render(s.text, env);
        const del = (lines || []).map((l) => `<div class="rl-sg-line rl-sg-del"><span class="rl-sg-sign">-</span>${escapeHtml(l) || " "}</div>`).join("");
        const add = s.lines.map((l) => `<div class="rl-sg-line rl-sg-add"><span class="rl-sg-sign">+</span>${escapeHtml(l) || " "}</div>`).join("");
        const button = o.applied
          ? '<span class="rl-sg-applied">Applied</span>'
          : o.canApply
            ? '<button type="button" class="rl-apply" data-act="apply" data-rl="apply">Apply suggestion</button>'
            : "";
        return `<div class="rl-suggestion"><div class="rl-sg-head"><span>Suggested change</span>${button}</div><div class="rl-sg-body">${del}${add}</div></div>`;
      })
      .join("");
  }

  function renderMarkdownPlain(text, doc) {
    return mdPlain.render(text || "", { doc });
  }

  // The fence is longer than any run of backticks in the lines, so lines that hold a fence of their own stay inside.
  function suggestionBlock(lines) {
    const longest = Math.max(2, ...lines.map((l) => Math.max(0, ...(l.match(/`+/g) || []).map((run) => run.length))));
    const fence = "`".repeat(longest + 1);
    return `${fence}suggestion\n${lines.join("\n")}\n${fence}\n`;
  }

  function relTime(iso) {
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 60) return "just now";
    if (s < 3600) return Math.floor(s / 60) + "m ago";
    if (s < 86400) return Math.floor(s / 3600) + "h ago";
    return Math.floor(s / 86400) + "d ago";
  }

  // Keeps two independently scrolling panes aligned: the diff row at the top of one pane and
  // the rendered block holding that source line at the top of the other. diffPane holds rows
  // carrying data-new (new side line number); renderedRoot holds blocks with data-ls/data-le.
  function syncScroll(diffPane, renderedPane, renderedRoot) {
    const quietUntil = new WeakMap();
    const quiet = (el) => performance.now() < (quietUntil.get(el) || 0);
    const setTop = (el, top) => {
      quietUntil.set(el, performance.now() + 120);
      el.scrollTop = Math.max(0, top);
    };
    const rowsWithLine = () => Array.from(diffPane.querySelectorAll("[data-new]"));
    // The block at the top of the rendered pane and how far down the pane's content it starts, so that when the
    // rendered content changes size by itself, the pane can follow how far that block moved and the reader's text
    // stays put. It is taken after each scroll of the pane, at once for the pane's own scrolls, whose events may only
    // come after a later change of size.
    let shown = null;
    const depth = (block) => block.getBoundingClientRect().top - renderedPane.getBoundingClientRect().top + renderedPane.scrollTop;
    function remember() {
      const block = topBlock();
      shown = block ? { block, depth: depth(block) } : null;
    }
    // The first block whose own text reaches below the top of the rendered pane: the part of it before any mapped
    // block inside it, so that a list item counts by its own words above its nested list.
    function topBlock() {
      const paneTop = renderedPane.getBoundingClientRect().top;
      const ownBottom = (b) => {
        const inner = b.querySelector("[data-ls]");
        return inner ? inner.getBoundingClientRect().top : b.getBoundingClientRect().bottom;
      };
      return Array.from(renderedRoot.querySelectorAll("[data-ls]")).find((b) => ownBottom(b) > paneTop + 1 && ownLines(b).length > 0);
    }
    function keepRendered() {
      const moved = shown && shown.block.isConnected ? depth(shown.block) - shown.depth : 0;
      if (Math.abs(moved) >= 1) setTop(renderedPane, renderedPane.scrollTop + moved);
      remember();
    }
    function fromDiff() {
      const paneTop = diffPane.getBoundingClientRect().top;
      const row = rowsWithLine().find((r) => r.getBoundingClientRect().bottom > paneTop + 1);
      if (!row) return;
      const block = blockForLine(renderedRoot, Number(row.dataset.new));
      if (!block) return;
      const offset = row.getBoundingClientRect().top - paneTop;
      const delta = block.getBoundingClientRect().top - renderedPane.getBoundingClientRect().top - offset;
      setTop(renderedPane, renderedPane.scrollTop + delta);
      remember();
    }
    function fromRendered() {
      const paneTop = renderedPane.getBoundingClientRect().top;
      const block = topBlock();
      if (!block) return;
      const ls = Number(block.dataset.ls);
      const row = rowsWithLine().find((r) => Number(r.dataset.new) >= ls);
      if (!row) return;
      const offset = block.getBoundingClientRect().top - paneTop;
      const delta = row.getBoundingClientRect().top - diffPane.getBoundingClientRect().top - offset;
      setTop(diffPane, diffPane.scrollTop + delta);
    }
    const onDiff = () => {
      if (!quiet(diffPane)) requestAnimationFrame(fromDiff);
    };
    const onRendered = () => {
      if (quiet(renderedPane)) return;
      remember();
      requestAnimationFrame(fromRendered);
    };
    diffPane.addEventListener("scroll", onDiff, { passive: true });
    renderedPane.addEventListener("scroll", onRendered, { passive: true });
    remember();
    return {
      fromDiff,
      fromRendered,
      keepRendered,
      destroy() {
        diffPane.removeEventListener("scroll", onDiff);
        renderedPane.removeEventListener("scroll", onRendered);
      },
    };
  }

  window.Redline = {
    escapeHtml,
    splitLines,
    highlightLines,
    fileRows,
    sideBySide,
    rowHtml,
    decoded,
    linkFiles,
    renderMarkdown,
    renderMarkdownPlain,
    leafBlocks,
    lineRange,
    blockForLine,
    markBlocks,
    renderMermaid,
    anchorLines,
    rowMatchesAnchor,
    parseBody,
    renderBody,
    suggestionBlock,
    relTime,
    syncScroll,
  };
})();
