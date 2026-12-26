# What Does Free Options Data Cost? Measuring a Retail-Grade Feed Against Cboe's Volatility Indices

**Gabriel Mitton**, Pepperdine University

*Draft 4, 25 December 2026 (UTC): an AI-assisted first draft (Vega) for the author to rewrite in his own words. Every
figure in the abstract, the introduction, the results and the conclusion is held to the project's dated records by
`tools/paper_check.py`; `tools/paper_build.py` sets the page and draws the figures. [Square brackets] mark a result not
read yet, or a step still to do. The dated notes that stood inside earlier drafts are kept word for word under "Draft
history", at the end.*

## Abstract

<!-- held: h3-result, h3-companion, timing; rounded -->
Researchers without a data budget use free options quotes. To my knowledge, nobody has measured what that costs. I
recorded one free feed daily from September 2026 and compared it with the consolidated market (OPRA) and five of Cboe's
volatility indices, registering each test and its limit before running it. Over 41 days, Cboe's formula on free quotes with
a wide range of strikes averaged 0.71 points from the indices. That meets the registered limit of 1.0, though its 95%
interval reaches 1.12. At the same minute, Cboe's own rules on market quotes averaged 0.02 points from the oil index and
0.01 from gold's; on free quotes, 0.37 and 0.04. Holding both feeds to the same strikes cuts the oil difference by more than
half: missing strikes cost more than wrong prices. For both indices, comparing a mid-afternoon snapshot with the closing
value cost more than the free feed did.

## 1. Introduction

<!-- held: register; also 31 -->
Good options data is expensive. OPRA's consolidated US feed, a Bloomberg terminal and the OptionMetrics database are priced
for institutions, so students, individual investors and researchers without a data budget work from the quotes that brokers
and data sites give away. Research already rests on them. A recent working paper fits implied-volatility surfaces for 31
tickers to the same free feed studied here, and warns that its errors show agreement with the vendor's quotes, which are not
firm offers (Sun, Jin, Zhang and Varner 2026). How far a free feed sits from the market, and what that distance does to a
volatility number, has not been measured to my knowledge (appendix D).

This paper asks one question: how much precision does free, retail-grade options data lose against the authoritative
reference, and where does the loss come from: the quotes themselves, or the choices made in turning quotes into a
volatility number?

The free feed is Alpaca's indicative options data, which Alpaca describes as derived from OPRA but not OPRA's actual quotes.
The references are Cboe's published volatility indices (VIX, VXN, RVX, OVX and GVZ, and VXAPL for Apple), OPRA's best bid and
offer, bought by the minute, and quotes from a Bloomberg terminal.

<!-- answer: start -->

<!-- held: h3-result, h11a -->
**Free quotes are good enough for some volatility numbers and not for others, and the range of strikes decides more of that
than the prices do.** First, with a wide range of strikes free data lands near the index on average. Cboe's formula on free
quotes averaged 0.708 points from Cboe's five indices over 41 days, under the registered limit of 1.0. Crude oil is the
exception, at 1.767. On Apple, a name the recipe was not set on, it averaged 0.296 over the same days (H11a, a secondary-data
analysis).

<!-- held: timing -->
Second, at the same minute gold costs almost nothing and oil does not. Over 16 days, Cboe's own rules on market quotes
averaged 0.010 points from the gold index (GVZ) and 0.021 from the oil index (OVX). On free quotes they averaged 0.037 and
0.369 (Figure 1).

<!-- held: h7, h7-companion, h5ab -->
Third, most of oil's cost is missing strikes. The free and full-market rebuilds of oil differ by 0.316 points in all, and by
0.132 on the strikes both feeds carry. In the far strikes the free prices sit a median 0.33 of a bid-ask spread from
Bloomberg's (0.67 where both feeds bid), and every bid missing on the free feed was missing on Bloomberg's screen too
(44 of 44).

