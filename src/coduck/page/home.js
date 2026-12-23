// The view Home, at /, rules 214 to 233: three sections that fold, Pinned projects, Reviews and Issues. A pinned
// project's card lists its open issues and its open reviews; Reviews and Issues hold a segment for each pinned view of
// their list, read by the list's own code, and last the open ones no other list of their kind holds. Every list shows
// its starred items first, then the others, each the latest activity first, five at a time. A row's star sets and
// takes away its star, and a view's head unpins and renames the view; a row that opens a thing records where it was
// opened from, and the way back lands on it again. Rule 974: the text of a view of Issues is the server's to read, so
// Home asks which issues it keeps, once for each view with its other reads, and a view whose text the server refuses
// says so in the place of its rows. An ask that fails is no answer: the view keeps what Home read for its text
// before, or says that it was not read, and every other list is drawn.
// Takes esc, plural, I, reviewUrl and fmtDate from state.js, the requests from things.js, the pieces from ui.js,
// step, the controls of a view, the copy of a refused text and what a view keeps of an ask that failed from
// listbar.js, the views' rows from issues.js and list.js, the board's numbers from projects.js and the origin of
// the way back from way.js. Offers mount, refresh, keys and key.
import { esc, plural, I, reviewUrl, fmtDate } from "./state.js";
import { rows, pins, stars, summary, viewHref, href, newest } from "./things.js";
import { IC, pill, chip, num, help, keepPlace, issueLine, lineMain, star, starClicked, time, failedRead, readWorked, on } from "./ui.js";
import { step, pinnedViews, viewsOff, viewUnpin, viewPencil, viewRenameClicked, filterCopy, filterKept } from "./listbar.js";
import { viewAsked, keptBy as issuesKeptBy } from "./issues.js";
import { keptBy as reviewsKeptBy, shortAge } from "./list.js";
import { progressHtml, blockedHtml } from "./projects.js";
import { record, opens, taken } from "./way.js";

export { mount, refresh, keys, key };

const keys = { title: "Home", rows: [["j k", "move"], ["Enter", "open"], ["s", "star or unstar it"]] };
const CAP = 5;
const FOLDS = "coduck.home";
const OPEN_ISSUE = ["proposed", "todo", "in progress", "paused"];
const at = (stamp) => (stamp ? Date.parse(typeof stamp === "string" ? stamp : stamp.at) || 0 : 0);
const newestFirst = (a, b) => at(b.activity) - at(a.activity);

let root = null;
let d = null;
let drawn = false;
let cursor = null;
let landing = null;
let landed = null;
// What a star set on Home moved, to mark its rows for a moment.
let moved = null;
// How many rows each list shows, by its key, past the first five; it holds through a redraw, not across a load.
const shown = new Map();
// Each list drawn last, by its key: the words the way back says and every item of its set in its order.
let lists = new Map();
let ask = null;

// Rule 974: what the server answers for the text of each view of Issues, by the query of the view: one ask for
// each view that has a text, beside the other reads, so that a draw is of the rows and the names of one read. An
// ask that fails fails no read: load keeps for its view what Home read for that text before, for whichever view,
// or holds the failure where it read nothing for the text, and the failure brings the next read, which asks again.
const asked = (viewed) => Promise.all(viewed.views.filter((v) => v.page === "issues").map((v) => viewAsked(v.query).then((answer) => [v.query, answer])));

function reads() {
  const viewed = pinnedViews();
  return Promise.all([
    rows("review"),
    rows("issue"),
    rows("project"),
    rows("product"),
    pins().then(
      (names) => ({ names, problem: null }),
      (err) => (err.status === 409 ? { names: [], problem: err } : Promise.reject(err)),
    ),
    viewed,
    stars().catch((err) => (err.status === 409 ? { issues: [], reviews: [] } : Promise.reject(err))),
    summary().catch(() => null),
    viewed.then(asked),
  ]);
}

