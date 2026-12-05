# OSF registration of H8: what to paste (prepared 4 Dec 2026)

**DONE 4 Dec 2026: registered at https://osf.io/nzshu** (5 Dec 03:45 UTC, 22:45 on 4 Dec in New York; Secondary
Data Preregistration; no embargo; public once Gabriel approved OSF's email). He filled the form in his browser, field
by field, from this sheet and Vega's answers in chat, which fitted the text to the template's own fields and added a
few sentences that restate the registration (the hypothesis is non-directional; the subset; representativeness; no
outlier removal or weights; no correction across funds). OSF filled the title and description from the 10 Oct
registration; he corrected both after submitting (03:51 UTC), with a sentence saying so. The six files OSF froze
match the repository byte for byte (sha256 checked). The OSF page, not this file, is the record of what was submitted.

**What this freezes:** H8 exactly as the repository registered it on Fri 4 Dec 2026
(`hypotheses/2026-12-04-h8-free-feed-vs-opra-quotes.md`), with an independent timestamp, before its window opens on
Mon 7 Dec 2026. Git dates are set on the committer's own machine; OSF's are not. Do it before Mon 7 Dec.

**Steps (on osf.io, Gabriel's account; the same route as 10 Oct and 6 Nov):**
1. Open the project: https://osf.io/n8y3z
2. *Files*: make a folder `h8-registered-2026-12-04` and upload these six files from the repository:
   `hypotheses/2026-12-04-h8-free-feed-vs-opra-quotes.md`, `docs/drafts/2026-12-02-h8-registration-draft.md`,
   `H8-DRAFT.md`, `tools/h8_quotes.py`, `tools/h8_index.py` and `PROTOCOL.md`. No data files.
3. *Registrations* -> *New registration* -> template **"Secondary Data Preregistration"** (the one used on 10 Oct
   and 6 Nov). If it asks you to confirm it is a research plan, tick it.
4. Paste each answer below into the field with the matching heading; where a heading differs a little, use the
   closest field. Where a field is not listed, write "Not applicable".
5. Data availability: choose **"available through protected access"** (OPRA is licensed), as on 6 Nov.
6. Attach the uploaded files where the form offers it; **no embargo** (the repository is already public); licence
   MIT, as before; submit. A registration cannot be edited afterwards; that is the point.
7. OSF emails you an approval link: click it, or OSF approves by itself after 48 hours. Send Vega the registration's
   link; it goes into the registration file's header, HANDOFF and this file.

---

## Title
Free versus consolidated options quotes: does a free retail feed give the same 30-day volatility as OPRA, within
±0.10 points? (H8)

## Description
A non-commercial undergraduate study (Pepperdine University) measuring how much precision free, retail-grade options
data loses against authoritative references. H8 isolates the quotes. For eight funds (SPY, QQQ, IWM, GLD, USO, TSLA,
NVDA, AAPL), the same contracts at the same minute are priced twice, from Alpaca's free indicative feed and from the
consolidated OPRA quotes (NBBO), and both go through the same registered 30-day model-free estimator. Each fund's mean
daily difference is tested for equivalence within ±0.10 volatility points over 37 trading days, Mon 7 Dec 2026 to
Fri 29 Jan 2027.

It was registered first in the public repository https://github.com/gabrielmitton-cloud/volrec on 4 Dec 2026, before
any day of its window existed: `hypotheses/2026-12-04-h8-free-feed-vs-opra-quotes.md`, sha256
77749b88604b6ab52cc8dcabd535e6ddd88d38626e2d8e9e4e6d03d8ef098203 (the commit and its date:
https://github.com/gabrielmitton-cloud/volrec/commits/main/hypotheses/2026-12-04-h8-free-feed-vs-opra-quotes.md).
The two scripts that print the reading are pinned in it by sha256. The project's earlier registrations:
https://osf.io/z5gfu (H5e, H7) and https://osf.io/4mcgf (the timing measurement).

This is a test on data not yet recorded, frozen with the project's standard template. Disclosed: the window was
first planned as 1 Dec 2026 - 29 Jan 2027, with registration on 24 Nov. The registration was missed, so the window
was moved to open on 7 Dec, its end unchanged, before any day of the new window existed. 1-4 Dec are pilot days,
and none of them has been read.

## Research questions
Does the free feed's own quote data, put through the registered estimator, give the same 30-day volatility as OPRA's
quotes at the same moment, for each of the eight funds the project records?

## Hypotheses
From Mon 7 Dec 2026 through Fri 29 Jan 2027, for each of SPY, QQQ, IWM, GLD, USO, TSLA, NVDA and AAPL, the mean daily
difference between the free feed's 30-day model-free estimate and the same estimate from OPRA quotes (the same
contracts, both feeds at the snapshot minute) lies within ±0.10 volatility points, shown by two one-sided tests at 5%.
Each fund is reported; the headline is how many of the eight show equivalence.

## Data: datasets used
1. The free feed: the project's daily recording of Alpaca's free indicative options feed, each fund's strike band,
   about 14:40 New York each trading day (`data/surface.csv`).
2. OPRA consolidated NBBO from Databento (OPRA.PILLAR, cbbo-1m, one-minute), the same contracts, bought one day at a
   time by the project's private nightly run.
3. Descriptive only, never part of the verdict: Databento Core Indices one-second bars for OVX, GVZ, VXAPL, VIX, VXN
   and RVX, bought and sealed by sha256 nightly, read only after the window closes.
4. One frozen risk-free rate, 3.91% (FRED, DGS1MO, frozen by the project).

## Data: public availability
(1) Public in the repository, published with Alpaca's agreement for personal, non-commercial research use. (2) and
(3) Licensed, not redistributable; only aggregates are published, credited "Data provided by Databento". (4) Public
(FRED).

## Data: access
https://github.com/gabrielmitton-cloud/volrec ; Databento (licensed: OPRA.PILLAR, DBIX.CORE) ; FRED.

## Data: date of download / collection
- Free feed: recorded each trading day by the project's scheduled workflows.
- OPRA: bought one day at a time, a day or two after each trading day, for every recorded day from 9 Oct 2026 to
  29 Jan 2027.
- Index files: each window day bought the next night and sealed by sha256, from 7 Dec 2026.

## Data collection procedures
In the repository: the README and the registration file's "Specification" (items 1-3).

## Codebook
OPRA files follow Databento's documented schema (a missing bid is written blank and is read as a zero bid, as the
free feed writes 0). The free feed's columns are the header row of `data/surface.csv` (public), named by the recorder (`surface.py`, `FIELDS`). The registration file defines S0s, S1s,
the snapshot minute T and every rule.

