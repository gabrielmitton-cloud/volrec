# H8 — The free feed's quotes give the same 30-day volatility as the consolidated feed's (OPRA), within ±0.10 points

**Registered:** 2026-12-04 (Fri), before the window opens on Mon 7 Dec 2026 and before any of its data exist; the
commit that adds this file is the proof. Approved by Gabriel in chat on Thu 3 Dec 2026 ("Yes, all as recommended": the
text and the seven decisions the draft put to him, recorded in the adjustment log); registered the next day, after the
cold re-read, which made three wordings exact and changed no definition (adjustment log, 4 Dec).
**Status:** registered - not yet read. The window runs Mon 7 Dec 2026 to Fri 29 Jan 2027; the reading runs on or after
Sat 30 Jan 2027 (item 9).
**Independently timestamped:** OSF, "Preregistration Template for Secondary Data Analysis", in the project
https://osf.io/n8y3z, frozen by Gabriel before Mon 7 Dec 2026: https://osf.io/nzshu (submitted 5 Dec 2026, 03:45 UTC,
22:45 on 4 Dec in New York; public, no embargo; its title and description corrected after submission, its answers and
files unchanged). *Link added 4 Dec 2026, as this line provided; OSF holds this file as registered, sha256
77749b88604b6ab52cc8dcabd535e6ddd88d38626e2d8e9e4e6d03d8ef098203.*
**Sample:** B (own panel): the eight surface funds, Mon 7 Dec 2026 to Fri 29 Jan 2027, 37 trading days.

