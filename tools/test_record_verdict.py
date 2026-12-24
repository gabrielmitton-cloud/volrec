"""Known-answer tests for H8's path in tools/record_verdict.py: the run that writes H8's reading into the public record,
once, on or after Sat 30 Jan 2027. Moved out of tools/pressure_test.py on 23 Dec 2026, with the cases from Astra 6.3's
review of 14 Dec 2026, so that it runs alone in seconds; the pressure test runs it and reports each line as its own.
Every reading and every refusal here is printed by tools/h8_quotes.py itself, on SYNTHETIC gaps, at the frozen rate and
the registered 200,000 draws. No OPRA file and no window day is read, nothing real is written, and nothing can be started
from here: the first lines below replace the one door every child process goes through.
Run: python tools/test_record_verdict.py"""
import contextlib
import io
import os
import random
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path


class NothingStarts:
    """In subprocess.Popen's place (subprocess.run goes through it): a test that reached the real reader would be a look
    at H8's window, so it raises instead."""
    def __init__(self, args, *a, **k):
        raise RuntimeError(f"a test tried to start a program: {args}")


subprocess.Popen = NothingStarts
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import tidy; tidy.one_folder()                      # noqa: E402  (24 Dec 2026: a run leaves nothing behind)
fails = 0


def check(name, cond):
    global fails
    print(("  PASS  " if cond else "  FAIL  ") + name)
    fails += not cond


try:
    import h8_quotes as q
    import record_verdict as rv
except Exception as e:                            # noqa: BLE001  a module that will not import reads as a FAIL
    print(f"  FAIL  the writer and H8's reader import ({type(e).__name__}: {e})\n\nRESULT: 1 failure(s)")
    sys.exit(1)

JAN29, JAN30, JAN31 = date(2027, 1, 29), date(2027, 1, 30), date(2027, 1, 31)
READ_BY = date.fromisoformat(q.READ_BY)
DAYS = q.window_days()
N = len(DAYS)


# ---------------- readings, printed by the real reader on synthetic gaps ----------------
def reading(gaps, today=JAN30, drop=(), rate=0.0391, desc=("SPY", "GLD")):
    """h8_quotes.window_main on {fund: [gap per window day, None = no free snapshot]} (OPRA's estimate = 20.0). `drop`:
    (fund, day) pairs with a free snapshot and no OPRA file; funds in `desc` also carry the descriptive readings' inputs.
    -> (what it printed, its refusal or None)."""
    def day(f, g):
        x = {"S0s": 20.0 + g, "S1s": 20.0}
        if f in desc:
            x.update(Q=[(0.01, -0.02, 0.0)], MPs=20.0 + 0.6 * g, MCs=20.0 + 0.4 * g)
        return x
    data = {f: [(d, day(f, g)) for d, g in zip(DAYS, gs) if g is not None] for f, gs in gaps.items()}
    free = sorted((d, f) for f, xs in data.items() for d, _ in xs)
    was = (q.fund_days, q.modelfree.risk_free, q.ore.h8_days, q.ore.DATA_DIR)
    out, refusal = io.StringIO(), None
    with tempfile.TemporaryDirectory(prefix="h8w-") as folder:
        for d, f in free:
            if (f, d) not in drop:
                (Path(folder) / f"OPRA_{f}_{d}.csv").write_text("placeholder\n")
        q.fund_days = lambda sym, r, keep=None: [(d, x) for d, x in data.get(sym, ()) if (sym, d) not in drop]
        q.modelfree.risk_free, q.ore.h8_days, q.ore.DATA_DIR = (lambda: rate), (lambda: free), Path(folder)
        try:
            with contextlib.redirect_stdout(out):
                q.window_main(today=today)
        except SystemExit as e:
            refusal = str(e)
        finally:
            q.fund_days, q.modelfree.risk_free, q.ore.h8_days, q.ore.DATA_DIR = was
    return out.getvalue(), refusal


