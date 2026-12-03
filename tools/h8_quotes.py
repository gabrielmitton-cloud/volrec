"""H8's instrument (started 10 Oct 2026; scope B, Gabriel 10 Oct; finished 2 Dec 2026). Nothing here binds until H8's
registration is in hypotheses/ (PROTOCOL.md).

The paper's question is whether free options data loses precision through its QUOTES or through
the choices made turning quotes into a volatility number. H8 isolates the quotes: for each of the
eight surface funds, the SAME contracts at the SAME moment are priced twice - once from the free
feed, once from OPRA's consolidated NBBO - and both go through the same registered estimator
(`modelfree.model_free_30d`, the +/-30% band). The daily difference is what the free quotes alone
cost, in volatility points.

Per PROTOCOL.md this file exists BEFORE any registration: it measures, on data already bought,
  - the gap:         S0m - S1   (free vs OPRA, contracts matched within 120 s of the free quote)
  - the noise floor: S1 - S1n   (OPRA against OPRA ONE MINUTE LATER, same contracts): how far two
                     readings land when nothing is wrong but the clock
  - the arithmetic:  T, day-to-day autocorrelation, n_eff = T(1-rho)/(1+rho), and the smallest
                     effect found 80% of the time, about 2.8 sd/sqrt(n_eff)
  - by side:         the snapshot gap S0s - S1s split into a put part and a call part, both orders
                     (H8-DRAFT item 7, 5 Nov 2026: descriptive, no bar, never part of the verdict)
and carries the equivalence test the registration will name (two one-sided tests against +/-bound,
Newey-West standard error, fixed-b one-sided p-values with t(T-1)'s beside, lag by `lag_for`; the
4 Nov 2026 decision, H8-DRAFT.md item 2). The calibration report is never a verdict.

H8's window and its reading (built 2 Dec 2026). H8 was not registered before its planned 1 Dec opening, and a
window is committed before its data exist (PROTOCOL.md step 5), so the window now opens on Mon 7 Dec 2026: 37
trading days to 29 Jan 2027 (1-4 Dec are pilot days). WINDOW below is the one copy; tools/h8_index.py and the
private buyer read it from here. The reading (`--window`) is the test H8-DRAFT.md names, as approved 4 Nov:
per fund, S0s - S1s on every window day both feeds' estimates exist and are finite numbers; fewer than 30 such
days and the fund is not measured; otherwise the two one-sided tests against +/-0.10 above, at lag_for(T), on
H8_REPS draws; the headline is how many of the eight show equivalence. After it come the two descriptive readings
approved with it, over the same window fund-days: item 5, free minus OPRA at the money for bid, ask and mid
(`quote_gaps`, the 12 Oct pilot table's definition), and item 7, the split by side. It refuses to run until the
window has closed, and refuses an empty reading. From 7 Dec the calibration report (no flag) reads only the days
before the window, so no window day is ever summarised before the reading.

The outside review of 2 Dec 2026 (Astra), fixed before any window day existed - no definition changed, only how
the rules are enforced and reported: the window is its 37-day trading calendar, not the span between its ends (a
reading dated on a holiday is never opened or counted); two readings for one fund and day are refused; the reading
runs at the frozen 3.91% only, and only once every window fund-day's OPRA file is on disk, or from READ_BY (12 Feb
2027) with what is in (H8-DRAFT item 9); each day not measured names the source that is missing; gaps that vary are
tested however close together (only constant gaps have no standard error); the fixed-b p-values print to six places.

The follow-up review the same day (Astra), fixed before any window day existed - again no definition changed: the rate
must equal the frozen 3.91% unrounded, a number, and come from the cache whatever FRED_KEY the caller set; a day's OPRA
file is only OPRA_<fund>_<date>.csv, a regular file (a copy under another name, or a folder, is never read), and is not
opened when the day has no free band; an empty reading names the OPRA files still missing; a day not measured names
each feed whose estimate is absent or not a finite number; readings off the calendar are set aside before two for one
day are refused; and the command line's dispatch is a function the tests run (`cli`).

    VOLREC_DATABENTO_DIR=~/Documents/volrec-licensed/opra FRED_KEY=use-cache python tools/h8_quotes.py
    VOLREC_DATABENTO_DIR=~/Documents/volrec-licensed/opra python tools/h8_quotes.py --window   # from 30 Jan 2027

Aggregates only. Data provided by Databento (OPRA consolidated NBBO).
"""
import math
import os
import re
import statistics as st
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
os.environ.setdefault("FRED_KEY", "use-cache")

