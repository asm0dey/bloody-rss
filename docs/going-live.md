# Going live

A checklist for moving `news.asm0dey.site` and `miniflux.news.asm0dey.site` to Reader. Miniflux and Nextflux keep running until step 10, so you can stop or go back at any point.

Reader first gets a trial address. Here it is `reader.asm0dey.site`; any name will do that has a DNS entry and a certificate.

## 1. Release

On your own computer, in this folder:

```sh
git tag v0.1.1
git push origin main v0.1.1
```

**You should see:** on GitHub under "Actions" the run "release" turns green, and the release `v0.1.1` appears. It takes about 4 minutes.

## 2. Start Reader on the server

Copy the files, from your own computer:

```sh
ssh blog mkdir -p reader
scp compose.yaml .env.example deploy/compose.override.yaml deploy/npm.conf blog:reader/
```

Then on the server:

```sh
cd reader
umask 077
sed -e "s|^READER_URL=.*|READER_URL=https://reader.asm0dey.site|" \
    -e "s|^READER_PROXY_SECRET=.*|READER_PROXY_SECRET=$(openssl rand -hex 32)|" \
    -e "s|^READER_SECRET_KEY=.*|READER_SECRET_KEY=$(openssl rand -hex 32)|" .env.example > .env
nano .env                            # the logout address, your admin group, hosts in your own network
docker compose -f compose.yaml up -d --wait     # without the network of NPM for now, that is step 3
```

**You should see:** `Container reader-reader-1 Healthy`. Put `READER_SECRET_KEY` from `.env` into your password manager now.

If port 8080 or 8081 is taken, change the number after `127.0.0.1:` in `compose.yaml`. NPM does not use these two, only step 6 does.

## 3. Nginx Proxy Manager and Authelia

Still in `reader` on the server. First put Reader into the network of NPM. This lists your containers with their networks:

```sh
docker ps --format '{{.Names}}: {{.Networks}}'
```

Put the network of NPM for `NETWORK`. If there are several, take the one that Authelia is in too:

```sh
sed -i "s/PROXY_NETWORK/NETWORK/" compose.override.yaml
docker compose up -d --wait
```

If the network is called `host` or `bridge`, see "Nginx Proxy Manager" in `running.md` first.

Then fill in the secret and show the rules:

```sh
. ./.env
sed -i "s/PROXY_SECRET/$READER_PROXY_SECRET/g" npm.conf
chmod 600 npm.conf
cat npm.conf
```

1. In NPM, open a site that uses Authelia already and look how it reaches it, in "Advanced" or in the snippets. If that is not `http://authelia:9091`, change it in `npm.conf`.
2. "Add Proxy Host". **Details:** domain `reader.asm0dey.site`, scheme `http`, host `reader`, port `8080`. Leave "Cache Assets" and "Block Common Exploits" **off**.
3. **SSL:** your certificate or a new one, and "Force SSL" on. **Advanced:** paste all of `npm.conf`. Leave "Custom Locations" empty. Save.
4. In Authelia, add a rule for `reader.asm0dey.site` with the policy of your other sites, not `bypass`. Restart Authelia.

**You should see:** the host is "Online" in NPM. `https://reader.asm0dey.site` asks you to sign in at Authelia, then shows an empty Reader. In a private window
`https://reader.asm0dey.site/reader/api/0/token` says `Unauthorized`, without Authelia.

If something else comes:

| You see | Look at |
|---|---|
| "This site only opens through its sign-in page." | The secret in "Advanced" is not the one in `.env`. |
| "You are not signed in." | Authelia has a `bypass` rule for this site. |
| Error 500, or it loads without end | NPM does not reach Authelia: its name in `npm.conf`, and the network. |
| Error 502 | NPM does not reach Reader: the network in `compose.override.yaml`. |

## 4. Import from Miniflux

1. In Miniflux: Settings, API Keys, create a key.
2. In Reader: Settings, "Import and export". Enter `https://miniflux.news.asm0dey.site` and the key, then "Check Miniflux".
3. Read what it says it cannot follow, then import.

If "Import and export" shows no Miniflux, you are not in the admin group: check `READER_ADMIN_GROUP` in `.env`, then `docker compose up -d --wait`.

**You should see:** the same number of feeds, unread and starred articles as in Miniflux, give or take what came in meanwhile.

## 5. The phone

1. In Reader: Settings, "Reading and apps", "Create password".
2. In Capy Reader: add an account for a self-hosted Google Reader API with `https://reader.asm0dey.site`, your Authelia user name and that password.
3. Try: sync, read an article, star one, add a feed, move it to another folder. Look at each in the browser as well.

This app was never tried on a real phone, only its sync code. So look closely here.

## 6. Speed

On the server, with your Authelia user name for `YOU`:

```sh
. ./.env
for i in 1 2 3 4 5; do printf 'header = "X-Reader-Proxy: %s"\n' "$READER_PROXY_SECRET" |
  curl -s -K - -H 'Remote-User: YOU' -o /dev/null -w '%{http_code} %{time_total}\n' http://127.0.0.1:8080/all; done
```

**You should see:** five times `200` and less than `0.100`. Do the same with the address of an article, such as `/all/article/1`. If it takes longer, tell me the numbers.

## 7. Use both

For a few days, as you like. Then import once more as in step 4: it brings what is new, and nothing twice.

## 8. Switch

1. On the server in `reader`, a backup outside the container:
   `docker compose cp "reader:$(docker compose exec -T reader /app/reader backup)" before-switch.db`
2. In `.env`: `READER_URL=https://news.asm0dey.site`. Then `docker compose up -d --wait`.
3. In NPM, note what Nextflux's host has under "Advanced" and "SSL". Then change its domain to `nextflux.asm0dey.site`: NPM allows a domain only once, even when a host is disabled.
4. In Reader's host, change the domain to `news.asm0dey.site`, and under "SSL" choose the certificate for it.
5. In Miniflux's host, keep a copy of "Advanced", then put only this there: `location / { return 302 https://news.asm0dey.site/; }`. Not 301: browsers never forget that one,
   and you may want to go back. In Authelia, the same policy for `news.asm0dey.site`, then restart it.
6. In Capy Reader: sign in again with `https://news.asm0dey.site`. What you read and starred is on the server.

**You should see:** Reader at `news.asm0dey.site`, and adding or removing a star works.

## 9. Going back

At any time, in NPM: give Reader's host the domain `reader.asm0dey.site` again, Nextflux's host `news.asm0dey.site`, and Miniflux's host its old "Advanced". Set `READER_URL` back too. Both still run. What you read in Reader meanwhile is not in Miniflux.

## 10. Finish, after two weeks

1. Dump Miniflux's database with `pg_dump` and keep the file.
2. Stop Miniflux and Nextflux.
3. Copy `backups/` to another computer now and then: `docker compose cp reader:/data/backups .`
4. If you are happy: set the version `1.0.0` in `package.blood` and `compose.yaml`, and release it as in step 1.
