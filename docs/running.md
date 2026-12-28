# Running Reader

`mise run build` makes `build/reader`. `reader serve` runs the website and starts the three helpers it needs: `work`, which
checks feeds, `find`, which looks for the feeds of a new address, and `sync`, which serves phone apps on a port of its own. SIGTERM stops
all four, with exit code 0. Any other end has exit code 1.

On your own computer `mise run dev` is enough: everybody is the user `dev`, without a sign-in.

## In a container

`compose.yaml` runs all of it in one container, feed updates included, from an image of 33 MB: the hardened Alpaquita base of BellSoft without a shell, curl, and Reader.
It runs as user 10001 without capabilities, and only its volume can be written to. The website is on `127.0.0.1:8080` and phone sync on `127.0.0.1:8081` of the server.

- **Start:** `cp .env.example .env`, `chmod 600 .env`, fill it in, then `docker compose up -d --wait`.
- **Upgrade:** make a backup outside the container, change the version in `compose.yaml`, then `docker compose up -d --wait`. A new version changes the database by itself.
  The backup, named after the version you leave, so that a second upgrade on the same day does not replace it:
  `docker compose cp "reader:$(docker compose exec -T reader /app/reader backup)" before-0.1.0.db`
- **Go back to the version before:** change the version back. If Reader does not start and the log says that a newer version changed the database, go back to the
  backup too (see "Backups"). What was read since then is lost.
- **What a version number says:** the first number goes up when you must change something on the server, the second when there is something new, the third for fixes only.
- **Unhealthy** in `docker compose ps` means that the website, the database or the feed updates do not work. `docker compose logs reader` says more. Docker restarts Reader when it
  ends, not when it is unhealthy: `docker compose restart reader`.

`mise run image` builds the image `reader:dev` here, and `bash trials/container.sh` tries it.

### Making a release

1. Set the version in `package.blood` and in `compose.yaml`, and commit.
2. `git tag v0.1.0`, then `git push origin main v0.1.0`.

GitHub then tests everything, tries the image, and pushes that very image as `0.1.0`, `0.1` and `latest`, from version 1 on also as `1`. A tag that differs from `package.blood` or `compose.yaml` stops
at once. `v0.2.0-rc.1` is a candidate: it gets only its own tag. **A released migration must never change again**; a test holds their hashes.

## Settings

All settings are environment variables. A wrong one stops the start with a message.

| Name | Needed | Meaning |
|---|---|---|
| `READER_URL` | yes | Address of the site as browsers see it, such as `https://news.example`, without a path. Changes sent from any other site are refused. |
| `READER_DATA` | yes | Folder for the databases `reader.db` and `search.db`. |
| `READER_PROXY_SECRET` | yes | At least 32 characters, known only to Reader and the proxy. `openssl rand -hex 32` makes one. |
| `READER_SECRET_KEY` | yes | 64 hex digits, from `openssl rand -hex 32`. Encrypts the passwords of feeds and the API keys of Karakeep in the database. After a change they must be entered again. |
| `READER_LISTEN` | no, `127.0.0.1:8080` | IPv4 address and port. |
| `READER_SYNC_LISTEN` | no, `127.0.0.1:8081` | IPv4 address and port for phone apps. |
| `READER_STATIC` | no, `static` | Folder with the styles, script, font and icon. |
| `READER_LOGOUT_URL` | no | Where "Sign out" leads, such as `https://auth.example/logout`. Without it there is no such link. |
| `READER_ADMIN_GROUP` | no, `admins` | People in this Authelia group see the "People" page and may import from Miniflux. |
| `READER_PRIVATE_HOSTS` | no | Hosts inside your own network that may be read as feeds, separated by commas. All other private addresses are refused. |
| `READER_DEV_USER` | no | Signs everybody in as this user. Only for development, and only on `127.0.0.1`. |

## Behind a proxy and Authelia

Reader has no passwords for the website. It believes these headers, but only when `X-Reader-Proxy` holds the secret:

| Header | Meaning |
|---|---|
| `Remote-User` | Who it is. The first visit creates the account. |
| `Remote-Name` | Name shown in Settings. |
| `Remote-Groups` | Groups, separated by commas. |
| `X-Reader-Proxy` | The secret. |

