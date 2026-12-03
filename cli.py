import pickle

import parser
import storage
import wal
import buffer_pool
import transaction

CATALOG_PAGE = 0


class Database:
    def __init__(self, db_path="data.db", wal_path="data.wal"):
        self.pager = storage.Pager(db_path)
        self.pool = buffer_pool.BufferPool(self.pager)
        self.wal = wal.WriteAheadLog(wal_path)
        self.wal.recover(self.pager)  # redo any committed-but-unflushed writes
        self.txn_mgr = transaction.TransactionManager(self.wal, self.pool)

        if self.pager.num_pages == 0:
            self.pager.allocate_page()  # reserves page 0 for the catalog
            self._put_catalog({"tables": {}})
            self.pool.flush_all()  # bootstrap only — not part of the txn/WAL story

    # -- catalog -----------------------------------------------------
    def _get_catalog(self) -> dict:
        return pickle.loads(self.pool.get_page(CATALOG_PAGE))

    def _put_catalog(self, catalog: dict):
        data = pickle.dumps(catalog).ljust(storage.PAGE_SIZE, b"\0")
        self.pool.mark_dirty(CATALOG_PAGE, data)

    def _get_table(self, table: str):
        cat = self._get_catalog()
        if table not in cat["tables"]:
            raise ValueError(f"no such table: {table}")
        return cat, cat["tables"][table]

    # -- rows ----------------------------------------------------------
    def _rows_matching(self, meta, where):
        bt = storage.BTree(self.pager, self.pool, meta["root_page"])
        if where is not None and where["column"] == "rowid" and where["op"] == "=":
            value = bt.search(int(where["value"]))
            return [] if value is None else [{"rowid": int(where["value"]), **value}]
        rows = [{"rowid": k, **v} for k, v in bt.scan()]
        if where is not None:
            rows = [r for r in rows if r.get(where["column"]) == where["value"]]
        return rows

    # -- statement dispatch -------------------------------------------
    def dispatch(self, ast: dict):
        t = ast["type"]
        if t == "create_table":
            return self._create_table(ast["table"], [c[0] for c in ast["columns"]])
        if t == "insert":
            return self._insert(ast["table"], ast["columns"], ast["values"])
        if t == "select":
            return self._select(ast["table"], ast["columns"], ast["where"])
        if t == "update":
            return self._update(ast["table"], ast["assignments"], ast["where"])
        if t == "delete":
            return self._delete(ast["table"], ast["where"])
        raise ValueError(f"unsupported statement: {t}")

    def _create_table(self, name, columns):
        cat = self._get_catalog()
        if name in cat["tables"]:
            raise ValueError(f"table {name} already exists")
        root_page = self.pager.allocate_page()
        self.pool.mark_dirty(root_page, storage.BTreeNode(is_leaf=True).to_bytes())
        cat["tables"][name] = {"columns": columns, "root_page": root_page, "next_rowid": 1}
        self._put_catalog(cat)
        return f"table {name} created"

    def _insert(self, table, columns, values):
        cat, meta = self._get_table(table)
        # The catalog stores [name, type] pairs; without an explicit column list,
        # values map to the declared column names in order.
        cols = columns or [c[0] if isinstance(c, (list, tuple)) else c for c in meta["columns"]]
        if len(cols) != len(values):
            raise ValueError(f"{len(values)} values for {len(cols)} columns in {table}")
        row = dict(zip(cols, values))
        rowid = meta["next_rowid"]
        bt = storage.BTree(self.pager, self.pool, meta["root_page"])
        bt.insert(rowid, row)
        meta["root_page"] = bt.root_page  # may have moved if the root split
        meta["next_rowid"] += 1
        self._put_catalog(cat)
        return rowid

    def _select(self, table, columns, where):
        _, meta = self._get_table(table)
        rows = self._rows_matching(meta, where)
        if columns != "*":
            rows = [{c: r.get(c) for c in columns} for r in rows]
        return rows

    def _update(self, table, assignments, where):
        cat, meta = self._get_table(table)
        bt = storage.BTree(self.pager, self.pool, meta["root_page"])
        rows = self._rows_matching(meta, where)
        for r in rows:
            row = {k: v for k, v in r.items() if k != "rowid"}
            row.update(assignments)
            bt.insert(r["rowid"], row)
        meta["root_page"] = bt.root_page
        self._put_catalog(cat)
        return len(rows)

    def _delete(self, table, where):
        cat, meta = self._get_table(table)
        bt = storage.BTree(self.pager, self.pool, meta["root_page"])
        rows = self._rows_matching(meta, where)
        for r in rows:
            bt.delete(r["rowid"])
        self._put_catalog(cat)
        return len(rows)


def execute(db: Database, ast: dict):
    t = ast["type"]
    if t == "begin":
        return db.txn_mgr.begin()
    if t == "commit":
        db.txn_mgr.commit(db.txn_mgr.active_txn)
        return "COMMIT"
    if t == "rollback":
        db.txn_mgr.rollback(db.txn_mgr.active_txn)
        return "ROLLBACK"

    # statements outside an explicit BEGIN auto-commit as their own
    # single-statement transaction (SQLite-style autocommit)
    auto = db.txn_mgr.active_txn is None
    txn_id = db.txn_mgr.begin() if auto else db.txn_mgr.active_txn
    try:
        result = db.dispatch(ast)
    except Exception:
        if auto:
            db.txn_mgr.rollback(txn_id)
        raise
    if auto:
        db.txn_mgr.commit(txn_id)
    return result


def repl(db_path="data.db", wal_path="data.wal"):
    db = Database(db_path, wal_path)
    print("mini-db> (.exit to quit)")
    while True:
        try:
            line = input("mini-db> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line in (".exit", "exit", "quit"):
            break
        if line.endswith(";"):
            line = line[:-1]
        try:
            ast = parser.Parser(parser.tokenize(line)).parse()
            print(execute(db, ast))
        except Exception as e:
            print(f"error: {e}")


if __name__ == "__main__":
    repl()
