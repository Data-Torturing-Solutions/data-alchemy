---
theme: default
title: "Data Alchemy: Turning Lead into Gold"
info: |
  30-minute talk by Rose Traviss. Open UK data (police.uk, Companies House, FSA food hygiene ratings,
  ONS and Ministry of Justice statistics) turned into clean, deduplicated, tested tables on one laptop.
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
layout: two-cols-header
---

# Join in: get your phone out

Four times in this talk you can vote: a poll, a match-or-not game, a guess at an official statistic, and Q&A.

::left::

<JoinQR :size="230" />

::right::

<WorkerScreen widget="join" height="300px">
No login, no name, no email. An anonymous cookie, one vote per activity, and the room is deleted 7 days after the talk.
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

Dorset, four publishers, five sources. All of it is free, all of it is useful, and none of it agrees on anything.

::left::

### police.uk street-level crime (raw JSON)

```json
{ "category": "anti-social-behaviour",
  "location": { "latitude": "50.717056",
    "street": { "id": 1994473,
                "name": "On or near Parking Area" } },
  "persistent_id": "",
  "id": 130034369, "month": "2025-07" }
```

- %{police_asb_all} anti-social behaviour rows: not crimes, no `persistent_id`
- latitude is a string, `id` is a number, month is `YYYY-MM`

::right::

### Companies House `RegAddress.County`

| as typed | rows |
|---|---:|
| `DORSET` | %{county_dorset} |
| `HAMPSHIRE` / `HANTS` | %{county_hampshire} / %{county_hants} |
| `BOURNEMOUTH` (a town) | %{county_bournemouth} |
| `SELECT` (a web-form placeholder) | %{county_select} |
| `DOREST` | %{county_dorest} |

### FSA hygiene `RatingValue`

`5` &times; %{fsa_rating_5} &middot; `Exempt` &times; %{fsa_rating_exempt} &middot; `AwaitingInspection` &times; %{fsa_rating_awaitinginspection} &middot; no postcode: %{fsa_no_postcode}

<div class="cite">Counts from the committed snapshot (data/silver). Sources: data.police.uk, Companies House BasicCompanyData %{ch_product_date}, FSA FHRS open data. OGL v3.0.</div>

<!--
[2:00, 60 s] This is the lead, straight from the snapshot.

police.uk: anti-social behaviour arrives in the same feed as crime, but it isn't recorded crime and it has an empty persistent id. If you count rows, you count ASB.

Companies House: the county field is free text. %{county_dorest} companies are in "DOREST". %{county_select} are in "SELECT", the placeholder from a web form dropdown.

FSA: the rating field mixes numbers and words. And %{fsa_no_postcode} establishments have no postcode at all, mostly mobile caterers and home businesses.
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

No shared ID: FHRSID, company number, crime id, ONS area code.

</div>
<div>

### official spreadsheets

- ONS header cell: `"Total recorded crime\n (excluding fraud)"`, plus `[note 3]` inside names and `[x]` for "not available"
- MoJ Table 4: one header row holding two dimensions, `"Number of offences: 2016"` and `"Rate per 100,000: 2016 [note 10]"`
- years are **years ending June**, said only in the title
- `u` for suppressed values; `Devon & Cornwall` vs `Devon and Cornwall` vs `devon-and-cornwall`
- %{ch_scanned} Companies House rows scanned to keep %{ch_kept} with DT/BH registered offices

</div>
</div>

<div class="cite">Name pairs share a postcode in the snapshot. Sources: FSA FHRS; Companies House; ONS Police Force Area data tables YE June 2026; MoJ Knife and Offensive Weapon Sentencing Statistics Apr-Jun 2026. OGL v3.0.</div>

<!--
[3:00, 60 s] The same business, spelled by two publishers: Ltd vs LIMITED, ampersands, brackets, a curly apostrophe. There is no common key between the food hygiene register and the company register, so joining them is a matching problem, not a join.

And the official statistics are spreadsheets designed for people: headers with newlines, note markers inside names, two dimensions packed into one header row, "years ending June" only mentioned in the title.

(If short of time, skip the Companies House line: %{ch_scanned} rows scanned, %{ch_kept} kept with a DT or BH registered office.)
-->

