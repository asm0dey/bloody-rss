# Feeds with a password, and Karakeep: Implementation Plan (part 5b)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner follows feeds that need a user name and password, and saves the link of an article to their own Karakeep with one key.

**Architecture:** A feed with a password is a row of its own in `feeds`, owned by one user; all other feeds stay shared. Passwords and the Karakeep key are stored encrypted with
AES-GCM, and the key for that is an environment setting. The website still contacts no other site: `reader find` checks sign-ins and talks to Karakeep, `reader work` fetches the feeds.

**Tech Stack:** Blood 0.0.25 (`std.crypto.aes_gcm_seal`, `std.crypto.sha256`, `std.sys.Random`), curl, a little JavaScript.

**Spec:** `docs/superpowers/specs/2026-12-27-reader-design.md`, part "Feeds with a password, and Karakeep". Boards: `docs/design/{FeedPassword,FeedLogin,KarakeepOff,KarakeepOn,SaveArticle,SaveFailed}.dc.html`.
API: Karakeep's documentation (`GET /api/v1/users/me`, `POST /api/v1/bookmarks`), read on 2026-12-27. No Karakeep code is copied.

## Changes to the design, for approval

1. **A new setting that Reader needs to start:** `READER_SECRET_KEY`, 64 hex digits from `openssl rand -hex 32`. If it is lost or changed, the feeds and articles stay, but every feed password and Karakeep key must be entered again.
2. **A warning for unencrypted addresses.** For an `http://` feed the sign-in form also says: "This address is not encrypted. Others on the way could read the password." It still works.
3. **Full articles use the password too,** but only for pages on the feed's own site. Pictures behind a password do not show, because the browser loads them itself.
4. **Phones cannot add such a feed.** Capy Reader gets the answer "This feed needs a user name and password. Add it on the website." Afterwards it syncs like any other feed.
5. **Unsubscribing deletes the password at once.** Following the feed again asks for it again.

## Global Constraints

- A feed password, its user name and the Karakeep key are never in a log, an address, a process list, an OPML file or a page. The one exception: the user name is filled in for its own user. In the database they are only encrypted, also in `lookups`.
- They go to curl through stdin, and only to the origin (scheme, host and port) they were entered for. A redirect to any other origin gets no secret.
- Programs that Reader starts through `reader.child.Runner` get no `READER_*` variables.
- A private feed is visible to its owner only: by address, by id, in search, on phones and in starred articles.
- Requests to other sites run in `find`, `work` or `import`, never in `serve` or `sync`, and use the address checks of `reader.fetch`. A Karakeep on a private address needs `READER_PRIVATE_HOSTS`.
- Bulk work is one set-based statement. Every query for user data takes the user id. Migration 1 is still edited in place: nobody runs Reader yet.
- Wording exactly as on the boards. Light and dark; 390, 800 and 1360 px. Everything works without JavaScript.
- Left out: cookies, own User-Agent, browser sign-in, Digest sign-in, tags, saving on star.

## Review Focus

1. **Two people follow the same address,** one with a password and one without, or both with different passwords: nobody sees the other's articles, stars, errors or search results. (Task 3)
2. **A protected site redirects** to another host, from https to http, or to another port: the password stays behind. (Task 2)
3. **Somebody types or imports `https://user:password@host/feed`:** it works like the form, and the password is in no table in readable form and in no log. (Tasks 5, 6)
4. **Karakeep hangs, is gone, or was replaced by another site:** the article says so within 60 seconds, the rest of Reader stays quick, and a second try saves once. (Task 8)
5. **`READER_SECRET_KEY` was changed:** Reader starts, open feeds work, and each protected feed and Karakeep say what to do. (Tasks 1, 4, 8)

## Files

