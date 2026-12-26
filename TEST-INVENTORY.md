# Every test this project ran (the count the paper must disclose)

Created 16 Oct 2026 after the cold review: a reader can only judge the results knowing how many tests
were run in total. This is the skeleton of the paper's section 5 table. Verdicts are copied from the
hypothesis files, never re-judged here; p-values and intervals are filled at write-up time
(`tools/describe.py` for the daily series; each file's own statistic otherwise), and the Holm column
comes from `describe.holm()` over the confirmatory rows. **No bar, window or verdict changes.**

Roles: **confirmatory** = forward-looking, registered before its data existed (the paper's question);
**validation** = the method checked on a known result; **side** = registered, answers a side question;
**secondary data** = registered before its effect was estimated, on days already recorded (PROTOCOL.md, step 5);
**descriptive** = no prediction registered; **exploratory** = lab/, its own registration, outside the paper's
question.

| test | role | file | verdict (as recorded) | p / interval | Holm (confirmatory) |
|---|---|---|---|---|---|
| H3a | confirmatory | hypotheses/2026-09-12-h3-free-data-model-free.md | holds (reading of record, 13 Nov): 0.708 over 205 readings on 41 days, bar 1.0; BH 4 of 5 (USO over) | | |
| H3b | confirmatory | same | holds (13 Nov): mean gap -0.444, registered negative | | |
| H3c | confirmatory | same | holds (13 Nov): slope +0.0455, one-sided p 0.0104 (wild cluster bootstrap); BH 3 of 5 | | |
| H5a | confirmatory | hypotheses/2026-09-19-h5-wing-quote-quality.md | holds, weakly (23 Sep); registered after one wing day | | |
| H5b | confirmatory | same | holds (23 Sep) | | |
| H5c | descriptive | same | descriptive | - | - |
| H5d | confirmatory | same | holds (read once, 26 Dec 2026, **late**: found unread on 25 Dec, its window's end, 11 Nov, named that day, after the data): +0.642 points an empty bid over 170 underlying-days on 38 dates, one-sided p under 0.0001; none on the 75 without one; +0.020 an empty bid without USO | | |
| H5e | confirmatory | same | FAILS: first verdict 8 Oct; FINAL 12 Nov, 0.91 against 0.5, closer on 26 of 35 days | | |
| H5f-a | confirmatory | same | see file (sat exactly on its bar, 0.500) | | |
| H5f-b | confirmatory | same | see file | | |
| H5f-c | confirmatory | same | see file | | |
| H7a | confirmatory | hypotheses/2026-10-08-h7-free-feed-cboe-replica.md | FAILS (13 Nov): USO 0.316, GLD 0.034, bar 0.25 each | | |
| H7b | confirmatory | same | holds (13 Nov): 0.172, bar 0.30 | | |
| H7c | descriptive | same | descriptive, as registered: -0.244 over 24 days | - | - |
| H8 | confirmatory | hypotheses/2026-12-04-h8-free-feed-vs-opra-quotes.md | not yet (window 7 Dec 2026 - 29 Jan 2027, read once after it) | | |
| H11a | secondary data | hypotheses/2026-12-26-h11-free-feed-apple-and-new-days.md | holds (read once, 26 Dec 2026, after the OSF freeze): Apple 0.296 from VXAPL's close over H3's 41 days, bar 1.0, one-sided p under 0.001 | | - |
| H11b | confirmatory | same | not yet (H3's five funds on new days, 1 Feb - 30 Mar 2027; read once from 31 Mar 2027) | | |
| H11c | confirmatory | same | not yet (Apple on the same new days; read once from 31 Mar 2027) | | |
| timing | descriptive (registered 6 Nov) | hypotheses/2026-11-06-index-timing.md | read once 13 Nov; describes H5e's and H7's gaps, no test | - | - |
| H1a | validation (11 pairs, BH and BY inside) | hypotheses/2026-09-06-h1-vrp-long-sample.md | holds, 9 of 11 | | - |
| H1b | validation | same | holds on the stated test, picture mixed | | - |
| H1c | validation | same | holds | | - |
| H2a | side | hypotheses/2026-09-09-h2-variance-formulation.md | holds as recorded; NOT robust - clustered on date (28 Oct, run 40720872275) raw variance t 1.34, p 0.18; logs t 10.99 | | - |
| H2b | side | same | not supported; on its registered statistic (per-pair autocorrelation, 28 Oct) the log form is lower on 3 of 11 | | - |
| H2c | side | same | see file | | - |
| H4a | side | hypotheses/2026-09-13-h4-hedged-gains-across-the-surface.md | not yet (strike 2 of 3); its date row is no test while runs overlap (23 Dec 2026) | | - |
| H4b | side | same | not yet | | - |
| H4c | side | same | not yet | | - |
| H6a | side | hypotheses/2026-10-08-h6-implied-vol-vs-technical-levels.md | FAILS | | - |
| H6b | side | same | holds | | - |
| TimesFM | side (analysis/) | CLAUDE.md, HANDOFF | FAILS against HAR | | - |
| P1-P5 | exploratory (lab/) | lab/REGISTRATION.md | P1 fails, P2 holds as written, P3 holds, P4 fails, P5 holds among funds with a paper profit | | - |

Not a test of any hypothesis, and not counted below: **the reproduction check** (17 Oct 2026). Every
recorded number was computed a second time by an implementation written from the registration text,
sharing no code with the reader that produced it:

| test | how | result |
|---|---|---|
| H3, H5e, H7 | `tools/independent_replica.py` vs modelfree / h7_reader, same data | 661 of 661 values agree (largest gap 0.0009, one exact strike tie); over the complete windows, the workflow's companion step of 13 Nov 2026: 1302 of 1302 |
| the page's results (13 Nov 2026) | the headline, the ledger's H3, H5, H7 and timing rows and the out-of-sample OPRA notes are generated from the hypothesis files by `tools/site_results.py`; the pressure test compares page and files on every push, and holds where the passages sit: their place in the page, the in-sample paragraph above the H7 note, the ledger function (pinned by its fingerprint), no verdict of theirs stated elsewhere, no style that hides them (159 known-answer cases) | the ledger had still read H3 "0.41 ... to 9 Oct" and H7 "Collecting"; generated since, so a recorded number and the page cannot part. Two Astra reviews (13 Nov) made sixteen findings, a test fixture copying a licensed per-day line among them and the rest ways a wrong, hidden or contradicted figure could still pass; all were fixed (HANDOFF 18, 13 Nov) |
| licensed values by value (24 Dec 2026) | `tools/close_scan.py` compares every tracked file but `data/` and `hypotheses/` with the local, git-ignored closes, on the date's line and the next | 25 lines found (made-up inputs of four test programs, two drafts), their levels invented since; none on 24 Dec; run by the pressure test before every push. 26 Dec: two lines of invented levels tripped it by chance, once one more index's closes had been loaded here; moved to 220 and above |
| H5f | exact fractions on the same OPRA files | every figure identical; H5f-a's median is exactly 1/2 (226 below, 34 on, 206 above) |
| H5a, H5b | a second Bloomberg-export reader | **found a reader bug** (an omitted cell dropped the put; fixed 17 Oct). Corrected: H5a 0.33 over 179 (was 0.40 over 169), H5b 44 of 44 (was 36 of 36); both verdicts unchanged |
| H5d (26 Dec 2026) | second implementation's estimates and a separate regression (`docs/recheck-2026-12-26/h5d.py`), same data | 21 of 21 recorded lines reproduced: the slope, its t and p, every count and each name |
| H11a (26 Dec 2026) | second implementation's estimates, Cboe's files parsed again and a separate standard error (`docs/recheck-2026-12-26/h11a.py`), same data | 8 of 8 exact figures reproduced, the five-fund check among them; the two that rest on simulated draws agree: the interval's ends within 0.002, p 0.0001 from ten times the draws |
| the same reader bug, everywhere else (11 Nov 2026) | every Bloomberg figure on the public page and in H3's and H5's after-data sections re-read with the fixed reader; `tools/site_bloomberg.py` now compares the page with the reader on every push | the page had kept 11 old figures (three table rows, the day count, the 21-month block) and one narrative sentence; corrected beside the originals. H5c's descriptive readings move inside its 25% on every matched day (22 Sep: 2.6%, not 30%); the day count's pooled figures move in the second decimal (542 contracts, +1.14, R-squared 0.870); the 21-month block is +0.96 on 109 contracts. No verdict and no conclusion changes |
| H1, H2 | second implementation on a SECOND price source (Yahoo); the project's code on that same data matches it exactly | every count and conclusion reproduced; H2a's raw-variance form is vendor-sensitive (p 0.074 on Yahoo, 0.033 on Alpaca); H1c's 87.3% counts flat days as positive (strictly positive 87.1%) |
| H6 | second implementation, second price source | same N in all 9 pairs; H6a fails 0 of 9, H6b holds (-0.084 vs -0.089) |
| H4 | second implementation, same data | 8,977 runs; every bucket, the pooled mean and the date row identical |
| TimesFM | re-scored from the saved forecasts (the model was not re-run - FRED terms) | -3.9% and 52.9%, identical; all 225 targets re-derived |
| lab P1-P5 | full rebuild from the raw OPRA files | 627 of 628 trades identical (one exact strike tie); P3 identical; Leak Map identical at 5% and 20% (every Shapley leak, range and called month - so P1, P2, P5); Break-Even crossings identical; P4 fails 1 of 5 as recorded (from ~2,500 raw weekly chains); stress: block 1.0, crash replays exact, bootstrap within Monte Carlo noise |
| H8 (pilot days; registered 4 Dec 2026) | second implementation, same OPRA files | the reader's gaps identical on all eight funds over the same days; the ATM yardstick identical on 7 of 8 (GLD within 0.002); the draft's calibration figures were taken on 10-12 Oct, before a few OPRA days had arrived, so they differ by up to 0.003 |

**Count, as of 16 Oct 2026 (counted from the rows above):** 24 registered tests with a prediction - 12
confirmatory (H3 x3, H5 x7, H7 x2), 3 validation, 9 side (H2 x3, H4 x3, H6 x2, TimesFM) - plus 2 descriptive
rows (H5c, H7c), the 11 pairs inside H1a (already corrected there), and 5 exploratory lab predictions.
Recount at write-up. Every "see file" cell is filled from the file at that time, not from memory.
*13 Nov 2026:* one descriptive row added (the timing measurement, registered 6 Nov, read once 13 Nov); the counts
above are otherwise unchanged.
*23 Dec 2026:* one confirmatory row added (H8, registered 4 Dec, not read yet): 25 registered tests with a
prediction, 13 of them confirmatory.
*26 Dec 2026:* three rows added (H11, registered that day, not read yet): 28 registered tests with a prediction, 15 of
them confirmatory (H11b and H11c are the two new ones) and one a secondary-data analysis (H11a). H11a was read later that day
(holds); the counts are unchanged.
