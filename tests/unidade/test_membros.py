"""Pessoas e ambientes como configuração: validação, adicionar, retirar, 1 e 6, conferência."""

import hashlib
import os
from pathlib import Path

import pytest
import yaml

from karu import membros
from karu.membros import (
    COMPARTILHADO,
    ErroMembros,
    Pessoa,
    adicionar_pessoa,
    ambientes,
    caminho_config,
    conferir_cofre,
    criar_configuracao,
    ler_dono,
    ler_pessoas,
    retirar_pessoa,
)

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "cofre-exemplo"


def _pessoas(n: int) -> list[Pessoa]:
    return [Pessoa(f"usuario{i}", f"usuario{i}", f"Usuário {i}") for i in range(1, n + 1)]


def _nota(cofre: Path, rel: str, ambiente: str | None, corpo: str = "texto") -> Path:
    arq = cofre / rel
    arq.parent.mkdir(parents=True, exist_ok=True)
    fm = f"ambiente: {ambiente}\n" if ambiente is not None else ""
    arq.write_text(f"---\ntipo: nota\n{fm}autor: x\n---\n\n# T\n\n{corpo}\n", encoding="utf-8")
    return arq


def _impressao(cofre: Path) -> dict[str, str]:
    """Hash de todo arquivo fora de `_karu`: prova byte a byte que as notas não mudaram."""
    return {
        p.relative_to(cofre).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(cofre.rglob("*"))
        if p.is_file() and "_karu" not in p.relative_to(cofre).parts
    }


def _escrever_yaml(cofre: Path, dados: object) -> None:
    arq = caminho_config(cofre)
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")


@pytest.fixture
def cofre(tmp_path: Path) -> Path:
    c = tmp_path / "cofre"
    criar_configuracao(c, _pessoas(2))
    return c


# ------------------------------------------------------------------ leitura e validação


def test_le_a_configuracao_do_cofre_de_exemplo() -> None:
    pessoas = ler_pessoas(FIXTURE)
    assert [p.ambiente for p in pessoas] == ["usuario1", "usuario2", "usuario3"]
    nomes = [a.nome for a in ambientes(FIXTURE)]
    assert nomes == ["usuario1", "usuario2", "usuario3", COMPARTILHADO]


def test_cofre_de_exemplo_nao_tem_divergencias() -> None:
    assert conferir_cofre(FIXTURE) == []


def test_configuracao_ausente(tmp_path: Path) -> None:
    with pytest.raises(ErroMembros, match="configuração ausente"):
        ler_pessoas(tmp_path)


