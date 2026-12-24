#!/usr/bin/env python3
"""
analyze.py - volatility risk premium analysis for data/iv_history.csv

Implements HANDOFF.md section 4, including the three corrections that section
insists on, because the obvious version of this analysis returns a confidently
wrong answer:

  (a) SIGNIFICANCE. Daily sampling with ~30-day forward windows means
      consecutive observations share ~29 days of the same realized path, and
      every ticker on a given day shares a market factor. A pooled t-test over
      all rows finds "significance" on pure noise most of the time. Three tests
      are reported instead, and the honest one throws away ~95% of the rows.
  (b) HORIZON. The realized window is each row's actual `dte`, not a fixed 30,
      because the IV term structure is sloped and a fixed window turns that
      slope into a dte-varying bias.
  (c) SMALL-SAMPLE BIAS. sqrt(252*mean(r^2)) reads about 1.2% low over a 21-day
      window, which is a spurious POSITIVE spread of ~0.24 vol points at 20%
      vol - against a single-stock premium the literature puts near 1.5. It
      flatters the hypothesis, so it is divided out by c4(n).

Returns are NOT demeaned: the variance-swap payoff is the un-demeaned sum of
squared log returns, so mean(r^2) dividing by n is correct, and c4 is the
zero-mean form with n degrees of freedom.

Usage:
    python analyze.py                 # the analysis (needs ALPACA_KEY/SECRET)
    python analyze.py --simulate      # validate the statistics under a true null
    python analyze.py --simulate-surface   # the same, for H4's surface tests
    python analyze.py --status        # how far off is the analysis?
"""

import csv, json, os, random, sys, time
from datetime import date, timedelta
from functools import lru_cache
from math import erf, exp, lgamma, sqrt, isfinite
from pathlib import Path

DATA_URL = "https://data.alpaca.markets"
CBOE = "https://cdn.cboe.com/api/global/us_indices/daily_prices"

# The market volatility term structure, published free by Cboe with no API key
# and no rate limit, back to 1990. This is not decoration: HANDOFF section 4.2(a)
# names the shared market factor as the thing that makes a pooled test reject a
# true null 63.8% of the time. VIX *is* that factor, measured. Removing a
# confound the design already identifies is not data mining.
MARKET_VOL = ["VIX9D", "VIX", "VIX3M", "VIX6M"]

# One-to-one benchmarks, fixed in advance - the Cboe index for that exact
# underlying. Not a net cast over a small sample.
BENCH = {"QQQ": "VXN", "IWM": "RVX", "USO": "OVX", "GLD": "GVZ"}
HERE = Path(__file__).parent
CSV = HERE / "data" / "iv_history.csv"
PRICE_CACHE = HERE / "data" / "prices.json"
VOL_CACHE = HERE / "data" / "market_vol.json"
TRADING_DAYS = 252
MIN_DAYS_FOR_ANALYSIS = 40      # section 4: ~40 trading days before this is worth running
NONOVERLAP_STRIDE = 21          # one independent episode per ~month

INDEX_ETFS = {"SPY", "DIA", "QQQ", "IWM", "MDY", "EEM", "EFA", "FXI"}
SECTOR_ETFS = {"XLK","XLF","XLE","XLV","XLP","XLU","XLI","XLY","XLB","XRT","XLC","XLRE",
               "SMH","XBI","KRE","GDX","XHB","XOP"}
NON_EQUITY = {"GLD","SLV","TLT","IEF","USO","UNG","FXE","LQD","HYG","IBIT"}


# ---------------------------------------------------------------- statistics
def c4(n):
    """Bias factor for the un-demeaned vol estimator with n squared returns.
    sqrt(252*mean(r^2)) is biased LOW by (1-c4); divide by c4 to correct."""
    if n < 2:
        return float("nan")
    return sqrt(2.0 / n) * exp(lgamma((n + 1) / 2) - lgamma(n / 2))


def realized_vol(rets):
    """Annualised realised volatility, bias-corrected. Not demeaned - see module docstring."""
    n = len(rets)
    if n < 2:
        return None
    return sqrt(TRADING_DAYS * sum(r * r for r in rets) / n) / c4(n)


def log_returns(closes):
    from math import log
    return [log(closes[i] / closes[i - 1])
            for i in range(1, len(closes)) if closes[i] > 0 and closes[i - 1] > 0]


def _norm_sf(z):
    return 0.5 * (1.0 - erf(abs(z) / sqrt(2.0)))


