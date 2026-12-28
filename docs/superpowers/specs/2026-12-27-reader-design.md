# Reader: design

**Since 0.2.0** people sign in through OpenID Connect, and phones use the port of the website: [2026-12-28-openid-sign-in-design.md](2026-12-28-openid-sign-in-design.md). It replaces everything here about
Authelia's headers, the proxy secret, the admin group, `reader sync` and the second port.

Status: approved by the owner on 2026-12-27.

Lines marked **(call)** are choices made by Claude, not stated by the owner. Change any of them.

## Intent

A Google Reader style RSS reader written in Blood, with a modern web interface. It replaces two
running sites: `news.example.com` (Nextflux) and `miniflux.example.com` (Miniflux). There is
no Miniflux behind it. Miniflux is a source of ideas; none of its code is ported.

The owner is the first user. More users may come, so accounts exist from the first version.

**It works when** the owner has moved their Miniflux data over, reads daily at `news.example.com`
on desktop, phone and in Capy Reader, and has switched the other two services off.

## Goals

- Three-pane desktop reading and one-pane phone reading, as in the approved mockups.
- Fast skimming: keyboard shortcuts, mark all as read, mark as read on scroll.
- Several accounts with separate subscriptions and separate read and star state.
- Import from Miniflux with folders, stars and read state. OPML import and export.
- Phone apps can sync. Capy Reader on Android is the one that must work.
- Sign-in through Authelia.
- Full articles for feeds that publish only summaries, where the site allows it.
- One bad feed never affects the site or another feed.

## Not in the first version

- The Fever and Miniflux sync protocols. Google Reader's is enough for Capy Reader. **(call)**
- Its own passwords, login page, invites or OpenID Connect. Authelia does this job. **(call)**
- Feeds that need a cookie or custom User-Agent. The Miniflux import lists any it finds. **(call)**
- Per-site scraping rules, filter and rewrite rules, sharing to other services than Karakeep, AI features. **(call)**
- Offline reading and push notifications: ruled out by the owner.
- Podcasts: ruled out for version 1 by the owner, undecided for later. There is no audio player.
- An image proxy: ruled out by the owner. Images load straight from their sites.

## Would make it a failure

- A feed can run script in a reader's session, or make the server call hosts on its own network.
- Read state or stars get lost.
- It feels slower than Nextflux.

## Constraints

- Blood 0.0.25, pinned in `mise.toml` and in the package. Blood is pre-alpha: no backward
  compatibility before 1.0, and its cryptography is unaudited.
- A runtime trap in a request handler exits the whole server (status 101). Handlers and parsers
  use recoverable operations (`get_view`, `checked_add`, `parse_*`) on any outside data.
- Blood's HTTPS client speaks TLS 1.3 only and is unaudited, so it is not used.
- Blood decodes HTML entities but has no HTML parser or sanitiser. This project writes one.
- openresty already fronts both sites and keeps handling public HTTPS. Authelia is the login.

## Approaches

1. **Blood-rendered pages plus a small script. Chosen by the owner.** One binary, almost all Blood,
   no frontend build. App-like extras such as offline reading cost more.
2. **Blood JSON API plus a TypeScript app.** Smoothest interaction, but two codebases and much of
   the work leaves Blood.
3. **Blood compiled to WebAssembly.** Blood's UI library is made for app interfaces, not
   arbitrary article HTML, and is the least proven.

## Shape

One binary with these subcommands:

| Command | Job |
|---|---|
| `reader serve` | Web server. Starts and supervises `work`, `find` and `sync`. |
| `reader work` | Worker: picks due feeds, fetches, parses, sanitises, stores. |
| `reader find` | Looks for feeds at the addresses that users type, so that they never wait for a refresh round. |
| `reader sync` | Phone app sync, on its own port. It has no pages and knows nothing of Authelia. |
| `reader parse` | Reads one fetched feed or article page on stdin, writes sanitised results as JSON on stdout. |

