#!/usr/bin/env python3
"""Write a registered verdict into the record, in fixed wording, when it comes due.

WHY THIS EXISTS (24 Sep 2026)
-----------------------------
Three verdicts fall due while nobody may be at a keyboard: H5f at its five-OPRA-day
minimum (~25 Sep), H5e's first verdict at ten counted days (~7 Oct) and H5e's final
reading over 23 Sep - 11 Nov (~12 Nov). The private volrec-licensed repository's
workflow runs this every weekday evening. Gabriel chose FIXED wording over a model
writing prose: the frozen scripts compute, this copies their numbers into a template,
and nothing here exercises judgement.

WHAT IT MAY DO, AND NOTHING ELSE
--------------------------------
- run tools/h5f_pooled.py (frozen 23 Sep, before days 4-5; the pressure test pins its
  hash) and modelfree.py --wide, both with FRED_KEY=use-cache;
- append a verdict block to the END of the H5 file's "## Result" section, append a
  note to its **Status:** line, and replace that hypothesis's row in HANDOFF's current
  state table;
- skip a verdict whose block already exists (a Mac task or a session may have written
  it first), and refuse any verdict below its registered minimum;
- from 30 Jan 2027 (11 Dec 2026), run tools/h8_quotes.py --window and copy its output
  whole into the H8 file's Result, note it on that file's Status line and replace H8's
  HANDOFF row with the reading's own headline (H8's registration, item 9).
It never touches a threshold, the registration text, the adjustment log or the site.

USAGE
-----
  python3 tools/record_verdict.py --dry-run            # what is due; write nothing
  python3 tools/record_verdict.py --preview            # render every block even if not due; write nothing
  python3 tools/record_verdict.py --summary out.txt    # write what is due; summary for the issue
"""
import argparse
import hashlib
import math
import os
import re
import statistics as st
import subprocess
import sys
from collections import namedtuple
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import panel_health as _ph                          # noqa: E402  (stdlib only: the one holiday list)

# 16 Oct 2026 (verdict-code review, Gabriel approved): the writer REFUSES - never guesses - when
# (1) its verdict disagrees with the reader's own full-precision verdict, (2) the risk-free rate is not the
# frozen one, or (3) an expected trading day is missing from the reader's rows. Refusing only ever makes the
# writer more careful; no bar, window or verdict rule changes.
FROZEN_RATE_PCT = 3.910                              # tools/seed_frozen_rate.py: DGS1MO 3.91 (10 Sep 2026)
H5 = ROOT / "hypotheses" / "2026-09-19-h5-wing-quote-quality.md"
HANDOFF = ROOT / "HANDOFF.md"
DB_CREDIT = "*Data provided by Databento (OPRA consolidated NBBO). Aggregates only.*"

H5F_MIN_DAYS = 5
H5E_START, H5E_END = "2026-09-23", "2026-11-11"
H5E_MIN_DAYS, H5E_BAR = 10, 0.5
H5E_FIRST_DUE, H5E_FINAL_DUE = "2026-10-07", "2026-11-12"
MARK_H5F = "**H5f, read "
MARK_H5E_FIRST = "**H5e, first verdict"
MARK_H5E_FINAL = "**H5e, FINAL reading"
# H7 (registered 8 Oct 2026): read once over 9 Oct - 11 Nov, from tools/h7_reader.py.
H7 = ROOT / "hypotheses" / "2026-10-08-h7-free-feed-cboe-replica.md"
H7_DUE, H7_MIN_DAYS, H7_BAR_A, H7_BAR_B = "2026-11-12", 10, 0.25, 0.30
H7_START_DAY, H7_END_DAY = "2026-10-09", "2026-11-11"     # tools/h7_reader.py's window (checked by the pressure test)
MARK_H7 = "**H7, reading over 9 Oct - 11 Nov 2026"
# The final readings (H5e FINAL, H7) are written once and never rewritten, so they wait until every
# day in their window has its data (9 Oct 2026): Databento serves day D's OPRA about a day later and
# Cboe's closes can lag a day or two, while this workflow also runs at 03:05 UTC on 12 Nov itself.
# From COMPLETE_BY they are written with whatever is in, and the missing days are named in the block.
COMPLETE_BY = "2026-11-19"
# H8 (registered 4 Dec 2026, OSF https://osf.io/nzshu): read once, after its window, by `tools/h8_quotes.py --window`.
# Its registration, item 9: the output is "copied into Result verbatim: by a path in tools/record_verdict.py, added and
# tested before 29 Jan 2027, that imports this reading, never retypes it and changes no definition here". This is that
# path (11 Dec 2026). It computes nothing: the reading enforces its own date, rate and wait for files (READ_BY); this
# copies its output whole and refuses it unless it agrees with itself, with the reading's window, funds and bound
# (imported from h8_quotes, never retyped), with the frozen rate, and with the files pinned at registration (item 11).
H8 = ROOT / "hypotheses" / "2026-12-04-h8-free-feed-vs-opra-quotes.md"
MARK_H8 = "**H8, the registered reading over 7 Dec 2026 - 29 Jan 2027"
H8_PINNED = ("tools/h8_quotes.py", "tools/h8_index.py")
NY = ZoneInfo("America/New_York")


def run(args):
    env = dict(os.environ, FRED_KEY="use-cache")
    p = subprocess.run([sys.executable] + args, cwd=ROOT, env=env, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"{' '.join(args)} failed ({p.returncode}):\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")
    return p.stdout


# ---------------- parsers (pure; the pressure test feeds them known text) ----------------
def parse_h5f(out):
    """tools/h5f_pooled.py's output -> dict. Raises if a line it needs is missing."""
    g = lambda pat: re.search(pat, out, re.M)                                  # noqa: E731
    days = g(r"^days with OPRA data: (\d+) (\[.*\])")
    a = g(r"^H5f-a\s+pooled median ([\d.]+) of the OPRA spread \(bar 0\.5\) -> (HOLDS|FAILS)")
    a2 = g(r"both feeds bid, n=(\d+), median ([\d.]+)")
    wc = g(r"^wing contracts: (\d+) with a spread; (\d+) wide rows unmatched")
    b = g(r"^H5f-b\s+free no-bid -> OPRA no-bid (\d+) of (\d+) = ([\d.]+)% \(bar 80%\) -> (HOLDS|FAILS); OPRA-only no-bid (\d+)")
    c = g(r"^H5f-c\s+OPRA inflation positive on every zero-bid day: (True|False); median per-day gap ([\d.]+)% \(i\); "
          r"median OPRA ([+-][\d.]+) vs median free ([+-][\d.]+) = ([\d.]+)% \(ii\); bar 25%")
    cv = g(r"-> \(i\) (HOLDS|FAILS), \(ii\) (HOLDS|FAILS)")
    stale = g(r"^(Stated beside any verdict:.*)$")
    if not all((days, a, wc, b)):
        raise ValueError("h5f_pooled output not recognised")
    perday = re.findall(r"^\s+(\d{4}-\d{2}-\d{2}) (\w+): inflation free ([+-][\d.]+)\s+OPRA ([+-][\d.]+)\s+gap ([\d.]+)%", out, re.M)
    return {
        "days": int(days.group(1)), "day_list": days.group(2),
        "a": float(a.group(1)), "a_v": a.group(2),
        "a2_n": int(a2.group(1)) if a2 else None, "a2": float(a2.group(2)) if a2 else None,
        "n": int(wc.group(1)), "unmatched": int(wc.group(2)),
        "b_x": int(b.group(1)), "b_y": int(b.group(2)), "b_p": float(b.group(3)), "b_v": b.group(4), "b_o": int(b.group(5)),
        "c": ({"pos": c.group(1) == "True", "i": float(c.group(2)), "mo": c.group(3), "mf": c.group(4),
               "ii": float(c.group(5)), "vi": cv.group(1), "vii": cv.group(2)} if c and cv else None),
        "perday": perday,
        "stale": stale.group(1) if stale else "",
    }