| File | Job |
|---|---|
| `secret.blood` (new) | Encrypt and decrypt what is stored |
| `fetch.blood`, `child.blood` | Sign-in for one origin; `POST`; clean environment for children |
| `store.blood` | `feeds.owner`, `feeds.login`, `lookups.login`, `lookups.asks`, tables `karakeep` and `saved`; `feed_row` |
| `library.blood`, `account.blood`, `sync.blood` | The right copy of a feed for each user; delete secrets |
| `find.blood`, `work.blood` | Use the login; ask for one; Karakeep jobs |
| `karakeep.blood` (new) | Karakeep's API, the connection and the saved articles |
| `miniflux.blood`, `import.blood` | Bring feeds with their passwords |
| `web.blood`, `page.blood`, `static/*` | Sign-in form, "Password", section "Karakeep", bookmark button |
| `trials/*`, `docs/*` | Real curl, browser, Miniflux and Karakeep trials; settings |

---

### Task 1: Encrypted secrets

**Files:** Create `secret.blood`, `secret_tests.blood`. Modify `work.blood`, `child.blood`, `mise.toml`, `trials/site.sh`, `trials/miniflux/run.sh`, `docs/running.md`, tests that build `work.Settings`.

**Interfaces, produces:**
- `secret.Key { id: str, bytes: Vec<u8> }`; `secret.key(hex: str) -> Option<Key>`: 64 hex digits; `id` is the first 8 hex digits of the key's SHA-256
- `secret.seal(key: Key, place: str, plain: str) -> str needs { std.sys.Random } fails { std.os.Errno }`: `ID.` and base64url of nonce (12 random bytes) and sealed text; `place` is the AAD
- `secret.open(key: Key, place: str, sealed: str) -> Option<str>`
- `secret.Login { user: str, password: str }` (std.Json); `secret.seal_login(key, user: i64, origin: str, login) -> str` and `secret.open_login(key, user: i64, origin: str, sealed) -> Option<Login>`, with place `feed USER ORIGIN`
- `work.Settings.key: secret.Key`

- [ ] **Step 1: Failing tests, secrets:** open(seal(x)) is x, also for an empty text and "пароль 😀"; sealing twice gives two texts; another key, another user, another origin, one changed character, a cut text and "" all give `.None`; the sealed text does not contain the plain one.
- [ ] **Step 2: Failing tests, settings:** without `READER_SECRET_KEY`, with 63 digits and with a letter `g` the message is "READER_SECRET_KEY must have 64 hex digits, such as from: openssl rand -hex 32" and does not contain the value.
- [ ] **Step 3: Failing test, children:** `Runner.Live` runs `env` while `READER_SECRET_KEY` is set: the output has `PATH` and no line that starts with `READER_`.
- [ ] **Step 4:** `blood test reader.secret reader.work reader.child`. Expected: does not compile.
- [ ] **Step 5: Implement.** `Command.env` takes the inherited variables without `READER_*`. The processes that `serve` starts keep theirs.
- [ ] **Step 6:** `bash .superpowers/sdd/check.sh`. Expected: all pass. **Commit** `feat: encrypted secrets`

### Task 2: Fetch with a sign-in, and send

**Files:** Modify `fetch.blood`, `fetch_tests.blood`, `miniflux.blood`.

**Interfaces:**
- Consumes: `secret.Login`
- Produces: `fetch.origin(url: str) -> str`: `https://host:443`, always with the port, or ""; `fetch.Pass { origin: str, header: str }`; `fetch.basic(origin: str, login: Login) -> Pass`
- `fetch.fetch(url, etag, last_modified, private_hosts, pass: Option<Pass> = .None)`: the header goes with each step whose origin equals `pass.origin`
- `fetch.post(url: str, header: str, json: str, private_hosts: [str]) -> Result<Response, FetchFailure>`: no redirects
- `fetch.base(typed: str) -> Option<str>`, moved from `miniflux.blood`

- [ ] **Step 1: Failing tests, sign-in:** user `Aladdin` and password `open sesame` give `Authorization: Basic QWxhZGRpbjpvcGVuIHNlc2FtZQ==` on stdin and not in the arguments; a redirect on the same origin gets the header; a redirect to another host, to `http` and to another port does not;
  back on the first origin it is sent again; a first address on another origin than the pass gets none.
- [ ] **Step 2: Failing tests, post:** arguments hold `--config -` and neither header nor body; stdin is `header = "…"` and `data-raw = "…"` with `\` and `"` escaped; a header with a line break is refused as `.BadUrl` without starting curl; a 302 comes back as the answer.
- [ ] **Step 3:** `blood test reader.fetch`. Expected: does not compile. Implement. Tried already: curl 8.24 reads header and body from `--config -`.
- [ ] **Step 4:** Tests pass. **Commit** `feat: fetch with a sign-in`

