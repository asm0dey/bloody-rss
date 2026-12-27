"""Fills the Miniflux of run.sh, imports from it, and compares both sides. Prints what differs, or "same"."""
import base64, email.utils, functools, http.server, json, os, sqlite3, sys, threading, time, urllib.parse, urllib.request
from collections import Counter

FEEDS, M, R = "build/miniflux/feeds", "http://127.0.0.1:8097", "http://localhost:8094"
START = time.time() - 40 * 86400
NAMES = ["guid", "noguid", "doubles", "atom", "late", "password", "rules"]

def feed(name, more=0):
    items = []
    for i in range(1, 131 + more):
        guid = {"noguid": "", "doubles": f"<guid>{name}{i // 2}</guid>"}.get(name, f"<guid isPermaLink='false'>{name} {i}</guid>")
        date = email.utils.formatdate(START + i * 3600 if i <= 130 else time.time())
        items.append((i, guid, date))
    body = lambda i: f"&lt;p&gt;Text {i} of {name}, naïve &amp;amp; 😀.&lt;/p&gt;&lt;img src=\"http://127.0.0.1:8096/pic{i}.png\"&gt;"
    link = lambda i: f"http://127.0.0.1:8096/{name}/{i}"
    if name == "atom":
        text = "<feed xmlns='http://www.w3.org/2005/Atom'><title>atom</title><id>a</id>" + "".join(
            f"<entry><id>urn:{i}</id><title>{name} {i}</title><link href='{link(i)}'/><updated>{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(email.utils.mktime_tz(email.utils.parsedate_tz(d))))}</updated><content type='html'>{body(i)}</content></entry>" for i, _, d in reversed(items)) + "</feed>"
    else:
        text = f"<rss version='2.0'><channel><title>{name}</title>" + "".join(
            f"<item>{g}<title>{name} {i}</title><link>{link(i)}</link><pubDate>{d}</pubDate><description>{body(i)}</description></item>" for i, g, d in reversed(items)) + "</channel></rss>"
    open(f"{FEEDS}/{name}.xml", "w").write("<?xml version='1.0' encoding='UTF-8'?>" + text)

def api(method, path, body=None):
    r = urllib.request.Request(M + "/v1/" + path, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Basic " + base64.b64encode(b"admin:trial-only").decode(), "Content-Type": "application/json"})
    data = urllib.request.urlopen(r, timeout=60).read()
    return json.loads(data) if data else None

def post(path, **fields):
    urllib.request.urlopen(urllib.request.Request(R + path, urllib.parse.urlencode(fields).encode(), {"Origin": R}), timeout=30).read()

def rows(query): 
    db = sqlite3.connect("file:build/miniflux/data/reader.db?mode=ro", uri=True, timeout=10)
    try: return db.execute(query).fetchall()
    finally: db.close()

def wait(query, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        found = rows(query)
        if found and found[0][0]: return found[0][0]
        time.sleep(0.2)
    sys.exit(f"nothing after {seconds} s: {query}\n{rows('SELECT state, why, done, total, problems FROM imports')}")

SECRET = "geheim-5e1f"
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/password.xml" and self.headers.get("Authorization") != "Basic " + base64.b64encode(f"u:{SECRET}".encode()).decode():
            self.send_response(401); self.send_header("WWW-Authenticate", "Basic realm=x"); self.send_header("Content-Length", "0"); return self.end_headers()
        super().do_GET()
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8096), functools.partial(Quiet, directory=FEEDS)).serve_forever, daemon=True).start()
for n in NAMES: feed(n)
folders = {n: api("POST", "categories", {"title": n})["id"] for n in ("Life & <b>", "Работа")}
ids = {}
for k, n in enumerate(NAMES):
    more = {"password": {"username": "u", "password": SECRET}, "rules": {"blocklist_rules": "nothing-like-this"}}.get(n, {})
    ids[n] = api("POST", "feeds", {"feed_url": f"http://127.0.0.1:8096/{n}.xml", "category_id": list(folders.values())[k % 2], **more})["feed_id"]
api("PUT", f"feeds/{ids['atom']}", {"title": "My own name", "crawler": True})

def there():
    found = []
    while True:
        page = api("GET", f"entries?limit=250&offset={len(found)}&order=id&direction=asc")["entries"]
        if not page: return found
        found += page

