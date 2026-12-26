# OSF registration of H11 (the Apple test): what to paste

**DONE 26 Dec 2026: registered at https://osf.io/j7u85** (21:47 UTC, 16:47 in New York; Secondary Data Preregistration; MIT
licence; no embargo; accepted and public by 21:52 UTC). At his word ("Fill it in") Vega filled the form in his Chrome from this
sheet and stopped at the Register button. Gabriel confirmed OSF's own statement, that this is a research plan, and pressed
Register himself. Every answer on OSF is this sheet's, word for word, and the five files OSF froze match the repository byte for
byte (sha256 checked). The OSF page, not this file, is the record of what was submitted.

**What this freezes:** H11 exactly as the repository registered it on 2026-12-26 (`hypotheses/2026-12-26-h11-free-feed-apple-and-new-days.md`), with a date nobody here can set.
Do it after the push and before H11a is read (that is before Sat 30 Jan 2027). About 15 minutes.

**Before you start:** the push must have happened, so that the links below open.

**Steps (osf.io, your account; the same route as H8):**
1. Open the project: https://osf.io/n8y3z
2. Click *Files*. Make a folder called `h11-registered-2026-12-26`. Upload these five files from the Volrec folder:
   `hypotheses/2026-12-26-h11-free-feed-apple-and-new-days.md`, `docs/drafts/2026-12-25-h11-registration-draft.md`, `tools/h11_reader.py`,
   `hypotheses/2026-09-12-h3-free-data-model-free.md` and `PROTOCOL.md`. No data files.
3. Click *Registrations*, then *New registration*, and choose **Secondary Data Preregistration**.
4. **Title and description first. OSF fills both in from the last registration: replace both, before anything else.**
5. Paste each answer below under the question with the same name. They are in the form's own order.
6. No embargo. Licence MIT, as before. Read it through once, then submit. It cannot be edited afterwards; that is the point.
7. Click the link in OSF's email (or it approves itself after 48 hours). Send Vega the registration's address.

---

## Title
```text
Does a free options feed's volatility estimate hold on a name it was never set on, and on new days? Apple and five funds against Cboe's indices (H11)
```

## Description
```text
A non-commercial undergraduate study (Pepperdine University) measuring how much precision free, retail-grade options data loses against authoritative references. An earlier test (H3) found that free quotes, put through Cboe's variance formula with a wide range of strikes, averaged 0.708 volatility points from five Cboe indices over 41 days, under a registered limit of 1.0. H11 asks whether that recipe travels, with nothing changed: to Apple, a name it was never set on, and to 40 new trading days from Mon 1 Feb to Tue 30 Mar 2027.

It was registered first in the public repository https://github.com/gabrielmitton-cloud/volrec on 2026-12-26: hypotheses/2026-12-26-h11-free-feed-apple-and-new-days.md, sha256 11fd453a57c7185f073edf6b02fd043e127f433dff5d813f5dcfe4caea5728c4. The program that prints the reading is pinned in it by sha256. The project's earlier registrations: https://osf.io/z5gfu (H5e, H7), https://osf.io/4mcgf (the timing measurement) and https://osf.io/nzshu (H8).

H11 has three parts. H11a is a secondary-data analysis: its days are already recorded, but Apple's estimate has never been set beside Cboe's index for Apple on any day. H11b and H11c are prospective: their days have not happened yet. Index closes: Cboe Global Markets. Aggregates only.
```

---

# Study Information

## Research questions
```text
1. Does the free feed's 30-day volatility estimate, made by a recipe chosen on five funds, land as close to Cboe's index for Apple, a name that played no part in choosing the recipe?
2. Does the earlier result for the five funds (H3) hold on new days?
3. Does the estimate for Apple hold on those same new days?
```

## Hypotheses
```text
H11a (secondary data). On H3's own days, Mon 14 Sep to Wed 11 Nov 2026, the mean absolute gap between Apple's free-feed estimate and VXAPL's close is under 1.0 volatility point.
H11b (new days). From Mon 1 Feb to Tue 30 Mar 2027, the pooled mean absolute gap of SPY, QQQ, IWM, GLD and USO to VIX, VXN, RVX, GVZ and OVX is under 1.0 point: H3a again, by H3a's own rule.
H11c (new days). Over those same new days, Apple's mean absolute gap to VXAPL's close is under 1.0 point, by H11a's rule.

All three are directional: each predicts an average size of gap below 1.0. The three are reported together whatever they say, and none replaces H3's reading of record. The limit is H3's, set in September 2026, and is not chosen again. Expected, said in advance: H11a a pass, because Apple's quotes and strike coverage look good; H11b open, because it turns on how wild oil is in February and March 2027; H11c a pass, less surely than H11a.
```

# Data Description