### Task 3: A copy of a feed for one user

**Files:** Modify `store.blood`, `library.blood`, `account.blood`, `import.blood`, `sync.blood`, tests.

**Interfaces, produces:**
- `feeds.owner INTEGER DEFAULT 0` (0: shared; a user id: private; NULL: its user is gone), `feeds.login TEXT NOT NULL DEFAULT ''`, `UNIQUE(url, owner)`
- `store.feed_row(mut tx: sql.Tx, user: i64, url: str, title: str, login: str) -> i64`: with a login the user's private row, which gets that login; without one the user's private row if it has a login, otherwise the shared row. Makes the row if needed
- `library.feed_at(user: i64, url: str) -> Option<i64>`: the same choice, makes nothing
- `library.subscribe(user, url, folder, now, title = "", login = "") -> i64`; with a login it also ends the user's subscription to the shared copy
- `library.set_login(user: i64, feed: i64, login: str, now: i64) -> bool`: false unless the user owns and follows it; makes the feed due
- `Shelf.private: i64`, `Shelf.login: str`; `store.Due.owner: i64`, `store.Due.login: str`

- [ ] **Step 1: Failing tests, privacy:** users 1 and 2 follow one address with a password and user 3 without: three rows; each sees only the own articles in lists, search, starred, `article(id)` of another copy, `feed/ID` pages and sync contents; an error of one copy does not show at another.
- [ ] **Step 2: Failing tests, the right copy:** adding the address again without a password, by OPML, from a phone and by import finds the private copy and makes no shared row; after unsubscribing `login` is '' and the starred article stays; following without a password then gives the shared copy;
  following with one gives the old private row back, without doubles.
- [ ] **Step 3: Failing test, removal:** `account.remove` sets `owner` to NULL and `login` to '' and deletes the user's lookups; a new account that gets the same id does not see the old copy; `clean_up` deletes it after 30 days.
- [ ] **Step 4: Failing test, export:** the OPML file and the phone's subscription list have the address and neither user name nor password.
- [ ] **Step 5:** `blood test reader.store reader.library reader.account reader.sync reader.import`. Expected: does not compile. Implement; `subscribe_all` stays one set-based statement.
- [ ] **Step 6:** Tests pass. **Commit** `feat: private copies of feeds`

### Task 4: Check and find feeds with a login

**Files:** Modify `find.blood`, `work.blood`, `store.blood`, tests.

**Interfaces:**
- Consumes: `fetch.Pass`, `secret.open_login`, `store.Due.login`
- Produces: `lookups.login TEXT`, `lookups.asks TEXT` (the address that wants a sign-in); `find.Found.private: bool`; `find.look(address, pass: Option<Pass>, settings) -> Looked`, enum `Looked { Feeds { found: Vec<Found> }, Asks { url: str }, Nothing { why: str } }`
- `work.full_article(url, feed_text, settings, pass: Option<Pass> = .None)`

- [ ] **Step 1: Failing tests, finder:** 401 with `WWW-Authenticate: Basic` gives `Asks` with the address after redirects, and `http://` is not tried after `https://` asked; 401 with only `Digest`, and 403, give the usual sentence; with the right login a feed is found with `private: true`;
  with a wrong one `Asks` again; a protected page that names a feed on its own origin and one on another host: only the first gets the login and is private.
- [ ] **Step 2: Failing tests, worker:** a private feed is fetched with its login; 401 or 403 gives "The site refused the user name or password."; for a feed without a login the old sentence stays; a login that cannot be opened gives
  "Reader cannot read the stored password any more. Enter it again." without a request; no log line has the login, the header or the query.
- [ ] **Step 3: Failing tests, full articles:** a page on the feed's origin gets the login, one on another origin does not, both in `work` and in `find`.
- [ ] **Step 4:** `blood test reader.find reader.work`. Expected: does not compile. Implement.
- [ ] **Step 5:** Tests pass. **Commit** `feat: read feeds with a password`

