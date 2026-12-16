// One Durable Object instance per room code. SQLite-backed storage, WebSocket Hibernation API.
import { DurableObject } from "cloudflare:workers";
import { catalogue as defaultCatalogue, type AssayContent, type Catalogue, type Kind, type MatchContent, type PollContent } from "./content";
import { hashPid, json, problem } from "./http";

export const QA_MIN = 3;
export const QA_MAX = 280;
export const QA_PER_MINUTE = 3;
export const QA_PER_PARTICIPANT = 10;
export const ASSAY_BINS = 20;
// Room-wide caps so one room cannot grow without bound (and the presenter can always see every question).
export const ROOM_MAX_QUESTIONS = 500;
export const ROOM_MAX_VOTES_PER_ACTIVITY = 5000;
export const ROOM_MAX_UPVOTES = 20000;
// Writes per (hashed) client IP per minute in one room. Generous because a whole venue can share one NAT
// address; override with the IP_WRITES_PER_MINUTE var. Counted in memory only: resets if the object is evicted.
export const IP_WRITES_PER_MINUTE = 240;
/** Window of the per-network limit; entries older than this are dropped by a sweep at most one window later. */
export const IP_WINDOW_MS = 60_000;
/** Hard cap on a room's life: it is deleted no later than this many days after its first write, however busy it
 *  stays (override with the ROOM_MAX_DAYS var; never less than ROOM_TTL_DAYS). public/privacy.html states it. */
export const ROOM_MAX_DAYS = 14;
const BROADCAST_DEBOUNCE_MS = 400; // coalesce vote bursts: one broadcast per 400 ms at most

type Status = "idle" | "open" | "closed";

type ActivityRow = { key: string; status: Status; revealed: number };

export interface ActivityView {
  key: string;
  kind: Kind;
  id: string;
  status: Status;
  revealed: boolean;
  total: number;
  [extra: string]: unknown;
}

export interface QuestionView { id: number; text: string; votes: number; answered: boolean; hidden?: boolean }

export interface PublicState {
  rev: number;
  room: string;
  sample: boolean;
  area: string;
  notice: string;
  generated_at: string | null;
  audience: number;
  live: ActivityView | null;
  latest: Record<Kind, ActivityView | null>;
  qa: { open: boolean; premod: boolean; questions: QuestionView[] };
}