async function load() {
  const got = await ask();
  if (!got) return false;
  const [reviews, issues, projects, products, pinned, viewed, starred, talk, answers] = got;
  const usable = projects.filter((p) => !p.unreadable);
  const byName = new Map(usable.map((p) => [p.name, p]));
  const order = new Map(pinned.names.map((n, i) => [n, i]));
  const before = new Map(d ? [...d.answers.values()].map((answer) => [answer.text, answer]) : []);
  d = {
    reviews: reviews.filter((r) => !r.refused),
    issues,
    products: products.filter((p) => !p.unreadable),
    titles: new Map(usable.map((p) => [p.name, p.title])),
    problem: pinned.problem,
    // Rule 217: the pinned names that are projects CoDuck reads, by activity, ties in the order pinned.
    pinned: pinned.names
      .map((n) => byName.get(n))
      .filter(Boolean)
      .sort((a, b) => at(b.activity) - at(a.activity) || order.get(a.name) - order.get(b.name)),
    views: pinned.problem ? [] : viewed.views,
    answers: new Map(answers.map(([query, answer]) => [query, filterKept(before.get(answer.text), answer)])),
    // Rule 7.7: a read of the views that failed keeps those read before, their pin and pencil off.
    off: viewsOff(viewed),
    stars: { issue: new Set(pinned.problem ? [] : starred.issues), review: new Set(pinned.problem ? [] : starred.reviews) },
    talk: talk ? talk.issues || {} : {},
  };
  d.offered = new Map(d.products.map((p) => [p.name, p.labels || []]));
  return true;
}

async function mount(el) {
  root = el;
  ask = newest(reads);
  landing = taken();
  // A star moves its rows in every list that holds the item, and they are marked for a moment once it is drawn.
  on("star", (b, e) => {
    if (e.type === "click") moved = `${b.dataset.kind}:${b.dataset.name}`;
    return starClicked(b, e);
  });
  on("home-fold", (b, e) => e.type === "click" && fold(b.dataset.section));
  on("show-more", (b, e) => e.type === "click" && more(b.dataset.list, CAP));
  on("show-first", (b, e) => {
    if (e.type !== "click") return;
    shown.delete(b.dataset.list);
    redraw();
  });
  on("view-unpin", (b, e) => (e.type === "click" ? unpin(b) : undefined));
  on("view-rename", viewRenameClicked);
  opens(root, (a, t) => originOf(a.closest("[data-cd=home-list]"), t.kind));
  root.addEventListener("click", openRow);
  try {
    if (!(await load())) return;
  } catch (err) {
    failedRead(root, err, false, { title: "Home" });
    return;
  }
  readWorked();
  draw();
  drawn = true;
}

async function refresh() {
  try {
    if (!(await load())) return;
  } catch (err) {
    failedRead(root, err, drawn, { title: "Home" });
    return;
  }
  readWorked();
  if (!drawn) {
    draw();
    drawn = true;
    return;
  }
  redraw();
  const was = moved;
  setTimeout(() => {
    if (moved === was) moved = null;
  }, 1500);
}

function redraw() {
  keepPlace(root, draw);
}

// ==== the sets

const isStarred = (kind, name) => d.stars[kind].has(name);
const openIssue = (r) => !r.unreadable && OPEN_ISSUE.includes(r.state);
const openReview = (r) => r.state === "open";

// Rule 216: the starred items of a set by latest activity, then the others the same way.
function starFirst(kind, set) {
  const on = set.filter((r) => isStarred(kind, r.name)).sort(newestFirst);
  return { list: [...on, ...set.filter((r) => !isStarred(kind, r.name)).sort(newestFirst)], starred: on.length };
}

// Rule 218: a project's open issues, on its board directly or through their parents, and its open reviews, those it
// names or reaches through an issue on its board.
const projectSet = (kind, p) => (kind === "issue" ? d.issues.filter((r) => openIssue(r) && r.projects.includes(p.name)) : d.reviews.filter((r) => openReview(r) && r.projects.includes(p.name)));

// Rules 219 and 974: what a view keeps, by its list's own code, its state among its filters, and for a view of Issues
// its text by the names that the server answered for it.
const viewSet = (v) => (v.page === "issues" ? issuesKeptBy(v.query, d.issues, d.products, d.answers.get(v.query)) : reviewsKeptBy(v.query, d.reviews, (n) => d.titles.get(n) || n));

// ==== the rows

const keyOf = (list, kind, name) => `${list} ${kind}:${name}`;
const marked = (kind, name) => (moved === `${kind}:${name}` ? " flash" : "");

