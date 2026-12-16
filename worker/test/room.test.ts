import { env, runDurableObjectAlarm, runInDurableObject, SELF } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { buildCatalogue, catalogue } from "../src/content";
import { cookieMaxAge, roomAllowed } from "../src/index";
import { cleanText, IP_WINDOW_MS, IP_WRITES_PER_MINUTE, median, QA_MAX, QA_PER_MINUTE, Room, ROOM_MAX_DAYS } from "../src/room";
import wranglerConfig from "../wrangler.jsonc?raw";
import { Admin, content, firstKey, maybeKey, newRoom, ORIGIN, Participant, TOKEN } from "./helpers";

const POLL = firstKey("poll");
// the exported talk content has no match pairs any more: match-only tests run when content has them
const MATCH = maybeKey("match");
const ASSAY = firstKey("assay");

describe("admin auth", () => {
  it("rejects missing, wrong and spoofed credentials and accepts the right token", async () => {
    const room = newRoom();
    const anon = new Participant(room);
    expect((await anon.req("/api/admin/state")).status).toBe(401);
    expect((await anon.req("/api/admin/state", { headers: { "x-admin": "1" } })).status).toBe(401);
    expect((await new Admin(room, "wrong").adminState()).status).toBe(401);
    expect((await new Admin(room, "wrong").action("live", { activity: POLL })).status).toBe(401);
    const admin = new Admin(room);
    const ok = await admin.adminState();
    expect(ok.status).toBe(200);
    expect(ok.data.activities.length).toBeGreaterThan(0);
    expect(ok.data.activities.every((a: any) => a.slide === null || Number.isInteger(a.slide))).toBe(true);
  });

  it("locks a network out after 5 wrong tokens, even for the right one; other networks are unaffected", async () => {
    const room = newRoom();
    const from = (ip: string, token: string) =>
      new Admin(room, token).req("/api/admin/state", { headers: { Authorization: `Bearer ${token}`, "CF-Connecting-IP": ip } });
    const ip = `198.51.100.${Math.floor(Math.random() * 250) + 1}`;
    for (let i = 0; i < 5; i++) expect((await from(ip, `00000${i}`)).status).toBe(401);
    const locked = await from(ip, TOKEN);
    expect(locked.status).toBe(429);
    expect(Number(locked.headers.get("Retry-After"))).toBeGreaterThan(800);
    expect((await from("203.0.113.7", TOKEN)).status).toBe(200);
    // a request with no token at all is not a guess and is not counted
    for (let i = 0; i < 6; i++) {
      expect((await new Participant(room).req("/api/admin/state", { headers: { "CF-Connecting-IP": "203.0.113.8" } })).status).toBe(401);
    }
    expect((await from("203.0.113.8", TOKEN)).status).toBe(200);
  });

  it("audience cannot reach admin actions by posting to the DO paths", async () => {
    const p = new Participant(newRoom());
    const r = await p.req("/api/admin/action", { body: { action: "reset_all" } });
    expect(r.status).toBe(401);
  });
});

