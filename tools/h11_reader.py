#!/usr/bin/env python3
"""H11's reader: does H3's result travel to a new name, and to new days? (Written 25 Dec 2026, before Apple's estimate
was ever set beside Cboe's index on Apple.)

Why it exists. H3 holds: over 41 days the free feed's 30-day estimate sat an average of 0.708 points from Cboe's index,
under its 1.0 bar. Two fair questions follow. The strike band was set on 11 Sep 2026 against the same five funds the
test then used, so does the recipe work on a name it was never tuned on? And the average was rising as the window
closed, so does it hold on days nobody had seen?
  H11a  Apple against VXAPL on H3's own days (14 Sep - 11 Nov 2026). The days were recorded before the test was
        registered, so it is a SECONDARY-DATA analysis (PROTOCOL.md step 5) and is always called one.
  H11b  the same five funds and the same rule as H3a, on new days (1 Feb - 30 Mar 2027).
  H11c  Apple on those new days, by H11a's rule.
Apple is the one name here whose own options, on the expiry rule the recorder uses (the last weekly expiry at or under 30
days and the first after it), are what Cboe's index is built from (Cboe's stock and ETF index methodology v10.1, 2.1).

Nothing is re-implemented. The estimate is modelfree.model_free_30d, a fund's test is describe.describe (H3's per-fund
test), the five are scored by h3_scorer.score, and the bar and level are h3_scorer's own. Before Apple's number is shown
the five are run through this same path on the same days and must give H3's recorded figures.

It opens no file until the registration in hypotheses/ pins this file's sha256, and reads the new days only from Wed
31 Mar 2027, New York's date. It writes nothing, and prints no index level and no single day's gap.

  python tools/h11_reader.py --check       # how many days have an estimate and a close: counts only, no gap
  python tools/h11_reader.py --apple       # H11a, run once, after the registration is frozen on OSF
  python tools/h11_reader.py --new-days    # H11b and H11c, run once
"""
import argparse
import csv
import hashlib
import math
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import analyze                                               # noqa: E402
import h3_scorer                                             # noqa: E402
import modelfree                                             # noqa: E402
from describe import by_day, describe, fmt                   # noqa: E402
from h8_quotes import NY, frozen_rate                        # noqa: E402
from panel_health import AFTER_CLOSE_DAYS, US_MARKET_HOLIDAYS   # noqa: E402

NAME, INDEX = "AAPL", "VXAPL"
PAIRS = {**modelfree.BENCH, NAME: INDEX}
INDEXES = tuple(PAIRS.values())
BAR, ALPHA = h3_scorer.H3A_BAR, h3_scorer.ALPHA              # H3's own: 1.0 point, 5%
OLD = ("2026-09-14", "2026-11-11")                           # H3's series, to its reading of record
NEW = ("2027-02-01", "2027-03-30")                           # 40 trading days, after the recorder fixes of 31 Jan
MIN_DAYS = 30                                                # per name; fewer is "not measured"
OPENS, READ_BY = "2027-03-31", "2027-04-09"                  # the new days: first day to read, last day to wait
H3_FILE = ROOT / "hypotheses/2026-09-12-h3-free-data-model-free.md"
CREDIT = "Index closes: Cboe Global Markets. Aggregates only."


def trading_days(window):
    """The window's trading days, by the project's one calendar."""
    d, end, out = date.fromisoformat(window[0]), date.fromisoformat(window[1]), []
    while d <= end:
        if d.weekday() < 5 and d not in US_MARKET_HOLIDAYS:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def estimates(rows, symbol, window, r):
    """{day: H3's registered estimate, or why there is none} for every trading day of the window."""
    by_day, late, out = {}, {d.isoformat() for d in AFTER_CLOSE_DAYS}, {}
    for x in rows:
        if x["symbol"] == symbol:
            by_day.setdefault(x["date"], []).append(x)
    for d in trading_days(window):
        if d in late:
            out[d] = "recorded after the close"
        elif d not in by_day:
            out[d] = "no snapshot"
        else:
            got = modelfree.model_free_30d(by_day[d], r)
            out[d] = got[0] if got and math.isfinite(got[0]) else "no estimate"
    return out


def close_on(closes, index, day):
    """The index's close that day, or None when it is missing or not a positive number."""
    c = (closes.get(index) or {}).get(day)
    return c if c is not None and math.isfinite(c) and c > 0 else None


def readings(rows, closes, symbol, index, window, r):
    """-> ([(day, estimate minus close, close)], [(day, why not counted)]): every trading day of the window is in exactly
    one of the two. Nothing is filled."""
    counted, missed = [], []
    for d, est in estimates(rows, symbol, window, r).items():
        close = close_on(closes, index, d)
        if isinstance(est, str):
            missed.append((d, est))
        elif close is None:
            missed.append((d, "no index close"))
        else:
            counted.append((d, est - close, close))
    return counted, missed


