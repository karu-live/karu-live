# Aprenda Karu com um cofre de exemplo

Este roteiro leva você, passo a passo, por um cofre de exemplo já preenchido. Em cerca de 40 minutos
você usa as principais telas de Karu em dados que não são seus, sem medo de errar. Depois, instala o
seu cofre e começa de verdade.

**Todo o conteúdo é fictício.** Pessoas, empresas, cidade, tarefas e datas foram inventadas para este
roteiro.

---

## 1. Escolha um cofre

Há dois cofres de exemplo em `docs/exemplos/personas/`. Escolha o que se parece mais com a sua vida:

| Cofre | Quem são | Bom para quem |
|---|---|---|
| `casal-ferreira` | **Marta** (professora de biologia, aquarela e horta) e **Renato** (engenheiro civil, violão e corrida), um casal reformando a cozinha | vive em casal ou divide a casa e quer ver pessoas e espaço compartilhado juntos |
| `solo-davi` | **Davi** (back-end e devops, laboratório em casa, certificação de nuvem e xadrez) | usa Karu sozinho, para estudo, trabalho e hobbies |

Os dois têm cerca de 40 a 70 arquivos. É um acervo pequeno perto de um cofre de verdade, mas basta
para a busca, o mapa e as tarefas mostrarem o que fazem.

**Data de referência.** O cofre foi escrito como se hoje fosse **1º de dezembro de 2026**. Karu usa
o relógio do seu computador. Se hoje for outro dia, o que aparece como *Atrasadas* e *Próximos 14
dias* em **A Fazer** muda. Isso não atrapalha o roteiro: onde ele fala de tarefa vencida, qualquer
tarefa com data passada serve.

## 2. Abra o cofre de exemplo

Trabalhe numa **cópia**, para o exemplo não sujar o repositório nem se misturar com o seu cofre.
Na pasta onde Karu foi instalado:

```bash
cp -r docs/exemplos/personas/casal-ferreira /tmp/exemplo-karu
.venv/bin/karu convite marta --cofre /tmp/exemplo-karu
.venv/bin/karu servir --cofre /tmp/exemplo-karu
```

Para o cofre de Davi, troque pelo caminho `solo-davi` e use `karu convite davi`. No casal você pode
gerar também `karu convite renato` e entrar em outra janela para ver a mesma casa pelo outro lado.

Abra `http://127.0.0.1:8765`, clique em **Primeiro acesso**, informe o identificador (`marta`,
`renato` ou `davi`), o código que o terminal mostrou e crie uma senha de teste. Quando terminar,
basta apagar a pasta `/tmp/exemplo-karu`.

> A **Caixa de Entrada** e a **conversa** usam IA. Sem uma IA configurada, esses passos mostram o que
> existe, mas não geram propostas. Todo o resto funciona sem IA.

## 3. Entenda o que há no cofre

- **Áreas** são responsabilidades contínuas, sem data final: `Escola`, `Homelab`, `Saúde`.
- **Projetos** têm começo, fim e prazo: `Reforma da cozinha`, `Meia maratona 2027`.
- **Notas** guardam o conhecimento: um plano de aula, um postmortem, um resumo de leitura.
- **Fontes** são fichas de material de fora (artigo, vídeo, livro), na pasta `fontes/`.
- **Caixa de Entrada** guarda capturas soltas, na pasta `inbox/`, ainda sem destino.
- **Diário** guarda registros por data.
- **Tarefas** são as linhas `- [ ]` espalhadas pelas notas, e **A Fazer** reúne todas.

Dentro de cada nota, a seção **Nas minhas palavras** é da pessoa e Karu nunca a altera. O
**Complemento da IA** é onde Karu acrescenta contexto e ligações.

---

## 4. O roteiro

Cada passo tem **o que fazer**, **o que você deve ver** e **o que aprendeu**. Faça na ordem: um passo
prepara o seguinte.

### Passo 1. Passeie pela árvore (3 min)

**Faça:** olhe a barra lateral. Abra uma área, um projeto e uma nota. Use o funil **Arquivo** para
digitar parte de um nome (por exemplo `cozinha` ou `deploy`).

