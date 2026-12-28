#!/bin/bash
# Puts the real openresty before Reader, signs in at the real Authelia through OpenID Connect, and tries what visitors and phones may and may not do.
# The site is https://news.trial.localhost. Needs Docker, the image reader:dev (mise run image) and the port 443.
# "PROXY=npm bash trials/proxy/run.sh" takes Nginx Proxy Manager in place of openresty; it needs the port 8481 as well.
# Prints "good" at the end. "bash trials/proxy/run.sh keep" leaves it running for trials/proxy/browser.js; "… end" removes it.
cd "$(dirname "$0")/../.." || exit 1
export READER_IMAGE=${READER_IMAGE:-reader:dev}
d=build/proxy
files=(-f compose.yaml -f $d/compose.override.yaml -f trials/proxy/compose.yaml)
if [ "$PROXY" = npm ]; then files+=(-f trials/proxy/compose.npm.yaml); fi
export NPM_PASSWORD=${NPM_PASSWORD:-$(openssl rand -hex 16)}
c() { docker compose --progress quiet -p reader-proxy --project-directory $d "${files[@]}" "$@"; }
end() { c down -v -t 1 > /dev/null 2>&1; docker network rm reader-proxy-trial > /dev/null 2>&1; }
if [ "$1" = end ]; then end; exit; fi
[ "$1" = keep ] || trap end EXIT
trap 'end; exit 1' INT TERM
if [ -d $d ]; then end; fi
command rm -rf $d && mkdir -p $d/{conf.d,snippets,authelia,feeds} || exit 1
client=$(openssl rand -hex 32) key=$(openssl rand -hex 32)
# settings PHASE: closed as in .env.example with one address, or open with limits.
settings() {
    cat > $d/.env <<E
READER_URL=https://news.trial.localhost
READER_OIDC_ISSUER=https://auth.trial.localhost
READER_OIDC_CLIENT_ID=reader
READER_OIDC_CLIENT_SECRET=$client
READER_ADMINS=group:admins
READER_SECRET_KEY=$key
READER_LOGOUT_URL=https://auth.trial.localhost/logout
READER_PRIVATE_HOSTS=feeds
$([ "$1" = closed ] && echo READER_ALLOWED=bob@trial.localhost || printf 'READER_REGISTRATION=open\nREADER_MAX_FEEDS=2\nREADER_MAX_STARS=1\n')
E
}
settings $([ "$1" = keep ] && echo open || echo closed)
sed "s/PROXY_NETWORK/reader-proxy-trial/" deploy/compose.override.yaml > $d/compose.override.yaml
cp trials/proxy/nginx.conf $d/conf.d/sites.conf
cp trials/proxy/users.yml $d/authelia/
hash=$(docker run --rm --network none authelia/authelia:4.39.28 authelia crypto hash generate pbkdf2 --password "$client" | sed -n 's/^Digest: //p')
sed "s|CLIENT_HASH|$hash|" trials/proxy/authelia.yml > $d/authelia/configuration.yml
openssl genrsa -out $d/authelia/oidc.pem 2048 2> /dev/null
cp trials/feeds.py $d/
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 2 -subj /CN=trial.localhost -addext 'subjectAltName=DNS:*.trial.localhost' \
    -keyout $d/snippets/key.pem -out $d/snippets/cert.pem 2> /dev/null
cp $d/snippets/cert.pem $d/snippets/ca.pem
chmod -R a+rX $d
python3 -I - $d/feeds <<'P'
import sys
for name, count in (("boats", 40), ("birds", 5)):
    items = "".join(f"<item><guid>{name}{i}</guid><title>{name} {i}</title><link>http://feeds:8099/{name}/{i}</link><description>Text about {name}</description></item>" for i in range(count))
    open(f"{sys.argv[1]}/{name}.xml", "w").write(f'<?xml version="1.0"?><rss version="2.0"><channel><title>{name.title()}</title>{items}</channel></rss>')
P
docker network create reader-proxy-trial > /dev/null || exit 1
c up -d --wait --wait-timeout 60 || { c logs | tail -30; end; exit 1; }
if [ "$PROXY" = npm ]; then python3 -I trials/proxy/npm.py $d "$NPM_PASSWORD" || exit 1; fi
if [ "$1" = keep ]; then echo ready; exit; fi
bad() { c logs proxy authelia reader 2>&1 | tail -25 | cut -c1-300; exit 1; }
python3 -I trials/proxy/trial.py closed $d "$(c ps -q reader)" || bad
settings open
c up -d --wait --wait-timeout 60 reader || bad
python3 -I trials/proxy/trial.py open $d "$(c ps -q reader)" || bad
c logs reader > $d/log.txt 2>&1
grep -qE "$client|$key|code=|state=|eyJ" $d/log.txt && { echo "BAD a secret is in the log"; exit 1; }
grep -q "reader serve" $d/log.txt && echo good
