#!/usr/bin/env bash
# Atualiza a instalação do servidor para a tag aprovada no GitHub (ADR 014). Roda como o usuário
# que roda o Karu, por timer. Não precisa de segredo para ler o GitHub (repositório público).
#
#   karu-deploy.sh               confere e atualiza se houver tag nova aprovada
#   karu-deploy.sh --para vX.Y.Z volta (ou vai) à mão para essa tag, por decisão do mantenedor
#
# Configuração só por variáveis de ambiente (ver o runbook e docs/exemplos/systemd/):
#   KARU_DEPLOY_REPO      clone do Karu (padrão: ~/karu-live)
#   KARU_DEPLOY_ESTADO    pasta de estado do deploy (padrão: ~/.local/state/karu-deploy)
#   KARU_DEPLOY_API       base da API (padrão: a do repositório público no GitHub)
#   KARU_DEPLOY_REMOTO    remoto git (padrão: origin)
#   KARU_DEPLOY_CHECK     nome do check exigido (padrão: verificar)
#   KARU_DEPLOY_UNIDADES  unidades systemd de usuário a reiniciar
#   KARU_DEPLOY_COFRE, KARU_DEPLOY_ESTADO_KARU, KARU_DEPLOY_URL   usados na checagem de saúde
#   KARU_DEPLOY_ESPERA    segundos de espera pela saúde (padrão: 60)
#   KARU_DEPLOY_INSTALAR, KARU_DEPLOY_REINICIAR, KARU_DEPLOY_SAUDE, KARU_DEPLOY_AVISAR
#                         comandos que substituem os padrões (usados nos testes)
set -euo pipefail

REPO="${KARU_DEPLOY_REPO:-$HOME/karu-live}"
ESTADO="${KARU_DEPLOY_ESTADO:-${XDG_STATE_HOME:-$HOME/.local/state}/karu-deploy}"
API="${KARU_DEPLOY_API:-https://api.github.com/repos/karu-live/karu-live}"
REMOTO="${KARU_DEPLOY_REMOTO:-origin}"
CHECK="${KARU_DEPLOY_CHECK:-verificar}"
UNIDADES="${KARU_DEPLOY_UNIDADES:-karu.service karu-telegram.service}"
ESPERA="${KARU_DEPLOY_ESPERA:-60}"
ER_TAG='^v[0-9]+\.[0-9]+\.[0-9]+$'

log() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*"; }

git_repo() { git -C "$REPO" "$@"; }

avisar() {
    log "aviso: $1"
    if [ -n "${KARU_DEPLOY_AVISAR:-}" ]; then
        bash -c "$KARU_DEPLOY_AVISAR" -- "$1" || true
        return 0
    fi
    local cfg="${KARU_DEPLOY_CONFIG:-$HOME/.config/karu-deploy}" token chat
    [ -r "$cfg/telegram-token" ] && [ -r "$cfg/telegram-chat" ] || return 0
    token="$(tr -d '\n' < "$cfg/telegram-token")"
    chat="$(tr -d '\n' < "$cfg/telegram-chat")"
    [[ $token =~ ^[0-9]+:[A-Za-z0-9_-]+$ && $chat =~ ^-?[0-9]+$ ]] || return 0
    # O token só passa pelo stdin do curl: nunca em argv, journal ou saída de erro.
    printf 'url = "https://api.telegram.org/bot%s/sendMessage"\n' "$token" |
        curl --config - --silent --fail --connect-timeout 15 --max-time 45 --output /dev/null \
            --data-urlencode "chat_id=$chat" --data-urlencode "text=$1" || true
}

api_get() { curl -fsS --connect-timeout 15 --max-time 45 -H 'Accept: application/vnd.github+json' "$API/$1"; }

# Lê um JSON da entrada padrão e imprime "sim" se o predicado Python (variável j) for verdadeiro.
json_confere() {
    python3 -c 'import json,sys
j = json.load(sys.stdin)
print("sim" if (eval(sys.argv[1])) else "nao")' "$1" 2>/dev/null || echo nao
}

release_publicada() {
    api_get "releases/tags/$1" 2>/dev/null |
        json_confere "j.get('tag_name') == '$1' and not j.get('draft') and not j.get('prerelease')"
}

check_com_sucesso() {
    api_get "commits/$1/check-runs" 2>/dev/null |
        json_confere "any(c.get('name') == '$CHECK' and c.get('conclusion') == 'success' for c in j.get('check_runs', []))"
}

instalar() {
    if [ -n "${KARU_DEPLOY_INSTALAR:-}" ]; then (cd "$REPO" && bash -c "$KARU_DEPLOY_INSTALAR"); return; fi
    (cd "$REPO" && KARU_SEM_PROXIMO_PASSO=1 bash scripts/instalar.sh)
}

reiniciar() {
    if [ -n "${KARU_DEPLOY_REINICIAR:-}" ]; then (cd "$REPO" && bash -c "$KARU_DEPLOY_REINICIAR"); return; fi
    # shellcheck disable=SC2086
    systemctl --user restart $UNIDADES
}

saude_padrao() {
    : "${KARU_DEPLOY_COFRE:?defina KARU_DEPLOY_COFRE}" "${KARU_DEPLOY_URL:?defina KARU_DEPLOY_URL}"
    local estado_karu="${KARU_DEPLOY_ESTADO_KARU:-$HOME/.local/state/karu}"
    "$REPO/.venv/bin/karu" doctor --cofre "$KARU_DEPLOY_COFRE" --estado "$estado_karu" \
        --portal "$REPO/portal/dist" >/dev/null &&
        curl -fsS --connect-timeout 5 --max-time 15 -o /dev/null "$KARU_DEPLOY_URL"
}

