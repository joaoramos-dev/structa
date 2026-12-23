# Comparação dos mapeadores e entrega no destino

Gerado por `structa-eval delivery`; não editar à mão. Método e leitura dos números: `docs/adr/0006-mapeamento-com-llm.md`.

Cada mapeamento migra os dados de verdade no PostgreSQL, e o resultado é comparado com o destino esperado. Linha certa tem todas as células certas. As constantes definidas por uma pessoa são dadas a todos e não contam como célula. Linhas e células não têm intervalo de confiança porque as de uma mesma tabela dependem do mesmo mapeamento.

## dev

| Mapeador | Acerto da decisão | Tabelas carregadas | Linhas certas | Células certas | Linhas rejeitadas | Custo (US$) | Latência somada (s) |
|---|---|---|---|---|---|---|---|
| Linha de base | 67,3% [57,7-75,7] 68/101 | 1/6 | 0,0% (0/838) | 0,0% (0/8744) | 30 | 0,0000 | 0,0 |
| Modelo, chamada única | 100,0% [96,3-100,0] 101/101 | 6/6 | 96,9% (812/838) | 99,5% (8696/8744) | 0 | 0,1316 | 60,0 |
| Modelo, por tabela | 100,0% [96,3-100,0] 101/101 | 6/6 | 100,0% (838/838) | 100,0% (8744/8744) | 0 | 0,1910 | 206,7 |
| Gabarito (limite superior) | — | 6/6 | 100,0% (838/838) | 100,0% (8744/8744) | 0 | — | — |

## test

| Mapeador | Acerto da decisão | Tabelas carregadas | Linhas certas | Células certas | Linhas rejeitadas | Custo (US$) | Latência somada (s) |
|---|---|---|---|---|---|---|---|
| Linha de base | 22,3% [15,1-31,8] 21/94 | 1/6 | 0,0% (0/692) | 0,3% (25/7169) | 0 | 0,0000 | 0,0 |
| Modelo, chamada única | 100,0% [96,1-100,0] 94/94 | 6/6 | 85,0% (588/692) | 97,4% (6986/7169) | 0 | 0,1130 | 89,5 |
| Modelo, por tabela | 84,0% [75,3-90,1] 79/94 | 4/6 | 33,7% (233/692) | 79,9% (5725/7169) | 0 | 0,1971 | 355,3 |
| Gabarito (limite superior) | — | 6/6 | 100,0% (692/692) | 100,0% (7169/7169) | 0 | — | — |