`work` runs `reader parse` once per changed feed or article page, with a time limit. A trap there loses one refresh of
one feed: `work` records the error on that feed and continues. If `work`, `find` or `sync` exits, `serve`
restarts it with a growing delay. Blood's server answers one request at a time, so a request never contacts another site, and phones have
a process of their own: "add a feed" makes a phone wait for up to 20 seconds. All processes share one SQLite file in WAL mode, opened as trusted.
The search index is a second SQLite file that only `work` writes, because Blood merges the index in one step
that held the write lock for seconds. After a crash `work` indexes whatever is missing.

Namespaces: `store` (all SQL), `feed` (RSS, Atom, RDF, JSON Feed, dates, encodings), `clean` (the
sanitiser), `extract` (full articles), `fetch` (curl and address rules), `web` (routes, pages), `sync` (Google Reader protocol), `account`, `opml`, `miniflux` (its API), `import`. Each reaches the outside world only through Blood services, so tests swap in fakes.

## Data

- `users`: Authelia username, display name, preferences.
- `app_passwords`: user, name, hash, last used.
- `feeds`: one row per feed address, shared by all users, and one more for each user who follows it with a password. Address, owner, encrypted login, site link, title, ETag,
  Last-Modified, next check, last check, last update, error count, last error.
- `entries`: one row per article, shared. Feed, unique key within the feed, link, title, author,
  published time, snippet, first image, audio address, reading time.
- `entry_body`: entry, sanitised HTML. Its own table, so that lists and searches do not read article text.
- `folders`: per user. `subscriptions`: user, feed, folder, own title, read-before date, full-article switch.
- `entry_full`: entry, sanitised full article, or why it could not be fetched. Shared by all users.
- `unread`: user, entry, feed, published. One row for each unread article; no row means read. A new article gets a
  row for each subscriber, unless it was published before the subscription's read-before date. Working it out from
  read marks took 300 ms for the counts at 100,000 articles; with this table they take 1.2 ms.
- `starred`: user, entry, published.
- `imports`: imports from Miniflux with their state and numbers, never the API key.
- `karakeep`: user, address, encrypted API key. `saved`: which articles a user sent there, and what became of it.
- `lookups`: an address that a user typed under "Add subscription", and the feeds found there. Deleted after a day.
- `entry_search`, in its own file: full-text index over title and plain text.

Rules:

- An entry's key is its GUID or Atom id, else its link, else a hash of title and content. A changed
  article updates its row and does not become unread again. **(call)**
- When a user subscribes to a feed that already has entries, the newest 20 start unread and the
  rest start read. **(call)**
- Entries are deleted 90 days after they were found missing from the feed, unless any user starred them
  or they are unread for someone. Unread entries are deleted after 180 days. **(call)**
  An entry that is still in the feed's latest version is never deleted, or it would come back as unread.
- A feed with no subscribers stops being fetched and is deleted after 30 days, unless someone
  starred one of its entries. **(call)**
- Bulk work (mark all as read, cleanup, unread counts) is one set-based statement, never a loop.
- Mark all as read covers the whole current view, up to the highest entry id that existed when the page
  loaded. Articles that arrive later stay unread. This holds in both sort orders.
- Schema changes are numbered migrations run at startup, before serving.

## Fetching

Ideas taken from Miniflux: conditional requests, polite scheduling, back-off.

- `curl` runs as a child process with arguments passed directly, never through a shell. Limits:
  30 seconds, 10 MB, `http` and `https` only.
- Before each request the host is resolved, and any address that is private, loopback, link-local
  or otherwise not public is refused, unless the host is on the configured private list. The checked address is pinned for that request, so a second DNS answer
  cannot redirect it. Redirects are followed by our code, at most 5, with the same check each time.
- Sends ETag and Last-Modified. A 304 only updates the schedule.
- Next check: every 60 minutes by default, or later if the feed's TTL, Cache-Control or Retry-After
  says so, at most 24 hours. Failures double the delay up to 24 hours. **(call)**
- At most 8 fetches at once and 1 per host. **(call)**
- The refresh button makes the user's feeds due now, but no feed more often than every 5 minutes. **(call)**
- Encodings: UTF-8, UTF-16, Windows-1251, Windows-1252, ISO-8859-1, KOI8-R. Others show a feed error. **(call)**
- Adding a site address looks for feed links in the page, then tries common paths such as `/feed`.

