# ADR 0007: Agente com revisão humana e memória de correções

- Estado: aceita
- Data: 2026-12-23
- Fase: 4

## Contexto

A Fase 3 mostrou que o modelo acerta quase todos os vínculos, e que os erros restantes passam pelo banco sem rejeição: categoria vazia, código não traduzido (ADR 0006). Falta um processo em que uma pessoa veja a proposta, corrija e aprove, sem perder o trabalho se o computador desligar, e sem corrigir o mesmo erro em cada migração parecida.

## Decisão

### 1. Um grafo fixo, não um agente livre

```text
propor > verificar > [pausa: revisão] > simular > entregar > memorizar
             ^                             |
             +--------- corrigir <---------+  se houver problema, no máximo 2 vezes
```

O modelo é chamado em dois pontos, propor e corrigir, sempre com o formulário fechado da ADR 0006. Ele não escolhe o próximo passo, não chama ferramentas e não decide quando terminar. Chamamos de agente porque reage ao resultado da simulação e tenta de novo; a autonomia para aí de propósito.

O agente entrega arquivos: especificação, script SQL, rejeitados e relatório. Carregar os dados de verdade continua sendo um comando separado, dado por uma pessoa.

### 2. A aprovação vale para uma proposta exata

Cada proposta tem uma impressão digital (SHA-256) do que a pessoa vê: vínculos, constantes, alertas, o que ficou de fora e os arquivos de origem. O arquivo de revisão a carrega. Se a proposta mudou, a revisão antiga é recusada.

- Uma correção do modelo volta para a pausa. Nenhuma é simulada para entrega, entregue ou lembrada antes de um novo sim.
- O arquivo nasce com `decision: pending`, e a aprovação exige um nome.
- Texto fora do formato é recusado e o fluxo volta para a pausa, sem efeito.
- Se os arquivos da pasta mudarem no meio, o fluxo para.

### 3. Alertas além dos rejeitados

A simulação só mostra o que o banco recusa. `check_mappings` procura também código sem tradução, valor inválido, valor que o destino não usa, coluna vazia e coluna sem preenchimento. A pessoa pode aceitar um alerta, e ele deixa de ser enviado ao modelo.

Isso não pega erro com valores válidos. Se `1` virar "cancelado" e `2` virar "pago", nenhuma regra percebe. Só a revisão.

### 4. Memória: o que uma pessoa aprovou, e só

- **Entra** o vínculo aprovado, com nomes, tipos, códigos e transformações, quando a pessoa marca `remember: true`. O que ainda tem problema não entra.
- **Não entra** texto livre das linhas. Um vínculo que o carregaria não é guardado.
- **Busca** por destino igual e semelhança de nome, tipo e códigos, até três lembranças por coluna. Sem embeddings: são poucas dezenas de itens, a regra é explicável e o resultado se repete.
- **Uso** como evidência no prompt, nunca como cópia automática. A instrução diz que a descrição e as amostras da coluna atual vencem a memória, porque o mesmo código pode ter outro significado.
- **Apagar** é um comando (`structa-agent memory delete`).

A memória também é entrada não confiável: um nome de coluna malicioso, aprovado sem atenção, voltaria em outra migração. Ela vai escapada, em bloco próprio, e a resposta passa pelas mesmas barreiras. Um texto malicioso consegue, no pior caso, um vínculo errado à espera de revisão.

### 5. LangGraph, com estado no PostgreSQL

O grafo é pequeno, e uma máquina de estados própria caberia em um arquivo. Escolhemos o LangGraph pela parte difícil: gravar o estado a cada passo, parar por dias, retomar em outro processo e continuar depois de uma falha. Escrever isso exigiria reproduzir e testar o que ele já oferece, no banco que o projeto já usa.

O que ele cobra, e como lidamos:

- **O nó da pausa roda de novo desde o início ao retomar.** Por isso a pausa fica em um nó sem chamada de modelo e sem escrita.
- **Um passo interrompido pela metade se repete.** Uma chamada ao modelo que terminou fica no cache antes de o passo acabar; uma que não terminou é refeita. As escritas podem repetir sem duplicar.
- **O LangSmith vem junto e liga por variável de ambiente.** Um esquema de cliente poderia sair da máquina sem ninguém perceber. Toda execução desliga o rastreamento explicitamente.
- **O estado é gravado como JSON simples**, com nomes, códigos e decisões. Linhas de dados não entram.

O `structa_core` não conhece o LangGraph. Trocar a biblioteca afeta um pacote.

## Como medimos

Dois pares sintéticos novos, na divisão `agent`: `loja_c` e `loja_d`, dois clientes do mesmo sistema de destino, com convenções parecidas. Em cinco colunas da `loja_d`, os mesmos códigos têm outro significado, e a descrição da coluna diz qual. São a armadilha para uma memória que só copia. O conjunto de teste não foi usado.

