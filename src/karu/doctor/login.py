"""O login: quem ainda não tem senha e os convites vencidos."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from karu.credenciais import ErroCredenciais, situacao_do_login
from karu.doctor.modelo import Item, aviso, erro, ok
from karu.membros import ErroMembros

AREA = "O login"


def verificar(cofre: Path, agora: datetime | None = None) -> list[Item]:
    momento = agora or datetime.now(UTC)
    try:
        situacoes = situacao_do_login(cofre)
    except (ErroCredenciais, ErroMembros, OSError):
        return [
            erro(
                "login.leitura",
                AREA,
                "Não consegui ler as credenciais do cofre.",
                "Confira o arquivo _karu/credenciais.json; se ele estragou, gere convites novos "
                "com `karu convite <id>`.",
            )
        ]
    sem_senha = [p for p, tem, _ in situacoes if not tem]
    vencidos = [p for p, _, expira in situacoes if expira is not None and expira <= momento]
    itens: list[Item] = []
    if sem_senha:
        itens.append(
            aviso(
                "login.sem_senha",
                AREA,
                f"{len(sem_senha)} pessoa(s) ainda não definiram a senha: {', '.join(sem_senha)}.",
                "Para cada uma, rode `karu convite <id>` e entregue o código.",
            )
        )
    else:
        itens.append(ok("login.sem_senha", AREA, "Todas as pessoas já têm senha."))
    if vencidos:
        itens.append(
            aviso(
                "login.convites_vencidos",
                AREA,
                f"O convite venceu para: {', '.join(vencidos)}.",
                "Rode `karu convite <id>` para gerar um novo (o código vale 7 dias).",
            )
        )
    else:
        itens.append(ok("login.convites_vencidos", AREA, "Nenhum convite vencido."))
    return itens
