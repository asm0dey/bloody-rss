#!/usr/bin/env bash
# Experiment 1. Usage: trials/two_writers.sh PATH_TO_BINARY
set -u
bin=$(realpath "$1"); dir=$(mktemp -d); db=$dir/t.db; bad=0
trap 'command rm -rf "$dir"' EXIT
check() { # every printed commit must be in both tables
  cat "$dir"/*.out | grep -E '^[a-z0-9]+ [0-9]+$' | sort > "$dir/said"
  sqlite3 -separator ' ' "$db" 'SELECT i.writer, i.n FROM item i JOIN mark m ON m.item_id=i.id' | sort > "$dir/have"
  local lost; lost=$(comm -23 "$dir/said" "$dir/have" | wc -l)
  local half; half=$(sqlite3 "$db" 'SELECT count(*) FROM item WHERE id NOT IN (SELECT item_id FROM mark)')
  local ok; ok=$(sqlite3 "$db" 'PRAGMA integrity_check; PRAGMA foreign_key_check')
  echo "$1: said $(wc -l < "$dir/said") lost $lost half-written $half integrity $ok"
  [ "$lost" = 0 ] && [ "$half" = 0 ] && [ "$ok" = ok ] || bad=1
}
"$bin" init "$db" || exit 1
s=$(date +%s%N)
"$bin" write "$db" a 10000 > "$dir/a.out" & a=$!
"$bin" write "$db" b 10000 > "$dir/b.out" & b=$!
"$bin" read "$db" 10 & r=$!
for p in $a $b $r; do wait $p || { echo "exit $? from a process"; bad=1; }; done
echo "run A took $(( ($(date +%s%N) - s) / 1000000 )) ms"; check "run A"
for i in $(seq 20); do
  "$bin" write "$db" "k$i" 100000 > "$dir/k$i.out" & k=$!
  "$bin" write "$db" "s$i" 1000 > "$dir/s$i.out" & v=$!
  sleep 0.$((RANDOM % 5 + 1)); kill -9 $k; wait $k 2>/dev/null
  wait $v || { echo "round $i: survivor failed"; bad=1; }
done
check "run B"
[ $bad = 0 ] && echo PASS || echo FAIL
exit $bad
