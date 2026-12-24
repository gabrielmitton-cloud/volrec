"""How often H4's units raise a false alarm, given how long its hedged runs really last (23 Dec 2026).

WHY. The registration ("What the tests are worth", 16 Sep 2026) calls the date-clustered row honest at 4-5%. That table was
simulated for runs one day long, which is all there was on 14-15 September. A run now lasts a median of seven trading days, and
hedged.py files it under the day it STARTS, so neighbouring dates share most of their hedging days and are not independent.
This prints the same table for the real calendar: which contract was held from when to when, and its volume at the start. The
gains are made up (mean zero, the registration's own noise, analyze.SURF_*), so nothing here is a reading of H4: no recorded gain
is printed, averaged or tested. "calendar day" is the unit that does not overlap: the gain made on one day, counted once.
The volume contrast is honest only as far as busy and quiet contracts move alike: the day's shock then cancels between them. The
second table lets the busy third move more (Gemini's point, asked blind on 23 Dec; how much more, on this panel, is not measured).

Run: python tools/h4_overlap.py [--through 2026-12-23] [--one-day]     --one-day cuts every run to a day: the control
"""
import csv
import random
import sys
from collections import defaultdict, namedtuple
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import analyze                                                           # noqa: E402
import hedged                                                            # noqa: E402

Run = namedtuple("Run", "symbol start end volume")                       # start, end: places in the list of recorded days
UNITS = ("underlying-day", "date", "volume contrast", "calendar day")
RHOS, REPS, SEED = (0.0, 0.3, 0.6), 1000, 23
BUSY = (1.0, 1.25, 1.5, 2.0)                                             # the busy third's move with a shock, the quiet third's = 1


def calendar(rows, through=None):
    """([Run], [day]) as hedged.py builds them: its own run rule, its own dropped days, only runs it can use."""
    dropped = {d.isoformat() for d in hedged.AFTER_CLOSE_DAYS}
    rows = [r for r in rows if r["date"] not in dropped and (not through or r["date"] <= through)]
    days = sorted({r["date"] for r in rows})
    at, by, runs = {d: i for i, d in enumerate(days)}, defaultdict(list), []
    for r in rows:
        by[r["option_symbol"]].append(r)
    for obs in by.values():
        for run in hedged.runs_for_contract(sorted(obs, key=lambda r: r["date"])):
            if hedged.hedged_gain(run, 0.0) is not None:                 # usable or not; the gain itself is not kept
                runs.append(Run(run[0]["symbol"], at[run[0]["date"]], at[run[-1]["date"]], hedged._i(run[0]["volume"]) or 0))
    return runs, days


def _share(runs, moves=lambda r: 1.0):
    """A mean over runs as weights on each day's shared shock (times how much the run moves with it), and the sd its own
    contract noise leaves."""
    w = defaultdict(float)
    for r in runs:
        for t in range(r.start, r.end):
            w[t] += moves(r) / len(runs)
    return list(w.items()), analyze.SURF_SD_CONTRACT * sqrt(sum(r.end - r.start for r in runs)) / len(runs)


def false_alarms(runs, n_days, rho, reps=REPS, seed=SEED, busy=1.0):
    """{unit: % of made-up histories with NO premium in which its t-test finds one, at a nominal 5%; None: nothing to test}.
    busy: how many times as much as the quietest third the busiest third of contracts moves with a shock."""
    vols = sorted(r.volume for r in runs)
    lo, hi = vols[len(vols) // 3], vols[2 * len(vols) // 3]
    cells = defaultdict(list)
    for r in runs:
        cells[(r.symbol, r.start)].append(r)

    def moves(r):
        return 1.0 if r.volume <= lo else busy if r.volume > hi else (1.0 + busy) / 2
    whole = {k: _share(v, moves) for k, v in cells.items()}
    thirds = {}
    for k, v in cells.items():
        low, high = [r for r in v if r.volume <= lo], [r for r in v if r.volume > hi]
        if low and high:
            thirds[k] = (_share(low, moves), _share(high, moves))
    by_date = defaultdict(list)
    for k in cells:
        by_date[k[1]].append(k)
    size = {k: len(v) for k, v in cells.items()}
    syms, tau = sorted({r.symbol for r in runs}), analyze.SURF_SD_UNDERLYING
    a, b, rng, hits = sqrt(rho), sqrt(1 - rho), random.Random(seed), dict.fromkeys(UNITS, 0)
    for _ in range(reps):
        market = [rng.gauss(0, 1) for _ in range(n_days)]
        shock = {s: [tau * (a * m + b * rng.gauss(0, 1)) for m in market] for s in syms}

        def draw(k, part):
            path = shock[k[0]]
            return sum(w * path[t] for t, w in part[0]) + rng.gauss(0, part[1])
        cell = {k: draw(k, part) for k, part in whole.items()}
        seen = {"underlying-day": list(cell.values()),
                "date": [sum(cell[k] * size[k] for k in ks) / sum(size[k] for k in ks) for ks in by_date.values()],
                "volume contrast": [draw(k, high) - draw(k, low) for k, (low, high) in thirds.items()],
                "calendar day": [sum(shock[s][t] for s in syms) / len(syms) for t in range(n_days - 1)]}
        for unit, x in seen.items():
            hits[unit] = hits[unit] + (analyze.plain_t(x)[3] < 0.05) if len(x) > 1 else None
    return {u: None if n is None else 100.0 * n / reps for u, n in hits.items()}


def table(runs, n_days, reps=REPS):
    if not runs:
        raise SystemExit("h4_overlap: no hedged run in the panel - nothing to simulate")
    n = sorted(r.end - r.start for r in runs)
    out = [f"{len(runs)} hedged runs from {len({r.start for r in runs})} start dates; trading days per run: median {n[len(n) // 2]}, "
           f"90th percentile {n[int(0.9 * len(n))]}, longest {n[-1]}; {100 * sum(x > 1 for x in n) / len(n):.0f}% last more than one", "",
           f"False alarms when there is no premium, at a nominal 5% ({reps} made-up histories a row):", "",
           "| share of a day's shock common to all underlyings | " + " | ".join(UNITS) + " |", "|---|" + "---|" * len(UNITS)]
    for rho in RHOS:
        got = false_alarms(runs, n_days, rho, reps)
        out.append(f"| {rho:.1f} | " + " | ".join("n/a" if got[u] is None else f"{got[u]:.1f}%" for u in UNITS) + " |")
    out += ["", "The volume contrast alone, if the busiest third of contracts moves this many times as much with a shock as the quietest:", "",
            "| share common to all underlyings | " + " | ".join(f"{x:g} times" for x in BUSY) + " |", "|---|" + "---|" * len(BUSY)]
    for rho in RHOS:
        got = [false_alarms(runs, n_days, rho, reps, busy=x)["volume contrast"] for x in BUSY]
        out.append(f"| {rho:.1f} | " + " | ".join("n/a" if g is None else f"{g:.1f}%" for g in got) + " |")
    return "\n".join(out)


def main():
    through = sys.argv[sys.argv.index("--through") + 1] if "--through" in sys.argv else None
    with hedged.SURF.open(newline="") as f:
        runs, days = calendar(csv.DictReader(f), through)
    if "--one-day" in sys.argv:
        runs = [r._replace(end=r.start + 1) for r in runs]
        print("CONTROL: every run cut to its first day, as they all were on 14-15 September 2026")
    print(f"Recorded days {days[0]} to {days[-1]}. No recorded gain is used: the gains are simulated with a true mean of zero.")
    print(table(runs, len(days)))


if __name__ == "__main__":
    main()