Written 2 Dec 2026 by Vega from `H8-DRAFT.md` as Gabriel approved it on 4 and 5 Nov 2026 ("I approve the decisions";
"all the descions seem good to me"; item 7: "if u think it could actually stand to help the project then sure go for
it"), with two changes made on 2 Dec before any window data existed: the window moved to Mon 7 Dec, and the instrument
finished. The draft, with the decisions section this file replaces, is `docs/drafts/2026-12-02-h8-registration-draft.md`.
*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

## Why this hypothesis exists

The paper asks whether free options data loses precision through its quotes or through the choices made turning
quotes into a volatility number. H8 isolates the quotes: does the free feed's own quote data, put through the
registered estimator, give the same 30-day volatility as the consolidated market's (OPRA) quotes at the same moment,
for all eight funds the project records?

The provider describes the free feed as a free derivative of the OPRA feed whose quotes are not actual OPRA quotes,
and an Alpaca staff member has said on its forum that the data are randomised a little and can differ from OPRA
(12 Sep 2025 and 1 Feb 2026; staff statements, not contractual terms; all checked at source on 12 Oct 2026). So the
free feed is a deliberately altered copy of exactly the reference H8 buys, and H8 measures what the alteration costs
once quotes become a volatility number. No published measurement of that size turned up in the literature searches
of 9 and 12 Oct 2026.

## The hypothesis, stated before the window

**H8.** From Mon 7 Dec 2026 through Fri 29 Jan 2027, for each of SPY, QQQ, IWM, GLD, USO, TSLA, NVDA and AAPL, the
mean daily difference between the free feed's 30-day model-free estimate and the same estimate from OPRA quotes - the
same contracts, both feeds at the snapshot minute (`tools/h8_quotes.py`, S0s - S1s) - lies within **±0.10**
volatility points, shown by two one-sided tests at 5%. Each fund is reported; the headline is how many of the eight
show equivalence.

## Specification - frozen here

1. **Data.** The free feed: `data/surface.csv` as `surface.py` records it (each fund's strike band, the recorder's
   own rows, never edited). OPRA: Databento's consolidated NBBO for the same contracts, bought by the private nightly
   run (`tools/opra_reference.py --h8`: the eight funds, every recorded day from 9 Oct 2026 to 29 Jan 2027, priced
   first, its own $15.00 cap inside the $120 lifetime cap), trimmed to the recorded band's contracts - except USO, GLD
   and TSLA through 11 Nov, bought as whole chains while H7's and H5f's windows ran. Every file in the window is
   trimmed, and the reading selects the recorded band's contracts either way.
2. **Days.** The window's trading days under the project's one calendar (`panel_health.US_MARKET_HOLIDAYS`): 37, of
   which 18 in December and 19 in January. Thu 24 Dec (a 1:00 pm close; the recorders run before it, at 11:30 and
   11:40 New York, `record.EARLY_CLOSES`) is a trading day; 25 Dec, 1 Jan and Mon 18 Jan are holidays. A day
   recorded after the close (`panel_health.AFTER_CLOSE_DAYS`) is not measured. Days before 7 Dec are pilot days and
   never enter the reading.
3. **The daily gap** (`h8_quotes.day_pair`). The snapshot minute T is the median of the fund's free quote times that
   day (with an even count, the later of the two middle times), cut to the minute. For each contract in the fund's recorded band, OPRA's record nearest T within 120 s; a
   blank OPRA bid is a zero bid (the free feed writes 0), and a record with no ask is no quote. The contracts OPRA
   quotes then are the day's set. S0s is the registered estimator (`modelfree.model_free_30d`, the ±30% band) on the
   free feed's snapshot as recorded for that set, stale quotes included (what a user of the free feed sees); S1s is
   the same estimator on OPRA's quotes for the same set; r is the frozen 3.91% (`FRED_KEY=use-cache`). The gap is
   S0s - S1s, in volatility points.
4. **Measured days.** A fund-day counts when S0s and S1s both exist and are finite numbers. Otherwise it is not
   measured: listed by date with its reason, never filled. Every window trading day is accounted for exactly once per
   fund. A day with no fund-day names the source that is missing: recorded after the close, no free snapshot, no OPRA
   file, OPRA file empty (a file of zero bytes; adjustment log, 3 Dec), or no reading from its files; a day with a fund-day names each feed whose estimate is missing or not finite. The
   window is its trading-day calendar, not the span between its ends: a reading dated on any other day (a pilot day,
   25 Dec) is never counted, and two readings for one fund and day stop the reading.
5. **Minimum.** A fund with fewer than 30 measured days is reported as not measured and is not counted among those
   showing equivalence.
6. **The test** (`h8_quotes.verdict` and `tost`). Two one-sided tests at 5% on the mean gap. Newey-West (Bartlett)
   standard error at lag L, the whole number nearest 1.3√T, T being the fund's measured days (8 at T = 37, 7 at
   T = 30), taken in date order with a day not measured simply absent: nothing is filled, and the days either side
   become neighbours. Each one-sided p-value is fixed-b: the share of `analyze.fixed_b_null(T, L, 200000)`'s seeded
   draws (seed 20261008) at or beyond the statistic, in the direction tested; a draw equal to it counts. A fund shows
   equivalence when both p-values are below 0.05 (0.05 itself is not below). Student's t(T-1) one-sided p-values are
   printed beside, never in place. A fund whose gaps do not vary has no standard error and does not show equivalence -
   a rule, not an outcome of the test: gaps that never move mean a broken instrument, not perfect agreement; its days
   still count as measured. Nor does a fund whose Newey-West standard error is not a positive finite number. Its line
   says which.
   For scale only (simulated 2 Dec 2026 from the seeded null, no data): the one-sided 5% points are -2.161 and
   +2.156 at T = 37, L = 8, and -2.214 and +2.200 at T = 30, L = 7. At 200,000 draws a p-value near 0.05 carries a
   simulation error of about 0.0005.
7. **The headline**, in fixed wording: "H8: k of 8 funds show equivalence within +/-0.10 points (m measured)." m is
   the number of funds with at least 30 measured days (item 5). It is a tally of eight separate tests, not a joint 95%
   statement about all eight. Each fund's line gives its measured days, mean, Newey-West standard error, lag, both
   fixed-b p-values (to six places: 200,000 draws give steps of 0.000005) and both t(T-1) p-values, then its days not
   measured.
