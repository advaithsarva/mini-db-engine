# mini-db-engine

A minimal but real relational database engine written from scratch in Python.
No SQLite, no ORM, no external database library — page-based storage over raw
file I/O, a B+tree-lite index, a write-ahead log with crash recovery, an LRU
buffer pool, a hand-rolled recursive-descent SQL parser, and transactions,
wired together behind a REPL.

Standard library only: `pickle`, `bisect`, `json`, `base64`,
`collections.OrderedDict`.

## The invariant

**A committed transaction survives a close and re-open of the database files;
a rolled-back one leaves no trace.**

Enforced by a no-steal / force-at-commit buffer policy — dirty pages never
reach disk before commit, and commit flushes them synchronously — and pinned
by a test that commits, drops the `Database` object, re-opens the `.db` and
`.wal` files in a fresh instance, and reads the rows back.

## Quick start

```
python cli.py demo.db
```

```sql
CREATE TABLE users (id INT, name TEXT, age INT);
INSERT INTO users VALUES (1, 'ada', 36);
SELECT name FROM users WHERE rowid = 1;
BEGIN;
UPDATE users SET age = 37 WHERE rowid = 1;
ROLLBACK;
```

Outside an explicit `BEGIN`, every statement autocommits. Inside one, reads
are read-committed and a single transaction is active at a time.

## Architecture

```
cli.py               REPL, Database class: catalog + statement dispatch
   |
   +-- parser.py         tokenizer + recursive-descent parser -> AST dict
   +-- transaction.py    TransactionManager (begin/commit/rollback)
   +-- wal.py            WriteAheadLog (JSON-lines + base64, redo-only)
   +-- buffer_pool.py    BufferPool (LRU via OrderedDict, dirty-page tracking)
   +-- storage.py        Pager (4KB page file I/O) + BTree
```

The catalog — table name to columns, root page, next rowid — lives pickled on
page 0. Each table is its own B+tree-lite keyed by an auto-incrementing rowid.
`WHERE rowid = N` goes straight through `BTree.search` in O(log n); every
other predicate is a full `BTree.scan` filtered in Python.

**Why recovery is redo-only.** Under no-steal, an uncommitted transaction can
never have written a page to disk, so there is nothing to undo. That cuts the
WAL down to after-images alone and removes the undo path entirely — the part
of recovery that is easiest to get wrong.

## SQL supported

`CREATE TABLE` (typed columns, recorded but not enforced), `INSERT`,
`SELECT` (column projection or `*`), `UPDATE` (multiple `SET` assignments),
`DELETE`, `BEGIN` / `COMMIT` / `ROLLBACK`.

`WHERE` supports exactly one `column = value` clause.

## Tests

```
python test_engine.py     # end-to-end path, including close-and-reopen
python eval_queries.py    # 8 scored functional cases
```

Both pass. See [RESULTS.md](RESULTS.md) for what is measured and what is not.

## Limitations

Stated plainly, because each one is a real ceiling rather than an oversight:

- Only the rowid is indexed. `WHERE` on any other column is an unindexed full
  table scan, and there is no way to declare a secondary index.
- `WHERE` takes one `column = value` clause — no `AND`/`OR`, no inequality,
  no `LIKE`.
- Delete removes keys from their leaf with no merge or borrow rebalancing,
  so a heavily-deleted tree stays sparse.
- No user-declared `PRIMARY KEY`; rows are keyed by auto-incrementing rowid.
- `CREATE TABLE` column types are recorded and never enforced.
- Recovery is exercised only on the normal reopen path. **No test simulates a
  crash mid-flush**, so the WAL's redo path is verified by construction and by
  the reopen test, not by an actual interrupted write.
- **The page format is `pickle`, so a database file is executable code.**
  `BTreeNode.to_bytes`/`from_bytes` serialise each node with `pickle`, which
  keeps the node code to two methods and is the right trade for a teaching
  engine. It also means opening a `.db` file somebody else produced runs
  whatever they put in it. Only ever open files this engine wrote. Swapping
  the page codec for `struct` is the fix if that ever stops being true.
