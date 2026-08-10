"""进程内事件总线。"""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any, Callable

logger = logging.getLogger(__name__)

EVENT_NEW_MESSAGE = "new_message"
EVENT_SEND_RESULT = "send_result"
EVENT_STATUS_CHANGE = "status_change"
EVENT_ERROR = "error"


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, list[Callable[..., Any]]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: Callable[..., Any]) -> None:
        self._subscribers[event_type].append(handler)

    def unsubscribe(self, event_type: str, handler: Callable[..., Any]) -> None:
        handlers = self._subscribers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)

    def publish(self, event_type: str, data: Any = None) -> None:
        for handler in list(self._subscribers.get(event_type, [])):
            try:
                handler(event_type, data)
            except Exception as e:
                logger.error("事件处理器异常: event=%s error=%s", event_type, e, exc_info=True)

    def clear(self) -> None:
        self._subscribers.clear()
