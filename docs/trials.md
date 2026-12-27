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
