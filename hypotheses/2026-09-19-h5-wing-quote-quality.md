# H5 — What free option data costs you sits in the WINGS, and it is the estimator's zero-bid handling rather than the quotes

**Registered:** 2026-09-19, after ONE day of wing data (18 Sep, USO, one expiry) and
before the series that tests it. What was already seen on that day is stated in full
below, so nothing here can be mistaken for a prediction made blind.
**Status:** registered. **H5a and H5b tested 23 Sep 2026** - H5b holds, H5a holds weakly (see Result). H5f read 25 Sep 2026 (see Result). H5e first verdict read 8 Oct 2026 (see Result). H5e FINAL reading read 12 Nov 2026 (see Result). H5d read 26 Dec 2026, late: holds (see Result).
**Independently timestamped:** OSF registration https://osf.io/z5gfu (H5e and H7, submitted 10 Oct 2026; secondary-data template; discloses what was seen first).
**Sample:** `data/surface_wide.csv` from 18 Sep 2026 onward, and the matched Bloomberg
OMON wing exports in `~/Documents/volrec-bloomberg`. Never `data/iv_history.csv`.

## Why this hypothesis exists

H3 asks how well a free feed reproduces Cboe's published index. The answer so far is
"well, inside +/-30%". The interesting question the wide band opened is the one H3
cannot ask: **out in the wings, where a free indicative feed should be at its worst,
is the loss in the quotes or in the method?**

Those are different findings with different consequences. If the quotes are bad, no
estimator can fix it and free data has a hard ceiling. If the quotes are fine and the
standard treatment of a missing bid is what does the damage, then the ceiling is a
methods problem, it is fixable, and anyone building a variance estimate from retail
data is making the same mistake at a size nobody has published.

It is also the part of this project nobody with a budget measures, because a funded
desk buys OPRA and never looks at what the free feed does at 0.4x spot.

## What was already seen, 18 September 2026 — one day, USO, the 16 Oct expiry

Stated before the predictions so the reader can discount them accordingly.

- Wing mids against Bloomberg's: **0.07** of a bid-ask spread on the far puts (n=18),
  **0.40** on the far calls (n=9), against 0.25 inside the registered band (n=97).
- **13 of 18** far puts had no bid on either feed; one had a bid on the free feed only.
- Adding the wing strikes to the 16 Oct estimate lifted it by **+5.28** points on the
  free feed and **+4.91** on Bloomberg's own prices. Under Cboe's zero-bid rule the
  same lifts are **+0.94** and **+0.85**.
  *(Corrected 17 Oct 2026, beside the original: the comparison tool dropped one far-put row Bloomberg had
  exported - see the corrected reading under Result. With it read, the far puts are n=19 (13 of 19 empty on
  both feeds; median still 0.07) and Bloomberg's Cboe-rule lift is **+0.96**; the as-registered +4.91 is
  unchanged.)*
- On the same day TSLA, NVDA and AAPL had 0 to 1 zero-bid wing rows and their two
  columns were identical to 0.00-0.02 points. USO had 21.
- Inside +/-30%, the zero-bid rule moves every benchmarked H3 gap by <= 0.03 points.

*Bloomberg figures: Source: Bloomberg Finance L.P.*

## The hypothesis

**H5a — the quotes are fine.** Pooled over every matched wing contract across days,
the free feed's mid sits within **half a bid-ask spread** of Bloomberg's - the same
gate `bloomberg_compare.py` already applies inside the band. Wings are contracts
beyond +/-30% of spot, out of the money, quoted on both sides.

**H5b — the emptiness is real, not a free-feed artifact.** Where the free feed shows
no bid, Bloomberg shows no bid too, on **at least 80%** of matched wing contracts. A
free feed that invented or dropped bids would fail this. The 80% is set from one day's
17 of 18 concordance, and is deliberately well below it.

**H5c — the damage is the estimator's, and it shows on both vendors.** Define
*inflation* as the as-registered lift minus the Cboe zero-bid-rule lift, which
`modelfree.py --wide` prints as two columns. Prediction: inflation is **positive**,
appears on **Bloomberg's own prices too**, and the two agree within **25%** of the
free-feed value. If the inflation were a free-feed artifact, Bloomberg's prices would
not reproduce it.

**H5d — it scales with how empty the wings are, and this is the part that is mine.**
Across underlying-days, inflation rises with the **count of zero-bid wing contracts**:
a positive, significant slope regressing inflation on that count, and **under 0.05
points** on any underlying-day whose wings carry no zero bid at all. So the cost of
free data in the wings is not a property of the feed but of the contract's emptiness,
and it is predictable from a number the recorder already writes down.

## Specification — frozen here

- **Wing contract:** recorded in `data/surface_wide.csv`, i.e. beyond the registered
  +/-30% band, out of the money relative to the day's spot, with a quote on both feeds
  for anything comparing to Bloomberg.
- **Inflation:** `modelfree.py --wide`'s `as reg` column minus its `zero-bid` column,
  per underlying-day, in volatility points. Both come from the same rows and the same
  legs, so the difference isolates the zero-bid treatment.
- **Zero bid:** `bid` missing or equal to zero, on the feed in question.
- **The estimator is H3's**, unchanged, including its pair of expiries
  (`modelfree.pick_pair`). H5 changes nothing registered in H3 or H4.
- **Inference:** any pooled test demeans by date and clusters standard errors on date,
  per HANDOFF 14.3. Contract-level pooled t-statistics are descriptive only, as
  `analyze.py --simulate-surface` established.
