# Structa: copiloto de migração de dados com IA

Plano de estruturação do projeto (nome provisório original: SchemaPilot).

## Como o Claude Code deve trabalhar

1. Leia este arquivo inteiro antes de criar qualquer coisa.
2. Crie um `CLAUDE.md` curto com stack, comandos, convenções e as regras inegociáveis abaixo.
3. Execute **uma fase por vez**. Antes de cada fase, apresente o plano detalhado dela e espere aprovação. Ao terminar, mostre a evidência do critério de aceite e pare.
4. Consulte a documentação atual das bibliotecas (Context7 ou docs oficiais) antes de usá-las e fixe as versões no lockfile.
5. Escreva os testes antes da implementação nas partes determinísticas.
6. Explique as decisões de IA em português, pois o autor precisa defendê-las em entrevista.
7. Faça commits pequenos. Peça autorização antes de publicar, fazer deploy ou gastar com API.

## Regras inegociáveis

- Nenhum código, dado, esquema ou regra de negócio de empregador ou cliente. Só dados sintéticos criados aqui.
- Nenhum segredo no repositório. Manter `.env.example`.
- O LLM **não escreve SQL livre**. Ele produz uma especificação de mapeamento validada, e código determinístico gera o ETL.
- Nomes de colunas e valores de amostra são entrada não confiável (risco de injeção de prompt).
- Nenhum vínculo é dado como melhor sem medição contra o gabarito.

## Objetivo

Demonstrar engenharia de IA para vagas internacionais: agentes, RAG, MCP, avaliação, observabilidade, segurança e controle de custo.

**Uso:** a pessoa envia o esquema de origem e o de destino, com amostras. O sistema sugere os vínculos com confiança e justificativa. A pessoa aprova ou corrige, simula a carga e baixa o script e o relatório.

**Divisão de papéis:** a IA propõe, o código executa, a pessoa aprova, e a medição mostra o quanto a IA ajuda. A migração funciona sem IA, com o mapeamento feito à mão.

**Fora do escopo na v1:** conexão a bancos de terceiros, login e multiusuário, fine-tuning, Kubernetes, múltiplos agentes conversando entre si.

## Stack

| Camada | Escolha |
|---|---|
| Backend | Python, FastAPI, Pydantic |
| Orquestração | LangGraph, com pausa para revisão humana |
| Dados e busca | PostgreSQL com pgvector |
| Modelos | Interface própria, com provedor configurável: Gemini (chave da pessoa) e Ollama (local) na primeira release; Claude depois |
| Observabilidade | Langfuse |
| Avaliação | pytest e métricas próprias, executados no GitHub Actions (DeepEval descartado na ADR 0008) |
| Integração | Servidor MCP |
| Frontend | Next.js com TypeScript |
| Ambiente | Docker Compose |

## Abordagens consideradas

| Abordagem | Troca | Decisão |
|---|---|---|
| Um prompt único com os dois esquemas | Simples, mas caro e frágil em esquemas grandes | Usar só como comparação |
| Pipeline em grafo: regras, busca, LLM e revisão | Mais código, porém mensurável e controlável | **Escolhida** |
| Vários agentes autônomos | Vistoso, mas difícil de avaliar e mais caro | Descartada na v1 |

## Fluxo

`ler esquemas` → `perfilar colunas` (tipo, nulos, padrões, amostras mascaradas) → `buscar candidatos` (nomes, tipos, embeddings, memória de correções) → `LLM decide e justifica` → `validar` → `alta confiança: sugerir aprovação` ou `baixa: revisão humana` → `gerar especificação` → `gerar ETL` → `simular carga e conciliar`

## Estrutura

```
apps/api/        FastAPI
apps/web/        Next.js
packages/core/   domínio, perfilamento, mapeamento, geração de ETL
packages/agent/  grafo, prompts versionados, provedores
packages/mcp/    servidor MCP
datasets/        esquemas, amostras e gabaritos sintéticos
evals/           métricas, experimentos, relatórios
docs/adr/        decisões de arquitetura
```

## Modelo de uso da release

A pessoa instala o Structa na própria máquina, com Docker, e escolhe como usar a IA:

| Modo | Precisa de | Situação |
|---|---|---|
| Sem IA | Nada | Base do produto: mapeamento manual, com sugestões por nome e tipo |
| Gemini | Chave própria | Primeira release |
| Ollama | Modelo baixado na máquina da pessoa | Primeira release, marcado como "experimental, não medido" até haver medição |
| Claude | Chave própria, paga | Depois; o cliente escrito antes está no histórico do Git |

- A chave fica só na máquina da pessoa, no `.env`. Nunca vai para log, banco, relatório ou tela.
- O Structa mostra o acerto medido de cada modelo testado e avisa quando o escolhido não foi medido.
- O limiar de confiança é calibrado por modelo. Sem calibração, nada é sugerido para aprovação automática.
- No nível gratuito do Gemini, o Google pode usar o conteúdo enviado para melhorar produtos, com revisão humana. O Structa avisa isso antes do uso, e dados reais sensíveis não devem passar por ele.
- O Structa entrega o script SQL e o relatório, e a pessoa os executa no próprio banco. Ele não pede acesso a bancos de terceiros.

