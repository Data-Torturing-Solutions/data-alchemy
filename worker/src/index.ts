// Worker entry: routing, participant cookie, admin auth, then hand off to the room's Durable Object.
import { hashPid, json, problem } from "./http";
import { qrSvg } from "./qr";

export { Room } from "./room";
export { AdminGuard } from "./guard";

export const ROOM_RE = /^[A-Z0-9-]{3,24}$/;
export const WIDGETS = ["poll", "match", "assay", "qa", "join"] as const;
const COOKIE = "da_pid";
const MAX_BODY = 4096;
/** CSP for /screen/*: same-origin everything, but any page may frame it (the other pages send frame-ancestors 'none'). */
const SCREEN_CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors *";

/** Room data lives ROOM_TTL_DAYS (default 7) after the last write; the participant cookie lives no longer than that. */
export function ttlDays(env: Env): number {
  return Math.max(1, Number(env.ROOM_TTL_DAYS) || 7);
}
export function cookieMaxAge(env: Env): number {
  return ttlDays(env) * 86_400;
}

/** (Not exported: the main module may only export handlers and classes.) CSP for /privacy: the same strict policy as the other non-screen pages (public/_headers), stated here too because
 *  the Worker serves the page itself (run_worker_first), so it is set even if _headers changes. */
const PAGE_CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'";

export function roomFrom(url: URL, env: Env): string | null {
  const room = (url.searchParams.get("room") || env.DEFAULT_ROOM || "GOLD").trim().toUpperCase();
  return ROOM_RE.test(room) ? room : null;
}

/** Optional allow-list (var ROOM_CODES, comma-separated): strangers cannot create rooms at all. Empty = any code. */
export function roomAllowed(room: string, env: Env): boolean {
  const list = String((env as { ROOM_CODES?: string }).ROOM_CODES ?? "").split(",").map((x) => x.trim().toUpperCase()).filter(Boolean);
  if (!list.length || list.includes("*")) return true;
  const def = (env.DEFAULT_ROOM || "GOLD").trim().toUpperCase();
  return room === def || list.includes(room);
}

/** Paths an audience member writes to: each needs a participant cookie the server issued earlier. */
const AUDIENCE_WRITES = new Set(["/api/vote", "/api/qa", "/api/qa/upvote", "/api/qa/unvote"]);

function readCookie(request: Request, name: string): string | null {
  const header = request.headers.get("Cookie") ?? "";
  for (const part of header.split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return v.join("=");
  }
  return null;
}

function randomId(): string {
  const b = new Uint8Array(16);
  crypto.getRandomValues(b);
  return [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
}

async function tokenMatches(given: string, expected: string): Promise<boolean> {
  const enc = new TextEncoder();
  const [a, b] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(given)),
    crypto.subtle.digest("SHA-256", enc.encode(expected)),
  ]);
  return crypto.subtle.timingSafeEqual(a, b);
}

export async function isAdmin(request: Request, env: Env): Promise<boolean | "disabled"> {
  if (!env.ADMIN_TOKEN) return "disabled";
  const m = /^Bearer\s+(.+)$/i.exec(request.headers.get("Authorization") ?? "");
  return m ? tokenMatches(m[1].trim(), env.ADMIN_TOKEN) : false;
}

