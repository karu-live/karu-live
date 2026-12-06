"""Módulo de exemplo da fundação: prova que lint, tipos e testes estão ligados."""


def saudacao(nome: str) -> str:
    """Devolve a saudação do Karu para `nome`."""
    nome = nome.strip()
    if not nome:
        raise ValueError("nome vazio")
    return f"Olá, {nome}! 🦜"
