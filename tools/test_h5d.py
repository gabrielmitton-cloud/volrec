"""Known-answer tests for H5d's reader (tools/h5d_reader.py). Made-up surfaces only: no network, no recorded file. The rows
copy the real layout of data/surface.csv and data/surface_wide.csv (their own columns, text numbers, a call and a put at every
strike, a missing bid written 0 and its mid at half the ask); every number in them is invented.

  python tools/test_h5d.py
"""
import contextlib
import hashlib
import io
import math
import random
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

R = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(R), str(R / "tools")]
import h3_scorer                 # noqa: E402
import h5d_reader as h           # noqa: E402
import modelfree                 # noqa: E402

fails = []


def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if not cond:
        fails.append(name)


def refuses(fn, *words):
    """True when fn() stops with a message holding every one of `words`."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            fn()
    except SystemExit as e:
        return all(w in str(e) for w in words)
    return False


# ---------------- a made-up day in the recorded files' layout ----------------
COLS = ("date,symbol,spot,quote_time,expiration,dte,type,strike,moneyness,option_symbol,bid,ask,mid,volume,open_interest,"
        "open_interest_date,iv,delta,gamma,theta,vega,rho").split(",")
RATE = 0.0391
INNER = [70 + 1.5 * i for i in range(41)]                                  # inside 30% of a spot of 100
LOW, HIGH = [42 + 4.0 * i for i in range(7)], [134 + 4.0 * i for i in range(7)]


def bs(kind, s, k, t, sig):
    n = lambda x: 0.5 * math.erfc(-x / math.sqrt(2))      # noqa: E731
    d1 = (math.log(s / k) + (RATE + sig * sig / 2) * t) / (sig * math.sqrt(t))
    d2 = d1 - sig * math.sqrt(t)
    c = s * n(d1) - k * math.exp(-RATE * t) * n(d2)
    return c if kind == "C" else c - s + k * math.exp(-RATE * t)


def rows_for(day, sym, strikes, empty=(), sig=0.5, dtes=(25, 32), blank="0"):
    """One name's recorded rows. `empty` holds the (type, strike) pairs with no bid, on every expiry: out of the money the ask
    is a 0.40 stub, in the money it is near the contract's worth; the mid is half the ask, as the recorder writes it."""
    out = []
    for dte in dtes:
        exp = (date.fromisoformat(day) + timedelta(days=dte)).isoformat()
        for k in strikes:
            for kind in "CP":
                mid = max(0.02, round(bs(kind, 100.0, k, dte / 365, sig), 2))
                bid, ask = f"{max(0.01, mid - 0.01):.2f}", f"{mid + 0.01:.2f}"
                if (kind, k) in empty:
                    a = 0.4 if (kind == "P") == (k < 100) else round(mid + 0.01, 2)
                    bid, ask, mid = blank, f"{a}", round(a / 2, 4)
                row = dict.fromkeys(COLS, "")
                row.update(date=day, symbol=sym, spot="100.0", quote_time=f"{day}T18:40:12.345678901Z", expiration=exp,
                           dte=str(dte), type=kind, strike=f"{k}", moneyness=f"{k / 100:.6f}",
                           option_symbol=f"{sym}{exp[2:].replace('-', '')}{kind}{int(k * 1000):08d}", bid=bid, ask=ask, mid=f"{mid}")
                out.append(row)
    return out


def name_day(day, sym, puts=0, calls=0, itm=0, **kw):
    """(inner rows, wide rows): the outermost `puts` puts and `calls` calls have no bid, and `itm` in-the-money calls."""
    empty = {("P", k) for k in LOW[:puts]} | {("C", k) for k in HIGH[len(HIGH) - calls:]} | {("C", k) for k in LOW[:itm]}
    return rows_for(day, sym, INNER), rows_for(day, sym, LOW + HIGH, empty, **kw)


def est(rows):
    return modelfree.model_free_30d(rows, RATE)[0]


def flat(rows):
    """The rows as (day, name, count, inflation), for comparing two readings."""
    return [(q["day"], q["name"], q["empty"], round(q["inflation"], 9)) for q in rows]


def rows(*cells):
    return [{"day": d, "name": n, "empty": x, "inflation": y, "shown": x} for d, n, x, y in cells]


