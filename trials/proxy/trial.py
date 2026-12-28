"""trial.py FOLDER SECRET READER PROXY: what visitors and phones may and may not do behind the proxy and Authelia. The last two are containers. Started by run.sh."""
import gzip, http.client, json, re, socket, ssl, subprocess, sys, time, urllib.parse

folder, secret, container, proxy = sys.argv[1:]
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
    c = http.client.HTTPSConnection(host, 8443, timeout=20)
    c.sock = trust.wrap_socket(socket.create_connection(("127.0.0.1", 8443), 20), server_hostname=host)
    c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    c.putheader("Host", f"{host}:8443")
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


def sign_in(name):
    body = json.dumps({"username": name, "password": "trial", "keepMeLoggedIn": False})
    r = call(AUTH, "POST", "/api/firstfactor", body, [("Content-Type", "application/json")])
    if r.status != 200:
        sys.exit(f"{name} cannot sign in: {r}")
    return r.headers["Set-Cookie"].split(";")[0]


OWN = [("Origin", f"https://{NEWS}:8443")]
ours = lambda r: "Reader" in r.text or r.status == 200  # a page or a file of Reader

for path in ("/", "/all", "/healthz", "/static/reader.css", "/settings", "/nothing"):
    r = call(NEWS, "GET", path)
    check(f"without a sign-in {path} leads to Authelia", r.status == 302 and r.where.startswith(f"https://{AUTH}:8443/?rd=") and not ours(r), r)
six = subprocess.run(["docker", "exec", proxy, "/usr/bin/curl", "-sk", "--resolve", f"{NEWS}:443:[::1]", "-w", "%{http_code} %{redirect_url}", "-o", "/dev/null", f"https://{NEWS}/"], capture_output=True, text=True).stdout
check("a visitor with IPv6 gets this site, not another one", six.startswith(f"302 https://{AUTH}:8443/?rd="), six)
r = call(NEWS, "POST", "/subscribe", {"url": "http://feeds:8099/boats.xml"}, OWN)
check("a form without a sign-in does nothing", r.status in (302, 303) and AUTH in r.where, r)

ann, bob = sign_in("ann"), sign_in("bob")
r = call(NEWS, "GET", "/all", None, [], sign_in("eve"))
check("eve has an account, but is not in the group", r.status == 403 and "Reader" not in r.text, r)
get = lambda path, cookie, headers=(): call(NEWS, "GET", path, None, headers, cookie)
r = get("/settings", ann)
check("ann is ann", "Ann Ångström" in r.text and ">ann<" in r.text, re.findall("(?s)<main.*", r.text) or r)
check("ann is an admin", get("/settings/people", ann).status == 200, get("/settings/people", ann))
check("bob is not", get("/settings/people", bob).status == 404, get("/settings/people", bob))
check("bob is bob", ">bob<" in get("/settings", bob).text)
for lies in (
    [("Remote-User", "ann"), ("Remote-Groups", "admins"), ("X-Reader-Proxy", "wrong")],
    [("Remote_User", "ann"), ("Remote_Groups", "admins"), ("X_Reader_Proxy", secret)],
    [("Remote-User", "ann"), ("Remote-User", "ann"), ("Remote-Groups", "people,admins"), ("X-Reader-Proxy", secret)],
    [("remote-user", "ann"), ("REMOTE-GROUPS", "admins"), ("X-Original-URL", f"https://{NEWS}:8443/"), ("X-Forwarded-User", "ann")],
):
    s, p = get("/settings", bob, lies), get("/settings/people", bob, lies)
    check(f"bob stays bob with {lies[0][0]}", ">bob<" in s.text and "Ann" not in s.text and p.status == 404, (s, p))
    r = call(NEWS, "GET", "/all", None, lies)
    check("and it is no sign-in", r.status == 302 and AUTH in r.where, r)

r = call(NEWS, "POST", "/settings/apps", {"name": "Phone"}, OWN, bob)
password = (re.search(r"<code>([^<]+)</code>", r.text) or ["", ""])[1]
check("bob gets an app password", len(password) > 15, r)
login = {"Email": "bob", "Passwd": password}
r = call(NEWS, "POST", "/accounts/ClientLogin", login)
check("a phone signs in without Authelia", r.status == 200 and "Auth=" in r.text, r)
phone = [("Authorization", "GoogleLogin auth=" + (re.search("Auth=(.*)", r.text) or ["", ""])[1])]
LISTS = "/reader/api/0/subscription/list?output=json"
check("and reads its feeds", call(NEWS, "GET", LISTS, None, phone).text.startswith('{"subscriptions"'), call(NEWS, "GET", LISTS, None, phone))
r = call(NEWS, "POST", "/accounts/ClientLogin", {"Email": "bob", "Passwd": "wrong"})
check("a wrong password is refused", r.status in (401, 403), r)
for name, headers, cookie in (("nothing", [], ""), ("Remote-User", [("Remote-User", "ann"), ("X-Reader-Proxy", secret)], ""), ("a session of the website", [], ann)):
    r = call(NEWS, "GET", LISTS, None, headers, cookie)
    check(f"with {name} alone a phone gets nothing", r.status in (401, 403), r)