function publicOrigin(url: URL, env: Env): string {
  const p = (env.PUBLIC_URL || "").trim().replace(/\/+$/, "");
  return /^https?:\/\//.test(p) ? p : url.origin;
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname;

    // Big-screen widgets: one HTML page, the widget is picked client-side from the path.
    if (path === "/screen" || path.startsWith("/screen/")) {
      const widget = path.split("/")[2] || "join";
      if (!(WIDGETS as readonly string[]).includes(widget)) return problem(404, "unknown widget");
      const asset = await env.ASSETS.fetch(new Request(new URL("/screen-view", url), request));
      const res = new Response(asset.body, asset);
      // Screens are meant to be embedded in the deck from any origin: the Slidev dev server on localhost, the
      // built deck wherever it is hosted, or this worker's own host. Set here rather than relying on _headers.
      res.headers.delete("X-Frame-Options");
      res.headers.set("Content-Security-Policy", SCREEN_CSP);
      return res;
    }

    // Privacy notice: a static page, served through the Worker so its headers are pinned (and testable).
    if (path === "/privacy" || path === "/privacy/" || path === "/privacy.html") {
      const asset = await env.ASSETS.fetch(new Request(new URL("/privacy", url), { method: request.method === "HEAD" ? "HEAD" : "GET" }));
      if (!asset.ok) return asset;
      const res = new Response(asset.body, asset);
      res.headers.set("Content-Security-Policy", PAGE_CSP);
      res.headers.set("X-Frame-Options", "DENY");
      res.headers.set("X-Content-Type-Options", "nosniff");
      res.headers.set("Referrer-Policy", "no-referrer");
      res.headers.set("Cache-Control", "public, max-age=300");
      return res;
    }

    if (!path.startsWith("/api/")) return new Response("Not found", { status: 404 });

    if (path === "/api/health") return json({ ok: true });

    const room = roomFrom(url, env);
    if (!room) return problem(400, "room code must be 3-24 characters A-Z, 0-9 or -");
    if (!roomAllowed(room, env)) return problem(404, "unknown room");

    if (path === "/api/qr.svg") {
      const join = `${publicOrigin(url, env)}/?room=${encodeURIComponent(room)}`;
      return new Response(qrSvg(join, { dark: url.searchParams.get("fg") ?? undefined, light: url.searchParams.get("bg") ?? undefined }), {
        headers: { "Content-Type": "image/svg+xml", "Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff" },
      });
    }
    if (path === "/api/join") return json({ room, url: `${publicOrigin(url, env)}/?room=${encodeURIComponent(room)}` });

    // Writes: same-origin JSON only (blocks CSRF from other sites), bounded body size.
    if (request.method === "POST") {
      const ct = request.headers.get("Content-Type") ?? "";
      if (!ct.toLowerCase().startsWith("application/json")) return problem(415, "send application/json");
      const origin = request.headers.get("Origin");
      if (origin && origin !== url.origin) return problem(403, "cross-origin request refused");
      if (Number(request.headers.get("Content-Length") ?? 0) > MAX_BODY) return problem(413, "request too large");
    }

    const headers = new Headers(request.headers);
    headers.delete("x-admin");
    headers.delete("x-pid");
    headers.delete("x-ip");
    headers.set("x-room", room);
    // per-network write limit in the DO: it hashes the address with a random in-memory key and never stores it.
    // Passed only with audience writes (vote, ask, upvote, remove upvote); reads, websockets and admin calls never
    // send the address to the room.
    if (request.method === "POST" && AUDIENCE_WRITES.has(path)) headers.set("x-ip", request.headers.get("CF-Connecting-IP") ?? "unknown");

    if (path.startsWith("/api/admin")) {
      // the PIN is short: wrong tokens are counted per network and that network is shut out for a while
      const guard = env.ADMIN_GUARD.get(env.ADMIN_GUARD.idFromName("admin-guard"));
      const ip = request.headers.get("CF-Connecting-IP") ?? "unknown";
      const wait = await guard.blockedFor(ip);
      if (wait > 0) return problem(429, `too many wrong admin tokens from this network: try again in ${Math.ceil(wait / 60)} min`, { "Retry-After": String(wait) });
      const ok = await isAdmin(request, env);
      if (ok === "disabled") return problem(503, "admin is disabled: set the ADMIN_TOKEN secret");
      if (!ok) {
        if (request.headers.has("Authorization")) await guard.failed(ip);
        return problem(401, "admin token required", { "WWW-Authenticate": "Bearer" });
      }
      headers.set("x-admin", "1");
    }

    let pid = readCookie(request, COOKIE);
    let setCookie: string | null = null;
    if (!pid || !/^[a-f0-9]{32}$/.test(pid)) {
      pid = randomId();
      const secure = url.protocol === "https:" ? "; Secure" : "";
      setCookie = `${COOKIE}=${pid}; Path=/; Max-Age=${cookieMaxAge(env)}; HttpOnly; SameSite=Lax${secure}`;
      // A write must carry a cookie we issued earlier: otherwise every cookieless request would be a new voter.
      // Hand out the cookie and ask the client to retry (the audience page does, once).
      if (request.method === "POST" && AUDIENCE_WRITES.has(path)) {
        const r = problem(428, "this page needs a cookie to count your vote: allow cookies for this site and reload");
        r.headers.append("Set-Cookie", setCookie);
        return r;
      }
    }
    headers.set("x-pid", await hashPid(pid));

    let body: BodyInit | null = null;
    if (request.method === "POST") {
      const text = await request.text();
      if (text.length > MAX_BODY) return problem(413, "request too large");
      body = text;
    }
    const stub = env.ROOMS.get(env.ROOMS.idFromName(room));
    const res = await stub.fetch(new Request(url.toString(), { method: request.method, headers, body }));
    if (!setCookie || res.status === 101) return res;
    const out = new Response(res.body, res);
    out.headers.append("Set-Cookie", setCookie);
    return out;
  },
} satisfies ExportedHandler<Env>;