print("=== what the registration and the log fix ===")
check("the window runs from Fri 18 Sep, the registration's start, to Wed 11 Nov 2026, the end Gabriel named",
      h.WINDOW == ("2026-09-18", "2026-11-11"))
check("ten underlying-days at least, under 0.05 points with no empty bid, and H3's scorer's own 5% level",
      (h.MIN_DAYS, h.FLAT, h.ALPHA) == (10, 0.05, h3_scorer.ALPHA) and h3_scorer.ALPHA == 0.05)

print("\n=== one underlying-day: the count and the inflation ===")
inner, outer = name_day("2026-09-21", "USO", puts=3, calls=2, itm=2)
got, out = h.readings(inner, outer, RATE)
check("three puts and two calls with no bid, on both expiries, count ten; in-the-money calls with no bid do not",
      len(got) == 1 and got[0]["empty"] == 10 and got[0]["shown"] == 14 and not out)
kept = [x for x in outer if x["bid"] != "0" or (x["type"] == "C") == (float(x["strike"]) < 100)]
want = est(inner + outer) - est(inner + kept)
check(f"inflation is the estimate with the empty wings in it less the estimate without them ({want:+.3f} points)",
      want > 0.5 and abs(got[0]["inflation"] - want) < 1e-9)
none = h.readings(*name_day("2026-09-21", "USO"), RATE)[0]
check("no empty bid: a count of nought and no inflation at all", none[0]["empty"] == 0 and abs(none[0]["inflation"]) < 1e-9)
check("a bid written 0, 0.0 or left blank is an empty one; a cent is a bid",
      all(h.readings(*name_day("2026-09-21", "USO", puts=2, blank=b), RATE)[0][0]["empty"] == n
          for b, n in (("0", 4), ("0.0", 4), ("", 4), ("0.01", 0))))

print("\n=== which underlying-days count ===")
surface, wide = [], []
for day, sym in (("2026-09-17", "USO"), ("2026-09-18", "USO"), ("2026-09-18", "TSLA"), ("2026-09-28", "USO"),
                 ("2026-11-11", "USO"), ("2026-11-12", "USO")):
    a, b = name_day(day, sym, puts=2)
    surface, wide = surface + a, wide + b
got, out = h.readings(surface, wide, RATE)
check("18 Sep and 11 Nov are in; the day before and the day after are not",
      [(q["day"], q["name"]) for q in got] == [("2026-09-18", "TSLA"), ("2026-09-18", "USO"), ("2026-11-11", "USO")])
check("28 Sep, recorded after the close, is left out by name", out == [("2026-09-28", "USO", "recorded after the close")])
check("the files' row order changes nothing", flat(h.readings(surface[::-1], wide[::-1], RATE)[0]) == flat(got))
a1, b1 = name_day("2026-09-21", "QQQ", puts=2)
a2, b2 = name_day("2026-09-22", "QQQ", puts=2)
a3, b3 = name_day("2026-09-23", "QQQ", puts=2)
got, out = h.readings(a1 + [x for x in a2 if 97 < float(x["strike"]) < 100], [x for x in b1 if x["dte"] == "25"]
                      + [x for x in b2 if x["dte"] == "99"] + b3, RATE)
check("a leg the wide rows do not cover, and a day with no rows inside the band, are left out by name",
      not got and out == [("2026-09-21", "QQQ", "a leg has no wide rows"), ("2026-09-23", "QQQ", "no rows inside the band")])
got, out = h.readings([x for x in a2 if 97 < float(x["strike"]) < 100], b2, RATE)
check("too few strikes for an estimate: left out by name, never filled", not got and out == [("2026-09-22", "QQQ", "no estimate")])

print("\n=== the registered test, worked by hand ===")
# Two names on three dates. The gaps between the names are (2, 1), (4, 3) and (2, 2) in (count, inflation), so the slope is
# (2 + 12 + 4) / (4 + 16 + 4) = 0.75; the dates' scores are -0.5, 0 and 0.5; CR1 is 3/2 x 5/4; the standard error is
# sqrt(1.875 x 0.5) / 12 = 0.0806872, t = 9.2952, and with 2 degrees of freedom p = (1 - t / sqrt(t^2 + 2)) / 2 = 0.005688.
base = rows(("d1", "A", 0, 0.0), ("d1", "B", 2, 1.0), ("d2", "A", 0, 5.0), ("d2", "B", 4, 8.0), ("d3", "A", 1, 0.0), ("d3", "B", 3, 2.0))
s = h.slope(base)
check(f"slope 0.75, t 9.2952, one-sided p 0.0057, on six readings and three dates ({s['b']:.4f}, {s['t']:.4f}, {s['p']:.6f})",
      abs(s["b"] - 0.75) < 1e-12 and abs(s["t"] - 9.2952) < 5e-5 and abs(s["p"] - 0.005688) < 5e-7 and (s["n"], s["days"]) == (6, 3))