import modelfree                                   # noqa: E402
import opra_reference as ore                       # noqa: E402
from analyze import fixed_b_null, newey_west, t_pvalue   # noqa: E402

FUNDS = ("SPY", "QQQ", "IWM", "GLD", "USO", "TSLA", "NVDA", "AAPL")   # surface.py's SURFACE
NEXT_MINUTE = timedelta(seconds=60)
NY = ZoneInfo("America/New_York")

# H8's window (2 Dec 2026): 37 trading days, 18 in December and 19 in January. It was 1 Dec - 29 Jan (41 days)
# until H8 missed registering before 1 Dec; 1-4 Dec are now pilot days. The one copy: h8_index and the buyer read it.
WINDOW = ("2026-12-07", ore.H8_END)
BOUND = 0.10        # H8-DRAFT.md item 1: Delta, in volatility points (approved by Gabriel 4 Nov 2026)
MIN_DAYS = 30       # H8-DRAFT.md item 4: a fund with fewer measured window days is not measured (approved 4 Nov)
ATM_MONEYNESS, ATM_DTE = (0.98, 1.02), (20, 45)   # item 5's contracts, the 12 Oct pilot table's: at the money, 20-45 days
NO_FUND_DAY = "no fund-day: no OPRA file, no free snapshot, or recorded after the close"
READ_BY = "2027-02-12"   # H8-DRAFT item 9 (2 Dec 2026): the reading waits for every window fund-day's OPRA file until
                         # this day (a Friday, two weeks after the window), then reads what is in, listing what is not
DAY_NAME = re.compile(r"\d{4}-\d{2}-\d{2}")   # a day's OPRA file is OPRA_<fund>_<this>.csv, nothing else (2 Dec 2026)


def in_window(day):
    """One of H8's window days: a day on its trading calendar (window_days), not merely a date between its ends - a
    reading dated on a holiday inside the span is never opened or counted (2 Dec 2026, Astra)."""
    return day in window_days()


def before_window(day):
    """The calibration report's days: the pilot days before the window only."""
    return day < WINDOW[0]


def window_days():
    """H8's trading days: weekdays in the window that are not market holidays (panel_health's calendar, the
    project's one copy). tools/h8_index.py and the private buyer read this too."""
    from panel_health import US_MARKET_HOLIDAYS
    d, end, out = date.fromisoformat(WINDOW[0]), date.fromisoformat(WINDOW[1]), []
    while d <= end:
        if d.weekday() < 5 and d not in US_MARKET_HOLIDAYS:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


# ---------------- pure statistics (tools/test_h8.py checks each against a known answer) ----------------
def ar1(x):
    """Lag-1 autocorrelation (the usual biased estimator: lag-1 autocovariance over variance)."""
    n = len(x)
    if n < 3:
        return float("nan")
    m = sum(x) / n
    d = [v - m for v in x]
    den = sum(v * v for v in d)
    return sum(d[i] * d[i - 1] for i in range(1, n)) / den if den > 0 else float("nan")


def n_eff(T, rho):
    """Effective number of independent observations under AR(1): T(1-rho)/(1+rho), floored at 1.
    Negative rho is treated as 0 (no credit for anti-persistence)."""
    if T <= 0 or not math.isfinite(rho):
        return float("nan")
    r = min(max(rho, 0.0), 0.999)
    return max(1.0, T * (1 - r) / (1 + r))


def mde(sd, neff):
    """Smallest mean effect found 80% of the time at 5% two-sided: (1.96 + 0.84) sd / sqrt(n_eff)."""
    return 2.8 * sd / math.sqrt(neff) if neff and neff > 0 else float("nan")


def lag_for(T):
    """The Newey-West lag the registration fixes as a rule (decided 4 Nov 2026, H8-DRAFT.md item 2): the
    whole number nearest 1.3*sqrt(T), T = the fund's measured days (Lazarus, Lewis, Stock and Watson
    2018). 8 at T = 41, 7 at T = 30."""
    return math.floor(1.3 * math.sqrt(T) + 0.5)


H8_REPS = 200_000     # H8's own fixed-b draw count (4 Nov 2026, after Astra's review); same seed, and the
                      # shared default of 4,000 stays for every registered figure


