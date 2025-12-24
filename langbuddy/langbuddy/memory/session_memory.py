from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict

from langchain_core.chat_history import InMemoryChatMessageHistory


@dataclass
class SessionMemory:
    """
    Простая память с историей диалога + store для состояния сессии.
    Это демонстрирует Memory в LangChain.
    """
    history: InMemoryChatMessageHistory = field(default_factory=InMemoryChatMessageHistory)
    state: Dict[str, Any] = field(default_factory=dict)

    def set(self, key: str, value: Any) -> None:
        self.state[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self.state.get(key, default)
