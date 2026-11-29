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
  const LOCAL = ["localhost", "127.0.0.1"];

  function decoded(text) {
    try {
      return decodeURIComponent(text);
    } catch {
      return text;
    }
  }

  // The review, the thread and the comment that an address of this server names, rule 58, or null. The server
  // answers under both of its names and decodes each part of a path, so the page reads an address the same way.
  function threadAddress(href) {
    let url;
    try {
      url = new URL(href, location.href);
    } catch {
      return null;
    }
    const here = url.origin === location.origin || (url.protocol === location.protocol && url.port === location.port && LOCAL.includes(url.hostname) && LOCAL.includes(location.hostname));
    const [r, repo, number, word, thread, ...rest] = url.pathname.split("/").slice(1).map(decoded);
    const named = r === "r" && repo && /^\d+$/.test(number) && word === "thread" && thread && rest.length <= 1 && rest.every((k) => /^\d{1,6}$/.test(k));
    return here && named ? { repo, number: Number(number), thread, message: rest.length ? Number(rest[0]) : null } : null;
  }

  const threadName = (to) => `${to.repo}/${to.number} thread ${to.thread}${to.message == null ? "" : `, comment ${to.message}`}`;

  // The review the page shows, whose thread addresses move in place; any other opens in a tab of its own.
  let shown = null;
  function showReview(review) {
    shown = review;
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

  const FENCE = "-".repeat(3);
  const KEY = /^([A-Za-z][A-Za-z0-9-]*):(?: (.*))?$/s;
  const ITEM = /^ {2}- ([^ \t].*)$/s;
  // Only the space and the tab are space in a header, in the page and in the command alike.
  const bare = (text) => text.replace(/^[ \t]+|[ \t]+$/g, "");

  function unquoted(value) {
    const text = bare(value);
    const quote = text[0];
    return text.length >= 2 && (quote === '"' || quote === "'") && text[text.length - 1] === quote ? text.slice(1, -1) : text;
  }

  function whyUnreadable(line) {
    if (!bare(line)) return "an empty line inside the header";
    if (bare(line).startsWith("#")) return "a comment, which the header does not take";
    if (line[0] === " " || line[0] === "\t") return "an indented line that is no list item";
    return "not a field in the form key: value";
  }

  // The header of a file, as the command reads it in tasks.py: rule 24. A file has one when its first line is three
  // hyphens and a later line is too; end is that later line and body the line after it, both counted from 0. A field
  // knows its line, counted from 1, and a problem is a line and a reason. A first line of three hyphens with no
  // later one is an unclosed header, and one that ends in a carriage return opens a file with Windows line endings:
  // neither is a header.
  function parseHeader(text) {
    const lines = (text || "").split("\n");
    const none = { present: false, unclosed: false, crlf: lines[0] === FENCE + "\r", ok: false, end: -1, body: 0, fields: [], problems: [] };
    if (lines[0] !== FENCE) return none;
    const end = lines.indexOf(FENCE, 1);
    if (end < 0) return Object.assign(none, { unclosed: true });
    const fields = [];
    const problems = [];
    const seen = new Set();
    let at = 1;
    while (at < end) {
      const m = KEY.exec(lines[at]);
      if (!m) {
        problems.push([at + 1, whyUnreadable(lines[at])]);
        at += 1;
        continue;
      }
      const key = m[1];
      const rest = bare(m[2] || "");
      if (seen.has(key)) problems.push([at + 1, `the field ${key} appears twice`]);
      seen.add(key);
      if (!rest) {
        const items = [];
        while (at + 1 + items.length < end && ITEM.test(lines[at + 1 + items.length])) items.push(unquoted(ITEM.exec(lines[at + 1 + items.length])[1]));
        fields.push({ key, line: at + 1, items, block: true, lines: 1 + items.length });
        at += 1 + items.length;
      } else if (rest.startsWith("[")) {
        if (!rest.endsWith("]")) problems.push([at + 1, "a list that opens with [ and never closes"]);
        const inside = bare(rest.replace(/^\[/, "").replace(/\]$/, ""));
        fields.push({ key, line: at + 1, items: inside ? inside.split(",").map(unquoted) : [], block: false, lines: 1 });
        at += 1;
      } else {
        fields.push({ key, line: at + 1, value: unquoted(rest), lines: 1 });
        at += 1;
      }
    }
    return { present: true, unclosed: false, crlf: false, ok: !problems.length, end, body: end + 1, fields, problems };
  }

  const isTaskFile = (path) => path.endsWith(".task.md") || path.endsWith(".epic.md");

  // A header is the first block of a file, and of nothing else: the description and comments have none. Lines that
  // look like a header and cannot be read are one only in an epic or a task file, which must have a readable one;
  // in any other file they are the Markdown they always were, a rule and what follows it. A file with Windows line
  // endings has no header, and one whose header's last line ends that way has an unclosed one.
  function headerBlock(state, startLine, endLine, silent) {
    const env = state.env || {};
    if (startLine !== 0 || state.level !== 0 || !env.doc || env.comment || env.part) return false;
    // The header is read from the file's own text: Markdown has turned every line end into a line feed by now.
    const header = parseHeader(env.raw == null ? state.src : env.raw);
    const strict = isTaskFile(env.doc);
    if (!(header.ok || (strict && (header.present || header.unclosed || header.crlf)))) return false;
    if (silent) return true;
    // Markdown also ends a line at a carriage return, so the header's lines are counted as Markdown counts them.
    const raw = env.raw == null ? state.src : env.raw;
    const end = header.present ? raw.split("\n").slice(0, header.end + 1).join("\n").split(/\r\n?|\n/).length : 1;
    const token = state.push("redline_header", "", 0);
    token.block = true;
    token.map = [0, end];
    token.meta = { header, lines: state.src.split("\n").slice(0, end) };
    state.line = end;
    return true;
  }

  // GitHub forwards the issue address of a number to the pull request when the number is one.
  const referenceUrl = (repo, n) => `https://github.com/${repo}/issues/${n}`;
  const referenced = (text) => escapeHtml(text).replace(REFERENCE, (ref, repo, n) => `<a href="${referenceUrl(repo, n)}" target="_blank" rel="noopener noreferrer">${ref}</a>`);

  function headerHtml(token, where) {
    const header = token.meta.header;
    if (!header.ok) {
      const problems = header.unclosed
        ? [[1, "the header that opens here is never closed by a second line of three hyphens"]]
        : header.crlf
          ? [[1, "the file has Windows line endings, and a header needs lines that end in a line feed alone"]]
          : header.problems;
      const reasons = problems.map(([line, reason]) => `<li>Line ${line}: ${escapeHtml(reason)}.</li>`).join("");
      return `<div class="rl-header-bad" data-rl="header-problem"${where}><p><b>This header cannot be read.</b></p><ul>${reasons}</ul><pre class="rl-code"><code class="hljs">${escapeHtml(token.meta.lines.join("\n"))}</code></pre></div>\n`;
    }
    const value = (f) => (f.items ? f.items.map((item) => `<span class="rl-hv">${referenced(item)}</span>`).join("") || '<span class="rl-hnone">none</span>' : referenced(f.value));
    const rows = header.fields.map((f) => `<tr><th>${escapeHtml(f.key)}</th><td>${value(f)}</td></tr>`).join("");
    return `<table class="rl-header" data-rl="header"${where}><tbody>${rows}</tbody></table>\n`;
  }

  // A list item that starts with [ ] or [x] shows a checkbox, which can be ticked only where the env says so.
  function boxes(state) {
    const tokens = state.tokens;
    for (let i = 2; i < tokens.length; i += 1) {
      if (tokens[i].type !== "inline" || tokens[i - 1].type !== "paragraph_open" || tokens[i - 2].type !== "list_item_open") continue;
      // The box is read from the item's source, so that one written with an escape or an entity, which no tick
      // could find in the file, is the text it always was.
      const first = tokens[i].children[0];
      const m = first && first.type === "text" && first.content.startsWith(tokens[i].content.slice(0, 4)) ? /^\[([ xX])\] /.exec(tokens[i].content) : null;
      if (!m) continue;
      first.content = first.content.slice(4);
      const box = new state.Token("html_inline", "", 0);
      const line = tokens[i].map ? tokens[i].map[0] + 1 : 0;
      const ticks = state.env && state.env.boxes ? ` data-act="tick" data-path="${escapeHtml(state.env.doc)}"` : " disabled";
      box.content = `<input type="checkbox" class="rl-box" data-rl="checkbox" data-line="${line}"${m[1] === " " ? "" : " checked"}${ticks}>`;
      tokens[i].children.unshift(box);
      tokens[i - 2].attrJoin("class", "rl-boxed");
    }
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
          open.attrs = [["href", referenceUrl(m[1], m[2])]];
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
      const kids = block.type === "inline" ? block.children : [];
      for (const [i, t] of kids.entries()) {
        if (t.type === "link_close") t.tag = open.tag;
        if (t.type !== "link_open") continue;
        open = t;
        const href = t.attrGet("href");
        const to = (SCHEME.test(href) || href.startsWith("/")) && threadAddress(href);
        if (to) {
          const text = kids[i + 1];
          if ((t.markup === "linkify" || t.markup === "autolink") && text && text.type === "text") text.content = threadName(to);
          // Only the review's own tabs move in place: a preview or a dialog opens a thread in a new tab, so that what
          // it holds stays.
          if (!state.env.newTab && shown && shown.repo === to.repo && shown.number === to.number) {
            t.attrSet("data-thread-link", "");
            continue;
          }
        }
        if (to || SCHEME.test(href)) {
          t.attrSet("target", "_blank");
          t.attrSet("rel", "noopener noreferrer");
          continue;
        }
        const [target, anchor] = href.split(/#(.*)/s);
        const link = target.split("?")[0];
        if (!link) {
          t.attrSet("href", doc && !state.env.comment ? fileHref(doc, anchor, state.env.review) : `#${anchor || ""}`);
          t.attrSet("data-anchor", decoded(anchor || ""));
          continue;
        }
        if (anchor != null) t.attrSet("data-anchor", decoded(anchor));
        const path = repoPath(doc, decoded(link));
        if (path == null) {
          t.tag = "span";
          t.attrs = [["class", "rl-nolink"], ["data-note", "outside the repo"]];
        } else {
          t.attrSet("href", fileHref(path, anchor, state.env.review));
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

  const words = (text) => (text || "").split(/\s+/).filter(Boolean);
  const lineEnded = (rows) => rows.map((row) => `${row}\n`).join("");

  // Rule 69: a python or sql block whose first line goes on with run runs, and a third word names the file it is a
  // part of. A block marked run in any other way is a plain block, and the page says why on it. The first word is read
  // in any case, as the names of an output's header are.
  const RUN_KINDS = ["python", "sql"];
  const NAME_LENGTH = 64;

  function runLine(info) {
    const [first, run, name, ...more] = words(info);
    if (run !== "run") return null;
    const kind = first.toLowerCase();
    if (!RUN_KINDS.includes(kind)) return { why: "only a block marked python run or sql run runs" };
    if (more.length) return { why: "after run comes one file name and nothing more" };
    if (name == null) return { kind, name: null };
    if (name.length > NAME_LENGTH) return { why: `a file name has at most ${NAME_LENGTH} characters` };
    if (!/^[A-Za-z0-9._-]+$/.test(name)) return { why: `${name} is no plain file name: it holds letters, digits, dots, hyphens and underscores only` };
    if (name === "." || name === "..") return { why: `${name} names a folder, not a file` };
    return { kind, name };
  }

  // Rule 71: an output block is header lines, an empty line and the text as it was printed. The six names are written
  // in this order and read in any order and case.
  const OUTPUT_NAMES = ["python", "duckdb", "packages", "extensions", "exit", "stopped"];
  const HEADER_LINE = new RegExp(`^(${OUTPUT_NAMES.join("|")}):(.*)$`, "i");
  const BLANK = /^[ \t]*$/;

  // The form is full with the empty line after the header, lenient with header lines run straight into the text, and
  // none when the first line is neither a header line nor empty, so that the block is all text. A version other than
  // v1 is not read at all.
  function readOutput(info, content) {
    const [kind, ...version] = words(info);
    if (!kind || kind.toLowerCase() !== "output") return null;
    if (version.length && version.join(" ") !== "v1") return { version: version.join(" "), plain: true };
    const rows = splitLines(content || "");
    const fields = [];
    let at = 0;
    for (let m; at < rows.length && (m = HEADER_LINE.exec(rows[at])); at += 1) fields.push([m[1].toLowerCase(), bare(m[2])]);
    let form = "full";
    if (at < rows.length && BLANK.test(rows[at])) at += 1;
    else form = fields.length ? "lenient" : "none";
    return { version: version.length ? "v1" : null, plain: false, fields, form, text: lineEnded(rows.slice(at)) };
  }

  const LINE_BREAK = /[\n\v\f\r\u0085\u2028\u2029]/;
  // What Markdown makes of a text as it reads it: a carriage return ends a line, and a NUL is the replacement
  // character. The writer does the same, so that what it writes reads back as it was given.
  const asRead = (text) => text.replace(/\r\n?/g, "\n").replace(/\0/g, "\uFFFD");

  // A value may be a list, written joined by commas; a value left empty is left out, and so is an exit status of 0. A
  // text that does not end in a line end gets one, since the fence closes on a line of its own.
  function writeOutput(header, text) {
    const given = header || {};
    const unknown = Object.keys(given).find((name) => !OUTPUT_NAMES.includes(name));
    if (unknown !== undefined) throw new Error(`an output's header has no field ${JSON.stringify(unknown)}`);
    const rows = [];
    for (const name of OUTPUT_NAMES) {
      const raw = given[name];
      const value = bare(Array.isArray(raw) ? raw.join(", ") : raw == null ? "" : String(raw)).replace(/\0/g, "\uFFFD");
      if (LINE_BREAK.test(value)) throw new Error(`the ${name} of an output's header is one line`);
      if (value && !(name === "exit" && value === "0")) rows.push(`${name}: ${value}`);
    }
    const printed = asRead(text || "");
    const body = `${lineEnded(rows)}\n${printed}${printed && !printed.endsWith("\n") ? "\n" : ""}`;
    const fence = "`".repeat((body.match(/`+/g) || []).reduce((most, run) => Math.max(most, run.length), 2) + 1);
    return `${fence}output v1\n${body}${fence}\n`;
  }

  // An empty value says nothing, as if its line were not there.
  const fieldOf = (output, name) => (output.fields.find(([n, value]) => n === name && value) || [null, null])[1];
  const failed = (output) => !!fieldOf(output, "exit") && fieldOf(output, "exit") !== "0";
  const stopped = (output) => !!fieldOf(output, "stopped");

  // What an output says it ran on, read leniently so that the line duckdb -version prints will do: the first version
  // number in its duckdb field, and a source id of ten hexadecimal digits anywhere in it.
  function duckdbOf(value) {
    const version = /\d+\.\d+\.\d+[\w.+-]*/.exec(value || "");
    const source = /\b[0-9a-f]{10}\b/.exec(value || "");
    return { version: version ? version[0] : bare(value || ""), source: source ? source[0] : null };
  }

  function outputLabel(output) {
    const duckdb = fieldOf(output, "duckdb");
    const python = fieldOf(output, "python");
    return duckdb ? duckdbOf(duckdb).version : python ? `python ${python}` : "not said";
  }

  // Rule 77: the table DuckDB's command line program draws, read back into cells. It is read only when every line of
  // it has the form DuckDB draws, so that any other text, a table of another program among them, stays text. A value
  // that holds the line between cells makes the table text too.
  const TOP = /^┌─+(?:┬─+)*┐$/;
  const MIDDLE = /^├─+(?:┼─+)*┤$/;
  const BOTTOM = /^└─+(?:┴─+)*┘$/;
  const FOOT = /^ +(?:(?:\d[\d,.]* rows?|\(\d[\d,.]* shown\)|\d[\d,.]* columns?|use \.last to show entire result) *)+$/;
  const ROW_DOT = "·";
  const LEFT_OUT = "…";

  const widthsOf = (border) => border.slice(1, -1).split(/[┬┼┴]/).map((run) => run.length).join(" ");

  function cellsOf(row, count) {
    if (row.length < 2 || row[0] !== "│" || row[row.length - 1] !== "│") return null;
    const cells = row.slice(1, -1).split("│");
    if (cells.length !== count || cells.some((cell) => cell[0] !== " " || cell[cell.length - 1] !== " ")) return null;
    return cells.map((cell) => cell.replace(/^ +| +$/g, ""));
  }

  // The table that starts at a row, and the row after it, or null. Under the names may stand their types; DuckDB
  // marks the rows it left out with a line of dots, where the reading keeps how many rows came before it.
  function boxAt(rows, start) {
    const widths = widthsOf(rows[start]);
    const count = widths.split(" ").length;
    const cellRows = (from) => {
      const found = [];
      for (let at = from; at < rows.length && rows[at][0] === "│"; at += 1) found.push(cellsOf(rows[at], count));
      return found;
    };
    const head = cellRows(start + 1);
    let at = start + 1 + head.length;
    let body = [];
    if (at < rows.length && MIDDLE.test(rows[at]) && widthsOf(rows[at]) === widths) {
      body = cellRows(at + 1);
      at += 1 + body.length;
      if (!body.length) return null;
    }
    if (head.length < 1 || head.length > 2 || [...head, ...body].some((cells) => !cells)) return null;
    if (at >= rows.length || !BOTTOM.test(rows[at]) || widthsOf(rows[at]) !== widths) return null;
    at += 1;
    const footer = [];
    const footLines = [];
    for (; at < rows.length && FOOT.test(rows[at]); at += 1) {
      footLines.push(rows[at].trim());
      footer.push(...rows[at].trim().split(/ {2,}/));
    }
    const { kept, gap } = leftOut(body, footLines.join(" "));
    const [names, types] = [head[0], head[1] || null];
    const gapColumn = names.findIndex((name, c) => name === LEFT_OUT && (!types || types[c] === LEFT_OUT) && kept.every((cells) => cells[c] === LEFT_OUT));
    return { box: { names, types, rows: kept, gap, gapColumn: gapColumn < 0 ? null : gapColumn, footer }, end: at };
  }

  // DuckDB draws the rows it left out as lines of dots, drawn as values are, and says under the table how many rows it
  // shows of how many. Only then are lines of dots rows left out, and only those right after the first half of the
  // rows shown, rounded up, as many as there are lines beyond the rows shown: a value that is a dot looks the same.
  const count = (digits) => Number(digits.replace(/[,.]/g, ""));
  function leftOut(body, foot) {
    const said = /(\d[\d,.]*) rows? \((\d[\d,.]*) shown\)/.exec(foot);
    const shown = said ? count(said[2]) : 0;
    const missing = said && shown < count(said[1]) ? body.length - shown : 0;
    const at = Math.ceil(shown / 2);
    const dots = (cells) => cells.includes(ROW_DOT) && cells.every((cell) => cell === ROW_DOT || cell === LEFT_OUT);
    if (missing <= 0 || at + missing > body.length || !body.slice(at, at + missing).every(dots)) return { kept: body, gap: null };
    return { kept: [...body.slice(0, at), ...body.slice(at + missing)], gap: at };
  }

  // A printed text as its parts: each table of DuckDB's in it, and the text around them, with the row each starts on.
  function outputParts(text) {
    const rows = splitLines(text || "");
    const parts = [];
    let from = 0;
    let at = 0;
    while (at < rows.length) {
      const found = TOP.test(rows[at]) ? boxAt(rows, at) : null;
      if (!found) {
        at += 1;
        continue;
      }
      if (at > from) parts.push({ kind: "text", text: lineEnded(rows.slice(from, at)), line: from });
      parts.push({ kind: "table", text: lineEnded(rows.slice(at, found.end)), line: at, box: found.box });
      from = at = found.end;
    }
    if (from < rows.length) parts.push({ kind: "text", text: lineEnded(rows.slice(from)), line: from });
    return parts;
  }

  // The one table a printed text is, blank lines around it allowed, or null when it is no such table.
  function readBox(text) {
    const parts = outputParts(text);
    const tables = parts.filter((p) => p.kind === "table");
    return tables.length === 1 && parts.every((p) => p.kind === "table" || !p.text.trim()) ? tables[0].box : null;
  }

  // Outputs are the same when their texts are; each group holds the outputs of one text, in the order they stand.
  function compareOutputs(texts) {
    const groups = [];
    texts.forEach((text, i) => {
      const group = groups.find((g) => texts[g[0]] === text);
      if (group) group.push(i);
      else groups.push([i]);
    });
    return { same: groups.length === 1, groups };
  }

  // Which cells of a table differ from the base table. Rows are paired first by a diff of their text, so that a row
  // that came or went is marked whole and the rows around it are not; within a changed stretch the rows pair in order.
  // Cells are compared only between paired rows, and names and types by their column.
  function differentCells(base, table) {
    const differ = (cells, others) => cells.map((cell, c) => !others || cell !== others[c]);
    const asLine = (cells) => cells.join("\u0000");
    const ops = lineOps(base.rows.map(asLine), table.rows.map(asLine));
    const rows = [];
    let [b, t] = [0, 0];
    for (let k = 0; k < ops.length; ) {
      if (ops[k][0] === "same") {
        rows.push(table.rows[t].map(() => false));
        [b, t, k] = [b + 1, t + 1, k + 1];
        continue;
      }
      const went = [];
      const came = [];
      for (; k < ops.length && ops[k][0] !== "same"; k += 1) {
        if (ops[k][0] === "del") went.push(b++);
        else came.push(t++);
      }
      came.forEach((row, n) => rows.push(differ(table.rows[row], n < went.length ? base.rows[went[n]] : null)));
    }
    return { names: differ(table.names, base.names), types: table.types ? differ(table.types, base.types) : [], rows };
  }

  // A search for the middle of a diff goes this far, counted as the lines of its stretch times the edits it tried, and
  // a stretch it does not reach the middle of within that counts as changed whole, so that two outputs of 64 KiB
  // that share little stay fast.
  const MOST_WORK = 64000000;

  // Myers' diff, as git's: the fewest lines taken out of the first text and put into the second, whatever lines
  // repeat, found from both ends towards the middle so that it needs memory for the lines alone. Each line is the
  // same, taken out of the first text, or put into the second; in a stretch of changes those taken out come first.
  function lineOps(a, b) {
    const ids = new Map();
    const id = (line) => {
      let n = ids.get(line);
      if (n === undefined) {
        n = ids.size;
        ids.set(line, n);
      }
      return n;
    };
    const x = Int32Array.from(a, id);
    const y = Int32Array.from(b, id);
    const ops = [];
    diffStretch(x, 0, x.length, y, 0, y.length, (op, n) => ops.push([op, op === "add" ? b[n] : a[n]]));
    const out = [];
    for (let i = 0; i < ops.length; ) {
      if (ops[i][0] === "same") {
        out.push(ops[i]);
        i += 1;
        continue;
      }
      let j = i;
      while (j < ops.length && ops[j][0] !== "same") j += 1;
      for (const want of ["del", "add"]) for (let n = i; n < j; n += 1) if (ops[n][0] === want) out.push(ops[n]);
      i = j;
    }
    return out;
  }

  function diffStretch(x, a0, a1, y, b0, b1, emit) {
    let head = 0;
    while (a0 + head < a1 && b0 + head < b1 && x[a0 + head] === y[b0 + head]) head += 1;
    for (let n = 0; n < head; n += 1) emit("same", a0 + n);
    a0 += head;
    b0 += head;
    let tail = 0;
    while (a1 - tail > a0 && b1 - tail > b0 && x[a1 - 1 - tail] === y[b1 - 1 - tail]) tail += 1;
    a1 -= tail;
    b1 -= tail;
    const split = a0 < a1 && b0 < b1 ? middleOf(x, a0, a1, y, b0, b1) : null;
    if (split) {
      diffStretch(x, a0, split[0], y, b0, split[1], emit);
      diffStretch(x, split[0], a1, y, split[1], b1, emit);
    } else {
      for (let n = a0; n < a1; n += 1) emit("del", n);
      for (let n = b0; n < b1; n += 1) emit("add", n);
    }
    for (let n = 0; n < tail; n += 1) emit("same", a1 + n);
  }

  // A point on a shortest path through the stretch, where the paths from its start and from its end meet, or null when
  // the search would go past its work; the halves on either side of it are each shorter than the whole.
  function middleOf(x, a0, a1, y, b0, b1) {
    const n = a1 - a0;
    const m = b1 - b0;
    const most = Math.min(Math.ceil((n + m) / 2), Math.floor(MOST_WORK / (n + m)));
    const off = most + 1;
    const forward = new Int32Array(2 * most + 3).fill(-1);
    const backward = new Int32Array(2 * most + 3).fill(-1);
    forward[off + 1] = 0;
    backward[off + 1] = 0;
    const delta = n - m;
    const odd = delta % 2 !== 0;
    let [startF, endF, startB, endB] = [0, 0, 0, 0];
    for (let d = 0; d <= most; d += 1) {
      for (let k = -d + startF; k <= d - endF; k += 2) {
        let i = k === -d || (k !== d && forward[off + k - 1] < forward[off + k + 1]) ? forward[off + k + 1] : forward[off + k - 1] + 1;
        let j = i - k;
        while (i < n && j < m && x[a0 + i] === y[b0 + j]) {
          i += 1;
          j += 1;
        }
        forward[off + k] = i;
        if (i > n) endF += 2;
        else if (j > m) startF += 2;
        else if (odd) {
          const c = off + delta - k;
          if (c >= 0 && c < forward.length && backward[c] !== -1 && i >= n - backward[c]) return [a0 + i, b0 + j];
        }
      }
      for (let k = -d + startB; k <= d - endB; k += 2) {
        let i = k === -d || (k !== d && backward[off + k - 1] < backward[off + k + 1]) ? backward[off + k + 1] : backward[off + k - 1] + 1;
        let j = i - k;
        while (i < n && j < m && x[a1 - 1 - i] === y[b1 - 1 - j]) {
          i += 1;
          j += 1;
        }
        backward[off + k] = i;
        if (i > n) endB += 2;
        else if (j > m) startB += 2;
        else if (!odd) {
          const c = off + delta - k;
          if (c >= 0 && c < forward.length && forward[c] !== -1 && forward[c] >= n - i) return [a0 + forward[c], b0 + forward[c] - (c - off)];
        }
      }
    }
    return null;
  }

  const diffLines = (one, other) => lineOps(splitLines(one || ""), splitLines(other || ""));

  // The lines a diff of two outputs compares: a table's names, types, rows and footer as rows of cells, so that a
  // column that grew wider changes no line; text as it is.
  const CELL_GAP = " │ ";
  const GAP_LINE = "· · ·";
  function comparableLines(text) {
    return outputParts(text).flatMap((part) => {
      if (part.kind === "text") return splitLines(part.text);
      const box = part.box;
      const rows = box.rows.map((cells) => cells.join(CELL_GAP));
      if (box.gap != null) rows.splice(box.gap, 0, GAP_LINE);
      return [box.names.join(CELL_GAP), ...(box.types ? [box.types.join(CELL_GAP)] : []), ...rows, ...(box.footer.length ? [box.footer.join("  ")] : [])];
    });
  }

  // What of an output differs from the base output: its lines that the line diff puts in, and the cells of each of
  // its tables against the base's table of the same place.
  function outputMarks(base, other, baseParts, otherParts) {
    const lines = new Set();
    let n = 0;
    for (const [op] of diffLines(base, other)) {
      if (op === "add") lines.add(n);
      if (op !== "del") n += 1;
    }
    const baseTables = baseParts.filter((p) => p.kind === "table");
    const tables = otherParts
      .filter((p) => p.kind === "table")
      .map((p, k) => (baseTables[k] ? differentCells(baseTables[k].box, p.box) : differentCells({ names: [], types: [], rows: [] }, p.box)));
    return { lines, tables };
  }

  // Rule 70: the blocks of one text that carry one file name and one kind are the parts of one script, in order.
  function countParts(runs) {
    const totals = new Map();
    for (const run of runs) if (run.script) totals.set(run.script, (totals.get(run.script) || 0) + 1);
    return totals;
  }

  const QUOTED_BLANK = /^[\s>]*$/;

  // Outputs follow a runnable block with blank lines alone between, as fenced blocks of their own beside it; the first
  // block that is no output of v1 ends them. A count that the env brings counts the parts of a text rendered in pieces,
  // and its textKey names the text for the page, which finds each block by its place among the text's blocks.
  let textsRendered = 0;
  function runs(state) {
    const env = state.env;
    if (env.runText == null) {
      textsRendered += 1;
      env.runText = textsRendered;
    }
    if (!env.runParts) env.runParts = new Map();
    if (env.runIndex == null) env.runIndex = 0;
    const tokens = state.tokens;
    const src = state.src.split("\n");
    const blankBetween = (from, to) => src.slice(from, to).every((row) => QUOTED_BLANK.test(row));
    const found = [];
    for (let i = 0; i < tokens.length; i += 1) {
      const t = tokens[i];
      if (t.type !== "fence") continue;
      const run = runLine(t.info);
      if (!run) {
        const o = readOutput(t.info, t.content);
        if (o) t.meta = o.plain ? { version: o.version } : { orphan: true };
        continue;
      }
      if (run.why) {
        t.meta = { why: run.why };
        continue;
      }
      const outputs = [];
      let last = i;
      for (let next = tokens[i + 1]; next && next.type === "fence" && next.level === t.level && blankBetween(tokens[last].map[1], next.map[0]); next = tokens[last + 1]) {
        const o = readOutput(next.info, next.content);
        if (!o || o.plain) break;
        last += 1;
        next.meta = { output: true };
        outputs.push(Object.assign(o, { lines: [next.map[0] + 1, next.map[1]] }));
      }
      const script = run.name ? `${run.kind} ${run.name}` : null;
      const part = script ? (env.runParts.get(script) || 0) + 1 : 1;
      if (script) env.runParts.set(script, part);
      const block = { kind: run.kind, name: run.name, code: t.content, outputs, part, parts: 1, script, textId: env.runText, textKey: env.textKey ? JSON.stringify(env.textKey) : null, index: env.runIndex, lines: [t.map[0] + 1, t.map[1]], fence: t.markup };
      env.runIndex += 1;
      t.meta = { run: block, last };
      found.push(t.meta.run);
      i = last;
    }
    const totals = env.runTotals || countParts(found);
    for (const run of found) if (run.script) run.parts = Math.max(run.part, totals.get(run.script) || 0);
  }

  // The runnable blocks of one Markdown text in order, each with its kind, file name, code, the lines it stands on
  // counted from 1, its outputs, and which part of its script it is, of how many.
  function readRunBlocks(text) {
    return mdPlain
      .parse(text || "", {})
      .filter((t) => t.meta && t.meta.run)
      .map((t) => t.meta.run);
  }

  // Rule 78: the text with the outputs of a run after the blocks that ran, each in place of every output that stood
  // after it. Each write names a block by its index among the text's runnable blocks and gives the output blocks, as
  // writeOutput writes them. A block in a quote or a list item gives each line it adds the marks of its own first line,
  // a fence the text never closed is closed first, and a text whose lines end in a carriage return and a line feed
  // gets lines that end so too.
  function putOutputs(text, writes) {
    let rows = (text || "").split("\n");
    const cr = /\r\n/.test(text || "") ? "\r" : "";
    const blocks = readRunBlocks(text);
    for (const w of writes.slice().sort((a, b) => b.index - a.index)) {
      const b = blocks[w.index];
      if (!b) throw new Error(`the text holds no runnable block ${w.index + 1}`);
      const first = rows[b.lines[0] - 1];
      const mark = first.slice(0, first.indexOf(b.fence)).replace(/[^>\s]/g, " ");
      const end = b.lines[1];
      const closing = new RegExp(`^[ \\t>]*${b.fence[0] === "~" ? "~" : "`"}{${b.fence.length},}[ \\t]*\\r?$`);
      const closed = end > b.lines[0] && closing.test(rows[end - 1]);
      const last = b.outputs.length ? b.outputs[b.outputs.length - 1].lines[1] : end;
      const put = closed ? [] : [mark + b.fence];
      for (const block of w.outputs) put.push(mark.trimEnd(), ...splitLines(block).map((row) => (row ? mark + row : mark.trimEnd())));
      // A line ends in the carriage return only where a line feed follows it, as one does unless nothing comes after.
      const ended = put.map((row, n) => (n < put.length - 1 || last < rows.length ? row + cr : row));
      if (cr && last >= rows.length && end > 0 && !rows[end - 1].endsWith("\r")) rows[end - 1] += cr;
      rows = [...rows.slice(0, end), ...ended, ...rows.slice(last)];
    }
    return rows.join("\n");
  }

  // Of what a run prints the page keeps text: terminal escape sequences, as the colours DuckDB's command line program
  // prints in some cases even into a pipe, in their two byte and their one byte forms and also cut off, and every
  // control character but the tab and the line ends, are taken out; an escape that begins no sequence goes alone.
  const ESCAPES = new RegExp(
    [
      "(?:\\x1b\\[|\\x9b)[\\x30-\\x3f]*[\\x20-\\x2f]*[\\x40-\\x7e]?",
      "(?:\\x1b[\\]PX^_]|[\\x90\\x98\\x9d\\x9e\\x9f])[^\\x07\\x1b\\x9c\\n]*(?:\\x07|\\x1b\\\\|\\x9c)?",
      "\\x1b[\\x20-\\x2f]+[\\x30-\\x7e]?",
      "[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f-\\x9f]",
    ].join("|"),
    "g",
  );
  const printable = (text) => (text || "").replace(ESCAPES, "");

  // Python's own modules, as sys.stdlib_module_names of Python 3.14 lists them, the private ones aside.
  const PYTHONS_OWN = new Set(
    "__future__ abc annotationlib antigravity argparse array ast asyncio atexit base64 bdb binascii bisect builtins bz2 cProfile calendar cmath cmd code codecs codeop collections colorsys compileall compression concurrent configparser contextlib contextvars copy copyreg csv ctypes curses dataclasses datetime dbm decimal difflib dis doctest email encodings ensurepip enum errno faulthandler fcntl filecmp fileinput fnmatch fractions ftplib functools gc genericpath getopt getpass gettext glob graphlib grp gzip hashlib heapq hmac html http idlelib imaplib importlib inspect io ipaddress itertools json keyword linecache locale logging lzma mailbox marshal math mimetypes mmap modulefinder msvcrt multiprocessing netrc nt ntpath nturl2path numbers opcode operator optparse os pathlib pdb pickle pickletools pkgutil platform plistlib poplib posix posixpath pprint profile pstats pty pwd py_compile pyclbr pydoc pydoc_data pyexpat queue quopri random re readline reprlib resource rlcompleter runpy sched secrets select selectors shelve shlex shutil signal site smtplib socket socketserver sqlite3 sre_compile sre_constants sre_parse ssl stat statistics string stringprep struct subprocess symtable sys sysconfig syslog tabnanny tarfile tempfile termios textwrap this threading time timeit tkinter token tokenize tomllib trace traceback tracemalloc tty turtle turtledemo types typing unicodedata unittest urllib uuid venv warnings wave weakref webbrowser winreg winsound wsgiref xml xmlrpc zipapp zipfile zipimport zlib zoneinfo".split(" "),
  );

  // The modules a Python block imports, by their top name, in the order they come: none of Python's own and no
  // relative import. A line may hold several statements, apart by semicolons.
  function imports(code) {
    const found = [];
    for (const row of splitLines(code || "").flatMap((line) => line.split(";"))) {
      const plain = /^\s*import\s+(.+)$/.exec(row);
      const from = /^\s*from\s+([\w.]+)\s+import\b/.exec(row);
      const names = plain ? plain[1].split(",").map((part) => part.trim().split(/\s+/)[0]) : from ? [from[1]] : [];
      for (const name of names) {
        const top = name.split(".")[0];
        if (/^[A-Za-z_]\w*$/.test(top) && !PYTHONS_OWN.has(top) && !found.includes(top)) found.push(top);
      }
    }
    return found;
  }

  // The index of the runnable block whose lines, its fences among them, hold the caret, or null.
  function runBlockAt(text, caret) {
    const line = (text || "").slice(0, caret).split("\n").length;
    const found = readRunBlocks(text).find((b) => b.lines[0] <= line && line <= b.lines[1]);
    return found ? found.index : null;
  }

  // An output block as the page reads it back.
  function readWritten(block) {
    const t = mdPlain.parse(block, {}).find((x) => x.type === "fence");
    return readOutput(t.info, t.content);
  }

  // A runnable block's text, with a fence longer than any run of backticks in its code.
  function runBlockText(kind, name, code) {
    const body = code.endsWith("\n") ? code : `${code}\n`;
    const fence = "`".repeat(Math.max(2, ...(body.match(/`+/g) || []).map((run) => run.length)) + 1);
    return `${fence}${kind} run${name ? ` ${name}` : ""}\n${body}${fence}\n`;
  }

  // The page keeps what a reader chose on a block, its view, Table or Text, and an output shown in full, under a key
  // made from the block's text, so that a redraw shows the block as it was left.
  let runChoice = () => null;
  function keepRunChoices(choice) {
    runChoice = choice;
  }

  // The length beside the hash keeps two texts of one hash apart unless their lengths are equal too.
  function keyOf(text) {
    let hash = 2166136261;
    for (let i = 0; i < text.length; i += 1) hash = Math.imul(hash ^ text.charCodeAt(i), 16777619);
    return `${(hash >>> 0).toString(36)}.${text.length.toString(36)}`;
  }

  const KIND_WORDS = { python: "Python", sql: "SQL" };
  const FOLD_LINES = 30;
  // A folded output or diff is built only as far as its fold shows, since the markup of thousands of rows is most of
  // what a redraw costs; Show all builds the rest.
  const FOLDED_LINES = 30;
  const WIDE_LINE = 70;
  const NUMERIC = /^(?:u?int\d*|u?(?:tiny|small|big|huge)int|integer|double|float\d*|real|decimal(?:\(.*\))?|numeric(?:\(.*\))?|bignum|varint)$/i;
  const icon = (body) => `<svg class="ic" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  const PLAY = icon('<path d="M5 3.5v9l7-4.5z" fill="currentColor"/>');
  const COPY = icon('<rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V3.5a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2"/>');
  const BEFORE = icon('<path d="M10 4L6 8l4 4"/>');
  const AFTER = icon('<path d="M6 4l4 4-4 4"/>');
  const SAME = icon('<path d="M3 8.5l3 3 7-7"/>');

  const andList = (items) => (items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`);
  const COLOURS = 6;
  const groupClass = (group) => (group == null ? "" : ` rl-g${group % COLOURS}`);
  const chipHtml = (text, group, hook) => `<span class="rl-chip${groupClass(group)}"${hook ? ` data-rl="${hook}"` : ""}>${escapeHtml(text)}</span>`;
  const differs = (yes) => (yes ? ' class="rl-dif" data-rl="differs"' : "");

  function segHtml(act, hook, attr, options, current) {
    const buttons = options.map(([value, label]) => `<button type="button" class="${value === current ? "on" : ""}" data-act="${act}" data-rl="${hook}" data-${attr}="${value}" aria-pressed="${value === current}">${label}</button>`);
    return `<span class="rl-seg" role="group">${buttons.join("")}</span>`;
  }

  function fieldsHtml(output, group) {
    const kv = (text) => `<span class="rl-out-kv">${escapeHtml(text)}</span>`;
    const shown = output.fields.map(([name, value]) => {
      if (!value) return "";
      if (name === "duckdb") {
        const read = duckdbOf(value);
        return chipHtml(`duckdb ${read.version}`, group) + (read.source ? kv(read.source) : "");
      }
      if (name === "python") return kv(`python ${value}`);
      if (name === "packages") return value.split(",").map(bare).filter(Boolean).map(kv).join("");
      if (name === "exit") return value !== "0" ? `<span class="rl-chip rl-chip-bad">exit ${escapeHtml(value)}</span>` : kv(`exit ${value}`);
      if (name === "stopped") return `<span class="rl-chip rl-chip-stop">stopped: ${escapeHtml(value)}</span>`;
      return kv(`${name}: ${value}`);
    });
    if (!fieldOf(output, "duckdb") && !fieldOf(output, "python")) shown.push('<span class="rl-chip rl-chip-none" data-rl="output-unsaid">does not say what it ran on</span>');
    if (output.form === "lenient") shown.push('<span class="rl-out-note" data-rl="output-lenient" title="No empty line follows the header, so it ends at the first line that names none of the six fields">header read leniently</span>');
    return shown.join("");
  }

  function textHtml(text, marked, from, most) {
    return splitLines(text)
      .slice(0, most)
      .map((row, n) => (marked && marked.has(from + n) ? `<span${differs(true)}>${escapeHtml(row)}</span>` : escapeHtml(row)))
      .join("\n");
  }

  function boxHtml(box, cells, most) {
    const numeric = box.names.map((_, c) => !!box.types && NUMERIC.test(box.types[c]));
    const cls = (c, more) => [numeric[c] ? "rl-num" : "", c === box.gapColumn ? "rl-gapcol" : "", ...(more || [])].filter(Boolean).join(" ");
    const head = box.names
      .map((name, c) => {
        const type = box.types ? `<span class="rl-type"><span${differs(cells && cells.types[c])}>${escapeHtml(box.types[c])}</span></span>` : "";
        return `<th class="${cls(c)}"><span class="rl-name"><span${differs(cells && cells.names[c])}>${escapeHtml(name)}</span></span>${type}</th>`;
      })
      .join("");
    const rowHtml = (row, r) =>
      `<tr>${row
        .map((cell, c) => {
          const marked = !!(cells && cells.rows[r] && cells.rows[r][c]);
          return `<td class="${cls(c, [cell === "NULL" ? "rl-null" : "", marked ? "rl-dif" : ""])}"${marked ? ' data-rl="differs"' : ""}>${escapeHtml(cell)}</td>`;
        })
        .join("")}</tr>`;
    const all = box.rows.length + (box.gap == null ? 0 : 1);
    const upTo = Math.min(all, most);
    const rows = [];
    for (let r = 0, shown = 0; shown < upTo; shown += 1) {
      if (r === box.gap && rows.length === box.gap) rows.push(`<tr class="rl-gap"><td colspan="${box.names.length}" title="Rows DuckDB left out">${GAP_LINE}</td></tr>`);
      else {
        rows.push(rowHtml(box.rows[r], r));
        r += 1;
      }
    }
    const foot = box.footer.length && upTo === all ? `<div class="rl-drawn-foot">${box.footer.map((part) => `<span>${escapeHtml(part)}</span>`).join("")}</div>` : "";
    return `<div class="rl-drawn" data-rl="output-table"><table><thead><tr>${head}</tr></thead><tbody>${rows.join("")}</tbody></table>${foot}</div>`;
  }

  // HTML drops a line end right after the tag that opens a pre, so one is written there for it to drop.
  const preHtml = (cls, hook, html) => `<pre class="${cls}"${hook ? ` data-rl="${hook}"` : ""}>\n${html}</pre>`;

  const foldHtml = (hook, count, open) => {
    const all = `Show all ${count} lines`;
    return `<button type="button" class="link rl-out-fold" data-act="run-fold" data-rl="${hook}" data-shut="${all}" data-open="Show less">${open ? "Show less" : all}</button>`;
  };

  // One output: its header read as chips, and its text or its tables read into cells, as the reader chose; only the
  // one that shows is built. Marks say what differs from the base output it is compared with.
  function outputHtml(output, parts, key, group, marks, where) {
    const tables = parts.some((p) => p.kind === "table");
    const as = tables ? runChoice(key, "as") || "table" : "text";
    const count = splitLines(output.text).length;
    const long = count > FOLD_LINES;
    const open = long && runChoice(key, "fold") === "open";
    const toggle = tables ? segHtml("run-as", "output-as", "as", [["table", "Table"], ["text", "Text"]], as) : "";
    const copy = `<button type="button" class="rl-icon" data-act="run-copy" data-rl="output-copy" title="Copy the output as it is stored" aria-label="Copy the output" data-text="${escapeHtml(output.text)}">${COPY}</button>`;
    let shown = '<p class="rl-out-none">Printed nothing.</p>';
    let left = long && !open ? FOLDED_LINES : Infinity;
    if (output.text && as === "text") shown = preHtml("rl-out-text", "output-text", textHtml(output.text, marks && marks.lines, 0, left));
    else if (output.text) {
      let tableNo = -1;
      const built = [];
      for (const p of parts) {
        if (left <= 0) break;
        if (p.kind === "text") {
          built.push(preHtml("rl-out-part", null, textHtml(p.text, marks && marks.lines, p.line, left)));
          left -= splitLines(p.text).length;
        } else {
          tableNo += 1;
          built.push(boxHtml(p.box, marks && marks.tables[tableNo], left));
          left -= p.box.rows.length + 1;
        }
      }
      shown = built.join("");
    }
    const cls = `rl-out${failed(output) ? " rl-failed" : stopped(output) ? " rl-stopped" : ""}`;
    return `<div class="${cls}" data-rl="output" data-form="${output.form}" data-as="${as}"${long ? ` data-fold="${open ? "open" : "shut"}"` : ""} data-run-key="${key}"${where}><div class="rl-out-head">${fieldsHtml(output, group)}<span class="grow"></span>${toggle}${copy}</div><div class="rl-out-body">${shown}</div>${long ? foldHtml("output-fold", count, open) : ""}</div>`;
  }

  // The line one, marked where it differs from the line other it stands for.
  function inlineMarks(one, other) {
    let p = 0;
    while (p < one.length && p < other.length && one[p] === other[p]) p += 1;
    let q = 0;
    while (q < one.length - p && q < other.length - p && one[one.length - 1 - q] === other[other.length - 1 - q]) q += 1;
    return `${escapeHtml(one.slice(0, p))}<mark${differs(true)}>${escapeHtml(one.slice(p, one.length - q))}</mark>${escapeHtml(one.slice(one.length - q))}`;
  }

  // The first most lines of a diff, built as far as they go.
  function opsLines(ops, most) {
    const out = [];
    const line = (op, html) => `<div class="rl-diff-line" data-op="${op}">${html}</div>`;
    for (let i = 0; i < ops.length && out.length < most; ) {
      if (ops[i][0] !== "del") {
        out.push(line(ops[i][0], escapeHtml(ops[i][1])));
        i += 1;
        continue;
      }
      let j = i;
      while (j < ops.length && ops[j][0] === "del") j += 1;
      let k = j;
      while (k < ops.length && ops[k][0] === "add") k += 1;
      // Lines are marked within only where as many went as came, so that each one taken out has its own put in.
      const went = j - i;
      const paired = went === k - j;
      for (let n = i; n < k && out.length < most; n += 1) {
        const [op, text] = ops[n];
        out.push(line(op, paired ? inlineMarks(text, ops[op === "del" ? n + went : n - went][1]) : escapeHtml(text)));
      }
      i = k;
    }
    return out;
  }

  // Several outputs of one block, compared with the first: side by side, one under another or as a diff, of which only
  // the view that shows is built. An output that ended otherwise than the first, by an exit status or a stop, is not
  // marked against it. Names, when given, stand for what the outputs ran on in the words over them.
  function outputsHtml(run, key, lined, names) {
    const outs = run.outputs;
    const parts = outs.map((o) => outputParts(o.text));
    const where = (o) => (lined ? ` data-ls="${o.lines[0]}" data-le="${o.lines[1]}"` : "");
    if (outs.length === 1) return `<div class="rl-outs" data-rl="outputs" data-run-key="${key}">${outputHtml(outs[0], parts[0], `${key}:0`, null, null, where(outs[0]))}</div>`;
    const texts = outs.map((o) => o.text);
    const { same, groups } = compareOutputs(texts);
    const groupOf = (i) => groups.findIndex((g) => g.includes(i));
    const labels = names || outs.map(outputLabel);
    const widest = texts.reduce((most, t) => splitLines(t).reduce((wide, row) => Math.max(wide, row.length), most), 0);
    const view = runChoice(key, "view") || (outs.length <= 3 && widest <= WIDE_LINE ? "side" : "stack");
    const verdict = same
      ? `${SAME}<b>The same output</b> on ${escapeHtml(andList(labels))}`
      : `<b>${groups.length} different outputs:</b> ${groups.map((g) => g.map((i) => chipHtml(labels[i], groupOf(i))).join("")).join(' <span class="muted">against</span> ')}`;
    const views = segHtml("run-view", "output-view", "view", [["side", "Side by side"], ["stack", "One under another"], ["diff", "Diff"]], view);
    const head = `<div class="rl-cmp-head"><span class="rl-cmp-verdict${same ? " rl-same" : ""}" data-rl="output-verdict" data-same="${same}">${verdict}</span><span class="grow"></span>${views}</div>`;
    let body;
    if (view === "diff") body = diffHtml(outs, texts, labels, `${key}:diff`, lined ? ` data-ls="${outs[0].lines[0]}" data-le="${outs[outs.length - 1].lines[1]}"` : "");
    else {
      const sameEnd = (o) => failed(o) === failed(outs[0]) && stopped(o) === stopped(outs[0]);
      const marks = (o, i) => (i && o.text !== outs[0].text && sameEnd(o) ? outputMarks(outs[0].text, o.text, parts[0], parts[i]) : null);
      body = `<div class="rl-cmp-cols">${outs.map((o, i) => outputHtml(o, parts[i], `${key}:${i}`, groupOf(i), marks(o, i), where(o))).join("")}</div>`;
    }
    return `<div class="rl-outs" data-rl="outputs" data-view="${view}" data-run-key="${key}">${head}${body}</div>`;
  }

  // The diff of the outputs, which takes the lines of them all, as they stand between the first and the last.
  function diffHtml(outs, texts, labels, key, where) {
    const baseLines = comparableLines(outs[0].text);
    const compared = outs.slice(1).map((o, n) => {
      const twin = texts.slice(0, n + 1).indexOf(o.text);
      if (twin >= 0) return { cap: `${labels[n + 1]}: the same as ${labels[twin]}`, ops: [] };
      return { cap: `${labels[0]}, in lines with a minus, against ${labels[n + 1]}, in lines with a plus`, ops: lineOps(baseLines, comparableLines(o.text)) };
    });
    const count = compared.reduce((sum, c) => sum + c.ops.length, 0);
    const long = count > FOLD_LINES;
    const open = long && runChoice(key, "fold") === "open";
    let left = long && !open ? FOLDED_LINES : Infinity;
    const shown = compared
      .map((c) => {
        const lines = opsLines(c.ops, Math.max(0, left));
        left -= c.ops.length;
        return `<div class="rl-diff-cap">${escapeHtml(c.cap)}</div>${lines.length ? `<div class="rl-diff-lines">${lines.join("")}</div>` : ""}`;
      })
      .join("");
    return `<div class="rl-cmp-diff" data-rl="output-diff"${long ? ` data-fold="${open ? "open" : "shut"}"` : ""} data-run-key="${key}"${where}><div class="rl-diff-body">${shown}</div>${long ? foldHtml("diff-fold", count, open) : ""}</div>`;
  }

  function fileChipHtml(run) {
    if (!run.name) return "";
    const step = (hook, to, icon, words) => {
      const there = to >= 1 && to <= run.parts;
      return `<button type="button" class="rl-part-go" data-act="run-part" data-rl="${hook}" data-to="${to}" aria-label="${there ? `Part ${to}` : words}" title="${there ? `Show part ${to}` : words}"${there ? "" : " disabled"}>${icon}</button>`;
    };
    const parts = run.parts > 1 ? `${step("part-before", run.part - 1, BEFORE, "No part before this one")}<span class="rl-part-n">part <b>${run.part}</b> of ${run.parts}</span>${step("part-after", run.part + 1, AFTER, "No part after this one")}` : "";
    const what = run.parts > 1 ? `The ${run.parts} blocks named ${run.name} are one script, run from its first part` : `The block is the script ${run.name}`;
    return `<span class="rl-run-file" data-rl="run-file" title="${escapeHtml(what)}"><code>${escapeHtml(run.name)}</code>${parts}</span>`;
  }

  const blockKey = (run) => keyOf(JSON.stringify([run.kind, run.name, run.code, run.outputs.map((o) => [o.fields, o.text])]));

  // Rule 78: what the page shows of running a block, its Run and what a run shows under the code, comes from the page,
  // which knows its runs.
  let runState = () => ({ go: `<span class="rl-run-go" data-rl="run-go"><button type="button" class="rl-run-btn" data-act="run-block" data-rl="run-block">${PLAY}Run</button></span>`, live: "" });
  function keepRunState(state) {
    runState = state;
  }

  // The outputs written after a block, drawn as the reader chose; lined gives each the lines it stands on.
  const blockOutputsHtml = (run, lined) => (run.outputs.length ? outputsHtml(run, blockKey(run), lined) : "");

  // Rule 77: a runnable block's head says its kind, its file and part, and what its outputs ran on, and holds Run. A
  // block drawn with its lines has its code and each output on lines of their own, and the block itself takes the lines
  // from its code to its last output.
  function runBlockHtml(run, lined) {
    const last = run.outputs.length ? run.outputs[run.outputs.length - 1].lines[1] : run.lines[1];
    const where = lined ? ` data-ls="${run.lines[0]}" data-le="${last}"` : "";
    const codeWhere = lined ? ` data-ls="${run.lines[0]}" data-le="${run.lines[1]}"` : "";
    const { groups } = compareOutputs(run.outputs.map((o) => o.text));
    const configs = run.outputs.map((o, i) => chipHtml(outputLabel(o), run.outputs.length > 1 ? groups.findIndex((g) => g.includes(i)) : null, "run-config")).join("");
    const state = runState(run);
    const head = `<div class="rl-run-head"><span class="rl-run-kind"><i></i>${KIND_WORDS[run.kind]}</span>${fileChipHtml(run)}${configs ? `<span class="rl-run-configs">${configs}</span>` : ""}<span class="grow"></span>${state.go}</div>`;
    const code = `<div class="rl-run-src"${codeWhere}>${head}<pre class="rl-run-code"><code class="hljs language-${run.kind}">${codeFenceHtml(run.code, run.kind)}</code></pre></div>`;
    const named = run.name ? ` data-name="${escapeHtml(run.name)}" data-script="${escapeHtml(run.script)}"` : "";
    const placed = run.textKey ? ` data-text-key="${escapeHtml(run.textKey)}" data-index="${run.index}"` : "";
    return `<div class="rl-run rl-run-${run.kind}${run.parts > 1 ? " rl-run-parts" : ""}" data-rl="runnable" data-kind="${run.kind}"${named} data-part="${run.part}" data-parts="${run.parts}" data-text="${run.textId}"${placed}${where}>${code}<div class="rl-run-live" data-rl="run-live">${state.live}</div>${blockOutputsHtml(run, lined)}</div>\n`;
  }

  function plainNote(meta) {
    if (meta.why) return `This block does not run: ${meta.why}.`;
    if (meta.version) return `An output block of version ${meta.version}, which this page does not read, so it is shown as it is.`;
    return meta.orphan ? "An output block that follows no runnable block, so it is shown as it is." : null;
  }

  function makeMd(withLines) {
    const md = window.markdownit({ html: false, linkify: true, typographer: false });
    md.core.ruler.push("redline_references", references);
    md.core.ruler.push("redline_links", links);
    md.core.ruler.push("redline_headings", headingIds);
    md.core.ruler.push("redline_boxes", boxes);
    md.core.ruler.push("redline_runs", runs);
    md.block.ruler.before("table", "redline_header", headerBlock);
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
      const meta = t.meta || {};
      if (meta.output) return "";
      // A block's own lines are its code block, and each output has its own, as the outputs in the diff together. The
      // block over all their lines takes what sits on a line none of them shows.
      if (meta.run) return runBlockHtml(meta.run, !!where(t));
      const lang = (t.info || "").trim().split(/\s+/)[0];
      const note = plainNote(meta);
      const noted = (html) => (note ? `<div class="rl-noted"${where(t)}><p class="rl-block-note" data-rl="block-note">${escapeHtml(note)}</p>${html("")}</div>\n` : html(where(t)));
      if (lang === "mermaid") return noted((at) => `<div class="rl-mermaid"${at}><pre class="mermaid">${escapeHtml(t.content)}</pre></div>\n`);
      const cls = lang ? ` language-${escapeHtml(lang)}` : "";
      return noted((at) => `<pre class="rl-code"${at}><code class="hljs${cls}">${codeFenceHtml(t.content, lang)}</code></pre>\n`);
    };
    md.renderer.rules.redline_header = (tokens, idx, options, env) => (env && env.noHeader ? "" : headerHtml(tokens[idx], where(tokens[idx])));
    md.renderer.rules.code_block = (tokens, idx) => {
      const t = tokens[idx];
      return `<pre class="rl-code"${where(t)}><code class="hljs">${escapeHtml(t.content)}</code></pre>\n`;
    };
    return md;
  }
  const mdLines = makeMd(true);
  const mdPlain = makeMd(false);

  // doc is the path of the file the text is, whose folder its relative links start from; more says what else the
  // rendering does: boxes lets checkboxes be ticked, noHeader leaves the header out, and part says the text is a
  // part of that file, which has no header of its own.
  function renderMarkdown(text, doc, more) {
    const el = document.createElement("div");
    el.className = "rl-md";
    el.innerHTML = mdLines.render(text || "", fileEnv(text, doc, more));
    return el;
  }

  const fileEnv = (text, doc, more) => Object.assign({ doc, raw: text || "" }, more);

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

  // Mermaid draws a diagram it cannot read as a picture of the error, which it marks with this role.
  const drawnDiagram = (block) => block.querySelector("pre.mermaid svg:not([aria-roledescription=error])");

  // The attributes whose value is a list of identifiers.
  const ID_LISTS = new Set(["id", "aria-activedescendant", "aria-controls", "aria-describedby", "aria-details", "aria-errormessage", "aria-flowto", "aria-labelledby", "aria-owns"]);

  // A copy of a drawn diagram that can stand in the page beside it: every identifier inside it gains the prefix, and
  // so does every reference to one, so that nothing in it names an element of the original. A reference is the value
  // of an href after its #, a url(#...) anywhere, a name in an attribute that lists identifiers, and a #name in a
  // selector of the style sheet; a colour or a text that only looks like one stays as it is.
  function renamedCopy(svg, prefix) {
    const copy = svg.cloneNode(true);
    const all = [copy, ...copy.querySelectorAll("*")];
    const ids = new Set(all.map((el) => el.id).filter(Boolean));
    const named = (id) => (ids.has(id) ? prefix + id : id);
    const urls = (text) => text.replace(/url\(\s*(["']?)#([^"')]+)\1\s*\)/g, (whole, quote, id) => (ids.has(id) ? `url(${quote}#${prefix}${id}${quote})` : whole));
    const selectors = (text) =>
      text.replace(/#((?:\\[^\n]|[\w-]|[^\x00-\x7f])+)/g, (whole, raw) => {
        const id = raw.replace(/\\(.)/g, "$1");
        return ids.has(id) ? `#${CSS.escape(prefix + id)}` : whole;
      });
    for (const el of all) {
      if (el.localName === "style") el.textContent = renamedSheet(el.textContent, selectors, urls);
      for (const a of el.attributes) {
        const value = ID_LISTS.has(a.name) ? a.value.replace(/\S+/g, named) : a.localName === "href" && a.value.startsWith("#") ? `#${named(a.value.slice(1))}` : urls(a.value);
        if (value !== a.value) a.value = value;
      }
    }
    return copy;
  }

  // A style sheet's runs end at a brace: a run before { is a selector or an at-rule's prelude, whose quoted strings
  // name nothing, and a run before } holds declarations.
  function renamedSheet(text, selectors, urls) {
    let out = "";
    let run = [];
    for (const part of text.split(/("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[{}])/)) {
      if (part !== "{" && part !== "}") {
        run.push(part);
        continue;
      }
      out += (part === "{" ? run.map((p) => (/^["']/.test(p) ? p : selectors(p))).join("") : urls(run.join(""))) + part;
      run = [];
    }
    return out + urls(run.join(""));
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

  // The parts of a script are counted over the whole text, which a suggestion splits into pieces rendered apart.
  function renderBody(body, lines, opts) {
    const o = opts || {};
    const env = { doc: o.doc, comment: true, newTab: o.newTab, textKey: o.textKey, runTotals: countParts(readRunBlocks(body)) };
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

  // One line of a comment's text without a block around it, with the link definitions of the whole text and links
  // into the review given: the first line of a note on the list's row, rule 56.
  function renderInline(text, line, review) {
    const env = { comment: true, review };
    mdPlain.parse(text || "", env);
    return mdPlain.renderInline(line || "", env);
  }

  function renderMarkdownPlain(text, doc, more) {
    return mdPlain.render(text || "", fileEnv(text, doc, more));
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
    referenceUrl,
    splitLines,
    highlightLines,
    fileRows,
    sideBySide,
    rowHtml,
    decoded,
    threadAddress,
    showReview,
    repoPath,
    parseHeader,
    linkFiles,
    renderMarkdown,
    renderMarkdownPlain,
    leafBlocks,
    lineRange,
    blockForLine,
    markBlocks,
    renderMermaid,
    drawnDiagram,
    renamedCopy,
    anchorLines,
    rowMatchesAnchor,
    parseBody,
    renderBody,
    renderInline,
    suggestionBlock,
    relTime,
    syncScroll,
    runLine,
    readOutput,
    writeOutput,
    readRunBlocks,
    outputLabel,
    readBox,
    outputParts,
    compareOutputs,
    differentCells,
    diffLines,
    keepRunChoices,
    keepRunState,
    blockOutputsHtml,
    outputsHtml: (outputs, key, names) => outputsHtml({ outputs }, key, false, names),
    putOutputs,
    printable,
    imports,
    runBlockAt,
    readWritten,
    runBlockText,
    keyOf,
  };
})();
