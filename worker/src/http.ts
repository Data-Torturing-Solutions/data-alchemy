// Tiny response helpers shared by the Worker and the Durable Object.
const SECURITY_HEADERS: Record<string, string> = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Cache-Control": "no-store",
};

export function json(body: unknown, status = 200, extra: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...SECURITY_HEADERS, ...extra },
  });
}

export function problem(status: number, error: string, extra: Record<string, string> = {}): Response {
  return json({ ok: false, error }, status, extra);
}

/** Escape text for inclusion in HTML/SVG markup generated on the server. */
export function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

/** The Durable Object only ever sees this hash of the participant cookie, so stored data cannot be replayed as a
 *  cookie. The salt is fixed, so whoever holds a cookie value can find that participant's rows (access / erasure
 *  requests use this: see the `participant_data` and `erase_participant` admin actions and PRIVACY.md). */
export async function hashPid(pid: string, salt = "data-alchemy"): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${salt}:${pid}`));
  return [...new Uint8Array(d)].slice(0, 16).map((x) => x.toString(16).padStart(2, "0")).join("");
}
