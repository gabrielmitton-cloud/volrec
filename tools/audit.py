#!/usr/bin/env python3
"""Break every safeguard on purpose and prove its check notices. The auditor's core.

WHY THIS EXISTS (30 Sep 2026)
-----------------------------
On 28 Sep the recorders ran after the close and two checks passed anyway: the free
feed stamps after-close quotes at the close's last second, and both panel_health and
the pressure test read that as "landed a second before the close". Nothing was
wrong with the checks' code paths - they simply had never been shown a case they
should fail on. A check that has never been seen to fail is not known to work.

So this is mutation testing for the project's safeguards. For each one it makes a
throwaway git worktree of HEAD, breaks exactly that one thing, runs the pressure
test there, and requires the matching check to FAIL:

  KILLED        the check failed on the breakage. Good.
  SURVIVED      the check passed on a broken repository: a FALSE CHECK. The audit fails.
  INCONCLUSIVE  the check already fails on the unbroken repository, or its line is
                missing - either way this run cannot vouch for it. The audit fails.

It never touches the real working tree, data/, or any remote. Each worktree is built
when its turn comes and removed as soon as its pressure test ends, so at most -j of
them exist at once (18 Nov 2026: until then all 260 were built first, 8.1 GB, and on
17 Nov macOS removed local copies of iCloud files mid-run to make room - HANDOFF 18).
Every worktree is made from the one commit HEAD named when the run started. A run that
cannot finish (a pressure test timing out, a worktree git cannot remove) builds no
further worktree and prints no RESULT. It removes only its own worktrees: no
repository-wide `git worktree prune` since 18 Nov. The pressure tests run without the
licensed lab files (18 Nov, run_pressure): no verdict depends on them, and keeping their
18.3 GB on the disk for a whole audit is what macOS could not hold. Doc-drift checks
follow (stale "current state" dates).

Since 24 Dec 2026 a copy is judged first by a LIGHT RUN: the pressure test without the
helper programs it starts (VOLREC_HELPERS=off), 13 of its 61 processor-seconds and half its
memory, because 480 whole runs had driven this Mac's load to 500. The checks that judge a
helper FAIL in a light run. So a light run is asked only about a check that reads PASS in a
light run of the unbroken copy, under the same lines as in a whole one, and it counts only
when it reads FAIL on the broken copy. Every other case is run whole, in a fresh copy, as
before: a light run can prove a safeguard, never clear or condemn one.

USAGE
-----
  python3 tools/audit.py              # all mutants, 4 at a time (~1 min in Sep; 130 took ~25-30 min at -j 6, 31 Oct)
  python3 tools/audit.py --list       # what each mutant breaks, run nothing
  python3 tools/audit.py -k credit    # only mutants whose name contains "credit"
  python3 tools/audit.py --full       # every copy runs the whole pressure test: no light runs
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def _sub(path, old, new, count=1):
    """Replace text in a worktree file; refuse silently-failing mutations."""
    t = path.read_text()
    if old not in t:
        raise RuntimeError(f"mutation target not found in {path.name}: {old[:60]!r}")
    path.write_text(t.replace(old, new, count if count else t.count(old)))


def _resub(path, pattern, repl):
    """Regex-replace the first match in a worktree file, for a mutant that must not name a version (22 Nov 2026);
    refuse a pattern that matches nothing, as _sub does."""
    t, n = re.subn(pattern, repl, path.read_text(), count=1)
    if not n:
        raise RuntimeError(f"mutation target not found in {path.name}: {pattern[:60]!r}")
    path.write_text(t)


def _move_install(path, before=None):
    """Take a recorder workflow's locked install step out of its place and put it just above `before`, or, with no
    `before`, in a job of its own at the end of the file (22 Nov 2026, the follow-up review). The step is copied,
    never retyped, so the mutant names no version; a missing step or anchor is refused, as _sub does."""
    t = path.read_text()
    m = re.search(r"\n( *)- run: (pip install [^\n]+)\n", t)
    if not m or not t.endswith("\n") or (before is not None and before not in t):
        raise RuntimeError(f"mutation target not found in {path.name}: the install step or {before!r}")
    t = t[:m.start()] + "\n" + t[m.end():]
    if before is None:
        t += f"  install:\n    runs-on: ubuntu-latest\n    steps:\n      - run: {m.group(2)}\n"
    else:
        i = t.index(before)
        t = t[:i] + f"{m.group(1)}- run: {m.group(2)}\n" + t[i:]
    path.write_text(t)


def _write(path, text, add=False):
    path.write_text(text)
    if add:
        subprocess.run(["git", "add", "-f", path.name], cwd=path.parent, check=True,
                       capture_output=True)


# (name, what it breaks, mutate(worktree), the pressure-test check that must FAIL)
# 26 Nov 2026: the late-backup blocks in record.py and surface.py, removed whole by two mutants below.
BLK_R = '    t_late = utc_now()    # 26 Nov 2026: a late backup asks about the New York date before refusing,\n    if after_close(t_late):     # judged on one clock reading\n        why = closed_day_nothing_missed(already_recorded, lambda d: is_trading_day(session(), d), t_late)\n        if why:\n            print(why)\n            return\n'
BLK_S = '    t_late = R.utc_now()  # 26 Nov 2026: a late backup asks about the New York date before refusing,\n    if R.after_close(t_late):   # judged on one clock reading\n        why = R.closed_day_nothing_missed(already_recorded, lambda d: R.is_trading_day(R.session(), d), t_late)\n        if why:\n            print(why)\n            return\n'


MUTANTS = [
    ("spreadsheet-in-repo", "a Bloomberg export lands in the repo root",
     lambda w: _write(w / "TSLA_OMON_2026-09-30.xlsx", "x"),
     "no spreadsheet is sitting in the repo"),
    ("pdf-committed", "an interlibrary-loan paper gets committed",
     lambda w: _write(w / "paper.pdf", "%PDF-1.4", add=True),
     ".gitignore blocks PDFs and none is tracked"),
    ("gitignore-loses-pdf", "the *.pdf rule is deleted",
     lambda w: _sub(w / ".gitignore", "*.pdf\n", ""),
     ".gitignore blocks PDFs and none is tracked"),
    ("databento-key-committed", "a Databento API key gets committed",
     lambda w: _write(w / "notes.txt", "key db-" + "Ab3" * 9 + "\n", add=True),
     "no Databento API key in any tracked file"),
    ("opra-data-inside-repo", "the OPRA data folder defaults to inside the repo",
     lambda w: _sub(w / "tools/opra_reference.py",
                    'Path.home() / "Documents" / "volrec-databento")', 'ROOT / "opra-data")'),
     "OPRA data and the Databento key live outside the repository"),
    ("opra-cap-raised", "the Databento lifetime cap is raised tenfold",
     lambda w: _sub(w / "tools/opra_reference.py", "LIFETIME_CAP_USD = 120.0", "LIFETIME_CAP_USD = 1200.0"),
     "the caps leave margin inside the free credit"),
    ("docs-lose-databento-credit", "OPRA figures in H5 lose the Databento credit",
     lambda w: _sub(w / "hypotheses/2026-09-19-h5-wing-quote-quality.md",
                    "Data provided by Databento", "Data from a vendor", count=0),
     "every section publishing an OPRA-derived figure credits Databento"),
    ("docs-lose-bloomberg-credit", "Bloomberg figures in H5 lose their attribution",
     lambda w: _sub(w / "hypotheses/2026-09-19-h5-wing-quote-quality.md",
                    "Source: Bloomberg Finance L.P.", "Source: a terminal", count=0),
     "every section publishing a Bloomberg-derived figure carries the attribution"),
    ("site-opra-block-uncredited", "one OPRA block on the site loses its credit",
     lambda w: _sub(w / "index.html", "Data provided by Databento (OPRA consolidated NBBO). Derived",
                    "Data (OPRA consolidated NBBO). Derived"),
     "every block of the OPRA section that states a figure credits Databento"),
    ("site-bloomberg-block-uncredited", "one Bloomberg block on the site loses its attribution",
     lambda w: _sub(w / "index.html", "Source: Bloomberg Finance L.P. Derived", "Source: vendor. Derived"),
     "every block of the Bloomberg section that states a figure carries the attribution"),
    ("gitignore-lseg-dropped", "the LSEG export folder is no longer git-ignored",
     lambda w: _sub(w / ".gitignore", "volrec-lseg/", "# volrec-lseg/"),
     ".gitignore blocks the LSEG export folder by name"),
    ("lseg-csv-committed", "a raw LSEG export is committed",
     lambda w: _write(w / "OVX_30min.csv", "Date,TRDPRC_1,HIGH_1,LOW_1\n2026-10-01,1,1,1\n", add=True),
     "no tracked CSV carries LSEG's field names"),
    ("site-fred-notice-dropped", "the site loses the notice FRED's API terms require",
     lambda w: _sub(w / "index.html", "This product uses the FRED® API but is not endorsed",
                    "This product uses FRED data"),
     "README and the site carry the notice FRED's API terms require"),
    ("seed-rate-drifts", "the fresh-clone seed carries today's rate instead of the registered one",
     lambda w: _sub(w / "tools/seed_frozen_rate.py", '{"2026-09-10": 3.91}}', '{"2026-10-08": 4.14}}'),
     "the fresh-clone seed carries the registered rate"),
    ("h8-blank-bid-dropped", "H8 drops OPRA's blank-bid quotes instead of reading them as zero bids",
     lambda w: _sub(w / "tools/h8_quotes.py", "            b = hit[1] or 0.0\n",
                    "            if hit[1] is None:\n                continue\n            b = hit[1]\n"),
     "H8's instrument tests pass"),
    ("h8-tost-one-sided", "H8's equivalence test checks only the lower bound",
     lambda w: _sub(w / "tools/h8_quotes.py", "(p_lo < 0.05 and p_hi < 0.05)", "(p_lo < 0.05)"),
     "H8's instrument tests pass"),
    ("h8-neff-ignores-rho", "H8 counts every day as independent",
     lambda w: _sub(w / "tools/h8_quotes.py", "return max(1.0, T * (1 - r) / (1 + r))", "return float(T)"),
     "H8's instrument tests pass"),
    ("h8-tost-uses-t", "H8's equivalence decision reads t(T-1) p-values instead of the registered fixed-b ones",
     lambda w: _sub(w / "tools/h8_quotes.py",
                    "    p_lo = sum(x >= t_lo for x in null) / len(null)\n    p_hi = sum(x <= t_hi for x in null) / len(null)\n",
                    "    p_lo = t_pvalue(t_lo, T - 1) / 2 if t_lo > 0 else 1 - t_pvalue(t_lo, T - 1) / 2\n"
                    "    p_hi = t_pvalue(t_hi, T - 1) / 2 if t_hi < 0 else 1 - t_pvalue(t_hi, T - 1) / 2\n"),
     "H8's instrument tests pass"),
    ("h8-fixedb-two-sided", "H8's lower one-sided test counts both tails of the fixed-b null",
     lambda w: _sub(w / "tools/h8_quotes.py", "    p_lo = sum(x >= t_lo for x in null) / len(null)\n",
                    "    p_lo = sum(abs(x) >= abs(t_lo) for x in null) / len(null)\n"),
     "H8's instrument tests pass"),
    ("h8-lag-rule", "H8's lag rule truncates 1.3*sqrt(T) instead of rounding it",
     lambda w: _sub(w / "tools/h8_quotes.py", "    return math.floor(1.3 * math.sqrt(T) + 0.5)",
                    "    return math.floor(1.3 * math.sqrt(T))"),
     "H8's instrument tests pass"),
    ("h8-reps-shared", "H8's equivalence test falls back to the shared 4,000 draws",
     lambda w: _sub(w / "tools/h8_quotes.py", "def tost(d, bound, lag, reps=H8_REPS):",
                    "def tost(d, bound, lag, reps=4000):"),
     "H8's instrument tests pass"),
    ("h8-reps-not-passed", "H8's equivalence test drops its draw count on the way to the shared null",
     lambda w: _sub(w / "tools/h8_quotes.py", "    null = fixed_b_null(T, lag, reps)\n", "    null = fixed_b_null(T, lag)\n"),
     "H8's instrument tests pass"),
    ("h8-tie-excluded", "H8's lower test leaves out a null draw equal to its statistic",
     lambda w: _sub(w / "tools/h8_quotes.py", "    p_lo = sum(x >= t_lo for x in null) / len(null)\n",
                    "    p_lo = sum(x > t_lo for x in null) / len(null)\n"),
     "H8's instrument tests pass"),
    ("h8-tie-excluded-upper", "H8's upper test leaves out a null draw equal to its statistic",
     lambda w: _sub(w / "tools/h8_quotes.py", "    p_hi = sum(x <= t_hi for x in null) / len(null)\n",
                    "    p_hi = sum(x < t_hi for x in null) / len(null)\n"),
     "H8's instrument tests pass"),
    ("h8-threshold-inclusive", "H8 calls a p of exactly 0.05 significant",
     lambda w: _sub(w / "tools/h8_quotes.py", "(p_lo < 0.05 and p_hi < 0.05)", "(p_lo <= 0.05 and p_hi <= 0.05)"),
     "H8's instrument tests pass"),
    ("h8-sides-swapped", "H8's item 7 puts OPRA's calls into the put mix and its puts into the call mix",
     lambda w: _sub(w / "tools/h8_quotes.py", 'if (x["type"] == "C") == (side == "C") else x',
                    'if (x["type"] == "C") != (side == "C") else x'),
     "H8's instrument tests pass"),
    ("h8-sides-one-order", "H8's item 7 reports the puts-first split twice, the second under the calls-first label",
     lambda w: (_sub(w / "tools/h8_quotes.py", '"calls_first": {"call": two([x["S0s"] - x["MCs"] for x in keep]),',
                     '"calls_first": {"call": two([x["MPs"] - x["S1s"] for x in keep]),'),
                _sub(w / "tools/h8_quotes.py", '"put": two([x["MCs"] - x["S1s"] for x in keep])}}',
                     '"put": two([x["S0s"] - x["MPs"] for x in keep])}}')),
     "H8's instrument tests pass"),
    ("h8-sides-nonfinite-kept", "H8's item 7 averages in a fund-day whose estimate is not a finite number",
     lambda w: _sub(w / "tools/h8_quotes.py", "all(x.get(k) is not None and math.isfinite(x[k]) for k in",
                    "all(x.get(k) is not None for k in"),
     "H8's instrument tests pass"),
    ("h8-sides-not-printed", "H8's report leaves item 7's split out",
     lambda w: _sub(w / "tools/h8_quotes.py", '({len(snap)} days)")\n    print(side_line(days))\n', '({len(snap)} days)")\n'),
     "H8's instrument tests pass"),
    ("h8-sides-minimum", "H8's report shows item 7's split only for a fund with three quote-time days",
     lambda w: _sub(w / "tools/h8_quotes.py", '        print(side_line(days))\n        return\n', "        return\n"),
     "H8's instrument tests pass"),
    ("h8-sides-quote-time-set", "H8's item 7 mixes the quote-time contracts instead of the snapshot contracts",
     lambda w: _sub(w / "tools/h8_quotes.py", 'else x for x in s])', 'else x for x in a if x["option_symbol"] in at_s])'),
     "H8's instrument tests pass"),
    ("h8-sides-quote-time-quotes", "H8's item 7 takes OPRA's quote at each free quote's time, not at the snapshot minute",
     lambda w: _sub(w / "tools/h8_quotes.py", 'return v([at_s[x["option_symbol"]] if',
                    'return v([at_t.get(x["option_symbol"], at_s[x["option_symbol"]]) if'),
     "H8's instrument tests pass"),
    # H8's window and its reading (2 Dec 2026): each safeguard of tools/h8_quotes.py's window reading, broken alone.
    ("h8-window-start-back", "H8's window opens on 1 Dec again, on days that existed before H8 was registered",
     lambda w: _sub(w / "tools/h8_quotes.py", 'WINDOW = ("2026-12-07", ore.H8_END)', 'WINDOW = ("2026-12-01", ore.H8_END)'),
     "H8's instrument tests pass"),
    ("h8-window-ignored", "H8's reading takes fund-days from outside its window",
     lambda w: _sub(w / "tools/h8_quotes.py",
                    "        got = by_day(sym, [(d, x) for d, x in days_by_fund.get(sym, ()) if d in on])\n"
                    '        g = out[sym] = {"gaps": [], "missing": []}\n        for day in expected:\n',
                    "        got = by_day(sym, days_by_fund.get(sym, ()))\n"
                    '        g = out[sym] = {"gaps": [], "missing": []}\n        for day in sorted(set(expected) | set(got)):\n'),
     "H8's instrument tests pass"),
    ("h8-window-span", "H8's window is the span between its ends, so a reading dated 25 Dec counts",
     lambda w: _sub(w / "tools/h8_quotes.py", "    return day in window_days()\n",
                    "    return WINDOW[0] <= day <= WINDOW[1]\n"),
     "H8's instrument tests pass"),
    ("h8-duplicate-kept", "H8's reading keeps whichever of two readings for one fund and day came last",
     lambda w: _sub(w / "tools/h8_quotes.py",
                    '            raise SystemExit(f"h8_quotes: {sym} has two readings for {day}; nothing was reported.")\n',
                    "            pass\n"),
     "H8's instrument tests pass"),
    ("h8-window-day-dropped", "H8's reading drops a window day with no fund-day instead of listing it",
     lambda w: _sub(w / "tools/h8_quotes.py", '                g["missing"].append((day, absent(sym, day)))\n',
                    "                pass\n"),
     "H8's instrument tests pass"),
    ("h8-absent-generic", "H8's reading lists a day with no fund-day without naming the source that is missing",
     lambda w: _sub(w / "tools/h8_quotes.py", "    groups = window_reading(days, why_absent=absent)\n",
                    "    groups = window_reading(days)\n"),
     "H8's instrument tests pass"),
    ("h8-window-one-feed-day", "H8's reading misnames a day on which only one feed has an estimate",
     lambda w: _sub(w / "tools/h8_quotes.py", '            bad[feed] = "absent"\n', '            bad[feed] = "not finite"\n'),
     "H8's instrument tests pass"),
    ("h8-window-nonfinite-kept", "H8's reading counts a day whose estimate is not a finite number",
     lambda w: _sub(w / "tools/h8_quotes.py",
                    "        elif isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):\n",
                    "        elif False:\n"),
     "H8's instrument tests pass"),
    ("h8-minimum-ignored", "H8's reading tests a fund with fewer than 30 measured days",
     lambda w: _sub(w / "tools/h8_quotes.py", '    out = {"T": len(d), "measured": len(d) >= minimum}\n',
                    '    out = {"T": len(d), "measured": len(d) >= 3}\n'),
     "H8's instrument tests pass"),
    ("h8-unmeasured-counted", "H8's headline counts a fund that was not measured as showing equivalence",
     lambda w: _sub(w / "tools/h8_quotes.py", "        return dict(out, equivalent=False)\n",
                    "        return dict(out, equivalent=True)\n"),
     "H8's instrument tests pass"),
    ("h8-tost-se-threshold", "H8's equivalence test refuses gaps that vary but whose standard error is below 1e-8",
     lambda w: _sub(w / "tools/h8_quotes.py", "    if max(d) == min(d) or not (math.isfinite(se) and se > 0):\n",
                    "    if not (se and math.isfinite(se) and se > 1e-8):\n"),
     "H8's instrument tests pass"),
    ("h8-no-se-reason-merged", "H8's reading says the gaps do not vary when they vary but have no valid error",
     lambda w: _sub(w / "tools/h8_quotes.py",
                    'out["why"] = "the gaps do not vary: no standard error" if max(d) == min(d) else "no valid standard error"',
                    'out["why"] = "the gaps do not vary: no standard error"'),
     "H8's instrument tests pass"),
    ("h8-pvalue-4dp", "H8's reading prints its fixed-b p-values to four places, so 0.049995 reads as 0.0500",
     lambda w: _sub(w / "tools/h8_quotes.py", "f\"p lower {v['p_lower']:.6f}  p upper {v['p_upper']:.6f}   \"",
                    "f\"p lower {v['p_lower']:.4f}  p upper {v['p_upper']:.4f}   \""),
     "H8's instrument tests pass"),
    ("h8-bound-widened", "H8's reading tests against +/-0.25 instead of the approved +/-0.10",
     lambda w: _sub(w / "tools/h8_quotes.py", "BOUND = 0.10        #", "BOUND = 0.25        #"),
     "H8's instrument tests pass"),
    ("h8-verdict-lag", "H8's reading uses the calibration report's lag 3 instead of the lag rule",
     lambda w: _sub(w / "tools/h8_quotes.py", "    lag = lag_for(len(d))\n", "    lag = 3\n"),
     "H8's instrument tests pass"),
    ("h8-verdict-reps", "H8's reading falls back to 4,000 draws instead of H8's own 200,000",
     lambda w: _sub(w / "tools/h8_quotes.py", "def verdict(g, bound=BOUND, minimum=MIN_DAYS, reps=H8_REPS):",
                    "def verdict(g, bound=BOUND, minimum=MIN_DAYS, reps=4000):"),
     "H8's instrument tests pass"),
    ("h8-window-run-reps", "H8's reading's run falls back to 4,000 draws instead of H8's own 200,000",
     lambda w: _sub(w / "tools/h8_quotes.py", "def window_main(today=None, reps=H8_REPS):",
                    "def window_main(today=None, reps=4000):"),
     "H8's instrument tests pass"),
    ("h8-window-run-reps-hardcoded", "H8's reading's run passes 4,000 draws to each fund's verdict",
     lambda w: _sub(w / "tools/h8_quotes.py", "verdict(g, reps=reps)", "verdict(g, reps=4000)"),
     "H8's instrument tests pass"),
    ("h8-ny-clock", "H8's reading's gate reads the host's date, a day ahead on a UTC runner from 19:00 New York",
     lambda w: _sub(w / "tools/h8_quotes.py", "    today = today or datetime.now(NY).date()\n",
                    "    today = today or date.today()\n"),
     "H8's instrument tests pass"),
    ("h8-rate-unchecked", "H8's reading takes whatever rate the cache gives, 0 when the cache is missing",
     lambda w: _sub(w / "tools/h8_quotes.py", "    r = frozen_rate()\n", "    r = modelfree.risk_free()\n"),
     "H8's instrument tests pass"),
    ("h8-window-not-ready", "H8's reading runs while a window fund-day's OPRA file is still missing",
     lambda w: _sub(w / "tools/h8_quotes.py", "    if gone and today.isoformat() < READ_BY:\n", "    if False:\n"),
     "H8's instrument tests pass"),
    ("h8-ready-deadline-late", "H8's reading still waits on 12 Feb, the day item 9 says it reads what is in",
     lambda w: _sub(w / "tools/h8_quotes.py", "    if gone and today.isoformat() < READ_BY:\n",
                    "    if gone and today.isoformat() <= READ_BY:\n"),
     "H8's instrument tests pass"),
    ("h8-ready-waits-after-close", "H8's reading waits for the OPRA file of a day recorded after the close",
     lambda w: _sub(w / "tools/h8_quotes.py", "    due = sorted((s, d) for d, s in free if d not in late)\n",
                    "    due = sorted((s, d) for d, s in free)\n"),
     "H8's instrument tests pass"),
    ("h8-window-opens-early", "H8's reading runs before its window has closed",
     lambda w: _sub(w / "tools/h8_quotes.py", "    if today.isoformat() <= WINDOW[1]:\n", "    if False:\n"),
     "H8's instrument tests pass"),
    ("h8-window-empty-reading", "H8's reading reports an empty reading as 0 of 8 instead of refusing it",
     lambda w: _sub(w / "tools/h8_quotes.py", '    if not any(g["gaps"] for g in groups.values()):\n', "    if False:\n"),
     "H8's instrument tests pass"),
    ("h8-window-keep-dropped", "H8's reading asks for every day on disk, not its window's",
     lambda w: _sub(w / "tools/h8_quotes.py", "fund_days(sym, r, keep=in_window) for sym in FUNDS}",
                    "fund_days(sym, r) for sym in FUNDS}"),
     "H8's instrument tests pass"),
    ("h8-calibration-reads-window", "H8's calibration report summarises window days before the reading",
     lambda w: _sub(w / "tools/h8_quotes.py", "fund_days(sym, r, keep=before_window)]", "fund_days(sym, r)]"),
     "H8's instrument tests pass"),
    ("h8-keep-ignored", "H8's fund-days open a day their keep refuses",
     lambda w: _sub(w / "tools/h8_quotes.py", "        if keep is not None and not keep(day):\n", "        if False:\n"),
     "H8's instrument tests pass"),
    # H8's descriptive readings over the window (2 Dec 2026): items 5 and 7, each rule broken alone.
    ("h8-quotes-band-widened", "H8's item 5 takes contracts outside moneyness 0.98-1.02",
     lambda w: _sub(w / "tools/h8_quotes.py", "ATM_MONEYNESS, ATM_DTE = (0.98, 1.02), (20, 45)",
                    "ATM_MONEYNESS, ATM_DTE = (0.97, 1.03), (20, 45)"),
     "H8's instrument tests pass"),
    ("h8-quotes-days-widened", "H8's item 5 takes contracts outside 20-45 days",
     lambda w: _sub(w / "tools/h8_quotes.py", "ATM_MONEYNESS, ATM_DTE = (0.98, 1.02), (20, 45)",
                    "ATM_MONEYNESS, ATM_DTE = (0.98, 1.02), (19, 46)"),
     "H8's instrument tests pass"),
    ("h8-quotes-not-vega", "H8's item 5 reports price differences instead of volatility points",
     lambda w: _sub(w / "tools/h8_quotes.py", "out.append(((fb - ob) / vg, (fa - oa) / vg, ((fb + fa) - (ob + oa)) / 2.0 / vg))",
                    "out.append(((fb - ob), (fa - oa), ((fb + fa) - (ob + oa)) / 2.0))"),
     "H8's instrument tests pass"),
    ("h8-quotes-means", "H8's item 5 prints means instead of medians",
     lambda w: _sub(w / "tools/h8_quotes.py", "    b, a, m = (st.median(g[i] for g in q) for i in range(3))",
                    "    b, a, m = (st.mean(g[i] for g in q) for i in range(3))"),
     "H8's instrument tests pass"),
    ("h8-quotes-not-carried", "H8's fund-days lose item 5's contracts",
     lambda w: _sub(w / "tools/h8_quotes.py", '    out["Q"] = quote_gaps(band, at_t)', '    out["Q"] = []'),
     "H8's instrument tests pass"),
    ("h8-quotes-snapshot-price", "H8's item 5 takes OPRA's quote at the snapshot minute, not at each free quote's time",
     lambda w: _sub(w / "tools/h8_quotes.py", '    out["Q"] = quote_gaps(band, at_t)', '    out["Q"] = quote_gaps(band, at_s)'),
     "H8's instrument tests pass"),
    ("h8-descriptive-pilot-days", "H8's descriptive readings take in days before the window",
     lambda w: _sub(w / "tools/h8_quotes.py", "by_day(f, [(d, x) for d, x in days_by_fund.get(f, ()) if in_window(d)])",
                    "by_day(f, list(days_by_fund.get(f, ())))"),
     "H8's instrument tests pass"),
    ("h8-descriptive-not-printed", "H8's reading leaves out its descriptive readings",
     lambda w: _sub(w / "tools/h8_quotes.py", "    print(descriptive_report(days))\n", ""),
     "H8's instrument tests pass"),
    # The follow-up review of H8's reading (2 Dec 2026): each of its fixes in tools/h8_quotes.py, broken alone.
    ("h8-rate-rounded", "H8's reading takes a rate that only rounds to the frozen 3.910% (3.9104%)",
     lambda w: _sub(w / "tools/h8_quotes.py", "    if not (number and abs(100 * r - rv.FROZEN_RATE_PCT) < 1e-9):\n",
                    '    if not (number and rv.rate_ok(f"{100 * r:.3f}")):\n'),
     "H8's instrument tests pass"),
    ("h8-rate-source-inherited", "H8's reading takes its rate from wherever the caller's FRED_KEY points, not the cache",
     lambda w: _sub(w / "tools/h8_quotes.py", '    os.environ["FRED_KEY"] = "use-cache"\n', ""),
     "H8's instrument tests pass"),
    ("h8-copy-file-read", "H8's fund-days read a copy of a day's OPRA file saved under another name",
     lambda w: _sub(w / "tools/h8_quotes.py", '        day = f.stem[len(f"OPRA_{sym}_"):]\n',
                    '        day = f.stem.split("_")[-1]\n'),
     "H8's instrument tests pass"),
    ("h8-dir-read-as-file", "H8's fund-days take a folder named like a day's OPRA file for the file",
     lambda w: _sub(w / "tools/h8_quotes.py", "        if not f.is_file():\n", "        if False:\n"),
     "H8's instrument tests pass"),
    ("h8-empty-band-opens-opra", "H8's fund-days open the OPRA file of a day with no free band",
     lambda w: _sub(w / "tools/h8_quotes.py", "        if not band:\n            continue\n", ""),
     "H8's instrument tests pass"),
    ("h8-ready-dir-counts", "H8's reading's wait counts a folder named like a day's OPRA file as the file",
     lambda w: _sub(w / "tools/h8_quotes.py",
                    '    gone = [(s, d) for s, d in due if not (ore.DATA_DIR / f"OPRA_{s}_{d}.csv").is_file()]\n',
                    '    gone = [(s, d) for s, d in due if not (ore.DATA_DIR / f"OPRA_{s}_{d}.csv").exists()]\n'),
     "H8's instrument tests pass"),
    ("h8-empty-reading-unlisted", "H8's reading refuses an empty reading without naming the OPRA files still missing",
     lambda w: _sub(w / "tools/h8_quotes.py", '"set?); an empty reading is not 0 of 8 - nothing to report. " + still)',
                    '"set?); an empty reading is not 0 of 8 - nothing to report.")'),
     "H8's instrument tests pass"),
    ("h8-dup-off-calendar-refused", "H8's reading is stopped by two readings on a day off its calendar (25 Dec)",
     lambda w: _sub(w / "tools/h8_quotes.py",
                    "        got = by_day(sym, [(d, x) for d, x in days_by_fund.get(sym, ()) if d in on])\n",
                    "        got = by_day(sym, days_by_fund.get(sym, ()))\n"),
     "H8's instrument tests pass"),
    ("h8-calendar-one-pass", "H8's reading reads its calendar twice, so a calendar given as an iterator loses its days",
     lambda w: _sub(w / "tools/h8_quotes.py", "    expected = sorted(set(window_days() if calendar is None else calendar))\n",
                    "    expected = window_days() if calendar is None else calendar\n"),
     "H8's instrument tests pass"),
    ("h8-nonfinite-feed-unnamed", "H8's reading says an estimate is not a finite number without naming whose",
     lambda w: _sub(w / "tools/h8_quotes.py", '[f"the {f} estimate is not a finite number" for f in bad',
                    '["an estimate is not a finite number" for f in bad'),
     "H8's instrument tests pass"),
    ("h8-absent-hides-nonfinite", "H8's reading names only one problem of a day with one feed absent, the other not finite",
     lambda w: _sub(w / "tools/h8_quotes.py", '    return ", and ".join(parts)\n', "    return parts[0]\n"),
     "H8's instrument tests pass"),
    ("h8-inventory-read-early", "H8's reading reads the free inventory before its date and rate gates",
     lambda w: _sub(w / "tools/h8_quotes.py", "    today = today or datetime.now(NY).date()\n",
                    "    today = today or datetime.now(NY).date()\n    ore.h8_days()\n"),
     "H8's instrument tests pass"),
    ("h8-cli-window-runs-calibration", "H8's command line runs the calibration report for --window",
     lambda w: _sub(w / "tools/h8_quotes.py", '    return window_main() if argv == ["--window"] else main()\n',
                    "    return main()\n"),
     "H8's instrument tests pass"),
    ("h8-cli-unknown-flag-runs", "H8's command line runs on an unknown flag instead of refusing it",
     lambda w: _sub(w / "tools/h8_quotes.py", '    if argv not in ([], ["--window"]):\n', "    if False:\n"),
     "H8's instrument tests pass"),
    ("timing-reads-ahead", "the index-timing reader takes a bar whose second has not ended by the snapshot minute",
     lambda w: _sub(w / "tools/index_timing.py", "if ts + ONE_SECOND <= T:", "if ts <= T:"),
     "the index-timing reader's tests pass"),
    ("timing-stale-index", "the index-timing reader fills a day from an index value more than 60 s old",
     lambda w: _sub(w / "tools/index_timing.py", "    if T - ts > MAX_AGE:\n", "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-seal-unchecked", "the index-timing reader reads a sealed file without checking its sha256",
     lambda w: _sub(w / "tools/index_timing.py", "    if hashlib.sha256(raw).hexdigest() != want:\n", "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-opens-before-verdicts", "the index-timing reader opens the sealed files before both verdicts are recorded",
     lambda w: _sub(w / "tools/index_timing.py", "    if not verdicts_recorded():\n", "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-gate-either", "the index-timing reader opens the sealed files once EITHER verdict is recorded",
     lambda w: _sub(w / "tools/index_timing.py", "rv.MARK_H5E_FINAL in rv.H5.read_text() and rv.MARK_H7",
                    "rv.MARK_H5E_FINAL in rv.H5.read_text() or rv.MARK_H7"),
     "the index-timing reader's tests pass"),
    ("timing-lost-file-unchecked", "the index-timing reader reads a sealed day file missing from disk as a day not covered",
     lambda w: _sub(w / "tools/index_timing.py", "    if gone:\n", "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-reference-exit-ignored", "the index-timing reader accepts a reference run that failed",
     lambda w: _sub(w / "tools/index_timing.py", "    if code != 0:\n", "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-rate-unchecked", "the index-timing reader rebuilds the readings at a rate other than the frozen one",
     lambda w: _sub(w / "tools/index_timing.py", '    if not rv.rate_ok(f"{100 * r:.3f}"):\n', "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-printed-rate-unchecked", "the index-timing reader accepts modelfree's output at another rate",
     lambda w: _sub(w / "tools/index_timing.py", "    if not rv.rate_ok(rf):\n", "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-empty-agreement", "the index-timing reader calls two empty H5e sides an agreement",
     lambda w: _sub(w / "tools/index_timing.py", "    if not printed and not mine:\n", "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-key-kept", "the index-timing reader keeps a real FRED key, which can fetch today's rate",
     lambda w: _sub(w / "tools/index_timing.py", 'os.environ["FRED_KEY"] = "use-cache"',
                    'os.environ.setdefault("FRED_KEY", "use-cache")'),
     "the index-timing reader's tests pass"),
    ("timing-default-widened", "the index-timing reader's default reads an index beyond OVX and GVZ",
     lambda w: _sub(w / "tools/index_timing.py", "def bars(path, sealed, indices=INDICES):",
                    'def bars(path, sealed, indices=INDICES + ("VIX",)):'),
     "the index-timing reader's tests pass"),
    ("timing-h7-record-unchecked", "the index-timing reader measures without checking H7's days against its recorded reading",
     lambda w: _sub(w / "tools/index_timing.py", "    bad = h7_recorded_check(readings, h7_text)\n", "    bad = []\n"),
     "the index-timing reader's tests pass"),
    ("timing-h7-count-unchecked", "the index-timing reader accepts fewer H7 days than the recorded reading counted",
     lambda w: _sub(w / "tools/index_timing.py", "        if len(got) != int(n):\n", "        if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-h7-mean-unchecked", "the index-timing reader accepts H7 means that differ from the recorded ones",
     lambda w: _sub(w / "tools/index_timing.py", "abs(round(val, 3) - float(m)) > 0.00051", "abs(round(val, 3) - float(m)) > 0.5"),
     "the index-timing reader's tests pass"),
    ("timing-h7-dates-unchecked", "the index-timing reader accepts other H7 days than the recorded reading's, at the same count",
     lambda w: _sub(w / "tools/index_timing.py", "        if mine != want[sym]:\n", "        if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-h7-gap-dates-compared", "the index-timing reader refuses an H7 day both sides count on a date accepted as a gap",
     lambda w: _sub(w / "tools/index_timing.py", "        mine = set(days[ix]) - gaps\n", "        mine = set(days[ix])\n"),
     "the index-timing reader's tests pass"),
    ("timing-h7-reads-past-block", "the index-timing reader takes a later note's days as the H7 verdict's days not counted",
     lambda w: _sub(w / "tools/index_timing.py", "    blk = recorded[i:j if j > 0 else len(recorded)]\n",
                    "    blk = recorded[i:]\n"),
     "the index-timing reader's tests pass"),
    ("timing-h7-nonfinite", "the index-timing reader lets an H7 mean that is not a finite number pass",
     lambda w: _sub(w / "tools/index_timing.py", "        elif got and not math.isfinite(val):", "        elif False:"),
     "the index-timing reader's tests pass"),
    ("timing-h7-empty-agreement", "the index-timing reader calls two empty H7 sides an agreement",
     lambda w: _sub(w / "tools/index_timing.py",
                    '    if not any(days.values()) and all(n == "0" for _m, n in rec.values()):\n', "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-h5e-record-unchecked", "the index-timing reader measures without checking H5e's days against its FINAL reading",
     lambda w: _sub(w / "tools/index_timing.py", "    bad = h5e_recorded_check(readings, h5_text)\n", "    bad = []\n"),
     "the index-timing reader's tests pass"),
    ("timing-h5e-record-gap-unchecked", "the index-timing reader accepts an H5e gap that differs from the recorded one",
     lambda w: _sub(w / "tools/index_timing.py", "        elif abs(round(mine[d], 2) - rec[d]) > 0.0051:\n",
                    "        elif False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-h5e-record-nonfinite", "the index-timing reader lets an H5e gap that is not a finite number pass the record",
     lambda w: _sub(w / "tools/index_timing.py", "        if not math.isfinite(mine[d]):\n", "        if False:\n"),
     "the index-timing reader's tests pass"),
    ("timing-h5e-cross-nonfinite", "the index-timing reader lets an H5e gap that is not a finite number pass modelfree's",
     lambda w: _sub(w / "tools/index_timing.py", "        if not all(math.isfinite(v) for v in mine[d].values()):",
                    "        if False:"),
     "the index-timing reader's tests pass"),
    ("timing-group-vanishes", "the index-timing reader's report drops a reading that has no counted day",
     lambda w: _sub(w / "tools/index_timing.py", "measure(readings, days, GROUPS)", "measure(readings, days)"),
     "the index-timing reader's tests pass"),
    ("timing-h5e-reads-first-verdict", "the index-timing reader checks H5e's days against the FIRST verdict's gap line",
     lambda w: _sub(w / "tools/index_timing.py", "    i = recorded.find(rv.MARK_H5E_FINAL)\n",
                    "    i = 0 if rv.MARK_H5E_FINAL in recorded else -1\n"),
     "the index-timing reader's tests pass"),
    ("timing-h5e-record-empty-agreement", "the index-timing reader calls an empty FINAL reading and no H5e day an agreement",
     lambda w: _sub(w / "tools/index_timing.py", "    if not rec and not mine:\n", "    if False:\n"),
     "the index-timing reader's tests pass"),
    ("h8index-opens-before-window", "H8's index reading opens its files before the window closes",
     lambda w: _sub(w / "tools/h8_index.py", "    if today.isoformat() <= WINDOW[1]:\n", "    if False:\n"),
     "H8's index reading's tests pass"),
    ("h8index-reads-timing-folder", "H8's index reading reads the timing plan's sealed folder",
     lambda w: _sub(w / "tools/h8_index.py", "    if folder.resolve() == it.DBIX_DIR.resolve():\n", "    if False:\n"),
     "H8's index reading's tests pass"),
    ("h8index-one-feed-day", "H8's index reading names the wrong feed on a day on which only one feed has an estimate",
     lambda w: _sub(w / "tools/h8_index.py", '        why = h8q.estimate_problem(x["free"], x["opra"])\n',
                    '        why = h8q.estimate_problem(x["opra"], x["free"])\n'),
     "H8's index reading's tests pass"),
    ("h8index-window-ignored", "H8's index reading takes fund-days from outside H8's window",
     lambda w: _sub(w / "tools/h8_index.py", '        if x["day"] not in expected:\n', "        if False:\n"),
     "H8's index reading's tests pass"),
    ("h8index-duplicate-kept", "H8's index reading measures one fund-day twice",
     lambda w: _sub(w / "tools/h8_index.py",
                    """            raise SystemExit(f"h8_index: {x['fund']} has two fund-days for {x['day']}; nothing was reported.")\n""",
                    "            pass\n"),
     "H8's index reading's tests pass"),
    ("h8index-pilot-fund-days", "H8's index reading opens every fund-day on disk, pilot days included",
     lambda w: _sub(w / "tools/h8_index.py", "h8q.fund_days(sym, r, keep=in_window)]", "h8q.fund_days(sym, r)]"),
     "H8's index reading's tests pass"),
    ("h8index-pilot-bars", "H8's index reading parses every sealed index file, pilot days included",
     lambda w: _sub(w / "tools/h8_index.py", "            if in_window(day)}\n", "            }\n"),
     "H8's index reading's tests pass"),
    ("h8index-utc-clock", "H8's index reading's gate reads the host's date, a day ahead on a UTC runner",
     lambda w: _sub(w / "tools/h8_index.py", "    today = today or datetime.now(h8q.NY).date()",
                    "    today = today or date.today()"),
     "H8's index reading's tests pass"),
    ("h8index-rate-unchecked", "H8's index reading takes whatever rate the cache gives",
     lambda w: _sub(w / "tools/h8_index.py", '    r = h8q.frozen_rate("h8_index")\n', "    r = modelfree.risk_free()\n"),
     "H8's index reading's tests pass"),
    ("h8index-no-window-file", "H8's index reading goes on with no index file for any window day",
     lambda w: _sub(w / "tools/h8_index.py", "    if not days:\n", "    if False:\n"),
     "H8's index reading's tests pass"),
    ("h8index-day-dropped", "H8's index reading drops a window day it has no fund-day for, instead of listing it",
     lambda w: _sub(w / "tools/h8_index.py", """                g["missing"].append((day, "no fund-day from H8's files" if day in days else\n"""
                    """                                     "neither a fund-day from H8's files nor an index file"))\n""",
                    "                pass\n"),
     "H8's index reading's tests pass"),
    ("h8index-reads-near", "H8's index reading takes the bar nearest T, which may be printed after it",
     lambda w: _sub(w / "tools/h8_index.py", '        I, why = it.index_at(series, x["T"])\n',
                    '        I, why = it.index_near(series, x["T"]), "none within 15 s"\n'),
     "H8's index reading's tests pass"),
    ("timing-nonfinite-index", "the index-timing reader takes a close that is not a finite number as the index",
     lambda w: _sub(w / "tools/index_timing.py", "    if not math.isfinite(close):", "    if False:"),
     "the index-timing reader's tests pass"),
    ("h8index-nonfinite-estimate", "H8's index reading counts a day whose estimate is not a finite number",
     lambda w: _sub(w / "tools/h8_index.py", '        why = h8q.estimate_problem(x["free"], x["opra"])\n',
                    '        why = h8q.estimate_problem(x["free"], x["opra"]) if None in (x["free"], x["opra"]) else None\n'),
     "H8's index reading's tests pass"),
    ("h8index-uncovered-hides-estimate", "H8's index reading hides a bad estimate behind a missing index file",
     lambda w: _sub(w / "tools/h8_index.py",
                    "            if why:    # both reasons named, the day still counted once (2 Dec 2026, night: Ergo, "
                    "confirmed here)\n",
                    "            if False:\n"),
     "H8's index reading's tests pass"),
    ("h8index-calendar-ignored", "H8's index reading loses a trading day missing from both its sources",
     lambda w: _sub(w / "tools/h8_index.py", "    expected = set(window_days() if calendar is None else calendar)\n",
                    "    expected = set(days)\n"),
     "H8's index reading's tests pass"),
    ("site-preview-raster-unchecked", "the preview check passes a whole PNG with no pixels in it",
     lambda w: _sub(w / "tools/pressure_test.py", "    if len(raw) != h * line or any(raw[i] > 4 for i in range(0, len(raw), line)):\n",
                    "    if False:\n"),
     "the preview check refuses a truncated or damaged image"),
    ("site-preview-png-unchecked", "the preview check passes an image that ends early",
     lambda w: _sub(w / "tools/pressure_test.py", '    if i != len(b) or not kinds or kinds[0] != b"IHDR" or kinds[-1] != b"IEND" or not idat:\n',
                    "    if not kinds:\n"),
     "the preview check refuses a truncated or damaged image"),
    ("h11-bar-moved", "H11 judges Apple against a bar that is not H3's",
     lambda w: _sub(w / "tools/h11_reader.py", 'BAR, ALPHA = h3_scorer.H3A_BAR, h3_scorer.ALPHA',
                    'BAR, ALPHA = 1.5, h3_scorer.ALPHA'),
     "H11's reader passes its known-answer tests"),
    ("h11-old-window-longer", "H11 reads Apple past H3's own days",
     lambda w: _sub(w / "tools/h11_reader.py", 'OLD = ("2026-09-14", "2026-11-11")',
                    'OLD = ("2026-09-14", "2026-11-13")'),
     "H11's reader passes its known-answer tests"),
    ("h11-new-window-early", "H11's new days start before the recorder fixes",
     lambda w: _sub(w / "tools/h11_reader.py", 'NEW = ("2027-02-01", "2027-03-30")',
                    'NEW = ("2027-01-25", "2027-03-30")'),
     "H11's reader passes its known-answer tests"),
    ("h11-min-days", "H11 judges a name on a dozen days",
     lambda w: _sub(w / "tools/h11_reader.py", 'MIN_DAYS = 30 ',
                    'MIN_DAYS = 12 '),
     "H11's reader passes its known-answer tests"),
    ("h11-after-close-kept", "H11 counts the day recorded after the close",
     lambda w: _sub(w / "tools/h11_reader.py", '        if d in late:\n',
                    '        if False:\n'),
     "H11's reader passes its known-answer tests"),
    ("h11-day-dropped", "H11 skips a day with no snapshot in silence",
     lambda w: _sub(w / "tools/h11_reader.py", '            out[d] = "no snapshot"\n',
                    '            continue\n'),
     "H11's reader passes its known-answer tests"),
    ("h11-other-names", "H11 reads every stock's rows as one name's",
     lambda w: _sub(w / "tools/h11_reader.py", '        if x["symbol"] == symbol:\n            by_day',
                    '        if True:\n            by_day'),
     "H11's reader passes its known-answer tests"),
    ("h11-bad-close-kept", "H11 measures a gap from a close that is not a number",
     lambda w: _sub(w / "tools/h11_reader.py", 'return c if c is not None and math.isfinite(c) and c > 0 else None',
                    'return c'),
     "H11's reader passes its known-answer tests"),
    ("h11-mean-alone", "H11 passes a mean under the bar that the test cannot tell from it",
     lambda w: _sub(w / "tools/h11_reader.py", '"HOLDS" if out["p"] < ALPHA else "FAILS"',
                    '"HOLDS" if out["mean_abs"] < BAR else "FAILS"'),
     "H11's reader passes its known-answer tests"),
    ("h11-frozen-gaps-hold", "H11 passes gaps that never move, as if they were a test",
     lambda w: _sub(w / "tools/h11_reader.py", '    if min(size) == max(size) or out[',
                    '    if out['),
     "H11's reader passes its known-answer tests"),
    ("h11-five-minimum", "H11 pools the five with a fund short of its days",
     lambda w: _sub(w / "tools/h11_reader.py", 'if sum(x[1] == s for x in scored) < MIN_DAYS]',
                    'if sum(x[1] == s for x in scored) < 1]'),
     "H11's reader passes its known-answer tests"),
    ("h11-record-unchecked", "H11 shows Apple's number though the five do not give H3's record",
     lambda w: _sub(w / "tools/h11_reader.py", '    if off:\n        raise',
                    '    if False:\n        raise'),
     "H11's reader passes its known-answer tests"),
    ("h11-draft-runs", "H11 is read from a draft with no registration date",
     lambda w: _sub(w / "tools/h11_reader.py", '    if not re.search(r"^\\*\\*Registered:\\*\\* \\d{4}-\\d{2}-\\d{2}", text, re.M):',
                    '    if not text:'),
     "H11's reader passes its known-answer tests"),
    ("h11-pin-unchecked", "H11 is read by a reader its registration does not pin",
     lambda w: _sub(w / "tools/h11_reader.py", '    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() not in text:',
                    '    if False:'),
     "H11's reader passes its known-answer tests"),
    ("h11-gate-skipped", "H11's reading opens its files without looking for a registration",
     lambda w: _sub(w / "tools/h11_reader.py", '    if not a.check:\n        registered()\n',
                    ''),
     "H11's reader passes its known-answer tests"),
    ("h11-opens-early", "H11's new days can be read before the last of them closes",
     lambda w: _sub(w / "tools/h11_reader.py", 'OPENS, READ_BY = "2027-03-31"',
                    'OPENS, READ_BY = "2027-03-30"'),
     "H11's reader passes its known-answer tests"),
    ("h11-host-clock", "H11's gate reads the host's date, a day ahead on a UTC runner",
     lambda w: _sub(w / "tools/h11_reader.py", '    today = now.astimezone(NY).date().isoformat()',
                    '    today = now.date().isoformat()'),
     "H11's reader passes its known-answer tests"),
    ("h11-close-not-awaited", "H11's new days are read before every index has its last close",
     lambda w: _sub(w / "tools/h11_reader.py", '    if gone and today < READ_BY:',
                    '    if False:'),
     "H11's reader passes its known-answer tests"),
    ("h11-rate-unchecked", "H11 takes whatever rate the cache gives",
     lambda w: _sub(w / "tools/h11_reader.py", '    r = frozen_rate("h11_reader")\n',
                    '    r = modelfree.risk_free()\n'),
     "H11's reader passes its known-answer tests"),
    ("h11-check-looks", "H11's plumbing check sets Apple's estimate beside Cboe's index",
     lambda w: _sub(w / "tools/h11_reader.py", '            est = {d for d, e in estimates(rows, s, window, r).items() if not isinstance(e, str)}',
                    '            est = {d for d, *_ in readings(rows, closes, s, i, window, r)[0]}'),
     "H11's reader passes its known-answer tests"),
    ("h11-level-printed", "H11 prints Apple's average index level",
     lambda w: _sub(w / "tools/h11_reader.py", 'f"   H3c\'s line, fitted on the five funds alone, gives {line:.3f} points at Apple\'s average index level "',
                    'f"   H3c\'s line, fitted on the five funds alone, gives {line:.3f} points at {sum(c for *_x, c in counted) / len(counted):.2f} "'),
     "H11's reader passes its known-answer tests"),
    ("h11-label-dropped", "H11a is printed without saying its data came before the test",
     lambda w: _sub(w / "tools/h11_reader.py", '"H11a is a secondary-data analysis: its days were recorded before the test was registered."',
                    '"H11a:"'),
     "H11's reader passes its known-answer tests"),
    ('h5d-window-longer', 'H5d reads past the end Gabriel named',
     lambda w: _sub(w / "tools/h5d_reader.py", 'WINDOW = ("2026-09-18", "2026-11-11")',
                    'WINDOW = ("2026-09-18", "2026-12-24")'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-minimum', 'H5d is judged on three underlying-days',
     lambda w: _sub(w / "tools/h5d_reader.py", 'MIN_DAYS, FLAT = 10, 0.05',
                    'MIN_DAYS, FLAT = 3, 0.05'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-limit-moved', 'H5d lets half a point pass where no bid is empty',
     lambda w: _sub(w / "tools/h5d_reader.py", 'MIN_DAYS, FLAT = 10, 0.05',
                    'MIN_DAYS, FLAT = 10, 0.5'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-in-the-money', 'H5d counts in-the-money contracts as wings',
     lambda w: _sub(w / "tools/h5d_reader.py", 'sum(out_of_the_money(x) for x in empty), len(empty)',
                    'len(empty), len(empty)'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-after-close-kept', 'H5d counts the day recorded after the close',
     lambda w: _sub(w / "tools/h5d_reader.py", '"recorded after the close" if day in LATE else ',
                    ''),
     "H5d's reader passes its known-answer tests"),
    ('h5d-uncovered-kept', 'H5d counts a day whose wide rows miss a leg',
     lambda w: _sub(w / "tools/h5d_reader.py", '    if any(w > 0 and d not in widened for d, w in weights.items()):\n',
                    '    if False:\n'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-averages-left-in', 'H5d compares dates with each other, not names within a date',
     lambda w: _sub(w / "tools/h5d_reader.py", 'mx, my = (sum(q[k] for q in g) / len(g) for k in ("empty", "inflation"))',
                    'mx, my = 0.0, 0.0'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-not-clustered', 'H5d takes every underlying-day as independent of its date',
     lambda w: _sub(w / "tools/h5d_reader.py", 'h3_scorer.cluster_t(x, y, days)',
                    'h3_scorer.cluster_t(x, y, list(range(len(x))))'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-either-side', 'H5d gives a slope the wrong way the same p as the right way',
     lambda w: _sub(w / "tools/h5d_reader.py", 'out["p"] = two / 2 if out["t"] > 0 else 1 - two / 2',
                    'out["p"] = two / 2'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-sign-is-enough', 'H5d holds on any slope above nought, significant or not',
     lambda w: _sub(w / "tools/h5d_reader.py", '"HOLDS" if p < ALPHA else "FAILS"',
                    '"HOLDS" if out["slope"]["b"] > 0 else "FAILS"'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-second-half-dropped', 'H5d holds though its second half fails',
     lambda w: _sub(w / "tools/h5d_reader.py", '"FAILS" if "FAILS" in both else "HOLDS" if both == ("HOLDS", "HOLDS") else "NOT MEASURED"',
                    'out["first"]'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-nothing-to-measure', "H5d's second half holds with no day to judge it on",
     lambda w: _sub(w / "tools/h5d_reader.py", '"NOT MEASURED" if not free else "HOLDS"',
                    '"HOLDS" if not free else "HOLDS"'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-report-unchecked', 'H5d is shown though it does not agree with the registered report',
     lambda w: _sub(w / "tools/h5d_reader.py", '    if off:\n',
                    '    if False:\n'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-log-unchecked', 'H5d is read by a reader its log does not name',
     lambda w: _sub(w / "tools/h5d_reader.py", '    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() not in path.read_text(encoding="utf-8"):\n',
                    '    if False:\n'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-gate-skipped', "H5d's reading opens its files without looking at the log",
     lambda w: _sub(w / "tools/h5d_reader.py", '    if a.read:\n        logged()\n',
                    ''),
     "H5d's reader passes its known-answer tests"),
    ('h5d-rate-unchecked', 'H5d takes whatever rate the cache gives',
     lambda w: _sub(w / "tools/h5d_reader.py", '    r = frozen_rate("h5d_reader")\n',
                    '    r = modelfree.risk_free()\n'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-check-looks', "H5d's plumbing check prints the reading",
     lambda w: _sub(w / "tools/h5d_reader.py", '    print((report if a.read else counts)(surface, wide, r))\n',
                    '    print(report(surface, wide, r))\n'),
     "H5d's reader passes its known-answer tests"),
    ('h5d-late-unsaid', 'H5d is printed without saying its window was named after the data',
     lambda w: _sub(w / "tools/h5d_reader.py", 'A late "\n         "reading: the window\'s end was named on 25 Dec 2026, after the data."',
                    '"\n         ""'),
     "H5d's reader passes its known-answer tests"),
    ("panel-old-quotes-unsaid", "a day whose at-the-money quotes are mostly old is recorded without a word",
     lambda w: _sub(w / "tools/panel_health.py", "    if 100.0 * len(old) > ATM_OLD_PCT * len(at):", "    if False:"),
     "panel_health warns when over a tenth of the newest day's at-the-money quotes are old"),
    ("panel-old-quotes-by-middle", "old quotes are judged against the day's middle stamp, which most of them can hide",
     lambda w: _sub(w / "tools/panel_health.py", "    old = [max(at) - m for m in at if max(at) - m > STALE_QUOTE_MIN]",
                    "    mid = sorted(at)[len(at) // 2]\n    old = [mid - m for m in at if mid - m > STALE_QUOTE_MIN]"),
     "panel_health warns when over a tenth of the newest day's at-the-money quotes are old"),
    ("h8index-reseals", "H8's seal writer seals a file name a second time, under a new hash",
     lambda w: _sub(w / "tools/h8_index.py", "    if name in have:\n", "    if False:\n"),
     "H8's index reading's tests pass"),
    ("h8index-own-window", "H8's index reading keeps its own copy of the window, the old 1 Dec one",
     lambda w: _sub(w / "tools/h8_index.py", "WINDOW = h8q.WINDOW   ", 'WINDOW = ("2026-12-01", ore.H8_END)   '),
     "H8's index reading's tests pass"),
    ("site-option-symbol", "a raw option symbol is pasted onto the site",
     lambda w: _sub(w / "index.html", "<tr><td>18 Sep</td><td>USO</td><td>138</td>",
                    "<tr><td>18 Sep</td><td>USO261016P00119000</td><td>138</td>"),
     "no raw OPRA data on the site"),
    ("site-preview-image-missing", "a page's link preview names an image that is not in the repository",
     lambda w: _sub(w / "tools/monitor.html", 'volrec/og/monitor.png">', 'volrec/og/instrument.png">'),
     "each page's link preview names its own title, description, address and a 1200x630 image"),
    ("site-preview-description-drifts", "the home page's link preview says something other than its description",
     lambda w: _sub(w / "index.html", '<meta property="og:description" content="A zero-budget',
                    '<meta property="og:description" content="A free'),
     "each page's link preview names its own title, description, address and a 1200x630 image"),
    ("site-code-loads-opra", "the site's code starts loading OPRA data",
     lambda w: _sub(w / "index.html", "  function ledger() {",
                    "  const opraFile = 'data/opra.csv';\n  function ledger() {"),
     "the site's code loads no OPRA data"),
    ("frozen-h5f-script-edited", "the H5f verdict script is edited after the data",
     lambda w: (w / "tools/h5f_pooled.py").write_text((w / "tools/h5f_pooled.py").read_text() + "# tuned\n"),
     "tools/h5f_pooled.py is byte-for-byte the script frozen on 23 Sep"),
    ("verdict-bar-moved", "the verdict writer's H5e bar moves from 0.5 to 0.6",
     lambda w: _sub(w / "tools/record_verdict.py", "H5E_MIN_DAYS, H5E_BAR = 10, 0.5", "H5E_MIN_DAYS, H5E_BAR = 10, 0.6"),
     "the verdict writer carries H5f's and H5e's registered minimums, bar and window"),
    ("h5e-bar-moved-in-estimator", "modelfree's H5e bar moves, so writer and estimator disagree",
     lambda w: _sub(w / "modelfree.py", "H5E_MAX_ABS_GAP = 0.5", "H5E_MAX_ABS_GAP = 0.6"),
     "the verdict writer carries H5f's and H5e's registered minimums, bar and window"),
    ("h3-bar-moved", "H3's registered wide-prediction bracket is widened",
     lambda w: _sub(w / "modelfree.py", 'PREDICTED_LIFT = {"USO": (1.4, 3.2)}', 'PREDICTED_LIFT = {"USO": (1.4, 3.5)}'),
     "H3's wide-prediction bar, controls and first-reading rule are as registered"),
    ("good-friday-misdated", "2027's Good Friday goes back to the wrong date",
     lambda w: _sub(w / "tools/panel_health.py", "date(2027, 3, 26)", "date(2027, 4, 2)"),
     "Good Friday is listed on the right date in every covered year"),
    ("after-close-guard-removed", "the 30 Sep after-close guard is deleted",
     lambda w: _sub(w / "tools/panel_health.py", "clamped = c - 1 <= mid <= c", "clamped = False"),
     "a snapshot whose quotes are pinned to the close's last second FAILS"),
    ("freshness-gains-dependency", "the missed-day alarm starts installing packages",
     lambda w: _sub(w / ".github/workflows/freshness.yml",
                    "      - name: Fail loudly if either panel has gone stale or empty\n",
                    "      - run: pip install requests\n      - name: Fail loudly if either panel has gone stale or empty\n"),
     "freshness still installs nothing"),
    ("databento-retry-removed", "Databento gateway errors stop being retried",
     lambda w: _sub(w / "tools/opra_reference.py", "TRANSIENT = (502, 503, 504)", "TRANSIENT = ()"),
     "a Databento gateway timeout (504, 503) is retried"),
    ("databento-unreleased-422-stops", "Databento's 'not released yet' 422 stops the nightly run again (6 Nov)",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "if r.status_code == 422 and re.search(", "if False and re.search("),
     "Databento's 'not released yet' 422"),
    ("databento-unreleased-any-422", "every Databento 422 is taken for an unreleased day, hiding real errors",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "if r.status_code == 422 and re.search(", "if r.status_code == 422 or re.search("),
     "Databento's 'not released yet' 422"),
    ("databento-unreleased-any-text", "a 422 counts as unreleased when its text merely names the case",
     lambda w: _sub(w / "tools/opra_reference.py", "r'\"case\"\\s*:\\s*\"data_(?:start|end)_after_available_end\"'",
                    "r'data_(?:start|end)_after_available_end'"),
     "Databento's 'not released yet' 422"),
    ("databento-unreleased-start-only", "a window straddling Databento's newest minute stops the run again",
     lambda w: _sub(w / "tools/opra_reference.py", "data_(?:start|end)_after_available_end", "data_start_after_available_end"),
     "Databento's 'not released yet' 422"),
    ("fetch-unreleased-price-crashes", "an unreleased day's price query crashes fetch() again",
     lambda w: _sub(w / "tools/opra_reference.py",
                    'nothing charged - run again tomorrow")\n        return\n    spent = ledger_total()',
                    'nothing charged - run again tomorrow")\n        raise\n    spent = ledger_total()'),
     "a day Databento has not released yet is skipped at the price query"),
    ("fetch-unreleased-swallows-errors", "fetch() takes every refusal at the price query for an unreleased day",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "except NotYetHistorical as e:          # 6 Nov 2026: refused at the price",
                    "except (NotYetHistorical, SystemExit) as e:          # 6 Nov 2026: refused at the price"),
     "any other refusal at the price query still stops the run"),
    ("definitions-unreleased-crashes", "an unreleased day's price query crashes the definitions lookup",
     lambda w: _sub(w / "tools/opra_reference.py",
                    'nothing charged"); return\n    spent = ledger_total()',
                    'nothing charged"); raise\n    spent = ledger_total()'),
     "the definitions lookup skips an unreleased day"),
    ("recorder-guard-removed", "the ATM recorder stops checking the close",
     lambda w: _sub(w / "record.py", 'refuse_after_close("the ATM panel")', 'pass  # guard removed'),
     "both recorders check the close before fetching or writing anything"),
    ("guard-before-done-check", "the guard runs before the already-recorded exit (false failure emails, 5 Oct)",
     lambda w: _sub(w / "record.py", "    done = already_recorded(today)\n",
                    '    refuse_after_close("the ATM panel")\n    done = already_recorded(today)\n'),
     "both recorders check the close before fetching or writing anything"),
    # 26 Nov 2026 (Gabriel's yes): a late backup asks about the New York date before refusing (two false alarms).
    ("late-backup-utc-date", "a late backup reads the runner's UTC date again (24 Nov false alarm)",
     lambda w: _sub(w / "record.py", '(now_utc or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/New_York")).date()',
                    '(now_utc or datetime.now(timezone.utc)).date()'),
     "a late backup reads the New York date: a recorded day past midnight UTC, a holiday or a weekend exits quietly"),
    ("late-backup-hides-missed-day", "a late backup on a missed trading day exits quietly instead of refusing",
     lambda w: _sub(w / "record.py", "    if is_open is False:\n", "    if True:\n"),
     "a late backup on a trading day with no rows is still refused, and so is one whose calendar check fails"),
    ("late-backup-calendar-error-quiet", "a calendar check that errors reads as a holiday",
     lambda w: _sub(w / "record.py", 'calendar check failed ({e}) - refusing as usual")\n        return None\n',
                    'calendar check failed ({e}) - refusing as usual")\n        is_open = False\n'),
     "a late backup on a trading day with no rows is still refused, and so is one whose calendar check fails"),
    ("late-backup-unwired-record", "the ATM recorder no longer asks about the New York date",
     lambda w: _sub(w / "record.py", BLK_R, ""),
     "both recorders ask about the New York date after the already-recorded exit and before refusing"),
    ("late-backup-unwired-surface", "the surface recorder no longer asks about the New York date",
     lambda w: _sub(w / "surface.py", BLK_S, ""),
     "both recorders ask about the New York date after the already-recorded exit and before refusing"),
    ("late-backup-why-reversed", "the ATM recorder exits quietly when nothing explains the late start (26 Nov review)",
     lambda w: _sub(w / "record.py", "        why = closed_day_nothing_missed(already_recorded, lambda d: is_trading_day(session(), d), t_late)\n        if why:\n",
                    "        why = closed_day_nothing_missed(already_recorded, lambda d: is_trading_day(session(), d), t_late)\n        if not why:\n"),
     "both recorders, run after the close with stubs, exit 0 on a holiday or a recorded day and 1 on a missed day, a calendar error or a clock that crosses midnight, fetching and writing nothing"),
    ("late-backup-second-clock-read", "the surface recorder reads the clock again before refusing a late start (26 Nov review)",
     lambda w: _sub(w / "surface.py", '        R.refuse_after_close("the strike surface", late=True)   # no second clock read\n', ""),
     "both recorders, run after the close with stubs, exit 0 on a holiday or a recorded day and 1 on a missed day, a calendar error or a clock that crosses midnight, fetching and writing nothing"),
    ("late-backup-weekend-asks-calendar", "a late weekend run reads rows and asks the calendar (26 Nov review)",
     lambda w: _sub(w / "record.py", "    if day.weekday() >= 5:\n        return f\"{day} (New York) was a weekend - nothing was missed.\"\n", ""),
     "a late backup reads the New York date: a recorded day past midnight UTC, a holiday or a weekend exits quietly"),
    ("late-backup-row-read-crashes", "an unreadable row file crashes the late-start decision (26 Nov review)",
     lambda w: _sub(w / "record.py", "    try:\n        done = recorded(day)\n    except Exception as e:\n", "    try:\n        done = recorded(day)\n    except KeyError as e:\n"),
     "a late backup on a trading day with no rows is still refused, and so is one whose calendar check fails"),
    ("late-backup-bare-exit", "the after-close refusal exits 0 (a bare sys.exit()) (26 Nov follow-up review)",
     lambda w: _sub(w / "record.py", 'on purpose; panel_health reports it.")\n        sys.exit(1)\n', 'on purpose; panel_health reports it.")\n        sys.exit()\n'),
     "both recorders, run after the close with stubs, exit 0 on a holiday or a recorded day and 1 on a missed day, a calendar error or a clock that crosses midnight, fetching and writing nothing"),
    ("late-backup-two-clock-readings", "the ATM recorder's late-start helper reads the clock again (26 Nov follow-up review)",
     lambda w: _sub(w / "record.py", "lambda d: is_trading_day(session(), d), t_late)\n", "lambda d: is_trading_day(session(), d))\n"),
     "both recorders, run after the close with stubs, exit 0 on a holiday or a recorded day and 1 on a missed day, a calendar error or a clock that crosses midnight, fetching and writing nothing"),
    ("late-backup-block-falls-through", "the surface recorder prints the reason but goes on to refuse",
     lambda w: _sub(w / "surface.py", "            print(why)\n            return\n", "            print(why)\n"),
     "both recorders ask about the New York date after the already-recorded exit and before refusing"),
    ("ovx-zero-ask-kept", "the OVX replica stops excluding zero-ask quotes",
     lambda w: _sub(w / "tools/ovx_replicate.py", "if qt[0] == 0 or qt[1] == 0:", "if qt[0] == 0:"),
     "the OVX replica excludes zero-ask quotes"),
    ("ovx-weeklies-allowed", "the OVX replica accepts weekly expiries",
     lambda w: _sub(w / "tools/ovx_replicate.py", "    return exp == third_friday(exp.year, exp.month, holidays)",
                    "    return True"),
     "the OVX replica uses third-Friday monthlies only"),
    ("ovx-tie-highest", "the OVX replica breaks an ATM tie at the highest strike",
     lambda w: _sub(w / "tools/ovx_replicate.py", "mid(quotes[(k, \"P\")])), k))", "mid(quotes[(k, \"P\")])), -k))"),
     "the OVX replica breaks an at-the-money tie at the lowest strike"),
    ("h4-dividends-ignored", "H4 strike 2 stops adjusting the price for dividends",
     lambda w: _sub(w / "hedged.py", "S = [S[i] - (pv_dividends(", "S = [S[i] - 0.0 * (pv_dividends("),
     "hedged.py unit tests pass"),
    ("h4-carry-trading-days", "H4 strike 2 accrues carry per trading day again",
     lambda w: _sub(w / "hedged.py", "step = [(days[i + 1] - days[i]).days / 365.0 for i in range(n - 1)]",
                    "step = [1 / 365.0] * (n - 1)"),
     "hedged.py unit tests pass"),
    ("by-is-bh", "Benjamini-Yekutieli loses its dependence factor (becomes plain BH)",
     lambda w: _sub(w / "analyze.py", "    c = sum(1.0 / i for i in range(1, m + 1))", "    c = 1.0"),
     "under Benjamini-Yekutieli H1 keeps 8 of 11"),
    ("fixed-b-ignores-lag", "the fixed-b p stops using the lag (back to the ordinary t)",
     lambda w: _sub(w / "analyze.py", "    return list(_fixed_b_null(T, max(0, min(lag, T - 1)), reps, seed))",
                    "    return list(_fixed_b_null(T, 0, reps, seed))"),
     "fixed-b p: lag 0 matches the t-test"),
    ("coverage-date-mismatch", "ticker coverage compares a date object with text dates (sees 0 tickers)",
     lambda w: _sub(w / "tools/panel_health.py",
                    '    newest = newest.isoformat() if hasattr(newest, "isoformat") else str(newest)   # day_span gives a date\n', ""),
     "panel_health names every missing ticker"),
    ("h7-cap-ignored", "H7's own spending cap stops being applied",
     lambda w: _sub(w / "tools/opra_reference.py", "    if spent_monthly + cost > H7_BUDGET_USD:", "    if False:"),
     "H7's monthly-leg OPRA purchases stop at their own"),
    ("h8-cap-ignored", "H8's own spending cap stops being applied",
     lambda w: _sub(w / "tools/opra_reference.py", "    if spent_h8 + cost > H8_BUDGET_USD:", "    if False:"),
     "H8's OPRA purchases stop at their own"),
    ("h8-trim-drops-header", "H8's purchase trim drops Databento's header line",
     lambda w: _sub(w / "tools/opra_reference.py", "    out = [lines[0]]\n", "    out = []\n"),
     "H8's instrument tests pass"),
    ("lab-cap-ignored", "the lab's own spending cap stops being applied",
     lambda w: _sub(w / "lab/fetch_lab.py", "    if spent + cost > LAB_BUDGET_USD:", "    if False:"),
     "lab/ OPRA purchases stop at their own"),
    ("lab-date-range-ignored", "the lab may buy days inside a registered window",
     lambda w: _sub(w / "lab/fetch_lab.py", "    return LAB_START <= day <= LAB_END", "    return True"),
     "lab/ purchases refused outside"),
    ("lab-margin-ignores-otm", "the margin rule forgets to subtract the out-of-the-money amount",
     lambda w: _sub(w / "lab/margin.py", "    otm = max(S - K, 0.0)", "    otm = 0.0"),
     "lab/ tests pass"),
    ("lab-raw-prices-dropped", "options settle on split-adjusted closes instead of raw ones",
     lambda w: _sub(w / "lab/trades.py", "    s = bars[symbol][day][0]", "    s = bars[symbol][day][1]"),
     "lab/ tests pass"),
    ("lab-cost-roundtrip-charged", "a held-to-expiry trade is charged a round trip",
     lambda w: _sub(w / "lab/costs.py", "    return half * COST_CASES[case]", "    return 2 * half * COST_CASES[case]"),
     "lab/ tests pass"),
    ("lab-shapley-single-order", "the Leak Map credits each friction from one order only",
     lambda w: _sub(w / "lab/leakmap.py", "    for order in permutations(players):", "    for order in [tuple(players)]:"),
     "lab/ tests pass"),
    ("lab-bootstrap-iid", "the bootstrap draws months independently, breaking up crash clusters",
     lambda w: _sub(w / "lab/stress.py", "    rnd, n, p = random.Random(seed), len(x), 1.0 / max(b, 1.0)", "    rnd, n, p = random.Random(seed), len(x), 1.0"),
     "lab/ tests pass"),
    ("lab-breakeven-extrapolates", "the Break-Even VIX reports a crossing outside the observed range",
     lambda w: _sub(w / "lab/breakeven.py", "    return x if lo <= x <= hi else None", "    return x"),
     "lab/ tests pass"),
    ("lab-verify-ignores-empty", "the purchase verifier accepts a header-only file",
     lambda w: _sub(w / "lab/verify_purchases.py", "    if len(lines) < 2:\n        return \"header only - no data rows\"\n", ""),
     "lab/ tests pass"),
    ("lab-verify-ignores-ledger", "the purchase verifier stops comparing files with the ledger",
     lambda w: _sub(w / "lab/verify_purchases.py", "    return [(key, have[key], paid[key]) for key in sorted(set(have) | set(paid)) if have[key] != paid[key]]", "    return []"),
     "lab/ tests pass"),
    ("lab-imported-by-registered", "a registered reader starts reading the side project",
     lambda w: _sub(w / "modelfree.py", "import ", "import lab  # noqa\nimport ", 1),
     "no registered reader imports or reads lab/"),
    ("record-push-no-retry", "the recorder pushes once, without rebasing",
     lambda w: _sub(w / ".github/workflows/record.yml",
                    "            git pull --rebase origin main && git" + " push origin main && exit 0\n",
                    "            git" + " push && exit 0\n"),   # split so this file never contains a push command
     "record.yml rebases and retries its push, so a concurrent commit cannot drop a day"),
    # 22 Nov 2026: the recorders' dependency lock. The three mutants name no version, so a deliberate bump of
    # requirements.txt and both workflows together leaves them aimed.
    ("recorder-dependency-unlocked", "the recorder accepts whatever requests is newest again",
     lambda w: _sub(w / ".github/workflows/record.yml", "pip install requests==", "pip install requests>="),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("surface-dependency-drifts", "the surface recorder installs a different urllib3 from the one requirements.txt pins",
     lambda w: _sub(w / ".github/workflows/surface.yml", " urllib3==", " urllib3==9"),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-lock-dropped-alike", "requirements.txt and both recorders drop the lock together, so they still agree",
     lambda w: [_sub(w / p, a + "==", a + ">=") for p in
                ("requirements.txt", ".github/workflows/record.yml", ".github/workflows/surface.yml")
                for a in ("requests", "urllib3")],
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    # Same day, after the Astra review: the first check read each workflow line by line and kept the last of two
    # pins of one name, so the five marked (old) passed it. None names a pinned version.
    ("dependency-pin-wildcard-alike", "all three files loosen requests to a wildcard, keeping both names and agreeing",
     lambda w: [_resub(w / p, r"requests==(\d+(?:\.\d+)+)", r"requests==\1.*") for p in
                ("requirements.txt", ".github/workflows/record.yml", ".github/workflows/surface.yml")],
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-pinned-twice-requirements", "(old) requirements.txt pins requests twice, a conflicting pin first",
     lambda w: _sub(w / "requirements.txt", "\nrequests==", "\nrequests==0.1.0\nrequests=="),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-pinned-twice-surface", "(old) the surface recorder asks pip for two versions of requests",
     lambda w: _sub(w / ".github/workflows/surface.yml", "pip install requests==", "pip install requests==0.1.0 requests=="),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-install-continued", "(old) a continued line folds an extra package into the surface install",
     lambda w: _resub(w / ".github/workflows/surface.yml", r"(- run: pip install [^\n]+\n)", r"\1          extra-package\n"),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-second-installer", "(old) the recorder gains a second install step spelled pip3",
     lambda w: _resub(w / ".github/workflows/record.yml", r"( *)(- run: pip install [^\n]+\n)",
                      r"\1\2\1- run: pip3 install extra-package\n"),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-install-commented-out", "(old) the pinned install is commented out above a bare pip3 install",
     lambda w: _resub(w / ".github/workflows/record.yml", r"( *)- run: (pip install [^\n]+)\n",
                      r"\1# - run: \2\n\1- run: pip3 install requests\n"),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-install-step-missing", "the recorder's install step is deleted",
     lambda w: _resub(w / ".github/workflows/record.yml", r" *- run: pip install [^\n]+\n", ""),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-extra-pin-alike", "all three files add a third pinned package together, so they still agree",
     lambda w: [_resub(w / "requirements.txt", r"(urllib3==[^\n]+\n)", r"\1idna==3.10\n")]
               + [_resub(w / p, r"(- run: pip install [^\n]+)", r"\1 idna==3.10")
                  for p in (".github/workflows/record.yml", ".github/workflows/surface.yml")],
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    # Same day, after the follow-up review; "(old)" now marks a mutant the check passed as the first review left it.
    # pipenv slipped past `pip(?!e)`; a `#` joined to a pin was read as a comment (pip reads it as part of the pin);
    # and a pin repeated alike in all three files meets only the guard against a name pinned twice, so it fails if
    # that guard is ever removed. The wildcard above now matches a version of any length.
    ("dependency-pipenv-after-install", "(old) a pipenv step after the locked install re-syncs the recorder's packages",
     lambda w: _resub(w / ".github/workflows/record.yml", r"( *)(- run: pip install [^\n]+\n)",
                      r"\1\2\1- run: pipenv sync --system\n"),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-pin-comment-attached", "(old) requirements.txt's requests pin carries a #note that pip cannot read",
     lambda w: _resub(w / "requirements.txt", r"(requests==[^\s#]+)", r"\1#note"),
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    ("dependency-pinned-twice-alike", "all three files pin requests twice at one version, so they still agree",
     lambda w: [_resub(w / "requirements.txt", r"(requests==[^\n]+\n)", r"\1\1")]
               + [_resub(w / p, r"pip install (requests==\S+)", r"pip install \1 \1")
                  for p in (".github/workflows/record.yml", ".github/workflows/surface.yml")],
     "both recorders install exactly the requests and urllib3 versions requirements.txt pins"),
    # The rest break where the recorder starts, and each must fail the second check: the version check pooled
    # installs across jobs, ignored their order, and could not see into a script, an action or a setting.
    ("dependency-install-own-job", "(old) the surface install moves to a job of its own, on another runner",
     lambda w: _move_install(w / ".github/workflows/surface.yml"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("dependency-install-after-recorder", "(old) the recorder runs before its install",
     lambda w: _move_install(w / ".github/workflows/record.yml", "      - run: |\n          git config"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("dependency-helper-before-recorder", "(old) a script runs between the locked install and the recorder",
     lambda w: _resub(w / ".github/workflows/record.yml", r"( *)(- run: pip install [^\n]+\n)",
                      r"\1\2\1- run: bash tools/bootstrap.sh\n"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("dependency-setup-python-replaced", "(old) a local action this check cannot read stands in for setup-python",
     lambda w: _resub(w / ".github/workflows/surface.yml", r"uses: actions/setup-python@\S+",
                      "uses: ./.github/actions/python"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("dependency-setup-python-input", "(old) setup-python stops putting its own Python first on the path",
     lambda w: _resub(w / ".github/workflows/record.yml", r"( *)(python-version: [^\n]+\n)",
                      r"\1\2\1update-environment: false\n"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("dependency-recorder-wrapped", "(old) a script runs inside the recorder's own step, just before it",
     lambda w: _sub(w / ".github/workflows/record.yml", "- run: python record.py\n",
                    "- run: bash tools/bootstrap.sh && python record.py\n"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("dependency-recorder-env", "(old) the surface recorder's step points Python at other packages",
     lambda w: _sub(w / ".github/workflows/surface.yml", "        env:\n", "        env:\n          PYTHONPATH: vendor\n"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("dependency-recorder-runs-twice", "(old) a second job runs the surface recorder with no install",
     lambda w: _resub(w / ".github/workflows/surface.yml", r"\n\Z",
                      "\n  again:\n    runs-on: ubuntu-latest\n    steps:\n      - run: python surface.py\n"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("dependency-job-setting", "(old) the recorder's job sets an environment for every step",
     lambda w: _resub(w / ".github/workflows/record.yml", r"(\n    runs-on: [^\n]+\n)",
                      r"\1    env:\n      PYTHONPATH: vendor\n"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("dependency-workflow-setting", "(old) the surface workflow sets an environment for every job",
     lambda w: _sub(w / ".github/workflows/surface.yml", "\njobs:\n", "\nenv:\n  PYTHONPATH: vendor\njobs:\n"),
     "each recorder runs once, right after checkout, setup-python and the locked install, and no setting changes its run"),
    ("guard-trusts-the-run", "the guard calls a day complete without reading the data",
     lambda w: _sub(w / "tools/guard.py", "    if have >= need:\n        return \"ok\"", "    if True:\n        return \"ok\""),
     "the guard and alert tests pass"),
    ("guard-retries-forever", "the guard re-runs a recorder again after its own re-run",
     lambda w: _sub(w / "tools/guard.py", "    if any(r.get(\"actor\") == BOT for r in runs):\n", "    if False:\n"),
     "the guard and alert tests pass"),
    ("guard-red-at-the-bell", "RED fires when no one can act before the close",
     lambda w: _sub(w / "tools/guard.py", "RED_BEFORE_CLOSE_MIN = 10", "RED_BEFORE_CLOSE_MIN = 0"),
     "the guard and alert tests pass"),
    ("alert-repeats-4xx", "the sender repeats a request Pushover refused",
     lambda w: _sub(w / "tools/alert.py", "400 <= status < 500", "400 <= status < 400"),
     "the guard and alert tests pass"),
    ("guard-skips-refetch", "after its re-run the guard judges stale data instead of reading main again",
     lambda w: _sub(w / "tools/guard.py", 'f = git(["fetch", "-q", "--depth", "1", "origin", "main"])',
                    'f = git(["status"])\n        fetched = True\n        break'),
     "the guard and alert tests pass"),
    ("guard-reruns-early", "the guard may start a recorder before its own trigger slot",
     lambda w: _sub(w / "tools/guard.py", "    if mins < trig:\n", "    if False:\n"),
     "the guard and alert tests pass"),
    ("guard-dispatch-cap-gone", "the re-run cap trusts the bot login alone",
     lambda w: _sub(w / "tools/guard.py", "    if len(dispatches) >= 2:", "    if False:"),
     "the guard and alert tests pass"),
    ("guard-split-queues", "guard runs go back to separate queues and can re-run the same recorder twice",
     lambda w: _sub(w / ".github/workflows/guard.yml", "  group: guard\n",
                    "  group: guard-${{ github.event.workflow_run.path || github.event_name }}\n"),
     "the guard runs after every recorder run and when dispatched"),
    ("ledger-headerless-trusted", "the caps trust a ledger with no header (every cap reads $0)",
     lambda w: _sub(w / "tools/opra_reference.py", "        if rd.fieldnames != LEDGER_HEADER:", "        if False:"),
     "the ledger writer always writes its header, and a headerless ledger is refused"),
    ("ledger-stale-allowed", "the Mac buys against its own stale ledger",
     lambda w: _sub(w / "tools/opra_reference.py", "    if not a.compare and not a.dry_run and stale_ledger():",
                    "    if False:"),
     "a purchase from the Mac's default folder is refused while the real (private) ledger exists"),
    ("recorder-starts-early", "the ATM recorder may record hours before its slot",
     lambda w: _sub(w / "record.py", "    return ny.hour * 60 + ny.minute < h * 60 + m + offset_min - lead_min",
                    "    return False"),
     "a recorder refuses to start more than 15 min before its slot"),
    ("recorder-records-past-bell", "the recorders keep recording closing quotes after 16:00 mid-run",
     lambda w: _sub(w / "surface.py", "        if R.after_close():\n            print(\"The session has closed: skipping",
                    "        if False:\n            print(\"The session has closed: skipping"),
     "both recorders refuse an early start and stop at the bell mid-run"),
    ("push-window-in-utc", "the no-push window is read in UTC, so it misses the recorders all winter",
     lambda w: _sub(w / "tools/push_window.py", 'NY = ZoneInfo("America/New_York")', "NY = timezone.utc"),
     "the pre-push hook refuses a hand push while the recorders commit"),
    ("push-window-unhooked", "the pre-push hook stops consulting the no-push window",
     lambda w: _sub(w / "tools/hooks/pre-push", '"$PY" tools/push_window.py || exit 1\n', ""),
     "the pre-push hook refuses a hand push while the recorders commit"),
    ("push-window-checked-first", "the window is checked before the pressure test, whose run can carry a push into it",
     lambda w: (_sub(w / "tools/hooks/pre-push", '"$PY" tools/push_window.py || exit 1\n', ""),
                _sub(w / "tools/hooks/pre-push", 'out=$("$PY" tools/pressure_test.py',
                     '"$PY" tools/push_window.py || exit 1\nout=$("$PY" tools/pressure_test.py')),
     "the pre-push hook refuses a hand push while the recorders commit"),
    ("interior-gaps-ignored", "a missed day inside the panel goes unreported",
     lambda w: _sub(w / "tools/panel_health.py", "        if (d.weekday() < 5 and d not in US_MARKET_HOLIDAYS and d not in have",
                    "        if (False and d not in have"),
     "a missed day INSIDE the panel is reported"),
    ("h3-bar-not-strict", "the H3 scorer passes H3a at exactly 1.0 ('under 1.0' is strict)",
     lambda w: _sub(w / "tools/h3_scorer.py", "lambda m: m < H3A_BAR)", "lambda m: m <= H3A_BAR)"),
     "the frozen H3 scorer passes its known-answer tests"),
    ("h3-bootstrap-two-sided", "the H3c bootstrap counts both tails (a negative slope could pass)",
     lambda w: _sub(w / "tools/h3_scorer.py", "        hits += ts >= t", "        hits += abs(ts) >= abs(t)"),
     "the frozen H3 scorer passes its known-answer tests"),
    ("h7-companion-leaks", "the registered H7 replica reads the matched (cut) chain",
     lambda w: _sub(w / "tools/h7_reader.py", "    opra = replica(ochain, exps, when, R) if ochain is not None else None",
                    "    opra = replica(match_chain(ochain, quotes_from_rows(rows)), exps, when, R) if ochain is not None else None"),
     "H7's reader tests pass"),
    ("writer-ignores-own-judgement", "the verdict writer stops checking modelfree's full-precision judgement",
     lambda w: _sub(w / "tools/record_verdict.py",
                    '    if (own.group(1) == "under") != sc["under"] or (own.group(2) == "majority") != sc["majority"]:',
                    "    if False:"),
     "the writer refuses H5e on a full-precision judgement mismatch"),
    ("writer-any-rate", "the verdict writer accepts any risk-free rate (a missing cache gives r = 0)",
     lambda w: _sub(w / "tools/record_verdict.py", "        return abs(float(str(rf_text).rstrip(\"%\")) - FROZEN_RATE_PCT) < 0.0005",
                    "        return True"),
     "the writer refuses H5e on a full-precision judgement mismatch"),
    ("writer-h7-missing-days", "the verdict writer stops noticing H7 days that dropped silently",
     lambda w: _sub(w / "tools/record_verdict.py", "            if h7_gone and not a.preview:", "            if False:"),
     "the writer refuses H7 on a mismatch with h7_reader's own verdict"),
    # H8's path in the writer (11-14 Dec 2026; re-aimed 23 Dec at tools/test_record_verdict.py, which the pressure test
    # reports line by line): one mutant per safeguard, each a small change that leaves the file parsing, each named for
    # the one line that must fail.
    ("writer-h8-headline-trusted", "the writer stops holding H8's headline to its funds' own lines",
     lambda w: _sub(w / "tools/record_verdict.py", '    if (shown, measured) != (int(head.group(1)), int(head.group(2))):\n',
                    '    if False:\n'),
     'the writer refuses a reading with a headline that counts another number of equivalent funds'),
    ("writer-h8-fund-optional", "the writer skips a fund whose line is missing from H8's reading",
     lambda w: _sub(w / "tools/record_verdict.py", '        if not m:\n            refuse(f"the reading has no line for {f} where it belongs")\n',
                    '        if not m:\n            continue\n'),
     "the writer refuses a reading with a fund's line missing"),
    ("writer-h8-below-minimum", 'the writer accepts an H8 fund measured over fewer than the minimum days',
     lambda w: _sub(w / "tools/record_verdict.py", '            if not v or not q.MIN_DAYS <= t <= n:\n',
                    '            if not v:\n'),
     'the writer refuses a reading with a fund tested below the minimum'),
    ("writer-h8-window-trusted", 'the writer accepts an H8 reading whose first line is not the registered one',
     lambda w: _sub(w / "tools/record_verdict.py", '    if lines[0] != intro or lines[1:2] != [""]:\n',
                    '    if False:\n'),
     'the writer refuses a reading with a window that is not the registered one'),
    ("writer-h8-no-credit", "the writer copies an H8 reading that lost Databento's credit or gained a line",
     lambda w: _sub(w / "tools/record_verdict.py", '    if lines[i:] != ["", q.ore.ATTRIBUTION, ""]:\n',
                    '    if False:\n'),
     'the writer refuses a reading with a missing credit'),
    ("writer-h8-verdict-unchecked", 'the writer accepts a fund verdict its printed p-values contradict',
     lambda w: _sub(w / "tools/record_verdict.py", '            if shows != (tested and pl < 0.05 and pu < 0.05):\n',
                    '            if False:\n'),
     'the writer refuses a reading with a verdict its printed p-values contradict'),
    ("writer-h8-lag-unchecked", "the writer accepts a lag other than the registered rule's",
     lambda w: _sub(w / "tools/record_verdict.py", '            if int(v.group("lag")) != q.lag_for(t):\n',
                    '            if False:\n'),
     "the writer refuses a reading with a lag other than the registered rule's"),
    ("writer-h8-reason-free", 'the writer accepts any reason for a day not measured',
     lambda w: _sub(w / "tools/record_verdict.py", '            if s.group(1) not in why_ok:\n',
                    '            if False:\n'),
     'the writer refuses a reading with a made-up reason for a missing day'),
    ("writer-h8-nan-error", 'the writer accepts an equivalence whose standard error or mean is not a number',
     lambda w: _sub(w / "tools/record_verdict.py", '            if not math.isfinite(mean) or (tested and not math.isfinite(se)):\n',
                    '            if False:\n'),
     'the writer refuses a reading with a standard error of nan beside an equivalence'),
    ("writer-h8-p-absent", 'the writer accepts a test with one of its four p-values missing',
     lambda w: _sub(w / "tools/record_verdict.py", '            if any(math.isfinite(x) != tested for x in (pu, tl, tu)) or (tested and not max(pl, pu, tl, tu) <= 1.0):\n',
                    '            if False:\n'),
     'the writer refuses a reading with a t(T-1) p-value that is not a number beside a test'),
    ("writer-h8-mean-outside", 'the writer accepts an equivalence whose mean lies outside the bound',
     lambda w: _sub(w / "tools/record_verdict.py", '            if shows and abs(mean) > q.BOUND:\n',
                    '            if False:\n'),
     'the writer refuses a reading with an equivalence whose mean is outside the bound'),
    ("writer-h8-declined-reason", 'the writer accepts either reason for a declined test, whichever the case was',
     lambda w: _sub(w / "tools/record_verdict.py", '            if v.group("why") != (None if tested else H8_WHY[0] if math.isfinite(se) else H8_WHY[1]):\n',
                    '            if False:\n'),
     'the writer refuses a reading with a declined test given the wrong reason'),
    ("writer-h8-missing-file-early", 'the writer accepts, before READ_BY, a reading made without one of its OPRA files',
     lambda w: _sub(w / "tools/record_verdict.py", '            if s.group(1) == "no OPRA file" and str(day) < str(q.READ_BY):\n',
                    '            if False:\n'),
     'the writer refuses a reading that names a missing OPRA file before READ_BY'),
    ("writer-h8-any-failure-waits", "the writer reads any failure of H8's reading as 'not yet' and waits",
     lambda w: _sub(w / "tools/record_verdict.py", '    wait = h8_refusal(p.stdout, p.stderr, day) if p.returncode == 1 else None\n',
                    "    wait = (p.stderr.strip().splitlines() or ['?'])[-1] if p.returncode else None\n"),
     'the writer stops, never waits, on a refusal with the window still open'),
    ("writer-h8-refusal-loose", 'the writer waits on a refusal with output or other lines beside it',
     lambda w: _sub(w / "tools/record_verdict.py", '    if stdout != "" or not stderr.endswith("\\n") or stderr.count("\\n") != 1:\n',
                    '    if False:\n'),
     'the writer stops, never waits, on a refusal with output beside the refusal'),
    ("writer-h8-waits-past-readby", 'the writer waits on missing OPRA files from READ_BY on',
     lambda w: _sub(w / "tools/record_verdict.py", '    if str(day) >= str(q.READ_BY):\n        return None\n',
                    '    if False:\n        return None\n'),
     'the writer never waits on missing OPRA files from READ_BY'),
    ("writer-h8-early", "the writer runs H8's reading before its window has closed",
     lambda w: _sub(w / "tools/record_verdict.py", '    if str(day) < h8_due():\n',
                    '    if False:\n'),
     "the writer leaves H8 alone until New York's 30 Jan"),
    ("writer-h8-utc-date", "the writer gates and dates H8 by the UTC date instead of New York's",
     lambda w: _sub(w / "tools/record_verdict.py", '    return datetime.now(NY).date()\n',
                    '    return datetime.now(timezone.utc).date()\n'),
     "the writer leaves H8 alone until New York's 30 Jan"),
    ("writer-h8-pins-unchecked", "the writer copies H8's reading from files that no longer match their registered sha256",
     lambda w: _sub(w / "tools/record_verdict.py", '    bad = h8_unpinned(pins)\n',
                    '    bad = []\n'),
     'the writer refuses H8, on any day, when a file that prints the reading is not the one registered'),
    ("writer-h8-registration-optional", "the writer goes on when H8's registration is missing or empty",
     lambda w: _sub(w / "tools/record_verdict.py", '    if not h8.strip():\n        raise SystemExit(',
                    '    if False:\n        raise SystemExit('),
     "the writer refuses to go on, on any day, when H8's registration is empty"),
    ("writer-h8-copy-altered", "the writer copies H8's reading with its spacing changed",
     lambda w: _sub(w / "tools/record_verdict.py", '    lines += ["", "```text", out.rstrip("\\n"), "```", "", DB_CREDIT]\n',
                    '    lines += ["", "```text", out.rstrip("\\n").replace("   ", "  "), "```", "", DB_CREDIT]\n'),
     'the writer records H8 once'),
    ("writer-h8-not-saved", 'the writer forgets to save the H8 file after recording its reading',
     lambda w: _sub(w / "tools/record_verdict.py", '((H8, s8.h8, s8.wrote), ',
                    '((H8, s8.h8, False), '),
     'the writer records H8 once'),
    ("writer-h8-row-optional", 'the writer goes on when HANDOFF has no H8 row to replace',
     lambda w: _sub(w / "tools/record_verdict.py", '    rows = re.findall(r"^\\| H8 \\|.*$", hand[a:b], re.M)\n',
                    '    rows = re.findall(r"^\\| H8 \\|.*$", hand[a:b], re.M) or ["| H8 | not yet read |"]\n'),
     'the writer refuses H8, reading and writing nothing, when it is pending, with no row in HANDOFF'),
    ("writer-h8-row-anywhere", "the writer looks for H8's row past the end of HANDOFF's current-state section",
     lambda w: _sub(w / "tools/record_verdict.py", '    b = text.find("\\n## ", a)\n',
                    '    b = -1\n'),
     'the writer refuses H8, reading and writing nothing, when it is pending, with its row only in a later section'),
    ("writer-h8-half-saved", 'the writer reads a half-saved H8 (file recorded, HANDOFF row not) as done',
     lambda w: _sub(w / "tools/record_verdict.py", '    if not rows[0].startswith(h8_row(day, m.group(2).split("\\n")[2])[:-2]):\n',
                    '    if False:\n'),
     'the writer refuses H8, reading and writing nothing, when it is recorded in its file and still pending in HANDOFF'),
    ("writer-h8-read-again", 'the writer reads H8 a second time when only HANDOFF says it was read',
     lambda w: _sub(w / "tools/record_verdict.py", '        if not re.match(r"\\| H8 \\|[^|]*not yet read", rows[0]):\n',
                    '        if False:\n'),
     'the writer refuses H8, reading and writing nothing, when it is pending in its file and read in HANDOFF'),
    ("writer-h8-mark-anywhere", "the writer takes H8's mark in any section after Result as recorded",
     lambda w: _sub(w / "tools/record_verdict.py", '    result, noted = result_of(h8), H8_NOTED.findall(status[0])\n',
                    '    result, noted = h8.split("\\n## Result\\n", 1)[1], H8_NOTED.findall(status[0])\n'),
     'the writer refuses H8, reading and writing nothing, when it is marked in a section after an empty Result'),
    ("writer-h8-marked-twice", 'the writer takes a file with two H8 results as recorded',
     lambda w: _sub(w / "tools/record_verdict.py", '    if h8.count(MARK_H8) != 1 or MARK_H8 not in result:\n',
                    '    if MARK_H8 not in result:\n'),
     'the writer refuses H8, reading and writing nothing, when it is recorded twice'),
    ("writer-h8-block-cut", 'the writer takes an H8 result that lost its last lines as recorded',
     lambda w: _sub(w / "tools/record_verdict.py", '    if not m or not (block + "\\n").startswith(block_h8(m.group(2), day, pins) + "\\n"):\n',
                    '    if not m:\n'),
     'the writer refuses H8, reading and writing nothing, when it is recorded, with its last lines lost'),
    ("writer-h8-stored-trusted", 'the writer stops reading a recorded H8 reading again',
     lambda w: _sub(w / "tools/record_verdict.py", '    if not h8_unpinned(pins):              #',
                    '    if False:              #'),
     'the writer refuses H8, reading and writing nothing, when it is recorded, with a verdict in the reading changed'),
    ("writer-h8-note-optional", 'the writer takes H8 as recorded without the note on its Status',
     lambda w: _sub(w / "tools/record_verdict.py", '    if noted != [h8_note(day)]:\n',
                    '    if False:\n'),
     'the writer refuses H8, reading and writing nothing, when it is recorded, with no note on its Status'),
    ("writer-h8-note-mid-sentence", "the writer puts its note at the end of the Status paragraph's first line, inside a sentence",
     lambda w: _sub(w / "tools/record_verdict.py", 'STATUS = re.compile(r"^\\*\\*Status:\\*\\*.*(?:\\n(?!\\*\\*).+)*", re.M)',
                    'STATUS = re.compile(r"^\\*\\*Status:\\*\\*.*", re.M)'),
     'the writer changes nothing else in the registration'),
    ("writer-h8-unchecked-save", 'the writer saves a record without asking whether it reads back as recorded',
     lambda w: _sub(w / "tools/record_verdict.py", '    if not h8_recorded(new_h8, new_hand):\n',
                    '    if False:\n'),
     'the writer will not save a record that would not read back as recorded'),
    ("writer-h8-saved-in-place", 'the writer writes over a registration in place, so a full disk can empty it',
     lambda w: _sub(w / "tools/record_verdict.py", '                write_atomic(path, text)\n',
                    '                path.write_text(text)\n'),
     "a disk that fills while H8's file is saved leaves the registration and HANDOFF whole"),
    ("writer-h8-handoff-first", "the writer saves HANDOFF's row before the file it reports",
     lambda w: _sub(w / "tools/record_verdict.py", '((H8, s8.h8, s8.wrote), (H5, h5, True), (H7, h7, h7_wrote), (HANDOFF, hand, True))',
                    '((HANDOFF, hand, True), (H8, s8.h8, s8.wrote), (H5, h5, True), (H7, h7, h7_wrote))'),
     'a disk that fills while HANDOFF is saved leaves H8 recorded in its own file'),
    ("pt-real-h8-reader", "the pressure test can start the real H8 reader",
     lambda w: _sub(w / "tools/pressure_test.py", '        if "h8_quotes" in str(args) and "--window" in str(args):\n',
                    "        if False:\n"),
     "nothing the pressure test calls can start H8's real reading"),
    # The lint workflow and the linter's rule (14 Dec 2026, Gabriel's "Linter in CI").
    ("lint-writes", "the lint workflow is given write access to the repository",
     lambda w: _sub(w / ".github/workflows/lint.yml", "permissions:\n  contents: read\n", "permissions:\n  contents: write\n"),
     "lint is read-only, runs on code pushes to main"),
    ("lint-unpinned", "the lint workflow installs whatever pyflakes is newest",
     lambda w: _sub(w / ".github/workflows/lint.yml", "      - run: pip install pyflakes==4.1.0\n",
                    "      - run: pip install pyflakes\n"),
     "lint is read-only, runs on code pushes to main"),
    ("lint-on-data", "the lint workflow is started by the recorders' data commits too",
     lambda w: _sub(w / ".github/workflows/lint.yml", '    paths: ["**.py", ".github/workflows/lint.yml"]\n',
                    '    paths: ["**.py", ".github/workflows/lint.yml", "**"]\n', count=0),
     "lint is read-only, runs on code pushes to main"),
    ("lint-job-writes", "the lint job gives itself write access under a read-only workflow",
     lambda w: _sub(w / ".github/workflows/lint.yml", "    timeout-minutes: 10\n",
                    "    timeout-minutes: 10\n    permissions:\n      contents: write\n"),
     "lint is read-only, runs on code pushes to main"),
    ("lint-failure-ignored", "the lint workflow goes green when the linter fails",
     lambda w: _sub(w / ".github/workflows/lint.yml", "        run: python tools/lint.py\n",
                    "        run: python tools/lint.py\n        continue-on-error: true\n"),
     "lint is read-only, runs on code pushes to main"),
    ("lint-skips-tests", "the lint workflow stops running the linter's own tests",
     lambda w: _sub(w / ".github/workflows/lint.yml",
                    "      - name: The linter's own tests first\n        run: python tools/test_lint.py\n", ""),
     "lint is read-only, runs on code pushes to main"),
    ("lint-all-warn", "the linter treats every finding as a harmless warning",
     lambda w: _sub(w / "tools/lint.py", "WARN_KINDS = tuple(re.compile(k) for k in (\n",
                    'WARN_KINDS = tuple(re.compile(k) for k in (r".+",\n'),
     "the linter fails on an undefined name or a syntax error"),
    ("lint-unread-passes", "the linter passes pyflakes output it could not read",
     lambda w: _sub(w / "tools/lint.py",
                    "    if odd or returncode not in (0, 1) or (returncode == 1) != bool(defects or warns):\n",
                    "    if returncode not in (0, 1) or (returncode == 1) != bool(defects or warns):\n"),
     "the linter fails on an undefined name or a syntax error"),
    ("lint-kind-by-ending", "the linter reads two findings run together on one line as the harmless second one",
     lambda w: _sub(w / "tools/lint.py", 'any(k.fullmatch(m["msg"]) for k in WARN_KINDS)',
                    'any(re.search(k.pattern + "$", m["msg"]) for k in WARN_KINDS)'),
     "the linter fails on an undefined name or a syntax error"),
    ("guard-commits", "the guard starts committing to main",
     lambda w: _sub(w / ".github/workflows/guard.yml", "        run: python tools/guard.py",
                    "        run: python tools/guard.py && git" + " commit --allow-empty -m x"),
     "the guard never commits, installs nothing, and may only start a re-run"),
    ("health-phone-only-on-success", "health's phone step is skipped whenever the daily check fails",
     lambda w: _sub(w / ".github/workflows/health.yml",
                    "      - name: Tell Gabriel's phone\n        if: always()", "      - name: Tell Gabriel's phone\n        if: success()"),
     "health's phone step runs even when the daily check fails"),
    ("health-pages-red", "the nightly check wakes Gabriel with RED",
     lambda w: _sub(w / ".github/workflows/health.yml", "--level yellow", "--level red"),
     "only the guard can send RED"),
    ("describe-p-flipped", "the descriptive one-sided p reads the wrong tail",
     lambda w: _sub(w / "tools/describe.py", 'out["p_bar"] = frac_le if side == "below" else 1.0 - frac_le',
                    'out["p_bar"] = 1.0 - frac_le if side == "below" else frac_le'),
     "the descriptive-statistics tests pass"),
    ("describe-h3-signed", "H3's by-day interval lets a gap above the index cancel one below it",
     lambda w: _sub(w / "tools/describe.py", "days.setdefault(d, []).append(abs(g))", "days.setdefault(d, []).append(g)"),
     "the descriptive-statistics tests pass"),
    ("describe-ignores-dependence", "n_eff stops discounting persistent days",
     lambda w: _sub(w / "tools/describe.py", '"n_eff": n_eff(T, rho)', '"n_eff": float(T)'),
     "the descriptive-statistics tests pass"),
    ("writer-tests-read-live-files", "the writer tests read the live hypothesis files (recording a verdict would fail them)",
     lambda w: _sub(w / "tools/pressure_test.py", "def _hide_marks(t):\n    return t.replace(", "def _hide_marks(t):\n    return t; t.replace("),
     "the writer tests read copies with the not-yet-written verdicts hidden"),
    ("writer-preview-dies-on-h5f", "the verdict writer's preview aborts when the frozen H5f script fails",
     lambda w: _sub(w / "tools/record_verdict.py", "            if not (MARK_H5F in h5 and a.preview):\n                raise",
                    "            if True:\n                raise"),
     "the writer's preview survives the frozen H5f script failing"),
    ("bloomberg-positional-cells", "the Bloomberg reader goes back to reading cells in order (an omitted IVM drops the put)",
     lambda w: _sub(w / "tools/bloomberg_compare.py", 'POSITIONAL = os.environ.get("VOLREC_BBG_POSITIONAL") == "1"', "POSITIONAL = True"),
     "a Bloomberg row with an omitted IVM cell keeps its put"),
    ("independent-shares-code", "the independent replica starts importing project code (it could share a reader's mistake)",
     lambda w: _sub(w / "tools/independent_replica.py", "import csv\n", "import csv\nimport alert\n"),
     "the independent re-implementation passes its own known-answer tests"),
    ("independent-no-stop", "the independent replica's Cboe rule stops honouring two consecutive zero bids",
     lambda w: _sub(w / "tools/independent_replica.py", '            elif rule == "cboe":\n                zeros += 1\n                if zeros >= 2:',
                    '            elif rule == "cboe":\n                zeros += 1\n                if zeros >= 99:'),
     "the independent re-implementation passes its own known-answer tests"),
    ("independent-clock-flipped", "the independent H7 clock swaps daylight and standard time",
     lambda w: _sub(w / "tools/independent_replica.py", "20 if dst else 21", "21 if dst else 20"),
     "the independent re-implementation passes its own known-answer tests"),
    ("independent-half-variance", "the independent variance sum loses its factor of 2",
     lambda w: _sub(w / "tools/independent_replica.py", "    return 2 / T * tot - (F / K0 - 1) ** 2 / T", "    return 1 / T * tot - (F / K0 - 1) ** 2 / T"),
     "the independent re-implementation passes its own known-answer tests"),
    ("vault-resealed", "the discovery vault's split is redrawn after sealing",
     lambda w: _sub(w / "lab/vault.py", "SEED = 20261014", "SEED = 20261015"),
     "lab/ tests pass"),
    ("monthly-short-legs", "the monthly pass accepts expiries under 7 days",
     lambda w: _sub(w / "surface.py", "MONTHLY_MIN_DAYS = 7", "MONTHLY_MIN_DAYS = 0"),
     "the monthly pass takes Cboe's two nearest monthlies"),
    ("monthly-before-registered", "the monthly pass runs before surface.csv is written",
     lambda w: _sub(w / "surface.py", "            record_monthly(s, spots, today)\n", "") or
               _sub(w / "surface.py", "    if rows:\n        append(rows)", "    if rows:\n        record_monthly(s, spots, today)\n        append(rows)"),
     "the monthly pass runs only after surface.csv is written"),
    ("h6-lookahead", "H6 forecasts the SAME day's range (look-ahead)",
     lambda w: _sub(w / "samples/long/h6_range.py", "out.append((d, log(nh / nl),", "out.append((d, log(h / l),"),
     "H6's unit tests pass"),
    ("h6-no-hln", "H6 drops the Harvey-Leybourne-Newbold correction",
     lambda w: _sub(w / "samples/long/h6_range.py", "stat = t * sqrt((T - 1) / T)", "stat = t"),
     "H6's unit tests pass"),
    ("h6-atr-seed", "H6 seeds Wilder's ATR with the first true range instead of 14",
     lambda w: _sub(w / "samples/long/h6_range.py", "            if len(trs) == n:", "            if len(trs) == 1:"),
     "H6's unit tests pass"),
    ("h6-workflow-scheduled", "the H6 analysis workflow gains a schedule",
     lambda w: _sub(w / ".github/workflows/h6.yml", "on:\n  workflow_dispatch:\n", "on:\n  workflow_dispatch:\n  schedule:\n    - cron: '0 3 * * *'\n"),
     "no leftover TEMP workflows"),
    ("h6-workflow-no-pipefail", "the H6 workflow pipes through tee without pipefail (a crash reads as success)",
     lambda w: _sub(w / ".github/workflows/h6.yml", "          set -o pipefail\n", ""),
     "no leftover TEMP workflows"),
    ("ovx-blank-bid-null", "the OVX replica reads OPRA's blank bid as a null quote again (8 Oct)",
     lambda w: _sub(w / "tools/ovx_replicate.py", "    return (0.0 if bid is None else bid, 0.0 if ask is None else ask)",
                    "    return (bid, ask)"),
     "the OVX replica reads OPRA's blank bid as a zero bid"),
    ("h7-blank-bid-null", "the OVX replica reads OPRA's blank bid as a null quote again, seen through H7",
     lambda w: _sub(w / "tools/ovx_replicate.py", "    return (0.0 if bid is None else bid, 0.0 if ask is None else ask)",
                    "    return (bid, ask)"),
     "H7's reader tests pass"),
    ("analyze-stride-unbound", "analyze.py's report prints `stride` before assigning it again",
     lambda w: _sub(w / "analyze.py", "    stride = max(NONOVERLAP_STRIDE, win_td)   # never shorter than the window itself\n",
                    "", 1) or _sub(w / "analyze.py", "    sub = xs[::stride]",
                                   "    stride = max(NONOVERLAP_STRIDE, win_td)\n    sub = xs[::stride]"),
     "analyze.py's live-panel report runs end to end"),
    ("analyze-cost-units", "the cost block forgets that vega is per volatility point",
     lambda w: _sub(w / "analyze.py", "((a - b) / 2.0) / v / 100.0", "((a - b) / 2.0) / v"),
     "the cost block converts half-spread / vega"),
    ("sign-test-double-count", "the sign test's lower tail counts P(X = pos) twice again",
     lambda w: _sub(w / "analyze.py", "    p = 2.0 * min(tail(pos), 1.0 - tail(pos + 1))",
                    "    p = 2.0 * min(tail(pos), 1.0 - tail(pos + 1) + (comb(n, pos) / 2.0 ** n))"),
     "the sign test's p is the exact two-sided binomial"),
    ("final-h5e-no-wait", "the H5e FINAL is written on 12 Nov even with 11 Nov's OVX close missing",
     lambda w: _sub(w / "tools/record_verdict.py", "        if final and late and str(today) < COMPLETE_BY and not a.preview:",
                    "        if False:"),
     "the final readings WAIT while a day in their window lacks"),
    ("final-h7-no-wait", "H7 is written on 12 Nov even with 11 Nov's OPRA missing",
     lambda w: _sub(w / "tools/record_verdict.py", "        if waiting and str(today) < COMPLETE_BY and not a.preview:",
                    "        if False:"),
     "the final readings WAIT while a day in their window lacks"),
    ("final-h5e-no-crosscheck", "the H5e FINAL loses its cross-check against modelfree's tally",
     lambda w: _sub(w / "tools/record_verdict.py", "        bad = crosscheck(out, sc)                           # against modelfree's own tally",
                    "        bad = crosscheck(out, sc) if not final else None"),
     "the H5e FINAL is cross-checked against modelfree's own tally"),
    ("guard-early-close-ignored", "the after-close guard forgets NYSE's 1 p.m. early closes",
     lambda w: _sub(w / "record.py", "        if ny.date() in EARLY_CLOSES:\n            return (ny.hour, ny.minute) >= (13, 0)\n", ""),
     "the guard knows NYSE's 1 p.m. early closes"),
    ("early-closes-disagree", "panel_health's early-close list loses 24 Dec 2026",
     lambda w: _sub(w / "tools/panel_health.py", "EARLY_CLOSES = {date(2026, 11, 27), date(2026, 12, 24), ",
                    "EARLY_CLOSES = {date(2026, 11, 27), "),
     "record.py and panel_health carry the same early closes"),
    ("backup-rule-gone", "the ATM recorder stops applying the early-backup rule",
     lambda w: _sub(w / "record.py", "    if backup_too_early():", "    if False:"),
     "both recorders apply the backup rule"),
    ("backup-rule-utc", "the early-backup rule judges 14:30 as UTC, not New York",
     lambda w: _sub(w / "record.py", "TRIGGER_NY, EARLY_TRIGGER_NY, BACKUP_GRACE_MIN = (14, 30), (11, 30), 15",
                    "TRIGGER_NY, EARLY_TRIGGER_NY, BACKUP_GRACE_MIN = (18, 30), (11, 30), 15"),
     "a GitHub backup starting before the trigger's slot"),
    ("trigger-window-utc", "panel_health judges the trigger window in UTC minutes again",
     lambda w: _sub(w / "tools/panel_health.py", "        ny = ny_minutes(days[-1], mid)\n", "        ny = mid\n"),
     "the trigger window is judged in New York time"),
    ("protocol-noise-floor-dropped", "the hypothesis template stops asking for the noise floor",
     lambda w: _sub(w / "hypotheses/TEMPLATE.md", "## Noise floor", "## Notes"),
     "the protocol holds"),
    ("h7-bar-a-moved", "the verdict writer's H7a bar moves from 0.25 to 0.35",
     lambda w: _sub(w / "tools/record_verdict.py", 'H7_DUE, H7_MIN_DAYS, H7_BAR_A, H7_BAR_B = "2026-11-12", 10, 0.25, 0.30',
                    'H7_DUE, H7_MIN_DAYS, H7_BAR_A, H7_BAR_B = "2026-11-12", 10, 0.35, 0.30'),
     "the verdict writer reads H7 by its registered bars"),
    ("h7-reader-bar-moved", "the H7 reader's bar moves from 0.25 to 0.35",
     lambda w: _sub(w / "tools/h7_reader.py", "BAR_A, BAR_B = 0.25, 0.30", "BAR_A, BAR_B = 0.35, 0.30"),
     "H7's reader tests pass"),
    ("guard-clock-wrong", "the guard treats 20:50 UTC as mid-session",
     lambda w: _sub(w / "record.py", "return (ny.hour, ny.minute) >= (16, 0)", "return (ny.hour, ny.minute) >= (17, 0)"),
     "the guard refuses 28 Sep's 20:50 UTC start"),
    ("guard-gone-delay-unchecked", "the surface recorder loses its guard while the backup can land late",
     lambda w: _sub(w / "surface.py", 'R.refuse_after_close("the strike surface")', 'pass  # guard removed'),
     "surface's worst delay seen still lands before the earlier close, or the after-close guard"),
    ("h3-keeps-after-close-day", "H3's wide reading stops dropping after-close days",
     lambda w: _sub(w / "modelfree.py", "wide_lift_report(registered, extra, r, dropped)", "wide_lift_report(registered, extra, r)"),
     "days recorded after the close are dropped from H3"),
    ("h4-caution-gone", "hedged.py stops saying that its date row is no test while runs overlap",
     lambda w: _sub(w / "hedged.py", "    if steps[-1] > 1:\n", "    if False:\n"),
     "H4's date row is called no test while its runs overlap"),
    ("h4-overlap-ignored", "the overlap tool simulates every run as one day long",
     lambda w: _sub(w / "tools/h4_overlap.py", "        for t in range(r.start, r.end):\n", "        for t in range(r.start, r.start + 1):\n"),
     "H4's date row is called no test while its runs overlap"),
    ("h4-keeps-after-close-day", "H4 stops dropping after-close days",
     lambda w: _sub(w / "hedged.py", 'rows = [r_ for r_ in rows if r_["date"] not in dropped]', "pass"),
     "days recorded after the close are dropped from H3"),
    # 28 Oct 2026 - the outside review's guards (Astra; verified and fixed by Vega). Each must be caught.
    ("h3-nan-statistic-holds", "the H3 scorer gives a verdict on an undefined (NaN) cluster t (review R1)",
     lambda w: _sub(w / "tools/h3_scorer.py", "    if not (math.isfinite(b) and math.isfinite(t)):", "    if False:"),
     "the frozen H3 scorer passes its known-answer tests"),
    ("h3-ignores-display-rounding", "the H3 scorer judges printed (rounded) gaps as exact at the bar (review R3)",
     lambda w: _sub(w / "tools/h3_scorer.py", "    h = half_ulp\n", "    h = 0.0\n"),
     "the frozen H3 scorer passes its known-answer tests"),
    ("h3-reads-rounded-print", "the H3 scorer reads modelfree's 2-decimal print instead of --precise (review R3)",
     lambda w: _sub(w / "tools/h3_scorer.py", 'str(ROOT / "modelfree.py"), "--precise"]', 'str(ROOT / "modelfree.py")]'),
     "the H3 scorer reads modelfree at full precision"),
    ("h3-bh-family-shrinks", "an untestable pair leaves the BH family, so fewer tests make rejection easier (review R4)",
     lambda w: _sub(w / "tools/h3_scorer.py", "            for s in BENCH}", "            for s in BENCH if per.get(s)}"),
     "the frozen H3 scorer passes its known-answer tests"),
    ("h7-nan-counts-as-day", "H7 counts a NaN or infinite value as a day (review R8)",
     lambda w: _sub(w / "tools/h7_reader.py", "    return v is not None and isinstance(v, (int, float)) and math.isfinite(v)",
                    "    return v is not None"),
     "H7's reader tests pass"),
    ("h7-uncounted-day-unnamed", "the H7 record stops naming days that have a row but do not count (review R5)",
     lambda w: _sub(w / "tools/record_verdict.py", "    if not_counted:\n", "    if False:\n"),
     "the H7 record names every day that has a row but does not count"),
    ("h7-nan-input-not-waited", "an OPRA file giving a NaN reading is listed but not waited on (Astra follow-up)",
     lambda w: _sub(w / "tools/h7_reader.py", '    elif not _ok(x["opra"]):\n', '    elif x["opra"] is None:\n'),
     "H7's reader tests pass"),
    ("lab-strip-crossed-costs-zero", "a crossed quote on a held strip leg is charged zero instead of refused (Astra follow-up)",
     lambda w: _sub(w / "lab/costs.py", "            if any(h is None for _w, h in held.values()):\n",
                    "            if False:\n"),
     "lab/ tests pass"),
    ("panel-metadata-passes-window", "the price cache's metadata keys satisfy the forward-window check again (review R2)",
     lambda w: _sub(w / "analyze.py", 'avail = sorted(k for k in series if not k.startswith("_"))',
                    'avail = sorted(k for k in series if k != "_end")'),
     "a forward window whose prices stop early is dropped with or without the cache's metadata keys"),
    ("independent-empty-agrees", "the independent check counts two empty values as an agreement (review R6)",
     lambda w: _sub(w / "tools/independent_check.py",
                    "        if a is None and b is None:\n            both_none += 1\n            continue\n        n += 1\n",
                    "        n += 1\n        if a is None and b is None:\n            both_none += 1\n            agree += 1\n            continue\n"),
     "the independent check counts only finite pairs as agreement"),
    ("describe-h7-wider-sample", "the H7 descriptive series include days the registered summary does not count (review M04)",
     lambda w: _sub(w / "tools/describe.py",
                    '        if "n/a" in (m.group(3), m.group(4), m.group(5), fo, fc):\n            continue\n'
                    '        s[f"{sym}_a"].append(abs(float(fo)))\n',
                    '        if fo != "n/a":\n            s[f"{sym}_a"].append(abs(float(fo)))\n'
                    '        if fc == "n/a":\n            continue\n'),
     "the descriptive-statistics tests pass"),
    ("lab-split-ignored", "a USO contract held across the 2020 reverse split settles on the new share (review M03)",
     lambda w: _sub(w / "lab/trades.py", 'DELIVERABLE = {"USO": (("2020-04-29", 0.125),)}', "DELIVERABLE = {}"),
     "lab/ tests pass"),
    ("lab-roots-overwrite", "two option roots for one expiry silently overwrite each other (review M03)",
     lambda w: _sub(w / "lab/integrity.py", "        if len(roots) > 1:\n", "        if False:\n"),
     "lab/ tests pass"),
    ("lab-strip-rebuilds-basket", "the fixed strip cost re-runs the estimator on bids again (review M02)",
     lambda w: _sub(w / "lab/costs.py", "    from math import sqrt\n    import modelfree\n    live =",
                    "    return strip_cost(rows, r)\n    from math import sqrt\n    import modelfree\n    live ="),
     "lab/ tests pass"),
    ("delta-keeps-after-close", "the H4 delta sensitivity keeps the after-close days (review M07)",
     lambda w: _sub(w / "tools/delta_model.py", '    rows = [r_ for r_ in rows if r_["date"] not in dropped]\n', "    pass\n"),
     "the H4 delta sensitivity drops the after-close days H4 itself drops"),
    ("health-starts-committing", "the health check starts committing to main",
     lambda w: _sub(w / ".github/workflows/health.yml",
                    "          python tools/daily.py --no-pull | tee report.txt\n",
                    "          python tools/daily.py --no-pull | tee report.txt\n          git commit -am report\n"),
     "health is read-only and never commits"),
    # 3 Nov 2026 - the deep audit's fixes (Gabriel: "check everything"). Each new check must be caught.
    # 3 Dec 2026 - Ergo's findings, each confirmed by Vega before the fix: two safeguards that could read PASS on a
    # broken number. Each new check must be caught.
    ("calibrate-nan-passes", "calibration drops a NaN error and skips a failed inversion again (Ergo, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py", "    if err is None or not math.isfinite(err):\n        return math.inf\n",
                    "    if err is None:\n        return worst\n"),
     "calibration reads an error that is NaN, or an inversion that finds nothing, as a FAIL - never a PASS"),
    ("calibrate-site-plain-max", "one calibration check tracks its worst error with plain max() again (Ergo, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py", "        worst = worse(worst, abs(bias))\n", "        worst = max(worst, abs(bias))\n"),
     "calibration reads an error that is NaN, or an inversion that finds nothing, as a FAIL - never a PASS"),
    ("independent-wrong-rate-compares", "the independent check compares at a rate that is not the frozen one (Ergo, 3 Dec)",
     lambda w: _sub(w / "tools/independent_check.py", "    except SystemExit as e:\n        print(e)\n        return 5\n",
                    "    except SystemExit as e:\n        print(e)\n        r = M.risk_free()\n"),
     "the independent check refuses a rate that is not the frozen 3.910% before comparing anything (exit 5)"),
    ("opra-budget-nan-passes", "the OPRA money guard lets a NaN or negative price through again (Ergo, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "    if not all(is_money(x) for x in (cost, max_cost, spent)):\n"
                    '        return False, (f"the price ({cost!r}), the per-request cap ({max_cost!r}) or the spend so '
                    'far ({spent!r}) "\n                       f"is not a finite, non-negative number")\n', ""),
     "the money guard refuses a price or a ledger total that is not a finite, non-negative number"),
    ("opra-listings-inside-repo", "the listing-file purchase writes inside the repository again (Ergo, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "    if inside_repo(out.parent) or inside_repo(out):   # 3 Dec 2026 (Ergo, confirmed by Vega): fetch() "
                    'always refused\n        sys.exit("Refusing to write OPRA listings inside the repository.")\n', ""),
     "the listing-file purchase refuses a folder inside the repository before buying, charging or writing anything"),
    ("lab-budget-nan-passes", "lab/'s money guard lets a NaN or negative price through again (Ergo, 3 Dec)",
     lambda w: _sub(w / "lab/fetch_lab.py",
                    "    if not all(ore.is_money(x) for x in (cost, spent)):\n"
                    "        return False, f\"the price ({cost!r}) or the lab's spend so far ({spent!r}) is not a finite, "
                    "non-negative number\"\n", ""),
     "lab/ purchases refuse a price or a ledger total that is not a finite, non-negative number"),
    # 3 Dec 2026 - Astra Ultra's review of those commits, each finding confirmed by Vega on the code before the fix: the
    # ledger, the per-request cap, a price that is not a plain number, a data folder reached through a link, lab/'s own
    # purchase path, and four ways the calibration could read PASS or crash on nothing. Each new check must be caught.
    ("ledger-bad-row-trusted", "the ledger reader trusts a blank, negative or NaN amount again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py", "    if bad:\n        sys.exit(f\"Refusing to trust {path}: {len(bad)}",
                    "    if False:\n        sys.exit(f\"Refusing to trust {path}: {len(bad)}"),
     "the spending ledger is refused when a row's amount is blank"),
    ("money-guard-bool-passes", "a JSON true or false passes the money guards as a number again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0\n",
                    "    return isinstance(x, (int, float)) and math.isfinite(x) and x >= 0\n"),
     "the money guards refuse a per-request cap that is not a finite"),
    ("budget-max-cost-unchecked", "the per-request cap itself goes unchecked again, so a NaN cap is no cap (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py", "    if not all(is_money(x) for x in (cost, max_cost, spent)):\n",
                    "    if not all(is_money(x) for x in (cost, spent)):\n"),
     "the money guards refuse a per-request cap that is not a finite"),
    ("opra-price-not-a-number-buys", "the nightly purchase reads a JSON false price as $0 again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py",
                    '        cost = price_of(call("metadata.get_cost", params, key).json())\n    except NotYetHistorical as e:  ',
                    '        cost = float(call("metadata.get_cost", params, key).json())\n    except NotYetHistorical as e:  '),
     "a price reply that is not a finite, non-negative plain number"),
    ("lab-price-not-a-number-buys", "lab/'s purchase reads a price with float() again (Astra, 3 Dec)",
     lambda w: _sub(w / "lab/fetch_lab.py", '        cost = ore.price_of(_call("metadata.get_cost", params, key).json())\n',
                    '        cost = float(_call("metadata.get_cost", params, key).json())\n'),
     "a price reply that is not a finite, non-negative plain number"),
    ("opra-linked-out-of-repo", "the nightly purchase checks the file but not its folder again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py", "    if inside_repo(out.parent) or inside_repo(out):    # 3 Dec 2026 (Astra)",
                    "    if inside_repo(out):    # 3 Dec 2026 (Astra)"),
     "an OPRA purchase refuses a data folder inside the repository even when"),
    ("opra-def-linked-out-of-repo", "the listing-file purchase checks the file but not its folder again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py", "    if inside_repo(out.parent) or inside_repo(out):   # 3 Dec 2026 (Ergo",
                    "    if inside_repo(out):   # 3 Dec 2026 (Ergo"),
     "an OPRA purchase refuses a data folder inside the repository even when"),
    ("lab-ledger-own-reader", "lab/ reads the ledger with its own unchecked reader again (Astra, 3 Dec)",
     lambda w: _sub(w / "lab/fetch_lab.py", "    return ore.ledger_rows(path=LEDGER)\n",
                    '    return list(__import__("csv").DictReader(LEDGER.open(newline=""))) if LEDGER.exists() else []\n'),
     "every lab/ purchase reads the ledger through the one checked reader"),
    ("lab-writes-before-recording", "lab/ writes the file before recording the charge again (Astra, 3 Dec)",
     lambda w: _sub(w / "lab/fetch_lab.py",
                    "    with LEDGER_LOCK:                          # buy_days.py buys in parallel: one ledger row at a time\n"
                    "        ore.record_spend(day, tag, cost, path=LEDGER)\n    out.parent.mkdir(parents=True, exist_ok=True)\n"
                    "    ore.write_atomic(out, r.content)\n",
                    "    out.parent.mkdir(parents=True, exist_ok=True)\n    ore.write_atomic(out, r.content)\n"
                    "    with LEDGER_LOCK:\n        ore.record_spend(day, tag, cost, path=LEDGER)\n"),
     "every lab/ purchase reads the ledger through the one checked reader"),
    ("lab-listings-inside-repo", "a lab/ purchase writes inside the repository again (Astra, 3 Dec)",
     lambda w: _sub(w / "lab/fetch_lab.py", "    if ore.inside_repo(out.parent) or ore.inside_repo(out):\n"
                    '        sys.exit("Refusing a lab data folder inside the public repository.")\n', ""),
     "every lab/ purchase refuses a folder inside the repository"),
    ("calibrate-opra-empty-passes", "the OPRA identity reads two empty comparisons as a PASS again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py", '    if lifts and wide_n and len(lifts["free"]) == len(lifts["OPRA"]) == 3:\n',
                    '    if lifts and wide_n and len(lifts["free"]) == len(lifts["OPRA"]):\n'),
     "the OPRA identity check FAILS - never PASSES or crashes"),
    ("calibrate-opra-none-crashes", "a lift missing on one side crashes the OPRA identity before its FAIL again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py", '    shown = lambda v: "missing" if v is None else f"{v:+.2f}"\n',
                    '    shown = lambda v: f"{v:+.2f}"\n'),
     "the OPRA identity check FAILS - never PASSES or crashes"),
    ("calibrate-no-wide-day-passes", "no wide USO day reads as an INFO line again, not a FAIL (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py",
                    '        check(False, name, "no wide USO day in data/surface_wide.csv, so there is nothing to compare")\n',
                    '        print("  INFO  no wide USO day recorded yet; nothing to check against")\n'),
     "the OPRA identity check FAILS - never PASSES or crashes"),
    ("calibrate-mf-plain-max", "the model-free method check tracks its worst error with plain max() again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py", "        worst = worse(worst, abs(err))\n", "        worst = max(worst, abs(err))\n"),
     "calibration reads an error that is NaN, or an inversion that finds nothing, as a FAIL - never a PASS"),
    ("calibrate-wide-plain-max", "the --wide lift check tracks its worst error with plain max() again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py", "            worst = worse(worst, abs(measured - truth))\n",
                    "            worst = max(worst, abs(measured - truth))\n"),
     "calibration reads an error that is NaN, or an inversion that finds nothing, as a FAIL - never a PASS"),
    ("calibrate-opra-plain-max", "the OPRA identity tracks its worst error with plain max() again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py",
                    "            worst = worse(worst, None if a is None or b is None else abs(a - b))\n",
                    "            worst = max(worst, math.inf if a is None or b is None else abs(a - b))\n"),
     "calibration reads an error that is NaN, or an inversion that finds nothing, as a FAIL - never a PASS"),
    # 3 Dec 2026 - Astra's one follow-up review of the fix commit, each finding confirmed by Vega on the code before the
    # fix: the writer's fixed temporary name, a compare-only run that could buy, a price fault refused silently, a ledger
    # row with no label, the calibration's floor and its OPRA identity over no wide contract, and the lab buyers' ledger.
    ("atomic-writer-follows-temp-link", "the atomic writer writes through a fixed temporary name again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py",
                    '    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".part")\n'
                    '    try:\n        with os.fdopen(fd, "wb") as f:\n',
                    '    tmp = path.with_name(path.name + ".part")\n'
                    '    try:\n        with open(tmp, "wb") as f:\n'),
     "the atomic writer never writes through a link planted at a temporary name"),
    ("atomic-writer-leaves-temp", "a failed write leaves its temporary file behind again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "    except BaseException:\n        with contextlib.suppress(FileNotFoundError):\n"
                    "            os.unlink(tmp)\n        raise\n",
                    "    except BaseException:\n        raise\n"),
     "the atomic writer never writes through a link planted at a temporary name"),
    ("compare-definitions-buys", "--compare with --definitions buys listings again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "    if a.compare and a.definitions:\n        ap.error(", "    if False:\n        ap.error("),
     "a compare-only run never buys"),
    ("price-of-returns-nan", "a price reply that is not a number is refused silently again, as NaN (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "        sys.exit(f\"Databento's price reply was a {type(reply).__name__}, not a number; \"\n"
                    "                 f\"stopping before buying anything.\")\n",
                    "        return math.nan\n"),
     "a price reply that is not a finite, non-negative plain number"),
    ("price-of-value-unchecked", "a NaN, negative or overflowing price reply is refused silently again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py", "    if not is_money(cost):\n        sys.exit(\"Databento's price reply",
                    "    if False:\n        sys.exit(\"Databento's price reply"),
     "a price reply that is not a finite, non-negative plain number"),
    ("ledger-empty-label-trusted", "the ledger reader trusts a row with no label again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py", ' or not r["symbol"].strip()]\n', "]\n"),
     "the spending ledger is refused when a row's amount is blank"),
    ("ledger-drops-zero-row", "the ledger reader drops a $0 row while reading (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/opra_reference.py", "    return rows\n\n\ndef _amount(cell):",
                    '    return [r for r in rows if float(r["usd"]) > 0]\n\n\ndef _amount(cell):'),
     "the spending ledger is refused when a row's amount is blank"),
    ("lab-linked-out-of-repo", "a lab/ purchase checks the file but not its folder again (Astra, 3 Dec)",
     lambda w: _sub(w / "lab/fetch_lab.py", "    if ore.inside_repo(out.parent) or ore.inside_repo(out):\n",
                    "    if ore.inside_repo(out):\n"),
     "every lab/ purchase refuses a folder inside the repository"),
    ("lab-records-wrong-ledger", "a lab/ purchase records its charge in the nightly's ledger, not its own (Astra, 3 Dec)",
     lambda w: _sub(w / "lab/fetch_lab.py", "        ore.record_spend(day, tag, cost, path=LEDGER)\n",
                    "        ore.record_spend(day, tag, cost)\n"),
     "every lab/ purchase reads the ledger through the one checked reader"),
    ("calibrate-silent-exit", "calibrate.py exits 0 before running a check (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py",
                    '    print("Calibration: every instrument against a known reference truth.")\n', "    return 0\n"),
     "every instrument is calibrated: calibrate.py names its result"),
    ("calibrate-check-dropped", "a check is taken out of calibrate.py without lowering the floor (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py", "    realised_vol()\n", ""),
     "every instrument is calibrated: calibrate.py names its result"),
    ("calibrate-opra-no-wing-passes", "the OPRA identity holds over no wide contract again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py", "    if lifts and wide_n and len(", "    if lifts and len("),
     "the OPRA identity check FAILS - never PASSES or crashes"),
    ("calibrate-opra-missing-opra-unnamed", "the OPRA identity's detail shows the free side only again (Astra, 3 Dec)",
     lambda w: _sub(w / "tools/calibrate.py", ' + "; OPRA " + " / ".join(shown(v) for v in lifts["OPRA"])', ""),
     "the OPRA identity check FAILS - never PASSES or crashes"),
    # 3 Dec 2026 (Gabriel's yes, "for 3 yes"): a purchase a cap refused ended the run with exit 0, so the private
    # nightly stayed green on H7's and H8's caps and on a cap that is not a number. Each way back to silence:
    ("cap-refusal-exits-zero", "a run whose purchases a cap refused exits 0 again, though it names them",
     lambda w: _sub(w / "tools/opra_reference.py", "        return REFUSED_EXIT\n    return 0\n",
                    "        return 0\n    return 0\n"),
     "every purchase a cap refuses turns the run red"),
    ("fetch-refusal-silent", "the quotes purchase stops reporting a cap's refusal to main()",
     lambda w: _sub(w / "tools/opra_reference.py",
                    '        return why\n    if dry:\n        return\n    out = DATA_DIR / f"{stem}.csv"\n',
                    '        return\n    if dry:\n        return\n    out = DATA_DIR / f"{stem}.csv"\n'),
     "every purchase a cap refuses turns the run red"),
    ("definitions-refusal-silent", "the listings purchase stops reporting a cap's refusal to main()",
     lambda w: _sub(w / "tools/opra_reference.py",
                    '        return why\n    if dry:\n        return\n    out = DATA_DIR / f"DEF_{symbol}_{date}.csv"\n',
                    '        return\n    if dry:\n        return\n    out = DATA_DIR / f"DEF_{symbol}_{date}.csv"\n'),
     "every purchase a cap refuses turns the run red"),
    ("dry-run-refusal-silent", "a dry run returns before the cap's verdict is reported, so a priced-only refusal exits 0",
     lambda w: _sub(w / "tools/opra_reference.py",
                    "    if not allowed:          # 3 Dec 2026: main() ends the run with REFUSED_EXIT, so the nightly turns "
                    'red\n        return why\n    if dry:\n        return\n    out = DATA_DIR / f"{stem}.csv"\n',
                    '    if dry:\n        return\n    if not allowed:\n        return why\n    out = DATA_DIR / f"{stem}.csv"\n'),
     "every purchase a cap refuses turns the run red"),
    # 3 Dec 2026 (decided by Vega under Gabriel's "do whatever is the best", before H8's registration): a zero-byte day
    # file raised StopIteration in the loader and stopped H8's whole reading with a traceback. Its day is now not
    # measured, and the reading names it.
    ("h8-zero-byte-read", "H8's reader opens a zero-byte day file again, so the loader's StopIteration stops the reading",
     lambda w: _sub(w / "tools/h8_quotes.py", "        if f.stat().st_size == 0:\n            continue\n", ""),
     "H8's instrument tests pass"),
    ("h8-empty-unnamed", "a day whose OPRA file is empty is reported as giving no reading, not as empty",
     lambda w: _sub(w / "tools/h8_quotes.py",
                    '                else "OPRA file empty" if f.is_file() and f.stat().st_size == 0 '
                    'else "no reading from its files")',
                    '                else "no reading from its files")'),
     "H8's instrument tests pass"),
    ("h8-empty-reading-hides-empty", "a refused empty reading no longer names the window files that are empty",
     lambda w: _sub(w / "tools/h8_quotes.py",
                    '    empty = [(s, d) for s, d in due if absent(s, d) == "OPRA file empty"]\n', "    empty = []\n"),
     "H8's instrument tests pass"),
    # 3 Dec 2026 (Astra's review): H3's disclosure was read from anywhere in its file, and every case dated it 3 Dec.
    ("site-h3-disclosure-anywhere", "H3's disclosure is read wherever it stands in the file, the adjustment log included",
     lambda w: _sub(w / "tools/site_results.py", "    if len(notes) != len(everywhere):\n", "    if False:\n"),
     "the site-results generator's tests pass"),
    ("site-h3-disclosure-date-fixed", "the ledger gives H3's disclosure the date the generator holds, not the file's",
     lambda w: _sub(w / "tools/site_results.py", '    rec["c_disclosed"] = notes[0] if notes else None\n',
                    '    rec["c_disclosed"] = "3 Dec 2026" if notes else None\n'),
     "the site-results generator's tests pass"),
    # 3 Dec 2026 (Astra's review of the alarm): the check ran one request per case and called main() directly, so a run
    # that stopped at the first refusal, a summary without the fund and date, a priced-only run that requested the data,
    # or an entry point that dropped main()'s status all passed it.
    ("cap-refusal-stops-batch", "after the first refusal the run stops, skipping the requests the caps would allow",
     lambda w: _sub(w / "tools/opra_reference.py", '                refused.append(f"{s} {d}: {why}")\n',
                    '                refused.append(f"{s} {d}: {why}")\n                break\n'),
     "every purchase a cap refuses turns the run red"),
    ("cap-summary-unnamed", "the refusal summary gives each cap's reason without the fund and date it refused",
     lambda w: _sub(w / "tools/opra_reference.py", '                refused.append(f"{s} {d}: {why}")\n',
                    "                refused.append(why)\n"),
     "every purchase a cap refuses turns the run red"),
    ("dry-run-requests-data", "a priced-only run requests the data itself (a charge) before it stops",
     lambda w: _sub(w / "tools/opra_reference.py", '    if dry:\n        return\n    out = DATA_DIR / f"{stem}.csv"\n',
                    '    if dry:\n        call("timeseries.get_range", params, key)\n        return\n'
                    '    out = DATA_DIR / f"{stem}.csv"\n'),
     "every purchase a cap refuses turns the run red"),
    ("opra-entry-drops-status", "the script's entry point runs main() but drops its status, so the process exits 0",
     lambda w: _sub(w / "tools/opra_reference.py", 'if __name__ == "__main__":\n    sys.exit(main())\n',
                    'if __name__ == "__main__":\n    main()\n'),
     "every purchase a cap refuses turns the run red"),
    ("side-job-writes-fred-cache", "a pressure-test side job writes data/fred_cache.json (calibrate did, with a real key)",
     lambda w: _sub(w / "tools/calibrate.py", "def main():\n",
                    'def main():\n    (ROOT / "data" / "fred_cache.json").write_text("{}")\n'),
     "this run left data/fred_cache.json as it found it"),
    ("fred-placeholder-fetches", "FRED_KEY=use-cache goes to FRED again on a cache miss",
     lambda w: _sub(w / "tools/fred.py", '    if k == "use-cache":', "    if False:"),
     "FRED_KEY=use-cache reads the cache only"),
    ("trigger-token-lapses", "the cron-job.org trigger's token is days from lapsing",
     lambda w: _sub(w / "tools/pressure_test.py", "TRIGGER_TOKEN_EXPIRES = date(",
                    "TRIGGER_TOKEN_EXPIRES = date.today() or date("),
     "the cron-job.org trigger's GitHub token has more than a week left"),
    ("licensed-token-lapses", "the private run's PUBLIC_REPO_TOKEN is days from lapsing",
     lambda w: _sub(w / "tools/pressure_test.py", "LICENSED_TOKEN_EXPIRES = date(",
                    "LICENSED_TOKEN_EXPIRES = date.today() or date("),
     "the private run's GitHub token (PUBLIC_REPO_TOKEN) has more than a week left"),
    ("daily-skips-rate-seed", "GitHub's nightly H3/H5e lines read r = 0 again (no frozen seed)",
     lambda w: _sub(w / "tools/daily.py", '    code, out = run([PY, "tools/seed_frozen_rate.py"])\n',
                    '    code, out = 0, ""\n'),
     "daily.py seeds the frozen rate where there is no cache and checks it where there is"),
    # 3 Nov 2026, Astra's review: a cache that exists without the registered rate gave a quiet r = 0.
    ("daily-ignores-seed-failure", "daily.py reads on past a cache without the registered rate (r = 0, ALL CLEAR)",
     lambda w: _sub(w / "tools/daily.py", '        bad.append("frozen rate")\n', "        pass\n"),
     "daily.py seeds the frozen rate where there is no cache and checks it where there is"),
    # 3 Nov 2026, Astra's follow-up review: the text check above passes `if False:`; the stubbed run must not.
    ("daily-seed-test-disabled", "daily.py's test of the seed is switched off (if False:), so a failed seed reads ALL CLEAR",
     lambda w: _sub(w / "tools/daily.py", '    if code or crashed(out):\n        print("  FROZEN RATE NOT READY',
                    '    if False:\n        print("  FROZEN RATE NOT READY'),
     "a seed that fails (exit 1) or crashes makes the day LOOK AT: frozen rate"),
    ("daily-seed-crash-unseen", "daily.py tests only the seed's exit code, so a seed crash reads ALL CLEAR",
     lambda w: _sub(w / "tools/daily.py", '    if code or crashed(out):\n        print("  FROZEN RATE NOT READY',
                    '    if code:\n        print("  FROZEN RATE NOT READY'),
     "a seed that fails (exit 1) or crashes makes the day LOOK AT: frozen rate"),
    # 18 Nov 2026: health.yml's public log and job summary carried H5e's per-day rows, each with that day's Cboe OVX
    # close (946 rows in 43 runs from 23 Sep). On GitHub's runner the report now prints aggregates only.
    ("daily-public-prints-cboe-closes", "on_github() reads False everywhere, so GitHub's runner prints the Mac's full "
     "report: H5e's per-day Cboe closes again",
     lambda w: _sub(w / "tools/daily.py", '    return os.environ.get("GITHUB_ACTIONS") == "true"\n',
                    "    return False\n"),
     "on GitHub's runner the daily report never prints a per-day Cboe close"),
    # Re-aimed 18 Nov 2026 (later), when the report changed from dropping dated lines to keeping known ones: the
    # same fault, one more pattern that lets the in-sample rows through.
    ("daily-public-holds-counted-only", "the public report holds back only the counted rows; the in-sample rows "
     "still print their Cboe close",
     lambda w: _sub(w / "tools/daily.py", '                 re.compile(r"no counted day yet; H5e needs \\d+"))}\n',
                    '                 re.compile(r"no counted day yet; H5e needs \\d+"),\n'
                    '                 re.compile(r"20\\d\\d-\\d\\d-\\d\\d .* no - in-sample.*"))}\n'),
     "on GitHub's runner the daily report never prints a per-day Cboe close"),
    ("daily-local-table-hidden", "on_github() reads True everywhere, so a run on the Mac loses H5e's per-day table "
     "as well (aggregates everywhere)",
     lambda w: _sub(w / "tools/daily.py", '    return os.environ.get("GITHUB_ACTIONS") == "true"\n',
                    "    return True\n"),
     "a local run of the daily report still prints H5e's full per-day table"),
    # 18 Nov 2026 (later), Astra 2's review of the fix above: the tally, an undated line with a value, and a failing
    # step's last lines could still carry a value into the public log.
    ("daily-public-tally-printed", "the public report prints H5e's running tally again (two nights' logs give a "
     "night's gap)",
     lambda w: _sub(w / "tools/daily.py", '                 re.compile(r"no counted day yet; H5e needs \\d+"))}\n',
                    '                 re.compile(r"no counted day yet; H5e needs \\d+"), '
                    're.compile(r"mean \\|gap\\| .*"))}\n'),
     "on GitHub's runner the daily report never prints a per-day Cboe close, nor H5e's nightly tally"),
    ("daily-public-drops-dated-only", "the public report drops only dated lines again, so an undated line with a "
     "value (a continuation, a warning from stderr, the tally) prints",
     lambda w: _sub(w / "tools/daily.py", "        if any(k.fullmatch(ln.strip()) for k in KNOWN[block]):\n",
                    "        if any(k.fullmatch(ln.strip()) for k in KNOWN[block]) "
                    "or not re.search(r\"20\\d\\d-\\d\\d-\\d\\d\", ln):\n"),
     "on GitHub's runner the daily report never prints a per-day Cboe close, nor H5e's nightly tally"),
    ("daily-public-warn-lines-whole", "on GitHub's runner the pressure test's warning lines print their values",
     lambda w: _sub(w / "tools/daily.py", "        for ln in masked(rest) if on_github() else rest:\n",
                    "        for ln in rest:\n"),
     "on GitHub's runner the daily report never prints a per-day Cboe close, nor H5e's nightly tally"),
    ("daily-public-reading-tail-whole", "on GitHub's runner a failing modelfree prints its last lines whole, a "
     "Cboe close among them",
     lambda w: _sub(w / "tools/daily.py", '        print("\\n".join(masked(tail) if on_github() else tail))\n',
                    '        print("\\n".join(tail))\n'),
     "on GitHub's runner a failing step's last lines carry no value"),
    ("daily-public-crash-tail-whole", "on GitHub's runner a crashing pressure test prints its last lines whole",
     lambda w: _sub(w / "tools/daily.py", "(masked(lines[-6:]) if on_github() else lines[-6:])", "lines[-6:]"),
     "on GitHub's runner a failing step's last lines carry no value"),
    ("daily-public-mask-noop", "masking does nothing, so every step's own lines print their values on the runner",
     lambda w: _sub(w / "tools/daily.py", '    return [DIGIT.sub("#", ln) for ln in lines]\n',
                    "    return list(lines)\n"),
     "on GitHub's runner a failing step's last lines carry no value"),
    ("daily-local-tail-masked", "a run on the Mac masks a failing modelfree's last lines too, so a crash cannot be "
     "read where it is fixed",
     lambda w: _sub(w / "tools/daily.py", '        print("\\n".join(masked(tail) if on_github() else tail))\n',
                    '        print("\\n".join(masked(tail)))\n'),
     "on GitHub's runner a failing step's last lines carry no value"),
    # 18 Nov 2026 (later still), Astra 2's follow-up review: a known line with a value appended, a pattern applied
    # outside its block, a whole number in a masked line, a RESULT-like line, the rate line, the notification's
    # tally, and an empty reading each reached the public log or read ALL CLEAR.
    ("daily-public-h3-row-loose", "H3's row pattern takes any text after the two means again, so a value appended "
     "to a row prints",
     lambda w: _sub(w / "tools/daily.py", '          rf"(?:   (?:{H3_NOTE}))?")', '          rf"(?: .*)?")'),
     "on GitHub's runner the daily report never prints a per-day Cboe close, nor H5e's nightly tally"),
    ("daily-public-preregistered-loose", "the registration sentence takes any text after it again, so a value "
     "appended to it prints",
     lambda w: _sub(w / "tools/daily.py", "re.compile(re.escape(H3_REGISTERED))),",
                    're.compile(re.escape(H3_REGISTERED) + ".*")),'),
     "on GitHub's runner the daily report never prints a per-day Cboe close, nor H5e's nightly tally"),
    ("daily-public-patterns-unscoped", "each block's lines are matched to both blocks' lines, so an H3-shaped row "
     "inside H5e's block prints",
     lambda w: _sub(w / "tools/daily.py", "for k in KNOWN[block]):\n", 'for k in KNOWN["h3"] + KNOWN["h5e"]):\n'),
     "on GitHub's runner the daily report never prints a per-day Cboe close, nor H5e's nightly tally"),
    ("daily-public-mask-decimals-only", "masking covers decimals only again, so a whole number, a leading dot or an "
     "exponent in a failing step's lines prints",
     lambda w: _sub(w / "tools/daily.py", 'DIGIT = re.compile(r"\\d")\n', 'DIGIT = re.compile(r"\\d+\\.\\d+")\n'),
     "on GitHub's runner a failing step's last lines carry no value"),
    ("daily-public-result-loose", "any line that starts RESULT is the pressure test's result again, so a diagnostic "
     "like it is printed whole and the warnings before it are lost",
     lambda w: _sub(w / "tools/daily.py", 'RESULT = re.compile(r"RESULT: \\d+ fail, \\d+ warn")',
                    'RESULT = re.compile(r"RESULT.*")'),
     "on GitHub's runner the daily report never prints a per-day Cboe close, nor H5e's nightly tally"),
    ("daily-public-rate-line-whole", "on GitHub's runner the risk-free line prints whole again, whatever is on it",
     lambda w: _sub(w / "tools/daily.py", "        if rate and on_github() and not RATE.fullmatch(rate):",
                    "        if False:"),
     "on GitHub's runner the risk-free line prints only as modelfree writes it"),
    ("daily-public-notify-tally", "on GitHub's runner the notification carries H5e's tally again, and its dry run "
     "prints it into the public log",
     lambda w: _sub(w / "tools/daily.py", "        if tally and not on_github():", "        if tally:"),
     "on GitHub's runner a notification carries no H5e tally"),
    ("daily-empty-reading-all-clear", "a reading with neither H3's table nor H5e's block reads ALL CLEAR again",
     lambda w: _sub(w / "tools/daily.py", '            bad.append("modelfree printed no reading")\n',
                    "            pass\n"),
     "a reading that prints neither H3's table nor H5e's block makes the day LOOK AT"),
    ("cache-lacks-frozen-rate", "the FRED cache holds other series but not the registered rate",
     lambda w: _write(w / "data" / "fred_cache.json", '{"OTHER||": {"2026-09-10": 1.0}}'),
     "the fresh-clone seed carries the registered rate"),
    ("seed-accepts-wrong-cache", "the seed passes a cache without the registered rate",
     lambda w: _sub(w / "tools/seed_frozen_rate.py", "sys.exit(0 if same else 1)", "sys.exit(0)"),
     "the seed writes the rate where there is no cache and leaves a cache untouched"),
    ("site-start-time-drifts", "the site's record start drifts from record.py's 14:30 New York",
     lambda w: _sub(w / "tools/volrec.js", '{"record": [14, 30],', '{"record": [14, 47],'),
     "site's start times match record.py and the guard"),
    ("site-holiday-dropped", "the site's holiday list loses Thanksgiving",
     lambda w: _sub(w / "tools/volrec.js", '"2026-11-26", ', ""),
     "site's early closes and holidays match record.py and panel_health.py"),
    ("site-rail-counts-to-surface", "the rail's countdown is wired to the wrong recorder",
     lambda w: _sub(w / "tools/volrec.js", 'V.nextTrigger("record", now)', 'V.nextTrigger("surface", now)'),
     "the site's countdowns count to the recorders' real start"),
    # 4 Nov 2026: the Lab page (tools/lab.html, rendered by lab/report.py) publishes OPRA-derived aggregates.
    ("lab-page-uncredited", "a table on the Lab page loses its Databento credit",
     lambda w: _sub(w / "tools/lab.html", '<div class="src">Data provided by Databento (OPRA consolidated NBBO).',
                    '<div class="src">(OPRA consolidated NBBO).'),
     "every section and every figure of the Lab page credits Databento"),
    # Astra, 4 Nov 2026: a part stating only whole numbers passed uncredited. The generator and the page change
    # together, so only the credit rule can catch it.
    ("lab-page-integer-uncredited", "the Lab page's Data sources section, which states only whole numbers, loses its credit",
     lambda w: (_sub(w / "lab/report.py", "Databento, Inc. Data provided by Databento. Derived", "Databento, Inc. Derived"),
                _sub(w / "tools/lab.html", "Databento, Inc. Data provided by Databento. Derived", "Databento, Inc. Derived")),
     "every section and every figure of the Lab page credits Databento"),
    ("lab-page-fetches-opra", "the Lab page's script starts fetching an OPRA file",
     lambda w: _sub(w / "tools/lab.html", 'V.loadTail("data/surface.csv", "../")]',
                    'V.loadTail("data/surface.csv", "../"), fetch("../data/opra.csv")]'),
     "the site's code loads no OPRA data"),
    ("lab-page-unlinked", "the paper's navigation loses the Lab page",
     lambda w: _sub(w / "index.html", ', ["Lab", "tools/lab.html", "lab"]', ""),
     "every page's navigation reaches the Lab page"),
    # Astra, 4 Nov 2026: a figure is held to the registration's figure for the same fund. Here the generator pins two
    # funds' COVID losses on each other and the page is re-rendered to match, so the page still equals the render and
    # every number on it is still somewhere in the registration.
    ("lab-page-claims-swapped", "the Lab page gives IWM's COVID loss to USO and USO's to IWM",
     lambda w: (_sub(w / "lab/report.py", '    added, covid = p3plan["added"], p3plan["covid"]\n',
                     '    added, covid = p3plan["added"], p3plan["covid"]\n'
                     '    covid = {**covid, "IWM": covid["USO"], "USO": covid["IWM"]}\n'),
                _sub(w / "tools/lab.html", 'IWM <span class="m">34.8%</span> and USO <span class="m">29.4%</span>',
                     'IWM <span class="m">29.4%</span> and USO <span class="m">34.8%</span>')),
     "the COVID sentence names the registration's three largest COVID losses"),
    # Astra's follow-up, 4 Nov 2026: a key number's value was checked anywhere on the page, not under its own label.
    # Only the label moves, in the generator and the page alike, so the page still equals the render and every
    # figure on it is still right.
    ("lab-page-kpi-mislabelled", "the Lab page's key numbers show SPY's COVID loss under QQQ's name",
     lambda w: (_sub(w / "lab/report.py", 'kpi("SPY\'s COVID month"', 'kpi("QQQ\'s COVID month"'),
                _sub(w / "tools/lab.html", '<div class="kpi-k">SPY\'s COVID month</div>',
                     '<div class="kpi-k">QQQ\'s COVID month</div>')),
     "every key number at the top of the Lab page sits under its own label"),
    ("lab-page-partial-skip", "the Lab page's generator treats a half-copied summaries folder as a fresh clone",
     lambda w: _sub(w / "lab/report.py", "    if not have:\n        return None", "    if len(have) < len(INPUTS):\n        return None"),
     "lab/ tests pass"),
    ("lab-page-margin-range-unchecked", "the Leak Map checks only the margin leaks' mean, not their range over the orders",
     lambda w: _sub(w / "lab/report.py", 'if any(v != 0.0 for v in d["leaks"][k]):', 'if d["leaks"][k][0] != 0.0:'),
     "lab/ tests pass"),
    # 11 Nov 2026: the page kept Bloomberg figures from before the 17 Oct reader fix; tools/site_bloomberg.py.
    ("site-h5-narrative-stale", "the page's Bloomberg narrative goes back to the count read before the 17 Oct reader fix",
     lambda w: _sub(w / "index.html", 'either (<span class="m">44</span> of <span class="m">44</span>)',
                    'either (<span class="m">36</span> of <span class="m">36</span>)'),
     "the page states H5a and H5b as the H5 file's corrected reading does"),
    ("site-h5-both-passages-stale", "the narrative AND the hypothesis table go back to the first reading together",
     lambda w: (_sub(w / "index.html", 'either (<span class="m">44</span> of <span class="m">44</span>); the wing mids '
                                       'pass the half-spread test at the median (<span class="m">0.33</span>)',
                     'either (<span class="m">36</span> of <span class="m">36</span>); the wing mids pass the '
                     'half-spread test at the median (<span class="m">0.40</span>)'),
                _sub(w / "index.html", "H5b holds (44 of 44); H5a holds weakly (0.33 of a spread",
                     "H5b holds (36 of 36); H5a holds weakly (0.40 of a spread")),
     "the page states H5a and H5b as the H5 file's corrected reading does"),
    ("site-bloomberg-comparator-blind", "the page-against-reader comparison calls any two figures of equal precision the same",
     lambda w: _sub(w / "tools/site_bloomberg.py", "        return p == r\n", "        return True\n"),
     "the site-Bloomberg checker's tests pass"),
    ("site-bloomberg-missing-figure-passes", "a figure the reader did not print counts as agreeing with the page",
     lambda w: _sub(w / "tools/site_bloomberg.py",
                    "        if on_page and printed and same(page_figures[label], reader[label]):\n",
                    "        if not printed or (on_page and same(page_figures[label], reader[label])):\n"),
     "the site-Bloomberg checker's tests pass"),
    ("site-bloomberg-half-folder-skips", "an exports folder missing files is read as far as it goes instead of failing",
     lambda w: _sub(w / "tools/site_bloomberg.py", "    if gone:\n", "    if False:\n"),
     "the site-Bloomberg checker's tests pass"),
    ("site-bloomberg-old-reader-inherited", "the checker's tools inherit the switch that selects the pre-17-Oct reader",
     lambda w: _sub(w / "tools/site_bloomberg.py", 'if k != "VOLREC_BBG_POSITIONAL"}', "}"),
     "the site-Bloomberg checker's tests pass"),
    ("site-bloomberg-expiry-unchecked", "a report for another expiry is read under the page's label",
     lambda w: _sub(w / "tools/site_bloomberg.py", '        return None if c["expiry"] == want else ',
                    '        return None if True else '),
     "the site-Bloomberg checker's tests pass"),
    ("site-bloomberg-long-block-unchecked", "the 21-month figures are taken from whichever single block the folder holds",
     lambda w: _sub(w / "tools/site_bloomberg.py",
                    "    if set(far) == {(None,) + LONG_BLOCK}:\n        n, _, g252 = far[(None,) + LONG_BLOCK]\n",
                    "    if len(far) == 1:\n        n, _, g252 = next(iter(far.values()))\n"),
     "the site-Bloomberg checker's tests pass"),
    ("site-bloomberg-pool-blocks-unchecked", "the day-count figures are accepted from whatever blocks the pooled run read",
     lambda w: _sub(w / "tools/site_bloomberg.py", "    if blocks != POOL_BLOCKS:\n", "    if False:\n"),
     "the site-Bloomberg checker's tests pass"),
    ("site-bloomberg-headings-unchecked", "the page's table is read by column position whatever its headings say",
     lambda w: _sub(w / "tools/site_bloomberg.py", "    if got != HEADERS:\n", "    if False:\n"),
     "the site-Bloomberg checker's tests pass"),
    # 12 Nov 2026 (Astra's follow-up): the 17 Oct fix stopped at a row's last stored cell.
    ("bloomberg-trailing-cells-drop-put", "a Bloomberg row whose last cells the file left out loses its put again",
     lambda w: _sub(w / "tools/bloomberg_compare.py", "                if ROW_CELLS // 2 < len(vals) < ROW_CELLS:\n",
                    "                if False:\n"),
     "a Bloomberg row whose LAST cells the file left out keeps its put"),
    # 13 Nov 2026: the page's results are generated from the hypothesis files (tools/site_results.py).
    ("site-results-figure-changed", "a generated figure on the page (H7a's 0.316 for oil) is typed over by hand",
     lambda w: _sub(w / "index.html", 'two rebuilds differ by <span class="m">0.316</span> over',
                    'two rebuilds differ by <span class="m">0.216</span> over'),
     "the page's results passages are exactly what the hypothesis files record"),
    ("site-results-ledger-stale", "the ledger's H3 row goes back to the running figure of 9 Oct",
     lambda w: _sub(w / "index.html", '"0.708 mean absolute gap over 205 readings on 41 days',
                    '"0.41 mean absolute gap over 90 readings on 18 days'),
     "the page's results passages are exactly what the hypothesis files record"),
    ("site-results-comparison-blind", "the page-against-record comparison calls every passage the same",
     lambda w: _sub(w / "tools/site_results.py", "        if got != w:\n", "        if False:\n"),
     "the site-results generator's tests pass"),
    ("site-results-missing-record-passes", "a record not yet written, or not in its writer's form, reads as no difference",
     lambda w: _sub(w / "tools/site_results.py", '        return [f"the record: {e}"]\n', "        return []\n"),
     "the site-results generator's tests pass"),
    ("site-results-companion-unchecked", "H7's companion is shown even when its 'registered' figures are not the verdict's",
     lambda w: _sub(w / "tools/site_results.py",
                    '    if (m[4], m[5], m[3], m[3]) != (v["uso"], v["gld"], v["uso_n"], v["gld_n"]):\n',
                    "    if False:\n"),
     "the site-results generator's tests pass"),
    ("site-results-duplicate-marker-passes", "a passage marked twice on the page is read from its first pair",
     lambda w: _sub(w / "tools/site_results.py", "    if (na, nb) != (1, 1):\n", "    if na < 1 or nb < 1:\n"),
     "the site-results generator's tests pass"),
    ("site-results-headline-fixed", "the results line keeps the first headline whatever the verdicts say",
     lambda w: _sub(w / "tools/site_results.py",
                    '    first, second = BP.headline({"verdict": h3["a"]}, rec["h7"])\n',
                    "    first, second = BP.HEADLINE\n"),
     "the site-results generator's tests pass"),
    # 19 Nov 2026: the site prints the poster's plain words (Gabriel's choice); losing them must fail.
    ("site-results-poster-words-dropped", "the results line goes back to the decided words, not the ones the poster prints",
     lambda w: _sub(w / "tools/site_results.py", "    first, second = BP.poster_headline((first, second))\n", ""),
     "the site-results generator's tests pass"),
    # 13 Nov 2026 (Astra's review of the generator): where the passages sit, and the records' own consistency.
    ("site-results-passage-hidden", "the H7 passage is moved into a template, never shown, its words unchanged",
     lambda w: _sub(w / "index.html", "    <!-- results:h7note -->", "    <template><!-- results:h7note -->"),
     "the page's results passages sit where they belong"),
    ("site-results-context-removed", "the in-sample paragraph the H7 passage answers is taken from above it",
     lambda w: _sub(w / "index.html", "<b>On the first ten days, rebuilt with Cboe's own rules, the free feed was not the problem.</b>",
                    "<b>On the first ten days, rebuilt with Cboe's own rules.</b>"),
     "the page's results passages sit where they belong"),
    ("site-results-contradiction", "an unmarked paragraph after the H7 passage says H7a holds",
     lambda w: _sub(w / "index.html", "<!-- /results:h7note -->",
                    "<!-- /results:h7note -->\n    <p>H7a holds: the rebuilds differ by 0.216.</p>"),
     "the page's results passages sit where they belong"),
    ("site-results-consumer-swapped", "the ledger's H3 row reads H7's results",
     lambda w: _sub(w / "index.html", "RESULTS.H3.st, RESULTS.H3.ev,", "RESULTS.H7.st, RESULTS.H7.ev,"),
     "the page's results passages sit where they belong"),
    ("site-results-h3-unchecked", "H3's figures are no longer held to its own verdicts and counts",
     lambda w: _sub(w / "tools/site_results.py", "    problems = _h3_contradictions(rec)\n", "    problems = []\n"),
     "the site-results generator's tests pass"),
    ("site-results-h7-verdict-unchecked", "H7's verdicts are no longer held to their figures and bars",
     lambda w: _sub(w / "tools/site_results.py",
                    '    if not (_agrees(v["a"], sure_a) and _agrees(v["b"], sure_b)):\n', "    if False:\n"),
     "the site-results generator's tests pass"),
    ("site-results-edge-unchecked", "H7's companion edge count is no longer held to its days",
     lambda w: _sub(w / "tools/site_results.py",
                    "    if not (int(e[2]) <= int(e[3]) == int(m[3]) and 0 < int(e[1]) <= 100):\n", "    if False:\n"),
     "the site-results generator's tests pass"),
    ("site-results-timing-sum-unchecked", "the timing reading's signed parts no longer have to add up",
     lambda w: _sub(w / "tools/site_results.py",
                    '    if abs(x["ec"] - (x["ei"] + x["ic"])) > 3 * 0.0005 + EPS:\n', "    if False:\n"),
     "the site-results generator's tests pass"),
    ("site-results-h7note-any-outcome", "the H7 passage narrates gold holding and oil failing whatever H7's record says",
     lambda w: _sub(w / "tools/site_results.py", "    if not _narrated(h7):\n", "    if False:\n"),
     "the site-results generator's tests pass"),
    # 13 Nov 2026 (Astra's follow-up review of the generator): the page's own code and styles, and the records' blocks,
    # minimums, corrected counts, triangle and figures.
    ("site-results-ledger-return", "the ledger function returns before drawing a row, every line it reads still there",
     lambda w: _sub(w / "index.html", "  function ledger() {\n", "  function ledger() {\n    return;\n"),
     "the page's results passages sit where they belong"),
    ("site-results-claim-wrapped", "an unmarked paragraph says H7a holds, wrapped across two lines",
     lambda w: _sub(w / "index.html", "<!-- /results:h7note -->",
                    "<!-- /results:h7note -->\n    <p>H7a\n    holds.</p>"),
     "the page's results passages sit where they belong"),
    ("site-results-style-element", "a style element on the page hides the results line",
     lambda w: _sub(w / "index.html", "</head>", "<style>.dek { display: none }</style>\n</head>"),
     "the page's results passages sit where they belong"),
    ("site-results-context-hidden", "the in-sample paragraph's block is marked hidden, its words unchanged",
     lambda w: _sub(w / "index.html", '      <div class="prose" style="margin-top:28px">\n      <p><b>On the first ten',
                    '      <div class="prose" style="margin-top:28px" hidden>\n      <p><b>On the first ten'),
     "the page's results passages sit where they belong"),
    ("site-results-css-hides", "a rule in the site's stylesheet hides the results line",
     lambda w: _sub(w / "tools/volrec.css", "[hidden] { display: none !important; }",
                    "[hidden] { display: none !important; }\n.dek { display: none; }"),
     "the page's results passages sit where they belong"),
    ("site-results-stylesheet-link", "the page links a second stylesheet, whose rules no check reads",
     lambda w: _sub(w / "index.html", "</head>", '<link rel="stylesheet" href="tools/other.css">\n</head>'),
     "the page's results passages sit where they belong"),
    ("site-results-css-import", "the site's stylesheet imports another, whose rules no check reads",
     lambda w: _sub(w / "tools/volrec.css", "[hidden] { display: none !important; }",
                    '@import url("other.css");\n[hidden] { display: none !important; }'),
     "the page's results passages sit where they belong"),
    ("site-results-dup-unchecked", "a record block written twice is read from its first copy",
     lambda w: _sub(w / "tools/site_results.py", "    if copies > 1:\n", "    if False:\n"),
     "the site-results generator's tests pass"),
    ("site-results-lines-unchecked", "a verdict line written twice in its block is read from its first copy",
     lambda w: _sub(w / "tools/site_results.py", "    for rx, what in lines if b is not None else ():\n",
                    "    for rx, what in ():\n"),
     "the site-results generator's tests pass"),
    ("site-results-h5e-unchecked", "H5e's FINAL reading is no longer held to its rule, count and minimum",
     lambda w: _sub(w / "tools/site_results.py", "    problems = _h5e_contradictions(v)\n", "    problems = []\n"),
     "the site-results generator's tests pass"),
    ("site-results-h7-min-unchecked", "an H7 verdict over fewer days than its registered minimum is accepted",
     lambda w: _sub(w / "tools/site_results.py",
                    '    if min(int(v["uso_n"]), int(v["gld_n"]), int(v["n"])) < RV.H7_MIN_DAYS:\n',
                    "    if False:\n"),
     "the site-results generator's tests pass"),
    ("site-results-bh-unchecked", "H3's corrected counts are no longer held to the p-values printed beside them",
     lambda w: _sub(w / "tools/site_results.py",
                    '    if not (ra[0] <= int(r["bh_a"]) <= ra[1] and rc[0] <= int(r["bh_c"]) <= rc[1]):\n',
                    "    if False:\n"),
     "the site-results generator's tests pass"),
    ("site-results-triangle-unchecked", "only one of the timing reading's three triangle bounds is held",
     lambda w: _sub(w / "tools/site_results.py",
                    "    big = [k for k, o1, o2 in TRIANGLE if x[k] > x[o1] + x[o2] + 3 * 0.0005 + EPS]\n",
                    "    big = [k for k, o1, o2 in TRIANGLE[:1] if x[k] > x[o1] + x[o2] + 3 * 0.0005 + EPS]\n"),
     "the site-results generator's tests pass"),
    ("site-results-finite-unchecked", "a figure too long to be a number reads as infinity and is judged",
     lambda w: _sub(w / "tools/site_results.py", "    bad = [f for f in figures if not math.isfinite(float(f))]\n",
                    "    bad = []\n"),
     "the site-results generator's tests pass"),
]
MUTANTS += [
    # 23 Dec 2026: the pages' shared files by their content, the answer at the top, and the limits chart.
    ("site-key-stale", "the front page asks for the script it was built with before the script changed",
     lambda w: _resub(w / "index.html", r'volrec\.js\?v=\w+"', 'volrec.js?v=00000000"'),
     "every page loads the shared stylesheet and runtime"),
    ("site-answer-outgrown", "the answer's heading stays when the reading under it no longer says that",
     lambda w: _sub(w / "tools/site_results.py", "    if not (gold < 0.1 < oil and all(", "    if False and not (gold < 0.1 < oil and all("),
     "the site-results generator's tests pass"),
    ("site-limit-side-swapped", "a reading over its limit is drawn as inside",
     lambda w: _sub(w / "tools/site_results.py", '("ok", "inside") if share < 1 else ("fail", "over")', '("ok", "inside")'),
     "the site-results generator's tests pass"),
    ("site-day-level-shown", "the README gives one day's index level again (a made-up value)",
     lambda w: _sub(w / "README.md", "## What is running now\n", "SPY's estimate against a VIX of 12.34.\n\n## What is running now\n"),
     "no public page or front document gives one day's index level"),
    ("close-beside-date", "a test's made-up input holds a real close beside its date (both invented here, with their own cache)",
     lambda w: (_write(w / "data/market_vol.json", '{"OVX": {"2031-02-03": 77.77}}'),
                _write(w / "tools/test_describe.py", (w / "tools/test_describe.py").read_text() + "# 2031-02-03 77.77\n")),
     "no file prints one of Cboe's daily closes beside its date"),
    ("close-scan-blind", "the close scan no longer compares a number with the close itself, only with its rounded form",
     lambda w: _sub(w / "tools/close_scan.py", "any(by_day.get(d) in exact for d in near)", "any(by_day.get(d) in exact for d in ())"),
     "the close scan sees a close beside its date"),
    ("site-readme-table-stale", "a figure in the README's results table is typed over by hand",
     lambda w: _sub(w / "README.md", "five funds together | **0.708** |", "five funds together | **0.41** |"),
     "the README's results table is what the hypothesis files record"),
    # 24 Dec 2026: the day's signal to the watcher outside, and analyze.py's report on the live panel.
    ("guard-day-always-recorded", "the guard calls the day recorded whatever the data holds",
     lambda w: _sub(w / "tools/guard.py", 'return "recorded" if all(have >= need for have, need in held) else "open"', 'return "recorded"'),
     "the guard and alert tests pass"),
    ("guard-ping-unconditional", "the outside watcher is told the day is recorded without anyone reading it",
     lambda w: _sub(w / ".github/workflows/guard.yml",
                    "if: steps.guard.outputs.day == 'recorded' || steps.guard.outputs.day == 'closed'", "if: always()"),
     "the guard tells the outside watcher the day is recorded only when it read that from the data"),
    ("half-chain-unseen", "a chain recorded with only its puts passes the nightly health check",
     lambda w: _sub(w / "tools/panel_health.py", "if len(t) == 1]", "if len(t) == 0]"),
     "panel_health names a chain recorded with only its calls or only its puts"),
    ("helper-left-out-passes", "a helper program a light run leaves out reads as a clean exit",
     lambda w: _sub(w / "tools/pressure_test.py", 'subprocess.CompletedProcess([rel], 1, ""', 'subprocess.CompletedProcess([rel], 0, ""'),
     "a helper program that a light run leaves out reads as failed"),
    ("light-run-trusted-blind", "the auditor lets a light run prove a check that already fails there on the unbroken copy",
     lambda w: _sub(w / "tools/audit.py", "find(whole, needle) == " + 'find(light, needle) == "PASS"', "True"),
     "the auditor lets a light run prove only a check that passes there"),
    ("analyze-first-look-open", "a plain run of analyze.py reads the live panel's premium once it holds 40 days",
     lambda w: _sub(w / "analyze.py", '    if "--force" not in a:', '    if len(days) < MIN_DAYS_FOR_ANALYSIS and "--force" not in a:'),
     "analyze.py will not read the live panel's premium"),
    ("analyze-premium-survives", "the report says the premium 'survives' a fit that cannot change it",
     lambda w: _sub(w / "analyze.py", "the same mean {mr:+.3f} vol pts", "it is not just beta: {mr:+.3f} vol pts"),
     "analyze.py says what fitting out VIX does"),
]
# The pressure test runs the site's countdown in node; where node is missing that check is only a WARN, so
# its mutant would be INCONCLUSIVE rather than KILLED. It runs wherever the check can.
if shutil.which("node"):
    MUTANTS += [
        ("site-loads-whole-surface", "a page downloads the whole strike-surface file again",
         lambda w: _sub(w / "tools/volrec.js", 'names.startsWith("date,symbol,") && n < 1e8', 'n < 0'),
         "the site's loading code passes its tests"),
        ("site-cut-day-shown", "the day the tail cut in half is shown as if it were whole",
         lambda w: _sub(w / "tools/volrec.js", "rows: rows.filter(q => q.date !== days[0])", "rows"),
         "the site's loading code passes its tests"),
        ("site-unread-called-missing", "a download that failed is reported as a file that does not exist",
         lambda w: _sub(w / "tools/volrec.js", 'if (top.status === 404) return', 'if (!top.ok) return'),
         "the site's loading code passes its tests"),
    ]
    MUTANTS.append(("site-countdown-ignores-holidays", "the site's countdown counts to a market holiday",
                    lambda w: _sub(w / "tools/volrec.js", " || V.HOLIDAYS.includes(iso)) continue;", ") continue;"),
                    "the site's countdown lands on the recorders' next real start"))
    # 3 Nov 2026: the 13 Sep formula, which read "1h 60m ago" for 30 s an hour.
    MUTANTS.append(("site-ago-reads-60m", "the rail's 'ago' rounds the minutes after taking the hours again",
                    lambda w: _sub(w / "tools/volrec.js",
                                   '    const m = Math.round(Math.max(0, ms) / 6e4);\n    return m < 60 ? m + "m ago" : '
                                   'm < 2880 ? Math.floor(m / 60) + "h " + p2(m % 60) + "m ago" : Math.floor(m / 1440) '
                                   '+ "d ago";',
                                   '    const h = Math.max(0, ms) / 36e5;\n    return h < 1 ? Math.round(h * 60) + "m ago" : '
                                   'h < 48 ? Math.floor(h) + "h " + p2(Math.round((h % 1) * 60)) + "m ago" : '
                                   'Math.floor(h / 24) + "d ago";'),
                    "the site's 'ago' never reads 60m"))


# The page's Bloomberg figures are compared with the reader only where the licensed exports are (this Mac);
# elsewhere the check is a SKIP, so its mutant would be INCONCLUSIVE rather than KILLED. It runs wherever the check can.
if (Path.home() / "Documents" / "volrec-bloomberg").is_dir():
    MUTANTS.append(("site-bloomberg-figure-stale", "a figure in the page's Bloomberg table goes back to the old reader's",
                    lambda w: _sub(w / "index.html", "<td>22 Sep</td><td>USO</td><td>113</td>",
                                   "<td>22 Sep</td><td>USO</td><td>107</td>"),
                    "the page's Bloomberg figures are exactly what the fixed reader prints from the exports"))


# The Lab page is compared with the private lab summaries only where they exist (this Mac); elsewhere the
# check is a SKIP, so its mutant would be INCONCLUSIVE rather than KILLED. It runs wherever the check can.
if (Path.home() / "Documents" / "volrec-licensed" / "lab-out" / "leak_summary.json").exists():
    MUTANTS.append(("lab-page-hand-edited", "a figure on the Lab page is edited by hand instead of re-rendered",
                    lambda w: _sub(w / "tools/lab.html", '<span class="lm-v">95.4¢</span>', '<span class="lm-v">96.4¢</span>'),
                    "the Lab page is exactly what lab/report.py renders from the lab summaries"))


def check_lines(out):
    """{check text: 'PASS'|'FAIL'} from pressure_test output."""
    res = {}
    for line in out.splitlines():
        m = re.match(r"\s+(PASS|FAIL)\s+(.*)$", line)
        if m:
            res[m.group(2)] = m.group(1)
    return res


def find(res, needle):
    hits = [s for k, s in res.items() if needle in k]
    return hits[0] if hits else None


def light_enough(whole, light, needle):
    """Can a light run prove this check (24 Dec 2026)? Only one that PASSes in both runs of the unbroken copy, and whose
    text names the same lines in both: a helper's check FAILs in every light run, and its own lines are missing there."""
    named = [k for k in whole if needle in k]
    return bool(named) and named == [k for k in light if needle in k] and find(whole, needle) == find(light, needle) == "PASS"


