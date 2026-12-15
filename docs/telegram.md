# Telegram: criar o seu bot e conectar com Karu

Cada instalação de Karu usa **o próprio bot**. Nunca reaproveite o bot nem o token de outra
instalação: quem tem o token controla o bot.

## 1. Criar o bot no BotFather

1. No Telegram, abra uma conversa com **@BotFather** (confira o selo de verificado).
2. Mande `/newbot`, escolha um nome (aparece na conversa) e um usuário terminado em `bot`.
3. O BotFather responde com o **token**, algo como `123456789:AAE...`. Ele só deve existir na sua
   máquina: não cole em chat, issue, commit ou captura de tela.
4. Opcional: `/setprivacy` não é necessário (Karu só atende conversa privada), e `/setjoingroups`
   → *Disable* impede que alguém adicione o bot a grupos.

## 2. Guardar o token

Na pasta da instalação, rode o comando e cole o token no prompt sem eco.

```sh
.venv/bin/karu telegram configurar --cofre ~/meu-cofre
```

O arquivo fica em `~/.config/karu/telegram.token` com permissão `0600`.
Como alternativa avançada, passe `--token-arquivo` com um arquivo `0600` fora do cofre
ou defina a variável de ambiente `KARU_TELEGRAM_TOKEN`.

## 3. Ligar o bot

```sh
.venv/bin/karu telegram --cofre <pasta do cofre> \
  [--estado <pasta>] \
  [--token-arquivo ~/.config/karu/telegram.token] \
  [--chave-arquivo ~/.config/karu/ia.chave] \
  [--portal-url https://seu.portal]
```

- Usa *long polling*: funciona atrás do roteador de casa, sem porta aberta e sem webhook.
- É um processo separado de `karu servir`; os dois podem rodar ao mesmo tempo, compartilhando o
  mesmo `--estado` (onde ficam sessões, anexos e índice de busca).
- Configurar a IA libera `/pergunta`, `?` e `/conversas continuar`.
- `--portal-url` (ou variável `KARU_PORTAL_URL`) define o link respondido por `/portal`.
- O token nunca aparece em log nem em mensagem de erro.

## 4. Vincular a sua conversa

1. No Portal, abra o menu da sua pessoa → **Telegram** → **Gerar código** (a API é
   `POST /api/v1/telegram/vinculo`). O código tem 8 caracteres, vale **10 minutos** e serve uma vez.
2. Na conversa **privada** com o seu bot, mande `/vincular CÓDIGO`.
3. Para desfazer: `/desvincular` no bot, ou **Desvincular** no Portal.

Quem roda `karu convite <id>` no terminal (a recuperação raiz) também desfaz o vínculo daquela
pessoa. Trocar a senha pelo convite não desfaz.

## 5. Comandos e capturas disponíveis

### Captura, mídia e mensagem recebida (sem IA)

- **Texto ou link solto:** vira nota em `inbox/` (`autor` = pessoa vinculada, `origem: telegram`),
  com a mensagem intacta em `## Nas minhas palavras` e botão **Desfazer**.
- **Áudio e voz:** baixado com limite de tamanho e transcrito localmente via `ffmpeg` +
  `whisper.cpp` (`KARU_WHISPER_BIN` e `KARU_WHISPER_MODEL`). Ruído de silêncio é descartado sem
  sujar o cofre. Sem Whisper configurado, o bot avisa sem falhar. **Só a mensagem de voz do
  Telegram (OGG/Opus, gravada pelo microfone) é transcrita**: MP3, WAV e M4A são recusados com um
  aviso, porque o `ffmpeg` só abre o leitor de OGG (menos superfície para um arquivo malicioso).
- **Foto, documento e PDF:** validado por nome, lista fechada de extensões permitidas, assinatura
  de bytes (executáveis são recusados) e tamanho; o binário vai para `<estado>/anexos/` e nasce uma
  ficha em `fontes/` com a legenda (`caption`) preservada e botão **Desfazer**.
- **Mensagem recebida (encaminhada):** texto, áudio, foto ou documento encaminhado é marcado com o
  rótulo *mensagem recebida* na captura (e texto encaminhado nunca dispara comandos por engano).

### Tarefas, compras e códigos rápidos (sem IA)

- `/tarefa TEXTO` (ou `# TEXTO`): anota usando o mesmo roteamento da tarefa rápida do Portal.
  Aceita datas (`hoje`, `amanhã`, `sexta`, `23/11`, `📅 2026-12-31`), horários naturais (`14h`,
  `14h30`, `14:30`, `às 14:30` → `⏰ HH:MM`) e várias tarefas numa mesma fala/texto (um recibo e
  botão **Desfazer** por tarefa). Com mais de uma data ambígua numa tarefa, nada é gravado.
- `/compra ITEM` (ou `$ ITEM`): anota na lista de compras do cofre.
- `@CAMINHO TEXTO`: prepara uma proposta de anotação em arquivo existente para você aprovar no
  Portal.
- `/hoje` lista as tarefas de hoje; `/hoje N` mostra os próximos N dias (apelidos: `/tarefas`,
  `/afazeres`, `/todo`).
- `/feito N` conclui a tarefa N da última lista (apelidos: `/concluir`, `/check`, `/ok`, `/done`).
- `/apagar` descarta a última captura da sua caixa de entrada (apelidos: `/descartar`, `/desfazer`).

### Consulta, diagnóstico, IA e e-mail

- `/buscar TERMO`: lista até 5 notas; responder com o número do resultado abre a nota.
- `/open TERMO`: abre uma nota pelo termo, caminho ou número da última busca.
- `/status`: mostra a saúde do cofre, espaço livre em disco e se a IA está configurada.
- `/portal`: devolve o link configurado em `--portal-url` / `KARU_PORTAL_URL`.
- `/pergunta TEXTO` ou `? TEXTO` no começo da mensagem: consulta à IA (requer `--chave-arquivo`).
- `/conversas`, `/conversas buscar TEXTO`, `/conversas continuar N`, `/conversas sair`: lista,
  busca e continua conversas com a IA.
- `/email`: recolhe e-mails com a etiqueta `ak3` no Gmail para a `inbox/` (requer as variáveis
  `KARU_GMAIL_USUARIO` e `KARU_GMAIL_SENHA_APP`).
- `/ajuda` e `/start`: lista resumida dos comandos.

## 6. Segurança e cuidados

- Quem não está vinculado recebe apenas a orientação de vínculo; grupos, canais e bots são
  ignorados sem baixar nenhum arquivo.
- Texto com padrão de senha, token, chave ou instrução é recusado em `/tarefa` e `/compra`.
- O botão **Desfazer** só aceita toque da pessoa autora daquela operação, verifica se o arquivo
  continua intacto e leva apenas o identificador opaco do recibo.
- Se o token vazar, use `/revoke` no BotFather e gere outro.
- Karu guarda do Telegram apenas o identificador numérico da conversa (`_karu/telegram.json`),
  nunca o nome de usuário.