for k, e in enumerate(there()):
    if k % 3: api("PUT", "entries", {"entry_ids": [e["id"]], "status": "read"})
    if k % 25 == 0: api("PUT", f"entries/{e['id']}/star")
entries = there()
key = api("POST", "api-keys", {"description": "trial"})["token"]
followed = {f"http://127.0.0.1:8096/{n}.xml" for n in NAMES if n != "rules"}

def differences(new=()):
    """Titles within each feed, so both sides count alike whatever their keys are."""
    bad = []
    def same(what, a, b):
        a, b = Counter(a), Counter(b)
        if a != b: bad.append(f"{what}: only in Miniflux {list((a - b).items())[:4]}, only in Reader {list((b - a).items())[:4]}")
    mine = [e for e in entries if e["feed"]["feed_url"] in followed]
    name = lambda e: (e["feed"]["feed_url"], e["title"])
    same("feeds", [(e["feed_url"], e["title"], e["category"]["title"], int(e["crawler"])) for e in api("GET", "feeds") if e["feed_url"] in followed],
        rows("SELECT f.url, coalesce(nullif(s.title, ''), f.title), d.name, s.full_articles FROM subscriptions s JOIN feeds f ON f.id = s.feed_id JOIN folders d ON d.id = s.folder_id"))
    same("articles", [name(e) for e in mine] + list(new) + [name(e) for e in entries if e["starred"] and e not in mine], rows("SELECT f.url, e.title FROM entries e JOIN feeds f ON f.id = e.feed_id"))
    same("unread", [name(e) for e in mine if e["status"] == "unread"] + list(new), rows("SELECT f.url, e.title FROM unread u JOIN entries e ON e.id = u.entry_id JOIN feeds f ON f.id = e.feed_id"))
    same("starred", [name(e) for e in entries if e["starred"]], rows("SELECT f.url, e.title FROM starred u JOIN entries e ON e.id = u.entry_id JOIN feeds f ON f.id = e.feed_id"))
    same("dates", [(*name(e), int(__import__("datetime").datetime.fromisoformat(e["published_at"]).timestamp())) for e in mine], [r for r in rows("SELECT f.url, e.title, e.published FROM entries e JOIN feeds f ON f.id = e.feed_id") if r[0] in followed and r[:2] not in set(new)])
    texts = rows("SELECT e.title, b.html FROM entries e JOIN entry_body b ON b.entry_id = e.id")
    bad += [f"text of {t}: {h[:200]}" for t, h in texts if "8097" in h or f"https://127.0.0.1:8096/pic{t.split()[-1]}.png" not in h or "naïve" not in h or "😀" not in h][:3]
    return bad

def bring():
    n = rows("SELECT count(*) FROM imports")[0][0]
    post("/import/check", address=M, key=key)
    wait(f"SELECT count(*) > {n} AND max(id) = (SELECT id FROM imports WHERE state = 'review') FROM imports")
    post("/import/start", id=rows("SELECT max(id) FROM imports")[0][0])
    wait("SELECT state = 'done' FROM imports ORDER BY id DESC LIMIT 1")

failed = False
def report(what, bad):
    global failed
    failed |= bool(bad)
    print(what + ":", "; ".join(bad) or "same", flush=True)

begin = time.time()
# Two articles that Miniflux never saw.
feed("late", 2)
bring()
print(f"{len(entries)} articles from Miniflux in {time.time() - begin:.1f} s; {rows('SELECT feeds, folders, total, done, lost, skipped, problems FROM imports')}")
wait("SELECT count(*) = 6 FROM feeds WHERE checked_at > 0")
new = [("http://127.0.0.1:8096/late.xml", f"late {i}") for i in (131, 132)]
report("after the import and the first fetch", differences(new))
sent = json.dumps(entries)
bring()
report("after a second import", differences(new))
report("Miniflux is as before", [] if json.dumps(there()) == sent else ["something changed in Miniflux"])
files = ["build/miniflux/reader.log"] + [f"build/miniflux/data/{f}" for f in os.listdir("build/miniflux/data")]
report("the key and the password are in no file", [f for f in files if any(s.encode() in open(f, "rb").read() for s in (key, SECRET, base64.b64encode(f"u:{SECRET}".encode()).decode()))])
sys.exit(failed)
