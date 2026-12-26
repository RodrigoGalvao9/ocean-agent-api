from abc import ABC, abstractmethod
from collections.abc import Sequence

from src.conversations.models import Conversation, Message


class ConversationRepository(ABC):
    @abstractmethod
    async def create(self) -> Conversation: ...

    @abstractmethod
    async def get(self, conversation_id: str) -> Conversation | None: ...

    @abstractmethod
    async def list(self) -> list[Conversation]: ...

    @abstractmethod
    async def add_message(self, conversation_id: str, message: Message) -> Conversation: ...

    @abstractmethod
    async def add_messages(
        self, conversation_id: str, messages: Sequence[Message]
    ) -> Conversation: ...

    @abstractmethod
    async def ensure_capacity(self, conversation_id: str, count: int = 2) -> None: ...

    @abstractmethod
    async def delete(self, conversation_id: str) -> bool: ...
