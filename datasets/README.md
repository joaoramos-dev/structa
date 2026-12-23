# Datasets do Structa

Todos os dados aqui são **sintéticos**, gerados por código neste repositório. Nenhum esquema, nome de coluna ou valor vem de empregador, cliente ou sistema real. Os resultados medidos com estes dados valem para estes dados.

## Conteúdo

| Conjunto | Par | Colunas de origem | Colunas de destino | Uso |
|---|---|---|---|---|
| `dev/` | `loja_a__plataforma_x` | 101 | 78 | Desenvolvimento: ajustar prompts, limiares e memória |
| `test/` | `loja_b__plataforma_y` | 94 | 81 | Teste: medir. **Nunca** ajustar contra ele |
| `agent/` | `loja_c__plataforma_z` | 63 | 55 | Fase 4: ensinar correções ao agente |
| `agent/` | `loja_d__plataforma_z` | 63 | 55 | Fase 4: medir se a memória dessas correções ajuda ou atrapalha |

Cada par tem:

- `source.schema.json` e `target.schema.json`: esquemas (tabelas, colunas, tipos lógicos, chaves).
- `source/*.csv` e `target/*.csv`: amostras. Célula vazia é NULL.
- `gold.yaml`: gabarito escrito à mão.
- `REVIEW_SHEET.md`: ficha de revisão gerada a partir do gabarito.

`test.lock` guarda o checksum de cada arquivo do conjunto de teste.

## Como os dados são gerados

`structa-datagen generate` cria um mundo canônico de uma loja fictícia (clientes, produtos, pedidos, itens, entregas, pagamentos) a partir de uma semente fixa, e cada sistema grava esse mundo do seu jeito. Datas são fixas (2020 a 2024), nada depende do dia em que se roda. O Faker (`pt_BR`) gera nomes e endereços; a versão está fixada no `uv.lock`. E-mails usam só `example.com`. CPFs são fictícios.

Tabelas que representam a mesma coleção de entidades têm as mesmas linhas na mesma ordem. Por isso o gabarito é verificável: `structa-datagen verify` aplica cada transformação anotada aos valores da origem e confere, linha a linha, que o resultado é o valor do destino. Detalhes e motivos em [ADR 0003](../docs/adr/0003-dados-sinteticos-e-gabarito.md).

## O que os dados testam

| Desafio | Desenvolvimento (`loja_a`) | Teste (`loja_b`) |
|---|---|---|
| Nomes abreviados | Inglês: `CUST_FST_NM`, `ORD_TOT_AMT` | Português: `NM_CLI`, `VL_TOT_ITEM` |
| Unidades | Centavos, libras, polegadas, onças | Centavos, gramas, milímetros |
| Códigos | `Y`/`N`, `P`/`A`/`S`/`D`/`C` | `S`/`N`, `AB`/`PG`/`EN`/`ET`/`CA` |
| Datas em texto | `DD/MM/YYYY`, `MM/DD/YYYY`, `YYYYMMDDHHMMSS` | `DD/MM/YYYY HH:MM:SS`, data e hora separadas |
| União (N:1) | Nome + sobrenome; data + hora do pedido | DDD + telefone; logradouro + número; data + hora do pagamento |
| Divisão (1:N) | Endereço de entrega com `\|` | "Sobrenome, Nome"; categoria `10.3`; dimensões `AxLxP`; endereço com `;`; transportadora e serviço |
| Sem par | Colunas internas, redundantes, tabela de auditoria inteira | Colunas internas, documentos e dados pessoais não migrados |
| Iscas | `BILL_ADDR_TXT`, `EST_DLVR_DT`, `CUST_NM_UPPR` | `NR_NF`, `DT_PREV_ENTREGA`, `NM_MAE`, `DS_OBS` |

O conjunto de teste é mais difícil que o de desenvolvimento (28 contra 14 colunas difíceis) e usa outra língua nos nomes. Isso mede generalização, mas significa que os números de desenvolvimento não preveem os de teste. Os relatórios mostram os dois separadamente.

## Os pares do agente

`loja_c` e `loja_d` são duas instalações de um mesmo sistema fictício, com nomes de tabelas e colunas diferentes e o mesmo destino. Os nomes e códigos são opacos de propósito: nada em `PES_DT1` diz que é a data de nascimento, nem em `VDA_SIT` que `50` é "enviado". Só quem conhece o sistema sabe.

- **`shared`**: 21 vínculos seguem a mesma convenção nas duas lojas. A correção feita na primeira deveria ajudar na segunda.
- **`swapped`**: 5 listas de códigos têm os mesmos códigos com outro significado na `loja_d`. Lá o esquema documenta o significado (`1 = inativo, 2 = ativo`). Repetir a correção antiga é um erro que a medição conta à parte.

Estes pares foram desenhados para que a memória tenha o que ensinar. Eles mostram se o mecanismo funciona, não quanto ele renderia em um sistema real.

## Mínimos do conjunto de teste

Verificados no CI: pelo menos 12 colunas sem par, 5 divisões, 5 uniões, 8 com unidade diferente e 10 iscas.

## Comandos

```sh
uv run structa-datagen generate   # regenera esquemas e CSVs (determinístico)
uv run structa-datagen verify     # valida gabaritos, consistência, mínimos e test.lock
uv run structa-datagen review     # regenera as fichas de revisão
uv run structa-datagen lock       # atualiza test.lock (só em commit explícito de descongelamento)
```

## Limitações

- Vínculos só combinam colunas de uma mesma tabela de origem; junções entre tabelas ficam fora da v1.
- Os nomes foram criados por um LLM e revisados pelo autor. Isso pode deixar os dados mais fáceis para LLMs do que sistemas reais. A linha de base da Fase 2 serve de alarme.
- Volume pequeno (dezenas a centenas de linhas por tabela), suficiente para perfilamento e conciliação, não para teste de desempenho.
