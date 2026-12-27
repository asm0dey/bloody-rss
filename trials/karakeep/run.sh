#!/bin/bash
# Saves articles of a feed with a password to a real Karakeep, which runs in a container that is removed at the end.
# Everything listens on 127.0.0.1 only: the feed 8096, Karakeep 8092, Reader 8094 and 8095.
# Needs docker and a release build (mise run build).
cd "$(dirname "$0")/../.." || exit 1
trap 'kill $reader 2> /dev/null; docker rm -fv reader-trial-karakeep > /dev/null 2>&1' EXIT
trap 'exit 1' INT TERM
command rm -rf build/karakeep && mkdir -p build/karakeep/data
docker run -d --rm --name reader-trial-karakeep -p 127.0.0.1:8092:3000 -v /data -e DATA_DIR=/data -e NEXTAUTH_SECRET=trial-only -e NEXTAUTH_URL=http://127.0.0.1:8092 \
  ghcr.io/karakeep-app/karakeep:0.36.0 > /dev/null || exit 1
READER_DEV_USER=dev READER_URL=http://localhost:8094 READER_LISTEN=127.0.0.1:8094 READER_SYNC_LISTEN=127.0.0.1:8095 READER_DATA=build/karakeep/data READER_SECRET_KEY=000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f \
  READER_PRIVATE_HOSTS=127.0.0.1 build/reader serve 2> build/karakeep/reader.log & reader=$!
for _ in $(seq 60); do curl -sf -m 1 -o /dev/null 127.0.0.1:8092/api/health && curl -sf -m 1 -o /dev/null localhost:8094/healthz && break; sleep 0.5; done
curl -sf -m 1 -o /dev/null 127.0.0.1:8092/api/health || { echo "Karakeep did not start"; exit 1; }
python3 -I trials/karakeep/trial.py