8. **The run.** `VOLREC_DATABENTO_DIR=~/Documents/volrec-licensed/opra python tools/h8_quotes.py --window`, on or after
   Sat 30 Jan 2027 (New York's date, whatever the host's clock says). It refuses to read anything before then; refuses
   a rate other than the frozen 3.91%, read from the cache only, before anything is read; waits as item 9 says; and
   refuses a reading in which no fund has a measured day. Any other flag is a usage error and runs nothing. The files
   that print it are pinned below.
9. **When it is read.** On the first day from Sat 30 Jan 2027 on which every window fund-day's OPRA file is on disk -
   each window day with a free snapshot, for each of the eight funds, except a day recorded after the close - and no
   later than Fri 12 Feb 2027 with whatever is in by then (a day still missing is listed as having no OPRA file). The
   run enforces this itself (`h8_quotes.READ_BY`): before 12 Feb, while a file is missing, it names the files it is
   waiting for and reads nothing; a refused empty reading names them too. A day's file is `OPRA_<fund>_<date>.csv`
   and a regular file: a copy under another name, or a folder of that name, is never read. A file on disk counts as in
   whether or not it gives an estimate; that is item 4's business. The output is copied into Result verbatim: by a path in `tools/record_verdict.py`, added and tested before
   29 Jan 2027, that imports this reading, never retypes it and changes no definition here; failing that, by hand, the
   run's output pasted whole beside the sha256 of the files that printed it (Gabriel, 3 Dec 2026: decision 3).
10. **Descriptive readings** (no bar, no test, never part of the verdict), over the same window fund-days:
    - *Item 5 - free minus OPRA at the money, bid / ask / mid* (`h8_quotes.quote_gaps`, `quote_line`; printed by the
      same run after the verdict lines). Contracts with the free row's moneyness (strike / spot) from 0.98 to 1.02,
      20 to 45 days to expiry and a positive free vega, which OPRA quotes at the free quote's own time (within 120 s,
      a blank bid read as zero). For each: (free - OPRA) / the free vega (per volatility point, as the feed gives
      it), in volatility points, for the bid, the ask and the mid (each feed's (bid + ask) / 2). Per fund, the median
      of each, pooled over contracts, with the count.
    - *Item 7 - the snapshot gap split by side* (`h8_quotes.sides`, `side_line`; same run). On the fund-days where
      S0s, S1s and the two mixed estimates are finite: puts swapped first (put part S0s - MPs, call part MPs - S1s) and
      calls swapped first (call part S0s - MCs, put part MCs - S1s), each order's means and mean absolutes beside the
      mean gap; the distance between the orders is the interaction, given to neither side.
    - *Item 6 - both feeds against Cboe's index at the snapshot minute* (`tools/h8_index.py`, run on or after Sat 30 Jan
      2027, New York's date, at the frozen rate, over the window's trading days only: a pilot day's file is never parsed; its own
      definition in `H8-DRAFT.md` item 6; its own $1.00 cap, ledger tag `-h8dbix`). USO/OVX, GLD/GVZ, AAPL/VXAPL,
      SPY/VIX, QQQ/VXN, IWM/RVX; the index files are bought and sealed nightly, each day priced first, and read only
      after the window closes. Its caveat stands: this project's estimator is not Cboe's, so a gap there mixes method
      with data.
11. **Pinned.** At registration, the sha256 of the two files that print the readings, unchanged since Thu 3 Dec 2026
    (`81b53c9`):
    `1e5deedf8c62df6f7b40847d906ecf4591084bff20b178c08a502e66ab8a72a1  tools/h8_quotes.py`
    `d4185ea47d0f585840fdf39956ce33123cb81cc8ed63355f92952e4fd0d66e90  tools/h8_index.py`
    `tools/index_timing.py`, which `h8_index` reads through, is already pinned by
    `hypotheses/2026-11-06-index-timing.md`. A defect found later gets a guard and a dated note beside it; these files
    are not edited.
