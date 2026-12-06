# ADR 007: propostas da IA: visíveis a todos, aprovadas por quem pediu

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

A IA monta mudanças (editar uma nota, criar um projeto, destilar arquivos do inbox) e o ADR 004 exige
aprovação. Num cofre com mais de uma pessoa, surgem duas perguntas: quem vê a proposta, e quem a
aprova.

## Decisão

- **A proposta pertence a quem a originou.** Cada pessoa aprova, edita ou recusa **as suas**.
- **Todos podem ver** as propostas dos demais (ADR 002), e o Portal mostra quantas estão esperando.
- **Na conversa**, o Karu só propõe quando a pessoa pede com clareza. Para isso há duas ferramentas
  que **nunca gravam**: `propor_alteracao` (troca um trecho exato ou acrescenta texto numa nota
  existente, com até 10 operações) e `propor_projeto` (um projeto novo, sem inventar prazo nem
  tarefas). Pergunta e conversa não viram nota.
- **Por conta própria**, o Karu sugere organização só na **Caixa de Entrada** (curadoria e
  destilação) e na **Jardinagem** (reconciliação, vínculos e enriquecimento), onde a pessoa escolhe o
  que aceitar.
- Uma proposta que a pessoa recusa não volta a ser oferecida da mesma forma.

## Consequências

- A conversa continua sendo conversa: sem pedido claro, nada vira nota nem proposta.
- A aprovação é individual, o que evita que uma pessoa aplique mudanças em nome de outra.
- Sugestões espontâneas do Karu fora da Caixa de Entrada e da Jardinagem só serão consideradas
  quando o fluxo atual estiver estável.
