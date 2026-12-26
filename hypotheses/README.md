# Pre-registered hypotheses

One file per hypothesis, named `YYYY-MM-DD-hN-slug.md`, **written and committed
before the join that tests it is ever run**. The commit date is the evidence
that it was pre-registered; that is the whole point of this directory.

## The rules these files exist to enforce

1. **Write the hypothesis before running the join.** Date it. Commit it.
2. **Log every post-hoc adjustment** to a threshold, window, or category set in
   the same file, with a timestamp. That is the p-hacking engine starting up and
   it is much easier to start now that an annotation layer exists.
3. **Three or more adjustments to one hypothesis = abandon it**, and report the
   abandonment in the write-up. An abandoned hypothesis honestly reported is
   worth more than a surviving one that was quietly reshaped.
4. **Nothing moves from `/annotations/` to `/features/` without a hypothesis
   here, dated before the join.** See `annotations/README.md`.
5. **Any pooled test across tickers demeans the cross-section by date and
   clusters standard errors on date.** Undemeaned pooling rejected a *true null*
   63.8-93.0% of the time in this project's own simulation (`analyze.py
   --simulate`). This is not a stylistic preference.

## Status

| id | hypothesis | registered | tested | outcome |
|---|---|---|---|---|
| H1 | VRP is positive on Cboe vol indices, 2016-2026 | 2026-09-06 | 2026-09-07 | H1a holds (9/11, p<0.05); H1b holds but mixed, read the caveat; H1c holds |
| H4 | Hedged gains negative, vary by moneyness, relate to volume | 2026-09-13 | not yet | registered before surface.csv had any rows; **strike 2 of 3** on 8 Oct (calendar carry, BK dividends; strike 1 on 23 Sep: runs break on a missed trading day); its date row is no test while runs overlap (23 Dec 2026, see the file) |
| H3 | Free-data model-free variance reproduces the Cboe index | 2026-09-12 | 2026-11-13 (reading of record, series to 11 Nov) | **H3a HOLDS** (pooled mean absolute gap 0.708 over 205 readings on 41 days; bar under 1.0); **H3b HOLDS** (mean gap -0.444; registered negative); **H3c HOLDS** (slope +0.0455 per index point, one-sided p 0.0104, wild cluster bootstrap); Benjamini-Hochberg: H3a holds on 4 of 5 funds (USO, 1.767, is over the bar), H3c on 3 of 5. Running readings before it, to date: 0.598 over 165 to 30 Oct, 0.40 over 80 on 8 Oct, 0.53 over 30 on 23 Sep (frozen scorer); first wide reading OUTSIDE its bracket - contamination, as the registered grid anticipated |
| H5 | The cost of free data is in the wings, and it is the estimator's zero-bid handling, not the quotes | 2026-09-19 | H5a holds weakly, H5b holds (23 Sep); H5f holds (25 Sep); H5e fails (final, 12 Nov); H5d holds (read late, 26 Dec) | H5a and H5b at their three-day minimum: 0.40 of a spread pooled (0.67 where both feeds bid), 36 of 36 missing bids shared (corrected 17 Oct for a Bloomberg-reader bug, verdicts unchanged: 0.33 over 179, 0.67 where both bid, 44 of 44); registered after one wing day, which the file states in full; H5e (23 Sep, judged from 23 Sep) and H5f (23 Sep, before any OPRA data) added; H5e's estimator is ABG (2015)'s RX*; **H5e first verdict FAILS (8 Oct): 0.90 vs 0.5, 2 of 10**; **H5e FINAL FAILS (12 Nov): 0.91 vs 0.5; closer than the registered estimate on 26 of 35 days**; H5f holds (25 Sep; H5f-a exactly on its 0.5 bar, H5f-b 64 of 64); **H5d HOLDS (26 Dec), a late reading, its window's end (11 Nov) named after the data**: +0.642 points of inflation for each empty wing bid (170 underlying-days on 38 dates, one-sided p under 0.0001), none on the 75 underlying-days without one (bar under 0.05); almost all of the size is USO's, +0.020 an empty bid without it |
| H2 | Variance rather than volatility formulation, per Carr & Wu (2009) | 2026-09-09 | 2026-09-09 | H2a holds as recorded, but raw variance is weakest (t=2.1) and log variance strongest (t=16.3); **not robust: clustered on date (28 Oct companion), raw variance t 1.34, p 0.18**; H2b NOT supported; registered, still unadopted |
| H6 | Implied vol forecasts next-day range better than a technical-levels rule (ATR 14) | 2026-10-08 | 2026-10-09 | **H6a FAILS** (ATR lower error in 9 of 9; IV overshoots the range's level 1.6-2.3x); **H6b HOLDS** (IV's gap shrinks after spikes); exploratory: IV's timing error is smaller in 8 of 9 |
| H7 | The free feed through Cboe's own rules reproduces OVX/GVZ | 2026-10-08 | 2026-11-13 (read once over 9 Oct - 11 Nov) | **H7a FAILS** (free and full-market rebuilds differ by 0.316 for USO and 0.034 for GLD, over 24 days each; bar 0.25 each); **H7b HOLDS** (GLD's free rebuild 0.172 from GVZ's close; bar 0.30); H7c descriptive: USO's free rebuild minus OVX averaged -0.244 over 24 days. Companion (added 17 Oct, before any reading; descriptive): on the strikes both feeds carry the rebuilds differ by 0.132 (USO) and 0.061 (GLD); Cboe's walk ran past the free file's +/-60% edge on 24 of 24 days. Registered before the first monthly-leg row, as an exception to the 11 Nov rule (Gabriel); ~$1 of OPRA approved |
| timing | How much of H5e's and H7's gaps is OVX/GVZ moving after the snapshot - DESCRIPTIVE, no test or bar, so no H number | 2026-11-06 | 2026-11-13 (read once, after both verdicts) | 16 days, 21 Oct - 11 Nov 2026. At the snapshot minute the full-market rebuild sat a mean absolute 0.021 from OVX and 0.010 from GVZ (free feed 0.369 and 0.037); the indices then moved a mean absolute 0.630 (OVX) and 0.207 (GVZ) before the close; H5e's skip-only estimate was already 1.117 from OVX at its minute. Describes the verdicts' gaps and changes neither. Registered the day its reader was finished, at Gabriel's choice: PROTOCOL step 2's wait of a day not kept, and logged |
| H8 | The free feed's quotes give the same 30-day volatility as the consolidated feed's (OPRA) on the same contracts at the same minute, within +/-0.10 points, fund by fund (eight funds) | 2026-12-04 | not yet (window 7 Dec 2026 - 29 Jan 2027; read on or after 30 Jan 2027) | registered before its window opened; headline: how many of the eight show equivalence. Pilot (17 Sep - 8 Oct 2026, before the window): free read high on 7 of 8 funds, IWM's mean close to the bound. On OSF: https://osf.io/nzshu |
| H11 | The free feed's recipe travels, within H3's own limit of 1.0 point: to Apple against VXAPL on H3's days (H11a, a secondary-data analysis), and on new days to the same five funds (H11b) and to Apple (H11c) | 2026-12-26 | H11a holds (read once, 26 Dec, after its OSF freeze); H11b not yet (window 1 Feb - 30 Mar 2027, read once from 31 Mar 2027); H11c not yet (the same window, read with H11b) | **H11a HOLDS (26 Dec), a secondary-data analysis**, its days recorded before it was registered: Apple's estimate a mean absolute 0.296 points from VXAPL's close over H3's 41 days (bar under 1.0; one-sided p under 0.001), mean gap -0.129, 95% interval 0.040 to 0.551; one name, and a pass was expected. H11b and H11c are prospective. Registered after a cold re-read that found no defect; frozen on OSF before any reading (https://osf.io/j7u85) |

*Bloomberg figures: Source: Bloomberg Finance L.P. OPRA and intraday index figures: Data provided by Databento. Index closes: Cboe Global Markets. Aggregates only.*
