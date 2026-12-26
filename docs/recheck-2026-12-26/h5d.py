"""H5d's recorded reading, computed a second time after it was recorded (26 Dec 2026).

Why it exists. Every registered reading here is computed twice, by code that shares nothing. H5d was read once by
tools/h5d_reader.py and written into H5's file. This reaches the same figures by another road: the estimates come from
tools/independent_replica.py, which imports nothing from the project, and the counts and the regression are written here
(a dummy for each date or name, solved by elimination; errors from the full score vectors; Student's t by integration).

Same window, same days, same cuts as the recorded block, and no other. It rebuilds each figure the block prints, in the
block's own words, and exits 1 naming any that is not there. The free feed's own files only; it writes nothing.

  python docs/recheck-2026-12-26/h5d.py
"""
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import independent_replica as ir                 # noqa: E402

RATE = ir.FROZEN_RATE_PCT / 100
FIRST, LAST, AFTER_CLOSE = "2026-09-18", "2026-11-11", "2026-09-28"
H5 = ROOT / "hypotheses/2026-09-19-h5-wing-quote-quality.md"


def readings():
    """[(day, name, empty wing bids, inflation)] for every underlying-day whose two expiries both have wide rows."""
    estimates = ir.h3_all(RATE, LAST)
    empty, legs = defaultdict(int), defaultdict(set)
    with (ROOT / "data/surface_wide.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            if FIRST <= r["date"] <= LAST and r["date"] != AFTER_CLOSE:
                key, k, s = (r["date"], r["symbol"]), float(r["strike"]), float(r["spot"])
                legs[key].add(int(r["dte"]))
                empty[key] += float(r["bid"] or 0) == 0 and (k < s if r["type"] == "P" else k > s)
    out = []
    for key in sorted(legs):
        g = estimates[key]
        if not set(g["legs"]) - legs[key]:
            out.append((*key, empty[key], (g["wide_reg"] - g["reg"]) - (g["wide_cboe"] - g["reg_cboe"])))
    return out


def inverse(a):
    n = len(a)
    m = [row[:] + [float(i == j) for j in range(n)] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        m[c] = [v / m[c][c] for v in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                m[r] = [x - m[r][c] * y for x, y in zip(m[r], m[c])]
    return [row[n:] for row in m]


def upper(t, df, steps=20000):
    """P(T > t) for Student's t: Simpson's rule on the density, folded so the tail is finite (x = t + u / (1 - u))."""
    k = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi)

    def density(u):
        return 0.0 if u >= 1 else k * (1 + (t + u / (1 - u)) ** 2 / df) ** (-(df + 1) / 2) / (1 - u) ** 2

    return (density(0) + density(1) + sum((4 if i % 2 else 2) * density(i / steps) for i in range(1, steps))) / steps / 3


def slope(rows, by=0):
    """Inflation on the count with a dummy for each date (by=0) or name (by=1), errors clustered on date."""
    size = defaultdict(int)
    for q in rows:
        size[q[by]] += 1
    use = [q for q in rows if size[q[by]] > 1]
    groups, days = sorted({q[by] for q in use}), sorted({q[0] for q in use})
    x = [[float(q[2])] + [float(q[by] == g) for g in groups] for q in use]
    y, wide = [q[3] for q in use], range(1 + len(groups))
    inv = inverse([[sum(r[a] * r[b] for r in x) for b in wide] for a in wide])
    xy = [sum(r[a] * v for r, v in zip(x, y)) for a in wide]
    b = [sum(inv[a][c] * xy[c] for c in wide) for a in wide]
    e = [v - sum(p * q for p, q in zip(r, b)) for r, v in zip(x, y)]
    pull = [sum(w * sum(x[i][a] * e[i] for i, q in enumerate(use) if q[0] == d) for a, w in enumerate(inv[0])) for d in days]
    g, n, lag = len(days), len(use), int(1.3 * math.sqrt(len(days)))
    t = b[0] / math.sqrt(sum(v * v for v in pull) * (g / (g - 1)) * ((n - 1) / (n - 2)))
    near = sum(v * v for v in pull) + 2 * sum((1 - j / (lag + 1)) * sum(pull[i] * pull[i - j] for i in range(j, g))
                                              for j in range(1, lag + 1))
    return {"b": b[0], "t": t, "p": upper(t, g - 1), "n": n, "days": g, "lag": lag, "near": b[0] / math.sqrt(near)}


def p_text(p):
    return "under 0.0001" if p < 0.0001 else f"{p:.4f}"


def lines(rows):
    """{what: the words the recorded block must hold}."""
    a, own, later = slope(rows), slope(rows, 1), slope([q for q in rows if q[0] != FIRST])
    free = [q[3] for q in rows if q[2] == 0]
    out = {"the slope": f"goes with {a['b']:+.3f} points of inflation ({a['n']} underlying-days on {a['days']} dates",
           "its t and p": f"t {a['t']:.2f}, clustered on date; one-sided p {p_text(a['p'])}",
           "no empty bid": f"{len(free)} underlying-days had no empty wing bid. Their largest inflation was {max(free):+.3f}",
           "neighbouring days": f"t {a['near']:.2f}, one-sided p", "their lag": f"lag {a['lag']}, fixed-b",
           "without 18 Sep": f"without 18 Sep, {later['b']:+.3f} (p {p_text(later['p'])})",
           "within each name": f"within each name, {own['b']:+.3f} (p {p_text(own['p'])})"}
    for n in sorted({q[1] for q in rows}):
        s, g = slope([q for q in rows if q[1] != n]), [q for q in rows if q[1] == n]
        out[f"without {n}"] = f"{n} {s['b']:+.3f} (p {p_text(s['p'])})"
        out[f"{n} alone"] = (f"{n} {len(g)} days, {sum(q[2] for q in g) / len(g):.1f} empty, "
                             f"{sum(q[3] for q in g) / len(g):+.2f}")
    return out


def main():
    text = H5.read_text(encoding="utf-8")
    block = text[text.index("**H5d HOLDS.**"):text.index("**Read plainly, beside the block")]
    want = lines(readings())
    off = [k for k, words in want.items() if words not in block]
    for k in off:
        print(f"  DIFFERS  {k}: {want[k]}")
    print(f"RESULT: {len(want) - len(off)} of {len(want)} recorded lines reproduced by the second implementation")
    return 1 if off or len(want) < 21 else 0


if __name__ == "__main__":
    sys.exit(main())
