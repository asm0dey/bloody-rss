# Experiment results

| Experiment | Pass mark | Measured | Verdict |
|---|---|---|---|
| 1. Two processes, one database | No error, nothing lost, integrity ok, p95 read under 100 ms | 20,000 commits from two writers at once, then 20 rounds of `kill -9`: 0 lost, 0 half-written, `integrity_check` ok (checked with the real `sqlite3`). p95 read 18 ms, worst 27 ms, while both wrote | **Pass**, with `trusted: true`. `serve` and `work` share the database |
| 2. Search at 100,000 articles | Known rows found, no error from typed text, p95 under 100 ms, one article indexed in under 20 ms | Only the user's feeds, newest first: p95 36 ms, worst 47 ms. Match counts equal real SQLite's. Indexing one article: p95 2.9 ms. 295 MB articles, 193 MB index | **Pass**, but only with the layout below |
| 3. Full articles from 30 pages | | | |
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