moved = [dict(q, empty=q["empty"] + 50 * (q["day"] == "d1"), inflation=q["inflation"] + 100 * (q["day"] == "d2")) for q in base]
m = h.slope(moved)
check("each date's average is taken out of both: a whole date moved up or along changes nothing",
      abs(m["b"] - s["b"]) < 1e-9 and abs(m["t"] - s["t"]) < 1e-6)
one = h.slope(base + rows(("d4", "A", 9, 0.0)))
check("a date with one name says nothing and is not counted as a date", (one["b"], one["t"], one["days"], one["n"]) == (s["b"], s["t"], 3, 6))
back = h.slope([dict(q, inflation=-q["inflation"]) for q in base])
check("a slope the other way has a one-sided p near 1", abs(back["p"] - (1 - s["p"])) < 1e-9)
# The same scores, -0.5, 0 and 0.5, with lag 2 (1.3 x sqrt(3), rounded down): 0.5 + 2 x 1/3 x (-0.25) = 1/3, so t = 0.75 x 12 / sqrt(1/3)
w = h.neighbours(base)
check(f"allowing for neighbouring days: t 15.5885 at lag 2, by hand ({w['t']:.4f})", abs(w["t"] - 15.5885) < 5e-5 and w["lag"] == 2)
inside = h.slope(rows(("d1", "A", 1, 10.0), ("d2", "A", 3, 11.0), ("d3", "A", 5, 15.0), ("d1", "B", 9, 1.0), ("d2", "B", 9, 1.0), ("d3", "C", 4, 9.0)),
                 "name")
check("within a name: against its own average (1.25 by hand), a name seen once left out", abs(inside["b"] - 1.25) < 1e-12 and inside["n"] == 5)

print("\n=== the verdict ===")


def panel(days=20, per=0.5, noise=0.02, quiet=0.0, names=("A", "B", "C")):
    """A has no empty bid, B one or two, C ten to fourteen; inflation is `per` points for each, and noise."""
    rng, cells = random.Random(7), []
    for i in range(days):
        for k, n in enumerate(names):
            x = (0, 1 + i % 2, 10 + i % 5)[k]
            cells.append((f"d{i:02d}", n, x, per * x + rng.gauss(0, noise) if x else quiet))
    return rows(*cells)


v = h.judge(panel())
check("a clear slope and nothing without empty bids: H5d HOLDS, and so do both halves",
      (v["whole"], v["first"], v["second"]) == ("HOLDS", "HOLDS", "HOLDS") and v["free"] == 20)
v = h.judge(panel(per=0.0))
check("no slope: H5d FAILS on its first half alone", (v["whole"], v["first"], v["second"]) == ("FAILS", "FAILS", "HOLDS"))
v = h.judge(panel(per=0.02, noise=3.0))
check(f"a slope the test cannot tell from nought FAILS, though it is above it ({v['slope']['b']:+.3f}, p {v['slope']['p']:.2f})",
      v["slope"]["b"] > 0 and v["slope"]["p"] >= 0.05 and v["first"] == v["whole"] == "FAILS")
v = h.judge(panel(quiet=0.049))
check("0.049 points with no empty bid is under 0.05", v["second"] == v["whole"] == "HOLDS")
v = h.judge(panel()[:-3] + rows(("d99", "A", 0, 0.05), ("d99", "B", 1, 0.5), ("d99", "C", 10, 5.0)))
check("one underlying-day at exactly 0.05 is not under it: the second half FAILS, and H5d with it",
      (v["whole"], v["first"], v["second"]) == ("FAILS", "HOLDS", "FAILS") and v["most"] == 0.05)
