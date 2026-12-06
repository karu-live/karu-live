# ADR 001: o cofre é uma pasta de Markdown, com ambientes por pessoa

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

O Karu é um segundo cérebro para casais, famílias e grupos pequenos. As notas precisam continuar
sendo do usuário: legíveis em qualquer editor, sincronizáveis com ferramentas comuns (como o
Syncthing) e utilizáveis sem o Karu. Ao mesmo tempo, o cofre é compartilhado por mais de uma pessoa,
e cada uma precisa de um espaço próprio.

## Decisão

- O **cofre** é uma pasta de arquivos Markdown comuns. Não há banco de dados como fonte da verdade;
  índices (como a busca) são derivados e podem ser refeitos.
- **Ambientes** definem quem escreve onde. Cada pessoa tem um ambiente próprio (uma pasta na raiz),
  e, a partir de duas pessoas, existe o ambiente **compartilhado**, com nome configurável.
- A configuração mora em `_karu/karu.yaml` (`versao: 1`), dentro do cofre, para valer em todas as
  máquinas que o sincronizam. Ela lista as pessoas (`id`, `ambiente`, `nome`) e o nome do
  compartilhado. O código não conhece nenhuma pessoa: tudo vem do arquivo.
- Nomes de ambiente seguem `[a-z0-9][a-z0-9-]*`, e os nomes das pastas da raiz são reservados.
- `fontes/` (fichas de material externo) e `inbox/` (captura rápida) ficam na **raiz** e são comuns
  a todos.
- Cada nota tem frontmatter com `tipo`, `ambiente`, `autor`, `criado` e `origem`. Os tipos são
  `nota`, `projeto`, `area`, `fonte` e `registro`.
- Nomes de arquivo gerados pelo Karu são portáveis (ASCII minúsculo, com hífen).
- Um ambiente **arquivado** continua legível e deixa de aceitar escrita.
- A leitura nunca segue link simbólico e recusa caminhos fora do cofre.
- A pasta `_karu/` pertence ao Karu: guarda configuração, credenciais, recibos e vínculos. Nem a
  pessoa nem a IA criam notas lá.

## Consequências

- O usuário pode abrir o cofre em Obsidian, em um editor de texto ou no Git, sem perder nada se
  deixar de usar o Karu.
- Cofres de versões anteriores usam o campo `espaco` e outros tipos; o `karu doctor` aponta o que
  precisa ser ajustado antes de usar o cofre com esta versão.
- Como `_karu/` viaja junto com o cofre, tudo que o Karu guarda ali precisa funcionar com mais de
  uma máquina escrevendo (ver ADR 005).