def parse_h5e(out):
    """modelfree.py --wide's H5e block -> (rows, risk-free line). A row is
    (date, ovx, reg_gap, skip_gap, counted) for dates with an OVX close."""
    i = out.find("-- H5e:")
    if i < 0:
        raise ValueError("no H5e block in modelfree output")
    rows = []
    for line in out[i:].splitlines()[2:]:
        m = re.match(r"\s+(\d{4}-\d{2}-\d{2})\s+([\d.]+)\s+([\d.]+)\s+([+-][\d.]+)\s+([\d.]+)\s+([+-][\d.]+)\s+(yes|no)", line)
        if m:
            rows.append((m.group(1), float(m.group(2)), float(m.group(4)), float(m.group(6)), m.group(7) == "yes"))
        elif not re.match(r"\s+\d{4}-\d{2}-\d{2}", line):
            break
    rf = re.search(r"risk-free \(DGS1MO\): ([\d.]+)%", out)
    na = re.findall(r"^\s+(\d{4}-\d{2}-\d{2})\s+n/a", out[i:], re.M)
    return rows, (rf.group(1) if rf else "?"), na


def dropped_days(out):
    """Days modelfree prints as dropped (recorded after the close; panel_health.AFTER_CLOSE_DAYS)."""
    return re.findall(r"^\s+(\d{4}-\d{2}-\d{2})\s+dropped - ", out, re.M)


def h5e_score(rows, first=H5E_START, last=None):
    judged = [r for r in rows if r[4] and r[0] >= first and (last is None or r[0] <= last)]
    if not judged:
        return None
    n = len(judged)
    mae = sum(abs(r[3]) for r in judged) / n
    closer = sum(abs(r[3]) < abs(r[2]) for r in judged)
    under, majority = mae < H5E_BAR, closer > n / 2
    return {"n": n, "mae": mae, "closer": closer, "under": under, "majority": majority,
            "holds": under and majority, "days": judged,
            "near": round(abs(mae - H5E_BAR), 6) <= 0.05 or abs(closer - n / 2) <= 1}


# Rounding budget for the cross-check (7 Oct 2026). The parser re-scores from the per-day gaps
# modelfree PRINTS at 2 decimals (each off by <= 0.005, so their mean is too), and modelfree's
# own mean is printed at 2 decimals (<= 0.005 more): two honest readings can differ by 0.010.
# The first limit, 0.006, was tighter than that and refused the real first verdict on 7 Oct
# (parser 0.894 from rounded gaps, modelfree 0.90 from full precision).
MAE_ROUNDING = 0.0105


def crosscheck(out, sc):
    """None when modelfree's printed tally agrees with this parser's score; else the reason.
    On agreement the written mean becomes modelfree's own (full-precision) figure."""
    m = re.search(r"mean \|gap\| ([\d.]+) against 0\.5 .*closer than registered on (\d+) of (\d+) days", out)
    if not m:
        return "modelfree printed no H5e tally"
    mf = float(m.group(1))
    if abs(mf - sc["mae"]) > MAE_ROUNDING or int(m.group(2)) != sc["closer"] or int(m.group(3)) != sc["n"]:
        return m.group(0)
    if (mf < H5E_BAR) != sc["under"]:
        return f"{m.group(0)} - rounding straddles the bar; read it by hand"
    own = re.search(r"mean \|gap\| [\d.]+ against 0\.5 \((under|OVER)\); closer than registered on \d+ of \d+ days "
                    r"\((majority|NOT a majority)\)", out)
    if not own:
        return "modelfree printed no full-precision judgement (under/OVER, majority) to check against"
    if (own.group(1) == "under") != sc["under"] or (own.group(2) == "majority") != sc["majority"]:
        return (f"{m.group(0)} - modelfree's own full-precision judgement differs from this parser's "
                f"(rounding at the bar); read it by hand")
    sc["mae"] = mf
    sc["near"] = round(abs(mf - H5E_BAR), 6) <= 0.05 or abs(sc["closer"] - sc["n"] / 2) <= 1
    return None


# ---------------- the fixed wording ----------------
def block_h5f(v, today):
    a_on = round(abs(v["a"] - 0.5), 6) <= 0.02
    lines = [f"{MARK_H5F}{today:%-d %B %Y} at its five-day minimum** - written by the cloud workflow "
             f"(`tools/record_verdict.py`) from `tools/h5f_pooled.py`, frozen 23 Sep before days 4-5 "
             f"existed; numbers copied from its output, wording fixed in advance.", ""]
    s = (f"- **H5f-a {v['a_v']}:** pooled median {v['a']:.3f} of the OPRA spread over {v['n']} wing "
         f"contracts (bar 0.5).")
    if v["a2"] is not None:
        s += f" Descriptive: {v['a2']:.3f} on the {v['a2_n']} contracts both feeds bid."
    if a_on:
        s += (" **It sits ON the bar:** the result turns on TSLA's one-tick markets, where a one-cent "
              "difference is a whole spread (on 3 and on 4 days it was exactly 0.500).")
    lines.append(s)
    lines.append(f"- **H5f-b {v['b_v']}:** where the free feed shows no bid, OPRA shows none on {v['b_x']} "
                 f"of {v['b_y']} matched wing contracts ({v['b_p']:.1f}%; bar 80%). OPRA-only no-bid: {v['b_o']}.")
    c = v["c"]
    if c:
        per = "; ".join(f"{d} {s_} free {f} / OPRA {o}" for d, s_, f, o, _ in v["perday"])
        verdict = c["vi"] if c["vi"] == c["vii"] else "UNSETTLED"
        s = (f"- **H5f-c {verdict}:** OPRA's inflation is positive on every zero-bid day: {c['pos']}; "
             f"median per-day gap {c['i']:.1f}% (reading i), medians compared {c['ii']:.1f}% (reading ii); "
             f"bar 25%. Per day: {per}.")
        if c["vi"] != c["vii"]:
            s += " **The two readings disagree: Gabriel decides; the workflow does not choose.**"
        lines.append(s)
    else:
        lines.append("- **H5f-c:** no underlying-day with free-feed zero bids in its wings; not scored.")
    lines.append(f"- {v['stale']}")
    lines.append(f"- Days: {v['day_list']}. {v['unmatched']} wide rows unmatched, excluded by the rule.")
    lines += ["", DB_CREDIT]
    return "\n".join(lines)


