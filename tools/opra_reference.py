#!/usr/bin/env python3
"""OPRA reference quotes (via Databento) at the recorder's OWN minute.

WHY THIS EXISTS
---------------
Every price-gate failure against Bloomberg so far (USO 15 Sep, TSLA 22 Sep) came
from the underlying moving between two snapshots taken minutes apart, and a
terminal session gives one or two matched days at best. OPRA is the consolidated
feed Bloomberg's option quotes come from. Databento sells it historically at
one-minute resolution, so the free feed can be checked against the consolidated
NBBO at the very minute the recorder took its snapshot, on EVERY recorded day,
with no terminal and no time gap. H5f registers what this is expected to show.

It is a REFERENCE, like Bloomberg: raw data stays outside the repository and only
aggregates are printed. Operations only (OPS-AGENT.md): it fetches and compares;
it never searches.

MONEY - read this. New Databento accounts carry a free credit ($125 when this was
written). Every request is priced FIRST with Databento's own get_cost call. The
tool refuses a request over --max-cost (default $0.50) and refuses anything that
would take the running total in the local ledger past LIFETIME_CAP_USD ($120 since 14 Oct 2026),
leaving the rest of the credit as margin. --dry-run spends nothing at all.

KEY: environment variable DATABENTO_API_KEY, or the file ~/.config/volrec/databento.key
(chmod 600). Never inside this repository; the tool refuses one that is.
DATA: ~/Documents/volrec-databento/  (raw CSV, the spend ledger)

USAGE
-----
  python3 tools/opra_reference.py --date 2026-09-22 --dry-run     # what, and (with a key) what it costs
  python3 tools/opra_reference.py --date 2026-09-22               # price it, fetch if under the caps
  python3 tools/opra_reference.py --date 2026-09-22 --compare     # analyse what is on disk; no network
  python3 tools/opra_reference.py --all --dry-run                 # every wide day recorded so far
"""
import argparse
import contextlib
import csv
import math
import os
import re
import statistics as st
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
os.environ.setdefault("FRED_KEY", "use-cache")   # the local cache, as daily.py does; never r=0 by accident

GATEWAY = "https://hist.databento.com/v0"
DATASET = "OPRA.PILLAR"
SCHEMA = "cbbo-1m"                     # consolidated BBO, one-minute; checked live against list_schemas
# The Mac's folder by default. The cloud run (the private volrec-licensed repository's
# workflow, 24 Sep 2026) points this at its own checkout; inside_repo() still refuses
# any path inside THIS repository, whatever the variable says.
DATA_DIR = Path(os.environ.get("VOLREC_DATABENTO_DIR") or Path.home() / "Documents" / "volrec-databento")
KEY_FILE = Path.home() / ".config" / "volrec" / "databento.key"
LEDGER = DATA_DIR / "spend.csv"
# The ONE real ledger (lab/ and the cloud run write it). 16 Oct 2026 bug hunt: the Mac's default folder kept
# its own ledger (17 rows, last 25 Sep), so a local purchase saw none of the cloud's or lab's spend and the
# $120 cap would have allowed ~$118 more. Purchases from the Mac now refuse unless pointed at the real one.
PRIVATE_LEDGER = Path.home() / "Documents" / "volrec-licensed" / "opra" / "spend.csv"
LEDGER_HEADER = ["utc", "date", "symbol", "usd"]
LIFETIME_CAP_USD = 120.0              # $100 until 14 Oct 2026; Gabriel raised it to $120 (lab/ bought ~$79)
DEFAULT_MAX_COST = 0.50
REFUSED_EXIT = 3                       # 3 Dec 2026: the run's exit when any cap refused a request (main() names them)
WINDOW_BEFORE, WINDOW_AFTER = 2, 3     # minutes around the snapshot's median quote time
MATCH_TOLERANCE_S = 120                # a contract with no OPRA record this close is excluded
ATTRIBUTION = "Data provided by Databento (OPRA consolidated NBBO). Aggregates only."
REFETCH = "--refetch" in sys.argv


# ---------------- pure helpers (tested by pressure_test.py, no network) ----------------
def compact(sym):
    """'USO   261016P00119000' or 'USO261016P00119000' -> 'USO261016P00119000'."""
    return "".join(str(sym).split())


def inside_repo(p):
    p = Path(p).expanduser().resolve()
    return p == ROOT or ROOT in p.parents


