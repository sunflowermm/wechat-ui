"""消息去重（LRU）。"""

from __future__ import annotations

from collections import OrderedDict
from datetime import datetime

_DEFAULT_MAX_CACHE = 2000


class MessageDeduplicator:
    def __init__(self, max_cache_size: int = _DEFAULT_MAX_CACHE) -> None:
        self._known_ids: OrderedDict[str, datetime] = OrderedDict()
        self._max_cache_size = max_cache_size

    def is_new(self, message_id: str) -> bool:
        if message_id in self._known_ids:
            return False
        self._known_ids[message_id] = datetime.now()
        while len(self._known_ids) > self._max_cache_size:
            self._known_ids.popitem(last=False)
        return True

    def mark_known(self, message_id: str) -> None:
        self._known_ids[message_id] = datetime.now()

    def clear(self) -> None:
        self._known_ids.clear()

    @property
    def cache_size(self) -> int:
        return len(self._known_ids)