v = h.judge([q for q in panel() if q["name"] != "A"])
check("with no underlying-day free of empty bids the second half is NOT MEASURED, and neither is H5d",
      (v["whole"], v["first"], v["second"]) == ("NOT MEASURED", "HOLDS", "NOT MEASURED"))
v = h.judge([q for q in panel(per=0.0) if q["name"] != "A"])
check("unless the first half has failed, which settles it", (v["whole"], v["second"]) == ("FAILS", "NOT MEASURED"))
check("nine underlying-days are NOT MEASURED, whatever they say; twelve are judged",
      h.judge(panel(days=3))["whole"] == "NOT MEASURED" and h.judge(panel(days=4))["whole"] == "HOLDS")
v = h.judge([dict(q, empty=3) for q in panel()])
check("a count that never differs within a date has no slope: UNSCORED, never HOLDS", v["first"] == "UNSCORED" and v["whole"] == "NOT MEASURED")

print("\n=== held to the report the registration names ===")
DAYS = [d for d in (date(2026, 9, 18) + timedelta(days=i) for i in range(18)) if d.weekday() < 5 and d.isoformat() != "2026-09-28"]
surface, wide = [], []
for i, d in enumerate(DAYS):
    for sym, p, c, itm in (("USO", 3 + i % 4, 1 + i % 3, i % 2), ("NVDA", i % 2, 0, 0), ("TSLA", 0, 0, 0)):
        a, b = name_day(d.isoformat(), sym, p, c, itm)
        surface, wide = surface + a, wide + b
got, out = h.readings(surface, wide, RATE)
check(f"{len(DAYS)} dates and three names, all counted ({len(got)})", len(DAYS) == 11 and len(got) == 33 and not out)
check("every made-up underlying-day agrees with modelfree.py --wide's two columns and its 0-bid count",
      h.held_to_report(surface, wide, RATE, got) is None)
was = modelfree.wide_lift_report


def tampered(swap):
    def report(*a):
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            was(*a)
        print(swap(text.getvalue()))
    modelfree.wide_lift_report = report
    try:
        return refuses(lambda: h.held_to_report(surface, wide, RATE, got), "2026-09-22", "USO", "nothing is shown")
    finally:
        modelfree.wide_lift_report = was


text = io.StringIO()
with contextlib.redirect_stdout(text):
    was(surface, wide, RATE, set())
line = next(ln for ln in text.getvalue().splitlines() if ln.strip().startswith("2026-09-22  USO"))
cell = line.split()
check("a printed column two hundredths away is refused, by date and name",
      tampered(lambda t: t.replace(line, line.replace(cell[4], f"{float(cell[4]) + 0.02:+.2f}"))))
check("an underlying-day missing from the report is refused", tampered(lambda t: t.replace(line + "\n", "")))
check("a different count of empty bids is refused",
      tampered(lambda t: t.replace(line, line.replace(f"{cell[7]:>6}  ", f"{int(cell[7]) + 1:>6}  "))))

print("\n=== the whole run, on made-up data ===")
text = h.report(surface, wide, RATE)
dbar = {d: [sum(q[k] for q in got if q["day"] == d) / 3 for k in ("empty", "inflation")] for d in {q["day"] for q in got}}
num = sum((q["empty"] - dbar[q["day"]][0]) * (q["inflation"] - dbar[q["day"]][1]) for q in got)
b = num / sum((q["empty"] - dbar[q["day"]][0]) ** 2 for q in got)
quiet = [q["inflation"] for q in got if q["empty"] == 0]
check(f"the first half's slope is the one worked out here ({b:+.3f}), with its underlying-days and dates",
      f"**HOLDS**: each empty wing bid goes with {b:+.3f} points" in text and "33 underlying-days on 11 dates" in text)
check("the second half counts the underlying-days with no empty bid and gives their largest and smallest inflation",
      f"{len(quiet)} underlying-days had no empty wing bid" in text and len(quiet) == 17
      and f"largest inflation was {max(quiet):+.3f}" in text and "**H5d HOLDS.**" in text)
check("it says it is a late reading whose end was named after the data", "late reading" in text and "named on 25 Dec 2026, after the data" in text)
less = h.slope([q for q in got if q["day"] != "2026-09-18"])
check("beside it: without 18 Sep, the day seen before H5 was written", f"without 18 Sep, {less['b']:+.3f}" in text)
alone = {n: h.slope([q for q in got if q["name"] != n]) for n in ("NVDA", "TSLA", "USO")}
check("beside it: every name left out in turn, each with its own p",
      all(f"{n} {alone[n]['b']:+.3f} (p {h.p_text(alone[n]['p'])})" in text for n in alone))