**Você vê:** a árvore tem uma pasta por pessoa e, no casal, a pasta `compartilhado`. Cada nota termina
com ligações para outras notas.

**Aprendeu:** o cofre são arquivos Markdown comuns, organizados por pessoa. O funil filtra só pelo
**nome**.

### Passo 2. Busque pelo conteúdo (5 min)

**Faça:** aperte `/` (ou `Ctrl+K`) para abrir a busca em texto.

- No **casal**, procure `cronograma`.
- Em **Davi**, procure `disco cheio`.

**Você vê:** no casal, o resultado traz notas de **áreas diferentes**: o calendário de provas de
Marta e o cronograma da obra de Renato. Em Davi, o postmortem aparece primeiro. Abra um resultado.

**Experimente:** busque `prazo`, depois `orçamento`, e use o filtro por pessoa ou por tipo.

**Aprendeu:** a busca vai **dentro do texto**, ignora acentos e maiúsculas, e atravessa pessoas e
áreas. Ela serve para achar uma ideia mesmo sem lembrar onde a escreveu.

### Passo 3. Siga as ligações pelo Mapa de Conexões (7 min)

**Faça:** abra o **Mapa de Conexões**. Procure o ponto mais conectado e clique nele:

- Casal: **Escola** (Marta) ou **Obra Edifício Aurora** (Renato).
- Davi: **Homelab**.

Passe o mouse para destacar os vizinhos, arraste para mover, use `+`, `−` e `⟲` para aproximar,
afastar e centralizar.

**Você vê:** as áreas grandes são o **centro** de várias notas. Longe do centro há notas soltas.

**Procure as notas isoladas:** `papel-enrugado-da-primeira-lavagem` (Marta),
`ensaio-de-metronomo-no-corredor` (Renato) e `pecas-de-treino-sem-relogio` (Davi) foram deixadas sem
nenhuma ligação de entrada, de propósito. Abra uma e veja que nada leva até ela.

**Aprendeu:** cada `[[wikilink]]` vira uma linha no mapa. Uma nota sem ligação ainda existe, mas
ninguém a encontra pelo caminho. Esse é um bom sinal para ligá-la a algo.

### Passo 4. Ponha ordem nos vínculos com Reconciliar Vínculos (5 min)

**Faça:** abra **Reconciliar Vínculos** e escolha a área indicada:

- Casal: **Escola** (itens *Plano de aula fotossíntese* e *Ideias para feira de ciências*) ou
  **Obra Edifício Aurora** (*Checklist concretagem* e *Lições aprendidas fundação*).
- Davi: **Homelab** (*Postmortem disco cheio* e *Checklist de segurança de servidor*).

**Você vê:** notas que **apontam** para a área, mas ainda não estão na lista de volta dela.

**Faça:** adicione um item e depois o outro. Abra a área e veja a nota listada. Volte ao Mapa e
**Atualize**.

**Aprendeu:** a ligação nasce de um lado só; o Reconciliar a completa nos dois sentidos, e você
decide caso a caso.

### Passo 5. Resolva a Caixa de Entrada (7 min)

**Faça:** abra a **Caixa de Entrada**. Há três capturas soltas. Escolha uma:

- Casal: **Confirmar a largura do nicho** (reforma), **Levar dois cartões para a aula** ou
  **Marcar água no longo**.
- Davi: **Restaurar a pasta de teste do homelab**, **Conferir a matriz antes do deploy** ou
  **Rever a troca da terceira rodada**.

Visualize, edite ou descarte uma delas. Com IA configurada, clique em **Destilar Caixa de Entrada com
Karu AI**.

**Você vê:** uma **proposta** de destino (nota, projeto, área ou tarefa) com o conteúdo pronto. Você
pode editar antes de aprovar, e toda aprovação tem **Desfazer**.

**Aprendeu:** capturar é rápido e sem pensar; organizar vem depois e Karu só age com a sua aprovação.

### Passo 6. Cumpra o dia em A Fazer (6 min)

**Faça:** abra **A Fazer** e passe pelas quatro abas: **Tarefas**, **Compras**, **Projetos** e
**Áreas**. Em **Tarefas**, olhe *Para Hoje*, *Atrasadas*, *Rapidinhas* e *Próximos 14 dias*.