@pytest.mark.parametrize(
    ("dados", "trecho"),
    [
        (["lista", "na", "raiz"], "formato inválido"),
        ({"pessoas": []}, "versão do formato"),
        ({"versao": 2, "pessoas": []}, "versão do formato"),
        ({"versao": True, "pessoas": []}, "versão do formato"),
        ({"versao": 1.0, "pessoas": []}, "versão do formato"),
        ({"versao": "1", "pessoas": []}, "versão do formato"),
        ({"versao": 1, "pessoas": "x"}, "precisa ser uma lista"),
        ({"versao": 1, "extra": 1, "pessoas": []}, "campos desconhecidos"),
        ({"versao": 1, "pessoas": []}, "pelo menos uma pessoa"),
        ({"versao": 1}, "pelo menos uma pessoa"),
        ({"versao": 1, "pessoas": ["x"]}, "esperado um bloco"),
        ({"versao": 1, "pessoas": [{"id": "a", "ambiente": "a"}]}, "faltam os campos"),
        (
            {"versao": 1, "pessoas": [{"id": "a", "ambiente": "a", "nome": "A", "x": 1}]},
            "campos desconhecidos",
        ),
        ({"versao": 1, "pessoas": [{"id": 7, "ambiente": "a", "nome": "A"}]}, "id inválido"),
        ({"versao": 1, "pessoas": [{"id": "A b", "ambiente": "a", "nome": "A"}]}, "id inválido"),
        (
            {"versao": 1, "pessoas": [{"id": "a", "ambiente": "a", "nome": "  "}]},
            "nome de exibição",
        ),
        ({"versao": 1, "pessoas": [{"id": "a", "ambiente": "A", "nome": "A"}]}, "nome de ambiente"),
        (
            {"versao": 1, "pessoas": [{"id": "a", "ambiente": "-a", "nome": "A"}]},
            "nome de ambiente",
        ),
        (
            {"versao": 1, "pessoas": [{"id": "a", "ambiente": "a b", "nome": "A"}]},
            "nome de ambiente",
        ),
        (
            {"versao": 1, "pessoas": [{"id": "a", "ambiente": "a/b", "nome": "A"}]},
            "nome de ambiente",
        ),
        (
            {"versao": 1, "pessoas": [{"id": "a", "ambiente": "..", "nome": "A"}]},
            "nome de ambiente",
        ),
        (
            {"versao": 1, "pessoas": [{"id": "a", "ambiente": "ação", "nome": "A"}]},
            "nome de ambiente",
        ),
        (
            {"versao": 1, "pessoas": [{"id": "a", "ambiente": False, "nome": "A"}]},
            "nome de ambiente",
        ),
        (
            {"versao": 1, "pessoas": [{"id": "a", "ambiente": "compartilhado", "nome": "A"}]},
            "reservado",
        ),
        ({"versao": 1, "pessoas": [{"id": "a", "ambiente": "inbox", "nome": "A"}]}, "reservado"),
        ({"versao": 1, "pessoas": [{"id": "a", "ambiente": "fontes", "nome": "A"}]}, "reservado"),
        (
            {
                "versao": 1,
                "pessoas": [
                    {"id": "a", "ambiente": "a", "nome": "A"},
                    {"id": "a", "ambiente": "b", "nome": "B"},
                ],
            },
            "id repetido",
        ),
        (
            {
                "versao": 1,
                "pessoas": [
                    {"id": "a", "ambiente": "a", "nome": "A"},
                    {"id": "b", "ambiente": "a", "nome": "B"},
                ],
            },
            "ambiente repetido",
        ),
    ],
)
def test_erros_de_validacao(tmp_path: Path, dados: object, trecho: str) -> None:
    for nome in ("a", "b", COMPARTILHADO):
        (tmp_path / nome).mkdir()
    _escrever_yaml(tmp_path, dados)
    with pytest.raises(ErroMembros, match=trecho):
        ler_pessoas(tmp_path)


def test_yaml_quebrado(tmp_path: Path) -> None:
    caminho_config(tmp_path).parent.mkdir(parents=True)
    caminho_config(tmp_path).write_text("versao: [1\n  pessoas: {", encoding="utf-8")
    with pytest.raises(ErroMembros, match="não é um yaml válido"):
        ler_pessoas(tmp_path)


def test_pasta_do_ambiente_inexistente(tmp_path: Path) -> None:
    _escrever_yaml(tmp_path, {"versao": 1, "pessoas": [{"id": "a", "ambiente": "a", "nome": "A"}]})
    with pytest.raises(ErroMembros, match="pasta do ambiente 'a'"):
        ler_pessoas(tmp_path)


# ------------------------------------------------------------------ adicionar


def test_adicionar_cria_pastas_e_grava_o_yaml(cofre: Path) -> None:
    nova = adicionar_pessoa(cofre, "novo-membro", "Novo Membro")
    assert nova == Pessoa("novo-membro", "novo-membro", "Novo Membro")
    for sub in ("notas", "projetos", "areas"):
        assert (cofre / "novo-membro" / sub).is_dir()
    assert [p.id for p in ler_pessoas(cofre)] == ["usuario1", "usuario2", "novo-membro"]


def test_adicionar_com_id_proprio(cofre: Path) -> None:
    adicionar_pessoa(cofre, "pessoa-x", "X", id="id-x")
    assert ler_pessoas(cofre)[-1] == Pessoa("id-x", "pessoa-x", "X")


@pytest.mark.parametrize(
    ("ambiente", "id_", "trecho"),
    [
        ("usuario1", "novo", "ambiente repetido"),
        ("novo", "usuario1", "id repetido"),
        ("compartilhado", None, "reservado"),
        ("Maiúscula", None, "inválido"),
    ],
)
def test_adicionar_recusado_nao_muda_nada(
    cofre: Path, ambiente: str, id_: str | None, trecho: str
) -> None:
    antes = (caminho_config(cofre).read_bytes(), sorted(cofre.rglob("*")))
    with pytest.raises(ErroMembros, match=trecho):
        adicionar_pessoa(cofre, ambiente, "N", id=id_)
    assert (caminho_config(cofre).read_bytes(), sorted(cofre.rglob("*"))) == antes


