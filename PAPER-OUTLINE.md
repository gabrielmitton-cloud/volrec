# The February 2027 paper: outline

Drafted 9 Oct 2026, **before** the H5e final and H7 readings (due 12-19 Nov), so the results cannot
shape the framing. The question and section structure below are fixed from today. Results slot into
the places marked; a result that fails is reported in the same place as one that holds.

## Working title
*What Does Free Options Data Cost? Measuring a Retail-Grade Feed Against Cboe's Volatility Indices*

## The one question
**How much precision does free, retail-grade options data lose against the authoritative reference,
and where does the loss come from: the quotes themselves, or the choices made in turning quotes
into a volatility measure?**

Every section answers part of that question. Anything that doesn't is in the appendix.

## The answer, as the evidence stands (to be confirmed by the final readings)
The quotes are not the problem. Measured against the consolidated feed at the same minute, the free
feed's prices sit a small fraction of a bid-ask spread away, and its empty bids are empty on the
market too. Almost all of the gap to Cboe's published index comes from estimator choices: how many
strikes are integrated, which expiries are used, and how empty bids are handled. The one
feed-specific defect is stale one-sided quotes on far contracts the market no longer quotes.

*Corrected 13 Nov 2026, beside the original: the final readings did not confirm the paragraph above as written.
H7a FAILS: run through Cboe's own rules, the free and full-market rebuilds differ by 0.316 on oil, over the 0.25
bar (gold 0.034; and H7b holds, gold's free rebuild 0.172 from GVZ against 0.30). H3 holds (0.708 over 205
readings, bar 1.0); H5e's final fails (0.91, bar 0.5). So the answer now leads as the poster and the site do,
under Gabriel's pre-decided rule (21 Oct, worded 11 Nov): "Widen the strikes, and free data averages within a
point of Cboe's index", with whether the rest of the gap is the quotes or the recipe left open. Beside the test,
never in its place: on the strikes both feeds carry, oil's rebuilds differ by 0.132 (a companion reading written
down on 17 Oct, before any reading), and Cboe's walk ran past the free file's +/-60% strike edge on 24 of 24 days.
OPRA figures: Data provided by Databento. Index closes: Cboe Global Markets. Aggregates only.*

