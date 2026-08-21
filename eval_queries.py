"""Functional eval: realistic query scenarios scored pass/fail, beyond the
single end-to-end path test_engine.py already covers.
"""
import os
import tempfile

from cli import Database, execute
from parser import Parser, tokenize


def run(db, sql):
    return execute(db, Parser(tokenize(sql)).parse())


def new_db():
    tmp = tempfile.mkdtemp()
    return Database(os.path.join(tmp, "data.db"), os.path.join(tmp, "data.wal"))


CASES = []


def case(name):
    def wrap(fn):
        CASES.append((name, fn))
        return fn
    return wrap


@case("multi-column CREATE TABLE + typed columns parsed")
def _(db):
    run(db, "CREATE TABLE products (id int, name text, price float)")
    run(db, "INSERT INTO products (name, price) VALUES ('widget', 9.99)")
    row = run(db, "SELECT * FROM products")[0]
    assert row["name"] == "widget" and row["price"] == 9.99, row


@case("column projection returns only requested columns")
def _(db):
    run(db, "CREATE TABLE t (a int, b int)")
    run(db, "INSERT INTO t (a, b) VALUES (1, 2)")
    row = run(db, "SELECT a FROM t")[0]
    assert set(row.keys()) == {"a"}, row


@case("WHERE on a non-key column does a filtered full scan")
def _(db):
    run(db, "CREATE TABLE t (name text)")
    run(db, "INSERT INTO t (name) VALUES ('alice')")
    run(db, "INSERT INTO t (name) VALUES ('bob')")
    rows = run(db, "SELECT * FROM t WHERE name = 'bob'")
    assert len(rows) == 1 and rows[0]["name"] == "bob", rows


@case("UPDATE with multiple SET assignments")
def _(db):
    run(db, "CREATE TABLE t (a int, b int)")
    run(db, "INSERT INTO t (a, b) VALUES (1, 1)")
    run(db, "UPDATE t SET a = 9, b = 9 WHERE rowid = 1")
    row = run(db, "SELECT * FROM t WHERE rowid = 1")[0]
    assert row["a"] == 9 and row["b"] == 9, row


@case("two independent tables don't cross-contaminate")
def _(db):
    run(db, "CREATE TABLE x (v int)")
    run(db, "CREATE TABLE y (v int)")
    run(db, "INSERT INTO x (v) VALUES (1)")
    assert run(db, "SELECT * FROM y") == []


@case("querying an unknown table raises instead of returning garbage")
def _(db):
    try:
        run(db, "SELECT * FROM nope")
        assert False, "expected an error"
    except ValueError:
        pass


@case("DELETE with no matching WHERE affects zero rows")
def _(db):
    run(db, "CREATE TABLE t (v int)")
    run(db, "INSERT INTO t (v) VALUES (1)")
    affected = run(db, "DELETE FROM t WHERE v = 999")
    assert affected == 0
    assert len(run(db, "SELECT * FROM t")) == 1


@case("string and numeric literals round-trip through the tokenizer")
def _(db):
    run(db, "CREATE TABLE t (label text, n int)")
    run(db, "INSERT INTO t (label, n) VALUES ('has spaces', 42)")
    row = run(db, "SELECT * FROM t")[0]
    assert row["label"] == "has spaces" and row["n"] == 42, row


def main():
    passed = 0
    for name, fn in CASES:
        db = new_db()
        try:
            fn(db)
            print(f"PASS  {name}")
            passed += 1
        except Exception as e:
            print(f"FAIL  {name} -- {e!r}")
    print(f"\n{passed}/{len(CASES)} passed")
    return passed == len(CASES)


if __name__ == "__main__":
    import sys
    sys.exit(0 if main() else 1)
