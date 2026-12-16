// Shared browser code: DOM helper (text only, never innerHTML), API calls, and a live connection
// that survives bad conference wifi: WebSocket with backoff + jitter, HTTP polling as fallback.

/** h("div", {class: "x", onclick: fn}, "text", child) -- children are text nodes or elements. */
export function h(tag, attrs = {}, ...children) {
  const svg = ["svg", "rect", "line", "text", "g", "title", "path"].includes(tag);
  const el = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function room() {
  const r = new URLSearchParams(location.search).get("room");
  return r && /^[A-Za-z0-9-]{3,24}$/.test(r) ? r.toUpperCase() : "";
}

export function apiUrl(path, roomCode) {
  const q = roomCode ? `${path.includes("?") ? "&" : "?"}room=${encodeURIComponent(roomCode)}` : "";
  return path + q;
}

/** fetch JSON with a timeout; throws {status, error} on HTTP errors and {network: true} on network failure. */
export async function api(path, { method = "GET", body, token, roomCode, timeout = 8000 } = {}) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeout);
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  let res;
  try {
    res = await fetch(apiUrl(path, roomCode), {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "same-origin", cache: "no-store", signal: ctl.signal,
    });
  } catch (e) {
    throw { network: true, error: "network unavailable" };
  } finally {
    clearTimeout(t);
  }
  let data = null;
  try { data = await res.json(); } catch { /* not json */ }
  if (!res.ok) throw { status: res.status, error: (data && data.error) || res.statusText };
  return data;
}

/**
 * Keep `onState` fed with the latest room state.
 * status: "live" (websocket), "polling" (fallback), "offline".
 */
export function connect({ roomCode, role = "audience", onState, onStatus = () => {} }) {
  let ws = null;
  let attempts = 0;
  let pollTimer = null;
  let pingTimer = null;
  let retryTimer = null;
  let lastRev = -1;
  let lastSeen = 0;
  let pollDelay = 4000;
  let status = "";
  const setStatus = (s) => { if (s !== status) { status = s; onStatus(s); } };

  const accept = (state) => {
    if (!state || typeof state.rev !== "number") return;
    // the audience count changes without a rev bump, so accept equal revs
    if (state.rev < lastRev) return;
    lastRev = state.rev;
    onState(state);
  };

  async function pollOnce() {
    try {
      const s = await api("/api/state", { roomCode, timeout: 6000 });
      accept(s);
      pollDelay = 4000;
      if (!ws || ws.readyState !== WebSocket.OPEN) setStatus("polling");
    } catch (e) {
      pollDelay = Math.min(pollDelay * 1.6, 20000);
      if (!ws || ws.readyState !== WebSocket.OPEN) setStatus("offline");
    }
  }
  function startPolling() {
    if (pollTimer) return;
    const loop = async () => {
      await pollOnce();
      if (pollTimer) pollTimer = setTimeout(loop, pollDelay + Math.random() * 500);
    };
    pollTimer = setTimeout(loop, 0);
  }
  function stopPolling() { clearTimeout(pollTimer); pollTimer = null; }

  function openSocket() {
    clearTimeout(retryTimer);
    if (!("WebSocket" in window)) { startPolling(); return; }
    const proto = location.protocol === "https:" ? "wss" : "ws";
    try {
      ws = new WebSocket(`${proto}://${location.host}${apiUrl(`/api/ws?role=${role}`, roomCode)}`);
    } catch { scheduleReconnect(); return; }
    const sock = ws;
    sock.onopen = () => {
      attempts = 0;
      lastSeen = Date.now();
      stopPolling();
      setStatus("live");
      clearInterval(pingTimer);
      pingTimer = setInterval(() => {
        if (sock.readyState !== WebSocket.OPEN) return;
        if (Date.now() - lastSeen > 60000) { sock.close(); return; } // silently dead connection
        sock.send("ping");
      }, 20000);
    };
    sock.onmessage = (e) => {
      lastSeen = Date.now();
      if (e.data === "pong") return;
      try {
        const m = JSON.parse(e.data);
        if (m.type === "state") accept(m.state);
      } catch { /* ignore */ }
    };
    sock.onclose = () => {
      if (ws !== sock) return;
      clearInterval(pingTimer);
      ws = null;
      startPolling();
      scheduleReconnect();
    };
    sock.onerror = () => { try { sock.close(); } catch { /* ignore */ } };
  }
  function scheduleReconnect() {
    attempts++;
    const delay = Math.min(30000, 1000 * 2 ** Math.min(attempts, 5)) * (0.5 + Math.random());
    retryTimer = setTimeout(openSocket, delay);
  }

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "visible") return;
    if (!ws || ws.readyState > 1) { attempts = 0; openSocket(); }
    pollOnce();
  });
  window.addEventListener("online", () => { attempts = 0; if (!ws) openSocket(); pollOnce(); });

  pollOnce(); // fast first paint, even before the socket is up
  openSocket();
  return { refresh: pollOnce, status: () => status };
}

export function pct(n, total) { return total ? Math.round((100 * n) / total) : 0; }

export function fmt(n, unit = "") {
  if (n == null || !Number.isFinite(n)) return "n/a";
  const s = Math.abs(n) >= 100 ? Math.round(n).toLocaleString("en-GB") : (Math.round(n * 100) / 100).toLocaleString("en-GB");
  return unit ? `${s} ${unit}` : s;
}

export const OGL = "Contains public sector information licensed under the Open Government Licence v3.0.";
export const OGL_URL = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/";
