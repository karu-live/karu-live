"""O cofre: a pasta, a configuração, as pessoas e ambientes, links, permissões e as notas."""

from __future__ import annotations

from pathlib import Path

from karu.doctor import permissoes
from karu.doctor.modelo import Item, aviso, erro, ok
from karu.doctor.varredura import Varredura
from karu.membros import SUBPASTAS, ErroMembros, Pessoa, ambientes, conferir_cofre, ler_pessoas

AREA = "O cofre"
MAXIMO_LISTADO = 5


def verificar(cofre: Path, varredura: Varredura | None) -> tuple[list[Item], list[Pessoa] | None]:
    """Os itens do cofre e as pessoas (ou `None` se o cofre não abre: o resto não segue)."""
    if not cofre.is_dir():
        return [
            erro(
                "cofre.pasta",
                AREA,
                "A pasta do cofre não existe.",
                "Confira o caminho de --cofre, ou crie um cofre com `karu init <pasta>`.",
            )
        ], None
    itens = [ok("cofre.pasta", AREA, "A pasta do cofre existe.")]
    try:
        pessoas = ler_pessoas(cofre)
    except (ErroMembros, OSError) as problema:
        itens.append(
            erro(
                "cofre.config",
                AREA,
                "Não consegui ler a configuração do cofre (_karu/karu.yaml).",
                "Confira se a pasta é um cofre do Karu; para um cofre novo, use `karu init`.",
                str(problema)[:200],
            )
        )
        return itens, None
    nomes = ", ".join(p.nome for p in pessoas)
    itens.append(
        ok("cofre.config", AREA, f"Configuração válida: {len(pessoas)} pessoa(s) ({nomes}).")
    )
    itens += _ambientes(cofre, pessoas)
    itens += _divergencias(cofre)
    if varredura is not None:
        itens += _links(varredura)
        itens.append(ok("cofre.notas", AREA, f"{varredura.notas} nota(s) no cofre."))
        if varredura.truncada:
            itens.append(
                aviso(
                    "cofre.varredura",
                    AREA,
                    "O cofre é tão grande que eu parei de contar antes do fim.",
                    "Isso não atrapalha o uso; o resto do diagnóstico segue valendo.",
                )
            )
    itens += _permissoes(cofre)
    return itens, pessoas


def _ambientes(cofre: Path, pessoas: list[Pessoa]) -> list[Item]:
    faltando = [
        f"{p.ambiente}/{sub}"
        for p in pessoas
        for sub in SUBPASTAS
        if not (cofre / p.ambiente / sub).is_dir()
    ]
    itens: list[Item] = []
    if faltando:
        itens.append(
            aviso(
                "cofre.ambientes",
                AREA,
                f"Faltam {len(faltando)} subpasta(s) dos ambientes (notas, projetos ou áreas).",
                "Se o cofre está sincronizando, espere terminar; senão, crie as pastas que "
                "faltam ou restaure o backup.",
                *faltando[:MAXIMO_LISTADO],
            )
        )
    else:
        itens.append(ok("cofre.ambientes", AREA, "Cada pessoa tem o seu ambiente, com as pastas."))
    try:
        arquivados = [a.nome for a in ambientes(cofre) if a.estado == "arquivado"]
    except (ErroMembros, OSError):
        arquivados = []
    if arquivados:
        itens.append(
            ok(
                "cofre.arquivados",
                AREA,
                f"{len(arquivados)} ambiente(s) arquivado(s) (só leitura): "
                + ", ".join(arquivados)
                + ".",
            )
        )
    return itens


def _divergencias(cofre: Path) -> list[Item]:
    try:
        achadas = conferir_cofre(cofre)
    except (ErroMembros, OSError):
        return [
            aviso(
                "cofre.notas_e_pastas",
                AREA,
                "Não consegui comparar as notas com as pastas.",
                "Rode de novo; se persistir, confira as permissões do cofre.",
            )
        ]
    if not achadas:
        return [
            ok("cofre.notas_e_pastas", AREA, "O campo `ambiente` das notas bate com as pastas.")
        ]
    return [
        aviso(
            "cofre.notas_e_pastas",
            AREA,
            f"{len(achadas)} nota(s) com o campo `ambiente` diferente da pasta.",
            "Abra essas notas e corrija o `ambiente` do frontmatter (ou mova a nota).",
            *[d.caminho for d in achadas[:MAXIMO_LISTADO]],
        )
    ]


def _links(varredura: Varredura) -> list[Item]:
    if not varredura.links_para_fora:
        return [ok("cofre.links", AREA, "Nenhum atalho (symlink) sai do cofre.")]
    return [
        erro(
            "cofre.links",
            AREA,
            f"{len(varredura.links_para_fora)} atalho(s) apontam para fora do cofre.",
            "Remova esses atalhos: o Karu nunca os segue, e eles podem esconder notas.",
            *varredura.links_para_fora[:MAXIMO_LISTADO],
        )
    ]


def _permissoes(cofre: Path) -> list[Item]:
    itens: list[Item] = []
    config = cofre / "_karu"
    credenciais = permissoes.olhar(config / "credenciais.json")
    if not credenciais.existe:
        itens.append(
            ok("cofre.credenciais", AREA, "Ainda não há senhas definidas (credenciais.json).")
        )
    elif credenciais.e_link or not credenciais.regular:
        itens.append(
            erro(
                "cofre.credenciais",
                AREA,
                "O arquivo de credenciais não é um arquivo comum.",
                "Apague o atalho e restaure credenciais.json do backup, ou gere convites novos.",
            )
        )
    elif not credenciais.restrito:
        itens.append(
            erro(
                "cofre.credenciais",
                AREA,
                f"As credenciais estão abertas demais (permissão "
                f"{permissoes.modo_texto(credenciais.modo)}).",
                f"Rode: chmod 600 {config / 'credenciais.json'}",
            )
        )
    else:
        itens.append(ok("cofre.credenciais", AREA, "As credenciais têm permissão restrita (600)."))
    telegram = permissoes.olhar(config / "telegram.json")
    if telegram.existe and (telegram.e_link or not telegram.restrito):
        itens.append(
            aviso(
                "cofre.telegram_permissao",
                AREA,
                "O arquivo do vínculo com o Telegram está aberto demais.",
                f"Rode: chmod 600 {config / 'telegram.json'}",
            )
        )
    recibos = permissoes.olhar(config / "recibos")
    if recibos.existe:
        if recibos.e_link or recibos.grupo_ou_outros_escrevem:
            itens.append(
                erro(
                    "cofre.recibos",
                    AREA,
                    "A pasta dos recibos aceita escrita de outros usuários.",
                    f"Rode: chmod 700 {config / 'recibos'}",
                )
            )
        elif recibos.grupo_ou_outros_leem:
            itens.append(
                aviso(
                    "cofre.recibos",
                    AREA,
                    "Os recibos (que guardam o antes e o depois das notas) podem ser "
                    "lidos por outros usuários.",
                    f"Rode: chmod 700 {config / 'recibos'}",
                )
            )
        else:
            itens.append(ok("cofre.recibos", AREA, "A pasta dos recibos tem permissão restrita."))
    return itens
