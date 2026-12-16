# Runbook: "Data Alchemy: Turning Lead into Gold" (30 min)

Everything on stage runs offline from the laptop. The audience worker (polls, match game, assay guess, Q&A) is
the only thing that needs the network, and every worker screen has an offline fallback built into the slide.

Terminal: repo root, font size 20+, dark theme, `export PS1='$ '`. Browser: deck in presenter mode
(`http://localhost:3030/presenter/`), `https://devdottalk.assizedata.co.uk/admin` in a second tab.

The audience worker is hosted at **https://devdottalk.assizedata.co.uk** (Cloudflare Worker custom domain on the
`assizedata.co.uk` zone). That is the deck's default (`deck/worker.config.json`), so the join QR, the join link and
the embedded screens point there in the live deck, the PDF and the PPTX without any environment variable. The join
link is `https://devdottalk.assizedata.co.uk/?room=GOLD`. Override only for rehearsal against `make worker-dev`:
`VITE_WORKER_URL=http://localhost:8787 make deck` (or `?worker=http://localhost:8787` on the deck URL;
`?worker=default` forgets a remembered override). A localhost URL shows a warning on the join slide, and exports
built with it show a placeholder instead of the QR, with a warning from `make deck-pdf` / `make deck-pptx`.

The deck is in Assize Data branding (navy and gold, the tangram logo, font Jost bundled from npm so it works
offline). The PPTX names the font Jost but does not embed it: install `deck/public/fonts/*.ttf` on the machine
that opens the PPTX, or PowerPoint falls back to its default sans font.

## How the numbers on the slides are refreshed

Every pipeline-derived number on the slides is a `%{key}` token in `deck/slides.md`. The tokens are filled from
`deck/figures.json`, which `deck/scripts/figures.py` builds from the pipeline outputs: `reports/assay.json`,
`data/snapshot/` manifests, `data/silver/_albedo.json`, `data/silver/_citrinitas.json`, `data/gold/`, dbt
`run_results.json`, Iceberg history, `worker/content/activities.json` and `deck/data/benchmark.json`.
`figures.json` also records where each value came from (`sources`). If a slide uses a key that does not exist, the
build fails, so a stale or missing number cannot sneak in.

```bash
make deck-refresh          # = the five steps below, then PDF + PPTX
# or step by step:
make replay                # snapshot -> raw -> silver -> gold -> assay
make deck-benchmark        # clean replay pinned to 2 CPUs -> deck/data/benchmark.json (cost slide)
make demo-time-travel      # two extra Iceberg runs (threshold 0.9, then default) for the time-travel slide
make deck-figures          # -> deck/figures.json
make deck-build            # build + 1x screenshots of every slide + overflow check (deck/dist/screens)
make deck-pdf deck-pptx    # deck/dist/data-alchemy.pdf and .pptx (join QR: devdottalk.assizedata.co.uk)
```

To use newer source data first: `make live` (polite fetch, about 10 minutes), check `reports/assay.md`, then
`make snapshot` and the steps above. Commit `data/snapshot/`, `deck/figures.json` and `deck/data/benchmark.json`.
`deck/dist/` is not committed.

## T-1 day

- [ ] `git pull && make setup && make test`
- [ ] `make deck-refresh`. Check `reports/assay.md` says PASS and skim `deck/dist/screens/*.png` (all 30 slides).
- [ ] Read the match pairs in the notes of slide 19 (`match:m1`, `m3`; `m5` spare) and the answer on slide 25
      (`assay:a1`). They come from `worker/content/activities.json`, which `make replay` regenerates.
- [ ] Deploy the worker (it bundles `worker/content/activities.json`, so deploy after the replay):
      ```bash
      cd worker && npx wrangler secret put ADMIN_TOKEN   # once; long random string, keep it in the password manager
      make worker-deploy
      curl -s https://devdottalk.assizedata.co.uk/api/health
      ```
      The custom domain `devdottalk.assizedata.co.uk` must be attached to the Worker (see worker/README.md).
