"""监控会话名匹配。"""

from __future__ import annotations

from typing import Callable


def match_monitor(
    chat_name: str,
    monitors: set[str],
    resolve: Callable[[str], str] | None = None,
) -> bool:
    if not monitors:
        return True
    if chat_name in monitors:
        return True
    if not resolve:
        return False
    try:
        key = resolve(chat_name)
        if key in monitors:
            return True
        return any(resolve(m) == key for m in monitors)
    except Exception:
        return False
