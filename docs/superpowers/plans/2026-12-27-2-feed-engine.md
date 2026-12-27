# Feed Engine Implementation Plan (part 2 of 6)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `reader work` keeps a real list of feeds up to date, and one broken feed harms nothing.

**Architecture:** `work` picks due feeds from SQLite, fetches them with the existing `reader.fetch`, and hands each changed body to a `reader parse` child. The child decodes, parses and sanitises, and prints JSON. `work` stores that in one transaction, then brings the separate search file up to date.

**Tech Stack:** Blood 0.0.24, its `sql.sqlite`, `xml`, `html` and `std.json` packages, curl.

**Spec:** `docs/superpowers/specs/2026-12-27-reader-design.md` (Shape, Data, Fetching, Sanitising). Also read `docs/trials.md`.

**Not in this part:** `serve` and its supervision of `work`, subscribing, feed icons and the refresh button (part 3); fetching full articles, OPML (part 5); backups (part 6). `extract` therefore stays unused until part 5.

## Global Constraints

- Everything lives in `rss-reader/`. Blood 0.0.24 is pinned. Look signatures up in `std.sig` and `pkg.sig` of the installed skill; never guess them.
- A trap ends the process. On outside data use only recoverable operations.
- Feed text is only ever read inside `reader parse`, never in `work`.
- Databases open with `trusted: true`, in WAL mode. Article text is its own table. The search index is its own file, `search.db`, written only by `work`.
- Bulk work is one set-based statement, never a loop of statements.
- Times in the database are whole Unix seconds, UTC.
- Fetch limits: 30 seconds, 10,485,760 bytes, `http` and `https`, at most 5 redirects. At most 8 fetches at once and 1 per host.
- The sanitiser rebuilds and escapes all output. Nothing is copied through.
- Logs go to stderr, and hold no passwords, tokens or keys. A feed address is logged without its query.
- No Miniflux, Nextflux or Capy Reader code is copied. `trials/private/` is never committed.
- Local commits only, on branch `feed-engine`. No push.

## Review Focus

1. A feed that has not changed for months answers 304 each time: its articles must not expire and return as unread (Task 6).
2. A feed gives every article the same GUID: all articles must still appear (Task 4).
3. A feed breaks off or has a bad character halfway: the articles before that point are kept (Task 4).
4. An article is dated in the future or has no date: it must not stay on top of the list forever (Task 6).
5. `work` is killed at any moment: after a restart nothing is lost, doubled or missing from search (Tasks 7 and 8).

## Files

| File | Job |
|---|---|
| `encoding.blood` | Bytes to text: byte order mark, HTTP charset, XML declaration |
| `date.blood` | RFC 822 and ISO 8601 dates, with common mistakes |
| `clean.blood` | The sanitiser, plain text, snippet |
| `feed.blood` | RSS, Atom, RDF and JSON Feed into one `Feed` |
| `discover.blood` | Feed links in a web page |
| `store.blood` | Schema and all SQL for the main database |
| `search.blood` | The search file |
| `schedule.blood` | When to check a feed next |
| `work.blood` | The worker loop |
| `main.blood` | Subcommands |

Each has a `*_tests.blood`. Small feed fixtures go in `testdata/feeds/`, written by hand.

---

### Task 1: Encodings and dates

**Files:** Create `encoding.blood`, `date.blood`, and their tests.

**Interfaces:**
- Produces: `reader.encoding.to_text(body: [u8], content_type: str) -> Option<str>`; `.None` means an unsupported encoding.
- Produces: `reader.date.parse(s: str) -> Option<i64>`, Unix seconds.

- [ ] **Step 1: Write failing encoding tests.** Each of these byte inputs gives `Привет` or `café`:
  - UTF-8 with and without a byte order mark; UTF-16 LE and BE with a mark
  - `<?xml version="1.0" encoding="windows-1251"?>` and `koi8-r`, with `Привет` in that encoding
  - `text/xml; charset=ISO-8859-1` and `windows-1252` with `caf\xE9`
  - Priority: byte order mark, then HTTP charset, then XML declaration, then UTF-8
  - `charset=utf-8` in HTTP but invalid UTF-8 and a declaration of `windows-1251`: the declaration wins
  - `encoding="shift_jis"` gives `.None`; invalid UTF-8 with nothing declared gives replacement characters, not a trap
