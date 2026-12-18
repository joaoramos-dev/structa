# Relatório da linha de base

Gerado por `structa-eval baseline`; não editar à mão. Método e leitura dos números: `docs/adr/0004-linha-de-base-e-metricas.md`.

- Sistema: `baseline` versão 1
- Parâmetros, calibrados só no desenvolvimento: column_weight = 0.6, table_weight = 0.4, type_weight = 0.0, threshold = 0.58, top_k = 5
- Limiar de aprovação automática: 0.82
- Formato: valor [intervalo de Wilson de 95%] acertos/total

## Resultado geral

| Métrica | dev | test |
|---|---|---|
| Acerto da decisão | 67,3% [57,7-75,7] 68/101 | 22,3% [15,1-31,8] 21/94 |
| Primeiro candidato certo (top-1) | 74,7% [63,8-83,1] 56/75 | 13,7% [7,6-23,4] 10/73 |
| Certo entre os 3 primeiros (top-3) | 88,0% [78,7-93,6] 66/75 | 34,2% [24,4-45,7] 25/73 |
| Precisão dos vínculos propostos | 68,4% [57,3-77,8] 52/76 | 18,2% [7,3-38,5] 4/22 |
| Cobertura das colunas com par | 69,3% [58,2-78,6] 52/75 | 5,5% [2,2-13,3] 4/73 |
| Precisão do "sem par" | 64,0% [44,5-79,8] 16/25 | 23,6% [15,3-34,6] 17/72 |
| Cobertura do "sem par" | 61,5% [42,5-77,6] 16/26 | 81,0% [60,0-92,3] 17/21 |
| Parcela aprovável sem correção | 7,9% [4,1-14,9] 8/101 | 0,0% [0,0-3,9] 0/94 |
| Precisão na parcela aprovável | 100,0% [67,6-100,0] 8/8 | n/d 0/0 |
| Colunas de origem | 101 | 94 |

## Acerto da decisão por categoria

| Grupo | dev | test |
|---|---|---|
| direct | 72,7% [58,2-83,7] 32/44 | 2,6% [0,5-13,5] 1/38 |
| merge | 50,0% [15,0-85,0] 2/4 | 16,7% [3,0-56,4] 1/6 |
| no_match | 61,5% [42,5-77,6] 16/26 | 81,0% [60,0-92,3] 17/21 |
| split | 100,0% [20,7-100,0] 1/1 | 0,0% [0,0-43,4] 0/5 |
| transform | 65,4% [46,2-80,6] 17/26 | 8,3% [2,3-25,8] 2/24 |

## Acerto da decisão por dificuldade

| Grupo | dev | test |
|---|---|---|
| easy | 81,6% [66,6-90,8] 31/38 | 73,3% [48,0-89,1] 11/15 |
| hard | 35,7% [16,3-61,2] 5/14 | 21,4% [10,2-39,5] 6/28 |
| medium | 65,3% [51,3-77,1] 32/49 | 7,8% [3,1-18,5] 4/51 |

## Acerto da decisão por etiqueta

| Grupo | dev | test |
|---|---|---|
| abbreviation | 66,7% [49,6-80,2] 22/33 | 0,0% [0,0-11,7] 0/29 |
| codes | 84,6% [57,8-95,7] 11/13 | 7,7% [1,4-33,3] 1/13 |
| date_format | 50,0% [18,8-81,2] 3/6 | 12,5% [2,2-47,1] 1/8 |
| decoy | 55,6% [26,7-81,1] 5/9 | 54,5% [28,0-78,7] 6/11 |
| internal | 60,0% [23,1-88,2] 3/5 | 100,0% [51,0-100,0] 4/4 |
| no_table | 83,3% [43,6-97,0] 5/6 | — |
| packed | 100,0% [34,2-100,0] 2/2 | 16,7% [3,0-56,4] 1/6 |
| pii | 50,0% [9,5-90,5] 1/2 | 66,7% [20,8-93,9] 2/3 |
| redundant | 50,0% [9,5-90,5] 1/2 | — |
| synonym | 20,0% [3,6-62,4] 1/5 | 0,0% [0,0-17,6] 0/18 |
| units | 33,3% [12,1-64,6] 3/9 | 12,5% [2,2-47,1] 1/8 |

## Custo e tempo

A linha de base não chama modelo: zero chamadas, custo zero. O tempo de execução vai para a saída de erro do comando, não para este arquivo, porque varia entre máquinas.

## Erros mais confiantes (dev)

| Origem | Proposto | Gabarito | Confiança | Categoria | Etiquetas |
|---|---|---|---|---|---|
| `ORD_LN.LN_ID` | `orders.id` | `order_items.id` | 0.813333 | direct | abbreviation |
| `ORD_LN.ORD_ID` | `orders.id` | `order_items.order_id` | 0.813333 | direct |  |
| `PROD_MSTR.PROD_DESC` | `products.description` | `products.name` | 0.715556 | direct | decoy, synonym |
| `AUD_LOG.AUD_ID` | `orders.id` | (sem par) | 0.688889 | no_match | no_table |
| `CUST_MSTR.BATCH_ID` | `customers.id` | (sem par) | 0.674872 | no_match | internal |
| `CUST_MSTR.TAX_ID` | `customers.id` | `customers.document_number` | 0.674872 | direct | synonym |
| `PROD_MSTR.UNIT_PRC_CENTS` | `order_items.unit_price` | `products.price` | 0.663111 | transform | units |
| `PYMT.AUTH_CD` | `payments.paid_at` | (sem par) | 0.66 | no_match | decoy |
| `ORD_HDR.ORD_SRC_IP` | `orders.ship_zip` | (sem par) | 0.65545 | no_match | pii |
| `ORD_HDR.ORD_DT` | `orders.discount_amount` | `orders.placed_at` | 0.642593 | merge | date_format |

O conjunto de teste roda uma vez, com os parâmetros congelados. Seus erros não são listados, para não orientar ajustes contra ele.
