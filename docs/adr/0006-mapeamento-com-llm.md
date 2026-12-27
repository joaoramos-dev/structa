# ADR 0006: Mapeamento com modelo de linguagem

- Estado: aceita
- Data: 2026-12-23
- Fase: 3

## Contexto

A linha de base (ADR 0004) compara nomes de colunas. Ela acerta 67,3% das decisões no desenvolvimento e 22,3% no teste, cujos nomes são menos parecidos com os do destino. Ela também só propõe vínculos: não sabe que centavos viram reais, nem que `Y` vira `true`.

A migração (ADR 0005) já funciona sem IA, a partir de uma especificação escrita por uma pessoa. A pergunta desta fase é se um modelo consegue propor essa especificação, com qualidade medida e sem ganhar poder sobre o banco.

## Decisão

### 1. O modelo preenche um formulário, nunca escreve SQL

A resposta segue um esquema JSON fechado: identificador do destino, identificadores das origens, transformações de uma lista fixa, confiança e justificativa curta. O caminho até o banco tem quatro barreiras, todas em código determinístico:

1. `interpret` descarta identificador inexistente, transformação inválida e combinação proibida.
2. `check_against_samples` executa a proposta nas linhas de origem. A que falha fica com confiança zero, para revisão.
3. `assemble` monta tabelas inteiras. O que não cabe em uma especificação válida fica de fora e é listado, nunca consertado em silêncio.
4. `validate_spec` e o gerador da Fase 5 produzem o SQL, com todo texto entre aspas e escapado.

O esquema imposto pelo provedor é conveniência. A garantia é a validação do nosso lado.

### 2. Dados do cliente são entrada não confiável

Nomes, descrições e amostras vão em um bloco JSON com `<`, `>` e `&` escapados, e a instrução manda tratá-los só como evidência. Isso reduz a injeção de prompt, mas não a elimina. O que limita o estrago é o formato: mesmo um modelo convencido por um texto malicioso só consegue escolher colunas oferecidas e transformações da lista. O pior caso é um mapeamento errado, que a medição e a revisão humana existem para pegar.

### 3. Amostras mascaradas

Texto livre vai como formato (`xxxx@xxxx.xxx`). Só códigos curtos e repetidos, como `Y` e `N`, vão como são, porque sem eles não há como traduzi-los. A regra desta fase deixava passar dados pessoais repetidos e foi corrigida na ADR 0009.

### 4. Provedor trocável, com a chave de quem usa

- **Gemini** (`gemini-helium`): padrão. Tem nível gratuito, o que permite testar o projeto sem pagar. Nesse nível, o Google pode usar o conteúdo enviado para melhorar produtos; por isso o comando mostra um aviso e exige `--accept-data-use` antes do primeiro envio.
- **Ollama**: modelo local, nada sai da máquina. É **experimental e não medido**: um teste manual no GitHub Actions confirma que a integração funciona, não que o modelo mapeia bem.

Os dois obedecem à mesma interface de uma função. O restante do código não sabe qual respondeu.

### 5. Uma chamada única, com todas as tabelas

Comparamos dois desenhos:

- **Chamada única**: todas as colunas de origem e todos os destinos em um só pedido.
- **Pipeline por tabela**: a linha de base busca candidatos, e cada tabela de origem vira uma chamada que só vê esses destinos.

A regra foi escrita antes de medir: se a versão simples empatasse, a complexidade não se pagaria. Ela não só empatou no desenvolvimento como venceu no teste, com menos chamadas, menor custo e menos tempo. A chamada única é o padrão. O pipeline continua disponível (`--system pipeline`) para esquemas grandes demais para um pedido, situação que ainda não medimos.

### 6. Gasto e reprodução

- Limites em código, por execução e para a fase (US$ 5), verificados antes de cada chamada pelo pior caso.
- Todo uso conta pelo preço pago, mesmo no nível gratuito, porque a API não informa qual nível respondeu.
- Respostas ficam em cache no repositório. O CI refaz os relatórios sem chave.

## Como medimos

- **Acerto da decisão**, com intervalo de Wilson de 95%, igual à linha de base.
- **Especificação certa**: vínculo certo e transformação que produz os mesmos valores do gabarito em todas as linhas de origem.
- **Linhas e células certas no destino**: cada mapeamento migra os dados no PostgreSQL, e o resultado é comparado com o esperado.

A última métrica é mais dura do que parece. Sem uma coluna obrigatória, a tabela não carrega, e as que dependem dela também não. No desenvolvimento, a linha de base acerta 67,3% das decisões e entrega **zero** linhas certas: ninguém preenche `customers.is_active`, clientes ficam de fora e, com eles, pedidos, itens, entregas e pagamentos. A métrica supõe que ninguém revisou o mapeamento; com revisão humana, o resultado seria melhor.

### Cuidados com a medição

