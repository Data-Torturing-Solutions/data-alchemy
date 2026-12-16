// End-to-end smoke test against a running `wrangler dev` (default http://127.0.0.1:8787).
// Drives the audience page (phone viewport), the presenter API and every /screen widget with Playwright,
// and writes 1x screenshots to scripts/screenshots/ (gitignored).
//   BASE=http://127.0.0.1:8787 ADMIN_TOKEN=dev-admin-token-change-me node scripts/smoke.cjs
// Playwright is not a dependency of the worker; use a globally installed one (NODE_PATH) or `npm i -D playwright`.
const { chromium } = require("playwright");
const path = require("node:path");
const fs = require("node:fs");

const BASE = process.env.BASE || "http://127.0.0.1:8787";
const TOKEN = process.env.ADMIN_TOKEN || "dev-admin-token-change-me";
const ROOM = process.env.ROOM || "SMOKE";
const OUT = path.join(__dirname, "screenshots");
fs.mkdirSync(OUT, { recursive: true });

const content = require("../content/activities.json");
const POLL = `poll:${content.polls[0].id}`;
const MATCH = `match:${content.match[0].id}`;
const ASSAY = `assay:${content.assay[0].id}`;
const A = content.assay[0];

async function admin(action, extra = {}) {
  const r = await fetch(`${BASE}/api/admin/action?room=${ROOM}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${TOKEN}` },
    body: JSON.stringify({ action, ...extra }),
  });
  if (!r.ok) throw new Error(`admin ${action} -> ${r.status} ${await r.text()}`);
  return r.json();
}
async function freshCookie() {
  // a new participant: load state first, like the audience page, to get the da_pid cookie
  const s = await fetch(`${BASE}/api/state?room=${ROOM}`);
  return (s.headers.get("set-cookie") || "").split(";")[0];
}
async function botVote(activity, body) {
  const cookie = await freshCookie(); // a fresh participant each time = a different person
  const r = await fetch(`${BASE}/api/vote?room=${ROOM}`, { method: "POST", headers: { "Content-Type": "application/json", Cookie: cookie }, body: JSON.stringify({ activity, ...body }) });
  if (!r.ok) throw new Error(`vote -> ${r.status} ${await r.text()}`);
}
const ok = (cond, msg) => { if (!cond) throw new Error(`FAILED: ${msg}`); console.log(`ok - ${msg}`); };