function issueRow(list, r, card) {
  const t = d.talk[r.name];
  return issueLine(r, {
    star: star("issue", r.name, { on: isStarred("issue", r.name), problem: d.problem }),
    menu: false,
    labels: !card,
    where: !card,
    titles: d.titles,
    offered: r.product ? d.offered.get(r.product.name) || [] : [],
    waiting: t ? t.waiting : 0,
    keep: keyOf(list, "issue", r.name),
    current: cursor === keyOf(list, "issue", r.name),
    cls: `home-line${marked("issue", r.name)}`,
  });
}

const REASONS = { unreviewed: "Not reviewed yet", messages: "New messages", commits: "New commits", updated: "New description or base", ready: "Said ready", drafts: "Your drafts" };

// Rule 224: what a review's row says of it: what is new for you with its age, else that it waits on the author, or
// for a finished review its state and when. The words of what is new stand in a span of their own, which a narrow
// list leaves out, and first in the tooltip.
function waits(r) {
  if (r.state !== "open") return `<span class="home-quiet" data-cd="waits">${esc(r.state)} ${time(r.finished)}</span>`;
  if (!r.new.length) return '<span class="home-quiet" data-cd="waits" title="Nothing is new for you in it: the last word is yours">waits on the author</span>';
  const words = REASONS[r.new[0]] || r.new[0];
  return `<span class="wait" data-cd="new-mark" data-reason="${esc(r.new[0])}" title="${esc(words)}: new for you since ${esc(fmtDate(r.newSince))}">${I.clock}<span class="wait-t"><span class="ck-mark-w">${esc(words)}, </span>${esc(shortAge(r.newSince))}</span></span>`;
}

// A row in a project's card leaves out what the card says: its product and its projects.
function reviewRow(list, r, card) {
  const to = reviewUrl(r.name);
  const where = [];
  const first = r.projects[0];
  if (!card) where.push(chip.product(r.product, { cut: true }));
  if (!card && first) where.push(chip.project({ name: first, title: d.titles.get(first) || first }, { cut: true, max: 40 }));
  // What is new for you is a mark, which no short line cuts; the words that nothing is new give way as a part does.
  const news = r.state === "open" && r.new.length > 0;
  if (!news) where.push(waits(r));
  const keep = keyOf(list, "review", r.name);
  const cls = ["ck-line", "home-line", r.state === "open" ? "" : "closed", marked("review", r.name).trim()].filter(Boolean).join(" ");
  const when = `<span class="ck-line-when" data-cd="when" title="Latest activity ${esc(fmtDate(r.activity))}">${time(r.activity)}</span>`;
  return `<div class="${cls}" data-cd="review-line" data-name="${esc(r.name)}" data-state="${esc(r.state)}" data-keep="${esc(keep)}" data-href="${esc(to)}"${cursor === keep ? ' aria-current="true"' : ""}>${star("review", r.name, { on: isStarred("review", r.name), problem: d.problem })}${pill.review(r.state, r.status, r.relation, r.head, r.recorded && r.recorded.head)}${lineMain(to, r.title, r.name, where, news ? [waits(r)] : [], when)}</div>`;
}

// ==== the lists

