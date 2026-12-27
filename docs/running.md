# Running Reader

`mise run build` makes `build/reader`. `reader serve` runs the website and starts the three helpers it needs: `work`, which
checks feeds, `find`, which looks for the feeds of a new address, and `sync`, which serves phone apps on a port of its own. SIGTERM stops
all four, with exit code 0. Any other end has exit code 1.

On your own computer `mise run dev` is enough: everybody is the user `dev`, without a sign-in.

## In a container

`compose.yaml` runs all of it in one container, feed updates included, from an image of 33 MB: the hardened Alpaquita base of BellSoft without a shell, curl, and Reader.
It runs as user 10001 without capabilities, and only its volume can be written to. The website is on `127.0.0.1:8080` and phone sync on `127.0.0.1:8081` of the server.

- **Start:** `cp .env.example .env`, `chmod 600 .env`, fill it in, then `docker compose up -d --wait`.
- **Upgrade:** `docker compose exec reader /app/reader backup`, change the version in `compose.yaml`, then `docker compose up -d --wait`. A new version changes the database by itself.
- **Go back to the version before:** change the version back. If Reader does not start and the log says that a newer version changed the database, go back to the
  backup too (see "Backups"). What was read since then is lost.
- **What a version number says:** the first number goes up when you must change something on the server, the second when there is something new, the third for fixes only.
- **Unhealthy** in `docker compose ps` means that the website, the database or the feed updates do not work. `docker compose logs reader` says more. Docker restarts Reader when it
  ends, not when it is unhealthy: `docker compose restart reader`.

`mise run image` builds the image `reader:dev` here, and `bash trials/container.sh` tries it.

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

## Behind openresty and Authelia

Reader has no passwords for the website. It believes these headers, but only when `X-Reader-Proxy` holds the secret:

| Header | Meaning |
|---|---|
| `Remote-User` | Who it is. The first visit creates the account. |
| `Remote-Name` | Name shown in Settings. |
| `Remote-Groups` | Groups, separated by commas. |
| `X-Reader-Proxy` | The secret. |

**The proxy must set all four itself on every request**, so that nothing a visitor sends in them gets through. `proxy_set_header`
does that: it replaces the visitor's header, and leaves it out when the new value is empty.

`authelia-location.conf` is the file from [Authelia's nginx guide](https://www.authelia.com/integration/proxies/nginx/).

```nginx
server {
    listen 443 ssl;
    server_name news.example;
    include snippets/ssl.conf;
    include snippets/authelia-location.conf;

    location / {
        auth_request /internal/authelia/authz;
        auth_request_set $user $upstream_http_remote_user;
        auth_request_set $name $upstream_http_remote_name;
        auth_request_set $groups $upstream_http_remote_groups;
        auth_request_set $redirection_url $upstream_http_location;
        error_page 401 =302 $redirection_url;

        proxy_set_header Host $host;
        proxy_set_header Remote-User $user;
        proxy_set_header Remote-Name $name;
        proxy_set_header Remote-Groups $groups;
        proxy_set_header X-Reader-Proxy "the value of READER_PROXY_SECRET";
        proxy_pass http://127.0.0.1:8080;
    }

    # Phone apps cannot show Authelia's page. They sign in with app passwords, on a port without the website.
    location = /accounts/ClientLogin {
        include snippets/reader-sync.conf;
    }
    location /reader/api/ {
        include snippets/reader-sync.conf;
    }
}
```

`snippets/reader-sync.conf`:

```nginx
auth_request off;
proxy_set_header Host $host;
proxy_set_header Remote-User "";
proxy_set_header Remote-Name "";
proxy_set_header Remote-Groups "";
proxy_set_header X-Reader-Proxy "the value of READER_PROXY_SECRET";
proxy_pass http://127.0.0.1:8081;
gzip on;
gzip_types application/json;
gzip_proxied any;
```

- Keep all `proxy_set_header` lines in this one block. nginx ignores those of the outer block as soon as an inner one has its own.
- Both files now hold a secret, so only root should be able to read them.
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

## Is it well?

`http://127.0.0.1:8080/healthz` needs no sign-in. It answers 200 with the state of the database and the seconds since the feed
checker last reported, or 503 if the database does not answer or the checker is more than 30 minutes late.

Phone sync has no health page. `curl -i http://127.0.0.1:8081/reader/api/0/token` answers 403 when it runs, because the secret is missing.