def block_h5e(sc, rf, na, today, final, first_verdict=None, dropped=()):
    if final:
        head = (f"{MARK_H5E_FINAL} over 23 Sep - 11 Nov 2026, read {today:%-d %B %Y}** - the reading "
                f"the write-up uses; written by the cloud workflow (`tools/record_verdict.py`), "
                f"numbers from `modelfree.py --wide`, wording fixed in advance.")
    else:
        head = (f"{MARK_H5E_FIRST} at its ten-day minimum, read {today:%-d %B %Y}** - written by the "
                f"cloud workflow (`tools/record_verdict.py`), numbers from `modelfree.py --wide`, "
                f"wording fixed in advance.")
    why = [] if sc["holds"] else ([] if sc["under"] else ["the mean gap is not under 0.5"]) + \
        ([] if sc["majority"] else ["skip-only is not closer on a majority of days"])
    lines = [head, "",
             f"- **{'HOLDS' if sc['holds'] else 'FAILS'}**" + ("" if sc["holds"] else f": {'; '.join(why)}") + ".",
             f"- Mean absolute gap of the skip-only estimate to OVX: {sc['mae']:.2f} volatility points (bar: under 0.5).",
             f"- Closer to OVX than the registered estimate on {sc['closer']} of {sc['n']} counted days (bar: a majority).",
             "- Skip-only gap by day: " + "; ".join(f"{d} {g:+.2f}" for d, _, _, g, _ in sc["days"]) + ".",
             f"- Risk-free rate as the reading of record uses it (FRED cache): {rf}%."]
    if na:
        lines.append(f"- No OVX close or too thin, not counted: {', '.join(na)}.")
    if dropped:
        lines.append(f"- Dropped as recorded after the close, under Gabriel's 23 Sep rule (applied 30 Sep, "
                     f"before this verdict): {', '.join(dropped)}.")
    if sc["near"]:
        lines.append("- **Close to its bar:** the mean gap is within 0.05 of 0.5, or the day count is within one of half.")
    if final and first_verdict:
        lines.append(f"- The first verdict (the block above) was {first_verdict}; this reading "
                     f"{'agrees' if first_verdict == ('HOLDS' if sc['holds'] else 'FAILS') else 'DISAGREES'}.")
    if not final:
        lines.append("- This is the verdict at the registered minimum; H5e is registered through Wed 11 Nov "
                     "2026, and the reading then is the one written up.")
    lines.append("- The estimator is Andersen, Bondarenko & Gonzalez-Perez (2015)'s RX*, credited above; what "
                 "is this project's is its application to a free retail-grade feed on USO.")
    return "\n".join(lines)


# ---------------- writing ----------------
def parse_h7(out):
    """h7_reader.py's summary lines -> {"USO_a": (n, m), "GLD_a": ..., "GLD_b": ..., "USO_c": ...}."""
    v = {}
    for sym, part, pat in (("USO", "a", r"H7a USO: n=(\d+) mean \|free - OPRA\| ([\d.]+|n/a)"),
                           ("GLD", "a", r"H7a GLD: n=(\d+) mean \|free - OPRA\| ([\d.]+|n/a)"),
                           ("GLD", "b", r"H7b GLD: n=(\d+) mean \|free - GVZ\| ([\d.]+|n/a)"),
                           ("USO", "c", r"H7c USO: n=(\d+) mean free - OVX ([+-][\d.]+|n/a)")):
        m = re.search(pat, out)
        if not m:
            raise SystemExit(f"h7_reader output lacks the {sym} {part} line - refusing to write")
        v[f"{sym}_{part}"] = (int(m.group(1)), None if m.group(2) == "n/a" else float(m.group(2)))
    return v


def h7_reader_verdicts(out):
    """h7_reader's OWN full-precision verdict line -> (H7a, H7b), None for NOT YET. Raises if absent."""
    m = re.search(r"^H7a (HOLDS|FAILS|NOT YET[^;]*); H7b (HOLDS|FAILS|NOT YET.*)$", out, re.M)
    if not m:
        raise SystemExit("h7_reader printed no verdict line - refusing to write")
    f = lambda x: x if x in ("HOLDS", "FAILS") else None   # noqa: E731
    return f(m.group(1)), f(m.group(2).strip())


def rate_ok(rf_text):
    """True only for the frozen risk-free rate (a missing FRED cache silently gives r = 0)."""
    try:
        return abs(float(str(rf_text).rstrip("%")) - FROZEN_RATE_PCT) < 0.0005
    except ValueError:
        return False


def expected_days(start, end):
    """Trading days in [start, end] that the reader must print: weekdays, not holidays, not accepted gaps,
    not the after-close days modelfree drops. ISO strings."""
    from datetime import timedelta as _dl
    out, d, e = [], date.fromisoformat(start), date.fromisoformat(end)
    while d <= e:
        if (d.weekday() < 5 and d not in _ph.US_MARKET_HOLIDAYS and d not in _ph.ACCEPTED_GAPS
                and d not in _ph.AFTER_CLOSE_DAYS):
            out.append(d.isoformat())
        d += _dl(days=1)
    return out


def missing_days(printed, start, end):
    """Expected trading days the reader did not print at all (counted, n/a and dropped all count as printed)."""
    have = set(printed)
    return [d for d in expected_days(start, end) if d not in have]


def h7_printed(out):
    """(date, symbol) pairs h7_reader printed a per-day row for."""
    return set(re.findall(r"^(\d{4}-\d{2}-\d{2})\s+(USO|GLD)\s", out, re.M))


def h7_verdicts(v):
    """The registered rules, applied to parse_h7's numbers. None = below the minimum."""
    a_ok = all(v[k][0] >= H7_MIN_DAYS and v[k][1] is not None for k in ("USO_a", "GLD_a"))
    b_ok = v["GLD_b"][0] >= H7_MIN_DAYS and v["GLD_b"][1] is not None
    a = None if not a_ok else ("HOLDS" if all(v[k][1] <= H7_BAR_A for k in ("USO_a", "GLD_a")) else "FAILS")
    b = None if not b_ok else ("HOLDS" if v["GLD_b"][1] <= H7_BAR_B else "FAILS")
    return a, b


def _f3(x, sign=False):
    return "n/a" if x is None else (f"{x:+.3f}" if sign else f"{x:.3f}")


def parse_h7_waiting(out):
    """h7_reader.py's 'H7 waiting on:' line -> list of missing items ([] when complete)."""
    m = re.search(r"^H7 waiting on: (.*)$", out, re.M)
    if not m:
        raise SystemExit("h7_reader output lacks its 'waiting on' line - refusing to write")
    return [] if m.group(1).strip() == "nothing" else [w.strip() for w in m.group(1).split(",")]


