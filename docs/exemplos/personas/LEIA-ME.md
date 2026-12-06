# Personas e cofres de exemplo

Esta pasta reúne **três cofres fictícios** no formato completo de Karu. Todos os nomes, projetos,
notas e tarefas são inventados e servem para ilustrar como pessoas diferentes podem organizar o
próprio cofre — sem nenhum dado pessoal real.

## Como ler estes exemplos

Cada subpasta é um cofre independente e pronto para abrir no Portal ou no Obsidian:

- `_karu/karu.yaml`: cadastro dos ambientes e nomes das pessoas do grupo.
- `<pessoa>/`: ambiente individual de cada participante (`tarefas.md`, `projetos/`, `areas/`,
  `notas/`).
- `compartilhado/`: ambiente comum do grupo (`tarefas-comuns.md`, `lista-de-compras.md` quando faz
  sentido, `projetos/`, `areas/`, `notas/`).
- Todas as notas seguem o frontmatter de 5 campos (`tipo`, `ambiente`, `autor`, `criado`, `origem`),
  mantêm `## Nas minhas palavras` preservada para texto humano e usam `[[wikilinks]]` ligando notas
  existentes do mesmo cofre (o que alimenta o Mapa de Conexões).

## As três personas

### 1. `casal-norte/` — Casal organizando a rotina e a casa

- **Pessoas:** Clara (`clara`) e Diego (`diego`) + `compartilhado`.
- **Cenário:** duas pessoas dividindo contas, compras, viagens e projetos pessoais (horta na
  varanda, treino de corrida) sem misturar tudo numa única lista.
- **O que ilustra:**
  - uso de `compartilhado/lista-de-compras.md` na aba **Compras** da tela **A Fazer**;
  - projetos com prazo (`prazo: AAAA-MM-DD`) convivendo com áreas contínuas (`cozinha`, `saude`,
    `orcamento-casa`);
  - conexões entre ambientes no Mapa de Conexões (ex.: `horta-varanda` ligada a `cozinha` e
    `viagem-inverno`).

### 2. `familia-serra/` — Família com filho em idade escolar

- **Pessoas:** Helena (`helena`), Marcos (`marcos`) e Lucas (`lucas`) + `compartilhado`.
- **Cenário:** rotina familiar com escola, feira de ciências, projetos de casa (estante da sala,
  álbum anual) e planejamento de férias.
- **O que ilustra:**
  - colaboração entre três ambientes individuais sem privacidade fechada — cada pessoa vê o todo,
    mantendo autoria clara;
  - tarefas com data (`📅 AAAA-MM-DD`) distribuídas entre tarefas rápidas, projetos e áreas;
  - como um projeto de uma pessoa (`feira-ciencias` de Lucas) se conecta com tarefas de outra pessoa
    (Marcos) e com áreas comuns (`rotina-escolar`).

### 3. `equipe-oficina/` — Pequena equipe de trabalho

- **Pessoas:** Nina (`nina`), Otavio (`otavio`) e Paula (`paula`) + `compartilhado`.
- **Cenário:** oficina independente de três pessoas cuidando de catálogo, atendimento, estoque,
  infraestrutura, financeiro e participação em uma feira de design.
- **O que ilustra:**
  - uso de Karu fora do contexto doméstico, sem necessidade de lista de compras;
  - combinação de áreas recorrentes (`atendimento`, `infraestrutura`, `financeiro`,
    `operacao-semanal`) com projetos de prazo curto (`lancamento-catalogo`, `sistema-estoque`,
    `feira-design`);
  - notas de referência interna (`padrao-propostas`, `decisoes-trimestre`) ligando as decisões ao
    trabalho diário.

## Como testar uma persona localmente

Copie a pasta desejada para um diretório temporário (para não sujar o repositório), gere um código
de convite para uma das pessoas e suba o Portal (que por padrão escuta apenas em `127.0.0.1:8765`):

```bash
cp -r docs/exemplos/personas/casal-norte /tmp/teste-casal-norte
.venv/bin/karu convite clara --cofre /tmp/teste-casal-norte
.venv/bin/karu servir --cofre /tmp/teste-casal-norte
```

Depois abra `http://127.0.0.1:8765` no navegador, clique em **Primeiro acesso**, informe `clara` e
o código exibido no terminal, crie uma senha de teste e explore **A Fazer**, **Mapa de Conexões**,
**Jardinagem**, busca e leitura de notas.

## Cofres de exemplo (piloto)

- `casal-ferreira/` — Marta e Renato organizam escola, obra, treino e a reforma da cozinha.
- `solo-davi/` — Davi conecta decisões técnicas, laboratório, certificação e xadrez.

Cada cofre tem um roteiro de sete passos em `compartilhado/notas/como-usar-este-exemplo.md`.
Para um passeio guiado, com passo a passo, veja o [roteiro de exemplo](../../roteiro-de-exemplo.md).
Use **1º de dezembro de 2026** como data de referência ao explorar as tarefas.
