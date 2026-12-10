// The view of a linked file, at /linked?url=ADDRESS, rules 156 to 164: the file of a forge that the address names,
// as a clone on this machine holds it, read only, with what was read, opening at the heading the address names; or
// the server's words why it cannot be shown. A branch under review goes on to the review's own view of the file, and
// a repository that no clone here knows to the forge. It reads once, when it opens.
// Takes CoDuck from core.js, esc, short, blobUrl and getJson from state.js, blobHtml from files.js and the icons from
// ui.js. Offers mount, refresh and keys.
import { CoDuck as R } from "./core.js";
import { esc, short, blobUrl, getJson } from "./state.js";
import { blobHtml } from "./files.js";
import { IC } from "./ui.js";

export { mount, refresh, keys };

const keys = null;
// As links.not_a_file words it in the server, each variable of a file template in capitals and {rest} as REF/PATH.
const shown = (template) => template.replace(/\{([a-z]+)\}/g, (_, v) => (v === "rest" ? "REF/PATH" : v.toUpperCase()));
const notAFile = () => `This is not the address of a file on ${R.FORGES.map((f) => f.host).join(" or ")}, which CoDuck reads as ${R.FORGES.map((f) => shown(f.file)).join(" or ")}, with no user, password or port.`;

async function mount(root) {
  const address = new URLSearchParams(location.search).get("url") || "";
  const named = R.githubFile(address);
  const hash = address.includes("#") ? address.slice(address.indexOf("#")) : "";
  root.dataset.cd = "linked";
  if (!named) {
    root.innerHTML = refusedHtml(address, null, notAFile());
    return;
  }
  root.innerHTML = '<div class="ck-wrap linked-page"><p class="muted" data-cd="linked-loading">Reading the file</p></div>';
  let got;
  try {
    got = await getJson(`/api/linked?url=${encodeURIComponent(address)}`);
  } catch (err) {
    root.innerHTML = refusedHtml(address, named, err.message);
    return;
  }
  // Each goes on in place of this address, so that Back leaves the view rather than coming to it again.
  if (got.review) return location.replace(blobUrl(got.path, { name: got.review }) + hash);
  if (got.known === false) return location.replace(address);
  draw(root, address, named, got, R.decoded(hash.slice(1)));
}

function refresh() {}

const hostHtml = (address, named) => `<a class="btn sm linked-host" href="${esc(address)}" data-cd="linked-host" rel="noopener noreferrer">${IC.ext}Open on ${esc(named.forge.host)}</a>`;
const repoWords = (named) => R.forgeAddress(named.forge, "remote", named.owner, named.repo);

// The address is linked only when it is one of a forge, since the query of this view can hold any text.
function refusedHtml(address, named, words) {
  const head = named ? `A file of ${esc(repoWords(named))}` : "A linked file";
  return `<div class="ck-wrap linked-page"><div class="ck-head"><h1 data-cd="page-title">${head}</h1></div><div class="notice fail linked-not" data-cd="linked-not"><p>${esc(words)}</p>${named ? hostHtml(address, named) : ""}</div></div>`;
}

// The relative links of a Markdown file go to the same ref as the address writes it: its segments before the path.
function draw(root, address, named, got, anchor) {
  const hosted = `https://${named.forge.host}/${named.raw.slice(0, named.raw.length - got.path.split("/").length).join("/")}`;
  const at = `${repoWords(named)}, ${got.ref}, commit ${short(got.commit)}, from the clone ${got.clone}, remote ${got.remote}, read only`;
  Object.assign(root.dataset, { path: got.path, commit: got.commit, clone: got.clone });
  root.innerHTML =
    `<div class="ck-wrap linked-page"><div class="ck-head linked-head"><h1 data-cd="page-title"><code>${esc(got.path)}</code></h1>${got.kind === "link" ? '<span class="muted">a link, by its target</span>' : ""}<span class="grow"></span>${hostHtml(address, named)}</div>` +
    `<p class="linked-at" data-cd="linked-at">${esc(at)}</p><div class="ck-card linked-file">${blobHtml({ path: got.path, data: got }, { hosted })}</div></div>`;
  const heading = anchor && [...root.querySelectorAll(".linked-file [id]")].find((el) => el.id === `user-content-${anchor}`);
  if (heading) heading.scrollIntoView({ block: "start" });
}
