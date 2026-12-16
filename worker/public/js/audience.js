import { api, connect, fmt, h, pct, room } from "./common.js";

const roomCode = room();
const $ = (id) => document.getElementById(id);
let state = null;
let me = { votes: {}, upvoted: [], asked: [] };
const pending = new Map(); // activity key -> body, retried until the server accepts or refuses it
const cookieRetried = new Set(); // keys already retried once after a 428 (cookie issued)
let flushTimer = null;
let lastLiveKey = null;
let message = "";
let lastSig = "";

const STATUS_TEXT = { live: "live", polling: "reconnecting (polling)", offline: "offline: will retry" };

function setMessage(text) { message = text; const el = $("vote-msg"); if (el) el.textContent = text; }

async function flush() {
  clearTimeout(flushTimer);
  for (const [key, body] of pending) {
    try {
      await api("/api/vote", { method: "POST", body, roomCode });
      pending.delete(key);
      cookieRetried.delete(key);
      setMessage(body.choice !== undefined || body.value !== undefined ? "Vote saved. You can change it until voting closes." : "");
    } catch (e) {
      if (e.network) {
        setMessage("No connection: your vote will be sent when you are back online.");
        flushTimer = setTimeout(flush, 4000);
        return;
      }
      if (e.status === 428 && !cookieRetried.has(key)) {
        // first write without the participant cookie: the 428 response just issued it, so retry once
        cookieRetried.add(key);
        flushTimer = setTimeout(flush, 200);
        return;
      }
      pending.delete(key);
      cookieRetried.delete(key);
      setMessage(e.status === 409 ? "Voting is closed for this one." : `Could not save vote: ${e.error}`);
      refreshMe();
    }
  }
}

function vote(key, body) {
  me.votes[key] = body.choice ?? body.value; // optimistic
  pending.set(key, { activity: key, ...body });
  render();
  flush();
}

async function refreshMe() {
  try {
    const s = await api("/api/state", { roomCode });
    me = s.me || me;
    onState(s);
  } catch { /* the connection loop will catch up */ }
}

function onState(s) {
  state = s;
  if (s.me) me = s.me;
  for (const [k, b] of pending) me.votes[k] = b.choice ?? b.value;
  render();
}

// ---------- rendering ----------
function render() {
  if (!state) return;
  $("room-code").textContent = state.room || roomCode || "…";
  const banner = $("sample");
  banner.hidden = !state.sample;
  banner.textContent = state.sample ? `Sample content: ${state.notice || "illustrative placeholder, not real data."}` : "";
  const live = state.live;
  const phase = live ? `${live.key}|${live.status}|${live.revealed}` : null;
  if (phase !== lastLiveKey) { lastLiveKey = phase; message = ""; } // stale "vote saved" etc.
  const box = $("live");
  // Only rebuild the live card when something the participant sees changed, so typing a guess
  // is never interrupted by other people's votes arriving.
  const showCounts = live && (live.revealed || (live.kind === "poll" && live.status === "closed"));
  const sig = JSON.stringify(live && [live.key, live.status, live.revealed, me.votes[live.key], showCounts ? live.counts ?? live.median : null]);
  if (sig !== lastSig) {
    lastSig = sig;
    const active = document.activeElement && box.contains(document.activeElement) ? document.activeElement.id : null;
    box.replaceChildren(...renderLive(live));
    if (active && document.getElementById(active)) document.getElementById(active).focus();
  } else if (live && live.kind === "assay" && $("assay-range")) {
    $("assay-range").textContent = `Between ${fmt(live.min)} and ${fmt(live.max)}. ${live.total} guesses so far.`;
  }
  renderQa();
}

function renderLive(a) {
  if (!a) return [h("h2", { id: "live-title" }, "Hang tight"), h("p", {}, "The next activity will appear here. Meanwhile, ask a question below.")];
  const statusLine = h("p", { class: `pill ${a.status}` }, a.revealed ? "Answer revealed" : a.status === "open" ? "Voting open" : a.status === "closed" ? "Voting closed" : "Not open yet");
  const msg = h("p", { id: "vote-msg", class: "msg", role: "status" }, message);
  if (a.kind === "poll") return [h("h2", { id: "live-title" }, a.question), statusLine, renderPoll(a), msg];
  if (a.kind === "match") return [h("h2", { id: "live-title" }, "Match or not?"), statusLine, renderMatch(a), msg];
  return [h("h2", { id: "live-title" }, a.question), statusLine, renderAssay(a), msg];
}

