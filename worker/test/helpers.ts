import { SELF } from "cloudflare:test";
import { catalogue } from "../src/content";

export const ORIGIN = "https://alchemy.test";
export const TOKEN = "test-admin-token";

let roomCounter = 0;
/** Unique room per test so tests never share Durable Object state. */
export function newRoom(): string {
  roomCounter += 1;
  return `T${Date.now().toString(36).toUpperCase()}-${roomCounter}`;
}

/** First activity key of a kind in the bundled content (works for the sample and for pipeline output). */
export function firstKey(kind: "poll" | "match" | "assay"): string {
  const key = maybeKey(kind);
  if (!key) throw new Error(`content has no ${kind} activity`);
  return key;
}
/** Like firstKey, but null when the content has none (the exported talk content has no match pairs). */
export function maybeKey(kind: "poll" | "match" | "assay"): string | null {
  for (const [key, a] of catalogue.activities) if (a.kind === kind) return key;
  return null;
}
export function content(key: string) {
  return catalogue.activities.get(key)!.content as any;
}

export class Participant {
  cookie: string | null = null;
  constructor(public room: string) {}

  async req(path: string, init: { method?: string; body?: unknown; headers?: Record<string, string>; noCookieFetch?: boolean } = {}) {
    // like the audience page: load state (which issues the cookie) before the first write
    if (init.body !== undefined && !this.cookie && !init.noCookieFetch) await this.req("/api/state");
    const headers: Record<string, string> = { ...(init.headers ?? {}) };
    if (this.cookie) headers.Cookie = this.cookie;
    if (init.body !== undefined) headers["Content-Type"] ??= "application/json";
    const sep = path.includes("?") ? "&" : "?";
    const res = await SELF.fetch(`${ORIGIN}${path}${sep}room=${this.room}`, {
      method: init.method ?? (init.body !== undefined ? "POST" : "GET"),
      headers,
      body: init.body === undefined ? undefined : typeof init.body === "string" ? init.body : JSON.stringify(init.body),
    });
    const set = res.headers.get("Set-Cookie");
    if (set) this.cookie = set.split(";")[0];
    const text = await res.text();
    let data: any = null;
    try { data = JSON.parse(text); } catch { data = text; }
    return { status: res.status, data, headers: res.headers };
  }
  state() { return this.req("/api/state"); }
  vote(activity: string, choice: unknown) {
    return this.req("/api/vote", { body: typeof choice === "number" && activity.startsWith("assay:") ? { activity, value: choice } : { activity, choice } });
  }
}

export class Admin extends Participant {
  constructor(room: string, public token = TOKEN) { super(room); }
  action(action: string, extra: Record<string, unknown> = {}) {
    return this.req("/api/admin/action", { body: { action, ...extra }, headers: { Authorization: `Bearer ${this.token}` } });
  }
  adminState() {
    return this.req("/api/admin/state", { headers: { Authorization: `Bearer ${this.token}` } });
  }
}