def one_name(counted):
    """H3's per-fund test on one name: is the mean absolute gap under the bar? One-sided, Newey-West, fixed-b."""
    gaps = [g for _d, g, _c in counted]
    out = {"T": len(gaps), "verdict": "NOT MEASURED", "p": None}
    if len(gaps) < MIN_DAYS:
        return out
    size = [abs(g) for g in gaps]
    d = describe(size, BAR, "below")
    out.update(mean_abs=d["mean"], mean=sum(gaps) / len(gaps), p=d.get("p_bar"), lo=d["lo"], hi=d["hi"], lag=d["lag"],
               rho=d["rho"], n_eff=d["n_eff"])
    if min(size) == max(size) or out["p"] is None or not math.isfinite(out["p"]):
        out["verdict"], out["p"] = "UNSCORED", None          # gaps that never move have no standard error (H8's rule too)
    else:
        out["verdict"] = "HOLDS" if out["p"] < ALPHA else "FAILS"
    return out


def five_readings(rows, closes, window, r):
    """h3_scorer's rows for the five funds over a window: [(day, fund, close, gap)]."""
    return [(d, s, c, g) for s in h3_scorer.BENCH for d, g, c in readings(rows, closes, s, PAIRS[s], window, r)[0]]


def five(scored):
    """H3a's rule on the five, by the frozen scorer: the pooled mean absolute gap, strictly under the bar."""
    short = [s for s in h3_scorer.BENCH if sum(x[1] == s for x in scored) < MIN_DAYS]
    if short:
        return {"verdict": "NOT MEASURED", "short": short, "sc": None}
    sc = h3_scorer.score(scored)
    return {"verdict": sc["h3a"], "short": [], "sc": sc}


def h3_record(path=H3_FILE):
    """H3's reading of record, as its own file states it."""
    text = path.read_text(encoding="utf-8")
    a = re.search(r"\*\*H3a HOLDS:\*\* pooled mean absolute gap ([\d.]+) volatility points over (\d+) readings on (\d+) days", text)
    b = re.search(r"\*\*H3b HOLDS:\*\* pooled mean gap ([-+][\d.]+)", text)
    c = re.search(r"\*\*H3c HOLDS:\*\* pooled slope of the absolute gap on the index level ([-+][\d.]+) per point", text)
    if not (a and b and c):
        raise SystemExit("h11_reader: H3's reading of record could not be read from its file; nothing is shown")
    return {"n": a.group(2), "days": a.group(3), "h3a": a.group(1), "h3b": b.group(1), "h3c": c.group(1)}


def differs(sc, rec):
    """Which of H3's recorded figures this path does not give."""
    mine = {"n": str(sc["n"]), "days": str(sc["days"]), "h3a": f"{sc['h3a_mean_abs']:.3f}", "h3b": f"{sc['h3b_mean']:+.3f}",
            "h3c": f"{sc['h3c_slope']:+.4f}"}
    return [k for k in mine if mine[k] != rec.get(k)]


def reproduced(rows, closes, r, rec):
    """The five on H3's own days, scored, once they give H3's reading of record through this same path; else stop."""
    scored = five_readings(rows, closes, OLD, r)
    sc = h3_scorer.score(scored)
    off = differs(sc, rec) if sc else ["no readings"]
    if off:
        raise SystemExit(f"h11_reader: the five funds do not give H3's reading of record ({', '.join(off)}); nothing is shown")
    return scored


def _checked(rec):
    return (f"First, the check: the five funds through this same path give H3's reading of record ({rec['h3a']} over {rec['n']} "
            f"readings on {rec['days']} days, {rec['h3b']}, slope {rec['h3c']}).")


def registered(root=ROOT):
    """The one registered H11 file, which must pin this very reader. Otherwise stop: nothing has been opened yet."""
    files = sorted((root / "hypotheses").glob("20*-h11-*.md"))
    text = files[0].read_text(encoding="utf-8") if len(files) == 1 else ""
    if not re.search(r"^\*\*Registered:\*\* \d{4}-\d{2}-\d{2}", text, re.M):
        raise SystemExit(f"h11_reader: H11 is not registered ({len(files)} file(s) found, one dated one needed); nothing was read")
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() not in text:
        raise SystemExit("h11_reader: the registration does not pin this file's sha256; nothing was read")
    return files[0]


def new_days_open(now, closes=None):
    """Stop unless the new days may be read: New York's date is 31 Mar 2027 or later, and every index has its close for the
    last day - or 9 Apr has come, when they are read with what is in."""
    today = now.astimezone(NY).date().isoformat()
    if today < OPENS:
        raise SystemExit(f"h11_reader: the new days are read on or after {OPENS} (New York's date is {today}); nothing was read")
    gone = [i for i in INDEXES if closes is not None and NEW[1] not in (closes.get(i) or {})]
    if gone and today < READ_BY:
        raise SystemExit(f"h11_reader: waiting for {NEW[1]}'s close of {', '.join(gone)} (or {READ_BY}); nothing is shown")


