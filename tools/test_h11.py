"""Known-answer tests for H11's reader (tools/h11_reader.py). Made-up surfaces and made-up index closes only: no network,
no recorded file, no licensed value. The surface rows copy data/surface.csv's real layout (its own columns, text numbers,
blank greeks); every number in them is invented.

  python tools/test_h11.py
"""
import contextlib
import hashlib
import io
import math
import random
import re
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

R = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(R), str(R / "tools")]
import describe                  # noqa: E402
import h11_reader as h           # noqa: E402
import h3_scorer                 # noqa: E402
import modelfree                 # noqa: E402

fails = []
# H3's bootstrap is slow and seeded: the same rows always give the same p, so each set of rows is drawn once here.
_drawn, _draw = {}, h3_scorer.wild_cluster_p


def _draw_once(*args):
    key = repr(args)
    if key not in _drawn:
        _drawn[key] = _draw(*args)
    return _drawn[key]


h3_scorer.wild_cluster_p = _draw_once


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


# ---------------- a made-up surface in the recorded file's layout ----------------
COLS = ("date,symbol,spot,quote_time,expiration,dte,type,strike,moneyness,option_symbol,bid,ask,mid,volume,open_interest,"
        "open_interest_date,iv,delta,gamma,theta,vega,rho").split(",")
RATE = 0.0391


def bs(kind, s, k, t, sig):
    n = lambda x: 0.5 * math.erfc(-x / math.sqrt(2))      # noqa: E731
    d1 = (math.log(s / k) + (RATE + sig * sig / 2) * t) / (sig * math.sqrt(t))
    d2 = d1 - sig * math.sqrt(t)
    c = s * n(d1) - k * math.exp(-RATE * t) * n(d2)
    return c if kind == "C" else c - s + k * math.exp(-RATE * t)


def surface(day, sym, sig, spot=100.0, dtes=(25, 32)):
    out = []
    for dte in dtes:
        exp = (date.fromisoformat(day) + timedelta(days=dte)).isoformat()
        for i in range(41):
            k = round(spot * (0.70 + 0.015 * i), 2)
            for kind in "CP":
                mid = max(0.01, round(bs(kind, spot, k, dte / 365, sig), 3))
                row = dict.fromkeys(COLS, "")
                row.update(date=day, symbol=sym, spot=f"{spot}", quote_time=f"{day}T18:40:12.345678901Z", expiration=exp,
                           dte=str(dte), type=kind, strike=f"{k}", moneyness=f"{k / spot:.6f}",
                           option_symbol=f"{sym}{exp[2:].replace('-', '')}{kind}{int(k * 1000):08d}",
                           bid=f"{max(0.0, mid - 0.01):.2f}", ask=f"{mid + 0.01:.2f}", mid=f"{mid}")
                out.append(row)
    return out


def world(gaps, sym="AAPL", index="VXAPL", sig=0.27):
    """{day: gap} -> (surface rows, {index: closes}) whose readings are exactly those gaps."""
    rows, closes = [], {}
    for day, g in gaps.items():
        s = surface(day, sym, sig + 0.001 * (len(closes) % 7))
        rows += s
        closes[day] = modelfree.model_free_30d(s, RATE)[0] - g
    return rows, {index: closes}


print("=== the two windows ===")
old, new = h.trading_days(h.OLD), h.trading_days(h.NEW)
check("H3's days: Mon 14 Sep to Wed 11 Nov 2026, 43 trading days, ending where H3's reading of record ends",
      (old[0], old[-1], len(old)) == ("2026-09-14", "2026-11-11", 43) and h.OLD[1] == h3_scorer.THROUGH)
check("the new days: Mon 1 Feb to Tue 30 Mar 2027, 40 trading days, Presidents' Day and Good Friday out",
      (new[0], new[-1], len(new)) == ("2027-02-01", "2027-03-30", 40)
      and not {"2027-02-15", "2027-03-26"} & set(new))
check("the bar and the level are H3's own, not retyped (1.0 and 0.05); the pair is AAPL and VXAPL; 30 days at least",
      (h.BAR, h.ALPHA) == (h3_scorer.H3A_BAR, h3_scorer.ALPHA) == (1.0, 0.05)
      and (h.NAME, h.INDEX, h.MIN_DAYS) == ("AAPL", "VXAPL", 30))

print("\n=== one day's gap: the registered estimate minus the index's close ===")
want = {"2026-09-14": 0.30, "2026-09-15": -0.55, "2026-09-17": 1.25, "2026-09-18": -0.10}
rows, closes = world(want)
got, missed = h.readings(rows, closes, "AAPL", "VXAPL", h.OLD, RATE)
check("four made-up days come back with their own gaps, in date order", [d for d, _g, _c in got] == sorted(want)
      and all(abs(g - want[d]) < 1e-9 for d, g, _c in got))