describe("voting rules", () => {
  it("one vote per participant per activity, changeable until close", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    const alice = new Participant(room);
    const bob = new Participant(room);

    expect((await alice.vote(POLL, 0)).status).toBe(409); // not open yet
    expect((await admin.action("live", { activity: POLL })).status).toBe(200); // going live opens it

    expect((await alice.vote(POLL, 0)).status).toBe(200);
    expect(alice.cookie).toMatch(/^da_pid=[a-f0-9]{32}$/);
    const changed = await alice.vote(POLL, 1);
    expect(changed.data.changed).toBe(true);
    expect((await bob.vote(POLL, 1)).status).toBe(200);
    expect((await bob.vote(POLL, 99)).status).toBe(400);
    expect((await bob.vote(POLL, "x")).status).toBe(400);

    let s = (await alice.state()).data;
    expect(s.live.key).toBe(POLL);
    expect(s.live.total).toBe(2);
    expect(s.live.counts[0]).toBe(0);
    expect(s.live.counts[1]).toBe(2);
    expect(s.me.votes[POLL]).toBe("1");

    await admin.action("close", { activity: POLL });
    expect((await alice.vote(POLL, 0)).status).toBe(409);
    s = (await alice.state()).data;
    expect(s.live.status).toBe("closed");
    expect(s.live.counts[1]).toBe(2);

    await admin.action("open", { activity: POLL });
    expect((await alice.vote(POLL, 0)).status).toBe(200);
  });

  it("validates match and assay inputs", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    const p = new Participant(room);
    await admin.action("open", { activity: ASSAY });
    if (MATCH) {
      await admin.action("open", { activity: MATCH });
      expect((await p.vote(MATCH, "maybe")).status).toBe(400);
      expect((await p.vote(MATCH, "same")).status).toBe(200);
    }
    const a = content(ASSAY);
    expect((await p.vote(ASSAY, a.max + 1)).status).toBe(400);
    expect((await p.vote(ASSAY, a.min - 1)).status).toBe(400);
    expect((await p.req("/api/vote", { body: { activity: ASSAY, value: "NaN" } })).status).toBe(400);
    expect((await p.vote(ASSAY, a.min)).status).toBe(200);
    expect((await p.vote("poll:does-not-exist", 0)).status).toBe(404);
  });

  it("refuses cross-origin and non-JSON writes", async () => {
    const p = new Participant(newRoom());
    expect((await p.req("/api/vote", { body: { activity: POLL, choice: 0 }, headers: { Origin: "https://evil.example" } })).status).toBe(403);
    expect((await p.req("/api/vote", { body: "activity=x", headers: { "Content-Type": "application/x-www-form-urlencoded" } })).status).toBe(415);
    expect((await p.req("/api/qa", { body: { text: "x".repeat(5000) } })).status).toBe(413);
  });

  it("rejects bad room codes", async () => {
    const res = await SELF.fetch(`${ORIGIN}/api/state?room=${encodeURIComponent("<script>")}`);
    expect(res.status).toBe(400);
  });
});

describe("abuse resistance", () => {
  it("a write without an issued cookie is refused (428) and never counted", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    await admin.action("live", { activity: POLL });
    for (let i = 0; i < 5; i++) {
      const r = await new Participant(room).req("/api/vote", { body: { activity: POLL, choice: 0 }, noCookieFetch: true });
      expect(r.status).toBe(428);
      expect(r.headers.get("Set-Cookie")).toMatch(/^da_pid=[a-f0-9]{32};/);
    }
    const q = await new Participant(room).req("/api/qa", { body: { text: "cookieless spam" }, noCookieFetch: true });
    expect(q.status).toBe(428);
    let s = (await admin.state()).data;
    expect(s.live.total).toBe(0);
    expect(s.qa.questions).toHaveLength(0);
    // a browser that accepted the cookie from the 428 succeeds on its retry
    const p = new Participant(room);
    expect((await p.req("/api/vote", { body: { activity: POLL, choice: 0 }, noCookieFetch: true })).status).toBe(428);
    expect((await p.vote(POLL, 0)).status).toBe(200);
    s = (await admin.state()).data;
    expect(s.live.total).toBe(1);
  });

  it("limits writes per client network in a room", async () => {
    const stub = env.ROOMS.get(env.ROOMS.idFromName(newRoom()));
    const res = await runInDurableObject(stub, (i: Room) => {
      const r = i as any;
      let ok = 0;
      for (let k = 0; k < IP_WRITES_PER_MINUTE + 5; k++) if (r.ipAllowed("net-a")) ok++;
      return { ok, other: r.ipAllowed("net-b") };
    });
    expect(res.ok).toBe(IP_WRITES_PER_MINUTE);
    expect(res.other).toBe(true);
  });

  it("pre-moderation keeps new questions hidden until approved", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    const p = new Participant(room);
    await admin.action("qa_premod_on");
    const q = await p.req("/api/qa", { body: { text: "is this moderated?" } });
    expect(q.status).toBe(201);
    expect(q.data.pending).toBe(true);
    let s = (await p.state()).data;
    expect(s.qa.premod).toBe(true);
    expect(s.qa.questions).toHaveLength(0);
    expect((await admin.adminState()).data.allQuestions[0].hidden).toBe(true);
    await admin.action("unhide", { question: q.data.id });
    s = (await p.state()).data;
    expect(s.qa.questions[0].text).toBe("is this moderated?");
    await admin.action("qa_premod_off");
    expect((await p.req("/api/qa", { body: { text: "straight through" } })).data.pending).toBe(false);
  });

  it("reading a room never creates storage; only a write does", async () => {
    const room = newRoom();
    await new Participant(room).state();
    const stub = env.ROOMS.get(env.ROOMS.idFromName(room));
    const tables = () => runInDurableObject(stub, (_i: Room, state) =>
      state.storage.sql.exec<{ n: number }>("SELECT COUNT(*) AS n FROM sqlite_master").one().n);
    expect(await tables()).toBe(0);
    expect(await runInDurableObject(stub, (_i: Room, state) => state.storage.getAlarm())).toBeNull();
    await new Participant(room).req("/api/qa", { body: { text: "now it exists" } });
    expect(await tables()).toBeGreaterThan(0);
    expect(await runInDurableObject(stub, (_i: Room, state) => state.storage.getAlarm())).not.toBeNull();
  });

  it("optional room allow-list", () => {
    const base = { DEFAULT_ROOM: "GOLD" } as unknown as Env;
    expect(roomAllowed("ANY-ROOM", { ...base, ROOM_CODES: "" } as Env)).toBe(true);
    expect(roomAllowed("GOLD", { ...base, ROOM_CODES: "REHEARSAL" } as Env)).toBe(true);
    expect(roomAllowed("REHEARSAL", { ...base, ROOM_CODES: "rehearsal, other" } as Env)).toBe(true);
    expect(roomAllowed("JUNK1", { ...base, ROOM_CODES: "REHEARSAL" } as Env)).toBe(false);
  });
});

