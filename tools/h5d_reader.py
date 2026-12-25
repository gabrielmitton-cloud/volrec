#!/usr/bin/env python3
"""H5d's reader: does the damage from empty bids grow with how many there are? (Written 25 Dec 2026, before the slope was
ever computed.)

Why it exists. H5d was registered on 19 Sep 2026 with two halves: across underlying-days, the inflation of the wide
estimate rises with the number of wing contracts that have no bid (a positive, significant slope), and it is under 0.05
points on any underlying-day with no empty wing bid at all. It needed ten underlying-days on enough dates; they came, and
nobody went back to read it. Gabriel named the window's end on 25 Dec 2026, after the days were recorded, so this is a late
reading and always says so. What the registered words left open was fixed in H5's log the same day, before this file existed.

Nothing is re-implemented. Inflation is the "as reg" column of modelfree.py --wide less its "zero-bid" column, computed with
the same calls at full precision, and every underlying-day must agree with that report's printed columns before anything is
shown. The slope and its date-clustered error are h3_scorer.cluster_t's; the p-values are analyze's and h3_scorer's.

It uses the free feed's own recorded files and nothing licensed. It writes nothing.

  python tools/h5d_reader.py --check    # how many underlying-days can be read: counts only, no slope
  python tools/h5d_reader.py --read     # the reading: once, when H5's log names this file's sha256
"""
import argparse
import contextlib
import csv
import hashlib
import io
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import analyze                                               # noqa: E402
import h3_scorer                                             # noqa: E402
import modelfree                                             # noqa: E402
from describe import lag_rule                                # noqa: E402
from h8_quotes import frozen_rate                            # noqa: E402
from panel_health import AFTER_CLOSE_DAYS                    # noqa: E402

WINDOW = ("2026-09-18", "2026-11-11")                        # the registration's start; the end Gabriel named on 25 Dec 2026
MIN_DAYS, FLAT = 10, 0.05                                    # registered: underlying-days at least; points, with no empty bid
ALPHA = h3_scorer.ALPHA                                      # 5%, one-sided, as H3c's same words were scored
H5_FILE = ROOT / "hypotheses/2026-09-19-h5-wing-quote-quality.md"
LATE = {d.isoformat() for d in AFTER_CLOSE_DAYS}
# one printed underlying-day of modelfree.wide_lift_report: date, name, two estimates, as reg, zero-bid, wide rows, 0-bid, legs
PRINTED = re.compile(r"^\s+(\d{4}-\d\d-\d\d)\s+([A-Z]+)\s+-?[\d.]+\s+-?[\d.]+\s+([-+][\d.]+)\s+([-+][\d.]+)"
                     r"\s+\d+\s+(\d+)\s+(.*)$", re.M)


def in_window(rows):
    return [x for x in rows if WINDOW[0] <= x["date"] <= WINDOW[1]]


def no_bid(x):
    """Missing or zero, as modelfree.wide_lift_report counts it."""
    return not modelfree._num(x.get("bid"))


def out_of_the_money(x):
    k, s = float(x["strike"]), float(x["spot"])
    return k < s if x["type"] == "P" else k > s


def one_day(inner, outer, r):
    """One underlying-day -> (inflation in points, empty wing bids, the report's own 0-bid count), or why it does not count.
    The steps are modelfree.wide_lift_report's, at full precision."""
    if not inner:
        return "no rows inside the band"
    widened = {int(x["dte"]) for x in outer}
    weights = modelfree.leg_weights(modelfree.pick_pair(int(x["dte"]) for x in inner))
    if any(w > 0 and d not in widened for d, w in weights.items()):
        return "a leg has no wide rows"
    got = [modelfree.model_free_30d(rows, r, rule) for rule in (False, True) for rows in (inner, inner + outer)]
    if not all(g and math.isfinite(g[0]) for g in got):
        return "no estimate"
    reg, wide, reg_zero, wide_zero = (g[0] for g in got)
    empty = [x for x in outer if no_bid(x)]
    return (wide - reg) - (wide_zero - reg_zero), sum(out_of_the_money(x) for x in empty), len(empty)


def readings(surface, wide, r):
    """-> (counted rows, [(day, name, why not)]): every underlying-day with wide rows in the window is in exactly one."""
    inner, outer = {}, {}
    for rows, into in ((surface, inner), (wide, outer)):
        for x in in_window(rows):
            into.setdefault((x["date"], x["symbol"]), []).append(x)
    counted, out = [], []
    for day, name in sorted(outer):
        got = "recorded after the close" if day in LATE else one_day(inner.get((day, name)), outer[day, name], r)
        if isinstance(got, str):
            out.append((day, name, got))
        else:
            counted.append({"day": day, "name": name, "inflation": got[0], "empty": got[1], "shown": got[2]})
    return counted, out


