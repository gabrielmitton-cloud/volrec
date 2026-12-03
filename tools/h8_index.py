#!/usr/bin/env python3
"""H8's choice 6: a secondary, DESCRIPTIVE reading - no bar, no test, never part of H8's verdict.

Decided 4 Nov 2026 (H8-DRAFT.md, item 6; Gabriel approved it that day). Built 5 Nov 2026 and tested only on
SYNTHETIC files (tools/test_h8_index.py). It reads H8's index files only after the window has closed.

For each fund with a Cboe index built on options, both feeds' estimates at the snapshot minute against Cboe's
own index at that minute:
  free, OPRA  h8_quotes.day_pair's S0s and S1s: the same contracts, the free snapshot as recorded and OPRA's
              quote at opra_reference.snapshot_minute (matched within 120 s), through the registered
              estimator - H8's own fund-days, from h8_quotes.fund_days;
  I(T)        the timing plan's rule, read by its reader (tools/index_timing.py: seal, file inventory, bar
              parser and index_at): the close of the last one-second bar whose second has ended by T, from
              T's New York trading day, at or after 09:31 there, at most 60 s old, and a finite number;
              otherwise the fund-day is not measured, never filled, and listed with its reason.
Pairs: USO/OVX, GLD/GVZ, AAPL/VXAPL (built on the same fund's or stock's options); SPY/VIX, QQQ/VXN, IWM/RVX
(built on SPX, NDX and RUT options, so the index-versus-fund difference is part of any gap). TSLA and NVDA
have no Cboe index. A fund-day counts only when both feeds' estimates and I(T) are there and finite, so the two
columns cover the same days; every window trading day (panel_health's calendar) is accounted for, once per
fund. Per fund: mean and mean absolute (estimate - index), free and OPRA side by side.

Caveat: this project's estimator (weekly expiries, a +/-30% band, whole-day time) is not Cboe's, so a gap here
mixes method with data; H8's free-versus-OPRA test stays the only clean data comparison.

2 Dec 2026 (the outside review, Astra): the gate reads New York's date, not the host's (a UTC runner is a day
ahead from 19:00 there); the rate must be the frozen 3.91% before anything is opened (h8_quotes.frozen_rate);
only window trading days are read - the sealed inventory is still checked over every file, but a pilot day's
file is never parsed and a pilot day's fund-day never opened; a day inside the window's span that is not a
trading day (25 Dec) is ignored, not measured or listed; two fund-days for one fund and day are refused; and a
folder with no index file for a window day is refused rather than reported.

Reads only H8's own folder (VOLREC_DBIX_H8_DIR, default ~/Documents/volrec-licensed/dbix-h8), never the timing
plan's sealed one. Each file is sealed as it is bought (sealed_readme, below, is the buyer's side of the seal):
its sha256 must match the seal in that folder's README.md before it is read, and every day file the seal
lists must be there. Prints aggregates only - counts, means and the dates of days not measured - never an
index value or an estimate.

  VOLREC_DATABENTO_DIR=~/Documents/volrec-licensed/opra python tools/h8_index.py    # refuses until 30 Jan 2027
"""
import hashlib
import os
import statistics as st
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
os.environ["FRED_KEY"] = "use-cache"              # cache only, as H8's documented run and the timing reader take it

import h8_quotes as h8q                            # noqa: E402
import index_timing as it                          # noqa: E402
import modelfree                                   # noqa: E402,F401  the rate's source, read through h8q.frozen_rate
import opra_reference as ore                       # noqa: E402