def tost(d, bound, lag, reps=H8_REPS):
    """Equivalence by two one-sided tests: is the mean of d inside (-bound, +bound)?
    Newey-West (Bartlett) standard error. Each one-sided p is FIXED-b (decided 4 Nov 2026): the share
    of analyze.fixed_b_null's draws at this T and lag at or beyond the statistic, in the direction
    tested (Kiefer and Vogelsang 2005; iid Gaussian, seeded; at H8's 200,000 draws a p near 0.05 carries
    a simulation error of about 0.0005). t(T-1)'s one-sided p comes beside each, never in its place.
    Equivalent at 5% when BOTH fixed-b p are below 0.05.
    Returns (mean, se, p_lower, p_upper, equivalent, p_lower_t, p_upper_t)."""
    mu, se, _t, _p = newey_west(d, lag)
    # Gaps that do not vary have no standard error (newey_west floors the variance at 1e-18, so they would get se
    # ~1e-9 and pass any bound); real gaps always vary, and gaps that do not mean the instrument is broken. Judged on
    # the gaps themselves (2 Dec 2026, Astra: the old cut-off, se > 1e-8, refused gaps that vary 1e-12 apart); a
    # standard error that is not a positive finite number is refused too, and verdict names which it was.
    if max(d) == min(d) or not (math.isfinite(se) and se > 0):
        return mu, se, float("nan"), float("nan"), False, float("nan"), float("nan")
    T = len(d)
    t_lo = (mu + bound) / se            # H0: mu <= -bound, rejected when t_lo is large
    t_hi = (mu - bound) / se            # H0: mu >= +bound, rejected when t_hi is small
    null = fixed_b_null(T, lag, reps)
    p_lo = sum(x >= t_lo for x in null) / len(null)
    p_hi = sum(x <= t_hi for x in null) / len(null)
    pt_lo = t_pvalue(t_lo, T - 1) / 2 if t_lo > 0 else 1 - t_pvalue(t_lo, T - 1) / 2
    pt_hi = t_pvalue(t_hi, T - 1) / 2 if t_hi < 0 else 1 - t_pvalue(t_hi, T - 1) / 2
    return mu, se, p_lo, p_hi, (p_lo < 0.05 and p_hi < 0.05), pt_lo, pt_hi


# ---------------- one fund, one day ----------------
def priced(rows, opra, shift=timedelta(0), at=None):
    """The same contracts with OPRA's quote at (free quote time + shift) - or, with `at`, at that one
    moment for every contract (the snapshot minute) - or None for a contract
    OPRA has no record of within ore.MATCH_TOLERANCE_S. A blank OPRA bid is a zero bid (the
    free feed writes 0; Cboe and the registered rule treat both alike); no ask = no quote."""
    out = {}
    for r in rows:
        recs = opra.get(ore.compact(r["option_symbol"]))
        if not recs or not (at or r.get("quote_time")):
            continue
        hit = ore.nearest(recs, (at or ore.parse_ts(r["quote_time"])) + shift)
        if hit and hit[2] is not None:
            b = hit[1] or 0.0
            out[r["option_symbol"]] = dict(r, bid=str(b), ask=str(hit[2]), mid=str((b + hit[2]) / 2.0))
    return out