def parse_h7_not_counted(out):
    """h7_reader.py's 'H7 not counted:' line -> list (28 Oct 2026, review R5). Refuses if the line is absent."""
    m = re.search(r"^H7 not counted: (.*)$", out, re.M)
    if not m:
        raise SystemExit("h7_reader output lacks its 'not counted' line - refusing to write")
    return [] if m.group(1).strip() == "nothing" else [w.strip() for w in re.split(r",\s*(?=\d{4}-)", m.group(1))]


def block_h7(v, today, waiting=(), not_counted=()):
    a, b = h7_verdicts(v)
    a, b = a or "NOT READ (below its minimum)", b or "NOT READ (below its minimum)"
    c = v["USO_c"]
    lines = [f"{MARK_H7}, read {today:%-d %B %Y}** - written by the cloud workflow (`tools/record_verdict.py`) "
             f"from `tools/h7_reader.py`; numbers copied from its output, wording fixed in advance.", "",
             f"- **H7a {a}:** mean absolute difference between the free-feed and OPRA Cboe replicas at the "
             f"same minute: USO {_f3(v['USO_a'][1])} over {v['USO_a'][0]} days, GLD {_f3(v['GLD_a'][1])} over "
             f"{v['GLD_a'][0]} days (bar: 0.25 or less, each).",
             f"- **H7b {b}:** the free-feed replica for GLD lies a mean absolute {_f3(v['GLD_b'][1])} points from "
             f"GVZ's close over {v['GLD_b'][0]} days (bar: 0.30 or less).",
             f"- H7c (descriptive): the free-feed replica for USO minus OVX's close averaged "
             f"{_f3(c[1], sign=True)} over {c[0]} days.",
             "- The method is Cboe's own (Volatility Index Mathematics Methodology v5.0; ETF index methodology "
             "v9.0), applied to the monthly legs recorded from 9 Oct; after-close days dropped."]
    if waiting:
        lines.append(f"- Still missing at the {COMPLETE_BY} deadline, so not counted: {', '.join(waiting)}.")
    if not_counted:
        lines.append(f"- Also not counted (a day needs the free reading, the OPRA reading and the index close, all "
                     f"finite): {', '.join(not_counted)}.")
    lines += ["", DB_CREDIT]
    return "\n".join(lines)


def ny_today():
    """New York's date. H8 is read by it (registration item 8: on or after Sat 30 Jan 2027; h8_quotes refuses by the
    same clock), and its Result is dated by it (11 Dec 2026, Astra: the UTC date opened the gate at 19:00 New York on
    29 Jan). The writer's other verdicts keep the UTC date they were written under."""
    return datetime.now(NY).date()


def _h8q():
    """tools/h8_quotes.py, imported only after both files that print the reading have matched their registered sha256
    (main checks them first): its window, funds, bound, minimum, draws, calendar and credit are read from it."""
    import h8_quotes
    return h8_quotes


def h8_due():
    """The first day H8 may be read: the day after its window closes (registration item 8: on or after 30 Jan 2027)."""
    return date.fromordinal(date.fromisoformat(_h8q().WINDOW[1]).toordinal() + 1).isoformat()


def h8_refusal(stdout, stderr, day):
    """The reading's own refusal when it read nothing because OPRA files are still missing -> that line; anything else
    -> None. Exactly as h8_quotes prints it (11 Dec 2026, Astra; tightened 14 Dec after the follow-up): nothing on stdout;
    on stderr one line and its newline; the registered READ_BY; counts written plainly; the missing files' list sorted,
    without repeats, its length the count, each a fund and a window day. Only before READ_BY: from then the reader reads
    with what is in and never waits. The window-still-open refusal is never a wait here: the writer runs the reader only
    once New York's date has passed the window, by the same clock the reader refuses by."""
    q = _h8q()
    if str(day) >= str(q.READ_BY):
        return None
    if stdout != "" or not stderr.endswith("\n") or stderr.count("\n") != 1:
        return None
    line = stderr[:-1]
    m = re.fullmatch(r"h8_quotes --window: waiting for (\d+) of (\d+) OPRA files \((.+)\); H8-DRAFT item 9: the reading "
                     r"runs once every window fund-day's file is on disk, or on " + re.escape(str(q.READ_BY))
                     + r" with what is in\. Nothing was read\.", line)
    if not m:
        return None
    gone, due = m.group(1), m.group(2)
    pairs = [tuple(x.split(" ")) for x in m.group(3).split(", ")]
    cal, funds = set(q.window_days()), set(q.FUNDS)
    ok = (gone == str(int(gone)) and due == str(int(due)) and 0 < int(gone) <= int(due) <= len(cal) * len(funds)
          and len(pairs) == int(gone) and pairs == sorted(set(pairs))
          and all(len(x) == 2 and x[0] in funds and x[1] in cal for x in pairs))
    return line if ok else None


def run_h8(day):
    """`tools/h8_quotes.py --window` on New York's `day` -> (True, its output), or (False, its refusal) when it read
    nothing because OPRA files are still missing before READ_BY (registration item 9). Any other result stops the writer, as
    every other reading's failure does: another exit code, another refusal, or a refusal with anything beside it."""
    env = dict(os.environ, FRED_KEY="use-cache")
    p = subprocess.run([sys.executable, "tools/h8_quotes.py", "--window"], cwd=ROOT, env=env, capture_output=True,
                       text=True)
    if p.returncode == 0:
        return True, p.stdout
    wait = h8_refusal(p.stdout, p.stderr, day) if p.returncode == 1 else None
    if wait:
        return False, wait
    raise SystemExit(f"tools/h8_quotes.py --window failed ({p.returncode}):\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")


# The reasons the reading can give (14 Dec 2026, Astra's follow-up: any other text passed). A measured fund whose lower
# p-value is not finite: tools/h8_quotes.py verdict(), line 446. A day not measured: its absent() names a missing source;
# estimate_problem() (imported in h8_reasons) names a feed whose estimate is absent or not finite.
H8_WHY = ("the gaps do not vary: no standard error", "no valid standard error")
H8_ABSENT = ("recorded after the close", "no free snapshot", "no OPRA file", "OPRA file empty", "no reading from its files")


def h8_reasons(q):
    """Every reason the reading can print for a day not measured: absent()'s five, and every text estimate_problem()
    returns, generated by calling it on each combination of absent, not finite and finite."""
    vals = (None, float("nan"), 1.0)
    return set(H8_ABSENT) | ({q.estimate_problem(x, y) for x in vals for y in vals} - {None})


