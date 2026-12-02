"""Unit tests for H8's instrument (tools/h8_quotes.py). No network, no licensed data: synthetic data
written in the providers' REAL formats (Databento's header, padded OSI symbols, a BLANK for no bid;
the free surface's own columns). python tools/test_h8.py
"""
import importlib.util as iu
import math
import random
import sys
import tempfile
from datetime import date
from pathlib import Path

R = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(R), str(R / "tools")]
_s = iu.spec_from_file_location("h8", R / "tools/h8_quotes.py")
h8 = iu.module_from_spec(_s); _s.loader.exec_module(h8)
from calibrate import black76                      # noqa: E402
fails = []


def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if not cond:
        fails.append(name)


print("=== the arithmetic, against hand-computed answers ===")
check("ar1 of an alternating series is strongly negative (1,-1,... -> -(n-1)/n)",
      abs(h8.ar1([1, -1, 1, -1, 1, -1]) - (-5 / 6)) < 1e-12)
check("ar1 of a straight line, 1..5: lag-1 autocovariance 2 over variance 10 = +0.4",
      abs(h8.ar1([1, 2, 3, 4, 5]) - 0.4) < 1e-12)
check("n_eff at T=40, rho=0.9 is 40*0.1/1.9 = 2.105 (the methods report's example)",
      abs(h8.n_eff(40, 0.9) - 40 * 0.1 / 1.9) < 1e-12)
check("n_eff gives no credit for negative rho (T=20, rho=-0.3 -> 20)", h8.n_eff(20, -0.3) == 20)
check("n_eff never falls below 1", h8.n_eff(3, 0.99) == 1.0)
check("MDE at sd=1, n_eff=10 is 2.8/sqrt(10) = 0.885 (the report's example)",
      abs(h8.mde(1.0, 10) - 2.8 / math.sqrt(10)) < 1e-12)

print("\n=== the equivalence test ===")
Q = 4000   # the tail-wiring checks run on 4,000 draws for speed; the registered count is h8.H8_REPS (below)
rng = random.Random(7)
near0 = [rng.gauss(0.0, 0.05) for _ in range(40)]
mu, se, plo, phi, eq, ptlo, pthi = h8.tost(near0, 0.25, 3, Q)
check(f"gaps around 0 (sd 0.05) are equivalent within +/-0.25 (p {plo:.2g}, {phi:.2g})", eq)
far = [v + 0.40 for v in near0]
check("the same gaps shifted to +0.40 are NOT equivalent within +/-0.25", not h8.tost(far, 0.25, 3, Q)[4])
neg = [v - 0.40 for v in near0]
check("...nor shifted to -0.40 (both one-sided tests are live)", not h8.tost(neg, 0.25, 3, Q)[4])
noisy = [rng.gauss(0.0, 1.0) for _ in range(12)]
check("12 days of sd-1.0 noise cannot show equivalence within +/-0.25 (absence of evidence)",
      not h8.tost(noisy, 0.25, 3, Q)[4])
check("a constant series has no standard error and is never declared equivalent",
      h8.tost([0.1] * 10, 0.25, 3, Q)[4] is False and len(h8.tost([0.1] * 10, 0.25, 3, Q)) == 7)
tiny = [0.02 + 1e-12 * i for i in range(30)]
check("gaps that vary, however little, are tested and not refused as constant (Astra, 2 Dec 2026): 30 gaps 1e-12 "
      "apart near +0.02 show equivalence within +/-0.10", h8.tost(tiny, 0.10, 7, Q)[4] is True)

print("\n=== the registered choices (4 Nov 2026): the lag rule and fixed-b p-values ===")
check("the lag is the whole number nearest 1.3*sqrt(T): 8 at 41 days (8.32), 8 at 36 (7.80), 7 at 30 (7.12)",
      (h8.lag_for(41), h8.lag_for(36), h8.lag_for(30), h8.lag_for(1)) == (8, 8, 7, 1))


def at(d, lag, t_lo, t_hi):
    """d moved and a bound chosen so tost's two statistics are exactly t_lo and t_hi."""
    m = sum(d) / len(d)
    se = h8.newey_west([v - m for v in d], lag)[1]
    return [v - m + (t_lo + t_hi) / 2 * se for v in d], (t_lo - t_hi) / 2 * se


base = [rng.gauss(0.0, 1.0) for _ in range(41)]
# Lag 0: Newey-West divides by T, so its t is sqrt(T/(T-1)) times Student's t(T-1). At T = 41 the one-sided
# 5% point is therefore t(40)'s 1.68385 * sqrt(41/40) = 1.70477, and the simulated null must say p ~ 0.05.
d0, b0 = at(base, 0, 1.70477, -9.0)
r0 = h8.tost(d0, b0, 0, Q)
check(f"lag 0, T = 41: the fixed-b p at 1.70477 is ~0.05, the exact answer, within 4,000 draws' error "
      f"({r0[2]:.4f}); t(40)'s p beside it is exact ({r0[5]:.4f})",
      abs(r0[2] - 0.05) < 0.012 and abs(r0[5] - 0.04800) < 1e-4 and r0[3] == 0.0)
null8 = sorted(h8.fixed_b_null(41, 8))
q95 = null8[int(0.95 * len(null8))]
# 200,000 draws put this point at ~2.11 (checked 4 Nov 2026); 4,000 seeded draws carry about +/-0.06 here.
check(f"lag 8, T = 41: the fixed-b one-sided 5% point ({q95:.3f}) sits well above t(40)'s 1.684",
      1.95 < q95 < 2.45)
d1, b1 = at(base, 8, 1.9, -1.9)
r1 = h8.tost(d1, b1, 8, Q)
check(f"a gap 1.9 standard errors inside each bound: t(40) would call it equivalent (p {r1[5]:.3f}, "
      f"{r1[6]:.3f}), fixed-b does not ({r1[2]:.3f}, {r1[3]:.3f})",
      r1[5] < 0.05 and r1[6] < 0.05 and r1[2] > 0.05 and r1[3] > 0.05 and r1[4] is False)
q97 = null8[int(0.97 * len(null8))]
d2, b2 = at(base, 8, q97, -9.0)
r2 = h8.tost(d2, b2, 8, Q)
check(f"the lower test is ONE-sided: at the null's 97th percentile p is ~0.03 ({r2[2]:.4f}), not the "
      f"two-sided ~0.06, and the gap is equivalent", 0.02 < r2[2] < 0.04 and r2[4] is True)
d3, b3 = at(base, 8, 9.0, -q97)
r3 = h8.tost(d3, b3, 8, Q)
check(f"...and so is the upper test, in its own direction ({r3[3]:.4f}): the gaps sit near the upper bound",
      0.02 < r3[3] < 0.04 and r3[2] < 1e-3 and r3[4] is True)

print("\n=== H8's draw count, and the tie and threshold rules, on a null fixed by hand ===")
seen = []
_fbn, _nw = h8.fixed_b_null, h8.newey_west
VARY20 = [float(i) for i in range(20)]   # any gaps that vary: the stub below fixes the mean and standard error
try:
    # mean 0 and standard error 1 exactly, so the two statistics are +bound and -bound
    h8.newey_west = lambda d, lag: (0.0, 1.0, float("nan"), float("nan"))
    h8.fixed_b_null = lambda T, lag, reps=4000: seen.append((T, lag, reps)) or [0.0] * 19 + [1.0]
    tie_lo = h8.tost(VARY20, 1.0, 2)
    past = h8.tost(VARY20, 1.0 + 1e-9, 2)
    h8.fixed_b_null = lambda T, lag, reps=4000: [0.0] * 19 + [-1.0]
    tie_hi = h8.tost(VARY20, 1.0, 2)
finally:
    h8.fixed_b_null, h8.newey_west = _fbn, _nw
