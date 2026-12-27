#!/bin/bash
# Imports from a real Miniflux, which runs with its database in two containers that are removed at the end.
# Everything listens on 127.0.0.1 only: feeds 8096, Miniflux 8097, Reader 8094 and 8095, PostgreSQL 5439.
# Needs docker and a release build (mise run build).
cd "$(dirname "$0")/../.." || exit 1
trap 'kill $reader 2> /dev/null; docker rm -f reader-trial-miniflux reader-trial-postgres > /dev/null 2>&1' EXIT
trap 'exit 1' INT TERM
command rm -rf build/miniflux && mkdir -p build/miniflux/feeds build/miniflux/data
docker run -d --rm --name reader-trial-postgres -p 127.0.0.1:5439:5432 -e POSTGRES_USER=m -e POSTGRES_PASSWORD=m -e POSTGRES_DB=m postgres:18 > /dev/null || exit 1
until docker exec reader-trial-postgres psql -h 127.0.0.1 -U m -c 'select 1' > /dev/null 2>&1; do sleep 0.5; done
docker run -d --rm --name reader-trial-miniflux --network host -e DATABASE_URL='postgres://m:m@127.0.0.1:5439/m?sslmode=disable' \
  -e RUN_MIGRATIONS=1 -e CREATE_ADMIN=1 -e ADMIN_USERNAME=admin -e ADMIN_PASSWORD=trial-only -e LISTEN_ADDR=127.0.0.1:8097 -e BASE_URL=http://127.0.0.1:8097 \
  -e FETCHER_ALLOW_PRIVATE_NETWORKS=1 -e MEDIA_PROXY_MODE=all -e POLLING_FREQUENCY=100000 miniflux/miniflux:2.3.7 > /dev/null || exit 1
until curl -sf -m 1 -o /dev/null 127.0.0.1:8097/healthcheck; do sleep 0.5; done
READER_DEV_USER=dev READER_URL=http://localhost:8094 READER_LISTEN=127.0.0.1:8094 READER_SYNC_LISTEN=127.0.0.1:8095 READER_DATA=build/miniflux/data READER_SECRET_KEY=000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f \
  READER_PRIVATE_HOSTS=127.0.0.1 build/reader serve 2> build/miniflux/reader.log & reader=$!
until curl -sf -m 1 -o /dev/null localhost:8094/healthz; do sleep 0.2; done
python3 -I trials/miniflux/trial.py