<!-- held: timing, h5e -->
Two cautions go with this. The index itself keeps moving after a snapshot is taken: OVX moved an average 0.630 points before
the close, more than the free feed cost. And a registered attempt to repair the oil estimate, by skipping every quote with
no bid, did not close the gap: it averaged 0.91 points from the index against a limit of 0.5 (H5e, which fails; labels like
this one are the study's registered tests, listed in Table 3).

<!-- answer: end -->

[H8, read on or after 30 January 2027, measures the quotes directly on all eight underlyings, and may change this answer.]

<!-- figure: minute -->

<!-- held: timing -->
**Figure 1. At the same minute, market quotes land on the index; free quotes land on gold's and miss oil's.** Mean absolute
distance in volatility points over 16 days, 21 October to 11 November 2026, a stretch in which OVX rose. The first two bars
of each panel compare a rebuild of the index with the index at the minute the quotes were taken. The third is how far the
index itself then moved before the close. Descriptive, registered before it was read. *Data provided by Databento (OPRA
quotes; one-second index values). Index closes: Cboe Global Markets.*

This is a measurement, not a new method. Every estimator is Cboe's or published work's, and is credited where it is used
(section 2). What is new is the comparison and the way it was run. Each hypothesis was committed to a public repository,
with its pass or fail limit, before its test was run; for the forward-looking tests that was also before their data existed,
with the exceptions section 3 states. A test that failed is reported in the same place as one that held, and section 5 opens
with a table of every registered test. The recorders, the code, the registrations and every daily snapshot are public.
Licensed data enters the public record only as aggregates.

<!-- held: register; also 5.1, 5.2, 5.3, 5.4 -->
Section 2 places the study beside the closest work. Section 3 describes the feed, the references and how each was recorded.
Section 4 explains the calculation and shows it recovering known answers. Section 5 reports where the loss comes from: the
quotes (5.1), the strikes (5.2), empty bids (5.3) and Cboe's own rules (5.4). Section 5b is a short side study of what
trading costs a retail seller of volatility. Section 6 states the limitations, and section 7 what a researcher with no
budget can trust and what to fix first.

## 2. Related work

**The reference being reproduced.** A price for future variance can be read from a full set of option prices without an
option-pricing model (Demeterfi, Derman, Kamal and Zou 1999; Britten-Jones and Neuberger 2000). Cboe's methodology turns that
result into the indices used here, with exact rules for which strikes count and what to do with a missing bid; section 5 tests
those rules one at a time. Andersen, Bondarenko and Gonzalez-Perez (2015) show how the missing-bid rule shapes the index,
which is the handling H5e tests. Andersen, Bondarenko and Gonzalez-Perez (2025) find larger interpolation error in indices
built from monthly options only, such as OVX and GVZ, the two compared most closely here.

**Why small price errors matter.** Hentschel (2003) shows that small errors in option prices become large errors in implied
volatility, worst away from the money and at short maturities: the theory for where a free feed's error should show. Duarte,
Jones and Wang (2024) show that noise in option prices biases inference about risk premia, so data quality is an economic
question, not a cosmetic one. Jiang and Tian (2005, 2007) measure what a model-free volatility loses when strikes are cut off
or widely spaced. Section 5.2 measures their mechanism on free data.

**The closest designs.** Osterrieder, Vetter and Röschli (2019) replicate VIX from Cboe's own quotes to about 0.02 index
points, with mismatched time stamps the main error left. That is the floor authoritative data reaches, and the rebuild of OVX
and GVZ from OPRA in section 5.4 reaches errors of the same size. Wallmeier (2024) shows that the 3:59 p.m. snapshot in
OptionMetrics by itself creates variation in implied volatility: a reason to rule out timing before blaming a feed, and the
reason section 5.4 measures the clock separately.

**Free against authoritative data.** For share prices the comparison exists: Clayton and Schmidt (2017) find that measures
estimated from Yahoo Finance and from Nasdaq are, with minor exceptions, the same. For options I found no study that
benchmarks a free retail feed against OPRA or against Cboe's indices. Appendix D logs what was searched, and when.

**Validation and the side study.** Section 4 checks the method against results the literature already holds: the variance risk
premium of Carr and Wu (2009), sized by Bondarenko (2014). The side study in section 5b builds on Santa-Clara and Saretto
(2009) on the spreads and margin calls that erode option writing, Muravyev and Pearson (2020) on effective against quoted
spreads, Goyal and Saretto (2009) on costs paid at entry, and Dew-Becker, Giglio, Le and Rodriguez (2017) on why one-month
variance claims are the ones priced. Bogousslavsky and Muravyev (2025) report retail execution costs against which section 5b's
spread assumptions look pessimistic.

## 3. Data

**The free feed.** The study records Alpaca's free options feed, which Alpaca documents as "a free derivative of the original
OPRA feed" whose "quotes are not actual OPRA quotes." An Alpaca staff member describes it on the company's forum as "based upon
real time OPRA data but it's randomized a bit" (12 September 2025): one person's post, not a contractual term. The
feed is therefore a documented, deliberately altered copy of the consolidated market, and this paper asks what the alteration
costs once quotes are turned into a volatility number.

Two recorders capture it, started each trading day by an outside trigger at 14:30 New York time (the at-the-money panel) and
14:40 (the strike surface). Before 1 October 2026 GitHub's own scheduler ran them, later and unevenly. They record:

- an at-the-money panel of 109 tickers, chosen for spread across sectors rather than count, with the call nearest 30 days and
  nearest the money (from 4 September 2026);
- a strike surface for eight underlyings (SPY, QQQ, IWM, GLD, USO, TSLA, NVDA and AAPL): two expiries and forty strikes within
  ±30% of the price, with bid, ask, implied volatility, greeks, volume and open interest per contract (from 14 September 2026),
  plus wider strikes for the volatile names;
- the two standard monthly expiries Cboe's gold and oil indices use, on GLD and USO (from 9 October 2026).

The feed shows only the present, so a lost day cannot be recorded again. One was lost (16 September 2026), and one was
recorded after the close (28 September) and is left out of every comparison.

**The references.** There are three, in increasing order of authority over the quotes: Cboe's published daily closes of VIX,
VXN, RVX, GVZ and OVX, and of VXAPL for Apple; Bloomberg quotes for a few days in September 2026, from a university library's terminal; and OPRA's
consolidated best bid and offer, bought from Databento at one-minute resolution for the recorder's own minute, so that the same contracts can be
compared at the same moment.

Not every fund matches its index equally well. Cboe builds each index from particular options and particular expiries, and
Table 1 sets those beside what the free feed records. Gold and oil compare like with like on the options but not on the
expiries. The three equity funds nearly match on expiries but stand in for the index options Cboe uses. Apple matches on both.

**Table 1. Which Cboe index each underlying is compared with.**

| Free feed records | Cboe's index | Same options? | Same expiries as this paper's recipe? |
|---|---|---|---|
| SPY, QQQ, IWM | VIX, VXN, RVX | No: options on the index (SPX, NDX, RUT), not on the fund | Nearly: end-of-week expiries either side of 30 days |
| GLD, USO | GVZ, OVX | Yes | No: third-Friday monthly expiries only |
| AAPL | VXAPL | Yes | Yes: end-of-week expiries either side of 30 days |

*Cboe's VIX methodology (version 6.3) and its methodology for stock and fund indices (version 10.1), read 24 December 2026
(Cboe Global Indices 2026).
The rebuilds in section 5.4 were registered on the versions then in force (9.0, with version 5.0 of the mathematics
document); no later change listed by Cboe alters how the first five are calculated.*

**Safeguards.** A recorder that runs unattended can fail silently, and twice in this project a check passed when it should not
have. The recorders therefore refuse to write after the 16:00 close. Separate workflows raise an alarm on a missed day. A
pressure test of more than 440 checks runs before any change is published, and an auditor breaks every safeguard on purpose,
one at a time, and requires its check to fail. The registered tests were computed a second time by programs written from the
registered text alone, sharing no code with the first (appendix C).

Every hypothesis was committed to the public repository, with its limit, before its test was run. For the forward-looking
tests (H3, H5, H7, H8, H11b and H11c) that was also before their data existed, with one exception. H5 was registered after one
day of far-strike data, and its OPRA part (H5f) after three of its five days had been recorded, though before any OPRA quote had
been requested. One part of it (H5d) was also read late, over a window whose last day was chosen once the data were in (section
5.3). The validation (H1) and two side studies (H2 and H6) ran on history that already existed. H11a uses days already
recorded, so it is called a secondary-data analysis throughout. Five entries were also frozen on the Open Science Framework, which
gives an independent time stamp: H5e and H7 on 10 October, during their windows, the timing measurement before its data were
opened, H8 before its window began, and H11 on 26 December, before any of it was read (appendix A).

**Licensing.** Recorded free-feed data is published with Alpaca's agreement for personal, non-commercial use. Cboe's closes
are read from its public files with its permission, granted 4 November 2026, and not republished. OPRA and Bloomberg data are
licensed: only aggregates appear here, with the credit each source asks for.

*Data provided by Databento. Source: Bloomberg Finance L.P. Index closes: Cboe Global Markets.*

## 4. Method, and a check of the method

**The calculation.** A volatility index is a price read from many options at once. For one expiry, Cboe's formula is

$$\sigma^2 = \frac{2}{T}\sum_i \frac{\Delta K_i}{K_i^2}\, e^{RT} Q(K_i) - \frac{1}{T}\left(\frac{F}{K_0}-1\right)^2$$

<!-- held: register; also 30, 100, 20 -->
where *Q(K)* is the middle of the bid and the ask for the out-of-the-money option at strike *K* (at *K₀*, the average of the put
and the call), *ΔK* is the spacing between strikes, *T* is the time to expiry in years, *R* is the interest rate, *F* is the forward price the options imply, and *K₀* is
the first strike at or below it. In words: add up the prices of the out-of-the-money options, give each a weight that shrinks
with the square of its strike, and correct for the forward price falling between two strikes. The formula is applied to two
expiries, one on each side of 30 days, and the two variances are weighted to give exactly 30 days. The index is 100 times the
square root. Every gap in this paper is in these *volatility points*: an index at 20 means that the options price a volatility
of 20% a year. A *mean absolute* distance is the average size of the gap, whichever way it points; a plain average keeps the sign.

<!-- held: register; also 30 -->
**Three choices are left to the user,** and each is a place where free data can go wrong: which strikes to include, which
expiries to use, and what to do with an option that has an ask but no bid. This paper uses two recipes. The first is this
project's own, built from what the free feed records each day: the strikes within ±30% of the price, the two recorded expiries
on either side of 30 days, and a missing bid read as zero, so that the option counts at half its ask. H3 tests it.
The second is Cboe's published recipe for its oil and gold indices: standard monthly expiries only, every listed strike, no
option without a bid, and a stop once two strikes in a row have none. H7 tests that.

<!-- held: h3-known, h1-null; also 30, 5 -->
**Checking the ruler.** A measurement of error is only as good as the instrument, so each part was first run on a case whose
answer is known. The option pricer (Black 1976) satisfies put-call parity, and recovers the volatility it was given, to the
limits of computer arithmetic. Fed prices made from a known volatility and cut off at ±30%, the formula returns that
volatility to within 0.20 points, for true volatilities from 13% to 51%. The statistical tests were run on simulated data with
no effect in it. Treating the tickers of one day as independent finds an effect that is not there 63.8% of the time instead of
5%, because most days move all of them together. The intervals in this paper are therefore computed on one number per day.
They also allow for a day that resembles the day before (Newey and West 1987), with the lag rule of Lazarus, Lewis, Stock and
Watson (2018) and the wider critical values of Kiefer and Vogelsang (2005).

<!-- held: h1-table, h1-counts -->
**A known result, recovered.** Before any claim about the new data, the same code was run on ten years of Cboe's own indices
against the funds they describe (2016 to 2026, up to 127 separate one-month periods per pair, and 74 to 110 for the four pairs
whose index stopped early). The *volatility risk premium*, implied volatility less the volatility that follows, is positive and
significant on 9 of 11 pairs. On VIX and SPY it is +3.52 points (t = 5.14). All 9 survive the correction of Benjamini and
Hochberg (1995) for testing many pairs, and 8 survive the stricter one of Benjamini and Yekutieli (2001). The method finds a
well-documented result (Carr and Wu 2009) where it should.

## 5. Results: where the loss comes from

Six comparisons are used, and they answer different questions. Table 2 says what differs between the two sides of each.
Whatever differs is what the comparison measures.

**Table 2. What each comparison isolates.**

<!-- held: register; also 5.1, 5.2, 5.3, 5.4 -->
| Comparison | What differs | What it measures | Section |
|---|---|---|---|
| A free quote and the reference quote, same option, same time | the quote | the feed | 5.1 |
| The formula on free quotes and Cboe's index, for three ranges of strikes | everything, but from one range to the next only the strikes | how much the range matters | 5.2 |
| The formula on the same quotes, with two treatments of a missing bid | the treatment | the rule for empty bids | 5.3 |
| Cboe's recipe on free quotes and on OPRA's, same minute | the quotes, and which strikes each feed carries | the feed, as a user meets it | 5.4 |
| The same, on the strikes both feeds carry | the quotes | price alone | 5.4 |
| The index at the snapshot minute and at the close | the clock | the cost of waiting | 5.4 |

Table 3 lists every registered test that has been read or has a date to be read, failures included. Two registered parts, H2c and
H5c, do not have the data their files ask for, so they have no reading and no row. The side studies' own predictions are in
appendix B. [When H8, H11b and H11c are read, one more column corrects the tests of the main question, H3, H5, H7, H8, H11b and H11c, for
being many (Holm's method).]

**Table 3. Every registered test, as recorded.** Table A1 gives the dates on which each was fixed and read.

<!-- held: register -->
<!-- results-table: start -->
| Test | What was claimed | Result, as recorded |
|---|---|---|
| H1a | The volatility risk premium is positive on Cboe's volatility indices | **Holds**: 9 of 11 pairs, p < 0.05 |
| H1b | It is larger for equity indices than for commodities and currencies | **Holds**, but mixed: commodities alone carry a larger premium than equity indices, and the currency pair a much smaller one |
| H1c | Cboe's term structure (VIX3M less VIX9D) is positive on average and negative under stress, and a smaller premium follows an inversion | **Holds**; few periods began with an inversion, so its last part is suggestive |
| H2a | In variance (Carr and Wu 2009), the premium is positive and significant on equity index pairs | **Holds** as recorded (raw variance t=2.1); not robust clustered on date: t 1.34, p 0.18 |
| H2b | In logs, the premium is less correlated with its own past than in levels | **Not supported** |
| H3a | Cboe's formula on free quotes averages under 1.0 points from Cboe's five indices | **Holds**: pooled mean absolute gap 0.708 over 205 readings on 41 days (bar under 1.0); 4 of 5 funds after Benjamini-Hochberg (USO, 1.767, over the bar) |
| H3b | The free estimate reads low, because far strikes are missing | **Holds**: mean gap -0.444 (registered negative) |
| H3c | The gap grows with the level of the index | **Holds**: slope +0.0455 per index point, one-sided p 0.0104 (wild cluster bootstrap); 3 of 5 funds after Benjamini-Hochberg |
| H4 | Hedged option gains are negative, vary by moneyness and relate to volume | **Not yet** read: strike 2 of 3 (calendar carry, dividends) |
| H5a | Far from the money, the middle of a free quote sits within half a spread of Bloomberg's | **Holds**, weakly: pooled 0.40 of a spread (corrected 17 Oct: 0.33 over 179), but 0.67 where both feeds bid |
| H5b | Where the free feed shows no bid, Bloomberg shows none either, at least four times in five | **Holds**: 36 of 36 missing bids shared (corrected 17 Oct: 44 of 44) |
| H5d | The more far options without a bid, the more the first recipe's estimate is inflated; and by under 0.05 points where there are none | **Holds**, read late (26 Dec): +0.642 points for each empty bid over 170 readings on 38 days, and none on the 75 without one; almost all of the size is USO's (+0.020 without it) |
| H5e | Skipping every empty bid brings oil's estimate within 0.5 points of OVX on average, and closer than the registered estimate on most days | **Fails** (final, 12 Nov): 0.91 against 0.5; closer than the registered estimate on 26 of 35 days |
| H5f | H5a and H5b again, against OPRA; and empty bids inflate the estimate about as much on OPRA's quotes | **Holds**: H5f-a exactly on its 0.5 bar, H5f-b 64 of 64 |
| H6a | Implied volatility predicts the next day's range better than a technical-levels rule (ATR 14) | **Fails**: ATR's error lower in 9 of 9; implied volatility overshoots the range's level 1.6-2.3x |
| H6b | Its advantage is larger in the weeks after a volatility spike | **Holds**: implied volatility's gap shrinks after spikes |
| H7a | By Cboe's own rules, free quotes and OPRA's give the same number at the same minute, for oil and for gold | **Fails**: free and full-market rebuilds differ by 0.316 (USO) and 0.034 (GLD) over 24 days each, bar 0.25 each; on the strikes both feeds carry, 0.132 and 0.061 |
| H7b | The free rebuild of the gold index lands near GVZ's close | **Holds**: GLD's free rebuild 0.172 from GVZ's close (bar 0.30) |
| H7c | The free rebuild of the oil index against OVX: no prediction was made | **Descriptive**: USO's free rebuild minus OVX averaged -0.244 over 24 days |
| timing | How much of H5e's and H7's gaps is the index moving after the snapshot | **Descriptive**, 16 days: at the snapshot minute the full-market rebuild sat 0.021 from OVX and 0.010 from GVZ (free feed 0.369 and 0.037); the indices then moved 0.630 and 0.207 before the close |
| H8 | Free and OPRA quotes give the same 30-day volatility on the same contracts at the same minute, within +/-0.10 points, fund by fund | **Not yet** read: window 7 Dec 2026 - 29 Jan 2027, read on or after 30 Jan 2027 |
| H11a | H3a's recipe and limit on Apple, a name they were not set on, over H3's days (a secondary-data analysis) | **Holds**: mean absolute gap 0.296 from VXAPL's close over 41 days (bar under 1.0), one-sided p under 0.001 |
| H11b | H3a again, on new days | **Not yet** read: window 1 Feb - 30 Mar 2027, read once from 31 Mar 2027 |
| H11c | H11a again, on the same new days | **Not yet** read: read with H11b |
<!-- results-table: end -->

*Index closes: Cboe Global Markets. Data provided by Databento (OPRA consolidated quotes; one-second index values). Source:
Bloomberg Finance L.P. (H5a, H5b). Aggregates only. "Bar" is the registered limit. A "strike" against a test is a change made after
seeing output; the third ends it (appendix A).*

### 5.1 The quotes

<!-- held: h5ab, h5f; also 30 -->
**Far from the money the free quotes pass, narrowly, and where the free feed shows no bid the market had none.** The test is on
the options that are hardest to quote: strikes more than 30% from the price, on the two most volatile underlyings (USO and
TSLA). Table 4 takes the middle of each free quote, finds the same contract on Bloomberg or OPRA, and gives the distance as a
fraction of the reference's own bid-ask spread.

**Table 4. Far options: the free feed against two references.**

<!-- held: h5ab, h5f; also 3, 5 -->
| | Bloomberg (H5a, H5b) | OPRA (H5f) |
|---|---|---|
| Days in September 2026 | 3 | 5 |
| Contracts compared | 179 | 466 |
| Median distance, in spreads (limit 0.5) | 0.33 | 0.500 |
| The same, where both feeds show a bid | 0.67 (134 contracts) | 0.667 (402 contracts) |
| No bid on the free feed, and none on the reference | 44 of 44 | 64 of 64 |

*Source: Bloomberg Finance L.P. Data provided by Databento (OPRA consolidated quotes). Aggregates only.*

<!-- held: h5ab, h5f -->
Both tests pass, and neither passes comfortably. The OPRA median sits exactly on its limit. Both medians are held down by the
options with no bid on at least one feed, where a missing bid is read as zero on both sides and there is less to disagree
about. Where both feeds show a bid, the typical distance is two-thirds of a spread. In money that is small: many of TSLA's far
options trade one tick wide, so a difference of one cent counts as a whole spread.

<!-- held: h5f-band; also 30 -->
**Closer to the price, oil's quotes sit on the market's and Tesla's half a spread away.** Inside ±30% the same comparison was registered
as a description, with no limit. Over the same five days the middles of the two feeds' quotes sat a median 0.04 to 0.12 of a spread apart
on USO, depending on the day, and 0.47 to 0.52 on TSLA, whose options are often quoted a cent or two wide. No option in that range had a
bid on one feed and none on the other.

<!-- held: daycount -->
*A note on implied volatilities.* Even where prices agree, the implied volatilities that the free feed prints run a point or two above
Bloomberg's. That is a convention and not an error: Bloomberg counts 252 trading days in a year, and the free feed 365 calendar days.
This paper computes its own volatilities from prices, on one clock.

<!-- held: h5-stale -->
**The free feed also shows quotes that nobody is making.** On the two days examined, some far contracts had no consolidated quote
in a five-minute window, yet the free feed still carried an ask for each: a median 91 minutes old on one day and 130 on the
other, and none with a bid. H5f compares only contracts that both feeds quote, so it cannot see these. Its pass
describes the quotes the two feeds share, not everything the free feed shows.

<!-- held: outage -->
**Sometimes the feed stops, and only the time stamps say so.** On 14 December 2026 the vendor reported options quotes missing or
late from about 2:12 to 2:30 pm New York. The at-the-money recorder ran moments later. Of its 109 quotes, 53 were stamped between
13:40 and 14:11, and nothing else marked them as old. On the other 75 days with stamps, at most 2 quotes were more than 15 minutes
behind the day's middle stamp. No registered test reads that file, and the rows stay as recorded.

<!-- held: h8-pilot; also 0.10 -->
[H8, read on or after 30 January 2027, turns this comparison into volatility points for all eight underlyings: the same contracts,
at the same minute, on every trading day from 7 December to 29 January, with a limit of 0.10 points for each fund. In the pilot before
registration (17 September to 8 October) the free feed read higher than OPRA on seven of the eight, by at most 0.092 points. The pilot is
not a test.]

### 5.2 The strikes

<!-- held: h3-calibration; also 10, 30 -->
**The range of strikes is the first thing to get right.** On 11 September 2026, before H3 was registered, the first
recipe was run on one day's free quotes with three ranges of strikes. The average distance from Cboe's five indices fell from
3.97 points to 0.59 as the range widened from ±10% to ±30% (Figure 2). The feed, the formula and the minute were the same.

<!-- figure: bands -->

<!-- held: h3-calibration; also 10, 20, 30, 40 -->
**Figure 2. Most of the error was missing strikes.** Mean absolute distance between the free-data estimate and Cboe's closing
index, averaged over five funds, on 11 September 2026: 3.97 points with 20 strikes within ±10% of the price, 1.31 with 30 within
±20%, and 0.59 with 40 within ±30%. One day, used to design the test, not to pass it. *Index closes: Cboe Global Markets.
Aggregates only.*

<!-- held: h3-prior, h3-known; also 30 -->
The reason is known. The far strikes carry the price of a large move, and an estimate that leaves them out reads low. Jiang and
Tian (2005, 2007) show that this error grows with volatility, and that it can be ignored once the strikes reach three standard
deviations from the price. By that rule, a fixed ±30% is wide enough only for volatility up to about 35 points; oil sits near 50.
With a constant volatility the cost would still be small, at most 0.20 points. Real option prices are not like that: USO's far
strikes trade at higher volatility than its near ones, and on 17 September 2026 the part of USO's variance lying beyond ±30% was
worth between 1.37 and 3.24 points, depending on what is assumed past the last strike.

<!-- held: h3-result; also 30 -->
**The registered test holds (H3).** Over 41 trading days, 14 September to 11 November 2026, the first recipe with ±30% of strikes
sat a mean absolute 0.708 points from the five indices, over 205 readings. The registered limit was 1.0. The estimate read low, by
0.444 points on average, which is the direction missing strikes predict. The gap also grew with the index, by 0.0455 points for each
point of index (one-sided p = 0.0104), though fund by fund this shows on three of the five. Figure 3 gives each fund. Four pass on
their own; oil does not.

<!-- held: h3-result, h3-companion; also 95 -->
**How sure is that?** Less sure than 205 readings suggest. One day's gap resembles the next, so 41 days carry the information of
about 6.5 independent ones. Allowing for that, the 95% interval for the average runs from 0.299 to 1.117 and includes the limit.
The average was also rising. It stood at 0.40 after 80 readings, 0.598 after 165 and 0.708 after 205, and the last 40 readings by
themselves averaged about 1.16. H3 holds by the rule fixed in advance. Whether new days would hold is an open question.

<!-- figure: funds -->

<!-- held: h3-result, h3-companion; also 95 -->
**Figure 3. Four funds sit about half a point from their index; oil does not.** Mean absolute distance over 41 days for each fund
(GLD 0.363, SPY 0.443, IWM 0.461, QQQ 0.504, USO 1.767), and for all five together (0.708) with its 95% interval, 0.299 to 1.117.
The dashed line is the registered limit. *Index closes: Cboe Global Markets. Aggregates only.*

<!-- held: h3-result, h1-table -->
**Does it matter?** For scale, the average shortfall of 0.444 points is about an eighth of the premium section 4 measures on VIX and
SPY over ten years (3.52 points). The two come from different samples, so this compares sizes and does not correct one with the
other. Someone measuring that premium with free quotes and a fixed range of strikes would understate it by an amount worth knowing.

<!-- held: h11a, register; also 30, 95 -->
**Does it work on a name it was not set on (H11a)?** The ±30% range was chosen on the same five funds that H3 then tested, so a pass
could have been a fit. Apple played no part in that choice, and it is the cleanest pair available: Cboe builds its index on Apple
(VXAPL) from the same options, and the same end-of-week expiries, that the free feed records. With nothing changed, the estimate for
Apple averaged 0.296 points from that index over H3's 41 days, against the same limit of 1.0 (one-sided p under 0.001; 95% interval
0.040 to 0.551). Each of the five funds sat further from its index. Three things limit what this shows. It is a secondary-data
analysis: the test was registered on 26 December 2026, after the days had been recorded, though before the two had been compared. A
pass was expected, and the registration says so. And it is one name on the same days as H3, so it does not answer the question about
new days. H11b and H11c will, from 31 March 2027.

### 5.3 Empty bids

<!-- held: h5f -->
**Adding far strikes helps only if empty bids are handled well.** Many far options have an ask and no bid. The first recipe reads the
missing bid as zero and counts the option at half its ask, so it puts a price on something nobody was offering to buy. Over five days
that habit alone added a median 12.43 points to USO's estimate on the free feed, and 12.48 on OPRA's quotes for the same contracts
(H5f). The two feeds agree, so the fault is in the rule and not in the free data.

<!-- held: h3-wide; also 30, 60 -->
The first wide reading, over three days, shows the same thing from the other side. When USO's strikes were extended from ±30% to ±60%,
its estimate rose by 9.41 points with empty bids at half their ask, against the 1.4 to 3.2 that the shape of its option prices predicted. Under Cboe's
rule for empty bids it rose by 1.00. TSLA, whose far options all had bids, rose by 1.65 either way, and AAPL, the control, by 0.05.

<!-- held: h5d -->
**The more empty bids, the more the habit adds, and almost all of it is oil's (H5d).** Over 170 readings on 38 days and seven names,
it added 0.642 points for each far option without a bid. On the 75 readings with no empty far bid it added nothing, which could
hardly have come out otherwise, because both rules then use the same far options. USO averaged 12.8 empty far bids a day, and the
habit added 8.02 points to it. Leave USO out and each empty bid goes with 0.020 points. So the number of empty bids says where to
look for the damage, not how large it will be. This test was read late. Its last day, 11 November, was chosen on 25 December, after
the data were recorded.

<!-- held: h5e, h5e-companion, timing; also 95 -->
**The simple repair failed (H5e).** The obvious fix is to skip every option without a bid. The estimator is not new (Andersen,
Bondarenko and Gonzalez-Perez 2015). It drew attention here because on three September days it landed within a quarter of a point of
OVX. It was then registered, with a limit of 0.5 points, and judged only on days that had not happened yet. Over the next 35 days it
averaged 0.91 points from OVX, with a 95% interval of 0.385 to 1.425. It was closer than the first recipe on 26 of the 35 days, but it
did not close the gap. Nor was the clock to blame: over the 16 days with index values by the second, it sat 1.117 points from OVX at the
very minute of the snapshot. *Index closes: Cboe Global Markets. Data provided by Databento.*

That is the clearest case in this paper for writing a test down before running it. Three days made the repair look finished, and
thirty-five showed that it was not.

### 5.4 Cboe's own rules, and the clock

<!-- held: h7, h7-companion; also 95 -->
**With Cboe's recipe, gold comes out right and oil does not (H7).** From 9 October the recorder also kept the standard monthly expiries
that Cboe's gold and oil indices use, so that Cboe's published rules could be run on both feeds at the same minute. Over 24 days the
two rebuilds of the gold index differed by a mean absolute 0.034 points and the two of the oil index by 0.316. The limit was 0.25 for
each, so H7a, which needed both, fails. Oil's 95% interval, 0.150 to 0.482, includes the limit. Set against the closing index, the free
rebuild for gold sat 0.172 points away, inside its limit of 0.30 (H7b holds).

<!-- held: h7-companion; also 60 -->
**Most of oil's difference is strikes the free recording does not have.** The free file stops at ±60% of the price. On all 24 days, and
for both funds, Cboe's walk outward from the money was still finding bids at that edge. When OPRA is cut to the strikes the free file
holds, oil's difference falls from 0.316 to 0.132. Gold's rises, from 0.034 to 0.061: there, missing strikes and small price differences
had been partly cancelling.

<!-- held: timing -->
**At the snapshot minute, market quotes give Cboe's number.** Index values are also sold by the second. For 16 of those days the
rebuilds could be compared with the index at the same moment instead of at the close (Figure 1). On OPRA's quotes Cboe's rules came
within a mean absolute 0.021 points of OVX and 0.010 of GVZ. On the free quotes they came within 0.369 and 0.037. The free oil estimate
also read low by the same 0.369 on average, so its error is a lean in one direction and not noise. The index itself then moved 0.630
(OVX) and 0.207 (GVZ) points before the close. Anyone who sets a mid-afternoon calculation against a closing index pays that cost first,
whatever the data.

<!-- held: decomposition, h7-companion; also 10, 30, 60 -->
**Changing the data moved the answer least.** Figure 4 walks from the first recipe on free quotes to Cboe's closing index, one change at
a time, over 10 days. Replacing the free quotes with OPRA's, on the same contracts, moved oil by 0.02 points and gold by 0.01. (This is not the 0.132 above, which
ran Cboe's rules on later days and on strikes out to ±60%; this step uses the first recipe's ±30%.) Adding the missing strikes moved them by 0.93 and 0.28. Cboe's rule for quotes and its monthly expiries moved oil by 0.48 and 0.28 the other way.
Large steps of opposite sign can leave an estimate near the index for the wrong reasons, so a close match alone proves little.

<!-- figure: steps -->

<!-- held: decomposition; also 10 -->
**Figure 4. The data step is the smallest; the choices are large and partly cancel.** Mean change in volatility points at each step, from
the free-data estimate to Cboe's own recipe on market quotes. Oil: +0.02, −0.48, +0.93, −0.28. Gold: −0.01, −0.03, +0.28, +0.17. The last
bar is what is left, the finished rebuild less Cboe's closing index: +0.05 and +0.02. Exploratory: 10 days (23 September to 7 October 2026) already seen when it was computed, with the steps taken in one
order only. *Data provided by Databento (OPRA consolidated quotes). Index closes: Cboe Global Markets. Aggregates only.*

## 5b. A side study: what trading costs a seller of volatility

The results above are in volatility points. A reader may fairly ask what the trade behind them costs in dollars. A separate,
exploratory study priced one: selling a one-month at-the-money straddle on SPY, QQQ, IWM, GLD and USO after each monthly expiry from
January 2016 to August 2026, on OPRA quotes, with its rules and five predictions committed before any data was bought. It measures
trading costs, not the cost of free data. Appendix B gives the design and all the results.

<!-- held: lab; also 5 -->
*Costs are small on liquid funds, and the danger is one bad month.* A retail seller writing options worth 5% of the account keeps 95, 94
and 90 cents of each paper dollar on SPY, QQQ and IWM, and 58 on USO. On GLD the trade lost money before any cost. The prediction that
costs would take more than half was wrong. What decides the outcome is a crash: the trade entered in late February 2020 lost 26.3% of the
account on SPY and 34.8% on IWM.

<!-- held: lab -->
Two of its lessons bear on the main question. The full set of strikes that a model-free estimate uses costs 2.1 to 3.3 times as much to
trade as the at-the-money options alone, so both cost and precision are decided in the far strikes. And a data filter can flatter a
result: putting back the GLD months that the quality checks had removed turns an average loss of $0.038 per dollar of premium into
$0.093.

*Data provided by Databento (OPRA consolidated NBBO). Index levels: Cboe Global Markets. Aggregates only. Nothing here is investment
advice.*

## 6. Limitations

**Scope.** One free feed, about two months of registered readings, and eight underlyings on the strike surface. Another feed, a calmer
or rougher market, or other underlyings could read differently. This study measures this feed, in this period.

<!-- held: h3-companion; also 95 -->
**H3's margin is thin.** The registered rule compares an average with a limit, and the average is under it. The 95% interval around that
average, 0.299 to 1.117, is not, and the gap was growing as the window closed. The interval was added after registration.

<!-- held: lab, timing, register; also 80 -->
**The clock.** The surface is recorded about 80 minutes before the close, so every comparison with a closing value includes what the
market did next. That is measured, not assumed. On 25 days per fund drawn from stressed months of the ten-year side study, the
estimate moved a median 0.53 points between 14:30 and 15:55 (0.14 on GLD), which is large beside H7's limits of 0.25 and 0.30. The
snapshot's time of day also changed during H5e's window, when the outside trigger replaced GitHub's scheduler on 1 October 2026. The 16
days with index values by the second are not a random sample: they are the last of the window, when OVX rose.

**The decomposition.** Figure 4 depends on the order of its steps, and only one order was computed: data, quote rules, strikes, expiries.
Another order would give other sizes. It is exploratory and in-sample, and section 7 does not lean on it alone.

**Like for like.** VIX, VXN and RVX are built from index options and the free feed records options on the funds, so H3's gaps on those
three pairs include any difference between the two. Of H3's five funds only GLD and USO share their options with their index (Table 1); Apple, in H11a, shares both its options and its expiries. The first recipe also
uses end-of-week expiries, a fixed range of strikes and time in whole days. A gap to Cboe's index therefore mixes method with data. Only
the comparisons on the same contracts at the same minute isolate the data (section 5.1, the matched reading in section 5.4, and H8).

<!-- held: h3-result, h3-calibration -->
**The limits.** H3's limit of 1.0 points was a round number, set the day after the calibration of Figure 2 had read 0.59. H5e's was half of
it, and H7b's was twice a gap measured earlier. Each was fixed before its test was run, but none was set by first measuring the noise, and
H5e's sat close to it. A reader who would have chosen another limit can use the intervals.

<!-- held: h4-overlap, register; also 5 -->
**Statistics.** Daily gaps persist, so there are fewer independent observations than days, and the effective number is given beside each
interval in the record. The intervals beside each verdict were added after registration and describe; each verdict is read only
against its registered limit. H3c's pooled test allows for persistence within a fund but not for a day that moves all five gaps together,
so it should be read beside the count of three funds in five. One test, H4, has not been read, and it has a known fault: with holding
periods that overlap, its test by date finds an effect that is not there 37.4% to 50.3% of the time instead of 5%.

**The reference moves too.** Cboe changed its methodology inside the ten-year sample of section 4, so that section validates the recovery
of a known result, not a fixed index.

**Method.** Options on the funds can be exercised early, and they are priced here with formulas for options that cannot. The free feed's
spreads are wider than the market's on liquid funds, so every trading cost in this paper comes from OPRA.

[Any limitation that H8 or H11 exposes is added here, beside the result it qualifies.]

## 7. Conclusion: what to trust, and what to fix first

Free options data does cost precision, but mostly not where one would look for it first. On the same contracts the free quotes give nearly
the market's number. Which strikes are recorded, what is done with an empty bid, and when the comparison is made all matter more.

<!-- held: decomposition, h3-result, h11a, timing; also 30 -->
**What a researcher with no budget can trust.** The quotes inside ±30% of the price: on the same contracts, changing to OPRA's moved the
estimate by 0.04 points for oil and 0.02 for gold, as a mean absolute change [H8 tests this on all eight underlyings]. A 30-day volatility
for SPY, QQQ, IWM or GLD built from strikes that wide, to about half a point on average (0.363 to 0.504 points over 41 days), and for
Apple 0.296, in a secondary-data analysis of the same days. And Cboe's
recipe applied to gold, which at the same minute came within 0.037 points of the index.

<!-- held: h3-result, timing -->
**What not to trust.** The same calculation on something as volatile as oil, which sat 1.767 points from its index with a fixed range of
strikes, and still 0.369 at the same minute with Cboe's rules. Any far option with no bid. And a match between an estimate and an index that
has been seen on a few days only.

**What to fix first, in the order the problems appear.**

<!-- held: h3-calibration, h3-prior; also 1, 10, 30 -->
1. *Widen the strikes.* Going from ±10% to ±30% cut the average error from 3.97 points to 0.59 on the day it was measured. For volatile
   names go wider still, to three standard deviations of a month's move.

<!-- held: h5f; also 2 -->
2. *Treat an empty bid as Cboe does.* Counting such options at half their ask added a median 12.43 points to oil.

<!-- held: timing; also 3 -->
3. *Compare at the same minute.* Between the snapshot and the close the indices moved 0.630 points (oil) and 0.207 (gold), more than the
   free feed cost.

<!-- held: outage; also 4 -->
4. *Read the time stamps.* On 14 December 2026, 53 of 109 quotes were old, and nothing but the stamp said so.

<!-- held: h7-companion; also 5 -->
5. *Only then worry about the prices.* With Cboe's rules, on the strikes both feeds carry, the two feeds' estimates differed by 0.132 points
   for oil and 0.061 for gold.

<!-- held: opra-cost; rounded -->
For the last step there is a cheap answer. Consolidated quotes can be bought for a single minute. Priced on this project's own requests, one
minute a day for USO, GLD and TSLA together cost about $0.05 a day. Free data can carry the daily record, and paid data can check the minute
that matters.

The wider lesson is about method. Two results in this study would have been easy to report as good news: a repair that closed oil's gap on
three days, and an estimate that landed on the index because its errors cancelled. The first failed once it was registered and tested on new
days, and the second came apart once its steps were separated. Neither would have been caught by looking at how well the numbers matched.

[H8 is read on or after 30 January 2027. If it changes any sentence in this section, the sentence changes and the old one is kept in the
draft history.]

## Acknowledgements

I thank Marc Vinyard for mentoring this project and for library data access. Code, charts and draft wording produced with AI assistants
(Claude Code; a second AI model reviewed); the research question, decisions and interpretation are the author's.

## References

Andersen, T. G., Bondarenko, O., and Gonzalez-Perez, M. T. (2015). Exploring return dynamics via corridor implied volatility.
*Review of Financial Studies* 28(10), 2902–2945. https://doi.org/10.1093/rfs/hhv033

Andersen, T. G., Bondarenko, O., and Gonzalez-Perez, M. T. (2025). VIX maturity interpolation. *Review of Derivatives Research*
28(1). https://doi.org/10.1007/s11147-025-09210-x

Bakshi, G., and Kapadia, N. (2003). Delta-hedged gains and the negative market volatility risk premium. *Review of Financial
Studies* 16(2), 527–566. https://doi.org/10.1093/rfs/hhg002

Benjamini, Y., and Hochberg, Y. (1995). Controlling the false discovery rate: a practical and powerful approach to multiple
testing. *Journal of the Royal Statistical Society, Series B* 57(1), 289–300. https://doi.org/10.1111/j.2517-6161.1995.tb02031.x

Benjamini, Y., and Yekutieli, D. (2001). The control of the false discovery rate in multiple testing under dependency. *Annals of
Statistics* 29(4), 1165–1188. https://doi.org/10.1214/aos/1013699998

Black, F. (1976). The pricing of commodity contracts. *Journal of Financial Economics* 3(1–2), 167–179.
https://doi.org/10.1016/0304-405X(76)90024-6

Bogousslavsky, V., and Muravyev, D. (2025). An anatomy of retail option trading. Working paper, SSRN 4682388, version of
9 February 2025.

Bondarenko, O. (2014). Variance trading and market price of variance risk. *Journal of Econometrics* 180(1), 81–97.
https://doi.org/10.1016/j.jeconom.2014.02.001

Britten-Jones, M., and Neuberger, A. (2000). Option prices, implied price processes, and stochastic volatility. *Journal of
Finance* 55(2), 839–866. https://doi.org/10.1111/0022-1082.00228

Carr, P., and Wu, L. (2009). Variance risk premiums. *Review of Financial Studies* 22(3), 1311–1341.
https://doi.org/10.1093/rfs/hhn038

Cboe Global Indices (2026). *Cboe Volatility Index Methodology*, version 6.3; *Cboe Selected Broad-Based Index, Equity and ETF
Volatility Indices Methodology*, version 10.1; *Cboe Volatility Index Mathematics Methodology*, version 5.2 (21 December 2026).

Clayton, R., and Schmidt, B. (2017). Are capital market parameters estimated from Yahoo Finance and Nasdaq data the same?
*Banking and Finance Review* 9(1), 27–46.

Demeterfi, K., Derman, E., Kamal, M., and Zou, J. (1999). A guide to volatility and variance swaps. *Journal of Derivatives*
6(4), 9–32. https://doi.org/10.3905/jod.1999.319129

Dew-Becker, I., Giglio, S., Le, A., and Rodriguez, M. (2017). The price of variance risk. *Journal of Financial Economics* 123(2),
225–250. https://doi.org/10.1016/j.jfineco.2016.04.003

Duarte, J., Jones, C. S., and Wang, J. L. (2024). Very noisy option prices and inference regarding the volatility risk premium.
*Journal of Finance* 79(5), 3581–3621. https://doi.org/10.1111/jofi.13365

Goyal, A., and Saretto, A. (2009). Cross-section of option returns and volatility. *Journal of Financial Economics* 94(2),
310–326. https://doi.org/10.1016/j.jfineco.2009.01.001

Hentschel, L. (2003). Errors in implied volatility estimation. *Journal of Financial and Quantitative Analysis* 38(4), 779–810.
https://doi.org/10.2307/4126743

Jiang, G. J., and Tian, Y. S. (2005). The model-free implied volatility and its information content. *Review of Financial Studies*
18(4), 1305–1342. https://doi.org/10.1093/rfs/hhi027

Jiang, G. J., and Tian, Y. S. (2007). Extracting model-free volatility from option prices: an examination of the VIX index.
*Journal of Derivatives* 14(3), 35–60. https://doi.org/10.3905/jod.2007.681813

Kiefer, N. M., and Vogelsang, T. J. (2005). A new asymptotic theory for heteroskedasticity-autocorrelation robust tests.
*Econometric Theory* 21(6), 1130–1164. https://doi.org/10.1017/S0266466605050565

Lazarus, E., Lewis, D. J., Stock, J. H., and Watson, M. W. (2018). HAR inference: recommendations for practice. *Journal of
Business and Economic Statistics* 36(4), 541–559. https://doi.org/10.1080/07350015.2018.1506926

Muravyev, D., and Pearson, N. D. (2020). Options trading costs are lower than you think. *Review of Financial Studies* 33(11),
4973–5014. https://doi.org/10.1093/rfs/hhaa010

Newey, W. K., and West, K. D. (1987). A simple, positive semi-definite, heteroskedasticity and autocorrelation consistent
covariance matrix. *Econometrica* 55(3), 703–708. https://doi.org/10.2307/1913610

Osterrieder, J., Vetter, L., and Röschli, K. (2019). The VIX volatility index: a very thorough look at it. SSRN 3311727.

Santa-Clara, P., and Saretto, A. (2009). Option strategies: good deals and margin calls. *Journal of Financial Markets* 12(3),
391–417. https://doi.org/10.1016/j.finmar.2009.01.002

Sun, J., Jin, Z., Zhang, J., and Varner, J. D. (2026). Simulating American option prices with dynamic implied volatility.
arXiv 2605.13998, version 2.

Wallmeier, M. (2024). Quality issues of implied volatilities of index and stock options in the OptionMetrics IvyDB database.
*Journal of Futures Markets* 44(5), 854–875.

## Appendix A. The registration record

Every hypothesis is a dated file in the public repository's `hypotheses` folder. It holds the claim, the limit, the data window and
the minimum sample, a log of every later change, and the result. A limit has never been moved after its data were seen. The project's
protocol abandons a hypothesis after three changes made after seeing output; H4 has used two.

**Table A1. When each hypothesis was fixed, and when it was read.** Dates are in 2026 unless another year is shown.

| Hypothesis | Registered | Data it is judged on | Read | Frozen on OSF |
|---|---|---|---|---|
| H1 Premium on Cboe's indices | 6 Sep | existing history, 2016 on | 7 Sep | No |
| H2 Variance form of H1 | 9 Sep | the same history | 9 Sep | No |
| H3 Free data against five indices | 12 Sep | 14 Sep to 11 Nov | 13 Nov | No |
| H4 Delta-hedged gains | 13 Sep | from 14 Sep | not read | No |
| H5a, H5b Far quotes, Bloomberg | 19 Sep, after one day of far strikes | 18, 22 and 23 Sep | 23 Sep, corrected 17 Oct | No |
| H5d More empty bids, more inflation | 19 Sep, after one day of far strikes | 18 Sep to 11 Nov, the end named on 25 Dec | 26 Dec, late | No |
| H5e Skipping empty bids | 23 Sep | 23 Sep to 11 Nov | 8 Oct at its minimum, 12 Nov final | 10 Oct, z5gfu |
| H5f Far quotes, OPRA | 23 Sep, before any OPRA request | 18 and 21–24 Sep | 25 Sep | No |
| H6 Implied volatility and ranges | 8 Oct | existing history | 9 Oct | No |
| H7 Cboe's rules on both feeds | 8 Oct | 9 Oct to 11 Nov | 13 Nov | 10 Oct, z5gfu |
| Timing (a description, no limit) | 6 Nov | 21 Oct to 11 Nov | 13 Nov | 6 Nov, 4mcgf |
| H8 Free against OPRA, eight funds | 4 Dec | 7 Dec to 29 Jan 2027 | on or after 30 Jan 2027 | 5 Dec, nzshu |
| H11a Apple, H3's recipe (secondary data) | 26 Dec, on days already recorded | 14 Sep to 11 Nov | 26 Dec, after its OSF copy | 26 Dec, j7u85 |
| H11b, H11c The five funds and Apple, new days | 26 Dec | 1 Feb to 30 Mar 2027 | from 31 Mar 2027 | 26 Dec, j7u85 |

*OSF registrations are at osf.io, followed by the five characters shown. Dates are UTC. H4 (Bakshi and Kapadia 2003) was registered
before the strike surface had any rows. H5e's first reading, at its ten-day minimum, came two days before its OSF copy. H2c and H5c
have not been read (section 5).*

## Appendix B. Side studies

### B1. What trading costs a retail volatility seller

This study prices the trade most associated with selling volatility: a short one-month at-the-money straddle on SPY, QQQ, IWM, GLD and
USO, entered after each monthly expiry and held to the next, every month from January 2016 to August 2026. It uses OPRA quotes, so it
measures spreads, margin and forced exits and, in its last finding, how far the free feed misjudges them. It does not turn the main
results' volatility points into dollars. Its rules, cost cases and five predictions were committed before any data was bought. It is
exploratory and changes no registered result.

<!-- held: lab; also 0.1 ; rounded -->
**Design.** Entry prices are OPRA quotes at 14:30 New York time (8,073 files, each checked for completeness, sensible spreads and
put-call parity). Settlement uses the funds' raw closing prices, which an independent check matched to OPRA's implied forward within a
median 0.1%. Costs follow Muravyev and Pearson (2020): the investor pays a fraction of the quoted half-spread. The headline case is 80%,
which recent retail evidence suggests is conservative (Bogousslavsky and Muravyev 2025). Costs are charged at entry only, because
positions are held to expiry, as in Goyal and Saretto (2009). Margin follows Santa-Clara and Saretto (2009): Cboe's customer rule (15% of
the underlying for the index funds, 20% for GLD and USO), daily marking, and forced liquidation when cash cannot meet a call. Each
friction's share of the loss is its Shapley value, the average over all 24 orders in which the frictions can be added.

