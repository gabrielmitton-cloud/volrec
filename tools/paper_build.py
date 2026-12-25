#!/usr/bin/env python3
"""Typeset PAPER-DRAFT.md as a letter-size PDF to read, with its figures drawn from the record (25 Dec 2026).

Why it exists: Gabriel asked for the paper to be "soo good" (24 Dec 2026), and a paper is judged on the page, not in Markdown.
Every number a figure shows is read from the dated passage that recorded it (paper_check.SOURCES), so a figure cannot drift
from the text, and the copy is refused while tools/paper_check.py has any problem with the draft.

  python tools/paper_build.py            # paper.html and paper.pdf into .codex-reviews/held/paper/

The copy never enters the repository: GitHub Pages would publish it, and new public content is Gabriel's call. The folder
must be one git ignores, or nothing is written. It sets the Markdown the draft uses and no more: what it does not know, it
refuses. Standard library only; Chrome prints the PDF (poster/build_poster.py's helpers).
"""
import html
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "poster")]
import paper_check as pc   # noqa: E402

OUT = ROOT / ".codex-reviews" / "held" / "paper"
TITLE = "What Does Free Options Data Cost?"
# One colour, one meaning, in every figure: orange is the free feed, blue the full market. Greys are neither.
FREE, MARKET, GREY, PALE = "#f47230", "#257de0", "#5b6470", "#b3b9c1"
FORMULAS = {
    r"\sigma^2 = \frac{2}{T}\sum_i \frac{\Delta K_i}{K_i^2}\, e^{RT} Q(K_i) - \frac{1}{T}\left(\frac{F}{K_0}-1\right)^2":
    '<math display="block"><msup><mi>σ</mi><mn>2</mn></msup><mo>=</mo><mfrac><mn>2</mn><mi>T</mi></mfrac>'
    '<munder><mo>∑</mo><mi>i</mi></munder><mfrac><mrow><mi mathvariant="normal">Δ</mi><msub><mi>K</mi><mi>i</mi></msub></mrow>'
    '<msubsup><mi>K</mi><mi>i</mi><mn>2</mn></msubsup></mfrac><msup><mi>e</mi><mrow><mi>R</mi><mi>T</mi></mrow></msup>'
    '<mi>Q</mi><mo stretchy="false">(</mo><msub><mi>K</mi><mi>i</mi></msub><mo stretchy="false">)</mo><mo>−</mo>'
    '<mfrac><mn>1</mn><mi>T</mi></mfrac><msup><mrow><mo>(</mo><mfrac><mi>F</mi><msub><mi>K</mi><mn>0</mn></msub></mfrac>'
    '<mo>−</mo><mn>1</mn><mo>)</mo></mrow><mn>2</mn></msup></math>'}


class Refused(SystemExit):
    pass


# --- the words ---------------------------------------------------------------------------------------------------------

def inline(s):
    """One run of Markdown as HTML: code, web addresses, bold, italics, typographic quotes."""
    kept = []

    def keep(h):
        kept.append(h)
        return f"\x00{len(kept) - 1}\x00"

    def link(m):
        url, tail = m[0], ""
        while url[-1] in ".,;:" or (url[-1] == ")" and url.count("(") < url.count(")")):
            url, tail = url[:-1], url[-1] + tail
        return keep(f'<a href="{html.escape(url)}">{html.escape(url)}</a>') + tail

    s = re.sub(r"`([^`]+)`", lambda m: keep(f"<code>{html.escape(m[1], quote=False)}</code>"), s)
    s = html.escape(re.sub(r"https?://\S+", link, s), quote=False)
    s = re.sub(r'(^|[\s(\[*\u2014\u2013/])"(?=\S)', "\\1\u201c", s).replace('"', "\u201d").replace("'", "\u2019")
    s = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*(?=\S)([^*]+?)(?<=\S)\*", r"<em>\1</em>", s)
    if "*" in s or "`" in s or "<!--" in s:
        raise Refused(f"not set: markup this tool does not know, in \"{s[:80]}\"")
    return re.sub("\x00(\\d+)\x00", lambda m: kept[int(m[1])], s)