- **Multiple testing:** if a result is ever reported as a count ("significant on k of
  n underlyings"), it carries Benjamini-Hochberg control at q=0.05
  (`analyze.benjamini_hochberg`), on date-clustered p-values.
- **Minimum evidence:** H5a and H5b need **at least three matched Bloomberg wing days**
  before any verdict; H5c and H5d need **at least 10 underlying-days** with wide rows.
  A verdict on less than that is not reported as a test.

## What would falsify each

- **H5a** fails if the pooled wing mid gap exceeds half a spread. That would mean the
  free feed's wing quotes are genuinely worse, and the ceiling is the data.
- **H5b** fails below 80% concordance.
- **H5c** fails if Bloomberg's prices do not reproduce the inflation, or if the two
  differ by more than 25%. That would make it a feed artifact, not an estimator one.
- **H5d** fails if the slope is flat or negative, or if names with no zero-bid wing
  contracts show inflation above 0.05 points.

## Honest position relative to the literature — CHECK BEFORE CLAIMING NOVELTY

The day-count episode is the precedent: a result that felt new turned out to be
textbook, and the correction cost more than the finding was worth. So, stated in
advance:

- **Cboe's own VIX methodology already excludes zero-bid options and stops after two
  consecutive zero bids.** The rule is published. This project is not discovering it.
- **Implementation error in model-free implied volatility is a studied subject** -
  Jiang & Tian on truncation and discretization error is the obvious prior art, and
  there is a microstructure literature on noise in deep out-of-the-money options.
  **None of this has been read yet.** Before any of H5 is written up as new, that
  literature gets checked the way the day count was.
- What is plausibly unpublished is the **measurement on free retail-grade data with a
  vendor cross-check on the same contracts at the same minute**: the size of the
  inflation, that it is the estimator rather than the feed, and that it is predictable
  from the zero-bid count. That is the claim to defend, and it is a measurement, not a
  discovery.

## Explicitly NOT in this hypothesis

- No claim that the free feed equals OPRA anywhere, wings included.
- No change to H3's registered estimate, its band, or its bar. H5 explains part of
  what H3's `--wide` sensitivity shows; it does not re-cut it.
- No trading claim. The wings are being measured as an instrument, not traded.
- No recorder change. H5 runs on what is already recorded.

## What it needs that does not exist yet

1. More wide days. They accumulate on their own to 11 Nov.
2. **Matched Bloomberg wing pulls on at least two more days** - the binding
   constraint, and the reason ask 1b stays at the top of `BLOOMBERG-MONDAY.md`.
   Both of the recorder's expiries, pulled within 30 minutes of the snapshot.

## H5e — registered 23 September 2026, BEFORE that day's run; out of sample from 23 Sep

**Why it exists, stated first because it was motivated by data.** On 18, 21 and 22 Sep
a diagnostic that was NOT pre-registered - USO's wide estimate with every zero-bid
quote skipped and no stop rule - landed on OVX at **+0.23, -0.24 and -0.00**, while
the registered estimator sat at -1.18, -1.09 and -1.00. Three days, chosen after the
fact, prove nothing. So the diagnostic is registered here as a prediction and judged
**only on days that did not exist when it was written**: from Wed 23 Sep 2026, whose
surface run had not fired at the time of this commit (the commit time is the proof).

**H5e.** From 23 Sep 2026 through the end of the window (Wed 11 Nov), USO's 30-day
model-free estimate built from `surface.csv` plus `surface_wide.csv`, with every
out-of-the-money zero-bid quote skipped and no stop rule, tracks the published OVX
with a **mean absolute gap under 0.5 volatility points**, AND sits **closer to OVX than
the registered estimate on a majority of days**.

- **Estimator:** `modelfree.model_free_30d(rows, r, "skip")`, H3's pair of expiries,
  H3's everything else. Only the zero-bid handling differs.
- **Bar:** 0.5 points, half of H3a's 1.0 budget - the same share `calibrate.py`
  allows method error. Set from outside this data, not from the in-sample 0.16.
- **Minimum:** 10 counted days before any verdict. `modelfree.py --wide` prints the
  running tally and marks the three in-sample days as not counted.
- **Falsified** if the mean absolute gap is 0.5 or more, or if skip-only is not
  closer than the registered estimator on a majority of counted days.

**Why this matters if it holds.** It is the constructive half of H5: the wing quotes
are usable, the standard zero-bid treatment is what breaks the estimate, and a
treatment that simply drops one-sided stub quotes lets free data track Cboe's own
index on the name where it was worst. **What it would not show:** that skip-only is
right in general. Cboe's stop rule exists for dense, regular SPX ladders; the
finding would be about sparse ETF ladders with stub quotes on odd strikes.

## The second wide pull, 22 September 2026 — AFTER data

USO and TSLA OMON, **16 Oct only** (the recorder's other expiry, 23 Oct, was not
pulled), 18:46 UTC against the recorder's 18:22 snapshot, a 24-minute gap.

| | matched, band | mids vs spread, band | put wing | call wing | zero bid on both / one only |
|---|---|---|---|---|---|
| USO | 107 | 0.39 | 0.09 (n=12) | 0.00 (n=9) | 7 / 0 |
| TSLA | 98 | **0.87 - FAILS the 0.5 gate** | 1.00 (n=18) | 1.00 (n=15) | 0 / 0 |

*Corrected 11 Nov 2026, beside the original: this table and the H5c figures below were read by the comparison tool
that left out some put rows (found and fixed 17 Oct; see the corrected reading under Result). With every row read,
USO matches **113** contracts in the band (not 107); its put wing is **0.06** (n=18), with no bid on either feed for
**13** (not 7). TSLA is unchanged. **H5c on this day changes:** Bloomberg's inflation is **5.14**, not 3.51 (as
registered +5.93, not +4.30), which is **2.6%** from the free feed's 5.01 - inside H5c's 25%, not 30% and outside
it. The same reading of 18 Sep is 9.0% (4.34 against 3.95), not 6.5%. H5c is still descriptive.
Source: Bloomberg Finance L.P.*

