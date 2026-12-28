# Running Reader

`mise run build` makes `build/reader`. `reader serve` runs the website and starts the two helpers it needs: `work`, which
checks feeds, and `find`, which looks for the feeds of a new address. SIGTERM stops
all three, with exit code 0. Any other end has exit code 1.

On your own computer `mise run dev` is enough: everybody is the user `dev`, without a sign-in.

## In a container

`compose.yaml` runs all of it in one container, feed updates included, from an image of 33 MB: the hardened Alpaquita base of BellSoft without a shell, curl, and Reader.
It runs as user 10001 without capabilities, and only its volume can be written to. The website, which phones use too, is on `127.0.0.1:8080` of the server.

- **Start:** `cp .env.example .env`, `chmod 600 .env`, fill it in, then `docker compose up -d --wait`.
- **Upgrade:** make a backup outside the container, change the version in `compose.yaml`, then `docker compose up -d --wait`. A new version changes the database by itself.
  The backup, named after the version you go to, so that a second upgrade on the same day does not replace it:
  `docker compose cp "reader:$(docker compose exec -T reader /app/reader backup)" before-0.2.0.db`
- **From 0.1 to 0.2** more is needed: see "From 0.1 to 0.2".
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
| `READER_SECRET_KEY` | yes | 64 hex digits, from `openssl rand -hex 32`. Encrypts the passwords of feeds and the API keys of Karakeep in the database, and sign-ins under way. After a change those passwords and keys must be entered again. |
| `READER_OIDC_ISSUER` | yes | The sign-in provider, such as `https://auth.example.com`, exactly as it calls itself. |
| `READER_OIDC_CLIENT_ID` | yes | From the provider. |
| `READER_OIDC_CLIENT_SECRET` | yes | From the provider. |
| `READER_ADMINS` | no | Who sees the "People" page, may import from Miniflux and has no limits: email addresses, or groups such as `group:admins`, separated by commas. |
| `READER_REGISTRATION` | no, `closed` | `open` lets everybody whom the provider knows create an account. |
| `READER_ALLOWED` | no | With closed registration: email addresses that may create an account, separated by commas. |
| `READER_MAX_FEEDS` | no | Most feeds for each person who is not an admin. |
| `READER_MAX_STARS` | no | Most stars for each person who is not an admin. |
| `READER_LISTEN` | no, `127.0.0.1:8080` | IPv4 address and port. |
| `READER_STATIC` | no, `static` | Folder with the styles, script, font and icon. |
| `READER_LOGOUT_URL` | no | Where "Sign out" leads in the end, such as `https://auth.example.com/logout`. Without it Reader shows a page of its own, and you stay signed in at the provider. |
| `READER_PRIVATE_HOSTS` | no | Hosts inside your own network that may be read as feeds, separated by commas. All other private addresses are refused. |
| `READER_DEV_USER` | no | Signs everybody in as this user. Only for development, and only on `127.0.0.1`. |

## Signing in

Reader keeps no passwords for the website. It asks an OpenID Connect provider who somebody is, so second factors and passkeys are the provider's job. Take one:

- **Authelia,** if you have it or want your own.
- **Google,** if you want to run nothing.
- **Another one** that fits "Other providers".

Each needs to know the one address to which it sends people back: `READER_URL` followed by `/signed-in`.

### Authelia