function renderPoll(a) {
  const mine = me.votes[a.key];
  const showResults = a.revealed || a.status === "closed";
  return h("div", { class: "choices", role: "group", "aria-label": "Options" },
    a.options.map((opt, i) => {
      const selected = String(mine) === String(i);
      const btn = h("button", {
        type: "button", class: `choice${selected ? " selected" : ""}`, "aria-pressed": String(selected),
        disabled: a.status !== "open", id: `opt-${i}`, onclick: () => vote(a.key, { choice: i }),
      }, h("span", { class: "label" }, opt));
      if (showResults) {
        const p = pct(a.counts[i], a.total);
        btn.append(h("span", { class: "result" }, `${p}%`), h("span", { class: "fill", style: { width: `${p}%` }, "aria-hidden": "true" }));
      }
      return btn;
    }));
}

function record(side, label) {
  return h("figure", { class: "record" }, h("figcaption", {}, `${label} · ${side.source}`), h("p", { class: "mono" }, side.text));
}

function renderMatch(a) {
  const mine = me.votes[a.key];
  const wrap = h("div", {}, h("p", {}, "Are these two messy records the same real-world business?"),
    h("div", { class: "records" }, record(a.left, "A"), record(a.right, "B")));
  const choices = h("div", { class: "choices two", role: "group", "aria-label": "Your answer" },
    [["same", "Same"], ["different", "Different"]].map(([v, label]) => h("button", {
      type: "button", id: `m-${v}`, class: `choice${mine === v ? " selected" : ""}`, "aria-pressed": String(mine === v),
      disabled: a.status !== "open", onclick: () => vote(a.key, { choice: v }),
    }, label)));
  wrap.append(choices);
  if (a.revealed) {
    const right = mine === a.truth;
    wrap.append(h("div", { class: "reveal" },
      h("p", { class: "big" }, `Truth: ${a.truth === "same" ? "the same" : "different"}`),
      mine ? h("p", {}, right ? "You got it." : "Not this time.") : null,
      h("p", {}, `Room: ${pct(a.counts.same, a.total)}% said same (${a.total} votes).`),
      a.matcher_probability != null ? h("p", {}, `Matcher probability of a match: ${fmt(a.matcher_probability)}`) : null,
      a.explanation ? h("p", { class: "muted" }, a.explanation) : null));
  }
  return wrap;
}

function renderAssay(a) {
  const mine = me.votes[a.key];
  const form = h("form", { class: "assay", onsubmit: (e) => {
    e.preventDefault();
    const v = Number(String(input.value).replace(/[,\s]/g, ""));
    if (!Number.isFinite(v) || v < a.min || v > a.max) { setMessage(`Enter a number between ${fmt(a.min)} and ${fmt(a.max)}.`); return; }
    vote(a.key, { value: v });
  } });
  const input = h("input", { id: "assay-input", type: "text", inputmode: "decimal", autocomplete: "off", value: mine ?? "", disabled: a.status !== "open", "aria-describedby": "assay-range" });
  const slider = h("input", { id: "assay-slider", type: "range", min: a.min, max: a.max, step: "any", value: mine ?? (a.min + a.max) / 2, disabled: a.status !== "open", "aria-label": "Guess slider" });
  slider.addEventListener("input", () => { input.value = String(Math.round(Number(slider.value))); });
  input.addEventListener("input", () => { const v = Number(input.value.replace(/[,\s]/g, "")); if (Number.isFinite(v)) slider.value = String(v); });
  form.append(
    h("label", { for: "assay-input" }, `Your guess${a.unit ? ` (${a.unit})` : ""}`),
    h("div", { class: "row" }, input, h("button", { type: "submit", id: "assay-submit", disabled: a.status !== "open" }, mine != null ? "Update" : "Guess")),
    slider,
    h("p", { id: "assay-range", class: "muted" }, `Between ${fmt(a.min)} and ${fmt(a.max)}. ${a.total} guesses so far.`));
  if (mine != null) form.append(h("p", {}, `Your guess: ${fmt(Number(mine), a.unit)}`));
  if (a.revealed) {
    form.append(h("div", { class: "reveal" },
      h("p", { class: "big" }, `Official: ${fmt(a.official?.value, a.unit)}`),
      a.official?.source ? h("p", { class: "muted" }, "Source: ", a.official.url ? h("a", { href: a.official.url, rel: "noopener" }, a.official.source) : a.official.source) : null,
      h("p", {}, `Our pipeline: ${fmt(a.pipeline?.value, a.unit)}`),
      a.pipeline?.note ? h("p", { class: "muted" }, a.pipeline.note) : null,
      h("p", {}, `Crowd median: ${fmt(a.median, a.unit)} from ${a.total} guesses`)));
  }
  return form;
}

