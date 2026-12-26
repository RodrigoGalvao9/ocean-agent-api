from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from src.agent.graph import AgentResult
from src.conversations.memory_repository import InMemoryConversationRepository
from src.main import app


def await_list(repository):
    import asyncio

    return asyncio.run(repository.list())


def _post(client, message, **extra):
    return client.post("/api/v1/chat", json={"message": message, **extra})


def test_failed_run_leaves_no_orphan_user_message(client):
    observed = {}

    async def run(message, history=()):
        observed["history"] = [item.content for item in history]
        return AgentResult("Second answer")

    with patch("src.api.v1.routes.chat.OceanAgent") as agent_cls:
        agent_cls.return_value.run = AsyncMock(return_value=AgentResult("First answer"))
        conversation_id = _post(client, "First").json()["conversation_id"]

        agent_cls.return_value.run = AsyncMock(side_effect=RuntimeError("llm down"))
        with TestClient(app, raise_server_exceptions=False) as lenient:
            lenient.cookies = client.cookies
            failed = _post(lenient, "Lost", conversation_id=conversation_id)
        assert failed.status_code == 500

        messages = client.get(f"/api/v1/conversations/{conversation_id}").json()["messages"]
        assert [m["content"] for m in messages] == ["First", "First answer"]

        agent_cls.return_value.run = run
        assert _post(client, "Second", conversation_id=conversation_id).status_code == 200

    assert observed["history"] == ["First", "First answer"]


def test_failed_first_message_does_not_leak_a_conversation(client):
    with patch("src.api.v1.routes.chat.OceanAgent") as agent_cls:
        agent_cls.return_value.run = AsyncMock(side_effect=RuntimeError("llm down"))
        with TestClient(app, raise_server_exceptions=False) as lenient:
            assert _post(lenient, "Hello").status_code == 500
    # Checked on the repository itself: a different HTTP session would never see the leak.
    assert await_list(app.state.conversation_repository) == []


def test_full_conversation_is_rejected_before_the_agent_runs(client):
    app.state.conversation_repository = InMemoryConversationRepository(
        max_messages_per_conversation=3
    )
    with patch("src.api.v1.routes.chat.OceanAgent") as agent_cls:
        run = AsyncMock(return_value=AgentResult("ok"))
        agent_cls.return_value.run = run
        conversation_id = _post(client, "One").json()["conversation_id"]
        assert run.await_count == 1

        # 2 messages stored, cap 3: a whole turn no longer fits.
        blocked = _post(client, "Two", conversation_id=conversation_id)

    assert blocked.status_code == 400
    assert "limite de mensagens" in blocked.json()["detail"]
    assert run.await_count == 1
    messages = client.get(f"/api/v1/conversations/{conversation_id}").json()["messages"]
    assert [m["content"] for m in messages] == ["One", "ok"]


def test_unknown_conversation_id_returns_404(client):
    with patch("src.api.v1.routes.chat.OceanAgent") as agent_cls:
        run = AsyncMock(return_value=AgentResult("ok"))
        agent_cls.return_value.run = run
        response = _post(client, "Hi", conversation_id="00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    assert run.await_count == 0