check("every other trading day of the window is named with its reason, none skipped in silence",
      len(got) + len(missed) == 43 and {d for d, w in missed if w != "no snapshot"} == {"2026-09-28"})
back, _ = h.readings(list(reversed(rows)), closes, "AAPL", "VXAPL", h.OLD, RATE)
check("the file's row order changes nothing", back == got)
other = rows + world({"2026-09-14": 9.0}, "NVDA", "VXAPL")[0]
check("another stock's rows are never read as Apple's", h.readings(other, closes, "AAPL", "VXAPL", h.OLD, RATE)[0] == got)
r2, c2 = world({"2026-09-14": 0.2, "2026-09-28": 0.2, "2026-11-12": 0.2, "2026-09-12": 0.2})
got2, missed2 = h.readings(r2, c2, "AAPL", "VXAPL", h.OLD, RATE)
check("28 Sep, recorded after the close, is never counted and is named",
      [d for d, *_ in got2] == ["2026-09-14"] and ("2026-09-28", "recorded after the close") in missed2)
check("a day outside the window, or not a trading day, is never counted", not {"2026-11-12", "2026-09-12"} &
      ({d for d, *_ in got2} | {d for d, _w in missed2}))
r3, c3 = world({"2026-09-14": 0.2, "2026-09-15": 0.2, "2026-09-17": 0.2, "2026-09-18": 0.2})
del c3["VXAPL"]["2026-09-14"]
c3["VXAPL"]["2026-09-15"] = float("nan")
r3 = [x for x in r3 if x["date"] != "2026-09-17" or float(x["strike"]) < 73]
got3, missed3 = h.readings(r3, c3, "AAPL", "VXAPL", h.OLD, RATE)
why = dict(missed3)
check("a day with no close, a close that is not a number, or too few strikes is named with its reason, never filled",
      [d for d, *_ in got3] == ["2026-09-18"] and why["2026-09-14"] == why["2026-09-15"] == "no index close"
      and why["2026-09-17"] == "no estimate")

print("\n=== one name's verdict: H3's own per-fund test ===")
rng = random.Random(11)


def series(level, sd, n=41):
    return [(f"d{i:02d}", (1 if i % 3 else -1) * abs(rng.gauss(level, sd)), 20.0) for i in range(n)]


near = h.one_name(series(0.40, 0.15))
check(f"41 days averaging 0.4 off the index: HOLDS (mean {near['mean_abs']:.2f}, p {near['p']:.4f})", near["verdict"] == "HOLDS")
far = h.one_name(series(1.70, 0.30))
check(f"41 days averaging 1.7 off: FAILS (p {far['p']:.3f})", far["verdict"] == "FAILS" and far["p"] > 0.9)
edge = h.one_name([(str(i), 0.55 + 0.01 * (i % 3) if i < 20 else 1.35 + 0.01 * (i % 3), 20.0) for i in range(41)])
check(f"a mean under the bar that the test cannot tell from the bar FAILS (mean {edge['mean_abs']:.3f}, p {edge['p']:.3f})",
      edge["mean_abs"] < 1.0 and edge["p"] >= 0.05 and edge["verdict"] == "FAILS")
ab = [abs(g) for _d, g, _c in series(0.5, 0.2)]
rng.seed(11)
one = h.one_name([(str(i), g, 1.0) for i, g in enumerate(ab)])
ref = describe.describe(ab, 1.0, "below")
check("the p-value, the interval and the lag are tools/describe.py's (lag 8 at 41 days)",
      (one["p"], one["lo"], one["hi"], one["lag"]) == (ref["p_bar"], ref["lo"], ref["hi"], 8))
check("29 days: NOT MEASURED; 30 days: judged", h.one_name(series(0.4, 0.1, 29))["verdict"] == "NOT MEASURED"
      and h.one_name(series(0.4, 0.1, 30))["verdict"] == "HOLDS")
check("gaps that never move have no valid test: UNSCORED, never HOLDS",
      h.one_name([(str(i), 0.25, 1.0) for i in range(41)])["verdict"] == "UNSCORED")
check("the signed mean is kept beside the size of the gap", abs(h.one_name([(str(i), g, 1.0) for i, g in
      enumerate([0.5, -0.7] * 20)])["mean"] + 0.1) < 1e-12)

print("\n=== the five funds on the new days: H3a's rule, unchanged ===")


def five_rows(size, days=new, short=None):
    out = []
    for k, s in enumerate(h3_scorer.BENCH):
        use = days[:29] if s == short else days
        out += [(d, s, 15.0 + 8 * k + 0.1 * (i % 5), -(size + 0.02 * ((i + k) % 5 - 2))) for i, d in enumerate(use)]
    return out


