---
theme: default
title: "Data Alchemy: Turning Lead into Gold"
info: |
  30-minute talk by Rose Traviss. Open UK data (Companies House and FSA food hygiene ratings) turned
  into clean, linked, tested tables on one laptop.
  Every figure in this deck comes from the pipeline in this repository (deck/figures.json).
author: Rose Traviss
colorSchema: dark
aspectRatio: 16/9
canvasWidth: 980
favicon: /assize-logo.svg
fonts:
  # Jost is bundled from npm (@fontsource-variable/jost, imported in styles/index.css): works offline
  provider: none
  sans: Jost Variable, Jost, Century Gothic, Avenir Next, system-ui, sans-serif
  mono: JetBrains Mono, Fira Code, Menlo, Consolas, monospace
highlighter: shiki
lineNumbers: false
drawings:
  persist: false
transition: none
mdc: false
exportFilename: data-alchemy
download: false
layout: cover
class: cover
brand: large
---

# Data Alchemy

## Turning lead into gold

<p class="cover-byline"><strong>Rose Traviss</strong> &middot; Assize Data</p>

<img src="/img/opus.png" alt="Nigredo, Albedo, Citrinitas, Rubedo, Assay" style="width:66%;margin-top:1.6rem" />

<div class="cover-brand assize-lockup"><img src="/assize-logo-dark.svg" alt="Assize Data logo" /><div><div class="wordmark">Assize Data</div><div class="tagline">Data analysis for the UK legal sector, built on primary sources.</div></div></div>

<div class="cite">Open UK data under the Open Government Licence v3.0 &middot; data fetched %{fetched_on} &middot; every number on these slides comes from the pipeline in the repo &middot; talk &copy; 2026 Rose Traviss, CC BY-NC 4.0 &middot; code MIT</div>

<!--
[0:00, 30 s] Hello. This talk is about the unglamorous part of working with public data: getting it from the shape it arrives in to tables you'd trust.

The alchemists had four stages for turning lead into gold. Nigredo, the blackening. Albedo, the whitening. Citrinitas, the yellowing. Rubedo, the reddening. I've borrowed them for four stages of a data pipeline, and added a fifth that alchemists would have hated: the assay, where you test whether you actually made gold.

Everything is real: Dorset, fetched on %{fetched_on}, all open data under the OGL. The code is public, link at the end.
-->

---
class: speaker
brand: large
---

<div class="speaker-grid">
<div class="speaker-side">
<div class="monogram" aria-hidden="true">RT</div>
<div class="assize-lockup"><img src="/assize-logo-dark.svg" alt="Assize Data logo" /><div><div class="wordmark">Assize Data</div></div></div>
</div>
<div>

# Rose Traviss

<p class="speaker-role">Founder and Director, Assize Data <span class="pronouns">she/her</span></p>

- Founded Assize Data in 2026: data analysis for the UK legal sector, built on primary sources
- Edits the Assize News publications and writes the research, working from registers, statistics and legislation
- Cloud engineer by background: AWS, Python, Terraform and database automation in UK financial services
- Technology Degree Apprenticeship graduate, University of Exeter
- Usually found climbing or out hiking

<p class="speaker-links">assizedata.co.uk &middot; rosetraviss.uk &middot; linkedin.com/in/rose-traviss</p>

</div>
</div>

<!--
[0:30, 30 s] I'm Rose. I founded Assize Data this year: we do data analysis for the UK legal sector, and we build it on primary sources. I edit the Assize News publications and write the research, which means a lot of time in registers, statistics and legislation.

Before that I was a cloud engineer in UK financial services: AWS, Python, Terraform, automating databases. And when I'm not at a keyboard I'm climbing or out hiking.

Why this talk: building on primary sources means the raw material always arrives as lead. Today is how we turn it into something you can trust.
-->

---
---

# Join in: get your phone out

Three ways to join in: a poll, a guess, and Q&A.

<WorkerScreen widget="join" height="400px">
<div class="join-fallback">
<JoinQR :size="230" />
<p>No login, no name, no email. An anonymous cookie, one vote per activity, and the room is deleted 7 days after the talk.</p>
</div>
</WorkerScreen>

<!--
[1:00, 60 s] Scan the code. No login, nothing personal stored: an anonymous cookie id, hashed on the server. Room data deletes itself 7 days later.

While people join: the audience app is one Cloudflare Worker with a Durable Object per room. It's in the repo under worker/.

PRESENTER: open /admin on the laptop (token in password manager). Check connected count on the screen. If the screen says "offline", carry on; the QR still works if the phones have signal.
-->

---
layout: two-cols-header
stage: nigredo
---

# The lead: what public data really looks like

Dorset, two publishers. All of it is free, all of it is useful, and none of it agrees on anything.

::left::

### Companies House bulk CSV

- %{ch_scanned} companies in %{ch_parts} zip files; %{ch_kept} have a DT or BH registered office
- header names with leading spaces: `" CompanyNumber"`
- dates as `21/11/2003`; SIC codes as `"56101 - Licensed restaurants"`
- the address is five free-text fields that nobody checks

### FSA hygiene `RatingValue`

`5` &times; %{fsa_rating_5} &middot; `Exempt` &times; %{fsa_rating_exempt} &middot; `AwaitingInspection` &times; %{fsa_rating_awaitinginspection} &middot; no postcode: %{fsa_no_postcode}

::right::

### Companies House `RegAddress.County`

| as typed | rows |
|---|---:|
| `DORSET` | %{county_dorset} |
| `HAMPSHIRE` / `HANTS` | %{county_hampshire} / %{county_hants} |
| `BOURNEMOUTH` (a town) | %{county_bournemouth} |
| `SELECT` (a web-form placeholder) | %{county_select} |
| `DOREST` | %{county_dorest} |

<div class="cite">Counts from the committed snapshot (data/silver). Sources: Companies House BasicCompanyData %{ch_product_date}, FSA FHRS open data. OGL v3.0.</div>

<!--
[2:00, 60 s] This is the lead, straight from the snapshot. Two publishers, both free, both useful.

Companies House publishes the whole register as a bulk CSV: %{ch_scanned} companies in %{ch_parts} zips. %{ch_kept} of them have a Dorset-area registered office. The header names have leading spaces, the dates are day-first, and the address is five free-text fields that nobody validates.

The county field shows it: %{county_dorest} companies are in "DOREST". %{county_select} are in "SELECT", the placeholder from a web form dropdown.

FSA food hygiene: the rating field mixes numbers and words, and %{fsa_no_postcode} establishments have no postcode at all, mostly mobile caterers and home businesses.
-->

---
stage: nigredo
---

# The lead, part two: same thing, many names

