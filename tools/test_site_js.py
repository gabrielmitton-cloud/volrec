"""Runs the site's shared code (tools/volrec.js) in Node against a made-up server, and checks what a page would be told.

Written 23 Dec 2026, when every page was found to download the whole strike-surface file (34 MB) before drawing anything, and to
say "surface.csv does not exist" when a download failed. No network, no recorded file, no browser: the server, the files and the
clock are below. Needs Node, which GitHub's runners carry and this Mac has under ~/.nvm. Run: python tools/test_site_js.py
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node") or next((str(p) for p in sorted(Path.home().glob(".nvm/versions/node/*/bin/node"), reverse=True)), None)
JS = r"""
const fs = require("fs"); globalThis.window = globalThis; globalThis.document = {};
(0, eval)(fs.readFileSync(process.argv[1], "utf8"));
const V = globalThis.V, SYMS = V.SURFACE, HEAD = "date,symbol,option_symbol,iv,spot";
const day = (d, syms, n) => syms.flatMap(s => Array.from({ length: n }, (_, i) => `${d},${s},${s}${i},0.${10 + i % 80},100`));
const DAYS = ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"];
const FILE = [HEAD, ...DAYS.flatMap(d => day(d, SYMS, 40))].join("\r\n") + "\r\n", NOW = new Date("2026-12-23T21:00:00Z");
// A server: mode "range" answers part of a file, "whole" ignores the request, "gzip" garbles a part (a compressed slice), a number refuses.
let asked = [], sent = 0;
const serve = (file, mode) => { asked = []; sent = 0; globalThis.fetch = async (url, opt) => {
  const range = ((opt || {}).headers || {}).Range; asked.push({ url, range: range || null, cache: (opt || {}).cache || null });
  if (mode === "down") throw new TypeError("Failed to fetch");
  if (typeof mode === "number") return { ok: false, status: mode, text: async () => "" };
  let body = file, status = 200;
  if (range && mode !== "whole") {
    const m = /^bytes=(\d*)-(\d*)$/.exec(range);
    body = m[1] === "" ? file.slice(-Number(m[2])) : file.slice(Number(m[1]), Number(m[2]) + 1); status = 206;
    if (mode === "gzip") body = "\u001f\ufffd\u0008" + body.replace(/[0-9]/g, "\ufffd");
  }
  sent += body.length; return { ok: true, status, text: async () => body };
}; };
const atm = [{ date: "2026-12-23", symbol: "SPY", iv: "0.15", quote_time: "2026-12-23T19:30:00Z" }];
const brief = r => ({ days: r.rows && V.days(r.rows), n: r.rows && r.rows.length, first: r.rows && r.rows[0], missing: !!r.missing, error: r.error || null, sent, asked });
const health = s => V.health(atm, s, NOW).surface;
(async () => { const out = {}, load = V.loadTail || V.load;
  for (const [name, file, mode, bytes] of [["part", FILE, "range", 12000], ["short", FILE, "range", 700], ["whole", FILE, "whole", 12000], ["small", FILE, "range", 1e6],
      ["gzip", FILE, "gzip", 12000], ["gone", FILE, 404, 12000], ["busy", FILE, 503, 12000], ["down", FILE, "down", 12000]]) {
    V.TAIL_BYTES = bytes; serve(file, mode); const got = await load("data/surface.csv", ""); out[name] = brief(got); out[name].health = health(got); }
  serve(FILE, "range"); await V.load("data/iv_history.csv", ""); out.atm = asked;
  const rows = d => V.parseCSV(d); const of = r => ({ rows: r, missing: false, error: null });
  out.stale = health(of(rows([HEAD, ...day("2026-12-16", SYMS, 3)].join("\n"))));
  out.partial = health(of(rows([HEAD, ...day("2026-12-23", SYMS.slice(1), 3)].join("\n"))));
  const cal = JSON.parse(process.argv[2]), mean = a => a.reduce((x, y) => x + y, 0) / a.length;
  out.model = [0.1, 0.2, 0.3].map(b => mean(cal.map(l => Math.abs(V.truncVol(l / 100, b, V.T30, 1600) * 100 - l))));
  out.size = FILE.length; out.syms = SYMS.length; console.log(JSON.stringify(out)); })();
