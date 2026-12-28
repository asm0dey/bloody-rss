#!/bin/bash
# Runs the image as the server does, with compose.yaml, and tries what can go wrong. Needs Docker and the port 18080; takes about a minute.
# "mise run image" makes the image reader:dev. Another one: READER_IMAGE=ghcr.io/asm0dey/bloody-rss:0.1.0 bash trials/container.sh
# Prints "good" at the end. Its containers, network and volume are called reader-trial and are removed.
cd "$(dirname "$0")/.." || exit 1
export READER_IMAGE=${READER_IMAGE:-reader:dev}
here=build/container
command rm -rf $here && mkdir -p $here/feeds
secret=$(openssl rand -hex 32) key=$(openssl rand -hex 32)
cat > $here/.env <<E
READER_URL=https://news.trial.localhost
READER_OIDC_ISSUER=https://auth.trial.localhost
READER_OIDC_CLIENT_ID=reader
READER_OIDC_CLIENT_SECRET=$secret
READER_SECRET_KEY=$key
READER_PRIVATE_HOSTS=feeds
E
# The ports of the trial, and a site with feeds.
cat > $here/trial.yaml <<E
services:
  reader:
    ports: !override ["127.0.0.1:18080:8080"]
  feeds:
    image: python:3.14-alpine
    command: python3 -I /feeds.py
    working_dir: /site
    environment: { FEEDS_ADDRESS: 0.0.0.0 }
    init: true
    volumes: ["$PWD/trials/feeds.py:/feeds.py:ro", "$PWD/$here/feeds:/site/build/browser/feeds:ro"]
E
c() { docker compose --progress quiet -p reader-trial --project-directory $here -f compose.yaml -f $here/trial.yaml "$@"; }
end() { c down -v -t 1 > /dev/null 2>&1; }
bad() { echo "BAD: $*"; c logs reader 2>&1 | tail -20; end; exit 1; }
ok() { echo "ok  $*"; }
trap 'end; exit 1' INT TERM
feed() {
    python3 -I - "$1" "$2" > $here/feeds/new <<'P'
import sys
items = "".join(f"<item><guid>{i}</guid><title>{sys.argv[1]} {i}</title><link>http://feeds:8099/{sys.argv[1]}/{i}</link><description>Text</description></item>" for i in range(int(sys.argv[2])))
print(f'<?xml version="1.0"?><rss version="2.0"><channel><title>Feed {sys.argv[1]}</title>{items}</channel></rss>')
P
    command mv -f $here/feeds/new $here/feeds/$1.xml
}
# Signing in is tried by trials/proxy/run.sh. Here ann gets a session in the database.
ann() { curl -s -m 10 -H 'Cookie: __Host-reader=trialtrialtrialtrial' -H 'Origin: https://news.trial.localhost' "$@"; }
# Sends a signal to the feed updates, or 0 for none, and prints their process id. The image has no shell, so another container looks in, as the same user.
work() {
    docker run -i --rm --pid=container:$id --user 10001 --network none python:3.14-alpine python3 -I - "$1" <<'P'
import os, sys
for p in filter(str.isdigit, os.listdir("/proc")):
    if open(f"/proc/{p}/cmdline", "rb").read().split(b"\0")[1:2] == [b"work"]:
        os.kill(int(p), int(sys.argv[1]))
        print(p)
P
}
wait_for() { for _ in $(seq 60); do "$@" > /dev/null 2>&1 && return 0; sleep 0.5; done; return 1; }
shows() { ann "localhost:18080/all?show=all" | grep -q "$1<"; }
inside() { docker exec $id /usr/bin/curl -s "$@"; }

end
feed boats 3
feed birds 6
start=$(date +%s)
c up -d --wait --wait-timeout 60 || bad "the first start with an empty volume"
id=$(c ps -q reader)
ok "healthy after $(($(date +%s) - start)) s with an empty volume"

rights=$(docker inspect $id --format '{{.Config.User}} {{.HostConfig.ReadonlyRootfs}} {{.HostConfig.CapDrop}} {{.HostConfig.SecurityOpt}}')
[ "$rights" = "10001:10001 true [ALL] [no-new-privileges:true]" ] || bad "it has too many rights: $rights"
inside -o /app/x file:///proc/self/status && bad "/app can be written to"
inside -o /data/x file:///proc/self/status || bad "/data cannot be written to"
inside file:///data/x | grep -q '^Uid:.10001' || bad "it is another user"
inside file:///proc/1/status | grep -q '^CapEff:.0*$' || bad "it has capabilities"
# The hash is blake3 of the cookie.
docker run -i --rm --volumes-from $id --user 10001 --network none python:3.14-alpine python3 -I - <<'P' || bad "no session"
import sqlite3
db = sqlite3.connect("/data/reader.db", timeout=10)
db.execute("INSERT INTO users(id, name) VALUES(1, 'ann')")
db.execute("INSERT INTO sessions(hash, user_id, admin, ends) VALUES('2b1af39ac0dcb8346ebaf9e85829b0a40671325eb8798c027f5bc2028ec40ac4', 1, 1, 99999999999)")
db.commit()
P
ok "user 10001 without capabilities, and only /data can be written to"