<div class="da-cols">
<div>

### one company, two publishers

| FSA food hygiene | Companies House |
|---|---|
| %{np1_fsa} | %{np1_ch} |
| %{np2_fsa} | %{np2_ch} |
| %{np3_fsa} | %{np3_ch} |
| %{np4_fsa} | %{np4_ch} |
| %{np5_fsa} | %{np5_ch} |

</div>
<div>

### one building, %{office1_n} companies

- %{office1_n} companies give `%{office1_line1}`, %{office1_pc}, as their registered office
- each one typed the address itself: how many ways? You'll guess in a few minutes
- even the town is free text at that one postcode: %{towns}

No shared ID between the two registers: FHRSID vs company number.

</div>
</div>

<div class="cite">Name pairs share a postcode in the snapshot. Sources: FSA FHRS; Companies House BasicCompanyData %{ch_product_date}. OGL v3.0.</div>

<!--
[3:00, 60 s] The same business, spelled by two publishers: Ltd vs LIMITED, ampersands, brackets, a curly apostrophe. There is no common key between the food hygiene register and the company register, so joining them is a matching problem, not a join.

And addresses are worse. One office building near Poole is the registered office of %{office1_n} companies. Each of them typed that address into a form. Hold that thought: you'll guess how many ways they wrote it.

Even the post town at that single postcode comes in several spellings.
-->

---
stage: nigredo
---

# Poll: which lead costs you the most?

<WorkerScreen widget="poll" height="420px">
<PollFallback id="messy-format" />
</WorkerScreen>

<!--
[4:00, 45 s] Quick poll while we're on the lead. Which one costs you the most time?

PRESENTER: /admin, Go live on poll:messy-format. Give it 30 seconds. Read out the top answer. Close.

If the worker is down: hands up for each option.
-->

---
stage: nigredo
---

# The opus: four stages and an assay

<img src="/img/opus.png" alt="Nigredo, Albedo, Citrinitas, Rubedo, Assay" style="width:88%;margin:.4rem auto 1rem" />

| stage | what it means here | code |
|---|---|---|
| **Nigredo** | fetch politely (bulk, API or scrape) into an immutable landing zone you can replay | `src/alchemy/nigredo/` |
| **Albedo** | normalise names, addresses, postcodes and dates | `src/alchemy/albedo/` |
| **Citrinitas** | link records across sources with no common ID | `src/alchemy/citrinitas/` |
| **Rubedo** | Parquet, Apache Iceberg, DuckDB and dbt on one laptop | `src/alchemy/rubedo/`, `dbt/` |
| **Assay** | test our numbers against the publishers' own counts and hand-labelled links | `src/alchemy/assay/` |

<!--
[4:45, 30 s] Here's the whole recipe. Each stage is a folder in the repo and a make target, and it all replays offline from a committed snapshot, so you can run exactly what I'm about to show.

Each stage removes one kind of impurity; the assay at the end tells you whether you made gold or just yellow lead.
-->

---
layout: two-cols-header
stage: nigredo
class: why-now
---

# Why now: DuckDB went mainstream

::left::

- **26 Aug 2026:** AWS agrees to acquire DuckLabs, the Amsterdam company behind DuckDB. DuckDB itself stays MIT-licensed, under the independent DuckDB Foundation.
- **1 Dec 2026, re:Invent:** Amazon Athena powered by DuckDB (preview; GA planned 2027), the first AWS analytics service built on DuckDB. DuckDB is coming to EMR and built into Redshift.
- AWS: "DuckDB SQL is also becoming the universal language for AWS analytics."
- **DuckDB Scales:** an extension to scale DuckDB out beyond 100 TB. In Athena first; open-source release planned H1 2027.
- **Keynote:** Hannes Mühleisen queried 3 billion rows of boat-tracking data on a MacBook in about two seconds.

::right::

### How I first heard of it

MotherDuck at Big Data LDN 2026, Olympia, 23&ndash;24 Sept

<EventPhoto src="/img/events/bigdataldn-2026-motherduck.jpg" alt="Big Data LDN 2026 exhibition hall at Olympia: the MotherDuck stand bottom centre, the event banner top right" label="Big Data LDN 2026, Olympia" caption="Photo: Rose Traviss" crop="0.25,0.27,0.95,0.985" />

::bottom::

<p class="punchline">The engine this demo runs on a laptop is the engine AWS now runs Athena on.</p>

<div class="cite">Sources: aboutamazon.com/news/company-news/aws-ducklabs (26 Aug 2026); aboutamazon.com, re:Invent 2026 news; duckdb.org/2026/12/01/duckdb-scales.html; TechTarget, 3 Dec 2026.</div>

<!--
[5:15, 45 s] Why DuckDB, and why now? I first heard of it in September at Big Data LDN, at Olympia, at the MotherDuck stand. That's my photo: the stand is bottom centre.

Since then it has gone mainstream. In August AWS agreed to acquire DuckLabs, the Amsterdam company behind DuckDB. At re:Invent on 1 December, Athena powered by DuckDB went into preview: the first AWS analytics service built on it.

The bit that matters for this talk: DuckDB itself stays MIT-licensed, under the independent DuckDB Foundation. So the free laptop stack you're about to see is unaffected, whoever employs the team. Two honest caveats: Athena on DuckDB is still a preview, and the scale-out extension, DuckDB Scales, isn't open source yet; that's planned for the first half of 2027.

(If ahead: in the keynote Hannes Mühleisen queried three billion rows on a MacBook in about two seconds.)
-->

---
layout: two-cols-header
stage: nigredo
---

# Postgres is OLTP. This talk is OLAP.

Same SQL, opposite jobs.

::left::

| | **OLTP**: Postgres, MySQL | **OLAP**: DuckDB, Athena |
|---|---|---|
| one query touches | a few rows, by key | millions of rows, few columns |
| typical work | insert an order, update a balance | count companies per postcode |
| stored as | rows | columns |
| load | many small concurrent writes | few big reads, batch loads |
| in this talk | each audience room (SQLite) | the whole pipeline |

### ACID: one transaction, one database

**A**tomic: all of it or none. **C**onsistent: constraints hold before and after. **I**solated: no one sees half-done work. **D**urable: committed means it survives a crash.

::right::

### CAP: once data lives on more than one machine

The network *will* split. While it is split, each node must pick one:

- **Consistency**: refuse to answer until it can be sure. Postgres with a synchronous replica, Spanner, a Cloudflare Durable Object.
- **Availability**: answer now, maybe with stale data. Async read replicas, Cassandra, DynamoDB's default reads.

Partition tolerance isn't optional, so the real choice is C or A.

::bottom::

