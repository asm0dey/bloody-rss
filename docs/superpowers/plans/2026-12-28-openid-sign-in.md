# Sign-in through OpenID Connect: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** People sign in to Reader at their own OpenID Connect provider or at Google, the proxy needs no rules, and accounts that are not admins can have limits.

**Architecture:** A new file `oidc.blood` talks to the provider through curl and gives back an identity. `account.blood` turns it into an account and a session. `web.blood` knows people by the session cookie and
serves the phone addresses as well; `reader sync` and all proxy headers go. Eight threads serve one port.

**Tech Stack:** Blood 0.0.25, SQLite, curl; Authelia 4.39, Nginx Proxy Manager 2.17 and openresty 1.31 in the trial.

**Spec:** `docs/superpowers/specs/2026-12-28-openid-sign-in-design.md`

## Global Constraints

- The client secret, tokens, codes, `state`, `nonce`, the PKCE verifier and session tokens are never in a log, an address that Reader writes down, a process list or a page. They go to curl through standard input. The database holds only hashes of session tokens.
- No header of a request says who somebody is. `Remote-User`, `Remote-Groups` and `X-Reader-Proxy` do nothing.
- Phone addresses accept only app passwords, all other pages only the cookie.
- A GET changes nothing for a signed-in person. Changing requests need the right `Origin`.
- Migration 1 is released and stays as it is. Everything new is migration 2.
- Sessions end 7 days after signing in. The sign-in cookie is good for 10 minutes. A call to the provider takes at most 10 seconds.
- Texts are plain English sentences like those that are there. Look at `docs/design/` for the pages.
- Run `bash .superpowers/sdd/check.sh 50` before each commit. Never two blood builds or tests at the same time.
- Commit locally. Nothing is pushed, tagged or released unless the owner asks.

## Review Focus

1. The browser comes back twice, with the back button or a reload: the second time leads to the page asked for if there is a session, otherwise to a new sign-in. Never an error page that cannot be left. (Task 4)
2. Two tabs start signing in at once: the second cookie replaces the first, so the first tab starts anew instead of failing. (Task 4)
3. The provider is down, slow, or answers with a page instead of JSON: a sentence and a link to try again, others get their pages meanwhile. (Tasks 2, 5)
4. The script of the page asks for a list after the session has ended: the browser must load the whole page anew, not put the provider's page into a pane. (Task 4)
5. Two threads write at once, such as a visit and a star: nobody sees "database is locked". (Task 5)

---

### Task 1: Settings and tables

**Files:** Modify `serve.blood`, `store.blood`, `child.blood` only if the new names are not hidden from children already; Test `serve_tests.blood`, `store_tests.blood`

**Interfaces — Produces:**
- `pub struct Settings { address: u32, port: u16, url: str, issuer: str, client_id: str, client_secret: str, open: bool, allowed: Vec<str>, admins: Vec<str>, max_feeds: i64, max_stars: i64, logout_url: str, dev_user: str, static_dir: str, work: reader.work.Settings }`. `allowed` and `admins` are trimmed and lower case. A limit of 0 means none.
- `pub fn warnings(s: Settings) -> Vec<str>`: closed with both lists empty; open without both limits.
- Migration 2, `openid`: `users` gets `sub TEXT NOT NULL DEFAULT ''` and `admin INTEGER NOT NULL DEFAULT 0`; `CREATE UNIQUE INDEX users_sub ON users(sub) WHERE sub <> ''`;
  `sessions(hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, admin INTEGER NOT NULL, ends INTEGER NOT NULL)`; `provider(id INTEGER PRIMARY KEY CHECK(id = 1), rules TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', read_at INTEGER NOT NULL DEFAULT 0)`.

- [ ] **Step 1: Failing tests.** `settings have defaults`: `!s.open`, `s.allowed.is_empty()`, `s.max_feeds == 0`. `every wrong setting is named, without its secret`: missing or bad `READER_OIDC_ISSUER` (`auth.example`, `http://auth.example`), missing id, missing secret, `READER_REGISTRATION=maybe`, `READER_MAX_FEEDS` of `-1`, `0` and `many`, `READER_ADMINS=ann` (neither an address nor `group:`). `READER_ALLOWED=" Ann@Example.com ,bob@example.com,"` gives `["ann@example.com", "bob@example.com"]`. With `READER_DEV_USER` no provider is needed. One test for each warning.
  `a database of version 0.1 keeps its people`: run migration 1 alone, insert two users, migrate, both are there with `sub == ''`.
