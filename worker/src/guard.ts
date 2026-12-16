// Brute-force guard for the admin PIN. One instance (idFromName("admin-guard")) counts wrong admin tokens per
// network address: after MAX_FAILS wrong tokens within WINDOW_MS, that address gets 429 for every admin call until
// the window has passed, so even a short numeric PIN cannot be guessed at speed.
// Only failures are counted, so the console's frequent refreshes never lock the presenter out.
// Addresses are hashed with a random key held in memory only and never stored (see PRIVACY.md); if the object is
// evicted while idle, the counts reset, which an attacker cannot exploit without being idle themselves.
import { DurableObject } from "cloudflare:workers";

export const MAX_FAILS = 5;
export const WINDOW_MS = 15 * 60 * 1000;

type Entry = { fails: number; since: number };

export class AdminGuard extends DurableObject<Env> {
  private key = crypto.getRandomValues(new Uint8Array(32));
  private entries = new Map<string, Entry>();

  private async id(ip: string): Promise<string> {
    const k = await crypto.subtle.importKey("raw", this.key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    const sig = await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(ip));
    return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  private live(id: string, now: number): Entry | undefined {
    const e = this.entries.get(id);
    if (e && now - e.since >= WINDOW_MS) {
      this.entries.delete(id);
      return undefined;
    }
    return e;
  }

  /** Seconds until this address may try again, or 0 if it may try now. */
  async blockedFor(ip: string): Promise<number> {
    const now = Date.now();
    const e = this.live(await this.id(ip), now);
    return e && e.fails >= MAX_FAILS ? Math.ceil((e.since + WINDOW_MS - now) / 1000) : 0;
  }

  /** Record a wrong token from this address. */
  async failed(ip: string): Promise<void> {
    const now = Date.now();
    const id = await this.id(ip);
    const e = this.live(id, now) ?? { fails: 0, since: now };
    e.fails += 1;
    this.entries.set(id, e);
    if (this.entries.size > 10_000) {
      for (const [k] of this.entries) { this.live(k, now); }
    }
  }
}
