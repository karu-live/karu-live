#!/usr/bin/env bash
# Instala Karu a partir de um clone limpo, com versões travadas nos locks.
# Uso:
#   bash scripts/instalar.sh        # modo usuário (sem dependências de desenvolvimento)
#   bash scripts/instalar.sh --dev  # inclui ruff, mypy, pytest e ferramentas de desenvolvimento
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

MODO_DEV=0
VOZ=1
for arg in "$@"; do
    case "$arg" in
        --sem-voz) VOZ=0 ;;
        --dev) MODO_DEV=1 ;;
        -h|--help)
            echo "Uso: bash scripts/instalar.sh [--dev] [--sem-voz]"
            echo "Instala voz neural por padrão. Com --sem-voz, usa a voz do navegador."
            echo "O modo --dev sempre instala a voz neural para os testes."
            exit 0
            ;;
        *)
            echo "Opção desconhecida: $arg (use --help)." >&2
            exit 2
            ;;
    esac
done

# Compatibilidade com CI e scripts/verificar.sh (que chamam instalar.sh sem argumentos).
if [ "${CI:-}" = "true" ] || ps -o args= -p "${PPID:-0}" 2>/dev/null | grep -q "verificar\.sh"; then
    MODO_DEV=1
fi
if [ "$MODO_DEV" -eq 1 ]; then VOZ=1; fi

comandos_sistema() {
    local id
    id="$(sed -n 's/^ID=//p' /etc/os-release 2>/dev/null | tr -d '"' || true)"
    case "$id" in
        fedora) echo "$2" ;;
        ubuntu|debian) echo "$1" ;;
        arch|manjaro) echo "$3" ;;
        *) printf '%s\n' "$1" "$2" "$3" ;;
    esac
}
command -v uv >/dev/null || {
    echo "Instale uv com curl -LsSf https://astral.sh/uv/install.sh | sh e abra outro terminal." >&2
    exit 2
}
if ! command -v node >/dev/null || ! command -v npm >/dev/null; then
    echo "Instale Node.js 22.12 ou mais novo (recomendado 22.22.2+) e npm." >&2
    comandos_sistema 'sudo apt install nodejs npm' 'sudo dnf install nodejs nodejs-npm' \
        'sudo pacman -S --needed nodejs npm' >&2
    exit 2
fi

NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
NODE_MINOR="$(node -p 'process.versions.node.split(".")[1]')"
if [ "${NODE_MAJOR:-0}" -lt 22 ] || { [ "${NODE_MAJOR:-0}" -eq 22 ] && [ "${NODE_MINOR:-0}" -lt 12 ]; }; then
    echo "Node.js $(node -v) encontrado; Karu precisa de Node.js 22.12 ou mais novo (recomendado 22.22.2+)." >&2
    exit 2
fi
NODE_PATCH="$(node -p 'process.versions.node.split(".")[2]')"
# Entre 22.12 e 22.22.1 funciona, mas fica abaixo do recomendado: avisa e segue.
if [ "${NODE_MAJOR:-0}" -eq 22 ] && { [ "${NODE_MINOR:-0}" -lt 22 ] ||
    { [ "${NODE_MINOR:-0}" -eq 22 ] && [ "${NODE_PATCH:-0}" -lt 2 ]; }; }; then
    echo "Aviso: Node.js $(node -v) funciona, mas o recomendado é 22.22.2 ou mais novo." >&2
fi

if ! uv python find 3.12 >/dev/null 2>&1; then
    echo "Python 3.12 não encontrado. Instale Python 3.12 (ex.: uv python install 3.12) e rode de novo." >&2
    exit 2
fi

OPCOES=(--frozen)
if [ "$MODO_DEV" -eq 0 ]; then OPCOES+=(--no-dev); fi
if [ "$VOZ" -eq 1 ]; then OPCOES+=(--extra voz); fi
echo "== Python (uv sync ${OPCOES[*]})"
if uv sync "${OPCOES[@]}"; then
    :
else
    codigo=$?
    if [ "$VOZ" -eq 1 ]; then
        dica="$(comandos_sistema 'sudo apt install build-essential' 'sudo dnf install gcc gcc-c++' \
            'sudo pacman -S --needed base-devel' | paste -sd ';' -)"
        echo "Se faltou um compilador, instale com: $dica" >&2
        if [ "$MODO_DEV" -eq 0 ]; then
            echo "Ou instale sem voz neural: bash scripts/instalar.sh --sem-voz" >&2
        fi
    fi
    exit "$codigo"
fi

echo "== Portal (npm ci)"
(cd portal && npm ci --no-audit --no-fund)

echo "== Portal (build)"
npm --prefix portal run build

echo ""
if [ "$VOZ" -eq 1 ]; then
    echo "Instalação concluída com voz neural."
else
    echo "Instalação concluída com voz do navegador (--sem-voz)."
fi
if [ "${KARU_SEM_PROXIMO_PASSO:-0}" != "1" ]; then
    echo "Próximo passo: crie o primeiro cofre com:"
    echo "  .venv/bin/karu init ~/meu-cofre"
fi
