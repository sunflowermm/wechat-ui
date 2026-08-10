"""网关运行时：默认不连窗；登录后 POST reconnect 绑定视觉通道。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable, Optional

from .core.event_bus import EventBus
from .core.message_receiver import MessageReceiver
from .core.message_sender import MessageSender, SenderConfig
from .exceptions import WeChatConnectionError, WechatUiError
from .models import Message
from .transport.base import MessageTransport
from .transport.vision_adapter import VisionAdapter

logger = logging.getLogger(__name__)


class GatewayRuntime:
    def __init__(self, plugin_dir: Path, config_get: Callable[[str, Any], Any]) -> None:
        self._plugin_dir = plugin_dir
        self._get = config_get
        self.event_bus = EventBus()
        self.transport: Optional[MessageTransport] = None
        self.receiver: Optional[MessageReceiver] = None
        self.sender: Optional[MessageSender] = None
        self._started = False
        self._last_error: Optional[str] = None

    @property
    def started(self) -> bool:
        return self._started

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    def _make_transport(self) -> VisionAdapter:
        roi = self._get("vision.chat_roi", None)
        chat_roi = (0.28, 0.12, 0.98, 0.78)
        if isinstance(roi, (list, tuple)) and len(roi) == 4:
            chat_roi = tuple(float(x) for x in roi)  # type: ignore[assignment]
        return VisionAdapter(
            window_title=str(self._get("vision.window_title", "微信") or "微信"),
            poll_interval=float(self._get("vision.poll_interval", 1.5) or 1.5),
            chat_roi=chat_roi,  # type: ignore[arg-type]
        )

    def start(self) -> None:
        if not bool(self._get("enabled", True)):
            self._last_error = "enabled=false"
            return
        self.transport = self._make_transport()
        if bool(self._get("vision.auto_connect", False)):
            self.connect_now()
            return
        logger.info("wechat-ui 已加载（视觉，未绑窗）。登录微信后 POST /api/wechat-ui/reconnect")

    def connect_now(self) -> None:
        if self._started:
            return
        transport = self.transport if isinstance(self.transport, VisionAdapter) else self._make_transport()
        self.transport = transport
        if not transport.is_wechat_running():
            self._last_error = "微信未运行，请先启动并登录（窗口保持可见）"
            logger.warning("%s", self._last_error)
            return
        try:
            transport.connect()
        except WechatUiError as e:
            self._last_error = str(e)
            logger.warning("连接失败: %s", e)
            return
        except Exception as e:
            self._last_error = str(e)
            logger.warning("连接异常: %s", e)
            return

        self.sender = MessageSender(
            transport,
            self.event_bus,
            SenderConfig(
                send_delay=float(self._get("sender.send_delay", 0.4) or 0.4),
                batch_size=int(self._get("sender.batch_size", 5) or 5),
            ),
        )
        self.receiver = MessageReceiver(transport, self.event_bus)
        monitors = self._get("monitor", []) or []
        if isinstance(monitors, list):
            self.receiver.set_monitors([str(x) for x in monitors])
        self.sender.start()
        self.receiver.start()
        self._started = True
        self._last_error = None
        logger.info("wechat-ui(vision) 已连接，监控=%s", self.receiver.monitored_chats)

    def stop(self) -> None:
        if self.receiver is not None:
            self.receiver.stop()
            self.receiver = None
        if self.sender is not None:
            self.sender.stop()
            self.sender = None
        if self.transport is not None:
            try:
                self.transport.disconnect()
            except Exception:
                pass
            self.transport = self._make_transport()
        self.event_bus.clear()
        self._started = False

    def set_monitors(self, names: list[str]) -> list[str]:
        cleaned = [str(n) for n in names if n]
        if self.receiver is not None:
            self.receiver.set_monitors(cleaned)
        return cleaned

    def send(
        self,
        chat_name: str,
        messages: list[str],
        at_members: list[str] | None = None,
        at_all: bool = False,
    ) -> dict[str, Any]:
        if self.sender is None or not self.sender.running:
            raise WeChatConnectionError(self._last_error or "未连接，请先 reconnect")
        return self.sender.send(chat_name, messages, at_members=at_members, at_all=at_all)

    def status(self) -> dict[str, Any]:
        transport = self.transport
        probe = transport if isinstance(transport, VisionAdapter) else self._make_transport()
        connected = bool(transport and transport.connected)
        err = self._last_error
        hint = None
        if err:
            hint = err
        elif not connected:
            hint = "登录 PC 微信（窗口可见）后 POST /api/wechat-ui/reconnect"
        return {
            "service": "wechat-ui",
            "backend": "vision",
            "started": self._started,
            "connected": connected,
            "wechat_running": probe.is_wechat_running(),
            "uptime_seconds": transport.uptime_seconds if transport else 0,
            "monitoring": self.receiver.monitored_chats if self.receiver else [],
            "total_messages_detected": self.receiver.total_messages_detected if self.receiver else 0,
            "current_dialog": getattr(transport, "current_dialog", None) if transport else None,
            "last_error": err,
            "hint": hint,
            "capabilities": (transport or probe).capabilities,
        }

    @staticmethod
    def normalize_event_payload(data: Any) -> dict[str, Any]:
        if isinstance(data, Message):
            return data.to_dict()
        if isinstance(data, dict):
            return data
        return {"raw": str(data)}