- **TSLA's failure is stated as a failure.** The diagnosis: TSLA's parity forward was
  380.80 on the free feed and 380.28 on Bloomberg's prices, a 0.14% move in 24
  minutes, and the signature is a move rather than a bad feed (calls +$0.155 on the
  free feed, puts -$0.03; a bad feed pushes both one way). In the wings TSLA's far puts
  are three cents wide, so a two-cent difference is most of a spread: the half-spread
  metric is coarse for one-tick markets. Neither point re-scores anything. The lesson
  is operational: pull TSLA within ~10 minutes of the snapshot.
- **H5c on this day:** inflation (as registered minus Cboe rule) is 5.01 on the free
  feed and 3.51 on Bloomberg for USO - a 30% difference, outside H5c's 25% (18 Sep was
  6.5%). TSLA's is 0.00 on both, exactly as H5d predicts for wings with no zero bids.
- **The Cboe stop rule cut the registered band on 22 Sep.** USO's 23 Oct leg carried
  one-sided stubs (no bid, $2.92-3.29 ask) at P119, P122 and P124, beside two-sided
  P120 and P124.5. Walking outward, the rule stopped at P122 and dropped every put
  below it, moving USO's +/-30% estimate by **-2.75**. The claim in H3 on 18 Sep that
  the rule moves the band by 0.03 at most held for 14-21 Sep (USO -0.12 on 18 Sep) and
  **fails on 22 Sep**. This is why H5e skips rather than stops.
- **Status:** two matched Bloomberg wing days (18 and 22 Sep), three symbol-days.
  H5a and H5b need three days. H5d's 10 underlying-days now exist (USO, TSLA, NVDA and
  AAPL on 18, 21 and 22 Sep) but sit on three dates, too few for the date-clustered
  test the specification requires; the pattern so far is descriptive only.

*Bloomberg figures: Source: Bloomberg Finance L.P.*

## H5f — registered 23 September 2026, BEFORE any OPRA data was requested

H5a-H5c name Bloomberg, and two matched Bloomberg days in a week is the constraint on
H5. OPRA's consolidated NBBO, bought historically from Databento at one-minute
resolution, can be matched at the recorder's own minute on every recorded day. Letting
OPRA count toward H5a-c after the fact would be an adjustment, so its predictions are
registered here first. At this commit no Databento account exists and no OPRA quote
has been seen; the commit time is the proof.

Reference: `tools/opra_reference.py`, dataset OPRA.PILLAR, schema `cbbo-1m`, each
recorded contract matched to the OPRA record nearest its own quote time within 120
seconds (unmatched contracts are excluded and counted). Every day with wide data from
18 Sep 2026 through Wed 11 Nov 2026, USO and TSLA.

- **H5f-a.** Pooled over every matched wing contract (beyond +/-30%, out of the money,
  an OPRA ask present), the median free-feed mid sits within **half an OPRA bid-ask
  spread** of OPRA's mid.
- **H5f-b.** Where the free feed shows no bid, OPRA shows no bid either, on **at least
  80%** of matched wing contracts.
- **H5f-c.** On underlying-days whose wings carry zero-bid quotes, the inflation (as
  registered minus Cboe rule) computed from OPRA's prices on the recorder's own
  strikes is positive and, at the median across those days, within **25%** of the
  free feed's.

The three thresholds are H5a-c's, copied, not chosen again. **Minimum:** five days with
OPRA data before any verdict. The registered-band comparison (inside +/-30%) is also
printed and is descriptive only: H3's feed-quality question, not a hypothesis here.
**Falsified** exactly as H5a-c are, with OPRA in Bloomberg's place.

## The first OPRA comparison, 23 September 2026 — AFTER data, 2 of H5f's 5 days

Fetched from Databento on 23 Sep for $0.0273 (USO and TSLA, 18 and 21 Sep); 22 Sep is
not yet served historically (anything after 22 Sep 13:30 UTC needed a live licence the
next morning) and is retried later. Each contract matched to OPRA within seconds of its
own quote time (median 5-26 s). Mid gaps are medians, as a fraction of OPRA's spread;
lifts use only contracts both feeds quote, so they differ from `modelfree.py --wide`.

| | band | put wing | call wing | zero bid, both / one only | inflation, free / OPRA |
|---|---|---|---|---|---|
| USO 18 Sep | 0.06 | **0.02** | 0.40 | 13 / 0 | 3.50 / 3.49 |
| USO 21 Sep | 0.12 | **0.03** | 0.50 | 9 / 0 | 15.97 / 16.19 |
| TSLA 18 Sep | 0.47 | 0.83 | 0.50 | 0 / 0 | 0.00 / 0.00 |
| TSLA 21 Sep | 0.50 | 0.50 | 0.75 | 0 / 0 | 0.00 / 0.00 |

- **USO's free quotes sit on the consolidated market** at the same minute, and every
  no-bid quote on the free feed is a no-bid quote on OPRA (22 of 22).
- **The inflation reproduces on OPRA to within 0.3% and 1.4%** - the estimator's, not
  the feed's. Descriptive: H5f needs five days.
- **A correction to the 22 Sep section.** TSLA reads 0.47-0.83 of a spread against
  OPRA *thirteen to twenty-three seconds apart*, so its 0.87 against Bloomberg was not
  only the 24-minute drift, as that section said. TSLA's options are a cent or two
  wide, and a one-tick difference is a whole spread: the half-spread metric is coarse
  for one-tick markets. That is a property of the registered metric, stated, not
  re-scored. H5f-a will read TSLA's wings through the same coarse lens.
- **Unmatched, and why.** USO 18 Sep: 44 (5 free quotes 7-8 minutes stale, 39 symbols
  absent from OPRA's file, 29 of them deep in-the-money calls from the wide pass that
  never enter the integral). USO 21 Sep: 16 (1 stale, 15 absent - **13 of them far
  out-of-the-money puts with no bid, P60-P72**, the stub region itself). Whether OPRA
  omits a contract with no quote on either side, or the listing differs, is not yet
  known; Databento's `definition` schema can settle it for cents. Until then, H5f-b
  is silent on those 13.

*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