def run_pressure(tree, light=False):
    """One copy's pressure test, without the licensed lab files (18 Nov 2026, Gabriel: "14 gb is atrocious").
    Every copy used to run lab/verify_purchases.py over the lab's 8,073 licensed files (18.3 GB), so all of them had
    to stay on the disk through the whole audit while macOS keeps 11-14 GiB free by moving iCloud files off it: the
    audits of 14 and 17 Nov were voided by the downloads (HANDOFF 18). No verdict depends on those files: no mutant
    names that check, and without them it reads SKIP while every other line is the same. VOLREC_LICENSED_DIR names a
    folder beside the copies that never exists; the weekly cloud audit runs the same way, and the pre-push hook's
    pressure test still reads the files. light (24 Dec 2026): without the helper programs; a whole run always has
    them, whatever the shell's own VOLREC_HELPERS says."""
    env = dict(os.environ, VOLREC_LICENSED_DIR=str(tree.parent / "no-licensed-lab-data"))
    env.pop("VOLREC_HELPERS", None)
    if light:
        env["VOLREC_HELPERS"] = "off"
    p = subprocess.run([PY, "tools/pressure_test.py"], cwd=tree, capture_output=True, text=True,
                       timeout=600, env=env)
    return check_lines(p.stdout)


def make_tree(base, i, rev):
    tree = base / f"m{i:02d}"
    subprocess.run(["git", "worktree", "add", "--detach", "--quiet", str(tree), rev],
                   cwd=ROOT, check=True, capture_output=True)
    return tree