describe("screens before anything goes live", () => {
  it("show the activity the deck puts on a slide, not a spare listed first", async () => {
    const onSlide = (kind: string) => [...catalogue.activities.values()]
      .filter((a) => a.kind === kind && a.slide != null).sort((x, y) => x.slide! - y.slide!)[0]?.key;
    const s = (await new Participant(newRoom()).state()).data;
    for (const kind of ["poll", "assay"]) {
      const want = onSlide(kind);
      if (want) expect(s.latest[kind].key).toBe(want);
    }
  });
});

describe("reveal flow", () => {
  it.skipIf(!MATCH)("hides the truth until reveal, then shows truth + matcher probability and closes voting", async () => {
    const MATCH_KEY = MATCH!;
    const room = newRoom();
    const admin = new Admin(room);
    const p = new Participant(room);
    await admin.action("live", { activity: MATCH_KEY });
    await p.vote(MATCH_KEY, "different");
    let s = (await p.state()).data;
    expect(s.live.truth).toBeUndefined();
    expect(s.live.matcher_probability).toBeUndefined();
    expect(s.latest.match.truth).toBeUndefined();
    // admin always sees the answer
    const as = (await admin.adminState()).data;
    expect(as.activities.find((a: any) => a.key === MATCH_KEY).truth).toBe(content(MATCH_KEY).truth);

    await admin.action("reveal", { activity: MATCH_KEY });
    s = (await p.state()).data;
    expect(s.live.revealed).toBe(true);
    expect(s.live.status).toBe("closed");
    expect(s.live.truth).toBe(content(MATCH_KEY).truth);
    expect(s.live.matcher_probability).toBe(content(MATCH_KEY).matcher_probability);
    expect(s.live.counts.different).toBe(1);
    expect((await p.vote(MATCH_KEY, "same")).status).toBe(409);

    await admin.action("reset", { activity: MATCH_KEY });
    s = (await p.state()).data;
    expect(s.live.total).toBe(0);
    expect(s.live.revealed).toBe(false);
    expect(s.live.status).toBe("idle");
  });

  it("assay reveal shows official, pipeline and crowd median", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    const a = content(ASSAY);
    await admin.action("live", { activity: ASSAY });
    const span = a.max - a.min;
    const guesses = [a.min + span * 0.1, a.min + span * 0.2, a.min + span * 0.9];
    for (const g of guesses) expect((await new Participant(room).vote(ASSAY, g)).status).toBe(200);
    let s = (await admin.state()).data;
    expect(s.live.official).toBeUndefined();
    expect(s.live.median).toBeUndefined();
    expect(s.live.bins.reduce((x: number, y: number) => x + y, 0)).toBe(3);
    await admin.action("reveal", { activity: ASSAY });
    s = (await admin.state()).data;
    expect(s.live.median).toBeCloseTo(guesses[1]);
    expect(s.live.official.value).toBe(a.official.value);
    expect(s.live.pipeline.value).toBe(a.pipeline.value);
  });
});

