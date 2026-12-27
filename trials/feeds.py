"""Serves the folder build/browser/feeds on port 8099. Everything that starts with /club needs the user name "sam" and the password "pw".
/keep is a stand-in for Karakeep that knows the key "keepkey". GET /keep/mode/MODE makes it well, ill (answers 500) or slow (does not
answer), and GET /keep/links lists what was sent to it."""
import base64, functools, http.server, json, os, time

LOGIN = "Basic " + base64.b64encode(b"sam:pw").decode()
keep = {"mode": "well", "links": []}


class Feeds(http.server.SimpleHTTPRequestHandler):
    def answer(self, status, body=b"", kind="application/json", **headers):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/club") and self.headers.get("Authorization") != LOGIN:
            return self.answer(401, WWW_Authenticate='Basic realm="Club"')
        if self.path.startswith("/keep/mode/"):
            keep["mode"] = self.path.rsplit("/", 1)[1]
            return self.answer(200)
        if self.path == "/keep/links":
            return self.answer(200, json.dumps(keep["links"]).encode())
        if self.path == "/keep/api/v1/users/me":
            return self.karakeep(200, b'{"id":"1"}')
        super().do_GET()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path != "/keep/api/v1/bookmarks":
            return self.answer(404)
        self.karakeep(201, b"{}", body)

    def karakeep(self, status, body, sent=None):
        if self.headers.get("Authorization") != "Bearer keepkey":
            return self.answer(401, b"Unauthorized", "text/plain")
        if keep["mode"] == "slow":
            return time.sleep(100)
        if keep["mode"] == "ill":
            return self.answer(500)
        if sent:
            if sent in keep["links"]:
                status = 200
            else:
                keep["links"].append(sent)
        self.answer(status, body)


http.server.ThreadingHTTPServer.daemon_threads = True
http.server.ThreadingHTTPServer((os.environ.get("FEEDS_ADDRESS", "127.0.0.1"), 8099), functools.partial(Feeds, directory="build/browser/feeds")).serve_forever()