check("beside it: within each name, and allowing for neighbouring days",
      f"within each name, {h.slope(got, 'name')['b']:+.3f}" in text and f"t {h.neighbours(got)['t']:.2f}" in text)
uso = [q for q in got if q["name"] == "USO"]
check("each name's days, average count and average inflation are given",
      f"USO {len(uso)} days, {sum(q['empty'] for q in uso) / len(uso):.1f} empty, {sum(q['inflation'] for q in uso) / len(uso):+.2f}" in text)
check("it says on how many underlying-days the report's own 0-bid column differs, because it counts in-the-money ones",
      f"differs on {sum(q['shown'] != q['empty'] for q in got)} of 33" in text and sum(q["shown"] != q["empty"] for q in got) == 5)
counts = h.counts(surface, wide, RATE)
check("--check gives counts of underlying-days and dates, and no slope, count of empty bids or inflation",
      "33 underlying-days on 11 dates" in counts and not any(w in counts for w in ("slope", "inflation", "empty", "+", "HOLDS")))

few = [[x for x in rs if x["date"] <= "2026-09-22"] for rs in (surface, wide)]
check("nine underlying-days: it says so, and gives no slope", "9 underlying-days, fewer than the 10" in h.report(*few, RATE)
      and "**H5d NOT MEASURED.**" in h.report(*few, RATE) and "goes with" not in h.report(*few, RATE))
busy = {(q["day"], q["name"]) for q in got if q["empty"]}
both = {d for d, n in busy if n == "NVDA"}
some = [[x for x in rs if (x["date"], x["symbol"]) in busy and x["date"] in both] for rs in (surface, wide)]
check("no underlying-day free of empty bids: it says so; a slope that cannot be worked out reads undefined, never nan",
      "no underlying-day was free of empty wing bids" in h.report(*some, RATE) and "NVDA undefined (p undefined)" in h.report(*some, RATE)
      and "nan" not in h.report(*some, RATE))
gone = [x for x in surface if x["date"] != "2026-09-21" or x["symbol"] == "TSLA"]
check("what is left out is named by date and reason", "Left out: 2026-09-21 NVDA, USO (no rows inside the band)." in h.report(gone, wide, RATE))

print("\n=== nothing is read before this very reader is logged, or at another rate ===")
pin = hashlib.sha256((R / "tools/h5d_reader.py").read_bytes()).hexdigest()
with tempfile.TemporaryDirectory() as td:
    f = Path(td) / "h5.md"
    f.write_text("`tools/h5d_reader.py`, sha256 `0000`\n")
    check("a log that names another version of this reader: refused", refuses(lambda: h.logged(f), "sha256", "nothing was read"))
    f.write_text(f"`tools/h5d_reader.py`, sha256 `{pin}`\n")
    check("the log that names this very reader: accepted", h.logged(f) is None)
order, was = [], (h.logged, h.frozen_rate, h.load)
h.load = lambda: order.append("load") or ([], [])
h.logged = lambda *a: (_ for _ in ()).throw(SystemExit("not logged"))
check("--read stops before any file is opened when the reader is not logged", refuses(lambda: h.main(["--read"]), "not logged") and not order)
h.logged = lambda *a: None
h.frozen_rate = lambda who: order.append("rate") or (_ for _ in ()).throw(SystemExit("not the frozen 3.910%"))
check("a rate other than the frozen one stops both before any file is opened",
      refuses(lambda: h.main(["--read"]), "3.910%") and refuses(lambda: h.main(["--check"]), "3.910%") and order == ["rate", "rate"])
said = []
h.frozen_rate, h.load = lambda who: RATE, lambda: (surface, wide)
for how in ("--check", "--read"):
    text2 = io.StringIO()
    with contextlib.redirect_stdout(text2):
        h.main([how])
    said.append(text2.getvalue().strip())
check("--check prints the counts and --read the reading, never the other", said == [counts, text])
h.logged, h.frozen_rate, h.load = was

print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED: ' + '; '.join(fails)}")
sys.exit(1 if fails else 0)