1. **Ensinar.** O modelo mapeia a `loja_c`; um revisor simulado, que conhece o gabarito, corrige e aprova.
2. **Lembrar.** O modelo mapeia a `loja_d` três vezes sem memória e três com ela, em ordem alternada.
3. **Erros plantados.** O gabarito da `loja_c` recebe dez erros conhecidos. Contamos quantos geram alerta e quantos o modelo corrige em até duas rodadas.

Modelo, prompt, busca, limites, repetições e erros plantados foram gravados em `evals/configs/agent.json` e em commit antes da primeira chamada. O comando recusa rodar se o código divergir.

**Meta, escrita antes:** com memória, menos erros na `loja_d` e nenhum erro novo nos códigos trocados. Se falhar, o relatório diz isso e a meta não muda.

### O que esta medição não prova

- **Nós criamos os dados.** As convenções se repetem entre as lojas porque foram escritas assim. O resultado mostra se o mecanismo funciona, não quanto renderia em uma empresa.
- **O revisor não erra.** Uma pessoa apressada ensinaria erros à memória. Os números são um limite superior.
- **É um par, com três repetições.** Não há intervalo de confiança que generalize isso.
- **O destino mostra códigos de linhas já migradas**, como na ADR 0006. Alertas de "valor que o destino não usa" dependem disso; com destino vazio, não existem.

## Resultados

Medidos em 23 e 24/12/2026 com `gemini-helium`, raciocínio médio. Foram 10 chamadas e US$ 0,80 pelo preço pago. Tabelas completas em `evals/reports/agent/`.

| `loja_d`, 54 vínculos | Certos em cada execução | Erros nos códigos trocados |
|---|---|---:|
| Sem memória | 47, 46, 46 | 0 |
| Com memória | 54, 54, 54 | 0 |

**A meta foi atingida.** Os 23 erros somados das três execuções sem memória sumiram com ela, e nenhum vínculo antes certo piorou.

**O que a memória resolveu.** As oito colunas que erravam dependem de um significado que os dados não mostram, como `10` ser "pendente". Sem saber, o modelo chuta. A memória trouxe a resposta que a pessoa tinha dado na outra loja. É o caso para o qual ela foi feita, e nós o colocamos nos dados: 100% não é uma previsão para outros sistemas.

**O que os códigos trocados mostraram.** Com memória, o modelo seguiu a descrição da coluna e não copiou o significado antigo. Mas a descrição já bastava: sem memória ele também acertou os cinco. O teste mostra que a memória não atrapalhou quando o significado estava documentado. Não medimos códigos trocados **sem** descrição. Nesse caso, esperamos que a memória induza ao erro.

**Erros plantados.** De dez, seis geraram alerta, sem alertas falsos. O modelo consertou cinco deles nas três execuções, sem estragar outros vínculos. Os quatro sem alerta deixam valores válidos.

**Uma correção pode esconder o erro.** O sexto alerta, em `goods.category`, sumiu sem que o erro fosse resolvido. O modelo trocou os códigos copiados por palavras que o destino usa, em ordem alfabética: `A` virou `beauty`, e o certo era `toys`. Aconteceu nas três execuções. Um erro visível virou um erro válido, que nenhuma regra acusa. Dois sinais restam para a pessoa: a coluna aparece em `changed`, e a confiança declarada ficou em torno de 0,5. Por isso a correção volta para a revisão, e "sem alertas" não quer dizer "certo". Não mudamos o agente depois de ver isso; marcar traduções de código sem apoio nos dados é a melhoria mais clara.

**Sem revisão, nada disso aparece.** Na `loja_c`, a primeira proposta tinha 9 vínculos errados em 54 e nenhum alerta. Aprovada sem leitura, ela seria entregue com zero linhas rejeitadas.

## Alternativas consideradas

- **Aprovar sozinho o que tem confiança alta.** A confiança do modelo não é calibrada (ADR 0006). Descartado.
- **Aplicar a memória sem modelo.** Mais barato, e errado nos códigos trocados. Descartado.
- **Embeddings na busca.** Mais uma dependência e um resultado menos explicável, para poucas dezenas de itens. Reavaliar se a memória crescer.
- **Agente livre, com ferramentas.** Mais difícil de medir, de limitar em custo e de retomar. Descartado na v1.
- **Correção automática sem voltar à pessoa.** Economizaria uma revisão e quebraria a regra 2. Descartado.

## Consequências

- Cada rodada de correção pede uma nova revisão. No pior caso, são três.
- A memória vale para o mesmo sistema de destino. Mudar o nome dele a esconde.
- Quem tem acesso ao banco lê a memória e o estado, que contêm nomes de colunas e códigos do cliente.
- A revisão em YAML serve a quem é técnico. A tela fica para a Fase 8.