### Task 5: The sign-in form and the "Password" button

**Files:** Modify `web.blood`, `page.blood`, `library.blood`, `sync.blood`, `static/reader.css`, tests.

**Interfaces:**
- Consumes: `lookups.asks`, `Found.private`, `library.subscribe(…, login)`, `library.set_login`, `secret.seal_login`
- Produces: `page.Search.Asks { address: str, host: str, user: str, wrong: bool, plain: bool }`; `library.ask(user, address, now, login: str = "") -> i64`
- Routes: `POST /add` also takes `user`, `password`; `POST /subscribe` also takes `lookup`; `POST /feed/{id}/password` (52) takes `user`, `password`

- [ ] **Step 1: Failing tests, adding:** a lookup that asks shows the form of the board with the host after redirects; sending it seals the login and starts a lookup of exactly that address; a wrong one shows "The site refused this user name or password." with the user name filled in and the password empty;
  the found feed shows "20 articles, private to you"; subscribing makes the private copy and empties `lookups.login`; `http://` shows the warning; a user name with a colon gives "A user name cannot contain a colon."
- [ ] **Step 2: Failing tests, forged forms:** `lookup` of another user, or an address that this lookup did not find as private, gives no private copy; `/feed/ID/password` for a shared feed or another user's gives 404; both need `Origin`.
- [ ] **Step 3: Failing tests, addresses with a login inside:** `https://sam:p%40ss@host/feed` in the form works like user `sam` and password `p@ss`; the same without `https://` means `https`; no table holds `p%40ss` or `p@ss`; on a phone it gets the sentence of change 4 and is not stored.
- [ ] **Step 4: Failing tests, settings page:** a private feed shows the lock, "Private to you" and "Password"; the user name is filled in, the password never; saving makes the feed due; other feeds have no such button.
- [ ] **Step 5:** `blood test reader.web reader.sync`. Expected: FAIL. Implement. Fields have `autocomplete="off"` for the user name and `new-password` for the password, so that browsers do not offer the sign-in of Reader itself.
- [ ] **Step 6:** Compare with the boards at three widths, light and dark; axe; keyboard. **Commit** `feat: add feeds with a password`

### Task 6: Passwords from Miniflux

**Files:** Modify `miniflux.blood`, `import.blood`, `main.blood`, tests, `trials/miniflux/trial.py`, `trials/miniflux/run.sh`.

**Interfaces:** `miniflux.Feed.login: Option<secret.Login>`; `import.run` needs `std.sys.Random`.

- [ ] **Step 1: Failing tests:** a feed with `username` and `password`, and one with both inside its address, have no obstacle, a login and an address without it; the import makes a private copy with folder, articles, stars and unread marks; `imports` holds neither;
  a second import keeps a password that was changed in Reader; the user already follows the shared copy: one subscription remains, the private one; a cookie is still an obstacle.
- [ ] **Step 2:** `blood test reader.miniflux reader.import`. Expected: FAIL. Implement.
- [ ] **Step 3:** The trial's server asks for a sign-in on `password.xml`, and the feed moves from "skipped" to "followed". Run `bash trials/miniflux/run.sh`. Expected: all "same", and neither the password nor the API key in any file of `READER_DATA` or the log.
- [ ] **Step 4:** **Commit** `feat: import feeds with their passwords`

### Task 7: Connect Karakeep

**Files:** Create `karakeep.blood`, `karakeep_tests.blood`. Modify `store.blood`, `find.blood`, `account.blood`, `web.blood`, `page.blood`, `static/*`, tests.

**Interfaces, produces:**
- Table `karakeep(user_id INTEGER PRIMARY KEY, address TEXT, key TEXT, state TEXT, why TEXT)`, states as in `lookups`; the key is sealed with place `karakeep USER ORIGIN`
- `karakeep.connect(user, address, key: str)`, `karakeep.disconnect(user)`, `karakeep.of(user) -> Option<Connection { address, state, why }>`, `karakeep.connected(user) -> bool`
- `karakeep.check(address, key, settings) -> Result<(), str>`: `GET /api/v1/users/me`
- Routes: `POST /settings/karakeep` (53) takes `address`, `key`; `POST /settings/karakeep/remove` (54)

