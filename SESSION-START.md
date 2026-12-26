# Session start — one screen, read this before anything else

volrec measures what free, retail-grade option data costs a researcher, against
authoritative references (Cboe's published indices, Bloomberg). It runs itself; a
session's job is to read results, answer a question, or do one bounded thing.
(OPS-AGENT.md item 5, 23 Sep 2026. It holds only what does not go stale.)

## Read in this order, and stop as soon as you know enough

1. **This file.** New hypotheses follow `PROTOCOL.md`; the paper plan is `PAPER-OUTLINE.md`. H8 was
   registered Fri 4 Dec 2026 (`hypotheses/2026-12-04-h8-free-feed-vs-opra-quotes.md`; window Mon 7 Dec 2026 - Fri
   29 Jan 2027, read from Sat 30 Jan; history in `H8-DRAFT.md`); it is on OSF (https://osf.io/nzshu), as are H5e and H7
   (https://osf.io/z5gfu) and the descriptive timing measurement (https://osf.io/4mcgf, 6 Nov). H11 (Apple, and new days)
   was registered Sat 26 Dec 2026 (`hypotheses/2026-12-26-h11-free-feed-apple-and-new-days.md`, https://osf.io/j7u85). H11a was
   read once that day and holds (0.296 against 1.0); there is no second reading. H11b and H11c run Mon 1 Feb - Tue 30 Mar 2027,
   read once from Wed 31 Mar: until then `tools/h11_reader.py` is not run, in any mode. The faculty memo is `DESIGN-MEMO.md`; every
   data source's terms are in README, "Data availability".
2. **The live state** - never trust a document for it:
   `.../python3 tools/daily.py` -> did today land, 0 fail / n warn, the H3 reading,
   the H5e tally, and ALL CLEAR or LOOK AT.
3. **HANDOFF.md section 18** - the current state, status table and dated next steps.
   Section 17 and earlier are history: read them only when a task needs the reasoning.
4. **The hypothesis file the task touches**, in `hypotheses/`.

## Commands (always the framework python; Homebrew's has no `requests`)

    PY=/Library/Frameworks/Python.framework/Versions/3.14/bin/python3
    $PY tools/daily.py                           # the whole daily check
    $PY tools/pressure_test.py                   # before and after ANY change: 0 fail (~16 s)
    FRED_KEY=use-cache $PY modelfree.py --wide   # H3 + H5e; without the prefix r=0
    FRED_KEY=use-cache $PY hedged.py             # H4, descriptive: its date row overlaps (tools/h4_overlap.py)
    $PY tools/bloomberg_prep.py --date YYYY-MM-DD      # before a terminal session
    $PY tools/bloomberg_compare.py --date D --pull-time HH:MM   # after one
    $PY tools/opra_reference.py --date D --dry-run     # Databento: cost first, always
    $PY tools/opra_reference.py --all                  # fetch what Databento has released
    $PY tools/opra_reference.py --all --compare        # free feed vs OPRA, same minute
    $PY tools/daily.py --notify                        # and text the verdict (tools/notify.py)
    $PY tools/audit.py -j 6                            # break every safeguard, prove each check fails (about 50 min here, 24 Dec; -k NAME for one)
    $PY tools/independent_check.py                     # a second, independent implementation agrees with every reading
    $PY tools/paper_build.py                           # the paper draft, checked and typeset, into .codex-reviews/held/paper/

`analysis/` runs in `.venv` instead. Pushes to main run the pressure test through
`tools/hooks/pre-push` (install per clone: `git config core.hooksPath tools/hooks`).

## What runs unattended (UTC; all weekdays unless noted)

| what | when | if it goes wrong |
|---|---|---|
| `record.yml` (ATM panel) | 14:30 New York (18:30 UTC in summer time, 19:30 from 2 Nov; 11:30 on an early close), started by cron-job.org (`workflow_dispatch`); GitHub's 14:47 UTC cron is the backup, and stands aside if it starts before 14:45 New York | `freshness` FAILS on a missed day, and emails |
| `surface.yml` (strike surface, wide band, from 9 Oct the monthly USO/GLD legs) | 14:40 New York the same way; 14:57 UTC cron backup | same |
| `guard.yml` (15 Oct 2026) | after every record/surface run (each recorder's completion is the other's timer; a stood-aside GitHub backup counts too), and at 15:00 + 15:20 New York via cron-job.org (12:00 on early closes); one queue; never before a recorder's own trigger slot | confirms a missing day from the DATA, re-runs the recorder once, then pages Gabriel (Pushover): RED only if the day can still be saved |
| healthchecks.io (outside GitHub, 25 Sep; Pushover since 15 Oct) | expects pings from freshness, health and volrec-licensed; from the guard too ("today is on main", by 15:10 New York) once Gabriel adds the `HC_DAY` secret | pages Gabriel if one of those jobs never runs at all |
| `freshness.yml` | 20:00 and 23:00 daily (GitHub runs both 2-5 h late) | installs nothing, on purpose; emails on a red X; no phone alert (health sends it) |
| `health.yml` | 23:37 | the full daily check; emails on any FAIL or crash |
| ~~launchd `com.volrec.daily`~~ | - | retired 23 Oct 2026; Pushover (`tools/alert.py`) carries the daily alert |
| `volrec-licensed` daily.yml (private repo) | 23:05 UTC, a second pass at 03:05; once Sat 30 Jan 2027, 23:05, for H8 | OPRA fetch (USO/TSLA wide days, H7's monthly legs, H8's eight funds; from the 8 Dec run H8's six indices, 7 Dec onward) + registered verdicts; reports days Databento has still not released 5+ days on; opens an issue there |
| auditor routine (Claude, cloud) | Mondays 16:30 UTC | `tools/audit.py` + doc drift; notifies only on a problem |

## Standing rules - these are not up for re-argument without new, dated evidence

- **Never adjust a registered threshold, bucket, bar, band or window.** Post-output
  changes to a hypothesis are logged; three of them and it is abandoned.
- **Never edit record.yml or surface.yml's `schedule:` on a day whose run is
  needed.** The cron is held as-is through H8's window, to Fri 29 Jan 2027 (Gabriel, 23 Sep; renewed
  12 Nov 2026, `CRON_MARGIN_ACCEPTED`).
- **The recorders install exactly `requirements.txt`'s pins** (requests 2.34.2, urllib3 2.8.0; locked
  22 Nov 2026, Gabriel's yes). Change the three files together, after a day's run has landed. The
  pressure test fails on a pin they do not share, and on any new step before a recorder or new setting
  in its workflow or job.
- **Phone alerts are Pushover (tools/alert.py), four levels.** RED (repeats every 2 min for 1 h until
  acknowledged) only from the guard, only while a day can still be saved; YELLOW = look today; NOTICE =
  news (a verdict, a recovered day); GREEN = the quiet daily all-clear - a weekday without one means the
  alert pipe is broken. Every alert is confirmed from the data first. Test: run guard.yml by hand with
  "test_alerts" ticked.
- **No hand pushes to main between 14:15 and 15:15 New York on weekdays** (11:15-12:15 on an early close).
  The recorders commit then; on 15 Oct 2026 a hand push rejected record.yml's snapshot (re-run before the
  close; record.yml now rebases and retries). Since 31 Oct the pre-push hook refuses such a push
  (`tools/push_window.py`, New York time, so the clock change cannot move it). If a recorder fails before
  16:00 New York, `gh workflow run record.yml` recovers it.
- **Licensed data never enters the repo.** Bloomberg exports live in
  `~/Documents/volrec-bloomberg`, Databento data in `~/Documents/volrec-databento`,
  interlibrary-loan papers in `~/Documents/volrec-papers`, keys outside the repo.
  Publish aggregates only; Bloomberg figures carry "Source: Bloomberg Finance L.P.",
  OPRA figures "Data provided by Databento". When a file arrives, `git status` first:
  licensed files have landed in the repo root three times.
- **Operations, never search.** Tools may run, check and report. Nothing proposes,
  ranks or tests a hypothesis that is not already registered.
- **Report numbers before recommending.** Label anything seen after the fact.
- **Never change the recorder's ticker universe.** It is frozen.
- **Check prior art before calling anything new.** The day count (textbook) and
  H5e's estimator (Andersen, Bondarenko & Gonzalez-Perez 2015) were both prior art.

## Where things live

- `data/` the recorded panels (the irreplaceable part), written only by the recorders
- `hypotheses/` one file per registered claim, with its adjustment log
- `tools/` everything that checks, compares or reports; `tools/hooks/` the pre-push hook
- `OPS-AGENT.md` what the operations layer is and is not allowed to do
- `BLOOMBERG-MONDAY.md` the ranked terminal asks
