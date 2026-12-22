# Relatório do mapeador LLM (pipeline)

Gerado por `structa-eval llm --system pipeline`; não editar à mão. Método e leitura dos números: `docs/adr/0006-mapeamento-com-llm.md`.

- Sistema: `llm-pipeline` versão 2
- Parâmetros, congelados no desenvolvimento antes do teste: provider = gemini, model = gemini-helium, thinking = medium, prompt_version = 2, candidate_tables = 2, candidate_columns = 3
- Limiar de aprovação automática: 0.5
- Formato: valor [intervalo de Wilson de 95%] acertos/total

## Resultado geral

| Métrica | dev |
|---|---|
| Acerto da decisão | 100,0% [96,3-100,0] 101/101 |
| Primeiro candidato certo (top-1) | 100,0% [95,1-100,0] 75/75 |
| Certo entre os 3 primeiros (top-3) | 100,0% [95,1-100,0] 75/75 |
| Precisão dos vínculos propostos | 100,0% [95,1-100,0] 75/75 |
| Cobertura das colunas com par | 100,0% [95,1-100,0] 75/75 |
| Precisão do "sem par" | 100,0% [87,1-100,0] 26/26 |
| Cobertura do "sem par" | 100,0% [87,1-100,0] 26/26 |
| Parcela aprovável sem correção | 74,3% [65,0-81,8] 75/101 |
| Precisão na parcela aprovável | 100,0% [95,1-100,0] 75/75 |
| Colunas de origem | 101 |

## Especificação de mapeamento

| Métrica | dev |
|---|---|
| Especificação certa (vínculo e transformação) | 100,0% [95,2-100,0] 76/76 |
| Transformação certa, dado o vínculo certo | 100,0% [95,2-100,0] 76/76 |
| Cobertura da busca de candidatos | 100,0% [95,2-100,0] 76/76 |
| Problemas de validação registrados | 0 |

## Acerto da decisão por categoria

| Grupo | dev |
|---|---|
| direct | 100,0% [92,0-100,0] 44/44 |
| merge | 100,0% [51,0-100,0] 4/4 |
| no_match | 100,0% [87,1-100,0] 26/26 |
| split | 100,0% [20,7-100,0] 1/1 |
| transform | 100,0% [87,1-100,0] 26/26 |

## Acerto da decisão por dificuldade

| Grupo | dev |
|---|---|
| easy | 100,0% [90,8-100,0] 38/38 |
| hard | 100,0% [78,5-100,0] 14/14 |
| medium | 100,0% [92,7-100,0] 49/49 |

## Acerto da decisão por etiqueta

| Grupo | dev |
|---|---|
| abbreviation | 100,0% [89,6-100,0] 33/33 |
| codes | 100,0% [77,2-100,0] 13/13 |
| date_format | 100,0% [61,0-100,0] 6/6 |
| decoy | 100,0% [70,1-100,0] 9/9 |
| internal | 100,0% [56,6-100,0] 5/5 |
| no_table | 100,0% [61,0-100,0] 6/6 |
| packed | 100,0% [34,2-100,0] 2/2 |
| pii | 100,0% [34,2-100,0] 2/2 |
| redundant | 100,0% [34,2-100,0] 2/2 |
| synonym | 100,0% [56,6-100,0] 5/5 |
| units | 100,0% [70,1-100,0] 9/9 |

## Custo e tempo

Custo e latência da primeira execução de cada chamada, gravados no cache de respostas; reexecutar a partir do cache não gasta nada. O custo usa o preço pago do provedor, mesmo quando o nível gratuito respondeu.

| Item | dev |
|---|---|
| Chamadas ao modelo | 7 |
| Custo (US$) | 0.1910 |
| Tokens de entrada | 29410 |
| Tokens de saída (inclui raciocínio) | 19588 |
| Latência somada (s) | 206.7 |

O conjunto de teste roda uma vez, com os parâmetros congelados. Seus erros não são listados, para não orientar ajustes contra ele.