*14 Nov 2026: the poster now prints the same answer in plainer words for SCCUR's mostly non-finance audience.
18 Nov 2026: those words, "Use a wider range ...", read as an instruction, as if widening caused the result, which
H3 did not test (it measured one fixed range, ±30%); the poster now reads "With a wide range of strike prices, free
data averaged within 1 point of Cboe's index." The claim is the decided one; only the words changed. 19 Nov 2026: the site
prints the same words (Gabriel's choice), so the poster's QR code lands on the same sentence.*

## Sections

**1. Introduction (1.5 pages).** The problem: researchers without a data budget use free quotes; what that
costs in precision is measured here for one free feed. The question. The answer in three sentences. The
contribution: a measurement of this free retail feed against named references (Cboe's published indices, the
consolidated OPRA feed, a Bloomberg terminal), not a new method; and a practical use: testing, with quotes
already in hand, whether a method change improves agreement. The methods are Cboe's and published work's, and
are credited. *(Worded 18 Nov 2026, Astra 2's review: the earlier line claimed no one measures this, which no
search here supports.)*

**2. Related work (1 page).** Short, against the closest papers (Cochrane's advice).
- Cboe's VIX methodology and its mathematics document: the reference being reproduced.
- Hentschel (2003, JFQA): small price errors become large IV errors, worst away from the money
  and at short maturities. The theory for where the free feed's error should show.
- Duarte, Jones & Wang (2024, JF): noise in option prices biases inference about risk premia.
  Why data quality is economically consequential, not cosmetic.
- Osterrieder, Vetter & Röschli: VIX replicated from Cboe quotes to about 0.02 points, timestamp
  mismatch the main error. The closest design, and the floor with authoritative data.
- Wallmeier (2024): OptionMetrics' 3:59 p.m. snapshot alone manufactures IV variation. Timing
  first, before blaming the feed.
- Jiang & Tian (2005, 2007): truncation and discretization error in model-free volatility. This
  paper's truncation result is their mechanism, measured on free data.
- Andersen, Bondarenko & Gonzalez-Perez (2015; 2025): the zero-bid handling H5e tested, and the
  larger interpolation error of monthly-only indices such as OVX and GVZ.
- Carr & Wu (2009): variance swaps and the variance risk premium, which H1 and H2 follow.
- Bakshi & Kapadia (2003): delta-hedged gains (H4, appendix).
- For section 5b (lab/): Santa-Clara & Saretto (2009, JFM 12(3)) - spreads and margin calls on S&P 500
  option writing; Muravyev & Pearson (2020, RFS 33(11)) - effective vs quoted spreads; Dew-Becker,
  Giglio, Le & Rodriguez (2017, JFE 123(2); read in the NBER w21182 version - confirm figures against
  the published text) - only one-month realised-variance risk is priced (Sharpe about -1.7 for a long
  position), which is why the lab trades one-month claims; dealer variance-swap bid-asks of 1-2% up to
  one year give an institutional benchmark for the retail costs measured (units differ; compare with
  care). Goyal & Saretto (2009, JFE 94(2), 310-326) - READ 14 Oct: single-stock options 1996-2006, sorted
  on 12-month historical minus ATM implied volatility; the long-short decile straddle earns 22.7% a month
  at mid, 3.9% when paying the full quoted spread; costs taken at entry only, held to expiry (the lab's
  convention); effective/quoted 50/75/100% (literature: below 0.5, up to 0.8-1 for large stocks); SPAN
  margin needs about $1.42 per $1 written. Rule R1 is only a cousin of their signal (a time-series 21-day
  gate on five funds, not a 12-month cross-sectional sort) - cite it as "in the spirit of", never as
  their rule. Bondarenko (2014, J. Econometrics 180(1), 81-97) - READ 15 Oct: a model-free variance
  contract on S&P 500 futures options, 1990-2009; the long side earns -26.30% a month (only -2.72 of it
  explained by market beta); selling it has a monthly Sharpe ratio of 0.42, about 5x the market's and
  1.6-1.8x selling ATM puts. The size anchor for H1's recovered premium. He also shows the traded
  contract is DISCRETELY sampled realised variance (daily returns), not integrated variance - the
  lab's variance-swap cross-check uses daily returns, the right target - and that hedging errors are
  very sensitive to rebalancing timing. A tension worth one sentence in 5b (different samples and
  instruments, so not a measured comparison): his variance contract beats selling ATM options on a
  risk-adjusted basis, yet the lab finds the strike strip that replicates it costs a retail trader
  2.1-3.3x the ATM straddle to trade (strip held fixed, 28 Oct). Bogousslavsky & Muravyev (working paper, SSRN 4682388, 9 Feb 2025) - READ 14 Oct:
  no fund-option effective/quoted ratio, but retail trades lose 0.9% against a 3.7% quoted spread
  (limit orders), so the lab's 80% retail case is likely pessimistic; $0.65 commission confirmed.
- The gap: "to our knowledge, no study benchmarks a free retail options feed against OPRA or
  Cboe's indices." Backed by the dated search log in the appendix (searches of 9 Oct 2026).
  Free-vs-authoritative comparisons exist only for equities (Clayton & Schmidt 2017, Yahoo vs
  Nasdaq), and vendor pages assert data quality "is the same across providers" untested.

**3. Data (1.5 pages).**
- The free feed: Alpaca's indicative options data, recorded daily from Sep 2026. Quote Alpaca's
  own definition verbatim ("a free derivative of the original OPRA feed... not actual OPRA
  quotes", docs page "Historical Option Data", read 12 Oct 2026). Alpaca staff on the community
  forum (Dan_Whitnable_Alpaca; staff statements, not contractual terms, labelled as such), checked
  at source 12 Oct 2026:
  - 12 Sep 2025 (forum t/17795): "based upon real time OPRA data but it's randomized a bit."
  - 1 Feb 2026 (same thread): it "can vary from the actual `opra` data."
  - 4 Jul 2024 (forum t/14595), the balancing line: "isn't exactly 'dummy' or random values... rather
    'close' or 'indicative' of the actual OPRA data."
  - Another post says it is sampled at most once a second (unofficial, labelled as reported).
  This frames the paper: the free feed is a documented, deliberately altered derivative of OPRA,
  and the project measures what that alteration costs once quotes become a volatility number.
  H8 measures it directly (same contracts, same moment, the registered estimator); the pilot
  reads a few hundredths of a point, high on 7 of 8 funds.
- The references: Cboe index closes; OPRA consolidated quotes (Databento); Bloomberg on four days.
- The recorder's design, and its safeguards: after-close guard, missed-day alarms, pre-registration.
- Licensing: aggregates only, with the credit lines.

**4. Validating the method before using it (1.5 pages).**
- Known-answer calibration: model-free variance on a known volatility, the pricer, test size.
- H1: the volatility risk premium (implied minus realised volatility, in points; not the variance premium) recovered on ten years of Cboe indices (9 of 11 pairs; 8 under BY).
  It shows the code finds a known result before it is trusted on new data.

**5. Results: where the loss comes from (the core, 4-5 pages).** Opens with ONE table of every
registered test: its bar, its window, its verdict, failures included. Then the magnitudes, each
with an interval.
- 5.1 *The quotes.* Free versus OPRA at the same minute, and versus Bloomberg (H5a, H5b, H5f).
  Prices within a fraction of a spread; empty bids match the market.
  [H8's confirmatory reading goes here, 7 Dec 2026 - 29 Jan 2027 (37 trading days), all eight funds;
  registered under PROTOCOL.md before its window opens - see docs/drafts/2026-12-02-h8-registration-draft.md.
  The window moved from 1 Dec on 2 Dec 2026, before any window data existed: the registration had not been made.]
- 5.2 *Strike coverage.* At ±10% the mean gap size over the five pairs is 3.97 points; ±30% brings it to 0.59.
  Truncation scales with volatility: Jiang & Tian's mechanism. H3c measured an association, the gap's size
  rising with the index level, not the mechanism itself.
- 5.3 *Empty bids in the wings.* What zero-bid quotes do to the estimate, and H5e's test.
  [H5e FINAL reading goes here, as recorded.]
- 5.4 *Cboe's own rules.* The step-by-step rebuild: data, quote rules, coverage, expiry, and what
  is left over (USO 0.29, GLD 0.10 from the close). [H7's reading goes here, as recorded.]
- 5.5 *A reconciliation, not a finding* (16 Oct: a FOOTNOTE, not a section). Implied volatilities differ by a day-count convention
  (252 vs 365 days), which is textbook.

**5b. What trading costs a retail volatility seller (exploratory side study).** *(Retitled 3 Dec 2026 after an outside review, beside the original "What the data gap costs a retail investor": the study prices frictions from OPRA quotes and does not turn the volatility gaps into dollars.)* *Decided 16 Oct (Vega, delegated):
HALF A PAGE in the main text - the headline (a retail seller keeps 90-95 cents per paper dollar on the liquid
funds; the risk is crash months, not costs) and the two lessons that serve the main question (the strike strip
costs 2.1-3.3x the ATM straddle, held fixed; data filters flattered GLD's results - corrected 28 Oct: not USO's). Everything below moves to an appendix. Why:
the 12-15 page budget, one question per paper, and less room for anything to read as investment advice.*
From
`lab/` (design: docs/superpowers/specs/2026-10-12-retail-vrp-audit-design.md; rules and predictions
committed before any data: lab/REGISTRATION.md). Short one-month ATM straddles on SPY, QQQ, IWM, GLD,
USO, every month Jan 2016 - Aug 2026, priced on OPRA (Databento), settled on raw closes, under Cboe
customer margin with daily marking (Santa-Clara & Saretto 2009's mechanic) and four cost levels
(Muravyev & Pearson 2020's published fractions). Report, in order:
- The Leak Map: at a modest size a retail seller keeps 95 / 94 / 90 cents per paper dollar on SPY /
  QQQ / IWM and 58 on USO; GLD loses before costs. At a 20% size forced liquidation becomes the
  largest leak (SPY 1.28 -> 0.97 %/month). Every friction credited by Shapley value over all orders,
  range beside it - the same answer as section 5's decomposition.
- The tail: the COVID trade cost 26-35% of the account in one month at the modest size; ten-year
  ruin odds 2-35% (stationary bootstrap, conditional on the sample's crashes).
- The Break-Even VIX: none reliable - costs roughly double in stress but stay hundredths of a point
  on the equity funds, while the premium swings by several points. The widening is *consistent with*
  dealer-inventory models of quoting - Avellaneda & Stoikov (2008, Quantitative Finance 8(3), 217-224,
  doi:10.1080/14697680701381228), where the market maker's spread carries a term that grows with the
  variance of the price (their eq. 30, the approximate solution: gamma sigma^2 (T - t) plus an order-arrival
  term) - an interpretation, not a test of their model (added 21 Oct 2026; equation checked in Gabriel's PDF).
- The strip-versus-ATM cost ratio (2.1-3.3x with the strip held fixed, 28 Oct; P3 holds on 5 of 5) - directly relevant to section 5,
  since the registered estimator is a strip.
- Predictions as recorded: P1 fails, P2 holds as written, P3 holds, P4 fails, P5 holds among funds
  with a paper profit. Exclusions cluster in crash months; with them added back GLD turns worse (straddle
  -3.8% -> -9.3% of premium, not -9.4% as written until 4 Nov 2026; half-account loss odds 35% -> 63%) and USO does NOT (+6.9% -> +7.6% once the
  one trade held across its 2020 reverse split is settled on OCC's deliverable - corrected 28 Oct). The
  added-back rows sit beside the registered ones in the Leak Map's table, the 20% margin table and the stress
  table; the free-data spread table and the break-even curves use the registered months only.
Framing: an implementation audit, not a strategy. Nothing here is investment advice.

**6. Limitations (1 page).** One free feed; about two months; eight underlyings; a snapshot about 80
minutes before the index's close; American options treated with European formulas; the bars set
before the protocol (PROTOCOL.md) existed (H5e's sat near its noise floor); few independent
observations (n_eff reported for every series); the step order of the decomposition (the
orderings the data allows, and their range); Cboe's methodology breaks inside the ten-year
validation sample (PROTOCOL.md lists them); the snapshot's time of day changed inside H5e's and
H7's windows (GitHub's delayed cron until 30 Sep, the 14:30 New York trigger since), so a
before/after split is reported beside the pooled figure; the snapshot's distance from the close is
measured, not assumed: on 25 stress-month days per fund (lab/ OPRA, 2016-2026) the estimator moved a
median 0.53 volatility points between 14:30 and 15:55 (GLD 0.14) - large beside H7's 0.25-0.30 bars - and, on
this project's own days, by the registered timing measurement (read once 13 Nov 2026; descriptive, no bar,
`hypotheses/2026-11-06-index-timing.md`): on 16 days, 21 Oct - 11 Nov, the full-market rebuild sat a mean absolute
0.021 points from OVX and 0.010 from GVZ at the snapshot minute, the free feed's 0.369 and 0.037, and the indices
then moved a mean absolute 0.630 and 0.207 before the close; H5e's skip-only estimate was already 1.117 from OVX at
its minute. It describes the verdicts' gaps and changes neither (one-second index values and OPRA quotes: Data
provided by Databento; closes: Cboe Global Markets; aggregates only); VIX, VXN and RVX are built from index
options (SPX, NDX, RUT) while the free feed records the funds' options (SPY, QQQ, IWM), so H3's gaps
on those three pairs include the index-versus-fund difference (GVZ and OVX are built from GLD's and
USO's own options, so H5e and H7 are like for like); the free feed's quoted spreads are wider than
OPRA's on the liquid funds (SPY about twice), so any trading-cost yardstick comes from OPRA, never
from the free quotes. These belong in the
paper's main text, not a footnote.

**7. Conclusion (0.5 page).** What a researcher with no budget can trust, and what to fix first.

**Statistics added 16 Oct (cold review; descriptive, beside - never instead of - the frozen verdicts):**
for every registered verdict, an interval (block bootstrap or HAC) and the effective sample size n_eff,
labelled "added after registration, descriptive"; and the section 5 table counts EVERY test the project ran
(confirmatory H3/H5/H7 separated from side studies H1, H2, H4, H6 and lab P1-P5) with a Holm-adjusted column
as disclosure. The script is built before the verdicts and run once after them.
**Methods line:** "No human subjects; IRB review not required."
**Presentation (16 Oct, cold review):** the headline stays "on the evidence so far" until the verdicts, and the
poster shows the thin margins (H5a holds weakly; H5f-a sits exactly on its bar; H8's pilot reads high on 7
of 8); at SCCUR, H8 appears only as a labelled pilot. The whole-project count lives in TEST-INVENTORY.md.
**Cboe granted permission on 4 Nov 2026** (non-commercial research, aggregate results only, credited), so the
index closes stay sourced from Cboe's own files, as registered, and the FRED fallback planned from ~13 Nov is
not used. FRED's reprints (VIXCLS, VXNCLS, RVXCLS, GVZCLS, OVXCLS, VXVCLS - all checked live on FRED, 16 Oct
2026; FRED's values agreed with Cboe's files where compared, EVZ over 2,166 days) remain a replication route.

**Appendix.**
- A. The pre-registration record (OSF: https://osf.io/z5gfu for H5e and H7, https://osf.io/4mcgf for the
  descriptive timing measurement): every hypothesis, its bar, its verdict and its adjustment log,
  failures included (H5e, H6a, TimesFM; H7a since 13 Nov 2026).
- B. Side studies: H2 (variance vs volatility; H2a holds as recorded but is NOT robust - clustered on date, 28 Oct, the variance form is t 1.34, p 0.18), H4 (hedged gains), H6 (implied volatility against a
  trailing range).
- C. Reproducing every number: the scripts and commands (a fresh clone reproduces the registered
  readings byte-for-byte after `tools/seed_frozen_rate.py`, checked 10 Oct 2026); an INDEPENDENT second
  implementation written from the method text alone (`tools/independent_replica.py`, standard library only)
  agrees with the readers on every value - 661 of 661 on 17 Oct 2026, largest gap 0.0009 points, from one exact
  strike tie (`tools/independent_check.py`; rerun at verdict time: 1302 of 1302 on 13 Nov 2026, over the
  complete windows) - and a Data Availability statement per
  source (Social Science Data Editors' template README): what each licence allows, and that the
  raw licensed data is not in the package.
- D. The literature search log: what was searched, when, and what was found (9 Oct 2026 reports).

## Where it goes (checked 9-10 Oct 2026; confirm each before submitting)
- **SCCUR, 21 Nov 2026 (San Diego State).** Preliminary results allowed; abstract window closed
  9 Oct 11:59 p.m. A poster or talk of the November readings.
- **Seaver Research and Scholarly Achievement Symposium, spring 2027.** On campus.
- **Journal of Undergraduate Research in Finance.** The best fit: welcomes replications, blind
  faculty review, no revisions (accept or reject, with a referee report), $1,000 Bertus Prize.
  The 2026 deadline was 31 May; expect late May 2027.
- **IAES Best Undergraduate Paper Award.** 2026 deadline 16 June; Word files only; needs a mentor
  letter; the paper must not be submitted elsewhere at the same time - so JURF *or* BUPA in a
  given cycle, not both.
- Most venues need a faculty sponsor: ask one this semester (DESIGN-MEMO.md is the ask).

## Length and style
Twelve to fifteen pages plus appendix. Figures: the truncation curve, the gap decomposition, and
the price-agreement table. Every number in the text comes from a script in the repository.