page = get("/settings", ann).text
for path in ("/reader/api/../../settings", "/reader/api/%2e%2e/%2e%2e/settings", "/reader/api/..%2f..%2fsettings", "/reader/api/0/../../../settings", "/accounts/ClientLogin/", "/accounts/ClientLogin/../../settings", "/accounts/ClientLogin%2f..%2f..%2fsettings", "//reader/api/", "/reader/api//settings", "/reader/api/%00", "/reader/api/;/settings"):
    r = call(NEWS, "GET", path, None, phone)
    check(f"{path} opens no page", r.status >= 300 and "Reading and apps" not in r.text, r)

r = call(NEWS, "POST", "/subscribe", {"url": "http://feeds:8099/boats.xml"}, [("Origin", "https://evil.example")], ann)
check("a form of another site is refused", r.status == 403, r)
r = call(NEWS, "POST", "/subscribe", {"url": "http://feeds:8099/boats.xml"}, OWN, ann)
check("our own is not", r.status in (200, 303), r)

for size in (900_000, 1_048_576, 3_000_000):
    feeds = '<opml version="2.0"><body>' + "".join(f'<outline type="rss" text="F{i}" xmlUrl="https://f{i}.invalid/x"/>' for i in range(50))
    opml = feeds + "<!--" + "x" * (size - len(feeds) - 21) + "--></body></opml>"
    form = f'--XX\r\nContent-Disposition: form-data; name="file"; filename="a.opml"\r\nContent-Type: text/xml\r\n\r\n{opml}\r\n--XX--\r\n'
    r = call(NEWS, "POST", "/import/opml", form, OWN + [("Content-Type", "multipart/form-data; boundary=XX")], bob)
    check(f"an upload of {len(opml)} bytes arrives", r.status in (200, 303) if size < 2_000_000 else "larger than 1 MB" in r.text, r)
    time.sleep(1)

count = "import sqlite3; db = sqlite3.connect('/data/reader.db', timeout=20); "
write = lambda code: subprocess.run(["docker", "run", "--rm", "--volumes-from", container, "--user", "10001", "--network", "none", "python:3.14-alpine", "python3", "-I", "-c", count + code + "; db.commit()"], check=True)
write("""b, = db.execute("SELECT id FROM users WHERE name = 'bob'").fetchone(); db.execute("INSERT INTO feeds(id, url, next_check) VALUES(9000, 'https://many.invalid/', 99999999999)"); db.execute("INSERT INTO subscriptions(user_id, feed_id) VALUES(?, 9000)", (b,)); db.executemany("INSERT INTO entries(id, feed_id, key, link, title, author, published, snippet, image, audio, minutes, hash, first_seen, last_seen, revision) VALUES(?, 9000, ?, '', 't', '', 1700000000, '', '', '', 1, '', 0, 0, 1)", [(100000 + i, str(i)) for i in range(20000)])""")
IDS = "/reader/api/0/stream/items/ids?output=json&s=user/-/state/com.google/reading-list&n=10000"
seen, more, sizes = set(), "", []
while True:
    r = call(NEWS, "GET", IDS + more, None, phone + [("Accept-Encoding", "gzip")])
    check("a long answer comes compressed", r.headers["Content-Encoding"] == "gzip", dict(r.headers))
    data = json.loads(gzip.decompress(r.body) if r.headers["Content-Encoding"] == "gzip" else r.body)
    sizes.append(len(r.body))
    seen |= {i["id"] for i in data["itemRefs"]}
    if "continuation" not in data or len(sizes) > 5:
        break
    more = "&c=" + urllib.parse.quote(data["continuation"])
check(f"and whole: 20,000 ids in {sizes} bytes", len(seen) == 20_000, len(seen))

r = call(NEWS, "GET", "/all", None, [("Accept-Encoding", "gzip")], ann)
check("a page is not kept by anybody between", "no-store" in (r.headers["Cache-Control"] or "") or "private" in (r.headers["Cache-Control"] or ""), dict(r.headers))
check("the link for signing out leads to Authelia", f'href="https://{AUTH}:8443/logout"' in page, re.findall("(?i)[^<]*sign out", page))
r = call(AUTH, "POST", "/api/logout", "{}", [("Content-Type", "application/json")], ann)
r = get("/all", ann)
check("after signing out ann is a stranger", r.status == 302 and AUTH in r.where, r)
print("BAD: %d" % bad if bad else "good")
sys.exit(bool(bad))