def drop_tree(tree):
    """Remove one of this run's worktrees ('--force' twice: it is the run's own, even if something locked it).
    True only when git succeeded and the folder is gone (18 Nov 2026, Astra's second review: the exit status was
    ignored, so a copy git could not remove stayed on the disk unseen)."""
    r = subprocess.run(["git", "worktree", "remove", "--force", "--force", str(tree)], cwd=ROOT, capture_output=True)
    return r.returncode == 0 and not tree.exists()


def own_registrations(base):
    """The worktrees git still lists inside this run's folder: the clean-up is verified, never pruned repo-wide."""
    out = subprocess.run(["git", "worktree", "list", "--porcelain"], cwd=ROOT, check=True, capture_output=True,
                         text=True).stdout
    return [p for p in (Path(ln[len("worktree "):]).resolve() for ln in out.splitlines() if ln.startswith("worktree "))
            if base in p.parents]


# 18 Nov 2026: worktrees are added, broken and removed one at a time (they share the repository's metadata);
# only the pressure tests run side by side. Astra's second review the same day: every copy is made from the one
# commit resolved when the run starts (copies are now made all through the run, and HEAD may move meanwhile); a
# pressure test that raises sets `stop` at once, so its worker and the others make no further copy; a copy git
# cannot remove voids the run instead of letting more than -j exist.
_GIT = threading.Lock()


