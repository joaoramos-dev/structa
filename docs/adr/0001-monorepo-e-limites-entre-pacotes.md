# ADR 0001: Monorepo com limites verificados entre pacotes

- Status: aceita
- Data: 2026-12-18

## Contexto

O Structa tem uma API em Python, uma interface em Next.js e, nas próximas fases, um agente, um servidor MCP, dados sintéticos e avaliações. Tudo muda junto nas primeiras fases, e o autor trabalha sozinho.

## Decisão

- Um único repositório.
- Python em um workspace `uv` com um só `uv.lock`: `apps/api` (`structa_api`) e `packages/core` (`structa_core`). Novos pacotes entram como membros do workspace na sua fase.
- `packages/core` é o domínio puro: perfilamento, especificação de mapeamento e geração de ETL. Não pode importar a API, FastAPI, Starlette, Uvicorn, psycopg nem pydantic-settings.
- O `import-linter` verifica essa regra no CI. A própria documentação do `uv` avisa que ele não impede um membro de importar dependências declaradas por outro.
- O frontend fica em `apps/web`, com `pnpm` e lockfile próprio. Não há pacote JavaScript compartilhado para justificar um workspace `pnpm`.

## Consequências

- Uma mudança que atravessa API e domínio cabe em um commit e em um PR.
- O domínio pode ser testado e reutilizado (pelo servidor MCP, por exemplo) sem subir servidor web nem banco.
- Custo: dois gerenciadores de pacotes (uv e pnpm) e um contrato de imports para manter.

## Alternativas consideradas

- **Repositórios separados para API e web:** mais cerimônia de versionamento sem ganho para uma pessoa só.
- **Um pacote Python único:** mais simples hoje, mas sem fronteira verificável entre domínio e infraestrutura, que é justamente o que mantém o gerador de ETL determinístico e testável.
