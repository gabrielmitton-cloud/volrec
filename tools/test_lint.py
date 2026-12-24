#!/usr/bin/env python3
"""Unit tests for tools/lint.py (14 Dec 2026). Known answers worked by hand on pyflakes' output, in its real form
(`path:line:col: message`, a syntax error followed by its source line and a caret). Needs no pyflakes and reads no
project file; when pyflakes is installed, one more case runs it on a file written in a temporary folder.

Run: python tools/test_lint.py
"""
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tidy; tidy.one_folder()                      # noqa: E402  (24 Dec 2026: a run leaves nothing behind)
import lint  # noqa: E402

failures = 0


def check(what, cond):
    global failures
    print(("  PASS  " if cond else "  FAIL  ") + what)
    failures += not cond


d, w, o = lint.classify("lab/engine.py:13:1: 'datetime.datetime' imported but unused\n"
                        "analyze.py:634:19: f-string is missing placeholders\n"
                        "tools/fred.py:54:9: local variable 'e' is assigned to but never used\n"
                        "lab/test_lab.py:587:19: import '_r' from line 373 shadowed by loop variable\n"
                        "x.py:1:1: 'from m import *' used; unable to detect undefined names\n")
check("the five harmless kinds warn and none fails", (len(d), len(w), o) == (0, 5, []))
check("they exit 0: warnings never fail the run", lint.verdict(1, d, w, o) == 0)

d, w, o = lint.classify("tools/x.py:7:28: undefined name 'px'\n"
                        "tools/y.py:12:1: redefinition of unused 'test_a' from line 4\n"
                        "tools/z.py:3:5: local variable 'n' defined in enclosing scope on line 1 referenced before "
                        "assignment\n")
check("an undefined name, a redefinition and a use before assignment are each a defect", (len(d), len(w), o) == (3, 0, []))
check("a defect exits 1", lint.verdict(1, d, w, o) == 1)

d, w, o = lint.classify("tools/s.py:2:7: invalid syntax\n    x = = 1\n        ^\ntools/t.py:1:1: 'os' imported but unused\n")
check("a syntax error is a defect, its source line and caret attached to it, not read as stray lines",
      len(d) == 1 and "x = = 1" in d[0] and w == ["tools/t.py:1:1: 'os' imported but unused"] and o == [])

d, w, o = lint.classify("Traceback (most recent call last):\n  File \"pyflakes\", line 1\nKeyError: 'x'\n")
check("a crash's lines are not findings: they come back unread", d == [] and w == [] and len(o) == 3)
check("unread lines are never a pass (exit 2)", lint.verdict(1, d, w, o) == 2)
check("pyflakes reporting nothing but exiting 1 is not a pass", lint.verdict(1, [], [], []) == 2)
check("pyflakes exiting 0 beside a finding is not a pass", lint.verdict(0, [], ["a.py:1:1: 'os' imported but unused"],
                                                                       []) == 2)
check("another exit code (a crash) is not a pass", lint.verdict(3, [], [], []) == 2)
check("nothing reported and exit 0 passes", lint.verdict(0, [], [], []) == 0)
check("a message that merely contains a harmless kind's words mid-line still fails",
      lint.classify("a.py:1:1: undefined name 'imported but unused_x'\n")[0] != [])
check("two findings run together on one line are never a warning (Astra 6.3, 14 Dec: the second one's words passed it)",
      lint.classify("a.py:1:1: undefined name 'x'b.py:2:1: 'os' imported but unused\n")[1] == [])
check("a harmless kind's words after other words are not that kind",
      lint.classify("a.py:1:1: something else local variable 'e' is assigned to but never used\n")[1] == [])
check("the exec'd re-check folder is the one thing set aside", list(lint.EXCLUDED) == ["docs/recheck-2026-10-17/"])

if importlib.util.find_spec("pyflakes"):
    tmp = Path(tempfile.mkdtemp(prefix="lint-"))
    (tmp / "bad.py").write_text("import os\n\n\ndef f():\n    return undefined_thing\n")
    p = subprocess.run([sys.executable, "-m", "pyflakes", "bad.py"], cwd=tmp, capture_output=True, text=True)
    d, w, o = lint.classify(p.stdout + p.stderr)
    check("live: pyflakes' real output on a file with one unused import and one undefined name reads as one of each",
          len(d) == 1 and "undefined_thing" in d[0] and len(w) == 1 and o == [] and lint.verdict(p.returncode, d, w, o) == 1)
else:
    print("  (pyflakes is not installed here: the live case did not run; CI installs it)")

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
