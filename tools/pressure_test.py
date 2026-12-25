"""volrec pre-flight pressure test. Read-only. Run before and after every run.

  python tools/pressure_test.py

Exits non-zero on any failure.

WHY THE ANCHOR IS THE BACKUP, NOT THE LIVE FILE
-----------------------------------------------
Until 8 Sep 2026 this test pinned data/iv_history.csv to a fixed md5. That
stopped working the moment the schema migrated and the recorder began appending
daily, because the live file now legitimately changes every trading day, and a
tripwire that fires on correct behaviour gets disabled by whoever is on call.

data/iv_history.pre-17col.csv is the one-time migration backup. It is finished:
nothing should ever write to it again. So it is pinned by md5, and the live
file is checked *against* it - the original 52 rows must still be there,
value-for-value. That catches the failure that actually matters (history being
rewritten) without firing on the one that does not (history growing).
"""
import csv, hashlib, importlib.util, os, re, subprocess, sys, tempfile, types
from datetime import date
from pathlib import Path

R = Path(__file__).resolve().parent.parent

# 3 Nov 2026: this run must never fetch from FRED. With a real FRED_KEY in the shell and no cache (a fresh
# clone, or every auditor worktree), calibrate.py's OPRA path fetched the live rate and WROTE
# data/fred_cache.json, so the seed check below failed on an unbroken repository. A real key is swapped for
# the placeholder here, for every check and child: the frozen cache is read where there is one, r = 0 where
# not, exactly as in CI and the private run (no key there; unset stays unset). Section U, last, proves the cache
# was left as found; the check after the fresh-clone seed check, that the placeholder cannot fetch.
if os.environ.get("FRED_KEY") not in (None, "", "use-cache"):
    os.environ["FRED_KEY"] = "use-cache"
_FRED_CACHE = R / "data/fred_cache.json"
_FRED_CACHE_BEFORE = _FRED_CACHE.read_bytes() if _FRED_CACHE.exists() else None

class _NeverH8Reading(subprocess.Popen):
    """23 Dec 2026 (Astra 6.3): whatever a test here calls, H8's real reading (tools/h8_quotes.py --window) cannot start
    from this process: from New York's 30 Jan it would be a look, wherever the OPRA files are on disk (the private run
    sets VOLREC_DATABENTO_DIR and runs this test). subprocess.run, check_output and call all go through Popen."""
    def __init__(self, args, *a, **k):
        if "h8_quotes" in str(args) and "--window" in str(args):
            raise RuntimeError("the pressure test never starts H8's real reading")
        super().__init__(args, *a, **k)
subprocess.Popen = _NeverH8Reading

import tidy; tidy.one_folder()      # 24 Dec 2026: this run and the programs it starts leave no temporary folder behind

# 31 Oct 2026: the slowest checks are separate programs that read the repository and write nothing into it.
# Started here, side by side, and collected where they are judged, a run takes ~12 s instead of ~37 s (the
# pre-push hook waits on it; the auditor runs it once per mutant). Each is judged exactly as before, on its
# own exit code and output, which go to files rather than pipes so a talkative child can never stall.
# 24 Dec 2026: the auditor's light runs (tools/audit.py) set VOLREC_HELPERS=off, and none of them is started. The checks
# that judge a helper need it to end well; no other line here looks at one. A helper that was not started reads as
# failed, with no output, so those checks FAIL and such a run can never end in "0 fail": no hook, gate or night run can
# take it for a pass.
_HELPERS = ("tools/calibrate.py", "tools/test_h4_overlap.py", "tools/test_h3_scorer.py", "lab/verify_purchases.py",
            "tools/panel_health.py", "tools/site_bloomberg.py", "tools/test_record_verdict.py", "tools/test_h11.py",
            "tools/test_h5d.py")
_HELPERS_OFF = os.environ.get("VOLREC_HELPERS") == "off"
def _not_started(rel):
    return subprocess.CompletedProcess([rel], 1, "", "not started: VOLREC_HELPERS=off")
def _start(rel):
    out, err = tempfile.TemporaryFile("w+"), tempfile.TemporaryFile("w+")
    return subprocess.Popen([sys.executable, str(R / rel)], stdout=out, stderr=err, text=True), out, err
def _result(rel):
    if _HELPERS_OFF:
        return _not_started(rel)
    p, out, err = _JOBS.pop(rel)
    p.wait(); out.seek(0); err.seek(0)
    try:
        return subprocess.CompletedProcess(p.args, p.returncode, out.read(), err.read())
    finally:
        out.close(); err.close()
_JOBS = {} if _HELPERS_OFF else {rel: _start(rel) for rel in _HELPERS}
@__import__("atexit").register
def _reap():                     # a run that ends early (a crash) leaves no child or open file behind
    for p, out, err in _JOBS.values():
        if p.poll() is None:
            p.kill()
        p.wait(); out.close(); err.close()

BACKUP_MD5 = "75035d11b530681571dbeb3294af5926"   # pre-17col backup. IMMUTABLE.
ORIGINAL_DAY, ORIGINAL_ROWS = "2026-09-04", 52

fails, warns = [], []
def ok(c, m):
    print(("  PASS  " if c else "  FAIL  ") + m)
    if not c: fails.append(m)
def warn(c, m):
    print(("  PASS  " if c else "  WARN  ") + m)
    if not c: warns.append(m)

live = R / "data/iv_history.csv"
back = R / "data/iv_history.pre-17col.csv"
raw = live.read_bytes()
rows = list(csv.DictReader(live.open(newline="")))
hdr = next(csv.reader(live.open(newline="")))
spec = importlib.util.spec_from_file_location("rec", R / "record.py")
rec = importlib.util.module_from_spec(spec); spec.loader.exec_module(rec)

print("=== A. PROVENANCE (the anchor) ===")
if back.exists():
    bh = next(csv.reader(back.open(newline="")))
    brows = list(csv.DictReader(back.open(newline="")))
    ok(hashlib.md5(back.read_bytes()).hexdigest() == BACKUP_MD5,
       "migration backup md5 unchanged - the immutable anchor")
    ok(len(bh) == 17 and len(brows) == ORIGINAL_ROWS,
       f"backup is the original 17-col, {ORIGINAL_ROWS}-row dataset")
    ok(rec.FIELDS[:17] == bh,
       "schema change is APPEND-ONLY (FIELDS[:17] == the original header, in order)")
    orig = [r for r in rows if r["date"] == ORIGINAL_DAY]
    ok(len(orig) == ORIGINAL_ROWS, f"{ORIGINAL_ROWS} rows still present for {ORIGINAL_DAY}")
    ok(all(all(o[k] == n[k] for k in o) for o, n in zip(brows, orig)),
       "every original value preserved in the live file - history not rewritten")
else:
    warn(False, "no pre-17col backup yet (expected only before the first migration)")
    ok(hashlib.md5(raw).hexdigest() == BACKUP_MD5, "pre-migration md5 unchanged")

print("\n=== B. LIVE DATASET INTEGRITY ===")
ok(hdr == rec.FIELDS, f"header matches FIELDS ({len(hdr)} columns)")
ok(all(len(r) == len(rec.FIELDS) for r in rows), "no ragged rows")
ok(len({(r["date"], r["symbol"]) for r in rows}) == len(rows), "no duplicate (date,symbol)")
ok(raw.count(b"\r\n") == raw.count(b"\n") == raw.count(b"\r"),
   "line endings uniformly CRLF (csv module default)")
ok(raw.endswith(b"\n"), "ends with newline, so append starts on a fresh line")
blob = subprocess.run(["git", "show", "HEAD:data/iv_history.csv"], cwd=R,
                      capture_output=True).stdout
ok(hashlib.md5(blob).hexdigest() == hashlib.md5(raw).hexdigest(),
   "committed blob byte-identical to worktree (no uncommitted drift)")
days = sorted({r["date"] for r in rows})
print(f"  INFO  {len(rows)} rows over {len(days)} trading days, {days[0]} to {days[-1]}")

print("\n=== C. VALUE SANITY (all rows) ===")
ok(all(float(r["bid"]) <= float(r["mid"]) <= float(r["ask"]) for r in rows), "bid <= mid <= ask")
# 7 Oct 2026: FXE returned after its monthly-expiry gap with a one-sided ATM quote (bid 0,
# ask 3.23) and NO vendor IV. The panel records what the feed said and is never rewritten;
# what must hold is that a one-sided quote never carries an IV into the analysis (analyze.py
# drops rows without one). Any one-sided row is still shown as a warning.
_onesided = [f'{r["date"]} {r["symbol"]}' for r in rows if float(r["bid"]) <= 0]
ok(all(float(r["bid"]) > 0 or not (r.get("iv") or "").strip() for r in rows),
   "no one-sided quote carries an IV into the analysis")
warn(not _onesided, f"no one-sided quotes ({len(_onesided)}: {', '.join(_onesided[-3:])})")
iv = [float(r["iv"]) for r in rows if r["iv"]]
ok(all(0.01 < v < 3.0 for v in iv), f"IV sane ({min(iv):.3f}-{max(iv):.3f})")
d = [int(r["dte"]) for r in rows]
ok(all(rec.DTE_WINDOW[0] <= x <= rec.DTE_WINDOW[1] for x in d), f"dte in window ({min(d)}-{max(d)})")
# The contract type comes from the OCC symbol, not from delta: on 21-22 Sep 2026 the
# vendor returned a quote with NO greeks for one HYG contract, delta was blank, and
# float('') crashed this whole test in section C - so nothing after it ran.
ok(all(rec.parse_occ(r["option_symbol"])[2] == "C" for r in rows), "all calls (by OCC symbol)")
ok(all(float(r["delta"]) > 0 for r in rows if r["delta"].strip()),
   "every delta the vendor sent is positive, as a call's must be")
# Missing greeks are a VENDOR gap, recorded honestly beside a good quote. Judged on the
# latest day only, like the drift check: one contract warns that day and ages out; a
# day with more than 5% missing is an outage and fails. History is reported, not judged.
_noiv = [r for r in rows if not r["iv"].strip()]
_last_noiv = [r for r in _noiv if r["date"] == days[-1]]
_last_n = sum(1 for r in rows if r["date"] == days[-1])
if _noiv:
    print(f"  INFO  {len(_noiv)} row(s) in history have a quote but no vendor IV/greeks: "
          + ", ".join(sorted({f"{r['symbol']} {r['date']}" for r in _noiv})))
ok(len(_last_noiv) <= 0.05 * _last_n,
   f"vendor IV present on >=95% of the latest day ({_last_n - len(_last_noiv)}/{_last_n})")
warn(not _last_noiv, f"vendor IV present on every row of the latest day "
                     f"({len(_last_noiv)} missing: {', '.join(r['symbol'] for r in _last_noiv)})")

print("\n=== D. PER-DAY COVERAGE ===")
for day in days:
    dr = [r for r in rows if r["date"] == day]
    far = sum(1 for r in dr if r.get("far_iv"))
    put = sum(1 for r in dr if r.get("put_iv"))
    qt = sorted({r["quote_time"][11:16] for r in dr if r.get("quote_time")})
    span = f"{qt[0]}-{qt[-1]}Z" if qt else "n/a (pre-schema)"
    print(f"  {day}  {len(dr):>4} rows | far {100*far/len(dr):>3.0f}% | "
          f"put {100*put/len(dr):>3.0f}% | quotes {span}")
recent = [r for r in rows if r["date"] == days[-1]]
if any(r.get("far_iv") for r in recent):
    frac = sum(1 for r in recent if r.get("far_iv")) / len(recent)
    warn(frac >= 0.90, f"far leg on >=90% of the latest day (got {100*frac:.0f}%)")

print("\n=== E. SNAPSHOT-TIME DRIFT (comparability) ===")
# The cron is fixed but GitHub delays scheduled runs. A drifting snapshot time
# is a comparability problem the DST note in HANDOFF section 6 already worries
# about at one hour; delays have been larger.
times = {}
for r in rows:
    if r.get("quote_time"):
        times.setdefault(r["date"], []).append(r["quote_time"][11:16])
