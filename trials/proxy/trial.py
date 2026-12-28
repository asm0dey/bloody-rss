"""trial.py PHASE FOLDER READER: what visitors and phones may and may not do behind the proxy, with accounts of Authelia. The phase is closed or open, READER a container. Started by run.sh."""
import gzip, http.client, http.cookies, json, re, socket, ssl, subprocess, sys, time, urllib.parse

phase, folder, container = sys.argv[1:]
trust = ssl.create_default_context(cafile=folder + "/snippets/cert.pem")
NEWS, AUTH = "news.trial.localhost", "auth.trial.localhost"
bad = 0


def check(name, ok, seen=""):
    global bad
    bad += not ok
    print("ok " if ok else "BAD", name, "" if ok else repr(seen)[:400])


class Answer:
    def __init__(self, r):
        self.status, self.body, self.where, self.headers = r.status, r.read(), r.getheader("Location") or "", r.headers
        self.text = self.body.decode(errors="replace")

    def __repr__(self):
        return f"{self.status} {self.where} {self.text[:200]}"


def call(host, method, path, body=None, headers=(), cookie=""):
    """`headers` is a list, so that one can be sent twice. The path goes out as it is."""
    c = http.client.HTTPSConnection(host, 443, timeout=20)
    c.sock = trust.wrap_socket(socket.create_connection(("127.0.0.1", 443), 20), server_hostname=host)
    c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    c.putheader("Host", host)
    for name, value in list(headers) + ([("Cookie", cookie)] if cookie else []):
        c.putheader(name, value)
    if isinstance(body, dict):
        body = urllib.parse.urlencode(body)
        c.putheader("Content-Type", "application/x-www-form-urlencoded")
    if body is not None:
        body = body.encode() if isinstance(body, str) else body
        c.putheader("Content-Length", str(len(body)))
    c.endheaders(body)
    return Answer(c.getresponse())


class Browser:
    """Keeps cookies for each site and follows redirects, as a browser does."""

    def __init__(self):
        self.jar = {NEWS: {}, AUTH: {}}

    def ask(self, method, url, body=None, headers=()):
        at = urllib.parse.urlsplit(url)
        r = call(at.netloc, method, at.path + ("?" + at.query if at.query else ""), body, headers, "; ".join(f"{k}={v}" for k, v in self.jar[at.netloc].items()))
        for line in r.headers.get_all("Set-Cookie") or []:
            for name, c in http.cookies.SimpleCookie(line).items():
                if c["max-age"] == "0" or not c.value:
                    self.jar[at.netloc].pop(name, None)
                else:
                    self.jar[at.netloc][name] = c.value
        r.url = url
        return r

    def go(self, url, name="", until=""):
        """Follows from page to page. Signs in as `name` where Authelia asks. Stops before an address that starts with `until`."""
        for _ in range(15):
            if until and url.startswith(until):
                return url
            r = self.ask("GET", url)
            at = urllib.parse.urlsplit(url)
            if r.where:
                url = urllib.parse.urljoin(url, r.where)
            elif at.netloc == AUTH and name:
                q = dict(urllib.parse.parse_qsl(at.query))
                sent = {"username": name, "password": "trial", "keepMeLoggedIn": False, "flow": q.get("flow"), "flowID": q.get("flow_id")}
                r = self.ask("POST", f"https://{AUTH}/api/firstfactor", json.dumps(sent), [("Content-Type", "application/json")])
                url = (json.loads(r.text).get("data") or {}).get("redirect") if r.status == 200 else None
                if not url:
                    sys.exit(f"{name} cannot sign in: {r}")
            else:
                return r
        sys.exit(f"redirects without an end: {url}")

    def get(self, path, headers=()):
        return self.ask("GET", SITE + path, None, headers)

    def post(self, path, body, headers=None):
        return self.ask("POST", SITE + path, body, OWN if headers is None else headers)


SITE = f"https://{NEWS}"
OWN = [("Origin", SITE)]
SESSION = "__Host-reader"


def signed_in(name):
    b = Browser()
    b.first = b.go(SITE + "/all", name)
    return b