describe("Q&A", () => {
  it("dedupes upvotes per participant and orders by votes", async () => {
    const room = newRoom();
    const asker = new Participant(room);
    const v1 = new Participant(room);
    const v2 = new Participant(room);
    const q1 = await asker.req("/api/qa", { body: { text: "  How do you   match without a common ID? " } });
    expect(q1.status).toBe(201);
    const q2 = await asker.req("/api/qa", { body: { text: "Does Iceberg need a server?" } });
    const id2 = q2.data.id;

    expect((await v1.req("/api/qa/upvote", { body: { id: id2 } })).data.votes).toBe(1);
    const again = await v1.req("/api/qa/upvote", { body: { id: id2 } });
    expect(again.data.votes).toBe(1);
    expect(again.data.changed).toBe(false);
    expect((await v2.req("/api/qa/upvote", { body: { id: id2 } })).data.votes).toBe(2);
    expect((await v2.req("/api/qa/unvote", { body: { id: id2 } })).data.votes).toBe(1);

    const s = (await v1.state()).data;
    expect(s.qa.questions[0].id).toBe(id2);
    expect(s.qa.questions[1].text).toBe("How do you match without a common ID?");
    expect(s.me.upvoted).toEqual([id2]);
    expect(s.qa.questions[0].pid).toBeUndefined(); // participant ids never leave the DO
  });

  it("enforces length limits and a per-minute rate limit", async () => {
    const p = new Participant(newRoom());
    expect((await p.req("/api/qa", { body: { text: "ab" } })).status).toBe(400);
    expect((await p.req("/api/qa", { body: { text: "x".repeat(QA_MAX + 1) } })).status).toBe(400);
    for (let i = 0; i < QA_PER_MINUTE; i++) expect((await p.req("/api/qa", { body: { text: `question number ${i}` } })).status).toBe(201);
    const limited = await p.req("/api/qa", { body: { text: "one too many" } });
    expect(limited.status).toBe(429);
  });

  it("stores markup as inert text and lets admin hide / mark answered", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    const p = new Participant(room);
    const evil = '<img src=x onerror="alert(1)">';
    const { data } = await p.req("/api/qa", { body: { text: evil } });
    let s = (await p.state()).data;
    expect(s.qa.questions[0].text).toBe(evil); // JSON only; every client renders with textContent
    await admin.action("answered", { question: data.id });
    s = (await p.state()).data;
    expect(s.qa.questions[0].answered).toBe(true);
    await admin.action("hide", { question: data.id });
    s = (await p.state()).data;
    expect(s.qa.questions).toHaveLength(0);
    expect((await p.req("/api/qa/upvote", { body: { id: data.id } })).status).toBe(404);
    const as = (await admin.adminState()).data;
    expect(as.allQuestions[0].hidden).toBe(true);
    await admin.action("qa_close");
    expect((await p.req("/api/qa", { body: { text: "closed now?" } })).status).toBe(409);
  });

  it("admin can delete a question for good, with its upvotes (hide only hides)", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    const p = new Participant(room);
    const other = new Participant(room);
    const { data } = await p.req("/api/qa", { body: { text: "my name is Jane Doe from Acme" } });
    const keep = (await p.req("/api/qa", { body: { text: "a question to keep" } })).data;
    await other.req("/api/qa/upvote", { body: { id: data.id } });
    await admin.action("hide", { question: data.id });
    expect((await admin.adminState()).data.allQuestions.map((q: any) => q.id)).toContain(data.id); // hidden is kept
    expect((await admin.action("delete", { question: data.id })).status).toBe(200);
    expect((await admin.adminState()).data.allQuestions.map((q: any) => q.id)).toEqual([keep.id]);
    const rows = await runInDurableObject(env.ROOMS.get(env.ROOMS.idFromName(room)), (_i: Room, st) => ({
      q: st.storage.sql.exec("SELECT * FROM questions WHERE text LIKE '%Jane%'").toArray().length,
      u: st.storage.sql.exec("SELECT * FROM upvotes WHERE question = ?", data.id).toArray().length,
    }));
    expect(rows).toEqual({ q: 0, u: 0 });
    expect((await p.state()).data.me.asked).toEqual([keep.id]);
    expect((await admin.action("delete", { question: data.id })).status).toBe(404);
  });
});