<!-- held: lab; also 5 -->
**Costs barely matter on liquid funds.** With a premium worth 5% of capital written each month, a retail seller keeps 95.4, 94.3 and 90.0
cents of each paper dollar on SPY, QQQ and IWM, and 58.4 on USO. GLD lost money before any cost. The prediction that retail would keep
less than half on most funds failed.

<!-- held: lab; rounded -->
**Size changes the answer.** At 20% of capital, forced liquidation becomes the largest leak, and SPY falls from 1.28% to 0.97% a month. On
IWM, though, being forced out cut losses that would have grown.

<!-- held: lab -->
**Retail margin is heavy on calm funds.** For single-stock straddles, Goyal and Saretto (2009) report exchange-style margin of $1.21 beyond
the premium for each dollar written, plus $0.21 for later calls. Cboe's customer rule asks an initial $2.58 (USO) to $5.79 (GLD), because a
flat share of the underlying is large beside a calm fund's premium. This is an approximation: the premium is estimated from each fund's
volatility index.

<!-- held: lab -->
**The risk is one month.** The trade entered on 24 February 2020 cost 26.3% of capital on SPY and 34.8% on IWM at the modest size. In 10,000
simulated ten-year paths, the chance of losing half the account runs from 1.9% (QQQ) to 34.8% (GLD), given the crashes in the sample.