def _drop(tree, stop):
    # 18 Nov 2026 (later), Astra 2's review: a removal that raised left the lock without setting stop, so another
    # worker could make a copy before the main thread saw the failure. Now stop is set first, whichever way it fails.
    try:
        gone = drop_tree(tree)
    except BaseException:
        stop.set()
        raise
    if not gone:
        stop.set()
        raise RuntimeError(f"git could not remove the worktree {tree}: the run is void")


def audit_one(base, rev, stop, i, mutate=None, light=False):
    """Build worktree i of commit rev, break it (not the baseline, i = 0), run the pressure test there, remove it.

    Returns (check results, None), or (None, why) when the mutation could not apply or the run was already void
    (either reads INCONCLUSIVE, should it ever reach the report). The worktree is removed even when the pressure
    test raises (a timeout); the exception sets stop and goes on to void the run, as before 18 Nov."""
    with _GIT:
        if stop.is_set():                          # the run is void already: build nothing more
            return None, "not started: the run was already void"
        try:
            tree = make_tree(base, i, rev)
        except BaseException:                      # git could not add the copy (a full disk, say): void, and set
            stop.set()                             # stop before the lock goes, so no other worker builds one
            raise
        try:
            if mutate is not None:
                mutate(tree)
        except Exception as e:                     # a mutation that cannot apply is itself a finding
            _drop(tree, stop)
            return None, f"could not apply: {e}"
    try:
        return run_pressure(tree, light), None
    except BaseException:
        stop.set()
        raise
    finally:
        with _GIT:
            _drop(tree, stop)


