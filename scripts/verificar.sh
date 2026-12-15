#!/usr/bin/env bash
# Um comando para tudo: instala, e roda lint, tipos, testes Python, testes e build do Portal,
# auditorias de dependências, Bandit, gitleaks, guarda de dados pessoais, guarda de material interno e e-mails dos commits. O CI roda este mesmo script.
#
# Saída: 0 = etapas executadas passaram; 1 = falha. O resumo lista falhas e etapas puladas.
# KARU_VERIFICAR_SEM_INSTALAR=1 pula a instalação (dependências já instaladas).
set -u
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 2

# Sem instalação, nem o `uv run` pode sincronizar o ambiente por conta própria (reconstruiria o
# pacote editável e baixaria dependências).
if [ "${KARU_VERIFICAR_SEM_INSTALAR:-0}" = "1" ]; then
    export UV_NO_SYNC=1
fi

falhas=()
puladas=()
etapa() {
    local nome="$1"
    shift
    echo ""
    echo "==> $nome"
    "$@"
    case $? in
        0) echo "[OK] $nome" ;;
        77) echo "[PULADA] $nome"; puladas+=("$nome") ;;
        *) echo "[FALHA] $nome"; falhas+=("$nome") ;;
    esac
}

auditar() {
    local falha_de_rede="$1" saida status
    shift
    saida="$(LC_ALL=C "$@" 2>&1)"
    status=$?
    [ -z "$saida" ] || printf '%s\n' "$saida"
    if [ "$status" -ne 0 ] && [ -z "${CI:-}" ] && [ -z "${GITHUB_ACTIONS:-}" ] &&
        grep -Eq "$falha_de_rede" <<< "$saida"; then
        echo "Serviço de auditoria inacessível por falha de rede. Rode novamente com rede."
        return 77
    fi
    # 77 pertence ao verificador. Um código do auditor externo nunca sinaliza pulo por si só.
    [ "$status" -eq 0 ]
}

auditar_npm() {
    local offline
    offline="$(npm --prefix portal config get offline)" || return 1
    if [ "$offline" = "true" ]; then
        echo "A auditoria do npm precisa de rede. O npm está em modo offline."
        if [ -z "${CI:-}" ] && [ -z "${GITHUB_ACTIONS:-}" ]; then
            return 77
        fi
        return 1
    fi
    auditar \
        '^npm (warn audit request .*reason: .*|error code )(EAI_AGAIN|ENOTFOUND|ENETUNREACH|EHOSTUNREACH|ECONNREFUSED|ETIMEDOUT|EPERM)([^A-Z_]|$)' \
        env npm_config_fetch_retries=0 npm --prefix portal audit --omit=dev --audit-level=moderate
}

etapa "uv lock --check" uv lock --check

if [ "${KARU_VERIFICAR_SEM_INSTALAR:-0}" != "1" ]; then
    etapa "instalação" bash scripts/instalar.sh
fi

etapa "auditoria de dependências Python" auditar \
    '^error: Auditing requires network access and cannot be performed in offline mode$|^  cause: (dns error|failed to lookup address|Network is unreachable|Connection refused|Operation not permitted|network connectivity is disabled|operation timed out)' \
    env UV_HTTP_RETRIES=0 uv audit --locked
etapa "auditoria de dependências do Portal" auditar_npm
etapa "Bandit (severidade média ou alta)" uv run --frozen bandit -r src/ --severity-level medium
etapa "ruff check" uv run --frozen ruff check .
etapa "ruff format --check" uv run --frozen ruff format --check .
etapa "mypy (estrito)" uv run --frozen mypy
etapa "pytest (sem rede, com cobertura)" uv run --frozen pytest --cov
etapa "portal: tsc --noEmit" npm --prefix portal run typecheck
etapa "portal: vitest (com cobertura)" npm --prefix portal run test:cobertura
etapa "portal: vite build" npm --prefix portal run build

gitleaks_arvore() {
    command -v gitleaks >/dev/null || { echo "gitleaks não encontrado." >&2; return 1; }
    gitleaks dir . --redact --no-banner --exit-code 1 &&
        { [ ! -d .git ] || gitleaks git . --redact --no-banner --exit-code 1; }
}
etapa "gitleaks" gitleaks_arvore
etapa "guarda de dados pessoais" bash scripts/guarda_dados_pessoais.sh --sinalizar-pulada
etapa "autoria dos commits (e-mails noreply)" bash scripts/verificar_autoria.sh
etapa "material interno no repositório" bash scripts/guarda_material_interno.sh

echo ""
if [ "${#puladas[@]}" -gt 0 ]; then
    printf 'PULADA: %s\n' "${puladas[@]}"
fi
if [ "${#falhas[@]}" -eq 0 ]; then
    if [ "${#puladas[@]}" -eq 0 ]; then
        echo "VERDE"
    else
        echo "CONCLUÍDO COM ETAPAS PULADAS"
    fi
    exit 0
fi
echo "VERMELHO: ${#falhas[@]} etapa(s) falharam:"
printf '  - %s\n' "${falhas[@]}"
exit 1
