"""End-to-end smoke test — the one runnable check for the whole engine.
Not a unit-per-function suite: drives it exactly like the REPL would.
"""
import os
import tempfile

from cli import Database, execute
from parser import Parser, tokenize


def run(db, sql):
    return execute(db, Parser(tokenize(sql)).parse())


def test_engine():
    tmp = tempfile.mkdtemp()
    db_path = os.path.join(tmp, "data.db")
    wal_path = os.path.join(tmp, "data.wal")

    db = Database(db_path, wal_path)
    run(db, "CREATE TABLE users (id int, name text)")

    # enough inserts to force multiple B-tree splits (MAX_KEYS = 3)
    for i in range(10):
        rowid = run(db, f"INSERT INTO users (name) VALUES ('name{i}')")
        assert rowid == i + 1, rowid

    rows = run(db, "SELECT * FROM users")
    assert len(rows) == 10, rows
    assert [r["name"] for r in rows] == [f"name{i}" for i in range(10)]

    # point lookup goes through btree.search, not a full scan
    row = run(db, "SELECT * FROM users WHERE rowid = 5")
    assert len(row) == 1 and row[0]["name"] == "name4", row

    assert run(db, "UPDATE users SET name = 'changed' WHERE rowid = 5") == 1
    row = run(db, "SELECT * FROM users WHERE rowid = 5")
    assert row[0]["name"] == "changed", row

    assert run(db, "DELETE FROM users WHERE rowid = 5") == 1
    assert run(db, "SELECT * FROM users WHERE rowid = 5") == []
    assert len(run(db, "SELECT * FROM users")) == 9

    # rollback discards the write entirely
    run(db, "BEGIN")
    run(db, "INSERT INTO users (name) VALUES ('doomed')")
    run(db, "ROLLBACK")
    assert len(run(db, "SELECT * FROM users")) == 9

    # commit survives a fresh process re-opening the same files
    run(db, "BEGIN")
    run(db, "INSERT INTO users (name) VALUES ('kept')")
    run(db, "COMMIT")

    db2 = Database(db_path, wal_path)
    rows2 = run(db2, "SELECT * FROM users")
    assert len(rows2) == 10, rows2
    assert any(r["name"] == "kept" for r in rows2)
    assert not any(r["name"] == "doomed" for r in rows2)

    print("OK — all assertions passed")


if __name__ == "__main__":
    test_engine()