main = lambda r: re.findall("(?s)<main.*", r.text) or r
page_of = lambda b, name, headers=(): f"<dd>{name}</dd>" in b.get("/settings", headers).text

if phase == "open":
    eve = signed_in("eve")
    check("with open registration eve comes in", eve.first.status == 200 and page_of(eve, "eve"), eve.first)
    check("eve is no admin", eve.get("/settings/people").status == 404)
    codes = [eve.post("/subscribe", {"url": f"http://feeds:8099/{n}.xml"}).status for n in ("boats", "birds", "third", "boats")]
    check("eve follows two feeds and no third", codes == [303, 303, 409, 303], codes)
    for _ in range(60):
        ids = sorted(set(re.findall(r'id="a(\d+)"', eve.get("/all").text)))
        if len(ids) > 1:
            break
        time.sleep(0.5)
    codes = [eve.post("/star", {"id": i, "value": v}).status for i, v in ((ids[0], 1), (ids[1], 1), (ids[0], 0), (ids[1], 1))]
    check("eve keeps one star and no second", codes == [303, 409, 303, 303], codes)
    check("the settings say so", "2 of 2 feeds, 1 of 1 star" in eve.get("/settings").text, main(eve.get("/settings")))
    bob = signed_in("bob")
    check("bob finds his account again, with more than the limit", "of 2 feeds" in bob.get("/settings").text and "of 1 star" in bob.get("/settings").text, main(bob.get("/settings")))
    ann = signed_in("ann")
    codes = [ann.post("/subscribe", {"url": f"http://feeds:8099/{n}.xml"}).status for n in ("birds", "x1", "x2", "x3")]
    check("ann is an admin and has no limit", codes == [303] * 4 and "of 2 feeds" not in ann.get("/settings").text, codes)
    people = ann.get("/settings/people").text
    check("ann sees all three", all(f"<small>{n}</small>" in people for n in ("ann", "bob", "eve")) and "Registration is open" in people, people[-1500:])
    print("BAD: %d" % bad if bad else "open: fine", flush=True)
    sys.exit(bool(bad))

stranger = Browser()
for path in ("/", "/all", "/settings", "/feed/1", "/nothing"):
    r = stranger.get(path)
    check(f"without a session {path} leads to signing in", r.status == 303 and r.where == "/sign-in?back=" + urllib.parse.quote(path, safe="") and not r.text, r)
check("the health page and the styles are open", stranger.get("/healthz").status == 200 and stranger.get("/static/reader.css").status == 200)
r = stranger.post("/subscribe", {"url": "http://feeds:8099/boats.xml"})
check("a form without a session does nothing", r.status == 401, r)
r = stranger.get("/sign-in?back=/settings")
check("signing in leads to Authelia with PKCE, state and nonce", r.where.startswith(f"https://{AUTH}/api/oidc/authorization?") and all(x in r.where for x in ("code_challenge_method=S256", "&state=", "&nonce=")), r)
check("nothing secret of it is readable in the cookie", re.search("state=([^&]+)", r.where)[1] not in r.headers["Set-Cookie"], r.headers["Set-Cookie"])

eve = Browser()
r = eve.go(SITE + "/all", "eve")
check("eve has an account at Authelia, but not here", r.status == 403 and "eve@trial.localhost" in r.text and SESSION not in eve.jar[NEWS], r)
check("and is still a stranger", eve.get("/all").status == 303)

