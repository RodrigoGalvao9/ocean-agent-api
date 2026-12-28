# Docker e deploy

## Docker

```powershell
docker build -t ocean-agent-api .
docker run --env-file .env -p 8000:8000 ocean-agent-api
```

O Docker Compose disponibiliza Redis, Redis Insight, Prometheus e Grafana:

```powershell
docker compose up -d
docker compose --profile api up -d
```

A imagem usa Python 3.14 (a mesma versão que gerou o `requirements.txt`) e instala **somente** as dependências travadas do `requirements.txt`. Para atualizar dependências, regenere o lock:

```powershell
pip-compile --extra=test --output-file=requirements.txt pyproject.toml
```

No Compose, o serviço `api` já sobrescreve o `.env` com:

```text
ENVIRONMENT=development
REDIS_URL=redis://redis:6379/0
MCP_SERVER_URL=http://host.docker.internal:8001/mcp
```

O Grafana exige `GRAFANA_ADMIN_PASSWORD` no `.env` (o Compose não sobe sem ele). As imagens do Redis Insight, Prometheus e Grafana têm versão fixa no `docker-compose.yml`; o Dependabot propõe as atualizações.

## Render

Publique primeiro o servidor MCP e depois esta API.

O `render.yaml` descreve o serviço (Docker, health check em `/health`, variáveis com `sync: false` para os segredos). Ele documenta a configuração de produção; antes de vincular o Blueprint a um serviço que já existe, confira no painel do Render se o nome e a região batem, para não criar um serviço duplicado.

Em produção:

- `MCP_SERVER_URL` deve usar HTTPS;
- `MCP_AUTH_TOKEN` é obrigatório;
- o token deve ser igual ao configurado no MCP;
- `CONVERSATION_SESSION_SECRET` deve ser um segredo forte;
- `ENVIRONMENT=production`;
- `METRICS_TOKEN` deve proteger `/metrics`, quando utilizado.
- `OPENROUTER_API_KEY` ativa o refinador opcional da pergunta;
- `OPENROUTER_REFINER_MODEL` define o modelo barato usado pelo refinador.
- `OPENROUTER_VALIDATOR_MODEL` define o modelo usado para revisar consultas complexas.
- `OPENROUTER_REFINER_ENABLED=false` desliga chamadas externas ao refinador;
- `OPENROUTER_REFINER_TIMEOUT_SECONDS` deve permanecer baixo para evitar esperas longas.
- `OPENROUTER_VALIDATOR_TIMEOUT_SECONDS` limita o Validador de consultas complexas.
- `RAG_TOP_K` limita o número máximo de trechos pedido ao MCP de conhecimento.
- `HISTORY_KEEP_MESSAGES` mantém somente as mensagens recentes sem resumo.
- `HISTORY_SUMMARY_CHARS` limita o resumo determinístico do histórico.