- [ ] **Step 2: See them fail.** Run the check. Expected: the compiler names the missing fields.
- [ ] **Step 3: Implement.** The issuer keeps its path, because Authentik's has one, but no last slash is added or taken. Drop `secret`, `admin_group`, `sync_address`, `sync_port`. `run` writes the warnings to the log. If `provider.rules` differs from the hash of issuer, client id and admins, delete all `sessions` and store the new hash, once before serving.
- [ ] **Step 4: Check, commit** `feat: settings and tables for signing in`

### Task 2: Talking to the provider

**Files:** Create `oidc.blood`, `oidc_tests.blood`; Modify `fetch.blood` with its tests

**Interfaces — Produces:**
- `pub fn reader.fetch.ask(url: str, header: str, form: str) -> Result<Response, FetchFailure>`: for an address the administrator chose. `https` only, private addresses allowed, no redirects, 10 seconds, POST if `form` is not empty. Header and form through standard input.
- `pub struct Identity { sub: str, name: str, display_name: str, email: str, verified: bool, groups: Vec<str> }`
- `pub struct Start { url: str, cookie: str }`
- `pub fn start(s: Settings, back: str, now: i64) -> Result<Start, str>`; the error is a sentence.
- `pub enum Finished { Signed { who: Identity, back: str }, Again, Failed { why: str } }`
- `pub fn finish(s: Settings, query: [(str, str)], cookie: str, now: i64) -> Finished`
- `pub fn local(back: str) -> str`: the path if it is one of this site, else `/all`.

- [ ] **Step 1: Failing tests** with a `reader.child.Runner` that plays the provider and remembers what it was asked:
  - `the browser is sent with everything the standard asks for`: `response_type=code`, `scope` with `groups` only if offered, `redirect_uri=https://news.example/signed-in`, `code_challenge_method=S256`, the challenge is the SHA-256 of the verifier sent later.
  - `a sign-in that went well`: the identity; Basic header with id and secret percent-encoded first, as RFC 6749 wants; neither secret nor code in the arguments of curl.
  - `every wrong answer is refused`, one row each: other `state`, no cookie, cookie of 601 seconds, other `iss` in the address, other `iss`, `aud`, `azp` or `nonce` in the token, `exp` past by more than 60 seconds, two parts instead of three, `sub` of userinfo differs, `sub` empty. After a wrong `state` or cookie the provider was not asked at all.
  - `only true counts as verified`: `email_verified` true and `"true"` count; missing, false and 1 do not.
  - `the name`: `preferred_username`, else the verified email address, else a refusal. Groups as a list or one text.
  - `pages of this site only`: `/feed/3?x=1` stays; `//evil.example`, `/\evil.example`, `https://evil.example`, `/a\r\nb`, `/sign-in`, `/signed-in` and an empty text give `/all`.
  - `the provider's description is kept for an hour`: asked once in 3,599 seconds, twice in 3,601; another `issuer` inside than asked for is refused.
- [ ] **Step 2: See them fail.** Expected: `oidc` has no such functions.
- [ ] **Step 3: Implement.** The cookie is `reader.secret.seal(key, "sign-in", json)` of state, nonce, verifier, back and time. 32 random bytes each, base64url. `state` in constant time. `error=access_denied` gives "You did not sign in."; a missing or old cookie gives `Again`. Endpoints from the description must be `https`. Comment at the token: `The signature is not checked: the token came straight from the provider over HTTPS (OpenID Connect Core, 3.1.3.7).`
- [ ] **Step 4: Check, commit** `feat: ask an OpenID Connect provider who somebody is`

### Task 3: Accounts and sessions

**Files:** Modify `account.blood`; Test `account_tests.blood`

