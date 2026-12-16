# Privacy data map (developer-facing)

This is the evidence behind the public notice at `/privacy` (`public/privacy.html`). Each row points to the code.
If you change what the Worker collects, how long it keeps it, or the logging settings, update this table **and**
`public/privacy.html` (including its "Last updated" date) in the same change. The tests in
`test/room.test.ts` → `privacy notice and the facts it states` pin the main facts.

Controller: Assize Data Ltd (company 17510115, ICO ZC270117), dataprotection@assizedata.co.uk.
Hosting provider / processor: Cloudflare (Workers, Durable Objects, static assets).

| Data | Where in code | What exactly | Stored? | Retention | Purpose / lawful basis |
|---|---|---|---|---|---|
| Participant cookie `da_pid` | `src/index.ts` `randomId()` (l.51), Set-Cookie (l.155), `cookieMaxAge()` (l.18) | 128-bit random hex id. `Path=/; HttpOnly; SameSite=Lax`, `Secure` on https, host-only (no `Domain`). Set on the first `/api/*` response that lacks a valid one (incl. `GET /api/state`, so on page load). | In the participant's browser only | `Max-Age` = `ROOM_TTL_DAYS` days (7 = 604,800 s) | One vote per person, own votes / "yours" tag, per-person question limit. Strictly necessary (PECR), no consent banner. LI. |
| Hashed participant id | `src/http.ts` `hashPid()` (l.27), `src/index.ts` `x-pid` header (l.164) | SHA-256(`"data-alchemy:" + pid`), first 16 bytes hex, fixed public salt. The raw cookie value never reaches the Durable Object. Pseudonymous, not anonymous: the server links rows back to the browser on every load (`me()`), and anyone holding the cookie value can find that participant's rows (used for access / erasure requests, below). | Yes, DO SQLite: `votes.pid`, `questions.pid`, `upvotes.pid` | Until room deletion | As above. LI. |
| Votes / guesses | `src/room.ts` schema (l.84), `vote()` | `activity`, hashed pid, `choice` or `value`, `updated_at` (ms timestamp of last change) | Yes, DO SQLite | Until room deletion | Count answers, show totals only (`view()` aggregates; the admin view is aggregates too). LI. |
| Questions | `src/room.ts` schema (l.87), `ask()` | `text` (3–280 chars, control/bidi chars stripped), hashed pid, `created_at`, `hidden`, `answered` | Yes, DO SQLite | Until room deletion, or until the presenter deletes it (admin action `delete`: removes the row and its upvotes) | Q&A shown on phones and `/screen/qa`. Recipients: `GET /api/state` needs no auth and `/screen/*` may be framed by any origin, so visible questions are readable by anyone who knows the (public) room code; the notice says so. Hidden questions are shown only in the presenter console (`allQuestions`) and kept until deletion. Free text may contain personal data: the UI warns (index.html `#qa-note`, privacy notice). LI. |
| Upvotes | `src/room.ts` schema (l.91), `upvote()` | `(question, hashed pid)` | Yes, DO SQLite | Until room deletion | One upvote per person per question. LI. |
| Room metadata | `src/room.ts` `meta` table (l.81), `activity_state` (l.82) | room code, revision counter, `first_write` time (for the retention cap), live activity, Q&A open / pre-moderation flags, activity status | Yes, DO SQLite | Until room deletion | Run the session. Not personal data. |
| Client IP (`CF-Connecting-IP`) | `src/index.ts` `x-ip` header (l.136–141); `src/room.ts` `ipKey` (l.65), `ipHash()` (l.157), `ipAllowed()` (l.163), `sweepIpWindow()` (l.174), `scheduleIpSweep()` (l.179) | Passed to the room DO only with audience writes (`POST` vote, ask, upvote, remove upvote: `AUDIENCE_WRITES`); reads, websockets and admin calls never carry it. The DO hashes the IP as SHA-256(random 16-byte per-instance key ‖ IP); the key is generated in memory when the object starts and never stored, so hashes cannot be precomputed from a known IP or linked across instances/rooms. The hash maps to a list of write timestamps in a `Map`. | **No.** Memory only; never written to SQLite, KV or logs (no `console.*` anywhere in `src/`). | Entries older than `IP_WINDOW_MS` (60 s) are swept by a timer that runs every 61 s while anything is held, so an entry is gone ≤ ~2 min after that network's last write; everything goes when the object is evicted. | Per-network abuse limit (`IP_WRITES_PER_MINUTE`, default 240). LI. |
| WebSocket attachment | `src/room.ts` `serializeAttachment({ room })` (l.352) | room code only | Memory with the socket | Socket lifetime | Survive hibernation. Not personal data. Audience count shown on screens is a number only. |
| Presenter token | `public/js/admin.js` (l.5–6, 102–103); `src/index.ts` `isAdmin()` | `ADMIN_TOKEN` secret compared in constant time; the presenter's browser keeps it in `sessionStorage` | Presenter's tab only | Until the tab closes | Admin auth (not audience data). |
| Client IP on wrong admin PINs | `src/index.ts` (`/api/admin` branch); `src/guard.ts` `AdminGuard` | Every `/api/admin` call asks the single `AdminGuard` object whether this address is shut out; a call carrying a wrong token is counted. The guard hashes the IP as HMAC-SHA-256 with a random 32-byte key generated in memory and never stored, and keeps `{fails, since}` per hash in a `Map`. After 5 wrong tokens in 15 minutes, admin calls from that address get 429 until the 15 minutes are up. | **No.** Memory only; never written to SQLite, KV or logs. | 15 minutes after that address's first wrong token in the window; everything goes when the object is evicted. | Protects the short admin PIN from guessing. LI. |
| Request logs (Workers Logs) | `wrangler.jsonc` `"observability": { "enabled": false }` (l.49) | **Off**: Cloudflare stores no invocation logs (URL, headers, IP) for this Worker. Live debugging: `npx wrangler tail` (streamed, not stored). If turned on: Free plan retains 3 days, Paid 7 days (Cloudflare docs, Workers Logs pricing) and the notice must say so. | No | n/a | n/a |
| Analytics / third parties | `public/_headers` CSP `default-src 'self'`; `PAGE_CSP` in `src/index.ts` for `/privacy` | No analytics, ads, trackers, font CDNs or external scripts; fonts and QR are first-party. The Cloudflare dashboard's built-in Worker metrics are aggregate counts. **Operator check:** keep Cloudflare Web Analytics / Zaraz / automatic RUM injection **off** for `devdottalk.assizedata.co.uk` on the zone, or update the notice. | — | — | — |
| Cloudflare edge processing | platform | Cloudflare processes request metadata (IP, user agent, etc.) to deliver and protect the service, as hosting provider. | Cloudflare | Per Cloudflare's terms | Disclosed in the notice ("Who else handles it"). |
| Room storage location | `src/index.ts` `env.ROOMS.idFromName(room)` (l.172), no jurisdiction restriction | A Durable Object is placed near its first request, so room data may be stored outside the UK (incl. the US). | Cloudflare | — | Notice states this and the transfer safeguard Assize relies on (UK adequacy regulations incl. the UK Extension to the DPF, or the IDTA Addendum), pointing to "International transfers" in the full notice. Restricting to `jurisdiction("eu")` would change every room's id. |

