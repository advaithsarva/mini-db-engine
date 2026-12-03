"""ZERO UI Local Web Workbench for mini-db-engine.

Pure Python stdlib (http.server + json + threading + argparse).
Imports cli.Database, cli.execute, parser, storage, and eval_queries directly.

    python ui.py --port 8000 --no-browser
"""

from __future__ import annotations

import argparse
import functools
import json
import mimetypes
import os
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cli as db_cli  # noqa: E402
import eval_queries  # noqa: E402
import parser as sql_parser  # noqa: E402
import storage  # noqa: E402

UI_DIR = os.path.join(ROOT, "ui")

SAMPLE_SCRIPTS = [
    {
        "id": "products-crud",
        "title": "Products CRUD + Projection",
        "source": "eval_queries.py",
        "sql": (
            "CREATE TABLE products (id int, name text, price float);\n"
            "INSERT INTO products (name, price) VALUES ('widget', 9.99);\n"
            "INSERT INTO products (name, price) VALUES ('sensor', 24.5);\n"
            "SELECT * FROM products;"
        ),
    },
    {
        "id": "btree-splits",
        "title": "Force B+Tree Leaf & Root Splits (MAX_KEYS=3)",
        "source": "test_engine.py",
        "sql": (
            "CREATE TABLE users (id int, name text);\n"
            "INSERT INTO users (name) VALUES ('ada');\n"
            "INSERT INTO users (name) VALUES ('alan');\n"
            "INSERT INTO users (name) VALUES ('grace');\n"
            "INSERT INTO users (name) VALUES ('edsger');\n"
            "INSERT INTO users (name) VALUES ('barbara');\n"
            "INSERT INTO users (name) VALUES ('donald');\n"
            "SELECT * FROM users WHERE rowid = 4;"
        ),
    },
    {
        "id": "update-multi-set",
        "title": "Multiple SET UPDATE + Filtered Scan",
        "source": "eval_queries.py",
        "sql": (
            "CREATE TABLE metrics (a int, b int);\n"
            "INSERT INTO metrics (a, b) VALUES (1, 1);\n"
            "UPDATE metrics SET a = 9, b = 9 WHERE rowid = 1;\n"
            "SELECT * FROM metrics WHERE rowid = 1;"
        ),
    },
    {
        "id": "txn-rollback",
        "title": "Transaction BEGIN / ROLLBACK (No-Steal Proof)",
        "source": "test_engine.py",
        "sql": (
            "CREATE TABLE ledger (item text, qty int);\n"
            "INSERT INTO ledger (item, qty) VALUES ('committed', 10);\n"
            "BEGIN;\n"
            "INSERT INTO ledger (item, qty) VALUES ('rolled_back', 99);\n"
            "ROLLBACK;\n"
            "SELECT * FROM ledger;"
        ),
    },
    {
        "id": "delete-filter",
        "title": "WHERE Non-Key Scan + DELETE",
        "source": "eval_queries.py",
        "sql": (
            "CREATE TABLE people (name text);\n"
            "INSERT INTO people (name) VALUES ('alice');\n"
            "INSERT INTO people (name) VALUES ('bob');\n"
            "DELETE FROM people WHERE name = 'alice';\n"
            "SELECT * FROM people;"
        ),
    },
]