def load():
    """(the recorded surface, Cboe's closes for the six indices)."""
    with modelfree.SURF.open(newline="") as f:
        rows = [x for x in csv.DictReader(f) if x["symbol"] in PAIRS]
    return rows, analyze.fetch_market_vol(sorted(INDEXES))


def _missed(missed):
    return "; ".join(f"{d} {why}" for d, why in missed) or "none"


def _name_lines(test, what, counted, missed):
    v = one_name(counted)
    if v["verdict"] == "NOT MEASURED":
        head = f"{test} NOT MEASURED: {what}: {v['T']} days, fewer than {MIN_DAYS}"
        return [head, f"   not counted: {_missed(missed)}"]
    shown = "undefined" if v["p"] is None else f"{v['p']:.4f}"
    return [f"{test} {v['verdict']}: {what}: mean absolute gap {v['mean_abs']:.3f} points from {INDEX}'s close over {v['T']} days; "
            f"one-sided p {shown} that it is under {BAR} (holds when p is under {ALPHA})",
            f"   beside it, descriptive: mean gap {v['mean']:+.3f}; 95% interval of the mean absolute gap {v['lo']:.3f} to "
            f"{v['hi']:.3f} (Newey-West, lag {v['lag']}, fixed-b; rho {v['rho']:.2f}, n_eff {v['n_eff']:.1f})",
            f"   not counted: {_missed(missed)}"]


def apple_report(rows, closes, r, rec):
    """H11a. H3's recorded figures must come out of this same path first."""
    scored = reproduced(rows, closes, r, rec)
    counted, missed = readings(rows, closes, NAME, INDEX, OLD, r)
    out = [_checked(rec), "H11a is a secondary-data analysis: its days were recorded before the test was registered."]
    out += _name_lines("H11a", "Apple on H3's days", counted, missed)
    if counted:
        b, a0, _e = h3_scorer.ols([c for _d, _s, c, _g in scored], [abs(g) for *_x, g in scored])
        line = a0 + b * sum(c for *_x, c in counted) / len(counted)
        out.append(f"   H3c's line, fitted on the five funds alone, gives {line:.3f} points at Apple's average index level "
                   "(descriptive)")
    return "\n".join(out + [CREDIT])


def new_days_report(rows, closes, r, rec):
    """H11b on the five, H11c on Apple. H3's recorded figures must come out of this same path first here too."""
    reproduced(rows, closes, r, rec)
    scored = five_readings(rows, closes, NEW, r)
    v = five(scored)
    out = [_checked(rec)]
    if v["sc"] is None:
        out += [f"H11b NOT MEASURED: the five funds on new days: fewer than {MIN_DAYS} days on {', '.join(v['short'])}"]
    else:
        sc = v["sc"]
        out += [f"H11b {v['verdict']}: the five funds on new days: pooled mean absolute gap {sc['h3a_mean_abs']:.3f} points over "
               f"{sc['n']} readings on {sc['days']} days (bar under {BAR}, H3a's rule)",
               "   beside it, descriptive: " + fmt("the five averaged by day", describe(by_day(scored), BAR, "below")),
               "   and every H3 statistic on the new days, by H3's scorer:"]
        out += ["   " + ln for ln in h3_scorer.report(sc, NEW[1]).splitlines()[2:]]
    for s in h3_scorer.BENCH:
        out.append(f"   {s} not counted: {_missed(readings(rows, closes, s, PAIRS[s], NEW, r)[1])}")
    out += _name_lines("H11c", "Apple on new days", *readings(rows, closes, NAME, INDEX, NEW, r))
    return "\n".join(out + [CREDIT])


def count_report(rows, closes, r):
    """Counts only, for checking the plumbing without looking: no estimate is set beside a close here."""
    out = []
    for label, window in (("H3's days", OLD), ("the new days", NEW)):
        for s, i in PAIRS.items():
            est = {d for d, e in estimates(rows, s, window, r).items() if not isinstance(e, str)}
            shut = {d for d in trading_days(window) if close_on(closes, i, d) is not None}
            out.append(f"{label}: {s} {len(est)} days with an estimate, {len(shut)} with a {i} close, {len(est & shut)} with both")
    return "\n".join(out)


def main(argv=None, now=None):
    ap = argparse.ArgumentParser(description="H11's reader: Apple, and new days")
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument("--check", action="store_true", help="counts only")
    how.add_argument("--apple", action="store_true", help="H11a")
    how.add_argument("--new-days", action="store_true", help="H11b and H11c")
    a = ap.parse_args(argv)
    if not a.check:
        registered()
    if a.new_days:
        new_days_open(now or datetime.now(NY))
    r = frozen_rate("h11_reader")
    rows, closes = load()
    if a.check:
        print(count_report(rows, closes, r))
    elif a.apple:
        print(apple_report(rows, closes, r, h3_record()))
    else:
        new_days_open(now or datetime.now(NY), closes)
        print(new_days_report(rows, closes, r, h3_record()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