- Em **Projetos** e **Áreas**, procure os blocos ativos com e sem tarefas abertas. No casal,
  **Horta de ervas** aparece sem tarefas abertas, **Escola** inclui uma tarefa com data futura
  e **Pintura na varanda** fica fora por estar pausado. Clique no título de um bloco para
  abrir a nota.
- Marque uma tarefa vencida. No casal, **Revisar o gabarito da recuperação**. Em Davi, **Revisar a
  publicação de teste da última sexta**.
- Use os botões de **Ambiente** à direita para ver só uma pessoa, só o compartilhado ou todos.
- Clique em **Desfazer** no aviso que aparece embaixo.

**Aprenda a anotar rápido.** Na barra do topo, escreva (e confira o que cada frase vira):

- `ligar para o marceneiro amanhã 14h` (casal) ou `revisar logs do deploy sexta` (Davi)
- `$ leite` para a lista de compras
- Uma frase com várias tarefas: `pagar a conta amanhã, ligar para o médico 14h`

**Aprendeu:** as tarefas moram **dentro das notas**; marcar a caixinha grava na nota original. Datas e
horários em linguagem natural viram `📅` e `⏰`.

### Passo 7. Conheça as pessoas e a ponte entre elas (casal) ou o fio técnico (Davi) (6 min)

**Casal:** abra o projeto **Reforma da cozinha** e siga as duas ligações para fora dele: o cronograma
da obra de Renato e o calendário de plantio de Marta. Depois abra **Plano de treino 12 semanas** de
Renato, siga o vínculo para **Hábitos de saúde 2026** de Marta e volte pela mesma ponte.

**Davi:** abra **Análise da derrota contra o torneio** e siga para **Finais de torre básicos**. Depois
abra o **Diário de 19/11/2026** e compare com o **Postmortem disco cheio**.

**Aprendeu:** no casal, as pessoas têm espaços próprios e se encontram em notas combinadas, sem
privacidade fechada, com a autoria sempre registrada. Em Davi, notas de assuntos distantes (trabalho
e xadrez) se ligam quando o raciocínio é parecido.

---

## 5. Tente por conta própria

Quando terminar o roteiro, experimente criar:

1. **Uma nota nova** com `+ Criar`. Digite `[[` para ver sugestões de ligação e salve com `Ctrl+S`.
2. **Um projeto** com prazo e duas tarefas com data, e veja-as aparecerem em **A Fazer**.
3. **Uma conversa** com Karu: pergunte "o que tenho vencido esta semana?" ou "resuma a obra do
   Renato", e use os códigos `#`, `$` e `@` no começo da mensagem.
4. **O painel de apoio (`?`)**, que mostra atalhos, recentes e a tarefa rápida sem sair da nota.

## 6. Tudo dá errado? Recomece

O exemplo vive numa cópia. Apague a pasta e repita o passo 2 quando quiser começar de novo.

## 7. Agora, o seu cofre

Quando se sentir à vontade:

1. Pare o servidor do exemplo (`Ctrl+C`) e apague a cópia.
2. Crie o seu cofre com `.venv/bin/karu init`, informando as pessoas que vão usá-lo.
3. Escreva as suas primeiras notas e tarefas, ou **importe** o seu acervo de arquivos e anotações
   (veja a seção de importação em [`guia-do-usuario.md`](guia-do-usuario.md)).
4. Para o dia a dia, leia o [guia do usuário](guia-do-usuario.md).

## Apêndice: o que cada cofre de exemplo contém

| | `casal-ferreira` | `solo-davi` |
|---|---|---|
| Pessoas | Marta, Renato, compartilhado | Davi |
| Arquivos Markdown | 72 | 41 |
| Fontes | 3 | 3 |
| Capturas na Caixa de Entrada | 3 | 3 |
| Diário | sim | 2 registros |
| Centro do mapa | Escola, Obra Edifício Aurora | Homelab |
| Notas soltas de propósito | 2 | 1 |
| Vínculos a reconciliar | 4 | 2 |

Cada cofre traz também, em `compartilhado/notas/como-usar-este-exemplo.md`, uma versão curta deste
roteiro escrita dentro do próprio cofre.
