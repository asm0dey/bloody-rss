<p align="center"><img src="static/icon.svg" width="96" height="96" alt=""></p>
<h1 align="center">Reader</h1>
<p align="center">A Google Reader style RSS reader for your own server, written in <a href="https://github.com/anomalyco/blood">Blood</a>.</p>

![Three panes: folders and feeds, the list of articles, and an open article](docs/images/reader.png)

## What it does

- **Reading:** three panes on a big screen, one on a phone, light and dark. Keyboard shortcuts, folders, stars, search, and mark as read while scrolling.
- **Full articles** for feeds that publish only a summary, where the site allows it.
- **Phone apps** sync through the Google Reader protocol. Made for [Capy Reader](https://github.com/jocmp/capyreader).
- **Moving in:** import from Miniflux with folders, stars and read state, and OPML in both directions.
- **Also:** several people with separate feeds, feeds with a password, and saving articles to [Karakeep](https://karakeep.app).

It has no login page of its own: [Authelia](https://www.authelia.com) behind Nginx Proxy Manager or openresty signs people in. **Never put it on the internet without that.**

## Try it on your computer

You need Linux on x86-64, [mise](https://mise.jdx.dev), curl, Clang and lld.

```sh
mise install
mise run fetch
mise run dev
```

Open <http://localhost:8080>. Everybody is the user `dev` there, without a sign-in.

## Run it on a server

One small container runs the website, the phone sync and the feed updates, and makes a backup every day.

```sh
cp .env.example .env
chmod 600 .env          # fill it in, it explains itself
docker compose up -d --wait
```

- [docs/running.md](docs/running.md): settings, Nginx Proxy Manager or openresty with Authelia, phone apps, upgrades, backups
- [docs/going-live.md](docs/going-live.md): the whole move from Miniflux, step by step

## Keyboard

| Key | |
|---|---|
| `j` / `k` | Next, previous |
| `s` | Star |
| `m` | Read or unread |
| `v` | Open original |
| `b` | Save to Karakeep |
| `r` | Refresh |
| `Shift` + `A` | Mark all as read |
| `/` | Search |
| `?` | Show this list |

## Work on it

```sh
mise run check     # compiler and lint
mise run test
mise run image     # builds the image reader:dev
```

The `*.blood` files at the top are the program, each with its tests in `*_tests.blood`. `trials/` holds checks against real programs, with results in
[docs/trials.md](docs/trials.md). The [design](docs/superpowers/specs/2026-12-27-reader-design.md) says what Reader is meant to do, and what not.

Blood is still before version 1.0 and its cryptography is unaudited, so Reader leaves HTTPS to curl and openresty.

The font is [Figtree](static/figtree-OFL.txt), under the SIL Open Font License.