- [ ] **Step 2: Run** `blood test encoding_tests.blood`. Expected: refused, `to_text` is unknown.
- [ ] **Step 3: Implement.** Names match without case and accept `cp1251`, `latin1`, `utf8`. Windows-1251 and KOI8-R are two 128-entry constant tables. ISO-8859-1 decodes as Windows-1252, as browsers do.
- [ ] **Step 4: Run again.** Expected: all pass. Then compare both tables with Python's `cp1251` and `koi8_r` codecs for bytes 128 to 255: 0 differences (bytes Python leaves undefined give U+FFFD).
- [ ] **Step 5: Write failing date tests:**

```
"Sun, 27 Dec 2026 10:00:00 GMT"        1798365600
"Sun, 27 Dec 2026 10:00:00 +0300"      1798354800
"27 Dec 26 10:00 EST"                  1798383600
"Sunday, 27 December 2026 10:00:00 Z"  1798365600
"2026-12-27T10:00:00Z"                 1798365600
"2026-12-27T10:00:00.123+03:00"        1798354800
"2026-12-27 10:00:00"                  1798365600
"2026-12-27"                           1798329600
"", "yesterday", "32 Dec 2026 10:00:00 GMT", "2026-13-01"   .None
```

- [ ] **Step 6: Run** them, see them refused, implement, see them pass. A wrong weekday is ignored. No zone means UTC. Check the numbers with Python first; if one here is wrong, correct it in the test and log a ruling.
- [ ] **Step 7: Add a random-input test** for each function: no trap. Run both with `--fuzz 30s`.
- [ ] **Step 8:** `mise run check`, then commit `feat: decode feed encodings and dates`.

### Task 2: The sanitiser

**Files:** Create `clean.blood`, `clean_tests.blood`.

**Interfaces:**
- Consumes: `reader.html.tokenize(input: str) -> Vec<Token>`.
- Produces: `reader.clean.Cleaned { html: str, text: str, first_image: str }`
- Produces: `reader.clean.clean(html: str, base: str) -> Cleaned` and `reader.clean.snippet(text: str) -> str` (at most 200 characters, cut at a word, with `…` when cut).

Allowed tags: `a abbr b blockquote br caption cite code col colgroup dd del details dfn div dl dt em figcaption figure h1 h2 h3 h4 h5 h6 hr i img ins kbd li mark ol p pre q s samp small span strong sub summary sup table tbody td tfoot th thead tr u ul var`.
Allowed attributes: `a: href title`, `img: src alt title width height`, `td th: colspan rowspan`, `ol: start`. Nothing else, so no `class`, `style`, `id` or `on*`.
Dropped with their content: `script style svg math form iframe object embed noscript noembed noframes xmp template textarea select button title head audio video canvas`.
Exception: an `iframe`, `video` or `audio` with an `http(s)` `src` becomes a link to it.

- [ ] **Step 1: Write failing tests**, one per line, with base `https://example.org/a/b`:

```
<p>Hi <b>you</b></p>                  unchanged
<p onclick=x style=y class=z>Hi</p>   <p>Hi</p>
<blink>Hi</blink>                     Hi
a<script>alert(1)</script>b           ab
<b>open                               <b>open</b>
<b><i>x</b></i>                       <b><i>x</i></b>
</div>x                               x
1 < 2 & 3                             1 &lt; 2 &amp; 3
<a href="/c">x</a>                    <a href="https://example.org/c" target="_blank" rel="noopener noreferrer">x</a>
<a href="javascript:alert(1)">x</a>   <a>x</a>
<a href=" JaVa&#10;Script:alert(1)">x</a>    <a>x</a>
<a href="data:text/html,x">x</a>      <a>x</a>
<img src="http://e.org/i.png" alt='"><script>'>
    <img src="https://e.org/i.png" alt="&quot;&gt;&lt;script&gt;" loading="lazy" referrerpolicy="no-referrer">
<img src=x.png width=1 height=1>      (nothing)
<img src="data:image/png;base64,AA">  (nothing)
<svg><a href=x>y</a></svg>z           z
<iframe src="https://www.youtube.com/embed/abc"></iframe>
    <a href="https://www.youtube.com/watch?v=abc" target="_blank" rel="noopener noreferrer">https://www.youtube.com/watch?v=abc</a>
```

  Also: `mailto:` links stay; `text` holds no tags and a space between blocks; `first_image` is the first kept image; 2,000 nested `<div>` give balanced output at most 100 levels deep.
