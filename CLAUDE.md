# Structa

Copiloto de migração de dados com IA. Plano completo em `docs/plano.md`.
Trabalho por fases, uma por vez: apresentar o plano da fase, esperar aprovação do autor, mostrar a evidência do critério de aceite e parar.

## Stack

- Python 3.13, workspace `uv` com um único `uv.lock`; FastAPI, Pydantic
- PostgreSQL 18 com pgvector
- Next.js 16, React 19, TypeScript 6, pnpm
- Docker Compose; GitHub Actions
- Fases futuras: LangGraph, Langfuse, DeepEval, servidor MCP

## Estrutura

- `apps/api/`: FastAPI (`structa_api`)
- `apps/web/`: Next.js
- `packages/core/`: domínio puro (`structa_core`). Não importa `structa_api`, FastAPI nem drivers de banco; o `import-linter` verifica.
- `docs/adr/`: decisões de arquitetura
- Pastas de `packages/agent`, `packages/mcp`, `datasets/` e `evals/` nascem nas suas fases.

## Comandos

```sh
docker compose up --build --wait      # sobe db, api e web
docker compose down                   # derruba (acrescente -v para apagar o banco)

uv sync                               # dependências Python
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run lint-imports
uv run pytest                         # unitários
uv run pytest -m integration          # exige DATABASE_URL e banco no ar

cd apps/web
pnpm install
pnpm lint && pnpm typecheck && pnpm test && pnpm build
```

## Convenções

- Testes antes da implementação nas partes determinísticas.
- Commits pequenos, no formato Conventional Commits.
- Código, identificadores e mensagens de commit em inglês. Documentos e ADRs em português. README final em inglês.
- Versões fixadas em `uv.lock` e `apps/web/pnpm-lock.yaml`. Consultar a documentação atual antes de usar uma biblioteca nova.
- Toda decisão de IA (modelo, prompt, limiar, métrica) ganha uma ADR em português, escrita para ser defendida em entrevista.
- Erros de infraestrutura não vazam detalhes na resposta HTTP; vão para o log.

## Regras inegociáveis

- Nenhum código, dado, esquema ou regra de negócio de empregador ou cliente. Só dados sintéticos criados aqui.
- Nenhum segredo no repositório. Manter `.env.example` atualizado.
- O LLM não escreve SQL livre. Ele produz uma especificação de mapeamento validada, e código determinístico gera o ETL.
- Nomes de colunas e valores de amostra são entrada não confiável (risco de injeção de prompt).
- Nenhum vínculo é dado como melhor sem medição contra o gabarito.
- Pedir autorização antes de publicar, fazer deploy ou gastar com API.