## Datasets used
```text
1. The free feed: the project's daily recording of Alpaca's free indicative options feed, two expiries and forty strikes within 30% of the price for each name, about 14:40 New York each trading day (data/surface.csv in the repository). On 11 of H11a's 41 days, all before 1 Oct 2026, the recording was made between 13:55 and 15:56.
2. Cboe's published daily closes of VXAPL (Apple), VIX, VXN, RVX, GVZ and OVX.
3. One frozen interest rate, 3.910% (FRED, DGS1MO, frozen by the project), on the new days too.

Type: longitudinal, one observation per name per trading day. Subsets used: Apple on H3's days, Mon 14 Sep to Wed 11 Nov 2026 (H11a); the five funds and Apple on the 40 trading days from Mon 1 Feb to Tue 30 Mar 2027 (H11b, H11c). No paid data is used.
```

## Data availability
Choose: **The dataset is publicly available**

## Data access
```text
The free-feed recordings are in the public repository, published with Alpaca's agreement for personal, non-commercial use. Cboe's closes are read from Cboe's public files when the program runs and are not republished; only aggregates are reported, credited "Index closes: Cboe Global Markets". The rate is public (FRED).
```

## Data identifiers
```text
https://github.com/gabrielmitton-cloud/volrec (data/surface.csv); https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv, and the files named the same way for VXAPL, VXN, RVX, GVZ and OVX; FRED series DGS1MO.
```

## Access date
```text
Free feed: recorded each trading day since 14 Sep 2026; the new days will be recorded from 1 Feb to 30 Mar 2027. Cboe closes: VXAPL's file was opened on 24 and 25 Dec 2026 only to count its dates, with no value printed; its closes are read when each test runs.
```

## Data collection procedures
```text
Documented in the repository: the README (https://github.com/gabrielmitton-cloud/volrec#readme) and the registration file's "Specification" (https://github.com/gabrielmitton-cloud/volrec/blob/main/hypotheses/2026-12-26-h11-free-feed-apple-and-new-days.md).

Representativeness: every trading day of two fixed calendar windows, and names the recorder already recorded. Results describe the time of the recording on those days (about 14:40 New York; between 13:55 and 15:56 on 11 days in September 2026), not other times of day, names or periods. Any recorder change planned for Sun 31 Jan 2027 comes before the new days open and touches neither the 30% band nor how strikes and expiries are picked; a change to either after that date voids H11b and H11c.
```

## Data collection procedures documentation
Leave empty.

## Codebook
```text
The free feed's columns are the header row of data/surface.csv (public), named by the recorder (surface.py, FIELDS). A missing bid is written 0 by the free feed. Cboe's files give a date and that day's index level; only the close is used.
```

## Codebook documentation
Leave empty.

# Variables

## Manipulated variables
```text
Not applicable (observational).
```

## Manipulated variables documentation
Leave empty.

## Measured variables
```text
For each name and trading day:
- Estimate: the 30-day volatility from the free quotes by Cboe's variance formula, exactly as H3 froze it (modelfree.model_free_30d): strikes within 30% of the price, the last expiry at or under 30 days and the first after it, whole days, a 3.910% rate.
- Reference: Cboe's published close for the same date (VXAPL for Apple; VIX, VXN, RVX, GVZ and OVX for SPY, QQQ, IWM, GLD and USO).
- Gap: estimate minus close, in volatility points. The tests use its absolute size.
```

## Missing data
```text
Never filled. A day counts only with a snapshot, a finite estimate and a positive finite close. Every day not counted is named with its reason. H11a: 41 of the window's 43 trading days have a usable snapshot (16 Sep 2026 was not recorded; 28 Sep was recorded after the close and is dropped). H11b and H11c: the days have not happened, so the missing rate is unknown.
```

## Unit of analysis
```text
The name-day: one name on one trading day. H11a: Apple, up to 41 days. H11b: five funds, up to 40 days each. H11c: Apple, up to 40 days. Excluded: a day recorded after the market's close, and any name-day without an estimate and a close that are finite numbers. A name needs at least 30 counted days; with fewer it is "not measured", and H11b is not measured if any of its five funds is.
```

## Statistical outliers
```text
None removed. No day is dropped for its size, for earnings or for a dividend.
```

## Sampling weights
```text
Not applicable. No weights: each counted day of a name counts equally.
```

# Knowledge of Data

## Prior Publication/Dissemination
```text
H3, on the same five funds and the days of H11a, is published in the repository and was shown on a poster (SCCUR, 21 Nov 2026): 0.708 points on average over 205 readings on 41 days, under its limit of 1.0. Nothing has been published on Apple against VXAPL. Index closes: Cboe Global Markets.
```

