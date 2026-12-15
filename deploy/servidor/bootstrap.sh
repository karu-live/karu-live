#!/usr/bin/env bash
# Instalação (e reinstalação) das ferramentas de deploy no servidor do Karu (ADR 014).
# Rode como root:
#   bash bootstrap.sh <commit-revisado> '<chave pública ssh-ed25519 da chave de deploy do GitHub>'
# Ele baixa os scripts e as unidades do monitor do GitHub nesse commit exato, imprime o sha256 de
# cada um para você conferir, instala os scripts como root em /usr/local/bin e as unidades no
# usuário que roda o Karu, e autoriza a chave nele, restrita ao comando forçado
# `karu-deploy-entry`. Não liga o monitor nem mexe em mais nada do servidor.
# KARU_USER muda o usuário (padrão: karu). O repositório vem de KARU_REPO_GITHUB (padrão abaixo).
set -euo pipefail

KARU_USER="${KARU_USER:-karu}"
REPO_GITHUB="${KARU_REPO_GITHUB:-karu-live/karu-live}"

sha=${1:?uso: bootstrap.sh <commit> '<chave pública ssh-ed25519>'}
pubkey=${2:?uso: bootstrap.sh <commit> '<chave pública ssh-ed25519>'}
[[ $sha =~ ^[0-9a-f]{40}$ ]] || { echo "Commit inválido." >&2; exit 64; }
[[ $pubkey =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+(\ [^[:space:]]+)?$ ]] || { echo "Chave pública inválida." >&2; exit 64; }
[[ $REPO_GITHUB =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo "Repositório inválido." >&2; exit 64; }
[ "$(id -u)" -eq 0 ] || { echo "Rode como root (por exemplo: sudo bash bootstrap.sh ...)." >&2; exit 77; }
id "$KARU_USER" >/dev/null 2>&1 || { echo "O usuário $KARU_USER não existe." >&2; exit 66; }

trabalho=$(mktemp -d)
trap 'rm -rf "$trabalho"' EXIT
base="https://raw.githubusercontent.com/$REPO_GITHUB/$sha/deploy/servidor"
scripts=(karu-deploy karu-deploy-entry karu-alerta karu-reinicio)
unidades=(karu-monitor.service karu-monitor.timer)
# Unidades do sistema (root), para o reinício controlado; ficam instaladas e desligadas.
unidades_sistema=(karu-reinicio.service karu-reinicio.timer)
for arquivo in "${scripts[@]}" "${unidades[@]}" "${unidades_sistema[@]}"; do
    curl -fsSL "$base/$arquivo" -o "$trabalho/$arquivo"
    sha256sum "$trabalho/$arquivo"
done
for arquivo in "${scripts[@]}"; do bash -n "$trabalho/$arquivo"; done
for arquivo in "${scripts[@]}"; do
    install -o root -g root -m 0755 "$trabalho/$arquivo" "/usr/local/bin/$arquivo"
done

for arquivo in "${unidades_sistema[@]}"; do
    install -o root -g root -m 0644 "$trabalho/$arquivo" "/etc/systemd/system/$arquivo"
done
systemctl daemon-reload

casa=$(getent passwd "$KARU_USER" | cut -d: -f6)

# As unidades são escritas pelo próprio usuário: o root não grava dentro da pasta dele.
runuser -u "$KARU_USER" -- mkdir -p "$casa/.config/systemd/user"
for arquivo in "${unidades[@]}"; do
    runuser -u "$KARU_USER" -- tee "$casa/.config/systemd/user/$arquivo" < "$trabalho/$arquivo" >/dev/null
done

# Esqueleto da configuração (só se ainda não existir); COFRE e URL você preenche.
config="$casa/.config/karu-deploy/config"
if [ ! -e "$config" ]; then
    install -d -o "$KARU_USER" -g "$KARU_USER" -m 0700 "$(dirname "$config")"
    printf '%s\n' '# Configuração do karu-deploy (linhas CHAVE=valor). Veja o cabeçalho de karu-deploy.' \
        'COFRE=' 'URL=' > "$config"
    chown "$KARU_USER:$KARU_USER" "$config"
    chmod 0600 "$config"
    echo "Criei $config: preencha COFRE e URL."
fi

# A chave de deploy do GitHub, restrita ao comando forçado, só para este usuário.
tipo=${pubkey%% *}
corpo=$(cut -d' ' -f2 <<<"$pubkey")
linha="restrict,command=\"/usr/local/bin/karu-deploy-entry\" $tipo $corpo karu-github-deploy"
ssh_dir="$casa/.ssh"
autorizadas="$ssh_dir/authorized_keys"
install -d -o "$KARU_USER" -g "$KARU_USER" -m 0700 "$ssh_dir"
touch "$autorizadas"
chown "$KARU_USER:$KARU_USER" "$autorizadas"
chmod 0600 "$autorizadas"
if grep -qF "$corpo" "$autorizadas"; then
    echo "A chave já está autorizada para $KARU_USER; deixei o authorized_keys como estava."
else
    printf '%s\n' "$linha" >> "$autorizadas"
    echo "Chave de deploy autorizada para $KARU_USER, com comando forçado."
fi

echo "O monitor e o reinício controlado não foram ligados: configure o Telegram e siga docs/deploy.md."
echo "Instalado. Estado atual:"
runuser -u "$KARU_USER" -- /usr/local/bin/karu-deploy --status || true
