"""消息接收（视觉 OCR 轮询）。"""

from __future__ import annotations

import logging
import threading
import time
from typing import Optional, Set

from ..exceptions import PollerAlreadyRunningError
from ..transport.base import MessageTransport
from ..transport.monitor import match_monitor
from ..transport.vision_adapter import VisionAdapter
from .event_bus import EVENT_NEW_MESSAGE, EventBus
from .message_dedup import MessageDeduplicator

logger = logging.getLogger(__name__)


class MessageReceiver:
    def __init__(self, transport: MessageTransport, event_bus: EventBus) -> None:
        self._transport = transport
        self._event_bus = event_bus
        self._dedup = MessageDeduplicator()
        self._monitors: Set[str] = set()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._total_detected = 0

    def set_monitors(self, names: list[str]) -> None:
        self._monitors = {str(n) for n in names if n}

    def add_monitor(self, chat_name: str) -> None:
        self._monitors.add(chat_name)

    def remove_monitor(self, chat_name: str) -> None:
        self._monitors.discard(chat_name)

    @property
    def monitored_chats(self) -> list[str]:
        return list(self._monitors)

    @property
    def running(self) -> bool:
        return self._running

    @property
    def total_messages_detected(self) -> int:
        return self._total_detected

    def start(self) -> None:
        if self._running:
            raise PollerAlreadyRunningError("接收器已在运行中")
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="wechat-vision-recv", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    def _loop(self) -> None:
        interval = 1.5
        if isinstance(self._transport, VisionAdapter):
            interval = self._transport.poll_interval()

        while self._running:
            if not self._transport.connected:
                break
            targets = list(self._monitors) if self._monitors else []
            if not targets:
                # 无监控名单：轮询当前已打开会话
                current = getattr(self._transport, "current_dialog", None)
                targets = [current] if current else []

            for chat in targets:
                if not self._running or not self._transport.connected:
                    break
                if self._monitors and not match_monitor(chat, self._monitors):
                    continue
                try:
                    msgs = self._transport.pull_messages(chat, count=20)
                except Exception as e:
                    logger.debug("pull_messages 失败: %s", e)
                    continue
                for msg in msgs:
                    if not match_monitor(msg.chat_name, self._monitors):
                        continue
                    if not self._dedup.is_new(msg.id):
                        continue
                    self._total_detected += 1
                    self._event_bus.publish(EVENT_NEW_MESSAGE, msg)

            # 分段 sleep，便于 stop
            end = time.time() + interval
            while self._running and time.time() < end:
                time.sleep(0.1)