def _num(v):
    """A finite float, or None (a blank cell, as the free feed writes a missing vega, or anything not a number)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def quote_gaps(band, at_t):
    """H8-DRAFT item 5 (descriptive; no bar, never part of the verdict; approved 4 Nov 2026, defined as the 12 Oct
    pilot table was): for each contract at the money (the free row's moneyness 0.98-1.02, 20-45 days to expiry,
    a positive free vega) that OPRA quotes at the free quote's own time (`at_t`, from `priced`: within 120 s, a
    blank bid read as zero), the free quote minus OPRA's in volatility points - the price difference over the free
    feed's vega - for the bid, the ask and the mid, each feed's (bid + ask) / 2. -> [(bid, ask, mid)]."""
    out = []
    for x in band:
        o = at_t.get(x["option_symbol"])
        m, dte, vg, fb, fa = (_num(x.get(k)) for k in ("moneyness", "dte", "vega", "bid", "ask"))
        if (o is None or None in (m, dte, vg, fb, fa) or vg <= 0
                or not ATM_MONEYNESS[0] <= m <= ATM_MONEYNESS[1] or not ATM_DTE[0] <= dte <= ATM_DTE[1]):
            continue
        ob, oa = float(o["bid"]), float(o["ask"])
        out.append(((fb - ob) / vg, (fa - oa) / vg, ((fb + fa) - (ob + oa)) / 2.0 / vg))
    return out


def day_pair(band, opra, r):
    """band: one fund's surface.csv rows for one day. Returns the day's readings or None."""
    if not band:
        return None
    at_t = priced(band, opra)
    at_t1 = priced(band, opra, NEXT_MINUTE)
    a = [x for x in band if x["option_symbol"] in at_t]
    b = [x for x in a if x["option_symbol"] in at_t1]
    # The user's view: the free snapshot as recorded (stale quotes and all) against OPRA at the
    # snapshot minute, on every contract OPRA quotes then. This adds the cost of staleness to the
    # cost of price; the quote-time match above isolates price alone.
    when = ore.snapshot_minute(band)
    at_s = priced(band, opra, at=when) if when else {}
    s = [x for x in band if x["option_symbol"] in at_s]
    v = lambda rows: (lambda g: g[0] if g else None)(modelfree.model_free_30d(rows, r) if rows else None)

    def mixed(side):
        """H8-DRAFT item 7: the snapshot contracts with OPRA's quotes on one side ("P" or "C") and the free
        feed's on the other. A row's side is the estimator's own rule: "C" is a call, anything else a put."""
        return v([at_s[x["option_symbol"]] if (x["type"] == "C") == (side == "C") else x for x in s])
    out = {"n_band": len(band), "n_match": len(a), "n_floor": len(b), "n_snap": len(s),
           "S0": v(band), "S0m": v(a), "S1": v([at_t[x["option_symbol"]] for x in a]),
           "S1b": v([at_t[x["option_symbol"]] for x in b]), "S1n": v([at_t1[x["option_symbol"]] for x in b]),
           "S0s": v(s), "S1s": v([at_s[x["option_symbol"]] for x in s]), "T": when,
           "MPs": mixed("P"), "MCs": mixed("C")}
    out["Q"] = quote_gaps(band, at_t)              # item 5: at the money, each at its free quote's own time
    return out


def fund_days(sym, r, keep=None):
    """[(day, day_pair reading)] for one fund, from every OPRA file on disk; days recorded after the close
    are left out (the 23 Sep rule). main() and tools/h8_index.py both read H8's days from here. With `keep`,
    only the days it accepts, chosen by date before anything of a day is read (2 Dec 2026: the calibration
    report takes the days before the window, the window reading the window's). A day's file is OPRA_<fund>_<date>.csv
    and a regular file, the name the reading's wait checks; a copy under another name (OPRA_SPY_copy_<date>.csv) or a
    folder is never read, and a day with no free band never has its OPRA file opened (2 Dec 2026, the follow-up
    review: the date was taken from the name's last field, so a copy could stand in for a missing file)."""
    from panel_health import AFTER_CLOSE_DAYS
    out = []
    for f in sorted(ore.DATA_DIR.glob(f"OPRA_{sym}_*.csv")):
        day = f.stem[len(f"OPRA_{sym}_"):]
        if not DAY_NAME.fullmatch(day):
            continue
        if keep is not None and not keep(day):
            continue
        if date.fromisoformat(day) in AFTER_CLOSE_DAYS:
            continue
        if not f.is_file():
            continue
        band = [x for x in ore.recorded(day, sym) if x["_file"] == "surface.csv"]
        if not band:
            continue
        # 3 Dec 2026 (decided by Vega under Gabriel's "do whatever is the best", before registration): a zero-byte file
        # - a purchase that came back empty - raised StopIteration in the loader, so one such file anywhere stopped
        # the whole reading with a traceback. Its day is not measured; window_main names it ("OPRA file empty").
        if f.stat().st_size == 0:
            continue
        got = day_pair(band, ore.load_opra(f), r)
        if got:
            out.append((day, got))
    return out


# ---------------- the report ----------------
def sides(days):
    """H8-DRAFT item 7 (descriptive; no bar, never part of the verdict): the snapshot gap split by side, over
    the fund-days on which S0s, S1s, MPs and MCs all exist and are finite. Puts swapped first: put part
    S0s - MPs, call part MPs - S1s. Calls swapped first: call part S0s - MCs, put part MCs - S1s. Each order
    adds up to the gap exactly; the distance between the orders is the interaction, given to neither side.
    -> {"n", "gap", "puts_first": {"put", "call"}, "calls_first": {"call", "put"}}, each (mean, mean absolute)."""
    keep = [x for x in days if all(x.get(k) is not None and math.isfinite(x[k]) for k in ("S0s", "S1s", "MPs", "MCs"))]

    def two(xs):
        return (st.mean(xs), st.mean(abs(g) for g in xs)) if xs else (float("nan"), float("nan"))
    return {"n": len(keep), "gap": two([x["S0s"] - x["S1s"] for x in keep]),
            "puts_first": {"put": two([x["S0s"] - x["MPs"] for x in keep]),
                           "call": two([x["MPs"] - x["S1s"] for x in keep])},
            "calls_first": {"call": two([x["S0s"] - x["MCs"] for x in keep]),
                            "put": two([x["MCs"] - x["S1s"] for x in keep])}}