def _betacf(a, b, x, itmax=200, eps=3e-12):
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    if abs(d) < 1e-30: d = 1e-30
    d = 1.0 / d; h = d
    for m in range(1, itmax + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30: d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30: c = 1e-30
        d = 1.0 / d; h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30: d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30: c = 1e-30
        d = 1.0 / d; de = d * c; h *= de
        if abs(de - 1.0) < eps: break
    return h


def _betai(a, b, x):
    if x <= 0.0: return 0.0
    if x >= 1.0: return 1.0
    lb = exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * __import__("math").log(x)
             + b * __import__("math").log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return lb * _betacf(a, b, x) / a
    return 1.0 - lb * _betacf(b, a, 1.0 - x) / b


def t_pvalue(t, df):
    """Two-sided p-value for Student's t. Exact - matters when df is ~6."""
    if df <= 0 or not isfinite(t): return float("nan")
    return _betai(0.5 * df, 0.5, df / (df + t * t))


def mean(x):
    return sum(x) / len(x) if x else float("nan")


def newey_west(x, lag):
    """Mean of x with a Newey-West HAC standard error (Bartlett kernel).
    Use on the DAILY CROSS-SECTIONAL MEAN series, never on pooled rows."""
    T = len(x)
    if T < 3: return (mean(x), float("nan"), float("nan"), float("nan"))
    mu = mean(x)
    d = [v - mu for v in x]
    lag = max(0, min(lag, T - 1))
    g0 = sum(v * v for v in d) / T
    var = g0
    for j in range(1, lag + 1):
        gj = sum(d[t] * d[t - j] for t in range(j, T)) / T
        var += 2.0 * (1.0 - j / (lag + 1.0)) * gj
    var = max(var, 1e-18)
    se = sqrt(var / T)
    t = mu / se if se > 0 else float("nan")
    return (mu, se, t, t_pvalue(t, T - 1))



def fixed_b_null(T, lag, reps=4000, seed=20261008):
    """The simulated null of the Newey-West (Bartlett) t at this T and lag, in draw order: iid
    Gaussian series, seeded so it reproduces. One copy, shared by fixed_b_pvalue and
    tools/describe.py (16 Oct 2026; fixed_b_pvalue's numbers are unchanged, checked to the digit).
    Memoised 31 Oct 2026: the draws depend only on (T, lag, reps, seed), and the H3 scorer's tests asked
    for the same four nulls 128 times. Every caller still gets its own list."""
    return list(_fixed_b_null(T, max(0, min(lag, T - 1)), reps, seed))


@lru_cache(maxsize=None)
def _fixed_b_null(T, lag, reps, seed):
    import random
    rng = random.Random(seed)
    out = []
    for _ in range(reps):
        x = [rng.gauss(0.0, 1.0) for _ in range(T)]
        mu = sum(x) / T
        d = [v - mu for v in x]
        var = sum(v * v for v in d) / T
        for j in range(1, lag + 1):
            var += 2.0 * (1.0 - j / (lag + 1.0)) * sum(d[i] * d[i - j] for i in range(j, T)) / T
        out.append(mu / sqrt(max(var, 1e-18) / T))
    return tuple(out)


def fixed_b_pvalue(t, T, lag, reps=4000, seed=20261008):
    """Two-sided p-value for a Newey-West (Bartlett) t-statistic under FIXED-b asymptotics
    (Kiefer & Vogelsang 2005, Econometric Theory 21): the null distribution of the HAC t depends
    on b = lag/T, and with b near 0.17 its 5% critical value is about 2.48, not t(T-1)'s 1.97.

    Added 8 Oct 2026 (methods audit D2) as a robustness line BESIDE newey_west's p. Computed by
    simulation at the panel's own T and lag (iid Gaussian null; the fixed-b limit is a functional
    of Brownian motion and does not depend on the serial correlation), seeded, so it reproduces.
    Checked when written: T=250 lag 42 -> 2.48; lag 0 -> 1.97 = t(249)."""
    if not isfinite(t) or T < 3:
        return float("nan")
    return sum(abs(ts) >= abs(t) for ts in fixed_b_null(T, lag, reps, seed)) / reps

def plain_t(x):
    T = len(x)
    if T < 2: return (mean(x), float("nan"), float("nan"), float("nan"))
    mu = mean(x)
    s = sqrt(sum((v - mu) ** 2 for v in x) / (T - 1))
    se = s / sqrt(T)
    t = mu / se if se > 0 else float("nan")
    return (mu, se, t, t_pvalue(t, T - 1))


def sign_test(x):
    """Distribution-free: how often is the spread positive? Exact two-sided binomial,
    p = 2 * min(P(X >= pos), P(X <= pos)) under Binomial(n, 1/2), capped at 1. Zeros dropped.

    9 Oct 2026: the lower tail was 1 - P(X >= pos+1) + P(X = pos), counting P(X = pos) twice,
    so p came out too LARGE whenever fewer than half were positive (n=10, pos=2: 0.197 for
    the exact 0.109). The upper tail, the one every result so far has used, was right. H1
    prints only the share positive from this, never its p, so no registered number moves."""
    pos = sum(1 for v in x if v > 0); n = sum(1 for v in x if v != 0)
    if n == 0: return (0, 0, float("nan"))
    from math import comb
    def tail(k):
        return sum(comb(n, i) for i in range(k, n + 1)) / (2.0 ** n)
    p = 2.0 * min(tail(pos), 1.0 - tail(pos + 1))
    return (pos, n, min(1.0, max(0.0, p)))


# ------------------------------------------------------------------ the data
def benjamini_hochberg(pvalues, q=0.05):
    """Control the FALSE DISCOVERY RATE across a family of tests.

    WHY THIS AND NOT A BONFERRONI
    -----------------------------
    H1 runs eleven pairs and reports how many came back positive. Eleven tests at
    p<0.05 give roughly a 43% chance of at least one false positive if every null
    were true, and "9 of 11 were significant" does not say whether nine is more
    than luck would produce. Bonferroni answers a different question - is the
    single best one real - by controlling the chance of ANY false positive, which
    is the wrong question here and throws away most of the power to answer it.
    Benjamini-Hochberg (1995) controls the expected PROPORTION of the rejections
    that are false, which is exactly "which of these are real".

    This is the one correction in the multiple-testing family that applies to this
    project. The deflated Sharpe ratio and the CSCV probability of backtest
    overfitting answer "how much of the best result is search luck", and this
    project does not search: every hypothesis is registered before the data exists.

    Returns (rejected, adjusted) where `rejected` is the set of keys that survive
    at level `q` and `adjusted` maps every key to its BH-adjusted p-value. The
    adjustment is made monotone by taking a running minimum from the largest p
    downward, which is the standard step-up form; without it an adjusted p can
    come out smaller than one below it in the ordering.
    """
    items = sorted(pvalues.items(), key=lambda kv: kv[1])
    m = len(items)
    if not m:
        return set(), {}
    adjusted, running = {}, 1.0
    for i in range(m, 0, -1):
        key, p = items[i - 1]
        running = min(running, min(1.0, m * p / i))
        adjusted[key] = running
    k = 0
    for i, (_key, p) in enumerate(items, start=1):
        if p <= i * q / m:
            k = i
    return {key for key, _p in items[:k]}, adjusted



def benjamini_yekutieli(pvalues, q=0.05):
    """Benjamini & Yekutieli (2001, Annals of Statistics 29(4), Thm 1.3): BH run at q / c(m),
    c(m) = 1 + 1/2 + ... + 1/m, which controls the false discovery rate under ANY dependence.

    Added 8 Oct 2026 (methods audit, item D3) as a robustness line BESIDE benjamini_hochberg,
    never in place of it. BH's guarantee needs independence or positive regression dependence
    (their Thm 1.2); H1's eleven tests are two-sided t-tests on premia that share a market factor,
    for which that condition is not guaranteed. Same return shape as benjamini_hochberg."""
    m = len(pvalues)
    if not m:
        return set(), {}
    c = sum(1.0 / i for i in range(1, m + 1))
    rejected, adj = benjamini_hochberg(pvalues, q=q / c)
    return rejected, {k: min(1.0, v * c) for k, v in adj.items()}

def load_rows():
    if not CSV.exists(): sys.exit(f"{CSV} not found.")
    with CSV.open(newline="") as f:
        return list(csv.DictReader(f))


def num(v):
    try:
        f = float(v)
        return f if isfinite(f) else None
    except (TypeError, ValueError):
        return None


def group_of(sym):
    if sym in INDEX_ETFS: return "index ETF"
    if sym in NON_EQUITY: return "non-equity"
    if sym in SECTOR_ETFS: return "sector ETF"
    return "single name"


def fetch_closes(symbols, start, end, feed="sip"):
    """Daily closes from Alpaca, cached on disk. Free tier serves stock bars.

    feed defaults to "sip", the consolidated tape. Verified free on this plan
    2026-09-07, and it matters twice over: "iex" is a single venue carrying a
    low single-digit share of volume, so its close is not the official closing
    print; and iex history is both shallower and ragged (SPY 2018-11-01, USO
    2020-04-21, everything else 2020-07-27) where sip reaches 2016-01-04
    uniformly. Cache keys include the feed, so switching does not serve stale
    iex bars. sip carries a 15-minute delay on the most recent data, which is
    irrelevant for closes already in the past.
    """
    import requests
    # The free plan serves sip history but refuses the most recent day:
    #   403 {"message":"subscription does not permit querying recent SIP data"}
    # Verified 2026-09-07. end=today 403s; end=today-1 returns 2684 bars for SPY
    # through the latest session, so nothing is lost by clamping. Without this
    # every sip call dies the moment it asks through today, which is exactly
    # what the analyser will do in October.
    if feed == "sip":
        end = min(end, date.today() - timedelta(days=1))
    cache = json.loads(PRICE_CACHE.read_text()) if PRICE_CACHE.exists() else {}
    key, sec = os.environ.get("ALPACA_KEY"), os.environ.get("ALPACA_SECRET")
    need = [s for s in symbols
            if s not in cache
            or cache[s].get("_end", "") < end.isoformat()
            or cache[s].get("_feed") != feed
            or cache[s].get("_start", "9999") > start.isoformat()]
    if need:
        if not key or not sec:
            sys.exit("ALPACA_KEY / ALPACA_SECRET not set - needed to fetch daily closes.")
        s = requests.Session()
        s.headers.update({"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": sec,
                          "accept": "application/json"})
        for i in range(0, len(need), 50):
            batch = need[i:i + 50]
            token, got = None, {b: {} for b in batch}
            while True:
                p = dict(symbols=",".join(batch), timeframe="1Day", feed=feed,
                         start=start.isoformat(), end=end.isoformat(), limit=10000,
                         adjustment="all")
                if token: p["page_token"] = token
                r = s.get(f"{DATA_URL}/v2/stocks/bars", params=p, timeout=30)
                r.raise_for_status()
                j = r.json()
                for sym, bars in (j.get("bars") or {}).items():
                    for b in bars:
                        got.setdefault(sym, {})[b["t"][:10]] = b["c"]
                token = j.get("next_page_token")
                if not token: break
                time.sleep(0.4)
            for sym in batch:
                d = got.get(sym, {})
                d["_end"], d["_start"], d["_feed"] = end.isoformat(), start.isoformat(), feed
                cache[sym] = d
            print(f"  fetched closes for {', '.join(batch[:4])}"
                  f"{'...' if len(batch) > 4 else ''} ({i+len(batch)}/{len(need)})")
            time.sleep(0.4)
        PRICE_CACHE.write_text(json.dumps(cache))
    return cache



OHLC_CACHE = HERE / "data" / "ohlc.json"


def fetch_ohlc(symbols, start, end, feed="sip"):
    """Daily (high, low, close) from Alpaca - fetch_closes' twin, for H6 (registered 8 Oct 2026),
    which needs the day's range. Same feed, same clamp to yesterday, same adjustment ("all"), its
    own cache so the closes cache and every number built on it cannot change. Returns
    {symbol: {"YYYY-MM-DD": [high, low, close]}}."""
    import requests
    if feed == "sip":
        end = min(end, date.today() - timedelta(days=1))
    cache = json.loads(OHLC_CACHE.read_text()) if OHLC_CACHE.exists() else {}
    key, sec = os.environ.get("ALPACA_KEY"), os.environ.get("ALPACA_SECRET")
    need = [s for s in symbols
            if s not in cache or cache[s].get("_end", "") < end.isoformat()
            or cache[s].get("_feed") != feed or cache[s].get("_start", "9999") > start.isoformat()]
    if need:
        if not key or not sec:
            sys.exit("ALPACA_KEY / ALPACA_SECRET not set - needed to fetch daily bars.")
        s = requests.Session()
        s.headers.update({"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": sec, "accept": "application/json"})
        for i in range(0, len(need), 50):
            batch = need[i:i + 50]
            token, got = None, {b: {} for b in batch}
            while True:
                p = dict(symbols=",".join(batch), timeframe="1Day", feed=feed, start=start.isoformat(),
                         end=end.isoformat(), limit=10000, adjustment="all")
                if token: p["page_token"] = token
                r = s.get(f"{DATA_URL}/v2/stocks/bars", params=p, timeout=30)
                r.raise_for_status()
                j = r.json()
                for sym, bars in (j.get("bars") or {}).items():
                    for b in bars:
                        got.setdefault(sym, {})[b["t"][:10]] = [b["h"], b["l"], b["c"]]
                token = j.get("next_page_token")
                if not token: break
                time.sleep(0.4)
            for sym in batch:
                d = got.get(sym, {})
                d["_end"], d["_start"], d["_feed"] = end.isoformat(), start.isoformat(), feed
                cache[sym] = d
            time.sleep(0.4)
        OHLC_CACHE.write_text(json.dumps(cache))
    return cache

# Cboe has withdrawn the history files of discontinued indices (403, found 9 Oct 2026): EVZ (ended
# March 2025) and VXXLE (ended February 2022). FRED republishes Cboe's closes - identical to Cboe's own
# file on all 2,704 GVZ days checked (H6 log). Used ONLY when Cboe refuses the file, so no index Cboe
# still serves changes.
FRED_FALLBACK = {"EVZ": "EVZCLS", "VXXLE": "VXXLECLS"}


def fred_public_closes(series_id):
    """{date: close} from FRED's public CSV (no key); missing values ('.' or empty) skipped."""
    import csv as _csv, io as _io, requests
    r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": series_id}, timeout=60)
    r.raise_for_status()
    return {row[0]: float(row[1]) for row in list(_csv.reader(_io.StringIO(r.text)))[1:]
            if len(row) == 2 and row[1] not in ("", ".")}


def fetch_market_vol(series=None):
    """Cboe daily closes for the market volatility indices. Free, no key.
    Returns {index_name: {"YYYY-MM-DD": close}}."""
    import requests
    series = series or (MARKET_VOL + sorted(set(BENCH.values())))
    cache = json.loads(VOL_CACHE.read_text()) if VOL_CACHE.exists() else {}
    # A series cached on an earlier day is refetched. The original check was
    # only "is the name in the cache", so a cache written once was served
    # forever: every local run after 2026-09-11 kept reading that date's
    # closes, and modelfree.py reported every later day as "n/a" against Cboe.
    # Fetch dates live in one top-level key; no caller iterates the whole dict.
    fetched = cache.setdefault("_fetched", {})
    today = date.today().isoformat()
    need = [x for x in series if x not in cache or fetched.get(x) != today]
    for name in need:
        r = requests.get(f"{CBOE}/{name}_History.csv", timeout=30)
        if r.status_code in (403, 404) and name in FRED_FALLBACK:
            out = fred_public_closes(FRED_FALLBACK[name])
            cache[name], fetched[name] = out, today
            print(f"  {name}: Cboe's file refused ({r.status_code}); {len(out)} closes from FRED "
                  f"{FRED_FALLBACK[name]}, {min(out)} to {max(out)}")
            continue
        r.raise_for_status()
        lines = r.text.strip().split("\n")
        head = [h.strip().upper() for h in lines[0].split(",")]
        ci = head.index("CLOSE") if "CLOSE" in head else len(head) - 1
        out = {}
        for ln in lines[1:]:
            c = ln.split(",")
            if len(c) <= ci:
                continue
            try:
                mm, dd, yy = c[0].split("/")
                out[f"{yy}-{mm}-{dd}"] = float(c[ci])
            except (ValueError, IndexError):
                continue
        cache[name] = out
        fetched[name] = today
        print(f"  {name}: {len(out)} daily closes, {min(out)} to {max(out)}")
        time.sleep(0.2)
    if need:
        VOL_CACHE.write_text(json.dumps(cache))
    return cache


def market_slope(vol, day):
    """Market term-structure slope in vol points: VIX3M - VIX9D. Positive is the
    normal upward-sloping curve; negative means near-term fear exceeds
    longer-term, which is what a stressed or event-driven tape looks like."""
    a = (vol.get("VIX9D") or {}).get(day)
    b = (vol.get("VIX3M") or {}).get(day)
    return None if a is None or b is None else b - a


def build_panel(rows, closes, vol=None):
    """One record per usable snapshot row. Drops rows whose forward window is
    not fully covered by available prices - never pads, never annualises a
    partial window."""
    panel, dropped = [], {"no prices": 0, "window incomplete": 0, "too few returns": 0,
                          "no iv": 0}
    for r in rows:
        sym, iv = r["symbol"], num(r.get("iv"))
        if iv is None: dropped["no iv"] += 1; continue
        series = closes.get(sym)
        if not series: dropped["no prices"] += 1; continue
        d0 = date.fromisoformat(r["date"])
        dte = int(num(r.get("dte")) or 0)
        end = d0 + timedelta(days=dte)                       # (b) actual dte, not 30
        # 28 Oct 2026 (outside review R2): the price cache also carries "_start" and "_feed", which sort after every
        # date ("_" > "2"), so excluding only "_end" let the last "date" be "_start" and the completeness check always
        # passed. Only real dates count.
        avail = sorted(k for k in series if not k.startswith("_"))
        if not avail or avail[-1] < end.isoformat():
            dropped["window incomplete"] += 1; continue
        win = [series[k] for k in avail if d0.isoformat() <= k <= end.isoformat()]
        rets = log_returns(win)
        if len(rets) < 5: dropped["too few returns"] += 1; continue
        rv = realized_vol(rets)                              # (c) c4-corrected
        rec = dict(date=r["date"], symbol=sym, group=group_of(sym), iv=iv,
                   realized=rv, spread=iv - rv, dte=dte, n=len(rets),
                   vega=num(r.get("vega")), bid=num(r.get("bid")), ask=num(r.get("ask")),
                   mid=num(r.get("mid")), put_iv=num(r.get("put_iv")),
                   far_iv=num(r.get("far_iv")), far_dte=num(r.get("far_dte")))
        # the ticker's own term-structure slope, per day of maturity. Dividing by
        # the maturity gap carries the sign: the far leg is the FURTHEST expiry,
        # which for a minority of tickers is shorter-dated. See record.py.
        if rec["far_iv"] is not None and rec["far_dte"] and rec["far_dte"] != dte:
            rec["slope"] = (rec["far_iv"] - iv) / (rec["far_dte"] - dte)
        else:
            rec["slope"] = None
        if vol:
            rec["vix"] = (vol.get("VIX") or {}).get(r["date"])
            rec["mkt_slope"] = market_slope(vol, r["date"])
            bs = BENCH.get(sym)
            rec["bench"] = (vol.get(bs) or {}).get(r["date"]) if bs else None
            rec["bench_name"] = bs
        panel.append(rec)
    return panel, dropped


def cost_adjusted(rec, fraction):
    """Half the quoted spread converted to volatility via vega. `fraction` is how
    much of the quoted spread you assume you cross: 0 = mid, 0.25, 1.0 = full.

    Units: the feed's vega is dollars per ONE volatility POINT (SPY 29d ATM on 8 Oct 2026:
    0.865, against Black-Scholes' 86.7 per unit of volatility), so half-spread / vega is in
    points, and `spread` is in decimal volatility. Hence the /100. 9 Oct 2026: it was missing,
    which charged every row 100 times its cost; the block had never run (the live panel is
    under 40 days), so nothing was ever printed from it."""
    v, b, a = rec["vega"], rec["bid"], rec["ask"]
    if not v or b is None or a is None or v <= 0: return None
    return rec["spread"] - fraction * ((a - b) / 2.0) / v / 100.0


# ------------------------------------------------------------------- reports
def daily_means(panel):
    by = {}
    for r in panel: by.setdefault(r["date"], []).append(r["spread"])
    return [(d, mean(by[d])) for d in sorted(by)]


def report(panel):
    vp = 100.0                                    # report in volatility points
    dm = daily_means(panel)
    days = [d for d, _ in dm]; xs = [v * vp for _, v in dm]
    avg_dte = mean([r["dte"] for r in panel])
    win_td = max(2, int(round(avg_dte * 252 / 365)))
    lag = 2 * win_td

    print("=" * 74); print("VOLATILITY RISK PREMIUM  (iv - realized, volatility points)")
    print("=" * 74)
    ntk = len({r["symbol"] for r in panel})
    print(f"rows {len(panel)}   tickers {ntk}   "
          f"days {len(days)}   mean dte {avg_dte:.1f}")
    print(f"\n~T/21 independent episodes is the real sample size: "
          f"about {max(1,len(days)//max(NONOVERLAP_STRIDE,win_td))} draw(s) of the market factor.\n")

    print("-- (1) PRIMARY: daily cross-sectional mean, Newey-West "
          f"lag {lag} (2x {win_td} trading days)")
    mu, se, t, p = newey_west(xs, lag)
    print(f"   mean {mu:+.3f} vol pts   se {se:.3f}   t {t:+.2f}   p {p:.4f}")
    print(f"   fixed-b p (Kiefer-Vogelsang, b = {min(lag, len(xs) - 1) / max(len(xs), 1):.2f}, simulated): "
          f"{fixed_b_pvalue(t, len(xs), lag):.4f}   - robustness beside p, 8 Oct 2026")
    print("   Over-rejects ~5x even so (23.5% at a nominal 5%, --simulate). Treat p as a LOWER bound on the true p.")

    stride = max(NONOVERLAP_STRIDE, win_td)   # never shorter than the window itself
    # 9 Oct 2026: this line printed `stride` before assigning it - an UnboundLocalError the
    # first time report() ran, which would have been the live panel's 40-day reading (~11 Nov).
    print(f"\n-- (2) CONFIRMATORY: every {stride}th trading day only (the honest test)")
    sub = xs[::stride]
    mu2, se2, t2, p2 = plain_t(sub)
    print(f"   n {len(sub)} of {len(xs)} days   mean {mu2:+.3f}   t {t2:+.2f}   p {p2:.4f}"
          if len(sub) > 1 else f"   n {len(sub)} - not enough independent episodes yet")

    print("\n-- (3) DESCRIPTIVE: sign test on non-overlapping episodes")
    pos, n, p3 = sign_test(sub)
    print(f"   {pos}/{n} positive   p {p3:.4f}" if n else "   not enough episodes")

    print("\n-- BY GROUP (daily cross-sectional mean within group, Newey-West)")
    print(f"   {'group':14s} {'rows':>6s} {'mean':>9s} {'t':>7s} {'p':>8s}")
    for g in ("index ETF", "sector ETF", "non-equity", "single name"):
        sel = [r for r in panel if r["group"] == g]
        if not sel: continue
        gd = daily_means(sel); gx = [v * vp for _, v in gd]
        m_, s_, t_, p_ = newey_west(gx, lag)
        print(f"   {g:14s} {len(sel):6d} {m_:+9.3f} {t_:+7.2f} {p_:8.4f}")
    idx = [r for r in panel if r["group"] == "index ETF"]
    sn = [r for r in panel if r["group"] == "single name"]
    if idx and sn:
        di = mean([v for _, v in daily_means(idx)]) * vp
        ds = mean([v for _, v in daily_means(sn)]) * vp
        print(f"\n   index minus single-name: {di-ds:+.3f} vol pts "
              f"(literature: ~3.3 vs ~1.5, so expect ~+1.8)")

    print("\n-- COSTS (half-spread converted to vol points via vega)")
    for label, frac in (("mid (no cost)", 0.0), ("25% of quoted spread", 0.25),
                        ("full quoted spread", 1.0)):
        vals = [c for c in (cost_adjusted(r, frac) for r in panel) if c is not None]
        if not vals: print(f"   {label:22s} n/a"); continue
        byd = {}
        for r, c in zip(panel, (cost_adjusted(r, frac) for r in panel)):
            if c is not None: byd.setdefault(r["date"], []).append(c)
        series = [mean(byd[d]) * vp for d in sorted(byd)]
        m_, s_, t_, p_ = newey_west(series, lag)
        print(f"   {label:22s} {m_:+7.3f} vol pts   t {t_:+6.2f}   p {p_:.4f}")

    # ---- the market factor, measured and removed ----
    dmv = [(d, v) for d, v in dm if any(r["date"] == d and r.get("vix") for r in panel)]
    if dmv:
        vix_by_day, ms_by_day = {}, {}
        for r in panel:
            if r.get("vix"): vix_by_day[r["date"]] = r["vix"]
            if r.get("mkt_slope") is not None: ms_by_day[r["date"]] = r["mkt_slope"]
        days_v = [d for d, _ in dm if d in vix_by_day]
        if len(days_v) >= 6:
            y = [dict(dm)[d] * vp for d in days_v]
            x = [vix_by_day[d] for d in days_v]
            xb, yb = mean(x), mean(y)
            sxx = sum((v - xb) ** 2 for v in x)
            beta = (sum((x[i] - xb) * (y[i] - yb) for i in range(len(x))) / sxx) if sxx else 0.0
            alpha = yb - beta * xb
            resid = [y[i] - (alpha + beta * x[i]) for i in range(len(x))]
            sy = sqrt(sum((v - yb) ** 2 for v in y) / max(len(y) - 1, 1))
            sr = sqrt(sum(v * v for v in resid) / max(len(resid) - 2, 1))
            r2 = max(0.0, 1 - (sr * sr) / (sy * sy)) if sy > 0 else float("nan")
            print("\n-- MARKET FACTOR (Cboe VIX, free; section 4.2a names this as the confound)")
            print(f"   VIX over the sample: {min(x):.2f} to {max(x):.2f}, mean {xb:.2f}")
            print(f"   daily mean spread on VIX level:  beta {beta:+.3f} vol pts per VIX pt, "
                  f"R^2 {r2:.2f}")
            print(f"   -> {100*r2:.0f}% of the day-to-day swing in the premium is the market,")
            print(f"      not the individual names.")
            mr, sr_, tr, pr = newey_west([v + yb for v in resid], lag)
            # 24 Dec 2026: this printed "premium AFTER removing the market factor ... if it survives, it is not just beta".
            # The fit has an intercept, so its mean IS the raw mean of these days, whatever the data: no such claim follows.
            print(f"   with VIX's part of the daily swing taken out: the same mean {mr:+.3f} vol pts  "
                  f"t {tr:+.2f}  p {pr:.4f}")
            print("   (Only the error bar can change: the fit has an intercept. It says how much of the noise is the")
            print("    market, never that the premium is separate from it.)")
        if ms_by_day:
            inv = sum(1 for d in ms_by_day if ms_by_day[d] < 0)
            print(f"\n   market term structure inverted (VIX3M < VIX9D) on "
                  f"{inv}/{len(ms_by_day)} days - a stressed or event-driven tape")

    # ---- each ticker's own curve shape ----
    sl = [r for r in panel if r.get("slope") is not None]
    if sl:
        print("\n-- TERM STRUCTURE (the ticker's own curve, from the far leg)")
        invr = [r for r in sl if r["slope"] < 0]
        print(f"   rows with a usable slope: {len(sl)}/{len(panel)}   inverted: {len(invr)}")
        for label, sel in (("inverted curve", invr), ("upward curve", [r for r in sl if r["slope"] >= 0])):
            if not sel: continue
            byd = {}
            for r in sel: byd.setdefault(r["date"], []).append(r["spread"])
            v = [mean(byd[d]) * vp for d in sorted(byd)]
            m_, s_, t_, p_ = newey_west(v, lag)
            print(f"   {label:16s} n {len(sel):5d}   premium {m_:+7.3f} vol pts   t {t_:+6.2f}")
        print("   An inverted curve means near-term uncertainty exceeds longer-term -")
        print("   the signature of an event dated inside the near leg. If the premium")
        print("   differs across these two groups, that is the event effect.")
        bench = [r for r in sl if r.get("bench")]
        if bench:
            print(f"\n   matched Cboe benchmarks available on {len(bench)} rows "
                  f"({', '.join(sorted({r['symbol']+'/'+r['bench_name'] for r in bench}))})")

    print("\n-- SANITY (section 4.4)")
    print("   expect roughly +2 to +4 vol pts for equity index ETFs, +1 to +2 single names.")
    print("   far outside that band means a regime effect in a short sample, or a bug:")
    print("   check annualisation and dividend handling first.")
    print("\n   A null result is a real result. Carr & Wu find the single-stock premium")
    print("   significant for only 21 of 35 stocks, so a null there matches published work.")


# ---------------------------------------------------------------- validation
def simulate(reps=400, n_tickers=109, T=120, H=21, rho=0.0, seed=1):
    """Validate the three tests under a TRUE NULL.

    Construction: each ticker has a constant true vol sigma_i, and iv is set to
    sigma_i exactly - a perfect forecast, so the true premium is zero by
    construction. realized is the sample vol over the forward window, so the
    spread is pure estimation error. Consecutive windows overlap by H-1 days,
    which is the whole point: that is what breaks the pooled test.
    """
    rng = random.Random(seed)
    rej = {"pooled": 0, "per-ticker": 0, "newey-west": 0, "non-overlap": 0}
    sig = [0.10 + 0.60 * (i / n_tickers) for i in range(n_tickers)]
    for _ in range(reps):
        # daily returns with an optional common market factor
        mkt = [rng.gauss(0, 1) for _ in range(T + H + 1)]
        rets = []
        for i in range(n_tickers):
            sd = sig[i] / sqrt(TRADING_DAYS)
            rets.append([sd * (sqrt(rho) * mkt[t] + sqrt(1 - rho) * rng.gauss(0, 1))
                         for t in range(T + H + 1)])
        pooled, by_day, by_tkr = [], {}, {}
        for t in range(T):
            for i in range(n_tickers):
                rv = realized_vol(rets[i][t:t + H])
                sp = (sig[i] - rv) * 100.0
                pooled.append(sp)
                by_day.setdefault(t, []).append(sp)
                by_tkr.setdefault(i, []).append(sp)
        if plain_t(pooled)[3] < 0.05: rej["pooled"] += 1
        if plain_t([mean(v) for v in by_tkr.values()])[3] < 0.05: rej["per-ticker"] += 1
        dm = [mean(by_day[t]) for t in range(T)]
        if newey_west(dm, 2 * H)[3] < 0.05: rej["newey-west"] += 1
        sub = dm[::H]          # stride == window length => strictly non-overlapping
        if len(sub) > 1 and plain_t(sub)[3] < 0.05: rej["non-overlap"] += 1
    return {k: 100.0 * v / reps for k, v in rej.items()}


# --- H4 / surface-level null, calibrated on the 14-15 September 2026 pair -------
# 998 hedged runs, 8 underlyings, ~125 contracts each. Decomposing the scaled
# hedged gain in basis points of spot:
#     within an underlying-day, sd = 16.30bp      (contract noise)
#     between underlyings,      sd =  3.83bp      (the shared underlying-day shock)
# The second is var(the 8 means) minus var(contracts)/125, so it is the variance
# component and not the raw spread of the means. Intraclass correlation 0.052.
SURF_SD_CONTRACT = 16.30
SURF_SD_UNDERLYING = 3.83
SURF_UNDERLYINGS = 8
SURF_CONTRACTS = 125


def simulate_surface(reps=400, days=1, rho_market=0.0, effect=0.0, contrast=0.0,
                     n_underlyings=SURF_UNDERLYINGS, n_contracts=SURF_CONTRACTS,
                     seed=7):
    """H4's accept criteria under a true null, or against a stated true effect.

    CONSTRUCTION. A delta-hedged gain is mean zero unless `effect` is set. Every
    contract on one underlying on one day shares that underlying's shock, which is
    the dependence HANDOFF 14.3 names and the exact reason `hedged.py`'s pooled t
    is descriptive rather than a test. `rho_market` is how much of that shock is
    common to every underlying on the same day; one day-pair cannot estimate it,
    so it is swept rather than assumed.

    `effect` is a true mean hedged gain in basis points applied to every contract,
    which is what H4a claims. `contrast` is a true difference between the top and
    bottom volume tercile, which is what H4c claims; it is applied within each
    underlying-day so the shared shock cancels out of it exactly, as it does in
    the real contrast.

    Only the sufficient statistics are drawn - each tercile's mean, which given the
    underlying's shock is independent of the others - rather than every contract.
    That is exact for every test reported here and is what makes 40 days tractable.
    """
    rng = random.Random(seed)
    tau, sc = SURF_SD_UNDERLYING, SURF_SD_CONTRACT
    se_group = sc / sqrt(n_contracts / 3.0)
    sd_total = sqrt(tau * tau + sc * sc)
    n_all = days * n_underlyings * n_contracts
    rej = {"pooled": 0, "underlying-day": 0, "date": 0, "contrast": 0}

    for _ in range(reps):
        day_means, ud_means, contrasts = [], [], []
        for _d in range(days):
            mkt = rng.gauss(0, 1)
            todays = []
            for _i in range(n_underlyings):
                u = sqrt(rho_market) * mkt + sqrt(1 - rho_market) * rng.gauss(0, 1)
                shock = tau * u
                # three tercile means; the contrast is applied low-to-high
                g = [shock + effect + rng.gauss(0, se_group) for _ in range(3)]
                g[0] -= contrast / 2.0
                g[2] += contrast / 2.0
                m = sum(g) / 3.0
                todays.append(m)
                ud_means.append(m)
                contrasts.append(g[2] - g[0])
            day_means.append(sum(todays) / len(todays))

        # (1) what hedged.py prints: every contract treated as an observation
        pooled_mean = sum(ud_means) / len(ud_means)
        if abs(pooled_mean) / (sd_total / sqrt(n_all)) > 1.96:
            rej["pooled"] += 1
        # (2) one observation per underlying-day
        if len(ud_means) > 1 and plain_t(ud_means)[3] < 0.05:
            rej["underlying-day"] += 1
        # (3) one observation per date: HANDOFF 14.3's unit for a LEVEL claim
        if len(day_means) > 1 and plain_t(day_means)[3] < 0.05:
            rej["date"] += 1
        # (4) the tercile contrast, which is within-date and immune to the shock
        if len(contrasts) > 1 and plain_t(contrasts)[3] < 0.05:
            rej["contrast"] += 1

    return {k: 100.0 * v / reps for k, v in rej.items()}


def min_detectable(kind, days, reps=300, power=80.0, hi=12.0, rho_market=0.3):
    """Smallest true effect the test finds `power`% of the time, by bisection."""
    lo = 0.0
    key = "date" if kind == "level" else "contrast"
    for _ in range(12):
        mid = (lo + hi) / 2
        kw = {"effect": mid} if kind == "level" else {"contrast": mid}
        r = simulate_surface(reps=reps, days=days, rho_market=rho_market,
                             seed=11, **kw)
        if r[key] < power:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def report_simulate_surface():
    """Print what H4's tests do under a true null, and what 40 days can detect."""
    print("H4 / surface: what the accept criteria do when there is NOTHING there.")
    print()
    print("Calibrated on the 14-15 September 2026 pair, 998 runs, 8 underlyings:")
    print(f"  contract noise within an underlying-day   sd = {SURF_SD_CONTRACT:.2f}bp")
    print(f"  the shared underlying-day shock           sd = {SURF_SD_UNDERLYING:.2f}bp")
    print("  intraclass correlation 0.052, so ~125 contracts on one underlying")
    print("  carry about as much information as 17 independent ones.")
    print()
    print("A hedged gain is mean zero by construction below. Every rejection is false.")
    print("rho is how much of a day's shock is common to all 8 underlyings; one")
    print("day-pair cannot estimate it, so it is swept.\n")

    for rho in (0.0, 0.3):
        print(f"-- rho_market = {rho}   (400 replications, nominal 5%)")
        print(f"   {'day pairs':>10}{'pooled':>10}{'per u-day':>11}"
              f"{'per date':>10}{'contrast':>10}")
        for d in (1, 5, 20, 40):
            r = simulate_surface(reps=400, days=d, rho_market=rho)
            dt = f"{r['date']:.1f}%" if d > 1 else "n/a"
            print(f"   {d:>10}{r['pooled']:>9.1f}%{r['underlying-day']:>10.1f}%"
                  f"{dt:>10}{r['contrast']:>9.1f}%")
        print()

    print("Read that as: the pooled t over contracts is not a test and never becomes")
    print("one - more days make it worse, not better, because they add correlated")
    print("rows rather than independent ones. Clustering on date is honest for a")
    print("LEVEL claim (H4a). The tercile CONTRAST (H4c) is honest at any length,")
    print("because the shared shock cancels inside a difference taken within a day.")
    print()

    print("-- smallest true effect found 80% of the time (rho=0.3)")
    print(f"   {'day pairs':>10}{'H4a level':>14}{'H4c contrast':>16}")
    for d in (5, 20, 40, 60):
        print(f"   {d:>10}{min_detectable('level', d):>12.2f}bp"
              f"{min_detectable('contrast', d):>14.2f}bp")
    print()
    print("-- the same at 40 day pairs, against the one number that is assumed")
    print(f"   {'rho_market':>11}{'H4a level':>14}{'H4c contrast':>16}")
    for rho in (0.0, 0.3, 0.6, 0.9):
        print(f"   {rho:>11.1f}{min_detectable('level', 40, rho_market=rho):>12.2f}bp"
              f"{min_detectable('contrast', 40, rho_market=rho):>14.2f}bp")
    print()
    print("   For scale, the first run measured +2.21bp pooled, +2.31bp as the mean")
    print("   of the 8 underlyings, and a low-minus-high tercile spread of 4.19bp -")
    print("   all on a single overnight period, none of them a test.")
    print()
    print("   So 40 day pairs is not hopeless for either claim, which is worth knowing")
    print("   before spending them. A level effect the size of the one observed would")
    print("   be found most of the time; a level effect half that size would not, and")
    print("   the answer degrades as the market factor rises, which is the quantity")
    print("   this sample cannot yet measure. The contrast is the cheaper claim by a")
    print("   factor of about two and is almost untouched by rho, because the shared")
    print("   shock cancels inside a within-day difference.")
    print()
    print("   All of this is for runs ONE day long (14-15 Sep 2026). Runs that last several")
    print("   days overlap, and the date row then fails: python tools/h4_overlap.py (23 Dec 2026).")
    print()
    print("   Nothing here adjusts a registered threshold. It says what the existing")
    print("   thresholds can and cannot deliver at a given sample length.")


def status():
    rows = load_rows()
    days = sorted({r["date"] for r in rows})
    print(f"trading days collected : {len(days)}  ({days[0]} -> {days[-1]})")
    print(f"rows                   : {len(rows)}")
    print(f"columns                : {len(rows[0])}")
    need = MIN_DAYS_FOR_ANALYSIS - len(days)
    if need > 0:
        print(f"\nNOT READY: {need} more trading days (~{round(need*7/5)} calendar days).")
        print(f"Independent episodes at that point: ~{MIN_DAYS_FOR_ANALYSIS//NONOVERLAP_STRIDE}.")
        print("Run `python analyze.py --simulate` meanwhile - it validates the")
        print("statistics under a true null and needs no market data.")
    else:
        # 24 Dec 2026: this said "READY: run python analyze.py". 40 days was only ever the least the code needs.
        print(f"\nEnough days for the code, not for a conclusion: about {len(days) // NONOVERLAP_STRIDE} independent episodes.")
        print("The premium's level is reported from the ten-year Cboe sample; no file registers a test of this panel's.")


def main():
    a = sys.argv[1:]
    if "--status" in a: return status()
    if "--simulate" in a and "--simulate-surface" not in a:
        reps = 400
        print("Validating the three tests under a TRUE NULL (premium = 0 by construction).")
        print("Section 4.2(a) predicts the pooled test rejects most of the time and the")
        print("non-overlapping test sits near its nominal 5%.\n")
        for label, rho in (("no market factor", 0.0), ("with market factor (rho=0.5)", 0.5)):
            r = simulate(reps=reps, rho=rho)
            print(f"-- {label}   ({reps} replications, nominal 5%)")
            for k in ("pooled", "per-ticker", "newey-west", "non-overlap"):
                flag = "  <-- honest" if k == "non-overlap" else ""
                print(f"     {k:12s} rejects {r[k]:5.1f}% of the time{flag}")
            print()
        return
    if "--simulate-surface" in a:
        return report_simulate_surface()
    rows = load_rows()
    days = sorted({r["date"] for r in rows})
    if "--force" not in a:            # 24 Dec 2026: it was "too few days" only, so from November a plain run was a first look
        status()
        sys.exit("\nRefusing to run: this panel's premium is not a registered analysis (CLAUDE.md, hard stop 3). Register what "
                 "it would test first; --force is for that run.")
    syms = sorted({r["symbol"] for r in rows})
    start = date.fromisoformat(days[0]) - timedelta(days=5)
    end = date.today()
    print(f"fetching daily closes for {len(syms)} symbols, {start} -> {end}")
    closes = fetch_closes(syms, start, end)
    print("fetching the market volatility term structure from Cboe (free, no key)")
    try:
        vol = fetch_market_vol()
    except Exception as e:
        print(f"  Cboe fetch failed ({e}) - continuing without the market factor")
        vol = {}
    panel, dropped = build_panel(rows, closes, vol)
    print(f"\nusable rows: {len(panel)} of {len(rows)}")
    for k, v in dropped.items():
        if v: print(f"  dropped, {k}: {v}")
    if not panel: sys.exit("Nothing analysable yet.")
    report(panel)


if __name__ == "__main__":
    main()