## Variables: manipulated
Not applicable (observational).

## Variables: measured
For each fund and window trading day:
- T: the snapshot minute, the median of the fund's free quote times that day (with an even count, the later middle
  time), cut to the minute.
- S0s: the registered estimator on the free feed's snapshot as recorded, for the contracts OPRA quotes at T.
- S1s: the same estimator on OPRA's quotes for the same contracts: OPRA's record nearest T within 120 s.
- The daily gap: S0s - S1s, in volatility points.

## Knowledge of data: prior publication / dissemination
- The pilot (17 Sep - 8 Oct 2026) is described in the repository and was shown on the project's SCCUR poster
  (21 Nov 2026) as a labelled pilot: the free feed read high on 7 of 8 funds.
- No day of the window exists yet.

## Knowledge of data: prior knowledge of the data
All on days before the window:
- **Calibration, 17 Sep - 8 Oct 2026:** the gap at the free quote's own time and at the snapshot minute, the noise
  floor (OPRA against itself one minute later: 0.004 to 0.051 points), the day-to-day sd (0.011-0.052) and lag-1
  autocorrelation (-0.34 to +0.23). Mean free minus OPRA at the snapshot minute, points: SPY +0.055, QQQ +0.038, IWM
  +0.092, GLD +0.015, USO -0.016, TSLA +0.045, NVDA +0.078, AAPL +0.013. Stated plainly: free reads high on 7 of 8
  funds, and IWM's pilot mean is close to the bound.