## The unmatched contracts are listed, and the free feed's quotes on them are stale — 23 Sep, AFTER data

Databento's `definition` schema ($0.018 for two days) lists every OPRA instrument per
day. **Every unmatched contract is a real OPRA listing** - 15 of 15 on 21 Sep, 39 of 39
on 18 Sep - so the free feed does not invent contracts. But the out-of-the-money ones
(13 on 21 Sep, 9 on 18 Sep) had **no consolidated quote at all** in the five-minute
window, and the free feed's quote on each was **stale: median 91 minutes old on 21 Sep
and 130 minutes on 18 Sep, up to five hours**, every one of them one-sided, asks from
$0.02 to $2.16.

This refines H5's claim and must be stated beside any verdict:

- **Where both feeds quote a contract, the free feed matches OPRA** (0.02-0.03 of a
  spread in the put wing).
- **In the far wing the free feed also carries hours-old one-sided quotes on
  contracts nobody is quoting.** Part of the as-registered contamination is therefore
  a feed artifact - stale indicative asks - and not purely the estimator's zero-bid
  treatment of live quotes.
- **H5f's registered rule excludes unmatched contracts, so it cannot see the free
  feed's worst quotes.** An H5f pass would describe the quotes both feeds carry, not
  the whole wing. Stated now, before H5f has its five days; the rule is not changed.
- **H5e is unaffected:** these quotes have no bid, and skip-only drops them.
- The registered surface's staleness check (`panel_health`, 0.1-0.3% of rows over 15
  minutes) covers `surface.csv` only; the wide file's far wing is where staleness
  lives.

*Data provided by Databento (OPRA). Aggregates only.*

## The third matched wing day, 23 September 2026 — AFTER data

USO and TSLA OMON, **both of the recorder's expiries** (23 Oct, 30 days; 30 Oct, 37
days), pulled 18:41-18:45 UTC against the recorder's snapshot at 18:41 UTC (median
quote time 18:41:25-31): **0 to 4 minutes apart**, the closest match yet. Every check
in `bloomberg_compare.py` passes.

| | expiry | matched, band | mids vs spread, band | put wing | call wing | zero bid on both / free only / Bloomberg only |
|---|---|---|---|---|---|---|
| USO | 23 Oct | 133 | 0.31 | 0.01 (n=8) | 0.19 (n=6) | 8 / 0 / 0 |
| USO | 30 Oct | 54 | 0.20 | 0.01 (n=8) | 0.66 (n=6) | 8 / 0 / 0 |
| TSLA | 23 Oct | 86 | 0.28 | 0.33 (n=12) | 0.83 (n=19) | 0 / 0 / 0 |
| TSLA | 30 Oct | 75 | 0.20 | 0.33 (n=13) | 0.67 (n=16) | 0 / 0 / 0 |

*Corrected 11 Nov 2026, beside the original (the same fix): USO's put wings are **0.00** (n=9) on 23 Oct and 0.01
(n=9) on 30 Oct; no bid on either feed for **9** contracts on each expiry (8 puts and 1 call; first read as 7 and
1, so 8). TSLA's 23 Oct expiry matches **87** contracts and its put wing is **0.50** (n=13); TSLA's 30 Oct row is
unchanged. **H5c on this day:** Bloomberg's inflation is **13.54** for 23 Oct (0.2% from the free feed's 13.51, not
0.5%) and **12.34** for 30 Oct (1.0% from 12.22, not 10.4%). Both stay inside H5c's 25%.
Source: Bloomberg Finance L.P.*

- **H5c on this day, descriptive:** USO's inflation (as registered minus Cboe rule) is
  13.51 on the free feed and 13.58 on Bloomberg for 23 Oct (0.5% apart), 12.22 and
  13.49 for 30 Oct (10.4%), both inside H5c's 25%. TSLA's is 0.00 on both feeds and
  both expiries: no zero bids, no inflation, as H5d predicts.
- **USO's parity forwards differ by 0.30-0.90% between the feeds** although the pulls
  were minutes apart. USO's markets are 11-17% of the mid wide, so a forward read off
  mids is noisy (Bloomberg's own two printed forwards differ by
  more than a week's carry). The price gate passes; nothing is re-scored. *(24 Dec 2026: the two
  printed figures taken out; raw Bloomberg values stay out of this repository.)*
- Scratch computation behind the pooled figures below: the same contract rule as
  `bloomberg_compare.wings()` (out of the money, an ask on both feeds, a missing bid
  read as zero), pooled over every matched wing day on disk.

*Bloomberg figures: Source: Bloomberg Finance L.P.*

## The fourth OPRA day, 23 September 2026 — AFTER data, 4 of H5f's 5 days

Fetched 24 Sep 15:08 UTC by the scheduled task, $0.0267 for both. Every contract
matched within seconds of its own quote time (median 26-28 s). **The first day with
Bloomberg and OPRA at the same minute.**

| | band | put wing | call wing | zero bid, both / one only | inflation, free / OPRA |
|---|---|---|---|---|---|
| USO 23 Sep | 0.05 | **0.01** | 0.06 | 11 / 0 | 19.37 / 19.18 |
| TSLA 23 Sep | 0.50 | 0.60 | 0.67 | 0 / 0 | 0.00 / 0.00 |

- **The three sources agree.** USO's far puts sit 0.01 of a spread from OPRA and 0.01
  from Bloomberg (H5, "The third matched wing day"); every free-feed missing bid in the
  wings is missing on both references. TSLA's wing gaps are one-tick differences on
  both (Bloomberg 0.33-0.83, OPRA 0.60-0.67).
- **USO's as-registered lift on the matched contracts is the largest yet**, +20.47 on the
  free feed and +20.30 on OPRA (earlier days 4.34, 16.91, 10.13), while the Cboe rule
  gives +1.10 and +1.12. In H3's full wide reading the day adds +14.61, continuing
  5.25, 9.96, 13.01. The contamination grows; the reproduction on OPRA holds within 1.0%.
