#!/usr/bin/env bash
# Guarda de dados pessoais: falha se algum termo proibido aparecer em arquivo versionado
# (ou novo e não ignorado), no conteúdo (inclusive binários) ou no caminho.
#
# A lista fica FORA do repositório: ${KARU_TERMOS_ARQUIVO:-~/.config/karu/termos-proibidos.txt}
# (um termo por linha; linhas vazias e iniciadas por # são ignoradas). Comparação sem diferença
# de maiúsculas. Este script NUNCA imprime um termo, só quais arquivos o contêm.
# Opcional: ${KARU_PERMITIDOS_ARQUIVO:-~/.config/karu/arquivos-permitidos.txt} lista (um por linha)
# arquivos cujo CONTEÚDO pode citar termos de propósito (ex.: contato público do mantenedor).
# Nomes de caminho continuam barrados. Sem a lista (caso do CI), avisa que pulou e sai com 0.
#
# Saída: 0 limpo ou pulado; 1 termo encontrado; 2 erro de uso/ambiente.
# Com --sinalizar-pulada, devolve 77 se a lista não estiver presente.
set -u
LC_ALL=C.UTF-8
export LC_ALL

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TERMOS="${KARU_TERMOS_ARQUIVO:-$HOME/.config/karu/termos-proibidos.txt}"
PERMITIDOS="${KARU_PERMITIDOS_ARQUIVO:-$HOME/.config/karu/arquivos-permitidos.txt}"

if [ ! -f "$TERMOS" ]; then
    echo "guarda de dados pessoais: lista de termos ausente; PULADA (esperado no CI)."
    if [ "${1:-}" = "--sinalizar-pulada" ]; then
        exit 77
    fi
    exit 0
fi

cd "$RAIZ" || exit 2
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "guarda de dados pessoais: não é um repositório git." >&2
    exit 2
fi

# Lista limpa: sem vazios nem comentários. Fica só em descritor de processo, nunca em disco.
limpa() { grep -v -e '^[[:space:]]*$' -e '^[[:space:]]*#' -- "$TERMOS" | tr -d '\r'; }
if [ -z "$(limpa)" ]; then
    echo "guarda de dados pessoais: a lista de termos está vazia." >&2
    exit 2
fi

achou=0
nomes=0
conteudos=0

# Regra de ouro: um caminho só é impresso DEPOIS de checado. Se qualquer parte do caminho (nome ou
# diretórios) contém um termo, o caminho nunca aparece em mensagem alguma, nem quando o conteúdo
# também casa: só entra na contagem de "nomes".
# Conteúdo: grep -a lê também binários, procurando os bytes dos termos (UTF-8 e ASCII). Não há
# suporte a extração de PDF ou de formatos comprimidos/UTF-16: esses ficam fora do alcance.
# Erros do grep vão para /dev/null porque poderiam citar o caminho.
while IFS= read -r -d '' arq; do
    if printf '%s\n' "$arq" | grep -a -i -q -F -f <(limpa) 2>/dev/null; then
        nomes=$((nomes + 1))
        continue
    fi
    [ -f "$arq" ] || continue
    if [ -f "$PERMITIDOS" ] && grep -q -x -F -- "$arq" "$PERMITIDOS" 2>/dev/null; then
        continue
    fi
    if grep -a -i -q -F -f <(limpa) -- "$arq" 2>/dev/null; then
        echo "TERMO PROIBIDO no conteúdo de: $arq"
        conteudos=$((conteudos + 1))
    fi
done < <(git ls-files -z --cached --others --exclude-standard)

if [ "$nomes" -gt 0 ]; then
    echo "TERMO PROIBIDO em $nomes arquivo(s) cujo caminho contém termo (caminhos e conteúdos omitidos de propósito)."
fi
achou=$((nomes + conteudos))

if [ "$achou" -gt 0 ]; then
    echo "guarda de dados pessoais: FALHOU ($achou ocorrência(s))."
    exit 1
fi
echo "guarda de dados pessoais: limpa."
