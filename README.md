# Karu 🦜

Segundo cérebro colaborativo para casais, famílias e pequenas equipes — construído sobre um cofre
de notas em Markdown puro.

As notas vivem em arquivos `.md` comuns (compatíveis com Obsidian), sem prisão de formato. Karu
entrega um Portal web leve, busca instantânea (FTS5), painel **A Fazer** (tarefas, compras,
projetos e áreas com adição rápida inteligente), **Caixa de Entrada**, **Mapa de Conexões**,
**Jardinagem**, conversa com IA com teto de custo e integração opcional com Telegram.

## Para quem é

- **Casais e famílias** que querem organizar casa, compras, viagens, projetos e aprendizados no
  mesmo lugar.
- **Pequenas equipes ou grupos de estudo** (até 5 pessoas) que compartilham conhecimento sem
  depender de nuvem proprietária.
- **Uso individual** — nasce pronto para grupo e funciona com a mesma leveza para uma pessoa só.

## Princípios

- **Suas notas são suas:** arquivos Markdown comuns, sincronizáveis com Syncthing.
- **Colaborativo por padrão:** cada pessoa tem seu ambiente (`usuario1/`, `usuario2/`…) e, a partir
  de duas pessoas, existe o ambiente `compartilhado/`. O login identifica quem fez cada alteração e
  barra pessoas de fora; não cria privacidade entre membros do mesmo cofre.
- **Escrita segura:** a IA nunca altera uma nota sem aprovação explícita (exceto captura rápida em
  `inbox/`), nunca toca na seção `## Nas minhas palavras` e toda escrita gera recibo com desfazer.
- **Custo sob controle:** tetos por resposta e por dia antes de cada chamada paga ao modelo.

---

## Sistemas suportados (série 0.1)

| Sistema | Situação na série 0.1 |
| :--- | :--- |
| **Linux** (Ubuntu 26.04, Fedora 45 e Manjaro) | Testado e suportado |
| **Outro Linux com `systemd`** | Deve funcionar seguindo os mesmos passos |
| **Windows** | Nativo não é suportado; apenas via WSL2 (sem garantia oficial nesta versão) |
| **macOS** | Fora da série 0.1 (sem script próprio e sem promessa de versão) |

O que foi e o que ainda não foi testado em máquina real está no [CHANGELOG](CHANGELOG.md).

---

## Requisitos

### Obrigatórios