- [ ] The deck already points at it: `make deck` (no `VITE_WORKER_URL` needed). If this browser was used for
      rehearsal with a localhost override, open the deck once with `?worker=default`. `make deck-pdf deck-pptx`
      exports with the real QR; neither should print a localhost warning.
- [ ] In `/admin`: `reset_all` on room GOLD so earlier test votes are gone.
- [ ] Copy `deck/dist/data-alchemy.pdf` and `.pptx` to a USB stick and to the phone. Print the PDF notes page if
      you like paper.
- [ ] Full rehearsal against the timings below, including every live demo.

## T-1 hour

- [ ] Laptop on mains power, notifications off, screen sleep off, wifi on, a phone hotspot ready.
- [ ] `make replay` (23 s) so the gold tables and Iceberg warehouse are fresh. Do not run `make clean` after this.
      (This adds an Iceberg run; `make deck-figures` still picks the threshold-0.9 run and its neighbours, using the
      threshold recorded on each snapshot, so the time-travel slide stays right.)
- [ ] `make deck`, open the presenter view, mirror vs extended display checked at the venue resolution.
- [ ] Slide 3: the QR (devdottalk.assizedata.co.uk/?room=GOLD) scans from the back of the room; the join screen
      shows the connected count.
- [ ] `/admin` logged in (room GOLD); nothing live.
- [ ] Terminal open at the repo root with the demo commands below in shell history (run each once).
- [ ] PDF open in a background window as the last-resort deck.

## During the talk

The times are also in each slide's speaker notes (`[mm:ss, duration]`).

| start | slides | section | worker | live demo |
|---|---|---|---|---|
| 0:00 | 1 | title | | |
| 0:30 | 2 | about me: Rose Traviss, Assize Data (30 s) | | |
| 1:00 | 3 | join: QR + `/screen/join` | | |
| 2:00 | 4-5 | the lead: real messy records (60 s each) | | |
| 4:00 | 6 | poll | `poll:messy-format` live, then close | |
| 4:45 | 7 | the opus (30 s) | | |
| 5:15 | 8 | why now: DuckDB went mainstream (45 s; photo from Big Data LDN 2026) | | |
| 6:00 | 9 | stack on a laptop (45 s) | | |
| 6:45 | 10-12 | **Nigredo**: polite scraping, manifest | | `make replay` (8:30) |
| 9:45 | 13-15 | **Albedo**: before/after, dates, units, unpivot | | |
| 12:30 | 16-18 | **Citrinitas**: dedupe, blocking, Fellegi-Sunter | | |
| 15:15 | 19 | match game, 90 s | `match:m1`, `match:m3`: live, close, reveal each (`match:m5` spare) | |
| 16:45 | 20 | threshold, precision/recall (no poll: the time goes to Q&A) | | |
| 17:45 | 21-23 | **Rubedo**: dbt DAG, Iceberg, DuckDB | | `make history`, `make explore ...` (19:15) |
| 20:45 | 24-25 | **Assay**: the guess | `assay:a1` live, close, reveal | |
| 22:15 | 26-27 | reconciliation, assay report | | `make assay` (23:45) |
| 25:45 | 28 | when the assay fails | `poll:assay-fails` live, close | (`make demo-assay-fail` only if ahead) |
| 26:45 | 29 | takeaways | | |
| 27:45 | 30 | thanks, links, Q&A (about 2 min) | `qa_open`; `/screen/qa` on the slide | |

The speaker slide's 30 s came out of the two "lead" slides (75 s to 60 s each), so everything from the poll on
keeps its time. The "why now" slide's 45 s came out of the opus (45 s to 30 s) and the stack slide (75 s to 45 s),
so Nigredo still starts at 6:45 and nothing after it moves. The plan banks about 2 minutes for Q&A: the threshold
poll is gone, the match game plays two pairs, and `make demo-assay-fail` is optional. `poll:threshold` and `match:m5` are still in the worker content if you are ahead.
If you are more than 60 s behind at 15:15, play only `match:m1`. If you are behind at 23:45, show the report table
and skip `make assay`; the slide has the result. Never cut the Q&A below a minute.