check("tost reads H8's own 200,000 draws by default and passes the count to the shared null",
      h8.H8_REPS == 200_000 and seen[:1] == [(20, 2, 200_000)])
check("a draw equal to the statistic counts as 'at or beyond' (p 1 in 20 = 0.05), and 0.05 is not below 0.05: "
      "not equivalent", (tie_lo[2], tie_lo[3], tie_lo[4]) == (0.05, 0.0, False))
check("...the same in the upper test's own direction", (tie_hi[2], tie_hi[3], tie_hi[4]) == (0.0, 0.05, False))
check("a hair past the tie, no draw is at or beyond either statistic: equivalent", (past[2], past[3], past[4])
      == (0.0, 0.0, True))

print("\n=== one fund, one day, from files in the providers' real formats ===")
D = "2026-10-09"
E1, E2 = date(2026, 10, 23), date(2026, 11, 20)
S, SIG = 100.0, 0.30


def rows_and_opra(shift_mid=0.0, blank_far_bids=True, side="CP"):
    rows, lines = [], ["ts_recv,ts_event,rtype,publisher_id,instrument_id,side,price,size,flags,"
                       "bid_px_00,ask_px_00,bid_sz_00,ask_sz_00,bid_pb_00,ask_pb_00,symbol"]
    for e, dte in ((E1, 14), (E2, 42)):
        T = dte / 365.0
        for K in range(70, 131, 5):
            for k in "CP":
                p = black76(k, S, float(K), T, 0.0, SIG)
                b, a = (round(p * 0.98, 4), round(p * 1.02, 4)) if p > 0.05 else (0.0, 0.05)
                osi = f"XYZ{e:%y%m%d}{k}{K * 1000:08d}"
                rows.append({"date": D, "symbol": "XYZ", "spot": str(S), "quote_time": f"{D}T18:42:10Z",
                             "expiration": e.isoformat(), "dte": str(dte), "type": k, "strike": str(float(K)),
                             "option_symbol": osi, "bid": str(b), "ask": str(a), "mid": str((b + a) / 2)})
                ob, oa = (b + shift_mid, a + shift_mid) if k in side else (b, a)   # `side`: which OPRA quotes move
                bb = "" if (b == 0 and blank_far_bids) else f"{ob:.4f}"   # Databento: no bid -> BLANK
                occ = f"XYZ   {e:%y%m%d}{k}{K * 1000:08d}"
                for mm in ("41", "42", "43", "44"):
                    lines.append(f"{D}T18:{mm}:00.000000000Z,,193,30,1,N,,0,0,{bb},{oa:.4f},1,1,1,1,{occ}")
    tmp = Path(tempfile.mkdtemp()) / f"OPRA_XYZ_{D}.csv"
    tmp.write_text("\n".join(lines) + "\n")
    return rows, h8.ore.load_opra(tmp), tmp


rows, opra, path = rows_and_opra()
x = h8.day_pair(rows, opra, 0.0)
check("the fixture's OPRA file really carries BLANK bids (the case real files have)",
      ",0,0,,0.0500," in path.read_text())
check(f"every contract matches within 120 s ({x['n_match']} of {x['n_band']})", x["n_match"] == x["n_band"])
check(f"identical quotes on both feeds give a gap of exactly 0 ({x['S0m']:.6f} vs {x['S1']:.6f})",
      x["S0m"] is not None and abs(x["S0m"] - x["S1"]) < 1e-12)
check(f"the estimate reads near the chain's 30% ({x['S1']:.2f})", abs(x["S1"] - 30.0) < 2.0)
check("an unchanged next minute gives a noise floor of exactly 0", abs(x["S1n"] - x["S1b"]) < 1e-12)
rows2, opra2, _ = rows_and_opra(shift_mid=0.02)
y = h8.day_pair(rows2, opra2, 0.0)
check(f"OPRA quoting 2 cents higher everywhere reads HIGHER, so free - OPRA < 0 ({y['S0m'] - y['S1']:+.3f})",
      y["S0m"] - y["S1"] < 0)
stale = [dict(r, quote_time=f"{D}T15:02:00Z") if i % 4 == 0 else r for i, r in enumerate(rows)]
z = h8.day_pair(stale, opra, 0.0)
check(f"a free quote hours older than every OPRA record is excluded, not matched ({z['n_match']} of {z['n_band']})",
      z["n_match"] == len(rows) - len(rows[::4]))
check("excluded contracts leave the free-only estimate S0 on the full band", z["S0"] == x["S0"])
check("an empty band gives no reading", h8.day_pair([], opra, 0.0) is None)
check("the reading carries the snapshot minute it priced at (tools/h8_index.py reads the index there)",
      x["T"] == h8.ore.snapshot_minute(rows) and x["T"] is not None)
check("at the snapshot minute, identical quotes also give a gap of exactly 0",
      x["S0s"] is not None and abs(x["S0s"] - x["S1s"]) < 1e-12 and x["n_snap"] == x["n_band"])
check("a stale free quote is KEPT at the snapshot minute (the user's view) though dropped by the quote-time match",
      z["n_snap"] == len(rows) and z["n_match"] < len(rows))

print("\n=== item 7: the snapshot gap split by side (descriptive; H8-DRAFT, 5 Nov 2026) ===")
check("identical quotes on both feeds give both mixed estimates equal to S0s and S1s",
      all(abs(x[k] - x["S0s"]) < 1e-12 for k in ("MPs", "MCs", "S1s")))
yp = h8.day_pair(*rows_and_opra(shift_mid=0.02, side="P")[:2], 0.0)
gp = yp["S0s"] - yp["S1s"]
check(f"OPRA's PUTS 2 cents higher, calls the same: the gap ({gp:+.4f}) is all put part in both orders "
      f"(puts first {yp['S0s'] - yp['MPs']:+.4f}, calls first {yp['MCs'] - yp['S1s']:+.4f}), call part 0",
      gp < 0 and abs((yp["S0s"] - yp["MPs"]) - gp) < 1e-12 and abs((yp["MCs"] - yp["S1s"]) - gp) < 1e-12
      and abs(yp["MPs"] - yp["S1s"]) < 1e-12 and abs(yp["S0s"] - yp["MCs"]) < 1e-12)
yc = h8.day_pair(*rows_and_opra(shift_mid=0.02, side="C")[:2], 0.0)
gc = yc["S0s"] - yc["S1s"]
check(f"OPRA's CALLS 2 cents higher, puts the same: the gap ({gc:+.4f}) is all call part in both orders, put part 0",
      gc < 0 and abs((yc["S0s"] - yc["MCs"]) - gc) < 1e-12 and abs((yc["MPs"] - yc["S1s"]) - gc) < 1e-12
      and abs(yc["MCs"] - yc["S1s"]) < 1e-12 and abs(yc["S0s"] - yc["MPs"]) < 1e-12)
check(f"both sides 2 cents higher: each order's two parts add up to the gap ({y['S0s'] - y['S1s']:+.4f}), and "
      "both sides carry some of it", all(abs((y["S0s"] - m) + (m - y["S1s"]) - (y["S0s"] - y["S1s"])) < 1e-12
                                         for m in (y["MPs"], y["MCs"]))
      and y["S0s"] - y["MPs"] < 0 and y["MPs"] - y["S1s"] < 0)
fake = [{"S0s": 20.0, "S1s": 19.0, "MPs": 19.75, "MCs": 19.125},     # gap  1.0: puts first .25/.75, calls first .875/.125
        {"S0s": 18.0, "S1s": 18.5, "MPs": 18.375, "MCs": 17.75},     # gap -0.5: -.375/-.125, .25/-.75
        {"S0s": 21.0, "S1s": 20.0, "MPs": 20.0, "MCs": 21.0},        # gap  1.0: 1/0, 0/1
        {"S0s": 20.0, "S1s": None, "MPs": 19.0, "MCs": 19.0},        # left out: an estimate missing
        {"S0s": float("nan"), "S1s": 19.0, "MPs": 19.0, "MCs": 19.0},  # left out: not finite
        {"S0s": 20.0, "S1s": 19.0, "MPs": float("inf"), "MCs": 19.0},
        {"S0s": 20.0, "S1s": 19.0, "MPs": 19.5}]                      # left out: no MCs at all
