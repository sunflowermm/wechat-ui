"""微信主窗口定位（Win32，无注入）。"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Optional


@dataclass
class WindowRect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)


@dataclass
class WeChatWindow:
    hwnd: int
    title: str
    rect: WindowRect


_TITLE_KEYS = ("微信", "weixin", "wechat")


def _title_match(title: str, hint: str) -> bool:
    if not title:
        return False
    t = title.lower()
    h = (hint or "").strip().lower()
    if h and (h in t or h in title):
        return True
    return any(k in title or k in t for k in _TITLE_KEYS)


def _enum_windows(title_hint: str) -> list[WeChatWindow]:
    if sys.platform != "win32":
        return []
    import win32gui

    found: list[WeChatWindow] = []

    def _cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd) or ""
        if not _title_match(title, title_hint):
            return
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        if right - left < 200 or bottom - top < 200:
            return
        found.append(
            WeChatWindow(
                hwnd=int(hwnd),
                title=title,
                rect=WindowRect(left, top, right, bottom),
            )
        )

    win32gui.EnumWindows(_cb, None)
    return found


def find_wechat_window(title_hint: str = "微信") -> Optional[WeChatWindow]:
    wins = _enum_windows(title_hint)
    if not wins:
        return None
    return max(wins, key=lambda w: w.rect.width * w.rect.height)


def is_wechat_process_running() -> bool:
    try:
        import psutil
    except ImportError:
        return find_wechat_window() is not None
    names = {"wechat.exe", "weixin.exe", "wechatapp.exe"}
    for p in psutil.process_iter(["name"]):
        try:
            n = (p.info.get("name") or "").lower()
            if n in names:
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return find_wechat_window() is not None


def focus_window(hwnd: int) -> None:
    if sys.platform != "win32":
        return
    import win32con
    import win32gui

    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass


def refresh_rect(hwnd: int) -> Optional[WindowRect]:
    if sys.platform != "win32":
        return None
    import win32gui

    try:
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        return WindowRect(left, top, right, bottom)
    except Exception:
        return None