**Interfaces — Consumes:** `reader.oidc.Identity`, `Settings`. **Produces:**
- `pub fn enter(who: Identity, s: Settings, now: i64) -> Result<User, str>`; the error is a sentence.
- `pub fn open_session(user: User, now: i64) -> str`: the token, 32 random bytes in base64url.
- `pub fn by_session(token: str, now: i64) -> Option<User>`; `pub fn end_session(token: str)`
- `pub fn local_user(name: str, now: i64) -> User` for `READER_DEV_USER`; `visit` goes.
- `User` gets `limited: bool`: true unless an admin, from `users.admin` for phones.

- [ ] **Step 1: Failing tests:** closed and on the list; closed, not on the list: `"Registration is closed. Ask the admin to add eve@example.com."` and no row in `users`; closed and listed but unverified; open; an admin by address and by group may always come in; an unverified address makes no admin; an account stays after its address left the list; a changed name or address at the provider keeps the account and its name;
  the name belongs to somebody with another `sub`: `"The name ann is taken in this Reader. Ask the admin."`; an account of 0.1 with the same name and an empty `sub` is taken over once, also when registration is closed; a session works for 7 days less one second and not after; its token is not in the database; `remove` ends sessions; who loses the admin group is no admin after signing in again; a phone of an admin has `admin == false` and `limited == false`.
- [ ] **Step 2: See them fail.** **Step 3: Implement** in one `sql.tx_write`. Hash as for app passwords. `clean_up` in `store.blood` deletes ended sessions. `by_session` keeps `last_visit` as `visit` did.
- [ ] **Step 4: Check, commit** `feat: accounts and sessions of Reader's own`

### Task 4: The website

**Files:** Modify `web.blood`, `page.blood`, `static/reader.js`; Test `web_tests.blood`, `page_tests.blood`

**Interfaces — Consumes:** Tasks 2 and 3. **Produces:** routes `GET /sign-in?back=`, `GET /signed-in`, `POST /sign-out`, `GET /signed-out`.

- [ ] **Step 1: Failing tests:** without a session each GET page answers 303 to `/sign-in?back=…` and a form 401; with `X-Pane` 401 for both; `/healthz` and `/static/` need none; `Remote-User`, `Remote-Groups` and `X-Reader-Proxy` change nothing; `/signed-in` sets `__Host-reader` with `Secure`, `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age=604800`, deletes the sign-in cookie and leads back;
  the same address again with a session leads to `back`, without one to `/sign-in`; `POST /sign-out` from another `Origin` is refused, and from here ends the session, so the old cookie no longer works; it leads to `/signed-out`, or to `READER_LOGOUT_URL`; two cookies of the same name; an unknown address without a session tells nobody whether it exists.
- [ ] **Step 2: See them fail.** **Step 3: Implement.** Every test that used `signed(...)` now makes a session. "Sign out" becomes a button in a form. In `reader.js` an answer 401 loads the page anew. Drop `from_proxy` and `is_admin`. The People page says "Remove account" ends their sessions and phones, and whether they can come back.
- [ ] **Step 4: Check, commit** `feat: sign in and out on the website`

### Task 5: One port, eight threads

**Files:** Modify `serve.blood`, `sync.blood`, `web.blood`, `main.blood`; Test `serve_tests.blood`, `sync_tests.blood`, `main_tests.blood`; Create `trials/threads.sh`

**Interfaces — Produces:** `reader.sync.routes(mut b)`, `reader.sync.respond(req) -> http.Response`, both called by `Web`; its route ids start at 100. `const THREADS = 8`, `const SLOW = 5`.

- [ ] **Step 1: Failing tests:** phone addresses through `Web` with an app password; the cookie does nothing there, an app password nothing on a page; `reader sync` prints the usage. A full gate answers 503 with "Reader is busy. Try again in a moment."
- [ ] **Step 2: See them fail.** **Step 3: Implement.** One thread runs `serve_on_signals`, seven run `serve_on` on the same listener with `tick_ms` 200 and stop with it. Each opens its own `reader.db` and `search.db`. An `http.OffloadGate` with `max_in_flight: SLOW` surrounds the calls to the provider and `add_feed`; looking for a feed that is known already stays outside it.
- [ ] **Step 4: Write `trials/threads.sh`:** the release binary with a provider that never answers and five phones adding a feed at `http://10.255.255.1/`; meanwhile 50 pages each under 100 ms; then 8 writers at once star and mark read for 20 seconds without one error in the log; SIGTERM during both ends within the 20 seconds of `stop_grace_period`.
  Expected: `good`.