v = h.five(five_rows(0.70))
check(f"a pooled mean of 0.70 HOLDS under 1.0, over 200 readings ({v['sc']['h3a_mean_abs']:.3f})",
      v["verdict"] == "HOLDS" and v["sc"]["n"] == 200 and abs(v["sc"]["h3a_mean_abs"] - 0.70) < 1e-9)
check("1.05 FAILS, and exactly 1.0 FAILS ('under' is strict)", h.five(five_rows(1.05))["verdict"] == "FAILS"
      and h.five([(d, s, 20.0 + i, 1.0) for i, d in enumerate(new) for s in h3_scorer.BENCH])["verdict"] == "FAILS")
check("a fund with 29 days leaves the five NOT MEASURED, and is named", h.five(five_rows(0.70, short="USO"))["verdict"]
      == "NOT MEASURED" and "USO" in h.five(five_rows(0.70, short="USO"))["short"])

print("\n=== H3's record is reproduced before Apple's number is shown ===")
rec = h.h3_record()
check("read from H3's own file: 205 readings, 41 days, 0.708, -0.444, +0.0455",
      rec == {"n": "205", "days": "41", "h3a": "0.708", "h3b": "-0.444", "h3c": "+0.0455"})
base = h3_scorer.score(five_rows(0.70, old[:41]))
mine = {"n": str(base["n"]), "days": str(base["days"]), "h3a": f"{base['h3a_mean_abs']:.3f}",
        "h3b": f"{base['h3b_mean']:+.3f}", "h3c": f"{base['h3c_slope']:+.4f}"}
check("the same numbers pass", not h.differs(base, mine))
check("any one of the five numbers off is named", all(h.differs(base, dict(mine, **{k: "9"})) == [k] for k in mine))

print("\n=== nothing is read before H11 is registered, or too early ===")
pin = hashlib.sha256((R / "tools/h11_reader.py").read_bytes()).hexdigest()
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    (root / "hypotheses").mkdir()
    check("no registration: refused", refuses(lambda: h.registered(root), "not registered"))
    f = root / "hypotheses/2027-01-02-h11-travels.md"
    f.write_text("**Registered:** 2027-01-02\n`0000  tools/h11_reader.py`\n")
    check("a registration that pins another version of this reader: refused", refuses(lambda: h.registered(root), "sha256"))
    f.write_text(f"**Registered:** not yet\n`{pin}  tools/h11_reader.py`\n")
    check("a draft with no registration date: refused", refuses(lambda: h.registered(root), "not registered"))
    f.write_text(f"**Registered:** 2027-01-02\n`{pin}  tools/h11_reader.py`\n")
    check("the registered file that pins this very reader: accepted", h.registered(root) == f)
    (root / "hypotheses/2027-01-03-h11-again.md").write_text(f.read_text())
    check("two registrations: refused", refuses(lambda: h.registered(root), "not registered"))

ut = lambda *a: datetime(*a, tzinfo=timezone.utc)      # noqa: E731
full = {i: {d: 20.0 for d in new} for i in h.INDEXES}
check("the new days cannot be read on Tue 30 Mar 2027, New York's date (03:59 UTC on the 31st)",
      refuses(lambda: h.new_days_open(ut(2027, 3, 31, 3, 59), full), "2027-03-31"))
check("they open on Wed 31 Mar once every index has its last close", h.new_days_open(ut(2027, 3, 31, 14, 0), full) is None)
late = {i: dict(c) for i, c in full.items()}
del late["OVX"]["2027-03-30"]
check("a last close not yet published is waited for, by name", refuses(lambda: h.new_days_open(ut(2027, 4, 1, 14, 0), late), "OVX"))
check("from Fri 9 Apr 2027 they are read with what is in", h.new_days_open(ut(2027, 4, 9, 14, 0), late) is None)

print("\n=== the whole run, on made-up data ===")
use = old[:2] + old[3:10] + old[11:]                      # H3's 41 days: 16 and 28 Sep out
rows, closes = [], {}
for k, (s, i) in enumerate(h.PAIRS.items()):
    a, b = world({d: (0.2 + 0.13 * k) * (1 if (n + k) % 4 else -1) + 0.01 * (n % 6) for n, d in enumerate(use)}, s, i, 0.15 + 0.05 * k)
    rows += a
    closes.update(b)


def fake_record():
    sc = h3_scorer.score(h.five_readings(rows, closes, h.OLD, RATE))
    return {"n": str(sc["n"]), "days": str(sc["days"]), "h3a": f"{sc['h3a_mean_abs']:.3f}",
            "h3b": f"{sc['h3b_mean']:+.3f}", "h3c": f"{sc['h3c_slope']:+.4f}"}


