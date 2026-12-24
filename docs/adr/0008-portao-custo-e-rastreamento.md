# ADR 0008: Portão de qualidade, limite de custo e rastreamento

- Estado: aceita
- Data: 2026-12-24
- Fase: 6

## Contexto

Até a Fase 4, o CI provava que os relatórios se refazem a partir das respostas gravadas. Isso não responde à pergunta que importa ao mudar um prompt: ele continua bom? O limite de custo zerava a cada comando, então uma migração retomada várias vezes podia gastar várias vezes o limite. E não havia como ver, fora do terminal, quanto tempo e dinheiro cada etapa levou.

## Decisão

### 1. O portão mede o prompt deste commit

`structa-eval gate` mede o que está no código agora, com o modelo padrão, em dois conjuntos:

| Conjunto | O que mede | Execuções |
| --- | --- | --- |
| `dev` | loja A, chamada única | 3 |
| `agent-with-memory` | loja D, com a memória da loja C | 3 |

São duas contas em cada um: **vínculos certos**, com a transformação, e **decisões certas** por coluna de origem. A segunda existe porque a primeira não percebe um prompt que passa a inventar vínculos.

O mínimo é o resultado de 2026-12-24 menos 5 pontos percentuais, gravado em `evals/configs/gate.json`:

| Conjunto | Vínculos certos | Mínimo | Decisões certas | Mínimo |
| --- | --- | --- | --- | --- |
| `dev` | 222/228 | 211 | 303/303 | 288 |
| `agent-with-memory` | 162/162 | 154 | 189/189 | 180 |

A folga existe porque o modelo não responde igual duas vezes: na loja A, as três execuções acertaram 73, 76 e 73 de 76. Um mínimo igual ao resultado atual reprovaria por acaso.

`datasets/test/` fica de fora. Usá-lo a cada mudança de prompt seria ajustar contra ele.

### 2. O CI não chama o modelo

Quem muda o prompt roda `structa-eval gate` com a própria chave e envia as respostas no mesmo PR. O CI refaz a conta com `--offline`. Sem respostas para o prompt atual, reprova com `NO ANSWERS`, que é diferente de `QUALITY DROPPED`.

O plano inicial previa chamadas reais no CI quando o prompt mudasse. Trocamos porque:

- o nível gratuito permite 20 chamadas por dia, e o portão usa 7;
- o repositório é público, e uma chave no CI seria mais um segredo para proteger;
- a resposta gravada deixa a reprovação reproduzível: qualquer pessoa a refaz sem chave.

**O preço é confiar em quem envia as respostas.** O CI não prova que elas vieram do modelo. Os arquivos e o mínimo aparecem no diff do PR, e quem revisa vê se alguém baixou o mínimo. Para um projeto com contribuições de desconhecidos, isso não bastaria.

O resultado do CI é obrigatório para mesclar na `main`, inclusive para administradores.

### 3. O limite vale para a migração inteira

O padrão é US$ 1 por migração, contando todas as retomadas. O gasto fica na tabela `structa_agent.spending`.

- **Antes da chamada**, o custo máximo possível é reservado. Se passar do limite, a chamada não sai.
- **Depois da resposta**, a reserva vira o custo real.
- **Se o processo morrer no meio**, a reserva fica. A chamada pode ter sido cobrada, e errar para mais protege quem paga.
- **Se o provedor recusar ou falhar**, a reserva é liberada. Uma falha por tempo esgotado pode ter sido cobrada mesmo assim, e nesse caso o total fica abaixo do real.

`structa-agent resume --cap` muda o limite de uma migração parada por ele, por decisão explícita da pessoa.

O limite usa o preço pago do Gemini mesmo quando o nível gratuito responde. O Ollama custa zero e não é limitado por ele.

### 4. Langfuse opcional, só com números

Com `--trace`, cada etapa e cada chamada vão para o Langfuse: nome da etapa, modelo, configuração, versão do prompt, tokens, custo, tempo e contagens. Todos os processos de uma migração aparecem no mesmo rastro.

**Nunca saem** nomes de tabelas e colunas, códigos, amostras, prompts, respostas, nomes de pastas ou da migração, nem mensagens de erro, que podem citar tudo isso. Um erro aparece só pelo tipo. O identificador do rastro é aleatório. Um teste compara os campos enviados com uma lista fechada e procura os nomes do esquema no conteúdo.

Isso torna o Langfuse menos útil para investigar uma resposta ruim: para isso existe o cache local. A troca é deliberada, porque o esquema pode ser de um cliente.

O rastreamento é desligado por padrão, e uma falha nele não interrompe a migração. Com o servidor fora do ar, uma execução levou 20 s em vez de 14.

Usamos o Langfuse Cloud. A instalação local pede 25,5 GiB de memória somando os mínimos oficiais, e o Docker da máquina de desenvolvimento tem 7,7 GiB. `LANGFUSE_BASE_URL` aponta para uma instalação própria, se existir.

## Alternativas descartadas

- **DeepEval.** O valor dele está em métricas julgadas por um modelo. As nossas são contas exatas contra um gabarito. Ele acrescentaria uma dependência para chamar funções que já existem.
- **Máscara do Langfuse sobre o conteúdo completo.** Mascarar depende de reconhecer o que é sensível. Não enviar não depende.
- **Intervalo de confiança como portão.** Com 76 vínculos por execução, o intervalo é largo demais: só reprovaria pioras grandes. Os 5 pontos são uma escolha simples de explicar, não um teste estatístico.

## Demonstração

Em 2026-12-24, no [PR 8](https://github.com/joaoramos-dev/structa/pull/8), fechado sem mesclar.

1. **Primeira tentativa, sem efeito.** "Só ligue colunas quando os nomes disserem claramente a mesma coisa." O modelo acertou 76 de 76 mesmo assim. Um texto que parece ruim pode não mudar nada, e só a medição mostra isso.
2. **Segunda tentativa.** "Use só identity, cast e concat; não traduza códigos nem datas, o carregador faz isso depois." Os vínculos certos caíram para 135 de 228 na loja A e 96 de 162 na loja D. As decisões por coluna continuaram todas certas: o modelo ligou as colunas corretas e deixou de transformar os valores. O portão reprovou pela qualidade.

Foram 8 chamadas, US$ 0,67 pelo preço pago. As respostas da segunda tentativa ficaram em `evals/worse-prompt/`, e um teste confere a cada execução do CI que o portão ainda as reprova.

### Rastreamento

No mesmo dia, uma migração da loja C foi rastreada no Langfuse Cloud, com o início em um processo e a aprovação em outro. A leitura pela API do Langfuse devolveu um único rastro com seis itens: propor, a chamada ao modelo, verificar, simular, entregar e memorizar. Entrada e saída estavam vazias, e nenhum nome de tabela, de coluna ou da migração apareceu. A resposta veio do cache, então o custo registrado foi zero.

## Limites

- Uma piora menor que 5 pontos passa.
- O portão mede dois pares sintéticos. Um prompt pior em outro tipo de esquema passaria.
- O modelo pode mudar no provedor sem aviso. As respostas gravadas não mostram isso; só uma nova medição mostra.
