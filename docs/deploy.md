# Deploy por tag (ADR 014)

Como atualizar o servidor do Karu a partir do GitHub: criar uma tag, aprovar no GitHub e deixar o
workflow pedir o deploy por ssh. Decisão e motivos em `docs/adr/014-deploy-por-tag-aprovada-no-github.md`.

```
PR mesclado e CI verde no main
        │
        ▼
git tag vX.Y.Z  ─►  git push origin vX.Y.Z
        │
        ▼
Actions › Deploy › conferir      (formato da tag, commit no main, check `verificar` verde)
        │
        ▼
Actions › Deploy › implantar     (espera a sua aprovação no ambiente `production`)
        │   ssh com a chave de deploy: "deploy vX.Y.Z <sha>"
        ▼
servidor: karu-deploy            (instala, reinicia, confere a saúde; avisa se falhar)
```

## O que existe

| Onde | Peça | Para quê |
|---|---|---|
| GitHub | `.github/workflows/deploy.yml` | confere a tag, espera a aprovação, pede o deploy |
| GitHub | ambiente `production` | guarda a chave ssh e os dados do servidor; só aceita `main` e `v*` |
| Servidor | `/usr/local/bin/karu-deploy-entry` | comando forçado da chave: só aceita `deploy vX.Y.Z <sha>` e `status` |
| Servidor | `/usr/local/bin/karu-deploy` | aplica a tag, confere a saúde e avisa se falhar |
| Servidor | `/usr/local/bin/karu-alerta` | manda o aviso pelo Telegram; `conferir` vigia serviços e Portal |
| Servidor | `karu-monitor.timer` (usuário do Karu) | roda `karu-alerta conferir` a cada 5 minutos |
| Servidor | `/usr/local/bin/karu-reinicio` e `karu-reinicio.timer` (root) | domingo às 21:00 (São Paulo): reinicia o servidor só se o sistema pediu e não há deploy rodando |
| Servidor | `~/.config/karu-deploy/config` | `COFRE` e `URL` (linhas `CHAVE=valor`, nunca executadas) |
| Repositório | `deploy/servidor/bootstrap.sh` | instala as peças do servidor e autoriza a chave |

## Preparar (uma vez)

Faça no computador do mantenedor, salvo onde disser "no servidor". Segredos nunca passam por chat,
PR ou issue.

1. **Gerar a chave de deploy**, só para isso e sem senha:

   ```bash
   ssh-keygen -t ed25519 -N '' -C karu-github-deploy -f ./karu-deploy-key
   ```

2. **Cadastrar no ambiente `production`** (Settings › Environments › production):

   | Nome | Tipo | Valor |
   |---|---|---|
   | `DEPLOY_SSH_KEY` | secret | o conteúdo do arquivo `karu-deploy-key` (a chave **privada**) |
   | `DEPLOY_USER` | variável | o usuário que roda o Karu no servidor |
   | `DEPLOY_HOST` | variável | o endereço do servidor |
   | `DEPLOY_HOST_KEY` | variável | a linha de `ssh-keyscan -t ed25519 <servidor>` |

   Antes de cadastrar a `DEPLOY_HOST_KEY`, **confira** que ela é a do seu servidor: compare
   `ssh-keygen -lf` dessa linha com `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` rodado no
   servidor. Depois de cadastrar o segredo, apague a chave privada do computador.

3. **Instalar no servidor** (no servidor, como root). Escolha um commit do `main` que contenha
   `deploy/servidor/`, baixe o `bootstrap.sh` desse commit, **leia-o** e rode:

   ```bash
   sha=<commit do main>
   curl -fsSL "https://raw.githubusercontent.com/karu-live/karu-live/$sha/deploy/servidor/bootstrap.sh" -o bootstrap.sh
   less bootstrap.sh
   bash bootstrap.sh "$sha" 'ssh-ed25519 AAAA... karu-github-deploy'
   ```

   O segundo argumento é a linha inteira de `karu-deploy-key.pub` (a chave **pública**, que não é
   segredo), copiada do computador do mantenedor e colada entre aspas simples.

   O `bootstrap.sh` imprime o `sha256` de cada script instalado. Confira com o repositório:
   `git show <sha>:deploy/servidor/karu-deploy | sha256sum` deve dar o mesmo valor. Ele também
   cria o esqueleto de `~/.config/karu-deploy/config` do usuário do Karu, sem sobrescrever um
   existente, e autoriza a chave com `restrict,command="/usr/local/bin/karu-deploy-entry"`.

