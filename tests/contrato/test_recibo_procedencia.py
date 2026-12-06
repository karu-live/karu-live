import hashlib
import json
from datetime import datetime

import pytest

from karu.nucleo.cofre import AUTORIA_IA, Cofre
from tests.contrato.ambientes import USUARIO1, USUARIO2


def test_recibo_persistido_hashes_e_procedencia(nucleo: Cofre) -> None:
    rid = nucleo.criar_nota("nota.md", "# Síntese", ambiente=USUARIO1, origem="portal")
    nota = nucleo.cofre / "nota.md"
    texto = nota.read_text()
    assert "autor: ia\n" in texto
    assert 'origem: "portal"\n' in texto
    campos = dict(linha.split(": ", 1) for linha in texto.split("---")[1].strip().splitlines())
    assert set(campos) == {"tipo", "ambiente", "autor", "criado", "origem"}
    assert campos["ambiente"] == f'"{USUARIO1}"'
    linhas = (nucleo.dados / "recibos.jsonl").read_text().splitlines()
    recibo = json.loads(linhas[0])
    assert recibo["id"] == rid
    assert recibo["tipo"] == "criar"
    assert recibo["caminho"] == "nota.md"
    assert datetime.fromisoformat(recibo["quando"]).tzinfo is not None
    assert recibo["hash_antes"] is None
    assert recibo["hash_depois"] == hashlib.sha256(nota.read_bytes()).hexdigest()
    nucleo.desfazer(rid)
    assert not nota.exists()
    assert len(Cofre(nucleo.cofre, nucleo.dados).recibos()) == 2


def test_falha_recibo_reverte_nota(nucleo: Cofre, monkeypatch: pytest.MonkeyPatch) -> None:
    def falhar(evento):
        raise OSError("diário indisponível")

    monkeypatch.setattr(nucleo, "_registrar", falhar)
    with pytest.raises(OSError, match="diário"):
        nucleo.criar_nota("nota.md", "# IA", ambiente=USUARIO1, origem="portal")
    assert not (nucleo.cofre / "nota.md").exists()


def test_nao_sobrescreve_nota_existente(nucleo: Cofre) -> None:
    nucleo.criar_nota("nota.md", "# IA", ambiente=USUARIO1, origem="portal")
    antes = (nucleo.cofre / "nota.md").read_bytes()
    with pytest.raises(FileExistsError):
        nucleo.criar_nota("nota.md", "# Outra", ambiente=USUARIO2, origem="portal")
    assert (nucleo.cofre / "nota.md").read_bytes() == antes


def test_criacao_por_proposta_exige_autoria_ia(nucleo: Cofre) -> None:
    with pytest.raises(ValueError, match="autor: ia"):
        nucleo.propor(
            "nota.md",
            f"---\ntipo: nota\nambiente: {USUARIO1}\nautor: {USUARIO1}\n".encode()
            + b'criado: "2026-11-17"\norigem: portal\n---\n# Nota',
            pediu_por=USUARIO1,
        )


@pytest.mark.parametrize("valor", [None, '""', "''", '"   "', "'   '", "   ", "null", "~"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
def test_r1_origem_sem_valor_efetivo_e_recusada(nucleo: Cofre, valor: str | None, via: str) -> None:
    novo = nucleo._nota("# Nova", ambiente=USUARIO1, origem="portal")
    linha = 'origem: "portal"\n'
    substituta = "" if valor is None else f"origem: {valor}\n"
    novo = novo.replace(linha.encode(), substituta.encode())
    if via == "proposta":
        with pytest.raises(ValueError, match=r"Procedência|cinco campos"):
            nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
        assert nucleo.recibos() == []
    else:
        evento = nucleo._evento("proposta", "nota.md", None, novo, AUTORIA_IA, pediu_por=USUARIO1)
        nucleo._registrar(evento)
        with pytest.raises(ValueError, match=r"Procedência|cinco campos"):
            nucleo.aprovar(evento["id"], aprovador=USUARIO1)
        assert len(nucleo.recibos()) == 1
        assert nucleo.recibos()[0]["tipo"] == "proposta"
    assert not (nucleo.cofre / "nota.md").exists()


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "autor", "criado", "origem"])
def test_r1_todos_os_campos_exigem_valor_efetivo(nucleo: Cofre, campo: str) -> None:
    novo = nucleo._nota("# Nova", ambiente=USUARIO1, origem="portal")
    linhas = novo.decode().splitlines(keepends=True)
    novo = "".join(
        f'{campo}: ""\n' if linha.startswith(campo + ":") else linha for linha in linhas
    ).encode()
    with pytest.raises(ValueError, match="Procedência"):
        nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    assert not (nucleo.cofre / "nota.md").exists()