# The forms of the reading's lines (h8_quotes.window_report, descriptive_report, quote_line, side_line), to hold a
# reading to its fixed wording line by line. The reader is pinned by sha256, so its wording cannot change; the pressure
# test builds its reading through the reader itself, so a form below that drifted from it fails there.
_D3 = r"[+-](?:\d+\.\d{3}|nan|inf)"
_A3 = r"(?:\d+\.\d{3}|nan|inf)"
H8_MEASURED = re.compile(r"mean (?P<mean>" + _D3 + r")  NW se (?P<se>\d+\.\d{4}|nan|inf)  lag (?P<lag>\d+)   "
                         r"p lower (?P<pl>\d\.\d{6}|nan)  p upper (?P<pu>\d\.\d{6}|nan)   "
                         r"t\(T-1\): (?P<tl>\d\.\d{4}|nan), (?P<tu>\d\.\d{4}|nan)   "
                         r"(?P<v>shows equivalence|does not show equivalence)(?: \((?P<why>.+)\))?")
H8_QUOTE = re.compile(r"        bid / ask / mid \(item 5, descriptive\): (?:no at-the-money contract matched|median free "
                      r"- OPRA " + _D3 + " / " + _D3 + " / " + _D3 + r" points  \(\d+ contracts\))")
H8_SIDE = re.compile(r"        by side \(item 7, descriptive\): (?:no fund-day with all four estimates finite|puts first "
                     r"- put " + _D3 + r" \(\|\.\| " + _A3 + r"\), call " + _D3 + r" \(\|\.\| " + _A3 + r"\); calls "
                     r"first - call " + _D3 + r" \(\|\.\| " + _A3 + r"\), put " + _D3 + r" \(\|\.\| " + _A3 + r"\); gap "
                     + _D3 + r"  \(\d+ days\))")


def parse_h8(out, day):
    """The reading made on New York's `day` -> (its headline line, {fund: the rest of that fund's line}). Nothing is recomputed: the whole output
    is held, in order, to the reading's fixed wording (11 Dec 2026, Astra), and refused - never guessed - on anything
    missing, extra or out of place: the registered first line (the frozen rate, the window and its trading days, the
    bound, the draws, the minimum); one headline, third; each fund's line in the registered order, measured only from
    the minimum, with every window day it lacks named once beneath it; the headline's two counts equal to the funds'
    own lines, at least one fund-day in; the descriptive readings, each fund's two in their place; and Databento's
    credit, exactly, last. Since 23 Dec 2026 (Astra 6.3's review of 14 Dec) also: every number a verdict rests on is a
    number, an equivalence has its mean inside the bound, and no reading made before READ_BY names a missing OPRA file
    (until then the reader waits for it)."""
    q = _h8q()
    cal = q.window_days()
    n = len(cal)
    lines = out.split("\n")

    def refuse(why):
        raise SystemExit(f"H8: {why} - refusing to write")

    rm = re.search(r"\br = ([\d.]+)%\. ", lines[0])
    if rm and not rate_ok(rm.group(1)):
        refuse(f"risk-free rate {rm.group(1)}% is not the frozen {FROZEN_RATE_PCT:.3f}%")
    intro = (f"H8, the registered reading: free minus OPRA on the same contracts at the snapshot minute (S0s - S1s), "
             f"through the registered estimator (+/-30% band), r = {FROZEN_RATE_PCT:.3f}%. Window {q.WINDOW[0]} to "
             f"{q.WINDOW[1]}: {n} trading days. Equivalence within +/-{q.BOUND:.2f} volatility points: two one-sided "
             f"tests at 5%, Newey-West (Bartlett), lag the whole number nearest 1.3*sqrt(T), fixed-b one-sided p-values "
             f"from {q.H8_REPS:,} seeded draws; t(T-1)'s beside, never in their place. A fund with fewer than "
             f"{q.MIN_DAYS} measured days is not measured and not counted.")
    if lines[0] != intro or lines[1:2] != [""]:
        refuse("the first line is not the registered reading's (its window, bound, draws or minimum differ)")
    head = re.fullmatch(rf"H8: (\d+) of {len(q.FUNDS)} funds show equivalence within {re.escape(f'+/-{q.BOUND:.2f}')} "
                        r"points \((\d+) measured\)\.", lines[2] if len(lines) > 2 else "")
    if not head or sum(ln.startswith("H8: ") for ln in lines) != 1:
        refuse("the headline is not the reading's one headline, in its place")
    i, shown, measured, days_in, funds = 3, 0, 0, 0, {}
    why_ok = h8_reasons(q)
    for f in q.FUNDS:
        m = re.fullmatch(rf"  {re.escape(f'{f:5s}')} ([ \d]\d) of {n} days   (.+)", lines[i]) if i < len(lines) else None
        if not m:
            refuse(f"the reading has no line for {f} where it belongs")
        t, rest = int(m.group(1)), m.group(2)
        days_in += t
        if rest == f"not measured (fewer than {q.MIN_DAYS} measured days)":
            if t >= q.MIN_DAYS:
                refuse(f"{f} reads not measured over {t} measured days")
        else:
            v = H8_MEASURED.fullmatch(rest)
            if not v or not q.MIN_DAYS <= t <= n:
                refuse(f"{f}'s line is not a measured fund's line over {q.MIN_DAYS} to {n} days")
            mean, se, pl, pu, tl, tu = (float(v.group(k)) for k in ("mean", "se", "pl", "pu", "tl", "tu"))
            tested = math.isfinite(pl)
            if int(v.group("lag")) != q.lag_for(t):
                refuse(f"{f}'s lag is not the registered rule's ({q.lag_for(t)} at {t} days)")
            if any(math.isfinite(x) != tested for x in (pu, tl, tu)) or (tested and not max(pl, pu, tl, tu) <= 1.0):
                refuse(f"{f}'s p-values are not four probabilities, or four absent")
            if not math.isfinite(mean) or (tested and not math.isfinite(se)):
                refuse(f"{f}'s mean, or the standard error its test rests on, is not a finite number")
            shows = v.group("v") == "shows equivalence"
            if shows != (tested and pl < 0.05 and pu < 0.05):
                refuse(f"{f}'s verdict does not follow from its printed p-values (equivalence: both below 0.05)")
            if shows and abs(mean) > q.BOUND:
                refuse(f"{f} shows equivalence with its mean outside +/-{q.BOUND:.2f}")
            if v.group("why") != (None if tested else H8_WHY[0] if math.isfinite(se) else H8_WHY[1]):
                refuse(f"{f}: a reason is given exactly when no test was run, and the reader's own for that case")
            shown += shows
            measured += 1
        funds[f] = rest
        i += 1
        missing, reasons = [], []
        while i < len(lines) and lines[i].startswith("      not measured ("):
            s = re.fullmatch(r"      not measured \((.+)\): (\d+) - (.+)", lines[i])
            ds = s.group(3).split(", ") if s else []
            if not s or int(s.group(2)) != len(ds) or ds != sorted(ds) or not set(ds) <= set(cal):
                refuse(f"{f}'s line of days not measured is not the reading's form: {lines[i].strip()[:80]}")
            if s.group(1) not in why_ok:
                refuse(f"{f}'s line of days not measured is not the reading's form: {lines[i].strip()[:80]}")
            if s.group(1) == "no OPRA file" and str(day) < str(q.READ_BY):
                refuse(f"{f} names a missing OPRA file before {q.READ_BY}, while the reader still waits for it")
            reasons.append(s.group(1))
            missing += ds
            i += 1
        if reasons != sorted(set(reasons)) or len(set(missing)) != len(missing) or len(missing) != n - t:
            refuse(f"{f}'s days not measured do not account for its {n - t} window days without a reading")
    if (shown, measured) != (int(head.group(1)), int(head.group(2))):
        refuse(f"the headline says {head.group(1)} of {head.group(2)} measured show equivalence; the funds' lines say "
               f"{shown} of {measured}")
    if days_in == 0:
        refuse("no fund has a measured day: an empty reading is not 0 of 8, and the reading itself refuses one")
    if lines[i:i + 2] != ["", "Descriptive readings over the same window fund-days (H8-DRAFT items 5 and 7: no bar, "
                              "no test, never part of the verdict):"]:
        refuse("the descriptive readings do not follow the funds' lines")
    i += 2
    for f in q.FUNDS:
        blk = lines[i:i + 3]
        if len(blk) != 3 or blk[0] != f"  {f}:" or not H8_QUOTE.fullmatch(blk[1]) or not H8_SIDE.fullmatch(blk[2]):
            refuse(f"{f}'s descriptive readings (items 5 and 7) are not in their place")
        i += 3
    if lines[i:] != ["", q.ore.ATTRIBUTION, ""]:
        refuse("the reading does not end with Databento's credit, exactly, after the descriptive readings")
    return lines[2], funds


