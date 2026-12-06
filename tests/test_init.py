"""`karu init` e a estrutura inicial de cada ambiente (sem rede; servidor só em memória)."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from karu import cli
from karu.busca import Busca
from karu.inicio import _criar_guia
from karu.membros import (
    ErroMembros,
    Pessoa,
    adicionar_pessoa,
    ambientes,
    conferir_cofre,
    criar_configuracao,
    ler_pessoas,
    nome_arquivo_tarefas,
    retirar_pessoa,
)
from karu.nucleo.cofre import Cofre
from tests.ajuda import SENHA, app_servidor, novo_cliente

RAIZ = Path(__file__).resolve().parents[1]
FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def _p(n: int) -> list[Pessoa]:
    return [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuario {i}") for i in range(1, n + 1)]


def _frontmatter(arquivo: Path) -> dict[str, object]:
    m = FRONT.match(arquivo.read_text(encoding="utf-8"))
    assert m
    dados = yaml.safe_load(m.group(1))
    assert isinstance(dados, dict)
    return dados


def _init(pasta: Path, *pessoas: str) -> int:
    args = ["init", str(pasta)]
    for p in pessoas:
        args.append(f"--pessoa={p}")
    return cli.principal(args)


def _init_e_codigos(
    pasta: Path, capsys: pytest.CaptureFixture[str], *pessoas: str
) -> dict[str, str]:
    """Roda `karu init` e lê da saída o código de cada pessoa (a única vez em que aparece)."""
    assert _init(pasta, *pessoas) == 0
    saida = capsys.readouterr().out
    achados = re.findall(r"\((\S+)\): ([A-Z2-9]{4}(?:-[A-Z2-9]{4}){3})", saida)
    assert len(achados) == len(pessoas)
    return dict(achados)


def primeiro_acesso(cliente: TestClient, pessoa: str, codigo: str) -> None:
    resposta = cliente.post(
        "/api/v1/sessao/primeiro-acesso",
        json={"pessoa": pessoa, "convite": codigo, "senha": SENHA},
    )
    assert resposta.status_code == 200, resposta.text


def _arvore(raiz: Path) -> list[str]:
    return sorted(str(p.relative_to(raiz)) for p in raiz.rglob("*"))


# ------------------------------------------------------------------ estrutura


def test_uma_pessoa_recebe_guia_no_compartilhado(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    assert _init(cofre, "usuario1:Usuario 1") == 0
    assert _arvore(cofre) == [
        "_karu",
        "_karu/credenciais.json",
        "_karu/karu.yaml",
        "compartilhado",
        "compartilhado/areas",
        "compartilhado/notas",
        "compartilhado/notas/sobre-o-karu.md",
        "compartilhado/projetos",
        "compartilhado/tarefas-comuns.md",
        "fontes",
        "inbox",
        "usuario1",
        "usuario1/areas",
        "usuario1/notas",
        "usuario1/projetos",
        "usuario1/tarefas.md",
    ]
    assert [a.nome for a in ambientes(cofre)] == ["usuario1", "compartilhado"]


def test_guia_empacotado_tem_contrato_de_nota_e_arara(tmp_path: Path) -> None:
    from karu.nucleo.cofre import _validar_criacao

    cofre = tmp_path / "cofre"
    assert _init(cofre, "usuario1:Um") == 0
    arquivo = cofre / "compartilhado" / "notas" / "sobre-o-karu.md"
    texto = arquivo.read_text(encoding="utf-8")
    meta = _frontmatter(arquivo)
    assert list(meta) == ["tipo", "ambiente", "autor", "criado", "origem"]
    assert meta["tipo"] == "nota"
    assert meta["ambiente"] == "compartilhado"
    assert meta["autor"] == "ia"
    assert meta["origem"] == "karu-guia-v0.1.0"
    assert "# O que é Karu\n\n![Karu dando oi](/marca/mascote.png)" in texto
    assert "## Nas minhas palavras\n\n## Complemento da IA" in texto
    assert "Esta página é o seu guia de entrada." in texto
    assert "[Sobre Karu](#/sobre-o-karu)" in texto
    assert arquivo.read_bytes() == (RAIZ / "src/karu/conteudo/sobre-o-karu.md").read_bytes()
    dados = arquivo.read_bytes()
    _validar_criacao(dados[: dados.index(b"\n---\n", 4) + 5])


def test_guia_existente_editado_nao_e_sobrescrito(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    assert _init(cofre, "usuario1:Um") == 0
    arquivo = cofre / "compartilhado" / "notas" / "sobre-o-karu.md"
    arquivo.write_bytes(arquivo.read_bytes() + b"\nTexto humano.\n")
    antes = arquivo.read_bytes()
    assert _criar_guia(cofre) is False
    assert arquivo.read_bytes() == antes


def test_busca_acha_guia_criado_pelo_init(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    assert _init(cofre, "usuario1:Um") == 0
    busca = Busca(cofre, tmp_path / "estado", intervalo=0)
    assert "compartilhado/notas/sobre-o-karu.md" in [r.caminho for r in busca.buscar("karu")]


def test_tres_pessoas_com_compartilhado(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    assert _init(cofre, "usuario1:Um", "usuario2:Dois", "usuario3:Três") == 0
    for amb in ("usuario1", "usuario2", "usuario3", "compartilhado"):
        for sub in ("areas", "notas", "projetos"):
            assert (cofre / amb / sub).is_dir()
        assert not (cofre / amb / "diario").exists()
    for amb in ("usuario1", "usuario2", "usuario3"):
        assert (cofre / amb / "tarefas.md").is_file()
        assert not (cofre / amb / "tarefas-comuns.md").exists()
    assert (cofre / "compartilhado" / "tarefas-comuns.md").is_file()
    assert not (cofre / "compartilhado" / "tarefas.md").exists()
    assert (cofre / "fontes").is_dir()
    assert (cofre / "inbox").is_dir()
    assert [a.nome for a in ambientes(cofre)] == [
        "usuario1",
        "usuario2",
        "usuario3",
        "compartilhado",
    ]
    assert conferir_cofre(cofre) == []


def test_nome_de_exibicao_fica_no_yaml_e_pasta_usa_o_id(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    assert _init(cofre, "ana-2:Ana Clara: a primeira") == 0
    pessoa = ler_pessoas(cofre)[0]
    assert (pessoa.id, pessoa.ambiente, pessoa.nome) == ("ana-2", "ana-2", "Ana Clara: a primeira")
    assert (cofre / "ana-2").is_dir()


# ------------------------------------------------------------------ arquivos de tarefas


def test_conteudo_do_arquivo_de_tarefas(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    _init(cofre, "usuario1:Um", "usuario2:Dois")
    pessoal = cofre / "usuario1" / "tarefas.md"
    comum = cofre / "compartilhado" / "tarefas-comuns.md"
    meta = _frontmatter(pessoal)
    assert list(meta) == ["tipo", "ambiente", "autor", "criado", "origem"]
    assert meta["tipo"] == "tarefas_avulsas"
    assert meta["ambiente"] == "usuario1"
    assert meta["autor"] == "ia"
    assert meta["origem"] == "karu-init"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", str(meta["criado"]))
    assert _frontmatter(comum)["ambiente"] == "compartilhado"
    texto = pessoal.read_text(encoding="utf-8")
    assert "\n# Tarefas\n" in texto
    assert "\n# Tarefas comuns\n" in comum.read_text(encoding="utf-8")
    assert "- [ ]" not in texto
    assert "Nas minhas palavras" not in texto
    assert "Nas minhas palavras" not in comum.read_text(encoding="utf-8")


def test_frontmatter_de_tarefas_passa_na_validacao_de_criacao_do_nucleo(tmp_path: Path) -> None:
    from karu.nucleo.cofre import _validar_criacao

    cofre = tmp_path / "cofre"
    _init(cofre, "usuario1:Um", "usuario2:Dois")
    for rel in ("usuario1/tarefas.md", "compartilhado/tarefas-comuns.md"):
        texto = (cofre / rel).read_bytes()
        _validar_criacao(texto[: texto.index(b"\n---\n", 4) + 5])


# ------------------------------------------------------------------ recusas


def test_recusa_pasta_nao_vazia_sem_criar_nada(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cofre = tmp_path / "cofre"
    cofre.mkdir()
    (cofre / "minha.md").write_text("meu texto", encoding="utf-8")
    assert _init(cofre, "usuario1:Um") == 2
    assert "não está vazia" in capsys.readouterr().err
    assert _arvore(cofre) == ["minha.md"]
    assert (cofre / "minha.md").read_text(encoding="utf-8") == "meu texto"


def test_aceita_pasta_existente_vazia(tmp_path: Path) -> None:
    cofre = tmp_path / "vazia"
    cofre.mkdir()
    assert _init(cofre, "usuario1:Um") == 0


def test_recusa_arquivo_como_destino(tmp_path: Path) -> None:
    arq = tmp_path / "arquivo"
    arq.write_text("x", encoding="utf-8")
    assert _init(arq, "usuario1:Um") == 2
    assert arq.read_text(encoding="utf-8") == "x"


def test_recusa_destino_symlink_mesmo_vazio(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    assert _init(link, "usuario1:Um") == 2
    assert list(real.iterdir()) == []


def test_recusa_symlink_no_caminho_do_destino(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    assert _init(link / "cofre", "usuario1:Um") == 2
    assert list(real.iterdir()) == []


def test_recusa_symlink_para_fora_dentro_de_pasta_vazia_nao_ocorre(tmp_path: Path) -> None:
    # destino com um link dentro conta como "não vazio": nada é criado nem seguido.
    fora = tmp_path / "fora"
    fora.mkdir()
    cofre = tmp_path / "cofre"
    cofre.mkdir()
    (cofre / "usuario1").symlink_to(fora, target_is_directory=True)
    assert _init(cofre, "usuario1:Um") == 2
    assert list(fora.iterdir()) == []


@pytest.mark.parametrize("reservado", ["compartilhado", "_karu", "fontes", "inbox"])
def test_recusa_identificador_reservado(
    tmp_path: Path, reservado: str, capsys: pytest.CaptureFixture[str]
) -> None:
    cofre = tmp_path / "cofre"
    assert _init(cofre, f"{reservado}:Alguém") == 2
    assert "reservado" in capsys.readouterr().err
    assert not cofre.exists()


@pytest.mark.parametrize(
    "texto",
    ["Usuario1:A", "usuário:A", "com espaço:A", "-x:A", "a/b:A", "..:A", ":A", "semdoispontos"],
)
def test_recusa_identificador_invalido(tmp_path: Path, texto: str) -> None:
    cofre = tmp_path / "cofre"
    assert _init(cofre, texto) == 2
    assert not cofre.exists()


def test_recusa_nome_vazio(tmp_path: Path) -> None:
    assert _init(tmp_path / "cofre", "usuario1:  ") == 2
    assert not (tmp_path / "cofre").exists()


def test_recusa_identificador_repetido(tmp_path: Path) -> None:
    assert _init(tmp_path / "cofre", "usuario1:A", "usuario1:B") == 2
    assert not (tmp_path / "cofre").exists()


def test_um_invalido_entre_validos_nao_cria_nada(tmp_path: Path) -> None:
    assert _init(tmp_path / "cofre", "usuario1:A", "usuario2:B", "Ruim:C") == 2
    assert not (tmp_path / "cofre").exists()


# ------------------------------------------------------------------ saída e interativo


def test_mostra_o_que_foi_criado_e_o_proximo_passo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cofre = tmp_path / "cofre"
    _init(cofre, "usuario1:Um")
    saida = capsys.readouterr().out
    assert "usuario1/tarefas.md" in saida
    assert "_karu/karu.yaml" in saida
    assert f"karu servir --cofre {cofre}" in saida


def _simular(monkeypatch: pytest.MonkeyPatch, respostas: list[str]) -> list[str]:
    perguntas: list[str] = []
    fila = iter(respostas)

    def falso(pergunta: str = "") -> str:
        perguntas.append(pergunta)
        return next(fila)

    monkeypatch.setattr("builtins.input", falso)
    return perguntas


def test_modo_interativo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cofre = tmp_path / "cofre"
    perguntas = _simular(monkeypatch, ["2", "usuario1", "Usuario 1", "usuario2", "Usuario 2"])
    assert cli.principal(["init", str(cofre)]) == 0
    assert "Quantas pessoas" in perguntas[0]
    assert [p.id for p in ler_pessoas(cofre)] == ["usuario1", "usuario2"]
    assert (cofre / "compartilhado" / "tarefas-comuns.md").is_file()
    assert "Próximo passo" in capsys.readouterr().out


def test_modo_interativo_repergunta_o_invalido(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cofre = tmp_path / "cofre"
    _simular(
        monkeypatch,
        [
            "abc",
            "0",
            "2",
            "Ana",
            "compartilhado",
            "usuario1",
            "",
            "Um",
            "usuario1",
            "usuario2",
            "D",
        ],
    )
    assert cli.principal(["init", str(cofre)]) == 0
    assert [p.id for p in ler_pessoas(cofre)] == ["usuario1", "usuario2"]
    erros = capsys.readouterr().out
    assert "reservado" in erros
    assert "repetido" in erros


def test_modo_interativo_interrompido_nao_cria_nada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre = tmp_path / "cofre"
    _simular(monkeypatch, ["2", "usuario1", "Um"])  # acaba: next() levanta StopIteration

    def fim(_: str = "") -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", fim)
    assert cli.principal(["init", str(cofre)]) == 2
    assert not cofre.exists()


def test_modo_interativo_nao_pergunta_se_a_pasta_esta_ocupada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cofre = tmp_path / "cofre"
    cofre.mkdir()
    (cofre / "x").write_text("x", encoding="utf-8")
    perguntas = _simular(monkeypatch, [])
    assert cli.principal(["init", str(cofre)]) == 2
    assert perguntas == []


# ------------------------------------------------------------------ núcleo de membros


def test_criar_configuracao_uma_pessoa_sem_compartilhado(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, _p(1))
    assert not (cofre / "compartilhado").exists()


def test_de_uma_para_duas_pessoas_nasce_o_compartilhado(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, _p(1))
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    for sub in ("areas", "notas", "projetos"):
        assert (cofre / "compartilhado" / sub).is_dir()
        assert (cofre / "usuario2" / sub).is_dir()
    assert (cofre / "compartilhado" / "tarefas-comuns.md").is_file()
    assert (cofre / "usuario2" / "tarefas.md").is_file()
    assert [a.nome for a in ambientes(cofre)] == ["usuario1", "usuario2", "compartilhado"]


def test_retirar_pessoa_nunca_apaga_nem_move_o_compartilhado(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, _p(2))
    (cofre / "compartilhado" / "notas" / "n.md").write_text("meu texto", encoding="utf-8")
    antes = _arvore(cofre)
    retirar_pessoa(cofre, "usuario2")
    assert _arvore(cofre) == antes
    assert (cofre / "compartilhado" / "notas" / "n.md").read_text(encoding="utf-8") == "meu texto"
    # com uma pessoa só, o compartilhado que já tem notas continua visível
    assert [a.nome for a in ambientes(cofre)] == ["usuario1", "compartilhado", "usuario2"]


def test_reativar_nao_sobrescreve_tarefas(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, _p(2))
    tarefas = cofre / "usuario2" / "tarefas.md"
    tarefas.write_bytes(b"minhas tarefas\r\n- [ ] pao\r\n")
    retirar_pessoa(cofre, "usuario2")
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    assert tarefas.read_bytes() == b"minhas tarefas\r\n- [ ] pao\r\n"


def test_nao_sobrescreve_tarefas_existentes_nem_do_compartilhado(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, _p(1))
    comum = cofre / "compartilhado"
    (comum).mkdir()
    (comum / "tarefas-comuns.md").write_bytes(b"dos dois")
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    assert (comum / "tarefas-comuns.md").read_bytes() == b"dos dois"


def test_tarefas_como_symlink_fica_intocado(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, _p(2))
    fora = tmp_path / "fora.txt"
    fora.write_bytes(b"fora")
    (cofre / "usuario2" / "tarefas.md").unlink()
    (cofre / "usuario2" / "tarefas.md").symlink_to(fora)
    retirar_pessoa(cofre, "usuario2")
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    assert fora.read_bytes() == b"fora"
    assert (cofre / "usuario2" / "tarefas.md").is_symlink()


def test_tarefas_como_symlink_pendurado_nao_cria_nada_fora(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, _p(2))
    alvo = tmp_path / "nao-existe.txt"
    (cofre / "usuario2" / "tarefas.md").unlink()
    (cofre / "usuario2" / "tarefas.md").symlink_to(alvo)
    retirar_pessoa(cofre, "usuario2")
    adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    assert not alvo.exists()


def test_compartilhado_symlink_e_recusado_ao_passar_para_duas_pessoas(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    criar_configuracao(cofre, _p(1))
    fora = tmp_path / "fora"
    fora.mkdir()
    (cofre / "compartilhado").symlink_to(fora, target_is_directory=True)
    with pytest.raises(ErroMembros, match="link simbólico"):
        adicionar_pessoa(cofre, "usuario2", "Usuario 2")
    assert list(fora.iterdir()) == []
    assert [p.id for p in ler_pessoas(cofre)] == ["usuario1"]


def test_identificador_reservado_na_api_de_membros(tmp_path: Path) -> None:
    for nome in ("compartilhado", "_karu", "fontes", "inbox"):
        with pytest.raises(ErroMembros, match=r"reservado|inválido"):
            adicionar_pessoa(_novo(tmp_path), nome, "X")


def _novo(tmp_path: Path) -> Path:
    cofre = tmp_path / "base"
    if not cofre.exists():
        criar_configuracao(cofre, _p(1))
    return cofre


# ------------------------------------------------------------------ servir e API


def test_cofre_gerado_e_aceito_pelo_servir_e_a_arvore_lista_tarefas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cofre = tmp_path / "cofre"
    codigos = _init_e_codigos(cofre, capsys, "usuario1:Um", "usuario2:Dois")
    portal = tmp_path / "dist"
    portal.mkdir()
    (portal / "index.html").write_text("<title>Karu</title>", encoding="utf-8")

    chamadas: list[object] = []
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: chamadas.append(app))
    estado = str(tmp_path / "estado")
    argv = ["servir", "--cofre", str(cofre), "--portal", str(portal), "--estado", estado]
    assert cli.principal(argv) == 0
    assert len(chamadas) == 1

    cliente = novo_cliente(app_servidor(cofre, portal))
    primeiro_acesso(cliente, "usuario1", codigos["usuario1"])
    arvore = cliente.get("/api/v1/cofre/arvore").json()
    por_nome = {a["nome"]: a for a in arvore["ambientes"]}
    assert list(por_nome) == ["usuario1", "usuario2", "compartilhado"]
    assert "usuario1/tarefas.md" in {n["caminho"] for n in por_nome["usuario1"]["notas"]}
    assert "compartilhado/tarefas-comuns.md" in {
        n["caminho"] for n in por_nome["compartilhado"]["notas"]
    }
    nota = cliente.get("/api/v1/cofre/nota", params={"caminho": "usuario1/tarefas.md"}).json()
    assert nota["frontmatter"]["tipo"] == "tarefas_avulsas"
    assert nota["frontmatter"]["autor"] == "ia"


def test_cofre_de_uma_pessoa_na_api_tem_compartilhado(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cofre = tmp_path / "cofre"
    codigos = _init_e_codigos(cofre, capsys, "usuario1:Um")
    portal = tmp_path / "dist"
    portal.mkdir()
    (portal / "index.html").write_text("x", encoding="utf-8")
    cliente = novo_cliente(app_servidor(cofre, portal))
    primeiro_acesso(cliente, "usuario1", codigos["usuario1"])
    nomes = [a["nome"] for a in cliente.get("/api/v1/cofre/arvore").json()["ambientes"]]
    assert nomes == ["usuario1", "compartilhado"]


def test_init_nao_escreve_fora_da_pasta(tmp_path: Path) -> None:
    base = tmp_path / "base"
    base.mkdir()
    (base / "vizinha.txt").write_text("v", encoding="utf-8")
    antes = _arvore(tmp_path)
    assert _init(base / "cofre", "usuario1:Um", "usuario2:Dois") == 0
    novos = [p for p in _arvore(tmp_path) if p not in antes]
    assert novos
    assert all(p.startswith(os.path.join("base", "cofre")) for p in novos)


# ------------------------------------------------------------------ anotar_afazer, mesmo arquivo


def _nucleo(tmp_path: Path) -> tuple[Cofre, Path]:
    cofre = tmp_path / "cofre"
    dados = tmp_path / "dados"
    dados.mkdir()
    _init(cofre, "usuario1:Um", "usuario2:Dois")
    return Cofre(cofre, dados), cofre


def test_um_so_lugar_decide_o_nome_do_arquivo() -> None:
    assert nome_arquivo_tarefas("usuario1") == "tarefas.md"
    assert nome_arquivo_tarefas("compartilhado") == "tarefas-comuns.md"
    for arquivo in (RAIZ / "src").rglob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        if arquivo.name != "membros.py":
            assert "tarefas.md" not in texto, arquivo
            assert "tarefas-comuns.md" not in texto, arquivo
        assert "tarefas_avulsas.md" not in texto, arquivo


def test_anotar_afazer_escreve_no_arquivo_criado_pelo_init(tmp_path: Path) -> None:
    nucleo, cofre = _nucleo(tmp_path)
    alvo = cofre / "usuario1" / "tarefas.md"
    antes = alvo.read_bytes()
    rid = nucleo.anotar_afazer("usuario1", "Comprar pão")
    depois = alvo.read_text(encoding="utf-8")
    assert depois.startswith(antes.decode("utf-8"))
    assert "## 📋 Afazeres Rápidos\n- [ ] Comprar pão\n" in depois
    assert not (cofre / "usuario1" / "tarefas_avulsas.md").exists()
    nucleo.desfazer(rid)
    atual = alvo.read_text(encoding="utf-8")
    assert "Comprar pão" not in atual
    assert atual.startswith(antes.decode("utf-8"))


def test_anotar_afazer_no_compartilhado_usa_tarefas_comuns(tmp_path: Path) -> None:
    nucleo, cofre = _nucleo(tmp_path)
    nucleo.anotar_afazer("compartilhado", "Pagar a luz")
    assert "- [ ] Pagar a luz" in (cofre / "compartilhado" / "tarefas-comuns.md").read_text(
        encoding="utf-8"
    )
    assert not (cofre / "compartilhado" / "tarefas.md").exists()


def test_anotar_afazer_cria_o_arquivo_no_formato_do_init(tmp_path: Path) -> None:
    nucleo, cofre = _nucleo(tmp_path)
    (cofre / "usuario1" / "tarefas.md").unlink()
    rid = nucleo.anotar_afazer("usuario1", "Comprar pão")
    alvo = cofre / "usuario1" / "tarefas.md"
    meta = _frontmatter(alvo)
    assert list(meta) == ["tipo", "ambiente", "autor", "criado", "origem"]
    assert (meta["tipo"], meta["ambiente"], meta["autor"]) == ("tarefas_avulsas", "usuario1", "ia")
    assert meta["origem"] == "afazer"
    texto = alvo.read_text(encoding="utf-8")
    assert "\n# Tarefas\n" in texto
    assert "- [ ] Comprar pão" in texto
    nucleo.desfazer(rid)
    assert "Comprar pão" not in alvo.read_text(encoding="utf-8")
