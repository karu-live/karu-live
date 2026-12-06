#!/usr/bin/env bash
# Atualiza a instalação local de Karu sem tocar no seu cofre.
# Uso:
#   bash scripts/atualizar.sh        # modo usuário
#   bash scripts/atualizar.sh --dev  # inclui dependências de desenvolvimento
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

command -v git >/dev/null || {
    echo "Instale git pelo gerenciador de pacotes do seu sistema e tente novamente." >&2
    exit 2
}

if [ ! -e .git ] || ! git rev-parse --git-dir >/dev/null 2>&1; then
    echo 'Esta cópia veio de um arquivo .tar.gz, não de um clone git. Para atualizar, baixe a versão nova e rode scripts/instalar.sh de novo; seu cofre não é tocado.' >&2
    exit 2
fi

echo "== Baixando atualizações (git pull --ff-only)"
git pull --ff-only

echo "== Reinstalando dependências e recompilando Portal"
KARU_SEM_PROXIMO_PASSO=1 bash scripts/instalar.sh "$@"

echo ""
echo "Atualização concluída (seu cofre não foi alterado)."
echo "Próximos passos:"
echo "  1. Se usa serviços systemd, reinicie-os:"
echo "     systemctl --user restart karu.service         # ou karu-tailscale.service"
echo "     systemctl --user restart karu-telegram.service   # se usar Telegram"
echo "  2. Confira a saúde da instalação:"
echo "     .venv/bin/karu doctor --cofre <pasta-do-seu-cofre>"