@pytest.mark.parametrize("valor", ["", "   ", "\t\n"])
def test_r1_origem_direta_sem_valor_e_recusada(nucleo: Cofre, valor: str) -> None:
    with pytest.raises(ValueError, match="origem"):
        nucleo.criar_nota("nota.md", "# Nova", ambiente=USUARIO1, origem=valor)
    assert not (nucleo.cofre / "nota.md").exists()


@pytest.mark.parametrize(
    "raw", ['"síntese do usuário"', "'síntese d''um usuário'", '"síntese local"']
)
def test_r1_origem_com_aspas_e_acentos_e_preservada(nucleo: Cofre, raw: str) -> None:
    novo = nucleo._nota("# Nova", ambiente=USUARIO1, origem="portal")
    novo = novo.replace(b'origem: "portal"', f"origem: {raw}".encode())
    pid = nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    nucleo.aprovar(pid, aprovador=USUARIO1)
    assert (nucleo.cofre / "nota.md").read_bytes() == novo


def _nota_com_campo(nucleo: Cofre, campo: str, raw: str, quebra: str) -> bytes:
    linhas = nucleo._nota("# Nova\n", ambiente=USUARIO1, origem="portal").decode().splitlines(True)
    return (
        "".join(f"{campo}: {raw}\n" if linha.startswith(campo + ":") else linha for linha in linhas)
        .replace("\n", quebra)
        .encode()
    )


def _tentar_criacao(nucleo: Cofre, novo: bytes, via: str) -> None:
    if via == "proposta":
        nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    else:
        evento = nucleo._evento("proposta", "nota.md", None, novo, AUTORIA_IA, pediu_por=USUARIO1)
        nucleo._registrar(evento)
        nucleo.aprovar(evento["id"], aprovador=USUARIO1)


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "autor", "criado", "origem"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
@pytest.mark.parametrize(
    "raw",
    [
        "0",
        "-12",
        "0.1",
        ".5",
        "-.5",
        "._5",
        "._",
        "-._5",
        "1_000",
        "0_7",
        "-0x10",
        "-2026-11-17",
        "1e10",
        "0x10",
        "0o17",
        "017",
        "0b10",
        "12:34:56",
        ".nan",
        ".NaN",
        ".inf",
        "-.Inf",
        "inf",
        "NaN",
        "true",
        "FALSE",
        "yes",
        "Off",
        "null",
        "~",
        "2026-11-17",
        "2026-11-17T12:30:00Z",
        "[]",
        "[a,b]",
        "{}",
        "{a: b}",
    ],
)
def test_r2_frontmatter_nao_textual_e_recusado(
    nucleo: Cofre, campo: str, quebra: str, via: str, raw: str
) -> None:
    novo = _nota_com_campo(nucleo, campo, raw, quebra)
    with pytest.raises(ValueError, match="Procedência"):
        _tentar_criacao(nucleo, novo, via)
    assert not (nucleo.cofre / "nota.md").exists()
    assert all(e["tipo"] == "proposta" for e in nucleo.recibos())


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "autor", "criado", "origem"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
@pytest.mark.parametrize(
    "raw",
    [
        "a: b",
        "a:",
        "-",
        "- item",
        "a # comentario",
        "a\tb",
        "a,b",
        "a?b",
        "a@b",
        "a`b",
        "|",
        ">",
        "&alias",
        "*alias",
        "!!str texto",
        '"sem fim',
        "'sem fim",
        "'a'b'",
        '"a" sufixo',
        '"escape\\q"',
        "'controle\x00'",
        '"\\ud800"',
        '"\\u0020"',
        '"\\t"',
        '"\\n"',
    ],
)
def test_r2_frontmatter_fora_da_gramatica_e_recusado(
    nucleo: Cofre, campo: str, quebra: str, via: str, raw: str
) -> None:
    novo = _nota_com_campo(nucleo, campo, raw, quebra)
    with pytest.raises(ValueError, match="Procedência"):
        _tentar_criacao(nucleo, novo, via)
    assert not (nucleo.cofre / "nota.md").exists()
    assert all(e["tipo"] == "proposta" for e in nucleo.recibos())


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "criado", "origem"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize(
    "raw",
    [
        '"0x10"',
        '".nan"',
        '"a: b"',
        "'0x10'",
        "'.nan'",
        "'a: b'",
        '"2026-11-17"',
        '"síntese do usuário"',
        "'síntese d''um usuário'",
        '"síntese local"',
        '"karu_chat-v2.0/local:nota"',
        "karu_chat-v2.0/local",
    ],
)
def test_r2_strings_validas_sao_publicadas_sem_reescrever(
    nucleo: Cofre, campo: str, quebra: str, raw: str
) -> None:
    novo = _nota_com_campo(nucleo, campo, raw, quebra)
    pid = nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    nucleo.aprovar(pid, aprovador=USUARIO1)
    assert (nucleo.cofre / "nota.md").read_bytes() == novo


