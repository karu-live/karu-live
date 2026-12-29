# Changelog

Todas as mudanças relevantes de Karu serão registradas neste arquivo.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o versionamento segue
[Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [0.1.7] — 2026-12-29

Os diagramas Mermaid voltam a aparecer no Portal e os blocos de código respeitam o tamanho da cerca.

### Corrigido

- **Diagramas Mermaid voltam a aparecer:** o Mermaid 12 escreve `<br>` nos rótulos, e o Portal
  lia o desenho como XML estrito e o recusava, mostrando só o código. Agora o desenho é lido como
  HTML, com uma limpeza extra de script, quadro e atributos de evento. Quando o desenho falha, o
  motivo vai para o console do navegador.
- **Bloco de código com mais de três crases:** o Portal fechava o bloco na primeira linha com
  crases, mesmo mais curta ou com texto depois (` ```mermaid `). Agora só fecha com ao menos as
  mesmas crases e nada mais na linha. Notas que o curador cercou com quatro crases mostram o
  conteúdo de dentro como código inteiro, sem quebrar no primeiro bloco interno.

## [0.1.6] — 2026-12-26

As fontes aparecem no Portal e o Karu passa a enxergar o que entrou por último.

### Adicionado

- **Fontes visíveis no Portal:** a lateral ganhou a entrada **Fontes**, com as fichas de documentos,
  links e arquivos guardados (inclusive os enviados pelo Telegram), da mais nova para a mais antiga,
  com data, origem e link para a ficha. Na ficha, o link **Abrir arquivo** abre o anexo.
- **Resultados de fonte na busca abrem:** saiu o selo "Em breve" e o resultado desabilitado.
- **O Karu enxerga o que entrou por último:** ferramenta nova `recentes` (por data de criação,
  `origem`, ambiente e `desde`), `listar` com data de criação e origem e com `ordem` = `recentes`
  (a caixa de entrada também), e rota `GET /api/v1/recentes`.

### Alterado

- **A busca acha pela origem e pela data:** `criado` e `origem` do cabeçalho passam a ser pesquisáveis
  ("telegram", "2026-12-14"). Os demais campos do cabeçalho continuam fora da busca. O índice é
  recriado sozinho na primeira busca depois da atualização (a pontuação dos resultados muda um pouco).
- **O Karu não afirma ausência:** as instruções pedem "não encontrei" com o que foi consultado,
  conferência em `recentes` antes de dizer que algo não chegou e nada de caminhos inventados.

## [0.1.5] — 2026-12-16

Destilação com resumo de verdade e o texto certo ao arquivar projeto ou área.

### Corrigido

- **Arquivar projeto ou área:** o texto do botão 🗑️, a pergunta de confirmação e o aviso final falavam
  de "nota". Agora dizem "projeto" ou "área", mostram a pasta de destino (`arquivo/<ambiente>/projetos/`
  ou `areas/`) e lembram que ⏸️ só pausa. Notas comuns ficam como estavam.
- **Destilação da Caixa de Entrada:** o `## Complemento da IA` agora traz um resumo com as ideias
  centrais em negrito, no lugar de "aguardando curadoria" ou "aguardando revisão". A triagem lê até
  30 mil caracteres da captura (antes, 5 mil). Um complemento já escrito não é substituído.
- **Texto seu sem a seção:** uma captura escrita por você sem `## Nas minhas palavras` passa a entrar
  nessa seção, em vez de ir inteira para um bloco de código no complemento. Texto de terceiros ou da
  IA continua isolado. Se o texto tiver títulos próprios, o que vem a partir do primeiro fica como
  foi escrito, fora da seção.

## [0.1.4] — 2026-12-15

Ferramentas de fora no `karu doctor`, texto de nota mais seguro para a IA, áudio só em OGG e reinício controlado do servidor.

### Adicionado

- **Guia de migração** (`docs/migrar-para-o-seu-cofre.md`): do cofre de exemplo ao cofre da família,
  com o importador de documentos (simulação, importação e repetição).
- **`karu doctor`:** nova área "As ferramentas de fora" mostra o `ffmpeg` e o `whisper.cpp`, e avisa
  quando o `ffmpeg` está abaixo do recomendado (7.0). Sem eles é só informação, não alarme.
- **Documento de dependências** (`docs/dependencias.md`): tudo que o Karu usa fora do código, para
  que serve e a versão testada.
- **Cobertura dos testes:** a verificação passa a medir quanto do código os testes percorrem
  (Python 91% e Portal 91,7% das linhas na primeira medição) e falha se cair abaixo de 88%.

### Alterado

- **Áudio do Telegram:** só a mensagem de voz (OGG/Opus) é transcrita. MP3, WAV e M4A são recusados
  com um aviso, e o `ffmpeg` abre só o leitor de OGG (`-f ogg`). O formato vem do conteúdo do
  arquivo, não do tipo que o remetente declara.
- **Bot do Telegram (exemplo de unidade `systemd`):** opções de endurecimento que valem em serviço
  de usuário (`NoNewPrivileges`, filtro de chamadas do sistema e outras).
- **Servidor:** reinício controlado (`deploy/servidor/karu-reinicio`): no domingo às 21:00 (São
  Paulo) o servidor reinicia sozinho, com aviso no Telegram, só quando o sistema pediu reinício e
  não há deploy rodando. O `bootstrap.sh` instala, e o timer é ligado à mão (veja `docs/deploy.md`).
- **Dependabot:** as atualizações de versão chegam agrupadas, um PR por semana para cada parte
  (Python, Portal e ações do GitHub). Os alertas de segurança seguem separados.
- **Instalação:** o `scripts/instalar.sh` avisa quando o Node.js está entre 22.12 e 22.22.1
  (funciona, mas o recomendado é 22.22.2 ou mais novo) e segue com a instalação.
- **README:** a linha do macOS deixa de prometer uma versão para o script próprio.
- **`.gitignore`:** a pasta `.obsidian/` (criada ao abrir o clone no Obsidian) não entra mais no Git.

### Corrigido

- **IA, textos "armadilha":** uma nota não consegue mais fechar nem imitar o marcador que separa
  "dado" de "instrução" escrevendo-o com espaço, maiúsculas, caracteres invisíveis ou sinais de
  largura total. Antes só a forma exata era barrada. Letras de outro alfabeto parecidas com as
  latinas ainda não são tratadas.

## [0.1.3] — 2026-12-15

Projeto e área ativos ou inativos, e arquivar para a pasta do tipo.

### Adicionado

- **Projeto e área ativos ou inativos:** um botão na nota (⏸️ desativar, ▶️ reativar) grava
  `status: inativo` ou `status: ativo` no cabeçalho, com recibo e opção de desfazer. Projeto ou área
  inativo não manda tarefas para o A Fazer.
- **Lateral:** projetos e áreas inativos aparecem mais claros, com a marca `inativo` e no fim da
  lista.
- **A Fazer:** cada projeto ou área mostra no máximo as 5 primeiras tarefas, com um link para ver o
  resto na nota.

### Alterado

- **Arquivar projeto ou área:** o arquivo agora vai para `arquivo/<ambiente>/projetos/` ou
  `arquivo/<ambiente>/areas/`, em vez de `notas-arquivadas/`. Notas comuns continuam em
  `notas-arquivadas/`.

### Corrigido

- **A Fazer:** projeto ou área com `status: inativo` (o valor que a v1 usava) ainda mandava tarefas
  para o A Fazer; agora fica de fora, como os concluídos, pausados e arquivados.

- **Deploy:** a conferência da tag no `deploy.yml` terminava verde mesmo quando recusava a tag
  (por exemplo `0.1.1`, sem o `v`), porque o erro sumia atrás do `tee`. Agora o job falha.

## [0.1.2] — 2026-12-11

Primeira versão com o deploy sem volta automática: quem decide voltar é o mantenedor.

### Adicionado

- **Avisos pelo Telegram:** `karu-alerta` avisa quando um deploy falha e, a cada 5 minutos, quando um
  serviço do Karu ou o Portal param de responder, e de novo quando voltam.

### Alterado

- **Deploy sem volta automática (ADR 014):** se uma versão falhar, o servidor fica onde parou e
  avisa; voltar é pedir, no GitHub, o deploy da última versão boa. No servidor, vale depois de
  reinstalar as ferramentas com o `bootstrap.sh`.

### Corrigido

- **README:** o quadro de sistemas suportados falava só da 0.1.0; passa a falar da série 0.1.

## [0.1.1] — 2026-12-09

Primeira versão publicada por tag, pelo novo caminho de deploy (ADR 014).

### Adicionado

- **Deploy por tag aprovada no GitHub (ADR 014):** uma tag `vX.Y.Z` no `main` dispara o workflow
  `deploy.yml`, que confere a tag e o CI, espera a aprovação no ambiente `production` e pede o
  deploy ao servidor por ssh com uma chave que só consegue rodar o comando de deploy. No servidor,
  `karu-deploy` instala, reinicia, confere a saúde e **volta ao commit anterior se algo falhar**.
  O `deploy/servidor/bootstrap.sh` instala as peças conferindo o hash, e `docs/deploy.md` tem o
  passo a passo, da preparação à volta atrás.

### Alterado

- **Compras:** passam a viver num único arquivo, `compartilhado/compras.md`, que a tela A Fazer lê
  como bloco próprio, igual para todas as pessoas. Cada item registra **quem pediu e por onde**
  (`Leite (pedido por Ana, via Telegram)`), no Portal, no Telegram, na conversa e na curadoria.
- A curadoria da Caixa de Entrada passa a pensar em *pessoas + ambiente compartilhado* e distingue
  compras (`compras.md`), tarefas comuns (`tarefas-comuns.md`) e tarefas da pessoa.
- Tags `@casa`, `@familia`, `@lar` mandam a tarefa para as tarefas comuns; `@mercado` e `@compras`,
  para as compras.

### Removido

- Todo o vocabulário de "casa": `lembretes_casa.md`, `Lista de compras.md`, as seções
  "Casa & Família" e "Compras & Mercado" e a leitura de compras em ambientes pessoais.
  Cofres que usam esses arquivos devem mover os itens para `compartilhado/compras.md` e
  `compartilhado/tarefas-comuns.md`.

### Dependências

- Portal: TypeScript 5.9 → 7.0, mermaid 11 → 12 (zera os avisos do `npm audit`), vite 8.4 e
  vitest 5.1. `@types/node` fica na faixa 22 (o Node mínimo do projeto) e o Dependabot não propõe
  mais saltos de versão maior dele.
- Python: fastapi 0.165, uvicorn 0.55, pyyaml 6.0.4, edge-tts 7.4 e, só para desenvolvimento,
  httpx 0.29 e ruff 0.17.6.
- CI: `setup-uv` 10.4 e `setup-node` 7.2.

### Corrigido

- Dois testes intermitentes deixavam o `scripts/verificar.sh` vermelho ao acaso: o fluxo real de
  vínculos do Portal (cliques descartados enquanto a tela ainda terminava a operação anterior) e a
  rota que sai durante a compactação da conversa (dependia de um relógio fixo).
- O ADR 005 passa a dizer o que acontece de fato: os recibos de escrita ficam na máquina que
  escreveu, porque `_karu/` não é sincronizado.

## [0.1.0] — 2026-12-06

Primeira versão pública de Karu (Linux).

### Alterado

- **A Fazer:** as abas Projetos e Áreas mostram todos os itens ativos, inclusive sem tarefas
  abertas, e incluem as pendências de qualquer data.
- A análise da destilação enviava o índice inteiro do cofre e falhava em cofres de algumas centenas
  de notas ("Divida o lote"); agora envia só projetos e áreas como destinos.
- O público-alvo passa a ser de casais, famílias e grupos de **até 5 pessoas** (era "2 a 15").
- O relatório da Jardinagem passa a ser uma nota comum em `<ambiente>/notas/relatorio-jardinagem.md`
  (antes ia para `_sistema/`), e o curador da Caixa de Entrada deixa de ler `_sistema/index.md`.
- O material interno de coordenação saiu do repositório (relatórios de pacote, escopo interno,
  sondas de auditoria e o script de exportação).

### Adicionado

- **Cofre em Markdown colaborativo (`karu init`, `karu convite`):** criação de ambientes por
  pessoa e `compartilhado/`, frontmatter padronizado com 5 campos, nomes portáveis em ASCII
  minúsculo com hífen, escrita atômica com trava, proteção byte a byte da seção
  `## Nas minhas palavras` e recibos com desfazer em `_karu/recibos/`.
- **Autenticação por pessoa:** cadastro por convite de uso único (7 dias), hash Argon2, sessões
  HTTP-only e acesso local (`127.0.0.1`), via Tailscale (`--rede tailscale`) ou HTTPS próprio
  (`--rede https`).
- **Portal web leve (TypeScript puro + Vite, sem framework):**
  - **A Fazer:** tarefas de hoje, atrasadas, rapidinhas, compras, projetos (com prazos vencidos),
    áreas, próximos 14 dias e barra de tarefa rápida com destino `Auto`, `@tags`, datas e horários
    naturais (`⏰ HH:MM`) e extração de várias tarefas numa mesma fala/texto.
  - **Leitura e edição de notas:** templates de `nota`, `projeto`, `área`, `fonte` e `registro`
    (diário), autocomplete de `[[wikilinks]]`, diagramas Mermaid, arquivamento com desfazer,
    leitura em voz alta (TTS neural com reserva local do navegador) e injeção de nota na conversa.
  - **Caixa de Entrada (Inbox):** listagem, edição, descarte, curadoria e refino com aprovação.
  - **Mapa de Conexões e Jardinagem:** grafo interativo Canvas 2D, reconciliação de vínculos de
    volta, detecção de notas órfãs, links quebrados, apelidos repetidos e enriquecimento sob
    escolha.
  - **Busca instantânea (FTS5):** pesquisa textual com filtros por ambiente e tipo (`/`, `Ctrl+K`)
    e filtro rápido na árvore de arquivos.
  - **Conversa com IA e teto de custo:** streaming SSE, histórico com busca, renomear, arquivar e
    restaurar, códigos rápidos (`#`, `$`, `@`), propostas com aprovação explícita (incluindo
    `propor_projeto`) e orçamento compartilhado por resposta e por dia.
  - **Painel de apoio (`?`) e guia interno (`Sobre Karu`):** ajuda, atalhos, recentes e tarefa
    rápida sem sair da nota atual.
- **Bot do Telegram opcional (`karu telegram`):** vínculo por código temporário gerado no Portal,
  captura de texto/link, áudio/voz com transcrição local (`whisper.cpp` + `ffmpeg`), foto,
  documento e PDF com ficha em `fontes/`, marcação de mensagem recebida, `/hoje`, `/hoje N`,
  `/feito N`, `/tarefa`, `/compra`, `/apagar`, `/buscar` + abertura por número, `/open`,
  `/status`, `/portal`, `/email`, `/pergunta`/`?`, `/conversas` e botão inline **Desfazer**.
- **Diagnóstico (`karu doctor`):** checagem somente leitura de permissões, cofre, estado, busca,
  Portal, IA, Telegram e registro de backup.
- **Distribuição em Linux:** `scripts/instalar.sh`, `scripts/atualizar.sh`,
  modelos `systemd` de usuário, 3 cofres de personas fictícias e
  importador externo de documentos (`scripts/importar_documentos.py`).
- `karu armazenamento PASTA`: servidor local, só de leitura, para os originais guardados fora do
  cofre. O Portal troca links `armazenamento:<caminho>` por `http://127.0.0.1:8787/<caminho>`.
  Pastas viram uma lista navegável; links simbólicos só valem se o destino fica dentro da pasta.
  Não testado: arquivos muito grandes (sem Range) e uso fora do Linux.
- Links de original abrem dentro da área de leitura do Portal (`#/originais/...`), com a lista de
  pastas no estilo do Karu, exibida num quadro servido pelo computador de quem navega. A opção
  `--portal` diz qual Portal pode exibir o quadro; sem ela, nenhum. Sem o servidor local, o Portal
  avisa que o arquivo está no computador do usuário. A CSP do Portal passou a liberar
  `connect-src` e `frame-src` só para `127.0.0.1:8787` e `localhost:8787` (ADR 013).
  O Portal lembra, só no navegador, que já falou com o servidor local: se depois ele não responde,
  o aviso diz que está desligado. Modelo de serviço em `docs/exemplos/systemd/karu-armazenamento.service`.
  Não testado: Safari e Firefox, e as regras de acesso à rede local do Chrome com o Portal em
  endereço privado ou público.
- ADRs recomeçados do zero (`docs/adr/001` a `013`), para leitor externo; `AGENTS.md` enxuto;
  `CODE_OF_CONDUCT.md`.
- `CONTRIBUTING.md` e modelos de PR e de issue em `.github/`.
- Guarda de material interno em `scripts/verificar.sh` (`scripts/guarda_material_interno.sh`):
  barra pasta `interno/`, relatórios internos e caminhos de máquina nos arquivos versionados.

### Testado em máquina real

Instalação limpa a partir do pacote da versão, em máquinas virtuais:

- **Ubuntu 26.04 e Fedora 45** (SELinux ativo): instalação com a voz neural, criação do cofre,
  Portal como serviço `systemd` de usuário com reinício automático depois de `kill -9`, e subida
  no boot **sem sessão aberta** com `loginctl enable-linger`.
- **Fedora 45 sem compilador:** a instalação com a voz neural fecha sem `gcc`, porque o `uv.lock`
  traz wheels da voz.
- **Acesso pelo Tailscale** (`--rede tailscale`) a partir de um computador e de um celular, com o
  servidor escutando só no IP da rede privada.
- **Telegram** (Ubuntu): configurar, serviço, vínculo por código e captura na inbox.
- **IA real e controle de custo** (Fedora): configurar, conversar pelo Portal e conferir o gasto
  do dia.

### Ainda não testado em máquina real

- Instalação a partir de um `git clone` do repositório público e `scripts/atualizar.sh` numa cópia
  com `.git`.
- Desinstalação seguindo o README da versão final.
- Telegram no Fedora e IA no Ubuntu (o código é o mesmo nos dois sistemas).
- Manjaro e outras distribuições na versão final.
- `--rede https` com certificado próprio.
- Transcrição de áudio no Telegram (`whisper.cpp`) e coleta de e-mails (`/email`).