function renderQa() {
  const list = $("qa-list");
  const qs = state.qa.questions.filter((q) => !q.answered).slice(0, 30);
  $("qa-form").querySelector("button").disabled = !state.qa.open;
  if (!state.qa.open) $("qa-msg").textContent = "Questions are closed.";
  if (!qs.length) { list.replaceChildren(h("li", { class: "muted" }, "No questions yet.")); return; }
  list.replaceChildren(...qs.map((q) => {
    const up = me.upvoted.includes(q.id);
    return h("li", {},
      h("button", {
        type: "button", class: `upvote${up ? " selected" : ""}`, "aria-pressed": String(up),
        "aria-label": `${up ? "Remove upvote" : "Upvote"}: ${q.votes} votes`,
        onclick: () => upvote(q.id, !up),
      }, h("span", { "aria-hidden": "true" }, "▲"), h("span", {}, String(q.votes))),
      h("span", { class: "qtext" }, q.text),
      me.asked.includes(q.id) ? h("span", { class: "tag" }, "yours") : null);
  }));
}

async function upvote(id, up) {
  try {
    const send = () => api(up ? "/api/qa/upvote" : "/api/qa/unvote", { method: "POST", body: { id }, roomCode });
    const r = await send().catch((err) => { if (err.status === 428) return send(); throw err; });
    me.upvoted = up ? [...new Set([...me.upvoted, id])] : me.upvoted.filter((x) => x !== id);
    const q = state.qa.questions.find((x) => x.id === id);
    if (q) q.votes = r.votes;
    renderQa();
  } catch (e) {
    $("qa-msg").textContent = e.network ? "No connection, try again in a moment." : e.error;
  }
}

$("qa-text").addEventListener("input", (e) => { $("qa-count").textContent = `${e.target.value.length} / 280`; });
$("qa-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("qa-text").value.trim();
  if (text.length < 3) { $("qa-msg").textContent = "A bit longer, please."; return; }
  try {
    let r;
    try {
      r = await api("/api/qa", { method: "POST", body: { text }, roomCode });
    } catch (err) {
      if (err.status !== 428) throw err;
      r = await api("/api/qa", { method: "POST", body: { text }, roomCode }); // cookie issued by the 428: retry once
    }
    me.asked = [...me.asked, r.id];
    $("qa-text").value = "";
    $("qa-count").textContent = "0 / 280";
    $("qa-msg").textContent = r.pending ? "Thanks: your question will appear once the presenter approves it." : "Thanks, question sent.";
  } catch (err) {
    $("qa-msg").textContent = err.network ? "No connection: your question was not sent. Try again." : err.error;
  }
});

connect({
  roomCode,
  role: "audience",
  onState: (s) => { if (s.me === undefined) s.me = null; onState(s); },
  onStatus: (s) => {
    const el = $("conn");
    el.textContent = STATUS_TEXT[s] || s;
    el.className = `conn ${s}`;
    if (s === "live" && pending.size) flush();
  },
});