def audit_mutant(base, rev, stop, i, mutate, check, light):
    """(check results, why not, proven by a light run?). light: a light run can prove this check (light_enough). If it
    does not read FAIL there, nothing is concluded from it: the whole pressure test decides, in a fresh copy."""
    if light:
        res, err = audit_one(base, rev, stop, i, mutate, light=True)
        if err is not None or find(res, check) == "FAIL":
            return res, err, err is None
    return (*audit_one(base, rev, stop, i, mutate), False)


# HANDOFF's dated entry headings ("**Thu 12 Nov (later, UTC) - what happened**", "**Mon 16 Nov - ...**", and an older
# form, "**Fri 25 Sep - done** (...) - ...") name a weekday, a day and a month. From 2 Dec 2026 a new heading also
# gives its year ("**Wed 2 Dec 2026 (UTC) - ...**", CLAUDE.md section 4: Gabriel's option A, after Astra's follow-up).
# Each starts a line in a "### Next steps, dated" block, and " - " follows the date and any parenthesis after it. So
# neither a bold sentence such as "**Wed 2 Dec (the deadline)** was the plan." nor an example heading in a prompt is
# one (2 Dec 2026, Astra's two reviews). Names are ASCII letters, so every line the check prints is ASCII. The first
# heading is from Sep 2026.
ENTRY_BLOCK = re.compile(r"^### Next steps, dated[^\n]*\n(.*?)(?=^#{1,3} |\Z)", re.M | re.S)
HEADING = re.compile(r"^\*\*(?:Today, )?([A-Z][a-z]{2}) (\d{1,2}) ([A-Z][a-z]{2})(?: (\d{4}))?"
                     r"(?: \([^()\n]*\))? - ", re.M | re.ASCII)
