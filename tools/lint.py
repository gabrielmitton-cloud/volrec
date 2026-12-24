#!/usr/bin/env python3
"""Lint the project's tracked Python with pyflakes; fail only on the kinds of finding that are defects.

WHY THIS EXISTS (14 Dec 2026): Gabriel's calendar item "Linter in CI" ("do that", 14 Dec). Pyflakes reads code without
running it and has no style rules: it finds names that are never defined, syntax errors, a function defined twice, an
import nothing uses. A first pass over the 96 tracked Python files found 62 findings. The 26 undefined names were all in
docs/recheck-2026-10-17/, whose scripts exec() each other's text by design (a dated record, never edited); the other 22
were unused imports, f-strings without placeholders and unused local variables - worth reading, none a defect, three of
them in tools/h8_index.py, which H8's registration pins by sha256 (never edited). So, as everywhere here, the exit code
is the alarm: a defect FAILS (the CI run fails and GitHub emails him); the harmless kinds WARN; the exec'd folder is set
aside and named in the output; output that cannot be read is a failure, never a pass.

Run:  python tools/lint.py       (needs pyflakes; .github/workflows/lint.yml installs the pinned version)
Exit: 0 no defect (warnings printed), 1 a defect, 2 nothing could be linted or pyflakes' output could not be read.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYFLAKES = "4.1.0"                       # the version .github/workflows/lint.yml installs (the pressure test holds them)

# Set aside, each with its reason: their names are defined at run time, so pyflakes cannot see them.
EXCLUDED = {"docs/recheck-2026-10-17/": "the 17 Oct re-check scripts exec() each other's text; a dated record"}

# The harmless kinds: printed as warnings, never a failure. Every other finding is a defect. Each is pyflakes' whole
# message (23 Dec 2026, Astra 6.3: matched at its end only, two findings run together on one line passed as the second).
WARN_KINDS = tuple(re.compile(k) for k in (
    r"'[\w.* ]+' imported but unused", r"f-string is missing placeholders",
    r"local variable '\w+' is assigned to but never used", r"import '[\w.]+' from line \d+ shadowed by loop variable",
    r"'from [\w.]+ import \*' used; unable to detect undefined names"))
FINDING = re.compile(r"^(?P<path>[^:\n]+\.py):(?P<line>\d+):(?:(?P<col>\d+):?)? (?P<msg>.+)$")


def tracked():
    """-> (the tracked .py files to lint, how many were set aside)."""
    out = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    files = [f for f in out.splitlines() if f.strip()]
    keep = [f for f in files if not any(f.startswith(d) for d in EXCLUDED)]
    return keep, len(files) - len(keep)


def classify(text):
    """pyflakes' output -> (defects, warnings, lines that are neither). A syntax error's source line and caret follow
    its finding: they are attached to it, not counted. Any other line that is not a finding is returned unread."""
    defects, warns, odd = [], [], []
    after_syntax = False
    for ln in text.splitlines():
        m = FINDING.match(ln)
        if m:
            kind = warns if any(k.fullmatch(m["msg"]) for k in WARN_KINDS) else defects
            kind.append(ln)
            after_syntax = kind is defects
        elif not ln.strip():
            continue
        elif after_syntax:
            defects[-1] += "\n        " + ln.strip()
        else:
            odd.append(ln)
    return defects, warns, odd


def verdict(returncode, defects, warns, odd):
    """-> the exit code. pyflakes exits 1 when it reports anything and 0 when it reports nothing; output that does not
    agree with its own exit code, or that holds a line no rule reads, is not passed (2 Dec 2026: a crash is never a pass)."""
    if odd or returncode not in (0, 1) or (returncode == 1) != bool(defects or warns):
        return 2
    return 1 if defects else 0


def main():
    try:
        import pyflakes
    except ImportError:
        print(f"lint: pyflakes is not installed (CI pins pyflakes=={PYFLAKES}); nothing was linted.")
        return 2
    files, skipped = tracked()
    if not files:
        print("lint: no tracked Python files found; nothing was linted.")
        return 2
    p = subprocess.run([sys.executable, "-m", "pyflakes", *files], cwd=ROOT, capture_output=True, text=True)
    defects, warns, odd = classify(p.stdout + p.stderr)
    code = verdict(p.returncode, defects, warns, odd)
    print(f"lint: pyflakes {pyflakes.__version__} over {len(files)} tracked Python files; {skipped} set aside: "
          + "; ".join(f"{d} ({why})" for d, why in EXCLUDED.items()))
    if pyflakes.__version__ != PYFLAKES:
        print(f"  note: CI pins pyflakes {PYFLAKES}; this is {pyflakes.__version__}")
    for w in warns:
        print("  WARN  " + w)
    for d in defects:
        print("  FAIL  " + d)
    for o in odd:
        print("  ????  " + o)
    if code == 2:
        print(f"RESULT: pyflakes' output could not be read (exit {p.returncode}) - nothing is passed")
    else:
        print(f"RESULT: {len(defects)} defect(s), {len(warns)} warning(s)")
    return code


if __name__ == "__main__":
    sys.exit(main())