## Room deletion (retention)

- `src/room.ts` `changed()` (l.128–144): every write (participant or admin) sets the DO alarm to
  `min(now + ROOM_TTL_DAYS, first_write + ROOM_MAX_DAYS)` (defaults 7 and 14 days, `wrangler.jsonc` l.35 and l.38).
  `first_write` is recorded in `meta` on the first write and survives `reset_all`, so neither a stream of writes from
  strangers (the default room code GOLD is public and Q&A is open by default) nor a reset can keep old data alive past
  the cap. To save writes it moves the alarm only when it is more than an hour stale (or later than the cap), so
  deletion happens between 7 days − 1 h and 7 days after the last write, and never later than 14 days after the first.
- `alarm()` (l.147–153) closes sockets and calls `storage.deleteAll()`: all tables, rows, `first_write` and the schema go.
- A room that is only read never creates tables or an alarm (test: "reading a room never creates storage").
- `reset` / `reset_all` admin actions delete votes / everything earlier on demand; `delete` removes one question and
  its upvotes (console button "Delete"). `hide` only hides: the row stays until room deletion.

## Access and erasure requests

Rows are stored against the hashed cookie id, so a participant who sends the room code and their `da_pid` cookie value
can be found. With the presenter token (`src/room.ts` `adminAction()`, l.455–471):

```sh
curl -s -X POST "https://devdottalk.assizedata.co.uk/api/admin/action?room=GOLD" -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" -d '{"action":"participant_data","cookie":"<32 hex chars>"}'   # copy (read-only)
# same with "erase_participant": deletes their votes, upvotes, questions and the upvotes on those questions
```

Erasure does not extend the room's life (it does not call `changed()`). A question can also be found by its wording in
the console and removed with "Delete".
- Cloudflare's SQLite-backed Durable Objects keep a point-in-time-recovery history for 30 days
  (Cloudflare docs, "PITR API"). The Worker never calls the PITR API; the notice discloses the 30 days.

## Things that would change the notice

- Turning on `observability` / Workers Logs or Logpush, adding `console.log` of request data.
- Adding analytics, a font CDN, embeds, or any third-party script (the CSP would also need changing).
- Changing `ROOM_TTL_DAYS` (also changes the cookie lifetime; a test pins 7) or `ROOM_MAX_DAYS` (a test pins 14).
- Restricting or moving where Durable Objects are stored (the transfers paragraph).
- Asking for names, emails or logins.