// A list: o.key names it; o.list (project, view or others), o.kind, o.name, o.label (what the way back says after
// "Home: "), o.head (HTML of its heading), o.sorted (starFirst of its set), o.empty, o.card and o.refused, the HTML
// that stands in the place of the rows of a view whose text is refused or could not be asked about. It shows five,
// or as far as Show more opened it, a thin line after its last starred row while rows of both parts show.
function listHtml(o) {
  lists.set(o.key, { label: `Home: ${o.label}`, kind: o.kind, names: o.sorted.list.map((r) => r.name) });
  const n = Math.min(o.sorted.list.length, shown.get(o.key) || CAP);
  const rowsShown = o.sorted.list.slice(0, n);
  const line = (i) => (i === o.sorted.starred && i > 0 ? '<div class="home-starline" data-cd="star-line" aria-hidden="true"></div>' : "");
  const body = o.refused || (rowsShown.length ? rowsShown.map((r, i) => line(i) + (o.kind === "issue" ? issueRow(o.key, r, o.card) : reviewRow(o.key, r, o.card))).join("") : `<p class="home-empty" data-cd="empty">${o.empty}</p>`);
  const rest = o.sorted.list.length - n;
  const foot = rest
    ? `<div class="home-more"><button type="button" class="link" data-cd="show-more" data-do="show-more" data-list="${esc(o.key)}">Show ${Math.min(rest, CAP)} more</button><span class="muted-sm" data-cd="shown-count">${n} of ${o.sorted.list.length} shown</span></div>`
    : n > CAP
      ? `<div class="home-more"><button type="button" class="link" data-cd="show-first" data-do="show-first" data-list="${esc(o.key)}">Show the first ${CAP}</button></div>`
      : "";
  return `<div class="home-list${o.card ? " home-sub" : ""}" data-cd="home-list" data-list="${o.list}" data-kind="${o.kind}"${o.name ? ` data-name="${esc(o.name)}"` : ""} data-key="${esc(o.key)}" data-n="${o.sorted.list.length}" data-starred="${o.sorted.starred}" data-shown="${rowsShown.length}">${o.head}<div class="home-rows">${body}${foot}</div></div>`;
}

const starWords = (sorted) => (sorted.starred ? `, ${sorted.starred} starred` : "");

// Rule 218: a pinned project's card: its board in numbers, then its open issues and its open reviews.
function projectHtml(p) {
  const issues = starFirst("issue", projectSet("issue", p));
  const reviews = starFirst("review", projectSet("review", p));
  const board = href("project", p.name);
  const tab = href("project", p.name, { tab: "reviews" });
  const head = `<div class="home-card-h"><a class="home-card-t" href="${esc(board)}">${IC.project}<span>${esc(p.title)}</span></a>${num(p.name)}${p.state === "closed" ? '<span class="ck-pstate closed">Closed</span>' : ""}<span class="home-active" title="The newest change of its file, of an issue on its board, or a comment on either">active ${time(p.activity ? p.activity.at : null)}</span><span class="grow"></span>${chip.product(p.product)}</div>`;
  const numbers = `${progressHtml(p.counts, { lead: (n) => `${plural(n, "issue")}:` })}<div class="home-card-m">${blockedHtml(p)}<span class="home-dot">·</span><a href="${esc(tab)}" data-cd="open-reviews">${plural(reviews.list.length, "open review")}</a></div>`;
  const sub = (title, to, sorted, words) => `<div class="home-sub-h" data-cd="list-head"><a href="${esc(to)}" data-cd="list-open" title="${esc(words)}">${title}</a><span class="muted-sm">${sorted.list.length} open${starWords(sorted)}</span></div>`;
  const left = listHtml({ key: `project ${p.name} issue`, list: "project", kind: "issue", name: p.name, label: `${p.title}, issues`, head: sub("Issues", board, issues, "Its board"), sorted: issues, empty: "No open issue is on its board.", card: true });
  const right = listHtml({ key: `project ${p.name} review`, list: "project", kind: "review", name: p.name, label: `${p.title}, reviews`, head: sub("Reviews", tab, reviews, "Its tab Reviews"), sorted: reviews, empty: "No open review is of it.", card: true });
  return `<div class="home-card" data-cd="home-project" data-name="${esc(p.name)}" data-state="${esc(p.state)}">${head}${numbers}<div class="home-two">${left}${right}</div></div>`;
}

const STATE_WORD = { open: "open", closed: "closed", done: "done", all: "" };

// Rule 974: what a view whose text the server refuses shows in the place of its rows: the server's words, the copy
// of the text with the place of the mistake marked, and how to mend the view, in the two steps that keep its name.
// Such a view holds no issue.
function refusedHtml(r) {
  const copy = filterCopy(r);
  return `<div class="home-refused" data-cd="view-refused"><p class="ck-hint warn" data-cd="view-words">The text of this view is no filter: ${esc(r.words)}</p>${copy ? `<p class="filter-echo" data-cd="view-echo">${copy}</p>` : ""}<p class="ck-hint" data-cd="view-mend">Open the view, unpin it there with Pinned, then mend the text and pin it again.</p></div>`;
}