- **Teste congelado.** Prompt, modelo, limiar e busca são fixados no desenvolvimento e gravados em commit. O comando recusa o teste se algo mudou. O teste roda uma vez.
- **Vazamento evitado.** Nos nossos dados, o destino contém as mesmas linhas da origem, já migradas. Taxa de nulos, contagem de distintos e a lista exata de formatos de texto livre apontariam a origem certa por construção, o que não acontece em uma migração real. As contagens saíram antes da primeira medição. Os formatos exatos foram percebidos depois da primeira rodada no desenvolvimento, quando 101 de 101 acertos pareceu bom demais; desde a versão 2 do prompt, o destino mostra só formatos gerais (`Xx Xx`).
- **Vazamento que resta.** Formatos fixos e códigos do destino vão no prompt e também vêm das linhas migradas. Um destino real em uso mostraria formatos parecidos; um destino vazio, não. Para esse caso, os números são otimistas.
- **Constantes.** Valores como `BR` são decisão de negócio. São dados a todos os mapeadores e não contam como célula.
- **Amostra pequena.** São dois pares sintéticos, um por divisão. Os números dizem se o método funciona aqui, não como ele se comporta em qualquer empresa.

## Meta

No teste, o pipeline supera a linha de base (22,3%, intervalo de 15,1 a 31,8) sem sobreposição de intervalos. Se não superar, o relatório diz isso e a meta não muda.

## Resultados

Medidos em 22 e 23/12/2026 com `gemini-helium`, raciocínio médio, prompt versão 2. Tabelas completas em `evals/reports/`.

| Teste (rodado uma vez) | Acerto da decisão | Linhas certas | Células certas | Custo | Latência somada |
|---|---|---|---|---|---|
| Linha de base | 22,3% [15,1-31,8] | 0 de 692 | 0,3% | 0 | 0 s |
| Pipeline por tabela | 84,0% [75,3-90,1] | 233 de 692 | 79,9% | US$ 0,20 | 355 s |
| Chamada única | 100,0% [96,1-100,0] | 588 de 692 | 97,4% | US$ 0,11 | 90 s |

**A meta foi atingida.** Os intervalos do pipeline e da linha de base não se sobrepõem. A chamada única foi além, mas a meta foi escrita para o pipeline, e é ele que a cumpre.

**Por que o pipeline perdeu.** A busca de candidatos usa a linha de base, que é fraca justamente quando os nomes diferem. No teste, ela ofereceu só 75,6% dos destinos certos (59 de 78). O modelo não pode escolher o que não viu. No desenvolvimento a cobertura era 100%, e o problema não apareceu: os parâmetros da busca foram escolhidos lá. Não ajustamos a busca depois de ver o teste.

**Acertar a decisão não basta.** A chamada única acertou as 94 decisões do teste e ainda assim entregou 104 linhas erradas, por dois motivos:

- 25 produtos ficaram sem categoria. `CD_CATEG_SUB` alimenta duas colunas do destino e o modelo indicou só uma. A métrica de decisão aceita a coluna de origem quando um dos vínculos certos aparece; a de especificação exige todos (75 de 78).
- 79 entregas ficaram com transportadora e serviço no código antigo (`Correios` em vez de `correios`): o modelo separou os campos, mas não traduziu os valores.

O banco não rejeitou nenhuma dessas linhas. Por isso a revisão humana continua necessária, e simular a migração não substitui conferir os valores.

**O limiar de aprovação não foi posto à prova.** Todas as decisões do desenvolvimento estavam certas, então qualquer limiar servia, e ficou o menor (0,5). Ele também julga só o vínculo, não a transformação. Não deve ser usado para aprovar nada sem revisão.

**Mudanças de prompt.** Foram duas versões, de três permitidas. A versão 1 falhou em transformações por falta de informação nossa: só cinco códigos eram mostrados, e a máscara escondia se a data começava por dia ou mês. A versão 2 lista todos os códigos e mostra o maior valor de cada parte da data.

**Variação.** Com as mesmas perguntas no desenvolvimento, as decisões não mudaram: 101 de 101 em todas as execuções. As transformações oscilaram entre 73 e 76 de 76. A chamada única rodou três vezes. O pipeline rodou duas, e não as três planejadas, porque a cota diária gratuita acabou. O teste rodou uma vez só, então a diferença entre os dois sistemas no teste não inclui essa oscilação.

**Nível gratuito.** O Google aceita 20 chamadas por dia para este modelo. São 20 migrações deste tamanho com a chamada única, ou cerca de 3 com o pipeline.

## Alternativas consideradas

- **Modelo escrevendo SQL.** Mais flexível, mas impossível de validar antes de executar e aberto a injeção. Descartado.
- **Só modelo local.** Privacidade melhor, mas exige baixar gigabytes e uma máquina capaz. Ficou como opção.
- **Claude.** O cliente foi escrito e retirado antes de ser usado, porque exigiria pagar para testar. Está no histórico e pode voltar como terceiro provedor.
- **Consertar automaticamente respostas inválidas.** Esconderia erros do modelo dentro dos números. Descartado.

## Consequências

- A chamada única depende de o esquema inteiro caber em um pedido. Medimos cerca de 100 colunas de origem; bancos com milhares exigirão dividir, e a busca de candidatos terá de melhorar antes.
- Trocar de modelo exige medir de novo; a configuração congelada não vale para outro.
- A confiança declarada pelo modelo não é probabilidade calibrada. O limiar de aprovação é escolhido no desenvolvimento e pode não se manter em outros dados.
- Colunas que dependem de duas tabelas de origem continuam fora do alcance, por limite da especificação (ADR 0005).