describe("websockets", () => {
  async function connect(room: string, role = "audience") {
    const res = await SELF.fetch(`${ORIGIN}/api/ws?room=${room}&role=${role}`, { headers: { Upgrade: "websocket" } });
    expect(res.status).toBe(101);
    const ws = res.webSocket!;
    const messages: any[] = [];
    const waiters: Array<() => void> = [];
    ws.addEventListener("message", (e) => {
      messages.push(JSON.parse(e.data as string));
      waiters.splice(0).forEach((w) => w());
    });
    ws.accept();
    const waitFor = async (pred: (m: any) => boolean, ms = 3000) => {
      const deadline = Date.now() + ms;
      while (Date.now() < deadline) {
        const hit = messages.find(pred);
        if (hit) return hit;
        await new Promise<void>((r) => { waiters.push(r); setTimeout(r, 50); });
      }
      throw new Error("timed out waiting for websocket message");
    };
    return { ws, messages, waitFor };
  }

  it("broadcasts state changes to every connected client", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    const a = await connect(room);
    const screen = await connect(room, "screen");
    await a.waitFor((m) => m.type === "state");
    await screen.waitFor((m) => m.type === "state" && m.state.audience === 1);

    await admin.action("live", { activity: POLL });
    await new Participant(room).vote(POLL, 0);
    const m = await screen.waitFor((m) => m.state?.live?.key === POLL && m.state.live.total === 1);
    expect(m.state.live.counts[0]).toBe(1);
    await a.waitFor((m) => m.state?.live?.total === 1);

    // explicit refresh request
    a.ws.send("state");
    await a.waitFor((m) => m.state?.rev >= 2);
    a.ws.close(1000);
    screen.ws.close(1000);
  });
});

describe("expiry and helpers", () => {
  it("the alarm deletes all room data", async () => {
    const room = newRoom();
    const p = new Participant(room);
    await p.req("/api/qa", { body: { text: "will this be deleted?" } });
    const stub = env.ROOMS.get(env.ROOMS.idFromName(room));
    const alarm = await runInDurableObject(stub, (_i: Room, state) => state.storage.getAlarm());
    expect(alarm).toBeGreaterThan(Date.now() + 6 * 86_400_000);
    expect(await runDurableObjectAlarm(stub)).toBe(true);
    const s = (await p.state()).data;
    expect(s.qa.questions).toHaveLength(0);
    expect(s.rev).toBe(0);
    // the expired room holds nothing at all, not even empty tables
    expect(await runInDurableObject(stub, (_i: Room, state) =>
      state.storage.sql.exec<{ n: number }>("SELECT COUNT(*) AS n FROM sqlite_master").one().n)).toBe(0);
  });

  it("serves a locally generated QR code and the screen page", async () => {
    const qr = await SELF.fetch(`${ORIGIN}/api/qr.svg?room=GOLD`);
    expect(qr.headers.get("Content-Type")).toBe("image/svg+xml");
    const svg = await qr.text();
    expect(svg).toContain("<svg");
    expect(svg).toContain("https://alchemy.test/?room=GOLD");
    const screen = await SELF.fetch(`${ORIGIN}/screen/poll?room=GOLD`);
    expect(screen.status).toBe(200);
    expect(await screen.text()).toContain("screen.js");
    expect((await SELF.fetch(`${ORIGIN}/screen/nope`)).status).toBe(404);
  });

  it("on the custom domain the QR, join link and same-origin writes all use the request host", async () => {
    const HOST = "https://devdottalk.assizedata.co.uk";
    expect(await (await SELF.fetch(`${HOST}/api/qr.svg?room=GOLD`)).text()).toContain(`${HOST}/?room=GOLD`);
    expect(await (await SELF.fetch(`${HOST}/api/join?room=GOLD`)).json()).toEqual({ room: "GOLD", url: `${HOST}/?room=GOLD` });
    const room = newRoom();
    await new Admin(room).action("live", { activity: POLL });
    const s = await SELF.fetch(`${HOST}/api/state?room=${room}`);
    const cookie = (s.headers.get("Set-Cookie") ?? "").split(";")[0];
    expect(s.headers.get("Set-Cookie")).toContain("Secure");
    const vote = (origin: string) => SELF.fetch(`${HOST}/api/vote?room=${room}`, {
      method: "POST", headers: { "Content-Type": "application/json", Cookie: cookie, Origin: origin }, body: JSON.stringify({ activity: POLL, choice: 0 }),
    });
    expect((await vote(HOST)).status).toBe(200);
    // the workers.dev host is a different origin: a page there must call its own host, not the custom domain
    expect((await vote("https://data-alchemy-audience.example.workers.dev")).status).toBe(403);
  });

  it("screens may be framed by any origin; the other pages may not", async () => {
    const screen = await SELF.fetch(`${ORIGIN}/screen/join?room=GOLD`);
    expect(screen.headers.get("X-Frame-Options")).toBeNull();
    expect(screen.headers.get("Content-Security-Policy")).toContain("frame-ancestors *");
    expect(screen.headers.get("Content-Security-Policy")).toContain("script-src 'self'");
  });

  it("median, text cleaning and catalogue validation", () => {
    expect(median([])).toBeNull();
    expect(median([1, 2, 3])).toBe(2);
    expect(median([1, 2, 3, 10])).toBe(2.5);
    expect(cleanText(" a‮ b\n\tc ")).toBe("a b c");
    const c = buildCatalogue({
      polls: [{ id: "ok", question: "q", options: ["a", "b"], slide: 6 }, { id: "bad", question: "q", options: ["one"] }],
      match: [{ id: "m", left: {}, right: {}, truth: "maybe" }],
      assay: [{ id: "a", question: "q", unit: "u", official: { value: 1, url: "javascript:alert(1)" }, pipeline: { value: 2 }, min: 0, max: 10, slide: "7" }],
    });
    expect([...c.activities.keys()]).toEqual(["poll:ok", "assay:a"]);
    expect((c.activities.get("assay:a")!.content as any).official.url).toBe("");
    // the slide each activity is on (for the admin console); anything but a positive integer means "spare"
    expect(c.activities.get("poll:ok")!.slide).toBe(6);
    expect(c.activities.get("assay:a")!.slide).toBeNull();
  });
});