4. **Preencher a configuração** (como o usuário do Karu): `~/.config/karu-deploy/config`. `COFRE` é a
   pasta do cofre; `URL` é o endereço que o Portal responde dentro do servidor. As demais chaves
   (`REPO`, `UNIDADES`, `ESTADO_KARU`, `ESPERA`) têm padrão e estão descritas no cabeçalho de
   `deploy/servidor/karu-deploy`.

5. **Testar sem mudar nada**, do computador do mantenedor:

   ```bash
   ssh -i ./karu-deploy-key <usuario>@<servidor> status      # mostra a versão e as unidades
   ssh -i ./karu-deploy-key <usuario>@<servidor> id          # deve responder "Comando não permitido."
   ```

6. **Ligar os avisos.** Veja "Avisos pelo Telegram", abaixo.

O primeiro deploy deixa o código do servidor em HEAD solto (`detached`). Daí em diante o
`scripts/atualizar.sh`, que faz `git pull --ff-only`, não serve mais nesse servidor.

## Fazer um deploy

1. O PR está mesclado e o CI do `main` está verde. Se a versão aparece em arquivos (CHANGELOG,
   `pyproject.toml`), isso já entrou por PR.
2. Crie e envie a tag a partir do `main` atualizado:

   ```bash
   git switch main && git pull --ff-only
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

3. No GitHub, **Actions › Deploy**. O job `conferir` roda sozinho. O `implantar` fica esperando:
   abra a execução, clique em **Review deployments**, marque `production` e **Approve and deploy**.
4. Acompanhe o job `implantar`. No fim, o resumo da execução mostra as últimas 20 linhas do log do
   servidor, com `DEPLOY_OK vX.Y.Z <sha>` quando deu certo.
5. Confira: `ssh -i ./karu-deploy-key <usuario>@<servidor> status` e abra o Portal.

## Avisos pelo Telegram

O `karu-alerta` avisa em dois casos: quando um deploy falha, na hora, e quando um serviço do Karu ou
o Portal param de responder (conferência a cada 5 minutos; repete a cada 12 horas enquanto durar e
avisa quando voltar).

Como o usuário do Karu, no servidor:

1. Crie `telegram-token` (o token do bot) e `telegram-chat` (o id numérico de quem recebe) em
   `~/.config/karu-deploy/`, com permissão `600`. Se outra rotina do servidor já tem esses dois
   arquivos, não os copie: aponte para a pasta com `TELEGRAM=<pasta>` na configuração. O token é
   segredo: só o mantenedor o grava.
2. Envie um aviso de teste e confira que chegou:

   ```bash
   karu-alerta enviar "teste de aviso do Karu"
   ```

3. Ligue o monitor:

   ```bash
   export XDG_RUNTIME_DIR=/run/user/$(id -u)
   systemctl --user daemon-reload
   systemctl --user enable --now karu-monitor.timer
   ```

Antes de parar o Karu de propósito (manutenção), pare o monitor com
`systemctl --user stop karu-monitor.timer` e religue depois.

## Reinício controlado do servidor

O Ubuntu instala atualizações sozinho, mas não reinicia: quando o kernel muda, o sistema cria
`/var/run/reboot-required` e espera. O `karu-reinicio` resolve isso em uma janela combinada:
**domingo às 21:00, horário de São Paulo**. Nessa hora ele só reinicia se o sistema pediu e se
nenhum deploy está rodando; caso contrário, não faz nada e tenta no domingo seguinte. Antes de
reiniciar, avisa pelo Telegram. O Karu fica fora do ar uns minutos, e o monitor avisa se ele não
voltar. Se o servidor estiver desligado no domingo, não reinicia ao ligar.

O `bootstrap.sh` instala o script e as unidades, mas **não liga** o timer. Como root, para ligar:

```bash
systemctl enable --now karu-reinicio.timer
systemctl list-timers karu-reinicio.timer   # mostra o próximo domingo
```

Para desligar: `systemctl disable --now karu-reinicio.timer`. Para testar o aviso sem reiniciar,
rode `karu-alerta enviar "teste"` como o usuário do Karu.

## Voltar atrás

**O servidor não volta sozinho.** Se o deploy falha, o código fica onde parou, chega um aviso com a
etapa que falhou e a última versão boa, e quem decide é o mantenedor:

1. Leia o resumo da execução no GitHub (`DEPLOY_FALHOU`) e, no servidor,
   `~/.local/state/karu-deploy/deploy.log` e `journalctl --user -u karu`.
2. **Para voltar:** **Actions › Deploy › Run workflow**, informe a última versão boa **com o "v"**
   (`v0.1.1`, não `0.1.1`) e aprove da mesma forma. A tag precisa estar no `main`, o que vale para qualquer tag publicada.
3. **Para seguir em frente:** corrija por PR e crie uma tag nova. Se a causa foi passageira (rede
   durante a instalação, por exemplo), reexecute o workflow da mesma tag: o servidor reinstala tudo.

O mesmo passo 2 serve para voltar de propósito a uma tag antiga. Tags não se movem nem se apagam; o
caminho normal de correção é uma tag nova com o revert.

## Quando algo falha

| Saída do `karu-deploy` | Significa | O que fazer |
|---|---|---|
| `64` | pedido mal formado | só acontece fora do workflow; use `deploy vX.Y.Z <sha de 40 hex>` |
| `65` | tag inexistente, commit diferente do que o workflow verificou, ou commit fora do `main` | confira a tag e o `main`; nunca force |
| `66` | há alterações locais no código do servidor | alguém editou o clone; veja `git status` lá e decida o que fazer com elas |
| `70` | a versão nova falhou (e **continua lá**) ou o que está no ar já estava doente | leia `~/.local/state/karu-deploy/deploy.log` e `journalctl --user -u karu` |
| `75` | outro deploy em andamento | espere terminar e repita |
| `78` | faltam `COFRE` e `URL` na configuração | preencha `~/.config/karu-deploy/config` |

A mudança direta no servidor por ssh (editar código, copiar arquivos) só com autorização explícita
do dono para aquele caso (`AGENTS.md`, seção 7).

## Trocar a chave de deploy

Gere uma chave nova, atualize `DEPLOY_SSH_KEY`, rode o `bootstrap.sh` com a chave pública nova e
**remova do `~/.ssh/authorized_keys` do usuário do Karu a linha antiga** (`karu-github-deploy`). Faça
isso também se suspeitar que a chave vazou: ela só consegue pedir o deploy de uma tag que já
existe no `main`, mas deve ser trocada do mesmo jeito.

## Limites conhecidos

- O Portal é privado: o workflow não o testa de fora. A saúde é conferida pelo servidor
  (`karu doctor` e o Portal respondendo em `URL`).
- Depois de um deploy que falhou, o Karu pode ficar fora do ar até o mantenedor agir.
- O monitor roda no próprio servidor: se o servidor inteiro cair ou perder a rede, nenhum aviso sai.
- Recusas (saídas `64` a `66`, `75` e `78`) não mandam aviso: nada mudou, e o GitHub mostra a falha.
- O ambiente `production` permite que quem criou a tag aprove a própria execução (o projeto tem um
  só mantenedor). A aprovação protege contra uma conta ou um token comprometido, não contra o
  próprio mantenedor.