// Rule 974: what a view whose ask failed shows, where Home holds no answer for its text: in the place of its count
// that it was not read, in the grey of a count and with no sign, since nothing is known to be wrong with its text,
// and in the place of its rows the words of the failure and what happens next. Such a view holds no issue.
const NOT_ASKED = "CoDuck could not ask which issues this view keeps";
const failedCount = () => `<span class="home-seg-n" data-cd="failed-count" title="${NOT_ASKED}">not read</span>`;
const failedHtml = (r) => `<div class="home-refused" data-cd="view-failed"><p class="ck-hint warn" data-cd="view-words">${NOT_ASKED}: ${esc(r.failure)}.</p><p class="ck-hint" data-cd="view-again">Home asks again by itself; meanwhile its issues stand under Other open issues.</p></div>`;

// Rules 219 and 220: a segment for each pinned view of the list, in the order pinned, then the open items of the
// kind that no card and no view of the list holds.
function segmentsHtml(kind) {
  const page = kind === "issue" ? "issues" : "reviews";
  const noun = kind;
  const held = new Set();
  for (const p of d.pinned) for (const r of projectSet(kind, p)) held.add(r.name);
  const mine = d.views.filter((v) => v.page === page);
  const segs = mine.map((v) => {
    const got = viewSet(v);
    for (const r of got.rows) held.add(r.name);
    const sorted = starFirst(kind, got.rows);
    const word = STATE_WORD[got.f.state] || "";
    // Rule 3.10: a view of New for you counts "18 reviews new for you".
    const n = got.f.state === "new" ? `${plural(sorted.list.length, noun)} new for you` : plural(sorted.list.length, `${word ? `${word} ` : ""}${noun}`);
    const failed = got.refusal && got.refusal.failed;
    const count = failed ? failedCount() : got.refusal ? `<span class="home-seg-n home-refused-n" data-cd="refused-count">${IC.alert}filter refused</span>` : `<span class="home-seg-n">${n}${starWords(sorted)}</span>`;
    // Rule 7.1: the pin unpins at once, the pencil renames.
    const pin = `<button type="button" class="icon-btn home-view-pin" data-do="view-unpin" data-cd="view-unpin" data-name="${esc(v.name)}" aria-pressed="true" title="${esc(d.off || `Unpin the view ${v.name}`)}" aria-label="Unpin the view ${esc(v.name)}"${d.off ? " disabled" : ""}>${IC.viewPin}</button>`;
    const head = `<div class="home-seg-h" data-cd="list-head">${pin}<b>${esc(v.name)}</b>${viewPencil(v.name, d.off)}${count}<span class="grow"></span><a href="${esc(viewHref(v))}" data-cd="list-open" title="${kind === "issue" ? "Issues" : "The Reviews list"} at the view's address">Open the view</a></div>`;
    return listHtml({ key: `view ${v.name}`, list: "view", kind, name: v.name, label: v.name, head, sorted, empty: `The view keeps no ${noun} now.`, refused: failed ? failedHtml(got.refusal) : got.refusal ? refusedHtml(got.refusal) : "" });
  });
  const open = kind === "issue" ? d.issues.filter(openIssue) : d.reviews.filter(openReview);
  const others = starFirst(kind, open.filter((r) => !held.has(r.name)));
  const title = `Other open ${noun}s`;
  const why = `The open ${noun}s that no pinned project and no pinned view above holds${kind === "issue" ? ", outside the inbox" : ""}: the starred ones first, then the others, each the latest activity first.`;
  const to = kind === "issue" ? href("issues") : href("reviews");
  const whole = `The whole list at its own address, the ${noun}s of pinned projects and views among them`;
  const head = `<div class="home-seg-h home-others" data-cd="list-head">${IC.lines}<b>${esc(title)}</b>${help(why, title)}<span class="home-seg-n">${plural(others.list.length, noun)}${starWords(others)}</span><span class="grow"></span><a href="${esc(to)}" data-cd="list-open" title="${esc(whole)}">${kind === "issue" ? "Open Issues" : "Open the Reviews list"}</a></div>`;
  const none = kind === "issue" ? "No issue is open outside the inbox." : "No review is open yet. <code>coduck review new</code> in a clone, on the branch to review, opens one.";
  const empty = open.length ? `Every open ${noun} is in a pinned project or a pinned view above.` : none;
  segs.push(listHtml({ key: `others ${kind}`, list: "others", kind, label: `other open ${noun}s`, head, sorted: others, empty }));
  return { html: `<div class="ck-lcard home-segs">${segs.join("")}</div>`, views: mine.length, others: others.list.length };
}