rnd = random.Random(8)
GAPS = {f: [rnd.gauss(0.0, 0.02) for _ in range(N)] for f in q.FUNDS}
GAPS["QQQ"] = [0.30 + rnd.gauss(0.0, 0.02) for _ in range(N)]            # outside the bound: no equivalence
GAPS["IWM"] = GAPS["IWM"][:20] + [None] * (N - 20)                        # 20 days: not measured, the rest named
TWO_GONE = {("SPY", DAYS[-1]), ("QQQ", DAYS[-1]), ("SPY", DAYS[-2])}
GOOD = reading(GAPS)[0]
LATE = reading(GAPS, today=READ_BY, drop={("IWM", DAYS[0]), ("IWM", DAYS[1])})[0]    # at the deadline, two files never came
FLAT = reading(dict(GAPS, GLD=[0.01] * N))[0]                            # gaps that do not vary: no test
HUGE = reading(dict(GAPS, GLD=[1e200 * (-1) ** i for i in range(N)]))[0]   # no valid standard error: no test
SHUT = reading(GAPS, today=JAN29)[1] or ""
WAIT = reading(GAPS, drop=TWO_GONE)[1] or ""
EMPTY = reading({f: [None] * N for f in q.FUNDS})[1] or ""
NORATE = reading(GAPS, rate=0.0)[1] or ""
LINES = GOOD.split("\n")
HEAD = LINES[2] if len(LINES) > 2 else ""


def line(start, text=GOOD):
    return next((ln for ln in text.split("\n") if ln.startswith(start)), "")


def swap(old, new, text=GOOD):
    """`text` with `old` changed once; a fixture that lacks it gives a text that is no reading, so its case fails."""
    return text.replace(old, new, 1) if old and old in text else "(the fixture lacks the text this case changes)"


def refuses(text, needle, day=JAN30):
    try:
        rv.parse_h8(text, day)
        return False
    except SystemExit as e:
        return needle in str(e)
    except Exception:                             # noqa: BLE001  a crash is never the refusal asked for
        return False


def accepts(text, day=JAN30):
    try:
        return rv.parse_h8(text, day)[0] == text.split("\n")[2]
    except (Exception, SystemExit):               # noqa: BLE001
        return False


SPY, QQQ, IWM, GLD = (line(f"  {f}  ") for f in ("SPY", "QQQ", "IWM", "GLD"))
GONE = line("      not measured (")
DESC = "\nDescriptive readings over the same window fund-days"
tail = [ln for ln in LINES if ln.startswith(("        bid / ask", "        by side"))]
check("the writer accepts H8's reading as the reader prints it, both forms of each descriptive line in it",
      HEAD.startswith("H8: 6 of 8 funds show equivalence") and "(7 measured)" in HEAD and accepts(GOOD)
      and f"from {q.H8_REPS:,} seeded draws" in LINES[0] and any("median free - OPRA" in x for x in tail)
      and any("no at-the-money" in x for x in tail) and any("puts first" in x for x in tail)
      and any("no fund-day" in x for x in tail))
check("the writer accepts a fund the reader declined to test, for either of its two reasons",
      "(the gaps do not vary: no standard error)" in FLAT and accepts(FLAT)
      and "(no valid standard error)" in HUGE and accepts(HUGE))