@pytest.mark.parametrize("origem", ["0x10", ".nan", "a: b", "síntese do usuário"])
def test_r2_criacao_direta_gera_strings_entre_aspas(nucleo: Cofre, origem: str) -> None:
    import json

    from karu.nucleo.cofre import _valor_frontmatter

    nucleo.criar_nota("nota.md", "# Nova", ambiente=USUARIO1, origem=origem)
    texto = (nucleo.cofre / "nota.md").read_text()
    campos = dict(linha.split(": ", 1) for linha in texto.split("---")[1].strip().splitlines())
    assert _valor_frontmatter(campos["origem"]) == origem
    assert campos["origem"] == json.dumps(origem, ensure_ascii=False)
    assert campos["criado"].startswith('"')
    assert campos["criado"].endswith('"')


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "autor", "criado", "origem"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
@pytest.mark.parametrize("estilo", ["plain", "simples", "duplas"])
@pytest.mark.parametrize("lado", ["antes", "depois"])
@pytest.mark.parametrize(
    "borda",
    [
        " ",
        "\t",
        "\u00a0",
        "\u2003",
        "\u202f",
        "\u200b",
        "\ufeff",
        "\v",
        "\f",
        "\u0085",
        "\u2028",
        "\u2029",
    ],
)
def test_r3_bordas_originais_fora_do_valor_sao_recusadas(
    nucleo: Cofre, campo: str, quebra: str, via: str, estilo: str, lado: str, borda: str
) -> None:
    valor = "ia" if campo == "autor" else "texto"
    if estilo == "simples":
        valor = f"'{valor}'"
    elif estilo == "duplas":
        valor = f'"{valor}"'
    raw = borda + valor if lado == "antes" else valor + borda
    novo = _nota_com_campo(nucleo, campo, raw, quebra)
    with pytest.raises(ValueError, match="Procedência"):
        _tentar_criacao(nucleo, novo, via)
    assert not (nucleo.cofre / "nota.md").exists()
    assert all(e["tipo"] == "proposta" for e in nucleo.recibos())


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "autor", "criado", "origem"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
@pytest.mark.parametrize(
    "padrao",
    [
        "{campo}:{valor}",
        "{campo}:  {valor}",
        "{campo}:\t{valor}",
        "{campo}:\u00a0{valor}",
        "{campo} : {valor}",
        "\t{campo}: {valor}",
        " {campo}: {valor}",
        "{campo}\t: {valor}",
        "{campo}\u00a0: {valor}",
    ],
)
def test_r3_linha_original_exige_separador_exato(
    nucleo: Cofre, campo: str, quebra: str, via: str, padrao: str
) -> None:
    valor = "ia" if campo == "autor" else "texto"
    novo = _nota_com_campo(nucleo, campo, valor, quebra)
    novo = novo.replace(
        f"{campo}: {valor}".encode(), padrao.format(campo=campo, valor=valor).encode()
    )
    with pytest.raises(ValueError, match="Procedência"):
        _tentar_criacao(nucleo, novo, via)
    assert not (nucleo.cofre / "nota.md").exists()


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "autor", "criado", "origem"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
def test_r3_cr_adicional_nao_e_fim_de_linha(
    nucleo: Cofre, campo: str, quebra: str, via: str
) -> None:
    valor = "ia" if campo == "autor" else "texto"
    novo = _nota_com_campo(nucleo, campo, valor + "\r\r", quebra)
    with pytest.raises(ValueError, match="Procedência"):
        _tentar_criacao(nucleo, novo, via)
    assert not (nucleo.cofre / "nota.md").exists()


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "criado", "origem"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("estilo", ["simples", "duplas"])
@pytest.mark.parametrize("borda", [" ", "\t", "\u00a0", "\u2003", "\u202f", "\u200b", "\ufeff"])
def test_r3_conteudo_citado_e_comparado_exatamente(
    nucleo: Cofre, campo: str, quebra: str, estilo: str, borda: str
) -> None:
    import json

    from karu.nucleo.cofre import _valor_frontmatter

    texto = borda + "ação" + borda
    raw = json.dumps(texto, ensure_ascii=False) if estilo == "duplas" else f"'{texto}'"
    assert _valor_frontmatter(raw) == texto
    novo = _nota_com_campo(nucleo, campo, raw, quebra)
    pid = nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    nucleo.aprovar(pid, aprovador=USUARIO1)
    assert (nucleo.cofre / "nota.md").read_bytes() == novo


