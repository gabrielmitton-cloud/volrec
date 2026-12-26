"""H11a's recorded reading, computed a second time after it was recorded (26 Dec 2026).

Why it exists. Every registered reading here is computed twice, by code that shares nothing. H11a was read once by
tools/h11_reader.py and written into H11's file. This reaches the same figures by another road: the estimates come from
tools/independent_replica.py, which imports nothing from the project; Cboe's files are fetched and parsed here; the
standard error comes from sliding a window over the days, not from a sum over lags; and the test's critical values are
simulated again, with another seed and ten times the draws.

Same days, same rule and same limit as the recorded block, and no other. It prints which recorded figures it reproduces,
never an index level or a single day's gap, and exits 1 naming any figure that differs. It writes nothing.

  python docs/recheck-2026-12-26/h11a.py
"""
import csv
import io
import math
import random
import re
import statistics
import sys
from datetime import date, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import independent_replica as ir                 # noqa: E402

RATE = ir.FROZEN_RATE_PCT / 100
FIRST, LAST, AFTER_CLOSE = date(2026, 9, 14), date(2026, 11, 11), "2026-09-28"     # no market holiday falls between them
LIMIT = 1.0
FILES = "https://cdn.cboe.com/api/global/us_indices/daily_prices/{}_History.csv"
FIVE = {"SPY": "VIX", "QQQ": "VXN", "IWM": "RVX", "GLD": "GVZ", "USO": "OVX"}
H11 = ROOT / "hypotheses/2026-12-26-h11-free-feed-apple-and-new-days.md"
# Two figures come from simulated draws and cannot match to the digit: the interval's ends and p. The registered test draws
# 4,000 times, so its p moves in steps of 0.00025. Everything else must match to the last digit printed.
ROOM_ENDS, ROOM_P = 0.015, 0.001


def closes(index):
    """{ISO day: close} from Cboe's own file: a row starts with MM/DD/YYYY and ends with the close."""
    page = requests.get(FILES.format(index), timeout=30)
    page.raise_for_status()
    out = {}
    for row in csv.reader(io.StringIO(page.text)):
        if row and re.fullmatch(r"\d\d/\d\d/\d{4}", row[0]):
            m, d, y = row[0].split("/")
            out[f"{y}-{m}-{d}"] = float(row[-1])
    return out


def gaps(name, index, estimates):
    """([(estimate minus close, close)] in date order, [the days left out, each with its reason])."""
    shut, kept, out = closes(index), [], []
    for n in range((LAST - FIRST).days + 1):
        day = FIRST + timedelta(n)
        d = day.isoformat()
        if day.weekday() > 4:
            continue
        if d == AFTER_CLOSE:
            out.append(f"{d} recorded after the close")
        elif (d, name) not in estimates:
            out.append(f"{d} no snapshot")
        else:
            kept.append((estimates[(d, name)]["reg"] - shut[d], shut[d]))
    return kept, out


def spread(x):
    """(mean, its Newey-West standard error, lag). Bartlett's weights are what a sliding window gives: square the total of
    every window of lag + 1 days, the part-filled ones at both ends included, add them up and divide by lag + 1."""
    n, lag, m = len(x), int(1.3 * math.sqrt(len(x))), sum(x) / len(x)
    width, pad = lag + 1, [0.0] * (lag + 1)
    e, total, squares = pad + [v - m for v in x] + pad, 0.0, 0.0
    for i in range(width, n + width + lag):
        total += e[i] - e[i - width]
        squares += total * total
    return m, math.sqrt(squares / width) / n, lag


def null(n, draws=40000, seed=11):
    """The test's own t when there is nothing to find: series of n independent normal numbers, sorted."""
    rng, out = random.Random(seed), []
    for _ in range(draws):
        m, se, _lag = spread([rng.gauss(0, 1) for _ in range(n)])
        out.append(m / se)
    return sorted(out)


def figures(estimates):
    """({what: the words the recorded block must hold}, the interval's two ends, p)."""
    apple, left_out = gaps("AAPL", "VXAPL", estimates)
    five = {name: gaps(name, index, estimates)[0] for name, index in FIVE.items()}
    pool = [q for rows in five.values() for q in rows]
    size = [abs(g) for g, _c in apple]
    m, se, lag = spread(size)
    draws = null(len(size))
    p = sum(t <= (m - LIMIT) / se for t in draws) / len(draws)
    reach = sorted(abs(t) for t in draws)[math.ceil(0.95 * len(draws)) - 1] * se
    e = [v - m for v in size]
    rho = sum(a * b for a, b in zip(e, e[1:])) / sum(v * v for v in e)
    line = statistics.linear_regression([c for _g, c in pool], [abs(g) for g, _c in pool])
    at_apple = line.intercept + line.slope * statistics.fmean(c for _g, c in apple)
    days = {len(rows) for rows in five.values()}
    words = {
        "the five funds first": f"({statistics.fmean(abs(g) for g, _c in pool):.3f} over {len(pool)} readings on "
                                f"{'/'.join(map(str, sorted(days)))} days, {statistics.fmean(g for g, _c in pool):+.3f}, slope "
                                f"{line.slope:+.4f})",
        "the verdict": f"H11a {'HOLDS' if p < 0.05 else 'FAILS'}: Apple on H3's days",
        "the mean absolute gap": f"mean absolute gap {m:.3f} points from VXAPL's close over {len(size)} days",
        "its limit": f" that it is under {LIMIT} (holds when p is under 0.05)",
        "the signed mean": f"mean gap {statistics.fmean(g for g, _c in apple):+.3f};",
        "lag, rho and n_eff": f"lag {lag}, fixed-b; rho {rho:.2f}, n_eff {len(size) * (1 - rho) / (1 + rho):.1f})",
        "the days left out": f"not counted: {'; '.join(left_out)}\n",
        "H3c's line": f"gives {at_apple:.3f} points at Apple's average index level",
    }
    return words, (m - reach, m + reach), p


def main():
    text = H11.read_text(encoding="utf-8")
    block = text[text.index("## Result"):text.index("**Read plainly, beside the block")]
    words, ends, p = figures(ir.h3_all(RATE, LAST.isoformat()))
    off = [f"{what}: {said.strip()}" for what, said in words.items() if said not in block]
    exact = len(words) - len(off)
    told = re.search(r"95% interval of the mean absolute gap ([\d.]+) to ([\d.]+) ", block)
    apart = max(abs(a - float(b)) for a, b in zip(ends, told.groups())) if told else math.inf
    if not apart < ROOM_ENDS:
        off.append(f"the interval: {ends[0]:.3f} to {ends[1]:.3f}")
    told = re.search(r"one-sided p ([\d.]+) that", block)
    if not (told and abs(p - float(told.group(1))) < ROOM_P):
        off.append(f"its p: {p:.4f}")
    for line in off:
        print(f"  DIFFERS  {line}")
    print(f"RESULT: {exact} of {len(words)} exact figures reproduced by the second implementation. By simulation, as the test's "
          f"own are: the interval's ends within {apart:.3f}, and p {p:.4f} from ten times the draws")
    return 1 if off else 0


if __name__ == "__main__":
    sys.exit(main())