- **Linux** com `git`
- **Python 3.12** (`>=3.12,<3.13`)
- [`uv`](https://docs.astral.sh/uv/)
- **Node.js 22.12+** com `npm`, para compilar o Portal. Recomendado **22.22.2+**
  para evitar o aviso `EBADENGINE` do jsdom nas versões 22 anteriores.

### Opcionais

- **IA no chat e curadoria:** chave de API compatível com OpenAI (OpenRouter por padrão), guardada
  em arquivo fora do cofre com permissão `0600`.
- **Telegram:** bot próprio criado no `@BotFather`, com token em arquivo `0600` fora do cofre.
- **Transcrição de áudio no Telegram:** `ffmpeg`, binário `whisper-cli` (`whisper.cpp`) e modelo
  GGML local, configurados via `KARU_WHISPER_BIN` e `KARU_WHISPER_MODEL`. Sem eles, o bot avisa
  que a transcrição ainda precisa ser configurada.
- **Leitura em voz alta (TTS):** usa `edge-tts`, um extra opcional (`voz`) que a instalação
  padrão inclui e que consulta o serviço neural pela internet. Com `--sem-voz`, ou sem conexão, o
  Portal usa a voz local do navegador (`speechSynthesis`).
- **Curador automático da inbox:** `KARU_CURADOR=1` exige configurar a IA e o Telegram
  para enviar avisos.
- **Coleta de e-mails (`/email` no Telegram):** variáveis `KARU_GMAIL_USUARIO` e
  `KARU_GMAIL_SENHA_APP` (senha de aplicativo do Gmail para a etiqueta `ak3`).

---

## Preparar o computador

**Ubuntu / Debian**

```bash
sudo apt update && sudo apt install -y git nodejs npm curl build-essential
```

**Fedora**

```bash
sudo dnf install -y git nodejs nodejs-npm curl
```

**Manjaro / Arch**

```bash
sudo pacman -S --needed git nodejs npm curl
```

O `uv.lock` traz wheels da voz neural para Linux x86_64 e aarch64 com Python 3.12. Por isso, nesses
sistemas, **a instalação com voz não precisa de compilador**.

Se o `uv` avisar que precisa compilar uma biblioteca da voz (outra arquitetura ou outra versão do
Python), instale o compilador e rode a instalação de novo, ou use a voz do navegador com
`bash scripts/instalar.sh --sem-voz`:

| Sistema | Compilador |
| :--- | :--- |
| Ubuntu / Debian | `sudo apt install -y build-essential` |
| Fedora | `sudo dnf install -y gcc gcc-c++` |
| Manjaro / Arch | `sudo pacman -S --needed base-devel` |

No Ubuntu e no Debian o `npm` já puxa o compilador (por causa do `node-gyp`). Por isso a linha de
instalação do Ubuntu acima inclui `build-essential` de qualquer forma.

Instale o `uv` com um destes comandos e abra um terminal novo.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
# Alternativa com wget
wget -qO- https://astral.sh/uv/install.sh | sh
```

Instale o Python exigido pelo Karu. O Ubuntu 26.04 vem com Python 3.14 e o Fedora 45, com 3.15.
O instalador avisa se não achar o 3.12.

```bash
uv python install 3.12
node --version
npm --version
```

Confira se o Node atende à versão dos requisitos antes de seguir.

## Instalação em Linux

```bash
git clone https://github.com/karu-live/karu-live.git
cd karu
bash scripts/instalar.sh
```

A instalação padrão inclui voz neural. Para usar apenas a voz do navegador, rode
`bash scripts/instalar.sh --sem-voz` na pasta `karu`.

O Vite pode avisar que gerou arquivos maiores que 500 kB. Se o build terminou com sucesso,
o aviso é informativo.

O script confere Python 3.12 e Node 22.12+, instala apenas as dependências de execução (`--no-dev`)
no ambiente `.venv/` e gera o build do Portal em `portal/dist`.

A partir da pasta da instalação, rode os comandos usando **`.venv/bin/karu ...`** (assim o ambiente
permanece enxuto, sem reinstalar ferramentas de desenvolvimento). Quem vai colaborar no código usa
`bash scripts/instalar.sh --dev` e `uv run`.

## Criar o primeiro cofre (`karu init`)

```bash
.venv/bin/karu init ~/meu-cofre --pessoa usuario1:"Pessoa 1" --pessoa usuario2:"Pessoa 2"
```

Sem `--pessoa`, o comando pergunta quantas pessoas usam o cofre e o nome de cada uma. Isso exige um
terminal: em script, em SSH sem terminal ou em automação, passe sempre `--pessoa`, porque sem
terminal o comando aborta sem criar nada. Cada pessoa
nasce com `areas/`, `notas/`, `projetos/` e `tarefas.md`; com duas ou mais pessoas nasce também
`compartilhado/` (com `tarefas-comuns.md`). `fontes/` e `inbox/` sempre existem.

O comando mostra **uma única vez** um código de convite por pessoa (válido por 7 dias, uso único) e
mostra os comandos para servir o cofre e gerar outro convite com o executável da instalação.

Esqueceu a senha? Gere outro convite (invalida a senha anterior):

```bash
.venv/bin/karu convite usuario1 --cofre ~/meu-cofre
```

### Confirmar o dono para decidir propostas antigas

Se o cofre tiver propostas antigas sem solicitante, confirme quem é o dono e acrescente o
campo `dono` na raiz de `_karu/karu.yaml`, junto de `versao` e `pessoas`.
Use o `id` de uma pessoa ativa da lista. Por exemplo, se a pessoa confirmada tem o
ID `usuario2`:

```yaml
dono: usuario2
```

Enquanto o campo estiver ausente ou apontar para uma pessoa removida, essas propostas
ficam pendentes. A ordem da lista de pessoas não atribui o papel de dono. Cada proposta
com solicitante continua sob responsabilidade de quem a pediu.

## Subir o Portal localmente

> Sem `--rede`, o servidor escuta apenas no próprio computador (`127.0.0.1:8765`).

```bash
.venv/bin/karu servir --cofre ~/meu-cofre
```

Abra `http://127.0.0.1:8765` no navegador, clique em **Primeiro acesso**, informe o identificador e
o código de convite e crie sua senha (10 a 256 caracteres). Se rodar `karu servir` fora da pasta
do repositório, informe `--portal /caminho/para/karu/portal/dist`.

## Experimentar com o casal Ferreira

Na pasta da instalação, copie o cofre fictício para um destino novo e gere o convite de Marta.
Se o Portal do seu cofre já estiver rodando, pare-o com Ctrl+C ou use outra porta com `--porta`.

```bash
cp -r docs/exemplos/personas/casal-ferreira /tmp/exemplo-karu
.venv/bin/karu convite marta --cofre /tmp/exemplo-karu
.venv/bin/karu servir --cofre /tmp/exemplo-karu
```

Entre com o identificador `marta` e use o código que o comando imprimiu. Siga o
[roteiro de exemplo](docs/roteiro-de-exemplo.md). Quando quiser passar para o cofre da sua família,
veja [do exemplo para o seu cofre](docs/migrar-para-o-seu-cofre.md).

## Acesso em rede privada / VPS (Linux)

Siga esta ordem:

1. Crie o cofre com `karu init`, passando `--pessoa` (veja acima). O comando mostra um convite por
   pessoa, uma única vez.
2. Suba o Portal **localmente**, sem `--rede` (`karu servir --cofre ~/meu-cofre`).
3. Faça o **primeiro acesso** de cada pessoa: abra `http://127.0.0.1:8765`, clique em
   **Primeiro acesso**, informe o identificador e o convite e crie a senha.
4. Só então troque para um dos modos de rede abaixo.

Com `--rede`, o Karu **recusa subir** enquanto ninguém tiver senha definida. É uma trava de
segurança: ele não expõe na rede um cofre que ainda tem convites abertos.

Se o Karu roda em **outra máquina** (servidor, VM ou VPS), faça o primeiro acesso por um túnel SSH,
a partir do computador de quem vai usar, e abra `http://127.0.0.1:8765` no navegador desse
computador:

```bash
ssh -N -L 8765:127.0.0.1:8765 usuario@servidor
```

Se a porta 8765 do seu computador já estiver em uso, troque a primeira porta, por exemplo
`-L 8766:127.0.0.1:8765`, e abra `http://127.0.0.1:8766`.

Escolha o modo de rede:

- **Tailscale (recomendado para uso privado):**
  ```bash
  .venv/bin/karu servir --cofre ~/meu-cofre --estado ~/.local/state/karu --rede tailscale
  ```
- **HTTPS com certificado TLS próprio:**
  ```bash
  .venv/bin/karu servir --cofre ~/meu-cofre --estado ~/.local/state/karu \
    --rede https --host seu.dominio --cert /etc/ssl/karu/cert.pem --chave /etc/ssl/karu/chave.pem
  ```

O login usa o IP da conexão TCP e ignora cabeçalhos de proxy reverso, inclusive
`X-Forwarded-For`. Atrás de um proxy, todas as pessoas que chegam pelo mesmo IP do
proxy compartilham o limite de login por IP.

Cada pessoa pode iniciar uma operação protegida por vez e até 30 por minuto.
Use `--pedidos-por-minuto N` para ajustar o teto. O modo `--rede https` inclui HSTS.

### Abrir pelo celular ou por outro computador (Tailscale)

- O celular ou o outro computador precisa estar **na mesma rede Tailscale**, com o aplicativo
  **ligado**. A máquina do Karu precisa ficar ligada.
- Abra `http://<nome-da-maquina>.<sua-tailnet>.ts.net:8765` ou `http://100.x.y.z:8765`, com o IP que
  `tailscale ip -4` mostra na máquina do Karu. Digite o `http://`; sem ele, alguns navegadores
  tentam `https` e falham.
- O navegador pode avisar que o endereço **não é seguro**, porque ele é `http`. É esperado: o
  tráfego já vai cifrado pelo Tailscale. O certificado TLS é só para `--rede https`.
- No Firefox do computador, o nome `*.ts.net` pode não abrir se o **DNS sobre HTTPS** estiver
  ligado, porque o navegador deixa de usar o resolvedor do Tailscale. Use o **IP** ou, em
  **Configurações → Privacidade e segurança → DNS sobre HTTPS**, escolha *Desativado* ou
  *Proteção padrão*. No celular o nome costuma funcionar.

### Serviços `systemd` (usuário)

A partir da pasta da instalação, copie o modelo local e ajuste os caminhos se você instalou
fora de `~/karu` ou usou outro caminho para o cofre.

```bash
mkdir -p ~/.config/systemd/user
cp docs/exemplos/systemd/karu.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now karu.service
systemctl --user status karu.service
```

Para Tailscale, use `karu-tailscale.service` em todos os comandos acima no lugar de `karu.service`.
Ative apenas um dos dois. Para o bot, repita os passos com `karu-telegram.service` após configurá-lo.

Para o servidor local de originais (`karu armazenamento`), use `karu-armazenamento.service` **no
computador onde os arquivos ficam**, e não no servidor do Portal. Ele liga sozinho quando você entra
na sessão; para parar, `systemctl --user stop karu-armazenamento.service`.

Sem o *linger*, o serviço de usuário **só vive enquanto houver uma sessão aberta** e **para quando
a sessão fecha**, inclusive quando a tela de login troca de sessão. Para o Karu subir no boot e
continuar ativo sem ninguém logado (o caso de um servidor), habilite o *linger*:

```bash
loginctl enable-linger "$USER"
```

Logo depois do boot, uma ou duas falhas no log do `karu-tailscale.service` são normais
(`não consegui obter o IP do Tailscale`): o Tailscale ainda não terminou de subir. O
`Restart=on-failure` tenta de novo a cada 5 segundos e resolve sozinho. Para ver o log:

```bash
journalctl --user -u karu-tailscale.service -b
```

## Ligar a IA (opcional)

```bash
.venv/bin/karu ia configurar --cofre ~/meu-cofre
```

O comando pede a chave sem eco, guarda em `~/.config/karu/ia.chave` e faz um teste curto.
Use `--sem-teste` para guardar a chave sem fazer a chamada. Reinicie o Portal e o bot, se estiverem
ativos. O Karu funciona sem IA.

| Provedor | Opções |
| --- | --- |
| OpenRouter | Padrão |
| Outra API compatível com OpenAI | Informe `--url` (HTTPS) e `--modelo` |

Os tetos padrão são US$ 0,15 e 90 s por resposta e US$ 2,00 por dia por instalação.
Se você definiu um `--estado` para servir, use o mesmo caminho na configuração para contabilizar
o teste no mesmo orçamento. Para modelos com preços próprios, passe `--precos-arquivo` também no teste.

Como alternativa avançada, guarde a chave em um arquivo fora do cofre, com permissão `0600`,
e passe `--chave-arquivo CAMINHO`. A ordem é opção explícita, variável `KARU_IA_CHAVE` e arquivo
padrão. Guarde o arquivo em pasta com permissão `0700`.

## Ligar o Telegram (opcional)

Crie o bot no BotFather conforme o [guia do Telegram](docs/telegram.md). Na pasta da instalação,
configure o token e inicie o bot ao lado de `karu servir`.

```bash
.venv/bin/karu telegram configurar --cofre ~/meu-cofre
.venv/bin/karu telegram --cofre ~/meu-cofre
```

No Portal, abra o menu da pessoa, clique em **Telegram** e escolha **Gerar código**.
Como alternativa avançada, passe `--token-arquivo CAMINHO` com as mesmas permissões da chave de IA.
A ordem é opção explícita, variável `KARU_TELEGRAM_TOKEN` e arquivo padrão.

## Atualizar

```bash
cd karu
bash scripts/atualizar.sh
```

O script faz `git pull --ff-only`, reinstala dependências e recompila o Portal. Para manter a
instalação sem voz neural, passe `--sem-voz` também ao atualizar. Se você instalou de um
`.tar.gz`, baixe a versão nova e rode `bash scripts/instalar.sh` na pasta extraída. Ao final, reinicie os serviços `systemd` (se usar) e rode `.venv/bin/karu doctor --cofre <pasta>`.

## Desinstalar

Para remover Karu **mantendo todas as suas notas intactas**:

1. **Antes de apagar a pasta da instalação, confira onde está o seu cofre.** Se você criou o cofre
   dentro da pasta do código (por exemplo `~/karu/meu-cofre`), mova-o primeiro para um lugar
   seguro fora dela:
   ```bash
   mv ~/karu/meu-cofre ~/meu-cofre
   ```
2. Se ativou serviços `systemd`, pare e desative cada unidade instalada. Repita os dois
   primeiros comandos com `karu-tailscale.service` ou `karu-telegram.service` se os instalou.
   Se algum comando de parada falhar, resolva a falha antes de apagar a instalação.

   ```bash
   systemctl --user stop karu.service
   systemctl --user disable karu.service
   systemctl --user is-active karu.service
   systemctl --user is-active karu-tailscale.service
   systemctl --user is-active karu-telegram.service
   ss -ltn 'sport = :8765'
   ```

   Confirme que as unidades instaladas estão inativas e que o `ss` mostra apenas o cabeçalho.
   Se iniciou o Portal ou o bot no terminal, pare com Ctrl+C nesse terminal. Se mudou a porta,
   use a porta configurada no comando `ss`. Depois retire os modelos e recarregue o systemd.

   ```bash
   rm -f ~/.config/systemd/user/{karu,karu-tailscale,karu-telegram,karu-armazenamento}.service
   systemctl --user daemon-reload
   ```
3. Somente depois de confirmar que o cofre **não** está dentro de `~/karu`, remova o código, o
   estado local (sessões, índice de busca, anexos) e os segredos:
   ```bash
   rm -rf ~/karu ~/.local/state/karu ~/.config/karu
   ```
4. **O seu cofre (`~/meu-cofre`) fica preservado** — são arquivos Markdown comuns que continuam
   legíveis em qualquer editor ou no Obsidian.

O `uv`, o Python gerenciado pelo `uv`, o Node.js e os demais pacotes do sistema continuam
instalados. Se nenhum outro programa precisar desse Python, você pode usar
`uv python uninstall 3.12`. Remova os pacotes do sistema pelo gerenciador da sua distribuição
se você também não precisar deles.

## Backup

Karu não agenda backups sozinho. Para guardar cópia segura do seu acervo, copie regularmente:

1. **A pasta do cofre** (ex.: `~/meu-cofre`, incluindo `_karu/` onde ficam cadastro e recibos).
2. **Os anexos em `--estado`** (ex.: `~/.local/state/karu/anexos/`, se usar mídia pelo Telegram).

Exemplo manual com `tar`:

```bash
tar -czf ~/backup-karu-$(date +%F).tar.gz ~/meu-cofre ~/.local/state/karu/anexos
```

Guarde uma cópia fora da máquina (disco externo ou nuvem cifrada). Se quiser que `karu doctor`
acompanhe a cadência da sua rotina própria de backup, veja o formato do registro em
[docs/backup.md](docs/backup.md).

## Originais fora do cofre (`karu armazenamento`)

Para abrir PDFs e outros arquivos guardados numa pasta fora do cofre, rode no computador onde eles
estão `.venv/bin/karu armazenamento <pasta>`. O servidor só lê, escuta só em `127.0.0.1:8787` e atende
os links `armazenamento:<caminho>` das fichas. Detalhes no guia do usuário, seção 10.

## Conferir a saúde da instalação (`karu doctor`)

```bash
.venv/bin/karu doctor --cofre ~/meu-cofre
```

Use `--json` para scripts e `--rede` para testar conectividade TLS (sem enviar segredos).

---

## Documentação e exemplos

- [Guia do usuário](docs/guia-do-usuario.md) — uso diário de A Fazer, Caixa de Entrada, Mapa de
  Conexões, Jardinagem, busca, painel de apoio, conversa e Telegram.
- [Guia de quem colabora](docs/guia-de-quem-colabora.md) — verificação, estrutura do código,
  regras e como propor mudanças.
- [Exemplos de personas e cofres](docs/exemplos/personas/LEIA-ME.md) — três cenários fictícios
  (casal, família e pequena equipe).
- [Glossário](docs/glossario.md), [Telegram](docs/telegram.md), [Backup](docs/backup.md),
  [Dependências](docs/dependencias.md), [CHANGELOG](CHANGELOG.md) e [Segurança](SECURITY.md).

## Licença

MIT — veja [LICENSE](LICENSE).
