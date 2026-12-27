# Going live

A checklist for moving `news.asm0dey.site` and `miniflux.news.asm0dey.site` to Reader. Miniflux and Nextflux keep running until step 10, so you can stop or go back at any point.

Reader first gets a trial address. Here it is `reader.asm0dey.site`; any name will do that has a DNS entry and a certificate.

## 1. Release

On your own computer, in this folder:

```sh
git tag v0.1.0
git push origin main v0.1.0
```

**You should see:** on GitHub under "Actions" the run "release" turns green, and the release `v0.1.0` appears. It takes roughly 5 to 10 minutes.

## 2. Start Reader on the server

The image is private like the repository. On GitHub: Settings, Developer settings, Personal access tokens, Tokens (classic), a new one with only `read:packages`.

Copy the files, from your own computer:

```sh
ssh blog mkdir -p reader
scp compose.yaml .env.example deploy/reader.conf deploy/reader-sync.conf blog:reader/
```

Then on the server:

```sh
cd reader
docker login ghcr.io -u asm0dey      # paste the token as the password
umask 077
sed -e "s|^READER_URL=.*|READER_URL=https://reader.asm0dey.site|" \
    -e "s|^READER_PROXY_SECRET=.*|READER_PROXY_SECRET=$(openssl rand -hex 32)|" \
    -e "s|^READER_SECRET_KEY=.*|READER_SECRET_KEY=$(openssl rand -hex 32)|" .env.example > .env
nano .env                            # the logout address, your admin group, hosts in your own network
docker compose up -d --wait
```

**You should see:** `Container reader-reader-1 Healthy`. Put `READER_SECRET_KEY` from `.env` into your password manager now.

If port 8080 or 8081 is taken, change the number after `127.0.0.1:` in `compose.yaml`, and the same number in the files of step 3.

## 3. openresty and Authelia

Still in `reader` on the server. This fills in the address and the secret:

```sh
. ./.env
chmod 600 reader.conf reader-sync.conf
sed -i "s/news\.example/reader.asm0dey.site/g; s/PROXY_SECRET/$READER_PROXY_SECRET/g" reader.conf reader-sync.conf
```

1. Move `reader.conf` to your sites and `reader-sync.conf` to `snippets/`, owned by root and with mode 600.
2. Compare the `listen` and `include` lines in `reader.conf` with your other sites that use Authelia. Yours may differ. If they send visitors from port 80 to https in the same file, do that here too.
3. In Authelia, add a rule for `reader.asm0dey.site` with the policy of your other sites, not `bypass`. Restart Authelia.
4. `openresty -t`, then `openresty -s reload`.

If openresty itself runs in a container, see "Behind openresty and Authelia" in `running.md` first.

**You should see:** `https://reader.asm0dey.site` asks you to sign in at Authelia, then shows an empty Reader. In a private window
`https://reader.asm0dey.site/reader/api/0/token` says `Unauthorized`, without Authelia.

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
3. In openresty: put `news.asm0dey.site` into `server_name` of `reader.conf`, and take Nextflux's site out. Keep its file. If it also sends visitors from port 80
   to https, `reader.conf` needs that part now.
4. The site `miniflux.news.asm0dey.site` gets `return 302 https://news.asm0dey.site/;` as its only location. Not 301: browsers never forget that one, and you may want to go back.
5. Authelia: the same policy for `news.asm0dey.site`. Restart Authelia, `openresty -t`, `openresty -s reload`.
6. In Capy Reader: sign in again with `https://news.asm0dey.site`. What you read and starred is on the server.

**You should see:** Reader at `news.asm0dey.site`, and adding or removing a star works.

## 9. Going back

At any time: put the files of Nextflux and Miniflux back into openresty and reload. Both still run. What you read in Reader meanwhile is not in Miniflux.

## 10. Finish, after two weeks

1. Dump Miniflux's database with `pg_dump` and keep the file.
2. Stop Miniflux and Nextflux.
3. Revoke the token of step 2 only if you do not want updates: each new version needs it.
4. Copy `backups/` to another computer now and then: `docker compose cp reader:/data/backups .`
5. If you are happy: set the version `1.0.0` in `package.blood` and `compose.yaml`, and release it as in step 1.