"""
fails = 0


def check(what, good):
    global fails
    fails += not good
    print(f"  {'PASS' if good else 'FAIL'}  {what}")


if not NODE:
    sys.exit("test_site_js: Node was not found, so the site's code was NOT tested")
# The band figure's two lines (23 Dec 2026): five-fund averages on the page, the funds' own levels only in H3's registered table.
h3 = (ROOT / "hypotheses/2026-09-12-h3-free-data-model-free.md").read_text(encoding="utf-8")
cal = h3[h3.index("## Calibration, 2026-09-11"):]
cal = cal[:cal.index("\n## ", 5)]
levels = [float(b) for _, b in re.findall(r"(\d+\.\d\d)\s+against\s+(\d+\.\d\d)", cal)]
means = re.findall(r"^\| \**\+/-\d+% x (\d+)\** \| \**(\d+\.\d\d)\** \|", cal, re.M)
p = subprocess.run([NODE, "-e", JS, str(ROOT / "tools/volrec.js"), json.dumps(levels)], capture_output=True, text=True, timeout=60)
if p.returncode or not p.stdout.strip():
    sys.exit("test_site_js: the site's code did not run\n" + p.stderr[-1500:])
g = json.loads(p.stdout)
new = {"days": ["2026-12-23"], "n": g["syms"] * 40}


def newest(r):
    """The newest day is there, whole, with its columns by name (an earlier whole day beside it is fine)."""
    return bool(r["days"]) and r["days"][-1] == "2026-12-23" and r["n"] == len(r["days"]) * new["n"] and r["first"]["option_symbol"].startswith(r["first"]["symbol"])


part = g["part"]
check("a page asks for the end of the strike-surface file, never the whole of it",
      all(a["range"] for a in part["asked"]) and part["sent"] < g["size"] / 2)
check("it gets the newest day whole, by column name, and no day cut short", newest(part) and part["days"] == ["2026-12-23"])
check("when nothing shows that the newest day is whole, it asks for more", newest(g["short"]) and len(g["short"]["asked"]) > 2)
check("a file smaller than the tail is read once, header and all", newest(g["small"]) and g["small"]["days"][0] == "2026-12-17")
check("a server that sends the whole file anyway reads the same", newest(g["whole"]))
check("a browser that cannot read a part of a compressed file falls back to the whole file", newest(g["gzip"]))
check("the newest day reads as fresh, with every underlying counted",
      part["health"]["state"] == "ok" and "2026-12-23" in part["health"]["msg"] and "8 of 8" in part["health"]["msg"])
check("a file that is not there is a failure, and is called missing", g["gone"]["health"]["state"] == "fail" and g["gone"]["health"]["label"] == "missing")
for name, how in (("busy", "the server refuses"), ("down", "the connection fails")):
    check(f"when {how}, the page says the file could not be read: not that it does not exist, nor that the recorder stopped",
          g[name]["health"]["label"] == "unread" and not re.search(r"does not exist|stopped|scheduled run", g[name]["health"]["msg"]))
check("a surface older than the limit is stale, and one with an underlying absent is partial",
      g["stale"]["label"] == "stale" and g["partial"]["label"] == "partial" and "SPY" in g["partial"]["msg"])
check("the at-the-money file is asked for by its own name and may be kept, so a second page does not download it again",
      all("?" not in a["url"] and a["cache"] == "no-cache" for a in g["atm"]) and g["atm"])
drawn = re.findall(r"\{ b: 0\.\d0, strikes: (\d+), mean: (\d+\.\d\d), model: (\d+\.\d\d) \}", (ROOT / "index.html").read_text(encoding="utf-8"))
check("the band figure's measured line is H3's registered table, band by band", len(means) == 3 and [d[:2] for d in drawn] == means)
check("... and its model line is the site's own formula at the five funds' index levels, averaged",
      len(levels) == 5 and [d[2] for d in drawn] == [f"{x:.2f}" for x in g["model"]])
for page, rel in (("index.html", ""), ("tools/monitor.html", "../"), ("tools/lab.html", "../"), ("lab/report.py", "../")):
    t = (ROOT / page).read_text(encoding="utf-8")
    check(f"{page} reads the strike surface by its tail", f'V.loadTail("data/surface.csv", "{rel}")' in t and 'V.load("data/surface.csv"' not in t)
print(f"RESULT: {fails} failure(s)")
sys.exit(1 if fails else 0)