def table(lines):
    rows = [[c.strip() for c in re.split(r"(?<!\\)\|", ln.strip())[1:-1]] for ln in lines]
    if len(rows) < 3 or not all(re.fullmatch(r":?-+:?", c) for c in rows[1]):
        raise Refused(f"not set: a table without its header and rule, at \"{lines[0][:60]}\"")
    if len({len(r) for r in rows}) != 1:
        raise Refused(f"not set: a table whose rows do not have the same number of cells, at \"{lines[0][:60]}\"")
    number = [all(re.match(r"\**[-+\u2212]?\d", r[i]) and len(r[i]) < 25 for r in rows[2:]) for i in range(len(rows[0]))]
    cell = lambda tag, i, c: f"<{tag}{' class=n' if number[i] else ''}>{inline(c)}</{tag}>"      # noqa: E731
    head = "".join(cell("th", i, c) for i, c in enumerate(rows[0]))
    return ("<table><thead><tr>" + head + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(cell("td", i, c) for i, c in enumerate(r)) + "</tr>" for r in rows[2:]) + "</tbody></table>")


def body(md, figures, formulas=FORMULAS):
    """The paper's Markdown as HTML. The draft history stays behind."""
    md = re.sub(r"<!--(?! figure:).*?-->\n?", "", md.split("\n## Draft history")[0], flags=re.S)
    out, waiting, caption, seen, front = [], None, None, {"Figure": 0, "Table": 0}, 0
    for chunk in (c.strip("\n") for c in re.split(r"\n[ \t]*\n", md) if c.strip()):
        lines = chunk.splitlines()
        joined = " ".join(x.strip() for x in lines)
        m = re.match(r"\*\*(Figure|Table) (A?)(\d+)\. ", joined)
        if waiting is not None and not (m and m[1] == "Figure"):
            raise Refused(f"not set: the figure '{waiting}' has no caption under it")
        if caption is not None and not joined.startswith("|"):
            raise Refused(f"not set: the caption \"{caption[:50]}\" has no table under it")
        if m and not m[2]:
            seen[m[1]] += 1
            if int(m[3]) != seen[m[1]]:
                raise Refused(f"not set: {m[1]} {m[3]} comes where {m[1]} {seen[m[1]]} is due")
        if h := re.fullmatch(r"(#{1,4}) (.+)", chunk):
            level, front = len(h[1]), front + (len(h[1]) == 1)
            out.append(f"<h{level}>{inline(h[2])}</h{level}>")
        elif f := re.fullmatch(r"<!-- figure: (\w+) -->", chunk):
            if f[1] not in figures:
                raise Refused(f"not set: no figure is named '{f[1]}'")
            waiting = f[1]
        elif waiting is not None:
            out.append(f'<figure class="chart">{figures[waiting]}<figcaption>{inline(joined)}</figcaption></figure>')
            waiting = None
        elif m:
            caption = joined
        elif chunk.startswith("|"):
            t = table(lines)
            out.append(f'<figure class="table"><figcaption>{inline(caption)}</figcaption>{t}</figure>' if caption else t)
            caption = None
        elif f := re.fullmatch(r"\$\$(.+?)\$\$", chunk, re.S):
            if f[1].strip() not in formulas:
                raise Refused(f"not set: a formula with no typeset form, {f[1][:60]}")
            out.append(f'<div class="formula">{formulas[f[1].strip()]}</div>')
        elif lines[0].startswith("- ") or re.match(r"\d+\. ", lines[0]):
            kind = r"- " if lines[0].startswith("- ") else r"\d+\. "
            items = [" ".join(x.split()) for x in re.split(rf"\n(?={kind})", chunk)]
            tag = "<ul>" if kind == "- " else f'<ol start="{int(lines[0].split(".")[0])}">'
            out.append(tag + "".join(f"<li>{inline(re.sub(kind, '', x, count=1))}</li>" for x in items) + f"</{tag[1:3]}>")
        elif front == 1 and out and out[-1].startswith("<h1>"):
            out.append(f'<p class="author">{inline(joined)}</p>')
        elif out and out[-1] == "<h2>Abstract</h2>":
            out[-1] = f'<section class="abstract"><h2>Abstract</h2><p>{inline(joined)}</p></section>'
        else:
            small = re.fullmatch(r"\*[^*]+\*", joined)
            out.append(f"<p{' class=note' if small else ''}>{inline(joined)}</p>")
    if waiting is not None or caption is not None:
        raise Refused(f"not set: the text ends before the caption or table of {waiting or caption}")
    return "\n".join(out)


