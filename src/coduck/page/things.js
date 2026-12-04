// The state repository as the page reads and writes it: the requests to its routes, what they answered for the
// commit main points at and the review refs it holds, the watch that follows a change made anywhere, its remote, and
// the addresses of things. A review is a kind beside the others: rows("review") are the entries of the listing, and
// set, add and remove change its product and labels.
// Takes CoDuck from core.js and POLL_MS from state.js. Offers rows, view, viewAt, feed, pins, views, viewHref, stars,
// star, pinView, renameView, unpinView, search, lookup, problems, loops, comments, summary, about, readAgain, listed,
// write, set, text, add, remove, move, create, pin, comment, attach, change, changes, remote, setRemote, dropRemote,
// pushAgain, watch, watchRemote, drawn, newest, href, pathOf, idOf, words, nextId, nameFor, above, below, FOLDER.
import { CoDuck as R } from "./core.js";
import { POLL_MS } from "./state.js";

export { rows, view, viewAt, feed, pins, views, viewHref, stars, star, pinView, renameView, unpinView, search, lookup, problems, loops, comments, summary, about, readAgain, listed, write, set, text, add, remove, move, create, pin, comment, attach, change, changes, remote, setRemote, dropRemote, pushAgain, watch, watchRemote, drawn, newest, href, pathOf, idOf, words, nextId, nameFor, above, below, FOLDER };

const FOLDER = { issue: "issues", project: "projects", product: "products", review: "reviews" };

const idOf = (name) => R.idOf(name);

const pathOf = (kind, name) => `${FOLDER[kind]}/${name}.md`;

// Only the newest read draws: newest(read) gives a function that calls read with its arguments and answers what
// read answers, or null when a later call began before this one ended, whose answer is then the one that counts. A
// read that fails throws, unless a later call began meanwhile. Its drop() makes every call under way answer null,
// for a reader who no longer wants the answer. read never answers null.
function newest(read) {
  let began = 0;
  const ask = async (...args) => {
    const mine = (began += 1);
    try {
      const got = await read(...args);
      return mine === began ? got : null;
    } catch (err) {
      if (mine === began) throw err;
      return null;
    }
  };
  ask.drop = () => {
    began += 1;
  };
  return ask;
}

