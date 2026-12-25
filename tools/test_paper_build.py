"""Known-answer tests for tools/paper_build.py (25 Dec 2026): the typeset copy of the paper says what the draft says, its
figures come from the record, and what it cannot set is refused, never printed wrong. Run: python tools/test_paper_build.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_build as pb   # noqa: E402

fails = 0


def check(name, cond):
    global fails
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    fails += not cond


def refused(f, *a):
    try:
        f(*a)
    except pb.Refused as e:
        return str(e)
    return ""


def text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


# words
h = pb.inline('A **bold** and *slanted* `x*y*z` with "quotes", it\'s 5 < 6 & more')
check(f"bold, italics, code, quotes and the characters HTML keeps for itself ({h})",
      h == "A <strong>bold</strong> and <em>slanted</em> <code>x*y*z</code> with “quotes”, it’s 5 &lt; 6 &amp; more")
check("italics that open inside a word's bracket, and two in one line",
      pb.inline("the price *Q(K)* and *K₀*.") == "the price <em>Q(K)</em> and <em>K₀</em>.")
check("a web address becomes a link and keeps its full stop outside",
      pb.inline("See https://doi.org/10.1/x(76)9-6.") == 'See <a href="https://doi.org/10.1/x(76)9-6">https://doi.org/10.1/x(76)9-6</a>.')
check("a quote mark after a bracket or a dash opens", pb.inline('("one" — "two")') == "(“one” — “two”)")

# blocks
FIGS = {"one": "<svg>1</svg>"}
page = pb.body("""# The title

**A. Author**, A College

## Abstract

Short.

## 1. First

<!-- held: a; also 3 -->
A paragraph
on two lines.

1. *Do this.* First
   thing.

<!-- held: b -->
2. *Then that.*

- one `a`
- two
  more

$$\\sigma^2 = 1$$

<!-- figure: one -->

<!-- held: a -->
**Figure 1. What it shows.** The rest.

**Table 1. Numbers.**

<!-- held: a -->
<!-- results-table: start -->
| a | b |
|---|---|
| 1 | **2** |
<!-- results-table: end -->

## Draft history

Secret note.
""", figures=FIGS, formulas={r"\sigma^2 = 1": "<math>F</math>"})
check("the title, the author and the abstract are set apart",
      '<h1>The title</h1>' in page and 'class="author"' in page and 'class="abstract"' in page)
check("a paragraph over two lines is one paragraph, its comment gone", "<p>A paragraph on two lines.</p>" in page and "held" not in page)
check("a numbered list broken by a comment keeps its numbers",
      '<ol start="1"><li><em>Do this.</em> First thing.</li></ol>' in page and '<ol start="2"><li><em>Then that.</em></li></ol>' in page)
check("a bulleted list keeps an item's second line", "<ul><li>one <code>a</code></li><li>two more</li></ul>" in page)
check("the formula is set as mathematics", '<div class="formula"><math>F</math></div>' in page)
check("a figure takes the caption under it",
      re.search(r'<figure[^>]*><svg>1</svg><figcaption><strong>Figure 1. What it shows.</strong> The rest.</figcaption></figure>', page))
check("a table takes the caption above it, and its markers go",
      re.search(r'<figure class="table"><figcaption><strong>Table 1. Numbers.</strong></figcaption><table>', page)
      and "results-table" not in page)
check("a column of numbers is set as one", "<th class=n>a</th>" in page and "<td class=n><strong>2</strong></td>" in page)
words = pb.body("# T\n\n| a | b |\n|---|---|\n| x | 19 Sep 2026, after one day of far strikes |\n", FIGS, {})
check("a column of sentences that open with a date is not a column of numbers", "<td>19 Sep 2026, after" in words)
rows = lambda n: "**Table 1. T.**\n\n| a |\n|---|\n" + "| x |\n" * n   # noqa: E731
check("a table of over ten rows may cross a page, a shorter one may not",
      'class="table long"' in pb.page("# T\n\n" + rows(11), FIGS) and 'class="table long"' not in pb.page("# T\n\n" + rows(10), FIGS))
check("the draft history is left out of the copy", "Secret" not in page and "Draft history" not in page)
check("nothing of the markup is left in the words", not re.search(r"\*\*|<!--|\$\$|\|---", page))

# refusals
R = {"figures": FIGS, "formulas": {}}
check("a formula it cannot set is refused", "formula" in refused(lambda: pb.body("# T\n\n$$x$$\n", **R)))
check("a figure it cannot draw is refused", "two" in refused(lambda: pb.body("# T\n\n<!-- figure: two -->\n\n**Figure 1. X.** y\n", **R)))
check("a figure without its caption is refused", "caption" in refused(lambda: pb.body("# T\n\n<!-- figure: one -->\n\nWords.\n", **R)))
check("figures out of order are refused",
      "Figure 2" in refused(lambda: pb.body("# T\n\n<!-- figure: one -->\n\n**Figure 2. X.** y\n", **R)))
check("tables out of order are refused", "Table 2" in refused(lambda: pb.body("# T\n\n**Table 2. X.**\n\n| a |\n|---|\n| 1 |\n", **R)))
check("a table row with another number of cells is refused", "cells" in refused(lambda: pb.body("# T\n\n| a | b |\n|---|---|\n| 1 |\n", **R)))
check("markup it does not know is refused, never printed raw", "not set" in refused(lambda: pb.body("# T\n\nA **bold with no end.\n", **R)))

# the figures come from the record
read = lambda path: (pb.ROOT / path).read_text()   # noqa: E731
real = pb.figures(read)
check("the four figures are drawn", set(real) == {"minute", "bands", "funds", "steps"} and all(v.startswith("<svg") for v in real.values()))
for name, needs in (("minute", ("0.021", "0.369", "0.630", "0.010", "0.037", "0.207")), ("bands", ("3.97", "1.31", "0.59")),
                    ("funds", ("0.363", "0.443", "0.461", "0.504", "1.767", "0.708")),
                    ("steps", ("+0.02", "−0.48", "+0.93", "−0.28", "+0.05", "−0.01", "−0.03", "+0.28", "+0.17"))):
    check(f"figure '{name}' labels the recorded figures", all(n in text(real[name]) for n in needs))
moved = pb.figures(lambda path: read(path).replace("0.369", "0.411"))
check("change the record and the figure changes with it", "0.411" in moved["minute"] and "0.369" not in moved["minute"])
gone = refused(pb.figures, lambda path: read(path).replace("mean absolute: |E - C|", "mean: |E - C|"))
check(f"a figure whose reading is gone from the record is refused ({gone[:70]})", gone != "")
bars = pb.bars_svg([("Oil", [("market", 0.02, "blue"), ("free", 0.4, "orange")])], 0.8, "points")
w = [float(x) for x in re.findall(r'data-bar width="([\d.]+)"', bars)]
check(f"a bar's length is its value on one scale from zero ({w})", len(w) == 2 and abs(w[1] / w[0] - 20) < 0.5)

starts = [float(x) - 6.7 * len(v) for x, v in re.findall(r'<text x="([\d.]+)" y="[\d.]+" class="v e">([^<]+)<', real["steps"])]
check(f"a bar to the left keeps its number clear of the row's name ({min(starts, default=0):.0f} > 228)", len(starts) == 4 and min(starts) > 228)

check("the figures' labels are set with the text's own apostrophes", not any("'" in text(v) or "&#x27;" in v for v in real.values()))

print(f"\nRESULT: {fails} failure(s)")
sys.exit(1 if fails else 0)