<!-- held: lab -->
**No fear level at which costs eat the premium, in this sample.** The registered reading is "no reliable break-even", which cannot rule one
out beyond the sample. Spreads do widen in stress: SPY's cost goes from 0.024 to 0.054 volatility points between its calmest and its most
stressed fifth of weeks. That stays small beside monthly swings of several points. As a fraction of the premium, the cost rises with the
index only on GLD, so the fourth prediction failed (1 of 5).

<!-- held: lab -->
**Free data misjudges the cost.** Pricing costs from the free feed's wider quotes overstates the spread leak by 0.9 to 2.7 cents per dollar
on SPY, QQQ, IWM and USO.

<!-- held: lab -->
**Two lessons for the main question.** The full set of strikes that a model-free estimate uses costs 2.1 to 3.3 times what the at-the-money
options cost to trade, with the set held fixed. And filters can flatter: with its excluded but tradeable months put back, GLD's straddle
goes from −0.038 to −0.093 per dollar of premium, and its chance of losing half the account from 34.8% to 62.6%. Results are therefore
reported both ways, except the break-even analysis, which was run on the registered months only.

*Data provided by Databento (OPRA consolidated NBBO). Cboe index levels: Cboe Global Markets. Aggregates only. Nothing here is investment
advice.*

### B2. Other registered tests

