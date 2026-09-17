import pickle
import bisect
import os

PAGE_SIZE = 4096
MAX_KEYS = 3  # small on purpose: a handful of inserts already exercises splits


class Pager:
    def __init__(self, path: str):
        mode = "r+b" if os.path.exists(path) else "w+b"
        self.file = open(path, mode)
        self.file.seek(0, os.SEEK_END)
        self.num_pages = self.file.tell() // PAGE_SIZE

    def read_page(self, page_num: int) -> bytes:
        self.file.seek(page_num * PAGE_SIZE)
        data = self.file.read(PAGE_SIZE)
        if len(data) < PAGE_SIZE:
            data = data.ljust(PAGE_SIZE, b"\0")
        return data

    def write_page(self, page_num: int, data: bytes):
        assert len(data) == PAGE_SIZE
        self.file.seek(page_num * PAGE_SIZE)
        self.file.write(data)
        self.file.flush()
        os.fsync(self.file.fileno())

    def allocate_page(self) -> int:
        page_num = self.num_pages
        self.num_pages += 1
        self.write_page(page_num, b"\0" * PAGE_SIZE)
        return page_num


class BTreeNode:
    def __init__(self, is_leaf, keys=None, values=None, children=None):
        self.is_leaf = is_leaf
        self.keys = keys if keys is not None else []
        self.values = values if values is not None else ([] if is_leaf else None)
        self.children = children if children is not None else (None if is_leaf else [])

    def to_bytes(self) -> bytes:
        payload = {"is_leaf": self.is_leaf, "keys": self.keys}
        if self.is_leaf:
            payload["values"] = self.values
        else:
            payload["children"] = self.children
        data = pickle.dumps(payload)
        if len(data) > PAGE_SIZE:
            raise ValueError("node too large for a page — lower MAX_KEYS or shrink row size")
        return data.ljust(PAGE_SIZE, b"\0")

    @staticmethod
    def from_bytes(raw: bytes) -> "BTreeNode":
        # ponytail: pickle keeps the page codec to two methods, at the cost of
        # making a .db file executable code -- opening one this engine did not
        # write runs whatever is in it. Fine for a single-process teaching
        # engine that only ever reads its own files; swap in struct if that
        # stops being true. Recorded under Limitations in the README.
        payload = pickle.loads(raw)
        return BTreeNode(payload["is_leaf"], payload["keys"], payload.get("values"), payload.get("children"))


class BTree:
    """B+tree-lite: leaves hold (key,value), internal nodes hold routing keys
    duplicated from the leaf that starts each subtree. No sibling links —
    range scans walk the tree, not a linked leaf chain.
    """

    def __init__(self, pager: Pager, buffer_pool, root_page: int):
        self.pager = pager
        self.pool = buffer_pool
        self.root_page = root_page

    def _load(self, page_num) -> BTreeNode:
        return BTreeNode.from_bytes(self.pool.get_page(page_num))

    def _save(self, page_num, node: BTreeNode):
        self.pool.mark_dirty(page_num, node.to_bytes())

    def _alloc_and_save(self, node: BTreeNode) -> int:
        page_num = self.pager.allocate_page()
        self._save(page_num, node)
        return page_num

    def search(self, key):
        node = self._load(self.root_page)
        while not node.is_leaf:
            idx = bisect.bisect_right(node.keys, key)
            node = self._load(node.children[idx])
        idx = bisect.bisect_left(node.keys, key)
        if idx < len(node.keys) and node.keys[idx] == key:
            return node.values[idx]
        return None

    def insert(self, key, value):
        result = self._insert(self.root_page, key, value)
        if result is not None:
            median, right_page = result
            new_root = BTreeNode(is_leaf=False, keys=[median], children=[self.root_page, right_page])
            self.root_page = self._alloc_and_save(new_root)

    def _insert(self, page_num, key, value):
        node = self._load(page_num)
        if node.is_leaf:
            idx = bisect.bisect_left(node.keys, key)
            if idx < len(node.keys) and node.keys[idx] == key:
                node.values[idx] = value  # overwrite == how UPDATE persists
            else:
                node.keys.insert(idx, key)
                node.values.insert(idx, value)
            self._save(page_num, node)
            if len(node.keys) > MAX_KEYS:
                return self._split_leaf(page_num, node)
            return None

        idx = bisect.bisect_right(node.keys, key)
        result = self._insert(node.children[idx], key, value)
        if result is None:
            return None
        median, right_page = result
        node.keys.insert(idx, median)
        node.children.insert(idx + 1, right_page)
        self._save(page_num, node)
        if len(node.keys) > MAX_KEYS:
            return self._split_internal(page_num, node)
        return None

    def _split_leaf(self, page_num, node):
        mid = len(node.keys) // 2
        right = BTreeNode(is_leaf=True, keys=node.keys[mid:], values=node.values[mid:])
        node.keys, node.values = node.keys[:mid], node.values[:mid]
        self._save(page_num, node)
        right_page = self._alloc_and_save(right)
        return right.keys[0], right_page

    def _split_internal(self, page_num, node):
        mid = len(node.keys) // 2
        median = node.keys[mid]
        right = BTreeNode(is_leaf=False, keys=node.keys[mid + 1:], children=node.children[mid + 1:])
        node.keys, node.children = node.keys[:mid], node.children[:mid + 1]
        self._save(page_num, node)
        right_page = self._alloc_and_save(right)
        return median, right_page

    def delete(self, key) -> bool:
        page_num = self.root_page
        node = self._load(page_num)
        while not node.is_leaf:
            idx = bisect.bisect_right(node.keys, key)
            page_num = node.children[idx]
            node = self._load(page_num)
        idx = bisect.bisect_left(node.keys, key)
        if idx < len(node.keys) and node.keys[idx] == key:
            del node.keys[idx]
            del node.values[idx]
            self._save(page_num, node)
            return True
        return False

    def scan(self):
        """In-order (key, value) over every row — used for full table scans."""
        yield from self._scan(self.root_page)

    def _scan(self, page_num):
        node = self._load(page_num)
        if node.is_leaf:
            yield from zip(node.keys, node.values)
        else:
            for child in node.children:
                yield from self._scan(child)
