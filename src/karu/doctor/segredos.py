"""Valida a fonte, as permissões e o formato dos segredos sem exibir valores."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

from karu.doctor import permissoes
from karu.doctor.modelo import Item, aviso, erro, ok


def avaliar_segredo(
    id_: str,
    area: str,
    nome: str,
    variavel: str,
    arquivo: Path | None,
    cofre: Path,
    ambiente: Mapping[str, str],
    *,
    ausente: tuple[str, str],
    ler: Callable[[Path | None, Path, Mapping[str, str]], str],
    descrever: Callable[[str, str], str],
) -> Item:
    def formato_invalido() -> Item:
        return erro(id_, area, f"{nome}: configuração inválida.", ausente[1])

    if arquivo is None and ambiente.get(variavel, "").strip():
        try:
            segredo = ler(None, cofre, ambiente)
            mensagem = descrever(f"variável {variavel}", segredo)
        except ValueError:
            return formato_invalido()
        return ok(id_, area, mensagem)
    if arquivo is None:
        return aviso(id_, area, ausente[0], ausente[1])
    situacao = permissoes.olhar(arquivo)
    if not situacao.existe:
        return aviso(
            id_,
            area,
            f"{nome}: o arquivo indicado não existe.",
            "Confira o caminho (--chave-arquivo ou --token-arquivo) ou crie o arquivo com "
            "permissão 600.",
        )
    if situacao.e_link or not situacao.regular:
        return erro(
            id_,
            area,
            f"{nome}: o caminho indicado não é um arquivo comum (ou é um atalho).",
            "Aponte para o arquivo de verdade.",
        )
    if permissoes.dentro_de(arquivo, cofre):
        return erro(
            id_,
            area,
            f"{nome}: o arquivo está dentro do cofre, que é sincronizado.",
            "Mova o arquivo para fora do cofre (e fora do Syncthing) e ajuste o caminho.",
        )
    if not situacao.restrito:
        return erro(
            id_,
            area,
            f"{nome}: o arquivo está aberto para outros usuários (permissão "
            f"{permissoes.modo_texto(situacao.modo)}).",
            "Rode chmod 600 no arquivo informado.",
        )
    try:
        segredo = ler(arquivo, cofre, ambiente)
        mensagem = descrever("arquivo", segredo)
    except ValueError:
        return formato_invalido()
    return ok(id_, area, mensagem)
