# Experiment results

| Experiment | Pass mark | Measured | Verdict |
|---|---|---|---|
| 1. Two processes, one database | No error, nothing lost, integrity ok, p95 read under 100 ms | 20,000 commits from two writers at once, then 20 rounds of `kill -9`: 0 lost, 0 half-written, `integrity_check` ok (checked with the real `sqlite3`). p95 read 31 ms, worst 34 ms, while both wrote | **Pass.** `serve` and `work` share the database |
| 2. Search at 100,000 articles | | | |
| 3. Full articles from 30 pages | | | |
| 4. Child processes and curl | | | |
