# Going live

A checklist for moving `news.example.com` and `miniflux.example.com` to Reader. Miniflux and Nextflux keep running until step 10, so you can stop or go back at any point.

Put your own domain for `example.com` everywhere, and your server for `SERVER`. Reader first gets a trial address, here `reader.example.com`; any name will do that has a DNS entry and a certificate.

## 1. Release

On your own computer, in this folder:

```sh
git tag v0.2.2
git push origin main v0.2.2
```

**You should see:** on GitHub under "Actions" the run "release" turns green, and the release `v0.2.2` appears. It takes about 4 minutes.

## 2. Start Reader on the server

Copy the files, from your own computer:

```sh
ssh SERVER mkdir -p reader
scp compose.yaml .env.example deploy/compose.override.yaml SERVER:reader/
```

Then on the server. The first command prints a password for Reader and its digest; keep both lines for a moment:

```sh
cd reader
umask 077
docker run --rm authelia/authelia:4.39 authelia crypto hash generate pbkdf2 --random --random.length 64
sed -e "s|^READER_URL=.*|READER_URL=https://reader.example.com|" \
    -e "s|^READER_OIDC_ISSUER=.*|READER_OIDC_ISSUER=https://auth.example.com|" \
    -e "s|^READER_ADMINS=.*|READER_ADMINS=group:admins|" \
    -e "s|^READER_LOGOUT_URL=.*|READER_LOGOUT_URL=https://auth.example.com/logout|" \
    -e "s|^READER_SECRET_KEY=.*|READER_SECRET_KEY=$(openssl rand -hex 32)|" .env.example > .env
nano .env                            # the "Random Password" as READER_OIDC_CLIENT_SECRET, READER_ALLOWED, hosts in your own network
docker compose -f compose.yaml up -d --wait     # without the network of NPM for now, that is step 3
```

**You should see:** `Container reader-reader-1 Healthy`. Put `READER_SECRET_KEY` from `.env` into your password manager now.

If port 8080 is taken, change the number after `127.0.0.1:` in `compose.yaml`. NPM does not use it.

## 3. Authelia and Nginx Proxy Manager

1. **Authelia:** add the client `reader` as in "Authelia" in [running.md](running.md#authelia), steps 2 to 4, with the "Digest" from above. Give it both addresses at once, the second is for step 8:

   ```yaml
           redirect_uris:
             - https://reader.example.com/signed-in
             - https://news.example.com/signed-in
   ```

   Put yourself into the group `admins`.
2. **The network.** Still in `reader` on the server, this lists your containers with their networks:

   ```sh
   docker ps --format '{{.Names}}: {{.Networks}}'
   ```

   Put the network of NPM for `NETWORK`:

   ```sh
   sed -i "s/PROXY_NETWORK/NETWORK/" compose.override.yaml
   docker compose up -d --wait
   ```

   If the network is called `host` or `bridge`, see "Nginx Proxy Manager" in `running.md` first.
3. **In NPM** "Add Proxy Host". **Details:** domain `reader.example.com`, scheme `http`, host `reader`, port `8080`. Leave "Cache Assets" and "Block Common Exploits" **off**.
   **SSL:** your certificate or a new one, and "Force SSL" on. Leave "Custom Locations" and "Advanced" empty. Save.

**You should see:** the host is "Online" in NPM. `https://reader.example.com` asks you to sign in at Authelia, then shows an empty Reader. In a private window
`https://reader.example.com/reader/api/0/token` says `Unauthorized`.

Error 502 means that NPM does not reach Reader: look at the network in `compose.override.yaml`. For everything else see "If signing in fails" in [running.md](running.md#if-signing-in-fails).

## 4. Import from Miniflux

1. In Miniflux: Settings, API Keys, create a key.
2. In Reader: Settings, "Import and export". Enter `https://miniflux.example.com` and the key, then "Check Miniflux".
3. Read what it says it cannot follow, then import.

If "Import and export" shows no Miniflux, you are no admin: check `READER_ADMINS` in `.env` and your groups in Authelia, then sign out and in again.

**You should see:** the same number of feeds, unread and starred articles as in Miniflux, give or take what came in meanwhile.

## 5. The phone

1. In Reader: Settings, "Reading and apps", "Create password".
2. In Capy Reader: add an account for a self-hosted Google Reader API with `https://reader.example.com`, your user name, which that page shows, and that password.
3. Try: sync, read an article, star one, add a feed, move it to another folder. Look at each in the browser as well.

This app was never tried on a real phone, only its sync code. So look closely here.

## 6. Speed

In your browser press F12, open "Network", and load `https://reader.example.com/all` a few times. Then click an article.

**You should see:** for the first line, under "Waiting" or "TTFB", less than 100 ms plus the way to your server (`ping reader.example.com`). If it takes longer, something is wrong.

## 7. Use both

For a few days, as you like. Then import once more as in step 4: it brings what is new, and nothing twice.

## 8. Switch

1. On the server in `reader`, a backup outside the container:
   `docker compose cp "reader:$(docker compose exec -T reader /app/reader backup)" before-switch.db`
2. In `.env`: `READER_URL=https://news.example.com`. Then `docker compose up -d --wait`.
3. In NPM, note what Nextflux's host has under "Advanced" and "SSL". Then change its domain to `nextflux.example.com`: NPM allows a domain only once, even when a host is disabled.
4. In Reader's host, change the domain to `news.example.com`, and under "SSL" choose the certificate for it.
5. In Miniflux's host, keep a copy of "Advanced", then put only this there: `location / { return 302 https://news.example.com/; }`. Not 301: browsers never forget that one,
   and you may want to go back. If "Advanced" of Nextflux's old host asked Authelia, that is gone now: Reader signs people in itself.
6. Sign in at `https://news.example.com`. In Capy Reader: sign in again with `https://news.example.com`. What you read and starred is on the server.

**You should see:** Reader at `news.example.com`, and adding or removing a star works.

## 9. Going back

At any time, in NPM: give Reader's host the domain `reader.example.com` again, Nextflux's host `news.example.com`, and Miniflux's host its old "Advanced". Set `READER_URL` back too. Both still run. What you read in Reader meanwhile is not in Miniflux.

## 10. Finish, after two weeks

1. Dump Miniflux's database with `pg_dump` and keep the file.
2. Stop Miniflux and Nextflux.
3. Copy `backups/` to another computer now and then: `docker compose cp reader:/data/backups .`
4. If you are happy: set the version `1.0.0` in `package.blood` and `compose.yaml`, and release it as in step 1.
