"""npm.py FOLDER PASSWORD: enters Reader and Authelia into Nginx Proxy Manager, as its pages do. Started by run.sh."""
import json, socket, ssl, sys, time, urllib.error, urllib.request

folder, password = sys.argv[1:]
token = ""


def ask(path, body=None, kind="application/json"):
    data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
    r = urllib.request.Request("http://127.0.0.1:8481/api" + path, data, {"Content-Type": kind} | ({"Authorization": "Bearer " + token} if token else {}))
    try:
        return json.load(urllib.request.urlopen(r, timeout=30))
    except urllib.error.HTTPError as e:
        sys.exit(f"{path}: {e.code} {e.read().decode()[:500]}")


read = lambda path: open(f"{folder}/{path}").read()
token = ask("/tokens", {"identity": "trial@example.com", "secret": password})["token"]
certificate = ask("/nginx/certificates", {"provider": "other", "nice_name": "trial"})["id"]
parts = "".join(f'--XX\r\nContent-Disposition: form-data; name="{name}"; filename="{file}"\r\n\r\n{read("snippets/" + file)}\r\n' for name, file in (("certificate", "cert.pem"), ("certificate_key", "key.pem")))
ask(f"/nginx/certificates/{certificate}/upload", (parts + "--XX--\r\n").encode(), "multipart/form-data; boundary=XX")
auth = read("conf.d/auth.conf")
for domain, host, port, advanced in (
    ("auth.trial.localhost", "authelia", 9091, auth[auth.index("    location / {") : auth.rindex("}")]),
    ("news.trial.localhost", "reader", 8080, read("npm.conf")),
):
    ask("/nginx/proxy-hosts", {"domain_names": [domain], "forward_scheme": "http", "forward_host": host, "forward_port": port, "certificate_id": certificate, "ssl_forced": True, "http2_support": True, "block_exploits": False, "caching_enabled": False, "advanced_config": advanced})
for host in ask("/nginx/proxy-hosts"):
    if not host["meta"].get("nginx_online"):
        sys.exit(f"{host['domain_names']}: {host['meta']}")
# NPM answers before its nginx has read the new files.
trust = ssl.create_default_context(cafile=folder + "/snippets/cert.pem")
for domain in ("auth.trial.localhost", "news.trial.localhost"):
    for i in range(50):
        try:
            trust.wrap_socket(socket.create_connection(("127.0.0.1", 8443), 5), server_hostname=domain).close()
            break
        except OSError:
            time.sleep(0.2)
    else:
        sys.exit(f"{domain} does not answer")