- [ ] **Step 2: Run** `blood test clean_tests.blood`. Expected: refused, `clean` is unknown.
- [ ] **Step 3: Implement.** Keep a stack of open allowed tags. A closing tag closes everything above its match, and is ignored without one. All text and attribute values are escaped. A link is allowed only if it parses after resolving and its scheme is on the list. A dropped element inside another of the same name must not end the drop early.
- [ ] **Step 4: Run again.** Expected: all pass.
- [ ] **Step 5: Add random tests** built from pieces such as `<`, `>`, `"`, `&#`, `<svg`, `<a href=`, `javascript:`, `</p`, `<!--`, and check for each output: no trap; tokenizing it gives only allowed tags and attributes; every `<` starts an allowed tag; `clean(clean(x)) == clean(x)`. Run with `--fuzz 60s`. Every failure found becomes a named test.
- [ ] **Step 6: Check in a real browser parser.** Build a throwaway program that cleans stdin. Feed it the OWASP filter evasion cases and the 61 saved pages, and load each result in Chromium through Playwright, offline. Expected: no dialog, no network request except images, no element or attribute outside the lists above. Record the result in `docs/trials.md`.
- [ ] **Step 7:** `mise run check`, commit `feat: sanitise article HTML`.

### Task 3: Feed links in a page

**Files:** Create `discover.blood`, `discover_tests.blood`.

**Interfaces:**
- Produces: `reader.discover.feed_links(html: str, base: str) -> Vec<str>`; absolute addresses in page order, no repeats.
- Produces: `reader.discover.common_paths(base: str) -> Vec<str>`: `/feed`, `/rss`, `/atom.xml`, `/feed.xml`, `/rss.xml`, `/index.xml` at the site's root.

- [ ] **Step 1: Write failing tests:** a `<link rel="alternate" type="application/rss+xml" href="/feed">` is found and made absolute; also `atom+xml` and `feed+json`; `rel="Alternate nofollow"` counts; `rel=stylesheet` and `type="text/html"` do not; `javascript:` addresses are left out; `<base href>` is respected.
- [ ] **Step 2: Run** and see it refused. **Implement** with `reader.html.tokenize`. **Run** and see it pass.
- [ ] **Step 3:** `mise run check`, commit `feat: find feed links in a page`.

### Task 4: The feed parser

**Files:** Create `feed.blood`, `feed_tests.blood`, `testdata/feeds/*`. Modify `package.blood` (add `xml`).

**Interfaces:**
- Consumes: `encoding.to_text`, `date.parse`, `clean.clean`, `clean.snippet`.
- Produces, both `@derive(std.Json)`:

```
Item { key: str, link: str, title: str, author: str, published: Option<i64>, html: str, text: str,
       snippet: str, image: str, audio: str, minutes: u32 }
Feed { title: str, link: str, ttl_minutes: u32, items: Vec<Item> }
```

- Produces: `reader.feed.parse(body: [u8], content_type: str, url: str) -> Result<Feed, FeedError>`, with `FeedError { NotAFeed, UnknownEncoding, Malformed { why: str } }`.

Rules:
- `key`: GUID or Atom id, else link, else the hex BLAKE3 of title and content. If two items share a key but not a link, those items use their links.
- Content: `content:encoded`, else Atom `content`, else `description` or `summary`. Title is plain text; an empty title becomes the first 80 characters of the text.
- Atom link: `rel="alternate"` or none. RSS link: `link`, else a GUID that is an `http(s)` address, unless `isPermaLink="false"`.
- Author: `author`, `dc:creator` or Atom `author/name`. Date: `pubDate`, `dc:date`, `published`, then `updated`.
- `minutes` is words divided by 220, rounded up, at least 1. `audio` is the first `audio/*` enclosure.
- At most the first 500 items are kept. **(call)**

- [ ] **Step 1: Write one fixture and one failing test per case,** asserting every field of the first item: RSS 2.0, Atom with `xhtml` content, RDF 1.0, JSON Feed 1.1, RSS in Windows-1251.
- [ ] **Step 2: Write failing tests for broken input:** same GUID on three items with different links gives three keys; a feed cut off inside item 3 gives 2 items; `&nbsp;` and a bare `&` in a title do not lose the item; an HTML page gives `.NotAFeed`; an empty body gives `.NotAFeed`; a namespace prefix other than `content:` for the same address works; a DOCTYPE with entity definitions is not expanded; 600 items give 500.
- [ ] **Step 3: Run** `blood test feed_tests.blood`. Expected: refused, `parse` is unknown.
- [ ] **Step 4: Implement** on `xml.Scanner`. When the scanner fails, keep the finished items, or return `.Malformed` if there are none. If `xml` rejects a bare `&`, escape it before scanning.
- [ ] **Step 5: Run again.** Expected: all pass. Add a random test over feed pieces (no trap) and run it with `--fuzz 60s`.
- [ ] **Step 6: Try real feeds.** Fetch the 65 public feeds of part 1 and parse them. Expected: every one that Python's `xml.etree` accepts gives the same item count (up to 500). Record it in `docs/trials.md`.
- [ ] **Step 7:** `mise run check`, commit `feat: parse feeds`.

