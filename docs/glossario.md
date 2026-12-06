# Glossário

- **Ambiente:** o lugar de uma pessoa (`usuario1`, `usuario2`, ...) ou o `compartilhado`, de todas
  as pessoas. Só existem esses dois tipos. Todos veem tudo; o Karu só registra a autoria. Substitui
  o antigo "espaço". Campo `ambiente` do frontmatter.
- **Área:** área de responsabilidade contínua, no sentido do método PARA (por exemplo, Saúde).
  Não tem prazo e não é um ambiente. Fica em `<ambiente>/areas/`.
- **Projeto:** trabalho com objetivo, prazo ou tarefas `- [ ]`. Fica em `<ambiente>/projetos/`.
- **Nota:** conhecimento, estudo ou síntese, com `## Nas minhas palavras` (só do usuário) e
  `## Complemento da IA`. Fica em `<ambiente>/notas/`.
- **Fonte:** ficha de material externo bruto (link, PDF, artigo, vídeo). Fica em `fontes/`, na raiz.
- **Tarefas avulsas:** `<ambiente>/tarefas.md` (e `compartilhado/tarefas-comuns.md`), criados por
  `karu init` com `tipo: tarefas_avulsas`.
- **Convite:** código de uso único (7 dias) que a pessoa troca pela primeira senha. Só o hash fica
  no cofre (`_karu/credenciais.json`).
- **Sessão:** o "entrei" de um aparelho: cookie de 30 dias (com "lembrar este aparelho") ou de
  sessão (teto de 12 h no servidor). Fica em estado local, fora do cofre.
- **Inbox:** caixa de entrada das capturas rápidas, antes da curadoria. Fica em `inbox/`, na raiz.
- **Pessoa (membro):** quem usa o Karu. Cada pessoa tem um `id`, um ambiente (nome só com
  minúsculas, dígitos e hífen) e um nome de exibição, declarados em `_karu/karu.yaml`. Não há
  limite de pessoas; podem ser incluídas e retiradas depois.
- **Ambiente arquivado:** o ambiente de uma pessoa retirada da configuração. A pasta e as notas
  ficam exatamente como estavam (retirar uma pessoa nunca apaga nem move nota); o Karu só a lista
  como arquivada.
- **Configuração do cofre:** `_karu/karu.yaml`, na raiz do cofre: versão do formato e lista de
  pessoas. O `compartilhado` não se declara no yaml: nasce quando há duas ou mais pessoas (com uma pessoa só
  não existe) e, uma vez criado, nunca é apagado nem movido.
