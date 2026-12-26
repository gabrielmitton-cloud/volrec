# H11 — The free feed's recipe travels: to Apple, and to new days

**Registered:** 2026-12-26 (Sat), before Apple's estimate has been set beside Cboe's index for Apple on any day, and before any
of the new days exist; the commit that adds this file is the proof. Approved by Gabriel in chat on Fri 25 Dec 2026 ("Approve
both", to "Do you approve the Apple test's text and its exception?"); registered the next day, after the cold re-read, which
made one description exact and changed no definition (adjustment log, 26 Dec).
**Status:** registered. H11a read once, Sat 26 Dec 2026, after the OSF freeze: holds (see Result). H11b and H11c not yet read:
once, from Wed 31 Mar 2027 (item 8).
**Independently timestamped:** OSF, "Secondary Data Preregistration", in the project https://osf.io/n8y3z, frozen by Gabriel
before anything was read: https://osf.io/j7u85 (submitted 26 Dec 2026, 21:47 UTC, 16:47 in New York; public, no embargo).
*Link added 26 Dec 2026, as this line provided; OSF holds this file as registered, sha256
11fd453a57c7185f073edf6b02fd043e127f433dff5d813f5dcfe4caea5728c4.*
**Sample:** B (own panel). H11a: Mon 14 Sep to Wed 11 Nov 2026, H3's own 41 counted days, already recorded. H11b and H11c:
Mon 1 Feb to Tue 30 Mar 2027, 40 trading days, not yet recorded.
**What it costs:** nothing. Cboe's closes are free public files, and no paid data is used.

Written 25 Dec 2026 (UTC) by Vega at Gabriel's "do whatever u think is best i trust u, i want this paper to be soo good". The
text he approved is `docs/drafts/2026-12-25-h11-registration-draft.md`, whose sha256 before its four "Approved" lines were added
is `c378c928ededcbaa2ab99ae41ade7596981e97521b8e6e9202c1cba4f984f1db`. The adjustment log lists every difference from it.

*Index closes: Cboe Global Markets. Data provided by Databento (H8's pilot and the timing measurement, quoted below). Aggregates
only.*

## In plain words

H3 found that free quotes, put through Cboe's formula with a wide range of strikes, averaged 0.708 points from Cboe's index
over 41 days. A careful reader will ask two things. Was the recipe tuned to those five funds? And would it hold on days
nobody had seen? H11 asks both, with nothing changed: the same formula, the same strikes, the same limit of 1 point.

## Why this hypothesis exists

1. **The recipe has never met a name it was not set on.** The ±30% strike band was chosen on 11 Sep 2026 by looking at how
   five funds sat against Cboe's five indices. H3 then tested the same five funds. Apple played no part in that choice.
2. **H3's average was rising when its window closed.** The running readings were 0.40 over 80 readings (8 Oct), 0.598 over
   165 (30 Oct) and 0.708 over 205 (11 Nov); the last 40 averaged about 1.16, over the limit. Averaged by day, the 95%
   interval is 0.299 to 1.117, which spans the limit (H3's file, companion reading of 25 Dec 2026). H3 holds as registered.
   Whether it holds next month is an open question, and only new days can answer it.
3. **Apple is the cleanest pair in the project.** Cboe builds each index from particular options and expiries
   (stock and ETF index methodology v10.1, sections 2.1 and 2.2, and the VIX methodology v6.3; both read 24 Dec 2026):

   | Free feed records | Cboe's index | Same options? | Same expiry rule as the recorder? |
   |---|---|---|---|
   | SPY, QQQ, IWM | VIX, VXN, RVX | No: options on the index (SPX, NDX, RUT), not the fund | Nearly: end-of-week expiries either side of 30 days (SPY and QQQ used a Monday one on 5 of the 41 days) |
   | GLD, USO | GVZ, OVX | Yes | No: third-Friday monthly expiries only |
   | **AAPL** | **VXAPL** | **Yes: Apple's own options** | **Yes: end-of-week expiries either side of 30 days, on all 41 days** |

   So a gap on Apple carries less that is not the free feed: no fund standing in for an index, no difference of expiry. What
   still differs is the ±30% band, the treatment of empty bids, whole days instead of minutes, one flat interest rate, and
   a snapshot at 14:40 New York against a close at 16:00. (On 11 of H3's 41 days, all before 1 Oct 2026, GitHub's own
   scheduler ran the recorder and the snapshot was taken between 13:55 and 15:56.)

## The hypotheses

- **H11a (a secondary-data analysis).** On H3's own days, Mon 14 Sep to Wed 11 Nov 2026, the mean absolute gap between
  Apple's free-feed estimate and VXAPL's close is **under 1.0 volatility point**.
- **H11b (new days).** From Mon 1 Feb to Tue 30 Mar 2027, the pooled mean absolute gap of the same five funds to their
  indices is **under 1.0 point**: H3a again, by H3a's own rule.
- **H11c (new days).** Over those same new days, Apple's mean absolute gap to VXAPL's close is **under 1.0 point**, by
  H11a's rule.

The three are reported together whatever they say. None replaces H3's reading of record.

## Specification - frozen at registration

1. **Estimate.** `modelfree.model_free_30d` exactly as H3 froze it: Cboe's variance formula on `data/surface.csv`, the ±30%
   band of 40 strikes, the pair of expiries `pick_pair` takes (the last at or under 30 days and the first after it), whole
   days, the frozen 3.910% rate. The rate stays 3.910% on the new days too.
2. **Reference.** Cboe's published close for the same date: VXAPL for Apple; VIX, VXN, RVX, GVZ and OVX for the five.
3. **Gap.** Estimate minus close, in volatility points. The tests use its absolute size.
4. **Days counted.** Every trading day of the window (`panel_health`'s calendar) with a snapshot, a finite estimate and a
   positive finite close. A day recorded after the close is dropped (28 Sep 2026 is the only one so far). Every day not
   counted is named with its reason. Nothing is filled. No day is dropped for its size, for earnings or for a dividend.
5. **Minimum.** 30 counted days for a name. With fewer, that name is "not measured", and H11b is not measured if any of the
   five is.
6. **Tests.**
   - *H11a and H11c:* H3's own per-fund test. One-sided, Newey-West standard error at lag floor(1.3√T) (8 at 41 days and at
     40), fixed-b critical values (`tools/describe.py`); the test holds when p is under 0.05 that the mean absolute gap is
     under 1.0. A mean under 1.0 that the test cannot tell from 1.0 FAILS.
   - *H11b:* H3a's rule. The pooled mean absolute gap itself, strictly under 1.0, by the frozen scorer
     (`tools/h3_scorer.py`).
   - Gaps that never move have no valid test: UNSCORED, never a pass.
7. **The check that comes first.** Before Apple's number is shown, the five funds go through the same path on H3's days and
   must give H3's recorded figures to the digit (0.708 over 205 readings on 41 days, -0.444, +0.0455). If they do not,
   nothing is shown.
8. **The run.** H11a: `python tools/h11_reader.py --apple`, once, after the OSF freeze and before Sat 30 Jan 2027, when
   H8's descriptive reading will print Apple beside the same index for other days. H11b and H11c:
   `python tools/h11_reader.py --new-days`, once, from Wed 31 Mar 2027 (New York's date) when all six closes for 30 Mar are
   out, and no later than Fri 9 Apr with what is in. The reader refuses anything earlier.
9. **The record.** The output is pasted whole into Result with the reader's sha256. It does not go through
   `tools/record_verdict.py`: H8's verdict runs through that file on 30 Jan, and nothing else is to touch it before then.
   A stated departure from the project's habit, chosen for that reason.
10. **Descriptive, printed beside and never judged:** the signed mean gap; a 95% interval, rho and n_eff for each; for H11b,
    the five averaged by day and every H3 statistic on the new days; for H11a, what H3c's line, fitted on the five funds
    alone, gives at Apple's average index level.
11. **Pinned at registration** (the reader refuses to run unless this line holds its own sha256):
    `1b7a09e4b343eed147fb2455b887b58792c548d0c93838eeae4762e7217c5238  tools/h11_reader.py`
12. **Recorder changes.** Any change to the recorder planned for Sun 31 Jan 2027 comes before the new days open and touches
    neither the ±30% rows nor how strikes and expiries are picked. A change to either after that date voids H11b and H11c.

## The exception H11a needs (PROTOCOL.md, "Secondary data")

H11a's days are already recorded, so it cannot be a prospective test. It may be registered as a *preregistered
secondary-data analysis* when all five conditions hold:

- **The effect has not been estimated on this data.** No join of Apple's estimate and VXAPL exists, on any day: not in the
  repository, not in the private one, and not in the sessions that wrote, re-read and registered this file. The reader's own
  tests use made-up numbers.
- **Every earlier look is listed.**

  | What was seen | Days | What it showed | Did it shape a choice? |
  |---|---|---|---|
  | Apple's own 30-day estimate, printed by `modelfree.py` with no index beside it | from 14 Sep 2026 | its level, day by day | No |
  | Apple's at-the-money implied volatility, in H3's table of 17 Sep | one day | 23.3% | No |
  | Apple as the control when the wide strike band was tested | 17 Sep on | widening moves its estimate by 0.02 to 0.09 points | No; it says truncation is small for Apple, so a pass is more likely |
  | H8's pilot: Apple on free quotes against OPRA's | 17 Sep to 8 Oct 2026 | +0.013 points on average | No; it says the quotes are not the problem for Apple |
  | VXAPL's public file, opened to count its dates | 24 and 25 Dec 2026 | a close exists for all 41 days; no value was printed | Yes: it showed that H3's window is complete |
  | Sealed files of Cboe's one-second values, VXAPL among them | 21 Oct to 11 Nov, and from 7 Dec 2026 | bought and sealed, never opened for this | No |
  | Apple's expiries, quote times and contract counts in the recording, to check this text | the 41 days, on 26 Dec 2026 | a Friday expiry on each side of 30 days on all 41; when each snapshot was taken | No |

- **No choice was made because a look favoured the result.** The window, estimator, limit and test are H3's, fixed in
  September and October 2026. Apple was chosen for Cboe's rules, not for its numbers.
- **Gabriel approves, with a date, both this exception and the final text,** and it is frozen on OSF with the
  secondary-data template before it runs. *Approved Fri 25 Dec 2026 ("Approve both"); the freeze comes next, before any
  reading.*
- **Every report calls H11a a secondary-data analysis,** never a prospective test. H11b and H11c are prospective.

*What could be guessed from the looks above:* nothing that settles it. They say Apple's quotes and strike coverage are
good. They do not say how far its estimate sits from Cboe's number.

## Instrument readiness

- **Finished 25 Dec 2026** (UTC). Neither the reader nor any code it calls has changed since.
- **Cold re-read, Sat 26 Dec 2026** (from 17:07 UTC; PROTOCOL.md, step 2, asks for a calendar day in between). The reader was
  read line by line against this text, with the shared code it calls: `modelfree.model_free_30d` and `pick_pair`,
  `tools/describe.py`, `tools/h3_scorer.py`, the frozen rate and the trading calendar. Computed, not recalled: windows of 43 and
  40 trading days (Presidents' Day, 15 Feb, and Good Friday, 26 Mar, fall out of the second); lag 8 at both 41 and 40 days;
  every weekday named here; the noise floor below. One name's p-value, worked out by separate code on ten made-up series,
  agrees within 0.005. The 44 cases pass. **No defect found.** The reader was not run on real data.
- **On real data, the five funds only:** this path gives H3's reading of record exactly (205 readings, 41 days, no figure
  different; 25 Dec 2026). Apple's rows and its index were not loaded.
- **Known-answer tests:** `tools/test_h11.py`, 44 cases on made-up surfaces in the recorded file's layout. Gaps set by hand
  come back exactly; the windows are 43 and 40 trading days with the holidays out; a day after the close, a missing close,
  a close that is not a number and too few strikes are each named; a mean under the limit that the test cannot tell from it
  fails; it refuses with no registration, a draft, another version's sha256, two registrations, another rate, or too early.
- **Deliberate breaks:** 22 in `tools/audit.py` (`h11-*`), each caught on its own by a named check. Full audit: 509 of 509 safeguards proven, 25 Dec 2026.
- **Report paths:** all run on made-up data. None has run on Apple.

## Noise floor

- *What the index does by itself.* Cboe's index keeps moving after the 14:40 snapshot: a mean absolute 0.630 points for
  OVX and 0.207 for GVZ over 16 days (the timing measurement). Any estimate taken at 14:40 carries that. The limit of 1.0
  is 1.6 to 4.8 times it.
- *What H3's funds did* (41 days each, mean absolute gap and its standard error): GLD 0.363 (0.054), IWM 0.461 (0.055),
  QQQ 0.504 (0.145), SPY 0.443 (0.174), USO 1.767 (0.452). The five averaged by day: 0.708 (0.157).

## Smallest detectable effect

Simulated on 25 Dec 2026 from H3's five funds (series with the same spread and persistence, 41 days, H11a's own test):
- A name as steady as GLD or IWM passes four times in five when its true mean absolute gap is 0.83 or less. One like QQQ
  needs 0.63 or less, and one like SPY 0.56. A name as erratic as USO could not pass in 41 days whatever its average.
- So H11a and H11c can miss a true pass: a FAIL with a mean under 1.0 says "not shown", not "shown to be over".
- H11b is a plain average with a standard error near 0.16. A true pooled mean 0.3 or more from the limit is called right
  about 19 times in 20 or better. Close to the limit it is a coin toss, and its interval, printed beside, will show that.

## What each result would mean

- *H11a holds:* the recipe works on a name it was never set on. *Fails:* H3's agreement leaned on the funds it was set on.
- *H11b holds:* H3's result repeats on days nobody had seen. *Fails:* the rise in H3's last weeks was the truer picture, and
  the paper says so beside H3.
- *H11c holds or fails:* the same question for Apple, on new days.

**What is expected, said in advance.** H11a: a pass, because Apple's quotes and coverage look good. H11b: open. It turns on
how wild oil is in February and March 2027, since USO carried most of H3's error. H11c: a pass, less surely than H11a.

## Not in this hypothesis

- No claim that free data beats, predicts or trades anything.
- No new estimator, band, limit or rate, and no fund added or dropped.
- NVDA and TSLA: no Cboe index was found for either.
- Nothing about why a gap exists. H8 measures the quotes; H7 and the timing measurement took the rules and the clock.

## How it counts

Three more registered tests (`TEST-INVENTORY.md`). No correction is made across the three: each is
reported with its own p or rule, and the paper's table lists them all.

## Adjustment log

- **Fri 25 Dec 2026, before any reading - his approval.** Gabriel, in chat: "Approve both", to "Do you approve the Apple test's
  text and its exception?" It covers this text and the secondary-data exception.
- **Sat 26 Dec 2026, before any reading - the cold re-read and registration.** The re-read found no defect in the code. One
  description was made exact: the approved text said the snapshot is taken at 14:40 New York. On 11 of H3's 41 days, all before
  1 Oct 2026, it was taken between 13:55 and 15:56; on the other 30, at 14:40 or 14:41. They are H3's own snapshots, so the test
  does not change. One look was added to the list (Apple's expiries, quote times and contract counts), and Databento's credit to
  the credit line. The header, the date of his approval, the re-read and this log were filled in; "not in this session" now names
  the sessions that wrote, re-read and registered the file; and "when registered" left "How it counts". No definition, window,
  limit, minimum, test, lag or date changed. Decided by Vega under Gabriel's go-ahead (his to veto).

## Result

**H11a, read once, on Sat 26 Dec 2026** (21:54 UTC, 16:54 in New York), after the OSF freeze and after the commit that added its
address. The command was item 8's, `python tools/h11_reader.py --apple`, with the pinned reader (sha256
`1b7a09e4b343eed147fb2455b887b58792c548d0c93838eeae4762e7217c5238`). H11a is a secondary-data analysis: its days were recorded
before the test was registered. The block is the reader's whole output, word for word (sha256
`3f12d43a77aeb7bbe1033b9c4a5cd2086e5fb754e00cdf64a4a8737a8180e8c8`).

```
  VXAPL: 4011 daily closes, 2011-01-07 to 2026-12-24
First, the check: the five funds through this same path give H3's reading of record (0.708 over 205 readings on 41 days, -0.444, slope +0.0455).
H11a is a secondary-data analysis: its days were recorded before the test was registered.
H11a HOLDS: Apple on H3's days: mean absolute gap 0.296 points from VXAPL's close over 41 days; one-sided p 0.0000 that it is under 1.0 (holds when p is under 0.05)
   beside it, descriptive: mean gap -0.129; 95% interval of the mean absolute gap 0.040 to 0.551 (Newey-West, lag 8, fixed-b; rho 0.48, n_eff 14.3)
   not counted: 2026-09-16 no snapshot; 2026-09-28 recorded after the close
   H3c's line, fitted on the five funds alone, gives 0.672 points at Apple's average index level (descriptive)
Index closes: Cboe Global Markets. Aggregates only.
```

**Read plainly, beside the block (Vega, 26 Dec 2026; the block's own figures and this file's, and no new reading).**
- H11a holds as it was registered: the recipe works on a name it was never set on, the meaning this file gave a pass in advance.
  Used unchanged on Apple over the same 41 days, it averaged 0.296 points from Cboe's index on Apple, under the limit of 1.0.
  The printed p of 0.0000 means that none of the test's 4,000 simulated draws was as low: p is under 0.001.
- Apple's average gap is smaller than that of any of the five funds on those days (0.363 to 1.767, "Noise floor" above), and
  under half of what H3c's line gives at Apple's index level. Both comparisons are descriptions; no test was run on either.
- A pass was expected and said in advance. The days were already recorded, and Apple is the cleanest pair in the project: Cboe
  builds its index from the same options, by the same expiry rule. One name says nothing about other shares.
- The 41 days carry about as much information as 14 independent ones (n_eff 14.3). The interval, 0.040 to 0.551, allows for that,
  and all of it is under the limit.
- Whether it lasts on days nobody had seen is H11c's question, and H11b's for the five funds. Both are read from Wed 31 Mar 2027.
- Computed a second time the same day by `docs/recheck-2026-12-26/h11a.py`, which takes its estimates from the project's second
  implementation and shares no code with the reader: 8 of 8 exact figures reproduced. The two that rest on simulated draws agree
  as well: the interval's ends within 0.002, and p 0.0001 from ten times the draws.

*(H11b and H11c: not read. Filled in after their reading.)*
