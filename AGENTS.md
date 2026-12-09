# Regras para agentes de IA neste repositório

Este arquivo vale para qualquer agente de IA (Claude, Codex, Gemini e outros) que trabalhe aqui.
`CLAUDE.md` e `GEMINI.md` só importam este arquivo. As decisões de arquitetura estão em `docs/adr/`.

## 1. Fluxo de trabalho

`ramo → verificação → PR → CI → main`

1. Trabalhe em um ramo dentro do clone do repositório (`git switch -c <tipo>/<nome>`), **um agente
   por vez**. Não crie worktrees fora do clone.
2. Faça commits pequenos, com mensagem em português que explique o porquê.
3. Rode `scripts/verificar.sh` antes de pedir revisão. Ele precisa estar verde.
4. Abra um PR. O CI roda o mesmo script. **Nada vai direto ao `main`.**
5. Quem mescla é o mantenedor. Agentes não fazem `git push` nem mesclam por conta própria.

## 2. Verificação

- `scripts/verificar.sh` é o único comando de verificação: lint, tipos, testes Python, testes e
  build do Portal, varredura de segredos, guarda de dados pessoais e e-mails `noreply` nos commits.
- Rode uma suíte por vez e confira `free -h` antes. Não use `/tmp` para cópias grandes (é memória).
- Teste novo para todo comportamento novo. Não afrouxe uma guarda para o teste passar: corrija a
  causa.

## 3. Segurança e privacidade

- **Nunca** leia, imprima ou grave `.env`, credenciais ou segredos. Só o mantenedor os gera e cola.
- **Nunca** acesse servidores, faça deploy ou `ssh` por conta própria.
- Testes **nunca** usam rede (o `pytest-socket` bloqueia) e nunca tocam em cofre real.
- O repositório não contém dados pessoais: nomes reais, e-mails, telefones, trechos de cofre real,
  caminhos de máquina. Exemplos usam personagens inventados (`usuario1`, `usuario2`, `compartilhado`).
- Tudo que se versiona é público para sempre: mensagem de commit, PR, ramo, fixture.
- A lista de termos proibidos fica **fora do repositório**. Nunca a imprima em log, commit ou PR.

## 4. Cofre e notas

- Nunca altere `## Nas minhas palavras`: essa seção é do usuário (ADR 004).
- Vocabulário em `docs/glossario.md`: **ambiente** (de uma pessoa ou compartilhado) e **área** (PARA).
- Frontmatter com 5 campos: `tipo`, `ambiente`, `autor`, `criado`, `origem`. Nota escrita por IA leva
  `autor: ia`. `[[wikilinks]]` apontam para notas que existem.
- O Karu é colaborativo: não há privacidade entre ambientes; o usuário só registra autoria (ADR 002).

## 5. Código

- Python 3.12, layout `src/`, `uv` com `uv.lock`. `ruff` e `mypy --strict` nos módulos novos.
- Portal: TypeScript puro com Vite, **sem framework**. `tsc --noEmit`, `vitest`, `vite build`.
- Marca e voz: reaproveite `portal/src/estilo/tokens.css` e o guia de voz; não invente cores,
  fontes, mascote ou tom.
- Decisões duráveis vão para `docs/adr/`, não só para a memória de um agente.

## 6. Entrega

- O PR diz o que mudou, o que foi testado e o que **não** foi testado.
- Commits terminam com o trailer `Co-Authored-By` do agente que os escreveu.
- Corrija a **família** do problema apontado na revisão, não só o exemplo citado.
- Casos exóticos de baixo risco não bloqueiam: entram em "Limitações conhecidas".

## 7. Deploy

- **Deploy em servidor só pelo GitHub:** o código chega por PR aprovado e merge em `main`, e o
  servidor atualiza com `git pull` + `scripts/atualizar.sh` (ou `scripts/instalar.sh`).
- **Exceção:** alterar o servidor direto por SSH (editar código, copiar arquivos, aplicar um
  patch) só com autorização explícita do dono, dada para aquele caso. Sem ela, não faça.
- Isso vale para o **código**. Migrações do cofre do usuário seguem a regra de sempre: mostre o
  que vai mudar antes e faça cópia de segurança.