<p class="punchline">DuckDB is ACID too, but it lives in one process, so CAP never comes up. Iceberg commits by swapping one pointer in the catalog.</p>

<!--
[6:00, 75 s] A detour for anyone who lives in Postgres. Postgres, MySQL, SQL Server are OLTP: online transaction processing. Lots of small reads and writes by key: insert this order, update that balance. They store rows together because you usually want the whole row.

What this talk does is OLAP: analytics. A few big queries that scan millions of rows but only a handful of columns. That's why the tools here store columns together.

ACID is the promise an OLTP database makes about one transaction: all or nothing, constraints hold, concurrent transactions don't see each other's half-finished work, and a commit survives a crash.

CAP is what happens when you spread data over several machines. Networks partition; it isn't optional. During a partition a node either refuses to answer until it's sure (consistency) or answers with what it has (availability). Postgres with a synchronous replica picks consistency: the primary waits. Cassandra and DynamoDB's default reads pick availability. The audience app you voted on picks consistency: each room is one Durable Object in one place.

Our stack mostly dodges CAP: DuckDB runs in one process, and Iceberg makes a commit atomic by swapping one pointer in the catalog.
-->

---
layout: two-cols-header
class: tech-aside
stage: nigredo
---

# Aside: DuckDB

An analytical database that runs inside your program. SQL straight over files, no server.

::left::

### what

- in-process like SQLite, but columnar and vectorised (OLAP)
- reads Parquet, CSV, JSON and Iceberg in place
- MIT licence; `pip install duckdb`

### why here

- no database server to run: the whole pipeline fits a laptop
- Splink and dbt both run on it
- query a file without loading it first

::right::

### demo

```sql
-- no server, no CREATE TABLE, no load step
select postcode, count(*) as companies
from 'data/silver/ch_companies.parquet'
group by all
order by companies desc
limit 3;
-- %{office1_pc}  %{office1_n}
-- %{office2_pc}  %{office2_n}
-- %{office3_pc}  %{office3_n}
```

<!--
[7:15, 45 s] Aside one of four, same format each time: what it is, why it's here, a tiny demo.

DuckDB is SQLite for analytics: a library inside your process, no server, but columnar and vectorised. It reads Parquet, CSV and Iceberg where they sit.

The demo: one select over a Parquet file from the silver layer. No CREATE TABLE, no load. That's the whole reason the pipeline runs on a laptop. (Try it: `make explore`, then paste the query; run from the repo root.)
-->

---
layout: two-cols-header
stage: nigredo
---

# The stack on a laptop

Measured on a clean replay pinned to %{bench_cpus} CPUs (%{bench_platform}, %{bench_date}):

::left::

<div class="big">%{bench_seconds}</div>
<p>end to end: snapshot &rarr; silver &rarr; gold &rarr; Iceberg &rarr; assay</p>
<div class="big">%{bench_peak_mb}</div>
<p>peak memory of the largest process</p>
<div class="big">%{bench_disk_mb}</div>
<p>on disk, all layers; the committed snapshot is %{snapshot_mb}</p>

::right::

| piece | licence | cost to us |
|---|---|---|
| Python + uv | PSF / MIT, Apache-2.0 | £0 |
| DuckDB | MIT | £0 |
| dbt-core + dbt-duckdb | Apache-2.0 | £0 |
| Apache Iceberg (pyiceberg) | Apache-2.0 | £0 |
| Splink | MIT | £0 |
| Slidev (this deck) | MIT | £0 |
| audience app | Cloudflare Workers Free plan | £0 |

<p class="small muted">It fits a 2 vCPU / 4 GB VM. The only bill is the laptop you already have.</p>

<!--
[8:00, 45 s] For whoever signs the invoices: the whole pipeline, from the committed snapshot to tested gold tables, took %{bench_seconds} on two CPUs with a peak of %{bench_peak_mb}. Every layer of data together is %{bench_disk_mb}.

Everything in the stack is open source. I'm not quoting a cloud warehouse price: I didn't measure one. If your data fits on a laptop, start here and move to a warehouse when you outgrow it, because Parquet and Iceberg are open formats.

(Numbers refresh with `make deck-benchmark`; see the runbook.)
-->

---
layout: section
class: nigredo
stage: nigredo
---

<div class="glyph">&#x2644;</div>

# Nigredo

Fetch politely. Land it raw. Never touch it again. Replay forever.

<!--
[8:45, 15 s] Nigredo: the blackening. Breaking the material down. For us: getting the data off the web and into a landing zone we never modify.
-->

---
stage: nigredo
class: acquire
---

# Three ways to get the data: bulk, API, scrape

| | **bulk download** | **API lookups** | **scraping** |
|---|---|---|---|
| you get | the whole dataset, one file per release | one record per request | whatever the page shows |
| fresh | per release: CH monthly, FSA as councils publish | live | live |
| cost here | %{ch_parts} zips, scanned once: %{ch_kept} rows kept | at %{ch_api_rate}: about %{ch_api_hours} for Dorset, %{ch_api_days} for the register | a request and a parser per page |
| breaks when | the file layout changes (rare, announced) | keys, quotas or pagination change | anyone redesigns the page |
| rules | open licence, stated | API key, licence, rate limit | robots.txt and terms first |
| **here** | CH BasicCompanyData; FSA's XML file per council | FSA `/Authorities/{id}`: file URL, row count, publish date | the CH download page, to find this month's zip names |

<p class="punchline">Bulk first. An API to find and check the bulk. Scrape only what has no other door.</p>

<!--
[9:00, 90 s] Before any code: how do you get the data at all? Three ways, and they're not equal.

Bulk download: the publisher gives you the whole thing as a file per release. Companies House does this monthly, %{ch_parts} zips. You get everything, it's cheap per record, and it changes shape rarely. It's only as fresh as the last release.

API lookups: one record per request, live. Great for checking one company. Terrible for a whole register: at the documented %{ch_api_rate}, the Dorset companies alone would take about %{ch_api_hours}, the full register about %{ch_api_days}. Bulk did it in one pass.

Scraping: whatever the page shows, and it breaks when someone redesigns it. Read robots.txt and the terms first.

We use all three, each for what it's good at. FSA: an API call per council tells us the file URL, how many rows it should have and when it was published, then we download the file. Companies House: the bulk zips. And the one thing we scrape is the download page itself, to find this month's file names, because there's no API for that.
-->

---
layout: two-cols-header
stage: nigredo
---

# Polite clients, however you fetch

::left::

