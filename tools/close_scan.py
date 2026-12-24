"""Does any file of this repository print one of Cboe's daily closes beside its date?

24 Dec 2026: 23 lines of the tests' made-up inputs, and two drafts, still held real closes, each beside its date. Cboe's
approval (4 Nov 2026) covers aggregate statistics only. pressure_test.py read the public pages by their wording; nobody
had compared values, in every file.

The closes are never in the repository. They come from the cache analyze.py keeps (data/market_vol.json, git-ignored):
this checkout's, or in a worktree the main one's. hypotheses/ is left out: registered text is never edited, and the
verdict writer lists no day's value. This prints file names, line numbers and index names, never a value.

    python3 tools/close_scan.py          # exit 0: none. 1: lines to fix. 2: no closes here to compare with
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
FROM = "2026-09-01"                                          # the recording's first month
LEFT_OUT = ("data/", "hypotheses/")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?"
          r"|nov(?:ember)?|dec(?:ember)?)\b\.?")
ISO = re.compile(r"\b20\d\d-\d\d-\d\d\b")
DAY_MONTH = re.compile(r"\b(\d{1,2}) " + _MONTH + r"(?:,? (20\d\d)\b)?", re.I)
MONTH_DAY = re.compile(r"\b" + _MONTH + r" (\d{1,2})\b(?:,? (20\d\d)\b)?", re.I)
NUMBER = re.compile(r"(?<![\d.])\d{1,3}\.\d+(?!\d)")


def dates_on(line, days):
    """The dates of `days` this line names, however it writes them; a date without its year is that day of every year."""
    out = set(ISO.findall(line))
    named = ([(m[2], m[1], m[3]) for m in DAY_MONTH.finditer(line)]
             + [(m[1], m[2], m[3]) for m in MONTH_DAY.finditer(line)])
    for month, day, year in named:
        tail = f"-{MONTHS.index(month[:3].lower()) + 1:02d}-{int(day):02d}"
        out |= {year + tail} if year else {d for d in days if d.endswith(tail)}
    return out & days


def beside_dates(text, closes):
    """[(line number, index)] where a close stands beside its date: exactly, on the date's line or the next to it either
    way; or rounded to one decimal on the date's own line (further off, chance matches outnumber real ones)."""
    days = {d for by_day in closes.values() for d in by_day if d >= FROM}
    lines = text.split("\n")
    named, out = [dates_on(line, days) for line in lines], []
    for i, line in enumerate(lines):
        numbers = NUMBER.findall(re.sub(r"^#+ [\d.]+ ", "", line))        # not a heading's own number (### 17.8 ...)
        near = set().union(*named[max(0, i - 1):i + 2]) if numbers else ()
        if not near:
            continue
        exact = {float(n) for n in numbers if len(n.split(".")[1]) > 1}
        rounded = {n for n in numbers if len(n.split(".")[1]) == 1}
        for index, by_day in closes.items():
            if (any(by_day.get(d) in exact for d in near)
                    or any(d in by_day and f"{by_day[d]:.1f}" in rounded for d in named[i])):
                out.append((i + 1, index))
    return out


def closes_for(root):
    """{index: {date: close}} from the local cache of `root`, or of the main checkout when `root` is a worktree; else {}."""
    git = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=root,
                         capture_output=True, text=True)
    for place in [Path(root)] + ([Path(git.stdout.strip()).parent] if git.returncode == 0 else []):
        cache = place / "data" / "market_vol.json"
        if cache.exists():
            return {k: v for k, v in json.loads(cache.read_text()).items() if not k.startswith("_")}
    return {}


def newest(closes):
    return max(d for by_day in closes.values() for d in by_day)


def scan(root, closes):
    """(files read, ["file:line index", ...]) over every tracked text file but those left out."""
    names = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True, check=True).stdout
    read, hits = 0, []
    for name in filter(None, names.split("\0")):
        if name.startswith(LEFT_OUT) or not (Path(root) / name).is_file():
            continue
        try:
            text = (Path(root) / name).read_text(encoding="utf-8")
        except UnicodeDecodeError:                           # a picture or a font
            continue
        read += 1
        hits += [f"{name}:{line} {index}" for line, index in beside_dates(text, closes)]
    return read, hits


def main():
    closes = closes_for(HERE)
    if not closes:
        print("No closes on this machine to compare with (data/market_vol.json).")
        return 2
    read, hits = scan(HERE, closes)
    print(f"{read} files read against closes to {newest(closes)}: {len(hits)} line(s) print a close beside its date")
    for hit in hits:
        print("  " + hit)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