CASES = {
    "a headline that counts another number of equivalent funds": (swap("6 of 8", "7 of 8"), "headline"),
    "a headline that counts another number of measured funds": (swap("(7 measured)", "(8 measured)"), "headline"),
    "a second headline": (swap(HEAD, HEAD.replace("+/-0.10", "+/-0.20") + "\n" + HEAD), "headline"),
    "a fund's line missing": (swap(SPY + "\n", "", swap(HEAD, HEAD.replace("6 of 8", "5 of 8").replace(
        "(7 measured)", "(6 measured)"))), "SPY"),
    "a fund's line cut short": (swap(SPY, SPY[:22] + "shows equivalence"), "SPY"),
    "a fund measured on more days than the window has": (swap(QQQ, QQQ.replace(f"{N} of {N}", f"{N + 1} of {N}")), "QQQ"),
    "a window day unaccounted for": (swap(GONE + "\n", ""), "IWM"),
    "a verdict its printed p-values contradict": (swap(SPY, re.sub(r"p upper \d\.\d{6}", "p upper 0.900000", SPY)), "SPY"),
    "a lag other than the registered rule's": (swap(SPY, SPY.replace("  lag 8   ", "  lag 9   ")), "SPY"),
    "a made-up reason for a missing day": (swap(GONE, GONE.replace("(no free snapshot)", "(made up)")), "IWM"),
    "a fund tested below the minimum": (swap(IWM, IWM.split(" days   ", 1)[0] + " days   " + SPY.split(" days   ", 1)[
        -1].replace("  lag 8   ", f"  lag {q.lag_for(20)}   ")), "IWM"),
    "a rate that is not the frozen one": (swap("r = 3.910%", "r = 0.000%"), "not the frozen"),
    "a window that is not the registered one": (swap(f"Window {q.WINDOW[0]}", "Window 2026-12-01"), "first line"),
    "a draw count that is not the registered one": (swap(f"from {q.H8_REPS:,} seeded", "from 2,000 seeded"), "first line"),
    "a body without its descriptive readings": (GOOD[:GOOD.find(DESC)] + "\n\n" + q.ore.ATTRIBUTION + "\n", "descriptive"),
    "a missing credit": (GOOD.rstrip("\n").rsplit("\n", 1)[0] + "\n", "credit"),
    "a credit cut to a word": (GOOD.rstrip("\n").rsplit("\n", 1)[0] + "\nDatabento\n", "credit"),
    "a line after its credit": (GOOD + "one line more\n", "credit"),
    "a second reading after the first": (GOOD + GOOD, "headline"),
    # 23 Dec 2026, from Astra 6.3's review of 14 Dec.
    "a standard error of nan beside an equivalence": (swap(SPY, re.sub(r"NW se \d\.\d{4}", "NW se nan", SPY)), "SPY"),
    "a standard error of inf beside an equivalence": (swap(SPY, re.sub(r"NW se \d\.\d{4}", "NW se inf", SPY)), "SPY"),
    "a mean that is not a number": (swap(SPY, re.sub(r"mean [+-]\d\.\d{3}", "mean +nan", SPY)), "SPY"),
    "an equivalence whose mean is outside the bound": (swap(SPY, re.sub(r"mean [+-]\d\.\d{3}", "mean +0.101", SPY)), "SPY"),
    "a t(T-1) p-value that is not a number beside a test": (swap(SPY, re.sub(r"t\(T-1\): \d\.\d{4}", "t(T-1): nan", SPY)),
                                                          "SPY"),
    "a declined test given the wrong reason": (swap("(the gaps do not vary: no standard error)",
                                                  "(no valid standard error)", FLAT), "GLD"),
}
for name, (text, needle) in CASES.items():
    check(f"the writer refuses a reading with {name}", refuses(text, needle))
check("the writer refuses a reading that names a missing OPRA file before READ_BY, the day before it included, and "
      "takes the same reading on READ_BY",
      "not measured (no OPRA file): 2 - " in LATE and refuses(LATE, "OPRA file", JAN30)
      and refuses(LATE, "OPRA file", date.fromordinal(READ_BY.toordinal() - 1)) and accepts(LATE, READ_BY))