# Judged over a ROLLING WINDOW, not all history. The cron moved once, on
# 16 Sep 2026, so the full-history spread contains a deliberate step change that
# would keep this warning lit forever - and a warning that is always on is one
# nobody reads. A rolling window lets a one-time schedule change age out while
# genuine ongoing drift still fires. Full history is printed as context.
DRIFT_WINDOW_DAYS = 10
if len(times) >= 2:
    # In NEW YORK minutes (9 Oct 2026): the trigger is held at 14:30 New York, so the November clock
    # change moves it an hour in UTC without moving it in the session. Early-close days are recorded
    # at 11:30 by design and are left out of the spread.
    import panel_health as _phe
    mids = {d: sorted(v)[len(v) // 2] for d, v in times.items() if date.fromisoformat(d) not in _phe.EARLY_CLOSES}
    mins = {d: _phe.ny_minutes(date.fromisoformat(d), int(t[:2]) * 60 + int(t[3:])) for d, t in mids.items()}
    for dd, t in sorted(mids.items()):
        print(f"  {dd}  median quote {t}Z ({mins[dd] // 60:02d}:{mins[dd] % 60:02d} New York)")
    recent = [mins[d] for d in sorted(mins)[-DRIFT_WINDOW_DAYS:]]
    spread = max(recent) - min(recent)
    full = max(mins.values()) - min(mins.values())
    if full != spread:
        print(f"  full history spans {full} min; judging the last "
              f"{len(recent)} day(s), which span {spread} min")
    warn(spread <= 60, f"snapshot time spread over the last {len(recent)} day(s) "
                       f"is {spread} min (>60 breaks comparability; control for "
                       f"it or split the sample)")
elif times:
    d0, t0 = next(iter(sorted(times.items())))
    print(f"  only one day with quote_time so far ({d0}, median "
          f"{sorted(t0)[len(t0)//2]}Z) - need a second to measure drift")

print("\n=== F. record.py STATIC ===")
ok(len(set(rec.FIELDS)) == len(rec.FIELDS), "no duplicate column names in FIELDS")
syms = re.findall(r'["\']([A-Z.]+)["\']',
                  re.search(r"WATCHLIST\s*=\s*\[(.*?)\]", (R / "record.py").read_text(), re.S).group(1))
ok(len(syms) == 109 and len(set(syms)) == 109, f"{len(syms)} unique tickers")
ok({r["symbol"] for r in rows} <= set(syms), "no recorded ticker was dropped from WATCHLIST")

print("\n=== G. MIGRATION still works (synthetic 17-col fixture) ===")
# Must NOT use the live file: it is already migrated, so migrate_header() would
# correctly no-op and the test would prove nothing.
tmp = Path(tempfile.mkdtemp())
(tmp / "iv_history.csv").write_bytes(back.read_bytes() if back.exists() else raw)
saved, rec.OUT = rec.OUT, tmp / "iv_history.csv"
try:
    rec.migrate_header()
finally:
    rec.OUT = saved
mig = list(csv.DictReader((tmp / "iv_history.csv").open(newline="")))
bak2 = tmp / "iv_history.pre-17col.csv"
ok(next(csv.reader((tmp / "iv_history.csv").open(newline=""))) == rec.FIELDS, "17 -> 32 columns")
ok(bak2.exists(), "one-time backup created beside the file")
if bak2.exists():
    ob = list(csv.DictReader(bak2.open(newline="")))
    ok(all(all(o[k] == n[k] for k in o) for o, n in zip(ob, mig)), "every value preserved")
ok(hashlib.md5(live.read_bytes()).hexdigest() == hashlib.md5(raw).hexdigest(),
   "REAL dataset untouched by the dry run")

print("\n=== H. analyze.py <-> record.py SCHEMA CONSISTENCY ===")
MISSING = set()
class T(dict):
    def __missing__(self, k): MISSING.add(k); return ""
spec2 = importlib.util.spec_from_file_location("an", R / "analyze.py")
an = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(an)
for r in [T({**{f: "" for f in rec.FIELDS}, **x}) for x in rows[:5]]:
    for f in ("iv", "mid", "bid", "ask", "far_iv", "far_dte", "dte", "put_iv", "spot", "strike"):
        an.num(r[f])
    an.group_of(r["symbol"])
ok(not MISSING, f"analyze.py reads no column outside FIELDS {sorted(MISSING) or ''}")
import inspect
ok(inspect.signature(an.fetch_closes).parameters["feed"].default == "sip",
   "fetch_closes defaults to the sip feed (iex is shallow and ragged)")
ok("subscription does not permit" in (R / "analyze.py").read_text(),
   "the sip recent-data clamp is present (free plan 403s on end=today)")

print("\n=== H2. SURFACE FILE (strike surface, separate from the ATM panel) ===")
surf = R / "data/surface.csv"
import importlib.util as _iu
_ss = _iu.spec_from_file_location("surf", R / "surface.py")
_sm = _iu.module_from_spec(_ss); _ss.loader.exec_module(_sm)
if surf.exists():
    srows = _phe.rows_of(surf)
    shdr = next(csv.reader(surf.open(newline="")))
    ok(shdr == _sm.FIELDS, f"surface header matches its FIELDS ({len(shdr)} cols)")
    ok(all(len(r) == len(_sm.FIELDS) for r in srows), "no ragged surface rows")
    ok(len({(r["date"], r["option_symbol"]) for r in srows}) == len(srows),
       "no duplicate (date, option_symbol)")
    sdays = sorted({r["date"] for r in srows})
    print(f"  INFO  {len(srows)} rows over {len(sdays)} days, "
          f"{sdays[0]} to {sdays[-1]}")
    last = [r for r in srows if r["date"] == sdays[-1]]
    volpop = sum(1 for r in last if str(r.get("volume", "")).strip() not in ("", "0"))
    warn(volpop / max(len(last), 1) >= 0.80,
         f"volume populated on >=80% of the latest day ({100*volpop/max(len(last),1):.0f}%)")
    oipop = sum(1 for r in last if str(r.get("open_interest", "")).strip() != "")
    warn(oipop / max(len(last), 1) >= 0.70,
         f"open interest populated on >=70% of the latest day ({100*oipop/max(len(last),1):.0f}%)")
    oidates = {r.get("open_interest_date", "") for r in last if r.get("open_interest_date")}
    warn(all(d < sdays[-1] for d in oidates) if oidates else True,
         f"open interest is lagged, never same-day (dates {sorted(oidates)[:2]})")
    mny = [float(r["moneyness"]) for r in last if r.get("moneyness")]
    if mny:
        warn(max(mny) - min(mny) > 0.10,
             f"latest day spans a real moneyness range ({min(mny):.2f}-{max(mny):.2f})")
    mb = surf.stat().st_size / 1e6
    warn(mb < 200, f"surface file under 200 MB (currently {mb:.1f} MB)")
else:
    print("  INFO  no surface.csv yet (expected before the first surface run)")
# Check the CODE, not the docstring: surface.py documents that it stays away
# from the ATM panel, so a plain substring search matches its own prose.
import ast as _ast
_tree = _ast.parse((R / "surface.py").read_text())
_body = [n for n in _tree.body
         if not (isinstance(n, _ast.Expr) and isinstance(n.value, _ast.Constant)
                 and isinstance(n.value.value, str))]
_code = "\n".join(_ast.unparse(n) for n in _body)
ok("iv_history" not in _code,
   "surface.py code never touches the protected ATM panel (docstring aside)")
ok(_sm.OUT.name == "surface.csv", f"surface.py's registered output is surface.csv (OUT={_sm.OUT.name})")

# --- the wide band (added 17 Sep 2026). It must be ADDITIVE and SEPARATE. ------
ok(_sm.WIDE_OUT.name == "surface_wide.csv" and _sm.WIDE_OUT.parent == _sm.OUT.parent,
   "the wide band writes to its own file, beside the registered one")
# The registered path must not know the wide band exists. If rows_for, chain or
# append ever reference a WIDE_ constant, the registered grid has been changed.
_regsrc = "".join(_iu_src for _iu_src in [
    __import__("inspect").getsource(getattr(_sm, f))
    for f in ("rows_for", "chain", "append", "open_interest")])
ok("WIDE_" not in _regsrc and "wide" not in _regsrc.lower(),
   "the registered path (rows_for, chain, append, open_interest) never touches the wide band")
ok(abs(_sm.STRIKE_BAND - 0.30) < 1e-12 and _sm.STRIKE_COUNT == 40,
   "the registered grid is still +/-30% x 40, as frozen in H3")
_wt = _sm.wide_targets(0.60)
ok(_wt and all(abs(m - 1) > _sm.STRIKE_BAND for m in _wt),
   "every wide target lies strictly outside the registered band")
ok(_sm.wide_targets(_sm.STRIKE_BAND) == [],
   "a symbol that needs no widening gets no wide targets")
ok(_sm.wide_band(0.13, 30) == _sm.STRIKE_BAND,
   "a low-volatility name (13% IV) is left at the registered band")
ok(_sm.wide_band(5.0, 30) == _sm.WIDE_CAP, "the wide band never exceeds its cap")
ok(_sm.wide_band("", 30) == _sm.STRIKE_BAND and _sm.wide_band(None, 30) == _sm.STRIKE_BAND,
   "a missing IV falls back to the registered band rather than raising")
# The wide pass must never fail the run: a non-zero exit skips the commit step,
# which would lose surface.csv even though it had already been written.
import contextlib as _ctx2, io as _io2, datetime as _dtw
_orig, _pace = _sm.wide_rows_for, _sm.PACE
_sm.PACE = 0                                  # 31 Oct 2026: the test need not wait out the API pacing
for _exc in (RuntimeError("api down"), SystemExit(1), KeyError("x")):
    def _boom(*a, _e=_exc, **k): raise _e
    _sm.wide_rows_for = _boom
    try:
        with _ctx2.redirect_stdout(_io2.StringIO()):
            _sm.record_wide(None, {"USO": 150.0},
                            [{"symbol": "USO", "expiration": "2026-10-16"}],
                            _dtw.date(2026, 9, 18))
        _raised = None
    except BaseException as _e2:
        _raised = _e2
    ok(_raised is None, f"the wide pass swallows {type(_exc).__name__} instead of failing the run")
_sm.wide_rows_for, _sm.PACE = _orig, _pace
# And the file-level separation, checked against the real data.
if surf.exists():
    _far = [r for r in srows if r.get("moneyness") and abs(float(r["moneyness"]) - 1) > 0.305]
    ok(not _far, f"surface.csv holds no row beyond the registered band "
                 f"({len(_far)} found)")
# --- which two expiries H3 integrates, and whether the wide pass covers them -------
# Added 18 Sep 2026. modelfree used to integrate the OUTERMOST expiries present, and
# carry-forward puts a third, shorter one in the file on ~3 days in 5: that broke
# Cboe's 23-day near-term floor and left --wide measuring a leg the wide pass never
# extended (a known 1.93-point lift read as 0.63). modelfree.pick_pair now copies
# rows_for's rule; these check the copy against the frozen original, on a calendar.
_ms = _iu.spec_from_file_location("mfree", R / "modelfree.py")
_mfm = _iu.module_from_spec(_ms)
_ms.loader.exec_module(_mfm)
if surf.exists():
    _two = {}
    for _r in srows:
        _two.setdefault((_r["date"], _r["symbol"]), set()).add(int(_r["dte"]))
    _two = {k: v for k, v in _two.items() if len(v) == 2}
    ok(all(_mfm.pick_pair(v) == sorted(v) for v in _two.values()),
       f"every recorded two-expiry day keeps both legs ({len(_two)} symbol-days), so no "
       f"registered H3 gap moved when the pair rule changed")
# A trading calendar to 31 Dec with Friday expiries (what all eight names list inside
# the 21-45 day window, as recorded on 17 Sep). A Friday holiday moves to Thursday.
from datetime import timedelta as _td
_hol = {date(2026, 11, 26), date(2026, 12, 25)}
_cal, _t = [], date(2026, 9, 18)
while _t <= date(2026, 12, 31):
    if _t.weekday() < 5 and _t not in _hol:
        _fri = [_t + _td(n) for n in range(_sm.DTE_WINDOW[0], _sm.DTE_WINDOW[1] + 1)
                if (_t + _td(n)).weekday() == 4]
        _cal.append((_t, [e - _td(1) if e in _hol else e for e in _fri]))
    _t += _td(1)
def _occ(e, kind, K):
    return f"USO{e:%y%m%d}{kind[0].upper()}{int(round(K * 1000)):08d}"
# Drive the FROZEN rows_for and the real wide_rows_for with fake chains, day by day,
# carrying forward exactly as the recorder does.
_saved = (_sm.chain, _sm.wide_chain, _sm.open_interest, _sm.previous_contracts, _sm.PACE)
_bad_pick, _bad_cboe, _bad_cover, _prev = [], [], [], set()
try:
    _sm.PACE = 0
    _sm.open_interest = lambda *a, **k: {}
    for _t, _listed in _cal:
        _sm.chain = (lambda s, sym, spot, day, kind, _L=_listed:
                     {_occ(e, kind, K): {"latestQuote": {"bp": 1.0, "ap": 1.1},
                                         "impliedVolatility": 0.51}
                      for e in _L for K in range(105, 196, 5)})
        _sm.previous_contracts = lambda sym, day: set()
        _picked = sorted({int(r["dte"]) for r in _sm.rows_for(None, "USO", 150.0, _t)})
        _sm.previous_contracts = lambda sym, day, _p=_prev: _p
        _rows = _sm.rows_for(None, "USO", 150.0, _t)
        _dtes = sorted({int(r["dte"]) for r in _rows})
        if _mfm.pick_pair([(e - _t).days for e in _listed]) != _picked:
            _bad_pick.append(_t)
        _pair = _mfm.pick_pair(_dtes)
        if _pair[0] <= 23 and any(23 < d <= 30 for d in _dtes):
            _bad_cboe.append(_t)
        for _r in _rows:
            _r["moneyness"], _r["iv"] = str(float(_r["strike"]) / 150.0), "0.51"
        _sm.wide_chain = (lambda s, sym, spot, day, kind, band, _L=_listed:
                          {_occ(e, kind, K): {} for e in _L for K in range(40, 250, 5)})
        _got, _ = _sm.wide_rows_for(None, "USO", 150.0, _t, _rows)
        _ext = {int(r["dte"]) for r in _got}
        if any(w > 0 and d not in _ext for d, w in _mfm.leg_weights(_pair).items()):
            _bad_cover.append(_t)
        _prev = {r["option_symbol"] for r in _rows}
finally:
    _sm.chain, _sm.wide_chain, _sm.open_interest, _sm.previous_contracts, _sm.PACE = _saved
ok(not _bad_pick, f"modelfree.pick_pair reproduces the frozen rows_for pick on all "
                  f"{len(_cal)} trading days to 31 Dec ({len(_bad_pick)} differ)")
ok(not _bad_cboe, f"H3 never integrates a near leg of 23 days or less while a 24-30 day "
                  f"expiry exists - Cboe's rule ({len(_bad_cboe)} of {len(_cal)} days break it)")
ok(not _bad_cover, f"the wide pass extends every leg the H3 estimate weights, carry-forward "
                   f"included ({len(_bad_cover)} of {len(_cal)} days uncovered)")
# Stronger than any calendar: every layout of 2-4 expiries the DTE window allows.
from itertools import combinations as _comb
_span = range(_sm.DTE_WINDOW[0], _sm.DTE_WINDOW[1] + 1)
_lay = [c for n in (2, 3, 4) for c in _comb(_span, n)]
_diff = [c for c in _lay if _sm.wide_expiries({f"e{x}": x for x in c})
         != {f"e{x}" for x in _mfm.pick_pair(c)}]
ok(not _diff, f"surface.wide_expiries and modelfree.pick_pair agree on all {len(_lay):,} "
              f"possible layouts of 2-4 expiries ({len(_diff)} differ)")

_wide = R / "data/surface_wide.csv"
if _wide.exists():
    _near = [r for r in csv.DictReader(_wide.open(newline=""))
             if r.get("moneyness") and abs(float(r["moneyness"]) - 1) <= _sm.STRIKE_BAND]
    ok(not _near, f"surface_wide.csv holds no row inside the registered band "
                  f"({len(_near)} found) - the two files never overlap")

print("\n=== H3. DELTA-HEDGED P&L ESTIMATOR ===")
import subprocess as _sp
_t = _sp.run([sys.executable, str(R / "tools/test_hedged.py")],
             capture_output=True, text=True)
_nfail = sum(1 for _ln in _t.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_npass = sum(1 for _ln in _t.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_t.returncode == 0 and _nfail == 0,
   f"hedged.py unit tests pass ({_nfail} failures)" if _nfail
   else f"hedged.py unit tests pass ({_npass} hand-computed cases)")

# H4 strike 2 (8 Oct 2026, Gabriel): the reading of record is the calendar-carry, dividend-
# adjusted specification, with strike 1 kept runnable; the dividends it uses must be current.
_hsrc = (R / "hedged.py").read_text()
ok('SPEC = "strike2"' in _hsrc and 'spec="strike1"' in _hsrc and "compare_specs" in _hsrc,
   "H4's reading of record is strike 2, with strike 1 printed beside it")
_h4log = next((R / "hypotheses").glob("*h4*")).read_text()
ok("STRIKE 2 of 3" in _h4log, "H4's adjustment log records strike 2 of 3")
# 23 Dec 2026 (whole-project review): runs that last several days overlap, and the date row then rejects a true null 37-50% of
# the time. hedged.py must say so beside the row, and the tool that measures it must keep its known answers.
_ov = _result("tools/test_h4_overlap.py")
ok(_ov.returncode == 0 and "RESULT: 0 failure(s)" in _ov.stdout,
   "H4's date row is called no test while its runs overlap, and the tool that measures this keeps its known answers")
_dv = list(csv.DictReader((R / "data/dividends.csv").open(newline=""))) if (R / "data/dividends.csv").exists() else []
_payers = {"SPY", "QQQ", "IWM", "NVDA", "AAPL"}
ok(_dv and _payers <= {d_["symbol"] for d_ in _dv} and all(d_["source"] and d_["checked"] for d_ in _dv),
   "data/dividends.csv lists every dividend payer on the surface, each with its source and check date")
_stale = [p_ for p_ in _payers if _dv and date.today() > max(date.fromisoformat(d_["ex_date"])
          for d_ in _dv if d_["symbol"] == p_) + _td(days=100)]
warn(not _stale, f"data/dividends.csv is current for quarterly payers (stale: {', '.join(sorted(_stale))} - "
     f"add the newest ex-dates)")

# H6 (registered 8 Oct 2026; details fixed 9 Oct before any data): its pure pieces, hand-computed.
_t6 = _sp.run([sys.executable, str(R / "tools/test_h6.py")], capture_output=True, text=True)
_n6f = sum(1 for _ln in _t6.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_n6p = sum(1 for _ln in _t6.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_t6.returncode == 0 and _n6f == 0 and _n6p >= 25,
   f"H6's unit tests pass ({_n6p} hand-computed cases, {_n6f} failures)")

# H7 (registered 8 Oct 2026): the reader's pieces on synthetic chains, and the verdict writer's
# fixed rules: bars 0.25 / 0.30, minimum 10 days, H7a needs BOTH symbols, never a guess.
_t7 = _sp.run([sys.executable, str(R / "tools/test_h7.py")], capture_output=True, text=True)
_n7f = sum(1 for _ln in _t7.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_n7p = sum(1 for _ln in _t7.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_t7.returncode == 0 and _n7f == 0 and _n7p >= 22, f"H7's reader tests pass ({_n7p} cases, {_n7f} failures)")
# H8's instrument (BUILDING, not registered; 10 Oct 2026): arithmetic against hand-computed answers,
# the equivalence test both ways, one fund-day from files in Databento's own blank-bid form, and item 7's
# split of the snapshot gap by side (5 Nov 2026: put-only and call-only moves, both orders, known answers).
# Since 2 Dec 2026 also H8's window (7 Dec - 29 Jan, 37 days) and its reading: window days only, every day
# accounted for, both feeds finite, the 30-day minimum, the lag rule and H8's draws, no run before the window
# closes, no empty reading, and the calibration report kept to the days before the window; and its two descriptive
# readings over the window's fund-days (items 5 and 7: at-the-money bid / ask / mid medians, the split by side).
# Since the outside review of 2 Dec 2026 also: the window is the trading-day calendar (25 Dec never counts), two
# readings for one day refused, each missing day's own source named, the wait for every OPRA file until 12 Feb
# (H8-DRAFT item 9), the frozen 3.91% only, New York's date, 200,000 draws reaching the null from the run, a
# constant gap series told apart from one with no valid error, and p-values to six places. Since the follow-up
# review the same day: the frozen rate unrounded and from the cache only, a day's file by its exact name and as a
# file (a copy or a folder never read), each feed's problem named, the calendar read once, and the command line.
_t8 = _sp.run([sys.executable, str(R / "tools/test_h8.py")], capture_output=True, text=True)
_n8f = sum(1 for _ln in _t8.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_n8p = sum(1 for _ln in _t8.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_t8.returncode == 0 and _n8f == 0 and _n8p >= 129, f"H8's instrument tests pass ({_n8p} cases, {_n8f} failures)")
# The index-timing reader (EXPLORATORY, 4 Nov 2026; docs/drafts/2026-11-04-index-timing-plan.md): the seal and
# every sealed day file present, the ts_event + 1 s <= T rule, the same-day and 60-second rules, OVX and GVZ
# only, the exact split, the frozen rate and the reference run's exit code, the refusal before both
# verdicts, and (6 Nov 2026) the refusal unless H5e's and H7's days give the recorded verdicts' own numbers
# (an accepted-gap date checked by H7's counts and means, not its date), on SYNTHETIC files in DBIX's
# recorded layout. The sealed files are never read here.
_ti = _sp.run([sys.executable, str(R / "tools/test_index_timing.py")], capture_output=True, text=True)
_ntif = sum(1 for _ln in _ti.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_ntip = sum(1 for _ln in _ti.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_ti.returncode == 0 and _ntif == 0 and _ntip >= 98,
   f"the index-timing reader's tests pass ({_ntip} cases, {_ntif} failures)")
# H8's choice 6 (DESCRIPTIVE, 5 Nov 2026; H8-DRAFT.md item 6): the six pairs and H8's window, the seal written
# as files are bought and read back by the timing reader, never the timing plan's sealed folder, I(T) by the
# timing reader's rule, both feeds on the same days, nothing filled, and no reading before the window closes,
# on SYNTHETIC files. No index file is read here. Since 2 Dec 2026 (the outside review) also: window trading days
# only (no pilot-day file parsed, no pilot-day fund-day opened, 25 Dec ignored), two fund-days for one day refused,
# the frozen 3.91% before any file, New York's date, and a folder with no window-day file refused; since the
# follow-up review, each feed's problem named by h8_quotes' one rule; since 2 Dec 2026 (night, Ergo) on a day with
# no index file too, both reasons named.
_th = _sp.run([sys.executable, str(R / "tools/test_h8_index.py")], capture_output=True, text=True)
_nthf = sum(1 for _ln in _th.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_nthp = sum(1 for _ln in _th.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_th.returncode == 0 and _nthf == 0 and _nthp >= 57,
   f"H8's index reading's tests pass ({_nthp} cases, {_nthf} failures)")
# lab/ (EXPLORATORY side project, 12 Oct 2026): known answers for costs, integrity and margin; its
# own purchase cap; its dates (never inside a registered window); its data folder outside this repo.
_tl = _sp.run([sys.executable, str(R / "lab/test_lab.py")], capture_output=True, text=True)
_nlf = sum(1 for _ln in _tl.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_nlp = sum(1 for _ln in _tl.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_tl.returncode == 0 and _nlf == 0 and _nlp >= 211, f"lab/ tests pass ({_nlp} cases, {_nlf} failures)")
# Phone alerts and the recorders' guard (15 Oct 2026, Gabriel: Pushover; "many times we have skipped
# over issues because of false positives"). The policy is in tools/guard.py; its tests are the proof.
_tg = _sp.run([sys.executable, str(R / "tools/test_guard.py")], capture_output=True, text=True)
_ngf = sum(1 for _ln in _tg.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_ngp = sum(1 for _ln in _tg.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_tg.returncode == 0 and _ngf == 0 and _ngp >= 40, f"the guard and alert tests pass ({_ngp} cases, {_ngf} failures)")
# Descriptive statistics beside the verdicts (16 Oct 2026, cold review): intervals, n_eff, one-sided p
# against each bar, Holm across the project. Synthetic known answers only; run on the real series once,
# after the verdicts.
_tdesc = _sp.run([sys.executable, str(R / "tools/test_describe.py")], capture_output=True, text=True)
_ndf = sum(1 for _ln in _tdesc.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_ndp = sum(1 for _ln in _tdesc.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_tdesc.returncode == 0 and _ndf == 0 and _ndp >= 28, f"the descriptive-statistics tests pass ({_ndp} cases, {_ndf} failures)")
# The frozen H3 scorer (17 Oct 2026, before the reading of record; Gabriel approved 16 Oct).
_th3 = _result("tools/test_h3_scorer.py")
_nh3f = sum(1 for _ln in _th3.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_nh3p = sum(1 for _ln in _th3.stdout.splitlines() if _ln.strip().startswith("PASS"))
_h3src = (R / "tools/h3_scorer.py").read_text()
ok(_th3.returncode == 0 and _nh3f == 0 and _nh3p >= 16 and "H3A_BAR, ALPHA, BH_Q = 1.0, 0.05, 0.05" in _h3src
   and 'THROUGH = "2026-11-11"' in _h3src,
   f"the frozen H3 scorer passes its known-answer tests, with the registered bar 1.0, q 0.05 and window to 11 Nov ({_nh3p} cases)")
# H11's reader (25 Dec 2026; a draft until Gabriel approves its text): Apple by H3's frozen recipe on H3's own days, then
# the five and Apple on new days. Made-up surfaces and closes only: Apple's estimate never meets Cboe's index here. It
# must refuse before its registration pins it and before the new days close, and give H3's record before anything else.
_t11 = _result("tools/test_h11.py")
_n11f = sum(1 for _ln in _t11.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_n11p = sum(1 for _ln in _t11.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_t11.returncode == 0 and _n11f == 0 and _n11p >= 43,
   f"H11's reader passes its known-answer tests ({_n11p} cases, {_n11f} failures)")
# H5d's reader (25 Dec 2026): a prediction registered on 19 Sep that nobody had gone back to read. Made-up surfaces only.
# It must refuse until H5's log names its very sha256, agree with modelfree.py --wide on every underlying-day before it
# shows anything, and always say that its window's end was named after the data.
_t5d = _result("tools/test_h5d.py")
_n5df = sum(1 for _ln in _t5d.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_n5dp = sum(1 for _ln in _t5d.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_t5d.returncode == 0 and _n5df == 0 and _n5dp >= 48,
   f"H5d's reader passes its known-answer tests ({_n5dp} cases, {_n5df} failures)")
# 28 Oct 2026 (outside review R3, M07): the scorer reads modelfree's PRINTED gaps (0.01 resolution), so its main
# must judge them with the 0.005 slack; and the H4 delta sensitivity must drop H4's after-close days.
ok('str(ROOT / "modelfree.py"), "--precise"]' in _h3src and "half_ulp=0.0000005 if precise else 0.005" in _h3src
   and 'sc["h3c"] = UNRESOLVED' in _h3src,
   "the H3 scorer reads modelfree at full precision (--precise); a 2-decimal print gets the 0.005 slack and no H3c verdict")
_dmsrc = (R / "tools/delta_model.py").read_text()
ok('rows = [r_ for r_ in rows if r_["date"] not in dropped]' in _dmsrc and "AFTER_CLOSE_DAYS" in _dmsrc,
   "the H4 delta sensitivity drops the after-close days H4 itself drops")
# The independent re-implementation (17 Oct 2026, Gabriel asked for it kept): tools/independent_replica.py, written
# from the method text, checked here on its OWN known answers (Black-Scholes chains of known vol, the quote rules,
# H7's clock) and held to the standard library so it can never share a mistake with the readers it checks. Its
# agreement with modelfree/h7_reader on the real data (tools/independent_check.py, 661 of 661 on 17 Oct) runs on
# demand and once at verdict time beside the companions - not nightly: an exact strike tie can move the two by
# a hair, and a nightly check that can trip on that would be a false alarm (no new monitors before 21 Nov).
# 28 Oct 2026 (outside review R6): agreement means two finite numbers within the tolerance - never "both empty".
_ics = _iu.spec_from_file_location("independent_check_r6", R / "tools/independent_check.py")
_icm = _iu.module_from_spec(_ics)
_ics.loader.exec_module(_icm)
_c0, _c1 = _icm.compare([]), _icm.compare([("x", None, None)])
_c2 = _icm.compare([("x", float("nan"), 1.0), ("y", 1.0, 1.0)])
ok(_c0[:2] == (0, 0) and _c1[:2] == (0, 0) and _c1[4] == 1 and _c2[:2] == (2, 1) and len(_c2[3]) == 1,
   "the independent check counts only finite pairs as agreement: an empty or all-missing comparison checks nothing")
# 3 Dec 2026 (Ergo, confirmed here): a rate other than the frozen 3.910% printed a NOTE and the comparison went on, so
# "every value agrees" could be said of numbers that are not the registered ones (r = 0 in a clone without the rate
# cache). At r = 0 it must refuse (exit 5) before comparing anything; at the frozen rate it must go on to compare.
import modelfree as _mfr
_ic_saved, _ic_calls, _ic_rc = (_mfr.risk_free, _icm.h3_pairs, _icm.h7_pairs), [], []
try:
    _icm.h3_pairs = lambda *a, **k: _ic_calls.append(a) or {}
    _icm.h7_pairs = lambda *a, **k: {}                       # never the licensed files, whatever the environment says
    for _rate in (0.0, 0.0391):
        _mfr.risk_free = lambda _r=_rate: _r
        with _ctx2.redirect_stdout(_io2.StringIO()):
            _ic_rc.append((_icm.main([]), len(_ic_calls)))
finally:
    _mfr.risk_free, _icm.h3_pairs, _icm.h7_pairs = _ic_saved
ok(_ic_rc == [(5, 0), (4, 1)],
   "the independent check refuses a rate that is not the frozen 3.910% before comparing anything (exit 5)")
_tind = _sp.run([sys.executable, str(R / "tools/test_independent.py")], capture_output=True, text=True)
_nif = sum(1 for _ln in _tind.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_nip = sum(1 for _ln in _tind.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_tind.returncode == 0 and _nif == 0 and _nip >= 30,
   f"the independent re-implementation passes its own known-answer tests and imports nothing from the project ({_nip} cases, {_nif} failures)")
_fls = _iu.spec_from_file_location("fetch_lab", R / "lab/fetch_lab.py")
_flm = _iu.module_from_spec(_fls)
_fls.loader.exec_module(_flm)
ok(_flm.lab_budget_ok(0.20, 89.70)[0] and not _flm.lab_budget_ok(0.20, 89.90)[0] and _flm.LAB_BUDGET_USD == 90.00,
   "lab/ OPRA purchases stop at their own $90 cap (quotes and listings)")
ok(not _flm.lab_budget_ok(float("nan"), 0.0)[0] and not _flm.lab_budget_ok(0.10, float("nan"))[0]
   and not _flm.lab_budget_ok(-0.10, 0.0)[0] and _flm.lab_budget_ok(0.0, 0.0)[0],
   "lab/ purchases refuse a price or a ledger total that is not a finite, non-negative number (Ergo, 3 Dec 2026)")
ok(_flm.date_ok("2026-08-31") and not _flm.date_ok("2026-09-01") and not _flm.date_ok("2015-07-31")
   and (_flm.LAB_START, _flm.LAB_END) == ("2015-08-01", "2026-08-31"),
   "lab/ purchases refused outside 1 Aug 2015 - 31 Aug 2026 (clear of every registered window)")
ok(not _flm.ore.inside_repo(_flm.LAB_DIR), "lab/ OPRA files live outside this repository")
# 14 Oct audit: 15 lab files had been charged and logged as bought yet held only a header. The
# verifier re-checks every purchase against the ledger and the plan - on the Mac, where the data is.
if _flm.LAB_DIR.exists():
    _vr = _result("lab/verify_purchases.py")
    ok(_vr.returncode == 0 and "RESULT: VERIFIED" in _vr.stdout,
       "lab/ purchases verified: every used file has data, files and ledger match one to one, dates in range")
else:
    _result("lab/verify_purchases.py")       # started at the top; reaped, not judged, without the lab data
    print("  SKIP  lab/ purchase verification (the licensed lab data is not on this machine)")
_regs = ["modelfree.py", "analyze.py", "hedged.py", "record.py", "surface.py", "tools/h7_reader.py",
         "tools/h8_quotes.py", "tools/record_verdict.py", "tools/opra_reference.py", "tools/ovx_replicate.py"]
_code = lambda f: "\n".join(ln.split("#", 1)[0] for ln in (R / f).read_text().splitlines())   # comments may mention lab/
ok(not any(("lab/" in _code(f) or "import lab" in _code(f) or '"lab"' in _code(f)) for f in _regs if (R / f).exists()),
   "no registered reader imports or reads lab/ (the side project cannot move a registered number)")
_rv7 = _iu.module_from_spec(_iu.spec_from_file_location("rv7", R / "tools/record_verdict.py"))
_iu.spec_from_file_location("rv7", R / "tools/record_verdict.py").loader.exec_module(_rv7)
# 14 Dec 2026: no test here ever runs the real H8 reader. Every writer test below sees H8 "not read"; and since 23 Dec
# _NeverH8Reading (top of this file) refuses to start it whatever is called. The guard is tried on the writer's own
# run_h8, in a folder whose tools/h8_quotes.py is a harmless stand-in: were the guard gone, the stand-in would run.
_h8_run_real = _rv7.run_h8
_rv7.run_h8 = lambda day=None: (False, "pressure test: the real H8 reader is never run here")
_standin = Path(tempfile.mkdtemp(prefix="h8guard-"))
(_standin / "tools").mkdir()
(_standin / "tools/h8_quotes.py").write_text("open('ran', 'w').close()\n")
_root7, _rv7.ROOT = _rv7.ROOT, _standin
try:
    _h8_run_real(date(2027, 1, 30))
    _guard8 = "it ran"
except (RuntimeError, SystemExit) as _e8:
    _guard8 = str(_e8)
_rv7.ROOT = _root7
ok("never starts H8's real reading" in _guard8 and not (_standin / "ran").exists(),
   "nothing the pressure test calls can start H8's real reading")
# 17 Oct 2026 (final check, simulated verdict night): the writer tests below ran main() against the REAL hypothesis
# files. The night the cloud writes H5e FINAL and H7, those files carry the marks, every dry run reads "already
# recorded", five checks fail - and daily.yml, which runs this test before pushing a verdict, would refuse to push
# it (then fail nightly). The tests read COPIES in which the two not-yet-written verdicts' marks are hidden: the
# pre-verdict state they test, whatever the date. Dry runs and previews only; nothing is written to the copies.
import tempfile as _tf7
def _hide_marks(t):
    return t.replace(_rv7.MARK_H5E_FINAL, "**H5e (FINAL mark hidden for the writer tests)").replace(
        _rv7.MARK_H7, "**H7 (mark hidden for the writer tests)")
_tdir7 = Path(_tf7.mkdtemp(prefix="rv7-"))
for _attr7 in ("H5", "H7", "HANDOFF"):
    _src7 = getattr(_rv7, _attr7)
    _dst7 = _tdir7 / _src7.name
    _dst7.write_text(_hide_marks(_src7.read_text()) if _src7.exists() else "")
    setattr(_rv7, _attr7, _dst7)
ok(_rv7.H5.parent == _rv7.H7.parent == _rv7.HANDOFF.parent == _tdir7
   and _rv7.MARK_H5E_FINAL not in _hide_marks("x " + _rv7.MARK_H5E_FINAL + " y") and _rv7.MARK_H7 not in _hide_marks(_rv7.MARK_H7),
   "the writer tests read copies with the not-yet-written verdicts hidden, so recording H5e FINAL and H7 cannot fail them")
_o7 = ("H7a USO: n=12 mean |free - OPRA| 0.180 (bar 0.25)\nH7a GLD: n=12 mean |free - OPRA| 0.090 (bar 0.25)\n"
       "H7b GLD: n=12 mean |free - GVZ| 0.310 (bar 0.3)\nH7c USO: n=12 mean free - OVX +0.440 (descriptive)\n")
_v7 = _rv7.parse_h7(_o7)
_v7b = _rv7.parse_h7(_o7.replace("n=12 mean |free - OPRA| 0.180", "n=9 mean |free - OPRA| 0.180"))
ok((_rv7.H7_DUE, _rv7.H7_MIN_DAYS, _rv7.H7_BAR_A, _rv7.H7_BAR_B) == ("2026-11-12", 10, 0.25, 0.30)
   and _rv7.h7_verdicts(_v7) == ("HOLDS", "FAILS") and _rv7.h7_verdicts(_v7b)[0] is None
   and "H7b FAILS" in _rv7.block_h7(_v7, date(2026, 11, 12)) and "Databento" in _rv7.block_h7(_v7, date(2026, 11, 12)),
   "the verdict writer reads H7 by its registered bars (0.25, 0.30), minimum 10 days each, in fixed wording")
# 9 Oct 2026: the final readings are written once, and the cloud also runs at 03:05 UTC on 12 Nov,
# before Databento serves 11 Nov's OPRA (day D arrives ~D+1). They must WAIT while a day in the window
# lacks its close or OPRA file, write at COMPLETE_BY naming what is missing, and the H5e final must be
# cross-checked against modelfree's own tally (`--through 11 Nov`), as the first verdict was.
import io as _io3, contextlib as _ctx3
_first10 = [("2026-09-23", 40.00, -0.69, 0.02), ("2026-09-24", 41.00, -0.03, 0.84), ("2026-09-25", 42.00, 0.21, 1.02),
            ("2026-09-29", 43.00, 0.46, 1.19), ("2026-09-30", 44.00, 0.21, 1.04), ("2026-10-01", 45.00, -0.05, 1.06),
            ("2026-10-02", 46.00, -0.82, 0.27), ("2026-10-05", 47.00, 0.08, 0.88), ("2026-10-06", 48.00, -0.98, 1.31),
            ("2026-10-07", 49.00, 0.16, 1.31)]          # the first verdict's ten days: levels invented, its gaps in another order (24 Dec 2026)
# 17 Oct 2026: the canned outputs copy the readers' REAL form (memory: fixtures must copy the real data) -
# every expected trading day of the window, the summary computed from those rows rather than typed, the
# risk-free line, and h7_reader's own verdict line. The writer now refuses anything less (verdict-code
# review safeguards 1-3).
_win = _rv7.expected_days(_rv7.H5E_START, _rv7.H5E_END)
_first = {d: (o, g1, g2) for d, o, g1, g2 in _first10}
def _make_mf(skip=()):
    """modelfree's H5e block in its real form; `skip` drops days entirely (and the tally with them)."""
    rows_, counted_ = [], []
    for d_ in _win:
        if d_ in skip:
            continue
        if d_ == "2026-11-11":
            rows_.append("   2026-11-11      n/a  (no OVX close yet, or too thin)\n")
            continue
        o_, g1_, g2_ = _first.get(d_, (50.00, 0.50, 1.00))
        counted_.append((g1_, g2_))
        rows_.append(f"   {d_}    {o_:.2f}       50.00   {g1_:+.2f}      50.00   {g2_:+.2f}  yes\n")
    mae_ = sum(abs(g2) for _, g2 in counted_) / len(counted_)
    clo_ = sum(abs(g2) < abs(g1) for g1, g2 in counted_)
    tally_ = (f"   mean |gap| {mae_:.2f} against 0.5 ({'under' if mae_ < 0.5 else 'OVER'}); closer than registered "
              f"on {clo_} of {len(counted_)} days ({'majority' if clo_ > len(counted_) / 2 else 'NOT a majority'})\n")
    return "risk-free (DGS1MO): 3.910%\n-- H5e: USO ...\n   date ...\n" + "".join(rows_) + tally_, mae_
_mf_canned, _mae_c = _make_mf()
_hrows = []
for _d in _rv7.expected_days(_rv7.H7_START_DAY, _rv7.H7_END_DAY):
    for _sy, _fr in (("USO", 50.00), ("GLD", 22.00)):
        if (_d, _sy) == ("2026-11-11", "USO"):
            _hrows.append(f"{_d:<11}{_sy:<5}{_fr:8.2f}     n/a{_fr:8.2f}        n/a      +0.00  [35, 63]\n")
        else:
            _hrows.append(f"{_d:<11}{_sy:<5}{_fr:8.2f}{_fr - 0.10:8.2f}{_fr:8.2f}{0.10:+11.2f}{0.00:+11.2f}  [35, 63]\n")
_h7_canned = ("H7 - the free feed through Cboe's own rules, 2026-10-09 to 2026-11-11; r = 3.910% (DGS1MO)\n\n"
              + "".join(_hrows) + "\n" + _o7 + "H7a HOLDS; H7b FAILS\nH7 waiting on: 2026-11-11 USO OPRA\n"
              + "H7 not counted: nothing\n")
_seen_args = []
def _fake_run(args, _s=_seen_args):
    _s.append(args)
    return _h7_canned if "h7_reader" in args[0] else _mf_canned
_rv7.run, _argv0 = _fake_run, sys.argv
def _verdict_dry(day):
    sys.argv = ["record_verdict.py", "--dry-run", "--today", day]
    _b = _io3.StringIO()
    try:
        with _ctx3.redirect_stdout(_b):
            _rv7.main()
    finally:
        sys.argv = _argv0
    return _b.getvalue()
_d12, _d19 = _verdict_dry("2026-11-12"), _verdict_dry("2026-11-19")
ok("H5e final: waiting for the OVX close on 2026-11-11" in _d12 and "H7: waiting on 2026-11-11 USO OPRA" in _d12
   and "DUE" not in _d12 and _rv7.COMPLETE_BY == "2026-11-19",
   "the final readings WAIT while a day in their window lacks its close or OPRA (12 Nov, before Databento serves 11 Nov)")
ok("FINAL reading" in _d19 and "Still missing at the 2026-11-19 deadline, so not counted: 2026-11-11 USO OPRA" in _d19
   and any(a_[-2:] == ["--through", "2026-11-11"] for a_ in _seen_args),
   "at the deadline both are written, naming what is missing; the H5e final reads modelfree --through 11 Nov")
_mf_bad = _mf_canned.replace(f"mean |gap| {_mae_c:.2f}", f"mean |gap| {_mae_c - 0.20:.2f}")
_rv7.run = lambda args: _h7_canned if "h7_reader" in args[0] else _mf_bad
try:
    _verdict_dry("2026-11-19"); _xc = False
except SystemExit as _e7:
    _xc = "disagree" in str(_e7)
ok(_xc, "the H5e FINAL is cross-checked against modelfree's own tally and refused on disagreement")
# 28 Oct 2026 (outside review R5): a day with a reading row that does not count must be NAMED in the record.
_h7_nc = _h7_canned.replace("H7 not counted: nothing", "H7 not counted: 2026-10-21 GLD (no free reading)")
_rv7.run = lambda args: _h7_nc if "h7_reader" in args[0] else _mf_canned
_d19nc = _verdict_dry("2026-11-19")
_rv7.run = lambda args: (_h7_canned.replace("H7 not counted: nothing\n", "") if "h7_reader" in args[0] else _mf_canned)
try:
    _verdict_dry("2026-11-19"); _ncr = False
except SystemExit as _e8:
    _ncr = "not counted" in str(_e8)
ok("Also not counted" in _d19nc and "2026-10-21 GLD (no free reading)" in _d19nc and _ncr,
   "the H7 record names every day that has a row but does not count, and the writer refuses output without that line")
# 17 Oct 2026 (verdict-code review, Gabriel approved 16 Oct): safeguards 1-3, each must REFUSE.
def _refuses(mf, h7, needle):
    _rv7.run = lambda args: h7 if "h7_reader" in args[0] else mf
    try:
        _verdict_dry("2026-11-19")
        return False
    except SystemExit as _e:
        return needle in str(_e)
_own_flip = _mf_canned.replace("(OVER); closer", "(under); closer")
_one_gone = _make_mf(skip={"2026-10-21"})[0]     # a day gone AND the tally consistent without it
_h7_flip = _h7_canned.replace("H7a HOLDS; H7b FAILS", "H7a FAILS; H7b FAILS")
_h7_rate = _h7_canned.replace("; r = 3.910% (DGS1MO)", "; r = 0.000% (DGS1MO)")
_h7_gone = "".join(ln for ln in _h7_canned.splitlines(True) if not ln.startswith("2026-10-21 GLD"))
ok(_refuses(_own_flip, _h7_canned, "full-precision judgement differs")
   and _refuses(_mf_canned.replace("3.910%", "0.000%"), _h7_canned, "not the frozen")
   and _refuses(_one_gone, _h7_canned, "printed no row at all for 2026-10-21"),
   "the writer refuses H5e on a full-precision judgement mismatch, a non-frozen rate, or a silently missing day")
ok(_refuses(_mf_canned, _h7_flip, "differ from h7_reader's own")
   and _refuses(_mf_canned, _h7_rate, "not the frozen")
   and _refuses(_mf_canned, _h7_gone, "2026-10-21 GLD"),
   "the writer refuses H7 on a mismatch with h7_reader's own verdict, a non-frozen rate, or a silently missing day")
_rv7.run = _fake_run
# 17 Oct 2026: the frozen h5f_pooled.py divides by zero on a later zero-inflation day. H5f is recorded, so the real
# path never runs it; but the PREVIEW - the only dry run of the November writer on real data - must survive it and
# still render H5e and H7 (it had been aborting before either).
def _h5f_dies(args):
    if "h5f_pooled" in args[0]:
        raise SystemExit("tools/h5f_pooled.py failed (1):\nZeroDivisionError: division by zero")
    return _fake_run(args)
_rv7.run = _h5f_dies
sys.argv = ["record_verdict.py", "--preview", "--today", "2026-11-19"]
_pvb = _io3.StringIO()
try:
    with _ctx3.redirect_stdout(_pvb):
        _rv7.main()
    _pv = _pvb.getvalue()
except SystemExit:
    _pv = ""
finally:
    sys.argv, _rv7.run = _argv0, _fake_run
ok("H5f not re-rendered" in _pv and "FINAL reading" in _pv and "H7, reading over" in _pv,
   "the writer's preview survives the frozen H5f script failing (H5f recorded) and still renders H5e and H7")

# 11 Dec 2026: H8's path in the writer (its registration, item 9). Its tests are a suite of their own since 23 Dec,
# started at the top; each of its lines is reported here as its own check, so a mutant names the one line that must fail.
_trv = _result("tools/test_record_verdict.py")
_trl = [_ln.strip() for _ln in _trv.stdout.splitlines() if _ln.startswith(("  PASS  ", "  FAIL  "))]
for _ln in _trl:
    ok(_ln.startswith("PASS"), _ln[6:])
ok(_trv.returncode == 0 and len(_trl) >= 80 and _trv.stdout.endswith("\nRESULT: 0 failure(s)\n"),
   f"the writer's H8 tests ran to their end ({len(_trl)} cases)")
_h8_now = _iu.module_from_spec(_iu.spec_from_file_location("rv_now", R / "tools/record_verdict.py"))
_iu.spec_from_file_location("rv_now", R / "tools/record_verdict.py").loader.exec_module(_h8_now)
try:
    _h8_state = _h8_now.h8_recorded(_h8_now.H8.read_text(), _h8_now.HANDOFF.read_text())
except SystemExit as _e8:
    _h8_state = str(_e8)
ok(_h8_state in (True, False), "H8's file and HANDOFF's row agree on whether H8 was read, as the writer will ask"
   + ("" if _h8_state in (True, False) else f" ({_h8_state})"))

# 9 Oct 2026 (PROTOCOL.md): every hypothesis registered from 10 Oct carries the three sections the
# full audit showed were missing in practice - instrument readiness, the measured noise floor, and the
# smallest detectable effect - and the template asks for them.
_PROTO = ("## Instrument readiness", "## Noise floor", "## Smallest detectable effect")
_tmpl = (R / "hypotheses/TEMPLATE.md").read_text()
_late = []
for _hf in sorted((R / "hypotheses").glob("20*.md")):
    _m = re.search(r"\*\*Registered:\*\* (\d{4}-\d{2}-\d{2})", _hf.read_text())
    if _m and _m.group(1) >= "2026-10-10" and not all(h in _hf.read_text() for h in _PROTO):
        _late.append(_hf.name)
ok(all(h in _tmpl for h in _PROTO) and (R / "PROTOCOL.md").exists() and not _late,
   f"the protocol holds: TEMPLATE asks for readiness, noise floor and detectable effect, and every hypothesis "
   f"registered from 10 Oct has them ({', '.join(_late) or 'none missing'})")

print("\n=== H3b. CALIBRATION (every instrument against a known reference truth) ===")
# Each instrument is fed an input whose right answer is known in advance - parity,
# invertibility, Carr-Madan's sigma^2, a simulated known vol, a no-premium world -
# so a failure here means an instrument is wrong, never that the market moved.
_c = _result("tools/calibrate.py")
_cfail = [ln.strip()[6:] for ln in _c.stdout.splitlines() if ln.strip().startswith("FAIL")]
_cpass = sum(1 for ln in _c.stdout.splitlines() if ln.strip().startswith("PASS"))
# 3 Dec 2026 (Astra, confirmed by Vega): a run that crashed before printing any FAIL was labelled "all instruments
# calibrated" (and failed). It fails exactly as before, under a label that says it stopped.
_clast = (_c.stderr.strip().splitlines() or _c.stdout.strip().splitlines() or ["no output"])[-1].strip()
# 3 Dec 2026 (Astra's follow-up, confirmed by Vega): an exit of 0 with no FAIL line read as calibrated even if nothing
# ran ("all instruments calibrated (0 checks)"). Success now needs calibrate's own RESULT line and at least the nine
# checks it ran on 3 Dec 2026; a check taken out of calibrate.py must lower this floor on purpose, in the same commit.
_CAL_MIN = 9
_cdone = "RESULT: 0 uncalibrated instrument(s) - all calibrated" in _c.stdout.splitlines()
_cok = _c.returncode == 0 and not _cfail and _cdone and _cpass >= _CAL_MIN
# The label was a different sentence on each outcome, so no audit mutant could name it (the audit needs a check's
# line in the unbroken run and the broken one alike; calibrate-silent-exit and calibrate-check-dropped read
# INCONCLUSIVE, 3 Dec 2026). One statement now, the outcome in brackets.
_cdetail = (f"{_cpass} checks" if _cok
            else f"UNCALIBRATED: {'; '.join(_cfail)}" if _cfail
            else f"calibrate.py stopped (exit {_c.returncode}) before naming a result: {_clast[:160]}" if _c.returncode
            else f"calibrate.py ended short of its result: {_cpass} of at least {_CAL_MIN} checks; its RESULT line "
                 f"{'printed' if _cdone else 'missing'}")
ok(_cok, f"every instrument is calibrated: calibrate.py names its result after at least {_CAL_MIN} checks, none "
         f"failing ({_cdetail})")
# 3 Dec 2026 (Ergo, confirmed here): max(0.0, nan) is 0.0, so an error that came out NaN left calibrate's worst
# value at zero and the identity read PASS, and an inversion that found nothing was skipped. Fed a pricer that
# returns NaN, both Black-76 identities must FAIL; fed an inversion that finds nothing, the round-trip must FAIL.
_cls = _iu.spec_from_file_location("calibrate_nan", R / "tools/calibrate.py")
_clm = _iu.module_from_spec(_cls)
_cls.loader.exec_module(_clm)
_cl_saved = (_clm.black76, _clm.implied_vol)
_cl_got = []
try:
    for _b76, _inv in ((lambda *a, **k: float("nan"), _cl_saved[1]), (_cl_saved[0], lambda *a, **k: None)):
        _clm.fails.clear()
        _clm.black76, _clm.implied_vol = _b76, _inv
        with _ctx3.redirect_stdout(_io3.StringIO()):
            _clm.black76_identities()
        _cl_got.append(sorted(_clm.fails))
finally:
    _clm.black76, _clm.implied_vol = _cl_saved
    _clm.fails.clear()
# 3 Dec 2026 (Astra, confirmed by Vega): the NaN cases above reached only the Black-76 checks, so a plain max() at any
# other check was caught by nothing but a text search. Every other instrument is now fed a NaN at its own input, and
# must FAIL. The OPRA identity must also FAIL - not pass, not crash - on an empty comparison (no lift on either side),
# on a lift missing on one side, and when no wide USO day is recorded at all.
import opra_reference as _cl_or                  # the module calibrate's opra_identity imports (sys.path is set)
_cl_nan = float("nan")
def _cl_case(fn, patches, said=None):
    """Run one calibration check with `patches` (module, name, stand-in) applied: the names of the checks it failed.
    With a list as `said`, what the check printed is appended to it."""
    saved = [(m, a, getattr(m, a)) for m, a, _v in patches]
    _clm.fails.clear()
    try:
        for m, a, v in patches:
            setattr(m, a, v)
        with _ctx3.redirect_stdout(_io3.StringIO()) as buf:
            fn()
        if said is not None:
            said.append(buf.getvalue())
        return sorted(_clm.fails)
    except Exception as e:
        return [f"crashed: {type(e).__name__}"]
    finally:
        for m, a, v in saved:
            setattr(m, a, v)
        _clm.fails.clear()
_CL_OPRA = ["the OPRA comparison returns our own lift from our own quotes"]
# 3 Dec 2026 (Astra's follow-up, confirmed by Vega): the OPRA cases stubbed compare() but used the real wide days, so
# with no wide USO day every case failed for the no-day reason without reaching its stand-in. Each now runs on a
# synthetic day; the stand-in records that it ran and prints compare()'s wing lines, with how many wide contracts each
# wing compared (`wide`).
_CL_DAY, _cl_ran = "2026-11-02", []
def _cl_compare(free, opra, wide=(3, 2)):
    def stand_in(d, s):
        _cl_ran.append((d, s))
        for label, n in zip(("put wing", "call wing"), wide):
            print(f"    {label:<12} n={n:<4} mid gap 0.00 of the OPRA spread; zero bid on both 0, free only 0, OPRA only 0")
        return {"free": free, "OPRA": opra}
    return stand_in
_cl_day = [(_cl_or, "wide_days", lambda: [(_CL_DAY, "USO")]), (_cl_or, "recorded", lambda d, s: [])]
_cl_lifts = lambda free: _cl_compare(free, [1.0, 1.0, 2.0])
_cl_nan_cases = {
    "model-free method, NaN variance": (_clm.modelfree_method, [(_clm.modelfree, "variance_one_expiry",
                                        lambda rows, r: (_cl_nan, None, None))],
                                        ["method error at +/-30% stays under half of H3a's 1.0-point budget"]),
    "realised vol, NaN estimate": (_clm.realised_vol, [(_clm.analyze, "realized_vol", lambda xs: _cl_nan)],
                                   ["c4 correction removes the small-sample bias"]),
    "--wide lift, NaN estimate": (_clm.wide_lift_identity, [(_clm.modelfree, "model_free_30d",
                                  lambda *a, **k: (_cl_nan, None))],
                                  ["the --wide lift equals the lift with every expiry widened"]),
    "OPRA identity, NaN lift": (_clm.opra_identity, _cl_day + [(_cl_or, "compare", _cl_lifts([_cl_nan, 1.0, 2.0]))],
                                _CL_OPRA)}
_cl_nan_got = {k: _cl_case(fn, pt) for k, (fn, pt, _w) in _cl_nan_cases.items()}
_cl_nan_wrong = [f"{k}: {_cl_nan_got[k] or 'PASS'}" for k, (_f, _p, want) in _cl_nan_cases.items() if _cl_nan_got[k] != want]
ok(_cl_got == [["inversion round-trip: price -> vol -> price", "put-call parity: C - P = e^(-rT)(F - K)"],
               ["inversion round-trip: price -> vol -> price"]] and not _cl_nan_wrong,
   "calibration reads an error that is NaN, or an inversion that finds nothing, as a FAIL - never a PASS"
   + (f" (wrong: {'; '.join(_cl_nan_wrong)})" if _cl_nan_wrong else f" ({len(_cl_nan_cases) + 2} cases)"))
# Each case: the stand-in, whether the check must FAIL, and a phrase its printed detail must carry. A lift missing on
# either side must be printed as missing on that side; with no wide contract compared, every lift is zero on both
# sides and must still FAIL (an identity over nothing); equal lifts over wide contracts are the control and PASS.
_cl_opra_cases = {
    "an empty comparison": (_cl_compare([], []), True, ""),
    "two lifts on each side": (_cl_compare([1.0, 2.0], [1.0, 2.0]), True, ""),
    "a lift missing on the free side": (_cl_compare([None, 1.0, 2.0], [1.0, 1.0, 2.0]), True, "free missing"),
    "a lift missing on the OPRA side": (_cl_compare([1.0, 1.0, 2.0], [None, 1.0, 2.0]), True, "OPRA missing"),
    "no wide contract compared": (_cl_compare([0.0, 0.0, 0.0], [0.0, 0.0, 0.0], wide=(0, 0)), True, ""),
    "equal lifts over wide contracts (the control)": (_cl_compare([1.0, 1.0, 2.0], [1.0, 1.0, 2.0]), False, "")}
_cl_opra_wrong = []
for _k, (_cmp, _must_fail, _phrase) in _cl_opra_cases.items():
    _cl_ran.clear()
    _said = []
    _got = _cl_case(_clm.opra_identity, _cl_day + [(_cl_or, "compare", _cmp)], _said)
    if _got != (_CL_OPRA if _must_fail else []) or len(_cl_ran) != 1 or (_phrase and _phrase not in "".join(_said)):
        _cl_opra_wrong.append(f"{_k}: {_got or 'PASS'}, compared {len(_cl_ran)}x"
                              + (f", '{_phrase}' not printed" if _phrase and _phrase not in "".join(_said) else ""))
_cl_ran.clear()
_got = _cl_case(_clm.opra_identity, [(_cl_or, "wide_days", lambda: []), (_cl_or, "compare", _cl_lifts([1.0, 1.0, 2.0]))])
if _got != _CL_OPRA or _cl_ran:
    _cl_opra_wrong.append(f"no wide USO day recorded: {_got or 'PASS'}, compared {len(_cl_ran)}x")
ok(not _cl_opra_wrong,
   "the OPRA identity check FAILS - never PASSES or crashes - on an empty or short comparison, a lift missing on either "
   "side (printed as missing there), no wide contract compared and no wide USO day; equal lifts over wide contracts "
   f"PASS ({'; '.join(_cl_opra_wrong) or 'all seven as required'})")
_hsrc = (R / "hedged.py").read_text()
ok("iv_history" not in _hsrc, "hedged.py never touches the ATM panel")
ok("cluster" in _hsrc.lower() and "demean" in _hsrc.lower(),
   "hedged.py warns that its pooled t is descriptive, not inferential")
_mf = (R / "modelfree.py").read_text()
ok("SystemExit" in _mf,
   "risk_free catches SystemExit (fred._key calls sys.exit, which bypasses "
   "except Exception)")

print("\n=== H4. MULTIPLE TESTING (H1 reports a COUNT of significant pairs) ===")
import analyze as _az
# 28 Oct 2026 (outside review R2): the price cache's own metadata must not satisfy the forward-window check.
_r2row = [{"symbol": "SPY", "iv": "0.20", "date": "2026-10-01", "dte": "30"}]
_r2px = {f"2026-10-{d:02d}": 100.0 + d for d in (1, 2, 5, 6, 7, 8)}
_r2a, _r2da = _az.build_panel(_r2row, {"SPY": dict(_r2px)})
_r2b, _r2db = _az.build_panel(_r2row, {"SPY": dict(_r2px, _end="2026-10-31", _start="2026-01-01", _feed="sip")})
_r2c, _ = _az.build_panel(_r2row, {"SPY": dict(_r2px, **{f"2026-10-{d:02d}": 100.0 for d in (9, 30)},
                                                **{"2026-11-02": 101.0, "_end": "2026-11-02", "_start": "2026-01-01"})})
ok(not _r2a and not _r2b and _r2db["window incomplete"] == 1 and len(_r2c) == 1,
   "a forward window whose prices stop early is dropped with or without the cache's metadata keys, and kept once covered")
_bh_all, _bh_adj = _az.benjamini_hochberg({f"n{i}": 1.0 for i in range(10)})
ok(len(_bh_all) == 0, "eleven true nulls reject nothing")
_bh_all, _ = _az.benjamini_hochberg({f"z{i}": 0.0 for i in range(10)})
ok(len(_bh_all) == 10, "ten certain rejections all survive")
# Benjamini & Hochberg (1995) worked example: m=4, q=0.05, all four reject.
_bh_all, _ = _az.benjamini_hochberg({"a": 0.005, "b": 0.01, "c": 0.03, "d": 0.04})
ok(_bh_all == {"a", "b", "c", "d"}, "BH step-up accepts up to the largest i "
   "with p(i) <= i*q/m, not the first failure")
# A single p just over the last threshold must not drag the rest down with it.
_bh_all, _ = _az.benjamini_hochberg({"a": 0.001, "b": 0.9})
ok(_bh_all == {"a"}, "one hopeless test does not cost the good one")
# Adjusted p-values must be monotone in the raw ordering.
_, _adj = _az.benjamini_hochberg({"a": 0.001, "b": 0.02, "c": 0.03, "d": 0.5})
_seq = [_adj[k] for k in ("a", "b", "c", "d")]
ok(_seq == sorted(_seq), "adjusted p-values are monotone (running-min applied)")
ok(all(0.0 <= v <= 1.0 for v in _adj.values()), "adjusted p-values stay in [0,1]")
# H1's own eleven, from the recorded result table. The conclusion must not move.
_h1 = {"VIX/SPY": 0.0, "VXN/QQQ": 0.0003, "RVX/IWM": 0.0, "VXD/DIA": 0.0,
       "OVX/USO": 0.0, "GVZ/GLD": 0.0001, "VXEEM/EEM": 0.0, "VXSLV/SLV": 0.0159,
       "EVZ/FXE": 0.0, "VXXLE/XLE": 0.1904, "VXGDX/GDX": 0.9347}
_bh_all, _ = _az.benjamini_hochberg(_h1)
ok(len(_bh_all) == 9, "H1's 9 of 11 survives FDR control at q=0.05")
ok(any("benjamini_hochberg" in (R / "samples/long/build_sample_a.py").read_text()
       for _ in (0,)), "build_sample_a.py actually reports the correction")

# 8 Oct 2026 (methods audit D3): Benjamini-Yekutieli, valid under ANY dependence, beside BH.
# H1's tests are two-sided on premia sharing a market factor; under BY, VXSLV/SLV (0.0587) is lost.
_by_all, _by_adj = _az.benjamini_yekutieli(_h1)
ok(len(_by_all) == 8 and "VXSLV/SLV" not in _by_all and abs(_by_adj["VXSLV/SLV"] - 0.0587) < 5e-4,
   "under Benjamini-Yekutieli H1 keeps 8 of 11 (VXSLV/SLV adjusted 0.0587), reported beside BH")
ok("benjamini_yekutieli" in (R / "samples/long/build_sample_a.py").read_text(),
   "build_sample_a.py reports Benjamini-Yekutieli beside Benjamini-Hochberg")
# 8 Oct 2026 (methods audit D2): fixed-b p for the live panel's Newey-West t. Known answers:
# at lag 0 it is the ordinary t; at b = 0.17 the 5% critical value is ~2.48 (simulated, 20,000 reps).
_fb0 = _az.fixed_b_pvalue(1.97, 250, 0, reps=4000)
_fb1 = _az.fixed_b_pvalue(2.48, 250, 42, reps=2000)
ok(0.035 < _fb0 < 0.065 and 0.035 < _fb1 < 0.065 and _az.fixed_b_pvalue(1.97, 250, 42, reps=2000) > 0.08,
   f"fixed-b p: lag 0 matches the t-test ({_fb0:.3f}); at b=0.17, 2.48 is the 5% point ({_fb1:.3f}) and 1.97 is not")

# 9 Oct 2026 (the full audit): three faults in analyze.py's live-panel report, which has never run
# (it waits for 40 trading days, ~11 Nov). Known answers for each, so none can come back silently.
from math import comb as _comb2
def _binom2(pos, n):
    pmf = [_comb2(n, i) / 2 ** n for i in range(n + 1)]
    return min(1.0, 2 * min(sum(pmf[pos:]), sum(pmf[:pos + 1])))
ok(all(abs(_az.sign_test([1] * k + [-1] * (n - k))[2] - _binom2(k, n)) < 1e-12 for n in range(1, 21) for k in range(n + 1)),
   "the sign test's p is the exact two-sided binomial on both tails (n=10, 2 positive: 0.109)")
_rec = {"spread": 0.02, "vega": 0.8, "bid": 10.0, "ask": 10.1}
ok(abs(_az.cost_adjusted(_rec, 1.0) - (0.02 - 0.05 / 0.8 / 100)) < 1e-12,
   "the cost block converts half-spread / vega (vol POINTS, the feed's vega unit) to decimal volatility")
import io as _io3, contextlib as _ctx3, random as _rnd3
_rg = _rnd3.Random(5)
_pnl = [dict(date=f"2026-{9 + d // 28:02d}-{1 + d % 28:02d}", symbol=s_, group=_az.group_of(s_), iv=0.2,
             realized=0.18, spread=0.02 + _rg.gauss(0, 0.02), dte=30, n=21, vega=0.8, bid=10.0, ask=10.1,
             mid=10.05, put_iv=None, far_iv=None, far_dte=None, slope=None)
        for d in range(50) for s_ in ("SPY", "TSLA", "GLD")]
try:
    _buf3 = _io3.StringIO()
    with _ctx3.redirect_stdout(_buf3):
        _az.report(_pnl)
    _rep_ok = "CONFIRMATORY" in _buf3.getvalue() and "full quoted spread" in _buf3.getvalue()
except Exception as _e3:
    _rep_ok = False
ok(_rep_ok, "analyze.py's live-panel report runs end to end on a synthetic 50-day panel")
# 24 Dec 2026: the report fitted the premium on VIX and printed "premium AFTER removing the market factor ... if it survives
# it is not just beta". The fit has an intercept, so that mean IS the raw mean, whatever the data: it could never fail.
# And since November --status said "READY: run python analyze.py" for an analysis no file registers (CLAUDE.md, hard stop 3).
_vixp = [dict(r_, vix=15 + 5 * ((i // 3) % 7) / 7, mkt_slope=1.0) for i, r_ in enumerate(_pnl)]
_buf4, _buf5 = _io3.StringIO(), _io3.StringIO()
with _ctx3.redirect_stdout(_buf4):
    _az.report(_vixp)
_said4 = _buf4.getvalue()
_mean4 = re.search(r"-- \(1\) PRIMARY.*\n +mean ([+-][\d.]+) vol pts", _said4)
_adj4 = re.search(r"same mean ([+-][\d.]+) vol pts", _said4)
ok(bool(_mean4 and _adj4) and _mean4.group(1) == _adj4.group(1) and "not just beta" not in _said4,
   "analyze.py says what fitting out VIX does: the same mean, a narrower error, no claim that the premium 'survives'")
_argv5, _load5 = sys.argv, _az.load_rows
try:
    _fetch5, _az.fetch_closes = _az.fetch_closes, None        # a regression must not reach the network from here
    sys.argv, _az.load_rows = ["analyze.py"], (lambda: [{"date": f"2026-{9 + d // 28:02d}-{1 + d % 28:02d}", "symbol": "SPY"} for d in range(60)])
    with _ctx3.redirect_stdout(_buf5):
        _az.main()
    _ref5 = "it ran"
except SystemExit as _e5:
    _ref5 = str(_e5)
except Exception as _e5:
    _ref5 = f"it went on: {type(_e5).__name__}"
finally:
    sys.argv, _az.load_rows, _az.fetch_closes = _argv5, _load5, _fetch5
ok("not a registered analysis" in _ref5 and "READY" not in _buf5.getvalue(),
   "analyze.py will not read the live panel's premium, however many days it holds, until a file registers it")

# 8 Oct 2026 (methods audit A10): the single-expiry fallback in model_free_30d is cruder than
# Cboe's extrapolation. It has never fired (0 of 136 day-symbols to 7 Oct); if it ever does,
# that day's registered reading leans on it and should be read with that caveat.
from collections import defaultdict as _ddict
_bys = _ddict(list)
for _r in srows:                        # section H2's rows, only read (24 Dec 2026: a second copy took 400 MB a run)
    _bys[(_r["date"], _r["symbol"])].append(_r)
_single = [k for k, v in _bys.items() if (lambda g: g and g[2].startswith("single"))(_mfm.model_free_30d(v, 0.039))]
warn(not _single, f"the single-expiry fallback has never been used ({len(_single)} day-symbols: "
     f"{', '.join(f'{d} {s_}' for d, s_ in _single[:3])})")

print("\n=== I. WORKFLOWS ===")
import yaml
import datetime as _dt

# The crons are checked by their REASONING, not their literal text, because the
# literal text has already been wrong once. Measured over six days at the old
# 15:30 UTC slot, GitHub delayed the scheduled run by 3h06m to 4h24m, so the
# snapshot landed 18:36-19:54 and on 14 Sep arrived six minutes before the
# 20:00 close. A snapshot that lands after the close is not a late snapshot, it
# is a different measurement: closing quotes, on a day the file still labels as
# a mid-session observation. So the cron must clear the close even at the worst
# delay ever seen, with margin, and must avoid the quarter hours where the
# scheduling queue is deepest.
WORST_DELAY_MIN = 264          # 4h24m, observed 14 Sep 2026 at the OLD 15:30 cron
DELAY_MARGIN_MIN = 30          # room for a delay worse than any yet seen
# 23 Sep 2026: the hardcoded 264 went stale. On Mon 21 Sep record.yml fired 4h57m
# after its 14:47 cron and the snapshot landed 16 minutes before the close, and
# nothing noticed, because this file trusted a constant. The worst delay is now
# MEASURED from the panels' own quote times since the cron moved (16 Sep), and the
# constant is only a floor.
CRON_SINCE = "2026-09-16"


def _measured_delay(path, cron_min):
    by = {}
    for _r in csv.DictReader(path.open(newline="")):
        _t = _r.get("quote_time", "")
        if _r["date"] >= CRON_SINCE and len(_t) >= 16:
            by.setdefault(_r["date"], []).append(int(_t[11:13]) * 60 + int(_t[14:16]))
    lands = {d: sorted(v)[len(v) // 2] for d, v in by.items()}
    # A run after the close comes back with every quote pinned to the close's last
    # minute (28 Sep 2026: committed 20:50 UTC, stamped 19:59). Read at face value that
    # passed as a landing before the close; count it as landing after the close.
    for d, m in lands.items():
        close = 21 * 60 if d >= "2026-11-01" else 20 * 60      # US close in UTC, by DST
        if m == close - 1:
            lands[d] = close + 1
    return max(((m - cron_min, d) for d, m in lands.items()), default=(0, None))
# Cron is UTC; the US session is not. Under DST the market runs 13:30-20:00 UTC,
# and from the first Sunday in November it runs 14:30-21:00. A cron picked
# against the summer session alone fires BEFORE the winter open, so both panels
# must clear the LATER open and the EARLIER close. That leaves a window of
# 14:30 to 15:06 UTC, and it is narrow because the worst delay is 4h24m.
US_OPEN_UTC_MIN = 14 * 60 + 30     # the later of the two opens (standard time)
US_CLOSE_UTC_MIN = 20 * 60         # the earlier of the two closes (DST)


def cron_minutes(expr):
    """'7 14 * * 1-5' -> (847, '1-5'): minutes past midnight UTC, and the days."""
    f = expr.split()
    return int(f[1]) * 60 + int(f[0]), f[4]


recy = yaml.safe_load((R / ".github/workflows/record.yml").read_text())
_rec_min, _rec_days = cron_minutes(recy[True]["schedule"][0]["cron"])
ok(_rec_days == "1-5", "record runs weekdays only")
# 15 Oct 2026: a hand push in the same minute rejected the recorder's plain `git push` and the
# day's first snapshot was lost (re-run by hand before the close). Both writers must rebase and retry.
def _push_retries(_wfn):
    _wft = (R / ".github/workflows" / _wfn).read_text()
    return ("git pull --rebase origin main && git push origin main" in _wft
            and "\n          git push\n" not in _wft)
ok(_push_retries("record.yml"),
   "record.yml rebases and retries its push, so a concurrent commit cannot drop a day")
ok(_push_retries("surface.yml"),
   "surface.yml rebases and retries its push, so a concurrent commit cannot drop a day")
# 22 Nov 2026 (Gabriel's yes; suggestion 1 of 12 Nov): the recorders' one dependency is locked. `pip install
# requests` resolved afresh on every run (requests 2.34.2 with urllib3 2.8.0 on 11 and 20 Nov), so a new release
# could break a recording inside H8's window (from 7 Dec since 2 Dec), and a lost day is gone for good. Both recorders install
# exactly the versions requirements.txt pins; certifi, idna and charset-normalizer stay free, so the certificate
# roots stay current. Files unpinned alike must fail too: a check that agrees with itself is no check (mistake 17).
# Same day, after the Astra review: each workflow is read as YAML hands it to the runner (a continued or folded
# line joins the command; comments drop out), every step or setting that names an installer counts, and a name
# pinned twice fails. Anything outside the one recognised form fails, a pip flag included: fail closed.
# Same day, after the follow-up review: pipenv and pipx count as installers too, and a `#` starts a comment only at
# the start of a line or after a space, as pip reads a requirements file (`requests==2.34.2#note` fails).
_PIN_TOOL = re.compile(r"(?i)pip(?!e(?:fail|lines?|s|d)?\b)|install|\buv\b|\bpoetry\b|\bconda\b|requirements")
_pin_lines = [re.sub(r"(?:^|\s)#.*", "", _pin_l).strip()
              for _pin_l in (R / "requirements.txt").read_text().splitlines()]
_pin_lines = [_pin_l for _pin_l in _pin_lines if _pin_l]
_pin_req = [re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]*)==(\d+(?:\.\d+)+)", _pin_l) for _pin_l in _pin_lines]
_pin_names = [_pin_m.group(1).lower() for _pin_m in _pin_req if _pin_m]
_pin_exact = (bool(_pin_req) and all(_pin_req) and len(_pin_names) == len(set(_pin_names))
              and set(_pin_names) == {"requests", "urllib3"})
_pin_cmd = ("pip install " + " ".join(_pin_lines)) if _pin_exact else None
def _pin_installs(_pin_wf):
    """Each part of a recorder workflow that names an installer: its settings, each job's settings, each step."""
    _pin_y = yaml.safe_load((R / ".github/workflows" / _pin_wf).read_text())
    _pin_out = ["(workflow settings)"] if _PIN_TOOL.search(str({k: v for k, v in _pin_y.items() if k != "jobs"})) else []
    for _pin_job in (_pin_y.get("jobs") or {}).values():
        if _PIN_TOOL.search(str({k: v for k, v in _pin_job.items() if k != "steps"})):
            _pin_out.append("(job settings)")
        _pin_out += [_pin_st for _pin_st in _pin_job.get("steps") or [] if _PIN_TOOL.search(str(_pin_st))]
    return _pin_out
_pin_rec = {_pin_wf: _pin_installs(_pin_wf) for _pin_wf in ("record.yml", "surface.yml")}
_pin_same = _pin_cmd is not None and all(_pin_found == [{"run": _pin_cmd}] for _pin_found in _pin_rec.values())
ok(_pin_exact and _pin_same,
   "both recorders install exactly the requests and urllib3 versions requirements.txt pins"
   + ("" if _pin_exact and _pin_same else f" -- requirements.txt {_pin_lines}; steps naming an installer {_pin_rec}"))
# Same day, after the follow-up review: the lock holds only if each recorder runs on what that install put there. So
# a recorder runs once, as the fourth step of a job whose first three are exactly checkout, setup-python (its Python
# version only) and the locked install, and neither its workflow nor its job sets anything else (an env, a default
# shell, a container). A step, action or setting this check cannot read fails rather than passes: fail closed.
_PIN_FIRST = [
    lambda _pin_s: set(_pin_s) == {"uses"} and re.fullmatch(r"actions/checkout@[\w.-]+", str(_pin_s["uses"])),
    lambda _pin_s: (set(_pin_s) == {"uses", "with"}
                    and re.fullmatch(r"actions/setup-python@[\w.-]+", str(_pin_s["uses"]))
                    and isinstance(_pin_s["with"], dict) and set(_pin_s["with"]) == {"python-version"}),
    lambda _pin_s: _pin_cmd is not None and _pin_s == {"run": _pin_cmd}]
def _pin_start(_pin_wf, _pin_py):
    """Why a recorder might not run on the locked install; an empty list when it starts as it should."""
    _pin_y = yaml.safe_load((R / ".github/workflows" / _pin_wf).read_text())
    _pin_why = [f"the workflow sets {_pin_k!r}" for _pin_k in _pin_y
                if _pin_k not in ("name", True, "on", "permissions", "jobs")]
    _pin_at = [(_pin_job, _pin_i) for _pin_job in (_pin_y.get("jobs") or {}).values()
               for _pin_i, _pin_st in enumerate(_pin_job.get("steps") or []) if _pin_py in str(_pin_st)]
    if len(_pin_at) != 1:
        return _pin_why + [f"{len(_pin_at)} steps name {_pin_py}"]
    _pin_job, _pin_i = _pin_at[0]
    _pin_why += [f"its job sets {_pin_k!r}" for _pin_k in _pin_job
                 if _pin_k not in ("runs-on", "timeout-minutes", "steps")]
    _pin_head = [{_pin_k: _pin_v for _pin_k, _pin_v in _pin_s.items() if _pin_k not in ("name", "id")}
                 if isinstance(_pin_s, dict) else _pin_s for _pin_s in _pin_job["steps"][:_pin_i + 1]]
    _pin_rule = _PIN_FIRST + [
        lambda _pin_s: (set(_pin_s) == {"run", "env"} and _pin_s["run"] == f"python {_pin_py}"
                        and isinstance(_pin_s["env"], dict) and set(_pin_s["env"]) == {"ALPACA_KEY", "ALPACA_SECRET"})]
    if len(_pin_head) != len(_pin_rule) or not all(isinstance(_pin_s, dict) and _pin_f(_pin_s)
                                                   for _pin_f, _pin_s in zip(_pin_rule, _pin_head)):
        _pin_why.append(f"its steps up to {_pin_py} are {_pin_head}, not checkout, setup-python, the locked install "
                        "and the recorder alone")
    return _pin_why
_pin_late = {_pin_wf: _pin_start(_pin_wf, _pin_py) for _pin_wf, _pin_py in (("record.yml", "record.py"),
                                                                             ("surface.yml", "surface.py"))}
ok(not any(_pin_late.values()),
   "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"
   + ("" if not any(_pin_late.values()) else f" -- {_pin_late}"))
ok(_rec_min >= US_OPEN_UTC_MIN,
   f"record starts after the LATER of the two US opens, so it survives the "
   f"November DST shift ({_rec_min//60:02d}:{_rec_min%60:02d} UTC)")
_meas, _meas_day = _measured_delay(live, _rec_min)
WORST_DELAY_MIN = max(WORST_DELAY_MIN, _meas)
_land = _rec_min + WORST_DELAY_MIN
# 30 Sep 2026, Gabriel's decisions: the recorders refuse to record after the close
# (record.after_close), and an outside trigger starts them at 14:30 / 14:40 New York with
# GitHub's cron kept as the backup. With the guard in place a late backup run cannot
# write closing quotes - it refuses, the day is missing, and panel_health emails - which
# is the premise of the 23 Sep acceptance. So a late landing is judged "costs a day,
# never corrupts one" while the guard is really there, and FAILS again if it is removed
# (tools/audit.py proves that). The delay is still reported, as a WARN.
def _guard_live():
    try:
        _s = _iu.spec_from_file_location("recguard", R / "record.py")
        _m = _iu.module_from_spec(_s); _s.loader.exec_module(_m)
        from datetime import datetime as _D, timezone as _Z
        works = (_m.after_close(_D(2026, 9, 28, 20, 50, tzinfo=_Z.utc))
                 and not _m.after_close(_D(2026, 9, 30, 19, 40, tzinfo=_Z.utc)))
    except Exception:
        return False
    rs, ss = (R / "record.py").read_text(), (R / "surface.py").read_text()
    # wired: inside main() and before the first network call (since 5 Oct 2026 it sits after
    # the already-recorded exit, so a late backup on a recorded day exits quietly)
    def _w(src, call, fetch):
        m = src.find("def main")
        return 0 <= m < src.find(call, m) < src.find(fetch, m)
    wired = (_w(rs, 'refuse_after_close("the ATM panel")', "s = session()")
             and _w(ss, 'R.refuse_after_close("the strike surface")', "s = R.session()"))
    return bool(works and wired)
_GUARD = _guard_live()
print(f"  INFO  worst record delay since {CRON_SINCE}: {_meas // 60}h{_meas % 60:02d}m "
      f"({_meas_day}); judged on {WORST_DELAY_MIN // 60}h{WORST_DELAY_MIN % 60:02d}m")
ok(_land <= US_CLOSE_UTC_MIN or _GUARD,
   f"record's worst delay seen still lands before the earlier close, or the after-close guard "
   f"makes a late landing a missed day rather than a wrong one "
   f"(lands {_land // 60:02d}:{_land % 60:02d}, close 20:00 UTC; guard {'live' if _GUARD else 'ABSENT'})")
# 3 Nov 2026: the time below is read off the quote stamps, and a run after the close is stamped at the close,
# so it is the latest the data can show, not when GitHub started the run (8h06m after its cron at worst, on
# 2 Nov 2026, by GitHub's own run list).
warn(_land <= US_CLOSE_UTC_MIN,
     f"record's GitHub-cron backup can land after the close (the quote stamps read {_land // 60:02d}:{_land % 60:02d} "
     f"UTC, and stop at the close, so the real start was later); the guard refuses such a run and the day is "
     f"missed - the outside trigger at 14:30 New York is what prevents it")
# Both outside tokens EXPIRE, and a lapsed one stops its job without a word. Warn four weeks ahead; FAIL
# (health.yml emails) the last week, on a line of its own so the auditor can break it (a WARN is not a check).
# 9 Oct 2026: the outside trigger authenticates to GitHub with the fine-grained token `volrec-trigger`
# (Actions read/write, volrec only). Lapsed, only GitHub's delayed backup is left. Renewing: make a new token,
# paste it into every cron-job.org job's Authorization header, then update the date here.
# 3 Nov 2026: the private run (volrec-licensed) checks this repository out with PUBLIC_REPO_TOKEN (Contents
# read/write, volrec only), saved 24 Sep for 90 days. Lapsed, the whole nightly run fails at that checkout: no
# OPRA, no verdict, no H8 day (H8 buys to 29 Jan). Renewing: make a new token, replace the secret
# PUBLIC_REPO_TOKEN in volrec-licensed (Settings > Secrets and variables > Actions), then update the date here.
# 3 Nov 2026 (Gabriel): both renewed that evening to expire Mon 1 Feb 2027 - after H8's last purchase (29 Jan) -
# the secret replaced (22:32 UTC) and every cron-job.org job updated (a guard dispatch at 22:41 UTC went through).
TRIGGER_TOKEN_EXPIRES = date(2027, 2, 1)
_tk_left = (TRIGGER_TOKEN_EXPIRES - date.today()).days
ok(_tk_left > 7, f"the cron-job.org trigger's GitHub token has more than a week left ({TRIGGER_TOKEN_EXPIRES}, "
                 f"{_tk_left} days)")
warn(_tk_left > 28,
     f"the cron-job.org trigger's GitHub token expires {TRIGGER_TOKEN_EXPIRES} ({_tk_left} days): renew it, "
     f"update every cron-job.org job, then TRIGGER_TOKEN_EXPIRES in pressure_test.py")
LICENSED_TOKEN_EXPIRES = date(2027, 2, 1)
_lk_left = (LICENSED_TOKEN_EXPIRES - date.today()).days
ok(_lk_left > 7, f"the private run's GitHub token (PUBLIC_REPO_TOKEN) has more than a week left "
                 f"({LICENSED_TOKEN_EXPIRES}, {_lk_left} days)")
warn(_lk_left > 28,
     f"the private run's GitHub token (PUBLIC_REPO_TOKEN) expires {LICENSED_TOKEN_EXPIRES} ({_lk_left} days): "
     f"renew it, replace volrec-licensed's secret, then LICENSED_TOKEN_EXPIRES in pressure_test.py")
# Accepted by Gabriel on 23 Sep 2026 until the window closes: a schedule change would
# move every remaining snapshot, while a post-close landing costs one day, which
# panel_health FAILS on (and emails) so it is dropped rather than silently kept. The
# acceptance expires on its own, like ACCEPTED_GAPS: after the date it warns again.
# 12 Nov 2026: that acceptance ran out with the 40-day window (11 Nov). Gabriel renewed it the same day ("yes
# renew it") through H8's window, which ends 29 Jan 2027: the reasons stand (the outside trigger at 14:30 New
# York does the recording, the guard turns a post-close landing into a missed day, and the one day lost so far,
# 16 Sep, came from editing a cron). After 29 Jan it warns again.
CRON_MARGIN_ACCEPTED = ("2027-01-29", "hold the cron through H8's window (renewed by Gabriel, 12 Nov 2026)")
_margin_ok = _land + DELAY_MARGIN_MIN <= US_CLOSE_UTC_MIN
if not _margin_ok and date.today().isoformat() <= CRON_MARGIN_ACCEPTED[0]:
    print(f"  INFO  cron margin {US_CLOSE_UTC_MIN - _land} min at the worst delay seen, under "
          f"{DELAY_MARGIN_MIN}: ACCEPTED until {CRON_MARGIN_ACCEPTED[0]} - {CRON_MARGIN_ACCEPTED[1]}")
else:
    warn(_margin_ok,
         f"record keeps {DELAY_MARGIN_MIN} min of margin at the worst delay seen "
         f"({US_CLOSE_UTC_MIN - _land} min left) - see HANDOFF 17, 23 Sep, on the cron")
ok(_rec_min % 15 != 0,
   "record cron avoids the quarter hours, where GitHub's queue is deepest")
ok(recy["permissions"]["contents"] == "write", "record has contents:write")
ok(any("git add data/" in str(s.get("run", "")) for s in recy["jobs"]["record"]["steps"]),
   "commits all of data/, so the backup is included")
frs = yaml.safe_load((R / ".github/workflows/freshness.yml").read_text())
ok(frs["permissions"]["contents"] == "read", "freshness is read-only")
ok(any("panel_health.py" in str(st.get("run", ""))
       for st in frs["jobs"]["freshness"]["steps"]),
   "freshness actually runs panel_health.py (not a silently emptied job)")
_fresh = sorted(cron_minutes(c["cron"])[0] for c in frs[True]["schedule"])
ok(len(_fresh) == 2, "freshness runs twice a day")
ok(_fresh[0] >= _rec_min + WORST_DELAY_MIN or (_GUARD and _fresh[0] >= US_CLOSE_UTC_MIN),
   "the early freshness slot runs after the recorders typically land, or at the close, after "
   "which the guard lets nothing valid land")
ok(_fresh[-1] >= _rec_min + WORST_DELAY_MIN + DELAY_MARGIN_MIN,
   "the late freshness slot runs after even an unusually delayed landing")
# 9 Oct 2026: a manual, read-only ANALYSIS workflow is allowed beside the four (h6.yml: the keys
# live only in GitHub secrets). It must have no schedule, read-only permissions and no push;
# anything else extra is still a leftover TEMP workflow.
_ANALYSIS_WF = {"h6.yml", "sample_a.yml", "opra_probe.yml", "lab_bars.yml"}  # sample_a: H1/H2 reproduction; opra_probe: free-OPRA question (both 9 Oct 2026); lab_bars: lab/ daily closes (14 Oct)
def _readonly_manual(p_):
    _y = yaml.safe_load(p_.read_text()); _on = _y.get(True, _y.get("on")) or {}
    return (set(_on) == {"workflow_dispatch"} and _y.get("permissions") == {"contents": "read"}
            and "git push" not in p_.read_text() and "git commit" not in p_.read_text()
            # 9 Oct: `| tee` without pipefail reported a crashed H6 run as a success
            and ("| tee" not in p_.read_text() or "set -o pipefail" in p_.read_text()))
_wfs = {p.name: p for p in (R / ".github/workflows").glob("*.yml")}
ok(set(_wfs) - _ANALYSIS_WF == {"record.yml", "freshness.yml", "surface.yml", "health.yml", "guard.yml", "lint.yml"}
   and all(_readonly_manual(_wfs[n]) for n in set(_wfs) & _ANALYSIS_WF),
   "no leftover TEMP workflows (analysis workflows are manual-only and read-only)")
# 14 Dec 2026: lint.yml (Gabriel's "Linter in CI"): read-only, started by code pushes to main, pull requests and by hand,
# never by the recorders' data commits; it installs the pyflakes tools/lint.py pins, runs the linter's own tests, then
# the linter. And the linter's rule itself: a defect fails, a harmless kind warns, output it cannot read never passes.
_lspec = _iu.spec_from_file_location("lint_pt", R / "tools/lint.py")
_lint = _iu.module_from_spec(_lspec)
_lspec.loader.exec_module(_lint)
_li_txt = _wfs["lint.yml"].read_text() if "lint.yml" in _wfs else ""
_li = (yaml.safe_load(_li_txt) or {}) if _li_txt else {}
_li_on = _li.get(True) or {}
_li_run = [str(st.get("run", "")) for st in ((_li.get("jobs") or {}).get("lint") or {}).get("steps", [])]
_li_paths = ((_li_on.get("push") or {}).get("paths"), (_li_on.get("pull_request") or {}).get("paths"))
ok(_li.get("permissions") == {"contents": "read"} and "git push" not in _li_txt and "git commit" not in _li_txt
   and set(_li_on) == {"push", "pull_request", "workflow_dispatch"} and (_li_on.get("push") or {}).get("branches") == ["main"]
   and _li_paths == (["**.py", ".github/workflows/lint.yml"],) * 2 and set(_li.get("jobs") or {}) == {"lint"}
   and "permissions" not in _li["jobs"]["lint"] and "continue-on-error" not in _li_txt
   and _li_run[-3:] == [f"pip install pyflakes=={_lint.PYFLAKES}", "python tools/test_lint.py", "python tools/lint.py"],
   "lint is read-only, runs on code pushes to main, pull requests and by hand (never a data commit), installs the "
   "pyflakes tools/lint.py pins, and runs the linter's tests and then the linter")
_ld, _lw, _lo = _lint.classify("a.py:1:1: undefined name 'x'\nb.py:2:3: invalid syntax\n    x = = 1\n        ^\n"
                               "c.py:1:1: 'os' imported but unused\n")
ok(len(_ld) == 2 and len(_lw) == 1 and not _lo and _lint.verdict(1, _ld, _lw, _lo) == 1
   and _lint.verdict(1, [], _lw, []) == 0 and _lint.verdict(1, [], [], ["Traceback (most recent call last):"]) == 2
   and _lint.verdict(1, [], _lw, ["a line no rule reads"]) == 2 and _lint.verdict(0, [], [], ["a line no rule reads"]) == 2
   and not _lint.classify("a.py:1:1: undefined name 'x'b.py:2:1: 'os' imported but unused\n")[1],
   "the linter fails on an undefined name or a syntax error, only warns on an unused import, and never passes output "
   "it cannot read")
# The recorders' guard (guard.yml, 15 Oct 2026) and who may send which alert level.
_gy_txt = (R / ".github/workflows/guard.yml").read_text()
_gy = yaml.safe_load(_gy_txt)
ok(_gy.get("permissions") == {"contents": "read", "actions": "write"}
   and "git push" not in _gy_txt and "git commit" not in _gy_txt and "pip install" not in _gy_txt,
   "the guard never commits, installs nothing, and may only start a re-run")
ok(set(_gy[True]["workflow_run"]["workflows"]) == {"record", "surface"}
   and _gy[True]["workflow_run"]["types"] == ["completed"]
   and set(_gy[True]) == {"workflow_run", "workflow_dispatch"}
   and _gy["concurrency"]["group"] == "guard" and _gy["concurrency"]["cancel-in-progress"] is False
   and "python tools/guard.py" in _gy_txt,
   "the guard runs after every recorder run and when dispatched (cron-job.org), in ONE queue, and actually runs guard.py")
# 24 Dec 2026: cron-job.org starts the recorders and this guard, so nothing here can report cron-job.org stopping. The
# last step pings a watcher outside both, only when guard.py read today as recorded (or closed) from the data.
_gs = _gy["jobs"]["guard"]["steps"]
_gping = [i for i, st in enumerate(_gs) if "secrets.HC_DAY" in str(st)]
_gread = [i for i, st in enumerate(_gs) if "python tools/guard.py" in str(st.get("run", "")) and st.get("id") == "guard"]
ok(len(_gping) == 1 and len(_gread) == 1 and _gread[0] < _gping[0]
   and _gs[_gping[0]].get("if") == "steps.guard.outputs.day == 'recorded' || steps.guard.outputs.day == 'closed'",
   "the guard tells the outside watcher the day is recorded only when it read that from the data")
_hl_txt = (R / ".github/workflows/health.yml").read_text()
_fr_txt = (R / ".github/workflows/freshness.yml").read_text()
ok("--level red" not in _hl_txt and "alert.py" not in _fr_txt
   and "--level green" in _hl_txt and "--level yellow" in _hl_txt,
   "only the guard can send RED; health sends the daily GREEN or a YELLOW, freshness pages no one (one lost day, one message)")
_hl_phone = [st for st in yaml.safe_load(_hl_txt)["jobs"]["health"]["steps"] if "alert.py" in str(st.get("run", ""))]
ok(len(_hl_phone) == 1 and _hl_phone[0].get("if") == "always()",
   "health's phone step runs even when the daily check fails (if: always()), so a FAIL still reaches the phone")
# health.yml (23 Sep 2026): the daily check in CI. It must stay read-only - two
# recorders already push to main - must actually run the check, and must never
# keep the temporary push trigger it was tested with on a branch.
_hl = yaml.safe_load((R / ".github/workflows/health.yml").read_text())
_hl_on = _hl[True]
_hl_run = " ".join(str(st.get("run", "")) for st in _hl["jobs"]["health"]["steps"])
ok(_hl["permissions"]["contents"] == "read" and "git push" not in _hl_run
   and "git commit" not in _hl_run, "health is read-only and never commits")
ok("tools/daily.py --no-pull" in _hl_run and "pipefail" in _hl_run,
   "health runs the whole daily check and keeps its exit code through the tee")
ok(set(_hl_on) == {"schedule", "workflow_dispatch"},
   f"health triggers only on its schedule and by hand (found {sorted(_hl_on)})")
_hmin, _hdays = cron_minutes(_hl_on["schedule"][0]["cron"])
ok(_hdays == "1-5" and _hmin > _fresh[-1] and _hmin % 15 != 0,
   f"health runs weekdays after freshness's late slot, off the quarter hours "
   f"({_hmin // 60:02d}:{_hmin % 60:02d} UTC)")
_fr_run = " ".join(str(st.get("run", "")) for st in frs["jobs"]["freshness"]["steps"])
ok("pip install" not in _fr_run,
   "freshness still installs nothing, so the missed-day alarm cannot break on a dependency")
srf = yaml.safe_load((R / ".github/workflows/surface.yml").read_text())
_srf_min, _srf_days = cron_minutes(srf[True]["schedule"][0]["cron"])
ok(_srf_days == _rec_days and _srf_min - _rec_min == 10,
   f"surface cron staggered exactly 10 min after record "
   f"({_srf_min//60:02d}:{_srf_min%60:02d} vs "
   f"{_rec_min//60:02d}:{_rec_min%60:02d} UTC)")
ok(_srf_min % 15 != 0,
   "surface cron avoids the quarter hours too")
_smeas, _ = _measured_delay(surf, _srf_min) if surf.exists() else (0, None)
_sland = _srf_min + max(_smeas, WORST_DELAY_MIN)
ok(_sland <= US_CLOSE_UTC_MIN or _GUARD,
   f"surface's worst delay seen still lands before the earlier close, or the after-close guard "
   f"makes a late landing a missed day rather than a wrong one "
   f"(lands {_sland // 60:02d}:{_sland % 60:02d}, close 20:00 UTC; guard {'live' if _GUARD else 'ABSENT'})")
_srf_run = " ".join(str(st.get("run", "")) for st in srf["jobs"]["surface"]["steps"])
ok("git add data/surface.csv" in _srf_run,
   "surface workflow stages the registered surface file")
ok("if [ -f data/surface_wide.csv ]; then git add data/surface_wide.csv; fi" in _srf_run,
   "surface workflow stages the wide file ONLY if it exists (a bare git add on a "
   "missing path exits 128 and would lose surface.csv)")
ok("git add data/" not in _srf_run.replace("git add data/surface.csv", "")
                                  .replace("git add data/surface_wide.csv", "")
                                  .replace("git add data/surface_monthly.csv", ""),
   "surface workflow stages nothing else under data/ - never the ATM panel")
ok(any("git diff --exit-code -- data/iv_history.csv" in str(st.get("run", ""))
       for st in srf["jobs"]["surface"]["steps"]),
   "surface workflow aborts if the ATM panel was touched")

print("\n=== I2. PANEL HEALTH (did the data arrive, not just: is the code right) ===")
phsrc = (R / "tools" / "panel_health.py").read_text()
ok("ast.literal_eval" in phsrc and '"SURFACE"' in phsrc,
   "reads the watchlist out of surface.py, so the two cannot drift apart")
ok("import requests" not in phsrc and "import surface" not in phsrc,
   "parses that list instead of importing it: no third-party dependency")
ok(not re.search(r"\.write_text\(|\bopen\([^)]*[\"']w[\"']|writer\(", phsrc),
   "panel_health is read-only: it never opens a file for writing")
# The DST shift is the kind of thing that is correct for half the year and then
# silently is not, so the session bounds are checked on both sides of it.
_phm = _iu.module_from_spec(_iu.spec_from_file_location("_ph_mod", R / "tools/panel_health.py"))
try:
    _iu.spec_from_file_location("_ph_mod", R / "tools/panel_health.py").loader.exec_module(_phm)
    ok(_phm.session_bounds_utc(_dt.date(2026, 10, 30)) == (13 * 60 + 30, 20 * 60),
       "session bounds under DST are 13:30-20:00 UTC")
    ok(_phm.session_bounds_utc(_dt.date(2026, 11, 2)) == (14 * 60 + 30, 21 * 60),
       "session bounds after the November shift are 14:30-21:00 UTC")
    # A missed trading day used to read as HEALTHY: on 16 Sep 2026 no recorder
    # ran and the only signal was that someone looked. It must FAIL, because
    # GitHub emails on failures and nothing else.
    # Written date-independently on purpose: the first version asserted the result
    # was exactly [16 Sep], which was true only on 16 Sep and failed the next day.
    _m = _phm.missed_trading_days(_dt.date(2026, 9, 15))
    ok(_dt.date(2026, 9, 16) in _m,
       "a skipped weekday is detected as a missed trading day")
    ok(not any(d.weekday() >= 5 for d in _m),
       "weekends are never counted as missed trading days")
    ok(_phm.missed_trading_days(_dt.date(2026, 11, 25)) == [] or
       _dt.date(2026, 11, 26) not in _phm.missed_trading_days(_dt.date(2026, 11, 25)),
       "Thanksgiving is not counted as a missed trading day")
    ok(_dt.date(2026, 10, 12) not in _phm.US_MARKET_HOLIDAYS,
       "Columbus Day is NOT a holiday: the stock market trades")
    # Good Friday is the one movable closure. 2027's was listed a week late until 23 Sep
    # 2026; check every year the list covers against a computed (Gregorian) Easter.
    def _easter(y):
        a_, b_, c_ = y % 19, y // 100, y % 100
        h_ = (19 * a_ + b_ - b_ // 4 - (b_ - (b_ + 8) // 25 + 1) // 3 + 15) % 30
        l_ = (32 + 2 * (b_ % 4) + 2 * (c_ // 4) - h_ - c_ % 4) % 7
        m_ = (a_ + 11 * h_ + 22 * l_) // 451
        return _dt.date(y, (h_ + l_ - 7 * m_ + 114) // 31, (h_ + l_ - 7 * m_ + 114) % 31 + 1)
    _H = _phm.US_MARKET_HOLIDAYS
    _gfd = lambda y: _easter(y) - _dt.timedelta(days=2)          # noqa: E731
    # A year is covered when the list holds holidays on both sides of its Good Friday.
    _gf = [_gfd(y) for y in sorted({d.year for d in _H})
           if any(d < _gfd(y) for d in _H) and any(d > _gfd(y) for d in _H)]
    ok(all(g in _phm.US_MARKET_HOLIDAYS for g in _gf)
       and not [d for d in _H if d.month in (3, 4) and d not in _gf],
       f"Good Friday is listed on the right date in every covered year ({[str(g) for g in _gf]})")
    # One holiday list, not two.
    _mgsrc = (R / "tools/model_gap.py").read_text()
    ok("from panel_health import US_MARKET_HOLIDAYS" in _mgsrc
       and "date(2026, 11, 26)" not in _mgsrc,
       "model_gap imports the holiday list instead of keeping a second copy")

    _fl = len(_phm.fails)
    # Deliberately provoking a failure, so its own output is swallowed: a FAIL
    # line printed here would read as a real one.
    import contextlib as _ctx, io as _io
    with _ctx.redirect_stdout(_io.StringIO()):
        _phm.check_landing([{"date": "2026-11-05",
                             "quote_time": "2026-11-05T21:30:00.000000Z"}] * 20,
                           [_dt.date(2026, 11, 5)])
    ok(len(_phm.fails) > _fl,
       "a snapshot after the close FAILS, which is what sends the email")
    # 28 Sep 2026: a run after the close came back with every quote stamped at the
    # close's last second, and passed. It must fail.
    _fl = len(_phm.fails)
    with _ctx.redirect_stdout(_io.StringIO()):
        _phm.check_landing([{"date": "2026-09-28",
                             "quote_time": "2026-09-28T19:59:59.000000Z"}] * 20,
                           [_dt.date(2026, 9, 28)])
    ok(len(_phm.fails) > _fl,
       "a snapshot whose quotes are pinned to the close's last second FAILS (28 Sep was after the close)")
    _fl = len(_phm.fails)
    with _ctx.redirect_stdout(_io.StringIO()):
        _phm.check_landing([{"date": "2026-09-29",
                             "quote_time": "2026-09-29T19:38:57.000000Z"}] * 20,
                           [_dt.date(2026, 9, 29)])
    ok(len(_phm.fails) == _fl,
       "a snapshot 21 minutes before the close still passes (it warns, it does not fail)")
    _wl = len(_phm.warns)
    with _ctx.redirect_stdout(_io.StringIO()):
        _phm.check_landing([{"date": "2026-10-02", "quote_time": "2026-10-02T19:40:00.000000Z"}] * 20,
                           [_dt.date(2026, 10, 2)])
    _w_late = len(_phm.warns) > _wl
    _wl = len(_phm.warns)
    with _ctx.redirect_stdout(_io.StringIO()):
        _phm.check_landing([{"date": "2026-10-02", "quote_time": "2026-10-02T18:32:00.000000Z"}] * 20,
                           [_dt.date(2026, 10, 2)])
    ok(_w_late and len(_phm.warns) == _wl,
       "a day the outside trigger did not start (landed 19:40) warns; one it started (18:32) does not")
    # 9 Oct 2026: the window is New York time. After the clock change the trigger lands 19:31 UTC
    # (14:31 New York) - quiet; a trigger left at 18:30 UTC lands 13:31 New York - warns; on an early
    # close the 11:31 New York landing is the expected one.
    def _landing_warns(day, stamp):
        _w0 = len(_phm.warns)
        with _ctx.redirect_stdout(_io.StringIO()):
            _phm.check_landing([{"date": day, "quote_time": f"{day}T{stamp}:00.000000Z"}] * 20,
                               [_dt.date.fromisoformat(day)])
        return len(_phm.warns) > _w0
    ok(not _landing_warns("2026-11-02", "19:31") and _landing_warns("2026-11-02", "18:31")
       and not _landing_warns("2026-11-27", "16:31"),
       "the trigger window is judged in New York time: 14:31 New York quiet after the clock change, 13:31 warns; 11:31 on an early close quiet")
    _phm.fails.clear(); _phm.warns.clear()
except Exception as _e:
    ok(False, f"panel_health session checks are importable ({_e})")

ok("SURFACE_LANDED_HOUR_UTC" in phsrc and "SURFACE_START" in phsrc,
   "a missing surface.csv before the first run has landed is PEND, not FAIL")
ok("def now_utc" in phsrc and "date.today()" not in phsrc,
   "one clock seam in UTC: same verdict on a runner and on a laptop")
ok(int(re.search(r"SURFACE_LANDED_HOUR_UTC = (\d+)", phsrc).group(1)) * 60
   <= _fresh[-1],
   "the checker starts judging no later than the last freshness cron of the day")
ok("sys.exit(main())" in phsrc and "return 1" in phsrc,
   "exits non-zero on failure, which is what actually sends the email")
ok(phsrc.count("warns.append") == 1 and "return 1" not in phsrc.split("def warn")[1].split("def ")[0],
   "warnings never change the exit code (an alert that cries wolf stops being read)")
_ph = _result("tools/panel_health.py")
# This one is about the DATA, not the code. Everything above checks that
# panel_health is written correctly; this checks what it currently says. A
# failure here is a real gap in the panels - a missed trading day, a snapshot
# outside the session - and is fixed by collecting data, never by editing a
# test. The reason is quoted so it cannot be mistaken for a code regression.
_ph_reasons = [ln.strip()[6:].split(".")[0]
               for ln in (_ph.stdout or "").splitlines() if ln.strip().startswith("FAIL")]
ok(_ph.returncode == 0,
   "panel_health passes against the live panels"
   + (f" -- DATA problem, not code: {'; '.join(_ph_reasons)[:160]}"
      if _ph.returncode else ""))

ok("ACCEPTED_GAPS" in phsrc and "report_missed" in phsrc,
   "a lost trading day can be accepted, so the daily alarm does not cry wolf forever")
_acc = re.findall(r"date\((\d{4}), (\d+), (\d+)\): \(", phsrc)
ok(len(_acc) <= 5, f"accepted gaps stay few ({len(_acc)}); this is not a dumping ground")
ok(all(len(m) > 80 for m in re.findall(r"date\(\d{4}, \d+, \d+\): \((.*?)\),\n", phsrc, re.S)),
   "every accepted gap records why it was accepted")

print("\n=== J. GUARD ORDER ===")
msrc = (R / "record.py").read_text()
ok(0 < msrc.find("is_trading_day(s, today)") < msrc.find("if rows:"),
   "holiday guard returns BEFORE any write")
ok("migrate_header()" in msrc[msrc.find("def append"):msrc.find("def probe")],
   "migrate_header runs inside append(), i.e. only when rows exist")
ok("already_recorded" in msrc, "idempotent: re-running the same day cannot duplicate")

print("\n=== K. PUBLIC SITE (index.html, tools/monitor.html, tools/lab.html, tools/volrec.js) ===")
site = (R / "tools/volrec.js").read_text()
mon = (R / "tools/monitor.html").read_text()
idx = (R / "index.html").read_text()
lab = (R / "tools/lab.html").read_text(encoding="utf-8")
ok("h.forEach((k,i)=>o[k]=c[i])" in site, "parses by header NAME, not position")
ok("split(/\\r?\\n/)" in site, "handles CRLF")
# 23 Dec 2026: the script had no version and the stylesheet a hand-typed date, so for ten minutes after a push a browser
# could run a new page on an old script. Each page asks for both by their content (tools/site_results.py --keys writes it).
_spk = importlib.util.spec_from_file_location("_site_keys", R / "tools/site_results.py")
_smk = importlib.util.module_from_spec(_spk)
_spk.loader.exec_module(_smk)
_stale = _smk.stale_keys(R)
ok(not _stale, "every page loads the shared stylesheet and runtime, each by the content it has now"
               + (f" ({'; '.join(_stale)[:300]})" if _stale else ""))
_js = lambda name: re.findall(r'"([A-Z.]+)"', re.search(re.escape(name) + r"\s*=\s*\[(.*?)\]", site, re.S).group(1))
ok(sorted(_js("V.WATCHLIST")) == sorted(syms) and len(_js("V.WATCHLIST")) == len(syms),
   "site watchlist matches record.py (a new ticker would otherwise show as absent)")
ok(_js("V.SURFACE") == re.findall(r'"([A-Z.]+)"', re.search(r"^SURFACE\s*=\s*\[(.*?)\]", (R / "surface.py").read_text(), re.S | re.M).group(1)),
   "site surface list matches surface.py")
_ph = (R / "tools/panel_health.py").read_text()
_start = re.search(r"SURFACE_START = date\((\d+), (\d+), (\d+)\)", _ph).groups()
ok(f'V.SURFACE_START = "{int(_start[0]):04d}-{int(_start[1]):02d}-{int(_start[2]):02d}"' in site
   and f"V.STALE_DAYS = {re.search(r'STALE_DAYS = (\d+)', _ph).group(1)};" in site
   and f"V.SURFACE_LANDED_HOUR_UTC = {re.search(r'SURFACE_LANDED_HOUR_UTC = (\d+)', _ph).group(1)};" in site,
   "site health rules use the same constants as panel_health.py")
# The real invariant is about CODE, not words: the site must never LOAD Bloomberg
# data. The first version of this check failed on any occurrence of the word, which
# would also have failed the page for saying, correctly, that Bloomberg is NOT used.
# Disclosure is the opposite of a violation, so only executable code is inspected.
def _scripts(html):
    return " ".join(re.findall(r"<script\b[^>]*>(.*?)</script>", html, re.S | re.I))
_code = site + _scripts(idx) + _scripts(mon) + _scripts(lab)
ok(not re.search(r"bloomberg|omon|\bIVM\b|\.xlsx|surface_wide", _code, re.I),
   "the site's code loads no Bloomberg data (and not the unregistered wide file)")
_fetches = set(re.findall(r"data/[A-Za-z0-9_.-]+\.(?:csv|json)", _code))
ok(_fetches <= {"data/iv_history.csv", "data/surface.csv"},
   f"the site fetches only the two registered panels ({sorted(_fetches)})")
# 23 Sep 2026: the site now PUBLISHES Bloomberg-derived aggregates, under the rule
# Pepperdine's subscription administrator confirmed on 17 Sep: derived figures may be
# published with "Source: Bloomberg Finance L.P."; raw Bloomberg data may not enter an
# open repository. These checks are that rule, applied to the page.
_ATTR = "Source: Bloomberg Finance L.P."
_bsec = re.search(r'<section class="section" id="bloomberg">(.*?)</section>', idx, re.S)
ok(_bsec is not None and "Derived aggregates only" in _bsec.group(1),
   "the Bloomberg section exists and says it holds derived aggregates only")
_blocks = re.split(r'<div class="(?:prose|fig)"', _bsec.group(1))[1:] if _bsec else []
ok(_blocks and all(_ATTR in b for b in _blocks if re.search(r"\d\.\d", b)),
   f"every block of the Bloomberg section that states a figure carries the attribution "
   f"({len(_blocks)} blocks)")
_uncited_sec = [m.group(1)[:40] for m in re.finditer(r"<section\b[^>]*>(.*?)</section>", idx, re.S)
                if re.search(r"Bloomberg", m.group(1)) and re.search(r"\d\.\d", m.group(1))
                and _ATTR not in m.group(1)]
ok(not _uncited_sec, f"no section of the page states a Bloomberg-related figure without the "
                     f"attribution ({_uncited_sec or 'none'})")
_raw = re.findall(r"\b[A-Z]{1,5} \d{1,2}/\d{1,2}/\d{2} [CP]\d|\bIFwd\b|\bIVM\b|\bIBrw\b|\bOMON\b",
                  idx + mon + lab)
ok(not _raw, f"no raw Bloomberg data on the site: no terminal tickers, IVM, IFwd, IBrw or "
             f"OMON fields ({_raw[:3] or 'none'})")
# 23 Sep 2026: the site also publishes OPRA-derived aggregates, under Databento's User
# Agreement (read 23 Sep): derived figures are redistribution, allowed for historical
# OPRA data with explicit attribution to Databento (section 1.6). The same rules as
# Bloomberg's, keyed on "Databento" because the page says "not consolidated OPRA"
# beside figures that are not OPRA's.
_DB = "Data provided by Databento"
_osec = re.search(r'<section class="section" id="opra">(.*?)</section>', idx, re.S)
ok(_osec is not None and "Derived aggregates only" in _osec.group(1),
   "the OPRA section exists and says it holds derived aggregates only")
_oblocks = re.split(r'<div class="(?:prose|fig)"', _osec.group(1))[1:] if _osec else []
ok(_oblocks and all(_DB in b for b in _oblocks if re.search(r"\d", re.sub(r"<[^>]+>", "", b))),
   f"every block of the OPRA section that states a figure credits Databento ({len(_oblocks)} blocks)")
_uncredited = [m.group(1)[:40] for m in re.finditer(r"<section\b[^>]*>(.*?)</section>", idx, re.S)
               if re.search(r"Databento", m.group(1)) and re.search(r"\d\.\d", m.group(1))
               and _DB not in m.group(1)]
ok(not _uncredited, f"no section of the page states a Databento-derived figure without the "
                    f"credit ({_uncredited or 'none'})")
# A registered file's own name is a link, not a load (H8's ends "-vs-opra-quotes.md", in the ledger since 23 Dec 2026).
_loads = _code
for _p in (R / "hypotheses").glob("*.md"):
    _loads = _loads.replace(_p.name, "")
ok(not re.search(r"databento|cbbo|\bopra\b", _loads, re.I),
   "the site's code loads no OPRA data")
_osi = re.findall(r"\b[A-Z]{1,6}\s*\d{6}[CP]\d{8}\b", idx + mon + lab)
ok(not _osi, f"no raw OPRA data on the site: no option symbol ({_osi[:3] or 'none'})")
ok("DGS1MO" in idx and "VIXCLS" in idx and "retrieved from FRED" in idx,
   "the site cites both FRED series in FRED's own form")
# 11 Nov 2026: for 25 days after the 17 Oct reader fix the page kept Bloomberg figures the fixed reader no longer
# prints (three table rows, the day-count sentence, the 21-month sentence, one narrative sentence): nothing compared
# the page with the reader. tools/site_bloomberg.py does, figure by figure, where the licensed exports are (this
# Mac; a SKIP elsewhere). Everywhere, H5a's and H5b's pooled figures - which no maintained tool prints - must be
# the RECORD's (the H5 file's corrected reading of 17 Oct), in the page's narrative and in its hypothesis table:
# two passages of one page agreeing with each other proves nothing (Astra, 11 Nov).
_sbs = importlib.util.spec_from_file_location("_site_bloomberg", R / "tools/site_bloomberg.py")
_sbm = importlib.util.module_from_spec(_sbs)
_sbs.loader.exec_module(_sbm)
_pvr = _sbm.page_vs_record(idx, (R / "hypotheses/2026-09-19-h5-wing-quote-quality.md").read_text(encoding="utf-8"))
ok(not _pvr, "the page states H5a and H5b as the H5 file's corrected reading does, in its narrative and in its "
             f"hypothesis table ({'; '.join(_pvr) or 'they agree'})")
_tsb = subprocess.run([sys.executable, str(R / "tools/test_site_bloomberg.py")], capture_output=True, text=True)
_nsf = sum(1 for _ln in _tsb.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_nsp = sum(1 for _ln in _tsb.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_tsb.returncode == 0 and _nsf == 0 and _nsp >= 45,
   f"the site-Bloomberg checker's tests pass ({_nsp} cases, {_nsf} failures)")
_sbr = _result("tools/site_bloomberg.py")       # started at the top
if _sbm.DEFAULT_DIR.is_dir():
    ok(_sbr.returncode == 0 and "RESULT: VERIFIED" in _sbr.stdout,
       "the page's Bloomberg figures are exactly what the fixed reader prints from the exports "
       f"({([_l.strip() for _l in _sbr.stdout.splitlines() if 'RESULT' in _l or 'FAIL' in _l] or ['no output'])[-1][:110]})")
else:
    print("  SKIP  the page's Bloomberg figures against the reader (the licensed exports are not on this machine)")
# 13 Nov 2026: with H5e's FINAL reading, H7's verdict, H3's reading of record and the timing reading recorded, the
# page's ledger still said "0.41 over 90 readings" for H3 and "Collecting" for H7: typed figures go stale. The dek's
# results line, the ledger's results and the H7 and timing blocks are now generated by tools/site_results.py from
# the hypothesis files (Gabriel's decision, 12 Nov). The page must be exactly that rendering; a record missing or not
# in its writer's form is a FAIL, never a pass. No licensed file is read: the records are public aggregates.
_srs = importlib.util.spec_from_file_location("_site_results", R / "tools/site_results.py")
_srm = importlib.util.module_from_spec(_srs)
_srs.loader.exec_module(_srm)
_srp = _srm.check(idx)
ok(not _srp, "the page's results passages are exactly what the hypothesis files record (tools/site_results.py: "
             f"{'; '.join(_srp)[:200] or 'they agree'})")
# 13 Nov 2026 (Astra): the comparison above sees only the bytes between the markers. A passage moved into an element
# never shown, the in-sample paragraph gone from above the H7 passage, ledger rows reading each other's results, or a
# contradicting verdict typed elsewhere on the page all passed it. placement() holds the page to its built layout.
# Astra's follow-up, 13 Nov: it also pins the ledger function and reads the page's styles and tools/volrec.css.
_srcss = R / "tools/volrec.css"
_srw = (_srm.placement(idx, _srcss.read_text(encoding="utf-8")) if _srcss.is_file()
        else ["tools/volrec.css is missing"])
ok(not _srw, "the page's results passages sit where they belong, beside what they answer, read under their own ids, "
             f"their verdicts stated nowhere else ({'; '.join(_srw)[:200] or 'they do'})")
# 23 Dec 2026: the ledger lists every registered claim (H8 had no row for 19 days). A WARN, never a FAIL: the private run
# needs "0 fail" on verdict night, minutes after H8's own row goes out of date.
_gaps = _srm.ledger_gaps(idx, [p.name for p in (R / "hypotheses").glob("*.md")], _h8_state is True)
warn(not _gaps, "the page's ledger lists every registered claim, H8 as its file has it" + (f" ({'; '.join(_gaps)})" if _gaps else ""))
# 23 Dec 2026: Cboe approved aggregate statistics (4 Nov), so no page or front document gives one day's index level or one
# fund's gap. The values come from H3's registered table: none is listed here or printed. HANDOFF is left out: the verdict
# writer adds to it, and a chance match there must not stop a verdict.
_dayfiles = ("index.html", "tools/monitor.html", "tools/lab.html", "README.md", "PAPER-DRAFT.md", "PAPER-OUTLINE.md",
             "EXPLAINER.md", "LESSON.md", "SCCUR-PITCH.md")
try:
    _oneday = _srm.one_day_levels((R / "hypotheses/2026-09-12-h3-free-data-model-free.md").read_text(encoding="utf-8"),
                                  {f: (R / f).read_text(encoding="utf-8") for f in _dayfiles})
except (OSError, _srm.Unrecognised) as _e:
    _oneday = [f"could not be read ({type(_e).__name__})"]
ok(not _oneday, f"no public page or front document gives one day's index level or one fund's gap ({'; '.join(_oneday)[:200] or 'none does'})")
# 24 Dec 2026: 23 lines of the tests' made-up inputs, and two drafts, still held real closes beside their dates. The check
# above reads the public pages by their wording; tools/close_scan.py compares values, in every file. Its known answers run
# everywhere. The files are read where the closes are (this Mac, never the repository) and never on GitHub: a chance match
# there must not stop a verdict.
try:
    import close_scan as _csc
    _cs = lambda text: [n for n, _ in _csc.beside_dates(text, {"OVX": {"2031-02-03": 77.77, "2031-02-04": 66.66}})]
    _cs_sees = [_cs("2031-02-03  77.77"), _cs("it closed at 77.77 on 3 Feb"), _cs("February 3, 2031: 77.770"),
                _cs("(2031-02-03,\n 77.77)"), _cs("2031-02-03 77.8")]
    _cs_lets = [_cs("2031-02-04 77.77"), _cs("2031-02-03 77.78 177.77 77.7712"), _cs("2031-02-03\n77.8"), _cs("77.77"),
                _cs("2031-02-03\n\n77.77"), _cs("### 77.8 Result, 3 February 2031")]
    ok(_cs_sees == [[1], [1], [1], [2], [1]] and _cs_lets == [[]] * 6,
       "the close scan sees a close beside its date (five ways) and lets another day's, a near miss, a bare number and a heading's pass")
    _cs_c = {} if os.environ.get("GITHUB_ACTIONS") else _csc.closes_for(R)
    if _cs_c:
        _cs_n, _cs_hits = _csc.scan(R, _cs_c)
        ok(_cs_n > 50 and not _cs_hits, f"no file prints one of Cboe's daily closes beside its date ({_cs_n} files read, closes "
           f"to {_csc.newest(_cs_c)}; {'; '.join(_cs_hits)[:200] or 'none does'})")
    else:
        print("  SKIP  no file prints one of Cboe's daily closes beside its date (the closes are not on this machine)")
except Exception as _e:
    ok(False, f"the close scan runs ({type(_e).__name__}: {str(_e)[:80]})")
_rmg = _srm.readme_gaps(R)
ok(not _rmg, f"the README's results table is what the hypothesis files record ({'; '.join(_rmg)[:200] or 'it is'})")
_tsr = subprocess.run([sys.executable, str(R / "tools/test_site_results.py")], capture_output=True, text=True)
_nrf = sum(1 for _ln in _tsr.stdout.splitlines() if _ln.strip().startswith("FAIL"))
_nrp = sum(1 for _ln in _tsr.stdout.splitlines() if _ln.strip().startswith("PASS"))
ok(_tsr.returncode == 0 and _nrf == 0 and _nrp >= 188,
   f"the site-results generator's tests pass ({_nrp} cases, {_nrf} failures)")
# 4 Nov 2026: the Lab page publishes the lab/ side study's aggregates (OPRA via Databento), generated by
# lab/report.py from the private summaries once Cboe had granted permission and Gabriel had said yes. The
# OPRA section's rules hold for the whole page, every section and every figure; and the page is exactly
# what the generator gives, so a hand edit or a stale render shows up here, not in public.
_lab_text = lambda h: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))
_lab_parts = [m.group(1) for tag in ("section", "figure")
              for m in re.finditer(rf"<{tag}\b[^>]*>(.*?)</{tag}>", lab, re.S)]
# Every part, not only those with a decimal, a cent or a per cent sign: whole numbers are figures too (Astra,
# 4 Nov 2026 - "127 months" or "2,000 resamples" passed the first version uncredited).
_lab_bare = [_lab_text(p_)[:48] for p_ in _lab_parts if _DB not in p_]
ok(len(_lab_parts) >= 12 and not _lab_bare,
   f"every section and every figure of the Lab page credits Databento, whole numbers included "
   f"({len(_lab_parts)} parts; uncredited: {_lab_bare or 'none'})")
ok("Aggregates only" in lab and "Cboe index levels: Cboe Global Markets" in lab and "Alpaca Markets" in lab,
   "the Lab page says aggregates only and credits Cboe and Alpaca")
_lab_nav = {"index.html": '["Lab", "tools/lab.html", "lab"]', "tools/monitor.html": '["Lab", "lab.html", "lab"]',
            "tools/lab.html": '["Lab", "lab.html", "lab"]'}
ok(all(v in (R / k).read_text(encoding="utf-8") for k, v in _lab_nav.items()) and 'here: "lab"' in lab,
   "every page's navigation reaches the Lab page, and the Lab page marks itself current")
_lrs = _iu.spec_from_file_location("_lab_report", R / "lab/report.py")
_lrm = _iu.module_from_spec(_lrs); _lrs.loader.exec_module(_lrm)
# The page's figures come from the private summaries, which a fresh clone (or CI) does not have. What any clone
# can do is hold each figure to the one lab/REGISTRATION.md logged for the SAME fund and the SAME measure: a figure
# found anywhere in the registration proves nothing about the sentence it sits in (Astra, 4 Nov 2026). Each
# extraction must find every fund it expects, so a pattern that stops matching fails rather than passes empty.
_lreg = re.sub(r"\s+", " ", (R / "lab/REGISTRATION.md").read_text())
_g1 = lambda pat, t: (re.search(pat, t) or [None, ""])[1]
_lab_cut = lambda anchor: lab[lab.find(anchor):lab.find("</table>", lab.find(anchor))] if anchor in lab else ""
_F4, _F5 = {"SPY", "QQQ", "IWM", "USO"}, {"SPY", "QQQ", "IWM", "GLD", "USO"}
_rk = dict(re.findall(r"(SPY|QQQ|IWM|USO) ([\d.]+)", _g1(r"cents kept per \$1 of paper return:\*\* (.*?) \(", _lreg)))
# A bar's value is read inside its own row (lm-k, then its lm-bar, then its lm-v): GLD's row has no bar, and a
# looser pattern ran on into USO's row and read USO's figure as GLD's.
_pk = dict(re.findall(r'<span class="lm-k">(\w+)</span><span class="lm-bar">.*?</span><span class="lm-v">([\d.]+)¢</span>', lab))
_rg = _g1(r"GLD undefined \(paper -([\d.]+)%/mo\)", _lreg)
ok(set(_rk) == _F4 and _pk == _rk and bool(_rg)
   and f'<span class="lm-k">GLD</span><span class="lm-note">lost {float(_rg or 0):.2f}% of the account a month' in lab,
   f"the Leak Map's cents kept are the registration's, fund by fund, and GLD is listed with its logged loss, "
   f"never drawn ({_pk})")
_rc = dict(re.findall(r"(SPY|QQQ|IWM|GLD|USO) -([\d.]+)%", _g1(r"COVID trade \(24 Feb -> 20 Mar 2020\): (.*?) of capital", _lreg)))
_cm = re.search(r"the COVID trade \(([^)]*)\) cost (.*?) of the account", lab)
_pc = dict(re.findall(r'(SPY|QQQ|IWM|GLD|USO) <span class="m">([\d.]+)%</span>', _cm.group(2))) if _cm else {}
ok(set(_rc) == _F5 and _cm is not None and _cm.group(1) == "24 February to 20 March 2020"
   and set(_pc) == set(sorted(_rc, key=lambda s_: -float(_rc[s_]))[:3]) and all(_pc[s_] == _rc[s_] for s_ in _pc),
   f"the COVID sentence names the registration's three largest COVID losses, each with its own logged figure ({_pc})")
_t3 = _lab_cut("Table 3")
_st3 = {r_[0]: r_[1:] for r_ in re.findall(r'<tr><td>(SPY|QQQ|IWM|GLD|USO)</td><td class="r">([\d.]+)</td>'
                                            r'<td class="r">([\d.]+)</td><td class="r">([\d.]+)</td>', _t3)}
_rdd = dict(re.findall(r"(SPY|QQQ|IWM|GLD|USO) ([\d.]+)%", _g1(r"median max drawdown (.*?); P\(equity", _lreg)))
_rru = dict(re.findall(r"(SPY|QQQ|IWM|GLD|USO) ([\d.]+)%",
                       _g1(r"P\(equity < \$0\.50 within ten years\) (.*?) \(conditional", _lreg)))
ok(set(_st3) == set(_rdd) == set(_rru) == _F5 and all(_st3[s_][0] == _rdd[s_] and _st3[s_][2] == _rru[s_] for s_ in _F5),
   "Table 3's median drawdown and chance of falling below half are the registration's, fund by fund")
_ra = re.search(r"GLD \(n=(\d+)\) median max drawdown ([\d.]+)% \(registered [\d.]+%\), p95 ([\d.]+)% \(([\d.]+)%\), "
                r"P\(equity < \$0\.50\) ([\d.]+)% \([\d.]+%\); USO \(n=(\d+)\) ([\d.]+)% \([\d.]+%\), ([\d.]+)% \(([\d.]+)%\), "
                r"([\d.]+)% \([\d.]+%\)", _lreg)
_pa3 = {r_[0]: r_[1:] for r_ in re.findall(r'<tr class="ab"><td><span class="abl">(GLD|USO), all (\d+) months</span></td>'
                                            r'<td class="r">([\d.]+)</td><td class="r">([\d.]+)</td><td class="r">([\d.]+)</td>', _t3)}
ok(_ra is not None and set(_pa3) == {"GLD", "USO"}
   and _pa3["GLD"] == (_ra[1], _ra[2], _ra[3], _ra[5]) and _pa3["USO"] == (_ra[6], _ra[7], _ra[8], _ra[10])
   and _st3.get("GLD", ("", ""))[1] == _ra[4] and _st3.get("USO", ("", ""))[1] == _ra[9],
   "Table 3's added-back GLD and USO rows are the registration's (months, drawdowns, chance), and so are their "
   "registered 1-in-20 drawdowns")
_t1 = _lab_cut("Table 1")
_p20 = {r_[0]: r_[1:] for r_ in re.findall(r'<tr><td>(SPY|QQQ|IWM|GLD|USO)</td><td class="r">([^<]*)</td>'
                                            r'<td class="k r">[^<]*</td><td class="r">(\d+) of (\d+)</td>', _t1)}
_rcl = dict(re.findall(r"(SPY|QQQ|IWM|GLD|USO) (\d+)", _g1(r"Called months at 20%: (.*?) of ~", _lreg)))
ok(set(_p20) == set(_rcl) == _F5 and all(_p20[s_][1] == _rcl[s_] for s_ in _F5)
   and _p20["SPY"][0] == _g1(r"SPY paper ([+-][\d.]+) -> kept", _lreg),
   f"Table 1's months with a margin call at 20% are the registration's, fund by fund, and so is SPY's paper return there "
   f"({ {s_: v_[1] for s_, v_ in _p20.items()} })")
# The key numbers: each value is read with the label in its own card, so a figure under another fund's or measure's
# label fails. The first version found SPY's COVID loss anywhere in a value cell, and "QQQ's COVID month" above it
# would have passed (Astra's follow-up, 4 Nov 2026).
_kpi = re.findall(r'<div class="kpi-k">([^<]*)</div><div class="kpi-v">([^<]*)</div>', lab)
_keq = [float(_rk.get(s_, "nan")) for s_ in ("SPY", "QQQ", "IWM")]
_kru = [float(v_) for v_ in _rru.values()] or [float("nan")]
_kwant = [("Kept on SPY, QQQ, IWM", f"{min(_keq):.0f}–{max(_keq):.0f}¢"), ("Kept on USO", f"{float(_rk.get('USO', 'nan')):.0f}¢"),
          ("SPY at 20% of the account", f"{_rcl.get('SPY')} of {_p20.get('SPY', ('', '', ''))[2]}"),
          ("SPY's COVID month", f"−{_rc.get('SPY')}%"), ("Chance of falling below half", f"{min(_kru):.1f}–{max(_kru):.1f}%")]
ok(_kpi == _kwant, f"every key number at the top of the Lab page sits under its own label and is the registration's "
   f"figure for that fund and measure ({_kpi})")
_cap = {m_[0]: m_[1:] for m_ in re.findall(
    r"<b>(\w+)</b> on (\w+) \([\d.]+ to [\d.]+ in the data\)\. Crosses zero at ([\d.]+)(, outside its own interval)?; "
    r"90% interval ([\d.]+) to ([\d.]+); (\d+)% of resamples", lab)}
_rx = {m_[0]: m_[1:] for m_ in re.findall(
    r"(SPY|QQQ|IWM|GLD|USO) (?:crossing )?(VIX|VXN|RVX|GVZ|OVX) ([\d.]+) \((?:90% |interval )?([\d.]+)\.\.([\d.]+)"
    r"( excludes it)?; (\d+)(?: of 2,000 resamples out of range| out)\)", _lreg)}
ok(set(_cap) == set(_rx) == _F5 and all(
       _cap[s_][:2] == _rx[s_][:2] and _cap[s_][3:5] == _rx[s_][2:4] and bool(_cap[s_][2]) == bool(_rx[s_][4])
       and _cap[s_][5] == f"{100 * int(_rx[s_][5]) / 2000:.0f}" for s_ in _F5),
   "every Break-Even caption has the registration's index, crossing, 90% interval and share of resamples outside, "
   "and says so only where the interval excludes the crossing")
_ru = re.search(r"added-back USO line: paper ([+-][\d.]+)%/mo, kept [+-][\d.]+%/mo, ([\d.]+) cents per \$1", _lreg)
_pu = re.search(r'<span class="abl">USO, all \d+ months</span></td><td class="r">([+−-][\d.]+)</td><td class="k r">([\d.]+)</td>',
                _lab_cut('id="fig1"'))
ok(_ru is not None and _pu is not None and _pu.groups() == _ru.groups() and f"USO keeps {_ru[2]} cents." in lab,
   "USO's added-back row and the Leak Map's caption carry the registration's corrected paper return and cents kept")
_rcl5 = dict(re.findall(r"- (P\d): (.*?\.)(?= - P\d:|$)", _g1(r"## Predictions \(made before any lab data is bought\) (.*?) ## Log", _lreg)))
_rv = dict(re.findall(r"(P\d) (fails|holds as written|holds)", _g1(r"Summary of the whole study:\*\* (.*?)\. For a retail", _lreg)))
_pp = {m_[0]: m_[1:] for m_ in re.findall(r'<td class="hid">(P\d)</td><td class="claim">(.*?)</td><td><span class="hs" '
                                          r'data-h="tested">Tested, (fails|holds as written|holds)</span>', lab)}
ok(len(_rcl5) == len(_rv) == len(_pp) == 5 and all(
       __import__("html").unescape(_pp[p_][0]) == _rcl5[p_][0].upper() + _rcl5[p_][1:] and _pp[p_][1] == _rv[p_]
       and _lrm.CLAIMS[p_] == _rcl5[p_] and _lrm.LOGGED[p_] == (_rv[p_] != "fails") for p_ in _rcl5),
   "the predictions table quotes each registered claim word for word beside its logged verdict, and the generator's "
   "own copies of both are the registration's")
_p3r = re.search(r"P3 still holds on 5 of 5;\*\* the range is ([\d.]+)-([\d.]+)x", _lreg)
_p1r = _g1(r"no fund keeps under 50 cents per \$1 \((.*?); GLD undefined\)", _lreg)
ok(_p3r is not None and f"5 of 5 funds, {_p3r[1]} to {_p3r[2]} times" in lab and _p1r and f"{_p1r}; GLD has no paper profit" in lab
   and "rises with the index only on GLD" in _lreg and "Rises on 1 of 5 (GLD)" in lab,
   "the predictions' evidence is the registration's: P1's cents per fund, P3's range, P4's one fund")
_su = re.search(r"USO's straddle is ([+-][\d.]+) per \$1 at mid .*? the registered ([+-][\d.]+)", _lreg)
_sg = re.search(r"GLD's sensitivity stands:\*\* ([+-][\d.]+) -> ([+-][\d.]+)", _lreg)
_c1 = lambda v_: _lrm.num(100 * float(v_), 1, True)
ok(_su is not None and _sg is not None
   and f'from <span class="m">{_c1(_sg[1])}</span> to <span class="m">{_c1(_sg[2])}</span>' in lab
   and f'USO earns <span class="m">{_c1(_su[1])}</span> instead of <span class="m">{_c1(_su[2])}</span>' in lab,
   "the excluded-months limit carries the registration's GLD and USO sensitivity, in cents per dollar of premium")
try:
    _lab_now = _lrm.render()
except SystemExit as _e:
    _lab_now = _e
if _lab_now is None:
    print("  SKIP  the Lab page against the lab summaries (the private summaries are not on this machine)")
elif isinstance(_lab_now, SystemExit):
    ok(False, f"the Lab page is exactly what lab/report.py renders from the lab summaries (it refused to render: {_lab_now})")
else:
    ok(_lab_now == lab, "the Lab page is exactly what lab/report.py renders from the lab summaries")

# The site's countdowns run off its own copy of when the recorders start. A stale copy is a public clock that
# is quietly wrong, which is worse than no clock: moving the workflows on 16 Sep did exactly that until this
# caught it, and from 30 Sep (the outside trigger) the copy was GitHub's backup cron, so the rail counted to
# 09:47 New York all winter while the recorders started at 14:30 (found 3 Nov 2026). The site now mirrors the
# start times, the early closes and the holidays from record.py, tools/guard.py and tools/panel_health.py, and
# its nextTrigger is run here on the dates that matter, against the same rule computed in Python.
import json as _jsk, shutil as _shk
from zoneinfo import ZoneInfo as _ZIk
def _jsv(name):
    _jm = re.search(rf"V\.{name} = (.*?);\n", site, re.S)
    try:
        return _jsk.loads(_jm.group(1)) if _jm else None
    except ValueError:
        return None
_gsk = _iu.spec_from_file_location("_guard_site", R / "tools/guard.py")
_gdk = _iu.module_from_spec(_gsk); _gsk.loader.exec_module(_gdk)
_PANEL = {"record": "atm", "surface": "surface"}
def _hmk(m):
    return [m // 60, m % 60]
_tx = ", ".join(f"{p} {_gdk.PANELS[g][2] // 60:02d}:{_gdk.PANELS[g][2] % 60:02d}" for p, g in _PANEL.items())
ok(_jsv("TRIGGER_NY") == {p: _hmk(_gdk.PANELS[g][2]) for p, g in _PANEL.items()}
   and _jsv("EARLY_TRIGGER_NY") == {p: _hmk(_gdk.PANELS[g][3]) for p, g in _PANEL.items()}
   and [_hmk(_gdk.PANELS["atm"][2]), _hmk(_gdk.PANELS["atm"][3])] == [list(rec.TRIGGER_NY), list(rec.EARLY_TRIGGER_NY)],
   f"site's start times match record.py and the guard ({_tx} New York, earlier on an early close)")
ok(_jsv("EARLY_CLOSES") == sorted(d.isoformat() for d in rec.EARLY_CLOSES)
   and _jsv("HOLIDAYS") == sorted(d.isoformat() for d in _gdk.ph.US_MARKET_HOLIDAYS),
   f"site's early closes and holidays match record.py and panel_health.py "
   f"({len(rec.EARLY_CLOSES)} and {len(_gdk.ph.US_MARKET_HOLIDAYS)})")
ok('V.nextTrigger("record", now)' in site and 'V.nextTrigger("surface", now)' in mon
   and not re.search(r"RECORD_CRON|SURFACE_CRON|nextRun", site + mon),
   "the site's countdowns count to the recorders' real start, not to GitHub's backup cron")
_NYk = _ZIk("America/New_York")
def _next_start(panel, now):
    _tg, _d = _gdk.PANELS[_PANEL[panel]], now.astimezone(_NYk).date()
    while True:
        if _d.weekday() < 5 and _d not in _gdk.ph.US_MARKET_HOLIDAYS:
            _mm = _tg[3] if _d in rec.EARLY_CLOSES else _tg[2]
            _t = _dt.datetime(_d.year, _d.month, _d.day, _mm // 60, _mm % 60, tzinfo=_NYk)
            if _t > now:
                return _t.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        _d += _dt.timedelta(days=1)
_cases = [("2026-10-30T18:00:00Z", "record"),    # a Friday in summer time, before the start
          ("2026-10-30T19:00:00Z", "record"),    # after it: Monday, across the clock change
          ("2026-11-03T17:00:00Z", "record"),    # winter time, before the start
          ("2026-11-03T19:30:00Z", "record"),    # at the start itself: the next day's
          ("2026-11-04T04:30:00Z", "record"),    # 23:30 New York, already the 4th in UTC
          ("2026-11-07T12:00:00Z", "surface"),   # a Saturday
          ("2026-11-25T20:00:00Z", "record"),    # Thanksgiving skipped, then the early close's 11:30
          ("2026-11-27T16:35:00Z", "surface"),   # on the early close, between its two starts
          ("2026-12-24T17:00:00Z", "record"),    # after the early start; Christmas and a weekend skipped
          ("2026-12-31T20:00:00Z", "surface"),   # New Year's Day skipped
          ("2027-03-12T20:00:00Z", "record")]    # the spring clock change
_want = [_next_start(p, _dt.datetime.fromisoformat(t.replace("Z", "+00:00"))) for t, p in _cases]
_node = _shk.which("node")
# 23 Dec 2026: how the pages load the panels, run in Node against a made-up server: the tail of the strike surface and
# not its 34 MB, no day cut short, and a file that could not be read never called missing.
_tsj = subprocess.run([sys.executable, str(R / "tools/test_site_js.py")], capture_output=True, text=True)
_njp = sum(1 for _ln in _tsj.stdout.splitlines() if _ln.strip().startswith("PASS"))
if "Node was not found" in _tsj.stderr:
    warn(False, "how the site loads its data was NOT tested here (no Node)")
else:
    ok(_tsj.returncode == 0 and "RESULT: 0 failure(s)" in _tsj.stdout and _njp >= 16,
       f"the site's loading code passes its tests ({_njp} cases)" + (f" {_tsj.stderr[-200:]}" if _tsj.stderr else ""))
if _node:
    _pn = subprocess.run([_node, "-e", "const w = {}; new Function('window', require('fs').readFileSync(process.argv[1], "
                          "'utf8'))(w); console.log(JSON.stringify(JSON.parse(process.argv[2]).map(([t, p]) => "
                          "{ const n = w.V.nextTrigger(p, new Date(t)); return n && n.toISOString(); })));",
                          str(R / "tools/volrec.js"), _jsk.dumps(_cases)], capture_output=True, text=True, timeout=60)
    try:
        _got = _jsk.loads(_pn.stdout)
    except ValueError:
        _got = None
    _miss = [(c[0], c[1], g, w_) for c, g, w_ in zip(_cases, _got or [None] * len(_cases), _want) if g != w_]
    ok(_pn.returncode == 0 and _got == _want,
       f"the site's countdown lands on the recorders' next real start in {len(_cases)} cases (both clock changes, "
       f"a weekend, holidays, an early close; run in node)" + (f" - first miss {_miss[0]}" if _miss else ""))
    # 3 Nov 2026, seen on the live site after the push: the rail read "LAST SNAPSHOT 1h 60m ago".
    _ago = [(0, "0m ago"), (59 * 60e3 + 29e3, "59m ago"), (59 * 60e3 + 40e3, "1h 00m ago"),
            (2 * 36e5 - 20e3, "2h 00m ago"), (2 * 36e5 + 5 * 60e3, "2h 05m ago"), (48 * 36e5 - 20e3, "2d ago"),
            (3 * 864e5, "3d ago"), (-5e3, "0m ago")]
    _pa = subprocess.run([_node, "-e", "const w = {}; new Function('window', require('fs').readFileSync(process.argv[1], "
                          "'utf8'))(w); console.log(JSON.stringify(JSON.parse(process.argv[2]).map(w.V.since)));",
                          str(R / "tools/volrec.js"), _jsk.dumps([a for a, _ in _ago])],
                         capture_output=True, text=True, timeout=60)
    try:
        _agot = _jsk.loads(_pa.stdout)
    except ValueError:
        _agot = None
    ok(_pa.returncode == 0 and _agot == [b for _, b in _ago],
       f"the site's 'ago' never reads 60m: 59 m 40 s is 1h 00m, 1 h 59 m 40 s is 2h 00m ({len(_ago)} cases, run in "
       f"node)" + (f" - got {_agot}" if _agot != [b for _, b in _ago] else ""))
else:
    warn(False, "node is not installed here, so the site's countdown and 'ago' were not run (their constants were "
                "still checked)")
ok("15:40 UTC" not in (R / "tools/monitor.html").read_text()
   and "15:30 UTC" not in (R / "tools/monitor.html").read_text(),
   "monitor.html does not hard-code a cron time beside the constant")

print("\n=== L. BLOOMBERG COMPARISON (licensed data must never enter the repo) ===")
bc = (R / "tools/bloomberg_compare.py").read_text()
ok("Refusing to read exports from inside the repository" in bc,
   "refuses to read exports from inside the repo")
ok("Refusing to write the summary inside the repository" in bc,
   "refuses to write its summary inside the repo")
ok("MAX_QUOTE_GAP_MIN" in bc and "MIN_MATCHED" in bc and "MAX_MID_VS_SPREAD" in bc,
   "gates on snapshot gap, matched count and price agreement")
# OMON has exported two column orders. The 18 Sep 2026 export put Ticker before
# Strike and every parser silently read zero quotes from it. Both must parse alike.
_bcs = _iu.spec_from_file_location("bcmp", R / "tools/bloomberg_compare.py")
_bcm = _iu.module_from_spec(_bcs); _bcs.loader.exec_module(_bcm)
_old = ["116", "USO 10/16/26 C116", "7.40", "7.95", "7.65", "0", "5",
        "116", "USO 10/16/26 P116", "0.41", "0.72", "0.55", "48.25", "12"]
_new = ["USO 10/16/26 C116", "116", "7.40", "7.95", "7.65", "0", "5",
        "USO 10/16/26 P116", "116", "0.41", "0.72", "0.55", "48.25", "12"]
_hdr = ["Ticker", "Strike", "Bid", "Ask", "Last", "IVM", "Volm"] * 2
_blk = ["16-Oct-26 (28d); CSize 100; IBrw 1.11; R 2.22; IFwd 123.45", "", "", "", "", "", ""]
ok(_bcm.strike_cells(_old) == _bcm.strike_cells(_new) and len(_bcm.strike_cells(_new)) == 2
   and not _bcm.strike_cells(_hdr) and not _bcm.strike_cells(_blk),
   "OMON exports parse identically whether Strike or Ticker comes first, and headers parse to nothing")
# 17 Oct 2026 (the independent re-check found it): Bloomberg OMITS an empty cell from the sheet XML - a blank
# call IVM (column F) or put IVM (column M) - and reading cells in order dropped that row's put and read the
# call's IVM from Volm. A synthetic sheet in the exports' own form (no licensed data): one full row, one row
# without F, one without M. Every put must survive, and F's absence must read as a blank IVM, not as volume.
import zipfile as _zf, tempfile as _tf  # noqa: E401,E402
_sst = ["USO 10/16/26 C116", "USO 10/16/26 P116"]          # tickers as shared strings, as the exports store them
def _xrow(n, cells):
    return f'<row r="{n}" spans="1:14">' + "".join(
        f'<c r="{c}{n}" t="s"><v>{_sst.index(v)}</v></c>' if v in _sst else f'<c r="{c}{n}"><v>{v}</v></c>'
        for c, v in cells) + "</row>"
_cols = "ABCDEFGHIJKLMN"
_full = list(zip(_cols, _new))
_NSX = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
_xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet {_NSX}><sheetData>'
        + _xrow(1, _full) + _xrow(2, [x for x in _full if x[0] != "F"]) + _xrow(3, [x for x in _full if x[0] != "M"])
        + _xrow(4, [x for x in _full if x[0] != "N"]) + _xrow(5, [x for x in _full if x[0] not in "MN"])
        + "</sheetData></worksheet>")
_sxml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><sst {_NSX} count="2" uniqueCount="2">'
         + "".join(f"<si><t>{t}</t></si>" for t in _sst) + "</sst>")
with _tf.TemporaryDirectory() as _bd:
    _bp = Path(_bd) / "synthetic.xlsx"
    with _zf.ZipFile(_bp, "w") as _z:
        _z.writestr("xl/worksheets/sheet1.xml", _xml)
        _z.writestr("xl/sharedStrings.xml", _sxml)
    _brows = _bcm.read_sheet(_bp)
    _bcells = [_bcm.strike_cells(_r) for _r in _brows]
ok([len(_c) for _c in _bcells[:3]] == [2, 2, 2] and _bcells[1][0][5] is None and _bcells[1][1][2] == 0.41
   and _bcells[2][1][3] == 0.72 and _bcells[0] == _bcm.strike_cells(_new),
   "a Bloomberg row with an omitted IVM cell keeps its put, and a missing call IVM reads blank, not as volume")
# 12 Nov 2026 (Astra's follow-up review): the 17 Oct fix filled a row only as far as its last STORED cell, so a row
# whose LAST cell the file left out (the put's volume, column N; or N and the put's IVM, M) came back 13 or 12
# cells long and strike_cells, which needs 14, dropped the put - the 17 Oct bug again, at the row's end. No export
# on disk has such a row (all 1,917 strike rows carry 14 cells), so no figure moves; rows 4 and 5 are that case.
ok([len(_c) for _c in _bcells[3:]] == [2, 2]
   and _bcells[3][1][2:6] == (0.41, 0.72, 0.55, 48.25) and _bcells[3][1][6] is None
   and _bcells[4][1][2:5] == (0.41, 0.72, 0.55) and _bcells[4][1][5] is None and _bcells[4][1][6] is None
   and _bcells[3][0] == _bcells[0][0] and _bcells[4][0] == _bcells[0][0],
   "a Bloomberg row whose LAST cells the file left out keeps its put, with the absent volume or IVM read as blank")
for _tool in ("model_gap", "iv_convention"):
    _src = (R / f"tools/{_tool}.py").read_text()
    ok("strike_cells" in _src and 're.match(r"^\\d+(\\.\\d+)?$", first)' not in _src,
       f"tools/{_tool}.py uses the shared layout-aware parser, not its own first-cell test")
# Skip vendored trees. The analysis venv holds thousands of third-party files and
# any one of them could ship a test spreadsheet, which would fail this check for a
# reason that has nothing to do with Bloomberg data.
_VENDORED = (".venv", "venv", "node_modules", "__pycache__", ".git")
# Attribution, as a checked invariant. Confirmed 17 Sep 2026 by the librarian who
# administers the subscription: derived Bloomberg figures may be published with
# "Source: Bloomberg Finance L.P.", raw data may not enter an open repository.
# Any Markdown section that states a measured Bloomberg-derived number must carry
# that line, so a future edit cannot publish one uncited.
_BBG = re.compile(r"\bIVM\b|OMON|Bloomberg'?s? (?:own |printed )?(?:IVM|forward|mid|quote|"
                  r"prices?|bid|ask|export)|divisor|bloomberg_compare|model_gap|iv_convention", re.I)
_FIG = re.compile(r"[+-]\d+\.\d{2}\b|\bt\s*=\s*[+-]?\d|\b\d{3}\.\d\b|R\^2|R-squared")
_uncited = []
for _doc in ["HANDOFF.md", "BLOOMBERG-MONDAY.md", "README.md"] + \
            [q.relative_to(R).as_posix() for q in (R / "hypotheses").glob("*.md")]:
    _t = (R / _doc).read_text() if (R / _doc).exists() else ""
    _head = "(preamble)"
    for _chunk in re.split(r"(?m)^(#{2,4} .*)$", _t):
        if re.match(r"#{2,4} ", _chunk):
            _head = _chunk.strip()
            continue
        if _BBG.search(_chunk) and _FIG.search(_chunk) and \
                "Source: Bloomberg Finance L.P." not in _chunk:
            _uncited.append(f"{_doc} :: {_head[:50]}")
ok(not _uncited, "every section publishing a Bloomberg-derived figure carries the attribution"
   + (f" -- MISSING in {'; '.join(_uncited[:3])}" if _uncited else ""))
for _tool in ("bloomberg_compare", "model_gap", "iv_convention"):
    _src = (R / f"tools/{_tool}.py").read_text()
    ok("ATTRIBUTION" in _src,
       f"tools/{_tool}.py prints the shared attribution line on every run")

_sheets = [q for pat in ("**/*.xlsx", "**/*.xls", "**/*.xlsm")
           for q in R.glob(pat)
           if not any(part in _VENDORED for part in q.relative_to(R).parts)]
ok(not _sheets, "no spreadsheet is sitting in the repo"
   + (f" (found {', '.join(q.relative_to(R).as_posix() for q in _sheets[:4])})"
      if _sheets else ""))
# Defence in depth. On 16 Sep 2026 the whole export folder was moved into the
# repo root; this check caught it, but only because someone ran the test. A
# .gitignore entry catches it without anyone running anything, so the entry
# itself is now a checked invariant rather than a good intention.
_gi = (R / ".gitignore").read_text()
_gi_live = {_l.strip() for _l in _gi.splitlines()}   # live rules only: a commented-out line must not pass
ok("*.xlsx" in _gi_live, ".gitignore blocks spreadsheets even if one lands here")
ok("volrec-bloomberg/" in _gi_live,
   ".gitignore blocks the export folder by name as well as by extension")
# 23 Sep 2026: an interlibrary-loan paper (private study only, Title 17) landed in
# the repo root, uncommitted. Papers live in ~/Documents/volrec-papers.
ok("*.pdf" in _gi_live and not [f for f in subprocess.run(["git", "ls-files"], cwd=R, capture_output=True,
                                                     text=True).stdout.split() if f.lower().endswith(".pdf")],
   ".gitignore blocks PDFs and none is tracked (licensed papers stay outside the repo)")

# 10 Oct 2026, the terms audit. LSEG exports stay in ~/Documents/volrec-lseg (library terms:
# summary statistics only), and FRED's API terms require their notice on the product.
ok("volrec-lseg/" in _gi_live,
   ".gitignore blocks the LSEG export folder by name")
_LSEG_FIELDS = ("TRDPRC_1", "OPEN_PRC", "HIGH_1", "LOW_1", "HST_CLOSE")
_lseg_like = []
for _f in subprocess.run(["git", "ls-files", "*.csv"], cwd=R, capture_output=True, text=True).stdout.split():
    try:
        _head = (R / _f).open(encoding="utf-8", errors="ignore").readline()
    except OSError:
        continue
    if any(fld in _head for fld in _LSEG_FIELDS):
        _lseg_like.append(_f)
ok(not _lseg_like, "no tracked CSV carries LSEG's field names (raw LSEG data stays outside the repo)"
   + (f" (found {', '.join(_lseg_like[:4])})" if _lseg_like else ""))
_FRED_NOTICE = "This product uses the FRED® API but is not endorsed or certified by the Federal"
# Link previews (5 Nov 2026): each public page names its own title, description, address and a 1200x630 PNG in
# the repository (og/, drawn by tools/og_cards.py from fixed text - never a result), so a shared link shows a
# card, not a bare address or a broken image.
_OG_SITE = "https://gabrielmitton-cloud.github.io/volrec/"


def _png_dims(b):
    """(width, height) of a complete, well-formed, non-interlaced PNG - the signature, every chunk whole with
    its CRC, IHDR first (13 bytes, a legal colour type and depth), IEND last and nothing after it, and the
    image data inflating to exactly one filter byte (0-4) and one row of pixels per line - else None (Astra,
    5 Nov: the first 24 bytes alone passed a truncated file; then an image with no pixels passed)."""
    import zlib as _z
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    i, kinds, idat = 8, [], b""
    while i + 12 <= len(b):
        n = int.from_bytes(b[i:i + 4], "big")
        kind, data = b[i + 4:i + 8], b[i + 8:i + 8 + n]
        if len(data) != n or i + 12 + n > len(b) or _z.crc32(kind + data) != int.from_bytes(b[i + 8 + n:i + 12 + n], "big"):
            return None
        kinds.append(kind)
        idat += data if kind == b"IDAT" else b""
        i += 12 + n
    if i != len(b) or not kinds or kinds[0] != b"IHDR" or kinds[-1] != b"IEND" or not idat:
        return None
    try:
        raw = _z.decompress(idat)
    except _z.error:
        return None
    w, h, (depth, colour, comp, filt, lace) = int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big"), b[24:29]
    chans = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(colour)
    legal = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}.get(colour, ())
    if int.from_bytes(b[8:12], "big") != 13 or depth not in legal or (comp, filt, lace) != (0, 0, 0) or not (w and h) \
            or (colour == 3 and b"PLTE" not in kinds):
        return None
    line = 1 + (w * chans * depth + 7) // 8
    if len(raw) != h * line or any(raw[i] > 4 for i in range(0, len(raw), line)):
        return None
    return w, h


_ogbad = []
for _pg, _u, _img in (("index.html", "", "og/home.png"), ("tools/monitor.html", "tools/monitor.html", "og/monitor.png"),
                      ("tools/lab.html", "tools/lab.html", "og/lab.png")):
    _t = (R / _pg).read_text()
    _m = lambda a, k: (re.search(rf'<meta {a}="{re.escape(k)}" content="([^"]*)">', _t) or [None, None])[1]
    _tt = re.search(r"<title>([^<]*)</title>", _t)
    for _k, _v in (("og:title", _tt and _tt.group(1)), ("og:description", _m("name", "description")),
                   ("og:url", _OG_SITE + _u), ("og:image", _OG_SITE + _img), ("og:type", "website")):
        if not _v or _m("property", _k) != _v:
            _ogbad.append(f"{_pg} {_k}")
    if _m("name", "twitter:card") != "summary_large_image":
        _ogbad.append(f"{_pg} twitter:card")
    if _png_dims((R / _img).read_bytes() if (R / _img).is_file() else b"") != (1200, 630):
        _ogbad.append(f"{_img} is not a whole 1200x630 PNG")
ok(not _ogbad, "each page's link preview names its own title, description, address and a 1200x630 image in the "
   "repository" + (f" (wrong: {', '.join(_ogbad)})" if _ogbad else ""))
_ogh = (R / "og/home.png").read_bytes() if (R / "og/home.png").is_file() else b""


def _png_of(raw, w=1200, h=630):
    """A whole RGB PNG around `raw` (the inflated image data), every CRC right - for the refusals below."""
    import zlib as _z
    ck = lambda k, d: len(d).to_bytes(4, "big") + k + d + _z.crc32(k + d).to_bytes(4, "big")
    return (b"\x89PNG\r\n\x1a\n" + ck(b"IHDR", w.to_bytes(4, "big") + h.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0]))
            + ck(b"IDAT", _z.compress(raw)) + ck(b"IEND", b""))


ok(_png_dims(_ogh) == (1200, 630) and _png_dims(_ogh[:24]) is None and _png_dims(_ogh[:-1]) is None
   and _png_dims(_ogh[:-12] + _ogh[-12:-1] + b"\x00") is None and _png_dims(_png_of(bytes(630 * 3601))) == (1200, 630)
   and _png_dims(_png_of(b"")) is None and _png_dims(_png_of(bytes(629 * 3601))) is None
   and _png_dims(_png_of(b"\x05" + bytes(630 * 3601 - 1))) is None,
   "the preview check refuses a truncated or damaged image (its first 24 bytes, one byte short, a bad CRC; and, "
   "every CRC right, an image with no pixels, one row short, a bad filter byte)")
ok(_FRED_NOTICE in (R / "README.md").read_text() and _FRED_NOTICE in (R / "index.html").read_text(),
   "README and the site carry the notice FRED's API terms require")

# 10 Oct 2026: a fresh clone reproduces the registered numbers only through this seed.
import importlib.util as _ilu
_sp = _ilu.spec_from_file_location("seed_frozen_rate", R / "tools/seed_frozen_rate.py")
_sfr = _ilu.module_from_spec(_sp); _sp.loader.exec_module(_sfr)
_fc = R / "data/fred_cache.json"
import json as _json
_fc_rate = (_json.loads(_fc.read_text()).get("DGS1MO||") or {}) if _fc.exists() else {}
# 3 Nov 2026 (Astra's review): a cache that exists must carry the rate. One holding other series only passed here,
# while every reading on it fell back to r = 0. No cache at all still passes: a fresh clone (GitHub) gets the seed.
ok(_sfr.FROZEN == {"DGS1MO||": {"2026-09-10": 3.91}}
   and (not _fc.exists() or (bool(_fc_rate) and max(_fc_rate) == "2026-09-10" and _fc_rate[max(_fc_rate)] == 3.91)),
   "the fresh-clone seed carries the registered rate (DGS1MO 3.91% on 2026-09-10), and so does the cache")
# daily.py runs the seed in every clone and trusts its exit code, so the seed itself is run here, in a scratch
# folder: it writes the rate where there is no cache, and leaves a cache untouched - exit 0 when that cache carries
# the registered rate, 1 when it does not.
import contextlib as _ctxs, io as _ios, shutil as _shs
_sds = _ilu.spec_from_file_location("_seed_check", R / "tools/seed_frozen_rate.py")
_sdm = _ilu.module_from_spec(_sds); _sds.loader.exec_module(_sdm)
_sdd = Path(tempfile.mkdtemp(prefix="volrec-seed-"))
_sdm.CACHE = _sdd / "fred_cache.json"
def _seed_exit():
    try:
        with _ctxs.redirect_stdout(_ios.StringIO()):
            _sdm.main()
        return 0
    except SystemExit as _sde:
        return _sde.code if isinstance(_sde.code, int) else 1
_sd1 = _seed_exit(); _sw1 = _sdm.CACHE.read_text() if _sdm.CACHE.exists() else "null"
_sd2 = _seed_exit(); _sw2 = _sdm.CACHE.read_text()
_sdo = '{"OTHER||": {"2026-09-10": 1.0}}'
_sdm.CACHE.write_text(_sdo)
_sd3 = _seed_exit(); _sw3 = _sdm.CACHE.read_text()
_shs.rmtree(_sdd, ignore_errors=True)
ok((_sd1, _sd2, _sd3) == (0, 0, 1) and _json.loads(_sw1) == _sdm.FROZEN and _sw2 == _sw1 and _sw3 == _sdo,
   f"the seed writes the rate where there is no cache and leaves a cache untouched: exit 0 when it carries the "
   f"registered rate, 1 when not ({_sd1}, {_sd2}, {_sd3})")
# 3 Nov 2026 (see the top of this file): the placeholder itself never goes to FRED - tools/fred.py refuses a
# miss. That nothing this run started fetched or wrote the cache is judged last, in section U.
_frs = _ilu.spec_from_file_location("_fred_check", R / "tools/fred.py")
_frm = _ilu.module_from_spec(_frs); _frs.loader.exec_module(_frm)
class _NoNet(BaseException):             # not an Exception, so fred's own retry loop cannot swallow it
    pass
def _no_net(*_a, **_k):
    raise _NoNet()
_frd = Path(tempfile.mkdtemp(prefix="volrec-fred-"))
_frm.CACHE, _frm.urlopen = _frd / "fred_cache.json", _no_net
_frk = os.environ.get("FRED_KEY")
os.environ["FRED_KEY"] = "use-cache"
try:
    _frm.series("DGS1MO")
    _frr = "returned a series"
except LookupError:
    _frr = "refused"
except _NoNet:
    _frr = "went to FRED"
except Exception as _fre:
    _frr = type(_fre).__name__
finally:
    if _frk is None:
        os.environ.pop("FRED_KEY", None)
    else:
        os.environ["FRED_KEY"] = _frk
ok(_frr == "refused" and not _frm.CACHE.exists(),
   f"FRED_KEY=use-cache reads the cache only: a miss is refused, with no request and no cache written ({_frr})")
import shutil as _shf
_shf.rmtree(_frd, ignore_errors=True)

print("\n=== M. REGISTERED CONSTANTS, ZERO-BID SEMANTICS, OPERATIONS TOOLS ===")
# A pre-registered bar that can be edited without anything noticing is not a bar.
ok(_mfm.PREDICTED_LIFT == {"USO": (1.4, 3.2)} and _mfm.NULL_LIFT_MAX == 0.3
   and _mfm.NULL_CONTROLS == ("GLD", "AAPL") and _mfm.FIRST_READING_DAYS == 3,
   "H3's wide-prediction bar, controls and first-reading rule are as registered 17-18 Sep")
ok((_mfm.H5E_SYMBOL, _mfm.H5E_START, _mfm.H5E_MAX_ABS_GAP, _mfm.H5E_MIN_DAYS)
   == ("USO", "2026-09-23", 0.5, 10), "H5e's symbol, start, bar and minimum are as registered 23 Sep")
# The zero-bid walk, against a chain whose right answer is known by construction:
# K0 = 100, OTM puts walking down carry bids ok, 0, ok, 0, 0, ok; every call is quoted.
# As registered all 6 puts count; Cboe keeps 95 and 85 and stops at the 80/75 pair;
# skip drops only the three zeros. Strikes used: 13, 9 and 10.
_zb_put = {95: 1, 90: 0, 85: 1, 80: 0, 75: 0, 70: 1}
_zrows = []
for _k in range(70, 135, 5):
    for _t in ("C", "P"):
        _px = max(0.05, (_k - 100 if _t == "P" else 100 - _k)) + 1.0
        _bid = 0.0 if (_t == "P" and _zb_put.get(_k) == 0) else _px * 0.9
        _zrows.append({"dte": "30", "strike": str(_k), "type": _t,
                       "mid": str(_px if _bid else _px / 2), "bid": str(_bid)})
# Parity must put the forward at 100: equal call and put mids there.
_n = {m: _mfm.variance_one_expiry(_zrows, 0.0, m)[2] for m in (False, True, "skip")}
ok(_n == {False: 13, True: 9, "skip": 10},
   f"zero-bid walk: as registered / Cboe / skip use 13 / 9 / 10 strikes (got "
   f"{_n[False]} / {_n[True]} / {_n['skip']})")
# bloomberg_prep must reproduce the two sessions that were worked out by hand.
_bps = _iu.spec_from_file_location("bprep", R / "tools/bloomberg_prep.py")
_bpm = _iu.module_from_spec(_bps); _bps.loader.exec_module(_bpm)
ok(_bpm.DTE_WINDOW == _sm.DTE_WINDOW and _bpm.WIDE_CAP == _sm.WIDE_CAP,
   "bloomberg_prep's DTE window and wide cap are surface.py's")
def _prep_pair(d):
    _l = _bpm.listed_expiries(d)
    _p = _mfm.pick_pair([(e - d).days for e in _l])
    return [_bpm.bbg_label(e) for e in _l if (e - d).days in _p]
ok(_prep_pair(date(2026, 9, 18)) == ["16-Oct-26", "23-Oct-26"]
   and _prep_pair(date(2026, 9, 22)) == ["16-Oct-26", "23-Oct-26"]
   and _prep_pair(date(2026, 9, 23)) == ["23-Oct-26", "30-Oct-26"],
   "bloomberg_prep names the recorder's expiries for 18, 22 and 23 Sep")
_daily = (R / "tools/daily.py").read_text()
ok(all(s in _daily for s in ("panel_health.py", "pressure_test.py", '"--wide"', "Traceback")),
   "daily.py runs panel health, the pressure test and the H3/H5e reading, and reports crashes")
# 3 Nov 2026: GitHub's runner has no FRED cache, so its nightly H3/H5e lines - the phone's green line among them -
# read r = 0 unless the frozen seed comes first. The seed runs in every clone (it writes only where there is no
# cache, and checks one that exists), before the reading, and a failure is a LOOK AT (Astra's review).
_seed_at = _daily.find('code, out = run([PY, "tools/seed_frozen_rate.py"])')
ok(0 <= _seed_at < _daily.find('bad.append("frozen rate")') < _daily.find('run([PY, "modelfree.py", "--wide"]'),
   "daily.py seeds the frozen rate where there is no cache and checks it where there is, before the H3/H5e "
   "reading; a failure is a LOOK AT")
# 3 Nov 2026 (Astra's follow-up review): the check above reads text, so `if False:` in place of the seed's test
# would still pass it. This one runs daily.main() with every step stubbed: the seed alone fails (an exit code, then
# a crash) and the day must read LOOK AT: frozen rate; with the seed sound, ALL CLEAR.
_dds = _ilu.spec_from_file_location("_daily_check", R / "tools/daily.py")
_ddm = _ilu.module_from_spec(_dds); _dds.loader.exec_module(_ddm)
def _daily_day(seed):
    calls = []
    def _fake_run(args, env_extra=None):
        step = Path(args[1]).name
        calls.append((step, env_extra))
        return {"panel_health.py": (0, "HEALTHY\n"), "pressure_test.py": (0, "RESULT: 0 fail, 0 warn\n"),
                "seed_frozen_rate.py": seed,           # a reading has a block since 18 Nov (an empty one is a LOOK AT)
                "modelfree.py": (0, "risk-free (DGS1MO): 3.910%\n\n   sym    days  mean as reg  mean zero-bid   reading\n"
                                    "   USO       5        +2.00          +1.50   registered bracket 1.4 to 3.2: INSIDE\n")}[step]
    _argv, _run = sys.argv, _ddm.run
    sys.argv, _ddm.run = ["daily.py", "--no-pull"], _fake_run
    try:
        with _ctxs.redirect_stdout(_ios.StringIO()) as _ddo:
            code = _ddm.main()
    finally:
        sys.argv, _ddm.run = _argv, _run
    return code, _ddo.getvalue(), calls
_dd_ok = _daily_day((0, "fred_cache.json already exists (DGS1MO last 2026-09-10 = 3.91%); left untouched.\n"))
_dd_exit = _daily_day((1, "fred_cache.json already exists (DGS1MO last None - NOT the registered value); left untouched.\n"))
_dd_crash = _daily_day((0, "Traceback (most recent call last):\n  ...\njson.decoder.JSONDecodeError: Expecting value\n"))
ok([s for s, _ in _dd_ok[2]] == ["panel_health.py", "pressure_test.py", "seed_frozen_rate.py", "modelfree.py"]
   and dict(_dd_ok[2])["modelfree.py"] == {"FRED_KEY": "use-cache"}
   and _dd_ok[0] == 0 and "ALL CLEAR" in _dd_ok[1]
   and all(r[0] == 1 and "LOOK AT: frozen rate" in r[1] for r in (_dd_exit, _dd_crash)),
   "daily.py, every step stubbed: a seed that fails (exit 1) or crashes makes the day LOOK AT: frozen rate, a sound "
   f"one reads ALL CLEAR, and the seed runs after the pressure test, before the reading (exits {_dd_ok[0]}, "
   f"{_dd_exit[0]}, {_dd_crash[0]})")
# 18 Nov 2026: health.yml publishes this report - its log and its job summary - on a PUBLIC repository, and H5e's
# block there printed one row per day with that day's Cboe OVX close (every health run from 23 Sep to 18 Nov: 946
# rows in 43 logs, 42 on 18 Nov). Cboe approved aggregates only (4 Nov 2026), and a public log is publication. On
# GitHub's runner (GITHUB_ACTIONS=true) the report keeps the block's aggregate lines and counts the rows it holds
# back; a local run prints the full table, unchanged. Synthetic numbers in modelfree's own layout (none is a Cboe
# close), every step stubbed; the variable is set and cleared here, so the check reads the same on the runner.
# 18 Nov 2026 (later): Astra 2's review of that fix found three ways a value could still reach the public log. A
# failing modelfree, or a crashing pressure test, printed its last lines verbatim (a row printed before the crash
# went with them); the block was filtered by what to drop, so an undated line with a value went through (a
# continuation, a warning appended from stderr, a dated line that starts like a heading); and H5e's tally changes
# every night, so two nights' logs give that night's gap - with the public free reading, the close to within
# rounding (CLAUDE.md, mistake 10). Now the block keeps only the lines it knows (H3's lift table compares two
# free-feed readings, no index; H5e's two headings), the tally stays on the Mac, and the other steps' lines are
# shown on the runner with every decimal number masked, their words and dates kept.
# 18 Nov 2026 (later still), Astra 2's follow-up review: a known line with a value appended passed (H3's row pattern
# took any text after its two means, the registration sentence anything after its date), the patterns applied
# outside their own block, and masking only decimals left a whole number, a leading dot or an exponent; the RESULT
# line and the risk-free line printed whole, and a notification's dry run printed the tally. Now each block's lines
# must be exactly what modelfree writes, inside that block; every digit of the other steps' lines is masked; the
# RESULT and rate lines print only in their exact form; and an empty reading is a LOOK AT, never ALL CLEAR.
_pub_odd = ["   62.34   57.35   +1.27",                                     # an undated continuation of a row
            "-- note 2026-09-24 63.45 (a dated line that starts like a heading)",
            "warning: the OVX close 61.23 looked stale",                    # stderr, which run() appends to stdout
            "   USO      2       +73.45         +74.56"]                    # H3's row shape, outside H3's table
_pub_h3_odd = ["   GLD     13        +0.07          +0.07   null control, must stay under 0.3: ok 61.11",
               "   Pre-registered in H3 on 18 Sep: USO's reading is the as-registered mean over 62.22"]
def _h5e_row(d, cb, reg, wide, counted):
    return f"   {d:<12}{cb:>7.2f}{reg:>12.2f}{reg - cb:>+8.2f}{wide:>11.2f}{wide - cb:>+8.2f}  {counted}"
_pub_rows = [_h5e_row("2026-09-22", 50.01, 45.03, 49.05, "no - in-sample, before registration"),
             _h5e_row("2026-09-23", 60.02, 55.04, 59.06, "yes"),
             f"   {'2026-09-28':<12} dropped - recorded after the close (23 Sep rule, applied 30 Sep)",
             f"   {'2026-09-29':<12}{'n/a':>7}  (no OVX close yet, or too thin)"]
_pub_mf = "\n".join([
    "--wide: adding 2 contracts beyond the registered +/-30% band. SENSITIVITY ONLY - not H3's registered estimate.",
    "", "risk-free (DGS1MO): 3.910%", "",
    f"{'date':<12}{'sym':<6}{'ours':>8}{'cboe':>8}{'gap':>8}{'legs':>10}{'n':>5}", "-" * 58,
    f"{'2026-09-23':<12}{'USO':<6}{55.04:>8.2f}{60.02:>8.2f}{55.04 - 60.02:>+8.2f}{'28d/35d':>10}{30:>5}",
    "", f"   {'sym':<6}{'days':>5}{'mean as reg':>13}{'mean zero-bid':>15}   reading",
    f"   {'USO':<6}{2:>5}{3.52:>+13.2f}{1.11:>+15.2f}   registered bracket 1.4 to 3.2: OUTSIDE (only 2 day(s); "
    "first reading at 5)", *_pub_h3_odd,
    "", "   Pre-registered in H3 on 18 Sep: USO's reading is the as-registered mean over",
    "   every covered wide day, never a subset. SPY is never widened, so its half of",
    "", "-- H5e: USO, wide strikes, zero bids SKIPPED, against OVX (registered 23 Sep; judged from 2026-09-23)",
    f"   {'date':<12}{'OVX':>7}{'registered':>12}{'gap':>8}{'wide skip':>11}{'gap':>8}  counted",
    *_pub_rows,
    "   mean |gap| 0.96 against 0.5 (OVER); closer than registered on 1 of 1 days (majority) - 1 of 10 days, "
    "not a verdict yet", *_pub_odd]) + "\n"
def _daily_runner(on_github, steps=None, argv=("daily.py", "--no-pull")):
    seed = (0, "fred_cache.json already exists (DGS1MO last 2026-09-10 = 3.91%); left untouched.\n")
    fake = {"panel_health.py": (0, "HEALTHY\n"),
            "pressure_test.py": (0, "RESULT: 0 fail, 1 warn\n  WARN: a synthetic warning that carries 67.89 and 68 "
                                    "and .69\nRESULT: 0 fail, 1 warn 70.12\n"),   # a RESULT-like diagnostic after it
            "seed_frozen_rate.py": seed, "modelfree.py": (0, _pub_mf), **(steps or {})}
    def _fake_run(args, env_extra=None):
        return fake[Path(args[1]).name]
    _argv, _run, _gha = sys.argv, _ddm.run, os.environ.pop("GITHUB_ACTIONS", None)
    _ntf = sys.modules.get("notify")      # a notification's dry run prints its message, as tools/notify.py's does
    sys.modules["notify"] = types.SimpleNamespace(send=lambda text, dry=False: (False, f"dry run, would send: {text}"))
    sys.argv, _ddm.run = list(argv), _fake_run
    if on_github:
        os.environ["GITHUB_ACTIONS"] = "true"
    try:
        with _ctxs.redirect_stdout(_ios.StringIO()) as _o:
            code = _ddm.main()
    finally:
        sys.argv, _ddm.run = _argv, _run
        if _ntf is None:
            sys.modules.pop("notify", None)
        else:
            sys.modules["notify"] = _ntf
        os.environ.pop("GITHUB_ACTIONS", None)
        if _gha is not None:
            os.environ["GITHUB_ACTIONS"] = _gha
    return code, _o.getvalue()
_gh_run, _mac_run = _daily_runner(True), _daily_runner(False)
_per_day = ("50.01", "60.02", "45.03", "55.04", "49.05", "59.06")   # each row's close, and the readings beside it
_odd_vals = ("62.34", "57.35", "1.27", "63.45", "61.23", "73.45", "74.56", "61.11", "62.22",   # unrecognised lines
             "67.89", "68 ", ".69", "70.12")                                # the pressure test's warning, its suffix
ok(_gh_run[0] == 0 and "ALL CLEAR" in _gh_run[1]
   and not any(x in _gh_run[1] for x in _per_day + _odd_vals)
   and not any(re.match(r"\s*20\d\d-\d\d-\d\d", ln) for ln in _gh_run[1].splitlines())
   and "mean |gap|" not in _gh_run[1] and "closer than registered" not in _gh_run[1]
   and "(11 line(s) held back" in _gh_run[1] and "RESULT: 0 fail, 1 warn\n" in _gh_run[1]
   and "WARN: a synthetic warning that carries ##.## and ## and .##" in _gh_run[1]
   and "risk-free (DGS1MO): 3.910%" in _gh_run[1]
   and "registered bracket 1.4 to 3.2: OUTSIDE" in _gh_run[1]
   and "-- H5e: USO, wide strikes, zero bids SKIPPED, against OVX (registered 23 Sep; judged from 2026-09-23)"
   in _gh_run[1],
   "on GitHub's runner the daily report never prints a per-day Cboe close, nor H5e's nightly tally: only lines it "
   "knows to carry none (H3's lift table, H5e's headings), a count of the lines held back, and the other steps' "
   "lines with every digit masked (its log and job summary are public)")
_tb = ["Traceback (most recent call last):", '  File "modelfree.py", line 412, in h5e_report',
       "ValueError: the close 64.56 is not finite", "RuntimeError: OVX 65 at .57 or 6e1"]
_mf_died = _pub_mf.split(_pub_rows[1])[0] + _pub_rows[1] + "\n" + "\n".join(_tb) + "\n"   # two rows, then a crash
_pt_died = (1, "  PASS  a synthetic check\nTraceback (most recent call last):\n"
               '  File "tools/pressure_test.py", line 9, in <module>\nKeyError: \'66.78\'\n')
_died = {"modelfree.py": (1, _mf_died), "pressure_test.py": _pt_died}
_gh_died, _mac_died = _daily_runner(True, _died), _daily_runner(False, _died)
ok(_gh_died[0] == 1 and "LOOK AT: pressure_test crashed, modelfree" in _gh_died[1]
   and not any(x in _gh_died[1] for x in _per_day + ("64.56", "66.78", "65 ", ".57", "6e1"))
   and "ValueError: the close ##.## is not finite" in _gh_died[1] and "KeyError: '##.##'" in _gh_died[1]
   and "RuntimeError: OVX ## at .## or #e#" in _gh_died[1]
   and all(x in _mac_died[1] for x in ("60.02", "64.56", "66.78", "OVX 65 at .57 or 6e1")),
   "on GitHub's runner a failing step's last lines carry no value: a crash in modelfree or in the pressure test "
   "keeps its words, every digit masked (whole numbers, leading dots and exponents too); the Mac shows them whole")
_gh_rate = _daily_runner(True, {"modelfree.py": (0, _pub_mf.replace("risk-free (DGS1MO): 3.910%",
                                                                     "risk-free (DGS1MO): 3.910% (OVX 72.34)"))})
ok(_gh_rate[0] == 0 and "72.34" not in _gh_rate[1] and "risk-free line not recognised" in _gh_rate[1],
   "on GitHub's runner the risk-free line prints only as modelfree writes it, the rate alone; a line with anything "
   "else on it is held back")
_gh_ntf = _daily_runner(True, argv=("daily.py", "--no-pull", "--notify-dry-run"))
_mac_ntf = _daily_runner(False, argv=("daily.py", "--no-pull", "--notify-dry-run"))
ok("dry run, would send" in _gh_ntf[1] and "mean |gap|" not in _gh_ntf[1] and "0.96" not in _gh_ntf[1]
   and "H5e: mean |gap| 0.96 against 0.5" in _mac_ntf[1],
   "on GitHub's runner a notification carries no H5e tally (its dry run prints the message); the Mac's still does")
_gh_empty = _daily_runner(True, {"modelfree.py": (0, "risk-free (DGS1MO): 3.910%\nsomething else entirely\n")})
_mac_empty = _daily_runner(False, {"modelfree.py": (0, "risk-free (DGS1MO): 3.910%\nsomething else entirely\n")})
ok(all(r[0] == 1 and "LOOK AT: modelfree printed no reading" in r[1] for r in (_gh_empty, _mac_empty)),
   "a reading that prints neither H3's table nor H5e's block makes the day LOOK AT, never ALL CLEAR")
ok(_mac_run[0] == 0 and "\n".join(_pub_rows) in _mac_run[1] and "held back" not in _mac_run[1]
   and "mean |gap| 0.96 against 0.5" in _mac_run[1] and "61.23" in _mac_run[1] and "67.89" in _mac_run[1],
   "a local run of the daily report still prints H5e's full per-day table, as before")

print("\n=== N. OPRA REFERENCE (Databento) - money, keys, time, parsing ===")
_ops = _iu.spec_from_file_location("opraref", R / "tools/opra_reference.py")
_opm = _iu.module_from_spec(_ops); _ops.loader.exec_module(_opm)
# Time: the first parser read '...06.416966692Z' as local time, 7 hours off.
_t_ok = all(_opm.parse_ts(_s).strftime("%H:%M:%S") == "18:22:06" for _s in (
    "2026-09-22T18:22:06.416966692Z", "2026-09-22T18:22:06Z", "2026-09-22T11:22:06-0700",
    "2026-09-22 18:22:06", "1790101326000000000"))
ok(_t_ok, "timestamps parse to UTC in every format, and a zone-less one is UTC, never local")
_rows22 = _opm.recorded("2026-09-22", "USO")
ok(_opm.snapshot_minute(_rows22).strftime("%H:%M") == "18:22" if _rows22 else True,
   "the OPRA request is centred on the recorder's real 22 Sep minute (18:22 UTC)")
ok(_opm.compact("USO   261016P00119000") == "USO261016P00119000",
   "OPRA's padded OSI symbols match the recorder's compact ones")
_hdr = ["ts_recv", "ts_event", "rtype", "bid_px_00", "ask_px_00", "bid_sz_00", "symbol"]
ok(_opm.columns(_hdr) == {"symbol": 6, "ts": 0, "bid": 3, "ask": 4},
   "OPRA CSV columns are found by name, not position")
ok(_opm.budget_ok(0.10, 0.50, 0.0)[0] and not _opm.budget_ok(0.60, 0.50, 0.0)[0]
   and not _opm.budget_ok(0.40, 0.50, _opm.LIFETIME_CAP_USD - 0.20)[0] and _opm.budget_ok(0.10, 0.50, _opm.LIFETIME_CAP_USD - 0.20)[0],
   f"the money guard refuses a request over the per-request cap and past the "
   f"${_opm.LIFETIME_CAP_USD:.0f} lifetime cap")
# 3 Dec 2026 (Ergo, confirmed by Vega): a NaN or negative price, or a NaN ledger total, passed every cap (`nan > cap`
# is False). Databento has always returned a number; the guard no longer depends on it.
ok(not _opm.budget_ok(float("nan"), 0.50, 0.0)[0] and not _opm.budget_ok(-0.10, 0.50, 0.0)[0]
   and not _opm.budget_ok(0.10, 0.50, float("nan"))[0] and not _opm.budget_ok(float("inf"), 0.50, 0.0)[0]
   and _opm.budget_ok(0.0, 0.50, 0.0)[0],
   "the money guard refuses a price or a ledger total that is not a finite, non-negative number")
# H7 (8 Oct 2026): the monthly-leg purchases have their own cap Gabriel approved (~$1), and
# they never overwrite or retime the files H5f reads.
ok(_opm.h7_budget_ok(0.03, 1.00)[0] and not _opm.h7_budget_ok(0.03, 1.09)[0] and _opm.H7_BUDGET_USD == 1.10
   and _opm.H7_END == "2026-11-11",
   "H7's monthly-leg OPRA purchases stop at their own $1.10 cap, and only up to 11 Nov")
# H8 (10 Oct 2026): the eight funds' daily purchases have their own cap and stop at the window's end.
ok(_opm.h8_budget_ok(0.20, 14.70)[0] and not _opm.h8_budget_ok(0.20, 14.90)[0] and _opm.H8_BUDGET_USD == 15.00
   and (_opm.H8_FROM, _opm.H8_END) == ("2026-10-09", "2027-01-29") and len(_opm.H8_FUNDS) == 8,
   "H8's OPRA purchases stop at their own $15 cap, and only from 9 Oct 2026 to 29 Jan 2027")
_opsrc = (R / "tools/opra_reference.py").read_text()
ok('stem = f"OPRA_M_{symbol}_{date}" if monthly else f"OPRA_{symbol}_{date}"' in _opsrc
   and "rows = monthly_recorded(date, symbol) if monthly else recorded(date, symbol)" in _opsrc,
   "monthly-leg OPRA files are separate (OPRA_M_*) and timed to the monthly rows; H5f's files are untouched")
ok(_opm.LIFETIME_CAP_USD <= 120 and _opm.DEFAULT_MAX_COST <= 1.0,   # $120 (Gabriel, 14 Oct), inside the $125 credit
   "the caps leave margin inside the free credit")
_fsrc = (R / "tools/opra_reference.py").read_text()
_fetch = _fsrc[_fsrc.index("def fetch("):_fsrc.index("def compare(") if "def compare(" in _fsrc else None]
ok("already on disk" in _fetch and _fetch.index("already on disk") < _fetch.index("metadata.get_cost"),
   "a day already on disk is skipped BEFORE anything is priced or bought (23 Sep: --all re-bought two days)")
# 16 Oct 2026 bug hunt: the ledger the caps read must be trustworthy and the only one.
import tempfile as _tfl
with _tfl.TemporaryDirectory() as _tdir:
    _lp = Path(_tdir) / "spend.csv"
    _opm.record_spend("2026-10-01", "SPY-h8", 0.25, path=_lp)
    _opm.record_spend("2026-10-02", "SPY-h8", 0.25, path=_lp)
    _hdr_ok = _lp.read_text().splitlines()[0] == "utc,date,symbol,usd" and len(_opm.ledger_rows(_lp)) == 2
    _bad = Path(_tdir) / "bad.csv"
    _bad.write_text("2026-10-01T00:00:00+00:00,2026-10-01,SPY-definition,50.500000\n")
    try:
        _opm.ledger_rows(_bad)
        _bad_refused = False
    except SystemExit:
        _bad_refused = True
ok(_hdr_ok and _bad_refused,
   "the ledger writer always writes its header, and a headerless ledger is refused (it made every cap read $0)")
_save_priv = _opm.PRIVATE_LEDGER
with _tfl.TemporaryDirectory() as _tdir:
    _opm.PRIVATE_LEDGER = Path(_tdir) / "spend.csv"
    _opm.PRIVATE_LEDGER.write_text("utc,date,symbol,usd\n")
    _stale = _opm.stale_ledger(env={}) and not _opm.stale_ledger(env={"VOLREC_DATABENTO_DIR": _tdir})
_opm.PRIVATE_LEDGER = _save_priv
_fsrc2 = (R / "tools/opra_reference.py").read_text()
ok(_stale and "if not a.compare and not a.dry_run and stale_ledger():" in _fsrc2,
   "a purchase from the Mac's default folder is refused while the real (private) ledger exists")
_fetch2 = _fsrc2[_fsrc2.index("def fetch("):_fsrc2.index("def definitions(")]
ok(_fetch2.index("record_spend(") < _fetch2.index("write_atomic(") and "LEDGER.open(\"a\"" not in _fsrc2,
   "a purchase is recorded the moment it is charged (before trimming or writing), only through record_spend")
ok(not _opm.inside_repo(_opm.DATA_DIR) and not _opm.inside_repo(_opm.KEY_FILE),
   "OPRA data and the Databento key live outside the repository")
# 3 Dec 2026 (Ergo, confirmed by Vega): definitions() wrote its DEF_ files wherever VOLREC_DATABENTO_DIR pointed,
# with no inside_repo() check (fetch() has one). Run it with every network and file step stubbed and the folder
# inside the repository: it must refuse after pricing (free) and before buying, charging or writing anything.
# 3 Dec 2026 (Astra): a name of this run's own, never one an earlier run or another process may hold.
_def_dir, _def_calls = R / f"x-opra-listings-test-{os.getpid()}-{__import__('time').time_ns()}", []
class _DefResp:
    content = b"x"
    def json(self):
        return 0.01
def _def_call(what, body, key):
    _def_calls.append(what)
    return _DefResp()
_def_save = (_opm.DATA_DIR, _opm.call, _opm.ledger_total, _opm.record_spend, _opm.write_atomic)
_def_refused = False
try:
    _opm.DATA_DIR, _opm.call, _opm.ledger_total = _def_dir, _def_call, (lambda *a, **k: 0.0)
    _opm.record_spend = lambda *a, **k: _def_calls.append("record_spend")
    _opm.write_atomic = lambda *a, **k: _def_calls.append("write_atomic")
    with _ctx3.redirect_stdout(_io3.StringIO()):
        _opm.definitions("2026-11-02", "USO", "k", 1.0, False)
except SystemExit:
    _def_refused = True
finally:
    _opm.DATA_DIR, _opm.call, _opm.ledger_total, _opm.record_spend, _opm.write_atomic = _def_save
_def_made = _def_dir.is_dir()
if _def_made:
    _def_dir.rmdir()                      # empty: the writer was stubbed
ok(_def_refused and _def_calls == ["metadata.get_cost"] and not _def_made,
   "the listing-file purchase refuses a folder inside the repository before buying, charging or writing anything "
   f"(steps run: {', '.join(_def_calls) or 'none'})")
ok(all(x in _gi_live for x in ("volrec-databento/", "*.key")),
   ".gitignore blocks the OPRA folder and key files")
# No API key may ever be committed: scan every tracked file for a Databento key.
_tracked = subprocess.run(["git", "ls-files"], cwd=R, capture_output=True, text=True).stdout.split()
_leak = [f for f in _tracked if (R / f).is_file() and (R / f).stat().st_size < 5_000_000
         and re.search(r"db-[A-Za-z0-9]{20,}", (R / f).read_text(errors="ignore"))]
ok(not _leak, f"no Databento API key in any tracked file ({_leak or 'none'})")
# 30 Sep 2026: one 504 from Databento's gateway failed a whole run. Transient gateway
# errors are retried; anything else still stops the run at once.
class _R:
    def __init__(self, code): self.status_code, self.text = code, "x"
_seq = iter([_R(504), _R(503), _R(200)])
_opm._sleep = lambda s: None
try:                                   # a missing retry exits the run: report it, never crash
    _retried = _opm.call("metadata.get_cost", {}, "k", _fn=lambda *a, **k: next(_seq)).status_code == 200
except (SystemExit, StopIteration):
    _retried = False
ok(_retried, "a Databento gateway timeout (504, 503) is retried, and the request then succeeds")
_seq2 = iter([_R(401)])
try:
    _opm.call("metadata.get_cost", {}, "k", _fn=lambda *a, **k: next(_seq2)); _stopped = False
except SystemExit:
    _stopped = True
_seq3 = iter([_R(504)] * 4)
try:
    _opm.call("metadata.get_cost", {}, "k", _fn=lambda *a, **k: next(_seq3)); _gave_up = False
except SystemExit:
    _gave_up = True
ok(_stopped and _gave_up, "a non-transient error stops the run at once, and four gateway errors give up loudly")
# 6 Nov 2026: Databento's data ran ten hours late, and its price query answered the newest day
# with a 422 ("start after the available end"), not the 403 licence refusal call() knew; the
# nightly run stopped before saving the two days it had just bought. Databento's real replies
# (free price queries, 6 Nov 2026): a window starting, or ending, past its newest data, and an
# unresolvable symbol - a 422 that must still stop the run (the lab's fetcher relies on it).
_AE_START = r'''{"detail":{"case":"data_start_after_available_end","message":"`start` in query ('2026-11-07 03:37:00+00:00') was after the available end of dataset OPRA.PILLAR ('2026-11-05 18:10:00+00:00'). Try requesting with an earlier `start`.","status_code":422,"docs":"https://databento.com/docs/api-reference-historical/basics/datasets","payload":{"dataset":"OPRA.PILLAR","start":"2026-11-07T03:37:00.000000000Z","end":"2026-11-07T03:42:00.000000000Z","available_start":"2013-04-01T00:00:00.000000000Z","available_end":"2026-11-05T18:10:00.000000000Z"}}}'''
_AE_END = r'''{"detail":{"case":"data_end_after_available_end","message":"The dataset OPRA.PILLAR has data available up to '2026-11-05 18:10:00+00:00'. The `end` in the query ('2026-11-05 18:15:00+00:00') is after the available range. Try requesting with an earlier `end`.","status_code":422,"docs":"https://databento.com/docs/api-reference-historical/basics/datasets","payload":{"dataset":"OPRA.PILLAR","start":"2026-11-05T18:05:00.000000000Z","end":"2026-11-05T18:15:00.000000000Z","available_start":"2013-04-01T00:00:00.000000000Z","available_end":"2026-11-05T18:10:00.000000000Z"}}}'''
_AE_SYMBOL = r'''{"detail":{"case":"symbology_invalid_request","message":"None of the symbols could be resolved","status_code":422,"docs":"https://databento.com/docs/api-reference-historical/basics/symbology","payload":null}}'''
# Astra (6 Nov): the reply's case decides, not a word anywhere in it - the same symbology reply,
# its message mentioning the availability case, must still stop the run.
_AE_ECHO = _AE_SYMBOL.replace("could be resolved", "could be resolved (data_start_after_available_end)")
class _RT:
    def __init__(self, code, text="x", data=None): self.status_code, self.text, self._data = code, text, data
    def json(self): return self._data
def _answer(resp):
    try:
        _opm.call("metadata.get_cost", {}, "k", _fn=lambda *a, **k: resp)
        return "returned"
    except _opm.NotYetHistorical as e:
        return f"skipped ({e})"
    except SystemExit:
        return "stopped"
_ae = [_answer(_RT(422, t)) for t in (_AE_START, _AE_END, _AE_SYMBOL, _AE_ECHO)]
ok(_ae == ["skipped (2026-11-05T18:10 UTC)"] * 2 + ["stopped"] * 2,
   "Databento's 'not released yet' 422 (a window starting or ending past its newest data) skips the day like the "
   f"licence refusal, and its other 422s still stop the run, even one whose text names that case ({', '.join(_ae)})")
_save_pp = _flm._post_patiently
_flm._post_patiently = lambda url, **kw: _RT(422, _AE_SYMBOL)
try:
    _flm._call("metadata.get_cost", {}, "k")
    _lab_said = "returned"
except _flm.Unresolvable:
    _lab_said = "unresolvable"
except (SystemExit, Exception) as e:
    _lab_said = f"raised {type(e).__name__}"
finally:
    _flm._post_patiently = _save_pp
ok(_lab_said == "unresolvable",
   f"the lab's fetcher still reads Databento's symbology 422 as an unresolvable symbol, skipped and reported ({_lab_said})")
import contextlib as _ctxn, io as _ion
def _skips(fn, *args, reply=_AE_START, **kw):
    """fetch() or definitions() on the 5 Nov day that failed, every price query answered with a
    real 422: what it printed (or raised), the endpoints it asked, the ledger rows it wrote."""
    asked, spent = [], []
    saved = (_opm.call, _opm.recorded, _opm.monthly_recorded, _opm.record_spend, _opm.DATA_DIR)
    def fake_call(endpoint, data, key, method="post", _fn=None):
        asked.append(endpoint)
        resp = {"metadata.list_schemas": _RT(200, data=[_opm.SCHEMA]),
                "metadata.get_cost": _RT(422, reply)}.get(endpoint, _RT(200, data=0.0))
        return saved[0](endpoint, data, key, method, _fn=lambda *a, **k: resp)
    with _tfl.TemporaryDirectory() as tdir:
        _opm.call, _opm.DATA_DIR = fake_call, Path(tdir)
        _opm.recorded = _opm.monthly_recorded = lambda d, s: [{"quote_time": "2026-11-05T19:40:31Z"}]
        _opm.record_spend = lambda *a, **k: spent.append(a)
        try:
            with _ctxn.redirect_stdout(_ion.StringIO()) as buf:
                fn(*args, **kw)
            said = buf.getvalue().strip().splitlines()[-1].strip()
        except (SystemExit, Exception) as e:            # the run died here
            said = f"raised {type(e).__name__}"
        finally:
            _opm.call, _opm.recorded, _opm.monthly_recorded, _opm.record_spend, _opm.DATA_DIR = saved
    return said, asked, spent
_modes = {m: _skips(_opm.fetch, "2026-11-05", "TSLA", "k", 0.50, False, **kw)
          for m, kw in (("daily", {}), ("H7", {"monthly": True}), ("H8", {"h8": True}))}
ok(all("nothing charged" in s and "metadata.get_cost" in a and "timeseries.get_range" not in a and not sp
       for s, a, sp in _modes.values()),
   "a day Databento has not released yet is skipped at the price query in all three nightly modes, and the run "
   f"carries on: nothing bought, nothing in the ledger ({'; '.join(f'{m}: {v[0]}' for m, v in _modes.items())})")
_ns, _na, _nsp = _skips(_opm.fetch, "2026-11-05", "TSLA", "k", 0.50, False, reply=_AE_SYMBOL)
ok(_ns == "raised SystemExit" and "timeseries.get_range" not in _na and not _nsp,
   f"any other refusal at the price query still stops the run - fetch() does not swallow it ({_ns})")
_ds, _da, _dsp = _skips(_opm.definitions, "2026-11-05", "TSLA", "k", 0.50, False)
ok("nothing charged" in _ds and "metadata.get_cost" in _da and "timeseries.get_range" not in _da and not _dsp,
   f"the definitions lookup skips an unreleased day the same way ({_ds})")
# 3 Dec 2026 (Astra Ultra's review of the day's money-guard commits, each finding confirmed by Vega on the code): more
# ways a purchase could pass its caps on a broken input. The ledger reader trusted any amount, so a blank, negative or
# NaN row moved every total; the per-request cap itself was never checked; a JSON true/false is an int to Python, so a
# `false` price read as a free purchase (and `null` crashed the run); and a data folder inside the repository slipped
# past when the file's own name was a link out of it. Each is run here, not read: pure calls, then fetch() and
# definitions() with every network and file step stubbed.
# 3 Dec 2026 (Astra's follow-up, confirmed by Vega): a row with an empty label counted toward the lifetime cap but
# toward no study's own cap (each reads its tag), and the good ledger's rows were never looked at, so a reader that
# dropped the $0 row still passed. The good ledger must come back whole, the $0 row in it.
with _tfl.TemporaryDirectory() as _tdir:
    _lg_refused, _lg_good = [], None
    for _name, _body in (("good", "x,2026-10-01,SPY-h8,0.250000\nx,2026-10-02,SPY-h8,0.000000\n"),
                         ("blank", "x,2026-10-01,SPY-h8,\n"), ("text", "x,2026-10-01,SPY-h8,abc\n"),
                         ("negative", "x,2026-10-01,SPY-h8,-0.250000\n"), ("nan", "x,2026-10-01,SPY-h8,nan\n"),
                         ("infinite", "x,2026-10-01,SPY-h8,inf\n"), ("no label", "x,2026-10-01, ,0.250000\n"),
                         ("short", "x,2026-10-01,SPY-h8\n"), ("long", "x,2026-10-01,SPY-h8,0.250000,extra\n")):
        _p = Path(_tdir) / f"{_name}.csv"
        _p.write_text("utc,date,symbol,usd\n" + _body)
        try:
            _lg_rows = _opm.ledger_rows(_p)
            if _name == "good":
                _lg_good = [(r["symbol"], r["usd"]) for r in _lg_rows]
        except SystemExit:
            _lg_refused.append(_name)
ok(_lg_refused == ["blank", "text", "negative", "nan", "infinite", "no label", "short", "long"]
   and _lg_good == [("SPY-h8", "0.250000"), ("SPY-h8", "0.000000")],
   "the spending ledger is refused when a row's amount is blank, not a number, not finite or negative, its label is "
   "empty, or a row is short or long; a good ledger is read whole, its zero-cost row kept "
   f"(refused: {', '.join(_lg_refused) or 'none'}; good rows read: {len(_lg_good or [])} of 2)")
_bg = {"a per-request cap of NaN": _opm.budget_ok(0.10, float("nan"), 0.0)[0],
       "a per-request cap of infinity": _opm.budget_ok(0.10, float("inf"), 0.0)[0],
       "a per-request cap of true": _opm.budget_ok(0.10, True, 0.0)[0],
       "a price of false": _opm.budget_ok(False, 0.50, 0.0)[0],
       "a spend so far of false": _opm.budget_ok(0.10, 0.50, False)[0],
       "a lab price of false": _flm.lab_budget_ok(False, 0.0)[0],
       "a lab spend of true": _flm.lab_budget_ok(0.10, True)[0]}
_bg_let = [k for k, v in _bg.items() if v]
ok(not _bg_let and _opm.budget_ok(0.10, 0.50, 0.0)[0] and _flm.lab_budget_ok(0.10, 0.0)[0],
   "the money guards refuse a per-request cap that is not a finite, non-negative number, and a price or spend of "
   f"true or false (let through: {', '.join(_bg_let) or 'none'})")
# 3 Dec 2026 (Astra's follow-up, confirmed by Vega): a price reply that was not a number came back as NaN, which every
# cap refused - silently: the private nightly turns red only on the refusals its log check names, so nothing was bought
# and nobody heard. Such a reply is a fault in the price service, not a price, so it now stops the run, loud like the
# crash `null` used to cause, naming only the reply's type (never provider content). Run through all four purchase
# paths - nightly, listings, the lab's quotes and listings - with a per-request cap of $5, high enough that a `true`
# read as $1 would buy; a plain price is the control and must buy.
class _PriceResp(_RT):
    content = b"x"
def _priced(fn, *args, reply, **kw):
    """fetch() or definitions() with Databento's price answered by a 200 whose JSON is `reply`, every later step stubbed:
    how it ended, the endpoints it asked, and the charges or files it made."""
    asked, made = [], []
    saved = (_opm.call, _opm.recorded, _opm.record_spend, _opm.write_atomic, _opm.ledger_total, _opm.DATA_DIR)
    def fake_call(endpoint, data, key, method="post", _fn=None):
        asked.append(endpoint)
        return {"metadata.list_schemas": _RT(200, data=[_opm.SCHEMA]),
                "metadata.get_cost": _RT(200, data=reply)}.get(endpoint, _PriceResp(200, data=None))
    with _tfl.TemporaryDirectory() as tdir:
        _opm.call, _opm.DATA_DIR, _opm.ledger_total = fake_call, Path(tdir), (lambda: 0.0)
        _opm.recorded = lambda d, s: [{"quote_time": "2026-11-05T19:40:31Z"}]
        _opm.record_spend = lambda *a, **k: made.append("record_spend")
        _opm.write_atomic = lambda *a, **k: made.append("write_atomic")
        try:
            with _ctxn.redirect_stdout(_ion.StringIO()):
                fn(*args, **kw)
            said = "returned"
        except SystemExit as e:
            said = f"stopped: {e}"
        except Exception as e:
            said = f"raised {type(e).__name__}"
        finally:
            _opm.call, _opm.recorded, _opm.record_spend, _opm.write_atomic, _opm.ledger_total, _opm.DATA_DIR = saved
    return said, asked, made
def _lab_priced(buy, reply):
    """A lab/ purchase with the price answered by `reply`, a fresh empty ledger and every later step stubbed."""
    steps = []
    class Resp:
        content = b"x"
        def __init__(self, data): self._data = data
        def json(self): return self._data
    def fake_call(endpoint, data, key, tries=4):
        steps.append(endpoint)
        return Resp(reply if endpoint == "metadata.get_cost" else None)
    saved = (_flm.LEDGER, _flm.LAB_DIR, _flm._call, _flm.ore.record_spend, _flm.ore.write_atomic)
    with _tfl.TemporaryDirectory() as tdir:
        _flm.LEDGER, _flm.LAB_DIR, _flm._call = Path(tdir) / "spend.csv", Path(tdir) / "opra-lab", fake_call
        _flm.LEDGER.write_text("utc,date,symbol,usd\n")
        _flm.ore.record_spend = lambda *a, **k: steps.append("record_spend")
        _flm.ore.write_atomic = lambda *a, **k: steps.append("write_atomic")
        try:
            with _ctxn.redirect_stdout(_ion.StringIO()):
                buy("2016-03-01", "SPY", "k", 5.0, False)
            said = "returned"
        except SystemExit as e:
            said = f"stopped: {e}"
        except Exception as e:
            said = f"raised {type(e).__name__}"
        finally:
            _flm.LEDGER, _flm.LAB_DIR, _flm._call, _flm.ore.record_spend, _flm.ore.write_atomic = saved
    return said, steps
_PR_BAD = (True, False, None, "PROVIDER-ROW-TEXT", [0.01], {}, float("nan"), -0.01, 10 ** 400)
_PR_PRICED = {"fetch": ["metadata.list_schemas", "metadata.get_cost"], "definitions": ["metadata.get_cost"],
              "lab fetch": ["metadata.get_cost"], "lab fetch_listings": ["metadata.get_cost"]}
_PR_BOUGHT = {"fetch": (["metadata.list_schemas", "metadata.get_cost", "timeseries.get_range"],
                        ["record_spend", "write_atomic"]),
              "definitions": (["metadata.get_cost", "timeseries.get_range"], ["record_spend", "write_atomic"]),
              "lab fetch": (["metadata.get_cost", "timeseries.get_range", "record_spend", "write_atomic"], []),
              "lab fetch_listings": (["metadata.get_cost", "timeseries.get_range", "record_spend", "write_atomic"], [])}
def _pr_run(path, reply):
    if path.startswith("lab "):
        said, steps = _lab_priced(getattr(_flm, path[4:]), reply)
        return said, steps, []
    return _priced(getattr(_opm, path), "2026-11-05", "TSLA", "k", 5.0, False, reply=reply)
_pr_bad = []
for _path in _PR_PRICED:
    for _reply in _PR_BAD:
        _s, _a, _m = _pr_run(_path, _reply)
        if not _s.startswith("stopped") or _a != _PR_PRICED[_path] or _m or "PROVIDER-ROW-TEXT" in _s:
            _pr_bad.append(f"{_path} {str(_reply)[:20]}: {_s[:60]}, asked {len(_a)}, made {len(_m)}")
    _s, _a, _m = _pr_run(_path, 0.01)
    if _s != "returned" or (_a, _m) != _PR_BOUGHT[_path]:
        _pr_bad.append(f"{_path} 0.01 (the control): {_s[:60]}, asked {', '.join(_a)}")
ok(not _pr_bad,
   "a price reply that is not a finite, non-negative plain number (true, false, null, text, a list, NaN, a negative, a "
   "number too large for a float) stops every purchase - nightly, listings and lab - right after the price query, "
   "naming only its type; nothing is bought, charged or written, and a plain price buys "
   f"({'; '.join(_pr_bad[:4]) or f'{len(_PR_PRICED) * len(_PR_BAD)} stopped, 4 controls bought'})")
def _linked_out(fn, stem):
    """fetch() or definitions() with ROOT pointed at a scratch folder standing in for the repository, the data folder
    inside it, and the output's name a link to a file outside it (dangling, as before a first purchase)."""
    asked = []
    saved = (_opm.ROOT, _opm.DATA_DIR, _opm.call, _opm.recorded, _opm.ledger_total, _opm.record_spend, _opm.write_atomic)
    def fake_call(endpoint, data, key, method="post", _fn=None):
        asked.append(endpoint)
        return {"metadata.list_schemas": _RT(200, data=[_opm.SCHEMA]),
                "metadata.get_cost": _RT(200, data=0.01)}.get(endpoint, _RT(200, data=None))
    with _tfl.TemporaryDirectory() as repo, _tfl.TemporaryDirectory() as away:
        data = Path(repo).resolve() / "opra"
        data.mkdir()
        (data / f"{stem}.csv").symlink_to(Path(away).resolve() / f"{stem}.csv")
        _opm.ROOT, _opm.DATA_DIR, _opm.call = Path(repo).resolve(), data, fake_call
        _opm.recorded = lambda d, s: [{"quote_time": "2026-11-05T19:40:31Z"}]
        _opm.ledger_total = lambda: 0.0
        _opm.record_spend = lambda *a, **k: asked.append("record_spend")
        _opm.write_atomic = lambda *a, **k: asked.append("write_atomic")
        try:
            with _ctxn.redirect_stdout(_ion.StringIO()):
                fn("2026-11-05", "TSLA", "k", 0.50, False)
            refused = "not refused"
        except SystemExit as e:
            refused = f"refused: {e}"
        except Exception as e:
            refused = f"raised {type(e).__name__}"
        finally:
            (_opm.ROOT, _opm.DATA_DIR, _opm.call, _opm.recorded, _opm.ledger_total, _opm.record_spend,
             _opm.write_atomic) = saved
    return refused, asked
# 3 Dec 2026 (Astra's follow-up, confirmed by Vega): any stop counted as the refusal, and a write before it passed.
# Each must stop for this reason, after exactly these steps.
_lk = {"fetch": _linked_out(_opm.fetch, "OPRA_TSLA_2026-11-05"),
       "definitions": _linked_out(_opm.definitions, "DEF_TSLA_2026-11-05")}
_lk_want = {"fetch": ("refused: Refusing to write OPRA data inside the repository.",
                      ["metadata.list_schemas", "metadata.get_cost"]),
            "definitions": ("refused: Refusing to write OPRA listings inside the repository.", ["metadata.get_cost"])}
ok(_lk == _lk_want,
   "an OPRA purchase refuses a data folder inside the repository even when the file's name is a link out of it - "
   "after the price query, before buying, charging or writing anything, and saying why "
   f"({'; '.join(f'{k}: {v[0][:24]} after {len(v[1])} step(s)' for k, v in _lk.items())})")
# 3 Dec 2026 (Astra's follow-up, confirmed by Vega): the atomic writer wrote to a fixed temporary name (the file's name
# plus .part), so a link planted at that name was written through - into the repository, if it pointed there - before
# the rename. Plant one at that name, pointing at a file in a scratch "repository", and write a file of each kind.
with _tfl.TemporaryDirectory() as _wa_repo, _tfl.TemporaryDirectory() as _wa_data:
    _wa_target, _wa_out = Path(_wa_repo) / "kept.csv", Path(_wa_data) / "OPRA_TSLA_2026-11-05.csv"
    _wa_target.write_bytes(b"keep")
    (Path(_wa_data) / f"{_wa_out.name}.part").symlink_to(_wa_target)
    try:
        _opm.write_atomic(_wa_out, b"new data")
        _opm.write_atomic(Path(_wa_data) / "trimmed.csv", "text data")
        _wa_said = "written"
    except Exception as e:
        _wa_said = f"raised {type(e).__name__}"
    # A write that fails part-way (here, data that is neither text nor bytes) must leave the old file whole and its
    # temporary file removed.
    try:
        _opm.write_atomic(_wa_out, 12345)
        _wa_fail = "written"
    except Exception as e:
        _wa_fail = f"raised {type(e).__name__}"
    _wa_left = sorted(p.name for p in Path(_wa_data).iterdir())
    _wa_ok = (_wa_said == "written" and _wa_target.read_bytes() == b"keep" and not _wa_out.is_symlink()
              and _wa_out.read_bytes() == b"new data" and (Path(_wa_data) / "trimmed.csv").read_text() == "text data"
              and _wa_fail == "raised TypeError"
              and _wa_left == sorted([_wa_out.name, f"{_wa_out.name}.part", "trimmed.csv"]))
ok(_wa_ok,
   "the atomic writer never writes through a link planted at a temporary name: the link's target is untouched, each "
   "file is written whole, a write that fails leaves the old file whole, and no temporary file is left behind "
   f"({_wa_said}; the failing write {_wa_fail}; folder holds: {', '.join(_wa_left)})")
# 3 Dec 2026 (Astra's follow-up, confirmed by Vega): --compare skips the stale-ledger guard because it reads only what
# is on disk, but given with --definitions the listings branch ran and could buy, against any ledger. The two flags
# are refused together, before any key is read or any request made.
_cd_steps = []
_cd_saved = (sys.argv, _opm.api_key, _opm.call, _opm.ledger_total, _opm.record_spend, _opm.write_atomic,
             _opm.check_listed, _opm.DATA_DIR)
with _tfl.TemporaryDirectory() as _cd_dir:
    try:
        sys.argv = ["opra_reference.py", "--date", "2026-11-05", "--symbols", "TSLA", "--compare", "--definitions"]
        _opm.api_key = lambda: (_cd_steps.append("api_key"), "k")[1]
        _opm.call = lambda endpoint, *a, **k: (_cd_steps.append(endpoint), _PriceResp(200, data=0.01))[1]
        _opm.ledger_total = lambda: 0.0
        _opm.record_spend = lambda *a, **k: _cd_steps.append("record_spend")
        _opm.write_atomic = lambda *a, **k: _cd_steps.append("write_atomic")
        _opm.check_listed = lambda *a, **k: _cd_steps.append("check_listed")
        _opm.DATA_DIR = Path(_cd_dir)
        with _ctxn.redirect_stdout(_ion.StringIO()), _ctxn.redirect_stderr(_ion.StringIO()):
            _opm.main()
        _cd_said = "ran"
    except SystemExit as e:
        _cd_said = f"refused (exit {e.code})"
    except Exception as e:
        _cd_said = f"raised {type(e).__name__}"
    finally:
        (sys.argv, _opm.api_key, _opm.call, _opm.ledger_total, _opm.record_spend, _opm.write_atomic,
         _opm.check_listed, _opm.DATA_DIR) = _cd_saved
ok(_cd_said == "refused (exit 2)" and not _cd_steps,
   "a compare-only run never buys: --compare with --definitions is refused before any key is read or request made "
   f"({_cd_said}; steps: {', '.join(_cd_steps) or 'none'})")
# 3 Dec 2026 (Gabriel's yes: "for 3 yes"): a purchase a cap refused ended the run with exit 0, so the private nightly,
# which turns red only on the refusals its log check names, stayed green on H7's and H8's own caps and on the money
# guard's refusal of a cap that is not a number. Every refusal now ends the run with exit 3, after every request the
# caps allow has been made, and names what was refused; a dry run a cap would refuse exits 3 too, as the nightly's log
# check already fails a priced-only run. Each case runs main() on one synthetic day with Databento stubbed.
def _cap_run(argv, price, spent=0.0, h7_spent=0.0, h8_spent=0.0):
    """opra_reference.main() for synthetic days, every outside step stubbed: how it ended, its steps, its output.
    `price` is one price for every request or {fund: price}; each step names its fund (3 Dec 2026, Astra's review)."""
    steps, buf = [], _ion.StringIO()
    saved = (sys.argv, _opm.api_key, _opm.call, _opm.ledger_total, _opm.record_spend, _opm.write_atomic,
             _opm.check_listed, _opm.DATA_DIR, _opm.stale_ledger, _opm.recorded, _opm.monthly_recorded,
             _opm.monthly_days, _opm.monthly_spent, _opm.h8_days, _opm.h8_spent, _opm.h8_trims)
    def fake_call(endpoint, data, key, method="post", _fn=None):
        fund = str((data or {}).get("symbols", "")).split(".")[0]
        steps.append(endpoint if endpoint == "metadata.list_schemas" else f"{endpoint} {fund}")
        return {"metadata.list_schemas": _RT(200, data=[_opm.SCHEMA]),
                "metadata.get_cost": _RT(200, data=price.get(fund) if isinstance(price, dict) else price)
                }.get(endpoint, _PriceResp(200, data=None))
    day = [("2026-11-05", "TSLA")]
    with _tfl.TemporaryDirectory() as tdir:
        try:
            sys.argv = ["opra_reference.py"] + argv
            _opm.api_key, _opm.call, _opm.DATA_DIR = (lambda: "k"), fake_call, Path(tdir)
            _opm.ledger_total, _opm.stale_ledger = (lambda: spent), (lambda *a, **k: False)
            _opm.record_spend = lambda d, s, *a, **k: steps.append(f"record_spend {s}")
            _opm.write_atomic = lambda out, *a, **k: steps.append(f"write_atomic {Path(out).stem}")
            _opm.check_listed = lambda *a, **k: steps.append("check_listed")
            _opm.recorded = _opm.monthly_recorded = lambda d, s: [{"quote_time": "2026-11-05T19:40:31Z"}]
            _opm.monthly_days, _opm.h8_days = (lambda: day), (lambda: day)
            _opm.monthly_spent, _opm.h8_spent = (lambda: h7_spent), (lambda: h8_spent)
            _opm.h8_trims = lambda d, s: False
            with _ctxn.redirect_stdout(buf), _ctxn.redirect_stderr(_ion.StringIO()):
                said = f"exit {_opm.main()}"
        except SystemExit as e:
            said = f"stopped (exit {e.code})"
        except Exception as e:
            said = f"raised {type(e).__name__}"
        finally:
            (sys.argv, _opm.api_key, _opm.call, _opm.ledger_total, _opm.record_spend, _opm.write_atomic,
             _opm.check_listed, _opm.DATA_DIR, _opm.stale_ledger, _opm.recorded, _opm.monthly_recorded,
             _opm.monthly_days, _opm.monthly_spent, _opm.h8_days, _opm.h8_spent, _opm.h8_trims) = saved
    return said, steps, buf.getvalue()
def _cap_summary(out):
    """The lines of the run's closing refusal summary, from its REFUSED line on ([] when there is none)."""
    return out[out.find("REFUSED"):].splitlines() if "REFUSED" in out else []
def _entry_status(ret):
    """The exit status opra_reference's own `if __name__ == "__main__":` block gives the process when main() returns
    `ret` (3 Dec 2026, Astra's review: the check called main() directly, so an entry point that dropped main()'s
    status - the process exiting 0 - passed it)."""
    guards = [n for n in _ast.parse(Path(_opm.__file__).read_text()).body if isinstance(n, _ast.If)
              and _ast.unparse(n.test) in ("__name__ == '__main__'", '__name__ == "__main__"')]
    if len(guards) != 1:
        return f"{len(guards)} entry points"
    class _Sys:
        @staticmethod
        def exit(code=0):
            raise SystemExit(code)
    try:
        exec(compile(_ast.Module(body=guards[0].body, type_ignores=[]), "opra_reference.py", "exec"),
             {"main": lambda: ret, "sys": _Sys, "__name__": "__main__"})
    except SystemExit as e:
        return e.code
    return 0                                    # the block ended without an exit status: the process exits 0
_D, _CAPS = ["--date", "2026-11-05", "--symbols", "TSLA"], ["--max-cost", "0.50"]
_cap_refused = {   # case -> (arguments, price, spend so far, H7's, H8's, the reason the summary must name)
    "per-request": (_D + _CAPS, 0.60, 0.0, 0.0, 0.0, "over the per-request cap"),
    "lifetime": (_D + _CAPS, 0.10, 119.95, 0.0, 0.0, "past the $120 cap"),
    "H7's": (["--monthly", "--symbols", "TSLA"] + _CAPS, 0.10, 0.0, 1.05, 0.0, "past its $1.10 cap"),
    "H8's": (["--h8"] + _CAPS, 0.10, 0.0, 0.0, 14.95, "past its $15.00 cap"),
    "a cap that is not a number": (_D + ["--max-cost", "nan"], 0.10, 0.0, 0.0, 0.0, "is not a finite"),
    "listings": (_D + _CAPS + ["--definitions"], 0.60, 0.0, 0.0, 0.0, "over the per-request cap"),
    "a dry run": (_D + _CAPS + ["--dry-run"], 0.60, 0.0, 0.0, 0.0, "over the per-request cap")}
_BUY = ("timeseries.get_range", "record_spend", "write_atomic")
def _buys(st):
    return [x for x in st if x.startswith(_BUY)]
_cap_bad = []
for _k, (_argv, _price, _sp, _s7, _s8, _why) in _cap_refused.items():
    _s, _st, _out = _cap_run(_argv, _price, _sp, _s7, _s8)
    _tail = _cap_summary(_out)
    if (_s != "exit 3" or _buys(_st) or "metadata.get_cost TSLA" not in _st
            or not any(x.startswith("  TSLA 2026-11-05") and _why in x for x in _tail)):
        _cap_bad.append(f"{_k}: {_s}, bought {_buys(_st)}, summary {'names' if any(_why in x for x in _tail) else 'misses'} "
                        f"the reason")
# One run of three requests - refused, allowed, refused: the allowed one is bought once (a range request, then the
# ledger, then the file), the run goes on past each refusal, and the summary names both refusals by fund and date.
_s, _st, _out = _cap_run(["--date", "2026-11-05", "--symbols", "TSLA", "USO", "SPY"] + _CAPS,
                         {"TSLA": 0.60, "USO": 0.01, "SPY": 0.70})
_tail = _cap_summary(_out)
_named = {f: [x for x in _tail if x.startswith(f"  {f} 2026-11-05: ")] for f in ("TSLA", "USO", "SPY")}
if (_s != "exit 3" or _buys(_st) != ["timeseries.get_range USO", "record_spend USO", "write_atomic OPRA_USO_2026-11-05"]
        or "metadata.get_cost SPY" not in _st or not _tail or "2 request(s)" not in _tail[0]
        or [len(_named[f]) for f in ("TSLA", "USO", "SPY")] != [1, 0, 1]
        or not all("over the per-request cap" in x for f in ("TSLA", "SPY") for x in _named[f])):
    _cap_bad.append(f"a batch (refused, allowed, refused): {_s}, bought {_buys(_st)}, summary {_tail[:3]}")
for _k, (_argv, _want) in {
        "within every cap": (_D + _CAPS, ["timeseries.get_range TSLA", "record_spend TSLA",
                                          "write_atomic OPRA_TSLA_2026-11-05"]),
        "H8 within its cap": (["--h8"] + _CAPS, ["timeseries.get_range TSLA", "record_spend TSLA-h8",
                                                 "write_atomic OPRA_TSLA_2026-11-05"]),
        "a dry run within the cap": (_D + _CAPS + ["--dry-run"], [])}.items():
    _s, _st, _out = _cap_run(_argv, 0.01, 1.0, 0.0, 1.0)
    if _s != "exit 0" or _buys(_st) != _want or "metadata.get_cost TSLA" not in _st or "REFUSED" in _out:
        _cap_bad.append(f"{_k} (a control): {_s}, steps {', '.join(_st)}")
_ep = (_entry_status(3), _entry_status(0))
if _ep != (3, 0):
    _cap_bad.append(f"the entry point: main() returning 3 / 0 gives the process {_ep[0]} / {_ep[1]}")
ok(not _cap_bad,
   "every purchase a cap refuses turns the run red: opra_reference exits 3, through its own entry point, and names each "
   "refusal by fund and date; nothing refused is bought or charged (per-request, lifetime, H7's, H8's, a cap that is "
   "not a number, listings, a dry run); in one run the requests the caps allow are still made, once each; within every "
   "cap it buys (the data, then the ledger, then the file) or, priced only, asks for the price alone, and exits 0 "
   f"({'; '.join(_cap_bad[:4]) or f'{len(_cap_refused)} refused, a batch, the entry point and 3 controls clean'})")
# lab/ (complete since 14 Oct; its buyer shares the private ledger with the nightly run): its own ledger reader had no
# header check (a headerless file read as $0 spent), it wrote each file before recording the charge, and its listings
# purchase had no repository check. Every lab purchase now goes through one path that checks the folder before pricing,
# reads the ledger through opra_reference's checked reader and records the charge, through the one writer, first.
# 3 Dec 2026 (Astra's follow-up, confirmed by Vega): the reader was tested on its own and the buyers only on a clean
# ledger, the writer stub ignored which ledger it was given, a stop after the write was dropped from the trace, and the
# in-repository fixture used a plain file name, so the folder half of the check was never needed. Now each ledger goes
# through both lab purchases: a headerless or broken one stops after the price query, a spent lab cap refuses, and a
# clean one buys, recording the charge in that ledger, under the purchase's own tag and price, before the file is
# written; and the in-repository files are links out of it, so only the folder check can refuse them.
_lab_saved = (_flm.LEDGER, _flm.LAB_DIR, _flm._call, _flm.ore.ROOT, _flm.ore.record_spend, _flm.ore.write_atomic)
_lab_steps, _lab_wrong, _lab_inrepo = [], [], []
class _LabResp:
    content = b"x"
    def json(self):
        return 0.01
def _lab_call(endpoint, data, key, tries=4):
    _lab_steps.append(endpoint)
    return _LabResp()
def _lab_buy(buy, day):
    """One lab purchase, every network and file step stubbed: how it ended, and what it returned."""
    try:
        with _ctx3.redirect_stdout(_io3.StringIO()):
            got = buy(day, "SPY", "k", 5.0, False)
        return f"returned {got!r}"
    except SystemExit as e:
        return f"stopped: {e}"
    except Exception as e:
        return f"raised {type(e).__name__}"
_LAB_LEDGERS = {"headerless": ("2026-10-01T00:00:00+00:00,2016-03-01,SPY-lab,50.500000\n", "stopped: Refusing to trust"),
                "a broken row": ("utc,date,symbol,usd\nx,2016-03-01,SPY-lab,nan\n", "stopped: Refusing to trust"),
                "the lab cap spent": ("utc,date,symbol,usd\nx,2016-03-01,SPY-lab,90.000000\n", "returned 0.0"),
                "clean": ("utc,date,symbol,usd\n", "returned 0.01")}
try:
    with _tfl.TemporaryDirectory() as _tdir:
        _flm.LEDGER, _flm.LAB_DIR, _flm._call = Path(_tdir) / "spend.csv", Path(_tdir) / "opra-lab", _lab_call
        _flm.ore.record_spend = lambda *a, **k: _lab_steps.append(("record_spend", a, k.get("path")))
        _flm.ore.write_atomic = lambda p, d: _lab_steps.append(("write_atomic", p, d))
        for _lname, (_body, _want) in _LAB_LEDGERS.items():
            for _buy, _tag, _stem in ((_flm.fetch, "SPY-lab", "OPRA_LAB_SPY_2016-03-01_1430"),
                                      (_flm.fetch_listings, "SPY-def-lab", "DEF_LAB_SPY_2016-03-01")):
                _flm.LEDGER.write_text(_body)
                _lab_steps.clear()
                _end = _lab_buy(_buy, "2016-03-01")
                _want_steps = (["metadata.get_cost", "timeseries.get_range", ("record_spend", ("2016-03-01", _tag, 0.01),
                                _flm.LEDGER), ("write_atomic", _flm.LAB_DIR / f"{_stem}.csv", b"x")]
                               if _lname == "clean" else ["metadata.get_cost"])
                if not (_end.startswith(_want) if _want.startswith("stopped") else _end == _want) \
                        or _lab_steps != _want_steps:
                    _lab_wrong.append(f"{_buy.__name__}, {_lname} ledger: {_end[:40]}; steps: "
                                      + ", ".join(s if isinstance(s, str) else s[0] for s in _lab_steps))
        _lab_steps.clear()
        with _tfl.TemporaryDirectory() as _away:
            _flm.ore.ROOT = Path(_tdir).resolve()          # the scratch folder stands in for the repository
            _flm.LAB_DIR = Path(_tdir).resolve() / "opra-lab-2"
            _flm.LAB_DIR.mkdir()
            for _stem in ("OPRA_LAB_SPY_2016-03-02_1430", "DEF_LAB_SPY_2016-03-02"):
                (_flm.LAB_DIR / f"{_stem}.csv").symlink_to(Path(_away).resolve() / f"{_stem}.csv")
            _lab_inrepo = [f"{b.__name__}: {_lab_buy(b, '2016-03-02')}" for b in (_flm.fetch, _flm.fetch_listings)]
finally:
    _flm.LEDGER, _flm.LAB_DIR, _flm._call, _flm.ore.ROOT, _flm.ore.record_spend, _flm.ore.write_atomic = _lab_saved
ok(not _lab_wrong,
   "every lab/ purchase reads the ledger through the one checked reader - a headerless or broken ledger stops it after "
   "the price query, a spent lab cap refuses it - and records each charge in that ledger, under its own tag and price, "
   f"before writing its file through the one writer ({'; '.join(_lab_wrong) or '8 purchases as required'})")
ok(_lab_inrepo == [f"{b}: stopped: Refusing a lab data folder inside the public repository."
                   for b in ("fetch", "fetch_listings")] and not _lab_steps,
   "every lab/ purchase refuses a folder inside the repository before pricing anything, even when the file's name is "
   f"a link out of it ({'; '.join(x[:60] for x in _lab_inrepo) or 'not run'}; steps run: "
   f"{', '.join(s if isinstance(s, str) else s[0] for s in _lab_steps) or 'none'})")
# Databento's User Agreement §1.6 (read 23 Sep 2026): every redistribution, derived
# aggregates included, credits Databento explicitly. A section publishes OPRA figures
# when its heading names OPRA/Databento, or one line carries both the name and a
# figure. HANDOFF is checked from section 18 on; section 17 is history, left as written.
ok("Data provided by Databento" in _opm.ATTRIBUTION,
   "tools/opra_reference.py prints the Databento credit line on every run")
_OPRA = re.compile(r"\bOPRA\b|Databento")
_OFIG = re.compile(r"(?<![$\d.])\d+\.\d{2}\b")
_hand = (R / "HANDOFF.md").read_text()
_odocs = [(q.relative_to(R).as_posix(), q.read_text()) for q in (R / "hypotheses").glob("*.md")] + \
         [("HANDOFF.md", _hand[_hand.index("\n## 18."):] if "\n## 18." in _hand else _hand)]
_ouncited = []
for _doc, _t in _odocs:
    _head = "(preamble)"
    for _chunk in re.split(r"(?m)^(#{2,4} .*)$", _t):
        if re.match(r"#{2,4} ", _chunk):
            _head = _chunk.strip()
            continue
        _pub = (_OPRA.search(_head) and _OFIG.search(_chunk)) or any(
            _OPRA.search(_l) and _OFIG.search(_l) for _l in _chunk.splitlines())
        if _pub and "Data provided by Databento" not in _chunk:
            _ouncited.append(f"{_doc} :: {_head[:50]}")
ok(not _ouncited, "every section publishing an OPRA-derived figure credits Databento"
   + (f" -- MISSING in {'; '.join(_ouncited[:3])}" if _ouncited else ""))
# The unattended verdicts (24 Sep 2026). h5f_pooled.py was written 23 Sep, before OPRA
# days 4-5 existed; pinning its hash means it cannot be tuned after seeing them.
ok(hashlib.sha256((R / "tools/h5f_pooled.py").read_bytes()).hexdigest()
   == "fac346026b9f2c983bc7621d9549fae32d7c30ee2cc3101c478e58f19c0e88ca",
   "tools/h5f_pooled.py is byte-for-byte the script frozen on 23 Sep")
_rvs = _iu.spec_from_file_location("recverd", R / "tools/record_verdict.py")
_rvm = _iu.module_from_spec(_rvs); _rvs.loader.exec_module(_rvm)
ok((_rvm.H5F_MIN_DAYS, _rvm.H5E_MIN_DAYS, _rvm.H5E_BAR, _rvm.H5E_START, _rvm.H5E_END)
   == (5, 10, 0.5, "2026-09-23", "2026-11-11")
   and _rvm.H5E_MIN_DAYS == _mfm.H5E_MIN_DAYS and _rvm.H5E_BAR == _mfm.H5E_MAX_ABS_GAP
   and _rvm.H5E_START == _mfm.H5E_START,
   "the verdict writer carries H5f's and H5e's registered minimums, bar and window")
_h5e_txt = ("   risk-free (DGS1MO): 3.910%\n-- H5e: USO ...\n   date  OVX ...\n"
            "   2026-09-22    60.00       59.00   -1.00      60.00   -0.00  no - in-sample, before registration\n"
            "   2026-09-23    61.00       60.00   -1.00      61.30   +0.30  yes\n"
            "   2026-09-24      n/a  (no OVX close yet, or too thin)\n"
            "   2026-09-25    62.00       61.00   -1.00      61.10   -0.90  yes\n")
_rows, _rf, _na = _rvm.parse_h5e(_h5e_txt)
_sc = _rvm.h5e_score(_rows)
ok(len(_rows) == 3 and _rf == "3.910" and _na == ["2026-09-24"] and _sc["n"] == 2
   and abs(_sc["mae"] - 0.60) < 1e-9 and _sc["closer"] == 2 and not _sc["holds"]
   and _rvm.h5e_score(_rows, last="2026-09-24")["n"] == 1,
   "the verdict writer parses H5e's table, skips in-sample days, and scores as registered")
# 7 Oct 2026: the real first verdict was refused - the parser's mean of 2-decimal gaps (0.894)
# and modelfree's full-precision mean (printed 0.90) differ by rounding alone. The cross-check
# must accept rounding, refuse a real disagreement, and refuse a mean that rounding puts on
# both sides of the bar.
# 24 Dec 2026: the levels here are invented and the gaps are in another order; only their mean and counts are read.
_real = [("2026-09-23", 40.00, -0.69, 0.02, True), ("2026-09-24", 41.00, -0.03, 0.84, True),
         ("2026-09-25", 42.00, 0.21, 1.02, True), ("2026-09-29", 43.00, 0.46, 1.19, True),
         ("2026-09-30", 44.00, 0.21, 1.04, True), ("2026-10-01", 45.00, -0.05, 1.06, True),
         ("2026-10-02", 46.00, -0.82, 0.27, True), ("2026-10-05", 47.00, 0.08, 0.88, True),
         ("2026-10-06", 48.00, -0.98, 1.31, True), ("2026-10-07", 49.00, 0.16, 1.31, True)]
_tally = "   mean |gap| {} against 0.5 (OVER); closer than registered on {} of 10 days (NOT a majority)\n"
_s1 = _rvm.h5e_score(_real); _ok1 = _rvm.crosscheck(_tally.format("0.90", 2), _s1) is None and _s1["mae"] == 0.90
_s2 = _rvm.h5e_score(_real); _bad2 = _rvm.crosscheck(_tally.format("0.95", 2), _s2)
_s3 = _rvm.h5e_score(_real); _bad3 = _rvm.crosscheck(_tally.format("0.90", 3), _s3)
_s4 = _rvm.h5e_score(_real); _s4["mae"], _s4["under"] = 0.496, True
_bad4 = _rvm.crosscheck(_tally.format("0.50", 2), _s4)
ok(_ok1 and _bad2 and _bad3 and _bad4 and "straddles" in _bad4,
   "the verdict cross-check accepts rounding (7 Oct's 0.894 vs 0.90), refuses real disagreement, and a straddled bar")
_h5f_txt = ("days with OPRA data: 5 ['a', 'b', 'c', 'd', 'e']  (minimum 5)\n"
            "wing contracts: 400 with a spread; 60 wide rows unmatched (excluded by the rule)\n"
            "H5f-a  pooled median 0.520 of the OPRA spread (bar 0.5) -> FAILS\n"
            "       descriptive: both feeds bid, n=350, median 0.530\n"
            "H5f-b  free no-bid -> OPRA no-bid 50 of 50 = 100.0% (bar 80%) -> HOLDS; OPRA-only no-bid 0\n"
            "H5f-c  OPRA inflation positive on every zero-bid day: True; median per-day gap 0.8% (i); "
            "median OPRA +12.56 vs median free +12.42 = 1.1% (ii); bar 25%\n"
            "       -> (i) HOLDS, (ii) FAILS  READINGS DISAGREE: report both, flag for Gabriel, do not choose\n"
            "Stated beside any verdict: stale.\n")
_v = _rvm.parse_h5f(_h5f_txt)
_blk = _rvm.block_h5f(_v, date(2026, 9, 25))
ok(_v["days"] == 5 and _v["a_v"] == "FAILS" and "ON the bar" in _blk and "H5f-c UNSETTLED" in _blk
   and "Gabriel decides" in _blk and "Data provided by Databento" in _blk,
   "the verdict writer copies H5f's figures, flags on-the-bar and split readings, and credits Databento")

print("\n=== O. NOTIFICATIONS (iMessage, tools/notify.py) ===")
_nts = _iu.spec_from_file_location("notif", R / "tools/notify.py")
_ntm = _iu.module_from_spec(_nts); _nts.loader.exec_module(_ntm)
ok(R not in _ntm.HANDLE_FILE.resolve().parents, "the iMessage handle lives outside the repository")
_scr = "\n".join(_ntm.SCRIPT)
ok("item 1 of argv" in _scr and "item 2 of argv" in _scr and "{" not in _scr and "%" not in _scr,
   "message text and handle reach AppleScript as arguments, never spliced into its source")
_ok_d, _why_d = _ntm.send("pressure test", dry=True)
ok(_ok_d is False and "dry run" in _why_d, "a dry run sends nothing")
_nsrc = (R / "tools/notify.py").read_text()
ok(not re.search(r"\+?1?\d{10}|@[A-Za-z0-9-]+\.(com|net|org|edu)", _nsrc),
   "no phone number or email address is hardcoded in notify.py")
ok("except Exception" in _nsrc and "never raise" in _nsrc.lower(),
   "a failed notification cannot fail the check it reports")
ok(not any("install.sh" in p.read_text() for p in (R / ".github/workflows").glob("*.yml")),
   "no workflow installs the launchd job: it is a change to Gabriel's Mac, run by him")

print("\n=== Q. THE AFTER-CLOSE GUARD (record.py, surface.py) ===")
# 30 Sep 2026, Gabriel's decision: a recorder started after the close refuses to record.
_rcs = _iu.spec_from_file_location("recmod", R / "record.py")
_rcm = _iu.module_from_spec(_rcs); _rcs.loader.exec_module(_rcm)
from datetime import datetime as _DT, timezone as _TZ
_ac = lambda s: _rcm.after_close(_DT.fromisoformat(s).replace(tzinfo=_TZ.utc))   # noqa: E731
ok(_ac("2026-09-28T20:50:00") and not _ac("2026-09-30T19:40:00") and not _ac("2026-09-30T13:31:00"),
   "the guard refuses 28 Sep's 20:50 UTC start and allows 19:40 and the open (summer close 20:00 UTC)")
ok(not _ac("2026-11-05T20:30:00") and _ac("2026-11-05T21:05:00"),
   "after the November clock change the guard moves to 21:00 UTC by itself")
# 9 Oct 2026: NYSE's 1 p.m. early closes. 27 Nov 2026 is in winter time (close 18:00 UTC), 3 Jul 2028
# in summer time (17:00 UTC). Both lists must agree and match NYSE's published dates.
ok(_ac("2026-11-27T18:30:00") and not _ac("2026-11-27T16:40:00") and _ac("2026-12-24T18:01:00")
   and _ac("2028-07-03T17:05:00") and not _ac("2028-07-03T16:55:00") and not _ac("2026-11-30T18:30:00"),
   "the guard knows NYSE's 1 p.m. early closes (27 Nov, 24 Dec 2026), in either clock")
# 16 Oct 2026 (bug hunt): any run more than 15 min before its slot refuses - hand dispatch or a mis-timed job.
_bs = lambda s_, off=0: _rcm.before_slot(_DT.fromisoformat(s_).replace(tzinfo=_TZ.utc), offset_min=off)   # noqa: E731
ok(_bs("2026-10-19T18:14:00") and not _bs("2026-10-19T18:15:00") and not _bs("2026-10-19T18:30:00")
   and _bs("2026-11-05T19:14:00") and not _bs("2026-11-05T19:15:00")
   and _bs("2026-11-27T16:14:00") and not _bs("2026-11-27T16:15:00")
   and _bs("2026-10-19T18:24:00", 10) and not _bs("2026-10-19T18:25:00", 10),
   "a recorder refuses to start more than 15 min before its slot (14:15 / 14:25 New York; 11:15 on an early close)")
_rsrc, _ssrc = (R / "record.py").read_text(), (R / "surface.py").read_text()
ok("    if before_slot():" in _rsrc and "    if R.before_slot(offset_min=10):" in _ssrc
   and "        if after_close():" in _rsrc and "        if R.after_close():" in _ssrc
   and "        if R.after_close():\n            print(\"The session has closed: skipping the wide" in _ssrc,
   "both recorders refuse an early start and stop at the bell mid-run (no closing quotes, no extra passes after 16:00)")
_ig = _phm.interior_gaps([date(2026, 10, 12), date(2026, 10, 13), date(2026, 10, 15), date(2026, 10, 16)])
ok(_ig == [date(2026, 10, 14)] and _phm.interior_gaps([date(2026, 11, 25), date(2026, 11, 27)]) == []
   and "report_interior(\"ATM\", interior_gaps(days))" in (R / "tools/panel_health.py").read_text(),
   "a missed day INSIDE the panel is reported (a missed Monday no longer vanishes once Tuesday lands; holidays excused)")
_dsrc = (R / "tools/daily.py").read_text()
ok("if code != 0 or crashed(out):" in _dsrc,
   "daily.py reports modelfree as crashed on a non-zero exit, not only on a traceback")
_ptsrc_self = (R / "tools/pressure_test.py").read_text()
_td_rebinds = [ln for ln in _ptsrc_self.splitlines()
               if re.search(r"\b_td\s*=[^=]|\bas\s+_td\b", ln) and "timedelta as _td" not in ln
               and "_td_rebinds" not in ln]
ok(not _td_rebinds,
   f"nothing in this file rebinds _td, the timedelta alias (it crashed the pressure test twice on 16 Oct) {_td_rebinds[:2]}")
ok(_rcm.EARLY_CLOSES == _phm.EARLY_CLOSES == {date(2026, 11, 27), date(2026, 12, 24), date(2027, 11, 26),
                                               date(2028, 7, 3), date(2028, 11, 24)}
   and not (_rcm.EARLY_CLOSES & _phm.US_MARKET_HOLIDAYS)
   and _phm.session_bounds_utc(date(2026, 11, 27)) == (14 * 60 + 30, 18 * 60),
   "record.py and panel_health carry the same early closes (NYSE's list), none a holiday; the session ends 18:00 UTC on 27 Nov")
# 9 Oct 2026: a GitHub backup that starts before the outside trigger's slot (14:30 New York + 15 min;
# surface +10) leaves the day to it; the trigger itself, and a run by hand, are never held back.
_bte = lambda s, ev="schedule", off=0: _rcm.backup_too_early(_DT.fromisoformat(s).replace(tzinfo=_TZ.utc), ev, off)  # noqa: E731
ok(_bte("2026-09-24T18:05:00") and not _bte("2026-10-09T19:45:00")
   and _bte("2026-11-03T19:00:00") and not _bte("2026-11-03T19:46:00")
   and _bte("2026-11-03T19:50:00", off=10) and not _bte("2026-11-03T19:56:00", off=10)
   and not _bte("2026-11-03T17:00:00", "workflow_dispatch") and not _bte("2026-11-03T17:00:00", "")
   and _bte("2026-11-27T16:40:00") and not _bte("2026-11-27T16:46:00"),
   "a GitHub backup starting before the trigger's slot (14:30 New York + 15 min) leaves the day to it; the trigger never waits")
# 31 Oct 2026: no hand push to main while the recorders commit (15 Oct 2026 lost a snapshot that way). The
# pre-push hook enforces it from record.py's slots in New York time; its UTC form moves at the clock change.
_pws = _iu.spec_from_file_location("pushwin", R / "tools/push_window.py")
_pwm = _iu.module_from_spec(_pws); _pws.loader.exec_module(_pwm)
_pw = lambda s: _pwm.window(_DT.fromisoformat(s).replace(tzinfo=_TZ.utc)) is not None   # noqa: E731
ok(_pw("2026-10-30T18:15:00") and _pw("2026-10-30T19:14:00") and not _pw("2026-10-30T19:15:00")
   and not _pw("2026-11-02T18:30:00") and _pw("2026-11-02T19:30:00") and not _pw("2026-11-02T20:15:00")
   and _pw("2026-11-27T16:20:00") and not _pw("2026-11-27T19:30:00") and not _pw("2026-10-31T18:30:00")
   and (R / "tools/hooks/pre-push").read_text().find('"$PY" tools/push_window.py || exit 1')
       > (R / "tools/hooks/pre-push").read_text().find('"$PY" tools/pressure_test.py'),
   "the pre-push hook refuses a hand push while the recorders commit: 14:15-15:15 New York across the clock change, 11:15-12:15 on early closes; checked after the pressure test")
_recsrc, _srfsrc = (R / "record.py").read_text(), (R / "surface.py").read_text()
def _before(src, call, fetch):               # find(), not index(): a missing call must FAIL, not crash
    m = max(src.find("def main"), 0)
    d, n = src.find("done = already_recorded(today)", m), src.find('print("Nothing to do.")', m)
    i, k = src.find(call, m), src.find(fetch, m)
    return 0 <= src.find("def main") < d < n < i < k
# 5 Oct 2026: the guard sits AFTER the "already recorded" exit - a late GitHub backup on a day
# the outside trigger recorded exits 0 instead of failing and emailing a false alarm - and still
# BEFORE the first network call, so a day not yet recorded is refused before anything is fetched.
ok(_before(_recsrc, 'refuse_after_close("the ATM panel")', "s = session()")
   and _before(_srfsrc, 'R.refuse_after_close("the strike surface")', "s = R.session()")
   and _before(_recsrc, "if done and after_close():", 'refuse_after_close("the ATM panel")')
   and _before(_srfsrc, "if done and R.after_close():", 'R.refuse_after_close("the strike surface")'),
   "both recorders check the close before fetching or writing anything, after the already-recorded exit")
ok(_before(_recsrc, "if backup_too_early():", 'refuse_after_close("the ATM panel")')
   and _before(_srfsrc, "if R.backup_too_early(offset_min=10):", 'R.refuse_after_close("the strike surface")'),
   "both recorders apply the backup rule after the already-recorded exit and before fetching anything")
# 26 Nov 2026 (Gabriel's yes): two false failure emails from late GitHub backups. Tue 24 Nov 01:53 UTC the
# backup crossed midnight UTC, so the runner's date named Tuesday and Monday's recorded rows went unseen;
# Thu 26 Nov (Thanksgiving) 23:17 UTC the backup refused before it asked the market calendar. A run that
# starts after the close now asks about the NEW YORK date first and exits quietly when nothing was
# missed; a trading day with no rows is still refused (red), and any doubt keeps the refusal. The branch
# is run with its inputs stubbed, never read (3 Nov 2026).
_cdn = getattr(_rcm, "closed_day_nothing_missed", None)
def _cd(when, rows=None, open_days=(), boom=False, bad_rows=False):
    asked, cal = [], []
    def _rec(d):
        asked.append(d)
        if bad_rows:
            raise OSError("unreadable")
        return (rows or {}).get(d, set())
    def _cal(d):
        cal.append(d)
        if boom:
            raise SystemExit("no keys")
        return d in open_days
    try:
        with _ctx2.redirect_stdout(_io2.StringIO()):          # its "refusing as usual" lines
            return _cdn(_rec, _cal, _DT.fromisoformat(when).replace(tzinfo=_TZ.utc)), asked, cal
    except Exception as e:
        return f"CRASH {type(e).__name__}", asked, cal
_quiet = lambda m: isinstance(m, str) and m.strip() != "" and not m.startswith("CRASH")   # noqa: E731
_cd_ok = callable(_cdn)
if _cd_ok:
    _m24, _a24, _ = _cd("2026-11-24T01:53:00", rows={date(2026, 11, 23): {"SPY", "QQQ"}}, open_days={date(2026, 11, 23)})
    _m26, _, _c26 = _cd("2026-11-26T23:17:00", open_days=set())
    _m25, _, _ = _cd("2026-11-25T23:17:00", open_days={date(2026, 11, 25)})
    _m25x, _, _ = _cd("2026-11-25T23:17:00", boom=True)
    _m25r, _, _ = _cd("2026-11-25T23:17:00", open_days={date(2026, 11, 25)}, bad_rows=True)
    _m28, _a28, _c28 = _cd("2026-11-28T22:00:00")
ok(_cd_ok and _quiet(_m24) and _a24[:1] == [date(2026, 11, 23)]
   and _quiet(_m26) and _c26 == [date(2026, 11, 26)] and _quiet(_m28) and _a28 == [] and _c28 == [],
   "a late backup reads the New York date: a recorded day past midnight UTC, a holiday or a weekend exits quietly")
ok(_cd_ok and _m25 is None and _m25x is None and _m25r is None,
   "a late backup on a trading day with no rows is still refused, and so is one whose calendar check fails")
def _wired_cd(src, pre, call):
    m = max(src.find("def main"), 0)
    d = src.find("done = already_recorded(today)", m)
    w = src.find(f"\n        why = {pre}closed_day_nothing_missed(", m)
    head = src[src.rfind("\n", 0, w) + 1:w] if w > 0 else ""        # the line that opens the block
    g = src.find(call, m)
    return (0 <= src.find("def main") < d < w < g and head.startswith(f"    if {pre}after_close(t_late):")
            and w < src.find("\n            return\n", w) < g)
ok(_wired_cd(_recsrc, "", '\n    refuse_after_close("the ATM panel")')
   and _wired_cd(_srfsrc, "R.", '\n    R.refuse_after_close("the strike surface")'),
   "both recorders ask about the New York date after the already-recorded exit and before refusing")
# The 26 Nov review: run both main() functions for real, every outside call stubbed, the clock fixed, the row
# file a temporary one; any quote fetch or row write counts as a failure. "cross" is a run judged after the
# close whose clock then reads before it (a start just before New York midnight): it must still refuse.
def _late_main(which, when, rows=(), cal_open=True, cal_boom=False, cross=False, later=None):
    import datetime as _dtm
    t0 = _DT.fromisoformat(when).replace(tzinfo=_TZ.utc)
    t1 = _DT.fromisoformat(later).replace(tzinfo=_TZ.utc) if later else t0     # the clock after its first reading
    ticks = iter([t0])
    class _FD(_dtm.date):
        @classmethod
        def today(cls):
            return cls(t0.year, t0.month, t0.day)
    class _FT(_dtm.datetime):
        @classmethod
        def now(cls, tz=None):
            t_ = next(ticks, t1)
            return t_ if tz is not None else t_.replace(tzinfo=None)
    saved = sys.modules.get("record")
    try:
        _s1 = _iu.spec_from_file_location("record", R / "record.py")
        rec = _iu.module_from_spec(_s1); sys.modules["record"] = rec; _s1.loader.exec_module(rec)
        mod = rec
        if which == "surface":
            _s2 = _iu.spec_from_file_location("surface_e2e", R / "surface.py")
            mod = _iu.module_from_spec(_s2); _s2.loader.exec_module(mod)
    finally:
        if saved is None:
            sys.modules.pop("record", None)
        else:
            sys.modules["record"] = saved
    _tmpd = tempfile.TemporaryDirectory()
    out = Path(_tmpd.name) / "rows.csv"
    if rows:
        out.write_text("date,symbol\n" + "".join(f"{d},{s}\n" for d, s in rows))
    before = out.read_bytes() if out.exists() else None
    touched, reads = [], iter([True] + [not cross] * 50)
    def _no(name):
        def f(*a, **k):
            touched.append(name)
            raise RuntimeError(f"{name} called after the close")
        return f
    def _cal(s, d):
        if cal_boom:
            raise SystemExit("no keys")
        return (d in cal_open) if isinstance(cal_open, set) else cal_open
    for m_ in {rec, mod}:
        m_.date, m_.datetime = _FD, _FT
    mod.OUT = out
    rec.after_close = lambda now_utc=None: next(reads)
    rec.backup_too_early = lambda *a, **k: False
    rec.before_slot = lambda *a, **k: False
    rec.session = lambda: "stub"
    rec.is_trading_day = _cal
    rec.spot_prices = _no("spot_prices")
    mod.append = _no("append")
    code = 0
    with _ctx2.redirect_stdout(_io2.StringIO()):
        try:
            mod.main()
        except SystemExit as e:
            code = 0 if e.code is None else e.code if isinstance(e.code, int) else 1   # sys.exit() is 0
        except Exception as e:
            code = f"CRASH {type(e).__name__}"
    unchanged = (out.read_bytes() if out.exists() else None) == before
    _tmpd.cleanup()
    return code, (not touched and unchanged)
_e2e = {}
for _w_ in ("record", "surface"):
    _sym = "SPY"
    try:
        _e2e[_w_] = (
            _late_main(_w_, "2026-11-26T23:17:00", cal_open=False) == (0, True),                  # Thanksgiving
            _late_main(_w_, "2026-11-24T01:53:00", rows=[("2026-11-23", _sym)]) == (0, True),     # past UTC midnight
            _late_main(_w_, "2026-11-25T23:17:00") == (1, True),                                  # a day missed
            _late_main(_w_, "2026-11-25T23:17:00", cal_boom=True) == (1, True),                   # calendar error
            _late_main(_w_, "2026-11-26T04:59:00", cross=True) == (1, True),                      # clock crosses
            _late_main(_w_, "2026-11-26T04:59:59", later="2026-11-26T05:00:01",                 # Wed 23:59:59, then
                       cal_open={date(2026, 11, 25)}) == (1, True))                            # Thanksgiving: refused
    except Exception as e:
        _e2e[_w_] = (f"CRASH {type(e).__name__}: {e}",)
ok(all(v is True for vs in _e2e.values() for v in vs) and len(_e2e) == 2,
   f"both recorders, run after the close with stubs, exit 0 on a holiday or a recorded day and 1 on a missed day, a calendar error or a clock that crosses midnight, fetching and writing nothing {_e2e}")

_mfsrc, _hgsrc = (R / "modelfree.py").read_text(), (R / "hedged.py").read_text()
ok(date(2026, 9, 28) in _phm.AFTER_CLOSE_DAYS
   and _mfsrc.count("if d in dropped:") >= 3 and "wide_lift_report(registered, extra, r, dropped)" in _mfsrc
   and "AFTER_CLOSE_DAYS" in _hgsrc and 'r_["date"] not in dropped' in _hgsrc,
   "days recorded after the close are dropped from H3 (gap series and wide reading), H5e and H4")

print("\n=== P. THE AUDITOR (tools/audit.py, AUDITOR.md) ===")
# Built 30 Sep 2026 after two checks passed falsely. audit.py proves each safeguard
# fails when broken; this section keeps its list honest - a renamed or deleted check
# must not quietly retire the mutant that guards it.
_aus = _iu.spec_from_file_location("auditmod", R / "tools/audit.py")
_aum = _iu.module_from_spec(_aus); _aus.loader.exec_module(_aum)
_ptsrc = "\n".join([(R / "tools/pressure_test.py").read_text(), *(_ln[6:] for _ln in _trl)])   # and the writer suite's lines
_orphans = [m[0] for m in _aum.MUTANTS if m[3] not in _ptsrc]
# 24 Dec 2026: the auditor's light runs leave the helper programs out (VOLREC_HELPERS=off, the top of this file).
_nst = _not_started("tools/x.py")
ok(_nst.returncode != 0 and _nst.stdout == "",
   "a helper program that a light run leaves out reads as failed, never as a pass")
_le = _aum.light_enough
ok(_le({"c": "PASS"}, {"c": "PASS"}, "c") and not _le({"c": "PASS"}, {"c": "FAIL"}, "c") and not _le({"c": "PASS"}, {}, "c")
   and not _le({"c, says a helper": "PASS", "c": "PASS"}, {"c": "PASS"}, "c") and not _le({"c": "FAIL"}, {"c": "PASS"}, "c"),
   "the auditor lets a light run prove only a check that passes there, under the same lines, on the unbroken copy")
ok(len(_aum.MUTANTS) >= 20 and not _orphans,
   f"every auditor mutant names a check the pressure test still has ({len(_aum.MUTANTS)} mutants"
   + (f"; orphaned: {', '.join(_orphans)})" if _orphans else ")"))
ok(len({m[0] for m in _aum.MUTANTS}) == len(_aum.MUTANTS), "auditor mutant names are unique")
_ausrc = (R / "tools/audit.py").read_text()
ok("git worktree" in _ausrc and "worktree\", \"remove\"" in _ausrc and "git push" not in _ausrc,
   "the auditor breaks things only in throwaway worktrees, removes them, and never pushes")
ok((R / "AUDITOR.md").exists() and (R / "SCIENTIST.md").exists()
   and "DORMANT" in (R / "SCIENTIST.md").read_text()
   and "never" in (R / "SCIENTIST.md").read_text().lower(),
   "the auditor and scientist charters exist, and the scientist stays dormant outside registered work")

print("\n=== T. TICKER COVERAGE (panel_health, accepted monthly gap, 8 Oct 2026) ===")
import io as _io, contextlib as _ctx
_cov_rows = [{"symbol": t, "date": "2026-10-01"} for t in ("SPY", "MDY", "AAPL")] + \
            [{"symbol": "SPY", "date": "2026-10-02"}]
_phm.warns.clear()
with _ctx.redirect_stdout(_io.StringIO()) as _cb:
    _phm.check_ticker_coverage(_cov_rows, date(2026, 10, 2))      # a date object, as day_span gives
ok("1 of 3 tickers on 2026-10-02" in _cb.getvalue() and "accepted 8 Oct): MDY" in _cb.getvalue()
   and _phm.warns == ["1 ticker(s) missing on 2026-10-02 that are not monthly-only: AAPL"],
   "panel_health names every missing ticker: monthly-only ones as the accepted gap, any other as a WARN")
_phm.warns.clear()
ok(_phm.MONTHLY_ONLY == {"MDY", "FXE", "XLRE", "DUK"}, "the accepted monthly-only list is exactly the four (Gabriel, 8 Oct)")
# 24 Dec 2026: surface.py refuses a symbol only when its calls AND its puts are both empty, so an answer with one side
# missing is written as a whole day. It has never happened; until the recorder itself refuses it, the night's check says so.
_leg = lambda d_, s_, e_, t_: {"date": d_, "symbol": s_, "expiration": e_, "type": t_}   # noqa: E731
_side_rows = ([_leg("2026-12-22", "SPY", "2027-01-15", t_) for t_ in "P"]                 # an older day is not judged now
              + [_leg("2026-12-23", "SPY", "2027-01-15", t_) for t_ in "CP"]
              + [_leg("2026-12-23", "USO", "2027-01-15", t_) for t_ in "PP"]
              + [_leg("2026-12-23", "GLD", e_, t_) for e_, t_ in (("2027-01-15", "C"), ("2027-01-15", "P"), ("2027-01-22", "C"))])
_sides = getattr(_phm, "check_both_sides", lambda *a: None)
with _ctx.redirect_stdout(_io.StringIO()):
    _sides(_side_rows, date(2026, 12, 23))
ok(len(_phm.warns) == 1 and "GLD 2027-01-22 (calls only)" in _phm.warns[0] and "USO 2027-01-15 (puts only)" in _phm.warns[0]
   and "SPY" not in _phm.warns[0] and "check_both_sides(rows, days[-1])" in (R / "tools/panel_health.py").read_text(),
   "panel_health names a chain recorded with only its calls or only its puts on the newest day")
_phm.warns.clear()
# 25 Dec 2026: on 14 December 53 of the 109 at-the-money rows carried quotes over 15 minutes old (the most on any other day
# was 3) and nothing said so; the surface file has had this check since September. Judged against the day's NEWEST stamp:
# when most quotes are old the middle one is old too, and would hide them.
_at = lambda d_, s_, hm_: {"date": d_, "symbol": s_, "quote_time": f"{d_}T{hm_}:40.123456789Z"}   # noqa: E731
_old = [_at("2026-12-23", f"T{i:02d}", "18:29" if i % 5 < 2 else "17:50") for i in range(100)]     # 60 of 100 are old
_calm = [_at("2026-12-23", f"T{i:02d}", "18:29" if i > 1 else "17:50") for i in range(100)]        # 2 of 100
_age = getattr(_phm, "check_quote_age", lambda *a: None)
_said = []
for _day in (_old, _calm, [dict(r_, date="2026-12-22") for r_ in _old] + _calm):                    # an older day is not judged now
    _phm.warns.clear()
    with _ctx.redirect_stdout(_io.StringIO()):
        _age(_day, date(2026, 12, 23))
    _said.append(list(_phm.warns))
ok(len(_said[0]) == 1 and "60 of 100" in _said[0][0] and "2026-12-23" in _said[0][0] and _said[1:] == [[], []]
   and "check_quote_age(rows, days[-1])" in (R / "tools/panel_health.py").read_text(),
   "panel_health warns when over a tenth of the newest day's at-the-money quotes are old, even when most of them are")
_phm.warns.clear()
print("\n=== S. THE MONTHLY LEGS (surface.py, data/surface_monthly.csv, from 9 Oct 2026) ===")
# Cboe's own legs for OVX/GVZ, recorded so they can be replayed (Gabriel, 7 Oct). Isolated like
# the wide band: its own file, written after surface.csv, never read by registered code.
import surface as _srf
_ovsp = _iu.spec_from_file_location("ovxrep_s", R / "tools/ovx_replicate.py")
_ovx2 = _iu.module_from_spec(_ovsp); _ovsp.loader.exec_module(_ovx2)
from panel_health import US_MARKET_HOLIDAYS as _hol
_dd, _agree = date(2026, 10, 1), True
while _dd < date(2029, 1, 1):
    _agree &= _srf.third_friday(_dd.year, _dd.month, _hol) == _ovx2.third_friday(_dd.year, _dd.month, _hol)
    _dd += _td(days=28)
ok(_agree, "the recorder's third Friday agrees with the OVX replica's on every month to 2028")
ok(_srf.monthly_expiries(date(2026, 10, 9), _hol) == [date(2026, 10, 16), date(2026, 11, 20)]
   and _srf.monthly_expiries(date(2026, 10, 12), _hol) == [date(2026, 11, 20), date(2026, 12, 18)]
   and _srf.monthly_expiries(date(2027, 6, 10), _hol)[0] == date(2027, 6, 17),
   "the monthly pass takes Cboe's two nearest monthlies, none under 7 days, Thursday on a holiday")
ok(_srf.MONTHLY_SYMBOLS == ("USO", "GLD") and _srf.MONTHLY_START == date(2026, 10, 9),
   "the monthly pass records USO and GLD only, from 9 Oct 2026")
_ssrc = (R / "surface.py").read_text()
_smain = _ssrc.split("\ndef main():")[1]          # the CALLS, not the definitions
ok(0 <= _smain.find("        append(rows)") < _smain.find("record_wide(s, spots, rows, today)")
   < _smain.find("record_monthly(s, spots, today)")
   and "except (Exception, SystemExit)" in _ssrc.split("def record_monthly")[1].split("\ndef ")[0],
   "the monthly pass runs only after surface.csv is written, and cannot fail the run")
_regsrc = "".join((R / f).read_text() for f in ("modelfree.py", "hedged.py", "analyze.py"))
ok("surface_monthly" not in _regsrc, "no registered reading reads the monthly file")
ok("data/surface_monthly.csv" in (R / ".github/workflows/surface.yml").read_text(),
   "the surface workflow commits the monthly file when it exists")
_mf = R / "data" / "surface_monthly.csv"
if _mf.exists():
    _mrows = list(csv.DictReader(_mf.open(newline="")))
    ok(list(_mrows[0].keys()) == _srf.FIELDS if _mrows else True, "the monthly file has the surface's columns")
    ok(all(r_["symbol"] in ("USO", "GLD") and _ovx2.is_monthly(date.fromisoformat(r_["expiration"]), _hol)
           and int(r_["dte"]) >= 7 for r_ in _mrows),
       "every monthly row is USO or GLD, at a third-Friday expiry at least 7 days out")
else:
    print("  PEND  data/surface_monthly.csv not written yet (first run Fri 9 Oct)")

print("\n=== R. THE OVX REPLICA (tools/ovx_replicate.py, exploratory, 8 Oct 2026) ===")
# Cboe's own rules (Math methodology v5.0 s3; ETF methodology v9.0 s2.1) for the methods
# audit. Known answers only: nothing here reads licensed data.
_ovs = _iu.spec_from_file_location("ovxrep", R / "tools/ovx_replicate.py")
_ovm = _iu.module_from_spec(_ovs); _ovs.loader.exec_module(_ovm)
import math
from datetime import datetime, timezone
from calibrate import black76 as _b76
def _ovchain(S=100.0, sig=0.4, T=30 / 365):
    q = {}
    for K in range(70, 131, 2):
        for k in "CP":
            p_ = _b76(k, S, K, T, 0.0, sig); q[(K, k)] = (round(p_ * 0.98, 4), round(p_ * 1.02, 4))
    return q
_rows = []; _clean = {}
for _i in range(40):
    _K = round(100 * (0.7 + _i * 0.6 / 39), 4)
    for _k in "CP":
        _p = _b76(_k, 100 * math.exp(0.039 * 30 / 365), _K, 30 / 365, 0.039, 0.42)
        _rows.append({"dte": "30", "strike": str(_K), "type": _k, "mid": str(_p), "bid": str(_p * .99), "ask": str(_p * 1.01)})
        _clean[(_K, _k)] = (_p * .99, _p * 1.01)
ok(abs(_mfm.variance_one_expiry(_rows, 0.039)[0] - _ovm.cboe_sigma2(_clean, 0.039, 30 / 365)[0]) < 1e-12,
   "the OVX replica's single-term variance equals modelfree's on a clean chain")
_base = _ovm.cboe_sigma2(_ovchain(), 0.0, 30 / 365)
_q = _ovchain(); _q[(96, "P")] = (0.0, _q[(96, "P")][1]); _q[(94, "P")] = (0.0, _q[(94, "P")][1])
_q1 = _ovchain(); _q1[(110, "C")] = (_q1[(110, "C")][0], 0.0); _q1[(112, "C")] = (_q1[(112, "C")][0], 0.0)
ok(_ovm.cboe_sigma2(_q, 0.0, 30 / 365)[3] == _base[3] - 14,
   "the OVX replica stops the put walk after two consecutive zero bids")
# Two consecutive zero ASKS must end the call walk (calls 110-130 out: 11 strikes). A zero
# ask with a bid is also crossed, so a single one would be dropped anyway - only the stop
# tells the zero-ask rule apart (the auditor caught the first version of this check).
ok(_ovm.cboe_sigma2(_q1, 0.0, 30 / 365)[3] == _base[3] - 11,
   "the OVX replica excludes zero-ask quotes (Cboe, since 10 Feb 2025)")
_qt = {}
for _K, _c, _p in ((98, 3.0, 1.0), (99, 2.2, 1.2), (100, 1.6, 1.6), (101, 1.6, 1.6), (102, 0.8, 2.8)):
    _qt[(_K, "C")] = (_c, _c); _qt[(_K, "P")] = (_p, _p)
ok(_ovm.cboe_sigma2(_qt, 0.0, 30 / 365)[1] == 100.0, "the OVX replica breaks an at-the-money tie at the lowest strike")
# 9 Oct 2026: Databento writes OPRA's no-bid as a BLANK, the free feed as 0. Both are Cboe's zero
# bid and must stop the walk; reading the blank as null let the walk run past the stop and took in
# stray far bids (most of USO's "+0.45" replica residual). A stray bid beyond two blanks must stay out.
_qb = _ovchain(); _qb[(70, "P")] = (0.05, 0.10)
_w0 = datetime(2026, 10, 7, 18, 40, tzinfo=timezone.utc)
_raw = {f"XYZ261106{k}{int(K * 1000):08d}": [(_w0, None if (K in (74, 72) and k == "P") else b_, a_)]
        for (K, k), (b_, a_) in _qb.items()}
_cb = _ovm.chain_at(_raw, _w0, "XYZ")[date(2026, 11, 6)]
_qz = dict(_qb); _qz[(74, "P")] = (0.0, _qz[(74, "P")][1]); _qz[(72, "P")] = (0.0, _qz[(72, "P")][1])
ok(_ovm.cboe_quote(None, 0.05) == (0.0, 0.05) and _ovm.cboe_quote(None, None) == (None, None)
   and _cb[(74.0, "P")] == (0.0, _qb[(74, "P")][1])
   and _ovm.cboe_sigma2(_cb, 0.0, 30 / 365)[3] == _ovm.cboe_sigma2(_qz, 0.0, 30 / 365)[3] == _base[3] - 3,
   "the OVX replica reads OPRA's blank bid as a zero bid: the walk stops there, a stray bid beyond stays out")
ok(_ovm.third_friday(2026, 10) == date(2026, 10, 16) and _ovm.is_monthly(date(2026, 11, 20))
   and not _ovm.is_monthly(date(2026, 10, 23)) and _ovm.third_friday(2027, 3, {date(2027, 3, 19)}) == date(2027, 3, 18),
   "the OVX replica uses third-Friday monthlies only (Thursday when the Friday is a holiday)")
_w = datetime(2026, 10, 7, 18, 40, tzinfo=timezone.utc)
ok(_ovm.minutes_to(date(2026, 10, 16), _w) == 13040 and _ovm.settle_utc(date(2026, 11, 20)).hour == 21,
   "the OVX replica counts minutes to the 16:00 New York settlement, across the clock change")
_s1, _s2 = 0.25 ** 2, 0.27 ** 2
ok(abs(_ovm.blend30(9 * 1440, _s1, 44 * 1440, _s1) - 25) < 1e-9 and _ovm.blend30(34 * 1440, _s1, 62 * 1440, _s2) < 25,
   "the OVX replica's 30-day blend interpolates and extrapolates as Cboe's s3(b)")
_ovsrc = (R / "tools/ovx_replicate.py").read_text()
ok("write" not in re.sub(r"#.*", "", _ovsrc).replace("writes", "") and "get_range" not in _ovsrc and "get_cost" not in _ovsrc,
   "the OVX replica buys nothing and writes nothing (licensed data stays where it is)")

print("\n=== U. THIS RUN ITSELF (3 Nov 2026) ===")
# Judged last, so it covers every check above and every side job started at the top (see the top of this file).
ok((_FRED_CACHE.read_bytes() if _FRED_CACHE.exists() else None) == _FRED_CACHE_BEFORE,
   "this run left data/fred_cache.json as it found it: no check or side job fetched from FRED")

print("\n" + "=" * 56)
print(f"RESULT: {len(fails)} fail, {len(warns)} warn")
for f in fails: print("  FAIL:", f)
for w in warns: print("  WARN:", w)
sys.exit(1 if fails else 0)