@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
@pytest.mark.parametrize("estilo", ["simples", "duplas"])
@pytest.mark.parametrize("borda", [" ", "\t", "\u00a0", "\u2003", "\u202f", "\u200b", "\ufeff"])
def test_r3_autor_citado_nao_e_normalizado(
    nucleo: Cofre, quebra: str, via: str, estilo: str, borda: str
) -> None:
    import json

    texto = borda + "ia" + borda
    raw = json.dumps(texto, ensure_ascii=False) if estilo == "duplas" else f"'{texto}'"
    novo = _nota_com_campo(nucleo, "autor", raw, quebra)
    with pytest.raises(ValueError, match=r"Procedência|autor: ia"):
        _tentar_criacao(nucleo, novo, via)
    assert not (nucleo.cofre / "nota.md").exists()


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "autor", "criado", "origem"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
@pytest.mark.parametrize(
    "raw",
    [
        "PORTAL",
        "ação",
        "texto interno",
        "local:nota",
        "user\u0661",
        "\uff50\uff4f\uff52\uff54\uff41\uff4c",
    ],
)
def test_r3_plain_e_somente_ascii_minusculo(nucleo: Cofre, campo: str, via: str, raw: str) -> None:
    novo = _nota_com_campo(nucleo, campo, raw, "\n")
    with pytest.raises(ValueError, match="Procedência"):
        _tentar_criacao(nucleo, novo, via)
    assert not (nucleo.cofre / "nota.md").exists()


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "autor", "criado", "origem"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("aspas", ["'", '"'])
@pytest.mark.parametrize("separador", ["\u0085", "\u2028", "\u2029"])
def test_r3_separador_unicode_literal_nao_e_normalizado(
    nucleo: Cofre, campo: str, via: str, quebra: str, aspas: str, separador: str
) -> None:
    novo = _nota_com_campo(nucleo, campo, aspas + "texto " + separador + " exato" + aspas, quebra)
    with pytest.raises(ValueError, match="Procedência"):
        _tentar_criacao(nucleo, novo, via)
    assert not (nucleo.cofre / "nota.md").exists()


@pytest.mark.parametrize("separador", ["\u0085", "\u2028", "\u2029"])
def test_r3_separador_unicode_escapado_e_texto_exato(nucleo: Cofre, separador: str) -> None:
    import json

    from karu.nucleo.cofre import _valor_frontmatter

    origem = "texto " + separador + " exato"
    nucleo.criar_nota("nota.md", "# Nota", ambiente=USUARIO1, origem=origem)
    dados = (nucleo.cofre / "nota.md").read_bytes()
    citado = json.dumps(origem)
    assert ("origem: " + citado).encode() in dados
    assert _valor_frontmatter(citado) == origem


@pytest.mark.parametrize("aspas", ["'", '"'])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
def test_r3_autor_citado_exato_e_aceito(nucleo: Cofre, aspas: str, quebra: str) -> None:
    novo = _nota_com_campo(nucleo, "autor", aspas + "ia" + aspas, quebra)
    pid = nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    nucleo.aprovar(pid, aprovador=USUARIO1)
    assert (nucleo.cofre / "nota.md").read_bytes() == novo


@pytest.mark.parametrize("campo", ["tipo", "ambiente", "autor", "criado", "origem"])
@pytest.mark.parametrize("via", ["proposta", "aprovacao"])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
@pytest.mark.parametrize("raw", [r'"\ud834\udd1e"', r'"\ud83d\ude00"'])
def test_r3_surrogados_em_escape_sao_recusados(
    nucleo: Cofre, campo: str, via: str, quebra: str, raw: str
) -> None:
    novo = _nota_com_campo(nucleo, campo, raw, quebra)
    with pytest.raises(ValueError, match="Procedência"):
        _tentar_criacao(nucleo, novo, via)
    assert not (nucleo.cofre / "nota.md").exists()


@pytest.mark.parametrize("texto", ["\U0001d11e", "\U0001f600"])
@pytest.mark.parametrize("aspas", ["'", '"'])
@pytest.mark.parametrize("quebra", ["\n", "\r\n"])
def test_r3_unicode_suplementar_literal_e_preservado(
    nucleo: Cofre, texto: str, aspas: str, quebra: str
) -> None:
    from karu.nucleo.cofre import _valor_frontmatter

    raw = aspas + texto + aspas
    assert _valor_frontmatter(raw) == texto
    novo = _nota_com_campo(nucleo, "origem", raw, quebra)
    pid = nucleo.propor("nota.md", novo, pediu_por=USUARIO1)
    nucleo.aprovar(pid, aprovador=USUARIO1)
    assert (nucleo.cofre / "nota.md").read_bytes() == novo