H8_DIR = Path(os.environ.get("VOLREC_DBIX_H8_DIR") or Path.home() / "Documents" / "volrec-licensed" / "dbix-h8")
PAIRS = {"USO": "OVX", "GLD": "GVZ", "AAPL": "VXAPL", "SPY": "VIX", "QQQ": "VXN", "IWM": "RVX"}
INDICES = tuple(PAIRS.values())
WINDOW = h8q.WINDOW                                # H8's window, its one copy (7 Dec 2026 - 29 Jan 2027 since 2 Dec)
in_window, window_days = h8q.in_window, h8q.window_days   # the private buyer reads window_days() from here
SEAL = "## Seal (sha256)"
CREDIT = ("Data provided by Databento (OPRA consolidated NBBO; Core Indices). Index values: Cboe Global Markets. "
          "Aggregates only.")


# ---------------- the seal, written as each file is bought (the private buyer calls this) ----------------
def sealed_readme(text, name, raw):
    """The README with one more seal line, `    <sha256>  <name>`, at the end of its seal block, which must be
    its last section (index_timing.seal stops at the next heading). A name already sealed is refused: a file
    is sealed once, under the hash it was bought with."""
    if SEAL not in text:
        raise SystemExit("README.md has no seal block: nothing sealed")
    if any(ln.startswith("#") for ln in text.split(SEAL, 1)[1].splitlines()):
        raise SystemExit("README.md's seal block is not its last section: nothing sealed")
    if not name or name != name.strip() or "\n" in name:
        raise SystemExit(f"{name!r} is not a file name: nothing sealed")
    try:
        have = it.seal(text)
    except SystemExit:                              # an empty block, before the first purchase
        have = {}
    if name in have:
        raise SystemExit(f"{name} is already sealed: not sealed again")
    return text + ("" if text.endswith("\n") else "\n") + f"    {hashlib.sha256(raw).hexdigest()}  {name}\n"


# ---------------- H8's index files ----------------
def load_days(folder):
    """{day: {index: [(ts_event, close)]}} for the six indices and H8's window trading days, from H8's own sealed
    folder only. The seal's inventory is checked over every file (it.day_files), but only a window day's file is
    parsed (2 Dec 2026, Astra): a pilot day's bars are never read, so they cannot change the reading - though a
    missing or unsealed day file anywhere in the inventory, a pilot day's included, still stops it (corrected 2 Dec
    2026, beside the original wording 'can neither change nor stop the reading', after the follow-up review)."""
    folder = Path(folder)
    if folder.resolve() == it.DBIX_DIR.resolve():
        raise SystemExit("h8_index: that is the timing plan's sealed folder; H8 reads only its own - nothing was read")
    sealed = it.seal((folder / "README.md").read_text())
    return {day: it.bars(p, sealed, indices=INDICES) for day, p in it.day_files(folder, sealed).items()
            if in_window(day)}


def readings(r):
    """[{"day", "fund", "index", "T", "free", "opra"}]: every window fund-day H8 itself reads, for the six funds. The
    window's days are chosen before anything of a day is opened (2 Dec 2026, Astra), as h8_quotes' reading does."""
    return [{"day": day, "fund": sym, "index": ix, "T": got["T"], "free": got["S0s"], "opra": got["S1s"]}
            for sym, ix in PAIRS.items() for day, got in h8q.fund_days(sym, r, keep=in_window)]


