# Relatório do mapeador LLM (pipeline)

Gerado por `structa-eval llm --system pipeline`; não editar à mão. Método e leitura dos números: `docs/adr/0006-mapeamento-com-llm.md`.

- Sistema: `llm-pipeline` versão 2
- Parâmetros, congelados no desenvolvimento antes do teste: provider = gemini, model = gemini-helium, thinking = medium, prompt_version = 2, candidate_tables = 2, candidate_columns = 3
- Limiar de aprovação automática: 0.5
- Formato: valor [intervalo de Wilson de 95%] acertos/total

## Resultado geral

| Métrica | dev | test |
|---|---|---|
| Acerto da decisão | 100,0% [96,3-100,0] 101/101 | 84,0% [75,3-90,1] 79/94 |
| Primeiro candidato certo (top-1) | 100,0% [95,1-100,0] 75/75 | 79,5% [68,8-87,1] 58/73 |
| Certo entre os 3 primeiros (top-3) | 100,0% [95,1-100,0] 75/75 | 79,5% [68,8-87,1] 58/73 |
| Precisão dos vínculos propostos | 100,0% [95,1-100,0] 75/75 | 100,0% [93,8-100,0] 58/58 |
| Cobertura das colunas com par | 100,0% [95,1-100,0] 75/75 | 79,5% [68,8-87,1] 58/73 |
| Precisão do "sem par" | 100,0% [87,1-100,0] 26/26 | 58,3% [42,2-72,9] 21/36 |
| Cobertura do "sem par" | 100,0% [87,1-100,0] 26/26 | 100,0% [84,5-100,0] 21/21 |
| Parcela aprovável sem correção | 74,3% [65,0-81,8] 75/101 | 61,7% [51,6-70,9] 58/94 |
| Precisão na parcela aprovável | 100,0% [95,1-100,0] 75/75 | 100,0% [93,8-100,0] 58/58 |
| Colunas de origem | 101 | 94 |

## Especificação de mapeamento

| Métrica | dev | test |
|---|---|---|
| Especificação certa (vínculo e transformação) | 100,0% [95,2-100,0] 76/76 | 73,1% [62,3-81,7] 57/78 |
| Transformação certa, dado o vínculo certo | 100,0% [95,2-100,0] 76/76 | 96,6% [88,5-99,1] 57/59 |
| Cobertura da busca de candidatos | 100,0% [95,2-100,0] 76/76 | 75,6% [65,1-83,8] 59/78 |
| Problemas de validação registrados | 0 | 0 |

## Variação entre execuções (dev)

As mesmas perguntas, feitas de novo ao modelo. O resto do relatório usa a execução 1.

| Execução | Acerto da decisão | Especificação certa |
|---|---|---|
| 1 | 100,0% [96,3-100,0] 101/101 | 100,0% [95,2-100,0] 76/76 |
| 2 | 100,0% [96,3-100,0] 101/101 | 96,1% [89,0-98,6] 73/76 |

## Acerto da decisão por categoria

| Grupo | dev | test |
|---|---|---|
| direct | 100,0% [92,0-100,0] 44/44 | 76,3% [60,8-87,0] 29/38 |
| merge | 100,0% [51,0-100,0] 4/4 | 100,0% [61,0-100,0] 6/6 |
| no_match | 100,0% [87,1-100,0] 26/26 | 100,0% [84,5-100,0] 21/21 |
| split | 100,0% [20,7-100,0] 1/1 | 80,0% [37,6-96,4] 4/5 |
| transform | 100,0% [87,1-100,0] 26/26 | 79,2% [59,5-90,8] 19/24 |

## Acerto da decisão por dificuldade

| Grupo | dev | test |
|---|---|---|
| easy | 100,0% [90,8-100,0] 38/38 | 86,7% [62,1-96,3] 13/15 |
| hard | 100,0% [78,5-100,0] 14/14 | 85,7% [68,5-94,3] 24/28 |
| medium | 100,0% [92,7-100,0] 49/49 | 82,4% [69,7-90,4] 42/51 |

## Acerto da decisão por etiqueta

| Grupo | dev | test |
|---|---|---|
| abbreviation | 100,0% [89,6-100,0] 33/33 | 79,3% [61,6-90,2] 23/29 |
| codes | 100,0% [77,2-100,0] 13/13 | 92,3% [66,7-98,6] 12/13 |
| date_format | 100,0% [61,0-100,0] 6/6 | 75,0% [40,9-92,9] 6/8 |
| decoy | 100,0% [70,1-100,0] 9/9 | 81,8% [52,3-94,9] 9/11 |
| internal | 100,0% [56,6-100,0] 5/5 | 100,0% [51,0-100,0] 4/4 |
| no_table | 100,0% [61,0-100,0] 6/6 | — |
| packed | 100,0% [34,2-100,0] 2/2 | 83,3% [43,6-97,0] 5/6 |
| pii | 100,0% [34,2-100,0] 2/2 | 100,0% [43,9-100,0] 3/3 |
| redundant | 100,0% [34,2-100,0] 2/2 | — |
| synonym | 100,0% [56,6-100,0] 5/5 | 83,3% [60,8-94,2] 15/18 |
| units | 100,0% [70,1-100,0] 9/9 | 62,5% [30,6-86,3] 5/8 |

## Custo e tempo

Custo e latência da primeira execução de cada chamada, gravados no cache de respostas; reexecutar a partir do cache não gasta nada. O custo usa o preço pago do provedor, mesmo quando o nível gratuito respondeu.

| Item | dev | test |
|---|---|---|
| Chamadas ao modelo | 7 | 6 |
| Custo (US$) | 0.1910 | 0.1971 |
| Tokens de entrada | 29410 | 28971 |
| Tokens de saída (inclui raciocínio) | 19588 | 20486 |
| Latência somada (s) | 206.7 | 355.3 |

O conjunto de teste roda uma vez, com os parâmetros congelados. Seus erros não são listados, para não orientar ajustes contra ele.
