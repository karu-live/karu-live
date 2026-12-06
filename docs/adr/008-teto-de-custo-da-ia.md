# ADR 008: teto de custo da IA antes de cada chamada paga

- **Status:** aceito (reescrito em 05/12/2026). Itens marcados *planejado* ainda não estão
  implementados.

## Contexto

O usuário traz a própria chave de um provedor de IA e paga por uso. Um erro de laço, um texto
muito longo ou muitas perguntas seguidas podem custar caro. O Karu precisa garantir que o gasto não
passe do que o usuário aceitou.

## Decisão

- Três tetos, conferidos **antes** de cada chamada paga: **por resposta** (padrão US$ 0,15), **por
  tempo** (padrão 90 s) e **por dia** (padrão US$ 2).
- Cada chamada **reserva o pior caso** (entrada, esquemas e saída máxima imposta) e **liquida** o
  custo real no fim, inclusive em erro e cancelamento. A reserva e a liquidação acontecem sob trava
  de arquivo, então duas respostas ao mesmo tempo nunca gastam o mesmo saldo.
- Uma reserva interrompida (processo morto ou vencida) vira gasto na próxima admissão: o lado seguro.
- Sem saldo para o mínimo, a chamada **não é feita** e a pessoa recebe o motivo (resposta, tempo ou
  dia).
- Os tetos vêm do ambiente da instalação (`KARU_IA_TETO_USD`, `KARU_IA_TETO_SEGUNDOS`,
  `KARU_IA_TETO_DIA_USD`). O orçamento diário é **compartilhado** pela instalação.
- A chave do provedor fica num arquivo com permissão 0600 fora do cofre e nunca é lida pelo agente.
- *Planejado:* o teto deve ser **configurável por pessoa**, e não só por instalação.

## Consequências

- O pior gasto de um dia tem limite conhecido.
- Enquanto o teto por pessoa não existir, uma pessoa pode consumir o orçamento diário de todas.
- `karu medir-ia` e `karu avaliar-ia` permitem medir custo e qualidade antes de mudar modelo ou teto.
