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
25 Dec 2026: the prose too. In the sections of COVERED, a paragraph (or table, list or caption) with a figure in it opens
with a comment naming the passages of the record it was copied from, for example
    <!-- held: h3-result, h1; also 30; rounded -->
and every figure in it must stand in one of those passages (SOURCES). "also" lists figures that are definitions, not
readings (a 30-day horizon); "rounded" lets a recorded figure be given to fewer decimals. Dates, years, clock times and the
numbers of sections, tables and figures are not readings. What it cannot see: a right figure in a wrong sentence, and a
number written as a word. A person reads for those.
It reads and prints; it writes nothing. Decided 11 Dec 2026 (Vega, under Gabriel's go-ahead; his to veto): a
standalone check with its own suite while the paper is a draft; it joins the pressure test, with a mutant, when the
paper's final text exists.
Run: python tools/paper_check.py        (exit 0: VERIFIED; 1: a problem; each one named)"""
import re
import sys
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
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
H1, H3 = "hypotheses/2026-09-06-h1-vrp-long-sample.md", "hypotheses/2026-09-12-h3-free-data-model-free.md"
H4 = "hypotheses/2026-09-13-h4-hedged-gains-across-the-surface.md"
H5, H7 = "hypotheses/2026-09-19-h5-wing-quote-quality.md", "hypotheses/2026-10-08-h7-free-feed-cboe-replica.md"
H11 = "hypotheses/2026-12-26-h11-free-feed-apple-and-new-days.md"
TIMING, LAB = "hypotheses/2026-11-06-index-timing.md", "lab/REGISTRATION.md"
# The passages a paragraph may name: the file, and the words the passage opens with (None: the whole file). A passage ends
# where the next one of its kind begins; passage() has the rule.
SOURCES = {
    "register": ("hypotheses/README.md", None),
    "h1-table": (H1, "| pair | N | mean premium | t | p | positive |"),
    "h1-counts": (H1, "**Nine of the eleven pairs reproduce exactly**"),
    "h1-null": (H1, "## Why this hypothesis exists"),
    "h3-calibration": (H3, "## Calibration, 2026-09-11"),
    "h3-known": (H3, "## Calibration, 17 September 2026"),
    "h3-wide": (H3, "## The first registered reading of the wide prediction"),
    "h3-prior": (H3, "## Prior art, read 23 September 2026"),
    "h3-result": (H3, "## Result: the reading of record"),
    "h3-companion": (H3, "**Companion reading, added 25 Dec 2026"),
    "daycount": (H3, "## The day count, stated by Bloomberg"),
    "h5e-registered": (H5, "## H5e \u2014 registered 23 September 2026"),
    "h5-stale": (H5, "## The unmatched contracts are listed"),
    "h5ab": (H5, "- **Corrected reading, 17 October 2026"),
    "h5f": (H5, "**H5f, read 25 September 2026"),
    "h5f-band": (H5, "**The strikes inside ±30%, added 25 Dec 2026"),
    "h5d": (H5, "**H5d HOLDS.**"),
    "h5e": (H5, "**H5e, FINAL reading"),
    "h5e-companion": (H5, "**Companion readings, added 13 Nov 2026 beside the FINAL"),
    "h7": (H7, "**H7, reading over 9 Oct"),
    "h7-companion": (H7, "**Companion readings, added 13 Nov 2026"),
    "h11a": (H11, "**H11a, read once, on Sat 26 Dec 2026**"),
    "timing": (TIMING, "## Result"),
    "h4-overlap": (H4, "- **2026-12-23 \u2014 a note from the whole-project review"),
    "h8-pilot": ("H8-DRAFT.md", "## Calibration readings (pilot, NOT a test"),
    "decomposition": ("HANDOFF.md", "| step (mean) | USO vs OVX | GLD vs GVZ |"),
    "outage": ("HANDOFF.md", "- *Found: the free feed was down just before the recorder on Mon 14 Dec.*"),
    "opra-cost": ("HANDOFF.md", "- **H8 scope CHANGED to A+TSLA, 10 Oct"),
    "timesfm": ("HANDOFF.md", "### 15.4 Result"),
    "reproduction": ("TEST-INVENTORY.md", "| test | how | result |"),
    "lab": (LAB, None),
}
# The sections whose every figure is held to a passage: all that state a result. 5 covers 5.1 to 5.4 and the table.
COVERED = ("Abstract", "1", "4", "5", "5b", "6", "7", "Appendix B. Side studies", "Appendix C. Reproducing the paper")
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
    answer = NOT_READINGS.sub(" ", answer)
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


MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
NOT_READINGS = re.compile(
    r"<!--.*?-->|\$\$.*?\$\$|`[^`]*`|\]\([^)]*\)|https?://\S+"                 # comments, a displayed formula, code, addresses
    rf"|\b\d{{4}}-\d\d-\d\d\b|\b\d{{1,2}}(?:(?:, | and | to |-|\u2013)\d{{1,2}})* {MONTH}(?: \d{{4}})?|\b{MONTH} \d{{4}}\b"         # dates
    r"|\b\d{1,2}:\d\d\b|\b(?:19|20)\d\d\b"                                                # clock times, years
    r"|\b(?:sections?|tables?|figures?) \d+[a-z]?(?:\.\d+)?(?:(?:, | and |, and )\d+[a-z]?(?:\.\d+)?)*", re.I | re.S)


NOT_READINGS_URL = re.compile(r"<!--.*?-->|`[^`]*`|https?://\S+", re.S)


def passage(text, opening):
    """The passage of a record that opens on the one line holding `opening`, or None: a heading's runs to the next heading
    of its level or above, a bullet's to the next bullet, bold paragraph or heading, any other's to the next bold paragraph
    or heading; a table's header brings its table, a table's row is that row alone. None as the opening: the whole text."""
    if opening is None:
        return text
    lines = text.splitlines()
    at = [i for i, ln in enumerate(lines) if opening in ln]
    if len(at) != 1:
        return None
    first = lines[at[0]]
    if first.lstrip().startswith("|"):
        if not re.match(r"\s*\|[-:| ]+\|\s*$", "".join(lines[at[0] + 1:at[0] + 2])):
            return first
        end = next((i for i in range(at[0], len(lines)) if not lines[i].lstrip().startswith("|")), len(lines))
        return "\n".join(lines[at[0]:end])
    level = re.match(r"(#+) ", first)
    stop = re.compile(rf"#{{1,{len(level[1])}}} " if level else
                      r"- |\*\*|#+ " if first.startswith("- ") else r"\*\*|#+ ")
    end = next((i for i in range(at[0] + 1, len(lines)) if stop.match(lines[i])), len(lines))
    return "\n".join(lines[at[0]:end])


def sections(paper):
    """{key: body} for each heading from ## down: "5.2" for "5.2 Strike coverage", "7" for "7. Conclusion", else the title.
    A section runs to the next heading of its level or above."""
    lines, out = paper.splitlines(), {}
    heads = [(i, len(m[1]), m[2].strip()) for i, ln in enumerate(lines) if (m := re.match(r"(#{2,4}) (.*)", ln))]
    for n, (i, level, title) in enumerate(heads):
        end = next((j for j, lv, _ in heads[n + 1:] if lv <= level), len(lines))
        m = re.match(r"(\d+[a-z]?(?:\.\d+)*)\.? ", title)
        out[m[1] if m else title] = "\n".join(ln for ln in lines[i + 1:end] if not re.match(r"#{2,4} ", ln))
    return out


def in_record(f, recorded, rounded):
    """Is the figure `f` one of `recorded`? One without a sign may be a signed figure whose sign is said in words; with
    `rounded`, it may be a recorded figure to fewer decimals (halves either way, never cut short)."""
    same = recorded | ({r.lstrip("+-") for r in recorded} if f[0] not in "+-" else set())
    if f in same:
        return True
    places = len(f.partition(".")[2])
    step = Decimal(1).scaleb(-places)
    return rounded and any(len(r.partition(".")[2]) > places and Decimal(f) in
                           {Decimal(r).quantize(step, how) for how in (ROUND_HALF_UP, ROUND_HALF_EVEN)} for r in same)


def held(paper, read, sources=None, covered=COVERED):
    """-> (problems, {"paragraphs", "figures"}): each paragraph with a figure, in the covered sections, against the record
    passages its comment names. `read(path)` gives a record file's text."""
    sources = SOURCES if sources is None else sources
    problems, cov, secs = [], {"paragraphs": 0, "figures": 0}, sections(paper)
    for key in covered:
        if key not in secs:
            problems.append(f"section {key} is missing: its figures cannot be held to the record")
            continue
        for par in re.split(r"\n\s*\n", secs[key]):
            mine = figures(NOT_READINGS.sub(" ", par))
            if not mine:
                continue
            where = f"section {key}, \"{' '.join(re.sub(r'<!--.*?-->', '', par, flags=re.S).split())[:48]}...\""
            m = re.match(r"\s*<!-- held: ([^>]*?) -->", par)
            cov["paragraphs"] += 1
            cov["figures"] += len(mine)
            if not m:
                problems.append(f"{where}: it has figures ({', '.join(mine[:4])}) and names no record")
                continue
            names, *marks = [x.strip() for x in m[1].split(";")]
            recorded = set()
            for name in (x.strip() for x in names.split(",")):
                text = passage(read(sources[name][0]), sources[name][1]) if name in sources else None
                if text is None:
                    problems.append(f"{where}: {name} is not a record passage" if name not in sources else
                                    f"{where}: the passage {name} is not in {sources[name][0]} exactly once")
                recorded |= set(figures(text or ""))
            also = [x.strip() for k in marks if k.startswith("also ") for x in k[5:].split(",")]
            problems += [f"{where}: {f} is listed beside the record and is not used" for f in also if f not in mine]
            problems += [f"{where}: {f} is not in the record it names ({names})" for f in mine
                         if f not in also and not in_record(f, recorded, "rounded" in marks)]
    if not cov["figures"]:
        problems.append("the covered sections hold no figure: agreement on nothing is not agreement")
    return problems, cov


def citations(paper):
    """-> problems: a citation without its reference, or a reference nobody cites. A work is known by its first author (or
    its organisation) and its year. The draft history is not part of the paper."""
    paper = " ".join(paper.split("\n## Draft history")[0].split(" \n"))
    body, _, refs = paper.partition("\n## References")
    refs, sep, after = refs.partition("\n## ")
    entries = [" ".join(e.split()) for e in re.split(r"\n\s*\n", refs) if e.strip()]
    if not entries:
        return ["there is no reference list"]
    body, problems = " ".join(NOT_READINGS_URL.sub(" ", body + sep + after).split()), []
    known = {}
    for e in entries:
        m = re.match(r"([^,(]+?)(,| \().*?\b((?:19|20)\d\d)\)", e)
        if not m:
            problems.append(f"this reference opens without an author and a year: {e[:60]}")
        elif m[2] == ",":
            known[m[1], m[3]] = False
        else:                                              # an organisation: cited by its whole name
            here = re.compile(rf"{re.escape(m[1])} \(?{m[3]}")
            if not here.search(body):
                problems.append(f"nobody cites {m[1]} ({m[3]})")
            body = here.sub(" ", body)
    name = r"[^\W\d_a-z][\w\u2019'-]+"
    for m in re.finditer(rf"({name})(?:(?:, {name})*,? (?:and|&) {name}| and others)? \(?((?:19|20)\d\d(?:, (?:19|20)\d\d)*)", body):
        for year in m[2].split(", "):
            if re.fullmatch(MONTH, m[1]):
                continue
            if (m[1], year) not in known:
                problems.append(f"{m[1]} ({year}) is cited and has no reference")
            known[m[1], year] = True
    return problems + [f"nobody cites {a} ({y})" for (a, y), cited in known.items() if not cited]


def main():
    paper = PAPER.read_text()
    problems, cov = check(paper, REGISTER.read_text())
    more, prose = held(paper, lambda path: (ROOT / path).read_text())
    problems += more + citations(paper)
    for p in problems:
        print("  PROBLEM  " + p)
    print(f"checked {cov['rows']} table rows, {cov['figures']} table figures, {cov['answer_figures']} answer figures "
          f"against {REGISTER.relative_to(ROOT)}, and {prose['figures']} figures in {prose['paragraphs']} paragraphs of "
          f"sections {', '.join(COVERED)} against the passages they name")
    print(f"RESULT: {len(problems)} problem(s)" if problems else
          "RESULT: VERIFIED - every figure and verdict in the paper's results table, answer and results sections is in the "
          "record")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
