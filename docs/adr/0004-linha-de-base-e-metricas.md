# ADR 0004: Linha de base sem IA e métricas de avaliação

- Status: aceita
- Data: 2026-12-18

## Contexto

O plano proíbe dar um vínculo como melhor sem medição contra o gabarito. Para medir o ganho de um LLM (Fase 3), é preciso antes saber quanto se acerta sem ele, e medir os dois do mesmo jeito. Três riscos:

1. **Base inflada:** uma base cheia de regras ajustadas ao desenvolvimento parece forte no desenvolvimento e esconde o quanto falha em sistema novo.
2. **Vazamento:** calibrar ou ler erros no conjunto de teste contamina a comparação futura.
3. **Amostra pequena:** com cerca de cem colunas por conjunto, diferenças de poucos pontos são ruído.

## Decisão

### Formato de previsão único

`structa_core.prediction` define o que todo mapeador devolve, da linha de base ao agente. A unidade é a coluna de origem, a mesma do gabarito. Para cada uma vão:

- os candidatos ordenados, cada um com pontuação de 0 a 1;
- a decisão: os destinos escolhidos, ou nenhum, que quer dizer "sem par";
- a confiança da decisão.

O conjunto de previsões guarda o sistema, a versão e os parâmetros, e o Pydantic valida tudo: a ordem dos candidatos, a ausência de repetição e a regra de que a escolha sai dos candidatos.

### Linha de base: nome e tipo, sem dicionário

`structa_core.baseline` é determinística e usa só a biblioteca padrão.

- **Tokens:** os nomes são quebrados em `_`, camelCase e dígitos e ficam em minúsculas. Tokens que repetem o nome da tabela saem do nome da coluna (`CUST_` em `CUST_MSTR`).
- **Semelhança entre tokens:** 1 se são iguais. Pelo menos 0,8 se o menor parece abreviação do maior, isto é, começa com a mesma letra e aparece em ordem dentro dele (`nbr` e `number`). Nos demais casos vale a semelhança de caracteres do `difflib`.
- **Semelhança entre nomes:** coeficiente de Dice suave. Cada token vale pelo melhor par do outro lado.
- **Pontuação:** soma ponderada da semelhança da coluna, da semelhança da tabela e da compatibilidade de tipos. A compatibilidade é 1 para o mesmo tipo, 0,7 para a mesma família (números ou datas), 0,4 quando um lado é texto e 0 nos demais casos.
- **Decisão:** o melhor candidato é escolhido se a pontuação alcança o limiar; abaixo dele, a resposta é "sem par". A confiança é a pontuação do melhor candidato.

Não há dicionário de abreviações nem de sinônimos. Um dicionário montado a partir do gabarito de desenvolvimento seria um pedaço do gabarito embutido na base. A base deve medir o que nome e tipo sozinhos alcançam.

A base também não prevê transformações. Ela só vincula colunas. A qualidade das transformações passa a ser medida na Fase 3.

### Calibração só no desenvolvimento

`structa-eval calibrate` faz uma busca em grade sobre os pesos (passo de 0,1) e o limiar de "sem par" (0,30 a 0,90, passo de 0,02).

- **Objetivo:** acerto da decisão no desenvolvimento. O empate se resolve pelo top-1 e, depois, pela ordem da grade.
- **Isolamento do teste:** o comando nem carrega o conjunto de teste, e `calibrate` recusa qualquer gabarito que não seja de desenvolvimento.
- **Registro:** o resultado vai para `evals/configs/baseline.json`.
- **Limites da grade:** a primeira grade parou num limite (peso da tabela 0,4). Ampliei a grade, ainda só no desenvolvimento, e o ótimo ficou no mesmo ponto, agora no interior.

Valores escolhidos:

| Parâmetro | Valor |
|---|---|
| Peso da coluna | 0,6 |
| Peso da tabela | 0,4 |
| Peso do tipo | 0,0 |
| Limiar de "sem par" | 0,58 |

O tipo recebeu peso zero. No desenvolvimento ele não ajuda, porque muitas colunas de origem guardam datas, códigos e números como texto.

Os erros do desenvolvimento não foram usados para criar regras novas. Isso também seria ajuste fino, e a função de uma base é ser simples.

### Métricas