// The words of a name, made from a title as the server makes them (issues.words): folded in case, accents and
// apostrophes dropped, every other run of what is no letter a to z or digit a hyphen, and whole words up to 60
// characters. JavaScript has no case folding; lower case differs from it, for these words, in the sharp s alone.
const APOSTROPHES = /['\u2018\u2019\u02bc]/g;
function words(title) {
  const folded = String(title || "").replace(/[\u00df\u1e9e]/g, "ss").toLowerCase().normalize("NFKD");
  const joined = folded.replace(/\p{Mn}/gu, "").replace(APOSTROPHES, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  const kept = [];
  for (const word of joined ? joined.split("-") : []) {
    if ([...kept, word].join("-").length > 60) break;
    kept.push(word);
  }
  return kept.join("-");
}

// One more than the highest id of digits alone among the names that follow the rule of a name, or 1.
const NAME = /^([a-z]*(?:0|[1-9][0-9]*))(?:-[a-z0-9]+)*$/;
function nextId(names) {
  let high = 0;
  for (const name of names) {
    const found = NAME.exec(name);
    if (found && /^[0-9]+$/.test(found[1])) high = Math.max(high, Number(found[1]));
  }
  return String(high + 1);
}

// The name a thing made now with this title gets, from the rows (or names) of its kind the page holds: the id alone
// for a title without words, as the server does.
function nameFor(title, list) {
  const found = words(title);
  const id = nextId(list.map((r) => (typeof r === "string" ? r : r.name)));
  return found ? `${id}-${found}` : id;
}

// The names of the issues an issue is a part of, at any depth, and of those that are a part of it, from the issue
// rows: what a pick must leave out so that no write makes a loop of children.
function walk(from, next) {
  const found = new Set();
  const todo = [from];
  while (todo.length) {
    for (const n of next(todo.pop()) || []) {
      if (n !== from && !found.has(n)) {
        found.add(n);
        todo.push(n);
      }
    }
  }
  return [...found];
}
function above(name, list) {
  const parents = new Map(list.map((r) => [r.name, r.partOf ? r.partOf.issues : []]));
  return walk(name, (n) => parents.get(n));
}
function below(name, list) {
  const kids = new Map();
  for (const r of list) for (const p of r.partOf ? r.partOf.issues : []) kids.set(p, [...(kids.get(p) || []), r.name]);
  return walk(name, (n) => kids.get(n));
}

// A list of a kind with name null, one thing with its name; the lists of the other pages by their own words. A
// parameter given a list repeats, and one that is empty, null or false is left out.
function href(kind, name, params) {
  const pages = { home: "/", reviews: "/reviews", inbox: "/inbox", problems: "/problems", issues: "/issues", projects: "/projects", products: "/products" };
  let path = pages[kind];
  if (FOLDER[kind]) path = name == null ? `/${FOLDER[kind]}` : `/${FOLDER[kind]}/${encodeURIComponent(name)}`;
  const q = new URLSearchParams();
  for (const [key, value] of Object.entries(params || {})) {
    for (const one of Array.isArray(value) ? value : [value]) if (one != null && one !== "" && one !== false) q.append(key, one === true ? "1" : String(one));
  }
  const query = q.toString();
  return query ? `${path}?${query}` : path;
}

// An answer that is no success throws an error with the status, the server's words and its whole body. A request
// that has no answer within the limit fails as one the server did not answer, so that nothing waits on it for ever;
// the limit is a timer of the page's own, as AbortSignal.timeout keeps a clock of its own.
const LIMIT_MS = 20000;
async function request(method, path, body) {
  const stop = new AbortController();
  const limit = setTimeout(() => stop.abort(), LIMIT_MS);
  const options = { method, headers: {}, signal: stop.signal };
  if (method !== "GET") options.headers["X-Coduck"] = "1";
  // A file goes as its bytes, with the type it carries.
  if (body instanceof Blob) options.body = body;
  else if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  // The page cannot know whether a change that got no answer was written.
  const late = () => new Error(`the server did not answer within ${LIMIT_MS / 1000} seconds; if this was a change, it may have been written`);
  try {
    let resp;
    try {
      resp = await fetch(path, options);
    } catch (err) {
      throw stop.signal.aborted ? late() : err;
    }
    const answer = await resp.json().catch(() => null);
    if (stop.signal.aborted) throw late();
    if (!resp.ok) throw Object.assign(new Error((answer && answer.error) || `${resp.status} ${resp.statusText}`), { status: resp.status, body: answer });
    return answer;
  } finally {
    clearTimeout(limit);
  }
}

// What a read answered stays until main, the comments or the pins move, which empties it all: an answer read before
// a change is never kept past it, since the change drops the entry the read was stored under.
const cache = new Map();
// A read that failed leaves the page short of what it shows, so the next poll that is answered, of those sent after
// it, tells every watcher, and the page reads again, whatever the failure was but a 404, which says the thing is
// gone, and those a route gives as an answer of its own.
let polls = 0;
let missedAt = null;
const miss = () => {
  if (missedAt === null) missedAt = polls;
};
// A read answered on another version of main than the one the watch told last, null included, is a read missed,
// read again after the next poll, and so is one answered on another digest of the comments than the watch told. The
// versions and digests answered before the watch first answered wait for that answer.
const answered = new Set();
const digests = new Set();
function heard(a, main) {
  if (!a) return;
  if (main in a) {
    if (!last) answered.add(a[main]);
    else if (a[main] !== last.version) miss();
  }
  if ("digest" in a) {
    if (!last) digests.add(a.digest);
    else if (a.digest !== last.comments) miss();
  }
}
// main names the field of the answer that holds the version of main it was read at. A refusal that is a route's
// answer of its own, as a comments ref this version cannot read, may carry the digest of the comments too.
function read(path, answers = [404], main = "version") {
  if (!cache.has(path)) {
    const answer = request("GET", path);
    cache.set(path, answer);
    answer.then(
      (a) => heard(a, main),
      // A refusal that is the route's own answer is kept as an answer is, so that the news of a listing, which keeps
      // what was read, does not ask again for a thing that is gone.
      (err) => {
        if (answers.includes(err.status)) {
          if (err.body && "digest" in err.body) heard({ digest: err.body.digest }, main);
          return;
        }
        miss();
        if (cache.get(path) === answer) cache.delete(path);
      },
    );
  }
  return cache.get(path);
}

// What a view has read is read again at once, as after a change: for a view that holds two reads of one thing that
// answered of other commits.
const readAgain = () => changed({ version: true, comments: true, pins: false, reviews: false, own: false });

const rows = (kind) => {
  if (kind === "review") reviewsRead = true;
  return read(`/api/${FOLDER[kind]}`).then((a) => a[FOLDER[kind]]);
};
const view = (kind, name) => read(`/api/${FOLDER[kind]}/${encodeURIComponent(name)}`).then((a) => a[kind]);
// The view of one thing with the version of main it was read at.
const viewAt = (kind, name) => read(`/api/${FOLDER[kind]}/${encodeURIComponent(name)}`).then((a) => ({ version: a.version, view: a[kind] }));
const feed = () => read("/api/feed");
// A refusal of the pins file is the pins' answer, and the watch tells when the file changes.
const pins = () => read("/api/pins", [404, 409]).then((a) => a.pins);
// Rules 143 to 151d: the views of Issues and of the Reviews list the reviewer pinned, read and refused as the pins
// are, in the order pinned.
const views = () => read("/api/pins/views", [404, 409]).then((a) => a.views);
// The address a view opens: its page, issues or reviews, at its query.
const viewHref = (v) => `${href(v.page)}${v.query ? `?${v.query}` : ""}`;
// Rules 186 to 190: the issues and reviews the reviewer starred, {issues, reviews}, read and refused as the views are.
const stars = () => read("/api/pins/stars", [404, 409]).then((a) => a.stars);
const search = (q) => read(`/api/search?q=${encodeURIComponent(q)}`);
const problems = () => read("/api/problems").then((a) => a.problems);
const loops = () => read("/api/loops").then((a) => ({ loops: a.loops, more: a.more }));
// The version of the comments is the tip of their ref, and main the commit of main they were read at. A ref this
// version cannot read is refused with 409, which is their answer: the watch tells when the ref changes.
const comments = (kind, name) => read(`/api/${FOLDER[kind]}/${encodeURIComponent(name)}/comments`, [404, 409], "main");
const summary = () => read("/api/comments");
// The state repository as a whole: its version, where it is, its format and how many problems it holds.
const about = () => read("/api/state");

// The full name a short form names, or an error with status 404 (none fits) or 409 (several, in body.names). One
// the server did not answer counts as a read it missed, so the next answered poll tells every watcher.
const lookup = (kind, given) =>
  request("GET", `/api/names/${FOLDER[kind]}/${encodeURIComponent(given)}`).then(
    (a) => a.name,
    (err) => {
      if (!err.status || err.status >= 500) miss();
      throw err;
    },
  );

// One write: when it is done, what was read before is gone and every watcher has heard of it, marked as the page's
// own. No poll runs while it goes, and one that was under way when it began is dropped, so that no watcher hears of
// the page's own write as another's, nor twice. A refusal that answers the value stored, as a save over another
// value, says that main moved since the page read it, and every watcher hears of it.
let writing = 0;
let writes = 0;
async function write(method, path, body) {
  writing += 1;
  writes += 1;
  try {
    let answer;
    try {
      answer = await request(method, path, body);
    } catch (err) {
      if (err.status === 409 && err.body && "value" in err.body) changed({ version: true, comments: false, pins: false, reviews: false, own: false });
      throw err;
    }
    const before = last;
    try {
      last = await request("GET", "/api/state/watch");
      tellRemote(before, last);
    } catch {
      if (last && answer && "version" in answer && !path.startsWith("/api/reviews/")) last = { ...last, version: answer.version };
    }
    const moved = (key) => !before || !last || last[key] !== before[key];
    changed({ version: moved("version"), comments: !!before && moved("comments"), pins: before ? moved("pins") : path.startsWith("/api/pins"), reviews: before ? moved("reviews") : path.startsWith("/api/reviews/"), own: true });
    return answer;
  } finally {
    writing -= 1;
  }
}

const thing = (kind, name) => `/api/${FOLDER[kind]}/${encodeURIComponent(name)}`;
// over, for a title, a text or a state, is the value as the page read it; the server refuses the change when it holds
// another.
const set = (kind, name, field, value, over) => write("PUT", `${thing(kind, name)}/${field}`, over == null ? { value } : { value, over });
const text = (kind, name, value, over) => set(kind, name, "text", value, over);
const add = (kind, name, field, items, before) => write("POST", `${thing(kind, name)}/${field}`, before == null ? { add: items } : { add: items, before });
const remove = (kind, name, field, items) => write("POST", `${thing(kind, name)}/${field}`, { remove: items });
const move = (kind, name, field, item, before) => write("POST", `${thing(kind, name)}/${field}`, before == null ? { move: item } : { move: item, before });
const create = (kind, fields) => write("POST", `/api/${FOLDER[kind]}`, fields);
const pin = (name, on) => write(on ? "PUT" : "DELETE", `/api/pins/${encodeURIComponent(name)}`, on ? {} : undefined).then((a) => a.pins);
const pinnedView = (name) => `/api/pins/views/${encodeURIComponent(name)}`;
const pinView = (name, page, query) => write("POST", "/api/pins/views", { name, page, query }).then((a) => a.views);
const renameView = (name, to) => write("PUT", pinnedView(name), { name: to }).then((a) => a.views);
const unpinView = (name) => write("DELETE", pinnedView(name)).then((a) => a.views);
// kind is issue or review; on sets the star, else takes it away.
const star = (kind, name, on) => write(on ? "PUT" : "DELETE", `/api/pins/stars/${FOLDER[kind]}/${encodeURIComponent(name)}`, on ? {} : undefined).then((a) => a.stars);
// One action on the comments of a thing: a thread, a reply, resolve or reopen, as the route takes it.
const comment = (kind, name, action) => write("POST", `${thing(kind, name)}/comments`, action);
// Rules 289 to 292. No write, which would hold the watch while the file is sent: the views go on following others'
// changes meanwhile (rule 302), and the watch tells of the attach's commit as of any other.
const attach = (folder, name, file) => request("POST", `/api/${folder}/${encodeURIComponent(name)}/assets${file.name ? `?name=${encodeURIComponent(file.name)}` : ""}`, file);

// One change of a change of many things, as POST /api/changes takes it: a set, or an add, a remove or a move of a
// list of a thing; a before or an over of null is left out. The over of a set is the value it is made over, that of
// a change of a list the list, in its order.
const opt = (key, value) => (value == null ? {} : { [key]: value });
const change = {
  set: (kind, name, field, value, over) => ({ kind, name, set: field, value, ...opt("over", over) }),
  add: (kind, name, field, items, before, over) => ({ kind, name, field, add: items, ...opt("before", before), ...opt("over", over) }),
  remove: (kind, name, field, items, over) => ({ kind, name, field, remove: items, ...opt("over", over) }),
  move: (kind, name, field, item, before, over) => ({ kind, name, field, move: item, ...opt("before", before), ...opt("over", over) }),
};
// The changes, all of one action word, made in their order as one commit: {version, results}, a result per change
// with wrote, whether it changed its thing's file, and for a change of a list was and items, the list it found and
// the list it left.
const changes = (list) => write("POST", "/api/changes", { changes: list });

// The remote of the state repository, as the server's pusher tells it: {url, last, pending}. It moves apart from main,
// with every push, so it is never kept with the reads of main: a read of it that fails is read again after the next
// poll. Setting the remote, which answers once its test push went through, taking it away and Try again are no writes
// of main, which the views would read again for.
let remoteMissed = false;
const remote = () =>
  request("GET", "/api/remote").catch((err) => {
    remoteMissed = true;
    throw err;
  });
const setRemote = (url) => request("PUT", "/api/remote", { url });
const dropRemote = () => request("DELETE", "/api/remote");
const pushAgain = () => request("POST", "/api/remote/push", {});

// The watch asks what main, the comments, the pins, the review refs and the remote are now, at the pace of the
// review's poll and only while the page is seen; a watcher hears {version, comments, pins, reviews, own}, each true
// when that moved, and a watcher of the remote hears, with no change, that the remote's digest moved, and never makes
// a view read again.
const watchers = new Set();
const remoteWatchers = new Set();
let last = null;
let timer = 0;
let asking = false;
function watch(fn) {
  watchers.add(fn);
  start();
  return () => watchers.delete(fn);
}
function watchRemote(fn) {
  remoteWatchers.add(fn);
  start();
  return () => remoteWatchers.delete(fn);
}
function start() {
  if (timer) return;
  timer = setInterval(poll, POLL_MS);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) poll();
  });
  poll();
}
// The first answer of the watch tells the watchers of the remote too, since they have read nothing yet.
function tellRemote(before, now) {
  if (before && !remoteMissed && now.remote === before.remote) return;
  remoteMissed = false;
  for (const fn of remoteWatchers) setTimeout(fn);
}