**The proxy must set all four itself on every request**, so that nothing a visitor sends in them gets through. `proxy_set_header`
does that: it replaces the visitor's header, and leaves it out when the new value is empty.

### Authelia

This is for an Authelia that runs already and has a site of its own, here `https://auth.example.com`. If you have none yet, begin with
[Authelia's guide](https://www.authelia.com/integration/deployment/docker/). Then in its `configuration.yml`:

1. **The rule.** Add it to those you have. The first rule that fits decides, so it goes above any for `*.example.com`:

   ```yaml
   access_control:
     default_policy: deny
     rules:
       - domain: reader.example.com
         policy: two_factor          # or one_factor: the password alone
         subject: ["group:people"]   # only this group; without the line, everybody with an account
   ```

2. **The domain.** Reader must lie under a `domain` that is in `session.cookies` already. If your other sites end in the same domain, there is nothing to do:

   ```yaml
   session:
     cookies:
       - domain: example.com
         authelia_url: https://auth.example.com
   ```

3. **Groups.** Whoever is in `admins` may import from Miniflux and sees "People". `READER_ADMIN_GROUP` takes another name. With a file of users:

   ```yaml
   users:
     ann:                            # the name in Reader, and for signing in on a phone
       displayname: Ann
       groups: [people, admins]      # beside the password and email that are there
   ```

   With LDAP, set the groups there.
4. **Signing out.** In Reader's `.env`: `READER_LOGOUT_URL=https://auth.example.com/logout`.
5. Check the file, then restart Authelia:

   ```sh
   docker exec CONTAINER_OF_AUTHELIA authelia config validate --config /config/configuration.yml
   docker restart CONTAINER_OF_AUTHELIA
   ```

- Nothing is needed under `server.endpoints`: the address that the proxy asks, `/api/authz/auth-request`, is there by itself. If you list endpoints there, `auth-request` must be among them.
- Phones need no rule, because the proxy does not ask Authelia about them.
- A person's name must stay the same. Another name is another account in Reader.

### Nginx Proxy Manager

The rules are ready in `deploy/npm.conf`. `PROXY=npm bash trials/proxy/run.sh` tries exactly this file with a real NPM and a real Authelia.

1. NPM runs in a container, where `127.0.0.1` is NPM itself. So put Reader into its network. This shows the name of the network:

   ```sh
   docker inspect -f '{{range $name, $n := .NetworkSettings.Networks}}{{$name}} {{end}}' CONTAINER_OF_NPM
   ```

   Put `deploy/compose.override.yaml` beside `compose.yaml`, replace `PROXY_NETWORK` in it by that name, then `docker compose up -d --wait`.
   Docker Compose reads the file by itself, and upgrades leave it alone. If the name is `host`, leave this file out and write `127.0.0.1` for `reader` in `npm.conf`.
   If it is `bridge`, containers have no names there: first give NPM a network of its own.
2. In `npm.conf` replace `PROXY_SECRET`. If your other sites reach Authelia by another name than `authelia:9091`, replace that too.
3. In NPM add a proxy host:

   | Tab | Field | Value |
   |---|---|---|
   | Details | Domain Names | the host of `READER_URL` |
   | Details | Scheme, Forward Hostname, Forward Port | `http`, `reader`, `8080` |
   | Details | Cache Assets, Block Common Exploits | **off** |
   | Custom Locations | | leave empty |
   | SSL | SSL Certificate, Force SSL | your certificate, on |
   | Advanced | | all of `npm.conf` |

- "Cache Assets" sends styles and scripts past Authelia, and Reader refuses them. Custom locations go past Authelia as well.
- An access list of NPM does nothing here, because `npm.conf` brings its own `location /`.
- NPM keeps the secret in its database, so everybody who may edit this host in NPM can sign in to Reader as anybody.
- Use Authelia's name in the Docker network, not its public address: nginx does not check the certificate, and would believe whoever answers there.
- Do not add an Authelia rule with `bypass` for this site. Reader would answer "You are not signed in."

### openresty or nginx

The two files are ready in `deploy/`:

- **`deploy/reader.conf`** is the site. It needs `snippets/ssl.conf` and `snippets/authelia-location.conf` from
  [Authelia's nginx guide](https://www.authelia.com/integration/proxies/nginx/).
- **`deploy/reader-sync.conf`** goes to `snippets/reader-sync.conf`. Phone apps cannot show Authelia's page: they sign in with app passwords, on a port without the website.

Replace `news.example` and `PROXY_SECRET` in them. `trials/proxy/run.sh` tries exactly these files with a real openresty and a real Authelia.

- Keep all `proxy_set_header` lines in this one block. nginx ignores those of the outer block as soon as an inner one has its own.
- Both files then hold a secret, so only root should be able to read them.
- `client_max_body_size` belongs to the whole server. In `location /` alone, an upload of more than 1 MB ends with error 500, because the question to Authelia still has the smaller limit.
- If openresty runs in a container itself, `127.0.0.1` is that container. Then use `deploy/compose.override.yaml` as above, and `http://reader:8080` and `http://reader:8081`.
- Do not add an Authelia rule with `bypass` for this site. Reader would answer "You are not signed in."

## Phone apps

In Reader: Settings, "Reading and apps", "Create password". In Capy Reader: add an account of the type for a self-hosted Google Reader API, with
the address of the site, your user name, and that password.

- One password for each device, so that a lost phone can be revoked alone.
- Somebody whom you remove from Authelia can still sync until an admin removes the account under "People".

## Moving from Miniflux

1. In Miniflux: Settings, API Keys, create a key.
2. In Reader, as an admin: Settings, "Import and export". Enter the address of Miniflux and the key, then "Check Miniflux".
3. Read what Reader cannot follow, then import. It only reads from Miniflux. 6,000 articles took half a minute.
4. Delete the key in Miniflux.

A Miniflux in your own network must be in `READER_PRIVATE_HOSTS`. The key is kept in memory for the import and stored nowhere, so an import that
Reader's restart ends must be started again with the key. Nothing is added twice. Everybody can upload and download feeds as OPML, up to 1 MB and 5,000 feeds.

## Feeds with a password, and Karakeep

- **A feed that asks for a sign-in:** "Add subscription" shows fields for the user name and the password. Only the person who entered them sees
  its articles. Reader knows HTTP Basic, no login pages. Pictures that need the password do not show.
- **Karakeep:** make a key there under Settings, API Keys. In Reader: Settings, "Reading and apps", "Karakeep". The bookmark button, or the key
  `b`, sends the link of the open article and nothing else. A Karakeep in your own network must be in `READER_PRIVATE_HOSTS`.
- **`READER_SECRET_KEY` belongs into your password manager,** not next to a backup of `reader.db`: the database alone gives no password away, both together
  give all of them away. Without the key a backup still has feeds, articles and stars, but every feed password and Karakeep key must be entered again.

## Backups

Once a day `reader work` copies the database to `backups/reader-YYYY-MM-DD.db` in the data folder and checks the copy. Seven are kept. `reader backup` makes one now,
in place of today's, and prints its path. If one fails, the log has a line with `no backup`, and it is tried again after an hour.

**They are on the same disk as the database.** Copying them to another computer is up to you. So is the space: seven copies and one in the making.

To go back to a copy:

1. Stop Reader.
2. Delete `reader.db-wal`, `reader.db-shm`, `search.db`, `search.db-wal` and `search.db-shm` in the data folder.
3. Copy the backup over `reader.db`.
4. Start Reader. The search index is built again from the articles, which can take a few minutes.

In the container, which has no shell, for the backup of 27 December:

```sh
docker compose stop
docker run --rm -v reader_reader-data:/data --user 10001 alpine sh -c \
  'cd /data && rm -f reader.db-* search.db* && cp backups/reader-2026-12-27.db reader.db'
docker compose up -d --wait
```

For a backup outside the container, such as `before-0.1.0.db`, first `docker compose cp before-0.1.0.db reader:/data/backups/`, and use that name above.

## Is it well?

`http://127.0.0.1:8080/healthz` needs no sign-in. It answers 200 with the state of the database and the seconds since the feed
checker last reported, or 503 if the database does not answer or the checker is more than 30 minutes late.

Phone sync has no health page. `curl -i http://127.0.0.1:8081/reader/api/0/token` answers 403 when it runs, because the secret is missing.
