"""子服插件：PC 微信纯视觉消息网关（截图 OCR + 键鼠）。"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any, List, Optional, Set

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect

from core.plugin_kit import load_plugin_config

_PLUGIN_DIR = Path(__file__).resolve().parent
if str(_PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(_PLUGIN_DIR))

from gateway.core.event_bus import (  # noqa: E402
    EVENT_ERROR,
    EVENT_NEW_MESSAGE,
    EVENT_SEND_RESULT,
    EVENT_STATUS_CHANGE,
)
from gateway.exceptions import WeChatConnectionError, WechatUiError  # noqa: E402
from gateway.runtime import GatewayRuntime  # noqa: E402

logger = logging.getLogger(__name__)

config = load_plugin_config(_PLUGIN_DIR, "wechat-ui")

_runtime: Optional[GatewayRuntime] = None
_loop: Optional[asyncio.AbstractEventLoop] = None


class WsHub:
    def __init__(self) -> None:
        self.clients: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, event_type: str, data: Any) -> None:
        payload = json.dumps({"event": event_type, "data": data}, ensure_ascii=False, default=str)
        dead: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


_hub = WsHub()


def _get_runtime() -> GatewayRuntime:
    global _runtime
    if _runtime is None:
        raise HTTPException(status_code=503, detail="网关未初始化")
    return _runtime


async def cmd_status(_request, _args: List[str]):
    config.reload()
    rt = _runtime
    if rt is None:
        return {"service": "wechat-ui", "started": False, "message": "未 init"}
    return rt.status()


async def send_handler(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"无效 JSON: {exc}") from exc

    chat_name = str(body.get("chat_name") or "").strip()
    messages = body.get("messages")
    if not chat_name:
        raise HTTPException(status_code=400, detail="需要 chat_name")
    if not isinstance(messages, list) or not messages:
        raise HTTPException(status_code=400, detail="需要非空 messages 数组")

    texts = [str(m) for m in messages if str(m).strip()]
    if not texts:
        raise HTTPException(status_code=400, detail="messages 无有效文本")

    at_members = body.get("at_members") or []
    if not isinstance(at_members, list):
        at_members = []
    at_all = bool(body.get("at_all"))

    try:
        result = await asyncio.to_thread(
            _get_runtime().send,
            chat_name,
            texts,
            [str(x) for x in at_members],
            at_all,
        )
    except WeChatConnectionError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except WechatUiError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return result


async def monitor_handler(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"无效 JSON: {exc}") from exc

    names = body.get("chat_names")
    if names is None:
        names = body.get("monitor")
    if not isinstance(names, list):
        raise HTTPException(status_code=400, detail="需要 chat_names 数组")

    rt = _get_runtime()
    monitoring = rt.set_monitors([str(n) for n in names if n])
    return {"ok": True, "monitoring": monitoring}


async def status_handler(_request: Request):
    return _get_runtime().status()


async def reconnect_handler(_request: Request):
    """登录微信后手动重绑窗口（不重启整个子服）。"""
    rt = _get_runtime()
    config.reload()

    def _reconnect():
        if rt.started:
            rt.stop()
        rt.connect_now()
        return rt.status()

    return await asyncio.to_thread(_reconnect)


async def websocket_endpoint(ws: WebSocket):
    await _hub.connect(ws)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_text(json.dumps({"event": "error", "data": {"message": "无效 JSON"}}))
                continue
            action = msg.get("action")
            if action == "ping":
                await ws.send_text(json.dumps({"event": "pong"}))
            elif action == "send":
                data = msg.get("data") or {}
                try:
                    result = await asyncio.to_thread(
                        _get_runtime().send,
                        str(data.get("chat_name") or ""),
                        list(data.get("messages") or []),
                        list(data.get("at_members") or []),
                        bool(data.get("at_all")),
                    )
                    await ws.send_text(json.dumps({"event": "send_result", "data": result}, default=str))
                except Exception as e:
                    await ws.send_text(
                        json.dumps({"event": "error", "data": {"message": str(e)}}, ensure_ascii=False)
                    )
    except WebSocketDisconnect:
        _hub.disconnect(ws)
    except Exception:
        _hub.disconnect(ws)


def _on_bus_event(event_type: str, data: Any) -> None:
    global _loop
    if _loop is None or _loop.is_closed():
        return
    payload = GatewayRuntime.normalize_event_payload(data) if event_type == EVENT_NEW_MESSAGE else data
    asyncio.run_coroutine_threadsafe(_hub.broadcast(event_type, payload), _loop)


async def on_init(app: FastAPI):
    global _runtime, _loop
    _loop = asyncio.get_running_loop()
    config.reload()
    _runtime = GatewayRuntime(_PLUGIN_DIR, config.get)
    await asyncio.to_thread(_runtime.start)

    for evt in (EVENT_NEW_MESSAGE, EVENT_SEND_RESULT, EVENT_STATUS_CHANGE, EVENT_ERROR):
        _runtime.event_bus.subscribe(evt, _on_bus_event)

    app.websocket("/api/wechat-ui/ws")(websocket_endpoint)
    logger.info("wechat-ui WebSocket 已挂载: /api/wechat-ui/ws")


async def on_shutdown(_app: FastAPI):
    global _runtime, _loop
    if _runtime is not None:
        await asyncio.to_thread(_runtime.stop)
        _runtime = None
    _hub.clients.clear()
    _loop = None


default = {
    "name": "wechat-ui",
    "description": "PC 微信纯视觉消息网关（截图 OCR + 键鼠，无注入）",
    "group": "wechat-ui",
    "plugin_dir": str(_PLUGIN_DIR),
    "priority": 160,
    "commands": {"status": cmd_status},
    "routes": [
        {"method": "POST", "path": "/api/wechat-ui/send", "handler": send_handler},
        {"method": "POST", "path": "/api/wechat-ui/monitor", "handler": monitor_handler},
        {"method": "POST", "path": "/api/wechat-ui/reconnect", "handler": reconnect_handler},
        {"method": "GET", "path": "/api/wechat-ui/status", "handler": status_handler},
    ],
    "init": on_init,
    "shutdown": on_shutdown,
}
