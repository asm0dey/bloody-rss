"""Serves the folder build/browser/feeds on port 8099. Everything that starts with /club needs the user name "sam" and the password "pw"."""
import base64, functools, http.server

LOGIN = "Basic " + base64.b64encode(b"sam:pw").decode()


class Feeds(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/club") and self.headers.get("Authorization") != LOGIN:
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Club"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        super().do_GET()


http.server.ThreadingHTTPServer(("127.0.0.1", 8099), functools.partial(Feeds, directory="build/browser/feeds")).serve_forever()