def columns(header):
    """Locate the fields this needs, by name, so a CSV layout change cannot silently
    mis-read a column (the 18 Sep Bloomberg export taught that)."""
    h = [c.strip() for c in header]
    def first(pred):
        return next((i for i, c in enumerate(h) if pred(c)), None)
    cols = {"symbol": first(lambda c: c == "symbol"),
            "ts": first(lambda c: c == "ts_recv") if "ts_recv" in h else first(lambda c: c == "ts_event"),
            "bid": first(lambda c: c.startswith("bid_px")),
            "ask": first(lambda c: c.startswith("ask_px"))}
    missing = [k for k, v in cols.items() if v is None]
    if missing:
        raise ValueError(f"OPRA CSV lacks {missing}; header was {h}")
    return cols


def price(v):
    """Pretty price or nothing. Databento marks an absent side with an undefined
    sentinel; anything empty, non-numeric or absurd is treated as no quote."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if 0 <= f < 1e7 else None


def parse_ts(s):
    """ISO-8601 (any precision, Z or offset) or epoch nanoseconds -> aware UTC datetime.

    23 Sep 2026: the first version took every digit after the decimal point as the
    fraction, which swallowed the digits of a '+00:00' suffix, lost the zone, and let
    Python read the time as LOCAL - every snapshot minute came out seven hours off.
    The dry run caught it before a request was priced. A string with no zone is UTC
    here, never local time."""
    s = str(s).strip()
    if s.isdigit():                                    # nanoseconds since the epoch
        return datetime.fromtimestamp(int(s) / 1e9, timezone.utc)
    m = re.match(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?)(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})?$", s)
    if not m:
        raise ValueError(f"unparseable timestamp: {s!r}")
    head, frac, tz = m.group(1), (m.group(2) or "")[:6], m.group(3) or "Z"
    tz = "+00:00" if tz == "Z" else (tz if ":" in tz else f"{tz[:3]}:{tz[3:]}")
    return datetime.fromisoformat(f"{head}{'.' + frac if frac else ''}{tz}").astimezone(timezone.utc)


def load_opra(path):
    """{compact symbol: [(ts, bid, ask), ...]} from a Databento CSV."""
    out = {}
    with open(path, newline="") as f:
        rd = csv.reader(f)
        c = columns(next(rd))
        for r in rd:
            if len(r) <= max(c.values()):
                continue
            out.setdefault(compact(r[c["symbol"]]), []).append(
                (parse_ts(r[c["ts"]]), price(r[c["bid"]]), price(r[c["ask"]])))
    return out


def nearest(records, when, tol=MATCH_TOLERANCE_S):
    best = min(records, key=lambda x: abs((x[0] - when).total_seconds()), default=None)
    if best is None or abs((best[0] - when).total_seconds()) > tol:
        return None
    return best


def ledger_rows(path=None):
    """Every ledger row. Refuses (SystemExit) a ledger whose header is not the real one: on 16 Oct a
    headerless ledger was shown to make DictReader take the first purchase as the header, so every cap
    read $0 spent (bug hunt). A missing ledger is empty."""
    path = path or LEDGER
    if not path.exists():
        return []
    with path.open(newline="") as f:
        rd = csv.DictReader(f)
        if rd.fieldnames != LEDGER_HEADER:
            sys.exit(f"Refusing to trust {path}: its header is {rd.fieldnames}, not {LEDGER_HEADER}. "
                     f"Every spending cap would read wrong. Fix the file by hand before buying anything.")
        rows = list(rd)
    # 3 Dec 2026 (Astra, confirmed by Vega): every total skipped a blank amount and added a negative or NaN one, so one
    # bad row moved every cap. Every row must be whole and its amount a finite, non-negative number (8,583 rows of the
    # real ledger on 3 Dec: none failed; 15 were $0, which is allowed). Then (Astra's follow-up, confirmed by Vega): a
    # row with an empty label counted toward the lifetime cap but toward no project's own cap (H7 and H8 sum their own
    # labels), so its label must not be blank either (the real ledger has none).
    bad = [n for n, r in enumerate(rows, start=2)
           if None in r or None in r.values() or _amount(r["usd"]) is None or not r["symbol"].strip()]
    if bad:
        sys.exit(f"Refusing to trust {path}: {len(bad)} row(s), first at line {bad[0]}, are not whole, have no "
                 f"label or carry an amount that is not a finite, non-negative number. Fix the file by hand before "
                 f"buying anything.")
    return rows


def _amount(cell):
    """A ledger cell as dollars, or None when it is blank, not a number, not finite or negative."""
    try:
        x = float(cell)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and x >= 0 else None


def record_spend(date, label, cost, path=None):
    """Append one purchase - the ONLY writer of the ledger (fetch and definitions both use it). Writes the
    header on a new file and forces the row to disk before anything else can fail."""
    path = path or LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(LEDGER_HEADER)
        w.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"), date, label, f"{cost:.6f}"])
        f.flush()
        os.fsync(f.fileno())


def stale_ledger(env=None):
    """True when this run would buy against a ledger other than the real one: the variable is unset
    (the Mac's default folder) while the private repository's ledger exists. Pure, for the tests."""
    env = os.environ if env is None else env
    return not env.get("VOLREC_DATABENTO_DIR") and PRIVATE_LEDGER.exists() and LEDGER != PRIVATE_LEDGER


def write_atomic(path, data):
    """Write the whole file or nothing (16 Oct bug hunt: a kill mid-write left a truncated OPRA file
    that 'already on disk' then kept forever). 3 Dec 2026 (Astra's follow-up, confirmed by Vega): the temporary file
    had a fixed name, the file's own plus .part, so a link planted at that name was written through - into the
    repository, if it pointed there. It is now a new file of its own in the destination's folder, created exclusively
    (never through a link), written through its own descriptor, then moved into place."""
    data = data.encode() if isinstance(data, str) else data
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        raise


def ledger_total():
    return sum(float(r["usd"]) for r in ledger_rows() if r.get("usd"))


def is_money(x):
    """A finite, non-negative int or float that is not a bool. 3 Dec 2026 (Astra, confirmed by Vega): to Python a JSON
    true or false is an int, so a `false` price passed every cap as a free purchase."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0


def price_of(reply):
    """Databento's get_cost reply as dollars. 3 Dec 2026 (Astra, confirmed by Vega): float(reply) read a JSON `false`
    as $0, a free purchase, and crashed on `null`. Then (Astra's follow-up, confirmed by Vega): a reply that is not a
    number came back as NaN, which every cap refused - silently, because the private nightly turns red only on the
    refusals its log check names. A reply that is not a finite, non-negative plain number is a fault in the price
    service, not a price: it stops the run before anything is bought, loud as the old crash, and names only the
    reply's type, never its content (a log is no place for provider data)."""
    if isinstance(reply, bool) or not isinstance(reply, (int, float)):
        sys.exit(f"Databento's price reply was a {type(reply).__name__}, not a number; "
                 f"stopping before buying anything.")
    try:
        cost = float(reply)
    except OverflowError:                  # an int too large for a float
        cost = math.inf
    if not is_money(cost):
        sys.exit("Databento's price reply was not a finite, non-negative number; stopping before buying anything.")
    return cost


def budget_ok(cost, max_cost, spent):
    """(allowed, reason). Pure, so the caps are tested without spending anything. 3 Dec 2026 (Ergo, confirmed by
    Vega): a NaN or negative price, or a NaN ledger total, passed both caps (`nan > cap` is False), so anything
    that is not a finite, non-negative number is refused first - the per-request cap too (Astra, 3 Dec)."""
    if not all(is_money(x) for x in (cost, max_cost, spent)):
        return False, (f"the price ({cost!r}), the per-request cap ({max_cost!r}) or the spend so far ({spent!r}) "
                       f"is not a finite, non-negative number")
    if cost > max_cost:
        return False, f"costs ${cost:.4f}, over the per-request cap ${max_cost:.2f} (--max-cost to raise)"
    if spent + cost > LIFETIME_CAP_USD:
        return False, (f"would take lifetime spend to ${spent + cost:.2f}, past the "
                       f"${LIFETIME_CAP_USD:.0f} cap that keeps the rest of the free credit as margin")
    return True, "within both caps"


# ---------------- the recorder's side ----------------
def recorded(date, symbol):
    rows = []
    for name in ("surface.csv", "surface_wide.csv"):
        p = ROOT / "data" / name
        if p.exists():
            rows += [dict(r, _file=name) for r in csv.DictReader(p.open(newline=""))
                     if r["date"] == date and r["symbol"] == symbol]
    return rows


def snapshot_minute(rows):
    ts = sorted(parse_ts(r["quote_time"]) for r in rows if r.get("quote_time"))
    return ts[len(ts) // 2].replace(second=0, microsecond=0) if ts else None


def wide_days():
    p = ROOT / "data" / "surface_wide.csv"
    if not p.exists():
        return []
    return sorted({(r["date"], r["symbol"]) for r in csv.DictReader(p.open(newline=""))})


# H7 (registered 8 Oct 2026): the monthly legs Cboe's ETF indices use, recorded from 9 Oct to
# data/surface_monthly.csv a minute or two after the main surface. Their OPRA reference is bought
# at THEIR own snapshot minute, into separate files, under a separate cap Gabriel approved
# (about $1). Nothing here changes `recorded`, `fetch`'s default path or anything H5f reads.
H7_END = "2026-11-11"
H7_BUDGET_USD = 1.10
MONTHLY_TAG = "-monthly"                     # suffix on the ledger's symbol for these purchases


def monthly_recorded(date, symbol):
    p = ROOT / "data" / "surface_monthly.csv"
    if not p.exists():
        return []
    return [r for r in csv.DictReader(p.open(newline="")) if r["date"] == date and r["symbol"] == symbol]


def monthly_days():
    p = ROOT / "data" / "surface_monthly.csv"
    if not p.exists():
        return []
    return sorted({(r["date"], r["symbol"]) for r in csv.DictReader(p.open(newline=""))
                   if r["date"] <= H7_END})


def monthly_spent():
    return sum(float(r["usd"]) for r in ledger_rows()
               if r.get("usd") and r.get("symbol", "").endswith(MONTHLY_TAG))


def h7_budget_ok(cost, spent_monthly):
    """(allowed, reason). Pure: H7's own cap, on top of budget_ok's two."""
    if spent_monthly + cost > H7_BUDGET_USD:
        return False, f"would take H7's monthly-leg spend to ${spent_monthly + cost:.2f}, past its ${H7_BUDGET_USD:.2f} cap"
    return True, "within H7's cap"


def request_params(symbol, minute):
    start = minute - timedelta(minutes=WINDOW_BEFORE)
    end = minute + timedelta(minutes=WINDOW_AFTER)
    return {"dataset": DATASET, "schema": SCHEMA, "symbols": f"{symbol}.OPT",
            "stype_in": "parent", "stype_out": "instrument_id",
            "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "end": end.strftime("%Y-%m-%dT%H:%M:%SZ")}


# ---------------- the network side ----------------
def api_key():
    k = os.environ.get("DATABENTO_API_KEY", "").strip()
    if k:
        return k
    if KEY_FILE.exists():
        if inside_repo(KEY_FILE):
            sys.exit("Refusing a Databento key stored inside the repository.")
        return KEY_FILE.read_text().strip()
    return None


class NotYetHistorical(Exception):
    """OPRA is served historically only after a delay; newer data needs a live
    licence. Found 23 Sep 2026: 22 Sep's session was refused with a 403 the
    morning after. The day is skipped and becomes fetchable later. 6 Nov 2026:
    Databento's own data can run hours late too - a 422 past its available end."""


TRANSIENT = (502, 503, 504)            # Databento's gateway; 30 Sep 2026 a 504 failed a whole run
RETRY_WAITS = (5, 20, 60)              # seconds before each retry; then give up loudly
_sleep = __import__("time").sleep      # a seam, so the pressure test retries without waiting


def call(endpoint, data, key, method="post", _fn=None):
    """One Databento request. A gateway timeout or overload is retried three times
    with backoff before the run gives up; a day not served historically yet raises
    NotYetHistorical; any other non-200 stops it at once."""
    import requests
    fn = _fn or (requests.post if method == "post" else requests.get)
    kw = {"data": data} if method == "post" else {"params": data}
    for wait in RETRY_WAITS + (None,):
        try:
            r = fn(f"{GATEWAY}/{endpoint}", auth=(key, ""), timeout=120, **kw)
        except requests.exceptions.ConnectionError as e:
            if wait is None:
                sys.exit(f"Databento {endpoint}: connection failed after retries ({type(e).__name__})")
            print(f"    Databento {endpoint}: connection error, retrying in {wait}s")
            _sleep(wait)
            continue
        if r.status_code in TRANSIENT and wait is not None:
            print(f"    Databento {endpoint} returned {r.status_code}, retrying in {wait}s")
            _sleep(wait)
            continue
        break
    if r.status_code == 403 and "license" in r.text.lower():
        m = re.search(r"after (\d{4}-\d{2}-\d{2}T\d{2}:\d{2})", r.text)
        raise NotYetHistorical(m.group(1) + " UTC" if m else "a recent cutoff")
    # 6 Nov 2026: Databento's data ran ten hours late and the newest day was refused with a 422
    # (case data_start_after_available_end; data_end_... when a window straddles the last minute).
    if r.status_code == 422 and re.search(r'"case"\s*:\s*"data_(?:start|end)_after_available_end"', r.text):
        m = re.search(r'"available_end":"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})', r.text)
        raise NotYetHistorical(m.group(1) + " UTC" if m else "its newest data")
    if r.status_code != 200:
        sys.exit(f"Databento {endpoint} returned {r.status_code}: {r.text[:300]}")
    return r


def fetch(date, symbol, key, max_cost, dry, monthly=False, h8=False):
    rows = monthly_recorded(date, symbol) if monthly else recorded(date, symbol)
    minute = snapshot_minute(rows)
    if not minute:
        print(f"  {symbol} {date}: nothing recorded, nothing to request")
        return
    params = request_params(symbol, minute)
    print(f"  {symbol} {date}: snapshot minute {minute:%H:%M} UTC; request {params['symbols']} "
          f"{SCHEMA} {params['start'][11:16]}-{params['end'][11:16]} UTC")
    # 23 Sep 2026: `--all` re-bought 18 and 21 Sep because nothing checked the disk first.
    # Historical data does not change, so a file already here is never paid for twice.
    stem = f"OPRA_M_{symbol}_{date}" if monthly else f"OPRA_{symbol}_{date}"
    if not dry and not REFETCH and (DATA_DIR / f"{stem}.csv").exists():
        print("    already on disk - skipped, nothing charged (--refetch to buy it again)")
        return
    if not key:
        print("    no key yet - set DATABENTO_API_KEY or ~/.config/volrec/databento.key to price it")
        return
    schemas = call("metadata.list_schemas", {"dataset": DATASET}, key, "get").json()
    if SCHEMA not in schemas:
        sys.exit(f"{DATASET} does not offer {SCHEMA}; it offers {schemas}")
    try:
        cost = price_of(call("metadata.get_cost", params, key).json())
    except NotYetHistorical as e:          # 6 Nov 2026: refused at the price, before any charge
        print(f"    not released yet (Databento has data up to {e}); nothing charged - run again tomorrow")
        return
    spent = ledger_total()
    allowed, why = budget_ok(cost, max_cost, spent)
    if allowed and monthly:
        allowed, why = h7_budget_ok(cost, monthly_spent())
    if allowed and h8:
        allowed, why = h8_budget_ok(cost, h8_spent())
    print(f"    costs ${cost:.4f}; spent so far ${spent:.2f} of the ${LIFETIME_CAP_USD:.0f} cap: {why}")
    if not allowed:          # 3 Dec 2026: main() ends the run with REFUSED_EXIT, so the nightly turns red
        return why
    if dry:
        return
    out = DATA_DIR / f"{stem}.csv"
    if inside_repo(out.parent) or inside_repo(out):    # 3 Dec 2026 (Astra): the folder too - a link named like the
        sys.exit("Refusing to write OPRA data inside the repository.")   # file resolves out, and write_atomic replaces it
    body = dict(params, encoding="csv", compression="none", pretty_px="true",
                pretty_ts="true", map_symbols="true")
    try:
        r = call("timeseries.get_range", body, key)
    except NotYetHistorical as e:
        print(f"    not yet available historically (data after {e} needs a live licence); "
              f"nothing charged - run again tomorrow")
        return
    # The charge happened when the response came back: record it FIRST, so a failure in trimming,
    # decoding or writing below can never leave an unrecorded purchase (16 Oct bug hunt).
    record_spend(date, symbol + (MONTHLY_TAG if monthly else H8_TAG if h8 else ""), cost)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if h8 and h8_trims(date, symbol):
        keep = {compact(x["option_symbol"]) for x in rows}
        write_atomic(out, h8_trim(r.content.decode(), keep))
    else:
        write_atomic(out, r.content)
    print(f"    fetched {len(r.content):,} bytes -> {out}")


# ---------------- are the unmatched contracts listed on OPRA at all? ----------------
def definitions(date, symbol, key, max_cost, dry):
    """Added 23 Sep 2026. On 21 Sep, 13 far out-of-the-money USO puts with no bid had
    no OPRA quote record at all. Either OPRA lists them and the one-minute BBO file
    simply omits a contract with no quote on either side, or the free feed carries
    listings OPRA does not have. Databento's `definition` schema answers it: every
    listed instrument, per day."""
    d0 = datetime.fromisoformat(date).replace(tzinfo=timezone.utc)
    params = {"dataset": DATASET, "schema": "definition", "symbols": f"{symbol}.OPT",
              "stype_in": "parent", "stype_out": "instrument_id",
              "start": d0.strftime("%Y-%m-%dT%H:%M:%SZ"),
              "end": (d0 + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    print(f"  {symbol} {date}: definitions for {symbol}.OPT over the whole day")
    if not key:
        print("    no key"); return
    try:
        cost = price_of(call("metadata.get_cost", params, key).json())
    except NotYetHistorical as e:
        print(f"    not released yet (Databento has data up to {e}); nothing charged"); return
    spent = ledger_total()
    allowed, why = budget_ok(cost, max_cost, spent)
    print(f"    costs ${cost:.4f}; spent so far ${spent:.2f}: {why}")
    if not allowed:          # 3 Dec 2026: main() ends the run with REFUSED_EXIT, so the nightly turns red
        return why
    if dry:
        return
    out = DATA_DIR / f"DEF_{symbol}_{date}.csv"
    if inside_repo(out.parent) or inside_repo(out):   # 3 Dec 2026 (Ergo, confirmed by Vega): fetch() always refused
        sys.exit("Refusing to write OPRA listings inside the repository.")
    try:
        r = call("timeseries.get_range", dict(params, encoding="csv", compression="none",
                                              pretty_px="true", pretty_ts="true", map_symbols="true"), key)
    except NotYetHistorical as e:
        print(f"    not yet available historically (after {e}); nothing charged"); return
    record_spend(date, f"{symbol}-definition", cost)          # header-safe (16 Oct bug hunt)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    write_atomic(out, r.content)
    print(f"    fetched {len(r.content):,} bytes -> {out.name}")


def check_listed(date, symbol):
    """Unmatched recorded contracts: listed on OPRA that day, or not? Aggregates only."""
    q, dfile = DATA_DIR / f"OPRA_{symbol}_{date}.csv", DATA_DIR / f"DEF_{symbol}_{date}.csv"
    if not (q.exists() and dfile.exists()):
        print(f"  {symbol} {date}: need both OPRA_ and DEF_ files"); return
    quoted = set(load_opra(q))
    with dfile.open(newline="") as f:
        rd = csv.reader(f); h = next(rd)
        col = h.index("raw_symbol") if "raw_symbol" in h else h.index("symbol")
        listed = {compact(r[col]) for r in rd if len(r) > col}
    rows = recorded(date, symbol)
    spot = float(rows[0]["spot"])
    absent = [r for r in rows if compact(r["option_symbol"]) not in quoted]
    otm = lambda r: (r["type"] == "P") == (float(r["strike"]) < spot)
    zb = lambda r: not r["bid"] or float(r["bid"]) == 0
    in_def = [r for r in absent if compact(r["option_symbol"]) in listed]
    print(f"  {symbol} {date}: {len(listed):,} {symbol} options listed on OPRA; {len(absent)} recorded "
          f"contracts had no OPRA quote record")
    print(f"    of those: {len(in_def)} ARE listed on OPRA, {len(absent) - len(in_def)} are NOT listed")
    for label, sub in (("listed, no quote record", in_def),
                       ("not listed at all", [r for r in absent if r not in in_def])):
        if sub:
            print(f"    {label:<24} {len(sub):>3}: out of the money {sum(otm(r) for r in sub)}, "
                  f"zero bid on the free feed {sum(zb(r) for r in sub)}, "
                  f"strikes {min(float(r['strike']) for r in sub):g}-{max(float(r['strike']) for r in sub):g}")


# ---------------- the comparison (aggregates only) ----------------
def compare(date, symbol):
    import modelfree
    path = DATA_DIR / f"OPRA_{symbol}_{date}.csv"
    if not path.exists():
        print(f"  {symbol} {date}: no OPRA file yet ({path.name})")
        return None
    opra = load_opra(path)
    rows = recorded(date, symbol)
    spot = float(rows[0]["spot"])
    matched, gaps_s, unmatched = [], [], 0
    for r in rows:
        rec = opra.get(compact(r["option_symbol"]))
        when = parse_ts(r["quote_time"]) if r.get("quote_time") else None
        hit = nearest(rec, when) if rec and when else None
        if not hit:
            unmatched += 1
            continue
        gaps_s.append(abs((hit[0] - when).total_seconds()))
        matched.append((r, hit[1], hit[2]))

    def agree(sub):
        ratio, both0, free0, opra0, n = [], 0, 0, 0, 0
        for r, ob, oa in sub:
            k, t = float(r["strike"]), r["type"]
            if (t == "P") != (k < spot) or oa is None:
                continue
            n += 1
            fb, fa = modelfree._num(r["bid"]) or 0.0, modelfree._num(r["ask"])
            ob = ob or 0.0
            both0 += fb == 0 and ob == 0
            free0 += fb == 0 and ob > 0
            opra0 += fb > 0 and ob == 0
            if fa is not None and oa > ob:
                ratio.append(abs((fb + fa) / 2 - (ob + oa) / 2) / (oa - ob))
        return n, (st.median(ratio) if ratio else None), both0, free0, opra0

    band = [m for m in matched if m[0]["_file"] == "surface.csv"]
    wing = [m for m in matched if m[0]["_file"] == "surface_wide.csv"]
    print(f"  {symbol} {date}: {len(matched)} contracts matched within {MATCH_TOLERANCE_S}s "
          f"(median {st.median(gaps_s) if gaps_s else 0:.0f}s apart), {unmatched} unmatched")
    for label, sub in (("band +/-30%", band),
                       ("put wing", [m for m in wing if float(m[0]["strike"]) < spot]),
                       ("call wing", [m for m in wing if float(m[0]["strike"]) > spot])):
        n, med, b0, f0, o0 = agree(sub)
        print(f"    {label:<12} n={n:<4} mid gap {'n/a' if med is None else f'{med:.2f}'} of the OPRA "
              f"spread; zero bid on both {b0}, free only {f0}, OPRA only {o0}")

    # The lift from OPRA's own prices on the recorder's own strikes and legs.
    def as_rows(sub, use_opra):
        out = []
        for r, ob, oa in sub:
            if use_opra:
                if oa is None:
                    continue
                q = dict(r, bid=str(ob or 0.0), ask=str(oa), mid=str(((ob or 0.0) + oa) / 2))
            else:
                q = r
            out.append(q)
        return out
    r_ = modelfree.risk_free()
    lifts = {}
    for who, use in (("free", False), ("OPRA", True)):
        inner, outer = as_rows(band, use), as_rows(wing, use)
        vals = []
        for mode in (False, True, "skip"):
            a, b = modelfree.model_free_30d(inner, r_, mode), modelfree.model_free_30d(inner + outer, r_, mode)
            vals.append(b[0] - a[0] if a and b else None)
        lifts[who] = vals
        print(f"    lift, {who:<5} as registered {vals[0]:+.2f}   Cboe rule {vals[1]:+.2f}   skip {vals[2]:+.2f}"
              if None not in vals else f"    lift, {who}: too thin")
    return lifts


# H8 (BUILDING, not registered; scope B, Gabriel 10 Oct 2026, "sub $10 is fine", then "if we need to
# increase the budget then that's fine"): the main surface's own contracts, all eight funds, every
# trading day from 9 Oct 2026 (calibration bought by hand up to 8 Oct) through the test window's end.
# Same files and minute as `recorded`/`fetch` - a USO or TSLA day the --all pass already bought is
# never bought twice - with its own cap and ledger tag, on top of budget_ok's two.
H8_FUNDS = ("SPY", "QQQ", "IWM", "GLD", "USO", "TSLA", "NVDA", "AAPL")
H8_FROM, H8_END = "2026-10-09", "2027-01-29"
H8_BUDGET_USD = 15.00
H8_TAG = "-h8"


def h8_days():
    p = ROOT / "data" / "surface.csv"
    if not p.exists():
        return []
    return sorted({(r["date"], r["symbol"]) for r in csv.DictReader(p.open(newline=""))
                   if r["symbol"] in H8_FUNDS and H8_FROM <= r["date"] <= H8_END})


def h8_spent():
    return sum(float(r["usd"]) for r in ledger_rows()
               if r.get("usd") and r.get("symbol", "").endswith(H8_TAG))


H8_FULL_CHAIN = ("USO", "GLD", "TSLA")      # H5f, H7 and the exploratory replica read whole chains to 11 Nov


def h8_trim(text, keep):
    """Only the rows for `keep` (compact OSI symbols), header first, everything else byte for byte.
    A full SPY day is ~8.5 MB and H8 reads ~5% of it (the recorded band); trimmed, the private repo
    stays small enough to clone on every run. Blank bids and every other field are left untouched."""
    lines = text.splitlines(keepends=True)
    if not lines:
        return text
    c = columns(next(csv.reader([lines[0]])))
    out = [lines[0]]
    for ln in lines[1:]:
        r = next(csv.reader([ln]), [])
        if len(r) > c["symbol"] and compact(r[c["symbol"]]) in keep:
            out.append(ln)
    return "".join(out)


def h8_trims(date, symbol):
    """Trim this H8 purchase? Not the full-chain funds while their registered windows run."""
    return symbol not in H8_FULL_CHAIN or date > H7_END


def h8_budget_ok(cost, spent_h8):
    """(allowed, reason). Pure: H8's own cap, on top of budget_ok's two."""
    if spent_h8 + cost > H8_BUDGET_USD:
        return False, f"would take H8's spend to ${spent_h8 + cost:.2f}, past its ${H8_BUDGET_USD:.2f} cap"
    return True, "within H8's cap"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--date", help="YYYY-MM-DD")
    g.add_argument("--all", action="store_true", help="every (date, symbol) with wide data")
    g.add_argument("--monthly", action="store_true",
                   help="H7: every (date, symbol) in surface_monthly.csv up to 11 Nov, at its own minute")
    g.add_argument("--h8", action="store_true",
                   help="H8: every (date, fund) in surface.csv for the eight funds, 9 Oct 2026 - 29 Jan 2027")
    ap.add_argument("--symbols", nargs="+", default=["USO", "TSLA"])
    ap.add_argument("--dry-run", action="store_true", help="show and price the requests; spend nothing")
    ap.add_argument("--compare", action="store_true", help="analyse files already on disk; no network")
    ap.add_argument("--definitions", action="store_true",
                    help="fetch OPRA's listing for the day and say whether unmatched contracts exist on it")
    ap.add_argument("--max-cost", type=float, default=DEFAULT_MAX_COST, help="per-request cap, USD")
    ap.add_argument("--refetch", action="store_true", help="buy a day again even if its file is on disk")
    a = ap.parse_args()
    # 3 Dec 2026 (Astra's follow-up, confirmed by Vega): --definitions was checked before --compare, so a run asked
    # only to read the files on disk (--compare) bought listings when --definitions came with it. A compare-only run
    # never buys.
    if a.compare and a.definitions:
        ap.error("--compare reads only what is on disk and --definitions buys listings; run them separately")

    pairs = ([(d, s) for d, s in wide_days() if s in a.symbols] if a.all
             else [(d, s) for d, s in monthly_days() if s in a.symbols] if a.monthly
             else h8_days() if a.h8
             else [(a.date, s) for s in a.symbols])
    print(f"OPRA reference ({DATASET}, {SCHEMA}) - {'compare' if a.compare else 'dry run' if a.dry_run else 'fetch'}\n")
    if not a.compare and not a.dry_run and stale_ledger():
        sys.exit(f"Refusing to buy: this run's ledger is {LEDGER}, but the real one is {PRIVATE_LEDGER} "
                 f"(every cloud and side-project purchase is there). Pull that repository, then run with "
                 f"VOLREC_DATABENTO_DIR={PRIVATE_LEDGER.parent}. Pricing (--dry-run) still works.")
    refused = []             # every request a cap refused this run: "SYMBOL DATE: the cap's reason"
    if a.definitions:
        key = api_key()
        for d, s in pairs:
            if not a.dry_run and (DATA_DIR / f"DEF_{s}_{d}.csv").exists():
                print(f"  {s} {d}: definitions already on disk")
            else:
                why = definitions(d, s, key, a.max_cost, a.dry_run)
                if why:
                    refused.append(f"{s} {d} (listings): {why}")
            if not a.dry_run:
                check_listed(d, s)
    elif a.compare:
        for d, s in pairs:
            compare(d, s)
    else:
        key = api_key()
        for d, s in pairs:
            why = fetch(d, s, key, a.max_cost, a.dry_run, monthly=a.monthly, h8=a.h8)
            if why:
                refused.append(f"{s} {d}: {why}")
    print(f"\n{ATTRIBUTION}")
    # 3 Dec 2026 (Gabriel's yes): a request a cap refused ended the run with exit 0, so the private nightly - red only
    # on the refusals its log check names - stayed green on H7's and H8's caps and on a cap that is not a number. Every
    # refusal now ends the run with REFUSED_EXIT, after every request the caps allow has been made. A dry run a cap
    # would refuse ends the same way, as the nightly's log check already fails a priced-only run. Its summary says what
    # it priced against, nothing more: a real run skips the days already on disk (Astra's review, 3 Dec 2026).
    if refused:
        priced = " (priced only, against this run's ledger; a real run skips days already on disk)" if a.dry_run else ""
        print(f"\nREFUSED by a cap{priced}: "
              f"{len(refused)} request(s), nothing bought for them; exit {REFUSED_EXIT}, so the run turns red")
        for r in refused:
            print(f"  {r}")
        return REFUSED_EXIT
    return 0


if __name__ == "__main__":
    sys.exit(main())