export class Room extends DurableObject<Env> {
  private sql: SqlStorage;
  private catalogue: Catalogue = defaultCatalogue;
  private broadcastTimer: ReturnType<typeof setTimeout> | null = null;
  /** Tables exist. A room that has only ever been read stays empty: no schema, no rows, no storage. */
  private ready = false;
  /** Room code from the Worker's x-room header (kept in memory: reading a room never writes). */
  private roomName = "";
  /** hashed network address -> recent write times. Memory only, never written to storage (see PRIVACY.md). */
  private ipWindow = new Map<string, number[]>();
  /** Random key for hashing network addresses: generated per object instance, held in memory only, never stored. */
  private ipKey = crypto.getRandomValues(new Uint8Array(16));
  private ipSweepTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.ready = this.sql.exec<{ n: number }>(
      "SELECT COUNT(*) AS n FROM sqlite_master WHERE type = 'table' AND name = 'meta'").one().n > 0;
    // keep-alive pings are answered by the runtime without waking the object
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }

  private ensureSchema() {
    if (this.ready) return;
    this.ready = true;
    this.sql.exec(`
      CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS activity_state (
        key TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'idle', revealed INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE IF NOT EXISTS votes (
        activity TEXT NOT NULL, pid TEXT NOT NULL, choice TEXT, value REAL, updated_at INTEGER NOT NULL,
        PRIMARY KEY (activity, pid));
      CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, pid TEXT NOT NULL, text TEXT NOT NULL, created_at INTEGER NOT NULL,
        hidden INTEGER NOT NULL DEFAULT 0, answered INTEGER NOT NULL DEFAULT 0);
      CREATE INDEX IF NOT EXISTS questions_pid ON questions (pid, created_at);
      CREATE TABLE IF NOT EXISTS upvotes (question INTEGER NOT NULL, pid TEXT NOT NULL, PRIMARY KEY (question, pid));
    `);
  }

  // ---------- small storage helpers (reads are safe on a room that has no tables yet) ----------
  private rows<T extends Record<string, SqlStorageValue>>(query: string, ...binds: unknown[]): T[] {
    return this.ready ? this.sql.exec<T>(query, ...binds).toArray() : [];
  }
  private count(query: string, ...binds: unknown[]): number {
    return this.ready ? this.sql.exec<{ n: number }>(query, ...binds).one().n : 0;
  }
  private getMeta(k: string): string | null {
    const rows = this.rows<{ v: string }>("SELECT v FROM meta WHERE k = ?", k);
    return rows.length ? rows[0].v : null;
  }
  private setMeta(k: string, v: string | null) {
    this.ensureSchema();
    if (v === null) this.sql.exec("DELETE FROM meta WHERE k = ?", k);
    else this.sql.exec("INSERT INTO meta (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v", k, v);
  }
  private rev(): number {
    return Number(this.getMeta("rev") ?? 0);
  }
  private activityRow(key: string): ActivityRow {
    const rows = this.rows<ActivityRow>("SELECT key, status, revealed FROM activity_state WHERE key = ?", key);
    return rows[0] ?? { key, status: "idle", revealed: 0 };
  }
  private setActivity(key: string, status: Status, revealed: boolean) {
    this.ensureSchema();
    this.sql.exec(
      `INSERT INTO activity_state (key, status, revealed) VALUES (?, ?, ?)
       ON CONFLICT(key) DO UPDATE SET status = excluded.status, revealed = excluded.revealed`,
      key, status, revealed ? 1 : 0,
    );
  }

  /** Every write: bump revision, push the room's expiry forward (up to the hard cap), schedule a broadcast. */
  private async changed(room: string) {
    this.setMeta("rev", String(this.rev() + 1));
    if (room) this.setMeta("room", room);
    const now = Date.now();
    // first write since the room was created (or last deleted by its alarm); reset_all keeps it, so a reset
    // cannot extend the cap
    let first = Number(this.getMeta("first_write"));
    if (!Number.isFinite(first) || first <= 0) { first = now; this.setMeta("first_write", String(now)); }
    const ttlDays = Math.max(1, Number(this.env.ROOM_TTL_DAYS) || 7);
    const maxDays = Math.max(ttlDays, Number(this.env.ROOM_MAX_DAYS) || ROOM_MAX_DAYS);
    // ROOM_TTL_DAYS after the last write, but never later than ROOM_MAX_DAYS after the first one
    const target = Math.min(now + ttlDays * 86_400_000, first + maxDays * 86_400_000);
    const current = await this.ctx.storage.getAlarm();
    // avoid an alarm write on every single vote: only move it if it is more than an hour stale (or too late)
    if (current === null || current > target || current < target - 3_600_000) await this.ctx.storage.setAlarm(target);
    this.scheduleBroadcast();
  }

  /** Room expiry: drop everything (votes, questions, state, schema) and disconnect clients. */
  async alarm() {
    for (const ws of this.ctx.getWebSockets()) {
      try { ws.close(4000, "room expired"); } catch { /* already closed */ }
    }
    await this.ctx.storage.deleteAll();
    this.ready = false; // tables are recreated only by the next write
  }

  /** Keyed one-way hash of a client IP. The key is random per instance and never stored, so the hash cannot be
   *  recomputed from a known IP once this instance is gone. */
  async ipHash(ip: string): Promise<string> {
    const d = await crypto.subtle.digest("SHA-256", new Uint8Array([...this.ipKey, ...new TextEncoder().encode(ip)]));
    return [...new Uint8Array(d)].slice(0, 16).map((x) => x.toString(16).padStart(2, "0")).join("");
  }

  /** Sliding one-minute window of writes per hashed client IP (in memory). */
  private ipAllowed(iph: string, now = Date.now()): boolean {
    const limit = Math.max(1, Number(this.env.IP_WRITES_PER_MINUTE) || IP_WRITES_PER_MINUTE);
    const recent = (this.ipWindow.get(iph) ?? []).filter((t) => t > now - IP_WINDOW_MS);
    const ok = recent.length < limit;
    if (ok) recent.push(now);
    this.ipWindow.set(iph, recent);
    this.scheduleIpSweep();
    return ok;
  }

  /** Forget every network whose last write is older than the window. */
  sweepIpWindow(now = Date.now()) {
    for (const [k, v] of this.ipWindow) if (!v.length || v[v.length - 1] <= now - IP_WINDOW_MS) this.ipWindow.delete(k);
  }

  /** While anything is held, sweep once per window, so no entry outlives its last write by more than ~2 minutes. */
  private scheduleIpSweep() {
    if (this.ipSweepTimer) return;
    this.ipSweepTimer = setTimeout(() => {
      this.ipSweepTimer = null;
      this.sweepIpWindow();
      if (this.ipWindow.size) this.scheduleIpSweep();
    }, IP_WINDOW_MS + 1_000);
  }

  // ---------- views ----------
  private view(key: string, forceReveal = false): ActivityView | null {
    const a = this.catalogue.activities.get(key);
    if (!a) return null;
    const row = this.activityRow(key);
    const revealed = row.revealed === 1;
    const show = revealed || forceReveal;
    const total = this.count("SELECT COUNT(*) AS n FROM votes WHERE activity = ?", key);
    const base: ActivityView = { key, kind: a.kind, id: a.content.id, slide: a.slide, status: row.status, revealed, total };
    if (a.kind === "poll") {
      const c = a.content as PollContent;
      const counts = c.options.map(() => 0);
      for (const r of this.rows<{ choice: string; n: number }>(
        "SELECT choice, COUNT(*) AS n FROM votes WHERE activity = ? GROUP BY choice", key)) {
        const i = Number(r.choice);
        if (Number.isInteger(i) && i >= 0 && i < counts.length) counts[i] = r.n;
      }
      return { ...base, question: c.question, options: c.options, counts };
    }
    if (a.kind === "match") {
      const c = a.content as MatchContent;
      const counts = { same: 0, different: 0 };
      for (const r of this.rows<{ choice: string; n: number }>(
        "SELECT choice, COUNT(*) AS n FROM votes WHERE activity = ? GROUP BY choice", key)) {
        if (r.choice === "same" || r.choice === "different") counts[r.choice] = r.n;
      }
      const v: ActivityView = { ...base, left: c.left, right: c.right, counts };
      if (show) Object.assign(v, { truth: c.truth, matcher_probability: c.matcher_probability, explanation: c.explanation });
      return v;
    }
    const c = a.content as AssayContent;
    const values = this
      .rows<{ value: number }>("SELECT value FROM votes WHERE activity = ? AND value IS NOT NULL ORDER BY value", key)
      .map((r) => r.value);
    const bins = new Array(ASSAY_BINS).fill(0);
    for (const x of values) bins[Math.min(ASSAY_BINS - 1, Math.max(0, Math.floor(((x - c.min) / (c.max - c.min)) * ASSAY_BINS)))]++;
    const v: ActivityView = { ...base, question: c.question, unit: c.unit, min: c.min, max: c.max, bins };
    if (show) Object.assign(v, { official: c.official, pipeline: c.pipeline, median: median(values) });
    return v;
  }

  private questions(includeHidden: boolean, limit: number): QuestionView[] {
    const rows = this.rows<{ id: number; text: string; votes: number; answered: number; hidden: number }>(
      `SELECT q.id, q.text, q.answered, q.hidden, COUNT(u.pid) AS votes
         FROM questions q LEFT JOIN upvotes u ON u.question = q.id
        WHERE (? = 1 OR q.hidden = 0)
        GROUP BY q.id ORDER BY q.answered ASC, votes DESC, q.id ASC LIMIT ?`,
      includeHidden ? 1 : 0, limit,
    );
    return rows.map((r) => {
      const q: QuestionView = { id: r.id, text: r.text, votes: r.votes, answered: r.answered === 1 };
      if (includeHidden) q.hidden = r.hidden === 1;
      return q;
    });
  }

  private latestKey(kind: Kind): string | null {
    const k = this.getMeta(`latest:${kind}`);
    if (k && this.catalogue.activities.has(k)) return k;
    // nothing of this kind shown yet: the one the deck puts on a slide (earliest slide), else the first of its kind,
    // so a slide's embedded screen shows its own question before it goes live, not a spare
    let best: { key: string; slide: number } | null = null;
    let first: string | null = null;
    for (const a of this.catalogue.activities.values()) {
      if (a.kind !== kind) continue;
      first ??= a.key;
      if (a.slide != null && (!best || a.slide < best.slide)) best = { key: a.key, slide: a.slide };
    }
    return best?.key ?? first;
  }

  publicState(): PublicState {
    const live = this.getMeta("live");
    return {
      rev: this.rev(),
      room: this.roomName || this.getMeta("room") || "",
      sample: this.catalogue.sample,
      area: this.catalogue.area,
      notice: this.catalogue.notice,
      generated_at: this.catalogue.generated_at,
      audience: this.ctx.getWebSockets("audience").length,
      live: live ? this.view(live) : null,
      latest: {
        poll: this.viewOrNull(this.latestKey("poll")),
        match: this.viewOrNull(this.latestKey("match")),
        assay: this.viewOrNull(this.latestKey("assay")),
      },
      qa: { open: this.getMeta("qa_closed") !== "1", premod: this.getMeta("qa_premod") === "1", questions: this.questions(false, 50) },
    };
  }
  private viewOrNull(key: string | null) { return key ? this.view(key) : null; }

  private me(pid: string) {
    const votes: Record<string, string | number> = {};
    for (const r of this.rows<{ activity: string; choice: string | null; value: number | null }>(
      "SELECT activity, choice, value FROM votes WHERE pid = ?", pid)) {
      votes[r.activity] = r.value ?? r.choice ?? "";
    }
    const upvoted = this.rows<{ question: number }>("SELECT question FROM upvotes WHERE pid = ?", pid).map((r) => r.question);
    const asked = this.rows<{ id: number }>("SELECT id FROM questions WHERE pid = ?", pid).map((r) => r.id);
    return { votes, upvoted, asked };
  }

  /** Everything stored against one hashed participant id (for access requests). */
  private participantData(pid: string) {
    return {
      votes: this.rows("SELECT activity, choice, value, updated_at FROM votes WHERE pid = ? ORDER BY activity", pid),
      questions: this.rows("SELECT id, text, created_at, hidden, answered FROM questions WHERE pid = ? ORDER BY id", pid),
      upvoted: this.rows<{ question: number }>("SELECT question FROM upvotes WHERE pid = ? ORDER BY question", pid).map((r) => r.question),
    };
  }

  adminState() {
    return {
      ...this.publicState(),
      liveKey: this.getMeta("live"),
      activities: [...this.catalogue.activities.keys()].map((k) => this.view(k, true)),
      // the room cap equals this limit, so the presenter always sees every question, hidden/pending ones included
      allQuestions: this.questions(true, ROOM_MAX_QUESTIONS),
    };
  }

  // ---------- broadcast ----------
  private scheduleBroadcast() {
    if (this.broadcastTimer) return;
    this.broadcastTimer = setTimeout(() => {
      this.broadcastTimer = null;
      this.broadcast();
    }, BROADCAST_DEBOUNCE_MS);
  }
  broadcast() {
    const msg = JSON.stringify({ type: "state", state: this.publicState() });
    for (const ws of this.ctx.getWebSockets()) {
      try { ws.send(msg); } catch { /* socket is going away */ }
    }
  }

  private wakeRoom(ws: WebSocket) {
    if (this.roomName) return;
    try { this.roomName = (ws.deserializeAttachment() as { room?: string } | null)?.room ?? ""; } catch { /* none */ }
  }

  async webSocketMessage(ws: WebSocket, message: string | ArrayBuffer) {
    this.wakeRoom(ws);
    // clients only ever ask for a fresh state; everything else goes over HTTP
    if (message === "state") ws.send(JSON.stringify({ type: "state", state: this.publicState() }));
  }
  async webSocketClose(ws: WebSocket, code: number) {
    this.wakeRoom(ws);
    try { ws.close(code === 1005 || code === 1006 ? 1000 : code, "bye"); } catch { /* ignore */ }
    this.scheduleBroadcast(); // audience count changed
  }
  async webSocketError() {
    this.scheduleBroadcast();
  }

  // ---------- HTTP (internal, called only by the Worker) ----------
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    const pid = request.headers.get("x-pid") ?? "";
    const room = request.headers.get("x-room") ?? "";
    if (room) this.roomName = room;
    const ip = request.headers.get("x-ip") ?? "unknown";
    const isAdmin = request.headers.get("x-admin") === "1";
    const path = url.pathname;
    const method = request.method;

    if (path === "/api/ws") {
      if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") return problem(426, "expected a websocket upgrade");
      const role = ["audience", "screen", "admin"].includes(url.searchParams.get("role") ?? "") ? url.searchParams.get("role")! : "audience";
      const pair = new WebSocketPair();
      this.ctx.acceptWebSocket(pair[1], [role]);
      pair[1].serializeAttachment({ room }); // in memory with the socket: survives hibernation, no storage write
      pair[1].send(JSON.stringify({ type: "state", state: this.publicState() }));
      this.scheduleBroadcast();
      return new Response(null, { status: 101, webSocket: pair[0] });
    }

    if (path === "/api/state" && method === "GET") {
      return json({ ...this.publicState(), me: pid ? this.me(pid) : null });
    }

    if (path.startsWith("/api/admin")) {
      if (!isAdmin) return problem(401, "admin token required");
      if (path === "/api/admin/state" && method === "GET") return json(this.adminState());
      if (path === "/api/admin/action" && method === "POST") return this.adminAction(await readJson(request), room);
      return problem(404, "unknown admin endpoint");
    }

    if (method !== "POST") return problem(404, "not found");
    if (!/^[a-f0-9]{32}$/.test(pid)) return problem(400, "missing participant id");
    if (!this.ipAllowed(await this.ipHash(ip))) return problem(429, "too many requests from your network: try again in a minute", { "Retry-After": "60" });
    const body = await readJson(request);
    if (path === "/api/vote") return this.vote(pid, body, room);
    if (path === "/api/qa") return this.ask(pid, body, room);
    if (path === "/api/qa/upvote") return this.upvote(pid, body, room, true);
    if (path === "/api/qa/unvote") return this.upvote(pid, body, room, false);
    return problem(404, "not found");
  }

  private async vote(pid: string, body: Record<string, unknown>, room: string): Promise<Response> {
    const key = String(body.activity ?? "");
    const a = this.catalogue.activities.get(key);
    if (!a) return problem(404, "unknown activity");
    const row = this.activityRow(key);
    if (row.status !== "open") return problem(409, "voting is closed for this activity");
    let choice: string | null = null;
    let value: number | null = null;
    if (a.kind === "poll") {
      const i = Number(body.choice);
      if (!Number.isInteger(i) || i < 0 || i >= (a.content as PollContent).options.length) return problem(400, "invalid option");
      choice = String(i);
    } else if (a.kind === "match") {
      if (body.choice !== "same" && body.choice !== "different") return problem(400, "choice must be 'same' or 'different'");
      choice = body.choice;
    } else {
      const c = a.content as AssayContent;
      const v = typeof body.value === "number" ? body.value : Number(body.value);
      if (!Number.isFinite(v) || v < c.min || v > c.max) return problem(400, `guess must be a number between ${c.min} and ${c.max}`);
      value = v;
    }
    const existed = this.count("SELECT COUNT(*) AS n FROM votes WHERE activity = ? AND pid = ?", key, pid) > 0;
    if (!existed && this.count("SELECT COUNT(*) AS n FROM votes WHERE activity = ?", key) >= ROOM_MAX_VOTES_PER_ACTIVITY) {
      return problem(429, "this activity has reached its vote limit");
    }
    this.ensureSchema();
    this.sql.exec(
      `INSERT INTO votes (activity, pid, choice, value, updated_at) VALUES (?, ?, ?, ?, ?)
       ON CONFLICT(activity, pid) DO UPDATE SET choice = excluded.choice, value = excluded.value, updated_at = excluded.updated_at`,
      key, pid, choice, value, Date.now(),
    );
    await this.changed(room);
    return json({ ok: true, changed: existed, activity: key, choice: choice ?? value });
  }

  private async ask(pid: string, body: Record<string, unknown>, room: string): Promise<Response> {
    if (this.getMeta("qa_closed") === "1") return problem(409, "questions are closed");
    const text = cleanText(String(body.text ?? ""));
    if (text.length < QA_MIN) return problem(400, `question must be at least ${QA_MIN} characters`);
    if (text.length > QA_MAX) return problem(400, `question must be at most ${QA_MAX} characters`);
    const now = Date.now();
    const recent = this.count("SELECT COUNT(*) AS n FROM questions WHERE pid = ? AND created_at > ?", pid, now - 60_000);
    if (recent >= QA_PER_MINUTE) return problem(429, "slow down: too many questions in the last minute", { "Retry-After": "60" });
    const total = this.count("SELECT COUNT(*) AS n FROM questions WHERE pid = ?", pid);
    if (total >= QA_PER_PARTICIPANT) return problem(429, `limit of ${QA_PER_PARTICIPANT} questions per person`);
    const dup = this.rows<{ id: number }>("SELECT id FROM questions WHERE pid = ? AND text = ?", pid, text);
    if (dup.length) return json({ ok: true, id: dup[0].id, duplicate: true });
    if (this.count("SELECT COUNT(*) AS n FROM questions") >= ROOM_MAX_QUESTIONS) {
      return problem(429, "this room has reached its question limit");
    }
    // pre-moderation: new questions stay hidden until the presenter approves (unhides) them
    const pending = this.getMeta("qa_premod") === "1";
    this.ensureSchema();
    const id = this.sql.exec<{ id: number }>(
      "INSERT INTO questions (pid, text, created_at, hidden) VALUES (?, ?, ?, ?) RETURNING id", pid, text, now, pending ? 1 : 0).one().id;
    await this.changed(room);
    return json({ ok: true, id, pending }, 201);
  }

  private async upvote(pid: string, body: Record<string, unknown>, room: string, up: boolean): Promise<Response> {
    const id = Number(body.id);
    if (!Number.isInteger(id)) return problem(400, "invalid question id");
    const q = this.rows<{ hidden: number }>("SELECT hidden FROM questions WHERE id = ?", id);
    if (!q.length || q[0].hidden === 1) return problem(404, "unknown question");
    const before = this.count("SELECT COUNT(*) AS n FROM upvotes WHERE question = ? AND pid = ?", id, pid);
    if (up && before === 0 && this.count("SELECT COUNT(*) AS n FROM upvotes") >= ROOM_MAX_UPVOTES) {
      return problem(429, "this room has reached its upvote limit");
    }
    if (up && before === 0) this.sql.exec("INSERT INTO upvotes (question, pid) VALUES (?, ?)", id, pid);
    if (!up && before > 0) this.sql.exec("DELETE FROM upvotes WHERE question = ? AND pid = ?", id, pid);
    const changed = up ? before === 0 : before > 0;
    if (changed) await this.changed(room);
    const votes = this.sql.exec<{ n: number }>("SELECT COUNT(*) AS n FROM upvotes WHERE question = ?", id).one().n;
    return json({ ok: true, id, upvoted: up, changed, votes });
  }

  private async adminAction(body: Record<string, unknown>, room: string): Promise<Response> {
    const action = String(body.action ?? "");
    // Data protection requests: the participant sends us the value of their da_pid cookie; we hash it the same
    // way the Worker does and find (read-only, so no storage is created) or erase everything stored against it.
    if (action === "participant_data" || action === "erase_participant") {
      const cookie = String(body.cookie ?? "").trim().toLowerCase();
      if (!/^[a-f0-9]{32}$/.test(cookie)) return problem(400, "cookie must be the 32-character da_pid value");
      const pid = await hashPid(cookie);
      if (action === "participant_data" || !this.ready) return json({ ok: true, data: this.participantData(pid) });
      this.sql.exec("DELETE FROM upvotes WHERE question IN (SELECT id FROM questions WHERE pid = ?)", pid);
      this.sql.exec("DELETE FROM questions WHERE pid = ?", pid);
      this.sql.exec("DELETE FROM upvotes WHERE pid = ?", pid);
      this.sql.exec("DELETE FROM votes WHERE pid = ?", pid);
      this.setMeta("rev", String(this.rev() + 1)); // not changed(): an erasure must not extend the room's life
      this.scheduleBroadcast();
      return json({ ok: true, data: this.participantData(pid), state: this.adminState() });
    }
    this.ensureSchema();
    const key = body.activity == null ? null : String(body.activity);
    const needActivity = () => (key && this.catalogue.activities.has(key) ? key : null);
    switch (action) {
      case "live": {
        if (key === null || key === "") { this.setMeta("live", null); break; }
        const k = needActivity();
        if (!k) return problem(404, "unknown activity");
        this.setMeta("live", k);
        this.setMeta(`latest:${k.split(":")[0]}`, k);
        const row = this.activityRow(k);
        if (row.status === "idle") this.setActivity(k, "open", false);
        break;
      }
      case "open": case "close": case "reveal": case "unreveal": case "reset": {
        const k = needActivity();
        if (!k) return problem(404, "unknown activity");
        const row = this.activityRow(k);
        if (action === "open") this.setActivity(k, "open", row.revealed === 1);
        if (action === "close") this.setActivity(k, "closed", row.revealed === 1);
        if (action === "reveal") this.setActivity(k, "closed", true); // revealing always ends voting
        if (action === "unreveal") this.setActivity(k, row.status, false);
        if (action === "reset") {
          this.sql.exec("DELETE FROM votes WHERE activity = ?", k);
          this.setActivity(k, "idle", false);
        }
        this.setMeta(`latest:${k.split(":")[0]}`, k);
        break;
      }
      case "qa_open": this.setMeta("qa_closed", null); break;
      case "qa_close": this.setMeta("qa_closed", "1"); break;
      case "qa_premod_on": this.setMeta("qa_premod", "1"); break;
      case "qa_premod_off": this.setMeta("qa_premod", null); break;
      case "hide": case "unhide": case "answered": case "unanswered": case "delete": {
        const id = Number(body.question);
        if (!Number.isInteger(id) || !this.rows("SELECT id FROM questions WHERE id = ?", id).length) return problem(404, "unknown question");
        if (action === "delete") {
          // removes the question for good: its text, its hashed participant id and its upvotes
          this.sql.exec("DELETE FROM upvotes WHERE question = ?", id);
          this.sql.exec("DELETE FROM questions WHERE id = ?", id);
        } else if (action === "hide" || action === "unhide") this.sql.exec("UPDATE questions SET hidden = ? WHERE id = ?", action === "hide" ? 1 : 0, id);
        else this.sql.exec("UPDATE questions SET answered = ? WHERE id = ?", action === "answered" ? 1 : 0, id);
        break;
      }
      case "reset_all": {
        this.ensureSchema();
        this.sql.exec("DELETE FROM votes; DELETE FROM upvotes; DELETE FROM questions; DELETE FROM activity_state; DELETE FROM meta WHERE k NOT IN ('rev', 'room', 'first_write');");
        break;
      }
      default:
        return problem(400, "unknown action");
    }
    await this.changed(room);
    return json({ ok: true, state: this.adminState() });
  }

  /** test hook: swap in a different catalogue */
  setCatalogueForTest(c: Catalogue) { this.catalogue = c; }
  /** test hook: flush a pending debounced broadcast now */
  flushBroadcast() {
    if (this.broadcastTimer) { clearTimeout(this.broadcastTimer); this.broadcastTimer = null; }
    this.broadcast();
  }
}

export function median(sorted: number[]): number | null {
  if (!sorted.length) return null;
  const m = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[m] : (sorted[m - 1] + sorted[m]) / 2;
}

/** Normalise whitespace and strip control / bidi-override characters. Escaping happens at render time. */
export function cleanText(s: string): string {
  return s
    .normalize("NFC")
    .replace(/[\u0000-\u001f\u007f-\u009f​-‏‪-‮⁦-⁩]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

async function readJson(request: Request): Promise<Record<string, unknown>> {
  try {
    const body = await request.json();
    return body && typeof body === "object" ? (body as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}