saude() {
    local fim=$(( $(date +%s) + ESPERA ))
    while :; do
        if [ -n "${KARU_DEPLOY_SAUDE:-}" ]; then
            (cd "$REPO" && bash -c "$KARU_DEPLOY_SAUDE") >/dev/null 2>&1 && return 0
        else
            saude_padrao 2>/dev/null && return 0
        fi
        [ "$(date +%s)" -ge "$fim" ] && return 1
        sleep 2
    done
}

# Coloca o código no commit dado, instala, reinicia e confere a saúde.
aplicar() {
    git_repo checkout --quiet --detach "$1" && instalar && reiniciar && saude
}

mkdir -p "$ESTADO"
chmod 700 "$ESTADO"
exec 9>"$ESTADO/trava"
flock -n 9 || { log "outra execução em andamento"; exit 0; }

[ -d "$REPO/.git" ] || { log "erro: $REPO não é um clone git"; exit 2; }

MANUAL=""
if [ "${1:-}" = "--para" ]; then
    MANUAL="${2:-}"
    [[ $MANUAL =~ $ER_TAG ]] || { echo "uso: $0 --para vX.Y.Z" >&2; exit 64; }
elif [ $# -gt 0 ]; then
    echo "uso: $0 [--para vX.Y.Z]" >&2; exit 64
fi

# Só mexe numa árvore sem alterações (arquivos não versionados, como .venv e dist, não contam).
if [ -n "$(git_repo status --porcelain --untracked-files=no)" ]; then
    avisar "Karu: deploy parado, há alterações locais no código do servidor."
    exit 1
fi

git_repo fetch --quiet --force --tags "$REMOTO" "+refs/heads/main:refs/remotes/$REMOTO/main"

ATUAL_TAG="" ATUAL_SHA=""
if [ -r "$ESTADO/atual" ]; then
    read -r ATUAL_TAG ATUAL_SHA < "$ESTADO/atual" || true
fi
if [ -z "$ATUAL_TAG" ]; then
    ATUAL_TAG="$(git_repo describe --tags --abbrev=0 --match 'v[0-9]*' 2>/dev/null || echo v0.0.0)"
    ATUAL_SHA="$(git_repo rev-parse HEAD)"
    echo "$ATUAL_TAG $ATUAL_SHA" > "$ESTADO/atual"
    log "estado inicial: $ATUAL_TAG ($ATUAL_SHA)"
fi

if [ -n "$MANUAL" ]; then
    CAND="$MANUAL"
else
    CAND="$(git_repo tag --list 'v[0-9]*' --sort=-v:refname | grep -E "$ER_TAG" | head -n 1 || true)"
    [ -n "$CAND" ] || { log "nenhuma tag de versão"; exit 0; }
    [ "$CAND" != "$ATUAL_TAG" ] || { log "já está em $ATUAL_TAG"; exit 0; }
    MAIOR="$(printf '%s\n%s\n' "$ATUAL_TAG" "$CAND" | sort -V | tail -n 1)"
    [ "$MAIOR" = "$CAND" ] || { log "a maior tag ($CAND) não é mais nova que $ATUAL_TAG; não volto sozinho"; exit 0; }
    if [ -r "$ESTADO/rejeitada" ] && [ "$(cat "$ESTADO/rejeitada")" = "$CAND" ]; then
        log "$CAND foi rejeitada antes; espero uma tag nova"; exit 0
    fi
fi

SHA="$(git_repo rev-parse --verify --quiet "refs/tags/$CAND^{commit}" || true)"
[ -n "$SHA" ] || { log "a tag $CAND não existe"; exit 1; }

if ! git_repo merge-base --is-ancestor "$SHA" "refs/remotes/$REMOTO/main"; then
    echo "$CAND" > "$ESTADO/rejeitada"
    avisar "Karu: $CAND não está no main; não vou atualizar."
    exit 1
fi
if [ "$(release_publicada "$CAND")" != "sim" ]; then
    log "$CAND ainda não tem Release aprovada"; exit 0
fi
if [ "$(check_com_sucesso "$SHA")" != "sim" ]; then
    log "o check '$CHECK' de $CAND ainda não passou"; exit 0
fi

log "atualizando $ATUAL_TAG -> $CAND ($SHA)"
ANTES="$(git_repo rev-parse HEAD)"
if aplicar "$SHA"; then
    echo "$CAND $SHA" > "$ESTADO/atual"
    rm -f "$ESTADO/rejeitada"
    if [ -n "$MANUAL" ]; then
        # Volta manual: a tag mais nova que foi abandonada não pode voltar sozinha pelo timer.
        MAIS_NOVA="$(git_repo tag --list 'v[0-9]*' --sort=-v:refname | grep -E "$ER_TAG" | head -n 1 || true)"
        if [ -n "$MAIS_NOVA" ] && [ "$MAIS_NOVA" != "$CAND" ]; then echo "$MAIS_NOVA" > "$ESTADO/rejeitada"; fi
    fi
    avisar "Karu atualizado: $ATUAL_TAG -> $CAND."
    exit 0
fi

echo "$CAND" > "$ESTADO/rejeitada"
log "falhou em $CAND; voltando para $ATUAL_TAG ($ANTES)"
if aplicar "$ANTES"; then
    avisar "Karu: a atualização para $CAND falhou. Voltei para $ATUAL_TAG e está funcionando."
else
    avisar "Karu: a atualização para $CAND falhou e a volta para $ATUAL_TAG TAMBÉM falhou. Precisa de atenção agora."
fi
exit 1
