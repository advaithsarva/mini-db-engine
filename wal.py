import json
import base64
import os


class WriteAheadLog:
    def __init__(self, path: str):
        self.path = path
        self.file = open(path, "a", encoding="utf-8")  # creates it if missing

    def _write(self, record: dict, fsync: bool = False):
        self.file.write(json.dumps(record) + "\n")
        self.file.flush()
        if fsync:
            os.fsync(self.file.fileno())

    def log_begin(self, txn_id: int):
        self._write({"type": "BEGIN", "txn_id": txn_id})

    def log_write(self, txn_id: int, page_num: int, after: bytes):
        self._write(
            {"type": "WRITE", "txn_id": txn_id, "page_num": page_num,
             "after": base64.b64encode(after).decode("ascii")},
            fsync=True,
        )

    def log_commit(self, txn_id: int):
        self._write({"type": "COMMIT", "txn_id": txn_id}, fsync=True)

    def log_rollback(self, txn_id: int):
        self._write({"type": "ROLLBACK", "txn_id": txn_id})

    def recover(self, pager):
        with open(self.path, "r", encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
        committed = {r["txn_id"] for r in records if r["type"] == "COMMIT"}
        for r in records:
            if r["type"] == "WRITE" and r["txn_id"] in committed:
                pager.write_page(r["page_num"], base64.b64decode(r["after"]))
        self.file.truncate(0)
        self.file.flush()