def _safe_guess_type(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    table = {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
    }
    if ext in table:
        return table[ext]
    try:
        ctype, _ = mimetypes.guess_type(path)
        return ctype or "application/octet-stream"
    except PermissionError:
        return "application/octet-stream"


def _split_statements(sql_text: str) -> list[str]:
    """Split semicolon-delimited SQL statements while respecting single quotes."""
    stmts = []
    buf = []
    in_quote = False
    for ch in sql_text:
        if ch == "'":
            in_quote = not in_quote
            buf.append(ch)
        elif ch == ";" and not in_quote:
            s = "".join(buf).strip()
            if s:
                stmts.append(s)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    return stmts


def _walk_btree(db: db_cli.Database, root_page: int) -> list[dict]:
    """Inspect all nodes in a table's B+tree starting from root_page."""
    nodes = []
    visited = set()

    def visit(page_num: int, depth: int):
        if page_num in visited:
            return
        visited.add(page_num)
        node = storage.BTreeNode.from_bytes(db.pool.get_page(page_num))
        entry = {
            "page": page_num,
            "depth": depth,
            "is_leaf": bool(node.is_leaf),
            "keys": list(node.keys),
            "key_count": len(node.keys),
        }
        if node.is_leaf:
            entry["values_preview"] = [
                {"rowid": k, **v} if isinstance(v, dict) else {"rowid": k, "value": v}
                for k, v in zip(node.keys, node.values or [])
            ]
        else:
            entry["children"] = list(node.children or [])
        nodes.append(entry)
        if not node.is_leaf:
            for child in node.children or []:
                visit(child, depth + 1)

    visit(root_page, 0)
    return nodes


class EngineWorkbench:
    def __init__(self, db_path: str | None = None, wal_path: str | None = None):
        self._lock = threading.Lock()
        self._tmp_dir = None
        if db_path and wal_path:
            self.db_path = db_path
            self.wal_path = wal_path
        else:
            self._tmp_dir = tempfile.mkdtemp(prefix="minidb_ui_")
            self.db_path = os.path.join(self._tmp_dir, "workbench.db")
            self.wal_path = os.path.join(self._tmp_dir, "workbench.wal")
        self.db = db_cli.Database(self.db_path, self.wal_path)

    def _close_files(self):
        try:
            self.db.pager.file.close()
        except Exception:
            pass
        try:
            self.db.wal.file.close()
        except Exception:
            pass

    def reset(self) -> dict:
        with self._lock:
            self._close_files()
            for p in (self.db_path, self.wal_path):
                if os.path.exists(p):
                    os.remove(p)
            self.db = db_cli.Database(self.db_path, self.wal_path)
            return self._snapshot_unlocked()

    def reopen(self) -> dict:
        with self._lock:
            self._close_files()
            self.db = db_cli.Database(self.db_path, self.wal_path)
            return self._snapshot_unlocked()

    def _read_wal_unlocked(self) -> list[dict]:
        records = []
        if os.path.exists(self.wal_path):
            with open(self.wal_path, "r", encoding="utf-8") as f:
                for idx, line in enumerate(f, start=1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    entry = {
                        "lsn": idx,
                        "type": rec.get("type", "UNKNOWN"),
                        "txn_id": rec.get("txn_id"),
                    }
                    if "page_num" in rec:
                        entry["page_num"] = rec["page_num"]
                    if "after" in rec:
                        entry["after_b64_len"] = len(rec["after"])
                    records.append(entry)
        return records[-80:]

    def _snapshot_unlocked(self) -> dict:
        cat = self.db._get_catalog()
        tables = []
        for name, meta in cat.get("tables", {}).items():
            bt = storage.BTree(self.db.pager, self.db.pool, meta["root_page"])
            row_count = sum(1 for _ in bt.scan())
            nodes = _walk_btree(self.db, meta["root_page"])
            max_depth = max((n["depth"] for n in nodes), default=0)
            tables.append(
                {
                    "name": name,
                    "columns": list(meta["columns"]),
                    "root_page": meta["root_page"],
                    "next_rowid": meta["next_rowid"],
                    "row_count": row_count,
                    "tree_height": max_depth + 1,
                    "node_count": len(nodes),
                    "nodes": nodes,
                }
            )
        wal_records = self._read_wal_unlocked()
        return {
            "db_path": os.path.basename(self.db_path),
            "page_size": storage.PAGE_SIZE,
            "max_keys": storage.MAX_KEYS,
            "num_pages": self.db.pager.num_pages,
            "active_txn": self.db.txn_mgr.active_txn,
            "buffer_pool": {
                "capacity": self.db.pool.capacity,
                "cached_pages": list(self.db.pool.frames.keys()),
                "dirty_pages": sorted(self.db.pool.dirty),
            },
            "tables": tables,
            "wal_count": len(wal_records),
            "wal": wal_records,
        }

    def snapshot(self) -> dict:
        with self._lock:
            return self._snapshot_unlocked()

    def execute_sql(self, sql_text: str) -> dict:
        stmts = _split_statements(sql_text or "")
        if not stmts:
            raise ValueError("Enter at least one SQL statement.")
        outputs = []
        with self._lock:
            for stmt in stmts:
                t0 = time.perf_counter()
                try:
                    tokens = sql_parser.tokenize(stmt)
                    ast = sql_parser.Parser(tokens).parse()
                    res = db_cli.execute(self.db, ast)
                    elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
                    outputs.append(
                        {
                            "sql": stmt,
                            "ok": True,
                            "ast": ast,
                            "result": res,
                            "elapsed_ms": elapsed_ms,
                        }
                    )
                except Exception as exc:
                    elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
                    outputs.append(
                        {
                            "sql": stmt,
                            "ok": False,
                            "error": f"{type(exc).__name__}: {exc}",
                            "elapsed_ms": elapsed_ms,
                        }
                    )
                    break
            state = self._snapshot_unlocked()
        return {"statements": outputs, "state": state}

    def run_eval_suite(self) -> dict:
        results = []
        passed = 0
        for name, fn in eval_queries.CASES:
            db = eval_queries.new_db()
            t0 = time.perf_counter()
            try:
                fn(db)
                passed += 1
                results.append(
                    {
                        "name": name,
                        "ok": True,
                        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
                    }
                )
            except Exception as exc:
                results.append(
                    {
                        "name": name,
                        "ok": False,
                        "error": repr(exc),
                        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
                    }
                )
            finally:
                try:
                    db.pager.file.close()
                    db.wal.file.close()
                except Exception:
                    pass
        return {"passed": passed, "total": len(eval_queries.CASES), "cases": results}


def make_handler(wb: EngineWorkbench):
    class ZeroDbHandler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=UI_DIR, **kwargs)

        def guess_type(self, path):
            return _safe_guess_type(path)

        def log_message(self, format, *args):
            pass

        def _send_json(self, data: dict, status: int = HTTPStatus.OK):
            raw = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if path == "/api/state":
                self._send_json(wb.snapshot())
                return
            if path == "/api/samples":
                self._send_json({"samples": SAMPLE_SCRIPTS})
                return
            if path == "/":
                self.path = "/index.html"
            super().do_GET()

        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length else "{}"
            try:
                body = json.loads(raw) if raw.strip() else {}
            except json.JSONDecodeError:
                self._send_json({"error": "Invalid JSON body"}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/sql":
                try:
                    self._send_json(wb.execute_sql(body.get("sql", "")))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return
            if path == "/api/reset":
                self._send_json({"state": wb.reset()})
                return
            if path == "/api/reopen":
                self._send_json({"state": wb.reopen()})
                return
            if path == "/api/eval":
                self._send_json(wb.run_eval_suite())
                return
            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    return ZeroDbHandler


def serve(host: str = "127.0.0.1", port: int = 8000, no_browser: bool = False, db_path: str | None = None, wal_path: str | None = None):
    wb = EngineWorkbench(db_path=db_path, wal_path=wal_path)
    httpd = ThreadingHTTPServer((host, port), make_handler(wb))
    actual_port = httpd.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"[mini-db-engine ZERO UI] Serving {url} ({wb.db_path})")
    if not no_browser:
        threading.Timer(0.6, functools.partial(webbrowser.open, url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[mini-db-engine ZERO UI] Shutting down.")
    finally:
        httpd.server_close()
        wb._close_files()


def main(argv=None):
    p = argparse.ArgumentParser(description="ZERO UI workbench for mini-db-engine")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--db", default=None, help="Optional persistent .db path")
    p.add_argument("--wal", default=None, help="Optional persistent .wal path")
    args = p.parse_args(argv)
    serve(host=args.host, port=args.port, no_browser=args.no_browser, db_path=args.db, wal_path=args.wal)


if __name__ == "__main__":
    main()
