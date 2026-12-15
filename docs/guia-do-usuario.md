# Guia do usuário — Karu 🦜

Este guia explica o uso diário do Portal de Karu em linguagem simples. Você não precisa decorar
regras nem comandos para começar: abra uma nota, escreva e deixe o cofre crescer no seu ritmo.

---

## 1. Primeiros passos

1. **Primeiro acesso:** na tela de entrada, clique em **Primeiro acesso**, digite seu identificador
   e o código de convite recebido na instalação, e crie sua senha (10 a 256 caracteres).
2. **Ambientes:** na árvore à esquerda você vê o seu ambiente, os ambientes das outras pessoas e,
   quando há mais de uma pessoa, o ambiente `compartilhado`. Todos podem ler e conectar notas de
   qualquer ambiente; o login apenas registra quem fez cada alteração.
3. **Criar, editar e ouvir notas:**
   - Clique em **`+ Criar`** (na barra lateral) para abrir uma **nota**, **projeto**, **área**,
     **fonte** ou **registro** (diário com data).
   - No editor, digite `[[` para ver sugestões de **wikilinks** de notas existentes e aperte
     **`Ctrl+S`** para salvar. Blocos ```` ```mermaid ```` renderizam diagramas diretamente na
     leitura.
   - Na barra vertical de ações da nota você pode **ouvir em voz alta** (áudio neural com reserva
     local do navegador), **conversar com Karu sobre a nota** (injetando o conteúdo no chat),
     **editar**, **desativar** ou **reativar** (só em projetos e áreas) e **arquivar**.
   - A seção **`## Nas minhas palavras`** é sempre sua: a IA nunca modifica esse trecho.
4. **Guia interno (`Sobre Karu`):** clique na marca no rodapé da barra lateral para abrir o guia
   completo de uso e propósito dentro do próprio Portal.

---

## 2. A Fazer e Tarefa rápida

A tela **A Fazer** (no topo da barra lateral) reúne todas as pendências lidas direto das suas notas
em Markdown, divididas em quatro atividades:

- **Tarefas:** mostra *Para Hoje*, *Atrasadas*, *Rapidinhas* (tarefas avulsas sem data) e
  *Próximos 14 Dias*.
- **Compras:** mostra o arquivo `compartilhado/compras.md`, igual para todas as pessoas. Cada item
  traz quem pediu e por onde veio o pedido, por exemplo `Leite (pedido por Ana, via Telegram)`.
  Tarefas de todos ficam em `compartilhado/tarefas-comuns.md`; as de cada pessoa, no ambiente dela.
- **Projetos** lista todos os projetos ativos, com ou sem tarefas abertas, e avisa quando o prazo
  do projeto venceu.
- **Áreas** lista todas as áreas ativas, com ou sem tarefas abertas.

As duas abas incluem tarefas abertas de qualquer data e permitem abrir a nota pelo título do bloco.
Projetos e áreas concluídos, arquivados, pausados ou inativos ficam fora dessas abas. Cada projeto
ou área mostra no máximo as **5 primeiras tarefas**; para ver o resto, use o link para abrir a nota.

### Projeto ativo, inativo e arquivado

- **Ativo** (ou sem `status`): manda as tarefas abertas para o A Fazer.
- **Inativo:** o projeto ou a área continua no lugar e na árvore lateral, com aparência mais clara,
  a marca `inativo` e no fim da lista, mas não manda tarefas para o A Fazer. Use o botão
  **desativar** (⏸️) na barra de ações da nota; o botão **reativar** (▶️) o traz de volta. O aviso
  que aparece depois tem a opção de desfazer.
- **Arquivado:** já fica inativo, sem precisar desativar antes. O arquivo vai para a pasta
  `arquivo/` do mesmo ambiente, dentro da pasta do mesmo tipo: um projeto de `<ambiente>/projetos/`
  vai para `arquivo/<ambiente>/projetos/` e uma área, para `arquivo/<ambiente>/areas/`. Notas
  comuns vão para `arquivo/<ambiente>/notas-arquivadas/`.

### Adicionar tarefas rapidamente

Você pode anotar tarefas pela **barra fixa no topo de A Fazer** ou pela aba **Tarefa rápida** do
painel de apoio (`?`):

- **Destino `Auto` (padrão):** sem precisar escolher pasta, Karu encaminha compras para
  `compartilhado/compras.md`, reconhece `@tags` de projetos/áreas (com autocompletar ao digitar `@`), combina
  `palavras_chave:` das fichas ativas e organiza o restante no ambiente escolhido.
- **Datas e horários naturais:** escreva `amanhã`, `sexta`, `23/11`, `📅 2026-12-31` e horários como
  `14h`, `14h30`, `14:30` ou `às 14:30` (que viram `⏰ HH:MM`).
