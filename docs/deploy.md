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
servidor: karu-deploy            (instala, reinicia, confere a saúde; volta se falhar)
```

## O que existe

| Onde | Peça | Para quê |
|---|---|---|
| GitHub | `.github/workflows/deploy.yml` | confere a tag, espera a aprovação, pede o deploy |
| GitHub | ambiente `production` | guarda a chave ssh e os dados do servidor; só aceita `main` e `v*` |
| Servidor | `/usr/local/bin/karu-deploy-entry` | comando forçado da chave: só aceita `deploy vX.Y.Z <sha>` e `status` |
| Servidor | `/usr/local/bin/karu-deploy` | aplica a tag, confere a saúde e volta ao commit anterior se falhar |
| Servidor | `~/.config/karu-deploy/config` | `COFRE` e `URL` (linhas `CHAVE=valor`, nunca executadas) |
| Repositório | `deploy/servidor/bootstrap.sh` | instala as duas peças do servidor e autoriza a chave |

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

## Voltar atrás

- **Se o deploy falhou**, o servidor já voltou sozinho ao commit anterior (resumo com
  `DEPLOY_FALHOU_E_VOLTOU`). Leia o log, corrija por PR e crie uma tag nova.
- **Para voltar de propósito** a uma tag antiga: **Actions › Deploy › Run workflow**, informe a tag
  antiga e aprove da mesma forma. A tag precisa estar no `main`, o que vale para qualquer tag
  publicada. Tags não se movem nem se apagam; o caminho normal de correção é uma tag nova com o
  revert.

## Quando algo falha

| Saída do `karu-deploy` | Significa | O que fazer |
|---|---|---|
| `64` | pedido mal formado | só acontece fora do workflow; use `deploy vX.Y.Z <sha de 40 hex>` |
| `65` | tag inexistente, commit diferente do que o workflow verificou, ou commit fora do `main` | confira a tag e o `main`; nunca force |
| `66` | há alterações locais no código do servidor | alguém editou o clone; veja `git status` lá e decida o que fazer com elas |
| `70` | a versão nova falhou na saúde (e voltou) ou o que está no ar já estava doente | leia `~/.local/state/karu-deploy/deploy.log` e `journalctl --user -u karu` |
| `71` | falhou e **a volta também falhou** | o Karu pode estar fora do ar: intervenção manual no servidor, com autorização do dono |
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
- Não há aviso por Telegram; o resultado fica na execução do GitHub, que avisa por e-mail quando
  falha.
- O ambiente `production` permite que quem criou a tag aprove a própria execução (o projeto tem um
  só mantenedor). A aprovação protege contra uma conta ou um token comprometido, não contra o
  próprio mantenedor.