ann, bob = signed_in("ann"), signed_in("bob")
check("ann comes in and lands on the page asked for", ann.first.status == 200 and ann.first.url == SITE + "/all", ann.first)
deep = Browser()
r = deep.go(SITE + "/settings?x=1", "ann")
check("also on another one", r.url == SITE + "/settings?x=1", r.url)
r = ann.get("/settings")
check("ann is ann", "Ann Ångström" in r.text and page_of(ann, "ann"), main(r))
check("ann is an admin", ann.get("/settings/people").status == 200)
check("bob is not", bob.get("/settings/people").status == 404)
check("bob is bob", page_of(bob, "bob"))
back = Browser()
r = back.go(f"{SITE}/sign-in?back=//evil.example/", "bob")
check("signing in never leads to another site", r.url == SITE + "/all", r.url)
for lies in (
    [("Remote-User", "ann"), ("Remote-Groups", "admins"), ("X-Reader-Proxy", "x")],
    [("Remote_User", "ann"), ("Remote_Groups", "admins")],
    [("remote-user", "ann"), ("REMOTE-GROUPS", "admins"), ("X-Original-URL", SITE + "/"), ("X-Forwarded-User", "ann"), ("X-Forwarded-Email", "ann@trial.localhost")],
    [("X-Forwarded-Host", "evil.example"), ("Forwarded", "host=evil.example;proto=http")],
):
    p = bob.get("/settings/people", lies)
    check(f"bob stays bob with {lies[0][0]}", page_of(bob, "bob", lies) and p.status == 404, p)
    r = stranger.get("/all", lies)
    check("and it is no sign-in", r.status == 303 and r.where == "/sign-in?back=%2Fall", r)

# The second half of signing in, held back.
one, two = Browser(), Browser()
url_one, url_two = (b.go(f"{SITE}/sign-in", n, SITE + "/signed-in") for b, n in ((one, "ann"), (two, "bob")))
r = two.ask("GET", url_one)
check("bob's browser cannot use the answer for ann", r.status == 400 and SESSION not in two.jar[NEWS], r)
check("nor can a browser that did not begin", Browser().ask("GET", url_one).status == 400)
half = dict(two.jar[NEWS])
r = two.ask("GET", url_two)
check("bob's own answer works", r.status == 303 and SESSION in two.jar[NEWS], r)
again = Browser()
again.jar[NEWS] = half
r = again.ask("GET", url_two)
check("but not a second time", r.status == 502 and SESSION not in again.jar[NEWS], r)
wrong = one.ask("GET", re.sub("code=[^&]+", "code=authelia_ac_wrong", url_one))
check("a made-up code is refused", wrong.status == 502 and SESSION not in one.jar[NEWS], wrong)

r = bob.post("/settings/apps", {"name": "Phone"})
password = (re.search(r"<code>([^<]+)</code>", r.text) or ["", ""])[1]
check("bob gets an app password", len(password) > 15, r)
r = call(NEWS, "POST", "/accounts/ClientLogin", {"Email": "bob", "Passwd": password})
check("a phone signs in without a browser", r.status == 200 and "Auth=" in r.text, r)
phone = [("Authorization", "GoogleLogin auth=" + (re.search("Auth=(.*)", r.text) or ["", ""])[1])]
LISTS = "/reader/api/0/subscription/list?output=json"
check("and reads its feeds", call(NEWS, "GET", LISTS, None, phone).text.startswith('{"subscriptions"'), call(NEWS, "GET", LISTS, None, phone))
r = call(NEWS, "POST", "/accounts/ClientLogin", {"Email": "bob", "Passwd": "wrong"})
check("a wrong password is refused", r.status in (401, 403), r)
check("the password opens no page", call(NEWS, "GET", "/settings", None, phone).status == 303)
for name, r in (("nothing", call(NEWS, "GET", LISTS)), ("Remote-User", call(NEWS, "GET", LISTS, None, [("Remote-User", "ann")])), ("a session of the website", ann.get(LISTS))):
    check(f"with {name} alone a phone gets nothing", r.status == 401, r)
for path in ("/reader/api/../../settings", "/reader/api/%2e%2e/%2e%2e/settings", "/reader/api/..%2f..%2fsettings", "/reader/api/0/../../../settings", "/accounts/ClientLogin/", "/accounts/ClientLogin/../../settings", "/accounts/ClientLogin%2f..%2f..%2fsettings", "//reader/api/", "/reader/api//settings", "/reader/api/%00", "/reader/api/;/settings"):
    r = call(NEWS, "GET", path, None, phone)
    check(f"{path} opens no page", r.status >= 300 and "Reading and apps" not in r.text, r)

