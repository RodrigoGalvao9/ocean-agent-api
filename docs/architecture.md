# Arquitetura

```text
ocean-frontend
  -> ocean-agent-api
       -> LangGraph
       -> Groq
       -> servidor MCP
            -> PostgreSQL
            -> Qdrant
            -> Redis
            -> fontes externas
```

Esta API não contém credenciais nem modelos de recuperação vetorial. Qdrant, Cloudflare, embeddings e bancos pertencem ao servidor MCP/ingestor.

## Fluxo de uma pergunta

```text
pergunta
  -> validação e normalização local
  -> portão de escopo
  -> refinador condicional OpenRouter
  -> LangGraph + Groq
  -> ferramentas MCP/Qdrant
  -> revisor determinístico
  -> revisor Ultra somente em perguntas complexas
  -> resposta
```

O histórico longo é resumido localmente antes de ser enviado aos modelos. O refinador só é chamado para perguntas ambíguas ou continuadas. Consultas claras seguem diretamente para o Groq e o MCP.

As respostas complexas usam uma única tentativa de validação/correção. O Validador recebe a resposta, os metadados das fontes e uma cópia limitada dos dados devolvidos pelas ferramentas, e por isso consegue conferir números, horários e datas. Falhas ou timeouts do refinador não interrompem o fluxo principal. Se o Validador falhar, a resposta segue sem essa revisão (padrão, `OPENROUTER_VALIDATOR_FAIL_CLOSED=false`) ou é recusada (`true`); a métrica `ocean_response_validations_total{result="unavailable"}` registra os casos.

## Estrutura

```text
src/
├── agent/          LangGraph e portão de escopo
├── api/            Rotas, schemas, dependências e middleware
├── conversations/  Modelos e repositório em memória
├── core/           Configuração, fontes e exceções
├── llm/            Inicialização do Groq
├── mcp/            Cliente MCP e adaptação das ferramentas
├── observability/  Logging, métricas e tracing
└── security/       Limites e validações
```