STATUS = re.compile(r"^### System status, checked (\d{1,2}) ([A-Z][a-z]{2}) (\d{4})(?!\d)", re.M | re.ASCII)
FIRST_HEADING = date(2026, 9, 1)
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def heading_dates(weekday, day, month, today, year=""):
    """Every date a HANDOFF heading such as "Mon 11 Jan" can name (2 Dec 2026): its day and month, from 1 Sep 2026 to
    today, on its weekday. Until then every heading was read as 2026, and only Sep-Dec, so from about 8 Jan 2027 the
    check would have warned beside a fresh entry. The weekday keeps a heading more than a year old in its own year.
    A heading counts only when exactly one date fits. None (a weekday slip, a date after today, 31 Sep) or two (a
    date's weekday comes round again after 5 to 11 years: 2 Dec is a Wednesday in 2026 and in 2037) leave it uncounted,
    never guessed (Astra's review, 2 Dec 2026: a guess could read a stale entry as fresh). A heading that gives its
    year ("Mon 11 Jan 2027": Gabriel's option A after Astra's follow-up, 2 Dec 2026) is held to that year alone, by the
    same tests: a mistyped weekday can no longer fit a later year, and a weekday that comes round again no longer
    gives two dates."""
    if month not in MONTHS:
        return []
    fits = []
    for y in [int(year)] if year else range(FIRST_HEADING.year, today.year + 1):
        try:
            d = date(y, MONTHS.index(month) + 1, int(day))
        except ValueError:                                  # 31 Sep; 29 Feb outside a leap year; year 0
            continue
        if FIRST_HEADING <= d <= today and WEEKDAYS[d.weekday()] == weekday:
            fits.append(d)
    return fits