## Full articles

- **Experimental in the first version** (see "Try first").
- Each subscription has a "Fetch full articles" switch, off by default, and each article has a "Full article" button.
- With the switch on, the worker fetches new articles' pages before the articles appear for that user, so Capy Reader
  gets the full text too. If the page is slow or fails, the article appears with the feed's own text. At most 20 pages and 60 seconds for
  each feed and round; the articles beyond that appear with the feed's text.
- The button stands next to the reading time. It says "Getting the full article…", then the full text appears and the button becomes
  "Feed's own text". On a failure the reason and "Open original" appear. With the switch on, the full text shows at once.
- Pages go through the same address checks, limits and per-host pacing as feeds, then the same sanitiser.
- The main text is found by scoring: text length, link density, headings and tag names, as Readability does.
  A result shorter than the feed's own text is discarded.
- Turning the switch on affects new articles only. Older ones use the button. **(call)**
- It cannot work for paywalled pages, pages that block automated visitors, or pages built entirely by JavaScript.
  The article then says so and links to the original.
- Tests: saved pages of varied layouts with the expected start, end and unwanted parts.

## Sanitising

The highest-risk part, with the most tests.

- A tokenizer plus an allowlist. Output is rebuilt from allowed tags and attributes; nothing is
  copied through as raw text. Unknown tags are dropped and their text kept; `script`, `style`,
  `svg`, `math`, `form` and similar lose their content too.
- Links allow `http`, `https` and `mailto`, open in a new tab and get `rel="noopener noreferrer"`.
  Relative links resolve against the article address.
- Images allow `https`, and `http` is rewritten to `https`. They load lazily and send no referrer.
  Tracking pixels (1 by 1) are dropped. Video embeds become a link to the video. **(call)**
- Audio attached to an article is shown as a plain link to the file. **(call)**
- Second barrier: a Content-Security-Policy that allows scripts only from this site, with no inline script.
- Tests: known XSS cases, property tests with random input (output contains only allowed tags; cleaning
  twice equals cleaning once), and fuzzing.

## Accounts and security

*Replaced since 0.2.0, from here to the app passwords.*

- **Sign-in:** openresty asks Authelia about each request and passes on `Remote-User`, `Remote-Name` and
  `Remote-Groups`. The app has no login page and no session of its own.
- **Proof of proxy:** those headers are unsigned, so anything that can reach the container could forge them. openresty
  also sends a secret header, compared in constant time. Without it every request except `/healthz` is
  refused, and the app will not start without a secret set.
- **Accounts:** the first visit creates one. Authelia decides who may visit. Members of a configured group are
  admins. "Sign out" goes to Authelia's logout page. **(call)**
- **Capy Reader** cannot show Authelia's page, so openresty sends exactly `/accounts/ClientLogin` and
  `/reader/api/` without asking Authelia, and to the port of `reader sync`. That process ignores `Remote-User`, requires an
  app password, and has no website, so a mistake with paths cannot open one. The project documents the openresty snippet.
- App passwords are long random strings made by the app and stored hashed. Someone removed from Authelia keeps app
  access until an admin removes the account here, which deletes its app passwords. **(call)**
- Local development uses a flag that sets a fixed user and only listens on this machine.
- Every changing request is a POST with a matching `Origin`. Others are refused. A GET never changes state.
  Sync calls are the exception to the `Origin` check: they never accept Authelia's identity, only an app password.
- Attempts are not limited. An app password has 100 random bits, and a limit would let strangers lock a phone out.
- Every query for user data takes the user id. Tests cover one user trying to reach another's data.

## Interface

`docs/design/` holds the approved look: `Panes`, `PhoneList`, `PhoneArticle`, `AddFeed`, `Search`, `PhoneSearch`,
`FeedProblem`, `Settings`, `Feeds`, `Import`, `People`. All were approved by the owner on 2026-12-27. They are
references for layout, colour, spacing and wording. Feeds and articles in them are samples.

