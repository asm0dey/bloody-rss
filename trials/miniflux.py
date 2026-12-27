"""A stand-in for Miniflux on port 8098, slow enough to watch an import. The API key is "trialkey"."""
import http.server, json, re, time
from urllib.parse import parse_qs, urlparse

FEEDS = [("Harbour News", 1, "News", {}), ("Tide Tables", 2, "News", {}), ("Rope Weekly", 3, "Craft", {}), ("Team Wiki", 4, "Work", {"username": "u"}), ("Release Watch", 5, "Work", {"blocklist_rules": "x"})]

class Miniflux(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        url, query = urlparse(self.path), parse_qs(urlparse(self.path).query)
        if self.headers.get("X-Auth-Token") != "trialkey": return self.answer(401, {"error_message": "Access Unauthorized"})
        if url.path == "/v1/feeds":
            return self.answer(200, [{"id": i, "feed_url": f"http://127.0.0.1:8099/m{i}.xml", "title": t, "checked_at": "2026-12-24T09:00:00Z", "category": {"title": c}, **more} for t, i, c, more in FEEDS])
        feed = re.fullmatch(r"/v1/(?:feeds/(\d+)/)?entries", url.path)
        if not feed: return self.answer(404, {})
        starred = "starred" in query
        size = (1 if starred else 300) if feed[1] else 300 * len(FEEDS)
        if int(query.get("offset", ["0"])[0]) > size: return self.answer(200, {"total": size, "entries": []})
        time.sleep(0.6)
        after = int(query.get("after_entry_id", ["0"])[0])
        ids = range(after + 1, min(after + int(query["limit"][0]), size) + 1)
        self.answer(200, {"total": size, "entries": [{"id": i, "hash": f"{feed[1]}-{i}", "status": "unread" if i > 290 else "read", "starred": i == 1, "title": f"Old article {i}",
            "url": f"http://127.0.0.1:8099/old/{feed[1]}/{i}", "content": "<p>From Miniflux.</p>", "published_at": f"2026-12-{1 + i // 24:02}T{i % 24:02}:00:00Z"} for i in ids]})
    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

http.server.ThreadingHTTPServer(("127.0.0.1", 8098), Miniflux).serve_forever()