def drift():
    """Cheap doc-drift checks: is the 'current state' still current? Each fault found reads as a WARN line, never as a
    crash (2 Dec 2026, Astra's review): main() prints these lines just before RESULT."""
    today = datetime.now(timezone.utc).date()
    try:
        h = (ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return [("WARN", f"HANDOFF.md could not be read ({type(e).__name__}), so its dates were not checked")]
    out = []
    stamps = STATUS.findall(h)                  # the table's own heading, never a quote of it (Astra's follow-up)
    if not stamps:
        out.append(("WARN", "HANDOFF has no dated system-status table"))
    elif len(stamps) > 1:
        out.append(("WARN", f"HANDOFF has {len(stamps)} dated system-status tables, so none was read"))
    else:
        said = " ".join(stamps[0])
        try:
            d = datetime.strptime(said, "%d %b %Y").date()
        except ValueError:                                  # "31 Nov 2026"
            out.append(("WARN", f"HANDOFF's system-status table names a date that is not on the calendar ({said})"))
        else:
            age = (today - d).days
            out.append(("WARN", f"HANDOFF's system-status table is dated after today ({said})") if age < 0 else
                       ("WARN" if age > 7 else "OK", f"HANDOFF's system-status table was last checked {age} days ago"))
    read, unread, unread_dated = [], [], []
    for w, a, b, y in (x for block in ENTRY_BLOCK.findall(h) for x in HEADING.findall(block)):
        fits = heading_dates(w, a, b, today, y)
        if len(fits) == 1:
            read.append(fits[0])
        elif y:
            unread_dated.append(f"{w} {a} {b} {y}")
        else:
            unread.append(f"{w} {a} {b}")
    if read:
        d = max(read)
        age = (today - d).days
        said = f"{WEEKDAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}"     # the year read, on show
        out.append(("WARN" if age > 7 else "OK", f"the newest dated next-step heading ({said}) is {age} days old"))
    else:
        out.append(("WARN", "HANDOFF has no dated next-step heading that can be read"))
    if unread:
        out.append(("WARN", f"{len(unread)} dated heading(s) not counted: no single year from 2026 to today puts the "
                            f"date on or before today, on its weekday: {', '.join(unread)}"))
    if unread_dated:
        floor = f"{FIRST_HEADING.day} {MONTHS[FIRST_HEADING.month - 1]} {FIRST_HEADING.year}"
        out.append(("WARN", f"{len(unread_dated)} dated heading(s) giving a year not counted: the date is not on the "
                            f"calendar, not on its weekday, or not from {floor} to today: {', '.join(unread_dated)}"))
    return out


def drift_report():
    """drift(), never raising (2 Dec 2026, Astra's review): main() prints its lines just before RESULT, so a fault in
    a doc check must not cost a 30-minute audit its last line. A fault prints as a WARN, never as an OK, and in ASCII,
    so that a log that takes only ASCII can print it (Astra's follow-up)."""
    try:
        return drift()
    except Exception as e:                                  # noqa: BLE001 - shown as a WARN, never passed
        why = f"{type(e).__name__}: {e}".encode("ascii", "backslashreplace").decode("ascii")
        return [("WARN", f"the doc-drift checks stopped on {why}")]


def positive(text):
    """-j: at least one copy at a time (18 Nov 2026, Astra 2's review: -j 0 or less silently ran one)."""
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more, not {n}")
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("-k", help="only mutants whose name contains this")
    ap.add_argument("-j", type=positive, default=4, help="parallel worktrees (1 or more)")
    ap.add_argument("--full", action="store_true", help="run every copy's whole pressure test, without light runs")
    a = ap.parse_args()
    muts = [m for m in MUTANTS if not a.k or a.k in m[0]]
    if a.list:
        for name, what, _, check in muts:
            print(f"{name:32} {what}\n{'':32} must fail: {check}")
        return 0
    if subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                      capture_output=True, text=True).stdout.strip():
        print("NOTE  the working tree has uncommitted changes; the audit tests HEAD, not them.")

    rev = subprocess.run(["git", "rev-parse", "--verify", "HEAD^{commit}"], cwd=ROOT, check=True,
                         capture_output=True, text=True).stdout.strip()   # one commit for every copy (18 Nov)
    stop = threading.Event()
    base = Path(tempfile.mkdtemp(prefix="volrec-audit-")).resolve()
    jobs, results, light_runs = [], {}, 0
    try:
        with ThreadPoolExecutor(max_workers=a.j) as ex:
            try:
                first = ex.submit(audit_one, base, rev, stop, 0)
                enough = set()                     # the checks a light run can prove, from the unbroken copy both ways
                if not a.full:
                    second = ex.submit(audit_one, base, rev, stop, len(muts) + 1, light=True)
                    for f in as_completed([first, second]):
                        f.result()
                    enough = {check for *_, check in muts
                              if light_enough(first.result()[0], second.result()[0], check)}
                futures = [(name, what, check, ex.submit(audit_mutant, base, rev, stop, i, mutate, check, check in enough))
                           for i, (name, what, mutate, check) in enumerate(muts, 1)]
                for f in as_completed([first] + [f for *_, f in futures]):
                    f.result()                     # the first to raise, in whatever order it finishes, voids the run
            except BaseException:
                stop.set()                                    # the run is void: build no further worktree,
                ex.shutdown(wait=True, cancel_futures=True)   # and start none still waiting
                raise
        baseline = first.result()[0]
        for name, what, check, f in futures:
            res, err, by_light = f.result()
            light_runs += by_light
            jobs.append((name, what, check, None, err))
            if err is None:
                results[name] = res
    finally:
        left = [t for t in sorted(p for p in base.iterdir() if p.is_dir()) if not drop_tree(t)] if base.exists() else []
        if base.exists() and not left:
            shutil.rmtree(base, ignore_errors=True)         # empty by now: every copy was removed through git
        mine = own_registrations(base)
        if left or mine or base.exists():
            raise RuntimeError(f"clean-up incomplete: {len(left)} worktree(s) git could not remove, {len(mine)} still "
                               f"registered, under {base}; remove each with `git worktree remove --force --force "
                               f"PATH`. The run is void.")

    bad = 0
    print(f"volrec audit {date.today()}: {len(jobs)} safeguards broken on purpose, one at a time\n")
    for name, what, check, _, err in jobs:
        if err:
            verdict, why = "INCONCLUSIVE", err
        else:
            before, after = find(baseline, check), find(results[name], check)
            if before is None or after is None:
                verdict, why = "INCONCLUSIVE", "check line not found in the pressure test output"
            elif before == "FAIL":
                verdict, why = "INCONCLUSIVE", "the check already fails on the unbroken repository"
            elif after == "FAIL":
                verdict, why = "KILLED", ""
            else:
                verdict, why = "SURVIVED", "the check PASSED on a broken repository - a false check"
        bad += verdict != "KILLED"
        print(f"  {verdict:12} {name:32} {what}" + (f"\n{'':15}{why}" if why else ""))
    if not a.full:
        print(f"\n  {light_runs} proven by a light run (helper programs off), {len(jobs) - light_runs} judged by the whole "
              f"pressure test")
    print()
    for level, msg in drift_report():
        print(f"  {level:12} {msg}")
    print(f"\nRESULT: {len(jobs) - bad} of {len(jobs)} safeguards proven to fail when broken"
          + ("" if not bad else f"; {bad} NOT proven - read above"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