- 7 USO wide rows unmatched, excluded by the rule and not examined further.
- **Pooled over the four days, descriptive** (the pooled script written 23 Sep, before
  days 4 and 5): H5f-a **0.500** of OPRA's spread, ON the bar, and 0.500 on the 328
  contracts both feeds bid; H5f-b **49 of 49**; H5f-c OPRA's inflation positive on every
  zero-bid day and within 0.8% (median per-day gap) or 1.1% (medians compared). Not a
  verdict: that is Fri 25 Sep, on five days.

*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*
*Bloomberg figures: Source: Bloomberg Finance L.P.*

## Prior art, read 23 September 2026 — H5e's estimator is NOT new

Andersen, Bondarenko & Gonzalez-Perez (2015), "Exploring Return Dynamics via
Corridor Implied Volatility", *Review of Financial Studies* 28(10), 2902-2945
(doi:10.1093/rfs/hhv033), read in full via Pepperdine's access. Two things in it
bear directly on H5, and both must be credited in anything written:

- **The critique of Cboe's cutoff is theirs.** Section 3.1.2 shows that the rule of
  discarding everything past two consecutive zero bids makes the effective strike
  range vary at random, which puts noise and artificial jumps into the
  high-frequency VIX and biases VIX^2 downward against the full model-free measure.
  H5's observation that the stop rule cut USO's band on 22 Sep is an instance of
  their mechanism, not a discovery.
- **H5e's estimator is their RX\*.** They compute the index from every
  out-of-the-money option with a positive bid, abandoning the two-zero-bid cutoff,
  and note that it bounds the official index from above. That is exactly
  `modelfree`'s `"skip"` mode. H5e stays registered as it stands - a prediction
  about free data on USO, not a claim of method - but the method is theirs and is
  cited as theirs.

**What remains this project's:** RX\* applied to a free, indicative, retail-grade
feed; at the daily frequency; on a sparse ETF strike ladder where the cutoff bites
on one-sided stub quotes at odd strikes 15-20% from the money (they study SPX, where
it bites far in the tails); and a same-contract cross-check against Bloomberg. Their
remedy for the underlying problem, a corridor whose barriers follow the options
themselves (their CX index), is the natural next step if H5e holds, and is not
adopted here.

**Read 7 Oct 2026** (see HANDOFF 18, methods audit): Jiang & Tian (2005), *RFS* 18, 1305-1342, which they cite as
finding no major VIX biases at the daily frequency - the frequency this project
works at - and the companion working paper named in their footnote 13, "A Corridor
Fix for High-Frequency VIX: Developing Coherent Implied Volatility Measures".

**Read 23 September 2026: Jiang & Tian (2007)**, "Extracting Model-Free Volatility
from Option Prices: An Examination of the VIX Index", *Journal of Derivatives* 14(3),
35-60, via Pepperdine interlibrary loan (a private-study copy, kept outside this
repository). What bears on H5:

