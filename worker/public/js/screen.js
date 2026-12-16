// Big-screen widgets for iframes in the deck: /screen/<poll|match|assay|qa|join>?room=CODE&theme=dark|light|transparent[&brand=0]
import { api, apiUrl, connect, fmt, h, OGL, pct, room } from "./common.js";

const widget = location.pathname.split("/")[2] || "join";
const params = new URLSearchParams(location.search);
const roomCode = room();
const theme = ["light", "dark", "transparent"].includes(params.get("theme")) ? params.get("theme") : "dark";
document.body.classList.add(`theme-${theme}`, `w-${widget}`);
// also on <html>: the root element's color-scheme decides whether the iframe canvas can be transparent
document.documentElement.classList.add(`theme-${theme}`);
const root = document.getElementById("screen");
// small Assize mark in the corner; &brand=0 hides it (e.g. on a slide whose footer already carries the logo)
if (params.get("brand") !== "0") {
  if (theme === "light") document.getElementById("s-brand-logo").src = "/img/assize-logo.svg";
  document.getElementById("s-brand").hidden = false;
}
let joinUrl = "";
let lastState = null;

const sampleTag = (s) => (s.sample ? h("p", { class: "sample-tag" }, "SAMPLE CONTENT: not real data") : null);
const empty = (text) => [h("p", { class: "empty" }, text)];

function header(title, a) {
  const status = a ? (a.revealed ? "revealed" : a.status === "open" ? "voting open" : a.status === "closed" ? "voting closed" : "not open") : "";
  return h("header", { class: "s-head" }, h("h1", {}, title), a ? h("span", { class: `pill ${a.status}` }, `${status} · ${a.total} ${a.total === 1 ? "vote" : "votes"}`) : null);
}

function poll(s) {
  const a = s.latest.poll;
  if (!a) return empty("No poll in the content file.");
  const max = Math.max(1, ...a.counts);
  return [header(a.question, a), h("ol", { class: "bars" }, a.options.map((opt, i) => h("li", {},
    h("span", { class: "bar-label" }, opt),
    h("span", { class: "bar-track" }, h("span", { class: "bar-fill", style: { width: `${(100 * a.counts[i]) / max}%` } })),
    h("span", { class: "bar-value" }, `${pct(a.counts[i], a.total)}% (${a.counts[i]})`)))), sampleTag(s)];
}

function match(s) {
  const a = s.latest.match;
  if (!a) return empty("No match pairs in the content file.");
  const crowdSame = a.total ? a.counts.same / a.total : 0;
  const rows = [
    h("li", {}, h("span", { class: "bar-label" }, "Room says same"),
      h("span", { class: "bar-track" }, h("span", { class: "bar-fill", style: { width: `${100 * crowdSame}%` } })),
      h("span", { class: "bar-value" }, `${pct(a.counts.same, a.total)}% (${a.counts.same}/${a.total})`)),
  ];
  if (a.revealed && a.matcher_probability != null) {
    rows.push(h("li", {}, h("span", { class: "bar-label" }, "Matcher probability"),
      h("span", { class: "bar-track" }, h("span", { class: "bar-fill alt", style: { width: `${100 * a.matcher_probability}%` } })),
      h("span", { class: "bar-value" }, fmt(a.matcher_probability))));
  }
  return [
    header("Match or not?", a),
    h("div", { class: "records" },
      h("figure", { class: "record" }, h("figcaption", {}, `A · ${a.left.source}`), h("p", { class: "mono" }, a.left.text)),
      h("figure", { class: "record" }, h("figcaption", {}, `B · ${a.right.source}`), h("p", { class: "mono" }, a.right.text))),
    h("ol", { class: "bars" }, rows),
    a.revealed ? h("div", { class: `verdict ${a.truth}` }, h("strong", {}, a.truth === "same" ? "Truth: same entity" : "Truth: different entities"),
      a.explanation ? h("span", {}, ` ${a.explanation}`) : null) : null,
    sampleTag(s),
  ];
}

