# Experiment results

| Experiment | Pass mark | Measured | Verdict |
|---|---|---|---|
| 1. Two processes, one database | No error, nothing lost, integrity ok, p95 read under 100 ms | 20,000 commits from two writers at once, then 20 rounds of `kill -9`: 0 lost, 0 half-written, `integrity_check` ok (checked with the real `sqlite3`). p95 read 18 ms, worst 27 ms, while both wrote | **Pass**, with `trusted: true`. `serve` and `work` share the database |
| 2. Search at 100,000 articles | Known rows found, no error from typed text, p95 under 100 ms, one article indexed in under 20 ms | Only the user's feeds, newest first: p95 36 ms, worst 47 ms. Match counts equal real SQLite's. Indexing one article: p95 2.9 ms. 295 MB articles, 193 MB index | **Pass**, but only with the layout below |
| 3. Full articles from 30 pages | 24 of 30 good, then 7 of 10 on pages never tuned on. Good = start and end present, no unwanted text | First run 15 of 30. After three rounds of tuning 24 of 30. Unseen pages: 4 of 11 after round 2, then **9 of 18** on new sites after round 3. 16 of those 18 contained the whole article; one was lost and one was cut to its author box. No crash, 31 ms at most | **Fail.** Ships experimental and off |
| 4. Child processes and curl | A bad child or a hostile server never harms the caller | 200 crashes, 20 hangs and 20 floods from one parent: all reported, 0 processes left, 19 MB peak. Slow page stopped at 30 s; 20 MB page and a gzip unpacking to 100 MB stopped at 17 MB of memory; redirect to a private address refused; `127.1`, `0x7f000001`, `localhost` refused; expired certificate refused; a real feed fetched | **Pass** |

## What part 2 must keep from experiments 1 and 2

- **Open every database with `trusted: true`.** Without it, Blood checks the whole file again after another process
  has written to it: marking one article read took 210 ms instead of 0.08 ms. The files are only written by Reader.
- **The search index is its own file**, written only by `work`. Blood merges the index inside an insert, all at once, and
  supports neither `optimize` nor gradual merging. In one shared file a merge held the write lock for 5.4 seconds.
  The two files cannot be changed in one transaction, so `work` must catch up on unindexed articles after a crash.
- **Article text is its own table.** With the text in the list table, the same search took 137 ms at p95.
- A search asks the index for matching ids, then passes them to the main database with `json_each`.

```sql
CREATE VIRTUAL TABLE entry_search USING fts5(title, body, content='', contentless_delete=1,
  tokenize='unicode61 remove_diacritics 2');
```

- Typed text: split on spaces, wrap each word in double quotes, double any quote inside, and bind it as a value.
- Blood's SQLite has no `VACUUM INTO`, so the daily backup needs another way to make a consistent copy.
- curl is pinned with `--connect-to ::ADDRESS:PORT`, which holds for every spelling of the host.

## What experiment 3 says

- The pages came from 65 public feeds in 10 languages, not from the owner's own feeds: the Miniflux export was not
  available. 4 sites refused automated requests, 2 pages were not articles, 59 were scored. Rerun with the owner's feeds before
  turning the switch on by default. `git show` of this branch has the scripts (`trials/score_pages.py`).
- Most misses are one extra line or box (a newsletter box, a caption, a note about the author), not lost text.
- The filter on class names is the weak part: it causes both the leftovers and the lost articles. Each word added
  fixed some sites and broke others, so more words are not the way forward.
- Both lost articles have one cause: the filter finds its words inside longer names (`promo` in Drupal's
  `node--promoted`, `share` in `sharepostcontent`). Known and not fixed, because no unseen pages were left to
  measure a fix. First idea for part 2: never drop an element that holds most of the page's paragraphs.
- Pages in KOI8-R and Windows-1251 exist and Blood decodes neither, so part 2 needs its own small tables.
- `blood-lint.json` allows `unwired_export` because nothing calls `fetch` and `extract` yet. Remove it once part 2 does.
- The owner's server runs a Blood release build: `build/reader` printed its usage line there.

## Found by the review of this part

- curl's `--include` puts HTTP trailers after the body, which corrupts a feed. Headers now go to stderr instead.
- A 10 MB page of tiny tags took 1 GB of memory. The tokenizer now stops after 200,000 parts: 91 MB at most.
- **The backup method is not proven.** Holding the write lock may not stop another connection from moving the
  write-ahead log into the main file during the copy. Test it before relying on it.
- The tokenizer is not a sanitiser's only defence: browsers treat some elements (`xmp`, `noembed`, `svg` contents)
  differently. The sanitiser must rebuild and escape everything it lets through, from a list of allowed names.

