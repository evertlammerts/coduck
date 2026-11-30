import { escapeHtml, splitLines, codeFenceHtml, bare, mdPlain } from "./core.js";

export { runLine, readOutput, writeOutput, outputLabel, outputParts, readBox, compareOutputs, differentCells, diffLines, countParts, runs, readRunBlocks, putOutputs, printable, imports, runBlockAt, codeBlockAt, codeBlocks, fenceLeftOpen, movedBy, readWritten, runBlockText, keepRunChoices, keyOf, outputsHtml, keepRunState, blockOutputsHtml, runBlockHtml, plainNote };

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

// The index of the runnable block whose lines, its fences among them, hold the caret, or null; blocks are those of
// the text, for a caller that has read them already.
function runBlockAt(text, caret, blocks = readRunBlocks(text)) {
  const line = (text || "").slice(0, caret).split("\n").length;
  const found = blocks.find((b) => b.lines[0] <= line && line <= b.lines[1]);
  return found ? found.index : null;
}

// The opening marks of a fence the text leaves open at its end, which would hold whatever is put after the text, or
// null. Only a fence outside any list or quote runs on so, since a line at the margin ends a list item or a quote.
function fenceLeftOpen(text) {
  const probe = `${text || ""}\n\nx`;
  const last = probe.split("\n").length;
  const t = mdPlain.parse(probe, {}).find((x) => x.type === "fence" && x.map && x.map[1] >= last);
  return t ? t.markup : null;
}

// Rule 81: the kind and code of a fence that is a python or sql block, plain or marked run; else null.
function codeOfFence(t) {
  const [lang, ...more] = words(t.info);
  const kind = (lang || "").toLowerCase();
  if (!RUN_KINDS.includes(kind)) return null;
  const run = more.length ? runLine(t.info) : { kind };
  return run && !run.why ? { kind, code: t.content } : null;
}

// The code block whose lines, its fences among them, hold the lines from first to last, counted from 1; else null.
function codeBlockAt(text, first, last) {
  const t = mdPlain.parse(text || "", {}).find((x) => x.type === "fence" && x.map && x.map[0] < first && last <= x.map[1]);
  return t ? codeOfFence(t) : null;
}

// The kind and code of every fence of a text whose first word is python or sql, whatever follows it, in the order
// they stand: all the code a copy by hand can come from, wider than what offers a copy.
function codeBlocks(text) {
  return mdPlain
    .parse(text || "", {})
    .filter((t) => t.type === "fence")
    .map((t) => ({ kind: (words(t.info)[0] || "").toLowerCase(), code: t.content }))
    .filter((b) => RUN_KINDS.includes(b.kind));
}