def h8_pins(reg):
    """The sha256 the registration pins for each file that prints the reading (item 11) -> {path: sha}. Refuses if a
    file's pin is missing or given twice differently."""
    pins = {}
    for sha, path in re.findall(r"`([0-9a-f]{64})  (tools/[\w.]+\.py)`", reg):
        if path in H8_PINNED:
            if pins.get(path, sha) != sha:
                raise SystemExit(f"H8: the registration pins {path} twice, differently - refusing to write")
            pins[path] = sha
    if set(pins) != set(H8_PINNED):
        raise SystemExit("H8: the registration's pinned files could not be read - refusing to write")
    return {p: pins[p] for p in H8_PINNED}


def h8_unpinned(pins):
    """The files that print the reading and no longer match their registered sha256 ([] when all are as pinned)."""
    return [p for p, sha in pins.items() if hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != sha]


STATUS = re.compile(r"^\*\*Status:\*\*.*(?:\n(?!\*\*).+)*", re.M)     # its paragraph: to a bold label or a blank line
H8_NOTED = re.compile(r"H8 read \d{1,2} \w{3} \d{4} \(see Result\)\.")


def h8_note(day):
    return f"H8 read {day:%-d %b %Y} (see Result)."


def h8_row(day, headline):
    return f"| H8 | **read {day:%-d %b}** | {headline} The whole output is in the H8 file's Result. |"


def h8_recorded(h8, hand):
    """Is H8 recorded (True) or still to be read (False), in all three places at once: its file's Result, its file's
    Status and HANDOFF's current-state row? Anything in between - a save cut short, a block that is not whole, a row
    that says otherwise - stops the writer before anything is read (23 Dec 2026, Astra 6.3: a row cut after "**read "
    passed as done, and a finished row beside a pending file let the reader run again). Words added later, after the
    block or at the end of the row, are left alone."""
    def refuse(why):
        raise SystemExit(f"H8: {why} - refusing (nothing was read; put the file right by hand)")
    if h8.count("\n## Result\n") != 1:
        refuse("the registration has no single Result heading")
    status = STATUS.findall(h8)
    if len(status) != 1:
        refuse("the registration has no single Status line")
    a, b = current_state(hand)
    rows = re.findall(r"^\| H8 \|.*$", hand[a:b], re.M)
    if len(rows) != 1:
        refuse("HANDOFF's current-state table has no single H8 row")
    result, noted = result_of(h8), H8_NOTED.findall(status[0])
    if MARK_H8 not in h8:
        if noted:
            refuse("its Status says it was read, but its Result holds no reading")
        if not re.match(r"\| H8 \|[^|]*not yet read", rows[0]):
            refuse("its file holds no reading, but HANDOFF's H8 row does not say 'not yet read'")
        return False
    if h8.count(MARK_H8) != 1 or MARK_H8 not in result:
        refuse("its result's mark does not stand exactly once, inside its Result")
    block = result[result.index(MARK_H8):]
    m = re.match(re.escape(MARK_H8) + r", read (\d{1,2} \w+ \d{4})\*\*.*?\n```text\n(.*?\n)```\n", block, re.S)
    pins = h8_pins(h8)
    day = datetime.strptime(m.group(1), "%d %B %Y").date() if m else None
    if not m or not (block + "\n").startswith(block_h8(m.group(2), day, pins) + "\n"):
        refuse("its recorded block is not whole")
    if not h8_unpinned(pins):              # while the reader is still the registered one, the reading is held to it again
        parse_h8(m.group(2), day)
    if noted != [h8_note(day)]:
        refuse("its Status does not carry the reading's note exactly once")
    if not rows[0].startswith(h8_row(day, m.group(2).split("\n")[2])[:-2]):
        refuse("HANDOFF's H8 row does not carry the recorded reading's date and headline")
    return True


H8Step = namedtuple("H8Step", "h8 hand notes wrote")


def h8_step(h8, hand, today=None, dry_run=False, preview=False):
    """H8's turn (11 Dec 2026; its own function since 23 Dec) -> H8Step(the H8 file's new text or None, HANDOFF's text,
    notes to print, the headline recorded or None). It is read once, after its window, in this order (Astra, 11 Dec):
    the registration must be there; its file and HANDOFF must agree on whether it was read; both files that print the
    reading must match their registered sha256 before any H8 code is imported or run; nothing runs before New York's
    30 Jan, a preview included; the reading is held to its fixed wording; and what is about to be saved must itself read
    as recorded. Nothing is saved here."""
    if not h8.strip():
        raise SystemExit(f"H8: its registration ({H8.name}) is missing or empty - refusing (nothing was read)")
    if h8_recorded(h8, hand):
        if preview:
            print("RECORDED\n" + result_of(h8).strip() + "\n")
        return H8Step(None, hand, ["H8: already recorded - skipped"], None)
    pins = h8_pins(h8)
    bad = h8_unpinned(pins)
    if bad:
        raise SystemExit(f"H8: {', '.join(bad)} no longer match(es) the sha256 pinned at registration - refusing "
                         "(item 11: these files are not edited; nothing was read)")
    day, notes = ny_today(), []                 # never --today (14 Dec 2026, Astra): H8 is read by New York's date
    if today and today != str(day):
        notes.append(f"H8: follows New York's date ({day}), not --today")
    if str(day) < h8_due():
        return H8Step(None, hand, notes + [f"H8: due {h8_due()} (New York)"], None)
    read, out = run_h8(day)
    if not read:
        return H8Step(None, hand, notes + [f"H8: not read - {out}"], None)
    headline, _ = parse_h8(out, day)
    block = block_h8(out, day, pins)
    if preview or dry_run:
        print("DUE\n" + block + "\n")
        return H8Step(None, hand, notes, None)
    new_h8 = append_status(append_result(h8, block), h8_note(day))
    new_hand, _ = replace_row(hand, "H8", h8_row(day, headline))
    if not h8_recorded(new_h8, new_hand):
        raise SystemExit("H8: the record about to be saved does not read as recorded - refusing to write")
    return H8Step(new_h8, new_hand, notes, headline)


