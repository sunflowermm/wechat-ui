"""键鼠操作（无 DLL 注入）。"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .window import WindowRect


def _pa():
    import pyautogui

    pyautogui.FAILSAFE = False
    pyautogui.PAUSE = 0.05
    return pyautogui


def click_ratio(rect: "WindowRect", rx: float, ry: float) -> None:
    """相对窗口客户区比例点击（0~1）。"""
    x = int(rect.left + rect.width * rx)
    y = int(rect.top + rect.height * ry)
    pa = _pa()
    pa.click(x, y)


def hotkey(*keys: str) -> None:
    _pa().hotkey(*keys)


def type_text(text: str, *, interval: float = 0.02) -> None:
    """优先剪贴板粘贴，避免中文输入法问题。"""
    pa = _pa()
    try:
        import pyperclip

        old = None
        try:
            old = pyperclip.paste()
        except Exception:
            pass
        pyperclip.copy(text)
        time.sleep(0.05)
        pa.hotkey("ctrl", "v")
        time.sleep(0.05)
        if old is not None:
            try:
                pyperclip.copy(old)
            except Exception:
                pass
        return
    except Exception:
        pass
    pa.write(text, interval=interval)


def press(key: str) -> None:
    _pa().press(key)


def clear_field() -> None:
    hotkey("ctrl", "a")
    time.sleep(0.05)
    press("backspace")