# ---------------- run_h8: when "not yet" is an answer, and when it is a failure ----------------
class Done:
    def __init__(self, code, out="", err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


def ran(done, day=JAN30):
    """rv.run_h8 with subprocess.run replaced -> (what it returned or how it stopped, the call it made)."""
    seen, was = [], subprocess.run
    subprocess.run = lambda *a, **k: seen.append((a, k)) or done
    try:
        return rv.run_h8(day), seen[-1]
    except SystemExit as e:
        return ("REFUSED", str(e)), seen[-1]
    finally:
        subprocess.run = was


got, call = ran(Done(0, GOOD))
check("the writer runs the reader with --window, from the project, at the cached rate, and returns what it printed",
      got == (True, GOOD) and call[0][:1] == ([sys.executable, "tools/h8_quotes.py", "--window"],)
      and call[1].get("cwd") == rv.ROOT and call[1].get("env", {}).get("FRED_KEY") == "use-cache")
check("the writer waits when the reader itself declined to read because OPRA files are missing",
      "waiting for 3 of" in WAIT and ran(Done(1, "", WAIT + "\n"))[0] == (False, WAIT))
turned = re.sub(r"\(([^()]*?), ([^(),]*)\);", lambda m: f"({m.group(2)}, {m.group(1)});", WAIT, count=1)
for name, done in {
    "the window still open": Done(1, "", SHUT + "\n"), "an empty reading": Done(1, "", EMPTY + "\n"),
    "a rate that is not the frozen one": Done(1, "", NORATE + "\n"), "no newline at its end": Done(1, "", WAIT),
    "output beside the refusal": Done(1, "x\n", WAIT + "\n"), "a space beside the refusal": Done(1, " ", WAIT + "\n"),
    "another exit code": Done(2, "", WAIT + "\n"), "a traceback above it": Done(1, "", "Traceback\n" + WAIT + "\n"),
    "a count that is not its list's": Done(1, "", WAIT.replace("waiting for 3 of", "waiting for 4 of") + "\n"),
    "a count written 03": Done(1, "", WAIT.replace("waiting for 3 of", "waiting for 03 of") + "\n"),
    "its list out of order": Done(1, "", turned + "\n"),
    "another deadline": Done(1, "", WAIT.replace(f"or on {q.READ_BY}", "or on 2027-03-01") + "\n"),
}.items():
    check(f"the writer stops, never waits, on a refusal with {name}", ran(done)[0][0] == "REFUSED")
check("the writer never waits on missing OPRA files from READ_BY, when the reader reads with what is in",
      ran(Done(1, "", WAIT + "\n"), READ_BY)[0][0] == "REFUSED")


# ---------------- main(), on files of its own ----------------
folder = Path(tempfile.mkdtemp(prefix="rv8-"))
REAL = (rv.H5, rv.H7, rv.H8, rv.HANDOFF)
REGISTERED = REAL[2].read_text()
# H8's registration as it stands before the reading, whatever the live file holds by then: its text up to Result, no
# 'H8 read' note on its Status, an empty Result.
H8 = re.sub(r" H8 read \d{1,2} \w{3} \d{4} \(see Result\)\.", "", REGISTERED.split("\n## Result\n", 1)[0]) \
    + "\n## Result\n\n*(Filled in after the reading.)*\n"
ROW = "| H8 | registered 4 Dec (OSF https://osf.io/nzshu), not yet read | free vs OPRA quotes, eight funds |"
HAND = ("# HANDOFF\n\n## 17. Current state - an older one\n\n| H8 | an older row, never touched | x |\n\n"
        "## 18. Current state - the reading every session starts from\n\n### Where each hypothesis stands\n\n"
        "| id | state | detail |\n|---|---|---|\n| H7 | **read 13 Nov** | x |\n" + ROW + "\n| timing | **read** | y |\n\n"
        "### Next steps\n\nWords.\n")
rv.H5, rv.H7, rv.H8, rv.HANDOFF = (folder / p.name for p in REAL)
rv.H5.write_text(f"# H5\n\n{rv.MARK_H5F}x\n{rv.MARK_H5E_FIRST} x\n{rv.MARK_H5E_FINAL} x\n")
rv.H7.write_text(f"# H7\n\n{rv.MARK_H7} x\n")
calls = []


class Clock(datetime):
    """datetime with now() held at `at` (UTC), so the writer's own ny_today is what is tested."""
    at = datetime(2027, 1, 30, 17, 0, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.at.astimezone(tz) if tz else cls.at.replace(tzinfo=None)


rv.datetime = Clock


def main(*flags, h8=H8, hand=HAND, at=(2027, 1, 30, 17, 0), answer=(True, GOOD), keep=False):
    """The writer's main() on `h8` and `hand` (or, with `keep`, on the files as they stand) at a UTC time, with the
    reader answering `answer` -> what it printed, or REFUSED/CRASH and why. calls holds one entry per reading started."""
    calls.clear()
    if not keep:
        rv.H8.write_text(h8)
        rv.HANDOFF.write_text(hand)
    Clock.at = datetime(*at, tzinfo=timezone.utc)
    was, argv, out = rv.run_h8, sys.argv, io.StringIO()
    rv.run_h8 = lambda day=None: calls.append(day) or answer
    sys.argv = ["record_verdict.py", *flags]
    try:
        with contextlib.redirect_stdout(out):
            rv.main()
        return out.getvalue()
    except SystemExit as e:
        return f"REFUSED {e}"
    except Exception as e:                        # noqa: BLE001  a crash is never a pass
        return f"CRASH {type(e).__name__}: {e}"
    finally:
        rv.run_h8, sys.argv = was, argv


def preview(h8, hand, at):
    """H8's step of a --preview, by itself (main's preview also renders H5 and H7, through their own readers)."""
    calls.clear()
    Clock.at = datetime(*at, tzinfo=timezone.utc)
    was, out = rv.run_h8, io.StringIO()
    rv.run_h8 = lambda day=None: calls.append(day) or (True, GOOD)
    try:
        with contextlib.redirect_stdout(out):
            left = rv.h8_step(h8, hand, preview=True)
        return out.getvalue() + " ".join(left.notes), left.h8 is None and left.hand == hand
    except (Exception, SystemExit) as e:          # noqa: BLE001
        return f"CRASH {type(e).__name__}: {e}", False
    finally:
        rv.run_h8 = was


def untouched(h8=H8, hand=HAND):
    return rv.H8.read_text() == h8 and rv.HANDOFF.read_text() == hand


before, after = (2027, 1, 30, 4, 59, 59), (2027, 1, 30, 5, 0, 0)              # either side of New York's midnight
early, early_calls = [], 0
for flags in ((), ("--dry-run",), ("--dry-run", "--today", "2027-02-03")):
    early.append(main(*flags, at=before))
    early_calls += len(calls)
early_files = untouched()
early.append(preview(H8, HAND, before)[0])
early_calls += len(calls)
due = main("--dry-run", at=after)
check("the writer leaves H8 alone until New York's 30 Jan, one second before its midnight, a preview and --today included",
      all("H8: due 2027-01-30" in x for x in early) and "not --today" in early[2] and early_calls == 0 and early_files)
check("the writer reads H8 from New York's 30 Jan, and a dry run shows the whole block and writes nothing",
      calls == [JAN30] and "DUE" in due and GOOD.rstrip("\n") in due and untouched())
wait = main(answer=(False, WAIT))
check("the writer writes nothing while the reader waits for OPRA files",
      "H8: not read - h8_quotes --window: waiting for 3 of" in wait and untouched())

wrote = main("--summary", str(folder / "summary.txt"))
NEW8, NEWHAND = rv.H8.read_text(), rv.HANDOFF.read_text()
result = NEW8.split("\n## Result\n", 1)[-1]
fence = re.findall(r"\n```text\n(.*?)\n```\n", result, re.S)
NOTE = "H8 read 30 Jan 2027 (see Result)."
READ_ROW = f"| H8 | **read 30 Jan** | {HEAD} The whole output is in the H8 file's Result. |"
check("the writer records H8 once: its output exactly, in one fence under Result, with the pins and Databento's credit",
      HEAD in wrote and result.count(rv.MARK_H8) == 1 and NEW8.count(rv.MARK_H8) == 1 and len(fence) == 1
      and fence[0] + "\n" == GOOD and result.startswith("\n*(Filled in after the reading.)*\n")
      and all(f"`{sha}  {p}`" in result for p, sha in rv.h8_pins(H8).items()) and result.endswith(rv.DB_CREDIT + "\n")
      and (folder / "summary.txt").read_text() == HEAD + "\n")
check("the writer changes nothing else in the registration: a note at the end of its Status paragraph, never mid-sentence",
      NEW8.count(NOTE) == 1 and "on or after\nSat 30 Jan 2027 (item 9). " + NOTE + "\n**Independently timestamped:**" in NEW8
      and NEW8.replace(" " + NOTE, "", 1).split("\n## Result\n")[0] == H8.split("\n## Result\n")[0])
check("the writer replaces H8's row in HANDOFF's newest current-state section and no other line",
      NEWHAND == HAND.replace(ROW, READ_ROW))
again = main(at=(2027, 1, 31, 17, 0), keep=True)
check("the writer finds its own record whole and skips it: nothing is read and nothing is written",
      "H8: already recorded - skipped" in again and not calls and untouched(NEW8, NEWHAND))
shown, same = preview(NEW8, NEWHAND, (2027, 1, 31, 17, 0))
check("a preview of a recorded H8 shows the stored block, reading nothing",
      "RECORDED" in shown and GOOD.rstrip("\n") in shown and same and not calls)

# A recorded state built here by hand, not by main(): what each half-done or damaged state must be told apart from.
BLOCK = rv.block_h8(GOOD, JAN30, rv.h8_pins(H8))
REC8 = H8.rstrip("\n").replace("Sat 30 Jan 2027 (item 9).", "Sat 30 Jan 2027 (item 9). " + NOTE, 1) + "\n\n" + BLOCK + "\n"
RECHAND = HAND.replace(ROW, READ_ROW)
later = main(at=(2027, 3, 1, 17, 0), h8=REC8 + "\n**A companion, 2 Feb 2027.** Descriptive.\n",
             hand=RECHAND.replace(READ_ROW, READ_ROW[:-2] + " Companion: descriptive. |"))
check("the writer accepts a recorded H8 with words added after the block and at the end of its row",
      "H8: already recorded - skipped" in later and not calls)
SHA = rv.h8_pins(H8)["tools/h8_index.py"]
LATER = "\n## 19. Notes\n\n"
STATES = {
    # what stands in the two files: (the H8 file, HANDOFF, what the refusal must name)
    "recorded in its file and still pending in HANDOFF": (REC8, HAND, "HANDOFF's H8 row"),
    "pending in its file and read in HANDOFF": (H8, RECHAND, "HANDOFF's H8 row"),
    "recorded, with HANDOFF cut short inside H8's row": (REC8, RECHAND[:RECHAND.index("| H8 | **read ") + 14], "HANDOFF's H8 row"),
    "recorded, with another headline in HANDOFF's row": (REC8, RECHAND.replace("H8: 6 of 8", "H8: 8 of 8"), "HANDOFF's H8 row"),
    "recorded, with another date in HANDOFF's row": (REC8, RECHAND.replace("**read 30 Jan**", "**read 31 Jan**"), "HANDOFF's H8 row"),
    "recorded, with its row only in a later section": (REC8, HAND.replace(ROW + "\n", "") + LATER + READ_ROW + "\n", "single H8 row"),
    "pending, with its row only in a later section": (H8, HAND.replace(ROW + "\n", "") + LATER + ROW + "\n", "single H8 row"),
    "pending, with no row in HANDOFF": (H8, HAND.replace(ROW + "\n", ""), "single H8 row"),
    "pending, with two rows in HANDOFF": (H8, HAND.replace(ROW, ROW + "\n" + ROW), "single H8 row"),
    "pending, with no current-state section in HANDOFF": (H8, HAND.replace("Current state", "Old state"), "single H8 row"),
    "marked outside its Result": (H8.replace("\n## Result\n", "\n" + rv.MARK_H8 + "\n\n## Result\n", 1), HAND, "mark"),
    "marked in a section after an empty Result": (H8 + "\n## Notes\n\n" + BLOCK + "\n", RECHAND, "mark"),
    "recorded twice": (REC8 + "\n" + BLOCK + "\n", RECHAND, "mark"),
    "marked, with no reading under the mark": (REC8.replace(BLOCK, BLOCK.split("\n")[0]), RECHAND, "not whole"),
    "recorded, with its last lines lost": (REC8[:REC8.rindex(rv.DB_CREDIT)], RECHAND, "not whole"),
    "recorded, with a pinned sha256 changed in the block": (REC8.replace(BLOCK, BLOCK.replace(SHA, SHA[::-1])), RECHAND, "twice, differently"),
    "recorded, with a verdict in the reading changed": (REC8.replace(SPY, SPY.replace("shows eq", "does not show eq")), RECHAND, "SPY"),
    "recorded, with no note on its Status": (REC8.replace(" " + NOTE, "", 1), RECHAND, "Status"),
    "pending, with a read note on its Status": (REC8.replace(BLOCK, ""), HAND, "Status"),
    "pending, with no Status line": (H8.replace("**Status:**", "Status:", 1), HAND, "Status"),
    "pending, with two Status lines": (H8.replace("**Status:**", "**Status:** x\n**Status:**", 1), HAND, "Status"),
    "pending, with no Result heading": (H8.replace("\n## Result\n", "\n## Results\n"), HAND, "Result heading"),
    "pending, with two Result headings": (H8 + "\n## Result\n\n", HAND, "Result heading"),
}
for name, (h8, hand, needle) in STATES.items():
    said = main(at=(2027, 1, 31, 17, 0), h8=h8, hand=hand)
    check(f"the writer refuses H8, reading and writing nothing, when it is {name}",
          said.startswith("REFUSED H8: ") and needle in said and not calls and untouched(h8, hand)
          and (h8, hand) not in ((H8, HAND), (REC8, RECHAND)))

wrong = H8.replace(rv.h8_pins(H8)["tools/h8_quotes.py"], "0" * 64)
check("the writer refuses H8, on any day, when a file that prints the reading is not the one registered",
      all((x := main("--dry-run", at=at, h8=wrong)).startswith("REFUSED") and "tools/h8_quotes.py" in x and "pinned" in x
          and not calls for at in ((2027, 1, 20, 17, 0), (2027, 1, 30, 17, 0))))
check("the writer refuses to go on, on any day, when H8's registration is empty",
      (x := main("--dry-run", at=(2027, 1, 20, 17, 0), h8="")).startswith("REFUSED") and "missing or empty" in x)

was_status, rv.append_status = rv.append_status, lambda text, note: text
said = main()
rv.append_status = was_status
check("the writer will not save a record that would not read back as recorded (a lost Status note, here)",
      said.startswith("REFUSED H8: ") and "Status" in said and calls == [JAN30] and untouched())


# ---------------- a save that fails: the old text whole, or the new text whole, and H8's file first ----------------
def main_with_full_disk(name):
    """main() on a disk that fills while the file named `name` is saved, in place or through a temporary file beside it:
    half the text lands, then the write fails."""
    mkstemp, fdopen, write = tempfile.mkstemp, os.fdopen, Path.write_text
    struck = []

    class Half:
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *e):
            self.f.close()

        def write(self, data):
            self.f.write(data[:len(data) // 2])
            raise OSError(28, "No space left on device")

    def half_text(self, text, *a, **k):
        if self.name == name and calls:
            write(self, text[:len(text) // 2])
            raise OSError(28, "No space left on device")
        return write(self, text, *a, **k)
    tempfile.mkstemp = lambda *a, **k: (struck.append(1) if str(k.get("prefix")).startswith(name) else None) or mkstemp(*a, **k)
    os.fdopen = lambda *a, **k: Half(fdopen(*a, **k)) if struck else fdopen(*a, **k)
    Path.write_text = half_text
    try:
        return main()
    finally:
        tempfile.mkstemp, os.fdopen, Path.write_text = mkstemp, fdopen, write


full = main_with_full_disk(rv.H8.name)
check("a disk that fills while H8's file is saved leaves the registration and HANDOFF whole, and nothing beside them",
      full.startswith("CRASH OSError") and untouched()
      and {p.name for p in folder.iterdir()} == {p.name for p in REAL} | {"summary.txt"})
full = main_with_full_disk(rv.HANDOFF.name)
half8, halfhand = rv.H8.read_text(), rv.HANDOFF.read_text()
check("a disk that fills while HANDOFF is saved leaves H8 recorded in its own file, saved first, and HANDOFF whole",
      full.startswith("CRASH OSError") and half8 == NEW8 and halfhand == HAND)
said = main(at=(2027, 1, 31, 17, 0), keep=True)
check("the next run then refuses that half-saved H8, reading nothing", said.startswith("REFUSED H8: ") and not calls)

print(f"\nRESULT: {fails} failure(s)")
sys.exit(1 if fails else 0)