- **Várias tarefas numa mesma fala/texto:** você pode escrever várias ações de uma vez (ex.:
  `comprar leite, ligar para o médico 14h e pagar a conta amanhã`) ou colar várias linhas — cada
  item é roteado e gera o próprio recibo para desfazer. Na dúvida, o texto fica como uma única
  tarefa e nada é perdido.

Em **Tarefas**, **Projetos** e **Áreas**, use os botões de **Ambiente** à direita para alternar
entre cada pessoa, **Compartilhado** ou **Todos**. Marcar uma caixinha grava direto na nota e
oferece **Desfazer** no aviso que aparece embaixo.

---

## 3. Caixa de Entrada (Inbox)

Capturas enviadas pelo Telegram ou criadas na `inbox/` aparecem na tela **Caixa de Entrada**:

- Você pode **visualizar**, **editar** ou **descartar** uma captura diretamente.
- Clique em **Destilar Caixa de Entrada com Karu AI** para gerar propostas de organização (nota,
  projeto, área ou tarefa).
- Antes de aprovar, você pode editar diretamente o destino e o conteúdo proposto (mantendo
  `## Nas minhas palavras` preservada) ou recusar. Toda aprovação tem **Desfazer**.

---

## 4. Mapa de Conexões e Reconciliar Vínculos

- **Mapa de Conexões:** mostra visualmente como as notas se ligam por `[[wikilinks]]`. Passe o
  mouse para destacar vizinhos, clique para abrir a nota, arraste para mover e use `+`, `−` e `⟲`
  no canto superior direito para aproximar, afastar ou centralizar. O botão **Atualizar** (no topo
  da lateral) recarrega a árvore e o mapa.
- **Reconciliar Vínculos:** lista notas que apontam para áreas ou projetos ativos por
  `[[wikilinks]]`, mas ainda não estão listadas na seção canônica de volta. Você decide o que
  adicionar (um item ou todos) ou descartar, podendo consultar e restaurar descartados quando
  quiser.

---

## 5. Busca e filtro da árvore

O Portal tem duas caixas diferentes — cada uma resolve um problema:

- **Pesquisar notas (lupa no topo — atalho `/` ou `Ctrl+K`):** procura **dentro do texto** de todas
  as notas, projetos, áreas e fontes, ignorando acentos e maiúsculas, com filtro por ambiente e tipo.
- **Arquivo (funil no topo da barra lateral):** filtra instantaneamente a árvore à esquerda pelo
  **nome do arquivo ou pasta**, sem sair do lugar.

---

## 6. Painel de apoio (`?`)

Ao lado do botão de enviar na barra inferior existe o botão redondo **`?`**. Ele abre um painel de
apoio sem tirar a nota atual da tela (aperte **`Esc`** ou clique em **`?`** novamente para fechar):

- **Ajuda:** resumo rápido do que cada tela e botão faz.
- **Atalhos:** lista dos atalhos de teclado disponíveis no Portal.
- **Recentes:** até 10 últimas notas abertas nesta sessão do navegador (guardadas só na memória,
  nunca no cofre).
- **Tarefa rápida:** o mesmo formulário inteligente de **A Fazer** (`Auto`, `@tags`, datas,
  horários e várias tarefas), sem sair da nota que você está lendo.
- **Sair:** encerra sua sessão com segurança.

---

## 7. Conversa com Karu e códigos rápidos

Escreva na barra inferior para perguntar sobre suas notas, pedir resumos ou organizar ideias.

- **Propostas com aprovação:** quando Karu sugerir alterar uma nota ou criar um novo projeto
  (`propor_projeto`), aparece um **cartão de proposta** mostrando exatamente o que muda — só quem
  pediu pode aprovar ou recusar, e toda mudança aplicada pode ser desfeita.
- **Histórico de conversas:** você pode **buscar** conversas por texto, **renomear**, **arquivar**
  e **restaurar** conversas arquivadas.
- **Códigos rápidos no começo da mensagem:**
  - `# TEXTO` anota uma tarefa rápida (sem chamar IA).
  - `$ ITEM` anota na lista de compras (sem chamar IA).
  - `@CAMINHO TEXTO` propõe uma anotação em um arquivo existente (aguarda aprovação).

---

## 8. Telegram (opcional)

No menu da pessoa (canto superior direito), clique em **Telegram**:

1. Clique em **Gerar código**.
2. Envie `/vincular CÓDIGO` para o seu bot no Telegram.
3. Para soltar o vínculo depois, use `/desvincular` no bot ou **Desvincular** no Portal.

O que o bot entende:

- **Texto ou link solto:** guarda na sua `inbox/` (com botão **Desfazer**).
- **Áudio/voz, foto, documento ou PDF:** mensagens de voz do Telegram (as gravadas pelo microfone;
  MP3, WAV e M4A não são aceitos) são transcritas localmente (quando `whisper.cpp` +
  `ffmpeg` estão configurados) e gravadas na `inbox/`; fotos, documentos e PDFs são salvos nos
  anexos com ficha em `fontes/` (a legenda vira texto da ficha).
- **Mensagem recebida (encaminhada):** texto, áudio ou documento encaminhado é marcado como
  *mensagem recebida* na captura.
- **Tarefas e compras:** `/tarefa TEXTO` (aceita datas, horários naturais e várias tarefas numa
  fala), `/compra ITEM`, além dos atalhos `#`, `$` e `@`.
- **Dia a dia:** `/hoje` (hoje) ou `/hoje N` (próximos N dias), `/feito N` (conclui o item N da
  última lista) e `/apagar` (descarta a última captura da inbox).
- **Busca e leitura:** `/buscar TERMO` (mande o número do resultado para abrir), `/open TERMO`,
  `/status` e `/portal`.
- **IA e e-mail:** `/pergunta TEXTO` ou `? TEXTO` no início da mensagem para consultar a IA,
  `/conversas` para retomar conversas e `/email` para recolher e-mails com a etiqueta `ak3` no
  Gmail (quando configurado).

Veja a configuração completa em [docs/telegram.md](telegram.md).

---

## 9. Importação externa de acervos

A importação em lote de pastas de documentos (`.pdf`, `.docx`, `.md`, `.txt`, imagens, áudios e
vídeos) fica fora do Portal, via script de terminal, sem alterar os arquivos originais:

```bash
# Simule primeiro sem copiar nem gravar nada:
.venv/bin/python scripts/importar_documentos.py /caminho/dos/documentos \
  --cofre /caminho/do/cofre --ambiente usuario1 --dry-run

# Importe para o storage externo e gere as fichas em fontes/:
.venv/bin/python scripts/importar_documentos.py /caminho/dos/documentos \
  --cofre /caminho/do/cofre --ambiente usuario1
```

---

## 10. Originais guardados fora do cofre

Se você guarda PDFs e outros arquivos grandes numa pasta fora do cofre, as fichas em `fontes/` podem
apontar para eles com links no formato `[nome](armazenamento:pasta/arquivo.pdf)`. O caminho é relativo
à pasta dos originais.

Como o Portal pode estar num servidor e os arquivos no seu computador, rode neste computador:

```bash
.venv/bin/karu armazenamento ~/minha-pasta-de-originais
```

O servidor escuta só em `127.0.0.1:8787` e só lê. Ele recusa arquivos ocultos e caminhos fora da
pasta, e só segue link simbólico quando o destino também está dentro da pasta dos originais. HTML e
SVG sempre baixam, nunca executam. Arquivos muito grandes ainda não suportam avanço parcial (Range).

**No Portal.** Clicar num link de original abre a pasta ou o arquivo dentro da área de leitura, no
estilo do Karu. Quem entrega o conteúdo é o seu computador; o Portal só o exibe num quadro e nunca lê
o que há nele. Se o servidor não responder (desligado, ou você está no celular ou em outro
computador), aparece um aviso dizendo que o arquivo está no seu computador, não no servidor.

**Portal em outro endereço.** Se o Portal não roda no próprio computador (por exemplo, numa VPS),
diga ao servidor qual Portal pode exibi-lo. Sem isso, nenhum site pode:

```bash
.venv/bin/karu armazenamento ~/minha-pasta-de-originais --portal http://nome-do-seu-portal
```

Para não precisar ligar o servidor à mão, instale-o como serviço de usuário no computador dos
arquivos (`docs/exemplos/systemd/karu-armazenamento.service`). Se o Portal já conseguiu falar com o
servidor neste navegador e depois ele não responde, o aviso diz que o servidor está desligado e como
ligar. Em um navegador que nunca falou com ele (o celular, por exemplo), o aviso diz que o arquivo
está no computador.

Arquivos abertos dentro da lista vão para uma nova aba. A porta `8787` é fixa no Portal.

## 11. Diagnóstico e recuperação de senha

- **Algo parece fora do lugar?** No terminal, rode `.venv/bin/karu doctor --cofre <pasta>` para
  conferir permissões, índice de busca, Portal, IA, Telegram e o [registro de backup](backup.md)
  sem alterar nenhum arquivo. O cofre não precisa de Git.
- **Esqueceu a senha?** Quem administra o cofre gera um novo convite com
  `.venv/bin/karu convite <identificador> --cofre <pasta>` (isso invalida a senha anterior e libera
  um novo primeiro acesso).
