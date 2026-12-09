# ADR 014: deploy por tag aprovada no GitHub; o servidor puxa

- **Status:** proposto

## Contexto

O código chega ao `main` por PR com CI verde (ADR 011 e `AGENTS.md`), mas a atualização do servidor
ainda é manual: entrar por ssh, `git pull` e `scripts/atualizar.sh`. Falta fechar o caminho "do
GitHub até o servidor" com aprovação explícita e com volta atrás.

O servidor de produção só é alcançado pela rede privada (Tailscale); o runner do GitHub não chega
nele. Empurrar de lá exigiria guardar no GitHub uma credencial que abre a rede privada e outra que
entra por ssh no servidor.

## Opções consideradas

1. **O GitHub empurra por ssh (como o savorchess):** simples de aprovar, mas põe no GitHub segredos
   que entram no servidor e na rede privada. Reprovada.
2. **O servidor puxa qualquer tag nova:** sem segredos, mas a aprovação seria só criar a tag, sem
   um passo de revisão visível no GitHub. Reprovada.
3. **O servidor puxa só o que foi aprovado no GitHub:** a tag dispara um workflow que espera o
   clique de aprovação no ambiente `production`; depois do clique, o workflow publica uma
   **Release**; o servidor só atualiza para tags com Release publicada. **Escolhida.**

## Decisão

- Quem cria a tag `vX.Y.Z` no `main` é o mantenedor (as tags `v*` são protegidas: não se apagam nem
  se movem). A tag dispara `release.yml`, que confere que o commit está no `main` e que o check
  `verificar` passou, e então **espera a aprovação** do mantenedor no ambiente `production`.
- Só depois da aprovação o workflow publica a Release da tag, usando o `GITHUB_TOKEN` do próprio
  job. Não há nenhum segredo guardado no GitHub e nenhuma entrada no servidor.
- No servidor, um timer do usuário que roda o Karu executa `scripts/karu-deploy.sh` a cada poucos
  minutos. Ele consulta a API pública do GitHub e só atualiza quando **todas** as condições valem:
  a tag é a maior versão, é maior que a instalada, tem Release publicada, o commit dela está no
  `main` e o check `verificar` terminou com sucesso. A árvore do servidor precisa estar limpa.
- A atualização usa o commit exato da tag (`git checkout --detach`), `scripts/instalar.sh`
  (`uv sync --frozen` e `npm ci`), reinicia as unidades e confere a saúde: `karu doctor` (só falha
  com erro) e o Portal respondendo.
- **Se qualquer passo falhar, o script volta ao commit anterior**, reinstala, reinicia e confere de
  novo, marca a tag como rejeitada (não tenta de novo até haver outra tag) e avisa pelo Telegram
  com o bot do Karu. O mesmo aviso sai quando uma atualização dá certo.
- O script instalado no servidor é uma cópia fixa e conferida por hash, e não o arquivo do
  repositório que ele mesmo acabou de trocar.
- Voltar à mão a uma tag antiga é um comando no servidor (`karu-deploy.sh --para vX.Y.Z`), por
  decisão do mantenedor. O caminho normal de correção é uma tag nova com o revert, porque tags não
  se movem.

## Consequências

- Nenhum segredo no GitHub e nenhuma porta aberta no servidor; o preço é uma espera de alguns
  minutos entre a aprovação e a atualização.
- Depois da primeira atualização por tag, o servidor fica em HEAD solto (`detached`). O
  `scripts/atualizar.sh` (que faz `git pull --ff-only`) deixa de servir nesse servidor; ele segue
  válido para quem instala por conta própria.
- A atualização do servidor deixa de depender de ssh. Mudar o próprio script do servidor continua
  sendo ação manual do mantenedor (`AGENTS.md`, seção 7).
- O alerta mora no mesmo servidor (limite já aceito para os backups).