# --- the figures -------------------------------------------------------------------------------------------------------

def bars_svg(groups, span, unit, limit=None, whisker=None, alt=""):
    """Bars from zero on one scale, in named groups: [(group, [(label, value, colour)])]. `span` is the scale's end, or
    (start, end). Each bar carries its value, digit for digit as given. limit = (value, words); whisker = {label: (low, high)}."""
    words = lambda s: html.escape(s.replace("'", "\u2019"))          # noqa: E731
    lo, hi = span if isinstance(span, tuple) else (0.0, span)
    left, right, width, row = 236, 588, 650, 23
    x = lambda v: left + (v - lo) / (hi - lo) * (right - left)          # noqa: E731
    y, marks = 6 + (19 if limit else 0), []
    top = y
    for title, bars in groups:
        if title:
            marks.append(f'<text x="8" y="{y + 13}" class="g">{words(title)}</text>')
            y += 22
        for label, said, colour in bars:
            v = float(said)
            a, b = sorted((x(0), x(v)))
            r, up = min(3.0, (b - a) / 2), v >= 0
            near, far = (a, b) if up else (b, a)
            s = 1 if up else -1
            marks.append(f'<text x="{left - 10}" y="{y + 13}" class="l">{words(label)}</text>'
                         f'<path data-bar width="{b - a:.2f}" fill="{colour}" d="M{near:.2f} {y + 2}H{far - s * r:.2f}'
                         f'Q{far:.2f} {y + 2} {far:.2f} {y + 2 + r:.2f}V{y + 16 - r:.2f}Q{far:.2f} {y + 16} {far - s * r:.2f} {y + 16}'
                         f'H{near:.2f}Z"/>')
            end, side = far, "" if up else " e"
            if whisker and label in whisker:
                p, q = (x(float(w)) for w in whisker[label])
                marks.append(f'<path class="w" d="M{p:.2f} {y + 9}H{q:.2f}M{p:.2f} {y + 4}V{y + 14}M{q:.2f} {y + 4}V{y + 14}"/>')
                end = max(end, q)
            marks.append(f'<text x="{end + s * 6:.2f}" y="{y + 13}" class="v{side}">{str(said).replace("-", chr(0x2212))}</text>')
            y += row
        y += 8
    step = next(s for s in (0.1, 0.2, 0.5, 1.0, 2.0) if (hi - lo) / s <= 6)
    ticks = [k * step for k in range(int(lo / step + 1e-9) if lo >= 0 else -int(-lo / step + 1e-9), int(hi / step + 1e-9) + 1)]
    grid = "".join(f'<path class="{"z" if t == 0 else "t"}" d="M{x(t):.2f} {top}V{y - 4}"/>'
                   f'<text x="{x(t):.2f}" y="{y + 9}" class="a">{f"{t:g}".replace("-", chr(0x2212))}</text>' for t in ticks)
    line = "" if not limit else (f'<path class="r" d="M{x(float(limit[0])):.2f} {top - 4}V{y - 4}"/>'
                                 f'<text x="{x(float(limit[0])):.2f}" y="{top - 11}" class="a k">{words(limit[1])}</text>')
    return (f'<svg viewBox="0 0 {width} {y + 28}" role="img" aria-label="{words(alt or unit)}" '
            f'xmlns="http://www.w3.org/2000/svg">{grid}{"".join(marks)}{line}'
            f'<text x="{(left + right) / 2}" y="{y + 24}" class="a">{html.escape(unit)}</text></svg>')


