"""Fontes de dados usadas em uma resposta (proveniência vinda do servidor MCP).

O servidor MCP devolve, em toda ferramenta, `source`, `source_url`, `retrieved_at`,
`data_timestamp`, `freshness`, `status`, `attribution`, `license` e `limitations`.
Aqui esses campos viram uma lista de fontes para o frontend e um rodapé de atribuição.
"""

import json
from typing import Any

from pydantic import BaseModel, Field

# Fonte que falhou não é "fonte consultada": fica fora da lista.
_EXCLUDED_STATUS = {"unavailable"}


class SourceRef(BaseModel):
    tool: str
    name: str
    url: str | None = None
    retrieved_at: str | None = None  # ISO 8601, UTC
    data_timestamp: str | None = None  # a que momento o dado se refere
    status: str | None = None
    freshness: str | None = None
    attribution: str | None = None
    license: str | None = None
    limitations: list[str] = Field(default_factory=list)


# Evidence handed to the response validator. It is a size-capped copy of what each tool returned,
# kept apart from SourceRef so it never reaches the frontend.
MAX_EVIDENCE_CHARS_PER_TOOL = 2_500
MAX_EVIDENCE_CHARS_TOTAL = 8_000
MAX_EVIDENCE_ITEMS = 6


class ToolEvidence(BaseModel):
    tool: str
    source: str
    status: str | None = None
    data: str  # JSON, truncated


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


class SourceRecorder:
    """Acumula as fontes das ferramentas chamadas em UMA pergunta."""

    def __init__(self) -> None:
        self._sources: dict[tuple[str, str | None], SourceRef] = {}
        self._evidence: list[ToolEvidence] = []

    def record(self, tool_name: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        name = _text(payload.get("source"))
        if name is None or payload.get("status") in _EXCLUDED_STATUS:
            return
        limitations = payload.get("limitations")
        ref = SourceRef(
            tool=tool_name,
            name=name,
            url=_text(payload.get("source_url")),
            retrieved_at=_text(payload.get("retrieved_at")),
            data_timestamp=_text(payload.get("data_timestamp")),
            status=_text(payload.get("status")),
            freshness=_text(payload.get("freshness")),
            attribution=_text(payload.get("attribution")),
            license=_text(payload.get("license")),
            limitations=[x for x in limitations if isinstance(x, str)]
            if isinstance(limitations, list)
            else [],
        )
        self._sources.setdefault((ref.name, ref.url), ref)
        self._record_evidence(tool_name, ref, payload.get("data"))

    def _record_evidence(self, tool_name: str, ref: SourceRef, data: Any) -> None:
        if data in (None, "", [], {}) or len(self._evidence) >= MAX_EVIDENCE_ITEMS:
            return
        try:
            serialized = json.dumps(data, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            return
        if len(serialized) > MAX_EVIDENCE_CHARS_PER_TOOL:
            serialized = serialized[:MAX_EVIDENCE_CHARS_PER_TOOL] + "…[truncated]"
        self._evidence.append(
            ToolEvidence(tool=tool_name, source=ref.name, status=ref.status, data=serialized)
        )

    @property
    def evidence(self) -> list[ToolEvidence]:
        """Tool data for the validator, capped in total size (earliest calls first)."""
        kept: list[ToolEvidence] = []
        remaining = MAX_EVIDENCE_CHARS_TOTAL
        for item in self._evidence:
            if remaining <= 0:
                break
            if len(item.data) > remaining:
                item = item.model_copy(update={"data": item.data[:remaining] + "…[truncated]"})
            kept.append(item)
            remaining -= len(item.data)
        return kept

    @property
    def sources(self) -> list[SourceRef]:
        return list(self._sources.values())

    def attribution_footer(self) -> str:
        """Atribuições exigidas pelas fontes (ex.: Open-Meteo, Global Fishing Watch).

        Anexada pelo código, e não pelo modelo, porque é obrigação de licença.
        """
        seen: list[str] = []
        for ref in self._sources.values():
            if ref.attribution and ref.attribution not in seen:
                seen.append(ref.attribution)
        return ("\n\nAtribuição: " + "; ".join(seen)) if seen else ""