def held_to_report(surface, wide, r, counted):
    """The registration defines inflation by modelfree.py --wide's two printed columns. Run that report on the same rows and
    stop unless it covers the same underlying-days, with the same 0-bid counts, and each inflation is its columns' difference
    to their rounding (two columns, half a hundredth each)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        modelfree.wide_lift_report(in_window(surface), in_window(wide), r, LATE)
    printed = {(m[1], m[2]): (float(m[3]) - float(m[4]), int(m[5])) for m in PRINTED.finditer(out.getvalue())
               if "UNCOVERED" not in m[6]}
    mine = {(q["day"], q["name"]): (q["inflation"], q["shown"]) for q in counted}
    off = [k for k in sorted(set(printed) | set(mine)) if k not in printed or k not in mine
           or abs(printed[k][0] - mine[k][0]) > 0.0100001 or printed[k][1] != mine[k][1]]
    if off:
        raise SystemExit(f"h5d_reader: {len(off)} underlying-day(s) do not agree with modelfree.py --wide, first "
                         f"{off[0][0]} {off[0][1]}; nothing is shown")


def less_average(rows, within="day"):
    """(count, inflation, date) for each row, the average of its date (or its name) taken out of both. One row alone in its
    group says nothing after that, so it is left out."""
    groups = {}
    for q in rows:
        groups.setdefault(q[within], []).append(q)
    x, y, days = [], [], []
    for g in groups.values():
        if len(g) > 1:
            mx, my = (sum(q[k] for q in g) / len(g) for k in ("empty", "inflation"))
            x += [q["empty"] - mx for q in g]
            y += [q["inflation"] - my for q in g]
            days += [q["day"] for q in g]
    return x, y, days


def slope(rows, within="day"):
    """The registered test: least squares after the averages are out, errors clustered on date, Student's t with one degree of
    freedom fewer than the dates. One-sided: the chance of a slope this far above nought if there were none."""
    x, y, days = less_average(rows, within)
    out = {"n": len(x), "days": len(set(days)), "b": float("nan"), "t": float("nan"), "p": None}
    if out["days"] < 2 or max(x) - min(x) < 1e-12:           # one date, or a count that never differs: no slope to test
        return out
    out["b"], out["t"] = h3_scorer.cluster_t(x, y, days)
    if math.isfinite(out["t"]):
        two = analyze.t_pvalue(out["t"], out["days"] - 1)
        out["p"] = two / 2 if out["t"] > 0 else 1 - two / 2
    return out


def neighbours(rows):
    """The same slope, its error allowing for days that resemble the days before them: Newey-West on the dates' scores, judged
    by the fixed-b null (the house method). Descriptive."""
    x, y, days = less_average(rows)
    out = {"t": float("nan"), "p": None, "lag": 0}
    if len(set(days)) < 3 or max(x) - min(x) < 1e-12:
        return out
    b, _a, e = h3_scorer.ols(x, y)
    score = dict.fromkeys(sorted(set(days)), 0.0)
    for d, a, c in zip(days, x, e):
        score[d] += a * c
    u, T = list(score.values()), len(score)
    out["lag"] = lag_rule(T)
    var = sum(v * v for v in u) + sum(2 * (1 - j / (out["lag"] + 1)) * sum(u[i] * u[i - j] for i in range(j, T))
                                      for j in range(1, out["lag"] + 1))
    if var > 0:
        out["t"] = b * sum(a * a for a in x) / math.sqrt(var)
        out["p"] = h3_scorer.fixed_b_p_upper(out["t"], T, out["lag"])
    return out


def judge(rows):
    """H5d's two halves and the whole, by the registered words and H5's log of 25 Dec 2026."""
    free = [q["inflation"] for q in rows if q["empty"] == 0]
    out = {"n": len(rows), "slope": slope(rows), "free": len(free), "most": max(free, default=None),
           "least": min(free, default=None)}
    if len(rows) < MIN_DAYS:
        return dict(out, first="NOT MEASURED", second="NOT MEASURED", whole="NOT MEASURED")
    p = out["slope"]["p"]
    out["first"] = "UNSCORED" if p is None else "HOLDS" if p < ALPHA else "FAILS"
    out["second"] = "NOT MEASURED" if not free else "HOLDS" if out["most"] < FLAT else "FAILS"
    both = (out["first"], out["second"])
    out["whole"] = "FAILS" if "FAILS" in both else "HOLDS" if both == ("HOLDS", "HOLDS") else "NOT MEASURED"
    return out


def p_text(p):
    return "undefined" if p is None else "under 0.0001" if p < 0.0001 else f"{p:.4f}"


def t_text(t):
    return f"{t:.2f}" if math.isfinite(t) else "undefined"


def points(v):
    return f"{v:+.3f}" if math.isfinite(v) else "undefined"


def _left_out(out):
    by = {}
    for d, n, why in out:
        by.setdefault((d, why), []).append(n)
    return "; ".join(f"{d} {', '.join(names)} ({why})" for (d, why), names in by.items()) or "none"


def _read(surface, wide, r):
    counted, out = readings(surface, wide, r)
    held_to_report(surface, wide, r, counted)
    return counted, out


def counts(surface, wide, r):
    """The plumbing, without looking: how many underlying-days can be read, and which cannot."""
    counted, out = _read(surface, wide, r)
    return (f"H5d, counts only: {len(counted)} underlying-days on {len({q['day'] for q in counted})} dates can be read, "
            f"{WINDOW[0]} to {WINDOW[1]}, and each agrees with modelfree.py --wide. Left out: {_left_out(out)}.")


def report(surface, wide, r):
    """The reading, in the words that go into the record."""
    rows, out = _read(surface, wide, r)
    v, names = judge(rows), sorted({q["name"] for q in rows})
    s, w, own = v["slope"], neighbours(rows), slope(rows, "name")
    later = slope([q for q in rows if q["day"] != WINDOW[0]])
    L = [f"**H5d {v['whole']}.** Read by `tools/h5d_reader.py` over 18 Sep - 11 Nov 2026, its wording fixed in advance. A late "
         "reading: the window's end was named on 25 Dec 2026, after the data.", "",
         "- Inflation is the lift the wings give the registered estimator, which values an empty bid at half its ask, less their "
         "lift under Cboe's rule, which leaves empty bids out and stops after two in a row; in volatility points."]
    if v["first"] == "NOT MEASURED":
        return "\n".join(L + [f"- {v['n']} underlying-days, fewer than the {MIN_DAYS} it needs. Left out: {_left_out(out)}."])
    L += [f"- First half, **{v['first']}**: each empty wing bid goes with {points(s['b'])} points of inflation ({s['n']} "
          f"underlying-days on {s['days']} dates, each date's average taken out; t {t_text(s['t'])}, clustered on date; one-sided "
          f"p {p_text(s['p'])}, and it holds under {ALPHA})."]
    if v["free"]:
        L += [f"- Second half, **{v['second']}**: {v['free']} underlying-days had no empty wing bid. Their largest inflation was "
              f"{v['most']:+.3f} points (it must be under {FLAT}); their smallest was {v['least']:+.3f}."]
    else:
        L += [f"- Second half, **{v['second']}**: no underlying-day was free of empty wing bids."]
    L += [f"- Beside it, never judged: allowing for days that resemble their neighbours, t {t_text(w['t'])}, one-sided p "
          f"{p_text(w['p'])} (Newey-West, lag {w['lag']}, fixed-b); without 18 Sep, {points(later['b'])} (p {p_text(later['p'])}); "
          f"within each name, {points(own['b'])} (p {p_text(own['p'])})."]
    alone = [(n, slope([q for q in rows if q["name"] != n])) for n in names]
    L += ["- With one name left out: " + "; ".join(f"{n} {points(a['b'])} (p {p_text(a['p'])})" for n, a in alone) + "."]
    by = [(n, [q for q in rows if q["name"] == n]) for n in names]
    L += ["- By name, averages: " + "; ".join(f"{n} {len(g)} days, "
                                             f"{sum(q['empty'] for q in g) / len(g):.1f} empty, "
                                             f"{sum(q['inflation'] for q in g) / len(g):+.2f}" for n, g in by) + "."]
    L += [f"- The report's own `0-bid` column, which counts in-the-money contracts too, differs on "
          f"{sum(q['shown'] != q['empty'] for q in rows)} of {len(rows)} underlying-days. Left out: {_left_out(out)}."]
    return "\n".join(L)


def logged(path=H5_FILE):
    """Stop unless H5's log names this very file, so what is run is what was fixed there. Nothing has been opened yet."""
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() not in path.read_text(encoding="utf-8"):
        raise SystemExit("h5d_reader: H5's log does not name this file's sha256; nothing was read")


def load():
    """The free feed's two recorded files."""
    out = []
    for path in (modelfree.SURF, modelfree.SURF_WIDE):
        with path.open(newline="") as f:
            out.append(in_window(csv.DictReader(f)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="H5d's reader: empty wing bids and the inflation they cause")
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument("--check", action="store_true", help="counts only")
    how.add_argument("--read", action="store_true", help="the reading")
    a = ap.parse_args(argv)
    if a.read:
        logged()
    r = frozen_rate("h5d_reader")
    surface, wide = load()
    print((report if a.read else counts)(surface, wide, r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