function assay(s) {
  const a = s.latest.assay;
  if (!a) return empty("No assay question in the content file.");
  const W = 1000, H = 380, top = 90, base = H - 40;
  const max = Math.max(1, ...a.bins);
  const bw = W / a.bins.length;
  const x = (v) => ((Math.min(a.max, Math.max(a.min, v)) - a.min) / (a.max - a.min)) * W;
  const svg = h("svg", { viewBox: `0 0 ${W} ${H}`, class: "histo", role: "img", "aria-label": `Distribution of ${a.total} guesses` });
  a.bins.forEach((n, i) => {
    const bh = ((base - top) * n) / max;
    svg.append(h("rect", { x: i * bw + 2, y: base - bh, width: bw - 4, height: bh, class: "bin" }, h("title", {}, `${n} guesses`)));
  });
  svg.append(h("line", { x1: 0, x2: W, y1: base, y2: base, class: "axis" }),
    h("text", { x: 0, y: H - 10, class: "tick" }, fmt(a.min)),
    h("text", { x: W, y: H - 10, class: "tick", "text-anchor": "end" }, fmt(a.max)));
  const markers = [];
  if (a.revealed) {
    if (a.median != null) markers.push(["median", a.median, "Crowd median"]);
    if (a.pipeline?.value != null) markers.push(["pipeline", a.pipeline.value, "Pipeline"]);
    if (a.official?.value != null) markers.push(["official", a.official.value, "Official"]);
  }
  // Stack labels so no marker line crosses another marker's label: labels point away from the
  // crowded side, and markers are ordered so later (lower) labels never reach back over earlier lines.
  const right = markers.length && markers.reduce((t, m) => t + x(m[1]), 0) / markers.length > W * 0.6;
  markers.sort((p, q) => (right ? q[1] - p[1] : p[1] - q[1]));
  markers.forEach(([cls, v, label], i) => {
    const xx = x(v);
    const y = 22 + i * 24;
    svg.append(h("line", { x1: xx, x2: xx, y1: y - 16, y2: base, class: `marker ${cls}` }),
      h("text", { x: right ? xx - 10 : xx + 10, y, class: `mlabel ${cls}`, "text-anchor": right ? "end" : "start" }, `${label}: ${fmt(v)}`));
  });
  return [
    header(a.question, a),
    svg,
    a.revealed ? h("p", { class: "cite" }, `Official: ${fmt(a.official?.value, a.unit)} (${a.official?.source || "source n/a"}) · Pipeline: ${fmt(a.pipeline?.value, a.unit)}${a.pipeline?.note ? ` (${a.pipeline.note})` : ""} · Crowd median: ${fmt(a.median, a.unit)}`) : h("p", { class: "cite" }, `Unit: ${a.unit || "n/a"}. Guess on your phone.`),
    a.revealed ? h("p", { class: "cite" }, OGL) : null,
    sampleTag(s),
  ];
}

function qa(s) {
  const n = Math.max(1, Math.min(10, Number(params.get("n")) || 5));
  const qs = s.qa.questions.filter((q) => !q.answered).slice(0, n);
  return [
    header("Top questions", null),
    qs.length ? h("ol", { class: "s-questions" }, qs.map((q) => h("li", {}, h("span", { class: "votes" }, `▲ ${q.votes}`), h("span", {}, q.text))))
      : h("p", { class: "empty" }, s.qa.open ? "No questions yet. Ask on your phone." : "Questions are closed."),
  ];
}

/** "devdottalk.assizedata.co.uk/privacy": same host as the join URL, scheme dropped. */
function privacyUrl() {
  let origin = location.origin;
  try { origin = new URL(joinUrl).origin; } catch { /* keep the page's own origin */ }
  return `${origin.replace(/^https?:\/\//, "")}/privacy`;
}

function join(s) {
  const code = s.room || roomCode;
  return [h("div", { class: "join" },
    h("img", { class: "qr", src: apiUrl(`/api/qr.svg?fg=%2312203c&bg=%23ffffff`, roomCode), alt: `QR code linking to ${joinUrl}`, width: 320, height: 320 }),
    h("div", {},
      h("p", { class: "join-kicker" }, "Join in on your phone"),
      // host and "/?room=" on separate unbreakable chunks, so a long host never splits mid-word
      h("p", { class: "join-url" }, ...joinUrl.replace(/^https?:\/\//, "").split(/(?=\/)/).map((part, i) => h("span", { class: i ? "join-path" : "join-host" }, part))),
      h("p", { class: "join-code" }, "Room ", h("strong", {}, code)),
      h("p", { class: "join-count" }, `${s.audience} connected`),
      h("p", { class: "join-privacy" }, `Privacy: ${privacyUrl()}`)))];
}

const WIDGETS = { poll, match, assay, qa, join };

function render(s) {
  lastState = s;
  root.replaceChildren(...(WIDGETS[widget] || join)(s).filter(Boolean));
}

if (widget === "join") {
  try { joinUrl = (await api("/api/join", { roomCode })).url; } catch { joinUrl = `${location.origin}/`; }
}
connect({
  roomCode,
  role: "screen",
  onState: render,
  onStatus: (st) => {
    document.getElementById("screen-status").textContent = st === "live" ? "" : st;
    if (lastState && widget === "join") render(lastState);
  },
});
