#!/usr/bin/env bash
# Guarda de material interno: falha se um arquivo versionado carrega coordenação interna do
# mantenedor (pasta `interno/`, relatórios de pacote, referências ao motor e ao cofre antigos) ou
# caminhos de máquina (`/home/<usuário>`). Tudo que se versiona é público para sempre.
#
# Saída: 0 limpo; 1 material interno encontrado; 2 erro de uso/ambiente.
set -u
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 2

achou=0

# 1. Caminhos que nunca podem ser versionados.
proibidos="$(git ls-files -- 'interno' 'interno/*' 'docs/entregas' 'docs/entregas/*' \
    'docs/oquestracaoAk3' 'docs/oquestracaoAk3/*' 2>/dev/null)"
if [ -n "$proibidos" ]; then
    echo "FALHA: caminhos internos versionados:"
    printf '%s\n' "$proibidos" | sed 's/^/  /'
    achou=1
fi

# 2. Referências internas no conteúdo (só o nome do arquivo é impresso, nunca a linha).
# Os termos usam colchetes para o próprio script não conter o texto que procura.
PADRAO='/home/[A-Za-z0-9_.-]{3,}|ak3[-]engine|oquestracao[A]k3|karu[-]wt|~/ak3[-]storage'
arquivos="$(git ls-files -z -- . ':(exclude)scripts/guarda_material_interno.sh' ':(exclude)portal/package-lock.json' ':(exclude)uv.lock' |
    xargs -0 grep -I -l -E -e "$PADRAO" 2>/dev/null)"
if [ -n "$arquivos" ]; then
    echo "FALHA: referência a material interno ou a caminho de máquina em:"
    printf '%s\n' "$arquivos" | sed 's/^/  /'
    achou=1
fi

[ "$achou" -eq 0 ] && echo "guarda de material interno: limpo."
exit "$achou"
