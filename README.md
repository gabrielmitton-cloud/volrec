# volrec

**How much accuracy does free options data cost?** Anyone without a research budget prices options from free, indicative
quotes. This project records them every trading day and measures how far the volatility they give lands from the
authoritative references: Cboe's published indices, the consolidated OPRA feed and a Bloomberg terminal.

[Read the paper](https://gabrielmitton-cloud.github.io/volrec/) · [Watch the recorder](https://gabrielmitton-cloud.github.io/volrec/tools/monitor.html) ·
[The side study: what a retail seller keeps](https://gabrielmitton-cloud.github.io/volrec/tools/lab.html)

## What it found

<!-- results:readme -->
| Mean absolute gap, in volatility points | Reading | Limit | |
|---|---|---|---|
| H3a. Free estimate against Cboe's closes, five funds together | **0.708** | 1.0 | inside |
| H3a. Crude oil alone | **1.767** | 1.0 | over |
| H7a. Gold, free quotes against full-market quotes | **0.034** | 0.25 | inside |
| H7a. Crude oil, free quotes against full-market quotes | **0.316** | 0.25 | over |
| H7b. Gold, free quotes against GVZ's close | **0.172** | 0.30 | inside |
| H5e. Crude oil, empty bids skipped, against OVX's close | **0.91** | 0.50 | over |

Each limit was written down before the data that tests it. H3 covers 205 readings on 41 days, H7 24 days and H5e 35, all to 11 November 2026. Every verdict, the failures included, is in [hypotheses/README.md](hypotheses/README.md).
*Data provided by Databento (OPRA consolidated NBBO). Index closes: Cboe Global Markets. Derived aggregates only.*
<!-- /results:readme -->

In words: across a wide band of strikes and five funds, the free feed lands within a point of Cboe's indices, and crude oil
alone does not. Rebuilt with Cboe's own rules at the same minute, free and full-market quotes differ little on gold and by
more than the limit on oil. On the days measured, the index itself then moved further between the 2:30 p.m. snapshot and
the 4:00 close than the two sets of quotes differed.

## What is running now

**H8**, registered 4 December 2026 ([osf.io/nzshu](https://osf.io/nzshu)): on the same contracts at the same minute, is the
free feed's 30-day volatility the same as OPRA's on average, to within 0.10 points, for each of eight funds? The window is
7 December 2026 to 29 January 2027. It is read once, after the window closes, by a script frozen beforehand. There is no
result before then.

**H11**, registered 26 December 2026 ([osf.io/j7u85](https://osf.io/j7u85)): does H3's result travel, with nothing changed? H11a
asks it of Apple, a name the recipe was never set on, over H3's own days. It holds: 0.296 points from Cboe's index on Apple over
41 days, against the same limit of 1.0. Those days were already recorded, so it is a secondary-data analysis. H11b and H11c ask
it of the same five funds and of Apple on new days, 1 February to 30 March 2027, and have not been read.
*Index closes: Cboe Global Markets.*

## Why the numbers can be checked

- **Written down first.** Each claim, with its limit, window and method, is committed to `hypotheses/` before the analysis
  that tests it is run; for H3, H5e, H7, H8, H11b and H11c, before that data existed. Three changes after seeing output abandon a claim.
- **Failures stay.** H5e, H6a and H7a failed, and so did a forecasting benchmark. They are reported beside the ones that held.
- **Checked by things that can fail.** `tools/pressure_test.py` runs more than 440 read-only checks before every push;
  `tools/audit.py` breaks each safeguard on purpose and requires its check to fail; and a second implementation that shares
  no code (`tools/independent_replica.py`) agreed on 1,302 of 1,302 values on 13 November 2026.
- **Corrections sit beside the original,** dated, on the page and in the files.
- **Licensed data never enters the repository.** Aggregates only, each with its credit line.

*This front section was rewritten on 23 December 2026. The project began on 4 September as a test of the volatility risk
premium; that background follows.*

## Where it began: the volatility risk premium

Options are priced off an implied volatility — the market's forecast of how much
a stock will move. There's a well-documented finding in the literature that
implied volatility systematically *exceeds* the volatility that subsequently
shows up, meaning options tend to be expensive. That gap is called the
volatility risk premium.

I wanted to test whether it appears in data I gathered myself, rather than take
it on authority.

## Why collect rather than buy

Historical options data with a full implied-volatility surface is the expensive,
gated part of options research. Vendors like OptionMetrics and ORATS price it for
institutions. Live quotes, by contrast, are close to free.

So this trades time for money: record a daily snapshot, and after six months
there are six months of history for a fixed universe, history that cannot be
collected afterwards. Started 4 September 2026.

## Method

`record.py` runs every weekday at 14:30 New York time via GitHub Actions, started by an
outside trigger (GitHub's own scheduler, kept as a backup, was delayed by up to six
hours), and refuses to record once the US session has closed. For each of 109
tickers it:

1. Fetches the underlying's spot price
2. Pulls the option chain filtered to strikes within ±8% of spot and expiries
   21–45 days out
3. Selects the call closest to 30 days to expiry, then closest to at-the-money
4. Records spot, strike, expiry, bid/ask, implied volatility, and greeks

One row per ticker per day, appended to `data/iv_history.csv`. Same-day reruns
are deduplicated, and weekends and exchange holidays are skipped outright
(checked against the market calendar), so no row is written for a day the
market never traded.

At-the-money and ~30 days is deliberate: that's where gamma is highest and where
implied volatility is most reliably quoted, which keeps snapshots comparable as
contracts roll.

*Corrected 3 Dec 2026, beside the original (an outside review): at the money is where gamma is highest for a given
expiry, but it keeps rising as expiry shortens, so ~30 days is not gamma's peak. The 30-day choice is for comparable,
reliably quoted snapshots.*

## The universe

109 tickers chosen for *spread*, not count — 109 correlated tech names would be
one observation repeated 109 times. Started at 52; expanded to 109 on 5
September 2026, one day into collection, when the cost of uneven history was a
single day. Candidates were screened live against the API and kept only if
implied volatility, all five greeks and a two-sided quote came back with a
spread under 60% of mid.

| group | why |
|---|---|
| Index ETFs (SPY, DIA, QQQ, IWM, MDY) | Baseline, ascending volatility by market cap |
| Non-equity (GLD, SLV, TLT, IEF, USO, UNG, FXE, EEM, EFA) | Volatility driven by different forces — tests whether the premium is equity-specific |
| Sector ETFs (10) | Regime coverage without single-name earnings noise |
| Mega-cap tech (5) | The liquid, heavily-traded middle |
| High-vol growth (NVDA, TSLA, AMD, PLTR, COIN, MSTR, SMCI) | Top of the volatility range |
| Defensives (JNJ, PG, KO, PEP, WMT, MCD, VZ) | Anchors the bottom — without these everything clusters 20–45% |
| Financials, energy, industrials | Sector variety |

First run confirmed the spread is real: implied vol ranged from 4.2% (FXE) and
5.1% (IEF) at the low end up to 72.1% (MSTR). The expansion widened it further,
adding LQD at 4.9% and MARA at 82%.

## The analysis (planned for the collected panel; not yet run)

For each snapshot, compare the implied volatility recorded that day against the
volatility the underlying actually delivered over the following 30 days.

If realized consistently comes in below implied, the premium is present. The
questions worth asking:

- Does it hold across asset classes, or only in equities?
- Is it larger for index ETFs than for single names? The literature says yes,
  and attributes the gap to a correlation risk premium.
- Does it scale with the volatility level, or is it flat?
- Is it large enough to survive bid-ask costs? (The `bid`/`ask` columns exist
  precisely so this can be answered rather than assumed.)

A null result is a real result. If the premium doesn't clear costs in this
sample, that is worth writing up as it stands.

One caution that shapes the whole analysis: sampling daily while looking forward
30 days means consecutive observations share almost the same realized path, and
all 109 tickers on a given day share a market factor. A pooled t-test across
every row would report significance on pure noise — simulated at 65–89% false
positives against this exact design. The effective sample size is roughly the
number of *non-overlapping* windows, not the number of rows. `HANDOFF.md` §4
carries the corrected method.

*Corrected 3 Dec 2026, beside the original: `analyze.py --simulate` (seeded, 400 replications per case) prints 63.8%
with no market factor and 93.0% with one (rho 0.5), so read the range as 64-93%; the passage below quotes the first
case.*

## Companion pages

`tools/lab.html` is the side study in `lab/` (exploratory, registered in
`lab/REGISTRATION.md` before any data was bought): how much of the volatility premium a retail seller
of fund straddles keeps after spreads, commissions and margin, 2016-2026, on OPRA quotes. It shows
aggregates only and is rendered by `lab/report.py` from the private summaries; the pressure test
checks the page against them, and its credits, wherever they exist.

`tools/gamma-lab-v2.html` is a delta-hedging simulator built alongside this. It shows why
the question matters: a long option, delta-hedged, profits when realized
volatility exceeds implied. It includes transaction costs, stochastic implied
vol, and jumps, and sweeps rebalance frequency to find where net profit peaks.
(`tools/gamma-lab.html`, 4 Sep 2026, is the first version, without them.)

## Data notes and limitations

- **Feed**: Alpaca's free `indicative` options feed for quotes, and the `sip`
  consolidated tape for stock closes. Options quotes are indicative, not exact
  NBBO: Alpaca's documentation calls the feed "a free derivative of the original
  OPRA feed" whose "quotes are not actual OPRA quotes", and an Alpaca staff
  member describes it on the community forum as "based upon real time OPRA data
  but it's randomized a bit" (12 Sep 2025; a staff statement, not a contractual
  term; both checked at source 12 Oct 2026). How much that alteration moves a
  volatility estimate is itself measured here, against OPRA on the same
  contracts at the same minute (H8, registered 4 Dec 2026, read after 29 Jan 2027). Stock closes
  moved from `iex` to `sip` on 7 Sep 2026: `iex` is a single venue carrying a
  low single-digit share of volume, so its close is not the official closing
  print, and its free history is both shallower and ragged.
- **Snapshot timing**: one reading per day, so intraday volatility is
  invisible. Since 1 Oct 2026 an outside trigger (cron-job.org) starts the
  recorder at 14:30 New York (11:30 on NYSE early-close days); the surface
  follows at 14:40, so its quotes sit at about 18:40 UTC in summer time. The
  trigger has been set in New York time since 9 Oct, so the 1 November clock
  change does not move the snapshot within the session. Before 1 Oct, GitHub's
  own cron (14:47 UTC) ran late and unevenly, putting September's surface
  snapshots between about 18:40 and 20:00 UTC; `pressure_test.py` warns while
  the last ten days span more than an hour. GitHub's cron stays as a backup and
  exits without recording if it fires before the trigger's slot.
  `tools/panel_health.py` fails if a snapshot ever lands outside the session.
- **Expiry drift**: MDY and FXE lack weekly options and fall back to ~42-day
  expiries. The `dte` column records this so it can be controlled for.
- **Wide quotes on FXE and XLU**: on day one FXE quoted 0.63/1.27 and XLU
  0.45/0.79 — spreads of 67% and 55% of the mid respectively. Wide enough that
  the mid is unreliable for both. *(Over the 76 days to 23 Dec 2026: FXE's median spread is
  55% of the mid and it had no usable quote pair on 12 days, so its level is not read; XLU's
  is 13%, above 25% on 14 days. Both stay in the panel as recorded.)*
- **Survivorship**: the universe is fixed as of Sept 2026 and doesn't adjust for
  future delistings or index changes.
- **Vendor-computed IV**: implied volatility and greeks are calculated by Alpaca
  from its free *indicative* feed rather than from exact NBBO quotes, using a
  documented Black–Scholes solver but an undocumented risk-free rate and
  dividend treatment. Levels should be read as approximate.
- **At-the-money only, and calls only**: implied vol varies by strike, and that
  shape carries information this dataset doesn't capture. An ATM Black–Scholes
  IV also approximates the *volatility* swap rate rather than the model-free
  variance swap rate that VIX-style measures use — which understates the
  premium, and understates it more for index ETFs than for single names.

## Data availability and terms of use

Checked against each provider's own terms on 10 Oct 2026 (HANDOFF 18 has the
clauses). Code and derived results are published; licensed raw data is not.

| Source | What this project uses | What is in this repository | Terms, and status |
|---|---|---|---|
| Alpaca Markets (free Basic plan) | indicative option quotes, IEX/SIP stock bars | the daily snapshots in `data/` | Alpaca's Terms and Conditions require written consent to republish Content; asked 9 Oct 2026, and Alpaca answered 10 Oct that the package may be used as the author pleases provided the market-data use stays personal and non-commercial |
| Cboe Global Markets | daily index closes, read at run time from Cboe's public files; methodology documents | none (cached locally, git-ignored) | website terms require consent to use Materials "to verify or correct other data"; requested 10 Oct 2026 and **approved by Cboe on 4 Nov 2026**, as requested: non-commercial research, aggregates only, credited |
| FRED, Federal Reserve Bank of St. Louis | DGS1MO; Cboe series reprinted with permission (EVZCLS, VXXLECLS, VIXCLS) | none (cached locally, git-ignored) | non-commercial educational use permitted with citation; copyrighted series keep Cboe's notice |
| Databento (OPRA consolidated quotes; Core Indices, DBIX.CORE) | one-minute NBBO, historical, for checks and the `lab/` side study; one-second values of Cboe's volatility indices, kept sealed until the verdicts they bear on are recorded | none; derived aggregates only | OPRA's terms pass through; credited "Data provided by Databento" |
| Bloomberg (Pepperdine terminal) | four days of option quotes for checks | none; derived aggregates only | library terms: derived figures with "Source: Bloomberg Finance L.P.", raw data never in an open repository |
| LSEG Workspace (Pepperdine) | one-minute VIX bars, saved 14 Oct 2026; in no result so far | none; summary statistics only | library terms: summary statistics with "Data source: LSEG Workspace.", raw data never shared |
| Compustat, via Wharton Research Data Services (Pepperdine) | daily S&P 500, DJIA, Nasdaq-100 and Russell 2000 prices, for a planned test (H10, a draft) | none; nothing published from it so far | WRDS's terms: aggregates only, credited "Data were obtained from the Compustat database via Wharton Research Data Services (WRDS)." |

**Licence.** The code and documentation written for this project are released under the MIT
licence (`LICENSE`). The licence does not cover third-party data: the snapshots in `data/` were
recorded from Alpaca Markets and remain subject to Alpaca's terms (personal, non-commercial use),
and the Cboe, FRED, OPRA, Bloomberg and LSEG material is governed by its owners' terms above.

This product uses the FRED® API but is not endorsed or certified by the Federal
Reserve Bank of St. Louis. Use of FRED data is subject to the
[FRED® API Terms of Use](https://fred.stlouisfed.org/docs/api/terms_of_use.html).

## Two samples, one codebase

The binding constraint here is not data, it is **independent observations**. Each
reading looks 30 days ahead, so neighbouring days share almost the same future, and
most tickers move together: the panel gains about one independent episode of the
market factor in every 21 trading days. Its 76 trading days to 23 Dec 2026 hold
about three. *(Corrected 23 Dec 2026, beside the original: this said "~40 trading days
but only about six independent episodes". By the project's own rule 40 days hold
about two; six is what six months give.)* `analyze.py
--simulate` demonstrates the consequence: under a true null with zero premium
by construction, a pooled test across tickers rejects 63.8% of the time, while
a non-overlapping test sits near its nominal 5%.

No additional column fixes that. Only additional observations do. So there are
two samples running **identical code**:

- **Sample A** (`samples/long/`) uses free Cboe volatility indices as the
  implied-vol measure, 2016-2026, up to 127 non-overlapping episodes per pair
  (74 to 110 on the four pairs whose index stopped early). This
  is where the method is validated. Tested 7 Sep 2026: the premium is
  significantly positive on **9 of 11** underlyings, VIX/SPY at +3.52
  volatility points, t = 5.14. *(Clarified 3 Dec 2026: 9 of 11 before adjustment and under Benjamini-Hochberg's,
  8 of 11 under Benjamini-Yekutieli's adjustment for the eleven tests, as H1's file records.)*
- **Sample B** (`samples/panel/`) is `data/iv_history.csv`, N ≈ 3 so far. The same
  frozen code runs on it and the result is reported with its sample size
  stated.

Sample A is a **different estimand** and is never presented as a result about
the collected panel: Cboe's indices are variance-swap-style and integrate the
whole strike surface, while this project records at-the-money implied vol. The
measured gap across four matched pairs on 4 Sep 2026 was 3.61 volatility
points, and that gap is the skew premium.

*Corrected 3 Dec 2026, beside the original: "is the skew premium" says more than one day's comparison measured.
The 3.61 is the mean signed gap, each Cboe index minus this project's at-the-money volatility, over QQQ, IWM, USO
and GLD on 4 Sep 2026 (all four positive). It mixes the smile, which the index integrates and an at-the-money
reading leaves out, with the index-versus-fund difference on QQQ and IWM and, on every pair, the time between the
snapshot and the index's close; nothing here separates the parts. Index values: Cboe Global Markets.*

## The strike surface, and what free data actually costs

Recording at-the-money implied volatility answers how large the premium is. It
cannot answer **where in the strike surface it sits**, which needs the whole
smile and, to say anything about liquidity, the volume at each strike.

From 14 September 2026 a second recorder captures that: eight underlyings, two
expiries, forty strikes spanning +/-30% of spot, with **bid, ask, implied
volatility, all five greeks, volume and open interest per contract**. It costs
no additional API calls, because the original recorder was already fetching
those strikes and discarding all but one.

**The measurement question this makes possible.** Cboe publishes the
authoritative model-free volatility index for five of those underlyings
(SPY/VIX, QQQ/VXN, IWM/RVX, GLD/GVZ, USO/OVX). So a model-free estimate built
from a *free, indicative, non-OPRA* feed can be checked against the
authoritative number on the same day. For GLD/GVZ and USO/OVX it is the same
underlying: Cboe builds those indices from GLD's and USO's own options. VIX,
VXN and RVX are built from *index* options (SPX, NDX, RUT), while the free feed
records the tracking funds' options (SPY, QQQ, IWM), so on those three pairs
the gap also carries the small difference between an index and the fund that
tracks it (dividends, settlement style, a different set of listed options).
Nobody with a research budget
measures what free data costs, because they buy OptionMetrics instead.

*Corrected 3 Dec 2026, beside the original: as the paper states it, to our knowledge no study benchmarks a free
retail options feed against OPRA or Cboe's indices (dated searches of 9 Oct and 25 Dec 2026, the paper's Appendix D). Why
others have not is a guess, not a finding.*

Calibrated 11 September 2026, implementing Cboe's own methodology:

| strike band | mean absolute gap vs Cboe, five funds |
|---|---|
| +/-10% x 20 strikes | 3.97 vol pts |
| +/-20% x 30 strikes | 1.31 |
| **+/-30% x 40 strikes** | **0.59** |

*Changed 23 Dec 2026: five-fund averages only. This passage also gave one day's index levels and single funds' gaps;
Cboe's approval of 4 Nov covers aggregate statistics. The registered table in H3's file stays as it was recorded.*

The gap was never data quality. It was strike truncation, and it bites hardest
where volatility is highest: a fixed +/-10% band spans about 2.2 standard
deviations of a month's move at a volatility of 16, but only 0.6 at 60. Crude oil,
the most volatile of the five, was the worst. **Any study using a fixed percentage strike band is
therefore most biased on exactly the high-volatility names most likely to be
interesting.**

*Corrected 3 Dec 2026, beside the original: "never data quality" says more than this one day measured. Widening
the band cut that day's mean absolute gap from 3.97 to 0.59 points, so truncation was most of it. The registered
comparison of the quotes themselves later found a data effect on oil: H7a fails - rebuilt with Cboe's own rules
from the same minute's quotes, the free feed and OPRA differ by a mean absolute 0.316 points on USO over 24 days,
against a 0.25 bar (GLD 0.034). Data provided by Databento (OPRA consolidated NBBO).*

### Measuring the premium across strikes, without cancelling it

The obvious approach does not work, and the arithmetic is worth stating. If the
premium at strike K is `IV(K)^2 - RV` and `RV` is one number shared by every
strike that day, then differencing two strikes cancels the realised term
exactly and leaves the shape of the implied volatility surface, which is the
volatility smile, which Bollen & Whaley published in 2004.

So the outcome here is **strike-specific**: the delta-hedged gain of Bakshi &
Kapadia (2003). Buy the option, short delta shares, rebalance daily, see what is
left. The hedging path depends on the contract's own gamma, so it does not
cancel. A negative hedged gain means the buyer paid for more movement than
arrived, which is a positive variance risk premium. *(Clarified 3 Dec 2026: on average over many independent
windows; one window's negative gain can be a quiet month, not a premium.)*

### Repo structure

```
record.py                  the daily ATM recorder, 109 tickers
surface.py                 the daily strike-surface recorder, 8 underlyings, plus two
                           separate passes: a wide band (high-volatility names) and,
                           from 9 Oct 2026, the monthly USO/GLD legs Cboe's OVX/GVZ use
analyze.py                 shared estimators and statistics, used by every sample
modelfree.py               Cboe's variance formula on the surface, and the gap to Cboe
hedged.py                  per-contract delta-hedged P&L (Bakshi & Kapadia 2003)
data/iv_history.csv        the ATM panel (Sample B), append-only
data/iv_history.pre-17col.csv   one-time migration backup, immutable
data/surface.csv           the strike surface, +/-30% (H3/H4 read only this)
data/surface_wide.csv      beyond +/-30% on high-volatility names (sensitivity, H5e)
data/surface_monthly.csv   USO/GLD third-Friday legs from 9 Oct 2026 (H7)
data/dividends.csv         ex-dates and amounts for H4's dividend adjustment
hypotheses/                pre-registered, dated, committed BEFORE the test
samples/long/              Sample A: ten years of Cboe indices (H1, H2, H6)
tools/ovx_replicate.py     Cboe's own OVX/GVZ rules on OPRA quotes (exploratory)
tools/h7_reader.py         H7's reading, on that replica
tools/h8_quotes.py         H8's instrument (finished 2 Dec 2026; registered 4 Dec): the same contracts, free vs OPRA
tools/h5d_reader.py        H5d's one reading: empty far bids and the inflation they cause (26 Dec 2026)
tools/h11_reader.py        H11's reading: Apple, and new days (registered 26 Dec 2026)
tools/alpaca_opra_probe.py does Alpaca's free plan serve OPRA? (answered no, 10 Oct)
tools/record_verdict.py    writes due verdicts in fixed wording, unattended
tools/pressure_test.py     read-only integrity and known-answer checks (more than 440 on 23 Dec 2026)
tools/audit.py             breaks each safeguard on purpose; each check must fail
tools/calibrate.py         every instrument against a known reference truth
tools/independent_check.py the second implementation, against every recorded reading
tools/h4_overlap.py        how often H4's tests reject a true null on the real calendar of overlapping runs
tools/site_results.py      the page's and this file's results, written from the hypothesis files
tools/site_bloomberg.py    the page's Bloomberg figures against the reader's own output
tools/paper_check.py       the paper draft's numbers, verdicts and citations against the record and its reference list
tools/paper_build.py       the paper draft as a PDF to read, its figures drawn from the record (kept out of the repository)
tools/lint.py              pyflakes, pinned: names that do not exist; runs on every push that touches Python
tools/seed_frozen_rate.py  gives a fresh clone the frozen rate the registered numbers use
tools/test_*.py, lab/test_lab.py, poster/test_*.py   the unit suites: hand-computed cases, synthetic data
```

The rule that holds the rest together: **nothing becomes a model variable
without a hypothesis in `hypotheses/` dated before the join that tests it.**

## Running it

```bash
pip install -r requirements.txt    # the exact versions both recorders install
export ALPACA_KEY="..."
export ALPACA_SECRET="..."
python record.py
```

`python record.py --probe SPY` dumps a raw API response for debugging.

Automated via `.github/workflows/record.yml`; keys live in repository secrets.

### Reproducing the registered numbers from a fresh clone

Every registered reading discounts at the 1-month Treasury rate frozen on 10 Sep 2026 (3.91%,
DGS1MO). The FRED cache that holds it is git-ignored, so seed that one value first:

```bash
python tools/seed_frozen_rate.py
FRED_KEY=use-cache python modelfree.py          # H3/H5e, as registered
FRED_KEY=use-cache python modelfree.py --wide   # H5e's wider band
FRED_KEY=use-cache python hedged.py             # H4
```

Checked 10 Oct 2026: a fresh clone of this repository printed all three byte-for-byte identical
to the registered runs. Running without `FRED_KEY` uses r = 0, and with a real key today's rate,
so the numbers move slightly; that is the frozen input missing, not a different result.

Re-checked 3 Dec 2026, after the November readings: a fresh clone of the public repository (`c647f30`), seeded
as above, printed `modelfree.py` and `modelfree.py --wide` with `--through 2026-11-11`, and `hedged.py`,
byte-for-byte identical to the working checkout. In that clone the frozen H3 scorer (`tools/h3_scorer.py`) prints
H3's reading of record exactly (0.708 over 205 readings; H3c's p 0.0104), and the frozen writer's own scoring of
the `--wide` output gives H5e's FINAL reading again (0.905 over 35 days, closer on 26, FAILS). H7 needs the
licensed OPRA files and was not re-run this way. A run past 11 Nov can differ in its newest rows until the local
copy of Cboe's closes is refreshed. Index closes: Cboe Global Markets.

## Status

- [x] Recorder built and running daily
- [x] Universe selected, first clean run 2026-09-04
- [x] Schema migrated 17 -> 32 columns, first full 109-ticker run 2026-09-08
- [x] Sample A built and H1 tested, 9 of 11 pairs significant
- [x] Strike surface recording, with volume and open interest, from 2026-09-14
- [x] Model-free estimator calibrated against Cboe's indices (a mean absolute 0.59 points over five
      funds on the one calibration day, 11 Sep; the running series is H3)
- [x] Delta-hedged P&L estimator, 30 hand-computed unit tests
- [x] H5 (quote quality in the wings) and H6 (implied volatility against a trailing
      range) tested; H7 (the free feed through Cboe's own rules) collected from 9 Oct
- [x] ~40 trading days accumulated: the H3, H5e and H7 windows closed on Wed 11 Nov 2026
- [x] H5e's final reading (12 Nov: fails, 0.91 against 0.5) and H7 (13 Nov: H7a fails on oil, 0.316 against
      0.25; H7b holds on gold, 0.172 against 0.30), read once by the unattended workflow; H3's reading of
      record holds (0.708 over 205 readings, against 1.0); the timing measurement read once, 13 Nov
      (`hypotheses/README.md` has every outcome; OPRA figures: Data provided by Databento; index closes: Cboe
      Global Markets)
- [x] H5d, found unread on 25 Dec, read once on 26 Dec: holds (0.642 points for each empty far bid, almost all of it USO's)
- [ ] H8, the free feed's quotes against OPRA's on eight funds: registered 4 Dec, window to 29 Jan 2027, read once after it
- [x] H11a, the recipe on Apple, registered and read once on 26 Dec (secondary data): holds (0.296 points over 41 days,
      against 1.0)
- [ ] H11b and H11c, the recipe on new days: window 1 Feb to 30 Mar 2027, read once from 31 Mar 2027
- [ ] Realized-vs-implied analysis on the live panel
- [ ] Write-up (February 2027)