## Part 2: the feed engine

- **Sanitiser:** 12,535 random documents gave only allowed tags and attributes, and cleaning twice changed nothing.
  61 attack cases and the 61 saved pages were cleaned and loaded in Chromium, offline: 65,889 elements, no script ran,
  no element, attribute or address outside the lists.
- **Feed parser:** 43,571 random feeds, no crash. Of the 65 public feeds of part 1, 64 were still feeds. All 64 gave the same
  number of articles as Python's XML parser, each with a title, a link and a date. The slowest took 114 ms.
- **Database with 100,000 articles of 3 kB (500 MB):** saving 50 articles 7 ms, 20 lookups of due feeds 6 ms, cleanup with nothing
  to do 66 ms, cleanup that deletes 9,000 articles 0.5 s. The normal SQLite finds no fault in the file.
  Blood's SQLite uses the index only when `json_each` is first put in a `MATERIALIZED` table; a plain join was 100 times slower.
  It has no `EXPLAIN` and no temporary tables, and `UPDATE ... WHERE id IN (...)` reads the whole table.
- **Indexing:** 20,000 articles of 2.5 kB in 15 s (0.75 ms each); the slowest batch of 200 took 0.8 s, without blocking the main database.
- **The worker on 65 public and 5 hostile feeds:** first round 32 s, because one server never answered; 3,057 articles. In the
  second round 41 feeds answered "not changed", 23 sent everything again, and no article was wrongly marked as changed.
  The hanging, 20 MB, gzip bomb, private redirect and broken feeds each got their own error, and all others were stored.
- **Memory:** 69 MB for ordinary feeds. Two feeds of 5 and 7 MB raised it to 217 MB, above the 200 MB I aimed for.
  Feeds are at most 10 MB, so eight giant ones at once could need several times that. Not tried.
- **20 times `kill -9`** at random moments of a full round, against a local copy of the feeds: both files stayed sound, no article
  was lost or doubled, and after one quiet round every article was in the search index with its latest title.
- **One processor core:** 65 local feeds in 1.6 s. A database locked at start ends the worker with a message. A full disk was not tried.
- **After the review:** Blood's SQLite refuses a text of 5 MB, so article text is cut at 1 MB. A feed that still cannot be stored gets its
  own error and waits like any other failure. The reviewer saw 364 MB of memory with three large feeds.

## Website trials, 2026-12-27, Blood 0.0.25

Throwaway programs, not kept. Release builds on the owner's computer.

- **Lists at 100,000 articles, 300 feeds, 3 users.** Worked out from read marks: unread counts 300 ms, one feed 54 ms, all articles
  105 ms. With a table that holds only unread articles, one user having 40,000 of them: counts 1.2 to 5.9 ms, unread list
  1 to 9 ms, one feed 0.2 to 0.4 ms, all articles 10 to 20 ms. The page of ids must be a `WITH ... AS MATERIALIZED` step.
- **Pages:** a page through `http.App` with a SQLite database works, `html"..."` escapes text and attributes, `http.serve_file` refuses
  `..` in both spellings. A catch-all route is written `/static/*path`. Two equal routes or a wrong pattern stop the start.
- **Supervision:** a forked task starts children, sees them end, restarts them with a growing delay. After SIGTERM the server
  ended in 0.2 s and left no child behind.
- **Search pages at 100,000 articles, 300 feeds, through the real server (part 3).** A word in 30,000 articles: middle 78 ms, worst 96 ms of
  ten requests; in one folder 71 ms; an open article in that search 124 ms; a word in every article 211 ms; no match 26 ms.

## Part 3: the website, measured

Release build on the owner's computer, 27 December 2026. 100,000 articles, 300 feeds, while the worker stored 4,100 new articles.
100 requests of each kind, one after the other; the last run of three.

| Request | Middle | 95 % under | Worst | Size |
|---|---|---|---|---|
| List of unread articles | 35 ms | 44 ms | 59 ms | 79 kB |
| List of all articles | 38 ms | 47 ms | 55 ms | 82 kB |
| Article, whole page | 88 ms | **104 ms** | 120 ms | 86 kB |
| Article, as the script asks for it | 71 ms | 86 ms | 94 ms | 4 kB |
| Search with 30,000 results | 91 ms | **105 ms** | 119 ms | 99 kB |
| Search with few results | 33 ms | 41 ms | 45 ms | 65 kB |
| Mark all as read | 18 ms | 33 ms | 146 ms | 0 |
| Feeds page, 300 feeds in 20 folders | 10 ms | 15 ms | 18 ms | **666 kB** |

- **The goal was 95 % under 100 ms and pages under 100 kB.** The three bold values miss it. A click on an article uses the 4 kB answer, which
  meets it. The feeds page is large because every feed carries the whole list of folders.