- **Desktop:** feeds, article list, article sheet. Each pane scrolls on its own.
- **Phone, below 760px:** one pane at a time, and the browser's Back button moves between them. **(call)**
- **Between:** the feed pane collapses behind a button. **(call)**
- **Theme:** follows the system until the user picks light or dark.
- **List:** Starred, Unread, All. Newest first, with an oldest-first setting. 50 at a time, more on scroll. **(call)**
- **Opening an article marks it read.** The script sends that as a POST. Without the script, the article
  page has a "Mark as read" button. **(call)**
- **Search:** a visible search button in the list header on desktop and phone. It searches the current view,
  with a link to search everything. **(call)**
- **Unread view:** an article you just read stays in place until you change view.
  On the left it lists only feeds and folders with unread articles, and the one that is open.
- **Mark as read on scroll:** a setting, off by default. **(call)**
- **Addresses:** every feed, folder, view and article has its own URL and works when opened directly.
- **Shortcuts:** `j`/`k` next/previous, `s` star, `m` read/unread, `v` open original, `r` refresh,
  `Shift+A` mark all as read, `/` search, `?` help. Ignored while typing.
- **Script:** one plain JavaScript file with no dependencies. It fetches HTML fragments from the same routes
  and swaps the pane. If a change fails to save, the screen goes back and says so. Reading, starring and
  subscribing also work without the script. **(call)**
- **Feed problems:** a failing feed shows a mark in the sidebar, the reason and a retry button.
- **Accessibility:** WCAG AA contrast, visible focus, labels on icon buttons, reduced motion respected.
- **Settings:** a link at the bottom of the feed pane. The theme choice lives there, not in the feed pane.
- **Unsubscribing** takes a feed's articles out of the lists, but articles the user starred stay in Starred.
- **Feed marks:** a coloured letter, as in the approved screens. The first version fetches no site icons. **(call)**
- **Times** are sent in UTC and the script shows them in the reader's own time zone. **(call)**
- **Font:** Figtree, served by the app, so no request goes to Google.
- **Language:** English only. Articles keep their own language. **(call)**

## Phone app sync

The Google Reader protocol, as Capy Reader uses it (checked in its source on 2026-12-27; its account type is
the generic "reader" one). Capy is GPL-3.0: we read it to learn the calls and copy no code.

- **Sign in:** `accounts/ClientLogin` and `reader/api/0/token`. The user creates a named app password in
  settings, shown once and revocable, so an app never holds the Authelia password. **(call)** Capy signs in once and never renews
  what it got, so that is the app password itself and does not expire. Revoking it ends the access at once.
- **Read:** `subscription/list`, `tag/list`, `stream/items/ids`, `stream/items/contents`.
- **Change:** `edit-tag` (read and starred), `subscription/quickadd`, `subscription/edit`, `rename-tag`,
  `disable-tag`.
- Folders are labels. Deleting a folder moves its feeds out and never unsubscribes them.
- `stream/items/ids` handles 10,000 ids per call, with continuation, "since" and "exclude read".
- Item ids are the entry's number and never change or get reused.
- Sync uses the same `store` functions as the website, so both always agree. Only starred articles of feeds that the user left stay on the
  website: Capy would count them and never show them.
- Tests: recorded request shapes for each call, then a real Capy Reader against a test server: sign in, sync,
  read, star, add and move a feed.

## Feeds with a password, and Karakeep

Asked for by the owner after part 5.

**Feeds with a password** (HTTP Basic):

- When a site asks for a sign-in, "Add subscription" shows fields for user name and password in the same form. "Feeds and folders" has a
  button to change them. The stored password is never shown.
- Such a feed is a copy for one user, with its own articles. Nobody else here can read it, even with the same address.
- The login goes only to the origin (scheme, host, port) it was entered for, also for full articles, and never to another one after a redirect.
- An `http` address works, with a warning. Phones sync such feeds but cannot add them.
- Unsubscribing deletes the login at once. The Miniflux import brings these feeds with their logins. OPML files never hold them.

**Karakeep:**

- Each user can connect one Karakeep with its address and an API key. Connecting checks both.
- An article then has a bookmark button next to the star, with the key `b`. It sends the link and nothing else, and says whether that worked.
- No tags, and no saving by itself when an article gets a star.

