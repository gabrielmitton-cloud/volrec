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

# 25 Dec 2026: the prose. Each paragraph with a figure, in the sections that state results, names the record passages it
# was copied from ("<!-- held: ... -->"), and every figure in it must stand in one of them.
RECORD = {"h3.md": """# H3

## Calibration, one day
the band gave 3.97, then 0.59

## Result: the reading of record
- **H3a HOLDS:** 0.708 over 205 readings on 41 days (limit 1.0)
- **H3b HOLDS:** mean gap -0.444

**Companion reading.** 95% interval 0.299 to 1.117
- p 0.069

## Adjustment log
0.111
""", "h5.md": """**H5f, read once** (5 days):

- **H5f-a HOLDS:** median **0.500**
- **H5f-b HOLDS:** 64 of 64

**H5e, FINAL reading**
- 0.91 against 0.5
""", "log.md": """### Friday

- *Found: old quotes.* 53 of 109 rows
  were stamped early, 2 on other days
- *Nobody saw it.* 0.777

1. **A fault.** Corrected:
   | step (mean) | USO | GLD |
   |---|---|---|
   | data | +0.02 (mean abs 0.04) | -0.01 |
   | **left** | +0.05 | 0.02 |
   the remainder is 0.888
""",}
KEYS = {"h3-result": ("h3.md", "## Result: the reading of record"), "h3-companion": ("h3.md", "**Companion reading.**"),
        "h3-calibration": ("h3.md", "## Calibration, one day"), "h5f": ("h5.md", "**H5f, read once**"),
        "h5fa": ("h5.md", "- **H5f-a HOLDS"), "h5-all": ("h5.md", None)}


def prose(body, title="5.2 Strike coverage"):
    return f"# Draft\n\n## 2. Related work\n\nSaid in 2005.\n\n### {title}\n\n{body}\n\n## 6. Limitations\n\nOther text, 77.\n"


def held(body, title="5.2 Strike coverage", covered=("5.2",), sources=KEYS):
    return pc.held(prose(body, title), RECORD.__getitem__, sources=sources, covered=covered)


b = pc.passage(RECORD["h3.md"], "## Result: the reading of record")
check("a passage that opens with a heading runs to the next heading of its level, companions included",
      "0.708" in b and "1.117" in b and "0.111" not in b and "3.97" not in b)
b = pc.passage(RECORD["h3.md"], "**Companion reading.**")
check("a passage that opens in bold runs to the next heading, its bullets included",
      "0.299" in b and "0.069" in b and "0.708" not in b and "0.111" not in b)
b = pc.passage(RECORD["h5.md"], "- **H5f-a HOLDS")
check("a passage that opens as a bold bullet stops at the next one", "0.500" in b and "64" not in b)
b = pc.passage(RECORD["log.md"], "- *Found: old quotes.*")
check("a passage that opens as a plain bullet stops at the next bullet, its own second line included",
      "53" in b and "2 on other" in b and "0.777" not in b)
b = pc.passage(RECORD["log.md"], "| step (mean) | USO | GLD |")
check("a passage that opens on a table's header is that table, indented or not, and nothing after it",
      "0.02" in b and "0.05" in b and "0.888" not in b and "53" not in b)
b = pc.passage(RECORD["log.md"], "| data | +0.02")
check("a passage that opens on a table's row is that row alone", "0.04" in b and "0.05" not in b)
check("an opening the record does not hold, or holds twice, gives no passage",
      pc.passage(RECORD["h5.md"], "**H9") is None and pc.passage(RECORD["h5.md"], "HOLDS") is None)

p, cov = held("<!-- held: h3-result -->\nThe mean gap was 0.708 over 41 days, against 1.0.")
check(f"a paragraph whose figures stand in the passage it names passes, and is counted ({cov})",
      p == [] and cov["paragraphs"] == 1 and cov["figures"] == 3)
p, _ = held("<!-- held: h3-result -->\nThe mean gap was 0.780.")
check("a figure that is not in the named passage is refused, with the section and the figure",
      len(p) == 1 and "0.780" in p[0] and "5.2" in p[0])
p, _ = held("<!-- held: h3-calibration -->\nThe mean gap was 0.708.")
check("a figure that stands elsewhere in the same file, outside the named passage, is refused", len(p) == 1 and "0.708" in p[0])
p, _ = held("The mean gap was 0.708.")
check("a paragraph with a figure that names no record is refused", len(p) == 1 and "names no record" in p[0])
p, _ = held("No figure here, only words.")
check("a section with no figure at all is refused: agreement on nothing is not agreement", any("no figure" in x for x in p))
p, _ = held("Words.\n\n<!-- held: h3-result -->\nThe gap was 0.708.")
check("a paragraph without a figure needs no record", p == [])
p, _ = held("<!-- held: h3-result, h5f -->\nThe gap was 0.708 and the median 0.500.")
check("a paragraph may name two passages", p == [])
p, _ = held("<!-- held: h3-rezult -->\nThe gap was 0.708.")
check("a record name that does not exist is refused", any("h3-rezult" in x for x in p))
p, _ = held("<!-- held: h5f -->\nThe median was 0.500.", sources={"h5f": ("h5.md", "**H5f, read twice**")})
check("a named passage that has gone from its file is refused", any("h5f" in x and "passage" in x for x in p))
p, _ = held("<!-- held: h5-all -->\nIt was 0.91 against 0.5.")
check("a record named whole is read whole", p == [])
p, _ = held("<!-- held: h3-result; also 30 -->\nWithin 30% of the price the gap was 0.708.")
check("a figure that is a definition, not a reading, may be listed beside the record", p == [])
p, _ = held("<!-- held: h3-result; also 30, 50 -->\nWithin 30% of the price the gap was 0.708.")
check("a listed figure the paragraph does not use is refused (a list nobody prunes hides a mistake)",
      len(p) == 1 and "50" in p[0])