- **12 Oct 2026:** at-the-money bid / ask / mid medians, free minus OPRA (a one-off table).
- **17 Oct 2026:** a second implementation reproduced the gaps on all eight funds.
- **5 Nov 2026:** the calibration report on every OPRA day then on disk (to 3 Nov), including the first split of the
  gap by side (about 60-70% with the puts on SPY, QQQ, IWM and GLD).
- **The private nightly compare** (USO and TSLA quote-level aggregates; not H8's statistic, no volatility computed)
  keeps running through the window; its window-day output is not opened for anything bearing on H8 until the reading
  is recorded.
- **1-4 Dec 2026:** pilot days; OPRA files bought, none read.
How the looks shaped the specification: the bound's noise-floor reason and the 30-day minimum came from the
calibration; the window was moved by the calendar, not by any data; no fund, day or estimator was chosen after a look.

*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*

## Analysis: statistical models
Per fund, over its measured window days in date order: the mean gap with a Newey-West (Bartlett) standard error at
lag L, the whole number nearest 1.3·sqrt(T), T being the fund's measured days (8 at T = 37, 7 at T = 30). Two
one-sided tests against -0.10 and +0.10. Each one-sided p-value is fixed-b: the share of 200,000 seeded draws (seed
20261008) of the simulated null at this T and L at or beyond the statistic, in the direction tested. Student's t(T-1)
p-values are printed beside, never in their place. The computation is `tools/h8_quotes.py --window` (sha256
1e5deedf8c62df6f7b40847d906ecf4591084bff20b178c08a502e66ab8a72a1), run on or after Sat 30 Jan 2027.

## Analysis: effect size
The equivalence bound is ±0.10 volatility points per fund: about twice the largest measured noise floor (USO, 0.051)
and 6-25 times the rest.

## Analysis: statistical power
With the calibration's sd and autocorrelation, n_eff is about 23 to 37 of the 37 days and the smallest effect found
80% of the time is 0.005 to 0.030 points. A fund shows equivalence roughly when its mean gap lies inside ±0.077 (the
noisiest) to ±0.096 (the quietest). A fund whose true mean sits near the bound can fail, which is what makes it a test.

## Analysis: inference criteria
A fund shows equivalence when both fixed-b one-sided p-values are below 0.05 (0.05 itself is not below). Otherwise it
does not show equivalence, reported with its mean and p-values. The headline, in fixed wording: "H8: k of 8 funds show
equivalence within +/-0.10 points (m measured)." It is a tally of eight separate tests, not a joint statement about
all eight. Nothing is re-run with another bound, window, lag or draw count.

## Analysis: data exclusion
- Only the window's 37 trading days count (25 Dec, 1 Jan and 18 Jan are holidays; 24 Dec, a half day, counts).
- A day recorded after the market's close is not measured.
- A fund with fewer than 30 measured days is reported as not measured and not counted among those showing
  equivalence.
- Gaps that never vary mean a broken instrument: that fund does not show equivalence, nor does one whose standard
  error is not a positive finite number.

## Analysis: missing data
Never filled. A fund-day counts only when both estimates exist and are finite numbers. Every other window day is
listed by date with its reason (recorded after the close, no free snapshot, no OPRA file, an empty OPRA file, or no
reading from its files). The reading waits until every window day's OPRA file is on disk, or reads what is in on
Fri 12 Feb 2027.

## Analysis: reliability and robustness
The reading refuses to run before 30 Jan 2027 (New York's date), at any rate but the frozen 3.91%, or with no
measured day. Testing: 131 known-answer tests on synthetic files in the real formats, 57 more for the index reading.
The project's auditor breaks each of H8's 92 safeguards on purpose and requires a check to catch it (420 of 420 across
the project on 3 Dec 2026). A second implementation reproduced the pilot gaps.

## Analysis: exploratory analyses
Descriptive only, no bar, never part of the verdict, printed by the same run: (a) free minus OPRA at the money for
the bid, the ask and the mid; (b) the snapshot gap split into a put part and a call part, in both orders; (c) both
feeds against Cboe's index at the snapshot minute for six funds (this project's estimator is not Cboe's, so a gap
there mixes method with data).

## Statement of integrity
The answers are accurate to the best of my knowledge. Pilot days before the window were analysed as disclosed above;
no day of the window existed when this was registered.
