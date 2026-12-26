import pytest

from src.conversations.memory_repository import InMemoryConversationRepository
from src.conversations.models import Message, MessageRole


@pytest.mark.asyncio
async def test_in_memory_conversation_repository_crud():
    repository = InMemoryConversationRepository()
    conversation = await repository.create()
    await repository.add_message(
        conversation.id,
        Message(role=MessageRole.USER, content="hello"),
    )

    listed = await repository.list()
    assert len(listed) == 1
    retrieved = await repository.get(conversation.id)
    assert retrieved is not None
    assert retrieved.messages[0].content == "hello"
    assert await repository.delete(conversation.id)
    assert await repository.get(conversation.id) is None


@pytest.mark.asyncio
async def test_repository_enforces_owner_and_caps():
    from src.core.exceptions import GuardrailError

    repository = InMemoryConversationRepository(max_conversations=2, max_messages_per_conversation=1)
    first = await repository.create("alice")
    await repository.create("bob")
    assert await repository.get(first.id, "bob") is None
    assert not await repository.delete(first.id, "bob")

    await repository.add_message(first.id, Message(role=MessageRole.USER, content="1"))
    with pytest.raises(GuardrailError):
        await repository.add_message(first.id, Message(role=MessageRole.USER, content="2"))

    await repository.create("carol")  # passa de 2: a mais antiga sai
    assert len(await repository.list()) == 2


@pytest.mark.asyncio
async def test_add_messages_is_atomic_and_capacity_is_checked_for_the_whole_turn():
    from src.core.exceptions import GuardrailError

    repository = InMemoryConversationRepository(max_messages_per_conversation=3)
    conversation = await repository.create()
    turn = [
        Message(role=MessageRole.USER, content="q"),
        Message(role=MessageRole.ASSISTANT, content="a"),
    ]
    await repository.ensure_capacity(conversation.id, 2)
    await repository.add_messages(conversation.id, turn)

    # 2 stored, cap 3: one more message fits, a full turn (2) does not.
    await repository.ensure_capacity(conversation.id, 1)
    with pytest.raises(GuardrailError):
        await repository.ensure_capacity(conversation.id, 2)
    with pytest.raises(GuardrailError):
        await repository.add_messages(conversation.id, turn)
    stored = await repository.get(conversation.id)
    assert [m.content for m in stored.messages] == ["q", "a"]
