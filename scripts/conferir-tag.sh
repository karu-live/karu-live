#!/usr/bin/env bash
# Confere, no CI, se uma tag de versão pode virar Release (ADR 014):
#   - o nome é vX.Y.Z;
#   - o commit da tag está no main;
#   - o check `verificar` terminou com sucesso nesse commit.
# Imprime `tag=...` e `sha=...` (formato de $GITHUB_OUTPUT). Sai com erro se algo não confere.
#
#   scripts/conferir-tag.sh vX.Y.Z
#
# Variáveis: GITHUB_REPOSITORY (dono/repositório) e GH_TOKEN, usadas pelo `gh api`;
# KARU_CHECK (padrão: verificar); KARU_REMOTO (padrão: origin).
set -euo pipefail

TAG="${1:-}"
CHECK="${KARU_CHECK:-verificar}"
REMOTO="${KARU_REMOTO:-origin}"

erro() { echo "::error::$1" >&2; exit 1; }

[[ $TAG =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || erro "'$TAG' não é uma tag de versão (vX.Y.Z)"
: "${GITHUB_REPOSITORY:?defina GITHUB_REPOSITORY}"

SHA="$(git rev-parse --verify --quiet "refs/tags/$TAG^{commit}" || true)"
[ -n "$SHA" ] || erro "a tag $TAG não existe neste clone"

git merge-base --is-ancestor "$SHA" "refs/remotes/$REMOTO/main" ||
    erro "$TAG ($SHA) não está no main"

RESPOSTA="$(gh api "repos/$GITHUB_REPOSITORY/commits/$SHA/check-runs")" ||
    erro "não consegui consultar os checks de $SHA"
PASSOU="$(printf '%s' "$RESPOSTA" | python3 -c '
import json, sys
nome = sys.argv[1]
j = json.load(sys.stdin)
print("sim" if any(c.get("name") == nome and c.get("conclusion") == "success"
                   for c in j.get("check_runs", [])) else "nao")' "$CHECK" 2>/dev/null || echo nao)"
[ "$PASSOU" = "sim" ] ||
    erro "o check '$CHECK' não passou em $SHA (se ainda roda, espere e reexecute o workflow)"

echo "tag=$TAG"
echo "sha=$SHA"