<!-- held: register, h1-counts -->
**The premium in variance form (H2).** H2a, that the premium is also positive in raw variance, holds as recorded (t = 2.1), but it is not
robust: clustered on date, t is 1.34 and p is 0.18. H2b, that in logarithms each reading depends less on the one before, is not supported.

<!-- held: register -->
**Implied volatility and the next day's range (H6).** Implied volatility was expected to forecast the next day's trading range better than
a simple rule from recent ranges. It did not: the rule's error was lower in 9 of 9 pairs, because implied volatility overshoots the range's
level by 1.6 to 2.3 times (H6a fails). The gap does shrink after spikes (H6b holds).

<!-- held: timesfm, register; also 5, 55 -->
**A pretrained forecasting model (TimesFM).** An off-the-shelf model was asked to forecast the average VIX over the next month and judged
against a standard benchmark. It needed to cut the error by at least 5% and win on at least 55% of the 225 start dates. Its error was 3.9%
larger, and it won on 52.9%. It fails.

<!-- held: h4-overlap; also 5 -->
**Delta-hedged gains across strikes (H4).** Not read. A review on 23 December 2026 found that its test by date does not keep its 5% error
rate once holding periods overlap (section 6). How to read it is still to be decided, in a new registered reading if at all.

## Appendix C. Reproducing the paper