sd7 = h8.sides(fake)
want = {"gap": (1.5 / 3, 2.5 / 3), ("puts_first", "put"): (0.875 / 3, 1.625 / 3),
        ("puts_first", "call"): (0.625 / 3, 0.875 / 3), ("calls_first", "call"): (1.125 / 3, 1.125 / 3),
        ("calls_first", "put"): (0.375 / 3, 1.875 / 3)}
got7 = {k: (sd7[k] if k == "gap" else sd7[k[0]][k[1]]) for k in want}
check("the split's means and mean absolutes match hand-computed answers, on the 3 of 7 days with all four "
      "estimates finite", sd7["n"] == 3 and all(abs(a - b) < 1e-12 for k in want for a, b in zip(got7[k], want[k])))
import contextlib, io
days7 = [dict(f, n_match=10, n_band=10, S0m=f["S0s"], S1=f["S1s"], S1n=1.0, S1b=1.0) for f in fake[:3]]
with contextlib.redirect_stdout(io.StringIO()) as out7:
    h8.summarise("XYZ", days7, 1)
line7 = [ln for ln in out7.getvalue().splitlines() if "by side" in ln]
check("the report prints the split beside the gap, both orders, labelled descriptive",
      len(line7) == 1 and "item 7, descriptive" in line7[0] and "puts first - put +0.292 (|.| 0.542), call +0.208 "
      "(|.| 0.292); calls first - call +0.375 (|.| 0.375), put +0.125 (|.| 0.625); gap +0.500  (3 days)" in line7[0])


def report_of(days):
    with contextlib.redirect_stdout(io.StringIO()) as o:
        h8.summarise("XYZ", days, 1)
    return o.getvalue()


sparse = [dict(d, n_match=0, S0m=None, S1=None, S1n=None, S1b=None) for d in days7]   # no quote-time pair at all
r7 = report_of(sparse)
check("the split is reported on its own sample even when the fund has too few quote-time pairs (Astra, 5 Nov)",
      "too few to summarise" in r7 and "call +0.375 (|.| 0.375), put +0.125 (|.| 0.625); gap +0.500  (3 days)" in r7)
check("...with no minimum of its own: one eligible fund-day is reported, as one day",
      "puts first - put +0.250 (|.| 0.250), call +0.750 (|.| 0.750); calls first - call +0.875 (|.| 0.875), "
      "put +0.125 (|.| 0.125); gap +1.000  (1 days)" in report_of(sparse[:1] + [dict(sparse[0], MCs=None)]))
check("...and a fund with no eligible fund-day says so instead of printing numbers",
      "by side (item 7, descriptive): no fund-day with all four estimates finite" in report_of([dict(sparse[0], MPs=None)]))


def rows_and_opra_snap(put_snap, call_snap):
    """Item 7's harder fixture (Astra, 5 Nov). Free quotes stamped 18:42:40, so the quote-time match takes OPRA's
    18:43 record and the snapshot minute (18:42, the median quote time) its own. Only OPRA's 18:42 quotes move,
    by side. Every 4th free quote is stale (15:02: matched only at the snapshot minute). The 125-strike contracts
    are quoted by OPRA only at 18:44:30 - inside 120 s of their quote time, outside 120 s of the snapshot
    minute - so they are in the quote-time set and not the snapshot set."""
    rows, lines = [], ["ts_recv,ts_event,rtype,publisher_id,instrument_id,side,price,size,flags,"
                       "bid_px_00,ask_px_00,bid_sz_00,ask_sz_00,bid_pb_00,ask_pb_00,symbol"]
    snapq = {}
    for e, dte in ((E1, 14), (E2, 42)):
        for K in range(70, 131, 5):
            for k in "CP":
                p = black76(k, S, float(K), dte / 365.0, 0.0, SIG)
                b, a = (round(p * 0.98, 4), round(p * 1.02, 4)) if p > 0.05 else (0.0, 0.05)
                osi = f"XYZ{e:%y%m%d}{k}{K * 1000:08d}"
                qt = f"{D}T15:02:00Z" if len(rows) % 4 == 0 else f"{D}T18:42:40Z"
                rows.append({"date": D, "symbol": "XYZ", "spot": str(S), "quote_time": qt, "expiration": e.isoformat(),
                             "dte": str(dte), "type": k, "strike": str(float(K)), "option_symbol": osi,
                             "bid": str(b), "ask": str(a), "mid": str((b + a) / 2)})
                occ = f"XYZ   {e:%y%m%d}{k}{K * 1000:08d}"
                sh = put_snap if k == "P" else call_snap
                at_min = {mm: (b + (sh if mm == "42" else 0.0), a + (sh if mm == "42" else 0.0))
                          for mm in ("41", "42", "43", "44")} if K != 125 else {"44:30": (b, a)}
                for mm, (ob, oa) in at_min.items():
                    stamp = f"18:{mm}.000000000Z" if ":" in mm else f"18:{mm}:00.000000000Z"
                    lines.append(f"{D}T{stamp},,193,30,1,N,,0,0,{'' if b == 0 else f'{ob:.4f}'},{oa:.4f},1,1,1,1,{occ}")
                if K != 125:                       # OPRA's snapshot-minute quote, as the file will read back
                    ob, oa = at_min["42"]
                    bb = 0.0 if b == 0 else float(f"{ob:.4f}")
                    snapq[osi] = dict(rows[-1], bid=str(bb), ask=str(float(f"{oa:.4f}")),
                                      mid=str((bb + float(f"{oa:.4f}")) / 2.0))
    tmp = Path(tempfile.mkdtemp()) / f"OPRA_XYZ_{D}.csv"
    tmp.write_text("\n".join(lines) + "\n")
    return rows, h8.ore.load_opra(tmp), snapq


rs, os_, snapq = rows_and_opra_snap(0.02, 0.03)
xs = h8.day_pair(rs, os_, 0.0)
v7 = lambda rows: h8.modelfree.model_free_30d(rows, 0.0)[0]
in_s = [r for r in rs if r["option_symbol"] in snapq]           # the snapshot set, assembled by hand
check(f"the harder fixture's sets are as built: the quote-time set skips the stale quotes ({xs['n_match']}), the "
      f"snapshot set skips the 125-strike contracts and keeps the stale ones ({xs['n_snap']})",
      xs["T"].minute == 42 and xs["n_match"] == sum(r["quote_time"].endswith("18:42:40Z") for r in rs)
      and xs["n_snap"] == len(in_s) == len(rs) - 4)
check("both mixes equal the estimator on inputs assembled by hand: the snapshot set, OPRA's 18:42 quote on the "
      "one side, the free quote on the other (so not the quote-time set, nor OPRA's 18:43 quotes)",
      abs(xs["MPs"] - v7([snapq[r["option_symbol"]] if r["type"] != "C" else r for r in in_s])) < 1e-12
      and abs(xs["MCs"] - v7([snapq[r["option_symbol"]] if r["type"] == "C" else r for r in in_s])) < 1e-12
      and abs(xs["S1s"] - v7([snapq[r["option_symbol"]] for r in in_s])) < 1e-12 and abs(xs["S0s"] - v7(in_s)) < 1e-12)
