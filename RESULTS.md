# Results

Every number below has the command that produced it printed beside it.

## Functional eval — 8/8

```
$ python eval_queries.py
PASS  multi-column CREATE TABLE + typed columns parsed
PASS  column projection returns only requested columns
PASS  WHERE on a non-key column does a filtered full scan
PASS  UPDATE with multiple SET assignments
PASS  two independent tables don't cross-contaminate
PASS  querying an unknown table raises instead of returning garbage
PASS  DELETE with no matching WHERE affects zero rows
PASS  string and numeric literals round-trip through the tokenizer

8/8 passed
```

## End-to-end path — all assertions green

```
$ python test_engine.py
OK - all assertions passed
```

One path, chosen to cross every layer at once: create a table, 10 inserts
under a deliberately small max-keys-per-node so the B-tree is forced through
multiple root splits, a point lookup by rowid, an update, a delete, a
rollback verified to leave no trace, and a commit verified to survive
re-opening the `.db` and `.wal` files in a fresh `Database` instance.

Both suites ran clean on their first full pass on 2026-08-21 and were re-run
on 2026-08-27 with the same result. No bugs surfaced in either pass.

## What is *not* measured

This matters more than the passing counts, and is stated here rather than
left for a reader to discover:

- **No performance figure.** There is no comparison against SQLite or any
  other engine, and none is claimed. The B+tree gives O(log n) rowid lookup
  by construction; that has not been timed against an alternative.
- **No crash test.** Recovery is verified by closing and re-opening the files
  cleanly. Nothing kills the process mid-flush, so the redo path is argued
  from the no-steal policy and exercised on the reopen path — not proven
  against a real interrupted write.
- **No concurrency.** One transaction is active at a time by design. There is
  no isolation-level test because there are no concurrent readers to isolate.
- **Type enforcement is absent, not passing.** `CREATE TABLE` records column
  types and never checks them; the eval asserts the types are *parsed*, which
  is a weaker claim than it may read as.

The correctness demonstrated here is structural — the engine does what it
says across storage, parsing, transactions and recovery-by-reopen. It is not
a benchmark result.
