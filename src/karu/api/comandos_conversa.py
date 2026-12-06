"""Executa os códigos do chat do Portal pelas mesmas portas de escrita do cofre."""

from karu.busca import Busca
from karu.credenciais import ErroCredenciais
from karu.escrita import Escritor
from karu.membros import ErroMembros, Pessoa
from karu.nucleo.cofre import AfazerComSegredo, AfazerInvalido, ReciboInexistente
from karu.telegram import textos
from karu.telegram.codigos import (
    SemListaDeCompras,
    anotar_compra,
    propor_anotacao,
    separar_anotacao,
)
from karu.telegram.datas import DataAmbigua


class ComandoInvalido(ValueError):
    """Mensagem pronta para exibir no chat, sem incluir os dados do pedido."""


def executar_comando(
    escritor: Escritor, busca: Busca, pessoa: Pessoa, acao: str, texto: str
) -> tuple[str, str | None, bool]:
    try:
        if acao == "anotar":
            alvo, corpo = separar_anotacao(texto)
            proposta, caminho = propor_anotacao(escritor, busca, pessoa, alvo, corpo)
            return textos.ANOTACAO_PROPOSTA.format(caminho=caminho), proposta, True
        if acao == "compra":
            if not texto:
                raise ComandoInvalido(textos.SEM_TEXTO_COMPRA)
            recibo = anotar_compra(escritor, pessoa, texto, canal="portal")
            return textos.COMPRA_ANOTADA.format(item=" ".join(texto.split())), recibo, False
        if not texto:
            raise ComandoInvalido(textos.SEM_TEXTO_TAREFA)
        gravada = escritor.anotar_tarefa(pessoa, texto)
        return f"Tarefa anotada em {gravada.caminho}.", gravada.recibo, False
    except ComandoInvalido:
        raise
    except SemListaDeCompras as erro:
        raise ComandoInvalido(textos.SEM_LISTA_DE_COMPRAS) from erro
    except DataAmbigua as erro:
        raise ComandoInvalido(textos.DATA_AMBIGUA) from erro
    except AfazerComSegredo as erro:
        raise ComandoInvalido(textos.TEXTO_COM_SEGREDO) from erro
    except AfazerInvalido as erro:
        raise ComandoInvalido(textos.TEXTO_LONGO) from erro
    except (OSError, ValueError, ErroMembros, ErroCredenciais) as erro:
        aviso = textos.ANOTACAO_INVALIDA if acao == "anotar" else textos.NAO_GUARDEI
        raise ComandoInvalido(aviso) from erro


def desfazer_comando(escritor: Escritor, pessoa: Pessoa, recibo: str, proposta: bool) -> None:
    nucleo = escritor.nucleo()
    if proposta:
        try:
            nucleo.recusar(recibo, por=pessoa.id)
            return
        except ReciboInexistente:
            for evento in nucleo.recibos():
                if evento.get("referencia") != recibo:
                    continue
                if evento["tipo"] == "recusar":
                    return
                if evento["tipo"] == "aprovar":
                    recibo = str(evento["id"])
                    break
            else:
                raise
    try:
        escritor.desfazer(pessoa, recibo)
    except ReciboInexistente:
        if not any(
            e.get("referencia") == recibo and e["tipo"] == "desfazer" for e in nucleo.recibos()
        ):
            raise