---
layout: two-cols-header
stage: nigredo
---

# Poll: which lead costs you the most?

::left::

<WorkerScreen widget="poll" height="330px">
<PollFallback id="messy-format" />
</WorkerScreen>

::right::

- Spreadsheets with merged headers
- HTML tables that change shape
- PDFs
- Free-text names and addresses
- APIs that paginate and rate-limit

<p class="muted small">Results update live. Presenter: <strong>Go live</strong> on <code>poll:messy-format</code> in /admin, then <strong>Close</strong>.</p>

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
| **Nigredo** | polite, reproducible scraping into an immutable landing zone you can replay | `src/alchemy/nigredo/` |
| **Albedo** | normalise dates, names, addresses, units, spreadsheets | `src/alchemy/albedo/` |
| **Citrinitas** | dedupe, then link records across sources with no common ID | `src/alchemy/citrinitas/` |
| **Rubedo** | Parquet, Apache Iceberg, DuckDB and dbt on one laptop | `src/alchemy/rubedo/`, `dbt/` |
| **Assay** | test our numbers against published official statistics | `src/alchemy/assay/` |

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

# The stack on a laptop

Measured on a clean `make replay` pinned to %{bench_cpus} CPUs (%{bench_platform}, %{bench_date}):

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
[6:00, 45 s] For whoever signs the invoices: the whole pipeline, from the committed snapshot to tested gold tables, took %{bench_seconds} on two CPUs with a peak of %{bench_peak_mb}. Every layer of data together is %{bench_disk_mb}.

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

Scrape politely. Land it raw. Never touch it again. Replay forever.

<!--
[6:45, 15 s] Nigredo: the blackening. Breaking the material down. For us: getting the data out of the web and into a landing zone we never modify.
-->

---
layout: two-cols-header
stage: nigredo
---

# Polite scraping is a client, not a for-loop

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
- **per-host rate limits** in `alchemy.toml`: police.uk at 5/s, well under its 15/s limit
- **retries** with exponential backoff and jitter; **Retry-After** wins
- **conditional GET** (ETag / If-Modified-Since) + on-disk cache: a same-day re-run got `304 Not Modified`
- police.uk caps a call at 10,000 crimes, so we query %{police_neighbourhoods} neighbourhood polygons and split any that overflow

<div class="cite">The live run on %{fetched_on} got two 429s with Retry-After: 30 from data.police.uk and waited (docs/SOURCES.md).</div>

<!--
[7:00, 90 s] Polite scraping is a client, not a for-loop with requests.get.

Identify yourself with a User-Agent that has a link to the repo. Never a personal email. Check robots.txt. Rate-limit per host: police.uk documents 15 requests a second, we use 5. Retry on 429 and 5xx with backoff and jitter, and if the server sends Retry-After, do what it says. During the real fetch police.uk sent two 429s with Retry-After 30 and the client waited 30 seconds and carried on.

Conditional GET: send the ETag back; if nothing changed you get a 304 and download nothing. That's the cheapest request there is.

And the police API returns at most 10,000 crimes per call, so we query each of the %{police_neighbourhoods} neighbourhood polygons per month, and quarter any polygon that overflows.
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
| police.uk polygon x month calls | %{police_calls} |
| police.uk street-level rows | %{police_street_rows} |
| FSA establishments | %{rows_fsa_establishments} |
| Companies House (DT/BH) | %{ch_kept} |
| ONS + MoJ workbooks | 2 |

**%{snapshot_files} files, %{snapshot_mb} gzipped** (budget %{snapshot_budget_mb}), committed to git.

</div>
</div>

<LiveDemo cmd="make replay" note="~%{bench_seconds}: snapshot -> raw -> silver -> gold -> assay" />

<!--
[8:30, 75 s] Every file lands read-only under the source and a run id, and gets a manifest line: URL, time, status, sha256, size, ETag. Downstream stages only read the landing zone, never the network.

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

Wash it: one way to write a date, a name, a postcode, a number.

<!--
[9:45, 15 s] Albedo, the whitening. Washing. Here it means normalising: one representation for each kind of value.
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