ann -o /dev/null -d url=http://feeds:8099/boats.xml localhost:18080/subscribe
wait_for shows "boats 2" || bad "the articles of a new feed do not come"
ok "feed updates run"

old=$(work 9)
[ -n "$old" ] || bad "there are no feed updates to kill"
start=$(date +%s%N)
back() { new=$(work 0); [ -n "$new" ] && [ "$new" != "$old" ]; }
wait_for back || bad "feed updates do not come back"
took=$((($(date +%s%N) - start) / 1000000))
[ $took -lt 5000 ] || bad "feed updates are back only after $took ms"
# The same feed is checked again only after five minutes.
ann -o /dev/null -d url=http://feeds:8099/birds.xml localhost:18080/subscribe
wait_for shows "birds 5" || bad "no feed is checked any more"
ok "feed updates are back $took ms after they were killed, and check feeds"

path=$(c exec -T reader /app/reader backup) || bad "no backup"
docker cp -q $id:$path $here/backup.db
[ "$(sqlite3 $here/backup.db 'PRAGMA integrity_check; SELECT count(*) FROM entries' | xargs)" = "ok 9" ] || bad "the backup is not whole"
ok "a backup: $path"

ann -o /dev/null -d id=1 -d value=1 localhost:18080/star
c kill -s KILL reader
c up -d --wait --wait-timeout 60 || bad "the start after kill -9"
id=$(c ps -q reader)
ann 'localhost:18080/all?show=starred' | grep -q 'id="a1"' && shows "birds 5" || bad "something is lost after kill -9"
ok "nothing is lost after kill -9"

# The website lives and feed updates hang.
check=$(docker inspect $id --format '{{join (slice .Config.Healthcheck.Test 1) " "}}')
work 19 > /dev/null
docker run -i --rm --volumes-from $id --user 10001 --network none python:3.14-alpine python3 -I - <<'P'
import sqlite3
db = sqlite3.connect("/data/reader.db", timeout=10)
db.execute("UPDATE worker SET last_run = last_run - 2000")
db.commit()
P
docker exec $id $check > /dev/null 2>&1 && bad "feed updates hang and the health check says nothing"
work 18 > /dev/null
wait_for docker exec $id $check || bad "it stays ill"
ok "the health check notices when feed updates hang"

ok "memory: $(docker stats --no-stream --format '{{.MemUsage}}' $id)"

c logs reader > $here/log.txt 2>&1
start=$(date +%s)
c stop reader
took=$(($(date +%s) - start)) code=$(docker inspect $id --format '{{.State.ExitCode}}')
[ "$code" = 0 ] && [ $took -lt 10 ] || bad "it stops after $took s with exit code $code"
ok "stops in $took s with exit code 0"

docker run -i --rm --volumes-from $id --user 10001 --network none python:3.14-alpine python3 -I -c \
    'import sqlite3; db = sqlite3.connect("/data/reader.db"); db.execute("INSERT INTO schema_migrations VALUES(999, \"later\", \"\")"); db.commit()'
c up -d reader
wait_for sh -c "docker logs $id 2>&1 | grep -q 'newer version of Reader'" || bad "it starts with the database of a newer version"
ok "refuses the database of a newer version"

mkdir $here/image
docker history --no-trunc $READER_IMAGE > $here/history.txt
docker save $READER_IMAGE | tar -x -C $here/image
find $here/image -type f -exec zcat -f {} + > $here/image.bin
grep -aq "reader serve" $here/image.bin && grep -q "reader serve" $here/log.txt || bad "the log or the image was not looked into"
grep -aqE "$secret|$key" $here/log.txt $here/history.txt $here/image.bin && bad "a secret is in the log or in the image"
command rm -rf $here/image $here/image.bin
ok "no secret in the log or in the image, which has $(docker image inspect $READER_IMAGE --format '{{.Size}}' | awk '{printf "%.0f MB", $1 / 1e6}')"
end
echo good
