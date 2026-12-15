"""`karu doctor`: o diagnóstico da instalação (Linux). Só leitura; sem rede, a não ser com `--rede`.

Um verificador por assunto (`cofre`, `login`, `estado`, `portal`, `ia`, `telegram`, `ambiente`,
`syncthing`, `dependencias`, `rede`); este módulo só os reúne. Nenhum verificador expõe chave,
token, senha, código nem o texto das notas, e um que falhe vira um item ❌ sem derrubar os outros.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from karu.doctor import (
    ambiente,
    backup,
    cofre,
    dependencias,
    estado,
    ia,
    login,
    portal,
    syncthing,
    telegram,
)
from karu.doctor import rede as conexao
from karu.doctor.modelo import Item, Nivel, Relatorio, erro
from karu.doctor.varredura import Varredura, varrer
from karu.sessoes import estado_padrao


@dataclass
class Opcoes:
    cofre: Path
    estado: Path | None = None
    portal: Path = Path("portal/dist")
    chave_arquivo: Path | None = None
    token_arquivo: Path | None = None
    rede: bool = False
    url_provedor: str = conexao.PROVEDOR_PADRAO
    ambiente: Mapping[str, str] | None = None
    agora: Callable[[], datetime] | None = None
    conectar: conexao.Conectar = conexao.conectar_tls
    sonda: Callable[[], dependencias.Sonda] = dependencias.sondar


def _seguro(id_: str, area: str, funcao: Callable[[], list[Item]]) -> list[Item]:
    """Um verificador que quebra não pode derrubar o diagnóstico (nem mostrar o motivo cru)."""
    try:
        return funcao()
    except Exception as problema:
        return [
            erro(
                f"{id_}.falha",
                area,
                "Não consegui fazer esta conferência.",
                "Rode de novo; se persistir, avise quem cuida do Karu.",
                type(problema).__name__,
            )
        ]


def executar(opcoes: Opcoes) -> Relatorio:
    momento = (opcoes.agora or (lambda: datetime.now(UTC)))()
    pasta_estado = opcoes.estado or estado_padrao()
    relatorio = Relatorio()
    varredura: Varredura | None = None
    if opcoes.cofre.is_dir():
        try:
            varredura = varrer(opcoes.cofre)
        except OSError:
            varredura = None
    itens_cofre, pessoas = cofre.verificar(opcoes.cofre, varredura)
    relatorio.itens += itens_cofre
    if pessoas is not None:
        relatorio.itens += _seguro(
            "login", login.AREA, lambda: login.verificar(opcoes.cofre, momento)
        )
    relatorio.itens += _seguro(
        "estado", estado.AREA, lambda: estado.verificar(opcoes.cofre, pasta_estado)
    )
    relatorio.itens += _seguro(
        "backup", backup.AREA, lambda: backup.verificar(opcoes.cofre, pasta_estado, momento)
    )
    relatorio.itens += _seguro("portal", portal.AREA, lambda: portal.verificar(opcoes.portal))
    relatorio.itens += _seguro(
        "ia",
        ia.AREA,
        lambda: ia.verificar(
            opcoes.cofre,
            pasta_estado,
            opcoes.chave_arquivo,
            momento.astimezone().date(),
            opcoes.ambiente,
        ),
    )
    relatorio.itens += _seguro(
        "telegram",
        telegram.AREA,
        lambda: telegram.verificar(opcoes.cofre, opcoes.token_arquivo, opcoes.ambiente),
    )
    relatorio.itens += _seguro(
        "ambiente", ambiente.AREA, lambda: ambiente.verificar(opcoes.cofre, pasta_estado)
    )
    relatorio.itens += _seguro(
        "dependencias", dependencias.AREA, lambda: dependencias.verificar(opcoes.sonda)
    )
    if varredura is not None:
        relatorio.itens += _seguro(
            "syncthing", syncthing.AREA, lambda: syncthing.verificar(opcoes.cofre, varredura)
        )
    if opcoes.rede:
        relatorio.itens += _seguro(
            "rede", conexao.AREA, lambda: conexao.verificar(opcoes.url_provedor, opcoes.conectar)
        )
    return relatorio


__all__ = ["Item", "Nivel", "Opcoes", "Relatorio", "executar"]
