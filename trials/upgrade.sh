#!/bin/bash
# Fills a volume with the released Reader 0.1.1, starts this version on it, and lets people sign in at the real Authelia with registration closed.
# Needs Docker, the image reader:dev (mise run image) and the ports 443 and 18080; takes about half a minute. Prints "good" at the end.
cd "$(dirname "$0")/.." || exit 1
export READER_IMAGE=${READER_IMAGE:-reader:dev}
d=build/proxy volume=reader-proxy_reader-data
c() { docker compose --progress quiet -p reader-proxy --project-directory $d -f compose.yaml -f $d/compose.override.yaml -f trials/proxy/compose.yaml "$@"; }
end() { docker rm -f reader-trial-old > /dev/null 2>&1; bash trials/proxy/run.sh end; docker volume rm $volume > /dev/null 2>&1; }
bad() { echo "BAD: $*"; exit 1; }
trap end EXIT
trap 'exit 1' INT TERM
bash trials/proxy/run.sh keep > /dev/null || bad "the site did not start"
c rm -sf reader > /dev/null 2>&1
docker volume rm $volume > /dev/null && docker volume create $volume > /dev/null || bad "no empty volume"
secret=$(openssl rand -hex 32) key=$(sed -n 's/^READER_SECRET_KEY=//p' $d/.env)
docker run -d --name reader-trial-old --network reader-proxy_default -p 127.0.0.1:18080:8080 -v $volume:/data -e READER_URL=https://news.trial.localhost -e READER_PROXY_SECRET=$secret \
    -e READER_SECRET_KEY=$key -e READER_PRIVATE_HOSTS=feeds ghcr.io/asm0dey/bloody-rss:0.1.1 > /dev/null || bad "0.1.1 did not start"
old() { u=$1; shift; curl -s -m 10 -H "X-Reader-Proxy: $secret" -H "Remote-User: $u" -H 'Origin: https://news.trial.localhost' "$@"; }
for _ in $(seq 40); do curl -sf -o /dev/null localhost:18080/healthz && break; sleep 0.3; done
for u in ann bob eve; do old $u -o /dev/null -d url=http://feeds:8099/birds.xml localhost:18080/subscribe; done
old bob -o /dev/null -d url=http://feeds:8099/boats.xml localhost:18080/subscribe
password=$(old bob -d name=Phone localhost:18080/settings/apps | grep -o '<code>[^<]*' | cut -c7-)
for _ in $(seq 60); do old bob localhost:18080/all | grep -q 'boats 3<' && break; sleep 0.5; done
star=$(old bob localhost:18080/all | grep -o 'id="a[0-9]*"' | head -1 | tr -dc 0-9)
old bob -o /dev/null -d id=$star -d value=1 localhost:18080/star
docker stop -t 10 reader-trial-old > /dev/null
sed -i 's/^READER_REGISTRATION=.*/READER_ALLOWED=bob@trial.localhost/; /^READER_MAX/d' $d/.env
c up -d --wait --wait-timeout 60 reader 2> /dev/null || bad "this version does not start with the old database"
python3 -I - $d "$star" "$password" <<'P'
import sys
folder, star, password = sys.argv[1:]
source = open("trials/proxy/trial.py").read()
sys.argv = ["trial.py", "none", folder, ""]
exec(source[:source.index('if phase == "open":')])
r = call(NEWS, "POST", "/accounts/ClientLogin", {"Email": "bob", "Passwd": password})
check("the phone's password works before bob signs in", r.status == 200 and "Auth=" in r.text, r)
eve = signed_in("eve")
check("eve has an old account, but is not on the list", eve.first.status == 403 and "eve@trial.localhost" in eve.first.text, eve.first)
bob = signed_in("bob")
check("bob has his star", f'id="a{star}"' in bob.get("/all?show=starred").text, main(bob.get("/all?show=starred")))
feeds = bob.get("/settings/feeds").text
check("and both feeds", "Birds" in feeds and "Boats" in feeds and "Phone" in bob.get("/settings").text, feeds[-1500:])
ann = signed_in("ann")
people = ann.get("/settings/people").text
check("ann is an admin, and no account is doubled", people.count("<small>") == 3 and all(f"<small>{n}</small>" in people for n in ("ann", "bob", "eve")), people[-1500:])
print("BAD: %d" % bad if bad else "good")
sys.exit(bool(bad))
P
