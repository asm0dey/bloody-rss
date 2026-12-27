#!/bin/bash
# Starts a feed server on port 8099 and a reader on port 8080 with a new database, for trials/browser.js.
# Stop it with Ctrl+C.
cd "$(dirname "$0")/.." || exit 1
command rm -rf build/browser && mkdir -p build/browser/feeds
python3 -I - <<'P'
import datetime, email.utils
start = datetime.datetime(2026, 12, 24, 8, 10, tzinfo=datetime.timezone.utc)
for name, count in (("birds", 120), ("boats", 60), ("bikes", 5)):
    items = "".join(
        f"<item><guid>{name}{i}</guid><title>{name} {i}</title><link>http://127.0.0.1:8099/{name}/{i}</link>"
        f"<pubDate>{email.utils.format_datetime(start - datetime.timedelta(minutes=7 * i))}</pubDate>"
        f"<description>{('Text about ' + name + '. ') * 120}</description></item>" for i in range(count))
    open(f"build/browser/feeds/{name}.xml", "w").write(
        f'<?xml version="1.0"?><rss version="2.0"><channel><title>{name.title()}</title>{items}</channel></rss>')
open("build/browser/feeds/index.html", "w").write(
    '<!doctype html><title>Bikes</title><link rel="alternate" type="application/rss+xml" href="/bikes.xml">')
P
python3 -I -m http.server 8099 --bind 127.0.0.1 --directory build/browser/feeds 2> /dev/null & feeds=$!
READER_DEV_USER=dev READER_URL=http://localhost:8080 READER_DATA=build/browser READER_PRIVATE_HOSTS=127.0.0.1 build/reader serve & reader=$!
trap 'kill $feeds $reader 2> /dev/null' EXIT INT TERM
until curl -sf -m 1 -o /dev/null localhost:8080/healthz; do sleep 0.2; done
post() { curl -s -m 5 -o /dev/null -H 'Origin: http://localhost:8080' "$@"; }
post -d url=http://127.0.0.1:8099/birds.xml -d folder=new -d new_folder=Animals localhost:8080/subscribe
post -d url=http://127.0.0.1:8099/boats.xml localhost:8080/subscribe
wait $reader
