#!/bin/bash
# Puts the real openresty and the real Authelia before Reader, with the files of deploy/, and tries what visitors and phones may and may not do.
# The site is https://news.trial.localhost:8443. Needs Docker, the image reader:dev (mise run image) and the port 8443.
# "PROXY=npm bash trials/proxy/run.sh" takes Nginx Proxy Manager in place of openresty; it needs the port 8481 as well.
# Prints "good" at the end. "bash trials/proxy/run.sh keep" leaves it running for trials/proxy/browser.js; "… end" removes it.
cd "$(dirname "$0")/../.." || exit 1
export READER_IMAGE=${READER_IMAGE:-reader:dev}
d=build/proxy
files=(-f compose.yaml -f trials/proxy/compose.yaml)
if [ "$PROXY" = npm ]; then files+=(-f $d/compose.override.yaml -f trials/proxy/compose.npm.yaml); fi
export NPM_PASSWORD=${NPM_PASSWORD:-$(openssl rand -hex 16)}
c() { docker compose --progress quiet -p reader-proxy --project-directory $d "${files[@]}" "$@"; }
end() { c down -v -t 1 > /dev/null 2>&1; docker network rm reader-proxy-trial > /dev/null 2>&1; }
if [ "$1" = end ]; then end; exit; fi
[ "$1" = keep ] || trap end EXIT
trap 'end; exit 1' INT TERM
if [ -d $d ]; then end; fi
command rm -rf $d && mkdir -p $d/{conf.d,snippets,authelia,feeds} || exit 1
secret=$(openssl rand -hex 32)
cat > $d/.env <<E
READER_URL=https://news.trial.localhost:8443
READER_PROXY_SECRET=$secret
READER_SECRET_KEY=$(openssl rand -hex 32)
READER_LOGOUT_URL=https://auth.trial.localhost:8443/logout
READER_PRIVATE_HOSTS=feeds
E
sed "s/news\.example/news.trial.localhost/g; s/PROXY_SECRET/$secret/g" deploy/reader.conf > $d/conf.d/reader.conf
sed "s/PROXY_SECRET/$secret/g" deploy/reader-sync.conf > $d/snippets/reader-sync.conf
# $http_host for $host because of the port 8443.
sed "s/PROXY_SECRET/$secret/g; s/\$host/\$http_host/g" deploy/npm.conf > $d/npm.conf
sed "s/PROXY_NETWORK/reader-proxy-trial/" deploy/compose.override.yaml > $d/compose.override.yaml
cp trials/proxy/auth.conf $d/conf.d/
cp trials/proxy/authelia-location.conf $d/snippets/
cp trials/proxy/authelia.yml $d/authelia/configuration.yml
cp trials/proxy/users.yml $d/authelia/
cp trials/feeds.py $d/
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 2 -subj /CN=trial.localhost -addext 'subjectAltName=DNS:*.trial.localhost' \
    -keyout $d/snippets/key.pem -out $d/snippets/cert.pem 2> /dev/null
printf 'ssl_certificate snippets/cert.pem;\nssl_certificate_key snippets/key.pem;\n' > $d/snippets/ssl.conf
python3 -I - $d/feeds <<'P'
import sys
for name, count in (("boats", 40), ("birds", 5)):
    items = "".join(f"<item><guid>{name}{i}</guid><title>{name} {i}</title><link>http://feeds:8099/{name}/{i}</link><description>Text about {name}</description></item>" for i in range(count))
    open(f"{sys.argv[1]}/{name}.xml", "w").write(f'<?xml version="1.0"?><rss version="2.0"><channel><title>{name.title()}</title>{items}</channel></rss>')
P
inside=reader
if [ "$PROXY" = npm ]; then inside=proxy; docker network create reader-proxy-trial > /dev/null || exit 1; fi
c up -d --wait --wait-timeout 60 || { c logs | tail -30; end; exit 1; }
if [ "$PROXY" = npm ]; then python3 -I trials/proxy/npm.py $d "$NPM_PASSWORD" || exit 1; fi
if [ "$1" = keep ]; then echo ready; exit; fi
python3 -I trials/proxy/trial.py $d "$secret" "$(c ps -q reader)" "$(c ps -q $inside)" || { c logs proxy authelia reader 2>&1 | tail -25 | cut -c1-300; exit 1; }
