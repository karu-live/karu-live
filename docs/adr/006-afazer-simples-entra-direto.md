# ADR 006: o afazer simples entra direto, com trava

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

Pelo ADR 004, toda mudança feita pela IA depende de aprovação. Para um pedido como "coloca tomate e
macarrão na lista de compras", isso falha na prática: a proposta fica pendente, ninguém é avisado, e
a lista nunca recebe o item. O custo de errar um afazer é pequeno e reversível; o custo de não anotar
é perder o pedido.

## Decisão

A ferramenta `anotar_afazer` grava **sem aprovação**, com estas travas:

- **só acrescenta** uma linha `- [ ] ...` ao fim de uma seção, sem apagar, reescrever nem reordenar;
- **destinos fixos**: a lista de tarefas do ambiente da pessoa (seção "📋 Afazeres Rápidos"), as
  tarefas comuns (`compartilhado/tarefas-comuns.md`) ou as compras (`compartilhado/compras.md`,
  seção "Compras", com "pedido por X, via Canal"). O código escolhe o caminho; o modelo não;
- **texto curto:** de 1 a 200 caracteres, uma linha. Texto com aparência de segredo, de instrução ou
  de referência a projeto é recusado;
- **nunca toca em `## Nas minhas palavras`**;
- deixa **recibo** com autor, canal e a pessoa que pediu, e pode ser **desfeito** (ADR 005);
- durante a destilação a ferramenta fica bloqueada: a destilação só produz plano.

Todo o resto (mudar projeto ou área, mudar status, criar arquivo) continua sendo **proposta com
aprovação**.

## Consequências

- O risco é do mesmo tamanho da captura rápida em `inbox/`, que também não pede aprovação.
- O afazer entra no lugar certo na hora, e o usuário vê no Portal e pode desfazer.