```python
# src/alchemy/nigredo/polite.py (abridged)
UA = "data-alchemy-demo/0.1.0 (+https://github.com/...)"
RETRY, MAX = (429, 500, 502, 503, 504), 5

def _send(self, method, url, **kw):
    if not self.allowed(url):         # robots.txt
        raise RobotsDisallowed(url)
    host = urlsplit(url).hostname
    for attempt in count():
        self.limiter.wait(host)       # per-host rate
        resp = self._client.request(method, url, **kw)
        code = resp.status_code
        if code < 300 or code == 304:
            return resp
        if code not in RETRY or attempt >= MAX:
            raise HTTPStatusError(url, code)
        ra = resp.headers.get("retry-after")
        self.sleep(backoff(attempt, ra))
```

::right::

- a descriptive **User-Agent** with a link, no personal email
- **robots.txt** honoured (incl. Crawl-delay)
- **per-host rate limits** in `alchemy.toml`: Companies House downloads at 1/s, the FSA API at 2/s
- **retries** with exponential backoff and jitter; **Retry-After** wins
- **conditional GET** (ETag / If-Modified-Since) + on-disk cache: an unchanged zip is a `304 Not Modified`, not a download
- each Companies House zip is streamed to a temp file, filtered to DT/BH and deleted: we keep %{ch_raw_mb} of CSV

<div class="cite">Budgets: alchemy.toml [http.rate_per_s]. Tests: tests/test_nigredo_polite.py (429 + Retry-After, 304, robots.txt).</div>

<!--
[10:30, 60 s] Whichever way you fetch, be a polite client, not a for-loop with requests.get.

Identify yourself with a User-Agent that links to the repo. Never a personal email. Check robots.txt. Rate-limit per host: one download a second from Companies House, two calls a second to the FSA API. Retry on 429 and 5xx with backoff and jitter, and if the server sends Retry-After, do what it says.

Conditional GET: send the ETag back; if the month's zip hasn't changed you get a 304 and download nothing. That's the cheapest request there is.

And we don't keep what we don't need: each zip is streamed, filtered to Dorset postcodes and thrown away. %{ch_raw_mb} of CSV is what lands.
-->

---
stage: nigredo
---

# Land it raw, with a manifest, and replay

<div class="da-wideleft">
<div>

```text
data/raw/<source>/<run_id>/<file>          # read-only, as fetched
data/raw/<source>/manifest.jsonl           # one line per file
data/snapshot/  (committed, gzipped, %{snapshot_mb})
```

```json
{"run_id": "%{fetched_run_fsa}", "source": "fsa",
 "url": "https://ratings.food.gov.uk/.../FHRS085en-GB.xml",
 "fetched_at": "%{fetched_at_fsa}", "status": 200,
 "sha256": "%{sha_fsa}", "bytes": %{bytes_fsa},
 "etag": "%{etag_fsa}", "kind": "establishments_xml",
 "rows": %{rows_fsa_xml}}
```

</div>
<div>

| source | landed |
|---|---:|
| Companies House rows scanned (%{ch_parts} zips) | %{ch_scanned} |
| Companies House rows kept (DT/BH) | %{ch_kept} |
| FSA councils (API record + XML file) | %{fsa_auth_n} |
| FSA establishments | %{rows_fsa_establishments} |
| CH download page (scraped) | 1 |

**%{snapshot_files} files, %{snapshot_mb} gzipped** (budget %{snapshot_budget_mb}), committed to git.

</div>
</div>

<LiveDemo cmd="make replay" rec="replay" note="~%{bench_seconds}: snapshot -> raw -> silver -> gold -> assay" />

<!--
[11:30, 75 s] Every file lands read-only under the source and a run id, and gets a manifest line: URL, time, status, sha256, size, ETag. Downstream stages only read the landing zone, never the network.

The snapshot of the real run is committed: %{snapshot_files} files, %{snapshot_mb} gzipped. That's what makes this replayable on a train, on a conference wifi, or in five years when the API has changed.

LIVE DEMO: in the terminal, `make replay`. It takes about %{bench_seconds}. Talk over it: nigredo restores the snapshot and verifies hashes, then albedo, citrinitas, rubedo, the assay.

FALLBACK if the command fails: show reports/example/assay.md, which is the committed output of the same run.
-->

---
layout: section
class: albedo
stage: albedo
---

<div class="glyph">&#x263D;</div>

# Albedo

Wash it: one way to write a name, an address, a postcode, a date.

<!--
[12:45, 15 s] Albedo, the whitening. Washing. Here it means normalising: one representation for each kind of value.
-->

---
stage: albedo
---

# Guess: one building, how many ways to write it?

<WorkerScreen widget="assay" height="420px">
<AssayFallback id="a2" />
</WorkerScreen>

<!--
[13:00, 60 s] Back to that building near Poole. %{office1_n} companies give it as their registered office, and every one of them typed the address into a form. How many different ways is the first line of the address written?

PRESENTER: /admin, Go live assay:a2, give 30 seconds, Reveal. The answer is %{spellings} different first lines. Even ignoring case, punctuation and spacing it's still %{spellings_squashed}. Comment on the crowd median.
-->

---
layout: two-cols-header
stage: albedo
---

# One building, %{spellings} spellings

::left::

| first address line at %{office1_pc}, as filed | companies |
|---|---:|
| `%{sp1}` | %{sp1_n} |
| `%{sp2}` | %{sp2_n} |
| `%{sp3}` | %{sp3_n} |
| `%{sp4}` | %{sp4_n} |
| `%{sp5}` | %{sp5_n} |
| `%{sp6}` | %{sp6_n} |

%{sp_once} of the %{spellings} spellings are used by one company only, e.g. `%{sp_typo}`.

::right::

### what normalising fixes, and what it can't

- upper case, drop punctuation, squash spaces: %{spellings} &rarr; %{spellings_squashed}
- still different: house name or unit number, road included or not, a typo in the road
- the post town too: %{towns}

### so don't match on address text

Key on **postcode + building number**. And a postcode shared by %{office1_n} companies is weak evidence that two of them are the same business.

<div class="cite">data/silver/ch_companies.parquet, Companies House BasicCompanyData %{ch_product_date}. src/alchemy/albedo/addresses.py.</div>

<!--
[14:00, 75 s] Here they are. The most popular spelling is used by %{sp1_n} companies; then it falls away fast, and %{sp_once} spellings are used by exactly one company. Typos in the road name, the house name with or without the unit number, the town or not.

Normalising does what it can: upper case, drop punctuation, squash spaces. That takes %{spellings} down to %{spellings_squashed}. The rest are genuinely different strings for the same place.

So the lesson for matching: don't compare address text. Key on postcode plus building number. And remember that a postcode shared by thousands of companies tells you very little: we'll use that in Citrinitas.
-->

---
stage: albedo
---

# Albedo: before and after

<div class="da-cols">
<div>

