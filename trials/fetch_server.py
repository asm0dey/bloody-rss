"""Local server for experiment 4: ordinary, slow, huge and compressed-huge answers."""
import gzip, http.server, io, sys, time

def bomb():
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb") as z:
        for _ in range(100):
            z.write(b"\0" * 1_000_000)
    return out.getvalue()

BOMB = bomb()

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        p = self.path
        print(p, self.headers.get("Host"), self.headers.get("If-None-Match"), file=sys.stderr)
        if p == "/redirect":
            self.send_response(302); self.send_header("Location", "/feed"); self.end_headers(); return
        if p == "/inside":
            self.send_response(302); self.send_header("Location", "http://127.0.0.1:%d/feed" % self.server.server_port); self.end_headers(); return
        if self.headers.get("If-None-Match") == '"v1"':
            self.send_response(304); self.end_headers(); return
        body = b"<rss>ok</rss>"
        self.send_response(200)
        if p == "/bomb":
            body = BOMB; self.send_header("Content-Encoding", "gzip")
        self.send_header("ETag", '"v1"')
        self.end_headers()
        try:
            if p == "/slow":
                while True: self.wfile.write(b"x"); self.wfile.flush(); time.sleep(1)
            if p == "/big":  # no Content-Length, so the limit must hold while reading
                for _ in range(20): self.wfile.write(b"x" * 1_000_000)
            self.wfile.write(body)
        except OSError: pass
    def log_message(self, *a): pass

s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
print(s.server_port, flush=True)
s.serve_forever()
