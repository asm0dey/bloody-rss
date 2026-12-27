#!/bin/bash
# Starts a feed server on port 8099, a stand-in for Miniflux on port 8098 and a reader on ports 8080 and 8081 with a new database, for trials/browser.js and
# trials/capy/run.sh. Phone apps sign in as dev with the app password "trialtrialtrialtrial".
# Stop it with Ctrl+C.
cd "$(dirname "$0")/.." || exit 1
command rm -rf build/browser && mkdir -p build/browser/feeds
python3 -I - <<'P'
import datetime, email.utils, os
start = datetime.datetime(2026, 12, 24, 8, 10, tzinfo=datetime.timezone.utc)
for name, count in (("birds", 120), ("boats", 60), ("bikes", 5)):
    items = "".join(
        f"<item><guid>{name}{i}</guid><title>{name} {i}</title><link>http://127.0.0.1:8099/{name}/{i}</link>"
        f"<pubDate>{email.utils.format_datetime(start - datetime.timedelta(minutes=7 * i))}</pubDate>"
        f"<description>{('Text about ' + name + '. ') * 120}</description></item>" for i in range(count))
    open(f"build/browser/feeds/{name}.xml", "w").write(
        f'<?xml version="1.0"?><rss version="2.0"><channel><title>{name.title()}</title>{items}</channel></rss>')
for i in range(120):
    if i == 3: continue  # A page that is gone.
    os.makedirs(f"build/browser/feeds/birds/{i}")
    text = "".join(f"<p>{'The whole story about birds, with every detail that the feed leaves out. ' * 6}</p>" for _ in range(9))
    open(f"build/browser/feeds/birds/{i}/index.html", "w").write(f"<!doctype html><title>birds {i}</title><nav><a href=/>Home</a></nav><article><h1>birds {i}</h1>{text}</article><footer>Imprint</footer>")
open("build/browser/feeds/index.html", "w").write(
    '<!doctype html><title>Bikes</title><link rel="alternate" type="application/rss+xml" href="/bikes.xml">')
P
python3 -I -m http.server 8099 --bind 127.0.0.1 --directory build/browser/feeds 2> /dev/null & feeds=$!
python3 -I trials/miniflux.py & miniflux=$!
READER_DEV_USER=dev READER_URL=http://localhost:8080 READER_DATA=build/browser READER_SECRET_KEY=000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f READER_PRIVATE_HOSTS=127.0.0.1 build/reader serve & reader=$!
trap 'kill $feeds $miniflux $reader 2> /dev/null' EXIT INT TERM
until curl -sf -m 1 -o /dev/null localhost:8080/healthz; do sleep 0.2; done
post() { curl -s -m 5 -o /dev/null -H 'Origin: http://localhost:8080' "$@"; }
post -d url=http://127.0.0.1:8099/birds.xml -d folder=new -d new_folder=Animals localhost:8080/subscribe
post -d url=http://127.0.0.1:8099/boats.xml localhost:8080/subscribe
# It is the blake3 hash of the app password.
sqlite3 build/browser/reader.db "INSERT INTO app_passwords(user_id, name, hash, created) VALUES(1, 'Trial', '2b1af39ac0dcb8346ebaf9e85829b0a40671325eb8798c027f5bc2028ec40ac4', 1798099800)"
echo ready
wait $reader
