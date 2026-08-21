class TransactionManager:
    def __init__(self, wal, buffer_pool):
        self.wal = wal
        self.buffer_pool = buffer_pool
        self.next_txn_id = 1
        self.active_txn = None

    def begin(self) -> int:
        if self.active_txn is not None:
            raise RuntimeError("a transaction is already active")
        txn_id = self.next_txn_id
        self.next_txn_id += 1
        self.wal.log_begin(txn_id)
        self.active_txn = txn_id
        return txn_id

    def commit(self, txn_id: int):
        if txn_id != self.active_txn:
            raise RuntimeError("no such active transaction")
        for page_num in list(self.buffer_pool.dirty):
            self.wal.log_write(txn_id, page_num, self.buffer_pool.frames[page_num])
        self.wal.log_commit(txn_id)
        self.buffer_pool.flush_all()
        self.active_txn = None

    def rollback(self, txn_id: int):
        if txn_id != self.active_txn:
            raise RuntimeError("no such active transaction")
        self.buffer_pool.discard_dirty()
        self.wal.log_rollback(txn_id)
        self.active_txn = None

    def is_active(self, txn_id: int) -> bool:
        return self.active_txn == txn_id