def side_line(days):
    """Item 7's report line: its own sample (all four estimates finite), its own count, and no minimum - so a
    fund with few quote-time pairs still shows its split (Astra, 5 Nov)."""
    by = sides(days)
    if not by["n"]:
        return f"  {'':5s} by side (item 7, descriptive): no fund-day with all four estimates finite"
    pf, cf = by["puts_first"], by["calls_first"]
    return (f"  {'':5s} by side (item 7, descriptive): puts first - put {pf['put'][0]:+.3f} (|.| {pf['put'][1]:.3f}), "
            f"call {pf['call'][0]:+.3f} (|.| {pf['call'][1]:.3f}); calls first - call {cf['call'][0]:+.3f} "
            f"(|.| {cf['call'][1]:.3f}), put {cf['put'][0]:+.3f} (|.| {cf['put'][1]:.3f}); "
            f"gap {by['gap'][0]:+.3f}  ({by['n']} days)")


def quote_line(days):
    """Item 5's report line: the medians of every contract its rule keeps, pooled over the fund-days, with the count
    and no minimum (as the 12 Oct pilot table: medians over contracts)."""
    q = [g for x in days for g in (x.get("Q") or ())]
    if not q:
        return f"  {'':5s} bid / ask / mid (item 5, descriptive): no at-the-money contract matched"
    b, a, m = (st.median(g[i] for g in q) for i in range(3))
    return (f"  {'':5s} bid / ask / mid (item 5, descriptive): median free - OPRA {b:+.3f} / {a:+.3f} / {m:+.3f} "
            f"points  ({len(q)} contracts)")


def summarise(sym, days, lag):
    gaps = [x["S0m"] - x["S1"] for x in days if x["S0m"] is not None and x["S1"] is not None]
    snap = [x["S0s"] - x["S1s"] for x in days if x.get("S0s") is not None and x.get("S1s") is not None]
    floor = [x["S1n"] - x["S1b"] for x in days if x["S1n"] is not None and x["S1b"] is not None]
    if len(gaps) < 3:
        print(f"  {sym:5s} {len(gaps):3d} days - too few to summarise")
        print(side_line(days))
        return
    sd = st.stdev(gaps)
    rho = ar1(gaps)
    ne = n_eff(len(gaps), rho)
    match = sum(x["n_match"] for x in days) / max(1, sum(x["n_band"] for x in days))
    fl = st.mean(abs(f) for f in floor) if floor else float("nan")
    mu, se, *_ = newey_west(gaps, lag)
    print(f"  {sym:5s} {len(gaps):3d} days  matched {match:4.0%}  gap mean {mu:+.3f} (NW se {se:.3f})  "
          f"mean|gap| {st.mean(abs(g) for g in gaps):.3f}  sd {sd:.3f}  rho {rho:+.2f}  n_eff {ne:4.1f}  "
          f"MDE {mde(sd, ne):.3f}  floor mean|OPRA t+1 - t| {fl:.3f}")
    if len(snap) >= 3:
        print(f"  {'':5s} at the snapshot minute (stale quotes included): mean {st.mean(snap):+.3f}  "
              f"mean|gap| {st.mean(abs(g) for g in snap):.3f}  sd {st.stdev(snap):.3f}  ({len(snap)} days)")
    print(side_line(days))