- **Blood's SQLite does not walk an index in order:** an index on the date made the list slower or no faster, in seven spellings of the
  query. Looking for the previous and next article therefore reads all articles of the user's feeds.
- **Extreme names** (500 letters without a space, Arabic, emoji, 300 feeds in one folder, no feeds): 15 pages at 390, 900 and 1440 px, no
  sideways scrolling. Found and fixed: Arabic names moved the date to the wrong place, and long names filled the screen.
- **Accessibility:** axe finds no violation of WCAG A or AA on these pages, in light (390 and 1440 px) and dark (all three widths). Found and
  fixed: contrast of marked words in dark, and wide code that the keyboard could not scroll. With the keyboard alone I opened and starred
  an article and renamed a feed. No screen reader was tried.
- **Behind a small proxy that sets Authelia's headers:** sign-in works. Forged headers through the proxy change nothing, and past the proxy
  they get 403. Real Authelia and openresty come in part 6.
- **10,000 random broken requests:** no crash, nothing in the log, `/healthz` 200, database sound. Most were refused early, as they should be;
  355 got through to a page or a change.

## Part 4: phone sync, measured

Release build on the owner's computer, 27 December 2026. 100,000 articles of 4 kB in 300 feeds, 20,000 of them unread, 500 starred.

- **Capy Reader's own sync code** (commit `8ba39b3`, on the JVM, without the app's screens): signs in, syncs, marks, stars, renames and moves feeds, renames and
  deletes folders, adds and removes feeds. After every step its database and the website agreed. After revoking the app password it says that it
  must sign in again. `trials/capy/run.sh` repeats this.
- **First sync of all 20,000 unread articles: 2.3 seconds** on the same computer. `reader sync` used 37 MB of memory at most.

| Request | Middle | Worst of 8 | Size |
|---|---|---|---|
| List of 300 feeds | 6 ms | 13 ms | 42 kB |
| 10,000 unread ids | 11 ms | 20 ms | 150 kB |
| 250 articles | 14 ms | 19 ms | 1.1 MB |
| 1,000 articles | 20 ms | 30 ms | 4.3 MB |
| Mark 1,000 as read | 18 ms | 44 ms | 0 |

- **The website during a sync** by eight connections without a pause: 28 ms instead of 27 for the list, 38 instead of 36 in the worst cases.
- **A plain join with the subscriptions** made 250 articles take 279 ms. A left join, as in the lists, brought it to 14.
- **20,000 random broken requests** in two rounds: no crash, nothing in the log. 1,136 of them got an answer with 200.
- Not tried: the app on a phone, and the openresty snippet.

## Part 5: moving in, measured

Release build on the owner's computer, 27 December 2026.

- **A real Miniflux 2.3.7 in containers** (`trials/miniflux/run.sh`): 7 feeds with 910 articles, among them feeds without ids and with doubled ids, one with a
  password and one with filter rules, its media proxy on. Feeds, folders, names, articles, unread, starred and dates agree on both sides after the import,
  after the feeds were fetched, and after a second import. Pictures point to their own sites. Miniflux is unchanged, and the key is in no file.
- **The owner's own Miniflux,** only read from: 27 feeds in 6 folders and 6,042 articles in 26 seconds. All articles and all 5,486 unread marks arrived. The feeds themselves
  then brought 173 more, 23 of them newer than Miniflux's last check and so unread.

| Import from a fast stand-in | Time | Memory | List page meanwhile, middle / 95 % / worst |
|---|---|---|---|
| 3,055 articles in 65 feeds | 2.7 s | 34 MB | 4 / 7 / 7 ms |
| 20,000 in 20 feeds | 11 s | 41 MB | 12 / 22 / 22 ms |
| 100,000 in 20 feeds | 60 s | 42 MB | 37 / 64 / 75 ms |

- **Killed ten times** at random moments and then finished: the same result as in one go, database sound.
- **10,000 broken files:** 7,000 OPML files, Miniflux answers and pages, 3,000 uploads. No crash, not even in the child processes.
- **The page "Import and export":** axe finds no violation in any state, light and dark, at 390, 800 and 1360 px; no sideways scrolling.
- Not tried: a Miniflux behind a custom media proxy (its picture addresses cannot be recognised and stay as they are), and starred articles from the owner's Miniflux, because it has none.

## Part 5b: passwords and Karakeep, measured

Release build on the owner's computer, 27 December 2026.

- **A real Karakeep 0.36.0 in a container** (`trials/karakeep/run.sh`): refuses a wrong key, accepts the right one. The same article saved twice gives one bookmark with the
  article's link. The feed password and the API key are in no file of `READER_DATA`, not in the log, not in Reader's pages or the OPML file, and not in the command of any
  program that ran meanwhile, curl included.
