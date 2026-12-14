"""Hold the paper draft's results to the record (11 Dec 2026, Gabriel's go-ahead to the "paper number check" suggestion
of 10 Dec). CLAUDE.md, "One figure, one place": a number in the paper is generated from the record or held to it by a
check. PAPER-DRAFT.md's results table (section 5) and its draft answer (section 1) sit between HTML comment markers.
This reads them and refuses, naming the row:
- a figure in a table row that is not in that hypothesis's own row of hypotheses/README.md (bound row to row, sign
  included: -0.444 printed as 0.444, or a figure borrowed from another hypothesis's row, is refused);
- a verdict word (holds, fails, not supported, not yet, descriptive) that is not the one recorded for that test;
- a test the record does not have, or listed twice; a figure in the answer that the table does not hold;
- a missing marker, a table shorter than its floor, or a table with no figure at all (agreement on nothing).
It reads and prints; it writes nothing. Decided 11 Dec 2026 (Vega, under Gabriel's go-ahead; his to veto): a
standalone check with its own suite while the paper is a draft; it joins the pressure test, with a mutant, when the
paper's final text exists.
Run: python tools/paper_check.py        (exit 0: VERIFIED; 1: a problem; each one named)"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAPER = ROOT / "PAPER-DRAFT.md"
REGISTER = ROOT / "hypotheses" / "README.md"
START, END = "<!-- results-table: start -->", "<!-- results-table: end -->"
ANSWER_START, ANSWER_END = "<!-- answer: start -->", "<!-- answer: end -->"
# A figure: digits with an optional decimal part, and a sign only where it is a sign (not the dash of 2016-2026).
NUM = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")
VERDICTS = ("not supported", "not yet", "descriptive", "holds", "fails")
MIN_ROWS = 20          # the table of 11 Dec 2026 has 20 rows; a row taken out must lower this on purpose
SUB = re.compile(r"\bH\d+[a-z]?\b")


def figures(text):
    return NUM.findall(text)


def block(text, start, end):
    """The text between one start marker and one end marker after it, or None."""
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        return None
    return text[text.index(start) + len(start):text.index(end)]


def register_rows(reg):
    """{key: the whole line} for each row of the record's table: H1, H2, ..., and the unnumbered ones (timing)."""
    rows = {}
    for line in reg.splitlines():
        m = re.match(r"^\| ([A-Za-z]\w*) \|", line)
        if m and m.group(1) != "id":
            rows[m.group(1)] = line
    return rows


def recorded_verdicts(row, test):
    """The verdict words the record gives `test`. For a lettered test (H3a), the first verdict word after its name in
    the same clause, never past a ';', a cell edge or another test's name; for a whole hypothesis (H4, H8, timing),
    every verdict word in its row."""
    words = "|".join(VERDICTS)
    if not re.fullmatch(r"H\d+[a-z]", test):
        return {w.lower() for w in re.findall(rf"\b({words})\b", row, re.I)}
    pat = rf"\b{test}\b((?:(?!\bH\d+[a-z]?\b)[^;|])*?)\b({words})\b"
    return {m.group(2).lower() for m in re.finditer(pat, row, re.I)}


def verdict_of(cell):
    plain = re.sub(r"[*_]", "", cell).strip().lower()
    return next((v for v in VERDICTS if plain.startswith(v)), None)


def check(paper, reg, min_rows=MIN_ROWS):
    """-> (problems, {"rows", "figures", "answer_figures"}). An empty problem list means every figure and verdict was
    found in its own record row."""
    problems, cov = [], {"rows": 0, "figures": 0, "answer_figures": 0}
    table, answer = block(paper, START, END), block(paper, ANSWER_START, ANSWER_END)
    if table is None or answer is None:
        return [f"the paper must hold exactly one of each marker, in order: {START} {END} {ANSWER_START} "
                f"{ANSWER_END}"], cov
    rec = register_rows(reg)
    rows = [ln for ln in table.splitlines() if ln.startswith("|")][2:]          # past the header and its rule
    seen, table_figs = set(), set()
    for ln in rows:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        test = re.sub(r"[*_]", "", cells[0]).strip()
        key = (re.match(r"H\d+", test).group(0) if re.match(r"H\d+", test) else test)
        if test in seen:
            problems.append(f"{test}: listed twice")
        seen.add(test)
        cov["rows"] += 1
        if key not in rec:
            problems.append(f"{test}: the record (hypotheses/README.md) has no row {key}")
            continue
        own = set(figures(rec[key]))
        for c in cells[1:]:
            for f in figures(c):
                cov["figures"] += 1
                table_figs.add(f)
                if f not in own:
                    problems.append(f"{test}: {f} is not in the record's {key} row")
        v = verdict_of(cells[-1])
        if v is None:
            problems.append(f"{test}: the result cell does not open with a verdict word ({', '.join(VERDICTS)})")
        elif v not in recorded_verdicts(rec[key], test):
            problems.append(f"{test}: '{v}' is not the verdict the record gives it "
                            f"({', '.join(sorted(recorded_verdicts(rec[key], test))) or 'none found'})")
    if cov["rows"] < min_rows:
        problems.append(f"the table has {cov['rows']} rows, fewer than its floor of {min_rows}")
    if cov["figures"] == 0:
        problems.append("the table holds no figures: agreement on nothing is not agreement")
    for f in figures(answer):
        cov["answer_figures"] += 1
        if f not in table_figs:
            problems.append(f"the answer's {f} is not in the results table")
    return problems, cov


def main():
    problems, cov = check(PAPER.read_text(), REGISTER.read_text())
    for p in problems:
        print("  PROBLEM  " + p)
    print(f"checked {cov['rows']} table rows, {cov['figures']} table figures, {cov['answer_figures']} answer figures "
          f"against {REGISTER.relative_to(ROOT)}")
    print(f"RESULT: {len(problems)} problem(s)" if problems else
          "RESULT: VERIFIED - every figure and verdict in the paper's results table and answer is in the record")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
