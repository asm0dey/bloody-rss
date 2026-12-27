"""Makes an account and a key in the Karakeep of run.sh, and saves an article twice. Prints what is wrong, or "good"."""
import base64, glob, http.server, json, os, sqlite3, sys, threading, time, urllib.error, urllib.parse, urllib.request

K, R, PASSWORD = "http://127.0.0.1:8092", "http://localhost:8094", "geheim-5e1f"
LOGIN = base64.b64encode(f"sam:{PASSWORD}".encode()).decode()
LINK = "http://127.0.0.1:8096/a?b=1&c=\"ü\""

class Feed(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/feed.xml" and self.headers.get("Authorization") != "Basic " + LOGIN:
            self.send_response(401); self.send_header("WWW-Authenticate", "Basic realm=x"); self.send_header("Content-Length", "0"); return self.end_headers()
        time.sleep(0.5)  # Long enough to be seen in the list of processes.
        link = LINK.replace("&", "&amp;").replace('"', "&quot;")
        body = f"<?xml version='1.0' encoding='UTF-8'?><rss version='2.0'><channel><title>Club</title><item><title>One</title><link>{link}</link><description>Text</description></item></channel></rss>".encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8096), Feed).serve_forever, daemon=True).start()

def ask(url, body=None, **headers):
    data = json.dumps(body).encode() if body is not None else None
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(url, data, {"Content-Type": "application/json", "Origin": K, **headers}), timeout=30).read())
    except urllib.error.HTTPError as e: sys.exit(f"{url}: {e.code} {e.read()[:500]}")

def post(path, **fields):
    urllib.request.urlopen(urllib.request.Request(R + path, urllib.parse.urlencode(fields).encode(), {"Origin": R}), timeout=30).read()

def one(query):
    db = sqlite3.connect("file:build/karakeep/data/reader.db?mode=ro", uri=True, timeout=10)
    try: return (db.execute(query).fetchone() or [None])[0]
    finally: db.close()

def wait(query, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        found = one(query)
        if found: return found
        time.sleep(0.1)
    sys.exit(f"nothing after {seconds} s: {query}")

commands, stop = set(), False
def watch():
    while not stop:
        for p in glob.glob("/proc/[0-9]*/cmdline"):
            try: commands.add(open(p, "rb").read())
            except OSError: pass
        time.sleep(0.02)

account = {"email": "trial@example.com", "password": "trial-only-1"}
ask(K + "/api/auth/sign-up/email", {"name": "Trial", **account})
key = ask(K + "/api/trpc/apiKeys.exchange", {"json": {"keyName": "reader", **account}})["result"]["data"]["json"]["key"]
watcher = threading.Thread(target=watch); watcher.start()
bad = []

post("/add", address="http://127.0.0.1:8096/feed.xml", user="sam", password=PASSWORD)
lookup = wait("SELECT max(id) FROM lookups WHERE state = 'done' AND found <> '[]'")
post("/subscribe", url="http://127.0.0.1:8096/feed.xml", lookup=lookup)
entry = wait("SELECT max(id) FROM entries")
def connect(k):
    post("/settings/karakeep", address=K, key=k)
    wait("SELECT state = 'done' FROM karakeep")
    return one("SELECT why FROM karakeep")
if connect("ak2_wrong_wrong") != "Karakeep refused this API key.": bad.append("a wrong key: " + one("SELECT why FROM karakeep"))
if why := connect(key): bad.append("the right key: " + why)
for _ in range(2):
    post("/save", id=entry)
    wait("SELECT state = 'done' FROM saved")
    if why := one("SELECT why FROM saved"): bad.append("saving: " + why)
stop = True; watcher.join()
marks = [b["content"].get("url") for b in ask(K + "/api/v1/bookmarks", Authorization="Bearer " + key)["bookmarks"]]
if len(marks) != 1 or urllib.parse.unquote(marks[0]) != LINK: bad.append(f"bookmarks: {marks}")

if not any(b"curl" in c and b"8092" in c for c in commands) or not any(b"curl" in c and b"8096" in c for c in commands): bad.append("no curl was seen in the list of processes")
places = {"the list of processes": b"\n".join(commands), **{f: open(f, "rb").read() for f in ["build/karakeep/reader.log", *glob.glob("build/karakeep/data/*")]}}
for page in ("/settings", "/settings/feeds", "/feeds.opml", f"/all/article/{entry}"): places[page] = urllib.request.urlopen(R + page).read()
for name, text in places.items():
    bad += [f"{name} holds a secret" for s in (key, PASSWORD, LOGIN) if s.encode() in text]
print(f"{marks[0]}; {len(commands)} commands and {len(places) - 1} files and pages searched")
print("; ".join(bad) or "good")
sys.exit(bool(bad))