- They decompose the error in Cboe's procedure into **truncation** (strikes beyond the
  listed range ignored: biases the estimate down), **discretization** (a coarse strike
  grid and Cboe's integration rule: biases it up), a negligible Taylor-expansion term,
  and maturity interpolation. H3 carries their truncation result; see H3's prior-art
  section of the same date.
- They name Cboe's zero-bid filter and two-consecutive-zero-bid cutoff as a reason the
  truncation interval moves from day to day - the mechanism ABG (2015) formalise and
  H5's 22 Sep stop-rule observation is an instance of. Credited to both.
- **What they do not study** is pricing a no-bid quote at half its ask, as the
  registered estimator does. That pushes the estimate UP by adding stub asks, the
  opposite sign to truncation, and on SPX's dense ladder it would barely register. H5c's
  inflation - its size on a sparse ETF ladder, reproduced on Bloomberg's and OPRA's
  prices - stays this project's measurement, not their result.

## Adjustment log

- **2026-09-23 — an ADDITION, not an adjustment.** H5e added after seeing 18-22 Sep,
  judged only from 23 Sep onward. H5a-H5d, their thresholds and their minimums are
  unchanged.
- **2026-09-23 — NO adjustment; an ambiguity found at the verdict, logged.** H5a's
  sentence says wing contracts are "quoted on both sides"; the frozen specification
  says "with a quote on both feeds". They score differently (0.40 against 0.67, see
  Result). H5a is scored on the specification, which is also how the registration's own
  18 Sep figures were computed (0.07 on 18 far puts, 13 of them without a bid). Both
  readings are printed beside the verdict. Nothing was changed.
- **2026-09-30 — 28 Sep dropped from H5e: an existing rule applied, before the verdict.**
  28 Sep's recorders ran after the close (20:48-20:52 UTC; every quote stamped 19:59:59),
  so its USO estimate is built from closing quotes and compared with a closing index - a
  different measurement under the same label. Gabriel's rule of 23 Sep, written before
  that day existed, is that such a day is dropped rather than kept; he applied it on
  30 Sep, with H5e at 5 of its 10 counted days, knowing that dropping it makes H5e read
  worse (mean gap 0.81 -> 0.94; closer 2 of 5 -> 1 of 4). The rows stay in the CSVs;
  `panel_health.AFTER_CLOSE_DAYS` lists the day and every reading skips it. Recorded as
  an adjustment for transparency; if it is counted as one, it is H5e's first. No bar,
  window or estimator changed.
- **2026-10-09 — NO adjustment; how the FINAL reading is taken, set before it exists.** The
  verdict writer now (1) waits while any day in 23 Sep - 11 Nov lacks its OVX close, writing
  regardless from 19 Nov and naming any missing day - the cloud also runs at 03:05 UTC on
  12 Nov, and a reading written once must not lose 11 Nov to Cboe's publishing lag; and (2)
  cross-checks the final against modelfree's own full-precision tally (`modelfree.py --wide
  --through 2026-11-11`), as the first verdict already was. `--through 2026-10-07` reproduces
  the first verdict exactly (0.90, 2 of 10). No bar, window, minimum or estimator changed.
- **2026-12-25 — NO adjustment; how H5d is read, set before it is.** H5d was never read. Its ten underlying-days were
  there by 23 Sep, but on three dates, too few; the dates followed and nobody went back (found 25 Dec). As far as the
  record shows, its slope has never been computed.
  - *The window.* It starts where the registration starts it, Fri 18 Sep 2026. Gabriel named its end today: Wed 11 Nov
    2026, the last day of H3's and H5e's windows ("Use 11 November", to "Test the unread empty-bids prediction on data
    through 11 November?"). The end was chosen after those days were recorded. If that is counted as an adjustment, it
    is H5d's first.
  - *What had been seen.* Both columns, by underlying and day, and each name's averages, printed by `modelfree.py --wide`
    since 18 Sep; the day H5 was written from; USO's inflation on five days (H5f's block below); TSLA's 0.00 on 22 and
    23 Sep. USO's inflation was known to be large and TSLA's nil, so a positive slope is expected. This is reported as a
    late reading whose end was named after the data, never as a blind prediction.
  - *What the registered words leave open, fixed here.* (1) "Significant" is a one-sided p under 0.05 against a slope of
    zero or less, as H3c's same words were scored (fixed 17 Oct). (2) "Demeans by date and clusters on date": each
    date's average is taken out of both the inflation and the count, then ordinary least squares, the standard error
    clustered on date (CR1) and judged by Student's t with one degree of freedom fewer than there are dates; a date with
    one name says nothing once its average is out, and is not counted. (3) The count is of wing contracts as the
    specification defines them, out of the money only, on both expiries, with the bid missing or zero; the report's own
    `0-bid` column counts in-the-money ones too. (4) Inflation is taken at full precision, once every underlying-day
    agrees with the report's two printed columns. (5) Left out, each by a rule already in force and each named: 28 Sep
    (recorded after the close, 23 Sep rule), an underlying-day with a leg the wide rows do not cover (H3, 18 Sep), and
    one without all four estimates. (6) H5d holds only if both halves hold, and fails if either fails; "under 0.05" is
    strict; if no underlying-day is free of empty bids, the second half is not measured.
  - *Printed beside it, never judged:* the slope again allowing for days that resemble their neighbours (Newey-West on
    the daily scores, fixed-b); without 18 Sep, the day seen before H5 was written; within each name, against its own
    average; and with each name left out in turn. The last two matter most. Clustering on date takes the names as given,
    and on 18 Sep USO had 21 empty wing bids where the other three had 0 or 1, so a pass would say the pattern holds on
    these names in these weeks, not on options in general.
  - *How.* `tools/h5d_reader.py`, built and tested on made-up data only. Its sha256 is logged below before it is run. It
    is run once, on a later day, after a cold re-read, and the block it prints is the record. No bar, minimum, estimator
    or registered word changed.
- **2026-12-25 — H5d's reader, logged before it is run.** `tools/h5d_reader.py`, sha256
  `8fa51e1c3b834efc35f74887ad2646d6f7b4848f950d6a86ae88e45c49124012`. Its 48 known-answer cases (`tools/test_h5d.py`) are made-up rows in the
  recorded files' layout, and each of 18 faults planted on purpose was caught. On the recorded files only its counts have
  been run (`--check`): 170 underlying-days on 38 dates can be read, and each agrees with the report's two printed columns.
  Left out: 28 Sep (five names), and QQQ on 30 Oct, 2 Nov and 3 Nov, where a leg has no wide rows. The reading (`--read`)
  is run once, from Sat 26 Dec 2026, after the cold re-read.

## Result

**H5a and H5b reached their registered minimum on 23 Sep 2026:** three matched
Bloomberg wing days (18, 22 and 23 Sep), seven symbol-expiry blocks, 169 wing contracts.

- **H5b HOLDS.** Where the free feed shows no bid, Bloomberg shows none on **36 of 36**
  matched wing contracts (100%; bar 80%). One contract went the other way (a free-feed
  bid, none on Bloomberg, 18 Sep). OPRA agrees independently: 38 of 38 (H5f, descriptive).
- **H5a HOLDS as specified, and weakly.** Pooled over all 169 contracts the median
  free-feed mid sits **0.40** of Bloomberg's spread away (bar 0.5); by date 0.11, 0.71
  and 0.38; 54% of contracts inside half a spread. **But the pass rests on the 37
  contracts with no bid on at least one feed, whose mids agree almost by construction.**
  On the 132 contracts with a bid on both feeds the pooled median is **0.67**, over the
  bar. Most of that is TSLA, whose wing markets are a tick or two wide, so a one-cent
  difference is a whole spread (TSLA 0.33-1.00 by block; USO 0.01-0.66). Read plainly:
  the free feed's far wings carry the same empty bids as the consolidated market, and
  its two-sided wing quotes are within a tick or two, not within half a spread.
- **Corrected reading, 17 October 2026 - the verdicts above are unchanged and stand as recorded.** The
  independent re-check found that `tools/bloomberg_compare.py` dropped the PUT side of any OMON row whose
  implied-volatility cell Bloomberg left out of the file rather than writing it blank (11 of the 15 exports
  have such rows; the reader now places every cell by its column; `VOLREC_BBG_POSITIONAL=1` reproduces the
  figures above exactly). Read with every row, and confirmed by a second reader written from scratch:
  **179** wing contracts (not 169). **H5a:** pooled median **0.33** of Bloomberg's spread (was 0.40; bar
  0.5); by date 0.10, 0.50 and 0.37; 56% inside half a spread; on the **134** contracts both feeds bid,
  **0.67** - unchanged and still over the bar; 45 contracts with no bid on at least one feed. **H5b:** **44
  of 44** (was 36 of 36); one the other way, as before. Both still hold - H5a by a wider margin - and the
  plain reading above stands: the pass rests on the contracts with no bid on at least one feed.
- **H5c, H5d:** descriptive until their 10 underlying-days support the date-clustered
  test the specification requires. **H5e:** counting from 23 Sep. **H5f:** 3 of 5 OPRA days.

*Bloomberg figures: Source: Bloomberg Finance L.P.*

**H5f, read 25 September 2026 at its five-day minimum** (OPRA days 18, 21, 22, 23 and
24 Sep; 466 wing contracts with a spread; 59 wide rows unmatched, excluded by the rule):

- **H5f-a HOLDS:** pooled median **0.500** of the OPRA spread (bar 0.5). Descriptive:
  where both feeds bid, n=402, median **0.667**. The pooled figure sits **ON the bar**:
  the pass or fail turns on TSLA's one-tick markets, where a one-cent difference is a
  whole spread (on 3 and on 4 days it was exactly 0.500).
- **H5f-b HOLDS:** free no-bid -> OPRA no-bid **64 of 64 = 100.0%** (bar 80%); OPRA-only
  no-bid 0.
- **H5f-c HOLDS on both readings** (bar 25%): OPRA inflation positive on every zero-bid
  day; median per-day gap **0.6%** (i); median OPRA +12.48 vs median free +12.43 =
  **0.4%** (ii). Per zero-bid day (USO), free vs OPRA inflation: 18 Sep +3.51 vs +3.49;
  21 Sep +15.97 vs +16.19; 22 Sep +8.87 vs +8.93; 23 Sep +19.37 vs +19.18; 24 Sep +12.43
  vs +12.48.
- Stated beside any verdict: the rule excludes unmatched contracts, so it cannot see the free feed's hours-old one-sided quotes on far contracts OPRA did not quote (H5, 23 Sep).

*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

**H5e, first verdict at its ten-day minimum, read 8 October 2026** - written by the cloud workflow (`tools/record_verdict.py`), numbers from `modelfree.py --wide`, wording fixed in advance.

- **FAILS**: the mean gap is not under 0.5; skip-only is not closer on a majority of days.
- Mean absolute gap of the skip-only estimate to OVX: 0.90 volatility points (bar: under 0.5).
- Closer to OVX than the registered estimate on 2 of 10 counted days (bar: a majority).
- Skip-only gap by day: 2026-09-23 +1.31; 2026-09-24 +1.31; 2026-09-25 +0.88; 2026-09-29 +0.27; 2026-09-30 +1.06; 2026-10-01 +1.04; 2026-10-02 +1.19; 2026-10-05 +1.02; 2026-10-06 +0.84; 2026-10-07 +0.02.
- Risk-free rate as the reading of record uses it (FRED cache): 3.910%.
- Dropped as recorded after the close, under Gabriel's 23 Sep rule (applied 30 Sep, before this verdict): 2026-09-28.
- This is the verdict at the registered minimum; H5e is registered through Wed 11 Nov 2026, and the reading then is the one written up.
- The estimator is Andersen, Bondarenko & Gonzalez-Perez (2015)'s RX*, credited above; what is this project's is its application to a free retail-grade feed on USO.

**H5e, FINAL reading over 23 Sep - 11 Nov 2026, read 12 November 2026** - the reading the write-up uses; written by the cloud workflow (`tools/record_verdict.py`), numbers from `modelfree.py --wide`, wording fixed in advance.

- **FAILS**: the mean gap is not under 0.5.
- Mean absolute gap of the skip-only estimate to OVX: 0.91 volatility points (bar: under 0.5).
- Closer to OVX than the registered estimate on 26 of 35 counted days (bar: a majority).
- Skip-only gap by day: 2026-09-23 +1.31; 2026-09-24 +1.31; 2026-09-25 +0.88; 2026-09-29 +0.27; 2026-09-30 +1.06; 2026-10-01 +1.04; 2026-10-02 +1.19; 2026-10-05 +1.02; 2026-10-06 +0.84; 2026-10-07 +0.02; 2026-10-08 +0.24; 2026-10-09 -0.48; 2026-10-12 -0.25; 2026-10-13 -0.94; 2026-10-14 -0.75; 2026-10-15 -0.07; 2026-10-16 +0.63; 2026-10-19 +0.01; 2026-10-20 -0.11; 2026-10-21 -1.98; 2026-10-22 -0.52; 2026-10-23 -0.79; 2026-10-26 -1.30; 2026-10-27 -0.89; 2026-10-28 -4.23; 2026-10-29 -3.00; 2026-10-30 -1.02; 2026-11-02 -1.16; 2026-11-03 -0.94; 2026-11-04 -0.85; 2026-11-05 -1.41; 2026-11-06 -0.18; 2026-11-09 -0.67; 2026-11-10 -0.21; 2026-11-11 -0.09.
- Risk-free rate as the reading of record uses it (FRED cache): 3.910%.
- Dropped as recorded after the close, under Gabriel's 23 Sep rule (applied 30 Sep, before this verdict): 2026-09-28.
- The first verdict (the block above) was FAILS; this reading agrees.
- The estimator is Andersen, Bondarenko & Gonzalez-Perez (2015)'s RX*, credited above; what is this project's is its application to a free retail-grade feed on USO.

*Note beside the three blocks above, 23 Dec 2026 (Gabriel's decision of 18 Nov): the values they list day by day (H5f-c's per
zero-bid day, H5e's skip-only gaps) were written by the frozen writer and stay as recorded, because a recorded block is never
edited. Cboe's and Databento's terms are met by aggregates, so no later block and no public page lists a day's value. Data
provided by Databento. Index closes: Cboe Global Markets.*

**Companion readings, added 13 Nov 2026 beside the FINAL reading above, never in place of it.** Descriptive: no
bar is re-tested and the verdict stands as written. The intervals are copied from the cloud workflow's companion
step (13 Nov 2026, 03:28 UTC; `tools/describe.py` on the registered days; Newey-West, lag 7, fixed-b critical value
2.59).
- Mean absolute gap of the skip-only estimate to OVX: 0.905 points over 35 days, 95% interval 0.385 to 1.425 (rho
  0.38, n_eff 15.7). No evidence of a mean under the 0.5 bar: one-sided p 0.948.
- Share of days closer than the registered estimate: 0.743 (26 of 35), 95% interval 0.372 to 1.114 (rho 0.58, n_eff
  9.3); with the days' persistence allowed for, a true majority is weakly supported (one-sided p 0.082). The
  registered criterion is the count, which the reading meets.
- *Timing* (`hypotheses/2026-11-06-index-timing.md`, registered 6 Nov, read once 13 Nov; descriptive): on the 16
  covered days (21 Oct - 11 Nov), the skip-only estimate's gap to OVX's close averaged -1.203 points; its gap to OVX
  at the snapshot minute averaged -1.116 (mean absolute 1.117); OVX moved a mean absolute 0.634 after the snapshot,
  and OVX at the snapshot minus its close averaged -0.087. The registration does not divide absolute error between
  the two.

*Data provided by Databento. Index closes: Cboe Global Markets. Aggregates only.*

**Corrected 3 Dec 2026, beside the original (Ergo's review, confirmed by Vega).** The companion interval for the
share of days closer than the registered estimate, 0.372 to 1.114, runs past 1, which a share cannot reach: it is
the Newey-West interval with the fixed-b value, not kept inside 0 to 1. Read its upper end as 1.000. The share
(0.743, 26 of 35 days), its one-sided p (0.082), the registered count and the verdict are unchanged.

*Index closes: Cboe Global Markets. Aggregates only.*

**The strikes inside ±30%, added 25 Dec 2026 beside H5f's reading, never in place of it.** The registration prints this
comparison and calls it descriptive: it has no bar and judges nothing. On H5f's five OPRA days (`tools/opra_reference.py
--compare`, run again 25 Dec 2026; all ten readings equal the table the site has shown since September), the two feeds' mids
sat a median 0.04 to 0.12 of OPRA's spread apart on USO, by day (688 contract-days), and 0.47 to 0.52 on TSLA (590), whose
options trade a cent or two wide, so one cent is a whole spread. No contract there had a bid on one feed only.

*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

**H5d, read once, on Sat 26 Dec 2026**, after a cold re-read that found nothing wrong: the reader line by line against the
registered words and the log's six details of 25 Dec, with the code it calls. Its 48 tests passed, its slope, errors and
p-values agreed with separate code on made-up data, and its sha256 is the one logged above. The block is its output, word for word.

**H5d HOLDS.** Read by `tools/h5d_reader.py` over 18 Sep - 11 Nov 2026, its wording fixed in advance. A late reading: the window's end was named on 25 Dec 2026, after the data.

- Inflation is the lift the wings give the registered estimator, which values an empty bid at half its ask, less their lift under Cboe's rule, which leaves empty bids out and stops after two in a row; in volatility points.
- First half, **HOLDS**: each empty wing bid goes with +0.642 points of inflation (170 underlying-days on 38 dates, each date's average taken out; t 12.71, clustered on date; one-sided p under 0.0001, and it holds under 0.05).
- Second half, **HOLDS**: 75 underlying-days had no empty wing bid. Their largest inflation was +0.000 points (it must be under 0.05); their smallest was -0.000.
- Beside it, never judged: allowing for days that resemble their neighbours, t 6.62, one-sided p under 0.0001 (Newey-West, lag 8, fixed-b); without 18 Sep, +0.673 (p under 0.0001); within each name, +0.532 (p under 0.0001).
- With one name left out: AAPL +0.647 (p under 0.0001); GLD +0.645 (p under 0.0001); IWM +0.645 (p under 0.0001); NVDA +0.649 (p under 0.0001); QQQ +0.644 (p under 0.0001); TSLA +0.680 (p under 0.0001); USO +0.020 (p 0.0018).
- By name, averages: AAPL 37 days, 2.7 empty, +0.08; GLD 9 days, 0.1 empty, +0.00; IWM 1 days, 6.0 empty, +0.01; NVDA 38 days, 1.2 empty, +0.00; QQQ 9 days, 1.7 empty, +0.00; TSLA 38 days, 0.2 empty, +0.00; USO 38 days, 12.8 empty, +8.02.
- The report's own `0-bid` column, which counts in-the-money contracts too, differs on 0 of 170 underlying-days. Left out: 2026-09-28 AAPL, GLD, NVDA, TSLA, USO (recorded after the close); 2026-10-30 QQQ (a leg has no wide rows); 2026-11-02 QQQ (a leg has no wide rows); 2026-11-03 QQQ (a leg has no wide rows).

**Read plainly, beside the block (Vega, 26 Dec 2026; the block's own figures and no new reading).**
- H5d holds as it was registered: on the same day, a name with more empty far bids has its estimate lifted more by the first
  recipe. It is a statement about the recipe on the free feed's quotes. It compares nothing with an index or with OPRA.
- Almost all of the size is USO's. Without USO an empty bid goes with 0.020 points, not 0.642. The direction holds without it;
  the size does not carry over. So the count says where to look for the damage, not how large it will be, and the registered
  phrase "predictable from a number the recorder already writes down" is supported for the first and not for the second.
- The second half could hardly have failed. With no empty bid in the wings both recipes keep the same wing options, so the
  two lifts could differ only through empty bids inside +/-30%.
- It is a late reading of a pattern already half seen: USO's inflation was known to be large and TSLA's nil before the window's
  end was named. It holds on these seven names in these eight weeks, not on options in general.
- Computed a second time the same day by `docs/recheck-2026-12-26/h5d.py`, which takes its estimates from the project's second
  implementation and shares no code with the reader: 21 of 21 recorded lines reproduced.