### names (FSA and Companies House)

| raw | normalised |
|---|---|
| %{np2_fsa} / %{np2_ch} | %{np2_norm} |
| %{np3_fsa} / %{np3_ch} | %{np3_norm} |
| %{np4_fsa} / %{np4_ch} | %{np4_norm} |
| %{np5_fsa} / %{np5_ch} | %{np5_norm} |

Upper case, strip the legal form (LTD = LIMITED), `&` and punctuation out, curly quotes folded, "t/a" split into trading names.

</div>
<div>

### addresses and counties

| raw | normalised |
|---|---|
| `DOREST` (%{county_dorest} rows) | `DORSET` |
| `DORSET,` | `DORSET` |
| `HANTS` (%{county_hants} rows) | `HAMPSHIRE` |
| `SELECT` (%{county_select} rows) | null |
| `bh1 1aa`, `BH11AA` | `BH1 1AA` + area / district / sector |

Postcodes are validated, never guessed: invalid ones keep the raw value and a `postcode_issue` reason. Dates: CH `21/11/2003` and FSA `2024-03-14` both become `DATE`.

</div>
</div>

<div class="cite">src/alchemy/albedo/names.py, addresses.py. Silver: %{rows_fsa_establishments} FSA establishments, %{rows_ch_companies} companies (data/silver/*.parquet).</div>

<!--
[15:15, 60 s] Before and after, from the real silver tables.

Names: normalise case, drop the legal form, drop punctuation and ampersands, fold curly quotes. After that, the pairs from the lead slide are equal strings. But note: normalisation alone doesn't link them, it just makes the comparison fair. Linking is the next stage.

Addresses: fold county typos, map HANTS to HAMPSHIRE, null the SELECT placeholder, and parse postcodes into area, district and sector, which we'll use for blocking in Citrinitas.

Rule I stick to: never guess. An invalid postcode keeps its raw value and gets a reason column.
-->

---
layout: two-cols-header
class: tech-aside
stage: albedo
---

# Aside: Parquet

An open, columnar file format. Typed, compressed, and it carries its own schema.

::left::

### what

- each column stored together and compressed on its own
- the schema and types are inside the file
- per-column min/max statistics, so readers skip what they don't need

### why here

- every layer after landing is Parquet: silver, gold, and Iceberg's data files
- the same %{ch_kept} companies: CSV %{ch_csv_mb}, Parquet %{ch_parquet_mb}
- dates stay dates and lists stay lists between stages

::right::

### demo

```sql
-- the schema travels with the file
describe from 'data/silver/ch_companies.parquet';
-- %{ch_columns} typed columns, e.g. incorporation_date DATE,
-- sic_codes VARCHAR[]

-- min/max per column: a query for 2027 skips this file
select stats_min, stats_max
from parquet_metadata('data/silver/ch_companies.parquet')
where path_in_schema = 'incorporation_date';
-- %{inc_min} | %{inc_max}
```

<!--
[16:15, 45 s] Aside two: Parquet. Albedo writes everything as Parquet, so this is a good moment.

It's a columnar file: each column stored and compressed together, the schema inside the file, and min/max statistics for each column.

Why it matters here: the same %{ch_kept} companies are %{ch_csv_mb} as the CSV we landed and %{ch_parquet_mb} as Parquet. Types survive between stages, so nobody re-parses dates, and SIC codes stay a list. And a reader looking for companies incorporated in 2027 can see from the stats that this file stops at %{inc_max} and skip it.
-->

---
layout: section
class: citrinitas
stage: citrinitas
---

<div class="glyph">&#x2641;</div>

# Citrinitas

Find the same thing under different names, with no common ID.

<!--
[17:00, 15 s] Citrinitas, the yellowing. The dawning. For us: working out which records are the same real-world thing.
-->

---
layout: two-cols-header
stage: citrinitas
---

# Step 1: block, don't join

::left::

### why not join on name and address?

- no shared ID; Albedo makes names comparable, not equal
- one building is written %{spellings} ways
- a company's registered office is often its accountant, not the café

### compare every pair instead?

%{rows_fsa_establishments} x %{rows_ch_companies} = **%{all_pairs}** pairs.

::right::

```python
# src/alchemy/citrinitas/link.py
blocking_rules_to_generate_predictions=[
    block_on("postcode"),
    block_on("name"),
    block_on("postcode_sector", "first_token"),
]
```

Only pairs that share a postcode, **or** a normalised name, **or** a postcode sector and first word are scored:

<div class="big">%{scored_pairs}</div>
<p>candidate pairs, about 1 in %{pairs_ratio} of all pairs, scored in %{link_seconds}</p>

<!--
[17:15, 60 s] Why not just join? There's no shared ID, the names differ, and the addresses, as you've seen, come in hundreds of spellings. And the registered office is often the accountant, not the café.

Comparing every pair would be %{all_pairs} comparisons. Blocking says: only compare records that share something cheap. Same postcode, or same normalised name, or same postcode sector and first word. That's %{scored_pairs} candidate pairs. The art is choosing blocking rules that don't throw away true matches: name-only blocking is there because of the accountant problem.
-->

---
layout: two-cols-header
stage: citrinitas
---

# Step 2: score each pair (Fellegi-Sunter, with Splink)

::left::

For each comparison, how likely is this agreement among **true matches** (m) vs **random pairs** (u)?

| comparison level | m | u | weight log2(m/u) |
|---|---:|---:|---:|
| exact normalised name | %{m_name_exact} | %{u_name_exact} | %{w_name_exact} |
| exact postcode | %{m_pc_exact} | %{u_pc_exact} | %{w_pc_exact} |

Weights add up across name, postcode and house number; the total becomes a match probability.

::right::

- **u** is estimated from the data: random pairs sampled from the two tables
- **m** was set by judgement: EM gave poor parameters on this data (documented, not hidden)
- name levels: exact, equal ignoring spaces, all tokens contained, edit similarity >= 0.85, token Jaccard >= 0.5
- postcode levels: exact, sector, district
- term-frequency adjustment on postcode: sharing %{office1_pc} with %{office1_n} companies means far less than sharing a quiet postcode

<div class="cite">Parameters from data/silver/_citrinitas.json. Splink (MIT) on DuckDB.</div>

<!--
[18:15, 75 s] Scoring. The classic Fellegi-Sunter model, via Splink running on DuckDB.

For each comparison level, m is the probability of that agreement if the pair is a true match, u if it's a random pair. An exact name match is very rare among random pairs, so it carries a big weight, about %{w_name_exact} bits. A shared postcode, about %{w_pc_exact}.

Honesty point: u came from the data. m I set by judgement because the unsupervised EM estimate was poor on this data. That's written down in the code and the report. Don't hide parameter choices.
-->

---
stage: citrinitas
---

# Step 3: pick a threshold, then measure it

<div class="da-cols">
<div>

### holdout labels (%{holdout_labelled_pairs} pairs, never used for tuning)

| threshold | precision | recall | found | re-weighted recall |
|---:|---:|---:|---:|---:|
| 0.1 | %{sweep_01_p} | %{sweep_01_r} | %{sweep_01_tp} of %{holdout_pos} | %{sweep_01_wr} |
| 0.3 | %{sweep_03_p} | %{sweep_03_r} | %{sweep_03_tp} of %{holdout_pos} | %{sweep_03_wr} |
| **0.5** | **%{sweep_05_p}** | **%{sweep_05_r}** | %{sweep_05_tp} of %{holdout_pos} | **%{sweep_05_wr}** |
| 0.9 | %{sweep_09_p} | %{sweep_09_r} | %{sweep_09_tp} of %{holdout_pos} | %{sweep_09_wr} |

We ship **%{threshold}**: **%{links}** links, %{companies_linked} companies, %{ambiguous} ties left unlinked. A precision-first choice: a wrong link puts one company's hygiene ratings on another.

</div>
<div>

### read it honestly

- the labels came from the candidate table, weighted towards high scores: %{labels_hi} of %{labels_all} same/different labels have p &ge; 0.5, but only %{cand_pairs_hi} of %{cand_pairs} candidates do
- re-weighted by score band, recall is about **%{w_recall}**, not %{holdout_recall}
- precision %{holdout_precision} on %{holdout_pred_pos} predicted links; plus %{holdout_pred_unsure} accepted link I couldn't call (%{holdout_precision_low} if it's wrong)
- true links that blocking never proposed aren't measured at all
- I labelled the pairs myself; dev set: precision %{dev_precision}, recall %{dev_recall}

</div>
</div>

<!--
[19:30, 60 s] The threshold is a product decision, not a technical one. Here's the sweep on the holdout labels, which I didn't look at while tuning.

At 0.1 the holdout gives precision %{sweep_01_p}, recall %{sweep_01_r}. At 0.5, precision %{sweep_05_p}, recall %{sweep_05_r}. So 0.5 costs real recall: I ship it anyway because a false link is worse for this use than a missing one. That's a choice, and the table shows its price.

Then be honest about the sample. I drew the labels from the candidate table and leaned towards high scores, so plain recall flatters the matcher. Weighting each score band by how many candidates are in it gives about %{w_recall}: roughly %{w_found} of an estimated %{w_true_pairs} true pairs. And links that blocking never proposed can't show up in either number.

Precision %{holdout_precision} on %{holdout_pred_pos} predicted links is not proof of perfection. One more accepted link I marked "unsure"; count it as wrong and it's %{holdout_precision_low}.
-->

---
layout: section
class: rubedo
stage: rubedo
---

<div class="glyph">&#x2640;</div>

# Rubedo

Model it for analysis: Parquet, Iceberg, DuckDB and dbt. On one laptop.

<!--
[20:30, 15 s] Rubedo, the reddening. The stone is nearly made. For us: modelled, tested, versioned tables.
-->

---
layout: two-cols-header
class: tech-aside
stage: rubedo
---

# Aside: dbt

SQL select statements as versioned, tested models. dbt works out the build order.

::left::

### what

- one `.sql` file per model; `ref()` declares what it depends on
- tests in YAML next to the models
- `dbt build`: models and tests, in dependency order

### why here

- joins and business rules live in reviewed SQL, not Python glue
- a failing test fails the pipeline run
- dbt-duckdb: the "warehouse" is one DuckDB file

::right::

### demo

```sql
-- dbt/models/marts/mart_food_hygiene_by_company.sql (abridged)
select company_number, count(*) as establishments,
       round(avg(rating_numeric), 2) as mean_rating
from {{ ref('dim_business') }}
where is_linked
group by company_number
```

```yaml
# dbt/models/marts/marts.yml
- name: mart_food_hygiene_by_company
  columns:
    - name: company_number
      data_tests: [unique, not_null]
```

```sh
cd dbt
uv run dbt build --profiles-dir . \
  --select +mart_food_hygiene_by_company
# PASS=33: 7 models and 26 tests, about 3 s
```

<!--
[20:45, 45 s] Aside three: dbt. A model is just a select statement in a file. ref() says which model it reads from, and from those refs dbt builds the dependency graph and the run order.

Tests sit in YAML beside the model: this mart's company number must be unique and not null.

The demo builds this one mart and everything upstream of it: seven models and 26 tests in about three seconds. In the pipeline, a failing test fails the run.
-->

---
stage: rubedo
---

# dbt on DuckDB: %{dbt_models} models, %{dbt_tests} tests

```mermaid {scale: 0.8}
flowchart LR
  sf["stg_fsa_establishments<br/>stg_entity_links<br/>stg_entity_clusters"]
  sc[stg_ch_companies]
  i3[int_fsa_company_links]
  m3[(dim_business)]
  m4[(mart_food_hygiene<br/>_by_company)]
  m6[(mart_registered<br/>_offices)]
  sf --> i3
  i3 --> m3
  sc --> m3
  m3 --> m4
  sc --> m6
  classDef stg fill:#1f54a2,stroke:#8fb4ea,color:#ecebe7
  classDef int fill:#60469c,stroke:#b9a6e6,color:#ecebe7
  classDef mart fill:#c9992c,stroke:#ecebe7,color:#12203c
  class sf,sc stg
  class i3 int
  class m3,m4,m6 mart
```

<p class="small">silver Parquet &rarr; <code>stg_*</code> views &rarr; <code>int_*</code> &rarr; gold marts (cylinders; also written to Iceberg). Tests: <code>unique</code>, <code>not_null</code>, custom <code>valid_uk_postcode</code>, <code>value_between</code>, <code>unique_combination</code>; last build <strong>%{dbt_status}</strong>.</p>

<!--
[21:30, 60 s] dbt-duckdb. Staging views over the silver Parquet, an intermediate model for the links, marts at the end. %{dbt_models} models and %{dbt_tests} tests, all passing in the last build.

The new mart is mart_registered_offices: one row per postcode, how many companies use it and how many ways its first line is written. The long-tail slide in the assay comes straight from it, and a test checks it adds back up to the silver table.

dbt runs with 2 threads so it fits the small VM.
-->

---
layout: two-cols-header
class: tech-aside
stage: rubedo
---

# Aside: Apache Iceberg

An open table format. Parquet files plus metadata that turn a folder into a table with history.

::left::

### what

- data: plain Parquet files
- metadata: one JSON file per commit, plus Avro manifests listing each snapshot's files
- a catalog (here SQLite) points at the current metadata; a commit swaps that pointer atomically

### why here

- every run is a snapshot: read last week's gold table back
- the schema can change without rewriting the data
- open: DuckDB, Spark, Trino and Athena all read the same table

::right::

### demo

```text
data/warehouse/
  catalog.db                     table -> current metadata
  alchemy/mart_food_hygiene_by_company/
    data/00000-0-<uuid>.parquet     the rows
    metadata/00002-<uuid>.metadata.json   one per commit
    metadata/snap-<id>-....avro     one per snapshot
    metadata/<uuid>-m0.avro         which data files
```

```python
from pathlib import Path
from alchemy.rubedo.iceberg import catalog
t = catalog(Path("data/warehouse")).load_table(
    "alchemy.mart_food_hygiene_by_company")
for s in t.snapshots():
    print(s.snapshot_id, s.summary.get("alchemy.run"))
```

<!--
[22:30, 45 s] Last aside: Iceberg. A table format, not a database. The data is plain Parquet. Next to it, metadata: a JSON file per commit and Avro manifests saying which Parquet files make up each snapshot. A catalog, here a SQLite file, points at the current metadata file. A commit writes new files and then swaps that one pointer, which is why it's atomic.

That gives us history: every pipeline run is a snapshot we can read back. And because it's an open spec, DuckDB, Spark, Trino and Athena can all read the same table.

The demo is the folder itself, and four lines of pyiceberg listing the snapshots. Next slide: what that buys us.
-->

---
layout: two-cols-header
stage: rubedo
---

# Iceberg snapshots and DuckDB time travel

::left::

Each pipeline run commits a new Iceberg snapshot of every mart (pyiceberg, SQLite catalog, plain files on disk).

| run | threshold | food hygiene by company |
|---|---:|---:|
| `%{tt1_run}` | %{tt1_threshold} | %{tt1_rows} rows |
| `%{tt2_run}` | %{tt2_threshold} | %{tt2_rows} rows |
| `%{tt3_run}` | %{tt3_threshold} | %{tt3_rows} rows |

Raise the threshold, fewer companies are linked. Iceberg keeps both versions.

::right::

```sql
-- read the previous run's version with DuckDB
load iceberg;
select count(*)
from iceberg_scan(
  'data/warehouse/alchemy/mart_food_hygiene_by_company'
  || '/metadata/<current>.metadata.json',
  snapshot_from_id = %{tt2_snap});
-- %{tt2_rows}
```

<LiveDemo cmd="make history" rec="history" note="snapshots per run + time travel" />
<LiveDemo cmd='make explore SQL="select * from mart_registered_offices limit 5"' rec="explore" />

<!--
[23:15, 90 s] Gold marts are also written as Apache Iceberg tables: Parquet files plus metadata, with a SQLite catalog. No server.

Every run is a snapshot, tagged with the matcher threshold that produced it. Here I ran the matcher at %{tt1_threshold}, then at %{tt2_threshold}, then at %{tt1_threshold} again: %{tt1_rows}, %{tt2_rows}, %{tt3_rows} companies with food hygiene ratings. Iceberg keeps every version, and DuckDB can read any of them.

LIVE DEMO: `make history` shows the snapshots and does a time-travel read. Then `make explore SQL="select * from mart_registered_offices limit 5"` to show DuckDB querying gold.

FALLBACK: if a command fails, skip it, the table on the slide is from the same output.
-->

---
layout: section
class: assay
stage: assay
---

<div class="glyph">&#x2609;</div>

# The assay

Is it gold? Test the numbers against what the publishers say.

<!--
[24:45, 15 s] The assay. Alchemists famously skipped this step. Assayers were the people who tested whether the gold was gold.
-->

---
layout: two-cols-header
stage: assay
---

# The long tail: %{offices_n} postcodes, one with %{office1_n} companies

::left::

| postcode | companies | spellings | cumulative |
|---|---:|---:|---:|
| %{office1_pc} | %{office1_n} | %{office1_spellings} | %{office1_cum} |
| %{office2_pc} | %{office2_n} | %{office2_spellings} | %{office2_cum} |
| %{office3_pc} | %{office3_n} | %{office3_spellings} | %{office3_cum} |
| %{office4_pc} | %{office4_n} | %{office4_spellings} | %{office4_cum} |
| %{office5_pc} | %{office5_n} | %{office5_spellings} | %{office5_cum} |

**The head:** %{offices_100} postcodes with 100+ companies each hold %{offices_100_companies}, %{offices_100_share} of all companies.

**The tail:** %{offices_single} postcodes (%{offices_single_share}) hold exactly one. The median postcode holds %{offices_median}.

::right::

### why it matters

- a map of "where the companies are" is mostly a map of where their post goes: a few office buildings (#2 is `C/O SG ACCOUNTING`)
- a shared postcode in the head is weak evidence of a match; Splink's term-frequency adjustment discounts it
- the head is easy to eyeball and the least typical: test the tail too
- registered office is where the post goes, not where the business is

<div class="cite">gold: mart_registered_offices (dbt). Companies House BasicCompanyData %{ch_product_date}. OGL v3.0.</div>

<!--
[25:00, 75 s] Before the checks, the shape of the data, because it changes what "correct" means.

%{ch_valid} companies with a valid postcode sit at %{offices_n} postcodes. The top five are office buildings: %{office1_n} companies at one, %{office2_n} at the next. %{offices_100} postcodes with a hundred or more companies hold %{offices_100_share} of everything. Then the long tail: %{offices_single} postcodes hold exactly one company, and the median holds %{offices_median}.

Three consequences. A map of where Dorset's companies are is mostly a map of where their post goes: a handful of office buildings, and the second one is literally care of an accountant. A shared postcode at the head is almost no evidence that two records match, which is why the matcher discounts common postcodes. And the head is the part you look at, but the tail is where most of your records live: sample from it when you check by hand.
-->

---
stage: assay
---

# The assay report: %{verdict}, %{err_pass} of %{err_total} error checks pass

<div class="da-wideleft">
<div>

| error check | ours | reference | |
|---|---:|---:|---|
| FSA %{fsa_auth1_name}: rows vs the API's own count | %{fsa_auth1_ours} | %{fsa_auth1_api} | %{st_fsa_auth1} |
| FSA %{fsa_auth2_name}: rows vs the API's own count | %{fsa_auth2_ours} | %{fsa_auth2_api} | %{st_fsa_auth2} |
| Companies House: silver vs rows the filter kept | %{ch_filter_ours} | %{ch_filter_kept} | %{st_ch_rows_match_filter} |
| registered offices add up to silver | %{offices_sum} | %{ch_valid} | %{st_registered_offices_add_up} |
| link precision, holdout labels | %{holdout_precision} | &ge; %{min_precision} | %{st_link_precision_holdout} |
| link recall, holdout labels | %{assay_recall} | &ge; %{min_recall} | %{st_link_recall_holdout} |

<p class="small muted">Plus: every company is in DT/BH, no establishment linked to two companies. Tolerances in alchemy.toml, written before the run.</p>

</div>
<div>

### warnings: %{warn_fail} of %{warn_total} flagged

- postcodes Albedo can't repair: %{ch_invalid} (tolerance %{ch_invalid_tol})
- freshness: FSA files published %{fsa_ages} days before our fetch; the CH product %{ch_age} days (limit %{max_age})

### context, not a check

%{links} of %{rows_fsa_establishments} food businesses link to a company (%{link_rate_pct}). Many are sole traders, partnerships, charities or councils: there is no company to find.

</div>
</div>

<LiveDemo cmd="make assay" rec="assay" note="writes reports/assay.md; exit 0 = no error check failed" />

<!--
[26:15, 90 s] The assay report. Error-severity checks fail the build; warnings are flagged but don't.

First, reconcile with the publishers' own numbers. The FSA API told us how many establishments each council's file holds: silver has exactly that many. The Companies House filter counted the rows it kept: silver has exactly that many companies. And our new mart adds back up to silver, so the long tail you just saw doesn't lose or double count anything.

Then the links, measured on hand labels the model never saw: precision %{holdout_precision} against a bar of %{min_precision}, recall %{assay_recall} against %{min_recall}.

Warnings: a handful of postcodes we can't repair, and source freshness. And for context, not as a check: only %{link_rate_pct} of food businesses link to a company, because many of them aren't companies at all.

LIVE DEMO: `make assay`. Show the PASS line. Optional: `make demo-assay-fail` raises the recall bar to 0.8 in a temporary config and shows exit code 1.
-->

---
stage: assay
---

# When the assay fails

<div class="da-wideleft">
<div>

1. **Don't tune the tolerance until it passes.** Read which check failed and its severity.
2. **Suspect yourself first**: a parser that dropped rows, a filter that let other areas in, a join that loses rows.
3. **Then check the publisher against itself**: the API's count against its own file. Report what's wrong; don't silently fix it.
4. **If the gap is real and explained, write it down** next to the tolerance, in version control, and keep the check.
5. **Publish the number with its caveats**: the head and the tail, the link rate and why.

### the one we watch: recall %{assay_recall}

It passes the %{min_recall} bar, but %{holdout_fn} of %{holdout_pos} true links in the holdout are missed. Raising the bar means labelling more pairs, not quietly lowering the threshold.

</div>
<div>

<WorkerScreen widget="poll" height="300px">
<PollFallback id="assay-fails" />
</WorkerScreen>

<LiveDemo cmd="make demo-assay-fail" rec="demo-assay-fail" note="optional, only if ahead: recall bar 0.8 -> exit 1" />

</div>
</div>

<!--
[27:45, 60 s] What to do when the assay fails. This is the slide I'd like you to photograph.

PRESENTER: Go live poll:assay-fails while I talk. "Your link recall drops below the bar you set."

One: don't move the tolerance until it passes. Two: suspect your own pipeline first. Three: check the publisher against itself. Four: if the gap is real and explained, write the explanation next to the tolerance, in the open. Five: publish the number with its caveats.

The check I watch is recall. It passes, but we still miss %{holdout_fn} of %{holdout_pos} true links in the holdout. If I want a higher bar, the honest fix is more labels, not a quieter threshold.

Skip the `make demo-assay-fail` box unless you are ahead of time; it is also a good Q&A answer.

Read the poll result. Close.
-->

---
stage: assay
---

# Takeaways

<div class="da-cols">
<div>

### acquire politely, bulk first

Bulk download when there is one, an API to find and check it, scrape only what has no other door. Identify yourself, respect rate limits, land raw files read-only with a manifest, commit a small snapshot so anyone can replay.

### practical entity matching

Normalise first, but don't trust address text: one building had %{spellings} spellings. Block on cheap keys, discount the busy postcodes, pick the threshold as a product decision, and measure on labels you didn't tune on.

</div>
<div>

### an open stack for the price of a laptop

Parquet + Iceberg + DuckDB + dbt: %{bench_seconds} end to end on %{bench_cpus} CPUs, %{bench_peak_mb} peak. Open formats, so you can move when you outgrow it.

### always assay

Reconcile with the publisher's own counts, check your tables add up, set tolerances before you look, and look at the long tail, not just the head.

</div>
</div>

<!--
[28:45, 60 s] Four things to take home.

Get the data the cheapest honest way: bulk first, an API to check it, scraping last, and keep the raw files so you can replay. Match with a model you can explain, and don't trust address text. Run it on open formats on the hardware you have. And always assay: reconcile with the publisher, and look at the tail as well as the head.
-->

---
layout: two-cols-header
class: closing
stage: assay
brand: large
---

# Thank you. Questions?

::left::

<div class="assize-lockup closing-brand"><img src="/assize-logo-dark.svg" alt="Assize Data logo" /><div><div class="wordmark">Assize Data</div><div class="tagline">Data analysis for the UK legal sector, built on primary sources.</div></div></div>

<p class="speaker-links">Rose Traviss &middot; assizedata.co.uk &middot; rosetraviss.uk &middot; linkedin.com/in/rose-traviss</p>

- **code, data snapshot, this deck**: github.com/Data-Torturing-Solutions/data-alchemy
- run it: `make setup && make replay && make assay`
- sources and licences: `docs/SOURCES.md`

### sources

Food Standards Agency FHRS open data &middot; Companies House Free Company Data Product (BasicCompanyData %{ch_product_date})

<p class="small">Contains public sector information licensed under the <a href="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/">Open Government Licence v3.0</a>. This talk: &copy; 2026 Rose Traviss, <a href="https://creativecommons.org/licenses/by-nc/4.0/">CC BY-NC 4.0</a>. Code: MIT.</p>

::right::

<WorkerScreen widget="qa" height="400px" extra="&n=5">
Ask on your phone at <strong class="gold">%{worker_join_display}</strong> (same QR as earlier), or find me afterwards.
</WorkerScreen>

<!--
[29:45, Q&A, about 2 min] Thank you. The repo has the code, the committed snapshot and this deck, and the make targets replay everything you saw.

PRESENTER: /screen/qa shows the top questions by upvotes. Take them from the top. Mark answered in /admin.

All data is under the Open Government Licence v3.0.
-->