- **A real Miniflux 2.3.7** (`trials/miniflux/run.sh`): a feed with a password arrives with it and is fetched.
- **While Karakeep hangs with 20 saves waiting** (100,000 articles, 300 feeds, 100 requests each), looking for a feed takes 0.5 s, and an article says
  after 61 seconds that it is not saved. The pages:

| Request | Quiet, middle / 95 % / worst | Karakeep hangs |
|---|---|---|
| List of all articles | 35 / 39 / 44 ms | 36 / 39 / 49 ms |
| Article, whole page | 85 / 88 / 92 ms | 87 / 91 / 105 ms |
| Article, as the script asks for it | 67 / 69 / 71 ms | 67 / 70 / 78 ms |

- **Accessibility:** axe finds no violation of WCAG A or AA in seven states of the new forms and buttons, light and dark, at 360, 390, 800 and 1360 px; no sideways scrolling.
- Not tried: the owner's own Karakeep, and a site with a real subscription.

## Part 6: going live, measured

Release build on the owner's computer, 27 December 2026.

- **Backups** (`trials/backup.sh`): 20 of 20 copies made while two programs wrote without a pause were whole, checked with the real `sqlite3`, and Reader started from one. A copy
  of a database of 430 MB took 0.9 s.
- **The container** (`trials/container.sh`): 33 MB. Healthy after 3 s, feed updates back 1 s after they were killed, nothing lost after `kill -9`, stopped in under a second.
- **Memory** with 100,000 articles, eight feeds of 9 to 10 MB fetched at once, pages and a backup meanwhile: at most 594 MB. The limit in `compose.yaml` is twice that.
- **openresty 1.31 and Authelia 4.39** (`trials/proxy/run.sh`): a visitor who sends the sign-in headers or even the secret stays who they are, and eleven odd addresses under the
  phone paths open no page of the website. 10,000 article ids for a phone take 25 kB. Found on the way: uploads of more than 1 MB failed with error 500. A person in a browser
  (`trials/proxy/browser.js`) signs in, adds a feed, reads, stars, searches and signs out at 390 and 1360 px.
- **Nginx Proxy Manager 2.17 and Authelia 4.39** (`PROXY=npm bash trials/proxy/run.sh`, 28 December 2026): the same 50 checks pass with `deploy/npm.conf`, entered through NPM's own
  interface for programs. When Reader's container gets another address, NPM finds it again. With "Cache Assets" on, styles go past Authelia and Reader refuses them.
- **As on GitHub:** in a plain Ubuntu 24.04 all 302 tests pass, and the binary built there passes the container trial. It needs `blood pkg fetch`, Clang and lld first.
- **`docs/going-live.md`,** steps 2 to 6, followed with the commands of the text itself, the real openresty and Authelia and a stand-in for Miniflux: 4 feeds and 1,201 articles came over.
- Not tried: a run of the workflows on GitHub, the owner's server, and the Capy app on a real phone.

## Signing in through OpenID Connect, 28 December 2026

In place of the openresty, NPM and Authelia lines above, which were about the headers of version 0.1.

- **Authelia 4.39 as the provider** (`trials/proxy/run.sh`): behind openresty 1.31 and, without anything under "Advanced", behind NPM 2.17. An answer for one person does not work in the browser of another, nor
  twice; the sign-in headers of 0.1 do nothing; a stranger with an account at Authelia does not get in while registration is closed; the limits hold; an old cookie is worth nothing after signing out.
  A person in a browser (`trials/proxy/browser.js`) signs in, adds a feed, reads, stars, searches and signs out at 390 and 1360 px.
- **Many at once** (`trials/threads.py`): with five slow requests under way pages come in under 100 ms, also with one processor. 40 feeds added at once with a limit of 10 gave exactly 10.
- **Strangers:** 300 uploads of 1.2 MB at once without a session raised Reader to 414 MB at most; 256 connections are taken, the others refused. Before the review 100 uploads of 10 MB took 1.75 GB. An address that
  does not exist needs no database: with the database locked by somebody else, others wait 2 ms, where it was 9.8 s.
- **From 0.1.1** (`trials/upgrade.sh`, again after the review, with registration closed)**:** a volume filled by the released image kept its accounts, feeds, stars and the password of a phone. Each person got their old account at the first sign-in.
- **Phones:** the sync code of Capy Reader works on the one port. NPM does not compress its answers: 10,000 article ids take 160 kB there, 25 kB behind openresty.
- Not tried: Google or any other provider, and the Capy app on a real phone.
