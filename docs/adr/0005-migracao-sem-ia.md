# ADR 0005: Migração sem IA

- Status: aceita
- Data: 2026-12-21

## Contexto

Vincular colunas não migra nada. Para o Structa ser útil, alguém precisa ler os dados de origem, transformar, carregar no destino e provar que o resultado confere. Essa parte não precisa de IA, e por isso vem antes dela: o gabarito já fornece um mapeamento certo para testar o caminho inteiro.

Riscos:

1. **Perda silenciosa:** uma linha some ou muda de valor e ninguém percebe.
2. **Dado sujo:** uma data impossível derruba a carga inteira ou, pior, entra como outra data.
3. **Injeção de SQL:** nomes e valores vêm de fora, e na Fase 3 parte da especificação virá de um modelo.
4. **Duas implementações:** as transformações existem em Python e passam a existir em SQL. Se divergirem, o que foi conferido não é o que foi carregado.

## Decisão

### Especificação, depois SQL

`structa_core.migration` define a especificação: para cada tabela de destino, a tabela de origem e, para cada coluna, as colunas de origem e as transformações. É um YAML que uma pessoa lê e edita. Ela pode ser escrita à mão, convertida do gabarito ou, no futuro, proposta por um modelo. `validate_spec` confere tudo contra os dois esquemas antes de gerar qualquer coisa.

`structa_core.etl_sql` transforma a especificação em SQL. É determinístico: a mesma especificação gera sempre o mesmo texto. Ninguém escreve SQL livre, nem pessoa nem modelo.

O script que a pessoa baixa e o que o Structa executa saem da mesma função. Só muda quem envia os CSVs: o `\copy` do `psql` ou o `psycopg`.

### Fluxo

1. Os CSVs entram em tabelas temporárias, com todas as colunas em texto. Nenhum valor falha na entrada.
2. Cada valor é transformado em etapas. Cada etapa devolve o valor ou um código de erro, e só converte depois de conferir que a conversão é possível.
3. As tabelas são carregadas na ordem das chaves estrangeiras.
4. As linhas com erro vão para `structa.rejects`, com tabela, número da linha, chave, coluna e código do motivo.
5. A conciliação compara, por tabela, linhas lidas, carregadas e rejeitadas, e as somas das colunas numéricas. Um valor que não pôde ser convertido não entra nas somas; ele aparece nos rejeitados.

Tudo ocorre em uma única transação.

### Regras

| Situação | O que acontece |
|---|---|
| Um valor da linha é inválido | A linha inteira é rejeitada. Não se grava registro pela metade |
| O registro pai foi rejeitado ou não existe | O filho também é rejeitado, com motivo próprio para cada caso |
| Chave repetida | A primeira linha válida fica, as seguintes são rejeitadas |
| Falha técnica ou conciliação que não fecha | Nada é gravado |
| O destino já tem dados | A execução é recusada, sem alterar nada |

Rejeitar linhas não cancela a carga: as válidas são gravadas e o relatório mostra as demais. Quem quiser ver antes usa `simulate`, que executa tudo e desfaz no fim.

O relatório não mostra o valor rejeitado, só onde ele está. Valores podem ser dados pessoais.

### Datas

O `to_date` do PostgreSQL é tolerante demais para migração. Por isso o SQL extrai ano, mês e dia por expressão regular, monta a data no formato ISO e só então a valida com `pg_input_is_valid`. Só são aceitos formatos com ano de quatro dígitos, mês e dia.

### Python e SQL iguais

As transformações em Python continuam sendo a referência. Três proteções contra divergência:

- as expressões regulares e as listas de palavras são as mesmas constantes nos dois lados;
- um teste passa 77 valores difíceis por 22 sequências de transformações e exige, para cada valor, o mesmo resultado ou a mesma recusa;
- em toda execução feita pelo Structa, as contagens e as somas são recalculadas em Python a partir da origem. Se não baterem com o que foi carregado, a transação é desfeita.

A última proteção não existe no script baixado, que só tem a conciliação feita no próprio banco.

### Injeção

- Nomes seguem um formato restrito nos esquemas e saem entre aspas. Textos saem como literais escapados.
- Valores dos CSVs nunca entram no texto do SQL. Vão por `COPY`.
- O caractere nulo é recusado.
- Os testes usam textos que tentam apagar o esquema, como valor, como tradução de código e como separador.

## Alternativas

| Alternativa | Por que não |
|---|---|
| Transformar em Python e inserir | Mais simples e sem duas implementações, mas a pessoa não receberia um script para revisar e executar no próprio ambiente |
| Um modelo escreve o SQL | Não dá para garantir que é seguro nem que é o mesmo a cada execução. Contraria uma regra do projeto |
| dbt ou ferramenta de ETL | Acrescenta uma dependência grande para um fluxo de uma carga só, e não resolve os rejeitados com motivo |
| Parar no primeiro erro | A pessoa corrigiria um erro por vez. A lista completa permite corrigir tudo de uma vez |

## Resultado

| Verificação | Resultado |
|---|---|
| Gabarito de desenvolvimento | 838 linhas carregadas, todas as células iguais ao destino esperado, zero rejeitados |
| Gabarito de teste | 692 linhas carregadas, todas as células iguais ao destino esperado, zero rejeitados |
| Nove erros plantados | Todos rejeitados pelo motivo certo, junto com os filhos que dependiam deles |
| Script no `psql` | Executa nos dois pares; a segunda execução é recusada |

O conjunto de teste foi usado só para conferir o executor com o mapeamento certo. Nada foi ajustado contra ele.

Os erros plantados ficam em `packages/migrate/tests/dirty_dev.yaml` e são aplicados em memória. Os arquivos de `datasets/` não mudam.

## Limites conhecidos

- Cada tabela de destino vem de uma única tabela de origem. Não há junção.
- Só há carga em destino vazio. Não há atualização nem carga incremental.
- Chaves estrangeiras precisam ter o mesmo tipo da chave do pai.
- A origem é lida de CSV, e célula vazia é sempre nulo. Uma origem que diferencie texto vazio de nulo perde essa diferença.
- O maior arquivo testado tem 364 linhas. O executor carrega os CSVs na memória, e volume grande não foi medido.

## Consequências

- `structa_core` continua sem depender de driver de banco: gera texto. O pacote `structa_migrate` conecta e executa. O `import-linter` verifica.
- Uma transformação nova precisa de versão em Python, versão em SQL e entrada no teste de igualdade.
- Os rejeitados com motivo são a matéria-prima da correção automática prevista para a fase do agente.
- A decisão sobre o mapeamento com LLM passa a ser a ADR 0006.
