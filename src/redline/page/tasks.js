// Epic and task files: what the page reads in them, and the text each change on the Tasks tab writes. Nothing here
// knows the page's state. The command reads the same files in tasks.py; tests/taskcases.py holds the cases both pass.
window.RedlineTasks = (function () {
  "use strict";
  const R = window.Redline;
  const FENCE = "-".repeat(3);
  const EPIC = ".epic.md";
  const TASK = ".task.md";
  const STATES = ["todo", "in progress", "paused", "complete", "cancelled"];
  const PULL_REQUEST = /^[A-Za-z0-9][A-Za-z0-9-]*\/[A-Za-z0-9._-]+#[0-9]+$/;
  const PROJECT = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
  const SCHEME = /^(?:[a-z][a-z\d+.-]*:|\/\/)/i;
  // How a task item's first line starts: spaces, a list marker, one to four spaces, and the link's opening bracket.
  // Markdown says whether the line is a list item and the bracket a link; this form is what the tab's changes of an
  // item rely on, so an item written otherwise is none to the tab.
  const MARKER = /^ *(?:[-*+]|\d{1,9}[.)]) {1,4}/;
  const TASK_LINE = /^ *(?:[-*+]|\d{1,9}[.)]) {1,4}\[/;
  // What stands before a checkbox on its line: quote marks, list markers, and space.
  const BOX = /^((?:[ \t>]*(?:[-*+]|\d{1,9}[.)])[ \t]+)*[ \t>]*)\[([ xX])\] /;
  // A path the page writes into a link as it is: letters, digits, dots, hyphens, underscores and slashes, which
  // neither Markdown nor a link reads as anything else.
  const PLAIN_PATH = /^[\p{L}\p{N}._\/-]+$/u;
  const md = window.markdownit({ html: false, linkify: true, typographer: false });

  const isTask = (path) => path.endsWith(TASK);
  const isEpic = (path) => path.endsWith(EPIC);
  const dirOf = (path) => (path.includes("/") ? path.slice(0, path.lastIndexOf("/") + 1) : "");
  const nameOf = (path) => path.slice(path.lastIndexOf("/") + 1);
  const byLine = (a, b) => a[0] - b[0] || (a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0);
  const bodyTokens = (text, header) => md.parse(text.split("\n").slice(header.body).join("\n"), {});
  // The lines of a text as Markdown numbers them, which also ends a line at a carriage return, and the line its
  // text starts on below the header, counted the same way.
  const linesOf = (text) => text.split(/\r\n?|\n/);
  const bodyAt = (text, header) => (header.body ? linesOf(text.split("\n").slice(0, header.body).join("\n")).length : 0);
  const RETURNS = "This file holds carriage returns (Windows line endings), which the Tasks tab does not write; Edit text changes such a file.";
  // Every change of a text splits it at line feeds, so it is made on a text without carriage returns only.
  function lf(text) {
    if (text.includes("\r")) throw new Error(RETURNS);
    return text.split("\n");
  }
  const blank = (line) => line != null && !line.trim();

  // The file a link names from the file doc, by its path from the repo's root: null for a link to another site or
  // out of the repo. href is the link as Markdown read it.
  function linkPath(doc, href) {
    if (SCHEME.test(href)) return null;
    return R.repoPath(doc, R.decoded(href.split("#")[0].split("?")[0]));
  }

  function relPath(from, to) {
    const a = dirOf(from).split("/").filter(Boolean);
    const b = to.split("/");
    let i = 0;
    while (i < a.length && i < b.length - 1 && a[i] === b[i]) i += 1;
    return "../".repeat(a.length - i) + b.slice(i).join("/");
  }

  const fieldOf = (header, key) => (header.ok ? header.fields.find((f) => f.key === key) : undefined);

  // Each value of a field with the line it is on: the items of a list, or the one value when it is not empty.
  function valuesOf(field) {
    if (!field) return [];
    if (!field.items) return field.value ? [[field.line, field.value]] : [];
    return field.items.map((item, i) => [field.block ? field.line + 1 + i : field.line, item]);
  }

  // The first level one heading after the header, or the file's name without its suffix.
  function titleOf(text, header, path) {
    const tokens = bodyTokens(text, header);
    const at = tokens.findIndex((t) => t.type === "heading_open" && t.tag === "h1");
    const title = at < 0 ? "" : tokens[at + 1].children.filter((c) => c.type === "text" || c.type === "code_inline").map((c) => c.content).join("").trim();
    return title || nameOf(path).replace(/\.(?:task|epic)\.md$/, "");
  }

  // The checkboxes of a text as the page renders them: the line each is on, counted from 1, and whether it is ticked.
  function boxesOf(text, header) {
    const tokens = bodyTokens(text, header);
    const out = [];
    for (let i = 2; i < tokens.length; i += 1) {
      if (tokens[i].type !== "inline" || tokens[i - 1].type !== "paragraph_open" || tokens[i - 2].type !== "list_item_open") continue;
      const first = tokens[i].children[0];
      const m = first && first.type === "text" && first.content.startsWith(tokens[i].content.slice(0, 4)) ? /^\[([ xX])\] /.exec(tokens[i].content) : null;
      if (m) out.push({ line: tokens[i].map[0] + bodyAt(text, header) + 1, checked: m[1] !== " " });
    }
    return out;
  }

  function headerProblems(header, what) {
    if (header.unclosed) return [[1, "the header that opens here is never closed by a second line of three hyphens"]];
    if (header.crlf) return [[1, "the file has Windows line endings, and a header needs lines that end in a line feed alone"]];
    if (!header.present) return [[1, `${what} opens with a header: its fields between two lines of three hyphens`]];
    return header.problems.slice();
  }

  // What a task waits for: an entry is a path as written, from the task's folder or, with a leading slash, from the
  // repo's root.
  function waitsFor(files, path) {
    const header = R.parseHeader(files.get(path));
    return valuesOf(fieldOf(header, "waits-for")).map(([line, raw]) => {
      const to = R.repoPath(path, raw);
      return { line, raw, path: to != null && isTask(to) && files.has(to) ? to : null };
    });
  }

  function waitsInACircle(files, path) {
    const seen = new Set();
    const stack = waitsFor(files, path).filter((w) => w.path).map((w) => w.path);
    while (stack.length) {
      const task = stack.pop();
      if (task === path) return true;
      if (seen.has(task)) continue;
      seen.add(task);
      for (const w of waitsFor(files, task)) if (w.path) stack.push(w.path);
    }
    return false;
  }

  // A task file as the page shows it, with what is wrong with it: rule 25. files maps every epic and task file's
  // path to its text.
  function readTask(files, path) {
    const text = files.get(path);
    const header = R.parseHeader(text);
    const boxed = boxesOf(text, header);
    const task = { path, text, header, title: titleOf(text, header, path), state: null, stateRaw: null, waits: [], requests: [], unknown: [], problems: [], boxes: { total: boxed.length, done: boxed.filter((b) => b.checked).length } };
    if (!header.ok) {
      task.problems = headerProblems(header, "a task file");
      return task;
    }
    const state = fieldOf(header, "state");
    if (!state || !valuesOf(state).length) task.problems.push([1, "the header has no state"]);
    else if (state.items) task.problems.push([state.line, "state takes one value"]);
    else {
      task.stateRaw = state.value;
      if (STATES.includes(state.value)) task.state = state.value;
      else task.problems.push([state.line, `"${state.value}" is no state; a state is one of ${STATES.join(", ")}`]);
    }
    task.waits = waitsFor(files, path);
    for (const w of task.waits) if (!w.path) task.problems.push([w.line, `it waits for ${w.raw}, which is no task file`]);
    const waits = fieldOf(header, "waits-for");
    if (waits && waitsInACircle(files, path)) task.problems.push([waits.line, "it waits for itself through the tasks it waits for"]);
    task.requests = valuesOf(fieldOf(header, "pull-requests")).map(([line, raw]) => ({ line, raw, ok: PULL_REQUEST.test(raw) }));
    for (const r of task.requests) if (!r.ok) task.problems.push([r.line, `"${r.raw}" is no pull request in the form owner/repo#N`]);
    task.unknown = header.fields.filter((f) => !["state", "waits-for", "pull-requests"].includes(f.key)).map((f) => ({ key: f.key, text: f.items ? f.items.join(", ") : f.value }));
    task.problems.sort(byLine);
    return task;
  }

  // Every list item of the text's body: its lines, counted from 0 and without the empty lines that end it, the
  // lines of its first paragraph, the list it is in, named by the line that list starts on, and the link its text
  // begins with, if any.
  function listItems(text, header) {
    const lines = linesOf(text);
    const at = bodyAt(text, header);
    const tokens = bodyTokens(text, header);
    const out = [];
    const lists = [];
    tokens.forEach((token, i) => {
      if (token.type === "bullet_list_open" || token.type === "ordered_list_open") lists.push(token.map[0] + at);
      if (token.type === "bullet_list_close" || token.type === "ordered_list_close") lists.pop();
      if (token.type !== "list_item_open" || !token.map) return;
      const start = token.map[0] + at;
      let end = token.map[1] + at;
      while (end > start + 1 && !lines[end - 1].trim()) end -= 1;
      const paragraph = tokens[i + 1] && tokens[i + 1].type === "paragraph_open" ? tokens[i + 1] : null;
      const kids = paragraph && tokens[i + 2].children ? tokens[i + 2].children : [];
      let link = null;
      if (kids.length && kids[0].type === "link_open" && TASK_LINE.test(lines[start])) {
        const close = kids.findIndex((k) => k.type === "link_close");
        link = { href: kids[0].attrGet("href"), text: kids.slice(1, close).map((k) => k.content).join("") };
      }
      out.push({ start, end, first: paragraph ? Math.min(end, paragraph.map[1] + at) : start + 1, list: lists[lists.length - 1], link });
    });
    return out;
  }

  // A line with the tabs of its indentation as the spaces Markdown counts them for, to the next multiple of four.
  function spaced(line) {
    let width = 0;
    let at = 0;
    for (; at < line.length && (line[at] === " " || line[at] === "\t"); at += 1) width = line[at] === " " ? width + 1 : width + 4 - (width % 4);
    return " ".repeat(width) + line.slice(at);
  }

  // What an item holds after its first paragraph, without the item's indentation: its summary.
  function summaryOf(lines, item) {
    const indent = MARKER.exec(lines[item.start])[0].length;
    const out = lines.slice(item.first, item.end).map(spaced).map((line) => (line.slice(0, indent).trim() ? line.trimStart() : line.slice(indent)));
    while (out.length && !out[0].trim()) out.shift();
    return out.join("\n");
  }

  // An epic file as the page shows it, with its task items in the order of its text: rule 26. A task file that
  // begins a second item counts once, at the first; the later items are its repeats.
  function readEpic(files, path) {
    const text = files.get(path);
    const header = R.parseHeader(text);
    const lines = linesOf(text);
    const all = listItems(text, header);
    const items = [];
    const repeats = [];
    const seen = new Set();
    for (const it of all) {
      const to = it.link ? linkPath(path, it.link.href) : null;
      if (to == null || !isTask(to)) continue;
      const item = { line: it.start + 1, start: it.start, end: it.end, first: it.first, path: to, title: it.link.text, summary: summaryOf(lines, it), list: it.list };
      if (seen.has(to)) repeats.push(item);
      else items.push(item);
      seen.add(to);
    }
    const problems = header.unclosed || header.crlf || header.problems.length ? headerProblems(header, "an epic file") : [];
    const project = fieldOf(header, "project");
    let name = "";
    if (project) {
      if (!project.items && PROJECT.test(project.value || "") && project.value.length <= 64) name = project.value;
      else problems.push([project.line, `"${project.items ? project.items.join(", ") : project.value}" is no project name: lowercase letters and digits in words joined by single hyphens`]);
    }
    for (const it of items) if (!files.has(it.path)) problems.push([it.line, `the task file ${it.path} does not exist`]);
    problems.sort(byLine);
    return { path, text, header, title: titleOf(text, header, path), project: name, items, repeats, all, problems };
  }

  const problemsOf = (files, path) => (isTask(path) ? readTask(files, path) : readEpic(files, path)).problems;

  // An epic with its tasks, each read from its file, and the task files that are no task of it.
  function board(files, path) {
    const epic = readEpic(files, path);
    const tasks = epic.items.map((item) => {
      if (files.has(item.path)) return Object.assign(readTask(files, item.path), { item });
      return { path: item.path, item, missing: true, title: item.title, header: { ok: false }, state: null, stateRaw: null, waits: [], requests: [], unknown: [], problems: [], boxes: { total: 0, done: 0 } };
    });
    const linked = new Set(epic.items.map((item) => item.path));
    const others = Array.from(files.keys()).filter((p) => isTask(p) && !linked.has(p)).sort().map((p) => readTask(files, p));
    return { epic, tasks, by: new Map(tasks.map((t) => [t.path, t])), others };
  }

  // The items a task can trade places with: those of the same list, in the order of the text.
  function siblings(epic, path) {
    const item = epic.items.find((it) => it.path === path);
    return item ? epic.items.filter((it) => it.list === item.list) : [];
  }

  // The task items that sit inside an item of the task, in a summary, and so go where that item goes.
  function nested(epic, path) {
    const every = epic.items.concat(epic.repeats);
    const own = every.filter((it) => it.path === path);
    return every.filter((it) => it.path !== path && own.some((outer) => it.start >= outer.start && it.end <= outer.end)).sort((a, b) => a.start - b.start);
  }

  const scalarLines = (key, value) => [`${key}: ${value}`];
  // An item that is empty, or starts or ends with space, is written in quotes, so that the header reads it back.
  const quoted = (item) => (item === "" || /^[ \t"']|[ \t]$/.test(item) ? (item.includes('"') ? `'${item}'` : `"${item}"`) : item);
  const listLines = (key, items) => (items.length ? [`${key}:`, ...items.map((item) => `  - ${quoted(item)}`)] : [`${key}: []`]);

  // Only the lines of the one field change, so every other byte of the file stays as it was.
  function setField(text, key, fieldLines) {
    const header = R.parseHeader(text);
    if (!header.ok) return null;
    const lines = lf(text);
    const field = header.fields.find((f) => f.key === key);
    if (field) lines.splice(field.line - 1, field.lines, ...fieldLines);
    else lines.splice(header.end, 0, ...fieldLines);
    return lines.join("\n");
  }

  const setValue = (text, key, value) => setField(text, key, scalarLines(key, value));

  function changeList(text, key, item, add) {
    const header = R.parseHeader(text);
    if (!header.ok) return null;
    const items = valuesOf(fieldOf(header, key)).map(([, raw]) => raw);
    if (add === items.includes(item)) return null;
    return setField(text, key, listLines(key, add ? items.concat(item) : items.filter((x) => x !== item)));
  }

  const unticked = (line) => line.replace(BOX, (all, lead) => `${lead}[ ] `);

  // line counts from 1, as a checkbox knows it. from is the text the checkbox was rendered from, when the caller
  // knows it: when the text changed since, the box is the one line that reads as the box's line did, ticked or
  // not, and when there is no such line, or more than one, nothing is ticked.
  function tick(text, line, checked, from) {
    const lines = lf(text);
    const boxes = boxesOf(text, R.parseHeader(text)).map((box) => box.line - 1).filter((i) => BOX.test(lines[i] || ""));
    let at = line - 1;
    if (from != null && from !== text) {
      const was = from.split("\n")[line - 1];
      if (was == null || !BOX.test(was)) return null;
      const found = boxes.filter((i) => unticked(lines[i]) === unticked(was));
      if (found.length !== 1) return null;
      at = found[0];
    }
    if (!boxes.includes(at)) return null;
    lines[at] = lines[at].replace(BOX, (all, lead) => `${lead}[${checked ? "x" : " "}] `);
    return lines.join("\n");
  }

  const newTask = (title) => `${FENCE}\nstate: todo\n${FENCE}\n\n# ${title}\n`;
  const newEpic = (title, project) => `${project ? `${FENCE}\nproject: ${project}\n${FENCE}\n\n` : ""}# ${title}\n`;

  function slug(title) {
    return title.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60).replace(/-+$/, "");
  }

  // A new task's file starts beside the epic's last task, or beside the epic when it has none.
  function taskPathFor(epic, title) {
    const last = epic.items[epic.items.length - 1];
    return `${dirOf(last ? last.path : epic.path)}${slug(title) || "task"}${TASK}`;
  }

  // Whether the page can write a link to the path as it is and name a file of the repo by it.
  const writable = (path) => PLAIN_PATH.test(path) && path.split("/").every((part) => part && part !== "." && part !== ".." && !/^\.git\.*$/i.test(part));

  const linkTo = (from, title, to) => `[${title.replace(/([\\[\]])/g, "\\$1")}](${relPath(from, to)})`;

  // The line of a new task item: written as the epic's last task item is, or as a plain bullet when it has none.
  // A numbered item takes the next number, up to the nine digits a list marker may have.
  function itemLine(epic, title, path) {
    const last = epic.items[epic.items.length - 1];
    const lead = last ? MARKER.exec(lf(epic.text)[last.start])[0] : "- ";
    return lead.replace(/\d+/, (n) => String(Math.min(Number(n) + 1, 999999999))) + linkTo(epic.path, title, path);
  }

  // The new item goes after the last task item, and at the end of the file when the epic has none.
  function addItem(epic, title, path) {
    const lines = lf(epic.text);
    const last = epic.items[epic.items.length - 1];
    const item = itemLine(epic, title, path);
    if (last) {
      // A list is loose when an empty line sets its last item apart from the one before it, or from its own summary.
      let gap = last.start;
      while (gap > 0 && blank(lines[gap - 1])) gap -= 1;
      const loose = (gap < last.start && epic.all.some((it) => it.list === last.list && it.end === gap)) || (last.first < last.end && blank(lines[last.first]));
      lines.splice(last.end, 0, ...(loose ? [""] : []), item);
    } else {
      while (lines.length && lines[lines.length - 1] === "") lines.pop();
      lines.push(...(lines.length ? [""] : []), item, "");
    }
    return lines.join("\n");
  }

  // Takes an item's lines out with the empty line that set it apart from a neighbouring item of its list, and says
  // where.
  function cut(lines, item, all) {
    const beside = all.filter((it) => it.list === item.list);
    const starts = new Set(beside.map((it) => it.start));
    const ends = new Set(beside.map((it) => it.end));
    let from = item.start;
    let to = item.end;
    let loose = false;
    let after = to;
    while (blank(lines[after])) after += 1;
    let before = from;
    while (before > 0 && blank(lines[before - 1])) before -= 1;
    if (after > to && starts.has(after)) {
      to = after;
      loose = true;
    } else if (before < from && ends.has(before)) {
      from = before;
      loose = true;
    }
    lines.splice(from, to - from);
    return { from, count: to - from, loose };
  }

  // Moves a task item, with its summary, to before another item of its list, or to the end of that list.
  function moveItem(epic, path, before) {
    const group = siblings(epic, path);
    const item = group.find((it) => it.path === path);
    const next = before ? group.find((it) => it.path === before) : null;
    const last = group[group.length - 1];
    if (!item || (before && !next) || next === item || (!before && last === item)) return null;
    const lines = lf(epic.text);
    const block = lines.slice(item.start, item.end);
    const taken = cut(lines, item, epic.all);
    const shift = (n) => (n > taken.from ? n - taken.count : n);
    if (next) lines.splice(shift(next.start), 0, ...block, ...(taken.loose ? [""] : []));
    else lines.splice(shift(last.end), 0, ...(taken.loose ? [""] : []), ...block);
    const text = lines.join("\n");
    return text === epic.text ? null : text;
  }

  // Takes a task out of the epic: every item that begins with its link, the last first so that the lines above
  // keep their numbers, each with its summary.
  function removeItem(epic, path) {
    const found = epic.items.concat(epic.repeats).filter((it) => it.path === path).sort((a, b) => b.start - a.start);
    if (!found.length) return null;
    const lines = lf(epic.text);
    for (const item of found) if (!found.some((outer) => outer !== item && outer.start <= item.start && outer.end >= item.end)) cut(lines, item, epic.all);
    return lines.join("\n");
  }

  // The summary goes under the item's first paragraph, set apart by an empty line and indented as the item is.
  function setSummary(epic, path, summary) {
    const item = epic.items.find((it) => it.path === path);
    if (!item) return null;
    const lines = lf(epic.text);
    const pad = " ".repeat(MARKER.exec(lines[item.start])[0].length);
    const body = summary.replace(/\s+$/, "").split("\n").map(spaced).join("\n");
    if (body === summaryOf(lines, item).replace(/\s+$/, "")) return null;
    const block = body ? ["", ...body.split("\n").map((line) => (line === "" ? "" : pad + line))] : [];
    lines.splice(item.first, item.end - item.first, ...block);
    const text = lines.join("\n");
    return text === epic.text ? null : text;
  }

  // Whether two texts of a file are the same but for the empty lines at their ends, which no control means to change.
  const same = (a, b) => a === b || (a != null && b != null && a.replace(/\n+$/, "") === b.replace(/\n+$/, ""));

  // What the page shows of files that the reviewer's changes wait on, rule 29: the files at the head, as a map
  // from path to text, with those changes laid over them. Of the files that shows names, each shows a current
  // draft's text; else the text of the last edit that redline pull took in, while that edit is current: the change
  // is in the worktree and not on the branch yet; else its one pending edit's, when that edit is current and the
  // review holds its text. A draft built on an edit that pull took in counts as not current. A pending edit that a
  // draft withdraws is as good as gone. A file with several such edits, or one that is not
  // current, shows as the head has it and is marked stale. A mark says what waits on a path: draft, the edit draft;
  // withdraws, the drafts that withdraw edits; pending, the pending edits; builds, the pending edits the shown text
  // holds, which an edit built on it replaces; taken, that the shown text was pulled and is not committed yet.
  function overlay(head, edits, drafts, shows) {
    const wanted = shows || ((path) => isTask(path) || isEpic(path));
    const files = new Map(head);
    const marks = new Map();
    const mark = (path) => {
      if (!marks.has(path)) marks.set(path, { draft: null, withdraws: [], pending: [], builds: [], stale: false, taken: false });
      return marks.get(path);
    };
    const lay = (path, text) => {
      if (text == null) files.delete(path);
      else files.set(path, text);
    };
    const withdrawn = new Map(drafts.filter((d) => d.kind === "withdraw").map((d) => [d.edit, d.id]));
    const known = new Map(edits.map((e) => [e.id, e]));
    // Whether pull took in the edit or one of those that replaced it in turn.
    const pulled = (id) => {
      for (let e = known.get(id), n = 0; e && n <= edits.length; e = known.get(e.replacedBy), n += 1) if (e.state === "taken") return true;
      return false;
    };
    const latest = new Map();
    for (const e of edits) {
      if (!wanted(e.path)) continue;
      if (e.state === "taken" && (!latest.has(e.path) || (e.seq || 0) >= (latest.get(e.path).seq || 0))) latest.set(e.path, e);
      if (e.state !== "pending") continue;
      if (withdrawn.has(e.id)) mark(e.path).withdraws.push(withdrawn.get(e.id));
      else mark(e.path).pending.push(e);
    }
    for (const [path, m] of marks) {
      const only = m.pending.length === 1 ? m.pending[0] : null;
      if (only && only.current && "after" in only) {
        lay(path, only.after);
        m.builds = [only.id];
      } else if (m.pending.length) m.stale = true;
      m.pending = m.pending.map((e) => e.id);
    }
    for (const [path, e] of latest) {
      if (!e.current) continue;
      const m = mark(path);
      m.taken = true;
      if ("after" in e) {
        lay(path, e.after);
        m.builds = [];
      }
    }
    for (const d of drafts) {
      if (d.kind !== "edit" || !wanted(d.path)) continue;
      const m = mark(d.path);
      m.draft = d.id;
      // A draft built on an edit that pull took in meanwhile cannot be posted: rule 23.
      if (d.current && !(d.replaces || []).some(pulled)) {
        lay(d.path, d.text);
        m.builds = d.replaces || [];
      } else m.stale = true;
    }
    return { files, marks };
  }

  return {
    STATES,
    PULL_REQUEST,
    PROJECT,
    isTask,
    isEpic,
    dirOf,
    nameOf,
    relPath,
    valuesOf,
    fieldOf,
    readTask,
    readEpic,
    problemsOf,
    board,
    siblings,
    nested,
    setValue,
    changeList,
    tick,
    newTask,
    newEpic,
    slug,
    taskPathFor,
    writable,
    itemLine,
    addItem,
    moveItem,
    removeItem,
    setSummary,
    same,
    overlay,
  };
})();