// ==== the sections

function folds() {
  try {
    return JSON.parse(sessionStorage.getItem(FOLDS) || "{}") || {};
  } catch {
    return {};
  }
}

function keepFolds(f) {
  try {
    sessionStorage.setItem(FOLDS, JSON.stringify(f));
  } catch {
    // A storage that is full or off folds for this load alone.
  }
}

let shut = null;
const folded = (id) => (shut || (shut = folds()))[id] === true;

function fold(id) {
  const f = { ...(shut || folds()) };
  f[id] = !f[id];
  shut = f;
  keepFolds(f);
  redraw();
}

// icon stands before the title, as the pin of a project before Pinned projects, rule 234.
function sectionHtml(id, title, counts, body, hint, icon = "") {
  const closed = folded(id);
  return `<section class="home-sec${closed ? " folded" : ""}" data-cd="home-section" data-section="${id}" aria-expanded="${!closed}"><div class="home-sec-h"><button type="button" class="icon-btn home-fold" data-cd="home-fold" data-do="home-fold" data-section="${id}" aria-expanded="${!closed}" title="${closed ? "Unfold" : "Fold"} it">${closed ? IC.right : IC.down}</button>${icon}<h2 class="home-sec-t" data-cd="home-fold" data-do="home-fold" data-section="${id}" aria-expanded="${!closed}">${esc(title)}</h2><span class="muted">${counts}</span>${help(hint, title)}</div>${closed ? "" : `<div class="home-sec-b">${body}</div>`}</section>`;
}

// Rule 228: the first draw after a way back lands on its row, whichever read brought it.
function draw() {
  paint();
  if (!landing) return;
  if (land()) paint();
  toLanded();
}

function paint() {
  lists = new Map();
  const inbox = d.issues.filter((r) => r.state === "inbox").length;
  const about = "What you keep close, in three parts that fold: the projects you pinned, each with its open issues and reviews; then a list for each view of the Reviews list and of Issues you pinned, and the open reviews and issues no list above holds. In every list the starred ones stand first, then the others, each the latest activity first. The reviews with something new for you are counted on the Reviews tab of the bar.";
  const cards = d.problem
    ? `<p class="home-empty ck-bad" data-cd="pins-problem">${esc(d.problem.message)}</p>`
    : d.pinned.length
      ? `<div class="home-cards">${d.pinned.map(projectHtml).join("")}</div>`
      : `<p class="home-empty" data-cd="empty">No project is pinned. Pin one on Projects or on its page.</p>`;
  const onBoards = new Set(d.pinned.flatMap((p) => projectSet("issue", p).map((r) => r.name))).size;
  const reviews = segmentsHtml("review");
  const issues = segmentsHtml("issue");
  root.innerHTML =
    `<div class="ck-wrap home-page"><div class="ck-head home-head"><h1 data-cd="page-title">Home</h1>${help(about, "About Home")}<span class="grow"></span><a class="btn issues-inbox" href="${esc(href("inbox"))}" data-cd="inbox-button" data-n="${inbox}" title="What nobody has triaged yet">${IC.inbox}The inbox<span class="cnt">${inbox}</span></a></div>` +
    sectionHtml("projects", "Pinned projects", `${plural(d.pinned.length, "pinned project")}${d.pinned.length ? `, ${plural(onBoards, "open issue")} on their boards` : ""}`, cards, "The projects you pinned, the latest activity first: the newest change of the project's file, of an issue on its board, or a comment on either. Each lists its open issues and its open reviews, the starred ones first.", `<span class="home-sec-ic">${IC.pin}</span>`) +
    sectionHtml("reviews", "Reviews", `${plural(reviews.views, "pinned view")}, ${plural(reviews.others, "other open review")}, ${d.stars.review.size} starred`, reviews.html, "A list for each view of the Reviews list you pinned, then the other open reviews, each the starred ones first.") +
    sectionHtml("issues", "Issues", `${plural(issues.views, "pinned view")}, ${plural(issues.others, "other open issue")}, ${d.stars.issue.size} starred`, issues.html, "A list for each view of Issues you pinned, then the other open issues outside the inbox, each the starred ones first.") +
    "</div>";
}