def block_h8(out, today, pins):
    lines = [f"{MARK_H8}, read {today:%-d %B %Y}** - written by the cloud workflow (`tools/record_verdict.py`) from "
             "`tools/h8_quotes.py --window`. Its output is copied below whole and unedited (registration item 9), "
             "printed by the files pinned at registration (item 11), each checked unchanged before the reading ran:",
             ""]
    lines += [f"`{sha}  {p}`" for p, sha in pins.items()]
    lines += ["", "```text", out.rstrip("\n"), "```", "", DB_CREDIT]
    return "\n".join(lines)


def append_result(text, block):
    i = text.index("\n## Result\n")
    j = text.find("\n## ", i + 1)
    j = len(text) if j < 0 else j
    body = text[:j].rstrip("\n") + "\n\n" + block + "\n"
    return body + ("\n" + text[j:].lstrip("\n") if j < len(text) else "")


def append_status(text, note):
    """The note at the end of the Status paragraph (23 Dec 2026: it went at the end of the paragraph's first line, which
    would have cut H8's wrapped sentence in two in the public registration)."""
    m = STATUS.search(text)
    return text[:m.end()] + " " + note + text[m.end():]


def result_of(text):
    """A hypothesis file's Result section: from its heading to the next level-two heading or the end."""
    i = text.index("\n## Result\n") + len("\n## Result\n")
    j = text.find("\n## ", i)
    return text[i:] if j < 0 else text[i:j]


def current_state(text):
    """(start, end) of HANDOFF's highest-numbered current-state section, up to the next level-two heading; (0, 0) if
    there is none."""
    heads = list(re.finditer(r"^## (\d+)\. Current state", text, re.M))
    if not heads:
        return 0, 0
    a = max(heads, key=lambda m: int(m.group(1))).start()
    b = text.find("\n## ", a)
    return a, len(text) if b < 0 else b