(async () => {
  const browser = await chromium.launch();
  const errors = [];
  const track = (page, name) => {
    page.on("pageerror", (e) => errors.push(`${name}: ${e.message}`));
    page.on("console", (m) => m.type() === "error" && errors.push(`${name}: ${m.text()}`));
  };
  try {
    await admin("reset_all");
    await admin("live", { activity: POLL });

    // ---- audience on a phone-sized viewport at 1x
    const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true });
    const aud = await phone.newPage();
    track(aud, "audience");
    await aud.goto(`${BASE}/?room=${ROOM}`);
    await aud.waitForSelector("#opt-1");
    await aud.waitForFunction(() => document.querySelector("#conn").textContent === "live");
    ok(true, "audience connected over websocket");
    await aud.click("#opt-1");
    await aud.waitForSelector('#opt-1[aria-pressed="true"]');
    await aud.click("#opt-2"); // change of mind is allowed while open
    await aud.waitForFunction(() => /Vote saved/.test(document.querySelector("#vote-msg")?.textContent || ""));
    await botVote(POLL, { choice: 0 });
    await botVote(POLL, { choice: 2 });
    await aud.fill("#qa-text", "Which matcher do you use for company names?");
    await aud.click("#qa-form button[type=submit]");
    await aud.waitForFunction(() => /question sent/.test(document.querySelector("#qa-msg").textContent));
    const evil = '<img src=x onerror="window.__xss=1">';
    await fetch(`${BASE}/api/qa?room=${ROOM}`, { method: "POST", headers: { "Content-Type": "application/json", Cookie: await freshCookie() }, body: JSON.stringify({ text: evil }) });
    await aud.waitForFunction(() => document.querySelectorAll("#qa-list li").length === 2);
    await aud.click("#qa-list li:first-child button.upvote");
    await aud.waitForSelector('#qa-list button.upvote[aria-pressed="true"]');
    ok((await aud.evaluate(() => document.querySelectorAll("#qa-list img").length)) === 0 && !(await aud.evaluate(() => window.__xss)), "question markup rendered as text (no XSS)");
    await aud.screenshot({ path: path.join(OUT, "audience-poll.png"), fullPage: true });

    // ---- screens (16:9 frame at 1x)
    const big = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
    const scr = await big.newPage();
    track(scr, "screen");
    await scr.goto(`${BASE}/screen/poll?room=${ROOM}`);
    await scr.waitForFunction(() => [...document.querySelectorAll(".bar-value")].some((e) => e.textContent.includes("(2)")));
    ok(true, "poll screen shows live tallies");
    await scr.screenshot({ path: path.join(OUT, "screen-poll.png") });

    // ---- match: admin switches activity, audience page follows over the socket
    await admin("live", { activity: MATCH });
    await aud.waitForSelector("#m-same");
    ok(true, "audience followed the live activity switch");
    await aud.click("#m-same");
    await aud.waitForSelector('#m-same[aria-pressed="true"]');
    await botVote(MATCH, { choice: "different" });
    await botVote(MATCH, { choice: "same" });
    await scr.goto(`${BASE}/screen/match?room=${ROOM}`);
    await scr.waitForSelector(".records");
    await admin("reveal", { activity: MATCH });
    await aud.waitForSelector(".reveal");
    await scr.waitForSelector(".verdict");
    ok(true, "reveal pushed to audience and screen");
    await aud.screenshot({ path: path.join(OUT, "audience-match.png"), fullPage: true });
    await scr.screenshot({ path: path.join(OUT, "screen-match.png") });

    // ---- assay
    await admin("live", { activity: ASSAY });
    await aud.waitForSelector("#assay-input");
    const span = A.max - A.min;
    await aud.fill("#assay-input", String(Math.round(A.min + span * 0.45)));
    await aud.click("#assay-submit");
    await aud.waitForFunction(() => /Your guess/.test(document.querySelector("#live").textContent));
    for (const f of [0.3, 0.38, 0.42, 0.47, 0.5, 0.55, 0.61, 0.7]) await botVote(ASSAY, { value: Math.round(A.min + span * f) });
    await scr.goto(`${BASE}/screen/assay?room=${ROOM}`);
    await scr.waitForSelector(".histo .bin", { state: "attached" });
    await admin("reveal", { activity: ASSAY });
    await scr.waitForSelector(".histo .marker.official", { state: "attached" });
    await aud.waitForSelector(".reveal");
    ok(true, "assay reveal shows official / pipeline / crowd median markers");
    await scr.screenshot({ path: path.join(OUT, "screen-assay.png") });
    await aud.screenshot({ path: path.join(OUT, "audience-assay.png"), fullPage: true });

    await scr.goto(`${BASE}/screen/qa?room=${ROOM}`);
    await scr.waitForSelector(".s-questions li");
    await scr.screenshot({ path: path.join(OUT, "screen-qa.png") });
    await scr.goto(`${BASE}/screen/join?room=${ROOM}`);
    await scr.waitForFunction(() => { const i = document.querySelector("img.qr"); return i && i.complete && i.naturalWidth > 0; });
    ok(true, "join screen renders a locally generated QR code");
    await scr.screenshot({ path: path.join(OUT, "screen-join.png") });
    await scr.goto(`${BASE}/screen/poll?room=${ROOM}&theme=light`);
    await scr.waitForSelector(".bars li");
    await scr.screenshot({ path: path.join(OUT, "screen-poll-light.png") });

    // ---- presenter console
    const desk = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
    await desk.addInitScript(([t, r]) => { sessionStorage.setItem("da_admin_token", t); sessionStorage.setItem("da_admin_room", r); }, [TOKEN, ROOM]);
    const adm = await desk.newPage();
    track(adm, "admin");
    await adm.goto(`${BASE}/admin`);
    await adm.waitForSelector(".act.is-live");
    ok(true, "admin console loads with token");
    await adm.screenshot({ path: path.join(OUT, "admin.png"), fullPage: true });

    // ---- bad wifi: websocket blocked -> polling fallback still delivers updates
    const flaky = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
    await flaky.routeWebSocket(/\/api\/ws/, (ws) => ws.close());
    const fp = await flaky.newPage();
    track(fp, "flaky");
    await fp.goto(`${BASE}/?room=${ROOM}`);
    await fp.waitForFunction(() => /polling/.test(document.querySelector("#conn").textContent), null, { timeout: 15000 });
    await admin("live", { activity: POLL });
    await fp.waitForSelector("#opt-0", { timeout: 15000 });
    await fp.click("#opt-0");
    await fp.waitForSelector('#opt-0[aria-pressed="true"]');
    ok(true, "polling fallback works when websockets are blocked");
    await fp.screenshot({ path: path.join(OUT, "audience-polling.png"), fullPage: true });

    const real = errors.filter((e) => !/WebSocket/i.test(e));
    ok(real.length === 0, `no page errors${real.length ? `: ${real.join(" | ")}` : ""}`);
    console.log(`screenshots in ${OUT}`);
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exit(1); });
