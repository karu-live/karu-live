# ADR 009: Telegram é o canal móvel, com vínculo por código

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

O Karu precisa ser usado onde a pessoa já está. O bot expõe notas e tarefas, então **quem é a pessoa
do outro lado** é uma decisão de identidade. Uma lista fixa de ids em variável de ambiente é difícil
de manter e fácil de errar.

## Decisão

- **O Telegram é o único canal móvel.** Não haverá outros mensageiros.
- **Sem lista de ids.** A pessoa logada no Portal gera um código curto (8 caracteres sem ambiguidade,
  válido por 10 minutos, uso único, guardado só como hash) e o envia ao bot com `/vincular <código>`.
- **Só conversa privada.** Grupo e canal são ignorados, inclusive para vincular.
- O vínculo fica em `_karu/telegram.json`, dentro do cofre, escrito de forma atômica, só com o id
  numérico (nunca o nome de usuário).
- Há limite de tentativas por conversa no `/vincular`.
- **Desfazer:** `/desvincular`, o Portal, ou `karu convite <id>` no terminal.
- Quem não está vinculado só recebe a orientação de como vincular; nada do cofre.
- O bot roda como processo separado (`karu telegram`), com long polling: sem webhook e sem porta
  aberta. O token do bot vem do ambiente ou de um arquivo 0600 fora do cofre, e nunca aparece em
  log, erro ou URL registrada.
- O texto das notas é dado: toda marcação do MarkdownV2 vinda de uma nota é escapada.

## Consequências

- Quem tem a conversa vinculada lê o cofre inteiro, como no Portal (ADR 002).
- Um celular perdido se resolve desvinculando pelo Portal ou pedindo `karu convite` a quem tem o
  terminal.
- Reprocessar mensagens depois de reiniciar é evitado pelo `offset`, guardado no estado local.
