"""Regression tests for INSERT without a column list (Phase D finding, 2026-12-03).

Bug: the README quick start `INSERT INTO users VALUES (...)` was rejected by the
parser ("expected OP '('"), and the engine's fallback for a missing column list
would have zipped the catalog's [name, type] pairs as row keys. The README
example also gave 2 values for a 3-column table.
"""
import os
import re
import tempfile

import pytest

from cli import Database, execute
from parser import Parser, tokenize


def run(db, sql):
    return execute(db, Parser(tokenize(sql)).parse())


def fresh_db():
    tmp = tempfile.mkdtemp()
    return Database(os.path.join(tmp, "data.db"), os.path.join(tmp, "data.wal"))


def test_readme_quick_start_runs_as_written():
    readme = open(os.path.join(os.path.dirname(__file__), "README.md"), encoding="utf-8").read()
    block = re.search(r"```sql\n(.*?)```", readme, re.S).group(1)
    db = fresh_db()
    results = [run(db, stmt) for stmt in (s.strip() for s in block.split(";")) if stmt]
    assert results[2] == [{"name": "ada"}], results


def test_insert_without_column_list_uses_declared_order():
    db = fresh_db()
    run(db, "CREATE TABLE users (id INT, name TEXT, age INT)")
    run(db, "INSERT INTO users VALUES (1, 'ada', 36)")
    assert run(db, "SELECT * FROM users") == [{"rowid": 1, "id": 1, "name": "ada", "age": 36}]


def test_value_count_must_match_columns():
    db = fresh_db()
    run(db, "CREATE TABLE users (id INT, name TEXT, age INT)")
    with pytest.raises(ValueError, match="2 values for 3 columns"):
        run(db, "INSERT INTO users VALUES ('ada', 36)")
    with pytest.raises(ValueError, match="1 values for 2 columns"):
        run(db, "INSERT INTO users (id, name) VALUES (1)")