async function poll() {
  if (asking || writing || document.hidden) return;
  asking = true;
  const since = writes;
  const mine = (polls += 1);
  try {
    const now = await request("GET", "/api/state/watch");
    if (writing || since !== writes) return;
    const before = last;
    last = now;
    tellRemote(before, now);
    const behind = !before && [...answered].some((v) => v !== now.version);
    const older = !before && [...digests].some((d) => d !== now.comments);
    answered.clear();
    digests.clear();
    if (missedAt !== null && mine > missedAt) {
      missedAt = null;
      changed({ version: true, comments: true, pins: true, reviews: true, own: false });
    } else if (behind || older) {
      changed({ version: behind, comments: older, pins: false, reviews: false, own: false });
    } else if (before && ["version", "comments", "pins", "reviews"].some((key) => now[key] !== before[key])) {
      changed({ version: now.version !== before.version, comments: now.comments !== before.comments, pins: now.pins !== before.pins, reviews: now.reviews !== before.reviews, own: false });
    }
  } catch {
    // The next poll asks again; a server that is away for a moment loses the page nothing.
  } finally {
    asking = false;
  }
}

// Each watcher runs in a turn of its own, so that one that fails keeps none of the others from hearing; what it
// throws or rejects with still reaches the page's errors. A watcher counts as running until the promise it gives
// settles, as a view's refresh does once it has drawn or its read has failed.
let running = 0;
let idle = [];
function done() {
  running -= 1;
  if (running) return;
  for (const resolve of idle) resolve();
  idle = [];
}
function changed(change, keep = false) {
  if (!keep) cache.clear();
  for (const fn of watchers) {
    running += 1;
    setTimeout(() => {
      let got;
      try {
        got = fn(change);
      } catch (err) {
        done();
        throw err;
      }
      Promise.resolve(got).then(done, (err) => {
        done();
        throw err;
      });
    });
  }
}

// The listing of the reviews as the page read it after its version moved (list.js polls that version on every page):
// rows("review") answers it from then on, and one of another version than the listing kept before tells every
// watcher, since how far a review is moves with its branch, which no ref of the state repository follows; the first
// tells them when a view read the reviews before it. What else was read stays.
let listedAt = null;
let reviewsRead = false;
function listed(answer, version) {
  const moved = listedAt === null ? reviewsRead : version !== listedAt;
  listedAt = version;
  cache.set(`/api/${FOLDER.review}`, Promise.resolve(answer));
  if (moved) changed({ version: false, comments: false, pins: false, reviews: true, own: false }, true);
}

// Resolves once every watcher has dealt with every change told so far: the page shows the last write, or the read
// after it failed.
const drawn = () => (running ? new Promise((resolve) => idle.push(resolve)) : Promise.resolve());
