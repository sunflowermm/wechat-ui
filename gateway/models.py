"""消息模型（无 pydantic，减少依赖）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


class MessageType(str, Enum):
    TEXT = "text"
    FILE = "file"
    IMAGE = "image"
    VIDEO = "video"
    LINK = "link"
    SYSTEM = "system"
    RED_PACKET = "red_packet"
    UNKNOWN = "unknown"


class ChatType(str, Enum):
    PRIVATE = "private"
    GROUP = "group"


@dataclass
class Message:
    id: str
    chat_name: str
    chat_type: ChatType
    content: str
    message_type: MessageType
    is_self: bool
    timestamp: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    sender_name: Optional[str] = None
    raw_class_name: Optional[str] = None
    mode: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["chat_type"] = self.chat_type.value if isinstance(self.chat_type, ChatType) else self.chat_type
        data["message_type"] = (
            self.message_type.value if isinstance(self.message_type, MessageType) else self.message_type
        )
        ts = self.timestamp
        data["timestamp"] = ts.isoformat() if isinstance(ts, datetime) else ts
        return data


@dataclass
class Session:
    name: str
    last_message: str = ""
    last_time: str = ""
    unread_count: int = 0
    is_pinned: bool = False
    is_muted: bool = False