// Rule 80: a place in a text, in the text putOutputs made of it, whose runnable blocks keep their order. A place
// before the first block stays; one in a block keeps its block and its offset there; one in a block's old outputs
// goes to the end of its new ones; any other keeps its distance from the end of the outputs of the block before it.
// Where the blocks changed, a place only stays inside the text.
function movedBy(old, text) {
  const before = readRunBlocks(old);
  const after = readRunBlocks(text);
  const inside = (at) => Math.min(Math.max(at, 0), text.length);
  if (after.length !== before.length) return inside;
  const starts = (t) => {
    const found = [0];
    for (const row of t.split("\n")) found.push(found[found.length - 1] + row.length + 1);
    return found;
  };
  const [was, now] = [starts(old), starts(text)];
  const lineEnd = (found, line) => found[line] - 1;
  const outputsEnd = (b) => (b.outputs.length ? b.outputs[b.outputs.length - 1].lines[1] : b.lines[1]);
  return (at) => {
    const place = Math.min(Math.max(at, 0), old.length);
    const line = was.findIndex((start) => start > place);
    const n = before.findLastIndex((b) => b.lines[0] <= line);
    if (n < 0) return inside(at);
    const [b, a] = [before[n], after[n]];
    if (line <= b.lines[1]) return inside(now[a.lines[0] - 1] + at - was[b.lines[0] - 1]);
    if (line <= outputsEnd(b)) return inside(lineEnd(now, outputsEnd(a)));
    return inside(lineEnd(now, outputsEnd(a)) + at - lineEnd(was, outputsEnd(b)));
  };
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
const groupClass = (group) => (group == null ? "" : ` cd-g${group % COLOURS}`);
const chipHtml = (text, group, hook) => `<span class="cd-chip${groupClass(group)}"${hook ? ` data-cd="${hook}"` : ""}>${escapeHtml(text)}</span>`;
const differs = (yes) => (yes ? ' class="cd-dif" data-cd="differs"' : "");

function segHtml(act, hook, attr, options, current) {
  const buttons = options.map(([value, label]) => `<button type="button" class="${value === current ? "on" : ""}" data-act="${act}" data-cd="${hook}" data-${attr}="${value}" aria-pressed="${value === current}">${label}</button>`);
  return `<span class="cd-seg" role="group">${buttons.join("")}</span>`;
}

function fieldsHtml(output, group) {
  const kv = (text) => `<span class="cd-out-kv">${escapeHtml(text)}</span>`;
  const shown = output.fields.map(([name, value]) => {
    if (!value) return "";
    if (name === "duckdb") {
      const read = duckdbOf(value);
      return chipHtml(`duckdb ${read.version}`, group) + (read.source ? kv(read.source) : "");
    }
    if (name === "python") return kv(`python ${value}`);
    if (name === "packages") return value.split(",").map(bare).filter(Boolean).map(kv).join("");
    if (name === "exit") return value !== "0" ? `<span class="cd-chip cd-chip-bad">exit ${escapeHtml(value)}</span>` : kv(`exit ${value}`);
    if (name === "stopped") return `<span class="cd-chip cd-chip-stop">stopped: ${escapeHtml(value)}</span>`;
    return kv(`${name}: ${value}`);
  });
  if (!fieldOf(output, "duckdb") && !fieldOf(output, "python")) shown.push('<span class="cd-chip cd-chip-none" data-cd="output-unsaid">does not say what it ran on</span>');
  if (output.form === "lenient") shown.push('<span class="cd-out-note" data-cd="output-lenient" title="No empty line follows the header, so it ends at the first line that names none of the six fields">header read leniently</span>');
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
  const cls = (c, more) => [numeric[c] ? "cd-num" : "", c === box.gapColumn ? "cd-gapcol" : "", ...(more || [])].filter(Boolean).join(" ");
  const head = box.names
    .map((name, c) => {
      const type = box.types ? `<span class="cd-type"><span${differs(cells && cells.types[c])}>${escapeHtml(box.types[c])}</span></span>` : "";
      return `<th class="${cls(c)}"><span class="cd-name"><span${differs(cells && cells.names[c])}>${escapeHtml(name)}</span></span>${type}</th>`;
    })
    .join("");
  const rowHtml = (row, r) =>
    `<tr>${row
      .map((cell, c) => {
        const marked = !!(cells && cells.rows[r] && cells.rows[r][c]);
        return `<td class="${cls(c, [cell === "NULL" ? "cd-null" : "", marked ? "cd-dif" : ""])}"${marked ? ' data-cd="differs"' : ""}>${escapeHtml(cell)}</td>`;
      })
      .join("")}</tr>`;
  const all = box.rows.length + (box.gap == null ? 0 : 1);
  const upTo = Math.min(all, most);
  const rows = [];
  for (let r = 0, shown = 0; shown < upTo; shown += 1) {
    if (r === box.gap && rows.length === box.gap) rows.push(`<tr class="cd-gap"><td colspan="${box.names.length}" title="Rows DuckDB left out">${GAP_LINE}</td></tr>`);
    else {
      rows.push(rowHtml(box.rows[r], r));
      r += 1;
    }
  }
  const foot = box.footer.length && upTo === all ? `<div class="cd-drawn-foot">${box.footer.map((part) => `<span>${escapeHtml(part)}</span>`).join("")}</div>` : "";
  return `<div class="cd-drawn" data-cd="output-table"><table><thead><tr>${head}</tr></thead><tbody>${rows.join("")}</tbody></table>${foot}</div>`;
}

// HTML drops a line end right after the tag that opens a pre, so one is written there for it to drop.
const preHtml = (cls, hook, html) => `<pre class="${cls}"${hook ? ` data-cd="${hook}"` : ""}>\n${html}</pre>`;

const foldHtml = (hook, count, open) => {
  const all = `Show all ${count} lines`;
  return `<button type="button" class="link cd-out-fold" data-act="run-fold" data-cd="${hook}" data-shut="${all}" data-open="Show less">${open ? "Show less" : all}</button>`;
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
  const copy = `<button type="button" class="cd-icon" data-act="run-copy" data-cd="output-copy" title="Copy the output as it is stored" aria-label="Copy the output" data-text="${escapeHtml(output.text)}">${COPY}</button>`;
  let shown = '<p class="cd-out-none">Printed nothing.</p>';
  let left = long && !open ? FOLDED_LINES : Infinity;
  if (output.text && as === "text") shown = preHtml("cd-out-text", "output-text", textHtml(output.text, marks && marks.lines, 0, left));
  else if (output.text) {
    let tableNo = -1;
    const built = [];
    for (const p of parts) {
      if (left <= 0) break;
      if (p.kind === "text") {
        built.push(preHtml("cd-out-part", null, textHtml(p.text, marks && marks.lines, p.line, left)));
        left -= splitLines(p.text).length;
      } else {
        tableNo += 1;
        built.push(boxHtml(p.box, marks && marks.tables[tableNo], left));
        left -= p.box.rows.length + 1;
      }
    }
    shown = built.join("");
  }
  const cls = `cd-out${failed(output) ? " cd-failed" : stopped(output) ? " cd-stopped" : ""}`;
  return `<div class="${cls}" data-cd="output" data-form="${output.form}" data-as="${as}"${long ? ` data-fold="${open ? "open" : "shut"}"` : ""} data-run-key="${key}"${where}><div class="cd-out-head">${fieldsHtml(output, group)}<span class="grow"></span>${toggle}${copy}</div><div class="cd-out-body">${shown}</div>${long ? foldHtml("output-fold", count, open) : ""}</div>`;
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
  const line = (op, html) => `<div class="cd-diff-line" data-op="${op}">${html}</div>`;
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
  if (outs.length === 1) return `<div class="cd-outs" data-cd="outputs" data-run-key="${key}">${outputHtml(outs[0], parts[0], `${key}:0`, null, null, where(outs[0]))}</div>`;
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
  const head = `<div class="cd-cmp-head"><span class="cd-cmp-verdict${same ? " cd-same" : ""}" data-cd="output-verdict" data-same="${same}">${verdict}</span><span class="grow"></span>${views}</div>`;
  let body;
  if (view === "diff") body = diffHtml(outs, texts, labels, `${key}:diff`, lined ? ` data-ls="${outs[0].lines[0]}" data-le="${outs[outs.length - 1].lines[1]}"` : "");
  else {
    const sameEnd = (o) => failed(o) === failed(outs[0]) && stopped(o) === stopped(outs[0]);
    const marks = (o, i) => (i && o.text !== outs[0].text && sameEnd(o) ? outputMarks(outs[0].text, o.text, parts[0], parts[i]) : null);
    body = `<div class="cd-cmp-cols">${outs.map((o, i) => outputHtml(o, parts[i], `${key}:${i}`, groupOf(i), marks(o, i), where(o))).join("")}</div>`;
  }
  return `<div class="cd-outs" data-cd="outputs" data-view="${view}" data-run-key="${key}">${head}${body}</div>`;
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
      return `<div class="cd-diff-cap">${escapeHtml(c.cap)}</div>${lines.length ? `<div class="cd-diff-lines">${lines.join("")}</div>` : ""}`;
    })
    .join("");
  return `<div class="cd-cmp-diff" data-cd="output-diff"${long ? ` data-fold="${open ? "open" : "shut"}"` : ""} data-run-key="${key}"${where}><div class="cd-diff-body">${shown}</div>${long ? foldHtml("diff-fold", count, open) : ""}</div>`;
}

