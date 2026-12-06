#!/usr/bin/env bash
# Todo commit alcançável a partir do HEAD precisa ter e-mail de autor E de committer terminando em
# @users.noreply.github.com, ou ser exatamente noreply@anthropic.com (agentes de IA) ou
# noreply@github.com (committer do commit de merge sintético que o GitHub cria no checkout de PR).
# Nunca imprime um e-mail: aponta só o hash curto e o papel (autor/committer).
# Saída: 0 = todos ok; 1 = algum commit fora da regra; 2 = erro de ambiente.
set -u
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 2
git rev-parse --verify -q HEAD >/dev/null || { echo "autoria: sem commits." ; exit 0; }

ruins=0
total=0
# %ae/%ce são os e-mails brutos (sem .mailmap).
while IFS=' ' read -r hash autor committer; do
    total=$((total + 1))
    for papel in autor committer; do
        email="${!papel}"
        email="${email,,}"
        case "$email" in
            *@users.noreply.github.com | noreply@anthropic.com | noreply@github.com) ;;
            *)
                echo "autoria: commit ${hash:0:7} com e-mail de $papel fora da regra (e-mail omitido)."
                ruins=$((ruins + 1))
                ;;
        esac
    done
done < <(git log --format='%H %ae %ce' HEAD)

if [ "$ruins" -gt 0 ]; then
    echo "autoria: FALHOU ($ruins e-mail(s) fora da regra em $total commit(s))."
    exit 1
fi
echo "autoria: $total commit(s) com e-mails noreply."