Postcodes are validated, never guessed: invalid ones keep the raw value and an `postcode_issue` reason.

</div>
</div>

<div class="cite">src/alchemy/albedo/names.py, addresses.py. Silver: %{rows_fsa_establishments} FSA establishments, %{rows_ch_companies} companies (data/silver/*.parquet).</div>

<!--
[10:00, 75 s] Before and after, from the real silver tables.

Names: normalise case, drop the legal form, drop punctuation and ampersands, fold curly quotes. After that, the pairs from the lead slide are equal strings. But note: normalisation alone doesn't link them, it just makes the comparison fair. Linking is the next stage.

Addresses: fold county typos, map HANTS to HAMPSHIRE, null the SELECT placeholder, and parse postcodes into area, district and sector, which we'll use for blocking in Citrinitas.

Rule I stick to: never guess. An invalid postcode keeps its raw value and gets a reason column.
-->

---
stage: albedo
---

# Albedo: dates, units and spreadsheets for humans

<div class="da-wideright">
<div>

### three date formats plus "year ending June"

| source | as published | silver |
|---|---|---|
| police.uk | `2025-07` | month start, end |
| FSA | `2024-03-14` | date |
| Companies House | `21/11/2003` | date |
| ONS / MoJ | "year ending June 2026" | Jul 2025..Jun 2026 |

### markers are data, not numbers

`[x]` unavailable, `[u1]` suppressed rate, `u` suppressed: value null, marker kept.

</div>
<div>

### unpivot the MoJ header

```text
PFA | Number of offences: 2016 | Rate per 100,000: 2016 [note 10]
Dorset | %{moj_dorset_first} | ...
```

becomes long rows:

```text
area_key measure       year period_end value
Dorset   offences      2016 2016-06-30 %{moj_dorset_first}
Dorset   rate_per_100k 2016 2016-06-30 ...
```

Silver: ONS %{rows_ons_prc} long rows, MoJ Table 4 %{rows_moj_table_4}.

</div>
</div>

<div class="cite">src/alchemy/albedo/dates.py, units.py, xlsx.py. MoJ Dorset counts YE June 2016..2026: %{moj_dorset_counts}.</div>

<!--
[11:15, 75 s] Dates. Three date formats plus "year ending June", across five sources. The dangerous one is "year ending June": the year 2026 means July 2025 to June 2026. If you treat it as a calendar year, every comparison is six months off. We convert every period label to an explicit start and end date.

Suppression markers: they look like footnotes, but they're data. A "u" means a number exists and is hidden. We store a null value plus the marker, and never a zero.

Spreadsheets: a generic unpivot turns a header row holding two dimensions into long rows: area, measure, period, value. Everything downstream is boring SQL on long tables, which is the goal.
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
[12:30, 15 s] Citrinitas, the yellowing. The dawning. For us: working out which records are the same real-world thing.
-->

---
layout: two-cols-header
stage: citrinitas
---

# Step 1: dedupe, then block

::left::

### police.uk: dedupe by crime id

Overlapping polygons could return a crime twice. In this run: %{rec_landed} rows landed, **%{dup_removed} duplicates** by id. We still check, every run.

%{persistent_rows} rows share a `persistent_id` in the same month (%{persistent_groups} groups). We keep them: ONS counts offences.

### FSA &harr; Companies House: blocking

Comparing every pair: %{rows_fsa_establishments} x %{rows_ch_companies} = **%{all_pairs}** pairs.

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
[12:45, 75 s] Two jobs here. First, dedupe police.uk by crime id, because we queried overlapping polygons. This run: zero duplicates. We keep the check because the next run might not be so lucky.

Second, linking food businesses to companies. Comparing every pair would be %{all_pairs} comparisons. Blocking says: only compare records that share something cheap. Same postcode, or same normalised name, or same postcode sector and first word. That's %{scored_pairs} candidate pairs. The art is choosing blocking rules that don't throw away true matches: name-only blocking is there because a company's registered office is often its accountant, not the café.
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
- term-frequency adjustment on postcode: sharing a postcode with 200 businesses means less

<div class="cite">Parameters from data/silver/_citrinitas.json. Splink (MIT) on DuckDB.</div>

<!--
[14:00, 75 s] Scoring. The classic Fellegi-Sunter model, via Splink running on DuckDB.

For each comparison level, m is the probability of that agreement if the pair is a true match, u if it's a random pair. An exact name match is very rare among random pairs, so it carries a big weight, about %{w_name_exact} bits. A shared postcode, about %{w_pc_exact}.

Honesty point: u came from the data. m I set by judgement because the unsupervised EM estimate was poor on this data. That's written down in the code and the report. Don't hide parameter choices.
-->

---
layout: two-cols-header
stage: citrinitas
---

# Game: same business, or not?

::left::

<WorkerScreen widget="match" height="330px">
<MatchFallback :ids="['m1', 'm3']" />
</WorkerScreen>

::right::

Real pairs from the candidate table. Vote **same** or **different** on your phone, then we reveal the truth (my hand label) and the matcher's probability.

<p class="small muted">%{match_n} pairs exported by <code>alchemy export-worker-content</code>. Presenter: <strong>Go live</strong> on <code>match:m1</code>, then <strong>Reveal</strong>; repeat for m3.</p>

<!--
[15:15, 90 s] Your turn to be the matcher. Real pairs from the candidate table. Two pairs, about 40 seconds each.

PRESENTER: Go live match:m1 (%{match_m1_left} vs %{match_m1_right}: truth %{match_m1_truth}, matcher %{match_m1_p}). Reveal.
Then match:m3 (%{match_m3_left} vs %{match_m3_right}: truth %{match_m3_truth}, matcher %{match_m3_p}; a confident matcher that a human label disagrees with).
(Spare, only if ahead of time: match:m5, %{match_m5_left} vs %{match_m5_right}: truth %{match_m5_truth}, matcher %{match_m5_p}; a trading name vs a company name at the same address.)
Check these against the fallback table before the talk: if the pipeline export changed, pick the pairs that make the point.

Point: humans and the matcher fail in different places. That's why you measure.

If the worker is down: show the fallback table (answers hidden), ask for hands up, then click "reveal answers".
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
[16:45, 60 s] The threshold is a product decision, not a technical one. Here's the sweep on the holdout labels, which I didn't look at while tuning.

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
[17:45, 15 s] Rubedo, the reddening. The stone is nearly made. For us: modelled, tested, versioned tables.
-->

---
stage: rubedo
---

# dbt on DuckDB: %{dbt_models} models, %{dbt_tests} tests, %{dbt_seeds} seeds

```mermaid {scale: 0.62}
flowchart TB
  k(["seeds<br/>police_category_map<br/>ons_offence_groups"])
  sp[stg_police_crimes]
  so[stg_ons_prc]
  sf["stg_fsa_establishments<br/>stg_entity_links<br/>stg_entity_clusters"]
  sc[stg_ch_companies]
  sm[stg_moj_table_4]
  i1[int_police_crimes_aligned]
  i2[int_ons_pfa_counts]
  i3[int_fsa_company_links]
  m1[(fct_crime_monthly)]
  m2[(assay_police_vs_ons)]
  m3[(dim_business)]
  m4[(mart_food_hygiene<br/>_by_company)]
  m5[(mart_moj_knife<br/>_by_pfa)]
  k --> i1 & i2
  sp --> i1
  so --> i1 & i2
  sf --> i3
  i1 --> m1 & m2
  i2 --> m2
  i3 --> m3
  sc --> m3
  m3 --> m4
  sm --> m5
  classDef seed fill:#187453,stroke:#ecebe7,color:#ecebe7
  classDef stg fill:#1f54a2,stroke:#8fb4ea,color:#ecebe7
  classDef int fill:#60469c,stroke:#b9a6e6,color:#ecebe7
  classDef mart fill:#c9992c,stroke:#ecebe7,color:#12203c
  class k seed
  class sp,so,sf,sc,sm stg
  class i1,i2,i3 int
  class m1,m2,m3,m4,m5 mart
```

<p class="small">silver Parquet &rarr; <code>stg_*</code> views &rarr; <code>int_*</code> &rarr; gold marts (cylinders; also written to Iceberg). Tests: <code>unique</code>, <code>not_null</code>, custom <code>valid_uk_postcode</code>, <code>value_between</code>, <code>unique_combination</code>; last build <strong>%{dbt_status}</strong>.</p>

<!--
[18:00, 75 s] dbt-duckdb. Staging views over the silver Parquet, intermediate models that do the alignment, marts at the end. %{dbt_models} models and %{dbt_tests} tests, all passing in the last build.

The mapping from police.uk categories to ONS offence groups is a seed: a CSV in version control, reviewed like code. That mapping is where most of the assay's judgement lives, so it has to be visible.

dbt runs with 2 threads so it fits the small VM.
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

<LiveDemo cmd="make history" note="snapshots per run + time travel" />
<LiveDemo cmd='make explore SQL="select * from assay_police_vs_ons"' />

<!--
[19:15, 90 s] Gold marts are also written as Apache Iceberg tables: Parquet files plus metadata, with a SQLite catalog. No server.

Every run is a snapshot, tagged with the matcher threshold that produced it. Here I ran the matcher at %{tt1_threshold}, then at %{tt2_threshold}, then at %{tt1_threshold} again: %{tt1_rows}, %{tt2_rows}, %{tt3_rows} companies with food hygiene ratings. Iceberg keeps every version, and DuckDB can read any of them.

LIVE DEMO: `make history` shows the snapshots and does a time-travel read. Then `make explore SQL="select * from assay_police_vs_ons"` to show DuckDB querying gold.

FALLBACK: if a command fails, skip it, the table on the slide is from the same output.
-->

---
layout: section
class: assay
stage: assay
---

<div class="glyph">&#x2609;</div>

# The assay

Is it gold? Test the numbers against official statistics.

<!--
[20:45, 15 s] The assay. Alchemists famously skipped this step. Assayers were the people who tested whether the gold was gold.
-->

---
layout: two-cols-header
stage: assay
---

# Guess: how many crimes did police record in Dorset?

Year ending June 2026, excluding fraud. Enter a number on your phone.

::left::

<WorkerScreen widget="assay" height="320px">
<AssayFallback id="a1" />
</WorkerScreen>

::right::

<p>The reveal shows three numbers:</p>

- the **official** figure (ONS)
- what **our pipeline** says
- the **crowd median**

<p class="small muted">Presenter: <strong>Go live</strong> on <code>assay:a1</code>, ~40 s, then <strong>Reveal</strong>.</p>

<!--
[21:00, 75 s] Before I show you the answer: guess. How many crimes did police record in Dorset in the year ending June 2026, excluding fraud?

PRESENTER: Go live assay:a1, give 40 seconds, Reveal. The official ONS figure is %{ons_total}. Our pipeline says %{rec_aligned}. Comment on the crowd median.

The crowd is usually closer than you'd think. Our pipeline is %{aligned_pct} off. Let's see why.
-->

---
stage: assay
---

# From the naive count to like-for-like

<div class="da-wideleft">
<div>

| step | crimes |
|---|---:|
| every police.uk row landed (%{police_months_n} months, incl. ASB) | %{rec_landed} |
| minus months outside the ONS year | %{rec_months_out} |
| minus anti-social behaviour (not recorded crime) | %{rec_asb} |
| **= police.uk aligned to ONS definitions** | **%{rec_aligned}** |
| ONS police recorded crime, excl. fraud | %{ons_total} |
| **remaining gap** | **%{rec_gap} (%{aligned_pct})** |

</div>
<div>

### three comparisons, three answers

- naive, all rows vs ONS: <span class="fail">%{naive_pct}</span>
- right months, still with ASB: <span class="fail">%{period_aligned_pct}</span>
- aligned: <span class="pass">%{aligned_pct}</span>, inside the %{aligned_tol} error tolerance

Only the last one is publishable.

</div>
</div>

<div class="cite">ONS, Crime in England and Wales: Police Force Area data tables, year ending June 2026 (Table P1); police.uk street-level crime, Dorset Police. OGL v3.0. Source: reports/assay.md.</div>

<!--
[22:15, 90 s] Here's the reconciliation. The naive approach, count everything you downloaded, is %{naive_pct} against ONS. That's the number that ends up in a press release.

Take out the months outside the ONS year: still %{period_aligned_pct}, because anti-social behaviour is in the feed and it isn't recorded crime. Take that out and we're at %{rec_aligned} against %{ons_total}: %{aligned_pct}.

The tolerance, %{aligned_tol}, was written in alchemy.toml before I read the result. That matters: a tolerance chosen after seeing the result isn't a test.
-->

---
stage: assay
---

# The assay report: %{verdict}, with %{warn_fail} warnings

<div class="da-wideleft">
<div>

| offence group | ONS | police.uk | diff | |
|---|---:|---:|---:|---|
| violence and sexual | %{g_violence_and_sexual_ons} | %{g_violence_and_sexual_ours} | %{g_violence_and_sexual_pct} | <span class="pass">pass</span> |
| shoplifting | %{g_shoplifting_ons} | %{g_shoplifting_ours} | %{g_shoplifting_pct} | <span class="pass">pass</span> |
| criminal damage, arson | %{g_criminal_damage_arson_ons} | %{g_criminal_damage_arson_ours} | %{g_criminal_damage_arson_pct} | <span class="pass">pass</span> |
| other theft | %{g_other_theft_ons} | %{g_other_theft_ours} | %{g_other_theft_pct} | <span class="pass">pass</span> |
| vehicle offences | %{g_vehicle_offences_ons} | %{g_vehicle_offences_ours} | %{g_vehicle_offences_pct} | <span class="pass">pass</span> |
| public order | %{g_public_order_ons} | %{g_public_order_ours} | %{g_public_order_pct} | <span class="pass">pass</span> |
| burglary | %{g_burglary_ons} | %{g_burglary_ours} | %{g_burglary_pct} | <span class="pass">pass</span> |
| **drugs** | %{g_drugs_ons} | %{g_drugs_ours} | **%{g_drugs_pct}** | <span class="fail">FAIL</span> |
| possession of weapons | %{g_possession_of_weapons_ons} | %{g_possession_of_weapons_ours} | %{g_possession_of_weapons_pct} | <span class="pass">pass</span> |

<p class="small muted">%{groups_n} groups, tolerance %{group_tol} (warn); %{groups_hidden} smaller groups not shown: see reports/assay.md.</p>

</div>
<div>

### error checks: %{err_pass} of %{err_total} pass

ONS agrees with itself: CSPs sum to the force total, P1 = C2, the % change (%{ons_pct_change}) recomputes.

### warnings: %{warn_fail} of %{warn_total} flagged

1. **drugs** %{g_drugs_pct}, outside %{group_tol}
2. police.uk is **below ONS in %{groups_below} of %{groups_n}** groups: a systematic gap, not noise
3. **MoJ Table 4**: Dorset %{moj_bad_year} shows %{moj_bad_count} offences at %{moj_bad_rate} per 100,000, which implies %{moj_bad_implied} people; other years imply about %{moj_median_pop}

</div>
</div>

<LiveDemo cmd="make assay" note="writes reports/assay.md; exit 0 = no error check failed" />

<!--
[23:45, 2 min] The assay report. Error-severity checks fail the build. Warnings get flagged but don't.

First, check the official source against itself: community safety partnerships add up to the force total, two tables in the same workbook agree, the published percentage change recomputes. All pass.

Then the failures. Drugs is %{g_drugs_pct}, outside the %{group_tol} group tolerance. More interesting: police.uk is below ONS in all %{groups_below} groups. If it were noise you'd see some above and some below. So the gap is systematic: coverage or timing, not one bad category mapping.

And the MoJ table has a value that doesn't fit: Dorset's %{moj_bad_year} rate of %{moj_bad_rate} per 100,000 against %{moj_bad_count} offences implies a population of %{moj_bad_implied}, against about %{moj_median_pop} in the other years. We flag it. We do not fix it, and we haven't explained it.

LIVE DEMO: `make assay`. Show the PASS line and the three warnings. Optional: `make demo-assay-fail` tightens the tolerance to 10% in a temporary config and shows the exit code 1.
-->

---
stage: assay
---

# When the assay fails

<div class="da-wideleft">
<div>

1. **Don't tune the tolerance until it passes.** Read which check failed and its severity.
2. **Suspect yourself first**: a missing month, duplicate ids, a changed category mapping, the wrong table or edition.
3. **Then check the official source against itself.** Official tables can be inconsistent; report it to the publisher, don't silently fix it.
4. **If the gap is real and explained, write it down** next to the tolerance, in version control, and keep the check.
5. **Publish the aligned comparison with its caveats**, never the naive one.

### our remaining %{aligned_pct}: hypotheses

untested: timing and revisions after the extract; several offences per police.uk record; crimes outside all %{police_neighbourhoods} polygons. Tested: gaps *between* polygons (%{cov_month}: %{cov_missing} of %{cov_inside} missed).

</div>
<div>

<WorkerScreen widget="poll" height="250px">
<PollFallback id="assay-fails" />
</WorkerScreen>

<LiveDemo cmd="make demo-assay-fail" note="optional, only if ahead: tolerance 10% -> exit 1" />

</div>
</div>

<!--
[25:45, 60 s] What to do when the assay fails. This is the slide I'd like you to photograph.

PRESENTER: Go live poll:assay-fails while I talk. "Your numbers disagree by 12%."

One: don't move the tolerance until it passes. Two: suspect your own pipeline first. Three: check the official source against itself. Four: if the gap is real and explained, write the explanation next to the tolerance, in the open. Five: publish the aligned comparison with caveats.

Our remaining %{aligned_pct} isn't explained yet. I have hypotheses and I'm labelling them as hypotheses. One I could test: for %{cov_month} I re-fetched the force area by plain rectangles and found %{cov_missing} crimes inside the neighbourhood polygons that we had missed. So gaps between polygons aren't it, for that month. Crimes snapped outside every polygon are still untested.

Skip the `make demo-assay-fail` box unless you are ahead of time; it is also a good Q&A answer.

Read the poll result. Close.
-->

---
stage: assay
---

# Takeaways

<div class="da-cols">
<div>

### polite, reproducible scraping

User-Agent with a link, robots.txt, per-host limits, Retry-After, conditional GET. Land raw files read-only with a manifest. Commit a small snapshot so anyone can replay.

### practical entity matching

Normalise first, block on cheap keys, score with m and u you can explain, pick the threshold as a product decision, and measure precision and recall on labels you didn't tune on, weighted to the population you're matching.

</div>
<div>

### an open stack for the price of a laptop

Parquet + Iceberg + DuckDB + dbt: %{bench_seconds} end to end on %{bench_cpus} CPUs, %{bench_peak_mb} peak. Open formats, so you can move when you outgrow it.

### always assay

Compare with the official figure, align definitions before you compare, set tolerances before you look, and publish the gap with the explanation.

</div>
</div>

<!--
[26:45, 60 s] Four things to take home.

Scrape politely and keep the raw files, so you can replay. Match with a model you can explain and numbers you measured. Run it on open formats on the hardware you have. And always assay: the comparison with the official figure is where you find out what you actually built.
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

data.police.uk &middot; Food Standards Agency FHRS open data &middot; Companies House Free Company Data Product &middot; ONS Crime in England and Wales: Police Force Area data tables (YE June 2026) &middot; MoJ Knife and Offensive Weapon Sentencing Statistics (Apr-Jun 2026)

<p class="small">Contains public sector information licensed under the <a href="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/">Open Government Licence v3.0</a>. Source: Office for National Statistics licensed under the Open Government Licence v3.0. This talk: &copy; 2026 Rose Traviss, <a href="https://creativecommons.org/licenses/by-nc/4.0/">CC BY-NC 4.0</a>. Code: MIT.</p>

::right::

<WorkerScreen widget="qa" height="330px" extra="&n=5">
Ask on your phone at <strong class="gold">%{worker_join_display}</strong> (same QR as earlier), or find me afterwards.
</WorkerScreen>

<!--
[27:45, Q&A, about 2 min] Thank you. The repo has the code, the committed snapshot and this deck, and the make targets replay everything you saw.

PRESENTER: /screen/qa shows the top questions by upvotes. Take them from the top. Mark answered in /admin.

All data is under the Open Government Licence v3.0.
-->