<!-- held: reproduction, h7-companion -->
**A second computation.** Each registered result was computed again by programs that share no code with the first, written from the registered
text. For H3, H5e and H7, 1302 of 1302 values agree. H5f's figures are identical, and so are all 21 of H5d's and all 8 of H11a's that do not rest on simulated draws. A second reader for the Bloomberg files found a fault in the
first (an omitted cell dropped a contract): the corrected H5a and H5b figures are the ones in Table 4, and both verdicts stood. H1, H2 and H6
were rebuilt on a second source of share prices, with every conclusion reproduced. The side study was rebuilt from the raw quotes, and 627 of
its 628 trades are identical; the last is an exact tie between two strikes. The timing measurement has not been computed twice: its estimates
are the ones checked for H5e and H7, and the index values by the second were read once.

**To run it.** The code is in the public repository (github.com/gabrielmitton-cloud/volrec), in Python with one dependency. After
`tools/seed_frozen_rate.py` fixes the interest rate, `modelfree.py --wide` prints the readings behind H3 and H5e from the public snapshots,
`tools/h5d_reader.py --read` prints H5d's, and `tools/h11_reader.py --apple` prints H11a's.
H7, H5f and the timing measurement need the licensed quotes, which anyone can buy. `tools/paper_check.py` checks this paper's figures against
the records.

