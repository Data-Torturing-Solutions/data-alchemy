// Presenter console. The token is kept in sessionStorage only (cleared when the tab closes).
import { api, connect, fmt, h, room } from "./common.js";

const $ = (id) => document.getElementById(id);
let token = sessionStorage.getItem("da_admin_token") || "";
let roomCode = room() || sessionStorage.getItem("da_admin_room") || "";
let refreshTimer = null;
let conn = null;
let busy = false;

$("room").value = roomCode;
$("token").value = token;

async function action(name, extra = {}) {
  if (busy) return;
  busy = true;
  try {
    const r = await api("/api/admin/action", { method: "POST", body: { action: name, ...extra }, token, roomCode });
    render(r.state);
  } catch (e) {
    alert(`Action failed: ${e.error || e}`);
  } finally {
    busy = false;
  }
}

async function load() {
  try {
    const s = await api("/api/admin/state", { token, roomCode });
    $("login-msg").textContent = "";
    $("console").hidden = false;
    render(s);
    return true;
  } catch (e) {
    $("login-msg").textContent = e.status === 401 ? "Wrong PIN." : e.status === 429 ? `Too many wrong PINs from this network: ${e.error}` : e.status === 503 ? "ADMIN_TOKEN secret is not set on the worker." : `Could not connect: ${e.error}`;
    return false;
  }
}

function summary(a) {
  if (a.kind === "poll") return a.options.map((o, i) => `${o}: ${a.counts[i]}`).join(" · ");
  if (a.kind === "match") return `same ${a.counts.same} / different ${a.counts.different} · truth: ${a.truth} · matcher ${fmt(a.matcher_probability)}`;
  return `${a.total} guesses · official ${fmt(a.official?.value, a.unit)} · pipeline ${fmt(a.pipeline?.value, a.unit)}${a.median != null ? ` · median ${fmt(a.median)}` : ""}`;
}

function title(a) {
  if (a.kind === "match") return `${a.left.text}  ⟷  ${a.right.text}`;
  return a.question;
}

function render(s) {
  $("audience").textContent = `${s.audience} connected`;
  const live = s.activities.find((a) => a.key === s.liveKey);
  $("live-now").textContent = live ? `${live.kind}: ${title(live)} (${live.status}${live.revealed ? ", revealed" : ""}, ${live.total} votes)` : "Nothing live";
  $("qa-toggle").textContent = s.qa.open ? "Close Q&A" : "Open Q&A";
  $("premod-toggle").textContent = s.qa.premod ? "Pre-moderation: ON (new questions need Unhide)" : "Pre-moderation: off";
  $("sample-note").hidden = !s.sample;
  $("sample-note").textContent = s.sample ? `Sample content loaded. ${s.notice}` : "";

  // only the kinds this content has (the deck no longer uses the match game, so its group and screen disappear)
  const kinds = ["poll", "match", "assay"].filter((k) => s.activities.some((a) => a.kind === k));
  $("activities").replaceChildren(...kinds.map((kind) => h("div", { class: "group" },
    h("h3", {}, kind),
    s.activities.filter((a) => a.kind === kind).sort((x, y) => (x.slide ?? 1e9) - (y.slide ?? 1e9)).map((a) => h("article", { class: `act${a.key === s.liveKey ? " is-live" : ""}` },
      h("p", { class: "act-title" }, title(a)),
      h("p", { class: "muted small" }, `${a.slide ? `slide ${a.slide}` : "spare: not on a slide"} · ${a.key} · ${a.status}${a.revealed ? " · revealed" : ""} · ${a.total} votes`),
      h("p", { class: "small" }, summary(a)),
      h("div", { class: "row wrap" },
        h("button", { type: "button", onclick: () => action("live", { activity: a.key }), disabled: a.key === s.liveKey }, "Go live"),
        h("button", { type: "button", onclick: () => action("open", { activity: a.key }), disabled: a.status === "open" }, "Open"),
        h("button", { type: "button", onclick: () => action("close", { activity: a.key }), disabled: a.status !== "open" }, "Close"),
        a.revealed
          ? h("button", { type: "button", onclick: () => action("unreveal", { activity: a.key }) }, "Hide answer")
          : h("button", { type: "button", class: "primary", onclick: () => action("reveal", { activity: a.key }) }, "Reveal"),
        h("button", { type: "button", class: "danger", onclick: () => confirm(`Reset votes for ${a.key}?`) && action("reset", { activity: a.key }) }, "Reset")))))));

  const qs = s.allQuestions;
  $("questions").replaceChildren(...(qs.length ? qs.map((q) => h("li", { class: q.hidden ? "hidden-q" : q.answered ? "answered" : "" },
    h("span", { class: "votes" }, `▲ ${q.votes}`),
    h("span", { class: "qtext" }, q.text),
    h("span", { class: "row" },
      h("button", { type: "button", onclick: () => action(q.answered ? "unanswered" : "answered", { question: q.id }) }, q.answered ? "Unmark" : "Answered"),
      h("button", { type: "button", class: q.hidden ? "" : "danger", onclick: () => action(q.hidden ? "unhide" : "hide", { question: q.id }) }, q.hidden ? "Unhide" : "Hide"),
      // Hide keeps the text until the room is deleted; Delete removes it (and its upvotes) for good
      h("button", { type: "button", class: "danger", onclick: () => confirm("Delete this question for good?") && action("delete", { question: q.id }) }, "Delete"))))
    : [h("li", { class: "muted" }, "No questions yet.")]));

  const q = roomCode ? `?room=${encodeURIComponent(roomCode)}` : "";
  $("screens").replaceChildren(...["join", ...kinds, "qa"].map((w) => {
    const u = `${location.origin}/screen/${w}${q}`;
    return h("li", {}, h("a", { href: u, target: "_blank", rel: "noopener" }, u));
  }));
}

$("qa-toggle").addEventListener("click", () => action($("qa-toggle").textContent.startsWith("Close") ? "qa_close" : "qa_open"));
$("premod-toggle").addEventListener("click", () => action($("premod-toggle").textContent.includes("ON") ? "qa_premod_off" : "qa_premod_on"));
$("clear-live").addEventListener("click", () => action("live", { activity: null }));
$("reset-all").addEventListener("click", () => {
  if (confirm("Delete ALL votes and questions in this room?")) action("reset_all");
});

$("login").addEventListener("submit", async (e) => {
  e.preventDefault();
  token = $("token").value.trim();
  roomCode = $("room").value.trim().toUpperCase();
  sessionStorage.setItem("da_admin_token", token);
  sessionStorage.setItem("da_admin_room", roomCode);
  if (await load()) start();
});

function start() {
  if (conn) return;
  // The public socket tells us *that* something changed; admin details come over authenticated HTTP.
  conn = connect({
    roomCode,
    role: "admin",
    onState: () => { clearTimeout(refreshTimer); refreshTimer = setTimeout(load, 150); },
    onStatus: (st) => { $("conn").textContent = st; $("conn").className = `conn ${st}`; },
  });
}

if (token) load().then((ok) => ok && start());
