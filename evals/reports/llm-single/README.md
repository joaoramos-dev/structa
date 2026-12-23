# Relatório do mapeador LLM (single)

Gerado por `structa-eval llm --system single`; não editar à mão. Método e leitura dos números: `docs/adr/0006-mapeamento-com-llm.md`.

- Sistema: `llm-single` versão 2
- Parâmetros, congelados no desenvolvimento antes do teste: provider = gemini, model = gemini-helium, thinking = medium, prompt_version = 2
- Limiar de aprovação automática: 0.5
- Formato: valor [intervalo de Wilson de 95%] acertos/total

## Resultado geral

| Métrica | dev | test |
|---|---|---|
| Acerto da decisão | 100,0% [96,3-100,0] 101/101 | 100,0% [96,1-100,0] 94/94 |
| Primeiro candidato certo (top-1) | 100,0% [95,1-100,0] 75/75 | 100,0% [95,0-100,0] 73/73 |
| Certo entre os 3 primeiros (top-3) | 100,0% [95,1-100,0] 75/75 | 100,0% [95,0-100,0] 73/73 |
| Precisão dos vínculos propostos | 100,0% [95,1-100,0] 75/75 | 100,0% [95,0-100,0] 73/73 |
| Cobertura das colunas com par | 100,0% [95,1-100,0] 75/75 | 100,0% [95,0-100,0] 73/73 |
| Precisão do "sem par" | 100,0% [87,1-100,0] 26/26 | 100,0% [84,5-100,0] 21/21 |
| Cobertura do "sem par" | 100,0% [87,1-100,0] 26/26 | 100,0% [84,5-100,0] 21/21 |
| Parcela aprovável sem correção | 74,3% [65,0-81,8] 75/101 | 77,7% [68,2-84,9] 73/94 |
| Precisão na parcela aprovável | 100,0% [95,1-100,0] 75/75 | 100,0% [95,0-100,0] 73/73 |
| Colunas de origem | 101 | 94 |

## Especificação de mapeamento

| Métrica | dev | test |
|---|---|---|
| Especificação certa (vínculo e transformação) | 96,1% [89,0-98,6] 73/76 | 96,2% [89,3-98,7] 75/78 |
| Transformação certa, dado o vínculo certo | 96,1% [89,0-98,6] 73/76 | 97,4% [91,0-99,3] 75/77 |
| Cobertura da busca de candidatos | — | — |
| Problemas de validação registrados | 0 | 0 |

## Variação entre execuções (dev)

As mesmas perguntas, feitas de novo ao modelo. O resto do relatório usa a execução 1.

| Execução | Acerto da decisão | Especificação certa |
|---|---|---|
| 1 | 100,0% [96,3-100,0] 101/101 | 96,1% [89,0-98,6] 73/76 |
| 2 | 100,0% [96,3-100,0] 101/101 | 100,0% [95,2-100,0] 76/76 |
| 3 | 100,0% [96,3-100,0] 101/101 | 96,1% [89,0-98,6] 73/76 |

## Acerto da decisão por categoria

| Grupo | dev | test |
|---|---|---|
| direct | 100,0% [92,0-100,0] 44/44 | 100,0% [90,8-100,0] 38/38 |
| merge | 100,0% [51,0-100,0] 4/4 | 100,0% [61,0-100,0] 6/6 |
| no_match | 100,0% [87,1-100,0] 26/26 | 100,0% [84,5-100,0] 21/21 |
| split | 100,0% [20,7-100,0] 1/1 | 100,0% [56,6-100,0] 5/5 |
| transform | 100,0% [87,1-100,0] 26/26 | 100,0% [86,2-100,0] 24/24 |

## Acerto da decisão por dificuldade

| Grupo | dev | test |
|---|---|---|
| easy | 100,0% [90,8-100,0] 38/38 | 100,0% [79,6-100,0] 15/15 |
| hard | 100,0% [78,5-100,0] 14/14 | 100,0% [87,9-100,0] 28/28 |
| medium | 100,0% [92,7-100,0] 49/49 | 100,0% [93,0-100,0] 51/51 |

## Acerto da decisão por etiqueta

| Grupo | dev | test |
|---|---|---|
| abbreviation | 100,0% [89,6-100,0] 33/33 | 100,0% [88,3-100,0] 29/29 |
| codes | 100,0% [77,2-100,0] 13/13 | 100,0% [77,2-100,0] 13/13 |
| date_format | 100,0% [61,0-100,0] 6/6 | 100,0% [67,6-100,0] 8/8 |
| decoy | 100,0% [70,1-100,0] 9/9 | 100,0% [74,1-100,0] 11/11 |
| internal | 100,0% [56,6-100,0] 5/5 | 100,0% [51,0-100,0] 4/4 |
| no_table | 100,0% [61,0-100,0] 6/6 | — |
| packed | 100,0% [34,2-100,0] 2/2 | 100,0% [61,0-100,0] 6/6 |
| pii | 100,0% [34,2-100,0] 2/2 | 100,0% [43,9-100,0] 3/3 |
| redundant | 100,0% [34,2-100,0] 2/2 | — |
| synonym | 100,0% [56,6-100,0] 5/5 | 100,0% [82,4-100,0] 18/18 |
| units | 100,0% [70,1-100,0] 9/9 | 100,0% [67,6-100,0] 8/8 |

## Custo e tempo

Custo e latência da primeira execução de cada chamada, gravados no cache de respostas; reexecutar a partir do cache não gasta nada. O custo usa o preço pago do provedor, mesmo quando o nível gratuito respondeu.

| Item | dev | test |
|---|---|---|
| Chamadas ao modelo | 1 | 1 |
| Custo (US$) | 0.1316 | 0.1130 |
| Tokens de entrada | 13211 | 12907 |
| Tokens de saída (inclui raciocínio) | 14898 | 12482 |
| Latência somada (s) | 60.0 | 89.5 |

O conjunto de teste roda uma vez, com os parâmetros congelados. Seus erros não são listados, para não orientar ajustes contra ele.
