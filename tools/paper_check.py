"""Hold the paper draft's results to the record (11 Dec 2026, Gabriel's go-ahead to the "paper number check" suggestion
of 10 Dec). CLAUDE.md, "One figure, one place": a number in the paper is generated from the record or held to it by a
check. PAPER-DRAFT.md's results table (section 5) and its draft answer (section 1) sit between HTML comment markers.
This reads them and refuses, naming the row:
- a figure in a table row that the record does not give that test, in what hypotheses/README.md says of it (sign
  included: -0.444 printed as 0.444, a figure borrowed from another hypothesis or from a sibling test, is refused), or
  one called the bar that is not the recorded bar;
- a verdict word (holds, fails, not supported, not yet, descriptive) that is not the one recorded for that test;
- a test the record does not have, or listed twice; a figure in the answer that the table does not hold, or one the
  answer gives to the wrong test; a verdict the answer gives a test that the record does not;
- a missing marker, a line in the table that is not a row of it, a table shorter than its floor, or a table or answer
  with no figure at all (agreement on nothing). The sibling, bar, answer and row rules: 23 Dec 2026 (Astra 6.3).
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
# A figure: digits with an optional decimal part, and a sign only where it is a sign (not the dash of 2016-2026). An
# exponent stays part of its figure, so a figure written with one matches nothing in the record.
NUM = re.compile(r"(?<![\w.])[-+]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?")
TEST = r"\bH\d+[a-z]\b"
SAID = {"held": "holds", "hold": "holds", "failed": "fails", "fail": "fails"}
VERDICTS = ("not supported", "not yet", "descriptive", "holds", "fails")
MIN_ROWS = 20          # the table of 11 Dec 2026 has 20 rows; a row taken out must lower this on purpose


def figures(text):
    """Every figure in the text, a true minus sign (U+2212) read as '-' and '.444' as '0.444'."""
    return [re.sub(r"^([-+]?)\.", r"\g<1>0.", f) for f in NUM.findall(text.replace("\u2212", "-"))]


def bars(text):
    """The figures the text calls a bar: 'bar 0.25', 'bar under 1.0', 'a bar of 0.5'."""
    return {figures(m.group(1))[0] for m in re.finditer(r"\bbar (?:under |of )?([-+\u2212]?\.?\d[\d.]*)", text)}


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


def parent(test, rec):
    """The key of the record row that judges `test`, or None: a lettered test by its hypothesis's row, when that row
    names it; anything else by its own row, unless that row judges lettered tests instead."""
    m = re.fullmatch(r"(H\d+)[a-z]", test)
    if m:
        return m.group(1) if re.search(rf"\b{test}\b", rec.get(m.group(1), "")) else None
    return test if test in rec and not re.search(rf"\b{re.escape(test)}[a-z]\b", rec[test]) else None


def said_of(row, test):
    """What a record row says of `test`: for a lettered test, each stretch from its name to the next lettered test's
    ("H5a and H5b" is one name for both), with the row's id, hypothesis and registration cells, and its companion
    readings (from the word Companion on); for a whole hypothesis, the whole row."""
    if not re.fullmatch(TEST, test):
        return row
    cells = row.strip().strip("|").split("|")
    rest = "|".join(cells[3:])
    names = list(re.finditer(rf"{TEST}(?:(?:,| and) {TEST})*", rest))
    ends = [m.start() for m in names[1:]] + [len(rest)]
    mine = [rest[m.start():e] for m, e in zip(names, ends) if re.search(rf"\b{test}\b", m.group(0))]
    return " ".join([*cells[:3], *mine, *re.findall(r"\bCompanion\b.*", rest)])


def table_rows(table):
    """The marked table -> (the cells of each row under its header, problems). Every line that is not blank must be a
    row, with the header's number of cells."""
    lines = [ln.strip() for ln in table.splitlines() if ln.strip()]
    rows = [[c.strip() for c in ln[1:-1].split("|")] for ln in lines if re.fullmatch(r"\|.*\|", ln)]
    bad = [f"not a row of the table: {ln[:60]}" for ln in lines if not re.fullmatch(r"\|.*\|", ln)]
    if len(rows) < 2 or not all(re.fullmatch(r":?-+:?", c) for c in rows[1]):
        return [], bad + ["the table has no header and rule"]
    return rows[2:], bad + [f"{r[0]}: {len(r)} cells, the header has {len(rows[0])}" for r in rows[2:] if len(r) != len(rows[0])]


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
    rows, bad = table_rows(table)
    problems += bad
    seen, table_figs = set(), set()
    for cells in rows:
        test = re.sub(r"[*_]", "", cells[0]).strip()
        key = parent(test, rec)
        if test in seen:
            problems.append(f"{test}: listed twice")
        seen.add(test)
        cov["rows"] += 1
        if key is None:
            problems.append(f"{test}: the record (hypotheses/README.md) judges no test of that name")
            continue
        own = said_of(rec[key], test)
        for c in cells[1:]:
            for f in figures(c):
                cov["figures"] += 1
                table_figs.add(f)
                if f not in figures(own):
                    problems.append(f"{test}: {f} is not a figure the record's {key} row gives {test}")
        for f in sorted(bars(cells[-1]) - bars(own)):
            problems.append(f"{test}: {f} is called the bar; the record's is {', '.join(sorted(bars(own))) or 'none'}")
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
    if not figures(answer):
        problems.append("the answer holds no figures: agreement on nothing is not agreement")
    for m in re.finditer(r"\b(H\d+[a-z]?)\b((?:(?!\bH\d+[a-z]?\b|[.;](?:\s|$)).)*)", answer, re.S):   # to the clause's end
        test, claim = m.groups()
        key = parent(test, rec)
        if key is None:
            problems.append(f"the answer names {test}: the record judges no test of that name")
            continue
        problems += [f"the answer gives {test} {f}, which the record does not" for f in figures(claim)
                     if f not in figures(said_of(rec[key], test))]
        for w in re.findall(rf"\b({'|'.join((*VERDICTS, *SAID))})\b", claim, re.I):
            v = SAID.get(w.lower(), w.lower())
            if v not in recorded_verdicts(rec[key], test):
                problems.append(f"the answer says {test} {v}; the record: {', '.join(sorted(recorded_verdicts(rec[key], test)))}")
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
