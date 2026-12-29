from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
import re
import unicodedata
from typing import Literal

import structlog
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

logger = structlog.get_logger()
BRASILIA = timezone(timedelta(hours=-3))
HISTORY_TAIL = 4

MARINE_TERM_NORMALIZATION = (
    (re.compile(r"\bpr(?:é|e)[\s_-]*a?mar\b", re.IGNORECASE), "preamar"),
    (re.compile(r"\bpré[\s_-]*ma(?:r)?e\b", re.IGNORECASE), "preamar"),
    (re.compile(r"\bbaixa[\s_-]*mar\b", re.IGNORECASE), "baixamar"),
    (re.compile(r"\bmar(?:é)?\s+alta\b", re.IGNORECASE), "preamar"),
    (re.compile(r"\bmar(?:é)?\s+baixa\b", re.IGNORECASE), "baixamar"),
)

def _fold(text: str) -> str:
    """Lowercase and strip accents, so "maré", "MARÉ" and "mare" match the same pattern."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _any(patterns: Sequence[re.Pattern[str]], text: str) -> bool:
    return any(pattern.search(text) for pattern in patterns)


# Route patterns run on the folded text and use word boundaries, so "mar" never matches inside
# "marina" or "amar", and "x" or "entre" alone no longer make a question "complex" (which costs
# an extra validator call).
COMPLEX_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bcompar\w*",
        r"\bdiferen\w*",
        r"\bversus\b",
        r"\bvs\b",
        r"\bmais (?:alto|baixo)s?\b",
    )
)
# "Santos x Recife": a bare "x" only counts between two capitalised words in the original text.
COMPLEX_VERSUS_X = re.compile(r"\b[A-ZÀ-Ý]\w+ x [A-ZÀ-Ý]\w+")

KNOWLEDGE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        # "o que esperar do mar amanhã" is a forecast, not a concept: only definition forms count.
        r"\bo ?que (?:e|sao|significa\w*|quer dizer)\b",
        r"\bsignifica\w*",
        r"\bconceito\b",
        r"\bcomo funciona\w*",
        r"\bexpli(?:que|ca|car)\b",
    )
)

LIVE_DATA_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bmares?\b",
        r"\bmar\b",
        r"\bpreamar\b",
        r"\bbaixamar\b",
        r"\bondas?\b",
        r"\bventos?\b",
        r"\bdefeso\b",
        r"\bpesc\w*",
        r"\bembarc\w*",
        r"\bnavios?\b",
        r"\bportos?\b",
    )
)

AMBIGUITY_MARKERS = (
    "e amanhã",
    "e hoje",
    "e ontem",
    " e em ",
)

CONTINUATION_MARKERS = (
    "como está",
    "como ficam",
    "como será",
    "e lá",
    "e aqui",
)


class RefinedQuestion(BaseModel):
    intent: str = Field(description="Intenção marítima curta e normalizada")
    route: Literal["simple", "live_data", "knowledge", "complex"] = Field(
        default="live_data",
        description="Rota: simple, live_data, knowledge ou complex",
    )
    location: str | None = Field(default=None, description="Local brasileiro mencionado ou inferido")
    date: str | None = Field(default=None, description="Data no formato AAAA-MM-DD")
    metric: str | None = Field(default=None, description="Informação solicitada, como maré ou ondas")
    refined_query: str = Field(description="Pergunta completa pronta para execução pelas ferramentas")
    needs_clarification: bool = False
    clarification_question: str = ""


def normalize_marine_terms(message: str) -> str:
    normalized = message.strip()
    for pattern, replacement in MARINE_TERM_NORMALIZATION:
        normalized = pattern.sub(replacement, normalized)
    return normalized


def needs_llm_refinement(message: str, history: Sequence[BaseMessage] = ()) -> bool:
    normalized = normalize_marine_terms(message).lower()
    if any(marker in normalized for marker in AMBIGUITY_MARKERS):
        return True
    if len(normalized) <= 24 and any(
        marker in normalized for marker in CONTINUATION_MARKERS
    ):
        return True
    if normalized.rstrip().endswith((" lá?", " lá!", " lá.", " aqui?", " aqui!", " aqui.")):
        return True
    if len(list(history)) > 0 and normalized.startswith(("e ", "lá ", "isso ", "aqu")):
        return True
    return False


def deterministic_refinement(message: str) -> RefinedQuestion:
    normalized = normalize_marine_terms(message)
    folded = _fold(normalized)

    if _any(COMPLEX_PATTERNS, folded) or COMPLEX_VERSUS_X.search(normalized):
        route: Literal["simple", "live_data", "knowledge", "complex"] = "complex"
    elif _any(KNOWLEDGE_PATTERNS, folded):
        route = "knowledge"
    elif _any(LIVE_DATA_PATTERNS, folded):
        route = "live_data"
    else:
        route = "simple"

    return RefinedQuestion(
        intent=route,
        route=route,
        refined_query=normalized,
    )


def _render_history(history: Sequence[BaseMessage]) -> str:
    tail = list(history)[-HISTORY_TAIL:]
    if not tail:
        return "(sem histórico)"
    return "\n".join(f"{message.type}: {str(message.content)[:300]}" for message in tail)


async def refine_question(
    llm: BaseChatModel,
    message: str,
    history: Sequence[BaseMessage] = (),
    config: RunnableConfig | None = None,
) -> RefinedQuestion:
    today = datetime.now(BRASILIA).strftime("%Y-%m-%d")
    prompt = f"""Você refina perguntas para um agente marítimo brasileiro.

Data de hoje em Brasília: {today}.

Converta perguntas vagas em uma consulta objetiva. Preserve o significado original.
Use o histórico apenas para resolver referências como "lá", "amanhã" ou "e em Santos".
Não invente local ou data. Se faltar uma informação essencial, marque needs_clarification=true
e faça uma pergunta curta em clarification_question.

Classifique a rota:
- simple: resposta curta sem comparação nem dado atual;
- live_data: condição atual ou previsão de mar, maré ou defeso;
- knowledge: conceito ou explicação encontrada no RAG;
- complex: múltiplos locais, datas, métricas ou ferramentas, ou comparação.

Retorne somente a estrutura solicitada."""

    try:
        structured = llm.with_structured_output(RefinedQuestion)
        result = await structured.ainvoke(
            [
                SystemMessage(content=prompt),
                HumanMessage(
                    content=f"Histórico recente:\n{_render_history(history)}\n\n"
                    f"Pergunta do usuário:\n{message}"
                ),
            ],
            config=config,
        )
        if isinstance(result, RefinedQuestion):
            return result
        return RefinedQuestion.model_validate(result)
    except Exception:
        logger.warning("question.refiner_failed", stage="question_refiner", exc_info=True)
        # The route comes from the deterministic rules, not from a blind default.
        return deterministic_refinement(message)