## Prior knowledge
```text
The study has one author; all knowledge below is his. Apple's estimate has never been joined to VXAPL, on any day, anywhere in the project. Every earlier look at Apple or VXAPL:
- Apple's own 30-day estimate, printed by the project's daily report with no index beside it (from 14 Sep 2026): its level, day by day. It shaped no choice.
- Apple's at-the-money implied volatility on 17 Sep 2026: 23.3%. It shaped no choice.
- Apple as the control when a wider strike band was tested (from 17 Sep 2026): widening moves its estimate by 0.02 to 0.09 points. It shaped no choice; it says truncation is small for Apple, so a pass is more likely.
- H8's pilot, Apple on free quotes against OPRA's (17 Sep to 8 Oct 2026): +0.013 points on average. It shaped no choice; it says the quotes are not the problem for Apple. (Data provided by Databento.)
- VXAPL's public file, opened to count its dates (24 and 25 Dec 2026): a close exists for all 41 days; no value was printed. It did shape a choice: it showed that H3's window is complete.
- Sealed files of Cboe's one-second index values, VXAPL among them (21 Oct to 11 Nov, and from 7 Dec 2026): bought and sealed, never opened for this.
- Apple's expiries, quote times and contract counts in the recording (26 Dec 2026, to check the text): a Friday expiry on each side of 30 days on all 41 days. It shaped no choice.
For the five funds, H3's result is known in full: 0.708 points; running averages of 0.40, 0.598 and 0.708; about 1.16 over the last 40 readings; a 95% interval by day of 0.299 to 1.117. That rise is why H11b is asked. No day of the new window exists yet.
What could be guessed: that Apple's quotes and strike coverage are good. Not how far its estimate sits from Cboe's number. The window, estimator, limit and test are H3's, fixed in September and October 2026; Apple was chosen for Cboe's rules (its index uses the same options and expiries the recorder keeps), not for its numbers. Index closes: Cboe Global Markets.
```

# Analyses

## Statistical models
```text
No regression model.
H11a and H11c: over the name's counted days in date order, the mean absolute gap with a Newey-West standard error at lag floor(1.3*sqrt(T)), T being the counted days (8 at both 41 and 40), tested one-sided against 1.0 with fixed-b critical values. This is H3's own per-fund test (tools/describe.py).
H11b: H3a's rule, the pooled mean absolute gap itself over every reading of the five funds, strictly under 1.0, by the frozen scorer (tools/h3_scorer.py).
The computation is tools/h11_reader.py, sha256 1b7a09e4b343eed147fb2455b887b58792c548d0c93838eeae4762e7217c5238: "--apple" once, after this registration and before Sat 30 Jan 2027; "--new-days" once, from Wed 31 Mar 2027 and no later than Fri 9 Apr 2027.
```

## Effect size
```text
The limit is 1.0 volatility point of mean absolute gap, H3's own. For scale, Cboe's index keeps moving after the 14:40 snapshot: a mean absolute 0.630 points for OVX and 0.207 for GVZ over 16 days. The limit is 1.6 to 4.8 times that. (Data provided by Databento. Index closes: Cboe Global Markets.)
```

## Statistical power
```text
Simulated from H3's five funds (same spread and persistence, 41 days, H11a's own test). A name as steady as GLD or IWM passes four times in five when its true mean absolute gap is 0.83 or less; one like QQQ needs 0.63 or less, and one like SPY 0.56; a name as erratic as USO could not pass in 41 days whatever its average. So H11a and H11c can miss a true pass: a fail with a mean under 1.0 says "not shown", not "shown to be over". H11b is a plain average with a standard error near 0.16: a true pooled mean 0.3 or more from the limit is called right about 19 times in 20 or better, and close to the limit it is a coin toss.
```

## Inference criteria
```text
H11a and H11c hold when the one-sided p-value is under 0.05 that the mean absolute gap is under 1.0. A mean under 1.0 that the test cannot tell from 1.0 fails. H11b holds when the pooled mean absolute gap is strictly under 1.0. No correction is made across the three: each is reported with its own p-value or rule, and all three are reported together. Nothing is re-run with another limit, window, lag or rate.
```

## Assumption Violation/Model Non-Convergence
```text
Nothing is fitted or iterated, so nothing can fail to converge. Day-to-day persistence is handled by the Newey-West errors and fixed-b critical values, not assumed away. Fixed rules, set before the data: gaps that never move have no valid test and are "unscored", never a pass; a name with fewer than 30 counted days is "not measured". The program refuses to run without this registration, at another rate, or before its dates. No other analysis replaces a refused one.
```

## Reliability and Robustness Testing
```text
Before Apple's number is shown, the five funds go through the same path on H3's days and must give H3's recorded figures to the digit (0.708 over 205 readings on 41 days, -0.444, +0.0455); if they do not, nothing is shown. Testing: 44 known-answer cases on made-up files in the recorded layout. The project's auditor breaks each of H11's 22 safeguards on purpose and requires a check to catch it (509 of 509 across the project, 25 Dec 2026). Index closes: Cboe Global Markets.
```

## Exploratory analysis
```text
Descriptive, printed beside and never judged: the signed mean gap; a 95% interval, the day-to-day correlation and the effective number of days for each; for H11b, the five funds averaged by day and every H3 statistic on the new days; for H11a, what H3c's line, fitted on the five funds alone, gives at Apple's average index level.
```