# ---------------- the reading ----------------
def measure(readings, days, calendar=None):
    """-> {fund: {"index", "rows": [(free - I, OPRA - I)], "missing": [(day, why)], "uncovered": [day]}}, over
    H8's trading-day calendar only (window_days, or `calendar`). Every calendar day is accounted for exactly once
    per fund: measured, not measured with its reason, or not covered. A day off the calendar - a pilot day, or
    25 Dec inside the span - is ignored (2 Dec 2026, Astra); two fund-days for one fund and day are refused. A day
    whose estimates cannot be compared is named by h8_quotes' one rule, estimate_problem: each feed whose estimate is
    absent or not a finite number (2 Dec 2026, the follow-up review) - on a day with no index file too, where both
    reasons are named (2 Dec 2026, night: before, the missing file hid the estimate's reason)."""
    expected = set(window_days() if calendar is None else calendar)
    out = {f: {"index": ix, "rows": [], "missing": [], "uncovered": []} for f, ix in PAIRS.items()}
    seen = set()
    for x in readings:
        if x["day"] not in expected:
            continue
        if (x["fund"], x["day"]) in seen:
            raise SystemExit(f"h8_index: {x['fund']} has two fund-days for {x['day']}; nothing was reported.")
        g = out[x["fund"]]
        seen.add((x["fund"], x["day"]))
        why = h8q.estimate_problem(x["free"], x["opra"])
        if x["day"] not in days:
            if why:    # both reasons named, the day still counted once (2 Dec 2026, night: Ergo, confirmed here)
                g["missing"].append((x["day"], f"{why}, and no index file for the day"))
            else:
                g["uncovered"].append(x["day"])
            continue
        if why:
            g["missing"].append((x["day"], why))
            continue
        series = days[x["day"]].get(x["index"])
        if not series:
            g["missing"].append((x["day"], f"the day's file has no {x['index']} bar"))
            continue
        I, why = it.index_at(series, x["T"])
        if I is None:
            g["missing"].append((x["day"], why))
            continue
        g["rows"].append((x["free"] - I, x["opra"] - I))
    for f, g in out.items():
        for day in sorted(expected):
            if (f, day) not in seen:
                g["missing"].append((day, "no fund-day from H8's files" if day in days else
                                     "neither a fund-day from H8's files nor an index file"))
    return out


def summary(g):
    """{"n", "free": (mean, mean absolute), "opra": (mean, mean absolute)} of estimate - index."""
    def two(xs):
        return (st.mean(xs), st.mean(abs(v) for v in xs)) if xs else (float("nan"), float("nan"))
    return {"n": len(g["rows"]), "free": two([a for a, _ in g["rows"]]), "opra": two([b for _, b in g["rows"]])}


def report(groups):
    lines = []
    for f, g in groups.items():
        s = summary(g)
        head = f"  {f:4s} / {g['index']:5s} {s['n']:3d} days"
        lines.append(head + ("   no measured day" if not s["n"] else
                             f"   free - index: mean {s['free'][0]:+.3f}, mean |.| {s['free'][1]:.3f}"
                             f"   OPRA - index: mean {s['opra'][0]:+.3f}, mean |.| {s['opra'][1]:.3f}"))
        why = {}
        for day, w in g["missing"]:
            why.setdefault(w, []).append(day)
        for w, ds in sorted(why.items()):
            lines.append(f"      not measured ({w}): {len(ds)} - {', '.join(sorted(ds))}")
        if g["uncovered"]:
            lines.append(f"      no index file for the day: {len(g['uncovered'])} - {', '.join(sorted(g['uncovered']))}")
    lines.append("  TSLA, NVDA: no Cboe index - not part of this reading.")
    return "\n".join(lines)


def main(argv=(), today=None):
    today = today or datetime.now(h8q.NY).date()     # New York's date, as h8_quotes' gate (2 Dec 2026, Astra)
    if today.isoformat() <= WINDOW[1]:
        raise SystemExit(f"h8_index: H8's index files are read only after the window closes ({WINDOW[1]}); "
                         "nothing was read.")
    r = h8q.frozen_rate("h8_index")
    days = load_days(H8_DIR)
    if not days:
        raise SystemExit("h8_index: no sealed index file for a day of H8's window; nothing to report.")
    groups = measure(readings(r), days)
    print(f"H8 choice 6 - a secondary, DESCRIPTIVE reading; no bar, no test, never part of H8's verdict.\n"
          f"Window {WINDOW[0]} to {WINDOW[1]}; index files {min(days)} to {max(days)} ({len(days)}). Estimate - "
          "index at the snapshot minute, in volatility points; this project's estimator is not Cboe's, so a gap "
          "mixes method with data.\n")
    print(report(groups))
    print(f"\n{CREDIT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
