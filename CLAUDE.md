# Structa

Copiloto de migração de dados com IA. Plano completo em `docs/plano.md`.
Trabalho por fases, uma por vez: apresentar o plano da fase, esperar aprovação do autor, mostrar a evidência do critério de aceite e parar.
Ordem de execução das fases: 0, 1, 2, 5, 3, 4, 6 a 10. Os números não mudam.

## Stack

- Python 3.13, workspace `uv` com um único `uv.lock`; FastAPI, Pydantic
- PostgreSQL 18 com pgvector
- Next.js 16, React 19, TypeScript 6, pnpm
- Docker Compose; GitHub Actions
- LangGraph, com estado no PostgreSQL
- Langfuse, opcional e desligado por padrão
- Fases futuras: servidor MCP

## Estrutura

- `apps/api/`: FastAPI (`structa_api`)
- `apps/web/`: Next.js
- `packages/core/`: domínio puro (`structa_core`): esquemas, transformações, gabarito, consistência, formato de previsão, linha de base, prompt e validação da resposta do modelo, alertas, memória de correções, especificação da migração e geração do SQL. Não importa `structa_agent`, `structa_api`, `structa_datagen`, `structa_evals`, `structa_llm`, `structa_migrate`, FastAPI, Faker, clientes de modelo nem drivers de banco; o `import-linter` verifica.
- `packages/datagen/`: gerador de dados sintéticos (`structa_datagen`, CLI `structa-datagen`). Ferramenta de desenvolvimento.
- `packages/migrate/`: executa a migração no PostgreSQL, concilia e gera o relatório (`structa_migrate`, CLI `structa-migrate`). Ver ADR 0005.
- `packages/llm/`: provedores de modelo (Gemini, Ollama), cache de respostas, limite de gasto e rastreamento opcional (`structa_llm`). Ver ADRs 0006 e 0008.
- `packages/agent/`: grafo com pausa para revisão, memória em PostgreSQL e entrega (`structa_agent`, CLI `structa-agent`). Não importa `structa_datagen`, `structa_evals` nem `structa_api`. Ver ADR 0007.
- `datasets/`: pares `dev/`, `test/` e `agent/` (só para medir o agente), gabaritos e `test.lock`. Ver `datasets/README.md`.
- `docs/adr/`: decisões de arquitetura
- `evals/`: métricas, calibração e relatórios (`structa_evals`, CLI `structa-eval`). Configuração calibrada em `evals/configs/`, relatórios em `evals/reports/`. Ver ADRs 0004 e 0008.
- A pasta `packages/mcp` nasce na sua fase.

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
uv run structa-datagen verify         # gabaritos, consistência, mínimos, test.lock
uv run structa-datagen generate       # regenera dados (determinístico)
uv run structa-eval calibrate         # calibra a linha de base, só no dev
uv run structa-eval baseline          # relatório da linha de base (dev e teste)

# Modelo: responde do cache em evals/llm/; sem --offline, chama o provedor (exige GEMINI_API_KEY e autorização)
uv run structa-eval llm --split dev --repeat 3 --offline   # chamada única; --system pipeline para o modo por tabela
uv run structa-eval delivery          # linhas certas no destino, por mapeador (exige DATABASE_URL)
uv run structa-eval agent --offline   # memória e erros plantados, com evals/configs/agent.json; cache em evals/llm-agent/
uv run structa-eval gate --offline    # o prompt atual contra os mínimos de evals/configs/gate.json; sem --offline, chama o modelo
uv run structa-eval attacks --offline # ataques de injeção contra o modelo (ADR 0009); cache em evals/llm-attacks/
uv run pytest -m ollama               # exige servidor Ollama e OLLAMA_MODEL

# Migração: PASTA tem source.schema.json, target.schema.json e source/*.csv. Saída em migration-output/
uv run structa-migrate spec PASTA                                       # especificação a partir do gabarito
uv run structa-migrate generate PASTA --spec migration-output/spec.yaml # script SQL para o psql
uv run structa-migrate simulate PASTA --spec migration-output/spec.yaml # executa e desfaz (exige DATABASE_URL)
uv run structa-migrate run PASTA --spec migration-output/spec.yaml      # carrega de verdade (exige DATABASE_URL)

# Agente: estado e memória em DATABASE_URL (schema structa_agent). A revisão é um arquivo YAML
uv run structa-agent preview PASTA                 # mostra o que start enviaria ao modelo; não envia nada
uv run structa-agent start PASTA --thread NOME      # propõe e pausa (chama o modelo; --accept-data-use no Gemini; --cap US$ por migração; --trace envia ao Langfuse)
uv run structa-agent show NOME                      # grava migration-output/NOME/review.yaml
uv run structa-agent resume NOME --review ARQUIVO   # entrega a revisão; sem --review, continua depois de um erro
uv run structa-agent memory list                    # e: memory delete CHAVE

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
- Transformação nova exige versão em Python, versão em SQL e entrada no teste de igualdade (`packages/migrate/tests`).

## Regras inegociáveis

- Nenhum código, dado, esquema ou regra de negócio de empregador ou cliente. Só dados sintéticos criados aqui.
- Nenhum segredo no repositório. Manter `.env.example` atualizado.
- O LLM não escreve SQL livre. Ele produz uma especificação de mapeamento validada, e código determinístico gera o ETL.
- Nomes de colunas e valores de amostra são entrada não confiável (risco de injeção de prompt).
- Valor da origem só vai ao modelo, à memória ou a um alerta se passar por `structa_core.profile.is_code` e a coluna não for `sensitive`. Limites de entrada ficam em `structa_migrate.runner` e `structa_core.schema`.
- Nenhum vínculo é dado como melhor sem medição contra o gabarito. Todo mapeador devolve um `PredictionSet` e é medido por `structa_evals`.
- Correção de vínculo só é entregue ou lembrada depois da aprovação de uma pessoa, e a aprovação vale só para a proposta exata que ela viu.
- O conjunto `datasets/test/` é congelado: nunca ajustar prompts, limiares ou memória contra ele. Mudá-lo exige `structa-datagen lock` em commit explícito.
- Mudança de prompt ou de modelo padrão só entra com as respostas novas e `structa-eval gate` aprovado. Baixar um mínimo de `evals/configs/gate.json` exige autorização do autor.
- O rastreamento nunca envia nomes, amostras, códigos, prompts ou respostas.
- Pedir autorização antes de publicar, fazer deploy ou gastar com API.