pf7, cf7 = xs["S0s"] - xs["MPs"], xs["MCs"] - xs["S1s"]
check(f"with both sides moved, the order matters (put part {pf7:+.4f} puts first, {cf7:+.4f} calls first) and each "
      "order still adds up to the gap", abs(pf7 - cf7) > 1e-6
      and all(abs((xs["S0s"] - m) + (m - xs["S1s"]) - (xs["S0s"] - xs["S1s"])) < 1e-12 for m in (xs["MPs"], xs["MCs"])))

print("\n=== item 5: free minus OPRA at the money, bid / ask / mid (descriptive; H8-DRAFT, 12 Oct and 4 Nov 2026) ===")
Q5 = date(2026, 11, 30)
SURFACE_COLS = ("date,symbol,spot,quote_time,expiration,dte,type,strike,moneyness,option_symbol,bid,ask,mid,volume,"
                "open_interest,open_interest_date,iv,delta,gamma,theta,vega,rho").split(",")   # surface.csv's header


def atm_fixture():
    """Free rows in surface.csv's own columns and number formats (moneyness = strike / spot to six places, whole
    days, a BLANK vega as the real file writes one, a zero bid written "0"), and an OPRA file in Databento's layout
    (a BLANK for no bid) quoting 14 s before the free quotes' own stamp (nanoseconds, as the free feed writes)."""
    spec = [  # type, strike, days, vega, free bid, free ask, OPRA bid, OPRA ask (None: OPRA has no record)
        ("C", 100.0, 30, "0.1", "1.0", "1.1", "0.99", "1.06"),   # kept: +0.1, +0.4, +0.25 points
        ("C", 98.0, 20, "0.2", "2.0", "2.2", "2.0", "2.1"),      # kept, both edges (0.98, 20 days): 0, +0.5, +0.25
        ("C", 102.0, 45, "0.05", "0", "0.4", "", "0.39"),        # kept, both edges (1.02, 45 days), no bid on either: 0, +0.2, +0.1
        ("C", 97.0, 30, "0.1", "1.0", "1.1", "0.9", "1.0"),      # left out: moneyness 0.97
        ("C", 103.0, 30, "0.1", "1.0", "1.1", "0.9", "1.0"),     # left out: moneyness 1.03
        ("C", 99.0, 19, "0.1", "1.0", "1.1", "0.9", "1.0"),      # left out: 19 days
        ("C", 101.0, 46, "0.1", "1.0", "1.1", "0.9", "1.0"),     # left out: 46 days
        ("P", 100.0, 30, "", "1.0", "1.1", "0.9", "1.0"),        # left out: no vega (blank)
        ("P", 99.0, 30, "0.1", "1.0", "1.1", None, None),        # left out: OPRA has no record of it
    ]
    rows, lines = [], ["ts_recv,ts_event,rtype,publisher_id,instrument_id,side,price,size,flags,"
                       "bid_px_00,ask_px_00,bid_sz_00,ask_sz_00,bid_pb_00,ask_pb_00,symbol"]
    for k, K, dte, vega, fb, fa, ob, oa in spec:
        e = Q5 + timedelta(days=dte)
        osi = f"XYZ{e:%y%m%d}{k}{int(K * 1000):08d}"
        row = dict.fromkeys(SURFACE_COLS, "")
        row.update({"date": Q5.isoformat(), "symbol": "XYZ", "spot": "100.0", "quote_time": f"{Q5}T19:40:14.61412264Z",
                    "expiration": e.isoformat(), "dte": str(dte), "type": k, "strike": str(K),
                    "moneyness": f"{K / 100.0:.6f}", "option_symbol": osi, "bid": fb, "ask": fa,
                    "mid": str((float(fb) + float(fa)) / 2), "vega": vega})
        rows.append(row)
        if oa is not None:
            lines.append(f"{Q5}T19:40:00.000000000Z,,193,30,1,N,,0,0,{ob},{oa},1,1,1,1,XYZ   {e:%y%m%d}{k}{int(K * 1000):08d}")
    tmp = Path(tempfile.mkdtemp()) / f"OPRA_XYZ_{Q5}.csv"
    tmp.write_text("\n".join(lines) + "\n")
    return rows, h8.ore.load_opra(tmp)


from datetime import timedelta                     # noqa: E402
qrows, qopra = atm_fixture()
q5 = h8.quote_gaps(qrows, h8.priced(qrows, qopra))
want5 = [(0.1, 0.4, 0.25), (0.0, 0.5, 0.25), (0.0, 0.2, 0.1)]
check("at the money (moneyness 0.98-1.02, 20-45 days, both edges in), free - OPRA over the free vega, in points, "
      "for bid, ask and mid (each feed's (bid + ask) / 2); a blank OPRA bid and a free \"0\" are both zero bids",
      len(q5) == 3 and all(abs(a - b) < 1e-9 for g, w in zip(q5, want5) for a, b in zip(g, w)))
check("left out: moneyness 0.97 and 1.03, 19 and 46 days, a blank vega, a contract OPRA does not quote within 120 s",
      len(q5) == 3 and len(qrows) == 9)
qd = h8.day_pair(qrows, qopra, 0.0)
check("each fund-day's reading carries item 5's contracts, priced at the free quote's own time (H8's quote-time match)",
      qd is not None and qd["Q"] == q5)
ql = h8.quote_line([{"Q": q5[:1]}, {"Q": q5[1:]}, {}])
check("the report line pools every kept contract over the fund-days and prints the three medians and the count",
      "bid / ask / mid (item 5, descriptive): median free - OPRA +0.000 / +0.400 / +0.250 points  (3 contracts)" in ql)
check("...medians, not means (the means would read +0.033 / +0.367 / +0.200)", "+0.033" not in ql and "+0.367" not in ql)
check("...and a fund with no kept contract says so instead of printing numbers",
      h8.quote_line([{"Q": []}, {}]).endswith("bid / ask / mid (item 5, descriptive): no at-the-money contract matched"))


