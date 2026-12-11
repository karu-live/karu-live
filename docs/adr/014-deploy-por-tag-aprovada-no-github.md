# ADR 014: deploy por tag, aprovado no GitHub, por ssh de comando forçado

- **Status:** aceito (10/12/2026, depois do primeiro deploy por este caminho, a `v0.1.1`; substitui a
  primeira versão deste ADR, que era "o servidor puxa"). Revisto em 11/12/2026: sai a volta
  automática, entram os avisos pelo Telegram.

## Contexto

O código chega ao `main` por PR com CI verde (ADR 011 e `AGENTS.md`), mas a atualização do servidor
ainda é manual: entrar por ssh, `git pull` e `scripts/atualizar.sh`. Falta fechar o caminho "do
GitHub até o servidor" com aprovação explícita, com saúde conferida e com volta atrás.

O savorchess já faz isso por tag, com um fluxo que o mantenedor conhece e que cabe em uma frase:
cria a tag, dá push e aprova no GitHub. Manter um único processo para os dois projetos reduz o que
há para lembrar, operar e consertar.

## Opções consideradas

1. **O servidor puxa por timer, com a aprovação virando uma Release:** não guarda segredo no GitHub,
   mas tem mais peças (a Release como protocolo, o timer, arquivos de estado e a espera de alguns
   minutos) e o resultado do deploy não aparece na execução do GitHub. A razão para escolhê-la era a
   crença de que o servidor só se alcança pela rede privada; isso estava errado (a porta 22 está
   aberta à internet, só com chave). Reprovada: mais complexa que a alternativa, sem ganho que a
   justifique.
2. **O GitHub entra por ssh e pede o deploy, como no savorchess:** menos peças, atualização
   imediata e resultado (verde ou vermelho) na própria execução. Exige uma chave de deploy como
   segredo do ambiente. **Escolhida.**

## Decisão

- Quem cria a tag `vX.Y.Z` no `main` é o mantenedor (as tags `v*` são protegidas: não se apagam nem
  se movem). A tag dispara `deploy.yml`.
- O job `conferir` confere o formato da tag, que o commit está no `main` e que o check `verificar`
  passou (`scripts/conferir-tag.sh`).
- O job `implantar` usa o ambiente `production`, **espera a aprovação** do mantenedor e então entra
  no servidor por ssh pedindo `deploy <tag> <sha>`. O ambiente só aceita as refs `main` e `v*`, e é
  o único lugar onde ficam a chave ssh e os dados do servidor (segredo e variáveis do ambiente).
- A chave de deploy só pode pedir `deploy <vX.Y.Z> <sha de 40 hex>` ou `status`: no `authorized_keys`
  ela vem com `restrict,command="..."`, e o comando é `karu-deploy-entry`, que recusa qualquer outra
  coisa. A chave é autorizada no próprio usuário que roda o Karu, sem `sudo` e sem usuário novo,
  porque os serviços do Karu são unidades `systemd --user` desse usuário.
- `karu-deploy` (no servidor) confere que a tag existe e resolve para o commit que o workflow
  verificou, recusa árvore com alterações, faz `checkout --detach` do commit, roda
  `scripts/instalar.sh` (`uv sync --frozen` e `npm ci`), reinicia as unidades e confere a saúde
  (`karu doctor`, que só falha com erro, e o Portal respondendo).
- **Se qualquer passo falhar, o servidor não volta sozinho.** Fica onde parou, avisa pelo Telegram
  com a etapa e a última versão boa, e o mantenedor decide entre voltar e corrigir.
- Um monitor (`karu-alerta conferir`, a cada 5 minutos) avisa também quando um serviço ou o Portal
  param fora de um deploy.
- Os scripts do servidor ficam em `/usr/local/bin`, de `root`, instalados por
  `deploy/servidor/bootstrap.sh` a partir de um commit exato, com o hash impresso para conferência.
  Mudar o script do servidor continua sendo ação manual do mantenedor (`AGENTS.md`, seção 7).
- Voltar atrás é reexecutar o workflow (`workflow_dispatch`) com uma tag antiga, com a mesma
  aprovação. O caminho normal de correção é uma tag nova com o revert.

## Consequências

- Um segredo no GitHub: a chave ssh de deploy. Ela fica no ambiente `production` (só `main` e
  `v*`, com aprovação) e só consegue pedir o deploy de uma tag que já existe. Se vazar, rotaciona-se
  a chave e remove-se a linha do `authorized_keys`.
- Depois da primeira atualização por tag o servidor fica em HEAD solto (`detached`). O
  `scripts/atualizar.sh` (que faz `git pull --ff-only`) deixa de servir nesse servidor; ele segue
  válido para quem instala por conta própria.
- O Portal é privado (rede Tailscale): o workflow não consegue testá-lo de fora. A saúde é conferida
  pelo próprio servidor, e a execução do GitHub mostra o fim do log do deploy.
- A volta automática, que existia na primeira versão no ar, foi retirada: o mantenedor prefere ser
  avisado e voltar ele mesmo. O preço é que uma versão ruim fica fora do ar até ele agir.
- O servidor passa a guardar o acesso ao bot para avisar (arquivos fora do repositório, só do
  usuário do Karu). Se o servidor inteiro cair, o aviso cai junto.
