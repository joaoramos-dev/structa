# ADR 0003: Dados sintéticos, gabarito verificável e separação dos conjuntos

- Status: aceita
- Data: 2026-12-18

## Contexto

Toda afirmação de acerto do Structa depende de um gabarito. Três riscos ameaçam esse gabarito:

1. **Vazamento:** se desenvolvimento e teste vêm do mesmo par de esquemas, o ajuste de prompt e a memória de correções enxergam o teste.
2. **Erro de anotação:** um gabarito escrito à mão pode estar errado, e ninguém percebe.
3. **Viés circular:** quem cria os dados (um LLM, com revisão humana) pode criar nomes fáceis para LLMs.

## Decisão

### Dois pares de esquemas

| Conjunto | Origem | Destino | Estilo dos nomes da origem |
|---|---|---|---|
| Desenvolvimento | `loja_a` | `plataforma_x` | Abreviações em inglês |
| Teste | `loja_b` | `plataforma_y` | Abreviações em português |

Nenhuma tabela é compartilhada. O teste mede generalização para um sistema nunca visto, como numa migração real.

### Mundo canônico renderizado em cada sistema

Um gerador com semente fixa (`structa_datagen`) cria entidades fictícias: clientes, produtos, pedidos, itens, entregas e pagamentos. Cada sistema grava essas entidades do seu jeito (centavos ou reais, libras ou quilos, `S`/`N` ou booleano, endereço inteiro ou dividido).

As tabelas que representam a mesma coleção de entidades têm as mesmas linhas, na mesma ordem. É isso que torna o gabarito **verificável**: aplicar a transformação anotada aos valores da origem precisa reproduzir os valores do destino, linha a linha. Um erro de anotação vira teste reprovado.

### Vocabulário fechado de transformações

`identity`, `cast`, `scale`, `map_values`, `parse_date`, `concat`, `split`, `default`, encadeáveis em sequência. É o formato da especificação que o LLM vai produzir a partir da Fase 3: ele escolhe entre transformações conhecidas, e o SQL sai de código determinístico.

### Formato do gabarito

Um arquivo `gold.yaml` por par, centrado nas colunas de destino:

- `mappings`: cada coluna de destino preenchida, com suas colunas de origem (todas da mesma tabela) e transformações.
- `no_match`: colunas de origem sem destino.
- `target_defaults`: colunas de destino sem origem, preenchidas com valor fixo.

A categoria de cada coluna de origem é **derivada**, não anotada: `direct`, `transform`, `merge` (várias origens para um destino), `split` (uma origem para vários destinos) ou `no_match`. Derivar evita contradição entre a categoria e o vínculo. A dificuldade (`easy`, `medium`, `hard`) e a etiqueta `decoy` são anotadas.

### Defesa contra viés e vazamento

- O autor revisa todas as anotações em fichas geradas e registra a revisão em `datasets/REVIEW.md`.
- O conjunto de teste é congelado por checksum (`datasets/test.lock`). O CI reprova mudanças nele sem atualizar o checksum, o que exige um commit explícito.
- Se a linha de base da Fase 2 acertar quase tudo, o conjunto é endurecido **antes** de qualquer resultado de LLM ser visto.
- O teste tem mínimos por categoria, para que as métricas por categoria existam.

### Dados pessoais

Tudo é gerado pelo Faker com semente fixa. E-mails só em `example.com`. A saída do Faker pode mudar entre versões; a versão fica fixada no `uv.lock`, e o CI regenera os dados e exige diferença vazia.

## Consequências

- O gabarito é testado, não só revisado.
- As mesmas transformações alimentam a geração de ETL e a conciliação da Fase 5.
- Limitação aceita na v1: um vínculo só combina colunas de uma mesma tabela de origem, e tabelas equivalentes precisam representar a mesma coleção de entidades. Junções entre tabelas ficam fora.
- Os números valem para estes dados sintéticos, e o README vai dizer isso.

## Alternativas consideradas

- **Separar colunas de um único par:** mais barato, mas vaza contexto e memória para o teste.
- **Usar esquemas públicos reais:** mais realistas, mas sem gabarito confiável e com risco de licença.
- **Gerar esquemas e gabarito com um LLM:** rápido, mas sem verificação e com viés circular máximo.
