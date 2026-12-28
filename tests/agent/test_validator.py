import json
from unittest.mock import AsyncMock, MagicMock, patch

from langchain_core.messages import AIMessage

from src.agent.graph import OceanAgent
from src.agent.refiner import RefinedQuestion
from src.agent.reviewer import ResponseReview, validate_complex_response
from src.agent.scope import ScopeDecision
from src.core.config import Settings
from src.core.sources import (
    MAX_EVIDENCE_CHARS_PER_TOOL,
    MAX_EVIDENCE_CHARS_TOTAL,
    MAX_EVIDENCE_ITEMS,
    SourceRecorder,
)

REJECTED_TEXT = "Não consegui confirmar esta resposta"


def _payload(**kw):
    base = {"status": "ok", "source": "Open-Meteo Marine", "data": {"wave_height_m": 1.2}}
    return {**base, **kw}


class FakeValidatorLLM:
    """Stands in for the validator model. It only sees what the prompt contains."""

    def __init__(self, decide):
        self.decide = decide
        self.seen: list[str] = []

    def with_structured_output(self, _schema):
        return self

    async def ainvoke(self, messages, config=None):
        text = messages[-1].content
        self.seen.append(text)
        return self.decide(text)


class BrokenValidatorLLM:
    def with_structured_output(self, _schema):
        return self

    async def ainvoke(self, messages, config=None):
        raise TimeoutError("validator timed out")


# --- SourceRecorder evidence -------------------------------------------------------------


def test_recorder_keeps_tool_data_as_evidence_but_not_in_sources():
    recorder = SourceRecorder()
    recorder.record("get_marine_conditions", _payload())
    (evidence,) = recorder.evidence
    assert evidence.tool == "get_marine_conditions"
    assert json.loads(evidence.data) == {"wave_height_m": 1.2}
    assert "data" not in recorder.sources[0].model_dump()


def test_recorder_skips_empty_data_and_unavailable_payloads():
    recorder = SourceRecorder()
    recorder.record("a", _payload(data=None))
    recorder.record("b", _payload(data={}))
    recorder.record("c", _payload(status="unavailable"))
    assert recorder.evidence == []


def test_evidence_is_capped_per_tool_in_total_and_in_count():
    recorder = SourceRecorder()
    recorder.record("big", _payload(data={"rows": "x" * 50_000}))
    assert len(recorder.evidence[0].data) <= MAX_EVIDENCE_CHARS_PER_TOOL + 20

    many = SourceRecorder()
    for index in range(MAX_EVIDENCE_ITEMS + 5):
        many.record(f"t{index}", _payload(source=f"S{index}", data={"v": "y" * 2_000}))
    assert len(many.evidence) <= MAX_EVIDENCE_ITEMS
    assert sum(len(item.data) for item in many.evidence) <= MAX_EVIDENCE_CHARS_TOTAL + 100


# --- validate_complex_response -----------------------------------------------------------


async def test_validator_prompt_contains_the_tool_data():
    recorder = SourceRecorder()
    recorder.record("get_marine_conditions", _payload())
    llm = FakeValidatorLLM(lambda text: ResponseReview(approved=True))
    await validate_complex_response(
        llm, "Como está o mar?", "Ondas de 1,2 m.", recorder.sources, evidence=recorder.evidence
    )
    assert '"wave_height_m": 1.2' in llm.seen[0]


async def test_validator_without_data_says_so_instead_of_inventing_context():
    llm = FakeValidatorLLM(lambda text: ResponseReview(approved=True))
    await validate_complex_response(llm, "q", "a", [])
    assert "nenhum dado estruturado" in llm.seen[0]


async def test_validator_failure_is_reported_as_unavailable():
    review = await validate_complex_response(BrokenValidatorLLM(), "q", "a", [])
    assert review.approved and review.reason == "validador_indisponivel"


# --- through the agent graph -------------------------------------------------------------


def _agent(answer: str, **settings_update):
    settings = Settings(
        groq_api_key="test",
        openrouter_api_key="key",
        allowed_tools="get_marine_conditions",
    ).model_copy(update=settings_update)
    mcp = MagicMock()
    mcp.list_tools = AsyncMock(
        return_value=[
            {
                "name": "get_marine_conditions",
                "description": "Condições do mar",
                "inputSchema": {"properties": {"place": {"type": "string"}}, "required": ["place"]},
            }
        ]
    )
    mcp.invoke_tool = AsyncMock(
        return_value={
            "status": "ok",
            "source": "Open-Meteo Marine",
            "attribution": "Open-Meteo.com (CC BY 4.0)",
            "retrieved_at": "2026-11-22T12:00:00Z",
            "data": {"wave_height_m": 1.2},
        }
    )

    class FakeGraph:
        def __init__(self, tools):
            self.tools = tools

        async def ainvoke(self, inputs, config=None):
            await self.tools[0].ainvoke({"place": "Recife"})
            return {"messages": [AIMessage(content=answer)]}

    return OceanAgent(settings, mcp), FakeGraph


async def _run(agent, fake_graph, validator):
    refined = RefinedQuestion(
        intent="marine_conditions",
        route="complex",
        location="Recife",
        refined_query="Compare as condições do mar em Recife.",
    )
    with patch("src.agent.graph.create_llm"), patch(
        "src.agent.graph.create_openrouter_refiner", return_value=MagicMock()
    ), patch("src.agent.graph.refine_question", AsyncMock(return_value=refined)), patch(
        "src.agent.graph.classify_scope", AsyncMock(return_value=ScopeDecision(in_scope=True))
    ), patch(
        "src.agent.graph.create_react_agent",
        side_effect=lambda llm, tools, prompt: fake_graph(tools),
    ), patch("src.agent.graph.create_openrouter_validator", return_value=validator):
        return await agent.run("Compare as condições do mar em Recife e Santos")


def _numbers_must_match_tool_data(text: str) -> ResponseReview:
    """Rejects when the answer states a wave height the tool data does not contain."""
    answer = text.split("Resposta:\n", 1)[1].split("\n\nFontes consultadas", 1)[0]
    data = text.split("Dados retornados pelas ferramentas:\n", 1)[1]
    if "3 m" in answer and "1.2" in data:
        return ResponseReview(approved=False, reason="valor contradiz os dados")
    return ResponseReview(approved=True)


async def test_answer_contradicting_tool_data_is_rejected_without_sources():
    agent, fake_graph = _agent("As ondas estão com 3 m em Recife.")
    validator = FakeValidatorLLM(_numbers_must_match_tool_data)
    result = await _run(agent, fake_graph, validator)

    assert REJECTED_TEXT in result.text
    assert result.sources == []
    assert '"wave_height_m": 1.2' in validator.seen[0]


async def test_answer_matching_tool_data_is_approved():
    agent, fake_graph = _agent("As ondas estão com 1,2 m em Recife.")
    result = await _run(agent, fake_graph, FakeValidatorLLM(_numbers_must_match_tool_data))
    assert "1,2 m" in result.text
    assert [source.name for source in result.sources] == ["Open-Meteo Marine"]


async def test_validator_outage_fails_open_by_default():
    agent, fake_graph = _agent("As ondas estão com 1,2 m em Recife.")
    result = await _run(agent, fake_graph, BrokenValidatorLLM())
    assert "1,2 m" in result.text
    assert result.sources


async def test_validator_outage_can_fail_closed():
    agent, fake_graph = _agent(
        "As ondas estão com 1,2 m em Recife.", openrouter_validator_fail_closed=True
    )
    result = await _run(agent, fake_graph, BrokenValidatorLLM())
    assert REJECTED_TEXT in result.text
    assert result.sources == []
