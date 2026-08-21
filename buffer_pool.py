from collections import OrderedDict


class BufferPool:
    def __init__(self, pager, capacity=128):
        self.pager = pager
        self.capacity = capacity
        self.frames = OrderedDict()  # page_num -> bytes, LRU-first order
        self.dirty = set()

    def get_page(self, page_num: int) -> bytes:
        if page_num in self.frames:
            self.frames.move_to_end(page_num)
            return self.frames[page_num]
        data = self.pager.read_page(page_num)
        self.frames[page_num] = data
        self.frames.move_to_end(page_num)
        self._evict()
        return data

    def mark_dirty(self, page_num: int, data: bytes):
        self.frames[page_num] = data
        self.frames.move_to_end(page_num)
        self.dirty.add(page_num)
        self._evict()

    def flush_all(self):
        for page_num in list(self.dirty):
            self.pager.write_page(page_num, self.frames[page_num])
        self.dirty.clear()

    def discard_dirty(self):
        for page_num in list(self.dirty):
            self.frames.pop(page_num, None)
        self.dirty.clear()

    def _evict(self):
        while len(self.frames) > self.capacity:
            for page_num in self.frames:
                if page_num not in self.dirty:
                    del self.frames[page_num]
                    break
            else:
                break  # everything's dirty — grow past capacity rather than break durability
