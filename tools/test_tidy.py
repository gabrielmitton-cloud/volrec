"""tools/tidy.py: a test run leaves no temporary folder behind (24 Dec 2026).

    python tools/test_tidy.py
"""
import ast
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = 0


def check(what, ok, got=""):
    global fails
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {what}{'' if ok else f'   got {got}'}")


# A made-up test program: one folder of its own, one more from a program it starts, then a failing exit. It exits 7, not 1:
# a program that crashed on its first line also leaves nothing and exits 1, and passed here before tidy.py existed.
CHILD = "import tempfile; tempfile.mkdtemp()"
PROGRAM = ("import sys; sys.path.insert(0, {tools!r})\n{first}\nimport subprocess, tempfile, pathlib\n"
           "(pathlib.Path(tempfile.mkdtemp()) / 'made-up.csv').write_text('x')\n"
           f"subprocess.run([sys.executable, '-c', {CHILD!r}], check=True)\nsys.exit(7)\n")


def leaves(first):
    """What that program leaves in its temporary folder -> (its exit code, how many entries)."""
    with tempfile.TemporaryDirectory() as d:
        p = subprocess.run([sys.executable, "-c", PROGRAM.format(tools=str(ROOT / "tools"), first=first)],
                           env=dict(os.environ, TMPDIR=d), capture_output=True, text=True)
        return p.returncode, len(os.listdir(d))


check("without tidy the made-up program leaves its two folders (so this test can fail)", leaves("") == (7, 2), leaves(""))
got = leaves("import tidy; tidy.one_folder()")
check("with tidy.one_folder() it leaves nothing, its child's folder included, and it ran to its own failing exit", got == (7, 0), got)


def calls(path, names):
    """The lines on which a program calls one of these functions, by name or as an attribute."""
    out = []
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call):
            name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            if name in names:
                out.append(n.lineno)
    return sorted(out)


programs = sorted([*ROOT.glob("tools/test_*.py"), *ROOT.glob("lab/test_*.py"), *ROOT.glob("poster/test_*.py"),
                   ROOT / "tools/pressure_test.py"])
making = [p for p in programs if calls(p, {"mkdtemp"})]
check(f"some of the {len(programs)} test programs make folders with mkdtemp (so the next line covers something)",
      len(making) >= 5, len(making))
late = [str(p.relative_to(ROOT)) for p in making
        if not (calls(p, {"one_folder"}) or [10 ** 9])[0] < calls(p, {"mkdtemp"})[0]]
check(f"each of those {len(making)} calls tidy.one_folder() before its first mkdtemp", not late, ", ".join(late))

print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