function fileChipHtml(run) {
  if (!run.name) return "";
  const step = (hook, to, icon, words) => {
    const there = to >= 1 && to <= run.parts;
    return `<button type="button" class="cd-part-go" data-act="run-part" data-cd="${hook}" data-to="${to}" aria-label="${there ? `Part ${to}` : words}" title="${there ? `Show part ${to}` : words}"${there ? "" : " disabled"}>${icon}</button>`;
  };
  const parts = run.parts > 1 ? `${step("part-before", run.part - 1, BEFORE, "No part before this one")}<span class="cd-part-n">part <b>${run.part}</b> of ${run.parts}</span>${step("part-after", run.part + 1, AFTER, "No part after this one")}` : "";
  const what = run.parts > 1 ? `The ${run.parts} blocks named ${run.name} are one script, run from its first part` : `The block is the script ${run.name}`;
  return `<span class="cd-run-file" data-cd="run-file" title="${escapeHtml(what)}"><code>${escapeHtml(run.name)}</code>${parts}</span>`;
}

const blockKey = (run) => keyOf(JSON.stringify([run.kind, run.name, run.code, run.outputs.map((o) => [o.fields, o.text])]));

// Rule 78: what the page shows of running a block, its Run and what a run shows under the code, comes from the page,
// which knows its runs.
let runState = () => ({ go: `<span class="cd-run-go" data-cd="run-go"><button type="button" class="cd-run-btn" data-act="run-block" data-cd="run-block">${PLAY}Run</button></span>`, live: "" });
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
  const head = `<div class="cd-run-head"><span class="cd-run-kind"><i></i>${KIND_WORDS[run.kind]}</span>${fileChipHtml(run)}${configs ? `<span class="cd-run-configs">${configs}</span>` : ""}<span class="grow"></span>${state.go}</div>`;
  const code = `<div class="cd-run-src"${codeWhere}>${head}<pre class="cd-run-code"><code class="hljs language-${run.kind}">${codeFenceHtml(run.code, run.kind)}</code></pre></div>`;
  const named = run.name ? ` data-name="${escapeHtml(run.name)}" data-script="${escapeHtml(run.script)}"` : "";
  const placed = run.textKey ? ` data-text-key="${escapeHtml(run.textKey)}" data-index="${run.index}"` : "";
  return `<div class="cd-run cd-run-${run.kind}${run.parts > 1 ? " cd-run-parts" : ""}" data-cd="runnable" data-kind="${run.kind}"${named} data-part="${run.part}" data-parts="${run.parts}" data-text="${run.textId}"${placed}${where}>${code}<div class="cd-run-live" data-cd="run-live">${state.live}</div>${blockOutputsHtml(run, lined)}</div>\n`;
}

function plainNote(meta) {
  if (meta.why) return `This block does not run: ${meta.why}.`;
  if (meta.version) return `An output block of version ${meta.version}, which this page does not read, so it is shown as it is.`;
  return meta.orphan ? "An output block that follows no runnable block, so it is shown as it is." : null;
}