This is for an Authelia that runs already and has a site of its own, here `https://auth.example.com`. If you have none yet, begin with
[Authelia's guide](https://www.authelia.com/integration/deployment/docker/).

1. Make a password for Reader, in any folder:

   ```sh
   docker run --rm authelia/authelia:4.39 authelia crypto hash generate pbkdf2 --random --random.length 64
   ```

   "Random Password" goes into Reader's `.env` as `READER_OIDC_CLIENT_SECRET`. "Digest" goes into Authelia, below.
2. Make a key, unless your Authelia has `identity_providers` already. This also prints it with the spaces it needs below:

   ```sh
   openssl genrsa -out oidc.pem 2048
   sed 's/^/          /' oidc.pem
   ```

3. Add this to Authelia's `configuration.yml`. If it has `identity_providers` already, add only the part under `clients`:

   ```yaml
   identity_providers:
     oidc:
       hmac_secret: SOMETHING_RANDOM      # openssl rand -hex 32
       jwks:
         - key: |
   KEY
       clients:
         - client_id: reader
           client_name: Reader
           client_secret: 'DIGEST'
           redirect_uris:
             - https://reader.example.com/signed-in
           scopes: [openid, profile, email, groups]
           authorization_policy: two_factor     # or one_factor: the password alone
           consent_mode: implicit               # does not ask "Do you accept?" each time
           require_pkce: true
           pkce_challenge_method: S256
           token_endpoint_auth_method: client_secret_basic
   ```

   `KEY` is what `sed` printed, with its spaces. Then delete `oidc.pem`.
4. Check the file, then restart Authelia:

   ```sh
   docker exec CONTAINER_OF_AUTHELIA authelia config validate --config /config/configuration.yml
   docker restart CONTAINER_OF_AUTHELIA
   ```

5. In Reader's `.env`:

   ```sh
   READER_OIDC_ISSUER=https://auth.example.com
   READER_OIDC_CLIENT_ID=reader
   READER_ADMINS=group:admins
   READER_LOGOUT_URL=https://auth.example.com/logout
   ```

- **Who may come in:** with `READER_REGISTRATION=open` everybody with an account in Authelia. Otherwise the people in `READER_ALLOWED`, by the email address they have there.
- **Remove old rules.** Reader's site needs no entry under `access_control` any more. Those rules do not count here.
- Keep Authelia's database. It holds the fixed id by which Reader knows a person. If it is lost, see "Another provider".

### Google

Written from Google's documentation and its public description, not tried with a real account.

1. Open the [Google Cloud console](https://console.cloud.google.com/) and make a project.
2. Under "Google Auth Platform" fill in the name and your address, with the audience "External".
3. "Clients", "Create client", type "Web application". Under "Authorized redirect URIs" enter `https://reader.example.com/signed-in`.
4. Copy the client id and the client secret into Reader's `.env`:

   ```sh
   READER_OIDC_ISSUER=https://accounts.google.com
   READER_OIDC_CLIENT_ID=….apps.googleusercontent.com
   READER_OIDC_CLIENT_SECRET=…
   READER_ADMINS=you@gmail.com
   ```

5. Under "Audience" add the people as test users, or publish the app.

- **Leave the registration closed.** Open means everybody in the world with a Google account.
- Google has no groups and no user names. So admins are email addresses, and the user name on a phone is the email address.

### Other providers

A provider fits if it has OpenID Connect with a client secret sent as HTTP Basic, S256, and `https`. It must send people a name (`preferred_username`) or a confirmed address (`email` with
`email_verified`). Groups are optional. `READER_OIDC_ISSUER` is the `issuer` in `ISSUER/.well-known/openid-configuration`.

- **GitHub** does not fit: it has no OpenID Connect for signing people in. **GitLab.com** does.
- **Microsoft** confirms no addresses, so only open registration works, and admins only as groups. Its shared address for all tenants, `common`, does not work.

### Another provider

Reader knows people by the fixed id that the provider gives them. After a change of the provider everybody reads "The name … is taken in this Reader." This forgets the ids:

```sh
docker compose stop
docker run --rm -v reader_reader-data:/data --user 10001 python:3.14-alpine python3 -c \
  'import sqlite3; db = sqlite3.connect("/data/reader.db"); db.execute("UPDATE users SET sub = \"\""); db.commit()'
docker compose up -d --wait
```

**The next person who signs in with the name of an account gets it,** if they may have one. So close the registration before, keep only people whom you know in `READER_ALLOWED`, and open it again when all are back.

## Who may have an account

- **Closed,** the default: new accounts only for `READER_ALLOWED` and `READER_ADMINS`. Everybody else reads whom to ask.
- **Open:** set `READER_MAX_FEEDS` and `READER_MAX_STARS` as well. Otherwise a stranger can fill the disk.
- Who has an account keeps it, whatever you change here. **To shut somebody out,** remove the account under "People". With closed registration take the address off the list too, with open registration
  remove them at the provider first. Otherwise they can make a new one.
- Somebody whom you only remove at the provider is out of the website after at most seven days. Their phone still syncs until the account is removed.
- Who is above a new, lower limit keeps everything, but cannot add more.

After a change in `.env`: `docker compose up -d --wait`.

## Behind a proxy

Reader has no HTTPS, so a proxy is needed. It needs no rules: one site, one port. **If you had Authelia's rules for this site in the proxy, remove them.** Phone apps could not get past.

### Nginx Proxy Manager

1. NPM runs in a container, where `127.0.0.1` is NPM itself. So put Reader into its network. This shows the name of the network:

   ```sh
   docker inspect -f '{{range $name, $n := .NetworkSettings.Networks}}{{$name}} {{end}}' CONTAINER_OF_NPM
   ```

   Put `deploy/compose.override.yaml` beside `compose.yaml`, replace `PROXY_NETWORK` in it by that name, then `docker compose up -d --wait`.
   Docker Compose reads the file by itself, and upgrades leave it alone. If the name is `host`, leave this file out and write `127.0.0.1` for `reader` below.
   If it is `bridge`, containers have no names there: first give NPM a network of its own.
2. In NPM add a proxy host:

   | Tab | Field | Value |
   |---|---|---|
   | Details | Domain Names | the host of `READER_URL` |
   | Details | Scheme, Forward Hostname, Forward Port | `http`, `reader`, `8080` |
   | Details | Cache Assets, Block Common Exploits | **off** |
   | Details | Access List | Publicly Accessible |
   | Custom Locations, Advanced | | leave empty |
   | SSL | SSL Certificate, Force SSL | your certificate, on |

"Block Common Exploits" refuses some harmless addresses, such as searches for certain words. An access list would ask phones for a second password.

### openresty or nginx

```nginx
server {
    listen 443 ssl;
    listen [::]:443 ssl;
    server_name reader.example.com;
    ssl_certificate /path/to/fullchain.pem;
    ssl_certificate_key /path/to/privkey.pem;
    client_max_body_size 10m;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        gzip on;
        gzip_types application/json;
        gzip_proxied any;
    }
}
```

`gzip` makes the first sync of a phone six times smaller. If openresty runs in a container itself, use `deploy/compose.override.yaml` as above, and `http://reader:8080`.

`bash trials/proxy/run.sh` tries such a site with the real openresty and Authelia, `PROXY=npm bash trials/proxy/run.sh` with the real NPM.

### If signing in fails

`docker compose logs reader` says why in a line with `signing in`. It holds no secrets.

| You see | Look at |
|---|---|
| "The sign-in provider does not answer." | Can Reader reach it? `docker compose exec reader /usr/bin/curl -sS https://auth.example.com/.well-known/openid-configuration` |
| "The sign-in provider gave an answer that Reader cannot use." | The log. Often the client secret, or `READER_OIDC_ISSUER` is not exactly the provider's own name for itself. |
| The provider complains about `redirect_uri` | It must have exactly `READER_URL` followed by `/signed-in`. |
| "Registration is closed." | Add the address it names to `READER_ALLOWED`. |
| "This sign-in is no longer valid." | More than ten minutes passed, or cookies are off. |

## From 0.1 to 0.2

Reader no longer believes headers of the proxy, and needs one port instead of two. Accounts, feeds, stars and the passwords of phones stay.

1. Make a backup as in "Upgrade".
2. Set up the provider as in "Signing in", with the same user names as before: **the first person who signs in with the name of an old account gets it,** with all its feeds and passwords. With closed
   registration only admins and `READER_ALLOWED` can, so put the addresses of everybody who has an account there. With Google old accounts do not fit, because its names are email addresses: export your feeds as OPML before.
3. In `.env` remove `READER_PROXY_SECRET`, `READER_ADMIN_GROUP` and `READER_SYNC_LISTEN`, and add the new settings from `.env.example`.
4. Take the new `compose.yaml`, then `docker compose up -d --wait`.
5. In NPM empty "Advanced" of Reader's host. In openresty use the block above.
6. Sign in, and let everybody else do it. Then remove the accounts under "People" that nobody came back to. **Do this before you open the registration,** at the latest where people choose their own user names.

**Back to 0.1** needs more than the old version number: the backup, the old `compose.yaml` and `.env`, and the old text under "Advanced" in the proxy.

## Phone apps

In Reader: Settings, "Reading and apps", "Create password". In Capy Reader: add an account of the type for a self-hosted Google Reader API, with
the address of the site, your user name, and that password.

- One password for each device, so that a lost phone can be revoked alone.
- The user name is the one that this page of Reader shows. With Google it is an email address.
- Somebody whom you remove at the sign-in provider can still sync until an admin removes the account under "People".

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

For a backup outside the container, such as `before-0.2.0.db`, first `docker compose cp before-0.2.0.db reader:/data/backups/`, and use that name above.

## Is it well?

`http://127.0.0.1:8080/healthz` needs no sign-in. It answers 200 with the state of the database and the seconds since the feed
checker last reported, or 503 if the database does not answer or the checker is more than 30 minutes late.

Phone sync answers too when `curl -i http://127.0.0.1:8080/reader/api/0/token` says 401, because the password is missing.
