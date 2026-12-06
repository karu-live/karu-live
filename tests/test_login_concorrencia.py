"""Admissão concorrente antes do hash, sem HTTP nem rede."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event, Lock

import pytest

from karu import credenciais
from karu.autenticacao import Autenticador, EntradaRecusada, ExcessoDeTentativas
from karu.limite import LimiteTentativas, TentativaBloqueada
from karu.membros import Pessoa, criar_configuracao

SENHA = "senha-de-teste-valida"


def autenticar(tmp_path: Path) -> Autenticador:
    cofre = tmp_path / "cofre"
    criar_configuracao(
        cofre, [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuario {i}") for i in range(12)]
    )
    return Autenticador(cofre, tmp_path / "estado")


def tentar(auth: Autenticador, rota: str, pessoa: str, ip: str, senha: str = SENHA) -> None:
    if rota == "entrar":
        auth.entrar(pessoa, senha, lembrar=False, ip=ip)
    else:
        auth.primeiro_acesso(pessoa, "convite-invalido", senha, lembrar=False, ip=ip)


@pytest.mark.parametrize("rota", ["entrar", "primeiro_acesso"])
@pytest.mark.parametrize("diferentes", [False, True])
@pytest.mark.parametrize("existem", [False, True])
def test_rajada_admite_so_cinco_hashes_e_outro_ip_continua_livre(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rota: str, diferentes: bool, existem: bool
) -> None:
    auth = autenticar(tmp_path)
    inicio = Barrier(13)
    hashes_iniciados = Barrier(6)  # cinco admitidos e o teste
    liberar = Event()
    recusados = Event()
    trava = Lock()
    hashes = 0
    bloqueados = 0

    def hash_controlado(senha: str) -> None:
        nonlocal hashes
        if senha == "senha-em-outro-ip":
            return
        with trava:
            hashes += 1
        hashes_iniciados.wait(timeout=10)
        assert liberar.wait(timeout=10)

    def verificar(cofre: Path, pessoa: str, senha: str) -> None:
        hash_controlado(senha)

    def definir(cofre: Path, pessoa: str, convite: str, senha: str) -> int:
        hash_controlado(senha)
        raise credenciais.ConviteInvalido

    monkeypatch.setattr(credenciais, "verificar_senha", verificar)
    monkeypatch.setattr(credenciais, "definir_senha_com_convite", definir)
    monkeypatch.setattr(credenciais, "gastar_hash", hash_controlado)

    def pedido(indice: int) -> str:
        nonlocal bloqueados
        pessoa = f"{'usuario' if existem else 'ausente'}{indice if diferentes else 0}"
        inicio.wait(timeout=10)
        try:
            tentar(auth, rota, pessoa, "100.64.0.2")
        except ExcessoDeTentativas:
            with trava:
                bloqueados += 1
                if bloqueados == 7:
                    recusados.set()
            return "bloqueado"
        except EntradaRecusada:
            return "hash"
        raise AssertionError("Credencial inválida foi aceita")

    with ThreadPoolExecutor(max_workers=12) as pool:
        futuros = [pool.submit(pedido, i) for i in range(12)]
        try:
            inicio.wait(timeout=10)
            hashes_iniciados.wait(timeout=10)
            assert recusados.wait(timeout=10)
            # Mesmo identificador, outro IP: não há bloqueio global da pessoa.
            pessoa = "usuario0" if existem else "ausente0"
            with pytest.raises(EntradaRecusada):
                tentar(auth, rota, pessoa, "100.64.0.3", "senha-em-outro-ip")
            assert hashes == 5
        finally:
            liberar.set()
        resultados = [f.result(timeout=10) for f in futuros]
    assert resultados.count("hash") == 5
    assert resultados.count("bloqueado") == 7
    with pytest.raises(ExcessoDeTentativas):
        tentar(auth, rota, pessoa, "100.64.0.2")
    assert hashes == 5


@pytest.mark.parametrize("rota", ["entrar", "primeiro_acesso"])
@pytest.mark.parametrize("sucesso", [False, True])
def test_reserva_liberada_apos_acerto_ou_excecao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rota: str, sucesso: bool
) -> None:
    auth = autenticar(tmp_path)

    def verificar(cofre: Path, pessoa: str, senha: str) -> int:
        if not sucesso:
            raise OSError("Falha simulada")
        return 1

    def definir(cofre: Path, pessoa: str, convite: str, senha: str) -> int:
        return verificar(cofre, pessoa, senha)

    monkeypatch.setattr(credenciais, "verificar_senha", verificar)
    monkeypatch.setattr(credenciais, "definir_senha_com_convite", definir)
    for _ in range(12):
        if sucesso:
            tentar(auth, rota, "usuario0", "100.64.0.2")
        else:
            with pytest.raises(OSError, match="Falha simulada"):
                tentar(auth, rota, "usuario0", "100.64.0.2")
    assert all(c.em_andamento == 0 for c in auth._limite._chaves.values())


def test_validacao_de_senha_libera_reserva(tmp_path: Path) -> None:
    auth = autenticar(tmp_path)
    for _ in range(12):
        with pytest.raises(credenciais.SenhaInvalida):
            tentar(auth, "primeiro_acesso", "usuario0", "100.64.0.2", "curta")
    assert all(c.em_andamento == 0 and not c.erros for c in auth._limite._chaves.values())


def test_recusa_por_ip_desfaz_reserva_do_par() -> None:
    limite = LimiteTentativas(maximo=1)
    primeira = limite.reservar("par-a", "ip")
    with pytest.raises(TentativaBloqueada):
        limite.reservar("par-b", "ip")
    assert limite._chaves["par-b"].em_andamento == 0
    limite.finalizar(primeira, erro=False)
    segunda = limite.reservar("par-b", "ip")
    limite.finalizar(segunda, erro=False)
    limite.finalizar(segunda, erro=False)  # não decrementa duas vezes
    assert all(c.em_andamento == 0 for c in limite._chaves.values())


def test_reservas_vivas_resistem_a_expiracao_e_teto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("karu.limite.MAX_CHAVES", 2)
    agora = [0.0]
    limite = LimiteTentativas(maximo=1, agora=lambda: agora[0])
    reserva = limite.reservar("par", "ip")
    agora[0] = 7200.0
    with pytest.raises(TentativaBloqueada):
        limite.reservar("par", "ip")
    with pytest.raises(TentativaBloqueada):
        limite.reservar("outro-par", "outro-ip")
    assert len(limite._chaves) == 2
    limite.finalizar(reserva, erro=True)
    assert limite.espera("par", "ip") > 0


def test_erros_confirmados_e_reservas_somam_no_limite() -> None:
    limite = LimiteTentativas()
    for _ in range(4):
        reserva = limite.reservar("par", "ip")
        limite.finalizar(reserva, erro=True)
    ultima = limite.reservar("par", "ip")
    with pytest.raises(TentativaBloqueada):
        limite.reservar("outro-par", "ip")
    limite.finalizar(ultima, erro=True)
    assert limite.espera("par", "ip") == pytest.approx(30, abs=1)


def test_acerto_da_reserva_nao_apaga_erros_do_ip() -> None:
    limite = LimiteTentativas()
    for _ in range(4):
        reserva = limite.reservar("par", "ip")
        limite.finalizar(reserva, erro=True)
    acerto = limite.reservar("par", "ip")
    limite.finalizar(acerto, erro=False, acerto="par")
    assert not limite._chaves["par"].erros
    assert len(limite._chaves["ip"].erros) == 4
    erro = limite.reservar("par", "ip")
    limite.finalizar(erro, erro=True)
    assert limite.espera("par") == 0
    assert limite.espera("ip") > 0