**Data availability, by source.** *Following the Social Science Data Editors' template. Each line is to be checked again against the
provider's terms before submission.*

- *Free feed (Alpaca Markets).* The daily snapshots are in the public repository (`data/`), with Alpaca's written agreement (10 October 2026)
  for personal, non-commercial use. Anyone may record the same feed with a free account; the recorders are in the repository.
- *Cboe index closes.* Read when the programs run, from Cboe's public files, and not redistributed. Cboe granted permission on 4 November 2026
  (non-commercial research, aggregate results only, credited). FRED republishes the same series with Cboe's permission (VIXCLS, VXNCLS,
  RVXCLS, GVZCLS and OVXCLS).
- *Consolidated OPRA quotes and one-second index values (Databento).* Licensed and not redistributed. Replicators can buy the same files
  (`OPRA.PILLAR`, `cbbo-1m`; `DBIX.CORE`); the repository records every request and its cost. Credit: "Data provided by Databento".
- *Bloomberg (Pepperdine University's terminal).* Licensed and not redistributed. Derived figures only. Credit: "Source: Bloomberg
  Finance L.P."
- *FRED (Federal Reserve Bank of St. Louis).* The one-month Treasury rate (DGS1MO), stored. FRED's notice is in the repository.
- *Code.* MIT licence, for the code and documentation only and not for third-party data. A fresh copy reproduces the registered readings byte
  for byte (checked 10 October and 3 December 2026 for H3, H5e and H4; H7 needs the licensed files).

No human subjects; IRB review not required.

## Appendix D. What was searched before saying "to my knowledge"

The claim is that no study measures a free or retail options feed against OPRA or against Cboe's published indices. A search can support such
a claim and cannot prove it.

**First search, 9 October 2026.** Two AI-assisted literature reports, whose sources were then checked one by one against the publishers' own
pages. They found the closest papers cited in section 2 and no study of this question.

**Second search, 25 December 2026 (UTC).** A web search engine (Firecrawl), its index of research papers, OpenAlex and arXiv. OpenAlex and
arXiv answered only part of the queries, so those two are covered in part. The queries that bear on the claim were:

- accuracy of free or delayed retail options quotes compared with OPRA consolidated NBBO implied volatility study
- Yahoo Finance option chain data quality versus OptionMetrics or Cboe, replicate VIX with free option data
- "indicative" options feed vs OPRA feed difference measured bid ask error implied volatility benchmark
- paper "Alpaca" indicative options feed used as data source implied volatility surface arXiv SSRN thesis
- replicate Cboe VIX index from free Yahoo Finance or broker API option chain error compared with published index paper thesis
- accuracy of free or retail option quote data against consolidated exchange quotes and its effect on implied volatility (paper index)
- data vendor differences in option prices and model-free implied volatility index replication error (paper index)
- option data vendor differences implied volatility research results OptionMetrics versus other data sources
- replicate VIX from option quotes data quality free or delayed data model-free implied volatility truncation discretization error

**What came back.** One paper that uses this very feed and does not measure it (Sun and others 2026), one on the quality of the standard
paid database (Wallmeier 2024), one comparing free and exchange data for share prices (Clayton and Schmidt 2017), and vendors' and bloggers'
comparisons without published measurements. [Repeat before submission.]


## Draft history

*Kept for the author and the record; not part of the paper, and left out of the typeset copy.*

**Draft 4, 25 December 2026** (Vega, on Gabriel's "do whatever u think is best i trust u, i want this paper to be soo good"). New: the abstract, sections 5.1 to 5.4 and 7, Tables 1, 2 and 4, the figures, the reference list, and appendices A, B and D. Sections 1 to 4 and 6 were rewritten for one author, in shorter sentences. Section 5b is now half a page, as the outline asks, and its full text is in appendix B. The table of strike ranges moved from section 4 to section 5.2. The dated notes that stood inside drafts 1 to 3 were moved here, word for word. Six things the old text said were wrong or unfinished, and are corrected: section 6 said that "the orderings the data allows, and their range, are reported" for the decomposition, and only one order was ever computed; the year of Osterrieder, Vetter and Röschli was marked "[year: confirm]" and is 2019; appendices A, B and D were named and did not exist; H3's interval, planned on 16 October, was missing; Table 3 gave H1b's verdict without the breakdown its own file says must go with it; and a blank date there read as if H5e and H5f were registered on 19 September, when it was the 23rd. Table 3 now says what each test claimed, and Table A1 has the dates.

**Added to draft 4 on 26 December 2026** (Vega). The two readings of that day: H5d (Table 3, section 5.3, appendices A and C) and H11a (section 1, Tables 1 and 3, sections 5.2, 6 and 7, appendices A and C). H11 was frozen on the Open Science Framework before H11a was read. The abstract was not changed.

**The status note of drafts 1 to 3.** **Status.** Draft of the sections that do not depend on the 12-19 Nov verdicts: 3 (Data), 4 (Validating the method) and 5b (the retail implementation audit). Written before H5e's final and H7's readings exist, like the outline (PAPER-OUTLINE.md), which fixes the question and structure. Every number below is copied from the project's dated records (README, hypothesis files, lab/REGISTRATION.md) and must be re-checked against them before submission. Sections 1, 2 and 6 were added 5 Nov 2026 (v2), also before the verdicts: an AI-assisted first draft (Vega) for Gabriel to rewrite in his own words, citing only sources PAPER-OUTLINE.md already documents; every statement that depends on a verdict is a bracketed placeholder, never a guess. Sections 5.1-5.4 and 7 are not drafted. *(11 Dec 2026, v3, beside the above: the verdicts are in for every test but H4 and H8. Section 1's answer and section 5's table are now drafted from the record, and `tools/paper_check.py` holds both to hypotheses/README.md. Sections 5.1-5.4 and 7 are still not drafted.)*

**Notes from inside drafts 1 to 3, by the section they stood in.**

- *Status.* (11 Dec 2026, v3, beside the above: the verdicts are in for every test but H4 and H8. Section 1's answer and section 5's table are now drafted from the record, and `tools/paper_check.py` holds both to hypotheses/README.md. Sections 5.1-5.4 and 7 are still not drafted.)
- *1. Introduction.* (Corrected 3 Dec 2026 after an outside review: it read "Nobody has measured", more than a literature search can show.)
- *3. Data.* (Corrected 3 Dec 2026 after an outside review: it read "Three recorders ... each ... at 14:30"; the monthly expiries below are a pass of the surface recorder.)
- *4. Validating the method before using it.* (Clarified 3 Dec 2026 after an outside review: each is the largest absolute error in price units - parity's over four test contracts, the inversion's after price -> volatility -> price; `tools/calibrate.py` prints both.)
- *4. Validating the method before using it.* (Changed 23 Dec 2026: five-fund averages only. The draft also gave that day's single-fund gaps and one index level; Cboe's approval covers aggregate statistics. The registered table is in H3's file.)
- *4. Validating the method before using it.* (Wording narrowed 28 Oct 2026 after an outside review, M09; it read "the gap was truncation, not data".)
- *4. Validating the method before using it.* (Narrowed 28 Oct 2026, outside review M09; it read "every registered test".)
- *4. Validating the method before using it.* (Corrected 23 Dec 2026, beside the original: the surface's simulation has every hedged run last one day. The recorded runs last a median of seven and overlap, and on that calendar the date aggregation rejects a true null 37-50% of the time, not 5%; the volume contrast keeps its 5% only as far as busy and quiet contracts move alike. `tools/h4_overlap.py`; H4 has not been read.)
- *5b. What trading costs a retail volatility seller.* (Corrected 3 Dec 2026 after an outside review: the title read "What the data gap costs a retail investor", and the text said the study answers what the main results mean in dollars, which it does not measure.)
- *5b. What trading costs a retail volatility seller.* (Scoped 3 Dec 2026 after an outside review: the registered break-even reading is "no reliable break-even", which cannot rule one out beyond the sample.)
- *5b. What trading costs a retail volatility seller.* (Narrowed 4 Nov 2026 after an outside review: it read "and widen in proportion to the premium on four of five funds", which a failed test for a rising fraction does not show.)
- *5b. What trading costs a retail volatility seller.* (Corrected 28 Oct 2026 after an outside review: this paragraph cited USO, "+6.9% to -2.9%", but that swing came entirely from one trade held across USO's 2020 reverse split and settled on the wrong deliverable; settled correctly, USO's added-back figure is +7.6%. The strip ratio read 2.1-3.4. GLD's added-back figure read -9.4% until 4 Nov 2026, a double rounding of the mean, -0.09348.)
- *6. Limitations.* (Clarified 3 Dec 2026 after an outside review.)
- *6. Limitations.* (Disclosed 3 Dec 2026 after an outside review; the registered verdict is unchanged.)
