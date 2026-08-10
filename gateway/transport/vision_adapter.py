"""纯视觉传输层：像素差分 + OCR + 键鼠（学习 autovx / UseChat 思路，无注入）。"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime, timezone
from typing import Optional

from ..exceptions import WeChatConnectionError, WechatUiError
from ..models import ChatType, Message, MessageType, Session
from .base import MessageTransport
from .vision import find_wechat_window, is_wechat_process_running
from .vision import input_ops
from .vision.ocr import OcrEngine
from .vision.window import WeChatWindow, focus_window, refresh_rect

logger = logging.getLogger(__name__)

_UI_NOISE = frozenset({"发送", "搜索", "文件传输助手", "微信", "WeChat", "表情", "更多", "聊天信息"})


class VisionAdapter(MessageTransport):
    """零侵入：截图 / OCR / 系统键鼠。不 Hook、不读库、不装 DLL。"""

    def __init__(
        self,
        *,
        window_title: str = "微信",
        poll_interval: float = 1.5,
        chat_roi: tuple[float, float, float, float] = (0.28, 0.12, 0.98, 0.78),
        search_click: tuple[float, float] = (0.12, 0.08),
        input_click: tuple[float, float] = (0.55, 0.92),
    ) -> None:
        self._title_hint = window_title
        self._poll_interval = max(0.5, float(poll_interval))
        self._chat_roi = chat_roi
        self._search_click = search_click
        self._input_click = input_click
        self._win: Optional[WeChatWindow] = None
        self._connected = False
        self._connected_at = 0.0
        self._ocr = OcrEngine()
        self._seen: set[str] = set()
        self._current_chat: Optional[str] = None
        self._baseline_done = False
        self._last_pixel_hash: Optional[str] = None

    def connect(self) -> None:
        win = find_wechat_window(self._title_hint)
        if win is None:
            raise WeChatConnectionError("未找到微信窗口，请先打开并登录 PC 微信（窗口可见）")
        self._win = win
        self._connected = True
        self._connected_at = time.time()
        self._reset_watch()
        logger.info("视觉网关已绑定 hwnd=%s title=%r", win.hwnd, win.title)

    def disconnect(self) -> None:
        self._connected = False
        self._win = None
        self._reset_watch()

    def _reset_watch(self) -> None:
        self._seen.clear()
        self._current_chat = None
        self._baseline_done = False
        self._last_pixel_hash = None

    def reconnect(self, max_attempts: int = 5, base_delay: float = 2.0) -> bool:
        for i in range(max_attempts):
            try:
                self.disconnect()
                self.connect()
                return True
            except Exception as e:
                logger.warning("重绑窗口失败 (%s/%s): %s", i + 1, max_attempts, e)
                time.sleep(base_delay * (i + 1))
        return False

    @property
    def connected(self) -> bool:
        return self._connected and self._win is not None

    @property
    def uptime_seconds(self) -> float:
        if not self._connected:
            return 0.0
        return max(0.0, time.time() - self._connected_at)

    @property
    def current_dialog(self) -> Optional[str]:
        return self._current_chat

    @property
    def capabilities(self) -> dict[str, bool]:
        return {
            "send_text": True,
            "receive_text": True,
            "snapshot_polling": True,
            "deep_pull": False,
        }

    def is_wechat_running(self) -> bool:
        return is_wechat_process_running()

    def _require_win(self) -> WeChatWindow:
        if not self._win or not self._connected:
            raise WeChatConnectionError("视觉网关未连接，请 POST /api/wechat-ui/reconnect")
        rect = refresh_rect(self._win.hwnd)
        if rect is None or rect.width < 100:
            raise WeChatConnectionError("微信窗口已失效，请重新 reconnect")
        self._win = WeChatWindow(self._win.hwnd, self._win.title, rect)
        return self._win

    def _screenshot_chat(self):
        import mss
        from PIL import Image

        win = self._require_win()
        r = win.rect
        l, t, rr, b = self._chat_roi
        left = int(r.left + r.width * l)
        top = int(r.top + r.height * t)
        right = int(r.left + r.width * rr)
        bottom = int(r.top + r.height * b)
        if right <= left or bottom <= top:
            raise WechatUiError("chat_roi 无效")
        with mss.mss() as sct:
            shot = sct.grab({"left": left, "top": top, "width": right - left, "height": bottom - top})
            return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    @staticmethod
    def _pixel_hash(img) -> str:
        # 缩小后哈希：有变化才 OCR（autovx / SmartPipeline 同思路）
        small = img.resize((64, 64))
        return hashlib.sha1(small.tobytes()).hexdigest()

    def _fingerprint(self, chat: str, text: str) -> str:
        return hashlib.sha1(f"{chat}|{text}".encode("utf-8", errors="replace")).hexdigest()

    def open_chat(self, chat_name: str) -> None:
        name = (chat_name or "").strip()
        if not name:
            raise WechatUiError("chat_name 为空")
        win = self._require_win()
        focus_window(win.hwnd)
        time.sleep(0.2)
        input_ops.click_ratio(win.rect, *self._search_click)
        time.sleep(0.1)
        input_ops.hotkey("ctrl", "f")
        time.sleep(0.1)
        input_ops.clear_field()
        input_ops.type_text(name)
        time.sleep(0.25)
        input_ops.press("enter")
        time.sleep(0.35)
        self._current_chat = name
        self._baseline_done = False
        self._seen.clear()
        self._last_pixel_hash = None

    def send_message(
        self,
        chat_name: str,
        messages: list[str],
        at_members: list[str] | None = None,
        at_all: bool = False,
    ) -> dict:
        _ = at_members, at_all
        texts = [str(m) for m in messages if str(m).strip()]
        if not texts:
            raise WechatUiError("messages 为空")
        self.open_chat(chat_name)
        win = self._require_win()
        sent = 0
        for text in texts:
            input_ops.click_ratio(win.rect, *self._input_click)
            time.sleep(0.08)
            input_ops.type_text(text)
            time.sleep(0.08)
            input_ops.press("enter")
            sent += 1
            time.sleep(0.2)
            self._seen.add(self._fingerprint(chat_name, text))
        self._last_pixel_hash = None
        return {"ok": True, "sent": sent, "sent_count": sent, "chat_name": chat_name, "mode": "vision", "errors": []}

    def get_chat_list_snapshot(self) -> list[Session]:
        if self._current_chat:
            return [Session(name=self._current_chat)]
        return []

    def pull_messages(self, chat_name: str, count: int = 10) -> list[Message]:
        name = (chat_name or self._current_chat or "").strip()
        if not name:
            return []
        if self._current_chat != name:
            try:
                self.open_chat(name)
            except Exception as e:
                logger.debug("切会话失败: %s", e)
                return []

        try:
            img = self._screenshot_chat()
        except Exception as e:
            logger.warning("截图失败: %s", e)
            return []

        ph = self._pixel_hash(img)
        if self._last_pixel_hash == ph and self._baseline_done:
            return []
        self._last_pixel_hash = ph

        try:
            lines = self._ocr.recognize(img)
        except Exception as e:
            logger.warning("OCR 失败: %s", e)
            return []

        texts = []
        for text, score in lines:
            if score < 0.45 or len(text) < 2 or text in _UI_NOISE:
                continue
            if text == name:
                continue
            texts.append(text)

        if not self._baseline_done:
            for t in texts:
                self._seen.add(self._fingerprint(name, t))
            self._baseline_done = True
            return []

        out: list[Message] = []
        for t in texts[-max(1, count) :]:
            fp = self._fingerprint(name, t)
            if fp in self._seen:
                continue
            self._seen.add(fp)
            out.append(
                Message(
                    id=fp[:16],
                    chat_name=name,
                    chat_type=ChatType.PRIVATE,
                    content=t,
                    message_type=MessageType.TEXT,
                    is_self=False,
                    timestamp=datetime.now(tz=timezone.utc),
                    raw_class_name="vision:ocr",
                    mode="vision",
                )
            )
        if len(self._seen) > 2000:
            self._seen = set(list(self._seen)[-1000:])
        return out

    def poll_interval(self) -> float:
        return self._poll_interval