def figures(read):
    """The paper's four figures, {name: svg}, each number read from the passage that recorded it."""
    def record(name, pattern, flags=re.S):
        path, opening = pc.SOURCES[name]
        m = re.search(pattern, pc.passage(read(path), opening) or "", flags)
        if not m:
            raise Refused(f"no figure: the record passage {name} ({path}) no longer reads as the figure expects")
        return list(m.groups())

    def minute(replica, index):
        return record("timing", rf"== H7 {replica}, against {index}: (?:(?!\n== ).)*?mean absolute: \|E - C\| [\d.]+, "
                                r"\|E - I\(T\)\| ([\d.]+), \|I\(T\) - C\| ([\d.]+)")
    same = []
    for title, index in (("Oil (OVX)", "OVX"), ("Gold (GVZ)", "GVZ")):
        (market, move), (free, _) = minute("OPRA replica", index), minute("free-feed replica", index)
        same.append((title, [("Rebuilt from market quotes (OPRA)", market, MARKET), ("Rebuilt from free quotes", free, FREE),
                             ("The index itself, by the close", move, PALE)]))
    band = [(f"{words} of the price ({n} strikes)", *record("h3-calibration", rf"\| \**\+/-{b}% x {n}\** \| \**([\d.]+)\** \|"), FREE)
            for b, n, words in ((10, 20, "Within ±10%"), (20, 30, "Within ±20%"), (30, 40, "Within ±30%"))]
    fund = {f: record("h3-result", rf"\b{f} ([\d.]+), [\d.]+; \+")[0] for f in ("GLD", "SPY", "IWM", "QQQ", "USO")}
    against = {"GLD": "GVZ", "SPY": "VIX", "IWM": "RVX", "QQQ": "VXN", "USO": "OVX"}
    pooled, = record("h3-result", r"pooled mean absolute gap ([\d.]+) volatility points")
    interval = record("h3-companion", r"95% interval ([\d.]+) to ([\d.]+)")
    bar, = record("h3-result", r"\(bar: under ([\d.]+)\)")
    steps = []
    for col, title in ((0, "Oil (USO against OVX)"), (1, "Gold (GLD against GVZ)")):
        cell = lambda row: record("decomposition", rf"\| \**{row}[^|]*\|" + r"[^|]*\|" * col + r" \**([-+][\d.]+)")[0]   # noqa: E731
        steps.append((title, [("Free quotes replaced by OPRA's", cell("data"), FREE), ("Cboe's rules for quotes", cell("Cboe quote rules"), GREY),
                              ("Every listed strike", cell("coverage"), GREY), ("Cboe's monthly expiries", cell("expiry"), GREY),
                              ("Left over: rebuild less index", cell("left"), PALE)]))
    points = "Mean absolute distance, volatility points"
    return {
        "minute": bars_svg(same, 0.7, points, alt="Distance from the index at the snapshot minute, oil and gold"),
        "bands": bars_svg([("", band)], 4.0, points, alt="Distance from Cboe's index by range of strikes"),
        "funds": bars_svg([("", [(f"{f} against {against[f]}", v, FREE) for f, v in sorted(fund.items(), key=lambda kv: float(kv[1]))]
                            + [("All five, by day", pooled, GREY)])], 2.0, points, limit=(bar, f"Registered limit, {bar}"),
                          whisker={"All five, by day": interval}, alt="Distance from the index by fund, with the registered limit"),
        "steps": bars_svg(steps, (-0.8, 1.0), "Mean change at each step, volatility points",
                          alt="Steps from the free-data estimate to Cboe's index, oil and gold")}


