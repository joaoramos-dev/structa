# ADR 0002: Pipeline em grafo em vez de agentes autônomos

- Status: aceita (a implementação começa na Fase 3)
- Data: 2026-12-18

## Contexto

O sistema precisa sugerir vínculos entre colunas de dois esquemas, com confiança e justificativa, e deixar uma pessoa aprovar ou corrigir. O objetivo do projeto é mostrar engenharia de IA mensurável: acerto contra gabarito, custo, latência e segurança.

## Decisão

Um pipeline com etapas fixas, orquestrado como grafo (LangGraph, a partir da Fase 4):

`ler esquemas` → `perfilar colunas` → `buscar candidatos` → `LLM decide e justifica` → `validar` → `aprovação sugerida` ou `revisão humana` → `gerar especificação` → `gerar ETL` → `simular carga e conciliar`

- Só uma etapa chama o LLM, com saída estruturada e validada por Pydantic.
- O LLM escolhe entre candidatos e justifica. Não escreve SQL: o ETL sai de código determinístico a partir da especificação aprovada.
- Cada etapa tem entrada e saída tipadas, para ser medida e testada sozinha.

## Por quê

- **Mensurável:** dá para atribuir um erro a uma etapa (a busca não trouxe o candidato certo ou o LLM escolheu mal) e comparar com a linha de base sem IA.
- **Custo previsível:** número fixo de chamadas por coluna, com limite por execução.
- **Seguro:** saída estruturada e geração determinística de SQL reduzem o efeito de injeção de prompt vinda de nomes de colunas e amostras.
- **Revisão humana natural:** a pausa é um nó do grafo, com estado salvo e retomada.

## Alternativas consideradas

- **Prompt único com os dois esquemas:** simples, mas caro e frágil em esquemas grandes. Fica como comparação na Fase 3.
- **Vários agentes autônomos conversando:** vistoso, porém difícil de avaliar, mais caro e com comportamento menos reprodutível. Descartado na v1.

## Consequências

- Mais código de orquestração do que um prompt único.
- Ganho: números de acerto, custo e latência por etapa, que sustentam as decisões nas fases seguintes.