### Task 5: `reader parse`

**Files:** Modify `main.blood`, `main_tests.blood`. Create `parse.blood`, `parse_tests.blood`.

**Interfaces:**
- Produces: the command `reader parse feed URL CONTENT_TYPE`, body on stdin. Exit 0 with a `Feed` as JSON on stdout, exit 3 with one line on stderr when the feed is not usable, exit 2 for wrong arguments.
- Produces: `reader.parse.in_child(program: str, body: [u8], content_type: str, url: str) -> Result<reader.feed.Feed, str>` needs `reader.child.Runner`; the error is a sentence for the user.

- [ ] **Step 1: Write failing tests with a fake `Runner`:** exit 0 with JSON gives the feed; exit 3 gives the stderr line; a trap, a timeout, too much output and invalid JSON each give a different sentence and never a trap.
- [ ] **Step 2: Run,** see it refused, **implement,** see it pass. Limits: 10 seconds and 50 MB of output.
- [ ] **Step 3: Check the real binary:** `build/reader parse feed https://example.org text/xml < testdata/feeds/rss.xml` prints JSON and exits 0; with an HTML page it exits 3.
- [ ] **Step 4:** `mise run check`, commit `feat: parse feeds in a child process`.

### Task 6: The store

**Files:** Create `store.blood`, `store_tests.blood`.

**Interfaces:**
- Consumes: `reader.feed.Feed`.
- Produces, all in `reader.store` and needing `sql.Db`:

```
migrations() -> Vec<sql.Migration>
Due { id: i64, url: str, etag: str, last_modified: str, errors: u32 }
due(now: i64, limit: u32) -> Vec<Due>
save(feed_id: i64, feed: Feed, etag: str, last_modified: str, next_check: i64, now: i64)
unchanged(feed_id: i64, next_check: i64, now: i64)
failed(feed_id: i64, why: str, next_check: i64, now: i64)
clean_up(now: i64)
heartbeat(now: i64)
```

Tables: those in the spec's Data section except `app_passwords`, `sync_tokens` and `entry_full`, which arrive with the parts that use them. Plus:
- `feeds`: `body_at` (last time a body was stored), `orphaned_at`.
- `entries`: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `UNIQUE(feed_id, key)`, `hash`, `first_seen`, `last_seen`, `revision`.
- `revision(value)`: one row. Each `save` or `clean_up` that changes articles raises it by 1 and marks the changed rows with it.
- `deleted_entries(id, revision)`: for the search index.
- `worker(last_run)`: one row, for `/healthz`.

- [ ] **Step 1: Write failing tests** on in-memory SQLite:
  - `save` twice with the same feed: same rows, `revision` unchanged the second time
  - a changed article keeps its id, its read state and its `published`, and gets a new `revision`
  - no date gives `first_seen`; a date after `now` gives `now`
  - `due` returns only feeds that have a subscriber and `next_check <= now`, oldest first
  - `failed` adds 1 to the error count and keeps all articles; `save` and `unchanged` set it back to 0
- [ ] **Step 2: Write failing tests for `clean_up`:**
  - an article still in the feed's latest body (`last_seen = body_at`) is never deleted, however old, also after a year of `unchanged`
  - gone from the feed for 91 days and read by all: deleted, with its body and state, and listed in `deleted_entries`
  - the same but starred: kept; the same but unread for one of two users: kept until 181 days
  - a feed without subscribers gets `orphaned_at`, and is deleted 30 days later unless an article is starred; a new subscriber clears `orphaned_at`
- [ ] **Step 3: Run** `blood test store_tests.blood`. Expected: refused.
- [ ] **Step 4: Implement.** `save` is one transaction and passes all items as one JSON value read with `json_each`. `clean_up` is one statement per table.
- [ ] **Step 5: Run again.** Expected: all pass.
- [ ] **Step 6: Measure** with 100,000 generated articles on disk: `save` of 50 items under 50 ms, `due` under 5 ms, `clean_up` under 1 s. If one is slower, look at its query plan and add an index.
- [ ] **Step 7:** `mise run check`, commit `feat: store feeds and articles`.

### Task 7: The search file