# ---------------- H8's reading over its window (2 Dec 2026; H8-DRAFT.md items 1-4) ----------------
def frozen_rate(who="h8_quotes"):
    """r for H8's readings: the frozen 3.910% (H8-DRAFT item 3), refused before anything is read when the cache gives
    anything else (2 Dec 2026, Astra: without data/fred_cache.json, modelfree.risk_free() returns 0 and stops
    nothing). record_verdict.FROZEN_RATE_PCT is the value's one copy; tools/h8_index.py calls this too, as `who`.
    The follow-up review, 2 Dec 2026: the rate is read from the cache only (FRED_KEY=use-cache, whatever the caller's
    environment holds, put back after), and must be a number equal to the frozen value unrounded - rate_ok compares
    three places, so 3.9104% read as 3.910 and passed."""
    import record_verdict as rv
    was = os.environ.get("FRED_KEY")
    os.environ["FRED_KEY"] = "use-cache"
    try:
        r = modelfree.risk_free()
    finally:
        if was is None:
            os.environ.pop("FRED_KEY", None)
        else:
            os.environ["FRED_KEY"] = was
    number = isinstance(r, (int, float)) and not isinstance(r, bool) and math.isfinite(r)
    if not (number and abs(100 * r - rv.FROZEN_RATE_PCT) < 1e-9):
        raise SystemExit(f"{who}: the risk-free rate is {f'{100 * r:.6f}%' if number else repr(r)}, not the frozen "
                         f"{rv.FROZEN_RATE_PCT:.3f}%; nothing was read (is data/fred_cache.json there? run "
                         "tools/seed_frozen_rate.py)")
    return r


def estimate_problem(free, opra):
    """None when both feeds' snapshot-minute estimates are finite numbers; otherwise why the fund-day is not measured,
    naming each feed whose estimate is absent or not a finite number (2 Dec 2026, the follow-up review: 'an estimate is
    not a finite number' did not say whose, and an absent estimate hid the other's). tools/h8_index.py uses it too."""
    bad = {}
    for feed, v in (("free", free), ("OPRA", opra)):
        if v is None:
            bad[feed] = "absent"
        elif isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            bad[feed] = "not finite"
    if not bad:
        return None
    if len(bad) == 2 and set(bad.values()) == {"absent"}:
        return "neither feed has an estimate at the snapshot minute"
    if len(bad) == 2 and set(bad.values()) == {"not finite"}:
        return "neither feed's estimate is a finite number"
    parts = ([f"no {f} estimate at the snapshot minute" for f in bad if bad[f] == "absent"]
             + [f"the {f} estimate is not a finite number" for f in bad if bad[f] == "not finite"])
    return ", and ".join(parts)


def by_day(sym, pairs):
    """{day: reading} for one fund. Two readings for one day are refused (2 Dec 2026, Astra): the headline would keep
    whichever came last and the descriptive lines would weigh the day twice. A stray copy of a file can cause it."""
    out = {}
    for day, x in pairs:
        if day in out:
            raise SystemExit(f"h8_quotes: {sym} has two readings for {day}; nothing was reported.")
        out[day] = x
    return out


def window_reading(days_by_fund, calendar=None, why_absent=None):
    """{fund: [(day, day_pair reading)]} -> {fund: {"gaps": [(day, S0s - S1s)], "missing": [(day, why)]}}, over
    H8's trading-day calendar only (window_days, or `calendar`), in date order (the Newey-West error reads the gaps
    as a series). Every calendar day is accounted for exactly once per fund: measured, or not measured with its
    reason - for a day with no fund-day, `why_absent(fund, day)`, as window_main names the missing source - and
    nothing is filled. A reading on any other day (a pilot day, a holiday) is never counted (2 Dec 2026, Astra), and
    two for one fund and day are refused. A day counts only when both feeds' snapshot-minute estimates are finite.
    The follow-up review, 2 Dec 2026: the calendar is read once, whatever kind of sequence it is; readings off it are
    set aside before two for one day are refused, so two dated 25 Dec cannot stop the reading; and a day not measured
    names each feed whose estimate is absent or not finite (estimate_problem)."""
    expected = sorted(set(window_days() if calendar is None else calendar))
    on = set(expected)
    absent = why_absent or (lambda sym, day: NO_FUND_DAY)
    out = {}
    for sym in FUNDS:
        got = by_day(sym, [(d, x) for d, x in days_by_fund.get(sym, ()) if d in on])
        g = out[sym] = {"gaps": [], "missing": []}
        for day in expected:
            x = got.get(day)
            if x is None:
                g["missing"].append((day, absent(sym, day)))
                continue
            why = estimate_problem(x.get("S0s"), x.get("S1s"))
            if why:
                g["missing"].append((day, why))
            else:
                g["gaps"].append((day, x["S0s"] - x["S1s"]))
    return out