O pacote `structa_evals.metrics` mede tudo por coluna de origem:

| Métrica | Definição |
|---|---|
| Acerto da decisão | Proporção de colunas com decisão certa: "sem par" quando não há par, ou só destinos do gabarito quando há |
| Top-1 e top-3 | Entre as colunas que têm par, o primeiro candidato (ou um dos três primeiros) é um destino do gabarito |
| Precisão e cobertura dos vínculos | Entre os vínculos propostos, quantos estão certos; entre as colunas com par, quantas recebem o vínculo certo |
| Precisão e cobertura do "sem par" | O mesmo par de medidas para a resposta "sem par" |
| Parcela aprovável sem correção | Proporção de colunas com vínculo e confiança no limiar de aprovação automática, com a precisão dentro dessa parcela |

Outras regras:

- **Coluna dividida (*split*):** escolher qualquer um dos seus destinos conta como acerto, pois o gabarito lista todos.
- **Política de aprovação automática:** o limiar é a menor confiança em que a precisão no desenvolvimento chega a 95%, com pelo menos cinco decisões. É uma política, não uma meta. Sem esse mínimo, nada é aprovado automaticamente.
- **Intervalo de Wilson:** toda proporção sai com o intervalo de 95%. Ele se comporta bem com amostras pequenas e com proporções perto de 0 ou de 1, onde o intervalo normal falha.
- **Recortes:** os números saem também por categoria, por dificuldade e por etiqueta.

### Relatório reproduzível

`structa-eval baseline` grava em `evals/reports/baseline/`:

- `dev.json` e `test.json`, com as métricas;
- as previsões de cada conjunto;
- `README.md`, com as tabelas.

Os números saem arredondados e o tempo de execução vai para a saída de erro, não para os arquivos. O job `baseline` do CI recalibra, roda tudo de novo e exige diff vazio.

Os erros listados vêm só do desenvolvimento. Ler os erros do teste convida a ajustar contra eles.

## Resultado

| Métrica | Desenvolvimento | Teste |
|---|---|---|
| Acerto da decisão | 67,3% [57,7–75,7] 68/101 | 22,3% [15,1–31,8] 21/94 |
| Top-1 | 74,7% [63,8–83,1] | 13,7% [7,6–23,4] |
| Top-3 | 88,0% [78,7–93,6] | 34,2% [24,4–45,7] |
| Parcela aprovável sem correção | 7,9%, com 8/8 certas | 0% |

Custo: zero chamadas de modelo. Tempo: menos de um segundo por par.

### Como ler

- **A queda no teste é o achado principal.** A base foi calibrada em abreviações em inglês, e o teste usa abreviações em português contra um destino em inglês. Nome sem tradução não leva de `NOME` a `name`. O top-1 cai de 75% para 14%. Os intervalos não se sobrepõem, então a diferença não é ruído. É essa lacuna que a Fase 3 precisa fechar.
- **No teste, a base diz "sem par" para quase tudo:** 72 de 94 colunas. Por isso a cobertura do "sem par" fica alta (81%) e a precisão, baixa (24%). Acertar "sem par" por omissão não é mérito. Por isso o relatório mostra as duas medidas.
- **100% na parcela aprovável do desenvolvimento são só 8 casos.** O limite inferior do intervalo é 67,6%. É pouca evidência de que a aprovação automática seja segura.
- **Erros típicos no desenvolvimento:**
  - `ORD_LN.LN_ID` e `ORD_LN.ORD_ID` vão para `orders.id`. "ln" (linha) não se parece com "items", e a tabela de um só token ganha.
  - `TAX_ID` vai para `customers.id`, porque o sinônimo CPF / documento não aparece no nome.
  - Colunas internas como `BATCH_ID` e `AUD_ID` grudam em algum `id`.

## Consequências

- A Fase 3 mede o LLM e o prompt único com o mesmo formato e o mesmo relatório. As metas numéricas, se houver, são definidas no plano da Fase 3, a partir destes números.
- Mudar a base exige subir `BASELINE_VERSION` e regenerar o relatório no mesmo commit.
- `structa_evals` é ferramenta de desenvolvimento e depende de `structa_datagen`. O núcleo e a API não importam `structa_evals`, e o `import-linter` verifica isso.
