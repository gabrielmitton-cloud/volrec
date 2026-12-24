"""Known-answer tests for tools/paper_check.py (11 Dec 2026): the paper draft's results table and answer are held to
the record, hypotheses/README.md, row by row. Synthetic text only; no real file is read.
Run: python tools/test_paper_check.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
fails = 0


def check(name, cond):
    global fails
    print(("  PASS  " if cond else "  FAIL  ") + name)
    fails += not cond


try:
    import paper_check as pc
except Exception as e:                             # noqa: BLE001  a missing module reads as a FAIL, never a pass
    print(f"  FAIL  paper_check imports ({type(e).__name__}: {e})")
    print("\nRESULT: 1 failure(s)")
    sys.exit(1)

REG = """| id | hypothesis | registered | tested | outcome |
|---|---|---|---|---|
| H3 | Free data reproduces the index | 2026-09-12 | 2026-11-13 | **H3a HOLDS** (gap 0.708 over 205 readings; bar under 1.0); **H3b HOLDS** (mean gap -0.444) |
| H5 | Wings | 2026-09-19 | H5a holds weakly | H5e (23 Sep, judged from 23 Sep) and H5f holds (25 Sep); **H5e FINAL FAILS (12 Nov): 0.91 vs 0.5** |
| H7 | Cboe's rules | 2026-10-08 | read once | **H7a FAILS** (0.316 for USO; bar 0.25) |
| H8 | Same quotes within +/-0.10 points | 2026-12-04 | not yet (read on or after 30 Jan 2027) | registered |
"""
ROWS = ["| H3a | Free data reproduces the index | 2026-09-12 | **Holds**: gap 0.708 over 205 readings (bar under 1.0) |",
        "| H3b | | | **Holds**: mean gap -0.444 |",
        "| H5e | Wings | 2026-09-19 | **Fails** (final, 12 Nov): 0.91 against 0.5 |",
        "| H5f | | | **Holds** |",
        "| H7a | Cboe's rules | 2026-10-08 | **Fails**: 0.316 (USO); bar 0.25 |",
        "| H8 | Same quotes within +/-0.10 points | 2026-12-04 | **Not yet read**: on or after 30 Jan 2027 |"]


def paper(rows=ROWS, answer="The gap was 0.708 and 0.316; H5e failed at 0.91."):
    return ("# Draft\n\n" + pc.ANSWER_START + "\n" + answer + "\n" + pc.ANSWER_END + "\n\n" + pc.START
            + "\n| Test | Hypothesis | Registered | Result, as recorded |\n|---|---|---|---|\n" + "\n".join(rows)
            + "\n" + pc.END + "\n")


def problems(text, reg=REG):
    return pc.check(text, reg, min_rows=6)


def swap(i, old, new):
    r = list(ROWS)
    assert old in r[i], old
    r[i] = r[i].replace(old, new)
    return r


p, cov = problems(paper())
check(f"a table and answer that agree with the record pass, and say what they covered ({cov})",
      p == [] and cov["rows"] == 6 and cov["figures"] >= 12 and cov["answer_figures"] == 3)
p, _ = problems(paper(swap(0, "0.708", "0.709")))
check("a changed figure is refused, naming its row", any("H3a" in x and "0.709" in x for x in p))
p, _ = problems(paper(swap(1, "-0.444", "0.444")))
check("a dropped minus sign is refused (-0.444 printed as 0.444)", len(p) == 1 and "H3b" in p[0])
p, _ = problems(paper(swap(0, "0.708", "0.316")))
check("a figure from another hypothesis's row is refused: each row is bound to its own record row",
      any("H3a" in x and "0.316" in x for x in p))
p, _ = problems(paper(swap(2, "**Fails**", "**Holds**")))
check("a verdict that is not the recorded one is refused", len(p) == 1 and "H5e" in p[0] and "holds" in p[0])
p, _ = problems(paper(swap(3, "**Holds**", "**Fails**")))
check("H5f's verdict is read from its own clause, never from a neighbour's in the same sentence",
      len(p) == 1 and "H5f" in p[0])
p, _ = problems(paper(swap(2, "**Fails** (final, 12 Nov): 0.91", "0.91")))
check("a row with no verdict word is refused", len(p) == 1 and "H5e" in p[0] and "verdict" in p[0])
p, _ = problems(paper(ROWS + ["| H9 | A new claim | 2027-01-01 | **Holds** |"]))
check("a row for a hypothesis the record does not have is refused", any("H9" in x for x in p))
p, _ = problems(paper(answer="The gap was 0.708 and 0.317."))
check("a figure in the answer that the table does not hold is refused", len(p) == 1 and "0.317" in p[0])
p, _ = problems(paper(ROWS[:5]))
check("a table shorter than its floor is refused (a dropped row is not a passing check)",
      any("rows" in x for x in p))
p, _ = problems(paper().replace(pc.END, ""))
check("a table without its end marker is refused", any("marker" in x for x in p))
p, _ = problems(paper().replace(pc.ANSWER_START, ""))
check("an answer without its start marker is refused", any("marker" in x for x in p))
p, _ = problems(paper(), reg=REG.replace("| H7 |", "| H7x |"))
check("a row whose record row is missing is refused, never skipped", any("H7a" in x for x in p))
p, _ = problems(paper(swap(4, "0.316 (USO)", "0.316 (USO), 0.0316")))
check("a figure that only looks like a recorded one (0.0316 beside 0.316) is refused", len(p) == 1 and "0.0316" in p[0])
p, cov = problems(paper(["| H5f | | | **Holds** |", "| H3b | | | **Holds** |", "| H7a | | | **Fails** |",
                          "| H5e | | | **Fails** |", "| H8 | | | **Not yet read** |", "| H3a | | | **Holds** |"],
                         answer="x"))
check("a table with no figure at all is refused: agreement on nothing is not agreement", any("figures" in x for x in p))
p, _ = problems(paper(ROWS + [ROWS[0]]))
check("a test listed twice is refused", any("twice" in x and "H3a" in x for x in p))

# 23 Dec 2026, from Astra 6.3's review of 14 Dec: each case below passed before.
p, _ = problems(paper(swap(1, "-0.444", "0.708")))
check("a figure from a sibling test in the same record row is refused (H3a's 0.708 under H3b)",
      len(p) == 1 and "H3b" in p[0] and "0.708" in p[0])
p, _ = problems(paper(swap(4, "0.316 (USO); bar 0.25", "0.25 (USO); bar 0.316")))
check("an estimate and its bar that have traded places are refused", any("H7a" in x and "bar" in x for x in p))
p, _ = problems(paper(answer="H5e held at 0.316 and H7a failed at 0.91."))
check("an answer that gives two tests each other's figures and one the wrong verdict is refused on each count",
      any("H5e" in x and "0.316" in x for x in p) and any("H7a" in x and "0.91" in x for x in p)
      and any("H5e" in x and "holds" in x for x in p))
p, _ = problems(paper(answer="Free data costs little."))
check("an answer with no figure is refused", any("answer" in x for x in p))
for written, name in (("-.999", "a decimal without its leading zero"), ("\u22120.445", "a minus sign U+2212"),
                      ("-0.444e9", "an exponent")):
    p, _ = problems(paper(swap(1, "-0.444", written)))
    check(f"a wrong figure written with {name} is refused, not skipped", len(p) == 1 and "H3b" in p[0])
p, _ = problems(paper(swap(1, "-0.444", "\u22120.444")))
check("the recorded figure written with a true minus sign passes", p == [])
p, _ = problems(paper(swap(1, "| H3b |", "| H3zz |")))
check("a test name the record does not hold is refused, never read as its hypothesis", any("H3zz" in x for x in p))
p, _ = problems(paper(swap(1, "| H3b |", "| H3 |")))
check("a hypothesis named where the record judges its lettered tests is refused", any("H3:" in x for x in p))
p, _ = problems(paper(ROWS + [" | H3b | | | **Holds**: 9.999 |"]))
check("a row that starts with a space is read like any other", any("twice" in x for x in p) and any("9.999" in x for x in p))
p, _ = problems(paper(ROWS + ["a line that is no row"]))
check("text between the table's markers that is not a row is refused", any("not a row" in x for x in p))
p, _ = problems(paper(swap(1, "| H3b | | |", "| H3b | |")))
check("a row with another number of cells than the header is refused", any("cells" in x for x in p))

print(f"\nRESULT: {fails} failure(s)")
sys.exit(1 if fails else 0)
