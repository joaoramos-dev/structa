# ADR 0006: Mapeamento com modelo de linguagem

- Estado: aceita no método; resultados ainda não medidos
- Data: 2026-12-21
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

Texto livre vai como formato (`xxxx@xxxx.xxx`). Só códigos curtos e repetidos, como `Y` e `N`, vão como são, porque sem eles não há como traduzi-los.

### 4. Provedor trocável, com a chave de quem usa

- **Gemini** (`gemini-helium`): padrão. Tem nível gratuito, o que permite testar o projeto sem pagar. Nesse nível, o Google pode usar o conteúdo enviado para melhorar produtos; por isso o comando mostra um aviso e exige `--accept-data-use` antes do primeiro envio.
- **Ollama**: modelo local, nada sai da máquina. É **experimental e não medido**: um teste manual no GitHub Actions confirma que a integração funciona, não que o modelo mapeia bem.

Os dois obedecem à mesma interface de uma função. O restante do código não sabe qual respondeu.

### 5. Uma chamada por tabela de origem

O pipeline busca candidatos com a linha de base, oferece só esses destinos ao modelo e faz uma chamada por tabela. A alternativa, uma chamada única com tudo, é medida junto. Se a versão simples empatar, a complexidade não se paga.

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
- **Vazamento evitado.** Nos nossos dados, o destino contém as mesmas linhas da origem, já migradas. Taxa de nulos e contagem de distintos do destino apontariam a origem certa por construção, o que não acontece em uma migração real. Elas não vão no prompt.
- **Vazamento que resta.** Formatos e códigos do destino vão no prompt e também vêm das linhas migradas. Um destino real em uso mostraria formatos parecidos; um destino vazio, não. Para esse caso, os números são otimistas.
- **Constantes.** Valores como `BR` são decisão de negócio. São dados a todos os mapeadores e não contam como célula.
- **Amostra pequena.** São dois pares sintéticos, um por divisão. Os números dizem se o método funciona aqui, não como ele se comporta em qualquer empresa.

## Meta

No teste, o pipeline supera a linha de base (22,3%, intervalo de 15,1 a 31,8) sem sobreposição de intervalos. Se não superar, o relatório diz isso e a meta não muda.

## Resultados

Ainda não medidos. As execuções reais dependem da chave do autor.

## Alternativas consideradas

- **Modelo escrevendo SQL.** Mais flexível, mas impossível de validar antes de executar e aberto a injeção. Descartado.
- **Só modelo local.** Privacidade melhor, mas exige baixar gigabytes e uma máquina capaz. Ficou como opção.
- **Claude.** O cliente foi escrito e retirado antes de ser usado, porque exigiria pagar para testar. Está no histórico e pode voltar como terceiro provedor.
- **Consertar automaticamente respostas inválidas.** Esconderia erros do modelo dentro dos números. Descartado.

## Consequências

- Trocar de modelo exige medir de novo; a configuração congelada não vale para outro.
- A confiança declarada pelo modelo não é probabilidade calibrada. O limiar de aprovação é escolhido no desenvolvimento e pode não se manter em outros dados.
- Colunas que dependem de duas tabelas de origem continuam fora do alcance, por limite da especificação (ADR 0005).
