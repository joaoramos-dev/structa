# Medição do agente

Gerado por `structa-eval agent`; não editar à mão. Método e leitura: `docs/adr/0007-agente-e-memoria.md`.

Os dados foram criados para este teste, com convenções que se repetem entre as duas lojas. Os números mostram se o mecanismo funciona, não quanto renderia em um sistema real. O revisor simulado conhece o gabarito e não erra.

## Memória: loja_d depois de ensinar com a loja_c

Vínculo certo tem a origem certa e produz os mesmos valores do gabarito.

| Modo | Execução | Vínculos certos | Erros `shared` | Erros `swapped` | Outros erros | Lembrados | US$ |
|---|---:|---|---:|---:|---:|---:|---:|
| Sem memória | 1 | 87,0% (47/54) | 7 | 0 | 0 | 0 | 0,0964 |
| Sem memória | 2 | 85,2% (46/54) | 8 | 0 | 0 | 0 | 0,0937 |
| Sem memória | 3 | 85,2% (46/54) | 8 | 0 | 0 | 0 | 0,1273 |
| Com memória | 1 | 100,0% (54/54) | 0 | 0 | 0 | 54 | 0,0809 |
| Com memória | 2 | 100,0% (54/54) | 0 | 0 | 0 | 54 | 0,1089 |
| Com memória | 3 | 100,0% (54/54) | 0 | 0 | 0 | 54 | 0,0865 |

Meta, fixada antes da primeira chamada: menos erros com memória e nenhum erro novo nos códigos trocados. **Atingida.**

Certos em todas as execuções sem memória e errados em alguma com memória: nenhum.

### Colunas erradas

| Coluna | Grupo | Sem memória | Com memória |
|---|---|---:|---:|
| `goods.category` | shared | 3/3 | 0/3 |
| `members.tier` | shared | 3/3 | 0/3 |
| `parcels.carrier` | shared | 3/3 | 0/3 |
| `parcels.shipped_on` | shared | 2/3 | 0/3 |
| `receipts.method` | shared | 3/3 | 0/3 |
| `receipts.status` | shared | 3/3 | 0/3 |
| `sales.channel` | shared | 3/3 | 0/3 |
| `sales.status` | shared | 3/3 | 0/3 |

Na loja_c, sem memória, o modelo acertou 83,3% (45/54) dos vínculos. A memória ficou com 54 vínculos aprovados, 9 deles corrigidos pelo revisor.

## Erros plantados na loja_c

Correção do modelo em no máximo 2 rodadas, 3 execuções.

| Erro | Coluna | Alerta | Corrigido |
|---|---|---|---:|
| código fora da tradução | `sales.status` | `untranslated_code` | 3/3 |
| códigos copiados sem traduzir | `goods.category` | `outside_target_codes` | 0/3 |
| tradução para palavra que o destino não usa | `receipts.method` | `outside_target_codes` | 3/3 |
| dia e mês trocados no formato | `members.born_on` | `invalid_value` | 3/3 |
| data copiada sem converter | `parcels.shipped_on` | `invalid_value` | 3/3 |
| vínculo apagado | `sale_lines.quantity` | `not_filled` | 3/3 |
| coluna de origem errada, com outro tipo de conteúdo | `sales.coupon` | nenhum | 0/3 |
| significado dos códigos trocado | `members.active` | nenhum | 0/3 |
| centavos tratados como reais | `receipts.amount` | nenhum | 0/3 |
| coluna parecida no lugar da certa (preço por custo) | `goods.cost` | nenhum | 0/3 |

Detectados: 6 de 10. Alertas falsos: 0. Vínculos certos estragados pela correção: nenhum.

Os erros sem alerta deixam todos os valores válidos. Só a revisão de uma pessoa os pega.