text = h.apple_report(rows, closes, RATE, fake_record())
gaps = [g for _d, g, _c in h.readings(rows, closes, "AAPL", "VXAPL", h.OLD, RATE)[0]]
hand = sum(abs(g) for g in gaps) / len(gaps)
check("Apple's line gives its verdict, its mean by hand, its days and its p",
      f"H11a HOLDS: Apple on H3's days: mean absolute gap {hand:.3f} points from VXAPL's close over 41 days" in text and "one-sided p" in text)
check("it is called a secondary-data analysis, and the days not counted are named",
      "secondary-data analysis" in text and "2026-09-28 recorded after the close" in text and "2026-09-16 no snapshot" in text)
xs = [c for d, s, c, g in h.five_readings(rows, closes, h.OLD, RATE)]
ys = [abs(g) for d, s, c, g in h.five_readings(rows, closes, h.OLD, RATE)]
b, a0, _e = h3_scorer.ols(xs, ys)
lvl = [c for _d, _g, c in h.readings(rows, closes, "AAPL", "VXAPL", h.OLD, RATE)[0]]
check("H3c's line, fitted on the five only, is read at Apple's average index level", f"{a0 + b * sum(lvl) / len(lvl):.3f} points" in text)
shown = {float(x) for x in re.findall(r"(?<![\d.-])\d+\.\d+", text)}
levels = [c for i in closes for c in closes[i].values()] + [sum(lvl) / len(lvl)]
check("no index level is printed, daily or average, and the credit line ends it",
      min(levels) > 10 and not any(abs(x - c) < 0.006 for x in shown for c in levels)
      and text.rstrip().endswith("Index closes: Cboe Global Markets. Aggregates only."))
check("no single day's gap is printed beside its date", not re.search(r"\d{4}-\d\d-\d\d[^;\n]{0,12}[-+]\d", text))
check("if the five do not reproduce H3's record, Apple's number is not shown",
      refuses(lambda: h.apple_report(rows, closes, RATE, dict(fake_record(), h3a="0.111")), "h3a"))
was = h.readings
h.readings = lambda *a: (_ for _ in ()).throw(AssertionError("a gap was computed"))
try:
    counts = h.count_report(rows, closes, RATE)
except AssertionError:
    counts = ""
h.readings = was
check("--check counts days with an estimate, with a close and with both, and never subtracts one from the other",
      "H3's days: AAPL 41 days with an estimate, 41 with a VXAPL close, 41 with both" in counts
      and "mean" not in counts and "H11a" not in counts)
nr, nc = [], {}
for k, (s, i) in enumerate(h.PAIRS.items()):
    a, b = world({d: (0.3 + 0.1 * k) * (1 if (n + k) % 4 else -1) + 0.01 * (n % 5) for n, d in enumerate(new)}, s, i, 0.15 + 0.05 * k)
    nr += a
    nc.update(b)
nr, nc = nr + rows, {i: {**closes[i], **nc[i]} for i in nc}      # one file holds both windows, as the real one will
text2 = h.new_days_report(nr, nc, RATE, fake_record())
check("the new days give H11b's verdict on the five and H11c's on Apple, 200 readings and 40 days",
      "H11b HOLDS: the five funds on new days" in text2 and "200 readings on 40 days" in text2
      and "H11c HOLDS: Apple on new days" in text2 and "secondary-data" not in text2)
_d = describe.describe(describe.by_day(h.five_readings(nr, nc, h.NEW, RATE)), 1.0, "below")
check("beside H11b's rule, the five averaged by day carry their own interval",
      f"T=40, mean {_d['mean']:.3f} pts, 95% interval [{_d['lo']:.3f}, {_d['hi']:.3f}]" in text2)
check("the new days are not shown either, unless the five first give H3's record",
      "give H3's reading of record" in text2
      and refuses(lambda: h.new_days_report(nr, nc, RATE, dict(fake_record(), h3c="+9.9999")), "h3c"))
order = []
was = h.frozen_rate, h.load
h.frozen_rate = lambda who: order.append("rate") or (_ for _ in ()).throw(SystemExit("not the frozen 3.910%"))
h.load = lambda *a: order.append("load") or ([], {})
check("a rate other than the frozen one stops the run before any file is opened",
      refuses(lambda: h.main(["--check"]), "3.910%") and order == ["rate"])
h.frozen_rate, h.load = was
order = []
was = h.registered, h.load
h.registered = lambda root=None: (_ for _ in ()).throw(SystemExit("not registered"))
h.load = lambda *a: order.append("load")
check("--apple and --new-days stop before any file is opened when H11 is not registered",
      refuses(lambda: h.main(["--apple"]), "not registered") and refuses(lambda: h.main(["--new-days"]), "not registered") and not order)
h.registered, h.load = was

print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED: ' + '; '.join(fails)}")
sys.exit(1 if fails else 0)
