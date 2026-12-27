#!/bin/bash
# Backs up a database while it is written to without a pause, checks every copy with the real sqlite3, and starts Reader from one.
# Needs ports 8080, 8081, 8098 and 8099 and takes about 40 s. Prints "good" at the end.
cd "$(dirname "$0")/.." || exit 1
bad() { echo "BAD: $*"; exit 1; }
export READER_DATA=build/browser READER_SECRET_KEY=000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f
old=build/backup-trial
command rm -rf $old && mkdir -p $old/copies $old/restored
READER_LOG=$old/site.log
bash trials/site.sh > $READER_LOG 2>&1 & site=$!
writers=()
trap 'kill "${writers[@]}" $site $restored 2> /dev/null' EXIT
for _ in $(seq 100); do grep -q ready $READER_LOG && break; sleep 0.2; done
grep -q ready $READER_LOG || bad "the site did not start"
post() { curl -s -m 5 -o /dev/null -H 'Origin: http://localhost:8080' "$@"; }
for _ in $(seq 100); do [ "$(sqlite3 $READER_DATA/reader.db 'SELECT count(*) FROM entries')" -ge 180 ] && break; sleep 0.2; done

# Two writers: marks by hand, and a big one straight into the database, which makes the log grow and start anew.
while :; do post -d id=1 -d value=1 localhost:8080/star; post -d id=1 -d value=0 localhost:8080/star; done & writers+=($!)
python3 -I - $READER_DATA/reader.db <<'P' & writers+=($!)
import sqlite3, sys, time
db = sqlite3.connect(sys.argv[1], timeout=30, isolation_level=None)
db.execute("CREATE TABLE trial(n INTEGER PRIMARY KEY, a, b)")
n = 0
while True:
    n += 1
    # Both rows or none: a copy between them would show.
    db.execute("BEGIN IMMEDIATE")
    db.execute("INSERT INTO trial VALUES(?, randomblob(200000), 0)", (2 * n,))
    db.execute("INSERT INTO trial VALUES(?, randomblob(200000), 0)", (2 * n + 1,))
    if n > 40: db.execute("DELETE FROM trial WHERE n < ?", (2 * n - 80,))
    db.execute("COMMIT")
    time.sleep(0.002)
P
for _ in $(seq 50); do sqlite3 $READER_DATA/reader.db 'SELECT 1 FROM trial LIMIT 1' 2> /dev/null | grep -q 1 && break; sleep 0.2; done
good=0
for i in $(seq 20); do
    if path=$(build/reader backup 2>> $old/errors.log); then
        good=$((good + 1))
        cp "$path" $old/copies/$i.db
        [ "$(sqlite3 $old/copies/$i.db 'PRAGMA integrity_check')" = ok ] || bad "copy $i is broken"
        [ "$(sqlite3 $old/copies/$i.db 'SELECT count(*) % 2 FROM trial')" = 0 ] || bad "copy $i has half a change"
        last=$i
        command rm -f $old/copies/$((i - 1)).db
    fi
    sleep 0.5
done
echo "$good of 20 copies, all whole"
[ $good -ge 15 ] || bad "too few: $(sort $old/errors.log | uniq -c)"
[ "$(ls $READER_DATA/backups)" = "$(basename "$path")" ] || bad "something is left over: $(ls $READER_DATA/backups)"
kill "${writers[@]}" $site; wait $site 2> /dev/null
sleep 1

# As docs/running.md says.
cp $old/copies/$last.db $old/restored/reader.db
READER_DATA=$old/restored READER_DEV_USER=dev READER_URL=http://localhost:8080 build/reader serve > $old/restored.log 2>&1 & restored=$!
for _ in $(seq 50); do curl -sf -m 1 -o /dev/null localhost:8080/healthz && break; sleep 0.2; done
curl -s -m 5 localhost:8080/all | grep -q 'birds 1' || bad "the restored Reader has no articles"
for _ in $(seq 50); do curl -s -m 5 'localhost:8080/all?q=boats' | grep -q '<mark>' && found=1 && break; sleep 0.2; done
[ -n "$found" ] || bad "the search index did not come back"
command rm -rf $old/copies
echo good