def verdict(g, bound=BOUND, minimum=MIN_DAYS, reps=H8_REPS):
    """One fund's reading: fewer than `minimum` measured days -> not measured, never counted as equivalent;
    otherwise the two one-sided tests on the mean gap against +/-bound, at the lag rule's lag for T."""
    d = [v for _, v in g["gaps"]]
    out = {"T": len(d), "measured": len(d) >= minimum}
    if not out["measured"]:
        return dict(out, equivalent=False)
    lag = lag_for(len(d))
    mu, se, p_lo, p_hi, eq, pt_lo, pt_hi = tost(d, bound, lag, reps)
    out = dict(out, lag=lag, mean=mu, se=se, p_lower=p_lo, p_upper=p_hi, equivalent=eq,
               p_lower_t=pt_lo, p_upper_t=pt_hi)
    if not math.isfinite(p_lo):                    # tost declined to test: say why (2 Dec 2026, Astra)
        out["why"] = "the gaps do not vary: no standard error" if max(d) == min(d) else "no valid standard error"
    return out


def window_report(groups, readings, n_days):
    """The reading's fixed wording: the headline, one line per fund, then each fund's days not measured. The fixed-b
    p-values print to six places: 200,000 draws give steps of 0.000005, so each distinct p reads distinctly (2 Dec
    2026, Astra: to four places 9,999 and 10,000 tail draws both read 0.0500, one passing and one not)."""
    lines = [f"H8: {sum(v['equivalent'] for v in readings.values())} of {len(FUNDS)} funds show equivalence within "
             f"+/-{BOUND:.2f} points ({sum(v['measured'] for v in readings.values())} measured)."]
    for f in FUNDS:
        v, head = readings[f], f"  {f:5s} {readings[f]['T']:2d} of {n_days} days   "
        if not v["measured"]:
            lines.append(head + f"not measured (fewer than {MIN_DAYS} measured days)")
        else:
            lines.append(head + f"mean {v['mean']:+.3f}  NW se {v['se']:.4f}  lag {v['lag']}   "
                         f"p lower {v['p_lower']:.6f}  p upper {v['p_upper']:.6f}   "
                         f"t(T-1): {v['p_lower_t']:.4f}, {v['p_upper_t']:.4f}   "
                         + ("shows equivalence" if v["equivalent"] else "does not show equivalence"
                            + ("" if math.isfinite(v["p_lower"]) else f" ({v['why']})")))
        why = {}
        for day, w in groups[f]["missing"]:
            why.setdefault(w, []).append(day)
        for w, ds in sorted(why.items()):
            lines.append(f"      not measured ({w}): {len(ds)} - {', '.join(sorted(ds))}")
    return "\n".join(lines)


def descriptive_report(days_by_fund):
    """H8-DRAFT items 5 and 7 over the window's fund-days, per fund: the bid / ask / mid medians at the money and the
    snapshot gap split by side. Each keeps its own sample and count, with no minimum; no bar, never the verdict. Days off
    the window's calendar are set aside before two readings for one day are refused (2 Dec 2026, the follow-up review)."""
    lines = []
    for f in FUNDS:
        days = [x for _, x in sorted(by_day(f, [(d, x) for d, x in days_by_fund.get(f, ()) if in_window(d)]).items())]
        lines += [f"  {f}:", quote_line(days), side_line(days)]
    return "\n".join(lines)


