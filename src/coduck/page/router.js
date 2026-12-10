// The addresses of the page. Every address is a load of its own, and route reads which view it shows; a name in it
// given by its id or its words alone is resolved to the full name, which then replaces it in the address.
// Takes CoDuck from core.js, esc from state.js, lookup, rows, href and watch from things.js and readFailed from
// ui.js. Offers route, resolve and nothingHtml.
import { CoDuck as R } from "./core.js";
import { esc } from "./state.js";
import { lookup, rows, href, watch } from "./things.js";
import { readFailed } from "./ui.js";

export { route, resolve, nothingHtml };

// view: the module that draws the page (reviews and review are the review list and a review, as before); nav: the
// tab or icon of the app bar that is on, the cog for Problems and Held back alone; page: whose keys the shortcuts dialog shows first; kind: what a name in
// the path names; params: what the path says; tail: the part of the path after the name, kept when the name is
// resolved.
function route() {
  const path = location.pathname;
  // Rule 232: the list's addresses of 1.2.0, the root with a query, go on to the list at /reviews.
  if (path === "/" && location.search) history.replaceState(history.state, "", `/reviews${location.search}${location.hash}`);
  else if (path === "/") return { view: "home", nav: "", page: "home", params: {} };
  if (location.pathname === "/reviews") return { view: "reviews", nav: "reviews", page: "reviews", params: {} };
  const raw = path.split("/");
  const [, top, name, ...more] = raw.map(R.decoded);
  // A review, one of its threads with one comment in it, or a file of its head, as the server serves them.
  if (top === "reviews" && name) {
    const [word, id, number, ...rest] = more;
    const tail = more.length ? `/${raw.slice(3).join("/")}` : "";
    const at = { view: "review", nav: "reviews", page: "review", kind: "review", tail };
    if (!more.length) return { ...at, params: { name, thread: null, blob: null } };
    if (word === "thread" && id && (number === undefined || /^\d{1,6}$/.test(number)) && !rest.length) return { ...at, params: { name, thread: { thread: id, message: number === undefined ? null : Number(number) }, blob: null } };
    if (word === "blob" && id) return { ...at, params: { name, thread: null, blob: more.slice(1).join("/") } };
  }
  const lists = { projects: ["projects", "projects"], issues: ["issues", "issues"], inbox: ["inbox", "inbox"], products: ["products", "products"], problems: ["problems", "settings"], held: ["held", "settings"], linked: ["linked", ""] };
  const one = { projects: ["project", "projects", "project"], issues: ["issue", "issues", "issue"], products: ["products", "products", "product"] };
  if (lists[top] && name === undefined) return { view: lists[top][0], nav: lists[top][1], page: lists[top][0], params: {} };
  if (one[top] && name && !more.length) return { view: one[top][0], nav: one[top][1], page: one[top][2], kind: one[top][2], params: { name } };
  // The address of a thread of an issue or a project, and of one comment in it, as the server serves them.
  const [word, id, number, ...rest] = more;
  const comment = number === undefined || /^\d{1,6}$/.test(number);
  if ((top === "issues" || top === "projects") && name && word === "thread" && id && comment && !rest.length) {
    const tail = `/thread/${encodeURIComponent(id)}${number === undefined ? "" : `/${number}`}`;
    return { view: one[top][0], nav: one[top][1], page: one[top][2], kind: one[top][2], params: { name, thread: id, message: number === undefined ? null : Number(number) }, tail };
  }
  return { view: "nothing", nav: "", page: "", params: {} };
}

// What a name names, the address of its list and the words of the link there.
const WORDS = { issue: ["issue", "/issues", "All issues"], project: ["project", "/projects", "All projects"], product: ["product", "/products", "All products"], review: ["review", "/reviews", "All reviews"] };

// The full name the text names, after the address is made to say it, with the tail that followed the name; or null
// once root says that nothing, or more than one thing, has that name. Only a 404, and a 409 that names the things
// that fit, answer about the name; a lookup that failed otherwise, as for a state repository CoDuck cannot read,
// says so in root, and asks again on Try again or once the watch hears from the server.
const several = (err) => err.status === 409 && !!err.body && Array.isArray(err.body.names);
async function resolve(kind, text, root, tail = "") {
  for (;;) {
    let name;
    try {
      name = await lookup(kind, text);
    } catch (err) {
      if (err.status !== 404 && !several(err)) {
        root.innerHTML = readFailed(err, { kind, name: text, retry: true });
        await retried(root);
        continue;
      }
      root.innerHTML = await unresolvedHtml(kind, text, err);
      return null;
    }
    if (name !== text) history.replaceState(history.state, "", `${href(kind, name)}${tail}${location.search}${location.hash}`);
    return name;
  }
}

const retried = (root) =>
  new Promise((done) => {
    const button = root.querySelector("[data-cd=read-retry]");
    let stop = () => {};
    const go = () => {
      stop();
      if (button) button.removeEventListener("click", go);
      done();
    };
    stop = watch(go);
    if (button) button.addEventListener("click", go);
  });

async function unresolvedHtml(kind, text, err) {
  const [word, list, all] = WORDS[kind];
  const back = `<p><a href="${esc(list)}">${esc(all)}</a></p>`;
  let things = [];
  try {
    things = await rows(kind);
  } catch {
    // The names alone still say which to choose.
  }
  const titles = new Map(things.map((r) => [r.name, r.title]));
  const choice = (n) => `<a href="${esc(href(kind, n))}" data-cd="name-choice" data-name="${esc(n)}"><code>${esc(n)}</code>${titles.has(n) ? ` <span class="muted">${esc(titles.get(n))}</span>` : ""}</a>`;
  const names = several(err) ? err.body.names : null;
  if (!names) {
    const meant = err.status === 404 && err.body && typeof err.body.hint === "string" ? err.body.hint : null;
    return `<div class="ck-wrap"><div class="ck-nothing" data-cd="not-found" data-name="${esc(text)}"><h1>No such ${esc(word)}</h1><p>${esc(err.message)}</p>${meant ? `<p>It may mean ${esc(meant)}: ${choice(meant)}</p>` : ""}${back}</div></div>`;
  }
  return `<div class="ck-wrap"><div class="ck-nothing" data-cd="name-notice" data-name="${esc(text)}"><h1>More than one ${esc(word)} fits ${esc(text)}</h1><p>${esc(err.message)}</p><ul class="ck-choices">${names.map((n) => `<li>${choice(n)}</li>`).join("")}</ul>${back}</div></div>`;
}

const nothingHtml = () => `<div class="ck-wrap"><div class="ck-nothing" data-cd="nothing"><h1>Nothing is here</h1><p>CoDuck has no page at <code>${esc(location.pathname)}</code>.</p><p><a href="/">Home</a></p></div></div>`;