def test_gravacao_atomica_nao_deixa_temporario_e_preserva_o_yaml_se_falhar(
    cofre: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    antes = caminho_config(cofre).read_bytes()

    def falha(*_args: object, **_kwargs: object) -> None:
        raise OSError("disco cheio")

    monkeypatch.setattr(membros.os, "replace", falha)
    with pytest.raises(OSError, match="disco cheio"):
        adicionar_pessoa(cofre, "novo", "N")
    assert caminho_config(cofre).read_bytes() == antes
    assert list(caminho_config(cofre).parent.glob(".karu.yaml.*")) == []


def test_adicionar_nao_deixa_temporarios(cofre: Path) -> None:
    adicionar_pessoa(cofre, "novo", "N")
    assert [p.name for p in caminho_config(cofre).parent.iterdir()] == ["karu.yaml"]


# ------------------------------------------------------------------ retirar


def test_retirar_so_mexe_no_yaml_e_as_notas_ficam_intactas_byte_a_byte(cofre: Path) -> None:
    _nota(cofre, "usuario1/notas/Minha nota.md", "usuario1", "acentuação ção\n\ttab")
    _nota(cofre, "usuario2/projetos/P.md", "usuario2")
    _nota(cofre, "compartilhado/notas/C.md", "compartilhado")
    _nota(cofre, "inbox/captura.md", "usuario1")
    (cofre / "usuario1" / "notas" / "binario.bin").write_bytes(b"\x00\xff\x01")
    antes = _impressao(cofre)

    retirada = retirar_pessoa(cofre, "usuario1")

    assert retirada.id == "usuario1"
    assert _impressao(cofre) == antes  # nada apagado, movido ou alterado fora do yaml
    assert (cofre / "usuario1" / "notas" / "Minha nota.md").is_file()
    assert [p.id for p in ler_pessoas(cofre)] == ["usuario2"]


def test_pessoa_retirada_vira_ambiente_arquivado(cofre: Path) -> None:
    retirar_pessoa(cofre, "usuario1")
    por_nome = {a.nome: a.estado for a in ambientes(cofre)}
    assert por_nome == {
        "usuario2": "pessoa",
        COMPARTILHADO: "compartilhado",
        "usuario1": "arquivado",
    }


def test_nota_de_ambiente_arquivado_nao_e_divergencia(cofre: Path) -> None:
    _nota(cofre, "usuario1/notas/A.md", "usuario1")
    _nota(cofre, "inbox/c.md", "usuario1")
    retirar_pessoa(cofre, "usuario1")
    assert conferir_cofre(cofre) == []


def test_ambiente_arquivado_e_historico_so_acusa_o_que_sai_da_configuracao(cofre: Path) -> None:
    # Pasta arquivada guarda notas de origens variadas, algumas sem frontmatter.
    (cofre / "arquivo").mkdir()
    _nota(cofre, "arquivo/de-outro-ambiente.md", "usuario2")
    _nota(cofre, "arquivo/sem-campo.md", None)
    (cofre / "arquivo" / "sem-frontmatter.md").write_text("só texto", encoding="utf-8")
    assert conferir_cofre(cofre) == []

    _nota(cofre, "arquivo/fantasma.md", "ninguem")
    (cofre / "arquivo" / "binaria.md").write_bytes(b"\xff\xfe\x00")
    achadas = {(d.caminho, d.motivo) for d in conferir_cofre(cofre)}
    assert achadas == {
        ("arquivo/fantasma.md", "fora_da_configuracao"),
        ("arquivo/binaria.md", "ilegivel"),
    }


def test_retirar_id_inexistente_e_ultima_pessoa(cofre: Path) -> None:
    with pytest.raises(ErroMembros, match="não há pessoa"):
        retirar_pessoa(cofre, "ninguem")
    retirar_pessoa(cofre, "usuario1")
    with pytest.raises(ErroMembros, match="última pessoa"):
        retirar_pessoa(cofre, "usuario2")
    assert [p.id for p in ler_pessoas(cofre)] == ["usuario2"]


def test_readicionar_pessoa_arquivada_reativa_sem_tocar_nas_notas(cofre: Path) -> None:
    _nota(cofre, "usuario1/notas/A.md", "usuario1")
    (cofre / "usuario1" / "areas").rmdir()  # subpasta faltando: será recriada
    retirar_pessoa(cofre, "usuario1")
    antes = _impressao(cofre)
    adicionar_pessoa(cofre, "usuario1", "Usuário 1")
    assert (cofre / "usuario1" / "areas").is_dir()
    assert _impressao(cofre) == antes
    assert {a.nome: a.estado for a in ambientes(cofre)}["usuario1"] == "pessoa"


# ------------------------------------------------------------------ 1 e 6 pessoas


@pytest.mark.parametrize("quantas", [1, 6])
def test_cofre_com_uma_e_com_seis_pessoas(tmp_path: Path, quantas: int) -> None:
    c = tmp_path / "c"
    criar_configuracao(c, _pessoas(quantas))
    for p in _pessoas(quantas):
        _nota(c, f"{p.ambiente}/notas/N.md", p.ambiente)
    _nota(c, "compartilhado/notas/N.md", "compartilhado")

    assert [p.ambiente for p in ler_pessoas(c)] == [p.ambiente for p in _pessoas(quantas)]
    assert [a.nome for a in ambientes(c)] == [
        *(p.ambiente for p in _pessoas(quantas)),
        COMPARTILHADO,
    ]
    assert conferir_cofre(c) == []
    adicionar_pessoa(c, "mais-uma", "Mais Uma")
    assert len(ler_pessoas(c)) == quantas + 1


def test_sem_limite_superior_de_pessoas(tmp_path: Path) -> None:
    c = tmp_path / "c"
    criar_configuracao(c, _pessoas(60))
    assert len(ler_pessoas(c)) == 60


def test_criar_configuracao_recusa_cofre_que_ja_tem(cofre: Path) -> None:
    with pytest.raises(ErroMembros, match="já tem configuração"):
        criar_configuracao(cofre, _pessoas(1))


# ------------------------------------------------------------------ conferência


def test_conferir_acusa_cada_tipo_de_divergencia_sem_corrigir(cofre: Path) -> None:
    _nota(cofre, "usuario1/notas/ok.md", "usuario1")
    _nota(cofre, "usuario1/notas/outra-pasta.md", "usuario2")
    _nota(cofre, "usuario1/notas/sem-campo.md", None)
    _nota(cofre, "inbox/desconhecido.md", "fantasma")
    _nota(cofre, "inbox/ok.md", "usuario2")
    _nota(cofre, "fontes/sem-campo.md", None)
    (cofre / "compartilhado" / "notas").mkdir(parents=True, exist_ok=True)
    (cofre / "compartilhado" / "notas" / "binaria.md").write_bytes(b"\xff\xfe\x00")
    antes = _impressao(cofre)

    achadas = {(d.caminho, d.motivo, d.declarado, d.esperado) for d in conferir_cofre(cofre)}

    assert achadas == {
        ("usuario1/notas/outra-pasta.md", "pasta_diferente", "usuario2", "usuario1"),
        ("usuario1/notas/sem-campo.md", "sem_ambiente", None, "usuario1"),
        ("inbox/desconhecido.md", "fora_da_configuracao", "fantasma", None),
        ("fontes/sem-campo.md", "sem_ambiente", None, None),
        ("compartilhado/notas/binaria.md", "ilegivel", None, "compartilhado"),
    }
    assert _impressao(cofre) == antes  # só acusa, nunca corrige


def test_conferir_ignora_a_pasta_de_configuracao(cofre: Path) -> None:
    (cofre / "_karu" / "leia.md").write_text("sem frontmatter", encoding="utf-8")
    assert conferir_cofre(cofre) == []


# ---- R1 / F1: validação na API pública


def _arvore(raiz: Path) -> list[str]:
    return sorted(p.relative_to(raiz).as_posix() for p in raiz.rglob("*"))


@pytest.mark.parametrize(
    ("pessoa", "trecho"),
    [
        (Pessoa("usuario1", "../fora", "U"), "nome de ambiente"),
        (Pessoa("usuario1", "/tmp/absoluto", "U"), "nome de ambiente"),
        (Pessoa("usuario1", "a/b", "U"), "nome de ambiente"),
        (Pessoa("usuario1", "..", "U"), "nome de ambiente"),
        (Pessoa("usuario1", "a\nb", "U"), "nome de ambiente"),
        (Pessoa("usuario1", "inbox", "U"), "reservado"),
        (Pessoa("usuario1", "fontes", "U"), "reservado"),
        (Pessoa("usuario1", "compartilhado", "U"), "reservado"),
        (Pessoa("usuario1", "Maiúscula", "U"), "nome de ambiente"),
        (Pessoa("usuario1", "", "U"), "nome de ambiente"),
        (Pessoa("../fora", "usuario1", "U"), "id inválido"),
        (Pessoa("", "usuario1", "U"), "id inválido"),
        (Pessoa("Id Ruim", "usuario1", "U"), "id inválido"),
        (Pessoa("usuario1", "usuario1", ""), "nome de exibição"),
        (Pessoa("usuario1", "usuario1", "   "), "nome de exibição"),
        (Pessoa("usuario1", "usuario1", 7), "nome de exibição"),  # type: ignore[arg-type]
        (Pessoa(None, "usuario1", "U"), "id inválido"),  # type: ignore[arg-type]
        (Pessoa("usuario1", None, "U"), "nome de ambiente"),  # type: ignore[arg-type]
    ],
)
def test_criar_configuracao_valida_tudo_antes_de_criar_qualquer_coisa(
    tmp_path: Path, pessoa: Pessoa, trecho: str
) -> None:
    base = tmp_path / "base"
    cofre = base / "cofre"
    base.mkdir()
    antes = _arvore(tmp_path)
    with pytest.raises(ErroMembros, match=trecho):
        criar_configuracao(cofre, [pessoa])
    assert _arvore(tmp_path) == antes  # nem o cofre, nem pasta externa, nem o yaml


def test_traversal_na_inicializacao_nao_cria_pasta_fora_do_cofre(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    with pytest.raises(ErroMembros):
        criar_configuracao(cofre, [Pessoa("usuario1", "../fora", "U")])
    assert not (tmp_path / "fora").exists()
    assert not cofre.exists()


def test_uma_pessoa_invalida_entre_validas_nao_cria_as_validas(tmp_path: Path) -> None:
    cofre = tmp_path / "cofre"
    with pytest.raises(ErroMembros, match="reservado"):
        criar_configuracao(cofre, [*_pessoas(2), Pessoa("x", "inbox", "X")])
    assert not cofre.exists()


def test_adicionar_valida_antes_de_criar_pastas(cofre: Path) -> None:
    antes = _arvore(cofre.parent)
    for ambiente in ("../fora", "/tmp/abs", "inbox"):
        with pytest.raises(ErroMembros):
            adicionar_pessoa(cofre, ambiente, "N")
    with pytest.raises(ErroMembros, match="nome de exibição"):
        adicionar_pessoa(cofre, "valido", " ")
    assert _arvore(cofre.parent) == antes


# ---- R1 / F2: symlinks


@pytest.fixture
def externo(tmp_path: Path) -> Path:
    alvo = tmp_path / "externo"
    alvo.mkdir()
    (alvo / "intocado.txt").write_text("fora do cofre", encoding="utf-8")
    return alvo


def test_ambiente_arquivado_que_e_symlink_nao_cria_subpastas_fora(
    cofre: Path, externo: Path
) -> None:
    os.symlink(externo, cofre / "link")
    antes = _arvore(externo)
    with pytest.raises(ErroMembros, match="link simbólico"):
        adicionar_pessoa(cofre, "link", "L")
    assert _arvore(externo) == antes
    assert [p.id for p in ler_pessoas(cofre)] == ["usuario1", "usuario2"]


def test_symlink_nao_e_listado_como_ambiente_arquivado(cofre: Path, externo: Path) -> None:
    os.symlink(externo, cofre / "link")
    assert "link" not in [a.nome for a in ambientes(cofre)]
    assert [(d.caminho, d.motivo) for d in conferir_cofre(cofre)] == []  # `link` não é ambiente


def test_pasta_de_configuracao_symlink_nao_le_nem_escreve_o_yaml_externo(
    cofre: Path, externo: Path
) -> None:
    config = cofre / "_karu"
    (externo / "karu.yaml").write_bytes(caminho_config(cofre).read_bytes())
    for f in config.iterdir():
        f.unlink()
    config.rmdir()
    os.symlink(externo, config)
    bytes_antes = (externo / "karu.yaml").read_bytes()
    for operacao in (
        lambda: adicionar_pessoa(cofre, "novo", "N"),
        lambda: retirar_pessoa(cofre, "usuario1"),
        lambda: ler_pessoas(cofre),
    ):
        with pytest.raises(ErroMembros, match="link simbólico"):
            operacao()
    assert (externo / "karu.yaml").read_bytes() == bytes_antes
    assert _arvore(externo) == ["intocado.txt", "karu.yaml"]
    assert not (cofre / "novo").exists()


def test_arquivo_de_configuracao_symlink_e_recusado(cofre: Path, externo: Path) -> None:
    real = externo / "outro.yaml"
    real.write_bytes(caminho_config(cofre).read_bytes())
    caminho_config(cofre).unlink()
    os.symlink(real, caminho_config(cofre))
    with pytest.raises(ErroMembros, match="link simbólico"):
        ler_pessoas(cofre)
    with pytest.raises(ErroMembros, match="link simbólico"):
        retirar_pessoa(cofre, "usuario1")


def test_pasta_de_pessoa_ativa_que_virou_symlink_e_recusada(cofre: Path, externo: Path) -> None:
    (cofre / "usuario2" / "notas").rmdir()
    (cofre / "usuario2" / "projetos").rmdir()
    (cofre / "usuario2" / "areas").rmdir()
    (cofre / "usuario2" / "tarefas.md").unlink()
    (cofre / "usuario2").rmdir()
    os.symlink(externo, cofre / "usuario2")
    with pytest.raises(ErroMembros, match="link simbólico"):
        ler_pessoas(cofre)


def test_subpasta_do_ambiente_symlink_e_recusada_ao_reativar(cofre: Path, externo: Path) -> None:
    retirar_pessoa(cofre, "usuario1")
    (cofre / "usuario1" / "areas").rmdir()
    os.symlink(externo, cofre / "usuario1" / "areas")
    antes = _arvore(externo)
    with pytest.raises(ErroMembros, match="link simbólico"):
        adicionar_pessoa(cofre, "usuario1", "U1")
    assert _arvore(externo) == antes


def test_componente_symlink_no_caminho_do_cofre_e_recusado(tmp_path: Path, externo: Path) -> None:
    real = tmp_path / "real"
    criar_configuracao(real / "cofre", _pessoas(1))
    os.symlink(real, tmp_path / "atalho")
    for operacao in (
        lambda: ler_pessoas(tmp_path / "atalho" / "cofre"),
        lambda: adicionar_pessoa(tmp_path / "atalho" / "cofre", "novo", "N"),
        lambda: criar_configuracao(tmp_path / "atalho" / "outro", _pessoas(1)),
    ):
        with pytest.raises(ErroMembros, match="link simbólico"):
            operacao()
    assert not (real / "outro").exists()
    assert not (real / "cofre" / "novo").exists()


def test_cofre_que_e_symlink_e_recusado(tmp_path: Path) -> None:
    real = tmp_path / "real"
    criar_configuracao(real, _pessoas(1))
    os.symlink(real, tmp_path / "atalho")
    with pytest.raises(ErroMembros, match="link simbólico"):
        ler_pessoas(tmp_path / "atalho")


def test_conferir_nao_le_nota_symlink_nem_segue_pasta_symlink(cofre: Path, externo: Path) -> None:
    (externo / "vaza.md").write_text("---\nambiente: usuario1\n---\n", encoding="utf-8")
    os.symlink(externo / "vaza.md", cofre / "usuario1" / "notas" / "atalho.md")
    os.symlink(externo, cofre / "usuario1" / "projetos" / "pasta-atalho")
    (cofre / "inbox").rmdir()
    os.symlink(externo, cofre / "inbox")
    achadas = {(d.caminho, d.motivo) for d in conferir_cofre(cofre)}
    assert achadas == {
        ("usuario1/notas/atalho.md", "link_simbolico"),
        ("usuario1/projetos/pasta-atalho", "link_simbolico"),
        ("inbox", "link_simbolico"),
    }
    assert _arvore(externo) == ["intocado.txt", "vaza.md"]


def test_retirar_e_adicionar_normais_continuam_funcionando_com_o_novo_acesso(cofre: Path) -> None:
    retirar_pessoa(cofre, "usuario2")
    adicionar_pessoa(cofre, "usuario2", "U2")
    assert [p.id for p in ler_pessoas(cofre)] == ["usuario1", "usuario2"]


# ---- R1 / F3: frontmatter lido como yaml


def _com_frontmatter(cofre: Path, rel: str, linhas: str) -> None:
    arq = cofre / rel
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(f"---\ntipo: nota\n{linhas}\n---\n\n# T\n", encoding="utf-8")


@pytest.mark.parametrize(
    "linha",
    [
        "ambiente: usuario1 # comentário permitido",
        'ambiente: "usuario1"',
        "ambiente: 'usuario1'",
        'ambiente: "usuario\\x31"',  # escape yaml: \x31 é "1"
        "ambiente:    usuario1   ",
        "ambiente: >-\n  usuario1",
        "ambiente: |-\n  usuario1",
    ],
)
def test_valores_yaml_validos_que_resultam_em_usuario1_nao_divergem(
    cofre: Path, linha: str
) -> None:
    _com_frontmatter(cofre, "usuario1/notas/N.md", linha)
    assert conferir_cofre(cofre) == []


def test_aspas_literais_fazem_parte_do_valor_e_divergem(cofre: Path) -> None:
    _com_frontmatter(cofre, "usuario1/notas/N.md", "ambiente: \"'usuario1'\"")
    [d] = conferir_cofre(cofre)
    assert (d.motivo, d.declarado) == ("pasta_diferente", "'usuario1'")


def test_comentario_nao_faz_o_ambiente_valido_virar_divergente_em_inbox(cofre: Path) -> None:
    _com_frontmatter(cofre, "inbox/c.md", "ambiente: usuario2 # veio do telegram")
    assert conferir_cofre(cofre) == []


@pytest.mark.parametrize(
    ("linha", "motivo"),
    [
        ("ambiente:", "ambiente_invalido"),
        ("ambiente: null", "ambiente_invalido"),
        ("ambiente: ~", "ambiente_invalido"),
        ('ambiente: ""', "ambiente_invalido"),
        ('ambiente: "   "', "ambiente_invalido"),
        ("ambiente: 7", "ambiente_invalido"),
        ("ambiente: true", "ambiente_invalido"),
        ("ambiente: 1.5", "ambiente_invalido"),
        ("ambiente: [usuario1]", "ambiente_invalido"),
        ("ambiente: {a: usuario1}", "ambiente_invalido"),
        ("autor: x", "sem_ambiente"),
        ("ambiente: [", "frontmatter_invalido"),
        ("ambiente: usuario1\n  mal: : indentado: [", "frontmatter_invalido"),
    ],
)
def test_frontmatter_invalido_ou_ambiente_nao_textual_e_classificado(
    cofre: Path, linha: str, motivo: str
) -> None:
    _com_frontmatter(cofre, "usuario1/notas/N.md", linha)
    [d] = conferir_cofre(cofre)
    assert (d.caminho, d.motivo) == ("usuario1/notas/N.md", motivo)


def test_frontmatter_que_nao_e_um_bloco_e_invalido_e_sem_frontmatter_e_sem_ambiente(
    cofre: Path,
) -> None:
    (cofre / "usuario1" / "notas" / "lista.md").write_text("---\n- a\n- b\n---\n", encoding="utf-8")
    (cofre / "usuario1" / "notas" / "puro.md").write_text("só texto\n", encoding="utf-8")
    achadas = {(d.caminho, d.motivo) for d in conferir_cofre(cofre)}
    assert achadas == {
        ("usuario1/notas/lista.md", "frontmatter_invalido"),
        ("usuario1/notas/puro.md", "sem_ambiente"),
    }


def test_conferir_continua_somente_leitura_com_os_novos_casos(cofre: Path) -> None:
    _com_frontmatter(cofre, "usuario1/notas/A.md", "ambiente: [")
    _com_frontmatter(cofre, "usuario1/notas/B.md", "ambiente: 7")
    _com_frontmatter(cofre, "inbox/C.md", "ambiente: fantasma # x")
    antes = _impressao(cofre)
    assert len(conferir_cofre(cofre)) == 3
    assert _impressao(cofre) == antes


def test_site_opcional_e_preservado_ao_alterar_pessoas(cofre: Path) -> None:
    assert membros.ler_site(cofre) is None
    dados = yaml.safe_load(caminho_config(cofre).read_text(encoding="utf-8"))
    dados["site"] = "https://karu.example/site"
    _escrever_yaml(cofre, dados)
    assert membros.ler_site(cofre) == dados["site"]
    adicionar_pessoa(cofre, "usuario9", "Usuário 9")
    retirar_pessoa(cofre, "usuario9")
    assert membros.ler_site(cofre) == dados["site"]


@pytest.mark.parametrize(
    "site",
    [
        False,
        3,
        "",
        "javascript:alert(1)",
        "//karu.example",
        "https://usuario:senha@karu.example",
        "https://karu.example/\n",
        "https://karu.example:errada",
        "https://karu.example\\x",
    ],
)
def test_recusa_site_invalido(cofre: Path, site: object) -> None:
    dados = yaml.safe_load(caminho_config(cofre).read_text(encoding="utf-8"))
    dados["site"] = site
    _escrever_yaml(cofre, dados)
    with pytest.raises(ErroMembros, match="site"):
        ler_pessoas(cofre)


def test_compartilhado_configurado_permanece_apos_mudar_membros(cofre: Path) -> None:
    config = caminho_config(cofre)
    dados = yaml.safe_load(config.read_text())
    dados["compartilhado"] = "casal"
    _escrever_yaml(cofre, dados)
    (cofre / "casal").mkdir()
    adicionar_pessoa(cofre, "usuario3", "Usuário 3")
    retirar_pessoa(cofre, "usuario3")
    estados = {a.nome: a.estado for a in ambientes(cofre)}
    assert estados["casal"] == "compartilhado"
    assert estados[COMPARTILHADO] == "arquivado"
    assert yaml.safe_load(config.read_text())["compartilhado"] == "casal"
    with pytest.raises(ErroMembros, match="não pode pertencer"):
        adicionar_pessoa(cofre, "casal", "Usuário 4")


@pytest.mark.parametrize("nome", ["../fora", "_sistema", "inbox", "usuario1", None])
def test_compartilhado_configurado_recusa_nome_invalido_ou_pessoal(
    cofre: Path, nome: str | None
) -> None:
    dados = yaml.safe_load(caminho_config(cofre).read_text())
    dados["compartilhado"] = nome
    _escrever_yaml(cofre, dados)
    with pytest.raises(ErroMembros):
        ambientes(cofre)


def test_sem_dono_continua_sem_dono_ao_mudar_pessoas(tmp_path: Path) -> None:
    criar_configuracao(tmp_path, _pessoas(2))
    config = caminho_config(tmp_path)
    dados = yaml.safe_load(config.read_text(encoding="utf-8"))
    assert "dono" not in dados
    assert ler_dono(tmp_path) is None

    adicionar_pessoa(tmp_path, "usuario3", "Usuário 3")
    retirar_pessoa(tmp_path, "usuario1")
    assert ler_dono(tmp_path) is None
    assert "dono" not in yaml.safe_load(config.read_text(encoding="utf-8"))


def test_dono_explicito_e_preservado_ao_mudar_pessoas(tmp_path: Path) -> None:
    criar_configuracao(tmp_path, _pessoas(2))
    config = caminho_config(tmp_path)
    dados = yaml.safe_load(config.read_text(encoding="utf-8"))
    dados["dono"] = "usuario2"
    _escrever_yaml(tmp_path, dados)
    assert ler_dono(tmp_path) == "usuario2"

    adicionar_pessoa(tmp_path, "usuario3", "Usuário 3")
    assert ler_dono(tmp_path) == "usuario2"
    retirar_pessoa(tmp_path, "usuario2")
    assert ler_dono(tmp_path) is None
    assert yaml.safe_load(config.read_text(encoding="utf-8"))["dono"] == "usuario2"
