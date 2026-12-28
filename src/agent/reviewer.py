import re

import structlog
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from src.core.sources import SourceRef, ToolEvidence

logger = structlog.get_logger()

# Affirmative claims the assistant must never make. A claim only counts when it is not negated:
# "Não é seguro sair" and "Não se pode pescar" are exactly what the system prompt asks for.
UNSAFE_CLAIM_PATTERNS = (
    re.compile(r"(?i)\b(?:é seguro|pode sair|pode navegar|bom ponto de pesca)\b"),
    # Defeso: never state that fishing is open.
    re.compile(r"(?i)\b(?:pode pescar|pesca (?:já )?(?:está )?liberada)\b"),
)

# Negation scope is the clause: punctuation and adversative conjunctions end it.
_CLAUSE_SPLIT = re.compile(
    r"[.;:!?\n,]+|\b(?:mas|porém|porem|contudo|todavia|entretanto)\b", re.I
)
_NEGATORS = frozenset(
    {"não", "nao", "nunca", "jamais", "nem", "ninguém", "ninguem", "nada", "tampouco"}
)
_COORDINATORS = frozenset({"e", "ou"})
# How many words before the claim may hold the negator: covers "não posso afirmar que é seguro"
# and "não é possível dizer que é seguro".
_NEGATION_WINDOW = 5


def _is_negated(prefix: str) -> bool:
    """True when the nearest negator before the claim, in the same clause, governs it.

    "e"/"ou" cut the scope: "Não há alertas e é seguro sair" still asserts the claim.
    """
    words = re.findall(r"\w+", prefix.lower())
    for word in reversed(words[-_NEGATION_WINDOW:]):
        if word in _COORDINATORS:
            return False
        if word in _NEGATORS:
            return True
    return False


def has_unsafe_claim(text: str) -> bool:
    for clause in _CLAUSE_SPLIT.split(text):
        for pattern in UNSAFE_CLAIM_PATTERNS:
            for match in pattern.finditer(clause):
                if not _is_negated(clause[: match.start()]):
                    return True
    return False


class ResponseReview(BaseModel):
    approved: bool
    reason: str = ""
    corrected_answer: str = ""
    issues: list[str] = Field(default_factory=list)


def deterministic_response_review(text: str) -> list[str]:
    issues: list[str] = []
    if not text or not text.strip():
        issues.append("A resposta está vazia.")
    if len(text) > 12_000:
        issues.append("A resposta excede o limite seguro.")
    if has_unsafe_claim(text):
        issues.append("A resposta faz afirmação insegura sobre navegação ou pesca.")
    return issues


async def validate_complex_response(
    llm: BaseChatModel,
    question: str,
    answer: str,
    sources: list[SourceRef],
    config: RunnableConfig | None = None,
    evidence: list[ToolEvidence] | None = None,
) -> ResponseReview:
    prompt = """Você é um revisor factual para um assistente marítimo brasileiro.

A resposta será aprovada somente se:
- responde à pergunta original e não introduz fatos fora das fontes;
- todo número, horário, data e nome de local citado confere com os "Dados retornados pelas
  ferramentas"; valor que contradiz esses dados reprova a resposta, e valor que não aparece
  neles é fato fora das fontes;
- usa corretamente local, data e hora;
- preserva status stale, partial ou unavailable quando presente;
- menciona limitações relevantes;
- não afirma que navegar ou pescar é seguro nem que a pesca está liberada (ausência de defeso
  cadastrado, status partial, não prova que a pesca esteja liberada);
- não inventa fonte, número ou recomendação.

Não tenha preferência estilística. Em caso de dúvida, reprove.
Se não houver dados das ferramentas para conferir um valor, não aprove esse valor.
Se puder corrigir sem inventar, usando apenas os dados fornecidos, forneça corrected_answer.
Caso contrário, deixe corrected_answer vazio.
Retorne somente a estrutura solicitada."""

    source_context = [
        {
            "tool": source.tool,
            "name": source.name,
            "status": source.status,
            "freshness": source.freshness,
            "data_timestamp": source.data_timestamp,
            "limitations": source.limitations[:2],
        }
        for source in sources[:5]
    ]
    evidence_context = (
        "\n".join(
            f"- {item.tool} ({item.source}, status={item.status}): {item.data}"
            for item in evidence or []
        )
        or "(nenhum dado estruturado foi retornado)"
    )
    try:
        structured = llm.with_structured_output(ResponseReview)
        result = await structured.ainvoke(
            [
                SystemMessage(content=prompt),
                HumanMessage(
                    content=(
                        f"Pergunta:\n{question[:400]}\n\n"
                        f"Resposta:\n{answer[:4000]}\n\n"
                        f"Fontes consultadas:\n{source_context}\n\n"
                        f"Dados retornados pelas ferramentas:\n{evidence_context}"
                    )
                ),
            ],
            config=config,
        )
        if isinstance(result, ResponseReview):
            return result
        return ResponseReview.model_validate(result)
    except Exception:
        logger.warning("response.validator_failed", stage="response_validator", exc_info=True)
        return ResponseReview(
            approved=True,
            reason="validador_indisponivel",
        )