- [ ] **Step 5: Check, commit** `feat: phones and pages on one port`

### Task 6: Limits

**Files:** Modify `library.blood`, `web.blood`, `sync.blood`, `page.blood`; Test their tests

**Interfaces — Produces:** `pub struct Limits { feeds: i64, stars: i64 }`, `pub fn limits(user: User, s: Settings) -> Limits` (0 is none). `subscribe` gives `Option<i64>`, `None` at the limit. `Added` gets `left: i64`. `star` gets the limit and says whether it is starred.

- [ ] **Step 1: Failing tests** with a limit of 2: a third feed on the page gives `"You follow 2 feeds, the most that this Reader allows. Unsubscribe from one first."` and no row, not even in `feeds`; one already followed is no third; several ticked at once keep the first that fit; OPML with 5 new and 1 known gives `new: 1, left: 4` with one place free, and the page says so; `quickadd` answers `num_results: 0` with the sentence; a third star is refused on the page and ignored with 200 on a phone, for many ids at once too; unstarring always works; an admin, also on a phone, has no limit; somebody with 5 and a limit of 2 keeps 5; the import from Miniflux is only for admins and stays without.
- [ ] **Step 2: See them fail.** **Step 3: Implement** as one condition inside the inserting statement, not count first and insert later, because two threads may do it at once.
- [ ] **Step 4: Pages:** Settings says "12 of 100 feeds, 40 of 5,000 stars" to people with limits; People shows feeds and stars.
- [ ] **Step 5: Check, commit** `feat: limits for people who are not admins`

### Task 7: The real thing

**Files:** Rewrite `trials/proxy/`; Modify `compose.yaml`, `Dockerfile`, `.env.example`, `trials/container.sh`; Delete `deploy/npm.conf`, `deploy/reader.conf`, `deploy/reader-sync.conf`

- [ ] **Step 1: Authelia as the provider** in `trials/proxy/authelia.yml`: `identity_providers.oidc` with a key made for the run, client `reader`, `client_secret_basic`, PKCE S256 required, scopes `openid profile email groups`. Reader trusts the trial's certificate only through a setting of the trial, never through one of Reader.
- [ ] **Step 2: `trial.py`** signs in as a browser does, for ann (admin), bob and eve, closed and open, behind NPM without "Advanced" and behind openresty with one `location /`. It keeps the eleven odd addresses, uploads, compression and the lies in headers, and adds: a code used twice, a `state` of another person, signing out, a stranger, limits.
  Run both: `bash trials/proxy/run.sh`, `PROXY=npm bash trials/proxy/run.sh`. Expected: `good`.
- [ ] **Step 3: `browser.js`:** a person signs in, adds a feed, stars, searches and signs out at 390 and 1360 px. Look at the pictures of the new pages.
- [ ] **Step 4: Container:** one port in `compose.yaml` and `EXPOSE`; `trials/container.sh` and `trials/backup.sh` say `good`. An image of 0.1.1 with data, then this one on the same volume: people, feeds and stars are there.
- [ ] **Step 5: Commit** `feat: Authelia as the provider, and a proxy without rules`

### Task 8: Documents and version

**Files:** Modify `README.md`, `docs/running.md`, `docs/going-live.md`, `docs/trials.md`, `package.blood`, `compose.yaml`, the first spec

- [ ] **Step 1: `running.md`:** the settings; Authelia as the provider, with how to make its key and the hashed secret; Google step by step; what other providers need; a plain proxy host in NPM with "Cache Assets" and "Block Common Exploits" off; registration and limits; from 0.1 to 0.2.
- [ ] **Step 2: `going-live.md`:** steps 2, 3, 8 and 9 for the new way. Only made-up host names.
- [ ] **Step 3: Follow both** literally with containers, as for 0.1.0. Expected: each "You should see" is what one sees.
- [ ] **Step 4:** Version 0.2.0 in `package.blood` and `compose.yaml`; mark the replaced parts of the first spec. No tag.
- [ ] **Step 5: Check, commit** `docs: signing in through OpenID Connect`

Then one review of the whole branch by a fresh reviewer, with the design's "What gets riskier" and the Review Focus above.