p, _ = held("<!-- held: h3-result -->\nIt read low, by 0.444 points.")
check("a figure whose sign is said in words matches the recorded one", p == [])
p, _ = held("<!-- held: h3-result -->\nThe mean gap was +0.444.")
check("a figure printed with the wrong sign is refused", len(p) == 1 and "+0.444" in p[0])
p, _ = held("<!-- held: h3-result, h3-companion; rounded -->\nIt averaged 0.71, and the interval reaches 1.12.")
check("a paragraph marked rounded may give a recorded figure to fewer decimals", p == [])
p, _ = held("<!-- held: h3-result -->\nIt averaged 0.71.")
check("without that mark a rounded figure is refused", len(p) == 1 and "0.71" in p[0])
p, _ = held("<!-- held: h3-result; rounded -->\nIt averaged 0.70.")
check("a rounded figure must be the recorded one rounded, not cut short", len(p) == 1 and "0.70" in p[0])
p, _ = held("<!-- held: h3-result -->\n\nThe gap was 0.708.")
check("a record comment stands directly above its paragraph, or it holds nothing", any("names no record" in x for x in p))
p, _ = held("<!-- held: h3-result -->\n| band | gap |\n|---|---|\n| all | 0.708 |\n| none | 0.111 |")
check("a table is one paragraph: each figure in it is held", len(p) == 1 and "0.111" in p[0])
p, _ = held("<!-- held: h3-result -->\nThe gap was 0.708.", covered=("5.2", "5.3"))
check("a covered section that is missing is refused", any("5.3" in x for x in p))
p, _ = held("<!-- held: h3-result -->\nThe gap was 0.708.\n\n#### A smaller heading\n\nAnd 0.999.")
check("a smaller heading inside a covered section does not end it", any("0.999" in x for x in p))
p, _ = held("<!-- held: h3-result -->\nThe gap was 0.708 (H3a, section 5.4, Table 3, Figure 2).")
check("the names of tests, sections, tables and figures are not readings", p == [])
p, _ = held("<!-- held: h3-result -->\nOn 11 November 2026 the gap was 0.708; Jiang and Tian (2005) say why.")
check("a date and a citation's year are not readings", p == [])

p, _ = held("<!-- held: h3-result -->\nRegistered 2026-09-12, the gap was 0.708.")
check("a date written 2026-09-12 is not a reading", p == [])
p, _ = held("Words.\n\n$$\\sigma^2 = \\frac{2}{T}\\sum_i Q(K_i)$$\n\n<!-- held: h3-result -->\nThe gap was 0.708.")
check("a displayed formula holds no readings", p == [])
p, _ = held("<!-- held: h3-result -->\nIt cost $0.70 and $0.999 a day, 0.708 in all.")
check("money is a figure like any other", len(p) == 2 and any("0.70 " in x for x in p) and any("0.999" in x for x in p))
p, _ = problems(paper(answer="H7a failed: 0.316 against 0.25 (Figure 1), from 9 October 2026."))
check("the answer may name a figure's number and a date", p == [])

# Citations and the reference list: each needs the other.
REFS = """## References

Jiang, G. J., and Tian, Y. S. (2005). One title.

Jiang, G. J., and Tian, Y. S. (2007). Another
title.

Gonzalez-Perez, M. T. (2015). A third.

Cboe Global Indices (2026). *A rule book*.
"""
CITING = ("# D\n\n## 1. Introduction\n\nJiang and Tian (2005, 2007) show it (Gonzalez-Perez 2015). From September 2026, by its rules "
          "(Cboe Global\nIndices 2026).\n\n")
check("a text whose citations and references match passes", pc.citations(CITING + REFS) == [])
check("a pair of authors joined by & is the same pair", pc.citations(CITING.replace("Jiang and Tian", "Jiang & Tian") + REFS) == [])
p = pc.citations(CITING.replace("(2005, 2007)", "(2005, 2008)") + REFS)
check("a citation with no reference is refused, and so is the reference left uncited",
      any("2008" in x and "Jiang" in x for x in p) and any("2007" in x for x in p) and len(p) == 2)
p = pc.citations(CITING.replace(" (Gonzalez-Perez 2015)", "") + REFS)
check("a reference that nobody cites is refused", len(p) == 1 and "Gonzalez-Perez" in p[0])
p = pc.citations(CITING.replace("Gonzalez-Perez 2015", "Smith, Lee and Gonzalez-Perez 2015") + REFS)
check("a citation is known by its first author", any("Smith" in x for x in p))
p = pc.citations(CITING.replace("(Cboe Global\nIndices 2026)", "") + REFS)
check("an organisation's reference must be cited too", len(p) == 1 and "Cboe Global Indices" in p[0])
check("a text with no reference list is refused", pc.citations(CITING) != [])
p = pc.citations(CITING + REFS + "\n## Draft history\n\nBrown (1999) was dropped.\n")
check("the draft history is not part of the paper", p == [])

print(f"\nRESULT: {fails} failure(s)")
sys.exit(1 if fails else 0)