- [ ] **Step 1: Failing tests, check:** 200 with JSON connects; 401 gives "Karakeep refused this API key."; 200 with HTML and 404 give "There is no Karakeep at this address."; a redirect gives "This address leads to https://… . Enter that one."; a private host gives the usual sentence; an address without `https://` gets it; a last slash does not matter.
- [ ] **Step 2: Failing tests, storing:** the key is sealed; a failed check deletes it and shows the form with the address and the reason; "Disconnect" and `account.remove` delete the row; one user never sees another's address; a crash of `find` during the check checks once more.
- [ ] **Step 3:** `blood test reader.karakeep reader.web`. Expected: does not compile. Implement. While the check runs, the page shows "Checking…" and loads again as an import does.
- [ ] **Step 4:** Compare with the boards `KarakeepOff` and `KarakeepOn`; axe. **Commit** `feat: connect Karakeep`

### Task 8: Save an article

**Files:** Modify `karakeep.blood`, `store.blood`, `find.blood`, `library.blood`, `web.blood`, `page.blood`, `static/reader.js`, `static/reader.css`, tests.

**Interfaces, produces:**
- Table `saved(user_id, entry_id, state TEXT, why TEXT, asked INTEGER, PRIMARY KEY(user_id, entry_id))`; `Article.saved_state`, `Article.saved_why`, `Article.saved_at`
- `karakeep.ask(user, entry, now) -> bool`: false if not connected or the user cannot see the article; `karakeep.save(address, key, link, settings) -> Result<(), str>`: `POST /api/v1/bookmarks` with `{"type":"link","url":LINK}`; 200 and 201 with JSON are success
- Route: `POST /save` (55) takes `id`, `back`; key `b`, listed in the shortcuts as "Save to Karakeep"

- [ ] **Step 1: Failing tests, saving:** only the link is sent; 200 and 201 give "Saved to Karakeep."; no answer, 500 and HTML give "Karakeep did not answer. The article is not saved."; 401, and a stored key that cannot be opened, give "Karakeep refused the API key. Connect it again in the settings."; asking twice while it runs sends once;
  after a crash of `find` it is sent again once; a save goes before waiting lookups; without an answer after 60 seconds the page shows the failure.
- [ ] **Step 2: Failing tests, page:** the button shows only when connected and only for an article with a web address; states and labels as on the boards; "Try again" only after a failure; somebody else's article gives 404; disconnecting keeps the marks; `clean_up` and `account.remove` delete them.
- [ ] **Step 3:** `blood test reader.karakeep reader.library reader.web`. Expected: FAIL. Implement. The script asks for the article pane every second and changes only the button and its message, so nothing moves and the focus stays. Without the script the page loads again every 2 seconds.
- [ ] **Step 4:** Compare with the boards `SaveArticle` and `SaveFailed` at three widths, light and dark; axe; key `b`. **Commit** `feat: save articles to Karakeep`

### Task 9: Trials and documentation

**Files:** Modify `trials/site.sh`, `trials/browser.js`, `docs/running.md`, `docs/trials.md`, `docs/superpowers/plans/2026-12-27-roadmap.md`. Create `trials/karakeep/run.sh`.

- [ ] **Step 1:** `trials/site.sh` serves a feed behind Basic and a stand-in for Karakeep. `trials/browser.js` adds the feed with a wrong and then the right password, changes the password, connects, saves with `b`, and tries again after a failure. Expected: `[]`.
- [ ] **Step 2:** `trials/karakeep/run.sh` starts a real Karakeep in containers on 127.0.0.1, makes an account and a key there, connects, and saves one article twice. Expected: one bookmark with the article's link. It removes its containers at the end.
- [ ] **Step 3:** Search every file in `READER_DATA`, the log and the process list during a fetch for the password and the key. Expected: nothing.
- [ ] **Step 4:** Measure list and article pages while Karakeep hangs. Expected: no slower than in `docs/trials.md`.
- [ ] **Step 5:** `docs/running.md`: `READER_SECRET_KEY`, that a backup of the database needs this key and that the two belong in different places, Karakeep on a private address. **Commit** `docs: feeds with a password and Karakeep`