**Files:** Create `search.blood`, `search_tests.blood`.

**Interfaces:**
- Produces: `reader.search.query(typed: str) -> str`: each word in double quotes with inner quotes doubled; empty for no words.
- Produces: `reader.search.catch_up(main: sql.Db, index: sql.Db) -> u64`, the number of articles brought up to date. If Blood allows only one `Db` in scope, pass the batch between two functions instead.

The search file has the `entry_search` table from `docs/trials.md` and one row `done(revision, entry_id)`. `catch_up` takes at most 200 articles after `done` in the order `(revision, id)`, replaces them in the index and moves `done` in the same transaction. It then removes those in `deleted_entries`, and only afterwards deletes these from the main database.

- [ ] **Step 1: Write failing tests:** new articles are found; a changed title is found and the old one is not; a deleted article is not found; stopping after the index commit and running again changes nothing; an empty index file is rebuilt completely; 450 articles with the same revision are all indexed.
- [ ] **Step 2: Write failing tests for `query`:** `c++ "quoted`, `AND`, `*`, `привет` and an empty string all run without an SQL error.
- [ ] **Step 3: Run,** see them refused, **implement,** see them pass.
- [ ] **Step 4:** `mise run check`, commit `feat: keep the search index up to date`.

### Task 8: The worker

**Files:** Create `schedule.blood`, `work.blood` and tests. Modify `main.blood`, `fetch.blood`, `fetch_tests.blood`.

**Interfaces:**
- Consumes: everything above.
- Produces: `reader.schedule.next_check(now: i64, errors: u32, ttl_minutes: u32, headers: reader.fetch.Response) -> i64`
- Produces: `reader.work.round(settings: Settings) -> u64`, one pass over the due feeds, and the command `reader work`, which repeats it every 15 seconds.
- Settings: `READER_DATA` (folder, required), `READER_PRIVATE_HOSTS` (separated by commas).

- [ ] **Step 1: Write failing schedule tests:** default 60 minutes; `ttl` 180 gives 180; `ttl` 5 gives 60; `Cache-Control: max-age=7200` gives 120; `Retry-After` in seconds and as a date; everything at most 24 hours; 1, 2 and 10 errors give 2, 4 and 24 hours; garbage headers give 60 minutes.
- [ ] **Step 2: Write a failing fetch test:** the 30 seconds count for the whole fetch, redirects included. Today they count per redirect. Implement it.
- [ ] **Step 3: Write failing settings tests:** `NAS.lan`, `nas.lan.` and `[fd00::1]` in `READER_PRIVATE_HOSTS` match as `parse_target` spells them.
- [ ] **Step 4: Write failing worker tests** with a fake `Runner` and fake DNS: 200 stores articles; 304 only moves `next_check`; 404 and a refused address record a readable error and keep the articles; a trap in the parse child is recorded on that feed while the feed after it is stored; 20 due feeds on one host never overlap; 20 on different hosts never exceed 8 at once; a full disk or a locked database is logged and the loop goes on.
- [ ] **Step 5: Run,** see them refused, **implement,** see them pass. Each round: due feeds, `catch_up`, `heartbeat`; `clean_up` once a day.
- [ ] **Step 6: Remove `unwired_export`** from `blood-lint.json` if only `extract` and part 3's functions remain unused; otherwise keep it and note why in the commit.
- [ ] **Step 7:** `mise run check`, commit `feat: keep feeds up to date`.

### Task 9: Try it for real

**Files:** Modify `docs/trials.md`, `docs/superpowers/plans/2026-12-27-roadmap.md`.

- [ ] **Step 1: Real feeds.** Make a database in `trials/private/`, insert one user and the feeds with `sqlite3`: the owner's `feeds.opml` if it is there, else the 65 public ones. Run `build/reader work` for two rounds. Expected: every feed has articles or a readable error, the second round is mostly 304, memory stays under 200 MB.
- [ ] **Step 2: Hostile feeds.** Add feeds from a local test server: one that hangs, one of 20 MB, one that is a gzip bomb, one redirecting to `127.0.0.1`, one with broken XML. Expected: each has its own error, and all real feeds are still updated.
- [ ] **Step 3: Kill it.** 20 rounds of `kill -9` at random moments while all feeds are due, about 1 minute in total. Expected: `integrity_check` is ok on both files, no article twice, and after one quiet round every article is in the index.
- [ ] **Step 4:** Write the numbers in `docs/trials.md`, mark part 2 done in the roadmap, run all checks, commit `docs: record feed engine results`.