**Stored secrets:** encrypted with AES-256-GCM from Blood's standard library, tied to their user and origin, with the id of the key next to each. The key is a
setting outside the database. The owner's usual choice, Google Tink, has no version for Blood. After a change of the key, users enter their passwords again.

## Moving from Miniflux

1. The user enters the Miniflux address and an API key. The key is used for the import and never stored.
2. First it lists feeds that Reader cannot handle yet, such as those with a cookie or custom filter rules.
   Then it brings folders, feeds, the full-article switch (Miniflux's "crawler"), and all starred, unread and read articles that Miniflux still has. A
   feed that Reader cannot handle still brings its starred articles. The read-before date of each imported subscription is the time of
   Miniflux's last check of that feed, so what Miniflux has not seen is unread and older articles from the first fetch are not. For a feed that
   Miniflux currently fails to read, it is the date of its newest article there.
   Progress has two steps, "Folders and feeds" and "Articles". It can be run again without duplicates, and never undoes what the user did in
   Reader since then. The one exception: a feed that the user left in Reader comes back.
3. Capy Reader gets a new account pointing at Reader.
4. Both systems run side by side. When the owner is satisfied, openresty points
   `news.example.com` at Reader, and the Miniflux address is redirected or removed. The owner does this step.

Only an admin may import from Miniflux, because imported article text is visible to every subscriber of that
feed. Other users import OPML, which only adds feeds. **(call)**

A setting lists private hosts that feeds may use, for services such as a self-hosted RSS-Bridge. It is empty by
default. **(call)**

## Running it

- One Linux x86-64 container on BellSoft's hardened Alpaquita (distroless, glibc), started by a compose file that runs website, phone sync and feed updates
  together. Semantic versions from 0.1.0. Tested in CI, and the very image that was tried is published to GHCR. The first
  trial run checks that the server's CPU can run it. **(call)**
- One data volume. Runs as a non-root user and contains `curl` and CA certificates. **(call)**
- Settings by environment: listen address, public URL, data path, proxy secret, key for stored secrets, admin group, Authelia logout URL,
  allowed private hosts.
- `/healthz` reports the server, the database and the age of the last worker run.
- Backup: a daily consistent copy of the database, 7 kept, in the data volume. Blood's SQLite has no online backup,
  so the copy is made while holding the write lock, then opened and checked. The search index is rebuilt, not backed up. **(call)**
  The write-ahead log is copied after the main file, so a checkpoint during the copy does no harm: 26 of 26 copies under load were intact.
- A version refuses to start on a database that a newer version changed.
- Logs go to stderr and never contain passwords, tokens or API keys.
- `mise` tasks for check, test, build and run, and a `renovate.json` that also covers the Blood pins, as in `wp`.

## Speed targets **(call)**

With 300 feeds and 100,000 articles on the server: list and article responses under 100 ms at the server,
and first page under 100 KB before images. Measured with generated data before launch.

## Testing

- Parsers: small fixture files per format, including broken ones. Sanitiser: as above.
- `store`: against in-memory SQLite. `fetch`: against a fake process service and a fake resolver.
- Web: requests through the in-process loopback client, including access between users, forged identity headers and
  sync paths sent with `Remote-User`.
- One end-to-end run in a browser through a proxy that sets the headers: open, add a feed from a local test server, read, star, search.

## Try first

These could change the design, so the plan starts with them:

1. Two processes (`serve` and `work`) writing one database through Blood's own SQLite.
2. Full-text search at 100,000 articles, including non-English text.
3. Full-article extraction on 30 real pages from the owner's kinds of feeds.
4. Running curl as a child with a pinned address, and `reader parse` surviving a deliberate trap.

Results, with numbers in `docs/trials.md`:

1. **Passed.** Both processes write the same database, opened as trusted.
2. **Passed**, once the search index had its own file and article text its own table.
3. **Failed.** 9 of 18 unseen pages were clean, though 16 contained the whole article. So the switch and the
   button ship marked as experimental, and the switch is off for every feed until its user turns it on.
4. **Passed.**

## Left to the builder

Table details and indexes, route names, module layout inside each namespace, icon drawing,
exact wording, container base image, and the order of work after "Try first".
