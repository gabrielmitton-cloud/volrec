"""Known answers for tools/h4_overlap.py, on made-up calendars: no recorded file is read. Run: python tools/test_h4_overlap.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h4_overlap as o                                                   # noqa: E402

fails = 0


def check(what, good):
    global fails
    fails += not good
    print(f"  {'PASS' if good else 'FAIL'}  {what}")


def row(sym, day, vol=5, mid="1.0", delta="0.5"):
    return {"date": day, "symbol": sym[:3], "option_symbol": sym, "mid": mid, "spot": "100", "delta": delta, "moneyness": "1.0",
            "strike": "100", "iv": "0.2", "volume": str(vol), "open_interest": "1", "type": "C", "expiration": "2027-03-19"}


# Mon 9 - Tue 17 Nov 2026: seen Mon Tue Wed, missed Thu, seen Fri Mon (a weekend joins), and a lone Tuesday for another contract
seen = [row("AAA1", d) for d in ("2026-11-09", "2026-11-10", "2026-11-11", "2026-11-13", "2026-11-16")] + [row("BBB1", "2026-11-17")]
runs, days = o.calendar(seen)
check("runs are hedged.py's own: a missed day breaks one, a weekend does not, a lone day is none",
      [(r.symbol, days[r.start], days[r.end]) for r in runs] == [("AAA", "2026-11-09", "2026-11-11"), ("AAA", "2026-11-13", "2026-11-16")])
check("a run hedged.py cannot use (no delta) is left out", o.calendar([row("AAA1", d, delta="") for d in ("2026-11-09", "2026-11-10")])[0] == [])
check("days after --through are not read", len(o.calendar(seen, through="2026-11-11")[0]) == 1)

SYMS = ("AAA", "BBB", "CCC", "DDD")
ONE = [o.Run(s, t, t + 1, v) for s in SYMS for t in range(60) for v in range(90)]          # 90 contracts, volumes 0-89
LONG = [o.Run(s, t, min(t + 10, 60), v) for s in SYMS for t in range(60) for v in range(90)]
one, lng = o.false_alarms(ONE, 61, 0.3, reps=400), o.false_alarms(LONG, 61, 0.3, reps=400)
check("one-day runs: the date row keeps its 5% (the 16 Sep table's case)", 2.0 <= one["date"] <= 8.5)
check("ten-day runs: the date row cries wolf", lng["date"] > 30.0)
check("ten-day runs: each day's own gain, counted once, keeps its 5%", 2.0 <= lng["calendar day"] <= 8.5)
check("ten-day runs of equal length: the volume contrast keeps its 5%", 2.0 <= lng["volume contrast"] <= 8.5)
# 23 Dec 2026 (Gemini, asked blind; confirmed here): the shared shock cancels between busy and quiet contracts only if both move alike
busy1, busy = o.false_alarms(ONE, 61, 0.3, reps=400, busy=2.0), o.false_alarms(LONG, 61, 0.3, reps=400, busy=2.0)
check("busy contracts that move twice as much as quiet ones: the volume contrast cries wolf on ten-day runs", busy["volume contrast"] > 30.0)
check("and it is the overlap that does it: on one-day runs the same contracts leave it under 15%", busy1["volume contrast"] < 15.0)
check("the table shows the volume contrast for more than one such ratio",
      all(f"{x:g} times" in o.table(LONG, 61, reps=20) for x in o.BUSY) and len(o.BUSY) > 1 and o.BUSY[0] == 1.0)
check("the same seed gives the same table", o.false_alarms(LONG, 61, 0.3, reps=50) == o.false_alarms(LONG, 61, 0.3, reps=50))
flat = o.false_alarms([r._replace(volume=7) for r in ONE], 61, 0.3, reps=20)
check("a unit with nothing to compare says so, never 0%", flat["volume contrast"] is None
      and "n/a" in o.table([r._replace(volume=7) for r in ONE], 61, reps=5))
text = o.table(LONG, 61, reps=20)
check("the table names every unit and shows no gain", all(u in text for u in o.UNITS) and "bp" not in text)
try:
    o.table([], 0)
    check("an empty calendar is refused, never read as 0%", False)
except SystemExit:
    check("an empty calendar is refused, never read as 0%", True)

# hedged.py prints the caution itself, beside the rows it is about, and only when runs overlap
import contextlib, io                                                    # noqa: E401,E402
import hedged                                                            # noqa: E402


def printed(rows):
    by, buf = {}, io.StringIO()
    for r in rows:
        by.setdefault(r["option_symbol"], []).append(r)
    res = [g for obs in by.values() for run in hedged.runs_for_contract(obs) if (g := hedged.hedged_gain(run, 0.0, dividends={}))]
    with contextlib.redirect_stdout(buf):
        hedged.honest_units(res)
    return buf.getvalue()


D = ["2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12"]
check("hedged.py says its date row is not a test while runs overlap, and gives their median length",
      "the date and underlying-day rows are NOT tests" in (p := printed([row(s, d) for s in ("AAA1", "BBB1") for d in D]))
      and "a median of 3 trading days" in p)
check("hedged.py does not say it of one-day runs", "NOT tests" not in printed([row(s, d) for s in ("AAA1", "BBB1") for d in D[:2]]))
print(f"RESULT: {fails} failure(s)")
sys.exit(1 if fails else 0)