## Fases

Os números são fixos, porque ADRs e código os citam. A **ordem de execução** foi revista em 2026-12-21: 0, 1, 2, **5, 3, 4**, 6, 7, 8, 9, 10. A migração vem antes da IA porque o gabarito já fornece um mapeamento correto, e sem ela o projeto só sugeriria colunas.

| Fase | Entrega | Critério de aceite |
|---|---|---|
| 0. Fundação | Repositório, Docker Compose, lint, testes, CI | Um comando sobe o ambiente e o CI passa |
| 1. Dados e gabarito | Dois sistemas de loja fictícios, com nomes abreviados, unidades diferentes, colunas divididas ou unidas e colunas sem par | Pelo menos 150 colunas anotadas, separadas em desenvolvimento e teste, com revisão do autor |
| 2. Linha de base sem IA | Vínculo por nome e tipo, mais script de métricas | Relatório reproduzível com os números da base |
| 3. Mapeamento com LLM | Busca de candidatos, saída estruturada, provedores Gemini e Ollama, comparação com a base e com o prompt único | Tabela de acerto, custo e latência das três versões, mais linhas que chegam certas ao destino com o mapeamento de cada uma |
| 4. Agente e revisão humana | Grafo com pausa, retomada, memória de correções e correção a partir dos rejeitados da simulação | Interromper e retomar funciona; efeito da memória e da correção medido sem usar o conjunto de teste; nenhuma correção é aplicada sem aprovação |
| 5. Migração sem IA | Geração de SQL a partir da especificação, simulação, carga real no PostgreSQL e conciliação | Contagens e somas conferem; rejeitados aparecem com motivo |
| 6. Observabilidade e portões | Langfuse, evals no CI, limite de custo por execução | Uma piora proposital de prompt reprova o CI |
| 7. Segurança | Testes de injeção, limites de upload, mascaramento, ADR de ameaças | Casos de ataque automatizados passam |
| 8. Interface | Upload, revisão de vínculos, painel de métricas | Fluxo completo com teste ponta a ponta e navegação por teclado |
| 9. MCP | Ferramentas para perfilar, sugerir e explicar vínculos | Funciona a partir de um cliente MCP; nenhuma ferramenta altera dados |
| 10. Publicação | Demo online, README em inglês, diagrama, vídeo curto | Alguém de fora testa a demo com os dados de exemplo sem instalar nada |

Se o tempo apertar, a versão mínima publicável são as fases 0 a 3, 5, 6 e uma interface simples.

## Métricas

- Precisão e cobertura do primeiro vínculo sugerido
- Acerto entre os três primeiros
- Parcela aprovável sem correção e precisão dentro dela
- Reconhecimento correto de colunas sem par
- Custo e tempo por migração
- Linhas que chegam certas ao destino, com o mapeamento da IA e com o do gabarito

As metas são definidas **depois** da linha de base, sem números inventados. Os resultados valem para os dados sintéticos, e o README deve dizer isso.

## Demo pública

Rodar somente com os conjuntos de exemplo, com limite de requisições, teto de gasto e resultados em cache. Upload livre fica apenas na execução local.

## Decisões em aberto (perguntar ao autor)

- Teto mensal de gasto, se algum provedor pago for usado (provedores decididos em 2026-12-21)
- Onde hospedar a demo
- Licença (nome decidido: Structa)

## Revisão inicial (2026-12-17)

Riscos apontados antes da Fase 0. Cada um é decidido no plano da fase que afeta.

1. **Teste contaminado (Fase 1).** Separar colunas do mesmo par de esquemas deixa contexto e memória de correções vazarem para o teste. Proposta: um segundo par de esquemas, reservado para teste.
2. **Amostra pequena (Fase 1).** Com cerca de 50 colunas de teste e 80% de acerto, a margem é de cerca de ±11 pontos. Proposta: publicar intervalo de confiança.
3. **Proteções tarde demais.** A Fase 3 já gasta com API e envia amostras, mas o teto de custo chega na Fase 6 e o mascaramento na 7. Proposta: antecipar ambos para a Fase 3.
4. **Evals no CI contra custo (Fase 6).** Mudar o prompt invalida o cache, então detectar a piora exige chamadas reais. Resolvido em 2026-12-24 (ADR 0008): o autor mede e envia as respostas; o CI nunca chama o modelo.
5. **Versão mínima sem ETL.** Resolvido em 2026-12-21: a Fase 5 entra na versão mínima e é a próxima.
6. **Confiança não é probabilidade.** O limiar de aprovação precisa ser calibrado no conjunto de desenvolvimento.
7. **Langfuse local pesado.** Os mínimos oficiais somam 25,5 GiB de memória. Resolvido em 2026-12-24 (ADR 0008): Langfuse Cloud, opcional e só com números.