def atm_files():
    """Item 5 through the files H8 really reads (Astra, 2 Dec 2026): the free rows written to a surface.csv under its
    real header and read back by opra_reference.recorded, and an OPRA file in Databento's layout, in one new folder.
    A is quoted by OPRA at its own quote time (19:38:30) and, at other prices, at the snapshot minute (19:40); B's one
    OPRA record is exactly 120 s before its quote time (kept), C's 121 s (left out at its own time, though inside
    120 s of the snapshot minute); D, E and F have a zero, a negative and a blank free vega."""
    import csv
    t0 = f"{Q5}T19:40:14.614122Z"
    spec = [  # type, strike, vega, free bid, free ask, free quote time, OPRA's records (time, bid, ask)
        ("C", 100.0, "0.1", "1.0", "1.1", f"{Q5}T19:38:30Z", [("19:38:30", "0.98", "1.05"), ("19:40:00", "0.9", "0.95")]),
        ("C", 99.0, "0.1", "1.0", "1.1", t0, [("19:38:14.614122", "0.95", "1.0")]),
        ("C", 101.0, "0.1", "1.0", "1.1", t0, [("19:38:13.614122", "0.95", "1.0")]),
        ("P", 100.0, "0", "1.0", "1.1", t0, [("19:40:14.614122", "0.9", "1.0")]),
        ("P", 101.0, "-0.1", "1.0", "1.1", t0, [("19:40:14.614122", "0.9", "1.0")]),
        ("P", 99.0, "", "1.0", "1.1", t0, [("19:40:14.614122", "0.9", "1.0")]),
    ]
    root, rows = Path(tempfile.mkdtemp()), []
    lines = ["ts_recv,ts_event,rtype,publisher_id,instrument_id,side,price,size,flags,"
             "bid_px_00,ask_px_00,bid_sz_00,ask_sz_00,bid_pb_00,ask_pb_00,symbol"]
    e = Q5 + timedelta(days=30)
    for k, K, vega, fb, fa, qt, recs in spec:
        row = dict.fromkeys(SURFACE_COLS, "")
        row.update({"date": Q5.isoformat(), "symbol": "XYZ", "spot": "100.0", "quote_time": qt,
                    "expiration": e.isoformat(), "dte": "30", "type": k, "strike": str(K),
                    "moneyness": f"{K / 100.0:.6f}", "option_symbol": f"XYZ{e:%y%m%d}{k}{int(K * 1000):08d}",
                    "bid": fb, "ask": fa, "mid": str((float(fb) + float(fa)) / 2), "vega": vega})
        rows.append(row)
        for ts, ob, oa in recs:
            stamp = ts if "." in ts else ts + ".000000"
            lines.append(f"{Q5}T{stamp}000Z,,193,30,1,N,,0,0,{ob},{oa},1,1,1,1,XYZ   {e:%y%m%d}{k}{int(K * 1000):08d}")
    (root / "data").mkdir()
    with (root / "data" / "surface.csv").open("w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=SURFACE_COLS)
        wr.writeheader()
        wr.writerows(rows)
    (root / f"OPRA_XYZ_{Q5}.csv").write_text("\n".join(lines) + "\n")
    return root


qroot = atm_files()
_root5, _dd5 = h8.ore.ROOT, h8.ore.DATA_DIR
h8.ore.ROOT, h8.ore.DATA_DIR = qroot, qroot
try:
    got5 = h8.fund_days("XYZ", 0.0)
finally:
    h8.ore.ROOT, h8.ore.DATA_DIR = _root5, _dd5
x5 = got5[0][1] if len(got5) == 1 else {}
check("the fixture is the hard case it claims: snapshot minute 19:40; five contracts matched at their own quote time "
      "(not C), six at the snapshot minute (C too)",
      len(got5) == 1 and got5[0][0] == Q5.isoformat() and x5.get("T") is not None and x5["T"].minute == 40
      and x5["n_match"] == 5 and x5["n_snap"] == 6)
want5f = [(0.2, 0.5, 0.35), (0.5, 1.0, 0.75)]
check("item 5 read from the real files: A at its own quote time, not at the snapshot minute; B, exactly 120 s away, "
      "kept and C, 121 s away, left out; zero, negative and blank vegas left out - (0.2, 0.5, 0.35) and (0.5, 1.0, "
      "0.75) by hand (Astra, 2 Dec)", len(x5.get("Q") or ()) == 2
      and all(abs(a - b) < 1e-9 for g, w in zip(x5["Q"], want5f) for a, b in zip(g, w)))

print("\n=== the purchase trim keeps exactly what H8 reads ===")
ore = h8.ore
raw = path.read_text()
keep = {ore.compact(r["option_symbol"]) for r in rows[:10]}
tr = ore.h8_trim(raw, keep)
check("the trimmed file keeps Databento's header line", tr.splitlines()[0] == raw.splitlines()[0])
check("it keeps every line of the kept contracts and no other",
      len(tr.splitlines()) - 1 == sum(1 for ln in raw.splitlines()[1:] if ore.compact(ln.rsplit(",", 1)[-1]) in keep))
tmp2 = path.with_name("OPRA_XYZ_trim.csv"); tmp2.write_text(tr)
o2 = ore.load_opra(tmp2)
check("kept contracts read back identically (blank bids still blank -> zero)",
      all(o2[k] == opra[k] for k in keep) and any(rec[1] is None for k in keep for rec in o2[k]))
check("the full-chain funds are not trimmed while H7's window runs, and are after it",
      not ore.h8_trims("2026-10-20", "USO") and ore.h8_trims("2026-11-12", "USO") and ore.h8_trims("2026-10-20", "SPY"))

print("\n=== H8's window and its registered reading (2 Dec 2026) ===")
import inspect                                     # noqa: E402
import statistics as st8                           # noqa: E402
check("the window is 7 Dec 2026 to 29 Jan 2027 (moved from 1 Dec: H8 was not registered before 1 Dec)",
      h8.WINDOW == ("2026-12-07", "2027-01-29"))
WD = h8.window_days()
check(f"its trading days come from the project's one calendar: 37, 18 in December and 19 in January, with no "
      f"Christmas, New Year's Day or Martin Luther King Day ({len(WD)})",
      len(WD) == 37 and sum(d < "2027" for d in WD) == 18 and (WD[0], WD[-1]) == ("2026-12-07", "2027-01-29")
      and not {"2026-12-25", "2027-01-01", "2027-01-18"} & set(WD) and WD == sorted(WD))
check("the bound and the minimum are the approved ones (H8-DRAFT items 1 and 4: 0.10 points, 30 days)",
      h8.BOUND == 0.10 and h8.MIN_DAYS == 30)
D7, D8, D9 = "2026-12-07", "2026-12-08", "2026-12-09"
g8 = lambda s0, s1: {"S0s": s0, "S1s": s1}
w = h8.window_reading({"SPY": [("2026-12-04", g8(30.0, 20.0)), (D8, g8(17.0, 17.5)), (D7, g8(17.25, 17.0))]},
                      calendar=[D7, D8, D9])
check("each window day gives S0s - S1s, in date order whatever order the days come in",
      w["SPY"]["gaps"] == [(D7, 0.25), (D8, -0.5)])
check("a fund-day before the window is left out entirely (4 Dec is a pilot day: H8 is registered after it)",
      all(d != "2026-12-04" for d, _ in w["SPY"]["gaps"] + w["SPY"]["missing"]))
check("a window trading day with no fund-day is listed as not measured, once, and never filled",
      w["SPY"]["missing"] == [(D9, h8.NO_FUND_DAY)])
check("all eight funds are read, and a fund with no fund-day lists every window day",
      set(w) == set(h8.FUNDS) and all(w[f]["missing"] == [(d, h8.NO_FUND_DAY) for d in (D7, D8, D9)]
                                      for f in h8.FUNDS if f != "SPY"))
w = h8.window_reading({"QQQ": [(D7, g8(None, 20.0)), (D8, g8(20.0, None)), (D9, g8(None, None))]},
                      calendar=[D7, D8, D9])
check("a day with only one feed's estimate is not measured, with the feed named: both feeds cover the same days",
      not w["QQQ"]["gaps"] and w["QQQ"]["missing"] == [(D7, "no free estimate at the snapshot minute"),
                                                       (D8, "no OPRA estimate at the snapshot minute"),
                                                       (D9, "neither feed has an estimate at the snapshot minute")])
w = h8.window_reading({"IWM": [(D7, g8(float("nan"), 20.0)), (D8, g8(20.0, float("inf"))), (D9, g8(20.5, 20.0))]},
                      calendar=[D7, D8, D9])
check("an estimate that is not a finite number leaves the day not measured",
      w["IWM"]["gaps"] == [(D9, 0.5)]
      and w["IWM"]["missing"] == [(D7, "an estimate is not a finite number"), (D8, "an estimate is not a finite number")])
check("every expected day is in exactly one place for every fund (measured or not measured)",
      all(sorted([d for d, _ in x["gaps"]] + [d for d, _ in x["missing"]]) == [D7, D8, D9] for x in w.values()))
w = h8.window_reading({})
check("with the real calendar and no fund-day, every fund lists all 37 window days, each once",
      all(not x["gaps"] and [d for d, _ in x["missing"]] == WD for x in w.values()))


def raises(fn, *a, **k):
    """The SystemExit message when fn refuses; None when it returns; any other exception named, so a crash reads as
    a FAIL of the check that expected a refusal, never as a pass and never as the end of this script."""
    try:
        fn(*a, **k)
    except SystemExit as e:
        return str(e)
    except Exception as e:                         # noqa: BLE001
        return f"CRASH {type(e).__name__}: {e}"
    return None


def attempt(fn, *a, **k):
    """fn's result, or None if it raised (an old signature, say): the check that reads it then FAILs."""
    try:
        return fn(*a, **k)
    except Exception:                              # noqa: BLE001
        return None


XMAS = "2026-12-25"
check("H8's window is its trading-day calendar, not the span between its ends (Astra, 2 Dec 2026): 7 Dec and 29 Jan "
      "are window days; 25 Dec and 18 Jan (holidays inside the span), 4 Dec and 1 Feb are not",
      h8.in_window(D7) and h8.in_window("2027-01-29") and not h8.in_window(XMAS) and not h8.in_window("2027-01-18")
      and not h8.in_window("2026-12-04") and not h8.in_window("2027-02-01"))
hol = h8.window_reading({"SPY": [(XMAS, g8(20.05, 20.0))] + [(d, g8(20.0 + 0.001 * i, 20.0)) for i, d in enumerate(WD[:29])]})
check("a finite reading dated 25 Dec is never counted: a fund with 29 calendar days stays at 29 and is not measured, "
      "instead of reaching 30", len(hol["SPY"]["gaps"]) == 29
      and all(d != XMAS for d, _ in hol["SPY"]["gaps"] + hol["SPY"]["missing"])
      and h8.verdict(hol["SPY"], reps=Q)["measured"] is False)
check("...and each fund's measured and not-measured days are exactly the 37 calendar days, each once",
      all(sorted([d for d, _ in x["gaps"]] + [d for d, _ in x["missing"]]) == WD for x in hol.values()))
dup = raises(h8.window_reading, {"SPY": [(D7, g8(20.25, 20.0)), (D8, g8(20.0, 20.0)), (D7, g8(20.0, 20.5))]},
             calendar=[D7, D8])
check("two readings for one fund and day are refused, naming both (Astra, 2 Dec): which one counted would depend on "
      "their order", dup is not None and "has two readings for" in dup and "SPY" in dup and D7 in dup)
w = attempt(h8.window_reading, {"SPY": [(D7, g8(20.1, 20.0))]}, calendar=[D7, D8],
            why_absent=lambda s, d: f"no reading for {s} on {d}")
check("a day with no fund-day takes its reason from the reading's caller (window_main knows which source is missing)",
      w is not None and w["SPY"]["missing"] == [(D8, "no reading for SPY on 2026-12-08")]
      and w["QQQ"]["missing"] == [(D7, "no reading for QQQ on 2026-12-07"), (D8, "no reading for QQQ on 2026-12-08")])

rng8 = random.Random(8)
near = [0.02 + rng8.gauss(0.0, 0.01) for _ in range(30)]
days30 = {"gaps": list(zip(WD, near)), "missing": []}
v = h8.verdict(days30, reps=Q)
check(f"30 measured days: measured, lag 7 (the rule at T = 30), mean = the gaps' mean ({v.get('mean', 0):+.4f})",
      v["measured"] and v["T"] == 30 and v["lag"] == 7 and abs(v["mean"] - st8.mean(near)) < 1e-12)
check(f"gaps around +0.02 (sd 0.01) show equivalence within +/-0.10 (p {v['p_lower']:.2g}, {v['p_upper']:.2g})",
      v["equivalent"] is True)
v = h8.verdict({"gaps": list(zip(WD, near[:29])), "missing": []}, reps=Q)
check("29 measured days: not measured, never counted as equivalent (H8-DRAFT item 4)",
      v == {"T": 29, "measured": False, "equivalent": False})
edge = [0.12 + rng8.gauss(0.0, 0.005) for _ in range(37)]
v = h8.verdict({"gaps": list(zip(WD, edge)), "missing": []}, reps=Q)
check(f"gaps at +0.12 (sd 0.005) over 37 days do NOT show equivalence within +/-0.10 (lag {v['lag']}, upper p "
      f"{v['p_upper']:.2g}), though they would within +/-0.25",
      v["measured"] and v["lag"] == 8 and v["equivalent"] is False and v["p_upper"] >= 0.05
      and h8.tost(edge, 0.25, 8, Q)[4] is True)
flat = {f: {"T": 0, "measured": False, "equivalent": False} for f in h8.FUNDS}
flat["GLD"] = h8.verdict({"gaps": list(zip(WD, [0.03] * 35)), "missing": []}, reps=Q)
NOMISS = {f: {"missing": []} for f in h8.FUNDS}
gld_line = lambda rd: next((ln for ln in h8.window_report(NOMISS, rd, 37).splitlines() if ln.startswith("  GLD ")), "")
flat_line = gld_line(flat)
check("gaps that do not vary (no standard error) never show equivalence, and the line says why",
      flat["GLD"]["equivalent"] is False and flat["GLD"]["T"] == 35
      and flat_line.endswith("does not show equivalence (the gaps do not vary: no standard error)"))
_nw9 = h8.newey_west
try:
    h8.newey_west = lambda d, lag: (0.02, float("nan"), float("nan"), float("nan"))
    vnan = h8.verdict({"gaps": list(zip(WD, near)), "missing": []}, reps=Q)
finally:
    h8.newey_west = _nw9
check("gaps that vary but get no valid standard error never show equivalence either, with their own reason - not "
      "'do not vary' (Astra, 2 Dec)", vnan["equivalent"] is False
      and gld_line(dict(flat, GLD=vnan)).endswith("does not show equivalence (no valid standard error)"))
VARY37 = [float(i) for i in range(37)]
nw6, fb6 = h8.newey_west, h8.fixed_b_null
try:
    h8.newey_west = lambda d, lag: (0.0, 1.0, float("nan"), float("nan"))   # at bound 1 the statistics are +1 and -1
    h8.fixed_b_null = lambda T, lag, reps=4000: [2.0] * 9_999 + [-2.0] * 123 + [0.0] * (200_000 - 10_122)
    below = h8.verdict({"gaps": list(zip(WD, VARY37)), "missing": []}, bound=1.0)
    h8.fixed_b_null = lambda T, lag, reps=4000: [2.0] * 10_000 + [-2.0] * 123 + [0.0] * (200_000 - 10_123)
    at05 = h8.verdict({"gaps": list(zip(WD, VARY37)), "missing": []}, bound=1.0)
finally:
    h8.newey_west, h8.fixed_b_null = nw6, fb6
rep6 = h8.window_report(NOMISS, dict(flat, SPY=below, IWM=at05), 37).splitlines()
l6 = lambda f: next((ln for ln in rep6 if ln.startswith(f"  {f} ")), "")
check("fixed-b p-values print to six places, each under its own label: 9,999 of 200,000 draws reads 0.049995 and "
      "shows equivalence, 10,000 reads 0.050000 and does not (to four places both read 0.0500; Astra, 2 Dec)",
      "p lower 0.049995  p upper 0.000615" in l6("SPY") and l6("SPY").endswith("shows equivalence")
      and "p lower 0.050000  p upper 0.000615" in l6("IWM") and l6("IWM").endswith("does not show equivalence"))
check("H8's own 200,000 draws are the default for the reading and its run (H8-DRAFT item 2)",
      inspect.signature(h8.verdict).parameters["reps"].default == h8.H8_REPS == 200_000
      and inspect.signature(h8.window_main).parameters["reps"].default == h8.H8_REPS)
w7 = [(D7, {"Q": q5[:1], "S0s": 20.3, "S1s": 20.0, "MPs": 20.1, "MCs": 20.2}),
      (D8, {"Q": q5[1:], "S0s": 20.1, "S1s": 20.0, "MPs": 20.0, "MCs": 20.1})]
dr = h8.descriptive_report({"SPY": [("2026-12-04", {"Q": [(9.0, 9.0, 9.0)], "S0s": 29.0, "S1s": 20.0, "MPs": 25.0,
                                                    "MCs": 21.0})] + w7})
drl = dr.splitlines()
check("items 5 and 7 over the window: per fund, in order, a heading and the two lines, each on its own sample",
      [ln for ln in drl if not ln.startswith("        ")] == [f"  {f}:" for f in h8.FUNDS] and len(drl) == 24)
check("SPY's lines read its window fund-days only (4 Dec, a pilot day, never reaches them)",
      drl[1] == h8.quote_line([x for _, x in w7]) and "(3 contracts)" in drl[1]
      and drl[2] == h8.side_line([x for _, x in w7]) and "gap +0.200  (2 days)" in drl[2])
check("a fund with no fund-day says so on both lines",
      drl[4].endswith("no at-the-money contract matched") and drl[5].endswith("no fund-day with all four estimates finite"))
drh = h8.descriptive_report({"SPY": w7 + [(XMAS, {"Q": [(9.0, 9.0, 9.0)], "S0s": 29.0, "S1s": 20.0, "MPs": 25.0,
                                                  "MCs": 21.0})]})
check("a fund-day dated 25 Dec never reaches the descriptive readings either", drh.splitlines()[1:3] == drl[1:3])
dup2 = raises(h8.descriptive_report, {"QQQ": w7 + w7[:1]})
check("...and two readings for one fund and day are refused there too",
      dup2 is not None and "has two readings for" in dup2 and "QQQ" in dup2 and D7 in dup2)

print("\n=== the reading's run: refused until the window has closed, fixed wording, aggregates only ===")
import os                                          # noqa: E402
import subprocess                                  # noqa: E402
from datetime import datetime, timezone            # noqa: E402
import panel_health as PH                          # noqa: E402
_fd8 = h8.fund_days                                # the real one, restored after the stubs below
spy = [("2026-12-04", g8(99.0, 1.0))] + [(d, g8(20.0 + x, 20.0)) for d, x in zip(WD, near + near[:7])]
iwm = [(d, g8(20.0 + x, 20.0)) for d, x in zip(WD, edge)]
uso = [(d, g8(20.01, 20.0)) for d in WD[:29]]
DATA = {"SPY": spy, "IWM": iwm, "USO": uso, "QQQ": list(w7)}
FREE = sorted({(d, f) for f, xs in DATA.items() for d, _ in xs})


def run_window(today, data, free=None, files=None, rate=0.0391, reps=None, after=(), clock=None):
    """window_main with every outside source replaced, so neither this test nor any mutant of the code can read a real
    file: h8_days (the free snapshots, the fund-days the buyer buys) gives `free` (default: every fund-day in `data`);
    the OPRA folder is a new one holding an empty file for each of `files` (default: every free fund-day); fund_days
    returns `data`'s fund-days whose file is there and that were not recorded after the close, as the real one reads;
    the rate is `rate`; `after` days count as recorded after the close; `clock` replaces the module's date and
    datetime. -> (exit code or None, printed text, refusal or None, the fund_days calls)."""
    calls, folder = [], Path(tempfile.mkdtemp())
    free = sorted({(d, f) for f, xs in data.items() for d, _ in xs} if free is None else free)
    for d, f in (free if files is None else files):
        (folder / f"OPRA_{f}_{d}.csv").write_text("")

    def fake(sym, r, keep=None):
        calls.append((sym, r, keep))
        return [(d, x) for d, x in data.get(sym, ()) if (folder / f"OPRA_{sym}_{d}.csv").exists()
                and date.fromisoformat(d) not in PH.AFTER_CLOSE_DAYS]
    was = (h8.fund_days, h8.modelfree.risk_free, h8.ore.h8_days, h8.ore.DATA_DIR, h8.date, h8.datetime)
    ac = dict(PH.AFTER_CLOSE_DAYS)
    h8.fund_days, h8.modelfree.risk_free, h8.ore.h8_days, h8.ore.DATA_DIR = fake, (lambda: rate), (lambda: free), folder
    if clock:
        h8.date, h8.datetime = clock
    PH.AFTER_CLOSE_DAYS.update({date.fromisoformat(d): "a test day" for d in after})
    out, code, msg = io.StringIO(), None, None
    try:
        with contextlib.redirect_stdout(out):
            code = h8.window_main(today=today) if reps is None else h8.window_main(today=today, reps=reps)
    except SystemExit as e:
        msg = str(e)
    finally:
        h8.fund_days, h8.modelfree.risk_free, h8.ore.h8_days, h8.ore.DATA_DIR, h8.date, h8.datetime = was
        PH.AFTER_CLOSE_DAYS.clear()
        PH.AFTER_CLOSE_DAYS.update(ac)
    return code, out.getvalue(), msg, calls


def line_in(t, f):
    return next((ln for ln in t.splitlines() if ln.startswith(f"  {f} ")), "")


code, txt, msg, calls8 = run_window(date(2027, 1, 29), DATA, reps=Q)
check("on the window's last day, nothing is read", code is None and msg is not None and "nothing was read" in msg
      and not calls8)
code, txt, msg, calls8 = run_window(date(2027, 1, 30), DATA, reps=Q)
check("the day after, the reading runs, asking each of the eight funds for its calendar days only (not 4 Dec, 25 Dec "
      "or 1 Feb)", code == 0 and [c[0] for c in calls8] == list(h8.FUNDS) and all(c[1] == 0.0391 for c in calls8)
      and all(c[2] is not None and c[2](D7) and c[2]("2027-01-29") and not c[2]("2026-12-04") and not c[2](XMAS)
              and not c[2]("2027-02-01") for c in calls8))
check("the headline counts the funds that show equivalence, out of eight, with how many were measured",
      "H8: 1 of 8 funds show equivalence within +/-0.10 points (2 measured)." in txt)
check("SPY: 37 of 37 days, shows equivalence; IWM: 37 of 37, does not; USO: 29 of 37, not measured",
      "37 of 37 days" in line_in(txt, "SPY") and line_in(txt, "SPY").endswith("shows equivalence")
      and "37 of 37 days" in line_in(txt, "IWM") and line_in(txt, "IWM").endswith("does not show equivalence")
      and "29 of 37 days" in line_in(txt, "USO")
      and line_in(txt, "USO").endswith("not measured (fewer than 30 measured days)"))
check("each one-sided p-value is printed, the t(T-1) pair beside it, with the lag",
      all(k in line_in(txt, "SPY") for k in ("p lower", "p upper", "t(T-1)", "lag 8")))
check("the days not measured are listed by date with the source that is missing (Astra, 2 Dec): USO's last eight "
      "window days and all 37 of GLD's had no free snapshot",
      f"not measured (no free snapshot): 8 - {', '.join(WD[29:])}" in txt
      and f"not measured (no free snapshot): 37 - {', '.join(WD)}" in txt)
check("SPY's mean is its 37 window gaps' mean (the pilot day's +98 never reaches it), and no estimate is printed",
      f"mean {st8.mean(near + near[:7]):+.3f}" in line_in(txt, "SPY") and "20.0" not in txt and "99.0" not in txt)
check("the credit line is printed", h8.ore.ATTRIBUTION in txt)
head = "Descriptive readings over the same window fund-days (H8-DRAFT items 5 and 7: no bar, no test, never part of the verdict):"
check("after the verdict lines and before the credit, items 5 and 7 are printed for all eight funds, labelled "
      "descriptive", head in txt and txt.index(line_in(txt, "AAPL")) < txt.index(head) < txt.index(h8.ore.ATTRIBUTION)
      and txt.count("(item 5, descriptive)") == 8 and txt.count("(item 7, descriptive)") == 8
      and txt[txt.index(head):].count("  SPY:") == 1)
desc = txt[txt.index(head):].splitlines() if head in txt else []
qi = desc.index("  QQQ:") if "  QQQ:" in desc else -1
check("...and under QQQ's heading its two lines carry values worked by hand (Astra, 2 Dec): medians +0.000 / +0.400 / "
      "+0.250 over 3 contracts; puts first put +0.150, call +0.050; calls first call +0.050, put +0.150; gap +0.200 "
      "over 2 days", qi >= 0 and desc[qi + 1:qi + 3] == [
          "        bid / ask / mid (item 5, descriptive): median free - OPRA +0.000 / +0.400 / +0.250 points  "
          "(3 contracts)",
          "        by side (item 7, descriptive): puts first - put +0.150 (|.| 0.150), call +0.050 (|.| 0.050); calls "
          "first - call +0.050 (|.| 0.050), put +0.150 (|.| 0.150); gap +0.200  (2 days)"])

print("\n=== the reading waits for its files (H8-DRAFT item 9), at the frozen rate, on New York's date ===")
short = [p for p in FREE if p != (D8, "SPY")]
code, txt, msg, calls8 = run_window(date(2027, 1, 30), DATA, files=short, reps=Q)
check("one window fund-day's OPRA file not on disk on 30 Jan: the reading waits, names it, and reads nothing "
      "(Astra, 2 Dec)", code is None and msg is not None and "waiting" in msg and f"SPY {D8}" in msg and not calls8)
code, txt, msg, calls8 = run_window(date(2027, 2, 11), DATA, files=short, reps=Q)
check("...and still on Thu 11 Feb", code is None and msg is not None and "waiting" in msg and not calls8)
code, txt, msg, calls8 = run_window(date(2027, 2, 12), DATA, files=short, reps=Q)
check("on Fri 12 Feb, item 9's last day, it reads what is in and lists the day as having no OPRA file",
      code == 0 and f"not measured (no OPRA file): 1 - {D8}" in txt and "36 of 37 days" in line_in(txt, "SPY"))
iwm9 = [(d, g8(x["S0s"], None) if d == D9 else x) for d, x in iwm]
code, txt, msg, calls8 = run_window(date(2027, 1, 30), dict(DATA, IWM=iwm9), reps=Q)
check("a file on disk that gives no OPRA estimate does not hold the reading (presence decides, not estimates): it runs "
      "on 30 Jan and lists the day", code == 0
      and f"not measured (no OPRA estimate at the snapshot minute): 1 - {D9}" in txt)
code, txt, msg, calls8 = run_window(date(2027, 1, 30), DATA, files=[p for p in FREE if p != (WD[5], "IWM")],
                                    after=[WD[5]], reps=Q)
check("a window day recorded after the close is never read, is listed with that reason for all eight funds, and its "
      "file is not waited for", code == 0 and txt.count(f"not measured (recorded after the close): 1 - {WD[5]}") == 8
      and "36 of 37 days" in line_in(txt, "SPY"))
bad = [run_window(date(2027, 1, 30), DATA, rate=r, reps=Q) for r in (0.0, 0.0414, float("nan"))]
check("a rate other than the frozen 3.91% - 0 (no cache), 4.14% or not a number - is refused before any fund-day is "
      "read (Astra, 2 Dec)", all(c is None and m is not None and "frozen" in m and not k for c, _, m, k in bad))


class UTCHostDate(date):
    """The date a UTC host's clock gives at 00:30 UTC on 30 Jan 2027."""
    @classmethod
    def today(cls):
        return date(2027, 1, 30)


class Clock(datetime):
    """00:30 UTC on Sat 30 Jan 2027: 19:30 on Fri 29 Jan in New York."""
    @classmethod
    def now(cls, tz=None):
        t = datetime(2027, 1, 30, 0, 30, tzinfo=timezone.utc)
        return t.astimezone(tz) if tz is not None else t.replace(tzinfo=None)


code, txt, msg, calls8 = run_window(None, DATA, reps=Q, clock=(UTCHostDate, Clock))
check("with no date given, the gate reads New York's date: at 00:30 UTC on 30 Jan it is still 29 Jan there, and "
      "nothing is read", code is None and msg is not None and "nothing was read" in msg and not calls8)
fbc, _fb9 = [], h8.fixed_b_null
h8.fixed_b_null = lambda T, lag, reps=4000: fbc.append((T, lag, reps)) or [0.0] * 20
try:
    code, txt, msg, calls8 = run_window(date(2027, 1, 30), DATA)          # draws left at the run's default
finally:
    h8.fixed_b_null = _fb9
check("run with its defaults, the reading reaches the shared null with each measured fund's T, the rule's lag and "
      "H8's 200,000 draws (SPY and IWM: T 37, lag 8; Astra, 2 Dec)",
      code == 0 and fbc == [(37, 8, 200_000), (37, 8, 200_000)])
code, txt, msg, calls8 = run_window(date(2027, 1, 30), {"SPY": [(D7, g8(None, 20.0)), (D8, g8(float("nan"), 20.0)),
                                                                (D9, g8(None, None))]}, reps=Q)
check("fund-days on disk but none with both estimates finite: refused, never read as 0 of 8",
      code is None and msg is not None and "no fund has a measured day" in msg)
code, txt, msg, calls8 = run_window(date(2027, 1, 30), {"SPY": [(D7, g8(20.05, 20.0))]}, reps=Q)
check("one finite fund-day, every fund below 30: the reading runs and says 0 of 8 (0 measured)",
      code == 0 and "H8: 0 of 8 funds show equivalence within +/-0.10 points (0 measured)." in txt)
env8 = dict(os.environ, VOLREC_DATABENTO_DIR=tempfile.mkdtemp())
pw = subprocess.run([sys.executable, str(R / "tools/h8_quotes.py"), "--window"], capture_output=True, text=True,
                    env=env8)
pb = subprocess.run([sys.executable, str(R / "tools/h8_quotes.py"), "--windows"], capture_output=True, text=True,
                    env=env8)
check("from the command line, --window reaches the reading (which refuses, reading nothing: not the usage line, not "
      "the calibration report) and an unknown flag is a usage error",
      pw.returncode != 0 and "h8_quotes" in pw.stderr and "usage:" not in pw.stderr
      and "calibration report" not in pw.stdout and pb.returncode != 0 and "usage: h8_quotes.py" in pb.stderr)

print("\n=== the calibration report reads only the days before the window ===")
cal = []
h8.fund_days = lambda sym, r, keep=None: cal.append(keep) or []
_rf8, _dd8 = h8.modelfree.risk_free, h8.ore.DATA_DIR
h8.modelfree.risk_free = lambda: 0.0391
h8.ore.DATA_DIR = Path(tempfile.mkdtemp())
for f in h8.FUNDS:
    (h8.ore.DATA_DIR / f"OPRA_{f}_2026-12-04.csv").write_text("")
try:
    with contextlib.redirect_stdout(io.StringIO()):
        h8.main()
finally:
    h8.fund_days = _fd8
check("the calibration report asks for days before 7 Dec only: a window day never reaches it",
      len(cal) == 8 and all(k is not None and k("2026-12-04") and not k(D7) and not k("2027-01-29") for k in cal))
seen = []
_rec8, _lo8 = h8.ore.recorded, h8.ore.load_opra
h8.ore.recorded = lambda day, sym: seen.append(day) or []
h8.ore.load_opra = lambda p: seen.append(p.name) or {}
for d in ("2026-12-04", D7):
    (h8.ore.DATA_DIR / f"OPRA_XYZ_{d}.csv").write_text("")
try:
    got = h8.fund_days("XYZ", 0.0, keep=h8.before_window)
finally:
    h8.ore.recorded, h8.ore.load_opra, h8.modelfree.risk_free, h8.ore.DATA_DIR = _rec8, _lo8, _rf8, _dd8
check("fund_days leaves a day its keep refuses unread: nothing of 7 Dec is opened",
      got == [] and seen == ["2026-12-04", "OPRA_XYZ_2026-12-04.csv"])

print(f"\n{len(fails)} failure(s)")
sys.exit(1 if fails else 0)