function more(key, by) {
  shown.set(key, (shown.get(key) || CAP) + by);
  redraw();
}

// Rule 8.8: after an unpin the focus goes to the pin of the next view's head in the page's order, whichever section
// it stands in, else to the Open link of the list that followed the view; after its Undo, back to the view's own pin.
function unpin(b) {
  const v = d.views.find((x) => x.name === b.dataset.name);
  const all = [...root.querySelectorAll("[data-cd=home-list]")];
  const at = all.indexOf(b.closest("[data-cd=home-list]"));
  const next = all.slice(at + 1).find((x) => x.dataset.list === "view") || all[at + 1];
  const listOf = (key) => [...root.querySelectorAll("[data-cd=home-list]")].find((x) => x.dataset.key === key);
  return viewUnpin(v, (undone) => {
    const list = listOf(undone ? `view ${v.name}` : next && next.dataset.key);
    const to = list && list.querySelector("[data-cd=list-head] [data-cd=view-unpin], [data-cd=list-head] [data-cd=list-open]");
    if (to) to.focus();
  });
}

// ==== the way back

// Rule 227: the origin a row of a list records: the list's words, Home's address and every item of its set.
function originOf(list, kind) {
  const got = list && lists.get(list.dataset.key);
  return got && got.kind === kind ? { label: got.label, href: "/", kind, rows: got.names } : null;
}

// A plain click on a row, but on its controls and links, opens its thing, as a click on its title does.
function openRow(e) {
  if (e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || String(window.getSelection())) return;
  if (e.target.closest("a, button, input, label, [role=link]")) return;
  const row = e.target.closest("[data-cd=issue-row][data-href], [data-cd=review-line][data-href]");
  if (row) location.href = row.dataset.href;
}

// Rule 228: the way back finds its row in the list whose words it carries, else in the first list of the page that
// holds the item; it unfolds the list's section and shows the list as far as the row, five at a time. It reads the
// lists the last paint made, and answers whether it found the row.
function land() {
  const back = landing;
  landing = null;
  if (!back || (back.kind !== "issue" && back.kind !== "review")) return false;
  const all = [...lists.entries()].filter(([, x]) => x.kind === back.kind && x.names.includes(back.name));
  const found = all.find(([, x]) => x.label === back.label) || all[0];
  if (!found) return false;
  const [key, x] = found;
  const section = key.startsWith("project ") ? "projects" : back.kind === "issue" ? "issues" : "reviews";
  if (folded(section)) {
    shut = { ...shut, [section]: false };
    keepFolds(shut);
  }
  const i = x.names.indexOf(back.name);
  if (i >= CAP) shown.set(key, Math.ceil((i + 1) / CAP) * CAP);
  cursor = keyOf(key, back.kind, back.name);
  landed = cursor;
  return true;
}

function toLanded() {
  const row = landed && [...root.querySelectorAll("[data-keep]")].find((x) => x.dataset.keep === landed);
  landed = null;
  if (!row) return;
  row.scrollIntoView({ block: "center" });
  row.classList.add("flash");
}

// ==== the keys

const rowsShown = () => [...root.querySelectorAll("[data-cd=issue-row], [data-cd=review-line]")].filter((x) => x.getClientRects().length);

function key(e) {
  const list = rowsShown();
  if (e.key === "j" || e.key === "k") {
    const now = step(list, e.key === "j" ? 1 : -1);
    cursor = now ? now.dataset.keep : null;
    return !!now;
  }
  const now = list.find((x) => x.getAttribute("aria-current") === "true");
  if (!now) return false;
  if (e.key === "Enter") {
    const kind = now.dataset.cd === "issue-row" ? "issue" : "review";
    const origin = originOf(now.closest("[data-cd=home-list]"), kind);
    if (origin) record(origin);
    location.href = now.dataset.href;
    return true;
  }
  if (e.key === "s") {
    const b = now.querySelector("[data-cd=star]");
    if (b && !b.disabled) b.click();
    return true;
  }
  return false;
}
