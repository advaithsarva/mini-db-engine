# Observed session log — mini_db_engine

What actually happened in this terminal, in order.

## 1. Scaffolding only — no execution/testing done for this project
```
mkdir -p mini_db_engine
mv databases_mini_db_engine.md mini_db_engine/CLAUDE.md
```

## 2. Edited CLAUDE.md
- Tech stack line changed from "Python (or Rust for performance)" to "Python" per user's choice — Rust dropped, Python-only.

## 3. Files written
All pseudocode stubs (bodies are `...` or comments describing the logic, nothing executable):
- `storage.py` — `Pager` (4KB page read/write/allocate), `BTreePage` (find/insert/split), `BTree` (search/insert/delete).
- `wal.py` — `WriteAheadLog` (begin/write/commit/rollback/recover).
- `buffer_pool.py` — `BufferPool`, LRU via `OrderedDict`.
- `parser.py` — hand-rolled tokenizer + recursive-descent `Parser` for SELECT/INSERT/UPDATE/DELETE/CREATE TABLE.
- `transaction.py` — `TransactionManager` (begin/commit/rollback, read-committed only).
- `cli.py` — REPL wiring the above together, `execute()` dispatch by AST type.

## State at end of session 1
Nothing runs. No B-tree logic implemented, no file I/O tested, no WAL tested, no parser tested. This is scaffolding only.

## Session 2 — implemented and verified (ponytail full)
All six files replaced with working code; ran `test_engine.py` (end-to-end
smoke test: create table, 10 inserts forcing multiple B-tree splits, point
lookup by rowid, update, delete, rollback discards a write, commit survives
reopening the db+wal files) — passed. Also piped a few statements through
`cli.repl()` to confirm the REPL loop itself works.

Deliberate simplifications (see `ponytail:` comments in each file for the why/upgrade-path):
- `storage.py` — B-tree nodes are pickled dicts padded to 4KB, not a hand-rolled binary cell layout. B+tree-lite (leaves hold the data, internal nodes hold routing-key copies); no sibling links; delete has no merge/borrow rebalancing.
- `wal.py` — JSON-lines + base64 records instead of a custom binary format. No-steal/force-at-commit buffer policy, so the WAL only logs after-images (redo-only recovery, no undo needed).
- `buffer_pool.py` — LRU via `OrderedDict`; won't evict dirty pages (matches no-steal), so it grows past capacity rather than break durability if everything's dirty.
- `transaction.py` — single active transaction at a time (matches one-statement-at-a-time REPL usage), no MVCC.
- `parser.py` — WHERE supports one `col = value` clause only, no AND/OR/inequality.
- `cli.py` — catalog (tables/columns/root_page/next_rowid) lives on page 0 as a pickled dict; rows keyed by an auto-incrementing rowid (no user-declared PRIMARY KEY); statements outside an explicit BEGIN auto-commit individually.

Not done / explicitly out of scope: type enforcement on CREATE TABLE column types, secondary indexes (only the rowid key is B-tree-indexed; WHERE on other columns is a full scan), simulated crash-mid-flush recovery test (only the normal reopen path is exercised).