CSS = """
@page { size: letter; margin: 1in 0.9in 0.95in; @bottom-center { content: counter(page); font: 9.5pt 'STIX Two Text', serif; } }
@page :first { @bottom-center { content: ''; } }
html { font: 10.6pt/1.42 'STIX Two Text', 'Times New Roman', serif; color: #191919; }
body { margin: 0; padding: 0 0.1in; hyphens: auto; }  /* the padding: Chrome cuts letters at the edge of the page's area */
h1 { font-size: 19pt; line-height: 1.18; text-align: center; margin: 0.2in 0.3in 0.12in; text-wrap: balance; hyphens: none; }
.author { text-align: center; margin: 0 0 0.1in; }
h2 { font-size: 13.5pt; margin: 0.26in 0 0.07in; break-after: avoid; hyphens: none; }
h3 { font-size: 11.6pt; margin: 0.19in 0 0.05in; break-after: avoid; hyphens: none; }
p { margin: 0 0 0.085in; text-align: justify; orphans: 2; widows: 2; }
ul, ol { margin: 0 0 0.085in; padding-left: 0.26in; } li { margin-bottom: 0.03in; }
.abstract { margin: 0.14in 0.45in 0.1in; font-size: 10pt; } .abstract h2 { font-size: 10.6pt; text-align: center; margin: 0 0 0.04in; }
.note { font-size: 8.9pt; line-height: 1.34; color: #444; text-align: left; }
.formula { margin: 0.08in 0 0.12in; font-size: 12pt; } math { font-family: 'STIX Two Math', math; }
code { font: 0.86em Menlo, monospace; hyphens: none; } a { color: inherit; text-decoration: none; overflow-wrap: anywhere; }
figure { margin: 0.13in 0 0.15in; } figure.chart, figure.table { break-inside: avoid; } figure.table.long { break-inside: auto; }
figcaption { font-size: 9.2pt; line-height: 1.34; text-align: left; } .chart figcaption { margin-top: 0.05in; }
.table figcaption { margin-bottom: 0.05in; }
table { border-collapse: collapse; width: 100%; font-size: 8.9pt; line-height: 1.28; border-top: 0.9pt solid #191919;
  border-bottom: 0.9pt solid #191919; hyphens: none; }
thead { display: table-header-group; } tr { break-inside: avoid; }
th { text-align: left; vertical-align: bottom; border-bottom: 0.5pt solid #191919; padding: 3pt 7pt 3pt 0; }
td { vertical-align: top; padding: 2.6pt 7pt 2.6pt 0; } th.n, td.n { text-align: center; }
.long td { padding-top: 1.6pt; padding-bottom: 1.6pt; }
.refs p { padding-left: 0.24in; text-indent: -0.24in; text-align: left; font-size: 9.4pt; line-height: 1.32; margin-bottom: 0.055in; hyphens: none; }
svg { width: 100%; height: auto; display: block; font-family: 'Helvetica Neue', Arial, sans-serif; font-size: 12px; fill: #191919; }
svg .l { text-anchor: end; } svg .g { font-weight: 600; } svg .a { fill: #666; font-size: 11px; text-anchor: middle; }
svg .v { font-variant-numeric: tabular-nums; } svg .e { text-anchor: end; } svg .t { stroke: #e4e4e4; stroke-width: 1; }
svg .z { stroke: #8a8a8a; stroke-width: 1; } svg .r { stroke: #191919; stroke-width: 1.5; stroke-dasharray: 5 4; }
svg .w { stroke: #191919; stroke-width: 1.5; fill: none; } svg .k { fill: #191919; }
"""


def page(md, figs):
    """The whole page. The reference list is set with hanging lines, and a table of over ten rows may cross a page."""
    b = body(md, figs)
    b = re.sub(r"(<h2>References</h2>\n)(.*?)(?=\n<h2>|\Z)", r'\1<div class="refs">\2</div>', b, flags=re.S)
    b = re.sub(r'<figure class="table">(?=(?:(?!</figure>).)*?(?:<tr>(?:(?!</figure>|<tr>).)*){12})', '<figure class="table long">', b, flags=re.S)
    return f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>{TITLE}</title><style>{CSS}</style></head><body>\n{b}\n</body></html>\n'


def main():
    md, read = pc.PAPER.read_text(), lambda path: (ROOT / path).read_text()
    problems = pc.check(md, pc.REGISTER.read_text())[0] + pc.held(md, read)[0] + pc.citations(md)
    if problems:
        raise Refused(f"no copy: tools/paper_check.py has {len(problems)} problem(s) with the draft; the first is: {problems[0]}")
    if subprocess.run(["git", "check-ignore", "-q", str(OUT)], cwd=ROOT).returncode:
        raise Refused(f"no copy: git does not ignore {OUT.relative_to(ROOT)}, so a commit could publish it")
    from build_poster import chrome, pdf_whole
    OUT.mkdir(parents=True, exist_ok=True)
    src, pdf = OUT / "paper.html", OUT / "paper.pdf"
    src.write_text(page(md, figures(read)))
    chrome(["--no-pdf-header-footer", f"--print-to-pdf={pdf}", src.as_uri()], pdf)
    data = pdf.read_bytes()
    if not pdf_whole(data):
        raise Refused("no copy: Chrome's PDF is cut short")
    print(f"RESULT: {pdf.relative_to(ROOT)}, {len(re.findall(rb'/Type ?/Page[^s]', data))} pages; the draft passes tools/paper_check.py")


if __name__ == "__main__":
    main()