*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

## Instrument readiness

(PROTOCOL.md, step 2.)
- **Finished Wed 2 Dec 2026**: the window, the reading (`--window`), and items 5 and 7 over the window; last changed
  Thu 3 Dec (the empty-file guard, in the adjustment log). **Cold re-read Fri 4 Dec 2026**, the calendar day after
  that last change: both pinned files read line by line against this text, with the shared code they call
  (`opra_reference.snapshot_minute` and `nearest`, `analyze.newey_west` and `fixed_b_null`); the window (37 days, 18
  and 19), the lags (8 at T = 37, 7 at T = 30), the bound, minimum, draws, seed, `READ_BY` and frozen rate, and item
  6's 5% points recomputed, each as stated; `tools/index_timing.py` still the sha256 its registration pins. No defect
  in the code; three wordings made exact (adjustment log, 4 Dec).
- **Known-answer tests.** `tools/test_h8.py`, 131 cases (49 until 2 Dec; 87 before the outside review that day; 110
  before its follow-up; 128 before 3 Dec's empty-file cases):
  identical quotes give a gap of exactly 0; a uniform 2-cent OPRA premium reads with the right sign; stale quotes are
  handled both ways; n_eff, the smallest detectable effect and the two one-sided tests against hand-computed values;
  the lag rule; fixed-b against t at
  lag 0; each one-sided test reads its own tail; ties and the 0.05 threshold on a null fixed by hand; item 7's split
  (a move on one side is all that side's part, exactly); and, since 2 Dec, the window (37 days, the holidays out),
  every window day accounted for once, both feeds finite, the 30-day minimum, the lag and the draws, no run before
  30 Jan, no empty reading, the calibration report kept to days before the window, and item 5's contracts and
  medians worked by hand (both band edges in, 0.97 / 1.03 / 19 days / 46 days / a blank vega / no OPRA record out).
  After the outside review (2 Dec): 25 Dec never counted, two readings for a day refused, each missing day's source
  named, the wait for every file until 12 Feb, the frozen rate only, New York's date at 00:30 UTC, 200,000 draws
  reaching the null from the run, a constant gap series told apart from one with no valid error, p-values to six
  places (9,999 and 10,000 tail draws), item 5 read from a real-layout surface file with own-time and snapshot-minute
  prices that differ and OPRA records 120 s and 121 s away, and one fund's descriptive lines in a full run worked by
  hand. After the follow-up review (2 Dec, evening): 3.9104% (3.910 to three places) and the text "3.91" refused as
  rates, the rate read from the cache whatever the caller's environment holds, a copy of a day's file under another
  name and a folder of a file's name never read, a day with no free band never opening its OPRA file, each feed
  named with what is wrong with its estimate, two readings dated 25 Dec set aside before they could stop the reading,
  a calendar read once, a refused empty reading naming the files still missing, each outside source counted apart
  (the rate, the free inventory, the fund-days), the command line's own dispatch, item 5's fixture with nanosecond
  stamps and a contract whose swap would show, item 7's two orders told apart, and two funds of different length
  reaching the null with their own T and lag. On 3 Dec: a day file of zero bytes (a purchase that came back empty) in
  for the wait but not measured, named "OPRA file empty" among the days not measured and, when no fund has a measured
  day, in the refusal itself. `tools/test_h8_index.py`, 57 cases (47 before the review, 55 before its
  follow-up, 56 before the 3 Dec fix) on synthetic files in Databento's index layout.
- **Real-format fixtures.** Databento's own header and padded OSI symbols, a BLANK for no bid; the free surface's own
  columns and number formats (moneyness to six places, whole days, a blank vega, a zero bid written "0",
  nanosecond quote stamps), copied from the recorded file on 2 Dec.
- **Report paths.** The calibration report has run on the real calibration data (10 Oct, 5 Nov). The window reading
  and its descriptive lines have run only on synthetic files: they refuse real data before 30 Jan, by design.
- **Auditor mutants** (each made the tests fail when applied alone, the file still parsing): h8-blank-bid-dropped,
  h8-tost-one-sided, h8-neff-ignores-rho, h8-cap-ignored, h8-trim-drops-header, h8-tost-uses-t, h8-fixedb-two-sided,
  h8-lag-rule, h8-reps-shared, h8-reps-not-passed, h8-tie-excluded, h8-tie-excluded-upper, h8-threshold-inclusive,
  h8-sides-swapped, -one-order, -nonfinite-kept, -not-printed, -minimum, -quote-time-set, -quote-time-quotes; the
  eleven of item 6's reader (nine h8index-*, timing-default-widened, timing-nonfinite-index); and on 2 Dec: h8-window-start-back, -ignored, -day-dropped, -one-feed-day, -nonfinite-kept,
  -opens-early, -empty-reading, -keep-dropped, -run-reps; h8-minimum-ignored, h8-unmeasured-counted,
  h8-bound-widened, h8-verdict-lag, h8-verdict-reps, h8-calibration-reads-window, h8-keep-ignored,
  h8index-own-window, h8-quotes-band-widened, -days-widened, -not-vega, -means, -not-carried,
  h8-descriptive-pilot-days and -not-printed; and after the outside review: h8-window-span, h8-duplicate-kept,
  h8-absent-generic, h8-tost-se-threshold, h8-no-se-reason-merged, h8-pvalue-4dp, h8-window-run-reps-hardcoded,
  h8-ny-clock, h8-rate-unchecked, h8-window-not-ready, h8-ready-deadline-late, h8-ready-waits-after-close,
  h8-quotes-snapshot-price, h8index-duplicate-kept, -pilot-fund-days, -pilot-bars, -utc-clock, -rate-unchecked and
  -no-window-file; and after the follow-up review: h8-rate-rounded, -rate-source-inherited, -copy-file-read,
  -dir-read-as-file, -empty-band-opens-opra, -ready-dir-counts, -empty-reading-unlisted, -dup-off-calendar-refused,
  -calendar-one-pass, -nonfinite-feed-unnamed, -absent-hides-nonfinite, -inventory-read-early,
  -cli-window-runs-calibration and -cli-unknown-flag-runs, with six re-aimed at the lines it rewrote
  (h8-window-ignored, h8-window-one-feed-day, h8-window-nonfinite-kept, h8-descriptive-pilot-days,
  h8index-one-feed-day, h8index-nonfinite-estimate); and on 3 Dec, h8index-uncovered-hides-estimate, h8-zero-byte-read,
  h8-empty-unnamed and h8-empty-reading-hides-empty: 92 in all.
  At registration `tools/audit.py` holds 420 mutants, these 92 among them. The full audit read 420 of 420 on Thu
  3 Dec 2026 on `c52731e`, which carries both pinned files as they stand; it is run again on this file's commit before
  that is pushed.
- **Data in hand.** OPRA for all eight funds every recorded day since 9 Oct 2026: $4.45 of H8's $15.00 cap spent by
  30 Nov, about $0.13 a trading day lately, so about $5 more to 29 Jan; the lifetime total was $88.02 of $120 on
  2 Dec. Index files (item 6): none bought yet; the first is 7 Dec's, on the night of Tue 8 Dec.
*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

## Noise floor

(PROTOCOL.md, step 3.) OPRA against itself one minute later, same contracts, registered estimator (mean
|S1n - S1b|), calibration 17 Sep - 8 Oct 2026: SPY 0.010, QQQ 0.009, IWM 0.007, GLD 0.004, USO 0.051, TSLA 0.015,
NVDA 0.014, AAPL 0.016 points. The bound of 0.10 is about 2x the largest floor (1.96x) and 6-25x the rest.

Practical yardstick: the median at-the-money (±2%, 20-45 days) half-spread in volatility points (half-spread / the
free feed's vega), at the snapshot minute, 17 Sep - 9 Oct 2026, OPRA (the real market) / the free feed:

| Fund | OPRA | free | free ÷ OPRA | contracts |
|---|---|---|---|---|
| SPY | 0.034 | 0.070 | 2.07 | 916 |
| QQQ | 0.066 | 0.086 | 1.31 | 894 |
| IWM | 0.102 | 0.130 | 1.27 | 586 |
| GLD | 0.315 | 0.309 | 0.98 | 758 |
| USO | 1.331 | 1.366 | 1.03 | 458 |
| TSLA | 0.305 | 0.371 | 1.22 | 254 |
| NVDA | 0.280 | 0.288 | 1.03 | 170 |
| AAPL | 0.420 | 0.416 | 0.99 | 264 |

So 0.10 is about three real SPY half-spreads, about one in IWM, and less than one in GLD, USO, TSLA, NVDA and AAPL:
the trading-cost reason supports 0.10 for the less liquid funds only (corrected 12 Oct 2026); the noise-floor reason
holds for all eight. The alternative, ±0.25, would pass trivially on the pilot and test little.
*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

## Smallest detectable effect

(PROTOCOL.md, step 4.) Calibration (S0m - S1, 14-16 days per fund - a close relative of the tested gap S0s - S1s,
not the same series, so the figures below are a guide): day-to-day sd 0.011-0.052, lag-1 autocorrelation
between -0.34 and +0.23. Over the window's 37 days the same sd and autocorrelation give n_eff = T(1 - ρ)/(1 + ρ) of
about 23 to 37 (negative ρ given no credit) and a smallest effect found 80% of the time, 2.8 sd/√n_eff, of 0.005 to
0.030 points (computed 2 Dec 2026 with `h8_quotes.n_eff` and `mde` from those published ranges, no new data). For the
equivalence test, roughly: with a standard error near sd/√n_eff (0.002-0.011) and 5% points near ±2.16, a fund shows
equivalence when its mean gap lies inside about ±0.077 (the noisiest) to ±0.096 (the quietest). The 2.8 sd/√n_eff
figure is the protocol's, for a test of a zero mean; what decides this test is where a fund's true mean sits: at the
edge of its region it shows equivalence about half the time, more often inside it, less often beyond (added 3 Dec
2026 after Ergo's review). The sample is long enough for the question; a fund whose true mean sits near the bound can
fail, which is what makes it a test.
*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

## Prior looks (every series and date range already seen)

All on days before the window; nothing of 7 Dec or later exists yet.
- **Calibration, 17 Sep - 8 Oct 2026** (10-12 Oct): the gap S0m - S1 and at the snapshot minute, the noise floor, sd,
  autocorrelation, n_eff and the smallest detectable effect per fund, and the yardstick above. Mean free - OPRA at the
  snapshot minute / mean |gap|, points: SPY +0.055 / 0.055; QQQ +0.038 / 0.038; IWM +0.092 / 0.092; GLD +0.015 /
  0.024; USO -0.016 / 0.047; TSLA +0.045 / 0.056; NVDA +0.078 / 0.078; AAPL +0.013 / 0.021. **Stated plainly:** free
  reads high on 7 of 8 funds, and IWM's pilot mean is close to the bound.
- **Item 5's pilot table, 17 Sep - 9 Oct 2026** (12 Oct; a one-off script, not kept): the at-the-money bid / ask /
  mid medians in `H8-DRAFT.md`. On SPY, QQQ and IWM the free bid sat on OPRA's bid while the free ask sat higher.
- **The 17 Oct re-check** (`docs/recheck-2026-10-17/h8.py`, the second implementation): the gaps identical on all
  eight funds over the same days, the yardstick identical on 7 of 8 (GLD within 0.002).
- **5 Nov 2026**: H8's calibration report on every OPRA file then on disk (14-18 Sep to 3 Nov, 32-34 fund-days per
  fund), including item 7's first reading (`H8-DRAFT.md`: about 60-70% of the gap with the puts on SPY, QQQ, IWM and
  GLD), and the same report on the calibration days before and after `fund_days` was introduced (byte for byte the
  same).
- **The SCCUR poster (21 Nov)** showed H8 only as a labelled pilot (free reads high on 7 of 8), from the figures above.
- **The private nightly compare** (`opra_reference.py --all --compare`, every weekday since late September): quote-level
  aggregates of the free feed against OPRA for the funds whose wide days it buys (USO and TSLA: the mid's distance as
  a share of OPRA's spread, zero-bid counts, the lift in the wings), saved in the private repository
  (`reports/compare_<date>.txt`) and on the private run's page. It is not H8's statistic and does not compute a
  volatility. It keeps running through the window (Gabriel, 3 Dec 2026: decision 4); its window-day output is not opened for
  anything bearing on H8 until H8's reading is recorded.
- **1-4 Dec 2026**: OPRA files are bought as before; no reading of them has been run. They are pilot days. (The
  calibration report's before-and-after comparisons of 2 and 3 Dec ran on this Mac's OPRA files, the latest dated
  11 Nov 2026, so they read no December day; only their sha256 was compared.)
- **How the looks shaped the specification:** the bound's noise-floor reason and the 30-day minimum came from the
  calibration; the window was moved by the calendar, not by any data; no fund, day or estimator was chosen after a
  look.
*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

## What would falsify it

Per fund: both fixed-b p-values below 0.05 - the fund **shows equivalence** within ±0.10 points; otherwise it **does
not show equivalence** (a FAIL for that fund), reported with its mean and p-values; fewer than 30 measured days -
**not measured**. The result is the count of the eight. Nothing is re-run with another bound, window, lag or draw
count; a fund near the bound is reported as it reads. A FAIL is a result.

## Explicitly NOT in this hypothesis

A joint statement about all eight; any trading edge or forecast; days before 7 Dec; any fund outside the eight; the
quote-time gap S0m - S1 (the calibration measure, not the test); the nightly compare; any change to the estimator,
its band or the rate; items 5, 6 and 7 as evidence for or against H8 (they describe, they do not decide).

## Adjustment log

- **10 Oct - 5 Nov 2026 - the draft** (`H8-DRAFT.md`): the bound, the lag rule and fixed-b, the count as headline,
  the 30-day minimum, items 5, 6 and 7; approved by Gabriel on 4 and 5 Nov, before any window data existed.
- **Wed 2 Dec 2026, before any window data existed - the window moved.** The draft's window was 1 Dec 2026 - 29 Jan
  2027 (41 trading days) with registration planned for Tue 24 Nov; the registration was not done before 1 Dec (missed
  in the Thanksgiving-week sessions, found on 2 Dec). A window is committed before its data exist (PROTOCOL.md step 5),
  so it now opens on Mon 7 Dec: 37 trading days, the end unchanged. 1-4 Dec become pilot days; none has been read.
  Decided by Vega under Gabriel's go-ahead (his to veto); 7 Dec rather than 3 or 4 Dec leaves the one-day wait, the
  cold re-read, his approval and the OSF freeze room to happen in that order.
- **Wed 2 Dec 2026, before any window data existed - the instrument finished.** The window reading built as the
  draft specifies; items 5 and 7 given their window paths (item 7 had a calibration path only; item 5's reader was
  built for the first time, with the 12 Oct table's definition). No definition changed.
- **Wed 2 Dec 2026, before any window data existed - the outside review** (gpt-6.2-astra, reasoning ultra; 14
  findings, all taken). The run now enforces item 9's wait and refuses a rate other than 3.91%; the window is read as
  its calendar (a 25 Dec row was counted before); two readings for a day are refused; a missing day names its
  source; a varying series is tested whatever the size of its standard error (the old cut-off, 1e-8, was not in the
  specification), and an invalid one is named apart from a constant one; p-values print to six places; the index
  reading reads New York's date, the frozen rate and window days only; item 1 records the whole-chain exception. Items
  1, 4, 6, 7, 8 and 9 above say so. No bound, window, minimum, lag, draw count or estimator changed.
- **Wed 2 Dec 2026 (evening), before any window data existed - the follow-up review** (the one allowed;
  gpt-6.2-astra, reasoning ultra; 17 findings: 15 fixed, one wording fixed here, one needing no change). The run now
  takes the rate from the cache only and refuses one that merely rounds to 3.910%; reads a day's OPRA file only under
  its exact name and as a file (a copy under another name could stand in for a missing day); names each feed whose
  estimate is absent or not finite; sets readings off the calendar aside before refusing two for one day; reads a
  calendar once; lists the files still missing when it refuses an empty reading; and refuses an unknown flag. Items 4,
  8, 9 and 10 above say so (item 10: the index reading runs on or after Sat 30 Jan 2027, as its gate already did). No
  bound, window, minimum, lag, draw count or estimator changed; the calibration report printed the same, byte for
  byte, before and after.
- **Thu 3 Dec 2026, before any window data existed - an empty day file.** A purchase that comes back empty leaves a
  file of zero bytes, and the reader stopped on it with a traceback (`StopIteration` in the shared loader) instead of
  reading on. Such a file still counts as in for item 9's wait (file presence alone decides, as written); its day is
  not measured and is named "OPRA file empty" among the days not measured, and in the refusal itself when no fund
  has a measured day (Astra's review of the fix, the same day). Found by an outside reader (Amazon's Ergo) on 2 Dec;
  decided by Vega under Gabriel's go-ahead (his to veto). The shared loader, which H5f and H7 also read, is
  unchanged. No bound, window, minimum, lag, draw count or estimator changed; the calibration report printed the same,
  byte for byte, before and after (29 lines, the same sha256, on the pilot days on this Mac).
- **Thu 3 Dec 2026, before any window data existed - his approval.** Gabriel answered the draft's seven decisions in
  chat: "Yes, all as recommended". (1) The text approved. (2) The window starts Mon 7 Dec. (3) The verdict is copied in
  by a `tools/record_verdict.py` path added and tested before 29 Jan 2027, or by hand, as item 9 says. (4) The nightly
  compare keeps running, disclosed, its window-day output unopened for H8 until the reading is recorded. (5) He freezes
  this file on OSF before Mon 7 Dec. (6) The site's window line reads 7 December, corrected on 3 Dec at his yes to the
  preview. (7) The matching rule stays as item 3 writes it: OPRA's record nearest T within 120 s, which can be a record
  up to two minutes after T when T's own minute has none - the rule H5f and H7 used; how often H8 takes a later record
  has not been measured.
- **Fri 4 Dec 2026, before any window data existed - the cold re-read and registration.** The re-read found no defect
  in the code. Three wordings were made exact, each to what the code already does: item 3, the median of an even count
  of quote times is the later middle time (`opra_reference.snapshot_minute`); item 4, an empty OPRA file is among the
  sources named (the 3 Dec entry above); Prior looks, the 2 and 3 Dec comparisons read no December day. His answers,
  the pinned sha256, the auditor's count and three Databento credit lines (the project's rule for a section
  naming OPRA beside a figure) filled in; the decisions section removed. No bound, window, minimum, lag,
  draw count, estimator or rule changed. Decided by Vega under Gabriel's go-ahead (his to veto).

## Result

*(Filled in after the reading.)*
