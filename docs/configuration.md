# Configuração

As configurações vêm de variáveis de ambiente e podem ser mantidas no arquivo `.env`.
Não registre valores reais ou credenciais no repositório.

## Integrações obrigatórias

| Variável | Padrão | Descrição |
|---|---|---|
| `GROQ_API_KEY` | vazio | Chave da API Groq |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Modelo usado pelo agente |
| `MCP_SERVER_URL` | `http://localhost:8001/mcp` | Endpoint MCP |
| `MCP_AUTH_TOKEN` | vazio | Bearer enviado ao MCP |
| `ALLOWED_TOOLS` | lista padrão | Ferramentas MCP liberadas |

## MCP

| Variável | Padrão | Descrição |
|---|---|---|
| `REQUEST_TIMEOUT_SECONDS` | `30` | Timeout com servidor considerado acordado |
| `MCP_COLD_START_TIMEOUT_SECONDS` | `60` | Tempo adicional na primeira chamada após pausa |
| `MCP_WARM_WINDOW_SECONDS` | `600` | Período em que o MCP é considerado acordado |
| `MCP_TOOLS_CACHE_TTL_SECONDS` | `300` | Validade da lista de ferramentas |
| `MAX_TOOL_OUTPUT_CHARS` | `12000` | Limite de saída enviada ao modelo |

## Aplicação e CORS

| Variável | Padrão | Descrição |
|---|---|---|
| `API_HOST` | `0.0.0.0` | Interface HTTP |
| `API_PORT` | `8000` | Porta HTTP |
| `LOG_LEVEL` | `INFO` | Nível de logs |
| `ENVIRONMENT` | `production` | Ambiente de execução. Fora de `development` a API exige `CONVERSATION_SESSION_SECRET`, `MCP_AUTH_TOKEN` e `MCP_SERVER_URL` em HTTPS, e só sobe se todos estiverem definidos. Para rodar localmente, use `ENVIRONMENT=development` |
| `CORS_ORIGINS` | `http://localhost:5173` | Origens separadas por vírgula |
| `TRUSTED_PROXY_HOPS` | `1` | Quantidade de proxies confiáveis |
| `GROQ_API_KEY` | vazio | Chave do modelo principal Groq |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Modelo principal |
| `OPENROUTER_API_KEY` | vazio | Chave compartilhada do refinador e Validador OpenRouter |
| `OPENROUTER_REFINER_MODEL` | `nvidia/nemotron-3.5-lightning:free` | Modelo usado para estruturar a pergunta |
| `OPENROUTER_VALIDATOR_MODEL` | `nvidia/nemotron-3-ultra:free` | Modelo usado para revisar consultas complexas |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | Endpoint compatível da OpenRouter |
| `OPENROUTER_REFINER_ENABLED` | `true` | Usa o Lightning somente em perguntas ambíguas |
| `OPENROUTER_REFINER_TIMEOUT_SECONDS` | `8` | Timeout curto do refinador |
| `OPENROUTER_VALIDATOR_TIMEOUT_SECONDS` | `15` | Timeout do validador complexo |
| `OPENROUTER_VALIDATOR_FAIL_CLOSED` | `false` | Se o validador falhar ou expirar: `false` entrega a resposta sem essa revisão (a revisão determinística continua); `true` recusa a resposta complexa |
| `RAG_TOP_K` | `5` | Máximo de resultados de conhecimento enviados ao RAG |
| `HISTORY_KEEP_MESSAGES` | `4` | Mensagens recentes mantidas sem resumo |
| `HISTORY_SUMMARY_CHARS` | `600` | Limite do resumo determinístico do histórico |

## Redis e conversas

| Variável | Padrão | Descrição |
|---|---|---|
| `REDIS_URL` | vazio | Redis compartilhado |
| `CONVERSATION_SESSION_SECRET` | vazio em development | Assinatura do cookie de conversas |
| `RATE_LIMIT_ENABLED` | `true` | Habilita limites |
| `RATE_LIMIT_CHAT_PER_MINUTE` | `8` | Limite por IP por minuto |
| `RATE_LIMIT_CHAT_PER_DAY` | `100` | Limite por IP por dia |
| `RATE_LIMIT_GLOBAL_PER_MINUTE` | `60` | Limite global por minuto |
| `RATE_LIMIT_READ_PER_MINUTE` | `60` | Limite de operações de leitura |
| `MAX_REQUEST_BODY_BYTES` | `16384` | Tamanho máximo do corpo |
| `MAX_HISTORY_MESSAGES` | `12` | Histórico enviado ao modelo |
| `MAX_MESSAGES_PER_CONVERSATION` | `60` | Mensagens por conversa |
| `MAX_CONVERSATIONS` | `1000` | Conversas mantidas em memória |

Sem Redis, os limites são mantidos somente na instância local.