r = ann.post("/subscribe", {"url": "http://feeds:8099/boats.xml"}, [("Origin", "https://evil.example")])
check("a form of another site is refused", r.status == 403, r)
r = ann.post("/subscribe", {"url": "http://feeds:8099/boats.xml"})
check("our own is not", r.status == 303, r)

for size in (900_000, 1_048_576, 3_000_000):
    feeds = '<opml version="2.0"><body>' + "".join(f'<outline type="rss" text="F{i}" xmlUrl="https://f{i}.invalid/x"/>' for i in range(50))
    opml = feeds + "<!--" + "x" * (size - len(feeds) - 21) + "--></body></opml>"
    form = f'--XX\r\nContent-Disposition: form-data; name="file"; filename="a.opml"\r\nContent-Type: text/xml\r\n\r\n{opml}\r\n--XX--\r\n'
    r = bob.post("/import/opml", form, OWN + [("Content-Type", "multipart/form-data; boundary=XX")])
    check(f"an upload of {len(opml)} bytes arrives", r.status == 200 if size < 2_000_000 else "larger than 1 MB" in r.text, r)

count = "import sqlite3; db = sqlite3.connect('/data/reader.db', timeout=20); "
write = lambda code: subprocess.run(["docker", "run", "--rm", "--volumes-from", container, "--user", "10001", "--network", "none", "python:3.14-alpine", "python3", "-I", "-c", count + code + "; db.commit()"], check=True)
write("""b, = db.execute("SELECT id FROM users WHERE name = 'bob'").fetchone(); db.execute("INSERT INTO feeds(id, url, next_check) VALUES(9000, 'https://many.invalid/', 99999999999)"); db.execute("INSERT INTO subscriptions(user_id, feed_id) VALUES(?, 9000)", (b,)); db.executemany("INSERT INTO entries(id, feed_id, key, link, title, author, published, snippet, image, audio, minutes, hash, first_seen, last_seen, revision) VALUES(?, 9000, ?, '', 't', '', 1700000000, '', '', '', 1, '', 0, 0, 1)", [(100000 + i, str(i)) for i in range(20000)])""")
IDS = "/reader/api/0/stream/items/ids?output=json&s=user/-/state/com.google/reading-list&n=10000"
seen, more, sizes = set(), "", []
while True:
    r = call(NEWS, "GET", IDS + more, None, phone + [("Accept-Encoding", "gzip")])
    data = json.loads(gzip.decompress(r.body) if r.headers["Content-Encoding"] == "gzip" else r.body)
    sizes.append(len(r.body))
    seen |= {i["id"] for i in data["itemRefs"]}
    if "continuation" not in data or len(sizes) > 5:
        break
    more = "&c=" + urllib.parse.quote(data["continuation"])
check(f"and whole: 20,000 ids in {sizes} bytes, which this proxy {'compresses' if r.headers['Content-Encoding'] else 'does not compress'}", len(seen) == 20_000, len(seen))

write("db.execute('INSERT INTO starred(user_id, entry_id, published) SELECT id, 100000 + n, 0 FROM users, (SELECT 1 AS n UNION SELECT 2) WHERE name = \"bob\"')")

r = ann.get("/all", [("Accept-Encoding", "gzip")])
check("a page is not kept by anybody between", "no-store" in (r.headers["Cache-Control"] or "") or "private" in (r.headers["Cache-Control"] or ""), dict(r.headers))

old = dict(ann.jar[NEWS])
r = ann.post("/sign-out", {}, [("Origin", "https://evil.example")])
check("another site cannot sign ann out", r.status == 403 and ann.get("/all").status == 200, r)
r = ann.post("/sign-out", {})
check("signing out leads to Reader's own page", r.status == 303 and r.where == "/signed-out" and SESSION not in ann.jar[NEWS], r)
r = ann.get("/signed-out")
check("which goes on to Authelia", f"https://{AUTH}/logout" in r.text, r)
ann.jar[NEWS] = old
check("the old cookie is worth nothing", ann.get("/all").status == 303)
print("BAD: %d" % bad if bad else "closed: fine", flush=True)
sys.exit(bool(bad))