## Live demos: exact commands

Run from the repo root. Each one is also shown on its slide in a "LIVE" box with the command.

1. **Slide 12, `make replay`** (about 23 s). Talk over the stage banners as they scroll. Expect
   `[assay] PASS: no error-severity check failed; 3 warning(s): ...` followed by the `[export] ...activities.json`
   line, which is the last line. (`Verdict: PASS` is only inside `reports/assay.md`.)
2. **Slide 23, Iceberg time travel**
   ```bash
   make history
   make explore SQL="select * from assay_police_vs_ons"
   ```
   `make history` lists the last 3 runs of `mart_food_hygiene_by_company` (with the matcher threshold each run
   used) and reads the previous run's snapshot with DuckDB. It shows a difference only if `make demo-time-travel`
   ran recently (959 rows at threshold 0.5 vs 735 at 0.9 in the current figures). `make history HISTORY_ARGS=`
   prints every table and every run.
3. **Slide 27, `make assay`**. Exit code 0; open `reports/assay.md` to show the table if there is time.
4. **Slide 28, `make demo-assay-fail`**. Copies `alchemy.toml` with the total tolerance tightened to 10% (the
   aligned gap is -11.7%), runs the assay into `deck/dist/assay-demo-fail/` and prints
   `alchemy assay exit code: 1 (expected 1)`. `alchemy.toml` and `reports/` are not touched.
5. Optional (Q&A), **`make demo-time-travel`** (about 40 s): two Iceberg runs at thresholds 0.9 and 0.5, then the
   history.

## Fallbacks

**Wifi dies / worker unreachable.** Carry on. Each worker slide checks the worker and swaps to its offline
fallback (poll options, the match pairs, the assay question). The answers (truth, matcher probability, official and
pipeline figures) stay as "?" until you click **reveal answers** in the fallback's header, so ask for a show of hands
first, then reveal. While the deck is still checking the worker (up to 2.5 s) only the header shows. The QR still
works for people with mobile data. The answers are also in the notes. (PDF/PPTX exports show the answers.)

**Worker up but misbehaving** (votes not arriving, screen stuck). In `/admin`: `reset` the activity, make it live
again. If still broken, open the deck with `?worker=http://127.0.0.1:9` (an absolute URL nothing listens on) so the
fallbacks show, and use hands. The override is remembered in localStorage: switch back with
`?worker=default` (back to https://devdottalk.assizedata.co.uk). `wrangler tail` from the worker directory shows errors, but do not debug on stage.

**A demo command fails.**
- `make replay` fails: say so, and show the result from the last run (`reports/assay.md`, the gold tables are still
  there). Do not run `make clean`.
- `make explore` fails (DuckDB file locked): close other DuckDB sessions, or show the result table on slide 26.
- `make history` shows one snapshot: the time-travel slide has the numbers from `make demo-time-travel`.
- Something hangs: Ctrl-C, "this is why we have a snapshot", move on. Every demo slide has its result printed on it.

**Laptop or Slidev dies.** Open `deck/dist/data-alchemy.pdf` (or the PPTX, which has the speaker notes) from the
USB stick on the venue machine. The PDF shows the offline fallbacks on every worker slide.

**Event photos.** Slide 8 shows Rose's photo from Big Data LDN 2026 (`deck/public/img/events/`, CC BY-NC 4.0 with the rest of the talk). If the file is missing, the web deck, PDF and PPTX show a "Big Data LDN 2026, Olympia" text panel instead.

**Projector resolution is odd.** The deck is 16:9 at 980 px canvas width and scales; check slide 22 (dbt DAG) is
readable.

## After the talk

- `/admin`: `qa_close`, then `reset_all` once you have the questions. The room data is deleted after 7 days anyway.
- Post the slides link and the repo link.
