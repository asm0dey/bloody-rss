"""Compares extracted articles with the answer key. Usage: score_pages.py NAME..."""
import html.parser, json, pathlib, subprocess, sys

P = pathlib.Path("trials/private")

class T(html.parser.HTMLParser):
    def __init__(self): super().__init__(); self.s = []
    def handle_data(self, d): self.s.append(d)

def squash(s): return "".join(s.split())

key = {}
for f in P.glob("expected*.json"): key |= json.loads(f.read_text())
names = sys.argv[1:]
(P / "out").mkdir(exist_ok=True)
for f in (P / "out").glob("*.html"): f.unlink()
r = subprocess.run(["build/extract_pages", *names], capture_output=True, text=True, timeout=300)
status = dict(l.split("\t", 1) for l in r.stderr.splitlines() if "\t" in l)
good = 0
for n in names:
    f, t = P / "out" / f"{n}.html", T()
    if f.exists(): t.feed(f.read_text())
    text, k = squash("".join(t.s)), key[n]
    start, end = squash(k["start"]) in text, squash(k["end"]) in text
    bad = [u for u in k["unwanted"] if squash(u) in text]
    ok = start and end and not bad
    good += ok
    print(f"{'GOOD' if ok else 'bad '} {n:15} start={start:d} end={end:d} {len(text):6} chars [{status.get(n, 'missing')}] {bad or ''}")
print(f"{good} of {len(names)} good")