describe("privacy notice and the facts it states", () => {
  const page = async (path: string) => {
    const r = await SELF.fetch(`${ORIGIN}${path}`);
    return { status: r.status, headers: r.headers, text: await r.text() };
  };

  it("/privacy is served with the controller details, the strict CSP and no framing", async () => {
    const p = await page("/privacy");
    expect(p.status).toBe(200);
    expect(p.headers.get("Content-Type")).toContain("text/html");
    for (const fact of [
      "Assize Data Ltd", "17510115", "ZC270117", "dataprotection@assizedata.co.uk",
      "c/o IWN Accountancy, The Echo Building, 18 Albert Road, Bournemouth BH1 1BZ",
      "https://assizedata.co.uk/legal/privacy/", "https://assizedata.co.uk/legal/data-protection/",
      "https://assizedata.co.uk/legal/cookies/", "ico.org.uk/make-a-complaint", "0303 123 1113",
      "legitimate interests", "da_pid", "Last updated 16 December 2026",
    ]) expect(p.text).toContain(fact);
    expect(p.headers.get("Content-Security-Policy")).toContain("script-src 'self'");
    expect(p.headers.get("Content-Security-Policy")).toContain("frame-ancestors 'none'");
    // static page, no scripts at all
    expect(p.text).not.toMatch(/<script/i);
  });

  it("the audience page and the console link to /privacy, with the Q&A warning and company footer", async () => {
    // the Worker never sees "/" (static asset), so read the assets directly
    const asset = async (path: string) => (await env.ASSETS.fetch(new Request(`${ORIGIN}${path}`))).text();
    const aud = { text: await asset("/") };
    expect(aud.text).toContain('href="/privacy"');
    expect(aud.text).toContain("Your question is shown on screen. Don't include personal details.");
    expect(aud.text).toContain("company number 17510115");
    expect(await asset("/admin")).toContain('href="/privacy"');
    expect(await asset("/js/screen.js")).toContain("Privacy: ${privacyUrl()}");
  });

  it("retention stated in the notice matches the code: 7 days for rooms and for the cookie", async () => {
    expect(env.ROOM_TTL_DAYS).toBe("7");
    const text = (await page("/privacy")).text;
    expect(text).toContain("7 days after the room was last used");
    expect(text).toContain("expires 7 days after it was set");
    // the cookie: random id, HttpOnly, SameSite=Lax, Secure on https, lives exactly ROOM_TTL_DAYS
    expect(cookieMaxAge(env)).toBe(7 * 86_400);
    const r = await SELF.fetch(`https://devdottalk.assizedata.co.uk/api/state?room=${newRoom()}`);
    const c = r.headers.get("Set-Cookie") ?? "";
    expect(c).toMatch(/^da_pid=[a-f0-9]{32}; Path=\/; Max-Age=604800; HttpOnly; SameSite=Lax; Secure$/);
    // the alarm that deletes the room is set ROOM_TTL_DAYS after a write (moved only when >1 h stale)
    const room = newRoom();
    await new Participant(room).req("/api/qa", { body: { text: "when is this deleted?" } });
    const alarm = await runInDurableObject(env.ROOMS.get(env.ROOMS.idFromName(room)), (_i: Room, st) => st.storage.getAlarm());
    expect(alarm).toBeGreaterThan(Date.now() + 7 * 86_400_000 - 3_700_000);
    expect(alarm).toBeLessThanOrEqual(Date.now() + 7 * 86_400_000);
  });

  it("stores only a hash of the cookie id, and no IP address, in the room's database", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    await admin.action("live", { activity: POLL });
    const p = new Participant(room);
    const ip = "203.0.113.77";
    expect((await p.req("/api/vote", { body: { activity: POLL, choice: 0 }, headers: { "CF-Connecting-IP": ip } })).status).toBe(200);
    expect((await p.req("/api/qa", { body: { text: "what is stored about me?" }, headers: { "CF-Connecting-IP": ip } })).status).toBe(201);
    const pid = p.cookie!.split("=")[1];
    const dump = await runInDurableObject(env.ROOMS.get(env.ROOMS.idFromName(room)), (_i: Room, st) => {
      const out: unknown[] = [];
      const tables = st.storage.sql.exec<{ name: string }>("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_cf_%'").toArray();
      for (const t of tables) out.push(t.name, st.storage.sql.exec(`SELECT * FROM "${t.name}"`).toArray());
      return JSON.stringify(out);
    });
    expect(dump).toContain("what is stored about me?");
    expect(dump).not.toContain(pid);
    expect(dump).not.toContain(ip);
    // the schema has no column for an IP, a name or an email
    expect(dump).not.toMatch(/"(ip|name|email)"/);
  });

  it("the per-network counter is memory-only, keyed by a per-instance random key, and swept within two windows", async () => {
    const stub = env.ROOMS.get(env.ROOMS.idFromName(newRoom()));
    const res = await runInDurableObject(stub, async (i: Room) => {
      const r = i as any;
      const h1 = await r.ipHash("203.0.113.5");
      const t0 = 1_000_000;
      r.ipAllowed(h1, t0);
      r.ipAllowed("other", t0 + IP_WINDOW_MS - 1);
      r.sweepIpWindow(t0 + IP_WINDOW_MS); // h1's last write is a full window old: forgotten
      const afterFirst = [...r.ipWindow.keys()];
      r.sweepIpWindow(t0 + 2 * IP_WINDOW_MS);
      return { h1, again: await r.ipHash("203.0.113.5"), afterFirst, afterSecond: r.ipWindow.size, timer: r.ipSweepTimer !== null };
    });
    expect(res.h1).toMatch(/^[a-f0-9]{32}$/);
    expect(res.again).toBe(res.h1); // stable within an instance, so the limit works
    expect(res.afterFirst).toEqual(["other"]);
    expect(res.afterSecond).toBe(0);
    expect(res.timer).toBe(true); // a sweep is scheduled while anything is held
    // a different instance (another room) has a different random key, so hashes cannot be linked or precomputed
    const other = await runInDurableObject(env.ROOMS.get(env.ROOMS.idFromName(newRoom())), (i: Room) => (i as any).ipHash("203.0.113.5"));
    expect(other).not.toBe(res.h1);
  });

  it("a room is deleted no later than ROOM_MAX_DAYS (14) after its first write, however busy it stays", async () => {
    expect(env.ROOM_MAX_DAYS).toBe("14");
    expect(ROOM_MAX_DAYS).toBe(14);
    const text = (await page("/privacy")).text;
    expect(text).toContain("never more than 14 days after it was first used");
    expect(text).toContain("no more than 14 days after it was first used");
    const room = newRoom();
    const admin = new Admin(room);
    const p = new Participant(room);
    await p.req("/api/qa", { body: { text: "first write" } });
    const stub = env.ROOMS.get(env.ROOMS.idFromName(room));
    // pretend the room was first used 13 days ago (alarm still pending)
    const first = Date.now() - 13 * 86_400_000;
    await runInDurableObject(stub, (_i: Room, st) => {
      st.storage.sql.exec("UPDATE meta SET v = ? WHERE k = 'first_write'", String(first));
    });
    await p.req("/api/qa", { body: { text: "a stranger keeps the room busy" } });
    await admin.action("reset_all"); // a reset cannot restart the clock either
    await p.req("/api/qa", { body: { text: "and again after a reset" } });
    const res = await runInDurableObject(stub, async (_i: Room, st) => ({
      alarm: await st.storage.getAlarm(),
      first: st.storage.sql.exec<{ v: string }>("SELECT v FROM meta WHERE k = 'first_write'").one().v,
    }));
    expect(Number(res.first)).toBe(first);
    expect(res.alarm).toBe(first + 14 * 86_400_000); // ~1 day away, not 7
  });

  it("the notice states who can read questions and the transfer safeguard", async () => {
    const text = (await page("/privacy")).text.replace(/\s+/g, " ");
    expect(text).toContain("anyone who opens the room's page");
    expect(text).toContain("including in the United States");
    expect(text).toContain("International Data Transfer Addendum");
    expect(text).not.toContain("Votes cannot be linked to you");
    expect(text).not.toContain("device identifiers");
  });

  it("access and erasure by cookie value: copy, then delete everything stored against it", async () => {
    const room = newRoom();
    const admin = new Admin(room);
    await admin.action("live", { activity: POLL });
    const p = new Participant(room);
    const other = new Participant(room);
    await p.vote(POLL, 1);
    const mine = (await p.req("/api/qa", { body: { text: "please forget me" } })).data;
    const theirs = (await other.req("/api/qa", { body: { text: "someone else's" } })).data;
    await p.req("/api/qa/upvote", { body: { id: theirs.id } });
    await other.req("/api/qa/upvote", { body: { id: mine.id } });
    await other.vote(POLL, 0);
    const cookie = p.cookie!.split("=")[1];
    expect((await admin.action("participant_data", { cookie: "nope" })).status).toBe(400);
    const copy = (await admin.action("participant_data", { cookie })).data.data;
    expect(copy.votes).toHaveLength(1);
    expect(copy.questions.map((q: any) => q.text)).toEqual(["please forget me"]);
    expect(copy.upvoted).toEqual([theirs.id]);
    const alarmBefore = await runInDurableObject(env.ROOMS.get(env.ROOMS.idFromName(room)), (_i: Room, st) => st.storage.getAlarm());
    const erased = (await admin.action("erase_participant", { cookie })).data.data;
    expect(erased).toEqual({ votes: [], questions: [], upvoted: [] });
    const as = (await admin.adminState()).data;
    expect(as.allQuestions.map((q: any) => q.id)).toEqual([theirs.id]);
    expect(as.allQuestions[0].votes).toBe(0);
    expect(as.activities.find((a: any) => a.key === POLL).total).toBe(1); // the other person's vote stays
    const alarmAfter = await runInDurableObject(env.ROOMS.get(env.ROOMS.idFromName(room)), (_i: Room, st) => st.storage.getAlarm());
    expect(alarmAfter).toBe(alarmBefore); // erasure does not extend the room's life
    // reading an unused room for a request creates no storage
    const emptyRoom = newRoom();
    const empty = new Admin(emptyRoom);
    expect((await empty.action("participant_data", { cookie })).data.data).toEqual({ votes: [], questions: [], upvoted: [] });
    expect((await empty.action("erase_participant", { cookie })).status).toBe(200);
    expect(await runInDurableObject(env.ROOMS.get(env.ROOMS.idFromName(emptyRoom)), (_i: Room, st) =>
      st.storage.sql.exec<{ n: number }>("SELECT COUNT(*) AS n FROM sqlite_master WHERE name = 'meta'").one().n)).toBe(0);
  });

  it("Workers Logs (stored request logs) are switched off in wrangler.jsonc", () => {
    const cfg = wranglerConfig.replace(/^\s*\/\/.*$/gm, "");
    expect(cfg).toMatch(/"observability":\s*\{\s*"enabled":\s*false\s*\}/);
  });
});
