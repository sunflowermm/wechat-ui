"""传输层抽象。"""

from abc import ABC, abstractmethod
from typing import Optional

from ..models import Message, Session


class MessageTransport(ABC):
    @abstractmethod
    def connect(self) -> None: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def reconnect(self, max_attempts: int = 5, base_delay: float = 2.0) -> bool: ...

    @property
    @abstractmethod
    def connected(self) -> bool: ...

    @property
    @abstractmethod
    def uptime_seconds(self) -> float: ...

    @abstractmethod
    def send_message(
        self,
        chat_name: str,
        messages: list[str],
        at_members: list[str] | None = None,
        at_all: bool = False,
    ) -> dict: ...

    @abstractmethod
    def get_chat_list_snapshot(self) -> list[Session]: ...

    @abstractmethod
    def pull_messages(self, chat_name: str, count: int = 10) -> list[Message]: ...

    @abstractmethod
    def is_wechat_running(self) -> bool: ...

    @property
    def current_dialog(self) -> Optional[str]:
        return None

    @property
    def capabilities(self) -> dict[str, bool]:
        return {
            "send_text": False,
            "receive_text": False,
            "snapshot_polling": False,
            "deep_pull": False,
        }