def replace_row(text, key, row):
    """Replace the `| key |` row inside HANDOFF's highest-numbered current-state section."""
    a, b = current_state(text)
    m = re.search(rf"^\| {re.escape(key)} \|.*$", text[a:b], re.M)
    if not m:
        return text, False
    return text[:a + m.start()] + row + text[a + m.end():], True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="say what is due; write nothing")
    ap.add_argument("--preview", action="store_true", help="render every block even if not due; write nothing")
    ap.add_argument("--summary", help="write a plain-text summary here (for the workflow's issue)")
    ap.add_argument("--today", help="YYYY-MM-DD; default today in UTC")
    a = ap.parse_args()
    today = date.fromisoformat(a.today) if a.today else datetime.now(timezone.utc).date()
    h5 = H5.read_text()
    hand = HANDOFF.read_text()
    notes, wrote = [], []

    # H5f
    h5f_out = None
    if MARK_H5F in h5 and not a.preview:
        notes.append("H5f: already recorded - skipped")
    else:
        try:
            h5f_out = run(["tools/h5f_pooled.py"])
        except SystemExit as e:
            # 17 Oct 2026: the frozen script divides by zero on a later zero-inflation day. H5f is recorded, so the
            # real path never runs it (above); a PREVIEW must still go on to render H5e and H7 rather than die here.
            if not (MARK_H5F in h5 and a.preview):
                raise
            print("PREVIEW: H5f not re-rendered - already recorded, and the frozen tools/h5f_pooled.py fails on "
                  f"today's data ({str(e).splitlines()[0]})\n")
            h5f_out = None
    if h5f_out is not None:
        v = parse_h5f(h5f_out)
        if v["days"] < H5F_MIN_DAYS and not a.preview:
            notes.append(f"H5f: {v['days']} of {H5F_MIN_DAYS} OPRA days - not due")
        else:
            blk = block_h5f(v, today)
            if a.preview or a.dry_run:
                print(("PREVIEW (not due, not written)\n" if v["days"] < H5F_MIN_DAYS else "DUE\n") + blk + "\n")
            else:
                h5 = append_status(append_result(h5, blk), f"H5f read {today:%-d %b %Y} (see Result).")
                cv = v["c"]["vi"] if v["c"] and v["c"]["vi"] == v["c"]["vii"] else ("UNSETTLED" if v["c"] else "n/a")
                c_txt = (f"c {v['c']['i']:.1f}% / {v['c']['ii']:.1f}% (bar 25%)" if v["c"] else "c not scored")
                row = (f"| H5f | **read {today:%-d %b}: a {v['a_v']}, b {v['b_v']}, c {cv}** | "
                       f"a {v['a']:.3f} of OPRA's spread (bar 0.5{', ON the bar' if round(abs(v['a'] - 0.5), 6) <= 0.02 else ''}); "
                       f"b {v['b_x']} of {v['b_y']}; {c_txt}; stale quotes excluded by the rule |")
                hand, ok = replace_row(hand, "H5f", row)
                wrote.append(f"H5f: a {v['a_v']} ({v['a']:.3f}), b {v['b_v']} ({v['b_x']}/{v['b_y']}), c {cv}"
                             + ("" if ok else " [HANDOFF row not found; H5 file updated]"))

    # H5e, first and final
    for final, mark, due in ((False, MARK_H5E_FIRST, H5E_FIRST_DUE), (True, MARK_H5E_FINAL, H5E_FINAL_DUE)):
        label = "H5e final" if final else "H5e first"
        if mark in h5 and not a.preview:
            notes.append(f"{label}: already recorded - skipped")
            continue
        if str(today) < due and not a.preview:
            notes.append(f"{label}: due {due}")
            continue
        if final and MARK_H5E_FIRST not in h5 and not a.preview:
            notes.append("H5e final: the first verdict is not recorded yet - recording the first one first")
            continue
        # The final reads modelfree --through 11 Nov, so modelfree's own full-precision tally covers
        # exactly the final window and the cross-check below applies to it as to the first (9 Oct 2026).
        out = run(["modelfree.py", "--wide"] + (["--through", H5E_END] if final else []))
        rows, rf, na = parse_h5e(out)
        sc = h5e_score(rows, last=H5E_END if final else None)
        if not sc or (sc["n"] < H5E_MIN_DAYS and not a.preview):
            notes.append(f"{label}: {sc['n'] if sc else 0} of {H5E_MIN_DAYS} counted days - not yet")
            continue
        late = [d for d in na if H5E_START <= d <= H5E_END]
        if final and late and str(today) < COMPLETE_BY and not a.preview:
            notes.append(f"{label}: waiting for the OVX close on {', '.join(late)} (written regardless from {COMPLETE_BY})")
            continue
        bad = crosscheck(out, sc)                           # against modelfree's own tally
        if bad:
            raise SystemExit(f"{label}: this parser and modelfree disagree - refusing to write ({bad})")
        if not rate_ok(rf):
            raise SystemExit(f"{label}: risk-free rate {rf}% is not the frozen {FROZEN_RATE_PCT:.3f}% - refusing "
                             f"to write (is data/fred_cache.json missing? run tools/seed_frozen_rate.py)")
        through = (date.fromordinal(today.toordinal() - 1)).isoformat()   # days up to yesterday: from 12 Nov
                                                                           # that is the whole window
        gone = missing_days([r[0] for r in rows] + list(na) + list(dropped_days(out)), H5E_START,
                            min(through, H5E_END))
        if gone:
            raise SystemExit(f"{label}: modelfree printed no row at all for {', '.join(gone)} - refusing to write "
                             f"(a day dropped silently; add it to panel_health.ACCEPTED_GAPS with the reason if lost)")
        fv = None
        if final:
            fm = re.search(re.escape(MARK_H5E_FIRST) + r".*?\n\n- \*\*(HOLDS|FAILS)\*\*", h5, re.S)
            fv = fm.group(1) if fm else None
        blk = block_h5e(sc, rf, [d for d in na if H5E_START <= d <= H5E_END], today, final, fv,
                        sorted({d for d in dropped_days(out) if H5E_START <= d <= H5E_END}))   # H3 and H5e both print it
        if a.preview or a.dry_run:
            print(("PREVIEW (not due, not written)\n" if sc["n"] < H5E_MIN_DAYS or str(today) < due else "DUE\n") + blk + "\n")
            continue
        verdict = "HOLDS" if sc["holds"] else "FAILS"
        h5 = append_status(append_result(h5, blk),
                           f"H5e {'FINAL reading' if final else 'first verdict'} read {today:%-d %b %Y} (see Result).")
        row = (f"| H5e | **{'final' if final else 'first verdict'}: {verdict}** ({today:%-d %b}) | "
               f"mean abs gap {sc['mae']:.2f} (bar under 0.5); closer on {sc['closer']} of {sc['n']} days"
               f"{'; 23 Sep - 11 Nov' if final else '; final reading 11 Nov'} |")
        hand, ok = replace_row(hand, "H5e", row)
        wrote.append(f"{label}: {verdict} - mean abs gap {sc['mae']:.2f} vs 0.5, closer on {sc['closer']} of {sc['n']}"
                     + ("" if ok else " [HANDOFF row not found; H5 file updated]"))
        break                                                # one H5e block per run

    # H7, read once
    h7 = H7.read_text() if H7.exists() else ""
    h7_wrote = False
    if h7 and MARK_H7 in h7 and not a.preview:
        notes.append("H7: already recorded - skipped")
    elif h7 and str(today) < H7_DUE and not a.preview:
        notes.append(f"H7: due {H7_DUE}")
    elif h7:
        h7out = run(["tools/h7_reader.py"])
        v, waiting, h7_nc = parse_h7(h7out), parse_h7_waiting(h7out), parse_h7_not_counted(h7out)
        va, vb = h7_verdicts(v)
        if waiting and str(today) < COMPLETE_BY and not a.preview:
            notes.append(f"H7: waiting on {', '.join(waiting)} (written regardless from {COMPLETE_BY})")
        elif (va is None or vb is None) and not a.preview:
            notes.append(f"H7: below its minimum (USO {v['USO_a'][0]}, GLD {v['GLD_a'][0]} days for H7a; "
                         f"{v['GLD_b'][0]} for H7b; need {H7_MIN_DAYS}) - not written")
        else:
            if (va, vb) != h7_reader_verdicts(h7out):
                raise SystemExit(f"H7: this writer's verdicts {(va, vb)} differ from h7_reader's own full-precision "
                                 f"{h7_reader_verdicts(h7out)} (rounding at the bar) - refusing to write; read it by hand")
            r7 = re.search(r"; r = ([\d.]+)% \(DGS1MO\)", h7out)
            if not r7 or not rate_ok(r7.group(1)):
                raise SystemExit(f"H7: risk-free rate {r7.group(1) if r7 else '?'}% is not the frozen "
                                 f"{FROZEN_RATE_PCT:.3f}% - refusing to write")
            h7_through = min(H7_END_DAY, (date.fromordinal(today.toordinal() - 1)).isoformat())
            h7_gone = [f"{d} {sym}" for d in expected_days(H7_START_DAY, h7_through) for sym in ("USO", "GLD")
                       if (d, sym) not in h7_printed(h7out)]
            if h7_gone and not a.preview:
                raise SystemExit(f"H7: h7_reader printed no row for {', '.join(h7_gone)} - refusing to write "
                                 f"(a day dropped silently)")
            blk = block_h7(v, today, waiting, h7_nc)
            if a.preview or a.dry_run:
                print(("PREVIEW (not due, not written)\n" if str(today) < H7_DUE else "DUE\n") + blk + "\n")
            else:
                h7 = append_status(append_result(h7, blk), f"H7 read {today:%-d %b %Y} (see Result).")
                row = (f"| H7 | **read {today:%-d %b}: H7a {va}, H7b {vb}** | free vs OPRA replica: USO "
                       f"{_f3(v['USO_a'][1])}, GLD {_f3(v['GLD_a'][1])} (bar 0.25); GLD vs GVZ {_f3(v['GLD_b'][1])} "
                       f"(bar 0.30); USO vs OVX {_f3(v['USO_c'][1], sign=True)}, descriptive |")
                hand, ok = replace_row(hand, "H7", row)
                h7_wrote = True
                wrote.append(f"H7: H7a {va} (USO {_f3(v['USO_a'][1])}, GLD {_f3(v['GLD_a'][1])} vs 0.25), "
                             f"H7b {vb} (GLD {_f3(v['GLD_b'][1])} vs 0.30)" + ("" if ok else " [HANDOFF row not found]"))

    s8 = h8_step(H8.read_text() if H8.exists() else "", hand, a.today, a.dry_run, a.preview)
    hand = s8.hand
    notes += s8.notes
    wrote += [s8.wrote] if s8.wrote else []

    if wrote and not (a.dry_run or a.preview):
        # Each hypothesis's own file before the HANDOFF row that reports it (14 Dec 2026): a failure between the two
        # leaves a state the next run refuses, never a row claiming a result its file does not hold.
        # The whole file or nothing (23 Dec 2026, Astra 6.3: written in place, a full disk emptied the registration).
        from opra_reference import write_atomic
        for path, text, new in ((H8, s8.h8, s8.wrote), (H5, h5, True), (H7, h7, h7_wrote), (HANDOFF, hand, True)):
            if new:
                write_atomic(path, text)
    for line in notes + wrote:
        print(line)
    if a.summary:
        Path(a.summary).write_text("\n".join(wrote) + ("\n" if wrote else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