def window_main(today=None, reps=H8_REPS):
    """`--window`: H8's reading, run only after the window has closed (New York's date), never before; at the frozen
    rate; and only once every window fund-day's OPRA file is on disk - a day with a free snapshot (the buyer buys
    those) that was not recorded after the close - or from READ_BY with what is in (H8-DRAFT item 9; 2 Dec 2026,
    Astra). File presence alone decides: whether a file gives an estimate is the reading's business. Each day not
    measured names the source that is missing. The follow-up review, 2 Dec 2026: a file is in only as a regular file
    (a folder of that name is not), an empty one included; and a refused empty reading names the files still missing."""
    from panel_health import AFTER_CLOSE_DAYS
    today = today or datetime.now(NY).date()
    if today.isoformat() <= WINDOW[1]:
        raise SystemExit(f"h8_quotes --window: H8's window is read only after it closes ({WINDOW[1]}); "
                         "nothing was read.")
    r = frozen_rate()
    cal = window_days()
    late = {d for d in cal if date.fromisoformat(d) in AFTER_CLOSE_DAYS}    # recorded after the close: never read
    free = {(d, s) for d, s in ore.h8_days() if d in cal}                    # the free snapshots: what the buyer buys
    due = sorted((s, d) for d, s in free if d not in late)
    gone = [(s, d) for s, d in due if not (ore.DATA_DIR / f"OPRA_{s}_{d}.csv").is_file()]
    if gone and today.isoformat() < READ_BY:
        raise SystemExit(f"h8_quotes --window: waiting for {len(gone)} of {len(due)} OPRA files ("
                         + ", ".join(f"{s} {d}" for s, d in gone) + "); H8-DRAFT item 9: the reading runs once every "
                         f"window fund-day's file is on disk, or on {READ_BY} with what is in. Nothing was read.")
    gone = set(gone)

    def absent(sym, day):
        """The source that is missing on a calendar day with no fund-day for this fund. An OPRA file of zero bytes is
        in for the wait but gives no reading, and is named as such (3 Dec 2026)."""
        f = ore.DATA_DIR / f"OPRA_{sym}_{day}.csv"
        return ("recorded after the close" if day in late else "no free snapshot" if (day, sym) not in free
                else "no OPRA file" if (sym, day) in gone
                else "OPRA file empty" if f.is_file() and f.stat().st_size == 0 else "no reading from its files")
    days = {sym: fund_days(sym, r, keep=in_window) for sym in FUNDS}
    groups = window_reading(days, why_absent=absent)
    still = (f"OPRA files not on disk: {len(gone)} of {len(due)} (" + ", ".join(f"{s} {d}" for s, d in sorted(gone))
             + ")." if gone else f"All {len(due)} window fund-days' OPRA files are on disk.")
    # 3 Dec 2026 (Astra's review): with every due file empty, the refusal below comes before any fund's lines, so it
    # names the empty files itself.
    empty = [(s, d) for s, d in due if absent(s, d) == "OPRA file empty"]
    if empty:
        still += (f" OPRA files empty (on disk, so in for the wait, but no reading): {len(empty)} ("
                  + ", ".join(f"{s} {d}" for s, d in empty) + ").")
    if not any(g["gaps"] for g in groups.values()):
        raise SystemExit("h8_quotes --window: no fund has a measured day in H8's window (is VOLREC_DATABENTO_DIR "
                         "set?); an empty reading is not 0 of 8 - nothing to report. " + still)
    readings = {f: verdict(g, reps=reps) for f, g in groups.items()}
    n_days = len(cal)
    print(f"H8, the registered reading: free minus OPRA on the same contracts at the snapshot minute (S0s - S1s), "
          f"through the registered estimator (+/-30% band), r = {r:.3%}. Window {WINDOW[0]} to {WINDOW[1]}: {n_days} "
          f"trading days. Equivalence within +/-{BOUND:.2f} volatility points: two one-sided tests at 5%, Newey-West "
          f"(Bartlett), lag the whole number nearest 1.3*sqrt(T), fixed-b one-sided p-values from {reps:,} seeded "
          f"draws; t(T-1)'s beside, never in their place. A fund with fewer than {MIN_DAYS} measured days is not "
          "measured and not counted.\n")
    print(window_report(groups, readings, n_days))
    print("\nDescriptive readings over the same window fund-days (H8-DRAFT items 5 and 7: no bar, no test, never part "
          "of the verdict):")
    print(descriptive_report(days))
    print(f"\n{ore.ATTRIBUTION}")
    return 0


def main():
    lag = 3
    r = modelfree.risk_free()
    print(f"H8's calibration report: pilot days only, before H8's window ({WINDOW[0]}); nothing below is a verdict. "
          f"r = {r:.3%} (DGS1MO). OPRA from {ore.DATA_DIR}\n"
          "gap = free - OPRA on the same contracts (registered estimator, +/-30% band); "
          "floor = OPRA one minute later - OPRA now\n")
    for sym in FUNDS:
        if not any(ore.DATA_DIR.glob(f"OPRA_{sym}_*.csv")):
            print(f"  {sym:5s}   0 days - no OPRA files yet")
            continue
        summarise(sym, [got for _, got in fund_days(sym, r, keep=before_window)], lag)
    print(f"\n{ore.ATTRIBUTION}")


def cli(argv):
    """The command line: no flag, the calibration report; --window, H8's reading; anything else a usage error, nothing
    run. A function so the tests run the dispatch itself with every input replaced (2 Dec 2026, the follow-up review)."""
    if argv not in ([], ["--window"]):
        raise SystemExit("usage: h8_quotes.py [--window]  (no flag: the calibration report; --window: H8's reading)")
    return window_main() if argv == ["--window"] else main()


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
