"""消息发送串行队列。"""

from __future__ import annotations

import logging
import queue
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field
from typing import Any, Optional

from ..exceptions import WeChatConnectionError
from ..transport.base import MessageTransport
from .event_bus import EVENT_SEND_RESULT, EVENT_STATUS_CHANGE, EventBus

logger = logging.getLogger(__name__)
_MAX_RETRY = 3


@dataclass
class SenderConfig:
    send_delay: float = 0.3
    batch_size: int = 5


@dataclass
class SendTask:
    chat_name: str
    messages: list[str]
    at_members: list[str] = field(default_factory=list)
    at_all: bool = False
    future: Future = field(default_factory=Future)
    retry_count: int = 0


class MessageSender:
    def __init__(
        self,
        transport: MessageTransport,
        event_bus: EventBus,
        config: SenderConfig | None = None,
    ) -> None:
        self._transport = transport
        self._event_bus = event_bus
        self._config = config or SenderConfig()
        self._queue: queue.Queue[SendTask | None] = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._process_loop, name="wechat-ui-sender", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._queue.put(None)
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    @property
    def running(self) -> bool:
        return self._running

    def send(
        self,
        chat_name: str,
        messages: list[str],
        at_members: list[str] | None = None,
        at_all: bool = False,
    ) -> dict[str, Any]:
        task = SendTask(
            chat_name=chat_name,
            messages=messages[: self._config.batch_size],
            at_members=at_members or [],
            at_all=at_all,
        )
        self._queue.put(task)
        return task.future.result()

    def _process_loop(self) -> None:
        while True:
            task = self._queue.get()
            if task is None:
                break
            self._execute_task(task)

    def _execute_task(self, task: SendTask) -> None:
        start = time.time()
        try:
            result = self._transport.send_message(
                chat_name=task.chat_name,
                messages=task.messages,
                at_members=task.at_members,
                at_all=task.at_all,
            )
            response = {
                "ok": len(result.get("errors", [])) == 0 and bool(result.get("ok", True)),
                "chat_name": task.chat_name,
                "sent_count": int(result.get("sent_count") or result.get("sent") or 0),
                "elapsed_ms": int((time.time() - start) * 1000),
                "errors": result.get("errors", []),
                "mode": result.get("mode"),
            }
            task.future.set_result(response)
            self._event_bus.publish(EVENT_SEND_RESULT, response)
        except (WeChatConnectionError, OSError) as e:
            self._event_bus.publish(
                EVENT_STATUS_CHANGE,
                {"status": "disconnected", "reason": f"发送时连接丢失: {e}"},
            )
            ok = self._transport.reconnect(max_attempts=3, base_delay=2.0)
            if ok and task.retry_count < _MAX_RETRY:
                task.retry_count += 1
                self._queue.put(task)
                return
            error_response = {
                "ok": False,
                "chat_name": task.chat_name,
                "sent_count": 0,
                "elapsed_ms": int((time.time() - start) * 1000),
                "errors": [f"连接丢失: {e}"],
            }
            task.future.set_result(error_response)
            self._event_bus.publish(EVENT_SEND_RESULT, error_response)
        except Exception as e:
            if task.retry_count < _MAX_RETRY:
                task.retry_count += 1
                time.sleep(0.5)
                self._queue.put(task)
                return
            error_response = {
                "ok": False,
                "chat_name": task.chat_name,
                "sent_count": 0,
                "elapsed_ms": int((time.time() - start) * 1000),
                "errors": [str(e)],
            }
            task.future.set_result(error_response)
            self._event_bus.publish(EVENT_SEND_RESULT, error_response)
            logger.error("发送最终失败: %s", e, exc_info=True)
