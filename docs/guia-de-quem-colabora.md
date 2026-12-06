# Guia de quem colabora — Karu

Obrigado pelo interesse em colaborar com Karu. Este guia cobre o ambiente local, a verificação, a
estrutura do projeto e as regras que mantêm o repositório seguro e simples de manter.

---

## 1. Ambiente de desenvolvimento

Pré-requisitos: **Linux**, **Python 3.12**, **`uv`** e **Node.js 22.12+**.

```bash
git clone https://github.com/karu-live/karu-live.git
cd karu
bash scripts/instalar.sh --dev
```

Para subir o servidor em desenvolvimento contra uma cópia do cofre de exemplo:

```bash
cp -r fixtures/cofre-exemplo /tmp/cofre-dev
uv run karu convite usuario1 --cofre /tmp/cofre-dev
uv run karu servir --cofre /tmp/cofre-dev
```

---

## 2. Verificação (`scripts/verificar.sh`)

O projeto usa um único comando de verificação — o mesmo que roda no CI do GitHub:

```bash
bash scripts/verificar.sh
```

Ele executa, nesta ordem:
1. `uv run --frozen ruff check .` e `ruff format --check .`
2. `uv run --frozen mypy` (modo estrito)
3. `uv run --frozen pytest` (sem rede — `pytest-socket` bloqueia chamadas externas)
4. `npm --prefix portal run typecheck` (`tsc --noEmit`)
5. `npm --prefix portal test` (`vitest`)
6. `npm --prefix portal run build` (`vite build`)
7. `gitleaks` (árvore e histórico git)
8. `scripts/guarda_dados_pessoais.sh` e `scripts/verificar_autoria.sh` (e-mails noreply)

Durante o desenvolvimento você pode rodar só a etapa da área em que está mexendo, mas todo PR
precisa passar no `scripts/verificar.sh` inteiro.

---

## 3. Estrutura do código

O projeto é um **monólito modular**: um arquivo, uma responsabilidade.

| Pasta | Responsabilidade |
|---|---|
| `src/karu/nucleo/` | Garantias do cofre: confinamento de caminho (`O_NOFOLLOW`), escrita atômica com trava, proteção byte a byte de `## Nas minhas palavras`, frontmatter. |
| `src/karu/api/` | Rotas HTTP (FastAPI), um arquivo por assunto (`anexos.py`, `audio.py`, `busca.py`, `codigos.py`, `cofre.py`, `conversas.py`, `convites.py`, `escrita.py`, `escrita_tarefas.py`, `grafo.py`, `inbox.py`, `propostas.py`, `protecao.py`, `sessao.py`, `tarefas.py`, `telegram.py`, `vinculos.py`). `app.py` só monta a aplicação. |
| `src/karu/ia/` | Harness da IA, ferramentas, orçamento/custo com trava (`flock`), medição local, casos dourados (`avaliador.py`). |
| `src/karu/doctor/` | Verificadores somente leitura do comando `karu doctor`. |
| `src/karu/telegram/` | Bot em long polling, vínculos por código, códigos rápidos, mídia/transcrição local, coleta de Gmail e formatação. |
| `portal/src/` | Portal em **TypeScript puro com Vite (sem React nem outro framework)**: `nucleo/`, `componentes/`, `telas/`, `estilo/` e `voz.ts` (fonte única de textos da interface). |
| `tests/` | Testes de contrato das garantias (`tests/contrato/`), unidade e integração; `tests/dourados/casos.yaml` para avaliação da IA. |
| `fixtures/cofre-exemplo/` | Cofre sintético sem dados pessoais usado pelos testes e demonstrações. |

---

## 4. Princípios de código

- **Python:** tipagem estrita (`mypy --strict`), formatado com `ruff`.
- **Portal:** TypeScript puro, zero `innerHTML` (sempre nós DOM via `createElement`/`textContent`;
  garantido por `portal/src/sem-innerhtml.test.ts`), todo texto visível em `portal/src/voz.ts` (sem
  artigo definido antes de `Karu`, garantido por `portal/src/voz.test.ts`) e cores/medidas em
  tokens CSS (`portal/src/estilo/tokens.css` e `portal/src/estilo/tokens-paridade-v1.css`).
- **Testes:** todo comportamento novo ganha teste; teste de regra ou correção deve falhar sem o
  código que corrige. Nunca afrouxe uma guarda para fazer um teste passar.
- **Sem rede nos testes:** toda comunicação externa (IA, Telegram) entra por transporte/provedor
  injetável.
- **Decisões duráveis:** mudanças arquiteturais vão para `docs/adr/`.

---

## 5. Como propor mudanças

1. Crie um ramo a partir de `main` (nunca envie direto para `main`).
2. Faça commits pequenos e claros, usando e-mail noreply no `git config user.email`.
3. Rode `bash scripts/verificar.sh` e confirme tudo verde.
4. Abra um Pull Request descrevendo o que mudou, por quê e como testar.

---

## 6. Segurança e dados pessoais

- **Nunca** inclua nomes reais de pessoas, e-mails pessoais, telefones, caminhos locais pessoais,
  trechos de cofres reais, chaves ou tokens em código, testes, exemplos, docs ou mensagens de
  commit.
- Em exemplos e fixtures, use `usuario1`, `usuario2`, `usuario3`, `compartilhado` ou nomes
  claramente fictícios.
- Nunca adicione `.env`, chaves privadas ou bancos SQLite locais ao repositório.
- Antes de abrir um PR, confirme que `scripts/guarda_dados_pessoais.sh` e `gitleaks` passam sem
  alertas.
